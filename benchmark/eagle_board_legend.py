"""Independent inventory check for two board-only EAGLE drawing packages.

This narrow profile requires one top-side polygon and one dimensioned reference
drawing. It preserves the old inventory disagreement. The caller pins the
revision independently. Signal membership cannot certify routed copper.
"""

from collections import Counter

import eagle_five_tree as tree
import eagle_holdout as boards
import eagle_lands as lands
import eagle_power_contacts as xml
import walrus_sheet as sheet
from walrus_sheet import require

__all__ = ["inspect"]

_LAYERS = {"21": "tPlace", "47": "Measures", "48": "Document", "49": "Reference"}
_DRAWING = Counter(wire=86, circle=38, dimension=8, text=3)


def _index(nodes):
    result = sheet.index(nodes)
    require(len({v.casefold() for v in result}) == len(result), "ambiguous identity")
    return result


def _layers(raw):
    # tree._document has already validated the XML and its size.
    root = sheet.ET.fromstring(raw)
    (layers,) = root.findall("drawing/layers")
    require(
        list(layers) == list(root.iter("layer"))
        and root.findall("drawing/layers") == list(root.iter("layers")),
        "unexpected layer",
    )
    ids = sheet.index(layers, "number")
    names = Counter(layer.get("name").casefold() for layer in layers)
    require(
        all(str(int(k)) == k and 1 <= int(k) <= 255 for k in ids)
        and all(
            ids[k].get("name") == name
            and names[name.casefold()] == 1
            and ids[k].get("active") == "yes"
            and ids[k].attrib.keys()
            <= {"number", "name", "color", "fill", "visible", "active"}
            and not len(ids[k])
            for k, name in _LAYERS.items()
        ),
        "wrong drawing layer",
    )


def _number(node, key):
    raw = node.attrib[key]
    require(xml._NUMBER.fullmatch(raw), "invalid geometry")
    return sheet.D(raw)


def _fields(node, keys, optional=""):
    fields = set(keys.split())
    require(
        fields <= node.attrib.keys() <= fields.union(optional.split())
        and (node.tag == "polygon" or not len(node))
        and (node.tag == "text" or not (node.text or "").strip())
        and not (node.tail or "").strip(),
        "unexpected primitive",
    )
    if "curve" in node.attrib:
        require(0 < abs(_number(node, "curve")) < 360, "invalid sweep")
    if "width" in node.attrib:
        require(_number(node, "width") > 0, "invalid stroke")


def _polygon(pkg):
    require(len(pkg.findall("description")) <= 1, "repeated description")
    (poly,) = [item for item in pkg if item.tag != "description"]
    require(
        poly.tag == "polygon" and poly.get("layer") == "21" and len(poly) == 33,
        "wrong artwork",
    )
    _fields(poly, "layer width")
    points = []
    for vertex in poly:
        require(vertex.tag == "vertex", "unexpected polygon object")
        _fields(vertex, "x y", "curve")
        points.append(xml._point(vertex))
    # Chord area rules out a collapsed vertex chain. This does not test fill.
    require(
        len(set(points)) == len(points)
        and sum("curve" in x.attrib for x in poly) == 10
        and sum(
            x * v - y * u
            for (x, y), (u, v) in zip(points, points[1:] + points[:1], strict=True)
        )
        != 0,
        "degenerate polygon",
    )
    return len(points)


def _drawing(pkg):
    # The reference includes repeated circles. Count every original record.
    counts = Counter(n.tag for n in pkg)
    require(counts == _DRAWING, "wrong legend contents")
    notes = Counter()
    axes = Counter()
    strokes = Counter()
    for n in pkg:
        layer = n.attrib["layer"]
        if n.tag == "wire":
            _fields(n, "layer x1 y1 x2 y2 width", "style curve")
            require(
                layer == "49" and xml._point(n, "1") != xml._point(n, "2"),
                "wrong reference stroke",
            )
            sweep = _number(n, "curve") if "curve" in n.attrib else 0
            strokes[n.get("style"), sweep] += 1
        elif n.tag == "circle":
            _fields(n, "layer x y radius width")
            xml._point(n)
            require(layer == "49" and _number(n, "radius") > 0, "wrong circle")
        elif n.tag == "dimension":
            _fields(n, "layer x1 y1 x2 y2 x3 y3 textsize extlength extoffset")
            a, b, c = [xml._point(n, str(i)) for i in (1, 2, 3)]
            require(
                layer == "47"
                and all(
                    _number(n, k) > 0 for k in ("textsize", "extlength", "extoffset")
                )
                and (a[0] == b[0]) != (a[1] == b[1])
                and xml._side(a, b, c) != 0,
                "wrong dimension",
            )
            axes[a[0] == b[0]] += 1
        else:
            _fields(n, "layer x y size", "rot")
            xml._point(n)
            require(
                _number(n, "size") > 0
                and (n.text or "").strip()
                and len(n.text) <= 1024
                and "<" not in n.text
                and ">" not in n.text,
                "invalid reference text",
            )
            notes[layer, n.get("rot")] += 1
    require(
        axes == {False: 4, True: 4}
        and strokes
        == {
            (None, 0): 47,
            ("shortdash", 0): 31,
            ("shortdash", -90): 4,
            ("shortdash", 90): 4,
        }
        and notes == {("49", None): 1, ("49", "MR0"): 1, ("48", None): 1},
        "wrong drawing roles",
    )
    return counts


