"""Read-only evidence from ruled terminal schedules and ground-bar details.

No implicit connection, physical core number or numbered port is created.
Local XY projection accepts only roundoff near the world plane.
"""

from collections import defaultdict
from itertools import pairwise
from math import dist

from terminal_banks import visible
from terminal_strip import norm


def _local(doc, origin, height):
    labels, lines, holes = [], [], []

    def xy(p):
        return tuple(round((p[i] - origin[i]) / height, 6) for i in range(2))

    for e in doc.modelspace().query("TEXT MTEXT CIRCLE LINE"):
        d = e.dxf
        kind = e.dxftype()
        if kind == "LINE":
            p = d.start
        elif kind == "CIRCLE":
            p = d.center
        else:
            p = e.get_placement()[1] if kind == "TEXT" else d.insert
        if (
            abs(p.z) > 1e-8
            or max(abs(p[i] - origin[i]) for i in range(2)) > 100 * height
            or not visible(doc, e)
        ):
            continue
        pt = xy(p)
        if kind == "LINE":
            if abs(d.end.z) <= 1e-8:
                lines.append((*sorted((pt, xy(d.end))), d.handle))
        elif kind == "CIRCLE":
            holes.append((*pt, d.radius / height, d.handle))
        else:
            labels.append((*pt, norm(e.plain_text()), d.handle))
    return labels, lines, holes


def _schedule(labels, lines, header):
    walls = defaultdict(list)
    for (x, y), (u, v), h in lines:
        if x == u and y < 0 < v:
            walls[y, v].append((x, h))
    for (bottom, top), axes in walls.items():
        axes.sort()
        for i in range(len(axes) - 4):
            subset = axes[i : i + 5]
            xs = [x for x, _ in subset]
            if not xs[2] < 0 < xs[3] or any(
                xs.count(x) != 1 or sum(a == x for a, _ in axes) != 1 for x in xs
            ):
                continue
            rules = sorted(
                (
                    (y, h)
                    for (x, y), (u, v), h in lines
                    if x == xs[0] and u == xs[-1] and y == v and bottom <= y <= top
                ),
                reverse=True,
            )
            ys = [y for y, _ in rules]
            if len(ys) < 3 or ys[0] != top or ys[-1] != bottom or ys[1] >= 0:
                continue
            pitch = (top - bottom) / (len(ys) - 1)
            if any(abs(a - b - pitch) > pitch * 0.01 for a, b in pairwise(ys)):
                continue
            cells = {}
            for x, y, text, h in labels:
                if not (xs[0] <= x <= xs[-1] and bottom <= y <= top):
                    continue
                index = (sum(y < t for t in ys) - 1, sum(x > t for t in xs) - 1)
                if x in xs or y in ys or index in cells:
                    break
                cells[index] = (text, h)
            else:
                if [cells.get((0, col), (None,))[0] for col in range(4)] != [
                    "外接",
                    "线号",
                    "端子号",
                    "内接",
                ] or cells[0, 2][1] != header:
                    continue
                rows = []
                for j in range(1, len(ys) - 1):
                    wire, wh = cells.get((j, 1), ("", None))
                    number, nh = cells.get((j, 2), ("", None))
                    if not (number.isascii() and number.isdigit() and wire):
                        break
                    rows.append(
                        dict(terminal=number, wire_label=wire, evidence=[nh, wh])
                    )
                else:
                    if len({row["terminal"] for row in rows}) == len(rows):
                        yield dict(
                            header=header,
                            grid=[h for _, h in subset + rules],
                            rows=rows,
                        )


def _ground(lines, holes, header):
    # Follow the underline and leader to one circle on a closed bar.
    base = [
        (b, h)
        for a, b, h in lines
        if -1 < a[1] < 0 and b[1] == a[1] and -1 < a[0] < 1 and b[0] > 1
    ]
    if len(base) != 1:
        return
    knee, underline = base[0]
    leaders = [(b, h) for a, b, h in lines if a == knee and b[1] > 0]
    if len(leaders) != 1:
        return
    tip, leader = leaders[0]
    hits = [p for p in holes if p[2] > 0 and dist(tip, p[:2]) <= 1.05 * p[2]]
    if len(hits) != 1:
        return
    x, y, r, target = hits[0]
    sides = defaultdict(list)
    for a, b, h in lines:
        sides[a, b].append(h)
    for (left, low), (right, v), _ in lines:
        if not (low == v and left < x < right and low < y):
            continue
        for (a, top), (b, t), _ in lines:
            if not (a == left and b == right and top == t and top > y):
                continue
            frame = [
                ((left, low), (right, low)),
                ((left, top), (right, top)),
                ((left, low), (left, top)),
                ((right, low), (right, top)),
            ]
            if not all(len(sides[k]) == 1 for k in frame):
                continue
            row = sorted(
                p for p in holes if left <= p[0] <= right and low <= p[1] <= top
            )
            if len(row) < 3 or any(
                abs(c - y) > r * 0.01
                or abs(rad - r) > r * 0.01
                or min(u - left, right - u, c - low, top - c) <= rad
                for u, c, rad, _ in row
            ):
                continue
            gaps = [q[0] - p[0] for p, q in pairwise(row)]
            if min(gaps) > 2 * r and max(gaps) <= 1.25 * min(gaps):
                yield dict(
                    label=header,
                    leader=[underline, leader],
                    target=target,
                    frame=[sides[k][0] for k in frame],
                    holes=[p[3] for p in row],
                )


def inspect_details(doc):
    result = dict(
        tables=[],
        ground_bars=[],
        unresolved=[],
        signoff_verified=False,
        write_authorized=False,
    )
    for e in doc.modelspace().query("TEXT MTEXT"):
        text = norm(e.plain_text())
        if text not in {"端子号", "接地端子"} or not visible(doc, e):
            continue
        if e.dxftype() == "TEXT":
            pos, height, angle = e.get_placement()[1], e.dxf.height, e.dxf.rotation
        else:
            pos, height, angle = e.dxf.insert, e.dxf.char_height, e.get_rotation()
        if height <= 0 or abs(pos.z) > 1e-8 or abs((angle + 180) % 360 - 180) > 1:
            continue
        labels, lines, holes = _local(doc, pos, height)
        key = e.dxf.handle
        if text == "端子号":
            group, found = "tables", list(_schedule(labels, lines, key))
        else:
            group, found = "ground_bars", list(_ground(lines, holes, key))
        if len(found) == 1:
            result[group].append(found[0])
        else:
            result["unresolved"].append(key)
    return result
