"""A sealed cohort, two original scoring tracks and one post-reveal experiment."""

import hashlib
import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_p372")


@pytest.fixture
def acceptance(api):
    for package in ("ezdxf", "pdfplumber", "pypdfium2", "numpy"):
        pytest.importorskip(package)
    return importlib.import_module("eagle_acceptance")


def test_immutable_cohort_counts(api):
    assert len(api.REVISIONS) == 17 and len(api.P372) == 35
    assert len({v for pair in api.P372.values() for v in pair}) == 70
    assert all(len(x) == 64 for x in api.FIRST.values())
    assert len(api.EXCLUDED) == len(api.DUPLICATES) == 2
    assert set(api.DAMAGE) < api.P372.keys()
    assert list(api.EXAMPLES.values()) == [list(api.DAMAGE)[i] for i in (0, 2)]


def test_large_schematic_exception_needs_exact_size_identity_and_safe_xml(
    api, tmp_path, monkeypatch
):
    data = b"0" * 2113330
    path = tmp_path / "ALog-Shield.sch"
    path.write_bytes(data)
    with pytest.raises(ValueError, match="invalid local input"):
        api.sheet.read(path)
    with pytest.raises(ValueError, match="unfrozen large"):
        api._large(path)
    for prefix in [b"<schematic/>", b"<!ENTITY x>", b"<![CDATA[z]]>"]:
        raw = prefix + data[len(prefix) :]
        path.write_bytes(raw)
        monkeypatch.setitem(api.P372, api.LARGE, (api.sha(raw), api.sha(data)))
        with pytest.raises(ValueError, match="unexpected Git blob"):
            api._large(path)
        oid = hashlib.sha1(b"blob 2113330\0" + raw, usedforsecurity=False).hexdigest()
        monkeypatch.setattr(api, "BLOB", oid)
        if prefix.startswith(b"<!"):
            with pytest.raises(ValueError, match="unexpected XML"):
                api._large(path)
        else:
            assert api._large(path) == raw
    path.write_bytes(data + b"x")
    with pytest.raises(ValueError, match="size or link"):
        api._large(path)


def add_net(pair, name, points, wires, marks, *, first=False):
    source, board = pair

    def append(data, tag, text):
        tail = f"</{tag}>".encode()
        return data.replace(tail, text.encode() + tail)

    parts = "".join(f'<part name="{p}" library="L" deviceset="D" device=""/>' for p in points)
    instances = "".join(
        f'<instance part="{p}" gate="G" x="{x}" y="{y}"/>' for p, (x, y) in points.items()
    )
    refs = "".join(f'<pinref part="{p}" gate="G" pin="P"/>' for p in points)
    dots = "".join(f'<junction x="{x}" y="{y}"/>' for x, y in marks)
    lines = "".join(
        f'<wire x1="{a}" y1="{b}" x2="{c}" y2="{d}" layer="91"/>\n' for (a, b), (c, d) in wires
    )
    net = f'<net name="{name}"><segment>{refs}{dots}\n{lines}</segment></net>'
    source = append(append(source, "parts", parts), "instances", instances)
    source = (
        source.replace(b"<nets>", b"<nets>" + net.encode())
        if first
        else append(source, "nets", net)
    )
    elements = "".join(f'<element name="{p}" library="L" package="K" value=""/>' for p in points)
    contacts = "".join(f'<contactref element="{p}" pad="1"/>' for p in points)
    board = append(
        append(board, "elements", elements), "signals", f'<signal name="{name}">{contacts}</signal>'
    )
    return source, board


def sample(x=15, upper=14, lower=6, *, overlap=False, two=False):
    pair = importlib.import_module("test_eagle_lands").star_sample()
    a, b = (x, upper), (x, lower)
    points = {
        "E": (23, lower),
        "F": (x, 2),
        "G": (21, 19),
        "H": (x, 12) if overlap else (18, upper),
    }
    turn = (x, 19)
    wires = [
        (points["E"], b),
        (b, points["F"]),
        (points["G"], turn),
        (turn, a),
        (a, b),
        (points["H"], a),
    ]
    pair = add_net(pair, "X", points, wires, [a, b])
    if two:
        mark = (40, 40)
        devices = {"I": (30, 40), "J": (50, 40), "K": (40, 30), "L": (40, 50)}
        pair = add_net(
            pair, "Y", devices, [(p, mark) for p in devices.values()], [mark], first=True
        )
    return pair


