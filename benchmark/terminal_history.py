"""Read-only interval evidence for ambiguous jumper histories.

Assumptions outside this module: same drawing lineage, same terminal inventory,
ordered complete LINE snapshots, single move per affected original, additions
already in their final state, and no deletions or reversions. A digest binds a
snapshot to supplied geometry. It cannot establish any of those assumptions.
"""

from collections import Counter
from itertools import combinations

from terminal_jumper import contacts
from terminal_mixed import _assignments
from terminal_revision import _shape, reconcile, snapshot_digest


def _cuts(frames, old, new):
    """Compare all LINEs, including unrelated geometry and duplicates."""
    start = Counter(map(_shape, frames[0]))
    end = Counter(map(_shape, frames[-1]))
    gone = Counter(old.values())
    added = Counter(new.values())
    if (
        start - end != gone
        or end - start != added
        or any(start[k] != 1 for k in gone)
        or any(end[k] != 1 for k in added)
    ):
        return None
    stable = start & end
    previous = (set(), set())
    result = []
    for index, lines in enumerate(frames[1:-1], 1):
        items = Counter(map(_shape, lines))
        if not stable <= items <= start | end:
            return None
        lost = {e for e, k in old.items() if not items[k]}
        arrived = {h for h, k in new.items() if items[k]}
        if (
            not previous[0] <= lost
            or not previous[1] <= arrived
            or not 0 <= len(arrived) - len(lost) <= len(new) - len(old)
        ):
            return None
        if previous == (lost, arrived):
            continue
        previous = lost, arrived
        if len(arrived) < len(new):
            result.append((index, lost, arrived))
    return result


def _minimum(cuts, excluded):
    """All smallest subsets retaining exactly the same surviving histories."""
    if not excluded:
        return [[]]
    for size in range(1, len(cuts) + 1):
        answers = []
        for selection in combinations(range(len(cuts)), size):
            mask = sum(1 << k for k in selection)
            if all(mask & veto for veto in excluded):
                answers.append([cuts[i][0] for i in selection])
        if answers:
            return answers
    raise AssertionError("full history must cover every exclusion")


def _screen(summary, options, active, cuts):
    required = active - set(summary["fixed_extras"]) - set(summary["disputed_extras"])
    # Each original must vanish in the very interval in which its changed
    # shape appears. Simultaneous changes provide no within-interval order.
    vetoes = {
        (edge, h): sum(
            1 << i
            for i, (_, gone, arrived) in enumerate(cuts)
            if (edge in gone) != (h in arrived)
        )
        for edge, choices in options.items()
        for h in choices
    }
    excluded = Counter()
    counts = {h: Counter() for h in active}
    accepted = 0
    for way in _assignments(options, options, required=required):
        mask = 0
        for item in way:
            mask |= vetoes[item]
        if mask:
            excluded[mask] += 1
            continue
        accepted += 1
        for edge, h in way:
            counts[h][edge] += 1
    if accepted + excluded.total() != summary["explanations"] or not accepted:
        return None
    return dict(
        remaining=accepted,
        minimum_checkpoints=_minimum(cuts, excluded),
        checkpoints=[
            dict(
                index=k,
                disappeared=len(lost),
                appeared=len(seen),
                excluded_alone=sum(
                    n for mask, n in excluded.items() if mask & (1 << i)
                ),
            )
            for i, (k, lost, seen) in enumerate(cuts)
        ],
        origins=[
            dict(
                current=h,
                if_added=accepted - counts[h].total(),
                by_original=[
                    dict(pair=k, explanations=n) for k, n in sorted(counts[h].items())
                ],
            )
            for h in sorted(active)
        ],
    )


