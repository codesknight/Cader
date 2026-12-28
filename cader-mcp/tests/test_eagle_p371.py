"""Isolated PCB limit and occupied supply corner. Synthetic XML only."""

import hashlib
import importlib
import os
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_p371")


@pytest.fixture
def review(api):
    return importlib.import_module("eagle_fanout")


def identity(data):
    oid = hashlib.sha1(f"blob {len(data)}\0".encode() + data, usedforsecurity=False)
    return len(data), oid.hexdigest(), hashlib.sha256(data).hexdigest()


def test_locked_sizes_and_distinct_revisions(api, review):
    assert list(api.P371) == list(review.DAMAGE)
    assert list(review.EXAMPLES.values()) == list(api.P371)[:2]
    assert [pair[1][0] for pair in api.P371.values()] == [2826686, 2835434, 2851126]
    assert all(0 < x[0] < 2**21 <= y[0] < 3 * 2**20 for x, y in api.P371.values())
    assert len({d for pair in api.P371.values() for _, _, d in pair}) == 6


def test_only_bound_boards_have_the_larger_budget(api, tmp_path, monkeypatch):
    data = b"x" * (2**21 + 100)
    monkeypatch.setattr(api, "P371", {"p": (identity(data), identity(data))})
    path = tmp_path / "p.brd"
    path.write_bytes(data)
    assert api.read_locked(tmp_path, "p", ".brd") == data
    with pytest.raises(ValueError, match="invalid local input"):
        api.boards.read(path)
    with pytest.raises(ValueError, match="size limit"):
        api.read_locked(tmp_path, "p", ".sch")
    with pytest.raises(ValueError, match="unregistered"):
        api.read_locked(tmp_path, "../p", ".brd")
    with pytest.raises(ValueError, match="unregistered"):
        api.read_locked(tmp_path, "p", ".xml")
    stat = Path.stat

    def linked(file, **kwargs):
        record = stat(file, **kwargs)
        if file == path:
            return os.stat_result((*record[:3], 2, *record[4:]))
        return record

    with monkeypatch.context() as patch:
        # Do not require a Windows sandbox permission to create a hard link.
        patch.setattr(Path, "stat", linked)
        with pytest.raises(ValueError, match="size or link"):
            api.read_locked(tmp_path, "p", ".brd")
    path.write_bytes(data[:-1] + b"y")
    with pytest.raises(ValueError, match="unfrozen"):
        api.read_locked(tmp_path, "p", ".brd")
    path.write_bytes(data + b"x")
    with pytest.raises(ValueError, match="size or link"):
        api.read_locked(tmp_path, "p", ".brd")
    monkeypatch.setitem(api.P371, "p", (None, (3 * 2**20, "", "")))
    with pytest.raises(ValueError, match="size limit"):
        api.read_locked(tmp_path, "p", ".brd")


@pytest.mark.parametrize("raw", [b"<!ENTITY x>", b"<![CDATA[test]]>", b"<board/>"])
def test_xml_and_git_blob_are_checked_in_addition_to_sha256(api, tmp_path, monkeypatch, raw):
    size, oid, digest = identity(raw)
    (tmp_path / "p.brd").write_bytes(raw)
    if raw == b"<board/>":
        oid = "0" * 40
    monkeypatch.setattr(api, "P371", {"p": (None, (size, oid, digest))})
    with pytest.raises(ValueError, match="unexpected XML|unexpected Git blob"):
        api.read_locked(tmp_path, "p", ".brd")


