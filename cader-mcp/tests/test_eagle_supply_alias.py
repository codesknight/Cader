"""Synthetic supply-name conflict controls. No registered artwork is required."""

import importlib
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

SCOPE = {
    "review_only": True,
    "write_authorized": False,
    "repair_authorized": False,
    "engineering_verified": False,
    "electrical_verified": False,
    "alias_verified": False,
    "baseline_admitted": False,
}
REFUSED = {**SCOPE, "status": "refused"}


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_supply_alias")


def pair():
    # Only the schematic carries the nonphysical supply markers and label.
    packages = """<packages><package name="K">
    <smd name="1" x="0" y="0" dx="1" dy="1" layer="1"/>
    </package></packages>"""
    library = f"""<library name="L">{packages}<symbols>
    <symbol name="K"><pin name="P" x="0" y="0"/></symbol>
    <symbol name="S"><pin name="RAIL" direction="sup" visible="off" x="0" y="0"/>
    <text x="0" y="1" size="1" layer="96">&gt;VALUE</text></symbol></symbols>
    <devicesets>
    <deviceset name="K"><gates><gate name="G" symbol="K"/></gates>
    <devices><device name="" package="K"><connects>
    <connect gate="G" pin="P" pad="1"/></connects></device></devices></deviceset>
    <deviceset name="RAIL"><gates><gate name="G" symbol="S"/></gates>
    <devices><device name=""/></devices></deviceset></devicesets></library>"""
    points = {"A": (10, 0), "B": (0, 10), "C": (10, 10), "D": (10, 20)}
    parts = "".join(f'<part name="{k}" library="L" deviceset="K" device=""/>' for k in points)
    instances = "".join(
        f'<instance part="{k}" gate="G" x="{x}" y="{y}"/>' for k, (x, y) in points.items()
    )
    elements = "".join(
        f'<element name="{k}" library="L" package="K" value="" x="{x}" y="{y}"/>'
        for k, (x, y) in points.items()
    )
    source = f"""<eagle><drawing><schematic><libraries>{library}</libraries>
    <parts>{parts}<part name="Local" library="L" deviceset="RAIL" device="" value="Secret"/>
    <part name="Peer" library="L" deviceset="RAIL" device=""/></parts>
    <sheets><sheet><instances>{instances}
    <instance part="Local" gate="G" x="0" y="0" smashed="yes">
    <attribute name="VALUE" x="0" y="1" size="1" layer="96"/></instance>
    <instance part="Peer" gate="G" x="0" y="20"/></instances>
    <nets><net name="Secret">
    <segment><pinref part="Local" gate="G" pin="RAIL"/><pinref part="A" gate="G" pin="P"/>
    <wire x1="0" y1="0" x2="10" y2="0" width="0.15" layer="91"/></segment>
    <segment><pinref part="B" gate="G" pin="P"/><pinref part="C" gate="G" pin="P"/>
    <wire x1="0" y1="10" x2="10" y2="10" width="0.15" layer="91"/>
    <label x="5" y="10" size="1" layer="95"/></segment></net>
    <net name="RAIL">
    <segment><pinref part="Peer" gate="G" pin="RAIL"/><pinref part="D" gate="G" pin="P"/>
    <wire x1="0" y1="20" x2="10" y2="20" width="0.15" layer="91"/></segment></net>
    </nets></sheet></sheets></schematic></drawing></eagle>"""
    board = f"""<eagle><drawing><board><libraries><library name="L">{packages}</library></libraries>
    <elements>{elements}</elements><signals>
    <signal name="Secret"><contactref element="A" pad="1"/>
    <contactref element="B" pad="1"/><contactref element="C" pad="1"/></signal>
    <signal name="RAIL"><contactref element="D" pad="1"/></signal>
    </signals></board></drawing></eagle>"""
    return source.encode(), board.encode()


def register(api, monkeypatch, source, board):
    monkeypatch.setattr(api, "SOURCE_SHA256", api.sha(source))
    monkeypatch.setattr(api, "BOARD_SHA256", api.sha(board))


def test_differences_and_refusal_are_separate(api, monkeypatch):
    source, board = pair()
    assert api.inspect(source, board) == REFUSED
    register(api, monkeypatch, source, board)
    assert api.inspect(source, board) == {
        **SCOPE,
        "status": "counted",
        "baseline": "wrong_supply",
        "supply_references": 2,
        "conflicting_references": 1,
        "same_symbol_controls": 1,
        "local_pads": 1,
        "remote_pads": 2,
        "default_pads": 1,
        "connected_devices": 4,
        "connected_pins": 4,
        "multi_pad_pins": 0,
        "connected_pads": 4,
        "signals": 2,
        "terminal_pairs": 3,
        "default_missing_pairs": 2,
        "default_extra_pairs": 1,
        "merged_extra_pairs": 3,
        "isolated_missing_pairs": 2,
        "indistinguishable_variants": 4,
    }
    with pytest.raises(ValueError, match="^wrong supply$"):
        api.boards.predict(source)


