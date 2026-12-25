"""Measure an isolated inclined callout with a horizontal rule at its lower edge.

This research-only profile neither replaces the general ownership checks nor
issues write authorization. A trusted caller verifies OCR and native readbacks
before supplying evidence. Compare the retained paths *without* any new text.
"""

import re
from dataclasses import dataclass

import cv2
import numpy as np

from .inclined_proof import _separate, crop, crop_digest, validate_edit
from .local_vectors import _index
from .sheet_spotter import isolate_rules
from .sheet_writeback import reserve
from .small_oblique import propose
from .text_trial_content import _gray_votes, _readable, _score

ENGINE = "ruled-proof-v1"


@dataclass(frozen=True)
class Trial:
    nearby: tuple[int, ...]
    removed: tuple[int, ...]
    flat: tuple[int, ...]
    box: tuple[int, int, int, int]


def _aligned_votes(clip):
    pad = np.pad(255 - clip, 6, constant_values=255)
    votes = _gray_votes(pad, [([6, 6, clip.shape[1] + 6, clip.shape[0] + 6], 0)])
    if len(votes) != 1:
        raise ValueError("missing callout reread")
    return votes[0]


def confirm(gray, records):
    """Require a disjoint independently read pair. Related local views only veto."""
    if len(records) != 2:
        raise ValueError("two readings required")
    positions = propose(gray, limit=160)
    seen = set()
    clips = []
    words = []
    for z in records:
        i = z["window"]
        row = z["row"]
        text, score = row["grayscale"]
        other, quality = row["binary"]
        check = z["independent"]
        receipt = check["receipt_sha256"]
        if (
            type(i) is not int
            or not 0 <= i < len(positions)
            or row != dict(positions[i], grayscale=row["grayscale"], binary=row["binary"])
            or row["kind"] != "callout"
            or row["review_only"] is not True
            or not isinstance(text, str)
            or not re.fullmatch(r"[\u3400-\u9fff]{5}", text)
            or type(score) not in (float, int)
            or not 0.97 <= score <= 1
            or type(quality) not in (float, int)
            or not 0 <= quality <= 1
            or (other != text and quality >= 0.95)
            or not isinstance(other, str)
            or set(check) != {"crop_sha256", "receipt_sha256", "value"}
            or not isinstance(receipt, str)
            or not re.fullmatch("[a-f0-9]{64}", receipt)
            or receipt in seen
            or check["value"] != text
        ):
            raise ValueError("unconfirmed callout")
        patch = crop(gray, row)
        if (
            min(patch.shape) < 8
            or max(patch.shape) > 220
            or crop_digest(patch) != check["crop_sha256"]
        ):
            raise ValueError("callout pixels changed")
        clips.append(patch)
        words.append(text)
        seen.add(receipt)
    boxes = [e["row"]["box"] for e in records]
    if words[0] != words[1] or not _separate(*boxes):
        raise ValueError("no independent location")
    raw = _gray_votes(gray, [(box, 0) for box in boxes])
    deskewed = [_aligned_votes(clip) for clip in clips]
    for pair in [*raw, *deskewed]:
        if (
            len(pair) != 2
            or not all(map(_readable, pair))
            or any(t != words[0] or not 0.90 <= q <= 1 for t, q in pair)
        ):
            raise ValueError("inconsistent callout reread")
    if len(raw) != 2:
        raise ValueError("missing callout reread")
    return words[0]


def _relative(row, points):
    a, b, r, v = row["frame"]
    x, y, _, _ = row["interval"]
    mat = cv2.getRotationMatrix2D(((r - a) / 2, (v - b) / 2), row["deskew"], 1)
    return (points - [a, b]) @ mat[:, :2].T + mat[:, 2] - [x, y]


def _protect(options, kept, wire, core):
    """Greedily retain complete paths, preferring small intrusions into letters."""
    missing = np.zeros_like(wire)
    for _, mark in options:
        missing |= mark & wire & (1 - kept)
    choices = options.copy()
    while missing.any():
        _, j = max(
            (int((mark & missing).sum()) / (1 + int((core & mark & (1 - kept)).sum())), n)
            for n, (_, mark) in enumerate(choices)
        )
        _, mark = choices.pop(j)
        kept |= mark
        missing &= 1 - mark
    return [i for i, _ in choices]


def _flat(points, pen, width, level):
    """Vertical open strokes only. Their actual end faces stop above the rule."""
    if len(points) != 2 or not 3 < pen <= 12 or not np.array_equal(points, np.rint(points)):
        return False
    (x, y), (u, v) = points
    return bool(
        x == u
        and y != v
        and x - pen / 2 > 0
        and x + pen / 2 < width - 1
        and min(y, v) > 0
        and max(y, v) + 2 < level
    )


def _region(box):
    x, y, r, b = box
    return np.s_[y - 8 : b + 8, x - 8 : r + 8]


