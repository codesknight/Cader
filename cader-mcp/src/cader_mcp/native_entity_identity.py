"""Same-process identity checks for unreadable model INSERT slots.

No entity names cross the native process boundary. Session-local numbers denote
equality classes only within this single scan, never across drawings or runs.
"""

import re

from . import (
    native_block_graph,
    native_model_names,
    native_other_types,
    native_reference_bands,
    native_reference_blkrefs,
    native_reference_names,
    native_reference_origin,
    native_reference_presence,
    native_reference_properties,
    native_reference_selection,
)
from .native_failure_summary import checked_digest

LIMIT = 128


def prepare(probe, capture):
    target = capture["insert"]
    if not native_block_graph.HANDLE.fullmatch(target):
        raise ValueError("invalid interrupted reference")
    with (probe / "identity-target.txt").open("x", encoding="ascii") as stream:
        stream.write(target + "\n")
    return setup_commands()


def setup_commands():
    # Retain only ENAMEs for which entget returned nil, with a bound on the
    # quadratic comparison work. Overflow does not stop either enumeration.
    return [
        "(setq ni-items nil ni-over nil ni-ids nil)",
        f"(defun ni-keep (key e) (if (and (eq (type e) 'ENAME) (< (length ni-items) {LIMIT})) "
        "(setq ni-items (cons (list key e) ni-items)) (setq ni-over T)))",
    ]


def commands(
    probe,
    *,
    crosscheck=False,
    controls=None,
    selection=False,
    names=False,
    model_names=False,
    bands=False,
    origin=False,
    paper_names=False,
    presence=False,
    blkrefs=False,
    other_types=False,
    extended=False,
):
    properties = (
        native_reference_properties.commands(probe, controls) if crosscheck and controls else []
    )
    with_origin = origin and bands and model_names and names and selection and properties
    if paper_names and with_origin:
        from . import native_paper_names
    use_extended = extended and other_types and blkrefs and presence and paper_names and with_origin
    if use_extended:
        from . import native_extended_entget

    return [
        "(defun ni-id (e / p n) (foreach p ni-ids (if (equal e (cadr p)) (setq n (car p)))) "
        "(if (null n) (setq n (length ni-ids) ni-ids (cons (list n e) ni-ids))) n)",
        "(defun ni-save (p / e) (setq e (cadr p)) "
        '(write-line (strcat (car p) (itoa (ni-id e)) ":" '
        '(if (equal e ni-target) "1" "0")) ni-out))',
        f'(setq ni-in (open "{(probe / "identity-target.txt").as_posix()}" "r"))',
        "(progn (setq ni-target (handent (read-line ni-in))) (close ni-in) (princ))",
        f'(setq ni-out (open "{(probe / "identity.txt").as_posix()}" "w"))',
        '(write-line (getvar "DWGNAME") ni-out)',
        '(write-line (if (eq (type ni-target) \'ENAME) "BOUND" "ABSENT") ni-out)',
        "(progn (foreach ni-p (reverse ni-items) (ni-save ni-p)) "
        '(write-line (if ni-over "OVERFLOW" "END") ni-out) (close ni-out) (princ))',
        *(_lookups(probe, track=bool(properties)) if crosscheck else []),
        *properties,
        *(native_reference_selection.commands(probe) if selection and properties else []),
        *(native_reference_names.commands(probe) if names and selection and properties else []),
        *(
            native_model_names.commands(probe)
            if model_names and names and selection and properties
            else []
        ),
        *(
            native_reference_bands.commands(probe)
            if bands and model_names and names and selection and properties
            else []
        ),
        *(native_reference_origin.commands(probe) if with_origin else []),
        *(native_paper_names.commands(probe) if paper_names and with_origin else []),
        *(
            native_reference_presence.commands(probe)
            if presence and paper_names and with_origin
            else []
        ),
        *(
            native_reference_blkrefs.commands(probe)
            if blkrefs and presence and paper_names and with_origin
            else []
        ),
        *(
            native_other_types.commands(probe)
            if other_types and blkrefs and presence and paper_names and with_origin
            else []
        ),
        *(native_extended_entget.commands(probe) if use_extended else []),
        # Close the identity evidence before running AUDIT. Never depend on
        # entity names after AUDIT or save its in-memory changes.
        f'(setq nia (open "{(probe / "identity-audit.txt").as_posix()}" "w"))',
        '(defun ni-mode () (write-line (strcat (getvar "DWGNAME") ":" '
        '(itoa (getvar "DBMOD")) ":" (itoa (getvar "CMDACTIVE"))) nia))',
        "(ni-mode)",
        "_.AUDIT",
        "_No",
        '(progn (ni-mode) (write-line "END" nia) (close nia) (princ))',
    ]


