"""Read one explicitly named group at a frame's north arm. Never report its text."""

from collections import Counter

from .terminal_device_wires import _TOL
from .terminal_geometry import visible
from .terminal_group_arms import outside_segment
from .terminal_group_north_source import common_axis, verify_labels
from .terminal_group_outer import _arms
from .terminal_group_side import observe_sides
from .terminal_group_source import SYMBOL_SIDE
from .terminal_group_text import _anchor

_MAX_COMPARISONS = 2_000_000
_MAX_LABELS = 64


def _caption(label, p, q, lines, points, circles, boxes):
    # Check a conservative, axis-aligned neighbourhood of the two physical
    # anchors. This cannot establish the glyph outline or printed clearance.
    d = label.dxf
    if not (
        d.text.isascii()
        and d.text.isalnum()
        and d.halign == 1
        and not d.valign
        and not d.rotation
        and not d.thickness
        and not d.insert.z
    ):
        return False
    anchor = _anchor(label)
    x, y, h = d.insert.x, d.insert.y, d.height
    right = 2 * anchor.x - x
    if not (
        anchor.y == y
        and x + _TOL < anchor.x
        and q.y + _TOL < y < y + h < p.y - _TOL
        and _TOL < p.x - right < p.y - q.y
        and anchor.x - x < p.y - q.y
    ):
        return False
    stop = anchor.replace(x=right)
    if boxes.blocked(d.insert, stop, h, excluded={(d.handle, d.handle)}):
        return False

    def intersects(a, b, margin=_TOL):
        return (
            min(a.x, b.x) <= right + margin
            and max(a.x, b.x) >= x - margin
            and min(a.y, b.y) <= y + h + margin
            and max(a.y, b.y) >= y - h - margin
        )

    if any(intersects(a, b) for a, b in lines.values()) or any(
        intersects(a, a) for a in points.values()
    ):
        return False
    for (cx, cy), radius in circles.values():
        center = anchor.replace(x=cx, y=cy)
        if intersects(center, center, radius + _TOL):
            return False
    return True


def _candidate(doc, north, group, pairs, blocked, fields, lines, points, profiles, circles, boxes):
    if (
        len(group) != 4
        or not group.dxf.selectable
        or group.xdata
        or group.dxf.handle.upper() in blocked
        or any(
            e.dxf.handle.upper() in blocked
            or not visible(doc, e)
            or not 1 <= e.dxf.color <= 256
            or e.has_extension_dict
            for e in group
        )
    ):
        return
    if Counter(e.dxftype() for e in group) != {"POINT": 2, "INSERT": 1, "TEXT": 1}:
        return
    ref = next(e for e in group if e.dxftype() == "INSERT")
    text = next(e for e in group if e.dxftype() == "TEXT")
    marks = {fields[e.dxf.handle].get(SYMBOL_SIDE): e for e in group if e.dxftype() == "POINT"}
    if marks.keys() != {"Left", "Right"} or ref.attribs:
        return
    a, b = marks["Left"], marks["Right"]
    if a.dxf.layer != b.dxf.layer or a.dxf.thickness or b.dxf.thickness:
        return
    shared = common_axis(doc, ref, (a, b), pairs)
    if not shared or not _caption(
        text, a.dxf.location, b.dxf.location, lines, points, circles, boxes
    ):
        return
    ins = ref.dxf.handle
    excluded = {(ins, ins), (ins, shared)}
    scope = (lines, points, profiles, circles, boxes, excluded)
    upper = outside_segment(a, 1, 1, *scope)
    lower = outside_segment(b, 1, -1, *scope)
    if not upper or not lower or lower[0] != north["line"] or lower[1] == north["side"]:
        return
    h, side = upper
    profile = profiles[h]
    if (
        h.upper() in blocked
        or profile != profiles[lower[0]]
        or len({ref.dxf.layer, text.dxf.layer, a.dxf.layer, profile[0]}) != 4
    ):
        return
    p, q = lines[h]
    if side == "end":
        p, q = q, p
    far = _arms(lines, None, h, p, q)
    if not far or len(far) != 3 or any(profiles.get(v["line"]) != profile for v in far.values()):
        return
    return dict(
        scope="frame_north_label",
        group=group.dxf.handle,
        insert=ins,
        title=text.dxf.handle,
        block_line=shared,
        upper=dict(point=a.dxf.handle, line=h, side=side, block_side="end"),
        lower=dict(point=b.dxf.handle, block_side="start"),
        device_identity_verified=False,
        wire_number_verified=False,
        electrical_verified=False,
        write_authorized=False,
    )


def observe_north(
    doc,
    path,
    frames,
    pairs,
    blocked,
    fields,
    members,
    lines,
    points,
    profiles,
    circles,
    boxes,
    all_profiles,
):
    """The referenced lower lead must already be the north arm."""
    from ezdxf.lldxf.const import DXFError

    if not frames or not pairs:
        return
    candidates = []
    for frame in frames:
        for item in frame["symbols"]:
            north = item.get("outer_junction", {}).get("north")
            if north and "symbol_point" not in north:
                candidates.append(north)
    cost = 5 * len(lines) + 3 * (len(points) + len(circles) + boxes.cost) + len(pairs)
    if not candidates or len(candidates) > _MAX_LABELS or cost * len(candidates) > _MAX_COMPARISONS:
        return
    staged = []
    try:
        for north in candidates:
            far = lines[north["line"]][int(north["side"] == "start")]
            found = [h for h, p in points.items() if tuple(p) == tuple(far)]
            if len(found) != 1 or found[0] not in members:
                continue
            group = doc.entitydb[members[found[0]]]
            entry = _candidate(
                doc, north, group, pairs, blocked, fields, lines, points, profiles, circles, boxes
            )
            if entry:
                staged.append((north, entry))
        if not staged:
            return
        if len({item["group"] for _, item in staged}) != len(staged) or len(
            {item["upper"]["line"] for _, item in staged}
        ) != len(staged):
            return
        verify_labels(doc, path, staged, pairs)
    except (
        DXFError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        AttributeError,
        OSError,
        ArithmeticError,
    ):
        return
    for north, item in staged:
        north["label_group"] = item
    observe_sides(doc, path, frames, blocked, lines, all_profiles, points, circles, boxes)
