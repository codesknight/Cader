"""Clearance check for large axis-aligned panels in monochrome A3 proofs."""

from collections import defaultdict
from itertools import combinations

import numpy as np


def _runs(mask):
    limit = mask.shape[1] * 0.20
    for y in np.flatnonzero(mask.sum(axis=1) >= limit):
        changes = np.flatnonzero(np.diff(mask[y], prepend=False, append=False))
        for a, b in changes.reshape(-1, 2):
            if b - a >= limit:
                yield int(a), int(b - 1), int(y)


def inspect_frames(image, expected):
    """Require a 5 mm clear exterior band, allowing 0.5 mm for the border.

    Coordinates are inclusive pixels measured from the upper left. A detected
    rectangle is a panel candidate, not a verified sheet or title block.
    """
    if type(expected) is not int or expected < 1 or image.ndim != 2:
        raise ValueError("expected a positive frame count and grayscale proof")
    mask = image < 160
    h, w = mask.shape
    unit = w / 420
    tol = max(1, round(unit * 0.5))
    band = round(unit * 5)
    frames = []
    for (left, r, t), (x, u, b) in combinations(_runs(mask), 2):
        if b - t < h * 0.25 or max(abs(left - x), abs(r - u)) > tol:
            continue
        if any(
            max(abs(a - k) for a, k in zip(f["box"], (left, t, r, b), strict=True))
            <= tol
            for f in frames
        ):
            continue
        if not all(
            mask[t : b + 1, max(0, c - tol) : c + tol + 1].any(axis=1).all()
            for c in [left, r]
        ):
            continue
        issues = []
        if min(left, t, w - 1 - r, h - 1 - b) < band:
            issues.append("insufficient_margin")
        for name, crop in (
            ("left", mask[t : b + 1, max(0, left - band) : max(0, left - tol)]),
            ("right", mask[t : b + 1, r + tol + 1 : r + band + 1]),
            ("top", mask[max(0, t - band) : max(0, t - tol), left : r + 1]),
            ("bottom", mask[b + tol + 1 : b + band + 1, left : r + 1]),
        ):
            if crop.any():
                issues.append(name)
        frames.append(dict(box=[left, t, r, b], issues=issues))
    return dict(
        frames=frames,
        ok=len(frames) == expected and not any(f["issues"] for f in frames),
    )


def inspect_nested_sheet(image):
    """Separate binding-strip annotations from marks beyond the outer sheet.

    The input must be an A3 raster rotated to landscape. Require exactly one
    large outer contour enclosing one inner contour. No title-block approval.
    """
    if image.ndim != 2 or abs(image.shape[1] / image.shape[0] - 420 / 297) > 0.01:
        raise ValueError("expected landscape A3")
    h, w = image.shape
    frames = inspect_frames(image, 2)["frames"]
    large = [
        f["box"]
        for f in frames
        if f["box"][2] - f["box"][0] > 0.75 * w and f["box"][3] - f["box"][1] > 0.75 * h
    ]
    result = dict(ok=False, contours=large, exterior=None)
    if len(large) != 2:
        return result
    (left, t, r, b), (x, y, u, v) = sorted(large, key=lambda f: f[1])
    tol = max(1, round(w / 840))
    if min(x - left, y - t, r - u, b - v, left, t, w - r - 1, h - b - 1) <= tol:
        return result
    ink = image < 235
    outside = dict(
        left=ink[:, : left - tol],
        right=ink[:, r + tol + 1 :],
        top=ink[: t - tol, left - tol : r + tol + 1],
        bottom=ink[b + tol + 1 :, left - tol : r + tol + 1],
    )
    result["exterior"] = {k: int(np.count_nonzero(v)) for k, v in outside.items()}
    result["ok"] = not any(result["exterior"].values())
    return result


def _box(poly):
    if (
        poly.dxftype() != "LWPOLYLINE"
        or not poly.closed
        or len(poly) != 4
        or poly.dxf.elevation != 0
        or tuple(poly.dxf.extrusion) != (0, 0, 1)
    ):
        return None
    pts = [(float(x), float(y)) for x, y, bulge in poly.get_points("xyb") if not bulge]
    if len(set(pts)) != 4:
        return None
    xs, ys = zip(*pts, strict=True)
    if (
        len(set(xs)) != 2
        or len(set(ys)) != 2
        or any(
            x != u and y != v
            for (x, y), (u, v) in zip(pts, pts[1:] + pts[:1], strict=True)
        )
    ):
        return None
    return min(xs), min(ys), max(xs), max(ys)


def _contains(outer, inner, tol):
    a, b, c, d = outer
    x, y, u, v = inner
    return a - tol <= x and b - tol <= y and u <= c + tol and v <= d + tol


