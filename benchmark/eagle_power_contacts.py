"""Read-only comparison of explicit EAGLE pinrefs with board contactrefs.

The original pad audit remains authoritative even if every difference is
localized. A contour, a wire endpoint and a pin direction are distinct XML
observations. None establishes a poured connection or electrical continuity.
"""

import re
import xml.etree.ElementTree as ET
from collections import Counter
from decimal import Context, Decimal, localcontext
from itertools import combinations

import eagle_lands as lands
from walrus_sheet import require, transform

_MISMATCH = "pin-to-signal mismatch"
_LIMIT = 3 * 1024**2
_DECLARATION = re.compile(
    r"""<\?xml\s+version=["']1\.0["'](?:\s+encoding=["']utf-8["'])?\s*\?>""",
    re.IGNORECASE,
)
_DTD = '<!DOCTYPE eagle SYSTEM "eagle.dtd">'
_NUMBER = re.compile(r"[+-]?[0-9]{1,7}(?:\.[0-9]{1,9})?")
_COPPER = {str(n) for n in range(1, 17)}


def _document(raw, kind):
    # Bound both parser input and the repeated library lookups in the old audit.
    require(type(raw) is bytes and 0 < len(raw) <= _LIMIT, "invalid input")
    require(b"\0" not in raw and raw.count(b"<") <= 60000, "invalid XML")
    text = raw.decode("utf-8-sig").lstrip()
    text = _DECLARATION.sub("", text, count=1) if text.startswith("<?xml") else text
    body = text.lstrip().removeprefix(_DTD)
    require("<!" not in body and "<?" not in body, "unexpected XML")
    root = ET.fromstring(raw)
    require(root.tag == "eagle" and len(root.findall("drawing")) == 1, "invalid root")
    doc = root.find("drawing/" + kind)
    require(doc is not None, "expected EAGLE pair")
    counts = Counter()
    todo = [(root, 1)]
    while todo:
        node, depth = todo.pop()
        require(depth <= 24 and "{" not in node.tag, "unsupported XML")
        counts[node.tag] += 1
        if node.tag in ("pinref", "contactref", "connect"):
            require(not len(node) and not (node.text or "").strip(), "nested reference")
        for name, value in node.attrib.items():
            require("{" not in name, "unsupported XML")
            if name in ("name", "element", "part", "pin", "gate", "pad"):
                require(len(value) <= 1024, "long identity")
                if node.tag not in ("device", "technology") or name != "name":
                    require(value and value == value.strip(), "invalid identity")
        todo.extend((child, depth + 1) for child in node)
    require(counts["board"] + counts["schematic"] == 1, "ambiguous drawing")
    require(
        sum(counts.values()) * (counts["pinref"] + counts["element"]) <= 30_000_000
        and counts["element"] * (counts["pad"] + counts["smd"]) <= 1_000_000,
        "input complexity",
    )
    # A misplaced reference must never disappear through a narrow XPath query.
    paths = (
        "libraries/library",
        "libraries/library/symbols/symbol/pin",
        "libraries/library/devicesets/deviceset/gates/gate",
        "libraries/library/packages/package/pad",
        "libraries/library/packages/package/smd",
        "parts/part",
        "sheets/sheet",
        "sheets/sheet/instances/instance",
        "sheets/sheet/nets/net",
        "sheets/sheet/nets/net/segment/pinref",
        "sheets/sheet/nets/net/segment/junction",
        "elements/element",
        "signals/signal",
        "signals/signal/contactref",
        "libraries/library/devicesets/deviceset/devices/device/connects/connect",
    )
    for path in paths:
        require(
            len(doc.findall(path)) == counts[path.rsplit("/", 1)[1]],
            "misplaced reference",
        )
    return doc


def _point(node, suffix=""):
    coords = tuple(node.attrib[key + suffix] for key in "xy")
    require(all(_NUMBER.fullmatch(v) for v in coords), "unsupported coordinate")
    return tuple(map(Decimal, coords))


