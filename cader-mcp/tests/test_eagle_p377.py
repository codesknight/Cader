"""Synthetic four-arm supply and optional offline DXF projection tests."""

import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_p377")


@pytest.fixture
def acceptance(api):
    for dependency in ("ezdxf", "numpy", "pdfplumber", "pypdfium2"):
        pytest.importorskip(dependency)
    return importlib.import_module("eagle_acceptance")


def wire(x, y, u, v, layer=91):
    return f'<wire x1="{x}" y1="{y}" x2="{u}" y2="{v}" width="0.15" layer="{layer}"/>\n'


VIA = '<via x="15" y="0" extent="1-16" drill="0.3"/>'
BRIDGE = '<pad name="1" x="0" y="0" drill="0.6" diameter="1.2"/>'
MARK = '<junction x="0" y="0"/>'


def sample(*, alternate=False):
    # One output pin maps to two distinct rotated pads. A second remote
    # connection to the power net makes two partial choices indistinguishable.
    locations = {
        "A": (-10, 0),
        "B": (0, -10),
        "C": (10, -10),
        "S": (0, 10),
        "J": (80, 0),
        "S4": (80, 0),
    }
    contact = MARK + ('<label x="0" y="-10" size="1.27" layer="95"/>' if alternate else "")
    segments = [
        (
            "ABCS",
            contact,
            [
                (-10, 0, 0, 0),
                (0, 0, 0, 10),
                (0, -10, 0, 0),
                (0, 0, 10, 0),
                (10, 0, 10, -10),
            ],
        )
    ]
    for i, (u, a, b) in enumerate([(20, "D", "E"), (40, "F", "G"), (60, "H", "I")], 1):
        supply = f"S{i}"
        locations.update({a: (u, 0), b: (u + 10, 0 if i == 1 else -5), supply: (u + 5, 5)})
        edges = [(u, 0, u + 5, 0), (u + 5, 0, u + 10, 0), (u + 5, 0, u + 5, 5)]
        if i > 1:
            edges.append((u + 10, 0, u + 10, -5))
        segments.append(([a, b, supply], f'<junction x="{u + 5}" y="0"/>', edges))
    segments.append((["J", "S4"], "", []))

    def ref(name):
        return f'<pinref part="{name}" gate="G" pin="V"/>'

    nets = ['<net name="V">']
    for names, marks, edges in segments:
        nets.extend(
            ["<segment>", marks, *(ref(n) for n in names), *(wire(*e) for e in edges), "</segment>"]
        )
    # An unrelated net contributes 351 pairs. This keeps the checked score
    # vectors identical while changing every source/board coordinate and ID.
    nets.extend(["</net>", '<net name="W"><segment>'])
    for i in range(27):
        name = f"L{i}"
        locations[name] = (i * 5, 35)
        nets.append(ref(name))
        if i:
            nets.append(wire((i - 1) * 5, 35, i * 5, 35))
    nets.append("</segment></net>")
    packages, symbols, models = [], [], []
    for kind in ["A", "K", "I", "J", "S"]:
        if kind == "A":
            shapes = "".join(
                f'<smd name="{p}" x="{x}" y="0" dx="2" dy="1" layer="1" rot="R270"/>'
                for p, x in [(1, 0), (2, 10)]
            )
        elif kind == "K":
            shapes = '<smd name="1" x="0" y="0" dx="1" dy="1" layer="1"/>'
        elif kind == "I":
            shapes = BRIDGE
        else:
            shapes = '<pad name="1" x="0" y="0" drill="0.6" shape="octagon"/>'
        power = kind == "S"
        if not power:
            packages.append(f'<package name="{kind}">{shapes}</package>')
        direction = ' direction="sup"' if power else ""
        pin = f'<pin name="V" x="0" y="0" length="short" visible="off"{direction}/>'
        title = (
            '<text x="227.17" y="15.24" size="1.778" layer="94">&gt;DRAWING_NAME</text>'
            if kind == "A"
            else ""
        )
        symbols.append(f'<symbol name="{kind}">{pin}{title}</symbol>')
        pads = "1 2" if kind == "A" else "1"
        device = (
            '<device name=""/>'
            if power
            else (
                f'<device name="" package="{kind}"><connects>'
                f'<connect gate="G" pin="V" pad="{pads}"/></connects></device>'
            )
        )
        models.append(
            f'<deviceset name="{kind}"><gates><gate name="G" symbol="{kind}"/></gates>'
            f"<devices>{device}</devices></deviceset>"
        )
    instances, parts, elements = [], [], []
    signals = ['<signal name="V">']
    for name, (x, y) in locations.items():
        kind = "S" if name.startswith("S") else name if name in ("A", "I", "J") else "K"
        parts.append(f'<part name="{name}" library="L" deviceset="{kind}" device=""/>')
        instances.append(f'<instance part="{name}" gate="G" x="{x}" y="{y}"/>')
        if kind == "S":
            continue
        if not name.startswith("L"):
            x, y = (0 if name == "A" else (ord(name) - ord("A") + 1) * 10), 0
            signals.append(f'<contactref element="{name}" pad="1"/>')
        elements.append(
            f'<element name="{name}" package="{kind}" library="L" value="" x="{x}" y="{y}"/>'
        )
    signals.extend(
        [
            '<contactref element="A" pad="2"/>',
            wire(0, 0, 10, 0, 1),
            wire(10, 0, 15, 0, 1),
            VIA,
            wire(15, 0, 17, 0, 16),
            VIA.replace('x="15"', 'x="17"'),
            wire(17, 0, 20, 0, 1),
            *(wire(i, 0, i + 10, 0, 1) for i in range(20, 90, 10)),
            wire(90, 0, 100, 0, 16),
            '</signal><signal name="W">',
            *(f'<contactref element="L{i}" pad="1"/>' for i in range(27)),
            "</signal>",
        ]
    )
    library = f'<library name="L"><packages>{"".join(packages)}</packages>'
    source = f"""<eagle><drawing><schematic><libraries>{library}
<symbols>{"".join(symbols)}</symbols><devicesets>{"".join(models)}</devicesets>
</library></libraries><parts>{"".join(parts)}</parts>
<sheets><sheet><instances>{"".join(instances)}</instances>
<nets>{chr(10).join(nets)}</nets></sheet></sheets></schematic></drawing></eagle>"""
    board = f"""<eagle><drawing><board><libraries>{library}</library></libraries>
<elements>{"".join(elements)}</elements>
<signals>{"".join(signals)}</signals></board></drawing></eagle>"""
    return source.encode(), board.encode()


