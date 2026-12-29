"""No local corpus, display engine or network required for this comparison."""

import importlib
import json
from decimal import localcontext
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_power_pages")


def sample():
    # The same library spelling occurs with and without a URN. Both pages
    # reuse coordinates but only the first sheet contains the supply pin.
    package = """<packages><package name="Q">
      <smd name="1" x="0" y="0" dx="1" dy="1" layer="1"/>
      <pad name="A" x="5" y="0" drill="1"/><pad name="B" x="6" y="0" drill="1"/>
      </package></packages>"""
    source = f"""<eagle><drawing><schematic><libraries>
      <library name="LIB" urn="site">{package}
        <symbols><symbol name="CHIP">
          <pin name="PRIVATE_RAIL" x="2" y="1" direction="pwr"/>
          <pin name="OUT" x="4" y="1" direction="io"/>
        </symbol></symbols>
        <devicesets><deviceset name="D">
          <gates><gate name="A" symbol="CHIP"/></gates>
          <devices><device name="" package="Q"><connects>
            <connect gate="A" pin="PRIVATE_RAIL" pad="1"/>
            <connect gate="A" pin="OUT" pad="A B"/>
          </connects></device></devices>
        </deviceset></devicesets>
      </library>
      <library name="LIB">
        <symbols><symbol name="SYM"><pin name="V" x="5" y="1" direction="sup"/></symbol></symbols>
        <devicesets><deviceset name="D"><gates><gate name="A" symbol="SYM"/></gates>
          <devices><device name=""/></devices>
        </deviceset></devicesets>
      </library>
      </libraries><parts>
        <part name="PRIVATE1" library="LIB" library_urn="site" deviceset="D" device=""/>
        <part name="PRIVATE2" library="LIB" library_urn="site" deviceset="D" device=""/>
        <part name="SUP" library="LIB" deviceset="D" device=""/>
      </parts><sheets>
        <sheet><instances>
          <instance part="PRIVATE1" gate="A" x="10" y="20"/>
          <instance part="SUP" gate="A" x="10" y="20"/>
        </instances><nets><net name="LINK">
          <segment><pinref part="PRIVATE1" gate="A" pin="OUT"/>
            <pinref part="SUP" gate="A" pin="V"/>
            <wire x1="14" y1="21" x2="15" y2="21" layer="91"/>
          </segment>
          <segment><label x="10" y="8" layer="95" size="1"/></segment>
        </net></nets></sheet>
        <sheet><instances><instance part="PRIVATE2" gate="A" x="10" y="20"/></instances>
          <nets><net name="LINK"><segment><pinref part="PRIVATE2" gate="A" pin="OUT"/>
          <wire x1="12" y1="21" x2="14" y2="21" layer="91"/>
          </segment></net></nets>
        </sheet>
      </sheets></schematic></drawing></eagle>"""
    board = f"""<eagle><drawing><board><libraries><library name="LIB" urn="site">
      {package}</library></libraries>
      <elements>
        <element name="PRIVATE1" library="LIB" library_urn="site" package="Q"
          x="22" y="44" rot="MR315"/>
        <element name="PRIVATE2" library="LIB" library_urn="site" package="Q" x="0" y="0"/>
      </elements>
      <signals>
        <signal name="LINK"><contactref element="PRIVATE1" pad="A"/>
          <contactref element="PRIVATE1" pad="B"/>
          <contactref element="PRIVATE2" pad="A"/><contactref element="PRIVATE2" pad="B"/>
        </signal>
        <signal name="PRIVATE_RAIL"><contactref element="PRIVATE1" pad="1"/></signal>
        <signal name="NOT_LINK"><polygon layer="1"><vertex x="0" y="0"/>
          <vertex x="0" y="2"/><vertex x="3" y="2"/></polygon></signal>
        <signal name="UNUSED"/>
      </signals></board></drawing></eagle>"""
    return source.encode(), board.encode()


def register(api, monkeypatch, *pairs):
    monkeypatch.setattr(api, "P391", {str(i): tuple(map(api.sha, p)) for i, p in enumerate(pairs)})


