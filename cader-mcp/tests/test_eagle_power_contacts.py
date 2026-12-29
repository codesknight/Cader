"""Synthetic XML only. No original designs, predictor, CAD or plots required."""

import importlib
import json
import xml.etree.ElementTree as ET
from decimal import Context, Decimal, Inexact, localcontext
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_power_contacts")


def sample():
    pads = ("BIAS", "RET", "R1", "R2")
    package = (
        '<packages><package name="PK">'
        + "".join(f'<pad name="{p}" x="{i}" y="0" drill="1"/>' for i, p in enumerate(pads))
        + "</package></packages>"
    )
    pins = "".join(f'<pin name="{p}" x="{i}" y="0" direction="pwr"/>' for i, p in enumerate(pads))
    links = "".join(f'<connect gate="A" pin="{p}" pad="{p}"/>' for p in pads)
    start = '<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE eagle SYSTEM "eagle.dtd">\n'
    source = f"""{start}<eagle><drawing><schematic>
        <libraries><library name="PRIVATE_LIB" urn="local">{package}
        <symbols><symbol name="S">{pins}</symbol></symbols>
        <devicesets><deviceset name="D"><gates><gate name="A" symbol="S"/></gates>
        <devices><device name="" package="PK"><connects>{links}</connects></device></devices>
        </deviceset></devicesets></library></libraries>
        <parts><part name="PRIVATE" library="PRIVATE_LIB" library_urn="local"
            deviceset="D" device=""/></parts><sheets><sheet>
        <instances><instance part="PRIVATE" gate="A" x="10" y="10"/></instances>
        <nets><net name="RET"><segment>
        <pinref part="PRIVATE" gate="A" pin="R1"/><pinref part="PRIVATE" gate="A" pin="R2"/>
        <wire x1="12" y1="10" x2="13" y2="10" layer="91"/>
        </segment></net></nets></sheet></sheets></schematic></drawing></eagle>"""
    board = f"""{start}<eagle><drawing><board>
        <libraries><library name="PRIVATE_LIB" urn="local">{package}</library></libraries>
        <elements><element name="PRIVATE" library="PRIVATE_LIB" library_urn="local"
            package="PK" x="100" y="100"/></elements>
        <signals><signal name="BIAS"><contactref element="PRIVATE" pad="BIAS"/></signal>
        <signal name="RET"><contactref element="PRIVATE" pad="R1"/>
        <contactref element="PRIVATE" pad="R2"/><contactref element="PRIVATE" pad="RET"/>
        <wire x1="100" y1="101" x2="101" y2="101" layer="16" width="0.2"/>
        <polygon layer="16"><vertex x="99" y="99"/><vertex x="104" y="99"/>
        <vertex x="104" y="102"/><vertex x="99" y="102"/></polygon>
        <polygon layer="1"><vertex x="95" y="98"/><vertex x="94" y="98"/>
        <vertex x="95" y="96"/></polygon></signal></signals>
        </board></drawing></eagle>"""
    return source.encode(), board.encode()


def check(api, pair):
    report = api.inspect(*pair)
    assert report["review_only"] is True
    assert report["write_authorized"] is False
    assert report["physical_continuity_verified"] is False
    assert report["pour_verified"] is False
    text = json.dumps(report)
    assert "PRIVATE" not in text and "BIAS" not in text
    assert json.loads(text) == report
    return report


def mutate(index, old, new):
    pair = list(sample())
    assert old in pair[index]
    pair[index] = pair[index].replace(old, new, 1)
    return pair


