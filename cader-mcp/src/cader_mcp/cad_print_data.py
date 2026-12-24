"""Offline reader for the audited P3.16 real print crops. Never read pilot pixels here."""

import hashlib
import json
import re
from collections import Counter

import cv2
import numpy as np

from .cad_sequence_data import sha, signed


def normalize(text):
    return re.sub("[^A-Z0-9一-龥]", "", text.upper())


def group(text):
    if len(text) == 1:
        return "fit"
    key = hashlib.sha256(normalize(text).encode()).digest()
    if key[0] % 5 == 0:
        return "validation"
    return "development" if key[1] % 5 == 0 else "fit"


def inventory(root):
    items = []
    audits = {}
    excluded = 0
    hashes = set()
    sources = {}
    for batch in ("a", "b", "c"):
        folder = root / batch
        raw = (folder / "audit.json").read_bytes()
        audits[batch] = sha(raw)
        audit = json.loads(raw)
        signed(folder / "synthetic.cad.json", audit["plan"])
        quarantine = signed(folder / "quarantine.jsonl", audit["manifests"]["quarantine.jsonl"])
        banned = {r["id"] for r in map(json.loads, quarantine.splitlines())}
        excluded += len(banned)
        samples = signed(folder / "samples.jsonl", audit["manifests"]["samples.jsonl"])
        for r in map(json.loads, samples.splitlines()):
            split = group(r["text"])
            key = normalize(r["text"])
            if (
                not re.fullmatch(batch + "-[0-9]{4}", r["id"])
                or r["id"] in banned
                or r["batch"] != batch
                or r["crop"] != "crops/" + r["id"] + ".png"
                or r["sha256"] in hashes
                or r["split"] != ("validation" if split == "validation" else "train")
                or sources.setdefault(key, split) != split
            ):
                raise ValueError("invalid print partition")
            hashes.add(r["sha256"])
            items.append((split, r))
    counts = Counter(part for part, _ in items)
    if excluded != 19 or counts != dict(fit=5503, development=88, validation=94):
        raise ValueError("different CAD print corpus")
    return items, sha(json.dumps(audits, sort_keys=True).encode())


def crop(root, row):
    directory = (root / row["batch"] / "crops").resolve(strict=True)
    path = (root / row["batch"] / row["crop"]).resolve(strict=True)
    if path.parent != directory or not path.is_relative_to(root.resolve()):
        raise ValueError("outside print dataset")
    data = signed(path, row["sha256"])
    image = cv2.imdecode(np.frombuffer(data, np.uint8), 0)
    mask = (image < 224).astype(np.uint8)
    if mask.sum() != row["ink_pixels"]:
        raise ValueError("wrong print crop")
    x, y, w, h = cv2.boundingRect(mask)
    return np.ascontiguousarray(mask[y : y + h, x : x + w])
