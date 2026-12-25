"""Independent streaming recheck of native text shards. No raster supervision here."""

import argparse
import json
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .corpus_audit import digest
from .native_text_catalog import TYPES, _shard, records
from .native_text_catalog_split import plan, rows


def _check(job):
    folder, item = job
    sha = item["id"]
    shard = _shard(folder, sha)
    if (
        shard.is_symlink()
        or not shard.resolve().is_relative_to(folder.resolve())
        or digest(shard) != item["sha256"]
        or item["bytes"] != shard.stat().st_size
    ):
        raise ValueError("invalid shard")
    handles = set()
    stats, issues, kinds, scopes = Counter(), Counter(), Counter(), Counter()
    for rec in records(folder, sha):
        kind = rec["type"]
        if (
            rec["split"] != item["split"]
            or rec["handle"] in handles
            or kind not in TYPES
            or rec["scope"] not in ("model", "paper", "block")
            or not isinstance(rec["raw"], str)
            or len(rec["insert"]) != 3
            or len(rec["extrusion"]) != 3
            or rec["eligible"] != (not rec["reasons"])
            or (rec["anchor"] is None) != ("unlocated" in rec["reasons"])
        ):
            raise ValueError("invalid text entry")
        if rec["eligible"] and (
            rec["scope"] != "model"
            or item["split"] != "train"
            or item["read_only"]
            or kind == "ATTDEF"
            or not rec["plain"]
            or rec["height"] <= 0
        ):
            raise ValueError("unsuitable training candidate")
        handles.add(rec["handle"])
        scopes[rec["scope"]] += 1
        kinds[kind] += 1
        issues.update(rec["reasons"])
        stats["eligible"] += rec["eligible"]
        stats["located"] += rec["anchor"] is not None
        stats["raw_differs_from_plain"] += rec["raw"] != rec["plain"]
        stats["with_font_name"] += bool(rec["font"])
        stats["with_bigfont_name"] += bool(rec["bigfont"])
        stats["attached_attributes"] += kind == "ATTRIB" and rec["parent"] is not None
    if (
        len(handles) != item["text_count"]
        or stats["eligible"] != item["eligible"]
        or item["issues"] != dict(issues)
        or item["types"] != dict(kinds)
        or item["scopes"] != dict(scopes)
    ):
        raise ValueError("shard count discrepancy")
    stats.update(
        drawings=1,
        drawings_with_candidates=int(stats["eligible"] > 0),
        drawings_with_text=int(bool(handles)),
        texts=len(handles),
        bytes=item["bytes"],
    )
    return item["split"], dict(stats=stats, issues=issues, types=kinds, scopes=scopes)


def validate(items, index):
    expected = {item["id"]: item for item in items}
    actual = {item["id"]: item for item in index}
    if (
        set(expected) != set(actual)
        or not expected
        or len(items) != len(expected)
        or len(index) != len(actual)
    ):
        raise ValueError("missing or duplicate sheet")
    projects = set()
    images = set()
    for item in items:
        row = actual[item["id"]]
        if not row["ok"] or any(row.get(k) != v for k, v in item.items()):
            raise ValueError("catalog/plan mismatch")
        if item["split"] != "train":
            projects.update(item["projects"])
            images.add(item["png_sha256"])
    for item in items:
        if item["split"] == "train" and (
            len(item["projects"]) != 1
            or projects.intersection(item["projects"])
            or item["png_sha256"] in images
        ):
            raise ValueError("holdout leakage")


def audit(p0, p1, p2, measurements, folder, workers=4):
    _, planned = plan(p0, p1, p2, measurements)
    if rows(folder / "plan.jsonl") != planned:
        raise ValueError("modified plan")
    index = rows(folder / "index.jsonl")
    validate(planned, index)
    if {f.name for f in (folder / "sheets").iterdir()} != {r["id"] + ".jsonl.gz" for r in planned}:
        raise ValueError("missing or unexpected shard")
    result = defaultdict(lambda: defaultdict(Counter))
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for split, groups in pool.map(_check, [(folder, t) for t in index]):
            for section, counts in groups.items():
                result[split][section].update(counts)
                result["all"][section].update(counts)
    report = dict(
        totals=result,
        verified_raster_labels=0,
        inputs={
            str(i): digest(path)
            for i, path in {
                "candidates": p0 / "candidate.jsonl",
                "aliases": p0 / "duplicate.jsonl",
                "quarantine": p0 / "quarantine.jsonl",
                "p1_holdout": p1 / "benchmark/holdout.jsonl",
                "p2_inventory": p2 / "inventory.jsonl",
                "p322": measurements,
                "plan": folder / "plan.jsonl",
                "index": folder / "index.jsonl",
            }.items()
        },
    )
    path = folder / "summary.json"
    if path.exists():
        if json.loads(path.read_bytes()) != report:
            raise ValueError("summary does not match recorded run")
    else:
        with path.open("x", encoding="utf8") as out:
            json.dump(report, out, indent=2)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("p0", "p1", "p2", "measurements", "folder"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--workers", type=int, default=4, choices=range(1, 5))
    print(json.dumps(audit(**vars(parser.parse_args()))["totals"]["all"], indent=2))
