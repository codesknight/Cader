"""In-memory replay of a single revealed six-terminal case.

The locator sees only the damaged schematic. Its board check and the later
comparison with the original are separate. Only observations escape this
module. A decoded drawing comparison does not verify the original ink, an
AutoCAD transaction, a lossless database round trip or an electrical circuit.
"""

from io import StringIO

import eagle_branch_review as review
import eagle_display_inventory as inventory
import eagle_holdout as boards
import eagle_p399 as trial
import eagle_projection as projection
import eagle_six_delta as delta
import eagle_six_display as display
import eagle_six_topology as topology
import eagle_six_tree as six
import ezdxf
import walrus_cad as cad
import walrus_sheet as sheet
from cader_mcp.native_dwg import _verify
from ezdxf.lldxf.const import DXFError
from terminal_acceptance import _covers_model
from walrus_sheet import require

_WINDOW = (-140, -60, 220, 190)
_GAPS = (12, 12, 12, 11, 12, 9, 9, 5, 12, 11, 11, 9, 9, 5, 5, 0)


def _reopen(doc, *, initial=False):
    links = delta._parents(doc, initial=initial)
    with StringIO() as stream:
        doc.write(stream)
        stream.seek(0)
        delta.check_stream(stream, links, doc.modelspace().layout_key, initial=initial)
        stream.seek(0)
        new = ezdxf.read(stream)
    require(links == delta._parents(new, initial=False), "logical parent drift")
    return new


def _reconstruct(source, board):
    # Verify both original digests before inspecting contents. Recreate the
    # three distinct experiments. Only the third can enter this replay.
    original = inventory.inspect(source, board)
    _, _, bad = review._rebuild(source)
    require(sheet.sha(bad) == trial.DAMAGE[2], "different trial")
    local = six.inspect(bad)
    fixed, edits, proof = six.simulate(bad, board)
    require(
        original["function_pins"] == 1
        and original["function_on_target"] is False
        and original["display_verified"] is original["write_authorized"] is False
        and local["status"] == "schematic_only"
        and proof["status"] == "candidate"
        and local["arm_sizes"] == proof["arm_sizes"] == [1, 1, 1, 3]
        and local["secondary_junctions"] == proof["secondary_junctions"] == 2
        and local["missing_pairs"] == proof["missing_pairs"] == 12
        and proof["complete_masks"] == [15]
        and proof["review_only"] is True
        and proof["route"]["other_signals"]["unrouted"] == 1
        and all(
            proof[k] is False
            for k in (
                "engineering_verified",
                "electrical_verified",
                "physical_continuity_verified",
                "write_authorized",
                "repair_authorized",
                "projection_authorized",
            )
        )
        and fixed == source
        and sheet.patch(bad, edits) == source
        and sheet.patch(source, review.branches._inverse(edits)) == bad,
        "different repair evidence",
    )
    return bad, edits, proof


def _plan(doc, handles, bad, source, devices, pads, edits):
    old = sheet.inspect_sheet(bad, devices, pads)[1]
    new = sheet.inspect_sheet(source, devices, pads)[1]
    moves = delta.movements(handles, old, new, edits)
    # Reject substitutions before the native binder could drop extra fields
    # or reconcile a nearby coordinate. This strict scope has no rounding.
    proposed = cad.plans_for(bad, devices, pads, edits, handles)
    delta.check_plan(moves, proposed)
    delta.check_plan(moves, projection.bind_endpoints(doc, proposed))
    return moves


def _state(raw, devices, pads, doc, handles, missing):
    geometry = projection.verify_geometry(doc, raw, devices, pads, handles)
    require(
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
        },
        "unexpected drawing state",
    )
    appearance = display.validate(raw, devices, pads, doc, handles)
    require(
        appearance["model_items"] == 934
        and appearance["model_visible"] == 340
        and appearance["block_visible"] == 208
        and appearance["hidden_refs"] == 176
        and appearance["review_only"] is True
        and all(
            appearance[k] is False
            for k in (
                "dot_geometry_verified",
                "stroke_widths_verified",
                "engineering_verified",
                "write_authorized",
            )
        )
        and _covers_model(doc, _WINDOW),
        "unverified display inventory or model extents",
    )
    frame = delta.capture(doc)
    require(len(frame.rows) == 2541, "unexpected entity count")
    return frame, appearance


