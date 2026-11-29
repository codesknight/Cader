"""Bounded, readonly source-pixel curve proposals. Never drawing authority."""

import copy
import math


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
        if len(points) < 3:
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
        if size < 12:
            unavailable.append({"id": item["id"], "reason": "INSUFFICIENT_CURVE_EXTENT"})
            continue
        detected = cv2.HoughCircles(
            cv2.GaussianBlur(roi, (3, 3), 0.7),
            cv2.HOUGH_GRADIENT,
            1,
            max(5, size / 8),
            param1=80,
            param2=13,
            minRadius=max(4, int(size / 10)),
            maxRadius=max(5, int(size / 2)),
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
        if count < 3 or len(candidate["points"]) > 256:
            unavailable.append({"id": item["id"], "reason": "NO_BOUNDED_CANDIDATE"})
            continue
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
            "Patch and full visual gates remain mandatory. No vertices/endpoints removed or "
            "CAD writes performed."
        ),
    }
