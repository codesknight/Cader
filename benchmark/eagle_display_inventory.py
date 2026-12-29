"""Read-only source display inventory of the registered, intact P399 pair.

Count placed definitions, explicit instance overrides and NET anchors.
Exact template counts model a case-sensitive lookup only. Pin visibility
describes the pin's text option, independently of the layer 93 switch.
No glyph, projection, physical continuity or rendering is inferred.
"""

from collections import Counter
from decimal import Decimal

import eagle_double_supply as repeated
import eagle_five_tree as tree
import eagle_four_arm as four
import eagle_p399 as revision
import eagle_power_contacts as xml
import walrus_sheet as sheet
from walrus_sheet import require

__all__ = ["inspect"]


def _placed(sch, page):
    libraries = sheet.library_index(sch)
    parts = sheet.index(sch.findall("parts/part"))
    for inst in page.findall("instances/instance"):
        part = parts[inst.attrib["part"]]
        lib = sheet.resolve_library(libraries, part)
        model = sheet.index(lib.findall("devicesets/deviceset"))[
            part.attrib["deviceset"]
        ]
        gate = sheet.index(model.findall("gates/gate"))[inst.attrib["gate"]]
        symbol = sheet.index(lib.findall("symbols/symbol"))[gate.attrib["symbol"]]
        yield inst, part, symbol


def _overrides(inst, part, symbol, devices):
    """Check the explicit source even when a case-sensitive template lookup misses."""
    require(
        inst.get("smashed") == "yes" and all(t.tag == "attribute" for t in inst),
        "implicit display",
    )
    templates = [t.text[1:] for t in symbol.findall("text") if t.text.startswith(">")]
    attrs = sheet.index(part.findall("attribute"))
    for key, a in sheet.index(inst.findall("attribute")).items():
        require(
            not len(a)
            and not a.text
            and a.attrib.keys()
            <= {"name", "x", "y", "size", "rot", "align", "layer", "font", "display"}
            and all(xml._NUMBER.fullmatch(a.attrib[k]) for k in ("x", "y", "size"))
            and Decimal(a.get("size")) > 0
            and a.get("font") in (None, "vector")
            and a.get("align") in (None, "center")
            and a.get("rot", "R0") in ("R0", "R90", "R180", "R270", "MR0", "MR90"),
            "unsupported override",
        )
        matches = [t for t in templates if t.casefold() == key.casefold()]
        if key in ("NAME", "VALUE"):
            require(
                len(matches) == 1 and "display" not in a.attrib, "ambiguous template"
            )
            value = inst.attrib["part"]
            if key == "VALUE":
                require(value in devices or not part.get("value"), "ambiguous value")
                value = part.get("value") or part.attrib["deviceset"]
            role = key
        else:
            require(
                not matches and key in attrs and a.get("display") == "name",
                "unsupported custom attribute",
            )
            role, value = "custom", key
        require(
            value
            and value.strip() == value
            and value.isascii()
            and value.isprintable(),
            "invalid override text",
        )
        yield role, a.attrib["layer"], key in matches


def _pins(placed, physical):
    visibility, suffixes = Counter(), Counter()
    functions = []
    for inst, _, symbol in placed:
        for pin in symbol.findall("pin"):
            key = inst.attrib["part"], inst.attrib["gate"], pin.attrib["name"]
            mode = pin.get("visible", "both")
            visibility[mode] += 1
            if mode in ("both", "pad"):
                require(len(physical.get(key, ())) == 1, "unmapped pad label")
            if mode in ("both", "pin") and "@" in key[2]:
                prefix, suffix = key[2].split("@", 1)
                require(prefix and suffix, "empty pin suffix")
                suffixes[key[:2], prefix] += 1
            if "function" in pin.attrib:
                require(
                    pin.get("function") == "dot"
                    and mode == "both"
                    and pin.get("length") == "middle"
                    and pin.get("direction") is None
                    and inst.get("rot", "R0") == pin.get("rot", "R0") == "R0"
                    and not len(pin)
                    and not pin.text,
                    "unverified function pin",
                )
                functions.append((key, sheet.transform(inst, sheet.xy(pin)), symbol))
    return visibility, suffixes, functions


