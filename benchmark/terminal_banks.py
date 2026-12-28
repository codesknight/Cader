"""Evidence for horizontal numbered rows in flat CAD drawings.

Keep local contact candidates separate from signed terminal identities. A block
attribute belongs to its INSERT, even when two placements share a definition.
"""

import re
from collections import Counter, defaultdict
from math import hypot
from statistics import median

NUMBER = re.compile(r"([A-Z]{0,6})([0-9]{1,6})")


def visible(doc, e):
    if e.dxf.invisible or e.dxf.layer not in doc.layers:
        return False
    layer = doc.layers.get(e.dxf.layer)
    return not (layer.is_off() or layer.is_frozen()) and tuple(e.dxf.extrusion) == (
        0,
        0,
        1,
    )


def collect(doc, normalize, *, grid=False):
    labels = []
    attrs = []

    def put(e, owner=None):
        if not visible(doc, e):
            return
        if e.dxftype() == "ATTRIB":
            if e.dxf.flags & 1 or e.has_embedded_mtext_entity:
                attrs.append(
                    dict(
                        insert=owner,
                        handle=e.dxf.handle,
                        tag=e.dxf.tag,
                        hidden=bool(e.dxf.flags & 1),
                        present=bool(e.plain_text().strip()),
                    )
                )
                return
        if e.dxftype() == "MTEXT":
            pos = e.dxf.insert
            angle = e.get_rotation()
            height = e.dxf.char_height
            left = e.dxf.attachment_point in {1, 4, 7}
        else:
            mode, pos, _ = e.get_placement()
            if mode.name in ("ALIGNED", "FIT") or e.dxf.text_generation_flag & 6:
                return
            angle = e.dxf.rotation
            height = e.dxf.height
            left = mode.name.endswith("LEFT")
        value = e.plain_text().strip()
        if pos.z != 0 or height <= 0 or not value or len(value.splitlines()) != 1:
            return
        text = normalize(value)
        if owner:
            attrs.append(
                dict(
                    insert=owner,
                    handle=e.dxf.handle,
                    tag=e.dxf.tag,
                    value=text,
                    hidden=False,
                    present=True,
                )
            )
        period = 90 if grid else 360
        if abs(angle - round(angle / period) * period) > 1e-6 or any(
            c.isspace() for c in value
        ):
            return
        if grid or NUMBER.fullmatch(text):
            labels.append(
                dict(
                    x=pos.x,
                    y=pos.y,
                    height=height,
                    value=text,
                    handle=e.dxf.handle,
                    insert=owner,
                    left=left,
                    kind=e.dxftype(),
                    **({"quarter": round(angle / 90) % 4} if grid else {}),
                )
            )

    for e in doc.modelspace().query("TEXT MTEXT INSERT"):
        if e.dxftype() != "INSERT":
            put(e)
        elif visible(doc, e) and e.mcount == 1 and e.dxf.insert.z == 0:
            for a in e.attribs:
                put(a, e.dxf.handle)
    return labels, attrs


def _rows(circles):
    rows = defaultdict(list)
    for x, y, r, h in circles:
        rows[round(y, 5), round(r, 5)].append((x, y, r, h))
    for row in rows.values():
        row.sort()
        if len(row) < 4:
            continue
        # Split at large spaces or inserted symbols. Never discard a duplicate
        # circle to make an ambiguous column appear unique.
        run = []
        for point in row:
            if run:
                step = point[0] - run[-1][0]
                if step <= 2 * point[2] or (
                    len(run) > 1 and abs(step / (run[-1][0] - run[-2][0]) - 1) > 0.06
                ):
                    if len(run) >= 4:
                        yield run
                    run = []
            run.append(point)
        if len(run) >= 4:
            yield run


def _numbering(row, labels):
    pitch = median(b[0] - a[0] for a, b in zip(row[:-1], row[1:], strict=True))
    if any(abs(p[0] - row[0][0] - i * pitch) > 0.07 * pitch for i, p in enumerate(row)):
        return
    choices = defaultdict(list)
    for t in labels:
        if abs(t["y"] - row[0][1]) > 1.8 * pitch or t["height"] > pitch:
            continue
        # Use the same anchor convention for an entire row. A left-aligned
        # MTEXT insertion lies to the left of its contact centre.
        delta = (t["x"] - row[0][0]) / pitch
        j = round(delta + (0.25 if t["left"] else 0))
        if (
            not 0 <= j < len(row)
            or not (-0.62 if t["left"] else -0.38) < delta - j < 0.38
        ):
            continue
        choices[j].append(t)
    for first in choices[0]:
        prefix, start = NUMBER.fullmatch(first["value"]).groups()
        for step in (1, -1):
            seq = []
            for j, point in enumerate(row):
                possible = [
                    t
                    for t in choices[j]
                    if abs(t["y"] - first["y"]) < 0.18 * pitch
                    and t["left"] == first["left"]
                    and t["kind"] == first["kind"]
                ]
                if len(possible) != 1:
                    break
                t = possible[0]
                key, n = NUMBER.fullmatch(t["value"]).groups()
                if (
                    key != prefix
                    or int(n) != int(start) + j * step
                    or abs((t["x"] - point[0]) - (first["x"] - row[0][0]))
                    > 0.24 * pitch
                ):
                    break
                seq.append(t)
            if len(seq) == len(row):
                yield seq


