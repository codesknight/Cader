"""Synthetic unlabelled controls, vetoes and CAD handshake. No model or console."""

from importlib import import_module

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
plot = import_module("cader_mcp.sheet_plot_calibration")


def pairs():
    source = np.zeros((1200, 1400), np.uint8)
    for y in range(50, 1100, 120):
        for x in range(55, 1300, 130):
            source[y : y + 80, x : x + 2] = 1
            source[y : y + 2, x : x + 95] = 1
    return source, np.roll(source, (1, -4), axis=(0, 1))


def test_exclude_labels_and_veto_unstable_fit():
    source, draft = pairs()
    assert not list(plot.controls(source, draft, [[0, 0, 1400, 1200]]))
    size = source.shape[::-1]
    controls = list(plot.controls(source, draft, []))
    assert plot.estimate(size, controls) == (-4.0, 1.0, 0.0)
    assert not plot.estimate(size, controls[:11])
    assert not plot.estimate(size, [(x, 50, a, b) for x, _, a, b in controls])
    assert not plot.estimate(size, [(x, y, 11, b) for x, y, _, b in controls])
    inconsistent = [(x, y, -a if i % 4 == 1 else a, b) for i, (x, y, a, b) in enumerate(controls)]
    assert not plot.estimate(size, inconsistent)


def test_uniform_scale_uses_image_coordinates():
    points = [
        (x, y, -3 + (x - 4000) * 0.0005, 1 + (y - 2500) * 0.0005)
        for x in range(350, 7800, 1200)
        for y in range(300, 4900, 900)
    ]
    assert plot.estimate((8000, 5000), points) == (-3, 1, 0.0005)


@pytest.mark.parametrize("bad", [False, True])
def test_only_keep_a_better_actual_print(tmp_path, monkeypatch, bad):
    source, draft = pairs()
    box = [20, 25, 210, 165]
    candidate = source.copy()
    if bad:
        candidate[:180, :230] = 0
    monkeypatch.setattr(plot, "raster", lambda *_: candidate)
    calls = []
    image, window = plot.calibrate(tmp_path, source, draft, [box], calls.append)
    assert calls == ["calibrated"]
    assert image is (draft if bad else candidate)
    assert window == (plot.NEUTRAL if bad else (-4, 1, 0))
    assert float((tmp_path / "confirm.dat").read_text()) == int(not bad)
    assert plot.text_score(source, np.zeros_like(source), [box]) == 0
    assert plot.text_score(source, draft, []) is None


def test_no_evidence_sends_neutral_window(tmp_path):
    source, draft = pairs()
    current, window = plot.calibrate(tmp_path, source, draft, [[0, 0, 1400, 1200]], pytest.fail)
    assert window == plot.NEUTRAL and current is draft
    assert list(map(float, (tmp_path / "window.dat").read_text().splitlines())) == [0, 0, 0]


def test_window_does_not_transform_entities():
    from cader_mcp.sheet_live import correction_script, plot_page

    raw = " ".join(plot_page(1400, 1200))
    assert '"0,-1200" "1400,0"' in raw
    script = "\n".join(correction_script((1400, 1200)))
    assert script.index("draft.pdf") < script.index("window.dat") < script.index("calibrated.pdf")
    assert script.index("confirm.dat") < script.index("trial.pdf") < script.index("rollback.dat")
    assert "(abs ws) 0.002" in script
    assert "wx" not in script.splitlines()[0]
