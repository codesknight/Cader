"""Recover underscored custom arrows from original handles, or opt in to legacy aliases."""

from collections import defaultdict
from pathlib import Path

CODES = {341: "dimldrblk", 342: "dimblk", 343: "dimblk1", 344: "dimblk2"}
LEGACY = {5: "dimblk", 6: "dimblk1", 7: "dimblk2"}


def _original(path):
    from ezdxf.lldxf.tagger import ascii_tags_loader, binary_tags_loader

    values = defaultdict(list)
    with Path(path).open("rb") as stream:
        binary = stream.read(22).startswith(b"AutoCAD Binary DXF")
    with Path(path).open(encoding="ascii", errors="replace") as stream:
        tags = binary_tags_loader(Path(path).read_bytes()) if binary else ascii_tags_loader(stream)
        current = False
        handle = None
        for tag in tags:
            if tag.code == 0:
                if tag.value == "ENDSEC" and values:
                    break
                current = tag.value == "DIMSTYLE"
                handle = None
            elif current:
                if tag.code == 105:
                    handle = str(tag.value).strip().upper()
                elif handle and tag.code in CODES:
                    values[handle, CODES[tag.code]].append(str(tag.value).strip().upper())
                elif handle and tag.code in LEGACY:
                    values[handle, "legacy_" + LEGACY[tag.code]].append(str(tag.value).strip())
    return values


def restore_dim_arrows(doc, path, *, allow_legacy=False):
    """Handle the ezdxf normalization of '_CUSTOM' to 'CUSTOM' on loading.

    By default the raw 105 and 341..344 tags must prove the mapping. The
    offline corpus trial can explicitly allow a weaker R2000 name-only
    inference when the original name has no definition and the exact
    underscored alternative exists. Never introduce a new definition.
    """
    from ezdxf.entities.dimstyle import ARROWS

    original = None
    count = 0
    for style in doc.dimstyles:
        for attr in CODES.values():
            name = style.dxf.get(attr)
            if not name or ARROWS.is_acad_arrow(name):
                continue
            block = doc.blocks.get("_" + name)
            if block is None:
                continue
            if original is None:
                original = _original(path)
            handle = style.dxf.handle.upper()
            link = original.get((handle, attr))
            alias = (
                allow_legacy
                and link is None
                and doc.dxfversion == "AC1015"
                and name not in doc.blocks
                and name.isascii()
                and original.get((handle, "legacy_" + attr)) == [name]
            )
            if link == [block.block_record_handle.upper()] or alias:
                style.dxf.set(attr, block.name)
                count += 1
    return count
