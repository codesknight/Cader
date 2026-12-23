"""Rank native TEXT and MTEXT difference windows after an independent replot."""

import argparse
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np

from .sheet_feedback import coverage
from .sheet_registration import measure


def rank(source, proof, boxes, limit=12):
    if proof.shape != source.shape:
        raise ValueError("unaligned plot")
    h, w = source.shape
    issues = []
    for i, (x, y, r, b) in enumerate(boxes):
        if not 0 <= x < r <= w or not 0 <= y < b <= h:
            raise ValueError("invalid target")
        a, p = source[y:b, x:r], proof[y:b, x:r]
        if not a.any():
            continue
        ratio = float(p.sum() / a.sum())
        f1 = coverage(a, p)["f1"] if p.any() else 0
        # A density difference may also reflect a different character, clipping or a nearby rule.
        flags = []
        if f1 < 0.8:
            flags.append("shape_or_alignment")
        if ratio > 1.4 or ratio < 0.72:
            flags.append("ink_density")
        if 0 < x and 0 < y and r < w and b < h:
            edge = proof[y - 1 : b + 1, x - 1 : r + 1]
            if any(v.any() for v in (edge[0], edge[-1], edge[:, 0], edge[:, -1])):
                flags.append("outside_target")
        if not flags:
            continue
        width = min(w, max(400, r - x + 80))
        height = min(h, max(320, b - y + 80))
        left = max(0, min(w - width, (x + r - width) // 2))
        top = max(0, min(h - height, (y + b - height) // 2))
        issues.append(
            dict(index=i, f1=f1, ink_ratio=ratio, flags=flags, window=[left, top, width, height])
        )
    windows = []
    for t in sorted(issues, key=lambda t: (t["f1"], t["index"])):
        x, y, w, h = t["window"]
        if any(abs(x - a) < w // 2 and abs(y - b) < h // 2 for a, b, _, _ in windows):
            continue
        # Diagnose plot drift on shortlisted windows only. Keep ranking in source coordinates.
        t["registration"] = measure(source, proof, boxes, boxes[t["index"]])
        windows.append(t["window"])
        if len(windows) >= limit:
            break
    return dict(targets=len(boxes), issues=issues, windows=windows, quality_accepted=False)


def inspect(folder, key, image):
    native = folder / "acceptance" / key / "native"
    batch = (folder / (key + ".cad.json")).read_bytes()
    data = json.loads(batch)
    report = json.loads((native / "report.json").read_bytes())
    original = image.read_bytes()
    proof = (native / "proof.png").read_bytes()
    if (
        hashlib.sha256(batch).hexdigest() != report["batch_sha256"]
        or (
            "proof_sha256" in report and hashlib.sha256(proof).hexdigest() != report["proof_sha256"]
        )
        or data["source"]["id"] != key
        or hashlib.sha256(original).hexdigest() != data["source"]["sha256"]
    ):
        raise ValueError("source or batch mismatch")

    def mask(raw):
        gray = cv2.imdecode(np.frombuffer(raw, np.uint8), 0)
        if np.median(gray[np.ix_([0, -1], [0, -1])]) < 128:
            gray = 255 - gray
        return (gray < 224).astype(np.uint8)

    return dict(
        source=data["source"]["sha256"],
        proof_sha256=hashlib.sha256(proof).hexdigest(),
        **rank(mask(original), mask(proof), data["label_targets"]),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exports", type=Path)
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    key = "B" + hashlib.sha256(args.image.read_bytes()).hexdigest()[:12]
    print(json.dumps(inspect(args.exports, key, args.image)))
