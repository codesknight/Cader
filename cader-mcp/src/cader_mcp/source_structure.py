"""Unclassified local stroke graphs. No semantic labels or library dependency."""

import hashlib
import math
from collections import Counter

import cv2
import numpy as np

from .source_index import skeleton_paths
from .source_residual import raster_path


def signature(mask):
    """Separate raster adjacency from any claim of electrical continuity."""
    count, labels = cv2.connectedComponents(mask, connectivity=8)
    _, tree = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    holes = 0 if tree is None else int((tree[0, :, 3] >= 0).sum())
    ports = []
    groups = {}
    for side, edge in enumerate((labels[0], labels[-1], labels[:, 0], labels[:, -1])):
        spans = np.flatnonzero(np.diff(np.r_[False, edge != 0, False]))
        for a, b in spans.reshape(-1, 2):
            label = edge[a]
            groups.setdefault(label, []).append(len(ports))
            ports.append((side, (int(a) + int(b) - 1) / 2))
    return (count - 1, holes, sorted(groups.values())), ports


def anchor(paths, ports, shape):
    """Extend a retracted skeleton tip only to a unique adjacent measured contact."""
    h, w = shape
    tips = [(p, i) for p in paths if not p["closed"] for i in (0, -1)]
    for side, c in ports:
        target = ([c, 0], [c, h - 1], [0, c], [w - 1, c])[side]
        ranked = sorted((math.dist(p["points"][i], target), k) for k, (p, i) in enumerate(tips))
        if not ranked:
            return
        distance, k = ranked[0]
        p, i = tips[k]
        if distance < 0.5 or distance > max(2, p["stroke_width"] + 1):
            continue
        if len(ranked) > 1 and ranked[1][0] < distance + 0.5:
            continue
        if math.dist(target, p["points"][1 if i == 0 else -2]) >= 1:
            p["points"][i] = target


def circular(points, closed):
    """Fit an open arc through both junctions or a fully observed circular loop."""
    if len(points) < 5:
        return
    xy = np.asarray(points, dtype=float)
    if closed:
        design = np.column_stack((2 * xy, np.ones(len(xy))))
        solution, _, rank, _ = np.linalg.lstsq(design, (xy**2).sum(1), rcond=None)
        if rank != 3:
            return
        center = solution[:2]
    else:
        chord = xy[-1] - xy[0]
        if np.linalg.norm(chord) < 4:
            return
        normal = np.array([-chord[1], chord[0]])
        mid = (xy[0] + xy[-1]) / 2
        factor = 2 * ((xy - mid) @ normal)
        if factor @ factor < 1e-6:
            return
        center = mid + normal * (
            factor @ (((xy - mid) ** 2).sum(1) - chord @ chord / 4) / (factor @ factor)
        )
    vectors = xy - center
    radii = np.linalg.norm(vectors, axis=1)
    radius = float(radii.mean() if closed else radii[0])
    if not 4 <= radius <= 256 or abs(radii - radius).max() > 0.85:
        return
    theta = np.degrees(np.unwrap(np.arctan2(vectors[:, 1], vectors[:, 0])))
    delta = np.diff(theta)
    sweep = float(theta[-1] - theta[0])
    if abs(sweep) < 35 or abs(sweep) >= 360 or (delta * sweep <= 0).any():
        return
    if closed and abs(sweep) < 260:
        return
    if max(abs(delta)) > 55 or (closed and 360 - abs(sweep) > 55):
        return
    result = dict(center=center.tolist(), radius=radius)
    if closed:
        return dict(result, kind="circle")
    return dict(result, kind="arc", start_degrees=float(theta[0]), sweep_degrees=sweep)


def vertices(shape):
    if shape["kind"] == "line":
        return np.array([shape["start"], shape["end"]]), False
    if shape["kind"] == "polyline":
        return np.asarray(shape["points"]), shape["closed"]
    # Match the CAD path compiler's 0.15 pixel chord error.
    r = shape["radius"]
    sweep = shape.get("sweep_degrees", 360)
    full = max(24, math.ceil(math.pi / math.acos(1 - 0.15 / r)))
    n = max(2, math.ceil(full * abs(sweep) / 360))
    closed = shape["kind"] == "circle"
    t = np.radians(shape.get("start_degrees", 0) + np.arange(n if closed else n + 1) * sweep / n)
    return r * np.column_stack((np.cos(t), np.sin(t))) + shape["center"], closed


