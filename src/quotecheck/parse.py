"""Turn located text into a DrawingRead, with a confidence per field.

Nothing here invents a value. Where a reading is ambiguous the field is left
empty or carries a low confidence, which is what sends the RFQ to an engineer
instead of into an automatic quotation.
"""
from __future__ import annotations

import difflib
import re

from . import catalogue
from .reader import TextItem
from .schema import Dimension, DrawingRead, GdtCallout

# Tolerance classes a drawing office actually uses. A reading is snapped to the
# nearest class, and snapping costs confidence.
TOLERANCE_LADDER_MM = [0.005, 0.01, 0.02, 0.05, 0.1, 0.25, 0.5, 1.0]
TOLERANCE_LADDER_IN = [0.0005, 0.001, 0.002, 0.005, 0.01, 0.02, 0.05]

_LABEL_RE = re.compile(r"^(PART NO|MATERIAL|DRAWN BY|DATE|FINISH|REV|SCALE|SHEET)\b[: ]*(.*)$", re.I)
_DIM_RE = re.compile(r"(?P<value>\d+(?:\.\d+)?)\s*(?P<unit>mm|in|ifn|jn)?\s*[±=+]\s*(?P<tol>\d+(?:\.\d+)?)", re.I)


def normalise_number_text(text: str) -> str:
    """Repair the marks OCR puts where a decimal point should be.

    A decimal point between two digits comes back as a comma, a hyphen or an
    underscore often enough to be worth repairing explicitly; anywhere else
    those characters are left alone.
    """
    cleaned = text.replace(" ", "")
    cleaned = re.sub(r"(?<=\d)[,\-_'`](?=\d)", ".", cleaned)
    cleaned = re.sub(r"(?<=\d)[a-z]+(?=mm|in\b)", "", cleaned, flags=re.I)
    return cleaned
_RA_RE = re.compile(r"(?:Ra\s*)?(\d+(?:\.\d+)?)\s*(?:μ|µ|u)m", re.I)
_RMS_RE = re.compile(r"(\d+(?:\.\d+)?)\s*RMS", re.I)
_DATUM_RE = re.compile(r"^[A-C](?:\|[A-C])*$")
_GDT_VALUE_RE = re.compile(r"^(\d\.\d{3})([A-C])?$")

# The 21 words that make up every part title in the dataset's TRAINING split.
# OCR reliably reads the title but drops the space between its words, so the
# string is segmented back against this vocabulary. Taken from the training
# split only; the validation and test splits were never looked at.
TITLE_WORDS = [
    "ADAPTER", "ARM", "ASSEMBLY", "BASE", "BEARING", "BRACKET", "CLIP", "COVER", "FLANGE",
    "GUSSET", "HOUSING", "MOTOR", "MOUNT", "MOUNTING", "PIVOT", "PLATE", "RETAINER", "RING",
    "SHAFT", "SPACER", "SUPPORT",
]


def segment_title(text: str) -> str | None:
    """Put the spaces back into a run-together part title.

    Longest match first, so MOUNTING is preferred over MOUNT. Returns None when
    the string cannot be segmented, which keeps a misread out of the record
    rather than guessing at it.
    """
    source = re.sub(r"[^A-Z]", "", (text or "").upper())
    if not source:
        return None
    words: list[str] = []
    i = 0
    vocabulary = sorted(TITLE_WORDS, key=len, reverse=True)
    while i < len(source):
        for word in vocabulary:
            if source.startswith(word, i):
                words.append(word)
                i += len(word)
                break
        else:
            return None
    return " ".join(words)


GDT_TYPES = [
    "flatness", "parallelism", "cylindricity", "concentricity", "runout", "total_runout",
    "straightness", "circularity", "perpendicularity", "symmetry", "angularity", "position",
]


# A quoted part on these drawings is a machined detail, not a building. Values
# outside this range mean OCR dropped the decimal point, which it does far more
# often than it drops a digit.
PLAUSIBLE_MM = (5.0, 600.0)
PLAUSIBLE_IN = (0.05, 40.0)


