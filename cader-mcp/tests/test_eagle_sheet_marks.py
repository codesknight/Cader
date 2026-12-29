from importlib import import_module
from math import pi, tau
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    for name in ("ezdxf", "pdfplumber", "pypdfium2", "numpy"):
        pytest.importorskip(name)
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return import_module("eagle_sheet_marks")


def ring(api, cx=12.5, radius=1.38, theta=0):
    p = api._cubic((cx, 8), radius, theta, tau, 4)
    return (*p[:-1], p[0])


def dot(x):
    return ("DEVICE", "POINT", ((x, 1), (x, 1)))


def test_multiplicity_and_order(api):
    source = ("NET", "CIRCLE", ((12.5, 8), 1.32))
    target = ("NET", "CIRCLE", ring(api, theta=pi / 2))
    api._match([source, source, dot(4)], [target, dot(4), target])
    for items in ([target, dot(4)], [target, dot(4), dot(4)], [target, target, dot(4), dot(8)]):
        with pytest.raises(ValueError):
            api._match([source, source, dot(4)], items)


@pytest.mark.parametrize("index", range(13))
def test_ring_control_drift(api, index):
    points = list(ring(api))
    x, y = points[index]
    points[index] = (x, y + 0.02)
    with pytest.raises(ValueError):
        api._ring(points)


def test_ring_constraints(api):
    target = ("NET", "CIRCLE", ring(api))
    api._junction([target], (12.52, 8.02))
    for items in (
        [],
        [target] * 2,
        [("DEVICE", *target[1:])],
        [("NET", "CIRCLE", ring(api, 12.7))],
        [("NET", "CIRCLE", ring(api, radius=1.36))],
    ):
        with pytest.raises(ValueError):
            api._junction(items, (12.5, 8))
    assert not api._accept("CIRCLE", ((12.5, 8), 1.32), ring(api, radius=1.42))
    assert not api._accept("CIRCLE", ((12.5, 8), 1.32), ring(api, cx=12.7))


def test_no_greedy_assignment(api):
    for p in ((dot(0), dot(0.18)), (dot(0.18), dot(0))):
        with pytest.raises(ValueError):
            api._match(p, [dot(0.08), dot(0.2)])
    with pytest.raises(ValueError):
        api._match([dot(0)], [("NET", *dot(0)[1:])])
    assert not api._accept("POINT", dot(0)[2], ((0, 1), (0.001, 1)))


def test_triangles_share_the_same_diagonal(api):
    corners = ((0, 0), (0, 2), (3, 0), (3, 2))
    shape = tuple(corners[i] for i in (0, 1, 2, 1, 2, 3))
    assert api._accept("SOLID", shape, shape)
    split = (*shape[:3], (0, 2.01), *shape[4:])
    for altered in (shape[:3], shape[::-1], split, (*shape[:-1], shape[0])):
        assert not api._accept("SOLID", shape, altered)


def test_bulge_controls(api):
    import ezdxf

    model = ezdxf.new().modelspace()
    curve = model.add_lwpolyline([(0, 0, 1), (2, 0, 0)], format="xyb")
    points = tuple(tuple(p)[:2] for p in api._arc(curve))
    assert len(points) == 7
    assert points[0] == pytest.approx((0, 0)) and points[3] == pytest.approx((1, -1))
    assert api._accept("LWPOLYLINE", points, points[::-1])
    for row in (points[:4], (points[0], (0, 1), *points[2:])):
        assert not api._accept("LWPOLYLINE", points, row)
    curve.dxf.const_width = 0.3
    with pytest.raises(ValueError):
        api._arc(curve)


def test_public_comparison_requires_independent_receipts(api, monkeypatch):
    proofs = [api.Proof(b"", b"", str(i), str(i)) for i in range(4)]
    r = ("NET", "CIRCLE", ring(api))
    monkeypatch.setattr(api, "_check", lambda p: ((), (r,)))
    result = api.compare(*proofs, tip=(12.5, 8))
    assert result["review_only"] and not result["write_authorized"]
    assert not result["engineering_verified"]
    with pytest.raises(ValueError, match="^unverified sheet marks$"):
        api.compare(*proofs[:3], proofs[0], tip=(12.5, 8))
    monkeypatch.setattr(api, "_check", lambda p: (p.native_sha256, (r,)))
    with pytest.raises(ValueError, match="^unverified sheet marks$"):
        api.compare(*proofs, tip=(12.5, 8))
