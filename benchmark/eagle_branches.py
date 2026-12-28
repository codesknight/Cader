"""Post-reveal Mic branch experiment on the six remaining P3.72 trials.

Use all original local files described by eagle_p372.py. No network, native CAD
or model access. The first scores and prior direct-lead review stay separate.
The new solver receives only the damaged schematic and the matching PCB.
"""

import argparse
import json
from collections import Counter
from itertools import combinations
from pathlib import Path

import eagle_crossings as contacts
import eagle_holdout as boards
import eagle_lands as lands
import eagle_p372 as previous
import eagle_supply_review as supply
import walrus_sheet as sheet
from walrus_sheet import require, sha

# The first natural junction of each design. In particular these three Mic
# digests differ from the second junctions already replayed in P3.72.
FTDI = "FTDI-Breakout/FTDI-Breakout_v"
MIC = previous.MIC
# First revision of each distinct secondary-branch topology (two forks, one).
EXAMPLES = {"p375-17": MIC + "10", "p375-18": MIC + "13"}
# P3.73 six-row report, including its original Windows line endings.
REFERENCE = "e1c972bebd65ec29f60f2b4fee5550d84d8c1c262ca0812eccc70f36128e8684"
DAMAGE = {
    FTDI + "20": "b47c8c8daaca2b04683e344eec8e806255394138b66d403708e161c15944ecc8",
    FTDI + "21": "31a516fc1200880b5dcbf48551363aa0d09b238025d3462f1205a49cb5b583b2",
    FTDI + "30": "fdd5aa702bf1dc6f8e3980276f2a91d8f3094337189a271946c3e91246ba4d2f",
    MIC + "10": "968eb096bbaec601095ce45e209c2750604b49ed86abe2553426e35641bdc0c1",
    MIC + "11": "c48b707368fd936b4cc61f625e469ca8c95d76e2199e4a01f950b8ae0a6a0494",
    MIC + "13": "ac799cc508af853c260718f9aa8d21ee42993feb49a8e1bb159d8c6f8777235a",
}


def _forest(wires, segment, at, *, tips=(), center=None):
    """All edges must form a forest with explicit branches and anchored leaves."""
    _, ids, pins, entries, marks = segment
    # The collector only caches distinct_pins for segments with marks.
    # Count physical placements on every segment, including one-wire supplies.
    terminals = set(pins.values())
    require(
        entries.verified
        and entries.chain_clear
        and (not marks or entries.distinct_pins)
        and len(terminals) == len(pins)
        and not entries.label_count
        and set(entries) == entries.supplies
        and all(at[p] == 1 for p in terminals | entries),
        "unverified marker or physical anchor",
    )
    degree = Counter(p for i in ids for p in wires[i])
    groups = sheet.components(wires, ids)
    require(len(degree) == len(ids) + len(groups), "cycle")
    outside = at.keys() - terminals - entries
    for i in ids:
        a, b = wires[i]
        require(a != b and (a[0] == b[0] or a[1] == b[1]), "non-orthogonal edge")
        require(not any(sheet.contains(wires[i], p) for p in outside), "foreign pin")
    for i, j in combinations(ids, 2):
        a, b = wires[i], wires[j]
        if not sheet.intersects(a, b):
            continue
        shared = set(a) & set(b)
        require(
            len(shared) == 1
            and not any(sheet.contains(a, p) for p in set(b) - shared)
            and not any(sheet.contains(b, p) for p in set(a) - shared),
            "overlap or internal crossing",
        )
    anchors = terminals | entries | set(tips)
    leaves = {p for p, n in degree.items() if n == 1}
    require(leaves <= anchors <= degree.keys(), "unanchored edge")
    # A supply branch may have one explicitly occupied degree-two node.
    required = {p for p, n in degree.items() if n == 3 or (n == 2 and p in anchors)}
    require(
        required == marks - {center}
        and all(n <= 3 or (n == 4 and p == center) for p, n in degree.items()),
        "missing or extraneous branch mark",
    )
    return degree, groups


