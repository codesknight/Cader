"""Reproduce P1 exclusion and screen surviving P2 families for project overlap."""

import hashlib
import json
import re
from collections import defaultdict
from pathlib import PurePosixPath, PureWindowsPath

from .corpus_audit import digest
from .native_benchmark import read_results


def rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def _hash(text):
    return hashlib.sha256(text.encode("utf8")).hexdigest()


def _fingerprints(row):
    # Same parent, four-part DWG project, full stem and series tests as corpus_blind.
    tags = defaultdict(set)
    for original in row.get("originals", ()):
        path = PurePosixPath(original.replace("\\", "/").casefold())
        if PureWindowsPath(original).anchor or ".." in path.parts or len(path.parts) < 5:
            tags["uncertain"].add("path")
        depth = path.parts[:4] if path.suffix == ".dwg" else path.parent.parts
        tags["project"].add(_hash("/".join(depth)))
        tags["parent"].add(_hash(str(path.parent)))
        tags["stem"].add(_hash(path.stem))
        series = re.sub(r"[\W\d_]+", "", path.stem)
        if len(series) >= 6:
            tags["series"].add(_hash(series))
    if not tags["project"]:
        tags["uncertain"].add("missing")
    for k, v in row.get("hashes", row).items():
        if k.endswith("_sha256") and v:
            tags["digest"].add(v)
    return tags


def partition(candidates, aliases, holdout, inventory):
    held = {r["key"] for r in holdout}
    training = {r["key"]: r for r in inventory}
    claimed = {r["key"] for r in candidates}
    if (
        len(claimed) != len(candidates)
        or len(training) != len(inventory)
        or training.keys() & held
        or (claimed - held) != training.keys()
    ):
        raise ValueError("P1/P2 membership mismatch")
    tests = defaultdict(set)
    for row in holdout:
        for k, values in _fingerprints(row).items():
            tests[k].update(values)
    tags = defaultdict(lambda: defaultdict(set))
    for row in candidates + aliases:
        for k, values in _fingerprints(row).items():
            tags[row["group"]][k].update(values)
    blocked = defaultdict(set)
    for row in candidates:
        if row["key"] in held:
            continue
        item = training[row["key"]]
        if item["id"] != row["dxf_sha256"]:
            raise ValueError("P2 source mismatch")
        markers = tags[row["group"]]
        for k, values in markers.items():
            if values & tests[k] or k == "uncertain" or (k == "project" and len(values) != 1):
                blocked[item["family"]].add(k)
    for row in candidates:
        entry = training.get(row["key"])
        excluded = sorted(blocked[entry["family"]]) if entry else ["p1"]
        yield dict(
            id=row["dxf_sha256"],
            split=("project_holdout" if excluded else "train") if entry else "holdout",
            p2_status=entry["status"] if entry else None,
            family=entry["family"] if entry else None,
            projects=sorted(tags[row["group"]]["project"]),
            exclusions=excluded,
            png_sha256=row["png_sha256"],
            pixels=row["pixels"],
        )


def plan(p0, p1, p2, measurements):
    from .corpus_extract import eligible

    index = p0 / "candidate.jsonl"
    protected = p1 / "benchmark/holdout.jsonl"
    previous = p2 / "inventory.jsonl"
    if (
        digest(protected)
        != json.loads((p2 / "dataset/summary.json").read_bytes())["holdout_sha256"]
    ):
        raise ValueError("P1 exclusion list changed")
    inventory = rows(previous)
    expected = {r["key"]: g for r, g in eligible(index, p1)}
    if expected != {r["key"]: r["family"] for r in inventory}:
        raise ValueError("P2 family mismatch")
    candidates = rows(index)
    aliases = rows(p0 / "duplicate.jsonl") + rows(p0 / "quarantine.jsonl")
    targets = read_results(measurements)
    if len(targets) != len(candidates) or set(targets) != {r["dxf_sha256"] for r in candidates}:
        raise ValueError("P3.22 benchmark coverage mismatch")
    items = list(partition(candidates, aliases, rows(protected), inventory))
    for item in items:
        record = targets[item["id"]]
        if not record["ok"]:
            raise ValueError("missing native measurement")
        item["text_count"] = record["counts"].get("texts", 0)
        item["read_only"] = bool(record.get("read_only"))
    return candidates, items
