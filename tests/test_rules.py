import pytest

from quotecheck.rules import validate
from quotecheck.schema import Dimension, DrawingRead, GdtCallout


def base(**kwargs) -> DrawingRead:
    data = dict(
        drawing_id="t",
        part_number="PN-1",
        material="6061-T6 ALUMINUM",
        treatment="ANODIZED TYPE II",
        units="mm",
        note_units="mm",
        dimensions=[Dimension(value=100.0, unit="mm", tolerance_mm=0.1)],
        confidence={"material": 1.0},
    )
    data.update(kwargs)
    return DrawingRead(**data)


def codes(read: DrawingRead) -> set[str]:
    return {f.code for f in validate(read)}


def test_a_clean_sheet_raises_nothing_blocking():
    assert not {f.code for f in validate(base()) if f.severity == "block"}


def test_anodising_on_steel_is_blocked():
    read = base(material="AISI 4140 STEEL", treatment="ANODIZED TYPE II")
    assert "TREATMENT_MATERIAL_INCOMPATIBLE" in codes(read)


def test_tolerance_tighter_than_the_cell_can_hold_is_blocked():
    read = base(dimensions=[Dimension(value=100.0, unit="mm", tolerance_mm=0.004)])
    assert "TOLERANCE_BELOW_CAPABILITY" in codes(read)


def test_structural_steel_is_not_released_for_aerospace():
    assert "MATERIAL_NOT_APPROVED" in codes(base(material="A36 STEEL"))


def test_galvanising_is_blocked_only_on_a_controlled_part():
    read = base(material="AISI 1018 STEEL", treatment="HOT DIP GALVANIZED")
    assert "TREATMENT_NOT_PERMITTED" not in codes(read)
    assert "TREATMENT_NOT_PERMITTED" in codes(base(material="AISI 1018 STEEL", treatment="HOT DIP GALVANIZED", first_article=True))


def test_datum_free_position_callout_is_blocked_when_the_symbol_is_known():
    read = base(gdt_callouts=[GdtCallout(type="position", value=0.1, datum="")])
    assert "GDT_DATUM_MISSING" in codes(read)


def test_flatness_needs_no_datum():
    read = base(gdt_callouts=[GdtCallout(type="flatness", value=0.1, datum="")])
    assert "GDT_DATUM_MISSING" not in codes(read)


def test_mixed_finish_units_are_flagged_for_review():
    read = base(surface_finish=["Ra 1.6 μm", "63 RMS"])
    assert "MIXED_FINISH_UNITS" in codes(read)


@pytest.mark.parametrize("quantity,expected", [(10, False), (900, True)])
def test_batch_limit(quantity, expected):
    assert ("QUANTITY_ABOVE_BATCH" in codes(base(quantity=quantity))) is expected
