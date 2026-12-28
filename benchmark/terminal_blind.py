"""Propose local stem repairs from the damaged model alone.

A repeated row is a geometric prior, never evidence of a net or permission to
write. No assumption that every contact should be occupied.
"""

from collections import Counter, defaultdict
from math import dist
from statistics import median

from terminal_banks import inspect_banks
from terminal_contact_repair import editable_line
from terminal_strip import norm, primitives


def _tips(line):
    yield "start", line[:2], line[2:4]
    yield "end", line[2:4], line[:2]


def _profile(row, side, markers, lines):
    """Require consensus on the same side, layer and contact convention."""
    peers = []
    for port in row:
        x, y, r, _ = markers[port["circles"][side]]
        stems = port["stems"][side]
        if not stems:
            continue
        if len(stems) != 1:
            return
        line = lines[stems[0]]
        near, far = sorted((line[:2], line[2:4]), key=lambda p: dist(p, (x, y)))
        if max(abs(near[0] - x), abs(far[0] - x)) > 1e-7 * r:
            return
        peers.append((near[1], far[1] - y, line[5], line[4]))
    if not peers or len({v[3] for v in peers}) != len(peers):
        return
    position = median(v[0] for v in peers)
    reach = median(v[1] for v in peers)
    layer = peers[0][2]
    if not 1.5 * r < abs(reach) < 30 * r or any(
        abs(a - position) > 1e-7 * r
        or abs(b - reach) > 0.15 * abs(reach)
        or other_layer != layer
        for a, b, other_layer, _ in peers
    ):
        return
    return position, reach, layer, [v[3] for v in peers]


def _support(rows, idx, side, markers, lines, shared):
    """A single survivor needs an independent matching row in this model."""
    bank = rows[idx]
    row = bank["contacts"]
    local = _profile(row, side, markers, lines)
    if not local or len(local[3]) >= 2:
        return local
    y, reach, layer, support = local

    def layout(items):
        points = [markers[p["circles"][side]] for p in items]
        x0, y0, r0, _ = points[0]
        return y0, r0, [(x - x0, b - y0, r) for x, b, r, _ in points]

    base, radius, pattern = layout(row)
    for j, other in enumerate(rows):
        entries = other["contacts"]
        if (
            j == idx
            or j in shared
            or bank["kind"] != other["kind"]
            or len(row) != len(entries)
        ):
            continue
        donor = _profile(entries, side, markers, lines)
        if not donor or donor[2] != layer:
            continue
        origin, _, shape = layout(entries)
        if (
            abs((y - base) - (donor[0] - origin)) <= 1e-7 * radius
            and abs(donor[1] - reach) <= 0.1 * abs(reach)
            and not set(support).intersection(donor[3])
            and all(
                dist(a, b) <= 1e-7 * radius for a, b in zip(pattern, shape, strict=True)
            )
        ):
            support.extend(donor[3])
    return local if len(support) >= 2 else None


def _classify(near, far, center, goal, r, others):
    # Only accept an axial gap, or a tip moved to a different marker.
    if abs(near[0] - center[0]) <= 1e-7 * r:
        if (near[1] - goal[1]) * (far[1] - near[1]) > 0 and (
            abs(near[1] - center[1]) > 1.05 * r and abs(far[1] - near[1]) >= r
        ):
            return "gap"
        return None
    targets = [
        k
        for x, y, rad, k in others
        if min(dist(near, (x, y)), abs(dist(near, (x, y)) - rad)) <= 1e-7 * rad
    ]
    if len(targets) == 1:
        return "other_marker"
    return None


def _aligned(row, side, markers):
    points = [markers[p["circles"][side]] for p in row]
    x0, y0, _, _ = points[0]
    return [(x - x0, y - y0, r) for x, y, r, _ in points]


def _anchors(row, side, markers, lines, profile):
    """Index surviving leads and plausible damaged leads by fixed far tip."""
    height, reach, layer, _ = profile
    points = [markers[p["circles"][side]] for p in row]
    result = {}
    for j, (port, (x, y, radius, key)) in enumerate(zip(row, points, strict=True)):
        stems = port["stems"][side]
        for line in lines.values():
            if line[5] != layer or (stems and line[4] not in stems):
                continue
            for _, near, far in _tips(line):
                if abs(far[0] - x) > 1e-7 * radius or abs(
                    far[1] - y - reach
                ) > 0.15 * abs(reach):
                    continue
                if not stems and not _classify(
                    near,
                    far,
                    (x, y),
                    (x, height),
                    radius,
                    [p for p in points if p[3] != key],
                ):
                    continue
                if j in result:
                    return {}
                result[j] = (far[1] - y, line[4])
    return result


