from decimal import Decimal, ROUND_HALF_UP

DEX_KCAL_PER_G = Decimal("3.4")
AA_KCAL_PER_G = Decimal("4.0")

def q2(x: Decimal) -> Decimal:
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

def kcal_for_component(component_type: str, grams: Decimal | None, ml: Decimal | None, kcal_per_ml: Decimal | None) -> Decimal:
    t = component_type.lower()
    if t == "dextrose":
        if grams is None:
            raise ValueError("grams is required for dextrose")
        return q2(grams * DEX_KCAL_PER_G)
    if t == "amino_acids":
        if grams is None:
            raise ValueError("grams is required for amino_acids")
        return q2(grams * AA_KCAL_PER_G)
    if t == "lipids":
        if ml is None:
            raise ValueError("ml is required for lipids")
        if kcal_per_ml is None:
            raise ValueError("kcal_per_ml is required for lipids")
        return q2(ml * kcal_per_ml)
    raise ValueError(f"Unknown component type: {component_type}")

def aggregate_kcal(rows: list[dict]) -> dict:
    """rows: list of dicts: {type, grams?, ml?, kcal_per_ml?}"""
    out = {"dextrose": Decimal("0"), "amino_acids": Decimal("0"), "lipids": Decimal("0")}
    for r in rows:
        t = r["type"].lower()
        kcal = kcal_for_component(t, r.get("grams"), r.get("ml"), r.get("kcal_per_ml"))
        out[t] = out.get(t, Decimal("0")) + kcal
    total = sum(out.values(), Decimal("0"))
    out = {k: q2(v) for k, v in out.items()}
    out["total"] = q2(total)
    return out
