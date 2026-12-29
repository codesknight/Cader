"""Post-reveal, read-only pad comparison for three pinned flat multi-sheet pairs.

The original one-sheet gate remains in force. Names come from explicit XML
references only. No merging of nearby labels, inferred supply links or CAD edits.
"""

import re
import xml.etree.ElementTree as ET
from collections import Counter
from decimal import Context, localcontext
from typing import NamedTuple

import eagle_lands as lands
import eagle_power_contacts as contacts
from walrus_sheet import require, sha

P391 = {
    "som-eval-board/SOM EVAL BOARD V101": (
        "946b7a787f3a8017ca2cb7ba43b803a4a5ffe052f14c4cea10ea7cf1701da793",
        "b2e6d39788874e6db026eb5ea864275bb397289436d733e150ec342f47066fce",
    ),
    "som-eval-board/SOM EVAL BOARD V1.1": (
        "cacfdd0d1ea4e2ddafe7fd9c93d88294161deeb9e52840ee377642d608a4843b",
        "d716ddd4d8dcae2039769b7109558343c9298fda59da1c5e2861051fe393c860",
    ),
    "AsmallerClouds/uClouds_002": (
        "a6f298cd626f58052b6dc2be218c263395c606f06c78372b4cd761d1968f31fd",
        "b04cfff1fa93df2800e5bf72850cc3653c512d579b89e029e189a92cdb2d1670",
    ),
}


class _Models(NamedTuple):
    gates: set
    pins: dict
    assignments: dict
    owners: dict
    elements: dict


def _index(items, fields=("name",)):
    result = lands._named(items, fields)
    folded = {tuple(v.casefold() for v in key) for key in result}
    require(len(folded) == len(result), "case-ambiguous identity")
    return result


def _named(parent, path, name):
    return _index(parent.findall(path))[name,]


def _libraries(doc):
    # Some pinned libraries have the same spelling with and without a URN.
    libs = lands._libraries(doc)
    keys = {(name.casefold(), (urn or "").casefold()) for name, urn in libs}
    require(len(keys) == len(libs), "ambiguous library")
    return libs


def _pads(lib, package):
    obj = _named(lib, "packages/package", package)
    terminals = _index(e for e in obj if e.tag in ("pad", "smd"))
    return {name: (item.tag, item.attrib) for (name,), item in terminals.items()}


def _models(scheme, pcb):
    """Resolve every gate including unreferenced pins. Compare complete pad sets."""
    source_libs, board_libs = _libraries(scheme), _libraries(pcb)
    elements = _index(pcb.findall("elements/element"))
    gates, pins, assignments, owners = set(), {}, {}, {}
    packages = set()
    for (name,), part in _index(scheme.findall("parts/part")).items():
        key = part.attrib["library"], part.get("library_urn")
        lib = source_libs[key]
        model = _named(lib, "devicesets/deviceset", part.attrib["deviceset"])
        variant = _named(model, "devices/device", part.attrib["device"])
        gate_defs = _index(model.findall("gates/gate"))
        require(gate_defs, "missing gate")
        for (gate,), entry in gate_defs.items():
            symbol = _named(lib, "symbols/symbol", entry.attrib["symbol"])
            gates.add((name, gate))
            for (label,), pin in _index(symbol.findall("pin")).items():
                pins[name, gate, label] = pin
        package = variant.get("package")
        links = _index(variant.findall("connects/connect"), ("gate", "pin"))
        if package is None:
            require((name,) not in elements and not links, "unpackaged device")
            continue
        element = elements[name,]
        require(
            key == (element.attrib["library"], element.get("library_urn"))
            and package == element.attrib["package"]
            and element.get("package3d_urn") == part.get("package3d_urn")
            and (
                "value" not in part.attrib or part.get("value") == element.get("value")
            ),
            "device mismatch",
        )
        packages.add((name,))
        pads = _pads(lib, package)
        require(pads == _pads(board_libs[key], package), "different copper pads")
        for (gate, pin), link in links.items():
            ref = name, gate, pin
            require(
                link.attrib.keys() == {"gate", "pin", "pad"} and ref in pins,
                "invalid link",
            )
            targets = link.attrib["pad"].split()
            require(targets, "missing pad")
            assignments[ref] = targets
            for pad in targets:
                require(pad in pads and (name, pad) not in owners, "ambiguous pad")
                owners[name, pad] = ref
    require(packages == elements.keys(), "unresolved board elements")
    return _Models(gates, pins, assignments, owners, elements)


