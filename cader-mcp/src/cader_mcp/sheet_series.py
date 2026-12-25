"""Private, local-only acceptance of independently reconstructed sheets."""

import argparse
import hashlib
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path


def manifest(inputs):
    items = [json.loads(s) for s in (inputs / "manifest.jsonl").read_bytes().splitlines()]
    if not 1 <= len(items) <= 50:
        raise ValueError("expected 1..50 source sheets")
    seen = set()
    for item in items:
        digest = item["sha256"]
        key = item["id"]
        if (
            not re.fullmatch("[0-9a-f]{64}", digest)
            or key != "B" + digest[:12]
            or key in seen
            or (inputs / (key + ".png")).resolve(strict=True).parent != inputs
        ):
            raise ValueError("invalid or repeated binding")
        seen.add(key)
    return items


def assess(inputs, folder, output, item):
    from .sheet_benchmark import load_sheet
    from .sheet_live import execute

    key = item["id"]
    ink = load_sheet(inputs, item)
    batch = folder / (key + ".cad.json")
    if batch.resolve(strict=True).parent != folder or batch.stat().st_size > 64000000:
        raise ValueError("invalid batch")
    raw = batch.read_bytes()
    data = json.loads(raw)
    metrics = json.loads((folder / (key + ".metrics.json")).read_bytes())
    graph = json.loads((folder / (key + ".semantic.json")).read_bytes())
    if (
        data["source"] != item
        or graph["source"] != item
        or metrics["id"] != key
        or metrics["continuous"] != metrics["leads"]
    ):
        raise ValueError("unverified source, graph or lead")
    run = output / key
    run.mkdir()
    digest = hashlib.sha256(raw).hexdigest()
    with (run / "dispatch.json").open("x") as f:
        json.dump(dict(source=item["sha256"], batch=digest, target="native"), f)
    print("Dispatch", key, flush=True)
    lock = folder / (key + ".freeze.json")
    options = {}
    if lock.exists():
        if lock.resolve(strict=True).parent != folder or lock.stat().st_size > 64000000:
            raise ValueError("invalid frozen state")
        from .frozen_render import validate

        options["frozen"] = json.loads(lock.read_bytes())
        validate(options["frozen"], item)
    report = execute(
        batch, page=ink.shape[::-1], expected_sha=digest, target=run / "native", ink=ink, **options
    )
    if (
        report["verified_entities"] != len(data["entities"])
        or report["verified_blocks"] != len(data["blocks"])
        or report["dwg_sha256"]
        != hashlib.sha256((run / "native/result.dwg").read_bytes()).hexdigest()
    ):
        raise ValueError("native mismatch")
    print("Reopened", key, flush=True)
    return dict(
        id=key,
        **report,
        missing=len(graph["after"]["missing"]),
        unexpected=len(graph["after"]["unexpected"]),
    )


def run(inputs, folder, wait):
    root = (Path.cwd() / ".cader/runs").resolve(strict=True)
    inputs = inputs.resolve(strict=True)
    folder = folder.resolve(strict=True)
    if not root.is_relative_to(Path.cwd().resolve()) or not all(
        d.is_relative_to(root) for d in (inputs, folder)
    ):
        raise ValueError("private directory required")
    items = manifest(inputs)
    output = folder / "acceptance"
    output.mkdir()
    done = []
    deadline = time.monotonic() + wait
    jobs = {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        # A metrics file is published only after the typed export and DXF readback.
        pending = items.copy()
        while pending:
            for item in pending.copy():
                key = item["id"]
                if (folder / (key + ".png")).is_file() or time.monotonic() >= deadline:
                    jobs[pool.submit(assess, inputs, folder, output, item)] = key
                    pending.remove(item)
            if pending:
                time.sleep(2)
        for future in as_completed(jobs):
            key = jobs[future]
            try:
                result = future.result()
            except Exception as error:
                result = dict(id=key, ok=False, error=type(error).__name__, automatic_retry=False)
            done.append(result)
            print(key, result["ok"], flush=True)
    (output / "summary.json").write_text(json.dumps(sorted(done, key=lambda x: x["id"]), indent=2))
    return all(r["ok"] and r["local_verified"] for r in done)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--authorize-write", action="store_true", required=True)
    parser.add_argument("--wait-for-exports", action="store_true")
    args = parser.parse_args()
    if os.name != "nt" or not run(args.inputs, args.folder, 3600 if args.wait_for_exports else 0):
        raise SystemExit(1)
