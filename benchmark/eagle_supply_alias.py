"""Post-reveal supply conflict counts on one registered EAGLE pair.

The schematic fixes four hypothetical pad groupings before any board lookup.
The board checks declared contact membership only. It cannot establish a
supply voltage, a display convention, physical continuity or a safe edit.
"""

import xml.etree.ElementTree as ET
from decimal import Context, localcontext

import eagle_holdout as boards
import eagle_lands as lands
import eagle_power_contacts as xml
import walrus_sheet as sheet
from walrus_sheet import require, sha

NAME = "boron/boron-v1.00"
SOURCE_SHA256 = "2ea2a08fd765075f5003c33a75bd2b41e8843855b2edd43e0a7d7b6492649110"
BOARD_SHA256 = "2add0ca28950d72f27b56d1f2a5669498f76f8a3b40e21c4f6ae6af2311fd888"
_SCOPE = {
    "review_only": True,
    "write_authorized": False,
    "repair_authorized": False,
    "engineering_verified": False,
    "electrical_verified": False,
    "alias_verified": False,
    "baseline_admitted": False,
}


def _wrong_supply(check, *args):
    try:
        check(*args)
    except ValueError as exc:
        require(str(exc) == "wrong supply", "unexpected baseline refusal")
        return
    raise ValueError("baseline changed")


def _model(libraries, part):
    lib = sheet.resolve_library(libraries, part)
    model = sheet.index(lib.findall("devicesets/deviceset"))[part.attrib["deviceset"]]
    return lib, model


def _group(segment):
    require(
        all(e.tag in {"pinref", "wire", "label", "junction"} for e in segment),
        "unsupported segment",
    )
    lines = []
    for wire in segment.findall("wire"):
        require(
            wire.get("layer") == "91" and wire.get("curve") is None, "unsupported wire"
        )
        lines.append((xml._point(wire, "1"), xml._point(wire, "2")))
    require(len(sheet.components(lines, range(len(lines)))) == 1, "split segment")
    return lines


def _definition(node):
    # Compare each resolved library revision independently. Only the two
    # definition-level version fields can differ, never a child or pin.
    attrs = {k: v for k, v in node.items() if k not in ("urn", "library_version")}
    return attrs, node.text, [ET.tostring(item) for item in node]


def _symbols(parts, libraries, supply, key, default):
    part = parts[key[0]]
    lib, model = _model(libraries, part)
    gate = sheet.index(model.findall("gates/gate"))[key[1]]
    symbol = sheet.index(lib.findall("symbols/symbol"))[gate.attrib["symbol"]]
    pin = sheet.index(symbol.findall("pin"))[key[2]]
    require(
        pin.get("direction") == "sup"
        and pin.get("visible") == "off"
        and key[2] == part.get("deviceset") == default
        and [t.text for t in symbol.findall("text") if t.get("layer") == "96"]
        == [">VALUE"],
        "unsupported symbol",
    )
    controls = 0
    fields = ("library", "deviceset", "device")
    for p in supply:
        peer = parts[p[0]]
        if (
            p == key
            or p[1:] != key[1:]
            or any(peer.get(k) != part.get(k) for k in fields)
        ):
            continue
        other_lib, other_model = _model(libraries, peer)
        other = sheet.index(other_lib.findall("symbols/symbol"))[gate.attrib["symbol"]]
        require(
            peer.get("value") is None
            and _definition(other_model) == _definition(model)
            and _definition(other) == _definition(symbol),
            "non-equivalent control",
        )
        controls += 1
    require(controls, "no controls")
    return controls


