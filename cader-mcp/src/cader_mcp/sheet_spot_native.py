"""Independent checks for additional CAD text. Never replace an existing entity."""

import numpy as np

from . import cad_print, cad_sequence
from .sheet_dual import vote
from .sheet_instances import adjacent
from .sheet_native import isolate, window_key
from .sheet_recovery import Candidate, fitted, through_line
from .sheet_spot_read import batched, permitted, view

MAX_VERIFY = 480


def printed(line):
    result = cad_print.read_line(line)
    if result:
        return dict(result, accepted=cad_print.accepted(result))


def routed(line, audit, *, numbered=False):
    """Prefer the print specialist for narrow identifiers; fall back on the old reader."""
    small = line.shape[0] < 20
    if (numbered or small) and cad_print.current() is not None:
        result = vote(line, sequence=printed)
        audit["print_route"] += 1
        if result and result["accepted"]:
            return result
    if cad_sequence.current() is not None:
        audit["sequence_route"] += 1
        return vote(line)
    return None


def review(ink, used, protected, targets, second, audit, instances, risk):
    if not instances:
        return []
    blocked = used.copy()
    for x, y, r, b in [*protected, *targets]:
        blocked[max(0, y) : max(0, b), max(0, x) : max(0, r)] = 1
    for t in second:
        x, y, r, b, _ = window_key(t)
        blocked[max(0, y) : b + 1, max(0, x) : r + 1] = 1
    if risk and "possible_placeholder_runs" in risk["warnings"]:
        for run in risk["runs"]:
            x, y, r, b = run["box"]
            blocked[y:b, x:r] = 1
    candidates = []
    for t in sorted(instances, key=lambda t: -t["score"]):
        value = t["text"]
        single = len(value) == 1
        if (
            not permitted(value)
            or not (0.98 if single else 0.935) <= t["score"] <= 1
            or not 0.70 <= t["region"] <= 1
            or not 0.018 <= t["direction_margin"] <= 1
        ):
            continue
        x, y, r, b, a = window_key(t)
        r += 1
        b += 1
        if not (
            1 <= x < r < ink.shape[1] - 1
            and 1 <= y < b < ink.shape[0] - 1
            and 6 <= min(r - x, b - y) <= 88
            and max(r - x, b - y) <= 530
            and a in (0, 90, 270)
        ):
            continue
        if blocked[y:b, x:r].any():
            audit["detection_occupied"] += 1
            continue
        box = [x, y, r, b]
        if through_line(ink, box):
            continue
        part = isolate(ink, used, box)
        if not part or part[0] != box or not np.array_equal(part[1], ink[y:b, x:r]):
            continue
        if adjacent(ink, box, a, wide=single and not value.isascii()):
            audit["detection_fragment"] += 1
            continue
        style = fitted(part[1], value, a)
        if (
            not style
            or style["score"] < (0.76 if single else 0.60)
            or not 0.55 <= style["ink_ratio"] <= 1.85
        ):
            continue
        candidates.append(Candidate(value, t["score"], box, part[1], a, part[2], style))
        if len(candidates) >= MAX_VERIFY:
            break

    audit["detection_verified_windows"] += len(candidates)
    readings = batched([view(t.upright(), True) for t in candidates])
    rows = []
    for t, (text, score) in zip(candidates, readings, strict=True):
        digit = any(c.isdigit() for c in t.value)
        if t.value != text or score < (0.96 if digit else 0.93):
            audit["detection_reread_veto"] += 1
            continue
        x, y, r, b = t.box
        if blocked[y:b, x:r].any():
            continue
        # Fragile readings require independent positive support. Even an
        # otherwise strong reading is vetoed by a conflicting accepted model.
        fragile = t.confidence < 0.965 or score < 0.955 or len(text) == 1
        match = False
        if len(text) == 1:
            from . import cad_ocr

            model = cad_ocr.current()
            if model:
                result = model.classify([t.upright()])[0]
                audit["character_route"] += 1
                match = bool(result and result["text"] == text and model.accepts(result))
        else:
            pad = 3
            context = ink[max(0, y - pad) : b + pad, max(0, x - pad) : r + pad]
            line = np.ascontiguousarray(np.rot90(context, -(t.angle // 90)))
            decision = routed(line, audit, numbered=digit)
            if decision and decision["accepted"]:
                if decision["text"] != text or decision["angle"] != 0:
                    audit["detection_conflict"] += 1
                    continue
                match = True
        if fragile and not match:
            audit["detection_unconfirmed"] += 1
            continue
        audit["detection_agreed"] += int(match)
        used[y:b, x:r] |= t.glyph
        blocked[y:b, x:r] = 1
        targets.append(t.box)
        rows.append(t.row())
    audit["detection_recovered"] += len(rows)
    return rows
