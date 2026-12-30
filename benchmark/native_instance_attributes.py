"""Observe declaration-free EAGLE instance attributes in two registered streams.

Caller pins come from an external record of the ASCII SAVEAS and a DXFOUT
of that same DWG. The initial and subsequent exports may have different
bytes. This reader never opens a DWG, infers a default, or grants the more
general member/declaration checks a pass.
"""

import json
import re
from collections import Counter
from hashlib import sha256

from cader_mcp import native_dwg as dwg
from cader_mcp import native_snapshot_coverage as coverage
from cader_mcp.native_dimstyle import _LIMIT, _one, _require

if __package__:
    from . import eagle_native_chain as chain
else:
    import eagle_native_chain as chain


_GUID = re.compile(r"\{[0-9A-Fa-f]{8}(?:-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}\}")
_BOUNDARY = {
    **coverage._BOUNDARY,
    "scope": "instance_attributes",
    "geometry_verified": False,
    "visibility_verified": False,
    "declarations_verified": False,
    "member_order_verified": False,
    "lossless_verified": False,
    "defaults": "unknown",
    "overrides": "unknown",
}


def _bind(data, pin, limit):
    _require(type(data) is bytes and 0 < len(data) <= limit)
    _require(type(pin) is str and sha256(data).hexdigest() == pin)


def _unique(items):
    result = dict(items)
    _require(len(result) == len(items))
    return result


def _receipt(raw, pin, expected):
    _bind(raw, pin, 1 << 20)
    actual = json.loads(raw.decode("utf8"), object_pairs_hook=_unique)
    # Reject extra fields, duplicates and type aliases such as true == 1.
    _require(
        json.dumps(actual, sort_keys=True, allow_nan=False)
        == json.dumps(expected, sort_keys=True)
    )


def _header(row):
    values = []
    for key in ("$FINGERPRINTGUID", "$VERSIONGUID"):
        (start,) = (
            i for i, (k, v) in enumerate(row) if k == 9 and v.strip().upper() == key
        )
        code, value = row[start + 1]
        _require(row[start] == (9, key) and code == 2 and _GUID.fullmatch(value))
        _require(start + 2 == len(row) or row[start + 2][0] == 9)
        _require(value != "{00000000-0000-0000-0000-000000000000}")
        values.append(value.upper())
    return values


def _profile(sections, native):
    # Both raw representations need the entire adjacent chain, with
    # different 330 conventions and the original ordered attribute slots.
    inventory = chain._inventory(sections, native)
    _, definitions, _, count = inventory
    _require(count == len(definitions))
    _require(
        all(name.isprintable() and not name.startswith("*") for name in definitions)
    )
    _require(
        list(definitions)
        == [_one(r, 2) for r in sections["ENTITIES"] if r[0][1] == "INSERT"]
    )
    for rows in sections.values():
        _require(all(row[0][1].strip().upper() != "ATTDEF" for row in rows))
    for row in sections["BLOCKS"]:
        if not native:
            _require(not any(k in (67, 410) for k, _ in row))
        if row[0][1] == "BLOCK":
            _require(_one(row, 70) == (0 if native else "0"))
            _require(
                _one(row, 1) == ""
                and all(chain._number(_one(row, k)) == 0 for k in (10, 20, 30))
            )
    for index, row in enumerate(sections["ENTITIES"]):
        _require(not any(k in (67, 410) for k, _ in row))
        if row[0][1] == "ATTRIB":
            _require(_one(row, 2) == "REF" and _one(row, 8) == "REF")
            parent = sections["ENTITIES"][index - 1]
            _require(chain._signature(row[6:9]) == chain._signature(parent[8:11]))
    return inventory, _symbols(sections, count)


def _symbols(sections, count):
    # Check both registries behind the layout and symbol counts in the
    # read receipt. An extra text style must not be hidden by a constant.
    result = {}
    for kind, size in (("STYLE", 1), ("LAYER", 8), ("BLOCK_RECORD", count + 2)):
        rows = [r for r in sections["TABLES"] if r[0][1] == kind]
        _require(len(rows) == size)
        result[kind] = [(_one(r, 5), _one(r, 2)) for r in rows]
        if kind == "BLOCK_RECORD":
            _require(
                [_one(r, 2) for r in rows]
                == [_one(r, 2) for r in sections["BLOCKS"] if r[0][1] == "BLOCK"]
            )
            _require(
                all(
                    [str(_one(r, k)) for k in (70, 280, 281)] == ["0", "1", "0"]
                    for r in rows
                )
            )
            result["layout_keys"] = [_one(r, 340) for r in rows]
    return result


