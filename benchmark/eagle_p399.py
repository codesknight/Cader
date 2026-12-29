"""Re-evaluate one post-reveal pair without changing its original prediction.

This grader knows the injection and the clean sheet. The locator never gets
either one. Its board evidence is local to a single six-terminal signal.
"""

from collections import Counter

import eagle_blind as blind
import eagle_five_tree as tree
import eagle_four_arm as four
import eagle_holdout as boards
import eagle_lands as lands
import eagle_multi as multi
import eagle_six_tree as six
import walrus_sheet as sheet
from walrus_sheet import require

NAME = "OpenEVSE_PLUS/OpenEVSE_PLUS_v6.5.1"
SOURCE_SHA256 = "3a659bcf83c7a3dbab167e72f4094b0d8989312ec46dc337731f007b2e31838e"
BOARD_SHA256 = "b06c6150d21e6bee11904e26b96b6a4dd697570094a4edeee246a736d4272f11"
DAMAGE = (
    "68683a7675204638644ecdbd275196cc687e4390ade2e8b342359ef84ebae3b4",
    "006e95bc04e298a35b1ad4f2a7b22f53787e817bbdce3c31c3a2e3b84565c40c",
    "8ccb5dc1dede0750e30d2874649e375277379e91fcf2cbbf5ffc42ba8ba79e1f",
)


def _grade(damaged, board, source, changes):
    try:
        local = six.inspect(damaged)
    except ValueError:
        return None
    fixed, edits, details = six.simulate(damaged, board)
    require(
        edits == tree.branches._inverse(changes)
        and fixed == source
        and sheet.patch(fixed, changes) == damaged
        and all(
            local[k] == details[k]
            for k in ("arm_sizes", "secondary_junctions", "missing_pairs")
        ),
        "inconsistent trial or rollback",
    )
    return details


def _compare(source, board):
    sch, pcb, audit, devices, pads = tree._inputs(source, board)
    require(boards.predict(source)[1] == pads, "changed terminal mapping")
    snapshot = sheet.inspect_sheet(source, devices, pads)
    original = four._score(source, devices, pads)
    require(
        original["status"] == "checked"
        and all(row["status"] == "refused" for row in original["natural"]),
        "different first-round behavior",
    )
    trials = blind._trials(
        source,
        board,
        {"natural": [{"digest": d, "recovery": "refused"} for d in DAMAGE]},
    )
    require(
        all(t["status"] == "refused" for t in trials), "different prior method results"
    )
    options = multi._shortfalls(source, devices, pads)
    records = sch.findall("sheets/sheet/nets/net/segment")
    natural = list(four.bare_crosses(snapshot))
    require(len(natural) == len(DAMAGE), "different target count")
    stats = []
    candidates = []
    for (j, arms), h in zip(natural, DAMAGE, strict=True):
        injection = multi._injection([{"arms": arms}], options)
        require(
            injection is not None and len(injection) == 4, "missing controlled damage"
        )
        damaged = sheet.patch(source, injection)
        require(sheet.sha(damaged) == h, "different trial")
        proof = sheet.inspect_sheet(damaged, devices, pads)[0]
        require(
            len(proof["faults"]) == 1
            and proof["faults"][0]["segment"] == j
            and not proof["unexpected"]
            and lands.audit(damaged, board) == audit,
            "unbound trial",
        )
        net, _, pins, entries, marks = snapshot[2][j]
        i, side = arms[0]
        center = snapshot[1][i][side]
        dots = Counter(sheet.xy(v) for v in records[j].findall("junction"))
        area = sheet.index(pcb.findall("signals/signal"))[net]
        stats.append(
            (
                len(proof["missing"]),
                len(marks) - 1,
                dots[center],
                len(pins),
                len(entries.supplies),
                len(area.findall("contactref")),
                len(area.findall("wire[@layer='19']")),
            )
        )
        candidates.append(_grade(damaged, board, source, injection))
    require(
        stats
        == [(189, 1, 1, 4, 1, 50, 0), (42, 0, 2, 3, 1, 16, 1), (12, 2, 1, 6, 0, 6, 0)]
        and candidates[:2] == [None, None]
        and candidates[2] is not None,
        "different board or local controls",
    )
    return {
        "status": "post_reveal_only",
        "connected_devices": audit["connected_devices"],
        "connected_pads": audit["connected_pads"],
        "signals": audit["signals"],
        "natural": len(natural),
        "baseline_refused": len(trials),
        "prior_method_refusals": sum(len(t["methods"]) for t in trials),
        "supply_missing_pairs": stats[0][0],
        "duplicate_missing_pairs": stats[1][0],
        "duplicate_center_records": stats[1][2],
        "unrouted_on_duplicate_net": stats[1][-1],
        "exact_inverses": sum(c is not None for c in candidates),
        "still_refused": sum(c is None for c in candidates),
        "six_terminal": candidates[2],
        "review_only": True,
        "write_authorized": False,
        "engineering_verified": False,
        "physical_continuity_verified": False,
        "projection_authorized": False,
    }


def inspect(source: bytes, board: bytes) -> dict:
    """Bound public comparison, not a new blind score or CAD authorization."""
    try:
        with tree._validation():
            require(
                type(source) is bytes
                and type(board) is bytes
                and 0 < len(source) < 2**21
                and 0 < len(board) < 2**21
                and sheet.sha(source) == SOURCE_SHA256
                and sheet.sha(board) == BOARD_SHA256,
                "different edition",
            )
            return _compare(source, board)
    except ValueError:
        raise ValueError("unverified transfer comparison") from None
