from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, date, timedelta
from decimal import Decimal
from functools import wraps

from flask import Blueprint, request, abort, jsonify, render_template_string
from sqlalchemy.exc import IntegrityError

from flask_jwt_extended import (
    create_access_token, jwt_required, get_jwt_identity, verify_jwt_in_request
)

from .extensions import db
from .models import (
    TelegramBindToken,
    User, Patient, PatientUserLink, LipidEmulsion,
    PNOrder, PNOrderComponent, PNAdministration, AuditLog
)
from .security import hash_password, verify_password
from .calculations import aggregate_kcal
from .pn_service import patient_view_for_order, summary_for_order, completion_percent, compute_order_kcal

api_bp = Blueprint("api", __name__)

# -----------------------
# helpers / auth
# -----------------------
def dec(v) -> Decimal | None:
    if v is None:
        return None
    return Decimal(str(v))


def _create_administrations(u: User, order: PNOrder, payload):
    """Shared implementation for recording PN administrations (fact)."""
    items = payload if isinstance(payload, list) else [payload]
    if not items:
        abort(400, description="Empty payload")

    created = []
    for item in items:
        t = (item.get("type") or "").strip()
        grams = item.get("grams")
        ml = item.get("ml")
        lipid_emulsion_id = item.get("lipid_emulsion_id")
        kcal_per_ml_override = item.get("kcal_per_ml_override")
        rate = item.get("rate_ml_per_h")
        note = item.get("note")

        if t not in ("dextrose", "amino_acids", "lipids"):
            abort(400, description="type must be one of: dextrose, amino_acids, lipids")

        if t in ("dextrose", "amino_acids") and grams is None:
            abort(400, description="grams is required for dextrose/amino_acids")
        if t == "lipids" and ml is None:
            abort(400, description="ml is required for lipids")

        emulsion = None
        if lipid_emulsion_id is not None:
            emulsion = db.session.get(LipidEmulsion, int(lipid_emulsion_id))
            if not emulsion:
                abort(400, description=f"lipid_emulsion_id {lipid_emulsion_id} not found")

        a = PNAdministration(
            order_id=order.id,
            recorded_by_user_id=u.id,
            type=t,
            grams=dec(grams),
            ml=dec(ml),
            lipid_emulsion_id=emulsion.id if emulsion else None,
            kcal_per_ml_override=dec(kcal_per_ml_override),
            rate_ml_per_h=dec(rate),
            note=note,
        )
        db.session.add(a)
        db.session.flush()
        created.append(a.id)

    db.session.commit()
    log_action(u.id, "add_administrations", "pn_orders", order.id, {"created_ids": created})
    return {"created_ids": created}, 201
def parse_date(s: str) -> date:
    return date.fromisoformat(s)

def log_action(actor_user_id: int | None, action: str, entity_type: str, entity_id: int | None, payload: dict | None = None):
    try:
        rec = AuditLog(
            actor_user_id=actor_user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            payload_json=json.dumps(payload, ensure_ascii=False) if payload is not None else None,
            created_at=datetime.utcnow(),
        )
        db.session.add(rec)
        db.session.commit()
    except Exception:
        db.session.rollback()

def current_user() -> User | None:
    # 1) JWT if present
    try:
        verify_jwt_in_request(optional=True)
        uid = get_jwt_identity()
        if uid is not None:
            u = db.session.get(User, int(uid))
            return u if u and u.is_active else None
    except Exception:
        # ignore JWT errors here; handled by endpoints that require jwt_required
        pass

    # 2) dev header auth fallback
    from flask import current_app
    if not current_app.config.get("ALLOW_DEV_HEADER_AUTH", False):
        return None
    user_id = request.headers.get("X-User-Id")
    if not user_id:
        return None
    try:
        uid = int(user_id)
    except ValueError:
        return None
    u = db.session.get(User, uid)
    return u if u and u.is_active else None


def require_bot_secret():
    """Simple shared-secret auth for Telegram bot -> backend calls."""
    expected = current_app.config.get("TELEGRAM_BOT_SECRET")
    if not expected:
        abort(500, description="TELEGRAM_BOT_SECRET is not configured")
    provided = request.headers.get("X-Bot-Secret") or ""
    if provided != expected:
        abort(401, description="invalid bot secret")
def require_roles(*roles: str):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            u = current_user()
            if u is None:
                abort(401, description="Unauthorized: provide Bearer JWT or (dev) X-User-Id.")
            if u.role not in roles:
                abort(403, description=f"Requires role in {roles}. Current role: {u.role}")
            return fn(u, *args, **kwargs)
        return wrapper
    return decorator

def has_patient_access(u: User, patient_id: int) -> bool:
    if u.role == "admin":
        return True
    # linked?
    q = PatientUserLink.query.filter_by(patient_id=patient_id, user_id=u.id).first()
    return q is not None

def require_patient_access(fn):
    @wraps(fn)
    def wrapper(u: User, patient_id: int, *args, **kwargs):
        if not has_patient_access(u, patient_id):
            abort(403, description="No access to this patient.")
        return fn(u, patient_id, *args, **kwargs)
    return wrapper

def lipid_kcal_per_ml(emulsion: LipidEmulsion | None, override: Decimal | None) -> Decimal | None:
    if override is not None:
        return override
    if emulsion is not None:
        return Decimal(str(emulsion.kcal_per_ml))
    return None

