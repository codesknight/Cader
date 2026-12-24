"""Bounded TEXT alternatives on real AutoCAD prints. Spelling hypotheses are review-only."""

import json
import math
from collections import defaultdict

import cv2
import numpy as np

from .sheet_feedback import _contained, accepted, coverage, raster, respond

FACES = ("CADER", "CADER_SONG")
LIMIT = 128
CELL_LIMIT = 256


def script_lines():
    # All controls are numeric. The diagnostic slot may only replace a single
    # ASCII alphanumeric, with no fields, formatting, escapes or executable input.
    # Restore the entire entget before the next print and before the winner pass.
    return [
        "(defun restoretrial (/ d) (foreach d saved "
        "(if (not (and (entmod d) (entupd (cdr (assoc -1 d))))) (setq ok nil))) (setq saved nil))",
        "(defun alternate (d slot code / a v) (setq a (assoc 1 d) v (cdr a)) "
        '(if (and (<= 1 slot (strlen v) 16) (not (wcmatch v "*[~0-9A-Za-z]*")) '
        "(or (<= 48 code 57) (<= 65 code 90) (<= 97 code 122))) "
        '(subst (cons 1 (strcat (if (> slot 1) (substr v 1 (1- slot)) "") (chr code) '
        '(if (< slot (strlen v)) (substr v (1+ slot)) ""))) a d)))',
        "(defun rival (file review / f ids i next h d p x y face slot code style) "
        '(setq f (open file "r") ids (open "created.ids" "r") i 0 next (read-line f) saved nil) '
        "(while (and ok next (setq h (read-line ids))) "
        "(if (= i (atoi next)) (progn (setq d (entget (handent h)) "
        "p (assoc (if (member (cdr (assoc 72 d)) '(1 2 4)) 11 10) d) "
        "x (atof (read-line f)) y (atof (read-line f)) face (atoi (read-line f)) "
        "slot (atoi (read-line f)) code (atoi (read-line f)) "
        'style (if (= face 1) "CADER" "CADER_SONG") saved (cons d saved)) '
        '(if (not (and (= (cdr (assoc 0 d)) "TEXT") '
        "(< (distance (cdr p) (list x y 0.0)) 3.0) "
        "(setq d (subst (list (car p) x y 0.0) p d)) "
        '(or (= face 0) (and (<= 1 face 2) (tblsearch "STYLE" style) '
        "(setq d (subst (cons 7 style) (assoc 7 d) d)))) "
        "(or (and (= 0 slot code)) (and review (setq d (alternate d slot code)))) "
        "(entmod d) (entupd (handent h)))) (setq ok nil)) (setq next (read-line f)))) "
        "(setq i (1+ i))) (close ids) (close f) (if next (setq ok nil)))",
    ]


def send(folder, name, choices):
    prior = -1
    tmp = folder / (name + ".tmp")
    with tmp.open("x", encoding="ascii") as stream:
        for item in choices:
            x, y = item["at"]
            idx = item["index"]
            if (
                type(idx) is not int
                or idx <= prior
                or not all(math.isfinite(v) and abs(v) < 100000 for v in (x, y))
            ):
                raise ValueError("invalid trial")
            prior = idx
            face = 1 + FACES.index(item["style"]) if "style" in item else 0
            slot, code = item.get("substitution", (0, 0))
            if "substitution" in item and not (
                name == "faces"
                and type(slot) is int
                and 1 <= slot <= 16
                and type(code) is int
                and 0 < code < 128
                and chr(code).isalnum()
            ):
                raise ValueError("invalid spelling trial")
            stream.write(f"{idx}\n{x:.7f}\n{y:.7f}\n{face}\n{slot}\n{code}\n")
    tmp.rename(folder / (name + ".dat"))


def readings(rows):
    """Index single-character disagreements in this sheet without inventing new labels."""
    by_pattern = defaultdict(set)
    for row in rows:
        value = row.get("value", "")
        if (
            row["type"] != "TEXT"
            or not 1 <= len(value) <= 16
            or not value.isascii()
            or not value.isalnum()
        ):
            continue
        for i, c in enumerate(value):
            by_pattern[value[:i] + "*" + value[i + 1 :]].add(c)
    return by_pattern


def spelling(value, table):
    matches = []
    if value.isascii() and value.isalnum() and len(value) <= 16:
        for i, c in enumerate(value):
            choices = table.get(value[:i] + "*" + value[i + 1 :], set()) - {c}
            for other in sorted(choices):
                if any(
                    c in group and other in group
                    for group in ("8B3", "5S6", "1IT7", "0OQD", "2Z", "49")
                ):
                    matches.append((i + 1, ord(other)))
    return matches[0] if len(matches) == 1 else None


