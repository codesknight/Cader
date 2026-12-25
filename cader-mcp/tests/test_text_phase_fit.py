"""No fonts, CAD process or private files. Synthetic masks exercise device registration."""

from copy import deepcopy
from importlib import import_module

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
phase = import_module("cader_mcp.text_phase_fit")

DEVICE = {"points": (1191, 842), "dpi": 600}
SIZE = (2382, 1684)
BOX = [182, 240, 204, 253]


def _inputs():
    x, y, r, b = BOX
    ink = np.zeros(SIZE[::-1], dtype=np.uint8)
    word = ink[y:b, x:r]
    word[:, [0, 1, 7, 8, 13, 14, 20, 21]] = 1
    word[4:6, :9] = 1
    word[10:12, 13:] = 1
    old = np.roll(ink, 1, axis=1)
    printed = ink.copy()
    printed[y:b, x + 2] = 1
    label = dict(type="TEXT", height=11, at=[x, 1 - b], value="K7", layer="CADER", factor=1)
    args = [2, 11, [[1, 0.93], [1, 1]], 0.0, 0.0]
    original = dict(window=3, index=1, label=label, box=BOX.copy())
    measured = dict(original, bold=args, label=phase.bold(label, *args))
    base = dict(source={}, entities=[{"value": "fixed"}], label_targets=[[10, 10, 20, 17]])
    trial = deepcopy(base)
    trial["entities"].append(dict(measured["label"], rotation=0))
    trial["label_targets"].append(BOX.copy())
    binding = dict(batch="first")
    return dict(
        first=(ink, old, base, binding),
        second=(ink, printed, trial, dict(frozen=binding)),
        original=original,
        current=measured,
        geometry=dict(safe=True, issues=[], added=1, line_loss=0, outside=0),
        content=dict(state="supported", source_ok=True, proof_ok=True, window=3),
        registration=phase.Registration(SIZE, (0.1, 0.2, 0.0001), (0.25, -0.5, 0.0001)),
        window=[0.25, -0.5, 0.0001],
        **DEVICE,
    )


@pytest.fixture(scope="module")
def study():
    return phase.plan(**_inputs())


def _plate(study):
    image = np.zeros(SIZE[::-1], np.uint8)
    for cell in study.cells:
        if cell.control:
            x, y = cell.site
            image[y : y + 13, x : x + 22] = study.actual[6:-6, 6:-6]
    return image


def test_registration_matches_device_origin_and_mixed_character_weights(study):
    first = study.cells[0]
    assert first.control and first.site == (BOX[0], BOX[1])
    wx, wy, scale = 0.25, -0.5, 0.0001
    assert first.sample["at"] == pytest.approx(
        [
            (BOX[0] - wx + SIZE[0] / 2 * scale) / (1 + scale),
            -(BOX[3] - 1 - wy + SIZE[1] / 2 * scale) / (1 + scale),
        ]
    )
    assert first.sample["height"] == pytest.approx(11 / (1 + scale))
    assert sum(q.control for q in study.cells) >= 12
    assert all(all(4 * d == round(4 * d) and abs(d) <= 3 for d in q.args[-2:]) for q in study.cells)
    # A heavier first character should be narrower in at least one class of probes.
    assert any(q.args[2][0][0] < q.args[2][1][0] for q in study.cells)
    labels = study.specimens()
    labels[0]["paragraph"]["runs"][0][0] = 0
    assert first.sample["paragraph"]["runs"][0][0] == 1


def test_only_independent_reprint_can_establish_a_result(study):
    sheet = _plate(study)
    labels = study.specimens()
    blocked = phase.predict(study, labels, sheet, **DEVICE)
    assert not blocked["delivery"] and blocked["proposal"] is None
    assert blocked["eligible"] == 0
    sample = study.cells[1]
    x, y = sample.site
    sheet[y : y + 13, x : x + 22] = study.source[6:-6, 6:-6]
    result = phase.predict(study, labels, sheet, **DEVICE)
    assert result["eligible"] == 1 and result["selected"]["index"] == 1
    assert result["selected"]["expected"] == [1.0, 1.0]
    assert result["proposal"]["bold"] == sample.args
    assert result["proposal"]["label"]["value"] == study.original["label"]["value"]
    assert result["proposal"]["label"]["at"] != labels[1]["at"]
    assert result["reprint_required"] is True and result["delivery"] is False


def test_calibration_penalizes_distance_without_changing_controls(study):
    sheet = _plate(study)
    controls = [q for q in study.cells if q.control]
    for q in controls[1:]:
        x, y = q.site
        sheet[y, x] = 0
    probes = sorted(
        (q for q in study.cells if not q.control),
        key=lambda q: sum(abs(a - b) for a, b in zip(q.site, controls[0].site, strict=True)),
    )
    near, far = probes[0], probes[-1]
    for q in (near, far):
        x, y = q.site
        sheet[y : y + 13, x : x + 22] = study.source[6:-6, 6:-6]
    result = phase.predict(study, study.specimens(), sheet, **DEVICE)
    assert result["eligible"] == 2
    assert min(result["penalty"]) >= 0 and sum(result["penalty"]) > 0
    assert study.cells[result["selected"]["index"]] == near


