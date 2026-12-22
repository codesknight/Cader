"""Local P1 holdout builder. The public input manifest never includes answers."""

import argparse
import hashlib
import json
import logging
import re
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path

import ezdxf
import numpy as np
from PIL import Image, ImageOps

from cader_mcp.corpus_audit import digest, save_line

QUOTAS = {"text": 13, "wiring": 13, "symbols": 12, "mixed": 12}


def checked(root, row, kind):
    [name] = row["paths"][kind]
    path = (root / name).resolve(strict=True)
    if not path.is_relative_to(root):
        raise ValueError("path outside dataset")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != row[kind + "_sha256"]:
        raise ValueError(f"changed {kind} input")
    return data


def vector(values):
    a = np.sqrt(values.astype(float)).ravel()
    a -= a.mean()
    return a / max(np.linalg.norm(a), 1e-9)


def raster(data):
    with Image.open(BytesIO(data)) as image:
        gray = image.convert("L")
        if gray.getpixel((0, 0)) > 127:
            gray = ImageOps.invert(gray)
        return gray


def profile(root, row):
    image = raster(checked(root, row, "png"))
    thumb = image.reduce(8).resize((48, 48), Image.Resampling.BOX)
    del image
    entities = json.loads(checked(root, row, "json"))["entities"]
    points = []
    blocks = Counter()
    for item in entities:
        kind = item["type"]
        if kind == "INSERT":
            blocks[item["block_name"]] += 1
        if kind == "LINE":
            points.extend((item["start"][:2], item["end"][:2]))
        elif kind == "LWPOLYLINE":
            points.extend(p[:2] for p in item["points"])
        elif "position" in item:
            points.append(item["position"][:2])
    grid = np.zeros((48, 48))
    if points:
        xy = np.asarray(points, dtype=float)
        grid = np.histogram2d(*xy.T, bins=48)[0]
    return vector(np.asarray(thumb)), vector(grid), max(blocks.values(), default=0)


def fingerprints(root, rows, index, output):
    output.mkdir(parents=True, exist_ok=False)
    with ThreadPoolExecutor(max_workers=3) as pool:
        features = []
        for result in pool.map(lambda r: profile(root, r), rows):
            features.append(result)
            if len(features) % 100 == 0:
                print("profiled", len(features), flush=True)
    images, geometry, repetitions = zip(*features, strict=True)
    np.savez(
        output / "features.npz",
        index=digest(index),
        images=images,
        geometry=geometry,
        repetitions=repetitions,
    )


