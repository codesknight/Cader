"""Original synthetic supply cross. No external files, CAD or corpus required."""

import importlib
from decimal import localcontext
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_supply_cross")


def _line(x, y, u, v):
    return f'<wire x1="{x}" y1="{y}" x2="{u}" y2="{v}" width="0.1524" layer="91"/>'


def _pair(*, reverse=False, clean=False, split=False):
    # The two tees each share a lead with the central junction. Five
    # separately placed devices are local. One is on a distant supply.
    devices = {
        "A": (-20, 0),
        "B": (-10, 10),
        "C": (20, 0),
        "D": (10, 10),
        "E": (0, -10),
        "Peer": (40, 0),
    }
    supply = {"Local": (0, 10), "Remote": (45, 5)}
    name = "HiddenRail"
    low, high = (0, 0) if clean else (-0.4, 0.4)
    body = [
        (-20, 0, -10, 0),
        (-10, 10, -10, 0),
        (-10, 0, low, 0),
        (high, 0, 10, 0),
        (10, 0, 20, 0),
        (10, 10, 10, 0),
        (0, -10, 0, low),
        (0, high, 0, 10),
    ]
    distant = [(40, 0, 45, 0), (45, 0, 45, 5)]
    if split:
        distant[:1] = [(40, 0, 42, 0), (42, 0, 45, 0)]
    parts = []
    instances = []
    elements = []
    contacts = []
    for i, (p, (x, y)) in enumerate((devices | supply).items()):
        kind = "Power" if p in supply else "K"
        parts.append(f'<part name="{p}" deviceset="{kind}" device="" library="L"/>')
        instances.append(f'<instance part="{p}" gate="G" x="{x}" y="{y}"/>')
        if p in devices:
            elements.append(
                f'<element name="{p}" library="L" package="K" value="" x="{10 * i}" y="0"/>'
            )
            contacts.append(f'<contactref element="{p}" pad="1"/>')
    groups = [
        (["A", "B", "C", "D", "E", "Local"], body, [(-10, 0), (0, 0), (10, 0)]),
        (["Peer", "Remote"], distant, []),
    ]
    nodes = []
    for refs, lines, dots in reversed(groups) if reverse else groups:
        nodes.append("<segment>")
        for p in refs:
            pin = name if p in supply else "P"
            nodes.append(f'<pinref part="{p}" gate="G" pin="{pin}"/>')
        for x, y in dots:
            nodes.append(f'<junction x="{x}" y="{y}"/>')
        if reverse:
            lines = [(u, v, x, y) for x, y, u, v in reversed(lines)]
        nodes.extend(_line(*pts) for pts in lines)
        nodes.append("</segment>")
    lib = """<libraries><library name="L"><packages><package name="K">
<smd name="1" layer="1" dx="1" dy="1" x="0" y="0"/>
</package></packages>"""
    sch = f"""<eagle><drawing><schematic>{lib}
<symbols><symbol name="K"><pin name="P" x="0" y="0"/></symbol>
<symbol name="Power"><pin name="{name}" x="0" y="0" direction="sup"/></symbol></symbols>
<devicesets><deviceset name="K"><gates><gate name="G" symbol="K"/></gates>
<devices><device name="" package="K"><connects><connect gate="G" pin="P" pad="1"/>
</connects></device></devices></deviceset>
<deviceset name="Power"><gates><gate name="G" symbol="Power"/></gates>
<devices><device name=""/></devices></deviceset></devicesets></library></libraries>
<parts>{"".join(parts)}</parts><sheets><sheet><instances>{"".join(instances)}</instances>
<nets><net name="{name}">{chr(10).join(nodes)}</net></nets></sheet></sheets>
</schematic></drawing></eagle>"""
    board = f"""<eagle><drawing><board>{lib}</library></libraries>
<elements>{"".join(elements)}</elements><signals><signal name="{name}">
{"".join(contacts)}</signal></signals></board></drawing></eagle>"""
    return sch.encode(), board.encode()


