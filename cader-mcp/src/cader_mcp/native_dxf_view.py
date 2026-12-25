"""A flat, handle-linked CAD view. No block explosion and no external file resolution."""

from collections import Counter

TEXT = {"TEXT", "ATTRIB", "ATTDEF", "MTEXT"}
MOVE = {
    "LINE",
    "LWPOLYLINE",
    "ARC",
    "CIRCLE",
    "ELLIPSE",
    "TEXT",
    "MTEXT",
    "INSERT",
    "POINT",
    "ATTRIB",
    "ATTDEF",
}
KNOWN = MOVE | {
    "POLYLINE",
    "SOLID",
    "TRACE",
    "3DFACE",
    "SPLINE",
    "DIMENSION",
    "HATCH",
    "RAY",
    "XLINE",
    "LEADER",
    "VIEWPORT",
    "IMAGE",
    "WIPEOUT",
    "SHAPE",
    "MESH",
    "MULTILEADER",
    "MLEADER",
    "TOLERANCE",
    "MLINE",
    "MPOLYGON",
    "HELIX",
    "3DSOLID",
    "REGION",
    "BODY",
    "TABLE",
    "ACAD_TABLE",
}


def tables(doc):
    """Return both symbol-table properties and the layout/definition scopes."""
    layers = []
    styles = []
    blocks = []
    layouts = []
    for e in doc.layers:
        d = e.dxf
        layers.append(
            dict(
                handle=d.handle,
                name=d.name,
                color=d.color,
                linetype=d.linetype,
                lineweight=d.lineweight,
                frozen=e.is_frozen(),
                off=e.is_off(),
                locked=e.is_locked(),
                flags=d.flags,
                plot=d.plot,
                true_color=d.true_color,
            )
        )
    for e in doc.styles:
        d = e.dxf
        styles.append(
            dict(
                handle=d.handle,
                name=d.name,
                font=d.font,
                bigfont=d.bigfont,
                width=float(d.width),
                height=float(d.height),
                oblique=float(d.oblique),
                flags=d.flags,
                generation_flags=d.generation_flags,
            )
        )
    for b in doc.blocks:
        if b.is_any_layout:
            continue
        d = b.block.dxf
        blocks.append(
            dict(
                handle=b.block_record_handle,
                name=b.name,
                base=list(d.base_point),
                flags=d.flags,
                xref=bool(d.flags & 12),
                xref_path=d.xref_path,
                count=len(b),
            )
        )
    for layout in doc.layouts:
        layouts.append(
            dict(
                handle=layout.block_record_handle,
                name=layout.name,
                model=layout.is_modelspace,
                order=layout.dxf_layout.dxf.taborder,
                count=len(layout),
            )
        )
    return dict(
        version=doc.dxfversion,
        units=int(doc.units),
        layers=layers,
        styles=styles,
        blocks=blocks,
        layouts=layouts,
    )


def members(doc):
    for block in doc.blocks:
        for e in block:
            yield e, None
            if e.dxftype() == "INSERT":
                for attrib in e.attribs:
                    yield attrib, e.dxf.handle


def anchor(e):
    """Editable WCS point in its own space. Definition members stay in local space."""
    typ = e.dxftype()
    d = e.dxf
    if typ == "MTEXT":
        return list(d.insert)
    if typ in TEXT:
        return list(e.ocs().to_wcs(e.get_placement()[1]))
    if typ == "INSERT":
        return list(e.ocs().to_wcs(d.insert))
    if typ in ("ARC", "CIRCLE"):
        return list(e.ocs().to_wcs(d.center))
    if typ == "ELLIPSE":
        return list(d.center)
    if typ == "LINE":
        return list(d.start)
    if typ == "LWPOLYLINE" and len(e):
        return list(next(e.vertices_in_wcs()))
    if typ == "POINT":
        return list(d.location)


def _unlocked(e):
    layers = e.doc.layers
    return e.dxf.layer in layers and not layers.get(e.dxf.layer).is_locked()


def wire_endpoints(e):
    """Two distinct WCS ends. Do not silently flatten a closed, curved or tilted path."""
    if e.dxftype() == "LINE":
        ends = [list(e.dxf.start), list(e.dxf.end)]
    elif (
        e.dxftype() == "LWPOLYLINE"
        and len(e) >= 2
        and not e.closed
        and not e.has_arc
        and e.dxf.extrusion == (0, 0, 1)
    ):
        ends = [[float(e[i][0]), float(e[i][1]), e.dxf.elevation] for i in (0, -1)]
    else:
        return None
    return ends if ends[0] != ends[1] else None


def editable(e, parent=None):
    """Only allow plain content and unambiguous placement edits in real layouts."""
    typ = e.dxftype()
    if typ not in MOVE or not _unlocked(e) or e.has_extension_dict:
        return []
    container = e.doc.entitydb[parent] if parent else e
    if parent and not _unlocked(container):
        return []
    space = container.get_layout()
    if space is None or not space.is_any_layout:
        return []
    if typ == "INSERT":
        block = e.block()
        if (
            block is None
            or block.block.dxf.flags & 12
            or any(
                not _unlocked(a) or a.has_embedded_mtext_entity or a.has_extension_dict
                for a in e.attribs
            )
        ):
            return []
    if typ in ("ATTRIB", "ATTDEF") and e.has_embedded_mtext_entity:
        return []
    if typ == "MTEXT" and e.has_columns:
        return []
    choices = []
    if typ in TEXT:
        text = e.dxf.text
        if text == e.plain_text() and not any(
            t in text for t in ("\\", "{", "}", "%%", "%<", ">%")
        ):
            choices.append("text")
    if anchor(e) is not None and not (typ == "ATTRIB" and e.dxf.lock_position):
        choices.append("move")
    if wire_endpoints(e):
        choices.append("endpoint")
    return choices


