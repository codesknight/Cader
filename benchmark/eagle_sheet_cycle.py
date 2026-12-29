"""Read-only comparison of two registered projections and their DWG edit cycle.

The caller checks host, file provenance, chronology and the manifests for
four distinct runs. No paths, CAD calls, edit suggestions or permissions
are accepted here. Hashes in the exports must come from that registration.
"""

import itertools
from dataclasses import dataclass
from hashlib import sha256
from io import StringIO

import eagle_sheet_pair as pair
import eagle_sheet_reexport as reexport
import eagle_sheet_revision as revision
import ezdxf
from cader_mcp.native_dimstyle import _require
from cader_mcp.native_dwg import _verify
from ezdxf.document import Drawing
from ezdxf.lldxf.tagger import binary_tags_loader


@dataclass(frozen=True, repr=False)
class Export:
    dwg: bytes
    dwg_sha256: str
    native: bytes
    native_sha256: str
    survey: bytes
    dispatch: dict
    receipt: dict


@dataclass(frozen=True, repr=False)
class Edit:
    before: Export
    after: Export
    plan: bytes
    plan_sha256: str
    rollback: bytes
    commands: bytes
    staged: bytes
    dispatch: dict
    receipt: dict


def _hash(data, limit=16 << 20):
    _require(type(data) is bytes and 0 < len(data) <= limit)
    return sha256(data).hexdigest()


def _same(a, b):
    # In particular, don't let 1 and True stand in for each other.
    if type(b) is dict:
        _require(type(a) is dict and a.keys() == b.keys())
        for k, v in b.items():
            _same(a[k], v)
    else:
        _require(type(a) is type(b) and a == b)


def _export(item):
    _require(type(item) is Export)
    _require(_hash(item.dwg) == item.dwg_sha256 and item.dwg.startswith(b"AC1032"))
    _require(_hash(item.native) == item.native_sha256)
    _same(
        item.dispatch,
        {"source": item.dwg_sha256, "target": "database.dxf", "operation": "DXFOUT"},
    )
    _same(
        item.receipt,
        {
            "source": item.dwg_sha256,
            "dxf": item.native_sha256,
            "original_unchanged": True,
            "survey": _hash(item.survey, 64 << 10),
            "native_top_level": {"INSERT": 176, "TEXT": 340, "LINE": 333, "CIRCLE": 85},
            "database": {
                "layouts": 2,
                "block_records": 178,
                "layers": 8,
                "styles": 1,
                "entities": 2541,
                "labels": 724,
                "types": {
                    "ATTRIB": 176,
                    "INSERT": 176,
                    "LINE": 1466,
                    "TEXT": 548,
                    "CIRCLE": 95,
                    "LWPOLYLINE": 16,
                    "POINT": 4,
                    "SOLID": 60,
                },
            },
        },
    )


def _survey(data, doc):
    # The capture carries no layout ID. These particular projections have
    # zero paper entities. Independent support checks verify the raw owners.
    rows = data.decode("ascii").split("\r\n")
    _require(len(rows) == 937 and rows[0] == "source.dwg" and rows[-2:] == ["END", ""])
    model = doc.modelspace()
    expected = {f"{e.dxf.handle}:{e.dxftype()}" for e in model}
    _require(len(expected) == len(model) == 934 and set(rows[1:-2]) == expected)
    _require(all(not len(layout) for layout in doc.layouts if layout is not model))


def _stage(source, stage, undo):
    _require(type(stage) is Edit)
    _export(stage.before)
    _export(stage.after)
    _require(stage.before.dwg == source.dwg)
    _require(_hash(stage.plan, 16384) == stage.plan_sha256)
    _same(
        stage.dispatch,
        {
            "source": source.dwg_sha256,
            "target": "result.dwg",
            "operation": "DIRECT_EDIT",
            "expected": _hash(stage.staged),
            "edits": _hash(stage.commands, 16384),
            "scope": 4,
        },
    )
    _require(type(stage.receipt) is dict)
    receipt = stage.receipt.copy()
    rev = receipt.pop("revision")
    _require(type(rev) is dict)
    _same(
        receipt,
        {
            "source": source.dwg_sha256,
            "dwg": stage.after.dwg_sha256,
            "dxf": stage.after.native_sha256,
            "reopened": True,
            "original_unchanged": True,
            "checked": 2541,
            "omitted_ttf_files": 0,
            "labels": 724,
            "editable_geometry": 2481,
            "excluded_viewports": 0,
        },
    )
    # revision.inspect checks the two fingerprints and full inverse payload.
    _same(rev["inverse_checked"], True)
    _same(rev["rollback_verified"], undo)
    _same(
        rev["rollback"],
        {"file": "rollback.json", "sha256": _hash(stage.rollback, 16384)},
    )


def _bind(start, reference, fixed, undo):
    _export(start)
    _export(reference)
    _stage(start, fixed, False)
    _stage(fixed.after, undo, True)
    _require(
        len({e.dwg_sha256 for e in (start, reference, fixed.after, undo.after)}) == 4
    )
    _require(undo.plan == fixed.rollback)
    first, last = fixed.receipt["revision"], undo.receipt["revision"]
    _require(first["before"] == last["after"] != first["after"] == last["before"])
    _require(first["unchanged_sha256"] == last["unchanged_sha256"])
    for e in (reference, fixed.before, fixed.after, undo.before, undo.after):
        _require(start.survey == e.survey)


