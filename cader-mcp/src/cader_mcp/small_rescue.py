"""Corroborate previously withheld OCR windows from pixels. Never authorize a write."""

import argparse
import json
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np

from . import cad_ocr
from .corpus_audit import digest
from .sheet_benchmark import load_sheet
from .sheet_fonts import fit, raster, shape, similarity
from .sheet_recovery import Candidate
from .sheet_spot_read import permitted
from .sheet_spotter import isolate_rules
from .sheet_writeback import reserve
from .small_coexist import neighbors
from .small_replay import SINGLE, read
from .small_review import PINNED
from .small_single import isolated


def eligible(row):
    value, p = row["binary"]
    alt, q = row["grayscale"]
    box = row["box"]
    return (
        value == alt
        and permitted(value)
        and 2 <= len(value) <= 20
        and all(c.isalnum() or c in ".+-_/" for c in value)
        and row["rotation"] in (0, 90, 270)
        and not row["ambiguity"]
        and 0.91 <= p <= 1
        and 0.91 <= q <= 1
        and max(p, q) >= 0.96
        and 0.42 <= row["detector"] <= 1
        and len(box) == 4
        and all(type(x) is int for x in box)
    )


def glyph_support(line, value, style):
    """Independent ink boundaries, never cuts derived from the proposed character count."""
    pieces = cad_ocr.segments(line)
    if len(pieces) != len(value) or not value.isalnum():
        return False
    scores = []
    for char, part in zip(value, pieces, strict=True):
        x, y, w, h = cv2.boundingRect(part)
        glyph = part[y : y + h, x : x + w]
        if w < 2 or h < 5 or not shape(style, char):
            return False
        score = similarity(glyph, raster(style, char, w, h))
        if score < 0.80:
            return False
        for group in ("O0Q", "I1l", "B8", "S5", "Z2", "G6"):
            if char not in group:
                continue
            for other in group:
                if other != char and shape(style, other):
                    competitor = similarity(glyph, raster(style, other, w, h))
                    if competitor + 0.01 > score:
                        return False
        scores.append(score)
    return sum(scores) >= len(value) * 0.855


