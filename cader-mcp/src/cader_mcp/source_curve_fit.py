"""Bounded, readonly source-pixel curve proposals. Never drawing authority."""

import copy
import heapq
import math


def straight_stroke_candidate(item, roi, left, top):
    """Offer a chord only when every sampled source pixel contains ink.

    Keep endpoints and direction; a small internal digitization kink may be
    removed. This is a proposal, never evidence of topology or CAD authority.
    Closed/branching/backtracking paths and source whitespace are not bridged.
    """
    import cv2
    import numpy as np

    from .source_index import source_ink

    if item["closed"] or len(item["points"]) < 2:
        return None
    points = np.asarray(item["points"], dtype=float)
    first, last = points[0], points[-1]
    vector = last - first
    length = float(np.linalg.norm(vector))
    if length < 4:
        return None
    projection = (points - first) @ vector / length**2
    perpendicular = np.linalg.norm(points - first - projection[:, None] * vector, axis=1)
    if (
        float(perpendicular.max()) > 1.25
        or float(projection.min()) < -0.01
        or float(projection.max()) > 1.01
        or np.any(np.diff(projection) < -0.01)
    ):
        return None
    ink, _ = source_ink(roi)
    distance = cv2.distanceTransform(ink, cv2.DIST_L2, 3)
    pixels = np.rint(
        first + np.linspace(0, 1, math.ceil(length * 4) + 1)[:, None] * vector - [left, top]
    ).astype(int)
    if any(
        not (0 <= x < ink.shape[1] and 0 <= y < ink.shape[0]) or not ink[y, x] for x, y in pixels
    ):
        return None
    width = round(float(np.median([max(0.5, 2 * distance[y, x] - 1) for x, y in pixels])), 3)
    if not 0.25 <= width <= 20:
        return None
    width_changed = abs(width - item["stroke_width"]) > item["stroke_width"] * 0.2
    if not width_changed:
        width = item["stroke_width"]
    if float(perpendicular.max()) < 0.35 and not width_changed:
        return None  # No visible change: do not rebuild a correct straight path.
    return {**copy.deepcopy(item), "points": [first.tolist(), last.tolist()], "stroke_width": width}


def connected_stroke_candidate(item, roi, left, top):
    """Follow actual connected source ink between retained ordered anchors.

    This bounded fallback is not a symbol recognizer. No white gap is bridged,
    no anchor is removed, and no disconnected component is silently selected.
    """
    import cv2
    import numpy as np

    from .source_index import source_ink

    ink, _ = source_ink(roi)
    distance = cv2.distanceTransform(ink, cv2.DIST_L2, 3)

    def anchor(point):
        x, y = point[0] - left, point[1] - top
        candidates = [
            ((a - x) ** 2 + (b - y) ** 2, (a, b))
            for b in range(max(0, math.floor(y) - 2), min(ink.shape[0], math.ceil(y) + 3))
            for a in range(max(0, math.floor(x) - 2), min(ink.shape[1], math.ceil(x) + 3))
            if ink[b, a] and (a - x) ** 2 + (b - y) ** 2 <= 4
        ]
        return min(candidates)[1] if candidates else None

    def route(start, target):
        pending = [(math.dist(start, target), 0.0, start)]
        best, prior = {start: 0.0}, {}
        while pending and len(best) <= 20000:
            _, cost, point = heapq.heappop(pending)
            if cost != best[point]:
                continue
            if point == target:
                path = [point]
                while point != start:
                    point = prior[point]
                    path.append(point)
                return path[::-1]
            if cost > max(32, 4 * math.dist(start, target) + 12):
                continue
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    x, y = point[0] + dx, point[1] + dy
                    if (
                        not (dx or dy)
                        or not (0 <= x < ink.shape[1] and 0 <= y < ink.shape[0])
                        or not ink[y, x]
                    ):
                        continue
                    next_point, next_cost = (x, y), cost + math.hypot(dx, dy)
                    if next_cost < best.get(next_point, math.inf):
                        best[next_point], prior[next_point] = next_cost, point
                        heapq.heappush(
                            pending,
                            (next_cost + math.dist(next_point, target), next_cost, next_point),
                        )
        return None

    anchors = [anchor(p) for p in item["points"]]
    if any(p is None for p in anchors):
        return None
    output, widths = [item["points"][0]], []
    ends = list(range(1, len(anchors))) + ([0] if item["closed"] else [])
    for first, last in zip(range(len(anchors)), ends, strict=False):
        pixels = route(anchors[first], anchors[last])
        if not pixels:
            return None
        widths.extend(max(0.5, 2 * float(distance[y, x]) - 1) for x, y in pixels)
        simplified = cv2.approxPolyDP(np.asarray(pixels, dtype=np.float32), 0.65, False).reshape(
            -1, 2
        )
        for x, y in simplified:
            p = [float(x + left), float(y + top)]
            if p != output[-1]:
                output.append(p)
        p = item["points"][last]
        if p != output[-1]:
            output.append(p)
    if item["closed"] and output[-1] == output[0] and item["points"][-1] != item["points"][0]:
        output.pop()
    if not len(item["points"]) <= len(output) <= 256:
        return None
    width = round(float(np.median(widths)), 3)
    if abs(width - item["stroke_width"]) <= item["stroke_width"] * 0.2:
        width = item["stroke_width"]
    candidate = {**copy.deepcopy(item), "points": output, "stroke_width": width}
    return candidate if candidate != item else None


