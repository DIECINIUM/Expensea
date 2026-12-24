"""Bounded bank-statement text extraction for PDF and XLSX uploads."""

from __future__ import annotations

import hashlib
import io
from pathlib import Path
from typing import Final

from msoffcrypto import OfficeFile
from msoffcrypto.exceptions import DecryptionError, FileFormatError, InvalidKeyError
from openpyxl import load_workbook
from pypdf import PdfReader
from pypdf.errors import FileNotDecryptedError, PdfReadError

from app.domain.normalization import normalize_display_text
from app.ingestion.errors import ConnectorContentError

MAX_BANK_STATEMENT_DOCUMENT_BYTES: Final[int] = 2_097_152
MAX_BANK_STATEMENT_TEXT_CHARS: Final[int] = 8_000
MAX_BANK_STATEMENT_ROWS: Final[int] = 3_000
MAX_BANK_STATEMENT_PAGES: Final[int] = 200
_SUPPORTED_SUFFIXES: Final[frozenset[str]] = frozenset({".pdf", ".xlsx"})


def extract_bank_statement_text(
    filename: str,
    content: bytes,
    *,
    password: str | None,
) -> str:
    """Extract normalized text from one bounded bank statement document."""
    normalized_name = normalize_display_text(filename)
    if not normalized_name:
        raise ConnectorContentError(
            code="BANK_STATEMENT_FILENAME_INVALID",
            message="The bank statement filename is required.",
        )
    if len(content) > MAX_BANK_STATEMENT_DOCUMENT_BYTES:
        raise ConnectorContentError(
            code="BANK_STATEMENT_TOO_LARGE",
            message="The bank statement exceeds the 2 MiB import limit.",
        )

    suffix = Path(normalized_name).suffix.casefold()
    if suffix not in _SUPPORTED_SUFFIXES:
        raise ConnectorContentError(
            code="BANK_STATEMENT_TYPE_UNSUPPORTED",
            message="Only PDF and XLSX bank statements are supported.",
        )

    if suffix == ".pdf":
        extracted = _extract_pdf_text(content, password=password)
    else:
        extracted = _extract_xlsx_text(content, password=password)

    normalized_text = normalize_display_text(extracted)
    if not normalized_text:
        raise ConnectorContentError(
            code="BANK_STATEMENT_TEXT_MISSING",
            message="No readable text was found in the uploaded bank statement.",
        )
    return normalized_text[:MAX_BANK_STATEMENT_TEXT_CHARS]


def bank_statement_identity(filename: str, content: bytes) -> str:
    """Stable replay-safe identifier for one uploaded statement payload."""
    digest = hashlib.sha256()
    digest.update(filename.encode("utf-8", errors="ignore"))
    digest.update(b":")
    digest.update(content)
    return digest.hexdigest()


def _extract_pdf_text(content: bytes, *, password: str | None) -> str:
    try:
        reader = PdfReader(io.BytesIO(content))
    except PdfReadError as exc:
        raise ConnectorContentError(
            code="BANK_STATEMENT_PDF_INVALID",
            message="The PDF bank statement could not be read.",
        ) from exc

    if reader.is_encrypted:
        normalized_password = (password or "").strip()
        if not normalized_password:
            raise ConnectorContentError(
                code="BANK_STATEMENT_PASSWORD_REQUIRED",
                message="The bank statement password is required.",
            )
        try:
            if reader.decrypt(normalized_password) == 0:
                raise ConnectorContentError(
                    code="BANK_STATEMENT_PASSWORD_INVALID",
                    message="The bank statement password is invalid.",
                )
        except NotImplementedError as exc:
            raise ConnectorContentError(
                code="BANK_STATEMENT_PASSWORD_UNSUPPORTED",
                message="This PDF encryption method is not supported.",
            ) from exc

    parts: list[str] = []
    for page in reader.pages[:MAX_BANK_STATEMENT_PAGES]:
        try:
            page_text = page.extract_text()
        except FileNotDecryptedError as exc:
            raise ConnectorContentError(
                code="BANK_STATEMENT_PASSWORD_INVALID",
                message="The bank statement password is invalid.",
            ) from exc
        if page_text:
            parts.append(page_text)
    return "\n".join(parts)


def _extract_xlsx_text(content: bytes, *, password: str | None) -> str:
    workbook_bytes = _decrypt_office_document(content, password=password)
    try:
        workbook = load_workbook(
            filename=io.BytesIO(workbook_bytes),
            read_only=True,
            data_only=True,
        )
    except Exception as exc:
        raise ConnectorContentError(
            code="BANK_STATEMENT_XLSX_INVALID",
            message="The XLSX bank statement could not be read.",
        ) from exc

    lines: list[str] = []
    row_count = 0
    try:
        for sheet in workbook.worksheets:
            lines.append(f"[Sheet] {sheet.title}")
            for row in sheet.iter_rows(values_only=True):
                row_count += 1
                if row_count > MAX_BANK_STATEMENT_ROWS:
                    break
                values = [normalize_display_text(str(value)) for value in row if value is not None]
                rendered = " | ".join(value for value in values if value)
                if rendered:
                    lines.append(rendered)
            if row_count > MAX_BANK_STATEMENT_ROWS:
                break
    finally:
        workbook.close()
    return "\n".join(lines)


def _decrypt_office_document(content: bytes, *, password: str | None) -> bytes:
    try:
        office_file = OfficeFile(io.BytesIO(content))
    except FileFormatError:
        return content
    if not office_file.is_encrypted():
        return content

    normalized_password = (password or "").strip()
    if not normalized_password:
        raise ConnectorContentError(
            code="BANK_STATEMENT_PASSWORD_REQUIRED",
            message="The bank statement password is required.",
        )

    decrypted = io.BytesIO()
    try:
        office_file.load_key(password=normalized_password)
        office_file.decrypt(decrypted)
    except (InvalidKeyError, DecryptionError) as exc:
        raise ConnectorContentError(
            code="BANK_STATEMENT_PASSWORD_INVALID",
            message="The bank statement password is invalid.",
        ) from exc
    return decrypted.getvalue()