def test_non_ground_shared_signal_and_single_are_observations_only(api, monkeypatch):
    def forbidden(*args):
        pytest.fail("this audit may not use the predictor or normal inventory")

    monkeypatch.setattr(api.lands.boards, "predict", forbidden)
    monkeypatch.setattr(api.lands.boards, "_inventory", forbidden)
    pair = sample()
    with pytest.raises(ValueError, match="pin-to-signal mismatch"):
        api.lands.audit(*pair)
    with localcontext() as context:
        context.prec = 2
        report = check(api, pair)
    assert report["mapping"] == {"status": "refused", "reason": "pin-to-signal mismatch"}
    assert report["status"] == "power_discrepancy"
    assert report["counts"] == {
        "explicit_contacts": 2,
        "board_contacts": 4,
        "matched_contacts": 2,
        "board_only": 2,
        "schematic_only": 0,
        "signal_conflicts": 0,
        "single_reference": 1,
        "shared_signal": 1,
        "other_board_only": 0,
    }
    single, shared = report["details"]
    assert single["kind"] == "single_reference" and single["signal_elements"] == {"contactref": 1}
    assert single["inside_contour"] == {} and single["controls"] == []
    assert shared["kind"] == "shared_signal" and shared["other_explicit_contacts"] == 2
    assert shared["signal_elements"] == {"contactref": 3, "wire": 1, "polygon": 2}
    assert len(shared["controls"]) == 2
    for item in [shared, *shared["controls"]]:
        assert item["inside_contour"] == {"1": False, "16": True}
        assert item["board_wire_end_at_center"] is False
        assert item["explicit_schematic_reference"] is (item is not shared)
        assert item["schematic_wire_at_anchor"] is (item is not shared)
    assert report == check(api, pair)
    with pytest.raises(ValueError, match="pin-to-signal mismatch"):
        api.lands.audit(*pair)


def test_matched_remains_matched_and_explicit_power_is_not_extra(api):
    source, board = sample()
    source = source.replace(b"</segment>", b'<pinref part="PRIVATE" gate="A" pin="RET"/></segment>')
    source = source.replace(
        b"</nets>",
        b'<net name="BIAS"><segment>'
        b'<pinref part="PRIVATE" gate="A" pin="BIAS"/></segment></net></nets>',
    )
    report = check(api, (source, board))
    assert report["mapping"] == api.lands.audit(source, board)
    assert report["status"] == "matched" and not report["details"]
    assert report["counts"]["matched_contacts"] == 4
    assert report["counts"]["board_only"] == 0


def test_perpendicular_placement_and_lone_discrepancy(api):
    source, board = sample()
    source = source.replace(b"<instance ", b'<instance rot="R90" ')
    source = source.replace(b'x1="12" y1="10" x2="13" y2="10"', b'x1="10" y1="12" x2="10" y2="13"')
    board = board.replace(b'<contactref element="PRIVATE" pad="RET"/>', b"")
    report = check(api, (source, board))
    assert report["status"] == "power_discrepancy"
    assert report["counts"]["board_only"] == report["counts"]["single_reference"] == 1
    assert report["counts"]["matched_contacts"] == 2


def test_removing_a_same_name_explicit_pin_cannot_erase_the_wire(api):
    source, board = sample()
    source = source.replace(
        b"</segment>", b'<wire x1="11" y1="10" x2="12" y2="10" layer="91"/></segment>'
    )
    pin = b'<pinref part="PRIVATE" gate="A" pin="RET"/>'
    intact = source.replace(b"</segment>", pin + b"</segment>")
    assert check(api, (intact, board))["counts"]["single_reference"] == 1
    report = check(api, (intact.replace(pin, b""), board))
    assert report["counts"]["shared_signal"] == 0
    assert report["counts"]["other_board_only"] == 1
    assert report["status"] == "other_discrepancy"


