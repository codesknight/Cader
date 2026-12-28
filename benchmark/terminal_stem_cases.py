"""Offline multi-lead controls. The constructed topology is independent of the detector."""

import argparse
import json
from collections import Counter
from itertools import product

import ezdxf

OFFSETS = {0: (4, 0), 90: (0, 4), 180: (-4, 0), 270: (0, -4)}
CONFLICTS = {
    "tap": ((0, 5), (2, 5), "other_endpoint_inside"),
    "end": ((-2, 8), (2, 8), "stem_endpoint_inside"),
    "overlap": ((0, 4), (0, 6), "collinear_overlap"),
    "cross": ((-2, 5), (2, 5), "interior_crossing"),
    "other_layer": ((0, 5), (2, 5), "other_endpoint_inside"),
}
CASES = ("clear", "hidden", "off_plane", "near_miss", *CONFLICTS)


def construct(angle, mirror, reverse, case):
    """A nested symbol stroke ends at (-10, 8), independent of its transform."""
    doc = ezdxf.new()
    doc.layers.add("OTHER")
    space = doc.modelspace()
    for k in range(6):
        x = k * 5
        space.add_circle((x, 0), 1)
        space.add_text(str(k + 1), dxfattribs={"height": 1, "insert": (x, 0)})
        space.add_line((x, 8), (x, 1)) if reverse else space.add_line((x, 1), (x, 8))
    space.add_line((0, -8), (0, -1))
    space.add_line((-10, 8), (0, 8))
    block = doc.blocks.new("SENSOR")
    block.add_line((1, 0), (1, 1))
    group = doc.blocks.new("ASSEMBLY")
    child = group.add_blockref("SENSOR", (1, 0))
    child.add_attrib("DEVICE", "QF7", (2, 0))
    dx, dy = OFFSETS[angle]
    sign = -1 if mirror else 1
    space.add_blockref(
        "ASSEMBLY",
        (-10 - sign * dx, 8 - sign * dy),
        dxfattribs={"rotation": angle, "xscale": 2 * sign, "yscale": 2},
    )
    if case in CONFLICTS:
        a, b, _ = CONFLICTS[case]
        space.add_line(
            a, b, dxfattribs={"layer": "OTHER" if case == "other_layer" else "0"}
        )
    elif case == "hidden":
        space.add_line((0, 5), (2, 5), dxfattribs={"invisible": 1})
    elif case == "off_plane":
        space.add_line((0, 5, 1), (2, 5, 1))
    elif case == "near_miss":
        space.add_line((0.001, 5), (2, 5))
    elif case != "clear":
        raise ValueError("unknown fixture")
    return doc


def measure():
    from cader_mcp.terminal_plan import review_blockers
    from cader_mcp.terminal_review import review

    totals = Counter()
    for angle, mirror, reverse, case in product(
        OFFSETS, (False, True), (False, True), CASES
    ):
        doc = construct(angle, mirror, reverse, case)
        report = review(doc, "a" * 64, "b" * 64)
        (observation,) = report["multi_stem_paths"]
        upper = observation["paths"][0]
        clues = upper["device_clues"]
        events = report.get("stem_contacts", [])
        if case in CONFLICTS:
            totals["conflicts"] += 1
            totals["conflicts_found"] += any(
                e["relation"] == CONFLICTS[case][2]
                and e["same_layer"] == (case != "other_layer")
                for e in events
            )
            totals["clues_beyond_conflict"] += bool(clues)
        else:
            totals["clear"] += 1
            totals["clear_located"] += bool(
                not events
                and len(clues) == 1
                and clues[0]["value"] == "QF7"
                and clues[0]["kind"] == "block_line_end"
                and len(clues[0]["path"]) == 2
            )
        totals["cases"] += 1
        totals["withheld"] += bool(
            review_blockers(report, [])
            and not report["write_authorized"]
            and not observation["write_authorized"]
            and not report["candidates"]
        )
    return dict(totals)


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    scores = measure()
    print(json.dumps(scores, indent=2))
    raise SystemExit(
        0
        if (
            scores["clear_located"] == scores["clear"]
            and scores["conflicts_found"] == scores["conflicts"]
            and scores["clues_beyond_conflict"] == 0
            and scores["cases"] == scores["withheld"]
        )
        else 1
    )
