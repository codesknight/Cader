"""Post-reveal comparison of the registered single-contact supply crossing.

The two host-bound files are originals. The four gaps are reproduced and
graded in memory. No candidate data, private identifiers or paths leave
the process. The original refusal is part of the expected evidence.
"""

import eagle_board_legend as legend
import eagle_branches as branches
import eagle_five_tree as tree
import eagle_holdout as boards
import eagle_multi as multi
import eagle_peer_routes as routes
import eagle_supply_cross as old
import eagle_supply_cross_checks as checks
import eagle_supply_peer as peer
import walrus_sheet as sheet
from walrus_sheet import require

NAME = "open-source-pedals/hothouse-no-branding"
SOURCE_SHA256 = "9e594315870e1755e1015b7adcb21a3a8eb64f1cac91eed09087e23f54461d7b"
BOARD_SHA256 = "62cf7bbb747ec8ddf0e51cee6b38c9bed7e8dd07b0756274c88e371646bab673"
DAMAGE = "ce9077e024fd1fa79276dcde7902081c86ddc7f4a1a6817afcbc96b7c6fadb42"


def _trial(source, devices, pads):
    original = sheet.inspect_sheet(source, devices, pads)
    crosses = list(multi.crosses.bare_crosses(original))
    require(
        checks._complete(original[0]) and len(crosses) == 6, "changed trial inventory"
    )
    ordinal, arms = crosses[5]
    injection = multi._injection(
        [{"arms": arms}], multi._shortfalls(source, devices, pads)
    )
    data = sheet.patch(source, injection)
    require(sheet.sha(data) == DAMAGE, "wrong registered gap")
    try:
        old.inspect(data)
    except ValueError:
        pass
    else:
        raise ValueError("lost original refusal")
    return original, ordinal, injection, data


def _peer_keys(snapshot, original, remote, edits):
    """Independently recover the two physical keys and verify untouched runs."""
    _, lines, segments, _ = snapshot
    name, indices, first, _, _ = segments[remote]
    contacts = [
        (i, j, k)
        for i in indices
        for k, group in enumerate(segments)
        if group[0] != name
        for j in group[1]
        if sheet.intersects(lines[i], lines[j])
    ]
    require(len(contacts) == 1, "different peer count")
    i, j, k = contacts[0]
    both = set(indices) | set(segments[k][1])
    require(
        not both & edits.keys()
        and all(lines[w] == original[1][w] for w in both)
        and sheet.intersects(original[1][i], original[1][j]),
        "crossing is not pre-existing",
    )
    (a,) = first
    (b,) = segments[k][2]
    require(a[0] == b[0] and a[1] != b[1], "different terminal owners")
    return a, b


def _check_masks(data, devices, pads, edits, masks):
    require(len(edits) == 4 and len(masks) == 16, "incomplete candidate domain")
    for mask, expected in enumerate(masks):
        selected = {i: v for j, (i, v) in enumerate(edits.items()) if mask & (1 << j)}
        check = sheet.inspect_sheet(sheet.patch(data, selected), devices, pads)[0]
        require(
            not check["unexpected"]
            and sorted(expected) == [tuple(p) for p in sorted(check["missing"])]
            and checks._complete(check) == (mask == 15),
            "different subset evidence",
        )


def _compare(source, board):
    require(
        type(source) is bytes
        and type(board) is bytes
        and sheet.sha(source) == SOURCE_SHA256
        and sheet.sha(board) == BOARD_SHA256,
        "wrong paired edition",
    )
    devices, pads = boards.predict(source)
    original, pos, injection, data = _trial(source, devices, pads)
    report, selected, remote, edits, masks = peer._probe(data)
    require(
        selected == pos
        and branches._inverse(edits) == injection
        and sheet.patch(data, edits) == source
        and boards.predict(data) == (devices, pads),
        "different inverse",
    )
    snapshot = sheet.inspect_sheet(data, devices, pads)
    actual = snapshot[0]
    _check_masks(data, devices, pads, edits, masks)
    refs = _peer_keys(snapshot, original, remote, edits)

    # The second file cannot supply coordinates to the proposed four edits.
    inventory = legend.inspect(data, board)
    require(inventory == legend.inspect(source, board), "different paired inventory")
    sch = tree._document(data, "schematic")
    pcb = tree._document(board, "board")
    traces = routes.compare(sch, pcb, devices, pads, *refs)
    return {
        "schematic": report,
        "inventory": inventory,
        "traces": traces,
        "trial": {
            "prior_refused": True,
            "crossing_unchanged": True,
            "exact_inverse": True,
            "matched_before": actual["matched_pairs"],
            "matched_after": original[0]["matched_pairs"],
            "checked_masks": len(masks),
            **checks._encodings(data, source, board, edits, devices, pads, pos),
            "repair_authorized": False,
            "review_only": True,
        },
    }


def inspect(source: bytes, board: bytes) -> dict:
    """Report only the registered edition, never authorize a repair."""
    try:
        with tree._validation():
            return _compare(source, board)
    except ValueError:
        raise ValueError("unverified peer review") from None
