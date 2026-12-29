"""Bound six-terminal sheet review after two independent zero-edit saves.

The caller binds each byte string to its own registered source or CAD receipt,
and supplies independently registered text roles and the local calibration.
This module has no path, CAD command, edit plan or permission input. The two
native streams are observations, not a recorded repair and undo.
"""

from collections import Counter
from hashlib import sha256
from io import StringIO
from math import nextafter

import eagle_native_chain as chain
import eagle_panel_text as panels
import eagle_sheet_support as support
import eagle_sheet_text as text
import eagle_six_delta as delta
import eagle_six_replay as replay
import ezdxf
from cader_mcp.native_dimstyle import _one, _require
from cader_mcp.native_dwg import _verify
from ezdxf.document import Drawing
from ezdxf.lldxf.tagger import binary_tags_loader

_COMMON = (0, 5, 330, 100, 8, 100)
_FIELDS = {
    "LINE": (10, 20, 30, 11, 21, 31),
    "CIRCLE": (10, 20, 30, 40),
    "POINT": (10, 20, 30),
    "SOLID": (10, 20, 30, 11, 21, 31, 12, 22, 32, 13, 23, 33),
    "LWPOLYLINE": (90, 70, 10, 20, 42, 10, 20),
}
_COUNTS = {
    "BLOCKS": {"LINE": 1133, "SOLID": 60, "POINT": 4, "CIRCLE": 10, "LWPOLYLINE": 16},
    "ENTITIES": {"LINE": 333, "CIRCLE": 85},
}
# The pinned source and two independent native streams exhibited this exact
# population. Changes elsewhere, including a single step on a wire, fail.
_DRIFT = {"LINE": (94, 100), "SOLID": (6, 12), "LWPOLYLINE": (6, 6)}


def _geometry_row(original, native, *, block, conversions):
    """Match all fields in order. Repeated vertices must retain their positions."""
    kind = original[0][1]
    _require(
        original[0] == (0, kind) and chain._codes(original) == _COMMON + _FIELDS[kind]
    )
    if kind == "LWPOLYLINE":
        _require(block and original[6:8] == [(90, "2"), (70, "0")])
        _require(
            native[8][0] == 43 and chain._number(native[8][1]).hex() == (0.0).hex()
        )
        native = native[:8] + native[9:]
    changed = []
    for pos, ((code, a), (other, b)) in enumerate(zip(original, native, strict=True)):
        _require(code == other)
        if pos < 6 or code in (70, 90):
            _require(a == str(b))
            continue
        x, y = chain._number(a), chain._number(b)
        if block:
            # Pin every occurrence, including unchanged endpoints. A single
            # changed repeat must not disappear into population-level totals.
            _require(conversions.setdefault(x.hex(), y.hex()) == y.hex())
        if x.hex() == y.hex():
            continue
        _require(block and original[4] == (8, "0"))
        _require(x != y and nextafter(x, y) == y and abs(x - y) <= 1e-12)
        if kind == "LWPOLYLINE":
            # Only the registered near-semicircular bulges rounded to unity.
            _require(code == 42 and abs(y) == 1 and abs(x) < 1)
        else:
            _require(
                (kind == "LINE" and code in (10, 11, 20, 21) and y < x)
                or (kind == "SOLID" and code in (10, 12, 20, 21) and abs(y) < abs(x))
            )
        changed.append((pos, x.hex(), y.hex()))
    return tuple(changed)


def _geometry(before, after):
    drift = {}
    conversions = {}
    totals = Counter()
    fields = Counter()
    for section, expected in _COUNTS.items():
        counts = Counter()
        for old, new in zip(before[section], after[section], strict=True):
            kind = old[0][1]
            _require(new[0] == old[0] and _one(old, 5) == _one(new, 5))
            if kind not in _FIELDS:
                _require(
                    kind in ("BLOCK", "ENDBLK", "INSERT", "ATTRIB", "SEQEND", "TEXT")
                )
                continue
            counts[kind] += 1
            changed = _geometry_row(
                old, new, block=section == "BLOCKS", conversions=conversions
            )
            if changed:
                drift[_one(old, 5)] = changed
                totals[kind] += 1
                fields[kind] += len(changed)
        _require(counts == expected)
    _require({k: (v, fields[k]) for k, v in totals.items()} == _DRIFT)
    _require(
        len(conversions) == 93 and sum(x != y for x, y in conversions.items()) == 8
    )
    return drift


def _typed(value):
    return value.hex() if type(value) is float else value


def _changes(first, second, moves):
    """Check raw same-stage reads before decoding can normalize a field."""
    expected = {m.handle: m for m in moves}
    _require(len(expected) == len(moves) == 4)
    for name in ("TABLES", "BLOCKS", "ENTITIES"):
        for old, new in zip(first[name], second[name], strict=True):
            differences = []
            for (code, x), (other, y) in zip(old, new, strict=True):
                _require(code == other and type(x) is type(y))
                if _typed(x) != _typed(y):
                    differences.append((code, x, y))
            if not differences:
                continue
            _require(
                name == "ENTITIES" and old[0] == (0, "LINE") and _one(old, 8) == "WIRE"
            )
            move = expected.pop(_one(old, 5))
            (change,) = differences
            code, x, y = change
            _require(code == 10 * (1 + move.axis) + move.side)
            _require(
                chain._number(x).hex() == float(move.before[move.side][move.axis]).hex()
            )
            _require(
                chain._number(y).hex() == float(move.after[move.side][move.axis]).hex()
            )
    _require(not expected)


