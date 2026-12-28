"""Read explicit device, terminal and wire-number references without joining nets.

Only the two horizontal locator patterns observed on the retained drawings are
supported. A hidden X…TERM value is never a substitute for a visible TERM label.
"""

import re
from collections import Counter, defaultdict
from math import dist, isfinite

from .terminal_device_source import DEVICE_FIELDS, POINTER_APP, verify_device_source
from .terminal_geometry import norm, visible

_PORTS = {"X4TERM01": ("TERM01", -1), "X1TERM02": ("TERM02", 1)}
_DESIGNATOR = re.compile(r"[+-]?[A-Za-z]{1,6}[0-9]{1,6}(?:[-.][0-9]+)?")
_NUMBER = re.compile(r"[0-9]{1,12}")
_HANDLE = re.compile(r"[1-9a-fA-F][0-9a-fA-F]{0,15}")
_MAX_ENTITIES = 100_000
_MAX_COMPARISONS = 2_000_000
_TOL = 1e-7


def _owned(doc, obj, parent):
    h = obj.dxf.handle
    return (
        h
        and _HANDLE.fullmatch(h)
        and doc.entitydb.get(h) is obj
        and obj.dxf.owner == parent
        and not obj.dxf.get("paperspace", 0)
        and visible(doc, obj)
    )


def _anchor(entity):
    # Right/centre justified text uses the alignment point, not group 10.
    d = entity.dxf
    if d.halign not in (0, 1, 2) or d.valign not in (0, 1, 2, 3):
        return
    pt = d.align_point if d.halign or d.valign else d.insert
    if pt is not None and pt.z == 0 and all(map(isfinite, pt)):
        return pt


def _field(doc, ref, definitions, attr, name):
    """Verify the linked attribute against its own occurrence of the ATTDEF."""
    if len(definitions[name]) != 1:
        return False
    definition = definitions[name][0]
    hidden = name in _PORTS
    for entity, owner in ((definition, ref.block().block_record_handle), (attr, ref.dxf.handle)):
        d = entity.dxf
        if (
            not _owned(doc, entity, owner)
            or d.tag != name
            or d.flags not in ((1, 9) if hidden else (0, 8))
            or entity.has_embedded_mtext_entity
            or entity.has_extension_dict
        ):
            return False
    a, b = _anchor(definition), _anchor(attr)
    return (
        a is not None
        and b is not None
        and (attr.dxf.halign, attr.dxf.valign) == (definition.dxf.halign, definition.dxf.valign)
        and ref.matrix44().transform(a).distance(b) <= _TOL
        and attr.plain_text() == attr.dxf.text
        and (_DESIGNATOR if name == "TAG1" else _NUMBER).fullmatch(attr.dxf.text)
    )


def _fields(doc, ref, definitions, names):
    d = ref.dxf
    if (
        not _owned(doc, ref, doc.modelspace().block_record_handle)
        or ref.has_extension_dict
        or d.column_count != 1
        or d.row_count != 1
        or d.insert.z
        or d.rotation
        or not (0 < d.xscale == d.yscale and isfinite(d.xscale))
    ):
        return
    fields = {}
    for attr in ref.attribs:
        name = norm(attr.dxf.tag)
        if name not in names:
            continue
        if name in fields or not _field(doc, ref, definitions, attr, name):
            return
        fields[name] = attr
    if fields.keys() == names:
        return fields


def _endpoint(point, lines, direction):
    """Withhold even a matching endpoint if another segment runs through it."""
    found = None
    for x, y, u, v, h, _ in lines:
        if not (
            min(x, u) - _TOL <= point[0] <= max(x, u) + _TOL
            and min(y, v) - _TOL <= point[1] <= max(y, v) + _TOL
        ):
            continue
        a, b = (x, y), (u, v)
        near, far = sorted((a, b), key=lambda p: dist(p, point))
        if dist(near, point) > _TOL:
            dx, dy = u - x, v - y
            if abs(dx * (point[1] - y) - dy * (point[0] - x)) <= _TOL * dist(a, b):
                return
            continue
        if found or direction * (far[0] - near[0]) <= _TOL or abs(far[1] - near[1]) > _TOL:
            return
        found = h, "start" if a == near else "end"
    return found


