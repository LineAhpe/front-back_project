"""initial schema

Revision ID: 0001_initial
Revises: 
Create Date: 2026-01-13 00:00:00

"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("email", sa.String(length=200), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("telegram_chat_id", sa.String(length=64), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )
    op.create_index("ix_users_email", "users", ["email"])
    op.create_index("ix_users_role", "users", ["role"])

    op.create_table(
        "patients",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("dob", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "patient_user_links",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("patients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("relation", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("relation IN ('doctor','nurse','patient')", name="ck_relation_type"),
        sa.UniqueConstraint("patient_id", "user_id", "relation", name="uq_patient_user_relation"),
    )
    op.create_index("ix_patient_user_links_patient_id", "patient_user_links", ["patient_id"])
    op.create_index("ix_patient_user_links_user_id", "patient_user_links", ["user_id"])

    op.create_table(
        "lipid_emulsions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("kcal_per_ml", sa.Numeric(10, 3), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("name", name="uq_lipid_emulsions_name"),
    )

    op.create_table(
        "pn_orders",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("patients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("ordered_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default=sa.text("'draft'")),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("patient_id", "day", name="uq_pn_order_patient_day"),
    )
    op.create_index("ix_pn_orders_patient_id", "pn_orders", ["patient_id"])
    op.create_index("ix_pn_orders_day", "pn_orders", ["day"])
    op.create_index("ix_pn_orders_status", "pn_orders", ["status"])

    op.create_table(
        "pn_order_components",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("pn_orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("type", sa.String(length=20), nullable=False),
        sa.Column("grams", sa.Numeric(12, 3), nullable=True),
        sa.Column("ml", sa.Numeric(12, 3), nullable=True),
        sa.Column("lipid_emulsion_id", sa.Integer(), sa.ForeignKey("lipid_emulsions.id"), nullable=True),
        sa.Column("kcal_per_ml_override", sa.Numeric(10, 3), nullable=True),
        sa.CheckConstraint("type IN ('dextrose','amino_acids','lipids')", name="ck_component_type"),
    )
    op.create_index("ix_pn_order_components_order_id", "pn_order_components", ["order_id"])

    op.create_table(
        "pn_administrations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("pn_orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("recorded_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("type", sa.String(length=20), nullable=False),
        sa.Column("grams", sa.Numeric(12, 3), nullable=True),
        sa.Column("ml", sa.Numeric(12, 3), nullable=True),
        sa.Column("lipid_emulsion_id", sa.Integer(), sa.ForeignKey("lipid_emulsions.id"), nullable=True),
        sa.Column("kcal_per_ml_override", sa.Numeric(10, 3), nullable=True),
        sa.Column("rate_ml_per_h", sa.Numeric(12, 3), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.CheckConstraint("type IN ('dextrose','amino_acids','lipids')", name="ck_admin_type"),
    )
    op.create_index("ix_pn_administrations_order_id", "pn_administrations", ["order_id"])
    op.create_index("ix_pn_administrations_recorded_at", "pn_administrations", ["recorded_at"])

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("actor_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("entity_type", sa.String(length=80), nullable=False),
        sa.Column("entity_id", sa.Integer(), nullable=True),
        sa.Column("payload_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_logs_actor_user_id", "audit_logs", ["actor_user_id"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])
    op.create_index("ix_audit_logs_entity_type", "audit_logs", ["entity_type"])
    op.create_index("ix_audit_logs_entity_id", "audit_logs", ["entity_id"])
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])

def downgrade():
    op.drop_index("ix_audit_logs_created_at", table_name="audit_logs")
    op.drop_index("ix_audit_logs_entity_id", table_name="audit_logs")
    op.drop_index("ix_audit_logs_entity_type", table_name="audit_logs")
    op.drop_index("ix_audit_logs_action", table_name="audit_logs")
    op.drop_index("ix_audit_logs_actor_user_id", table_name="audit_logs")
    op.drop_table("audit_logs")

    op.drop_index("ix_pn_administrations_recorded_at", table_name="pn_administrations")
    op.drop_index("ix_pn_administrations_order_id", table_name="pn_administrations")
    op.drop_table("pn_administrations")

    op.drop_index("ix_pn_order_components_order_id", table_name="pn_order_components")
    op.drop_table("pn_order_components")

    op.drop_index("ix_pn_orders_status", table_name="pn_orders")
    op.drop_index("ix_pn_orders_day", table_name="pn_orders")
    op.drop_index("ix_pn_orders_patient_id", table_name="pn_orders")
    op.drop_table("pn_orders")

    op.drop_table("lipid_emulsions")

    op.drop_index("ix_patient_user_links_user_id", table_name="patient_user_links")
    op.drop_index("ix_patient_user_links_patient_id", table_name="patient_user_links")
    op.drop_table("patient_user_links")

    op.drop_table("patients")

    op.drop_index("ix_users_role", table_name="users")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