def order_component_to_row(c: PNOrderComponent) -> dict:
    return {
        "type": c.type,
        "grams": Decimal(str(c.grams)) if c.grams is not None else None,
        "ml": Decimal(str(c.ml)) if c.ml is not None else None,
        "kcal_per_ml": lipid_kcal_per_ml(c.lipid_emulsion, Decimal(str(c.kcal_per_ml_override)) if c.kcal_per_ml_override is not None else None),
    }

def admin_to_row(a: PNAdministration) -> dict:
    return {
        "type": a.type,
        "grams": Decimal(str(a.grams)) if a.grams is not None else None,
        "ml": Decimal(str(a.ml)) if a.ml is not None else None,
        "kcal_per_ml": lipid_kcal_per_ml(a.lipid_emulsion, Decimal(str(a.kcal_per_ml_override)) if a.kcal_per_ml_override is not None else None),
    }


# -----------------------
# health
# -----------------------
@api_bp.get("/health")
def health():
    return {"ok": True}

# -----------------------
# OpenAPI / Swagger UI
# -----------------------
@api_bp.get("/openapi.json")
def openapi_json():
    """Static OpenAPI 3.0 spec."""
    from pathlib import Path
    spec_path = Path(__file__).with_name("openapi.json")
    return jsonify(json.loads(spec_path.read_text(encoding="utf-8")))

@api_bp.get("/docs")
def swagger_ui():
    """Swagger UI (no extra deps, uses CDN)."""
    html = """<!doctype html>
<html>
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>Документация API (Swagger)</title>
    <link rel="stylesheet" href="https://unpkg.com/swagger-ui-dist@5/swagger-ui.css" />
    <style>
      body { margin: 0; }
    </style>
  </head>
  <body>
    <div id="swagger-ui"></div>
    <script src="https://unpkg.com/swagger-ui-dist@5/swagger-ui-bundle.js"></script>
    <script>
      window.ui = SwaggerUIBundle({
        url: "/openapi.json",
        dom_id: "#swagger-ui",
        deepLinking: true,
        persistAuthorization: true
      });
    </script>
  </body>
</html>"""
    return render_template_string(html)

# -----------------------
# auth
# -----------------------
@api_bp.post("/auth/bootstrap-admin")
def bootstrap_admin():
    """Create the very first admin account (only if there is no admin yet)."""
    existing = User.query.filter_by(role="admin").first()
    if existing:
        abort(409, description="Admin already exists. Use /auth/login.")
    data = request.get_json(force=True)
    full_name = data.get("full_name")
    email = data.get("email")
    password = data.get("password")
    if not full_name or not email or not password:
        abort(400, description="full_name, email, password are required")
    if User.query.filter_by(email=email).first():
        abort(409, description="Email already exists")
    u = User(full_name=full_name, email=email, password_hash=hash_password(password), role="admin")
    db.session.add(u)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        abort(409, description="Integrity error (email or telegram_chat_id already exists)")
    log_action(u.id, "bootstrap_admin", "users", u.id, {"email": email})
    return {"id": u.id, "email": u.email, "role": u.role}, 201

@api_bp.post("/auth/login")
def login():
    data = request.get_json(force=True)
    email = data.get("email")
    password = data.get("password")
    if not email or not password:
        abort(400, description="email and password are required")
    u = User.query.filter_by(email=email).first()
    if not u or not u.is_active or not verify_password(password, u.password_hash):
        abort(401, description="Invalid credentials")
    token = create_access_token(identity=str(u.id))
    log_action(u.id, "login", "users", u.id, None)
    return {"access_token": token, "user": {"id": u.id, "full_name": u.full_name, "email": u.email, "role": u.role}}

# -----------------------
# users (admin)
# -----------------------
@api_bp.post("/users")
@require_roles("admin")
def create_user(admin: User):
    data = request.get_json(force=True)
    full_name = data.get("full_name")
    email = data.get("email")
    password = data.get("password")
    role = data.get("role")
    telegram_chat_id = (data.get("telegram_chat_id") or "").strip() or None

    if not full_name or not email or not password or not role:
        abort(400, description="full_name, email, password, role are required")
    if role not in ("doctor", "nurse", "patient", "admin"):
        abort(400, description="role must be one of: doctor, nurse, patient, admin")
    if User.query.filter_by(email=email).first():
        abort(409, description="Email already exists")

    u = User(
        full_name=full_name,
        email=email,
        password_hash=hash_password(password),
        role=role,
        telegram_chat_id=telegram_chat_id,
        is_active=True,
    )
    db.session.add(u)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        abort(409, description="Integrity error (email or telegram_chat_id already exists)")
    log_action(admin.id, "create_user", "users", u.id, {"role": role, "email": email})
    return {"id": u.id, "full_name": u.full_name, "email": u.email, "role": u.role}, 201

@api_bp.get("/users")
@require_roles("admin")
def list_users(admin: User):
    role = request.args.get("role")
    q = User.query
    if role:
        q = q.filter_by(role=role)
    users = q.order_by(User.id).all()
    return {"items": [{
        "id": u.id, "full_name": u.full_name, "email": u.email, "role": u.role,
        "telegram_chat_id": u.telegram_chat_id, "is_active": u.is_active, "created_at": u.created_at.isoformat()
    } for u in users]}

