"""Keep lower-rule measurements independent of editable text and delivery."""

import importlib

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
rt = importlib.import_module("cader_mcp.ruled_trial")
freeze = importlib.import_module("cader_mcp.frozen_render")
vectors = importlib.import_module("cader_mcp.local_vectors")
guard = importlib.import_module("cader_mcp.small_guard")

WORD = "试验变压器"


def example():
    rule = dict(
        type="LWPOLYLINE", layer="OUTLINES", points=[[0, -35], [110, -35]], closed=False, width=1
    )
    stem = dict(rule, points=[[45, -27], [45, -32]], width=12)
    plan = dict(entities=[rule, stem], label_targets=[])
    row = dict(
        kind="callout",
        review_only=True,
        box=[20, 20, 90, 38],
        frame=[10, 10, 100, 48],
        interval=[10, 10, 80, 28],
        deskew=1.125,
    )
    ink = np.zeros((60, 120), np.uint8)
    ink[35, 3:-3] = 1
    ink[27:33, 39:51] = 1
    return plan, row, ink


def readings(monkeypatch):
    _, row, ink = example()
    raw = np.tile(255 - 255 * ink, (1, 2))
    positions = [
        dict(
            row,
            box=[x + n if i % 2 == 0 else x for i, x in enumerate(row["box"])],
            frame=[x + n if i % 2 == 0 else x for i, x in enumerate(row["frame"])],
        )
        for n in (120, 0)
    ]
    monkeypatch.setattr(rt, "propose", lambda gray, limit: positions)
    monkeypatch.setattr(
        rt, "_gray_votes", lambda gray, cells: [((WORD, 0.99), (WORD, 0.96))] * len(cells)
    )
    data = []
    for i, s in enumerate(positions):
        view = dict(s, grayscale=[WORD, 0.99], binary=["", 0.62])
        check = dict(
            crop_sha256=rt.crop_digest(rt.crop(raw, s)), receipt_sha256=str(i) * 64, value=WORD
        )
        data.append(dict(window=i, row=view, independent=check))
    return raw, data


@pytest.mark.parametrize(
    "kind", ["hash", "receipt", "wrong", "binary", "same", "reread", "missing", "alter", "overlap"]
)
def test_independent_evidence(monkeypatch, kind):
    gray, rows = readings(monkeypatch)
    assert rt.confirm(gray, rows) == WORD
    if kind == "hash":
        rows[1]["independent"]["crop_sha256"] = "b" * 64
    elif kind == "receipt":
        rows[1]["independent"]["receipt_sha256"] = "0" * 64
    elif kind == "wrong":
        rows[0]["independent"]["value"] = "其他"
    elif kind == "binary":
        rows[0]["row"]["binary"] = ["异议", 0.99]
    elif kind == "same":
        rows[1] = dict(rows[0], independent=rows[1]["independent"])
    elif kind == "reread":
        monkeypatch.setattr(
            rt, "_gray_votes", lambda gray, cells: [((WORD, 0.99), ("其他", 0.99))] * len(cells)
        )
    elif kind == "missing":
        monkeypatch.setattr(rt, "_gray_votes", lambda gray, cells: [])
    elif kind == "alter":
        gray[27:33, 39:51] = 255
    elif kind == "overlap":
        rows[1]["row"]["box"] = [120, 20, 190, 38]
    with pytest.raises(ValueError):
        rt.confirm(gray, rows)


@pytest.mark.parametrize("kind", ["lead", "line", "axis", "frame", "row"])
def test_protected_regions(kind):
    plan, row, ink = example()
    assert rt.select(ink, plan, [], None, row).removed == (1,)
    records = []
    if kind == "lead":
        records = [dict(ports=[dict(start=[19, 30], end=[22, 30])])]
    if kind == "line":
        ink[35, :] = 0
    if kind == "axis":
        ink[31, 3:-3] = 1
    if kind == "frame":
        row["box"] = [0, 20, 90, 38]
    if kind == "row":
        row["kind"] = "paragraph"
    with pytest.raises(ValueError):
        rt.select(ink, plan, records, None, row)


