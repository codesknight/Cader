"""Private print trials are additive, bound to a parent and opt-in."""

import copy
import importlib
import json

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
freeze = importlib.import_module("cader_mcp.frozen_render")
stroke = importlib.import_module("cader_mcp.text_stroke_trial")
predictor = importlib.import_module("cader_mcp.text_glyph_prediction")
atlas = importlib.import_module("cader_mcp.text_atlas")
live = importlib.import_module("cader_mcp.sheet_live")
paragraph = importlib.import_module("cader_mcp.sheet_paragraph")


def label():
    return dict(
        type="TEXT", layer="LABELS", at=[3, -15], height=12, factor=0.8, value="A3", rotation=270
    )


def example():
    prior = dict(
        source={"sha256": "png"},
        entities=[label(), {"type": "INSERT", "name": "BLOCK"}],
        label_targets=[[3, 4, 12, 21]],
    )
    solved = copy.deepcopy(prior)
    solved["entities"][0]["at"] = [4, -15]
    return prior, (None, None, solved, {"source": "png"})


def test_control_restores_final_baseline_and_window():
    raw, first = example()
    lock = freeze.pin(raw, first, raw, [])
    lock.update(batch="raw", window=[0.75, 1.25, 0.00012])
    assert freeze.apply(raw, lock, "raw", (500, 700)) == (0.75, 1.25, 0.00012)
    assert raw == first[2]


@pytest.mark.parametrize("attack", ["block", "target", "label", "window", "hash", "angle"])
def test_lock_rejects_drift(attack):
    raw, first = example()
    altered = copy.deepcopy(raw)
    if attack == "block":
        altered["entities"][-1]["name"] = "SWAPPED"
    if attack == "target":
        altered["label_targets"][0][0] += 1
    with pytest.raises(ValueError):
        lock = freeze.pin(raw, first, altered, [])
        lock.update(batch="raw", window=[0, 0, 0])
        if attack == "label":
            lock["labels"][0]["value"] = "B3"
        if attack == "angle":
            lock["labels"][0]["rotation"] = 90
        if attack == "window":
            lock["window"] = [0, 0, float("nan")]
        freeze.apply(raw, lock, "stale" if attack == "hash" else "raw", (100, 200))


def test_dispatch_rederives_layout(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".cader/runs/base").mkdir(parents=True)
    lock = dict(baseline="base", experiment=None, window=[0, 0, 0])
    monkeypatch.setattr(freeze, "_bound", lambda *_: lock)
    freeze.validate(lock, {})
    for bad in [dict(lock, baseline="../base"), dict(lock, window=[1, 0, 0])]:
        with pytest.raises(ValueError):
            freeze.validate(bad, {})


def test_no_print_gate_can_authorize_delivery():
    page = dict(
        rows=[dict(window=2, keep=True, spill=0, propose=True)],
        existing_changes=0,
        outside=0,
        before_score=[0.9, 0.8],
        after_score=[0.95, 0.82],
    )
    geo = dict(safe=True, added=1, issues=[])
    win = freeze.verdict(page, geo)
    assert win["print_pass"] and win["reprint"] == [2] and not win["delivery"]
    for key in ("existing_changes", "outside"):
        held = freeze.verdict(dict(page, **{key: 1}), geo)
        assert not held["print_pass"] and not held["reprint"]
    assert not freeze.verdict(dict(page, after_score=[0.95, 0.79]), geo)["print_pass"]
    assert not freeze.verdict(page, dict(geo, issues=["outside"], safe=False))["print_pass"]


def test_flat_caps_reject_miter_and_crossings():
    glyph = np.ones((14, 15), np.uint8)
    pts = np.array([[2, 7], [11, 7]], np.int32)
    assert stroke.flat_envelope(pts, 7, glyph)
    assert not stroke.flat_envelope(pts - [0, 5], 7, glyph)
    assert not stroke.flat_envelope(np.array([[2, 7], [11, 7], [2, 8]], np.int32), 7, glyph)
    glyph[7, 8] = 0
    assert not stroke.flat_envelope(pts, 7, glyph)
    assert not stroke.flat_envelope(pts, 15, glyph)