def _stems(circle, lines):
    x, y, r, _ = circle
    hits = []
    for a, b, c, d, h, _ in lines:
        if abs(a - c) > 0.001 * r or abs(x - a) > 0.05 * r:
            continue
        dist = min(hypot(a - x, b - y), hypot(c - x, d - y))
        if (
            min(dist, abs(dist - r)) < 0.05 * r
            and max(abs(b - y), abs(d - y)) > 1.25 * r
        ):
            hits.append(h)
    return hits


def _shared_transverse(rows, lines, circles):
    """Flag stems ending inside a common transverse LINE for context review.

    The same pattern occurs in graphical symbols. Even exact incidence
    does not imply an electrical junction. Never extend the terminal graph.
    """
    if not rows:
        return []
    segments = {line[4]: line for line in lines}
    marks = {c[3]: c for c in circles}
    horizontal = [
        line for line in lines if abs(line[3] - line[1]) < abs(line[2] - line[0])
    ]
    found = []
    for index, row in enumerate(rows):
        by_line = defaultdict(list)
        for contact in row["contacts"]:
            for circle, stems in zip(contact["circles"], contact["stems"], strict=True):
                if len(stems) != 1:
                    continue
                a, b, c, d, h, _ = segments[stems[0]]
                x, y, r, _ = marks[circle]
                u, v = max(((a, b), (c, d)), key=lambda pt: hypot(pt[0] - x, pt[1] - y))
                tol = 0.001 * r
                hits = []
                for left, low, right, high, handle, _ in horizontal:
                    if (
                        abs(high - low) > tol
                        or not min(left, right) + tol < u < max(left, right) - tol
                    ):
                        continue
                    at = low + (high - low) * (u - left) / (right - left)
                    if abs(at - v) <= tol:
                        hits.append(handle)
                if len(hits) == 1:
                    by_line[hits[0]].append(
                        dict(text=contact["text"], circle=circle, stem=h)
                    )
        for handle, items in sorted(by_line.items()):
            if len({p["text"] for p in items}) >= 2 and len(
                {p["stem"] for p in items}
            ) == len(items):
                found.append(dict(row=index, line=handle, incidences=items))
    return found


def inspect_banks(doc, lines, circles, normalize, *, incomplete=False):
    labels, attrs = collect(doc, normalize)
    groups = defaultdict(list)
    for row in _rows(circles):
        sequences = list(_numbering(row, labels))
        if len(sequences) == 1:
            seq = sequences[0]
            groups[tuple(t["handle"] for t in seq)].append((seq, row))
    counts = Counter(h for key in groups for h in key)
    results = []
    for key, rows in groups.items():
        if len(rows) > 2 or any(counts[h] != 1 for h in key):
            continue
        seq, first = rows[0]
        if len(rows) == 2:
            second = rows[1][1]
            if any(
                abs(a[0] - b[0]) > 0.05 * a[2]
                or abs(a[2] - b[2]) > 0.01 * a[2]
                or (a[1] - t["y"]) * (b[1] - t["y"]) >= 0
                for a, b, t in zip(first, second, seq, strict=True)
            ):
                continue
        contacts = []
        for j, t in enumerate(seq):
            marks = [row[j] for _, row in rows]
            contacts.append(
                dict(
                    label=t["value"],
                    source=t["kind"],
                    text=t["handle"],
                    insert=t["insert"],
                    circles=[m[3] for m in marks],
                    stems=[_stems(m, lines) for m in marks],
                )
            )
        if len(rows) == 1 and not all(
            hypot(t["x"] - m[0], t["y"] - m[1]) < 0.6 * m[2]
            for t, m in zip(seq, first, strict=True)
        ):
            if not all(c["stems"][0] for c in contacts) and not (
                incomplete and sum(len(c["stems"][0]) == 1 for c in contacts) >= 3
            ):
                continue
        results.append(
            dict(kind="paired" if len(rows) == 2 else "single", contacts=contacts)
        )
    return dict(
        rows=results,
        attributes=attrs,
        scope="local_candidates",
        signoff_verified=False,
        shared_transverse=_shared_transverse(results, lines, circles),
    )
