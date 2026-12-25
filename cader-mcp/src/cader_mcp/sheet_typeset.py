"""Compete native single-line TEXT and middle-attached MTEXT at the same anchor."""

import hashlib
import json
import math

import cv2
import numpy as np

from .sheet_cell import cell
from .sheet_competition import overlap, page_counts, page_gain
from .sheet_feedback import accepted, coverage, raster
from .sheet_fidelity import similarity
from .sheet_paragraph import content
from .sheet_paragraph_live import GLYPH_TRIALS, TRIALS, send

LIMIT = 320


def windows(source, rows, targets):
    """Require a closed, unique glyph window. No annotation or reference input."""
    from .cad_font_metrics import available, current

    db = current()
    if not db or not available(db, "CADER"):
        return
    seen = []
    for i, box in enumerate(targets):
        t = rows[i]
        if (
            t["type"] != "TEXT"
            or t.get("align") != "MIDDLE"
            or t.get("rotation")
            or not 1 <= len(t["value"]) <= 24
            or t.get("style", "CADER") not in ("CADER", "CADER_SONG")
            or not 24 <= t["height"] <= 170
            or not 0.32 <= t["factor"] <= 1.6
        ):
            continue
        x, y, r, b = box
        if not 42 <= b - y <= 215 or not 9 <= r - x <= 1400:
            continue
        rect = cell(source, box)
        if not rect:
            continue
        a, c, d, e = rect
        # Tightly ruled Han rows may have only four blank pixels of leading.
        # Keep three pixels beyond the ink on the tight side, but exclude
        # the full rule on other sides. Recheck both source and plotted ink.
        box = [a + 5, c + 5, d - 4, e - 4]
        if (
            4 <= min(x - a, y - c, d - r, e - b) < 6
            and 3 <= len(t["value"]) <= 8
            and all("\u3400" <= ch <= "\u9fff" for ch in t["value"])
        ):
            box = [min(a + 5, x - 3), min(c + 5, y - 3), max(d - 4, r + 3), max(e - 4, b + 3)]
        a, c, d, e = box
        if min(x - a, y - c, d - r, e - b) < 1 or (d - a) * (e - c) > 500000:
            continue
        if source[c:e, a:d].sum() != source[y:b, x:r].sum() or any(overlap(box, q) for q in seen):
            continue
        seen.append(box)
        yield i, box
        if len(seen) >= LIMIT:
            break
    if len(seen) < LIMIT:
        from itertools import islice

        from .sheet_small_print import small_regions

        yield from islice(small_regions(source, rows, targets, seen), LIMIT - len(seen))


def initial(row, target, mode):
    from .sheet_metrics import bounds

    value = row["value"]
    x, y, r, b = target
    w, h = r - x, b - y
    # The style-only run uses the current native paragraph font. Bracket
    # both actual typefaces; only printed coverage can authorize a change.
    glyph = bounds("CADER", value)
    if not glyph:
        return
    size = round(h * glyph.cap / glyph.height, 5)
    ratio = glyph.cap * w / (glyph.width * size)
    if not 0.76 < size / row["height"] < 1.3:
        return
    han = any("\u3400" <= v <= "\u9fff" for v in value)
    shift = -row["at"][1] - (y + b - 1) / 2
    if not 0.025 * h < shift < 0.28 * h:
        return
    track = 1
    if mode == "compact" and len(value) > 1:
        track = 0.955
        ratio /= 1 + (track - 1) * (len(value) - 1) / len(value)
    if not 0.26 <= ratio <= 1.8:
        return
    head = 1 if han else 1 + 2 * max(0, shift / size - 0.022)
    t = dict(
        type="MTEXT",
        layer=row["layer"],
        value=value,
        at=row["at"].copy(),
        height=size,
        factor=round(ratio, 5),
        style=("CADER_SONG" if mode == "serif" else "CADER"),
        paragraph=dict(head=round(min(1.4, head), 5), track=track, vertical=2),
    )
    content(t)
    return t


def bounds_in_cell(image):
    if not image.any() or image[2:-2, 2:-2].sum() != image.sum():
        return
    x, y, w, h = cv2.boundingRect(image)
    return (x + (w - 1) / 2, y + (h - 1) / 2, w, h)


def fitted(row, reference, trial, original):
    """Correct measured residual translation using only line metrics."""
    target = bounds_in_cell(reference)
    printed = bounds_in_cell(trial)
    if not target or not printed:
        return
    x, y, w, h = target
    a, c, u, v = printed
    if not (0.75 < w / u < 1.25 and 0.76 < h / v < 1.3 and abs(c - y) <= max(5, h * 0.21)):
        return
    p = row["paragraph"]
    # Correlate the actual ink instead of relying entirely on the bounding box.
    radius = min(26, max(4, int(h * 0.22)))
    scores = cv2.matchTemplate(np.pad(reference, radius), trial, cv2.TM_CCORR_NORMED)
    _, peak, _, (ix, iy) = cv2.minMaxLoc(scores)
    delta = c - y
    if peak > 0.52 and abs(iy - radius) < radius and abs(ix - radius) < radius:
        delta = radius - iy
    size = round(row["height"] * h / v, 5)
    ratio = round(row["factor"] * w / u * v / h, 5)
    head = round(min(1.44, max(1.0, p["head"] + 2 * delta / row["height"])), 5)
    if not (0.75 < size / original["height"] < 1.31 and 0.26 <= ratio <= 1.88):
        return
    return dict(row, height=size, factor=ratio, paragraph=dict(p, head=head))


