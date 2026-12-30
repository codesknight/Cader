"""Select two *readable* model INSERT controls from a registered DXFOUT prefix.

The caller binds the survey and both observation transcripts to their own
stage receipts. Equal bytes alone cannot authenticate or establish independent
scans. This module never loads a drawing, appends a suffix or resolves the
interrupted object. No selected ID, slot, point or name is published.
"""

import re
from hashlib import sha256 as _digest
from itertools import combinations
from math import isfinite
from typing import NamedTuple

from cader_mcp import native_dimstyle as base
from cader_mcp import native_snapshot_coverage as coverage
from cader_mcp import native_truncation as raw
from cader_mcp.native_dimstyle import _handle, _one, _require
from cader_mcp.native_dwg import CORE

_BOUNDARY = {
    **coverage._BOUNDARY,
    "scope": "prefix_controls",
    "independence_verified": False,
    "direct_read_verified": False,
    "source_field_loss_verified": False,
    "geometry_verified": False,
    "lossless_verified": False,
}
_DECIMAL = re.compile(r"-?(?:[0-9]+(?:\.[0-9]{0,12})?|\.[0-9]{1,12})")
_EPS = 1e-9
_INSERT = (0, 5, 330, 100, 8, 100, 2, 10, 20, 30)


class _Control(NamedTuple):
    instance: str
    block_record: str
    selection_slot: int
    traversal_slot: int
    point: tuple


def _bound(data, pin):
    _require(type(data) is bytes and 0 < len(data) <= base._LIMIT)
    _require(type(pin) is str and _digest(data).hexdigest() == pin)


def _lines(data):
    _require(data.count(b"\n") <= 500_000)
    rows = data.decode("ascii").replace("\r\n", "\n").split("\n")
    _require(rows[0] == "source.dwg" and rows[-2:] == ["END", ""])
    for row in rows[1:-2]:
        _require(0 < len(row) <= 255 and row.isprintable())
        yield row.split(":")


def _survey(data):
    result = {}
    for key, kind in _lines(data):
        _require(_handle(key) not in result and kind in CORE)
        result[key] = kind
    return result


def _point(value):
    if not value:
        return None
    fields = value.split(",")
    _require(len(fields) == 3 and all(_DECIMAL.fullmatch(v) for v in fields))
    point = tuple(map(float, fields))
    _require(all(map(isfinite, point)))
    return point


def _observations(data, survey, capture):
    # Only streams with no skipped subentities or other layouts before an
    # unreadable slot. Count U rows as slots, independently in each phase.
    groups = {"S": {}, "E": {}}
    missing = {"S": 0, "E": 0}
    selection = {}
    order = {}
    first = []
    traversal = False
    for fields in _lines(data):
        unreadable = fields[0] == "U"
        phase = fields[int(unreadable)]
        _require(phase in groups and (not traversal or phase == "E"))
        traversal = phase == "E"
        current = groups[phase]
        slot = len(current) + missing[phase]
        if unreadable:
            _require(fields[2:] == [str(slot), "ENTGET_NIL"] and missing[phase] < 64)
            missing[phase] += 1
            continue
        _, key, kind, *point = fields
        _require(_handle(key) not in current and key != capture["insert"])
        _require(kind == survey.get(key, "OTHER") and len(point) == int(traversal))
        current[key] = kind
        if traversal:
            if not missing["E"]:
                first.append((key, kind))
            order[key] = (selection[key], slot, _point(point[0]))
        else:
            selection[key] = slot
    _require(groups["S"] == groups["E"] and first == capture["prefix"])
    _require(0 < missing["S"] == missing["E"])
    return order


