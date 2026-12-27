"""Compare an observed drawing index to title blocks without inferring wiring.

The supported flat index has numbered slots, a self entry, and three
intermediate columns between drawing number and remarks, including 张数.
Directory order and panel placement yield candidates only, never approval.
"""

import re
from collections import defaultdict
from itertools import pairwise

from terminal_banks import visible
from terminal_strip import primitives
from terminal_titles import CODE


def _grid(words, lines):
    labels = [w for w in words if w[2] == "图纸名称" and w[4] == 0]
    if len(labels) != 1:
        return None
    x, y, _, _, _, unit = labels[0]
    headers = []
    for label in ("序号", "图纸名称", "图号", "张数"):
        hits = [w for w in words if w[2] == label and abs(w[1] - y) < unit]
        if len(hits) != 1 or hits[0][4]:
            return None
        headers.append(hits[0])
    first, _, code, count = [w[0] for w in headers]
    if not first < x < code < count:
        return None
    # Five data dividers plus the split between the two unused columns.
    walls = sorted(
        (a, min(v, w), h)
        for a, v, b, w, h, _ in lines
        if first < a < count + 8 * unit
        and abs(b - a) < 1e-6 * unit
        and min(v, w) < y - 5 * unit
        and max(v, w) > y
    )
    if len(walls) != 6:
        return None
    xs = [p[0] for p in walls]
    if not (xs[0] < x < xs[1] < code < xs[2] and xs[4] < count < xs[5]):
        return None
    bottom = walls[0][1]
    if (
        any(
            abs(v - bottom) > 0.01 * unit for j, (_, v, _) in enumerate(walls) if j != 1
        )
        or walls[1][1] > bottom + 0.01 * unit
    ):
        return None
    rules = defaultdict(list)
    for a, v, b, w, h, _ in lines:
        if (
            abs(v - w) < 1e-6 * unit
            and bottom - 0.01 * unit <= v < y
            and min(a, b) < first
            and max(a, b) > xs[-1]
        ):
            rules[v].append((min(a, b), max(a, b), h))
    # Retain every handle of coincident rulings. A second geometry, even
    # at the same level, cannot silently determine a column boundary.
    levels = sorted(rules, reverse=True)
    if len(levels) < 3 or abs(levels[-1] - bottom) > 0.01 * unit:
        return None
    left, right, _ = rules[levels[0]][0]
    pitch = levels[0] - levels[1]
    if (
        not 1.5 * unit < pitch < 3 * unit
        or not left < first < xs[0]
        or not levels[0] + pitch < min(w[1] for w in headers)
        or any(abs(a - b - pitch) > 0.01 * pitch for a, b in pairwise(levels))
        or any((a, b) != (left, right) for row in rules.values() for a, b, _ in row)
    ):
        return None
    evidence = dict(
        headers=[w[3] for w in headers],
        walls=[h for _, _, h in walls],
        separators=[sorted(r[2] for r in rules[y0]) for y0 in levels],
    )
    return [left, *xs], [levels[0] + pitch, *levels], evidence


def _index(doc):
    words, lines, _ = primitives(doc)
    grid = _grid(words, lines)
    if grid is None:
        return None
    xs, ys, evidence = grid

    def inside(x, y):
        return xs[0] <= x <= xs[-1] and ys[-1] <= y <= ys[0]

    if any(
        inside(e.dxf.insert.x, e.dxf.insert.y) and visible(doc, e)
        for e in doc.modelspace().query("INSERT MTEXT")
    ):
        return None
    cells = defaultdict(list)
    for x, y, s, h, angle, _ in words:
        if not inside(x, y):
            continue
        if angle or x in xs or y in ys:
            return None
        c = sum(x > u for u in xs) - 1
        r = sum(y < v for v in ys) - 1
        cells[r, c].append((s, h))
    result = {}
    prefix = None
    empty = False
    for j in range(len(ys) - 1):
        seq = cells[j, 0]
        if len(seq) != 1 or seq[0][0] != str(j + 1):
            return None
        values = [cells[j, c] for c in (1, 2, 5)]
        if not any(values):
            empty = True
            continue
        if empty or any(len(v) != 1 for v in values):
            return None
        (title, th), (code, ch), (n, nh) = [v[0] for v in values]
        handles = [seq[0][1], th, ch, nh]
        if j == 0:
            parts = code.rsplit("-", 1)
            if (
                title != "图纸目录"
                or n != "1"
                or len(parts) != 2
                or not re.fullmatch("[A-Z]", parts[1])
            ):
                return None
            prefix = parts[0]
            evidence["directory"] = handles
            continue
        match = CODE.fullmatch(code)
        if (
            not match
            or match[1] != prefix
            or int(match[3]) != j
            or not re.fullmatch("[1-9][0-9]{0,3}", n)
        ):
            return None
        result[code] = dict(name=title, count=int(n), handles=handles)
    return (result, evidence) if result else None


