"""Shared planar observations for local terminal analysis."""

import re
import unicodedata


def visible(doc, e):
    if e.dxf.invisible or e.dxf.layer not in doc.layers:
        return False
    layer = doc.layers.get(e.dxf.layer)
    return not (layer.is_off() or layer.is_frozen()) and tuple(e.dxf.extrusion) == (
        0,
        0,
        1,
    )


def norm(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text)).upper()


def primitives(doc):
    labels, lines, circles = [], [], []
    for e in doc.modelspace().query("TEXT LINE CIRCLE"):
        if not visible(doc, e):
            continue
        h = e.dxf.handle
        if e.dxftype() == "LINE":
            a, b = e.dxf.start, e.dxf.end
            if a.z == b.z == 0 and a != b:
                lines.append((a.x, a.y, b.x, b.y, h, e.dxf.layer))
        elif e.dxftype() == "CIRCLE":
            c = e.dxf.center
            if c.z == 0 and e.dxf.radius > 0:
                circles.append((c.x, c.y, e.dxf.radius, h))
        else:
            p = e.get_placement()[1]
            text = norm(e.plain_text())
            if p.z == 0 and e.dxf.height > 0 and text:
                labels.append((p.x, p.y, text, h, e.dxf.rotation % 360, e.dxf.height))
    return labels, lines, circles


def editable_line(doc, handle):
    ent = doc.entitydb[handle]
    return not (
        ent.dxftype() != "LINE"
        or doc.layers.get(ent.dxf.layer).is_locked()
        or ent.xdata
        or ent.has_extension_dict
        or ent.has_reactors()
        or ent.dxf.thickness
    )
