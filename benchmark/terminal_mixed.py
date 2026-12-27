"""Conservative, location-blind diagnosis of mixed jumper faults on copies."""

from collections import Counter
from itertools import islice
from math import sqrt

from terminal_jumper import EPS, contacts, diagnose, pair


def _assignments(lost, options, *, required=frozenset()):
    """Yield complete injective explanations covering every required observation."""

    def visit(todo, used, chosen):
        if len(required - used) > len(todo):
            return
        if not todo:
            yield chosen
            return
        first, *rest = todo
        for edge in sorted(options[first]):
            if edge not in used:
                yield from visit(rest, used | {edge}, chosen + [(first, edge)])

    yield from visit(
        sorted(lost, key=lambda item: (len(options[item]), item)), set(), []
    )


def _assign(lost, options, *, required=frozenset()):
    """Enumerate at most two distinct injective explanations, never break a tie."""
    return list(islice(_assignments(lost, options, required=required), 2))


def explain(result, hits, reference, inventory=None):
    """An optional prior identity map is independent of fault positions.

    This assumes that handles survive an edit within one drawing lineage.
    Extra handles are reported, never deleted. The map must cover all declared
    edges, including those which still appear intact.
    """
    opened = [h["pair"] for h in result["open_candidates"]]
    lost = set(result["missing"]) - set(opened)
    extra = set(result["unexpected"])
    if not 0 < len(lost) <= 8 or len(extra) > 8 or len(set(opened)) != len(opened):
        return []
    options = {edge: set() for edge in lost}
    for missing, observed in result["miswire_candidates"]:
        if missing in options:
            options[missing].add(observed)
    if inventory is not None:
        old = {k: pair(*v) for k, v in inventory.items()}
        now = {h["handle"]: h for h in hits}
        if (
            Counter(old.values()) != Counter(reference)
            or len(now) != len(hits)
            or not old.keys() <= now.keys()
        ):
            return []
        for handle, key in old.items():
            current = now[handle]
            if key in lost:
                if not current["exact"]:
                    return []
                options[key] &= {current["pair"]}
            elif current["pair"] != key or current["exact"] == (key in opened):
                return []
    return _assign(lost, options)


def _shorten(line, missing, observed, marks, lines, registered):
    """Recreate only a strict subset of the current straight segment."""
    x, y, u, v, h, layer = line
    common = set(missing) & set(observed)
    if len(common) != 1 or missing[0][0] != missing[1][0]:
        return None
    anchor = next(iter(common))
    target = next(iter(set(missing) - common))
    old = next(iter(set(observed) - common))
    left = marks[anchor]["x"] < marks[old]["x"]
    start = left != (x < u)
    cy = y if start else v
    ring = marks[target]
    dy = cy - ring["y"]
    if abs(dy) > 0.05 * ring["r"] or abs(y - v) > 1e-8:
        return None
    rim = ring["x"] + (-1 if left else 1) * sqrt(ring["r"] ** 2 - dy**2)
    if not min(x, u) + EPS < rim < max(x, u) - EPS:
        return None
    # Reject unmodelled branches ending on the removed interval. Preserve
    # fully overlaid same-layer fragments as explicit review items.
    lo, hi = sorted((rim, x if start else u))
    overlaps = []
    for a, b, c, d, key, other_layer in lines:
        if key not in registered and any(
            lo - EPS <= s <= hi + EPS and abs(t - cy) <= EPS
            for s, t in ((a, b), (c, d))
        ):
            if (
                other_layer == layer
                and abs(b - d) <= EPS
                and lo - EPS <= min(a, c)
                and max(a, c) <= hi + EPS
            ):
                overlaps.append(key)
                continue
            return None
    edit = dict(
        handle=h,
        expected=[[x, y, 0], [u, v, 0]],
        endpoint={"start" if start else "end": [rim, cy, 0]},
    )
    return (
        edit,
        ((rim, y, u, v, h, layer) if start else (x, y, rim, v, h, layer)),
        overlaps,
    )


def mixed(report, lines, circles, declarations, inventory=None):
    """Return proposals only. Never infer authority to write from an inventory."""
    if isinstance(declarations, dict) and "inventory" in declarations:
        declarations = dict(declarations)
        inventory = declarations.pop("inventory")
        if not isinstance(inventory, dict):
            raise ValueError("expected a full prior jumper inventory")
    state = diagnose(report, lines, circles, declarations)
    raw = declarations["pairs"] if isinstance(declarations, dict) else declarations
    reference = [pair(*edge) for edge in raw]
    hits = contacts(report["ports"], lines)
    if not state["unexpected"]:
        if inventory is not None:
            current = {item["handle"]: item["pair"] for item in hits}
            prior = {h: pair(*edge) for h, edge in inventory.items()}
            if Counter(prior.values()) != Counter(reference) or any(
                current.get(h) != key for h, key in prior.items()
            ):
                state.update(status="review", edits=[])
        return state
    exact = {h["pair"]: h for h in hits if h["exact"]}
    plans = explain(state, hits, reference, inventory)
    state.update(explanations=plans, identity_evidence=inventory is not None)
    by_id = {line[4]: line for line in lines}
    marks = {
        (p["strip"], p["terminal"]): p["marker"]
        for p in report["ports"]
        if "marker" in p and not set(p["issues"]) - {"unlabelled"}
    }
    if (
        len(plans) != 1
        or len(state["missing"]) > 8
        or len(plans[0]) != len(state["unexpected"])
        or len(by_id) != len(lines)
        or any(k not in marks for edge in reference + state["unexpected"] for k in edge)
        or any(n != 1 for n in Counter(h["pair"] for h in hits).values())
        or len({by_id[h["handle"]][5] for h in hits if h["exact"]}) != 1
    ):
        return state
    edits = []
    state["collinear_review"] = []
    for missing, extra in plans[0]:
        handle = exact[extra]["handle"]
        change = _shorten(
            by_id[handle],
            missing,
            extra,
            marks,
            lines,
            {hit["handle"] for hit in hits if hit["exact"]}
            | {hit["handle"] for hit in state["open_candidates"]},
        )
        if change is None:
            return state
        edit, by_id[handle], overlaps = change
        state["collinear_review"].extend(overlaps)
        edits.append(edit)
    gaps = diagnose(report, list(by_id.values()), circles, declarations)
    if gaps["status"] not in {"proposed_copy_repair", "declared_pairs_match"}:
        return state
    for edit in gaps["edits"]:
        h = edit["handle"]
        x, y, u, v, _, layer = by_id[h]
        if "start" in edit["endpoint"]:
            x, y, _ = edit["endpoint"]["start"]
        else:
            u, v, _ = edit["endpoint"]["end"]
        by_id[h] = (x, y, u, v, h, layer)
        edits.append(edit)
    final = diagnose(report, list(by_id.values()), circles, declarations)
    if (
        len(edits) != len(state["missing"])
        or len({e["handle"] for e in edits}) != len(edits)
        or final["status"] != "declared_pairs_match"
        or final["review"]
        != [h for h in state["review"] if h["pair"] not in state["missing"]]
    ):
        return state
    state.update(edits=edits, status="proposed_copy_repair")
    return state
