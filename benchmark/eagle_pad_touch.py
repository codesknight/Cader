"""Post-reveal, read-only audit of a rectangular land with no pin or signal.

The registered XML pair is the only public input. Infer the footprint pose
from three independent signal endpoint sets, then compare the placed rectangles.
No contours, labels or apparent contacts are used as electrical connections.
"""

from collections import Counter
from fractions import Fraction
from itertools import combinations, product
from math import isqrt

import eagle_five_tree as tree
import eagle_lands as lands
import eagle_power_contacts as xml
import walrus_sheet as sheet
from eagle_peer_review import BOARD_SHA256, SOURCE_SHA256
from walrus_sheet import require

__all__ = ["inspect"]

_TURNS = ("R0", "R90", "R180", "R270")
_LIMIT = Fraction(127, 1000)  # 5 mil in this board's mdSmdSmd, for comparison only.


def _value(node, field):
    raw = node.attrib[field]
    require(xml._NUMBER.fullmatch(raw), "invalid dimension")
    return Fraction(raw)


def _xy(node, suffix=""):
    return _value(node, "x" + suffix), _value(node, "y" + suffix)


def _rotate(point, turn):
    x, y = point
    require(turn in _TURNS, "unsupported rotation")
    return ((x, y), (-y, x), (-x, -y), (y, -x))[_TURNS.index(turn)]


def _box(pad, element):
    """Transform local corners before moving the package into board space."""
    require(
        pad.tag == "smd"
        and {"name", "layer", "x", "y", "dx", "dy"}
        <= pad.attrib.keys()
        <= {"name", "layer", "x", "y", "dx", "dy", "rot"}
        and pad.attrib["layer"] == "1"
        and not len(pad)
        and not (pad.text or "").strip(),
        "unsupported rectangular land",
    )
    dx, dy = _value(pad, "dx") / 2, _value(pad, "dy") / 2
    require(dx > 0 and dy > 0, "empty land")
    x, y = _xy(pad)
    u, v = _xy(element)
    vertices = []
    for s, t in product((-1, 1), repeat=2):
        a, b = _rotate((s * dx, t * dy), pad.get("rot", "R0"))
        i, j = _rotate((x + a, y + b), element.get("rot", "R0"))
        vertices.append((i + u, j + v))
    xs, ys = zip(*vertices, strict=True)
    return min(xs), min(ys), max(xs), max(ys)


def _relation(a, b):
    """Return relation, common edge length, and squared Euclidean separation."""
    require(all(x < u and y < v for x, y, u, v in (a, b)), "empty box")
    x, y = sorted(max(a[i], b[i]) - min(a[i + 2], b[i + 2]) for i in range(2))
    if y < 0:
        return "area_overlaps", 0, 0
    if y == 0:
        return ("shared_edges" if x < 0 else "corner_touches"), -x, 0
    squared = max(x, 0) ** 2 + y**2
    return ("near_gaps" if squared <= _LIMIT**2 else "other_pairs"), 0, squared


def _um(squared):
    # Emit only exact integer micrometres. Never round through a decision.
    scaled = squared * 10**6
    value = isqrt(int(scaled))
    require(value**2 == scaled, "inexact spacing")
    return value


def _survey(boxes):
    require(4 <= len(boxes) <= 256, "unsupported number of rectangles")
    counts = Counter()
    closest = None
    edges = []
    for i, j in combinations(boxes, 2):
        role, length, squared = _relation(boxes[i], boxes[j])
        counts[role] += 1
        if length:
            edges.append((i, j, length))
        elif squared and (closest is None or squared < closest):
            closest = squared
    require(
        len(edges) == 1 and counts["other_pairs"] == counts.total() - 1 and closest,
        "ambiguous pad contact",
    )
    ((a, b, edge),) = edges
    return (
        a,
        b,
        {
            "pairs": counts.total(),
            **{
                key: counts[key]
                for key in (
                    "shared_edges",
                    "corner_touches",
                    "area_overlaps",
                    "near_gaps",
                    "other_pairs",
                )
            },
            "comparison_um": _um(_LIMIT**2),
            "next_gap_um": _um(closest),
            "edge_length_um": _um(edge**2),
        },
    )


