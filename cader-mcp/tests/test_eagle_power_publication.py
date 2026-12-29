"""Generated XML and vector objects. No local drawings, PDF reader or CAD required."""

import importlib
import sys
import xml.etree.ElementTree as ET
from cmath import phase
from contextlib import nullcontext
from copy import deepcopy
from decimal import localcontext
from itertools import product
from math import sqrt
from pathlib import Path
from types import SimpleNamespace

import pytest

GREEN = (0.0, 0.501960784, 0.0)
RED = (0.501960784, 0.0, 0.0)
WHITE = (1.0, 1.0, 1.0)


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_power_publication")


def xy(p, suffix=""):
    return {"x" + suffix: f"{p.real:.6f}", "y" + suffix: f"{p.imag:.6f}"}


def page():
    return SimpleNamespace(width=595, height=842, rotation=0, lines=[], curves=[])


def plotted(q):
    return q.real, 842 - q.imag


def box(q, diameter, color, pts, path):
    return {
        "fill": True,
        "non_stroking_color": color,
        "stroking_color": color,
        "width": diameter,
        "height": diameter,
        "x0": q.real - diameter / 2,
        "x1": q.real + diameter / 2,
        "y0": q.imag - diameter / 2,
        "y1": q.imag + diameter / 2,
        "pts": [plotted(z) for z in pts],
        "path": [(k,) for k in path],
    }


def circle(q, diameter, color):
    return box(q, diameter, color, [q + d * diameter / 2 for d in (1, 1j, -1, -1j, 1, 1)], "mcccch")


def pad_objects(q):
    radius = 6 * 1.6764 / 2
    other = radius * (sqrt(2) - 1)
    points = sorted(
        [
            complex(x * a, y * b)
            for x, y in product((-1, 1), repeat=2)
            for a, b in ((radius, other), (other, radius))
        ],
        key=phase,
    )
    outer = box(q, 2 * radius, GREEN, [q + z for z in [*points, points[0]]], "mllllllllh")
    hole = circle(q, 6, WHITE)
    return [outer, deepcopy(outer), hole, deepcopy(hole)]


def schematic_point(p):
    return 530 + 20j + 3j * p


def line(start, end, color):
    return {
        "stroke": True,
        "fill": False,
        "stroking_color": color,
        "linewidth": 0.48,
        "pts": [plotted(schematic_point(v)) for v in (start, end)],
    }


def document(schematic):
    raw = ET.Element("eagle")
    root = ET.SubElement(ET.SubElement(raw, "drawing"), schematic)
    library = ET.SubElement(ET.SubElement(root, "libraries"), "library", name="PRIVATE")
    return raw, root, library


