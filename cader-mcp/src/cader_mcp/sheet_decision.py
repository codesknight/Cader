"""Bounded second reads, with disagreement recorded independently of CAD commands."""

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np

from .sheet_benchmark import load_sheet
from .sheet_fonts import fit
from .sheet_lines import opinions, window


def safe(value):
    return (
        2 <= len(value) <= 48
        and value.isprintable()
        and any(c.isalnum() for c in value)
        and not any(c in '{}\\%"<>' or ord(c) > 65535 for c in value)
    )


def resolve(t, other, glyph):
    value = t["text"]
    readings = t.get("readings", [])
    chars = (
        "".join(c for c, _ in readings)
        if len(readings) == len(value) and all(len(c) == 1 and s >= 0.92 for c, s in readings)
        else None
    )
    if not safe(value):
        return value, "invalid"
    if other == value or chars == value:
        if other and chars and other != chars:
            return value, "conflict"
        return value, "line_agrees" if other == value else "chars_agree"
    if not other and not chars:
        return value, "local"
    if other and chars and other != chars:
        return value, "conflict"
    alt = other or chars
    if (
        not safe(alt)
        or len(value) != len(alt)
        or sum(a != b for a, b in zip(value, alt, strict=True)) != 1
    ):
        return value, "conflict"
    # Never guess an electrical identifier on a single conflicting read.
    if not (other and chars) and any(c.isdigit() for c in value + alt):
        return value, "conflict"
    original = fit(glyph, value)
    trial = fit(glyph, alt)
    if not original or not trial or trial[0]["score"] < max(0.70, original[0]["score"] + 0.055):
        return value, "conflict"
    return alt, "glyph_verified"


def enrich(ink, prior, lines, cloud=()):
    if lines["source"] != prior["source"]:
        raise ValueError("unbound OCR")
    counts = Counter()
    evidence = []
    merged = []
    previous = {(tuple(map(tuple, t["quad"])), t["text"]): t for t in prior.get("local", [])}
    for t in lines["words"]:
        x, y, r, b = t["box"]
        quad = ((x, y), (r - 1, y), (r - 1, b - 1), (x, b - 1))
        old = previous.get((quad, t["text"]), {})
        other = dict(cloud).get(tuple(window(t)))
        glyph = ink[y:b, x:r]
        if t["angle"]:
            glyph = np.rot90(glyph, -1)
        value, state = resolve(t, other, glyph)
        counts[state] += 1
        if other:
            counts["cloud"] += 1
            counts["same"] += int(other == t["text"])
        if state == "invalid":
            continue
        confirmed = state in ("line_agrees", "chars_agree", "glyph_verified") or old.get(
            "confirmed", False
        )
        # Preserve unresolved readings as pixels unless already admitted by the first pass.
        if state == "conflict" and not old:
            continue
        if state != "local":
            evidence.append(
                dict(box=t["box"], state=state, cloud=bool(other), original=t["text"], value=value)
            )
        confidence = t["score"] if not confirmed or state == "conflict" else max(0.9, t["score"])
        merged.append(
            dict(quad=quad, angle=t["angle"], text=value, score=confidence, confirmed=confirmed)
        )
    return dict(prior, local=merged, specialist=dict(counts=counts, evidence=evidence))


def repair_rows(ink, rows, targets, readings):
    """Try a local alternate transcription. Verify at 3x and again in native pixels."""
    import cv2

    from .sheet_fonts import raster, similarity
    from .sheet_text import paint_text

    log = []
    for i, (row, (x, y, r, b)) in enumerate(zip(rows, targets, strict=True)):
        if row["type"] != "TEXT" or not safe(row["value"]):
            continue
        old = row["value"]
        turn = row.get("rotation", 0)
        alternatives = set()
        for t in readings:
            if t["angle"] != turn or (not t["confirmed"] and t["score"] < 0.98):
                continue
            (lft, top), _, (right, bot), _ = t["quad"]
            inter = max(0, min(right + 1, r) - max(lft, x)) * max(0, min(bot + 1, b) - max(top, y))
            if inter < 0.82 * max((r - x) * (b - y), (right + 1 - lft) * (bot + 1 - top)):
                continue
            candidate = t["text"]
            if not safe(candidate) or len(candidate) != len(old) or candidate == old:
                continue
            if any(c.isdigit() for c in old + candidate) and not t["confirmed"]:
                continue
            if sum(a != b for a, b in zip(candidate, old, strict=True)) == 1:
                alternatives.add(candidate)
        if len(alternatives) != 1:
            continue
        value = alternatives.pop()
        glyph = np.rot90(ink[y:b, x:r], -(turn // 90))
        h, w = glyph.shape
        zoom = cv2.resize(glyph, (w * 3, h * 3), interpolation=cv2.INTER_NEAREST)
        left = fit(zoom, old)
        right = fit(zoom, value)
        if not left or not right or right[0]["score"] < max(0.62, left[0]["score"] + 0.04):
            continue
        style = right[0]["style"]
        candidate = next((t for t in fit(glyph, value) if t["style"] == style), None)
        if not candidate or abs(candidate["descent"]) > max(2, h * 0.16):
            continue
        baseline = np.zeros((h, w), np.uint8)
        paint_text(baseline, dict(row, at=[0, 1 - h], rotation=0))
        a = similarity(glyph, baseline)
        score = similarity(glyph, raster(style, value, w, h))
        if score < max(a + 0.05, 0.70):
            continue
        row.update(value=value, height=candidate["height"], factor=candidate["factor"])
        if style != "CADER":
            row["style"] = style
        log.append(dict(index=i, original=old, replacement=value, before=a, after=score))
    return log


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("inputs", "prior", "lines", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--cloud", type=Path)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=False)
    totals = Counter()
    for f in sorted(args.lines.glob("B*.json")):
        lines = json.loads(f.read_bytes())
        prior = json.loads((args.prior / f.name).read_bytes())
        cloud = opinions(args.cloud, lines) if args.cloud else {}
        enriched = enrich(load_sheet(args.inputs, lines["source"]), prior, lines, cloud)
        (args.out / f.name).write_text(json.dumps(enriched), encoding="utf8")
        totals.update(enriched["specialist"]["counts"])
    print(totals)


if __name__ == "__main__":
    main()
