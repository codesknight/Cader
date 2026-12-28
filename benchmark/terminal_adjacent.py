"""Read-only sensitivity of two adjacent jumpers landing on one outer pair."""

from collections import Counter
from itertools import permutations
from math import dist, isfinite

from terminal_contact_repair import _declarations
from terminal_jumper import EPS, pair
from terminal_observation import links
from terminal_revision import _shape, _tips


def _delta(source, other):
    counts = Counter(map(_shape, source))
    changed = counts - Counter(map(_shape, other))
    found = [line for line in source if _shape(line) in changed]
    if (
        changed.total() != 2
        or len(found) != 2
        or len({line[4] for line in source}) != len(source)
    ):
        raise ValueError("expected exactly two isolated changes")
    return sorted(found, key=_tips)


def _crossed(ports, line):
    (x, y), (u, v) = _tips(line)
    return [
        m["handle"]
        for p in ports
        if (m := p.get("marker"))
        and x < m["x"] < u
        and abs(m["y"] - y - (v - y) * (m["x"] - x) / (u - x)) <= m["r"] + EPS
    ]


def _tolerances(values):
    thresholds = list(values)
    if any(
        isinstance(t, bool)
        or not isinstance(t, (int, float))
        or not isfinite(t)
        or t < 0
        for t in thresholds
    ):
        raise ValueError("expected finite nonnegative anchor distances")
    return sorted({0.0, EPS, *thresholds})


def review_adjacent(ports, baseline, current, declared, *, tolerances=()):
    """Measure both origin assignments, without choosing either one.

    The declared path A-B-C must be replaced by two A-C segments crossing B.
    Assume only the tips at B moved. Tolerance is the maximum observed distance
    between a retained outer tip and its baseline, in drawing units. It is not
    a positioning guarantee. Neither LINE order nor handle implies lineage.
    """
    thresholds = _tolerances(tolerances)
    required, valid = _declarations(ports, declared)
    if any(
        not all(isfinite(z) for z in line[:4])
        for lines in (baseline, current)
        for line in lines
    ):
        raise ValueError("nonfinite line geometry")
    old = _delta(baseline, current)
    new = _delta(current, baseline)
    if len({v[5] for v in old + new}) != 1:
        raise ValueError("different layers")
    strict = {h["line"]: h for h in links(ports, baseline) if not h["review"]}
    if {h["pair"] for h in strict.values()} != required or any(
        v[4] not in strict for v in old
    ):
        raise ValueError("expected strictly observed declared contacts")
    left, right = [strict[v[4]] for v in old]
    common = set(left["pair"]) & set(right["pair"])
    markers = [*left["markers"], right["markers"][1]]
    if (
        len(common) != 1
        or left["markers"][1] != right["markers"][0]
        or len(set(markers)) != 3
    ):
        raise ValueError("expected adjacent contacts")
    middle = next(iter(common))
    outer = pair(*(set(left["pair"]) ^ set(right["pair"])))
    marker_names = {
        p["marker"]["handle"]: (p["strip"], p["terminal"])
        for p in ports
        if "marker" in p
    }
    if (
        len(marker_names) != sum("marker" in p for p in ports)
        or marker_names.get(markers[1]) != middle
        or any(valid[v] != 1 for v in (*outer, middle))
    ):
        raise ValueError("ambiguous markers")
    observed = [h for h in links(ports, current) if h["pair"] == outer]
    if (
        len(observed) != 2
        or {t["line"] for t in observed} != {v[4] for v in new}
        or any(
            h["review"] != "duplicate_link"
            or h["markers"] != markers[::2]
            or not all(abs(g) <= EPS for g in h["gaps"])
            for h in observed
        )
        or any(_crossed(ports, v) != [markers[1]] for v in new)
    ):
        raise ValueError(
            "expected two outer connections crossing only the shared marker"
        )

    alternatives = []
    for order in permutations(new):
        distances = [dist(_tips(old[i])[i], _tips(order[i])[i]) for i in range(2)]
        alternatives.append(
            dict(
                current_by_original=[v[4] for v in order],
                anchor_distances=distances,
                required_tolerance=max(distances),
            )
        )
    return dict(
        original_pairs=[left["pair"], right["pair"]],
        shared=middle,
        observed_pair=outer,
        coincident=_shape(new[0]) == _shape(new[1]),
        alternatives=alternatives,
        profile=[
            dict(
                tolerance=t,
                compatible=sum(v["required_tolerance"] <= t for v in alternatives),
            )
            for t in thresholds
        ],
        status="review",
        edits=[],
        remove=[],
        write_authorized=False,
        signoff_verified=False,
    )


def review_models(reference, damaged, declared, *, tolerances=()):
    """Use the same layer, model-space and inventory guards as DXF histories."""
    from terminal_history import _model

    ports, old, context, styles = _model(reference)
    _, new, updated, other = _model(damaged)
    if context != updated:
        raise ValueError("model context changed")
    if (
        len({tag for changes in (styles - other, other - styles) for _, tag in changes})
        != 1
    ):
        raise ValueError("incompatible line properties")
    return review_adjacent(ports, old, new, declared, tolerances=tolerances)
