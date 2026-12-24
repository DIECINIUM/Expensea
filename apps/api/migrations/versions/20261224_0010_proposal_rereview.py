"""Add reviewer comments and proposal re-review iteration tracking.

Revision ID: 20261224_0010
Revises: 20261011_0009
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261224_0010"
down_revision: str | None = "20261011_0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "financial_event_proposals",
        sa.Column("review_comment", sa.String(length=500), nullable=True),
    )
    op.add_column(
        "financial_event_proposals",
        sa.Column(
            "review_iteration",
            sa.Integer(),
            server_default=sa.text("1"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        op.f("ck_financial_event_proposals_review_comment_not_blank_when_present"),
        "financial_event_proposals",
        "review_comment IS NULL OR char_length(btrim(review_comment)) > 0",
    )
    op.create_check_constraint(
        op.f("ck_financial_event_proposals_review_iteration_minimum"),
        "financial_event_proposals",
        "review_iteration >= 1",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_financial_event_proposals_review_iteration_minimum"),
        "financial_event_proposals",
        type_="check",
    )
    op.drop_constraint(
        op.f("ck_financial_event_proposals_review_comment_not_blank_when_present"),
        "financial_event_proposals",
        type_="check",
    )
    op.drop_column("financial_event_proposals", "review_iteration")
    op.drop_column("financial_event_proposals", "review_comment")