def _parallel(rows, idx, side, markers, lines, shared):
    """Transfer the contact offset only across coincident far-tip patterns.

    At least one measured near tip must survive on the two rows combined.
    Inferred tips never serve as observations for a subsequent transfer.
    """
    bank = rows[idx]
    row = bank["contacts"]
    if any(port["stems"][side] for port in row):
        return None
    shape = _aligned(row, side, markers)
    _, base, radius, _ = markers[row[0]["circles"][side]]
    solutions = []
    for j, other in enumerate(rows):
        donor = other["contacts"]
        if (
            idx == j
            or j in shared
            or bank["kind"] != other["kind"]
            or len(row) != len(donor)
        ):
            continue
        if any(
            dist(a, b) > 1e-7 * radius
            for a, b in zip(shape, _aligned(donor, side, markers), strict=True)
        ):
            continue
        profile = _profile(donor, side, markers, lines)
        if not profile:
            continue
        y = markers[donor[0]["circles"][side]][1]
        offset, reach, layer, peers = profile
        projected = (base + (offset - y), reach, layer, peers)
        a = _anchors(donor, side, markers, lines, profile)
        b = _anchors(row, side, markers, lines, projected)
        if len(a) < 3 or a.keys() != b.keys():
            continue
        if any(abs(a[t][0] - b[t][0]) > 1e-7 * radius for t in a):
            continue
        handles = {h for _, h in [*a.values(), *b.values()]}
        if len(handles) == 2 * len(a) and set(peers) <= handles:
            solutions.append((j, profile, projected, sorted(handles)))
    if len(solutions) == 1:
        return solutions[0]
    return None


def _reflections(rows, markers, lines, shared, occupied):
    """Two independent copies of the same facing banks, both missing one side.

    Use only observed outward rim contacts. Require the same empty-side
    far tips in both copies and two equal reaches across each facing pair.
    Never use a projected tip to establish a second projection.
    """
    observations = {}
    for i, bank in enumerate(rows):
        row = bank["contacts"]
        if i in shared or bank["kind"] != "single" or any(p["stems"][0] for p in row):
            continue
        points = [markers[p["circles"][0]] for p in row]
        _, y, r, _ = points[0]
        eps = r * 1e-7
        if any(abs(b - y) > eps or abs(rad - r) > eps for _, b, rad, _ in points):
            continue
        facing = []
        for j, other in enumerate(rows):
            donor = other["contacts"]
            if j == i or other["kind"] != "single" or len(donor) != len(row):
                continue
            base = markers[donor[0]["circles"][0]][1]
            delta = y - base
            if 2 * r < abs(delta) < 10 * r and all(
                dist((x, base, r), markers[p["circles"][0]][:3]) <= eps
                for (x, _, _, _), p in zip(points, donor, strict=True)
            ):
                facing.append((j, base, delta))
        if len(facing) != 1:
            continue
        j, base, delta = facing[0]
        donor = rows[j]["contacts"]
        profile = _profile(donor, 0, markers, lines)
        if j in shared or not profile or len(profile[3]) < 2:
            continue
        tip, reach, layer, peers = profile
        rim = r if delta > 0 else -r
        if abs(tip - base + rim) > eps or reach * delta >= 0:
            continue
        projected = (y + rim, -reach, layer, peers)
        a = _anchors(row, 0, markers, lines, projected)
        b = _anchors(donor, 0, markers, lines, profile)
        matched = {
            k
            for k in a.keys() & b.keys()
            if b[k][1] in peers and abs(a[k][0] + b[k][0]) <= eps
        }
        handles = {h for _, h in a.values()}
        if (
            len(matched) < 2
            or len(a) < 3
            or len(handles) != len(a)
            or handles & occupied
        ):
            continue
        observations[i] = (j, delta, projected, a, _aligned(row, 0, markers))
    matches = defaultdict(list)
    for i, (j, delta, profile, a, shape) in observations.items():
        eps = shape[0][2] * 1e-7
        for k, (other, gap, peer, b, form) in observations.items():
            if (
                i == k
                or j == other
                or abs(delta - gap) > eps
                or profile[2] != peer[2]
                or len(shape) != len(form)
                or a.keys() != b.keys()
                or any(dist(u, v) > eps for u, v in zip(shape, form, strict=True))
                or any(abs(a[t][0] - b[t][0]) > eps for t in a)
            ):
                continue
            handles = {h for _, h in (*a.values(), *b.values())}
            if len(handles) == 2 * len(a) and not set(profile[3]).intersection(peer[3]):
                matches[i].append((k, sorted(handles)))
    for i, choices in matches.items():
        if len(choices) == 1:
            k, handles = choices[0]
            if len(matches[k]) == 1:
                p = observations[i][2]
                yield (i, 0), ((*p[:3], p[3] + observations[k][2][3]), handles)


