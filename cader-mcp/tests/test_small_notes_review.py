"""Cached observation fixtures only. No OCR model, CAD or native reference required."""

from copy import deepcopy

import pytest

from cader_mcp import small_notes_review as notes


def sample(word="1.说明文字" + "例" * 18, *, support=3):
    packet = dict(
        source_sha256="1" * 64,
        pixels_sha256="2" * 64,
        size=[500, 500],
        review_only=True,
        oblique_rows=[],
    )
    evidence = []
    for i in range(support + 1):
        gray = [word, 0.86] if i == 0 else ["测" * 24, 0.98]
        row = dict(
            review_only=True,
            frame=[0, 0, 400, 400],
            interval=[0, i * 25, 288, i * 25 + 16],
            kind="paragraph",
            grayscale=gray,
            binary=gray.copy(),
            rotation=357,
            deskew=3,
        )
        packet["oblique_rows"].append(row)
        evidence.append(
            dict(
                window=notes.window_key(packet, row),
                profile=dict(height=16, width=288, onset=2, spans=[[3, 8], [50, 61], [63, 74]]),
                views={k: gray.copy() for k in notes.VIEWS},
            )
        )
    return packet, evidence


def test_metered_gap_uses_only_page_pitch_and_one_line():
    packet, evidence = sample()
    before = deepcopy((packet, evidence))
    q = notes.review(packet, evidence)
    assert (packet, evidence) == before
    assert q["calibration_lines"] == 3 and q["pitch"] == 12
    assert q["review_only"] and not q["delivery"] and q["attempts"] == 0
    line = q["suggestions"][0]
    assert line["proposal"] == "1.      " + line["original"][2:]
    assert line["changed"] and line["review_only"] and "测" not in line["proposal"]
    assert "rows" not in q


def test_no_inferred_spaces_without_enough_calibration_or_visible_gap():
    packet, evidence = sample(support=2)
    assert notes.review(packet, evidence)["pitch"] is None
    assert not notes.review(packet, evidence)["suggestions"][0]["changed"]
    packet, evidence = sample()
    evidence[0]["profile"]["onset"] = None
    assert not notes.review(packet, evidence)["suggestions"][0]["changed"]


def test_remove_spurious_space_only_for_immediate_body():
    packet, evidence = sample("3. " + "测" * 18)
    evidence[0]["profile"]["spans"] = [[3, 8], [14, 24], [26, 37]]
    assert notes.review(packet, evidence)["suggestions"][0]["proposal"] == "3." + "测" * 18


def test_numbered_note_layout_cannot_split_a_decimal_measurement():
    packet, evidence = sample("1.25" + "测" * 18)
    line = notes.review(packet, evidence)["suggestions"][0]
    assert line["proposal"] == line["original"] and line["blocked_identifier"]


def test_empty_packet_does_not_invent_observations():
    packet, _ = sample()
    packet["oblique_rows"] = []
    result = notes.review(packet, [])
    assert result["attempts"] == 0 and result["suggestions"] == []


def test_pair_repair_needs_an_actual_alternate_reading():
    packet, evidence = sample("参见<说明>>", support=0)
    assert not notes.review(packet, evidence)["suggestions"][0]["changed"]
    evidence[0]["views"]["thin"] = ["参见<<说明>>", 0.94]
    assert notes.review(packet, evidence)["suggestions"][0]["proposal"] == "参见<<说明>>"


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("端口A1", "端口A2"),
        ("说明B", "说明"),
        ("额定1.5", "额定15"),
        ("容量<10", "容量10"),
        ("计量−4", "计量4"),
        ("Δ2", "D2"),
    ],
)
def test_even_unanimous_alternatives_do_not_override_an_identifier(before, after):
    packet, evidence = sample(before, support=0)
    for key in notes.VIEWS[1:]:
        evidence[0]["views"][key] = [after, 1.0]
    line = notes.review(packet, evidence)["suggestions"][0]
    assert line["proposal"] == before and line["blocked_identifier"]


def test_strong_han_disagreement_is_separate_from_layout():
    packet, evidence = sample("原说明", support=0)
    evidence[0]["views"]["wide"] = ["新说明", 0.99]
    line = notes.review(packet, evidence)["suggestions"][0]
    assert line["content_disagreement"] and line["proposal"] == "原说明"
    evidence[0]["views"]["wide"] = ["原说明。", 0.99]
    assert notes.review(packet, evidence)["suggestions"][0]["proposal"] == "原说明。"


@pytest.mark.parametrize(
    "fault", ["source", "window", "base", "missing", "score", "geometry", "extra", "spans"]
)
def test_reject_mixed_or_incomplete_observation_groups(fault):
    packet, evidence = sample()
    if fault == "source":
        packet["pixels_sha256"] = "f" * 64
    if fault == "window":
        evidence.reverse()
    if fault == "base":
        evidence[0]["views"]["gray"] = ["不同", 1]
    if fault == "missing":
        del evidence[0]["views"]["margin"]
    if fault == "score":
        evidence[0]["views"]["gamma"][1] = float("nan")
    if fault == "geometry":
        evidence[0]["profile"]["height"] = 0
    if fault == "extra":
        evidence.append(evidence[0])
    if fault == "spans":
        evidence[0]["profile"]["spans"] = [[4, 9], [7, 15]]
    with pytest.raises(ValueError):
        notes.review(packet, evidence)


def test_ink_profile_records_column_spans_only():
    np = pytest.importorskip("numpy")
    tile = np.zeros((16, 50), np.uint8)
    tile[:10, 2:12] = 200
    tile[:12, 24:34] = 150
    assert notes.ink_profile(tile) == dict(height=16, width=50, onset=2, spans=[[2, 12], [24, 34]])
