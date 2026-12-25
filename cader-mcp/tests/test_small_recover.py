"""Source-only synthetic text support, independent of print scores and answer files."""

import importlib
from copy import deepcopy
from types import SimpleNamespace

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
pytest.importorskip("ezdxf")
core = importlib.import_module("cader_mcp.small_recover")
audit = importlib.import_module("cader_mcp.small_recover_eval")


def sample(angle=0):
    ink = np.zeros((128, 195), dtype=np.uint8)
    mark = np.zeros((10, 14), dtype=np.uint8)
    mark[:, 2] = mark[:, 10] = 1
    mark[0:2, :6] = mark[0:2, 8:] = 1
    mark[-2:, :6] = mark[-2:, 8:] = 1
    mark = np.rot90(mark, angle // 90)
    rows = []
    for x in [35, 121]:
        y = 65
        h, w = mark.shape
        ink[y : y + h, x : x + w] = mark
        rows.append(
            dict(
                binary=["11", 0.99],
                grayscale=["11", 0.998],
                rotation=angle,
                box=[x, y, x + w, y + h],
                detector=0.9,
                ambiguity=False,
            )
        )
    return ink, dict(label_targets=[]), [], None, rows, ["fit", "protected"], []


@pytest.fixture
def blank_models(monkeypatch):
    def classify(parts):
        return [None] * len(parts)

    model = SimpleNamespace(classify=classify, accepts=lambda _: False)
    monkeypatch.setattr(core, "load_model", lambda *_: model)
    for source in (core.cad_ocr, core.cad_print, core.cad_sequence):
        monkeypatch.setattr(source, "current", lambda: model)
        monkeypatch.setattr(source, "accepted", lambda _: False)
    monkeypatch.setattr(core.cad_ocr, "classify", classify)
    for source in (core.cad_print, core.cad_sequence):
        monkeypatch.setattr(source, "read_line", lambda _: None)
    monkeypatch.setattr(
        core,
        "fit",
        lambda *_: [dict(style="CADER", factor=0.96, score=0.76, height=10, ink_ratio=0.9)],
    )
    monkeypatch.setattr(core, "glyph_support", lambda *_: False)
    return model


@pytest.mark.parametrize("turn", [0, 90, 270])
def test_repeated_multichar_requires_disjoint_peers(blank_models, turn):
    args = sample(turn)
    untouched = deepcopy(args[4:])
    chosen = core.propose(*args)
    assert len(chosen) == 1
    proposal = chosen[0]
    assert proposal["witness"] == "repeat_isolated"
    assert proposal["recover"] == "fit" and proposal["label"]["value"] == "11"
    assert proposal["window"] == 0 and proposal["label"].get("rotation", 0) == turn
    assert args[4:] == untouched
    args[4][1]["box"] = args[4][0]["box"]
    assert not core.propose(*args)


@pytest.mark.parametrize(
    "reason",
    [
        "used",
        "lead",
        "sibling",
        "same_box",
        "placeholder",
        "fragment",
        "line",
        "weak",
        "different",
        "ambiguity",
        "prior",
        "cut",
        "direction",
    ],
)
def test_never_claim_protected_or_ambiguous_ink(blank_models, reason):
    ink, data, records, risk, rows, states, guesses = sample()
    row = rows[0]
    box = row["box"]
    if reason == "used":
        data["label_targets"].append(box)
    elif reason == "lead":
        records.append(dict(ports=[dict(start=[36, 64], end=[36, 76])]))
    elif reason == "sibling":
        guesses.append(dict(window=0, box=box))
    elif reason == "same_box":
        guesses.append(dict(window=1, box=box))
    elif reason == "placeholder":
        risk = dict(warnings=["possible_placeholder_runs"], runs=[dict(box=box)])
    elif reason == "fragment":
        ink[65:75, 63:67] = 1
    elif reason == "line":
        ink[70, :] = 1
    elif reason == "weak":
        row["binary"][1] = 0.86
    elif reason == "different":
        row["binary"][0] = "71"
    elif reason == "ambiguity":
        row["ambiguity"] = True
    elif reason == "prior":
        states[0] = "fragment"
    elif reason == "cut":
        row["box"][0] = -4
    elif reason == "direction":
        row["rotation"] = 180
    assert not core.propose(ink, data, records, risk, rows, states, guesses)


def test_content_contradiction_overrides_a_repeated_shape(blank_models, monkeypatch):
    monkeypatch.setattr(
        core.cad_print, "read_line", lambda _: dict(text="17", angle=0, score=1, margin=0.9)
    )
    monkeypatch.setattr(core.cad_print, "accepted", lambda x: bool(x))
    assert not core.propose(*sample())


def test_missing_sequence_model_abstains(blank_models, monkeypatch):
    monkeypatch.setattr(core.cad_sequence, "current", lambda: None)
    assert not core.propose(*sample())


def test_two_sequence_models_can_support_but_not_correct_a_read(blank_models, monkeypatch):
    args = sample()
    args[4][1]["ambiguity"] = True
    args[4][0]["binary"][1] = 0.91
    args[5][0] = "uncertain"
    good = dict(text="11", angle=0, score=0.97, margin=0.8)
    monkeypatch.setattr(core.cad_sequence, "read_line", lambda _: good)
    assert not core.propose(*args)
    monkeypatch.setattr(core.cad_print, "read_line", lambda _: good)
    assert core.propose(*args)[0]["witness"] == "sequence_vote"
    good["angle"] = 180
    assert not core.propose(*args)


def test_single_requires_votes_and_glyph_evidence(blank_models, monkeypatch):
    args = sample()
    for row in args[4]:
        row["binary"][0] = row["grayscale"][0] = "1"
    monkeypatch.setattr(
        core,
        "fit",
        lambda *_: [dict(style="CADER", factor=0.96, score=0.86, height=10, ink_ratio=0.9)],
    )
    assert not core.propose(*args)

    def reads(parts):
        return [dict(text="1", score=0.96, margin=0.12)]

    blank_models.classify = reads
    monkeypatch.setattr(core.cad_ocr, "classify", reads)
    assert not core.propose(*args)
    monkeypatch.setattr(core, "glyph_support", lambda *_: True)
    assert core.propose(*args)[0]["witness"] == "single_vote"


def test_stage_count_and_prior_trial_exclusions(blank_models, monkeypatch):
    args = sample()
    args[5].pop()
    with pytest.raises(ValueError, match="count"):
        core.propose(*args)
    monkeypatch.setattr(audit, "exact", lambda *_: {4: 0, 7: 1, 11: 2})
    assert audit.withheld(
        {}, [{}, {}, {}], {}, ["trial", "fit", "uncertain"], ["shared", "trial", "uncertain"]
    ) == {2: 11}
    with pytest.raises(ValueError, match="count"):
        audit.withheld({}, [{}], {}, [], [])


def test_weak_dual_read_requires_stronger_fit_even_when_repeated(blank_models, monkeypatch):
    args = sample()
    args[4][0]["binary"][1] = 0.92
    args[5][0] = "uncertain"
    assert not core.propose(*args)
    monkeypatch.setattr(
        core,
        "fit",
        lambda *_: [dict(style="CADER", factor=0.95, score=0.85, height=10, ink_ratio=1)],
    )
    assert core.propose(*args)[0]["recover"] == "uncertain"
    args[4][1]["binary"][1] = 0.93
    assert not core.propose(*args)


def test_a_contaminated_punctuation_fragment_never_receives_sequence_credit(
    blank_models, monkeypatch
):
    args = sample()
    for row in args[4]:
        row["binary"][0] = row["grayscale"][0] = "1.1"
    for model in (core.cad_sequence, core.cad_print):
        monkeypatch.setattr(
            model, "read_line", lambda _: dict(text="1.1", angle=0, score=0.99, margin=0.45)
        )
    assert core.propose(*args)[0]["witness"] == "sequence_vote"
    args[0][65:75, 62:66] = 1
    assert not core.propose(*args)


def test_prototype_disagreement_vetoes_blank_column_vote(blank_models, monkeypatch):
    def reading(parts):
        return [dict(text="7", score=0.99, margin=0.25) for _ in parts]

    blank_models.classify = reading
    blank_models.accepts = lambda _: True
    assert not core.propose(*sample())
