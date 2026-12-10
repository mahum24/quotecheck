"""Shop capability and compliance reference data.

This is the knowledge a quoting cell holds in its ERP: what it is approved to
buy, what its machines can actually hold, which process combinations are not
allowed, and what the customer's notes commit it to. The reader is a model; the
decisions below are not.
"""
from __future__ import annotations

MM_PER_INCH = 25.4

# material -> buy rate, density, class, and whether the shop is approved to
# release it on an aerospace part.
MATERIALS: dict[str, dict[str, object]] = {
    "6061-T6 ALUMINUM": {"rate": 7.4, "density": 2.70, "class": "aluminium", "approved": True, "machinability": 1.00},
    "7075-T6 ALUMINUM": {"rate": 9.5, "density": 2.81, "class": "aluminium", "approved": True, "machinability": 1.10},
    "304 STAINLESS STEEL": {"rate": 13.5, "density": 8.00, "class": "stainless", "approved": True, "machinability": 2.10},
    "316 STAINLESS STEEL": {"rate": 15.8, "density": 8.00, "class": "stainless", "approved": True, "machinability": 2.30},
    "AISI 4140 STEEL": {"rate": 6.2, "density": 7.85, "class": "carbon_steel", "approved": True, "machinability": 1.70},
    "AISI 1018 STEEL": {"rate": 4.1, "density": 7.87, "class": "carbon_steel", "approved": True, "machinability": 1.35},
    "1045 CARBON STEEL": {"rate": 4.4, "density": 7.85, "class": "carbon_steel", "approved": True, "machinability": 1.45},
    "A36 STEEL": {"rate": 3.2, "density": 7.85, "class": "carbon_steel", "approved": False, "machinability": 1.30},
    "TOOL STEEL A2": {"rate": 18.0, "density": 7.86, "class": "tool_steel", "approved": True, "machinability": 2.60},
    "TOOL STEEL D2": {"rate": 19.5, "density": 7.70, "class": "tool_steel", "approved": True, "machinability": 2.90},
    "TITANIUM GRADE 5": {"rate": 68.0, "density": 4.43, "class": "titanium", "approved": True, "machinability": 3.40},
    "INCONEL 625": {"rate": 74.0, "density": 8.44, "class": "nickel", "approved": True, "machinability": 4.20},
    "COPPER C110": {"rate": 11.2, "density": 8.94, "class": "copper", "approved": True, "machinability": 0.95},
    "BRASS C360": {"rate": 9.8, "density": 8.49, "class": "copper", "approved": True, "machinability": 0.70},
}

# treatment -> material classes it may be applied to, cost per part, added days,
# and whether it is permitted on a part released to an aerospace standard.
TREATMENTS: dict[str, dict[str, object]] = {
    "NONE": {"classes": set(MATERIALS[m]["class"] for m in MATERIALS), "cost": 0.0, "days": 0, "aerospace_ok": True},
    "ANODIZED TYPE II": {"classes": {"aluminium"}, "cost": 11.0, "days": 3, "aerospace_ok": True},
    "ANODIZED TYPE III": {"classes": {"aluminium"}, "cost": 16.0, "days": 4, "aerospace_ok": True},
    "PASSIVATED": {"classes": {"stainless"}, "cost": 6.0, "days": 2, "aerospace_ok": True},
    "BLACK OXIDE": {"classes": {"carbon_steel", "tool_steel", "stainless"}, "cost": 7.5, "days": 2, "aerospace_ok": True},
    "ZINC PLATED": {"classes": {"carbon_steel", "tool_steel"}, "cost": 9.0, "days": 3, "aerospace_ok": True},
    "NICKEL PLATED": {"classes": {"carbon_steel", "tool_steel", "stainless", "copper"}, "cost": 14.0, "days": 4, "aerospace_ok": True},
    "CHROME PLATED": {"classes": {"carbon_steel", "tool_steel", "stainless", "copper"}, "cost": 21.0, "days": 5, "aerospace_ok": True},
    "POWDER COATED": {"classes": {"carbon_steel", "tool_steel", "stainless", "aluminium"}, "cost": 12.0, "days": 3, "aerospace_ok": True},
    "HOT DIP GALVANIZED": {"classes": {"carbon_steel"}, "cost": 8.0, "days": 4, "aerospace_ok": False},
}

# Tightest total tolerance (mm) the cell holds, by nominal size band.
CAPABILITY_MM: list[tuple[float, float]] = [(6.0, 0.005), (30.0, 0.008), (120.0, 0.013), (400.0, 0.021), (1e9, 0.033)]

# Best surface roughness the cell can reach without an outside grinding operation.
BEST_RA_UM = 0.8
RMS_TO_RA_UM = 0.0254 / 1.11  # micro-inch RMS -> Ra in micrometres

MAX_BATCH_QTY = 400
MACHINE_RATE_GBP_PER_HOUR = 58.0
SETUP_HOURS = 2.5
FAI_COST_GBP = 240.0          # AS9102 first article
FAI_DAYS = 4
CERT_COST_GBP = 65.0
MARGIN = 1.18


def capability_mm(nominal_mm: float) -> float:
    for limit, band in CAPABILITY_MM:
        if nominal_mm <= limit:
            return band
    return CAPABILITY_MM[-1][1]


def material_entry(material: str | None) -> dict[str, object] | None:
    if not material:
        return None
    return MATERIALS.get(material.strip().upper())


def material_class(material: str | None) -> str | None:
    entry = material_entry(material)
    return None if entry is None else str(entry["class"])


def treatment_entry(treatment: str | None) -> dict[str, object] | None:
    if not treatment:
        return None
    return TREATMENTS.get(treatment.strip().upper())


def ra_micrometres(finish: str) -> float | None:
    """Normalise 'Ra 1.6 um' and '63 RMS' to Ra in micrometres."""
    text = finish.strip().upper().replace("μ", "U").replace("µ", "U")
    try:
        if "RMS" in text:
            return round(float(text.split()[0]) * RMS_TO_RA_UM, 4)
        if text.startswith("RA"):
            return float(text.split()[1])
    except (ValueError, IndexError):
        return None
    return None
