"""Local vector and alignment tests. No real AutoCAD, installed fonts or OCR service."""

import pytest


def test_grid_wire_and_mask_do_not_share_pixels():
    np = pytest.importorskip("numpy")
    pytest.importorskip("cv2")
    from cader_mcp.sheet_native import isolate

    ink = np.zeros((80, 120), np.uint8)
    ink[20:40, 42:45] = 1
    ink[20:40, 55:58] = 1
    ink[29:31, 10:110] = 1
    used = np.zeros_like(ink)
    box, mask, separated = isolate(ink, used, [41, 19, 59, 41])
    assert box == [42, 20, 58, 40] and separated
    used[20:40, 42:58] = mask
    assert not (used[29:31]).any()
    assert (ink - used)[29:31, 10:110].all()
    assert isolate(ink, used, [41, 19, 59, 41]) is None


def test_centered_text_round_trip_and_offset_grid(tmp_path):
    np = pytest.importorskip("numpy")
    ezdxf = pytest.importorskip("ezdxf")
    from cader_mcp.sheet_alignment import align, origin, placement
    from cader_mcp.sheet_live import entity, verify_entities

    ink = np.zeros((140, 160), np.uint8)
    ink[20:120, 20] = ink[20:120, 120] = 1
    ink[20, 20:121] = ink[120, 20:121] = 1
    original = dict(type="TEXT", layer="LABELS", at=[50, -79], value="K1", factor=1, height=20)
    row = original.copy()
    assert not align(ink, [original], [[50, 60, 91, 81]], existing=1)
    assert "align" not in original
    edits = align(ink, [row], [[50, 60, 91, 81]])
    assert len(edits) == 1
    assert row["align"] == "MIDDLE_CENTER" and row["at"] == [70, -70]
    assert origin(row, 41, 21) == (50, 60)
    assert not align(ink, [original], [[30, 60, 71, 81]])
    assert "(72 . 1)" in entity(row) and "(73 . 2)" in entity(row)
    doc = ezdxf.new("R2010")
    e = doc.modelspace().add_text(row["value"])
    e.set_placement(row["at"], align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)
    doc.saveas(tmp_path / "sample.dxf")
    r = ezdxf.readfile(tmp_path / "sample.dxf").modelspace()[0]
    assert placement(r) == (row["at"], {"align": "MIDDLE_CENTER"})
    stream = tmp_path / "readback.txt"
    stream.write_text("TEXT\nLABELS\n20\nK1\n0\n1\n1\n2\n70\n-70\nEND\n")
    verify_entities(tmp_path, [row], layout=True)
    with pytest.raises(ValueError):
        verify_entities(tmp_path, [dict(row, align="CENTER")], layout=True)


def test_repeated_read_boundaries():
    pytest.importorskip("cv2")
    pytest.importorskip("ezdxf")
    from cader_mcp.sheet_retry import combine, retry_plan

    source = {"sha256": "sample"}
    label = dict(quad=[[10, 20], [41, 20], [41, 33], [10, 33]], text="KM2", score=0.88)
    plan = retry_plan(source, [label] * 7, [], (100, 80))
    assert plan["windows"] == [[5, 15, 42, 24, 0]]
    assert not retry_plan(source, [label], [[11, 19, 42, 35]], (100, 80))["windows"]
    with pytest.raises(ValueError):
        combine(dict(source=source), dict(source={}), plan)


def test_second_read_rejoins_skewed_quad_at_same_rotation_only():
    pytest.importorskip("cv2")
    from cader_mcp.sheet_native import restore, window_key

    skew = dict(quad=[[10, 21], [40, 20], [41, 32], [11, 33]])
    line = dict(quad=[[10, 20], [41, 20], [41, 33], [10, 33]], text="K1", angle=0)
    assert window_key(skew) == window_key(line)
    assert window_key(skew) != window_key(dict(line, angle=90))
    with pytest.raises(ValueError, match="ambiguous"):
        restore(None, None, [], [], [], second=[line, dict(line, text="K2")])


def test_two_scale_check_veto_and_identifier(monkeypatch):
    pytest.importorskip("cv2")
    np = pytest.importorskip("numpy")
    from cader_mcp import sheet_native as native

    image = np.ones((20, 40), np.uint8)
    box = [0, 0, 40, 20]
    monkeypatch.setattr(
        native,
        "fit",
        lambda im, v: [dict(score=0.98 if v[0] == "N" and im.shape[0] == 60 else 0.56)],
    )
    assert not native.adjudicate(image, 0, "MP", "NP", [], box)
    monkeypatch.setattr(native, "fit", lambda im, v: [dict(score=0.98 if v[0] == "N" else 0.56)])
    assert native.adjudicate(image, 0, "MP", "NP", [], box)
    assert not native.adjudicate(image, 0, "M2", "N2", [], box)
    votes = [dict(text="N2", score=0.96, quad=[[0, 0], [39, 0], [39, 19], [0, 19]])]
    assert native.adjudicate(image, 0, "M2", "N2", votes, box)
    assert not native.adjudicate(image, 90, "M2", "N2", votes, box)
    assert not native.adjudicate(image, 0, "M2", "N2", votes, [0, 0, 80, 40])
    assert not native.adjudicate(image, 0, "MP", "N%", [], box)


def test_follow_same_references_even_if_gross_counts_match():
    pytest.importorskip("cv2")
    pytest.importorskip("ezdxf")
    from cader_mcp.sheet_transitions import transition

    a = {0: ("strict", 0), 1: ("same_text_shifted", 1)}
    b = {1: ("strict", 0), 0: ("unpaired_without_ocr_box", None)}
    counts = transition(a, b)
    assert counts["strict"]["unpaired_without_ocr_box"] == 1
    assert counts["same_text_shifted"]["strict"] == 1
    with pytest.raises(ValueError):
        transition(a, {})


def test_trials_distinguish_correct_reading_from_emission(monkeypatch):
    pytest.importorskip("cv2")
    np = pytest.importorskip("numpy")
    pytest.importorskip("ezdxf")
    from cader_mcp import sheet_fonts
    from cader_mcp.sheet_transitions import review_windows

    ink = np.zeros((60, 100), np.uint8)
    ink[20:40, 42:45] = ink[20:40, 55:58] = 1
    line = dict(quad=[[41, 19], [58, 19], [58, 40], [41, 40]], angle=0, text="K2")
    ocr = dict(second=[line], local=[], labels=[dict(line, text="K1")])
    ref = dict(transform=[1, 0, 0], labels=[dict(value="K2", anchor=[42, -38], rotation=0)])
    monkeypatch.setattr(sheet_fonts, "fit", lambda im, s: [dict(score=0.98 if s == "K2" else 0.5)])
    counts, events = review_windows(ink, ref, ocr, {0: ("different_text_close", 0)})
    assert counts["second_only"] == counts["second_only_both_improved"] == 1
    assert not counts["second_only_strict"] and len(events) == 1
    ref["labels"] *= 2
    counts, events = review_windows(ink, ref, ocr, {})
    assert not counts["unique"] and not events