def _expected():
    return {
        "status": "bounded_candidate_only",
        "free_tips": 4,
        "secondary_forks": 2,
        "local_pads": 5,
        "remote_pads": 1,
        "remote_edges": 2,
        "missing_local": 8,
        "missing_including_remote": 13,
        "subsets": 16,
        "local_complete": 2,
        "all_complete": 1,
        "partitions": 15,
        "local_partition_solutions": 2,
        "network_partition_solutions": 1,
        "review_only": True,
        "write_authorized": False,
        "engineering_verified": False,
    }


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("split", [False, True])
def test_counts_without_board_file_or_patch(api, monkeypatch, reverse, split):
    data, _ = _pair(reverse=reverse, split=split)

    def forbidden(*args, **kwargs):
        raise AssertionError("unexpected reference, file or edit dependency")

    monkeypatch.setattr(api.sheet, "patch", forbidden)
    monkeypatch.setattr(api.sheet, "repair", forbidden)
    monkeypatch.setattr(api.boards, "_inventory", forbidden)
    monkeypatch.setattr(Path, "read_bytes", forbidden)
    with localcontext() as ctx:
        ctx.prec = 2
        assert api.inspect(data) == {**_expected(), "remote_edges": 2 + int(split)}


def _inverse():
    return {
        2: ("x2", "-0.4", "0"),
        3: ("x1", "0.4", "0"),
        6: ("y2", "-0.4", "0"),
        7: ("y1", "0.4", "0"),
    }


def test_all_partial_masks_and_old_refusal(api):
    data, _ = _pair()
    dev, pads = api.boards.predict(data)
    assert api.inspect(data) == _expected()
    with pytest.raises(ValueError, match="unverified four-arm contact"):
        api.sheet.repair(data, dev, pads, api.sheet.D("0.6"))
    local, full = [], []
    for mask in range(16):
        edits = {k: v for j, (k, v) in enumerate(_inverse().items()) if mask & (1 << j)}
        variant = api.sheet.patch(data, edits)
        proof = api.sheet.inspect_sheet(variant, dev, pads)[0]
        if all("Peer" in {p[0] for p in pair} for pair in proof["missing"]):
            local.append(mask)
        if not proof["missing"]:
            full.append(mask)
        if mask:
            with pytest.raises(ValueError, match="^unverified supply cross$"):
                api.inspect(variant)
    assert local == [7, 15] and full == [15]


_DOTS = [f'<junction x="{x}" y="0"/>'.encode() for x in (-10, 0, 10)]
_ALIASES = [(dot, extra) for dot in _DOTS for extra in (b"", dot + dot)]
for _owner, _x, _y in (("Local", 0, 10), ("Remote", 45, 5)):
    _pin = f'<pinref part="{_owner}" gate="G" pin="HiddenRail"/>'.encode()
    _ALIASES.append((_pin, _pin + f'<label x="{_x}" y="{_y}" layer="95" size="1"/>'.encode()))
_ALIASES.append((b'<pinref part="Remote" gate="G" pin="HiddenRail"/>', b""))


