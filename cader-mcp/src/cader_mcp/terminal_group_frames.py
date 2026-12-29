"""Exact geometric contacts on one blank rectangular frame. No device assignment."""

from collections import Counter
from math import ulp

from .terminal_device_contacts import _near
from .terminal_device_source import _require, _snapshot
from .terminal_device_wires import _TOL
from .terminal_geometry import visible
from .terminal_group_arms import outside_segment, symbol_axes
from .terminal_group_fills import _distance
from .terminal_group_frame_source import FRAME_APP, verify_frames
from .terminal_group_source import _HANDLE
from .terminal_group_steps import _axis, _touches
from .terminal_group_text import _anchor

_MAX_FRAMES = 64
_MAX_SYMBOLS = 64
_MAX_COMPARISONS = 2_000_000


def _rectangle(doc, group, reserved):
    if group.dxf.handle.upper() in reserved or not group.dxf.selectable or len(group) != 5:
        return
    edges = {}
    titles = []
    for e in group:
        d = e.dxf
        if (
            d.handle.upper() in reserved
            or not visible(doc, e)
            or not 1 <= d.color <= 256
            or d.thickness
        ):
            return
        if e.dxftype() == "TEXT":
            titles.append(e)
        elif e.dxftype() == "LINE":
            if d.start.z or d.end.z or _axis(d.start, d.end) is None:
                return
            if d.linetype.casefold() != "bylayer":
                return
            edges[frozenset((tuple(d.start), tuple(d.end)))] = d.handle
        else:
            return
    if len(titles) != 1 or len(edges) != 4:
        return
    styles = {(e.dxf.layer, e.dxf.color, e.dxf.lineweight) for e in group if e.dxftype() == "LINE"}
    if len(styles) != 1:
        return
    ((layer, _, _),) = styles
    vertices = {p for pair in edges for p in pair}
    xs = sorted({p[0] for p in vertices})
    ys = sorted({p[1] for p in vertices})
    if len(xs) != 2 or len(ys) != 2:
        return
    x0, x1 = xs
    y0, y1 = ys
    corners = [(x0, y1, 0), (x1, y1, 0), (x1, y0, 0), (x0, y0, 0)]
    ordered = [edges[frozenset((p, corners[(i + 1) % 4]))] for i, p in enumerate(corners)]
    label = titles[0]
    d = label.dxf
    if d.layer == layer or d.halign != 2 or d.valign or d.rotation or d.text != " ":
        return
    anchor = _anchor(label)
    if anchor.x >= x0 - _TOL or not y0 + _TOL < anchor.y < y1 - _TOL:
        return
    return ordered, d.handle, layer, (x0, y0, x1, y1)


def _shape(doc, ref, ends, reserved):
    block = ref.block()
    if len(block) != 4 or block.block.dxf.flags or tuple(block.block.dxf.base_point) != (0, 0, 0):
        return
    if not _HANDLE.fullmatch(block.block_record_handle):
        return
    layers = {e.dxf.layer for e in block}
    if len(layers) != 1:
        return
    layer = next(iter(layers))
    if layer in ("0", ref.dxf.layer, ends[0].dxf.layer):
        return
    axial = []
    slanted = []
    circles = []
    for part in block:
        d = part.dxf
        if (
            part.dxftype() not in ("LINE", "CIRCLE")
            or part.xdata
            or not visible(doc, part)
            or not _HANDLE.fullmatch(d.handle)
            or d.handle.upper() in reserved
            or d.color != 0
            or d.lineweight != -2
            or d.linetype.casefold() != "byblock"
        ):
            return
        if part.dxftype() == "CIRCLE":
            circles.append(part)
        elif d.start.y == d.end.y == 0:
            axial.append(tuple(sorted((d.start.x, d.end.x))))
        else:
            slanted.append(part)
    if len(circles) != 1 or len(slanted) != 1 or len(axial) != 2:
        return
    circle = circles[0].dxf
    diag = slanted[0].dxf
    c, r = circle.center, circle.radius
    if c.y or c.z or not _TOL < r < c.x - _TOL or ulp(r) > _TOL:
        return
    if sorted(axial) != [(0, c.x - r), (c.x + r, 2 * c.x)]:
        return
    # Cross the open disk, without claiming that the diagonal is a diameter.
    a, b = diag.start, diag.end
    if (
        abs(a.x - b.x) <= _TOL
        or a.y * b.y >= 0
        or min(a.distance(c), b.distance(c)) <= r + _TOL
        or _distance((c.x, c.y), a, b) >= r - _TOL
    ):
        return
    inside = symbol_axes(ref, ends, 1, layer)
    if not inside or inside[0][0] == inside[1][0]:
        return
    return inside, circle.handle, diag.handle, layer