def primitives(paths, curves, pen_adjust):
    shapes = []
    for p in paths:
        points = p["points"]
        item = circular(points, p["closed"]) if curves else None
        if not item:
            if len(points) == 2:
                item = dict(kind="line", start=points[0], end=points[1])
            else:
                item = dict(kind="polyline", points=points, closed=p["closed"])
        width = p["stroke_width"]
        if pen_adjust and width > 1.5:
            width = max(1.49, width - 0.75)
        shapes.append(dict(item, width=round(width, 3)))
    return shapes


def stubs(ink, paths, ports):
    """Recover a short tangent lead lost during thinning. Require contiguous raw ink."""
    h, w = ink.shape
    edges = []
    for path in paths:
        pts = path["points"]
        edges.extend(zip(pts, pts[1:] + (pts[:1] if path["closed"] else []), strict=False))
    if not edges:
        return []
    segments = np.asarray(edges, dtype=float)
    starts = segments[:, 0]
    delta = segments[:, 1] - starts
    additions = []
    for side, c in ports:
        tip = np.array(([c, 0], [c, h - 1], [0, c], [w - 1, c])[side])
        t = ((tip - starts) * delta).sum(1) / np.maximum(1e-6, (delta**2).sum(1))
        nearest = starts + t.clip(0, 1)[:, None] * delta
        point = nearest[np.linalg.norm(nearest - tip, axis=1).argmin()]
        if not 1.25 <= math.dist(tip, point) <= 8:
            continue
        line = np.rint(np.linspace(tip, point, 24)).astype(int)
        if ink[line[:, 1], line[:, 0]].all():
            additions.append(dict(kind="line", start=tip.tolist(), end=point.tolist(), width=1))
    return additions


def measure_mass(shapes, contrast):
    """Refine continuous stroke widths within their measured raster pen buckets."""
    mass = 0
    for s in shapes:
        pts, closed = vertices(s)
        if closed:
            pts = np.vstack([pts, pts[0]])
        mass += np.linalg.norm(np.diff(pts, axis=0), axis=1).sum() * s["width"]
    factor = np.clip(contrast.sum() / 255 / max(1, mass), 0.8, 1.4)
    for s in shapes:
        pen = max(1, round(s["width"]))
        s["width"] = round(float(np.clip(s["width"] * factor, pen - 0.49, min(20, pen + 0.49))), 3)


def compatible(mask, topology, shapes):
    """Compare a prospective fit against the original, independently of final approval."""
    h, w = mask.shape
    rendered = np.zeros_like(mask)
    for s in shapes:
        pts, closed = vertices(s)
        # C/Python and JS trigonometry can differ in the last bit at a border.
        # Fall back to the traced vertices instead of moving the connection.
        margin = 1e-7 if s["kind"] in ("circle", "arc") else 0
        if np.any(pts < margin) or np.any(pts >= np.array([w, h]) - margin):
            return
        if np.any(np.linalg.norm(np.diff(pts, axis=0), axis=1) < 1e-5):
            return
        raster_path(rendered, pts, closed, max(1, round(s["width"])))
    drawn = (rendered > 127).astype(np.uint8)
    target, ports = topology
    actual, contacts = signature(drawn)
    if actual != target or len(contacts) != len(ports):
        return
    if any(a != b or abs(x - y) > 1.5 for (a, x), (b, y) in zip(ports, contacts, strict=True)):
        return
    kernel = cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))
    missing = int(np.count_nonzero(mask & (1 - cv2.dilate(drawn, kernel))))
    extra = int(np.count_nonzero(drawn & (1 - cv2.dilate(mask, kernel))))
    if missing > max(1, mask.sum() * 0.015) or extra > max(1, drawn.sum() * 0.01):
        return
    return (missing + extra, int(np.count_nonzero(mask != drawn)))