@api_bp.get("/nurses")
@require_roles("doctor", "admin")
def list_nurses(u: User):
    search = (request.args.get("search") or "").strip()
    limit = request.args.get("limit", default=50, type=int)
    limit = max(1, min(limit, 200))

    q = User.query.filter_by(role="nurse", is_active=True)
    if search:
        q = q.filter(User.full_name.ilike(f"%{search}%"))

    users = q.order_by(User.full_name.asc(), User.id.asc()).limit(limit).all()
    return {"items": [{
        "id": nurse.id,
        "full_name": nurse.full_name,
        "email": nurse.email,
        "role": nurse.role,
    } for nurse in users]}

@api_bp.patch("/users/<int:user_id>")
@require_roles("admin")
def update_user(admin: User, user_id: int):
    u = db.session.get(User, user_id)
    if not u:
        abort(404, description="user not found")
    data = request.get_json(force=True)

    if "full_name" in data:
        u.full_name = data["full_name"]
    if "role" in data:
        role = data["role"]
        if role not in ("doctor", "nurse", "patient", "admin"):
            abort(400, description="role must be one of: doctor, nurse, patient, admin")
        u.role = role
    if "telegram_chat_id" in data:
        tg = (data.get("telegram_chat_id") or "").strip()
        u.telegram_chat_id = tg if tg else None
    if "is_active" in data:
        u.is_active = bool(data["is_active"])
    if "password" in data and data["password"]:
        u.password_hash = hash_password(data["password"])

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        abort(409, description="Integrity error (telegram_chat_id already exists)")
    log_action(admin.id, "update_user", "users", u.id, {"fields": list(data.keys())})
    return {"id": u.id, "full_name": u.full_name, "email": u.email, "role": u.role, "is_active": u.is_active}

# -----------------------
# patients
# -----------------------
@api_bp.post("/patients")
@require_roles("doctor", "admin")
def create_patient(u: User):
    data = request.get_json(force=True)
    full_name = data.get("full_name")
    dob = data.get("dob")

    if not full_name:
        abort(400, description="full_name is required")

    p = Patient(full_name=full_name, dob=parse_date(dob) if dob else None)
    db.session.add(p)
    db.session.commit()

    # Auto-link creator doctor -> patient
    if u.role == "doctor":
        link = PatientUserLink.query.filter_by(patient_id=p.id, user_id=u.id, relation="doctor").first()
        if not link:
            db.session.add(PatientUserLink(patient_id=p.id, user_id=u.id, relation="doctor"))
            db.session.commit()

    log_action(u.id, "create_patient", "patients", p.id, {"full_name": full_name})
    return {"id": p.id, "full_name": p.full_name, "dob": p.dob.isoformat() if p.dob else None}, 201

@api_bp.get("/patients")
@require_roles("doctor", "nurse", "patient", "admin")
def list_patients(u: User):
    if u.role == "admin":
        items = Patient.query.order_by(Patient.id).all()
    else:
        items = (
            Patient.query.join(PatientUserLink, PatientUserLink.patient_id == Patient.id)
            .filter(PatientUserLink.user_id == u.id)
            .order_by(Patient.id)
            .all()
        )
    return {"items": [{"id": p.id, "full_name": p.full_name, "dob": p.dob.isoformat() if p.dob else None} for p in items]}

@api_bp.get("/patients/<int:patient_id>")
@require_roles("doctor", "nurse", "patient", "admin")
@require_patient_access
def get_patient(u: User, patient_id: int):
    p = db.session.get(Patient, patient_id)
    if not p:
        abort(404, description="patient not found")
    links = PatientUserLink.query.filter_by(patient_id=p.id).all() if u.role in ("admin","doctor") else []
    link_rows = []
    for l in links:
        linked_user = db.session.get(User, l.user_id)
        link_rows.append({
            "id": l.id,
            "user_id": l.user_id,
            "relation": l.relation,
            "user": {
                "id": linked_user.id,
                "full_name": linked_user.full_name,
                "email": linked_user.email,
                "role": linked_user.role,
            } if linked_user else None,
        })
    return {
        "id": p.id,
        "full_name": p.full_name,
        "dob": p.dob.isoformat() if p.dob else None,
        "links": link_rows,
    }

@api_bp.post("/patients/<int:patient_id>/links")
@require_roles("doctor", "admin")
@require_patient_access
def add_patient_link(u: User, patient_id: int):
    data = request.get_json(force=True)
    user_id = data.get("user_id")
    relation = data.get("relation")
    if not user_id or not relation:
        abort(400, description="user_id and relation are required")
    if relation not in ("doctor", "nurse", "patient"):
        abort(400, description="relation must be one of: doctor, nurse, patient")

    target_user = db.session.get(User, int(user_id))
    if not target_user:
        abort(404, description="user not found")

    existing = PatientUserLink.query.filter_by(patient_id=patient_id, user_id=target_user.id, relation=relation).first()
    if existing:
        return {"id": existing.id, "patient_id": patient_id, "user_id": target_user.id, "relation": relation}, 200

    link = PatientUserLink(patient_id=patient_id, user_id=target_user.id, relation=relation)
    db.session.add(link)
    db.session.commit()
    log_action(u.id, "add_patient_link", "patient_user_links", link.id, {"patient_id": patient_id, "user_id": target_user.id, "relation": relation})
    return {"id": link.id, "patient_id": patient_id, "user_id": target_user.id, "relation": relation}, 201