def test_round_cap_hypothesis_only_on_blank_outside(monkeypatch):
    vectors = importlib.import_module("cader_mcp.local_vectors")
    plan = {
        "entities": [
            dict(
                type="LWPOLYLINE",
                layer="OUTLINES",
                closed=False,
                points=[[6, -12], [14, -12]],
                width=7,
            )
        ]
    }
    ink = np.zeros((24, 24), np.uint8)
    ink[12, 6:15] = 1
    old = ink.copy()
    old[12, 2] = 1
    edits = [dict(box=[6, 8, 15, 17], arbitration={"weight_checked": True})]
    monkeypatch.setattr(vectors, "_owned", lambda *a, **kw: ("trial", [0]))
    assert stroke.cap_preview(ink, old, ink, plan, edits)
    assert not stroke.cap_preview(old, old, ink, plan, edits)
    old[1, 2] = 1
    assert not stroke.cap_preview(ink, old, ink, plan, edits)


def test_rotated_paragraph_keeps_text_and_checks_direction(tmp_path):
    row = atlas.bold(label(), 5, 12, [[0.8, 1], [0.76, 1]], 0.5, 0)
    assert "(11 0.0 -1.0 0.0)" in live.entity(row)
    data = [
        "MTEXT",
        "LABELS",
        "12",
        paragraph.content(row),
        "7",
        "0",
        "0",
        "-1",
        "0",
        "3.5",
        "-15",
        "END",
    ]
    for valid in [True, False]:
        if not valid:
            data[7] = "1"
        (tmp_path / "readback.txt").write_text("\n".join(data) + "\n")
        if valid:
            live.verify_entities(tmp_path, [row], layout=True)
        else:
            with pytest.raises(ValueError):
                live.verify_entities(tmp_path, [row], layout=True)
    for k in (0, 8, "SimHei"):
        with pytest.raises(ValueError):
            atlas.bold(label(), k, 12, [[0.8, 1], [0.8, 1]], 0, 0)
    with pytest.raises(ValueError):
        atlas.bold(dict(label(), rotation=90), 2, 12, [[0.8, 1], [0.8, 1]], 0, 0)


def test_native_roundtrip_rotation():
    pytest.importorskip("ezdxf")
    patch = importlib.import_module("cader_mcp.local_patch")
    row = atlas.bold(label(), 5, 12, [[0.8, 1], [0.76, 1]], 0.5, 0)
    tags = patch._label(row, "FA", "10", b"\n").decode().splitlines()
    fields = {int(k): v for k, v in zip(tags[::2], tags[1::2], strict=True)}
    assert float(fields[50]) == 270 and int(fields[71]) == 7 and fields[1] == paragraph.content(row)


def test_character_diagnostics_and_weighted_bounds():
    ink = np.zeros((12, 22), np.uint8)
    ink[3:9, 1:7] = ink[2:9, 14:19] = 1
    spans = predictor.character_spans(ink, "A3")
    assert spans[0][0] == 0 and spans[0][1] == spans[1][0] and spans[1][1] == 22
    data = predictor.character_metrics(np.rot90(ink, -1), np.rot90(ink, -1), label())
    assert len(data) == 2 and all(e["exact"] == 1 and e["baseline"] == 0 for e in data)
    with pytest.raises(ValueError):
        predictor.character_spans(ink, "")
    entry = dict(window=4, box=[4, 4, 16, 26], label=label())
    rows = list(predictor.weighted([entry], {4: [(2, 1, 1)]}))
    assert len(rows) == 108 and all(r["value"] == "A3" for r, _ in rows)
    assert json.dumps(rows[0][0])