@pytest.mark.parametrize(
    ("index", "old", "new"),
    [
        (0, b'direction="pwr"', b'direction="sup"'),
        (0, b'direction="pwr"', b'direction="in"'),
        (0, b'pin="BIAS" pad="BIAS"', b'pin="BIAS" pad="BIAS RET"'),
        (0, b"</connects>", b'<connect gate="A" pin="X" pad="BIAS"/></connects>'),
        (0, b'pin name="BIAS"', b'pin name="ALIAS"'),
        (0, b'pin="BIAS" pad=', b'pin="UNKNOWN" pad='),
        (0, b'<connect gate="A"', b'<connect gate="UNPLACED"'),
        (0, b'pad name="BIAS" x="0"', b'pad name="BIAS" x="-1"'),
        (1, b'pad name="BIAS"', b'smd name="BIAS"'),
        (1, b'<signal name="BIAS">', b'<signal name="bias">'),
        (1, b'<signal name="BIAS">', b'<signal name="BIAS"><via x="0" y="0"/>'),
        (1, b"</signals>", b'<signal name="bias"/></signals>'),
        (1, b'pad="BIAS"/>', b'pad="BIAS" route="all"/>'),
        (1, b'pad="BIAS"/>', b'pad="BIAS"/><wire x1="1" y1="1" x2="3" y2="1"/>'),
        (0, b"</nets>", b'<net name="BIAS"><segment></segment></net></nets>'),
        (0, b"</segment>", b'<junction x="10" y="10"/></segment>'),
        (0, b"</segment>", b'<label x="10" y="10"/></segment>'),
        (0, b"</segment>", b'<wire x1="9" y1="9" x2="11" y2="11" layer="91"/></segment>'),
        (0, b'layer="91"', b'layer="91" curve="10"'),
        (0, b"<instance ", b'<instance rot="R45" '),
        (1, b"<element ", b'<element rot="UNKNOWN" '),
        (1, b'x="100" y="100"', b'x="NaN" y="100"'),
        (1, b'x="100" y="100"', b'x="1e999999" y="100"'),
        (1, b'x1="100" y1="101"', b'x1="100" y1="100"'),
        (1, b"</signals>", b'<signal name="OTHER"><via x="100" y="100"/></signal></signals>'),
        (
            1,
            b"</signals>",
            b'<signal name="OTHER"><wire x1="99" y1="100" '
            b'x2="101" y2="100" layer="1"/></signal></signals>',
        ),
    ],
)
def test_uncertain_site_or_conflicting_geometry_cannot_be_explained(api, index, old, new):
    report = check(api, mutate(index, old, new))
    assert report["mapping"]["status"] == "refused"
    assert report["status"] == "other_discrepancy"
    assert report["counts"]["other_board_only"] >= 1


@pytest.mark.parametrize(
    ("index", "old", "new"),
    [
        (1, b'layer="16"><vertex', b'layer="1"><vertex'),
        (1, b'layer="16"><vertex', b'layer="0"><vertex'),
        (1, b"<polygon ", b'<polygon pour="cutout" '),
        (1, b"<vertex ", b'<vertex curve="30" '),
        (1, b'x="104" y="99"', b'x="104" y="102"'),
        (1, b'x="104" y="99"', b'x="103" y="104"'),
        (1, b'x="104" y="99"', b'x="100" y="103"'),
        (1, b'x="104" y="99"', b'x="101" y="100"'),
        (1, b'x="104" y="99"', b'x="99" y="100"'),
        (0, b'x1="12" y1="10"', b'x1="11" y1="10"'),
        (0, b'pin name="R2" x="3"', b'pin name="R2" x="2"'),
        (0, b'pin name="R1" x="2"', b'pin name="R1" x="1"'),
    ],
)
def test_unusable_shared_control_preserves_other_single_and_refusal(api, index, old, new):
    report = check(api, mutate(index, old, new))
    assert report["status"] == "other_discrepancy"
    assert report["counts"]["single_reference"] == 1
    assert report["counts"]["other_board_only"] == 1
    assert report["counts"]["shared_signal"] == 0


