"""Unprompted whole-word and boundary checks with synthetic observations."""

import importlib
from copy import deepcopy
from types import SimpleNamespace

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
pytest.importorskip("ezdxf")
review = importlib.import_module("cader_mcp.text_reinstate")


def trial(angle=0, value="12"):
    ink = np.zeros((132, 155), np.uint8)
    mark = np.zeros((12, 20), np.uint8)
    mark[:, 2] = mark[:, 10] = 1
    mark[0, :] = mark[-1, :] = 1
    mark = np.rot90(mark, angle // 90)
    h, w = mark.shape
    ink[50 : 50 + h, 50 : 50 + w] = mark
    box = [50, 50, 50 + w, 50 + h]
    rows = [
        dict(
            binary=[value, 0.99],
            grayscale=[value, 0.99],
            ambiguity=False,
            rotation=angle,
            box=box,
            hits=3,
            detector=0.90,
            characters=[1] * len(value),
            weak_cuts=False,
        )
    ]
    guesses = [dict(label=dict(type="TEXT", rotation=angle, value=value), box=box, window=0)]
    return (
        ink,
        dict(entities=[], label_targets=[]),
        [],
        None,
        rows,
        guesses,
        [],
        ["content_uncertain"],
    )


@pytest.fixture
def stubs(monkeypatch):
    model = SimpleNamespace(classify=lambda parts: [None] * len(parts), accepts=lambda _: False)
    monkeypatch.setattr(review, "load_model", lambda *_: model)
    for source in (review.cad_sequence, review.cad_print):
        monkeypatch.setattr(source, "current", lambda: model)
        monkeypatch.setattr(source, "read_line", lambda _: None)
        monkeypatch.setattr(source, "accepted", lambda _: False)
    monkeypatch.setattr(review, "batched", lambda views: [("12", 0.99)] * len(views))
    return model


@pytest.mark.parametrize("angle", [0, 90, 270])
def test_reinstate_preserves_original_candidate(stubs, angle):
    args = trial(angle)
    before = deepcopy(args[1:])
    restored, states = review.reinstate(*args)
    assert args[1:] == before
    assert restored == [dict(args[5][0], content="whole_views")]
    assert states == ["trial"]
    a, b = review.reinstate(*args[:6], restored, states)
    assert a == restored and b == states


@pytest.mark.parametrize("angle", [0, 90, 270])
def test_contiguous_cell_wall_required_when_wider_crop_reads_a_neighbor(stubs, angle, monkeypatch):
    args = trial(angle)
    ink, plan = args[:2]
    plan.update(label_targets=[[5, 5, 15, 15]], entities=[dict(value="12")])
    monkeypatch.setattr(review, "batched", lambda _: [("12", 0.995)] * 3 + [("1234", 0.997)])
    if angle:
        ink[81:90, 52:61] = 1
    else:
        ink[52:61, 81:90] = 1
    assert not review.reinstate(*args)[0]
    if angle:
        ink[76, :] = 1
    else:
        ink[:, 76] = 1
    assert review.reinstate(*args)[0][0]["content"] == "whole_cell"
    args[-1][0] = "content_fragment"
    assert not review.reinstate(*args)[0]
    args[-1][0] = "content_uncertain"
    monkeypatch.setattr(review, "batched", lambda _: [("12", 0.995)] * 3 + [("1734", 0.997)])
    assert not review.reinstate(*args)[0]


@pytest.mark.parametrize(
    "condition",
    [
        "ink",
        "ocr",
        "conflict",
        "ambiguity",
        "stale",
        "short",
        "inactive",
        "model",
        "lead",
        "partial",
        "out",
        "orientation",
        "guess",
    ],
)
def test_abstain_on_unbound_and_incomplete_evidence(stubs, condition, monkeypatch):
    args = trial()
    ink, _, records, _, rows, guesses, _, states = args
    if condition == "ink":
        ink[57, :] = 1
    if condition == "ocr":
        monkeypatch.setattr(review, "batched", lambda _: [("12", 0.99)] * 2 + [("123", 0.999)] * 2)
    if condition == "conflict":
        states[0] = "content_conflict"
    if condition == "ambiguity":
        rows[0]["ambiguity"] = True
    if condition == "stale":
        guesses[0]["box"] = [52, 52, 70, 65]
    if condition == "short":
        monkeypatch.setattr(review, "batched", lambda _: [("12", 0.99)] * 3)
    if condition == "inactive":
        rows[0]["hits"] = 1
    if condition == "model":
        monkeypatch.setattr(review.cad_print, "current", lambda: None)
    if condition == "lead":
        records.append(dict(ports=[dict(start=[48, 53], end=[60, 53])]))
    if condition == "partial":
        states[0] = "content_fragment"
        monkeypatch.setattr(review, "batched", lambda _: [("12", 0.95)] * 4)
    if condition == "out":
        rows[0]["box"][0] = -1
    if condition == "orientation":
        guesses[0]["label"]["rotation"] = 180
    if condition == "guess":
        guesses[0]["label"]["value"] = "21"
    assert review.reinstate(*args) == ([], states)


def test_fragment_requires_all_four_views(stubs):
    args = trial()
    args[-1][0] = "content_fragment"
    assert review.reinstate(*args)[0][0]["content"] == "whole_fragment"


@pytest.mark.parametrize("wide", [("", 0), ("17", 0.99), ("1234", 0.99)])
def test_known_word_never_licenses_failed_or_contradictory_outer_read_without_wall(
    stubs, monkeypatch, wide
):
    args = trial()
    args[1].update(label_targets=[[5, 5, 15, 15]], entities=[dict(value="12")])
    monkeypatch.setattr(review, "batched", lambda _: [("12", 0.99)] * 3 + [wide])
    assert not review.reinstate(*args)[0]


def test_long_digits_require_independent_sequence_votes(stubs, monkeypatch):
    args = trial(value="129")
    monkeypatch.setattr(review, "batched", lambda _: [("129", 0.99)] * 4)
    assert not review.reinstate(*args)[0]
    for source in (review.cad_sequence, review.cad_print):
        monkeypatch.setattr(source, "read_line", lambda _: dict(text="129", angle=0))
    assert review.reinstate(*args)[0]
    monkeypatch.setattr(review.cad_print, "read_line", lambda _: dict(text="B29", angle=0))
    assert not review.reinstate(*args)[0]


def test_stronger_alternate_vetoes_whole_word(monkeypatch):
    line = np.ones((7, 7), np.uint8)
    monkeypatch.setattr(review, "shape", lambda *_: True)
    monkeypatch.setattr(
        review, "raster", lambda style, value, w, h: line if value == "OQ" else 1 - line
    )
    assert not review._beats_alternatives(line, "0Q", "CADER", True)


def test_duplicate_window_is_an_error(stubs):
    args = trial()
    args[5].append(args[5][0])
    with pytest.raises(ValueError, match="repeated"):
        review.reinstate(*args)
