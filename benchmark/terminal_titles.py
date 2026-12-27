"""Read-only cross-file checks of one flattened three-row drawing title grid.

Only normalized TEXT content is compared. A matching project designation
does not establish revision, completeness, signature or electrical truth.
"""

import re
from collections import Counter, defaultdict

from terminal_banks import visible
from terminal_frame import inspect_model_sheets
from terminal_strip import primitives

CODE = re.compile(r"([\u4e00-\u9fff]([A-Z]+[0-9]+)[A-Z]+)-([0-9]{1,6})")
PROJECT = re.compile(r".+\(([A-Z]+[0-9]+)\)")


def _grid(anchor, lines):
    """Locate separators enclosing 图号, then check all four column dividers."""
    x, y, _, _, _, height = anchor
    rules = sorted(
        (v, min(a, b), max(a, b), h)
        for a, v, b, w, h, _ in lines
        if abs(w - v) < 1e-6
        and min(a, b) < x < max(a, b)
        and abs(v - y) < 2.2 * height
        and 15 * height < abs(a - b) < 35 * height
    )
    if len(rules) != 2:
        return None
    (low, left, right, h1), (high, a, b, h2) = rules
    unit = (right - left) / 110
    if (
        not low < y < high
        or max(abs(a - left), abs(b - right)) > 0.01 * unit
        or not 9.9 < (high - low) / unit < 10.8
    ):
        return None
    walls = sorted(
        ((a - left) / unit, min(v, w), max(v, w), h)
        for a, v, b, w, h, _ in lines
        if abs(a - b) < 1e-6
        and min(v, w) < low < high < max(v, w)
        and -0.01 <= (a - left) / unit < 109.99
    )
    if len(walls) != 4:
        return None
    bottom, top = walls[0][1:3]
    if not (10.5 < (low - bottom) / unit < 11.1 and 10.5 < (top - high) / unit < 11.1):
        return None
    for (pos, start, end, _), offset in zip(walls, (0, 21.5, 80, 90), strict=True):
        if (
            abs(pos - offset) > (0.51 if offset == 21.5 else 0.01)
            or max(abs(start - bottom), abs(end - top)) > 0.01 * unit
        ):
            return None
    return (
        [left + pos * unit for pos, *_ in walls] + [right],
        [bottom, low, high, top],
        [h1, h2, *(wall[-1] for wall in walls)],
    )


def _read(anchor, words, grid, blockers):
    xs, ys, rules = grid
    cells = defaultdict(list)
    for x, y in blockers:
        if xs[0] <= x <= xs[-1] and ys[0] <= y <= ys[-1]:
            return None
    for x, y, text, h, angle, _ in words:
        if not (xs[0] <= x <= xs[-1] and ys[0] <= y <= ys[-1]):
            continue
        if angle or x in xs or y in ys:
            return None
        cells[sum(x > a for a in xs) - 1, sum(y > b for b in ys) - 1].append(
            (x, text, h)
        )
    titles = sorted(cells[0, 0])
    if [s for _, s, _ in titles] not in (["图名"], ["图", "名"]):
        return None
    for i in range(4):
        for j in range(3):
            if (i, j) == (0, 0):
                continue
            n = len(cells[i, j])
            if n > 1 or (not n and (i, j) not in {(1, 2), (3, 0)}):
                return None
    values = {k: v[0][1] for k, v in cells.items() if v}
    if (
        any(
            values[k] != s
            for k, s in {
                (0, 2): "工程名称",
                (0, 1): "工程项目",
                (2, 0): "日期",
                (2, 1): "图号",
            }.items()
        )
        or cells[2, 1][0][2] != anchor[3]
    ):
        return None
    code = CODE.fullmatch(values[3, 1])
    project = PROJECT.fullmatch(values[1, 1])
    if not code or not project or project[1] != code[2]:
        return None
    handles = [h for k, v in sorted(cells.items()) for _, _, h in sorted(v)]
    return dict(
        evidence=dict(
            anchor=anchor[3],
            code=cells[3, 1][0][2],
            project=cells[1, 1][0][2],
            title=cells[1, 0][0][2],
            rules=rules,
            fields=handles,
            date_text=bool(cells[3, 0]),
            name_text=bool(cells[1, 2]),
        ),
        prefix=code[1],
        sequence=int(code[3]),
        project=values[1, 1],
        qualifier=(values[2, 2], values[3, 2]),
        values=values,
    )


