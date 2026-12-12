"""Bounded source ink observations; no literal, entity binding or CAD approval."""

import argparse
import hashlib
import json
from pathlib import Path


def component_observations(image, crop, source):
    import cv2
    import numpy as np

    cv2.setNumThreads(1)
    if not isinstance(crop, list) or len(crop) != 4 or any(type(n) is not int for n in crop):
        raise ValueError("SOURCE_LABEL_COMPONENT_SCOPE_INVALID")
    x, y, width, height = crop
    if (
        min(x, y) < 0
        or min(width, height) < 1
        or max(width, height) > 512
        or x + width > image.shape[1]
        or y + height > image.shape[0]
    ):
        raise ValueError("SOURCE_LABEL_COMPONENT_SCOPE_INVALID")
    if np.median([image[0, 0], image[0, -1], image[-1, 0], image[-1, -1]]) < 128:
        image = 255 - image
    _, mask = cv2.threshold(
        image[y : y + height, x : x + width], 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU
    )
    _, _, stats, _ = cv2.connectedComponentsWithStats((mask > 127).astype(np.uint8), connectivity=8)
    rows = sorted(
        [list(map(int, row)) for row in stats[1:]], key=lambda r: (r[1], r[0], r[2], r[3])
    )
    components = [
        {
            "id": f"C{n + 1:03}",
            "bounds": [x + a, y + b, x + a + w, y + b + h],
            "pixels": pixels,
            "touches_crop_edge": a == 0 or b == 0 or a + w == width or b + h == height,
        }
        for n, (a, b, w, h, pixels) in enumerate(rows[:128])
    ]
    groups = []
    groups_truncated = False
    for axis in ("horizontal", "vertical"):
        along, cross = (0, 1) if axis == "horizontal" else (1, 0)
        available = [c for c in components if not c["touches_crop_edge"]]
        if not available:
            continue
        median_cross = float(
            np.median([c["bounds"][cross + 2] - c["bounds"][cross] for c in available])
        )
        median_along = float(
            np.median([c["bounds"][along + 2] - c["bounds"][along] for c in available])
        )
        available = [
            c
            for c in available
            if c["bounds"][cross + 2] - c["bounds"][cross] <= max(3, median_cross * 2.5)
            and c["bounds"][along + 2] - c["bounds"][along] <= max(8, median_along * 8)
        ]
        lines = []
        for c in sorted(available, key=lambda c: (c["bounds"][along], c["bounds"][cross])):
            b = c["bounds"]
            for line in lines:
                a = line["bounds"]
                overlap = min(a[cross + 2], b[cross + 2]) - max(a[cross], b[cross])
                gap = max(0, b[along] - a[along + 2], a[along] - b[along + 2])
                if (
                    overlap >= 0.3 * min(a[cross + 2] - a[cross], b[cross + 2] - b[cross])
                    and gap <= max(2, median_cross * 1.1)
                    and max(a[cross + 2], b[cross + 2]) - min(a[cross], b[cross])
                    <= max(6, median_cross * 2.5)
                ):
                    line["ids"].append(c["id"])
                    line["bounds"] = [
                        min(a[0], b[0]),
                        min(a[1], b[1]),
                        max(a[2], b[2]),
                        max(a[3], b[3]),
                    ]
                    break
            else:
                lines.append({"ids": [c["id"]], "bounds": list(b)})
        groups_truncated = groups_truncated or len(lines) > 32
        for line in lines[:32]:
            a, b, c, d = line["bounds"]
            groups.append(
                {
                    "axis": axis,
                    "component_ids": line["ids"],
                    "bounds": [
                        max(x, a - 2),
                        max(y, b - 2),
                        min(x + width, c + 2),
                        min(y + height, d + 2),
                    ],
                }
            )
    return {
        "contract": "source-ink-regions/1",
        "source_sha256": source,
        "crop": crop,
        "components": components,
        "row_hypotheses": groups,
        "truncated": len(rows) > 128,
        "row_hypotheses_truncated": groups_truncated,
        "not_source_approval": True,
        "quality_accepted": False,
    }


def inspect_payload(payload, engine=None):
    import cv2
    import numpy as np

    from .source_label_locations import inspect_payload as inspect_original

    report = inspect_original(payload, engine)
    data = Path(payload["source_path"]).read_bytes()
    if hashlib.sha256(data).hexdigest() != payload["source_sha256"]:
        raise ValueError("SOURCE_LABEL_LOCATION_IMAGE_CHANGED")
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_GRAYSCALE)
    report["source_ink_regions"] = component_observations(
        image, payload["crop"], payload["source_sha256"]
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("input")
    parser.add_argument("output")
    args = parser.parse_args()
    report = inspect_payload(json.loads(Path(args.input).read_text(encoding="utf-8")))
    with Path(args.output).open("x", encoding="utf-8") as output:
        json.dump(report, output, ensure_ascii=False, allow_nan=False)
