"""Run the local pixel-to-DXF path on one PNG without a corpus or CAD access."""

import argparse
import hashlib
import json
from pathlib import Path

from .sheet_benchmark import predict
from .sheet_dxf import redraw
from .sheet_engineering import prepare
from .sheet_ocr import read


def run(source, output):
    if source.stat().st_size > 64 * 1024**2:
        raise ValueError("PNG too large")
    raw = source.read_bytes()
    if (
        raw[:8] != b"\x89PNG\r\n\x1a\n"
        or int.from_bytes(raw[16:20], "big") * int.from_bytes(raw[20:24], "big") > 64_000_000
    ):
        raise ValueError("expected a PNG under 64 megapixels")
    digest = hashlib.sha256(raw).hexdigest()
    key = "B" + digest[:12]
    item = dict(id=key, sha256=digest)
    output.mkdir(parents=True, exist_ok=False)
    inputs, prior, ocr, final = [output / p for p in ("inputs", "scan", "ocr", "final")]
    for folder in (inputs, prior, ocr, final):
        folder.mkdir()
    (inputs / (key + ".png")).write_bytes(raw)
    (inputs / "manifest.jsonl").write_text(json.dumps(item) + "\n")
    predict((inputs, item, prior))
    prepare((inputs, item, prior, final))
    from .sheet_fusion import merge
    from .sheet_regions import read_words

    read((inputs, item, ocr))
    local = output / "local"
    local.mkdir()
    read_words((inputs, item, local, 180))
    dest = ocr / (key + ".json")
    fused = merge(json.loads(dest.read_bytes()), json.loads((local / dest.name).read_bytes()))
    dest.write_text(json.dumps(fused), encoding="utf8")
    return redraw((inputs, item, final, ocr, True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.source, args.output)))
