"""Project native labels onto registered source PNGs. These are weak labels, not OCR answers."""

import argparse
import base64
import gzip
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np

from .corpus_audit import digest
from .corpus_benchmark import checked, projected
from .native_text_catalog import records
from .native_text_catalog_split import plan, rows
from .small_regions import character_boxes, score_rows, without_rules


def placement(box, angle, alignment):
    """Approximate an insertion point in page space, respecting rotation."""
    x, y, r, b = box
    centered = alignment in ("MIDDLE", "CENTER") or alignment.endswith("_CENTER")
    f = 0.5 if centered else (1.0 if alignment.endswith("RIGHT") else 0.0)
    v = (
        0.5
        if alignment == "MIDDLE" or alignment.startswith("MIDDLE_")
        else (1.0 if alignment.startswith("TOP_") else 0.0)
    )
    # Positive CAD turns are counterclockwise. On the page the origin is
    # top-left, so the left baseline travels to the right edge at 90 degrees.
    u, t = ((f, 1 - v), (1 - v, 1 - f), (1 - f, v), (v, f))[angle // 90]
    return x + u * (r - x), y + t * (b - y)


def _annotation(row, transform, factor):
    if (
        not row["eligible"]
        or row["split"] != "train"
        or row["type"] not in {"TEXT", "ATTRIB"}
        or row["scope"] != "model"
        or row["oblique"]
        or len(row["plain"]) > 28
    ):
        return None
    turn = round(row["rotation"] / 90) * 90
    if abs(turn - row["rotation"]) > 0.01:
        return None
    x, y = projected(row["anchor"][:2], transform) * factor
    h = row["height"] * transform[0] * factor
    if not 5 <= h <= 30:
        return None
    units = sum(1.15 if ord(c) > 255 else 0.79 for c in row["plain"])
    return dict(
        handle=row["handle"],
        height=h,
        width=h * units * row["width"],
        x=x,
        y=y,
        angle=turn % 360,
        alignment=row["alignment"],
    )


def _anchors(labels):
    grid = defaultdict(list)
    for rec in labels:
        grid[math.floor(rec["x"] / 32), math.floor(rec["y"] / 32)].append(rec)
    return grid


def association(region, grid):
    x, y, r, b = region["box"]
    turn = region["rotation"]
    height, length = (r - x, b - y) if turn else (b - y, r - x)
    nearby = False
    matches = []
    for i in range((x - 20) // 32, (r + 20) // 32 + 1):
        for j in range((y - 20) // 32, (b + 20) // 32 + 1):
            for label in grid.get((i, j), ()):
                nearby = True
                if label["angle"] % 180 != turn or not 0.6 <= height / label["height"] <= 1.6:
                    continue
                ratio = length / max(1.0, label["width"])
                if not 0.43 < ratio < 1.68:
                    continue
                at = placement(region["box"], label["angle"], label["alignment"])
                dist = math.dist(at, (label["x"], label["y"]))
                if dist > max(3.5, label["height"] * 0.35):
                    continue
                cost = dist / label["height"] + abs(math.log(ratio)) * 0.4
                matches.append((cost, label["handle"], label))
    if matches:
        matches.sort(key=lambda item: item[:2])
        if len(matches) == 1 or matches[1][0] - matches[0][0] > 0.22:
            return matches[0]
    return None if nearby else False


def _page(origin, row, sheet, native, dest):
    from .small_regions import upright

    transform = sheet["transform"]
    heights = [
        v["height"] * transform[0] for v in native.values() if v["type"] == "TEXT" and v["eligible"]
    ]
    if not heights:
        return Counter(no_text=1)
    factor = min(1.0, max(0.08, 13 / max(1.0, float(np.median(heights)))))
    labels = [t for v in native.values() if (t := _annotation(v, transform, factor))]
    data = checked(origin, row, "png")
    gray = cv2.imdecode(np.frombuffer(data, np.uint8), 0)
    if gray[0, 0] < 128:
        gray = 255 - gray
    if factor != 1:
        gray = cv2.resize(gray, None, fx=factor, fy=factor, interpolation=cv2.INTER_AREA)
    clean = without_rules((gray < 224).astype("uint8"))
    grid = _anchors(labels)
    matches = {}
    negatives = []
    for region in score_rows(clean):
        pair = association(region, grid)
        if pair is False:
            negatives.append(region["features"])
        elif pair is not None:
            cost, handle, ref = pair
            if handle not in matches or cost < matches[handle][0]:
                matches[handle] = (cost, region, ref)
    if not matches:
        return Counter(no_match=1)
    key = sheet["id"]
    stats = Counter(pages=1, projectable=len(labels))
    used = set()
    with gzip.open(dest / (key + ".jsonl.gz"), "xb") as stream:
        for cost, region, ref in sorted(matches.values(), key=lambda row: row[0]):
            box = region["box"]
            if tuple(box) in used:
                continue
            used.add(tuple(box))
            record = native[ref["handle"]]
            turn = ref["angle"]
            chars, weak = character_boxes(clean, box, turn)
            crop = upright(gray, box, turn)
            ok, png = cv2.imencode(".png", crop)
            if not ok:
                raise ValueError("crop failed")
            entry = dict(
                source=key,
                png_sha256=row["png_sha256"],
                family=sheet["family"],
                native=record,
                transform=transform,
                scale=factor,
                pixel_anchor=[ref["x"], ref["y"]],
                box=box,
                rotation=turn,
                characters=chars,
                weak_cuts=weak,
                crop_png=base64.b64encode(png).decode("ascii"),
                support=sheet["support"],
                geometry_cost=cost,
                features=region["features"],
                weak=True,
            )
            stats["pairs"] += 1
            stats["reduced"] += int(factor < 1)
            stats["character_boxes"] += len(chars)
            stats["length_agrees"] += int(len(chars) == len(record["plain"]))
            stats["rotated"] += int(turn != 0)
            stream.write((json.dumps(entry, allow_nan=False) + "\n").encode())
        if negatives:
            rng = np.random.default_rng(323)
            ids = rng.permutation(len(negatives))[: min(len(negatives), len(used) * 3 + 16)]
            for idx in ids:
                stream.write(
                    (
                        json.dumps(dict(negative=negatives[idx], family=sheet["family"])) + "\n"
                    ).encode()
                )
            stats["background"] += len(ids)
    return stats


def generate(origin, p0, p1, p2, measurements, catalog, dest):
    cv2.setNumThreads(1)
    sources, expected = plan(p0, p1, p2, measurements)
    if rows(catalog / "plan.jsonl") != expected:
        raise ValueError("split mismatch")
    meta = {d["id"]: d for d in rows(catalog / "index.jsonl")}
    sheets = {d["id"]: d for d in rows(p2 / "layers/sheets.jsonl") if d["status"] == "registered"}
    dest.mkdir()
    count = Counter()
    for row, item in zip(sources, expected, strict=True):
        key = item["id"]
        if item["split"] != "train" or key not in sheets:
            continue
        if (
            not meta[key]["ok"]
            or meta[key]["split"] != "train"
            or sheets[key]["family"] != item["family"]
            or key != row["dxf_sha256"]
            or digest(catalog / "sheets" / (key + ".jsonl.gz")) != meta[key]["sha256"]
        ):
            raise ValueError("unverified catalog source")
        native = {t["handle"]: t for t in records(catalog, key) if t["eligible"]}
        count["registered"] += 1
        count.update(_page(origin, row, sheets[key], native, dest))
    (dest / "summary.json").write_text(json.dumps(count, indent=2))
    return count


def fit(features, target):
    """Regularized logistic regression, with equal total weights per class."""
    x = np.asarray(features, dtype=float)
    y = np.asarray(target, dtype=float)
    if set(y) != {0, 1} or not np.isfinite(x).all():
        raise ValueError("expected two classes")
    mean = x.mean(0)
    sd = np.maximum(x.std(0), 1e-4)
    x = np.column_stack((np.ones(len(y)), (x - mean) / sd))
    weights = np.where(y, 0.5 / y.sum(), 0.5 / (len(y) - y.sum()))
    w = np.zeros(x.shape[1])
    ridge = np.eye(len(w)) * 0.01
    for _ in range(16):
        p = 1 / (1 + np.exp(-np.clip(x @ w, -30, 30)))
        delta = np.linalg.solve(
            (x.T * (p * (1 - p) * weights)) @ x + ridge, x.T @ (weights * (p - y)) + ridge @ w
        )
        w -= delta
        if np.linalg.norm(delta) < 1.0e-7:
            break
    return dict(mean=mean.tolist(), sd=sd.tolist(), weight=w.tolist())


def scores(features, model):
    x = np.asarray(features)
    z = (x - model["mean"]) / model["sd"]
    return 1 / (1 + np.exp(-np.clip(z @ model["weight"][1:] + model["weight"][0], -30, 30)))


def train(folder):
    features, target, families = [], [], []
    for path in sorted(folder.glob("*.jsonl.gz")):
        with gzip.open(path, "rb") as stream:
            for row in map(json.loads, stream):
                positive = "features" in row
                if positive and (
                    row["native"]["split"] != "train" or not row["native"]["eligible"]
                ):
                    raise ValueError("invalid training member")
                features.append(row["features"] if positive else row["negative"])
                target.append(int(positive))
                families.append(row["family"])
    x, y, groups = map(np.array, (features, target, families))
    cv = Counter(families=len(set(families)))
    for group in sorted(set(families)):
        test = groups == group
        if len(set(y[~test])) < 2:
            continue
        pred = scores(x[test], fit(x[~test], y[~test])) >= 0.5
        for a, b in zip(y[test], pred, strict=True):
            cv["tp" if a and b else "fp" if b else "fn" if a else "tn"] += 1
    model = fit(x, y)
    with (folder / "ranker.json").open("x") as f:
        json.dump(dict(model=model, cross_family=cv), f)
    return cv


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("origin", "p0", "p1", "p2", "measurements", "catalog", "dest"):
        cli.add_argument(key, type=Path)
    values = cli.parse_args()
    print(generate(**vars(values)))
    print(train(values.dest))
