"""Explicit bounded placement review, with no registered designs or boards."""

import importlib
from collections import Counter
from copy import deepcopy
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest
from test_eagle_branch_candidate import local_only
from test_eagle_ground_probe import _forbidden, _sheet


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_branch_candidate")


def inflated(data, size=2049):
    spare = (
        b'<symbol name="unused">'
        + b"".join(f'<pin name="U{i}" x="100" y="100"/>'.encode() for i in range(size))
        + b"</symbol>"
    )
    return data.replace(b"</symbols>", spare + b"</symbols>")


@pytest.mark.parametrize("reverse", range(4))
@pytest.mark.parametrize("remote", [False, True])
def test_staged_only_for_loose_bound(api, monkeypatch, reverse, remote):
    raw = _sheet(reverse=reverse) if remote else local_only(tee=False, reverse=reverse)
    old = api.inspect(raw)
    assert api.inspect_staged(raw) == old
    bigger = inflated(raw)
    with pytest.raises(ValueError):
        api.inspect(bigger)
    # A separate entry may admit the same geometric witnesses. No file, grader
    # or clean reference can be consulted, and the old entry is unchanged.
    monkeypatch.setattr(api.probe.boards, "_inventory", _forbidden)
    monkeypatch.setattr(api.probe.supply.tree, "_inputs", _forbidden)
    monkeypatch.setattr(api.sheet, "patch", _forbidden)
    monkeypatch.setattr(Path, "read_bytes", _forbidden)
    assert api.inspect_staged(bigger) == old
    _, edits, report = api._observe(bigger, staged=True)
    assert report == old and len(edits) == 4
    with pytest.raises(ValueError):
        api.inspect(bigger)


def test_inclusive_old_bound_is_unchanged(api, monkeypatch):
    raw = inflated(local_only(tee=False), 2048)
    inspected = api.inspect_staged(raw)
    monkeypatch.setattr(api.probe.supply.budget, "_scan", _forbidden)
    assert inspected == api.inspect(raw)


@pytest.mark.parametrize("flag", [1, None, "true", [], b"yes"])
def test_no_implicit_truthy_selection(api, flag):
    with pytest.raises(ValueError, match="^unverified branch candidate$"):
        api._observe(local_only(), staged=flag)


def table(size, *, pads):
    # Reuse one gate up to 64 times. Each symbol has indistinguishable
    # locations, but every placed key must still incur its full cost.
    doc = ET.Element("schematic")
    library = ET.SubElement(ET.SubElement(doc, "libraries"), "library", name="L", urn="one")
    symbols = ET.SubElement(library, "symbols")
    model = ET.SubElement(ET.SubElement(library, "devicesets"), "deviceset", name="M")
    gates = ET.SubElement(model, "gates")
    device = ET.SubElement(ET.SubElement(model, "devices"), "device", name="")
    links = ET.SubElement(device, "connects")
    parts = ET.SubElement(doc, "parts")
    page = ET.SubElement(ET.SubElement(doc, "sheets"), "sheet")
    placements = ET.SubElement(page, "instances")
    q, r = divmod(size, 128)
    sizes = [128] * q + ([r] if r else [])
    for count in sorted(set(sizes)):
        name = str(count)
        sym = ET.SubElement(symbols, "symbol", name=name)
        ET.SubElement(gates, "gate", name=name, symbol=name)
        for i in range(1 if pads else count):
            ET.SubElement(sym, "pin", name=str(i), x="0", y="0")
        values = " ".join(map(str, range(count if pads else 1)))
        ET.SubElement(links, "connect", gate=name, pin="0", pad=values)
    for i, count in enumerate(sizes):
        ET.SubElement(
            parts, "part", name=str(i), library="L", library_urn="one", device="", deviceset="M"
        )
        ET.SubElement(placements, "instance", part=str(i), gate=str(count), x="0", y="0")
    spare = ET.SubElement(symbols, "symbol", name="unused")
    for _ in range(131):
        ET.SubElement(spare, "pin", x="0", y="0")
    return doc, page


