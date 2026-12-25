"""Synthetic, local-only checks for page-specific font calibration."""

import importlib
import json

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
font = importlib.import_module("cader_mcp.text_font_adapt")
proof = importlib.import_module("cader_mcp.local_proof")
audit = importlib.import_module("cader_mcp.sheet_layout_audit")
spotter = importlib.import_module("cader_mcp.sheet_spotter")
live = importlib.import_module("cader_mcp.sheet_live")
feedback = importlib.import_module("cader_mcp.sheet_feedback")
glyph = importlib.import_module("cader_mcp.text_glyph_prediction")
digest = importlib.import_module("cader_mcp.corpus_audit").digest


def entry(i=0, value="A3"):
    label = dict(
        type="TEXT", layer="LABELS", value=value, at=[10, -24], height=12, factor=0.8, rotation=0
    )
    return dict(window=i, box=[10, 10, 30, 25], index=i, label=label)


def test_physical_face_priors_are_robust_and_bound_to_script():
    sizes = [dict(scale=h, factor=w) for h, w in [(0.9, 1), (1, 1.1), (8, 9)]]
    available = font.profiles([entry(), entry(1, "线号")], {"pilot": {"2": sizes, "5": sizes}})
    assert available == {0: [[2, 1, 1.1], [5, 1, 1.1]], 1: [[2, 1, 1.1]]}
    available[0][0][1] = 0.7
    assert available[1][0][1] == 1
    with pytest.raises(ValueError):
        font.profiles([entry(), entry()], {"pilot": {"2": sizes}})
    with pytest.raises(ValueError):
        font.profiles([entry(1, "线号")], {"pilot": {"5": sizes}})
    with pytest.raises(ValueError):
        font.profiles([entry()], {"pilot": {"2": sizes + [dict(scale=float("nan"), factor=1)]}})


def test_rejected_plot_window_does_not_erase_measurement():
    page = font.Registration.from_report(
        (480, 640),
        dict(accepted=False, measured=[0.5, 1, 0.001], proposed=[0.5, 1, 0.001], controls=20),
    )
    donor = font.Registration((640, 480), (-1, 0.25, 0), (-1, 0.25, 0))
    assert page.applied == (0, 0, 0)
    assert font.phase(donor, page, (100, 200), (340, 120)) == pytest.approx((1.6, 0.55))


def test_active_window_cancels_scale_at_destination():
    reg = font.Registration((720, 480), (1, -0.5, 0.001), (1, -0.5, 0.001))
    assert font.phase(reg, reg, (5, 7), (360, 240)) == pytest.approx((0, 0))
    with pytest.raises(ValueError):
        font.phase(reg, reg, (0, 481), (360, 240))


@pytest.mark.parametrize(
    "fields",
    [
        dict(controls=11),
        dict(measured=None),
        dict(measured=[0, 0, 0.003]),
        dict(measured=[True, 0, 0]),
        dict(proposed=[0, float("nan"), 0]),
        dict(accepted=1),
    ],
)
def test_registration_rejects_untrusted_controls(fields):
    info = dict(controls=12, measured=[0, 0, 0], proposed=[0, 0, 0], accepted=True)
    with pytest.raises(ValueError):
        font.Registration.from_report((100, 100), {**info, **fields})


def masks():
    target = np.zeros((19, 24), np.uint8)
    target[3:15, 4:7] = target[3:15, 13:16] = 1
    target[6:9, 4:16] = 1
    old = target.copy()
    old[6:9, 7:13] = 0
    printed = font._translate(target, 1, 1)
    axes = np.zeros_like(target)
    axes[0] = 1
    for mask in (target, old, printed):
        mask[0] = 1
    return target, old, printed, axes


def test_reuse_word_preserves_table_border_and_does_not_crop():
    target, before, after, axes = masks()
    _, dx, dy, stats = font._search(target, before, after, axes, [0, 0])
    assert (dx, dy) == (-1, -1)
    assert stats["expected"] == pytest.approx((1, 1))
    assert font._translate(after, 0, -1) is None
    assert font._search(target, before, after, axes, [-3, -3]) is None
    assert font._search(target, before, np.zeros_like(after), axes, [0, 0]) is None