def test_replay_matches_old_scoring_and_persists_every_prediction_first(api, tmp_path, monkeypatch):
    source, board = importlib.import_module("test_eagle_lands").star_sample()
    cases, lock = {}, {}
    for key in ("one", "two"):
        (tmp_path / (key + ".sch")).write_bytes(source)
        (tmp_path / (key + ".brd")).write_bytes(board)
        cases[key] = api.sha(source), api.sha(board)
        lock[key] = identity(source), identity(board)
    old = tmp_path / "ordinary"
    expected = api.lands.measure(tmp_path, cases, old)
    first = {
        name: api.sha((old / (name + ".json")).read_text().replace("\n", "\r\n").encode())
        for name in api.FIRST
    }
    monkeypatch.setattr(api, "P371", lock)
    monkeypatch.setattr(api, "FIRST", first)
    read = api.read_locked
    output = tmp_path / "replay"

    def observed(folder, name, suffix):
        if suffix == ".brd":
            assert api.sha((output / "predictions.json").read_bytes()) == first["predictions"]
        return read(folder, name, suffix)

    monkeypatch.setattr(api, "read_locked", observed)
    assert api.measure(tmp_path, output) == expected
    with pytest.raises(FileExistsError):
        api.measure(tmp_path, output)
    monkeypatch.setitem(first, "predictions", "0" * 64)
    with pytest.raises(ValueError, match="different first-round predictions"):
        api.measure(tmp_path, tmp_path / "different")


def sample():
    points = {
        "C": (0, -5),
        "I": (5, -5),
        "A": (-5, -5),
        "S": (0, 10),
        "W": (20, 0),
        "T": (20, 5),
        "B": (-6, 5),
        "D": (6, 5),
    }
    parts, instances, elements = [], [], []
    for name, (x, y) in points.items():
        device = "PWR" if name in "ST" else "IC" if name == "I" else "P"
        parts.append(f'<part name="{name}" library="L" deviceset="{device}" device=""/>')
        instances.append(f'<instance part="{name}" gate="G" x="{x}" y="{y}"/>')
        if name not in "ST":
            package = "J" if name == "I" else "K"
            elements.append(f'<element name="{name}" package="{package}" library="L" value=""/>')
    packages = """<packages><package name="K"><pad name="1"/></package>
<package name="J"><smd name="1" x="0" y="0" dx="1" dy="1" layer="1"/>
<smd name="2" x="2" y="0" dx="1" dy="1" layer="1"/>
<smd name="3" x="4" y="0" dx="1" dy="1" layer="1"/></package></packages>"""
    source = f"""<eagle><drawing><schematic><libraries><library name="L">{packages}
<symbols><symbol name="P"><pin name="P" x="0" y="0" length="short"/></symbol>
<symbol name="V"><pin name="PWR" x="0" y="0" length="point" direction="sup"/></symbol>
<symbol name="IC"><pin name="a" x="0" y="0" length="short"/>
<pin name="b" x="0" y="5" length="short"/></symbol></symbols>
<devicesets><deviceset name="P"><gates><gate name="G" symbol="P"/></gates>
<devices><device name="" package="K"><connects>
<connect gate="G" pin="P" pad="1"/></connects></device></devices></deviceset>
<deviceset name="PWR"><gates><gate name="G" symbol="V"/></gates>
<devices><device name=""/></devices></deviceset>
<deviceset name="IC"><gates><gate name="G" symbol="IC"/></gates>
<devices><device name="" package="J"><connects><connect gate="G" pin="a" pad="1 2"/>
<connect gate="G" pin="b" pad="3"/></connects></device></devices></deviceset>
</devicesets></library></libraries><parts>{"".join(parts)}</parts>
<sheets><sheet><instances>{"".join(instances)}</instances><nets>
<net name="PWR"><segment>
<pinref part="C" gate="G" pin="P"/><pinref part="I" gate="G" pin="a"/>
<pinref part="A" gate="G" pin="P"/><pinref part="I" gate="G" pin="b"/>
<pinref part="S" gate="G" pin="PWR"/>
<junction x="0" y="-5"/><junction x="0" y="0"/>
<wire x1="0" y1="-5" x2="5" y2="-5" layer="91"/>
<wire x1="0" y1="-5" x2="0" y2="0" layer="91"/>
<wire x1="0" y1="0" x2="0" y2="10" layer="91"/>
<wire x1="-5" y1="0" x2="-5" y2="-5" layer="91"/>
<wire x1="-5" y1="0" x2="0" y2="0" layer="91"/>
<wire x1="5" y1="0" x2="0" y2="0" layer="91"/>
</segment><segment><pinref part="W" gate="G" pin="P"/><pinref part="T" gate="G" pin="PWR"/>
<wire x1="20" y1="0" x2="20" y2="5" layer="91"/>
</segment></net><net name="X"><segment>
<pinref part="B" gate="G" pin="P"/><pinref part="D" gate="G" pin="P"/>
<wire x1="-6" y1="5" x2="6" y2="5" layer="91"/>
</segment></net></nets></sheet></sheets></schematic></drawing></eagle>"""
    board = f"""<eagle><drawing><board><libraries><library name="L">{packages}</library>
</libraries><elements>{"".join(elements)}</elements><signals>
<signal name="PWR"><contactref element="C" pad="1"/><contactref element="I" pad="1"/>
<contactref element="I" pad="2"/><contactref element="I" pad="3"/>
<contactref element="A" pad="1"/><contactref element="W" pad="1"/></signal>
<signal name="X"><contactref element="B" pad="1"/><contactref element="D" pad="1"/>
</signal></signals></board></drawing></eagle>"""
    return source.encode(), board.encode()


