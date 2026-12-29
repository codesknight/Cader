"""Synthetic two-sheet project, integer routes and vector marks. No PDF backend needed."""

import importlib
import json
import sys
import xml.etree.ElementTree as ET
from cmath import rect
from contextlib import nullcontext
from copy import deepcopy
from decimal import localcontext
from itertools import pairwise
from math import pi, sqrt
from pathlib import Path
from types import SimpleNamespace

import pytest

HEIGHT = 841.8898
BACKEND = b"private synthetic vector stream"
add = ET.SubElement


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_pad_site")


def xy(z, k=""):
    return {"x" + k: f"{z.real:.9f}", "y" + k: f"{z.imag:.9f}"}


def paper(point):
    return 300 + 410j - 5.4 * point.conjugate()


def board_point(z):
    return complex(-z.real - z.imag, z.imag - z.real) / sqrt(2)


def path(points, code, width=0.9):
    x = [z.real for z in points]
    y = [z.imag for z in points]
    return {
        "x0": min(x),
        "x1": max(x),
        "y0": min(y),
        "y1": max(y),
        "width": max(x) - min(x),
        "height": max(y) - min(y),
        "pts": [(z.real, HEIGHT - z.imag) for z in points],
        "path": [(c,) for c in code],
        "stroke": True,
        "fill": False,
        "linewidth": width,
        "stroking_color": (0, 0, 0),
    }


def loop(p, w, h):
    first = p - w - h
    return (first, p + w - h, p + w + h, p - w + h, first)


def circle(at, r, count):
    vertices = [at + rect(r, i * 2 * pi / count) for i in range(count)]
    return [*vertices, vertices[0]]


