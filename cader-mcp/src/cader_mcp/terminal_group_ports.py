"""Grouped terminal labels and line ends. Never join nets or assign wire numbers."""

import re
from collections import Counter, defaultdict
from itertools import chain
from math import isfinite, ulp

from .terminal_device_contacts import _near
from .terminal_device_source import POINTER_APP
from .terminal_device_wires import _TOL
from .terminal_geometry import norm, visible
from .terminal_group_conflicts import group_point_conflicts
from .terminal_group_fills import observe_group_fills
from .terminal_group_repeats import group_text_repeats
from .terminal_group_source import DEVICE, PORT, SLOT, TITLE, group_records
from .terminal_group_spans import observe_profile_spans
from .terminal_group_steps import _adjacent_coordinate, observe_group_steps
from .terminal_group_text import observe_group_text
from .terminal_group_text_context import observe_text_context

_MAX_ENTITIES = 100_000
_MAX_COMPARISONS = 2_000_000
_DESIGNATOR = re.compile("[A-Z][A-Z0-9]{0,15}")
_NUMBER = re.compile("[0-9]{1,12}")


def _plain(doc, entity):
    d = entity.dxf
    return (
        visible(doc, entity)
        and not d.thickness
        and not entity.has_extension_dict
        and not entity.has_xdata(POINTER_APP)
    )


def _literal(doc, text, value):
    d = text.dxf
    return (
        _plain(doc, text)
        and d.halign in (0, 1, 2)
        and d.valign in (0, 1, 2, 3)
        and (not (d.halign or d.valign) or d.align_point is not None)
        and not text.get_placement()[1].z
        and not d.insert.z
        and all(ulp(v) <= _TOL for p in (d.insert, text.get_placement()[1]) for v in p)
        and not d.rotation
        and isfinite(d.height)
        and d.height > 0
        and d.text == value == text.plain_text()
    )


def _at_label(point, label, points, labels):
    # Identity comes from GROUP + slot + port, never nearest-text assignment.
    # Reject a misplaced label or a competing anchor in either direction.
    anchor = label.get_placement()[1]
    p = point.dxf.location
    radius = anchor.distance(p)
    if anchor.z or not radius <= 2 * label.dxf.height:
        return False
    return not any(
        other is not point and anchor.distance(other.dxf.location) <= radius + _TOL
        for other in points
    ) and not any(
        other is not label and p.distance(other.get_placement()[1]) <= radius + _TOL
        for other in labels
    )


def _intersection(doc, lines, point, members, fields, group, device):
    """Require one group stroke interior and exactly one external LINE end."""
    through = []
    for line in lines:
        a, b = line.dxf.start, line.dxf.end
        if _near(point, a, b):
            if len(through) == 2 or a.z or b.z or not _plain(doc, line):
                return
            through.append(line)
    if len(through) != 2:
        return
    stroke, lead = through
    if stroke.dxf.handle not in members:
        stroke, lead = lead, stroke
    s, h = stroke.dxf.handle, lead.dxf.handle
    if (
        members.get(s) != group
        or fields[s] != {DEVICE: device}
        or h in members
        or fields[h]
        or stroke.dxf.layer == lead.dxf.layer
    ):
        return
    a, b = stroke.dxf.start, stroke.dxf.end
    c, d = lead.dxf.start, lead.dxf.end
    # The carrier, its point and both perpendicular directions remain exact.
    # Only the external endpoint can differ between ASCII and binary DXF.
    for axis in (0, 1):
        if (
            a[axis] == b[axis] == point[axis]
            and min(a[1 - axis], b[1 - axis]) + _TOL < point[1 - axis]
            and point[1 - axis] < max(a[1 - axis], b[1 - axis]) - _TOL
            and c[1 - axis] == d[1 - axis]
            and abs(c[axis] - d[axis]) > _TOL
        ):
            for side, end in (("start", c), ("end", d)):
                if tuple(point) == tuple(end):
                    return s, h, side, False
                if _adjacent_coordinate(point, end):
                    return s, h, side, True


