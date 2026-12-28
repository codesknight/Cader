"""Independent post-reveal supply review on two refused P3.69 designs.

Count every endpoint subset that agrees with the paired board, even when
the schematic still reports an open segment. Only the registered XBee case
with one solution and an independent route tree can enter projection.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

import eagle_branches as prior
import eagle_crossings as contacts
import eagle_duplicates as clearance
import eagle_holdout as boards
import eagle_lands as lands
import eagle_p369 as original
import eagle_routes as routes
import eagle_supply_review as supply
import walrus_sheet as sheet
from walrus_sheet import require, sha

TMC = "SilentStepStick/SilentStepStick-TMC2100_v12_5V"
XBEE = "XBee-USB-Adapter/XBee-Adapter_v11"
EXAMPLES = {"p377-19": XBEE}
DAMAGE = {
    TMC: "abd12ca228cc64b8c21c4bbf851bf7e88fc0d34607e4e2fa5efe64918b569209",
    XBEE: "98be4fa53014350637b8966e8f9e064ab543de2023599af1c1c06cf0b37ff3f1",
}
FIRST = {
    "predictions": "20527aaf084fa670f58f685dc123450314c017d9b93547ad980380830ae7120d",
    "results": "3a16d184a5a2091ebefdc894295600037df3a692e94a5e11af71346275d48f7e",
    "audit": "168ea9c79b3819144b931810ed576c7adb573a164d56e7abf4a82ab3f7fd5595",
}


def _subsets(damaged, devices, pads, edits):
    """Require electrical uniqueness independently of unresolved drawing faults."""
    require(len(edits) == 4, "expected four leads")
    counts, complete, clear = [], [], []
    for mask in range(16):
        subset = {i: e for bit, (i, e) in enumerate(edits.items()) if mask & (1 << bit)}
        data = sheet.patch(damaged, subset)
        row = sheet.inspect_sheet(data, devices, pads)[0]
        require(not row["unexpected"], "unexpected connectivity")
        counts.append(row["matched_pairs"])
        if not row["missing"]:
            complete.append(mask)
            if not row["faults"]:
                clear.append(mask)
    return {"matched_pairs": counts, "complete": complete, "fault_free": clear}


def _approaches(snapshot, selected):
    _, wires, segments, points = snapshot
    _, ids, _, entries, marks = target = segments[selected]
    loose = marks - {p for i in ids for p in wires[i]}
    require(
        entries.chain_clear and len(loose) == 1 and not loose & (points | entries),
        "unverified center",
    )
    (center,) = loose
    found = list(contacts._approaches(wires, target, center))
    require(
        len(found) == len({i for i, *_ in found}) == 4
        and found == list(sheet.candidates(wires, target, points, contacts.LIMIT)),
        "ambiguous approaches",
    )
    arms = [(wires[i][1 - s], wires[i][s]) for i, s, *_ in found]
    sheet.validate_joint(arms, center, contacts.LIMIT, count=4)
    groups = sheet.components(wires, ids)
    tips = {p for _, p in arms}
    require(
        len(groups) == 4
        and all(len({p for i in g for p in wires[i]} & tips) == 1 for g in groups),
        "non-independent leads",
    )
    return center, tips, clearance._check_extensions(snapshot, selected, found)


def _physical(sch, root, devices, terminals, dual):
    """Resolve each target land independently in both package libraries."""

    def lookup(parent, path):
        refs = sheet.index(parent.findall(path))
        libs = sheet.library_index(parent)
        result = {}
        for owner, pad in terminals:
            lib = sheet.resolve_library(libs, refs[owner])
            package = sheet.index(lib.findall("packages/package"))[
                devices[owner]["Package"]
            ]
            node = sheet.index([e for e in package if e.tag in ("smd", "pad")])[pad]
            require(not len(node) and not node.text, "unsupported pad payload")
            result[owner, pad] = node.tag, node.attrib
        return result

    shapes = lookup(sch, "parts/part")
    require(shapes == lookup(root, "elements/element"), "different copper geometry")
    for key, (kind, attrs) in shapes.items():
        if kind == "pad":
            drill = sheet.D(attrs.get("drill", "0"))
            require(
                attrs.keys() <= {"name", "x", "y", "drill", "diameter", "shape", "rot"}
                and drill.is_finite()
                and drill > 0
                and ("diameter" not in attrs or sheet.D(attrs["diameter"]) > drill)
                and attrs.get("shape", "round") in ("round", "octagon"),
                "unverified drill",
            )
        else:
            require(
                attrs.keys()
                <= {"name", "x", "y", "dx", "dy", "layer", "rot", "roundness"}
                and attrs.get("layer") == "1"
                and 0 <= sheet.D(attrs.get("roundness", "0")) <= 100
                and attrs.get("rot", "R0") == ("R270" if key in dual else "R0"),
                "unexpected land orientation",
            )
    return shapes


def _witness(board, sch, devices, name, terminals, dual):
    """Use routed endpoints, two vias and one independently verified through pad."""
    root = sheet.ET.fromstring(board).find("drawing/board")
    shapes = _physical(sch, root, devices, terminals, dual)
    pads = routes._pads(root)
    edges, _ = routes._routes(root)
    graph = routes._graph(edges)
    active = {p: pads[p][0] & graph.keys() for p in terminals}
    require(
        len(terminals) == 11
        and sorted(map(len, active.values())) == [1] * 10 + [2]
        and sum(len(pads[p][0]) == 2 for p in terminals) == 2,
        "missing routed terminal",
    )
    (bridge,) = [p for p, nodes in active.items() if len(nodes) == 2]
    kind, attr = shapes[bridge]
    require(
        kind == "pad" and "diameter" in attr and not dual & {bridge},
        "unverified through connection",
    )
    a, b = sorted(active[bridge])
    require(
        len(graph[a]) == len(graph[b]) == 1
        and not routes.component(graph, a) & routes.component(graph, b),
        "ambiguous through path",
    )
    graph[a].add(b)
    graph[b].add(a)
    reached = routes.component(graph, a)
    require(
        {k for k, (placed, _) in pads.items() if placed & reached} == terminals,
        "incomplete or foreign terminal",
    )
    routed = [e for e in edges if e[0] in reached]
    signal = sheet.index(root.findall("signals/signal"))[name]
    require(
        {s for _, _, _, s, _ in routed} == {signal}
        and {e for _, _, e, _, _ in routed}
        == {e for e in signal if e.tag != "contactref"}
        and all(
            set(c.attrib) == {"element", "pad"} for c in signal.findall("contactref")
        ),
        "unverified net or island",
    )
    require(
        len(reached) == len(routed) + 2
        and sum(e.tag == "via" for _, _, e, _, _ in routed) == 2,
        "unexpected route tree",
    )
    routes._screen(routed, edges, pads, terminals, crossings=0)
    # Every explicit edge must be needed to connect distinct physical terminals,
    # even when the two lands of the symbol's output pin are treated separately.
    paths = [(u, v) for u, v, *_ in routed] + [(a, b)]
    nodes = {min(endpoints) for endpoints in active.values()}
    require(len(nodes) == 11, "coincident terminals")
    for i in range(len(paths)):
        cut = routes._graph(paths[:i] + paths[i + 1 :])
        require(not nodes <= routes.component(cut, min(nodes)), "non-essential edge")
    return {
        "terminals": len(nodes),
        "tracks": len(routed) - 2,
        "vias": 2,
        "through": 1,
        "cut_refusals": len(paths),
    }


def _dual_pin(sch, devices, selected, pins):
    page = sch.find("sheets/sheet")
    points, physical, supplies = sheet.ports(sch, page, devices)
    element = page.findall("nets/net/segment")[selected]
    refs = [
        tuple(e.attrib[k] for k in ("part", "gate", "pin"))
        for e in element.findall("pinref")
    ]
    keys = [key for key in refs if key not in supplies]
    require(
        len(refs) == 4
        and len({key[0] for key in keys}) == 3
        and sorted(len(physical[key]) for key in keys) == [1, 1, 2],
        "unverified dual pin",
    )
    (key,) = [key for key in keys if len(physical[key]) == 2]
    part = sheet.index(sch.findall("parts/part"))[key[0]]
    lib = sheet.resolve_library(sheet.library_index(sch), part)
    model = sheet.index(lib.findall("devicesets/deviceset"))[part.attrib["deviceset"]]
    device = sheet.index(model.findall("devices/device"))[part.attrib["device"]]
    (link,) = [
        e
        for e in device.findall("connects/connect")
        if (e.get("gate"), e.get("pin")) == key[1:]
    ]
    require(link.get("route", "all") == "all", "optional dual land")
    dual = {(key[0], p) for p in physical[key]}
    require(
        len(dual) == 2 and all(pins[p] == points[key] for p in dual),
        "dual pin disagreement",
    )
    return dual, Counter(points.values())


def _network(snapshot, selected, at, center, tips):
    _, wires, segs, _ = snapshot
    name, idx, anchors, ports, marks = segs[selected]
    require(
        len(idx) == 5
        and len(anchors) == 4
        and marks == {center}
        and len(ports) == len(ports.supplies) == 1,
        "unsupported supply tree",
    )
    members = [i for i, s in enumerate(segs) if s[0] == name]
    profile = []
    for i in members:
        _, ids, pins, entries, dots = segs[i]
        foreign = at.keys() - set(pins.values()) - entries
        foreign.update(
            p for j, other in enumerate(segs) if i != j for p in other[3] | other[4]
        )
        require(
            entries.chain_clear
            and not entries.label_count
            and len(entries) == len(entries.supplies) == 1,
            "unverified supply",
        )
        if not ids:
            # A separate supply port directly on one pin, already verified
            # as the unique local no-wire contact by inspect_sheet.
            require(
                len(pins) == 1
                and set(pins.values()) == entries
                and not dots
                and at[next(iter(entries))] == 2,
                "unverified coincident supply",
            )
            (point,) = entries
            require(
                not any(routes.close((point, point), w, contacts.LIMIT) for w in wires)
                and not any(
                    routes.close((point, point), (p, p), contacts.LIMIT)
                    for p in foreign
                ),
                "unisolated supply pin",
            )
        else:
            # Collapse only the two fully checked physical lands at a single
            # symbol pin for the geometric tree test. Both remain in scoring.
            single = {v: k for k, v in pins.items()}
            require(
                len(single) == len(pins) - (i == selected), "unexpected co-location"
            )
            node = (name, ids, {k: v for v, k in single.items()}, entries, dots)
            degrees, groups = prior._forest(
                wires,
                node,
                at,
                tips=tips if i == selected else (),
                center=center if i == selected else None,
            )
            require(
                len(groups) == (4 if i == selected and tips else 1)
                and all(degrees[p] == 1 for p in single.keys() | entries)
                and all(degrees[p] == 3 for p in dots - {center}),
                "unverified branch",
            )
            if i == selected and not tips:
                require(degrees[center] == 4, "incomplete center")
            require(
                not any(
                    routes.close(wires[k], (p, p), contacts.LIMIT)
                    for k in ids
                    for p in foreign
                ),
                "nearby pin or marker",
            )
        if i != selected:
            profile.append((len(ids), len(pins), len(dots)))
        for j, other in enumerate(segs):
            if j == i:
                continue
            require(
                not any(
                    routes.close(wires[k], wires[t], contacts.LIMIT)
                    for k in ids
                    for t in other[1]
                ),
                "foreign contact",
            )
    require(
        sorted(profile) == [(0, 1, 0), (3, 2, 1), (4, 2, 1), (4, 2, 1)],
        "different supply witnesses",
    )
    terminals = {p for i in members for p in segs[i][2]}
    require(len({owner for owner, _ in terminals}) == 10, "non-independent devices")
    return terminals


def evaluate(damaged, board):
    """Only the damaged sheet and the independent board enter the experiment."""
    try:
        return _evaluate(damaged, board)
    except (KeyError, sheet.ET.ParseError, ArithmeticError) as error:
        raise ValueError("invalid XML, geometry or mapping") from error


def _evaluate(damaged, board):
    mapping = lands.audit(damaged, board)
    devices, pads, _ = boards._inventory(damaged, board)
    require(
        not any(
            boards.compare_prediction(boards.predict(damaged), devices, pads).values()
        ),
        "reference mismatch",
    )
    snapshot = sheet.inspect_sheet(damaged, devices, pads)
    proof, _, segments, _ = snapshot
    require(
        len(proof["faults"]) == 1 and not proof["unexpected"] and proof["missing"],
        "expected one fault",
    )
    selected = proof["faults"][0]["segment"]
    name, _, pins, _, marks = segments[selected]
    sch = sheet.ET.fromstring(damaged).find("drawing/schematic")
    layout = {
        "junction": {"x", "y"},
        "wire": {"x1", "x2", "y1", "y2", "width", "layer"},
        "pinref": {"part", "gate", "pin"},
    }
    for node in sch.findall("sheets/sheet/nets/net/segment/*"):
        if node.tag in layout:
            require(
                node.attrib.keys() == layout[node.tag]
                and not len(node)
                and not node.text,
                "unsupported conductor or marker",
            )
        if node.tag == "wire":
            require(
                0 < sheet.D(node.get("width")) <= sheet.D("0.1524"),
                "unexpected wire width",
            )
    center, tips, edits = _approaches(snapshot, selected)
    stats = _subsets(damaged, devices, pads, edits)
    stats["secondary_junctions"] = len(marks) - 1
    if stats["complete"] != [15]:
        return None, {
            "status": "refused",
            "reason": "no unique board solution",
            **stats,
        }
    require(stats["fault_free"] == [15], "residual fault")
    dual, at = _dual_pin(sch, devices, selected, pins)
    terminals = _network(snapshot, selected, at, center, tips)
    require(
        terminals == {p for p, n in pads.items() if n == name}, "incomplete terminals"
    )
    stats["board"] = _witness(board, sch, devices, name, terminals, dual)
    fixed = sheet.patch(damaged, edits)
    restored = sheet.inspect_sheet(fixed, devices, pads)
    after = restored[0]
    require(
        _network(restored, selected, at, center, set()) == terminals
        and not any(after[f] for f in ("faults", "missing", "unexpected"))
        and lands.audit(fixed, board) == mapping,
        "incomplete replay",
    )
    require(sheet.patch(fixed, prior._inverse(edits)) == damaged, "inverse failed")
    return (fixed, edits), {"status": "unique", "inverse": True, **stats}


def _trial(folder, name):
    _, source, board = next(boards._frozen_inputs(folder, {name: original.P369[name]}))
    devices, pads, _ = boards._inventory(source, board)
    snapshot = sheet.inspect_sheet(source, devices, pads)
    ((_, arms),) = contacts.crosses.bare_crosses(snapshot)
    injected = contacts.multi._injection(
        [{"arms": arms}], contacts.multi._shortfalls(source, devices, pads)
    )
    damaged = sheet.patch(source, injected)
    require(sha(damaged) == DAMAGE[name], "changed damage")
    for action, args, reason in (
        (
            sheet.repair,
            (damaged, devices, pads, contacts.LIMIT),
            "unverified four-arm contact",
        ),
        (supply.simulate, (damaged, board), "unverified supply cross"),
    ):
        try:
            action(*args)
        except ValueError as exc:
            require(str(exc) == reason, "changed baseline")
        else:
            raise AssertionError("unexpected earlier recovery")
    candidate, stats = evaluate(damaged, board)
    require(
        stats["matched_pairs"]
        == {
            TMC: [
                307,
                307,
                307,
                314,
                307,
                314,
                307,
                314,
                307,
                310,
                328,
                338,
                328,
                338,
                328,
                338,
            ],
            XBEE: [
                373,
                373,
                373,
                387,
                373,
                375,
                380,
                396,
                373,
                375,
                380,
                396,
                374,
                378,
                388,
                406,
            ],
        }[name],
        "different subset results",
    )
    stats.update(
        digest=sha(damaged),
        post_reveal=True,
        write_authorized=False,
        engineering_verified=False,
    )
    if name == TMC:
        require(
            candidate is None
            and stats["complete"] == [11, 13, 15]
            and stats["fault_free"] == [15],
            "ambiguous design no longer refused",
        )
        return None, stats
    require(name == XBEE and candidate is not None, "not a registered solution")
    fixed, edits = candidate
    require(
        fixed == source
        and list(edits.items()) == list(prior._inverse(injected).items())
        and sheet.patch(fixed, injected) == damaged,
        "different sealed result",
    )
    before = sheet.inspect_sheet(damaged, devices, pads)[0]
    return (damaged, fixed, devices, pads, edits, before, snapshot[0]), stats


def replay(folder, key):
    return _trial(folder, EXAMPLES[key])[0]


def measure(folder, output):
    output.mkdir(parents=True, exist_ok=False)
    first = output / "first"
    original.run(folder, first)
    for name, digest in FIRST.items():
        raw = (first / (name + ".json")).read_bytes().replace(b"\r\n", b"\n")
        require(sha(raw) == digest, "different first score")
    audit = json.loads((first / "audit.json").read_bytes())
    report = {}
    for name, digest in DAMAGE.items():
        (original_trial,) = audit[name]["natural"]
        require(
            audit[name]["admitted"]
            and original_trial["digest"] == digest
            and original_trial["recovery"] == "refused",
            "changed initial refusal",
        )
        report[name] = _trial(folder, name)[1]
    with (output / "subsets.json").open("x", encoding="utf8", newline="\n") as stream:
        json.dump(report, stream, indent=2)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(measure(args.source, args.output), indent=2))
