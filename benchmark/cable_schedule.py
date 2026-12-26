"""Read-only cable schedule candidates from explicit axis-aligned grid lines.

Never emits a terminal netlist. Header matches and one text anchor in a cell
are review evidence, not sign-off or a guarantee of electrical intent.
"""

import argparse
import csv
import hashlib
import io
import json
import math
import re
from collections import Counter
from itertools import pairwise
from pathlib import Path

import ezdxf

HEADERS = {"code": "电缆编号", "start": "起点", "end": "终点"}


def strokes(layout):
    horizontal, vertical = [], []
    for entity in layout.query("LINE LWPOLYLINE"):
        if entity.dxftype() == "LINE":
            pts = (entity.dxf.start, entity.dxf.end)
        else:
            if entity.has_arc:
                continue
            pts = list(entity.vertices_in_wcs())
            if entity.closed:
                pts += pts[:1]
        for a, b in pairwise(pts):
            if a.z != b.z or a == b:
                continue
            if abs(a.y - b.y) < 1e-7:
                horizontal.append((a.y, min(a.x, b.x), max(a.x, b.x), a.z))
            elif abs(a.x - b.x) < 1e-7:
                vertical.append((a.x, min(a.y, b.y), max(a.y, b.y), a.z))
    return horizontal, vertical


def texts(layout):
    for e in layout.query("TEXT MTEXT"):
        multi = e.dxftype() == "MTEXT"
        pt = e.dxf.insert if multi else e.get_placement()[1]
        h = e.dxf.char_height if multi else e.dxf.height
        word = e.plain_text().strip()
        if not word or not all(map(math.isfinite, (*pt, h))) or h <= 0:
            continue
        rotated = (e.get_rotation() if multi else e.dxf.rotation) % 360
        yield dict(
            handle=e.dxf.handle,
            x=pt.x,
            y=pt.y,
            z=pt.z,
            h=h,
            flat=min(rotated, 360 - rotated) < 1e-6
            and tuple(e.dxf.extrusion) == (0, 0, 1),
            label=re.sub(r"[\s:：]+", "", word),
            value=word,
        )


def column(at, vertical, tolerance):
    x, y, z = at["x"], at["y"], at["z"]
    active = [(xx, lo) for xx, lo, hi, level in vertical if lo < y < hi and level == z]
    if not active or any(abs(u - x) < 1e-8 for u, _ in active):
        return None
    left = max((u for u, _ in active if u < x), default=None)
    right = min((u for u, _ in active if u > x), default=None)
    if left is None or right is None or right - left <= tolerance:
        return None
    floor = max(
        min(lo for u, lo in active if u == boundary) for boundary in (left, right)
    )
    return left, right, floor


def panel(header, labels, grid):
    horizontal, vertical = grid
    start = header["start"]
    h, y, z = start["h"], start["y"], start["z"]
    tol = h * 0.15
    bounds = {k: column(v, vertical, tol) for k, v in header.items()}
    if not all(bounds.values()):
        return None
    ranges = sorted(bounds.values())
    if any(a[1] > b[0] for a, b in pairwise(ranges)):
        return None
    floor = max(col[2] for col in ranges)
    cuts = sorted(
        {
            v
            for v, left, right, level in horizontal
            if level == z
            and left <= ranges[0][0] + tol
            and right >= ranges[-1][1] - tol
            and floor - tol <= v <= y + 4 * h
        },
        reverse=True,
    )
    if not any(v > y for v in cuts):
        return None
    edges = []
    for v in cuts:
        if v >= y:
            continue
        if not edges or edges[-1] - v > tol:
            edges.append(v)
    if len(edges) < 2:
        return None
    cells = {
        k: [
            v
            for v in labels
            if v["z"] == z and a <= v["x"] <= b and edges[-1] <= v["y"] <= edges[0]
        ]
        for k, (a, b, _) in bounds.items()
    }
    rows = []
    for index, (upper, lower) in enumerate(pairwise(edges), start=1):
        items = {
            k: [v for v in bucket if lower <= v["y"] <= upper]
            for k, bucket in cells.items()
        }
        reasons = set()
        if all(not vs for vs in items.values()):
            reasons.add("empty")
        else:
            for k, vs in items.items():
                if not vs:
                    reasons.add("missing")
                elif len(vs) > 1:
                    reasons.add("multiple")
                elif not vs[0]["flat"] or not vs[0]["value"].isprintable():
                    reasons.add("complex")
                elif (
                    min(
                        upper - vs[0]["y"],
                        vs[0]["y"] - lower,
                        vs[0]["x"] - bounds[k][0],
                        bounds[k][1] - vs[0]["x"],
                    )
                    < tol / 4
                ):
                    reasons.add("boundary")
        record = dict(
            index=index,
            fields={k: [v["value"] for v in vs] for k, vs in items.items()},
            handles={k: [v["handle"] for v in vs] for k, vs in items.items()},
            issues=sorted(reasons),
        )
        if not reasons:
            record["values"] = {k: vs[0]["value"] for k, vs in items.items()}
            if record["values"]["start"] == record["values"]["end"]:
                record["issues"].append("same_endpoint")
        rows.append(record)
    return dict(headers={k: v["handle"] for k, v in header.items()}, rows=rows)