def _signals(pcb, owners):
    signals = _index(pcb.findall("signals/signal"))
    board = {}
    empty = contours = 0
    for (name,), signal in signals.items():
        require(
            signal.attrib.keys() <= {"name", "class"}
            and all(v.tag in ("contactref", "wire", "polygon", "via") for v in signal),
            "unsupported board signal",
        )
        refs = signal.findall("contactref")
        if not refs:
            if len(signal):
                require(all(v.tag == "polygon" for v in signal), "unresolved signal")
                contours += 1
            else:
                empty += 1
        for ref in refs:
            require(ref.attrib.keys() == {"element", "pad"}, "unknown contact")
            key = ref.attrib["element"], ref.attrib["pad"]
            require(key in owners and key not in board, "unresolved contact")
            board[key] = name
    require(board, "no contacts")
    return signals, board, empty, contours


def _segments(net):
    require(len(net) and net.attrib.keys() <= {"name", "class"}, "invalid net")
    for seg in net:
        require(
            seg.tag == "segment"
            and not seg.attrib
            and all(
                child.tag in ("pinref", "wire", "junction", "label") and not len(child)
                for child in seg
            ),
            "unsupported segment",
        )
        refs = seg.findall("pinref")
        # Retain a standalone label as an unresolved limitation. It creates no contact.
        require(refs or (len(seg) == 1 and seg[0].tag == "label"), "unanchored wire")
        yield refs


def _sheets(pages, models, signals):
    instances, part_pages, explicit = {}, {}, {}
    used = set()
    net_pages = Counter()
    supply = multi = labels = 0
    for sheet in pages:
        start = len(used)
        for key, obj in _index(
            sheet.findall("instances/instance"), ("part", "gate")
        ).items():
            require(
                key in models.gates and key not in instances, "invalid gate placement"
            )
            require(
                part_pages.setdefault(key[0], sheet) is sheet, "part on multiple sheets"
            )
            instances[key] = obj
        for (net,), node in _index(sheet.findall("nets/net")).items():
            # Repeated names on different sheets are allowed only for the exact
            # board signal and class. No case folding or supply alias substitution.
            signal = signals[net,]
            require(
                node.get("class", "0") == signal.get("class", "0"),
                "different net class",
            )
            net_pages[net] += 1
            for refs in _segments(node):
                labels += int(not refs)
                for obj in refs:
                    require(
                        obj.attrib.keys() == {"part", "gate", "pin"}, "unknown pinref"
                    )
                    name, gate, pin = (obj.attrib[k] for k in ("part", "gate", "pin"))
                    ref = name, gate, pin
                    require(
                        ref in models.pins
                        and ref not in used
                        and (name, gate) in instances
                        and part_pages[name] is sheet,
                        "ambiguous pin reference",
                    )
                    used.add(ref)
                    if (name,) not in models.elements:
                        require(
                            models.pins[ref].get("direction") == "sup",
                            "unmapped device pin",
                        )
                        supply += 1
                        continue
                    targets = models.assignments[ref]
                    multi += int(len(targets) > 1)
                    for pad in targets:
                        require((name, pad) not in explicit, "reused pad")
                        explicit[name, pad] = net
        require(len(used) > start, "empty sheet")
    require(models.gates == instances.keys(), "unplaced gate")
    require(explicit and set(explicit.values()) == net_pages.keys(), "unanchored net")
    summary = {
        "sheets": len(pages),
        "cross_page_nets": sum(n > 1 for n in net_pages.values()),
        "pinrefs": len(used),
        "supply_refs": supply,
        "multi_pad_pins": multi,
        "package_checks": len(models.elements),
        "label_only_segments": labels,
        "board_geometry_verified": False,
    }
    return explicit, used, instances, part_pages, summary