def _collect(doc, fields, members, *, duplicates=None):
    model = doc.modelspace()
    lines = list(model.query("LINE"))
    points = list(model.query("POINT"))
    pins = [p for p in points if PORT in fields[p.dxf.handle]]
    labels = []
    titles = defaultdict(list)
    group_titles = Counter()
    by_slot = defaultdict(list)
    for text in model.query("TEXT"):
        h = text.dxf.handle
        x = fields[h]
        if TITLE in x:
            titles[norm(x[TITLE])].append(text)
            group_titles[members.get(h)] += 1
        if PORT in x:
            labels.append(text)
            by_slot[members.get(h), x[PORT], x.get(SLOT)].append(text)
    if len(pins) * (len(lines) + 2 * len(points) + len(labels)) > _MAX_COMPARISONS:
        return []
    anchors = chain(
        (p.dxf.location for p in points),
        (q for e in lines for q in (e.dxf.start, e.dxf.end)),
    )
    if not all(ulp(v) <= _TOL for p in anchors for v in p):
        return []
    pairs = Counter(
        (norm(x.get(DEVICE, "")), norm(x[PORT])) for x in (fields[p.dxf.handle] for p in pins)
    )
    observations = []
    for p in pins:
        h = p.dxf.handle
        group = members.get(h)
        x = fields[h]
        name, pin, slot = x.get(DEVICE, ""), x[PORT], x.get(SLOT, "")
        tags = by_slot[group, pin, slot]
        if (
            not group
            or not doc.entitydb[group].dxf.selectable
            or group_titles[group] != 1
            or x.keys() != {DEVICE, PORT, SLOT}
            or not _DESIGNATOR.fullmatch(name)
            or not _NUMBER.fullmatch(pin)
            or not _NUMBER.fullmatch(slot)
            or (pairs[name, pin] != 1 and (duplicates is None or pairs[name, pin] != 2))
            or len(tags) != 1
            or len(titles[name]) != 1
            or not _plain(doc, p)
            or p.dxf.location.z
        ):
            continue
        label, title = tags[0], titles[name][0]
        t, ref = label.dxf.handle, title.dxf.handle
        if (
            members.get(ref) != group
            or fields[ref] != {DEVICE: name, TITLE: name}
            or fields[t] != {PORT: pin, SLOT: slot}
            or not _literal(doc, title, name)
            or not _literal(doc, label, pin)
            or not _at_label(p, label, points, labels)
        ):
            continue
        match = _intersection(doc, lines, p.dxf.location, members, fields, group, name)
        if match:
            stroke, line, side, adjacent = match
            # A repeated address can never enter the ordinary mapping. Keep
            # only exact intersections for the separate conflict review.
            if pairs[name, pin] != 1:
                if not adjacent:
                    duplicates[name, pin].append(
                        dict(
                            group=group,
                            point=h,
                            terminal_text=t,
                            stroke=stroke,
                            line=line,
                            side=side,
                        )
                    )
                continue
            observations.append(
                dict(
                    scope="group_xdata_terminal",
                    group=group,
                    point=h,
                    terminal_text=t,
                    device_text=ref,
                    stroke=stroke,
                    line=line,
                    side=side,
                    **({"adjacent_coordinate": True} if adjacent else {}),
                    device_identity_verified=False,
                    wire_number_verified=False,
                    electrical_verified=False,
                    write_authorized=False,
                )
            )
    lines_used = Counter(x["line"] for x in observations)
    tags_used = Counter(x["terminal_text"] for x in observations)
    return [
        item
        for item in observations
        if lines_used[item["line"]] == tags_used[item["terminal_text"]] == 1
    ]


def grouped_terminal_ends(doc, source_path, expected, *, repeats=None, conflicts=None):
    """Ignore mere APPID registration; an actual port claim needs a bound original."""
    model = doc.modelspace()
    if not any(e.dxftype() in ("POINT", "TEXT") and e.has_xdata(PORT) for e in model):
        return [], False
    if source_path is None or len(model) > _MAX_ENTITIES:
        return [], True
    try:
        profiles = {}
        fields, members = group_records(doc, source_path, expected, profiles=profiles)
        duplicates = defaultdict(list) if conflicts is not None else None
        entries = _collect(doc, fields, members, duplicates=duplicates)
        observe_group_steps(doc, entries, profiles, members)
        observe_group_fills(doc, entries, profiles, members, source_path, expected)
        observe_profile_spans(doc, entries, profiles, members)
        observe_group_text(doc, entries, members, source_path, expected)
        observe_text_context(doc, entries, members, source_path, expected)
        if repeats is not None:
            repeats.extend(group_text_repeats(doc, entries, members, source_path, expected))
            if duplicates and conflicts is not None:
                conflicts.extend(
                    group_point_conflicts(
                        doc,
                        entries,
                        repeats,
                        duplicates,
                        fields,
                        members,
                        profiles,
                        source_path,
                        expected,
                    )
                )
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, OverflowError):
        return [], True
    return entries, not entries