def test_transfer_uncertainty_can_veto_even_a_local_win(study, monkeypatch):
    sheet = _plate(study)
    x, y = study.cells[1].site
    sheet[y : y + 13, x : x + 22] = study.source[6:-6, 6:-6]
    monkeypatch.setattr(phase, "_calibrate", lambda *args: (np.array([0.01, 0.01]), 0.98))
    result = phase.predict(study, study.specimens(), sheet, **DEVICE)
    assert result["eligible"] == 1 and result["proposal"] is None
    assert not result["delivery"]


def test_identical_character_weights_still_leave_enough_controls():
    args = _inputs()
    source, printed, *_ = args["second"]
    printed[:] = source
    study = phase.plan(**args)
    assert sum(q.control for q in study.cells) >= 12
    assert len(study.cells) < 1200


def test_candidate_ink_cannot_spill_outside_the_original_halo(study):
    sheet = _plate(study)
    x, y = study.cells[1].site
    sheet[y : y + 13, x : x + 22] = study.source[6:-6, 6:-6]
    sheet[y - 3, x] = 1
    result = phase.predict(study, study.specimens(), sheet, **DEVICE)
    assert result["eligible"] == 0 and result["proposal"] is None


@pytest.mark.parametrize(
    "bad",
    [
        dict(dpi=599),
        dict(dpi=None),
        dict(points=(842, 1191)),
        dict(points=(1190, 842)),
        dict(dpi=600.0),
    ],
)
def test_only_the_measured_device_is_supported(study, bad):
    with pytest.raises(ValueError, match="device"):
        phase.plan(**(_inputs() | bad))
    with pytest.raises(ValueError, match="device"):
        phase.predict(study, study.specimens(), _plate(study), **(DEVICE | bad))


@pytest.mark.parametrize(
    "bad",
    [
        "window",
        "source",
        "frozen",
        "existing",
        "outside",
        "wire",
        "line_loss",
        "geometry",
        "labels",
        "content",
        "rotation",
        "unbound",
        "missing",
        "size",
    ],
)
def test_unsafe_prior_is_not_a_calibration_source(bad):
    inputs = _inputs()
    source, old, _, _ = inputs["first"]
    _, current, edit, identity = inputs["second"]
    if bad == "window":
        inputs["window"][0] += 0.001
    if bad == "source":
        inputs["second"] = (1 - source, current, edit, identity)
    if bad == "frozen":
        identity["frozen"] = {}
    if bad == "existing":
        edit["entities"][0]["value"] = "changed"
    if bad == "outside":
        current[0, 0] = 1
    if bad == "wire":
        source[245, 130:240] = old[245, 130:240] = current[245, 130:240] = 1
        current[245, 187] = 0
    if bad == "line_loss":
        inputs["geometry"]["line_loss"] = 1
    if bad == "geometry":
        inputs["geometry"]["safe"] = False
    if bad == "labels":
        edit["label_targets"][-1][0] += 1
    if bad == "content":
        inputs["content"]["proof_ok"] = False
    if bad == "rotation":
        inputs["original"]["label"]["rotation"] = 270
    if bad == "unbound":
        inputs["current"]["label"]["value"] = "K8"
    if bad == "missing":
        current[240:253, 182:204] = 0
    if bad == "size":
        inputs["registration"] = phase.Registration(
            (2400, 1684), (0, 0, 0), tuple(inputs["window"])
        )
    with pytest.raises(ValueError):
        phase.plan(**inputs)


@pytest.mark.parametrize("bad", ["order", "resolution", "blank", "dtype", "control", "clipped"])
def test_reject_stale_or_invalid_specimens(study, bad):
    sheet = _plate(study)
    labels = study.specimens()
    if bad == "order":
        labels.reverse()
    if bad == "resolution":
        sheet = sheet[1:]
    if bad == "blank":
        sheet[:] = 0
    if bad == "dtype":
        sheet = sheet.astype(bool)
    if bad == "control":
        sheet[240:253, 182:204] = 0
    if bad == "clipped":
        sheet[235, 182] = 1
    with pytest.raises(ValueError):
        phase.predict(study, labels, sheet, **DEVICE)


def test_not_enough_space_for_controls_is_a_veto():
    args = _inputs()
    for key in ["first", "second"]:
        ink, plot, *rest = args[key]
        args[key] = (ink[:842, :1191], plot[:842, :1191], *rest)
    args["registration"] = phase.Registration((1191, 842), (0, 0, 0), tuple(args["window"]))
    with pytest.raises(ValueError, match="insufficient calibration"):
        phase.plan(**args)
