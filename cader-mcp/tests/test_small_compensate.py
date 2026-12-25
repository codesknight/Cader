"""No native CAD, font installation, benchmark or model credentials required."""

import importlib
import json
import math
from copy import deepcopy

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
pytest.importorskip("ezdxf")
core = importlib.import_module("cader_mcp.small_compensate")
probe = importlib.import_module("cader_mcp.small_compensate_probe")
audit = importlib.import_module("cader_mcp.small_compensate_eval")
metrics = importlib.import_module("cader_mcp.sheet_metrics")


def example(angle=0):
    return dict(
        type="TEXT",
        value="42",
        layer="LABELS",
        at={0: [20, -39], 90: [29, -39], 270: [20, -30]}[angle],
        height=10,
        factor=1.0,
        rotation=angle,
    ), [20, 30, 30, 40]


def profile(dx, n=10, dw=0.5):
    return dict(
        proof="f" * 64,
        profiles={"CADER/0": dict(n=n, offsets=[dx, -0.5, dw, -0.5])},
    )


@pytest.fixture(autouse=True)
def bearings(monkeypatch):
    monkeypatch.setattr(metrics, "bounds", lambda *_: metrics.Bounds(0.5, -0.5, 10, 10, 10, 10))


def test_held_out_source_cannot_affect_prediction(tmp_path):
    data = dict(
        schema=core.VERSION,
        sheets={
            "a" * 64: profile(-2, 1000),
            "b" * 64: profile(0.5, 12),
            "c" * 64: profile(1.5, 120, dw=-1),
            "d" * 64: profile(-1.5, 2),
        },
    )
    path = tmp_path / "profiles.json"
    path.write_text(json.dumps(data))
    model = core.load_model(path, "a" * 64)
    assert model["CADER/0"] == (1.0, -0.5, 0, -0.5)
    data["sheets"]["a" * 64] = profile(2, 2000)
    assert core.holdout(data, "a" * 64) == model
    assert core.holdout(data, "e" * 64) != model
    with pytest.raises(ValueError):
        core.load_model(path, "")
    data["sheets"]["c" * 64] = profile(float("nan"))
    with pytest.raises(ValueError):
        core.holdout(data, "a" * 64)


@pytest.mark.parametrize("angle,move", [(0, (-1, -1)), (90, (1, -1)), (270, (-1, 1))])
def test_rotation_preserves_content_and_honors_glyph_bearing(angle, move):
    label, box = example(angle)
    orig = deepcopy(label)
    result = core.compensate(label, box, {f"CADER/{angle}": (0.5, -0.5, 0, 0)})
    assert result == {**orig, "at": [a + b for a, b in zip(orig["at"], move, strict=True)]}
    assert label == orig


@pytest.mark.parametrize(
    "override",
    [
        {"type": "MTEXT"},
        {"align": "CENTER"},
        {"at": [21, -39]},
        {"style": "CADER_SIMPLEX"},
        {"rotation": 180},
        {"height": 40},
    ],
)
def test_never_compensate_unmeasured_layout(override):
    label, box = example()
    label.update(override)
    model = {"CADER/0": (1, -1, 0, 0)}
    result = core.compensate(label, box, model)
    assert result == label and result is not label


def test_bound_motion_disable_resize_and_skip_missing_support(monkeypatch):
    label, box = example()
    model = {"CADER/0": (4, 4, 4, -4)}
    trial = core.compensate(label, box, model, allow_scale=True)
    assert math.dist(label["at"], trial["at"]) <= 2.25
    assert 0.90 <= trial["factor"] / label["factor"] < 1
    assert 1 < trial["height"] / label["height"] <= 1.1
    moved = core.compensate(label, box, model)
    assert moved == {**label, "at": moved["at"]} and moved != label
    assert core.compensate(label, box, {}) == label
    monkeypatch.setattr(metrics, "bounds", lambda *_: None)
    assert core.compensate(label, box, model) == label


def test_measured_crop_excludes_neighbors_and_rejects_clipping():
    orig = np.zeros((18, 18), np.uint8)
    orig[4:14, 4:14] = 1
    printed = np.roll(orig, (-1, 1), axis=(0, 1))
    printed[0, :] = 1
    measured = probe.component(printed)
    assert not measured[0].any()
    label, box = example()
    assert probe.measure(label, box, orig, printed) is None
    sample = probe.measure(label, box, orig, measured)
    assert sample["error"] == [1, -1, 0, 0]
    group = probe.profiles([sample] * 10)
    assert group["CADER/0"] == dict(n=10, offsets=[0.5, -0.5, 0, 0])
    data = dict(
        schema=core.VERSION,
        sheets={
            "a" * 64: profile(-2),
            "b" * 64: dict(proof="c" * 64, profiles=group),
        },
    )
    result = audit.evaluate(data, {"a" * 64: [sample]})
    assert not result["new_autocad_proofs"]
    assert result["all"]["center_px"] == [math.sqrt(2), 0]
    assert result["all"]["exact_f1"] == [0.81, 1]


def test_scale_compensates_about_left_baseline_not_center():
    label, box = example()
    source = np.zeros((18, 18), np.uint8)
    source[4:14, 4:14] = 1
    printed = np.zeros_like(source)
    printed[4:14, 4:15] = 1
    sample = probe.measure(label, box, source, printed)
    model = {"CADER/0": sample["offsets"]}
    predicted = audit.estimate(sample, model, allow_scale=True)
    assert predicted["center_px"][1] < 0.01
    assert predicted["width_px"][1] < 0.02
    frozen = audit.estimate(sample, model)
    assert not frozen["resized"]
    assert frozen["width_px"] == (1, 1)