def _side(a, b, point):
    return (b[0] - a[0]) * (point[1] - a[1]) - (b[1] - a[1]) * (point[0] - a[0])


def _on(point, a, b):
    return _side(a, b, point) == 0 and all(
        min(x, y) <= p <= max(x, y) for p, x, y in zip(point, a, b, strict=True)
    )


def _straddles(a, b, c, d):
    # Compare signs directly. A product of two determinants could need 68 digits.
    left, right = _side(a, b, c), _side(a, b, d)
    return left <= 0 <= right or right <= 0 <= left


def _contours(signal):
    contours = {}
    for poly in signal.findall("polygon"):
        layer = poly.attrib["layer"]
        require(
            layer in _COPPER
            and layer not in contours
            and poly.get("pour", "solid") == "solid",
            "ambiguous contour",
        )
        require(
            3 <= len(poly) <= 128
            and all(
                p.tag == "vertex" and not len(p) and "curve" not in p.attrib
                for p in poly
            ),
            "unsupported contour",
        )
        vertices = list(map(_point, poly))
        require(len(vertices) == len(set(vertices)), "repeated vertex")
        edges = list(zip(vertices, vertices[1:] + vertices[:1], strict=True))
        for first, second in combinations(edges, 2):
            (a, b), (c, d) = (
                (second, first) if second[1] == first[0] else (first, second)
            )
            if b == c:
                require(not _on(a, c, d) and not _on(d, a, b), "folded contour")
                continue
            if _straddles(a, b, c, d) and _straddles(c, d, a, b):
                require(
                    any(
                        max(u, v) < min(x, y) or max(x, y) < min(u, v)
                        for u, v, x, y in zip(a, b, c, d, strict=True)
                    ),
                    "non-simple contour",
                )
        contours[layer] = edges
    return contours


def _inside(center, edges):
    winding = 0
    for a, b in edges:
        require(not _on(center, a, b), "center on boundary")
        if a[1] <= center[1] < b[1] and _side(a, b, center) > 0:
            winding += 1
        if b[1] <= center[1] < a[1] and _side(a, b, center) < 0:
            winding -= 1
    return abs(winding) == 1


def _placed(owner, item):
    _point(owner)
    return transform(owner, _point(item))


def _terminals(lib, package):
    footprint = lands._named(lib.findall("packages/package"))[package,]
    return lands._named(p for p in footprint if p.tag in ("pad", "smd"))


def _site(scheme, pcb, part_name, pad):
    part = lands._named(scheme.findall("parts/part"))[part_name,]
    element = lands._named(pcb.findall("elements/element"))[part_name,]
    key = part.attrib["library"], part.get("library_urn")
    require(
        key == (element.attrib["library"], element.get("library_urn")),
        "library mismatch",
    )
    lib = lands._libraries(scheme)[key]
    model = lands._named(lib.findall("devicesets/deviceset"))[part.attrib["deviceset"],]
    device = lands._named(model.findall("devices/device"))[part.attrib["device"],]
    package = device.attrib["package"]
    require(package == element.attrib["package"], "package mismatch")
    source_pad = _terminals(lib, package)[pad,]
    land = _terminals(lands._libraries(pcb)[key], package)[pad,]
    require(
        land.tag == source_pad.tag and land.attrib == source_pad.attrib, "pad mismatch"
    )
    links = lands._named(device.findall("connects/connect"), ("gate", "pin"))
    owners = [k for k, v in links.items() if pad in v.attrib["pad"].split()]
    require(
        len(owners) == 1 and links[owners[0]].attrib["pad"] == pad, "ambiguous owner"
    )
    gate, pin = owners[0]
    instance = lands._named(
        scheme.findall("sheets/sheet/instances/instance"), ("part", "gate")
    )[part_name, gate]
    symbol_name = lands._named(model.findall("gates/gate"))[gate,].attrib["symbol"]
    symbol = lands._named(lib.findall("symbols/symbol"))[symbol_name,]
    terminal = lands._named(symbol.findall("pin"))[pin,]
    return (
        (part_name, gate, pin),
        terminal,
        _placed(instance, terminal),
        _placed(element, land),
    )


