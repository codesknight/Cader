"""Compare a real, full-bleed native plot with source pixels and fit isolated MTEXT."""

import json
import math
import shutil
import subprocess
from itertools import islice

import cv2
import numpy as np


def raster(folder, name, size):
    width, height = size
    # AutoCAD uses a centred, scale-to-fit A3 window. Remove the paper margins.
    ratio = 420 / 297 if width >= height else 297 / 420
    w, h = max(width, round(height * ratio)), max(height, round(width / ratio))
    if w * h > 100_000_000:
        raise ValueError("oversize proof")
    renderer = shutil.which("pdftoppm", path=None)
    if not renderer:
        raise ValueError("pdftoppm required")
    result = subprocess.run(
        [
            renderer,
            "-singlefile",
            # Portrait A3 is encoded as a landscape page with /Rotate 270.
            "-scale-dimension-before-rotation",
            "-scale-to-x",
            str(w),
            "-scale-to-y",
            str(h),
            "-gray",
            str(folder / (name + ".pdf")),
        ],
        capture_output=True,
        check=True,
        timeout=45,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    image = cv2.imdecode(np.frombuffer(result.stdout, np.uint8), 0)
    if image is None or image.shape != (h, w):
        raise ValueError("invalid native plot size")
    x, y = (w - width) // 2, (h - height) // 2
    view = image[y : y + height, x : x + width]
    if view.min() >= 224 or view.max() < 224:
        raise ValueError("blank native plot")
    (folder / (name + ".png")).write_bytes(cv2.imencode(".png", view)[1].tobytes())
    return (view < 224).astype(np.uint8)


def coverage(source, plot):
    if source.shape != plot.shape or not source.any() or not plot.any():
        raise ValueError("missing ink")
    k = np.ones((3, 3), np.uint8)
    recall = float((source & cv2.dilate(plot, k)).sum() / source.sum())
    support = float((plot & cv2.dilate(source, k)).sum() / plot.sum())
    return dict(
        recall=recall, support=support, f1=2 * recall * support / max(1e-9, recall + support)
    )


def fit(source, plot, box):
    """Estimate anchor and uniform type scale without substituting characters."""
    x, y, r, b = box
    w, h = r - x, b - y
    if not 12 <= h <= 160 or not h * 3 <= w <= 1200:
        return
    pad = max(4, h // 6)
    # Restrict correlation to the line, never include adjacent rows or long borders.
    end = min(plot.shape[1], r + round(0.14 * w))
    if min(x, y) < pad or b + pad >= plot.shape[0]:
        return
    raw = plot[y - pad : b + pad, x - pad : end].copy()
    truth = source[y - pad : b + pad, x - pad : end].copy()
    if raw[:, 0].any() or raw[0, : w + pad].sum() > w * 0.35 or raw[-1, : w + pad].sum() > w * 0.35:
        return
    # Exclude external grid lines and unrelated ink beyond the first clear gutter.
    for col in range(round(w * 0.84) + pad, raw.shape[1]):
        if raw[:, col].sum() > h * 0.85 and col >= w + pad:
            raw[:, col:] = 0
            break
    truth[:, :pad] = truth[:, w + pad :] = 0
    truth[:pad] = truth[pad + h :] = 0
    if not raw.any() or not truth.any():
        return
    _, _, right, _ = cv2.boundingRect(raw)
    if right < w * 0.7:
        return
    limit = max(2, round(h * 0.09))
    ref = np.pad(truth, limit)
    before = coverage(truth, raw)["f1"]
    best = before
    answer = None
    for factor in np.arange(0.90, 1.101, 0.005):
        scaled = cv2.warpAffine(
            raw,
            np.array([[factor, 0, pad * (1 - factor)], [0, factor, pad * (1 - factor)]]),
            raw.shape[::-1],
            flags=cv2.INTER_NEAREST,
        )
        if scaled.sum() < raw.sum() * factor**2 * 0.97:
            continue
        _, _, _, (i, j) = cv2.minMaxLoc(cv2.matchTemplate(ref, scaled, cv2.TM_CCORR_NORMED))
        dx, dy = i - limit, j - limit
        sample = np.zeros_like(ref)
        sample[j : j + raw.shape[0], i : i + raw.shape[1]] = scaled
        score = coverage(ref, sample)["f1"]
        if score > best:
            best = score
            answer = (round(float(factor), 4), dx, dy)
    if answer and best > before + 0.045:
        return answer


def _scales(expected, actual):
    # Include an intermediate correction and a one-pixel bracket. The plot
    # bbox contains bearings and stroke widths that do not scale with TEXT.
    bound = min(1.135, max(0.87, expected / actual))
    return sorted(
        {
            1.0,
            round(bound, 4),
            round((1 + bound) / 2, 4),
            round(bound - 1 / actual, 4),
            round(bound + 1 / actual, 4),
        },
        key=lambda s: (abs(s - 1), s),
    )


def _contained(image):
    return not (image[[0, -1], :].any() or image[:, [0, -1]].any())


def fit_text(source, plot, row, box):
    """Fit a single isolated TEXT to native plot pixels, keeping the original baseline direction."""
    x, y, r, b = box
    rotation = row.get("rotation", 0)
    if rotation not in (0, 90, 270) or "factor" not in row:
        return
    w, h = r - x, b - y
    max_pad = min(16, max(5, min(w, h) // 3))
    if (
        min(w, h) < 9
        or max(w, h) > 800
        or min(x, y, source.shape[1] - r, source.shape[0] - b) <= max_pad
    ):
        return
    mass = source[y:b, x:r].sum()
    if not mass:
        return
    # Use an empty gutter where a nearby rule would otherwise fill the pad.
    for pad in range(max_pad, 2, -1):
        roi = np.s_[y - pad : b + pad, x - pad : r + pad]
        raw, truth = plot[roi], source[roi]
        if truth.sum() == mass and raw.any() and _contained(raw):
            break
    else:
        return
    # A blank column can be an inter-character gap. A disconnected stroke
    # just outside the crop would reverse the inferred correction direction.
    if max(w, h) > 4 * min(w, h):
        dx, dy = (0, round(0.14 * h)) if rotation else (round(0.14 * w), 0)
        outer = np.s_[max(0, y - pad - dy) : b + pad + dy, max(0, x - pad - dx) : r + pad + dx]
        if source[outer].sum() == mass and plot[outer].sum() != raw.sum():
            return
    a, c, d, e = cv2.boundingRect(raw)
    if min(a, c, raw.shape[1] - a - d, raw.shape[0] - c - e) < 1:
        return
    before = coverage(truth, raw)["f1"]
    if before >= 0.955:
        return
    origin = np.array([row["at"][0] - x + pad, -row["at"][1] - y + pad])
    best = before + 0.045
    change = None
    for sx in _scales(w, d):
        for sy in _scales(h, e):
            ratio = sy / sx if rotation else sx / sy
            if not (0.86 < sx < 1.15 and 0.86 < sy < 1.15 and 0.85 < ratio < 1.17):
                continue
            scale = np.array([sx, sy])
            # Matching ink centroids can move an already correct CAD insertion point.
            # Scale about the fixed baseline anchor, even for vertical text.
            matrix = np.column_stack((np.diag(scale), origin * (1 - scale)))
            trial = cv2.warpAffine(raw, matrix, raw.shape[::-1], flags=cv2.INTER_NEAREST)
            if not trial.any() or not _contained(trial):
                continue
            score = coverage(truth, trial)["f1"]
            if score > best:
                best = score
                change = dict(
                    at=row["at"].copy(),
                    height=round(row["height"] * (sx if rotation else sy), 5),
                    factor=round(row["factor"] * ratio, 6),
                    box=[x - pad, y - pad, r + pad, b + pad],
                )
    return change


def proposals(source, plot, rows, targets):
    for index, box in enumerate(targets):
        row = rows[index]
        if row["type"] == "TEXT":
            edit = fit_text(source, plot, row, box)
            if edit:
                yield dict(index=index, **edit)
            continue
        if (
            row["type"] != "MTEXT"
            or "paragraph" in row
            or row.get("rotation", 0)
            or row["at"] != [box[0], -box[1]]
        ):
            continue
        result = fit(source, plot, box)
        if result:
            factor, dx, dy = result
            yield dict(
                index=index,
                box=box,
                at=[row["at"][0] + dx, row["at"][1] - dy],
                height=round(row["height"] * factor, 5),
            )


def accepted(source, draft, trial, changes):
    result = []
    for change in changes:
        x, y, r, b = change["box"]
        window = np.s_[y:b, x:r]
        a = source[window]

        def score(image, window=window, a=a):
            p = image[window]
            return coverage(a, p)["f1"] if a.any() and p.any() else 0

        old, new = score(draft), score(trial)
        if new < old + 0.02:
            continue
        if "factor" in change:
            # F1 allows a one-pixel halo. Check ink mass separately so
            # clipping or noticeably bolder strokes cannot exploit it.
            prior = float(draft[window].sum() / a.sum())
            ratio = float(trial[window].sum() / a.sum())
            if not _contained(trial[window]) or abs(ratio - 1) > abs(prior - 1) + 0.08:
                continue
            change = dict(change, ink_before=prior, ink_after=ratio)
        result.append(dict(change, before=old, after=new))
    return result


def respond(folder, name, commands):
    staging = folder / (name + ".tmp")
    with staging.open("x", encoding="ascii") as stream:
        for row in commands:
            x, y = row["at"]
            if type(row["index"]) is not int or row["index"] < 0 or row["height"] <= 0:
                raise ValueError("invalid edit")
            width = row.get("factor", 1)
            if not 0 < width < 10 or not all(
                math.isfinite(n) and abs(n) < 100000 for n in (x, y, row["height"])
            ):
                raise ValueError("invalid edit")
            stream.write(f"{row['index']}\n{x:.7f}\n{y:.7f}\n{row['height']:.7f}\n{width:.7f}\n")
    staging.rename(folder / (name + ".dat"))


def feedback(
    folder, source, rows, targets, wait, *, calibrate_page=False, compete=False, prior_plot=None
):
    """One bounded proposal round, with actual replotted evidence before accepting."""
    size = source.shape[::-1]
    wait("draft")
    draft = raster(folder, "draft", size)
    window = (0.0, 0.0, 0.0)
    if calibrate_page:
        from .sheet_plot_calibration import calibrate

        draft, window = calibrate(folder, source, draft, targets, wait, prior=prior_plot)
    changes = list(islice(proposals(source, draft, rows, targets), 256))
    respond(folder, "changes", changes)
    wait("trial")
    trial = raster(folder, "trial", size)
    keep = accepted(source, draft, trial, changes)
    indices = {c["index"] for c in keep}
    rollback = [
        dict(
            index=c["index"],
            at=rows[c["index"]]["at"],
            height=rows[c["index"]]["height"],
            factor=rows[c["index"]].get("factor", 1),
        )
        for c in changes
        if c["index"] not in indices
    ]
    if compete:
        from .sheet_competition import compete as run_trials

        keep, alternatives = run_trials(
            folder, source, draft, trial, rows, targets, changes, keep, wait
        )
        changes.extend(alternatives)
    else:
        respond(folder, "rollback", rollback)
    for c in keep:
        rows[c["index"]].update(at=c["at"], height=c["height"])
        if "factor" in c:
            rows[c["index"]]["factor"] = c["factor"]
        if "style" in c:
            rows[c["index"]]["style"] = c["style"]
    evidence = dict(
        before=coverage(source, draft),
        trial=coverage(source, trial),
        proposed=changes,
        accepted=keep,
        rolled_back=len(changes) - len(keep),
    )
    (folder / "changes.json").write_text(json.dumps(evidence, indent=2))
    return window
