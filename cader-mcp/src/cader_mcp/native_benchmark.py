"""Offline P0 DXF serialization benchmark. No AutoCAD and no model calls."""

import argparse
import gc
import json
import math
import re
import shutil
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from io import StringIO
from pathlib import Path

from .corpus_audit import digest
from .native_dim_arrows import restore_dim_arrows
from .native_index import load_for_index

TEXT = {"TEXT", "MTEXT", "ATTRIB", "ATTDEF"}
POINTS = (
    "start",
    "end",
    "insert",
    "align_point",
    "center",
    "location",
    "defpoint",
    "defpoint2",
    "defpoint3",
    "defpoint4",
    "defpoint5",
    "vtx0",
    "vtx1",
    "vtx2",
    "vtx3",
    "major_axis",
    "text_midpoint",
    "extrusion",
    "base_point",
)
SHAPE = (
    "start_angle",
    "end_angle",
    "radius",
    "ratio",
    "rotation",
    "xscale",
    "yscale",
    "zscale",
    "row_count",
    "column_count",
    "row_spacing",
    "column_spacing",
    "height",
    "width",
    "char_height",
    "oblique",
    "attachment_point",
    "halign",
    "valign",
    "elevation",
    "const_width",
    "flags",
)


def _entries(layout):
    for e in layout:
        yield e
        kind = e.dxftype()
        if kind == "INSERT":
            yield from e.attribs
        if kind == "POLYLINE":
            yield from e.vertices


def _tuple(value):
    if isinstance(value, (float, int, str)):
        return value
    return tuple(value)


def snapshot(doc):
    """Keep a pre-write view. Writers can add resources as a side effect."""
    rows = {}
    blocks = {}
    joints = {}
    ports = {}
    for layout in doc.blocks:
        block = layout.name
        members = set()
        for e in _entries(layout):
            kind = e.dxftype()
            data = e.dxf.__dict__
            handle = data["handle"]
            if handle in rows:
                raise ValueError("duplicate handle")
            members.add(handle)
            text = (e.text if kind == "MTEXT" else e.dxf.text) if kind in TEXT else None
            link = data.get("name") if kind == "INSERT" else data.get("tag")
            # VERTEX.vtx0...vtx3 are signed mesh indices. SOLID/TRACE reuse
            # those attribute names for spatial coordinates.
            geom = tuple(
                (k, (data[k],) if isinstance(data[k], (float, int)) else tuple(data[k]))
                for k in POINTS
                if k in data
            )
            shape = tuple(
                (k, _tuple(data[k]))
                for k in SHAPE
                if k in data and not (k == "const_width" and data[k] == 0)
            )
            if kind == "LWPOLYLINE":
                geom += (("poly", tuple(float(v) for pt in e for v in pt)),)
            rows[handle] = (
                (kind, block, e.dxf.layer, data.get("owner")),
                text,
                geom,
                shape,
                link,
                data.get("style", "Standard") if kind in TEXT else None,
            )
            if not layout.is_any_layout:
                continue
            if kind == "LINE":
                nodes = (data["start"], data["end"])
            elif kind == "LWPOLYLINE" and len(e) and not e.closed:
                nodes = ((e[0][0], e[0][1], e.dxf.elevation), (e[-1][0], e[-1][1], e.dxf.elevation))
            elif kind == "INSERT":
                nodes = (e.dxf.insert,)
            else:
                continue
            for point in nodes:
                key = (block, *(round(x, 6) for x in point))
                table = ports if kind == "INSERT" else joints
                table.setdefault(key, set()).add(handle)
        if not layout.is_any_layout:
            blocks[block] = (tuple(layout.block.dxf.base_point), members)
    net = {
        p: (frozenset(s), frozenset(ports.get(p, ())))
        for p, s in joints.items()
        if len(s) > 1 or p in ports
    }
    fonts = {s.dxf.name: (s.dxf.font, s.dxf.bigfont) for s in doc.styles}
    return rows, blocks, net, fonts


def _close(old, new):
    if old == new:
        return True
    if tuple(k for k, _ in old) != tuple(k for k, _ in new):
        return False
    for (_, a), (_, b) in zip(old, new, strict=True):
        if len(a) != len(b) or not all(
            math.isclose(x, y, rel_tol=0, abs_tol=1e-8) for x, y in zip(a, b, strict=True)
        ):
            return False
    return True