@pytest.mark.parametrize(
    ("index", "old", "new", "field", "count"),
    [
        (0, b'<pinref part="PRIVATE" gate="A" pin="R2"/>', b"", "board_only", 3),
        (1, b'<contactref element="PRIVATE" pad="R2"/>', b"", "schematic_only", 1),
        (0, b'net name="RET"', b'net name="RENAME"', "signal_conflicts", 2),
        (1, b'<signal name="RET">', b'<signal name="RENAME">', "signal_conflicts", 2),
    ],
)
def test_other_discrepancies_are_counted_separately(api, index, old, new, field, count):
    report = check(api, mutate(index, old, new))
    assert report["status"] == "other_discrepancy"
    assert report["counts"][field] == count
    assert report["counts"]["single_reference"] == 1
    assert report["counts"]["shared_signal"] == 0
    assert report["mapping"]["status"] == "refused"


@pytest.mark.parametrize(
    ("index", "old", "new", "reason"),
    [
        (0, b'pin="R2"/>', b'pin="R1"/>', "duplicate pinref"),
        (0, b"</sheets>", b"<sheet/></sheets>", "expected one sheet"),
        (1, b'pad="R1"/>', b'pad="R2"/>', "repeated PCB contact"),
        (1, b'pad="R1"/>', b'pad="MISSING"/>', "no such copper pad"),
        (
            0,
            b"<instances>",
            b'<instances><instance part="PRIVATE" gate="A"/>',
            "duplicate XML identity",
        ),
        (1, b'library_urn="local"', b'library_urn="PRIVATE_UNKNOWN"', "unresolved identity"),
    ],
)
def test_baseline_refusal_is_not_retried(api, index, old, new, reason):
    pair = mutate(index, old, new)
    report = check(api, pair)
    assert report["mapping"] == {"status": "refused", "reason": reason}
    assert report["status"] == "unsupported" and report["counts"] == {} and not report["details"]


@pytest.mark.parametrize(
    "payload",
    [
        None,
        "str",
        bytearray(b"no"),
        b"",
        b"\xff",
        b"<foo/>",
        b"\0",
        b" " * (3 * 1024**2 + 1),
        b"<eagle>" + b"<x/>" * 60001 + b"</eagle>",
        b"<eagle>" + b"<x>" * 26 + b"</x>" * 26 + b"</eagle>",
    ],
    ids=["none", "string", "mutable", "blank", "binary", "root", "null", "large", "many", "depth"],
)
def test_bounded_bytes_only(api, payload):
    source, board = sample()
    for pair in ((payload, board), (source, payload)):
        assert check(api, pair)["status"] == "unsupported"


@pytest.mark.parametrize(
    "bad",
    [
        b'<!DOCTYPE eagle [<!ENTITY harmless "PRIVATE">]>',
        b'<!DOCTYPE eagle SYSTEM "external">',
        b"<![CDATA[untrusted]]>",
        b'<?xml-stylesheet href="PRIVATE"?>',
        b'<pinref part="PRIVATE" gate="A" pin="BIAS"/>',
        b'<contactref element="PRIVATE" pad="BIAS"/>',
        b"<drawing><board/></drawing>",
        b'<p:pinref xmlns:p="urn:private"/>',
    ],
)
def test_no_hidden_references_or_external_processing(api, bad):
    source, board = sample()
    source = source.replace(b"</schematic>", bad + b"</schematic>")
    assert check(api, (source, board))["status"] == "unsupported"
    assert check(api, (source.decode().encode("utf-16"), board))["status"] == "unsupported"


def _coordinate(n):
    whole, fraction = divmod(abs(n), 10**9)
    sign = "-" if n < 0 else ""
    return f"{sign}{whole}.{fraction:09d}"


