"""Independent library-to-copper checks. No CAD, network, or corpus dependency."""

import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_lands")


def sample():
    source, board = importlib.import_module("test_eagle_multi").sample()
    packages = b'<packages><package name="K"><smd name="1"/></package></packages>'
    return source.replace(b"<symbols>", packages + b"<symbols>"), board


def test_pin_mapping_is_independent_and_can_fan_out(api, monkeypatch):
    def fail(*args, **kwargs):
        pytest.fail("used normal prediction or board inventory")

    monkeypatch.setattr(api.boards, "predict", fail)
    monkeypatch.setattr(api.boards, "_inventory", fail)
    source, board = sample()
    assert api.audit(source, board) == {
        "status": "matched",
        "connected_devices": 5,
        "connected_pins": 5,
        "multi_pad_pins": 0,
        "connected_pads": 5,
        "signals": 1,
    }
    source = source.replace(b'pad="1"', b'pad="1 2"')
    source = source.replace(b"</package>", b'<pad name="2"/></package>')
    board = board.replace(b"</package>", b'<smd name="2"/></package>')
    extra = b"".join(f'<contactref element="{name}" pad="2"/>'.encode() for name in "ABCDE")
    part = board.replace(b"</signal>", extra + b"</signal>")
    assert api.audit(source, part)["multi_pad_pins"] == 5
    assert api.audit(source, part)["connected_pads"] == 10
    with pytest.raises(ValueError, match="pin-to-signal mismatch"):
        api.audit(source, board)


@pytest.mark.parametrize(
    ("index", "before", "after", "error"),
    [
        (1, b'<pad name="1"/>', b"", "no such copper pad"),
        (0, b'<smd name="1"/>', b"", "unknown schematic package pad"),
        (0, b'pad="1"', b'pad="1 1"', "repeated schematic pad"),
        (1, b"</package>", b'<smd name="1"/></package>', "duplicate XML identity"),
        (1, b'signal name="N"', b'signal name="X"', "pin-to-signal mismatch"),
        (1, b'element="A"', b'element="B"', "repeated PCB contact"),
        (1, b'element="A"', b'element="X"', "unknown PCB component"),
        (0, b'pinref part="B"', b'pinref part="A"', "duplicate pinref"),
        (0, b'package="K"', b'package="X"', "package mismatch"),
        (0, b'instance part="B"', b'instance part="BB"', "unplaced gate"),
        (0, b"<libraries>", b'<libraries><library name="L"/>', "duplicate library"),
        (1, b"</board>", b"<![CDATA[x]]></board>", "unexpected XML"),
    ],
)
def test_disagreements_are_rejected(api, index, before, after, error):
    pair = list(sample())
    assert before in pair[index]
    pair[index] = pair[index].replace(before, after, 1)
    with pytest.raises(ValueError, match=error):
        api.audit(*pair)


def test_prediction_barrier_and_double_gate(api, tmp_path, monkeypatch):
    source, board = sample()
    pairs = {
        "valid": (source, board),
        "no_land": (source.replace(b'<smd name="1"/>', b""), board),
        "bad_baseline": (source.replace(b'x1="-10"', b'x1="-8"'), board),
    }
    cases = {}
    for name, (sch, brd) in pairs.items():
        (tmp_path / f"{name}.sch").write_bytes(sch)
        (tmp_path / f"{name}.brd").write_bytes(brd)
        cases[name] = api.sheet.sha(sch), api.sheet.sha(brd)
    original = api.boards._inventory
    output = tmp_path / "out"

    def observed(*args):
        frozen = json.loads((output / "predictions.json").read_bytes())
        assert set(frozen["predicted"]) == set(pairs)
        return original(*args)

    monkeypatch.setattr(api.boards, "_inventory", observed)
    report = api.measure(tmp_path, cases, output)
    assert json.loads((output / "audit.json").read_bytes()) == report
    assert report["valid"]["admitted"]
    assert report["no_land"]["baseline"] == "checked"
    assert report["no_land"]["mapping"]["status"] == "refused"
    assert report["bad_baseline"]["baseline"] == "unsupported"
    assert report["bad_baseline"]["mapping"]["status"] == "matched"
    assert api.totals(report)["admitted"] == 1
    assert api.totals(report)["connected_pads"] == 5
    with pytest.raises(FileExistsError):
        api.measure(tmp_path, cases, output)
    (tmp_path / "valid.brd").write_bytes(board + b" ")
    with pytest.raises(ValueError, match="unfrozen input"):
        api.measure(tmp_path, cases, tmp_path / "bad_board")
    (tmp_path / "valid.sch").write_bytes(source + b" ")
    with pytest.raises(ValueError, match="unfrozen input"):
        api.measure(tmp_path, cases, tmp_path / "bad_sheet")


def test_public_lock_preserves_revisions_and_excludes_an_oversized_family(api):
    batch = importlib.import_module("eagle_p369")
    assert len(batch.P369) == 46
    assert set(batch.REVISIONS) - {k.split("/")[0] for k in batch.P369} == {"RPi-FabScan-HAT"}
    assert len(batch.REVISIONS) == 12
    assert all(len(bytes.fromhex(v)) == 20 for v in batch.REVISIONS.values())
    # One repeated member of the Motor Shield pair is retained, never counted
    # as a distinct layout or as a second hardware family.
    assert len({bytes.fromhex(h) for pair in batch.P369.values() for h in pair}) == 91
    assert all(len(h) == 64 for pair in batch.P369.values() for h in pair)


