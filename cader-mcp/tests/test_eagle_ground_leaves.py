"""Synthetic post-reveal controls, independent of the registered project."""

import importlib
from decimal import localcontext
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_ground_leaves")


def _pair(*, reverse=False, split=False):
    pads = {"A": (-20, 0), "B": (-10, 10), "C": (10, 0), "D": (0, -10), "E": (30, 0), "F": (30, 8)}
    supplies = {"S": (0, 10), "T": (40, 0), "U": (40, 8)}
    groups = [
        (
            "ABCDS",
            [
                (-20, 0, -10, 0),
                (-10, 10, -10, 0),
                (-10, 0, -0.4, 0),
                (0.4, 0, 10, 0),
                (0, -10, 0, -0.4),
                (0, 0.4, 0, 10),
            ],
        ),
        ("ET", [(30, 0, 40, 0)]),
        ("FU", [(30, 8, 35, 8), (35, 8, 40, 8)] if split else [(30, 8, 40, 8)]),
    ]
    segments = []
    for keys, edges in groups:
        pins = "".join(
            f'<pinref part="{k}" gate="G" pin="{"P" if k in pads else "RailX"}"/>' for k in keys
        )
        marks = '<junction x="-10" y="0"/><junction x="0" y="0"/>' if "S" in keys else ""
        if reverse:
            edges = [(u, v, x, y) for x, y, u, v in reversed(edges)]
        wires = "\n".join(
            f'<wire x1="{x}" y1="{y}" x2="{u}" y2="{v}" width="0.1" layer="91"/>'
            for x, y, u, v in edges
        )
        segments.append(f"<segment>{pins}{marks}\n{wires}\n</segment>")
    if reverse:
        segments.reverse()
    parts, instances, elements, contacts = [], [], [], []
    for index, (k, (x, y)) in enumerate((pads | supplies).items()):
        model = "K" if k in pads else "Power"
        parts.append(f'<part name="{k}" library="L" deviceset="{model}" device=""/>')
        instances.append(f'<instance part="{k}" gate="G" x="{x}" y="{y}"/>')
        if k in pads:
            elements.append(
                f'<element name="{k}" library="L" package="K" x="{index * 3}" y="1" value=""/>'
            )
            contacts.append(f'<contactref element="{k}" pad="1"/>')
    library = """<libraries><library name="L"><packages><package name="K">
<smd name="1" x="0" y="0" layer="1" dx="1" dy="1"/></package></packages>"""
    sch = f"""<eagle><drawing><schematic>{library}
<symbols><symbol name="K"><pin name="P" x="0" y="0"/></symbol>
<symbol name="Power"><pin name="RailX" x="0" y="0" direction="sup"/></symbol></symbols>
<devicesets><deviceset name="K"><gates><gate name="G" symbol="K"/></gates>
<devices><device name="" package="K"><connects><connect gate="G" pin="P" pad="1"/>
</connects></device></devices></deviceset>
<deviceset name="Power"><gates><gate name="G" symbol="Power"/></gates>
<devices><device name=""/></devices></deviceset></devicesets></library></libraries>
<parts>{"".join(parts)}</parts><sheets><sheet><instances>{"".join(instances)}</instances>
<nets><net name="RailX">{chr(10).join(segments)}</net></nets></sheet></sheets>
</schematic></drawing></eagle>"""
    outlines = "".join(
        f'<polygon layer="{n}" width="0.2"><vertex x="0" y="0"/><vertex x="18" y="0"/>'
        '<vertex x="18" y="10"/><vertex x="0" y="10"/></polygon>'
        for n in [1, 16]
    )
    board = f"""<eagle><drawing><board>{library}</library></libraries>
<elements>{"".join(elements)}</elements><signals><signal name="RailX">
{"".join(contacts)}<via x="5" y="4" drill="0.5" extent="1-16"/>{outlines}
</signal></signals></board></drawing></eagle>"""
    return sch.encode(), board.encode()


@pytest.mark.parametrize("reverse", [True, False])
@pytest.mark.parametrize("split", [True, False])
def test_logical_witnesses_only(api, monkeypatch, reverse, split):
    data, pcb = _pair(reverse=reverse, split=split)

    def forbidden(*_args, **_kwargs):
        raise AssertionError("must not read files or alter the schematic")

    monkeypatch.setattr(Path, "read_bytes", forbidden)
    monkeypatch.setattr(api.sheet, "combine", forbidden)
    monkeypatch.setattr(api.sheet, "plan", forbidden)
    monkeypatch.setattr(api.sheet, "patch", forbidden)
    monkeypatch.setattr(api.sheet, "repair", forbidden)
    leaves = 1 if split else 2
    with localcontext() as ctx:
        ctx.prec = 2
        assert api.inspect(data, pcb) == {
            "local_pads": 4,
            "remote_pads": 2,
            "supply_segments": 3,
            "single_wire_leaves": leaves,
            "leaf_devices": leaves,
            "matched_lands": 4 + leaves,
            "missing_local": 5,
            "missing_network": 13,
            "missing_with_leaves": 5 + 4 * leaves,
            "missing_leaves_if_supply_omitted": 4 * leaves,
            "subsets": 16,
            "local_complete": 2,
            "with_leaves_complete": 1,
            "partitions": 15,
            "local_partition_solutions": 2,
            "leaf_partition_solutions": 1,
            "board_contacts": 6,
            "board_tracks": 0,
            "board_vias": 1,
            "board_polygons": 2,
            "physical_continuity_verified": False,
            "pour_verified": False,
            "engineering_verified": False,
            "write_authorized": False,
            "review_only": True,
        }


