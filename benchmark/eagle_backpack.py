"""Post-reveal, pinned double-tee control. No CAD or electrical sign-off.

Reproduce the refusal of the first pair before testing the second. Only the
damaged schematic enters proposal generation. The original, injection map and
independent board are checks on that proposal, never inputs to its repair.
"""

from pathlib import Path

import eagle_holdout as boards
import eagle_multi as multi
import eagle_tee_plans as tee
import walrus_sheet as sheet
from walrus_sheet import require, sha

KEY = "p391-33"
TITLE = "P3.91"
NAME = "universal-tft-display-backpack/TFTBackpack"
INPUTS = (
    "e363406a75c5769fae4241e4ed5d1dc1463eb1ad535c62a85adc58eb87596f12",
    "0cf037135a3e6404d392bfd71518cb64a824dbb8b0205498849b0d143f4a675f",
)
REFUSED = "711c598e4720df87ca11cf0787f37893d6dcb354d3afe3e176de3dab2e5209a5"
DAMAGE = "ef4530e72f225970e1d9ebf607da5f14f45c4f4c17b37429adad3d46c170aa01"
_REASON = "three-arm junction without independent devices"


def _input(folder, suffix, expected):
    path = Path(folder) / (NAME + suffix)
    require(
        path.parent.resolve() == Path(folder).resolve() / Path(NAME).parent,
        "indirect input",
    )
    data = sheet.read(path)
    require(sha(data) == expected, "different backpack input")
    return data


def _damages(source):
    devices, pads = boards.predict(source)
    marks = list(multi.fixtures(sheet.inspect_sheet(source, devices, pads)))
    pairs = [group for group in multi.groups(marks) if len(group) == 2]
    require(len(marks) == 6 and len(pairs) == 4, "different double-tee inventory")
    options = multi._shortfalls(source, devices, pads)
    for group, expected in zip(pairs[:2], (REFUSED, DAMAGE), strict=True):
        a, b = group
        require(
            len(a["arms"]) == len(b["arms"]) == 3
            and a["segment"] == b["segment"]
            and a["center"] != b["center"],
            "different tee positions",
        )
        injection = multi._injection(group, options)
        require(injection and len(injection) == 6, "expected six distinct leads")
        damaged = sheet.patch(source, injection)
        require(sha(damaged) == expected, "different double-tee snapshot")
        yield damaged, injection, a["segment"]


def _propose(damaged):
    return sheet.repair(damaged, *boards.predict(damaged), sheet.D("0.6"))


def _validate_edits(damaged, edits):
    tee.validate_edits(
        damaged, edits, damage_sha=DAMAGE, source_sha=INPUTS[0], wire_count=96
    )


def replay(folder):
    """Regenerate the two fixed trials, returning only the checked second trial."""
    source = _input(folder, ".sch", INPUTS[0])
    first, second = _damages(source)
    try:
        _propose(first[0])
    except ValueError as error:
        require(str(error) == _REASON, "different first-pair refusal")
    else:
        raise ValueError("first pair unexpectedly succeeded")
    damaged, injection, segment = second
    fixed, edits, before, after = _propose(damaged)

    _validate_edits(damaged, edits)
    inverse = {i: (field, new, old) for i, (field, old, new) in injection.items()}
    require(
        fixed == source
        and edits == inverse
        and sheet.patch(fixed, injection) == damaged,
        "incorrect recovery or rollback",
    )
    board = _input(folder, ".brd", INPUTS[1])
    devices, pads, _ = boards._inventory(source, board)
    require(
        not any(
            boards.compare_prediction(boards.predict(damaged), devices, pads).values()
        )
        and before == sheet.inspect_sheet(damaged, devices, pads)[0]
        and after == sheet.inspect_sheet(fixed, devices, pads)[0],
        "independent board mismatch",
    )
    require(
        before["expected_pairs"]
        == after["expected_pairs"]
        == after["matched_pairs"]
        == 69
        and before["matched_pairs"] == 55
        and len(before["missing"]) == 14
        and not before["unexpected"]
        and len(before["faults"]) == 1
        and before["faults"][0]["segment"] == segment
        and before["faults"][0]["detached_marks"] == 2
        and not any(after[k] for k in ("missing", "unexpected", "faults")),
        "different double-tee faults",
    )
    return damaged, fixed, devices, pads, edits, before, after


def check_plans(edits, handles, plans, *, damaged):
    """Check all six endpoints against this case's fixed wire inventory."""
    tee.check_plans(
        edits,
        handles,
        plans,
        damaged=damaged,
        damage_sha=DAMAGE,
        source_sha=INPUTS[0],
        wire_count=96,
    )
