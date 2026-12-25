"""Regression coverage for the isolated lower-band specimen workflow."""

import importlib
from copy import deepcopy

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")
rp = importlib.import_module("cader_mcp.ruled_plate")

DEVICE = dict(window=[0, 0, 0], dpi=600, points=(1191, 842))


def example():
    p = dict(
        inclined=True,
        bottom=True,
        head=1,
        vertical=2,
        family=1,
        bold=2,
        track=1,
        runs=[[0.92, 0.86] for _ in range(4)] + [[0.92, 1]],
    )
    label = dict(
        type="MTEXT",
        layer="LABELS",
        value="试验变压器",
        at=[104, -117.25],
        height=13,
        rotation=358.875,
        factor=1,
        paragraph=p,
    )
    return dict(
        label=label,
        box=[100, 100, 179, 118],
        window=4,
        deskew=1.125,
        index=2,
        witness="ruled",
        contact=True,
        corroborated_by=1,
    )


def test_bounded_grid():
    e = example()
    rows = rp.specimens(e, (5940, 4200), **DEVICE)
    assert rows[0] == e["label"] and len(rows) == 1545
    assert len({tuple(q["at"]) for q in rows}) == len(rows)
    assert all(q["value"] == e["label"]["value"] and q["rotation"] == 358.875 for q in rows)
    assert len({q["height"] for q in rows}) == 8
    rows[0]["paragraph"]["runs"][0][0] = 0
    assert e == example() and rows[47]["paragraph"] == e["label"]["paragraph"]


@pytest.mark.parametrize(
    "change",
    [
        dict(window=[0, 0, 0.01]),
        dict(dpi=300),
        dict(points=[1190, 842]),
    ],
)
def test_reject_unmeasured_device(change):
    with pytest.raises(ValueError):
        rp.specimens(example(), (5940, 4200), **{**DEVICE, **change})


@pytest.mark.parametrize(
    "change",
    [
        dict(contact=False),
        dict(witness="inclined"),
        dict(deskew=-1.125),
        dict(box=[98, 100, 179, 118]),
        dict(index=-1),
    ],
)
def test_trial_only(change):
    with pytest.raises(ValueError):
        rp.specimens(dict(example(), **change), (5940, 4200), **DEVICE)


def test_band_requires_dark_adjacent_pixels_in_correct_area():
    gray = np.full((76, 150), 255, np.uint8)
    box = [22, 20, 101, 44]
    gray[39:42, 25:93] = 0
    stats, mask = rp.band(gray, box, 0.75)
    assert not stats["edge"] and stats["length"] >= 60 and stats["depth"] >= 2
    assert mask.shape == (36, 91)
    assert np.all(gray[14:50, 16:107][mask == 1] < 224)
    for bad in (
        np.maximum(100, gray),
        np.roll(gray, -14, axis=0),
        np.minimum(gray, np.roll(gray, 5, axis=0)),
    ):
        with pytest.raises(ValueError):
            rp.band(bad, box, 0.75)
    with pytest.raises(ValueError):
        rp.band(gray, [1, 20, 80, 44], 0.75)
    gray[39:42, :] = 0
    assert rp.band(gray, box, 0.75)[0]["edge"]


def sample(monkeypatch):
    edit = example()
    x, y, r, b = edit["box"]
    gray = np.full((290, 530), 255, np.uint8)
    gray[y + 15 : y + 18, x + 5 : x + 67] = 0
    kept = (gray < 224).astype(np.uint8)
    gray[y + 2 : y + 13 : 2, x + 8 : x + 71 : 2] = 0
    ink = (gray < 224).astype(np.uint8)
    before = ink.copy()
    before[y + 4 : y + 9, x + 8 : x + 71] = 0
    text = (ink - kept)[y:b, x:r]
    actual = ink.copy()
    plate = np.zeros_like(ink)
    cells = []
    for j in range(14):
        k = x + j % 4 * 100
        t = y + j // 4 * 42
        control = j < 12
        label = deepcopy(edit["label"])
        if not control:
            label["height"] -= 1
        cells.append(rp._Sample(label, dict(label, at=[k, -t]), (k, t), control))
        glyph = plate[t : t + 18, k : k + 79]
        glyph[:] = text
        # This coincides with old ink. The combined image cannot expose overlap.
        if j < 13:
            glyph[16, 25] = 1
    rows = [c.sample for c in cells]
    monkeypatch.setattr(rp, "_layout", lambda *args: cells)
    return (ink, before, {}, dict(batch="frozen")), gray, kept, actual, edit, rows, plate


def test_overlap_veto_when_composite_is_identical(monkeypatch):
    args = sample(monkeypatch)
    check = rp.predict(*args, **DEVICE)
    assert check["bounded"] == check["improved"] == check["unchanged"] == 2
    assert check["eligible"] == 1 and check["proposal"]["index"] == 13
    assert check["proposal"]["contact"] == 0
    assert check["reprint_required"] and not check["delivery"]
    args[-1][242, 225] = 1
    held = rp.predict(*args, **DEVICE)
    assert held["proposal"] is None and held["eligible"] == 0


@pytest.mark.parametrize(
    "key", ["source", "identity", "retained", "control", "reorder", "spill", "original", "axis"]
)
def test_control_or_parent_change_rejected(monkeypatch, key):
    args = sample(monkeypatch)
    first, gray, kept, actual, _, rows, plate = args
    if key == "source":
        gray[0, 0] = 0
    if key == "identity":
        first[3].clear()
    if key == "retained":
        kept[104, 104] = 1
    if key == "reorder":
        rows.reverse()
    if key == "control":
        plate[100:118, 200:279] = 0
    if key == "spill":
        first[1][99, 95] = 1
    if key == "original":
        actual[101, 106] = 1
    if key == "axis":
        kept[116, 125] = 0
    with pytest.raises(ValueError):
        rp.predict(*args, **DEVICE)


@pytest.mark.parametrize(
    "case", ["contact", "target", "outside", "removed", "erased", "union", "identity"]
)
def test_independent_reprint_composition(monkeypatch, case):
    args = sample(monkeypatch)
    first, gray, kept, actual, edit, _, _ = args
    prior = first[1]
    prediction = rp.predict(*args, **DEVICE)
    selected = dict(edit, label=prediction["proposal"]["label"])
    solo = actual - kept
    inputs = gray, prior, kept, solo, actual, selected, prediction
    result = rp.measure(*inputs)
    assert result["protected_overlap"] == result["contact"] == 0
    assert result["actual"] == result["expected"] and not result["delivery"]
    if case == "contact":
        solo[116, 125] = 1
    if case == "target":
        selected["label"] = edit["label"]
    if case == "outside":
        actual[0, 0] = 1
    if case == "removed":
        kept[116, 125] = 0
    if case == "erased":
        prior[116, 125] = 0
    if case == "union":
        actual[104, 108] = 0
    if case == "identity":
        prediction["delivery"] = True
    with pytest.raises(ValueError):
        rp.measure(*inputs)