def _function(key, point, physical, pads, segments, target):
    """Follow the exact gate and pin through its one terminal to the paired net."""
    (pad,) = physical[key]
    terminal = key[0], pad
    net, _, pins, _, _ = segments[target]
    (owner,) = [segment for segment in segments if terminal in segment[2]]
    name, ids, refs, entries, marks = owner
    require(
        (len(ids), len(refs), len(entries), len(marks)) == (2, 3, 1, 2)
        and refs[terminal] == point
        and pads.get(terminal) == name != net
        and key[0] not in {owner for owner, _ in pins}
        and point not in pins.values(),
        "unverified function mapping",
    )
    return terminal


def _nearest(point, wires, ids):
    """Find nearest finite wires by exact squared distance and retain the signed offset."""
    distances = []
    for a, b in wires:
        require((a[0] == b[0]) != (a[1] == b[1]), "non-axial wire")
        foot = tuple(
            max(min(x, y), min(max(x, y), p))
            for x, y, p in zip(a, b, point, strict=True)
        )
        dx, dy = point[0] - foot[0], point[1] - foot[1]
        distances.append((dx**2 + dy**2, foot in (a, b), dx, dy))
    best = min(row[0] for row in distances)
    near = [i for i, row in enumerate(distances) if row[0] == best]
    require(
        all(i in ids for i in near)
        and (best == 0 or len(near) == 1)
        and len({distances[i][1] for i in near}) == 1,
        "ambiguous or foreign anchor",
    )
    _, tip, dx, dy = distances[near[0]]
    return dx, dy, tip


def _labels(page, wires, segments):
    labels = Counter()
    for segment, (_, ids, *_) in zip(
        page.findall("nets/net/segment"), segments, strict=True
    ):
        for label in segment.findall("label"):
            require(
                not len(label)
                and not label.text
                and label.attrib.keys() <= {"x", "y", "size", "layer", "rot"}
                and label.get("size") == "1.778"
                and label.get("layer") == "95",
                "unsupported NET label",
            )
            dx, dy, tip = _nearest(sheet.xy(label), wires, ids)
            require(dx == 0, "unexpected horizontal offset")
            labels[label.get("rot", "R0"), dy, tip] += 1
    require(
        labels
        == {
            ("R0", 0, False): 46,
            ("R0", 0, True): 15,
            ("R90", 0, False): 4,
            ("R90", 0, True): 1,
            ("R270", 0, True): 1,
            ("R0", Decimal("2.54"), True): 2,
            ("R0", Decimal("0.635"), False): 1,
            ("R180", Decimal("-1.27"), False): 1,
        },
        "NET direction or offset drift",
    )
    return {
        "net_labels": labels.total(),
        "rotated_labels": sum(n for (rot, _, _), n in labels.items() if rot != "R0"),
        "vertical_labels": sum(
            n for (rot, _, _), n in labels.items() if rot in ("R90", "R270")
        ),
        "offset_labels": sum(n for (_, d, _), n in labels.items() if d),
        "endpoint_offsets": sum(n for (_, d, tip), n in labels.items() if d and tip),
    }


def _widths(page, placed):
    def widths(rows, layer):
        result = Counter()
        for w in rows:
            require(w.get("layer") == layer, "wire layer")
            result[w.attrib["width"]] += 1
        return result

    nets = widths(page.findall("nets/net/segment/wire"), "91")
    notes = widths(page.findall("plain/wire"), "97")
    edges = widths((w for _, _, s in placed for w in s.findall("wire")), "94")
    require(
        nets == {"0.1524": 325}
        and notes == {"0.6096": 8}
        and edges
        == {
            "0.1524": 436,
            "0.254": 261,
            "0.4064": 48,
            "0.6096": 29,
            "0.2032": 9,
            "0.508": 2,
        },
        "source wire widths",
    )
    return {
        "wires": nets.total(),
        "note_wires": notes.total(),
        "symbol_wires": edges.total(),
        "symbol_widths": len(edges),
    }


