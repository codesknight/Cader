"""Independent read-only comparison of source ink and native CAD readback.

Coordinates use the declared source-to-WCS transform, never image registration
against the source (which could hide scale/layout errors). Native text boxes are
excluded ONLY after separate literal and rendered-image checks by the Harness.
This report cannot accept a drawing or certify engineering semantics.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

# Fixed local workers must not reserve a numerical-library thread pool per
# request on a CAD workstation. Set these before numpy/OpenCV are imported.
for _thread_variable in (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
):
    os.environ[_thread_variable] = "1"


def raster_path(image, points, closed, width):
    import cv2
    import numpy as np

    pixels = np.rint(points).astype(np.int32)
    if len(pixels) > 1 and np.all(pixels == pixels[0]):
        # A positive subpixel contour covers this source pixel. OpenCV drops
        # degenerate rounded closed polylines; native CAD keeps the true vertices.
        cv2.circle(image, tuple(pixels[0]), 0, 255, -1)
    else:
        cv2.polylines(image, [pixels], closed, 255, width, cv2.LINE_AA)


def compare(image_path, native, *, missing_output=False):
    import cv2
    import numpy as np

    cv2.setNumThreads(1)

    data = Path(image_path).read_bytes()
    source = native["source"]
    if hashlib.sha256(data).hexdigest() != source["sha256"]:
        raise ValueError("REFERENCE_CHANGED_RESELECT_REQUIRED")
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_GRAYSCALE)
    if image is None or image.shape != (source["height"], source["width"]):
        raise ValueError("SOURCE_RESIDUAL_DIMENSIONS_INVALID")
    if np.median([image[0, 0], image[0, -1], image[-1, 0], image[-1, -1]]) < 128:
        image = 255 - image
    # Independent continuous-contrast coverage, NOT the generator's Otsu or
    # connected-component selection. A pale but visible slash must be checked.
    frame_report = None
    if native.get("frame_completion") is not None:
        from .source_frame_target import frame_target

        image, frame_report = frame_target(image, native["frame_completion"], source)
        if not frame_report["eligible"]:
            raise ValueError("SOURCE_FRAME_TARGET_STALE")
    background = float(np.median([image[0, 0], image[0, -1], image[-1, 0], image[-1, -1]]))
    ink = ((background - image.astype(np.float32)) >= 32).astype(np.uint8) * 255
    rendered, text_mask = np.zeros_like(ink), np.zeros_like(ink)
    scale = source["width"] / 1000
    unsupported = []

    def pixel(point):
        return [float(point[0]) * scale, source["height"] - float(point[1]) * scale]

    ids = set()
    for entity in native["entities"]:
        if entity["object_id"] in ids:
            raise ValueError("SOURCE_RESIDUAL_DUPLICATE_ENTITY")
        ids.add(entity["object_id"])
        if entity["type"] in {"AcDbPolyline", "AcDb2dPolyline"}:
            coordinates, stride = entity.get("coordinates", []), entity.get("coordinate_dimension")
            if (
                stride not in {2, 3}
                or len(coordinates) < stride * 2
                or entity.get("normal") != [0, 0, 1]
                or entity.get("elevation") != 0
            ):
                unsupported.append(entity["object_id"])
                continue
            points = np.array(
                [pixel(coordinates[i : i + stride]) for i in range(0, len(coordinates), stride)]
            )
            width = max(1, round(float(entity.get("constant_width", 0)) * scale))
            if (
                not np.isfinite(points).all()
                or width > 1000
                or (points < -2).any()
                or (points[:, 0] > source["width"] + 2).any()
                or (points[:, 1] > source["height"] + 2).any()
            ):
                unsupported.append(entity["object_id"])
                continue
            raster_path(rendered, points, entity.get("closed") is True, width)
        elif (
            entity["type"] == "AcDbText"
            and entity["object_id"] in native["verified_text_entity_ids"]
        ):
            box = entity["bounding_box"]
            a, b = pixel([box["min"][0], box["max"][1]]), pixel([box["max"][0], box["min"][1]])
            cv2.rectangle(
                text_mask, tuple(np.floor(a).astype(int)), tuple(np.ceil(b).astype(int)), 255, -1
            )
        else:
            unsupported.append(entity["object_id"])
    # A separately source/literal/render-verified TEXT may use a different font
    # or fit within the detector's whitespace. Exclude its bound SOURCE box,
    # not just the CAD bbox, only for an explicitly verified real Native ID.
    for row in native.get("verified_source_text_bounds", []):
        if row["entity_id"] not in native["verified_text_entity_ids"] or not any(
            e["object_id"] == row["entity_id"] and e["type"] == "AcDbText"
            for e in native["entities"]
        ):
            raise ValueError("SOURCE_TEXT_MASK_UNVERIFIED_ID")
        box = row["bounds"]
        if (
            len(box) != 4
            or not all(isinstance(v, (int, float)) and np.isfinite(v) for v in box)
            or not 0 <= box[0] < box[2] <= source["width"]
            or not 0 <= box[1] < box[3] <= source["height"]
        ):
            raise ValueError("SOURCE_TEXT_MASK_BOUNDS_INVALID")
        cv2.rectangle(
            text_mask,
            tuple(np.floor(box[:2]).astype(int)),
            tuple(np.ceil(box[2:]).astype(int)),
            255,
            -1,
        )
    # Two original pixels cover .65px simplification, antialiasing and integer
    # rasterization; they do not excuse a missing symbol, label or shifted line.
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    mask = text_mask == 0
    expected = (ink > 127) & mask
    actual = (rendered > 127) & mask
    missing = expected & (cv2.dilate(rendered, kernel) <= 127)
    extra = actual & (cv2.dilate(ink, kernel) <= 127)

    def components(binary):
        count, _, stats, _ = cv2.connectedComponentsWithStats(binary.astype(np.uint8), 8)
        return [
            {"bounds": [int(x), int(y), int(x + w), int(y + h)], "pixels": int(area)}
            for x, y, w, h, area in stats[1:count]
            if area >= 12 or max(w, h) >= 16
        ]

    missing_items, extra_items = components(missing), components(extra)
    annotation_mask = np.zeros_like(ink)
    for x, y, a, b in native.get("annotation_bounds", []):
        cv2.rectangle(annotation_mask, (int(x), int(y)), (int(a), int(b)), 255, -1)
    critical = missing & (annotation_mask > 0)
    # A decimal point is small but significant. Annotation regions do not use
    # the noise-size exception for unrepresented source pixels. Native TEXT is
    # excluded above only because literal and rendered readability are separate.
    critical_pixels = int(critical.sum())
    report = {
        "version": 1,
        **({"frame_completion": frame_report} if frame_report is not None else {}),
        "source_sha256": source["sha256"],
        "snapshot_sha256": native["snapshot_sha256"],
        "document": native["document"],
        "coordinate_system": "declared-native-WCS-to-original-pixels-no-registration",
        "tolerance_pixels": 2,
        "source_ink_method": "independent-background-contrast/1",
        "minimum_background_contrast": 32,
        "expected_ink_pixels": int(expected.sum()),
        "actual_ink_pixels": int(actual.sum()),
        "missing_pixels": int(missing.sum()),
        "extra_pixels": int(extra.sum()),
        "missing": missing_items,
        "extra": extra_items,
        "unsupported_entity_ids": unsupported,
        "separately_verified_text_ids": native["verified_text_entity_ids"],
        "separately_verified_source_text_bounds": native.get("verified_source_text_bounds", []),
        "annotation_missing_pixels": critical_pixels,
        "geometry_residual_clear": not unsupported
        and not missing_items
        and not extra_items
        and not critical_pixels,
        "quality_accepted": False,
        "semantics": "not_verified",
        "limitations": (
            "Native raster comparison only; literal text, actual CAD rendering, "
            "full source coverage and global visual review remain required."
        ),
    }
    return (report, missing) if missing_output else report


def propose_gaps(image_path, native):
    """Additive source-pixel proposals only. Never mutate or accept CAD."""
    import cv2
    import numpy as np

    from .source_index import coherent_paths, skeleton_paths

    report, missing = compare(image_path, native, missing_output=True)
    if report["unsupported_entity_ids"]:
        raise ValueError("SOURCE_GAPS_UNSUPPORTED_NATIVE")
    mask = missing.astype(np.uint8) * 255
    # Existing literal TEXT needs its own review/refit; do not draw over it.
    for x, y, a, b in native.get("excluded_source_text_bounds", []):
        cv2.rectangle(mask, (int(x), int(y)), (int(a), int(b)), 0, -1)
    scope = native.get("gap_scope")
    if scope is not None:
        if not isinstance(scope, dict):
            raise ValueError("SOURCE_GAP_SCOPE_INVALID")
        boxes = scope.get("boxes", [])
        evidence = scope.get("evidence_sha256", "")
        if (
            not isinstance(boxes, list)
            or not 1 <= len(boxes) <= 64
            or not isinstance(evidence, str)
            or len(evidence) != 64
            or any(c not in "0123456789abcdef" for c in evidence)
        ):
            raise ValueError("SOURCE_GAP_SCOPE_INVALID")
        allowed = np.zeros_like(mask)
        for box in boxes:
            if (
                not isinstance(box, list)
                or len(box) != 4
                or any(type(n) is not int for n in box)
                or not 0 <= box[0] < box[2] <= mask.shape[1]
                or not 0 <= box[1] < box[3] <= mask.shape[0]
                or max(box[2] - box[0], box[3] - box[1]) > 512
            ):
                raise ValueError("SOURCE_GAP_SCOPE_INVALID")
            x, y, a, b = box
            allowed[y:b, x:a] = 255
        mask &= allowed
    paths, _ = skeleton_paths(mask)
    proposals = coherent_paths(paths)
    total = len(proposals)
    proposals = proposals[:2048]
    for path in proposals:
        path["representation"] = "unrepresented-source-contrast-proposal"
    return {
        "source_sha256": native["source"]["sha256"],
        "snapshot_sha256": native["snapshot_sha256"],
        "document": native["document"],
        "method": "independent-source-contrast-gaps/1",
        **({"gap_scope": scope} if scope is not None else {}),
        "native_residual": report,
        "proposals": proposals,
        "proposal_count": total,
        "remaining_proposals": total - len(proposals),
        "quality_accepted": False,
        "semantics": "not_verified",
        "scope": (
            "Additive missing source ink outside existing TEXT boxes; "
            "source, Native and visual gates remain mandatory"
        ),
    }


def path_support(image_path, request, *, expected_image=None):
    """Independent source-pixel support, not a semantic or completeness claim."""
    import cv2
    import numpy as np

    cv2.setNumThreads(1)

    data = Path(image_path).read_bytes()
    source = request["source"]
    if hashlib.sha256(data).hexdigest() != source["sha256"]:
        raise ValueError("REFERENCE_CHANGED_RESELECT_REQUIRED")
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_GRAYSCALE)
    if image is None or image.shape != (source["height"], source["width"]):
        raise ValueError("SOURCE_SUPPORT_DIMENSIONS_INVALID")
    if expected_image is not None:
        if expected_image.shape != image.shape or expected_image.dtype != image.dtype:
            raise ValueError("SOURCE_FRAME_TARGET_DIMENSIONS_INVALID")
        image = expected_image
    if np.median([image[0, 0], image[0, -1], image[-1, 0], image[-1, -1]]) < 128:
        image = 255 - image
    background = float(np.median([image[0, 0], image[0, -1], image[-1, 0], image[-1, -1]]))
    ink = ((background - image.astype(np.float32)) >= 32).astype(np.uint8) * 255
    supported = cv2.dilate(ink, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
    items = request["items"]
    if not items or len(items) > 32 or len({i["id"] for i in items}) != len(items):
        raise ValueError("SOURCE_SUPPORT_IDS_INVALID")
    checks = []
    for item in items:
        if item["kind"] != "path":
            raise ValueError("SOURCE_SUPPORT_PATHS_ONLY")
        width = max(1, round(item["stroke_width"]))
        points = np.asarray(item["points"])
        if points.ndim != 2 or points.shape[1] != 2 or not np.isfinite(points).all():
            raise ValueError("SOURCE_SUPPORT_COORDINATES_INVALID")
        margin = width // 2 + 3
        x = max(0, int(np.floor(points[:, 0].min())) - margin)
        y = max(0, int(np.floor(points[:, 1].min())) - margin)
        a = min(source["width"], int(np.ceil(points[:, 0].max())) + margin + 1)
        b = min(source["height"], int(np.ceil(points[:, 1].max())) + margin + 1)
        rendered = np.zeros((b - y, a - x), np.uint8)
        raster_path(rendered, points - [x, y], item["closed"], width)
        count = int((rendered > 127).sum())
        unexplained = int(((rendered > 127) & (supported[y:b, x:a] <= 127)).sum())
        center = np.zeros_like(rendered)
        raster_path(center, points - [x, y], item["closed"], 1)
        center_pixels = int((center > 127).sum())
        center_unexplained = int(((center > 127) & (supported[y:b, x:a] <= 127)).sum())
        checks.append(
            {
                "id": item["id"],
                "source_supported": center_pixels > 0 and center_unexplained == 0,
                "rendered_pixels": center_pixels,
                "unexplained_pixels": center_unexplained,
                "width_envelope_pixels": count,
                "width_envelope_unexplained_pixels": unexplained,
            }
        )
    return {
        "version": 1,
        "method": "independent-source-raster-support/1",
        "source_sha256": source["sha256"],
        "tolerance_pixels": 2,
        "checks": checks,
        "semantics": "not_verified",
        "quality_accepted": False,
        "scope": (
            "Only these proposed centerlines; width/rendered appearance require CAD visual "
            "and full residual checks. No literal, symbol meaning or complete coverage certified."
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("native", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--path-support", action="store_true")
    parser.add_argument("--propose-gaps", action="store_true")
    parser.add_argument("--fit-paths", action="store_true")
    parser.add_argument("--geometry-support", action="store_true")
    args = parser.parse_args()
    raw = args.native.read_bytes()
    request = json.loads(raw)
    if sum([args.path_support, args.propose_gaps, args.fit_paths, args.geometry_support]) > 1:
        raise ValueError("SOURCE_RESIDUAL_MODE_CONFLICT")
    if args.geometry_support:
        from .source_geometry_support import geometry_support

        result = geometry_support(args.image, request)
        result["input_sha256"] = hashlib.sha256(raw).hexdigest()
        with args.output.open("x", encoding="utf-8") as output:
            json.dump(result, output, ensure_ascii=False, separators=(",", ":"))
        return
    if args.fit_paths:
        from .source_curve_fit import fit_paths

        result = fit_paths(args.image, request)
        result["input_sha256"] = hashlib.sha256(raw).hexdigest()
        with args.output.open("x", encoding="utf-8") as output:
            json.dump(result, output, ensure_ascii=False, separators=(",", ":"))
        return
    result = (
        path_support(args.image, request)
        if args.path_support
        else propose_gaps(args.image, request)
        if args.propose_gaps
        else compare(args.image, request)
    )
    result["input_sha256"] = hashlib.sha256(raw).hexdigest()
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(result, output, ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    main()