def damaged(api):
    source, board = sample()
    changes = {
        1: ("y2", "0", "-0.4"),
        2: ("y1", "0", "0.4"),
        4: ("x2", "0", "-0.4"),
        5: ("x2", "0", "0.4"),
    }
    return api.sheet.patch(source, changes), board


def test_one_marked_corner_one_elbow_and_two_physical_lands(api, review):
    bad, board = damaged(api)
    devices, pads, _ = api.boards._inventory(bad, board)
    with pytest.raises(ValueError, match="unverified four-arm contact"):
        api.sheet.repair(bad, devices, pads, review.LIMIT)
    with pytest.raises(ValueError, match="unverified supply cross"):
        review.supply.simulate(bad, board)
    fixed, edits, stats = review.simulate(bad, board)
    assert fixed == sample()[0] and set(edits) == {1, 2, 4, 5}
    assert stats["contacts"] == 1 and stats["matched"] == 16
    assert api.sheet.patch(fixed, {i: (k, b, a) for i, (k, a, b) in edits.items()}) == bad


@pytest.mark.parametrize(
    ("original", "replacement", "message"),
    [
        (b'<smd name="2"', b'<pad name="2"', "expected surface-mount land"),
        (b' dx="1"', b"", "invalid land"),
        (b'dx="1"', b'dx="?"', "invalid land"),
        (b'dx="1"', b'dx="NaN"', "invalid land"),
        (b'dx="1"', b'dx="0"', "invalid land"),
        (b'layer="1"', b'layer="16"', "unsupported land"),
        (b'layer="1"', b'layer="1" rot="R90"', "unsupported land"),
    ],
)
def test_unsupported_copper_is_refused(api, review, original, replacement, message):
    bad, board = damaged(api)
    with pytest.raises(ValueError, match=message):
        review.simulate(bad, board.replace(original, replacement))


