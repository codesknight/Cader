"""Synthetic segmentation, wire protection, and independent recognition vetoes."""

from collections import Counter
from types import SimpleNamespace

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")


def pair():
    ink = np.zeros((60, 116), np.uint8)
    for x in (35, 50):
        ink[21:39, x : x + 2] = ink[21:39, x + 9 : x + 11] = 1
        ink[28:30, x : x + 11] = 1
    return ink


def test_extract_only_character_ink_and_flag_crossing():
    from cader_mcp.sheet_instances import extract

    plain = pair()
    ink = plain.copy()
    ink[:, 19] = 1
    ink[10] = 1
    before = ink.copy()
    word = extract(ink)
    assert word.separated and not word.crossed and word.box == [35, 21, 61, 39]
    assert np.array_equal(word.glyph, plain[21:39, 35:61])
    assert np.array_equal(before, ink)
    ink[24] = 1
    word = extract(ink, [33, 19, 63, 41])
    assert word.crossed and word.separated
    assert not word.glyph[24 - word.box[1]].any()
    assert ink[24].all()


def test_character_boxes_merge_radicals_but_keep_large_gutter():
    from cader_mcp.sheet_instances import split

    ink = pair()
    ink[21:39, 32:34] = 1
    assert split(ink) == [[32, 21, 46, 39], [50, 21, 61, 39]]
    assert not split(np.zeros((20, 30), np.uint8))
    assert not split(np.zeros((1001, 1000), np.uint8))


def test_neck_cut_requires_two_tall_sides():
    from cader_mcp.sheet_instances import split

    ink = pair()
    ink[28, 46:50] = 1
    ink[21:39, 61:63] = 1
    assert split(ink) == [[35, 21, 48, 39], [48, 21, 63, 39]]
    ink[25:33, 46:50] = 1
    assert split(ink) == [[35, 21, 63, 39]]


@pytest.mark.parametrize("turn", [0, 90, 270])
def test_cell_walls_prevent_singleton_rejection(turn):
    from cader_mcp.cad_ocr_annotations import rotate_box
    from cader_mcp.sheet_instances import adjacent

    ink = pair()
    box = rotate_box([35, 21, 46, 39], ink.shape, turn // 90)
    assert adjacent(np.rot90(ink, turn // 90), box, turn)
    ink[:, 48] = 1
    assert not adjacent(np.rot90(ink, turn // 90), box, turn, wide=True)
    assert not adjacent(np.zeros((20, 20), np.uint8), [0, 0, 18, 18], turn, wide=True)


def primary(text):
    right = 46 if len(text) == 1 else 61
    return dict(text=text, score=0.99, angle=0, quad=[[34, 20], [right, 20], [right, 39], [34, 39]])


def run(monkeypatch, ink, text, proposal=None):
    from cader_mcp import sheet_specialty as s

    def classify(parts):
        assert len(parts) == len(text)
        return [dict(text=c, score=0.99, margin=0.2) for c in text]

    def review(line):
        assert line.ndim == 2 and line.dtype == np.uint8 and line.flags.c_contiguous
        return proposal

    model = SimpleNamespace(classify=classify, accepts=lambda result: True)
    monkeypatch.setattr(s.cad_ocr, "current", lambda: model)
    monkeypatch.setattr(
        s, "fitted", lambda *args: dict(height=18, factor=1, style="CADER", score=0.9, ink_ratio=1)
    )
    audit = Counter()
    used = np.zeros_like(ink)
    targets = []
    result = s.supplement(
        ink, used, [], [primary(text)], targets, [], audit, sequence_reader=review
    )
    assert len(result) == len(targets) == audit["cad_recovered"]
    return used, audit


def test_distinct_letter_not_accepted_as_fragment(monkeypatch):
    ink = pair()
    used, audit = run(monkeypatch, ink, "H")
    assert not used.any() and audit["instance_truncated"] == 1
    ink[:, 48] = 1
    used, audit = run(monkeypatch, ink, "H")
    assert audit["cad_recovered"] == 1
    assert not used[:, 48:].any()


@pytest.mark.parametrize(
    "proposal,write",
    [
        (None, True),
        (dict(accepted=False, text="JH"), True),
        (dict(accepted=True, text="JH"), False),
        (dict(accepted=True, text="HH", angle=90), False),
        (dict(accepted=True, text="HH"), True),
    ],
)
def test_second_reader_only_vetoes_mature_conflicts(monkeypatch, proposal, write):
    ink = pair()
    used, audit = run(monkeypatch, ink, "HH", proposal)
    assert audit["instance_sequence_checked"] == 1
    assert bool(used.any()) == write
    assert audit["instance_sequence_disputed"] == int(not write)
    if write:
        assert np.array_equal(used, ink)
