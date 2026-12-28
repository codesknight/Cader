"""Review multiple visible stems without joining wires or declaring device identity."""

import re
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from math import dist, isfinite

from .terminal_contacts import StemContacts
from .terminal_geometry import norm, visible
from .terminal_lateral import lateral_pairs
from .terminal_taper import observe_tapers

_TAGS = {"DEVICE", "REF", "TAG1", "TAG2", "位号", "设备位号"}
_DESIGNATOR = re.compile(r"[A-Z]{1,6}[0-9]{1,6}(?:[-.][0-9]+)?")


def _path(marker, first, segments, endpoints):
    """Trace only exact model-space LINE endpoint pairs, never interior crossings."""
    point = marker[:2]
    line = segments[first]
    near, far = sorted((line[:2], line[2:4]), key=lambda v: dist(point, v))
    handles = [first]
    visited = {near}
    while True:
        if far in visited:
            stop = "loop"
            break
        visited.add(far)
        choices = endpoints[far]
        if len(choices) == 1:
            stop = "end"
            break
        if len(choices) > 2:
            stop = "branch"
            break
        if len(handles) >= 16:
            stop = "limit"
            break
        (following,) = (h for h in choices if h != handles[-1])
        segment = segments[following]
        if segment[5] != line[5]:
            stop = "layer_change"
            break
        other = segment[2:4] if segment[:2] == far else segment[:2]
        if other in visited:
            stop = "overlap" if other == near else "loop"
            break
        handles.append(following)
        near, far = far, other
    return dict(lines=handles, stop=stop, tip=far, device_clues=[])


def _reference(doc, ref):
    attrs = [a for a in ref.attribs if norm(a.dxf.tag) in _TAGS]
    if len(attrs) != 1:
        return
    attr = attrs[0]
    if (
        attr.dxf.flags & 1
        or attr.has_embedded_mtext_entity
        or not visible(doc, attr)
        or attr.dxf.insert.z
        or attr.plain_text() != attr.dxf.text
        or not _DESIGNATOR.fullmatch(attr.dxf.text.upper())
    ):
        return
    return dict(attribute=attr.dxf.handle, tag=attr.dxf.tag, value=attr.dxf.text)


def _placements(doc):
    """Retain the full placement path for attributes reused in nested definitions."""
    remaining = 100_000

    def walk(layout, parents, chain, names):
        nonlocal remaining
        for ref in layout.query("INSERT"):
            remaining -= 1
            if remaining < 0:
                raise OverflowError
            block = ref.block()
            if (
                not visible(doc, ref)
                or ref.dxf.insert.z
                or ref.mcount != 1
                or block is None
                or block.block.dxf.flags & 12
                or block.name in names
                or len(chain) >= 8
            ):
                continue
            path = [*parents, ref.dxf.handle]
            matrix = ref.matrix44()
            transform = matrix @ chain[-1] if chain else matrix
            label = _reference(doc, ref)
            if label:
                yield dict(path=path, **label), block, transform
            yield from walk(block, path, [*chain, transform], names | {block.name})

    yield from walk(doc.modelspace(), [], [], set())


def _devices(doc, targets):
    """Record an observed base point or block stroke end, never a named electrical pin."""
    targets.sort(key=lambda item: item[0])
    xs = [x for x, _, _ in targets]
    radius = max(tol for _, tol, _ in targets)
    usage = Counter()

    def attach(point, label, kind, handle):
        if point.z or not all(map(isfinite, point)):
            return
        for i in range(bisect_left(xs, point.x - radius), bisect_right(xs, point.x + radius)):
            _, tol, path = targets[i]
            delta = dist(path["tip"], (point.x, point.y))
            if delta <= tol:
                path["device_clues"].append(
                    dict(**label, kind=kind, entity=handle, distance=delta, tolerance=tol)
                )

    strokes = 0
    try:
        for label, block, transform in _placements(doc):
            usage[label["value"].upper()] += 1
            attach(
                transform.transform(block.block.dxf.base_point), label, "base", label["path"][-1]
            )
            for line in block.query("LINE"):
                strokes += 1
                if strokes > 250_000:
                    raise OverflowError
                if not visible(doc, line) or line.dxf.start.z or line.dxf.end.z:
                    continue
                for pt in (line.dxf.start, line.dxf.end):
                    attach(transform.transform(pt), label, "block_line_end", line.dxf.handle)
    except (OverflowError, ValueError, ZeroDivisionError):
        for _, _, path in targets:
            path.update(device_clues=[], device_scan_incomplete=True)
        return
    for _, _, path in targets:
        for clue in path["device_clues"]:
            clue["occurrences"] = usage[clue["value"].upper()]


def multi_stem_paths(doc, banks, lines, circles, *, contacts=None):
    multiple = [
        (marker, stems)
        for row in banks["rows"]
        for contact in row["contacts"]
        for marker, stems in zip(contact["circles"], contact["stems"], strict=True)
        if len(stems) > 1
    ]
    if not multiple and not banks["shared_transverse"]:
        return []
    marks = {c[3]: c for c in circles}
    segments = {s[4]: s for s in lines}
    inspector = StemContacts(segments, marks)
    if contacts is None:
        contacts = []
    for group in banks["shared_transverse"]:
        for item in group["incidences"]:
            path = dict(lines=[item["stem"]], stop="shared_bus")
            contacts.extend(inspector.inspect(item["circle"], path))
    if not multiple:
        return []
    endpoints = defaultdict(list)
    for a, b, c, d, h, _ in lines:
        endpoints[a, b].append(h)
        endpoints[c, d].append(h)
    targets = []
    observations = []
    for marker, stems in multiple:
        pos = marks[marker]
        paths = [_path(pos, h, segments, endpoints) for h in stems]
        for path in paths:
            contacts.extend(inspector.inspect(marker, path))
            if path["stop"] == "end":
                targets.append((path["tip"][0], min(1e-6, pos[2] * 1e-7), path))
        observations.append(
            dict(
                marker=marker,
                paths=paths,
                scope="line_endpoint_observations",
                device_identity_verified=False,
                electrical_verified=False,
                write_authorized=False,
            )
        )
    if targets:
        _devices(doc, targets)
    pairs = lateral_pairs(doc, banks, marks, segments, endpoints, _path)
    for observation in observations:
        if pair := pairs.get(observation["marker"]):
            observation["lateral_pair"] = pair
    observe_tapers(doc, banks, observations, contacts, segments, marks)
    return observations
