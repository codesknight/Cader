"""Transcribe bounded detected windows. No reference, DXF or network in this stage."""

from collections import Counter

import cv2
import numpy as np

from .sheet_glyph_verify import read_images

MAX_VIEWS = 2200


def permitted(value):
    return (
        isinstance(value, str)
        and 1 <= len(value) <= 32
        and value.isprintable()
        and all(c not in '{}\\%"<>\ufffd\u25a1' and ord(c) <= 65535 for c in value)
        and any(c.isalnum() for c in value)
    )


def view(line, alternate=False):
    h, w = line.shape
    ratio = 1.65 if alternate else 1.23
    width = min(720, round(w * 40 * ratio / h))
    gray = cv2.resize(line * 255, (max(5, width), 40), interpolation=cv2.INTER_CUBIC)
    margin = 8 if alternate else 5
    return cv2.cvtColor(255 - np.pad(gray, ((margin, margin), (12, 12))), cv2.COLOR_GRAY2BGR)


def batched(samples, reader=read_images):
    """Score tight windows once per distinct image, grouping similar aspect ratios."""
    results = [("", 0.0)] * len(samples)
    order = sorted(range(len(samples)), key=lambda i: samples[i].shape[1])
    for start in range(0, len(order), 24):
        batch = order[start : start + 24]
        readings = reader([samples[i] for i in batch])
        if len(readings) != len(batch):
            continue
        for index, (text, score) in zip(batch, readings, strict=True):
            value = text.strip()
            if permitted(value) and 0 < float(score) <= 1:
                results[index] = (value, float(score))
    return results


def read_turns(ink, regions, reader=read_images):
    cache = {}
    images = []
    jobs = []
    for j, region in enumerate(regions):
        x, y, r, b = region["box"]
        for turn, prior in region["turns"]:
            line = np.rot90(ink[y:b, x:r], -(turn // 90))
            if line.shape[1] < 0.22 * line.shape[0]:
                continue
            # Never invent another orientation when only a tiny fragment survived.
            key = (line.shape, np.packbits(line).tobytes())
            if key not in cache:
                if len(images) >= MAX_VIEWS:
                    continue
                cache[key] = len(images)
                images.append(view(line))
            jobs.append((j, turn, prior, cache[key]))
    scores = batched(images, reader)
    records = [[] for _ in regions]
    for j, turn, prior, index in jobs:
        value, score = scores[index]
        if value and score >= 0.65:
            records[j].append(dict(angle=turn, confidence=score, region=prior, text=value))
    return records, len(images)


def choose(regions, records):
    # Estimate nominal heights and writing direction from strong, asymmetric readings.
    support = Counter()
    for region, reads in zip(regions, records, strict=True):
        x, y, r, b = region["box"]
        options = sorted(reads, key=lambda t: -t["confidence"])
        if not options:
            continue
        first = options[0]
        if first["confidence"] < 0.95 or len(first["text"]) < 2:
            continue
        if len(options) > 1 and first["confidence"] - options[1]["confidence"] < 0.05:
            continue
        angle = first["angle"]
        height = r - x if angle else b - y
        for i in (-1, 0, 1):
            support[angle, height + i] += 1

    proposals = []
    for region, reads in zip(regions, records, strict=True):
        x, y, r, b = region["box"]
        ranked = []
        for row in reads:
            a = row["angle"]
            h, w = (r - x, b - y) if a else (b - y, r - x)
            text = row["text"]
            char_width = w / (h * len(text))
            if not 0.14 <= char_width <= (1.48 if len(text) == 1 else 1.67):
                continue
            if row["confidence"] < (0.925 if len(text) == 1 else 0.8):
                continue
            evidence = min(1, support[a, h] / 12)
            quality = row["confidence"] + 0.055 * row["region"] + 0.065 * evidence
            ranked.append((quality, row))
        if not ranked:
            continue
        ranked.sort(key=lambda t: -t[0])
        best, row = ranked[0]
        gap = best - ranked[1][0] if len(ranked) > 1 else 1
        proposals.append(
            dict(
                quad=[[x, y], [r - 1, y], [r - 1, b - 1], [x, b - 1]],
                text=row["text"],
                angle=row["angle"],
                score=row["confidence"],
                direction_margin=round(gap, 5),
                region=row["region"],
            )
        )
    return proposals
