"""Gemini structured chat provider using the GenerateContent API."""

from __future__ import annotations

import json
from time import perf_counter
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.ai.contracts import (
    ProviderTelemetry,
    StructuredCompletion,
    StructuredCompletionRequest,
)
from app.ai.errors import AIProviderError

MAX_PROVIDER_RESPONSE_BYTES = 1_048_576
MAX_PROVIDER_OUTPUT_TOKENS = 1024
_GEMINI_TYPE_MAP = {
    "object": "OBJECT",
    "array": "ARRAY",
    "string": "STRING",
    "number": "NUMBER",
    "integer": "INTEGER",
    "boolean": "BOOLEAN",
    "null": "NULL",
}
_ALLOWED_GEMINI_SCHEMA_KEYS = frozenset(
    {
        "type",
        "nullable",
        "format",
        "description",
        "enum",
        "items",
        "minItems",
        "maxItems",
        "properties",
        "required",
        "anyOf",
    }
)


class _GeminiPart(BaseModel):
    model_config = ConfigDict(extra="ignore")

    text: str | None = None


class _GeminiContent(BaseModel):
    model_config = ConfigDict(extra="ignore")

    parts: list[_GeminiPart] = Field(default_factory=list)


class _GeminiCandidate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    content: _GeminiContent | None = None
    finish_reason: str | None = Field(default=None, alias="finishReason")


class _GeminiUsageMetadata(BaseModel):
    model_config = ConfigDict(extra="ignore")

    prompt_token_count: int | None = Field(default=None, alias="promptTokenCount")
    candidates_token_count: int | None = Field(default=None, alias="candidatesTokenCount")


class _GeminiPromptFeedback(BaseModel):
    model_config = ConfigDict(extra="ignore")

    block_reason: str | None = Field(default=None, alias="blockReason")


class _GeminiResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    candidates: list[_GeminiCandidate] = Field(default_factory=list)
    usage_metadata: _GeminiUsageMetadata | None = Field(default=None, alias="usageMetadata")
    prompt_feedback: _GeminiPromptFeedback | None = Field(default=None, alias="promptFeedback")


