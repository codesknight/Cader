"""Post-reopen glyph measurements on locked, horizontal text windows only."""

from __future__ import annotations

from math import dist

import cv2
import numpy as np

from . import sheet_layout_audit as layout


def contour_distance(left, right):
    """Symmetric mean nearest boundary distance after centring, without resizing.

    Mark boundary pixel centres on a double-resolution grid so alignment includes
    half-pixel shifts between even and odd bounding boxes. Include inner contours.
    """
    size = np.maximum(left.shape, right.shape)

    def boundary(crop):
        inner = cv2.erode(
            crop, np.ones((3, 3), np.uint8), borderType=cv2.BORDER_CONSTANT, borderValue=0
        )
        points = 2 * np.argwhere(crop != inner) + (size - crop.shape)
        plane = np.ones(2 * size - 1, np.uint8)
        plane[points[:, 0], points[:, 1]] = 0
        return plane

    def distance(a, b):
        d = cv2.distanceTransform(b, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
        # Squared distances on this grid are integers. Recover them before
        # averaging so float32 sqrt roundoff cannot change a tie on replay.
        squared = np.rint(np.square(d[a == 0], dtype=np.float64))
        return float(np.sqrt(squared).mean()) / 2

    a, b = boundary(left), boundary(right)
    return (distance(a, b) + distance(b, a)) / 2


def segments(ink, region):
    """Horizontal projections are provisional. Do not split or merge to fit labels."""
    x, y, r, b = region
    if not (0 <= x < r <= ink.shape[1] and 0 <= y < b <= ink.shape[0]):
        raise ValueError("cell outside image")
    patch = ink[y:b, x:r]
    parts = []
    for start, end in layout.runs(patch.any(axis=0)).tolist():
        _, top, w, h = cv2.boundingRect(patch[:, start:end])
        left = x + start
        top += y
        crop = ink[top : top + h, left : left + w]
        obj = dict(
            box=[left, top, left + w, top + h],
            center=[left + (w - 1) / 2, top + (h - 1) / 2],
            stroke=layout.stroke(crop),
            w=w,
            h=h,
            ink=int(crop.sum()),
        )
        if parts:
            obj["gap"] = left - parts[-1]["box"][2]
            obj["pitch"] = obj["center"][0] - parts[-1]["center"][0]
        parts.append(obj)
    return parts


def glyph(source, proof, original, actual):
    def crop(ink, item):
        x, y, r, b = item["box"]
        return ink[y:b, x:r]

    delta = dict(contour=contour_distance(crop(source, original), crop(proof, actual)))
    layout.delta(delta, "center", actual["center"], original["center"])
    for key in ("w", "h", "stroke", "ink", "gap", "pitch"):
        if key in original:
            delta[key] = actual[key] - original[key]
    return delta


def audit(source, proof, plan, specs):
    """Measure pixels independently of font selection and centre prediction."""
    result = layout.audit(source, proof, plan, specs, model=lambda _: None)
    for case in result["details"]:
        target, printed = (segments(img, case["region"]) for img in (source, proof))
        case.update(target_parts=target, print_parts=printed, glyphs=[])
        if len(target) == len(printed) == case["count"] and case["count"]:
            case["glyphs"] = [
                glyph(source, proof, a, b) for a, b in zip(target, printed, strict=True)
            ]
    return result


def comparison(pairs, higher=False):
    before, after = np.asarray(pairs, dtype=float).T
    delta = after - before if higher else abs(before) - abs(after)
    return dict(
        n=len(pairs),
        before=float(abs(before).mean()),
        after=float(abs(after).mean()),
        bias_before=float(before.mean()),
        bias_after=float(after.mean()),
        improved=int((delta > 1e-9).sum()),
        regressed=int((delta < -1e-9).sum()),
    )


def compare_group(rows):
    pairs = [
        (a, b)
        for old, new in rows
        if old["glyphs"] and new["glyphs"]
        for a, b in zip(old["glyphs"], new["glyphs"], strict=True)
    ]
    errors = {}
    for key in (
        "center",
        "center_x",
        "center_y",
        "contour",
        "stroke",
        "w",
        "h",
        "ink",
        "gap",
        "pitch",
    ):
        values = [(a[key], b[key]) for a, b in pairs if key in a]
        if values:
            errors[key] = comparison(values)
    cells = {}
    for key in ("exact", "f1", "gap_mae", "print_source", "diff_stroke"):
        values = [
            (a["metrics"][key], b["metrics"][key])
            for a, b in rows
            if key in a["metrics"] and key in b["metrics"]
        ]
        if values:
            cells[key] = comparison(values, higher=key in ("f1", "exact"))
    return dict(
        n=len(rows),
        moved=sum(dist(a["anchor"], b["anchor"]) > 1e-9 for a, b in rows),
        characters=sum(a["count"] for a, _ in rows),
        paired=len(pairs),
        excluded_before=[a["index"] for a, _ in rows if not a["glyphs"]],
        excluded_after=[b["index"] for _, b in rows if not b["glyphs"]],
        glyphs=errors,
        cells=cells,
    )


def paired(baseline, final):
    """Retain all cells, compare only the same ordinal glyphs in measurable rows."""
    if (
        baseline["windows"] != final["windows"]
        or baseline["hashes"]["source"] != final["hashes"]["source"]
    ):
        raise ValueError("changed source or windows")
    old, latest = ({c["index"]: c for c in run["details"]} for run in (baseline, final))
    if (
        not old
        or old.keys() != latest.keys()
        or len(old) != len(baseline["details"])
        or len(latest) != len(final["details"])
    ):
        raise ValueError("changed population")
    groups = {}
    for i, a in old.items():
        b = latest[i]
        if any(a[k] != b[k] for k in ("count", "region", "group", "target_parts")) or any(
            len(c["glyphs"]) not in (0, c["count"]) for c in (a, b)
        ):
            raise ValueError("changed character population")
        for group in ("all", b["group"], b["group"] + str(b["count"]), b["kind"]):
            groups.setdefault(group, []).append((a, b))
    return {name: compare_group(rows) for name, rows in groups.items()}
