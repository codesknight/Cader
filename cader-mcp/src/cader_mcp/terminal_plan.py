"""Local terminal task planning. Produces no CAD output and grants no permission."""

import hashlib
import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import ezdxf

from .terminal_banks import inspect_banks
from .terminal_blind import diagnose
from .terminal_geometry import norm, primitives


def bank_state(doc):
    _, segments, circles = primitives(doc)
    return inspect_banks(doc, segments, circles, norm)["rows"]


def _touches(pt, c, d, margin):
    if c == d:
        return pt.distance(c) <= margin
    axis = (d - c).normalize()
    projection = max(0.0, min((pt - c).dot(axis), c.distance(d)))
    return pt.distance(c + axis * projection) <= margin


def _bar_at_tip(doc, proposal, line, tip, margin):
    """Some banks have a transverse stroke through every lead tip."""
    c, d = line.dxf.start, line.dxf.end
    if not line.dxf.handle or min(tip.distance(c), tip.distance(d)) <= margin:
        return False
    peers = 0
    for h in proposal["support"]:
        stem = doc.entitydb[h].dxf
        if any(
            abs(p.y - tip.y) <= margin and _touches(p, c, d, margin) for p in (stem.start, stem.end)
        ):
            peers += 1
    return peers >= 2


def _check_spans(doc, proposals):
    """Reject crossings, uncorroborated tip contacts and interior taps."""
    from ezdxf.math import BoundingBox

    from .native_spans import _crosses
    from .terminal_clearance import clearance_shapes

    lines, curves = clearance_shapes(doc)
    for proposal in proposals:
        change = proposal["edit"]
        h = change["handle"]
        lead = doc.entitydb[h].dxf
        a, b = lead.start, lead.end
        if "end" in change["endpoint"]:
            a, b = b, a
        axis = (b - a).normalize()
        length = a.distance(b)
        margin = length * 1e-8
        left, right = a + axis * margin, b - axis * margin
        # The unchanged far endpoint may terminate on an existing device.
        # Exempt only the diagnosed model-space marker, never a block occurrence.
        span = BoundingBox([a, right])
        span.grow(margin / 2)
        if any(marker != proposal["marker"] and span.has_overlap(box) for marker, box in curves):
            raise ValueError("uncertain terminal curve clearance")
        bars = 0
        for line, c, d in lines:
            if line is not None and line.dxf.handle == h:
                continue
            if _touches(a, c, d, margin):
                bars += 1
                if line is None or bars > 1 or not _bar_at_tip(doc, proposal, line, a, margin):
                    raise ValueError("unconfirmed terminal tip contact")
            if _crosses(left, right, c, d):
                raise ValueError("crossing on simulated lead")
            if any(_touches(pt, left, right, margin / 2) for pt in (c, d)) or all(
                _touches(pt, c, d, margin / 2) for pt in (left, right)
            ):
                raise ValueError("interior contact on simulated lead")


def simulate(dxf, source, *, scratch, native_source=None):
    """Require an exact inverse, unchanged bystanders and unique restored contacts."""
    from .native_dwg_edit import _implicit_layer, _seal
    from .native_dxf import native_copy

    doc = ezdxf.readfile(dxf)
    diagnosis = diagnose(doc)
    if diagnosis["status"] != "review" or diagnosis["excluded"]:
        raise ValueError("unresolved or empty diagnosis")
    commands = diagnosis["edits"]
    with TemporaryDirectory(dir=scratch) as folder:
        candidate = Path(folder) / "trial.dxf"
        result = native_copy(dxf, candidate, commands)
        rev = result["revision"]
        if not (
            result["verified"]
            and rev["inverse_checked"]
            and rev["scoped_entities"] == len(commands)
        ):
            raise ValueError("native simulation failed")
        reopened = ezdxf.readfile(candidate)
        _check_spans(reopened, diagnosis["proposals"])
        remaining = diagnose(reopened)
        if remaining["status"] != "no_proposal" or remaining["excluded"]:
            raise ValueError("residual or unresolved lead")
        pairs = {
            (circle, stems[0])
            for row in bank_state(reopened)
            for p in row["contacts"]
            for circle, stems in zip(p["circles"], p["stems"], strict=True)
            if len(stems) == 1
        }
        if not all((t["marker"], t["edit"]["handle"]) in pairs for t in diagnosis["proposals"]):
            raise ValueError("lost terminal correspondence")
    handles = {item["handle"] for item in commands}
    # In a rollback trial the damaged DXF has already passed through the writer.
    # Only the input DWG's actual export can establish whether Defpoints was absent.
    synthetic = _implicit_layer(native_source if native_source is not None else dxf)
    before, untouched = _seal(doc, handles, synthetic)
    after, remaining_scope = _seal(reopened, handles, synthetic)
    if remaining_scope != untouched:
        raise ValueError("native scope changed")
    return dict(
        plan=dict(sha256=source, edits=commands),
        evidence=diagnosis["proposals"],
        dxf_unchanged=rev["unchanged_sha256"],
        native_scope=dict(
            before=before[1],
            after=after[1],
            synthetic_defpoints=synthetic,
            unchanged_sha256=untouched[1],
            unchanged_entities=untouched[0],
            scoped_entities=len(commands),
        ),
        signoff_verified=False,
        write_authorized=False,
        engineering_verified=False,
    )


