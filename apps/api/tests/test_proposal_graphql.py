"""GraphQL integration coverage for note submission and proposal review."""

import base64
import io
import json
from datetime import UTC, datetime
from uuid import UUID

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from openpyxl import Workbook

from app.ai.mock import MockStructuredProvider
from app.core.config import DEFAULT_DEV_USER_ID
from app.db.session import Database
from app.models import User

REQUEST_ID = UUID("d1000000-0000-4000-8000-000000000001")

PROPOSAL_FIELDS = """
    id
    rawEventId
    source
    eventKind
    amount
    currency
    description
    occurredAt
    dueDate
    merchantName
    counterparty
    recurrenceRule
    nextExpectedDate
    categoryHint
    tags
    confidence
    status
    reviewReasons
    reviewComment
    reviewIteration
    provider
    model
    promptVersion
    canonicalTargetType
    canonicalTargetId
"""

SUBMIT_NOTE = (
    """
    mutation Submit($input: SubmitFinancialNoteInput!) {
      submitFinancialNote(input: $input) {
        __typename
        ... on SubmitFinancialNoteSuccess {
          proposal {
    """
    + PROPOSAL_FIELDS
    + """
          }
        }
        ... on ClientProblem {
          code
          message
          field
        }
      }
    }
"""
)

REVIEW_PROPOSAL = (
    """
    mutation Review($id: ID!) {
      approveFinancialProposal(id: $id) {
        __typename
        ... on ReviewFinancialProposalSuccess {
          proposal {
    """
    + PROPOSAL_FIELDS
    + """
          }
        }
        ... on ClientProblem {
          code
          message
          field
        }
      }
    }
"""
)

REREVIEW_PROPOSAL = (
    """
    mutation Rereview($input: RereviewFinancialProposalInput!) {
      rereviewFinancialProposal(input: $input) {
        __typename
        ... on ReviewFinancialProposalSuccess {
          proposal {
    """
    + PROPOSAL_FIELDS
    + """
          }
        }
        ... on ClientProblem {
          code
          message
          field
        }
      }
    }
"""
)

PROPOSAL_QUEUE = (
    """
    query Queue($status: ProposalStatusValue) {
      financialEventProposals(status: $status) {
    """
    + PROPOSAL_FIELDS
    + """
      }
    }
"""
)

IMPORT_KEEP_NOTE = (
    """
    mutation ImportKeep($input: ImportGoogleKeepNoteInput!) {
      importGoogleKeepNote(input: $input) {
        __typename
        ... on ImportGoogleKeepNoteSuccess {
          ignored
          proposal {
    """
    + PROPOSAL_FIELDS
    + """
          }
        }
        ... on ClientProblem {
          code
          message
          field
        }
      }
    }
"""
)

IMPORT_BANK_STATEMENT = (
    """
    mutation ImportStatement($input: ImportBankStatementInput!) {
      importBankStatement(input: $input) {
        __typename
        ... on ImportBankStatementSuccess {
          proposal {
    """
    + PROPOSAL_FIELDS
    + """
          }
        }
        ... on ClientProblem {
          code
          message
          field
        }
      }
    }
"""
)


def _xlsx_document_base64() -> str:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Statement"
    sheet.append(["Date", "Description", "Debit", "Credit"])
    sheet.append(["2026-07-24", "UPI grocery payment", 450, None])
    stream = io.BytesIO()
    workbook.save(stream)
    workbook.close()
    return base64.b64encode(stream.getvalue()).decode("ascii")


async def _seed_owner(database: Database) -> None:
    async with database.session_factory()() as session, session.begin():
        session.add(
            User(
                id=DEFAULT_DEV_USER_ID,
                email="proposal-graphql@example.test",
                name="Proposal GraphQL",
                default_currency="INR",
                timezone="Asia/Kolkata",
            )
        )


