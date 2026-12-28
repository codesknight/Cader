"""Read-only local continuity partitions around terminals without direct leads.

The optional register describes the whole network. A shared net can run via
other equipment and never proves a local connection. Only the separate
isolated-pair hypothesis concerns connectivity within the modelled component.
"""

import json
from collections import Counter, defaultdict
from hashlib import sha256
from unicodedata import normalize

from field_evidence import DEVICE, NETWORK, read_frozen, table
from terminal_reachability import _index, _reached, _subsets


def _networks(registers, wiring, pages):
    if registers is None:
        return {}, []
    scope = registers["scope"]
    supplied = registers["pages"]
    if (
        registers["wiring_sha256"] != wiring
        or not isinstance(scope, (list, tuple))
        or len(scope) != 3
        or not all(isinstance(x, str) and x for x in scope)
        or not supplied
        or not supplied.keys() <= pages
    ):
        raise ValueError("wrong wiring source, scope or sheet mapping")
    names = set()
    digests = set()
    result = {}
    for page, entry in supplied.items():
        sheet = entry["sheet"]
        alias = normalize("NFKC", sheet).casefold()
        if not sheet or alias in names:
            raise ValueError("ambiguous register sheet mapping")
        names.add(alias)
        records = []
        for key, fields in (("devices", DEVICE), ("network", NETWORK)):
            path, sha = entry[key]
            if sha in digests:
                raise ValueError("reused register")
            digests.add(sha)
            records.append(table(read_frozen(path, sha), fields, (*scope, sheet)))
        devices, network = records
        if devices.keys() != network.keys():
            raise ValueError("register inventories disagree")
        result[page] = network
    return result, sorted(digests)


def _partition(nodes, graph, enabled):
    todo = set(nodes)
    groups = []
    while todo:
        group = _reached(min(todo), graph, enabled)
        groups.append(tuple(sorted(group)))
        todo -= group
    return tuple(groups)


def _classes(nodes, graph, varying, network):
    """Contract strict paths and enumerate at most 2**8 contact subsets."""
    base = _partition(nodes, graph, set())
    root = {v: group[0] for group in base for v in group}
    conflicts = []
    if network is not None:
        if not nodes <= network.keys():
            raise ValueError("missing register coverage for a local component")
        for group in base:
            if len(group) > 1 and (
                network[group[0]][0] != "connected"
                or any(network[v] != network[group[0]] for v in group)
            ):
                conflicts.append(group)
    if conflicts:
        return dict(status="strict_conflict", conflicts=conflicts)

    # Every distinct optional adjacency of strict components is necessary:
    # no enabled contacts vs only that adjacency differ exactly on pairs
    # across those two components. Together the tests suffice by transitivity.
    blocked = []
    checks = {}
    for line, (a, b) in sorted(varying.items()):
        if network is not None and (
            network[a][0] != "connected" or network[a] != network[b]
        ):
            blocked.append(line)
        elif root[a] != root[b]:
            key = tuple(sorted((root[a], root[b])))
            checks.setdefault(key, []).append(line)
    pairs = sorted(checks)
    variants = defaultdict(list)
    for enabled in _subsets(sorted(varying.keys() - set(blocked))):
        variants[_partition(nodes, graph, enabled)].append(sorted(enabled))
    classes = []
    for groups, settings in sorted(variants.items()):
        component = {v: group[0] for group in groups for v in group}
        answer = [component[a] == component[b] for a, b in pairs]
        classes.append(dict(groups=groups, answers=answer, settings=settings))
    return dict(
        status="conditional",
        blocked=blocked,
        checks=[dict(pair=pair, alternatives=checks[pair]) for pair in pairs],
        classes=classes,
    )


def isolated_matches(component, answers):
    """Filter by hypothetical isolated pair observations in check order.

    None means no observation. Indexes address this component only.
    An empty list is a contradiction. A single class need not identify the
    actual LINEs, let alone cable cores or the historical origin of a LINE.
    """
    if (
        component["status"] != "conditional"
        or not isinstance(answers, (list, tuple))
        or len(answers) != len(component["checks"])
        or any(x is not None and type(x) is not bool for x in answers)
    ):
        raise ValueError("expected an isolated observation per check or None")
    return [
        i
        for i, row in enumerate(component["classes"])
        if all(
            a is None or a == b for a, b in zip(answers, row["answers"], strict=True)
        )
    ]


