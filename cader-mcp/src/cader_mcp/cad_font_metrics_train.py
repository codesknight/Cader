"""Measure immutable AutoCAD probe receipts; separate model fitting and frozen evaluation."""

from __future__ import annotations

import argparse
import json
import math
import re
from collections import defaultdict

import cv2
import numpy as np

from .cad_font_metrics import FILE, category, current, predict, template
from .cad_font_probe import MODES, ROOT, SIZES, plan
from .cad_training import ROOT as OLD
from .cad_training import bind, digest
from .cad_training_audit import ink_box, register
from .font_delivery import check_native
from .sheet_live import verify_entities
from .sheet_series import manifest


def read(path):
    return json.loads(path.read_bytes())


def load(index, item):
    inputs = ROOT / "inputs"
    final = ROOT / "final"
    k = item["id"]
    path = final / (k + ".cad.json")
    payload = read(path)
    expected = plan(*SIZES[index])
    bind(expected)
    expected["source"] = item
    if payload != expected or digest(inputs / (k + ".png")) != item["sha256"]:
        raise ValueError("probe mismatch")
    native = final / "acceptance" / k / "native"
    report = read(native / "report.json")
    if not (
        report["ok"]
        and report["local_verified"]
        and not report["corrected"]
        and digest(path) == report["batch_sha256"]
        and digest(native / "result.dwg") == report["dwg_sha256"]
        and read(native.parent / "dispatch.json")
        == dict(source=item["sha256"], batch=digest(path), target="native")
    ):
        raise ValueError("unverified native print")
    check_native(native, payload["fonts"])
    verify_entities(native, payload["entities"], layout=True)
    pdf = (native / "proof.pdf").read_bytes()
    fonts = set(re.findall(rb"/BaseFont\s*/(?:[A-Z]{6}\+)?([A-Za-z0-9_-]+)", pdf))
    if not {b"SimHei", b"SimSun", b"ISOCP"} <= fonts:
        raise ValueError("missing font evidence")
    image = cv2.imdecode(np.frombuffer((native / "proof.png").read_bytes(), np.uint8), 0)
    if image is None or list(image.shape[::-1]) != payload["page"]:
        raise ValueError("invalid printed page")
    ink = image < 224
    scale, offset, residual = register(ink)
    if residual > 1.0:
        raise ValueError("ambiguous registration")
    records = []
    for i, window in enumerate(payload["windows"]):
        row = payload["entities"][i]
        box, pixels = ink_box(ink, window)
        if not box or pixels < 8:
            raise ValueError("blank probe")
        x, y, w, h = box
        a, c, u, v = window
        if min(x - a, y - c, a + u - x - w, c + v - y - h) < 4:
            raise ValueError("probe leaves window")
        dx, dy = (np.array([x + w / 2, y + h / 2]) - offset) / scale - np.array(row["at"]) * [1, -1]
        w, h = np.array([w, h]) / scale
        tag = row.get("align", "LEFT")
        if tag != MODES[i % 4]:
            raise ValueError("misordered probe")
        if tag == "LEFT":
            reference = dy
        records.append(
            dict(
                row=row,
                width=w,
                height=h,
                dx=dx,
                dy=dy,
                baseline=dy - reference,
                key=f"{row['style']}/{tag}/{category(row['value'])}",
                box=box,
                pixels=pixels,
                page=index,
            )
        )
    return (
        payload,
        records,
        dict(
            pdf=digest(native / "proof.pdf"),
            proof=digest(native / "proof.png"),
            dwg=report["dwg_sha256"],
            scale=scale.tolist(),
            offset=offset.tolist(),
            residual=residual,
        ),
    )


def coefficients(data):
    def regress(axis):
        pairs = []
        for sample in data:
            row = sample["row"]
            raw = template(row["style"], row["value"])
            if not raw:
                raise ValueError("missing geometry")
            scale = row["height"] * (row["factor"] if axis == 0 else 1)
            pairs.append(
                ([raw[axis] * scale, scale, 1.0], sample["width" if axis == 0 else "height"])
            )
        # Mild priors avoid unstable slopes on glyphs of nearly identical height.
        pairs.extend([([24.0, 0, 0], 24.0), ([0, 12.0, 0], 0), ([0, 0, 1.0], 0)])
        X, Y = zip(*pairs, strict=True)
        return np.linalg.lstsq(X, Y, rcond=None)[0].tolist()

    sx, bx, px = regress(0)
    sy, by, py = regress(1)
    delta = []
    for s in data:
        r = s["row"]
        mode = r.get("align", "LEFT")
        *_, y = template(r["style"], r["value"])
        size = r["height"]
        dx = (s["dx"] - (s["width"] / 2 if mode == "LEFT" else 0)) / (size * r["factor"])
        dy = s["dy"] / size - (0 if mode == "MIDDLE" else y)
        delta.append((dx, dy, s["baseline"] / size))
    dx, dy, baseline = np.median(delta, axis=0)
    return dict(
        n=len(data),
        scale_x=sx,
        bearing_x=bx,
        pen_x=px,
        scale_y=sy,
        bearing_y=by,
        pen_y=py,
        dx=dx,
        dy=dy,
        baseline=baseline,
    )


