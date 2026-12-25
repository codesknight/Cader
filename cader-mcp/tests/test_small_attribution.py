"""Frozen replay attribution without a reference in the drawing path."""

import importlib
from collections import Counter, defaultdict

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
pytest.importorskip("ezdxf")
trace = importlib.import_module("cader_mcp.small_attribution")


def proposal(**kwargs):
    return dict(
        dict(
            binary=["7", 0.99],
            grayscale=["7", 0.99],
            box=[8, 8, 18, 18],
            rotation=0,
            ambiguity=False,
            detector=0.9,
        ),
        **kwargs,
    )


def test_cohort_selected_after_consuming_existing_pairs():
    label = dict(anchor=[12, 8], height=12, rotation=0, value="7")
    ref = dict(transform=[1, 0, 20], labels=[label, dict(label)])
    rows = [proposal(), proposal(binary=["2", 0.99], grayscale=["9", 0.99])]
    assert trace.exact(ref, rows, {0: ("strict", 0)}) == {}
    assert trace.exact(ref, rows[::-1], {0: ("strict", 0)}) == {1: 1}
    assert trace.exact(ref, [proposal(binary=["A", 0.99])], {}) == {0: 0}
    with pytest.raises(ValueError, match="duplicated"):
        trace.exact(ref, [rows[0], rows[0]], {})


@pytest.mark.parametrize(
    ("row", "gate"),
    [
        (proposal(grayscale=["B", 0.91], ambiguity=True), "disagree"),
        (proposal(ambiguity=True), "ambiguity"),
        (proposal(binary=["7", 0.98]), "confidence"),
        (proposal(detector=0.2), "detector"),
        (proposal(binary=["%", 0.99], grayscale=["%", 0.99]), "character_set"),
        (proposal(rotation=180), "direction"),
    ],
)
def test_uncertainty_has_a_single_reason(row, gate):
    assert trace.record(1, 0, row, {}, {}, {}, ["uncertain"])["gate"] == gate


def mask():
    ink = np.zeros((30, 30), np.uint8)
    ink[8:18:2, 8:18] = 1
    return ink


def test_rotated_ring_and_old_unconfirmed_are_distinct(monkeypatch):
    ink = mask()
    monkeypatch.setattr(trace.cad_ocr, "read_line", lambda *_: None)
    monkeypatch.setattr(trace, "fit", lambda *_: [dict(score=0.9, ink_ratio=1, factor=1)])
    assert trace.cohort(ink, mask, proposal()) == ("single_rejected",)
    ink[6, 8] = 1
    assert not trace.cohort(ink, mask, proposal())
    assert trace.cohort(ink, mask, proposal(rotation=90)) == ["rotated_ring", "rotated_fit"]
    assert trace.cohort(ink, lambda: ink, proposal(rotation=270)) == ["rotated_ring"]


def test_receipt_must_bind_actual_label_and_window():
    row = proposal()
    existing = dict(type="TEXT", value="A")
    base = dict(label_targets=[[0, 0, 6, 6]], entities=[existing])
    entry = dict(box=row["box"], index=1, window=0)
    final = dict(
        label_targets=base["label_targets"] + [row["box"]],
        entities=[existing, dict(type="TEXT", value="7")],
    )
    args = ([row], ["trial"], [entry], base, final)
    assert trace.verify_entries(*args) == {0: 1}
    with pytest.raises(ValueError, match="count"):
        trace.verify_entries([row], ["fit"], *args[2:])
    with pytest.raises(ValueError, match="existing"):
        trace.verify_entries(*args[:-1], dict(final, label_targets=[[8, 8, 1, 1], row["box"]]))
    final["entities"][1]["value"] = "X"
    with pytest.raises(ValueError, match="misbound"):
        trace.verify_entries(*args)


def test_associated_candidate_does_not_take_credit_for_another_strict_entity():
    groups = defaultdict(Counter)
    first = trace.record(9, 0, proposal(), {}, {9: ("strict", 5)}, {0: 4}, ["trial"])
    second = trace.record(2, 1, proposal(), {2: ("strict", 1)}, {}, {}, ["trial", "fit"])
    for row in (first, second):
        trace.count(groups, "correct", row)
    totals = groups["correct"]
    assert totals["count"] == 2 and totals["gate_trial"] == 1
    assert totals["gained"] == 1 and totals["lost"] == 1
    assert totals["final_strict"] == 1 and totals["strict_from_same_window"] == 0


@pytest.mark.parametrize(("turn", "anchor"), [(90, [17, 3]), (270, [8, 12])])
def test_left_baseline_is_a_counterfactual_only(turn, anchor):
    ref = dict(transform=[1, 0, 20], labels=[dict(anchor=anchor, alignment="LEFT")])
    entity = dict(at=[12.5, -12.5], align="MIDDLE_CENTER")
    result = trace.rotated_anchor(ref, 0, proposal(rotation=turn), entity)
    assert result["left_distance"] == 0 and result["observed_distance"] > 5
    assert entity["at"] == [12.5, -12.5]
