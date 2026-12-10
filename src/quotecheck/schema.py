"""Structures shared by reading, validation and quoting."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any


@dataclass
class Dimension:
    value: float
    unit: str
    tolerance_mm: float | None

    @property
    def value_mm(self) -> float:
        from .catalogue import MM_PER_INCH

        return self.value * MM_PER_INCH if self.unit.lower().startswith("in") else self.value

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class GdtCallout:
    type: str
    value: float | None
    datum: str | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DrawingRead:
    """What the pipeline believes the drawing says, and how sure it is."""

    drawing_id: str
    part_number: str | None = None
    title: str | None = None
    material: str | None = None
    revision: str | None = None
    scale: str | None = None
    units: str | None = None
    treatment: str | None = None
    quantity: int | None = None
    general_tolerance_mm: float | None = None
    first_article: bool = False
    material_cert: bool = False
    note_units: str | None = None
    dimensions: list[Dimension] = field(default_factory=list)
    gdt_callouts: list[GdtCallout] = field(default_factory=list)
    surface_finish: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    confidence: dict[str, float] = field(default_factory=dict)

    @property
    def mean_confidence(self) -> float:
        if not self.confidence:
            return 0.0
        return sum(self.confidence.values()) / len(self.confidence)

    def to_dict(self) -> dict[str, Any]:
        out = asdict(self)
        out["dimensions"] = [d.to_dict() for d in self.dimensions]
        out["gdt_callouts"] = [g.to_dict() for g in self.gdt_callouts]
        out["mean_confidence"] = round(self.mean_confidence, 4)
        return out


@dataclass
class Finding:
    code: str
    severity: str  # block | review | info
    message: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Quotation:
    drawing_id: str
    unit_price_gbp: float
    total_price_gbp: float
    lead_time_days: int
    decision: str  # auto_quote | escalate
    reasons: list[str] = field(default_factory=list)
    conditions: list[str] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    mean_confidence: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        out = asdict(self)
        out["findings"] = [f.to_dict() for f in self.findings]
        return out