def example():
    first, second = page(), page()
    src, scheme, lib = document("schematic")
    pcb, board, board_lib = document("board")
    packages = ET.SubElement(lib, "packages")
    package = ET.SubElement(packages, "package", name="K")
    symbols = ET.SubElement(lib, "symbols")
    symbol = ET.SubElement(symbols, "symbol", name="S")
    models = ET.SubElement(lib, "devicesets")
    parts = ET.SubElement(scheme, "parts")
    sheet = ET.SubElement(ET.SubElement(scheme, "sheets"), "sheet")
    instances = ET.SubElement(sheet, "instances")
    nets = ET.SubElement(sheet, "nets")
    data = ET.SubElement(nets, "net", name="DATA")
    ground = ET.SubElement(nets, "net", name="GND")
    signals = ET.SubElement(board, "signals")
    board_nets = {n: ET.SubElement(signals, "signal", name=n) for n in ("GND", "BIAS", "DATA")}

    def model(name, footprint):
        dev = ET.SubElement(models, "deviceset", name=name)
        ET.SubElement(ET.SubElement(dev, "gates"), "gate", name="A", symbol=name)
        return ET.SubElement(ET.SubElement(dev, "devices"), "device", name="", **footprint)

    def part(name, kind):
        ET.SubElement(parts, "part", name=name, library="PRIVATE", deviceset=kind, device="")
        ET.SubElement(instances, "instance", part=name, gate="A", x="0", y="0")

    connects = ET.SubElement(model("S", {"package": "K"}), "connects")
    part("ARD", "S")
    ET.SubElement(
        ET.SubElement(board, "elements"),
        "element",
        name="ARD",
        library="PRIVATE",
        package="K",
        x="0",
        y="0",
    )
    for hole in (1 + 1j, 20 + 33j, 65 + 9j):
        ET.SubElement(package, "hole", drill="3.2", **xy(hole))
        second.curves.append(circle(90 + 120j + 6 * hole, 19.2, WHITE))

    anchors = {
        "GND": 15 + 40j,
        "GND1": 18 + 10j,
        "GND2": 20 + 10j,
        "BIAS": 25 + 55j,
        "P0": 17.58 + 40j,
        **{f"P{i}": 30 + 2 * i + 40j for i in range(1, 24)},
    }
    for i, (name, anchor) in enumerate(anchors.items()):
        center = complex(12 + 2.54 * (i % 14), 4 + 10 * (i // 14))
        ET.SubElement(
            symbol, "pin", name=name, direction="pwr", length="middle", rot="R90", **xy(anchor)
        )
        ET.SubElement(
            package, "pad", name=name, drill="1", diameter="1.6764", shape="octagon", **xy(center)
        )
        ET.SubElement(connects, "connect", gate="A", pin=name, pad=name)
        group = "GND" if name.startswith("GND") else "BIAS" if name == "BIAS" else "DATA"
        ET.SubElement(board_nets[group], "contactref", element="ARD", pad=name)
        first.lines.append(line(anchor, anchor + 5.08j, RED))
        second.curves.extend(pad_objects(90 + 120j + 6 * center))
    board_lib.append(deepcopy(packages))

    def wire(segment, a, b, shift=0):
        ET.SubElement(segment, "wire", layer="91", **xy(a, "1"), **xy(b, "2"))
        first.lines.append(line(a + shift, b + shift, GREEN))

    def dot(segment, q):
        ET.SubElement(segment, "junction", **xy(q))
        first.curves.append(circle(schematic_point(q), 3.12, GREEN))

    local = ET.SubElement(ground, "segment")
    for name in ("GND1", "GND2"):
        ET.SubElement(local, "pinref", part="ARD", gate="A", pin=name)
        wire(local, anchors[name], anchors[name] - 2j)
    wire(local, 18 + 8j, 20 + 8j)
    wire(local, 20 + 8j, 20 + 6j)
    dot(local, 20 + 8j)
    for i in range(24):
        name = f"P{i}"
        segment = ET.SubElement(data, "segment")
        ET.SubElement(segment, "pinref", part="ARD", gate="A", pin=name)
        wire(segment, anchors[name], anchors[name] - 2j)
        if i == 0:
            wire(segment, anchors[name] - 2j, anchors[name] - 3j)

    model("SUP", {})
    ET.SubElement(ET.SubElement(symbols, "symbol", name="SUP"), "pin", name="V", direction="sup")
    # Three long remote lines determine the frame. Other unmatched lines occur
    # on 29 non-ground segments and four unrelated ground segments.
    seed = [(105 + 80j, 120 + 80j), (180 + 130j, 195 + 130j), (195 + 105j, 195 + 120j)]
    for i in range(175):
        name = f"SUP{i}"
        part(name, "SUP")
        segment = ET.SubElement(data if i < 119 else ground, "segment")
        ET.SubElement(segment, "pinref", part=name, gate="A", pin="V")
        start = complex(105 + 4 * (i % 20), 85 + 4 * (i // 20))
        a, b = seed[i] if i < 3 else (start, start + 1.5)
        wire(segment, a, b, 0.7j if 90 <= i < 119 or i >= 171 else 0)
        if i < 36:
            dot(segment, a)
    return src, pcb, first, second


def bind(api, monkeypatch, change=None):
    src, pcb, first, second = example()
    if change:
        change(src, pcb, first, second)
    pair = (ET.tostring(src).ljust(911129), ET.tostring(pcb).ljust(468298), b"x" * 145762)
    # Substitute only the digest allowlist and the PDF reader. The real
    # independent mapping, site resolution and both page fits must still run.
    pins = [api.sha(x) for x in pair]
    for attr, pin in zip(("SOURCE_SHA256", "BOARD_SHA256", "PDF_SHA256"), pins, strict=True):
        monkeypatch.setattr(api, attr, pin)
    fake = SimpleNamespace(open=lambda _: nullcontext(SimpleNamespace(pages=[first, second])))
    monkeypatch.setitem(sys.modules, "pdfplumber", fake)
    return pair


def test_redacted_local_result_keeps_the_nonmatching_wires(api, monkeypatch):
    pair = bind(api, monkeypatch)
    with localcontext() as context:
        context.prec = 2
        report = api.inspect(*pair)
    assert report == {
        "schematic_wires": 204,
        "registration_wires": 90,
        "matched_wires": 171,
        "unmatched_source_wires": 33,
        "unmatched_printed_wires": 33,
        "unmatched_ground_wires": 4,
        "connector_wires": 29,
        "pin_stems": 28,
        "junctions": 37,
        "positive_controls": 2,
        "board_only_wire_ends": 0,
        "nearest_wire_millipt": 7740,
        "mounting_holes": 3,
        "pad_centers": 28,
        "ground_pads": 3,
        "octagon_draws": 56,
        "whole_sheet_verified": False,
        "physical_continuity_verified": False,
        "pour_verified": False,
        "write_authorized": False,
        "review_only": True,
    }


def test_actual_registration_and_each_input_must_be_checked_before_parsing(api, monkeypatch):
    assert api.SOURCE_SHA256 == "a765c8f4d24beb2cbad12ba4a4b815a0153861e60cdec544e9139294537031f1"
    assert api.BOARD_SHA256 == "c27a071f68e2ba8d0b25a218a98d475b20bc76cd47c24e563213413f844d8e2a"
    assert api.PDF_SHA256 == "14c51fee7d65cccf97a7a70a80dc67ab565b2a3941819b5c4bd72cc75f2176c7"
    pair = bind(api, monkeypatch)
    monkeypatch.setattr(api, "_measure", lambda *_: pytest.fail("read before digest verification"))
    for i, raw in enumerate(pair):
        for bad in (None, bytearray(raw), raw[:-1], b"!" + raw[1:]):
            changed = list(pair)
            changed[i] = bad
            with pytest.raises(ValueError, match=r"^unverified power publication$"):
                api.inspect(*changed)


@pytest.mark.parametrize(
    "defect",
    [
        "mirror",
        "wrong_page",
        "seed_missing",
        "duplicate_wire",
        "repaired_remote",
        "pin_stem",
        "junction",
        "control1",
        "control2",
        "wire_through_unreferenced",
        "changed_gap",
        "duplicate_ref",
        "direction",
        "wrong_owner",
        "pad_shape",
        "board_flip",
        "missing_mount",
        "odd_drill",
        "missing_overprint",
        "moved_overprint",
        "misplaced_pad",
    ],
)
def test_bad_geometry_even_when_the_simulated_binding_agrees(api, monkeypatch, defect):
    def mutate(src, pcb, first, second):
        if defect == "mirror":
            for obj in first.lines:
                obj["pts"] = [(595 - x, y) for x, y in obj["pts"]]
        elif defect == "wrong_page":
            second.rotation = 90
        elif defect == "seed_missing":
            first.lines[57] = line(105 + 80j, 110 + 80j, GREEN)
        elif defect == "duplicate_wire":
            first.lines[62] = deepcopy(first.lines[61])
        elif defect == "repaired_remote":
            first.lines[-1] = line(161 + 117j, 162.5 + 117j, GREEN)
        elif defect == "pin_stem":
            first.lines[0]["pts"][0] = (0.0, 0.0)
        elif defect == "junction":
            first.curves[0] = deepcopy(first.curves[1])
        elif defect == "control1":
            first.lines[28]["pts"][0] = plotted(schematic_point(18 + 9.9j))
        elif defect == "control2":
            first.lines[29]["pts"][0] = plotted(schematic_point(20 + 9.9j))
        elif defect == "wire_through_unreferenced":
            first.lines[-1] = line(14 + 40j, 16 + 40j, GREEN)
        elif defect == "changed_gap":
            first.lines[-1] = line(16 + 40j, 16 + 41j, GREEN)
        elif defect == "duplicate_ref":
            ref = src.find(".//pinref[@pin='GND1']")
            ref.set("pin", "GND2")
        elif defect == "direction":
            src.find(".//pin[@name='GND']").set("direction", "pas")
        elif defect == "wrong_owner":
            src.find(".//connect[@pin='GND']").set("pad", "GND1")
        elif defect == "pad_shape":
            pcb.find(".//pad[@name='GND1']").set("shape", "round")
        elif defect == "board_flip":
            for obj in second.curves:
                obj["pts"] = [(595 - x, y) for x, y in obj["pts"]]
                obj["x0"], obj["x1"] = 595 - obj["x1"], 595 - obj["x0"]
        elif defect == "missing_mount":
            second.curves.pop(0)
        elif defect == "odd_drill":
            second.curves[5]["pts"][1] = (0.0, 0.0)
        elif defect == "missing_overprint":
            second.curves.pop(3)
        elif defect == "moved_overprint":
            second.curves[4]["pts"][2] = (0.0, 0.0)
        elif defect == "misplaced_pad":
            second.curves[3:7] = pad_objects(164 + 147j)
        else:
            pytest.fail("unknown defect")

    with pytest.raises(ValueError, match=r"^unverified power publication$"):
        api.inspect(*bind(api, monkeypatch, mutate))


def test_parser_exceptions_and_missing_optional_backend_are_redacted(api, monkeypatch):
    pair = bind(api, monkeypatch)

    def fail(_):
        raise RuntimeError("PRIVATE backend failure")

    for backend in (SimpleNamespace(open=fail), None):
        monkeypatch.setitem(sys.modules, "pdfplumber", backend)
        with pytest.raises(ValueError, match=r"^unverified power publication$"):
            api.inspect(*pair)
