"""Post-reveal, pinned double-tee control. No CAD or electrical sign-off.

Reproduce the refusal of the first pair before testing the second. Only the
damaged schematic enters proposal generation. The original, injection map and
independent board are checks on that proposal, never inputs to its repair.
"""

import math
import re
from pathlib import Path

import eagle_holdout as boards
import eagle_multi as multi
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
_HANDLE = re.compile(r"[1-9A-Fa-f][0-9A-Fa-f]{0,15}")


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
    require(
        isinstance(damaged, bytes) and sha(damaged) == DAMAGE, "different damaged input"
    )
    require(type(edits) is dict and len(edits) == 6, "expected six edits")
    for i, edit in edits.items():
        require(
            type(i) is int
            and 0 <= i < 96
            and type(edit) is tuple
            and len(edit) == 3
            and all(type(value) is str for value in edit)
            and edit[0] in ("x1", "y1", "x2", "y2")
            and edit[1] != edit[2],
            "invalid wire edit",
        )
    require(list(edits) == sorted(edits), "different wire edit order")
    require(sha(sheet.patch(damaged, edits)) == INPUTS[0], "incorrect recovery")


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


def _point(v):
    return (
        type(v) is list
        and len(v) == 3
        and all(
            type(x) in (int, float) and abs(x) < 1e12 and math.isfinite(x) for x in v
        )
        and v[2] == 0
    )


def check_plans(edits, handles, plans, *, damaged):
    """Check six forward endpoints before and after binding the native floats."""
    _validate_edits(damaged, edits)
    wires = sheet.ET.fromstring(damaged).findall(
        "drawing/schematic/sheets/sheet/nets/net/segment/wire"
    )
    require(
        type(handles) is list
        and len(wires) == len(handles) == 96
        and all(type(h) is str and _HANDLE.fullmatch(h) for h in handles)
        and len({h.upper() for h in handles}) == len(handles),
        "invalid wire inventory",
    )
    require(type(plans) is list and len(plans) == 6, "expected six plans")
    for (i, (field, _, new)), plan in zip(edits.items(), plans, strict=True):
        require(
            type(plan) is dict
            and plan.keys() == {"handle", "expected", "endpoint"}
            and plan["handle"] == handles[i],
            "different plan role",
        )
        expected = plan["expected"]
        require(
            type(expected) is list
            and len(expected) == 2
            and all(map(_point, expected)),
            "invalid wire coordinates",
        )
        for side, actual in enumerate(expected, 1):
            original = sheet.xy(wires[i], str(side))
            require(
                all(abs(actual[j] - float(original[j])) <= 1e-8 for j in (0, 1)),
                "different source wire",
            )
        end = int(field[1]) - 1
        axis = "xy".index(field[0])
        target = expected[end].copy()
        target[axis] = float(new)
        label = ("start", "end")[end]
        goal = plan["endpoint"]
        require(
            type(goal) is dict
            and goal.keys() == {label}
            and _point(goal[label])
            and target != expected[end]
            and goal[label] == target,
            "different target endpoint",
        )
