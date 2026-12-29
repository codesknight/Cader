"""Private in-memory counterexamples for the registered, post-reveal B1 witness."""

from copy import deepcopy

import eagle_branches as branches
import eagle_five_tree as tree
import eagle_holdout as boards
import eagle_lands as lands
import eagle_multi as multi
import eagle_switch as switch
import walrus_sheet as sheet
from walrus_sheet import require


def _complete(proof):
    return proof["expected_pairs"] == proof["matched_pairs"] and not any(
        proof[k] for k in ("missing", "unexpected", "faults")
    )


def _serialize(root):
    sheet.ET.indent(root, space="")
    return sheet.ET.tostring(root)


def _controls(data, pos, peer, segments, devices):
    """Remove or duplicate each dot, alias each supply, then omit the remote port."""
    root = sheet.ET.fromstring(data)
    nodes = root.findall("drawing/schematic/sheets/sheet/nets/net/segment")
    local = nodes[pos]
    for dot in local.findall("junction"):
        i = list(local).index(dot)
        local.remove(dot)
        yield _serialize(root)
        local.insert(i, dot)
        duplicate = deepcopy(dot)
        local.append(duplicate)
        yield _serialize(root)
        local.remove(duplicate)
    for j in (pos, peer):
        ((x, y),) = segments[j][3].supplies
        label = sheet.ET.SubElement(
            nodes[j], "label", x=str(x), y=str(y), size="1.778", layer="95"
        )
        yield _serialize(root)
        nodes[j].remove(label)
    (reference,) = [
        q for q in nodes[peer].findall("pinref") if q.get("part") not in devices
    ]
    nodes[peer].remove(reference)
    yield _serialize(root)


def _hidden(data, board, edits, snapshot, pos, remote, devices, pads, inspect):
    # A reserialization on its own must still be accepted. These are controlled
    # negative trials, never an alternate way of accepting an unsupported input.
    require(
        inspect(_serialize(sheet.ET.fromstring(data))) == inspect(data),
        "serialization drift",
    )
    proof, _, segments, _ = snapshot
    trials = set()
    for changed in _controls(data, pos, remote, segments, devices):
        try:
            inspect(changed)
        except ValueError:
            pass
        else:
            raise ValueError("negative trial accepted")
        trials.add(sheet.sha(changed))
        gaps = sheet.inspect_sheet(changed, devices, pads)[0]
        require(
            gaps["missing"] == proof["missing"] and not gaps["unexpected"],
            "different gaps",
        )
        # Replay the known four steps only after rejection, exposing what a
        # checker based on pairing and fault counts alone would overlook.
        forced = sheet.patch(changed, edits)
        require(
            _complete(sheet.inspect_sheet(forced, devices, pads)[0])
            and lands.audit(forced, board)["status"] == "matched",
            "control lost the reference pairing",
        )
    require(len(trials) == 9, "different negative controls")
    return len(trials)


