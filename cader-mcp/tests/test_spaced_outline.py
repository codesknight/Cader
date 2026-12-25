"""Synthetic, in-memory polygon plates. No drawing, driver or live models."""

import importlib

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")

so = importlib.import_module("cader_mcp.spaced_outline")
sb = importlib.import_module("cader_mcp.spaced_baseline")
reg = importlib.import_module("cader_mcp.text_font_adapt").Registration(
    (4200, 2970), (0, 0, 0), (0, 0, 0)
)
box = [12, 12, 96, 29]
original = dict(
    type="MTEXT",
    layer="LABELS",
    at=[12, -30],
    factor=1,
    height=13,
    value="电   流   表",
    paragraph=dict(head=1, spaced=1, width=0.8, track=0.92, vertical=2),
)
bearings = sb.Bearings((0.14, 0.08, 0.18), (0.07, 0.04, 0.09))
units = 600 / 25.4 * 0.1


def template():
    glyph = b"q 1 0 0 1 100 200 cm 0 0 m 1 -1 l 2 5 l h f Q "
    return (
        b"0.12 0 0 0.12 0 0 cm "
        + so._BLACK
        + b"/OC /oc1 BDC "
        + glyph * 3
        + b"EMC Q "
        + so._CLIP
        + b"/F1 20 Tf /OC /oc1 BDC BT 1 0 0 1 150 230 Tm -25 Tc 80 Tz 3 Tr <AF> Tj ET EMC Q"
    )


def test_uses_visible_ink_not_searchable_text_matrix():
    (row,) = so._decode(template(), [original])
    assert row.topology == (b"mllh",) * 3
    assert row.points.tolist() == [[100, 200], [101, 199], [102, 205]] * 3
    altered = template().replace(b"150 230 Tm", b"125 125 Tm")
    (other,) = so._decode(altered, [original])
    assert np.array_equal(row.points, other.points)


@pytest.mark.parametrize(
    "before,after",
    [
        (b"3 Tr", b"0 Tr"),
        (b"0.12", b"0.14"),
        (b" f Q", b" S Q"),
        (b"1 -1 l", b"1 -1 c"),
        (b"1 -1 l", b"l"),
        (b"100 200 cm", b"0 200 cm"),
        (b"1 -1 l", b"1 -1 l q"),
        (b"/GT255", b"/GT0"),
        (b" Q EMC", b" QXEMC"),
    ],
)
def test_rejects_unmodeled_marks(before, after):
    assert before in template()
    with pytest.raises(ValueError):
        so._decode(template().replace(before, after, 1), [original])


def test_unpinned_bytes_do_not_enter_parser():
    pytest.importorskip("pdfplumber")
    with pytest.raises(ValueError, match="unbound"):
        so.read_plate(template(), "", [original])


def plate():
    labels = [original, *sb.samples(original, box, bearings)]
    paths = []
    printed = []
    for i, mark in enumerate(labels):
        x, y = mark["at"]
        printed.append(dict(mark, at=[x, y - 20 * i]))
        v = mark["paragraph"]["vertical"]
        travel = y - 20 * i + 30 - (2 - v) * 0.91
        dots = np.floor(units * travel + np.arange(200) / 200)
        paths.append(
            so.Outline(
                (b"test",), np.column_stack([np.arange(200) + 40, 6100 + dots]).astype(np.int32)
            )
        )
    return printed, paths


def test_predict_reproduces_vertical_displacement_only():
    trial = so.predict(original, box, bearings, reg, *plate())
    assert trial["at"] == pytest.approx([12, -28.18], abs=0.002)
    assert trial == dict(
        original, at=trial["at"], paragraph=dict(original["paragraph"], body=1, left=7, vertical=0)
    )


@pytest.mark.parametrize("fault", ["letters", "shape", "rank", "outlier", "missing", "site"])
def test_predict_rejects_unknown_plate(fault):
    printed, paths = plate()
    if fault == "letters":
        printed[2]["value"] = "x"
    if fault == "shape":
        paths[3] = so.Outline((b"other",), paths[3].points)
    if fault == "rank":
        paths = [paths[0]] * len(paths)
    if fault == "outlier":
        paths[4].points[5, 0] += 2
    if fault == "missing":
        paths.pop()
    if fault == "site":
        printed[0]["at"][1] += 0.01
    with pytest.raises(ValueError):
        so.predict(original, box, bearings, reg, printed, paths)


def sweep(shifts):
    trial = sb.propose(original, box, bearings)
    labels = [original] + [dict(trial, at=[12, -28.19 + i * 0.002]) for i in range(len(shifts))]
    printed = [dict(m, at=[12 + i * 127, m["at"][1]]) for i, m in enumerate(labels)]
    paths = [
        so.Outline((b"test",), np.array([[50 + n * 300, 220], [51 + n * 300, 221 + s]], np.int32))
        for n, s in enumerate([0, *shifts])
    ]
    return original, box, trial, reg, labels, printed, paths, paths[0]


def test_refine_accepts_only_a_measured_equal_contour():
    args = sweep([-1, 0, 0, 0, 1])
    assert so.refine(*args) == (args[4][3], None)
    winner, pair = so.refine(*sweep([-1, -1, 1, 1]))
    assert winner is None and pair == pytest.approx((-28.188, -28.186))
    assert so.refine(*sweep([-1, -1])) == (None, None)


@pytest.mark.parametrize("fault", ["font", "shift", "contour", "order", "row", "control"])
def test_refine_rejects_uncontrolled_repositioning(fault):
    args = list(sweep([-1, 0, 1]))
    if fault == "font":
        args[4][2]["paragraph"] = dict(args[2]["paragraph"], spaced=2)
    if fault == "shift":
        args[4][2]["at"][0] += 0.1
    if fault == "contour":
        args[6][2].points[0, 1] += 2
    if fault == "order":
        args[6][3].points[1, 1] -= 2
    if fault == "row":
        args[5][2]["at"][1] += 0.04
    if fault == "control":
        args[-1] = args[6][1]
    with pytest.raises(ValueError):
        so.refine(*args)