def review_history(ports, declared, snapshots):
    """Filter a certified ambiguity by ordered (lines, snapshot_digest) pairs.

    Include the original and final snapshots. Intermediate snapshots may skip
    edits, and may show additions before any original was moved. Only endpoint
    geometry and layer multiplicity are compared across snapshots. Indices are
    zero-based. Consecutive identical snapshots use their first index.
    """
    if len(snapshots) < 2:
        raise ValueError("original and final snapshots required")
    frames = []
    digests = []
    for lines, pin in snapshots:
        frozen = tuple(map(tuple, lines))
        if (
            any(len(line) != 6 for line in frozen)
            or len({line[4] for line in frozen}) != len(frozen)
            or snapshot_digest(frozen) != pin
        ):
            raise ValueError("invalid or stale LINE snapshot")
        frames.append(frozen)
        digests.append(pin)
    answer = dict(
        status="review",
        digests=digests,
        edits=[],
        remove=[],
        write_authorized=False,
        signoff_verified=False,
        history_verified=False,
    )
    report = reconcile(ports, frames[0], frames[-1], declared)
    summary = report.get("consensus")
    if report["status"] != "ambiguous" or not summary:
        return answer
    answer.update(
        explanations=summary["explanations"],
        max_disputed_tip_delta=summary["max_disputed_tip_delta"],
    )
    options = {m["original"]: {m["current"]} for m in summary["fixed_matches"]}
    options.update(
        (m["original"], set(m["candidates"])) for m in summary["disputed_matches"]
    )
    active = set(summary["fixed_extras"]).union(*options.values())
    original = {
        h["handle"]: h["pair"]
        for h in contacts(ports, frames[0])
        if h["exact"] and h["pair"] in options
    }
    old = {original[v[4]]: _shape(v) for v in frames[0] if v[4] in original}
    new = {v[4]: _shape(v) for v in frames[-1] if v[4] in active}
    if old.keys() != options.keys() or new.keys() != active:
        return answer
    cuts = _cuts(frames, old, new)
    selected = None if cuts is None else _screen(summary, options, active, cuts)
    if not selected:
        return dict(answer, status="inconsistent")
    return dict(
        answer,
        **selected,
        status="conditional_unique" if selected["remaining"] == 1 else "ambiguous",
    )


def _model(doc):
    from terminal_contact_repair import editable_line
    from terminal_copy import entity_tags
    from terminal_strip import primitives, reconstruct

    report = reconstruct(doc)
    lines = primitives(doc)[1]
    visible = {line[4]: _shape(line) for line in lines}
    fixed = Counter()
    styles = Counter()
    for entity in doc.modelspace():
        tags = entity_tags(doc, entity)
        handle = entity.dxf.handle
        if handle in visible and editable_line(doc, handle):
            attrs = tuple((k, v) for k, v in tags if k not in {10, 11, 20, 21, 30, 31})
            styles[visible[handle], attrs] += 1
        else:
            fixed[tags] += 1
    layers = Counter(
        (layer.dxf.name, layer.is_off(), layer.is_frozen(), layer.is_locked())
        for layer in doc.layers
    )
    inventory = Counter(
        (
            p["strip"],
            p["terminal"],
            tuple(p["bounds"]),
            p["cap"],
            tuple(sorted(p["issues"])),
            p.get("reference"),
            tuple(p.get("marker", {}).get(k) for k in ("x", "y", "r")),
        )
        for p in report["ports"]
    )
    edges = Counter((tuple(e["local"]), tuple(e["remote"])) for e in report["edges"])
    return (
        report["ports"],
        lines,
        (doc.dxfversion, layers, fixed, inventory, edges),
        styles,
    )


def review_dxf_history(declared, files):
    """Review ordered (DXF path, SHA256) pairs without changing any drawing.

    Require the same model-space context and a common LINE style for all
    changed geometry. This check does not validate block definitions, plotting,
    revision provenance or hidden operations between the supplied versions.
    """
    import ezdxf
    from field_evidence import read_frozen

    files = list(files)
    if len(files) < 2:
        raise ValueError("original and final DXF required")
    snapshots = []
    changed_styles = set()
    for i, (path, digest) in enumerate(files):
        if path.suffix.lower() != ".dxf":
            raise ValueError("expected DXF")
        read_frozen(path, digest)
        ports, lines, context, styles = _model(ezdxf.readfile(path))
        if i == 0:
            original = ports
            stable = context
            baseline = styles
        else:
            if context != stable:
                raise ValueError("model context changed")
            for delta in (styles - baseline, baseline - styles):
                changed_styles.update(style for _, style in delta)
            if len(changed_styles) > 1:
                raise ValueError("inconsistent LINE styles")
        snapshots.append((lines, snapshot_digest(lines)))
    result = review_history(original, declared, snapshots)
    for path, digest in files:
        read_frozen(path, digest)
    return dict(result, source_digests=[d for _, d in files])
