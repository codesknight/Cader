"""Freeze labelled definition outlines from a separate reference DXF for local review."""

import argparse
import hashlib
import json
from pathlib import Path

import ezdxf
from cader_mcp.engineering import _unique_fields
from cader_mcp.native_equipment import EquipmentIndex, Prototype, outline_key


def compile_catalog(source, labels):
    if source.suffix.lower() != ".dxf" or not source.is_file() or source.is_symlink():
        raise ValueError("expected a local DXF library")
    if not isinstance(labels, dict) or set(labels) != {"family", "sha256", "blocks"}:
        raise ValueError("expected labelled reference library")
    names = labels["blocks"]
    if not isinstance(names, dict) or not names:
        raise ValueError("missing block labels")
    if len({name.casefold() for name in names}) != len(names):
        raise ValueError("duplicate block labels")

    def check():
        with source.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != labels["sha256"]:
                raise ValueError("library digest mismatch")

    check()
    doc = ezdxf.readfile(source)
    rows = []
    for name, category in names.items():
        block = doc.blocks.get(name)
        if block is None or block.is_any_layout or block.block.dxf.flags & 12:
            raise ValueError("missing or external symbol")
        rows.append(
            {
                "family": labels["family"],
                "category": category,
                "outline": outline_key(block),
            }
        )
    EquipmentIndex(Prototype(**row) for row in rows)
    check()
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library", type=Path)
    parser.add_argument("labels", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    labels = json.loads(
        args.labels.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique_fields
    )
    result = compile_catalog(args.library, labels)
    with args.output.open("x", encoding="utf8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
