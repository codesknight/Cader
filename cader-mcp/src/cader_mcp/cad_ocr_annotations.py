"""Export optional, pixel-exact sidecar labels without changing the frozen OCR corpus."""

import argparse
import base64
import json
from collections import Counter, defaultdict
from html import escape
from pathlib import Path
from zipfile import ZipFile

import cv2
import numpy as np

from .cad_ocr_dataset import SPLITS, digest, file_digest, write
from .cad_ocr_train import rows


def bounds(ink):
    """Half-open pixel coordinates, measured in the specified image."""
    x, y, w, h = cv2.boundingRect(np.ascontiguousarray(ink, dtype=np.uint8))
    if min(w, h) <= 0:
        raise ValueError("blank annotation")
    return [x, y, x + w, y + h]


def crop(ink, box):
    x, y, r, b = box
    return ink[y:b, x:r]


def glyph(row, mask, index, font, split):
    if font["split"] != split or row["tag"] != "font" or list(mask.shape) != row["shape"]:
        raise ValueError("invalid glyph source")
    box = bounds(mask)
    x, y, r, b = box
    return dict(
        char=row["value"],
        box=box,
        angle_deg=0,
        width_px=r - x,
        height_px=b - y,
        render_width_px=mask.shape[1],
        render_height_px=mask.shape[0],
        width_factor=row["width_scale"],
        font=font["name"],
        font_kind=font["kind"],
        font_sha256=row["source"],
        record=index,
        record_sha256=row["sha256"],
    )


def rotate_box(box, shape, turn):
    x, y, r, b = box
    h, w = shape
    for _ in range(turn):
        x, y, r, b = y, w - r, b, w - x
        h, w = w, h
    return [x, y, r, b]


def compose(group, turn):
    if len(group) < 2 or turn not in range(4):
        raise ValueError("invalid synthetic line")
    height = max(m.shape[0] for _, m in group)
    gap = max(2, height // 9)
    width = sum(m.shape[1] for _, m in group) + gap * (len(group) + 1)
    image = np.zeros((height + gap * 2, width), np.uint8)
    labels = []
    left = gap
    for item, mask in group:
        h, w = mask.shape
        top = gap + height - h
        image[top : top + h, left : left + w] = mask
        x, y, r, b = item["box"]
        box = rotate_box([left + x, top + y, left + r, top + b], image.shape, turn)
        labels.append(dict(item, box=box, angle_deg=90 * turn))
        left += w + gap
    return np.rot90(image, turn), labels


def p2_label(row, images, sample, index, font):
    """Only the clean panel has a certified text bounding box."""
    label = sample["label"]
    if (
        (row["source"], row["id"], row["sha256"])
        != (sample["source"], sample["id"], sample["sha256"])
        or (row["value"], row["raw_dxf"], row["handle"])
        != (label["value"].strip(), label["raw"], label["handle"])
        or round(label["rotation"] / 90) % 4 != row["turn"]
    ):
        raise ValueError("unbound P2 record")
    source, clean = (np.rot90(m, row["turn"]) for m in images[:2])
    x, y, r, b = sample["box"]
    if source.shape != (b - y, r - x) or clean.shape != source.shape:
        raise ValueError("wrong P2 crop dimensions")
    result = dict(
        kind="p2",
        record=index,
        record_sha256=row["sha256"],
        family=row["family"],
        source=row["source"],
        sample=row["id"],
        original=dict(
            evidence="registered_cad_only",
            crop=sample["box"],
            cad=label,
            transform=sample["transform"],
            registration=sample["support"],
        ),
        clean=dict(
            text=row["value"], angle_deg=90 * row["turn"], box=bounds(clean), font_sha256=font
        ),
    )
    return result, source, clean


def save(archive, name, ink):
    ok, buffer = cv2.imencode(".png", ink * 255)
    if not ok:
        raise ValueError("PNG encoding failed")
    raw = buffer.tobytes()
    archive.writestr(name, raw)
    return dict(png=name, png_sha256=digest(raw), size=[ink.shape[1], ink.shape[0]])


def emit(stream, record):
    stream.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")


def lines(groups):
    """Each distinct glyph contributes to at most one base sequence per split."""
    for key, pool in sorted(groups.items()):
        if len(pool) < 2:
            continue
        pool = sorted(pool, key=lambda item: digest((str(key) + item[0]["record_sha256"]).encode()))
        for start in range(0, len(pool), 6):
            if len(pool) - start == 1:
                break
            stop = start + (7 if len(pool) - start == 7 else 6)
            yield pool[start:stop]


def export_part(folder, split, output, plan, samples):
    destination = output / split
    destination.mkdir()
    totals = Counter()
    groups = defaultdict(list)
    archive = destination / "images.zip"
    index = destination / "labels.jsonl"
    with ZipFile(archive, "x") as images, index.open("x", encoding="utf8") as stream:
        for i, (row, panels) in enumerate(rows(folder, split)):
            if row["tag"] == "p2":
                sample = samples[row["id"]]
                if plan["family"][str(sample["family"])] != split:
                    raise ValueError("wrong source split")
                record, orig, clean = p2_label(row, panels, sample, i, plan["p2_render_font"])
                record["original"].update(save(images, f"original/{i}.png", orig))
                record["clean"].update(save(images, f"clean/{i}.png", clean))
                emit(stream, record)
                totals["p2"] += 1
                continue
            meta = glyph(row, panels[0], i, plan["fonts"][row["source"]], split)
            record = dict(kind="glyph", unique=row["unique"], **meta)
            record.update(save(images, f"glyph/{i}.png", panels[0]))
            emit(stream, record)
            totals["glyphs"] += 1
            if row["unique"]:
                groups[row["source"], panels[0].shape[0]].append((meta, panels[0]))
        for n, group in enumerate(lines(groups)):
            for turn in range(4):
                ink, chars = compose(group, turn)
                record = dict(
                    kind="line",
                    sequence=n,
                    angle_deg=turn * 90,
                    box=bounds(ink),
                    text="".join(c["char"] for c in chars),
                    chars=chars,
                )
                record.update(save(images, f"line/{n}-{turn}.png", ink))
                emit(stream, record)
                totals["lines"] += 1
                totals["character_boxes"] += len(chars)
    return dict(counts=totals, labels_sha256=file_digest(index), images_sha256=file_digest(archive))


def load_image(archive, record):
    raw = archive.read(record["png"])
    if digest(raw) != record["png_sha256"]:
        raise ValueError("PNG changed")
    decoded = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_GRAYSCALE)
    if decoded is None or list(decoded.shape[::-1]) != record["size"]:
        raise ValueError("wrong PNG dimensions")
    return decoded > 0