def _markers(sch, key, net):
    part = sheet.index(sch.findall("parts/part"))[key[0]]
    page = sch.find("sheets/sheet")
    (placement,) = [
        x
        for x in page.findall("instances/instance")
        if x.get("part") == key[0] and x.get("gate") == key[1]
    ]
    owner = sheet.index(page.findall("nets/net"))[net]
    (remote,) = [s for s in owner.findall("segment") if s.find("label") is not None]
    (label,) = remote.findall("label")
    require(
        label.get("layer") == "95" and not label.text and label.get("xref") is None,
        "unsupported label",
    )
    for marker in [label, *placement.findall("attribute")]:
        xml._point(marker)
        require(
            xml._NUMBER.fullmatch(marker.attrib["size"])
            and sheet.D(marker.attrib["size"]) > 0,
            "unsupported marker",
        )
    require(placement.get("smashed") == "yes", "unplaced value")
    return part, placement, remote, label


def _clues(markers, net):
    part, placement, remote, label = markers
    value = placement.find("attribute")
    return (
        part.get("value") == net,
        len(placement) == 1
        and value is not None
        and value.get("name") == "VALUE"
        and value.get("layer") == "96"
        and value.get("display") is None
        and value.get("value") is None,
        sum(xml._on(xml._point(label), *line) for line in _group(remote)) == 1,
    )


def _assignments(nets, physical, supply):
    references, pads, segments = {}, {}, {}
    for net, node in nets.items():
        for segment in node.findall("segment"):
            segments[segment] = []
            for ref in segment.findall("pinref"):
                p = tuple(ref.attrib[k] for k in ("part", "gate", "pin"))
                require(p not in references, "duplicate reference")
                references[p] = net, segment
                segments[segment].append(p)
                if p not in supply:
                    require(physical[p], "no physical mapping")
                    for pad in physical[p]:
                        require((p[0], pad) not in pads, "duplicate terminal")
                        pads[p[0], pad] = net

    require(supply <= references.keys(), "unreferenced supply")
    return references, pads, segments


def _source(source):
    """Locate one conflict, its controls and three groups independently of the PCB."""
    sch = xml._document(source, "schematic")
    _wrong_supply(boards.predict, source)
    (page,) = sch.findall("sheets/sheet")
    parts = sheet.index(sch.findall("parts/part"))
    libs = sheet.library_index(sch)
    devices = {}
    for name, part in parts.items():
        _, model = _model(libs, part)
        device = sheet.index(model.findall("devices/device"))[part.attrib["device"]]
        if device.get("package"):
            devices[name] = {
                "Package": device.get("package"),
                "Value": part.get("value"),
            }
    locations, physical, supply = sheet.ports(sch, page, devices)
    defaults = sheet.supply_names(sch, supply)
    nets = sheet.index(page.findall("nets/net"))
    require(len({n.casefold() for n in nets}) == len(nets), "ambiguous name")
    references, pads, segments = _assignments(nets, physical, supply)
    conflicts = [p for p in supply if references[p][0] != defaults[p]]
    (key,) = conflicts
    net, local = references[key]
    default = defaults[key]
    controls = _symbols(parts, libs, supply, key, default)
    require(
        key[0] not in devices
        and default in nets
        and net not in defaults.values()
        and sum(references[p][0] == net for p in supply) == 1,
        "unexpected supply identity",
    )
    markers = _markers(sch, key, net)
    remote = markers[2]
    require(
        all(_clues(markers, net))
        and remote is not local
        and len(nets[net].findall("segment")) == 2,
        "insufficient independent markers",
    )
    for identity in (net, default):
        for segment in nets[identity].findall("segment"):
            ends = {point for line in _group(segment) for point in line}
            require(
                all(locations[p] in ends for p in segments[segment]),
                "detached reference",
            )
    near = {(p[0], pad) for p in segments[local] for pad in physical.get(p, ())}
    all_owner = {k for k, n in pads.items() if n == net}
    far = all_owner - near
    other = {k for k, n in pads.items() if n == default}
    require(near and far and other and len(pads) <= 1024, "unsupported terminal groups")
    counts = {
        "supply_references": len(supply),
        "conflicting_references": len(conflicts),
        "same_symbol_controls": controls,
        "local_pads": len(near),
        "remote_pads": len(far),
        "default_pads": len(other),
    }
    # None is a separate hypothetical group. Every recorded net has a string name.
    proposals = (
        pads,
        pads | dict.fromkeys(near, default),
        pads | dict.fromkeys(all_owner, default),
        pads | dict.fromkeys(near),
    )
    return devices, proposals, counts, (key, net, default)


