"""Read-only terminal evidence for one exact engineering snapshot.

The status describes the local lead diagnosis only. A table, a reciprocal
reference or a row of holes does not establish a physical connection.
"""

from collections import Counter

from .terminal_bank_routes import bank_routes
from .terminal_banks import inspect_banks
from .terminal_blind import MAX_CANDIDATES, diagnose_banks
from .terminal_contacts import coincident_markers
from .terminal_details import inspect_details
from .terminal_device_contacts import wire_contacts
from .terminal_device_wires import check_device_evidence
from .terminal_geometry import editable_line, norm, primitives
from .terminal_grid_axes import separate_grid_axes
from .terminal_group_ports import grouped_terminal_ends
from .terminal_group_steps import FAR_KINDS
from .terminal_group_symbols import group_symbol_pairs
from .terminal_stems import multi_stem_paths


def _questions(doc, banks, diagnosis, routes, details):
    yield from diagnosis["excluded"]
    if diagnosis["status"] == "ambiguous":
        yield dict(reason="competing_assignments")
    if diagnosis["status"] == "blocked":
        if len(diagnosis["proposals"]) > MAX_CANDIDATES:
            yield dict(reason="candidate_limit_exceeded")
        for entry in diagnosis["proposals"]:
            line = entry["edit"]["handle"]
            if not editable_line(doc, line):
                yield dict(reason="protected_line", line=line)
    proposed = {p["marker"] for p in diagnosis["proposals"]}
    for row in banks["rows"]:
        for contact in row["contacts"]:
            for marker, stems in zip(contact["circles"], contact["stems"], strict=True):
                if len(stems) > 1:
                    yield dict(reason="multiple_stems", marker=marker)
                elif not stems and marker not in proposed:
                    yield dict(reason="no_observed_stem", marker=marker)
    for key in details["unresolved"]:
        yield dict(reason="missing_or_ambiguous_detail", label=key)
    if routes["rejected_positions"]:
        yield dict(reason="duplicate_addresses", count=routes["rejected_positions"])
    for ref in routes["references"]:
        if ref["status"] != "reciprocal":
            yield dict(reason="reference_" + ref["status"], label=ref["text"])
    for pin in routes["pin_claims"]:
        if pin["status"] != "pin_agrees":
            yield dict(reason=pin["status"], label=pin["text"])
        elif pin["occurrences"] > 1:
            yield dict(reason="duplicate_pin", label=pin["text"])
    if not (banks["rows"] or details["tables"] or details["ground_bars"] or details["unresolved"]):
        yield dict(reason="no_supported_terminal_evidence")


def _observe(doc, source_path=None, dxf_sha256=None):
    # Incomplete single rows can inform lead diagnosis. Annotation routes use
    # only paired rows, so they can share this scan without relaxing their rules.
    _, lines, circles = primitives(doc)
    banks = inspect_banks(doc, lines, circles, norm, incomplete=True)
    diagnosis = diagnose_banks(doc, lines, circles, banks)
    axes = separate_grid_axes(doc, banks, diagnosis, lines, circles)
    duplicates = coincident_markers(doc, banks, circles)
    contacts = []
    stems = multi_stem_paths(doc, banks, lines, circles, contacts=contacts)
    routes = bank_routes(doc, circles, banks)
    details = inspect_details(doc)
    questions = list(_questions(doc, banks, diagnosis, routes, details))
    links, verified_source = check_device_evidence(doc, lines, stems, source_path, dxf_sha256)
    linked_contacts = wire_contacts(doc, links, source_path, dxf_sha256)
    repeats = []
    point_conflicts = []
    grouped, missing_group = grouped_terminal_ends(
        doc, source_path, dxf_sha256, repeats=repeats, conflicts=point_conflicts
    )
    if links or not verified_source or grouped or missing_group:
        questions = [q for q in questions if q["reason"] != "no_supported_terminal_evidence"]
    if not verified_source:
        # Keep a blocker even when independent geometric candidates exist.
        questions.append(dict(reason="device_evidence_unverified"))
    elif links:
        questions.append(dict(reason="device_wire_review", count=len(links)))
    if missing_group:
        questions.append(dict(reason="group_terminal_unverified"))
    elif grouped:
        questions.append(dict(reason="group_terminal_review", count=len(grouped)))
    questions.extend(
        dict(reason="coincident_marker", marker=pair["marker"], other=pair["other"])
        for pair in duplicates
    )
    candidates = []
    for item in diagnosis["proposals"]:
        # Allowlist evidence. Never export a proposed geometry or an edit plan.
        candidates.append(
            dict(
                fault=item["fault"],
                marker=item["marker"],
                line=item["edit"]["handle"],
                side=next(iter(item["edit"]["endpoint"])),
                support=item["support"],
                reflected=item.get("reflected", False),
                aligned=item.get("aligned", []),
            )
        )
    evidence = dict(
        status=diagnosis["status"],
        rows=banks["rows"],
        grid_axes=axes,
        multi_stem_paths=stems,
        coincident_markers=duplicates,
        stem_contacts=contacts,
        **({"device_wire_links": links} if links else {}),
        **({"device_wire_contacts": linked_contacts} if linked_contacts else {}),
        **({"grouped_terminal_ends": grouped} if grouped else {}),
        **({"group_text_repeats": repeats} if repeats else {}),
        **({"group_point_conflicts": point_conflicts} if point_conflicts else {}),
        shared_transverse=banks["shared_transverse"],
        tables=details["tables"],
        ground_bars=details["ground_bars"],
        annotation_paths=routes.pop("annotation_paths"),
        routes=routes,
        candidates=candidates,
        unresolved=questions,
    )
    frames = []
    symbols, missing_symbols = group_symbol_pairs(
        doc, source_path, dxf_sha256, evidence, frames=frames
    )
    if symbols or missing_symbols:
        questions[:] = [q for q in questions if q["reason"] != "no_supported_terminal_evidence"]
        if symbols:
            evidence["group_symbol_pairs"] = symbols
            questions.append(dict(reason="group_symbol_review", count=len(symbols)))
        else:
            questions.append(dict(reason="group_symbol_unverified"))
    if frames:
        evidence["group_frame_contacts"] = frames
        questions.append(dict(reason="group_frame_review", count=len(frames)))
    return evidence


