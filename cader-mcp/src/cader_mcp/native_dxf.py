"""DXF document operations. Preserve the drawing, never rebuild from a view or raster."""

import hashlib
import shutil
import tempfile
from pathlib import Path

from . import native_revision
from .native_dxf_view import describe, tables

__all__ = ["describe", "native_copy", "write_verified"]


def _fingerprint(doc, excluded=(), *, synthetic_defpoints=False):
    """Canonical export attributes, including polyline vertices, attached attributes and XDATA.

    Use optional=False to compare the same semantics when a DXF writer omits
    default tags (e.g. zero constant width). Never round the native coordinates.
    """
    from ezdxf.lldxf.tagwriter import TagCollector

    digest = hashlib.sha256()
    count = 0
    meta = tables(doc)
    if synthetic_defpoints:
        # A DWG DXFOUT without a Defpoints layer gets an ezdxf-generated
        # handle on import. Only that invented ID is not part of the source.
        for layer in meta["layers"]:
            if layer["name"].casefold() == "defpoints":
                layer["handle"] = None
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
            if e.dxf.handle in excluded:
                continue
            tags = TagCollector(dxfversion=doc.dxfversion, optional=False)
            e.export_dxf(tags)
            if not tags.tags:
                raise ValueError("unexportable DXF entity")
            values = tags.tags
            if e.dxftype() in ("INSERT", "POLYLINE"):
                values = _linked_tags(e, values)
            if e.dxftype() == "INSERT" and any(a.dxf.handle in excluded for a in e.attribs):
                values = _without_attributes(values, excluded)
            digest.update(repr((e.dxf.handle, values)).encode("utf8", "surrogatepass"))
            count += 1
            if e.dxftype() == "INSERT":
                count += sum(a.dxf.handle not in excluded for a in e.attribs)
    return count, digest.hexdigest()


def _without_attributes(tags, excluded):
    """Keep the parent INSERT, sibling ATTRIBs and SEQEND in the untouched digest."""
    retained = []
    offset, kind = 0, None
    discard = False
    for code, value in tags:
        if code == 0:
            offset = len(retained)
            kind = value
            discard = False
        if kind == "ATTRIB" and code == 5 and value in excluded:
            del retained[offset:]
            discard = True
        if not discard:
            retained.append((code, value))
    return retained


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


def write_verified(doc, dest: Path):
    """Publish a new DXF only after a separate parse has verified the model."""
    return _save(doc, dest)


def _retain_block_flags(file, previous, doc):
    """Preserve a source BLOCK's stale ATTDEF hint on the scratch export only.

    ezdxf recomputes bit 2 at export, including for unreferenced blocks.
    Only undo that specific clearing. Keep all fingerprint checks intact.
    """
    from .native_legacy import _records

    pending = {}
    for block in doc.blocks:
        handle = block.block.dxf.handle
        old = previous.get(handle)
        if old is not None and old & 2 and block.block.dxf.flags == old - 2:
            pending[handle.encode("ascii")] = old
    if not pending:
        return
    corrected = file.with_suffix(".preserved")
    with file.open("rb") as stream, corrected.open("xb") as out:
        for record in _records(stream):
            if record[0][0] == 0 and record[0][2].strip() == b"BLOCK":
                handles = [raw.strip() for code, _, raw in record if code == 5]
                if len(handles) == 1 and handles[0] in pending:
                    original = pending.pop(handles[0])
                    indices = [i for i, tag in enumerate(record) if tag[0] == 70]
                    if len(indices) != 1 or int(record[indices[0]][2]) != original - 2:
                        raise ValueError("unexpected exported BLOCK flags")
                    code, prefix, raw = record[indices[0]]
                    end = b"\r\n" if raw.endswith(b"\r\n") else b"\n"
                    record[indices[0]] = code, prefix, str(original).encode("ascii") + end
            for _, prefix, raw in record:
                out.write(prefix)
                out.write(raw)
    if pending:
        raise ValueError("missing exported BLOCK")
    corrected.replace(file)


def _save(doc, dest, source=None, edits=None, revision=None):
    import ezdxf
    from ezdxf.lldxf.const import DXFValueError

    from . import native_legacy
    from .native_block_index import require_writable

    require_writable(doc)
    dest = Path(dest)
    if dest.suffix.lower() != ".dxf":
        raise ValueError("expected DXF destination")
    if dest.exists() or dest.is_symlink():
        raise FileExistsError("destination already exists")
    original = _fingerprint(doc)
    if revision and revision.restore is not None and revision.restore != original[1]:
        raise ValueError("restored entity fingerprint mismatch")
    fallback = False
    with tempfile.TemporaryDirectory(dir=dest.parent) as scratch:
        file = Path(scratch) / "candidate.dxf"
        previous = {
            b.block.dxf.handle: b.block.dxf.flags
            for b in doc.blocks
            if source and b.block.dxf.handle and not b.is_any_layout
        }
        try:
            with file.open("x", encoding=doc.output_encoding, errors="dxfreplace") as stream:
                doc.write(stream)
        except DXFValueError as error:
            if not (source and edits and native_legacy.missing_arrow(doc, error)):
                raise
            native_legacy.patch_text(doc, source, file, edits)
            fallback = True
        if previous and not fallback:
            _retain_block_flags(file, previous, doc)
        other = ezdxf.readfile(file)
        require_writable(other)
        if fallback:
            native_legacy.check_targets(other, edits)
        if _fingerprint(other) != original:
            raise ValueError("native DXF readback mismatch")
        if revision:
            if _fingerprint(other, revision.handles) != revision.untouched:
                raise ValueError("unselected DXF entities changed")
            # Run the inverse on the separately parsed candidate, never the source.
            targets, handles = native_revision.targets_for(other, revision.inverse)
            if handles != revision.handles:
                raise ValueError("rollback scope changed")
            native_revision.apply(targets, revision.inverse)
            if _fingerprint(other) != revision.before:
                raise ValueError("DXF edit cannot be reversed exactly")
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
    if revision:
        result["revision"] = dict(
            before=revision.before[1],
            after=original[1],
            scoped_entities=len(revision.handles),
            unchanged_entities=revision.untouched[0],
            unchanged_sha256=revision.untouched[1],
            inverse_checked=True,
            rollback_verified=bool(revision.restore),
        )
    return result


def native_copy(
    source: Path, dest: Path, edits: list[dict] | None = None, *, restore=None, rollback=None
):
    import ezdxf

    from .native_block_index import require_writable
    from .native_dim_arrows import restore_dim_arrows

    source = Path(source)
    if not source.is_file() or source.suffix.lower() != ".dxf":
        raise ValueError("expected DXF source")
    doc = ezdxf.readfile(source)
    require_writable(doc)
    restore_dim_arrows(doc, source)
    revision = None
    if edits is not None:
        targets, handles = native_revision.targets_for(doc, edits)
        before = _fingerprint(doc)
        untouched = _fingerprint(doc, handles)
        revision = native_revision.Revision(
            handles, before, untouched, native_revision.apply(targets, edits), restore
        )
        if rollback:
            revision.check_plan(rollback)
    elif restore or rollback:
        raise ValueError("a revision requires edits")
    result = _save(doc, dest, source, edits, revision)
    if rollback:
        revision.publish(rollback, result)
    result["edits"] = len(edits or ())
    return result
