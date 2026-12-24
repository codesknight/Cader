"""Source-only rescue of OCR rejected by the initial CAD label filters."""

from collections import Counter

import cv2
import numpy as np

from .sheet_fonts import fit, fit_hz
from .sheet_glyph_verify import verify
from .sheet_identifier import verify_context, verify_identifier
from .source_index import overlap


def window_key(label):
    """Match the axis-aligned crop and rotation requested even for skew OCR quads."""
    xs, ys = zip(*label["quad"], strict=True)
    x, y, r, b = min(xs), min(ys), max(xs), max(ys)
    return x, y, r, b, label.get("angle", 90 if b - y > 1.35 * (r - x) else 0)


def isolate(ink, used, box):
    """Clip measured rules before grouping glyphs, reserving all removed ink for geometry."""
    x, y, r, b = box
    h, w = b - y, r - x
    pad = 24
    left = max(0, x - pad)
    top = max(0, y - pad)
    roi = np.s_[top : b + pad, left : r + pad]
    raw = ink[roi]
    ox, oy = x - left, y - top
    # An axial line must extend beyond a typical glyph. A long stroke wholly
    # inside a word remains protected if it could be part of a conductor.
    length = max(28, min(112, round(2.7 * min(w, h))))
    rules = np.zeros_like(raw)
    for shape in [(1, length), (length, 1)]:
        rules |= cv2.morphologyEx(
            raw,
            cv2.MORPH_OPEN,
            np.ones(shape, np.uint8),
            borderType=cv2.BORDER_CONSTANT,
            borderValue=0,
        )
    rules &= raw
    patch = raw - rules
    _, ids, stats, _ = cv2.connectedComponentsWithStats(patch)
    allowed = []
    pad = min(8, round(min(w, h) * 0.28))
    for i, (a, c, d, e, n) in enumerate(stats[1:].tolist(), 1):
        if n < 2 or not (ox <= a + d / 2 < ox + w and oy <= c + e / 2 < oy + h):
            continue
        if a < 1 or c < 1 or a + d >= raw.shape[1] or c + e >= raw.shape[0]:
            return
        if a < ox - pad or c < oy - pad or a + d > ox + w + pad or c + e > oy + h + pad:
            return
        if max(d, e) > min(w, h) * 2.3:
            return
        allowed.append(i)
    if not allowed:
        return
    mask = np.isin(ids, allowed).astype(np.uint8)
    a, c, d, e = cv2.boundingRect(mask)
    if d < 0.49 * w or e < 0.47 * h or min(d, e) < 6:
        return
    area = np.s_[c : c + e, a : a + d]
    glyph = mask[area]
    if not 0.045 < glyph.mean() < 0.72 or used[roi][area].any() or (patch[area] - glyph).any():
        return
    if np.any(glyph & rules[area]):
        raise ValueError("wire in glyph")
    mx, my = left + a, top + c
    return [mx, my, mx + d, my + e], glyph, bool(rules[oy : oy + h, ox : ox + w].any())


