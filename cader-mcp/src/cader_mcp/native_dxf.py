"""DXF document operations. Preserve the drawing, never rebuild from a view or raster."""

import hashlib
import math
import shutil
import tempfile
from pathlib import Path

from .native_dxf_view import anchor, describe, editable, members, tables

__all__ = ["describe", "native_copy", "write_verified"]


def _fingerprint(doc):
    """Canonical export attributes, including polyline vertices, attached attributes and XDATA.

    Use optional=False to compare the same semantics when a DXF writer omits
    default tags (e.g. zero constant width). Never round the native coordinates.
    """
    from ezdxf.lldxf.tagwriter import TagCollector

    digest = hashlib.sha256()
    count = 0
    meta = tables(doc)
    legacy = doc.dxfversion == "AC1009"
    if legacy:
        # R12 has no block records or unit field. Their table handles are
        # synthesized on load. Retain all actual entity handles below.
        meta.pop("units")
        for table in meta["layouts"] + meta["blocks"]:
            table.pop("handle")
    digest.update(repr(meta).encode("utf8", "surrogatepass"))
    for block in doc.blocks:
        digest.update(
            repr((block.name, None if legacy else block.block_record_handle)).encode(
                "utf8", "surrogatepass"
            )
        )
        for e in block:
            tags = TagCollector(dxfversion=doc.dxfversion, optional=False)
            e.export_dxf(tags)
            if not tags.tags:
                raise ValueError("unexportable DXF entity")
            values = tags.tags
            if e.dxftype() in ("INSERT", "POLYLINE"):
                values = _linked_tags(e, values)
            digest.update(repr((e.dxf.handle, values)).encode("utf8", "surrogatepass"))
            count += 1
            if e.dxftype() == "INSERT":
                count += len(e.attribs)
    return count, digest.hexdigest()


def _linked_tags(e, tags):
    # ezdxf assigns linked entities to their INSERT/POLYLINE or the enclosing
    # layout depending on creation vs reload. The stream retains the actual
    # parent, child handles, order, reactors and all auxiliary references.
    subentity = False
    result = []
    for code, value in tags:
        if code == 0:
            subentity = value in ("ATTRIB", "VERTEX", "SEQEND")
        if code == 100:
            subentity = False
        if subentity and code == 330 and value in (e.dxf.handle, e.dxf.owner):
            value = e.dxf.handle
        result.append((code, value))
    return result


def _point(value):
    if (
        not isinstance(value, list)
        or len(value) not in (2, 3)
        or any(type(n) not in (int, float) or not math.isfinite(n) for n in value)
    ):
        raise ValueError("expected finite coordinates")
    return [*value, 0.0] if len(value) == 2 else value


def _edit(doc, edits):
    if not isinstance(edits, list) or len(edits) > 5000:
        raise ValueError("invalid edit list")
    keys = set()
    for cmd in edits:
        if not isinstance(cmd, dict) or set(cmd) not in (
            {"handle", "expected", "text"},
            {"handle", "expected", "move"},
        ):
            raise ValueError("invalid edit")
        key = cmd["handle"]
        if not isinstance(key, str) or key in keys or not key:
            raise ValueError("invalid or repeated handle")
        keys.add(key)
    targets = {e.dxf.handle: (e, parent) for e, parent in members(doc) if e.dxf.handle in keys}
    if keys != set(targets):
        raise ValueError("unknown handle")
    for e, _ in targets.values():
        if e.dxftype() == "INSERT" and any(a.dxf.handle in keys for a in e.attribs):
            raise ValueError("overlapping INSERT and attribute edits")
    for cmd in edits:
        e, parent = targets[cmd["handle"]]
        permitted = editable(e, parent)
        if "text" in cmd:
            new = cmd["text"]
            if (
                "text" not in permitted
                or e.dxf.text != cmd["expected"]
                or not isinstance(new, str)
                or not new.strip()
                or not new.isprintable()
                or len(new) > 255
                or any(c in new for c in ("\\", "{", "}", "%%", "%<", ">%"))
            ):
                raise ValueError("unsafe or stale text edit")
            e.dxf.text = new
            if e.dxf.text != new:
                raise ValueError("unrepresentable text")
        else:
            current = anchor(e)
            if "move" not in permitted or current is None or current != _point(cmd["expected"]):
                raise ValueError("unsafe or stale anchor edit")
            delta = _point(cmd["move"])
            proposed = [a + b for a, b in zip(current, delta, strict=True)]
            if not all(map(math.isfinite, proposed)) or proposed == current:
                raise ValueError("invalid translation")
            e.translate(*delta)
            moved = anchor(e)
            if moved is None or math.dist(moved, proposed) > 1e-8:
                raise ValueError("anchor mismatch")


def write_verified(doc, dest: Path):
    """Publish a new DXF only after a separate parse has verified the model."""
    return _save(doc, dest)


def _save(doc, dest, source=None, edits=None):
    import ezdxf
    from ezdxf.lldxf.const import DXFValueError

    from . import native_legacy

    dest = Path(dest)
    if dest.suffix.lower() != ".dxf":
        raise ValueError("expected DXF destination")
    if dest.exists() or dest.is_symlink():
        raise FileExistsError("destination already exists")
    original = _fingerprint(doc)
    fallback = False
    with tempfile.TemporaryDirectory(dir=dest.parent) as scratch:
        file = Path(scratch) / "candidate.dxf"
        try:
            with file.open("x", encoding=doc.output_encoding, errors="dxfreplace") as stream:
                doc.write(stream)
        except DXFValueError as error:
            if not (source and edits and native_legacy.missing_arrow(doc, error)):
                raise
            native_legacy.patch_text(doc, source, file, edits)
            fallback = True
        other = ezdxf.readfile(file)
        if fallback:
            native_legacy.check_targets(other, edits)
        if _fingerprint(other) != original:
            raise ValueError("native DXF readback mismatch")
        with file.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
            stream.seek(0)
            with dest.open("xb") as out:
                shutil.copyfileobj(stream, out)
        with dest.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError("published DXF mismatch")
    result = dict(verified=True, count=original[0], sha256=digest, edits=0)
    if fallback:
        result["method"] = "legacy-text-patch"
    return result


def native_copy(source: Path, dest: Path, edits: list[dict] | None = None):
    import ezdxf

    from .native_dim_arrows import restore_dim_arrows

    source = Path(source)
    if not source.is_file() or source.suffix.lower() != ".dxf":
        raise ValueError("expected DXF source")
    doc = ezdxf.readfile(source)
    restore_dim_arrows(doc, source)
    if edits is not None:
        _edit(doc, edits)
    result = _save(doc, dest, source, edits)
    result["edits"] = len(edits or ())
    return result
