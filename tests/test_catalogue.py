from quotecheck import catalogue


def test_capability_tightens_with_smaller_features():
    assert catalogue.capability_mm(5.0) < catalogue.capability_mm(100.0)
    assert catalogue.capability_mm(100.0) < catalogue.capability_mm(1000.0)


def test_material_lookup_is_case_insensitive():
    assert catalogue.material_class("6061-t6 aluminum") == "aluminium"
    assert catalogue.material_entry("not a material") is None


def test_rms_and_ra_normalise_to_micrometres():
    assert catalogue.ra_micrometres("Ra 1.6 μm") == 1.6
    rms = catalogue.ra_micrometres("63 RMS")
    assert rms is not None and 1.0 < rms < 2.0
    assert catalogue.ra_micrometres("smooth") is None