def _extract(doc, layout):
    words, lines, _ = primitives(doc)
    blockers = [
        (e.dxf.insert.x, e.dxf.insert.y)
        for e in doc.modelspace().query("MTEXT INSERT")
        if visible(doc, e)
    ]
    rows = []
    rejected = []
    for anchor in words:
        if anchor[2] != "图号":
            continue
        grid = _grid(anchor, lines) if not anchor[4] else None
        row = _read(anchor, words, grid, blockers) if grid else None
        if not row:
            rejected.append(anchor[3])
            continue
        e = row["evidence"]
        sheets = {layout["owners"].get(h) for h in e["fields"] + e["rules"]}
        sheet = next(iter(sheets)) if len(sheets) == 1 else None
        if layout["frames"] and sheet not in layout["frames"]:
            rejected.append(anchor[3])
            continue
        e["sheet"] = sheet
        rows.append(row)
    return rows, rejected


def _consistent(rows):
    return (
        all(len({r[k] for r in rows}) == 1 for k in ("project", "prefix", "qualifier"))
        and len({r["values"][1, 2] for r in rows if (1, 2) in r["values"]}) <= 1
    )


def _summary(layout, rows, rejected):
    counts = Counter(r["evidence"]["sheet"] for r in rows)
    return dict(
        records=[r["evidence"] for r in rows],
        rejected=rejected,
        unregistered=counts[None],
        untitled=sorted(layout["frames"].keys() - counts.keys()),
        multiple=sorted(k for k, v in counts.items() if k is not None and v > 1),
        consistent_series=_consistent(rows)
        and len({r["sequence"] for r in rows}) == len(rows),
    )


def project_titles(docs, wiring_layout, *, cables=()):
    """Compare drawing identifiers in three pinned readbacks without exporting text."""
    reports = {}
    records = []
    layouts = {}
    by_role = {}
    for role in ("wiring", "schedule", "layout"):
        doc = docs[role]
        layout = wiring_layout if role == "wiring" else inspect_model_sheets(doc, 1)
        rows, rejected = _extract(doc, layout)
        layouts[role] = layout
        by_role[role] = rows
        reports[role] = _summary(layout, rows, rejected)
        records.extend(rows)
    numbers = Counter((r["prefix"], r["sequence"]) for r in records)
    common = _consistent(records)
    repeated = sum(v > 1 for v in numbers.values())
    sequence = [n for _, n in numbers]
    result = dict(
        files=reports,
        consistent_identifiers=common
        and not repeated
        and all(
            v["records"]
            and not v["multiple"]
            and not v["rejected"]
            and v["unregistered"] <= 1
            for v in reports.values()
        ),
        duplicate_numbers=repeated,
        interior_gaps=max(sequence) - min(sequence) + 1 - len(sequence)
        if common
        else None,
        signoff_verified=False,
        write_authorized=False,
    )
    if "catalog" in docs:
        from terminal_catalog import review

        result["catalog"] = review(
            docs["catalog"], layouts, by_role, result["consistent_identifiers"], cables
        )
    return result


def compare_titles(models, layouts):
    scans = [_extract(doc, layout) for doc, layout in zip(models, layouts, strict=True)]
    views = [
        _summary(layout, *scan) for layout, scan in zip(layouts, scans, strict=True)
    ]
    return dict(
        views=views,
        same_fields=bool(scans[0][0]) and not scans[0][1] and scans[0] == scans[1],
        consistent_series=all(v["consistent_series"] for v in views),
        complete_coverage=all(
            v["records"]
            and not any(
                v[k] for k in ("rejected", "unregistered", "untitled", "multiple")
            )
            for v in views
        ),
        signoff_verified=False,
    )