def _pose(local, endpoints):
    """Enumerate all quarter turns and translations supported by every pin."""
    require(
        len(local) == len(endpoints) == 3 and local.keys() == endpoints.keys(),
        "wrong pin inventory",
    )
    solutions = []
    for turn in _TURNS:
        offsets = []
        for pad, point in local.items():
            u, v = _rotate(point, turn)
            offsets.append({(x - u, y - v) for x, y in endpoints[pad]})
        solutions.extend((turn, d) for d in set.intersection(*offsets))
    require(len(solutions) == 1, "ambiguous placement")
    return solutions[0]


def _check_pose(pcb, element, pads, assigned):
    nets = sheet.index(pcb.findall("signals/signal"))
    require(len(set(assigned.values())) == 3, "non-independent nets")
    # A different signal or via can invalidate an apparent exclusive endpoint.
    sites = Counter(_xy(v) for v in pcb.findall("signals/signal/via"))
    for line in pcb.findall("signals/signal/wire"):
        if line.get("layer") == "1":
            sites.update((_xy(line, "1"), _xy(line, "2")))
    ends = {}
    for pad, name in assigned.items():
        points = Counter()
        for line in nets[name].findall("wire"):
            if line.get("layer") != "1":
                continue
            require(
                line.attrib.keys() == {"x1", "y1", "x2", "y2", "layer", "width"}
                and not len(line)
                and _value(line, "width") > 0
                and _xy(line, "1") != _xy(line, "2"),
                "ambiguous top trace",
            )
            points.update((_xy(line, "1"), _xy(line, "2")))
        ends[pad] = points
    local = {k: _xy(pads[k]) for k in assigned}
    turn, offset = _pose(local, ends)
    require(
        turn == "R270" and (turn, offset) == (element.get("rot", "R0"), _xy(element)),
        "placement mismatch",
    )
    for k, pad in pads.items():
        u, v = _rotate(_xy(pad), turn)
        site = u + offset[0], v + offset[1]
        if k in assigned:
            require(ends[k][site] == sites[site] == 1, "non-unique terminal")
        else:
            require(sites[site] == 0, "unexpected endpoint on spare")


def _inventory(sch, pcb):
    parts = sheet.index(sch.findall("parts/part"))
    lib_s = sheet.library_index(sch)
    lib_b = sheet.library_index(pcb)
    items = sheet.index(pcb.findall("elements/element"))
    boxes = {}
    for key, owner in items.items():
        lib = sheet.resolve_library(lib_b, owner)
        pkg = sheet.index(lib.findall("packages/package"))[owner.attrib["package"]]
        rects = sheet.index(pkg.findall("smd"))
        if not rects:
            continue
        part = parts[key]
        other = sheet.resolve_library(lib_s, part)
        model = sheet.index(other.findall("devicesets/deviceset"))[
            part.attrib["deviceset"]
        ]
        variant = sheet.index(model.findall("devices/device"))[part.attrib["device"]]
        original = sheet.index(other.findall("packages/package"))[
            variant.attrib["package"]
        ]
        require(
            (lib.get("name"), lib.get("urn")) == (other.get("name"), other.get("urn"))
            and original.attrib == pkg.attrib
            and sheet.ET.tostring(original).strip() == sheet.ET.tostring(pkg).strip(),
            "different schematic footprint",
        )
        for name, rect in rects.items():
            boxes[key, name] = _box(rect, owner)
    return items, boxes