def _pin_layer_visible(root):
    (container,) = root.findall("drawing/layers")
    layers = sheet.index(container.findall("layer"), "number")
    require(
        layers["93"].get("name") == "Pins"
        and all(
            layers[k].get("active") == "yes"
            and layers[k].get("visible") == ("no" if k == "93" else "yes")
            for k in ("91", "93", "94", "95", "96", "97")
        ),
        "source layer flags",
    )
    return layers["93"].get("visible") == "yes"


def _inventory(source, board):
    sch, pcb, _, devices, pads = tree._inputs(source, board)
    page = sch.find("sheets/sheet")
    # Layer declarations are siblings of the safely validated schematic.
    pin_layer_visible = _pin_layer_visible(sheet.ET.fromstring(source))
    snapshot = sheet.inspect_sheet(source, devices, pads)
    proof, wires, segments, _ = snapshot
    require(
        not any(proof[k] for k in ("faults", "unexpected", "missing")), "faulted source"
    )
    _, (second, arms), (target, _) = four.bare_crosses(snapshot)
    i, end = arms[0]
    spans, singles = repeated._records(source, page, second, wires[i][end])

    placed = list(_placed(sch, page))
    _, physical, _ = sheet.ports(sch, page, devices)
    visibility, suffixes, functions = _pins(placed, physical)
    require(
        len(placed) == 176
        and visibility == {"both": 81, "pad": 37, "off": 250}
        and sorted(suffixes.values()) == [2, 2]
        and len(functions) == 1
        and len(segments[target][2]) == 6,
        "unexpected placed inventory",
    )
    key, point, symbol = functions[0]
    terminal = _function(key, point, physical, pads, segments, target)
    require(
        Counter(item.tag for item in symbol) == {"wire": 4, "pin": 32, "text": 2}
        and not any("curve" in w.attrib for w in symbol.findall("wire"))
        and not any(sheet.contains(wires[j], point) for j in segments[target][1])
        and tree._lands(sch, "parts/part", devices, [terminal])
        == tree._lands(pcb, "elements/element", devices, [terminal]),
        "unverified function terminal",
    )
    roles = Counter(r for i, p, s in placed for r in _overrides(i, p, s, devices))
    require(
        roles
        == {
            ("NAME", "95", True): 102,
            ("NAME", "95", False): 1,
            ("VALUE", "96", True): 156,
            ("VALUE", "95", True): 3,
            ("VALUE", "96", False): 1,
            ("custom", "96", False): 1,
        },
        "override or template drift",
    )
    counts = Counter()
    for (role, _, exact), n in roles.items():
        counts[role] += n
        counts["exact" if exact else "missing"] += n
    return {
        "status": "source_display_only",
        "instances": len(placed),
        "pins": visibility.total(),
        "hidden_pin_text": visibility["off"],
        "pad_only": visibility["pad"],
        "both": visibility["both"],
        "pins_layer_visible": pin_layer_visible,
        "visible_at_pins": suffixes.total(),
        "function_pins": len(functions),
        "mapped_function_pins": int(terminal in pads),
        "function_on_target": terminal in segments[target][2],
        "overrides": roles.total(),
        "name_overrides": counts["NAME"],
        "value_overrides": counts["VALUE"],
        "exact_templates": counts["exact"],
        "casefold_only": counts["missing"] - counts["custom"],
        "custom_name_only": counts["custom"],
        **_labels(page, wires, segments),
        **_widths(page, placed),
        "junction_records": singles + len(spans),
        "duplicate_records": len(spans),
        "review_only": True,
        "display_verified": False,
        "projection_authorized": False,
        "engineering_verified": False,
        "write_authorized": False,
    }


def inspect(source: bytes, board: bytes) -> dict:
    """Admit only the clean registered pair before parsing either input."""
    try:
        with tree._validation():
            require(
                all(
                    type(data) is bytes and 0 < len(data) < 2**21
                    for data in (source, board)
                )
                and (sheet.sha(source), sheet.sha(board))
                == (revision.SOURCE_SHA256, revision.BOARD_SHA256),
                "unregistered pair",
            )
            return _inventory(source, board)
    except ValueError:
        raise ValueError("unverified source display inventory") from None
