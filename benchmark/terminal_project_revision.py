"""Read-only version comparison of two independently pinned four-file projects.

The source register and drawing roles are supplied by the caller. Evidence of
the same state across two versions cannot establish design intent or sign-off.
"""

from collections import Counter, defaultdict
from math import isfinite
from unicodedata import normalize

from terminal_cable_review import _specifications
from terminal_cores import observe
from terminal_project import _load_docs, _recheck, _reconstruct
from terminal_strip import analyze, norm

ROLES = ("schedule", "wiring", "layout", "catalog")


def _inventory(inputs):
    if set(inputs) != set(ROLES):
        raise ValueError("expected four project roles")
    paths, pins = {}, {}
    for role, (path, digest) in inputs.items():
        paths[role], pins[role] = path, digest
    return paths, pins


def _ends(docs):
    """Count explicit ends only. A role is a source, not a sheet identifier."""
    facts = Counter()
    rejected = Counter()
    wires = defaultdict(list)
    aliases = defaultdict(set)
    for role, doc in docs.items():
        ends, bad = observe(doc)
        if bad:
            rejected[role] = bad
        for end in ends:
            wire = end["wire"]
            port = (role, *end["port"])
            facts[(*wire, *port)] += 1
            wires[wire].append(port)
            for key in (wire[:1], wire, port):
                aliases[tuple(normalize("NFKC", s).casefold() for s in key)].add(key)
    ambiguous = {k for group in aliases.values() if len(group) > 1 for k in group}
    unresolved = [
        wire
        for wire, ports in wires.items()
        if len(ports) != 2
        or len({p[0] for p in ports}) != 2
        or any(key in ambiguous for key in [wire[:1], wire, *ports])
    ]
    return facts, dict(rejected=dict(rejected), unresolved=sorted(unresolved))


def _placements(docs, graph):
    """Bind matched tags to their coordinates and title checks to directory rows."""
    tags, rows = Counter(), Counter()
    for cable in graph["cables"]:
        source = cable["evidence"]
        for role in ("wiring", "layout"):
            entity = docs[role].entitydb[source[role][0]]
            point = entity.get_placement()[1]
            if norm(entity.plain_text()) != source["code"] or not all(
                map(isfinite, point)
            ):
                raise ValueError("inconsistent cable placement")
            tags[role, source["code"], point.x, point.y] += 1
    for role, record in graph["title_review"]["catalog"]["files"].items():
        for check in record["checks"]:
            if check["directory"]:
                number = docs["catalog"].entitydb[check["directory"][0]]
                rows[
                    role,
                    norm(number.plain_text()),
                    check["count"],
                    check["title_matches"],
                ] += 1
    return dict(cable_placements=tags, directory_rows=rows)


def _contacts(graph):
    links = graph["continuity"]["links"]
    names = {h["line"]: tuple(sorted(h["pair"])) for h in links}
    if len(names) != len(links):
        raise ValueError("repeated contact evidence")
    strict, pending = Counter(), Counter()
    for h in links:
        edge = names[h["line"]]
        if h["review"]:
            pending[(edge, h["review"], bool(h["intersections"]))] += 1
        else:
            strict[edge] += 1
    states, cables, pins = Counter(), Counter(), Counter()
    for term in graph["contact_review"]["terminals"]:
        origin = tuple(term["local"])
        states[origin, term["status"]] += 1
        for key, target in (("cables", cables), ("pins", pins)):
            for item in term.get(key, []):
                # Compare every minimal condition by named pair. LINE handles
                # can be reassigned in the next file, even on an unchanged path.
                dest = (item["code"],) if key == "cables" else tuple(item["remote"])
                for condition in item["requires"]:
                    target[
                        origin, dest, tuple(sorted(names[h] for h in condition))
                    ] += 1
    return dict(
        strict_contacts=strict,
        pending_contacts=pending,
        unresolved_ports=states,
        reachable_cables=cables,
        reachable_pins=pins,
    )