def _overlap(a, b):
    # A horizontal or vertical LINE has a zero-area box but can cross a sheet.
    return all(a[i + 2] > b[i] + 1e-6 and b[i + 2] > a[i] + 1e-6 for i in (0, 1))


def inspect_model_sheets(doc, expected):
    """Inspect 1:1 landscape A3 frames defined by two nested polylines.

    Extents are conservative model-space bounds. Outside entities, ambiguous
    ownership and estimated text overruns require review, not automatic edits.
    """
    from ezdxf import bbox
    from terminal_banks import visible

    if type(expected) is not int or expected < 1:
        raise ValueError("positive sheet count required")
    frames = {}
    for e in doc.modelspace().query("INSERT"):
        if e.mcount != 1 or not visible(doc, e) or e.attribs:
            continue
        definition = e.block()
        if definition is None or len(definition) != 2:
            continue
        children = list(e.virtual_entities())
        if len(children) != 2 or not all(visible(doc, k) for k in children):
            continue
        boxes = [_box(k) for k in children]
        if None in boxes:
            continue
        outer, inner = sorted(boxes, key=lambda t: t[2] - t[0], reverse=True)
        a, b, c, d = outer
        if (
            abs(c - a - 420) > 0.01
            or abs(d - b - 297) > 0.01
            or not _contains(outer, inner, -1e-6)
        ):
            continue
        if inner[2] - inner[0] < 0.8 * 420 or inner[3] - inner[1] < 0.8 * 297:
            continue
        frames[e.dxf.handle] = dict(outer=outer, inner=inner, entities=0, margin=[])
    issues = defaultdict(list)
    for a, b in combinations(frames, 2):
        if _overlap(frames[a]["outer"], frames[b]["outer"]):
            issues["overlap"].append((a, b))
    cache = bbox.Cache()
    owners = {}
    empty_text = 0
    for e in doc.modelspace():
        h = e.dxf.handle
        if h in frames or e.dxf.get("invisible", 0):
            continue
        if e.dxftype() == "TEXT" and not e.dxf.text:
            empty_text += 1
            continue
        if e.dxf.layer in doc.layers:
            layer = doc.layers.get(e.dxf.layer)
            if layer.is_off() or layer.is_frozen():
                continue
        bounds = bbox.extents([e], fast=True, cache=cache)
        if not bounds.has_data:
            issues["unknown"].append(h)
            continue
        lo, hi = bounds.extmin, bounds.extmax
        box = (lo.x, lo.y, hi.x, hi.y)
        candidates = [k for k, r in frames.items() if _contains(r["outer"], box, 1e-6)]
        if len(candidates) != 1:
            code = "outside"
            if candidates:
                code = "ambiguous"
            elif any(_overlap(box, r["outer"]) for r in frames.values()):
                code = "crossing"
            issues[code].append(h)
            continue
        owner = candidates[0]
        owners[h] = owner
        frame = frames[owner]
        frame["entities"] += 1
        if not _contains(frame["inner"], box, 1e-6):
            frame["margin"].append(h)
    ok = (
        len(frames) == expected
        and not issues
        and all(r["entities"] and not r["margin"] for r in frames.values())
    )
    return dict(
        frames=frames, owners=owners, issues=dict(issues), empty_text=empty_text, ok=ok
    )


def sheet_references(layout, report):
    """Qualify a reference only when every source and target entity has one owner."""
    owners = layout["owners"]
    paths = []
    rejected = 0
    for edge in report["edges"]:
        evidence = edge["evidence"]
        source = {owners.get(h) for h in evidence[:-3]}
        target = {owners.get(h) for h in evidence[-3:]}
        if (
            len(evidence) < 6
            or len(source) != 1
            or len(target) != 1
            or None in source | target
            or source == target
        ):
            rejected += 1
            continue
        paths.append(
            dict(
                source_sheet=next(iter(source)), target_sheet=next(iter(target)), **edge
            )
        )
    return dict(paths=paths, unresolved=rejected)


