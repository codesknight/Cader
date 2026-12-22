"""Read-only, offline corpus inventory. No MCP tools, CAD processes or network."""

import argparse
import hashlib
import json
import os
import re
import struct
import zlib
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path

SOURCE = "源数据"
STAGES = {"dwg": "dwg_staging", "dxf": "dxf_staging", "json": "raw_json"}
IMAGES = "qa_and_png"


def files(folder: Path, suffixes: set[str]):
    def fail(error):
        raise error

    if not folder.is_dir() or folder.resolve() != folder:
        raise ValueError("missing or linked input directory")
    for base, dirs, names in os.walk(folder, onerror=fail):
        dirs.sort()
        for name in sorted(names):
            path = Path(base, name)
            if path.suffix.lower() in suffixes:
                if not path.resolve().is_relative_to(folder) or not path.is_file():
                    raise ValueError("unsafe input path")
                yield path


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def save_line(stream, obj):
    stream.write(json.dumps(obj, ensure_ascii=False, sort_keys=True) + "\n")


def inventory(root: Path, output: Path):
    sources = defaultdict(list)
    counts = Counter()
    with (output / "sources.jsonl").open("x", encoding="utf-8") as stream:
        for path in files(root / SOURCE, {".dwg", ".dxf"}):
            kind = path.suffix.lower()[1:]
            key = digest(path)
            relative = path.relative_to(root).as_posix()
            sources[kind, key].append(relative)
            counts[kind] += 1
            save_line(stream, {"path": relative, "sha256": key, "bytes": path.stat().st_size})
    return sources, counts


def image_key(path: Path, staged: bool):
    pattern = r"_(P[123])_staging(?:_batch\d+)?" if staged else r"(P[123])_oda_output"
    match = re.fullmatch(pattern, path.parts[0], re.I)
    if not match:
        raise ValueError("unexpected batch layout")
    return match[1].lower(), path.stem.casefold()


def check_png(data: bytes):
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError
    offset = 8
    size = None
    pixels = False
    while offset + 12 <= len(data):
        length, kind = struct.unpack_from(">I4s", data, offset)
        end = offset + length + 12
        if end > len(data):
            raise ValueError
        if zlib.crc32(data[offset + 4 : end - 4]) != int.from_bytes(data[end - 4 : end]):
            raise ValueError
        if offset == 8:
            if kind != b"IHDR" or length != 13:
                raise ValueError
            size = struct.unpack_from(">II", data, offset + 8)
            if not all(size):
                raise ValueError
        pixels |= kind == b"IDAT" and length > 0
        if kind == b"IEND" and length == 0 and pixels and end == len(data):
            return size
        offset = end
    raise ValueError