@pytest.mark.database
@pytest.mark.asyncio
async def test_graphql_note_review_updates_queue_and_canonical_target(
    isolated_database: Database,
    database_api_app: FastAPI,
) -> None:
    await _seed_owner(isolated_database)
    database_api_app.state.structured_provider = MockStructuredProvider(
        [
            {
                "event_kind": "expense",
                "amount": "249.0000",
                "currency": "INR",
                "description": "Music subscription",
                "occurred_at": "2026-07-24T10:00:00+05:30",
                "merchant_name": "Example Music",
                "category_hint": "Entertainment",
                "tags": ["subscription", "music"],
                "confidence": "0.9300",
            }
        ]
    )
    transport = ASGITransport(app=database_api_app)
    variables = {
        "input": {
            "note": "Paid ₹249 for music subscription today",
            "sourceTimestamp": datetime(2026, 7, 24, 4, 30, tzinfo=UTC).isoformat(),
            "clientRequestId": str(REQUEST_ID),
            "labels": ["Personal"],
        }
    }

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        submitted = await client.post(
            "/graphql",
            json={"query": SUBMIT_NOTE, "variables": variables},
        )
        pending = await client.post(
            "/graphql",
            json={"query": PROPOSAL_QUEUE, "variables": {"status": "NEEDS_REVIEW"}},
        )
        proposal_id = submitted.json()["data"]["submitFinancialNote"]["proposal"]["id"]
        approved = await client.post(
            "/graphql",
            json={
                "query": REVIEW_PROPOSAL,
                "variables": {"id": proposal_id},
            },
        )
        empty_queue = await client.post(
            "/graphql",
            json={"query": PROPOSAL_QUEUE, "variables": {"status": "NEEDS_REVIEW"}},
        )
        reviewed = await client.post(
            "/graphql",
            json={"query": PROPOSAL_QUEUE, "variables": {"status": "APPROVED"}},
        )

    submit_payload = submitted.json()
    assert "errors" not in submit_payload
    proposal = submit_payload["data"]["submitFinancialNote"]["proposal"]
    assert submit_payload["data"]["submitFinancialNote"]["__typename"] == (
        "SubmitFinancialNoteSuccess"
    )
    assert proposal["source"] == "MANUAL_NOTE"
    assert proposal["eventKind"] == "EXPENSE"
    assert proposal["amount"] == "249.0000"
    assert proposal["status"] == "NEEDS_REVIEW"
    assert proposal["tags"] == ["subscription", "music"]
    assert proposal["canonicalTargetId"] is None
    assert pending.json()["data"]["financialEventProposals"] == [proposal]

    approved_proposal = approved.json()["data"]["approveFinancialProposal"]["proposal"]
    assert approved_proposal["status"] == "APPROVED"
    assert approved_proposal["canonicalTargetType"] == "transaction"
    assert approved_proposal["canonicalTargetId"] is not None
    assert empty_queue.json()["data"]["financialEventProposals"] == []
    assert reviewed.json()["data"]["financialEventProposals"] == [approved_proposal]


@pytest.mark.database
@pytest.mark.asyncio
async def test_graphql_rereview_refreshes_pending_proposal_with_comment(
    isolated_database: Database,
    database_api_app: FastAPI,
) -> None:
    await _seed_owner(isolated_database)
    database_api_app.state.structured_provider = MockStructuredProvider(
        [
            {
                "event_kind": "expense",
                "amount": "450.0000",
                "currency": "INR",
                "description": "Airport cab",
                "occurred_at": "2026-07-24T10:00:00+05:30",
                "merchant_name": "Example Cabs",
                "category_hint": "Travel",
                "tags": ["cab"],
                "confidence": "0.9000",
            },
            {
                "event_kind": "refund",
                "amount": "450.0000",
                "currency": "INR",
                "description": "Cab refund from Example Cabs",
                "occurred_at": "2026-07-25T10:00:00+05:30",
                "merchant_name": "Example Cabs",
                "category_hint": "Travel",
                "tags": ["refund", "cab"],
                "confidence": "0.9400",
            },
        ]
    )
    transport = ASGITransport(app=database_api_app)
    variables = {
        "input": {
            "note": "Paid ₹450 for airport cab",
            "sourceTimestamp": datetime(2026, 7, 24, 4, 30, tzinfo=UTC).isoformat(),
            "clientRequestId": str(REQUEST_ID),
        }
    }

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        submitted = await client.post(
            "/graphql",
            json={"query": SUBMIT_NOTE, "variables": variables},
        )
        proposal_id = submitted.json()["data"]["submitFinancialNote"]["proposal"]["id"]
        rereviewed = await client.post(
            "/graphql",
            json={
                "query": REREVIEW_PROPOSAL,
                "variables": {
                    "input": {
                        "id": proposal_id,
                        "comment": "This was refunded next day. Refresh suggestion.",
                    }
                },
            },
        )
        pending = await client.post(
            "/graphql",
            json={"query": PROPOSAL_QUEUE, "variables": {"status": "NEEDS_REVIEW"}},
        )

    payload = rereviewed.json()
    assert "errors" not in payload
    result = payload["data"]["rereviewFinancialProposal"]
    assert result["__typename"] == "ReviewFinancialProposalSuccess"
    proposal = result["proposal"]
    assert proposal["eventKind"] == "REFUND"
    assert proposal["description"] == "Cab refund from Example Cabs"
    assert proposal["reviewComment"] == "This was refunded next day. Refresh suggestion."
    assert proposal["reviewIteration"] == 2
    assert proposal["status"] == "NEEDS_REVIEW"
    assert pending.json()["data"]["financialEventProposals"] == [proposal]


