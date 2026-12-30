"""Synthetic conductor risks, independent of any grade, board or correction."""

import importlib
from decimal import Decimal, localcontext
from itertools import product
from pathlib import Path

import pytest
from test_eagle_branch_candidate import local_only
from test_eagle_ground_probe import _forbidden


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_net_review")


def _wire(a, b):
    return f'<wire x1="{a[0]}" y1="{a[1]}" x2="{b[0]}" y2="{b[1]}" width="0.1" layer="91"/>'


def _make(items, *, reversed_order=False):
    raw = local_only(tee=False).decode()
    names, placed, nets = [], [], []
    for k, (name, a, b, ports) in enumerate(items):
        refs = []
        for i in ports:
            ident = f"Z{k}_{i}"
            x, y = (a, b)[i]
            names.append(f'<part name="{ident}" library="L" deviceset="Package" device=""/>')
            placed.append(f'<instance part="{ident}" gate="g" x="{x}" y="{y}"/>')
            refs.append(f'<pinref part="{ident}" gate="g" pin="P"/>')
        line = _wire(b, a) if reversed_order else _wire(a, b)
        nets.append(f'<net name="{name}"><segment>{"".join(refs)}{line}</segment></net>')
    if reversed_order:
        nets.reverse()
    for tag, rows in (("parts", names), ("instances", placed), ("nets", nets)):
        raw = raw.replace(f"</{tag}>", "".join(rows) + f"</{tag}>")
    return raw.encode()


def _pair(**opts):
    return _make([("X", (100, 23), (109, 23), (1,)), ("Y", (105, 23), (115, 23), (0,))], **opts)


@pytest.mark.parametrize("dx,dy", [(1, 0), (0, 1), (3, 7), (-2, 3)])
@pytest.mark.parametrize("side", [(), (0,), (1,), (0, 1)])
@pytest.mark.parametrize("reverse", [True, False])
def test_reciprocal_terminals(api, monkeypatch, dx, dy, side, reverse):
    def pt(k):
        return 100 + k * dx, 110 + k * dy

    raw = _make(
        [
            ("X", pt(0), pt(3), (1,) if 0 in side else ()),
            ("Y", pt(2), pt(5), (0,) if 1 in side else ()),
        ],
        reversed_order=reverse,
    )
    for n in ("patch", "plan", "repair", "combine", "segment_edits"):
        monkeypatch.setattr(api.sheet, n, _forbidden)
    monkeypatch.setattr(api.boards, "_inventory", _forbidden)
    monkeypatch.setattr(api.boards, "reference", _forbidden)
    monkeypatch.setattr(Path, "read_bytes", _forbidden)
    with localcontext() as context:
        context.prec = 2
        assert api.inspect(raw) == {
            "wires": 6,
            "overlapping_pairs": 1,
            "two_sided_pairs": int(len(side) == 2),
            "one_sided_pairs": int(len(side) == 1),
            "unwitnessed_pairs": int(not side),
            "bare_spans_between_nets": 0,
            "review_only": True,
            "board_verified": False,
            "physical_continuity_verified": False,
            "engineering_verified": False,
            "repair_authorized": False,
            "write_authorized": False,
        }


@pytest.mark.parametrize(
    "a,b,expected",
    [
        ((109, 23), (115, 23), 0),
        ((102, 21), (102, 25), 0),
        ((103, 23), (103, 30), 0),
        ((103, 23), (108, "23.000000001"), 0),
        ((104, "23.000000001"), (116, "23.000000001"), 0),
        ((100, 23), (109, 23), 1),
        ((109, 23), (100, 23), 1),
        ((102, 23), (106, 23), 1),
        (("108.999999999", 23), (115, 23), 1),
    ],
)
def test_positive_length_only(api, a, b, expected):
    raw = _make([("X", (100, 23), (109, 23), ()), ("Y", a, b, ())])
    report = api.inspect(raw)
    assert report["overlapping_pairs"] == report["unwitnessed_pairs"] == expected


def test_same_net_and_containment(api):
    raw = _make([("X", (101, 23), (108, 23), (0, 1)), ("Y", (100, 23), (109, 23), ())])
    assert api.inspect(raw)["one_sided_pairs"] == 1
    raw = raw.replace(b'</net><net name="Y">', b"")
    assert api.inspect(raw)["overlapping_pairs"] == 0


