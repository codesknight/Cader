"""One additional read-only identity check for this import's unresolved IDs.

The first completed audit supplies a bounded, in-memory list of handles, never
a command or a path. The new process compares them to its own ENAMEs before
running its own no-fix audit. Neither process imports or saves the database.
"""

import re

from . import (
    native_block_graph,
    native_entity_identity,
    native_entity_slots,
    native_model_names,
    native_reference_bands,
    native_reference_blkrefs,
    native_reference_names,
    native_reference_origin,
    native_reference_presence,
    native_reference_properties,
    native_reference_selection,
)
from .native_failure_summary import checked_digest, record


def _require(condition):
    if not condition:
        raise ValueError("inconsistent native identity check")


def _eligible(location, report):
    pair, audit = report["identity"], report["audit"]
    return (
        location.get("section") == "ENTITIES"
        and location.get("owner_kind") == "model_space"
        and location.get("entity") == "INSERT"
        and location.get("interrupted_in_survey") is False
        and pair["one_to_one"]
        and pair["tail_position_verified"]
        and 1 < pair["paired"] <= native_entity_identity.LIMIT // 2
        and audit["status"] == "confirmed"
        and audit["tail_confirmed"]
        and audit["invalid_reference_ids"] == pair["paired"]
        and audit["repaired"] == audit["erased"] == 0
    )


def _bound(probe, bound):
    report, digest = bound
    _require(checked_digest(probe / "entity-identity.json") == digest)
    _require(all(checked_digest(probe / k) == v for k, v in report["evidence"].items()))


def _targets(probe, bound, capture, survey, controls=None):
    report, _ = bound
    _bound(probe, bound)
    audit = native_block_graph._audit(
        (probe / "identity-audit.txt").read_text("ascii").splitlines(),
        (probe / "console.log").read_text("utf-16le"),
        capture,
    )
    handles = audit["invalid_block_references"]
    _require(
        audit["dbmod"] == [0, 0]
        and len(handles) == report["identity"]["paired"]
        and len(set(handles)) == len(handles)
        and capture["insert"] in handles
        and all(re.fullmatch("[1-9A-F][0-9A-F]{0,15}", h) and h not in survey for h in handles)
    )
    # Check the readable parts independently without accepting a filtered model.
    selected, walked = {}, {}
    position = -1
    with (probe / "observations.txt").open(encoding="ascii") as stream:
        for line in stream:
            if line.startswith(("S:", "U:S:")):
                position += 1
            if not line.startswith(("S:", "E:")):
                continue
            phase, handle, kind, *point = line.rstrip("\r\n").split(":")
            items = selected if phase == "S" else walked
            _require(
                native_block_graph.HANDLE.fullmatch(handle)
                and handle not in items
                and handle not in handles
                and len(point) == int(phase == "E")
                and survey.get(handle, "OTHER") == kind
            )
            items[handle] = kind
            if phase == "S" and kind == "INSERT" and controls is not None and len(controls) < 2:
                controls.append(position)
    _require(selected and selected == walked)
    _bound(probe, bound)
    return handles


def _pairs(probe):
    # Already verified by native_entity_identity.inspect. Compare ordinal
    # pairings across scans without comparing process-local equality numbers.
    pairs, tail = {}, None
    for line in (probe / "identity.txt").read_text("ascii").splitlines()[2:-1]:
        method, ordinal, token, hit = line.split(":")
        pairs.setdefault(token, {})[method] = int(ordinal)
        if hit == "1":
            tail = token
    _require(tail is not None and all(set(item) == {"S", "E"} for item in pairs.values()))
    return {key: (item["S"], item["E"]) for key, item in pairs.items()}, tail


def _match(lines, handles, pairs, tail_token, interrupted):
    _require(
        len(lines) == len(handles) + 2 and lines[0].lower() == "source.dwg" and lines[-1] == "END"
    )
    seen = set()
    for i, (line, handle) in enumerate(zip(lines[1:-1], handles, strict=True)):
        ordinal, token = line.split(":")
        _require(
            ordinal == str(i)
            and token in pairs
            and token not in seen
            and (handle == interrupted) == (token == tail_token)
        )
        seen.add(token)
    _require(seen == pairs.keys())


