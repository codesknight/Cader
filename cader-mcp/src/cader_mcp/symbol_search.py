"""Local symbol retrieval. All coordinates and reused shapes are checked on this crop."""

from collections import Counter

import cv2
import numpy as np
from skimage.morphology import skeletonize

from .drawing_priors import interior_box, primitives


def bodies(edges):
    """Keep the complete block and optionally omit terminal leads ending at junctions."""
    yield edges
    degrees = Counter(map(tuple, edges.reshape(-1, 2)))
    leads = []
    for a, b in edges:
        terminal, joint = sorted((degrees[tuple(a)], degrees[tuple(b)]))
        leads.append(terminal == 1 and joint >= 3 and np.min(abs(a - b)) == 0)
    body = edges[~np.asarray(leads)]
    if 3 <= len(body) < len(edges) and np.ptp(body.reshape(-1, 2), axis=0).min() >= 80:
        yield body


def variants(template):
    for edges in bodies(np.asarray(template["edges"], dtype=float) * [1, -1]):
        for k in range(8):
            angle = k * np.pi / 4
            c, s = np.cos(angle), np.sin(angle)
            rotated = edges @ np.array([[c, s], [-s, c]])
            low = rotated.min((0, 1))
            span = rotated.max((0, 1)) - low
            yield (rotated - low - span / 2) / span.max()


def samples(edges):
    # Evenly spaced probes by length, independent of the number of chords.
    length = np.linalg.norm(edges[:, 1] - edges[:, 0], axis=1)
    ends = length.cumsum()
    p = (np.arange(96) + 0.5) * ends[-1] / 96
    i = np.searchsorted(ends, p)
    t = ((ends[i] - p) / length[i])[:, None]
    return edges[i, 0] * t + edges[i, 1] * (1 - t)


def split_wires(ink):
    """Cut long, unbranched axial spans on a disposable localization mask."""
    core = skeletonize(ink > 0).astype(np.uint8)
    cut = np.zeros_like(core)
    for view, target in ((core, cut), (core.T, cut.T)):
        side = cv2.dilate(
            view, np.array([[1], [0], [1]], np.uint8), borderType=cv2.BORDER_CONSTANT, borderValue=0
        )
        straight = view & (1 - side)
        long = cv2.morphologyEx(
            straight,
            cv2.MORPH_OPEN,
            np.ones((1, 11), np.uint8),
            borderType=cv2.BORDER_CONSTANT,
            borderValue=0,
        )
        target |= long
    return core & (1 - cut)


def boxes_for(ink):
    # Always return to the raw patch for verification, even if a cut removed part of a glyph.
    yield cv2.boundingRect(ink)
    yield interior_box(ink)
    for mask in (split_wires(ink), ink):
        _, _, stats, _ = cv2.connectedComponentsWithStats(mask)
        for i in np.argsort(-stats[1:, 4])[:12] + 1:
            x, y, w, h = map(int, stats[i, :4])
            if min(w, h) < 8:
                continue
            if mask is not ink:
                # Thinning loses a tangent pixel where a wire enters a round body.
                if abs(w - h) in (1, 2) and min(w, h) >= 20:
                    size = max(w, h)
                    yield x - (size - w + 1) // 2, y - (size - h + 1) // 2, size, size
                # Restore pen edges lost by thinning, limited to the immediate neighborhood.
                x0, y0 = max(x - 2, 0), max(y - 2, 0)
                a, b, c, d = cv2.boundingRect(ink[y0 : y + h + 2, x0 : x + w + 2])
                yield x0 + a, y0 + b, c, d
                yield x, y, w, h
            else:
                yield x, y, w, h


def projected(patch, edges):
    mask = np.zeros_like(patch)
    for a, b in np.rint(edges).astype(int):
        cv2.line(mask, a, b, 1)
    margin = np.ones((3, 3), np.uint8)
    if np.any(mask > cv2.dilate(patch, margin)):
        return None
    return mask