@api_bp.post("/patients/<int:patient_id>/bind-telegram")
@require_roles("doctor", "admin")
@require_patient_access
def bind_patient_telegram(u: User, patient_id: int):
    """
    Bind Telegram chat_id to a patient (SAFE MODE):
    - Find existing user(role=patient) with telegram_chat_id
    - Ensure patient_user_links relation=patient exists
    This endpoint DOES NOT create users automatically.
    Use /patients/{patient_id}/telegram-invite + /telegram/bind for Telegram-first enrollment.
    """
    data = request.get_json(force=True)
    telegram_chat_id = (data.get("telegram_chat_id") or "").strip()
    if not telegram_chat_id:
        abort(400, description="telegram_chat_id is required")

    patient = db.session.get(Patient, patient_id)
    if not patient:
        abort(404, description="patient not found")

    patient_user = User.query.filter_by(telegram_chat_id=telegram_chat_id, role="patient").first()
    if not patient_user:
        abort(404, description="patient user with this telegram_chat_id not found; use /telegram-invite + /telegram/bind or create user(role=patient) first")

    link = PatientUserLink.query.filter_by(patient_id=patient_id, user_id=patient_user.id, relation="patient").first()
    if not link:
        link = PatientUserLink(patient_id=patient_id, user_id=patient_user.id, relation="patient")
        db.session.add(link)
        db.session.commit()
        log_action(u.id, "bind_telegram_to_patient", "patient_user_links", link.id, {"patient_id": patient_id, "user_id": patient_user.id})

    return {
        "patient_id": patient_id,
        "user": {
            "id": patient_user.id,
            "full_name": patient_user.full_name,
            "email": patient_user.email,
            "role": patient_user.role,
            "telegram_chat_id": patient_user.telegram_chat_id,
        },
        "link": {"id": link.id, "patient_id": link.patient_id, "user_id": link.user_id, "relation": link.relation},
    }, 200

@api_bp.post("/patients/<int:patient_id>/telegram-invite")
@require_roles("doctor", "admin")
@require_patient_access
def create_telegram_invite(u: User, patient_id: int):
    """
    Создать одноразовый инвайт-токен для привязки Telegram к пациенту.

    Поведение:
    - создаёт token с TTL (по умолчанию 24 часа)
    - предыдущие НЕиспользованные токены этого пациента автоматически "протухают",
      чтобы у пациента был только один актуальный инвайт
    """
    patient = db.session.get(Patient, patient_id)
    if not patient:
        abort(404, description="patient not found")

    data = request.get_json(silent=True) or {}
    ttl_minutes = int(data.get("ttl_minutes") or 60 * 24)

    now = datetime.utcnow()

    # Invalidate previous active tokens for this patient (soft-expire)
    TelegramBindToken.query.filter_by(patient_id=patient_id, used_at=None)        .filter(TelegramBindToken.expires_at > now)        .update({"expires_at": now}, synchronize_session=False)

    token = uuid.uuid4().hex  # 32 chars, safe for /start payload
    expires_at = now + timedelta(minutes=ttl_minutes)

    t = TelegramBindToken(
        patient_id=patient_id,
        token=token,
        created_by_user_id=u.id,
        created_at=now,
        expires_at=expires_at,
    )
    db.session.add(t)
    db.session.commit()
    log_action(u.id, "create_telegram_invite", "telegram_bind_tokens", t.id, {"patient_id": patient_id, "expires_at": expires_at.isoformat()})

    return {
        "patient_id": patient_id,
        "token": token,
        "expires_at": expires_at.isoformat(),
        "how_to_use": "Пациент должен открыть Telegram-бот и передать token (обычно через /start <token>).",
    }, 201

@api_bp.delete("/patients/<int:patient_id>/links/<int:link_id>")
@require_roles("doctor", "admin")
@require_patient_access
def delete_patient_link(u: User, patient_id: int, link_id: int):
    link = db.session.get(PatientUserLink, link_id)
    if not link or link.patient_id != patient_id:
        abort(404, description="link not found")
    db.session.delete(link)
    db.session.commit()
    log_action(u.id, "delete_patient_link", "patient_user_links", link_id, {"patient_id": patient_id})
    return {"deleted": True}

# -----------------------
# lipid emulsions (dictionary)
# -----------------------
@api_bp.post("/pn/lipid-emulsions")
@require_roles("doctor", "admin")
def create_lipid_emulsion(u: User):
    data = request.get_json(force=True)
    name = data.get("name")
    kcal_per_ml = data.get("kcal_per_ml")
    if not name or kcal_per_ml is None:
        abort(400, description="name and kcal_per_ml are required")
    if LipidEmulsion.query.filter_by(name=name).first():
        abort(409, description="Emulsion with this name already exists")
    e = LipidEmulsion(name=name, kcal_per_ml=dec(kcal_per_ml))
    db.session.add(e)
    db.session.commit()
    log_action(u.id, "create_lipid_emulsion", "lipid_emulsions", e.id, {"name": name, "kcal_per_ml": kcal_per_ml})
    return {"id": e.id, "name": e.name, "kcal_per_ml": float(e.kcal_per_ml)}, 201

@api_bp.get("/pn/lipid-emulsions")
@require_roles("doctor", "nurse", "admin")
def list_lipid_emulsions(u: User):
    emulsions = LipidEmulsion.query.order_by(LipidEmulsion.id).all()
    return {"items": [{"id": e.id, "name": e.name, "kcal_per_ml": float(e.kcal_per_ml)} for e in emulsions]}