def valid(old, new):
    import ezdxf.tools.text as text

    return (
        old["type"] == "TEXT"
        and not old.get("rotation")
        and old.get("align") == (None if new["paragraph"].get("bottom") else "MIDDLE")
        and new["type"] == "MTEXT"
        and all(new[k] == old[k] for k in ("value", "at", "layer"))
        and text.plain_mtext(content(new)) == old["value"]
        and text.fast_plain_mtext(content(new)) == old["value"]
    )


def local(source, before, after, totals):
    a, b = bounds_in_cell(source), bounds_in_cell(after)
    start = bounds_in_cell(before)
    if not a or not b or not start:
        return
    prior = math.dist(a[:2], start[:2])
    distance = math.dist(a[:2], b[:2])
    if distance > prior or not (0.75 < b[2] / a[2] < 1.25 and 0.8 < b[3] / a[3] < 1.22):
        return
    f, e = similarity(source, before)
    g, q = similarity(source, after)
    if g < f + 0.02 or q < e + 0.015:
        return
    mass = source.sum()
    if abs(after.sum() / mass - 1) > abs(before.sum() / mass - 1) + 0.08:
        return
    gain = float(page_gain(totals, source, before, after))
    if gain <= 0:
        return
    return dict(
        before=f,
        after=g,
        exact_before=e,
        exact_after=q,
        prior_distance=prior,
        distance=distance,
        page_gain=gain,
    )


def propose(rows, targets, regions, styles):
    for i, box in regions:
        if rows[i].get("align") != "MIDDLE":
            continue
        for mode in ("regular", "compact", "serif"):
            if mode == "serif" and "CADER_SONG" not in styles:
                continue
            t = initial(rows[i], targets[i], mode)
            if t and valid(rows[i], t):
                yield dict(index=i, box=box, row=t, mode=mode)


def sidebearing(option, ref, raw, original, weight):
    row = option["row"]
    a, b = bounds_in_cell(ref), bounds_in_cell(raw)
    if not a or not b or not row["value"].isascii():
        return
    # Tracking the final glyph changes the advance at the end of the
    # paragraph, leaving the physical positions of the preceding gaps alone.
    pitch = b[2] / len(row["value"])
    delta = b[0] - a[0]
    p = row["paragraph"]
    tail = round(min(1.4, max(0.76, p["track"] + 2 * delta / max(5, pitch))), 5)
    ratio = a[3] / b[3]
    size = row["height"] * ratio
    factor = row["factor"] * a[2] / b[2] / ratio
    if weight:
        size *= 1.038
        factor *= 1.025
    head = round(min(1.44, max(1.0, p["head"] + 2 * (b[1] - a[1]) / size)), 5)
    if not (0.75 < size / original["height"] < 1.31 and 0.26 < factor < 1.88):
        return
    t = dict(
        row, height=round(size, 5), factor=round(factor, 5), paragraph=dict(p, head=head, tail=tail)
    )
    if valid(original, t):
        return dict(option, row=t, mode="weight" if weight else "bearing")


