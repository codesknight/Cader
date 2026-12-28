"""Simulate a registered bridge, directed page links and jumper faults together.

Controlled flat models only. A trusted pre-append LINE digest refers to the
instant just before one additional short was drawn, after the other faults.
No reference drawing, original handles or fault locations are supplied.
"""

from copy import deepcopy

from terminal_banks import visible
from terminal_contact_repair import editable_line
from terminal_copy import _links
from terminal_jumper import components, contacts, diagnose
from terminal_mixed import mixed
from terminal_revision import page_links, snapshot_digest
from terminal_strip import analyze, primitives


def _pages(doc, report, sheet_map, expected):
    observed = _links(doc, report, sheet_map)
    # Check one-to-one endpoints on each side before applying the more
    # specific directed source convention. Never reorder an undirected edge.
    page_links(expected, observed)
    inventory = {
        (p["strip"], p["terminal"])
        for p in report["ports"]
        if "marker" in p and not set(p["issues"]) - {"unlabelled"}
    }
    desired = {tuple(a): tuple(b) for a, b in expected}
    if not desired or {s for s, _ in observed} != desired.keys():
        raise ValueError("unregistered page source")
    edits = []
    for (src, dst), e in observed.items():
        wanted = desired[src]
        for page, strip, pin in (src, dst, wanted):
            if sheet_map.get(strip) != page or (strip, pin) not in inventory:
                raise ValueError("invalid registered terminal")
        if dst == wanted:
            continue
        if dst[0] != wanted[0]:
            raise ValueError("page scope changed")
        text = "/".join(src) + "->" + "/".join(wanted)
        edits.append(dict(handle=e.dxf.handle, expected=e.dxf.text, text=text))
    return edits


def _bridge(report, lines, circles, declared, expected, digest):
    if not digest:
        raise ValueError("pre-append digest required")
    state = diagnose(report, lines, circles, declared)
    links = [(tuple(a[1:]), tuple(b[1:])) for a, b in expected]
    # A common device pin can connect otherwise disjoint local groups.
    pins = [(tuple(e["local"]), ("pin", *e["remote"])) for e in report["edges"]]
    groups = components([(tuple(a), tuple(b)) for a, b in declared] + links + pins)
    candidates = []
    for hit in contacts(report["ports"], lines):
        if not hit["exact"] or hit["pair"] not in state["bridges"]:
            continue
        if any(set(hit["pair"]) <= set(group) for group in groups):
            continue
        h = hit["handle"]
        if snapshot_digest([line for line in lines if line[4] != h]) == digest:
            candidates.append(h)
    if len(candidates) != 1:
        raise ValueError("no unique independent bridge")
    return candidates[0]


def simulate(doc, *, declared, expected, sheet_map, before_append):
    """A local pair list and oriented cross-page register must both be complete."""
    for e in doc.modelspace():
        if (
            e.dxftype() not in {"LINE", "TEXT", "CIRCLE"}
            or not visible(doc, e)
            or doc.layers.get(e.dxf.layer).is_locked()
            or e.xdata
            or e.has_extension_dict
            or e.has_reactors()
            or e.dxf.thickness
        ):
            raise ValueError("outside controlled model")
    report = analyze(doc)
    _, lines, circles = primitives(doc)
    if len(lines) != len(doc.modelspace().query("LINE")):
        raise ValueError("unsupported LINE scope")
    pages = _pages(doc, report, sheet_map, expected)
    bridge = _bridge(report, lines, circles, declared, expected, before_append)
    if not editable_line(doc, bridge):
        raise ValueError("protected bridge")
    out = deepcopy(doc)
    out.modelspace().delete_entity(out.entitydb[bridge])
    for cmd in pages:
        out.entitydb[cmd["handle"]].dxf.text = cmd["text"]
    remaining = primitives(out)[1]
    plan = mixed(analyze(out), remaining, circles, declared)
    if (
        plan["status"] not in {"proposed_copy_repair", "declared_pairs_match"}
        or 1 + len(pages) + len(plan["edits"]) > 8
    ):
        raise ValueError("unresolved mixed fault")
    for cmd in plan["edits"]:
        e = out.entitydb[cmd["handle"]]
        if (
            not editable_line(out, e.dxf.handle)
            or [list(e.dxf.start), list(e.dxf.end)] != cmd["expected"]
        ):
            raise ValueError("stale endpoint")
        for key, value in cmd["endpoint"].items():
            setattr(e.dxf, key, value)
    final = analyze(out, declared)
    if (
        final["diagnosis"]["status"] != "declared_pairs_match"
        or final["diagnosis"]["review"]
        or _pages(out, final, sheet_map, expected)
        or final["ports"] != report["ports"]
        or final["edges"] != report["edges"]
    ):
        raise ValueError("joint recheck failed")
    return out, dict(
        removed=bridge,
        links=pages,
        leads=plan["edits"],
        signoff_verified=False,
        engineering_verified=False,
        write_authorized=False,
    )