def _variants(source, key, net, default):
    """In-memory falsification controls, never serialized to a file or returned to callers."""
    for change, missing in (
        ("remove", 0),
        ("replace", 0),
        ("placement", 1),
        ("label", 2),
    ):
        root = ET.fromstring(source)
        sch = root.find("drawing/schematic")
        markers = _markers(sch, key, net)
        part, placement, _, label = markers
        if change == "remove":
            del part.attrib["value"]
        elif change == "replace":
            part.set("value", default)
        elif change == "placement":
            placement.remove(placement.find("attribute"))
        else:
            wires = sch.findall("sheets/sheet/nets/net/segment/wire")
            for axis in "xy":
                limit = max(sheet.D(w.attrib[axis + k]) for w in wires for k in "12")
                label.set(axis, str(limit + 5))
        require(
            _clues(markers, net) == tuple(i != missing for i in range(3)),
            "unexpected marker change",
        )
        yield ET.tostring(root, encoding="utf-8")


def _compare(source, board, devices, proposals, counts, context):
    xml._document(board, "board")
    audit = lands.audit(source, board)
    actual_devices, actual, omitted = boards._inventory(source, board)
    explicit, to_default, merged, isolated = proposals
    require(
        audit["status"] == "matched"
        and not omitted
        and not any(
            boards.compare_prediction(
                (devices, explicit), actual_devices, actual
            ).values()
        ),
        "independent inventory mismatch",
    )
    _wrong_supply(sheet.inspect_sheet, source, actual_devices, actual)
    variants = set()
    for variant in _variants(source, *context):
        _wrong_supply(boards.predict, variant)
        _wrong_supply(sheet.inspect_sheet, variant, actual_devices, actual)
        require(
            lands.audit(variant, board) == audit
            and boards._inventory(variant, board) == (actual_devices, actual, omitted),
            "variant changed physical membership",
        )
        variants.add(sha(variant))
    require(len(variants) == 4, "incomplete controls")

    # An edge denotes a pair of pads on the same declared signal, not a trace.
    required = sheet.pairs(actual)
    changed = sheet.pairs(to_default)
    joined = sheet.pairs(merged)
    separated = sheet.pairs(isolated)
    require(
        required < joined
        and separated < required
        and required - changed == required - separated
        and changed - required,
        "indistinct alternatives",
    )
    return {
        **_SCOPE,
        "status": "counted",
        "baseline": "wrong_supply",
        **counts,
        **{
            k: audit[k]
            for k in (
                "connected_devices",
                "connected_pins",
                "multi_pad_pins",
                "connected_pads",
                "signals",
            )
        },
        "terminal_pairs": len(required),
        "default_missing_pairs": len(required - changed),
        "default_extra_pairs": len(changed - required),
        "merged_extra_pairs": len(joined - required),
        "isolated_missing_pairs": len(required - separated),
        "indistinguishable_variants": len(variants),
    }


def inspect(schematic: bytes, board: bytes) -> dict:
    """Report aggregate differences on the registered bytes, preserving the original refusal."""
    try:
        with localcontext(Context(prec=96)):
            require(
                type(schematic) is bytes
                and len(schematic) <= xml._LIMIT
                and sha(schematic) == SOURCE_SHA256,
                "unregistered schematic",
            )
            evidence = _source(schematic)
            require(
                type(board) is bytes
                and len(board) <= xml._LIMIT
                and sha(board) == BOARD_SHA256,
                "unregistered board",
            )
            return _compare(schematic, board, *evidence)
    except (
        ArithmeticError,
        AttributeError,
        LookupError,
        TypeError,
        ValueError,
        ET.ParseError,
    ):
        return {**_SCOPE, "status": "refused"}
