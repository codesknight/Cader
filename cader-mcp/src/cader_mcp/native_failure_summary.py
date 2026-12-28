"""Aggregate evidence produced by the current failed native import only."""

import hashlib
import json
import os
from collections import Counter

from .sheet_font_inventory import direct


def record(path, report):
    """Bind the bytes we produced, without trusting a digest read back from disk."""
    text = json.dumps(report, indent=2, allow_nan=False)
    payload = text.replace("\n", os.linesep).encode("utf8")
    with path.open("xb") as stream:
        stream.write(payload)
    return report, hashlib.sha256(payload).hexdigest()


def checked_digest(path, limit=128 << 20):
    if not direct(path) or not path.is_file() or not 0 < path.stat().st_size <= limit:
        raise ValueError("invalid native observation")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def evidence(probe):
    return {
        name: checked_digest(probe / name)
        for name in ("index.json", "focus.txt", "blocks.txt", "audit.txt", "console.log", "job.scr")
    }


def _partial(report):
    return (
        report["review_only"] is True
        and report["write_authorized"] is False
        and report["engineering_verified"] is False
        and report["complete_database"] is False
    )


def _blocks(probe, bound, model, index_hash):
    report, sha = bound
    audit = report["audit"]
    missing = report["unreadable_by_definition"]
    references = report["references"]
    reverse = report["reverse"]
    roots = set(reverse["layout_instances"])
    layouts = Counter(r["scope"] for r in references if r["handle"] in roots)
    invalid = set(audit["invalid_block_references"])
    if (
        not _partial(report)
        or (probe / "block-observation-failure.json").exists()
        or checked_digest(probe / "block-observations.json") != sha
        or report["evidence"]["index.json"] != index_hash
        or report["evidence"] != evidence(probe)
        or report["source_sha256"] != model["source_sha256"]
        or report["incomplete_dxf_sha256"] != model["incomplete_dxf_sha256"]
        or audit["repaired"] != 0
        or audit["erased"] != 0
        or len(roots) != layouts["M"] + layouts["P"]
        or invalid.intersection(report["focus"]["records"])
        or any(r["handle"] in invalid for r in references)
        or any(r["handle"] in invalid for r in model["rows"])
    ):
        raise ValueError("conflicting block observations")
    # Audit IDs and unreadable slots are independent observations. No pairing,
    # inferred targets, visibility, or total count of missing geometry.
    return sha, dict(
        definitions=len(report["definitions"]),
        unreadable_definitions=len(missing),
        unreadable_slots=sum(missing.values()),
        readable_edges=len(references),
        invalid_reference_ids=len(invalid),
        audit_errors=audit["errors"],
        repaired=audit["repaired"],
        erased=audit["erased"],
        reachable_model_roots=layouts["M"],
        reachable_paper_roots=layouts["P"],
        readable_parent_definitions=len(reverse["definitions"]) - 1,
    )


def build(work, source_sha, model, graph):
    """Use only in-memory results of the two native enumerations and optional audit."""
    probe = work / "model-only"
    index, index_hash = model
    if not direct(work) or not direct(probe):
        raise ValueError("indirect observation folder")
    graph_hash = blocks = None
    if graph:
        try:
            graph_hash, blocks = _blocks(probe, graph, index, index_hash)
        except (ValueError, OSError):
            # Optional block observations cannot invalidate the model-only scope.
            pass
    if (
        not _partial(index)
        or (work / "receipt.json").exists()
        or (work / "model-observation-failure.json").exists()
        or (work.parent / "manifest.json").exists()
        or checked_digest(probe / "index.json") != index_hash
        or checked_digest(probe / "source.dwg") != source_sha
        or index["source_sha256"] != source_sha
        or checked_digest(work / "database.dxf", 512 << 20) != index["incomplete_dxf_sha256"]
        or checked_digest(work / "native.txt") != index["survey_sha256"]
        or checked_digest(probe / "observations.txt") != index["observations_sha256"]
        or not 0 < index["selection_count"] == index["traversal_count"] == len(index["rows"])
    ):
        raise ValueError("conflicting model observations")
    return dict(
        schema="cader.native-failure-summary.v1",
        status="partial_model_and_block_audit" if blocks else "partial_model",
        ok=False,
        retry=False,
        review_only=True,
        write_authorized=False,
        complete_database=False,
        signoff_verified=False,
        engineering_verified=False,
        plot_verified=False,
        source_sha256=source_sha,
        incomplete_dxf_sha256=index["incomplete_dxf_sha256"],
        model_index_sha256=index_hash,
        block_graph_sha256=graph_hash,
        model=dict(
            main_entities=index["selection_count"], survey_core=index["survey_core_entities"]
        ),
        blocks=blocks,
    )
