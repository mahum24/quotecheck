from quotecheck.parse import _restore_decimal, _snap_tolerance, normalise_number_text


def test_decimal_is_restored_only_when_the_value_is_impossible():
    assert _restore_decimal(181.0, "mm") == (181.0, False)
    assert _restore_decimal(18105.0, "mm") == (181.05, True)
    assert _restore_decimal(0.954, "in") == (0.954, False)
    assert _restore_decimal(19712.0, "in") == (19.712, True)


def test_tolerance_snaps_to_a_drawing_office_class():
    assert _snap_tolerance(0.05, "mm") == (0.05, False)
    assert _snap_tolerance(0.051, "mm") == (0.05, True)
    assert _snap_tolerance(0.0049, "in") == (0.005, True)


def test_ocr_marks_between_digits_become_a_decimal_point():
    assert normalise_number_text("161-2 mm ±0.05").startswith("161.2")
    assert normalise_number_text("303,0mm±0.05").startswith("303.0")
    assert "-" in normalise_number_text("PN-24115")


def test_title_is_segmented_against_the_training_vocabulary():
    from quotecheck.parse import segment_title

    assert segment_title("BEARINGHOUSING") == "BEARING HOUSING"
    assert segment_title("MOUNTINGBRACKET") == "MOUNTING BRACKET"
    assert segment_title("NOTAPARTNAME") is None