def families(rows, images, geometry, aliases=()):
    parent = list(range(len(rows)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    by_group = {r["group"]: i for i, r in enumerate(rows)}
    seen = {}
    for row in [*rows, *aliases]:
        if row["group"] not in by_group:
            continue
        i = by_group[row["group"]]
        keys = {str(Path(p).parent).casefold() for p in row.get("originals", [])}
        stem = Path(row["key"]).name
        prefix = re.sub(r"[\W\d_]+", "", stem)
        if len(prefix) >= 6:
            keys.add("series:" + prefix)
        for key in sorted(keys):
            parent[find(i)] = find(seen.setdefault(key, i))
    for matrix, cutoff in ((images, 0.93), (geometry, 0.96)):
        for i, j in zip(*np.where(np.triu(matrix @ matrix.T, 1) >= cutoff), strict=True):
            parent[find(int(i))] = find(int(j))
    return [find(i) for i in range(len(rows))]


def priorities(row, repeat):
    t = Counter(row["types"])
    total = row["entity_count"]
    text = t["TEXT"]
    lines = t["LINE"] + t["LWPOLYLINE"]
    if not 250 <= total <= 9000 or text < 12 or lines < 75:
        return {}
    result = {}
    if text >= 120 and text >= 0.16 * total:
        result["text"] = text**0.5 * text / total
    if lines >= 300 and re.search("接线|原理|回路|控制|系统图", row["key"]):
        result["wiring"] = lines**0.5 * (1 + min(100, t["INSERT"] + t["CIRCLE"]) / 100)
    if repeat >= 6:
        result["symbols"] = repeat
    if text >= 45 and lines >= 200 and t["INSERT"] >= 5 and len(t) >= 6:
        result["mixed"] = len(t) * min(text, lines, t["INSERT"] * 3) ** 0.5
    return result


def projected(xy, transform):
    scale, ox, oy = transform
    return np.asarray(xy) * [scale, -scale] + [ox, oy]


def align(segments, image):
    """Try frame fits and measure interior stroke support on disjoint segments."""
    segments = np.asarray(segments, float)
    if len(segments) < 80 or not image.getbbox():
        raise ValueError("no_frame")
    bounds = np.array(image.getbbox(), float).reshape(2, 2)
    low = segments.min(axis=(0, 1))
    high = segments.max(axis=(0, 1))
    if not np.all(high > low):
        raise ValueError("degenerate_frame")
    ratios = (bounds[1] - bounds[0] - 1) / (high - low)
    mid = (high + low) / 2
    center = bounds.mean(axis=0) - 0.5
    ink = np.asarray(image)
    h, w = ink.shape
    fractions = np.linspace(0.12, 0.88, 7)
    samples = segments[:, :1] + fractions[None, :, None] * np.diff(segments, axis=1)
    lengths = np.linalg.norm(segments[:, 0] - segments[:, 1], axis=1)
    eligible = np.flatnonzero(lengths * min(ratios) >= 15)
    if len(eligible) < 60:
        raise ValueError("few_segments")
    train = samples[eligible[::2][:300]]

    def hits(points, transform):
        xy = np.rint(projected(points, transform)).astype(np.int64)
        x, y = xy[..., 0], xy[..., 1]
        valid = (x >= 0) & (y >= 0) & (x < w) & (y < h)
        found = np.zeros_like(valid)
        for offset in range(-3, 4):
            found |= ink[y.clip(0, h - 1), (x + offset).clip(0, w - 1)] > 100
            found |= ink[(y + offset).clip(0, h - 1), x.clip(0, w - 1)] > 100
        return found & valid

    def frame(scale):
        return [float(scale), *map(float, center - mid * [scale, -scale])]

    options = [frame(k * ratio) for ratio in ratios for k in (1, 1.0005, 0.9995, 1.001)]
    transform = max(options, key=lambda option: hits(train, option).mean())
    held = hits(samples[eligible[1::2]], transform)
    if held.mean() < 0.90:
        raise ValueError("registration")
    supported = eligible[hits(samples[eligible], transform).all(axis=1)]
    return transform, float(held.mean()), held.size, supported


def pieces(entity):
    if entity.dxftype() == "LINE":
        return [[list(entity.dxf.start)[:2], list(entity.dxf.end)[:2]]]
    if entity.dxftype() in {"LWPOLYLINE", "POLYLINE"}:
        return [p for e in entity.virtual_entities() if e.dxftype() == "LINE" for p in pieces(e)]
    return []


def reference(doc, row, png, category):
    from ezdxf.disassemble import recursive_decompose

    model = doc.modelspace()
    if Counter(e.dxftype() for e in model) != Counter(row["types"]):
        raise ValueError("type_mismatch")
    if any(len(layout) for layout in doc.layouts if layout.name != "Model"):
        raise ValueError("paper_space")
    if any(b.block.is_xref for b in doc.blocks):
        raise ValueError("external_reference")
    layers = {layer.dxf.name for layer in doc.layers if layer.is_on() and not layer.is_frozen()}
    visible = [e for e in model if e.dxf.layer in layers and not e.dxf.get("invisible", 0)]
    segments = []
    instances = defaultdict(list)
    texts = []
    fonts = set()
    for e in visible:
        if e.dxftype() == "INSERT":
            if not e.block() or e.mcount != 1:
                raise ValueError("unresolved_block")
            start = len(segments)
            for part in recursive_decompose([e]):
                if part.dxf.layer in layers:
                    segments.extend(pieces(part))
            if len(segments) - start >= 2:
                instances[e.dxf.name].append((start, len(segments)))
        elif e.dxftype() == "TEXT" and e.dxf.text.strip():
            alignment, anchor, _ = e.get_placement()
            fonts.add(doc.styles.get(e.dxf.style).dxf.font)
            texts.append(
                {
                    "value": e.dxf.text,
                    "anchor": list(anchor)[:2],
                    "height": e.dxf.height,
                    "rotation": e.dxf.rotation,
                    "alignment": alignment.name,
                }
            )
        else:
            segments.extend(pieces(e))
    image = raster(png)
    transform, coverage, n, keep = align(segments, image)
    selected = {int(k): i for i, k in enumerate(keep)}
    supported = [segments[k] for k in keep]
    groups = []
    for spans in instances.values():
        members = []
        for start, end in spans:
            indexes = [selected[k] for k in range(start, end) if k in selected]
            if len(indexes) >= 2:
                members.append(indexes)
        if len(members) >= 2:
            groups.append(members)
    labels = []
    for item in texts:
        x, y = projected(item["anchor"], transform)
        height = transform[0] * item["height"]
        if 0 <= x < image.width and 0 <= y < image.height and height >= 10:
            labels.append(item)
    if len(labels) < 10 or len(supported) < 60:
        raise ValueError("insufficient_reference")
    if category == "symbols" and max(map(len, groups), default=0) < 6:
        raise ValueError("few_repetitions")
    if category == "text" and len(labels) < 120:
        raise ValueError("few_labels")
    if category == "wiring":
        if len(supported) < 300:
            raise ValueError("few_paths")
    return {
        "pixels": image.size,
        "transform": transform,
        "support": coverage,
        "probes": n,
        "segments": supported,
        "labels": labels,
        "symbol_groups": groups,
        "font_declarations": sorted(fonts),
        "model_types": row["types"],
    }


def load_rows(index):
    return [json.loads(s) for s in index.read_bytes().splitlines()]


def pool_for(index, cache):
    rows = load_rows(index)
    aliases = load_rows(index.with_name("duplicate.jsonl"))
    aliases.extend(load_rows(index.with_name("quarantine.jsonl")))
    with np.load(cache / "features.npz", allow_pickle=False) as data:
        if data["index"].item() != digest(index):
            raise ValueError("candidate manifest changed")
        groups = families(rows, data["images"], data["geometry"], aliases)
        ranks = [priorities(r, n) for r, n in zip(rows, data["repetitions"], strict=True)]
    return rows, groups, ranks, aliases


def inspect(root, row, category):
    checked(root, row, "dwg")
    png = checked(root, row, "png")
    checked(root, row, "dxf")
    entities = json.loads(checked(root, row, "json"))["entities"]
    doc = ezdxf.readfile(root / row["paths"]["dxf"][0])
    if Counter(e.dxf.text for e in doc.modelspace().query("TEXT")) != Counter(
        item["content"] for item in entities if item["type"] == "TEXT"
    ):
        raise ValueError("text_mismatch")
    answer = reference(doc, row, png, category)
    if category == "mixed" and len(answer["labels"]) < 45:
        raise ValueError("few_labels")
    if category == "wiring":
        ends = Counter(tuple(pt) for segment in answer["segments"] for pt in segment)
        if sum(n >= 2 for n in ends.values()) < 50:
            raise ValueError("few_shared_points")
    return answer, png


def select(root, index, cache, output):
    rows, groups, ranks, aliases = pool_for(index, cache)
    print("families", len(set(groups)), flush=True)
    output.mkdir(parents=True, exist_ok=False)
    inputs = output / "inputs"
    truth = output / "reference"
    inputs.mkdir()
    truth.mkdir()
    used = set()
    cases = []
    failures = Counter()
    order = ["symbols", "mixed", "wiring", "text"]
    for turn in range(max(QUOTAS.values())):
        for category in order:
            if turn >= QUOTAS[category]:
                continue
            preferred = ("_p1", "_p2", "_p3", "_p3")[turn % 4]
            eligible = [
                i for i, rank in enumerate(ranks) if category in rank and groups[i] not in used
            ]
            eligible.sort(
                key=lambda i: (
                    not rows[i]["key"].startswith(preferred),
                    -ranks[i][category],
                    rows[i]["key"],
                )
            )
            for i in eligible:
                row = rows[i]
                try:
                    answer, png = inspect(root, row, category)
                except (ValueError, ezdxf.DXFError, ZeroDivisionError) as error:
                    reason = str(error) if re.fullmatch("[a-z_]{1,40}", str(error)) else "parse"
                    failures[reason] += 1
                    del ranks[i][category]
                    continue
                used.add(groups[i])
                case = "B" + row["png_sha256"][:12]
                (inputs / f"{case}.png").write_bytes(png)
                target = truth / f"{case}.json"
                target.write_text(
                    json.dumps(answer, ensure_ascii=False, allow_nan=False), encoding="utf-8"
                )
                cases.append(
                    {
                        "id": case,
                        "category": category,
                        "family": groups[i],
                        "row": row,
                        "answer_sha256": digest(target),
                        "support": answer["support"],
                        "segments": len(answer["segments"]),
                        "labels": len(answer["labels"]),
                        "repeat": max(map(len, answer["symbol_groups"]), default=0),
                    }
                )
                print(
                    len(cases), category, round(answer["support"], 4), failures.total(), flush=True
                )
                break
            else:
                raise RuntimeError(f"insufficient eligible {category} drawings: {failures}")

    with (
        (output / "cases.jsonl").open("x", encoding="utf-8") as private,
        (inputs / "manifest.jsonl").open("x", encoding="utf-8") as public,
    ):
        for c in sorted(cases, key=lambda v: v["id"]):
            save_line(private, c)
            save_line(public, {"id": c["id"], "sha256": c["row"]["png_sha256"]})
    excluded = {r["group"] for r, g in zip(rows, groups, strict=True) if g in used}
    with (output / "holdout.jsonl").open("x", encoding="utf-8") as stream:
        for r in rows + aliases:
            if r["group"] in excluded:
                save_line(
                    stream,
                    {
                        "key": r["key"],
                        "originals": r.get("originals", []),
                        "hashes": {k: v for k, v in r.items() if k.endswith("sha256")},
                    },
                )
    report = {
        "index_sha256": digest(index),
        "cases_sha256": digest(output / "cases.jsonl"),
        "family_count": len(set(groups)),
        "excluded_candidates": len(excluded),
        "categories": Counter(c["category"] for c in cases),
        "tiers": Counter(c["row"]["key"][1:3] for c in cases),
        "probes_min_support": min(c["support"] for c in cases),
        "labels": sum(c["labels"] for c in cases),
        "segments": sum(c["segments"] for c in cases),
        "rejected_attempts": failures,
        "excluded_rows": len(load_rows(output / "holdout.jsonl")),
    }
    (output / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def verify(output):
    cases = load_rows(output / "cases.jsonl")
    inputs = output / "inputs"
    public = load_rows(inputs / "manifest.jsonl")
    report = json.loads((output / "summary.json").read_bytes())
    if (
        digest(output / "cases.jsonl") != report["cases_sha256"]
        or Counter(c["category"] for c in cases) != QUOTAS
        or len({c["family"] for c in cases}) != len(cases)
        or len({c["id"] for c in cases}) != len(cases)
        or {p.name for p in inputs.iterdir()}
        != {"manifest.jsonl", *(c["id"] + ".png" for c in cases)}
    ):
        raise ValueError("invalid benchmark membership")
    protected = {r["key"] for r in load_rows(output / "holdout.jsonl")}
    for c, item in zip(cases, public, strict=True):
        name = c["id"]
        if not re.fullmatch("B[0-9a-f]{12}", name):
            raise ValueError("invalid id")
        target = output / "reference" / f"{name}.json"
        checksum = digest(inputs / f"{name}.png")
        if (
            item != {"id": name, "sha256": checksum}
            or checksum != c["row"]["png_sha256"]
            or c["row"]["key"] not in protected
            or digest(target) != c["answer_sha256"]
        ):
            raise ValueError("changed benchmark artifact")
        ref = json.loads(target.read_bytes())
        if (
            ref["support"] < 0.90
            or ref["probes"] < 210
            or len(ref["labels"]) != c["labels"]
            or len(ref["segments"]) != c["segments"]
            or any(
                k < 0 or k >= c["segments"]
                for group in ref["symbol_groups"]
                for instance in group
                for k in instance
            )
        ):
            raise ValueError("invalid reference")
    return cases


def catalog(root, output, cases):
    from html import escape

    names = {
        "text": "文字密集图",
        "wiring": "复杂接线图",
        "symbols": "重复符号图",
        "mixed": "综合工程图",
    }
    title = "Cader · 电气图纸独立评测集"
    html = [
        f'<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>{title}</title>',
        "<style>body{font:16px system-ui;margin:40px;color:#183246}a{color:#006e74}"
        "td,th{padding:10px 12px;border-bottom:1px solid #ccc;text-align:left}"
        "table{border-collapse:collapse}p{max-width:62em;line-height:1.6}</style>",
        f"<h1>{title}</h1><p>50 张 · 管理员目录 · 仅供本机查阅</p>",
        "<p>评测时只向模型提供 inputs 中的 PNG。点击编号打开图片。"
        "表中的文字与线段均为参考子集，采样命中率仅衡量线条配准。"
        "原件链接依赖本机数据目录。</p>",
    ]
    for key, name in names.items():
        html.append(
            f"<h2>{name} · {QUOTAS[key]} 张</h2><table><tr><th>图片编号</th>"
            "<th>文字</th><th>线段</th><th>同块最多重复</th><th>采样命中率</th>"
            "<th>本机文件</th></tr>"
        )
        for c in cases:
            if c["category"] != key:
                continue
            case = c["id"]
            links = []
            for kind in ("dwg", "dxf", "json"):
                path = root / c["row"]["paths"][kind][0]
                links.append(f'<a href="{escape(path.as_uri())}">{kind.upper()}</a>')
            html.append(
                f'<tr><td><a href="inputs/{case}.png">{case}</a></td>'
                f"<td>{c['labels']}</td><td>{c['segments']}</td><td>{c['repeat']}</td>"
                f"<td>{c['support']:.1%}</td><td>{' · '.join(links)} · "
                f'<a href="reference/{case}.json">参考</a></td></tr>'
            )
        html.append("</table>")
    with (output / "index.html").open("x", encoding="utf-8") as stream:
        stream.write("\n".join(html) + "</html>")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="Local corpus directory")
    parser.add_argument("index", type=Path, help="P0 candidate.jsonl")
    args = parser.parse_args()
    from datetime import UTC, datetime

    logging.disable(logging.WARNING)
    root = args.root.resolve(strict=True)
    runs = Path(__file__).resolve().parents[3] / ".cader" / "runs"
    cache = runs / datetime.now(UTC).strftime("corpus-p1-%Y%m%dT%H%M%S%fZ")
    if cache.resolve().is_relative_to(root):
        raise ValueError("output must be outside corpus")
    output = cache / "benchmark"
    fingerprints(root, load_rows(args.index), args.index, cache)
    report = select(root, args.index, cache, output)
    catalog(root, output, verify(output))
    print(cache.name, report)


if __name__ == "__main__":
    main()
