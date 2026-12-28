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