def _inner_label(doc, q, lines, boxes, title, ignored, labels, reserved):
    """Narrow an anchor-box veto only for an outward, upright single letter.

    The later font estimate is a second rejection test, not a glyph outline.
    This exception never applies to the upper edge or ordinary symbol pairs.
    """
    hits = [(u, v) for u, v in lines.values() if _near(q, u, v)]
    if len(hits) != 1:
        return
    a, b = hits[0]
    if tuple(b) == tuple(q):
        a, b = b, a
    nearby = set(boxes.overlapping(a, b, 0)) - ignored
    # The frame's own explicitly blank title has no visible lettering.
    ignored.add((title, title))
    nearby.discard((title, title))
    if len(nearby) != 1:
        return
    ((root, h),) = nearby
    obj = doc.entitydb[h]
    if root != h or h.upper() in reserved or h in labels or obj.dxftype() != "TEXT":
        return
    d = obj.dxf
    if (
        not visible(doc, obj)
        or obj.xdata
        or obj.has_reactors()
        or obj.has_extension_dict
        or d.halign
        or d.valign
        or d.rotation
        or d.align_point is not None
        or d.thickness
        or d.width != 1
        or not 1 <= d.color <= 256
        or d.text_generation_flag
        or d.oblique
        or len(d.text) != 1
        or not "A" <= d.text <= "Z"
    ):
        return
    anchor = _anchor(obj)
    if anchor.x - q.x > d.height / 2 + _TOL and 0 < b.y - anchor.y < d.height / 2:
        labels[h] = q.x
        ignored.add((root, h))


