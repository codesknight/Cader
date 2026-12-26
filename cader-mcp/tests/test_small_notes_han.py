"""Synthetic controls for read-only, paired Han glyph comparisons."""

from copy import deepcopy
from types import SimpleNamespace

import pytest

from cader_mcp import small_notes_han as han

WORD = "请核对设备接线方案与开关说明。"
AT = WORD.index("线")


def _rows():
    result = []
    for i, c in enumerate(("钱", "线")):
        box = [0, i * 30, 13 * len(WORD), i * 30 + 16]
        result.append(
            dict(
                review_only=True,
                kind="paragraph",
                box=box[:],
                interval=box,
                deskew=1.5,
                frame=[0, 0, 320, 96],
                grayscale=[WORD.replace("线", c), 0.92 if i == 0 else 0.97],
                binary=[WORD.replace("线", "浅" if i == 0 else c), 0.85 if i == 0 else 0.95],
            )
        )
    return result


def test_only_mutual_unique_paragraphs_and_observed_alternatives():
    rows = _rows()
    assert han.candidates(rows) == {0: (1, AT)}
    assert han.candidates(rows[::-1]) == {1: (0, AT)}
    assert han._choices(rows, 0, 1, AT) == ["线", "钱", "浅"]
    assert not han.candidates(rows + [deepcopy(rows[1])])
    rows[0]["binary"][0] = WORD
    assert han._choices(rows, 0, 1, AT) == ["线", "钱"]


def test_unlisted_names_never_reach_the_filesystem(monkeypatch):
    monkeypatch.setattr(han, "Path", lambda *_: pytest.fail("unexpected font request"))
    assert han._font_bytes("../untrusted.ttf") is None
    assert han._font_bytes("C:/Windows/Fonts/simhei.ttf") is None


def test_saturated_strokes_are_removed_symmetrically_and_both_sizes_required():
    first = {(0.93, 2): 1, (0.93, 5): 2, (1.05, 2): 3}
    other = {(0.93, 2): 4, (1.05, 2): 5, (1.05, 5): 6}
    pair = {"线": first, "浅": other}
    assert han._comparable(pair) == {"线": [1, 3], "浅": [4, 5]}
    del other[1.05, 2]
    assert not han._comparable(pair)


@pytest.mark.parametrize(
    "bad", ["A", "2", "３", "壹", "两", "零", "㐅", "㒃", "五", "\u4dc0", "𠀁", ">", " ", "\r", "@"]
)
@pytest.mark.parametrize("field", ["binary", "grayscale"])
def test_no_code_mixed_script_or_numeric_source_can_open_font_files(bad, field, monkeypatch):
    rows = _rows()
    rows[0][field][0] = bad + rows[0][field][0][1:]
    monkeypatch.setattr(han, "_templates", lambda *_: pytest.fail("no font request"))
    assert han.compare(rows, []) == {}


@pytest.mark.parametrize(
    "fault",
    [
        "stable",
        "conflict",
        "prior",
        "duplicate",
        "topic",
        "letter",
        "weak",
        "weak_peer",
        "weight",
        "angle",
        "w",
        "height",
        "interval",
        "box",
        "kind",
        "not_review",
        "adjacent",
        "short",
        "overflow",
    ],
)
def test_rejects_bad_geometry_conflicting_sources_and_ambiguous_groups(fault):
    rows = _rows()
    left, right = rows
    if fault == "stable":
        left["binary"][0] = left["grayscale"][0]
    if fault == "conflict":
        right["binary"][0] = left["binary"][0]
    if fault == "prior":
        right["binary"][0] = right["binary"][0].replace("接", "边")
    if fault == "duplicate":
        rows.append(deepcopy(left))
    if fault == "topic":
        left["grayscale"][0] = left["grayscale"][0].replace("方案", "备注")
    if fault == "letter":
        left["grayscale"][0] = WORD
    if fault == "weak":
        left["binary"][1] = 0.81
    if fault == "weak_peer":
        right["grayscale"][1] = 0.941
    if fault == "weight":
        left["binary"][1] = 0.99
    if fault == "angle":
        left["deskew"] += 2.01
    if fault == "w":
        left["interval"][2] += 19
    if fault == "height":
        left["interval"][3] += 3
    if fault == "interval":
        left["interval"] = right["interval"]
    if fault == "box":
        left["box"] = right["box"]
    if fault == "kind":
        right["kind"] = "callout"
    if fault == "not_review":
        left["review_only"] = False
    if fault == "adjacent":
        left["binary"][0] = left["binary"][0].replace("接", "边")
    if fault == "short":
        left["grayscale"][0] = WORD[:7]
    if fault == "overflow":
        groups = []
        for c in "甲乙丙丁戊":
            extra = _rows()
            for item in extra:
                for field in ("grayscale", "binary"):
                    item[field][0] = c * 3 + item[field][0][3:]
            groups.extend(extra)
        assert len(han.candidates(groups[:8])) == 4
        rows = groups
    assert not han.candidates(rows)