# -----------------------
# PN orders (plan)
# -----------------------
def ensure_doctor_link(u: User, patient_id: int):
    if u.role != "doctor":
        return
    existing = PatientUserLink.query.filter_by(patient_id=patient_id, user_id=u.id, relation="doctor").first()
    if not existing:
        db.session.add(PatientUserLink(patient_id=patient_id, user_id=u.id, relation="doctor"))
        db.session.commit()

def validate_components(components: list[dict]):
    if not isinstance(components, list) or len(components) == 0:
        abort(400, description="components must be a non-empty list")
    out = []
    for c in components:
        t = (c.get("type") or "").lower()
        if t not in ("dextrose", "amino_acids", "lipids"):
            abort(400, description="component.type must be one of: dextrose, amino_acids, lipids")

        grams = c.get("grams")
        ml = c.get("ml")
        lipid_emulsion_id = c.get("lipid_emulsion_id")
        kcal_per_ml_override = c.get("kcal_per_ml")  # optional override for lipids

        if t in ("dextrose", "amino_acids") and grams is None:
            abort(400, description=f"grams is required for {t}")
        if t == "lipids" and ml is None:
            abort(400, description="ml is required for lipids")

        emulsion = None
        if lipid_emulsion_id is not None:
            emulsion = db.session.get(LipidEmulsion, int(lipid_emulsion_id))
            if not emulsion:
                abort(400, description=f"lipid_emulsion_id {lipid_emulsion_id} not found")

        out.append({
            "type": t,
            "grams": dec(grams),
            "ml": dec(ml),
            "lipid_emulsion": emulsion,
            "kcal_per_ml_override": dec(kcal_per_ml_override),
        })
    return out

@api_bp.post("/pn/orders/preview")
@require_roles("doctor", "admin")
def preview_order(u: User):
    data = request.get_json(force=True)
    components = data.get("components", [])

    if not isinstance(components, list) or len(components) == 0:
        return {
            "plan_kcal": {"dextrose": 0.0, "amino_acids": 0.0, "lipids": 0.0, "total": 0.0},
        }, 200

    parsed_components = validate_components(components)
    rows = [{
        "type": c["type"],
        "grams": c["grams"],
        "ml": c["ml"],
        "kcal_per_ml": lipid_kcal_per_ml(c["lipid_emulsion"], c["kcal_per_ml_override"]),
    } for c in parsed_components]

    try:
        totals = aggregate_kcal(rows)
    except Exception as e:
        abort(400, description=str(e))

    return {"plan_kcal": {k: float(v) for k, v in totals.items()}}, 200

@api_bp.post("/pn/orders")
@require_roles("doctor", "admin")
def create_pn_order(u: User):
    data = request.get_json(force=True)

    patient_id = data.get("patient_id")
    day = data.get("day")
    components = data.get("components", [])
    notes = data.get("notes")

    if not patient_id or not day:
        abort(400, description="patient_id and day are required (day as YYYY-MM-DD)")

    patient = db.session.get(Patient, int(patient_id))
    if not patient:
        abort(404, description="patient not found")

    # access
    if u.role != "admin" and not has_patient_access(u, patient.id):
        # allow doctor to create and auto-link themselves
        if u.role == "doctor":
            ensure_doctor_link(u, patient.id)
        else:
            abort(403, description="No access to this patient.")

    parsed_components = validate_components(components)

    order = PNOrder(
        patient_id=patient.id,
        ordered_by_user_id=u.id,
        day=parse_date(day),
        status="draft",
        notes=notes,
    )
    db.session.add(order)
    db.session.flush()

    for c in parsed_components:
        comp = PNOrderComponent(
            order_id=order.id,
            type=c["type"],
            grams=c["grams"],
            ml=c["ml"],
            lipid_emulsion_id=c["lipid_emulsion"].id if c["lipid_emulsion"] else None,
            kcal_per_ml_override=c["kcal_per_ml_override"],
        )
        db.session.add(comp)

    try:
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        # most likely unique constraint (patient_id, day)
        abort(409, description="Order for this patient and day already exists")

    log_action(u.id, "create_pn_order", "pn_orders", order.id, {"patient_id": patient.id, "day": order.day.isoformat()})
    return {"id": order.id, "status": order.status, "patient_id": order.patient_id, "day": order.day.isoformat()}, 201

@api_bp.get("/pn/orders")
@require_roles("doctor", "nurse", "patient", "admin")
def list_orders(u: User):
    patient_id = request.args.get("patient_id", type=int)
    day = request.args.get("day")
    q = PNOrder.query

    if patient_id is not None:
        if not has_patient_access(u, patient_id) and u.role != "admin":
            abort(403, description="No access to this patient.")
        q = q.filter(PNOrder.patient_id == patient_id)

    if day:
        q = q.filter(PNOrder.day == parse_date(day))

    # if not admin, restrict to accessible patients
    if u.role != "admin":
        q = q.join(PatientUserLink, PatientUserLink.patient_id == PNOrder.patient_id).filter(PatientUserLink.user_id == u.id)

    orders = q.order_by(PNOrder.day.desc(), PNOrder.id.desc()).limit(200).all()
    return {"items": [{
        "id": o.id, "patient_id": o.patient_id, "day": o.day.isoformat(), "status": o.status,
        "ordered_by_user_id": o.ordered_by_user_id
    } for o in orders]}

