"""Compare every printed wire in four monochrome proofs, preserving stroke groups.

Calibrate only on unchanged segments. These are plot-space checks. Coincident
ink or a path join is never treated as electrical continuity.
"""

from collections import Counter
from itertools import pairwise
from math import dist, isfinite

from walrus_sheet import require

SCALE = min(1191 / 287, 842 / 204)


def strokes(page):
    require((page.width, page.height) == (1191, 842), "unexpected plot extent")
    result = []
    for path in page.lines + page.curves + page.rects:
        if path["linewidth"] != 0.72:
            continue
        items = path["path"]
        require(
            path["stroke"]
            and not path["fill"]
            and not path["dash"]
            and path["stroking_color"] == (0, 0, 0)
            and len(items) >= 2
            and items[0][0] == "m"
            and all(op[0] == "l" for op in items[1:]),
            "unsupported wire stroke",
        )
        points = tuple((p[0], page.height - p[1]) for _, p in items)
        require(all(isfinite(t) for p in points for t in p), "invalid printed point")
        result.append(points)
    return result


def _approx(p):
    return (p[0] - 131.5) * SCALE + 1191 / 2, (p[1] - 90) * SCALE + 842 / 2


def _fit(samples):
    # Independent scales, no skew. Quantization is 0.12 pt on these proofs.
    def axis(i):
        x = [p[i] for p, q in samples]
        y = [q[i] for p, q in samples]
        require(max(x) - min(x) > 40, "insufficient spread")
        mx, my = sum(x) / len(x), sum(y) / len(y)
        scale = sum((a - mx) * (b - my) for a, b in zip(x, y, strict=True)) / sum(
            (a - mx) ** 2 for a in x
        )
        require(abs(scale - SCALE) < 0.003, "plot scale changed")
        return scale, my - scale * mx

    (sx, tx), (sy, ty) = axis(0), axis(1)
    return lambda p: (sx * p[0] + tx, sy * p[1] + ty)


def register(reference, printed, changed):
    return _register(reference, printed, changed, ())


def _register(reference, printed, changed, frame):
    inventory = [(i, pair) for i, path in enumerate(printed) for pair in pairwise(path)]
    require(
        12 <= len(inventory) == len(reference) <= 500
        and changed
        and changed < reference.keys(),
        "different wire inventory",
    )
    assigned = {}
    groups = [set() for _ in printed]
    taken = set()
    controls = []
    for handle, (a, b) in reference.items():
        u, v = _approx(a), _approx(b)
        hits = []
        for index, (group, (p, q)) in enumerate(inventory):
            for left, right in ((p, q), (q, p)):
                if max(dist(left, u), dist(right, v)) < 1.0:
                    hits.append((index, group, left, right))
        require(len(hits) == 1 and hits[0][0] not in taken, "ambiguous plot mapping")
        index, group, left, right = hits[0]
        taken.add(index)
        groups[group].add(handle)
        assigned[handle] = (left, right)
        if handle not in changed:
            controls.extend(((a, left), (b, right)))
    require(len(controls) >= 16 and all(groups), "incomplete controls")
    transform = _fit(controls + list(frame))
    require(
        all(dist(transform(p), q) <= 0.12 for p, q in frame),
        "inconsistent sheet frame",
    )
    for handle, pair in reference.items():
        require(
            all(
                dist(transform(p), q) <= 0.12
                for p, q in zip(pair, assigned[handle], strict=True)
            ),
            "printed wire endpoint mismatch",
        )
    return assigned, Counter(frozenset(g) for g in groups)


def compare(states, plans, *, double_tee=False):
    changed = {e["handle"] for e in plans}
    size = 6 if double_tee else 4
    require(len(changed) == len(plans) == size, "unexpected wire edits")
    before, groups = states["before"]
    fixed, after = states["fixed"]
    require(
        states["undo"] == states["before"]
        and states["clean"] == states["fixed"]
        and before.keys() == fixed.keys(),
        "wire restoration differs",
    )
    moved = {k for k in before if before[k] != fixed[k]}
    require(moved == changed, "unexplained printed change")
    for e in plans:
        k = e["handle"]
        (side,) = e["endpoint"]
        require(
            side in ("start", "end")
            and [i for i in (0, 1) if before[k][i] != fixed[k][i]]
            == [int(side == "end")],
            "wrong printed wire side",
        )
    return {
        "printed_wires": len(before),
        "changed_endpoints": len(changed),
        "before_strokes": groups.total(),
        "fixed_strokes": after.total(),
        "stroke_grouping_changed": groups != after,
        "review_only": True,
    }