def fine_graph(mask, topology, centerline=None):
    """Keep single-pixel voids and the last pixels of retracted leads on thin strokes."""
    paths, sk = skeleton_paths(mask, tolerance=0.15, centerline=centerline)
    if not 2 <= len(paths) <= 28 or any(p["stroke_width"] > 1.5 for p in paths):
        return
    # Compact only equal-pen paths meeting at an exact vertex. No invented connector.
    while len(paths) > 16:
        for i, p in enumerate(paths):
            if p["closed"]:
                continue
            for j in range(i + 1, len(paths)):
                q = paths[j]
                if q["closed"] or q["stroke_width"] != p["stroke_width"]:
                    continue
                a, b = p["points"], q["points"]
                if a[0] in (b[0], b[-1]):
                    a = a[::-1]
                if a[-1] == b[-1]:
                    b = b[::-1]
                if a[-1] != b[0] or a[0] == b[-1]:
                    continue
                p["points"] = a + b[1:]
                paths.pop(j)
                break
            else:
                continue
            break
        else:
            return
    if sum(len(p["points"]) for p in paths) > 160 or any(len(p["points"]) > 128 for p in paths):
        return
    shapes = primitives(paths, False, False)
    # Connect each lost boundary point to the nearest visible skeleton through raw ink.
    h, w = mask.shape
    for side, c in topology[1]:
        tip = np.array(([c, 0], [c, h - 1], [0, c], [w - 1, c])[side])
        x, y = tip.round().astype(int)
        if sk[y, x]:
            continue
        left, top = max(0, x - 8), max(0, y - 8)
        near = np.argwhere(sk[top : y + 9, left : x + 9])[:, ::-1] + [left, top]
        for pt in sorted(near.tolist(), key=lambda p: math.dist(p, tip)):
            if math.dist(tip, pt) > 8:
                break
            line = np.rint(np.linspace(tip, pt, 24)).astype(int)
            if mask[line[:, 1], line[:, 0]].all():
                shapes.append(dict(kind="line", start=tip.tolist(), end=pt, width=1))
                break
    if len(shapes) <= 16 and compatible(mask, topology, shapes) is not None:
        return shapes


def thin_alternatives(mask, topology):
    """Avoid AA closing a one-pixel void by taking a supported outer route."""
    from itertools import product

    shapes = fine_graph(mask, topology)
    if shapes or mask.sum() > 160:
        return shapes
    _, _, stats, _ = cv2.connectedComponentsWithStats(1 - mask, connectivity=4)
    h, w = mask.shape
    choices = []
    for x, y, _, _, area in stats[1:].tolist():
        if area != 1 or not 0 < x < w - 1 or not 0 < y < h - 1:
            continue
        options = []
        for u, v in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            a, b = x + 2 * u, y + 2 * v
            if 0 <= a < w and 0 <= b < h and mask[b, a]:
                options.append((y + v, x + u))
        if options:
            choices.append(options)
    if len(choices) > 2:
        return
    for removed in product(*choices):
        route = mask > 0
        for p in removed:
            route[p] = False
        if signature(route.astype(np.uint8)) != topology:
            continue
        shapes = fine_graph(mask, topology, route)
        if shapes:
            return shapes


