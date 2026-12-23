"""Local OCR recovery on synthetic strokes, with no font or recognition service."""

from collections import Counter
from importlib import import_module

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
pytest.importorskip("ezdxf")

recovery = import_module("cader_mcp.sheet_recovery")


@pytest.mark.parametrize("vertical", [True, False])
def test_through_line_guard_before_masking(vertical):
    ink = np.zeros((60, 60), np.uint8)
    ink[24, 10:52] = 1
    assert recovery.through_line(ink.T if vertical else ink, (18, 18, 42, 42))
    ink[24, 23] = 0
    assert not recovery.through_line(ink.T if vertical else ink, (18, 18, 42, 42))


def sample():
    mask = np.zeros((64, 145), np.uint8)
    for x in (21, 33, 81, 93):
        mask[19:31, x : x + 2] = mask[19:31, x + 6 : x + 8] = 1
        mask[24:26, x : x + 8] = 1
    return mask


def label(x, score=0.87):
    return dict(
        text="HH",
        score=score,
        angle=0,
        quad=[[x, 19], [x + 19, 19], [x + 19, 30], [x, 30]],
    )


@pytest.mark.parametrize("turn", [False, True])
def test_short_rule_stays_on_source_and_inner_stroke_is_kept(turn):
    ink = sample()
    ink[23, 18:44] = 1
    ink[27, 21:41] = 1
    box = [21, 19, 41, 31]
    if turn:
        ink = ink.T
        box = [19, 21, 31, 41]
    original = ink.copy()
    bounds, glyph, separated = recovery.tight_word(ink, box)
    assert separated and box == bounds
    line = glyph.T if turn else glyph
    assert not line[4].any() and line[8].all()
    assert np.array_equal(original, ink)


@pytest.fixture
def fits(monkeypatch):
    def fake(glyph, text, angle):
        return dict(style="CADER", score=0.75, height=12.0, factor=1.0)

    monkeypatch.setattr(recovery, "fitted", fake)
    return fake


@pytest.mark.parametrize("reason", ["old", "port", "disputed", "single", "invalid"])
def test_no_redispatch_for_blocked_regions(fits, monkeypatch, reason):
    ink = sample()
    targets = [[21, 19, 41, 31]] if reason == "old" else []
    protected = [[30, 0, 31, 60]] if reason == "port" else []
    second = [dict(label(21), text="HX")] if reason == "disputed" else []
    proposal = label(21)
    if reason == "single":
        proposal["text"] = "H"
    if reason == "invalid":
        proposal["text"] = "H\\H"
    monkeypatch.setattr(recovery, "read_images", lambda _: pytest.fail("blocked label reread"))
    used = np.zeros_like(ink)
    assert not recovery.rescue(ink, used, protected, [proposal], targets, second, Counter())
    assert not used.any()


@pytest.mark.parametrize("reads", [[], [("HX", 1)], [("HH", 0.87)], [("HH", float("nan"))]])
def test_low_or_disputed_local_read_never_claims_strokes(fits, monkeypatch, reads):
    monkeypatch.setattr(recovery, "read_images", lambda _: reads)
    ink = sample()
    used = np.zeros_like(ink)
    targets = []
    audit = Counter()
    assert not recovery.rescue(ink, used, [], [label(21)], targets, [], audit)
    assert audit["local_requests"] == 1 and not targets and not used.any()


def test_repeated_text_still_needs_reread_and_never_duplicates_the_same_box(fits, monkeypatch):
    ink = sample()
    used = np.zeros_like(ink)
    targets = []
    audit = Counter()
    labels = [label(21, 0.99), label(21), label(81)]

    def check(images):
        assert len(images) == 2 and all(im.shape[2] == 3 for im in images)
        return [("HH", 0.98)] * 2

    monkeypatch.setattr(recovery, "read_images", check)
    rows = recovery.rescue(ink, used, [], labels, targets, [], audit)
    assert len(rows) == audit["local_recovered"] == 2 and audit["local_repeated"] == 1
    assert sorted(targets) == [[21, 19, 41, 31], [81, 19, 101, 31]]
    assert sorted(r["at"] for r in rows) == [[21, -30], [81, -30]]
    assert all(r["value"] == "HH" and r["type"] == "TEXT" for r in rows)
    assert np.array_equal(ink, used)
    assert not recovery.rescue(ink, used, [], labels, targets, [], audit)


def test_native_budget_and_rotation(monkeypatch, fits):
    ink = sample().T
    targets = []
    labels = []
    for x in (21, 81):
        proposal = label(x)
        labels.append(dict(proposal, angle=90, quad=[[b, a] for a, b in proposal["quad"]]))
    monkeypatch.setattr(recovery, "MAX_READS", 1)
    monkeypatch.setattr(recovery, "read_images", lambda images: [("HH", 0.98)] * len(images))
    rows = recovery.rescue(ink, np.zeros_like(ink), [], labels, targets, [], Counter())
    assert len(rows) == 1
    assert rows[0]["rotation"] == 90 and rows[0]["at"] == [30, -40]


def test_engineering_font_competes_by_mask_score_not_name(monkeypatch):
    calls = []

    def variants(line, value, *, styles=None):
        calls.append(styles)
        return [
            dict(style="CADER_SONG", score=0.72, ink_ratio=1.1),
            dict(style="CADER", score=0.82, ink_ratio=4.5),
        ]

    monkeypatch.setattr(recovery, "fit", variants)
    monkeypatch.setattr(
        recovery, "fit_hz", lambda *_: dict(style="CADER_HZ", score=0.8, ink_ratio=0.9)
    )
    assert recovery.fitted(sample(), "线号", 0)["style"] == "CADER_HZ"
    assert calls == [None]