def damaged(api, **options):
    source, board = sample(**options)
    offset = 4 if options.get("two") else 0
    changes = {
        offset: ("x2", "10", "9.6"),
        offset + 1: ("y1", "10", "9.6"),
        offset + 2: ("x2", "10", "10.4"),
        offset + 3: ("y1", "10", "10.4"),
    }
    return api.sheet.patch(source, changes), board


def test_crossing_survives_both_rereads_and_the_inverse(api):
    bad, board = damaged(api)
    devices, pads, _ = api.boards._inventory(bad, board)
    with pytest.raises(ValueError, match="unverified four-arm contact"):
        api.sheet.repair(bad, devices, pads, api.crossing.LIMIT)
    with pytest.raises(ValueError):
        api.fanout.simulate(bad, board)
    fixed, edits, before, after = api.simulate(bad, board)
    assert fixed == sample()[0] and len(edits) == 4 and len(before["missing"]) == 6
    assert after["matched_pairs"] == 12 and not after["unexpected"]
    assert api.sheet.patch(fixed, {i: (k, b, a) for i, (k, a, b) in edits.items()}) == bad


@pytest.mark.parametrize(
    "options",
    [
        {"x": 10.2},
        {"x": 10.4},
        {"x": 10.8},
        {"x": 20},
        {"x": 21},
        {"upper": 10},
        {"lower": 10},
        {"upper": 10.5},
        {"overlap": True},
    ],
)
def test_gap_pin_endpoint_overlap_absence_and_nearby_crossing_are_refused(api, options):
    with pytest.raises(ValueError):
        api.simulate(*damaged(api, **options))


@pytest.mark.parametrize(
    "mode",
    [
        "junction",
        "label",
        "third_wire",
        "second_intersection",
        "gap",
        "outside",
        "no_bend",
        "no_center",
        "two_marks",
        "coincident",
        "unmapped",
        "name",
        "dual",
        "shifted",
        "approach",
    ],
)
def test_conflicts_and_uncertainties_are_refused(api, mode):
    source, board = damaged(api)
    if mode in ("junction", "label"):
        source = source.replace(
            b'<net name="X"><segment>', f'<net name="X"><segment><{mode} x="15" y="10"/>'.encode()
        )
    elif mode in ("third_wire", "second_intersection", "gap"):
        x = {"third_wire": 15, "second_intersection": 16, "gap": 10.1}[mode]
        source, board = add_net(
            (source, board), "Z", {"I": (x, 9), "J": (x, 11)}, [((x, 9), (x, 11))], []
        )
    elif mode == "outside":
        source = source.replace(b'x2="9.6"', b'x2="8"')
    elif mode == "no_bend":
        source = source.replace(b'<junction x="15" y="14"/>', b"")
    elif mode == "no_center":
        source = source.replace(b'<junction x="10" y="10"/>', b"")
    elif mode == "two_marks":
        source = source.replace(
            b'<junction x="10" y="10"/>', b'<junction x="10" y="10"/><junction x="10.1" y="10"/>'
        )
    elif mode == "coincident":
        source = source.replace(b"</symbol>", b'<pin name="Q" x="0" y="0"/></symbol>')
    elif mode == "unmapped":
        board = board.replace(b'<contactref element="F" pad="1"/>', b"")
    elif mode == "name":
        board = board.replace(b'signal name="N"', b'signal name="T"')
    elif mode == "dual":
        source = source.replace(b'pad="1"', b'pad="1 1"')
    elif mode == "shifted":
        source = source.replace(b'x2="9.6" y2="10"', b'x2="9.6" y2="11"')
    elif mode == "approach":
        source = source.replace(
            b'<junction x="10" y="10"/>',
            b'<junction x="10" y="10"/>\n<wire x1="11" y1="10" x2="10.3" y2="10" layer="91"/>',
        )
    with pytest.raises(ValueError):
        api.simulate(source, board)


def test_a_changed_remote_crossing_invalidates_the_reread(api, monkeypatch):
    original = api._witness
    seen = []

    def changed(*args):
        actual = original(*args)
        seen.append(actual)
        return actual if len(seen) == 1 else set()

    monkeypatch.setattr(api, "_witness", changed)
    with pytest.raises(ValueError, match="changed crossing"):
        api.simulate(*damaged(api))
    assert len(seen) == 2 and seen[0] == seen[1]


