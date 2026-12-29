"""Six forward wire edits shared by the two separately pinned double-tee controls."""

import math
import re

import walrus_sheet as sheet
from walrus_sheet import require, sha

_HANDLE = re.compile(r"[1-9A-Fa-f][0-9A-Fa-f]{0,15}")


def validate_edits(damaged, edits, *, damage_sha, source_sha, wire_count):
    require(
        type(wire_count) is int and wire_count in (36, 96), "unsupported wire count"
    )
    require(
        type(damaged) is bytes and sha(damaged) == damage_sha, "different damaged input"
    )
    require(type(edits) is dict and len(edits) == 6, "expected six edits")
    for i, edit in edits.items():
        require(
            type(i) is int
            and 0 <= i < wire_count
            and type(edit) is tuple
            and len(edit) == 3
            and all(type(value) is str for value in edit)
            and edit[0] in ("x1", "y1", "x2", "y2")
            and edit[1] != edit[2],
            "invalid wire edit",
        )
    require(list(edits) == sorted(edits), "different wire edit order")
    require(sha(sheet.patch(damaged, edits)) == source_sha, "incorrect recovery")


def _point(v):
    return (
        type(v) is list
        and len(v) == 3
        and all(
            type(x) in (int, float) and abs(x) < 1e12 and math.isfinite(x) for x in v
        )
        and v[2] == 0
    )


def check_plans(edits, handles, plans, *, damaged, damage_sha, source_sha, wire_count):
    """Check six forward endpoints before and after binding the native floats."""
    validate_edits(
        damaged,
        edits,
        damage_sha=damage_sha,
        source_sha=source_sha,
        wire_count=wire_count,
    )
    wires = sheet.ET.fromstring(damaged).findall(
        "drawing/schematic/sheets/sheet/nets/net/segment/wire"
    )
    require(
        type(handles) is list
        and len(wires) == len(handles) == wire_count
        and all(type(h) is str and _HANDLE.fullmatch(h) for h in handles)
        and len({h.upper() for h in handles}) == len(handles),
        "invalid wire inventory",
    )
    require(type(plans) is list and len(plans) == 6, "expected six plans")
    for (i, (field, _, new)), plan in zip(edits.items(), plans, strict=True):
        require(
            type(plan) is dict
            and plan.keys() == {"handle", "expected", "endpoint"}
            and type(plan["handle"]) is str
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