def diagnose(doc):
    """Find unique proposals, withhold the bundle on competing assignments."""
    _, segments, circles = primitives(doc)
    report = inspect_banks(doc, segments, circles, norm, incomplete=True)
    markers = {v[3]: v for v in circles}
    lines = {v[4]: v for v in segments}
    shared = {g["row"] for g in report["shared_transverse"]}
    occupied = {
        h
        for row in report["rows"]
        for v in row["contacts"]
        for stems in v["stems"]
        for h in stems
    }
    options = defaultdict(list)
    excluded = []
    paired = {}
    for idx, bank in enumerate(report["rows"]):
        if idx in shared:
            continue
        for side in range(len(bank["contacts"][0]["circles"])):
            match = _parallel(report["rows"], idx, side, markers, lines, shared)
            if match:
                donor, observed, projected, anchors = match
                paired[idx, side] = (projected, anchors)
                paired.setdefault((donor, side), (observed, anchors))
    reflected = dict(_reflections(report["rows"], markers, lines, shared, occupied))
    for idx, bank in enumerate(report["rows"]):
        row = bank["contacts"]
        for side in range(len(row[0]["circles"])):
            keys = [p["circles"][side] for p in row]
            profile = _support(report["rows"], idx, side, markers, lines, shared)
            alignment = None
            if not profile and (idx, side) in paired:
                profile, alignment = paired[idx, side]
            elif not profile and (idx, side) in reflected:
                profile, alignment = reflected[idx, side]
            if not profile or idx in shared:
                excluded.append(
                    dict(
                        row=idx,
                        side=side,
                        reason="shared_bus" if idx in shared else "no_consensus",
                    )
                )
                continue
            ordinate, reach, layer, peers = profile
            for contact, k in zip(row, keys, strict=True):
                if contact["stems"][side]:
                    continue
                x, y, r, _ = markers[k]
                goal = (x, ordinate)
                for line in segments:
                    h = line[4]
                    if (
                        h in occupied
                        or line[5] != layer
                        or (alignment and h not in alignment)
                    ):
                        continue
                    for attr, near, far in _tips(line):
                        if abs(far[0] - x) > 1e-7 * r or abs(
                            far[1] - y - reach
                        ) > 0.15 * abs(reach):
                            continue
                        kind = _classify(
                            near,
                            far,
                            (x, y),
                            goal,
                            r,
                            [markers[t] for t in keys if t != k],
                        )
                        if not kind:
                            continue
                        options[k].append(
                            dict(
                                fault=kind,
                                marker=k,
                                support=peers,
                                **(
                                    {"reflected": True}
                                    if (idx, side) in reflected
                                    and (idx, side) not in paired
                                    else {}
                                ),
                                **({"aligned": alignment} if alignment else {}),
                                edit=dict(
                                    handle=h,
                                    expected=[[*line[:2], 0], [*line[2:4], 0]],
                                    endpoint={attr: [*goal, 0]},
                                ),
                            )
                        )
    proposals = [a for matches in options.values() for a in matches]
    counts = Counter(v["edit"]["handle"] for v in proposals)
    if not proposals:
        status = "no_proposal"
    elif any(len(v) > 1 for v in options.values()) or any(
        n > 1 for n in counts.values()
    ):
        status = "ambiguous"
    elif len(proposals) > 8 or not all(editable_line(doc, h) for h in counts):
        status = "blocked"
    else:
        status = "review"
    return dict(
        status=status,
        proposals=proposals,
        excluded=excluded,
        edits=[v["edit"] for v in proposals] if status == "review" else [],
        signoff_verified=False,
        engineering_verified=False,
        write_authorized=False,
    )