def restore_line(record, image, originals):
    """Recompose the entire PNG from the unrotated frozen single-character masks."""
    canvas = np.zeros_like(image)
    turn = record["angle_deg"] // 90
    if "".join(c["char"] for c in record["chars"]) != record["text"]:
        raise ValueError("wrong sequence")
    for char in record["chars"]:
        meta, mask = originals[char["record"]]
        if dict(char, box=meta["box"], angle_deg=0) != meta or char["angle_deg"] != turn * 90:
            raise ValueError("wrong glyph metadata")
        spot = crop(canvas, char["box"])
        expected = np.rot90(crop(mask, meta["box"]), turn)
        if spot.shape != expected.shape or spot.any():
            raise ValueError("invalid character box")
        spot[:] = expected
    if not np.array_equal(canvas, image) or bounds(canvas) != record["box"]:
        raise ValueError("line reconstruction mismatch")


def verify(folder, output):
    manifest = json.loads((output / "manifest.json").read_bytes())
    if file_digest(folder / "frozen.json") != manifest["frozen_sha256"]:
        raise ValueError("different frozen corpus")
    plan = json.loads((folder / "split.json").read_bytes())
    result = {}
    for split in SPLITS:
        part = output / split
        info = manifest["parts"][split]
        if (
            file_digest(part / "images.zip") != info["images_sha256"]
            or file_digest(part / "labels.jsonl") != info["labels_sha256"]
        ):
            raise ValueError("annotations changed")
        inputs = list(rows(folder, split))
        glyphs = {}
        checks = Counter()
        examples = defaultdict(list)
        with (
            ZipFile(part / "images.zip") as archive,
            (part / "labels.jsonl").open(encoding="utf8") as stream,
        ):
            for line, raw in enumerate(stream):
                record = json.loads(raw)
                kind = record["kind"]
                if kind == "line":
                    restore_line(record, load_image(archive, record), glyphs)
                    kind = f"line_{record['angle_deg']}"
                else:
                    row, panels = inputs[line]
                    if record["record"] != line or row["sha256"] != record["record_sha256"]:
                        raise ValueError("wrong frozen row")
                    if kind == "glyph":
                        mask = panels[0]
                        meta = glyph(row, mask, line, plan["fonts"][row["source"]], split)
                        if any(record[k] != v for k, v in meta.items()) or not np.array_equal(
                            mask, load_image(archive, record)
                        ):
                            raise ValueError("glyph differs")
                        if row["unique"]:
                            glyphs[line] = meta, mask
                    elif kind == "p2":
                        for field, img in zip(("original", "clean"), panels[:2], strict=True):
                            ink = load_image(archive, record[field])
                            if not np.array_equal(ink, np.rot90(img, row["turn"])):
                                raise ValueError("P2 panel differs")
                        if bounds(ink) != record["clean"]["box"] or "box" in record["original"]:
                            raise ValueError("incorrect P2 labels")
                    else:
                        raise ValueError("unknown annotation")
                checks[kind] += 1
                if len(examples[kind]) < 3:
                    examples[kind].append(line)
        if checks["p2"] + checks["glyph"] != len(inputs):
            raise ValueError("missing labels")
        result[split] = dict(verified=checks, examples=examples)
    return result


