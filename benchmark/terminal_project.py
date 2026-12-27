"""Rebuild a cable graph from three pinned DXFs and an optional drawing index."""

from collections import Counter, defaultdict
from hashlib import sha256

import cable_schedule
import ezdxf
from terminal_observation import trace_unlabelled
from terminal_strip import analyze, bundle_evidence, correspondence, norm, primitives


def _components(edges):
    neighbors = defaultdict(set)
    for e in edges:
        a, b = e["ends"]
        neighbors[a].add(b)
        neighbors[b].add(a)
    result = []
    for node in sorted(neighbors):
        if node not in neighbors:
            continue
        pending = {node}
        group = set()
        while pending:
            current = pending.pop()
            group.add(current)
            pending.update(neighbors.pop(current) - group)
        result.append(sorted(group))
    return result


def _graph(rows, matches, bundles, nets):
    """Exact schedule names denote label nodes, never unique physical devices."""
    counts = Counter(norm(c) for r in rows for c in r["fields"]["code"])
    register = {norm(r["values"]["code"]): r for r in rows if not r["issues"]}
    tags = Counter(m["code"] for m in matches)
    locals_seen = Counter(tuple(t["local"]) for t in bundles)
    groups = defaultdict(list)
    for t in bundles:
        if t["level"] == "cross_drawing" and locals_seen[tuple(t["local"])] == 1:
            groups[t["code"]].append(t)
    indexed = {
        tuple(n[1:]): i for i, net in enumerate(nets) for n in net if n[0] == "strip"
    }
    edges = []
    for m in matches:
        key = m["code"]
        row = register.get(key)
        if (
            not row
            or counts[key] != 1
            or tags[key] != 1
            or row["handles"] != m["schedule"]
        ):
            continue
        ends = [norm(row["values"][k]) for k in ("start", "end")]
        if not all(ends) or ends[0] == ends[1]:
            continue
        ports = []
        for t in groups[key]:
            if (
                t["schedule"] == m["schedule"]
                and t["layout"] == m["layout"]
                and t["evidence"][-1] == m["wiring"][0]
            ):
                ports.append(
                    dict(
                        local=t["local"],
                        path=t["evidence"],
                        net=indexed.get(tuple(t["local"])),
                        pin=t.get("pin"),
                    )
                )
        edges.append(dict(ends=ends, evidence=m, terminals=ports))
    return dict(
        cables=edges,
        label_components=_components(edges),
        local_nets=nets,
        unmatched_codes=sorted(counts.keys() - {e["evidence"]["code"] for e in edges}),
        core_links=[],
        signoff_verified=False,
        write_authorized=False,
    )


def _band_review(rows, wiring, layout, owners, paths, ambiguous, cables):
    """Keep local bundle paths visible even when a project join is impossible."""
    schedule = defaultdict(list)
    for row in rows:
        for value, handle in zip(
            row["fields"]["code"], row["handles"]["code"], strict=True
        ):
            schedule[norm(value)].append(handle)
    labels = defaultdict(list)
    for _, _, value, h, _, _ in layout:
        labels[value].append(h)
    tags = defaultdict(list)
    for _, _, value, h, _, _ in wiring:
        tags[value].append(h)
    joined = {
        (e["evidence"]["code"], tuple(t["local"]), tuple(t["path"]))
        for e in cables
        for t in e["terminals"]
    }
    evidence = []
    for item in [*paths, *ambiguous]:
        code = item["code"]
        alternatives = item["paths"] if "paths" in item else [item["evidence"]]
        pages = {owners.get(h) for path in alternatives for h in path}
        if len(pages) != 1 or None in pages:
            continue
        linked = (
            len(alternatives) == 1
            and (code, tuple(item["local"]), tuple(alternatives[0])) in joined
        )
        evidence.append(
            dict(
                local=item["local"],
                sheet=next(iter(pages)),
                paths=alternatives,
                code=code,
                schedule_cells=schedule[code],
                layout_labels=labels[code],
                wiring_labels=tags[code],
                in_project_graph=linked,
                connection_state="unknown",
            )
        )
    return dict(candidates=evidence, signoff_verified=False, write_authorized=False)


def reconstruct(paths, expected, *, expected_model_sheets=None):
    """Use caller-pinned source hashes. All handles and local nets are file-local."""
    docs = _load_docs(paths, expected, expected_model_sheets)
    return _reconstruct(docs, expected, analyze(docs["wiring"]), expected_model_sheets)


def _load_docs(paths, expected, expected_model_sheets):
    roles = {"schedule", "wiring", "layout"}
    if "catalog" in paths:
        if expected_model_sheets is None:
            raise ValueError("catalog requires an expected wiring sheet count")
        roles.add("catalog")
    if (
        set(paths) != roles
        or set(expected) != roles
        or len(set(expected.values())) != len(roles)
    ):
        raise ValueError("distinct project files required for every role")
    docs = {}
    for role, path in paths.items():
        if path.is_symlink() or path.suffix.lower() != ".dxf" or not path.is_file():
            raise ValueError("expected regular project DXF")
        if sha256(path.read_bytes()).hexdigest() != expected[role]:
            raise ValueError("source digest mismatch")
        docs[role] = ezdxf.readfile(path)
    _recheck(paths, expected)
    return docs