@pytest.mark.parametrize(
    "variant", ["bare", "dot", "label", "foreign", "extra", "pin", "same_net", "peer_segment"]
)
def test_independent_bare_span(api, variant):
    x, y, a, b = (100, 30), (108, 30), (100, 35), (114, 30)
    rows = [("X", a, x, ()), ("Y", y, b, ()), ("Z", x, y, (0,) if variant == "pin" else ())]
    if variant == "extra":
        rows.append(("W", x, (98, 40), ()))
    if variant == "foreign":
        rows.append(("W", (95, 30), (103, 30), ()))
    raw = _make(rows)
    if variant == "same_net":
        raw = raw.replace(b'</net><net name="Y">', b"")
    if variant == "peer_segment":
        raw = raw.replace(
            b'<net name="Z">', b'<net name="Z"><segment><label x="42" y="48"/></segment>'
        )
    if variant in {"dot", "label"}:
        tag = b"junction" if variant == "dot" else b"label"
        raw = raw.replace(
            b'<net name="X"><segment>', b'<net name="X"><segment><' + tag + b' x="100" y="30"/>'
        )
    assert api.inspect(raw)["bare_spans_between_nets"] == int(variant == "bare")


def test_multiplicity_or_stack_not_unique(api):
    raw = (
        _pair()
        .replace(b'pad="1"', b'pad="1 2"')
        .replace(b"</package>", b'<smd name="2" layer="1" x="2" y="0" dx="1" dy="1"/></package>')
    )
    assert api.inspect(raw)["unwitnessed_pairs"] == 1
    stacked = _pair().replace(b'x="18" y="0"', b'x="105" y="23"')
    assert api.inspect(stacked)["one_sided_pairs"] == 1


@pytest.mark.parametrize(
    "bad", [b"", b"<!DOCTYPE fake>", None, object(), 2, bytearray(_pair()), b"x" * (2**21)]
)
def test_bad_inputs(api, bad):
    with pytest.raises(ValueError, match="^unverified cross-net review$"):
        api.inspect(bad)


@pytest.mark.parametrize(
    "old,new",
    [
        (b'name="Y"', b'name="x"'),
        (b'name="Y"', b'name="Y "'),
        (b'x1="100"', b'x1="109"'),
        (b'y1="23"', b'y1="NaN"'),
        (b'x2="109"', b'x2="1e5"'),
        (b'layer="91"', b'layer="92"'),
        (b'y2="23"', b'y2="23" curve="1"'),
        (b'pin="P"', b'pin="other"'),
    ],
)
def test_bad_structure(api, old, new):
    raw = _pair()
    assert old in raw
    with pytest.raises(ValueError, match="^unverified cross-net review$"):
        api.inspect(raw.replace(old, new))


def test_limit_includes_same_net(api):
    # 362 choose 2 + 20 choose 2 + 5 = 65,536.
    data = [((0, y), (1, y)) for y, n in enumerate([362, 20, 2, 2, 2, 2, 2, 2]) for _ in range(n)]
    nets = ["X"] * len(data)
    assert api._overlaps(data[:-2], nets, {}) == {}
    with pytest.raises(ValueError, match="overlap budget"):
        api._overlaps(data, nets, {})


def test_exhaustive_lattice_against_projection(api):
    pts = list(product(map(Decimal, range(3)), repeat=2))
    lines = [(a, b) for a, b in product(pts, repeat=2) if a != b]
    nets = [i % 3 for i in range(len(lines))]
    expected = 0
    for i, (a, b) in enumerate(lines):
        for j, (c, d) in enumerate(lines[:i]):
            if nets[i] == nets[j] or any(api.sheet.orientation(a, b, p) for p in (c, d)):
                continue
            axis = int(a[0] == b[0])
            lo, hi = sorted((a[axis], b[axis]))
            other, end = sorted((c[axis], d[axis]))
            expected += max(lo, other) < min(hi, end)
    assert api._overlaps(lines, nets, {k: set() for k in range(len(lines))}) == {0: expected}