def _legend(sch, pcb, item, lib, pkg):
    _fields(item, "name library package value x y smashed")
    xml._point(item)
    # These local library, package and element names occur nowhere else in
    # either inventory. Even an unknown attribute must not alias one of them.
    names = {n.attrib["name"].casefold() for n in (lib, pkg, item)}
    refs = {
        (n, key)
        for doc in (sch, pcb)
        for n in doc.iter()
        for key, value in n.attrib.items()
        if value.strip().casefold() in names
    }
    require(
        len(names) == 3
        and refs
        == {(n, "name") for n in (lib, pkg, item)}
        | {(item, "library"), (item, "package")}
        and item.get("value") == ""
        and item.get("smashed") == "yes"
        and lib.attrib.keys() == pkg.attrib.keys() == {"name"}
        and all(node.tag in {"description", "packages"} for node in lib)
        and len(lib.findall("description")) <= 1
        and not lib.find("packages").attrib
        and list(lib.find("packages")) == [pkg]
        and not any((n.text or "").strip() for n in (lib, lib.find("packages"), pkg))
        and not any((n.tail or "").strip() for n in lib.iter())
        and all(not len(d) and not d.attrib for d in lib.iter("description")),
        "not an isolated legend package",
    )


def _limits(sch, pcb):
    # Bound repeated pin and footprint resolution in both independent readers.
    for doc, path in ((sch, "parts/part"), (pcb, "elements/element")):
        libs = list(doc.find("libraries"))
        _index(libs)
        require(
            all(n.tag == "library" and len(n.findall("packages")) == 1 for n in libs)
            and doc.findall("libraries/library/packages/package")
            == list(doc.iter("package"))
            and len(doc.findall(path)) * sum(1 for _ in doc.iter()) <= 2_000_000,
            "unsupported library",
        )
    require(
        not any(sch.find(k) is not None for k in ("elements", "signals"))
        and not any(pcb.find(k) is not None for k in ("parts", "sheets"))
        and 2 < len(pcb.find("elements")) <= 256
        and all(e.tag == "element" for e in pcb.find("elements"))
        and 0 < len(sch.findall("sheets/sheet/instances/instance")) <= 512
        and len(sch.findall("sheets/sheet/nets/net/segment/pinref")) <= 1024
        and len(pcb.findall("signals/signal/contactref")) <= 1024
        and all(node.tag == "signal" for node in pcb.find("signals"))
        and all(
            node.tag in {"contactref", "polygon", "wire", "via"}
            for node in pcb.findall("signals/signal/*")
        )
        and pcb.find(".//pin") is None
        and pcb.find(".//hole") is None
        and all(
            (k != "element" or n.tag == "contactref")
            and (k != "library" or n.tag == "element")
            and (k != "package" or n.tag == "element")
            for n in pcb.iter()
            for k in n.attrib
        ),
        "unsupported inventory",
    )
    for ref in pcb.iter("contactref"):
        _fields(ref, "element pad")
    for ref in sch.iter("pinref"):
        _fields(ref, "part gate pin")


