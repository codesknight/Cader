"""Replace complete, owned stroke entities in Cader's pixel-space drawing only."""

import cv2
import numpy as np

from .sheet_spotter import isolate_rules
from .sheet_writeback import reserve


def _index(entities):
    bounds = []
    for i, e in enumerate(entities):
        if e["type"] == "LWPOLYLINE":
            xs, ys = zip(*e["points"], strict=True)
            pad = max(1, round(e["width"]))
            bounds.append((i, min(xs) - pad, -max(ys) - pad, max(xs) + pad, -min(ys) + pad))
    return np.asarray(bounds, dtype=float).reshape(-1, 5).T


def _contained(pts, pen, glyph):
    """Permit thick antialiased text only with complete centreline and cap ownership."""
    radius = (pen + 1) // 2
    if (pts < radius).any() or (pts + radius >= [glyph.shape[1], glyph.shape[0]]).any():
        return False
    line = np.zeros_like(glyph)
    cv2.polylines(line, [pts], False, 1, 1)
    return bool(line.any() and not (line & (1 - glyph)).any())


def _owned(ink, clean, entities, index, box, *, dense=False, flat=False):
    from .text_stroke_trial import flat_envelope

    x, y, r, b = box
    area = np.s_[y - 2 : b + 2, x - 2 : r + 2]
    glyph = ink[area].copy()
    glyph[:2] = glyph[-2:] = 0
    glyph[:, :2] = glyph[:, -2:] = 0
    if not glyph.any() or not np.array_equal(glyph, clean[area]):
        return "mixed_ink", []
    wire = ink[area] - glyph
    keep, erase = np.zeros_like(glyph), np.zeros_like(glyph)
    ids, left, top, right, bottom = index
    nearby = ids[(left < r + 2) & (top < b + 2) & (right >= x - 2) & (bottom >= y - 2)]
    selected = []
    for i in nearby.astype(int).tolist():
        e = entities[i]
        pts = np.rint(np.asarray(e["points"]) * [1, -1]).astype(np.int32) - np.array(
            [x - 2, y - 2], np.int32
        )
        pen = max(1, round(e["width"]))
        local = (
            e["layer"] in ("TEXT_HINT", "OUTLINES")
            and 0 < e["width"] <= (min(12, 0.8 * min(r - x, b - y)) if dense else 3)
            and (pts >= 2).all()
            and (pts < [r - x + 2, b - y + 2]).all()
            and glyph[pts[:, 1], pts[:, 0]].all()
            and (
                e["width"] <= 3
                or (
                    not e["closed"]
                    and (
                        _contained(pts, pen, glyph)
                        or (
                            flat
                            and dense
                            and np.array_equal(e["points"], np.rint(e["points"]))
                            and flat_envelope(pts, e["width"], glyph)
                        )
                    )
                )
            )
        )
        if local:
            selected.append(i)
        cv2.polylines(erase if local else keep, [pts], e["closed"], 1, pen)
    if not selected:
        return "no_strokes", []
    if (erase & wire & (1 - keep)).any():
        return "wire", []
    # Preserve any path entering the box. A seam pixel on the rim is
    # tolerable, a crossing or a second text outline is not.
    if (keep & glyph)[3:-3, 3:-3].any() or (keep & glyph).sum() > 0.12 * glyph.sum():
        return "shared", []
    near = np.ones((3, 3), np.uint8)
    if (cv2.dilate(erase, near) & glyph).sum() < 0.75 * glyph.sum() or (
        erase & (1 - cv2.dilate(glyph, near))
    ).sum() > 0.1 * erase.sum():
        return "coverage", []
    return "trial", selected


def select(
    ink, plan, records, risk, guesses, outcomes, *, spaced_proof=False, inclined_proof=False
):
    """Derive a disjoint delete/insert set. Never clip, join or re-fit a path."""
    entities = plan["entities"]
    index = _index(entities)
    clean = isolate_rules(ink)
    count = len(plan["label_targets"])
    blocked = reserve(np.zeros_like(ink), records, plan["label_targets"], [], risk)
    cuts = {}
    accepted = []
    outcomes = list(outcomes)
    for g in guesses:
        if g.get("witness") == "ruled":
            raise ValueError("measurement only")
        if inclined_proof:
            from .inclined_proof import validate_edit

            if spaced_proof:
                raise ValueError("mixed proof profiles")
            validate_edit(g)
        elif g.get("witness") == "inclined":
            raise ValueError("unmarked inclined trial")
        x, y, r, b = g["box"]
        if not (3 <= x < r <= ink.shape[1] - 3 and 3 <= y < b <= ink.shape[0] - 3):
            raise ValueError("nonlocal trial")
        window = g["window"]
        if blocked[y - 2 : b + 2, x - 2 : r + 2].any():
            outcomes[window] = "protected"
            continue
        result, ids = _owned(
            ink,
            clean,
            entities,
            index,
            g["box"],
            dense="arbitration" in g or spaced_proof or inclined_proof,
            flat=g.get("arbitration", {}).get("weight_checked", False),
        )
        outcomes[window] = result
        if result == "trial":
            if any(i in cuts for i in ids):
                raise ValueError("shared stroke")
            cuts.update(dict.fromkeys(ids, window))
            blocked[y:b, x:r] = 1
            accepted.append(dict(g, index=count + len(accepted)))
    labels = [{"rotation": 0, **q["label"]} for q in accepted]
    remaining = [e for i, e in enumerate(entities) if i >= count and i not in cuts]
    updated = dict(
        plan,
        entities=entities[:count] + labels + remaining,
        label_targets=plan["label_targets"] + [q["box"] for q in accepted],
    )
    return updated, accepted, cuts, outcomes
