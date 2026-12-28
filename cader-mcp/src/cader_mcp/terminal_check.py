"""Check both directions of a terminal copy against the diagnosed damaged state."""

import json
import math
import re
from dataclasses import dataclass
from pathlib import Path

from .engineering import digest, native_warnings, write
from .native_dxf import describe
from .native_index import load_for_index
from .terminal_plan import candidate_identity, review_blockers, simulate
from .terminal_review import review


def validate_endpoints(operations):
    """Match the CLI's 3D endpoint schema even when consuming an inverse."""
    if not operations or len(operations) > 8:
        raise ValueError("expected a complete terminal endpoint plan")
    seen = set()
    for row in operations:
        if not isinstance(row, dict) or set(row) != {"handle", "expected", "endpoint"}:
            raise ValueError("expected endpoint-only terminal plan")
        h, points, goal = row["handle"], row["expected"], row["endpoint"]
        if (
            not isinstance(h, str)
            or not re.fullmatch("[0-9A-Fa-f]+", h)
            or h.upper() in seen
            or not isinstance(points, list)
            or len(points) != 2
            or not isinstance(goal, dict)
            or set(goal) not in ({"start"}, {"end"})
        ):
            raise ValueError("invalid terminal endpoint")
        seen.add(h.upper())
        for p in (*points, *goal.values()):
            if (
                not isinstance(p, list)
                or len(p) != 3
                or any(type(v) not in (int, float) or not math.isfinite(v) for v in p)
                or p[2] != 0
            ):
                raise ValueError("expected planar terminal coordinates with explicit Z")


@dataclass(frozen=True)
class Trial:
    undo: bool
    source: str
    input_dxf: str
    staged: str
    targets: list
    identity: str
    clean_pairs: set
    scope: dict
    dxf_unchanged: str


def _observe(path, *, damaged):
    before = digest(path)
    doc, limited = load_for_index(path)
    if limited:
        raise ValueError("limited terminal check")
    data = describe(doc)
    labels = any(ent["type"] in {"TEXT", "MTEXT", "ATTDEF", "ATTRIB"} for ent in data["entities"])
    report = review(doc, before, before)
    if (
        report["status"] != ("review" if damaged else "no_proposal")
        or review_blockers(report, native_warnings(data, labels))
        or before != digest(path)
    ):
        raise ValueError("unresolved or changed terminal state")
    return report


def _targets(report):
    return [
        {k: candidate[k] for k in ("line", "marker", "side", "fault")}
        for candidate in report["candidates"]
    ]


def _pairs(report):
    return {
        (marker, stems[0])
        for row in report["rows"]
        for contact in row["contacts"]
        for marker, stems in zip(contact["circles"], contact["stems"], strict=True)
        if len(stems) == 1
    }


