"""Synthetic controls for localizing, never replacing, protected codes."""

from copy import deepcopy

import pytest

from cader_mcp import small_notes_code as code

_WORD = "核对电气设备65Q62及开关55Q12与母线65"
_K = _WORD.index("55Q") + 2
_DIGIT = _WORD.replace("55Q", "556")


def _rows():
    rows = []
    for i, text in enumerate((_WORD, _DIGIT)):
        box = [0, 30 * i, round(code.notes._width(text) * 16), 30 * i + 16]
        rows.append(
            dict(
                kind="paragraph",
                review_only=True,
                interval=box[:],
                box=box,
                frame=[0, 0, 512, 90],
                deskew=1,
                grayscale=[text, 0.95],
                binary=[_DIGIT, 0.90],
            )
        )
    return rows


def _links(k=_K):
    return [dict(index=0, at=k, peer=1), dict(index=1, at=k, peer=0)]


def test_localization_retains_raw_offsets_after_prior_punctuation():
    rows = _rows()
    assert code.candidates(rows, {}) == _links()
    assert code.candidates(rows[::-1], {}) == _links()
    rows[0]["grayscale"][0] = "<" + _WORD
    rows[1]["grayscale"][0] = "<<" + _DIGIT + "："
    offers = {
        0: dict(reason="double_chevron", at=0),
        1: dict(reason="dash_dot", at=len(_DIGIT) + 2),
    }
    before = deepcopy(rows)
    assert code.candidates(rows, offers) == [
        dict(index=0, at=_K + 1, peer=1),
        dict(index=1, at=_K + 2, peer=0),
    ]
    assert rows == before
    assert not code.candidates(rows, {})
    assert not code.candidates(rows * 81, offers)


def test_same_context_elsewhere_in_a_paragraph_or_too_few_repeats_abstains():
    rows = _rows()
    assert code.disputed(rows[0], _K)
    assert not code.disputed(rows[1], _K)
    for row in rows:
        row["grayscale"][0] += "55Q12"
    assert not code.candidates(rows, {})
    rows = _rows()
    for row in rows:
        for method in ("grayscale", "binary"):
            row[method][0] = row[method][0].replace("65Q62", "6Q").replace("线65", "线AB")
    assert not code.candidates(rows, {})


@pytest.mark.parametrize(
    "fault",
    [
        "third",
        "same",
        "labels",
        "no-conflict",
        "digit",
        "letter",
        "context",
        "ambiguous",
        "absent",
        "twice",
        "low",
        "weak",
        "overlap",
        "interval",
        "tall",
        "width",
        "angle",
        "short",
        "kind",
        "numbers",
        "supplementary",
        "alphabet",
        "max",
        "gaps",
    ],
)
def test_reject_unbound_or_ambiguous_rows_before_pixel_work(fault):
    rows = _rows()
    a, b = rows
    if fault == "third":
        rows.append(deepcopy(a))
    if fault == "same":
        a["grayscale"][0] = _DIGIT
    if fault == "labels":
        a["review_only"] = False
    if fault == "no-conflict":
        a["binary"][0] = _WORD
    if fault == "digit":
        a["grayscale"][0] = _WORD.replace("55Q", "555")
    if fault == "letter":
        b["grayscale"][0] = _DIGIT.replace("556", "55R")
    if fault == "context":
        a["binary"][0] = _DIGIT.replace("556", "546")
    if fault == "ambiguous":
        a["binary"][0] += "55Q12"
    if fault == "absent":
        for row in rows:
            row["grayscale"][0] = row["grayscale"][0].replace("65Q", "65M")
    if fault == "twice":
        a["grayscale"][0] = _WORD.replace("母", "总")
    if fault == "low":
        a["grayscale"][1] = 0.89
    if fault == "weak":
        a["binary"][1] = 0.79
    if fault == "overlap":
        a["box"] = b["box"]
    if fault == "interval":
        a["interval"] = b["interval"]
    if fault == "tall":
        a["interval"][3] = 21
    if fault == "width":
        a["interval"][2] -= 60
    if fault == "angle":
        a["deskew"] = 4
    if fault == "short":
        a["interval"][3] = 10
    if fault == "kind":
        a["kind"] = "callout"
    if fault == "numbers":
        a["binary"][0] = _DIGIT.replace("556", "553")
    if fault in ("supplementary", "alphabet", "max", "gaps"):
        for row in rows:
            prefix = {"supplementary": "𠀁", "alphabet": "α", "max": "核" * 50, "gaps": "A" * 30}[
                fault
            ]
            row["grayscale"][0] = prefix + row["grayscale"][0]
    assert not code.candidates(rows, {})
    assert not code.compare(rows, [], {})


def _patch(letter):
    np = pytest.importorskip("numpy")
    pytest.importorskip("cv2")
    text = _WORD if letter else _DIGIT
    image = np.zeros((26, 10 + round(16 * code.notes._width(text))), np.uint8)
    x = 5
    for c in text:
        w = round(16 * code.notes._width(c))
        glyph = np.random.default_rng(ord(c)).integers(0, 2, (14, w - 2), dtype=np.uint8) * 245
        image[6:20, x + 1 : x + w - 1] = glyph
        x += w
    return image


@pytest.mark.parametrize(
    ("first", "second"), [(True, True), (False, False), (True, False), (False, True)]
)
def test_same_or_distinct_device_marks_get_no_decision_and_different_ink_abstains(first, second):
    rows = _rows()
    before = deepcopy(rows)
    patches = [_patch(first), _patch(second)]
    save = [im.copy() for im in patches]
    assert code.compare(rows, patches, {}) == (_links() if first == second else [])
    assert rows == before
    assert all((p == q).all() for p, q in zip(patches, save, strict=True))


def test_broken_shapes_blank_cells_and_absent_support():
    image = _patch(True)
    with pytest.raises(ValueError, match="unbound code crop"):
        code.compare(_rows(), [image, image[:, :-1]], {})
    assert not code._measure(image[5:-5, 5:-5], _WORD, _K, ("Q", "Z"), False)
    image.fill(0)
    assert not code.compare(_rows(), [image, _patch(True)], {})
    assert not code._measure(image[5:-5, 5:-5], _WORD, _K, ("Q", "6"), True)


@pytest.mark.parametrize(
    ("votes", "expected"),
    [
        ([1] * 16, True),
        ([-1] * 16, True),
        ([1] * 12 + [0] * 4, True),
        ([1] * 10 + [0] * 6, False),
        ([1, 0] + [1] * 14, False),
        ([1] * 15 + [-1], False),
        ([1, -1] * 8, False),
    ],
)
def test_both_originals_and_six_consistent_paired_views(monkeypatch, votes, expected):
    patches = [_patch(True), _patch(False)]
    sequence = iter(votes)
    monkeypatch.setattr(code, "_measure", lambda *_: next(sequence))
    monkeypatch.setattr(code, "_vote", lambda v: v)
    assert bool(code.compare(_rows(), patches, {})) == expected