def _subsets(bad, devices, pads, damaged, handles, edits, moves, baseline):
    # Work on a disposable copy. Every subset is checked after writing and
    # reopening, then rolled back before beginning the next one.
    live = _reopen(damaged)
    counts = []
    for mask in range(16):
        selected = [i for i in range(4) if mask & (1 << i)]
        changes = {k: v for i, (k, v) in enumerate(edits.items()) if i in selected}
        raw = sheet.patch(bad, changes)
        chosen = tuple(moves[i] for i in selected)
        back = delta.apply(live, chosen)
        observed = _reopen(live)
        delta.compare(baseline, delta.capture(observed), chosen)
        counts.append(topology.check(raw, devices, pads, observed, handles, mask))
        require(delta.apply(live, back) == chosen, "subset rollback mismatch")
    delta.compare(baseline, delta.capture(live), ())
    require(tuple(counts) == _GAPS, "different subset profile")
    return counts


def _review(source, board):
    bad, edits, proof = _reconstruct(source, board)
    devices, pads = boards.predict(bad)
    raw, handles = display.create(bad, devices, pads)
    damaged = _reopen(raw, initial=True)
    moves = _plan(damaged, handles, bad, source, devices, pads, edits)
    forward = _reopen(damaged)
    inverse = delta.apply(forward, moves)
    repaired = _reopen(forward)
    backward = _reopen(repaired)
    require(delta.apply(backward, inverse) == moves, "not reversible")
    restored = _reopen(backward)

    # Construct a separate control from the sealed original, never from an
    # edited document or the candidate returned by the locator.
    clean, other = display.create(source, devices, pads)
    require(handles == other and clean is not raw, "different control identities")
    reference = _reopen(clean, initial=True)
    states = (damaged, repaired, restored, reference)
    rows = []
    gaps = []
    displays = []
    for xml, doc, mask in zip(
        (bad, source, bad, source), states, (0, 15, 0, 15), strict=True
    ):
        gap = topology.check(xml, devices, pads, doc, handles, mask)
        require(gap == _GAPS[mask], "unexpected connectivity")
        frame, labels = _state(xml, devices, pads, doc, handles, gap)
        rows.append(frame)
        displays.append(labels)
        gaps.append(gap)
    pairs = [1948 - n for n in gaps]
    require(
        pairs == [proof["matched_before"], proof["matched_after"]] * 2
        and all(item == displays[0] for item in displays),
        "inconsistent four-state review",
    )
    start, end, undo, control = rows
    changed = delta.compare(start, end, moves)
    delta.compare(end, undo, inverse)
    delta.compare(start, undo, ())
    delta.compare(end, control, ())
    checked = _verify(damaged, restored)
    require(
        checked == _verify(reference, repaired)
        and checked["checked"] == len(start.rows)
        and not checked["omitted_ttf_files"]
        and not checked["excluded_viewports"],
        "readback mismatch",
    )
    gaps_by_mask = _subsets(bad, devices, pads, damaged, handles, edits, moves, start)
    view = displays[0]
    return {
        "status": "six_terminal_memory_replay",
        "matched_pairs": pairs,
        "subset_missing_pairs": gaps_by_mask,
        "complete_subsets": gaps_by_mask.count(0),
        "arms": len(moves),
        "secondary_junctions": proof["secondary_junctions"],
        "wires": len(handles),
        "objects_per_state": len(start.rows),
        "changed_endpoints": changed,
        "unchanged_objects": len(start.rows) - changed,
        "model_items": view["model_items"],
        "model_texts": view["model_visible"],
        "block_texts": view["block_visible"],
        "reference_chains": view["hidden_refs"],
        "unrouted_elsewhere": proof["route"]["other_signals"]["unrouted"],
        "review_only": True,
        "dot_geometry_verified": False,
        "stroke_widths_verified": False,
        "printed_appearance_verified": False,
        "cad_verified": False,
        "engineering_verified": False,
        "physical_continuity_verified": False,
        "repair_authorized": False,
        "projection_authorized": False,
        "write_authorized": False,
    }


def inspect(source: bytes, board: bytes) -> dict:
    """Accept only the two registered byte strings. Never open or save a drawing path."""
    try:
        with trial.tree._validation():
            return _review(source, board)
    except (ValueError, DXFError):
        raise ValueError("unverified six-terminal memory replay") from None