def _supply_network(name, wires, segments, pads, at, selected):
    target = segments[selected]
    target_owners = {p[0] for p in target[2]}
    branches = [s for s in segments if s[0] == name]
    require(len(branches) == 5, "unexpected supply segments")
    for seg in branches:
        _, edges, pins, entries, _ = seg
        degree, groups = _forest(wires, seg, at)
        require(
            len(pins) in (1, 2)
            and len(entries.supplies) == len(groups) == 1
            and all(degree[p] in (1, 2) for p in pins.values())
            and all(degree[p] == 1 for p in entries),
            "unverified supply branch",
        )
        # All contacts with the selected tree were checked individually. No
        # contacts elsewhere, even between two segments of the same supply.
        for other in segments:
            if other is seg or other is target:
                continue
            _, outside, _, ports, marks = other
            require(
                not any(
                    sheet.intersects(wires[i], wires[j]) for i in edges for j in outside
                )
                and not any(
                    sheet.contains(wires[i], p) for i in edges for p in ports | marks
                ),
                "additional supply contact",
            )
    require(
        {p for p, n in pads.items() if n == name}
        == {p for s in branches for p in s[2]},
        "incomplete supply inventory",
    )
    witnesses = sheet.supply_witnesses(name, segments, wires, at)
    require(
        len(witnesses - target_owners) >= 2, "insufficient independent supply paths"
    )


def _crossings(snapshot, selected, pads, at, heads):
    """Identify every intersection of the entire target tree with other segments."""
    _, wires, segments, points = snapshot
    net, ids, pins, _, _ = segments[selected]
    reserved = points.union(*(s[3] | s[4] for s in segments))
    found = {}
    for k, (name, other, _, entries, dots) in enumerate(segments):
        if k == selected:
            continue
        require(name != net, "target split across segments")
        require(
            not any(sheet.contains(wires[i], p) for i in ids for p in entries | dots),
            "foreign mark",
        )
        for i in ids:
            for j in other:
                if not sheet.intersects(wires[i], wires[j]):
                    continue
                point = supply._intersection(wires[i], wires[j], points, reserved)
                require(
                    {n for n, w in enumerate(wires) if sheet.contains(w, point)}
                    == {i, j},
                    "unexpected third conductor",
                )
                found[i, j] = k, name, point
    networks = {name for _, name, _ in found.values()}
    require(
        len(networks) == 1
        and len(found) == len(pins) - 2
        and sum(i in heads for i, _ in found) == 1,
        "different crossing inventory",
    )
    (other_net,) = networks
    _supply_network(other_net, wires, segments, pads, at, selected)
    return found


def _approaches(snapshot, selected, pads, at):
    proof, wires, segments, points = snapshot
    net, ids, pins, entries, marks = segment = segments[selected]
    require(
        not entries
        and len(pins) in (5, 6)
        and len(marks) == len(pins) - 3
        and len(proof["missing"]) == 3 * (len(pins) - 2)
        and len({p[0] for p in pins}) == len(pins) - 1
        and {p for p, n in pads.items() if n == net} == pins.keys(),
        "target inventory",
    )
    loose = marks - {p for i in ids for p in wires[i]}
    require(len(loose) == 1 and not loose & points, "expected one detached bare center")
    (center,) = loose
    found = list(contacts._approaches(wires, segment, center))
    require(
        len(found) == len({i for i, *_ in found}) == 4
        and found == list(sheet.candidates(wires, segment, points, contacts.LIMIT)),
        "ambiguous or obstructed approaches",
    )
    arms = [(wires[i][1 - side], wires[i][side]) for i, side, *_ in found]
    sheet.validate_joint(arms, center, contacts.LIMIT, count=4)
    tips = {p for _, p in arms}
    require(len(tips) == 4 and not tips & (points | marks), "occupied tips")
    degree, groups = _forest(wires, segment, at, tips=tips, center=center)
    require(
        all(degree[p] == 1 for p in tips | set(pins.values()))
        and all(degree[p] == 3 for p in marks - loose),
        "unexpected target leaf or branch",
    )
    sizes = []
    for group in groups:
        vertices = {p for i in group for p in wires[i]}
        require(len(vertices & tips) == 1, "non-independent tips")
        sizes.append(len(vertices & set(pins.values())))
    require(sorted(sizes) == [1, 1, 1, len(pins) - 3], "ambiguous pin distribution")
    edits = []
    for i, side, axis, spot in found:
        tip = wires[i][side]
        require(
            not any(
                j != i and sheet.intersects((tip, spot), w) for j, w in enumerate(wires)
            ),
            "blocked gap",
        )
        change = "xy"[axis] + str(side + 1), str(tip[axis]), str(spot[axis])
        edits.append((i, tip, spot, change))
    return center, sheet.combine([(selected, edits)])


def _inverse(edits):
    return {i: (field, end, start) for i, (field, start, end) in edits.items()}