def adjudicate(glyph, turn, value, alternate, labels, box):
    """Change one disputed character only with native, zoomed and identifier evidence."""
    from .sheet_decision import safe

    if (
        not safe(alternate)
        or len(value) != len(alternate)
        or sum(c != d for c, d in zip(value, alternate, strict=True)) != 1
    ):
        return False
    if any(c.isdigit() for c in value + alternate):
        independent = False
        for candidate in labels:
            if candidate["text"] != alternate or candidate["score"] < 0.86:
                continue
            a, c, d, e, angle = window_key(candidate)
            x, y, r, b = box
            common = max(0, min(r, d + 1) - max(x, a)) * max(0, min(b, e + 1) - max(y, c))
            union = (r - x) * (b - y) + (d + 1 - a) * (e + 1 - c) - common
            if angle == turn and common > 0.8 * union:
                independent = True
                break
        if not independent:
            return False
    oriented = np.rot90(glyph, -(turn // 90))
    for region in (
        cv2.resize(oriented, None, fx=3, fy=3, interpolation=cv2.INTER_NEAREST),
        oriented,
    ):
        original = fit(region, value)
        proposed = fit(region, alternate)
        if (
            not original
            or not proposed
            or proposed[0]["score"] < max(0.67, original[0]["score"] + 0.045)
        ):
            return False
    return True


def restore(
    ink,
    used,
    records,
    labels,
    targets,
    *,
    discovered=(),
    second=(),
    rereads=(),
    risk=None,
    instances=(),
):
    blocked = [
        r["bounds"]
        for r in records
        if "shapes" in r or r.get("assembly") in ("open_contact", "split_body")
    ]
    leads = []
    for rec in records:
        for p in rec.get("ports", []):
            x, y = p["start"]
            r, b = p["end"]
            leads.append([min(x, r), min(y, b), max(x, r) + 1, max(y, b) + 1])
    protected = blocked + leads
    rows = []
    audit = Counter()
    new_ids = {id(t) for t in discovered}
    reread = {}
    for t in second:
        key = window_key(t)
        if key in reread and reread[key]["text"] != t["text"]:
            raise ValueError("ambiguous second opinion")
        reread[key] = t
    for t in sorted([*labels, *discovered], key=lambda t: -t["score"]):
        value = t["text"]
        opinion = reread.get(window_key(t))
        if opinion and opinion.get("visual") == "unresolved":
            audit["abstained"] += 1
            continue
        single = len(value) == 1
        if (
            not 1 <= len(value) <= 48
            or not value.isprintable()
            or not any(c.isalnum() for c in value)
            or any(c in '{}\\%"<>\ufffd' or ord(c) > 65535 for c in value)
        ):
            continue
        if t["score"] < (
            0.965 if single else 0.8 if opinion else 0.88 if t.get("confirmed") else 0.92
        ):
            continue
        q = np.asarray(t["quad"])
        x, y = q.min(0).tolist()
        r, b = (q.max(0) + 1).tolist()
        w, h = r - x, b - y
        if not (
            1 <= x < r < ink.shape[1] - 1
            and 1 <= y < b < ink.shape[0] - 1
            and 7 <= min(h, w) <= 125
            and max(h, w) <= 940
        ):
            continue
        disputed_id = (
            opinion is not None
            and opinion["text"] != value
            and any(c.isdigit() for c in value + opinion["text"])
        )
        if used[y:b, x:r].sum() > w * h * 0.015:
            if disputed_id:
                audit["id_context_occupied"] += 1
            continue
        item = isolate(ink, used, [x, y, r, b])
        if not item:
            if disputed_id:
                audit["id_context_isolation"] += 1
            audit["unsupported"] += 1
            continue
        box, glyph, separated = item
        if any(overlap(box, p) > 0 for p in protected):
            if disputed_id:
                audit["id_context_protected"] += 1
            audit["protected"] += 1
            continue
        left, top, right, bottom = box
        vertical = t.get("angle") == 90 or (not single and h > 1.32 * w)
        decision = None
        verified = None
        context = None
        if opinion:
            if value == opinion["text"]:
                decision = "confirmed"
            else:
                if not adjudicate(glyph, opinion["angle"], value, opinion["text"], labels, box):
                    verified = verify(glyph, opinion["angle"], value, opinion["text"])
                    if not verified and not separated:
                        verified = verify_identifier(
                            ink, box, glyph, opinion["angle"], value, opinion["text"], labels
                        )
                    if not verified and disputed_id:
                        if separated:
                            context = "rule"
                        else:
                            context, verified = verify_context(
                                ink,
                                glyph,
                                [x, y, r, b],
                                opinion["angle"],
                                value,
                                opinion["text"],
                                labels,
                                audit,
                            )
                        audit["id_context_" + context] += 1
                    if not verified:
                        audit["abstained"] += 1
                        continue
                value = opinion["text"]
                decision = "revised"
        angles = (90, 270) if vertical else ((0, 90, 270) if single and value.isascii() else (0,))
        fits = []
        for angle in angles:
            oriented = np.rot90(glyph, -(angle // 90))
            if verified and angle == opinion["angle"]:
                best = verified
            elif verified and verified["style"] == "CADER_HZ":
                best = fit_hz(oriented, value)
            else:
                options = (
                    fit(oriented, value, styles=(verified["style"],))
                    if verified
                    else fit(oriented, value)
                )
                best = options[0] if options else None
            if best:
                fits.append((best["score"], angle, best))
        if not fits:
            continue
        fits.sort(key=lambda x: -x[0])
        score, turn, style = fits[0]
        minimum = 0.76 if single else 0.54 if t["score"] >= 0.97 else 0.61
        if score < minimum or not 0.44 < style["ink_ratio"] < 2.25:
            audit["weak_fit"] += 1
            continue
        if single and (min(w, h) > 80 or not value.isalnum()):
            continue
        if vertical and len(fits) > 1 and abs(fits[0][0] - fits[1][0]) < 0.018:
            if t.get("angle") != 90:
                continue
            score, turn, style = next(item for item in fits if item[1] == 90)
            if score < minimum or not 0.44 < style["ink_ratio"] < 2.25:
                continue
        if opinion and turn != opinion["angle"]:
            continue
        at = {0: [left, 1 - bottom], 90: [right - 1, 1 - bottom], 270: [left, -top]}[turn]
        row = dict(
            type="TEXT",
            layer="LABELS",
            value=value,
            at=at,
            height=style["height"],
            factor=style["factor"],
        )
        if turn:
            row["rotation"] = turn
        if style["style"] != "CADER":
            row["style"] = style["style"]
        used[top:bottom, left:right] |= glyph
        targets.append(box)
        rows.append(row)
        if decision:
            audit[decision] += 1
        if verified:
            audit["glyph_verified"] += 1
            if context == "supported":
                audit["id_context_emitted"] += 1
            if verified["style"] == "CADER_TXT":
                audit["identifier_verified"] += 1
        audit["discovered" if id(t) in new_ids else "previous"] += 1
        audit["single"] += int(single)
        audit["near_rule"] += int(separated)
    # Keep accepted masks and all disputed regions out of the local reread.
    from .sheet_recovery import rescue

    rows.extend(rescue(ink, used, protected, [*labels, *discovered], targets, second, audit))
    if rereads:
        new = rescue(ink, used, protected, rereads, targets, second, audit)
        audit["width_recovered"] += len(new)
        rows.extend(new)
    from .cad_sequence import current as sequence_model
    from .sheet_specialty import sequence_vote, supplement

    reader = sequence_vote if sequence_model() is not None else None
    if reader is None:
        audit["instance_sequence_unavailable"] += 1

    rows.extend(
        supplement(
            ink,
            used,
            protected,
            [*labels, *discovered, *rereads],
            targets,
            second,
            audit,
            sequence_reader=reader,
            risk=risk,
        )
    )
    if instances:
        from .sheet_spot_native import review

        recovered = review(ink, used, protected, targets, second, audit, instances, risk)
        rows.extend(recovered)
        audit["local_recovered"] += len(recovered)
    return rows, audit