def damaged(api, **options):
    source, board = sample(**options)
    edits = {
        0: ("x2", "0", "-0.4"),
        1: ("y1", "0", "0.4"),
        2: ("y2", "0", "-0.4"),
        3: ("x1", "0", "0.4"),
    }
    return api.sheet.patch(source, edits), board


def test_independent_full_route_and_only_one_solution(api):
    bad, board = damaged(api)
    (fixed, edits), stats = api.evaluate(bad, board)
    assert fixed == sample()[0] and api.sheet.patch(fixed, api.prior._inverse(edits)) == bad
    assert len(edits) == 4 and stats["inverse"]
    assert stats["matched_pairs"] == [
        373,
        373,
        373,
        387,
        373,
        375,
        380,
        396,
        373,
        375,
        380,
        396,
        374,
        378,
        388,
        406,
    ]
    assert stats["complete"] == stats["fault_free"] == [15]
    assert stats["board"] == {
        "terminals": 11,
        "tracks": 12,
        "vias": 2,
        "through": 1,
        "cut_refusals": 15,
    }


def test_remote_power_label_gives_three_solutions_despite_one_clear_shape(api):
    result, stats = api.evaluate(*damaged(api, alternate=True))
    assert result is None and stats["status"] == "refused"
    assert stats["complete"] == [11, 13, 15] and stats["fault_free"] == [15]
    assert api.TMC not in api.EXAMPLES.values()


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (MARK, MARK * 2),
        (MARK, MARK.replace("/>", ' alias="yes"/>')),
        (MARK, MARK + '<label x="0" y="1"/>'),
        ('pad="1 2"', 'pad="1 2" route="any"'),
        ('pad="1 2"', 'pad="1"'),
        ('x="80" y="0"', 'x="82" y="35"'),
        ('x="80" y="0"', 'x="82" y="35.3"'),
        ('<pin name="V"', '<pin name="spare" x="0" y="0.1"/><pin name="V"'),
        ('<pin name="V"', '<pin name="spare" x="10" y="0.1"/><pin name="V"'),
        ('<junction x="25" y="0"/>', ""),
        ('<junction x="25" y="0"/>', '<junction x="26" y="0"/>'),
        ('<pinref part="S1"', '<label x="0" y="0.1"/><pinref part="S1"'),
    ],
)
def test_ambiguous_capability_and_lost_supply_witnesses_fail_closed(api, old, new):
    bad, board = damaged(api)
    data = bad.replace(old.encode(), new.encode(), 2 if old.startswith('x="80"') else 1)
    assert data != bad
    try:
        result, stats = api.evaluate(data, board)
    except ValueError:
        return
    assert result is None and stats["status"] == "refused"


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (VIA, ""),
        (VIA, VIA * 2),
        ('extent="1-16"', 'extent="1-2"'),
        ('<contactref element="A" pad="2"/>', ""),
        ('<contactref element="A" pad="2"/>', '<contactref element="A" pad="2" route="any"/>'),
        ('dx="2"', 'dx="1"'),
        ('rot="R270"', 'rot="R90"'),
        ('x="90" y="0"', 'x="90" y="0.1"'),
        (wire(90, 0, 100, 0, 16), wire(90, 0, 100, 0, 1)),
        (wire(15, 0, 17, 0, 16), wire(15, 0, 17, 0, 19)),
        ('<signal name="V">', '<signal name="V"><polygon layer="1"/>'),
        ('<signal name="W">', '<signal name="W">' + wire(12, -2, 12, 2, 1)),
    ],
)
def test_same_named_board_or_unverified_witness_cannot_repair(api, old, new):
    bad, board = damaged(api)
    updated = board.replace(old.encode(), new.encode(), 1)
    assert board != updated
    with pytest.raises(ValueError):
        api.evaluate(bad, updated)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (BRIDGE, BRIDGE.replace('drill="0.6"', "")),
        (BRIDGE, BRIDGE.replace('drill="0.6"', 'drill="0"')),
        (BRIDGE, BRIDGE.replace('diameter="1.2"', 'diameter="0.6"')),
        (BRIDGE, BRIDGE.replace('diameter="1.2"', "")),
        (BRIDGE, BRIDGE.replace("/>", ' layer="1"/>')),
        (BRIDGE, BRIDGE.replace("/>", ' plated="no"/>')),
        (BRIDGE, '<smd name="1" x="0" y="0" dx="1" dy="1" layer="1"/>'),
        ('rot="R270"', 'rot="R90"'),
        ('rot="R270"', 'rot="R270" drill="0.3"'),
        ('dx="2"', 'dx="0"'),
    ],
)
def test_matching_libraries_alone_cannot_establish_connectivity(api, old, new):
    bad, board = damaged(api)
    pair = [data.replace(old.encode(), new.encode(), 1) for data in (bad, board)]
    assert api.lands.audit(*pair) == api.lands.audit(bad, board)
    with pytest.raises(ValueError):
        api.evaluate(*pair)