def simulate(damaged, board):
    """Infer a reversible edit from a damaged XML and an independent board only."""
    audit = lands.audit(damaged, board)
    devices, pads, _ = boards._inventory(damaged, board)
    require(
        not any(
            boards.compare_prediction(boards.predict(damaged), devices, pads).values()
        ),
        "reference disagreement",
    )
    snapshot = sheet.inspect_sheet(damaged, devices, pads)
    proof = snapshot[0]
    require(
        len(proof["faults"]) == 1 and not proof["unexpected"],
        "expected one affected segment",
    )
    selected = proof["faults"][0]["segment"]
    schematic = sheet.ET.fromstring(damaged).find("drawing/schematic")
    locations, _, _ = sheet.ports(schematic, schematic.find("sheets/sheet"), devices)
    at = Counter(locations.values())
    center, edits = _approaches(snapshot, selected, pads, at)
    existing = _crossings(snapshot, selected, pads, at, edits)
    fixed = sheet.patch(damaged, edits)
    restored = sheet.inspect_sheet(fixed, devices, pads)
    after, wires, segments, _ = restored
    require(
        not any(after[k] for k in ("faults", "missing", "unexpected"))
        and lands.audit(fixed, board) == audit,
        "incomplete recovery",
    )
    degree, groups = _forest(wires, segments[selected], at, center=center)
    require(len(groups) == 1 and degree[center] == 4, "expected a single four-arm tree")
    require(
        _crossings(restored, selected, pads, at, edits) == existing, "changed crossing"
    )
    require(sheet.patch(fixed, _inverse(edits)) == damaged, "inverse failed")
    return (
        fixed,
        edits,
        {
            "crossings": len(existing),
            "missing": len(proof["missing"]),
            "matched": after["matched_pairs"],
        },
    )


def _prepare(name, source, board):
    require((sha(source), sha(board)) == previous.P372[name], "unfrozen input")
    devices, pads, _ = boards._inventory(source, board)
    snapshot = sheet.inspect_sheet(source, devices, pads)
    _, arms = next(contacts.crosses.bare_crosses(snapshot))
    changes = contacts.multi._injection(
        [{"arms": arms}], contacts.multi._shortfalls(source, devices, pads)
    )
    require(changes and len(changes) == 4, "unavailable endpoints")
    damaged = sheet.patch(source, changes)
    require(sha(damaged) == DAMAGE[name], "different trial")
    return damaged, changes, devices, pads, snapshot[0]


def _recover(name, source, board, damaged, changes):
    fixed, edits, stats = simulate(damaged, board)
    if name.startswith(FTDI):
        raise AssertionError("duplicate center unexpectedly accepted")
    if (
        fixed != source
        or edits != _inverse(changes)
        or sheet.patch(fixed, changes) != damaged
    ):
        raise AssertionError("incorrect repair")
    return fixed, edits, stats


def replay(folder, key):
    """The source pair also appears in P3.72, but the fault is the first mark."""
    name = EXAMPLES[key]
    source, board = (sheet.read(folder / (name + ext)) for ext in (".sch", ".brd"))
    damaged, changes, devices, pads, after = _prepare(name, source, board)
    fixed, edits, _ = _recover(name, source, board, damaged, changes)
    before = sheet.inspect_sheet(damaged, devices, pads)[0]
    return damaged, fixed, devices, pads, edits, before, after


def _trial(name, source, board):
    damaged, changes, *_ = _prepare(name, source, board)
    row = {
        "digest": DAMAGE[name],
        "review_only": True,
        "write_authorized": False,
        "engineering_verified": False,
    }
    try:
        _, _, stats = _recover(name, source, board, damaged, changes)
    except ValueError as exc:
        row.update(status="refused", reason=str(exc))
    else:
        row.update(status="exact", **stats)
    return row


def measure(folder, output):
    """Require the original two first-round reports before any further review."""
    output.mkdir(parents=True, exist_ok=False)
    root = output / "p372"
    previous.measure(folder, root)
    first = json.loads((root / "audit.json").read_bytes())
    paired = json.loads((root / "fanout.json").read_bytes())
    require(
        {k for k, v in first.items() if v["natural"]} == DAMAGE.keys(),
        "different cohort",
    )
    report = {}
    for name, digest in DAMAGE.items():
        baseline = first[name]["natural"][0]
        experiment = paired[name]["trials"][0]
        require(
            first[name]["admitted"]
            and paired[name]["admitted"]
            and baseline["digest"] == experiment["digest"] == digest
            and baseline["recovery"] == experiment["status"] == "refused",
            "different first-round evidence",
        )
        source, board = (sheet.read(folder / (name + ext)) for ext in (".sch", ".brd"))
        report[name] = _trial(name, source, board)
    raw = json.dumps(report, indent=2).replace("\n", "\r\n").encode()
    require(sha(raw) == REFERENCE, "different post-reveal result")
    with (output / "branches.json").open("xb") as stream:
        stream.write(raw)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path, help="fresh results directory")
    args = parser.parse_args()
    rows = measure(args.source, args.output)
    print("Post-reveal branches", dict(Counter(row["status"] for row in rows.values())))