def _versions(saved):
    def header(e):
        row = next(iter(reexport.wire.checked_rows(e.native, None)))
        return reexport._header(row)

    # Two different files can each pass a comparison to the reference yet
    # claim the same new version. Bind all four together, in capture order.
    seeds, origins, versions, times, _ = zip(*(header(e) for e in saved), strict=True)
    _require(len(set(versions)) == 4 and not set(versions).intersection(origins))
    _require(origins[0] == origins[2] == origins[3] != origins[1])
    _require(all(a < b for a, b in itertools.pairwise(times)))
    n = seeds[0]
    _require(seeds == (n, n, n + 11, n + 22))


def _relation(a, b, mode):
    result = reexport.inspect(
        a.native,
        b.native,
        reference_sha256=a.native_sha256,
        actual_sha256=b.native_sha256,
        mode=mode,
    )
    return result["changed_timers"]


def _drawing(e):
    return Drawing.load(binary_tags_loader(e.native, errors="strict"))


def _staged(blob, reference):
    # Compare the temporary ASCII output with the independently stored
    # counterpart re-serialized in the same manner. Reopened binary exports
    # remain subject to the stricter original field and owner requirements.
    expected = _drawing(reference)
    links = pair.delta._parents(expected, initial=False)
    text = StringIO(blob.decode("utf-8-sig"), newline=None)
    pair.delta.check_stream(
        text, links, expected.modelspace().layout_key, initial=False
    )
    text.seek(0)
    copy = ezdxf.read(text)
    other = pair.replay._reopen(expected)
    pair.delta.compare(pair.delta.capture(other), pair.delta.capture(copy), ())
    _require(_verify(copy, _drawing(reference))["checked"] == 2541)


def _action(stage, source, goal, undo, moves, proposal, digest):
    changed = _relation(source, stage.before, "repeat")
    _relation(goal, stage.after, "undo" if undo else "fixed")
    _staged(stage.staged, goal)
    report = revision.inspect(
        moves,
        proposal,
        movement_digest=digest,
        undo=undo,
        before=stage.before.native,
        after=stage.after.native,
        before_sha256=stage.before.native_sha256,
        after_sha256=stage.after.native_sha256,
        source_dwg_sha256=source.dwg_sha256,
        result_dwg_sha256=stage.after.dwg_sha256,
        plan=stage.plan,
        plan_sha256=stage.plan_sha256,
        rollback=stage.rollback,
        commands=stage.commands,
        revision=stage.receipt["revision"],
    )
    _require(report["inverse_verified"] and report["changed_endpoints"] == 4)
    return changed


def _verified_cycle(
    source, board, damaged, clean, start, reference, fixed, undo, digest, calibration
):
    _bind(start, reference, fixed, undo)
    _require(damaged.native == start.native and clean.native == reference.native)
    _require(damaged.roles == clean.roles)
    _versions((start, reference, fixed.after, undo.after))
    lineage = reexport.check_lineage(
        start.native,
        fixed.after.native,
        damaged_sha256=start.native_sha256,
        fixed_sha256=fixed.after.native_sha256,
    )
    _require(lineage["changed_endpoints"] == 4)
    bad, edits, _ = pair.replay._reconstruct(source, board)
    devices, pads = pair.replay.boards.predict(bad)
    p0, r0, original, first, handles, drift = pair._read(
        damaged, bad, devices, pads, 0, calibration
    )
    p1, r1, other, last, order, check = pair._read(
        clean, source, devices, pads, 15, calibration
    )
    _require(handles == order and len(set(handles)) == 325 and drift == check)
    moves = pair.replay._plan(original, handles, bad, source, devices, pads, edits)
    proposal = pair.replay.cad.plans_for(bad, devices, pads, edits, handles)
    pair._changes(p0, p1, moves)
    pair._changes(r0, r1, moves)
    pair.delta.compare(pair.delta.capture(original), pair.delta.capture(other), moves)
    before, after = map(pair.delta.capture, (first, last))
    _require(pair.delta.compare(before, after, moves) == 4)
    timer_changes = [
        _action(fixed, start, reference, False, moves, proposal, digest),
        _action(undo, fixed.after, start, True, moves, proposal, digest),
    ]
    _survey(start.survey, first)
    states = []
    for item, ok in (
        (start, False),
        (fixed.before, False),
        (fixed.after, True),
        (undo.before, True),
        (undo.after, False),
        (reference, True),
    ):
        doc = _drawing(item)
        pair.delta.compare(after if ok else before, pair.delta.capture(doc), ())
        states.append(
            pair._topology(
                source if ok else bad, devices, pads, doc, handles, 15 if ok else 0
            )
        )
    return {
        "observed_pairs": states,
        "repeated_timer_fields": timer_changes,
        "changed_endpoints": 4,
        "unchanged_objects": 2537,
        "unchanged_wires": 321,
        "registered_exports": 6,
        "rollback_matched": True,
        "review_only": True,
        "write_authorized": False,
        "complete_database": False,
        "printed_appearance_verified": False,
        "physical_continuity_verified": False,
        "engineering_verified": False,
    }, moves


def inspect(
    source: bytes,
    board: bytes,
    damaged: pair.panels.Panel,
    clean: pair.panels.Panel,
    *,
    start: Export,
    reference: Export,
    fixed: Edit,
    undo: Edit,
    movement_digest: str,
    a: pair.panels.Panel,
    b: pair.panels.Panel,
    font: bytes,
    font_sha256: str,
) -> dict:
    """Check only the registered third trial, its control and two independent saves."""
    try:
        with pair.replay.trial.tree._validation():
            result, _ = _verified_cycle(
                source,
                board,
                damaged,
                clean,
                start,
                reference,
                fixed,
                undo,
                movement_digest,
                {"a": a, "b": b, "font": font, "font_sha256": font_sha256},
            )
            return result
    except Exception:  # noqa: BLE001 - keep local evidence out of diagnostics
        raise ValueError("unverified six-terminal revision cycle") from None