def _geometry(scheme, pcb):
    lines, refs, marks = [], {}, set()
    for net in scheme.findall("sheets/sheet/nets/net"):
        require(
            len(net)
            and all(
                seg.tag == "segment" and seg.find("pinref") is not None for seg in net
            ),
            "unanchored segment",
        )
        for segment in net:
            require(
                all(
                    n.tag in {"wire", "label", "pinref", "junction"} and not len(n)
                    for n in segment
                ),
                "unsupported segment",
            )
        for ref in net.findall("segment/pinref"):
            require(ref.attrib.keys() == {"part", "gate", "pin"}, "unknown pinref")
            key = tuple(ref.attrib[k] for k in ("part", "gate", "pin"))
            refs[key] = net.attrib["name"]
        for w in net.findall("segment/wire"):
            require(
                "curve" not in w.attrib and w.attrib["layer"] == "91", "unknown wire"
            )
            lines.append((_point(w, "1"), _point(w, "2"), net.attrib["name"]))
        marks.update(map(_point, net.findall("segment/junction")))
    labels = {_point(v) for v in scheme.findall("sheets/sheet/nets/net/segment/label")}
    ends, traces = set(), []
    for wire in pcb.findall("signals/signal/wire"):
        edge = _point(wire, "1"), _point(wire, "2")
        ends.update(edge)
        if "curve" not in wire.attrib:
            traces.append(edge)
    vias = {_point(v) for v in pcb.findall("signals/signal/via")}
    return lines, refs, marks, labels, ends, traces, vias


def _observe(site, geometry, contours, signal, explicit):
    key, terminal, anchor, center = site
    lines, refs, marks, labels, ends, traces, vias = geometry
    require(refs.get(key) == (signal if explicit else None), "pinref conflict")
    if not explicit:
        require(
            terminal.get("direction") == "pwr" and key[2] == signal, "not a power pin"
        )
        require(anchor not in labels, "net label at anchor")
        require(not any(_on(center, *edge) for edge in traces), "trace through center")
    touching = {name for a, b, name in lines if _on(anchor, a, b)}
    require(not explicit or touching == {signal}, "conflicting control")
    require(center not in vias, "via at center")
    return {
        "explicit_schematic_reference": explicit,
        "schematic_wire_at_anchor": bool(touching),
        "schematic_junction_at_anchor": anchor in marks,
        "board_wire_end_at_center": center in ends,
        "inside_contour": {
            layer: _inside(center, edges) for layer, edges in contours.items()
        },
    }


