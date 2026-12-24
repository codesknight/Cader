"""Bundle only public synthetic labels and local raster evidence. No fonts, logs or scripts."""

from __future__ import annotations

import base64
import hashlib
import json
import zipfile

import cv2
import numpy as np

from . import cad_training as source
from .cad_training_html import PAGE


def _image(raw):
    return "data:image/png;base64," + base64.b64encode(raw).decode("ascii")


def page(rows, pages, audits):
    data = json.dumps(
        dict(items=rows, pages=pages, audits=audits),
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    )
    return PAGE.replace("__DATA__", data.replace("<", r"\u003c")).encode()


def _read(folder, name, expected):
    path = folder / name
    if path.is_symlink() or path.resolve() != path:
        raise ValueError("indirect practice artifact")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("changed practice artifact")
    return raw


def bundle():
    from .cad_training_audit import extract

    root = source._root("pilot").parent
    web = root / "preview.html"
    target = root / "cad-samples.zip"
    if web.exists() or target.exists():
        raise ValueError("existing output")
    records = []
    pages = {}
    audits = {}
    files = {}
    for batch in source.BATCHES:
        extract(batch, verify=True)
        folder = source._root(batch)
        info = (folder / "audit.json").read_bytes()
        files[f"{batch}/audit.json"] = info
        audit = json.loads(info)
        audits[batch] = audit
        files[f"{batch}/synthetic.cad.json"] = _read(folder, "synthetic.cad.json", audit["plan"])
        for f in ("proof.png", "report.json", "readback.txt", "created.ids", "bounds.txt"):
            files[f"{batch}/native/{f}"] = _read(folder / "native", f, audit["receipts"][f])
        proof = files[f"{batch}/native/proof.png"]
        pages[batch] = _image(proof)
        image = cv2.imdecode(np.frombuffer(proof, np.uint8), 0)
        for name, expected in audit["manifests"].items():
            rows = _read(folder, name, expected)
            files[f"{batch}/{name}"] = rows
            for row in map(json.loads, rows.splitlines()):
                if "crop" in row:
                    key = row["crop"]
                    if (
                        key != f"crops/{row['id']}.png"
                        or ".." in key
                        or "\\" in key
                        or key.count("/") != 1
                    ):
                        raise ValueError("unsafe crop")
                    raw = _read(folder, key, row["sha256"])
                    files[f"{batch}/{key}"] = raw
                else:
                    x, y, w, h = row["window"]
                    ok, png = cv2.imencode(".png", image[y : y + h, x : x + w])
                    if not ok:
                        raise ValueError("failed quarantine preview")
                    raw = png.tobytes()
                records.append(dict(row, pic=_image(raw)))
    html = page(records, pages, audits)
    files["preview.html"] = html
    files["README.txt"] = (
        "Cader  /  AutoCAD 2026  原生文字样本\n"
        "解压后打开 preview.html，支持按字体、方向、字高、类别浏览，点击隔离项核查超差文字。\n"
        "pilot 是公开演示。a、b、c 中读取 samples.jsonl 的 split 字段划分训练和验证，"
        "每行 crop 为相对该批次的转正 PNG，sha256 为裁片摘要。quarantine.jsonl 不得训练。\n"
        "box 与 window 在 native/proof.png 中按左上 x、y、宽、高记录。文字 at 是 CAD 坐标，"
        "rotation 为逆时针角度。height 为 CAD 字高，factor 是宽度因子。\n"
        "验收依据包括复开的 DWG 属性、文字样式与打印墨迹。未包含字体程序、DWG、机器路径和日志。"
        "audit.json 包含本机原始证据摘要，清单内容以 SHA256SUMS.txt 为准。\n"
    ).encode()
    files["SHA256SUMS.txt"] = "".join(
        f"{hashlib.sha256(raw).hexdigest()}  {name}\n" for name, raw in sorted(files.items())
    ).encode()
    with zipfile.ZipFile(target, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=4) as z:
        for name, raw in files.items():
            z.writestr(name, raw)
    with zipfile.ZipFile(target) as z:
        if len(z.infolist()) != len(files) or any(
            z.read(name) != raw for name, raw in files.items()
        ):
            raise ValueError("changed ZIP contents")
    with web.open("xb") as out:
        out.write(html)
    return dict(
        rows=len(records),
        files=len(files),
        zip_bytes=target.stat().st_size,
        sha256=source.digest(target),
    )


if __name__ == "__main__":
    print(json.dumps(bundle()))