def test_each_edge_of_the_independent_route_is_needed_without_a_net_name_shortcut(api):
    bad, board = damaged(api)
    doc = api.sheet.ET.fromstring(board)
    signal = doc.find("drawing/board/signals/signal")
    checked = 0
    for i, node in enumerate(list(signal)):
        if node.tag not in ("wire", "via"):
            continue
        signal.remove(node)
        data = api.sheet.ET.tostring(doc)
        assert api.lands.audit(bad, data) == api.lands.audit(bad, board)
        with pytest.raises(ValueError):
            api.evaluate(bad, data)
        signal.insert(i, node)
        checked += 1
    assert checked == 14


def register(api, folder, monkeypatch):
    path = folder / api.XBEE
    path.parent.mkdir(parents=True)
    clean, board = sample()
    bad, _ = damaged(api)
    path.with_suffix(".sch").write_bytes(clean)
    path.with_suffix(".brd").write_bytes(board)
    monkeypatch.setitem(api.original.P369, api.XBEE, (api.sha(clean), api.sha(board)))
    monkeypatch.setitem(api.DAMAGE, api.XBEE, api.sha(bad))
    return clean, bad


def test_registered_damage_and_both_files_must_match(api, tmp_path, monkeypatch):
    assert api.EXAMPLES == {"p377-19": api.XBEE}
    assert set(api.DAMAGE) == {api.TMC, api.XBEE} < api.original.P369.keys()
    clean, bad = register(api, tmp_path, monkeypatch)
    replayed, fixed, _, _, edits, before, after = api.replay(tmp_path, "p377-19")
    assert replayed == bad and fixed == clean and len(edits) == 4
    assert before["matched_pairs"] == 373 and after["matched_pairs"] == 406
    for ext in (".sch", ".brd"):
        path = (tmp_path / api.XBEE).with_suffix(ext)
        original = path.read_bytes()
        path.write_bytes(original + b" ")
        with pytest.raises(ValueError, match="unfrozen input"):
            api.replay(tmp_path, "p377-19")
        path.write_bytes(original)
    monkeypatch.setitem(api.DAMAGE, api.XBEE, api.DAMAGE[api.TMC])
    with pytest.raises(ValueError, match="changed damage"):
        api.replay(tmp_path, "p377-19")


