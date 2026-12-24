"""Create a private, source-grouped CAD character corpus from the registered P2 strips."""

import argparse
import hashlib
import json
import string
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np

from .cad_ocr import valid_symbol
from .font_pack import current

SPLITS = ("train", "development", "test")
FONTS = {
    "train": (
        "simplex",
        "txt",
        "romans",
        "isocp",
        "gbenor",
        "gbeitc",
        "hztxt",
        "hzfs",
        "simhei.ttf",
        "simsun.ttc",
        "Arial.ttf",
        "fallback",
    ),
    "development": ("romand", "iso", "hztxtc"),
    "test": ("complex", "romanc", "hzdx", "tssdchn"),
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def file_digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write(path, obj):
    path.write_text(json.dumps(obj, sort_keys=True, indent=2), encoding="utf8")


def group_split(samples):
    """Balance the number of rows without examining the classes or the recognition results."""
    counts = Counter(s["family"] for s in samples)
    sources = {}
    for sample in samples:
        family = sample["family"]
        if sources.setdefault(sample["source"], family) != family:
            raise ValueError("source assigned to multiple families")
    totals = Counter()
    plan = {}
    for family in sorted(counts, key=lambda k: (-counts[k], digest(str(k).encode()))):
        part = min(
            zip(SPLITS, (70, 15, 15), strict=True), key=lambda pair: totals[pair[0]] / pair[1]
        )[0]
        plan[family] = part
        totals[part] += counts[family]
    if len(totals) != 3:
        raise ValueError("insufficient source groups")
    return plan


def categories(value):
    if value.isascii() and value.isdigit():
        return "digits"
    if value.isascii() and value.isalpha():
        return "letters"
    if all("\u4e00" <= c <= "\u9fff" for c in value):
        return "chinese"
    return "mixed"


def pack_mask(mask):
    return np.packbits(mask, axis=None).tobytes()


def unpack_mask(raw, shape):
    h, w = shape
    return np.unpackbits(np.frombuffer(raw, dtype=np.uint8), count=h * w).reshape(h, w)


def panels(raw):
    frame = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_GRAYSCALE)
    if frame is None or frame.shape[1] % 4 or frame.size > 4_000_000:
        raise ValueError("invalid P2 strip")
    source, text, line, mixed = np.hsplit((frame > 0).astype(np.uint8), 4)
    if not all(i.any() for i in (source, text, line)) or not np.array_equal(mixed, line | text):
        raise ValueError("inconsistent P2 masks")
    return source, text, line, mixed


def variants(mask):
    x, y, w, h = cv2.boundingRect(mask)
    if not w or not h:
        return
    for height, width_scale, threshold in (
        (40, 1.0, 96),
        (23, 0.8, 83),
        (15, 0.75, 75),
        (11, 0.85, 64),
    ):
        width = int(round(w * height * width_scale / h))
        if not 2 <= width <= 2 * height:
            continue
        img = cv2.resize(mask[y : y + h, x : x + w], (width, height), interpolation=cv2.INTER_AREA)
        # Line fonts can become sub-pixel thin at small sizes. Record the
        # actual threshold used rather than guessing at missing strokes.
        cutoff = min(threshold, max(1, round(0.55 * int(img.max()))))
        binary = (img >= cutoff).astype(np.uint8)
        if binary.any():
            yield binary, width_scale, cutoff


def signature(mask):
    return digest(str(mask.shape).encode() + pack_mask(mask))


def build(p2, out):
    pack = current()
    if not pack:
        raise ValueError("private CAD font pack is required")
    summary = json.loads((p2 / "dataset/summary.json").read_bytes())
    data = (p2 / "dataset/samples.jsonl").read_bytes()
    if digest(data) != summary["samples_sha256"]:
        raise ValueError("P2 source manifest changed")
    samples = list(map(json.loads, data.splitlines()))
    plan = group_split(samples)
    letters = set(string.ascii_letters + string.digits)
    for s in samples:
        if plan[s["family"]] == "train":
            letters.update(c for c in s["label"]["value"] if valid_symbol(c))
    selected = {}
    for part in SPLITS:
        for name in FONTS[part]:
            matches = [pack.fallback] if name == "fallback" else pack.matches(name)
            if len(matches) != 1 or matches[0] in selected:
                raise ValueError("absent, ambiguous or reused font object")
            selected[matches[0]] = dict(
                name=name, split=part, kind=pack.objects[matches[0]]["kind"]
            )
    out.mkdir(parents=True, exist_ok=False)
    write(
        out / "split.json",
        dict(
            family=plan,
            fonts=selected,
            p2=digest(data),
            p2_render_font=summary["font_sha256"],
            alphabet=sorted(letters),
        ),
    )
    seen = defaultdict(set)
    totals = {}
    for part in SPLITS:
        folder = out / part
        folder.mkdir()
        stats = Counter()
        with (
            (folder / "images.bin").open("xb") as images,
            (folder / "records.jsonl").open("x") as index,
        ):

            def append(raw, row, images=images, index=index):
                row.update(offset=images.tell(), size=len(raw), sha256=digest(raw))
                index.write(json.dumps(row, sort_keys=True) + "\n")
                images.write(raw)

            for sample in samples:
                if plan[sample["family"]] != part:
                    continue
                path = (p2 / "layers" / sample["file"]).resolve(strict=True)
                if not path.is_relative_to((p2 / "layers").resolve()):
                    raise ValueError("outside P2 source")
                raw = path.read_bytes()
                if digest(raw) != sample["sha256"]:
                    raise ValueError("P2 strip changed")
                source, clean, _, mixed = panels(raw)
                label = sample["label"]
                value = label["value"].strip()
                turn = round(label["rotation"] / 90) % 4
                flags = {}
                for kind, img in (("source", source), ("clean", clean), ("mixed", mixed)):
                    sig = signature(np.rot90(img, -turn))
                    flags[kind] = sig not in seen[kind]
                    seen[kind].add(sig)
                append(
                    raw,
                    dict(
                        tag="p2",
                        family=sample["family"],
                        source=sample["source"],
                        id=sample["id"],
                        value=value,
                        raw_dxf=label["raw"],
                        turn=turn,
                        relation=sample["relation"],
                        category=categories(value),
                        unique=flags,
                        registration=sample["support"],
                        handle=label["handle"],
                    ),
                )
                stats["p2"] += 1
            for sha, meta in selected.items():
                if meta["split"] != part:
                    continue
                for char in sorted(letters):
                    if meta["kind"] == "bigfont" and char.isascii():
                        continue
                    if meta["kind"] in ("unifont", "shapes") and not char.isascii():
                        continue
                    mask = pack.mask(sha, char)
                    if mask is None:
                        continue
                    for binary, width_scale, cutoff in variants(mask):
                        sig = signature(binary)
                        unique = sig not in seen["glyph"]
                        seen["glyph"].add(sig)
                        append(
                            pack_mask(binary),
                            dict(
                                tag="font",
                                source=sha,
                                category=categories(char),
                                value=char,
                                shape=binary.shape,
                                width_scale=width_scale,
                                threshold=cutoff,
                                unique=unique,
                            ),
                        )
                        stats["glyphs"] += 1
                        stats["distinct"] += int(unique)
        totals[part] = dict(
            counts=stats,
            rows=file_digest(folder / "records.jsonl"),
            images=file_digest(folder / "images.bin"),
        )
        print(part, stats, flush=True)
    write(out / "frozen.json", dict(plan=file_digest(out / "split.json"), parts=totals))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("p2", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    build(args.p2, args.output)