def curve_candidate(item, circles, step=3):
    """Retain ordered vertices/endpoints; only densify locally supported bends."""
    import numpy as np

    points = item["points"]
    output, curved = [], 0
    ends = points[1:] + ([points[0]] if item["closed"] else [])
    for first, last in zip(points, ends, strict=False):
        first, last = np.asarray(first, dtype=float), np.asarray(last, dtype=float)
        output.append(first.tolist())
        length = float(np.linalg.norm(last - first))
        if length < 2:
            continue
        candidates = []
        for x, y, radius in circles:
            center = np.array([x, y])
            error = abs(np.linalg.norm(first - center) - radius) + abs(
                np.linalg.norm(last - center) - radius
            )
            if error <= 4 and length < radius * 1.25:
                candidates.append((float(error), center, radius))
        if not candidates:
            continue
        _, center, radius = min(candidates, key=lambda value: value[0])
        middle = (first + last) / 2
        outward = middle - center
        norm = float(np.linalg.norm(outward))
        if not norm:
            continue
        sagitta = radius - math.sqrt(max(0, radius**2 - length**2 / 4))
        control = middle + outward / norm * (2 * sagitta)
        divisions = max(2, math.ceil(length / step))
        for index in range(1, divisions):
            ratio = index / divisions
            output.append(
                (
                    (1 - ratio) ** 2 * first + 2 * (1 - ratio) * ratio * control + ratio**2 * last
                ).tolist()
            )
        curved += 1
    if not item["closed"]:
        output.append(points[-1])
    result = copy.deepcopy(item)
    result["points"] = [[float(v) for v in point] for point in output]
    return result, curved


