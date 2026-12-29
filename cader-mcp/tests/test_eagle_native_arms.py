"""Anonymous line geometry controls. No project coordinates or CAD host."""

import importlib
import itertools
import math
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_native_arms")


def cross(x=0.0, y=0.0):
    return (
        ((x - 7, y), (x - 1, y)),
        ((x + 5, y), (x + 0.25, y)),
        ((x, y - 6), (x, y - 0.5)),
        ((x, y + 9), (x, y + 2)),
    )


CENTER = (0.0, 0.0)


def anchors(wires):
    return tuple(line[0] for line in wires)


@pytest.mark.parametrize("direction", range(16))
def test_tip_identity_survives_every_direction_and_order(api, direction):
    offset = (12.0, -72.0)
    for order in itertools.permutations(range(4)):
        seq = tuple(
            cross(*offset)[i][::-1] if direction >> i & 1 else cross(*offset)[i] for i in order
        )
        result, (match,) = api._evaluate(seq, anchors(cross(*offset)), (offset,))
        assert result["status"] == "candidate"
        assert match.center == offset
        assert match.heads == tuple((order.index(i), 1 ^ (direction >> i & 1)) for i in range(4))
        assert result["review_only"] and result["marker_identity_unique"]
        assert not result["write_authorized"] and not result["engineering_verified"]
        assert not result["physical_continuity_verified"]


@pytest.mark.parametrize("angle", range(4))
def test_translated_mirrored_scaled(api, angle):
    def point(p):
        x, y = p
        for _ in range(angle):
            x, y = -y, x
        return 14.0 - 3 * x, 5.0 + 3 * y

    wires = tuple(tuple(map(point, p)) for p in cross())
    report, (site,) = api._evaluate(wires, anchors(wires), (point(CENTER),) * 2)
    assert report["status"] == "candidate" and site.center == point(CENTER)
    assert report["center_records"] == 2 and not report["marker_identity_unique"]


@pytest.mark.parametrize("tip", [CENTER, (-1.0, 0.0), (0.0, 2.0), (0.0, -0.25), (0.2, 1e-9)])
def test_existing_device_contact_invalidates_marked_site(api, tip):
    result, sites = api._evaluate(cross(), (*anchors(cross()), tip, tip), (CENTER,))
    assert result["unobstructed"] == result["device_contacts"] == 1
    assert result["status"] == "no_candidate" and not sites


@pytest.mark.parametrize(
    "line",
    [
        ((-0.2, -1.0), (-0.2, 1.0)),
        ((-2.0, 1.0), (1.0, -0.5)),
        ((-0.75, 0.0), (-0.6, 1.0)),
        ((0.0, 1.0), (0.5, 1.0)),
        ((-2.0, -2.0), (2.0, 2.0)),
        ((-1.0, 0.0), (-2.0, 0.25)),
        ((-0.5, -1e-15), (-0.75, 1e-15)),
    ],
)
def test_extension_cannot_touch_another_line(api, line):
    report, sites = api._evaluate((*cross(), line), anchors(cross()), (CENTER,))
    assert not sites and not report["unobstructed"]


@pytest.mark.parametrize("mark", [(0.0, math.ulp(0.0)), (0.0, 1.0), (-0.5, 1e-10), (3.0, 4.0)])
def test_nearby_mark_cannot_supply_the_center(api, mark):
    report, sites = api._evaluate(cross(), anchors(cross()), (mark,))
    assert not sites and report["missing_centers"] == 1
    if mark != (3.0, 4.0):
        report, sites = api._evaluate(cross(), anchors(cross()), (CENTER, mark))
        assert not sites and report["conflicting_centers"] == 1


@pytest.mark.parametrize("bit", range(4))
def test_one_already_joined_end_rejects_full_gap(api, bit):
    lines = list(cross())
    lines[bit] = (lines[bit][0], CENTER)
    result, sites = api._evaluate(tuple(lines), (), (CENTER,))
    assert result["status"] == "no_candidate" and not sites


