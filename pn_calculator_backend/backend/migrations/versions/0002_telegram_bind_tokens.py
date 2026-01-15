"""telegram bind tokens

Revision ID: 0002_telegram_bind_tokens
Revises: 0001_initial
Create Date: 2026-01-13 00:00:00
"""

from alembic import op
import sqlalchemy as sa

revision = "0002_telegram_bind_tokens"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table(
        "telegram_bind_tokens",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("patients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token", sa.String(length=64), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("used_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("used_telegram_chat_id", sa.String(length=64), nullable=True),
        sa.Column("used_telegram_user_id", sa.String(length=64), nullable=True),
        sa.UniqueConstraint("token", name="uq_telegram_bind_tokens_token"),
    )
    op.create_index("ix_telegram_bind_tokens_patient_id", "telegram_bind_tokens", ["patient_id"])
    op.create_index("ix_telegram_bind_tokens_token", "telegram_bind_tokens", ["token"])
    op.create_index("ix_telegram_bind_tokens_created_by_user_id", "telegram_bind_tokens", ["created_by_user_id"])
    op.create_index("ix_telegram_bind_tokens_used_by_user_id", "telegram_bind_tokens", ["used_by_user_id"])

    # Helpful index for bot lookup
    op.create_index("ix_users_telegram_chat_id", "users", ["telegram_chat_id"])

def downgrade():
    op.drop_index("ix_users_telegram_chat_id", table_name="users")

    op.drop_index("ix_telegram_bind_tokens_used_by_user_id", table_name="telegram_bind_tokens")
    op.drop_index("ix_telegram_bind_tokens_created_by_user_id", table_name="telegram_bind_tokens")
    op.drop_index("ix_telegram_bind_tokens_token", table_name="telegram_bind_tokens")
    op.drop_index("ix_telegram_bind_tokens_patient_id", table_name="telegram_bind_tokens")
    op.drop_table("telegram_bind_tokens")