def has_context(ink, box, shapes):
    """Require a visible attached lead or a closed ring with internal detail.

    Small glyphs can match both a symbol and its repetitions. Do not infer a
    connection across a gap or use pixels outside the authorized query.
    """
    if len(shapes) >= 3 and any(s["kind"] == "circle" for s in shapes):
        return True
    x, y, u, v = box
    for m, left, t, r, b in ((ink, x, y, u, v), (ink.T, y, x, v, u)):
        for strip in (m[t:b, : left + 1][:, ::-1], m[t:b, r - 1 :]):
            n = min(9, strip.shape[1])
            if n >= 4 and np.all(strip[:, :n], axis=1).any():
                return True
    return False


class Bank:
    def __init__(self, templates):
        self.entries = [(t["category"], t["basis"], e) for t in templates for e in variants(t)]
        self.samples = np.stack([samples(e) for _, _, e in self.entries])
        self.ratios = np.stack([np.ptp(e.reshape(-1, 2), axis=0) for _, _, e in self.entries])

    def fit(self, patch):
        h, w = patch.shape
        core = skeletonize(patch > 0)
        mass = core.sum()
        if mass < 18 or patch.mean() > 0.55:
            return
        thickness = int(np.clip(round(patch.sum() / mass), 1, 8))
        size = max(w, h) - thickness
        if size < 11:
            return
        center = np.array([w - 1, h - 1]) / 2
        plausible = np.flatnonzero(
            np.max(abs(self.ratios * size + thickness - [w, h]), axis=1) <= 2.1
        )
        if not len(plausible):
            return
        probes = np.rint(self.samples[plausible] * size + center).astype(int)
        xs, ys = probes[..., 0], probes[..., 1]
        distance = cv2.distanceTransform(1 - patch, cv2.DIST_L2, 3)
        cost = distance[ys.clip(0, h - 1), xs.clip(0, w - 1)]
        order = np.argsort(cost.mean(1), kind="stable")
        if np.count_nonzero(cost.max(axis=1) <= 1.5) > 24:
            return
        options = []
        for j in order:
            if cost[j].max() > 1.5:
                continue
            category, basis, edges = self.entries[plausible[j]]
            fit = edges * size + center
            if np.any(fit < -0.001) or np.any(fit > [w - 0.999, h - 0.999]):
                continue
            mask = projected(patch, fit)
            if mask is None:
                continue
            reverse = cv2.distanceTransform(1 - mask, cv2.DIST_L2, 3)[core]
            score = min(float((reverse <= 1.5).mean()), float((cost[j] <= 1.5).mean()))
            if score >= 0.875:
                options.append((score, category, basis, fit))
        if not options:
            return
        score, category, basis, fit = max(options, key=lambda opt: (opt[0], opt[2] == "registered"))
        if score < (0.97 if basis == "vector" else 0.91):
            return
        if any(name != category and s >= score - 0.035 for s, name, _, _ in options):
            return
        return score, category, basis, fit

    def find(self, ink, origin):
        best = None
        for x, y, w, h in list(dict.fromkeys(boxes_for(ink)))[:20]:
            if min(w, h) < 8 or x <= 0 or y <= 0 or x + w >= ink.shape[1] or y + h >= ink.shape[0]:
                continue
            patch = ink[y : y + h, x : x + w]
            result = self.fit(patch)
            if not result:
                continue
            score, category, basis, fit = result
            ox, oy = origin[0] + x, origin[1] + y
            shapes = primitives(patch, fit, [ox, oy])
            # A partial winding inside a complex device cannot identify the device.
            if not shapes and patch.sum() < 0.75 * ink.sum():
                continue
            if not has_context(ink, (x, y, x + w, y + h), shapes):
                continue
            rank = (bool(shapes), score, w * h)
            if best is None or rank > best[0]:
                best = (
                    rank,
                    patch,
                    fit,
                    dict(
                        category=category,
                        basis=basis,
                        similarity=round(score, 4),
                        bounds=[ox, oy, ox + w, oy + h],
                        shapes=shapes,
                        not_source_approval=True,
                    ),
                )
        if best is None:
            return
        _, patch, fit, hint = best
        hint["copies"] = copies(ink, origin, patch, fit, hint)
        hint["lead_shapes"] = leads(ink, origin, [hint, *hint["copies"]])
        return hint


