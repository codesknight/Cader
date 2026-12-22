"""Publish the offline P2 review set to a new private folder, never to a service."""

import argparse
import json
import re
from collections import Counter, defaultdict
from hashlib import sha256
from html import escape
from pathlib import Path

import ezdxf
from PIL import Image, ImageChops

from cader_mcp.corpus_benchmark import digest, load_rows, save_line
from cader_mcp.corpus_extract import prepare
from cader_mcp.corpus_layers import audited, build, relation
from cader_mcp.corpus_symbols import library, preview

PANELS = ("source", "text", "geometry", "mixed")
KINDS = {"overlap": "文字与线条重叠", "near": "间距 1–3 像素", "separate": "间距超过 3 像素"}


def split_strip(image, category):
    w, h = image.size
    if w % 4 or image.mode != "L":
        raise ValueError("strip format")
    tiles = [image.crop((i * w // 4, 0, (i + 1) * w // 4, h)) for i in range(4)]
    source, text, geometry, mixed = tiles
    if not all(im.getbbox() for im in tiles):
        raise ValueError("empty layer")
    if ImageChops.difference(ImageChops.lighter(text, geometry), mixed).getbbox():
        raise ValueError("invalid union")
    if relation(geometry, text) != category:
        raise ValueError("invalid contact")
    return tiles


def export_layers(folder, output, sheets):
    for name in PANELS:
        (output / name).mkdir()
    count = Counter()
    seen = set()
    with (output / "samples.jsonl").open("x", encoding="utf-8") as f:
        for sheet in sheets:
            for entry in sheet.get("samples", []):
                path = folder / "layers" / entry["file"]
                if not re.fullmatch(sheet["id"] + r"/[0-9]{3}\.png", entry["file"]) or (
                    not path.resolve().is_relative_to((folder / "layers").resolve())
                ):
                    raise ValueError("outside layers")
                if digest(path) != entry["sha256"]:
                    raise ValueError("changed strip")
                with Image.open(path) as im:
                    panels = split_strip(im, entry["relation"])
                # Deduplicate by synthetic inputs, regardless of the original crop.
                key = sha256(
                    str(panels[1].size).encode() + panels[1].tobytes() + panels[2].tobytes()
                ).hexdigest()[:24]
                if key in seen:
                    continue
                seen.add(key)
                for name, tile in zip(PANELS, panels, strict=True):
                    tile.save(output / name / (key + ".png"))
                save_line(
                    f,
                    {
                        **entry,
                        "id": key,
                        "source": sheet["id"],
                        "family": sheet["family"],
                        "transform": sheet["transform"],
                        "support": sheet["support"],
                    },
                )
                count[entry["relation"]] += 1
    return count


def export_symbols(folder, output, sheets, tags):
    shapes = {s["id"]: s for s in load_rows(folder / "symbols" / "shapes.jsonl")}
    if (
        not tags
        or not tags.keys() <= shapes.keys()
        or any(not re.fullmatch("[a-f0-9]{24}", key) for key in tags)
    ):
        raise ValueError("review IDs do not match prototypes")
    links = load_rows(folder / "symbols" / "instances.jsonl")
    supports = {s["id"]: dict(s.get("supported_blocks", [])) for s in sheets}
    selected = defaultdict(list)
    for link in links:
        if link["shape"] in tags:
            link["support"] = supports[link["source"]].get(link["block"]["handle"])
            selected[link["shape"]].append(link)
    result = []
    (output / "symbols").mkdir()
    with (output / "symbols.jsonl").open("x", encoding="utf-8") as f:
        for key, label in sorted(tags.items(), key=lambda x: (x[1], x[0])):
            shape = shapes[key]
            instances = selected[key]
            if not instances or len(instances) != shape["instances"]:
                raise ValueError("missing instances")
            result.append(
                {
                    **shape,
                    "category": label,
                    "registered": sum(i["support"] is not None for i in instances),
                    "examples": instances,
                }
            )
            save_line(f, result[-1])
            preview(shape["edges"], 168).save(output / "symbols" / (key + ".png"))
            doc = ezdxf.new("R2010", units=0)
            block = doc.blocks.new("P2_" + key)
            for a, b in shape["edges"]:
                block.add_line(a, b)
            doc.modelspace().add_blockref(block.name, (0, 0))
            doc.saveas(output / "symbols" / (key + ".dxf"))
    return result


def text_index(output, samples):
    rows = [
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>P2 · 文字索引</title>',
        "<style>body{margin:30px;color:#153146;font:16px system-ui}td{padding:9px;"
        "border-bottom:1px solid #ddd}img{filter:invert(1);max-width:55vw;max-height:125px}"
        "a{color:#00685e}code{white-space:pre}</style>",
        f'<a href="index.html">返回总览</a><h1>文字样本 · {len(samples)}</h1>',
        "<p>Ctrl + F 搜索文字。预览依次为原图、重绘文字、线条、混合图。"
        '标签仅对应合成图。<a href="ocr.jsonl">训练索引</a></p><table>',
    ]
    with (output / "ocr.jsonl").open("x", encoding="utf-8") as stream:
        for s in samples:
            key = s["id"]
            value = s["label"]["value"].strip()
            files = {name: f"{name}/{key}.png" for name in PANELS}
            save_line(
                stream,
                {
                    "id": key,
                    "family": s["family"],
                    "relation": s["relation"],
                    "rendered_value": value,
                    "raw_dxf": s["label"]["raw"],
                    "input": files["mixed"],
                    "text_mask": files["text"],
                    "geometry_mask": files["geometry"],
                    "reference_only": files["source"],
                },
            )
            rows.append(
                f"<tr><td><code>{escape(value)}</code><br>{KINDS[s['relation']]}</td>"
                f'<td><img loading="lazy" src="../layers/{escape(s["file"])}"></td><td>'
            )
            for name, link in zip(PANELS, ["原图", "文字", "线条", "混合"], strict=True):
                rows.append(f'<a href="{files[name]}">{link}</a> ')
            rows.append("</td></tr>")
    (output / "text.html").write_text("\n".join(rows) + "</table></html>", encoding="utf-8")


def catalog(output, symbols, counts):
    html = [
        """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<title>Cader · 电气符号与文字分层</title>
<style>
body{max-width:1180px;margin:40px auto;padding:0 22px;color:#203442;background:#f5f7f9;
font:16px/1.65 system-ui}a{color:#00685e}nav{display:flex;gap:16px;flex-wrap:wrap}
section{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:12px}
article,figure{padding:14px;background:white;border:1px solid #dde6ea;border-radius:8px;
margin:0 0 12px;text-align:center}article img{max-width:100%}figure img{max-width:100%;
filter:invert(1)}h2{margin-top:45px}small{color:#476375}
</style><h1>Cader · 电气符号与文字分层</h1>
<p>本地研究样本。符号按几何外形初分，未复核电气功能。
DXF 为归一化线段块，不能直接替代工程原件。</p>"""
    ]
    groups = defaultdict(list)
    for s in symbols:
        groups[s["category"]].append(s)
    html.append(
        f'<nav><a href="text.html">全部文字 · {sum(counts.values())}</a>'
        '<a href="#samples">分层预览</a>'
    )
    for i, label in enumerate(groups):
        html.append(f'<a href="#g{i}">{escape(label)} · {len(groups[label])}</a>')
    html.append(
        "</nav><p>图像支持数表示实例线条通过像素抽查。"
        '<a href="symbols.jsonl">符号及实例索引</a> · <a href="samples.jsonl">文字索引</a></p>'
    )
    for i, (label, items) in enumerate(groups.items()):
        html.append(f'<h2 id="g{i}">{escape(label)}</h2><section>')
        for s in sorted(items, key=lambda item: -item["registered"]):
            key = s["id"]
            html.append(
                f'<article><img loading="lazy" src="symbols/{key}.png" alt="{key}"><br>'
                f'<a href="symbols/{key}.dxf">{key[:8]} · DXF</a><br>'
                f"<small>实例 {s['instances']} · 图像支持 {s['registered']}</small></article>"
            )
        html.append("</section>")
    html.append(
        '<h2 id="samples">文字分层抽样</h2><p>从左至右为原图裁片、合成文字、邻近线条和合成混合图。'
        "分类仅指合成图。预览反色，数据中白色为前景。</p>"
    )
    samples = load_rows(output / "samples.jsonl")
    text_index(output, samples)
    for kind, title in KINDS.items():
        html.append(f"<h3>{title} · {counts[kind]} 份</h3>")
        rows = [s for s in samples if s["relation"] == kind]
        for s in rows[:: max(1, len(rows) // 10)][:10]:
            html.append(
                f'<figure><img loading="lazy" src="../layers/{s["file"]}"><figcaption>'
                f"{escape(s['label']['value'])} · "
            )
            for name, link in zip(PANELS, ["原图", "文字", "线条", "混合"], strict=True):
                html.append(f'<a href="{name}/{s["id"]}.png">{link}</a> ')
            html.append("</figcaption></figure>")
    (output / "index.html").write_text("\n".join(html) + "</html>", encoding="utf-8")


def verify_exports(folder, sources):
    """Reopen each DXF and PNG, comparing to the actual prototype and source strip."""
    output = folder / "dataset"
    symbols = load_rows(output / "symbols.jsonl")
    samples = load_rows(output / "samples.jsonl")
    if not symbols or not samples:
        raise ValueError("empty dataset")
    for item in symbols:
        if any(i["source"] not in sources for i in item["examples"]):
            raise ValueError("unexpected symbol source")
        doc = ezdxf.readfile(output / "symbols" / (item["id"] + ".dxf"))
        [insert] = doc.modelspace()
        lines = [[list(e.dxf.start)[:2], list(e.dxf.end)[:2]] for e in insert.virtual_entities()]
        if lines != item["edges"]:
            raise ValueError("symbol geometry mismatch")
    for item in samples:
        if sources.get(item["source"]) != item["family"]:
            raise ValueError("unexpected layer source")
        original = folder / "layers" / item["file"]
        if digest(original) != item["sha256"]:
            raise ValueError("changed source strip")
        with Image.open(original) as im:
            expected = split_strip(im, item["relation"])
        for name, panel in zip(PANELS, expected, strict=True):
            with Image.open(output / name / (item["id"] + ".png")) as saved:
                if saved.size != panel.size or saved.tobytes() != panel.tobytes():
                    raise ValueError("changed layer")
    return len(symbols), len(samples)


def publish(index, cache, folder, font, review):
    pool = audited(index, cache, folder)
    sheets = load_rows(folder / "layers" / "sheets.jsonl")
    if [(m["id"], m["family"]) for m, _ in pool] != [(s["id"], s["family"]) for s in sheets]:
        raise ValueError("sheet inventory changed")
    output = folder / "dataset"
    output.mkdir(exist_ok=False)
    tags = json.loads(review.read_bytes())
    symbols = export_symbols(folder, output, sheets, tags)
    counts = export_layers(folder, output, sheets)
    verify_exports(folder, {m["id"]: m["family"] for m, _ in pool})
    catalog(output, symbols, counts)
    summary = {
        "extraction": Counter(r["status"] for r in load_rows(folder / "inventory.jsonl")),
        "alignment": Counter(r["status"] for r in sheets),
        "symbol_categories": Counter(s["category"] for s in symbols),
        "symbol_instances": sum(s["instances"] for s in symbols),
        "supported_instances": sum(s["registered"] for s in symbols),
        "supported_shapes": sum(s["registered"] > 0 for s in symbols),
        "samples": counts,
        "font_sha256": digest(font),
        "review_sha256": digest(review),
        "before_dedup": sum(len(s.get("samples", [])) for s in sheets),
        "samples_sha256": digest(output / "samples.jsonl"),
        "symbols_sha256": digest(output / "symbols.jsonl"),
        "holdout_sha256": digest(cache / "benchmark" / "holdout.jsonl"),
    }
    (output / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "index", "cache", "folder", "font"):
        parser.add_argument(name, type=Path)
    parser.add_argument(
        "--review", type=Path, help="Publish reviewed shape IDs from an existing run"
    )
    args = parser.parse_args()
    runs = Path(__file__).resolve().parents[3] / ".cader" / "runs"
    if not args.folder.resolve().is_relative_to(runs.resolve()) or (
        args.folder.resolve().is_relative_to(args.root.resolve())
    ):
        parser.error("choose a private run directory outside the corpus")
    if args.review:
        print(publish(args.index, args.cache, args.folder, args.font, args.review))
    else:
        prepare(args.root, args.index, args.cache, args.folder)
        build(args.root, args.index, args.cache, args.folder, args.font)
        inventory = load_rows(args.folder / "inventory.jsonl")
        library(args.folder, inventory, [{"id": r["id"]} for r in inventory])
