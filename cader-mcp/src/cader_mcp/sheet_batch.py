"""A single private PNG, deterministic reconstruction, one new Core Console document."""

import argparse
import hashlib
import json
import os
import re
import shutil
from pathlib import Path

from .sheet_benchmark import load_sheet
from .sheet_live import execute
from .sheet_workflow import run


def build(directory, digest, prepare=False, complete=False):
    if os.name != "nt" or not shutil.which("pdftoppm"):
        raise RuntimeError("Windows with pdftoppm required")
    root = (Path.cwd() / ".cader/runs").resolve(strict=True)
    folder = directory.resolve(strict=True)
    if (
        not root.is_relative_to(Path.cwd().resolve())
        or folder.parent != root
        or not re.fullmatch("vector-[a-f0-9-]{36}", folder.name)
        or not re.fullmatch("[a-f0-9]{64}", digest)
    ):
        raise ValueError("invalid run binding")
    image = (folder / "source.png").resolve(strict=True)
    if image.parent != folder or hashlib.sha256(image.read_bytes()).hexdigest() != digest:
        raise ValueError("wrong input")
    stage = folder / "engine"
    key = "B" + digest[:12]
    if prepare:
        run(image, stage, prepare_lines=True)
        return
    if complete:
        from .sheet_workflow import finish

        if stage.resolve().parent != folder:
            raise ValueError("wrong stage")
        metrics = finish(stage, dict(id=key, sha256=digest), root / "ocr-line-v2")
    else:
        metrics = run(image, stage)
    if metrics["id"] != key or metrics["continuous"] != metrics["leads"]:
        raise ValueError("source or measured lead continuity failed")
    ink = load_sheet(stage / "inputs", dict(id=key, sha256=digest))
    batch = stage / "final" / (key + ".cad.json")
    raw = batch.read_bytes()
    if json.loads(raw)["source"] != {"id": key, "sha256": digest}:
        raise ValueError("CAD batch source mismatch")
    marker = folder / "dispatch.json"
    with marker.open("x") as f:
        json.dump(dict(source=digest, batch=hashlib.sha256(raw).hexdigest(), target="native"), f)
    execute(
        batch,
        page=ink.shape[::-1],
        expected_sha=hashlib.sha256(raw).hexdigest(),
        target=folder / "native",
        ink=ink,
        verify_content=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("digest")
    parser.add_argument("--authorize-write", action="store_true", required=True)
    phase = parser.add_mutually_exclusive_group()
    phase.add_argument("--prepare-lines", action="store_true")
    phase.add_argument("--complete-lines", action="store_true")
    args = parser.parse_args()
    build(args.run, args.digest, args.prepare_lines, args.complete_lines)
