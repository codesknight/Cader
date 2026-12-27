"""Cross-check drawn cable groups, schedule size factors and device-sheet numbers.

All references are internal to one hash-pinned project. A grouping bar cannot
establish core identity, spare capacity, electrical continuity or sign-off.
"""

import re
from collections import Counter, defaultdict

import cable_schedule as schedule
from ezdxf.query import EntityQuery
from terminal_banks import visible
from terminal_strip import norm

# One observed single-cable format. No arithmetic for parallel or mixed sizes.
SPEC = re.compile(
    r"[A-Z][A-Z0-9]*-[0-9]+,([1-9][0-9]{0,3})[X×]([0-9]+(?:\.[0-9]+)?)",
    re.ASCII | re.IGNORECASE,
)


def _specifications(doc, *, include_unparsed=False):
    """Keep unparsed single cells only for an explicit text comparison."""
    rows = defaultdict(list)
    for layout in doc.layouts:
        labels = list(schedule.texts(layout))
        heads = [
            v for v in labels if v["flat"] and v["label"] == schedule.HEADERS["code"]
        ]
        if not heads:
            continue
        grid = schedule.strokes(
            EntityQuery(e for e in layout.query("LINE LWPOLYLINE") if visible(doc, e))
        )
        for anchor in heads:
            header = schedule.header_cells(
                anchor, labels, grid, {**schedule.HEADERS, "spec": "电缆规格"}
            )
            if not header:
                continue
            panel = schedule.panel(header, labels, grid)
            if not panel:
                continue
            names = [h for v in header.values() for h in v.get("parts", [v["handle"]])]
            for row in panel["rows"]:
                if row["issues"]:
                    continue
                code = norm(row["values"]["code"])
                cells = row["handles"]
                handles = names + [h for v in cells.values() for h in v]
                if not all(visible(doc, doc.entitydb[h]) for h in handles):
                    continue
                match = SPEC.fullmatch(row["values"]["spec"])
                factor = int(match[1]) if match and match[2].strip("0.") else None
                if factor is None and not include_unparsed:
                    continue
                rows[code].append(
                    dict(
                        schedule={k: cells[k] for k in schedule.HEADERS},
                        header=panel["headers"]["spec"],
                        cell=cells["spec"][0],
                        factor=factor,
                    )
                )
    return {k: v[0] for k, v in rows.items() if len(v) == 1}


def _bar(paths, tag, owners):
    if not paths or any(len(p) != 5 or p[-1] != tag or len(set(p)) != 5 for p in paths):
        return None
    pages = {owners.get(h) for p in paths for h in p}
    if (
        None in pages
        or len(pages) != 1
        or len({tuple(p[2:]) for p in paths}) != 1
        or len({h for p in paths for h in p[:2]}) != 2 * len(paths)
    ):
        return None
    return paths[0][2]


def _interval_positions(intervals, numbers, trace):
    """Report each position once, including repeated returns from other spans."""
    pages = {row["strip"]: row["source_sheet"] for row in numbers}
    positions = []
    for row in intervals:
        strip = row["strip"]
        page = pages[strip]
        handles = {}
        forward = defaultdict(list)
        reverse = defaultdict(list)
        affected = set()
        for span in row["spans"]:
            index = span["index_label"]
            for number, h in zip(span["terminals"], span["numbers"], strict=True):
                forward[number].append(index)
                handles[number] = h
            for number in span["printed"]:
                reverse[number].append(index)
            if not span["agrees"]:
                affected.update(span["terminals"], span["printed"])
        for number in sorted(affected):
            local = strip, number
            path = trace(local, page)
            if path and (
                len(forward[number]) != 1 or path["path"][0] != handles.get(number)
            ):
                path = None
            positions.append(
                dict(
                    local=local,
                    number=handles.get(number),
                    forward=forward[number],
                    reverse=reverse[number],
                    membership_differs=forward[number] != reverse[number],
                    bundle=path,
                )
            )
    return positions


def review(schedule_doc, cables, bundles, owners, numbers, *, intervals=()):
    """Compare a factor only for one observed bar with distinct terminal stems."""
    specs = _specifications(schedule_doc)
    counts = Counter(tuple(t["local"]) for c in cables for t in c["terminals"])
    by_local = defaultdict(list)
    for b in bundles:
        by_local[tuple(b["local"])].append(b)

    def bound(t, code):
        local = tuple(t["local"])
        items = by_local[local]
        return (
            counts[local] == 1
            and len(items) == 1
            and items[0]["code"] == code
            and items[0]["evidence"] == t["path"]
        )

    comparisons = []
    linked = {}
    for c in cables:
        e = c["evidence"]
        code = e["code"]
        terminals = c["terminals"]
        paths = [t["path"] for t in terminals]
        bar = _bar(paths, e["wiring"][0], owners)
        if bar and all(bound(t, code) for t in terminals):
            for t in terminals:
                linked[tuple(t["local"])] = (code, t["path"])
        else:
            bar = None
        spec = specs.get(code)
        if spec and spec["schedule"] != e["schedule"]:
            spec = None
        relation = None
        if spec and bar:
            n = spec["factor"]
            relation = (
                "above" if len(paths) > n else "equal" if len(paths) == n else "below"
            )
        comparisons.append(
            dict(code=code, spec=spec, bar=bar, observed=len(paths), relation=relation)
        )

    def trace(local, page):
        items = by_local[tuple(local)]
        if len(items) != 1:
            return None
        b = items[0]
        path = b["evidence"]
        if (
            len(path) != 5
            or len(set(path)) != 5
            or any(owners.get(h) != page for h in path)
        ):
            return None
        return dict(
            path=path,
            code=b["code"],
            project=linked.get(tuple(local)) == (b["code"], path),
        )

    conflicts = []
    for group in numbers:
        for m in group["mismatches"]:
            a = trace(m["local"], group["source_sheet"])
            b = trace((group["strip"], m["printed"]), group["source_sheet"])
            relation = None
            if a and b:
                relation = "same" if a["path"][2] == b["path"][2] else "different"
            conflicts.append(
                dict(**m, referenced=a, printed_group=b, bar_relation=relation)
            )
    return dict(
        comparisons=comparisons,
        conflicts=conflicts,
        interval_positions=_interval_positions(intervals, numbers, trace),
        write_authorized=False,
        signoff_verified=False,
    )
