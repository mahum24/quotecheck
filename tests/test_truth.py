from quotecheck.truth import from_truth

TRUTH = {
    "title_block": {"part_number": "PN-1", "material": "6061-T6 Aluminum", "revision": "C", "scale": "1:2", "units": "in", "title": "BRACKET"},
    "dimensions": [{"value": 2.0, "unit": "in", "tolerance": "±0.005"}],
    "gdt_callouts": [{"type": "position", "value": 0.1, "datum": "A"}],
    "surface_finish": ["63 RMS"],
    "treatment": "Anodized Type II",
    "notes": ["QUANTITY: 50 PCS", "GENERAL TOLERANCE: ±0.01", "INSPECT PER AS9102 FIRST ARTICLE"],
}


def test_ground_truth_becomes_a_comparable_read():
    read = from_truth("d", TRUTH)
    assert read.material == "6061-T6 ALUMINUM"
    assert read.quantity == 50
    assert read.first_article is True
    assert read.dimensions[0].value_mm == 50.8
    assert abs(read.dimensions[0].tolerance_mm - 0.127) < 1e-9