def test_changed_frozen_grading_stops_before_inference(api, tmp_path, monkeypatch):
    def fake(_folder, output):
        output.mkdir()
        (output / "predictions.json").write_bytes(b"{}")

    monkeypatch.setattr(api.original, "run", fake)
    out = tmp_path / "out"
    with pytest.raises(ValueError, match="different first score"):
        api.measure(tmp_path, out)
    assert not (out / "subsets.json").exists()
    with pytest.raises(FileExistsError):
        api.measure(tmp_path, out)


def test_title_and_plans_are_bound_to_the_registered_example(
    api, acceptance, tmp_path, monkeypatch
):
    ep = acceptance.eagle_projection
    check = importlib.import_module("eagle_recheck")
    root = tmp_path / "campaign" / "holdout"
    public = root / "public"
    folder = root / "new" / "19"
    clean, bad = register(api, public, monkeypatch)
    ep.run(public, "p377-19", folder)
    assert check._reference(19) == (api.XBEE, api.original.P369[api.XBEE])
    assert acceptance._runs(folder) == tmp_path
    assert ep.mic_title("p377-19") == "P3.77"
    source, damaged_xml, _, _, handles, plans = acceptance._reference(root, folder)
    assert source == clean and bad == damaged_xml and len(plans) == 4
    doc = ep.ezdxf.readfile(folder / "before.dxf")
    request = ep.bind_endpoints(doc, plans)
    request[0]["handle"] = handles[-1]
    (folder / "dwg-edits.json").write_text(json.dumps({"edits": request}))
    monkeypatch.setattr(acceptance, "_saved", lambda *_a, **_kw: (folder, doc))
    with pytest.raises(ValueError, match="unexpected native edits"):
        acceptance.assess(root, 19)
    (title,) = [e for e in doc.modelspace().query("TEXT") if e.dxf.text == "P3.77"]
    title.dxf.height = 2.032 * 0.82
    with pytest.raises(ValueError, match="XBee drawing title"):
        ep._verify_mic_title(doc.modelspace(), "P3.77")
    title.dxf.text = "P3.75"
    doc.saveas(folder / "clean.dxf")
    with pytest.raises(ValueError, match="XBee drawing title"):
        acceptance._reference(root, folder)
