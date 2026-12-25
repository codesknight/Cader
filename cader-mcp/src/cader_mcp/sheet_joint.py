"""Offline regression gate on two reopened deliveries of the same sheet.

Reference coordinates enter only after both drawings have been delivered and
independently verified. Do not use the result as feedback to the drawing engine.
"""

import numpy as np

from .corpus_benchmark import projected
from .corpus_score import match
from .sheet_fidelity import similarity
from .sheet_layout_audit import receipt


def hits(reference, rows):
    def name(item):
        return item["value"], round(item.get("rotation", 0)) % 360

    expected = [
        (name(t), [tuple(projected(t["anchor"], reference["transform"]))])
        for t in reference["labels"]
    ]
    actual = [(name(t), [(t["at"][0], -t["at"][1])]) for t in rows]
    return match(expected, actual)


def compare(source, previous, current, reference):
    evidence = []
    measured = []
    for ink, proof, plan, hashes in (previous, current):
        if (
            hashes["source"] != source
            or plan["source"]["sha256"] != source
            or not np.array_equal(ink, previous[0])
            or ink.shape != proof.shape
        ):
            raise ValueError("different input")
        rows = plan["entities"][: len(plan["label_targets"])]
        if any(row["type"] not in ("TEXT", "MTEXT") for row in rows):
            raise ValueError("unexpected label type")
        matches = hits(reference, rows)
        f1, exact = similarity(ink, proof)
        measured.append(matches)
        evidence.append(dict(native=len(rows), strict=len(matches), f1=f1, exact=exact))
    old, new = evidence
    lost = measured[0] - measured[1]
    issues = []
    if lost:
        issues.append("lost_strict")
    for field in ("native", "f1", "exact"):
        if new[field] < old[field]:
            issues.append("lower_" + field)
    return dict(
        previous=old,
        current=new,
        total=len(reference["labels"]),
        recovered=len(measured[1] - measured[0]),
        lost=len(lost),
        regressions=issues,
        passed=not issues,
    )


def evaluate(folder, candidate, key, reference):
    """Bind both proofs via the original batch, DWG digest and readback."""
    old = receipt(folder, key)
    new = receipt(candidate, key)
    return compare(old[3]["source"], old, new, reference)
