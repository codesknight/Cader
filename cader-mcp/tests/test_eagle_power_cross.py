"""A supply cross is a different hypothesis from a four-device star."""

import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_four_arm")


def supplied():
    return b"""<eagle><drawing><schematic><libraries><library name="L"><symbols>
<symbol name="chip"><pin name="a" x="0" y="0"/><pin name="b" x="0" y="5"/>
<pin name="c" x="0" y="-5"/></symbol>
<symbol name="peer"><pin name="p" x="0" y="0"/></symbol>
<symbol name="power"><pin name="PWR" x="0" y="0" direction="sup"/></symbol>
</symbols><devicesets>
<deviceset name="chip"><gates><gate name="g" symbol="chip"/></gates>
<devices><device name="" package="K"><connects>
<connect gate="g" pin="a" pad="1"/><connect gate="g" pin="b" pad="2"/>
<connect gate="g" pin="c" pad="3"/></connects></device></devices></deviceset>
<deviceset name="peer"><gates><gate name="g" symbol="peer"/></gates>
<devices><device name="" package="K"><connects>
<connect gate="g" pin="p" pad="1"/></connects></device></devices></deviceset>
<deviceset name="power"><gates><gate name="g" symbol="power"/></gates>
<devices><device name=""/></devices></deviceset></devicesets></library></libraries>
<parts><part name="A" library="L" deviceset="chip" device=""/>
<part name="B" library="L" deviceset="peer" device=""/>
<part name="C" library="L" deviceset="peer" device=""/>
<part name="S" library="L" deviceset="power" device=""/>
<part name="T" library="L" deviceset="power" device=""/>
<part name="U" library="L" deviceset="power" device=""/></parts>
<sheets><sheet><instances>
<instance part="A" gate="g" x="5" y="0"/><instance part="S" gate="g" x="-5" y="0"/>
<instance part="B" gate="g" x="20" y="0"/><instance part="T" gate="g" x="25" y="0"/>
<instance part="C" gate="g" x="30" y="0"/><instance part="U" gate="g" x="35" y="0"/>
</instances><nets><net name="PWR"><segment>
<pinref part="A" gate="g" pin="a"/><pinref part="A" gate="g" pin="b"/>
<pinref part="A" gate="g" pin="c"/><pinref part="S" gate="g" pin="PWR"/>
<wire x1="5" y1="0" x2="0" y2="0" layer="91"/>
<wire x1="0" y1="0" x2="-5" y2="0" layer="91"/>
<wire x1="5" y1="5" x2="0" y2="5" layer="91"/>
<wire x1="0" y1="5" x2="0" y2="0" layer="91"/>
<wire x1="5" y1="-5" x2="0" y2="-5" layer="91"/>
<wire x1="0" y1="-5" x2="0" y2="0" layer="91"/>
<junction x="0" y="0"/>
</segment><segment>
<pinref part="B" gate="g" pin="p"/><pinref part="T" gate="g" pin="PWR"/>
<wire x1="20" y1="0" x2="25" y2="0" layer="91"/>
</segment><segment>
<pinref part="C" gate="g" pin="p"/><pinref part="U" gate="g" pin="PWR"/>
<wire x1="30" y1="0" x2="35" y2="0" layer="91"/>
</segment></net></nets></sheet></sheets></schematic></drawing></eagle>"""


def test_cross_with_two_bends_reaches_exact_board_net(api):
    source = supplied()
    devices, pads = api.boards.predict(source)
    snapshot = api.sheet.inspect_sheet(source, devices, pads)
    ((ordinal, arms),) = api.bare_crosses(snapshot)
    assert ordinal == 0 and arms == [(0, 1), (1, 0), (3, 1), (5, 1)]
    damaged, fixed, _, _, edits, before, after = api.four_gap_trial(source, devices, pads, arms)
    assert fixed == source and len(edits) == 4 and damaged != source
    assert len(before["missing"]) == 9 and after["matched_pairs"] == 10
    assert api.first_network(pads) is None


@pytest.mark.parametrize(
    "change",
    [
        "remote_label",
        "local_label",
        "extra_junction",
        "remote_crossing",
        "local_crossing",
        "extra_pin",
        "repeated_supply",
        "wrong_supply",
        "wrong_board",
        "unmarked_bend",
    ],
)
def test_single_device_cross_requires_clear_complete_paths_and_independent_peers(api, change):
    source = supplied()
    devices, pads = api.boards.predict(source)
    data, *_ = api.four_gap_trial(source, devices, pads, [(0, 1), (1, 0), (3, 1), (5, 1)])
    if change == "remote_label":
        data = data.replace(b'<pinref part="U" gate="g" pin="PWR"/>', b'<label x="35" y="0"/>')
    if change == "local_label":
        data = data.replace(b'<pinref part="S" gate="g" pin="PWR"/>', b'<label x="-5" y="0"/>')
    if change == "extra_junction":
        data = data.replace(b'<junction x="0" y="0"/>', b'<junction x="0" y="0"/>' * 2)
    if change in {"local_crossing", "remote_crossing"}:
        x, y = (2, 5) if change == "local_crossing" else (32, 0)
        wire = f'<wire x1="{x}" y1="{y - 1}" x2="{x}" y2="{y + 1}" layer="91"/>'
        data = data.replace(b"</net>", f"<segment>{wire}</segment></net>".encode())
    if change in {"extra_pin", "repeated_supply"}:
        x, y = (-10, 0) if change == "repeated_supply" else (-3, 5)
        pin = f'<pin name="unused" x="{x}" y="{y}"/>'
        data = data.replace(b'<symbol name="chip">', b'<symbol name="chip">' + pin.encode())
    if change == "wrong_supply":
        data = data.replace(b'<net name="PWR">', b'<net name="wrong">')
    if change == "wrong_board":
        pads["A", "2"] = "different"
    if change == "unmarked_bend":
        data = data.replace(b'x2="0" y2="5"', b'x2="1" y2="5"')
    with pytest.raises(ValueError):
        api.sheet.repair(data, devices, pads, api.Decimal("0.6"))


def test_distinguish_repositioned_symbols_from_original_layout(api):
    raw = importlib.import_module("test_eagle_four_arm").cross()
    devices, pads = api.boards.predict(raw)
    row = api._score(raw, devices, pads)
    assert row["natural"][0]["status"] == row["derived"]["status"] == "recovered"
    assert row["natural"][0]["damaged"] != row["derived"]["damaged"]


def test_prediction_barrier_and_invalid_board_stay_visible(api, monkeypatch, tmp_path):
    data = supplied()
    manifest = {}
    for name in ("a", "b"):
        (tmp_path / (name + ".sch")).write_bytes(data)
        (tmp_path / (name + ".brd")).write_bytes(b"<wrong/>")
        manifest[name] = api.sheet.sha(data), api.sheet.sha(b"<wrong/>")
    raw = api.sheet.read
    output = tmp_path / "trial"

    def checked(path):
        if path.suffix == ".brd":
            saved = json.loads((output / "predictions.json").read_bytes())
            assert saved["predicted"].keys() == manifest.keys()
        return raw(path)

    monkeypatch.setattr(api.boards, "read", checked)
    results = api.measure(tmp_path, manifest, output)
    assert len(results) == 2 and all(t["status"] == "unsupported" for t in results.values())
    with pytest.raises(FileExistsError):
        api.measure(tmp_path, manifest, output)