@pytest.mark.parametrize(
    "mode",
    [
        "missing",
        "optional",
        "overlap",
        "moved_pad",
        "different_signal",
        "lost_mark",
        "unoccupied",
        "no_witness",
        "occupied_center",
        "coincident_pin",
        "wrong_axis",
        "crossing_at_tip",
        "no_crossing",
        "extra_wire",
        "spurious_entry",
    ],
)
def test_missing_or_conflicting_evidence_is_fatal(api, review, mode):
    source, board = damaged(api)
    if mode == "missing":
        board = board.replace(b'<contactref element="I" pad="2"/>', b"")
    elif mode == "optional":
        source = source.replace(b'pad="1 2"', b'pad="1 2" route="any"')
    elif mode == "overlap":
        source, board = (d.replace(b'name="2" x="2"', b'name="2" x="0"') for d in (source, board))
    elif mode == "moved_pad":
        board = board.replace(b'name="2" x="2"', b'name="2" x="3"')
    elif mode == "different_signal":
        board = board.replace(b'signal name="X"', b'signal name="Y"')
    elif mode == "lost_mark":
        source = source.replace(b'<junction x="0" y="-5"/>', b"")
    elif mode == "unoccupied":
        source = source.replace(b'<junction x="0" y="-5"/>', b'<junction x="-5" y="0"/>')
    elif mode == "no_witness":
        source = source.replace(b'<pinref part="T"', b'<label x="20" y="5"/><pinref part="T"')
    elif mode == "occupied_center":
        source = source.replace(
            b'<junction x="0" y="0"/>', b'<junction x="0" y="0"/><label x="0" y="0"/>'
        )
    elif mode == "coincident_pin":
        source = source.replace(b'<pin name="b"', b'<pin name="extra" x="0" y="0"/><pin name="b"')
    elif mode == "wrong_axis":
        source = source.replace(b'x2="0" y2="-0.4"', b'x2="0.1" y2="-0.4"')
    elif mode in ("crossing_at_tip", "no_crossing"):
        y = b"0.6" if mode == "crossing_at_tip" else b"12"
        source = source.replace(b'gate="G" x="-6" y="5"', b'gate="G" x="-6" y="' + y + b'"')
        source = source.replace(b'gate="G" x="6" y="5"', b'gate="G" x="6" y="' + y + b'"')
        source = source.replace(b'y1="5" x2="6" y2="5"', b'y1="' + y + b'" x2="6" y2="' + y + b'"')
    elif mode == "extra_wire":
        source = source.replace(
            b"</nets>",
            b'<net name="Z"><segment>\n<wire x1="0" y1="5" x2="2" y2="5" layer="91"/>'
            b"\n</segment></net></nets>",
        )
    elif mode == "spurious_entry":
        source = source.replace(b'<pinref part="B"', b'<label x="-2" y="0"/><pinref part="B"')
    with pytest.raises(ValueError):
        review.simulate(source, board)


@pytest.mark.parametrize("case", [13, 14])
def test_projection_needs_sealed_trial_and_each_bound_lead(
    api, review, case, monkeypatch, tmp_path
):
    for package in ("ezdxf", "numpy", "pdfplumber", "pypdfium2"):
        pytest.importorskip(package)
    acceptance = importlib.import_module("eagle_acceptance")
    projection = acceptance.eagle_projection
    root = tmp_path / "campaign" / "holdout"
    folder = root / "public"
    folder.mkdir(parents=True)
    source, board = sample()
    bad, _ = damaged(api)
    (folder / "sample.sch").write_bytes(source)
    (folder / "sample.brd").write_bytes(board)
    key = f"p371-{case}"
    monkeypatch.setitem(api.P371, "sample", (identity(source), identity(board)))
    monkeypatch.setitem(review.EXAMPLES, key, "sample")
    monkeypatch.setitem(review.DAMAGE, "sample", api.sha(bad))
    out = root / "new" / str(case)
    projection.run(folder, key, out)
    assert acceptance._runs(out) == tmp_path
    clean, before, _, _, handles, plans = acceptance._reference(root, out)
    assert (clean, before) == (source, bad)
    _, edits, _ = review.simulate(bad, board)
    assert len(plans) == len(edits) == 4
    with pytest.raises(ValueError, match="distinct leads"):
        review.check_plans(edits, handles, [plans[0], *plans[:-1]])
    plans[-1]["endpoint"] = {}
    with pytest.raises(ValueError, match="different endpoint"):
        review.check_plans(edits, handles, plans)
    (out / "wire-order.json").unlink()
    with pytest.raises(ValueError, match="incomplete projection metadata"):
        acceptance._reference(root, out)
    monkeypatch.setitem(review.DAMAGE, "sample", "0" * 64)
    with pytest.raises(ValueError, match="different trial"):
        projection.replay(folder, key)