def _physical(sch, pcb, devices, parts, elements):
    sch_lib = sheet.library_index(sch)
    pcb_lib = sheet.library_index(pcb)
    pads = set()
    for name, model in devices.items():
        part, element = parts[name], elements[name]
        require(
            (part.get("library"), part.get("library_urn"))
            == (element.get("library"), element.get("library_urn"))
            and model["Package"] == element.attrib["package"]
            and element.attrib["value"]
            in (
                {part.get("value")}
                if part.get("value")
                else {"", part.get("deviceset") + part.get("device")}
            ),
            "different physical component",
        )
        packages = []
        for lib, owner in ((sch_lib, part), (pcb_lib, element)):
            folder = sheet.resolve_library(lib, owner)
            pkg = _index(folder.findall("packages/package"))[model["Package"]]
            lands_by_name = _index(p for p in pkg if p.tag in {"pad", "smd"})
            require(lands_by_name, "empty package")
            packages.append(lands_by_name.keys())
        require(packages[0] == packages[1], "different pad inventory")
        pads.update((name, k) for k in packages[0])
        require(len(pads) <= 2048, "oversize pad inventory")
    shapes = tree._lands(pcb, "elements/element", devices, pads)
    require(
        shapes == tree._lands(sch, "parts/part", devices, pads),
        "different pad geometry",
    )
    placed = set()
    for (name, _), (tag, attrs) in shapes.items():
        require(
            attrs.get("rot", "R0") in {"R0", "R90", "R180", "R270"}
            and (
                tag == "pad"
                or (
                    attrs["layer"] in ("1", "16")
                    and all(sheet.D(attrs[k]) > 0 for k in ("dx", "dy"))
                )
            ),
            "unsupported pad",
        )
        point = sheet.transform(
            elements[name], (sheet.D(attrs["x"]), sheet.D(attrs["y"]))
        )
        require(point not in placed, "coincident pads")
        placed.add(point)
    # Include unconnected pin definitions on the instantiated gates.
    _, physical, _ = sheet.ports(sch, sch.find("sheets/sheet"), devices)
    links = [(key[0], pad) for key, values in physical.items() for pad in values]
    require(
        all(len(v) == 1 for v in physical.values())
        and len(links) == len(set(links))
        and set(links) <= pads,
        "unresolved or shared physical pad",
    )
    return pads


def _inspect(schematic, board):
    sch = tree._document(schematic, "schematic")
    pcb = tree._document(board, "board")
    _limits(sch, pcb)
    _layers(board)
    parts = _index(sch.findall("parts/part"))
    elements = _index(pcb.findall("elements/element"))
    signals = _index(pcb.findall("signals/signal"))
    devices, pads = boards.predict(schematic)
    physical = _physical(sch, pcb, devices, parts, elements)
    audit = lands.audit(schematic, board)
    legacy, contacts, omitted = boards._inventory(schematic, board)
    extras = elements.keys() - devices.keys()
    delta = boards.compare_prediction((devices, pads), legacy, contacts)
    require(
        len(extras) == 2
        and len(omitted) == 1
        and delta["missing_devices"] == sum(delta.values()) == 1
        and audit["status"] == "matched"
        and contacts == pads
        and pads.keys() <= physical
        and {k[0] for k in pads} == devices.keys()
        and set(pads.values()) == signals.keys()
        and signals.keys() == _index(sch.findall("sheets/sheet/nets/net")).keys(),
        "different legacy or physical inventory",
    )
    (silk,) = omitted
    (reference,) = extras - {silk}
    libraries = sheet.library_index(pcb)
    for name in (silk, reference):
        item = elements[name]
        lib = sheet.resolve_library(libraries, item)
        pkg = _index(lib.findall("packages/package"))[item.attrib["package"]]
        _legend(sch, pcb, item, lib, pkg)
        if name == silk:
            vertices = _polygon(pkg)
        else:
            counts = _drawing(pkg)
    return {
        "status": "board_legends_only",
        "board_elements": len(elements),
        "predicted_devices": len(devices),
        "board_only": len(extras),
        "legacy_omitted": len(omitted),
        "legacy_device_delta": delta["missing_devices"],
        "placed_pads": len(physical),
        "connected_pads": audit["connected_pads"],
        "connected_pins": audit["connected_pins"],
        "signals": len(signals),
        "polygons": 1,
        "vertices": vertices,
        "wires": counts["wire"],
        "circles": counts["circle"],
        "dimensions": counts["dimension"],
        "texts": counts["text"],
        "legend_contacts": sum(k[0] in extras for k in contacts),
        "review_only": True,
        "write_authorized": False,
        "engineering_verified": False,
        "electrical_verified": False,
    }


def inspect(schematic: bytes, board: bytes) -> dict:
    """Check the two extra drawing packages without editing or dropping elements."""
    try:
        with tree._validation():
            return _inspect(schematic, board)
    except ValueError:
        raise ValueError("unverified board legends") from None