@pytest.mark.parametrize("offset", [-1, 0, 1])
def test_nearly_collinear_wire_at_power_anchor_uses_exact_integer_oracle(api, offset):
    # The BIAS anchor is at (10, 10). Two products of about 33 digits cancel
    # to one grid-area unit or exactly zero. Zero alone is a wire contact.
    origin = 10 * 10**9
    span = 9_999_980 * 10**9 - 3
    x1, y1 = origin - span, origin - (span + 1)
    x2, y2 = origin + span + offset, origin + (span + 1) + offset
    determinant = (x2 - x1) * (origin - y1) - (y2 - y1) * (origin - x1)
    assert determinant == offset and x1 < origin < x2 and y1 < origin < y2
    edge = (
        f'<wire x1="{_coordinate(x1)}" y1="{_coordinate(y1)}" '
        f'x2="{_coordinate(x2)}" y2="{_coordinate(y2)}" layer="91"/>'
    ).encode()
    with localcontext() as context:
        context.prec = 2
        report = check(api, mutate(0, b"</segment>", edge + b"</segment>"))
        assert context.prec == 2
    assert report["mapping"]["status"] == "refused"
    assert report["counts"]["shared_signal"] == 1
    assert report["counts"]["single_reference"] == int(determinant != 0)
    assert report["status"] == ("power_discrepancy" if offset else "other_discrepancy")


@pytest.mark.parametrize(
    ("trace", "accepted"),
    [
        (b'<via x="100.000000000" y="100"/>', False),
        (b'<via x="100.000000001" y="100"/>', True),
        (b'<via x="-9999999.999999999" y="+9999999.999999999"/>', True),
        (b'<via x="100.0000000000" y="100"/>', False),
        (b'<via x="100.0000000001" y="100"/>', False),
        (b'<via x="10000000" y="100"/>', False),
        (b'<via x="1e-9" y="100"/>', False),
        (b'<via x=".000000001" y="100"/>', False),
        (b'<via x="100.00000000&#x661;" y="100"/>', False),
        (b'<wire x1="99.999999999" y1="100" x2="100.000000001" y2="100" layer="1"/>', False),
        (b'<wire x1="100.000000000" y1="100" x2="100.5" y2="100" layer="1"/>', False),
        (b'<wire x1="100.000000001" y1="100" x2="100.5" y2="100" layer="1"/>', True),
    ],
)
def test_board_center_and_coordinate_limits_do_not_round_or_infer_clearance(api, trace, accepted):
    report = check(
        api, mutate(1, b"</signals>", b'<signal name="A">' + trace + b"</signal></signals>")
    )
    assert report["status"] == ("power_discrepancy" if accepted else "other_discrepancy")
    assert report["mapping"]["status"] == "refused"
    assert report["counts"]["single_reference"] == int(accepted)


def test_one_grid_step_past_single_but_ending_at_neighbor_is_still_a_conflict(api):
    edge = b'<wire x1="100.000000001" y1="100" x2="101" y2="100" layer="1"/>'
    pair = mutate(1, b"</signals>", b'<signal name="A">' + edge + b"</signal></signals>")
    report = check(api, pair)
    assert report["status"] == "other_discrepancy"
    assert report["counts"]["single_reference"] == 1
    assert report["counts"]["shared_signal"] == 0
    assert report["counts"]["other_board_only"] == 1


def test_contour_at_grid_extremes_keeps_exact_signs_without_oversized_products(api):
    high = 10**16 - 1
    corners = [(-high, -high), (high, -high), (high, high), (-high, high)]
    signal = ET.Element("signal")
    poly = ET.SubElement(signal, "polygon", layer="16")
    for x, y in corners:
        ET.SubElement(poly, "vertex", x=_coordinate(x), y=_coordinate(y))
    with localcontext(Context(prec=40)) as context:
        context.traps[Inexact] = True
        edges = api._contours(signal)["16"]
        assert api._inside((Decimal(_coordinate(high - 1)), Decimal(0)), edges)
        with pytest.raises(ValueError, match="center on boundary"):
            api._inside((Decimal(_coordinate(high)), Decimal(0)), edges)
        assert not api._inside((Decimal(-10000000), Decimal(0)), edges)