def sample():
    page = SimpleNamespace(width=595.2756, height=HEIGHT, rotation=0, curves=[], lines=[])
    source = ET.Element("eagle")
    scheme = add(add(source, "drawing"), "schematic")
    parts = add(scheme, "parts")
    sheets = add(scheme, "sheets")
    first = add(sheets, "sheet")
    second = add(sheets, "sheet")
    instances = add(first, "instances")
    nets = add(first, "nets")
    board = ET.Element("eagle")
    drawing = add(board, "drawing")
    layers = add(drawing, "layers")
    for number, name in (("1", "Top"), ("16", "Bottom")):
        add(layers, "layer", number=number, name=name, active="yes")
    pcb = add(drawing, "board")
    elems = add(pcb, "elements")
    signals = add(pcb, "signals")
    plain = add(pcb, "plain")
    lib = add(add(scheme, "libraries"), "library", name="PRIVATE")
    packages = add(lib, "packages")
    models = add(lib, "devicesets")
    symbols = add(lib, "symbols")
    for model in ("SUP", "Q", "A", "B"):
        ds = add(models, "deviceset", name=model)
        add(add(ds, "gates"), "gate", name="G", symbol=model)
        device = add(add(ds, "devices"), "device", name="")
        symbol = add(symbols, "symbol", name=model)
        if model != "SUP":
            device.set("package", model)
        if model == "Q":
            pins = symbol
            links = add(device, "connects")
        if model == "SUP":
            add(symbol, "pin", name="S", direction="sup", **xy(0j))
    add(parts, "part", name="S", library="PRIVATE", deviceset="SUP", device="")
    add(add(second, "instances"), "instance", part="S", gate="G", **xy(0j))
    repeated = add(add(second, "nets"), "net", name="N2")
    add(add(repeated, "segment"), "pinref", part="S", gate="G", pin="S")

    def place(name, pkg, origin, rot="R0"):
        add(parts, "part", name=name, library="PRIVATE", deviceset=pkg, device="")
        add(instances, "instance", part=name, gate="G", **xy(0j))
        add(elems, "element", name=name, library="PRIVATE", package=pkg, rot=rot, **xy(origin))

    for kind, count in (("A", 4), ("B", 11)):
        package = add(packages, "package", name=kind)
        for k in range(count):
            add(package, "pad", name=str(k), drill="0.5", **xy(complex(k, 0)))
    for i in range(29):
        origin = complex(-29 + 16 * (i % 3), 15 + 3 * (i // 3))
        place(f"PRIVATE{i}", "B" if i == 28 else "A", origin)
        for k in range(11 if i == 28 else 4):
            page.curves.append(path(circle(paper(origin + k), 2, 4), "mcccc"))
    for w, h in ((30, 50), (32, 58)):
        for a, b in pairwise(loop(0j, w, h * 1j)):
            add(plain, "wire", layer="20", **xy(a, "1"), **xy(b, "2"))
            if w == 30:
                page.lines.append(path([paper(a), paper(b)], "ml"))

    place("IC5", "Q", 0j, "MR315")
    pkg = add(packages, "package", name="Q")
    for a, b in pairwise(loop(0j, 5, 5j)):
        add(pkg, "wire", layer="21", **xy(a, "1"), **xy(b, "2"))
        page.lines.append(path([paper(board_point(a)), paper(board_point(b))], "ml", 5))
    add(pkg, "circle", layer="21", radius=".36", width=".127", **xy(-4 + 4j))
    mark = paper(board_point(-4 + 4j))
    ring = circle(mark, 2.4, 14) + circle(mark, 1.68, 14)
    page.curves.append(path([*ring, ring[0]], "m" + "l" * 30))
    traces = {}
    for i in range(1, 65):
        side, slot = divmod(i - 1, 16)
        u = 3.75 - slot * 0.5
        # The two opposite edges differ by 0.03 mm. At this print scale
        # they discriminate at 0.12 pt but collide at 0.18 pt.
        pos = (complex(-6, u), complex(-u, -5.97), complex(5.94, -u), complex(u, 6))[side]
        rot = ("R270", "R0", "R90", "R180")[side]
        add(pkg, "smd", name=str(i), rot=rot, layer="1", dx=".3", dy="1.2", **xy(pos))
        pin = "VBAT" if i == 1 else f"P{i}"
        add(pins, "pin", name=pin, direction="pwr" if i == 1 else "io", **xy(complex(i, 0)))
        add(links, "connect", gate="G", pin=pin, pad=str(i))
        world = board_point(pos)
        d = (1 - 1j if side % 2 == 0 else 1 + 1j) / sqrt(2)
        page.curves.append(path(loop(paper(world), 3.85 * d, 1.31j * d), "mllll"))
        if i > 48:
            continue
        signal = "VBAT" if i == 1 else f"N{i}" if i < 40 else "GND" if i < 45 else "RAIL"
        if signal not in traces:
            traces[signal] = add(signals, "signal", name=signal)
            if i != 1:
                segment = add(add(nets, "net", name=signal), "segment")
        trace = traces[signal]
        add(trace, "contactref", element="IC5", pad=str(i))
        if i == 1:
            continue
        add(segment, "pinref", part="IC5", gate="G", pin=pin)
        if 41 <= i <= 44:
            continue
        x, y = (round(v * 320000) / 320000 for v in (world.real, world.imag))
        add(trace, "wire", layer="16", **xy(complex(x, y), "1"), **xy(complex(i, 25), "2"))
        add(trace, "wire", layer="1", **xy(complex(3, i), "1"), **xy(complex(i, 35), "2"))
    add(add(pcb, "libraries"), "library", name="PRIVATE").append(deepcopy(packages))
    return source, board, page


def bind(api, monkeypatch, project):
    s, b, page = project
    triple = ET.tostring(s), ET.tostring(b), BACKEND
    monkeypatch.setattr(api, "_FILES", tuple((api.sha(z), len(z)) for z in triple))
    monkeypatch.setattr(api.pages, "P391", {"synthetic": tuple(map(api.sha, triple[:2]))})
    monkeypatch.setitem(
        sys.modules,
        "pdfplumber",
        SimpleNamespace(open=lambda _: nullcontext(SimpleNamespace(pages=[page]))),
    )
    return triple


def test_registered_synthetic_evidence_without_optional_reader(api, monkeypatch):
    data = bind(api, monkeypatch, sample())
    with localcontext() as context:
        context.prec = 2
        report = api.inspect(*data)
    assert report == api.inspect(*data)
    assert "PRIVATE" not in json.dumps(report)
    assert report["target_position_supported"] is report["review_only"] is True
    assert report["pose_matches"] == 1
    assert report["pose_candidates"] == 64 and report["independent_nets"] == 38
    assert report["best_alternative"] < 38
    assert report["reference_pads"] == 47 and report["endpoint_hits"] == 43
    assert report["endpoint_nets"] == 40 and report["ground_without_endpoint"] == 4
    assert report["layer"] == 16 and report["tolerance_pm"] == 6250
    assert 0 < report["max_error_pm"] < report["tolerance_pm"]
    assert report["map_controls"] == 123 and report["map_control_devices"] == 29
    assert report["map_orientation_hypotheses"] == 16 and report["map_marker_hypotheses"] == 2
    assert report["map_controls_excluding_target"] == 63
    assert report["map_pad_centers"] == report["wrong_mirror_hits"] == 64
    assert report["map_threshold_mpt"] == 120 and report["loose_threshold_mpt"] == 180
    assert report["loose_threshold_swaps_target"] is True
    assert not any(
        report[k]
        for k in (
            "board_geometry_verified",
            "physical_continuity_verified",
            "pour_verified",
            "write_authorized",
        )
    )
    assert api.pages.inspect(*data[:2])["mapping"]["status"] == "refused"


def reject(api, data):
    with pytest.raises(ValueError, match="^unverified pad position$"):
        api.inspect(*data)


def test_bind_all_three_before_parse(api, monkeypatch):
    triple = bind(api, monkeypatch, sample())
    monkeypatch.setattr(api, "_measure", lambda *_: pytest.fail("unexpected parse"))
    for i, original in enumerate(triple):
        for replacement in (
            None,
            bytearray(original),
            original[:-1],
            original + b"x",
            original[:-1] + b"!",
        ):
            changed = list(triple)
            changed[i] = replacement
            reject(api, changed)


def test_unavailable_reader_or_private_error(api, monkeypatch):
    triple = bind(api, monkeypatch, sample())
    monkeypatch.setitem(sys.modules, "pdfplumber", None)
    reject(api, triple)

    def fault(_):
        raise RuntimeError("PRIVATE")

    monkeypatch.setitem(sys.modules, "pdfplumber", SimpleNamespace(open=fault))
    reject(api, triple)


@pytest.mark.parametrize(
    "defect",
    (
        "pin",
        "target_wire",
        "layer",
        "translation",
        "mirror",
        "missing",
        "top_only",
        "nearby",
        "both_sides",
        "extra_ground",
        "off_grid",
        "two_poses",
    ),
)
def test_route_evidence_is_required_after_registration(api, monkeypatch, defect):
    source, board, page = sample()
    chip = board.find(".//element[@name='IC5']")
    route = board.find(".//signal[@name='N3']")
    wire = route.find("wire")
    ground = board.find(".//signal[@name='GND']")
    if defect == "pin":
        source.find(".//pin[@name='VBAT']").set("direction", "io")
    elif defect == "target_wire":
        board.find(".//signal[@name='VBAT']").append(deepcopy(wire))
    elif defect == "layer":
        board.find(".//layer[@number='16']").set("active", "no")
    elif defect == "translation":
        chip.set("x", "0.00001")
    elif defect == "mirror":
        chip.set("rot", "R315")
    elif defect == "missing":
        route.remove(wire)
    elif defect == "top_only":
        wire.set("layer", "1")
    elif defect == "nearby":
        another = deepcopy(wire)
        another.set("x1", f"{float(wire.get('x1')) + 0.000003125:.9f}")
        route.append(another)
    elif defect == "both_sides":
        other = deepcopy(ground.find("wire"))
        other.set("layer", "1")
        ground.append(other)
    elif defect == "extra_ground":
        other = deepcopy(ground.find("wire"))
        point = board_point(complex(5.94, 0.25))
        point = complex(*(round(n * 320000) / 320000 for n in (point.real, point.imag)))
        other.attrib.update(xy(point, "1"))
        ground.append(other)
    elif defect == "off_grid":
        wire.set("x2", "2.000000001")
    else:
        # Keep four endpoints per control but give all 38 a second exact pose.
        for net in board.findall(".//signal"):
            if net.get("name").startswith("N"):
                old, new = net.findall("wire")
                new.set("x1", f"{float(old.get('x1')) + 20:.9f}")
                new.set("y1", old.get("y1"))
    reject(api, bind(api, monkeypatch, (source, board, page)))


@pytest.mark.parametrize(
    "defect",
    (
        "page",
        "frame",
        "body",
        "control",
        "distorted_control",
        "reused",
        "marker",
        "hidden",
        "overlap",
        "distorted",
        "wrong_axis",
        "looser",
        "missing_counterexample",
    ),
)
def test_map_requires_external_controls_and_held_out_mark(api, monkeypatch, defect):
    project = sample()
    page = project[2]
    target = page.curves[-64]
    if defect == "page":
        page.rotation = 90
    elif defect == "frame":
        del page.lines[0]
    elif defect == "body":
        page.lines.pop()
    elif defect == "control":
        del page.curves[0]
    elif defect == "distorted_control":
        points = page.curves[0]["pts"]
        points[1], points[2] = points[2], points[1]
    elif defect == "reused":
        page.curves.append(deepcopy(page.curves[0]))
    elif defect == "marker":
        marker = page.curves[123]["pts"]
        marker[2] = marker[3]
    elif defect == "hidden":
        target["stroke"] = False
    elif defect == "overlap":
        page.curves.append(deepcopy(target))
    elif defect == "distorted":
        target["pts"][1] = target["pts"][2]
    elif defect == "wrong_axis":
        # Preserve centre, width, height and rectangle shape, flip the long axis.
        mid = target["x0"] + target["x1"]
        target["pts"] = [(mid - x, y) for x, y in target["pts"]]
    else:
        layout = importlib.import_module("eagle_pad_map")
        if defect == "looser":
            monkeypatch.setattr(layout, "_TOL", 0.18)
        else:
            monkeypatch.setattr(layout, "_LOOSE", 0.12)
    reject(api, bind(api, monkeypatch, project))
