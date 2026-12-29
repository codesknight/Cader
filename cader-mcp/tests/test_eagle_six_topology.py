"""Independent synthetic XML and in-memory DXF controls for six-terminal subsets."""

import importlib
from decimal import localcontext
from io import StringIO
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    pytest.importorskip("ezdxf")
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_six_topology")


def _xml(mask=0, *, reverse=False, split=False, foreign=((40, -5), (40, 5))):
    center, first = (0, 0), (10, 0)
    second = (-10, 0) if split else (20, 0)
    positions = [(-20, 0), (0, -10), (0, 10), (10, 10), (30, 0), (second[0], -10), *foreign]
    fixed = [second if split else positions[0], positions[1], first, (0, 6)]
    tips = [(-0.4, 0), (0, -0.4), (0.4, 0), (0, 0.4)]
    lines = [(p, center if mask & (1 << i) else tips[i]) for i, p in enumerate(fixed)]
    lines.extend([(first, positions[3]), (second, positions[5]), ((0, 6), positions[2])])
    if split:
        lines.extend([(second, positions[0]), (first, (15, 0)), ((15, 0), positions[4])])
    else:
        lines.extend([(first, (15, 0)), ((15, 0), second), (second, positions[4])])
    parts, instances = [], []
    for i, (x, y) in enumerate(positions):
        rot = ("R0", "R270", "MR90", "R90")[i % 4]
        parts.append(f'<part name="A{i}" library="L" deviceset="K" device=""/>')
        instances.append(f'<instance part="A{i}" gate="G" x="{x}" y="{y}" rot="{rot}"/>')

    def net(name, keys, edges, marks):
        rows = [f'<net name="{name}"><segment>']
        rows.extend(f'<pinref part="A{i}" gate="G" pin="P"/>' for i in keys)
        rows.extend(f'<junction x="{x}" y="{y}"/>' for x, y in marks)
        for a, b in edges:
            (x, y), (u, v) = (b, a) if reverse else (a, b)
            rows.append(f'<wire x1="{x}" y1="{y}" x2="{u}" y2="{v}" layer="91" width="0.1"/>')
        return "\n".join(rows + ["</segment></net>"])

    nets = [
        net("Tree", range(6), lines, [first, second, center]),
        net("Peer", [6, 7], [foreign], []),
    ]
    if reverse:
        nets.reverse()
    return f"""<eagle><drawing><schematic>
<libraries><library name="L"><packages><package name="K">
<smd name="1" x="0" y="0" layer="1" dx="1" dy="1"/></package></packages>
<symbols><symbol name="Body">
<pin name="P" x="0" y="0" length="short" visible="off"/></symbol></symbols>
<devicesets><deviceset name="K"><gates><gate name="G" symbol="Body"/></gates>
<devices><device name="" package="K"><connects><connect gate="G" pin="P" pad="1"/></connects>
</device></devices></deviceset></devicesets></library></libraries>
<parts>{"".join(parts)}</parts><sheets><sheet><instances>{"".join(instances)}</instances>
<nets>{"".join(nets)}</nets></sheet></sheets></schematic></drawing></eagle>""".encode()


def _example(api, raw, reopen=False):
    import ezdxf
    import walrus_cad as cad

    devices, pads = api.boards.predict(raw)
    doc, handles = cad._build_drawing(raw, devices, pads, flag_drawer=lambda *_: None)
    if reopen:
        out = StringIO()
        doc.write(out)
        out.seek(0)
        doc = ezdxf.read(out)
    return raw, devices, pads, doc, handles


def _reject(api, args, mask=0):
    with pytest.raises(ValueError, match="^unverified six-terminal topology$"):
        api.check(*args, mask)


@pytest.mark.parametrize("reverse", [True, False])
def test_all_sixteen_subsets_and_mask_identity(api, monkeypatch, reverse):
    def forbidden(*args, **kwargs):
        raise AssertionError("unexpected edit, planning or file dependency")

    for name in ("patch", "repair", "plan", "combine"):
        monkeypatch.setattr(api.sheet, name, forbidden)
    observed = []
    for mask in range(16):
        args = _example(api, _xml(mask, reverse=reverse), reopen=reverse)
        with localcontext() as ctx:
            ctx.prec = 2
            observed.append(api.check(*args, mask))
        _reject(api, args, mask ^ 1)
    assert observed == [12, 12, 12, 11, 12, 9, 9, 5, 12, 11, 11, 9, 9, 5, 5, 0]


@pytest.mark.parametrize("bad", [-1, 16, 1.0, True, False, None, "0"])
def test_subset_is_an_integer_bitmask(api, bad):
    _reject(api, _example(api, _xml()), bad)


