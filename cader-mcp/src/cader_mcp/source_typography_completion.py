"""Suggest a bounded complete component box; never approve the rejected input."""

import argparse
import hashlib
import json
from pathlib import Path


def completion_hypothesis(image, item):
    import cv2
    import numpy as np

    from .source_typography import inspect_text_ink

    x, y, a, b = item["bounds"]
    height, width = image.shape
    pad = 8
    left, top, right, bottom = (
        max(0, x - pad),
        max(0, y - pad),
        min(width, a + pad),
        min(height, b + pad),
    )
    _, ink = cv2.threshold(
        image[top:bottom, left:right], 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU
    )
    _, labels, stats, _ = cv2.connectedComponentsWithStats((ink > 127).astype(np.uint8), 8)
    selected = set(np.unique(labels[y - top : b - top, x - left : a - left])) - {0}
    if not selected:
        return None
    boxes = [stats[i] for i in selected]
    # A wire/border reaching the search edge is not a complete label witness.
    if any(
        xx == 0 or yy == 0 or xx + w >= right - left or yy + h >= bottom - top
        for xx, yy, w, h, _ in boxes
    ):
        return None
    bounds = [
        min(x, left + min(v[0] for v in boxes) - 1),
        min(y, top + min(v[1] for v in boxes) - 1),
        max(a, left + max(v[0] + v[2] for v in boxes) + 1),
        max(b, top + max(v[1] + v[3] for v in boxes) + 1),
    ]
    bounds = list(map(int, bounds))
    if bounds == item["bounds"] or max(bounds[2] - bounds[0], bounds[3] - bounds[1]) > 512:
        return None
    proof = inspect_text_ink(image, {**item, "bounds": bounds})
    if proof["status"] != "clear":
        return None
    return {
        "contract": "source-component-box-hypothesis/1",
        "bounds": bounds,
        "ink_bounds": proof["ink_bounds"],
        "max_expansion_pixels": pad,
        "source_approved": False,
        "quality_accepted": False,
    }


def inspect_payload(payload):
    import cv2
    import numpy as np

    from .source_typography import inspect_payload as inspect_original

    report = inspect_original(payload)
    data = Path(payload["source_path"]).read_bytes()
    if hashlib.sha256(data).hexdigest() != payload["source_sha256"]:
        raise ValueError("SOURCE_TEXT_INK_IMAGE_CHANGED")
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_GRAYSCALE)
    for row, item in zip(report["items"], payload["items"], strict=True):
        if row["status"] == "uncertain":
            hint = completion_hypothesis(image, item)
            if hint is not None:
                row["completion_hypothesis"] = hint
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("input")
    parser.add_argument("output")
    args = parser.parse_args()
    result = inspect_payload(json.loads(Path(args.input).read_text(encoding="utf-8")))
    with Path(args.output).open("x", encoding="utf-8") as output:
        json.dump(result, output, ensure_ascii=False, allow_nan=False)
