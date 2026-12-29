"""Synthetic two-name schematic and independent anonymous print vectors."""

import importlib
import json
import random
import sys
import xml.etree.ElementTree as ET
from contextlib import nullcontext
from copy import deepcopy
from decimal import localcontext
from pathlib import Path
from types import SimpleNamespace

import pytest

add = ET.SubElement
GREEN = (0, 0.501960784, 0)
RED = (0.501960784, 0, 0)
GRAY = (0.501960784,) * 3
BYTES = b"synthetic PDF"


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_supply_print")


def xy(q, k=""):
    return {"x" + k: f"{q.real * 2.54:.6f}", "y" + k: f"{q.imag * 2.54:.6f}"}


def paper(q):
    return 540 + 720j - 2.88j * q.conjugate()


def sample():
    raw, board = importlib.import_module("test_eagle_supply_alias").pair()
    s = ET.fromstring(raw)
    instances = s.find(".//instances")
    parts = s.find(".//parts")
    sheet = s.find(".//sheet")
    nets = sheet.find("nets")
    local, remote = nets.find("net[@name='Secret']").findall("segment")
    default = nets.find("net[@name='RAIL']")
    symbol = s.find(".//symbol[@name='S']")
    symbol.find("pin").attrib.update(length="short", rot="R90", **xy(-1j))
    symbol.find("text").attrib.update(rot="R90", size="1.778", **xy(-1 - 2j))
    for x in (-0.5, 0.5):
        add(symbol, "wire", layer="94", width="0.254", **xy(0, "1"), **xy(x - 0.75j, "2"))
    page = SimpleNamespace(width=612, height=792, rotation=0, lines=[], curves=[], chars=[])
    objects = {}

    def stroke(points, color=GRAY, width=0.18):
        row = {
            "pts": [(p.real, p.imag) for p in points],
            "path": [("m",)] + [("l",)] * (len(points) - 1),
            "stroke": True,
            "fill": False,
            "linewidth": width,
            "stroking_color": color,
        }
        (page.lines if len(points) == 2 else page.curves).append(row)
        return row

    def word(name, origin, owner=False, rot=1):
        # Unique short patterns. Each path has two or three line segments
        # except for the three single-stroke paths of the longer word.
        objects[name] = []
        for i in range(19 if owner else 14):
            line = [0, 0.3 + 0.12j, 0.6]
            if owner and i >= 16:
                line.pop()
            elif not owner and i < 4:
                line.append(0.48 + 0.18j)
            objects[name].append(stroke([origin + rot * (p + i * 0.30j) for p in line]))

    def place(name, q):
        inst = instances.find(f"instance[@part='{name}']")
        inst.attrib.update(xy(q))
        return inst

    def chain(segment, a, d, n):
        for i in range(n):
            u, v = a + i * d, a + (i + 1) * d
            add(segment, "wire", layer="91", width="0.1524", **xy(u, "1"), **xy(v, "2"))
            stroke([paper(u), paper(v)], GREEN)
        return a + n * d

    def supply(q, rot="R0"):
        direction = 1j if rot == "R270" else 1
        at = paper(q)
        for sign in (-1, 1):
            stroke([at, at + direction * (2.16 + sign * 1.44j)], RED, 0.30)
        stroke([at, at + direction * 2.88], RED)
        return q - 1j * direction.conjugate()

    q = 35 + 45j
    target = place("Local", q)
    target.find("attribute").attrib.update(size="1.778", rot="R180", **xy(q + 1 + 1j))
    word("target", paper(q) - 2.76 - 2.82j, True)
    local.remove(local.find("wire"))
    place("A", chain(local, supply(q), -1j, 11))
    start = 70 + 40j
    remote.remove(remote.find("wire"))
    place("B", start)
    place("C", chain(remote, start, 1, 10))
    tag = start + 4.5
    remote.find("label").attrib.update(size="1.778", **xy(tag))
    word("owner", paper(tag) - 1.92 - 6.36j, True)

    default.remove(default.find("segment"))
    for i in range(17):
        name = "Peer" if i == 0 else f"Control{i}"
        if i:
            add(parts, "part", name=name, library="L", deviceset="RAIL", device="")
            add(instances, "instance", part=name, gate="G")
        seg = add(default, "segment")
        add(seg, "pinref", part=name, gate="G", pin="RAIL")
        pos = complex(20 + i % 9 * 10, 60 + i // 9 * 12)
        angle = "R0" if i < 14 else "R270" if i < 16 else "MR0"
        inst = place(name, pos)
        if angle != "R0":
            inst.set("rot", angle)
        direction = -1 if angle == "R270" else -1j
        end = chain(seg, supply(pos, angle), direction, 5 if i < 4 else 4)
        if i == 0:
            place("D", end)
            add(seg, "pinref", part="D", gate="G", pin="P")
            label = pos - 3.5j
            add(seg, "label", layer="95", size="1.778", **xy(label))
            word("default", paper(label) - 1.92 - 6.6j)
        if i < 16:
            base = paper(pos) + (-4.86 - 0.9j if i >= 14 else -0.9 + 3.54j)
            word(name, base, rot=1 if i >= 14 else -1j)
            if i in (13, 15):
                stroke([base - 3, base + 0.12])

    training = add(nets, "net", name="Control")
    for i in range(675):
        pos = complex(10 + 3 * (i % 25), 100 + 3 * (i // 25))
        chain(add(training, "segment"), pos, 1 if i % 2 else 1j, 1)
    return s, board, page, objects


def bind(api, monkeypatch, project):
    root, board, page, _ = project
    data = ET.tostring(root), board, BYTES
    monkeypatch.setattr(api, "_FILES", tuple((api.sha(r), len(r)) for r in data))
    monkeypatch.setattr(api.alias, "SOURCE_SHA256", api.sha(data[0]))
    monkeypatch.setattr(api.alias, "BOARD_SHA256", api.sha(board))
    monkeypatch.setitem(
        sys.modules,
        "pdfplumber",
        SimpleNamespace(open=lambda _: nullcontext(SimpleNamespace(pages=[page]))),
    )
    return data


def test_control_exclusion_and_shuffled_geometry(api, monkeypatch):
    project = sample()
    page = project[2]
    data = bind(api, monkeypatch, project)
    with localcontext() as ctx:
        ctx.prec = 2
        report = api.inspect(*data)
    assert "Secret" not in json.dumps(report)
    assert report == {
        "registration_wires": 675,
        "explicit_wires": 21,
        "default_wires": 72,
        "matched_wires": 768,
        "wire_tolerance_mpt": 85,
        "symbol_strokes": 3,
        "symbol_wire_ends": 1,
        "instance_paths": 19,
        "explicit_paths": 19,
        "default_paths": 14,
        "instance_segments": 35,
        "explicit_segments": 35,
        "default_segments": 32,
        "omissions_rejected": 19,
        "substitutions_rejected": 342,
        "same_symbol_controls": 17,
        "controls_upright": 13,
        "controls_rotated": 1,
        "controls_crossing_boundary": 2,
        "controls_mirrored": 1,
        "instance_matches_explicit": True,
        "instance_matches_default": False,
        "alias_verified": False,
        "electrical_verified": False,
        "engineering_verified": False,
        "print_legibility_verified": False,
        "whole_page_verified": False,
        "baseline_admitted": False,
        "review_only": True,
        "write_authorized": False,
        "repair_authorized": False,
    }
    rng = random.Random(394)
    for order in (page.curves, page.lines):
        rng.shuffle(order)
        for path in order:
            path["pts"].reverse()
    assert api.inspect(*data) == report


def reject(api, data):
    with pytest.raises(ValueError, match="^unverified supply print$"):
        api.inspect(*data)


def test_registration_is_checked_before_parse(api, monkeypatch):
    assert api.alias.SOURCE_SHA256 == api.SOURCE_SHA256
    assert api.alias.BOARD_SHA256 == api.BOARD_SHA256
    assert api.PDF_SHA256 == "bb144f4a39cadbd9b3c026e2b3245b3f0ab14abd78f4e3a0c1bdcfb46ae1af90"
    data = bind(api, monkeypatch, sample())
    monkeypatch.setattr(api.alias, "inspect", lambda *_: pytest.fail("access before binding"))
    for i, raw in enumerate(data):
        for bad in (None, memoryview(raw), bytearray(raw), raw[:-1], raw[:-1] + b"!"):
            changed = list(data)
            changed[i] = bad
            reject(api, changed)


def test_missing_reader_and_private_failure(api, monkeypatch):
    def fail(_):
        raise RuntimeError("Secret reader")

    triple = bind(api, monkeypatch, sample())
    for obj in (None, SimpleNamespace(open=fail)):
        monkeypatch.setitem(sys.modules, "pdfplumber", obj)
        reject(api, triple)


@pytest.mark.parametrize(
    "defect",
    (
        "replace",
        "omit",
        "same_count",
        "default",
        "owner",
        "turned",
        "peer",
        "mirrored",
        "cross",
        "hidden",
        "different_width",
        "different_gray",
        "off_grid",
        "shift_little",
        "extra_move",
        "lost_boundary",
        "extra_boundary",
        "no_reuse",
        "nonlinear",
    ),
)
def test_whole_path_controls(api, defect):
    _, _, page, words = sample()
    controls = []
    for i in range(17):
        p = complex(20 + i % 9 * 10, 60 + i // 9 * 12)
        rot = "R0" if i < 14 else "R270" if i < 16 else "MR0"
        controls.append((paper(p), rot))
    target = words["target"]
    if defect == "replace":
        target[0]["pts"] = target[1]["pts"]
    elif defect == "omit":
        page.curves.remove(target[2])
    elif defect in ("same_count", "default", "owner", "turned", "peer"):
        key = {"same_count": "target", "turned": "Control14", "peer": "Peer"}.get(defect, defect)
        pts = words[key][2]["pts"]
        x, y = pts[1]
        pts[1] = (x + 0.18, y)
    elif defect == "mirrored":
        controls[-1] = (controls[-1][0], "R0")
    elif defect in ("cross", "extra_boundary"):
        item = deepcopy(target[0] if defect == "cross" else words["Peer"][1])
        x, y = item["pts"][0]
        item["pts"] = [(x - 4, y), (x, y), (x + 12, y)]
        page.curves.append(item)
    elif defect == "hidden":
        target[1]["stroke"] = False
    elif defect == "different_width":
        target[1]["linewidth"] = 0.12
    elif defect == "different_gray":
        target[1]["stroking_color"] = (0.498039215,) * 3
    elif defect == "off_grid":
        x, y = target[1]["pts"][0]
        target[1]["pts"][0] = (x + 0.001, y)
    elif defect in ("shift_little", "extra_move"):
        for line in target:
            line["pts"] = [
                (x + (0.18 if defect == "shift_little" else 12), y) for x, y in line["pts"]
            ]
    elif defect == "lost_boundary":
        page.lines.remove(
            next(
                row
                for row in page.lines
                if row["stroking_color"] == GRAY and abs(row["pts"][0][0] - row["pts"][1][0]) > 2
            )
        )
    elif defect == "no_reuse":
        page.curves.append(deepcopy(words["default"][0]))
    elif defect == "nonlinear":
        target[0]["path"][1] = ("c",)
    with pytest.raises(ValueError):
        api.glyphs.measure(page, paper(35 + 45j), paper(74.5 + 40j), paper(20 + 56.5j), controls)


@pytest.mark.parametrize(
    "defect",
    ("end_on_wrong_net", "not_endpoint", "additional", "unjoined", "extra_wing", "wide", "split"),
)
def test_arrow_needs_single_exact_segment_contact(api, defect):
    center, tip = 0j, 2.88 + 0j
    red = []
    for q, w in ((tip, 0.18), (2.16 + 1.44j, 0.3), (2.16 - 1.44j, 0.3)):
        line = (center, q)
        red.append(
            (line, dict(pts=line, path=[("m",), ("l",)], linewidth=w, stroke=True, fill=False))
        )
    green = {0: (tip, tip + 1)}
    allowed = {0}
    assert api._supply(center, "R0", red, green, allowed) == (3, 0)
    if defect == "end_on_wrong_net":
        allowed = {1}
    elif defect == "not_endpoint":
        green[0] = (tip - 0.3, tip + 1)
    elif defect == "additional":
        green[1] = (tip, tip + 1j)
    elif defect == "unjoined":
        green[0] = (tip + 0.06, tip + 1)
    elif defect == "extra_wing":
        red.append(red[1])
    elif defect == "wide":
        red[0][1]["linewidth"] = 0.3
    elif defect == "split":
        red[0] = ((center + 0.06, tip), red[0][1])
    with pytest.raises(ValueError):
        api._supply(center, "R0", red, green, allowed)


@pytest.mark.parametrize(
    "defect",
    (
        "source_slot",
        "board_net",
        "wrong_value",
        "mirrored_attribute",
        "wrong_symbol",
        "default_layer",
        "holdout_shift",
        "duplicate",
        "page",
        "searchable",
        "lost_scope",
    ),
)
def test_rebound_inputs_do_not_override_old_refusal_or_geometry(api, monkeypatch, defect):
    src, board, page, objects = sample()
    if defect == "source_slot":
        src.find(".//instance[@part='Local']/attribute").set("x", "0")
    elif defect == "board_net":
        board = board.replace(b'name="Secret"', b'name="Foreign"')
    elif defect == "wrong_value":
        src.find(".//part[@name='Local']").set("value", "RAIL")
    elif defect == "mirrored_attribute":
        src.find(".//instance[@part='Local']/attribute").set("rot", "MR180")
    elif defect == "wrong_symbol":
        src.find(".//symbol[@name='S']/wire").set("layer", "95")
    elif defect == "default_layer":
        src.find(".//net[@name='RAIL']//label").set("layer", "97")
    elif defect in ("holdout_shift", "duplicate"):
        green = [line for line in page.lines if line["stroking_color"] == GREEN]
        green[0]["pts"] = (
            green[1]["pts"]
            if defect == "duplicate"
            else [(x + 0.12, y) for x, y in green[0]["pts"]]
        )
    elif defect == "page":
        page.rotation = 180
    elif defect == "searchable":
        page.chars.append("Secret")
    elif defect == "lost_scope":
        check = api.alias.inspect
        monkeypatch.setattr(
            api.alias, "inspect", lambda *args: check(*args) | {"write_authorized": True}
        )
    data = bind(api, monkeypatch, (src, board, page, objects))
    reject(api, data)
