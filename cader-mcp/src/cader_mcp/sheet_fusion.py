"""Fuse independently localized word boxes with optional private DeepSeek evidence."""

import argparse
import html
import json
import re
from collections import defaultdict
from pathlib import Path

TAG = re.compile(r"<\|ref\|>(\w+)<\|/ref\|>\s*<\|box\|>(\[[\d\s,\[\]]+\])<\|/box\|>")


def regions(page):
    """Reproject normalized rich-layout boxes, never treating a table as a text line."""
    x, y, w, h, turn = page["window"]
    if turn not in (0, 90, 270) or min(w, h) <= 0:
        return
    raw = page["text"].replace("｜", "|")
    tags = list(TAG.finditer(raw))
    for i, tag in enumerate(tags):
        if tag[1] not in {
            "table",
            "text",
            "title",
            "header",
            "aside_text",
            "table_caption",
            "image_caption",
        }:
            continue
        body = raw[tag.end() : tags[i + 1].start() if i + 1 < len(tags) else None]
        try:
            boxes = json.loads(tag[2])
        except (ValueError, RecursionError):
            continue
        if (
            not isinstance(boxes, list)
            or len(boxes) != 1
            or not isinstance(boxes[0], list)
            or len(boxes[0]) != 4
        ):
            continue
        if not all(type(n) is int for n in boxes[0]):
            continue
        a, b, c, d = boxes[0]
        if not (0 <= a < c <= 1000 and 0 <= b < d <= 1000):
            continue
        if turn == 90:
            a, b, c, d = b, 1000 - c, d, 1000 - a
        elif turn == 270:
            a, b, c, d = 1000 - d, a, 1000 - b, c
        box = (x + a * w / 1000, y + b * h / 1000, x + c * w / 1000, y + d * h / 1000)
        tokens = {html.unescape(t.strip()) for t in re.split(r"<[^>]*>|\n", body) if t.strip()}
        yield box, turn, tokens


def merge(prior, local, pages=()):
    if prior["source"] != local["source"]:
        raise ValueError("different OCR input")
    evidence = [
        region for p in pages if p["source"] == prior["source"]["sha256"] for region in regions(p)
    ]
    labels = []
    for word in local["words"]:
        x, y, r, b = word["box"]
        value = word["text"]
        confirmed = any(
            angle == word["angle"]
            and left <= (x + r) / 2 < u
            and t <= (y + b) / 2 < v
            and value in tokens
            for (left, t, u, v), angle, tokens in evidence
        )
        labels.append(
            dict(
                text=value,
                score=word["score"],
                confirmed=confirmed,
                angle=word["angle"],
                quad=[[x, y], [r - 1, y], [r - 1, b - 1], [x, b - 1]],
            )
        )
    return dict(prior, local=labels)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("prior", "local", "cloud", "out"):
        parser.add_argument("--" + name, type=Path, required=name != "cloud")
    args = parser.parse_args()
    pages = defaultdict(list)
    if args.cloud:
        for f in args.cloud.glob("*.json"):
            p = json.loads(f.read_bytes())
            pages[p["source"]].append(p)
    args.out.mkdir(exist_ok=False)
    for file in sorted(args.local.glob("B*.json")):
        prior = json.loads((args.prior / file.name).read_bytes())
        row = merge(prior, json.loads(file.read_bytes()), pages[prior["source"]["sha256"]])
        (args.out / file.name).write_text(json.dumps(row), encoding="utf8")
        print(file.stem, len(row["local"]), sum(t["confirmed"] for t in row["local"]))


if __name__ == "__main__":
    main()