def _snapshot(paths, pins, count):
    docs = _load_docs(paths, pins, count)
    wiring = analyze(docs["wiring"])
    graph = _reconstruct(docs, pins, wiring, count)
    cores, issues = _ends(docs)
    specs, unparsed = Counter(), Counter()
    all_specs = _specifications(docs["schedule"], include_unparsed=True)
    schedules = {
        c["evidence"]["code"]: c["evidence"]["schedule"] for c in graph["cables"]
    }
    for item in graph["cable_review"]["comparisons"]:
        spec = item["spec"]
        if spec:
            cell = docs["schedule"].entitydb[spec["cell"]]
            specs[item["code"], spec["factor"], cell.plain_text()] += 1
        elif item["code"] in all_specs:
            candidate = all_specs[item["code"]]
            if (
                candidate["factor"] is None
                and candidate["schedule"] == schedules[item["code"]]
            ):
                cell = docs["schedule"].entitydb[candidate["cell"]]
                unparsed[item["code"], cell.plain_text()] += 1
    facts = dict(
        terminals=Counter(
            (p["strip"], p["terminal"], tuple(sorted(p["issues"])))
            for p in wiring["ports"]
        ),
        direct_pins=Counter(
            (tuple(e["local"]), tuple(e["remote"])) for e in wiring["edges"]
        ),
        local_nets=Counter(
            tuple(sorted(map(tuple, net))) for net in graph["local_nets"]
        ),
        cable_ends=Counter(
            (c["evidence"]["code"], *c["ends"]) for c in graph["cables"]
        ),
        terminal_groups=Counter(
            (c["evidence"]["code"], tuple(t["local"]))
            for c in graph["cables"]
            for t in c["terminals"]
        ),
        specifications=specs,
        unparsed_specifications=unparsed,
        explicit_core_ends=cores,
        **_placements(docs, graph),
        **_contacts(graph),
    )
    return graph, facts, issues


def _compare(before, after):
    a, old, prior = before
    b, new, current = after
    sections = sorted(
        k for k in a.keys() | b.keys() if k != "sources" and a.get(k) != b.get(k)
    )
    deltas = {}
    for key, left in old.items():
        right = new[key]
        deltas[key] = dict(
            counts=[left.total(), right.total()],
            lost=sorted((left - right).elements()),
            gained=sorted((right - left).elements()),
        )
    changes = sorted(k for k, v in deltas.items() if v["lost"] or v["gained"])
    ends = deltas["explicit_core_ends"]
    if "explicit_core_ends" in changes or prior != current:
        core_state = "changed"
    elif current["rejected"] or current["unresolved"]:
        core_state = "review"
    elif not any(ends["counts"]):
        core_state = "unobserved"
    else:
        core_state = "observations_equal"
    if changes or sections or core_state == "changed":
        status = "different"
    elif (
        core_state == "review"
        or not a["title_review"]["catalog"]["titles_match"]
        or not all(
            old[k]
            for k in ("terminals", "direct_pins", "cable_ends", "terminal_groups")
        )
    ):
        status = "insufficient"
    else:
        status = "observations_equal"
    return dict(
        status=status,
        sources=[a["sources"], b["sources"]],
        changed_sources=[k for k in ROLES if a["sources"][k] != b["sources"][k]],
        changed_sections=sections,
        changed_facts=changes,
        facts=deltas,
        core_observations=core_state,
        core_issues=[prior, current],
        core_connectivity_verified=False,
        engineering_verified=False,
        signoff_verified=False,
        write_authorized=False,
    )


def compare(reference, candidate, *, expected_model_sheets):
    """Compare two mappings role -> (DXF path, digest) from the same lineage.

    Raw reconstruction sections retain all local evidence, including changed
    handles. Fact deltas use named endpoints and preserve multiplicity. Never
    accept a user-supplied graph in place of re-reading the pinned drawings.
    """
    if type(expected_model_sheets) is not int or expected_model_sheets < 1:
        raise ValueError("expected positive wiring frame count")
    inputs = [_inventory(v) for v in (reference, candidate)]
    roles = {}
    for _, pins in inputs:
        for role, digest in pins.items():
            if roles.setdefault(digest, role) != role:
                raise ValueError("file reused across roles")
    result = _compare(
        *(_snapshot(paths, pins, expected_model_sheets) for paths, pins in inputs)
    )
    for paths, pins in inputs:
        _recheck(paths, pins)
    return result