def _topology(xml, devices, pads, doc, handles, mask):
    missing = 12 if mask == 0 else 0
    _require(replay.topology.check(xml, devices, pads, doc, handles, mask) == missing)
    geometry = replay.projection.verify_geometry(doc, xml, devices, pads, handles)
    _require(
        geometry
        == {
            "wires": 325,
            "instances": 176,
            "pins": 368,
            "contours": 1223,
            "junctions": 85,
            "pairs": 1948 - missing,
            "missed": missing,
            "extra": 0,
        }
    )
    _require(replay._covers_model(doc, replay._WINDOW))
    return geometry["pairs"]


def _read(panel, xml, devices, pads, mask, calibration):
    _require(type(panel) is panels.Panel)
    source, native = panel.source, panel.native
    for data, digest in ((source, panel.source_sha256), (native, panel.native_sha256)):
        _require(type(data) is bytes and 0 < len(data) <= chain.base._LIMIT)
        _require(type(digest) is str and sha256(data).hexdigest() == digest)
    # Rebuild only the expected records. A second serialization of a decoded
    # drawing would flip owner tags. File identity comes from the external pins.
    drawing, handles = replay.display.create(xml, devices, pads)
    with StringIO() as writer:
        drawing.write(writer)
        expected = chain._ascii_sections(writer.getvalue().encode())
    before = chain._ascii_sections(source)
    after = chain._binary_sections(native, panel.native_sha256)
    _require(all(before[k] == expected[k] for k in ("TABLES", "BLOCKS", "ENTITIES")))
    _require(
        Counter(map(tuple, before["CLASSES"]))
        == Counter(map(tuple, expected["CLASSES"]))
    )
    _require(chain._inventory(before, False) == chain._inventory(after, True))
    drift = _geometry(before, after)
    tables = support.inspect(
        source,
        native,
        source_sha256=panel.source_sha256,
        native_sha256=panel.native_sha256,
    )
    _require(tables["references"] == 176 and tables["block_definitions"] == 176)
    labels = text.inspect(**vars(panel), **calibration)
    _require(labels["texts"] == 548 and labels["font_checks"] == 132)
    original = ezdxf.read(StringIO(source.decode("utf8")))
    reopened = Drawing.load(binary_tags_loader(native))
    state, _ = replay._state(
        xml, devices, pads, original, handles, 12 if not mask else 0
    )
    observed = delta.capture(reopened)
    audit = _verify(original, reopened)
    _require(audit["checked"] == len(observed.rows) == 2541 and audit["labels"] == 724)
    _require(audit["excluded_viewports"] == 0 and audit["omitted_ttf_files"] == 0)
    _require(tuple(state.rows) == tuple(observed.rows))
    return before, after, original, reopened, handles, drift


def _review(source, board, damaged, clean, calibration):
    bad, edits, _ = replay._reconstruct(source, board)
    devices, pads = replay.boards.predict(bad)
    p0, r0, start, first, order, drift = _read(
        damaged, bad, devices, pads, 0, calibration
    )
    p1, r1, control, last, other, check = _read(
        clean, source, devices, pads, 15, calibration
    )
    _require(order == other and len(set(order)) == 325 and drift == check)
    _require(damaged.roles == clean.roles)
    moves = replay._plan(start, order, bad, source, devices, pads, edits)
    _changes(p0, p1, moves)
    _changes(r0, r1, moves)
    delta.compare(delta.capture(start), delta.capture(control), moves)
    baseline, reference = map(delta.capture, (first, last))
    changed = delta.compare(baseline, reference, moves)
    # Apply only in memory. No CAD edit, save or output plan is performed.
    pairs = [_topology(bad, devices, pads, first, order, 0)]
    inverse = delta.apply(first, moves)
    delta.compare(reference, delta.capture(first), ())
    pairs.append(_topology(source, devices, pads, first, order, 15))
    _require(delta.apply(first, inverse) == moves)
    delta.compare(baseline, delta.capture(first), ())
    pairs.append(_topology(bad, devices, pads, first, order, 0))
    pairs.append(_topology(source, devices, pads, last, order, 15))
    return {
        "objects_per_sheet": len(baseline.rows),
        "unchanged_objects": len(baseline.rows) - changed,
        "changed_endpoints": changed,
        "wire_count": len(order),
        "matched_pairs": pairs,
        "block_entities_with_adjacent_values": len(drift),
        "adjacent_fields": sum(map(len, drift.values())),
        "review_only": True,
        "in_memory_inverse_verified": True,
        "cad_repair_verified": False,
        "complete_database": False,
        "printed_appearance_verified": False,
        "physical_continuity_verified": False,
        "engineering_verified": False,
        "write_authorized": False,
    }


def inspect(
    source: bytes,
    board: bytes,
    damaged: panels.Panel,
    clean: panels.Panel,
    *,
    a: panels.Panel,
    b: panels.Panel,
    font: bytes,
    font_sha256: str,
) -> dict:
    """Recompute the scoped difference. The host verifies receipts and roles."""
    try:
        with replay.trial.tree._validation():
            return _review(
                source,
                board,
                damaged,
                clean,
                {"a": a, "b": b, "font": font, "font_sha256": font_sha256},
            )
    except Exception:  # noqa: BLE001 - raw errors may contain file or drawing data
        raise ValueError("unverified six-terminal sheet pair") from None
