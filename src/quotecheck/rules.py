"""Technical and compliance checks on what the drawing was read to say.

Each check is one named function, so every finding on a quotation can be traced
to the clause that produced it. The model reads the sheet; these rules decide
whether what it read can be accepted, and they run identically on the true
drawing data, which is how the pipeline is scored.
"""
from __future__ import annotations

from collections.abc import Callable

from . import catalogue
from .schema import DrawingRead, Finding

Rule = Callable[[DrawingRead], Finding | None]
_RULES: list[tuple[str, Rule]] = []


def rule(code: str):
    def wrap(fn: Rule) -> Rule:
        _RULES.append((code, fn))
        return fn

    return wrap


@rule("MATERIAL_NOT_APPROVED")
def _material(read: DrawingRead) -> Finding | None:
    if not read.material:
        return Finding("MATERIAL_NOT_APPROVED", "review", "No material could be read from the title block.")
    entry = catalogue.material_entry(read.material)
    if entry is None:
        return Finding("MATERIAL_NOT_APPROVED", "block", f"{read.material} is not in the approved material list.")
    if not entry["approved"]:
        return Finding("MATERIAL_NOT_APPROVED", "block", f"{read.material} is not released for aerospace work at this site.")
    return None


@rule("TOLERANCE_BELOW_CAPABILITY")
def _tolerance(read: DrawingRead) -> Finding | None:
    for d in read.dimensions:
        if d.tolerance_mm is None:
            continue
        band = catalogue.capability_mm(d.value_mm)
        if d.tolerance_mm < band:
            return Finding(
                "TOLERANCE_BELOW_CAPABILITY",
                "block",
                f"{d.value} {d.unit} at +/-{d.tolerance_mm:.4f} mm is tighter than the {band:.3f} mm cell capability.",
            )
    return None


@rule("TREATMENT_MATERIAL_INCOMPATIBLE")
def _treatment(read: DrawingRead) -> Finding | None:
    entry = catalogue.treatment_entry(read.treatment)
    cls = catalogue.material_class(read.material)
    if entry is None or cls is None:
        return None
    if cls not in entry["classes"]:
        return Finding("TREATMENT_MATERIAL_INCOMPATIBLE", "block", f"{read.treatment} cannot be applied to {read.material}.")
    return None


@rule("TREATMENT_NOT_PERMITTED")
def _treatment_permitted(read: DrawingRead) -> Finding | None:
    entry = catalogue.treatment_entry(read.treatment)
    if entry is None:
        return None
    if not entry["aerospace_ok"] and (read.first_article or read.material_cert):
        return Finding("TREATMENT_NOT_PERMITTED", "block", f"{read.treatment} is not permitted on a part released to an aerospace standard.")
    return None


@rule("SURFACE_FINISH_BELOW_CAPABILITY")
def _finish(read: DrawingRead) -> Finding | None:
    for text in read.surface_finish:
        ra = catalogue.ra_micrometres(text)
        if ra is not None and ra < catalogue.BEST_RA_UM:
            return Finding("SURFACE_FINISH_BELOW_CAPABILITY", "review", f"{text} is Ra {ra:.2f} um and needs an outside grinding operation.")
    return None


@rule("MIXED_FINISH_UNITS")
def _mixed_units(read: DrawingRead) -> Finding | None:
    kinds = {"rms" if "RMS" in f.upper() else "ra" for f in read.surface_finish}
    if len(kinds) > 1:
        return Finding("MIXED_FINISH_UNITS", "review", "Surface finish is called up in both Ra and RMS on the same sheet.")
    return None


@rule("GDT_DATUM_MISSING")
def _datum(read: DrawingRead) -> Finding | None:
    for callout in read.gdt_callouts:
        # Only checked when the characteristic symbol is known. The reader finds
        # the frame and its value but does not classify the symbol, so this rule
        # is silent on an automatic read: see GDT_SYMBOL_UNRESOLVED.
        if callout.type in {"position", "perpendicularity", "parallelism", "angularity", "concentricity", "symmetry", "runout", "total_runout"} and not callout.datum:
            return Finding("GDT_DATUM_MISSING", "block", f"{callout.type or 'A GD&T callout'} references no datum.")
    return None


@rule("GDT_TIGHTER_THAN_TOLERANCE")
def _gdt_tight(read: DrawingRead) -> Finding | None:
    if read.general_tolerance_mm is None:
        return None
    for callout in read.gdt_callouts:
        if callout.value is not None and callout.value < read.general_tolerance_mm / 10:
            return Finding(
                "GDT_TIGHTER_THAN_TOLERANCE",
                "review",
                f"Geometric control {callout.value} mm is an order tighter than the {read.general_tolerance_mm} mm general tolerance.",
            )
    return None


@rule("UNITS_INCONSISTENT")
def _units(read: DrawingRead) -> Finding | None:
    units = {d.unit for d in read.dimensions if d.unit}
    if len(units) > 1:
        return Finding("UNITS_INCONSISTENT", "block", "Dimensions are called up in more than one unit system.")
    if read.note_units and units and read.note_units not in units:
        return Finding("UNITS_INCONSISTENT", "block", f"Notes say {read.note_units} but the dimensions are in {sorted(units)[0]}.")
    return None


@rule("QUANTITY_ABOVE_BATCH")
def _quantity(read: DrawingRead) -> Finding | None:
    if read.quantity is not None and read.quantity > catalogue.MAX_BATCH_QTY:
        return Finding("QUANTITY_ABOVE_BATCH", "review", f"{read.quantity} off is above the {catalogue.MAX_BATCH_QTY} batch limit for one release.")
    return None


@rule("FIRST_ARTICLE_REQUIRED")
def _fai(read: DrawingRead) -> Finding | None:
    if read.first_article:
        return Finding("FIRST_ARTICLE_REQUIRED", "info", "AS9102 first article inspection is required and is priced into the quotation.")
    return None


@rule("MATERIAL_CERT_REQUIRED")
def _cert(read: DrawingRead) -> Finding | None:
    if read.material_cert:
        return Finding("MATERIAL_CERT_REQUIRED", "info", "Material certification is required; the purchase order must call it up.")
    return None


@rule("GDT_SYMBOL_UNRESOLVED")
def _gdt_symbol(read: DrawingRead) -> Finding | None:
    unknown = [c for c in read.gdt_callouts if not c.type]
    if unknown:
        return Finding(
            "GDT_SYMBOL_UNRESOLVED",
            "info",
            f"{len(unknown)} geometric control frame(s) read without classifying the characteristic symbol; an inspector must confirm them.",
        )
    return None


@rule("NO_DIMENSIONS_READ")
def _no_dims(read: DrawingRead) -> Finding | None:
    if not read.dimensions:
        return Finding("NO_DIMENSIONS_READ", "block", "No dimension could be read from the sheet.")
    return None


def validate(read: DrawingRead) -> list[Finding]:
    found = [f for _, fn in _RULES if (f := fn(read)) is not None]
    order = {"block": 0, "review": 1, "info": 2}
    return sorted(found, key=lambda f: order[f.severity])


def rule_codes() -> list[str]:
    return [code for code, _ in _RULES]