def _refused(api, data, board):
    with pytest.raises(ValueError, match="^unverified ground leaves$"):
        api.inspect(data, board)


def test_same_missing_count_cannot_substitute_different_pairs(api, monkeypatch):
    data, board = _pair()
    original = api.sheet.inspect_sheet

    def duplicate(*args):
        snapshot = original(*args)
        missing = snapshot[0]["missing"]
        missing[-1] = missing[0]
        return snapshot

    monkeypatch.setattr(api.sheet, "inspect_sheet", duplicate)
    _refused(api, data, board)


def test_valid_board_record_counts_are_observations_not_version_attestation(api):
    data, board = _pair()
    observed = api.inspect(data, board)
    extra = b'<via x="8" y="5" drill="0.5" extent="1-16"/>'
    changed = board.replace(b"</signal>", extra + b"</signal>")
    assert api.inspect(data, changed) == {**observed, "board_vias": 2}


def test_independent_sixteen_mask_readback_and_all_partial_rejections(api):
    data, board = _pair()
    changes = [
        (2, ("x2", "-0.4", "0")),
        (3, ("x1", "0.4", "0")),
        (4, ("y2", "-0.4", "0")),
        (5, ("y1", "0.4", "0")),
    ]
    local, complete = [], []
    for mask in range(16):
        variant = api.sheet.patch(
            data, {k: v for i, (k, v) in enumerate(changes) if mask & (1 << i)}
        )
        proof = api.sheet.inspect_sheet(variant, *api.boards.predict(variant))[0]
        if not proof["missing"]:
            complete.append(mask)
        if all({a[0], b[0]} & {"E", "F"} for a, b in proof["missing"]):
            local.append(mask)
        if mask:
            _refused(api, variant, board)
    assert local == [7, 15] and complete == [15]


def test_schematic_alone_must_suffice_before_board_lookup(api, monkeypatch):
    data, board = _pair(split=True)
    old = b'<wire x1="30" y1="0" x2="40" y2="0" width="0.1" layer="91"/>'
    # Splitting the other remote wire preserves logical pairs but leaves no single-edge witness.
    changed = data.replace(
        old, old.replace(b'x2="40"', b'x2="35"') + old.replace(b'x1="30"', b'x1="35"')
    )
    assert data != changed

    def forbidden(*_args):
        raise AssertionError("premature board lookup")

    monkeypatch.setattr(api.tree, "_inputs", forbidden)
    _refused(api, changed, board)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (b'<junction x="0" y="0"/>', b""),
        (b'<junction x="-10" y="0"/>', b'<junction x="-10" y="0"/>' * 2),
        (b'x2="-0.4"', b'x2="-1.4"'),
        (b'x1="30"', b'x1="31"'),
        (b'direction="sup"', b'direction="in"'),
        (b'<pinref part="U" gate="G" pin="RailX"/>', b""),
        (b'<pinref part="T"', b'<label x="40" y="0" layer="95" size="1"/><pinref part="T"'),
        (b'<pinref part="S"', b'<label x="0" y="10" layer="95" size="1"/><pinref part="S"'),
        (b'<pinref part="E"', b'<junction x="30" y="0"/><pinref part="E"'),
        (b'pin="P" pad="1"', b'pin="P" pad="1 2"'),
        (b'dx="1"', b'dx="1" stop="no"'),
        (b"</nets>", b'<net name="railx"><segment/></net></nets>'),
        (b"</sheets>", b"<sheet/></sheets>"),
        (b"</sheet>", b"<busses><bus/></busses></sheet>"),
        (b'width="0.1"', b'width="NaN"'),
    ],
)
def test_disallow_incomplete_or_ambiguous_sources(api, old, new):
    data, board = _pair()
    assert old in data
    _refused(api, data.replace(old, new, 1), board)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (b'<contactref element="E" pad="1"/>', b""),
        (b'<contactref element="A" pad="1"/>', b'<contactref element="E" pad="1"/>'),
        (b'dx="1"', b'dx="2"'),
        (b'x="3" y="1"', b'x="0" y="1"'),
        (b'layer="16"', b'layer="1"'),
        (b'extent="1-16"', b'extent="2-16"'),
        (b"</signal>", b'<via x="5" y="4" drill="0.5" extent="1-16"/></signal>'),
        (b"</signal>", b'<wire x1="0" y1="0" x2="1" y2="0" width="0.1" layer="1"/></signal>'),
        (b"</signal>", b'<wire x1="0" y1="0" x2="1" y2="0" width="0" layer="19"/></signal>'),
        (b"</polygon>", b"<wire/></polygon>"),
        (b"</signals>", b'<signal name="railx"/></signals>'),
    ],
)
def test_board_contact_geometry_and_routing_evidence(api, old, new):
    data, board = _pair()
    assert old in board
    _refused(api, data, board.replace(old, new, 1))


@pytest.mark.parametrize(
    "bad",
    [
        None,
        "file.sch",
        b"",
        b"\xff",
        b'<!DOCTYPE eagle [<!ENTITY secret "hidden">]><eagle/>',
        b"z" * (2**21),
    ],
)
def test_no_path_external_entities_or_sensitive_errors(api, bad):
    data, board = _pair()
    _refused(api, bad, board)
    _refused(api, data, bad)