def compete(folder, source, rows, targets, regions, wait):
    from .sheet_glyph_fit import evaluate, fit
    from .sheet_small_print import options, supported

    size = source.shape[::-1]
    wait("body")
    body = raster(folder, "body", size)
    totals = page_counts(source, body)
    initial_choices = list(propose(rows, targets, regions, {r.get("style") for r in rows}))
    small = []
    for i, box in regions:
        if rows[i].get("align"):
            continue
        x, y, r, b = box
        for mode, t in options(rows[i], source[y:b, x:r], body[y:b, x:r]):
            if valid(rows[i], t):
                small.append(dict(index=i, box=box, mode=mode, row=t))
    previous = json.loads((folder / "changes.json").read_bytes())["accepted"]
    guards = {c["index"]: c for c in previous}
    base = (
        "calibrated"
        if json.loads((folder / "calibration.json").read_bytes())["accepted"]
        else "draft"
    )
    draft = raster(folder, base, size)
    # Some mixed Song paragraphs acquire different bearings when a separate
    # object requests an inline font override. Keep both native style trials,
    # but use numeric-only fitting on pages which compare Song with Hei.
    native_faces = any(c["mode"] == "serif" for c in initial_choices)
    if native_faces:
        small = [c for c in small if not c["row"]["paragraph"]["family"]]
    tuned = {}
    bearing = {}
    winners = {}
    printed = {}
    log = []
    for mode in TRIALS[1:]:
        if mode in GLYPH_TRIALS:
            choices = []
            for i in sorted(winners):
                best = winners[i]
                if (
                    best["row"]["paragraph"].get("bottom")
                    or best["row"].get("style") == "CADER_SONG"
                    or native_faces
                    and mode == "face"
                ):
                    continue
                x, y, r, b = best["box"]
                t = fit(best["row"], source[y:b, x:r], printed[i], mode)
                if t and 0.75 < t["height"] / rows[i]["height"] < 1.31 and valid(rows[i], t):
                    choices.append(dict(index=i, box=best["box"], row=t, mode=mode))
        elif mode == "fitted":
            choices = [tuned[i][1] for i in sorted(tuned)]
        elif mode in ("bearing", "weight"):
            choices = [bearing[i][mode] for i in sorted(bearing) if bearing[i][mode]]
        else:
            choices = [c for c in initial_choices if c["mode"] == mode]
        choices.extend(c for c in small if c["mode"] == mode)
        choices.sort(key=lambda c: c["index"])
        send(folder, mode, choices)
        wait(mode)
        if not choices:
            continue
        trial = raster(folder, mode, size)
        for option in choices:
            i = option["index"]
            x, y, r, b = option["box"]
            roi = np.s_[y:b, x:r]
            ref, raw = source[roi], trial[roi]
            bottom = option["row"]["paragraph"].get("bottom")
            if not bottom and mode not in ("bearing", "weight", *GLYPH_TRIALS) and raw.any():
                fit_score = similarity(ref, raw)[0]
                if fit_score > bearing.get(i, {}).get("score", 0):
                    bearing[i] = dict(
                        score=fit_score,
                        bearing=sidebearing(option, ref, raw, rows[i], False),
                        weight=sidebearing(option, ref, raw, rows[i], True),
                    )
            if not bottom and mode in ("regular", "compact", "serif"):
                t = fitted(option["row"], ref, raw, rows[i])
                score = similarity(ref, raw)[0] if raw.any() else 0.0
                if t and score > tuned.get(i, (-1, None))[0] and valid(rows[i], t):
                    tuned[i] = (score, dict(index=i, box=option["box"], mode="fitted", row=t))
            metrics = local(ref, body[roi], raw, totals)
            if bottom and metrics and not supported(ref, raw, body[roi]):
                metrics = None
            if metrics and i in guards and not accepted(source, draft, trial, [guards[i]]):
                metrics = None
            log.append(dict(index=i, mode=mode, score=metrics))
            if not metrics:
                continue
            old = winners.get(i)
            if old and (
                metrics["page_gain"] <= old["page_gain"]
                or metrics["distance"] > old["distance"] + 1
            ):
                continue
            if mode in GLYPH_TRIALS:
                count = len(rows[i]["value"])
                start = evaluate(ref, printed[i], count)
                finish = evaluate(ref, raw, count)
                if (
                    not start
                    or not finish
                    or metrics["after"] < old["after"]
                    or metrics["exact_after"] < old["exact_after"]
                    or metrics["distance"] > old["distance"]
                    or finish["center"] > start["center"] + 0.35
                    or finish["gap"] > start["gap"] + 0.5
                    or finish["stroke"] > start["stroke"] + 1
                ):
                    continue
                metrics.update(glyph_before=start, glyph_after=finish)
            winners[i] = dict(option, **metrics)
            printed[i] = raw.copy()
    choices = [winners[i] for i in sorted(winners)]
    send(folder, "choose", choices)
    for c in choices:
        rows[c["index"]] = c["row"]
    report = dict(windows=len(regions), trials=log, accepted=choices, before=coverage(source, body))
    (folder / "typeset.json").write_text(json.dumps(report, indent=2))


def verify(folder, source, proof, result):
    data = json.loads((folder / "typeset.json").read_bytes())
    size = source.shape[::-1]
    body = raster(folder, "body", size)
    records = data["accepted"]
    matched = 0
    for mode in {t["mode"] for t in records}:
        trial = raster(folder, mode, size)
        for t in records:
            if t["mode"] != mode:
                continue
            x, y, r, b = t["box"]
            if np.array_equal(proof[y:b, x:r], trial[y:b, x:r]):
                matched += 1
    outside = body != proof
    for t in records:
        x, y, r, b = t["box"]
        outside[y:b, x:r] = False
    leakage = int(np.count_nonzero(outside))
    return dict(
        windows=data["windows"],
        trials=len(data["trials"]),
        accepted=len(records),
        retained=matched,
        prior=data["before"]["f1"],
        outside_pixels=leakage,
        typeset_sha256=hashlib.sha256((folder / "typeset.json").read_bytes()).hexdigest(),
        changes_sha256=hashlib.sha256((folder / "changes.json").read_bytes()).hexdigest(),
        verified=not leakage
        and matched == len(records)
        and result["f1"] >= data["before"]["f1"] - 0.0001,
    )
