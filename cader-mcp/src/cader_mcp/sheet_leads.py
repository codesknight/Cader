"""Recover the centreline at a device crop boundary before writing the new drawing."""

from collections import Counter, defaultdict

import numpy as np


def terminal_ends(record, body):
    """A traced port is usable only when one open block path actually ends there."""
    ends = defaultdict(int)
    for points, closed, _ in body:
        if not closed:
            for p in (points[0], points[-1]):
                ends[tuple(p)] += 1
    return [p for p in record["ports"] if ends[tuple(p["start"])] == 1]


def _eligible(port, anchor, near, far, axis, pen):
    """Only an external straight fragment retracting in the direction of a measured run."""
    end = port["end"]
    cross = 1 - axis
    if end[cross] != anchor[cross]:
        return False
    direction = 1 if end[axis] > anchor[axis] else -1
    distance = (near[axis] - anchor[axis]) * direction
    reach = (far[axis] - anchor[axis]) * direction
    limit = abs(end[axis] - anchor[axis])
    # A path may continue straight through an unmarked crossing. Only extend
    # the existing axis in that case. Never move the crossing itself.
    through = near[cross] == far[cross] == anchor[cross] and port.get("stop") == "branch"
    return (
        1 <= distance <= min(4, pen if near[cross] == anchor[cross] else (pen + 1) // 2)
        and abs(near[cross] - anchor[cross]) <= 1
        and (far[cross] == anchor[cross] or port.get("stop") == "peer")
        and min(limit, reach) >= 14
        and (reach <= limit or through)
    )


def align_leads(ink, residual, paths, terminals):
    """Return aligned copies and evidence. Do not extend across a blank or another crop."""
    # The spatial index is limited to the immediate neighbourhood of measured terminals.
    lookup = defaultdict(list)
    for port in terminals:
        x, y = port["start"]
        lookup[x // 8, y // 8].append(port)
    if not lookup:
        return paths, []
    contacts = defaultdict(list)
    choices = Counter()
    for index, (_, points, _, _) in enumerate(paths):
        for side, q in enumerate((points[0], points[-1])):
            u, v = int(q[0]) // 8, int(q[1]) // 8
            for i in range(u - 1, u + 2):
                for j in range(v - 1, v + 2):
                    for port in lookup.get((i, j), ()):
                        x, y = port["start"]
                        if max(abs(q[0] - x), abs(q[1] - y)) <= 4:
                            contacts[x, y].append((index, side, port))
                            choices[index, side] += 1
    edits = defaultdict(dict)
    for anchor, hits in contacts.items():
        if len(hits) != 1:
            continue
        index, side, port = hits[0]
        layer, points, closed, pen = paths[index]
        if (
            choices[index, side] != 1
            or layer not in ("LINES", "OUTLINES")
            or closed
            or len(points) != 2
            or not 1 <= pen <= 7
            or not np.array_equal(points, np.rint(points))
        ):
            continue
        near, far = points[side].astype(int), points[1 - side].astype(int)
        axis = int(port["start"][0] == port["end"][0])
        if not _eligible(port, anchor, near, far, axis, pen):
            continue
        lo, hi = sorted((anchor[axis], far[axis]))
        c = anchor[1 - axis]
        source, rest = (ink.T, residual.T) if axis else (ink, residual)
        if not source[c, lo : hi + 1].all() or not rest[c, lo + 1 : hi].all():
            continue
        edits[index][side] = (anchor, port)
    result = list(paths)
    evidence = []
    for index, updates in edits.items():
        layer, points, closed, pen = paths[index]
        new = points.copy()
        for side, (anchor, port) in updates.items():
            # A far endpoint off the measured axis may itself be retracted.
            # Move it only with a second, mutually observed terminal on this wire.
            cross = int(port["start"][0] != port["end"][0])
            if points[1 - side][cross] != anchor[cross]:
                other = updates.get(1 - side)
                if (
                    other is None
                    or other[1].get("stop") != "peer"
                    or other[1]["end"] != port["start"]
                    or other[1]["start"] != port["end"]
                ):
                    continue
            new[side] = anchor
        if np.array_equal(points, new) or not np.any(new[0] == new[1]):
            continue
        result[index] = (layer, new, closed, pen)
        evidence.append(dict(kind="lead_alignment", before=points.tolist(), path=new.tolist()))
    return result, evidence


def verify_alignment(model, evidence):
    """Both centrelines must reach the same coordinate after reopening, regardless of pen width."""
    if not evidence:
        return 0
    segments = set()
    symbols = set()
    for entity in model:
        if entity.dxftype() == "INSERT":
            for member in entity.virtual_entities():
                if member.dxftype() == "LWPOLYLINE" and not member.closed:
                    for x, y in (member[0][:2], member[-1][:2]):
                        symbols.add((x, -y))
        elif (
            entity.dxftype() == "LWPOLYLINE"
            and entity.dxf.layer in ("LINES", "OUTLINES")
            and not entity.closed
            and len(entity) == 2
        ):
            segments.add(tuple((x, -y) for x, y in entity.get_points("xy")))
    verified = 0
    for change in evidence:
        ends = tuple(map(tuple, change["path"]))
        if ends not in segments:
            raise ValueError("aligned wire missing on readback")
        for before, after in zip(change["before"], ends, strict=True):
            if tuple(before) != after:
                if after not in symbols:
                    raise ValueError("aligned block terminal missing on readback")
                verified += 1
    return verified
