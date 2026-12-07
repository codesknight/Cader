"""Scoped expected frame pixels, only after an explicit host-bound user intent.

Original image bytes are never changed. This does not approve CAD, glyph roles,
or general wire connections. Existing source ink is retained without erasure.
"""

import math


def frame_target(image, policy, source, evaluation_bounds=None):
    import cv2
    import numpy as np
    from PIL import Image, ImageDraw

    if image.shape != (source["height"], source["width"]) or image.dtype != np.uint8:
        raise ValueError("SOURCE_FRAME_TARGET_DIMENSIONS_INVALID")
    if not isinstance(policy, dict) or policy.get("contract") != "source-user-frame-target/1":
        raise ValueError("SOURCE_FRAME_TARGET_INVALID")
    facts, frames = policy.get("confirmations"), policy.get("frames")
    if (
        not isinstance(facts, list)
        or not 1 <= len(facts) <= 8
        or not isinstance(frames, list)
        or not 1 <= len(frames) <= 128
    ):
        raise ValueError("SOURCE_FRAME_TARGET_INVALID")
    by_id = {}
    for fact in facts:
        box, intent = fact.get("bounds"), fact.get("restoration", {})
        if (
            fact.get("source_sha256") != source["sha256"]
            or fact.get("classification") != "frame-outline-intent"
            or not isinstance(fact.get("receipt_id"), str)
            or len(fact["receipt_id"]) != 64
            or any(c not in "0123456789abcdef" for c in fact["receipt_id"])
            or not isinstance(box, list)
            or len(box) != 4
            or any(type(n) is not int for n in box)
            or not 0 <= box[0] < box[2] <= source["width"]
            or not 0 <= box[1] < box[3] <= source["height"]
            or max(box[2] - box[0], box[3] - box[1]) > 512
            or intent.get("kind") != "complete-frames"
            or type(intent.get("expected_count")) is not int
            or not 1 <= intent["expected_count"] <= 16
            or not isinstance(intent.get("description"), str)
            or not intent["description"].strip()
            or len(intent["description"]) > 1000
            or fact["receipt_id"] in by_id
        ):
            raise ValueError("SOURCE_FRAME_CONFIRMATION_INVALID")
        by_id[fact["receipt_id"]] = fact
    background = float(np.median([image[0, 0], image[0, -1], image[-1, 0], image[-1, -1]]))
    ink = ((background - image.astype(np.float32)) >= 32).astype(np.uint8)
    distances = cv2.distanceTransform(1 - ink, cv2.DIST_L2, 5)
    density = np.clip((background - image.astype(np.float32)) / max(background, 1), 0, 1)
    result = image.copy()
    witnesses, seen, per_fact = [], set(), {}
    for frame in frames:
        bounds, width, receipt = (
            frame.get("bounds"),
            frame.get("width"),
            frame.get("confirmation_id"),
        )
        fact = by_id.get(receipt)
        if (
            not fact
            or not isinstance(frame.get("item_id"), str)
            or not frame["item_id"]
            or not isinstance(bounds, list)
            or len(bounds) != 4
            or any(type(n) not in (int, float) or not math.isfinite(n) for n in bounds)
            or not isinstance(width, (int, float))
            or isinstance(width, bool)
            or not math.isfinite(width)
            or not 0.5 <= width <= 3
            or bounds[2] - bounds[0] < 4
            or bounds[3] - bounds[1] < 4
            or bounds[0] <= fact["bounds"][0]
            or bounds[1] <= fact["bounds"][1]
            or bounds[2] >= fact["bounds"][2]
            or bounds[3] >= fact["bounds"][3]
        ):
            raise ValueError("SOURCE_FRAME_TARGET_INVALID")
        if evaluation_bounds is not None and (
            bounds[0] <= evaluation_bounds[0]
            or bounds[1] <= evaluation_bounds[1]
            or bounds[2] >= evaluation_bounds[2]
            or bounds[3] >= evaluation_bounds[3]
        ):
            raise ValueError("SOURCE_FRAME_TARGET_OUTSIDE_GROUP")
        key = tuple(bounds)
        if key in seen:
            raise ValueError("SOURCE_FRAME_TARGET_DUPLICATE")
        seen.add(key)
        per_fact[receipt] = per_fact.get(receipt, 0) + 1
        if per_fact[receipt] > fact["restoration"]["expected_count"]:
            raise ValueError("SOURCE_FRAME_TARGET_COUNT")
        x0, y0, x1, y1 = bounds
        corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]

        def distance(point):
            x, y = point
            if not 0 <= round(x) < source["width"] or not 0 <= round(y) < source["height"]:
                return float(source["width"] + source["height"] + 1)
            return float(distances[round(y), round(x)])

        edges, measured_widths = [], []
        for start, end in zip(corners, corners[1:] + corners[:1], strict=True):
            count = max(5, math.ceil(math.dist(start, end) * 2))
            samples = np.linspace(start, end, count)
            edges.append(sum(distance(p) <= 1.5 for p in samples) / count)
            for x, y in samples[count // 4 : 3 * count // 4]:
                if distance((x, y)) > 1.5:
                    continue
                xx, yy = round(x), round(y)
                cross = (
                    density[max(0, yy - 3) : yy + 4, xx]
                    if start[1] == end[1]
                    else density[yy, max(0, xx - 3) : xx + 4]
                )
                measured_widths.append(float(cross.sum()))
        measured = float(np.median(measured_widths)) if measured_widths else 0.0
        width_supported = measured > 0 and measured * 0.6 <= width <= measured * 1.35 + 0.1
        anchored = (
            width_supported
            and all(distance(p) <= 2.5 for p in corners)
            and sum(n >= 0.5 for n in edges) >= 3
            and sum(edges) / 4 >= 0.55
        )
        witnesses.append(
            {
                "item_id": frame["item_id"],
                "corner_max_distance": max(distance(p) for p in corners),
                "edge_support": edges,
                "measured_width": measured,
                "width_supported": width_supported,
                "anchored": anchored,
            }
        )
        if not anchored:
            continue
        left, top, right, bottom = (
            max(0, math.floor(x0) - 3),
            max(0, math.floor(y0) - 3),
            min(source["width"], math.ceil(x1) + 4),
            min(source["height"], math.ceil(y1) + 4),
        )
        canvas = Image.new("L", ((right - left) * 16, (bottom - top) * 16))
        draw = ImageDraw.Draw(canvas)
        points = [(round((x - left) * 16), round((y - top) * 16)) for x, y in corners + corners[:1]]
        draw.line(points, fill=255, width=max(1, round(width * 16)), joint="curve")
        alpha = np.asarray(canvas.resize((right - left, bottom - top), Image.Resampling.BOX))
        patch = result[top:bottom, left:right]
        # Preserve source gray values; add only pixels not already counted as ink.
        patch[:] = np.where(ink[top:bottom, left:right] > 0, patch, np.minimum(patch, 255 - alpha))
    eligible = all(w["anchored"] for w in witnesses)
    if not eligible:
        result = image.copy()  # No partial target approval from an invalid frame set.
    added = int((((background - result.astype(np.float32)) >= 32) & (ink == 0)).sum())
    report = {
        "contract": "source-confirmed-frame-target/1",
        "eligible": eligible,
        "confirmations": facts,
        "frames": frames,
        "witnesses": witnesses,
        "added_pixels": added,
        "raw_source_pixels": int(ink.sum()),
        "quality_accepted": False,
        "scope": (
            "Expected frame outlines only; source ink retained, "
            "no arbitrary wire closure or CAD acceptance"
        ),
    }
    return result, report
