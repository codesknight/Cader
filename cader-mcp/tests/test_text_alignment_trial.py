"""Synthetic glyph pairs and proof competition without AutoCAD or model calls."""

import importlib

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
trial = importlib.import_module("cader_mcp.text_alignment_trial")


def sample(value="F1"):
    return dict(
        window=4,
        box=[21, 25, 35, 37],
        content="character",
        label=dict(
            type="TEXT",
            layer="LABELS",
            style="CADER_SONG",
            factor=1.0,
            height=12.0,
            value=value,
            at=[21, -36],
        ),
    )


def report(entry, after=(1.0, 0.85), **changes):
    stat = dict(window=4, index=0, after=after, keep=True, propose=True, spill=0, lost=0)
    stat.update(changes)
    return dict(
        source="source", before="base", observations="obs", existing_changes=0, rows=[stat]
    ), [entry]


def test_proposals_keep_content_and_include_both_attachments():
    original = sample()
    options = trial.batch([original])["entities"]
    assert original == sample()
    assert len(options) == 340
    assert all(r["value"] == "F1" and r["style"] == "CADER_SONG" for r in options)
    paragraphs = [r["paragraph"] for r in options if r["type"] == "MTEXT"]
    assert len(paragraphs) == 144 and all(p["family"] == 2 for p in paragraphs)
    assert {bool(p.get("bottom")) for p in paragraphs} == {True, False}
    assert len(trial.batch([sample("F-")])["entities"]) == 196
    rotated = sample()
    rotated["label"]["rotation"] = 90
    assert all(v["type"] == "TEXT" for v, _ in trial.specimens([rotated]))
    with pytest.raises(ValueError, match="unsupported"):
        trial.batch([dict(original, box=[0, 2, 110, 33])])


def test_propose_ranks_actual_ink_not_mismatched_fonts(monkeypatch):
    entry = sample()
    # Only the first printed TEXT slot contains a complete glyph.
    proof = np.zeros((84, 84), np.uint8)
    proof[20:32, 20:34:3] = 1
    monkeypatch.setattr(trial.atlas, "_verified", lambda *args: proof)
    monkeypatch.setattr(
        trial,
        "specimens",
        lambda _: iter([(entry["label"], (0, ("atlas", [1.0, 1.0], None), 0, 0, 20, 20))]),
    )
    ink = proof[20:32, 20:34].copy()
    best = trial.propose([entry], [ink], [(0, 0, 0)], None, None)[0]["atlas"]
    assert best[0] == (3.0, 1.0, 1.0)
    assert best[1]["label"] == entry["label"]
    with pytest.raises(ValueError, match="invalid sample"):
        trial.propose([entry], [ink], [(float("nan"), 0, 0)], None, None)
    with pytest.raises(ValueError, match="unbound sample"):
        trial.propose([entry], [], [], None, None)


def test_middle_option_requires_print_advantage_and_replay():
    base = sample()
    text = dict(trial.variant(base, ("atlas", [1.0, 1.0], None), 0.0, 0.0), index=0)
    mid = dict(
        trial.variant(base, ("glyph_pair", [12.0, 1.1, 0.95, 1.0, 2], 7.0), 0.0, 0.0), index=0
    )
    trials = [report(text), report(mid, (1.0, 0.9))]
    assert trial.select(trials) == [mid]
    assert trial.select(trials, preserve_attachment=True) == [text]
    assert trial.select([report(mid), report(text)]) == [text]
    assert trial._rebuild(base, mid)["label"] == mid["label"]
    changed = dict(mid, label=dict(mid["label"], value="F2"))
    with pytest.raises(ValueError, match="changed text"):
        trial._rebuild(base, changed)
    with pytest.raises(ValueError, match="conflicting"):
        trial.select([report(text), report(changed)])
    trials[1][0]["observations"] = "other"
    with pytest.raises(ValueError, match="incompatible"):
        trial.select(trials)


@pytest.mark.parametrize(
    "fields", [dict(keep=False), dict(spill=1), dict(lost=1), dict(propose=False)]
)
def test_no_promotion_on_local_or_page_regression(fields):
    entry = dict(sample(), index=0)
    assert trial.select([report(entry, **fields)]) == []
    evidence = report(entry)
    evidence[0]["existing_changes"] = 1
    assert trial.select([evidence]) == []


def test_no_reprint_of_unselected_rows(monkeypatch):
    monkeypatch.setattr(trial, "review", lambda *args: iter([]))
    monkeypatch.setattr(trial, "freeze_selection", lambda *args: pytest.fail("no eligible windows"))
    assert trial.reprint(None, None, None, None, [], None, {}) == (0, 0)


def test_reprint_defaults_to_original_attachment(monkeypatch):
    mid = dict(sample(), index=0, half_width=7.0)
    monkeypatch.setattr(trial, "review", lambda *args: iter([report(mid)]))
    monkeypatch.setattr(trial, "freeze_selection", lambda *args: (1, 1))
    assert trial.reprint(None, None, None, None, [], None, {}) == (0, 0)
    assert trial.reprint(None, None, None, None, [], None, {}, preserve_attachment=False) == (1, 1)


def test_multi_page_registration_and_separate_reprints(monkeypatch):
    pytest.importorskip("ezdxf")
    from cader_mcp import local_benchmark, sheet_benchmark

    monkeypatch.setattr(trial.atlas, "SIZE", (100, 80))
    monkeypatch.setattr(local_benchmark, "prior_window", lambda *args: [1.0, -2.0, 0.0004])

    def source(_, item):
        return np.ones((80, 100) if item["id"] == "a" else (100, 80), dtype=np.uint8)

    monkeypatch.setattr(sheet_benchmark, "load_sheet", source)
    jobs = [(dict(id=key), None, [sample()]) for key in "ab"]

    def mock_plate(rows, cutouts, view, *args):
        assert len(rows) == 2 and all(ink.shape == (12, 14) for ink in cutouts)
        assert view == [[1.0, -2.0, 0.0004]] * 2
        return [{"atlas": ((1.0, 0.9), rows[0])}, {}]

    monkeypatch.setattr(trial, "propose", mock_plate)
    monkeypatch.setattr(trial, "freeze_selection", lambda *args: (1, 1))
    assert trial.plan(None, None, None, None, iter(jobs), None, None) == {"a": (1, 1), "b": (0, 0)}
    with pytest.raises(ValueError, match="missing specimen"):
        trial.plan(None, None, None, None, jobs[1:], None, None)
    with pytest.raises(ValueError, match="duplicate"):
        trial.plan(None, None, None, None, jobs + jobs, None, None)