def illustration(archive, record):
    """Overlay rectangles on the actual PNG. Do not resample or rewrite the mask."""
    data = base64.b64encode(archive.read(record["png"])).decode("ascii")
    w, h = record["size"]
    marks = []
    for glyph in record.get("chars", [record]):
        if "box" in glyph:
            x, y, r, b = glyph["box"]
            marks.append(f'<rect x="{x}" y="{y}" width="{r - x}" height="{b - y}"/>')
    return (
        f'<svg viewBox="0 0 {w} {h}" width="{min(w * 4, 350)}" height="{min(h * 4, 280)}">'
        f'<image width="{w}" height="{h}" href="data:image/png;base64,{data}"/>'
        + "".join(marks)
        + "</svg>"
    )


def preview(output, audit):
    page = [
        """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1"><title>CAD 文字标注</title>
    <style>body{max-width:1200px;margin:auto;padding:24px;background:#f1f5f4;color:#123436;
    font:16px/1.6 system-ui}div{display:grid;gap:12px;
    grid-template-columns:repeat(auto-fit,minmax(min(350px,100%),1fr))}
    article{background:white;padding:16px;border-radius:10px}
    svg{display:block;margin:8px auto;max-width:100%}
    image{image-rendering:pixelated}
    rect{fill:none;stroke:#00e5b6;stroke-width:1.6;vector-effect:non-scaling-stroke}
    #hide:checked~div rect{display:none}a{color:#006752}
    pre{overflow:auto;max-height:340px}summary{cursor:pointer}
    </style><h1>CAD 文字标注抽样</h1>
    <p>每组每类展示前三份已还原核验的记录。青色框紧贴墨迹，坐标从左上角开始，
    以像素计，右边界和下边界不包含在内。角度为逆时针旋转度数。
    合成多字行按原有顺序阅读，四种旋转共用同一组字形。
    P2 上图仅为配准裁片，下图为净文字层。</p>
    <p><a href="manifest.json">文件清单与摘要</a>
    <a href="audit.json">全量还原核验及抽样行号</a></p>
    <input type="checkbox" id="hide"><label for="hide">隐藏标框</label>"""
    ]
    for split, name in zip(SPLITS, ("训练", "开发", "测试"), strict=True):
        examples = {v for group in audit[split]["examples"].values() for v in group}
        page.append(
            f'<h2>{name}组</h2><p><a href="{split}/labels.jsonl" download>标注 JSONL</a>　'
            f'<a href="{split}/images.zip" download>图像 ZIP</a></p><div>'
        )
        with (
            ZipFile(output / split / "images.zip") as archive,
            (output / split / "labels.jsonl").open(encoding="utf8") as stream,
        ):
            for i, line in enumerate(stream):
                if i not in examples:
                    continue
                row = json.loads(line)
                if row["kind"] == "p2":
                    title = "P2 原图与净文字层"
                    pic = illustration(archive, row["original"]) + illustration(
                        archive, row["clean"]
                    )
                else:
                    title = f"{row.get('char', row.get('text'))} · {row['angle_deg']}°"
                    pic = illustration(archive, row)
                label = escape(json.dumps(row, ensure_ascii=False, indent=2))
                page.append(
                    f"<article><b>{escape(title)}</b> · #{i}{pic}<details>"
                    f"<summary>查看标注</summary><pre>{label}</pre></details></article>"
                )
        page.append("</div>")
    (output / "index.html").write_text("".join(page) + "</html>", encoding="utf8")


def build(p2, folder, output):
    plan = json.loads((folder / "split.json").read_bytes())
    source = (p2 / "dataset/samples.jsonl").read_bytes()
    if digest(source) != plan["p2"]:
        raise ValueError("changed P2 source")
    samples = {x["id"]: x for x in map(json.loads, source.splitlines())}
    output.mkdir(parents=True, exist_ok=False)
    manifest = dict(
        frozen_sha256=file_digest(folder / "frozen.json"),
        p2_sha256=plan["p2"],
        boxes="xyxy, pixels, left/top inclusive, right/bottom exclusive",
        angles="degrees counterclockwise in displayed image",
        indices="zero-based, within split",
        parts={},
    )
    for split in SPLITS:
        info = export_part(folder, split, output, plan, samples)
        manifest["parts"][split] = info
        print(split, info["counts"], flush=True)
    write(output / "manifest.json", manifest)
    audit = verify(folder, output)
    write(output / "audit.json", audit)
    preview(output, audit)
    print({k: r["verified"] for k, r in audit.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("p2", "folder", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    build(args.p2, args.folder, args.output)
