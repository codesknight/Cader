"""Isolated, read-only pixel observations; existing support worker is unchanged."""

import hashlib
import json
import sys
from pathlib import Path


def source_axis_observations(ink, left, top):
    """Bounded raw pixel spans, not a reconstruction, role or approval."""
    import cv2

    height, width = ink.shape
    length = max(3, min(11, min(height, width) // 3))
    length += 1 - length % 2
    runs = []
    for axis, size in [("horizontal", (length, 1)), ("vertical", (1, length))]:
        opened = cv2.morphologyEx(
            ink, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, size)
        )
        # Never offer pixels invented by border handling or morphology.
        opened = cv2.bitwise_and(opened, ink)
        count, _, stats, _ = cv2.connectedComponentsWithStats(opened, connectivity=8)
        for x, y, w, h, pixels in stats[1:count]:
            x, y, w, h, pixels = map(int, (x, y, w, h, pixels))
            span, thickness = (w, h) if axis == "horizontal" else (h, w)
            if span < length or thickness > max(1, span // 3):
                continue
            start = (
                [left + x, top + y + (h - 1) / 2]
                if axis == "horizontal"
                else [left + x + (w - 1) / 2, top + y]
            )
            end = (
                [left + x + w - 1, start[1]]
                if axis == "horizontal"
                else [start[0], top + y + h - 1]
            )
            runs.append(
                {"axis": axis, "start": start, "end": end, "thickness": thickness, "pixels": pixels}
            )
    runs.sort(key=lambda r: (-r["pixels"], r["axis"], r["start"], r["end"]))
    return {
        "contract": "source-axis-observations/1",
        "coordinate_system": "original-source-pixels",
        "min_run_pixels": length,
        "truncated": len(runs) > 64,
        "runs": runs[:64],
        "not_source_approval": True,
    }


def observe_geometry(image_path, request):
    import cv2
    import numpy as np

    from .source_geometry_support import geometry_support

    if request.get("observations_only") is not True or request.get("items") != []:
        raise ValueError("SOURCE_OBSERVATIONS_ONLY_REQUEST_REQUIRED")
    report = geometry_support(image_path, request)
    # Preserved stroke envelopes can already cover the ROI. Their numeric match
    # is not approval of an empty proposal in this observation-only request.
    report["geometry_supported"] = False
    image = cv2.imdecode(
        np.frombuffer(Path(image_path).read_bytes(), np.uint8), cv2.IMREAD_GRAYSCALE
    )
    if np.median([image[0, 0], image[0, -1], image[-1, 0], image[-1, -1]]) < 128:
        image = 255 - image
    background = float(np.median([image[0, 0], image[0, -1], image[-1, 0], image[-1, -1]]))
    left, top, right, bottom = request["bounds"]
    ink = ((background - image[top:bottom, left:right].astype(np.float32)) >= 32).astype(
        np.uint8
    ) * 255
    if hashlib.sha256(Path(image_path).read_bytes()).hexdigest() != request["source"]["sha256"]:
        raise ValueError("REFERENCE_CHANGED_RESELECT_REQUIRED")
    report["source_observations"] = source_axis_observations(ink, left, top)
    return report


if __name__ == "__main__":
    image_path, input_path, output_path = sys.argv[1:]
    raw = Path(input_path).read_bytes()
    report = observe_geometry(image_path, json.loads(raw))
    report["input_sha256"] = hashlib.sha256(raw).hexdigest()
    with Path(output_path).open("x", encoding="utf-8") as output:
        json.dump(report, output, ensure_ascii=False)