def changed(index, old, new):
    pair = list(sample())
    assert old.encode() in pair[index]
    pair[index] = pair[index].replace(old.encode(), new.encode(), 1)
    return tuple(pair)


def test_immutable_pair_identity_before_parse(api, monkeypatch):
    assert len(api.P391) == 3 and len({v for pair in api.P391.values() for v in pair}) == 6
    source, board = sample()
    with pytest.raises(ValueError, match="unregistered"):
        api.inspect(source, board)
    register(api, monkeypatch, (source, board), (source + b" ", board + b" "))

    def no_parse(*args):
        pytest.fail("unexpected XML parsing")

    monkeypatch.setattr(api.contacts, "_document", no_parse)
    for pair in (
        (source, board + b" "),
        (source + b" ", board),
        (board, source),
        (bytearray(source), board),
        (None, board),
        (b"", board),
        (source, b"x" * (2**21 + 1)),
    ):
        with pytest.raises(ValueError, match="unregistered"):
            api.inspect(*pair)


def test_supported_observations_remain_refused(api, monkeypatch):
    pair = sample()
    register(api, monkeypatch, pair)
    with pytest.raises(ValueError, match="expected one sheet"):
        api.lands.audit(*pair)
    with localcontext() as ctx:
        ctx.prec = 2
        report = api.inspect(*pair)
    assert report == api.inspect(*pair)
    assert json.loads(json.dumps(report)) == report
    assert "PRIVATE" not in json.dumps(report)
    assert report == {
        "mapping": {"status": "refused", "reason": "expected one sheet"},
        "status": "power_discrepancy",
        "counts": {
            "explicit_contacts": 4,
            "board_contacts": 5,
            "matched_contacts": 4,
            "board_only": 1,
            "schematic_only": 0,
            "signal_conflicts": 0,
            "single_reference": 1,
            "shared_signal": 0,
            "other_board_only": 0,
        },
        "details": [
            {
                "kind": "single_reference",
                "direction": "pwr",
                "signal_elements": {"contactref": 1},
                "explicit_schematic_reference": False,
                "schematic_wire_at_anchor": False,
                "schematic_junction_at_anchor": False,
                "schematic_label_at_anchor": False,
                "non_orthogonal_board_rotation": True,
            }
        ],
        "pages": {
            "sheets": 2,
            "cross_page_nets": 1,
            "pinrefs": 3,
            "supply_refs": 1,
            "multi_pad_pins": 2,
            "package_checks": 2,
            "label_only_segments": 1,
            "empty_signals": 1,
            "contour_only_signals": 1,
            "board_geometry_verified": False,
        },
        "review_only": True,
        "write_authorized": False,
        "physical_continuity_verified": False,
        "pour_verified": False,
    }
    with pytest.raises(ValueError, match="expected one sheet"):
        api.lands.audit(*pair)


def test_explicit_lone_power_contact_is_not_a_discrepancy_or_admission(api, monkeypatch):
    pair = changed(
        0,
        "</nets>",
        '<net name="PRIVATE_RAIL"><segment>'
        '<pinref part="PRIVATE1" gate="A" pin="PRIVATE_RAIL"/></segment></net></nets>',
    )
    register(api, monkeypatch, pair)
    report = api.inspect(*pair)
    assert report["mapping"]["status"] == "refused"
    assert report["status"] == "explicit_match"
    assert report["details"] == []
    assert report["counts"]["matched_contacts"] == report["counts"]["board_contacts"] == 5
    assert report["counts"]["single_reference"] == 0
    assert report["pages"]["board_geometry_verified"] is False
    assert report["write_authorized"] is False


def test_mirrored_pin_uses_only_its_sheet_and_exact_coordinates(api, monkeypatch):
    source, board = changed(0, 'x="10" y="20"/>', 'x="14" y="20" rot="MR0"/>')
    near = source.replace(b'x1="14" y1="21"', b'x1="11" y1="21.000000001"')
    hit = near.replace(b"21.000000001", b"21")
    register(api, monkeypatch, (near, board), (hit, board))
    with localcontext() as ctx:
        ctx.prec = 2
        assert api.inspect(near, board)["counts"]["single_reference"] == 1
        with pytest.raises(ValueError, match="unsupported multi-sheet evidence"):
            api.inspect(hit, board)


