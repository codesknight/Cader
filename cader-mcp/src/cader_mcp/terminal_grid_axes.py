"""Distinguish repeated building grid bubbles from electrical terminal rows.

Only the private report is reclassified. The lead solver still sees all original
rows and occupied lines, including any row that is later excluded here.
"""

import re
from math import dist

from .terminal_banks import _stems
from .terminal_geometry import norm, visible

_GRID = re.compile(r"(?:^|[-_])(?:A|S)-GRID(?:[-_]|$)|轴网")
_HEAD = re.compile(r"轴网.*标头|(?:GRID|AXIS)[-_]?(?:HEAD|BUBBLE)")


def _bubble(doc, circle, annotations):
    x, y, r, marker = circle
    eps = r * 1e-7
    layer = doc.entitydb[marker].dxf.layer
    if not _GRID.search(norm(layer)):
        return
    hits = [(e, d) for p, e in annotations if (d := dist((x, y), p)) < r]
    inserts = [e for e, d in hits if e.dxftype() == "INSERT" and d <= eps]
    labels = [e for e, _ in hits if e.dxftype() != "INSERT"]
    if len(inserts) != 1 or len(labels) != 2 or {e.dxftype() for e in labels} != {"TEXT", "MTEXT"}:
        return
    if any(e.dxf.layer != layer for e in labels):
        return
    head = inserts[0]
    block = head.block()
    if (
        not _HEAD.search(norm(head.dxf.name))
        or head.mcount != 1
        or head.attribs
        or block is None
        or block.block.dxf.flags & 12
        or len(block) != 1
    ):
        return
    inner = block[0]
    if inner.dxftype() != "CIRCLE" or not visible(doc, inner):
        return
    center = head.matrix44().transform(inner.dxf.center)
    if dist(center, (x, y, 0)) > eps or any(
        abs(abs(scale) * inner.dxf.radius - r) > eps for scale in (head.dxf.xscale, head.dxf.yscale)
    ):
        return
    return dict(
        circle=marker,
        heading=head.dxf.handle,
        definition_circle=inner.dxf.handle,
        labels=[e.dxf.handle for e in labels],
    )


def _axis(doc, contact, lines, circles, annotations):
    marker = contact["circles"][0]
    stems = contact["stems"][0]
    x, y, r, _ = circles[marker]
    tol = r * 1e-7
    segments = [lines[h] for h in stems]
    if len(set(stems)) != 2 or len({s[5] for s in segments}) != 1:
        return
    if not _GRID.search(norm(segments[0][5])):
        return
    ordered = [sorted((s[:2], s[2:4]), key=lambda p: dist(p, (x, y))) for s in segments]
    near, far = ordered[0]
    direction = 1 if far[1] > y else -1
    error = max(dist(p, q) for p, q in zip(*ordered, strict=True))
    if (
        error > tol
        or dist(near, (x, y + direction * r)) > tol
        or abs(far[0] - x) > tol
        or abs(far[1] - y) <= 30 * r
    ):
        return
    target = (x, far[1] + direction * r)
    others = [c for c in circles.values() if dist(c[:2], target) <= tol]
    if len(others) != 1 or abs(others[0][2] - r) > tol:
        return
    if set(_stems(others[0], lines.values())) != set(stems):
        return
    ends = [_bubble(doc, c, annotations) for c in (circles[marker], others[0])]
    if not all(ends) or contact["text"] not in ends[0]["labels"]:
        return
    if any(
        norm(doc.entitydb[h].plain_text()) != contact["label"] for e in ends for h in e["labels"]
    ):
        return
    return dict(
        lines=stems,
        ends=ends,
        endpoint_difference=error,
        tolerance=tol,
        reason="overlaid_building_grid",
        write_authorized=False,
    )


def _annotations(doc):
    for e in doc.modelspace().query("INSERT TEXT MTEXT ATTRIB"):
        point = e.get_placement()[1] if e.dxftype() in ("TEXT", "ATTRIB") else e.dxf.insert
        if point.z == 0 and visible(doc, e):
            yield (point.x, point.y), e


def separate_grid_axes(doc, banks, diagnosis, segments, marks):
    """Require the same head definition and far row for every column."""
    possible = [
        (i, row["contacts"])
        for i, row in enumerate(banks["rows"])
        if row["kind"] == "single" and all(len(c["stems"][0]) == 2 for c in row["contacts"])
    ]
    if not possible:
        return []
    lines = {s[4]: s for s in segments}
    circles = {m[3]: m for m in marks}
    annotations = list(_annotations(doc))
    axes = {}
    excluded = set()
    for i, contacts in possible:
        group = [_axis(doc, c, lines, circles, annotations) for c in contacts]
        if not all(group):
            continue
        heads = {e["definition_circle"] for axis in group for e in axis["ends"]}
        levels = [circles[axis["ends"][1]["circle"]][1] for axis in group]
        if len(heads) != 1 or max(levels) - min(levels) > group[0]["tolerance"]:
            continue
        excluded.add(i)
        for axis in group:
            axes[tuple(sorted(axis["lines"]))] = axis
    if excluded:
        rows = banks["rows"]
        keep = [i for i in range(len(rows)) if i not in excluded]
        new_index = {old: new for new, old in enumerate(keep)}
        banks["rows"] = [rows[i] for i in keep]
        for data, key in ((banks, "shared_transverse"), (diagnosis, "excluded")):
            data[key] = [
                {**item, "row": new_index[item["row"]]}
                for item in data[key]
                if item["row"] in new_index
            ]
    return list(axes.values())