@pytest.mark.parametrize("fault", ["absent", "stale", "network", "broken", "empty", "tofu"])
def test_missing_or_untrusted_templates_do_not_break_legacy_review(monkeypatch, fault):
    if fault == "network":
        monkeypatch.setenv("WINDIR", r"\\invalid\Windows")
        assert han._font_bytes("simhei.ttf") is None
    elif fault == "absent":
        monkeypatch.setattr(han, "_font_bytes", lambda *_: None)
    elif fault == "stale":

        def stale(*_):
            raise OSError("missing font")

        monkeypatch.setattr(han, "_font_bytes", stale)
    elif fault == "broken":
        monkeypatch.setattr(han, "_font_bytes", lambda *_: b"invalid face")
    else:
        from PIL import ImageFont

        fake = SimpleNamespace(getmask=lambda *_a, **_kw: b"" if fault == "empty" else b"missing")
        monkeypatch.setattr(han, "_font_bytes", lambda *_: b"fixture")
        monkeypatch.setattr(ImageFont, "truetype", lambda *_a, **_kw: fake)
    assert not han.compare(_rows(), [])


@pytest.mark.parametrize(
    "base,other,expected",
    [
        ([0.82] * 8, [0.6] * 8, 1),
        ([0.69] * 8, [0.56] * 8, 0),
        ([0.8] * 8, [0.75] * 8, 0),
        ([0.8] * 8, [0.65] * 5 + [0.85] * 3, 0),
        ([0.8] * 8, [0.65] * 6 + [0.85] * 2, 1),
        ([0.8] * 8, [0.82] * 8, -1),
    ],
)
def test_strongest_competing_reading_has_a_veto(base, other, expected, monkeypatch):
    bank = {"线": base, "钱": [0.25] * 8, "浅": other}
    monkeypatch.setattr(han, "_fit", lambda _, score: score)

    class Sample:
        def __getitem__(self, key):
            return self

        def std(self):
            return 24

    assert han._vote(Sample(), bank, ["线", "钱", "浅"]) == expected
    assert han._vote(SimpleNamespace(std=lambda: 0), bank, ["线", "钱", "浅"]) == -1


@pytest.mark.parametrize(
    "decisions,ok",
    [
        ([1] * 8, True),
        ([1] * 6 + [0] * 2, True),
        ([1] * 5 + [0] * 3, False),
        ([0] + [1] * 7, False),
        ([1] * 7 + [-1], False),
    ],
)
def test_both_windows_must_support_original_and_perturbed_views(decisions, ok, monkeypatch):
    rows = _rows()
    before = deepcopy(rows)
    monkeypatch.setattr(han, "_templates", lambda chars: chars)
    monkeypatch.setattr(han, "_tiles", lambda row, patch, k: iter(patch))
    monkeypatch.setattr(han, "_vote", lambda v, *_: v)
    for n in (0, 1):
        panels = [[1] * 8, [1] * 8]
        panels[n] = decisions
        assert han.compare(rows, panels) == ({0: (1, AT)} if ok else {})
    assert rows == before


def test_real_pixel_blank_and_unbound_geometry_abstain():
    np = pytest.importorskip("numpy")
    pytest.importorskip("cv2")
    row = _rows()[0]
    blank = np.zeros((26, 13 * len(WORD) + 10), np.uint8)
    assert all(han._vote(tile, {}, []) == -1 for tile in han._tiles(row, blank, AT))
    hollow = np.full((40, 40), 255, np.uint8)
    hollow[8:-8, 10:-10] = 0
    assert han._vote(hollow, {}, []) == -1
    with pytest.raises(ValueError):
        list(han._tiles(row, blank[:-1], AT))
