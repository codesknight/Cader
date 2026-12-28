"""Independent pad existence and pin-to-signal audit for pinned EAGLE pairs.

The normal schematic predictor runs first for the entire batch. This additional
check resolves library elements again from XML, including the actual copper
pad definitions in the board packages. It cannot promote a rejected baseline.
"""

import json
import xml.etree.ElementTree as ET
from collections import Counter

import eagle_crossings as crossings
import eagle_four_arm as crosses
import eagle_holdout as boards
import walrus_sheet as sheet
from walrus_sheet import require


def _named(elements, fields=("name",)):
    result = {}
    for element in elements:
        key = tuple(element.attrib[field] for field in fields)
        require(key not in result, "duplicate XML identity")
        result[key] = element
    return result


def _libraries(document):
    result = {}
    for lib in document.findall("libraries/library"):
        key = lib.attrib["name"], lib.get("urn")
        require(key not in result, "duplicate library")
        result[key] = lib
    return result


def _package(library, package):
    model = _named(library.findall("packages/package"))[package,]
    return {
        key[0] for key in _named([node for node in model if node.tag in ("pad", "smd")])
    }


def _layout(board):
    libraries = _libraries(board)
    elements = _named(board.findall("elements/element"))
    packages = {}
    lands = {}
    for (name,), item in elements.items():
        library = libraries[item.attrib["library"], item.get("library_urn")]
        packages[name] = item.attrib["package"]
        lands[name] = _package(library, packages[name])
    actual = {}
    for (signal,), net in _named(board.findall("signals/signal")).items():
        for ref in net.findall("contactref"):
            part, pad = ref.attrib["element"], ref.attrib["pad"]
            require(part in lands, "unknown PCB component")
            require(pad in lands[part], "no such copper pad")
            require((part, pad) not in actual, "repeated PCB contact")
            actual[part, pad] = signal
    require(actual, "no board contacts")
    return packages, actual


def _schematic(scheme, packages):
    pages = scheme.findall("sheets/sheet")
    require(len(pages) == 1, "expected one sheet")
    libraries = _libraries(scheme)
    parts = _named(scheme.findall("parts/part"))
    instances = _named(pages[0].findall("instances/instance"), ("part", "gate"))
    terminals, used, counts = {}, set(), []
    for (net,), node in _named(pages[0].findall("nets/net")).items():
        for ref in node.findall("segment/pinref"):
            name, gate, pin = (ref.attrib[k] for k in ("part", "gate", "pin"))
            require((name, gate) in instances, "unplaced gate")
            key = name, gate, pin
            require(key not in used, "duplicate pinref")
            used.add(key)
            part = parts[name,]
            library = libraries[part.attrib["library"], part.get("library_urn")]
            models = _named(library.findall("devicesets/deviceset"))
            model = models[part.attrib["deviceset"],]
            device = _named(model.findall("devices/device"))[part.attrib["device"],]
            symbol_name = _named(model.findall("gates/gate"))[gate,].attrib["symbol"]
            symbol = _named(library.findall("symbols/symbol"))[symbol_name,]
            contact = _named(symbol.findall("pin"))[pin,]
            links = _named(device.findall("connects/connect"), ("gate", "pin"))
            if (gate, pin) not in links:
                require(contact.get("direction") == "sup", "pin without mapping")
                continue
            package = device.attrib["package"]
            require(name in packages, "connected device missing on board")
            require(packages[name] == package, "package mismatch")
            lands = _package(library, package)
            targets = links[gate, pin].attrib["pad"].split()
            require(targets, "empty pin mapping")
            counts.append(len(targets))
            for pad in targets:
                require(pad in lands, "unknown schematic package pad")
                require((name, pad) not in terminals, "repeated schematic pad")
                terminals[name, pad] = net
    return terminals, counts


def audit(source, board):
    """Read both XML documents without using the normal predictor or inventory."""
    for data in (source, board):
        require(b"<!ENTITY" not in data and b"<![CDATA" not in data, "unexpected XML")
    pcb = ET.fromstring(board).find("drawing/board")
    scheme = ET.fromstring(source).find("drawing/schematic")
    require(pcb is not None and scheme is not None, "expected EAGLE pair")
    packages, actual = _layout(pcb)
    expected, counts = _schematic(scheme, packages)
    require(expected == actual, "pin-to-signal mismatch")
    return {
        "status": "matched",
        "connected_devices": len({part for part, _ in actual}),
        "connected_pins": len(counts),
        "multi_pad_pins": sum(n > 1 for n in counts),
        "connected_pads": len(actual),
        "signals": len(set(actual.values())),
    }


def measure(folder, cases, output):
    """Use the unchanged frozen four-way tests, then independently grade the inputs."""
    original = crosses.measure(folder, cases, output)
    report = {}
    for name, source, board in boards._frozen_inputs(folder, cases):
        row = original[name]
        try:
            mapping = audit(source, board)
        except (KeyError, ET.ParseError, ValueError) as exc:
            mapping = {"status": "refused", "reason": str(exc)}
        checked = row["status"] == "checked" and mapping["status"] == "matched"
        observations = []
        if checked and row["natural"]:
            devices, pads, _ = boards._inventory(source, board)
            snapshot = sheet.inspect_sheet(source, devices, pads)
            trials = crossings._trials(source, devices, pads, snapshot, False)
            for original_trial, measured in zip(row["natural"], trials, strict=True):
                if original_trial["status"] == "recovered":
                    require(
                        original_trial["damaged"] == measured["digest"],
                        "different trial",
                    )
                observations.append({"recovery": original_trial["status"], **measured})
        report[name] = {
            "baseline": row["status"],
            "mapping": mapping,
            "admitted": checked,
            "natural": observations,
            "derived": row["derived"]["status"] if checked else "not_tested",
        }
    (output / "audit.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    return report


def totals(report):
    admitted = [r for r in report.values() if r["admitted"]]
    return {
        "registered": len(report),
        "mapping_matched": sum(
            r["mapping"]["status"] == "matched" for r in report.values()
        ),
        "admitted": len(admitted),
        "connected_pads": sum(r["mapping"]["connected_pads"] for r in admitted),
        "natural": dict(Counter(t["recovery"] for r in admitted for t in r["natural"])),
        "derived": dict(Counter(r["derived"] for r in admitted)),
    }