def preflight(material, staged, plan, expected_identity, audit, *, native=False):
    """Reproduce the entire forward plan before dispatching a native DWG write."""
    undo = "restore" in plan
    damaged, clean = (staged, material) if undo else (material, staged)
    original = _observe(damaged, damaged=True)
    targets = _targets(original)
    identity = candidate_identity(targets)
    if expected_identity is not None and expected_identity != identity:
        raise ValueError("approved terminal identities changed")
    trial = simulate(
        damaged,
        original["dxf_sha256"],
        scratch=staged.parent,
        native_source=material if native else None,
    )
    # When undoing, the inverse of the staged DXF edit is the proposed forward repair.
    commands = plan["edits"]
    if undo:
        inverse = staged.with_name("rollback.json")
        if digest(inverse) != audit["revision"]["rollback"]["sha256"]:
            raise ValueError("stale staged inverse")
        commands = json.loads(inverse.read_bytes())["edits"]
    if commands != trial["plan"]["edits"] or len(commands) != len(targets):
        raise ValueError("not the complete diagnosed terminal repair")
    if native:
        from .native_dwg_edit import _seal

        scope = trial["native_scope"]
        handles = {v["line"] for v in targets}
        if undo and plan["restore"] != scope["before"]:
            raise ValueError("unbound native rollback target")
        for file, key in ((damaged, "before"), (clean, "after")):
            doc, limited = load_for_index(file)
            whole, others = _seal(doc, handles, scope["synthetic_defpoints"])
            if (
                limited
                or whole[1] != scope[key]
                or others != (scope["unchanged_entities"], scope["unchanged_sha256"])
            ):
                raise ValueError("terminal simulation differs before native dispatch")
    intact = _observe(clean, damaged=False)
    pairs = _pairs(intact)
    if not all((v["marker"], v["line"]) in pairs for v in targets):
        raise ValueError("terminal assignments differ")
    before, after = (intact, original) if undo else (original, intact)
    if (
        digest(material) != before["dxf_sha256"]
        or digest(staged) != after["dxf_sha256"]
        or audit["sha256"] != after["dxf_sha256"]
        or trial["dxf_unchanged"] != audit["revision"]["unchanged_sha256"]
    ):
        raise ValueError("terminal trial scope changed")
    return Trial(
        undo,
        plan["sha256"],
        before["dxf_sha256"],
        after["dxf_sha256"],
        targets,
        identity,
        pairs,
        trial["native_scope"],
        trial["dxf_unchanged"],
    )


def verify_output(trial: Trial, folder: Path, dwg: Path | None, audit):
    """Inspect the final published DXF or the actual DWG re-export, never just the preview."""
    output = dwg or folder / "drawing.dxf"
    output_sha = digest(output)
    view = dwg.parent / "dwg-read/database.dxf" if dwg else output
    revision = audit["dwg_revision" if dwg else "revision"]
    if dwg:
        receipt = json.loads(view.with_name("receipt.json").read_bytes())
        scope = trial.scope
        if (
            receipt["source"] != output_sha
            or receipt["dxf"] != digest(view)
            or receipt["original_unchanged"] is not True
            or revision["synthetic_defpoints"] is not scope["synthetic_defpoints"]
            or revision["before"] != scope["after" if trial.undo else "before"]
            or revision["after"] != scope["before" if trial.undo else "after"]
            or revision["unchanged_sha256"] != scope["unchanged_sha256"]
            or revision["unchanged_entities"] != scope["unchanged_entities"]
        ):
            raise ValueError("DWG diverged from terminal simulation")
    elif output_sha != trial.staged or revision["unchanged_sha256"] != trial.dxf_unchanged:
        raise ValueError("DXF diverged from terminal simulation")
    report = _observe(view, damaged=trial.undo)
    count = len(trial.targets)
    if (
        revision["inverse_checked"] is not True
        or revision["rollback_verified"] is not trial.undo
        or revision["scoped_entities"] != count
        or (trial.undo and candidate_identity(_targets(report)) != trial.identity)
        or (not trial.undo and _pairs(report) != trial.clean_pairs)
        or output_sha != digest(output)
        or report["dxf_sha256"] != digest(view)
    ):
        raise ValueError("reopened terminal correspondence changed")
    summary = dict(
        status="damage_reproduced" if trial.undo else "leads_restored",
        identity_sha256=trial.identity,
        candidates_before=0 if trial.undo else count,
        candidates_after=count if trial.undo else 0,
        matched=count,
        unresolved=0,
        unchanged_entities=revision["unchanged_entities"],
        engineering_verified=False,
        write_authorized=False,
    )
    path = folder / "terminal-check.json"
    write(
        path,
        dict(
            schema="cader.terminal-check.v1",
            source_sha256=trial.source,
            input_dxf_sha256=trial.input_dxf,
            output_sha256=output_sha,
            readback_sha256=report["dxf_sha256"],
            unchanged_sha256=revision["unchanged_sha256"],
            rollback_sha256=revision["rollback"]["sha256"],
            targets=trial.targets,
            summary=summary,
            signoff_verified=False,
        ),
    )
    return dict(file=path.name, sha256=digest(path), **summary)