@pytest.mark.parametrize(
    "fault",
    [
        "wrong_tip",
        "foreign_wire",
        "reverse",
        "height",
        "owner",
        "alias",
        "extra",
        "hidden",
        "paper",
        "nonline",
        "thickness",
        "normal",
        "missing_handle",
        "reorder",
        "duplicate",
        "mark_move",
        "mark_radius",
        "extra_mark",
        "branch_mark",
        "moved_instance",
        "rotation",
        "scale",
        "array",
        "swapped_ref",
        "attribute",
        "attribute_flags",
        "pad_shift",
        "stub_tip",
        "base",
        "duplicate_pin",
    ],
)
def test_visible_inventory_and_terminal_identity(api, fault):
    raw, dev, pads, doc, h = _example(api, _xml())
    space = doc.modelspace()
    line = doc.entitydb[h[0]]
    mark = next(iter(space.query("CIRCLE")))
    ref = next(iter(space.query("INSERT")))
    block = doc.blocks[ref.dxf.name]
    pin = next(iter(block.query("LINE")))
    match fault:
        case "wrong_tip":
            line.dxf.end = (-0.3, 0, 0)
        case "foreign_wire":
            doc.entitydb[h[-1]].dxf.end = (0, 0, 0)
        case "reverse":
            line.dxf.start, line.dxf.end = line.dxf.end, line.dxf.start
        case "height":
            line.dxf.start = (-20, 0, 0.00001)
        case "owner":
            line.dxf.owner = block.layout_key
        case "alias":
            line.dxf.layer = "wire"
        case "extra":
            space.add_line((0, 0), (1, 1), dxfattribs={"layer": "WIRE"})
        case "hidden":
            doc.layers.get("WIRE").off()
        case "paper":
            doc.layout().add_line((0, 0), (1, 1), dxfattribs={"layer": "WIRE"})
        case "nonline":
            space.add_point((0, 0), dxfattribs={"layer": "WIRE"})
        case "thickness":
            line.dxf.thickness = 1
        case "normal":
            line.dxf.extrusion = (0, 0, -1)
        case "missing_handle":
            h.pop()
        case "reorder":
            h[0], h[1] = h[1], h[0]
        case "duplicate":
            h[1] = h[0]
        case "mark_move":
            mark.dxf.center = (10, 0, 0.001)
        case "mark_radius":
            mark.dxf.radius = 0.3
        case "extra_mark":
            space.add_circle((0, 0), 0.4, dxfattribs={"layer": "NET"})
        case "branch_mark":
            space.delete_entity(mark)
        case "moved_instance":
            ref.dxf.insert = (-20.01, 0)
        case "rotation":
            ref.dxf.rotation = 90
        case "scale":
            ref.dxf.xscale = -1
        case "array":
            ref.dxf.column_count = 2
        case "swapped_ref":
            ref.dxf.name = "SYMBOL_2"
        case "attribute":
            ref.attribs[0].dxf.text = "A2"
        case "attribute_flags":
            ref.attribs[0].dxf.flags = 0
        case "pad_shift":
            pin.dxf.start = (0.01, 0, 0)
        case "stub_tip":
            pin.dxf.end = (2, 0, 0)
        case "base":
            block.block.dxf.base_point = (1, 0, 0)
        case "duplicate_pin":
            block.add_line(pin.dxf.start, pin.dxf.end)
    _reject(api, (raw, dev, pads, doc, h))


@pytest.mark.parametrize(
    "foreign",
    [
        ((-15, -5), (-15, 5)),  # interior crossing
        ((-12, 0), (-18, 0)),  # overlap
        ((-10, 0), (-10, 4)),  # tee
        ((0.2, -1), (0.2, 1)),  # across only a detached gap
        ((0, 0), (1, 0)),  # foreign pin at the intended center
    ],
)
def test_consistent_xml_and_dxf_still_refuse_a_foreign_contact(api, foreign):
    raw = _xml(foreign=foreign)
    args = _example(api, raw)
    if (0, 0) in foreign:
        with pytest.raises(api.sheet.UnverifiedContact):
            api.sheet.inspect_sheet(*args[:3])
    else:
        proof = api.sheet.inspect_sheet(*args[:3])[0]
        assert len(proof["missing"]) == 12 and not proof["unexpected"]
    _reject(api, args)


@pytest.mark.parametrize(
    "old,new",
    [
        (b'<junction x="0" y="0"/>', b'<junction x="0" y="0"/>' * 2),
        (b'<junction x="10" y="0"/>', b'<junction x="11" y="0"/>'),
        (b'<junction x="20" y="0"/>', b""),
        (b'<junction x="0" y="0"/>', b'<junction x="0" y="0"/><label x="0" y="0"/>'),
        (b'x2="-0.4"', b'x2="-0.75"'),
        (b'x2="-0.4"', b'x2="0.4"'),
        (b'length="short"', b'length="short" function="dot"'),
        (b'<smd name="1"', b'<smd name="2"'),
        (b"</nets>", b'<net name="tree"/></nets>'),
        (b'width="0.1"', b'width="0.1" mystery="bad"'),
    ],
)
def test_consistent_corruption_is_not_a_valid_topology(api, old, new):
    raw = _xml()
    assert raw.count(old) >= 1
    _reject(api, _example(api, raw.replace(old, new, 1)))


def test_lossy_coordinate_must_not_merge_distinct_xml_points(api):
    a, b = "9999999.000000001", "9999999.000000002"
    assert a != b and float(a) == float(b)
    _reject(api, _example(api, _xml(foreign=((a, 5), (b, 5)))))


def test_mismatched_sheet_or_reference_even_with_same_pair_count(api):
    raw, dev, pads, doc, h = _example(api, _xml())
    _reject(api, (_xml(mask=1), dev, pads, doc, h), 1)
    _reject(api, (raw, dev, {**pads, ("A0", "1"): "Peer"}, doc, h))
    _reject(api, (b"bad", dev, pads, doc, h))
    _reject(api, (raw, dev, pads, None, h))
    _reject(api, _example(api, _xml(mask=15, split=True)), 15)


@pytest.mark.parametrize("fault", ["identity", "shifted"])
def test_pair_readback_independent_of_schematic_report(api, monkeypatch, fault):
    raw, dev, pads, doc, h = _example(api, _xml())
    inspect = api.sheet.inspect_sheet

    def changed(*args):
        result = inspect(*args)
        if fault == "identity":
            pairs = result[0]["missing"]
            pairs[-1] = pairs[0]
        else:
            result[0]["expected_pairs"] += 1
            result[0]["matched_pairs"] += 1
        return result

    monkeypatch.setattr(api.sheet, "inspect_sheet", changed)
    _reject(api, (raw, dev, pads, doc, h))
