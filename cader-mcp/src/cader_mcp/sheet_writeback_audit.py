"""One-to-one post-export audit. Reference data is never passed into OCR or redraw."""

from collections import Counter

from .sheet_diagnostics import diagnose
from .sheet_review import labels


def score(reference, before, after, ocr, *, detected=0):
    """Track each baseline reference and each inserted prediction separately."""
    if before["source"] != after["source"] or after["source"] != ocr["source"]:
        raise ValueError("unbound source")
    previous, current = before["label_targets"], after["label_targets"]
    n = len(previous)
    if not 0 <= detected <= n or previous != current[:n]:
        raise ValueError("prior targets changed")
    records = []
    counts = Counter(added=len(current) - n)
    for name, data in (("before", before), ("after", after)):
        boxes = data["label_targets"]
        rows = data["entities"][: len(boxes)]
        if any(t["type"] not in ("TEXT", "MTEXT") for t in rows):
            raise ValueError("invalid text prefix")
        assignments = {}
        totals = diagnose(reference, rows, boxes, ocr, assignments=assignments)
        detail = labels(reference, rows, [])
        if totals["strict"] != detail["oriented_matched"]:
            raise ValueError("inconsistent strict pairing")
        counts.update({name + "_" + key: v for key, v in totals.items()})
        counts.update({name + "_" + key: v for key, v in detail.items()})
        records.append(assignments)
    for a, b in zip(before["entities"][:n], after["entities"][:n], strict=True):
        if any(a.get(key) != b.get(key) for key in ("type", "value", "rotation")):
            raise ValueError("previous content changed")
        if a != b:
            counts["layout_changed"] += 1
    left, right = records
    for i, (old, j) in left.items():
        kind, k = right[i]
        if old == "strict":
            counts["retained" if kind == "strict" else "lost"] += 1
        elif kind == "strict":
            counts["gained"] += 1
        if old == "unpaired_with_exact_reading":
            counts["unwritten_to_" + kind] += 1
            if kind in ("strict", "same_text_shifted"):
                counts["unwritten_same_reading"] += 1
                if k >= n:
                    counts["unwritten_from_added"] += 1
        if old == "same_text_shifted" and j >= n - detected:
            counts["offset"] += 1
            counts["offset_to_" + kind] += 1
            if kind == "strict" and k == j:
                counts["offset_restored_in_place"] += 1
    paired = {j: (i, kind) for i, (kind, j) in right.items() if j is not None}
    additions = []
    for j in range(n, len(current)):
        ref, kind = paired.get(j, (None, "extra"))
        counts["added_" + kind] += 1
        additions.append(dict(index=j, reference=ref, result=kind))
    return counts, additions