def _frame(
    doc, group, rectangle, by_point, lines, points, profiles, circles, boxes, reserved, labels
):
    edges, title, layer, limits = rectangle
    x0, y0, x1, y1 = limits
    top, right, _, left = edges
    a, b = lines[top]
    touches = sorted((p.x, k) for k, p in points.items() if _near(p, a, b))
    if not 2 <= len(touches) <= _MAX_SYMBOLS:
        return
    if any(_distance(center, a, b) <= r + _TOL for center, r in circles.values()):
        return
    # Only the first, already verified end may meet the frame mid-stroke.
    without_edge = {h: pair for h, pair in lines.items() if h != top}
    symbols = []
    expected = {left, right}
    excluded = set()
    signature = None
    previous_x = x0
    for x, key in touches:
        if key not in by_point or x <= previous_x + _TOL or x >= x1 - _TOL:
            return
        previous_x = x
        g, ref, ends = by_point[key]
        first, second = ends
        p, q = first.dxf.location, second.dxf.location
        ins = ref.dxf.handle
        if (
            ref.dxf.rotation != 270
            or ref.dxf.layer != layer
            or p.y != y1
            or not y0 + _TOL < q.y < y1 - _TOL
            or doc.entitydb[g].xdata
        ):
            return
        shape = _shape(doc, ref, ends, reserved)
        if not shape:
            return
        inside, circle, diagonal, inner_layer = shape
        pair = []
        for i, (mark, (inner, block_side)) in enumerate(zip(ends, inside, strict=True)):
            ignore = {(ins, ins), (ins, inner)}
            if i:
                _inner_label(doc, q, lines, boxes, title, ignore, labels, reserved)
            hit = outside_segment(
                mark,
                1,
                1 - 2 * i,
                lines if i else without_edge,
                points,
                profiles,
                circles,
                boxes,
                ignore,
            )
            if not hit:
                return
            line, side = hit
            if not i:
                expected.add(line)
                excluded.update(ignore)
            if profiles[line][0] in (layer, inner_layer, first.dxf.layer):
                return
            pair.append(
                dict(
                    point=mark.dxf.handle,
                    line=line,
                    side=side,
                    block_line=inner,
                    block_side=block_side,
                )
            )
        current = (
            ref.block().block_record_handle,
            ref.dxf.xscale,
            profiles[pair[0]["line"]],
            shape,
        )
        if profiles[pair[1]["line"]] != current[2] or (signature and signature != current):
            return
        signature = current
        symbols.append(dict(group=g, insert=ins, ends=pair))
    # This says nothing about other frame edges. Check the complete top edge,
    # including hidden or off-layer competitors and other symbol placements.
    if boxes.blocked(a, b, 0, excluded=excluded):
        return
    if {h for h, (u, v) in without_edge.items() if _touches(a, b, u, v, 0)} != expected:
        return
    return dict(
        scope="group_frame_contact",
        group=group.dxf.handle,
        title=title,
        title_state="blank",
        edges=edges,
        circle=circle,
        diagonal=diagonal,
        symbols=symbols,
        device_identity_verified=False,
        wire_number_verified=False,
        electrical_verified=False,
        write_authorized=False,
    )


def _roles(frame):
    yield frame["group"]
    yield frame["title"]
    yield from frame["edges"]
    for symbol in frame["symbols"]:
        yield symbol["group"]
        yield symbol["insert"]
        for end in symbol["ends"]:
            yield end["point"]
            yield end["line"]


def frame_contacts(doc, path, sha, options, lines, points, profiles, circles, boxes, reserved):
    """Withhold this tier alone if source verification fails."""
    from ezdxf.lldxf.const import DXFError

    try:
        by_point = {
            ends[0].dxf.handle: (g, ref, ends)
            for g, ref, ends, axis in options
            if axis == 1
            and not {g.upper(), ref.dxf.handle.upper(), *(p.dxf.handle.upper() for p in ends)}
            & reserved
        }
        if len(by_point) < 2:
            return []
        candidates = [g for _, g in doc.groups if g.has_xdata(FRAME_APP)]
        if not candidates or len(candidates) > _MAX_FRAMES:
            return []
        unit = 2 * len(lines) + len(points) + len(circles) + boxes.cost
        remaining = _MAX_COMPARISONS
        rows = []
        labels = {}
        for group in candidates:
            if not (rectangle := _rectangle(doc, group, reserved)):
                continue
            remaining -= unit
            _require(remaining >= 0)
            top = rectangle[0][0]
            count = sum(_near(p, *lines[top]) for p in points.values())
            if not 2 <= count <= _MAX_SYMBOLS:
                continue
            remaining -= 4 * count * unit
            _require(remaining >= 0)
            nearby = {}
            hit = _frame(
                doc,
                group,
                rectangle,
                by_point,
                lines,
                points,
                profiles,
                circles,
                boxes,
                reserved,
                nearby,
            )
            if hit:
                _require(not labels.keys() & nearby.keys())
                labels.update(nearby)
                rows.append(hit)
        claims = Counter(h for row in rows for h in _roles(row))
        accepted = [row for row in rows if all(claims[h] == 1 for h in _roles(row))]
        if accepted:
            verify_frames(doc, path, accepted, labels)
            _snapshot(doc, path, sha)
        return accepted
    except (
        DXFError,
        ValueError,
        TypeError,
        IndexError,
        KeyError,
        AttributeError,
        OSError,
        ArithmeticError,
    ):
        return []