def test_shared_signal_does_not_become_a_lone_contact(api, monkeypatch):
    source, board = sample()
    # Keep the power pin and signal names identical, but put the extra pad
    # on a signal that has other, explicit references on two different sheets.
    source = source.replace(b'pin="PRIVATE_RAIL"', b'pin="LINK"').replace(
        b'name="PRIVATE_RAIL"', b'name="LINK"'
    )
    board = board.replace(
        b'<signal name="PRIVATE_RAIL"><contactref element="PRIVATE1" pad="1"/></signal>', b""
    ).replace(b"</signal>", b'<contactref element="PRIVATE1" pad="1"/></signal>', 1)
    register(api, monkeypatch, (source, board))
    with pytest.raises(ValueError, match="unsupported multi-sheet evidence"):
        api.inspect(source, board)


@pytest.mark.parametrize("split", [False, True])
def test_gates_of_one_part_cannot_be_split_across_sheets(api, monkeypatch, split):
    source, board = sample()
    source = source.replace(b"</symbols>", b'<symbol name="EMPTY"/></symbols>', 1)
    source = source.replace(b"</gates>", b'<gate name="OPTION" symbol="EMPTY"/></gates>', 1)
    first, middle, end = source.split(b"</instances>")
    extra = b'<instance part="PRIVATE1" gate="OPTION" x="10" y="20"/>'
    middle += b'<instance part="PRIVATE2" gate="OPTION" x="10" y="20"/>'
    combined = b"</instances>".join((first + extra, middle, end))
    split_pair = b"</instances>".join((first, middle + extra, end))
    pair = (split_pair if split else combined), board
    register(api, monkeypatch, pair)
    if split:
        with pytest.raises(ValueError, match="unsupported multi-sheet evidence"):
            api.inspect(*pair)
    else:
        assert api.inspect(*pair)["counts"]["single_reference"] == 1


