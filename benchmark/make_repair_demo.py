"""Create new synthetic, editable DXF fixtures. No user drawings, CAD or network access."""

import argparse
import hashlib
import json
import runpy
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
    if path.stem in ("joint", "three-arm", "routed", "routed-mixed"):
        return {
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            **SETTINGS,
            "expected_nets": [NETS[0], [*NETS[1], "Y05:p"], NETS[2]],
            "junctions": [[150, 93, 0]],
        }
    return {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(), **SETTINGS}


def drawing(case):
    if case == "routed-mixed":
        doc = drawing("routed")
        ms = doc.modelspace()
        for line in list(ms.query('LINE[layer=="WIRE"]')):
            if line.dxf.start in ((176, 169, 0), (244, 169, 0)):
                line.dxf.end = (line.dxf.start.x, 205)
            elif line.dxf.start == (210, 112, 0):
                ms.delete_entity(line)
        path = [(210, 112), (210, 104), (222, 104), (222, 98), (210, 98), (210, 77)]
        for a, b in zip(path[:-1], path[1:], strict=True):
            ms.add_line(b, a, dxfattribs={"layer": "WIRE"})
        for entity in ms.query("TEXT"):
            if entity.dxf.text == "THREE OPEN LEADS":
                entity.dxf.text = "ROUTED LEADS"
        return doc
    if case == "routed":
        doc = drawing("three-arm")
        ms = doc.modelspace()
        (lead,) = [
            e for e in ms.query('LINE[layer=="WIRE"]') if e.dxf.start == (54, 93, 0)
        ]
        ms.delete_entity(lead)
        path = [(54, 93), (86, 93), (86, 101), (110, 101), (110, 93), (144, 93)]
        for i, (a, b) in enumerate(zip(path[:-1], path[1:], strict=True)):
            start, end = (b, a) if i % 2 else (a, b)
            ms.add_line(start, end, dxfattribs={"layer": "WIRE"})
        return doc
    if case not in (
        "nominal",
        "branch",
        "terminal",
        "multiple",
        "short",
        "same-net",
        "joint",
        "mixed",
        "chains",
        "fork",
        "three-arm",
    ):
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
        open_here = (
            j == 3 and case in ("branch", "multiple", "mixed", "chains", "fork")
        ) or (case == "same-net" and j in (3, 4))
        line((x, 169), (x, 205 if open_here else 211), "WIRE")
        # This is a printed marker. Connectivity still requires actual conductor contact.
        ms.add_circle((x, 211), 1.3, dxfattribs={"layer": "NODE"})

    text("02", 23, 128, 4.2, "NODE")
    text(
        "MARKED TEE"
        if case == "three-arm"
        else "MARKED PIN"
        if case == "joint"
        else "INDEPENDENT PAIRS",
        38,
        128,
        4.2,
    )
    text(
        f"N2  +  N3    /    {5 if case in ('joint', 'three-arm') else 4} PORTS",
        319,
        128,
        3.1,
    )
    line((22, 123), (177, 123))
    line((243, 123), (398, 123))
    place("MODULE", "Y01", (54, 93), 0, (35, 78))
    if case == "joint":
        place("ROUND", "Y02", (150, 93), 225, (169, 105))
        place("ROUND", "Y05", (150, 64), 90, (158, 53))
    else:
        place("MODULE", "Y02", (366, 93), 180, (370, 78))
    if case == "three-arm":
        place("ROUND", "Y05", (150, 64), 90, (158, 53))
    place("ROUND", "Y03", (210, 112), 270, (222, 122))
    place("ROUND", "Y04", (210, 74), 90, (222, 60))
    line((210, 112), (210, 74), "WIRE")
    end = (360 if case in ("terminal", "multiple") else 366, 93)
    if case in ("joint", "three-arm"):
        if case == "three-arm":
            line((155, 93), (366, 93), "WIRE")
        line((54, 93), (144, 93), "WIRE")
        line((150, 89), (150, 64), "WIRE")
        ms.add_circle((150, 93), 1.3, dxfattribs={"layer": "NODE"})
    elif case in ("mixed", "chains"):
        line((54, 93), (135, 93), "WIRE")
        for x in (80, 135):
            ys = (
                [93, 211]
                if case == "mixed"
                else ([211, 160, 93] if x == 80 else [93, 137, 171, 211])
            )
            for low, high in zip(ys, ys[1:], strict=False):
                line((x, low), (x, high), "WIRE")
        ms.add_lwpolyline(
            [(366, 93), (279, 93), (279, 86), (210, 86)], dxfattribs={"layer": "WIRE"}
        )
    elif case == "fork":
        line((54, 93), end, "WIRE")
        line((80, 93), (80, 211), "WIRE")
        center = (135, 151)
        for dest in [(135, 211), (135, 93), (200, 151)]:
            line(center, dest, "WIRE")
        line((200, 151), (200, 100), "WIRE")
        line((200, 100), (210, 100), "WIRE")
        ms.add_circle(center, 1.3, dxfattribs={"layer": "NODE"})
    elif case == "short":
        line((54, 93), (210, 93), "WIRE")
        line((210, 93), end, "WIRE")
    else:
        ms.add_lwpolyline([end, (54, 93)], dxfattribs={"layer": "WIRE"})
    text(
        {
            "joint": "OPEN AT MARKED PIN",
            "three-arm": "THREE OPEN LEADS",
            "mixed": "CHECK BOTH BRIDGES",
            "chains": "CHECK BOTH CHAINS",
            "fork": "CHECK THREE NETS",
        }.get(case, "CROSSING WITHOUT JUNCTION"),
        23,
        54,
        2.8,
    )
    text("TEST CIRCUIT", 23, 31, 3.4, "NODE")
    text("DIRECT LEADS AND T BRANCHES", 23, 18, 4)
    text("REFERENCE", 237, 31, 2.8)
    text("3 NETS", 237, 18, 4.2)
    text("UNITS", 314, 31, 2.8)
    text("mm", 314, 18, 4.2)
    text("REV", 373, 31, 2.8)
    text("01", 373, 18, 4.2)
    return doc


