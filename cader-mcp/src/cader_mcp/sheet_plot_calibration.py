"""Measure AutoCAD page drift independently of text; confirm on another native print."""

import json

import cv2
import numpy as np

from .sheet_feedback import coverage, raster

NEUTRAL = (0.0, 0.0, 0.0)


def controls(source, plot, targets):
    """Return (x,y,dx,dy) in image coordinates. Mask labels and reject ambiguous peaks."""
    h, w = source.shape
    keep = np.ones_like(source, dtype=np.uint8)
    radius = 12
    for x, y, r, b in targets:
        keep[max(0, y - 16) : b + 16, max(0, x - 16) : r + 16] = 0
    side = min(400, min(h, w) // 5)
    if side < 96:
        return
    step = max(side + 24, (max(h, w) + 23) // 24)
    for y in range(radius, h - side - radius + 1, step):
        for x in range(radius, w - side - radius + 1, step):
            sl = np.s_[y : y + side, x : x + side]
            mask = keep[sl]
            ref = source[sl] * mask
            if ref.sum() < max(140, side * 0.8):
                continue
            field = plot[y - radius : y + side + radius, x - radius : x + side + radius]
            sc = (
                2
                * cv2.matchTemplate(field, ref, cv2.TM_CCORR)
                / (ref.sum() + cv2.matchTemplate(field, mask, cv2.TM_CCORR))
            )
            _, peak, _, (a, b) = cv2.minMaxLoc(sc)
            if peak < 0.45 or min(a, b, 2 * radius - a, 2 * radius - b) < 1:
                continue
            sc[b - 1 : b + 2, a - 1 : a + 2] = 0
            if peak - sc.max() >= 0.045:
                yield x + side / 2, y + side / 2, a - radius, b - radius


def estimate(size, samples):
    """Only fit the three parameters available to a centred, aspect-preserving plot."""
    if len(samples) < 12:
        return
    points = np.asarray(samples, dtype=float)
    pos = points[:, :2] - np.array(size) / 2
    shift = points[:, 2:]
    test = np.arange(len(points)) % 4 == 1
    valid = ~test
    for _ in range(3):
        xy = pos[valid]
        if len(xy) < 8 or min(np.ptp(xy, axis=0) / size) < 0.28:
            return
        centered = xy - xy.mean(axis=0)
        scale = (centered * shift[valid]).sum() / (centered**2).sum()
        offset = np.median(shift[valid] - pos[valid] * scale, axis=0)
        error = np.linalg.norm(shift - offset - pos * scale, axis=1)
        valid = (~test) & (error <= 1.6)
    bounds = abs(offset) + abs(scale) * np.array(size) / 2
    initial = np.median(np.linalg.norm(shift[test], axis=1))
    if (
        valid.sum() < max(8, (~test).sum() * 0.75)
        or np.median(error[test]) > min(1.15, initial - 0.6)
        or np.mean(error[test] <= 1.6) < 0.75
        or abs(scale) > 0.002
        or bounds.max() > 10
        or max(bounds / size) > 0.005
    ):
        return
    return tuple(round(float(v), 8) for v in (*offset, scale))


def text_score(source, plot, targets):
    """Equal weight per fixed source window. Include blank prints as misses."""
    scores = []
    for x, y, r, b in targets:
        roi = np.s_[max(0, y - 4) : b + 4, max(0, x - 4) : r + 4]
        ref = source[roi]
        if ref.any():
            scores.append(coverage(ref, plot[roi])["f1"] if plot[roi].any() else 0.0)
    return float(np.mean(scores)) if scores else None


def send(folder, name, values):
    tmp = folder / (name + ".tmp")
    with tmp.open("x", encoding="ascii") as f:
        for n in values:
            f.write(f"{n:.8f}\n")
    tmp.rename(folder / (name + ".dat"))


def stable_window(size, proposal, prior):
    """Use a measured prior only when both estimates agree at all page corners."""
    if prior is None:
        return proposal
    if (
        not isinstance(prior, list)
        or len(prior) != 3
        or any(type(x) not in (float, int) or not -10 <= x <= 10 for x in prior)
        or abs(prior[2]) > 0.002
    ):
        raise ValueError("invalid prior print window")
    if proposal is None:
        return None
    delta = np.abs(np.asarray(prior) - proposal)
    corners = delta[:2] + delta[2] * np.array(size) / 2
    if np.linalg.norm(corners) > 0.1:
        return proposal
    return tuple(prior)


def calibrate(folder, source, draft, targets, wait, *, prior=None):
    samples = list(controls(source, draft, targets))
    measured = estimate(source.shape[::-1], samples)
    proposal = stable_window(source.shape[::-1], measured, prior)
    send(folder, "window", proposal or NEUTRAL)
    report = dict(
        controls=len(samples),
        measured=measured,
        proposed=proposal,
        accepted=False,
        original=coverage(source, draft),
        text_original=text_score(source, draft, targets),
    )
    if proposal:
        wait("calibrated")
        candidate = raster(folder, "calibrated", source.shape[::-1])
        report.update(
            trial=coverage(source, candidate), text_trial=text_score(source, candidate, targets)
        )
        if report["trial"]["f1"] >= report["original"]["f1"] + 0.002 and (
            report["text_original"] is None or report["text_trial"] >= report["text_original"]
        ):
            report["accepted"] = True
            draft = candidate
    send(folder, "confirm", [int(report["accepted"])])
    (folder / "calibration.json").write_text(json.dumps(report, indent=2))
    return draft, proposal if report["accepted"] else NEUTRAL