@api_bp.get("/pn/orders/<int:order_id>")
@require_roles("doctor", "nurse", "admin")
def get_order(u: User, order_id: int):
    order = db.session.get(PNOrder, order_id)
    if not order:
        abort(404, description="order not found")
    if u.role != "admin" and not has_patient_access(u, order.patient_id):
        abort(403, description="No access to this order/patient.")

    return {
        "id": order.id,
        "patient_id": order.patient_id,
        "day": order.day.isoformat(),
        "status": order.status,
        "notes": order.notes,
        "ordered_by_user_id": order.ordered_by_user_id,
        "components": [
            {
                "id": c.id,
                "type": c.type,
                "grams": float(c.grams) if c.grams is not None else None,
                "ml": float(c.ml) if c.ml is not None else None,
                "lipid_emulsion_id": c.lipid_emulsion_id,
                "kcal_per_ml_override": float(c.kcal_per_ml_override) if c.kcal_per_ml_override is not None else None,
            }
            for c in order.components
        ],
    }

@api_bp.get("/pn/orders/<int:order_id>/patient-view")
@require_roles("doctor", "nurse", "patient", "admin")
def get_order_patient_view(u: User, order_id: int):
    order = db.session.get(PNOrder, order_id)
    if not order:
        abort(404, description="order not found")
    if u.role != "admin" and not has_patient_access(u, order.patient_id):
        abort(403, description="No access to this order/patient.")

    # sanitized info + totals
    return patient_view_for_order(order)
@api_bp.put("/pn/orders/<int:order_id>")
@require_roles("doctor", "admin")
def update_order(u: User, order_id: int):
    order = db.session.get(PNOrder, order_id)
    if not order:
        abort(404, description="order not found")
    if u.role != "admin" and not has_patient_access(u, order.patient_id):
        abort(403, description="No access to this order/patient.")
    if order.status != "draft":
        abort(409, description="Only draft orders can be edited")

    data = request.get_json(force=True)
    if "notes" in data:
        order.notes = data["notes"]

    if "components" in data:
        parsed_components = validate_components(data["components"])
        # replace components
        PNOrderComponent.query.filter_by(order_id=order.id).delete()
        for c in parsed_components:
            db.session.add(PNOrderComponent(
                order_id=order.id,
                type=c["type"],
                grams=c["grams"],
                ml=c["ml"],
                lipid_emulsion_id=c["lipid_emulsion"].id if c["lipid_emulsion"] else None,
                kcal_per_ml_override=c["kcal_per_ml_override"],
            ))

    db.session.commit()
    log_action(u.id, "update_pn_order", "pn_orders", order.id, {"fields": list(data.keys())})
    return {"id": order.id, "status": order.status}

@api_bp.post("/pn/orders/<int:order_id>/approve")
@require_roles("doctor", "admin")
def approve_order(u: User, order_id: int):
    order = db.session.get(PNOrder, order_id)
    if not order:
        abort(404, description="order not found")
    if u.role != "admin" and not has_patient_access(u, order.patient_id):
        abort(403, description="No access to this order/patient.")
    if order.status != "draft":
        abort(409, description="Only draft orders can be approved")

    order.status = "approved"
    order.approved_at = datetime.utcnow()
    db.session.commit()
    log_action(u.id, "approve_pn_order", "pn_orders", order.id, None)
    return {"id": order.id, "status": order.status, "approved_at": order.approved_at.isoformat()}

@api_bp.post("/pn/orders/<int:order_id>/cancel")
@require_roles("doctor", "admin")
def cancel_order(u: User, order_id: int):
    order = db.session.get(PNOrder, order_id)
    if not order:
        abort(404, description="order not found")
    if u.role != "admin" and not has_patient_access(u, order.patient_id):
        abort(403, description="No access to this order/patient.")
    if order.status in ("cancelled", "completed"):
        abort(409, description="Order already cancelled/completed")

    order.status = "cancelled"
    db.session.commit()
    log_action(u.id, "cancel_pn_order", "pn_orders", order.id, None)
    return {"id": order.id, "status": order.status}

@api_bp.post("/pn/orders/<int:order_id>/complete")
@require_roles("doctor", "admin")
def complete_order(u: User, order_id: int):
    order = db.session.get(PNOrder, order_id)
    if not order:
        abort(404, description="order not found")
    if u.role != "admin" and not has_patient_access(u, order.patient_id):
        abort(403, description="No access to this order/patient.")
    if order.status not in ("approved",):
        abort(409, description="Only approved orders can be completed")

    order.status = "completed"
    order.completed_at = datetime.utcnow()
    db.session.commit()
    log_action(u.id, "complete_pn_order", "pn_orders", order.id, None)
    return {"id": order.id, "status": order.status, "completed_at": order.completed_at.isoformat()}

# -----------------------
# administrations (fact)
# -----------------------

@api_bp.get("/pn/patients/<int:patient_id>/orders/today")
@require_roles("nurse", "doctor", "admin")
@require_patient_access
def get_today_order(u: User, patient_id: int):
    """Convenience endpoint for nurse/mobile: get today's PN order for patient."""
    day_str = (request.args.get("day") or "").strip()
    if day_str:
        try:
            d = date.fromisoformat(day_str)
        except ValueError:
            abort(400, description="Invalid day format, expected YYYY-MM-DD")
    else:
        d = date.today()

    order = PNOrder.query.filter_by(patient_id=patient_id, day=d).first()
    if not order:
        return {"patient_id": patient_id, "day": d.isoformat(), "order": None}, 200

    return {
        "patient_id": patient_id,
        "day": d.isoformat(),
        "order": {"id": order.id, "patient_id": order.patient_id, "day": order.day.isoformat(), "status": order.status},
    }, 200


