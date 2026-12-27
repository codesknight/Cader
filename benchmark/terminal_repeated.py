"""Read-only review of a cable code printed at two different terminal strips.

Keep both grouping bars intact. Neither their summed count nor a common
description identifies cores, establishes a connection or merges devices.
"""

import re
from collections import Counter, defaultdict
from itertools import pairwise

from terminal_cable_review import _bar, _specifications
from terminal_strip import norm

NUMBER = re.compile(r"\([0-9]{3}\)")


def _caption(tag, words, owners):
    x, y, _, h, rotation, height = tag
    if rotation != 90 or owners.get(h) is None:
        return None
    hits = [
        t
        for t in words
        if t[4] == 90
        and 2 * height < t[0] - x < 3 * height
        and abs(t[1] - y) < 0.1 * height
    ]
    if len(hits) == 1 and owners.get(hits[0][3]) == owners[h]:
        return hits[0]
    return None


def _short(name):
    # Never drop multiple numbers, terminal suffixes or boundary qualifiers.
    match = NUMBER.search(name)
    if (
        match
        and match.start()
        and match.end() < len(name)
        and len(NUMBER.findall(name)) == 1
    ):
        return name[: match.start()] + name[match.end() :]
    return name


def _descriptions(rows, tags, words, owners, *, copies=2):
    """Corroborate a prefix on unrelated exact matches before comparing text."""
    names = defaultdict(set)
    support = defaultdict(dict)
    captions = {}
    count = Counter(norm(c) for row in rows for c in row["fields"]["code"])
    # Retain one reproducible example per distinct endpoint name. A repeated
    # name is not independent support, even when it occurs on several codes.
    for row in sorted(rows, key=lambda r: tuple(map(norm, r["fields"]["code"]))):
        for field in ("start", "end"):
            for value in row["fields"][field]:
                name = norm(value)
                names[_short(name)].add(name)
        if row["issues"]:
            continue
        code = norm(row["values"]["code"])
        if count[code] != 1 or len(tags[code]) not in (1, 2):
            continue
        labels = [_caption(tag, words, owners) for tag in tags[code]]
        if not all(labels) or len({t[2] for t in labels}) != 1:
            continue
        text = labels[0][2]
        prefix, body = text[:2], text[2:]
        if not re.fullmatch(r"[\u4e00-\u9fff]{2}", prefix) or len(body) < 3:
            continue
        fields = [
            k
            for k in ("start", "end")
            if body in (norm(row["values"][k]), _short(norm(row["values"][k])))
        ]
        if len(fields) != 1:
            continue
        field = fields[0]
        name = norm(row["values"][field])
        if len(labels) == 1:
            if name == body:
                support[prefix].setdefault(
                    name,
                    dict(
                        wiring=[tags[code][0][3], labels[0][3]],
                        schedule=row["handles"][field][0],
                    ),
                )
        if len(labels) == copies:
            captions[code] = (labels, prefix, body, field, name)
    results = {}
    for code, (labels, prefix, body, field, name) in captions.items():
        anchors = support[prefix]
        witnesses = [v for k, v in sorted(anchors.items()) if k != name]
        exact = copies == 1 and name == body
        if (exact or len(witnesses) >= 2) and names[_short(body)] == {name}:
            results[code] = dict(
                labels=[t[3] for t in labels],
                field=field,
                omitted_number=name != body,
                witnesses=[] if exact else witnesses,
            )
    return results


