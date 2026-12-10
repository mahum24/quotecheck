"""Score the pipeline on a held-out split.

Two kinds of number matter here. The first is how much of each sheet was read
correctly. The second, and the one a quoting cell would actually care about, is
whether the decision and the price that came out of the automatic read match the
decision and the price that come out of the drawing's own data.
"""
from __future__ import annotations

import json
from pathlib import Path
from statistics import median
from typing import Any

from . import quote as quoting
from .dataset import Record, load
from .parse import parse
from .reader import read as read_sheet
from .rules import validate
from .truth import from_truth

FIELDS = ["part_number", "title", "material", "revision", "scale", "units", "treatment", "quantity"]
BLOCKING = {"block"}


def _dim_key(value: float, unit: str) -> tuple[str, float]:
    return unit, round(value, 2)


def score_record(record: Record) -> dict[str, Any]:
    read = parse(record.drawing_id, read_sheet(record.image), record.image.width, record.image.height)
    truth = from_truth(record.drawing_id, record.truth)

    fields = {}
    for name in FIELDS:
        got, want = getattr(read, name), getattr(truth, name)
        if isinstance(want, str):
            want = want.upper()
            got = got.upper() if isinstance(got, str) else got
        fields[name] = got == want

    want_dims = {_dim_key(d.value, d.unit) for d in truth.dimensions}
    got_dims = {_dim_key(d.value, d.unit) for d in read.dimensions}
    want_fin = {f.strip().upper() for f in truth.surface_finish}
    got_fin = {f.strip().upper() for f in read.surface_finish}

    read_quote = quoting.build(read)
    truth_quote = quoting.build(truth)
    truth_findings = {f.code for f in validate(truth) if f.severity in BLOCKING}
    read_findings = {f.code for f in read_quote.findings if f.severity in BLOCKING}

    price_error = (
        abs(read_quote.unit_price_gbp - truth_quote.unit_price_gbp) / truth_quote.unit_price_gbp * 100
        if truth_quote.unit_price_gbp
        else 0.0
    )

    return {
        "drawing_id": record.drawing_id,
        "fields": fields,
        "all_fields_correct": all(fields.values()),
        "mean_confidence": round(read.mean_confidence, 4),
        "dimensions_recalled": len(want_dims & got_dims),
        "dimensions_expected": len(want_dims),
        "dimensions_read": len(got_dims),
        "finish_recalled": len(want_fin & got_fin),
        "finish_expected": len(want_fin),
        "gdt_frames_read": len(read.gdt_callouts),
        "gdt_frames_expected": len(truth.gdt_callouts),
        "read_decision": read_quote.decision,
        "truth_decision": truth_quote.decision,
        "read_blocking": sorted(read_findings),
        "truth_blocking": sorted(truth_findings),
        "price_error_pct": round(price_error, 3),
        "read_price": read_quote.unit_price_gbp,
        "truth_price": truth_quote.unit_price_gbp,
        "lead_time_error_days": abs(read_quote.lead_time_days - truth_quote.lead_time_days),
    }


def summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows)
    field_acc = {f: round(sum(r["fields"][f] for r in rows) / n, 4) for f in FIELDS}
    dim_recall = sum(r["dimensions_recalled"] for r in rows) / max(1, sum(r["dimensions_expected"] for r in rows))
    dim_precision = sum(r["dimensions_recalled"] for r in rows) / max(1, sum(r["dimensions_read"] for r in rows))
    fin_recall = sum(r["finish_recalled"] for r in rows) / max(1, sum(r["finish_expected"] for r in rows))

    tp = sum(len(set(r["read_blocking"]) & set(r["truth_blocking"])) for r in rows)
    fp = sum(len(set(r["read_blocking"]) - set(r["truth_blocking"])) for r in rows)
    fn = sum(len(set(r["truth_blocking"]) - set(r["read_blocking"])) for r in rows)

    escalate_truth = [r for r in rows if r["truth_decision"] == "escalate"]
    auto_read = [r for r in rows if r["read_decision"] == "auto_quote"]
    escaped = [r for r in auto_read if r["truth_blocking"]]

    ranked = sorted(rows, key=lambda r: r["mean_confidence"], reverse=True)
    fifth = ranked[: max(1, n // 5)]

    return {
        "drawings": n,
        "field_accuracy": field_acc,
        "field_accuracy_overall": round(sum(field_acc.values()) / len(field_acc), 4),
        "all_fields_correct": round(sum(r["all_fields_correct"] for r in rows) / n, 4),
        "all_fields_correct_top_confidence_fifth": round(sum(r["all_fields_correct"] for r in fifth) / len(fifth), 4),
        "dimension_recall": round(dim_recall, 4),
        "dimension_precision": round(dim_precision, 4),
        "surface_finish_recall": round(fin_recall, 4),
        "gdt_frame_recall": round(
            sum(min(r["gdt_frames_read"], r["gdt_frames_expected"]) for r in rows) / max(1, sum(r["gdt_frames_expected"] for r in rows)), 4
        ),
        "blocking_finding_precision": round(tp / (tp + fp), 4) if tp + fp else 0.0,
        "blocking_finding_recall": round(tp / (tp + fn), 4) if tp + fn else 0.0,
        "decision_agreement": round(sum(r["read_decision"] == r["truth_decision"] for r in rows) / n, 4),
        "truth_escalation_rate": round(len(escalate_truth) / n, 4),
        "read_auto_quote_rate": round(len(auto_read) / n, 4),
        "escaped_blocking_findings": len(escaped),
        "median_price_error_pct": round(median(r["price_error_pct"] for r in rows), 3),
        "median_price_error_pct_auto_quoted": round(median([r["price_error_pct"] for r in auto_read]), 3) if auto_read else None,
        "median_lead_time_error_days": round(median(r["lead_time_error_days"] for r in rows), 2),
    }


def run(raw_dir: Path, split: str, limit: int | None = None) -> dict[str, Any]:
    rows = [score_record(record) for record in load(raw_dir, split, limit=limit)]
    return {"split": split, "summary": summarise(rows), "rows": rows}


def write_report(raw_dir: Path, split: str, out_dir: Path, limit: int | None = None) -> Path:
    result = run(raw_dir, split, limit=limit)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"evaluation_{split}.json"
    path.write_text(json.dumps(result, indent=2))
    return path
