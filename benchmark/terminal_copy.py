"""In-memory simulation for a flat, controlled multi-sheet test drawing."""

import copy
import re
from collections import Counter

from ezdxf.lldxf.tagwriter import TagCollector
from terminal_revision import page_links, reconcile
from terminal_strip import analyze, primitives

ADDRESS = r"P[0-9]+/[A-Z]+[0-9]+/[0-9]+"
LINK = re.compile(f"({ADDRESS})->({ADDRESS})")


def entity_tags(doc, entity):
    """Return entity tags except the entity ID and its space owner."""
    tags = TagCollector(dxfversion=doc.dxfversion, optional=False)
    entity.export_dxf(tags)
    if not tags.tags:
        raise ValueError("missing DXF tags")
    return tuple((k, repr(v)) for k, v in tags.tags if k not in {5, 330})


def signature(doc):
    """Compare all model-space DXF tags except entity ID and its space owner."""
    return Counter(entity_tags(doc, e) for e in doc.modelspace())


def _links(doc, report, sheet_map):
    ports = Counter((p["strip"], p["terminal"]) for p in report["ports"])
    links = {}
    for entity in doc.modelspace().query("TEXT"):
        value = entity.dxf.text
        if "->" not in value:
            continue
        match = LINK.fullmatch(value)
        if not match:
            raise ValueError("unsupported cross-page reference")
        edge = tuple(tuple(v.split("/")) for v in match.groups())
        for page, strip, term in edge:
            if sheet_map.get(strip) != page or ports[strip, term] != 1:
                raise ValueError("unknown page or terminal")
        if edge in links:
            raise ValueError("duplicate link")
        links[edge] = entity
    return links


def simulate_copy(reference, damaged, declared, sheet_map):
    """Return a new in-memory document only after the full model matches.

    This fixture path has no CAD write or delete capability. Both inputs
    remain intact. Only exact machine-readable cross-page references qualify.
    """
    from terminal_banks import visible

    for doc in (reference, damaged):
        for e in doc.modelspace():
            if (
                e.dxftype() not in {"LINE", "CIRCLE", "TEXT"}
                or not visible(doc, e)
                or doc.layers.get(e.dxf.layer).is_locked()
                or e.xdata
                or e.has_extension_dict
                or e.has_reactors()
            ):
                raise ValueError("outside flat fixture scope")
    out = copy.deepcopy(damaged)
    clean = analyze(reference, declared)
    current = analyze(out)

    def markers(r):
        return Counter(
            (
                p["strip"],
                p["terminal"],
                p.get("marker", {}).get("x"),
                p.get("marker", {}).get("y"),
                p.get("marker", {}).get("r"),
            )
            for p in r["ports"]
        )

    if clean["diagnosis"]["status"] != "declared_pairs_match" or markers(
        clean
    ) != markers(current):
        raise ValueError("inconsistent terminal baseline")
    expected = _links(reference, clean, sheet_map)
    observed = _links(out, current, sheet_map)
    pages = page_links(expected, observed)
    if pages["status"] == "review":
        raise ValueError("unresolved page links")
    for item in pages["replace"]:
        edge = item["expected"]
        source = observed.get(edge) or observed.get(edge[::-1])
        target = expected.get(item["target"]) or expected.get(item["target"][::-1])
        source.dxf.text = target.dxf.text
    original_lines = primitives(reference)[1]
    current_lines = primitives(out)[1]
    plan = reconcile(current["ports"], original_lines, current_lines, declared)
    if plan["status"] != "simulated" and Counter(map(tuple, original_lines)) != Counter(
        map(tuple, current_lines)
    ):
        raise ValueError("unresolved jumper change")
    for cmd in plan["edits"] + plan["remove"]:
        line = out.entitydb[cmd["handle"]]
        if (
            line.dxftype() != "LINE"
            or [list(line.dxf.start), list(line.dxf.end)] != cmd["expected"]
        ):
            raise ValueError("stale line")
        if "endpoint" in cmd:
            key, value = next(iter(cmd["endpoint"].items()))
            setattr(line.dxf, key, value)
        else:
            out.modelspace().delete_entity(line)
    verified = analyze(out, declared)
    if (
        verified["nets"] != clean["nets"]
        or verified["diagnosis"]["status"] != "declared_pairs_match"
        or signature(out) != signature(reference)
        or _links(out, verified, sheet_map).keys() != expected.keys()
    ):
        raise ValueError("complete fixture model differs")
    return out, dict(
        line_edits=len(plan["edits"]),
        removed_bridges=len(plan["remove"]),
        page_edits=len(pages["replace"]),
        write_authorized=False,
        signoff_verified=False,
    )


def plan_model_repair(reference, damaged, declared):
    """Dry-run endpoint-only corrections against a trusted same-lineage model.

    No creation/deletion, paper-space edits or handle-based tie breaking.
    The caller binds the plan to a checked DWG digest before native execution.
    """
    from terminal_acceptance import _geometry
    from terminal_observation import links

    before = analyze(reference, declared)
    after = analyze(damaged, declared)
    if before["ports"] != after["ports"] or before["edges"] != after["edges"]:
        raise ValueError("terminal inventory changed")
    baseline = primitives(reference)[1]
    current = primitives(damaged)[1]
    plan = reconcile(before["ports"], baseline, current, declared)
    if plan["status"] != "simulated" or plan["remove"] or not plan["edits"]:
        raise ValueError("no unique endpoint-only repair")
    simulated = copy.deepcopy(damaged)
    for cmd in plan["edits"]:
        ent = simulated.entitydb[cmd["handle"]]
        if (
            ent.dxftype() != "LINE"
            or simulated.layers.get(ent.dxf.layer).is_locked()
            or ent.xdata
            or ent.has_extension_dict
            or [list(ent.dxf.start), list(ent.dxf.end)] != cmd["expected"]
        ):
            raise ValueError("stale or protected target")
        attr, point = next(iter(cmd["endpoint"].items()))
        setattr(ent.dxf, attr, point)
    result = analyze(simulated, declared)
    if (
        result["diagnosis"]["status"] != "declared_pairs_match"
        or before["nets"] != result["nets"]
        or not _geometry(reference, simulated)[0]
        or links(before["ports"], baseline)
        != links(result["ports"], primitives(simulated)[1])
    ):
        raise ValueError("simulation differs from original model")
    return plan
