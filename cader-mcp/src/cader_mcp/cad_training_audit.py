"""Offline verification and indexing of fixed, reopened AutoCAD practice sheets."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

from . import cad_training as source
from .sheet_live import verify_entities

FILES = {
    "proof.pdf",
    "proof.png",
    "readback.txt",
    "created.ids",
    "styles.txt",
    "bounds.txt",
    "report.json",
    "result.dwg",
}


def _font_evidence(native, data):
    from .font_delivery import check_native
    from .font_pack import current, direct

    styles = (native / "styles.txt").read_text(encoding="utf-8-sig").splitlines()
    if len(styles) != 4 * len(source.FONTS):
        raise ValueError("incomplete native font evidence")
    pdf = (native / "proof.pdf").read_bytes()
    pdf_faces = set(re.findall(rb"/BaseFont\s*/(?:[A-Z]{6}\+)?([A-Za-z0-9_-]+)", pdf))
    check_native(native, data["fonts"])
    names = {"CADER": b"SimHei", "CADER_SONG": b"SimSun", "CADER_ISO": b"ISOCP"}
    evidence = {}
    for i, (key, filename) in enumerate(source.FONTS.items()):
        style, font, big, found = styles[i * 4 : i * 4 + 4]
        expected_big = next(iter(data["fonts"])) if key == "CADER_HZ" else ""
        if (style, font.lower(), big.lower()) != (key, filename, expected_big):
            raise ValueError("reopened STYLE mismatch")
        actual = None
        if found:
            path = Path(found)
            if (
                not path.is_absolute()
                or not direct(path)
                or path.name.lower() != filename
                or path.stat().st_size > 64000000
            ):
                raise ValueError("untrusted resolved font")
            actual = source.digest(path)
            if actual != data["styles"][key]["sha256"]:
                # AutoCAD can resolve its bundled copy ahead of the Windows font directory.
                from fontTools.ttLib import TTFont

                pack = current()
                if (
                    key not in names
                    or path.resolve() != (source._installation() / "Fonts" / filename).resolve()
                    or not pack
                    or actual not in pack.matches(filename)
                ):
                    raise ValueError("resolved font mismatch")
                with TTFont(path, fontNumber=0) as font:
                    cmap = font.getBestCmap() or {}
                    chars = {
                        ord(ch)
                        for e in data["entities"]
                        if e.get("style") == key
                        for ch in e["value"]
                    }
                    if font["name"].getDebugName(6) != names[key].decode() or not chars.issubset(
                        cmap
                    ):
                        raise ValueError("resolved font lacks glyphs")
        elif filename.endswith(".shx"):
            raise ValueError("unresolved native SHX")
        if key in names and names[key] not in pdf_faces:
            raise ValueError("missing PDF font evidence")
        evidence[key] = dict(
            style=True,
            findfile=bool(found),
            pdf=key in names,
            bigfont=bool(big),
            resolved_sha256=actual,
        )
    return evidence


def _bounds(native, count):
    ids = (native / "created.ids").read_text().splitlines()
    lines = (native / "bounds.txt").read_text(encoding="utf-8-sig").splitlines()
    if len(ids) != count + 8 or len(set(ids)) != len(ids) or len(lines) != 5 * count:
        raise ValueError("incomplete native bounds")
    items = []
    for i in range(count):
        handle, *coordinates = lines[i * 5 : i * 5 + 5]
        box = list(map(float, coordinates))
        if handle != ids[i] or not re.fullmatch("[0-9A-F]+", handle) or not np.isfinite(box).all():
            raise ValueError("invalid native bounds")
        items.append((handle, box))
    return items


def inspect_batch(batch):
    """Require the untouched typed plan, receipts, DWG readback and two font checks."""
    folder = source._root(batch)
    native = folder / "native"
    receipts = json.loads((folder / "receipts.json").read_bytes())
    if receipts != {f: source.digest(native / f) for f in FILES}:
        raise ValueError("changed receipts")
    plan = folder / "synthetic.cad.json"
    data = source.plan(batch)
    source.bind(data)
    report = json.loads((native / "report.json").read_bytes())
    if (
        data != json.loads(plan.read_bytes())
        or not report["ok"]
        or report["verified_entities"] != len(data["entities"])
        or report["batch_sha256"] != source.digest(plan)
        or report["dwg_sha256"] != receipts["result.dwg"]
    ):
        raise ValueError("different drawing plan")
    verify_entities(native, data["entities"], layout=True)
    evidence = _font_evidence(native, data)
    bounds = _bounds(native, len(data["labels"]))
    img = cv2.imdecode(np.frombuffer((native / "proof.png").read_bytes(), np.uint8), 0)
    if img is None or list(img.shape[::-1]) != data["page"]:
        raise ValueError("wrong plot")
    return data, bounds, img, receipts, evidence


def register(ink):
    """Estimate only print-specific axis scales and offsets from four isolated crosses."""
    h, w = ink.shape
    marks = []
    for x in (30, w - 30):
        for y in (30, h - 30):
            j, i = np.where(ink[y - 24 : y + 24, x - 24 : x + 24])
            if not len(i) or min(np.ptp(i), np.ptp(j)) < 20 or max(np.ptp(i), np.ptp(j)) > 32:
                raise ValueError("invalid registration ink")
            marks.append(
                [
                    x,
                    y,
                    x - 24 + (int(i.min()) + int(i.max()) + 1) / 2,
                    y - 24 + (int(j.min()) + int(j.max()) + 1) / 2,
                ]
            )
    p = np.array(marks)
    scale = np.ptp(p[:, 2:], axis=0) / np.ptp(p[:, :2], axis=0)
    offset = np.mean(p[:, 2:] - p[:, :2] * scale, axis=0)
    residual = np.max(abs(p[:, :2] * scale + offset - p[:, 2:]))
    if np.max(abs(scale - 1)) > 0.002 or np.max(abs(offset)) > 8 or residual > 1.5:
        raise ValueError("invalid plot mapping")
    return scale, offset, float(residual)


def ink_box(ink, window):
    x, y, w, h = window
    ys, xs = np.where(ink[y : y + h, x : x + w])
    if not len(xs):
        return None, 0
    x0, y0 = x + int(xs.min()), y + int(ys.min())
    return [x0, y0, x + int(xs.max()) + 1 - x0, y + int(ys.max()) + 1 - y0], len(xs)


def native_edges(row, bounds, scale, offset):
    """Map native TEXTBOX from baseline-local CAD units to half-open proof pixels."""
    theta = math.radians(row["rotation"])
    c, s = math.cos(theta), math.sin(theta)
    left, bottom, right, top = bounds
    corners = np.array([[left, bottom], [left, top], [right, bottom], [right, top]])
    p = (corners @ np.array([[c, s], [-s, c]]) + row["at"]) * [1, -1] * scale + offset
    return np.r_[p.min(axis=0), p.max(axis=0)]


def split(batch, text):
    if batch == "pilot":
        return "public_demo"
    if len(text) == 1:
        return "train"
    # Keep every repetition of the same normalized string in the same partition.
    normalized = re.sub("[^A-Z0-9一-龥]", "", text.upper())
    value = hashlib.sha256(normalized.encode()).digest()
    return "validation" if value[0] % 5 == 0 else "train"


def classify(text):
    if len(text) == 1:
        return "han_char" if not text.isascii() else "id_char"
    if text.isascii():
        return "identifier"
    return "mixed" if any(c.isascii() for c in text) else "chinese"


def _sample(row, label, handle, bounds, image, ink, scale, offset, batch):
    text = row["value"]
    window = label["window"]
    uid = f"{batch}-{label['index']:04d}"
    box, pixels = ink_box(ink, window)
    record = dict(
        id=uid,
        batch=batch,
        handle=handle,
        text=text,
        category=classify(text),
        split=split(batch, text),
        **{k: row[k] for k in ("style", "rotation", "at", "height", "factor")},
        window=window,
        box=box,
        ink_pixels=pixels,
    )
    if not box or pixels < 6:
        return dict(record, reason="blank_or_sparse"), None
    x, y, w, h = box
    u, v, dx, dy = window
    edges = native_edges(row, bounds, scale, offset)
    error = float(np.max(abs(edges - [x, y, x + w, y + h])))
    record.update(textbox=edges.round(4).tolist(), max_edge_error=round(error, 4))
    if min(x - u, y - v, u + dx - x - w, v + dy - y - h) < 4:
        return dict(record, reason="touches_margin"), None
    if error > max(4.0, row["height"] * 0.12):
        return dict(record, reason="inconsistent_textbox"), None
    crop = image[y - 3 : y + h + 3, x - 3 : x + w + 3]
    # In a y-down image, a +90 degree native text is read from bottom to top.
    upright = np.rot90(crop, -row["rotation"] // 90)
    ok, buf = cv2.imencode(".png", upright)
    if not ok:
        raise ValueError("PNG failed")
    raw = buf.tobytes()
    record.update(
        crop=f"crops/{uid}.png",
        crop_box=[x - 3, y - 3, w + 6, h + 6],
        sha256=hashlib.sha256(raw).hexdigest(),
    )
    return record, raw


def extract(batch, *, verify=False):
    folder = source._root(batch)
    data, bounds, img, receipts, styles = inspect_batch(batch)
    mask = img < 224
    sx, offset, residual = register(mask)
    good = []
    bad = []
    crops = folder / "crops"
    if not verify:
        crops.mkdir(exist_ok=False)
    for row, label, (handle, box) in zip(
        data["entities"][:-8], data["labels"], bounds, strict=True
    ):
        record, raw = _sample(row, label, handle, box, img, mask, sx, offset, batch)
        if raw is None:
            bad.append(record)
            continue
        dest = folder / record["crop"]
        if verify:
            if source.digest(dest) != record["sha256"]:
                raise ValueError("changed crop")
        else:
            with dest.open("xb") as stream:
                stream.write(raw)
        good.append(record)
    if not good or len(list(crops.iterdir())) != len(good):
        raise ValueError("unexpected crops")
    manifests = {}
    for name, records in (("samples.jsonl", good), ("quarantine.jsonl", bad)):
        payload = b"".join(
            (json.dumps(r, ensure_ascii=False, allow_nan=False) + "\n").encode() for r in records
        )
        path = folder / name
        if verify:
            if path.read_bytes() != payload:
                raise ValueError("changed training manifest")
        else:
            with path.open("xb") as stream:
                stream.write(payload)
        manifests[name] = source.digest(path)
    summary = dict(
        batch=batch,
        page=data["page"],
        entities=len(data["entities"]),
        text=len(data["labels"]),
        samples=len(good),
        rejected=Counter(r["reason"] for r in bad),
        categories=Counter(r["category"] for r in good),
        partitions=Counter(r["split"] for r in good),
        styles=styles,
        counts=Counter(r["style"] for r in good),
        angles=Counter(str(r["rotation"]) for r in good),
        observed_scale=sx.tolist(),
        observed_shift=offset.tolist(),
        registration_residual=residual,
        largest_edge_error=max(r["max_edge_error"] for r in good),
        manifests=manifests,
        receipts=receipts,
        plan=source.digest(folder / "synthetic.cad.json"),
    )
    report = folder / "audit.json"
    if verify:
        if json.loads(report.read_bytes()) != summary:
            raise ValueError("changed audit")
    else:
        source.write_json(report, summary)
    return {
        k: summary[k]
        for k in ("batch", "samples", "rejected", "categories", "partitions", "largest_edge_error")
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", choices=(*source.BATCHES, "all"))
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    for batch in source.BATCHES if args.batch == "all" else (args.batch,):
        print(json.dumps(extract(batch, verify=args.verify)), flush=True)