def _value(value):
    if isinstance(value, bytes):
        return {"hex": value.hex()}
    if value is None or isinstance(value, (str, int, float)):
        return value
    return [_value(item) for item in value]


def _geometry(e):
    """Coordinates in the original DXF frames. Preserve OCS and WCS placement separately."""
    from ezdxf.lldxf.tagwriter import TagCollector

    typ = e.dxftype()
    d = e.dxf
    geometry = {
        k: _value(v)
        for k, v in e.dxfattribs().items()
        if k not in ("handle", "layer", "owner", "text")
    }
    if typ == "LWPOLYLINE":
        geometry.update(
            const_width=d.const_width,
            vertices=[list(v) for v in e.get_points("xyseb")],
            vertex_format="xyseb",
            closed=e.closed,
        )
    elif typ == "POLYLINE":
        geometry.update(
            vertices=[{k: _value(v) for k, v in item.dxfattribs().items()} for item in e.vertices],
            closed=e.is_closed,
        )
    elif typ == "SPLINE":
        geometry.update(
            control_points=_value(e.control_points),
            fit_points=_value(e.fit_points),
            weights=list(e.weights),
            knots=list(e.knots),
        )
    elif typ == "MTEXT":
        geometry.update(
            flow_direction=d.flow_direction,
            insert=list(d.insert),
            direction=list(e.get_text_direction()),
            height=d.char_height,
            rotation=e.get_rotation(),
            attachment=d.attachment_point,
            style=d.style,
            width=d.width,
        )
    elif typ in TEXT:
        align, p1, p2 = e.get_placement()
        geometry.update(
            insert=list(d.insert),
            alignment=align.name,
            placement=list(p1),
            second=list(p2) if p2 is not None else None,
            style=d.style,
            height=d.height,
            width=d.width,
            rotation=d.rotation,
        )
    elif typ == "INSERT":
        geometry.update(
            name=d.name,
            matrix=[list(row) for row in e.matrix44().rows()],
            attributes=[a.dxf.handle for a in e.attribs],
            rows=d.row_count,
            columns=d.column_count,
            row_spacing=d.row_spacing,
            column_spacing=d.column_spacing,
        )
    elif typ not in {
        "ARC",
        "CIRCLE",
        "LINE",
        "POINT",
        "SOLID",
        "TRACE",
        "ELLIPSE",
        "3DFACE",
        "RAY",
        "XLINE",
    }:
        # Complex entities may contain nested vertex streams, pattern data and
        # opaque extension tags that have no flat namespace representation.
        geometry["tags"] = [
            [code, _value(value)] for code, value in TagCollector.dxftags(e, e.doc.dxfversion)
        ]
    return geometry


def describe(doc):
    """Describe each entity once. INSERT.matrix maps row vectors into the containing space."""
    from ezdxf.entities.dxfentity import DXFTagStorage

    data = tables(doc)
    layouts = {layout["handle"]: layout["name"] for layout in data["layouts"]}
    rows = []
    kinds = Counter()
    unsupported = Counter()
    for e, parent in members(doc):
        d = e.dxf
        kind = e.dxftype()
        owner = d.get("owner")
        opaque = isinstance(e, DXFTagStorage)
        row = dict(
            handle=d.handle,
            type=kind,
            layer=e.graphic_properties().get("layer", "0") if opaque else d.get("layer", "0"),
            owner=owner,
            layout=layouts.get(doc.entitydb[parent].dxf.owner if parent else owner),
            geometry=_geometry(e),
            editable=editable(e, parent),
        )
        if parent:
            row["parent"] = parent
        point = anchor(e)
        if point is not None:
            row["anchor"] = point
        if "endpoint" in row["editable"]:
            row["endpoints"] = wire_endpoints(e)
        if kind in TEXT:
            row.update(text=d.text, plain_text=e.plain_text(), style=d.style)
            if kind in ("ATTRIB", "ATTDEF"):
                row["tag"] = d.tag
                if e.has_embedded_mtext_entity:
                    row.update(
                        embedded_mtext=e.virtual_mtext_entity().text,
                        plain_text=e.plain_mtext(fast=False),
                    )
        elif kind == "DIMENSION":
            row["text_override"] = d.text
        elif kind == "INSERT":
            block = e.block()
            row["definition"] = block.block_record_handle if block else None
            row["unresolved"] = block is None or bool(block.block.dxf.flags & 12)
        if opaque or kind not in KNOWN:
            unsupported[kind] += 1
        rows.append(row)
        kinds[kind] += 1
    data.update(entities=rows, counts=dict(kinds), unsupported=dict(unsupported))
    return data