@pytest.mark.parametrize("size", [8191, 8192, 8193])
@pytest.mark.parametrize("pads", [True, False])
def test_true_placed_limit_per_role(api, size, pads):
    budget = api.probe.supply.budget
    doc, page = table(size, pads=pads)
    assert not budget.geometry(doc, page, staged=False)
    if size > 8192:
        if pads:
            assert budget.geometry(doc, page, staged=True)
        with pytest.raises(ValueError, match="placement limit"):
            budget._scan(doc, page, connections=pads)
        return
    assert budget.geometry(doc, page, staged=True)
    budget.connections(doc, page)
    points, physical, _ = api.sheet.ports(doc, page, {})
    assert Counter(points.values()) == Counter(api.probe._locations(doc, page))
    assert len(set(points.values())) == 1
    measured = sum(map(len, physical.values())) if pads else len(points)
    assert measured == size
    assert budget._scan(doc, page, connections=pads)["pads" if pads else "pins"] == measured


def test_cache_keys_include_library_identity(api):
    doc, page = table(8192, pads=True)
    budget = api.probe.supply.budget
    libraries = doc.find("libraries")
    other = deepcopy(libraries[0])
    libraries.append(other)
    with pytest.raises(ValueError, match="duplicate library identity"):
        budget.geometry(doc, page, staged=True)
    other.set("urn", "two")
    ET.SubElement(other.find("symbols/symbol"), "pin", name="extra", x="0", y="0")
    part = doc.find("parts/part")
    part.set("library_urn", "two")
    assert budget._scan(doc, page, connections=False)["pins"] == 65
    part.set("library_urn", "bad")
    with pytest.raises(ValueError, match="missing library identity"):
        budget.geometry(doc, page, staged=True)


def test_competing_rays_rejected_before_connections(api, monkeypatch):
    raw = inflated(local_only(tee=False))
    extra = b"".join(
        f'<wire x1="{a}" y1="{b}" x2="{c}" y2="{d}" width="0.1" layer="91"/>'.encode()
        for a, b, c, d in (
            (90, 100, 99, 100),
            (101, 100, 110, 100),
            (100, 90, 100, 99),
            (100, 101, 100, 110),
        )
    )
    monkeypatch.setattr(api.probe.supply.budget, "connections", _forbidden)
    monkeypatch.setattr(api.probe.boards, "predict", _forbidden)
    with pytest.raises(ValueError):
        api.inspect_staged(raw.replace(b"</segment>", extra + b"</segment>"))


@pytest.mark.parametrize(
    "kind", ["variant", "connect", "sibling", "pinref", "placement", "missing", "alias"]
)
def test_no_multiplication_or_identity_bypass(api, monkeypatch, kind):
    raw = inflated(local_only(tee=False))
    if kind == "variant":
        extra = b"".join(f'<device name="v{i}"/>'.encode() for i in range(2048))
        raw = raw.replace(b"</devices>", extra + b"</devices>", 1)
    elif kind == "connect":
        extra = b'<connect gate="unrelated" pin="X" pad="7"/>' * 2048
        raw = raw.replace(b"</connects>", extra + b"</connects>", 1)
    elif kind == "sibling":
        raw = raw.replace(b"</symbol>", b"<description/>" * 2048 + b"</symbol>", 1)
    elif kind == "pinref":
        raw = raw.replace(
            b"</segment>", b'<pinref part="A" gate="g" pin="P"/>' * 509 + b"</segment>", 1
        )
    elif kind == "placement":
        raw = raw.replace(b"</instances>", b'<instance part="A" gate="g" x="3" y="4"/></instances>')
    elif kind == "missing":
        raw = raw.replace(b'library="L"', b'library="Z"', 1)
    else:
        raw = raw.replace(b"</symbols>", b'<symbol name="Std"/></symbols>')
    monkeypatch.setattr(api.probe.boards, "predict", _forbidden)
    with pytest.raises(ValueError, match="^unverified branch candidate$"):
        api.inspect_staged(raw)
