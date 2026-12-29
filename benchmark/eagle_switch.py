"""Pinned post-reveal switch double tee, with a separate four-arm refusal.

No CAD or sign-off. The original defines two damage trials. Each proposal
uses only its own damaged schematic. The board is read after both trials.
"""

from collections import Counter
from pathlib import Path

import eagle_holdout as boards
import eagle_multi as multi
import eagle_tee_plans as tee
import walrus_sheet as sheet
from walrus_sheet import require, sha

KEY = "p395-34"
TITLE = "P3.95"
NAME = "5-Way_Tactile_Switch_Breakout/SparkFun_5-Way_Tactile_Switch_Breakout"
INPUTS = (
    "bac649c7bae9b3794a32866f7ef7e33638725ddee250d892c0ec7051f2b5dbff",
    "84c911cfe488ab0ffdeaa8caeba8e3db124562048f5f4cd9fee6d21d729b3d20",
)
REFUSED = "2814900cb1c6d05838cc6fe5553d4da418b143aff5a7939013c881d70a996c44"
DAMAGE = "2c572e090aed132acfcb8eb35410b866b84e860b75633e6bf1f2fe1b453d961d"
_REASON = "unverified four-arm contact"


def _input(folder, suffix, expected):
    path = Path(folder) / (NAME + suffix)
    require(
        path.parent.resolve() == Path(folder).resolve() / Path(NAME).parent
        and path.is_file()
        and path.lstat().st_nlink == 1,
        "indirect or missing input",
    )
    data = sheet.read(path)
    require(sha(data) == expected, "different switch input")
    return data


def _damages(source):
    devices, pads = boards.predict(source)
    snapshot = sheet.inspect_sheet(source, devices, pads)
    marks = list(multi.fixtures(snapshot))
    pairs = [group for group in multi.groups(marks) if len(group) == 2]
    require(
        [len(mark["arms"]) for mark in marks] == [3, 4, 3]
        and len({tuple(mark["center"]) for mark in marks}) == 3
        and len({mark["segment"] for mark in marks}) == 1
        and pairs == [[marks[0], marks[2]]]
        and list(multi.crosses.bare_crosses(snapshot))
        == [(marks[1]["segment"], marks[1]["arms"])],
        "different switch junction inventory",
    )
    options = multi._shortfalls(source, devices, pads)
    cross = multi._injection([marks[1]], options)
    injection = multi._injection(pairs[0], options)
    require(
        cross and len(cross) == 4 and injection and len(injection) == 6, "missing leads"
    )
    refused = sheet.patch(source, cross)
    damaged = sheet.patch(source, injection)
    require(
        sha(refused) == REFUSED and sha(damaged) == DAMAGE, "different switch trials"
    )
    return refused, damaged, injection, marks[1]["segment"]


def _refusal(damaged):
    devices, pads = boards.predict(damaged)
    proof = sheet.inspect_sheet(damaged, devices, pads)[0]
    try:
        sheet.repair(damaged, devices, pads, sheet.D("0.6"))
    except ValueError as error:
        require(str(error) == _REASON, "different four-arm refusal")
        return proof
    raise ValueError("four-arm trial unexpectedly succeeded")


def _check_trial(data, devices, pads, predicted, pos, *, missing, components, degrees):
    require(
        not any(
            boards.compare_prediction(boards.predict(data), devices, pads).values()
        ),
        "independent board mismatch",
    )
    proof, wires, segments, _ = sheet.inspect_sheet(data, devices, pads)
    net, ids, _, _, marks = segments[pos]
    degree = Counter(p for i in ids for p in wires[i])
    faults = []
    if missing:
        faults.append(
            {
                "net": net,
                "segment": pos,
                "components": components,
                "detached_marks": degrees.count(0),
            }
        )
    require(
        proof == predicted
        and len(wires) == 36
        and sorted(degree[m] for m in marks) == degrees
        and proof["expected_pairs"] == 31
        and proof["matched_pairs"] == 31 - missing
        and len(proof["missing"]) == missing
        and not proof["unexpected"]
        and proof["faults"] == faults,
        "different switch fault or mark evidence",
    )


def replay(folder):
    """Return only the double-tee trial after verifying both pinned outcomes."""
    source = _input(folder, ".sch", INPUTS[0])
    refused, damaged, injection, pos = _damages(source)
    refusal = _refusal(refused)
    fixed, edits, before, after = sheet.repair(
        damaged, *boards.predict(damaged), sheet.D("0.6")
    )
    tee.validate_edits(
        damaged, edits, damage_sha=DAMAGE, source_sha=INPUTS[0], wire_count=36
    )
    inverse = {i: (field, new, old) for i, (field, old, new) in injection.items()}
    require(
        fixed == source
        and edits == inverse
        and sheet.patch(fixed, injection) == damaged,
        "incorrect recovery or rollback",
    )
    board = _input(folder, ".brd", INPUTS[1])
    devices, pads, omitted = boards._inventory(fixed, board)
    require(
        not omitted
        and len(devices) == 17
        and len(pads) == 23
        and len(set(pads.values())) == 7,
        "different switch board inventory",
    )
    _check_trial(
        refused,
        devices,
        pads,
        refusal,
        pos,
        missing=13,
        components=5,
        degrees=[0, 3, 3],
    )
    _check_trial(
        damaged, devices, pads, before, pos, missing=14, components=7, degrees=[0, 0, 4]
    )
    _check_trial(
        fixed, devices, pads, after, pos, missing=0, components=1, degrees=[3, 3, 4]
    )
    return damaged, fixed, devices, pads, edits, before, after


def check_plans(edits, handles, plans, *, damaged):
    """Verify the six switch plan entries against the full 36-wire inventory."""
    tee.check_plans(
        edits,
        handles,
        plans,
        damaged=damaged,
        damage_sha=DAMAGE,
        source_sha=INPUTS[0],
        wire_count=36,
    )