def _encodings(data, source, board, edits, devices, pads, pos):
    """Each gap can also be bridged with a separate collinear wire in memory."""
    original = list(sheet.WIRE.finditer(source))
    rows = list(sheet.WIRE.finditer(data))
    require(len(rows) == len(original), "wire inventory")
    versions = set()
    same = exact = 0
    for mask in range(16):
        changed = data
        for j, (i, (field, old, new)) in reversed(list(enumerate(edits.items()))):
            row = rows[i]
            exposed = sheet.ET.fromstring(row[0])
            intact = sheet.ET.fromstring(original[i][0])
            require(
                exposed.get(field) == old and intact.get(field) == new, "endpoint drift"
            )
            if mask & (1 << j):
                side = field[1]
                other = str(3 - int(side))
                bridge = deepcopy(exposed)
                for axis in "xy":
                    bridge.set(axis + other, exposed.get(axis + side))
                    bridge.set(axis + side, intact.get(axis + side))
                require(
                    sheet.xy(exposed, other) == sheet.xy(intact, other)
                    and sheet.contains(
                        (sheet.xy(intact, "1"), sheet.xy(intact, "2")),
                        sheet.xy(exposed, side),
                    )
                    and exposed.get("width") == intact.get("width")
                    and exposed.get("layer") == intact.get("layer"),
                    "non-equivalent gap",
                )
                value = row[0] + b"\n" + sheet.ET.tostring(bridge)
            else:
                value = row[0].replace(
                    f'{field}="{old}"'.encode(), f'{field}="{new}"'.encode()
                )
                require(value == original[i][0], "different recovered wire")
            changed = changed[: row.start()] + value + changed[row.end() :]
        proof, lines, segments, _ = sheet.inspect_sheet(changed, devices, pads)
        require(
            proof["wires"] == len(original) + mask.bit_count()
            and _complete(proof)
            and len(sheet.components(lines, segments[pos][1])) == 1
            and lands.audit(changed, board)["status"] == "matched",
            "inconsistent wire subdivision",
        )
        versions.add(sheet.sha(changed))
        same += proof["wires"] == len(original)
        exact += changed == source
    require(len(versions) == 16 and same == exact == 1, "unexpected encoding count")
    return {
        "alternate_encodings": len(versions),
        "same_wire_count": same,
        "exact_original": exact,
    }


def _witness(folder, probe, inspect):
    source = switch._input(folder, ".sch", switch.INPUTS[0])
    data, _, _, trial = switch._damages(source)
    refusal = switch._refusal(data)
    report, pos, remote, edits, masks = probe(data)
    # The original is a grading reference. It never contributes a coordinate
    # to the proposed endpoints or to the damaged-only connectivity counts.
    fixed = sheet.patch(data, edits)
    devices, pads = boards.predict(source)
    ((ordinal, arms),) = multi.crosses.bare_crosses(
        sheet.inspect_sheet(source, devices, pads)
    )
    injection = multi._injection(
        [{"arms": arms}], multi._shortfalls(source, devices, pads)
    )
    require(
        trial == pos == ordinal
        and fixed == source
        and len(edits) == 4
        and len(masks) == report["subsets"] == 16
        and branches._inverse(edits) == injection
        and sheet.patch(fixed, injection) == data,
        "wrong trial or inverse",
    )
    board = switch._input(folder, ".brd", switch.INPUTS[1])
    sch, pcb, audit, devices, pads = tree._inputs(data, board)
    snapshot = sheet.inspect_sheet(data, devices, pads)
    before, _, segments, _ = snapshot
    name = segments[pos][0]
    terminals = {k for k, v in pads.items() if v == name}
    after = sheet.inspect_sheet(fixed, devices, pads)[0]
    require(
        before == refusal
        and _complete(after)
        and len(pcb.findall("elements/element")) == len(devices)
        and audit["connected_pads"] == len(pads)
        and audit["status"] == "matched"
        and lands.audit(fixed, board) == audit
        and tree._lands(sch, "parts/part", devices, terminals)
        == tree._lands(pcb, "elements/element", devices, terminals),
        "independent reference mismatch",
    )
    for mask, gaps in enumerate(masks):
        selected = {i: v for j, (i, v) in enumerate(edits.items()) if mask & (1 << j)}
        proof = sheet.inspect_sheet(sheet.patch(data, selected), devices, pads)[0]
        require(
            not proof["unexpected"]
            and sorted(gaps) == [tuple(p) for p in sorted(proof["missing"])]
            and _complete(proof) == (mask == 15),
            "unexpected subset evidence",
        )
    return {
        **report,
        "old_refusal": True,
        "exact_inverse": True,
        "matched_before": before["matched_pairs"],
        "matched_after": after["matched_pairs"],
        "paired_lands": True,
        "otherwise_hidden_failures": _hidden(
            data, board, edits, snapshot, pos, remote, devices, pads, inspect
        ),
        **_encodings(data, source, board, edits, devices, pads, pos),
    }