def reconstruct(contrast, known=(), background=255):
    """Return local coordinates. Key the tight ink, scale and boundary contact sides."""
    h, w = contrast.shape
    if min(h, w) < 12 or max(h, w) > 480:
        return
    mask = (contrast >= 32).astype(np.uint8)
    if not 18 <= mask.sum() <= min(10000, 0.38 * h * w):
        return
    topology = signature(mask)
    (components, holes, _), ports = topology
    if not ports:
        return
    if len(ports) > 8 or components > 6 or holes > 8:
        return
    if not holes and components == 1:
        # A thick T or cross can acquire short diagonal skeleton spurs.
        # Reject if the whole drawing is explained by the two axial bands.
        rows, cols = np.nonzero(mask)
        center_x = int(np.argmax(mask.sum(0)))
        center_y = int(np.argmax(mask.sum(1)))
        if np.all((abs(cols - center_x) <= 4) | (abs(rows - center_y) <= 4)):
            return
    x, y, sw, sh = cv2.boundingRect(mask)
    sides = tuple(side for side, _ in ports)
    header = f"structure/1:{sw}x{sh}:{background}:{sides}:"
    key = hashlib.sha256(header.encode() + contrast[y : y + sh, x : x + sw].tobytes()).hexdigest()
    meta = dict(key=key, offset=[x, y], not_source_approval=True)
    if key in known:
        return dict(meta, reused=True, shapes=[])
    paths, _ = skeleton_paths(mask)
    if not 2 <= len(paths) <= 28 or sum(len(p["points"]) for p in paths) > 160:
        return
    restricted = len(paths) > 16 or any(
        "representation" in p or p["stroke_width"] > 20 or len(p["points"]) > 128 for p in paths
    )
    anchor(paths, ports, mask.shape)
    additions = stubs(mask, paths, ports)
    best = None
    for curves in () if restricted else (True, False):
        for adjust in (False, True):
            shapes = primitives(paths, curves, adjust)
            if len(shapes) <= 4 and not holes and all(s["kind"] == "line" for s in shapes):
                if all(min(abs(np.array(s["start"]) - s["end"])) <= 1 for s in shapes):
                    continue
            options = [shapes]
            if additions and len(shapes) + len(additions) <= 16:
                options.append(shapes + additions)
            for candidate in options:
                score = compatible(mask, topology, candidate)
                if score is None:
                    continue
                rank = (len(candidate), sum(s["kind"] == "polyline" for s in candidate), *score)
                if best is None or rank < best[0]:
                    best = rank, candidate
    result = best[1] if best else None
    if not result and holes >= 2 and mask.sum() <= 800:
        result = thin_alternatives(mask, topology)
    if result:
        measure_mass(result, np.where(mask, contrast, 0) * (255.0 / background))
        return dict(meta, reused=False, shapes=result)


def discover(contrast, origin, background=255):
    """Find smaller structures only inside this observation. Never enlarge the query."""
    from .symbol_search import split_wires

    h, w = contrast.shape
    if max(h, w) < 64 or min(h, w) < 16 or max(h, w) > 480:
        return []
    ink = (contrast >= 32).astype(np.uint8)
    if ink.mean() > 0.25 or ink.sum() < 40:
        return []
    _, _, stats, _ = cv2.connectedComponentsWithStats(split_wires(ink))
    groups = {}
    boxes = []
    for i in np.argsort(-stats[1:, 4])[:16] + 1:
        x, y, dx, dy, mass = map(int, stats[i])
        if min(dx, dy) < 9 or mass < 20 or max(dx, dy) > 220:
            continue
        a, b, c, d = max(0, x - 6), max(0, y - 6), min(w, x + dx + 6), min(h, y + dy + 6)
        if (c - a) * (d - b) > 0.8 * w * h:
            continue
        if any(a < u and b < v and c > left and d > t for left, t, u, v in boxes):
            continue
        local = contrast[b:d, a:c]
        # A truncated glyph is not evidence of a wire. Require a continuous
        # axial run at a queried edge and a genuine branching or curved body.
        # Look outside the sub-box but never outside the authorized parent.
        edges = (
            ink[b:d, max(0, a - 16) : a + 6],
            ink[b:d, c - 6 : c + 16],
            ink[max(0, b - 16) : b + 6, a:c].T,
            ink[d - 6 : d + 16, a:c].T,
        )
        if not any(edge.all(axis=1).any() for edge in edges):
            continue
        hint = reconstruct(local, groups, background)
        if not hint:
            continue
        if not hint["reused"]:
            # Width changes may split one open letter stroke into several paths.
            # A single unbranched chain is insufficient for automatic discovery.
            (components, holes, _), _ = signature((local >= 32).astype(np.uint8))
            if components == 1 and not holes:
                ends = Counter()
                for s in hint["shapes"]:
                    points, closed = vertices(s)
                    if not closed:
                        ends.update(map(tuple, points[[0, -1]].round(3)))
                if max(ends.values(), default=0) < 3:
                    continue
        boxes.append((a, b, c, d))
        ox, oy = origin
        groups.setdefault(hint["key"], []).append([ox + a, oy + b, ox + c, oy + d])
        if len(boxes) >= 8:
            break
    return sorted(groups.values(), key=lambda z: -len(z))