def _single(place, signal, models, used, instances, part_pages):
    """Only a single unreferenced pwr pin. No board-space transformation."""
    ref = models.owners[place]
    pin = models.pins[ref]
    require(
        ref not in used
        and models.assignments[ref] == [place[1]]
        and pin.get("direction") == "pwr"
        and ref[2] == signal.attrib["name"]
        and len(signal) == 1
        and signal[0].tag == "contactref",
        "not a lone supply pin",
    )
    sheet = part_pages[ref[0]]
    anchor = contacts._placed(instances[ref[:2]], pin)
    for key, other in models.pins.items():
        if key != ref and part_pages[key[0]] is sheet:
            require(
                contacts._placed(instances[key[:2]], other) != anchor, "overlapping pin"
            )
    for wire in sheet.findall("nets/net/segment/wire"):
        require(
            wire.get("layer") == "91"
            and "curve" not in wire.attrib
            and not contacts._on(
                anchor, contacts._point(wire, "1"), contacts._point(wire, "2")
            ),
            "wire conflict",
        )
    for kind in ("label", "junction"):
        require(
            all(
                contacts._point(m) != anchor
                for m in sheet.findall("nets/net/segment/" + kind)
            ),
            "marked pin",
        )
    rotation = models.elements[place[0],].get("rot", "R0")
    angle = re.fullmatch(r"M?R([0-9]{1,3})", rotation)
    require(angle and int(angle[1]) < 360, "unsupported rotation")
    return {
        "kind": "single_reference",
        "direction": "pwr",
        "signal_elements": {"contactref": 1},
        "explicit_schematic_reference": False,
        "schematic_wire_at_anchor": False,
        "schematic_junction_at_anchor": False,
        "schematic_label_at_anchor": False,
        "non_orthogonal_board_rotation": int(angle[1]) % 90 != 0,
    }


def _compare(scheme, pcb):
    pages = scheme.findall("sheets/sheet")
    require(2 <= len(pages) <= 4, "unsupported sheet count")
    require(
        scheme.find("signals") is None
        and scheme.find("elements") is None
        and pcb.find("parts") is None
        and pcb.find("sheets") is None,
        "mixed document roles",
    )
    require(
        all(
            node.tag
            not in ("module", "moduleinst", "portref", "bus", "variant", "variantdef")
            for doc in (scheme, pcb)
            for node in doc.iter()
        ),
        "unsupported hierarchy",
    )
    models = _models(scheme, pcb)
    signals, actual, empty, contours = _signals(pcb, models.owners)
    expected, used, instances, part_pages, summary = _sheets(pages, models, signals)
    summary.update(empty_signals=empty, contour_only_signals=contours)
    require(
        expected.items() <= actual.items(), "missing or conflicting explicit contact"
    )
    extras = actual.keys() - expected.keys()
    require(len(extras) <= 1, "multiple additional contacts")
    details = [
        _single(place, signals[actual[place],], models, used, instances, part_pages)
        for place in extras
    ]
    counts = {
        "explicit_contacts": len(expected),
        "board_contacts": len(actual),
        "matched_contacts": len(expected),
        "board_only": len(extras),
        "schematic_only": 0,
        "signal_conflicts": 0,
        "single_reference": len(details),
        "shared_signal": 0,
        "other_board_only": 0,
    }
    return counts, details, summary


def inspect(source: bytes, board: bytes) -> dict:
    """Report only the registered post-reveal observations. Fail closed on any drift."""
    require(
        all(type(raw) is bytes and 0 < len(raw) <= 2**21 for raw in (source, board))
        and (sha(source), sha(board)) in P391.values(),
        "unregistered multi-sheet pair",
    )
    try:
        scheme = contacts._document(source, "schematic")
        pcb = contacts._document(board, "board")
        with localcontext(Context(prec=40)):
            counts, details, pages = _compare(scheme, pcb)
        try:
            lands.audit(source, board)
        except ValueError as exc:
            require(str(exc) == "expected one sheet", "unexpected rejection")
        else:
            raise ValueError("original rejection required")
    except (ValueError, LookupError, ET.ParseError, ArithmeticError):
        raise ValueError("unsupported multi-sheet evidence") from None
    return {
        **contacts._report(
            {"status": "refused", "reason": "expected one sheet"},
            "power_discrepancy" if details else "explicit_match",
            counts,
            details,
        ),
        "pages": pages,
    }
