"""Planar ambiguity checks. A geometrical intersection is never a net assignment."""

from bisect import bisect_left, bisect_right
from math import dist


def _tolerance(radius):
    return min(1e-6, radius * 1e-7)


def coincident_markers(doc, banks, circles):
    """Keep the off-row copy of a visible circle, even when row grouping split there."""
    used = {m for row in banks["rows"] for c in row["contacts"] for m in c["circles"]}
    if not used:
        return []
    ordered = sorted(circles)
    xs = [p[0] for p in ordered]
    results = []
    seen = set()
    for x, y, r, h in ordered:
        if h not in used:
            continue
        tol = _tolerance(r)
        for i in range(bisect_left(xs, x - tol), bisect_right(xs, x + tol)):
            u, v, other_r, other = ordered[i]
            error = dist((x, y), (u, v))
            key = tuple(sorted((h, other)))
            if h == other or key in seen or max(error, abs(r - other_r)) > tol:
                continue
            seen.add(key)
            results.append(
                dict(
                    marker=h,
                    other=other,
                    center_distance=error,
                    radius_difference=abs(r - other_r),
                    tolerance=tol,
                    same_layer=doc.entitydb[h].dxf.layer == doc.entitydb[other].dxf.layer,
                    write_authorized=False,
                )
            )
    return results


def _relation(a, b, c, d, tol):
    """Classify the contact of a->b with c->d. End-to-end is handled by path tracing."""
    length, other = dist(a, b), dist(c, d)
    if not length or not other:
        return
    ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    vx, vy = (d[0] - c[0]) / other, (d[1] - c[1]) / other
    # Coordinates of the other segment in the stem's local frame.
    x0, x1 = ((p[0] - a[0]) * ux + (p[1] - a[1]) * uy for p in (c, d))
    y0, y1 = ((p[1] - a[1]) * ux - (p[0] - a[0]) * uy for p in (c, d))
    low, high = max(0.0, min(x0, x1)), min(length, max(x0, x1))
    if max(abs(y0), abs(y1)) <= tol and high - low > tol:
        return "collinear_overlap", low
    for p, offset in ((a, 0.0), (b, length)):
        dx, dy = p[0] - c[0], p[1] - c[1]
        if tol < dx * vx + dy * vy < other - tol and abs(dx * vy - dy * vx) <= tol:
            return "stem_endpoint_inside", offset
    for x, y in ((x0, y0), (x1, y1)):
        if tol < x < length - tol and abs(y) <= tol:
            return "other_endpoint_inside", x
    if (y0 < -tol and y1 > tol) or (y1 < -tol and y0 > tol):
        t = y0 / (y0 - y1)
        at = x0 + t * (x1 - x0)
        if tol < at < length - tol:
            return "interior_crossing", at


class StemContacts:
    """Inspect only already withheld paths. Stop propagation on contact or scan limit."""

    def __init__(self, segments, marks):
        self.segments = segments
        self.marks = marks
        self.remaining = 10_000_000
        self.bounds = [
            (min(a, c), max(a, c), min(b, d), max(b, d), h)
            for a, b, c, d, h, _ in segments.values()
        ]

    def _hits(self, marker, line, a, b, tol):
        self.remaining -= len(self.bounds)
        if self.remaining < 0:
            yield dict(
                marker=marker, line=line, relation="inspection_limit", write_authorized=False
            )
            return
        left, right = min(a[0], b[0]) - tol, max(a[0], b[0]) + tol
        bottom, top = min(a[1], b[1]) - tol, max(a[1], b[1]) + tol
        for x0, x1, y0, y1, h in self.bounds:
            if x0 > right or x1 < left or y0 > top or y1 < bottom or h == line:
                continue
            other = self.segments[h]
            hit = _relation(a, b, other[:2], other[2:4], tol)
            if hit:
                kind, offset = hit
                yield dict(
                    marker=marker,
                    line=line,
                    other=h,
                    relation=kind,
                    offset=offset,
                    tolerance=tol,
                    same_layer=self.segments[line][5] == other[5],
                    write_authorized=False,
                )

    def inspect(self, marker, path):
        """Offsets are measured from the endpoint nearest the preceding path element."""
        pos = self.marks[marker]
        previous = pos[:2]
        for index, line in enumerate(path["lines"]):
            s = self.segments[line]
            a, b = sorted((s[:2], s[2:4]), key=lambda p: dist(previous, p))
            hits = list(self._hits(marker, line, a, b, _tolerance(pos[2])))
            if hits:
                if path["stop"] == "end" or index + 1 < len(path["lines"]):
                    path.update(lines=path["lines"][: index + 1], stop="contact_review", tip=None)
                return hits
            previous = b
        return []