@api_bp.post("/pn/patients/<int:patient_id>/administrations")
@require_roles("nurse", "admin")
@require_patient_access
def add_administrations_by_patient(u: User, patient_id: int):
    """Convenience endpoint: record administrations by patient_id + day (no need for order_id)."""
    day_str = (request.args.get("day") or "").strip()
    if day_str:
        try:
            d = date.fromisoformat(day_str)
        except ValueError:
            abort(400, description="Invalid day format, expected YYYY-MM-DD")
    else:
        d = date.today()

    order = PNOrder.query.filter_by(patient_id=patient_id, day=d).first()
    if not order:
        abort(404, description="order not found for this patient/day")

    if order.status in ("cancelled",):
        abort(409, description="Cannot record administrations for cancelled order")

    payload = request.get_json(force=True)
    return _create_administrations(u, order, payload)

@api_bp.post("/pn/orders/<int:order_id>/administrations")
@require_roles("nurse", "admin")
def add_administrations(u: User, order_id: int):
    order = db.session.get(PNOrder, order_id)
    if not order:
        abort(404, description="order not found")

    if u.role != "admin" and not has_patient_access(u, order.patient_id):
        abort(403, description="No access to this order/patient.")

    if order.status in ("cancelled",):
        abort(409, description="Cannot record administrations for cancelled order")

    payload = request.get_json(force=True)
    return _create_administrations(u, order, payload)

@api_bp.get("/pn/orders/<int:order_id>/administrations")
@require_roles("doctor", "nurse", "admin")
def list_administrations(u: User, order_id: int):
    order = db.session.get(PNOrder, order_id)
    if not order:
        abort(404, description="order not found")
    if u.role != "admin" and not has_patient_access(u, order.patient_id):
        abort(403, description="No access")

    items = PNAdministration.query.filter_by(order_id=order.id).order_by(PNAdministration.recorded_at.asc()).all()
    return {"items": [{
        "id": a.id,
        "recorded_at": a.recorded_at.isoformat(),
        "recorded_by_user_id": a.recorded_by_user_id,
        "type": a.type,
        "grams": float(a.grams) if a.grams is not None else None,
        "ml": float(a.ml) if a.ml is not None else None,
        "lipid_emulsion_id": a.lipid_emulsion_id,
        "kcal_per_ml_override": float(a.kcal_per_ml_override) if a.kcal_per_ml_override is not None else None,
        "rate_ml_per_h": float(a.rate_ml_per_h) if a.rate_ml_per_h is not None else None,
        "note": a.note,
    } for a in items]}

# -----------------------
# summary: plan vs fact
# -----------------------
@api_bp.get("/pn/orders/<int:order_id>/summary")
@require_roles("doctor", "nurse", "admin")
def order_summary(u: User, order_id: int):
    order = db.session.get(PNOrder, order_id)
    if not order:
        abort(404, description="order not found")
    if u.role != "admin" and not has_patient_access(u, order.patient_id):
        abort(403, description="No access")

    return summary_for_order(order)

# -----------------------
# audit logs (admin)
# -----------------------
@api_bp.get("/audit")
@require_roles("admin")
def list_audit(admin: User):
    limit = request.args.get("limit", default=200, type=int)
    limit = max(1, min(limit, 500))
    items = AuditLog.query.order_by(AuditLog.id.desc()).limit(limit).all()
    return {"items": [{
        "id": a.id,
        "created_at": a.created_at.isoformat(),
        "actor_user_id": a.actor_user_id,
        "action": a.action,
        "entity_type": a.entity_type,
        "entity_id": a.entity_id,
        "payload_json": a.payload_json,
    } for a in items]}