def test_move_replays_with_y_inversion_and_preserves_content():
    e = dict(entry(), bold=[2, 12, [[0.8, 1], [0.8, 1]], 1, 0.25])
    result = font._move(e, -1, -1)
    assert result["bold"][-2:] == [0, -0.75]
    assert result["label"] == dict(e["label"], at=[9, -23])
    assert e["bold"][-2:] == [1, 0.25] and e["label"]["at"] == [10, -24]


def test_local_refit_requires_matching_frozen_receipt(tmp_path, monkeypatch):
    target, before, after, axes = masks()
    e = dict(entry(), atlas=[1, 1, 0, 0])
    source, prior, trial, lines = [np.pad(m, 8) for m in (target, before, after, axes)]
    first = (source, prior, {}, {"batch": "old"})
    second = (source, trial, {"entities": [e["label"]]}, {"frozen": first[3]})
    monkeypatch.setattr(audit, "receipt", lambda folder, _: first if folder == "old" else second)
    monkeypatch.setattr(spotter, "isolate_rules", lambda _: source - lines)
    stat = dict(existing_changes=0, outside=0, rows=[dict(keep=False, lost=0, spill=0)])
    monkeypatch.setattr(proof, "measure", lambda *args: stat)
    (tmp_path / "p.verified.json").write_text(json.dumps(dict(safe=True, issues=[])))
    (tmp_path / "p.text.json").write_text(
        json.dumps(dict(recovery=dict(coexist=dict(accepted=[e]))))
    )
    args = ("old", tmp_path, "new", dict(id="p"))
    chosen, stats = font.adapt(*args)
    assert chosen[0]["atlas"][-2:] == [-1, -1] and stats[0]["window"] == 0
    stat["rows"][0]["keep"] = True
    assert font.adapt(*args) == ([], [])
    stat["outside"] = 1
    with pytest.raises(ValueError):
        font.adapt(*args)
    stat["outside"] = 0
    second[-1].clear()
    with pytest.raises(ValueError):
        font.adapt(*args)


def test_transfer_requires_verified_plate_and_replays_in_original_frame(tmp_path, monkeypatch):
    batch = tmp_path / "plate.cad.json"
    family = {0: [[2, 1, 1]]}
    rows = [row for row, _ in glyph.weighted([entry()], family)]
    batch.write_text(json.dumps({"entities": rows}))
    (tmp_path / "result.dwg").write_bytes(b"fixture")
    (tmp_path / "proof.pdf").write_bytes(b"fixture")
    (tmp_path / "report.json").write_text(
        json.dumps(
            dict(
                verified_entities=len(rows),
                ok=True,
                batch_sha256=digest(batch),
                dwg_sha256=digest(tmp_path / "result.dwg"),
            )
        )
    )
    controls = font.Registration(glyph.SIZE, (0, 0, 0), (0, 0, 0))
    dest = font.Registration((64, 64), (1, -0.5, 0), (0, 0, 0))
    ink = np.ones((64, 64), np.uint8)
    monkeypatch.setattr(
        font,
        "_baseline",
        lambda folder, key: (
            (ink, ink, dict(label_targets=[]), {}),
            controls if key == "donor" else dest,
        ),
    )
    monkeypatch.setattr(live, "verify_entities", lambda *a, **k: None)
    monkeypatch.setattr(feedback, "raster", lambda *a: np.zeros((1, 1), np.uint8))
    winner = ((True, 1), [2, 12, [[0.8, 1], [0.8, 1]], 0, 0], (0.9, 0.8), (0.8, 0.7), None)
    monkeypatch.setattr(glyph, "rate", lambda *a, **kwargs: [winner])
    args = ([entry()], family, (tmp_path, "page"), (tmp_path, "donor"), batch, tmp_path)
    picked, stats = font.transfer(*args)
    assert picked[0]["bold"][-2:] == [-1, 0.5]
    assert picked[0]["label"]["value"] == "A3"
    assert stats[0]["phase"] == (1, -0.5)
    (tmp_path / "result.dwg").write_bytes(b"changed")
    with pytest.raises(ValueError):
        font.transfer(*args)
