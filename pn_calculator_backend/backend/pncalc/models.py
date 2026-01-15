from __future__ import annotations

from datetime import datetime, date
from decimal import Decimal
from sqlalchemy import (
    Index, text,
    CheckConstraint, UniqueConstraint, ForeignKey, String, Date, DateTime, Numeric,
    Integer, Text, Boolean
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .extensions import db

# -----------------------
# Core users / access
# -----------------------
class User(db.Model):
    __tablename__ = "users"
    __table_args__ = (
        Index(
            "uq_users_telegram_chat_id",
            "telegram_chat_id",
            unique=True,
            postgresql_where=text("telegram_chat_id IS NOT NULL AND telegram_chat_id <> ''"),
        ),
    )


    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str] = mapped_column(String(200), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)

    # doctor | nurse | patient | admin
    role: Mapped[str] = mapped_column(String(20), nullable=False, index=True)

    telegram_chat_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    patient_links: Mapped[list["PatientUserLink"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class Patient(db.Model):
    __tablename__ = "patients"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    dob: Mapped[date | None] = mapped_column(Date, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    orders: Mapped[list["PNOrder"]] = relationship(back_populates="patient", cascade="all, delete-orphan")
    links: Mapped[list["PatientUserLink"]] = relationship(back_populates="patient", cascade="all, delete-orphan")


class PatientUserLink(db.Model):
    __tablename__ = "patient_user_links"
    __table_args__ = (
        UniqueConstraint("patient_id", "user_id", "relation", name="uq_patient_user_relation"),
        CheckConstraint("relation IN ('doctor','nurse','patient')", name="ck_relation_type"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    relation: Mapped[str] = mapped_column(String(20), nullable=False)  # doctor|nurse|patient

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    patient: Mapped["Patient"] = relationship(back_populates="links")
    user: Mapped["User"] = relationship(back_populates="patient_links")


# -----------------------
# Dictionaries
# -----------------------
class LipidEmulsion(db.Model):
    __tablename__ = "lipid_emulsions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    kcal_per_ml: Mapped[Decimal] = mapped_column(Numeric(10, 3), nullable=False)  # K

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)




class TelegramBindToken(db.Model):
    __tablename__ = "telegram_bind_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    token: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    created_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    used_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    used_telegram_chat_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    used_telegram_user_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    def is_active(self) -> bool:
        return self.used_at is None and self.expires_at > datetime.utcnow()


# -----------------------
# PN Orders (plan) and Administration (fact)
# -----------------------
class PNOrder(db.Model):
    __tablename__ = "pn_orders"
    __table_args__ = (
        UniqueConstraint("patient_id", "day", name="uq_pn_order_patient_day"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    patient: Mapped["Patient"] = relationship(back_populates="orders")

    ordered_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    ordered_by: Mapped["User"] = relationship()

    day: Mapped[date] = mapped_column(Date, nullable=False, index=True)

    # draft|approved|cancelled|completed
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft", index=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    components: Mapped[list["PNOrderComponent"]] = relationship(back_populates="order", cascade="all, delete-orphan")
    administrations: Mapped[list["PNAdministration"]] = relationship(back_populates="order", cascade="all, delete-orphan")


class PNOrderComponent(db.Model):
    __tablename__ = "pn_order_components"
    __table_args__ = (
        CheckConstraint("type IN ('dextrose','amino_acids','lipids')", name="ck_component_type"),
        CheckConstraint(
            "(type IN ('dextrose','amino_acids') AND grams IS NOT NULL AND grams >= 0 AND ml IS NULL) OR "
            "(type = 'lipids' AND ml IS NOT NULL AND ml >= 0 AND grams IS NULL)",
            name="ck_component_amounts",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("pn_orders.id", ondelete="CASCADE"), nullable=False, index=True)
    order: Mapped["PNOrder"] = relationship(back_populates="components")

    type: Mapped[str] = mapped_column(String(20), nullable=False)

    grams: Mapped[Decimal | None] = mapped_column(Numeric(12, 3), nullable=True)  # for dextrose & amino_acids
    ml: Mapped[Decimal | None] = mapped_column(Numeric(12, 3), nullable=True)     # for lipids

    lipid_emulsion_id: Mapped[int | None] = mapped_column(ForeignKey("lipid_emulsions.id"), nullable=True)
    lipid_emulsion: Mapped["LipidEmulsion"] = relationship()

    kcal_per_ml_override: Mapped[Decimal | None] = mapped_column(Numeric(10, 3), nullable=True)


class PNAdministration(db.Model):
    __tablename__ = "pn_administrations"
    __table_args__ = (
        CheckConstraint("type IN ('dextrose','amino_acids','lipids')", name="ck_admin_type"),
        CheckConstraint(
            "(type IN ('dextrose','amino_acids') AND grams IS NOT NULL AND grams >= 0 AND (ml IS NULL OR ml = 0)) OR "
            "(type = 'lipids' AND ml IS NOT NULL AND ml >= 0 AND (grams IS NULL OR grams = 0))",
            name="ck_admin_amounts",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    order_id: Mapped[int] = mapped_column(ForeignKey("pn_orders.id", ondelete="CASCADE"), nullable=False, index=True)
    order: Mapped["PNOrder"] = relationship(back_populates="administrations")

    recorded_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    recorded_by: Mapped["User"] = relationship()

    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, nullable=False, index=True)

    type: Mapped[str] = mapped_column(String(20), nullable=False)
    grams: Mapped[Decimal | None] = mapped_column(Numeric(12, 3), nullable=True)
    ml: Mapped[Decimal | None] = mapped_column(Numeric(12, 3), nullable=True)

    lipid_emulsion_id: Mapped[int | None] = mapped_column(ForeignKey("lipid_emulsions.id"), nullable=True)
    lipid_emulsion: Mapped["LipidEmulsion"] = relationship()

    kcal_per_ml_override: Mapped[Decimal | None] = mapped_column(Numeric(10, 3), nullable=True)

    rate_ml_per_h: Mapped[Decimal | None] = mapped_column(Numeric(12, 3), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


# -----------------------
# Audit log (minimal)
# -----------------------
class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    actor: Mapped["User | None"] = relationship()

    action: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)

    payload_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, nullable=False, index=True)