def select(ink, plan, records, risk, row):
    """Produce a path-only specimen. No long path, lead, or external path is cut."""
    box = row["box"]
    x, y, r, b = box
    w, h = r - x, b - y
    if (
        any(type(k) is not int for k in box)
        or row["kind"] != "callout"
        or row["review_only"] is not True
        or type(row["deskew"]) not in (float, int)
        or not 0.65 <= abs(row["deskew"]) <= 4
        or not (
            12 <= x < r <= ink.shape[1] - 12
            and 12 <= y < b <= ink.shape[0] - 12
            and 50 <= w <= 150
            and 14 <= h <= 30
        )
    ):
        raise ValueError("unmeasured callout bounds")
    region = _region(box)
    blocked = reserve(np.zeros_like(ink), records, plan["label_targets"], [], risk)
    if blocked[y - 2 : b + 2, x - 2 : r + 2].any():
        raise ValueError("protected callout")
    ref = ink[region]
    wire = ref - isolate_rules(ink)[region]
    stripe = wire[8:-8, 8:-8]
    if (
        not stripe.any()
        or stripe[: h * 3 // 4].any()
        or stripe.sum(axis=1).max() < max(37, w * 0.6)
    ):
        raise ValueError("not a lower rule")
    level = int(np.nonzero(stripe)[0].min())
    if wire[: level + 8, 6:-6].any():
        raise ValueError("other line in callout")
    entities = plan["entities"]
    ids, left, top, right, bottom = _index(entities)
    nearby = (
        ids[(left < r + 9) & (top < b + 9) & (right >= x - 9) & (bottom >= y - 9)]
        .astype(int)
        .tolist()
    )
    if not 2 <= len(nearby) <= 192:
        raise ValueError("unbounded path group")
    held = np.zeros_like(ref)
    options = []
    flat = set()
    left_edge, t, u, v = row["interval"]
    for i in nearby:
        entity = entities[i]
        points = np.asarray(entity["points"]) * [1, -1]
        local = points - [x, y]
        path = np.zeros_like(ref)
        pen = entity["width"]
        pts = np.rint(local + [8, 8]).astype(np.int32)
        cv2.polylines(path, [pts], entity["closed"], 1, max(1, round(pen)))
        aligned = _relative(row, points)
        a, c = aligned.min(axis=0)
        m, n = aligned.max(axis=0)
        eligible = (
            entity["layer"] in ("TEXT_HINT", "OUTLINES")
            and 0 < pen <= 12
            and -0.5 <= a
            and m <= u - left_edge
            and -0.5 <= c
            and n <= v - t
            and max(m - a, n - c) < 37
            and path.any()
            and path.sum() == path[6:-6, 6:-6].sum()
        )
        if not eligible:
            held |= path
            continue
        options.append((i, path))
        if not entity["closed"] and _flat(local, pen, w, level):
            flat.add(i)
    core = ref & (1 - cv2.dilate(wire, np.ones((3, 3), np.uint8)))
    core[:10] = core[-10:] = 0
    core[:, :10] = core[:, -10:] = 0
    removed = _protect(options, held, wire, core)
    extra = flat - set(removed)
    if not removed or len(extra) > 1:
        raise ValueError("unbounded flat cap correction")
    return Trial(
        tuple(nearby), tuple(sorted(set(removed) | extra)), tuple(sorted(extra)), tuple(box)
    )


def validate_control(trial, plan, ink, prior, rows, complete, retained):
    """Verify untouched native pixels, including the rule, with all glyphs absent."""
    area = _region(trial.box)
    expected = [plan["entities"][i] for i in trial.nearby if i not in trial.removed]
    wire = (ink - isolate_rules(ink))[area]
    if (
        not expected
        or rows != expected
        or not np.array_equal(complete, prior[area])
        or retained.shape != wire.shape
        or retained.dtype != np.uint8
        or retained.max() > 1
    ):
        raise ValueError("unbound retained paths")
    changed = complete != retained
    outside = changed.copy()
    outside[6:-6, 6:-6] = False
    if (
        outside.any()
        or (wire & changed).any()
        or not wire.any()
        or (wire & retained).sum() < 0.90 * int(wire.sum())
        or (retained > complete).any()
    ):
        raise ValueError("line or surrounding ink changed")
    local = np.s_[8:-8, 8:-8]
    source = ink[area][local]
    fringe = cv2.dilate(wire, np.ones((9, 9), np.uint8))
    core = (1 - cv2.dilate(wire, np.ones((3, 3), np.uint8)))[local]
    remaining = int((retained[local] & core).sum())
    if (
        not source.any()
        or not changed.any()
        or (retained[local] & (1 - fringe[local])).any()
        or remaining > 0.10 * int((source & core).sum())
    ):
        raise ValueError("unexplained interior ink")
    return dict(
        remaining=remaining,
        removed=len(trial.removed),
        retained=len(expected),
        changed=int(changed.sum()),
        outside=0,
        axis_changes=0,
        delivery=False,
    )


def combine(before, result, trial, records, window, word, label):
    """Extend a verified inclined experiment, retaining the original entity indices."""
    plan, edits, cuts, states = result
    parent = before["entities"]
    start = len(before["label_targets"])
    prefix = len(plan["label_targets"])
    kept = [e for i, e in enumerate(parent) if i >= start and i not in cuts]
    pair = {q["window"]: q for q in records}
    if (
        len(pair) != 2
        or len(records) != 2
        or window not in pair
        or label["type"] != "MTEXT"
        or label["value"] != word
        or not re.fullmatch(r"[\u3400-\u9fff]{5}", word)
        or any(
            v["independent"]["value"] != word or v["row"]["grayscale"][0] != word
            for v in pair.values()
        )
        or tuple(pair[window]["row"]["box"]) != trial.box
        or not trial.removed
        or set(cuts).intersection(trial.nearby)
        or not set(trial.removed).issubset(trial.nearby)
        or not all(
            start <= i < len(parent) and parent[i]["type"] == "LWPOLYLINE" for i in trial.removed
        )
        or any(not _separate(box, trial.box) for box in plan["label_targets"])
        or any(edit["window"] >= window for edit in edits)
        or prefix != start + len(edits)
        or plan["entities"] != parent[:start] + [e["label"] for e in edits] + kept
    ):
        raise ValueError("unbound ruled splice")
    (other,) = set(pair) - {window}
    edit = dict(
        window=window,
        box=list(trial.box),
        deskew=pair[window]["row"]["deskew"],
        label=label,
        index=prefix,
        corroborated_by=other,
        witness="ruled",
        contact=True,
    )
    # Apply the exact same paragraph and anchor limits as isolated callouts.
    validate_edit(dict(edit, witness="inclined", contact=False))
    cuts = {**cuts, **dict.fromkeys(trial.removed, window)}
    tail = [e for i, e in enumerate(parent) if i >= start and i not in cuts]
    updated = dict(
        plan,
        entities=plan["entities"][:prefix] + [label] + tail,
        label_targets=plan["label_targets"] + [edit["box"]],
    )
    states = list(states) + ["held"] * max(0, window + 1 - len(states))
    states[window] = "trial"
    return updated, [*edits, edit], cuts, states


def check_preview(trial, plan, ink, previous, current, report):
    """Explain a round-cap preview discrepancy. Never clear the original refusal."""
    area = _region(trial.box)
    axes = ink - isolate_rules(ink)
    lost = axes & previous & (1 - current)
    count = int(lost.sum())
    if (
        report["outside"]
        or report["missed"]
        or report["false"]
        or report["issues"] != (["line_loss"] if count else [])
        or report["line_loss"] != count
        or count != int(lost[area].sum())
        or report["safe"] != (not count)
        or report["delivery"] is not False
        or len(trial.flat) > 1
        or (count and not trial.flat)
    ):
        raise ValueError("unexplained geometry change")
    x, y, r, b = trial.box
    if count:
        (i,) = trial.flat
        e = plan["entities"][i]
        pts = np.asarray(e["points"]) * [1, -1] - [x, y]
        level = int(np.nonzero(axes[y:b, x:r])[0].min())
        if (
            i not in trial.removed
            or e["closed"]
            or e["type"] != "LWPOLYLINE"
            or not _flat(pts, e["width"], r - x, level)
        ):
            raise ValueError("unverified end face")
        cap = np.zeros_like(lost[area])
        cv2.polylines(cap, [(pts + 8).astype(np.int32)], False, 1, round(e["width"]))
        if (lost[area] & (1 - cap)).any():
            raise ValueError("loss beyond cap")
    return dict(round_cap_pixels=count, delivery=False)


def assess_plot(ink, prior, gray, row, word):
    """Compare one new callout against the previous whole plot, without CAD truth."""
    from .sheet_fidelity import similarity
    from .small_print_gate import compare_window

    if gray.dtype != np.uint8 or gray.shape != ink.shape or prior.shape != ink.shape:
        raise ValueError("different page")
    axes = ink - isolate_rules(ink)
    new = (gray < 224).astype(np.uint8)
    box = row["box"]
    local = compare_window(ink, prior, new, axes, box)
    x, y, r, b = box
    diff = new != prior
    gained = int((axes & new & (1 - prior)).sum())
    lost = int((axes & prior & (1 - new)).sum())
    diff[y - 2 : b + 2, x - 2 : r + 2] = False
    (raw,) = _gray_votes(gray, [(box, 0)])
    aligned = _aligned_votes(crop(gray, row))
    return dict(
        local=local,
        before=similarity(ink, prior),
        after=similarity(ink, new),
        outside=int(diff.sum()),
        axis_added=gained,
        axis_lost=lost,
        raw=_score(word, raw),
        aligned=_score(word, aligned),
        delivery=False,
    )