def _ordered(frames):
    """Disallow partial rows, overlaps, or coincident frames as reading order."""
    rows = []
    for h in sorted(frames, key=lambda k: -frames[k]["outer"][1]):
        y = frames[h]["outer"][1]
        if not rows or rows[-1][0] - y > 0.01:
            if rows and frames[h]["outer"][3] >= min(
                frames[k]["outer"][1] for k in rows[-1][1]
            ):
                return None
            rows.append((y, []))
        rows[-1][1].append(h)
    result = []
    for j, (_, row) in enumerate(rows):
        row.sort(key=lambda k: frames[k]["outer"][0])
        if any(
            frames[a]["outer"][2] >= frames[b]["outer"][0] for a, b in pairwise(row)
        ):
            return None
        result.extend((k, j) for k in row)
    return result


def _groups(layout, anchors):
    frames = layout["frames"]
    if (
        set(layout["issues"]) - {"outside"}
        or not anchors.keys() <= frames.keys()
        or any(not f["entities"] for f in frames.values())
    ):
        return []
    order = _ordered(frames)
    if not order or None in anchors:
        return []
    groups = []
    pending = []
    last = None
    for h, row in order:
        pending.append((h, row))
        if h not in anchors:
            continue
        number, entry = anchors[h]
        if (last is not None and number != last + 1) or entry["count"] != len(pending):
            return []
        groups.append(
            dict(
                title_sheet=h,
                sheets=[k for k, _ in pending],
                cross_row=pending[0][1] != row,
                directory=entry["handles"],
            )
        )
        pending = []
        last = number
    return [] if pending else groups


def _locations(files, layouts, cables):
    """Reference existing graph entries by position, retaining file-local scope.

    Only the schedule and wiring files have registered panels in this profile.
    The separate layout code must never inherit a page from either drawing.
    """
    sheets = {
        role: {h: g["title_sheet"] for g in files[role]["groups"] for h in g["sheets"]}
        for role in ("schedule", "wiring")
    }

    def owner(role, handles):
        pages = {layouts[role]["owners"].get(h) for h in handles}
        if len(pages) != 1 or None in pages:
            return None
        page = next(iter(pages))
        if page not in sheets[role]:
            return None
        return dict(sheet=page, title_sheet=sheets[role][page])

    results = []
    for j, cable in enumerate(cables):
        e = cable["evidence"]
        schedule = owner(
            "schedule", [h for cell in e["schedule"].values() for h in cell]
        )
        wiring = owner("wiring", e["wiring"])
        if not schedule or not wiring:
            continue
        positions = []
        for k, port in enumerate(cable["terminals"]):
            path = port["path"]
            if (
                len(path) != 5
                or path[-1] != e["wiring"][0]
                or owner("wiring", path) != wiring
            ):
                continue
            pin = port["pin"]
            target = None
            if pin:
                ref = pin["evidence"]
                if (
                    len(ref) >= 6
                    and pin["local"] == port["local"]
                    and ref[1] == path[0]
                    and owner("wiring", ref[:-3]) == wiring
                ):
                    target = owner("wiring", ref[-3:])
                    if target == wiring:
                        target = None
            positions.append(dict(terminal=k, pin=target))
        results.append(
            dict(cable=j, schedule=schedule, wiring=wiring, positions=positions)
        )
    return results


def review(doc, layouts, records, consistent, cables=()):
    """Compare complete title keys. Never expose project texts in the report."""
    index = _index(doc)
    result = dict(
        recognized=index is not None,
        titles_match=False,
        files={},
        locations=[],
        candidate_groups_only=True,
        signoff_verified=False,
        write_authorized=False,
    )
    if index is None:
        return result
    entries, evidence = index
    result.update(evidence=evidence, listed=len(entries))
    pending = {}
    for role, rows in records.items():
        checks = []
        anchors = {}
        for r in rows:
            item = entries.get(r["values"][3, 1])
            e = r["evidence"]
            exact = item is not None and r["values"][1, 0] == item["name"]
            checks.append(
                dict(
                    code=e["code"],
                    title=e["title"],
                    sheet=e["sheet"],
                    directory=item["handles"] if item else None,
                    count=item["count"] if item else None,
                    title_matches=exact,
                )
            )
            if exact:
                anchors[e["sheet"]] = (r["sequence"], item)
        result["files"][role] = dict(checks=checks, groups=[])
        pending[role] = anchors
    if consistent and all(
        rows and len(rows) == len(pending[k]) for k, rows in records.items()
    ):
        result["titles_match"] = True
        for role, anchors in pending.items():
            result["files"][role]["groups"] = _groups(layouts[role], anchors)
        result["locations"] = _locations(result["files"], layouts, cables)
    return result
