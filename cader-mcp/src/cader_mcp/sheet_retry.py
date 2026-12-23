"""Select bounded, unassigned or conflicting lines for an independent reread."""

import argparse
import json
from pathlib import Path

from .sheet_decision import safe
from .sheet_lines import opinions
from .sheet_native import window_key


def retry_plan(source, labels, targets, size):
    w, h = size
    ranked = []
    for t in labels:
        if not safe(t["text"]) or not 0.8 <= t["score"] < 0.97:
            continue
        x, y, r, b, angle = window_key(t)
        if any(
            lft <= (x + r) / 2 <= right and top <= (y + b) / 2 <= bottom
            for lft, top, right, bottom in targets
        ):
            continue
        if min(x, y, w - r, h - b) < 6 or min(r - x, b - y) < 9 or max(r - x, b - y) > 660:
            continue
        priority = abs(t["score"] - 0.9) - 0.03 * any(ord(c) > 127 for c in t["text"])
        ranked.append((priority, [x - 5, y - 5, r - x + 11, b - y + 11, angle]))
    windows = []
    for _, win in sorted(ranked):
        if win not in windows:
            windows.append(win)
        if len(windows) == 3:
            break
    return dict(source=source, windows=windows)


def uncertain(source, cache, windows):
    if not cache or not windows:
        return []
    result = []
    for (x, y, w, h, angle), value in opinions(cache, source, windows=windows).items():
        if not safe(value):
            continue
        a, c = x + 5, y + 5
        r, b = x + w - 6, y + h - 6
        result.append(dict(quad=[[a, c], [r, c], [r, b], [a, b]], text=value, angle=angle))
    return result


def combine(prior, discovery, windows, cache=None):
    if discovery["source"] != prior["source"] or windows["source"] != prior["source"]:
        raise ValueError("unbound text evidence")
    second = uncertain(prior["source"], cache, windows["windows"])
    return dict(prior, discovery=discovery["local"], second=second)


if __name__ == "__main__":
    import struct

    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("inputs", "baseline", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--cache", type=Path)
    args = parser.parse_args()

    def load(path):
        return json.loads(path.read_bytes())

    if args.cache:
        folder = args.out / "ocr"
        folder.mkdir()
        for path in sorted((args.baseline / "ocr").glob("B*.json")):
            data = combine(
                load(path),
                load(args.out / "discovery" / path.name),
                load(args.out / "windows" / path.name),
                args.cache,
            )
            (folder / path.name).write_text(json.dumps(data))
    else:
        folder = args.out / "windows"
        folder.mkdir()
        plan = []
        for path in sorted((args.baseline / "ocr").glob("B*.json")):
            prior = load(path)
            cad = load(args.baseline / "final" / (path.stem + ".cad.json"))
            image = args.inputs / (path.stem + ".png")
            raw = image.read_bytes()
            import hashlib

            if (
                cad["source"] != prior["source"]
                or hashlib.sha256(raw).hexdigest() != prior["source"]["sha256"]
            ):
                raise ValueError("source changed")
            selected = retry_plan(
                prior["source"],
                prior["labels"] + prior["local"],
                cad["label_targets"],
                struct.unpack(">II", raw[16:24]),
            )
            selected["windows"] = selected["windows"][:1]
            (folder / path.name).write_text(json.dumps(selected))
            if selected["windows"]:
                plan.append(
                    dict(
                        path=image.relative_to(args.out.parent).as_posix(),
                        sha256=prior["source"]["sha256"],
                        windows=selected["windows"],
                    )
                )
        (args.out / "retry.json").write_text(json.dumps(plan))
        print(len(plan))