def test_layout_dedup_rejects_overlap_across_repositories(api, tmp_path):
    batch = importlib.import_module("eagle_p369")
    source, _ = sample()
    doc = api.ET.fromstring(source)
    for wire in doc.findall(".//segment/wire"):
        for dim in ("x", "y"):
            a, b = (str(int(wire.get(dim + suffix)) + 42) for suffix in ("1", "2"))
            wire.set(dim + "1", b)
            wire.set(dim + "2", a)
    translated = api.ET.tostring(doc)
    cases = {}
    for name, item in [
        ("one/a", source),
        ("one/b", translated),
        ("one/c", source.replace(b'x1="-10"', b'x1="-9"')),
        ("two/d", translated),
    ]:
        path = tmp_path / (name + ".sch")
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(item)
        cases[name] = (api.sheet.sha(item), "not read")
    with pytest.raises(ValueError, match="cross-project overlap"):
        batch.distinct(tmp_path, cases)
    del cases["two/d"]
    assert batch.distinct(tmp_path, cases) == {"one/b": "one/a"}
    (tmp_path / "one/a.sch").write_bytes(b"changed")
    with pytest.raises(ValueError, match="unfrozen input"):
        batch.distinct(tmp_path, cases)


def star_sample():
    source = importlib.import_module("test_eagle_four_arm").cross()
    packages = b'<packages><package name="K"><smd name="1"/></package></packages>'
    source = source.replace(b"<symbols>", packages + b"<symbols>")
    source = source.replace(b'<pin name="P"', b'<pin length="short" visible="off" name="P"')
    _, board = sample()
    board = board.replace(b'<element name="E" library="L" package="K" value=""/>', b"")
    board = board.replace(b'<contactref element="E" pad="1"/>', b"")
    return source, board


def test_batch_records_recovery_and_refusal_without_replacing_either(api, tmp_path, monkeypatch):
    batch = importlib.import_module("eagle_p369")
    source, board = star_sample()
    (tmp_path / "star.brd").write_bytes(board)
    (tmp_path / "crossing.brd").write_bytes(board)
    wire = b'\n<wire x1="8" y1="9" x2="8" y2="11" layer="91"/>\n'
    net = b'<net name="OTHER"><segment>' + wire + b"</segment></net>"
    blocked = source.replace(b"</nets>", net + b"</nets>")
    cases = {}
    for key, data in (("star", source), ("crossing", blocked)):
        (tmp_path / (key + ".sch")).write_bytes(data)
        cases[key] = api.sheet.sha(data), api.sheet.sha(board)
    monkeypatch.setattr(batch, "P369", cases)
    report = batch.run(tmp_path, tmp_path / "out")
    assert report["all"] == report["distinct"]
    assert report["all"]["natural"] == {"recovered": 1, "refused": 1}
    assert report["all"]["derived"] == {"recovered": 2}
    rows = json.loads((tmp_path / "out/audit.json").read_bytes())
    (observation,) = rows["crossing"]["natural"]
    assert observation["areas"]["incident"] == {"other_net_unmarked_interior": 1}
    assert observation["review_only"] and not observation["write_authorized"]
    assert not observation["electrical_verified"] and not observation["portable"]


@pytest.mark.parametrize("case", [9, 10])
def test_derived_controls_pin_both_states_and_require_four_leads(api, tmp_path, monkeypatch, case):
    pytest.importorskip("ezdxf")
    pytest.importorskip("pdfplumber")
    pytest.importorskip("numpy")
    acceptance = importlib.import_module("eagle_acceptance")
    projection = acceptance.eagle_projection
    key = f"p369-{case}"
    name = projection.P369_EXAMPLES[key][0]
    assert name in projection.watterott.P369
    source, board = star_sample()
    root = tmp_path / "campaign/holdout"
    folder = root / "public"
    folder.mkdir(parents=True)
    output = root / "new" / str(case)
    (folder / "star.sch").write_bytes(source)
    (folder / "star.brd").write_bytes(board)
    devices, pads, _ = api.boards._inventory(source, board)
    fixture = api.crosses.isolated_fixture(source, devices, pads)
    trial = api.crosses.four_gap_trial(*fixture, [(i, 1) for i in range(4)])
    bad, clean = map(api.sheet.sha, trial[:2])
    assert trial[1] != source
    monkeypatch.setattr(
        projection.watterott, "P369", {"star": (api.sheet.sha(source), api.sheet.sha(board))}
    )
    monkeypatch.setitem(projection.P369_EXAMPLES, key, ("star", bad, clean))
    projection.run(folder, key, output)
    assert acceptance._runs(output) == tmp_path
    original, damaged, _, _, handles, plans = acceptance._reference(root, output)
    assert (damaged, original) == trial[:2]
    assert set(handles) == {p["handle"] for p in plans} and len(handles) == 4
    with pytest.raises(ValueError, match="case not in pinned"):
        acceptance._reference(root, output, p367=True)
    with monkeypatch.context() as patch:
        patch.setattr(projection.cad, "plans_for", lambda *args: plans[:3] + plans[:1])
        with pytest.raises(ValueError, match="four independent leads"):
            acceptance._reference(root, output)
    (output / "wire-order.json").unlink()
    (output / "summary.json").unlink()
    with pytest.raises(ValueError, match="incomplete projection metadata"):
        acceptance._reference(root, output)
    for fake in (("star", "0" * 64, clean), ("star", bad, "0" * 64)):
        monkeypatch.setitem(projection.P369_EXAMPLES, key, fake)
        with pytest.raises(ValueError, match="different derived"):
            projection.replay(folder, key)
    (folder / "star.brd").write_bytes(board + b" ")
    with pytest.raises(ValueError, match="unfrozen input"):
        projection.replay(folder, key)


def test_connected_component_missing_on_a_different_revision(api):
    source, board = sample()
    board = board.replace(b'element name="A"', b'element name="X"')
    board = board.replace(b'element="A"', b'element="X"')
    with pytest.raises(ValueError, match="connected device missing on board"):
        api.audit(source, board)
