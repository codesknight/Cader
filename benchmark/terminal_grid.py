"""Read-only numbered grid candidates. A cell is not a verified electrical port."""

import re
from collections import Counter, defaultdict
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


def _single_band(row, words, lines, owners, *, bare_heading=None):
    """Verify a horizontal strip whose numbers occupy one band of vertical text."""
    from terminal_strip import STRIP

    cells = row["cells"]
    if row["rotation"] != 90 or row["skipped"] or row["variable_pitch"]:
        return []
    low, neg_right, high, neg_left = cells[0]["bounds"]
    left = -neg_left
    pitch = neg_left - neg_right
    right = -cells[-1]["bounds"][1]
    tol = 1e-6
    page = owners.get(cells[0]["handle"])
    if page is None or pitch <= 0:
        return []
    heads = [w for w in words if left - pitch < w[0] < left and low < w[1] < high]
    if len(heads) != 1:
        return []
    _, _, name, heading, angle, _ = heads[0]
    if angle != 90 or owners.get(heading) != page:
        return []
    if bare_heading is None:
        if not STRIP.fullmatch(name):
            return []
    elif heading != bare_heading or not re.fullmatch("[A-Z]+", name):
        return []
    by_id = {line[4]: line for line in lines}
    wall = by_id[cells[0]["edges"][2]]
    bottom, cap = sorted((wall[1], wall[3]))
    if not (pitch < low - bottom < 5 * pitch and pitch < cap - high < 5 * pitch):
        return []
    borders = []
    for level in (bottom, cap):
        matches = [
            h
            for x, y, u, v, h, _ in lines
            if max(abs(y - level), abs(v - level)) <= tol
            and min(x, u) <= left + tol
            and max(x, u) >= right - tol
        ]
        if len(matches) != 1 or owners.get(matches[0]) != page:
            return []
        borders.extend(matches)
    result = []
    for i, cell in enumerate(cells):
        a, b, c, d = cell["bounds"]
        x0, x1 = -d, -b
        handles = [cell["handle"], *cell["edges"]]
        if (
            cell["insert"] is not None
            or any(owners.get(h) != page for h in handles)
            or int(cell["number"]) != int(cells[0]["number"]) + i
            or max(
                abs(a - low),
                abs(c - high),
                abs(x0 - left - i * pitch),
                abs(x1 - x0 - pitch),
            )
            > tol
        ):
            return []
        # A truncated run can still be consecutively numbered. Both rules
        # must cover precisely the full width of this numbered band.
        for handle in cell["edges"][:2]:
            rule = by_id[handle]
            start, end = sorted((rule[0], rule[2]))
            if max(abs(start - left), abs(end - right)) > tol:
                return []
        for handle in cell["edges"][2:]:
            line = by_id[handle]
            lo, hi = sorted((line[1], line[3]))
            if max(abs(lo - bottom), abs(hi - cap)) > tol:
                return []
        fields = [w for w in words if x0 <= w[0] <= x1 and bottom <= w[1] <= cap]
        labels = [w for w in fields if w[3] != cell["handle"]]
        if (
            not any(
                w[3] == cell["handle"] and w[2] == cell["number"] and w[4] == 90
                for w in fields
            )
            or len(labels) > 1
        ):
            return []
        annotation = None
        if labels:
            x, y, value, h, ang, _ = labels[0]
            if not (
                x0 < x < x1
                and bottom < y < low
                and ang == 90
                and owners.get(h) == page
                and re.fullmatch(r"[A-Z]+-[0-9]+-[0-9]+", value)
            ):
                return []
            annotation = dict(value=value, handle=h)
        result.append(
            dict(
                strip=name,
                terminal=cell["number"],
                heading=heading,
                number=cell["handle"],
                bounds=[x0, bottom, x1, high],
                cap=cap,
                sheet=page,
                edges=[*cell["edges"], *borders],
                annotation=annotation,
            )
        )
    return result


def single_band_ports(report, words, lines, owners):
    """Keep numeric annotations apart from resolved pin edges and local nets."""
    taken = {p["strip"] for p in report["ports"]}
    names = Counter(w[2] for w in words if w[4] == 90)
    rows = [_single_band(row, words, lines, owners) for row in report["grids"]]
    counts = Counter(row[0]["strip"] for row in rows if row)
    return [
        p
        for row in rows
        for p in row
        if p["strip"] not in taken and names[p["strip"]] == counts[p["strip"]] == 1
    ]


def coincident_rules(lines):
    """Index exact copies in either direction without selecting a write target."""
    groups = defaultdict(list)
    for x, y, u, v, h, _ in lines:
        groups[tuple(sorted(((x, y), (u, v))))].append(h)
    result = {}
    for handles in groups.values():
        if len(handles) > 1:
            options = sorted(handles)
            result.update(dict.fromkeys(options, options))
    return result


def standalone_band(report, words, lines, owners, sheet, row_label):
    """Require an exact exterior/heading pair and one complete unannotated grid."""
    label = next((p for p in words if p[3] == row_label), None)
    if (
        not label
        or row_label in owners
        or label[4]
        or not re.fullmatch("[A-Z]+", label[2])
    ):
        return []
    prefix = label[2]
    related = [
        w
        for w in words
        if w[3] != row_label and re.fullmatch(prefix + r"(?:-?[0-9]+)?", w[2])
    ]
    if (
        len(related) != 1
        or related[0][2] != prefix
        or owners.get(related[0][3]) != sheet
    ):
        return []
    grids = [
        row
        for row in report["grids"]
        if any(owners.get(c["handle"]) == sheet for c in row["cells"])
    ]
    if len(grids) != 1:
        return []
    ports = _single_band(grids[0], words, lines, owners, bare_heading=related[0][3])
    if not ports or ports[0]["terminal"] != "1" or any(p["annotation"] for p in ports):
        return []
    copies = coincident_rules(lines)
    for port in ports:
        options = [copies.get(h, [h]) for h in port.pop("edges")]
        if any(owners.get(h) != sheet for group in options for h in group):
            return []
        port["edge_options"] = options
    return ports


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
