"""Two-sheet reverse channel numbers, never a signed cable or spare assignment."""

import importlib
from pathlib import Path

import pytest

ezdxf = pytest.importorskip("ezdxf")


@pytest.fixture
def channel(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("terminal_channels")


def example():
    doc = ezdxf.new()
    m = doc.modelspace()
    owners = {}

    def text(value, x, y, angle=0):
        e = m.add_text(value, height=3, rotation=angle).set_placement((x, y))
        owners[e.dxf.handle] = "device"
        return e

    primary = text("1", 1, -27)
    secondary = text("2", 3, -55)
    spare = text("备用", 1, -84, 90)
    pins = {}
    for prefix, y in [("A", 0), ("B", 20)]:
        for j in range(3):
            pin = prefix + str(j)
            pins["D-1-" + pin] = dict(
                device="D-1",
                pin=pin,
                center=[20 * j, y],
                heading="dev",
                marker="M" + pin,
                label="P" + pin,
            )
            owners["M" + pin] = owners["P" + pin] = owners["dev"] = "device"
    ports = [
        dict(
            strip="X",
            terminal="1",
            heading="head",
            number="n1",
            bounds=[0, 0, 10, 10],
            reference="D-1-A0",
            reference_handles=["ref"],
            issues=[],
        ),
        dict(
            strip="X",
            terminal="2",
            heading="head",
            number="n2",
            bounds=[10, 0, 20, 10],
            reference_handles=[],
            issues=["unlabelled"],
        ),
    ]
    owners.update(dict.fromkeys(["head", "n1", "n2", "ref"], "strip"))
    edge = dict(
        local=["X", "1"], remote=["D-1", "A0"], evidence=["head", "n1", "ref", "dev", "PA0", "MA0"]
    )
    report = dict(pins=pins, ports=ports, edges=[edge])
    return doc, report, dict(owners=owners), primary, secondary, spare


def test_two_explicit_labels_preserve_spare_conflict(channel):
    d, r, layout, a, b, s = example()
    bars = [dict(local=["X", k], evidence=[k, "stem", "bar"]) for k in ("1", "2")]
    result = channel.channel_context(d, r, layout, bars)
    (hit,) = result["candidates"]
    assert hit["primary_label"] == a.dxf.handle and hit["secondary_label"] == b.dxf.handle
    assert hit["local"] == ("X", "2") and hit["spare_label"] == s.dxf.handle
    assert hit["same_bar"] and hit["spare_with_bundle"]
    assert hit["core"] is None and hit["connection_state"] == "unknown"
    assert not result["write_authorized"] and not result["signoff_verified"]
    s.dxf.text = "备用电源"
    assert not channel.channel_context(d, r, layout, [])["candidates"][0]["spare_label"]


def test_number_inventory_distinguishes_order_and_coverage(channel):
    d, r, layout, a, b, _ = example()
    a.dxf.text, b.dxf.text = "2", "1"
    (row,) = channel.channel_context(d, r, layout, [])["strip_numbers"]
    assert row["fields"] == row["positions"] == 2 and not row["absent"]
    assert row["mismatches"][0]["label"] == a.dxf.handle
    b.dxf.text = "2"
    (row,) = channel.channel_context(d, r, layout, [])["strip_numbers"]
    assert row["absent"] == ["1"] and row["repeated"] == ["2"]
    b.dxf.text = "44"
    (row,) = channel.channel_context(d, r, layout, [])["strip_numbers"]
    assert row["outside"] == ["44"]
    layout["owners"]["ref"] = "wrong_sheet"
    assert not channel.channel_context(d, r, layout, [])["strip_numbers"]


@pytest.mark.parametrize(
    "change",
    [
        "hidden",
        "primary",
        "secondary",
        "wrong_page",
        "same_page",
        "duplicate",
        "bad_pitch",
        "other_strip",
        "stale",
    ],
)
def test_position_alone_never_proves_a_pair(channel, change):
    d, r, layout, a, b, _ = example()
    if change == "hidden":
        b.dxf.invisible = 1
    elif change == "primary":
        a.dxf.text = "9"
    elif change == "secondary":
        b.dxf.text = "8"
    elif change == "wrong_page":
        layout["owners"][b.dxf.handle] = "other"
    elif change == "same_page":
        layout["owners"] = dict.fromkeys(layout["owners"], "one")
    elif change == "duplicate":
        c = d.modelspace().add_text("2", height=3).set_placement((21, -27))
        layout["owners"][c.dxf.handle] = "device"
    elif change == "bad_pitch":
        r["pins"]["D-1-A1"]["center"][0] += 8
    elif change == "other_strip":
        r["edges"].append(dict(local=["Y", "5"], remote=["D-1", "A1"]))
    else:
        r["edges"][0]["evidence"][1] = "other"
    assert not channel.channel_context(d, r, layout, [])["candidates"]