@pytest.mark.database
@pytest.mark.asyncio
async def test_graphql_bank_statement_import_queues_proposal(
    isolated_database: Database,
    database_api_app: FastAPI,
) -> None:
    await _seed_owner(isolated_database)
    database_api_app.state.structured_provider = MockStructuredProvider(
        [
            {
                "event_kind": "expense",
                "amount": "450.0000",
                "currency": "INR",
                "description": "UPI grocery payment",
                "occurred_at": "2026-07-24T10:00:00+05:30",
                "merchant_name": "Example Store",
                "category_hint": "Groceries",
                "tags": ["bank-statement", "grocery"],
                "confidence": "0.9200",
            }
        ]
    )
    transport = ASGITransport(app=database_api_app)

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/graphql",
            json={
                "query": IMPORT_BANK_STATEMENT,
                "variables": {
                    "input": {
                        "filename": "statement.xlsx",
                        "contentBase64": _xlsx_document_base64(),
                        "password": None,
                    }
                },
            },
        )

    payload = response.json()
    assert "errors" not in payload
    result = payload["data"]["importBankStatement"]
    assert result["__typename"] == "ImportBankStatementSuccess"
    assert result["proposal"]["source"] == "MANUAL_NOTE"
    assert result["proposal"]["eventKind"] == "EXPENSE"
    assert result["proposal"]["status"] == "NEEDS_REVIEW"
    assert result["proposal"]["description"] == "UPI grocery payment"


@pytest.mark.database
@pytest.mark.asyncio
async def test_graphql_disabled_provider_returns_typed_problem_and_retains_raw_note(
    isolated_database: Database,
    database_api_app: FastAPI,
) -> None:
    await _seed_owner(isolated_database)
    transport = ASGITransport(app=database_api_app)

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/graphql",
            json={
                "query": SUBMIT_NOTE,
                "variables": {
                    "input": {
                        "note": "Paid ₹10 for tea",
                        "sourceTimestamp": datetime.now(UTC).isoformat(),
                        "clientRequestId": str(REQUEST_ID),
                    }
                },
            },
        )

    payload = response.json()
    assert "errors" not in payload
    assert payload["data"]["submitFinancialNote"] == {
        "__typename": "ValidationProblem",
        "code": "AI_PROVIDER_DISABLED",
        "message": "Structured AI extraction is disabled.",
        "field": None,
    }


@pytest.mark.database
@pytest.mark.asyncio
async def test_graphql_keep_takeout_import_minimizes_and_queues_note(
    isolated_database: Database,
    database_api_app: FastAPI,
) -> None:
    await _seed_owner(isolated_database)
    database_api_app.state.structured_provider = MockStructuredProvider(
        [
            {
                "event_kind": "receivable",
                "amount": "800.0000",
                "currency": "INR",
                "description": "Cab fare lent to Priya",
                "occurred_at": "2026-07-24T10:00:00+05:30",
                "due_date": "2026-07-31",
                "counterparty": "Priya",
                "category_hint": "Travel",
                "tags": ["friend", "cab"],
                "confidence": "0.9400",
            }
        ]
    )
    transport = ASGITransport(app=database_api_app)
    document = json.dumps(
        {
            "title": "Trip expense",
            "textContent": "Lent Priya ₹800 for an airport cab",
            "labels": [{"name": "Travel"}],
            "userEditedTimestampUsec": "1784881800000000",
            "attachments": [{"filePath": "private-receipt.jpg"}],
        }
    )

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/graphql",
            json={
                "query": IMPORT_KEEP_NOTE,
                "variables": {
                    "input": {
                        "filename": "Trip expense.json",
                        "content": document,
                    }
                },
            },
        )

    payload = response.json()
    assert "errors" not in payload
    result = payload["data"]["importGoogleKeepNote"]
    assert result["__typename"] == "ImportGoogleKeepNoteSuccess"
    assert result["ignored"] is False
    assert result["proposal"]["source"] == "GOOGLE_KEEP_TAKEOUT"
    assert result["proposal"]["eventKind"] == "RECEIVABLE"
    assert result["proposal"]["status"] == "NEEDS_REVIEW"
