from quotecheck.quote import build, lead_time_days, price
from quotecheck.schema import Dimension, DrawingRead


def read(**kwargs) -> DrawingRead:
    data = dict(
        drawing_id="t",
        part_number="PN-1",
        material="6061-T6 ALUMINUM",
        treatment="ANODIZED TYPE II",
        units="mm",
        note_units="mm",
        quantity=10,
        dimensions=[Dimension(value=100.0, unit="mm", tolerance_mm=0.1)],
        confidence={"part_number": 1.0, "material": 1.0, "treatment": 1.0, "units": 1.0, "dimensions": 1.0},
    )
    data.update(kwargs)
    return DrawingRead(**data)


def test_titanium_costs_more_than_aluminium_for_the_same_part():
    al, _ = price(read())
    ti, _ = price(read(material="TITANIUM GRADE 5"))
    assert ti > al


def test_a_tighter_tolerance_costs_more():
    loose, _ = price(read(dimensions=[Dimension(value=100.0, unit="mm", tolerance_mm=0.5)]))
    tight, _ = price(read(dimensions=[Dimension(value=100.0, unit="mm", tolerance_mm=0.014)]))
    assert tight > loose


def test_first_article_adds_time():
    assert lead_time_days(read(first_article=True)) > lead_time_days(read())


def test_a_clean_high_confidence_sheet_is_quoted_automatically():
    assert build(read()).decision == "auto_quote"


def test_a_blocking_finding_stops_the_quotation():
    quotation = build(read(material="AISI 4140 STEEL"))
    assert quotation.decision == "escalate"
    assert any("TREATMENT_MATERIAL_INCOMPATIBLE" in r for r in quotation.reasons)


def test_a_review_finding_becomes_a_condition_not_a_stop():
    quotation = build(read(quantity=900))
    assert quotation.decision == "auto_quote"
    assert any("QUANTITY_ABOVE_BATCH" in c for c in quotation.conditions)


def test_an_unreadable_field_stops_the_quotation():
    quotation = build(read(confidence={"part_number": 1.0, "material": 0.4, "treatment": 1.0, "units": 1.0, "dimensions": 1.0}))
    assert quotation.decision == "escalate"
