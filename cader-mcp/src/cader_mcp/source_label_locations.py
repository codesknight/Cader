"""Bounded local OCR coordinates are hypotheses, never source/write approval."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from numbers import Real
from pathlib import Path


def map_quad(quad, crop, rotation):
    x, y, width, height = crop
    if rotation not in (0, 90) or len(quad) != 4:
        raise ValueError("SOURCE_LABEL_LOCATION_QUAD_INVALID")
    view_width, view_height = (width, height) if rotation == 0 else (height, width)
    points = []
    for row in quad:
        if len(row) != 2 or any(
            isinstance(n, bool) or not isinstance(n, Real) or not math.isfinite(n) for n in row
        ):
            raise ValueError("SOURCE_LABEL_LOCATION_QUAD_INVALID")
        u, v = map(float, row)
        if not (0 <= u <= view_width and 0 <= v <= view_height):
            raise ValueError("SOURCE_LABEL_LOCATION_QUAD_INVALID")
        points.append([x + u, y + v] if rotation == 0 else [x + v, y + height - u])
    bounds = [
        math.floor(min(p[0] for p in points)),
        math.floor(min(p[1] for p in points)),
        math.ceil(max(p[0] for p in points)),
        math.ceil(max(p[1] for p in points)),
    ]
    if bounds[0] >= bounds[2] or bounds[1] >= bounds[3]:
        raise ValueError("SOURCE_LABEL_LOCATION_QUAD_INVALID")
    return points, bounds


def inspect_payload(payload, engine=None):
    data = Path(payload["source_path"]).read_bytes()
    source = hashlib.sha256(data).hexdigest()
    if source != payload["source_sha256"]:
        raise ValueError("SOURCE_LABEL_LOCATION_IMAGE_CHANGED")
    crop = payload["crop"]
    if (
        not isinstance(crop, list)
        or len(crop) != 4
        or any(type(v) is not int for v in crop)
        or min(crop[:2]) < 0
        or not (0 < crop[2] <= 512 and 0 < crop[3] <= 512)
    ):
        raise ValueError("SOURCE_LABEL_LOCATION_SCOPE_INVALID")
    import cv2
    import numpy as np

    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if image is None or image.shape[0] * image.shape[1] > 50_000_000:
        raise ValueError("SOURCE_LABEL_LOCATION_IMAGE_INVALID")
    x, y, width, height = crop
    if x + width > image.shape[1] or y + height > image.shape[0]:
        raise ValueError("SOURCE_LABEL_LOCATION_SCOPE_INVALID")
    if engine is None:
        from rapidocr import RapidOCR

        engine = RapidOCR(
            params={
                "EngineConfig.onnxruntime.intra_op_num_threads": 2,
                "EngineConfig.onnxruntime.inter_op_num_threads": 1,
            }
        )
    patch = image[y : y + height, x : x + width].copy()
    from cader_mcp.source_typography import inspect_text_ink

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    candidates = []
    for rotation in (0, 90):
        pixels = patch if rotation == 0 else cv2.rotate(patch, cv2.ROTATE_90_CLOCKWISE)
        result = engine(pixels)
        if result.txts is None:
            continue
        for quad, text, score in zip(result.boxes, result.txts, result.scores, strict=True):
            if not isinstance(text, str) or not text.strip() or len(text) > 256:
                continue
            if any(ord(c) < 32 for c in text) or not math.isfinite(score) or not 0 <= score <= 1:
                continue
            points, bounds = map_quad(quad, crop, rotation)
            key = json.dumps([source, rotation, bounds, text], ensure_ascii=False)
            isolated = inspect_text_ink(gray, {"id": "local", "bounds": bounds, "rotation": 0})
            candidates.append(
                {
                    "id": hashlib.sha256(key.encode()).hexdigest()[:24],
                    "text_hypothesis": text.strip(),
                    "bounds": bounds,
                    "quad": points,
                    "input_rotation_clockwise": rotation,
                    "score_not_acceptance": float(score),
                    "isolation_status": isolated["status"],
                    "ink_bounds": isolated["ink_bounds"],
                    "touches_crop_edge": (
                        bounds[0] <= x + 2
                        or bounds[1] <= y + 2
                        or bounds[2] >= x + width - 2
                        or bounds[3] >= y + height - 2
                    ),
                    "source_approved": False,
                }
            )
    report = {
        "contract": "cader-source-label-locations/1",
        "method": "bounded-rapidocr-orthogonal/1",
        "source_sha256": source,
        "crop": crop,
        "candidates": sorted(candidates, key=lambda c: -c["score_not_acceptance"])[:16],
        "quality_accepted": False,
    }
    from .drawing_priors import load_prior

    prior = load_prior()
    if prior:
        extra = separated_readings(patch, engine, crop, candidates, prior)
        if extra:
            report["separated_ocr"] = extra
    return report


def separation_view(patch, model):
    """Spend a third OCR pass only where a removed line is close to possible glyph ink."""
    import cv2
    import numpy as np

    from .drawing_priors import suppress

    view = suppress(patch, model)
    if view is None:
        return None
    clean, _ = view
    gray = cv2.cvtColor(clean, cv2.COLOR_BGR2GRAY)
    ink = gray < 160 if np.median(gray) >= 128 else gray > 95
    changed = np.any(clean != patch, axis=2).astype(np.uint8)
    near = cv2.dilate(changed, np.ones((7, 7), np.uint8)).astype(bool)
    _, labels, stats, _ = cv2.connectedComponentsWithStats(ink.astype(np.uint8))
    for index in np.unique(labels[near & ink]):
        _, _, w, h, area = stats[index]
        if (
            3 <= w <= 120
            and 5 <= h <= 96
            and 12 <= area <= 0.85 * w * h
            and max(w, h) <= 5 * min(w, h)
        ):
            return view
    return None


def separated_readings(patch, engine, crop, original, prior):
    """One optional pass, outside the original candidate list and its isolation verdicts."""
    view = separation_view(patch, prior[0])
    if view is None:
        return None
    clean, count = view
    try:
        result = engine(clean)
    except (RuntimeError, ValueError) as error:
        if any(word in str(error).lower() for word in ("memory", "alloc", "paging file")):
            raise
        return None
    if any(getattr(result, key, None) is None for key in ("boxes", "txts", "scores")):
        return None
    seen = {(item["text_hypothesis"], tuple(item["bounds"])) for item in original}
    alternatives = []
    for quad, text, score in zip(result.boxes, result.txts, result.scores, strict=False):
        if (
            not isinstance(text, str)
            or not text.strip()
            or len(text) > 128
            or not text.isprintable()
            or isinstance(score, bool)
            or not isinstance(score, Real)
            or not 0.85 <= score <= 1
        ):
            continue
        try:
            _, bounds = map_quad(quad, crop, 0)
        except (TypeError, ValueError):
            continue
        key = (text.strip(), tuple(bounds))
        if key in seen:
            continue
        seen.add(key)
        alternatives.append(
            {"text_hypothesis": key[0], "bounds": bounds, "score_not_acceptance": float(score)}
        )
    if not alternatives:
        return None
    return {
        "asset_sha256": prior[1],
        "removed_pixels": count,
        "not_source_approval": True,
        "alternatives": sorted(alternatives, key=lambda a: -a["score_not_acceptance"])[:4],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("input")
    parser.add_argument("output")
    args = parser.parse_args()
    result = inspect_payload(json.loads(Path(args.input).read_text(encoding="utf-8")))
    with Path(args.output).open("x", encoding="utf-8") as output:
        json.dump(result, output, ensure_ascii=False, allow_nan=False)


if __name__ == "__main__":
    main()