def fit(records):
    groups = defaultdict(list)
    for rec in records:
        if SIZES[rec["page"]][0] != "fit":
            raise ValueError("validation sample")
        groups[rec["key"]].append(rec)
    return {name: coefficients(data) for name, data in groups.items()}


def summary(errors):
    stats = {}
    for name, values in errors.items():
        a = np.array(values)
        stats[name] = dict(
            n=len(a),
            mae=np.mean(a, axis=0).round(4).tolist(),
            median=np.median(a, axis=0).round(4).tolist(),
            p90=np.quantile(a, 0.90, axis=0).round(4).tolist(),
        )
    return stats


def compare(samples):
    errors = defaultdict(list)
    for s in samples:
        r = s["row"]
        pred = predict(r)
        if pred is None:
            raise ValueError("unavailable estimate")
        dx, dy = pred["dx"] - s["dx"], pred["dy"] - s["dy"]
        vals = list(
            map(
                abs,
                (
                    dx,
                    dy,
                    math.hypot(dx, dy),
                    pred["w"] - s["width"],
                    pred["h"] - s["height"],
                    pred["baseline"] - s["baseline"],
                ),
            )
        )
        for group in (
            "all",
            r["style"],
            r.get("align", "LEFT"),
            "h" + str(r["height"]),
            category(r["value"]),
            s["key"],
        ):
            errors[group].append(vals)
    return summary(errors)


def prior():
    # Project upright predictions back to the original orientation of P3.16
    # single-glyph and mixed training windows without reading the reference during inference.
    errors = defaultdict(list)
    missed = 0
    for batch in ("a", "b", "c"):
        root = OLD / batch
        audit = read(root / "audit.json")
        path = root / "samples.jsonl"
        if audit["manifests"][path.name] != digest(path):
            raise ValueError("changed prior manifest")
        scale, offset = np.array(audit["observed_scale"]), np.array(audit["observed_shift"])
        for item in map(json.loads, path.read_bytes().splitlines()):
            row = dict(item, value=item["text"])
            pred = predict(row)
            if not pred:
                missed += 1
                continue
            x, y, w, h = item["box"]
            ox, oy = (np.array([x + w / 2, y + h / 2]) - offset) / scale - np.array(row["at"]) * [
                1,
                -1,
            ]
            w, h = np.array([w, h]) / scale
            dx, dy = ox - pred["dx"], oy - pred["dy"]
            result = list(map(abs, (dx, dy, math.hypot(dx, dy), w - pred["w"], h - pred["h"])))
            for name in ("all", "rotation" + str(row["rotation"]), row["style"]):
                errors[name].append(result)
    return dict(unavailable=missed, summary=summary(errors))


def save(path, obj):
    data = json.dumps(obj, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()
    if path.resolve() != path.absolute():
        raise ValueError("indirect destination")
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError("destination changed")
    else:
        with path.open("xb") as f:
            f.write(data)


def run(split):
    cv2.setNumThreads(1)
    items = manifest((ROOT / "inputs").resolve())
    if len(items) != len(SIZES) or split not in ("fit", "test"):
        raise ValueError("incomplete probes")
    records = []
    receipts = {}
    for i, item in enumerate(items):
        if SIZES[i][0] != split:
            continue
        payload, examples, audit = load(i, item)
        records.extend(examples)
        receipts[item["id"]] = audit
    if split == "fit":
        db = dict(
            styles=payload["styles"],
            bigfont=next(iter(payload["fonts"].values())),
            samples=len(records),
            buckets=fit(records),
            receipts=receipts,
        )
        FILE.parent.mkdir(exist_ok=True, parents=True)
        save(FILE, db)
        print(len(records), len(db["buckets"]), digest(FILE))
    else:
        if current() is None:
            raise ValueError("missing frozen fit")
        report = dict(
            receipts=receipts, database=digest(FILE), summary=compare(records), prior=prior()
        )
        print(
            report["summary"]["all"],
            report["prior"]["summary"].get("all"),
            report["prior"]["unavailable"],
        )
        save(ROOT / "validation.json", report)
    save(ROOT / (split + ".json"), records)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=["fit", "test"])
    run(parser.parse_args().split)
