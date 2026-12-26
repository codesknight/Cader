"""Local measurements on original monochrome ink. Never interpolate a broken lead."""

import cv2
import numpy as np


def solid_dot(ink, x, y):
    """A compact round centre with four continuous, narrow arms at the same axes."""
    if min(x, y, ink.shape[1] - x - 1, ink.shape[0] - y - 1) < 11:
        return False
    patch = ink[y - 11 : y + 12, x - 11 : x + 12]
    if not patch[:, 11].all() or not patch[11].all():
        return False
    widths = []
    for arm in (patch[0], patch[-1], patch[:, 0], patch[:, -1]):
        hits = np.flatnonzero(arm)
        if (
            len(hits) > 7
            or hits[-1] - hits[0] != len(hits) - 1
            or abs(int(hits[-1] + hits[0]) - 22) > 1
        ):
            return False
        widths.append(len(hits))
    # Outside the two strokes the filled area must extend in every quadrant.
    inner = max(widths) // 2 + 1
    for i in (-1, 1):
        for j in (-1, 1):
            block = patch[11::i, 11::j]
            if (
                not block[: inner + 1, : inner + 1].all()
                or not block[inner + 1, inner]
                or not block[inner, inner + 1]
                or block[7, 7]
            ):
                return False
            # Exclude a filled square with four leads. In a disk, rows narrow
            # away from the axis and the outermost row retreats on both sides.
            corner = block[inner:10, inner:10]
            if corner.sum() == corner.any(axis=0).sum() * corner.any(axis=1).sum():
                return False
    return True


def branch_center(view, edge, row):
    """Find the centre of a transverse stroke observed from a horizontal lead."""
    if min(edge, row, view.shape[1] - 1 - edge, view.shape[0] - 1 - row) < 13:
        return edge
    p = view[row - 13 : row + 14, edge - 10 : edge + 11]
    centres = set()
    for arm in (p[:4], p[-4:]):
        hits = np.flatnonzero(arm.all(axis=0))
        if not len(hits):
            continue
        if len(hits) > 7 or hits[-1] - hits[0] != len(hits) - 1:
            return edge
        centre = int(hits[0] + hits[-1]) // 2
        if not hits[0] <= 10 <= hits[-1] and not solid_dot(view, edge + centre - 10, row):
            return edge
        if not (p[:14, centre].all() or p[13:, centre].all()):
            return edge
        centres.add(centre)
    if len(centres) != 1:
        return edge
    mid = centres.pop()
    if not p[13, min(mid, 10) : max(mid, 10) + 1].all():
        return edge
    return edge + mid - 10


def opposite(ports, box, axis):
    """A single centred lead on either side and no other long lead."""
    if len(ports) != 2:
        return False
    a, b = (p["start"] for p in ports)
    return (
        a[axis] == box[axis]
        and b[axis] == box[axis + 2] - 1
        and a[1 - axis] == b[1 - axis]
        and abs(2 * a[1 - axis] - box[1 - axis] - box[3 - axis] + 1) <= 2
    )


def circular_outline(crop):
    """Check the measured perimeter before extending bounds. Text can be nearly square."""
    h, w = crop.shape
    if abs(h - w) > 2:
        return False
    angle = np.arange(64) * (2 * np.pi / 64)
    x = np.rint((1 + np.cos(angle)) * (w - 1) / 2).astype(int)
    y = np.rint((1 + np.sin(angle)) * (h - 1) / 2).astype(int)
    # Allow a single pixel of quantization only for measuring the outline.
    support = cv2.dilate(crop, np.ones((3, 3), np.uint8))
    if support[y, x].mean() < 0.94:
        return False
    # A labelled ring may enclose an identifier. Only allow an empty centre
    # or a symmetric pair of diagonals. Never absorb arbitrary lettering.
    yy, xx = np.ogrid[:h, :w]
    dx = np.abs(xx - (w - 1) / 2)
    dy = np.abs(yy - (h - 1) / 2)
    core = np.hypot(dx, dy) < min(w, h) * 0.38
    if not crop[core].any():
        return True
    if crop[core & (np.abs(dx - dy) > 2)].any():
        return False
    return bool(support[core & (np.abs(dx - dy) < 1)].all())


def rectangular_cores(patch):
    """Closed empty rectangular cavities whose sides may have been cut by lead removal."""
    contours, _ = cv2.findContours(patch, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        if not (16 <= min(w, h) and max(w, h) <= 240 and 1.6 <= max(w, h) / min(w, h) <= 5):
            continue
        frame = patch[y : y + h, x : x + w]
        if (
            min(frame[0].mean(), frame[-1].mean(), frame[:, 0].mean(), frame[:, -1].mean()) < 0.92
            or frame[1:-1, 1:-1].any()
        ):
            continue
        yield x, y, w, h
