"""Refit measured TEXT in isolated table cells, with immutable insertion and spelling."""

import json

import cv2
import numpy as np

from .cad_font_metrics import predict
from .sheet_cell import cell
from .sheet_competition import overlap, page_counts, page_gain, score
from .sheet_feedback import _contained, accepted, coverage, raster, respond

LIMIT = 256


def windows(source, rows, targets):
    """Only high-resolution single-label cells have enough clearance to replot."""
    reserved = []
    for i, box in enumerate(targets):
        row = rows[i]
        if row.get("align") != "MIDDLE" or row.get("rotation") or row["type"] != "TEXT":
            continue
        x, y, r, b = box
        if not (48 <= b - y <= 220 and 12 <= r - x <= 1200) or not predict(row):
            continue
        rect = cell(source, box)
        if not rect:
            continue
        a, c, d, e = rect
        region = [a + 5, c + 5, d - 4, e - 4]
        a, c, d, e = region
        if min(x - a, y - c, d - r, e - b) < 2 or (d - a) * (e - c) > 500_000:
            continue
        if source[c:e, a:d].sum() != source[y:b, x:r].sum() or any(
            overlap(region, p) for p in reserved
        ):
            continue
        reserved.append(region)
        yield i, region
        if len(reserved) >= LIMIT:
            break


def observed(row, local, region):
    """Reject a wrong face, extra ink, clipped print or unsupported installation."""
    a, c, _, _ = region
    m = predict(row)
    if not m or not local.any() or local[3:-3, 3:-3].sum() != local.sum():
        return
    x, y, w, h = cv2.boundingRect(local)
    dx = a + x + (w - 1) / 2 - row["at"][0] - m["dx"]
    dy = c + y + (h - 1) / 2 + row["at"][1] - m["dy"]
    if max(abs(dx), abs(dy)) > max(4, h * 0.08) or not (
        0.88 < w / m["w"] < 1.12 and 0.9 < h / m["h"] < 1.1
    ):
        return
    return dict(predicted=m, residual=[dx, dy, w - m["w"], h - m["h"]])


def similarity(a, b):
    # Keep both the established one-pixel criterion and exact stroke overlap.
    return coverage(a, b)["f1"], 2 * int((a & b).sum()) / max(1, int(a.sum() + b.sum()))


def propose(ref, raw, row, region):
    evidence = observed(row, raw, region)
    if not evidence or not ref.any():
        return
    base, exact = similarity(ref, raw)
    if base > 0.97:
        return
    a, c, _, _ = region
    origin = np.array([row["at"][0] - a, -row["at"][1] - c])
    _, _, w, h = cv2.boundingRect(ref)
    predicted = evidence["predicted"]

    # Bracket visible size using the installation's width and height model,
    # then warp the measured glyph about the engineering anchor, never its bbox.
    def grid(ratio):
        return sorted(
            {1.0, 0.96, 1.04, 0.9, 1.1, *[round(ratio + z, 4) for z in (-0.025, 0, 0.025)]}
        )

    best = 0
    choice = None
    for sx in grid(w / predicted["w"]):
        for sy in grid(h / predicted["h"]):
            if not (0.87 <= sx <= 1.15 and 0.87 <= sy <= 1.15 and 0.84 <= sx / sy <= 1.19):
                continue
            scale = np.array([sx, sy])
            affine = np.column_stack((np.diag(scale), origin * (1 - scale)))
            test = cv2.warpAffine(raw, affine, raw.shape[::-1], flags=cv2.INTER_NEAREST)
            if not test.any() or not _contained(test):
                continue
            f, ink = similarity(ref, test)
            gain = (f - base) + (ink - exact) * 0.5
            if gain > best and f >= base + 0.018 and ink >= exact + 0.012:
                height = round(row["height"] * sy, 5)
                factor = round(row["factor"] * sx / sy, 6)
                if not 0.3 <= factor <= 1.75:
                    continue
                best = gain
                choice = dict(
                    box=region,
                    at=row["at"].copy(),
                    height=height,
                    factor=factor,
                    **evidence,
                    previous=dict(height=row["height"], factor=row["factor"]),
                    estimate=[f, ink],
                )
    return choice


def confirm(source, draft, prior, tuned, candidates):
    # No local regression against either the uncorrected or the previous winning
    # plot. In particular, do not buy tolerant F1 at the expense of exact pixels.
    ok = {c["index"] for c in accepted(source, draft, tuned, candidates)}
    result = []
    if not ok:
        return result
    totals = page_counts(source, prior)
    for change in accepted(source, prior, tuned, candidates):
        if change["index"] not in ok:
            continue
        before = score(source, prior, change)
        after = score(source, tuned, change)
        if after["exact"] < max(before["exact"] + 0.01, score(source, draft, change)["exact"]):
            continue
        x, y, r, b = change["box"]
        roi = np.s_[y:b, x:r]
        if page_gain(totals, source[roi], prior[roi], tuned[roi]) <= 0:
            continue
        result.append(dict(change, prior_score=before, real_score=after))
    return result


def refine(folder, source, rows, regions, wait):
    """Run after normal competition. No OCR, alternative string or reference input."""
    info = json.loads((folder / "changes.json").read_bytes())
    winners = {c["index"]: c for c in info["accepted"]}
    size = source.shape[::-1]
    wait("prior")
    prior = raster(folder, "prior", size)
    proposals = []
    for i, region in regions:
        if any(j != i and overlap(c["box"], region) for j, c in winners.items()):
            continue
        x, y, r, b = region
        roi = np.s_[y:b, x:r]
        change = propose(source[roi], prior[roi], rows[i], region)
        if change:
            proposals.append(dict(index=i, **change))
    respond(folder, "refit", proposals)
    wait("tuned")
    tuned = raster(folder, "tuned", size)
    calibrated = json.loads((folder / "calibration.json").read_bytes())["accepted"]
    draft = raster(folder, "calibrated" if calibrated else "draft", size)
    chosen = confirm(source, draft, prior, tuned, proposals)
    keep = {c["index"] for c in chosen}
    respond(
        folder,
        "reject",
        [
            dict(index=c["index"], at=c["at"], **c["previous"])
            for c in proposals
            if c["index"] not in keep
        ],
    )
    for c in chosen:
        i = c["index"]
        rows[i].update(height=c["height"], factor=c["factor"])
        winners[i] = dict(
            c, variant="locked_size", **({"style": rows[i]["style"]} if "style" in rows[i] else {})
        )

    info["proposed"].extend(proposals)
    info["accepted"] = [winners[j] for j in sorted(winners)]
    info["rolled_back"] = len(info["proposed"]) - len(winners)
    (folder / "changes.json").write_text(json.dumps(info, indent=2))
    audit = dict(
        windows=len(regions),
        candidates=proposals,
        chosen=chosen,
        prior=coverage(source, prior),
        tuned=coverage(source, tuned),
    )
    (folder / "fidelity.json").write_text(json.dumps(audit, indent=2))


def verify(folder, source, proof, final):
    audit = json.loads((folder / "fidelity.json").read_bytes())
    prior = raster(folder, "prior", source.shape[::-1])
    ok = confirm(source, prior, prior, proof, audit["chosen"])
    return dict(
        windows=audit["windows"],
        proposed=len(audit["candidates"]),
        accepted=len(audit["chosen"]),
        retained=len(ok),
        prior=audit["prior"]["f1"],
        verified=len(ok) == len(audit["chosen"]) and final["f1"] >= audit["prior"]["f1"] - 0.0001,
    )
