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


def proposals(source, plot, rows, targets):
    for index, box in enumerate(targets):
        row = rows[index]
        if row["type"] != "MTEXT" or row.get("rotation", 0) or row["at"] != [box[0], -box[1]]:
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
        if new >= old + 0.02:
            result.append(dict(change, before=old, after=new))
    return result


def respond(folder, name, commands):
    staging = folder / (name + ".tmp")
    with staging.open("x", encoding="ascii") as stream:
        for row in commands:
            x, y = row["at"]
            if type(row["index"]) is not int or row["index"] < 0 or row["height"] <= 0:
                raise ValueError("invalid edit")
            if not all(math.isfinite(n) and abs(n) < 100000 for n in (x, y, row["height"])):
                raise ValueError("invalid edit")
            stream.write(f"{row['index']}\n{x:.7f}\n{y:.7f}\n{row['height']:.7f}\n")
    staging.rename(folder / (name + ".dat"))


def feedback(folder, source, rows, targets, wait):
    """One bounded proposal round, with actual replotted evidence before accepting."""
    size = source.shape[::-1]
    wait("draft")
    draft = raster(folder, "draft", size)
    changes = list(islice(proposals(source, draft, rows, targets), 256))
    respond(folder, "changes", changes)
    wait("trial")
    trial = raster(folder, "trial", size)
    keep = accepted(source, draft, trial, changes)
    indices = {c["index"] for c in keep}
    rollback = [
        dict(index=c["index"], at=rows[c["index"]]["at"], height=rows[c["index"]]["height"])
        for c in changes
        if c["index"] not in indices
    ]
    respond(folder, "rollback", rollback)
    for c in keep:
        rows[c["index"]].update(at=c["at"], height=c["height"])
    evidence = dict(
        before=coverage(source, draft),
        trial=coverage(source, trial),
        proposed=changes,
        accepted=keep,
        rolled_back=len(rollback),
    )
    (folder / "changes.json").write_text(json.dumps(evidence, indent=2))