def fit_paths(image_path, request):
    import cv2
    import numpy as np

    from .source_residual import path_support

    # Reuse the source hash/dimension checks; this does not approve old geometry.
    items = request["items"]
    if not items or len(items) > 8:
        raise ValueError("SOURCE_CURVE_SCOPE_INVALID")
    for item in items:
        points = item.get("points", [])
        if (
            item.get("kind") != "path"
            or not 2 <= len(points) <= 256
            or not isinstance(item.get("closed"), bool)
            or any(
                len(point) != 2
                or any(not math.isfinite(value) for value in point)
                or not 0 <= point[0] < request["source"]["width"]
                or not 0 <= point[1] < request["source"]["height"]
                for point in points
            )
            or not 0.25 <= item.get("stroke_width", 1) <= 20
        ):
            raise ValueError("SOURCE_CURVE_PATH_INVALID")
    items = [{**item, "stroke_width": item.get("stroke_width", 1)} for item in items]
    request = {**request, "items": items}
    path_support(image_path, request)
    image = cv2.imdecode(np.frombuffer(image_path.read_bytes(), np.uint8), 0)
    if np.median([image[0, 0], image[0, -1], image[-1, 0], image[-1, -1]]) < 128:
        image = 255 - image
    proposals, unavailable = [], []
    for item in items:
        points = np.asarray(item["points"], dtype=float)
        if len(points) < 3 and (
            item["closed"] or float(np.linalg.norm(points[-1] - points[0])) < 4
        ):
            unavailable.append({"id": item["id"], "reason": "INSUFFICIENT_CURVE_VERTICES"})
            continue
        if len(points) > 256:
            unavailable.append({"id": item["id"], "reason": "POINT_LIMIT"})
            continue
        left, top = np.floor(points.min(axis=0)).astype(int) - 4
        right, bottom = np.ceil(points.max(axis=0)).astype(int) + 5
        left, top = max(0, left), max(0, top)
        right, bottom = min(image.shape[1], right), min(image.shape[0], bottom)
        if right <= left or bottom <= top or max(right - left, bottom - top) > 512:
            unavailable.append({"id": item["id"], "reason": "LOCAL_SCOPE_LIMIT"})
            continue
        roi = image[top:bottom, left:right]
        size = min(roi.shape)
        straight = straight_stroke_candidate(item, roi, left, top)
        if size < 12 and straight is None:
            unavailable.append({"id": item["id"], "reason": "INSUFFICIENT_CURVE_EXTENT"})
            continue
        detected = (
            None
            if size < 12
            else cv2.HoughCircles(
                cv2.GaussianBlur(roi, (3, 3), 0.7),
                cv2.HOUGH_GRADIENT,
                1,
                max(5, size / 8),
                param1=80,
                param2=13,
                minRadius=max(4, int(size / 10)),
                maxRadius=max(5, int(size / 2)),
            )
        )
        circles = (
            []
            if detected is None
            else [
                [float(x + left), float(y + top), float(radius)]
                for x, y, radius in detected[0][:16]
            ]
        )
        candidate, count = curve_candidate(item, circles)
        if len(candidate["points"]) > 256:
            candidate, count = curve_candidate(item, circles, step=6)
        strategy = "ordered-arc-densification/1"
        if count < 3 or len(candidate["points"]) > 256:
            candidate = straight or connected_stroke_candidate(item, roi, left, top)
            if candidate is None:
                unavailable.append({"id": item["id"], "reason": "NO_BOUNDED_CANDIDATE"})
                continue
            count, strategy = (
                0,
                ("source-ink-chord/1" if straight is not None else "source-connected-stroke/1"),
            )
        support = path_support(image_path, {"source": request["source"], "items": [candidate]})[
            "checks"
        ][0]
        if not support["source_supported"]:
            unavailable.append({"id": item["id"], "reason": "SOURCE_SUPPORT_REJECTED"})
            continue
        proposals.append(
            {
                "id": item["id"],
                "path": {key: candidate[key] for key in ["points", "closed", "stroke_width"]},
                "curved_segments": count,
                "fit_method": strategy,
                "source_support": support,
            }
        )
    return {
        "method": "source-curve-candidate/1",
        "source_sha256": request["source"]["sha256"],
        "proposals": proposals,
        "unavailable": unavailable,
        "coordinate_system": "original-pixels-top-left-y-down",
        "semantics": "not_verified",
        "quality_accepted": False,
        "scope": (
            "Readonly proposals only; Main chooses, existing independent source-model, Native, "
            "Patch and full visual gates remain mandatory. Arc/connected fits retain ordered "
            "anchors; source-ink-chord may remove <=1.25px internal deviations only along "
            "continuous actual ink, keeping endpoints/direction. No CAD writes performed."
        ),
    }