@pytest.mark.parametrize(
    ("index", "old", "new"),
    [
        (0, "<eagle>", "<!DOCTYPE eagle [<!ENTITY a 'PRIVATE'>]><eagle>"),
        (1, "<board>", "<board><contactref element='PRIVATE1' pad='1'/>"),
        (1, "<board>", "<board><sheets><sheet/></sheets>"),
        (0, "<schematic>", "<schematic><signals/>"),
        (0, "<schematic>", "<schematic><module/>"),
        (0, "<sheets>", "<sheets><sheet/><sheet/><sheet/>"),
        (0, "<sheet>", "<sheet><moduleinst/>"),
        (0, "<sheet>", "<sheet><bus/>"),
        (0, "<sheet>", "<sheet><variantdef/>"),
        (0, 'name="CHIP"', 'name="OTHER"'),
        (0, 'gate="A" pin="OUT" pad=', 'gate="B" pin="OUT" pad='),
        (0, 'name="OUT" x=', 'name="MISSING" x='),
        (0, 'pin="OUT" pad="A B"', 'pin="OUT" pad="A A"'),
        (0, 'pin="OUT" pad="A B"', 'pin="OUT" pad="A B 1"'),
        (0, 'pad="A B"', 'pad="A Z"'),
        (0, 'direction="sup"', 'direction="io"'),
        (0, 'direction="pwr"', 'direction="sup"'),
        (0, 'x="4" y="1"', 'x="2" y="1"'),
        (
            0,
            '<sheet><instances><instance part="PRIVATE2"',
            '<sheet><instances><instance part="PRIVATE1" gate="A" x="0" y="1"/>'
            '<instance part="PRIVATE2"',
        ),
        (0, 'part="PRIVATE2" gate="A" pin="OUT"', 'part="PRIVATE1" gate="A" pin="PRIVATE_RAIL"'),
        (0, 'part="PRIVATE1" gate="A" pin="OUT"', 'part="PRIVATE2" gate="A" pin="PRIVATE_RAIL"'),
        (0, 'part="PRIVATE2" gate="A" pin="OUT"', 'part="PRIVATE2" gate="B" pin="OUT"'),
        (0, 'part="PRIVATE2" gate="A" pin="OUT"', 'part="PRIVATE2" gate="A" pin="TYPO"'),
        (0, "</segment>", '<pinref part="PRIVATE1" gate="A" pin="OUT"/></segment>'),
        (0, "</nets>", '<net name="LINK"/></nets>'),
        (0, 'name="LINK"', 'name="link"'),
        (0, 'name="LINK"', 'name="LINK" class="1"'),
        (0, "</libraries>", '<library name="LIB" urn="site"/></libraries>'),
        (0, "</libraries>", '<library name="lib" urn="SITE"/></libraries>'),
        (0, "</instances>", '<instance part="SUP" gate="A" x="0" y="0"/></instances>'),
        (0, "</segment>", '<pinref part="SUP" gate="A" pin="V"/></segment>'),
        (0, 'layer="91"', 'layer="98"'),
        (0, 'x="10" y="8"', 'x="12" y="21"'),
        (0, 'x1="14"', 'x1="11"'),
        (0, 'x1="14"', 'x1="14" curve="15"'),
        (0, "</segment>", '<junction x="12" y="21"/></segment>'),
        (
            0,
            "</net>",
            '<segment><wire x1="20" y1="30" x2="23" y2="30" layer="91"/></segment></net>',
        ),
        (1, 'library_urn="site"', 'library_urn="wrong"'),
        (1, 'package="Q"', 'package="R"'),
        (1, 'rot="MR315"', 'rot="Runknown"'),
        (1, 'dx="1"', 'dx="2"'),
        (1, 'name="PRIVATE1" library=', 'name="private1" library='),
        (1, '<contactref element="PRIVATE2" pad="B"/>', ""),
        (
            1,
            '<contactref element="PRIVATE2" pad="B"/>',
            '</signal><signal name="OTHER"><contactref element="PRIVATE2" pad="B"/>',
        ),
        (1, 'name="PRIVATE_RAIL"', 'name="ALIAS"'),
        (1, '<signal name="PRIVATE_RAIL">', '<signal name="PRIVATE_RAIL"><via/>'),
        (1, '<signal name="PRIVATE_RAIL">', '<signal name="PRIVATE_RAIL"><wire/>'),
        (1, '<signal name="PRIVATE_RAIL">', '<signal name="PRIVATE_RAIL"><polygon/>'),
        (1, '<signal name="PRIVATE_RAIL">', '<signal name="PRIVATE_RAIL"><unknown/>'),
        (
            1,
            '<signal name="PRIVATE_RAIL">',
            '<signal name="PRIVATE_RAIL"><contactref element="PRIVATE2" pad="1"/>',
        ),
        (1, "</signals>", '<signal name="LINK"/></signals>'),
        (1, "</signals>", '<signal name="link"/></signals>'),
        (1, "</signal>", '<contactref element="PRIVATE1" pad="A"/></signal>'),
        (1, "</signal>", '<contactref element="PRIVATE2" pad="1"/></signal>'),
        (1, "</signal>", '<contactref element="PRIVATE1" pad="NEVER"/></signal>'),
        (1, "</signals>", '<signal name="OTHER"><wire/></signal></signals>'),
    ],
)
def test_rejects_invalid_xml_even_with_matching_registered_hashes(
    api, monkeypatch, index, old, new
):
    pair = changed(index, old, new)
    register(api, monkeypatch, pair)
    with pytest.raises(ValueError, match="^unsupported multi-sheet evidence$"):
        api.inspect(*pair)


@pytest.mark.parametrize("changed_reason", [False, True])
def test_rejects_different_baseline_behavior(api, monkeypatch, changed_reason):
    pair = sample()
    register(api, monkeypatch, pair)

    def different(*args):
        if changed_reason:
            raise ValueError("PRIVATE")
        return {"status": "matched"}

    monkeypatch.setattr(api.lands, "audit", different)
    with pytest.raises(ValueError, match="^unsupported multi-sheet evidence$"):
        api.inspect(*pair)