def _recheck(paths, expected):
    if any(
        path.is_symlink()
        or not path.is_file()
        or sha256(path.read_bytes()).hexdigest() != expected[k]
        for k, path in paths.items()
    ):
        raise ValueError("source changed during read")


def _reconstruct(docs, expected, report, expected_model_sheets):
    rows = [
        r for t in cable_schedule.inspect(docs["schedule"])["tables"] for r in t["rows"]
    ]
    wiring = docs["wiring"]
    layout_words = primitives(docs["layout"])[0]
    matches = correspondence(rows, primitives(wiring)[0], layout_words)
    bundles = bundle_evidence(
        wiring, report["ports"], rows, matches, pin_edges=report["edges"]
    )
    extra = {}
    if expected_model_sheets is not None:
        from terminal_cable_review import review
        from terminal_channels import channel_context
        from terminal_frame import inspect_model_sheets
        from terminal_grid import single_band_ports
        from terminal_numeric import numeric_review
        from terminal_titles import project_titles

        layout = inspect_model_sheets(wiring, expected_model_sheets)
        if len(layout["frames"]) != expected_model_sheets or layout["issues"].get(
            "overlap"
        ):
            raise ValueError("missing or overlapping wiring frames")
        extra["channel_context"] = channel_context(wiring, report, layout, bundles)
        owners = layout["owners"]
        words, lines, circles = primitives(wiring)
        ports = single_band_ports(report, words, lines, owners)
        pages = {p["number"]: p["sheet"] for p in ports}

        def on_sheet(path):
            return all(owners.get(h) == pages[path[0]] for h in path)

        reviews = []
        # None of these cells has a resolved device pin. Never feed the
        # adjacent strings into the jumper graph as electrical references.
        unbound = [dict(p, issues=["unlabelled"]) for p in ports]
        supplemental = bundle_evidence(
            wiring, unbound, rows, matches, bar_reviews=reviews
        )
        bundles.extend(t for t in supplemental if on_sheet(t["evidence"]))
        extra["single_band"] = dict(
            ports=ports,
            numeric_review=numeric_review(
                ports,
                owners,
                words,
                lines,
                circles,
                {p["strip"] for p in report["ports"]},
            ),
        )
    graph = _graph(rows, matches, bundles, report["nets"])
    if expected_model_sheets is not None:
        extra["title_review"] = project_titles(docs, layout, cables=graph["cables"])
        tags = {
            c["evidence"]["code"]: c["evidence"]["wiring"][0] for c in graph["cables"]
        }
        extra["single_band"]["coincident_bars"] = [
            v
            for v in reviews
            if all(on_sheet(p) and p[-1] == tags.get(v["code"]) for p in v["paths"])
        ]
        extra["cable_review"] = review(
            docs["schedule"],
            graph["cables"],
            bundles,
            layout["owners"],
            extra["channel_context"]["strip_numbers"],
            intervals=extra["channel_context"]["intervals"],
        )
    continuity = trace_unlabelled(report, primitives(wiring)[1], bundles)
    if "catalog" in docs:
        from terminal_endpoints import review_endpoints
        from terminal_grid import coincident_rules
        from terminal_identity import page_identity
        from terminal_reachability import review_reachability
        from terminal_repeated import review_repeated

        extra["page_identity"] = page_identity(
            wiring,
            layout,
            extra["title_review"]["catalog"],
            report,
            extra["single_band"],
            continuity,
            words,
            lines=lines,
        )
        # Never add the unnumbered strip to numeric pin matching or the graph.
        standalone = extra["page_identity"]["standalone_ports"]
        bare_paths = (
            bundle_evidence(
                wiring,
                [dict(p, issues=["unlabelled"]) for p in standalone],
                rows,
                matches,
                bar_reviews=reviews,
            )
            if standalone
            else []
        )
        extra["band_review"] = _band_review(
            rows,
            words,
            layout_words,
            owners,
            supplemental + bare_paths,
            reviews,
            graph["cables"],
        )
        copies = coincident_rules(lines)
        duplicates = {
            tuple(copies[h]) for p in ports for h in p["edges"] if h in copies
        }
        duplicates.update(
            tuple(group)
            for p in standalone
            for group in p["edge_options"]
            if len(group) > 1
        )
        extra["band_review"]["coincident_rules"] = [
            list(group) for group in sorted(duplicates)
        ]
        extra["repeated_review"] = review_repeated(
            docs,
            rows,
            words,
            lines,
            layout_words,
            owners,
            extra["page_identity"],
            report["ports"] + ports + standalone,
            bundles,
        )
        extra["endpoint_review"] = review_endpoints(
            rows, graph["cables"], words, owners
        )
        extra["contact_review"] = review_reachability(
            continuity, report["ports"], owners, bundles
        )
    return dict(
        sources=dict(expected),
        **extra,
        continuity=continuity,
        **graph,
    )