def inspect_registered_frame(image, frame):
    """Locate inner frame strokes from drawing coordinates, not a blind scan.

    The window must be exactly the outer A3 rectangle. Allow 1 mm around
    each expected stroke for line weight and rasterization. The outer stroke
    is on the paper boundary, so clipping of that stroke cannot be ruled out.
    """
    if image.ndim != 2:
        raise ValueError("expected a grayscale page")
    h, w = image.shape
    outer, inner = frame["outer"], frame["inner"]
    a, b, c, d = outer
    x, y, u, v = inner
    if (
        abs(c - a - 420) > 0.01
        or abs(d - b - 297) > 0.01
        or not _contains(outer, inner, -2)
        or h < 297
        or abs(w / h - 420 / 297) > 0.01
    ):
        raise ValueError("unsupported frame registration")
    sx, sy = w / (c - a), h / (d - b)
    left, right = round((x - a) * sx), round((u - a) * sx)
    top, bottom = round((d - v) * sy), round((d - y) * sy)
    t = max(1, round(sx))
    mask = image < 160
    # Require an unbroken line in each predicted band. The strongest row
    # alone could otherwise hide a gap or a shifted frame corner.
    rows = slice(top + t, bottom - t)
    cols = slice(left + t, right - t)
    missing = []
    for name, band in (
        ("left", mask[rows, left - t : left + t + 1].T),
        ("right", mask[rows, right - t : right + t + 1].T),
        ("top", mask[top - t : top + t + 1, cols]),
        ("bottom", mask[bottom - t : bottom + t + 1, cols]),
    ):
        if not band.all(axis=1).any():
            missing.append(name)
    margin = image < 235
    bands = dict(
        top=margin[t : top - t, t : w - t],
        bottom=margin[bottom + t + 1 : h - t, t : w - t],
        left=margin[top - t : bottom + t + 1, t : left - t],
        right=margin[top - t : bottom + t + 1, right + t + 1 : w - t],
    )
    exterior = {k: int(np.count_nonzero(z)) for k, z in bands.items()}
    interior = int(np.count_nonzero(mask[rows, cols]))
    return dict(
        missing=missing,
        margin_pixels=exterior,
        interior_pixels=interior,
        inner_clear=bool(interior and not missing and not any(exterior.values())),
        outer_clipping_verified=False,
    )


def guarded_window(frame):
    """Add a fixed horizontal margin and preserve the A3 aspect ratio."""
    x, y, u, v = frame["outer"]
    if abs(u - x - 420) > 0.01 or abs(v - y - 297) > 0.01:
        raise ValueError("expected a 1:1 landscape A3 frame")
    margin = 5 * 297 / 420
    return x - 5, y - margin, u + 5, v + margin


def paper_edge_review(image):
    """Flag missing continuous strokes in the outer 1 mm of an exact-window print.

    Omit the four corners. Even a positive sighting cannot prove a full stroke
    width at the boundary. Rasterization can also affect stroke visibility.
    """
    if (
        image.ndim != 2
        or image.shape[0] < 297
        or abs(image.shape[1] / image.shape[0] - 420 / 297) > 0.01
    ):
        raise ValueError("expected landscape A3 raster")
    t = round(image.shape[1] / 420)
    ink = image < 160
    bands = dict(
        top=ink[:t, t:-t],
        bottom=ink[-t:, t:-t],
        left=ink[t:-t, :t].T,
        right=ink[t:-t, -t:].T,
    )
    return [side for side, band in bands.items() if not band.all(axis=1).any()]


def _complete_border(mask, box, tolerance):
    """Find one rectangle of continuous strokes meeting at all four corners."""
    left, top, right, bottom = box

    # Reject interrupted edge strokes before testing their corner junctions.
    def candidates(data, center, start, end):
        return [
            j
            for j in range(center - tolerance, center + tolerance + 1)
            if data[j, start + tolerance : end - tolerance].all()
        ]

    ls = candidates(mask.T, left, top, bottom)
    rs = candidates(mask.T, right, top, bottom)
    ts = candidates(mask, top, left, right)
    bs = candidates(mask, bottom, left, right)
    for x in ls:
        for u in rs:
            upper = [y for y in ts if mask[y, x : u + 1].all()]
            lower = [v for v in bs if mask[v, x : u + 1].all()]
            for y in upper:
                for v in lower:
                    if mask[y : v + 1, x].all() and mask[y : v + 1, u].all():
                        return [x, y, u, v]
    return None


def inspect_guarded_frame(image, frame):
    """Inspect a reduced-size proof, with independent inner and outer checks.

    A clear result says nothing about clipping at the original 1:1 window.
    """
    if image.ndim != 2:
        raise ValueError("expected a grayscale page")
    h, w = image.shape
    a, b, c, d = guarded_window(frame)
    x, y, u, v = frame["outer"]
    sx, sy = w / (c - a), h / (d - b)
    left, right = round((x - a) * sx), round((u - a) * sx)
    top, bottom = round((d - v) * sy), round((d - y) * sy)
    t = max(1, round(sx))
    inside = inspect_registered_frame(image[top:bottom, left:right], frame)
    edge = _complete_border(image < 160, (left, top, right, bottom), t)
    outside = image < 235
    outside[top - t : bottom + t + 1, left - t : right + t + 1] = False
    return dict(
        **inside,
        outer_box=edge,
        outside_pixels=int(outside.sum()),
        guarded_outer_clear=edge is not None and not outside.any().item(),
    )