def _select(data, survey, observations):
    sections, _ = base._sections(data, True)
    capture = {}
    report = raw._locate(raw._rows(data), survey, CORE, capture)
    _require(report and report["owner_kind"] == "model_space")
    _require(report["section"] == "ENTITIES" and not report["interrupted_in_survey"])
    order = _observations(observations, survey, capture)
    records, _, links = base._records(base._tables(sections["TABLES"]))
    names = {
        name: key for key, (name, role) in records.items() if role == "block_definition"
    }
    boundaries = {_one(r, 330): r for r in sections["BLOCKS"] if r[0] == (0, "BLOCK")}
    entities = sections["ENTITIES"]
    tail = entities[-1]
    _require(tuple(k for k, _ in tail) == raw._TAIL)
    controls = []
    for row in entities[:-1]:
        if row[0] != (0, "INSERT"):
            continue
        # Same model owner and same layer as the last row. A complete group 2
        # binds each control before any reverse index is consulted.
        _require(row[2:6] == tail[2:6] and len(controls) < 512)
        _require(tuple(k for k, _ in row) in (_INSERT, (*_INSERT, 50)))
        key, name = _one(row, 5), _one(row, 2)
        _require(name and not name.startswith("*") and name.isprintable())
        record = names[name]
        block = boundaries[record]
        _require(_one(block, 70) == 0 and not _one(block, 1))
        _require(links[key] == record and survey[key] == "INSERT")
        selection, traversal, observed = order[key]
        point = tuple(_one(row, k) for k in (10, 20, 30))
        _require(observed and _close(point, observed, _EPS))
        controls.append(_Control(key, record, selection, traversal, point))

    # The first qualifying pair in direct record order is deterministic.
    # Do not rely on selection order, reverse-link order, or coordinates as IDs.
    selected = None
    eligible = 0
    for a, b in combinations(controls, 2):
        if a.block_record != b.block_record and not _close(a.point, b.point, 2 * _EPS):
            eligible += 1
            if selected is None:
                selected = (a, b)
    _require(selected)
    return selected, len(controls), len({c.block_record for c in controls}), eligible


def _close(a, b, tolerance):
    return all(abs(x - y) <= tolerance for x, y in zip(a, b, strict=True))


def _check_controls(data, pins, pair):
    # Exact, ordered ASCII. A block's opening entity and its table record
    # are different identities. A self-consistent packet can still be copied.
    header = ":".join(("prefix-controls-v1", *pins))
    rows = [
        f"{c.instance}:{c.block_record}:{c.selection_slot}:{c.traversal_slot}"
        for c in pair
    ]
    _require(data == "\n".join([header, *rows, "END", ""]).encode("ascii"))


def inspect(
    dxf: bytes,
    survey: bytes,
    initial_observations: bytes,
    independent_observations: bytes,
    *,
    sha256: str,
    survey_sha256: str,
    initial_sha256: str,
    independent_sha256: str,
    direct_controls: bytes | None = None,
    direct_sha256: str | None = None,
) -> dict:
    """Check host-pinned streams. Return aggregate control counts or a refusal.

    Optional strict ASCII comparison packet, with LF after every line:
    prefix-controls-v1:<dxf sha>:<survey sha>:<initial sha>:<independent sha>
    <INSERT handle>:<BLOCK_RECORD handle>:<selection slot>:<traversal slot>
    <same fields for the second control>
    END

    Slots are zero-based. Matching verifies the caller's packet against the
    prefix only. Its provenance and collection method remain unverified.
    """
    try:
        _bound(dxf, sha256)
        _bound(survey, survey_sha256)
        _bound(initial_observations, initial_sha256)
        _bound(independent_observations, independent_sha256)
        _require(initial_observations == independent_observations)
        if direct_controls is None:
            _require(direct_sha256 is None)
        else:
            _require(type(direct_controls) is bytes and len(direct_controls) <= 512)
            _bound(direct_controls, direct_sha256)
        summary = coverage.inspect(dxf, sha256=sha256)
        _require(summary["status"] == "counted" and summary["incomplete"])
        _require(summary["received_bytes_verified"])
        selected, instances, targets, eligible = _select(
            dxf, _survey(survey), initial_observations
        )
        if direct_controls is not None:
            pins = (sha256, survey_sha256, initial_sha256, independent_sha256)
            _check_controls(direct_controls, pins, selected)
        return {
            **_BOUNDARY,
            "status": "observed",
            "incomplete": True,
            "complete_model_inserts_in_prefix": instances,
            "distinct_visible_targets": targets,
            "eligible_pairs": eligible,
            "selected_controls": len(selected),
            "direct_controls_matched": direct_controls is not None,
            "unreadable_targets_verified": 0,
        }
    except Exception:  # noqa: BLE001 - parser errors may contain drawing data
        return {**_BOUNDARY, "status": "refused"}