def _wire(doc, handle):
    line = doc.entitydb.get(handle)
    if (
        not line
        or not _owned(doc, line, doc.modelspace().block_record_handle)
        or line.dxf.thickness
        or not line.has_xdata(POINTER_APP)
    ):
        return
    data = line.get_xdata(POINTER_APP)
    if (
        len(data) == 3
        and data[0] == (1002, "{")
        and data[1].code == 1005
        and data[2] == (1002, "}")
        and _HANDLE.fullmatch(data[1].value)
    ):
        return data[1].value


def _observations(doc, lines):
    """Observe model-space pointers only. No nearest label or wire-number joins."""
    model = doc.modelspace()
    if POINTER_APP not in doc.appids or len(model) > _MAX_ENTITIES:
        return []
    instances = []
    labels = Counter()
    locators = []
    remaining = _MAX_ENTITIES
    for ref in model:
        if ref.dxftype() != "INSERT" or not ref.attribs:
            continue
        remaining -= len(ref.attribs)
        if remaining < 0:
            return []
        names = set()
        for attr in ref.attribs:
            name = norm(attr.dxf.tag)
            names.add(name)
            if name in ("TAG1", "WIRENO"):
                labels[name, norm(attr.dxf.text)] += 1
            if re.fullmatch(r"X[1248]TERM[0-9]+", name):
                if (pt := _anchor(attr)) is not None:
                    locators.append((pt.x, pt.y))
        if ("TAG1" in names) != ("WIRENO" in names):
            instances.append((ref, names))
    definitions = {}
    devices, wires = [], {}
    for ref, names in instances:
        block = ref.block()
        if block is None or block.block.dxf.flags & 12 or block.block.dxf.base_point.z:
            continue
        key = block.block_record_handle
        if key not in definitions:
            remaining -= len(block)
            if remaining < 0:
                return []
            definitions[key] = defaultdict(list)
            for attr in block.query("ATTDEF"):
                definitions[key][norm(attr.dxf.tag)].append(attr)
        if "WIRENO" in names:
            if fields := _fields(doc, ref, definitions[key], {"WIRENO"}):
                wires[ref.dxf.handle] = fields["WIRENO"]
        elif fields := _fields(doc, ref, definitions[key], DEVICE_FIELDS):
            left = _anchor(fields["X4TERM01"])
            right = _anchor(fields["X1TERM02"])
            if (
                labels["TAG1", norm(fields["TAG1"].dxf.text)] == 1
                and fields["TERM01"].dxf.text != fields["TERM02"].dxf.text
                and right.x - left.x > _TOL
                and abs(right.y - left.y) <= _TOL
            ):
                devices.append((ref, fields))
    if not wires or len(devices) * 2 * (len(lines) + len(locators)) > _MAX_COMPARISONS:
        return []
    observations = []
    for ref, fields in devices:
        for name, (terminal, direction) in _PORTS.items():
            locator = fields[name]
            anchor = _anchor(locator)
            point = (anchor.x, anchor.y)
            if sum(dist(point, p) <= _TOL for p in locators) != 1:
                continue
            hit = _endpoint(point, lines, direction)
            if not hit:
                continue
            line, side = hit
            pointer = _wire(doc, line)
            attr = wires.get(pointer)
            if attr is None:
                continue
            observations.append(
                dict(
                    scope="attribute_wire_pointer",
                    insert=ref.dxf.handle,
                    tag_attribute=fields["TAG1"].dxf.handle,
                    locator=locator.dxf.handle,
                    locator_tag=name,
                    terminal_attribute=fields[terminal].dxf.handle,
                    line=line,
                    side=side,
                    wire_insert=pointer,
                    wire_attribute=attr.dxf.handle,
                    wire_occurrences=labels["WIRENO", norm(attr.dxf.text)],
                    device_identity_verified=False,
                    electrical_verified=False,
                    write_authorized=False,
                )
            )
    usage = Counter(link["line"] for link in observations)
    return [link for link in observations if usage[link["line"]] == 1]


def check_device_evidence(doc, lines, stems, source_path, dxf_sha256):
    """Check both observations together since they can share a line or device."""
    links = _observations(doc, lines)
    clues = [p for item in stems for p in item["paths"] if p["device_clues"]]
    if (links or clues) and not verify_device_source(doc, links, stems, source_path, dxf_sha256):
        # Do not retain a partial group or treat a competing placement as unique.
        for path in clues:
            path.update(device_clues=[], device_scan_incomplete=True)
        return [], False
    return links, True


def device_wire_links(doc, lines, *, source_path=None, dxf_sha256=None):
    links, _ = check_device_evidence(doc, lines, [], source_path, dxf_sha256)
    return links
