"""Turn the dataset's ground-truth parse into a DrawingRead.

Running the same rules and the same cost model on the true drawing data is what
makes the evaluation meaningful: the question is not whether the model read every
glyph, it is whether the shop would have reached the same decision and the same
price from the automatic read as from the drawing itself.
"""
from __future__ import annotations

import re

from .schema import Dimension, DrawingRead, GdtCallout


def _tolerance_mm(text: str, unit: str) -> float | None:
    m = re.search(r"(\d+(?:\.\d+)?)", text or "")
    if not m:
        return None
    value = float(m.group(1))
    return value * 25.4 if unit.lower().startswith("in") else value


def from_truth(drawing_id: str, truth: dict) -> DrawingRead:
    tb = truth.get("title_block", {})
    notes = [n.upper() for n in truth.get("notes", [])]
    joined = " | ".join(notes)
    qty = re.search(r"QUANTITY\s*:?\s*(\d+)", joined)
    gen = re.search(r"GENERAL TOLERANCE\s*:?\s*[±+]?\s*(\d+(?:\.\d+)?)", joined)
    note_units = re.search(r"ALL DIMENSIONS IN (MM|IN)", joined)
    unit = (tb.get("units") or "mm").lower()
    return DrawingRead(
        drawing_id=drawing_id,
        part_number=tb.get("part_number"),
        title=tb.get("title"),
        material=(tb.get("material") or "").upper() or None,
        revision=tb.get("revision"),
        scale=tb.get("scale"),
        units=unit,
        treatment=(truth.get("treatment") or "").upper() or None,
        quantity=int(qty.group(1)) if qty else None,
        general_tolerance_mm=float(gen.group(1)) if gen else None,
        first_article="AS9102" in joined,
        material_cert="MATERIAL CERT" in joined,
        note_units=note_units.group(1).lower() if note_units else None,
        dimensions=[
            Dimension(value=d["value"], unit=d.get("unit", unit), tolerance_mm=_tolerance_mm(d.get("tolerance", ""), d.get("unit", unit)))
            for d in truth.get("dimensions", [])
        ],
        gdt_callouts=[GdtCallout(type=g.get("type", ""), value=g.get("value"), datum=g.get("datum") or "") for g in truth.get("gdt_callouts", [])],
        surface_finish=list(truth.get("surface_finish", [])),
        notes=list(truth.get("notes", [])),
        confidence={"ground_truth": 1.0},
    )