def verify(source, work, console, entity_break, first, survey):
    from . import native_dwg as dwg

    truncation, truncation_sha, capture = entity_break
    initial, first_sha = first
    if not _eligible(truncation["location"], initial):
        return
    sha = initial["source_sha256"]
    probe = work / "model-only"

    def unchanged():
        dwg._unchanged(source, work / "source.dwg", sha)
        dwg._unchanged(source, probe / "source.dwg", sha)
        _require(
            checked_digest(work / "truncation.json") == truncation_sha
            and checked_digest(work / "native.txt") == truncation["survey_sha256"]
            and checked_digest(work / "database.dxf") == truncation["incomplete_dxf_sha256"]
            and not (work / "receipt.json").exists()
            and not (probe / "index.json").exists()
            and not (probe / "summary.json").exists()
            and not (work.parent / "manifest.json").exists()
        )
        _bound(probe, first)

    unchanged()
    controls = []
    handles = _targets(probe, first, capture, survey, controls)
    _, check, staged, expected = dwg._stage(source, work, ".dwg", crosscheck=True)
    _require(expected == sha)
    targets = check / "targets.txt"
    with targets.open("xb") as stream:
        stream.write(("\n".join(handles) + "\n").encode("ascii"))
    target_sha = checked_digest(targets, 2048)
    script = [
        *dwg._model_prelude(check),
        *native_entity_identity.prepare(check, capture),
        *native_entity_slots.commands(check, identity=True),
        *native_entity_identity.commands(
            check,
            crosscheck=True,
            controls=controls,
            selection=True,
            names=True,
            model_names=True,
            bands=True,
            origin=True,
            paper_names=True,
            presence=True,
            blkrefs=True,
            other_types=True,
            extended=True,
        ),
    ]
    _require(all(len(line) < 255 and line.isascii() for line in script))
    _, dispatch_sha = record(
        check / "dispatch.json",
        dict(
            operation="VERIFY_UNREADABLE_REFERENCES",
            source=sha,
            truncation_sha256=truncation_sha,
            initial_identity_sha256=first_sha,
            targets_sha256=target_sha,
            retry=False,
        ),
    )
    unchanged()
    try:
        dwg._command(console, check, staged, script)
    finally:
        dwg._unchanged(source, staged, sha)
        unchanged()
    slots, parsed = native_entity_slots.inspect(
        check, script, dwg._model_rows, survey, sha, truncation_sha
    )
    _, slot_sha = record(check / "entity-slots.json", slots)
    _require(parsed is None and slots["status"] == "unreadable")
    report = native_entity_identity.inspect(check, capture, slots, slot_sha)
    second = record(check / "entity-identity.json", report)
    _require(
        report["identity"] == initial["identity"]
        and report["audit"] == initial["audit"]
        and _targets(check, second, capture, survey) == handles
        and all(
            initial["evidence"][name] == report["evidence"][name]
            for name in ("slots.txt", "observations.txt")
        )
    )
    old_pairs, _ = _pairs(probe)
    pairs, tail = _pairs(check)
    _require(set(old_pairs.values()) == set(pairs.values()))
    matches = check / "matches.txt"
    match_sha = checked_digest(matches, 4096)
    _match(matches.read_text("ascii").splitlines(), handles, pairs, tail, capture["insert"])
    _require(
        checked_digest(targets, 2048) == target_sha
        and targets.read_text("ascii").splitlines() == handles
        and checked_digest(matches, 4096) == match_sha
        and checked_digest(check / "dispatch.json") == dispatch_sha
    )
    unchanged()
    _bound(check, second)
    dwg._unchanged(source, staged, sha)
    verified = record(
        check / "verification.json",
        dict(
            schema="cader.native-unreadable-references.v1",
            source_sha256=sha,
            truncation_sha256=truncation_sha,
            initial_identity_sha256=first_sha,
            independent_identity_sha256=second[1],
            dispatch_sha256=dispatch_sha,
            targets_sha256=target_sha,
            matches_sha256=match_sha,
            scope="audited_invalid_references_in_independent_scan",
            matched_identifiers=len(handles),
            same_audit_ids=True,
            same_slot_pairs=True,
            tail_position_verified=True,
            review_only=True,
            ok=False,
            retry=False,
            complete_database=False,
            write_authorized=False,
            engineering_verified=False,
            signoff_verified=False,
            plot_verified=False,
        ),
    )
    # A separate, non-authorizing report. Never make optional property output
    # a prerequisite for the already completed two-pass identity verification.
    native_reference_properties.observe(check, verified, report["evidence"]["job.scr"], controls)
    if controls and len(handles) <= native_reference_selection.TARGET_LIMIT:
        selected = native_reference_selection.observe(
            check, verified, report["evidence"], pairs, slots["counts"]["selection"]["visited"]
        )
        default_names = native_reference_names.observe(
            check, verified, report["evidence"], pairs, slots["counts"]["selection"]["visited"]
        )
        if default_names:
            native_model_names.observe(check, default_names)
        if selected:
            from . import native_paper_names

            partition = native_reference_bands.observe(check, selected)
            if partition:
                native_reference_origin.observe(check, partition)
            native_paper_names.seal(check, selected, truncation["survey_sha256"])
            native_reference_presence.seal(check, selected)
            native_reference_blkrefs.seal(
                check,
                selected,
                pairs,
                slots["counts"]["selection"]["visited"],
                other_types=True,
                extended=True,
            )
