"""Reprint small, soft-edged labels while preserving their existing insertion point."""

import cv2
import numpy as np


def small_regions(source, rows, targets, reserved):
    from .sheet_competition import overlap

    for i, (t, target) in enumerate(zip(rows[: len(targets)], targets, strict=True)):
        x, y, r, b = target
        if (
            t["type"] != "TEXT"
            or t.get("align")
            or t.get("rotation")
            or t.get("style", "CADER") not in ("CADER", "CADER_SONG")
            or not 2 <= len(t["value"]) <= 8
            or not t["value"].isalnum()
            or not 15 <= b - y < 42
            or not 12 <= r - x < 350
            or not 10 <= t["height"] <= 54
            or not 0.35 <= t["factor"] <= 1.45
            or abs(t["at"][0] - x) > 4
            or abs(-t["at"][1] - b) > 5
            or min(x, y, source.shape[1] - r, source.shape[0] - b) < 8
        ):
            continue
        # A dark core is often narrower than the original grey fringe. Admit
        # up to two pixels of fringe, then insist on two blank guard pixels.
        patch = source[y - 2 : b + 2, x - 2 : r + 2]
        if not patch.any():
            continue
        for border in (7, 6, 5, 4):
            box = [x - border, y - border, r + border, b + border]
            area = source[y - border : b + border, x - border : r + border]
            if area.sum() == patch.sum() and not any(overlap(box, q) for q in reserved):
                reserved.append(box)
                yield i, box
                break


def options(t, ref, raw):
    if (
        not raw.any()
        or raw[1:-1, 1:-1].sum() != raw.sum()
        or not 0.32 < raw.sum() / ref.sum() < 0.88
    ):
        return
    x, y, w, h = cv2.boundingRect(ref)
    a, c, u, v = cv2.boundingRect(raw)
    if abs(a - x) > 3 or abs(c - y) > 4 or not (0.8 < w / u < 1.24 and 0.76 < h / v < 1.42):
        return
    text = t["value"]
    for mode, face, sx, sy in (
        ("regular", 1, 1, 1),
        ("compact", 1, 0.985, 1.04),
        ("serif", 3 if text.isascii() else 0, 0.91, 1),
        ("fitted", 1, min(1.085, w / u), min(1.12, h / v)),
        ("bearing", 1, 1.03, 0.96),
        ("weight", 3 if text.isascii() else 1, 0.85 if text.isascii() else 1.06, 1.045),
    ):
        height = round(t["height"] * sy, 5)
        factor = round(t["factor"] * sx / sy, 5)
        if not 0.25 <= factor <= 2:
            continue
        yield (
            mode,
            dict(
                type="MTEXT",
                layer=t["layer"],
                style="CADER",
                value=text,
                at=t["at"].copy(),
                height=height,
                factor=factor,
                paragraph=dict(
                    head=1,
                    vertical=2,
                    track=1,
                    family=face,
                    bottom=True,
                    runs=[[factor, 1] for _ in text],
                ),
            ),
        )


def supported(ref, raw, prior):
    """Keep local lines connected and reject collapsed or missing character slots."""
    x, y, w, h = cv2.boundingRect(ref)
    if w < 4 or h < 4:
        return False
    cols = np.any(ref[:, x : x + w], axis=0)
    spans = np.flatnonzero(np.diff(np.r_[False, cols, False])).reshape(-1, 2)
    if abs(raw.sum() / ref.sum() - 1) >= abs(prior.sum() / ref.sum() - 1):
        return False
    for a, b in spans:
        if b - a < 2:
            continue
        source = ref[:, x + a : x + b]
        printed = raw[:, x + a : x + b]
        if not 0.26 <= printed.sum() / source.sum() <= 1.8:
            return False
    return True
