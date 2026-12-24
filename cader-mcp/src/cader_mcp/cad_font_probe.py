"""Prepare fixed, synthetic font probes for the authorized sheet series."""

import hashlib
import json
from pathlib import Path

from .cad_training import FONTS, bind, write_json

ROOT = Path(".cader/runs/p319-20261224/metrics")
# Distinct strings per partition, including numeric edge bearings and descenders.
LABELS = {
    "fit": [
        ("0", "12", "548", "9012"),
        ("QF", "XT1", "K4", "HL3"),
        ("电", "开关", "断路器", "控制柜"),
        ("Q1线", "线2", "第6组", "A3柜"),
    ],
    "test": [
        ("7", "38", "706", "2103"),
        ("SB", "FU5", "A7", "FR0"),
        ("柜", "母线", "继电器", "电压表"),
        ("B2柜", "第5组", "线3", "K4线"),
    ],
}
SIZES = [
    ("fit", 92, 0.65),
    ("fit", 120, 0.75),
    ("fit", 54, 0.90),
    ("fit", 24, 0.8),
    ("test", 100, 0.72),
    ("test", 36, 0.94),
]
MODES = ("LEFT", "CENTER", "MIDDLE", "MIDDLE_CENTER")


def plan(partition, height, factor):
    width, depth = 8400, 5940
    rows = []
    labels = []
    for style in FONTS:
        kinds = (
            [0, 1, 2, 3]
            if style in ("CADER", "CADER_SONG")
            else [2]
            if style == "CADER_HZ"
            else [0, 1]
        )
        for kind in kinds:
            for value in LABELS[partition][kind]:
                for align in MODES:
                    i = len(rows)
                    x = 60 + i % 12 * 690
                    y = 70 + i // 12 * 290
                    ox = x + (48 if align == "LEFT" else 345)
                    oy = y + (145 if align.startswith("MIDDLE") else 145 + height / 2)
                    entity = dict(
                        type="TEXT",
                        layer="METRICS",
                        value=value,
                        at=[ox, -oy],
                        style=style,
                        height=height,
                        factor=factor,
                        rotation=0,
                    )
                    if align != "LEFT":
                        entity["align"] = align
                    rows.append(entity)
                    labels.append([x, y, 690, 290])
    assert len(rows) == 240
    for x in (30, width - 30):
        for y in (30, depth - 30):
            for v, w in [(12, 0), (0, 12)]:
                rows.append(
                    dict(
                        type="LWPOLYLINE",
                        layer="REGISTRATION",
                        points=[[x - v, -(y - w)], [x + v, -(y + w)]],
                        width=3,
                        closed=False,
                    )
                )
    # Deliberately leave label_targets empty. The normal feedback round must
    # not change height, position, font or text during metric measurement.
    return dict(
        entities=rows,
        blocks={},
        label_targets=[],
        windows=labels,
        page=[width, depth],
        split=partition,
    )


def prepare(root):
    import cv2
    import numpy as np

    if root.exists() or root.resolve() != (Path.cwd() / ROOT).absolute():
        raise ValueError("new private measurement directory required")
    final = root / "final"
    inputs = root / "inputs"
    final.mkdir(parents=True)
    inputs.mkdir()
    manifest = []
    for n, params in enumerate(SIZES):
        batch = plan(*params)
        bind(batch)
        w, h = batch["page"]
        grid = np.full((h, w), 255, dtype=np.uint8)
        for row in batch["entities"][-8:]:
            a, b = row["points"]
            cv2.line(grid, (a[0], -a[1]), (b[0], -b[1]), 0, 3)
        # Unique sheet marker on the synthetic input, outside the sample field.
        cv2.circle(grid, (w // 2, 28), 4 + n, 0, -1)
        png = cv2.imencode(".png", grid)[1].tobytes()
        digest = hashlib.sha256(png).hexdigest()
        k = "B" + digest[:12]
        item = dict(id=k, sha256=digest)
        manifest.append(item)
        (inputs / (k + ".png")).write_bytes(png)
        batch["source"] = item
        write_json(final / (k + ".cad.json"), batch)
        write_json(final / (k + ".metrics.json"), dict(id=k, continuous=0, leads=0))
        write_json(
            final / (k + ".semantic.json"), dict(source=item, after=dict(missing=[], unexpected=[]))
        )
    with (inputs / "manifest.jsonl").open("x") as f:
        for item in manifest:
            print(json.dumps(item), file=f)


if __name__ == "__main__":
    prepare(ROOT)
