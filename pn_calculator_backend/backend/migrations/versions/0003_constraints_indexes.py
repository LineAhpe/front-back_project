"""db constraints and indexes

Revision ID: 0003_constraints_indexes
Revises: 0002_telegram_bind_tokens
Create Date: 2026-01-14 00:00:00
"""

from alembic import op
import sqlalchemy as sa

revision = "0003_constraints_indexes"
down_revision = "0002_telegram_bind_tokens"
branch_labels = None
depends_on = None


def upgrade():
    # Replace non-unique index with unique partial index for telegram_chat_id.
    op.drop_index("ix_users_telegram_chat_id", table_name="users")
    op.create_index(
        "uq_users_telegram_chat_id",
        "users",
        ["telegram_chat_id"],
        unique=True,
        postgresql_where=sa.text("telegram_chat_id IS NOT NULL AND telegram_chat_id <> ''"),
    )

    # Add stronger CHECK constraints for component amounts.
    op.create_check_constraint(
        "ck_component_amounts",
        "pn_order_components",
        "(type IN ('dextrose','amino_acids') AND grams IS NOT NULL AND grams >= 0 AND ml IS NULL) OR "
        "(type = 'lipids' AND ml IS NOT NULL AND ml >= 0 AND grams IS NULL)",
    )

    op.create_check_constraint(
        "ck_admin_amounts",
        "pn_administrations",
        "(type IN ('dextrose','amino_acids') AND grams IS NOT NULL AND grams >= 0 AND (ml IS NULL OR ml = 0)) OR "
        "(type = 'lipids' AND ml IS NOT NULL AND ml >= 0 AND (grams IS NULL OR grams = 0))",
    )


def downgrade():
    op.drop_constraint("ck_admin_amounts", "pn_administrations", type_="check")
    op.drop_constraint("ck_component_amounts", "pn_order_components", type_="check")

    op.drop_index("uq_users_telegram_chat_id", table_name="users")
    op.create_index("ix_users_telegram_chat_id", "users", ["telegram_chat_id"])
