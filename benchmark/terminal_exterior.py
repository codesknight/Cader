"""Read-only diagnostics for objects outside registered A3 sheets.

A geometric pattern never establishes purpose, permission to delete or
electrical connectivity. Distances refer to model bounds, not ink widths.
"""

from collections import Counter, defaultdict
from math import hypot, isfinite

from ezdxf import bbox
from ezdxf.lldxf.tagwriter import TagCollector
from terminal_frame import guarded_window

EPS = 1e-6


def _gap(a, b):
    return hypot(max(a[0] - b[2], b[0] - a[2], 0), max(a[1] - b[3], b[1] - a[3], 0))


def _tags(e):
    writer = TagCollector(dxfversion=e.doc.dxfversion, optional=False)
    e.export_dxf(writer)
    return tuple(writer.tags)


def _record(e):
    """Compare the entity and direct block contents privately, including text."""
    if e.dxftype() in {"TEXT", "MTEXT", "LINE", "CIRCLE", "LWPOLYLINE"}:
        return _tags(e)
    if e.dxftype() != "INSERT":
        return None
    definition = e.block()
    if (
        not definition
        or definition.block.is_xref
        or e.mcount != 1
        or e.attribs
        or any(
            v.dxftype() not in {"LINE", "LWPOLYLINE", "TEXT", "MTEXT", "CIRCLE"}
            for v in definition
        )
    ):
        return None
    return (
        _tags(e),
        tuple(definition.block.dxf.base_point),
        tuple(_tags(v) for v in definition),
    )


def _aligned_labels(doc, boxes, windows):
    """Large unique text aligned with one horizontal row to the left of all sheets."""
    if not windows:
        return []
    left = min(b[0] for b in windows.values())
    groups = defaultdict(list)
    for key, box in boxes.items():
        e = doc.entitydb[key]
        if (
            e.dxftype() != "TEXT"
            or e.dxf.rotation % 360
            or box[2] >= left
            or not e.dxf.text.strip()
            or not 0.4 * 297 < box[3] - box[1] < 0.95 * 297
        ):
            continue
        sheets = tuple(
            sorted(k for k, w in windows.items() if w[1] < box[3] and w[3] > box[1])
        )
        if not sheets or min(windows[k][0] for k in sheets) - box[2] > 420:
            continue
        if (
            max(windows[k][1] for k in sheets) - min(windows[k][1] for k in sheets)
            > 0.01
        ):
            continue
        groups[sheets].append(key)
    if len(groups) < 2 or any(len(v) != 1 for v in groups.values()):
        return []
    labels = [doc.entitydb[v[0]] for v in groups.values()]
    heights = [e.dxf.height for e in labels]
    positions = [e.dxf.insert.x for e in labels]
    if (
        len({e.dxf.text.strip() for e in labels}) != len(labels)
        or max(heights) - min(heights) > EPS
        or max(positions) - min(positions) > 0.25 * min(heights)
    ):
        return []
    return [dict(handle=v[0], sheets=list(s)) for s, v in sorted(groups.items())]


def _outline(group, boxes, windows):
    """Four sides with three endpoint joins and one interior crossing."""
    horizontal = sorted(boxes[k] for k in group if boxes[k][1] == boxes[k][3])
    vertical = sorted(boxes[k] for k in group if boxes[k][0] == boxes[k][2])
    if len(horizontal) != 2 or len(vertical) != 2:
        return None
    left, right = sorted(b[0] for b in vertical)
    low, high = sorted(b[1] for b in horizontal)
    if min(right - left, high - low) <= EPS:
        return None
    tails = []
    for x, y, u, _ in horizontal:
        for a, b, _, v in vertical:
            if not (x <= a <= u and b <= y <= v):
                return None
            dx, dy = min(a - x, u - a), min(y - b, v - y)
            if dx == dy == 0:
                continue
            if min(dx, dy) <= EPS:
                return None
            tails.append([dx, dy])
    if len(tails) != 1:
        return None
    inside = [
        k
        for k, (x, y, u, v) in windows.items()
        if left < x and u < right and low < y and v < high
    ]
    if len(inside) != 1:
        return None
    return dict(handles=sorted(group), sheet=inside[0], overruns=tails[0])


