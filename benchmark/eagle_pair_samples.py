"""Rebuild and grade two independent one-gap samples from a sealed observation.

No file access or board input. Only the damaged bytes reach the candidate.
The combined damage is a negative control, never a third proposal.
"""

from itertools import combinations

import eagle_branch_candidate as candidate
import eagle_branch_trial as trial
import walrus_sheet as sheet
from cader_mcp.native_dimstyle import _require
from eagle_sheet_archive import _canonical, _sha


def _refusal(raw, *, combined=False):
    # _observe intentionally sanitizes unrelated failures to the same message.
    # Count only the expected geometric veto, before public error redaction.
    reason = (
        candidate.probe._CompetingIntersections
        if combined
        else candidate.probe._NoOpposedRays
    )
    try:
        candidate._assess(raw)
    except reason:
        return {"sample": _sha(raw), "status": "refused"}
    raise ValueError("unexpected proposal")


def _proposal(damaged, reference, expected):
    out, edits, claim = candidate._observe(damaged)
    _require(type(out) is bytes and out == reference)
    _require(
        type(edits) is dict
        and edits == expected
        and len(edits) == 4
        and all(
            type(i) is int and type(v) is tuple and len(v) == 3
            for i, v in edits.items()
        )
    )
    _require(
        _canonical(claim)
        == _canonical(
            {
                "changed_endpoints": 4,
                "unchanged_wires": 172,
                "changed_markers": 0,
                "center_records": 1,
                "inverse_byte_match": True,
                "arm_groups": 4,
                "partitions": 15,
                "partitions_restored": 1,
                "missing_before": 6,
                "remote_pads": 0,
                "local_supply_leaf": False,
                "candidate_only": True,
                "marker_identity_unique": True,
                "physical_continuity_verified": False,
                "repair_authorized": False,
                "original_bytes_verified": False,
                "review_only": True,
                "write_authorized": False,
                "board_verified": False,
                "engineering_verified": False,
            }
        )
    )
    inverse = {i: (field, b, a) for i, (field, a, b) in edits.items()}
    _require(
        sheet.patch(damaged, edits) == out and sheet.patch(out, inverse) == damaged
    )
    return {
        "sample": _sha(damaged),
        "status": "proposed",
        "candidate": _sha(out),
        "edits": _sha(_canonical(sorted(edits.items()))),
    }, inverse


def _terminal_order(snapshot, segment, arms, mapping):
    _, wires, segments, points = snapshot
    net, ordinals, pads, ports, marks = segments[segment]
    _require(
        len(ordinals) == len(arms) == len(pads) == 4
        and not ports
        and len(marks) == 1
        and {i for i, _ in arms} == set(ordinals)
        and set(pads) == {key for key, name in mapping[1].items() if name == net}
    )
    (center,) = marks
    by_tip = {pt: key for key, pt in pads.items()}
    _require(center not in points and len(by_tip) == 4)
    ordered = []
    for i, side in sorted(arms):
        _require(wires[i][side] == center)
        ordered.append(by_tip[wires[i][1 - side]])
    _require(set(ordered) == set(pads) and len({k[0].casefold() for k in pads}) == 4)
    return net, tuple(ordered)


def _missing(keys, mask):
    # The four arms have distinct terminal owners. Only two attached arms
    # share the center. Check the actual keys, not just a pair count.
    return frozenset(
        tuple(sorted((keys[i], keys[j])))
        for i, j in combinations(range(4), 2)
        if not (mask & (1 << i) and mask & (1 << j))
    )


def _subsets(damaged, edits, keys, source, mapping, selected):
    matrix = []
    for mask in range(16):
        subset = {i: edits[i] for j, i in enumerate(sorted(edits)) if mask & (1 << j)}
        raw = sheet.patch(damaged, subset)
        _require((raw == source) == (mask == 15))
        proof = sheet.inspect_sheet(raw, *mapping)[0]
        missing = frozenset(map(tuple, proof["missing"]))
        _require(
            missing == _missing(keys, mask)
            and len(missing) == len(proof["missing"])
            and not proof["unexpected"]
            and [f["segment"] for f in proof["faults"]]
            == ([selected] if mask != 15 else [])
            and proof["expected_pairs"] == proof["matched_pairs"] + len(missing) == 833
        )
        matrix.append(missing)
    _require(len(set(matrix)) == 12 and matrix.count(frozenset()) == 1)
    return tuple(matrix)


def _separate(source, mapping, cases, inverse):
    (first, net1, a), (second, net2, b) = cases
    _require(
        len(inverse) == 8
        and net1.casefold() != net2.casefold()
        and set(first).isdisjoint(second)
    )
    _require(len({x[0] for x in first} & {x[0] for x in second}) == 1)
    simultaneous = sheet.patch(source, inverse)
    proof = sheet.inspect_sheet(simultaneous, *mapping)[0]
    _require(
        len(proof["faults"]) == 2
        and len(proof["missing"]) == 12
        and proof["expected_pairs"] == proof["matched_pairs"] + 12 == 833
        and not proof["unexpected"]
        and frozenset(map(tuple, proof["missing"])) == a[0] | b[0]
    )
    _refusal(simultaneous, combined=True)


def reconstruct(source, observation):
    doc, page, segments = candidate.probe.supply._schematic(source)
    _require(
        len(doc.findall("parts/part")) <= 512
        and len(segments) == 40
        and len(page.findall("nets/net/segment/wire")) == 176
    )
    mapping = trial.boards.predict(source)
    _require(len(mapping[0]) == 49 and len(mapping[1]) == 116)
    snapshot = sheet.inspect_sheet(source, *mapping)
    proof = snapshot[0]
    _require(
        proof["expected_pairs"] == proof["matched_pairs"] == 833
        and proof["nets"] == 18
        and not any(proof[k] for k in ("missing", "unexpected", "faults"))
    )
    sites = list(trial.four.bare_crosses(snapshot))
    _require(len(sites) == 2)
    record = {
        "protocol": trial._PROTOCOL,
        "baseline": "clean",
        "original": _refusal(source),
        "sites": [],
    }
    samples, inverse = [], {}
    for selected, arms in sites:
        net, keys = _terminal_order(snapshot, selected, arms, mapping)
        state, exercise = trial._inject(source, snapshot[1], arms)
        _require(state == "ready")
        damaged, blocked, edits = exercise
        result, reverse = _proposal(damaged, source, edits)
        _require(
            trial.boards.predict(damaged) == mapping
            and inverse.keys().isdisjoint(reverse)
        )
        inverse.update(reverse)
        record["sites"].append(
            {"injection": state, "damage": result, "blocked": _refusal(blocked)}
        )
        samples.append((keys, net, damaged, edits, selected))
    _require(_canonical(record) == observation)
    cases = [
        (keys, net, _subsets(raw, edits, keys, source, mapping, selected))
        for keys, net, raw, edits, selected in samples
    ]
    _separate(source, mapping, cases, inverse)
    return mapping, cases