def inspect_entities(data: bytes, relative: Path, row: dict):
    doc = json.loads(data)
    if not isinstance(doc, dict) or not isinstance(doc.get("entities"), list):
        raise ValueError
    ref = doc.get("relative_source")
    if not isinstance(ref, str) or ref.replace("\\", "/") != relative.as_posix():
        row["issues"].append("source_mismatch")
    entities = doc["entities"]
    if not entities:
        row["issues"].append("empty_entities")
        return
    types = Counter()
    for item in entities:
        if not isinstance(item, dict) or not isinstance(item.get("type"), str) or not item["type"]:
            raise ValueError
        types[item["type"]] += 1
    encoded = json.dumps(
        entities, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()
    row["entities_sha256"] = hashlib.sha256(encoded).hexdigest()
    row["types"] = dict(types)
    row["entity_count"] = len(entities)


def inspect_stage(root, paths, sources, row):
    for kind in STAGES:
        matches = paths.get(kind, [])
        if len(matches) != 1:
            row["issues"].append(("missing_" if not matches else "ambiguous_") + kind)
            continue
        path = matches[0]
        data = path.read_bytes()
        key = hashlib.sha256(data).hexdigest()
        row[kind + "_sha256"] = key
        if kind == "dwg":
            row["originals"] = sources.get(("dwg", key), [])
            if not row["originals"]:
                row["issues"].append("unmatched_dwg")
            if not re.match(rb"AC\d{4}", data):
                row["issues"].append("invalid_dwg_header")
        elif kind == "dxf":
            if not (
                re.search(rb"(?m)^ *0\r?\nSECTION\r?\n *2\r?\nENTITIES\r?$", data)
                and data.rstrip().endswith(b"\nEOF")
            ):
                row["issues"].append("invalid_dxf_structure")
        else:
            try:
                relative = path.relative_to(root / STAGES["json"]).with_suffix(".dxf")
                inspect_entities(data, relative, row)
            except (ValueError, RecursionError):
                row["issues"].append("invalid_json")


def classify(rows):
    # Connected components prevent a DWG duplicate bridging two different entity hashes.
    parent = list(range(len(rows)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    seen = {}
    for i, row in enumerate(rows):
        for kind in ("dwg", "dxf", "png", "entities"):
            key = row.get(kind + "_sha256")
            if key:
                other = seen.setdefault((kind, key), i)
                parent[find(i)] = find(other)
    groups = defaultdict(list)
    for i, row in enumerate(rows):
        groups[find(i)].append(row)
    for group in groups.values():
        chosen = next((row for row in group if not row["issues"]), None)
        for row in group:
            row["group"] = group[0]["key"]
            if row["issues"]:
                row["status"] = "quarantine"
            elif row is chosen:
                row["status"] = "candidate"
            else:
                row["status"] = "duplicate"
                row["representative"] = chosen["key"]


def audit_stages(root, output, sources, counts):
    batches = defaultdict(lambda: defaultdict(list))
    images = defaultdict(list)
    files_by_kind = Counter()
    for kind, folder in STAGES.items():
        for path in files(root / folder, {"." + kind}):
            key = path.relative_to(root / folder).with_suffix("").as_posix().casefold()
            batches[key][kind].append(path)
            files_by_kind[kind] += 1
    for path in files(root / IMAGES, {".png"}):
        images[image_key(path.relative_to(root / IMAGES), False)].append(path)
        files_by_kind["png"] += 1
    if not counts["dwg"] or not all(files_by_kind[k] for k in (*STAGES, "png")):
        raise ValueError("empty corpus input")
    mapping = {}
    for key, paths in batches.items():
        kind = next(iter(paths))
        mapping[key] = image_key(paths[kind][0].relative_to(root / STAGES[kind]), True)
    uses = Counter(mapping.values())
    rows = []
    for key in sorted(batches):
        paths = batches[key]
        row = {"key": key, "issues": []}
        inspect_stage(root, paths, sources, row)
        match = mapping[key]
        png = images.get(match, [])
        if not png:
            row["issues"].append("missing_png")
        elif uses[match] != 1 or len(png) != 1:
            row["issues"].append("ambiguous_png")
        else:
            data = png[0].read_bytes()
            try:
                row["pixels"] = check_png(data)
                row["png_sha256"] = hashlib.sha256(data).hexdigest()
            except ValueError:
                row["issues"].append("invalid_png")
        row["paths"] = {
            k: [p.relative_to(root).as_posix() for p in values]
            for k, values in {**paths, "png": png}.items()
        }
        rows.append(row)
    classify(rows)
    orphan = [p for k in sorted(images) if not uses[k] for p in images[k]]
    with (output / "unmatched-images.jsonl").open("x", encoding="utf-8") as stream:
        for path in orphan:
            save_line(stream, {"path": path.relative_to(root).as_posix()})
    for status in ("candidate", "duplicate", "quarantine"):
        with (output / f"{status}.jsonl").open("x", encoding="utf-8") as stream:
            for row in rows:
                if row["status"] == status:
                    save_line(stream, row)
    summary = {
        "version": 1,
        "source_files": counts,
        "source_distinct": Counter(k for k, _ in sources),
        "staged": files_by_kind,
        "records": len(rows),
        "unmatched_images": len(orphan),
        "status": Counter(r["status"] for r in rows),
        "issues": Counter(reason for r in rows for reason in r["issues"]),
        "entities": sum(r.get("entity_count", 0) for r in rows),
        "entity_sequences": len({r["entities_sha256"] for r in rows if "entities_sha256" in r}),
        "multiple_originals": sum(len(r.get("originals", [])) > 1 for r in rows),
        "candidate_tiers": Counter(
            mapping[r["key"]][0] for r in rows if r["status"] == "candidate"
        ),
    }
    with (output / "summary.json").open("x", encoding="utf-8") as stream:
        json.dump(summary, stream, indent=2, sort_keys=True)
    return summary


def audit(root: Path, output: Path):
    root = root.resolve(strict=True)
    if output.resolve().is_relative_to(root):
        raise ValueError("output must be outside corpus")
    output.mkdir(parents=True, exist_ok=False)
    return audit_stages(root, output, *inventory(root, output))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="Local dataset root containing all five folders")
    args = parser.parse_args()
    runs = Path(__file__).resolve().parents[3] / ".cader" / "runs"
    target = runs / datetime.now(UTC).strftime("corpus-p0-%Y%m%dT%H%M%S%fZ")
    print(json.dumps(audit(args.root, target), sort_keys=True))
    print(target.name)