def isolated(source, draft, box):
    x, y, r, b = box
    h, w = source.shape
    if min(x, y, w - r, h - b) < 6 or min(r - x, b - y) < 9 or max(r - x, b - y) > 500:
        return
    region = [x - 6, y - 6, r + 6, b + 6]
    win = np.s_[y - 6 : b + 6, x - 6 : r + 6]
    ref, raw = source[win], draft[win]
    mass = source[y:b, x:r].sum()
    if not (
        mass >= 18
        and ref.sum() == mass
        and raw.any()
        and _contained(raw[2:-2, 2:-2])
        and raw[2:-2, 2:-2].sum() == raw.sum()
        and 0.4 < raw.sum() / mass < 2.5
    ):
        return
    if coverage(ref, raw)["f1"] > 0.97:
        return
    # Translate at most two pixels. No change to justification or direction.
    result = cv2.matchTemplate(ref, raw[2:-2, 2:-2], cv2.TM_CCORR_NORMED)
    _, best, _, (a, c) = cv2.minMaxLoc(result)
    dx, dy = (a - 2, c - 2) if best > result[2, 2] + 0.045 else (0, 0)
    return region, dx, dy


def middle_cell(source, draft, box):
    """Measure the drift within an otherwise empty, closed source cell."""
    from .sheet_cell import cell

    x, y, r, b = box
    if min(r - x, b - y) < 9 or b - y > 256:
        return
    rect = cell(source, box)
    if not rect:
        return
    left, top, right, bottom = rect
    region = [left + 5, top + 5, right - 4, bottom - 4]
    a, c, d, e = region
    if min(x - a, y - c, d - r, e - b) < 1 or (d - a) * (e - c) > 600000:
        return
    ref = source[c:e, a:d]
    raw = draft[c:e, a:d]
    mass = source[y:b, x:r].sum()
    if not (
        mass >= 18
        and ref.sum() == mass
        and 0.4 < raw.sum() / mass < 2.5
        and raw[3:-3, 3:-3].sum() == raw.sum()
        and coverage(ref, raw)["f1"] <= 0.97
    ):
        return
    # Measure on the true page after calibration. Limit movement to the
    # direction of the observed displacement, even when its size is larger.
    radius = min(48, (b - y) // 4)
    scores = cv2.matchTemplate(np.pad(ref, radius), raw, cv2.TM_CCORR_NORMED)
    _, peak, _, (u, v) = cv2.minMaxLoc(scores)
    dx, dy = u - radius, v - radius
    if peak < max(0.38, scores[radius, radius] + 0.035) or max(abs(dx), abs(dy)) >= radius:
        return
    step = min(1.0, 2 / max(abs(dx), abs(dy)))
    sx, sy = round(dx * step), round(dy * step)
    # Allow half a pixel of extra baseline correction only on large, isolated
    # cells with a clear vertical peak. Keep the native <3 pixel radial cap.
    if b - y >= 72 and abs(dy) >= 6 and abs(sx) <= 1 and abs(sy) == 2:
        sy = math.copysign(2.5, sy)
    return region, sx, sy


def plans(source, draft, rows, targets):
    labels = rows[: len(targets)]
    table = readings(labels)
    styles = {row.get("style", "CADER") for row in labels}
    off, faces = [], []
    reserved = []

    def add(idx, row, data):
        region, dx, dy = data
        # Flush decimal ends have already used up the bearing allowance.
        # Do not stack an independent offset on that engineered position.
        if row.get("align") == "RIGHT":
            dx, dy = 0, 0
        if any(overlap(region, prev) for prev in reserved):
            return
        x, y = row["at"]
        option = dict(
            index=idx, at=[x + dx, y - dy], box=region, height=row["height"], factor=row["factor"]
        )
        if dx or dy:
            off.append(dict(option, variant="offset"))
        style = row.get("style", "CADER")
        alt = spelling(row["value"], table)
        if alt:
            faces.append(dict(option, variant="spelling", substitution=alt))
        elif style in FACES and set(FACES) <= styles:
            faces.append(dict(option, variant="font", style=FACES[1 - FACES.index(style)]))
        elif not (dx or dy):
            return
        reserved.append(region)

    cells = []
    for idx, (row, box) in enumerate(zip(labels, targets, strict=True)):
        if (
            row["type"] != "TEXT"
            or row.get("rotation", 0) not in (0, 90, 270)
            or "factor" not in row
        ):
            continue
        data = isolated(source, draft, box) if len(reserved) < LIMIT else None
        if data:
            add(idx, row, data)
        elif row.get("align") == "MIDDLE" and not row.get("rotation"):
            cells.append((idx, row, box))
    # Do not displace a previously eligible ordinary proposal with a larger window.
    limit = len(reserved) + CELL_LIMIT
    for idx, row, box in cells:
        data = middle_cell(source, draft, box)
        if data:
            add(idx, row, data)
        if len(reserved) >= limit:
            break
    off.sort(key=lambda item: item["index"])
    faces.sort(key=lambda item: item["index"])
    return off, faces


def overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and b[1] < a[3] and a[1] < b[3]


def score(source, plot, choice):
    x, y, r, b = choice["box"]
    ref = source[y:b, x:r]
    raw = plot[y:b, x:r]
    return dict(
        f1=coverage(ref, raw)["f1"] if raw.any() else 0.0,
        exact=2 * int((ref & raw).sum()) / max(1, int(ref.sum() + raw.sum())),
    )


def page_counts(source, plot):
    kernel = np.ones((3, 3), np.uint8)
    return np.array(
        [
            source.sum(),
            (source & cv2.dilate(plot, kernel)).sum(),
            plot.sum(),
            (plot & cv2.dilate(source, kernel)).sum(),
        ],
        dtype=float,
    )


def page_gain(totals, ref, before, after):
    """Marginal change on a page with a clear gutter around the edit.

    A heavier substitute can improve a poor local F1 by adding ink while
    decreasing whole-page precision. Count the new denominator as well.
    """

    def f(counts):
        mass, hits, printed, supported = counts
        return 2 * hits * supported / max(1, hits * printed + supported * mass)

    return f(totals + page_counts(ref, after) - page_counts(ref, before)) - f(totals)


def select(source, draft, trial, prior, options):
    totals = page_counts(source, draft) if any(cs for _, cs in options) else None
    best = {c["index"]: c for c in prior}
    evidence = []
    for image, candidates in options:
        if not candidates:
            continue
        eligible = {c["index"]: c for c in accepted(source, draft, image, candidates)}
        for c in candidates:
            i = c["index"]
            a, b = score(source, draft, c), score(source, image, c)
            evidence.append(dict(**c, baseline=a, observed=b, meets_ink_test=i in eligible))
            if c["variant"] == "spelling" or i not in eligible or b["exact"] < a["exact"] + 0.015:
                continue
            x, y, r, bottom = c["box"]
            roi = np.s_[y:bottom, x:r]
            gain = page_gain(totals, source[roi], draft[roi], image[roi])
            evidence[-1]["page_gain"] = float(gain)
            if gain <= 0:
                continue
            if any(k != i and overlap(c["box"], v["box"]) for k, v in best.items()):
                continue
            if i in best:
                previous = best[i]
                if "variant" in previous:
                    if gain < previous["page_gain"]:
                        continue
                    other = dict(f1=previous["after"], exact=previous["exact"])
                else:
                    other = score(source, trial, c)
                if b["f1"] < other["f1"] + 0.01 or b["exact"] < other["exact"]:
                    continue
            best[i] = dict(eligible[i], exact=b["exact"], page_gain=float(gain))
    for c in evidence:
        if c["variant"] != "spelling":
            continue
        keep = best.get(c["index"])
        if keep and "variant" in keep:
            compare = dict(f1=keep["after"], exact=keep["exact"])
        elif keep:
            compare = score(source, trial, c)
        else:
            compare = c["baseline"]
        c["needs_review"] = c["meets_ink_test"] and all(
            c["observed"][key] >= compare[key] + 0.03 for key in ("f1", "exact")
        )
    return [best[k] for k in sorted(best)], evidence


def compete(folder, source, draft, trial, rows, targets, changes, prior, wait):
    off, faces = plans(source, draft, rows, targets)
    rewind = [
        dict(
            index=c["index"],
            **{k: rows[c["index"]][k] for k in ("at", "height", "factor") if k in rows[c["index"]]},
        )
        for c in changes
    ]
    respond(folder, "rewind", rewind)
    options = []
    for name, candidates in (("offsets", off), ("faces", faces)):
        send(folder, name, candidates)
        wait(name)
        options.append(
            (raster(folder, name, source.shape[::-1]) if candidates else None, candidates)
        )
    winners, records = select(source, draft, trial, prior, options)
    used = [c for c in winners if "variant" in c]
    report = dict(
        trials=records,
        selected=used,
        scale_accepted=len(prior),
        extra_prints=sum(bool(c) for _, c in options),
    )
    (folder / "competition.json").write_text(json.dumps(report, indent=2))
    respond(folder, "adopt", [c for c in winners if "variant" not in c])
    send(folder, "winners", used)
    return winners, off + faces
