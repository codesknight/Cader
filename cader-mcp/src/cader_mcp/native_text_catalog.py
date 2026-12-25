"""Native text indexing for the local CAD corpus. No OCR, no remote calls."""

import argparse
import gc
import gzip
import json
import logging
import math
import re
import shutil
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from .corpus_audit import digest
from .native_dxf_view import anchor
from .native_index import load_for_index
from .native_text_catalog_split import plan, rows

TYPES = {"TEXT", "MTEXT", "ATTDEF", "ATTRIB"}


def _shard(folder, sha):
    if not re.fullmatch("[0-9a-f]{64}", sha):
        raise ValueError("invalid digest")
    return folder / "sheets" / (sha + ".jsonl.gz")


def records(folder, sha):
    """Stream all entries, including excluded records and local definition coordinates.

    Eligible entries can be submitted to raster matching. This flag alone does
    not establish text visibility or a valid image-space training annotation.
    """
    path = _shard(Path(folder), sha)
    if not path.resolve().is_relative_to(Path(folder).resolve()):
        raise ValueError("unexpected shard path")
    with gzip.open(path, "rb") as stream:
        for line in stream:
            entry = json.loads(line)
            if entry["id"] != sha:
                raise ValueError("wrong source")
            yield entry


def _line(record):
    return (json.dumps(record, allow_nan=False, separators=(",", ":")) + "\n").encode("ascii")


def _members(space):
    for entity in space:
        kind = entity.dxftype()
        if kind in TYPES:
            yield entity, None
        elif kind == "INSERT":
            for attribute in entity.attribs:
                yield attribute, entity


def _at(entity):
    try:
        point = anchor(entity)
        if point and all(math.isfinite(v) for v in point):
            return point
    except (ValueError, TypeError, ArithmeticError, LookupError, AttributeError):
        pass
    return None


def _point(value):
    return list(value) if value is not None else None


def text_rows(doc, item):
    visible = {
        layer.dxf.name.casefold() for layer in doc.layers if layer.is_on() and not layer.is_frozen()
    }
    styles = {s.dxf.name.casefold(): s.dxf for s in doc.styles}
    layouts = {s.block_record_handle: s.name for s in doc.layouts}
    guards = []
    if item["split"] != "train":
        guards.append(item["split"])
    if item["read_only"]:
        guards.append("read_only")
    if any(b.block.is_xref for b in doc.blocks):
        guards.append("external_reference")
    for container in doc.blocks:
        if container.is_any_layout:
            scope = "model" if container.is_modelspace else "paper"
        else:
            scope = "block"
        space = layouts.get(container.block_record_handle, container.name)
        for e, parent in _members(container):
            d = e.dxf
            kind = e.dxftype()
            attribute = kind in ("ATTDEF", "ATTRIB")
            embedded = attribute and e.has_embedded_mtext_entity
            raw = e.text if kind == "MTEXT" else d.text
            issues = list(guards)
            if scope != "model":
                issues.append(scope)
            if kind == "ATTDEF":
                issues.append("template")
            if embedded:
                issues.append("embedded")
            try:
                plain = e.plain_text()
            except (ValueError, LookupError, TypeError, AttributeError):
                plain = None
            if not plain or not plain.strip():
                issues.append("empty")
            elif not plain.isprintable() or any(
                t in plain for t in ("\ufffd", "\u25a1", "%<", ">%")
            ):
                issues.append("ambiguous")
            if (
                d.layer.casefold() not in visible
                or d.get("invisible", 0)
                or (attribute and d.flags & 1)
            ):
                issues.append("hidden")
            if parent is not None:
                if parent.dxf.layer.casefold() not in visible or parent.dxf.get("invisible", 0):
                    issues.append("hidden_parent")
                if parent.mcount != 1:
                    issues.append("array")
            style = styles.get(d.style.casefold())
            if style is None:
                issues.append("missing_style")
            pos = _at(e)
            if pos is None:
                issues.append("unlocated")
            if kind == "MTEXT":
                angle = e.get_rotation()
                alignment = d.attachment_point
                height = d.char_height
                direction = list(e.get_text_direction())
                if e.has_columns:
                    issues.append("columns")
            else:
                angle = d.rotation
                alignment = e.get_align_enum().name if pos is not None else None
                height = d.height
                direction = None
                if d.text_generation_flag & 6:
                    issues.append("mirrored")
                if alignment in ("ALIGNED", "FIT"):
                    issues.append("two_point_alignment")
            if height <= 0 or tuple(d.extrusion) != (0, 0, 1):
                issues.append("unsupported_geometry")
            yield dict(
                id=item["id"],
                handle=d.handle,
                type=kind,
                scope=scope,
                space=space,
                owner=d.owner,
                parent=parent.dxf.handle if parent is not None else None,
                block=parent.dxf.name
                if parent is not None
                else container.name
                if scope == "block"
                else None,
                tag=d.tag if attribute else None,
                layer=d.layer,
                style=d.style,
                font=style.font if style else None,
                bigfont=style.bigfont if style else None,
                style_width=style.width if style else None,
                raw=raw,
                plain=plain,
                insert=list(d.insert),
                anchor=pos,
                align_point=_point(d.get("align_point")) if kind != "MTEXT" else None,
                alignment=alignment,
                halign=d.halign if kind != "MTEXT" else None,
                valign=d.valign if kind != "MTEXT" else None,
                extrusion=list(d.extrusion),
                direction=direction,
                rotation=angle,
                height=height,
                width=d.width,
                width_mode="box" if kind == "MTEXT" else "factor",
                oblique=d.oblique if kind != "MTEXT" else None,
                flags=d.flags if attribute else None,
                split=item["split"],
                eligible=not issues,
                reasons=issues,
            )


