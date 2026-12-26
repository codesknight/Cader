"""Create new synthetic, editable DXF fixtures. No user drawings, CAD or network access."""

import argparse
import hashlib
import json
from pathlib import Path

import ezdxf

# The design reference is independent of the geometry extracted from each file.
NETS = [
    ["X01:p", "X02:p", "X03:p", "X04:p", "X05:p", "X06:p"],
    ["Y01:p", "Y02:p"],
    ["Y03:p", "Y04:p"],
]
PORTS = {"ROUND": {"p": [0, 0, 0]}, "MODULE": {"p": [0, 0, 0]}}
SETTINGS = {
    "wire_layers": ["WIRE"],
    "reference_attribute": "REF",
    "block_ports": PORTS,
    "expected_nets": NETS,
    "tolerance": 0.000001,
}


def reference(path: Path):
    return {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(), **SETTINGS}


def drawing(case):
    if case not in ("nominal", "branch", "terminal", "multiple", "short"):
        raise ValueError("unknown fixture")
    doc = ezdxf.new("R2018", units=4)
    doc.set_modelspace_vport(height=320, center=(210, 148.5))
    for name, aci, weight in [
        ("FRAME", 8, 18),
        ("INK", 7, 25),
        ("REF", 2, 25),
        ("DEVICE", 7, 35),
        ("NODE", 4, 35),
        ("WIRE", 4, 50),
    ]:
        doc.layers.new(name, dxfattribs={"color": aci, "lineweight": weight})
    ms = doc.modelspace()

    def text(value, x, y, h=3, layer="INK"):
        ms.add_text(
            value,
            dxfattribs={"layer": layer, "height": h, "insert": (x, y), "width": 0.8},
        )

    def line(a, b, layer="FRAME"):
        return ms.add_line(a, b, dxfattribs={"layer": layer})

    def box(left, bottom, right, top, layer="FRAME"):
        ms.add_lwpolyline(
            [(left, bottom), (right, bottom), (right, top), (left, top)],
            close=True,
            dxfattribs={"layer": layer},
        )

    # Two original one-port symbols. Both use the block base as the physical tip.
    round_pin = doc.blocks.new("ROUND")
    round_pin.add_line((-7, 0), (0, 0))
    round_pin.add_circle((-12, 0), 5)
    round_pin.add_circle((-12, 0), 1.7)
    module = doc.blocks.new("MODULE")
    module.add_lwpolyline([(-8, -2), (-6, -2), (-6, 0), (0, 0)])
    module.add_lwpolyline([(-19, -7), (-8, -7), (-8, 7), (-19, 7)], close=True)
    module.add_line((-16, -4), (-16, 4))
    module.add_line((-13, -4), (-13, 4))

    def place(symbol, ref, at, angle, label):
        part = ms.add_blockref(
            symbol, at, dxfattribs={"rotation": angle, "layer": "DEVICE"}
        )
        part.add_attrib("REF", ref, label, dxfattribs={"height": 3.4, "layer": "REF"})

    box(10, 10, 410, 287)
    line((10, 249), (410, 249))
    line((10, 44), (410, 44))
    for x in (227, 304, 363):
        line((x, 10), (x, 44))
    for x in range(60, 410, 50):
        line((x, 287), (x, 284))
        line((x, 10), (x, 13))
    for y in (85, 148, 211):
        line((10, y), (13, y))
        line((407, y), (410, y))
    text("CADER", 23, 266, 8, "NODE")
    line((76, 259), (76, 278))
    text("TERMINAL CONNECTIVITY", 88, 269, 5.8)
    text("SYNTHETIC DRAWING   /   VERIFICATION ONLY", 88, 258, 3.2)
    text("E - 01", 354, 267, 6)
    text("A3     1 / 1", 354, 258, 3)
    text("01", 23, 234, 4.2, "NODE")
    text("BRANCH NETWORK", 38, 234, 4.2)
    text("N1    /    6 PORTS", 335, 234, 3.1)
    line((22, 229), (398, 229))
    place("ROUND", "X01", (54, 211), 0, (37, 197))
    place("ROUND", "X06", (366, 211), 180, (373, 197))
    line((54, 211), (366, 211), "WIRE")
    for j, x in enumerate((108, 176, 244, 312), 2):
        place("MODULE", f"X{j:02}", (x, 169), 90, (x - 5, 142))
        open_here = j == 3 and case in ("branch", "multiple")
        line((x, 169), (x, 205 if open_here else 211), "WIRE")
        # This is a printed marker. Connectivity still requires actual conductor contact.
        ms.add_circle((x, 211), 1.3, dxfattribs={"layer": "NODE"})

    text("02", 23, 128, 4.2, "NODE")
    text("INDEPENDENT PAIRS", 38, 128, 4.2)
    text("N2  +  N3    /    4 PORTS", 319, 128, 3.1)
    line((22, 123), (177, 123))
    line((243, 123), (398, 123))
    place("MODULE", "Y01", (54, 93), 0, (35, 78))
    place("MODULE", "Y02", (366, 93), 180, (370, 78))
    place("ROUND", "Y03", (210, 112), 270, (222, 122))
    place("ROUND", "Y04", (210, 74), 90, (222, 60))
    line((210, 112), (210, 74), "WIRE")
    end = (360 if case in ("terminal", "multiple") else 366, 93)
    if case == "short":
        line((54, 93), (210, 93), "WIRE")
        line((210, 93), end, "WIRE")
    else:
        ms.add_lwpolyline([end, (54, 93)], dxfattribs={"layer": "WIRE"})
    text("CROSSING WITHOUT JUNCTION", 23, 54, 2.8)
    text("TEST CIRCUIT", 23, 31, 3.4, "NODE")
    text("DIRECT LEADS AND T BRANCHES", 23, 18, 4)
    text("REFERENCE", 237, 31, 2.8)
    text("3 NETS", 237, 18, 4.2)
    text("UNITS", 314, 31, 2.8)
    text("mm", 314, 18, 4.2)
    text("REV", 373, 31, 2.8)
    text("01", 373, 18, 4.2)
    return doc


def generate(folder: Path):
    folder.mkdir(parents=True, exist_ok=False)
    for case in ("nominal", "branch", "terminal", "multiple", "short"):
        file = folder / (case + ".dxf")
        drawing(case).saveas(file)
        file.with_suffix(".json").write_text(
            json.dumps(reference(file), indent=2), encoding="utf8"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("new_directory", type=Path)
    generate(parser.parse_args().new_directory)