def copies(ink, origin, patch, fit, hint):
    """Reuse one fit only at disjoint, same-scale, same-orientation source occurrences."""
    if not hint["shapes"]:
        return []
    h, w = patch.shape
    scores = cv2.matchTemplate(ink, patch, cv2.TM_CCORR_NORMED)
    left, top = hint["bounds"][:2]
    x, y = left - origin[0], top - origin[1]
    results = []
    for _ in range(12):
        scores[max(y - h + 1, 0) : y + h, max(x - w + 1, 0) : x + w] = 0
        _, peak, _, (x, y) = cv2.minMaxLoc(scores)
        if peak < 0.96 or (len(results) + 2) * len(hint["shapes"]) > 16 or len(results) >= 7:
            break
        if x == 0 or y == 0 or x + w >= ink.shape[1] or y + h >= ink.shape[0]:
            continue
        local = ink[y : y + h, x : x + w]
        if projected(local, fit) is None:
            continue
        ox, oy = origin[0] + x, origin[1] + y
        shapes = primitives(local, fit, [ox, oy])
        if shapes and has_context(ink, (x, y, x + w, y + h), shapes):
            results.append(
                dict(
                    bounds=[ox, oy, ox + w, oy + h],
                    similarity=round(min(1.0, peak), 4),
                    shapes=shapes,
                )
            )
    return results


def leads(ink, origin, placements):
    """Fit thin straight exterior components to the current source, never clone wires."""
    residual = ink.copy()
    centers = np.zeros_like(ink)
    offset = np.array(origin)
    for place in placements:
        x, y, u, v = np.array(place["bounds"]) - np.tile(offset, 2)
        residual[y:v, x:u] = 0
        for shape in place["shapes"]:
            if shape["kind"] == "line":
                a, b = np.rint(np.array([shape["start"], shape["end"]]) - offset).astype(int)
                cv2.line(centers, a, b, 1)
            else:
                c = np.rint(np.array(shape["center"]) - offset).astype(int)
                cv2.circle(centers, c, round(shape["radius"]), 1)
    _, labels, stats, _ = cv2.connectedComponentsWithStats(residual)
    available = min(8, 16 - sum(len(p["shapes"]) for p in placements))
    result = []
    if not available or not centers.any():
        return result
    points = np.argwhere(centers)[:, ::-1]
    touching = cv2.dilate(ink - residual, np.ones((3, 3), np.uint8))
    for index in np.argsort(-stats[1:, 4])[:24] + 1:
        x, y, w, h, area = map(int, stats[index, :5])
        if max(w, h) < 4 or min(w, h) > min(5, max(w, h) / 2):
            continue
        mask = labels[y : y + h, x : x + w] == index
        if h > w:
            mask = mask.T
        rows = mask.sum(0)
        if rows.min() == 0 or rows.max() > rows.min() + 1:
            continue
        mids = (np.arange(mask.shape[0]) @ mask) / rows
        segment = np.array([[0, mids[0]], [len(mids) - 1, mids[-1]]])
        if np.max(abs(mids - np.linspace(mids[0], mids[-1], len(mids)))) > 0.85:
            continue
        if h > w:
            segment = segment[:, ::-1]
        segment = segment + [x, y]
        gaps = np.linalg.norm(segment[:, None] - points, axis=2)
        nearest = gaps.argmin(axis=1)
        contacts = gaps.min(axis=1) <= 2.5
        for k, (px, py) in enumerate(np.rint(segment).astype(int)):
            contacts[k] &= bool(touching[py, px])
        if not contacts.any():
            continue
        segment[contacts] = points[nearest[contacts]]
        if np.linalg.norm(segment[0] - segment[1]) < 3:
            continue
        if projected(ink, [segment]) is None:
            continue
        a, b = np.round(segment + offset, 3).tolist()
        result.append(dict(kind="line", start=a, end=b, width=round(area / max(w, h), 2)))
        if len(result) >= available:
            break
    return result