def _extract(job):
    source, image, folder, item = job
    sha = item["id"]
    dest = _shard(folder, sha)
    stage = "digest"
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        gc.collect()
        if digest(source) != sha or digest(image) != item["png_sha256"]:
            raise ValueError("modified source")
        stage = "read"
        doc, filtered = load_for_index(source)
        if filtered != item["read_only"]:
            raise ValueError("loader mismatch")
        stage = "collect"
        counts, scopes, issues = Counter(), Counter(), Counter()
        handles = set()
        eligible = 0
        with tempfile.SpooledTemporaryFile(max_size=4 * 1024**2, dir=folder) as output:
            with gzip.GzipFile(
                filename="", fileobj=output, mode="wb", compresslevel=3, mtime=0
            ) as archive:
                for row in text_rows(doc, item):
                    if row["handle"] in handles:
                        raise ValueError("duplicate handle")
                    handles.add(row["handle"])
                    counts[row["type"]] += 1
                    scopes[row["scope"]] += 1
                    issues.update(row["reasons"])
                    eligible += row["eligible"]
                    archive.write(_line(row))
            stage = "verify"
            if (
                len(handles) != item["text_count"]
                or digest(source) != sha
                or digest(image) != item["png_sha256"]
            ):
                raise ValueError("count or source mismatch")
            stage = "publish"
            output.seek(0)
            with dest.open("xb") as stream:
                shutil.copyfileobj(output, stream)
        return dict(
            **item,
            ok=True,
            sha256=digest(dest),
            types=counts,
            scopes=scopes,
            issues=issues,
            eligible=eligible,
            bytes=dest.stat().st_size,
        )
    except Exception as exc:
        return dict(id=sha, ok=False, stage=stage, error=type(exc).__name__)
    finally:
        logging.disable(previous)


def _source(root, row, kind):
    path = (root / row["paths"][kind][0]).resolve(strict=True)
    if not path.is_relative_to(root) or path.suffix.lower() != "." + kind:
        raise ValueError("unsafe path")
    return path


def build(root, p0, p1, p2, measurements, folder, workers=4):
    root = root.resolve(strict=True)
    if folder.resolve().is_relative_to(root):
        raise ValueError("output inside source tree")
    candidates, items = plan(p0, p1, p2, measurements)
    folder.mkdir(exist_ok=True, parents=True)
    target = folder / "plan.jsonl"
    if target.exists():
        if rows(target) != items:
            raise ValueError("plan mismatch")
    else:
        with target.open("xb") as stream:
            for item in items:
                stream.write(_line(item))
    (folder / "sheets").mkdir()
    jobs = [
        (_source(root, r, "dxf"), _source(root, r, "png"), folder, item)
        for r, item in zip(candidates, items, strict=True)
    ]
    jobs.sort(key=lambda j: (j[3]["split"] != "train", -j[0].stat().st_size))
    failed = 0
    with (folder / "index.jsonl").open("xb") as stream:
        for large in (False, True):
            group = [j for j in jobs if (j[0].stat().st_size >= 25_000_000) == large]
            if not group:
                continue
            with ProcessPoolExecutor(max_workers=1 if large else workers) as pool:
                for future in as_completed([pool.submit(_extract, j) for j in group]):
                    record = future.result()
                    failed += int(not record["ok"])
                    stream.write(_line(record))
                    stream.flush()
    if failed:
        raise ValueError(f"{failed} unsuccessful extractions")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "p0", "p1", "p2", "measurements", "folder"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--workers", type=int, default=4, choices=range(1, 5))
    build(**vars(parser.parse_args()))