def test_no_remote_supply_walk(api, monkeypatch):
    monkeypatch.setattr(api.sheet, "supply_witnesses", _forbidden)
    assert api.inspect(_pair())["two_sided_pairs"] == 1
    original = api.boards.predict

    def wrong(raw):
        devices, pads = original(raw)
        pads[next(iter(pads))] = "OTHER"
        return devices, pads

    monkeypatch.setattr(api.boards, "predict", wrong)
    with pytest.raises(ValueError, match="unverified cross-net review"):
        api.inspect(_pair())


@pytest.mark.parametrize(
    "old,new",
    [
        (b"<packages>", b"<packages_ignored>"),
        (b'package="Q"', b'package="NO"'),
        (b' package="Q"', b""),
        (b'<smd name="1"', b'<smd name="2"'),
        (b"</package>", b'<pad name="1" x="2" y="3" drill="1"/></package>'),
        (b"</connects>", b'<connect gate="other" pin="P" pad="1"/></connects>'),
        (b'<pin name="P"', b'<pin direction="sup" name="P"'),
    ],
)
def test_false_physical_witness(api, old, new):
    raw = (
        _pair()
        .replace(old, new)
        .replace(b"</packages>", b"</packages_ignored>" if b"ignored" in new else b"</packages>")
    )
    with pytest.raises(ValueError, match="^unverified cross-net review$"):
        api.inspect(raw)


@pytest.mark.parametrize("variant", ["back", "through_tip", "inside", "interior_label", "cross"])
def test_bare_span_protected_interior(api, variant):
    raw = _make(
        [
            ("X", (100, 30), (104, 30) if variant == "back" else (100, 33), ()),
            ("Y", (108, 30), (116, 30), ()),
            ("Z", (100, 30), (108, 30), ()),
            (
                "W",
                (104, 28),
                {"inside": (104, 30), "through_tip": (96, 32)}.get(variant, (104, 32)),
                (),
            ),
        ]
    )
    if variant == "interior_label":
        raw = raw.replace(
            b'<net name="W"><segment>', b'<net name="W"><segment><label x="104" y="30"/>'
        )
    assert api.inspect(raw)["bare_spans_between_nets"] == int(variant == "cross")


def test_bare_span_budget(api):
    wires = [((0, y), (2, y)) for y in range(400)]
    segs = [(n, [n], {}, {}, {}) for n in range(len(wires))]
    assert api._floating(wires, list(range(len(wires))), segs, set()) == 0
    wires = [((x, y), (x + 1, y)) for y in range(128) for x in range(3)]
    segs = [(n, [n], {}, {}, {}) for n in range(len(wires))]
    with pytest.raises(ValueError, match="span budget"):
        api._floating(wires, list(range(len(wires))), segs, {(6, k) for k in range(2049)})


@pytest.mark.parametrize("direction", ["sup ", "SUP", "SuP", "", "unknown"])
def test_directions(api, direction):
    raw = _pair().replace(b'<pin name="P"', f'<pin direction="{direction}" name="P"'.encode())
    with pytest.raises(ValueError, match="^unverified cross-net review$"):
        api.inspect(raw)


@pytest.mark.parametrize(
    "bad",
    [
        '<smd name="1"/>',
        '<smd name="1" x="0" y="0" layer="95" dx="1" dy="1"/>',
        '<smd name="1" x="0" y="0" layer="16" dx="1" dy="-1"/>',
        '<smd name="1" x="0" y="0" layer="1" dx="0" dy="1"/>',
        '<pad name="1"/>',
        '<pad name="1" x="0" y="0" drill="-1"/>',
        '<pad name="1" x="0" y="0" drill="1" diameter="0.5"/>',
        '<pad name="1" x="0" y="0" drill="1" diameter="1"/>',
    ],
)
def test_invalid_package_geometry(api, bad):
    raw = _pair().replace(b'<smd name="1" layer="1" x="0" y="0" dx="1" dy="1"/>', bad.encode())
    with pytest.raises(ValueError, match="^unverified cross-net review$"):
        api.inspect(raw)


def test_power_inputs_and_plated_pads(api):
    raw = _pair().replace(
        b'<smd name="1" layer="1" x="0" y="0" dx="1" dy="1"/>',
        b'<pad name="1" x="0" y="0" drill="0.4" diameter="1"/>',
    )
    raw = raw.replace(b'<pin name="P"', b'<pin direction="pwr" name="P"')
    assert api.inspect(raw)["two_sided_pairs"] == 1