def test_registered_bytes_only_and_source_first(api, monkeypatch):
    source, board = pair()
    register(api, monkeypatch, source, board)
    hashes = []

    def checked(raw):
        hashes.append(raw)
        return api.sheet.sha(raw)

    monkeypatch.setattr(api, "sha", checked)
    assert api.inspect(source + b" ", board) == REFUSED
    assert hashes == [source + b" "]
    assert api.inspect(source, board + b" ") == REFUSED
    assert hashes[1:] == [source, board + b" "]
    assert api.inspect(bytearray(source), board) == REFUSED
    assert api.inspect(source, memoryview(board)) == REFUSED
    invalid = source.replace(b'value="Secret"', b'value="Other"')
    register(api, monkeypatch, invalid, board)
    hashes.clear()
    assert api.inspect(invalid, board) == REFUSED
    assert hashes == [invalid]


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (b' value="Secret"', b""),
        (b'value="Secret"', b'value="RAIL"'),
        (b'<attribute name="VALUE" x="0" y="1" size="1" layer="96"/>', b""),
        (b'<label x="5"', b'<label x="15"'),
    ],
)
def test_identical_board_assignment_cannot_supply_missing_markers(api, monkeypatch, old, new):
    source, board = pair()
    variant = source.replace(old, new)
    assert variant != source
    assert api.lands.audit(variant, board) == api.lands.audit(source, board)
    register(api, monkeypatch, variant, board)
    assert api.inspect(variant, board) == REFUSED


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (b'visible="off"', b'visible="both"'),
        (b"&gt;VALUE", b"&gt;NAME"),
        (b'<attribute name="VALUE"', b'<attribute name="VALUE" value="Secret"'),
        (b'<attribute name="VALUE"', b'<attribute name="VALUE" display="off"'),
        (b'<attribute name="VALUE" x="0"', b'<attribute name="VALUE"'),
        (b'<label x="5" y="10" size="1"', b'<label x="5" y="10" size="0"'),
        (b'<label x="5"', b'<label xref="yes" x="5"'),
        (b'layer="95"', b'layer="96"'),
        (b'x2="10" y2="0"', b'x2="9" y2="0"'),
        (b'layer="91"', b'layer="90"'),
        (b'<net name="RAIL">', b'<net name="Different">'),
        (b'<pinref part="Peer" gate="G" pin="RAIL"/>', b""),
        (b'<part name="Peer"', b'<part value="RAIL" name="Peer"'),
        (b'<pinref part="D"', b'<pinref part="A"'),
        (b"</nets>", b'<net name="secret"/></nets>'),
        (b"<eagle>", b"<!DOCTYPE test><eagle>"),
    ],
)
def test_unsupported_source_with_matching_hash_is_still_refused(api, monkeypatch, old, new):
    source, board = pair()
    variant = source.replace(old, new)
    assert variant != source
    register(api, monkeypatch, variant, board)
    assert api.inspect(variant, board) == REFUSED


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (b'<signal name="Secret">', b'<signal name="Other">'),
        (b'<contactref element="D" pad="1"/>', b""),
        (b'<contactref element="C"', b'<contactref element="B"'),
        (b'<smd name="1"', b'<smd name="2"'),
        (b"</signals>", b'<signal name="Secret"/></signals>'),
    ],
)
def test_board_disagreement_does_not_select_another_hypothesis(api, monkeypatch, old, new):
    source, board = pair()
    variant = board.replace(old, new)
    assert variant != board
    register(api, monkeypatch, source, variant)
    assert api.inspect(source, variant) == REFUSED


@pytest.mark.parametrize("hypothesis", [1, 2, 3])
def test_board_that_matches_a_counterfactual_cannot_override_the_source(
    api, monkeypatch, hypothesis
):
    source, board = pair()
    root = ET.fromstring(board)
    signals = root.find("drawing/board/signals")
    carrier, default = signals
    target = ET.SubElement(signals, "signal", name="Detached") if hypothesis == 3 else default
    for contact in list(carrier)[: 3 if hypothesis == 2 else 1]:
        carrier.remove(contact)
        target.append(contact)
    board = ET.tostring(root)
    _, alternatives, _, _ = api._source(source)
    _, actual, _ = api.boards._inventory(source, board)
    assert api.sheet.pairs(actual) == api.sheet.pairs(alternatives[hypothesis])
    register(api, monkeypatch, source, board)
    assert api.inspect(source, board) == REFUSED


@pytest.mark.parametrize("change_pin", [False, True])
def test_same_name_control_across_library_revisions_needs_same_definition(
    api, monkeypatch, change_pin
):
    source, board = pair()
    root = ET.fromstring(source)
    sch = root.find("drawing/schematic")
    library = sch.find("libraries/library")
    peer = ET.fromstring(ET.tostring(library))
    peer.set("urn", "revision")
    peer.find("devicesets/deviceset[@name='RAIL']").set("library_version", "2")
    peer.find("symbols/symbol[@name='S']").set("urn", "revision-symbol")
    sch.find("libraries").append(peer)
    sch.find("parts/part[@name='Peer']").set("library_urn", "revision")
    if change_pin:
        peer.find("symbols/symbol[@name='S']/pin").set("visible", "both")
    source = ET.tostring(root)
    register(api, monkeypatch, source, board)
    result = api.inspect(source, board)
    if change_pin:
        assert result == REFUSED
    else:
        assert result["same_symbol_controls"] == 1


@pytest.mark.parametrize("gate", ["predict", "inspect_sheet"])
def test_old_decision_is_mandatory_even_if_all_terminal_pairs_match(api, monkeypatch, gate):
    source, board = pair()
    register(api, monkeypatch, source, board)
    monkeypatch.setattr(api.boards if gate == "predict" else api.sheet, gate, lambda *_: None)
    assert api.inspect(source, board) == REFUSED


def test_repeating_one_negative_control_is_insufficient(api, monkeypatch):
    source, board = pair()
    register(api, monkeypatch, source, board)
    first = next(api._variants(source, *api._source(source)[-1]))
    monkeypatch.setattr(api, "_variants", lambda *_: [first] * 4)
    assert api.inspect(source, board) == REFUSED
