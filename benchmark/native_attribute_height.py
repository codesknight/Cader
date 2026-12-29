"""Only the AcDbText height of selected synthetic ATTDEF and ATTRIB records.

The caller separately pins a pre-export height inventory and the original
chain and value witnesses. Heights are positive binary64 values. A height
is comparable only at the same typed identity and membership position.
No document loading, native fallback, display or losslessness claims.
"""

import json
from hashlib import sha256
from math import isfinite

from cader_mcp.native_dimstyle import _handle, _one, _require, _sections
from cader_mcp.native_witness_fields import _binary64, _unique

if __package__:
    from . import native_attribute_values as fields
else:
    import native_attribute_values as fields

_LIMITS = {**fields._LIMITS, "scope": "synthetic_attribute_height"}
_CLASSES = {"ATTDEF": "AcDbAttributeDefinition", "ATTRIB": "AcDbAttribute"}


def _height(number):
    _require(type(number) is float and isfinite(number) and number > 0)
    return number.hex()


def _selection(data, pin, source, values_pin):
    _require(type(data) is bytes and 0 < len(data) <= 65536)
    _require(type(pin) is str and sha256(data).hexdigest() == pin and source != pin)
    obj = json.loads(
        data.decode("utf8"), object_pairs_hook=_unique, parse_float=_binary64
    )
    _require(
        obj.keys() == {"schema", "basis", "source_sha256", "values_sha256", "records"}
    )
    _require(obj["schema"] == "cader.synthetic-attribute-height.v1")
    _require(obj["basis"] == "synthetic_fixture" and obj["source_sha256"] == source)
    _require(obj["values_sha256"] == values_pin)
    rows = obj["records"]
    _require(type(rows) is list and 1 <= len(rows) <= 256)
    selected = {}
    for item in rows:
        _require(item.keys() == {"handle", "kind", "height"})
        h = _handle(item["handle"])
        _require(h not in selected and item["kind"] in _CLASSES)
        selected[h] = item["kind"], _height(item["height"])
    return selected


def _slots(records, children):
    slots = {
        h: (kind, r["owner"], r["position"])
        for h, (kind, r) in records.items()
        if kind == "ATTDEF"
    }
    slots.update(
        {
            h: (r.kind, r.physical_owner, r.sequence_parent, r.position)
            for h, r in children.items()
            if r.kind == "ATTRIB"
        }
    )
    return slots


def _differences(data, selected, prior):
    slots = _slots(fields._observed(data), fields.chain._observed(data).children)
    sections, _ = _sections(data, False)
    seen, errors = set(), {}
    for section, kind in (("BLOCKS", "ATTDEF"), ("ENTITIES", "ATTRIB")):
        for row in sections[section]:
            if row[0] != (0, kind):
                continue
            h = _one(row, 5)
            if h not in selected:
                continue
            _require(h not in seen and prior[h] == slots[h] and selected[h][0] == kind)
            seen.add(h)
            # Both enclosing subclasses and the sole height slot are explicit.
            _require(row[5] == (100, "AcDbText") and row[11] == (100, _CLASSES[kind]))
            _require(fields.chain._codes(row[6:11]) == (10, 20, 30, 40, 1))
            actual = _height(_one(row, 40))
            if actual != selected[h][1]:
                errors[h] = actual
    _require(seen == selected.keys())
    return errors


def compare(
    left: bytes, right: bytes, *, heights: bytes, pinned_heights_sha256: str, **pins
) -> dict:
    """Accept the same pins as native_attribute_values.compare, plus heights.

    The additional UTF-8 fixture binds source_sha256 and values_sha256.
    Each selected record supplies kind, handle and height. Results cover
    only these heights. Missing, invalid or misplaced records refuse the pair.
    """
    try:
        source = pins["left_source_sha256"]
        values_pin = pins["pinned_values_sha256"]
        selected = _selection(heights, pinned_heights_sha256, source, values_pin)
        _require(fields.compare(left, right, **pins)["status"] == "compared")
        # Reuse the validated inventories without relying on a document loader.
        chain_pin = pins["pinned_witness_sha256"]
        chain = fields.chain._expected(
            pins["witness"],
            chain_pin,
            source,
            pins["right_source_sha256"],
            pins["left_sha256"],
            pins["right_sha256"],
        )
        records = fields._expected(pins["values"], values_pin, source, chain_pin, chain)
        prior = _slots(records, chain.children)
        a = _differences(left, selected, prior)
        b = _differences(right, selected, prior)
        summary = {}
        for kind in _CLASSES:
            chosen = {h for h, (k, _) in selected.items() if k == kind}
            common = chosen & a.keys() & b.keys()
            summary[kind] = {
                "checked": len(chosen),
                "left_changed": len(chosen & a.keys()),
                "right_changed": len(chosen & b.keys()),
                "both_changed": len(common),
                "same_wrong_values": sum(a[h] == b[h] for h in common),
            }
        return {**_LIMITS, "status": "compared", "by_kind": summary}
    except Exception:  # noqa: BLE001 - never expose raw records or error messages.
        return {**_LIMITS, "status": "refused"}