@pytest.mark.parametrize(("old", "changed"), _ALIASES)
def test_nine_aliases_hidden_by_pair_counts_and_lands(api, old, changed):
    import eagle_lands as lands

    data, board = _pair()
    assert data.count(old) == 1
    wrong = data.replace(old, changed)
    with pytest.raises(ValueError, match="^unverified supply cross$"):
        api.inspect(wrong)
    # External oracle only, after refusal. Pair and fault tests can all pass.
    dev, pads = api.boards.predict(data)
    before = api.sheet.inspect_sheet(wrong, dev, pads)[0]
    assert before["missing"] == api.sheet.inspect_sheet(data, dev, pads)[0]["missing"]
    forced = api.sheet.patch(wrong, _inverse())
    proof = api.sheet.inspect_sheet(forced, dev, pads)[0]
    assert proof["matched_pairs"] == 15 and not any(
        proof[k] for k in ("faults", "missing", "unexpected")
    )
    assert lands.audit(forced, board)["status"] == "matched"


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (b'x2="-0.4"', b'x2="-0.9"'),
        (b'y1="0.4"', b'y1="0.3" x3="0"'),
        (b'x1="40"', b'x1="39"'),
        (b'x1="45" y1="0"', b'x1="45" y1="0.2"'),
        (b'direction="sup"', b'direction="in"'),
        (b'pin="P" pad="1"', b'pin="P" pad="9"'),
        (b'pin="P" pad="1"', b'pin="P" pad="1 2"'),
        (b'layer="1" dx="1"', b'layer="1" dx="0"'),
        (b'width="0.1524"', b'width="NaN"'),
        (b'width="0.1524"', b'width="0.1524" curve="1"'),
        (b'<junction x="-10"', b'<junction a="confidential" x="-10"'),
        (b'<instance part="A"', b'<instance part="A" gate="G" x="5" y="8"/><instance part="A"'),
        (b"</nets>", b'<net name="hiddenrail"><segment/></net></nets>'),
        (b"</segment>", b'<junction x="0" y="0"/></segment>'),
        (b"</sheet>", b'<label x="1" y="2"/></sheet>'),
        (b"</sheets>", b"<sheet/></sheets>"),
        (b"</sheet>", b"<busses><bus/></busses></sheet>"),
        (b"</parts>", b'<part name="Extra" deviceset="Power" device="" library="L"/></parts>'),
        (b"</segment>", b'<wire x1="7" x2="7" y1="-2" y2="2" layer="91" width="0.1"/></segment>'),
    ],
)
def test_refuse_missing_and_unsupported_evidence(api, old, new):
    data, _ = _pair()
    assert old in data
    with pytest.raises(ValueError, match="^unverified supply cross$"):
        api.inspect(data.replace(old, new, 1))


@pytest.mark.parametrize(
    "data",
    [
        None,
        b"",
        b"\x00",
        bytearray(b"not immutable"),
        "invalid.xml",
        b"<eagle/>",
        b'<!DOCTYPE eagle [<!ENTITY hidden "secret">]><eagle>&hidden;</eagle>',
        b"<eagle><drawing>\xff</drawing></eagle>",
        b"z" * (2**21),
    ],
)
def test_no_partial_or_sensitive_error(api, data):
    with pytest.raises(ValueError, match="^unverified supply cross$"):
        api.inspect(data)


def test_unreferenced_supply_and_crossing_foreign_wire(api):
    data, _ = _pair()
    hidden = data.replace(
        b"</parts>", b'<part name="Extra" deviceset="Power" device="" library="L"/></parts>'
    ).replace(b"</instances>", b'<instance part="Extra" gate="G" x="80" y="90"/></instances>')
    # Neither a second unused supply symbol nor an unrelated two-terminal
    # circuit crossing a branch may supply corroborating contact evidence.
    other = (
        data.replace(
            b"</parts>",
            b'<part name="U" deviceset="K" device="" library="L"/>'
            b'<part name="V" deviceset="K" device="" library="L"/></parts>',
        )
        .replace(
            b"</instances>",
            b'<instance part="U" gate="G" x="-15" y="-5"/>'
            b'<instance part="V" gate="G" x="-15" y="5"/></instances>',
        )
        .replace(
            b"</nets>",
            b'<net name="Other"><segment><pinref part="U" gate="G" pin="P"/>'
            b'<pinref part="V" gate="G" pin="P"/>'
            + _line(-15, -5, -15, 5).encode()
            + b"</segment></net></nets>",
        )
    )
    for example in (hidden, other):
        assert (
            len(api.sheet.inspect_sheet(example, *api.boards.predict(example))[0]["missing"]) == 13
        )
        with pytest.raises(ValueError, match="^unverified supply cross$"):
            api.inspect(example)


