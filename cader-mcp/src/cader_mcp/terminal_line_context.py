"""Review the visible flat LINE context of an already withheld circular symbol."""

from math import dist, hypot

_MAX_EVENTS = 64
_CONTACTS = {
    "stem_endpoint_inside",
    "other_endpoint_inside",
    "collinear_overlap",
    "interior_crossing",
}


def vertical_scan_fits(banks, marks, segments, endpoints, trace, budget):
    """Do not report an observation if the original vertical scan may have run out.

    The ordinary scan can stop early at a contact. Counting every traced segment
    provides an upper bound without repeating all its line-to-line comparisons.
    """
    used = sum(len(group["incidences"]) for group in banks["shared_transverse"])
    for row in banks["rows"]:
        for contact in row["contacts"]:
            for h, stems in zip(contact["circles"], contact["stems"], strict=True):
                if len(stems) > 1:
                    for line in stems:
                        used += len(trace(marks[h], line, segments, endpoints)["lines"])
                        if used * len(segments) > budget:
                            return False
    return used * len(segments) <= budget


def _disk_relation(center, radius, segment):
    """Examine the finite segment, including lines whose endpoints both lie outside."""
    a, b, c, d = segment[:4]
    dx, dy = c - a, d - b
    length = hypot(dx, dy)
    ux, uy = dx / length, dy / length
    t = (center[0] - a) * ux + (center[1] - b) * uy
    t = max(0.0, min(t, length))
    minimum = dist(center, (a + t * ux, b + t * uy))
    tolerance = radius * 1e-7
    if minimum > radius + tolerance:
        return
    if minimum >= radius - tolerance:
        return "rim_touch"
    inside = sum(dist(center, p) < radius for p in ((a, b), (c, d)))
    return ("crosses_disk", "enters_disk", "inside_disk")[inside]


def line_context(marker, stems, layer, sides, diameter, endpoints, inspector, trace):
    """Only direct observations. Omit the entire pair on incomplete inspection."""
    x, y, radius, handle = marker
    segments = inspector.segments
    vertical = sorted(stems, key=lambda h: min(segments[h][1], segments[h][3]))
    known = {diameter, *vertical, *(path["line"] for path in sides)}
    events = []
    inspector.remaining -= len(segments)
    if inspector.remaining < 0:
        return
    limit = radius * (1 + 1e-7)
    for left, right, bottom, top, h in inspector.bounds:
        if h in known or left > x + limit or right < x - limit:
            continue
        if bottom > y + limit or top < y - limit:
            continue
        if kind := _disk_relation((x, y), radius, segments[h]):
            events.append(
                dict(part="circle", relation=kind, line=h, same_layer=segments[h][5] == layer)
            )
            if len(events) > _MAX_EVENTS:
                return
    for h in (*vertical, diameter):
        if h is None:
            continue
        part = "diameter" if h == diameter else "vertical"
        path = (
            dict(lines=[h], stop="end") if h == diameter else trace(marker, h, segments, endpoints)
        )
        for hit in inspector.inspect(handle, path):
            if hit["relation"] not in _CONTACTS:
                return
            events.append(
                dict(
                    part=part,
                    relation=hit["relation"],
                    line=hit["line"],
                    other=hit["other"],
                    same_layer=hit["same_layer"],
                )
            )
            if len(events) > _MAX_EVENTS:
                return
        if part == "vertical" and path["stop"] != "end":
            if path["stop"] in {"branch", "layer_change", "loop", "overlap", "limit"}:
                events.append(dict(part=part, relation=path["stop"], line=path["lines"][-1]))
            elif path["stop"] != "contact_review":
                return
    if len(events) > _MAX_EVENTS:
        return
    return dict(
        scope="visible_planar_model_lines",
        vertical_lines=vertical,
        status="review" if events else "observed",
        events=events,
        write_authorized=False,
    )