def multi_stem_followup(report):
    """Local review tasks for withheld paths. Count paths, never infer a device count."""
    observations = report["multi_stem_paths"]
    links = report.get("device_wire_links", [])
    contacts = report.get("device_wire_contacts", [])
    grouped = report.get("grouped_terminal_ends", [])
    symbols = report.get("group_symbol_pairs", [])
    frames = report.get("group_frame_contacts", [])
    outer = [s["outer_junction"] for f in frames for s in f["symbols"] if "outer_junction" in s]
    north_labels = sum("label_group" in x["north"] for x in outer)
    side_paths = [
        path
        for x in outer
        if (path := x["north"].get("label_group", {}).get("upper", {}).get("side_path"))
    ]
    repeats = report.get("group_text_repeats", [])
    point_conflicts = report.get("group_point_conflicts", [])
    traces = [row["other_trace"] for row in point_conflicts if "other_trace" in row]
    branches = [t["separate_branch"] for t in traces if "separate_branch" in t]
    crossings = [
        row for branch in branches for row in branch.get("secondary", {}).get("crossings", [])
    ]
    forward_stops = [
        stop
        for branch in branches
        for stop in branch.get("secondary", {}).get("forward", {}).get("stops", [])
    ]
    adjacent = sum(item.get("adjacent_coordinate") is True for item in grouped)
    steps = [item["continuation"] for item in grouped if "continuation" in item]
    far = Counter(step["far_end"]["kind"] for step in steps if "far_end" in step)
    fills = sum("round_fill" in step.get("far_end", {}) for step in steps)
    spans = [
        step["far_end"]["profile_span"]
        for step in steps
        if "profile_span" in step.get("far_end", {})
    ]
    nearby = [
        step["far_end"]["nearby_text"] for step in steps if "nearby_text" in step.get("far_end", {})
    ]
    anchors = Counter(hit["text"].upper() for hit in nearby)
    text_interiors = sum("interior_line" in step.get("far_end", {}) for step in steps)
    lead_texts = [
        step["far_end"]["lead_text"] for step in steps if "lead_text" in step.get("far_end", {})
    ]
    adjacent_steps = sum(step.get("adjacent_coordinate") is True for step in steps)
    interior = sum(contact["other_side"] == "interior" for contact in contacts)
    unverified = any(
        q["reason"] == "device_evidence_unverified" for q in report.get("unresolved", ())
    )
    missing_group = any(
        q["reason"] == "group_terminal_unverified" for q in report.get("unresolved", ())
    )
    missing_symbols = any(
        q["reason"] == "group_symbol_unverified" for q in report.get("unresolved", ())
    )
    # Shared INSERT references and repeated text have different denominators.
    targets = Counter(item["wire_insert"].upper() for item in links)
    shared = [count for count in targets.values() if count > 1]
    repeated = sum(item["wire_occurrences"] > 1 for item in links)
    if not (
        observations
        or links
        or unverified
        or grouped
        or missing_group
        or symbols
        or missing_symbols
        or frames
    ):
        return None
    paths = [path for item in observations for path in item["paths"]]
    pairs = [item["lateral_pair"] for item in observations if "lateral_pair" in item]
    stopped = sum(path["stop"] != "end" for path in paths)
    hints = sum(bool(path["device_clues"]) for path in paths)
    incomplete = sum(bool(path.get("device_scan_incomplete")) for path in paths)
    conflicts = sum(pair["line_context"]["status"] == "review" for pair in pairs)
    overlays = sum("tapered_overlay" in hit for hit in report.get("stem_contacts", ()))
    tasks = ["check_device_source"] if unverified or missing_group or missing_symbols else []
    if stopped or conflicts:
        tasks.append("inspect_lead_contacts")
    if pairs:
        tasks.append("compare_symbol_legend")
    if hints or incomplete or links or grouped or symbols or frames:
        tasks.append("check_device_register")
    if grouped:
        tasks.append("check_group_terminals")
    if steps:
        tasks.append("check_group_leads")
    if far:
        tasks.append("check_group_far_ends")
    if fills:
        tasks.append("compare_group_fill_legend")
    if spans:
        tasks.append("check_group_profile_spans")
    if nearby:
        tasks.append("check_group_text_anchors")
    if text_interiors or lead_texts:
        tasks.append("check_group_text_context")
    if repeats:
        tasks.append("compare_group_text_repeats")
    if point_conflicts:
        tasks.append("check_group_point_conflicts")
    if traces:
        tasks.append("check_group_trace_gaps")
    if branches:
        tasks.append("check_group_branch_legend")
    if crossings:
        tasks.append("check_group_crossing_symbols")
    if forward_stops:
        tasks.append("compare_group_forward_fills")
    if symbols:
        tasks.append("check_group_symbol_pairs")
    if frames:
        tasks.append("check_group_frame_contacts")
    if outer:
        tasks.append("check_frame_outer_junctions")
    if north_labels:
        tasks.append("check_frame_north_labels")
    if side_paths:
        tasks.append("check_frame_side_paths")
    if contacts:
        tasks.append("check_wire_contacts")
    if shared:
        tasks.append("trace_shared_wire_references")
    if repeated:
        tasks.append("compare_wire_labels")
    tasks.extend(["verify_endpoints_and_cores", "repeat_diagnosis"])
    return dict(
        status="needs_evidence",
        markers=len(observations),
        paths=len(paths),
        stopped_paths=stopped,
        paths_with_device_clues=hints,
        incomplete_device_scans=incomplete,
        lateral_pairs=len(pairs),
        lateral_lines=sum(len(path["lines"]) for pair in pairs for path in pair["paths"]),
        pairs_for_review=conflicts,
        **({"device_evidence_unverified": True} if unverified else {}),
        **({"group_terminal_unverified": True} if missing_group else {}),
        **({"group_symbol_unverified": True} if missing_symbols else {}),
        **({"group_symbol_pairs": len(symbols)} if symbols else {}),
        **(
            dict(
                group_frame_contacts=len(frames),
                group_frame_symbols=sum(len(f["symbols"]) for f in frames),
            )
            if frames
            else {}
        ),
        **(
            dict(
                group_frame_outer_junctions=len(outer),
                group_frame_outer_steps=sum(len(x["steps"]) for x in outer),
                group_frame_outer_reused=sum("symbol_point" in x["north"] for x in outer),
            )
            if outer
            else {}
        ),
        **({"group_frame_north_labels": north_labels} if north_labels else {}),
        **(
            dict(
                group_frame_side_paths=len(side_paths),
                group_frame_side_steps=sum(
                    len(leg["steps"]) for path in side_paths for leg in path["legs"]
                ),
                group_frame_side_arms=sum(2 * len(path["legs"]) for path in side_paths),
            )
            if side_paths
            else {}
        ),
        **({"adjacent_group_ends": adjacent} if adjacent else {}),
        **({"adjacent_group_steps": adjacent_steps} if adjacent_steps else {}),
        **({"group_far_ends": {k: far[k] for k in FAR_KINDS}} if far else {}),
        **({"group_round_fills": fills} if fills else {}),
        **({"group_text_interiors": text_interiors} if text_interiors else {}),
        **({"group_point_conflicts": len(point_conflicts)} if point_conflicts else {}),
        **(
            dict(
                group_forward_stops=len(forward_stops),
                group_forward_fills=sum(s["same_fill_observed"] for s in forward_stops),
                group_forward_three_arms=sum(len(s["other_arms"]) == 2 for s in forward_stops),
            )
            if forward_stops
            else {}
        ),
        **(
            dict(
                group_secondary_crossings=len(crossings),
                group_secondary_lines=sum(len(c["lines"]) for c in crossings),
            )
            if crossings
            else {}
        ),
        **(
            dict(
                group_separate_branches=len(branches),
                group_separate_lines=sum(len(b["lines"]) + 1 for b in branches),
            )
            if branches
            else {}
        ),
        **(
            dict(
                group_conflict_traces=len(traces),
                group_conflict_spans=sum(len(t["spans"]) for t in traces),
            )
            if traces
            else {}
        ),
        **(
            dict(
                group_text_repeats=len(repeats),
                group_additional_lead_texts=sum(len(row["additional"]) for row in repeats),
                group_unmatched_texts=sum(len(row["unmatched"]) for row in repeats),
            )
            if repeats
            else {}
        ),
        **(
            dict(
                group_lead_text_ends=len(lead_texts),
                group_repeated_lead_text_ends=sum(
                    hit["literal_occurrences"] > 1 for hit in lead_texts
                ),
            )
            if lead_texts
            else {}
        ),
        **(
            dict(
                group_text_ends=len(nearby),
                group_text_anchors=len(anchors),
                group_repeated_text_ends=sum(hit["literal_occurrences"] > 1 for hit in nearby),
                group_shared_text_ends=sum(n for n in anchors.values() if n > 1),
            )
            if nearby
            else {}
        ),
        **(
            dict(
                group_profile_spans=len(spans),
                group_transverse_spans=sum(span["transverse_arms"] == 2 for span in spans),
            )
            if spans
            else {}
        ),
        **(
            dict(
                group_line_steps=len(steps),
                group_line_elbows=sum(step["turn"] == "elbow" for step in steps),
            )
            if steps
            else {}
        ),
        **(
            dict(
                grouped_terminal_ends=len(grouped),
                terminal_device_groups=len({item["group"] for item in grouped}),
            )
            if grouped
            else {}
        ),
        **({"tapered_overlays": overlays} if overlays else {}),
        **(
            dict(
                device_wire_contacts=len(contacts),
                wire_interior_contacts=interior,
                wire_endpoint_contacts=len(contacts) - interior,
            )
            if contacts
            else {}
        ),
        **(
            dict(
                device_wire_links=len(links),
                repeated_wire_labels=repeated,
                shared_wire_targets=len(shared),
                shared_wire_links=sum(shared),
            )
            if links
            else {}
        ),
        tasks=tasks,
        review_only=True,
        electrical_verified=False,
        device_identity_verified=False,
        write_authorized=False,
    )