def _group(doc, tag, items, ports, owners, lines, headings):
    if len(items) < 2:
        return None
    paths = [item["evidence"] for item in items]
    bar = _bar(paths, tag, owners)
    if not bar or any(p[0] not in ports for p in paths):
        return None
    cells = [ports[p[0]] for p in paths]
    if len({p["heading"] for p in cells}) != 1:
        return None
    first = cells[0]
    page = owners[tag]
    if (page, first["heading"]) not in headings:
        return None
    strips = {p["strip"] for p in cells}
    if len(strips) != 1 or any(
        [cell["strip"], cell["terminal"]] != item["local"]
        or not re.fullmatch("[1-9][0-9]{0,5}", cell["terminal"])
        for cell, item in zip(cells, items, strict=True)
    ):
        return None
    ordered = sorted(
        zip(cells, paths, strict=True), key=lambda entry: entry[0]["bounds"][0]
    )
    pitch = first["bounds"][2] - first["bounds"][0]
    eps = 0.001 * pitch
    if any(
        int(b["terminal"]) != int(a["terminal"]) + 1
        or abs(a["bounds"][2] - b["bounds"][0]) > eps
        or abs(a["cap"] - b["cap"]) > eps
        for (a, _), (b, _) in pairwise(ordered)
    ):
        return None
    # A missing first/last stem still leaves a consecutive subsequence.
    # Check both bar ends and every visible incoming vertical LINE.
    (x, y), (u, _) = doc.entitydb[bar].get_points("xy")
    left, right = sorted([x, u])
    stems = {
        h: a
        for a, b, c, d, h, _ in lines
        if left - eps <= a <= right + eps
        and abs(a - c) < 1e-6
        and abs(max(b, d) - y) < eps
        and min(b, d) < y - eps
    }
    if (
        set(stems) != {p[1] for p in paths}
        or abs(stems[ordered[0][1][1]] - left) > eps
        or abs(stems[ordered[-1][1][1]] - right) > eps
    ):
        return None
    return dict(
        sheet=page,
        heading=first["heading"],
        strip=first["strip"],
        terminals=[c["terminal"] for c, _ in ordered],
        paths=[p for _, p in ordered],
    )


def review_repeated(
    docs, rows, words, lines, layout_words, owners, identity, ports, bundles
):
    tags = defaultdict(list)
    locations = defaultdict(list)
    for item in words:
        tags[item[2]].append(item)
    for item in layout_words:
        locations[item[2]].append(item)
    specs = _specifications(docs["schedule"])
    descriptions = _descriptions(rows, tags, words, owners)
    headings = {
        (page, h)
        for row in identity["groups"]
        if row["supported"] and row["role"] == "strip"
        for page, hs in row["by_sheet"].items()
        for h in hs
        if owners.get(h) == page
    }
    local = Counter((p["strip"], p["terminal"]) for p in ports)
    cells = {p["number"]: p for p in ports if local[p["strip"], p["terminal"]] == 1}
    paths = defaultdict(list)
    for item in bundles:
        paths[item["evidence"][-1]].append(item)
    candidates = []
    for row in rows:
        if row["issues"]:
            continue
        code = norm(row["values"]["code"])
        desc = descriptions.get(code)
        spec = specs.get(code)
        if (
            not desc
            or not spec
            or spec["schedule"] != row["handles"]
            or len(locations[code]) != 1
            or locations[code][0][4] != 0
        ):
            continue
        groups = []
        for tag, caption in zip(tags[code], desc["labels"], strict=True):
            h = tag[3]
            if any(item["code"] != code for item in paths[h]):
                break
            group = _group(docs["wiring"], h, paths[h], cells, owners, lines, headings)
            if group:
                groups.append(dict(group, caption=caption))
        if len(groups) != 2 or groups[0]["strip"] == groups[1]["strip"]:
            continue
        a, b = (
            {g["caption"], g["heading"], *(h for p in g["paths"] for h in p)}
            for g in groups
        )
        if a & b:
            continue
        total = sum(len(g["paths"]) for g in groups)
        n = spec["factor"]
        candidates.append(
            dict(
                code=code,
                layout=locations[code][0][3],
                spec=spec,
                description=desc,
                groups=groups,
                observed=total,
                relation="above" if total > n else "below" if total < n else "equal",
                connection_state="unknown",
            )
        )
    return dict(candidates=candidates, write_authorized=False, signoff_verified=False)