# -----------------------
# Telegram bot integration
# -----------------------
@api_bp.post("/telegram/bind")
def telegram_bind():
    """Bot callback: consume invite token and bind telegram_chat_id to patient."""
    require_bot_secret()
    data = request.get_json(force=True)

    token = (data.get("token") or "").strip()
    telegram_chat_id = (data.get("telegram_chat_id") or "").strip()
    telegram_user_id = (data.get("telegram_user_id") or "").strip() or None
    username = (data.get("username") or "").strip() or None
    full_name = (data.get("full_name") or "").strip() or None

    if not token or not telegram_chat_id:
        abort(400, description="token and telegram_chat_id are required")

    t = TelegramBindToken.query.filter_by(token=token).first()
    if not t:
        abort(404, description="invite token not found")
    if t.used_at is not None:
        abort(409, description="invite token already used")
    if t.expires_at <= utcnow():
        abort(409, description="invite token expired")

    patient = db.session.get(Patient, t.patient_id)
    if not patient:
        abort(404, description="patient not found")

    # Ensure chat_id isn't tied to non-patient user
    existing_any = User.query.filter_by(telegram_chat_id=telegram_chat_id).first()
    if existing_any and existing_any.role != "patient":
        abort(409, description="This telegram_chat_id is already bound to a non-patient user")

    # Create or reuse patient user for this chat
    patient_user = existing_any
    created = False
    if not patient_user:
        safe = re.sub(r"[^0-9\-]", "", telegram_chat_id) or uuid.uuid4().hex[:12]
        email = f"tg_{safe}@pn.local"
        if User.query.filter_by(email=email).first():
            email = f"tg_{safe}_{uuid.uuid4().hex[:6]}@pn.local"
        # No password-based login for Telegram-only users.
        raw_password = uuid.uuid4().hex
        patient_user = User(
            full_name=full_name or patient.full_name,
            email=email,
            password_hash=hash_password(raw_password),
            role="patient",
            telegram_chat_id=telegram_chat_id,
            is_active=True,
        )
        db.session.add(patient_user)
        db.session.commit()
        created = True
        log_action(None, "create_patient_user_by_telegram", "users", patient_user.id, {"telegram_chat_id": telegram_chat_id, "username": username})

    # Ensure link exists
    link = PatientUserLink.query.filter_by(patient_id=patient.id, user_id=patient_user.id, relation="patient").first()
    if not link:
        link = PatientUserLink(patient_id=patient.id, user_id=patient_user.id, relation="patient")
        db.session.add(link)
        db.session.commit()

    # mark token used
    t.used_at = utcnow()
    t.used_by_user_id = patient_user.id
    t.used_telegram_chat_id = telegram_chat_id
    t.used_telegram_user_id = telegram_user_id
    db.session.commit()
    log_action(patient_user.id, "telegram_bind_consumed", "telegram_bind_tokens", t.id, {"patient_id": patient.id})

    return {
        "ok": True,
        "patient_id": patient.id,
        "user_id": patient_user.id,
        "created_user": created,
        "message": "Telegram успешно привязан к пациенту",
    }, 201 if created else 200


@api_bp.get("/telegram/me")
def telegram_me():
    """Bot endpoint: by telegram_chat_id return linked patient(s) and minimal order info."""
    require_bot_secret()
    chat_id = (request.args.get("telegram_chat_id") or "").strip()
    if not chat_id:
        abort(400, description="telegram_chat_id is required")

    user = User.query.filter_by(telegram_chat_id=chat_id).first()
    if not user:
        abort(404, description="user not found for telegram_chat_id")

    # Fetch patients linked as patient
    links = PatientUserLink.query.filter_by(user_id=user.id, relation="patient").all()
    if not links:
        return {"ok": True, "user_id": user.id, "patients": []}, 200

    today = date.today()
    patients_payload = []
    for l in links:
        p = db.session.get(Patient, l.patient_id)
        if not p:
            continue
        # try today's order first, else latest by day
        today_order = PNOrder.query.filter_by(patient_id=p.id, day=today).first()
        latest_order = PNOrder.query.filter_by(patient_id=p.id).order_by(PNOrder.day.desc()).first()
        def order_min(o):
            if not o:
                return None
            return {"id": o.id, "day": o.day.isoformat(), "status": o.status}
        patients_payload.append({
            "patient_id": p.id,
            "patient_full_name": p.full_name,
            "today_order": order_min(today_order),
            "latest_order": order_min(latest_order),
        })

    return {"ok": True, "user_id": user.id, "patients": patients_payload}, 200


@api_bp.get("/telegram/status")
def telegram_status():
    """Bot endpoint: show patient-safe status and kcal totals/breakdown for a given day by telegram_chat_id."""
    require_bot_secret()
    chat_id = (request.args.get("telegram_chat_id") or "").strip()
    day_s = (request.args.get("day") or "").strip()
    patient_id_s = (request.args.get("patient_id") or "").strip()

    if not chat_id:
        abort(400, description="telegram_chat_id is required")

    day_val = date.today()
    if day_s:
        try:
            day_val = date.fromisoformat(day_s)
        except ValueError:
            abort(400, description="day must be YYYY-MM-DD")

    user = User.query.filter_by(telegram_chat_id=chat_id).first()
    if not user:
        abort(404, description="user not found for telegram_chat_id")

    q = PatientUserLink.query.filter_by(user_id=user.id, relation="patient")
    if patient_id_s:
        try:
            q = q.filter_by(patient_id=int(patient_id_s))
        except ValueError:
            abort(400, description="patient_id must be integer")
    links = q.all()

    patients_payload = []
    for l in links:
        p = db.session.get(Patient, l.patient_id)
        if not p:
            continue

        order = PNOrder.query.filter_by(patient_id=p.id, day=day_val).first()
        if not order:
            patients_payload.append({
                "patient_id": p.id,
                "patient_full_name": p.full_name,
                "day": day_val.isoformat(),
                "order": None,
                "status": "no_order",
            })
            continue

        s = summary_for_order(order)
        plan_total = Decimal(str(s["plan_kcal"]["total"]))
        fact_total = Decimal(str(s["fact_kcal"]["total"]))
        patients_payload.append({
            "patient_id": p.id,
            "patient_full_name": p.full_name,
            "day": day_val.isoformat(),
            "order": {"id": order.id, "day": order.day.isoformat(), "status": order.status},
            "status": order.status,
            "plan_kcal": s["plan_kcal"],
            "fact_kcal": s["fact_kcal"],
            "diff_plan_minus_fact_kcal": s["diff_plan_minus_fact_kcal"],
            "completion_percent": completion_percent(plan_total, fact_total),
        })

    return {"ok": True, "user_id": user.id, "day": day_val.isoformat(), "patients": patients_payload}, 200