@pytest.mark.parametrize("kind", ["loss", "extra", "spill", "parent", "body", "list"])
def test_same_site_no_letters(kind):
    plan, row, ink = example()
    trial = rt.select(ink, plan, [], None, row)
    old = ink[rt._region(trial.box)].copy()
    new = old.copy()
    new[15:21, 27:39] = 0
    kept = [plan["entities"][0]]
    assert rt.validate_control(trial, plan, ink, ink, kept, old, new)["changed"] == 72
    if kind == "loss":
        new[23, 30] = 0
    if kind == "extra":
        new[22, 13] = 1
    if kind == "spill":
        old[0, 0] = ink[12, 12] = 1
    if kind == "body":
        new[15, 27] = 1
    if kind == "parent":
        old[0, 0] = 1
    if kind == "list":
        kept.append(plan["entities"][1])
    with pytest.raises(ValueError):
        rt.validate_control(trial, plan, ink, ink, kept, old, new)


@pytest.mark.parametrize(
    "kind", ["closed", "near", "third", "spill", "other", "permit", "beyond", "widen"]
)
def test_round_cap_explanation_cannot_clear_refusal(kind):
    plan, row, ink = example()
    tr = rt.Trial((0, 1), (1,), (1,), tuple(row["box"]))
    after = ink.copy()
    after[35, 45] = 0
    stats = dict(
        outside=0, missed=0, false=0, issues=["line_loss"], line_loss=1, safe=False, delivery=False
    )
    assert rt.check_preview(tr, plan, ink, ink, after, stats) == dict(
        round_cap_pixels=1, delivery=False
    )
    assert stats["issues"] == ["line_loss"] and not stats["safe"]
    stem = plan["entities"][1]
    if kind == "closed":
        stem["closed"] = True
    if kind == "near":
        stem["points"][1][1] = -33
    if kind == "third":
        stem["points"].append([45, -28])
    if kind == "spill":
        stats["outside"] = 1
    if kind == "other":
        stats["issues"].append("device")
    if kind == "permit":
        stats["delivery"] = True
    if kind == "beyond":
        after[35, 45] = 1
        after[35, 65] = 0
    if kind == "widen":
        stem["width"] = 13
    with pytest.raises(ValueError):
        rt.check_preview(tr, plan, ink, ink, after, stats)


def test_bounded_label_and_no_daily_trial(monkeypatch):
    plan, row, ink = example()
    _, data = readings(monkeypatch)
    trial = rt.select(ink, plan, [], None, row)
    p = dict(
        inclined=True,
        bottom=True,
        head=1,
        vertical=2,
        family=1,
        bold=2,
        track=1,
        runs=[[1, 1] for _ in WORD],
    )
    label = dict(
        type="MTEXT",
        layer="LABELS",
        value=WORD,
        rotation=358.875,
        at=[24, -37],
        height=13,
        factor=1,
        paragraph=p,
    )
    args = plan, (plan, [], {}, []), trial, data, 1, WORD
    new, edits, cuts, states = rt.combine(*args, label)
    assert cuts == {1: 1} and states == ["held", "trial"]
    assert new["entities"] == [label, plan["entities"][0]] and len(plan["entities"]) == 2
    for change in (
        dict(value="试验变压机"),
        dict(at=[29, -37]),
        dict(rotation=359),
        dict(type="TEXT"),
    ):
        with pytest.raises(ValueError):
            rt.combine(*args, dict(label, **change))
    with pytest.raises(ValueError, match="measurement only"):
        freeze.pin(plan, (ink, ink, plan, {}), new, edits)
    with pytest.raises(ValueError, match="measurement only"):
        vectors.select(ink, plan, [], None, edits, states)


def test_reject_measurement_evidence(monkeypatch, tmp_path):
    monkeypatch.setattr(guard, "load_sheet", lambda inputs, item: None)
    monkeypatch.setattr(guard, "read", lambda path: {"engine": rt.ENGINE})
    with pytest.raises(ValueError, match="unverified reconstruction"):
        guard.verify(tmp_path, tmp_path, tmp_path, tmp_path, {"id": "test"})


def test_plot_counts_compensating_changes_and_independent_vetoes(monkeypatch):
    _, row, ink = example()
    prior = ink.copy()
    prior[35, 22] = 0
    after = ink.copy()
    after[35, 25] = 0
    after[0, 0] = 1
    votes = iter([((WORD, 0.91), (WORD, 0.97)), ((WORD, 0.99), (WORD, 0.99))])
    monkeypatch.setattr(rt, "_gray_votes", lambda gray, cells: [next(votes)])
    observed = rt.assess_plot(ink, prior, 255 - 255 * after, row, WORD)
    assert observed["axis_added"] == observed["axis_lost"] == observed["outside"] == 1
    assert observed["raw"] == "uncertain" and observed["aligned"] == "match"
    assert not observed["local"]["keep"] and not observed["delivery"]
    with pytest.raises(ValueError):
        rt.assess_plot(ink, prior, ink[:-1], row, WORD)
