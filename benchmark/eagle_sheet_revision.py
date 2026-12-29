"""Check one six-terminal revision from registered bytes without a CAD session.

The host supplies the independent XML movements, binds the DWG digests and
readbacks to a dispatch, and for undo matches the plan to the prior rollback.
This checks the motion, native commands and observed graphical records. It
cannot establish file provenance, authorize a change or certify a database.
"""

import json
import math
import re
from decimal import Decimal
from hashlib import sha256

import eagle_sheet_pair as pair
import eagle_six_delta as delta
from cader_mcp.native_dimstyle import _one, _require
from cader_mcp.native_dxf import _fingerprint
from ezdxf.document import Drawing
from ezdxf.lldxf.tagger import binary_tags_loader


def _pretty(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode(
        "ascii"
    )


def _sha(data):
    return sha256(data).hexdigest()


def _check_moves(moves):
    """Recheck the shape and exact decimal lengths of the XML movements."""
    _require(type(moves) is tuple and len(moves) == 4)
    old, new, handles, changes = [], [], [], {}
    for i, move in enumerate(moves):
        _require(type(move) is delta._Move)
        h, side, axis = move.handle, move.side, move.axis
        _require(type(h) is str and re.fullmatch("[1-9A-F][0-9A-F]{0,15}", h))
        _require(all(type(v) is int and v in (0, 1) for v in (side, axis)))
        handles.append(h)
        for ends, dst in ((move.before, old), (move.after, new)):
            _require(type(ends) is tuple and len(ends) == 2)
            for p in ends:
                _require(type(p) is tuple and len(p) == 3)
                _require(all(type(v) is float and abs(v) <= 1e6 for v in p))
                _require(p[2].hex() == (0.0).hex())
            dst.append(tuple(tuple(Decimal(str(v)) for v in p[:2]) for p in ends))
        changes[i] = (
            "xy"[axis] + str(side + 1),
            old[i][side][axis],
            new[i][side][axis],
        )
    _require(delta.movements(handles, old, new, changes) == moves)


def _edits(moves):
    return [
        {
            "handle": m.handle,
            "expected": [list(p) for p in m.before],
            "endpoint": {("start", "end")[m.side]: list(m.after[m.side])},
        }
        for m in moves
    ]


def _proposal(moves, proposal, digest):
    # bind_endpoints can replace a stale but nearby expected point. Validate
    # the complete proposal independently before reconciling with the DWG.
    _check_moves(moves)
    delta.check_plan(moves, proposal)
    expected = _edits(moves)
    for op in expected:
        for point in (*op["expected"], *op["endpoint"].values()):
            point[2] = 0
    raw = _pretty(proposal)
    _require(raw == _pretty(expected) and _sha(raw) == digest)


def _commands(data, moves):
    """Decode all 48 fields, including the unique exact integer split."""
    _require(type(data) is bytes and 0 < len(data) <= 4096)
    fields = data.decode("ascii").split("\n")
    _require(len(fields) == 49 and fields[-1] == "")
    for i, move in enumerate(moves):
        row = fields[i * 12 : (i + 1) * 12]
        _require(row[:3] == [move.handle, "LINE", ("point", "last")[move.side]])
        for j, wanted in zip((3, 6, 9), move.after[move.side], strict=True):
            parts = row[j : j + 3]
            hi, lo, exp = map(int, parts)
            _require(list(map(str, (hi, lo, exp))) == parts)
            _require(-(1 << 31) <= hi < (1 << 31) and 0 <= lo < (1 << 26))
            _require(-1074 <= exp <= 0)
            num = (hi << 26) + lo
            _require(wanted.as_integer_ratio() == (num, 1 << -exp))
            _require(math.ldexp(float(num), exp).hex() == wanted.hex())


def _read(data, digest):
    sections = pair.chain._binary_sections(data, digest)
    index = pair.chain._inventory(sections, True)
    _require(index[3] == len(index[1]) == 176 and len(index[2]) == 934)
    _require(
        sum(
            _one(row, 2).casefold() == "defpoints"
            for row in sections["TABLES"]
            if row[0] == (0, "LAYER")
        )
        == 1
    )
    wires = [
        row
        for row in sections["ENTITIES"]
        if row[0] == (0, "LINE") and _one(row, 8) == "WIRE"
    ]
    _require(len(wires) == 325)
    for row in wires:
        _require(pair.chain._codes(row) == pair._COMMON + pair._FIELDS["LINE"])
        _require(row[3] == (100, "AcDbEntity") and row[5] == (100, "AcDbLine"))
    return sections, Drawing.load(binary_tags_loader(data, errors="strict"))


def _states(before, after, moves):
    # Compare raw group order and values before any reader normalization.
    # The dispatched objects are LINEs, so no derived text rebasing applies.
    pair._changes(before[0], after[0], moves)
    first, last = before[1], after[1]
    a, b = delta.capture(first), delta.capture(last)
    _require(delta.compare(a, b, moves) == 4)
    scope = {m.handle for m in moves}
    f, g = _fingerprint(first), _fingerprint(last)
    rest = _fingerprint(first, scope)
    _require(f[0] == g[0] == len(a.rows) == 2541 and f != g)
    _require(rest[0] == 2537 and rest == _fingerprint(last, scope))

    # Two disposable documents, independently replayed in opposite directions.
    # A reversible edit by itself does not prove it reached the expected point.
    inverse = delta.apply(first, moves)
    _require(delta.apply(last, inverse) == moves)
    for doc, target, seal in ((first, b, g), (last, a, f)):
        delta.compare(target, delta.capture(doc), ())
        _require(_fingerprint(doc) == seal and _fingerprint(doc, scope) == rest)
    return f[1], g[1], rest[1]


def _compact(digest, restore, moves):
    payload = {"sha256": digest, "restore": restore, "edits": _edits(moves)}
    return json.dumps(payload, separators=(",", ":"), allow_nan=False).encode("ascii")


def _receipt(moves, seals, source, result, plan, rollback, revision, undo):
    before, after, untouched = seals
    if undo:
        expected = _compact(source, after, moves)
    else:
        expected = _pretty({"sha256": source, "edits": _edits(moves)})
    _require(plan == expected)
    reverse = tuple(m.reverse() for m in moves)
    _require(rollback == _compact(result, before, reverse))
    receipt = {
        "before": before,
        "after": after,
        "scoped_entities": 4,
        "unchanged_entities": 2537,
        "unchanged_sha256": untouched,
        "synthetic_defpoints": False,
        "reexported_font_names": 0,
        "inverse_checked": True,
        "rollback_verified": undo,
        "rollback": {"file": "rollback.json", "sha256": _sha(rollback)},
    }
    _require(type(revision) is dict and _pretty(revision) == _pretty(receipt))


def inspect(
    moves: tuple,
    proposal: list,
    *,
    movement_digest: str,
    before: bytes,
    after: bytes,
    before_sha256: str,
    after_sha256: str,
    source_dwg_sha256: str,
    result_dwg_sha256: str,
    plan: bytes,
    plan_sha256: str,
    rollback: bytes,
    commands: bytes,
    revision: dict,
    undo: bool = False,
) -> dict:
    """Use forward XML moves and proposal even when checking an undo."""
    try:
        _require(type(undo) is bool)
        digests = (
            movement_digest,
            before_sha256,
            after_sha256,
            source_dwg_sha256,
            result_dwg_sha256,
            plan_sha256,
        )
        _require(
            all(type(d) is str and re.fullmatch("[0-9a-f]{64}", d) for d in digests)
        )
        _require(len(set(digests)) == len(digests))
        _require(
            all(type(b) is bytes and 0 < len(b) <= 16384 for b in (plan, rollback))
        )
        _require(_sha(plan) == plan_sha256)
        _proposal(moves, proposal, movement_digest)
        selected = tuple(m.reverse() for m in moves) if undo else moves
        _commands(commands, selected)
        a = _read(before, before_sha256)
        b = _read(after, after_sha256)
        bound = pair.replay.projection.bind_endpoints((b if undo else a)[1], proposal)
        delta.check_plan(moves, bound)
        _require(_pretty(bound) == _pretty(_edits(moves)))
        seals = _states(a, b, selected)
        _receipt(
            selected,
            seals,
            source_dwg_sha256,
            result_dwg_sha256,
            plan,
            rollback,
            revision,
            undo,
        )
        return {
            "undo": undo,
            "changed_endpoints": 4,
            "command_fields": 48,
            "checked_coordinates": 12,
            "entities": 2541,
            "unchanged_entities": 2537,
            "unchanged_wires": 321,
            "inverse_verified": True,
            "review_only": True,
            "complete_database": False,
            "engineering_verified": False,
            "write_authorized": False,
        }
    except Exception:  # noqa: BLE001 - raw parsing failures can include private fields
        raise ValueError("unverified sheet revision") from None