def library(folder):
    """Independently drawn at double scale, with different names and entity order."""
    doc = ezdxf.new("R2018", units=4)
    pin = doc.blocks.new("A01")
    pin.add_circle((-24, 0), 3.4)
    pin.add_circle((-24, 0), 10)
    pin.add_line((0, 0), (-14, 0))
    module = doc.blocks.new("A02")
    module.add_line((-26, 8), (-26, -8))
    module.add_line((-32, 8), (-32, -8))
    module.add_lwpolyline([(-38, 14), (-16, 14), (-16, -14), (-38, -14)], close=True)
    module.add_lwpolyline([(0, 0), (-12, 0), (-12, -4), (-16, -4)])
    doc.modelspace().add_blockref("A01", (40, 40))
    doc.modelspace().add_blockref("A02", (110, 40))
    file = folder / "library.dxf"
    doc.saveas(file)
    labels = {
        "family": "reference-A",
        "sha256": hashlib.sha256(file.read_bytes()).hexdigest(),
        "blocks": {"A01": "contact", "A02": "module"},
    }
    (folder / "labels.json").write_text(json.dumps(labels, indent=2), encoding="utf8")
    builder = Path(__file__).with_name("build_equipment_catalog.py")
    return runpy.run_path(str(builder))["compile_catalog"](file, labels)


def generate(folder: Path):
    folder.mkdir(parents=True, exist_ok=False)
    equipment = {
        "family": "sheet-B",
        "prototypes": library(folder),
        "expected": {
            **dict.fromkeys(["X01", "X06", "Y03", "Y04"], "contact"),
            **dict.fromkeys(["X02", "X03", "X04", "X05", "Y01", "Y02"], "module"),
        },
    }
    for case in (
        "nominal",
        "branch",
        "terminal",
        "multiple",
        "short",
        "same-net",
        "joint",
        "mixed",
        "chains",
        "fork",
        "three-arm",
        "routed",
        "routed-mixed",
    ):
        file = folder / (case + ".dxf")
        drawing(case).saveas(file)
        file.with_suffix(".json").write_text(
            json.dumps(reference(file), indent=2), encoding="utf8"
        )
    (folder / "same-net-equipment.json").write_text(
        json.dumps(
            {**reference(folder / "same-net.dxf"), "equipment": equipment}, indent=2
        ),
        encoding="utf8",
    )
    (folder / "multiple-equipment.json").write_text(
        json.dumps(
            {**reference(folder / "multiple.dxf"), "equipment": equipment}, indent=2
        ),
        encoding="utf8",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("new_directory", type=Path)
    generate(parser.parse_args().new_directory)
