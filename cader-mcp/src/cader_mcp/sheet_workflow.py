"""Run the local pixel-to-DXF path on one PNG without a corpus or CAD access."""

import argparse
import hashlib
import json
from pathlib import Path

from .sheet_benchmark import predict
from .sheet_dxf import redraw
from .sheet_engineering import prepare
from .sheet_ocr import read


def run(source, output, *, prepare_lines=False):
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
    from .sheet_regions import read_words
    from .sheet_retry import retry_plan
    from .sheet_specialist import scan

    read((inputs, item, ocr))
    local = output / "local"
    local.mkdir()
    read_words((inputs, item, local, 180))
    lines = scan(inputs, item, json.loads((local / (key + ".json")).read_bytes()))
    (output / "lines.json").write_text(json.dumps(lines))
    if prepare_lines:
        from .sheet_benchmark import load_sheet
        from .sheet_decision import enrich
        from .sheet_preflight import intersects, preflight
        from .sheet_text import select_text

        info = json.loads((final / (key + ".json")).read_bytes())
        ink = load_sheet(inputs, item)
        prior = enrich(ink, json.loads((ocr / (key + ".json")).read_bytes()), lines)
        targets = []
        select_text(ink, info["records"], prior["labels"], True, targets, prior["local"])
        candidates = prior["labels"] + prior["local"]
        quality = preflight(ink, candidates)
        (output / "preflight.json").write_text(json.dumps(quality))
        if "possible_placeholder_runs" in quality["warnings"]:
            candidates = [t for t in candidates if not intersects(t, quality)]
        route = retry_plan(item, candidates, targets, ink.shape[::-1], joint=True)
        windows = [row["window"] for row in route["lines"]]
        (output / "local-readings.json").write_text(json.dumps(route))
        (output / "windows.json").write_text(json.dumps(windows))
        return
    return finish(output, item)


def finish(output, item, cache=None):
    from .sheet_benchmark import load_sheet
    from .sheet_decision import enrich
    from .sheet_discovery import discover
    from .sheet_reread import additions, read_twice
    from .sheet_retry import combine

    inputs, ocr, final = [output / p for p in ("inputs", "ocr", "final")]
    dest = ocr / (item["id"] + ".json")
    lines = json.loads((output / "lines.json").read_bytes())
    if lines["source"] != item:
        raise ValueError("different OCR source")
    windows = json.loads((output / "windows.json").read_bytes()) if cache else []
    ink = load_sheet(inputs, item)
    fused = enrich(ink, json.loads(dest.read_bytes()), lines)
    discovery = discover(inputs, item, fused)
    fused = combine(
        fused, dict(source=item, local=discovery), dict(source=item, windows=windows), cache
    )
    vision = output / "visual.json"
    if cache and vision.is_file():
        from .sheet_retry import reconcile

        reconcile(fused, json.loads(vision.read_bytes()), windows, cache)
    fused["rereads"] = additions(read_twice(ink, fused))
    from .sheet_spotter import locate

    locate(ink, fused)
    dest.write_text(json.dumps(fused), encoding="utf8")
    del ink
    return redraw((inputs, item, final, ocr, True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.source, args.output)))