def _check_links(sch, pcb, owner, ground, extra, element, assigned):
    part = sheet.index(sch.findall("parts/part"))[owner]
    lib = sheet.resolve_library(sheet.library_index(sch), part)
    model = sheet.index(lib.findall("devicesets/deviceset"))[part.attrib["deviceset"]]
    (gate,) = model.findall("gates/gate")
    symbol = sheet.index(lib.findall("symbols/symbol"))[gate.attrib["symbol"]]
    pins = sheet.index(symbol.findall("pin"))
    device = sheet.index(model.findall("devices/device"))[part.attrib["device"]]
    package = sheet.index(lib.findall("packages/package"))[device.attrib["package"]]
    pads = sheet.index(package.findall("smd"))
    require(
        len(pads) == 4
        and len(pins) == 3
        and set(assigned) == pads.keys() - {extra}
        and extra in pads
        and assigned[ground] == "GND"
        and all(p.get("rot") == "R90" for p in pads.values())
        and all(
            n.tag == "smd"
            or (n.tag == "description" and not len(n) and not n.attrib)
            or (
                n.tag in {"wire", "circle", "text"}
                and n.get("layer") in {"21", "25", "27", "51"}
                and not len(n)
            )
            for n in package
        ),
        "wrong local footprint",
    )
    (inst,) = [
        n
        for n in sch.findall("sheets/sheet/instances/instance")
        if n.get("part") == owner
    ]
    require(inst.get("gate") == gate.get("name"), "unplaced gate")
    links = sheet.index(device.findall("connects/connect"), "pin")
    require(
        pins.keys() == links.keys()
        and all(
            n.get("gate") == gate.get("name")
            and n.attrib.keys() == {"gate", "pin", "pad"}
            for n in links.values()
        )
        and {n.get("pad") for n in links.values()} == assigned.keys(),
        "wrong local mapping",
    )
    seen = {}
    for name, net in sheet.index(sch.findall("sheets/sheet/nets/net")).items():
        for ref in net.findall("segment/pinref"):
            if ref.get("part") == owner:
                pin = ref.attrib["pin"]
                require(
                    ref.get("gate") == gate.get("name") and pin not in seen,
                    "ambiguous pin",
                )
                seen[pin] = name
    require(
        seen == {k: assigned[v.attrib["pad"]] for k, v in links.items()},
        "terminal disagreement",
    )
    _check_pose(pcb, element, pads, assigned)
    return {
        "footprint_pads": len(pads),
        "mapped_pins": len(links),
        "distinct_signals": len(set(seen.values())),
    }


def _measure(source, board):
    sch = tree._document(source, "schematic")
    pcb = tree._document(board, "board")
    layers = sheet.index(
        sheet.ET.fromstring(board).findall("drawing/layers/layer"), "number"
    )
    (rule,) = [
        n for n in pcb.findall("designrules/param") if n.get("name") == "mdSmdSmd"
    ]
    require(
        layers["1"].get("name") == "Top"
        and layers["1"].get("active") == "yes"
        and rule.get("value") == "5mil"
        and not len(rule)
        and all(n.attrib.keys() == {"part", "gate", "pin"} for n in sch.iter("pinref"))
        and all(n.attrib.keys() == {"element", "pad"} for n in pcb.iter("contactref")),
        "different comparison layer or reference",
    )
    audit = lands.audit(source, board)
    _, contacts = lands._layout(pcb)
    require(
        audit["status"] == "matched" and audit["connected_pads"] == len(contacts),
        "different contact inventory",
    )
    elements, boxes = _inventory(sch, pcb)
    (spare,) = boxes.keys() - contacts.keys()
    a, b, report = _survey(boxes)
    require(spare in (a, b) and a[0] == b[0], "unexpected contact owners")
    gnd = a if spare == b else b
    g = boxes[gnd]
    f = boxes[spare]
    require(
        g[2] == f[0] and f[1] < g[1] < g[3] < f[3] and g[1] + g[3] == f[1] + f[3],
        "expected entire right edge",
    )
    owner = spare[0]
    assigned = {k[1]: v for k, v in contacts.items() if k[0] == owner}
    check = _check_links(sch, pcb, owner, gnd[1], spare[1], elements[owner], assigned)
    return {
        "status": "edge_contact_only",
        "rectangular_pads": len(boxes),
        "assigned_pads": len(boxes.keys() & contacts.keys()),
        "unassigned_pads": len(boxes.keys() - contacts.keys()),
        **report,
        "vertical_edge": g[2] == f[0],
        **check,
        "ground_pads": sum(name == "GND" for name in contacts.values()),
        "review_only": True,
        "write_authorized": False,
        "physical_continuity_verified": False,
        "drc_verified": False,
        "engineering_verified": False,
    }


def inspect(source: bytes, board: bytes) -> dict:
    """Only the registered originals are eligible. Return aggregate evidence."""
    try:
        with tree._validation():
            require(
                all(
                    type(data) is bytes and 0 < len(data) < 2**21
                    for data in (source, board)
                )
                and (sheet.sha(source), sheet.sha(board))
                == (SOURCE_SHA256, BOARD_SHA256),
                "different input pair",
            )
            return _measure(source, board)
    except ValueError:
        raise ValueError("unverified rectangular pad contact") from None