def _decimal_variants(value: float) -> list[float]:
    digits = f"{value:.10g}".replace(".", "").lstrip("0") or "0"
    out: list[float] = []
    for cut in range(1, len(digits) + 1):
        head, tail = digits[:cut], digits[cut:]
        try:
            out.append(float(head + ("." + tail if tail else "")))
        except ValueError:
            continue
    return [v for v in dict.fromkeys(out) if v > 0]


def _restore_decimal(value: float, unit: str) -> tuple[float, bool]:
    """Put the decimal point back when the read value cannot be a real part.

    Only applied when the value as read is outside the plausible range, so a
    correctly read dimension is never touched. Among the placements that are
    plausible the largest is taken, because these drawings are dominated by
    overall sizes rather than small features.
    """
    low, high = PLAUSIBLE_IN if unit.startswith("in") else PLAUSIBLE_MM
    if low <= value <= high:
        return value, False
    candidates = [v for v in _decimal_variants(value) if low <= v <= high]
    if not candidates:
        return value, False
    return max(candidates), True


def _snap_tolerance(value: float, unit: str) -> tuple[float, bool]:
    ladder = TOLERANCE_LADDER_IN if unit.startswith("in") else TOLERANCE_LADDER_MM
    nearest = min(ladder, key=lambda t: abs(t - value))
    return (value, False) if abs(nearest - value) < 1e-9 else (nearest, True)


def _closest(value: str, known: list[str], cutoff: float = 0.6) -> tuple[str | None, float]:
    value = (value or "").strip()
    if not value:
        return None, 0.0
    upper = value.upper()
    exact = [k for k in known if k.upper() == upper]
    if exact:
        return exact[0], 1.0
    match = difflib.get_close_matches(upper, [k.upper() for k in known], n=1, cutoff=cutoff)
    if not match:
        return None, 0.0
    chosen = next(k for k in known if k.upper() == match[0])
    return chosen, round(difflib.SequenceMatcher(None, upper, match[0]).ratio(), 3)


def _value_right_of(items: list[TextItem], label: str, max_dx: float = 420.0, max_dy: float = 14.0) -> tuple[str | None, float]:
    """Read the cell to the right of a title-block label."""
    anchors = [t for t in items if t.text.upper().rstrip(":").startswith(label)]
    if not anchors:
        return None, 0.0
    anchor = anchors[0]
    same = re.sub(rf"^{label}\s*:?\s*", "", anchor.text, flags=re.I).strip()
    if same:
        return same, anchor.score
    right = [t for t in items if 0 < t.x - anchor.x < max_dx and abs(t.cy - anchor.cy) < max_dy and t is not anchor]
    if not right:
        return None, 0.0
    best = min(right, key=lambda t: t.x)
    return best.text.strip(), best.score


