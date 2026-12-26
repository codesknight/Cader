"""Offline full-page vector regression. Pixel units. No CAD dispatch or approval."""

import gc
import json
from collections import Counter

import cv2
import numpy as np
from skimage.morphology import skeletonize

from .sheet_structure import text_rows
from .source_structure import vertices


def walks(mask):
    """Traverse thin undirected edges once, keeping junctions as explicit endpoints."""
    core = np.pad(skeletonize(mask > 0), 1)
    stride = core.shape[1]
    flat = core.ravel()
    ids = np.flatnonzero(flat)
    adjacency = {}
    for delta in (1, stride, stride + 1, stride - 1):
        ok = flat[ids + delta]
        if delta > 1 and delta != stride:
            ok &= ~(flat[ids + stride] | flat[ids + delta - stride])
        for u in ids[ok].tolist():
            v = u + delta
            adjacency.setdefault(u, []).append(v)
            adjacency.setdefault(v, []).append(u)
    for v in ids.tolist():
        if v not in adjacency:
            yield np.array([[v % stride - 1, v // stride - 1]], np.float32)
    junctions = {v for v, edges in adjacency.items() if len(edges) != 2}
    for starts in (sorted(junctions), adjacency):
        for u in starts:
            while adjacency[u]:
                chain = [u]
                while True:
                    a = chain[-1]
                    b = adjacency[a].pop()
                    adjacency[b].remove(a)
                    chain.append(b)
                    if b == u or b in junctions:
                        break
                ids = np.asarray(chain)
                yield np.column_stack((ids % stride - 1, ids // stride - 1)).astype(np.float32)


def residual_paths(mask):
    distance = cv2.distanceTransform(mask, cv2.DIST_L2, 3)
    _, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    text = {i + 1 for i in text_rows(stats[1:])}
    for chain in walks(mask):
        x, y = chain[0].astype(int)
        width = max(
            1,
            round(
                float(np.median(distance[chain[:, 1].astype(int), chain[:, 0].astype(int)])) * 2 - 1
            ),
        )
        closed = len(chain) > 2 and np.array_equal(chain[0], chain[-1])
        if len(chain) == 1:
            points = chain + [[0, 0], [0.25, 0]]
        else:
            points = cv2.approxPolyDP(chain, 0.6, closed).reshape(-1, 2)
            if len(points) < (3 if closed else 2):
                points = chain[:-1] if closed else chain
        layer = "OUTLINES"
        if labels[y, x] in text:
            layer = "TEXT_HINT"
        elif len(points) == 2 and np.max(np.abs(points[0] - points[1])) >= 32:
            layer = "LINES"
        yield layer, points, closed, width


def flattened(model):
    for entity in model:
        if entity.dxftype() == "INSERT":
            yield from entity.virtual_entities()
        else:
            yield entity


def typed_export(doc, source):
    """Translate only our restricted unscaled, unrotated block references."""

    def path(entity):
        return dict(
            type="LWPOLYLINE",
            layer=entity.dxf.layer if entity.dxf.layer != "0" else "DEVICES",
            points=np.asarray(entity.get_points("xy")).tolist(),
            closed=entity.closed,
            width=entity.dxf.const_width,
        )

    rows = []
    blocks = {}
    for e in doc.modelspace():
        d = e.dxf
        kind = e.dxftype()
        if kind == "INSERT":
            if d.rotation or (d.xscale, d.yscale, d.zscale) != (1, 1, 1):
                raise ValueError("unexpected insert transform")
            if d.name not in blocks:
                blocks[d.name] = [path(m) for m in doc.blocks[d.name]]
            rows.append(dict(type=kind, layer=d.layer, name=d.name, at=list(d.insert)[:2]))
        elif kind in ("TEXT", "MTEXT"):
            from .sheet_alignment import placement

            at, alignment = placement(e) if kind == "TEXT" else (list(d.insert)[:2], {})
            rows.append(
                dict(
                    type=kind,
                    layer=d.layer,
                    value=d.text,
                    at=at,
                    **alignment,
                    height=d.height if kind == "TEXT" else d.char_height,
                    factor=d.width if kind == "TEXT" else 1,
                    rotation=d.get("rotation", 0) if kind == "TEXT" else e.get_rotation() % 360,
                    **({"style": d.style} if d.style != "CADER" else {}),
                )
            )
        else:
            rows.append(path(e))
    return dict(source=source, entities=rows, blocks=blocks)


def redraw(job, *, small=None, coexist=None):
    import ezdxf

    from .sheet_benchmark import load_gray

    inputs, item, out = job[:3]
    ocr = job[3] if len(job) > 3 else None
    semantic = len(job) > 4 and job[4]
    if semantic and not ocr:
        raise ValueError("semantic redraw requires OCR")
    if small is not None and (not semantic or small["source"] != item):
        raise ValueError("small-text trial must bind the input")
    if coexist is not None and (small is None or not callable(coexist)):
        raise ValueError("missing bound small-text observations or verifier")
    cv2.setNumThreads(1)
    key = item["id"]
    gray = load_gray(inputs, item)
    ink = (gray < 224).astype(np.uint8)
    if not semantic:
        del gray
    data = json.loads((out / (key + ".json")).read_bytes())
    if data["source"] != item:
        raise ValueError("wrong source")
    path = out / (key + ".dxf")
    doc = ezdxf.new("R2010", units=0)
    model = doc.modelspace()
    for layer in ("SYMBOL_HINT", "REUSE_HINT", "TEXT_HINT", "OUTLINES", "LINES", "LEADS"):
        doc.layers.add(layer)
    counts = Counter()
    drawn = np.zeros_like(ink)

    def emit(layer, points, closed, width):
        cv2.polylines(drawn, [np.rint(points).astype(np.int32)], closed, 1, max(1, round(width)))
        model.add_lwpolyline(
            points * [1, -1],
            format="xy",
            close=closed,
            dxfattribs=dict(layer=layer, const_width=width),
        )
        counts[layer] += 1

    residual = ink.copy()
    texts = []
    measured = []
    companions = {}
    if ocr:
        from .sheet_text import select_text

        proposals = json.loads((ocr / (key + ".json")).read_bytes())
        if proposals["source"] != item:
            raise ValueError("different OCR input")
        from .sheet_preflight import preflight

        risk = preflight(ink, proposals["labels"] + proposals.get("local", []))
        targets = []
        texts, used = select_text(
            ink, data["records"], proposals["labels"], semantic, targets, proposals.get("local", ())
        )
        extra = []
        audit = {}
        if semantic and "discovery" in proposals:
            from .sheet_native import restore as recover_native

            if "specialist" not in proposals:
                raise ValueError("discovery requires text evidence")
            extra, audit = recover_native(
                ink,
                used,
                data["records"],
                proposals["labels"] + proposals["local"],
                targets,
                discovered=proposals["discovery"],
                second=proposals.get("second", []),
                rereads=proposals.get("rereads", []),
                instances=proposals.get("instances", []),
                risk=risk,
            )
        doc.layers.add("LABELS")
        doc.styles.add("CADER", font="simhei.ttf")
        if semantic and "specialist" in proposals:
            from .font_delivery import dxf_style
            from .sheet_decision import repair_rows
            from .sheet_fonts import OUTPUT_STYLES, apply_bigfont, apply_fonts

            original = targets[: len(texts)]
            corrections = repair_rows(ink, texts, original, proposals["local"])
            selections = apply_fonts(ink, texts, original)
            texts.extend(extra)
            alignment = []
            adaptive = []
            if "discovery" in proposals:
                from .sheet_adaptive import adapt
                from .sheet_alignment import align
                from .sheet_metrics import calibrate

                detected = audit.get("detection_recovered", 0)
                alignment = align(
                    ink,
                    texts,
                    targets,
                    existing=len(original),
                    supplementary=audit.get("local_recovered", 0),
                    detected=detected,
                )
                selections.extend(apply_bigfont(ink, texts, targets))
                measured = calibrate(texts, targets)
                adaptive = adapt(
                    ink,
                    texts,
                    targets,
                    supplementary=audit.get("local_recovered", 0),
                    detected=detected,
                )
                from .sheet_cell import justify
                from .sheet_writeback import restore as writeback

                additions, proof = writeback(ink, used, data["records"], targets, proposals, risk)
                audit["writeback"] = len(additions)
                measured.extend(
                    dict(edit, index=edit["index"] + len(texts))
                    for edit in calibrate(additions, targets[len(texts) :])
                )
                texts.extend(additions)
                alignment.extend(justify(ink, texts, targets, existing=len(texts) - len(additions)))
                from .sheet_decimal import justify as align_decimals
                from .sheet_writeback_extra import restore as recover_extra

                recovered, supplemental = recover_extra(
                    ink, used, data["records"], targets, proposals, risk
                )
                audit["additional_writeback"] = supplemental
                measured.extend(
                    dict(edit, index=edit["index"] + len(texts))
                    for edit in calibrate(recovered, targets[len(texts) :])
                )
                if recovered:
                    start = len(texts)
                    context = [row.copy() for row in texts] + recovered
                    alignment.extend(
                        edit
                        for edit in justify(ink, context, targets, existing=start)
                        if edit["index"] >= start
                    )
                    texts.extend(recovered)
                alignment.extend(align_decimals(texts, targets))

                from .sheet_lowres import restore as recover_lowres
                from .sheet_recover_residual import restore as recover_residual

                remaining, audit["residual_writeback"] = recover_residual(
                    ink, used, data["records"], targets, proposals, risk
                )
                if remaining:
                    start = len(texts)
                    measured.extend(
                        dict(edit, index=start + edit["index"])
                        for edit in calibrate(remaining, targets[start:])
                    )
                    context = [row.copy() for row in texts] + remaining
                    alignment.extend(
                        edit
                        for edit in justify(ink, context, targets, existing=start)
                        if edit["index"] >= start
                    )
                    texts.extend(remaining)
                soft, audit["lowres_writeback"] = recover_lowres(
                    ink, used, data["records"], targets, proposals, risk, gray=gray
                )
                del gray
                measured.extend(
                    dict(edit, index=len(texts) + edit["index"])
                    for edit in calibrate(soft, targets[len(texts) :])
                )
                texts.extend(soft)
                from .sheet_residual_layout import justify as align_residual

                alignment.extend(align_residual(ink, texts, targets))
                if coexist is not None:
                    from .small_coexist import apply as apply_coexist

                    audit["coexist"] = apply_coexist(
                        ink, used, data["records"], targets, texts, small["rows"], risk, coexist
                    )
                elif small is not None:
                    from .small_writeback import restore as restore_small

                    recovered, audit["small_writeback"] = restore_small(
                        ink, used, data["records"], targets, small["rows"], risk
                    )
                    texts.extend(recovered)
                companions = dxf_style(doc, texts, out)
            for style in {s["style"] for s in texts if "style" in s} - {"CADER_HZ"}:
                doc.styles.add(style, font=OUTPUT_STYLES[style])
            evidence = dict(
                source=item,
                fonts=selections,
                ocr=proposals["specialist"],
                corrections=corrections,
                recovery=audit,
                writeback=proof if "discovery" in proposals else {},
                alignment=alignment,
                adaptive=adaptive,
                preflight=risk,
                metrics=measured,
            )
            (out / (key + ".text.json")).write_text(json.dumps(evidence), encoding="utf8")
        residual[used > 0] = 0
        if not semantic:
            del used
        for row in texts:
            attrs = dict(layer="LABELS", style=row.get("style", "CADER"), insert=row["at"])
            if "rotation" in row:
                attrs["rotation"] = row["rotation"]
            if row["type"] == "TEXT":
                entity = model.add_text(
                    row["value"], dxfattribs=dict(attrs, height=row["height"], width=row["factor"])
                )
                if "align" in row:
                    from ezdxf.enums import TextEntityAlignment

                    entity.set_placement(row["at"], align=TextEntityAlignment[row["align"]])
            else:
                model.add_mtext(
                    row["value"],
                    dxfattribs=dict(attrs, char_height=row["height"], attachment_point=1),
                )
            counts[row["type"]] += 1
    leads = []
    if semantic:
        from .sheet_leads import align_leads, terminal_ends, verify_alignment
        from .sheet_repair import port_stubs, repair, repair_branches, repair_nets, restore_routes

        stubs = []
        terminals = []
        from .sheet_semantics import compare, identify, insert_body, network

        doc.layers.add("DEVICES")
        doc.layers.add("REPAIR")
        tags = identify(data["records"], proposals["labels"])
        devices = []
    for i, rec in enumerate(data["records"]):
        if semantic:
            device = dict(
                id=i,
                bounds=rec["bounds"],
                ports=[dict(id=f"{i}.{k}", at=p["start"]) for k, p in enumerate(rec["ports"])],
                hypothesis=tags.get(i),
            )
            devices.append(device)
        if "shapes" not in rec:
            continue
        x, y, r, b = rec["bounds"]
        residual[y:b, x:r] = 0
        body = []
        for s in rec["shapes"]:
            pts, closed = vertices(s)
            if semantic:
                body.append((pts + [x, y], closed, s["width"]))
                cv2.polylines(
                    drawn,
                    [np.rint(pts + [x, y]).astype(np.int32)],
                    closed,
                    1,
                    max(1, round(s["width"])),
                )
                continue
            emit(
                "REUSE_HINT" if "prototype" in rec else "SYMBOL_HINT",
                pts + [x, y],
                closed,
                s["width"],
            )
        if body and semantic:
            for stub in port_stubs(ink, drawn, rec):
                body.append((stub, False, 1))
                stubs.append(dict(kind="symbol_port", device=i, path=stub.tolist()))
        if body:
            terminals.extend(terminal_ends(rec, body))
            device.update(insert_body(doc, rec, tags.get(i, {}).get("kind", "unknown"), body))
            counts["INSERT"] += 1
        leads.extend(rec["ports"])
    paths = residual_paths(residual)
    if ocr:
        from .sheet_wires import restore

        paths, graph = restore(ink, paths, data["records"], data.get("frames", []))
        (out / (key + ".graph.json")).write_text(json.dumps(graph))
    if semantic:
        paths, aligned = align_leads(ink, residual, paths, terminals)
        stubs.extend(aligned)
    for args in paths:
        emit(*args)
    # Thinning can retract tips where a crop meets a conductor. Fill only missing
    # intervals on a measured uninterrupted run, never extrapolate beyond the stop.
    for p in leads:
        x, y = p["start"]
        u, v = p["end"]
        n = max(abs(u - x), abs(v - y)) + 1
        line = np.rint(np.linspace([x, y], [u, v], n)).astype(int)
        if not ink[line[:, 1], line[:, 0]].all():
            raise ValueError("lead crosses source gap")
        missing = drawn[line[:, 1], line[:, 0]] == 0
        for a, b in np.flatnonzero(np.diff(np.r_[False, missing, False])).reshape(-1, 2):
            emit("LEADS", line[[max(0, a - 1), min(n - 1, b)]], False, 1)
    if ocr:
        from .sheet_wires import restore_dots

        for ring, width in restore_dots(ink, drawn, graph["nodes"]):
            if "DOT" not in doc.layers:
                doc.layers.add("DOT")
            emit("DOT", ring, True, width)
    if semantic:
        expected = network(ink, data["records"], graph)
        before = network(drawn, data["records"], graph)
        edits = stubs + repair(model, ink, drawn, graph, emit)
        edits.extend(repair_nets(ink, drawn, data["records"], graph, expected, emit))
        edits.extend(restore_routes(ink, drawn, data["records"], graph, expected, emit, used))
        edits.extend(repair_branches(ink, drawn, data["records"], graph, expected, emit, used))
        del used
        planned = drawn
    doc.saveas(path)
    model = doc = residual = drawn = None
    gc.collect()
    doc = ezdxf.readfile(path)
    audit = doc.audit()
    if audit.errors or audit.fixes or len(doc.modelspace()) != sum(counts.values()):
        raise ValueError("DXF audit failed")
    readback = np.zeros_like(ink)
    native = []
    text_index = 0
    for entity in flattened(doc.modelspace()):
        if entity.dxftype() in ("TEXT", "MTEXT"):
            from .sheet_text import paint_text

            attr = entity.dxf
            row = dict(
                type=entity.dxftype(),
                layer=attr.layer,
                value=attr.text,
                height=attr.height if entity.dxftype() == "TEXT" else attr.char_height,
                at=list(attr.insert)[:2],
                factor=attr.width if entity.dxftype() == "TEXT" else 1,
            )
            if attr.get("rotation", 0):
                row["rotation"] = int(attr.rotation)
            if attr.style != "CADER":
                row["style"] = attr.style
            if entity.dxftype() == "TEXT":
                from .sheet_alignment import placement

                row["at"], alignment = placement(entity)
                row.update(alignment)
            if row != texts[text_index]:
                raise ValueError("changed native label")
            text_index += 1
            native.append(row)
            if not semantic:
                paint_text(readback, row)
            continue
        points = np.asarray(entity.get_points("xy")) * [1, -1]
        if ocr:
            native.append(
                dict(
                    type="LWPOLYLINE",
                    layer=entity.dxf.layer,
                    points=(points * [1, -1]).tolist(),
                    closed=entity.closed,
                    width=entity.dxf.const_width,
                )
            )
        pen = max(1, round(entity.dxf.const_width))
        cv2.polylines(readback, [np.rint(points).astype(np.int32)], entity.closed, 1, pen)
    if semantic:
        if not np.array_equal(readback, planned):
            raise ValueError("changed vector pixels on DXF readback")
        actual = network(readback, data["records"], graph)
        report = dict(
            source=item,
            devices=devices,
            source_network=expected,
            output_network=actual,
            aligned_endpoints=verify_alignment(doc.modelspace(), aligned),
            before=compare(expected, before),
            after=compare(expected, actual),
            edits=edits,
            quality_accepted=False,
        )
        (out / (key + ".semantic.json")).write_text(json.dumps(report))
        calibrated = {edit["index"] for edit in measured}
        for i, label in enumerate(texts):
            if i in calibrated and not label.get("align"):
                from .sheet_metrics import paint

                if paint(readback, label):
                    continue
            paint_text(readback, label)
    if ocr:
        if text_index != len(texts):
            raise ValueError("missing text")
        export = typed_export(doc, item) if semantic else dict(source=item, entities=native)
        if semantic:
            export["label_targets"] = targets
            export["text_trials"] = 1
            if any(row.get("style") == "CADER_TXT" for row in texts):
                from .sheet_fonts import installed_txt

                bound = installed_txt()
                if not bound or doc.styles.get("CADER_TXT").dxf.font != "txt.shx":
                    raise ValueError("unverified DXF TXT font")
                export["txt_sha256"] = bound[1]
            if companions:
                export["fonts"] = companions
                if doc.styles.get("CADER_HZ").dxf.bigfont != next(iter(companions)):
                    raise ValueError("changed DXF BIGFONT")
        (out / (key + ".cad.json")).write_text(json.dumps(export))
    kernel = cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))
    recalled = int((cv2.dilate(readback, kernel) & ink).sum())
    supported = int((cv2.dilate(ink, kernel) & readback).sum())
    # Exact axis continuity at the crop seam, before any tolerance or dilation.
    continuous = 0
    for p in leads:
        x, y = p["start"]
        u, v = p["end"]
        continuous += int(readback[min(y, v) : max(y, v) + 1, min(x, u) : max(x, u) + 1].all())
    metrics = dict(
        id=key,
        layers=counts,
        reference_ink=int(ink.sum()),
        output_ink=int(readback.sum()),
        recalled=recalled,
        supported=supported,
        leads=len(leads),
        continuous=continuous,
    )
    (out / (key + ".metrics.json")).write_text(json.dumps(metrics))
    preview = np.hstack(
        [
            cv2.resize(
                255 - a * 255, (ink.shape[1] // 5, ink.shape[0] // 5), interpolation=cv2.INTER_AREA
            )
            for a in (ink, readback)
        ]
    )
    (out / (key + ".png")).write_bytes(cv2.imencode(".png", preview)[1].tobytes())
    return metrics