def _outlines(doc, boxes, windows):
    # Grow components by exact endpoints, then veto contact with any other
    # outside LINE. Avoid constructing an all-pairs graph for crowded views.
    lines = [h for h in boxes if doc.entitydb[h].dxftype() == "LINE"]
    incident = defaultdict(list)
    for h in lines:
        line = doc.entitydb[h]
        for tip in (line.dxf.start, line.dxf.end):
            incident[tuple(tip)].append(h)
    remaining = set(lines)
    result = []
    while remaining:
        todo = [next(iter(remaining))]
        group = set()
        while todo:
            h = todo.pop()
            if h in remaining:
                remaining.remove(h)
                group.add(h)
                line = doc.entitydb[h]
                for tip in (line.dxf.start, line.dxf.end):
                    todo.extend(incident.pop(tuple(tip), []))
        if len(group) != 4:
            continue
        entities = [doc.entitydb[h] for h in group]
        if len({e.dxf.layer for e in entities}) != 1 or any(
            e.dxf.start.z != 0 or e.dxf.end.z != 0 or e.dxf.start == e.dxf.end
            for e in entities
        ):
            continue
        match = _outline(group, boxes, windows)
        if match and not any(
            _gap(boxes[h], boxes[other]) <= EPS
            for other in lines
            if other not in group
            for h in group
        ):
            result.append(match)
    return sorted(result, key=lambda r: (r["sheet"], r["handles"]))


def inspect_exterior(doc, layout):
    frames = layout["frames"]
    windows = {k: v["outer"] for k, v in frames.items()}
    guards = {k: guarded_window(v) for k, v in frames.items()}
    boxes = {}
    unsupported = []
    for h in layout["issues"].get("outside", []):
        b = bbox.extents([doc.entitydb[h]], fast=False)
        if not b.has_data or not all(map(isfinite, (*b.extmin, *b.extmax))):
            unsupported.append(h)
            continue
        boxes[h] = (b.extmin.x, b.extmin.y, b.extmax.x, b.extmax.y)
    objects = {}
    for h, box in boxes.items():
        e = doc.entitydb[h]
        objects[h] = dict(
            type=e.dxftype(),
            exact_gap=min((_gap(box, w) for w in windows.values()), default=None),
            guarded_gap=min((_gap(box, w) for w in guards.values()), default=None),
        )
        if e.dxftype() == "INSERT" and e.block() is not None:
            objects[h]["children"] = dict(Counter(v.dxftype() for v in e.block()))
    contacts = {}
    for mode, regions in (("exact", windows), ("guarded", guards)):
        contacts[mode] = {
            k: sorted(
                h
                for h, b in (*boxes.items(), *windows.items())
                if h != k and _gap(b, area) <= EPS
            )
            for k, area in regions.items()
        }
    return dict(
        objects=objects,
        unbounded=unsupported,
        contacts=contacts,
        row_labels=_aligned_labels(doc, boxes, windows),
        outlines=_outlines(doc, boxes, windows),
    )


def compare_exterior(models, layouts):
    """Review both readbacks. No object is reclassified as safe to discard."""
    reports = [inspect_exterior(d, t) for d, t in zip(models, layouts, strict=True)]
    a, b = reports
    ids = set(a["objects"]) | set(b["objects"])
    changed = []
    unverified = []
    for h in sorted(ids):
        records = [
            _record(d.entitydb[h])
            for d, view in zip(models, reports, strict=True)
            if h in view["objects"]
        ]
        if None in records:
            unverified.append(h)
        if len(records) != 2 or (None not in records and records[0] != records[1]):
            changed.append(h)
    return dict(
        views=reports,
        changed=changed,
        unverified=unverified,
        same_exterior=not changed and not unverified and not a["unbounded"] and a == b,
        write_authorized=False,
    )