def _with_defaults(kind, old, new, close, differences):
    """Allow omitted DXF defaults only. Never substitute a nondefault value."""
    from ezdxf.entities.factory import cls

    left, right = dict(old), dict(new)
    schema = cls(kind).DXFATTRIBS
    for key in sorted(left.keys() | right.keys()):
        if key in left and key in right:
            if not close(((key, left[key]),), ((key, right[key]),)):
                differences[f"{kind}.{key}.changed"] += 1
                return False
            continue
        field = schema.get(key)
        if field is None or field.default is None:
            differences[f"{kind}.{key}.unresolved"] += 1
            return False
        default = _tuple(field.default)
        if close is _close and isinstance(default, (float, int)):
            default = (default,)
        if left.get(key, right.get(key)) != default:
            differences[f"{kind}.{key}.nondefault"] += 1
            return False
        op = "default_removed" if key in left else "default_added"
        differences[f"{kind}.{key}.{op}"] += 1
    return True


def compare(before, after, defaults=None):
    """Compare by handle within each drawing, never by row count alone."""
    a, blocks, net, fonts = before
    b, other, nodes, styles = after
    c = Counter(
        entities=len(a),
        new_entities=len(b.keys() - a.keys()),
        blocks=len(blocks),
        junctions=len(net),
        fonts=len(fonts),
    )
    changed = set()
    for h, (key, text, geom, shape, link, style) in a.items():
        candidate = b.get(h)
        match = bool(candidate and candidate[0] == key)
        ok = match
        c["retained"] += match
        if geom:
            c["geometry"] += 1
            same = match and _close(geom, candidate[2])
            if match and not same and defaults is not None:
                same = _with_defaults(key[0], geom, candidate[2], _close, defaults)
            c["same_geometry"] += same
            ok = ok and same
        if shape:
            c["shapes"] += 1
            same = match and shape == candidate[3]
            if match and not same and defaults is not None:
                same = _with_defaults(key[0], shape, candidate[3], tuple.__eq__, defaults)
            c["same_shapes"] += same
            ok = ok and same
        if text is not None:
            c["texts"] += 1
            same = match and text == candidate[1]
            c["same_texts"] += same
            c["same_text_styles"] += match and style == candidate[5]
            ok = ok and same and style == candidate[5]
        if link is not None:
            c["links"] += 1
            same = match and link == candidate[4]
            c["same_links"] += same
            ok = ok and same
        if not ok:
            changed.add(h)
    c["same_blocks"] = sum(
        v == other.get(k) and v[1].isdisjoint(changed) for k, v in blocks.items()
    )
    c["same_junctions"] = sum(v == nodes.get(k) for k, v in net.items())
    c["new_junctions"] = len(nodes) - c["same_junctions"]
    c["same_fonts"] = sum(styles.get(k) == v for k, v in fonts.items())
    c["new_blocks"] = len(other.keys() - blocks.keys())
    c["changed"] = len(changed)
    return dict(c)


def evaluate(job):
    import ezdxf

    path, sha, folder, keep = job
    stage = "input"
    try:
        gc.collect()
        if digest(path) != sha:
            raise ValueError("source changed")
        stage = "read"
        doc, read_only = load_for_index(path)
        stage = "snapshot"
        repaired = restore_dim_arrows(doc, path)
        inferred = restore_dim_arrows(doc, path, allow_legacy=True)
        original = snapshot(doc)
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            out = Path(temp) / "result.dxf"
            stage = "save"
            if read_only:
                # Evaluate just the projected drawing in memory. The source
                # failed strict parsing and must never be published.
                stream = StringIO()
                doc.write(stream)
                stream.seek(0)
            else:
                doc.saveas(out)
            del doc
            gc.collect()
            stage = "reopen"
            result = ezdxf.read(stream) if read_only else ezdxf.readfile(out)
            stage = "compare"
            after = snapshot(result)
            counts = compare(original, after)
            defaults = Counter()
            normalized = compare(original, after, defaults) if counts["changed"] else counts
            stage = "verify"
            if digest(path) != sha:
                raise ValueError("input changed")
            output = None if read_only else digest(out)
            if keep and not read_only:
                # A prior interrupted run may have published the sample but not
                # logged its row. Do not replace that file, even on POSIX.
                stage = "publish"
                with (folder / (sha + ".dxf")).open("xb") as sample, out.open("rb") as src:
                    shutil.copyfileobj(src, sample)
            return dict(
                ok=True,
                read_only=read_only,
                sha256=sha,
                output=output,
                counts=counts,
                normalized=normalized,
                defaults=dict(defaults),
                arrows=repaired,
                inferred=inferred,
                version=result.dxfversion,
            )
    except Exception as exc:
        return dict(ok=False, sha256=sha, stage=stage, error=type(exc).__name__)