def _project_bridge(report, doc, owners, handle):
    """Require one direct rim-to-rim chord between separate observed groups."""
    from math import dist

    from terminal_observation import links

    entity = doc.entitydb[handle]
    if not editable_line(doc, handle) or not visible(doc, entity):
        raise ValueError("protected bridge")
    _, lines, circles = primitives(doc)
    extra = [line for line in lines if line[4] == handle]
    if len(extra) != 1:
        raise ValueError("missing planar bridge")
    x, y, u, v, _, _ = extra[0]
    dx, dy = u - x, v - y
    length = dist((x, y), (u, v))
    marks = {
        p["marker"]["handle"]: (p["strip"], p["terminal"])
        for p in report["ports"]
        if "marker" in p and not set(p["issues"]) - {"unlabelled"}
    }
    endpoints = [[], []]
    for a, b, r, h in circles:
        f = ((a - x) * dx + (b - y) * dy) / length**2
        gap = dist((a, b), (x + min(1, max(0, f)) * dx, y + min(1, max(0, f)) * dy)) - r
        if gap > 1e-8:
            continue
        if h not in marks or abs(gap) > 1e-8 or 0 <= f <= 1 or length <= 4 * r:
            raise ValueError("obstructed or ambiguous bridge")
        endpoints[int(f > 1)].append(h)
    if any(len(h) != 1 for h in endpoints):
        raise ValueError("missing unique bridge tips")
    a, b = (h[0] for h in endpoints)
    if (
        not owners.get(a)
        or owners[a] != owners.get(b)
        or owners[a] != owners.get(handle)
    ):
        raise ValueError("outside common frame")
    prior = links(report["ports"], [e for e in lines if e[4] != handle])
    # Include uncertain existing links conservatively when excluding redundant paths.
    groups = components(
        [t["pair"] for t in prior]
        + [(tuple(e["local"]), ("pin", *e["remote"])) for e in report["edges"]]
    )
    if marks[a] == marks[b] or any({marks[a], marks[b]} <= set(g) for g in groups):
        raise ValueError("pre-existing path")
    return [marks[a], marks[b]]


def _project_swap(before, after, layout, doc):
    from terminal_frame import sheet_references

    old, new = [sheet_references(layout, t) for t in (before, after)]
    if old["unresolved"] or new["unresolved"]:
        raise ValueError("unresolved page references")

    def index(report):
        return {tuple(t["local"]): t for t in report["paths"]}

    a, b = index(old), index(new)
    if (
        a.keys() != b.keys()
        or len(a) != len(old["paths"])
        or len(b) != len(new["paths"])
    ):
        raise ValueError("changed terminal inventory")
    changed = [k for k in a if a[k]["remote"] != b[k]["remote"]]
    if (
        len(changed) != 2
        or len({a[k]["target_sheet"] for k in changed}) != 2
        or any(
            a[k]["remote"] != b[j]["remote"]
            for k, j in zip(changed, reversed(changed), strict=True)
        )
    ):
        raise ValueError("expected one cross-page swap")
    edits = []
    for p in before["ports"]:
        key = (p["strip"], p["terminal"])
        if key not in changed:
            continue
        for h in p["reference_handles"]:
            t = doc.entitydb[h]
            if (
                t.dxftype() != "TEXT"
                or not visible(doc, t)
                or doc.layers.get(t.dxf.layer).is_locked()
                or t.xdata
                or t.has_extension_dict
                or t.has_reactors()
                or t.dxf.thickness
                or t.dxf.text != "-".join(b[key]["remote"])
            ):
                raise ValueError("protected or stale reference")
            edits.append(dict(handle=h, expected=t.dxf.text, text=p["reference"]))
    if not 2 <= len(edits) <= 7:
        raise ValueError("outside joint scope")
    return edits


def simulate_project(reference, damaged, *, sheets):
    """Compare two trusted, stable-handle working models. Memory only.

    A project snapshot is required. Absolute sheet identity comes from the
    original frame inserts. This cannot authorize erasure in a DWG.
    """
    from terminal_copy import entity_tags
    from terminal_frame import inspect_model_sheets
    from terminal_strip import reconstruct

    def scope(doc):
        tags = {e.dxf.handle: entity_tags(doc, e) for e in doc.modelspace()}
        if len(tags) != len(doc.modelspace()):
            raise ValueError("non-unique handles")
        return tags

    baseline = scope(reference)
    current = scope(damaged)
    extras = current.keys() - baseline.keys()
    if len(extras) != 1 or baseline.keys() - current.keys():
        raise ValueError("expected one addition")
    handle = extras.pop()
    before, after = reconstruct(reference), reconstruct(damaged)
    layout = inspect_model_sheets(damaged, sheets)
    if len(layout["frames"]) != sheets:
        raise ValueError("incomplete frames")
    edits = _project_swap(before, after, layout, damaged)
    if {h for h in baseline if baseline[h] != current[h]} != {
        e["handle"] for e in edits
    }:
        raise ValueError("unexpected model change")
    bridge = _project_bridge(before, damaged, layout["owners"], handle)
    out = deepcopy(damaged)
    out.modelspace().delete_entity(out.entitydb[handle])
    for e in edits:
        out.entitydb[e["handle"]].dxf.text = e["text"]
    if scope(out) != baseline or reconstruct(out) != before:
        raise ValueError("model recheck failed")
    return out, dict(
        removed=handle,
        bridge=bridge,
        links=edits,
        verified_references=len(before["edges"]),
        signoff_verified=False,
        engineering_verified=False,
        write_authorized=False,
    )