def test_replay_preserves_both_original_refusals_and_ordinary_limits(api, tmp_path, monkeypatch):
    source, board = sample()
    cases = {}
    for key in ("T/a", "U/a", "W/a"):
        folder = tmp_path / key[0]
        folder.mkdir()
        (folder / "a.sch").write_bytes(source)
        (folder / "a.brd").write_bytes(board)
        cases[key] = api.sha(source), api.sha(board)
    monkeypatch.setattr(api, "P372", cases)
    monkeypatch.setattr(api, "DAMAGE", {})
    monkeypatch.setattr(api, "EXCLUDED", ("U", "W"))
    expected = tmp_path / "baseline"
    selected = {"T/a": cases["T/a"]}
    report = api.lands.measure(tmp_path, selected, expected)
    arm = api._parallel(tmp_path, selected, report)
    (expected / "fanout.json").write_text(json.dumps(arm, indent=2))
    digests = {
        path.stem: api.sha(path.read_bytes().replace(b"\r\n", b"\n"))
        for path in expected.glob("*.json")
    }
    monkeypatch.setattr(api, "FIRST", digests)
    original = api.sheet.read
    summary = api.measure(tmp_path, tmp_path / "again")
    assert (tmp_path / "again/fanout.json").read_bytes() == json.dumps(arm, indent=2).encode()
    assert summary["first"]["natural"] == summary["first_fanout"] == {"refused": 1}
    assert api.sheet.read is original and api.boards.read is original
    monkeypatch.setitem(digests, "fanout", "0" * 64)
    with pytest.raises(ValueError, match="different first round fanout"):
        api.measure(tmp_path, tmp_path / "tampered")
    (tmp_path / "W/a.brd").write_bytes(board + b" ")
    with pytest.raises(ValueError, match="unfrozen input"):
        api.measure(tmp_path, tmp_path / "mismatch")
    assert api.sheet.read is original and api.boards.read is original


@pytest.mark.parametrize("case", [15, 16])
def test_sealed_input_plan_and_inverse_required(api, acceptance, monkeypatch, tmp_path, case):
    root = tmp_path / "campaign" / "holdout"
    folder = root / "public"
    folder.mkdir(parents=True)
    source, board = sample(two=True)
    bad, _ = damaged(api, two=True)
    (folder / "s.sch").write_bytes(source)
    (folder / "s.brd").write_bytes(board)
    key = f"p372-{case}"
    monkeypatch.setitem(api.EXAMPLES, key, "s")
    monkeypatch.setitem(api.P372, "s", (api.sha(source), api.sha(board)))
    monkeypatch.setitem(api.DAMAGE, "s", api.sha(bad))
    out = root / "new" / str(case)
    acceptance.eagle_projection.run(folder, key, out)
    assert acceptance._runs(out) == tmp_path
    clean, before, _, _, _, plans = acceptance._reference(root, out)
    assert (clean, before) == (source, bad) and len(plans) == 4
    monkeypatch.setitem(api.DAMAGE, "s", "0" * 64)
    with pytest.raises(ValueError, match="different trial"):
        acceptance._reference(root, out)


@pytest.mark.parametrize("rotation", ["R180", "R270", "R181", "MR180", "R180.0"])
def test_only_exact_experimental_half_turn_is_area_equivalent(api, acceptance, tmp_path, rotation):
    ep = acceptance.eagle_projection
    data, devices, pads = importlib.import_module("test_eagle_projection").sample()
    fill = f'<rectangle x1="1" y1="2" x2="7" y2="4" layer="94" rot="{rotation}"/>'.encode()
    data = data.replace(b"</symbol>", fill + b"</symbol>")
    path = tmp_path / "rectangle.dxf"
    if rotation != "R180":
        with pytest.raises(ValueError, match="unsupported rotated fill"):
            ep.cad.project(data, devices, pads, path, supply_review=True)
        return
    handles = ep.cad.project(data, devices, pads, path, supply_review=True)
    doc = ep.ezdxf.readfile(path)
    args = doc, data, devices, pads, handles
    ep.verify_geometry(*args, supply_review=True)
    with pytest.raises(ValueError, match="unsupported rotated fill"):
        ep.verify_geometry(*args)
    obj = doc.blocks["SYMBOL_1"].query("SOLID").first.dxf
    assert (obj.vtx0, obj.vtx1, obj.vtx2, obj.vtx3) == ((1, 2, 0), (7, 2, 0), (1, 4, 0), (7, 4, 0))
    obj.vtx0 = (1, 2.1, 0)
    with pytest.raises(ValueError):
        ep.verify_geometry(*args, supply_review=True)
