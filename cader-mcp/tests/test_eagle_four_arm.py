"""A bare four-way contact is EAGLE-only and requires an exact board inventory."""

import importlib
from pathlib import Path

import pytest

from cader_mcp.native_joint import validate_joint


@pytest.fixture
def sheet(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("walrus_sheet")


def cross():
    source = importlib.import_module("test_schematic_joint").sheet()
    return (
        source.replace(b"</parts>", b'<part name="D" library="L" deviceset="D" device=""/></parts>')
        .replace(b'part="C" gate="G" x="10"', b'part="C" gate="G" x="20"')
        .replace(b"</instances>", b'<instance part="D" gate="G" x="10" y="20"/></instances>')
        .replace(b"<segment>", b'<segment><pinref part="D" gate="G" pin="P"/>')
        .replace(b'="9"', b'="10"')
        .replace(
            b"</segment>",
            b'<wire x1="20" y1="10" x2="10" y2="10" layer="91"/>\n'
            b'<wire x1="10" y1="10" x2="10" y2="20" layer="91"/>\n</segment>',
        )
    )


def example(sheet):
    changes = {
        0: ("x2", "10", "9.6"),
        1: ("y1", "10", "9.7"),
        2: ("x2", "10", "10.5"),
        3: ("y1", "10", "10.6"),
    }
    devices = {k: {"Package": "K"} for k in "ABCD"}
    pads = {(k, "1"): "N" for k in devices}
    return sheet.patch(cross(), changes), devices, pads


def test_direct_four_way_requires_exact_round_trip(sheet):
    data, devices, pads = example(sheet)
    fixed, edits, before, after = sheet.repair(data, devices, pads, sheet.D(".6"))
    assert fixed == cross() and len(edits) == 4
    assert len(before["missing"]) == after["matched_pairs"] == 6
    assert not after["missing"] and not after["unexpected"] and not after["faults"]
    assert sheet.patch(fixed, {i: (axis, b, a) for i, (axis, a, b) in edits.items()}) == data


def test_four_directions_are_explicit_only():
    arms = [((-8, 0), (-1, 0)), ((0, -8), (0, -1)), ((8, 0), (1, 0)), ((0, 8), (0, 1))]
    validate_joint(arms, (0, 0), 1, count=4)
    with pytest.raises(ValueError, match="arm count"):
        validate_joint(arms, (0, 0), 1)
    with pytest.raises(ValueError, match="overlapping"):
        validate_joint(arms[:3] + arms[:1], (0, 0), 1, count=4)
    with pytest.raises(ValueError, match="arm count"):
        validate_joint(arms + arms[:1], (0, 0), 1, count=5)


@pytest.mark.parametrize(
    "change",
    [
        "missing_mark",
        "repeated_mark",
        "label",
        "foreign_wire",
        "foreign_pin",
        "unmapped_lead",
        "wrong_net",
        "too_long",
        "off_axis",
        "foreign_label",
    ],
)
def test_reject_unverified_cross(sheet, change):
    data, devices, pads = example(sheet)
    mark = b'<junction x="10" y="10"/>'
    if change == "missing_mark":
        data = data.replace(mark, b"")
    elif change == "repeated_mark":
        data = data.replace(mark, mark * 2)
    elif change == "label":
        data = data.replace(mark, mark + b'<label x="7" y="10"/>')
    elif change == "foreign_wire":
        data = data.replace(
            b"</nets>",
            b'<net name="other"><segment><wire x1="5" y1="9" x2="5" y2="11" layer="91"/>'
            b"</segment></net></nets>",
        )
    elif change == "foreign_pin":
        data = data.replace(b'<symbol name="S">', b'<symbol name="S"><pin name="Q" x="6" y="0"/>')
    elif change == "unmapped_lead":
        data = data.replace(b'<pinref part="D" gate="G" pin="P"/>', b"")
        del pads["D", "1"]
    elif change == "wrong_net":
        pads["D", "1"] = "X"
    elif change == "too_long":
        data = data.replace(b'y1="10.6"', b'y1="10.61"')
    elif change == "off_axis":
        data = data.replace(b'x1="10" y1="10.6"', b'x1="11" y1="10.6"')
    elif change == "foreign_label":
        data = data.replace(
            b"</nets>",
            b'<net name="other"><segment><label x="5" y="10"/>'
            b'<wire x1="0" y1="30" x2="5" y2="30" layer="91"/></segment></net></nets>',
        )
    with pytest.raises(ValueError):
        sheet.repair(data, devices, pads, sheet.D(".6"))