def _pair(source, native, digest):
    summary = coverage.inspect(native, sha256=digest)
    _require(summary["status"] == "counted" and not summary["incomplete"])
    _require(summary["received_bytes_verified"] and not summary["unresolved"])
    fp, version = _header(next(chain._text_rows(source)))
    new_fp, new_version = _header(next(chain.wire.checked_rows(native, None)))
    _require(fp == new_fp and len({fp, version, new_version}) == 3)
    left = chain._ascii_sections(source)
    right = chain._binary_sections(native, digest)
    (style,) = (r for r in right["OBJECTS"] if r[0][1] == "ACDBPLACEHOLDER")
    _require(len(style) == 3)
    inventory, symbols = _profile(left, False)
    _require((inventory, symbols) == _profile(right, True))
    for section in ("BLOCKS", "ENTITIES"):
        for a, b in zip(left[section], right[section], strict=True):
            _require(
                a[0] == b[0] and _one(a, 5) == _one(b, 5) and _one(a, 8) == _one(b, 8)
            )
            if a[0][1] != "ATTRIB":
                _require(_one(a, 330) == _one(b, 330))
    return right, inventory[3]


def _survey(sections, survey):
    # This profile has model roots only. Individual children and definition
    # members are excluded from the direct-layout survey, not the inventory.
    top = {
        _one(r, 5): r[0][1]
        for r in sections["ENTITIES"]
        if r[0][1] not in ("ATTRIB", "SEQEND")
    }
    lines = survey.decode("ascii").replace("\r\n", "\n").split("\n")
    _require(lines[:1] == ["source.dwg"] and lines[-2:] == ["END", ""])
    _require(len(lines) == len(top) + 3)
    _require(set(lines[1:-2]) == {f"{k}:{v}" for k, v in top.items()})
    return dict(Counter(top.values()))


def inspect(
    source: bytes,
    native: bytes,
    *,
    source_sha256: str,
    native_sha256: str,
    dwg_sha256: str,
    saved_native_sha256: str,
    save_receipt: bytes,
    save_receipt_sha256: str,
    read_receipt: bytes,
    read_receipt_sha256: str,
    survey: bytes,
) -> dict:
    """Return aggregate observations only. Host registration remains essential."""
    try:
        _bind(source, source_sha256, _LIMIT)
        _bind(native, native_sha256, _LIMIT)
        for pin in (dwg_sha256, saved_native_sha256):
            _require(type(pin) is str and re.fullmatch("[a-f0-9]{64}", pin))
        _require(len({source_sha256, native_sha256, dwg_sha256}) == 3)
        _require(saved_native_sha256 not in (source_sha256, dwg_sha256))
        _require(type(survey) is bytes and 0 < len(survey) <= 1 << 20)
        sections, count = _pair(source, native, native_sha256)
        types = Counter(
            row[0][1]
            for name in ("BLOCKS", "ENTITIES")
            for row in sections[name]
            if row[0][1] not in ("BLOCK", "ENDBLK", "SEQEND")
        )
        labels = sum(types[k] for k in dwg.LABELS)
        _receipt(
            save_receipt,
            save_receipt_sha256,
            {
                "source": source_sha256,
                "dwg": dwg_sha256,
                "dxf": saved_native_sha256,
                "reopened": True,
                "original_unchanged": True,
                "checked": types.total(),
                "labels": labels,
                "editable_geometry": sum(types[k] for k in dwg.CORE),
                "excluded_viewports": 0,
                "omitted_ttf_files": 0,
            },
        )
        _receipt(
            read_receipt,
            read_receipt_sha256,
            {
                "source": dwg_sha256,
                "dxf": native_sha256,
                "survey": sha256(survey).hexdigest(),
                "original_unchanged": True,
                "native_top_level": _survey(sections, survey),
                "database": {
                    "layouts": 2,
                    "block_records": count + 2,
                    "layers": 8,
                    "styles": 1,
                    "types": dict(types),
                    "entities": types.total(),
                    "labels": labels,
                },
            },
        )
        return {
            **_BOUNDARY,
            "status": "observed",
            "matched_instances": count,
            "ascii_layout_owners": count,
            "native_insert_owners": count,
            "hidden_instance_flags": count,
            "observed_attdefs": 0,
        }
    except Exception:  # noqa: BLE001 - no drawing, receipt or parser details
        return {**_BOUNDARY, "status": "refused"}
