"""Check P3.15 data bindings and read individual frozen splits for sequence OCR."""

import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import cv2
import numpy as np


def sha(data):
    return hashlib.sha256(data).hexdigest()


def signed(path, expected):
    data = path.read_bytes()
    if sha(data) != expected:
        raise ValueError("changed sequence input")
    return data


def binary(raw):
    image = cv2.imdecode(np.frombuffer(raw, np.uint8), 0)
    if image is None:
        raise ValueError("unreadable sequence sample")
    return (image > 0).astype(np.uint8)


def source(folder: Path, split):
    if split not in ("train", "development", "test"):
        raise ValueError("invalid sequence split")
    labels = folder / "annotations"
    core = folder / "corpus"
    manifest = json.loads((labels / "manifest.json").read_bytes())
    frozen = json.loads(signed(core / "frozen.json", manifest["frozen_sha256"]))
    plan = json.loads(signed(core / "split.json", frozen["plan"]))
    records = frozen["parts"][split]
    data = signed(core / split / "images.bin", records["images"])
    index = list(
        map(json.loads, signed(core / split / "records.jsonl", records["rows"]).splitlines())
    )
    info = manifest["parts"][split]
    rows = signed(labels / split / "labels.jsonl", info["labels_sha256"]).splitlines()
    path = labels / split / "images.zip"
    signed(path, info["images_sha256"])
    with ZipFile(path) as archive:
        for raw in rows:
            r = json.loads(raw)
            if r["kind"] == "glyph":
                continue
            if r["kind"] == "line":
                for c in r["chars"]:
                    ref = index[c["record"]]
                    if (
                        not ref["unique"]
                        or plan["fonts"][c["font_sha256"]]["split"] != split
                        or (ref["sha256"], ref["value"], ref["source"])
                        != (c["record_sha256"], c["char"], c["font_sha256"])
                    ):
                        raise ValueError("wrong glyph origin")
                png = archive.read(r["png"])
                if sha(png) != r["png_sha256"]:
                    raise ValueError("wrong synthetic image")
                yield "line", r, binary(png)
            elif r["kind"] == "p2":
                ref = index[r["record"]]
                if plan["family"][str(ref["family"])] != split or ref["id"] != r["sample"]:
                    raise ValueError("wrong P2 source")
                start = ref["offset"]
                packet = data[start : start + ref["size"]]
                if sha(packet) != ref["sha256"] or ref["sha256"] != r["record_sha256"]:
                    raise ValueError("wrong P2 pixels")
                _, clean, _, mixed = np.hsplit(binary(packet), 4)
                if ref["unique"]["clean"]:
                    yield "clean", ref, np.ascontiguousarray(clean)
                if ref["unique"]["mixed"]:
                    yield "mixed", ref, np.ascontiguousarray(mixed)
