"""Plan line-only second opinions. Never send an OCR hypothesis to the second reader."""

import json
from pathlib import Path

from .sheet_specialist import hard


def window(t):
    x, y, r, b = t["box"]
    return [x - 4, y - 4, r - x + 8, b - y + 8, t["angle"]]


def requests_for(local):
    candidates = []
    for t in local["words"][: len(local["words"]) - local.get("extended", 0)]:
        if not hard(t):
            continue
        x, y, w, h, a = window(t)
        if min(x, y) < 0 or min(w, h) < 16 or max(w, h) > 680:
            continue
        value = t["text"]
        weight = abs(t["score"] - 0.89) - 0.04 * any(ord(c) > 127 for c in value)
        candidates.append((weight, [x, y, w, h, a]))
    selected = []
    for _, box in sorted(candidates):
        if box not in selected:
            selected.append(box)
        if len(selected) == 3:
            break
    return selected


def plan(local, path):
    windows = requests_for(local)
    if not windows:
        return []
    return [dict(path=path, sha256=local["source"]["sha256"], windows=windows)]


def opinions(folder: Path, local, *, windows=None):
    import hashlib

    dest = {}
    allowed = requests_for(local) if windows is None else windows
    source = local["source"] if windows is None else local
    for path in folder.glob("*.json"):
        row = json.loads(path.read_bytes())
        if row["source"] != source["sha256"] or row["window"] not in allowed:
            continue
        binding = {k: row[k] for k in ("source", "window", "png")}
        digest = hashlib.sha256(json.dumps(binding, separators=(",", ":")).encode()).hexdigest()
        if digest != path.stem:
            raise ValueError("misbound line result")
        text = row["text"].strip()
        if (
            1 <= len(text) <= 48
            and text.isprintable()
            and all(ord(c) <= 65535 and c not in '{}\\%"<>' for c in text)
        ):
            dest[tuple(row["window"])] = text
    return dest