def repeated(line, row, peers, ink):
    """Different location, matching geometry, same dual read, stronger support elsewhere."""
    x, y, r, b = row["box"]
    h, w = line.shape
    for other in peers:
        a, c, u, v = other["box"]
        if not (a >= r + 3 or u <= x - 3 or c >= b + 3 or v <= y - 3):
            continue
        sample = np.rot90(ink[c:v, a:u], -(other["rotation"] // 90))
        if not (0.85 * h <= sample.shape[0] <= 1.15 * h and 0.9 * w <= sample.shape[1] <= 1.1 * w):
            continue
        if similarity(line, cv2.resize(sample, (w, h), interpolation=cv2.INTER_NEAREST)) >= 0.91:
            return True
    return False


def inspect(ink, clean, blocked, row, peers):
    if not eligible(row):
        return "confidence"
    box = row["box"]
    x, y, r, b = box
    turn = row["rotation"]
    contact = neighbors(ink, clean, box)
    if contact is None:
        return "inseparable"
    if blocked[y - 2 : b + 2, x - 2 : r + 2].any():
        return "protected"
    glyph = ink[y:b, x:r]
    line = np.rot90(glyph, -(turn // 90))
    h, w = line.shape
    value, p = row["binary"]
    confidence = min(p, row["grayscale"][1])
    if not (
        7 <= h <= 15
        and 0.22 * h * len(value) <= w <= min(240, 1.7 * h * len(value))
        and 0.07 <= line.mean() <= 0.72
    ):
        return "size"
    # Only multi-character runs enter this path. Require at least a full glyph
    # height of axial clearance even when neighbors are in an adjacent table cell.
    left, top = max(0, x - h), max(0, y - h)
    local = clean[top : b + h, left : r + h]
    if not isolated(local, [x - left, y - top, r - left, b - top], turn):
        return "fragment"
    vote = cad_ocr.read_line(line)
    model = bool(vote and cad_ocr.accepted(vote))
    if model and vote["text"] != value:
        return "contradiction"
    styles = [
        s for s in fit(line, value) if 0.6 <= s["ink_ratio"] <= 1.6 and 0.36 <= s["factor"] <= 1.52
    ]
    if not styles or styles[0]["score"] < 0.78:
        return "fit"
    style = styles[0]
    score = style["score"]
    if model and score >= 0.79:
        witness = "model"
    elif (confidence >= 0.982 or score >= 0.825) and repeated(line, row, peers.get(value, ()), ink):
        witness = "repeat"
    elif (
        vote
        and vote["text"] == value
        and vote["score"] >= 0.9
        and vote["margin"] >= 0.04
        and row["detector"] >= 0.85
        and (confidence >= 0.982 or score >= 0.825)
    ):
        witness = "corroborated"
    elif (confidence >= 0.982 or score >= 0.835) and glyph_support(line, value, style["style"]):
        witness = "glyphs"
    else:
        return "unconfirmed"
    label = Candidate(value, confidence, box, glyph, turn, contact, style).row()
    return dict(box=box, label=label, fit=score, contact=contact, witness=witness)


def propose(ink, data, records, risk, rows, previous):
    """Reserve even rejected print trials; never offer to replace an existing label."""
    if cad_ocr.current() is None:
        raise ValueError("missing pinned OCR model")
    trials = []
    peers = defaultdict(list)
    for row, history in zip(rows, previous, strict=True):
        if history == "trial":
            trials.append(row["box"])
        if eligible(row) and min(row["binary"][1], row["grayscale"][1]) >= 0.982:
            x, y, r, b = row["box"]
            if 0 <= x < r <= ink.shape[1] and 0 <= y < b <= ink.shape[0]:
                peers[row["binary"][0]].append(row)
    blocked = reserve(np.zeros_like(ink), records, data["label_targets"] + trials, [], risk)
    clean = isolate_rules(ink)
    accepted, outcomes = [], []
    for i, (row, history) in enumerate(zip(rows, previous, strict=True)):
        if history not in ("uncertain", "fit"):
            outcomes.append("excluded")
            continue
        candidate = inspect(ink, clean, blocked, row, peers)
        if isinstance(candidate, str):
            outcomes.append(candidate)
            continue
        x, y, r, b = row["box"]
        blocked[y:b, x:r] = 1
        accepted.append(dict(candidate, window=i))
        outcomes.append("trial")
    return dict(accepted=accepted, outcomes=outcomes)


def _inputs(inputs, prior, predictions, previous, item):
    key = item["id"]
    if key != "B" + item["sha256"][:12] or len(key) != 13 or not key[1:].isalnum():
        raise ValueError("invalid sheet id")
    observed = predictions / (key + ".json")
    receipt = previous / (key + ".receipt.json")
    packet, history = read(observed), read(receipt)
    bindings = dict(
        source=item,
        observations=digest(observed),
        previous=digest(receipt),
        prior={s: digest(prior / (key + s)) for s in (".json", ".cad.json", ".text.json")},
    )
    if (
        digest(inputs / (key + ".png")) != item["sha256"]
        or history["source"] != item
        or packet["source"] != item
        or packet["model"] != PINNED
        or history["model"] != SINGLE
        or "allow" in history
        or history["observations"] != bindings["observations"]
        or any(history["prior"][s] != bindings["prior"][s] for s in (".cad.json", ".text.json"))
        or len(packet["rows"]) != len(history["outcomes"])
    ):
        raise ValueError("unbound rescue evidence")
    return bindings, packet["rows"], history["outcomes"]


def _predict(inputs, prior, item, bindings, rows, history):
    ink = load_sheet(inputs, item)
    raw, data, text = (read(prior / (item["id"] + s)) for s in (".json", ".cad.json", ".text.json"))
    if not all(d["source"] == item for d in (raw, data, text)):
        raise ValueError("different drawing")
    result = propose(ink, data, raw["records"], text["preflight"], rows, history)
    return dict(bindings, **result)


def verified(inputs, prior, predictions, previous, frozen, item, *, recompute=False):
    """Replay when consuming a receipt outside the original, trusted freeze."""
    args = _inputs(inputs, prior, predictions, previous, item)
    bindings, rows, history = args
    file = frozen / (item["id"] + ".json")
    if digest(file) != read(frozen / "manifest.json")["files"][item["id"]]:
        raise ValueError("changed rescue evidence")
    packet = read(file)
    if any(packet[k] != v for k, v in bindings.items()):
        raise ValueError("changed rescue inputs")
    trials = [i for i, v in enumerate(packet["outcomes"]) if v == "trial"]
    if len(rows) != len(packet["outcomes"]) or trials != [e["window"] for e in packet["accepted"]]:
        raise ValueError("misbound rescue windows")
    for e in packet["accepted"]:
        j = e["window"]
        row = rows[j]
        label = e["label"]
        if not (
            history[j] in ("uncertain", "fit")
            and eligible(row)
            and e["box"] == row["box"]
            and label["type"] == "TEXT"
            and label["value"] == row["binary"][0]
            and label.get("rotation", 0) == row["rotation"]
        ):
            raise ValueError("misbound rescue text")
    if recompute and packet != _predict(inputs, prior, item, *args):
        raise ValueError("rescue replay mismatch")
    return packet["accepted"]


def freeze(inputs, prior, predictions, previous, frozen):
    cv2.setNumThreads(1)
    frozen.mkdir()
    files = {}
    total = 0
    for item in map(json.loads, (inputs / "manifest.jsonl").read_bytes().splitlines()):
        args = _inputs(inputs, prior, predictions, previous, item)
        packet = _predict(inputs, prior, item, *args)
        file = frozen / (item["id"] + ".json")
        with file.open("x") as stream:
            json.dump(packet, stream, allow_nan=False)
        files[item["id"]] = digest(file)
        total += len(packet["accepted"])
    with (frozen / "manifest.json").open("x") as stream:
        json.dump(dict(files=files, accepted=total), stream)
    print(len(files), total)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("inputs", "prior", "predictions", "previous", "frozen"):
        parser.add_argument(key, type=Path)
    freeze(**vars(parser.parse_args()))