class GeminiGenerateContentProvider:
    """Call Gemini GenerateContent and accept only a bounded JSON-object response."""

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str,
        timeout_seconds: float,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._api_key = api_key
        self._timeout = httpx.Timeout(
            timeout_seconds,
            connect=min(timeout_seconds, 10.0),
        )
        self._client = client

    async def complete(
        self,
        request: StructuredCompletionRequest,
    ) -> StructuredCompletion:
        started = perf_counter()
        body = {
            "systemInstruction": {"parts": [{"text": request.system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": request.user_prompt}]}],
            "generationConfig": {
                "temperature": 0,
                "maxOutputTokens": MAX_PROVIDER_OUTPUT_TOKENS,
                "responseMimeType": "application/json",
                "responseSchema": _gemini_compatible_schema(request.response_schema),
            },
        }
        try:
            response = await self._post(body)
        except httpx.TimeoutException as exc:
            raise AIProviderError(
                code="AI_PROVIDER_TIMEOUT",
                message="The AI provider did not respond before the configured timeout.",
            ) from exc
        except httpx.HTTPError as exc:
            raise AIProviderError(
                code="AI_PROVIDER_UNAVAILABLE",
                message="The AI provider request failed.",
            ) from exc

        if len(response.content) > MAX_PROVIDER_RESPONSE_BYTES:
            raise AIProviderError(
                code="AI_PROVIDER_RESPONSE_TOO_LARGE",
                message="The AI provider response exceeded the configured safety limit.",
            )
        if response.status_code == 429:
            raise AIProviderError(
                code="AI_PROVIDER_RATE_LIMITED",
                message="The AI provider temporarily rate-limited the request.",
            )
        if response.status_code >= 500:
            raise AIProviderError(
                code="AI_PROVIDER_UNAVAILABLE",
                message="The AI provider is temporarily unavailable.",
            )
        if response.is_error:
            raise AIProviderError(
                code="AI_PROVIDER_REJECTED",
                message="The AI provider rejected the structured completion request.",
            )

        try:
            envelope = _GeminiResponse.model_validate_json(response.content)
        except ValidationError as exc:
            raise AIProviderError(
                code="AI_PROVIDER_INVALID_RESPONSE",
                message="The AI provider returned an invalid structured response.",
            ) from exc

        if not envelope.candidates:
            if envelope.prompt_feedback and envelope.prompt_feedback.block_reason:
                raise AIProviderError(
                    code="AI_PROVIDER_REJECTED",
                    message="The AI provider rejected the structured completion request.",
                )
            raise AIProviderError(
                code="AI_PROVIDER_INVALID_RESPONSE",
                message="The AI provider returned an invalid structured response.",
            )

        text = _candidate_text(envelope.candidates[0])
        if text is None:
            raise AIProviderError(
                code="AI_PROVIDER_INVALID_RESPONSE",
                message="The AI provider returned an invalid structured response.",
            )
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            raise AIProviderError(
                code="AI_PROVIDER_INVALID_RESPONSE",
                message="The AI provider returned an invalid structured response.",
            ) from exc
        if not isinstance(parsed, dict):
            raise AIProviderError(
                code="AI_PROVIDER_INVALID_RESPONSE",
                message="The AI provider response must be a JSON object.",
            )

        telemetry = envelope.usage_metadata
        return StructuredCompletion(
            data=parsed,
            telemetry=ProviderTelemetry(
                provider="gemini",
                model=self._model,
                latency_ms=max(0, round((perf_counter() - started) * 1000)),
                input_tokens=(telemetry.prompt_token_count if telemetry else None),
                output_tokens=(telemetry.candidates_token_count if telemetry else None),
            ),
        )

    async def _post(self, body: dict[str, Any]) -> httpx.Response:
        path = f"/v1beta/models/{self._model}:generateContent"
        headers = {"x-goog-api-key": self._api_key}
        if self._client is not None:
            return await self._client.post(
                f"{self._base_url}{path}",
                json=body,
                headers=headers,
                timeout=self._timeout,
            )
        async with httpx.AsyncClient() as client:
            return await client.post(
                f"{self._base_url}{path}",
                json=body,
                headers=headers,
                timeout=self._timeout,
            )


def _candidate_text(candidate: _GeminiCandidate) -> str | None:
    if candidate.content is None or not candidate.content.parts:
        return None
    for part in candidate.content.parts:
        if part.text is not None:
            return part.text
    return None


def _gemini_compatible_schema(
    value: Any,
    *,
    definitions: dict[str, Any] | None = None,
) -> Any:
    """Map one JSON Schema subset to the Gemini response-schema shape."""
    if isinstance(value, dict):
        if definitions is None:
            defs = value.get("$defs")
            if isinstance(defs, dict):
                definitions = defs
        reference = value.get("$ref")
        if isinstance(reference, str) and reference.startswith("#/$defs/") and definitions:
            key = reference.rsplit("/", 1)[-1]
            target = definitions.get(key)
            if isinstance(target, dict):
                merged = {**target, **{k: v for k, v in value.items() if k != "$ref"}}
                return _gemini_compatible_schema(merged, definitions=definitions)

        mapped: dict[str, Any] = {}
        for key, item in value.items():
            if key not in _ALLOWED_GEMINI_SCHEMA_KEYS:
                continue
            if key == "type" and isinstance(item, str):
                mapped[key] = _GEMINI_TYPE_MAP.get(item.lower(), item.upper())
                continue
            if key == "properties" and isinstance(item, dict):
                mapped[key] = {
                    property_name: _gemini_compatible_schema(
                        property_schema, definitions=definitions
                    )
                    for property_name, property_schema in item.items()
                }
                continue
            if key == "required" and isinstance(item, list):
                mapped[key] = [entry for entry in item if isinstance(entry, str)]
                continue
            mapped[key] = _gemini_compatible_schema(item, definitions=definitions)
        if "required" in mapped and "properties" in mapped:
            required = mapped["required"]
            properties = mapped["properties"]
            if isinstance(required, list) and isinstance(properties, dict):
                allowed = {name for name in properties if isinstance(name, str)}
                filtered = [entry for entry in required if entry in allowed]
                if filtered:
                    mapped["required"] = filtered
                else:
                    mapped.pop("required", None)
        return mapped
    if isinstance(value, list):
        return [_gemini_compatible_schema(item, definitions=definitions) for item in value]
    return value