def review_blockers(report, warnings):
    """Shared safety boundary for planning and the two sides of a checked edit."""
    blockers = Counter(q["reason"] for q in report["unresolved"])
    if report.get("device_wire_links"):
        blockers["device_wire_review"] = 1
    if report.get("grouped_terminal_ends"):
        blockers["group_terminal_review"] = 1
    if report.get("group_symbol_pairs"):
        blockers["group_symbol_review"] = 1
    if report.get("group_frame_contacts"):
        blockers["group_frame_review"] = 1
    for key in ("grid_axes", "multi_stem_paths", "shared_transverse"):
        if report[key]:
            blockers[key] = len(report[key])
    if warnings:
        blockers["drawing_warnings"] = len(warnings)
    return blockers


def candidate_identity(candidates):
    """Stable across DWG exports. A different marker or endpoint changes this key."""
    rows = sorted([v["line"], v["side"], v["marker"], v["fault"]] for v in candidates)
    return hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode("ascii")).hexdigest()


def plan(path, report, report_sha, *, warnings):
    """Bind a checklist to this review. Export edits only after a full local dry run."""
    from .engineering import digest, write

    summary = report["summary"]
    blockers = review_blockers(report, warnings)
    if summary["status"] != "review":
        blockers[summary["status"]] += 1
    source = report["source_sha256"]
    details = dict(
        schema="cader.terminal-plan.v1",
        source_sha256=source,
        dxf_sha256=report["dxf_sha256"],
        review_sha256=report_sha,
        signoff_verified=False,
        engineering_verified=False,
        write_authorized=False,
    )
    if not blockers:
        try:
            trial = simulate(path, source, scratch=path.parent)
        except ValueError:
            blockers["simulation_failed"] += 1
        else:
            actual = [
                (t["marker"], t["edit"]["handle"], next(iter(t["edit"]["endpoint"])), t["fault"])
                for t in trial["evidence"]
            ]
            expected = [
                (t["marker"], t["line"], t["side"], t["fault"]) for t in report["candidates"]
            ]
            if actual != expected or digest(path) != report["dxf_sha256"]:
                raise ValueError("terminal diagnosis changed")
            target = path.with_name("terminal-edits.json")
            write(target, trial["plan"])
            details.update(
                simulation=trial["native_scope"],
                identity_sha256=candidate_identity(report["candidates"]),
                edits_sha256=digest(target),
                edits_file=target.name,
                unchanged_sha256=trial["dxf_unchanged"],
            )
    if blockers:
        from .terminal_review import multi_stem_followup

        tasks = ["resolve_evidence", "repeat_diagnosis"]
        if followup := multi_stem_followup(report):
            tasks = followup["tasks"]
        elif summary["status"] == "no_proposal" and len(blockers) == 1:
            tasks = ["verify_against_external_records"]
    else:
        tasks = [
            "verify_markers_and_cores",
            "approve_new_copy",
            "reopen_and_review",
            "verify_full_sheet",
            "check_rollback_copy",
        ]
    status = "needs_evidence" if blockers else "ready_for_review"
    details.update(status=status, blockers=dict(blockers), tasks=tasks)
    target = path.with_name("terminal-plan.json")
    write(target, details)
    return dict(
        file=target.name,
        source_sha256=source,
        sha256=digest(target),
        status=status,
        write_authorized=False,
        engineering_verified=False,
        **{
            k: details[k] for k in ("edits_file", "edits_sha256", "identity_sha256") if k in details
        },
    )
