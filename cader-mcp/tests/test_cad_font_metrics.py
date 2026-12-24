"""No live CAD, font collection or private measurement database required."""

import pytest

from cader_mcp import cad_font_metrics as metrics
from cader_mcp import cad_font_probe as probes


def test_no_dependent_labels_or_adjustments_in_measurement():
    sets = {"fit": set(), "test": set()}
    for split, h, f in probes.SIZES:
        data = probes.plan(split, h, f)
        assert len(data["windows"]) == 240 and data["label_targets"] == []
        assert len(data["entities"]) == 248
        assert {r["style"] for r in data["entities"][:-8]} == set(probes.FONTS)
        rows = data["entities"][:-8]
        for k in range(0, len(rows), 4):
            group = rows[k : k + 4]
            assert len(set(r["value"] for r in group)) == 1
            assert tuple(r.get("align", "LEFT") for r in group) == probes.MODES
            assert all(r["height"] == h and r["factor"] == f for r in group)
            sets[split].add(rows[k]["value"])
    assert sets["fit"].isdisjoint(sets["test"])


def database():
    coeff = dict(
        n=16,
        dx=0.02,
        dy=0,
        baseline=0,
        scale_x=1,
        bearing_x=0,
        pen_x=0,
        scale_y=1,
        bearing_y=0,
        pen_y=0,
    )
    return dict(
        buckets={
            "CADER/LEFT/digits": coeff,
            "CADER/MIDDLE/digits": dict(coeff, dy=-0.02, baseline=0.5),
            "CADER/MIDDLE_CENTER/digits": dict(coeff, dy=0.5, baseline=0.5),
        }
    )


@pytest.mark.parametrize(
    "angle,x,y,w,h", [(0, 40.8, -50, 80, 100), (90, -50, -40.8, 100, 80), (270, 50, 40.8, 100, 80)]
)
def test_local_rotation(angle, x, y, w, h, monkeypatch):
    monkeypatch.setattr(metrics, "current", database)
    monkeypatch.setattr(metrics, "available", lambda *_: True)
    monkeypatch.setattr(metrics, "template", lambda *_: (2, 1, -0.5))
    out = metrics.predict(dict(value="32", height=100, factor=0.4, rotation=angle))
    assert out == pytest.approx(dict(dx=x, dy=y, w=w, h=h, baseline=0, samples=16))


def test_native_middle_is_distinct_from_half_cap_height():
    row = dict(value="32", height=100, factor=0.4)
    vals = [
        metrics.infer(dict(row, align=a), database(), (2, 1, -0.47))
        for a in ["MIDDLE", "MIDDLE_CENTER"]
    ]
    assert [x["dy"] for x in vals] == pytest.approx([-2, 3])
    assert [x["baseline"] for x in vals] == [50, 50]


@pytest.mark.parametrize(
    "invalid",
    [
        dict(type="MTEXT"),
        dict(height=float("nan")),
        dict(factor=0),
        dict(style="NOT_REGISTERED"),
        dict(align="TOP_CENTER"),
        dict(rotation=180),
        dict(value=""),
        dict(value="a" * 81),
        dict(value="x%"),
        dict(style="CADER_TXT", value="KM-4"),
    ],
)
def test_unsupported_inputs_never_load_coefficients(invalid, monkeypatch):
    monkeypatch.setattr(metrics, "current", pytest.fail)
    assert metrics.predict({**dict(value="32", height=100, factor=0.4), **invalid}) is None


def test_no_use_of_changed_metrics(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    r = dict(value="21", height=32, factor=1)
    assert metrics.predict(r) is None
    metrics.FILE.parent.mkdir(parents=True)
    metrics.FILE.write_text("not a valid model")
    assert metrics._open(metrics.FILE.resolve(), (0, 17)) is None


def test_decline_if_model_does_not_cover_native_font(monkeypatch):
    monkeypatch.setattr(metrics, "current", database)
    monkeypatch.setattr(metrics, "available", lambda *_: False)
    monkeypatch.setattr(metrics, "template", pytest.fail)
    assert metrics.predict(dict(value="9", height=92, factor=0.65)) is None
    assert metrics.predict(dict(value="母线", height=92, factor=0.65)) is None


def test_do_not_fit_held_out_cases():
    pytest.importorskip("cv2")
    from cader_mcp.cad_font_metrics_train import fit

    with pytest.raises(ValueError, match="validation"):
        fit([dict(page=4)])


def test_training_recovers_scaled_measurements(monkeypatch):
    pytest.importorskip("cv2")
    from cader_mcp import cad_font_metrics_train as fit

    monkeypatch.setattr(fit, "template", lambda *_: (2, 1, -0.5))
    rows = [
        dict(
            width=h * 2,
            height=h,
            dx=h,
            dy=-h * 0.5,
            baseline=0,
            row=dict(height=h, factor=1, style="CADER", value="32"),
        )
        for h in [20, 40, 80]
    ]
    model = fit.coefficients(rows)
    assert model["n"] == 3 and model["dy"] == model["dx"] == 0
    assert model["scale_x"] == pytest.approx(1)
    assert model["scale_y"] == pytest.approx(1)
