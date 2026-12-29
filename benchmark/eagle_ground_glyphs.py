"""Internal vector controls for the four TOS100 sites. No OCR or net assignment."""

from collections import defaultdict
from itertools import permutations

import eagle_power_publication as vector
from walrus_sheet import require

_GRAY = (0.31372549,) * 3
_WIDTH = 0.48
_IDENTITY = vector._Pose(1, False, 1, 0)


def _window(gray, origin, turned, scale, width=6.6):
    """Local page coordinates in pt, relative to the XML text anchor."""
    cells = {}
    for i, edge in enumerate(gray):
        local = tuple((q - origin) * (-1 if turned else -1j) for q in edge)
        if all(
            -0.25 <= p.real <= width * scale and -0.25 <= p.imag <= 2.1 * scale
            for p in local
        ):
            cells[i] = local
    return cells


def _same(template, observed):
    if not template or len(template) != len(observed):
        return False
    hits = vector._match(_IDENTITY, dict(enumerate(template)), list(observed.values()))
    return len(hits) == len(template)


def _alphabet(controls):
    # Split non-target names R1/R2/R4/R18 and the value 10 into 5 pt
    # columns. Infer pitch from the first and last character of R18.
    def column(key, slot):
        return [
            edge
            for edge in controls[key].values()
            if all(5 * slot <= z.real < 5 * (slot + 1) for z in edge)
        ]

    shapes = {
        "R": (column("R18", 0), 0),
        "1": (column("R1", 1), 1),
        "2": (column("R2", 1), 1),
        "4": (column("R4", 1), 1),
        "8": (column("R18", 2), 2),
        "0": (column("10", 1), 1),
    }

    def left(k):
        return min(p.real for edge in shapes[k][0] for p in edge)

    pitch = (left("8") - left("R")) / 2
    require(abs(pitch - 4.98) < 0.01, "character spacing")

    def compose(name):
        return [
            tuple(z + (i - shapes[k][1]) * pitch for z in edge)
            for i, k in enumerate(name)
            for edge in shapes[k][0]
        ]

    require(
        all(_same(compose(key), strokes) for key, strokes in controls.items()),
        "control name",
    )
    return compose


def _near(first, second):
    """Equal-width straight ink segments, including crossing interiors."""
    a, b = first
    c, d = second
    if (
        abs((a + b - c - d).real)
        > abs((b - a).real) + abs((d - c).real) + 2 * _WIDTH + 1e-6
        or abs((a + b - c - d).imag)
        > abs((b - a).imag) + abs((d - c).imag) + 2 * _WIDTH + 1e-6
    ):
        return False

    def side(x, y, point):
        return ((point - x) * (y - x).conjugate()).imag

    return (
        side(a, b, c) * side(a, b, d) < 0
        and side(c, d, a) * side(c, d, b) < 0
        or any(vector._distance(q, second) <= _WIDTH + 1e-6 for q in first)
        or any(vector._distance(q, first) <= _WIDTH + 1e-6 for q in second)
    )


def _ink(gray, groups):
    assigned = set().union(*groups)
    require(len(assigned) == sum(map(len, groups)) == 166, "reused text")
    # Find the separate overprint from geometry, without a PDF path index.
    axes = defaultdict(list)
    for i, (a, b) in enumerate(gray):
        if a.real == b.real:
            axes[0, a.real].append(i)
        elif a.imag == b.imag:
            axes[1, a.imag].append(i)
    short, long = vector._one(
        (i, j)
        for ids in axes.values()
        for i, j in permutations(ids, 2)
        if vector._length(gray[i]) < vector._length(gray[j]) - 1e-6
        and all(vector._distance(pt, gray[j]) < 1e-6 for pt in gray[i])
    )
    measured = round(vector._length(gray[short]) * 1000)
    require(
        {short, long}.isdisjoint(assigned)
        and measured == 2460
        and round(vector._length(gray[long]) * 1000) == 4920
        and _near(gray[short], gray[long]),
        "missing external overlap control",
    )
    pairs = sum(
        _near(gray[i], edge)
        for ids in groups
        for i in ids
        for j, edge in enumerate(gray)
        if j not in ids
    )
    require(pairs == 0, "overlapping annotation")
    return {"gray_close_pairs": pairs, "overlap_control_mpt": measured}


def identify(page, fit, controls, marks, candidates, keys):
    """Assign by names alone. Check equal-value and ground glyphs independently."""
    gray = [
        vector._line(page, l)
        for l in page.lines
        if l["stroking_color"] == _GRAY and l["linewidth"] == _WIDTH
    ]

    def text(q, turned=True, value=False):
        shift = -2.54 + (-3.175j if value else 1.5875j)
        return _window(gray, fit(q + (1j if turned else 1) * shift), turned, fit.scale)

    def ground(q):
        return _window(gray, fit(q - 2.54 - 2.54j), False, fit.scale, 5)

    samples = {k: text(controls[k], k == "R4") for k in ("R1", "R2", "R4", "R18")}
    samples["10"] = text(controls["R1"], False, True)
    compose = _alphabet(samples)
    names = {q: text(q) for q in marks}
    chosen = {
        k: vector._one(q for q, obs in names.items() if _same(compose(k), obs))
        for k in keys
    }
    require(set(chosen.values()) == candidates, "ambiguous resistor names")
    wrong = compose("R11")
    require(
        len(wrong) == len(names[chosen["R14"]]) == 13
        and not _same(wrong, names[chosen["R14"]]),
        "same-count wrong name",
    )
    supply = [list(ground(controls[k]).values()) for k in ("GND1", "GND11")]
    value = list(text(controls["R6"], value=True).values())
    groups = []
    for q in chosen.values():
        v, g = text(q, value=True), ground(q - 10.16j)
        require(
            _same(value, v) and all(_same(ref, g) for ref in supply),
            "inconsistent values",
        )
        groups.extend((set(names[q]), set(v), set(g)))
    counts = [sum(map(len, groups[i::3])) for i in range(3)]
    require(counts == [70, 24, 72], "text inventory")
    return chosen, {
        "name_assignments": 1,
        "name_strokes": counts[0],
        "value_strokes": counts[1],
        "ground_strokes": counts[2],
        "wrong_name_rejected": True,
        **_ink(gray, groups),
    }