def _fixture(api, monkeypatch, tmp_path):
    import eagle_switch as sw

    source, board = _pair(clean=True)
    bad, _ = _pair()
    damaged_pair = api.sheet.patch(
        source,
        {
            0: ("x2", "-10", "-10.4"),
            1: ("y2", "0", "0.4"),
            2: ("x1", "-10", "-9.6"),
            3: ("x2", "10", "9.6"),
            4: ("x1", "10", "10.4"),
            5: ("y2", "0", "0.4"),
        },
    )
    stem = tmp_path / sw.NAME
    stem.parent.mkdir()
    stem.with_suffix(".sch").write_bytes(source)
    stem.with_suffix(".brd").write_bytes(board)
    monkeypatch.setattr(sw, "INPUTS", (sw.sha(source), sw.sha(board)))
    monkeypatch.setattr(sw, "REFUSED", sw.sha(bad))
    monkeypatch.setattr(sw, "DAMAGE", sw.sha(damaged_pair))
    return stem


def test_post_reveal_witness_and_equivalent_representations(api, monkeypatch, tmp_path):
    stem = _fixture(api, monkeypatch, tmp_path)
    original = [stem.with_suffix(ext).read_bytes() for ext in (".sch", ".brd")]
    assert api.witness(tmp_path) == {
        **_expected(),
        "old_refusal": True,
        "exact_inverse": True,
        "matched_before": 2,
        "matched_after": 15,
        "paired_lands": True,
        "otherwise_hidden_failures": 9,
        "alternate_encodings": 16,
        "same_wire_count": 1,
        "exact_original": 1,
    }
    assert original == [stem.with_suffix(ext).read_bytes() for ext in (".sch", ".brd")]


@pytest.mark.parametrize(
    "fault", ["missing subset", "wrong subset", "missing controls", "false acceptance"]
)
def test_witness_requires_all_subsets_and_negative_controls(api, monkeypatch, tmp_path, fault):
    import eagle_supply_cross_checks as checks

    _fixture(api, monkeypatch, tmp_path)
    if fault == "missing controls":
        monkeypatch.setattr(checks, "_controls", lambda *_: ())
    elif fault == "false acceptance":
        monkeypatch.setattr(api, "inspect", lambda _: _expected())
    else:
        probe = api._probe

        def damaged(data):
            row = probe(data)
            masks = row[-1]
            if fault == "wrong subset":
                masks[7] = set()
            else:
                masks.pop()
            return row

        monkeypatch.setattr(api, "_probe", damaged)
    with pytest.raises(ValueError, match="^unverified supply cross witness$"):
        api.witness(tmp_path)


@pytest.mark.parametrize(
    "change", ["scheme", "board", "alternate", "refusal", "lands", "old planner"]
)
def test_fail_closed_on_different_receipts(api, tmp_path, monkeypatch, change):
    import eagle_switch as sw

    stem = _fixture(api, monkeypatch, tmp_path)
    if change in ("scheme", "board"):
        path = stem.with_suffix(".sch" if change == "scheme" else ".brd")
        path.write_bytes(path.read_bytes() + b" ")
    elif change in ("alternate", "refusal"):
        monkeypatch.setattr(sw, "DAMAGE" if change == "alternate" else "REFUSED", "0" * 64)
    elif change == "lands":
        path = stem.with_suffix(".brd")
        data = path.read_bytes().replace(b'dx="1"', b'dx="2"')
        path.write_bytes(data)
        monkeypatch.setattr(sw, "INPUTS", (sw.INPUTS[0], sw.sha(data)))
    else:
        monkeypatch.setattr(sw.sheet, "repair", lambda *_: None)
    with pytest.raises(ValueError, match="^unverified supply cross witness$"):
        api.witness(tmp_path)
