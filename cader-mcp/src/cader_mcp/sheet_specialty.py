"""Independent CAD character verification on unclaimed label pixels only."""

import numpy as np

from . import cad_ocr
from .sheet_instances import adjacent, extract, split
from .sheet_recovery import Candidate, fitted, through_line, tight_word


def sequence_vote(line):
    from . import cad_sequence

    result = cad_sequence.read_line(line)
    return dict(result, accepted=cad_sequence.accepted(result)) if result else None


def supplement(
    ink, used, protected, labels, targets, second, audit, *, sequence_reader=None, risk=None
):
    from .sheet_native import isolate, window_key

    model = cad_ocr.current()
    if model is None:
        audit["cad_unavailable"] += 1
        return []
    occupied = used.copy()
    if risk and "possible_placeholder_runs" in risk["warnings"]:
        for run in risk["runs"]:
            x, y, r, b = run["box"]
            occupied[y:b, x:r] = 1
    for x, y, r, b in [*protected, *targets]:
        occupied[max(0, y) : b, max(0, x) : r] = 1
    for line in second:
        x, y, r, b, _ = window_key(line)
        occupied[max(0, y) : b + 1, max(0, x) : r + 1] = 1
    # Reject ambiguous primary readings for one crop, irrespective of order.
    claims = {}
    for t in labels:
        if 0.75 <= t["score"] <= 1:
            claims.setdefault(window_key(t), set()).add(t["text"])
    seen = set()
    items = []
    attempts = 0
    for t in sorted(labels, key=lambda row: -row["score"]):
        key = window_key(t)
        value = t["text"]
        if (
            not 0.8 <= t["score"] <= 1
            or not 1 <= len(value) <= 12
            or not all(cad_ocr.valid_symbol(c) for c in value)
            or len(claims.get(key, ())) != 1
        ):
            continue
        x, y, r, b, angle = key
        r += 1
        b += 1
        if not (
            angle in (0, 90, 270)
            and 1 <= x < r < ink.shape[1]
            and 1 <= y < b < ink.shape[0]
            and 7 <= min(r - x, b - y) <= 100
            and max(r - x, b - y) <= 560
        ):
            continue
        if occupied[y:b, x:r].any():
            continue
        attempts += 1
        if attempts > 240:
            break
        part = isolate(ink, used, [x, y, r, b]) or tight_word(ink, [x, y, r, b])
        if not part:
            instance = extract(ink, [x, y, r, b])
            if not instance or instance.crossed:
                continue
            part = instance.box, instance.glyph, instance.separated
            audit["instance_isolated"] += 1
        box, glyph, separated = part
        a, c, d, e = box
        if occupied[c:e, a:d].any() or tuple(box) in seen or through_line(ink, box):
            continue
        line = np.rot90(glyph, -(angle // 90))
        if len(value) == 1 and (
            not 0.33 <= line.shape[1] / line.shape[0] <= 1.4 or t["score"] < 0.93
        ):
            continue
        if len(value) == 1:
            parts = [line]
        else:
            bounds = split(line)
            parts = [line[v:h, u:w] for u, v, w, h in bounds]
            audit["instance_segmented"] += 1
        if len(parts) != len(value):
            continue
        seen.add(tuple(box))
        items.append((Candidate(value, t["score"], box, glyph, angle, separated, {}), parts))
        if len(items) >= 96:
            break
    reads = iter(model.classify([p for _, parts in items for p in parts]))
    rows = []
    for item, parts in items:
        result = cad_ocr.join([next(reads) for _ in parts])
        audit["cad_checked"] += 1
        corroborated = False
        if sequence_reader and len(item.value) > 1:
            proposal = sequence_reader(np.ascontiguousarray(item.upright()))
            audit["instance_sequence_checked"] += 1
            if isinstance(proposal, dict) and proposal.get("accepted") is True:
                if proposal.get("text") != item.value or proposal.get("angle", 0) != 0:
                    audit["instance_sequence_disputed"] += 1
                    continue
                audit["instance_sequence_agreed"] += 1
                corroborated = True
        # A sequence vote can corroborate a weaker character reading, never
        # supply a new string. Keep all ordinary layout and identifier guards.
        if not result or not (
            model.accepts(result)
            or (
                corroborated
                and item.confidence >= 0.92
                and result["score"] >= 0.85
                and result["margin"] >= 0.02
            )
        ):
            audit["cad_uncertain"] += 1
            continue
        if result["text"] != item.value:
            audit["cad_disputed"] += 1
            continue
        audit["cad_agreed"] += 1
        x, y, r, b = item.box
        if occupied[y:b, x:r].any():
            continue
        style = fitted(item.glyph, item.value, item.angle)
        minimum = 0.72 if len(item.value) == 1 else 0.62
        if not style or style["score"] < minimum or not 0.59 <= style["ink_ratio"] <= 1.7:
            continue
        if any(c.isdigit() for c in item.value) and item.confidence < 0.9:
            continue
        if len(item.value) == 1 and adjacent(
            ink, item.box, item.angle, wide=not item.value.isascii()
        ):
            audit["instance_truncated"] += 1
            continue
        if corroborated:
            audit["instance_sequence_recovered"] += 1
        item.style = style
        used[y:b, x:r] |= item.glyph
        occupied[y:b, x:r] = 1
        targets.append(item.box)
        rows.append(item.row())
        audit["cad_recovered"] += 1
        audit["local_recovered"] += 1
    return rows
