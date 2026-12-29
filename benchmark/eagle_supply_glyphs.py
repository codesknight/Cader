"""Local vector windows on the registered Boron print. No text interpretation."""

from collections import Counter
from itertools import pairwise

from walrus_sheet import require

_GRAY = (0.501960784,) * 3


def _paths(page):
    # Retain both grays and all widths for the boundary check. Filtering for
    # the expected text style first would silently admit a contaminated window.
    for obj in (*page.lines, *page.curves):
        r, g, b = obj["stroking_color"]
        if r == g == b:
            pts = tuple(complex(*p) for p in obj["pts"])
            xs = [p.real for p in pts]
            ys = [p.imag for p in pts]
            yield (min(xs), min(ys), max(xs), max(ys)), pts, obj


def _window(paths, origin, limits, expected, rotate=False):
    """Whole paths only. A straddling envelope makes this window unusable."""
    left, top, right, bottom = limits
    x, y = origin.real, origin.imag
    hits = []
    for (x0, y0, x1, y1), pts, obj in paths:
        if x1 < x + left or x0 > x + right or y1 < y + top or y0 > y + bottom:
            continue
        if x0 < x + left or x1 > x + right or y0 < y + top or y1 > y + bottom:
            return None
        hits.append((pts, obj))
    # Protect the position independently of translation-normalized shape.
    # These offsets are measurements on this edition, not a font convention.
    corner = complex(
        min(q.real for ps, _ in hits for q in ps),
        min(q.imag for ps, _ in hits for q in ps),
    )
    require(abs(corner - origin - expected) < 0.09, "shifted word")
    result = []
    for pts, obj in hits:
        require(
            obj["stroking_color"] == _GRAY
            and obj["linewidth"] == 0.18
            and obj["stroke"]
            and not obj["fill"]
            and len(pts) >= 2
            and "".join(op[0] for op in obj["path"]) == "m" + "l" * (len(pts) - 1)
            and all(a != b for a, b in pairwise(pts)),
            "unexpected glyph geometry",
        )
        # The authored PDF uses a 0.06 pt vector grid. Work in integer grid
        # coordinates so a one-step comparison never depends on float noise.
        row = []
        for point in pts:
            q = (1j if rotate else 1) * point / 0.06
            rounded = complex(round(q.real), round(q.imag))
            require(abs(q - rounded) < 1e-6, "off-grid path")
            row.append(rounded)
        result.append(tuple(row))
    return tuple(result)


def _normalize(paths):
    corner = complex(
        min(p.real for line in paths for p in line),
        min(p.imag for line in paths for p in line),
    )
    return [tuple(p - corner for p in line) for line in paths]


def _same(left, right):
    if not left or not right or len(left) != len(right):
        return False
    candidates = _normalize(right)
    used = set()
    for path in _normalize(left):
        hits = [
            i
            for i, other in enumerate(candidates)
            if len(path) == len(other)
            and any(
                all(
                    abs(p.real - q.real) <= 1 and abs(p.imag - q.imag) <= 1
                    for p, q in zip(path, order, strict=True)
                )
                for order in (other, other[::-1])
            )
        ]
        if len(hits) != 1 or hits[0] in used:
            return False
        used.add(hits[0])
    return True


def _challenge(target, explicit):
    omitted = replaced = 0
    for i in range(len(target)):
        head, tail = target[:i], target[i + 1 :]
        require(not _same(head + tail, explicit), "accepted omission")
        omitted += 1
        for j, other in enumerate(target):
            if i != j:
                require(
                    not _same(head + (other,) + tail, explicit), "accepted substitution"
                )
                replaced += 1
    return {"omissions_rejected": omitted, "substitutions_rejected": replaced}


def measure(page, instance, explicit, default, controls):
    """Compare one instance with both remote labels and the untouched peers."""
    paths = list(_paths(page))
    labels = (-2.2, -7.05, 0.16, 0.16)
    target = _window(paths, instance, (-3.2, -3.4, -0.6, 3.9), -2.76 - 2.82j)
    owner = _window(paths, explicit, labels, -1.92 - 6.36j)
    library = _window(paths, default, labels, -1.92 - 6.6j)
    words = target, owner, library
    require(all(words), "incomplete target")
    sizes = [len(w) for w in words]
    segments = [sum(len(s) - 1 for s in w) for w in words]
    require(
        sizes == [19, 19, 14]
        and segments == [35, 35, 32]
        and _same(target, owner)
        and not _same(target, library)
        and not _same(owner, library),
        "unconfirmed glyphs",
    )
    accepted, refused = Counter(), Counter()
    for anchor, rot in controls:
        if rot == "MR0":
            refused[rot] += 1
            continue
        bounds = {"R0": (-1.19, 2.7, 6.01, 5.03), "R270": (-5.03, -1.19, -2.7, 6.01)}[
            rot
        ]
        corner = -0.9 + 2.94j if rot == "R0" else -4.86 - 0.9j
        marks = _window(paths, anchor, bounds, corner, rotate=rot == "R0")
        if marks is None:
            refused[rot] += 1
            continue
        require(
            _same(marks, library) and not _same(marks, target),
            "unexpected control glyphs",
        )
        accepted[rot] += 1
    require(
        accepted == {"R0": 13, "R270": 1} and refused == {"MR0": 1, "R0": 1, "R270": 1},
        "different control coverage",
    )
    return {
        "instance_paths": sizes[0],
        "explicit_paths": sizes[1],
        "default_paths": sizes[2],
        "instance_segments": segments[0],
        "explicit_segments": segments[1],
        "default_segments": segments[2],
        "same_symbol_controls": len(controls),
        "controls_upright": accepted["R0"],
        "controls_rotated": accepted["R270"],
        "controls_crossing_boundary": refused["R0"] + refused["R270"],
        "controls_mirrored": refused["MR0"],
        "instance_matches_explicit": True,
        "instance_matches_default": False,
        **_challenge(target, owner),
    }
