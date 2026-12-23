import sys

import pytest

pytest.importorskip("cv2")
np = pytest.importorskip("numpy")


def _label(value, score=0.99):
    return dict(text=value, score=score, quad=[[10, 10], [27, 10], [27, 21], [10, 21]])


def test_replay_tracks_filter_pass_emission_and_restores_trace(monkeypatch):
    from cader_mcp import sheet_attrition as a

    class Stub:
        def getbbox(self, value):
            return 0, 0, len(value) * 9, 12

    monkeypatch.setattr(a.sheet_text, "face", Stub)
    ink = np.zeros((50, 50), np.uint8)
    ink[10:22, 10:13] = ink[10:22, 25:28] = 1
    props = dict(labels=[_label("AB"), _label("1"), _label("CD", 0.84)])
    before = sys.gettrace()
    rows, targets, trace, emitted = a.replay(ink, [], props)
    assert sys.gettrace() is before
    assert len(rows) == 1 and targets == [[10, 10, 28, 22]]
    assert emitted == {0: 0}
    assert trace[0] == dict(
        select_text="emitted", recover_labels="occupied", compact_labels="occupied"
    )
    assert trace[1]["compact_labels"] == "single_ascii"
    assert set(trace[2].values()) == {"score"}
    with pytest.raises(KeyError):
        a.replay(ink, [], dict(labels=[{}]))
    assert sys.gettrace() is before


def test_repeated_ocr_does_not_double_count_a_reference():
    from cader_mcp.sheet_attrition import EXACT, classify

    props = dict(labels=[_label("AB"), _label("AB", 0.98)])
    ref = dict(transform=[1, 0, 0], labels=[dict(value="AB", anchor=[11, -12])])
    trace = [dict(compact_labels="support"), dict(select_text="emitted")]
    assignment = {0: (EXACT, None)}
    (event,) = classify(ref, assignment, props, trace, {1: 7})
    assert event["reason"] == "anchor_outside" and event["alternatives"] == 2
    assignment[1] = ("strict", 7)
    (event,) = classify(ref, assignment, props, trace, {1: 7})
    assert event["reason"] == "claimed_elsewhere"
    trace[1] = dict(select_text="components.few_isolated")
    (event,) = classify(ref, assignment, props, trace, {})
    assert event["reason"] == "support"


@pytest.mark.parametrize(
    ("w", "h", "area", "expected"),
    [
        (11, 15, 0, "width_coverage"),
        (20, 7, 0, "height_coverage"),
        (20, 12, 6, "faint"),
        (20, 12, 230, "heavy"),
    ],
)
def test_split_coverage_gate(w, h, area, expected):
    from cader_mcp.sheet_attrition import _why

    scope = dict(w=20, h=20, d=w, e=h, mask=np.ones(area, np.uint8))
    assert _why("density", scope, "recover_labels") == "density." + expected
