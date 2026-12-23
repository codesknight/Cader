"""Read-only CAD font inventory. P1 declarations are for post-run coverage only."""

import argparse
import hashlib
import json
import os
import stat
from collections import Counter, defaultdict
from io import BytesIO
from pathlib import Path, PureWindowsPath

SUFFIXES = {".shx", ".ttf", ".ttc", ".otf"}
SAMPLE = "QFKMABC0123456789"
CJK_SAMPLE = "电气回路"
MAX_SHX = 256 * 1024


def direct(path):
    attrs = getattr(path.lstat(), "st_file_attributes", 0)
    return not path.is_symlink() and not (attrs & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def inventory(directory):
    root = directory.resolve(strict=True)
    if not root.is_dir():
        raise NotADirectoryError(root)
    for base, dirs, files in os.walk(root):
        folder = Path(base)
        dirs[:] = sorted(d for d in dirs if direct(folder / d))
        for name in sorted(files):
            path = folder / name
            ext = path.suffix.lower()
            if ext not in SUFFIXES or not direct(path) or not path.is_file():
                continue
            with path.open("rb") as stream:
                header = stream.read(32)
                stream.seek(0)
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            kind = ext[1:]
            if ext == ".shx":
                kind = next(
                    (
                        k
                        for k in ("shapes", "unifont", "bigfont")
                        if header.startswith(b"AutoCAD-86 " + k.encode() + b" ")
                    ),
                    "unknown_shx",
                )
            yield dict(
                path=path.relative_to(root).as_posix(),
                name=name.casefold(),
                ext=ext,
                size=path.stat().st_size,
                sha256=digest,
                kind=kind,
            )


def summary(rows):
    return dict(
        files=len(rows),
        names=len({r["name"] for r in rows}),
        distinct=len({r["sha256"] for r in rows}),
        types=Counter(r["kind"] for r in rows),
        bytes=sum(r["size"] for r in rows),
    )


def compare(library, installed):
    known = defaultdict(set)
    for row in installed:
        known[row["name"]].add(row["sha256"])
    installed_hashes = {row["sha256"] for row in installed}
    return dict(
        library=summary(library),
        installed=summary(installed),
        extra_distinct=len({r["sha256"] for r in library} - installed_hashes),
        overlaps=Counter(
            "same_bytes" if r["sha256"] in known[r["name"]] else "different_bytes"
            for r in library
            if r["name"] in known
        ),
    )


def declaration_coverage(groups, library, installed):
    """Count a declaration only once per sheet. Bare names are SHX hints, not proven mappings."""

    def names(rows):
        return {r["name"] for r in rows}

    a, b = names(library), names(installed)
    report = Counter()
    for group in groups:
        report["sheets"] += 1
        raw = {PureWindowsPath(s.strip()).name.casefold() for s in group if s.strip()}
        requested = {s if PureWindowsPath(s).suffix else s + ".shx" for s in raw}
        report["blank"] += int(any(not s.strip() for s in group))
        report["explicit"] += sum(bool(PureWindowsPath(s).suffix) for s in raw)
        report["declared"] += len(requested)
        report["installed"] += len(requested & b)
        report["library"] += len(requested & a)
        report["extra"] += len((requested & a) - b)
        report["extra_sheets"] += int(bool((requested & a) - b))
        report["unresolved"] += len(requested - a - b)
        report["resolved_sheets"] += int(bool(requested) and not requested - a - b)
    return report


def stroke_mask(cache, value):
    import cv2
    import numpy as np

    strokes = []
    for glyph in cache.get_text_glyph_paths(value, 100):
        for path in glyph.sub_paths():
            pts = np.asarray([(v.x, -v.y) for v in path.flattening(0.5)])
            if len(pts) > 1:
                if not np.isfinite(pts).all() or np.max(np.abs(pts)) > 12000:
                    return
                strokes.append(np.rint(pts).astype(np.int32))
    if strokes:
        x, y, w, h = cv2.boundingRect(np.vstack(strokes))
        if w * h > 2_000_000 or not (20 <= h <= 300):
            return
        mask = np.zeros((h + 6, w + 6), np.uint8)
        for path in strokes:
            cv2.polylines(mask, [path - [x - 3, y - 3]], False, 255, 6)
        return mask


def renderer(data, kind):
    """Only render explicit glyphs. Do not substitute missing characters."""
    import cv2
    import numpy as np

    if kind in ("unifont", "shapes"):
        from ezdxf.fonts import shapefile

        shape = shapefile.shx_load(data)
        if not shape.is_font or not shape.above:
            return
        cache = shapefile.GlyphCache(shape)

        def render(text):
            if all(ord(c) in shape.shapes for c in text):
                return stroke_mask(cache, text)
    else:
        from fontTools.ttLib import TTFont
        from PIL import ImageFont

        with TTFont(BytesIO(data), fontNumber=0, lazy=True) as font:
            codes = set(font.getBestCmap() or {})
        face = ImageFont.truetype(BytesIO(data), 100)

        def render(text):
            if all(ord(c) in codes for c in text):
                raw = face.getmask(text, mode="L")
                if min(raw.size) > 0:
                    mask = np.asarray(raw, dtype=np.uint8).reshape(raw.size[::-1])
                    x, y, w, h = cv2.boundingRect(mask)
                    if w and h:
                        return mask[y : y + h, x : x + w]

    return render


def candidates(root, library, installed, limit=4):
    """Freeze a small reproducible shortlist independent of reference names and OCR readings."""
    import cv2

    seen = {r["sha256"] for r in installed}
    fingerprints = set()
    count = Counter()
    candidates = []
    for row in sorted(library, key=lambda r: r["sha256"]):
        digest = row["sha256"]
        key = "shx" if row["ext"] == ".shx" else "sfnt"
        if key == "sfnt" and count[key] == limit:
            key = "cjk"
        if digest in seen or count[key] >= limit:
            continue
        if key == "shx" and (row["kind"] not in ("unifont", "shapes") or row["size"] > MAX_SHX):
            continue
        if not 0 < row["size"] <= 32 * 1024 * 1024:
            continue
        seen.add(digest)
        path = (root / row["path"]).resolve(strict=True)
        if not path.is_relative_to(root.resolve()):
            raise ValueError("outside library")
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("font changed")
        try:
            render = renderer(data, row["kind"])
            sample = render(CJK_SAMPLE if key == "cjk" else SAMPLE) if render else None
            if sample is None:
                continue
            signature = cv2.resize(sample, (400, 40), interpolation=cv2.INTER_AREA).tobytes()
        except Exception:
            # Reject malformed/nonfont shapes without reaching CAD or the installed font set.
            count["parse_errors"] += 1
            continue
        if signature not in fingerprints:
            fingerprints.add(signature)
            count[key] += 1
            candidates.append((key, render))
        if count["sfnt"] == count["shx"] == count["cjk"] == limit:
            break
    return count, candidates


def fit_sample(inputs, drawings, candidates):
    """Compare predicted native labels in original pixels. Never read the answer key."""
    import cv2
    import numpy as np

    from .sheet_benchmark import load_sheet
    from .sheet_fonts import fit, similarity

    metrics = Counter()
    for item in map(json.loads, (inputs / "manifest.jsonl").read_bytes().splitlines()):
        name = item["id"]
        if name != "B" + item["sha256"][:12] or not name.isalnum():
            raise ValueError("invalid input")
        data = json.loads((drawings / (name + ".cad.json")).read_bytes())
        if data["source"] != item:
            raise ValueError("unbound drawing")
        ink = load_sheet(inputs, item)
        rows = [r for r in data["entities"] if r["type"] in ("TEXT", "MTEXT")]
        taken = Counter()
        for row, box in zip(rows, data["label_targets"], strict=True):
            text = row["value"]
            category = "ascii" if text.isascii() else "other"
            if taken[category] >= 8 or not (2 <= len(text) <= 16 and text.isalnum()):
                continue
            x, y, r, b = box
            glyph = np.rot90(ink[y:b, x:r], -(row.get("rotation", 0) // 90))
            h, w = glyph.shape
            if min(w, h) < 9 or max(w, h) > 800:
                continue
            ranked = fit(glyph, text)
            if not ranked:
                continue
            taken[category] += 1
            base = ranked[0]["score"]
            best = base
            winner = None
            for key, render in candidates:
                if key == "shx" and not text.isascii():
                    continue
                if key == "cjk" and text.isascii():
                    continue
                try:
                    mask = render(text)
                except Exception:
                    metrics["glyph_failures"] += 1
                    continue
                if mask is None or not 0.31 <= w * mask.shape[0] / (h * mask.shape[1]) <= 1.75:
                    continue
                trial = (cv2.resize(mask, (w, h), interpolation=cv2.INTER_AREA) > 100).astype(
                    np.uint8
                )
                if not 0.62 < trial.sum() / max(1, glyph.sum()) < 1.5:
                    continue
                score = similarity(glyph, trial)
                if score > best:
                    best, winner = score, key
            metrics["n"] += 1
            metrics[category] += 1
            metrics["base_sum"] += base
            metrics["best_sum"] += best
            if winner and best >= max(0.66, base + 0.045):
                metrics["gain_" + winner] += 1
                metrics["gain_" + category] += 1
        metrics["sheets"] += int(bool(taken))
    if metrics["n"]:
        for key in ("base", "best"):
            metrics[key + "_mean"] = metrics[key + "_sum"] / metrics["n"]
    return metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library", type=Path)
    parser.add_argument("--installed", action="append", default=[], type=Path)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--inputs", type=Path)
    parser.add_argument("--drawings", type=Path)
    args = parser.parse_args()
    if bool(args.inputs) != bool(args.drawings):
        parser.error("provide both --inputs and --drawings")
    library = list(inventory(args.library))
    installed = [row for folder in args.installed for row in inventory(folder)]
    report = compare(library, installed)
    if args.inputs:
        counts, fonts = candidates(args.library, library, installed)
        report["probes"] = counts
        report["fit"] = fit_sample(args.inputs, args.drawings, fonts)
    if args.reference:
        groups = [
            json.loads(p.read_bytes())["font_declarations"] for p in args.reference.glob("B*.json")
        ]
        if not groups:
            raise ValueError("no sheets")
        report["coverage"] = declaration_coverage(groups, library, installed)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