def review(doc, source_sha256, dxf_sha256, *, index_only=False, source_path=None):
    if index_only:
        evidence = dict(
            status="unavailable",
            rows=[],
            grid_axes=[],
            multi_stem_paths=[],
            coincident_markers=[],
            stem_contacts=[],
            shared_transverse=[],
            tables=[],
            ground_bars=[],
            annotation_paths=[],
            routes=None,
            candidates=[],
            unresolved=[dict(reason="index_only_fallback")],
        )
    else:
        evidence = _observe(doc, source_path, dxf_sha256)
    summary = dict(
        status=evidence["status"],
        rows=len(evidence["rows"]),
        contacts=sum(len(row["contacts"]) for row in evidence["rows"]),
        schedule_entries=sum(len(table["rows"]) for table in evidence["tables"]),
        ground_bars=len(evidence["ground_bars"]),
        annotation_paths=len(evidence["annotation_paths"]),
        candidates=len(evidence["candidates"]),
        unresolved=len(evidence["unresolved"]),
        review_only=True,
        write_authorized=False,
        engineering_verified=False,
    )
    return dict(
        schema="cader.terminal-review.v1",
        source_sha256=source_sha256,
        dxf_sha256=dxf_sha256,
        summary=summary,
        signoff_verified=False,
        write_authorized=False,
        engineering_verified=False,
        **evidence,
    )