def parse(drawing_id: str, items: list[TextItem], width: int, height: int) -> DrawingRead:
    sheet = [t for t in items if t.source == "sheet"]
    read = DrawingRead(drawing_id=drawing_id)
    conf: dict[str, float] = {}

    # --- title block (bottom right) -------------------------------------
    block = [t for t in sheet if t.x > width * 0.70 and t.y > height * 0.74]
    part, c = _value_right_of(block, "PART NO")
    read.part_number, conf["part_number"] = part, c
    material_raw, c = _value_right_of(block, "MATERIAL")
    material, mc = _closest(material_raw or "", list(catalogue.MATERIALS))
    read.material = material or (material_raw.upper() if material_raw else None)
    conf["material"] = round(c * mc, 3)

    # The part title is the line sitting directly above the PART NO row of the
    # title block, so it is found relative to that anchor rather than by a fixed
    # band of the page.
    anchors = [t for t in block if t.text.upper().startswith("PART NO")]
    header = []
    if anchors:
        anchor = anchors[0]
        header = [
            t
            for t in block
            if ":" not in t.text and 10 < anchor.y - t.y < 60 and abs(t.x - anchor.x) < 60
        ]
    if header:
        best = max(header, key=lambda t: t.y)
        segmented = segment_title(best.text)
        read.title = segmented or best.text.strip()
        conf["title"] = round(best.score * (1.0 if segmented else 0.5), 3)
    else:
        conf["title"] = 0.0

    # --- sheet corner (top right) ---------------------------------------
    corner = [t for t in sheet if t.x > width * 0.70 and t.y < height * 0.12]
    rev, c = _value_right_of(corner, "REV")
    read.revision, conf["revision"] = (rev.strip() if rev else None), c
    scale, c = _value_right_of(corner, "SCALE")
    read.scale, conf["scale"] = (scale.strip() if scale else None), c

    # --- finish note (bottom left) --------------------------------------
    finish_items = [t for t in sheet if t.x < width * 0.45 and t.y > height * 0.85 and "FINISH" in t.text.upper()]
    if finish_items:
        raw = re.sub(r"^FINISH\s*:?\s*", "", finish_items[0].text, flags=re.I)
        # "ANODIZED TYPE III" comes back as "Type IlI" or "Type 1II"; without
        # this the fuzzy match cannot separate Type II from Type III.
        raw = re.sub(r"(TYPE\s*)([IL1|!]+)", lambda m: m.group(1) + re.sub(r"[L1|!]", "I", m.group(2)), raw.upper())
        treatment, tc = _closest(raw, list(catalogue.TREATMENTS))
        read.treatment = treatment or raw.upper()
        conf["treatment"] = round(finish_items[0].score * tc, 3)
    else:
        conf["treatment"] = 0.0

    # --- notes (top left) -----------------------------------------------
    note_items = sorted((t for t in sheet if t.x < width * 0.45 and t.y < height * 0.25), key=lambda t: t.y)
    notes: list[str] = []
    note_scores: list[float] = []
    for t in note_items:
        text = t.text.strip()
        if text.upper().startswith("NOTES"):
            continue
        text = re.sub(r"^\d+\s*[.)]\s*", "", text)
        notes.append(text)
        note_scores.append(t.score)
    read.notes = notes
    conf["notes"] = round(sum(note_scores) / len(note_scores), 3) if note_scores else 0.0
    # An absent optional field is not a low-confidence read, so it is simply not
    # recorded: only evidence that was found carries a confidence.

    joined = " | ".join(notes).upper()
    qty = re.search(r"QUANTITY\s*:?\s*(\d+)", joined)
    read.quantity = int(qty.group(1)) if qty else None
    if qty:
        conf["quantity"] = conf["notes"]
    gen = re.search(r"GENERAL TOLERANCE\s*:?\s*[±+]?\s*(\d+(?:\.\d+)?)", joined)
    read.general_tolerance_mm = float(gen.group(1)) if gen else None
    read.first_article = "AS9102" in joined
    read.material_cert = "MATERIAL CERT" in joined
    note_units = re.search(r"ALL DIMENSIONS IN (MM|IN)", joined)
    read.note_units = note_units.group(1).lower() if note_units else None

    # --- dimensions ------------------------------------------------------
    # Readings of the same callout are grouped by where they sit on the page.
    # A fixed grid splits a callout that straddles a cell boundary, so the
    # groups are grown from the readings themselves.
    found: list[tuple[float, float, float, str, float, float]] = []
    for t in items:
        m = _DIM_RE.search(normalise_number_text(t.text))
        if not m:
            continue
        try:
            value = float(m.group("value"))
            tol = float(m.group("tol"))
        except ValueError:
            continue
        unit = (m.group("unit") or "").lower()
        unit = "in" if unit in {"in", "ifn", "jn"} else ("mm" if unit == "mm" else "")
        found.append((t.cx, t.cy, value, unit, tol, t.score))

    clusters: list[list[tuple[float, float, float, str, float, float]]] = []
    for item in sorted(found, key=lambda f: (f[1], f[0])):
        for cluster in clusters:
            if any(abs(other[0] - item[0]) < 55 and abs(other[1] - item[1]) < 16 for other in cluster):
                cluster.append(item)
                break
        else:
            clusters.append([item])

    dims: list[Dimension] = []
    dim_scores: list[float] = []
    for cluster in clusters:
        group = [(value, tol, unit, score) for _cx, _cy, value, unit, tol, score in cluster]
        votes: dict[tuple[float, float], list[float]] = {}
        for value, tol, _unit, score in group:
            votes.setdefault((value, tol), []).append(score)
        best = max(votes, key=lambda k: (len(votes[k]), sum(votes[k])))
        agreement = len(votes[best]) / len(group)
        units = [u for _, _, u, _ in group if u]
        unit = max(set(units), key=units.count) if units else (read.note_units or "mm")
        tol, snapped = _snap_tolerance(best[1], unit)
        value, shifted = _restore_decimal(best[0], unit)
        score = (
            float(sum(votes[best]) / len(votes[best]))
            * (0.55 + 0.45 * agreement)
            * (0.85 if snapped else 1.0)
            * (0.75 if shifted else 1.0)
        )
        dims.append(Dimension(value=value, unit=unit, tolerance_mm=tol * (catalogue.MM_PER_INCH if unit == "in" else 1.0)))
        dim_scores.append(round(score, 4))
    read.dimensions = dims
    conf["dimensions"] = round(sum(dim_scores) / len(dim_scores), 3) if dim_scores else 0.0

    units_votes = [d.unit for d in dims if d.unit]
    read.units = read.note_units or (max(set(units_votes), key=units_votes.count) if units_votes else None)
    if read.note_units:
        conf["units"] = 0.95
    elif units_votes:
        # No "ALL DIMENSIONS IN ..." note: the unit suffix on the callouts is the
        # only evidence, so unanimous suffixes are trusted and a split vote is not.
        agreement = units_votes.count(max(set(units_votes), key=units_votes.count)) / len(units_votes)
        conf["units"] = round(0.60 + 0.30 * agreement, 3)
    else:
        conf["units"] = 0.0

    # One sheet is dimensioned in one system; a stray unit on a single callout is
    # a misread, so the sheet's unit is applied to every dimension.
    if read.units:
        for d in dims:
            if d.unit != read.units:
                d.unit = read.units
                d.value, _ = _restore_decimal(d.value, read.units)

    # --- surface finish ---------------------------------------------------
    finishes: list[str] = []
    finish_scores: list[float] = []
    for t in sheet:
        ra = _RA_RE.search(t.text)
        rms = _RMS_RE.search(t.text)
        if ra:
            finishes.append(f"Ra {ra.group(1)} μm")
            finish_scores.append(t.score)
        elif rms:
            finishes.append(f"{rms.group(1)} RMS")
            finish_scores.append(t.score)
    read.surface_finish = sorted(set(finishes))
    if finish_scores:
        conf["surface_finish"] = round(sum(finish_scores) / len(finish_scores), 3)

    # --- GD&T frames ------------------------------------------------------
    callouts: list[GdtCallout] = []
    gdt_scores: list[float] = []
    for t in sheet:
        m = _GDT_VALUE_RE.match(t.text.replace(" ", ""))
        if not m:
            continue
        datum = m.group(2)
        if datum is None:
            right = [o for o in sheet if 0 < o.x - t.x < 90 and abs(o.cy - t.cy) < 12 and _DATUM_RE.match(o.text.strip())]
            datum = right[0].text.strip() if right else ""
        callouts.append(GdtCallout(type="", value=float(m.group(1)), datum=datum))
        gdt_scores.append(t.score)
    read.gdt_callouts = callouts
    if gdt_scores:
        conf["gdt_callouts"] = round(sum(gdt_scores) / len(gdt_scores), 3)

    read.confidence = conf
    return read
