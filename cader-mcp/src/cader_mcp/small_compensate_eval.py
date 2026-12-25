"""Held-sheet prediction audit. Warped historical glyphs are proxies, not fresh plots."""

from __future__ import annotations

import math
from collections import defaultdict
from statistics import fmean

import cv2
import numpy as np

from .sheet_fidelity import similarity
from .sheet_layout_audit import receipt
from .sheet_series import manifest
from .small_compensate import compensate, holdout


def estimate(sample, model, *, allow_scale=False):
    """Apply the bounded proposal to a measured glyph around its actual insertion point."""
    orig, box = sample["row"], sample["box"]
    trial = compensate(orig, box, model, allow_scale=allow_scale)
    tx, ty = np.subtract(trial["at"], orig["at"])
    turn = orig.get("rotation", 0)
    du, dv = {0: (tx, -ty), 90: (ty, tx), 270: (-ty, -tx)}[turn]
    sy = trial["height"] / orig["height"]
    sx = sy * trial["factor"] / orig["factor"]
    source, printed = sample["source"], sample["printed"]
    x, y, w, h = cv2.boundingRect(source)
    dx, dy, dw, dh = sample["error"]
    cx, cy = (w - 1) / 2, (1 - h) / 2
    center = math.hypot((cx + dx) * sx + du - cx, (cy + dy) * sy + dv - cy)
    transform = np.array([[sx, 0, du + x * (1 - sx)], [0, sy, dv + (y + h - 1) * (1 - sy)]])
    proxy = cv2.warpAffine(printed, transform, printed.shape[::-1], flags=cv2.INTER_NEAREST)
    f1, exact = similarity(source, printed)
    after, overlap = similarity(source, proxy) if proxy.any() else (0.0, 0.0)
    return dict(
        support=sample["profile"] in model,
        proposed=orig != trial,
        resized=orig["height"] != trial["height"] or orig["factor"] != trial["factor"],
        center_px=(math.hypot(dx, dy), center),
        width_px=(abs(dw), abs((w + dw) * sx - w)),
        height_px=(abs(dh), abs((h + dh) * sy - h)),
        local_f1=(f1, after),
        exact_f1=(exact, overlap),
    )


def summarize(rows):
    record = dict(
        n=len(rows),
        supported=sum(r["support"] for r in rows),
        proposed=sum(r["proposed"] for r in rows),
        resized=sum(r["resized"] for r in rows),
        regressed=sum(any(r[k][1] < r[k][0] for k in ("local_f1", "exact_f1")) for r in rows),
    )
    for key in ("center_px", "width_px", "height_px", "local_f1", "exact_f1"):
        record[key] = [fmean(r[key][i] for r in rows) for i in (0, 1)] if rows else []
    return record


def evaluate(data, samples, *, allow_scale=False):
    profiles, pages, all_rows = defaultdict(list), {}, []
    for source, records in samples.items():
        model = holdout(data, source)
        page = []
        for sample in records:
            stats = estimate(sample, model, allow_scale=allow_scale)
            page.append(stats)
            profiles[sample["profile"]].append(stats)
        all_rows.extend(page)
        pages[source] = summarize(page)
    return dict(
        basis="leave-one-source-sha-out",
        allow_scale=allow_scale,
        new_autocad_proofs=False,
        all=summarize(all_rows),
        profiles={key: summarize(rows) for key, rows in profiles.items()},
        pages=pages,
    )


def repeats(root, stage, selected):
    """Compare repeated historical windows only. Never pool outcome-selected subsets."""
    report = []
    for item in manifest((root / selected / "inputs").resolve()):
        key = item["id"]
        source, original, plan, first = receipt(root / stage, key)
        image, repeated, final, second = receipt(root / selected, key)
        _, _, prior, _ = receipt(root / "before", key)
        n = len(prior["label_targets"])
        if (
            any(p["source"] != item for p in (plan, final, prior))
            or not np.array_equal(source, image)
            or any(p["label_targets"][:n] != prior["label_targets"] for p in (plan, final))
        ):
            raise ValueError("unbound print selection")
        rows = {
            tuple(box): plan["entities"][i] for i, box in enumerate(plan["label_targets"][n:], n)
        }
        unchanged = identical = 0
        for i, box in enumerate(final["label_targets"][n:], n):
            a, b = rows[tuple(box)], final["entities"][i]
            if a["value"] != b["value"]:
                raise ValueError("unbound print label")
            if a == b:
                unchanged += 1
                x, y, r, t = box
                window = np.s_[y - 2 : t + 2, x - 2 : r + 2]
                identical += int(np.array_equal(original[window], repeated[window]))
        report.append(
            dict(
                source=item["sha256"],
                first=first["proof"],
                second=second["proof"],
                total=len(final["label_targets"]) - n,
                unchanged=unchanged,
                identical_ink=identical,
            )
        )
    return report