def _components(project):
    links = project["continuity"]["links"]
    graph, excluded = _index(links)
    terms = project["contact_review"]["terminals"]
    if any(t["status"] != "review" or not t["sheet"] for t in terms):
        raise ValueError("unresolved contact evidence")
    origins = {tuple(t["local"]): t for t in terms}
    if len(origins) != len(terms) or len({v["line"] for v in links}) != len(links):
        raise ValueError("duplicate terminal or line")
    remaining = set(origins)
    active = {v["line"] for v in links}
    while remaining:
        first = min(remaining)
        nodes = _reached(first, graph, active)
        members = sorted(remaining & nodes)
        remaining -= nodes
        page = origins[first]["sheet"]
        varying = {
            link["line"]: tuple(map(tuple, link["pair"]))
            for key in nodes
            for _, link in graph[key]
            if link["review"]
        }
        omitted = sorted({h for key in nodes for h in excluded[key]})
        if len(varying) > 8 or any(
            origins[key]["sheet"] != page
            or origins[key]["contacts"] != sorted(varying)
            or origins[key]["excluded"] != omitted
            for key in members
        ):
            raise ValueError("inconsistent page or contact component")
        yield page, members, nodes, graph, varying, omitted


def review(project, *, registers=None):
    """Consume a fresh terminal_project.reconstruct result including frame ownership."""
    wiring = project["sources"]["wiring"]
    parts = list(_components(project))
    networks, digests = _networks(registers, wiring, {p[0] for p in parts})
    components = []
    counts = Counter()
    for page, members, nodes, graph, varying, omitted in parts:
        result = (
            dict(status="excluded_contact", excluded=omitted)
            if omitted
            else _classes(nodes, graph, varying, networks.get(page))
        )
        counts[result["status"]] += len(members)
        components.append(
            dict(
                sheet=page,
                origins=members,
                register_supplied=page in networks,
                **result,
            )
        )
    return dict(
        wiring_sha256=wiring,
        sources=dict(project["sources"]),
        register_digests=digests,
        terminals=dict(counts),
        components=components,
        signoff_verified=False,
        core_connectivity_verified=False,
        engineering_verified=False,
        write_authorized=False,
    )


def review_project(paths, expected, *, expected_model_sheets, registers=None):
    """Reconstruct from pinned drawing readbacks before checking external tables."""
    from terminal_project import reconstruct

    project = reconstruct(paths, expected, expected_model_sheets=expected_model_sheets)
    return review(project, registers=registers)


def pair_template(report):
    """Make an unanswered local-pair form. A sheet handle is file-local."""
    canonical = json.dumps(
        report, sort_keys=True, allow_nan=False, separators=(",", ":")
    )
    return dict(
        scope="isolated_local_pairs_v1",
        review_sha256=sha256(canonical.encode()).hexdigest(),
        rows=[
            dict(sheet=g["sheet"], pair=[list(v) for v in q["pair"]], connected=None)
            for g in report["components"]
            for q in g.get("checks", ())
        ],
    )


def _unique(items):
    obj = dict(items)
    if len(items) != len(obj):
        raise ValueError("duplicate key in pair evidence")
    return obj


def review_pairs(report, frozen):
    """Check partial answers against a regenerated form, never attest their origin."""
    payload = json.loads(read_frozen(*frozen), object_pairs_hook=_unique)
    expected = pair_template(report)
    if not isinstance(payload, dict) or not isinstance(payload.get("rows"), list):
        raise ValueError("expected isolated pair evidence")
    answers = []
    for row in payload["rows"]:
        if not isinstance(row, dict) or "connected" not in row:
            raise ValueError("missing pair observation")
        answers.append(row["connected"])
        row["connected"] = None
    if payload != expected:
        raise ValueError("stale or mismatched isolated pair evidence")
    offset = 0
    results = []
    for i, g in enumerate(report["components"]):
        if not g.get("checks"):
            continue
        stop = offset + len(g["checks"])
        matching = isolated_matches(g, answers[offset:stop])
        results.append(
            dict(
                component=i,
                matching=matching,
                contact_assignments=sum(
                    len(g["classes"][j]["settings"]) for j in matching
                ),
            )
        )
        offset = stop
    return dict(
        observation_sha256=frozen[1],
        review_sha256=expected["review_sha256"],
        answered=sum(a is not None for a in answers),
        checks=len(answers),
        results=results,
        conflicts=[r["component"] for r in results if not r["matching"]],
        signoff_verified=False,
        core_connectivity_verified=False,
        engineering_verified=False,
        write_authorized=False,
    )