def read_results(path):
    """Read complete journal rows, rejecting duplicate or partial evidence."""
    if path.is_symlink():
        raise ValueError("journal cannot be a symlink")
    records = {}
    with path.open("rb") as log:
        for line in log:
            row = json.loads(line)
            sha = row["sha256"]
            if sha in records or not line.endswith(b"\n"):
                raise ValueError("duplicate or incomplete journal entry")
            records[sha] = row
    return records


def summarize(records, review=None):
    """Aggregate raw results and optional independently repeated comparisons."""
    raw, normalized, differences, sheets, errors = (Counter() for _ in range(5))
    review = review or {}
    if not review.keys() <= records.keys():
        raise ValueError("orphaned recheck")
    for sha, row in records.items():
        if not row["ok"]:
            errors[row["stage"] + "." + row["error"]] += 1
            continue
        sheets["memory_only" if row.get("read_only") else "reopened"] += 1
        raw.update(row["counts"])
        for k in ("arrows", "inferred"):
            raw[k] += row[k]
            sheets[k] += int(row[k] > 0)
        counts = row["counts"]
        for key in ("geometry", "shapes", "texts", "blocks", "links", "fonts", "junctions"):
            if counts.get(key):
                sheets["has_" + key] += 1
                sheets["raw_difference_" + key] += int(counts[key] != counts["same_" + key])
        sheets["raw_difference"] += int(counts["changed"] > 0)
        second = review.get(sha, row)
        if sha in review:
            if not second["ok"] or any(
                second[k] != row[k] for k in ("counts", "version", "arrows", "inferred")
            ):
                raise ValueError("inconsistent repeated measurements")
            sheets["rechecked"] += 1
        if counts["changed"] and "normalized" not in second:
            sheets["pending"] += 1
            continue
        clean = second.get("normalized", counts)
        normalized.update(clean)
        differences.update(second.get("defaults", {}))
        sheets["normalized_difference"] += int(clean["changed"] > 0)
    return dict(
        total=len(records),
        errors=dict(errors),
        sheets=dict(sheets),
        raw=dict(raw),
        normalized=dict(normalized),
        fields=dict(differences),
    )


def benchmark(root, manifest, folder, workers=4, limit=10000, resume=False):
    if limit < 1:
        raise ValueError("positive limit required")
    root = root.resolve(strict=True)
    if folder.resolve().is_relative_to(root):
        raise ValueError("output must be outside input tree")
    folder.mkdir(exist_ok=True, parents=True)
    journal = folder / "results.jsonl"
    records = read_results(journal) if resume else {}
    jobs = []
    seen = set()
    for i, line in enumerate(manifest.read_bytes().splitlines()[:limit]):
        row = json.loads(line)
        sha = row["dxf_sha256"]
        path = (root / row["paths"]["dxf"][0]).resolve(strict=True)
        if (
            not path.is_relative_to(root)
            or not re.fullmatch(r"[a-f0-9]{64}", sha)
            or sha in seen
            or path.suffix.lower() != ".dxf"
        ):
            raise ValueError("invalid source")
        seen.add(sha)
        if sha in records:
            if digest(path) != sha:
                raise ValueError("completed input changed")
            if i < 3 and records[sha]["ok"] and not records[sha].get("read_only"):
                sample = folder / (sha + ".dxf")
                if sample.is_symlink() or digest(sample) != records[sha]["output"]:
                    raise ValueError("sample changed")
            continue
        if i < 3 and (folder / (sha + ".dxf")).exists():
            raise FileExistsError("sample already exists without journal row")
        jobs.append((path, sha, folder, i < 3))
    if not records.keys() <= seen:
        raise ValueError("journal contains unknown source")
    jobs.sort(key=lambda job: job[0].stat().st_size, reverse=True)
    with journal.open("a" if resume else "x", encoding="utf8") as log:
        for n, group in (
            (1, [j for j in jobs if j[0].stat().st_size >= 25_000_000]),
            (workers, [j for j in jobs if j[0].stat().st_size < 25_000_000]),
        ):
            if not group:
                continue
            with ProcessPoolExecutor(max_workers=n) as pool:
                requests = [pool.submit(evaluate, j) for j in group]
                for future in as_completed(requests):
                    log.write(json.dumps(future.result()) + "\n")
                    log.flush()
    return summarize(read_results(journal))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--workers", type=int, default=4, choices=range(1, 9))
    parser.add_argument("--limit", type=int, default=10000)
    parser.add_argument("--resume", action="store_true", help="skip rows already in results.jsonl")
    args = parser.parse_args()
    print(json.dumps(benchmark(**vars(args)), indent=2))