def _lookups(probe, *, track=False):
    # Compare to classes created by this process only. Never allocate a new
    # class for a handle that did not match an unreadable entity.
    # Preserve the original identity-only script for old evidence checks.
    start, before, lookup = "", "", "(nx-lookup nx-h)"
    if track:
        start, lookup = " nx-seen nil", "nx-key"
        before = "(setq nx-key (nx-lookup nx-h) nx-seen (cons nx-key nx-seen)) "
    return [
        "(defun nx-id (e / p n) (foreach p ni-ids (if (equal e (cadr p)) (setq n (car p)))) "
        '(if (null n) "UNMATCHED" (itoa n)))',
        "(defun nx-lookup (h / e) (setq e (vl-catch-all-apply 'handent (list h))) "
        '(if (eq (type e) \'ENAME) (nx-id e) "ABSENT"))',
        f'(setq nx-in (open "{(probe / "targets.txt").as_posix()}" "r"))',
        f'(setq nx-out (open "{(probe / "matches.txt").as_posix()}" "w"))',
        '(write-line (getvar "DWGNAME") nx-out)',
        f"(progn (setq nx-i 0{start}) (while (setq nx-h (read-line nx-in)) {before}"
        f'(write-line (strcat (itoa nx-i) ":" {lookup}) nx-out) '
        "(setq nx-i (1+ nx-i))) (close nx-in) (princ))",
        '(progn (write-line "END" nx-out) (close nx-out) (princ))',
    ]


def _pairs(lines, expected, prefix_agrees):
    if (
        not 0 < len(expected) <= LIMIT
        or len(lines) != len(expected) + 3
        or lines[0].lower() != "source.dwg"
        or lines[1] not in ("BOUND", "ABSENT")
        or lines[-1] != "END"
    ):
        raise ValueError("unbound identity evidence")
    groups = {"S": [], "E": []}
    flags = {}
    for key, line in zip(expected, lines[2:-1], strict=True):
        method, ordinal, token, flag = line.split(":")
        if (
            (method, ordinal) != key
            or not re.fullmatch(r"0|[1-9][0-9]{0,2}", token)
            or int(token) > len(flags)
            or flag not in ("0", "1")
            or flags.setdefault(token, flag) != flag
            or token in groups[method]
        ):
            raise ValueError("inconsistent native equality classes")
        groups[method].append(token)
    matched = set(groups["S"]).intersection(groups["E"])
    target = [token for token, flag in flags.items() if flag == "1"]
    if len(target) > 1 or (target and lines[1] != "BOUND"):
        raise ValueError("ambiguous interrupted reference")
    both = bool(target) and target[0] in matched
    first = both and target[0] == groups["E"][0]
    bijection = bool(matched) and len(matched) == len(groups["S"]) == len(groups["E"])
    return dict(
        selection_nil=len(groups["S"]),
        traversal_nil=len(groups["E"]),
        paired=len(matched),
        one_to_one=bijection,
        handle_resolved=lines[1] == "BOUND",
        tail_in_both=both,
        tail_first_in_traversal=first,
        prefix_agrees=prefix_agrees,
        tail_position_verified=first and prefix_agrees,
    )


def _observed(probe, capture):
    expected = []
    prefix = []
    before = True
    with (probe / "observations.txt").open(encoding="ascii") as stream:
        for line in stream:
            if line.startswith("U:"):
                _, phase, ordinal, reason = line.strip().split(":")
                if reason != "ENTGET_NIL" or len(expected) >= LIMIT:
                    raise ValueError("unsupported unreadable slot")
                expected.append((phase, ordinal))
                if phase == "E":
                    before = False
            elif line.startswith("E:") and before:
                _, handle, kind, _ = line.split(":")
                prefix.append((handle, kind))
    return _pairs(
        (probe / "identity.txt").read_text("ascii").splitlines(),
        expected,
        prefix == capture["prefix"],
    )


def _audit(probe, capture, evidence):
    path = probe / "identity-audit.txt"
    try:
        evidence[path.name] = checked_digest(path, 4096)
        result = native_block_graph._audit(
            path.read_text("ascii").splitlines(),
            (probe / "console.log").read_text("utf-16le"),
            capture,
        )
        if checked_digest(path, 4096) != evidence[path.name]:
            raise ValueError("changed audit")
    except native_block_graph.UnsupportedAudit:
        return dict(status="unsupported")
    except (OSError, ValueError):
        return dict(status="unconfirmed")
    # The native audit confirms only the independently supplied handle. The
    # remaining identities have no proven mapping to specific audit messages.
    return dict(
        status="confirmed",
        errors=result["errors"],
        repaired=result["repaired"],
        erased=result["erased"],
        invalid_reference_ids=len(result["invalid_block_references"]),
        tail_confirmed=True,
    )


def inspect(probe, capture, slots, slot_hash):
    evidence = {
        **slots["evidence"],
        "entity-slots.json": slot_hash,
        "identity-target.txt": checked_digest(probe / "identity-target.txt", 32),
        "identity.txt": checked_digest(probe / "identity.txt", 16384),
    }
    if slots["status"] != "unreadable" or (probe / "identity-target.txt").read_text(
        "ascii"
    ).splitlines() != [capture["insert"]]:
        raise ValueError("unbound identity target")
    result = _observed(probe, capture)
    counts = slots["counts"]
    if (
        result["selection_nil"] != counts["selection"]["unreadable"]
        or result["traversal_nil"] != counts["traversal"]["unreadable"]
    ):
        raise ValueError("inconsistent unreadable counts")
    audit = _audit(probe, capture, evidence)
    if any(checked_digest(probe / key) != value for key, value in evidence.items()):
        raise ValueError("changed identity evidence")
    return dict(
        schema="cader.native-entity-identity.v1",
        source_sha256=slots["source_sha256"],
        truncation_sha256=slots["truncation_sha256"],
        evidence=evidence,
        scope="same_process_entget_nil_only",
        identity=result,
        audit=audit,
        ok=False,
        retry=False,
        review_only=True,
        complete_database=False,
        engineering_verified=False,
        write_authorized=False,
        signoff_verified=False,
        plot_verified=False,
    )