def inspect(doc):
    tables = []
    for layout in doc.layouts:
        labels = list(texts(layout))
        starts = [v for v in labels if v["flat"] and v["label"] == HEADERS["start"]]
        if not starts:
            continue
        grid = strokes(layout)
        for start in starts:
            h = start["h"]
            same = [
                v
                for v in labels
                if v["flat"]
                and v["z"] == start["z"]
                and abs(v["y"] - start["y"]) < h * 0.6
                and abs(v["x"] - start["x"]) < h * 80
            ]
            choices = {
                k: [v for v in same if v["label"] == token]
                for k, token in HEADERS.items()
            }
            if not all(len(v) == 1 for v in choices.values()):
                continue
            table = panel({k: v[0] for k, v in choices.items()}, labels, grid)
            if table:
                tables.append(table)
    codes = Counter(
        value.casefold()
        for t in tables
        for row in t["rows"]
        for value in row["fields"]["code"]
    )
    for t in tables:
        for row in t["rows"]:
            if any(codes[value.casefold()] > 1 for value in row["fields"]["code"]):
                row["issues"].append("repeated_code")
    return dict(
        scope="review-only",
        engineering_verified=False,
        signoff_verified=False,
        tables=tables,
    )


def compare(data, register, digest):
    """Compare literal directed endpoints. A file hash is not a signature."""
    if (
        not digest
        or register.is_symlink()
        or not register.is_file()
        or not 0 < register.stat().st_size <= 4 << 20
    ):
        raise ValueError("local frozen register required")
    raw = register.read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("register digest mismatch")
    records = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    if next(records, None) != ["code", "start", "end"]:
        raise ValueError("expected code,start,end header")
    expected = {}
    names = set()
    for cells in records:
        if len(cells) != 3 or any(
            not x or not x.isprintable() or x.strip() != x for x in cells
        ):
            raise ValueError("malformed cable row")
        code, a, b = cells
        if code.casefold() in names or a == b:
            raise ValueError("ambiguous cable reference")
        names.add(code.casefold())
        expected[code] = (a, b)
    if not expected:
        raise ValueError("empty register")
    unmatched = set(expected)
    counts = Counter()
    for table in data["tables"]:
        for row in table["rows"]:
            if row["issues"]:
                state = "blank" if row["issues"] == ["empty"] else "review"
            else:
                vals = row["values"]
                code = vals["code"]
                pair = vals["start"], vals["end"]
                unmatched.discard(code)
                if code not in expected:
                    state = "unexpected"
                elif pair == expected[code]:
                    state = "match"
                elif pair[::-1] == expected[code]:
                    state = "reversed"
                else:
                    state = "mismatch"
            row["comparison"] = state
            counts[state] += 1
    return dict(
        register_sha256=digest, counts=dict(counts), unresolved_codes=sorted(unmatched)
    )


def main(source, report, register=None, register_sha256=None):
    if source.suffix.lower() != ".dxf" or not source.is_file() or source.is_symlink():
        raise ValueError("local DXF required")
    if (register is None) != (register_sha256 is None):
        raise ValueError("supply both register and register digest")
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    data = inspect(ezdxf.readfile(source))
    if register is not None:
        data["cross_check"] = compare(data, register, register_sha256)
    if hashlib.sha256(source.read_bytes()).hexdigest() != digest:
        raise ValueError("source changed")
    with report.open("x", encoding="utf8") as out:
        json.dump(dict(sha256=digest, **data), out, ensure_ascii=False, indent=2)
    rows = [r for t in data["tables"] for r in t["rows"]]
    print(
        "tables",
        len(data["tables"]),
        "rows",
        len(rows),
        "candidates",
        sum(not r["issues"] for r in rows),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--register", type=Path)
    parser.add_argument("--register-sha256")
    args = parser.parse_args()
    main(args.source, args.report, args.register, args.register_sha256)
