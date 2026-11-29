"""Conservative proposal evidence for source-supported short ink connections.

No registration, CAD calls, engineering semantics or acceptance. Unlike a
rounded OpenCV stroke, the topology proxy uses butt-ended segment bodies.
"""

import hashlib
import json
import math


def polyline_bodies(shape, paths, *, supersample=8):
    import cv2
    import numpy as np

    if supersample not in {1, 2, 4, 8} or shape[0] * shape[1] * supersample**2 > 20_000_000:
        raise ValueError("SOURCE_STROKE_PROXY_REQUIRES_TILING")
    mask = np.zeros((shape[0] * supersample, shape[1] * supersample), np.uint8)
    for path in paths:
        width = float(path["stroke_width"])
        points = np.asarray(path["points"], dtype=float)
        if not math.isfinite(width) or not 0 < width <= 1000 or not np.isfinite(points).all():
            raise ValueError("SOURCE_STROKE_PROXY_INVALID")
        if path["closed"]:
            points = np.vstack([points, points[:1]])
        for a, b in zip(points, points[1:], strict=False):
            delta = b - a
            length = float(np.linalg.norm(delta))
            if length == 0:
                continue
            normal = np.array([-delta[1], delta[0]]) * width / (2 * length)
            quad = np.asarray([a + normal, b + normal, b - normal, a - normal])
            cv2.fillConvexPoly(
                mask,
                np.rint(((quad + 0.5) * supersample - 0.5) * 256).astype(np.int32),
                255,
                cv2.LINE_AA,
                8,
            )
    if supersample != 1:
        mask = cv2.resize(mask, (shape[1], shape[0]), interpolation=cv2.INTER_AREA)
    return mask


def short_ink_bridges(gray, rendered, excluded=None, *, max_missing_pixels=12):
    import cv2
    import numpy as np
    from skimage.morphology import skeletonize

    if gray.shape != rendered.shape or gray.ndim != 2:
        raise ValueError("SOURCE_CONNECTIVITY_DIMENSIONS_INVALID")
    background = float(np.median([gray[0, 0], gray[0, -1], gray[-1, 0], gray[-1, -1]]))
    weak = background - gray.astype(np.float32) >= 64
    skeleton = skeletonize(weak)
    native = rendered > 127
    if excluded is not None:
        if excluded.shape != gray.shape:
            raise ValueError("SOURCE_CONNECTIVITY_MASK_INVALID")
        skeleton &= excluded == 0
        native &= excluded == 0
    missing = skeleton & ~native
    _, labels = cv2.connectedComponents(native.astype(np.uint8), 8)
    count, components, stats, _ = cv2.connectedComponentsWithStats(missing.astype(np.uint8), 8)
    proposals = []
    for component in range(1, count):
        x, y, w, h, area = map(int, stats[component])
        if area > max_missing_pixels or max(w, h) > max_missing_pixels + 2:
            continue
        left, top = max(0, x - 1), max(0, y - 1)
        right, bottom = min(gray.shape[1], x + w + 1), min(gray.shape[0], y + h + 1)
        member = components[top:bottom, left:right] == component
        border = cv2.dilate(member.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
        touches = border & skeleton[top:bottom, left:right] & native[top:bottom, left:right]
        attached = set(map(int, labels[top:bottom, left:right][touches])) - {0}
        if len(attached) < 2:
            continue
        nodes = set(zip(*np.nonzero(member | touches), strict=True))
        adjacency = {}
        for py, px in nodes:
            adjacency[py, px] = [
                (py + dy, px + dx)
                for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1))
                if (py + dy, px + dx) in nodes
                and not (dy and dx and ((py, px + dx) in nodes or (py + dy, px) in nodes))
            ]
        used = set()
        for start in sorted(nodes, key=lambda p: len(adjacency[p]) == 2):
            for first in adjacency[start]:
                edge = tuple(sorted((start, first)))
                if edge in used:
                    continue
                used.add(edge)
                walk = [start, first]
                previous, current = start, first
                while len(adjacency[current]) == 2 and current != start:
                    following = next(p for p in adjacency[current] if p != previous)
                    edge = tuple(sorted((current, following)))
                    if edge in used:
                        break
                    used.add(edge)
                    walk.append(following)
                    previous, current = current, following
                if len(walk) < 2 or not any(member[p] for p in walk):
                    continue
                points = [[int(px + left), int(py + top)] for py, px in walk]
                length = sum(math.dist(a, b) for a, b in zip(points, points[1:], strict=False))
                digest = hashlib.sha256(
                    json.dumps(points, separators=(",", ":")).encode()
                ).hexdigest()[:20]
                proposals.append(
                    {
                        "id": "bridge_" + digest,
                        "kind": "path",
                        "points": points,
                        "closed": False,
                        "bounds": [
                            min(p[0] for p in points),
                            min(p[1] for p in points),
                            max(p[0] for p in points),
                            max(p[1] for p in points),
                        ],
                        "pixel_length": round(length, 6),
                        "stroke_width": 0.5,
                        "status": "proposal",
                        "source_only_review_required": True,
                    }
                )
    return proposals
