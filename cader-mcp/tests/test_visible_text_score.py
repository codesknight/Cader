"""Independent oracle tests for partial native text evaluation."""

import importlib
import itertools
import json
import random

import pytest

pytest.importorskip("numpy")
pytest.importorskip("scipy")
scorer = importlib.import_module("cader_mcp.visible_text_score")
SIZE = (200, 60)


def row(i, x=0, w=12, *, turn=0, word="试", height=11, face="unknown"):
    return dict(
        id=i, box=[x, 0, x + w, 10], rotation=turn, value=word, height=height, font_status=face
    )


def prediction(x, w=12, *, turn=0, word="试", gray=None):
    return dict(
        box=[x, 0, x + w, 10],
        rotation=turn,
        binary=[word, 0.89],
        grayscale=[word if gray is None else gray, 0.97],
    )


def test_exact_cutoff_and_pairing_ignores_spelling():
    # Nearest-first would spend the only eligible proposal for B on A.
    refs = [row("A", 4, word="甲"), row("B", 8, word="乙")]
    observations = [prediction(4, word="甲"), prediction(0, word="乙")]
    first = scorer.score(refs, observations, ["乙", "甲"], SIZE)
    assert [r["candidate"] for r in first["rows"]] == [1, 0]
    assert all(r["iou"] == 0.5 for r in first["rows"])
    all_scores = first["groups"]["all"]
    assert all_scores["baseline"] == 0 and all_scores["adaptive"] == all_scores["gained"] == 2
    assert all_scores["multiple_eligible"] == 1
    assert first["changed_candidates"] == 2
    assert "甲" not in json.dumps(first, ensure_ascii=False)


def test_secondary_objective_and_reference_order():
    refs = [row(0, 0), row(1, 2)]
    pred = [prediction(3), prediction(1)]
    assert [q["candidate"] for q in scorer.geometry(refs, pred, SIZE)] == [1, 0]
    assert scorer.geometry(refs, pred, SIZE) == scorer.geometry(refs, pred, SIZE)


def test_unpaired_categories_and_blank_transcript():
    refs = [row(0), row(1, 30), row(2, 60), row(3, 90), row(4, 91)]
    obs = [prediction(31, turn=90), prediction(60, 28), prediction(90, word=""), prediction(160)]
    got = scorer.score(refs, obs, ["", "1", "", "6"], SIZE)
    assert [r["status"] for r in got["rows"]] == [
        "no_overlap",
        "wrong_direction",
        "low_iou",
        "paired",
        "competition",
    ]
    s = got["groups"]["all"]
    assert s["unpaired"] == 4 and s["pairs"] == 1 and s["baseline"] == s["agree"] == 0
    assert s["covered"] == 4 and s["oriented_coverage"] == 3
    assert got["unpaired_candidates"] == 3
    assert got["changed_candidates"] == 3 and s["changed"] == 0


def test_projected_size_cohorts_and_exact_nfc_only():
    refs = [
        row("i", word=" é ", height=9.999),
        row("j", 30, word="甲 2", height=10, turn=90, face="available"),
        row("k", 60, word="Q01", height=14.999, face="missing"),
        row("m", 90, word="１", height=15),
    ]
    obs = [
        prediction(0, word="e\u0301"),
        prediction(30, word="甲2", turn=90),
        prediction(60, word="Q01"),
        prediction(90, word="1", gray="１"),
    ]
    s = scorer.score(refs, obs, [" é", "甲 2", "QO1", "2"], SIZE)["groups"]
    assert s["below_10"]["baseline"] == s["below_10"]["adaptive"] == 1
    assert s["10_to_14"]["reference"] == 2 and s["15_plus"]["reference"] == 1
    assert s["all"]["baseline"] == s["all"]["adaptive"] == 2
    assert s["all"]["changed"] == 3
    assert s["han"]["gained"] == s["rotated"]["gained"] == s["font_available"]["gained"] == 1
    assert s["font_missing"]["lost"] == s["identifier"]["lost"] == 1
    assert s["only_digits"]["changed_both_wrong"] == 1 and s["digit"]["reference"] == 3
    assert s["only_digits"]["baseline"] == 0 and s["only_digits"]["grayscale"] == 1
    assert s["all"]["agree_wrong"] == 1


@pytest.mark.parametrize("refs,obs", [([], []), ([row(1)], []), ([], [prediction(0)])])
def test_empty_strata_do_not_give_free_hits(refs, obs):
    result = scorer.score(refs, obs, [""] * len(obs), SIZE)
    assert result["groups"]["all"]["unpaired"] == len(refs)
    assert result["unpaired_candidates"] == len(obs)
    assert all(not g["pairs"] for g in result["groups"].values())


@pytest.mark.parametrize(
    "change",
    [
        dict(height=float("nan")),
        dict(height=True),
        dict(box=[-1, 0, 3, 3]),
        dict(box=[0, 0, 12, 61]),
        dict(box=[1, 0, 1, 1]),
        dict(rotation=360),
        dict(rotation=0.5),
        dict(rotation=False),
        dict(font_status="uncertain"),
        dict(id=""),
        dict(value=None),
        dict(value="   "),
    ],
)
def test_malformed_records(change):
    with pytest.raises(ValueError):
        scorer.score([dict(row("a"), **change)], [], [], SIZE)


def test_immutable_shared_inputs():
    with pytest.raises(ValueError, match="duplicate"):
        scorer.score([row(1), row(1)], [], [], SIZE)
    with pytest.raises(ValueError, match="adaptation"):
        scorer.score([], [prediction(2)], [], SIZE)


def test_small_graphs_match_exhaustive_search():
    rng = random.Random(32913)
    for _ in range(50):
        n = rng.randint(1, 5)
        edges = {
            i: {j: rng.uniform(0.5, 1) for j in range(n) if rng.random() < 0.55} for i in range(n)
        }
        positive = {i: q for i, q in edges.items() if q}
        assignment = scorer._assign(positive)
        assert len(set(assignment.values())) == len(assignment)
        brute = []
        for js in itertools.permutations(range(n)):
            values = [edges[i][j] for i, j in enumerate(js) if j in edges[i]]
            brute.append((len(values), sum(values)))
        count, weight = max(brute)
        assert count == len(assignment)
        assert weight == pytest.approx(sum(edges[i][j] for i, j in assignment.items()))
