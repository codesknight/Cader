"""Synthetic red symbols, anonymous gray marks and independent green controls."""

import importlib
import json
import sys
import xml.etree.ElementTree as ET
from copy import deepcopy
from decimal import localcontext
from itertools import pairwise
from pathlib import Path

import pytest

add = ET.SubElement


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_ground_site")


def example(b, source, board, page):
    # Replace eight unrelated synthetic P390 residuals, preserving the two
    # original board differences, anchors, page fits and all original counts.
    lib = source.find(".//library")
    nets = source.find(".//nets")
    labels = {}

    def symbol(key):
        model = add(lib.find("devicesets"), "deviceset", name=key)
        add(add(model, "gates"), "gate", name="A", symbol=key)
        dev = add(add(model, "devices"), "device", name="")
        return add(lib.find("symbols"), "symbol", name=key), dev

    r, dev = symbol("R")
    dev.set("package", "P")
    links = add(dev, "connects")
    pkg = add(lib.find("packages"), "package", name="P")
    for number, sign in (("1", -1), ("2", 1)):
        add(
            r,
            "pin",
            name=number,
            visible="off",
            length="short",
            direction="pas",
            swaplevel="1",
            rot="R0" if sign < 0 else "R180",
            **b.xy(5.08 * sign),
        )
        add(links, "connect", pin=number, gate="A", pad=number)
        add(pkg, "pad", name=number, drill=".5", **b.xy(sign))
    board.find(".//packages").append(deepcopy(pkg))
    supply, _ = symbol("G")
    add(supply, "pin", name="GND", length="short", direction="sup", rot="R270", **b.xy(2.54j))
    for sym, layer, token, pos in (
        (r, "95", ">NAME", -2.54 + 1.5875j),
        (r, "96", ">VALUE", -2.54 - 3.175j),
        (supply, "96", ">VALUE", -2.54 - 2.54j),
    ):
        add(sym, "text", layer=layer, size="1.778", **b.xy(pos)).text = token

    # Symmetric test body. Opposite terminal has one of two distinguishable symbols.
    left = [-2.54, -1.95 + 0.7j, -1.42 - 0.7j, -0.92 + 0.7j, -0.41 - 0.7j]
    zig = list(pairwise([*left, *(-x for x in left[::-1])]))
    shapes = {"R": zig, "G": [(-1.2, 1.2)], "X": [(-2j, 1.1j)], "Y": [(-1.7 - 0.4j, 1.7 - 0.4j)]}
    for key, shape in shapes.items():
        if key not in ("R", "G"):
            other, _ = symbol(key)
            add(other, "pin", name="P", rot="R90", length="short", direction="sup", **b.xy(-5.08j))
        obj = lib.find(f"symbols/symbol[@name='{key}']")
        for a, c in shape:
            add(
                obj,
                "wire",
                layer="94",
                width="0.2032" if key == "R" else "0.254",
                **b.xy(a, "1"),
                **b.xy(c, "2"),
            )

    def place(key, kind, pos, value=""):
        add(
            source.find(".//parts"),
            "part",
            name=key,
            library="PRIVATE",
            deviceset=kind,
            device="",
            value=value,
        )
        rot = "R90" if kind == "R" and key not in ("R1", "R2", "R18") else "R0"
        add(source.find(".//instances"), "instance", part=key, gate="A", rot=rot, **b.xy(pos))

    def red(key, center, turn=1j):
        if key != "R":
            turn = 1
        for a, c in shapes[key]:
            line = b.line(center + turn * a, center + turn * c, b.RED)
            line["linewidth"] = 0.66 if key == "R" else 0.78
            page.lines.append(line)
        for sign in (1, -1) if key == "R" else (1,) if key == "G" else (-1,):
            step = sign * 2.54 * (turn if key == "R" else 1j)
            end = 0 if key == "G" else step
            page.lines.append(b.line(center + end, center + end + step, b.RED))

    # Invented mark patterns, including two distinct three-stroke characters.
    counts = {"R": 7, "1": 3, "0": 9, "2": 6, "4": 3, "8": 15, "k": 3, "G": 6, "N": 6, "D": 6}

    def gray(x, y):
        edge = b.line(0, 1, (0.31372549,) * 3)
        edge["pts"] = [b.plotted(x), b.plotted(y)]
        page.lines.append(edge)
        return edge

    def text(key, content, pt, rot=1):
        origin = b.schematic_point(pt)
        strokes = []
        for col, ch in enumerate(content):
            for i in range(counts[ch]):
                z = 0.2 + col * 4.98 + i % 3 + 0.3j + 1j * (i // 3)
                w = z + 0.55 + (0.5j if ch == "4" else -0.18j)
                strokes.append(gray(origin + rot * 1j * z, origin + rot * 1j * w))
        labels[key] = strokes

    for i, key in enumerate(("R1", "R2", "R18", "R3", "R4", "R6")):
        q = complex(25.4 + i * 25.4, 63.5)
        place(key, "R", q, "10" if key == "R1" else "1k")
        rot = 1 if i < 3 else 1j
        red("R", q, rot)
        if key in ("R1", "R2", "R4", "R18"):
            text(key, key, q + rot * (-2.54 + 1.5875j), rot)
        if key in ("R1", "R6"):
            text(key + "V", "10" if i == 0 else "1k", q + rot * (-2.54 - 3.175j), rot)
    for i, key in enumerate(("GND1", "GND11")):
        q = complex(180 + 20 * i, 60)
        place(key, "G", q)
        red("G", q)
        text(key, "GND", q - 2.54 - 2.54j)
    for i, key in enumerate(("R10", "R12", "R8", "R14")):
        q = complex(50.8 + 25.4 * i, 25.4)
        base = q - 1.27 * (i + 1)
        place(key, "R", base, "1k")
        add(
            board.find(".//elements"),
            "element",
            name=key,
            library="PRIVATE",
            package="P",
            value="1k",
            **b.xy(q),
        )
        red("R", q)
        text(key, key, q + 1j * (-2.54 + 1.5875j), 1j)
        text(key + "V", "1k", q + 1j * (-2.54 - 3.175j), 1j)
        text(key + "G", "GND", q - 10.16j - 2.54 - 2.54j)
        for sign, number, idx in ((-1, "1", 171 + i), (1, "2", 115 + i)):
            lower = sign < 0
            kind = "G" if lower else "X" if key == "R8" else "Y"
            relative = -10.16j if lower else 12.7j
            partner = f"{kind}{i}"
            place(partner, kind, base + relative)
            red(kind, q + relative)
            segment = nets.find(f"net/segment/pinref[@part='SUP{idx}']/..")
            segment.clear()
            add(segment, "pinref", part=key, gate="A", pin=number)
            add(segment, "pinref", part=partner, gate="A", pin="GND" if lower else "P")
            a, c = sign * 5.08j, sign * 7.62j
            add(segment, "wire", layer="91", **b.xy(base + a, "1"), **b.xy(base + c, "2"))
            page.lines[28 + 29 + idx] = b.line(q + a, q + c, b.GREEN)
            net = "GND" if lower else "DATA"
            signal = board.find(f".//signal[@name='{net}']")
            add(signal, "contactref", element=key, pad=number)

    gray(10 + 10j, 14.92 + 10j)
    gray(12.46 + 10j, 14.92 + 10j)
    return labels


def bind(api, monkeypatch, change=None):
    b = importlib.import_module("test_eagle_power_publication")

    def extend(src, board, page, _second):
        labels = example(b, src, board, page)
        if change:
            change(src, board, page, labels)

    return b.bind(api.vector, monkeypatch, extend)


def test_synthetic_local_evidence_keeps_all_old_mismatches(api, monkeypatch):
    triple = bind(api, monkeypatch)
    register = api.vector._register
    sizes = []

    def record(training, marks):
        sizes.append((len(training), len(marks)))
        return register(training, marks)

    monkeypatch.setattr(api.vector, "_register", record)
    with localcontext() as context:
        context.prec = 2
        observed = api.inspect(*triple)
    assert sizes == [(119, 204), (115, 204), (115, 196)]
    assert "PRIVATE" not in json.dumps(observed)
    assert observed == {
        "schematic_wires": 204,
        "registration_wires": 90,
        "matched_wires": 171,
        "unmatched_source_wires": 33,
        "unmatched_printed_wires": 33,
        "unmatched_ground_wires": 4,
        "vertical_resistors": 7,
        "fixed_resistors": 3,
        "shifted_sites": 4,
        "site_permutations": 24,
        "body_assignments": 6,
        "name_assignments": 1,
        "name_strokes": 70,
        "value_strokes": 24,
        "ground_strokes": 72,
        "gray_close_pairs": 0,
        "overlap_control_mpt": 2460,
        "conditional_ground_wires": 4,
        "conditional_opposite_wires": 4,
        "board_contactrefs": 8,
        "conditional": True,
        "wrong_name_rejected": True,
        "half_turn_symmetric": True,
        "printed_pin_order_verified": False,
        "whole_sheet_verified": False,
        "physical_continuity_verified": False,
        "pour_verified": False,
        "write_authorized": False,
        "review_only": True,
    }


def reject(api, triple):
    with pytest.raises(ValueError, match=r"^unverified ground sites$"):
        api.inspect(*triple)


def test_bound_to_the_previous_triplet_before_any_reader(api, monkeypatch):
    assert (api.SOURCE_SHA256, api.BOARD_SHA256, api.PDF_SHA256) == (
        api.vector.SOURCE_SHA256,
        api.vector.BOARD_SHA256,
        api.vector.PDF_SHA256,
    )
    triple = bind(api, monkeypatch)
    monkeypatch.setattr(api.vector, "_measure", lambda *_: pytest.fail("unregistered input parsed"))
    for i, raw in enumerate(triple):
        for bad in (None, bytearray(raw), raw[:-1], b"!" + raw[1:]):
            changed = list(triple)
            changed[i] = bad
            reject(api, changed)


def test_optional_reader_and_internal_exceptions_are_redacted(api, monkeypatch):
    triple = bind(api, monkeypatch)

    def private(*_):
        raise RuntimeError("PRIVATE")

    monkeypatch.setattr(api, "_measure", private)
    reject(api, triple)
    monkeypatch.setitem(sys.modules, "pdfplumber", None)
    reject(api, triple)


def test_shuffling_the_page_and_reversing_endpoints_does_not_change_assignment(api, monkeypatch):
    def reorder(_src, _board, page, _labels):
        page.lines.reverse()
        for item in page.lines:
            item["pts"].reverse()

    assert api.inspect(*bind(api, monkeypatch, reorder)) == api.inspect(*bind(api, monkeypatch))


@pytest.mark.parametrize(
    "defect",
    (
        "half_turn",
        "pin_position",
        "pin_swap",
        "swaplevel",
        "visible",
        "wrong_board",
        "gnd_supply",
        "name_offset",
        "smash",
        "wrong_name",
        "wrong_value",
        "wrong_ground",
        "same_count",
        "control",
        "duplicate_stroke",
        "foreign_crossing",
        "no_overlap",
        "extra_overlap",
        "zigzag",
        "red_width",
        "missing_template",
        "opposite",
        "hidden_lead",
        "missing_bar",
        "shift_ground",
        "shift_other",
        "inside_crossing",
        "wire_touch",
    ),
)
def test_rebound_material_still_requires_all_controls(api, monkeypatch, defect):
    def mutate(src, board, page, labels):
        r = src.find(".//symbol[@name='R']")
        pin = r.find("pin[@name='1']")
        if defect == "half_turn":
            r.find("wire").set("x1", "-2.7")
        elif defect == "pin_position":
            pin.set("x", "5.08")
        elif defect == "pin_swap":
            # Keep the old audit unchanged by swapping both sides together.
            for item in src.findall(".//deviceset[@name='R']//connect"):
                item.set("pad", "1" if item.get("pad") == "2" else "2")
            for item in board.findall(".//contactref"):
                if item.get("element").startswith("R"):
                    item.set("pad", "1" if item.get("pad") == "2" else "2")
        elif defect == "swaplevel":
            pin.set("swaplevel", "0")
        elif defect == "visible":
            pin.set("visible", "both")
        elif defect == "wrong_board":
            board.find(".//contactref[@element='R8']").set("pad", "2")
        elif defect == "gnd_supply":
            src.find(".//symbol[@name='G']/pin").set("direction", "io")
        elif defect == "name_offset":
            r.find("text").set("x", "-2.3")
        elif defect == "smash":
            src.find(".//instance[@part='R14']").set("smashed", "yes")
        elif defect in ("wrong_name", "wrong_value", "wrong_ground", "control"):
            key = {
                "wrong_name": "R14",
                "wrong_value": "R10V",
                "wrong_ground": "R8G",
                "control": "GND11",
            }[defect]
            labels[key][0]["pts"] = [(x + 0.3, y) for x, y in labels[key][0]["pts"]]
        elif defect == "same_count":
            # Substitute the invented '1' for the '4'. Both have three strokes.
            for item in labels["R14"][-3:]:
                (x, y), (u, _) = item["pts"]
                item["pts"] = [(x, y), (u, y - 0.18)]
        elif defect == "duplicate_stroke":
            page.lines.append(deepcopy(labels["R12"][1]))
        elif defect == "foreign_crossing":
            item = deepcopy(labels["R10"][0])
            (x, y), _ = item["pts"]
            # One end outside the character window: a crop-only check misses this.
            item["pts"] = [(x + 0.2, y - 10), (x + 0.2, y + 10)]
            page.lines.append(item)
        elif defect == "no_overlap":
            page.lines.pop()
        elif defect == "extra_overlap":
            page.lines.append(deepcopy(page.lines[-1]))
        elif defect in ("zigzag", "red_width", "missing_template"):
            strokes = [line for line in page.lines if line["linewidth"] == 0.66]
            if defect == "red_width":
                strokes[-1]["linewidth"] = 0.48
            else:
                page.lines.remove(strokes[0 if defect == "missing_template" else -1])
        elif defect in ("opposite", "missing_bar"):
            lines = [line for line in page.lines if line["linewidth"] == 0.78]
            page.lines.remove(lines[-1 if defect == "opposite" else -2])
        elif defect == "hidden_lead":
            page.lines[-3]["linewidth"] = 0.42
        elif defect in ("shift_ground", "shift_other"):
            line = page.lines[57 + (171 if defect == "shift_ground" else 115)]
            line["pts"] = [(x + 0.3, y) for x, y in line["pts"]]
        elif defect in ("inside_crossing", "wire_touch"):
            (x, y), (u, _) = page.lines[57 + 171]["pts"]
            center = x if defect == "wire_touch" else (x + u) / 2
            page.lines[57 + 99]["pts"] = [(center, y - 3), (center, y + 3)]
        else:
            pytest.fail("unhandled mutation")

    triple = bind(api, monkeypatch, mutate)
    if defect not in ("wrong_board", "gnd_supply"):
        assert api.vector.inspect(*triple)["matched_wires"] == 171
    reject(api, triple)
