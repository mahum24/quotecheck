"""Price, lead time, and the decision to quote automatically or escalate."""
from __future__ import annotations

import math

from . import catalogue
from .rules import validate
from .schema import DrawingRead, Quotation

CONFIDENCE_FLOOR = 0.80

# Fields a quotation cannot be issued without. Optional content such as a
# quantity note or a GD&T frame is not held against the read when it is absent.
REQUIRED_FIELDS = ("part_number", "material", "treatment", "units", "dimensions")

SHAPE_FILL = {"circular_disc": 0.55, "stepped_shaft": 0.45, "rectangular_plate": 0.80, "l_bracket": 0.40}


def stock_volume_cm3(read: DrawingRead) -> float:
    """Bounding stock from the three largest dimensions on the sheet."""
    sizes = sorted((d.value_mm for d in read.dimensions), reverse=True)
    if not sizes:
        return 0.0
    while len(sizes) < 3:
        sizes.append(max(sizes[-1] * 0.4, 5.0))
    return (sizes[0] * sizes[1] * sizes[2]) / 1000.0


# A general tolerance of this order is routine work; anything tighter costs more
# in setup, cutting strategy and inspection.
REFERENCE_TOLERANCE_MM = 0.1


def tolerance_factor(read: DrawingRead) -> float:
    worst = 1.0
    for d in read.dimensions:
        if not d.tolerance_mm:
            continue
        worst = max(worst, min(4.0, REFERENCE_TOLERANCE_MM / d.tolerance_mm))
    return round(1.0 + 0.35 * (worst - 1.0), 4)


def finish_factor(read: DrawingRead) -> float:
    best = None
    for text in read.surface_finish:
        ra = catalogue.ra_micrometres(text)
        if ra is not None:
            best = ra if best is None else min(best, ra)
    if best is None:
        return 1.0
    return round(min(2.5, max(1.0, 1.0 + (3.2 - best) * 0.25)), 3)


def machining_hours(read: DrawingRead) -> float:
    entry = catalogue.material_entry(read.material)
    machinability = float(entry["machinability"]) if entry else 2.0
    base = 0.12 * max(1, len(read.dimensions)) + 0.0015 * stock_volume_cm3(read) ** 0.66
    gdt = 1.0 + 0.08 * len(read.gdt_callouts)
    return round(base * machinability * tolerance_factor(read) * finish_factor(read) * gdt, 4)


def lead_time_days(read: DrawingRead) -> int:
    qty = read.quantity or 1
    hours = machining_hours(read) * qty + catalogue.SETUP_HOURS
    days = math.ceil(hours / 8.0) + 7
    treatment = catalogue.treatment_entry(read.treatment)
    if treatment:
        days += int(treatment["days"])
    if read.first_article:
        days += catalogue.FAI_DAYS
    return days


def price(read: DrawingRead) -> tuple[float, float]:
    qty = max(read.quantity or 1, 1)
    entry = catalogue.material_entry(read.material)
    rate = float(entry["rate"]) if entry else 25.0
    density = float(entry["density"]) if entry else 7.8
    mass_kg = stock_volume_cm3(read) * density / 1000.0
    material_cost = mass_kg * rate
    machine_cost = machining_hours(read) * catalogue.MACHINE_RATE_GBP_PER_HOUR
    treatment = catalogue.treatment_entry(read.treatment)
    treatment_cost = float(treatment["cost"]) if treatment else 0.0
    setup = catalogue.SETUP_HOURS * catalogue.MACHINE_RATE_GBP_PER_HOUR / qty
    fai = catalogue.FAI_COST_GBP / qty if read.first_article else 0.0
    cert = catalogue.CERT_COST_GBP / qty if read.material_cert else 0.0
    unit = (material_cost + machine_cost + treatment_cost + setup + fai + cert) * catalogue.MARGIN
    return round(unit, 2), round(unit * qty, 2)


def build(read: DrawingRead) -> Quotation:
    findings = validate(read)
    unit, total = price(read)

    # A blocking finding stops the quotation. A review finding does not: it is
    # priced and printed on the quotation as a condition, the way a quoting
    # engineer would attach a qualification to an offer.
    reasons = [f"{f.code}: {f.message}" for f in findings if f.severity == "block"]
    conditions = [f"{f.code}: {f.message}" for f in findings if f.severity == "review"]
    weak = sorted(k for k, v in read.confidence.items() if k in REQUIRED_FIELDS and v < CONFIDENCE_FLOOR)
    if weak:
        reasons.append("low confidence on " + ", ".join(weak))
    return Quotation(
        drawing_id=read.drawing_id,
        unit_price_gbp=unit,
        total_price_gbp=total,
        lead_time_days=lead_time_days(read),
        decision="escalate" if reasons else "auto_quote",
        reasons=reasons,
        conditions=conditions,
        findings=findings,
        mean_confidence=round(read.mean_confidence, 4),
    )
