"""Read-only numbered grid candidates. A cell is not a verified electrical port."""

import re
from collections import defaultdict
from itertools import pairwise

from terminal_banks import collect

DIGITS = re.compile("[0-9]{1,5}")


def _local(x, y, q):
    return ((x, y), (y, -x), (-x, -y), (-y, x))[q]


def _axes(lines, q):
    rails, bars = [], []
    for x, y, u, v, h, *_ in lines:
        a, b = _local(x, y, q)
        c, d = _local(u, v, q)
        if abs(a - c) < 1e-6:
            rails.append((a, min(b, d), max(b, d), h))
        elif abs(b - d) < 1e-6:
            bars.append((b, min(a, c), max(a, c), h))
    return rails, bars


def _bounds(axis, at, along, limit):
    lower, upper = None, None
    for pos, start, end, handle in axis:
        if not start < along < end or abs(pos - at) > limit:
            continue
        if pos < at and (lower is None or pos > lower[0]):
            lower = (pos, handle)
        if pos > at and (upper is None or pos < upper[0]):
            upper = (pos, handle)
    return lower, upper


def _cells(labels, rails, bars):
    for x, y, item in labels:
        value = item["value"]
        if not DIGITS.fullmatch(value):
            continue
        h = item["height"]
        left, right = _bounds(rails, x, y, 6 * h)
        if not left or not right or not 1.1 * h < right[0] - left[0] < 7 * h:
            continue
        low, high = _bounds(bars, y, x, 3 * h)
        if not low or not high or not 1.05 * h < high[0] - low[0] < 4 * h:
            continue
        a, b = left[0], right[0]
        if sum(a < u < b and low[0] < v < high[0] for u, v, _ in labels) != 1:
            continue
        adjacent = []
        for u, v, t in labels:
            if not (low[0] < v < high[0] and abs(u - x) < 14 * h):
                continue
            s = t["value"]
            if (
                re.fullmatch(r"[A-Z0-9.:\-/]+", s)
                and re.search("[A-Z]", s)
                and re.search("[0-9]", s)
            ):
                adjacent.append(
                    dict(side="left" if u < a else "right", value=s, handle=t["handle"])
                )
        yield (
            (a, b),
            dict(
                number=value,
                handle=item["handle"],
                insert=item["insert"],
                bounds=[a, low[0], b, high[0]],
                edges=[k[1] for k in (left, right, low, high)],
                adjacent=adjacent,
            ),
        )


def _runs(cells):
    run = []
    direction = 0
    for cell in sorted(cells, key=lambda t: -t["bounds"][1]):
        if run:
            last = run[-1]
            bottom, top = last["bounds"][1::2]
            gap = bottom - cell["bounds"][3]
            step = int(cell["number"]) - int(last["number"])
            if (
                not 1 <= abs(step) <= 4
                or step * direction < 0
                or gap < -1e-6
                or gap > 4 * (top - bottom)
            ):
                yield run
                run = []
                direction = 0
            else:
                direction = step
        run.append(cell)
    yield run


def inspect_grids(doc, lines, normalize):
    labels, _ = collect(doc, normalize, grid=True)
    views = defaultdict(list)
    for item in labels:
        q = item["quarter"]
        views[q].append((*_local(item["x"], item["y"], q), item))
    result = []
    for q, view in sorted(views.items()):
        columns = defaultdict(list)
        for key, cell in _cells(view, *_axes(lines, q)):
            columns[tuple(round(z, 6) for z in key)].append(cell)
        for cells in columns.values():
            for run in _runs(cells):
                if len(run) < 4:
                    continue
                steps = [
                    abs(int(a["number"]) - int(b["number"])) for a, b in pairwise(run)
                ]
                pitches = [
                    round(a["bounds"][1] - b["bounds"][1], 5) for a, b in pairwise(run)
                ]
                result.append(
                    dict(
                        rotation=q * 90,
                        skipped=sum(k - 1 for k in steps),
                        variable_pitch=max(pitches) > 1.1 * min(pitches),
                        cells=run,
                    )
                )
    return result


def aligned_references(row):
    """Keep only unambiguous, repeated side evidence for a review queue."""
    for side in ("left", "right"):
        hits = []
        for cell in row["cells"]:
            labels = [a for a in cell["adjacent"] if a["side"] == side]
            if len(labels) == 1:
                hits.append(
                    dict(cell=cell["handle"], number=cell["number"], **labels[0])
                )
        if len({h["value"] for h in hits}) >= 3:
            yield from hits


def cross_references(sheets):
    """Index repeated labels in one scope. These are not conductor joins."""
    labels = defaultdict(list)
    for digest, rows in sheets.items():
        for i, row in enumerate(rows):
            for cell in row["cells"]:
                for a in cell["adjacent"]:
                    labels[a["value"]].append((digest, i, cell["handle"], a["handle"]))
    eligible = set()
    for digest, rows in sheets.items():
        for i, row in enumerate(rows):
            for h in aligned_references(row):
                eligible.add((digest, i, h["cell"], h["handle"]))
    pairs = defaultdict(list)
    for label, occurrences in sorted(labels.items()):
        if len(occurrences) != 2 or not eligible.issuperset(occurrences):
            continue
        a, b = sorted(occurrences)
        if a[0] != b[0]:
            pairs[a[:2], b[:2]].append(dict(label=label, source=a, target=b))
    return [
        group
        for group in pairs.values()
        if len(group) >= 3
        and all(
            len({p[k][2] for p in group}) == len(group) for k in ("source", "target")
        )
    ]
