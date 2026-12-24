"""Bank statement upload parser contract tests."""

import io

import pytest
from openpyxl import Workbook
from pypdf import PdfWriter

from app.connectors.bank_statement import (
    MAX_BANK_STATEMENT_DOCUMENT_BYTES,
    bank_statement_identity,
    extract_bank_statement_text,
)
from app.ingestion.errors import ConnectorContentError


def _xlsx_document() -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Statement"
    sheet.append(["Date", "Description", "Debit", "Credit"])
    sheet.append(["2026-07-24", "UPI grocery payment", 450, None])
    stream = io.BytesIO()
    workbook.save(stream)
    workbook.close()
    return stream.getvalue()


def _encrypted_pdf(password: str) -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.encrypt(password)
    stream = io.BytesIO()
    writer.write(stream)
    return stream.getvalue()


def test_xlsx_statement_extracts_readable_rows() -> None:
    extracted = extract_bank_statement_text(
        "statement.xlsx",
        _xlsx_document(),
        password=None,
    )
    assert "[Sheet] Statement" in extracted
    assert "UPI grocery payment" in extracted


def test_pdf_statement_requires_password_when_encrypted() -> None:
    with pytest.raises(ConnectorContentError) as exc_info:
        extract_bank_statement_text(
            "statement.pdf",
            _encrypted_pdf("secret123"),
            password=None,
        )
    assert exc_info.value.code == "BANK_STATEMENT_PASSWORD_REQUIRED"


def test_pdf_statement_rejects_invalid_password() -> None:
    with pytest.raises(ConnectorContentError) as exc_info:
        extract_bank_statement_text(
            "statement.pdf",
            _encrypted_pdf("secret123"),
            password="wrong-password",
        )
    assert exc_info.value.code == "BANK_STATEMENT_PASSWORD_INVALID"


def test_statement_rejects_unsupported_extension() -> None:
    with pytest.raises(ConnectorContentError) as exc_info:
        extract_bank_statement_text(
            "statement.txt",
            b"plain text",
            password=None,
        )
    assert exc_info.value.code == "BANK_STATEMENT_TYPE_UNSUPPORTED"


def test_statement_rejects_oversized_document() -> None:
    with pytest.raises(ConnectorContentError) as exc_info:
        extract_bank_statement_text(
            "statement.pdf",
            b"x" * (MAX_BANK_STATEMENT_DOCUMENT_BYTES + 1),
            password=None,
        )
    assert exc_info.value.code == "BANK_STATEMENT_TOO_LARGE"


def test_statement_identity_is_stable() -> None:
    content = _xlsx_document()
    first = bank_statement_identity("statement.xlsx", content)
    second = bank_statement_identity("statement.xlsx", content)
    assert first == second
