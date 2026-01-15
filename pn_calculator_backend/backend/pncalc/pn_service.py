from __future__ import annotations

from decimal import Decimal
from typing import Iterable

from .calculations import aggregate_kcal
from .models import PNOrder, LipidEmulsion

ZERO_KCAL: dict[str, Decimal] = {
    "dextrose": Decimal("0"),
    "amino_acids": Decimal("0"),
    "lipids": Decimal("0"),
    "total": Decimal("0"),
}

def to_float_dict(d: dict[str, Decimal]) -> dict[str, float]:
    return {k: float(v) for k, v in d.items()}

def component_kcal_per_ml(component) -> Decimal | None:
    # component may be PNOrderComponent or PNAdministration
    if getattr(component, "kcal_per_ml_override", None) is not None:
        return component.kcal_per_ml_override
    em_id = getattr(component, "lipid_emulsion_id", None)
    if em_id:
        em = LipidEmulsion.query.get(em_id)
        return em.kcal_per_ml if em else None
    return None

def order_component_to_row(c) -> dict:
    return {
        "type": c.type,
        "grams": c.grams,
        "ml": c.ml,
        "kcal_per_ml": component_kcal_per_ml(c),
    }

def admin_to_row(a) -> dict:
    return {
        "type": a.type,
        "grams": a.grams,
        "ml": a.ml,
        "kcal_per_ml": component_kcal_per_ml(a),
    }

def compute_order_kcal(order: PNOrder) -> tuple[dict[str, Decimal], dict[str, Decimal], dict[str, float]]:
    plan_rows = [order_component_to_row(c) for c in order.components]
    fact_rows = [admin_to_row(a) for a in order.administrations]

    plan = aggregate_kcal(plan_rows) if plan_rows else dict(ZERO_KCAL)
    fact = aggregate_kcal(fact_rows) if fact_rows else dict(ZERO_KCAL)

    diff = {
        "dextrose": float(plan["dextrose"] - fact["dextrose"]),
        "amino_acids": float(plan["amino_acids"] - fact["amino_acids"]),
        "lipids": float(plan["lipids"] - fact["lipids"]),
        "total": float(plan["total"] - fact["total"]),
    }
    return plan, fact, diff

def patient_view_for_order(order: PNOrder) -> dict:
    plan, fact, _diff = compute_order_kcal(order)
    return {
        "order": {"id": order.id, "day": order.day.isoformat(), "status": order.status},
        "plan_kcal_total": float(plan["total"]),
        "fact_kcal_total": float(fact["total"]),
    }

def summary_for_order(order: PNOrder) -> dict:
    plan, fact, diff = compute_order_kcal(order)
    return {
        "order": {"id": order.id, "patient_id": order.patient_id, "day": order.day.isoformat(), "status": order.status},
        "plan_kcal": to_float_dict(plan),
        "fact_kcal": to_float_dict(fact),
        "diff_plan_minus_fact_kcal": diff,
        "counts": {"plan_components": len(order.components), "administrations": len(order.administrations)},
    }

def completion_percent(plan_total: Decimal, fact_total: Decimal) -> float | None:
    if plan_total <= 0:
        return None
    return float((fact_total / plan_total) * Decimal("100"))
