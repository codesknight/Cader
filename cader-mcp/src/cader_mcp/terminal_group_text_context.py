"""Review perpendicular projections near lead text. Never label a conductor."""

from collections import Counter

from .terminal_device_source import _snapshot
from .terminal_device_wires import _TOL
from .terminal_geometry import visible
from .terminal_group_fills import _distance
from .terminal_group_steps import _axis
from .terminal_group_text import _anchor, _plain, _verify_display

_MAX_COMPARISONS = 1_000_000


def _disk(lines, point, radius):
    xy = point.x, point.y
    return {h: d for h, (a, b) in lines.items() if (d := _distance(xy, a, b)) <= radius + _TOL}


def _inside(point, a, b, axis):
    return min(a[axis], b[axis]) + _TOL < point[axis] < max(a[axis], b[axis]) - _TOL


def _interior(doc, step, lines, middle, shared):
    end = step["far_end"]
    h = end["nearby_text"]["text"]
    if shared[h] != 1:
        return
    text = doc.entitydb[h]
    point = _anchor(text)
    radius = 2 * text.dxf.height
    peers = _disk(lines, point, radius)
    own = step["line"]
    if len(peers) != 2 or own not in peers:
        return
    del peers[own]
    other, distance = next(iter(peers.items()))
    a, b = lines[own]
    stop = a if end["side"] == "start" else b
    c, d = lines[other]
    axis = _axis(a, b)
    if (
        other in middle
        and doc.entitydb[own].dxf.layer == doc.entitydb[other].dxf.layer
        and _axis(c, d) == axis
        and _inside(point, c, d, axis)
        and point.distance(stop) + _TOL < distance <= radius
        and min(point.distance(c), point.distance(d)) > radius + _TOL
    ):
        return other


def _lead(doc, item, lines, anchors, members, *, separate_end_text=None):
    step = item["continuation"]
    if step["turn"] != "straight":
        return
    line = item["line"]
    a, b = lines[line]
    if item["side"] == "end":
        a, b = b, a
    axis = _axis(a, b)
    end = step["far_end"]
    stop = lines[step["line"]][int(end["side"] == "end")]
    hit = None
    for text, point in anchors:
        height = text.dxf.height
        # Preserve the old two-height rule at the far end. Behind the stop
        # examine only an interior projection onto the first lead itself.
        if point.distance(stop) <= 2 * height + _TOL:
            # A separate literal census may already have a verified, unique
            # forward anchor. It cannot also be the first segment's text.
            if text.dxf.handle == separate_end_text:
                continue
            return
        if _inside(point, a, b, axis) and abs(point[1 - axis] - a[1 - axis]) <= height + _TOL:
            if hit:
                return
            hit = text, point
    if not hit:
        return
    text, point = hit
    d = text.dxf
    if d.rotation not in ((0, 180) if axis else (90, 270)):
        return
    direction = (("left", "right"), ("down", "up"))[axis][int(b[axis] > a[axis])]
    if not _plain(doc, doc.entitydb[line], text, members, direction):
        return
    peers = _disk(lines, point, d.height)
    if set(peers) != {line, item["stroke"], step["line"]}:
        return
    nearest = peers.pop(line)
    if nearest <= _TOL or not all(nearest + _TOL < r <= d.height for r in peers.values()):
        return
    if not all(visible(doc, doc.entitydb[h]) for h in peers):
        return
    return d.handle, direction


def _observe(doc, entries, members, source_path, expected):
    stops = [
        e for e in entries if e.get("continuation", {}).get("far_end", {}).get("kind") == "no_line"
    ]
    if not stops:
        return
    model = doc.modelspace()
    texts = list(model.query("TEXT"))
    lines = {e.dxf.handle: (e.dxf.start, e.dxf.end) for e in model.query("LINE")}
    if len(stops) * (len(texts) + len(lines)) > _MAX_COMPARISONS:
        return
    anchors = [(t, _anchor(t)) for t in texts]
    counts = Counter(t.dxf.text for t in texts)
    ends = [e.get("continuation", {}).get("far_end", {}) for e in entries]
    middle = {e["profile_span"]["middle"] for e in ends if "profile_span" in e}
    shared = Counter(e["nearby_text"]["text"] for e in ends if "nearby_text" in e)
    interiors, leads = [], []
    for item in stops:
        step = item["continuation"]
        end = step["far_end"]
        if "nearby_text" in end:
            if other := _interior(doc, step, lines, middle, shared):
                interiors.append((end, other))
        elif hit := _lead(doc, item, lines, anchors, members):
            leads.append((end, *hit))
    usage = Counter(h for _, h in interiors)
    for end, h in interiors:
        if usage[h] == 1:
            yield end, "interior_line", h
    used = Counter(h for _, h, _ in leads)
    selected = {h: doc.entitydb[h] for h in used if used[h] == 1 and h not in shared}
    if not selected:
        return
    _verify_display(doc, _snapshot(doc, source_path, expected), selected)
    for end, h, direction in leads:
        if h not in selected:
            continue
        d = selected[h].dxf
        yield (
            end,
            "lead_text",
            dict(
                scope="group_lead_text",
                text=h,
                anchor="align" if d.halign or d.valign else "insert",
                line_direction=direction,
                rotation=int(d.rotation),
                literal_occurrences=counts[d.text],
                wire_number_verified=False,
                electrical_verified=False,
                write_authorized=False,
            ),
        )


def observe_text_context(doc, entries, members, source_path, expected):
    """Withhold this batch independently of all earlier observations."""
    try:
        hits = list(_observe(doc, entries, members, source_path, expected))
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError):
        return
    for end, key, value in hits:
        end[key] = value
