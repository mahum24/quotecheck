"""Save one worked quotation for the README."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from quotecheck import quote as quoting  # noqa: E402
from quotecheck.dataset import load  # noqa: E402
from quotecheck.parse import parse  # noqa: E402
from quotecheck.reader import read as read_sheet  # noqa: E402


def main(index: int = 0) -> None:
    record = list(load(ROOT / "data" / "raw", "test", limit=index + 1))[index]
    read = parse(record.drawing_id, read_sheet(record.image), record.image.width, record.image.height)
    quotation = quoting.build(read)
    payload = {
        "drawing": record.drawing_id,
        "read": {
            "part_number": read.part_number,
            "material": read.material,
            "treatment": read.treatment,
            "units": read.units,
            "quantity": read.quantity,
            "dimensions": [d.to_dict() for d in read.dimensions],
            "surface_finish": read.surface_finish,
            "confidence": {k: round(v, 3) for k, v in read.confidence.items()},
        },
        "quotation": {
            "unit_price_gbp": quotation.unit_price_gbp,
            "total_price_gbp": quotation.total_price_gbp,
            "lead_time_days": quotation.lead_time_days,
            "decision": quotation.decision,
            "reasons": quotation.reasons,
            "conditions": quotation.conditions,
        },
    }
    out = ROOT / "reports"
    out.mkdir(exist_ok=True)
    (out / "example_quotation.json").write_text(json.dumps(payload, indent=2))
    print("example written")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 0)