def test_two_unobstructed_sites_need_independent_device_evidence(api):
    other = (20.0, 30.0)
    wires = (*cross(), *cross(*other))
    report, sites = api._evaluate(wires, anchors(wires), (CENTER, other))
    assert len(sites) == 2 and report["status"] == "ambiguous"
    assert report["center_records"] is None and not report["marker_identity_unique"]
    no_dot, _ = api._evaluate(wires, anchors(wires), (CENTER,))
    assert no_dot["status"] == "ambiguous"
    assert no_dot["missing_centers"] == 1 and not no_dot["marker_identity_unique"]
    occupied = anchors(wires) + tuple(line[1] for line in cross(*other))
    report, (site,) = api._evaluate(wires, occupied, (CENTER, other))
    assert site.center == CENTER and report["device_contacts"] == 1
    assert report["status"] == "candidate"


@pytest.mark.parametrize("bad", [False, True, None, "1.0", 1, math.inf, math.nan, 1e8, {}, (1, 1)])
def test_malformed_coordinates(api, bad):
    with pytest.raises(ValueError):
        api._sites((*cross(), ((bad, 1.0), (3.0, 5.0))))
    for args in ((((bad, 0.0),), ()), ((), ((bad, 0.0),))):
        with pytest.raises(ValueError):
            api._evaluate(cross(), *args)


def test_bounds_and_repeated_geometry(api):
    for wires in (
        cross()[:3],
        cross() * 513,
        (*cross(), cross()[0][::-1]),
        (*cross(), (CENTER, CENTER)),
    ):
        with pytest.raises(ValueError):
            api._sites(wires)
    for args in (((CENTER,) * 16385, ()), ((), (CENTER,) * 2049)):
        with pytest.raises(ValueError):
            api._evaluate(cross(), *args)


def test_limit_unusable_product_of_spans(api):
    lines = []
    for i in range(12):
        a = float(i)
        lines.extend(
            (
                ((-8.0, a), (-2.0, a)),
                ((32.0, a), (25.0, a)),
                ((a, -8.0), (a, -2.0)),
                ((a, 32.0), (a, 25.0)),
            )
        )
    with pytest.raises(ValueError):
        api._sites(tuple(lines))


def test_public_summary_does_not_expose_identifiers(api, monkeypatch):
    value = SimpleNamespace(
        extract=lambda b, *, native_sha256: (cross(), anchors(cross()), (CENTER,))
    )
    monkeypatch.setitem(sys.modules, "eagle_native_contacts", value)
    result = api.inspect(b"local", native_sha256="digest")
    assert set(result) == {
        "status",
        "wires",
        "intersections",
        "unobstructed",
        "device_contacts",
        "unsupported_components",
        "missing_centers",
        "conflicting_centers",
        "candidates",
        "center_records",
        "marker_identity_unique",
        "review_only",
        "engineering_verified",
        "write_authorized",
        "physical_continuity_verified",
    }
    assert all(type(x) in (bool, int, str) for x in result.values())

    def fail(*a, **kw):
        raise RuntimeError("source details")

    value.extract = fail
    with pytest.raises(ValueError, match="^unverified native four-arm review$"):
        api.inspect(b"local", native_sha256="invalid")


@pytest.mark.parametrize("reverse", [True, False])
def test_stray_collinear_fragment_is_not_an_arm(api, reverse):
    fragment = ((-0.25, 0.0), (-0.6, 0.0))
    line = fragment[::-1] if reverse else fragment
    result, sites = api._evaluate((*cross(), line), anchors(cross()), (CENTER,))
    assert not sites and result["unsupported_components"] == 1
    assert result["unobstructed"] == 1


@pytest.mark.parametrize("side", range(4))
def test_branch_must_have_an_independent_outer_contact(api, side):
    ends = anchors(cross())
    result, sites = api._evaluate(cross(), ends[:side] + ends[side + 1 :], (CENTER,))
    assert result["unsupported_components"] == 1 and not sites


def test_secondary_branch_support_and_rejoining_two_arms(api):
    first, second, *others = anchors(cross())
    p = (-7.0, -2.0)
    wires = (*cross(), (first, p), (first, (-7.0, 2.0)))
    ends = (p, second, *others)
    result, _ = api._evaluate(wires, ends, (CENTER,))
    assert result["status"] == "candidate"
    elbow = (5.0, -2.0)
    result, sites = api._evaluate((*wires, (p, elbow), (elbow, second)), ends, (CENTER,))
    assert result["status"] == "no_candidate" and not sites
