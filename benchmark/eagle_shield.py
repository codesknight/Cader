"""Measure the actual vertical shield text in the first Robo-Badge print set."""

import io
import json
from collections import Counter
from itertools import pairwise

import eagle_centered as centered
import eagle_print_paths as paths
import eagle_published as paper
import eagle_robo as robo
import walrus_sheet as sheet
from walrus_sheet import require, sha

EXPANDED = " ".join(f"SHLD{i}" for i in range(1, 9))
SHORT = "SHLD1*8"

# Replay controls captured from the first damaged proof. The separate publisher
# observation below intentionally disagrees with the expanded CAD caption.
INK = "4aab77d187a548b60d0fd9e5bd8207b032cfff1d05a9116f81d9f9348475a10d"
NOTES = "c14d3772e7deeff952a35449bab12fe6483d793af8e49e2a375517138eb5c396"


def published_word(chars, origin, scale):
    """Read the original pad label in a fixed corridor after wire registration."""
    x, y = origin
    entries = []
    for c in chars:
        a, b, u, d, tx, ty = c["matrix"]
        px, py = (ty - x) / scale, (-tx - y) / scale
        if 210.25 < px < 210.7 and 94.5 < py < 103:
            require(b == u == 0 and a < 0 and d < 0, "different shield direction")
            entries.append((py, px, c["text"]))
    entries.sort()
    require(
        len(entries) == 7
        and all(abs(px - 210.479) < 0.03 for _, px, _ in entries)
        and abs(entries[0][0] - 95.036) < 0.03
        and abs(entries[-1][0] - 102.598) < 0.03
        and all(0.5 < q[0] - p[0] < 2 for p, q in pairwise(entries))
        and "".join(t for _, _, t in entries) == SHORT,
        "wrong published shield caption",
    )
    return len(entries)


def publication(folder):
    import pdfplumber

    schematic = sheet.read(folder / (robo.NAME + ".sch"))
    board = sheet.read(folder / (robo.NAME + ".brd"))
    pdf = sheet.read(folder / (robo.NAME + ".pdf"))
    require(
        (sha(schematic), sha(board), sha(pdf)) == (*robo.PAIR, robo.PDF),
        "unbound shield source",
    )
    scheme = sheet.ET.fromstring(schematic).find("drawing/schematic")
    page = scheme.find("sheets/sheet")
    part = sheet.index(scheme.findall("parts/part"))["USB"]
    lib = sheet.resolve_library(sheet.library_index(scheme), part)
    model = sheet.index(lib.findall("devicesets/deviceset"))[part.get("deviceset")]
    device = sheet.index(model.findall("devices/device"))[part.get("device")]
    (link,) = device.findall("connects/connect[@pin='SHIELD']")
    gate = sheet.index(model.findall("gates/gate"))[link.get("gate")]
    symbol = sheet.index(lib.findall("symbols/symbol"))[gate.get("symbol")]
    (pin,) = symbol.findall("pin[@name='SHIELD']")
    _, pads, _ = robo.blind.boards._inventory(schematic, board)
    require(
        link.get("pad") == EXPANDED
        and pin.get("visible") == "pad"
        and pin.get("rot") == "R90"
        and all(pads["USB", pad] == "GND" for pad in EXPANDED.split()),
        "different shield pin or board contacts",
    )
    with pdfplumber.open(io.BytesIO(pdf)) as book:
        view = book.pages[0]
        convert, scale, _ = paper._fit(*paper._lines(page, view))
        return published_word(view.chars, convert((0, 0)), scale)


def _stamp(items):
    return sha(json.dumps(items, separators=(",", ":"), allow_nan=False).encode())


def _labels(doc, view):
    records = sorted(
        (a["contents"], a["data"]["Rect"])
        for a in view.annots
        if "SHX" in (a["title"] or "").upper() and a["contents"]
    )
    require(
        not view.chars
        and len(view.annots) == len(records) == 197
        and _stamp(records) == NOTES,
        "different folded annotations",
    )
    (ref,) = [
        e for e in doc.modelspace().query("INSERT") if e.get_attrib_text("REF") == "USB"
    ]
    (word,) = [
        e.dxf
        for e in ref.virtual_entities()
        if e.dxftype() == "TEXT" and e.dxf.text.startswith("SHLD")
    ]
    require(
        word.text == EXPANDED
        and word.rotation == 90
        and word.layer == "PINS"
        and not word.invisible
        and abs(word.height - 0.7626) < 1e-8
        and (EXPANDED, [927, 471, 917, 595]) in records,
        "different expanded pad list",
    )
    used = set()
    for item in doc.modelspace().query("TEXT"):
        d = item.dxf
        if d.layer not in ("NET", "NOTES") and d.halign != 1:
            continue
        x, y = paths._approx(d.insert)
        hits = [
            i
            for i, (text, (right, bottom, left, _)) in enumerate(records)
            if d.text == text
            and abs(x - (right if d.rotation == 90 else left)) < 6
            and abs(y - bottom) < 7
        ]
        require(len(hits) == 1 and hits[0] not in used, "unbound folded text")
        used.add(hits[0])
    require(len(used) == 84, "incomplete folded text")


def contacts(ink):
    """Separate the 0.36 pt vertical glyphs from adjacent SHX and symbol edges."""
    shield, other = [], []
    for obj in ink:
        if (
            obj["x1"] < 920.8
            or not 890 <= obj["x0"] <= 924.1
            or obj["y1"] < 473
            or obj["y0"] > 592.3
        ):
            continue
        require(
            obj["stroke"]
            and not obj["fill"]
            and not obj["dash"]
            and all(op[0] in ("m", "l") for op in obj["path"]),
            "unexpected shield path",
        )
        points = tuple((x, 842 - y) for _, (x, y) in obj["path"])
        if (
            obj["linewidth"] == 0.36
            and obj["x0"] >= 920.8
            and obj["x1"] <= 924.1
            and 473 <= obj["y0"] <= obj["y1"] <= 592.3
            and obj["y1"] - obj["y0"] < 2
        ):
            shield.append(points)
        else:
            other.append(points)
    require(len(shield) == 66 and len(other) == 12, "different shield inventory")
    counts = Counter(
        centered._interaction(a, b, c, d)
        for line in shield
        for a, b in pairwise(line)
        for peer in other
        for c, d in pairwise(peer)
    )
    require(counts["cross"] == 17 and counts["touch"] == 1, "different shield contacts")
    return {
        "shield_strokes": len(shield),
        "crossing_segment_pairs": counts["cross"],
        "touching_segment_pairs": counts["touch"],
    }


def plot(doc, proof, file):
    import pdfplumber

    require(proof["window"] == [-12, -12, 275, 192], "different folded window")
    with pdfplumber.open(file) as book:
        (view,) = book.pages
        wires = paths.strokes(view)
        _labels(doc, view)
        keys = (
            "linewidth",
            "stroke",
            "fill",
            "dash",
            "stroking_color",
            "non_stroking_color",
            "path",
        )
        ink = [
            p for p in view.lines + view.curves + view.rects if p["linewidth"] != 0.72
        ]
        require(
            len(ink) == 2506 and _stamp([[p[k] for k in keys] for p in ink]) == INK,
            "different non-wire paths",
        )
        return wires, contacts(ink)