def _detail(scheme, pcb, expected, actual, key, geometry):
    name, pad = key
    signal = actual[key]
    require(pad == signal, "different signal name")
    nets = [
        net
        for net in scheme.findall("sheets/sheet/nets/net")
        if net.attrib["name"].casefold() == signal.casefold()
    ]
    candidates = [
        s
        for s in pcb.findall("signals/signal")
        if s.attrib["name"].casefold() == signal.casefold()
    ]
    require(len(candidates) == 1, "ambiguous signal")
    node = candidates[0]
    shape = Counter(child.tag for child in node)
    require(
        node.attrib.keys() <= {"name", "class"}
        and shape.keys() <= {"contactref", "wire", "via", "polygon"}
        and all(not len(c) for c in node if c.tag != "polygon")
        and all(
            c.attrib.keys() == {"element", "pad"} for c in node.findall("contactref")
        ),
        "unknown signal child",
    )
    common = {k for k, v in actual.items() if v == signal and k != key}
    require(
        common == {k for k, v in expected.items() if v == signal},
        "additional difference",
    )
    if common:
        require(len(nets) == 1 and nets[0].attrib["name"] == signal, "missing net")
        kind = "shared_signal"
    else:
        require(not nets and shape == {"contactref": 1}, "not a lone reference")
        kind = "single_reference"
    contours = _contours(node)
    site = _site(scheme, pcb, name, pad)
    observation = _observe(site, geometry, contours, signal, False)
    require(
        not any(
            observation[k]
            for k in (
                "schematic_wire_at_anchor",
                "schematic_junction_at_anchor",
                "board_wire_end_at_center",
            )
        ),
        "geometric conflict",
    )
    controls = []
    anchors, centers = {site[2]}, {site[3]}
    for other in sorted(k for k in common if k[0] == name):
        control = _site(scheme, pcb, *other)
        require(
            control[2] not in anchors and control[3] not in centers,
            "overlapping control",
        )
        anchors.add(control[2])
        centers.add(control[3])
        controls.append(_observe(control, geometry, contours, signal, True))
    return {
        "kind": kind,
        "direction": "pwr",
        "signal_elements": dict(shape),
        "other_explicit_contacts": len(common),
        "controls": controls,
        **observation,
    }


def _report(mapping, status="unsupported", counts=None, details=None):
    return {
        "mapping": mapping,
        "status": status,
        "counts": counts or {},
        "details": details or [],
        "review_only": True,
        "write_authorized": False,
        "pour_verified": False,
        "physical_continuity_verified": False,
    }


def _details(scheme, pcb, expected, actual, extras):
    # At 10^-9 mm, placement and subtraction give differences below 4*10^16
    # grid units. A determinant needs at most 34 significant decimal digits.
    with localcontext(Context(prec=40)):
        try:
            require(len(extras) <= 128, "too many differences")
            geometry = _geometry(scheme, pcb)
        except (ValueError, KeyError):
            return [{"kind": "other_board_only"} for _ in extras]
        details = []
        for key in extras:
            try:
                details.append(_detail(scheme, pcb, expected, actual, key, geometry))
            except (ValueError, KeyError):
                details.append({"kind": "other_board_only"})
        return details


def inspect(source: bytes, board: bytes) -> dict:
    """Return redacted observations. Never edit, promote or infer connectivity."""
    try:
        scheme = _document(source, "schematic")
        pcb = _document(board, "board")
    except (ValueError, ET.ParseError, LookupError):
        return _report({"status": "refused", "reason": "unsupported XML"})
    try:
        mapping = lands.audit(source, board)
    except (KeyError, ValueError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) else "unresolved identity"
        mapping = {"status": "refused", "reason": reason}
        if reason != _MISMATCH:
            return _report(mapping)
        packages, actual = lands._layout(pcb)
        expected, _ = lands._schematic(scheme, packages)
        extras = sorted(actual.keys() - expected.keys())
        common = expected.keys() & actual.keys()
        conflicts = sum(expected[k] != actual[k] for k in common)
        shared = len(common) - conflicts
        missing = len(expected.keys() - actual.keys())
        details = _details(scheme, pcb, expected, actual, extras) if extras else []
    else:
        extras = []
        details = []
        shared = mapping["connected_pads"]
        conflicts = missing = 0
    kinds = Counter(item["kind"] for item in details)
    status = "matched"
    if missing or conflicts or kinds["other_board_only"]:
        status = "other_discrepancy"
    elif extras:
        status = "power_discrepancy"
    return _report(
        mapping,
        status,
        {
            "explicit_contacts": shared + conflicts + missing,
            "board_contacts": shared + conflicts + len(extras),
            "matched_contacts": shared,
            "board_only": len(extras),
            "schematic_only": missing,
            "signal_conflicts": conflicts,
            "single_reference": kinds["single_reference"],
            "shared_signal": kinds["shared_signal"],
            "other_board_only": kinds["other_board_only"],
        },
        details,
    )
