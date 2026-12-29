"""Optional, bounded observation of previously readable model OTHER rows.

Rebuild the earlier reverse-link catalogue in the same native process. The
only new persistent data is a whitelisted type and anonymous class numbers.
Neither the name nor the pointer is resolved against an external object.
"""

import json
import os
import re
from collections import Counter

from . import native_reference_blkrefs as blkrefs
from . import native_reference_names as names
from . import native_reference_selection as selection
from .native_failure_summary import checked_digest, record

MAX_ITEMS = 128
MAX_BYTES = 32 << 10
MAX_OBSERVATIONS = 2 << 20
TYPES = (
    "ACAD_TABLE",
    "TABLE",
    "DIMENSION",
    "HATCH",
    "SOLID",
    "LEADER",
    "MULTILEADER",
    "WIPEOUT",
    "REGION",
    "RAY",
    "XLINE",
    "3DFACE",
    "MLINE",
    "TOLERANCE",
)
_UNLISTED = "UNLISTED"


def _require(ok):
    if not ok:
        raise ValueError("unverified readable model observation")


def commands(probe):
    from .native_dwg import CORE

    target = (probe / "other-types.txt").as_posix()
    _require(target.isascii() and all(32 <= ord(c) < 127 and c not in '"%\\' for c in target))
    core = " ".join(f'"{kind}"' for kind in sorted(CORE))
    kinds = " ".join(f'"{kind}"' for kind in TYPES)
    lines = [
        # The prior transcript can veto the probe. It supplies neither code
        # nor entity values. Python later compares the complete B/C replay.
        "(defun xo-gate () "
        '(if (and (setq xo-in (open xr-file "r")) (equal (read-line xo-in) (nm-mode))) '
        "(xo-done)))",
        "(defun xo-done (/ n p) (setq n 0) "
        '(while (and (< n 1134) (xr-time) (setq p (read-line xo-in)) (/= p "DONE")) '
        "(setq n (1+ n))) (xo-tail p))",
        '(defun xo-tail (s) (and (equal s "DONE") (equal (read-line xo-in) (nm-mode)) '
        '(equal (read-line xo-in) "END") (not (read-line xo-in))))',
        # xr-seen is in reverse scan order. Only compare existing ENAMEs.
        # Never query arbitrary handles read from a field in the drawing.
        "(defun xo-ref (v / p) (if (and (eq (type v) 'ENAME) (setq p (member v xr-seen))) "
        '(itoa (1- (length p))) "?"))',
        "(defun xo-name (s / a) (if (and (nr-str s) (<= (strlen s) 255) "
        '(setq a (assoc s xr-cat))) (cadr a) "?"))',
        '(defun xo-link (e / a s) (setq s "-") (foreach a xr-cat '
        "(if (member e (caddr a)) (setq s (cadr a)))) s)",
        # All OTHER rows must have one and the same direct model BTR owner.
        # A reactor or an extension dictionary cannot establish ownership.
        "(defun xo-model (e / b) (and (eq (type e) 'ENAME) "
        '(= (nx-id e) "UNMATCHED") (setq b (xr-entity e)) '
        '(equal (xr-at b 0) "BLOCK_RECORD") (= (strcase (xr-at b 2)) "*MODEL_SPACE")))',
        '(defun xo-owner (v) (cond (xo-own (xr-stop "MALFORMED")) '
        "((if xo-model-id (equal xo-model-id v) (xo-model v)) "
        '(setq xo-own v xo-model-id v)) (T (xr-stop "NO_MODEL"))))',
        '(defun xo-group (v) (cond ((equal v "}") (if xo-grouped (setq xo-grouped nil) '
        '(xr-stop "MALFORMED"))) (xo-grouped (xr-stop "MALFORMED")) '
        '((member v \'("{ACAD_REACTORS" "{ACAD_XDICTIONARY")) (setq xo-grouped T)) '
        '(T (xr-stop "MALFORMED"))))',
        # A repeated or unresolved field is "?", not absence ("-"). Ignore
        # unrelated 2s such as a hatch pattern or strings in cell contents.
        "(defun xo-field (k v) (cond ((= k 102) (xo-group v)) (xo-grouped nil) "
        "((= k 100) (setq xo-sub v)) ((and (not xo-sub) (= k 330)) (xo-owner v)) "
        "((= k 342) (xo-pointer v)) ((= k 2) (xo-label v))))",
        '(defun xo-table () (member xo-kind \'("ACAD_TABLE" "TABLE")))',
        "(defun xo-pointer (v) (setq xo-ptr (if (and (not xo-ptr) (xo-table) "
        '(member xo-sub \'("AcDbBlockReference" "AcDbTable"))) (xo-ref v) "?")))',
        '(defun xo-label (v) (if (or (and (xo-table) (equal xo-sub "AcDbBlockReference")) '
        '(and (= xo-kind "DIMENSION") (equal xo-sub "AcDbDimension"))) '
        '(setq xo-key (if xo-key "?" (xo-name v)))))',
        f'(defun xo-kind-of (k) (if (member k \'({kinds})) k "{_UNLISTED}"))',
        '(defun xo-result (i e) (strcat "O:" (itoa i) ":" (xo-kind-of xo-kind) ":" '
        '(xo-link e) ":" (if xo-ptr xo-ptr "-") ":" (if xo-key xo-key "-")))',
        "(defun xo-other (i e d xo-kind / p xo-own xo-grouped xo-sub xo-ptr xo-key) "
        "(foreach p d (if (xr-time) (xo-field (car p) (cdr p)))) "
        '(if xo-grouped (xr-stop "MALFORMED")) (if (not xo-own) (xr-stop "NO_MODEL")) '
        "(if (xr-time) (xo-keep i e)))",
        f"(defun xo-keep (i e) (if (< (length xo-rows) {MAX_ITEMS}) "
        '(setq xo-rows (cons (xo-result i e) xo-rows)) (xr-stop "LIMIT")))',
        f"(defun xo-core (k) (member k '({core})))",
        "(defun xo-known (i e d / k p) (setq k (xr-at d 0)) (cond "
        '((not (nr-str k)) (xr-stop "UNBOUND")) ((= k "INSERT") '
        "(if (setq p (xr-insert i e d)) (xr-check p))) "
        "((not (xo-core k)) (xo-other i e d k))))",
        # Skip all unreadable identities before entget, including the tail.
        "(defun xo-slot (i / e d) (setq e (ssname sel (float i))) "
        '(if (= (nx-id e) "UNMATCHED") (if (and (setq d (xr-entity e)) '
        '(equal (xr-at d 410) "Model")) (xo-known i e d) (xr-stop "UNBOUND"))))',
        "(defun xo-walk (n / i xo-model-id) (setq i 0) (while (and (< i n) (xr-time)) "
        '(xo-slot i) (setq i (1+ i))) (if (< xr-count 2) (xr-stop "NO_CONTROL")))',
        "(defun xo-scan (n / xr-names xr-cat xr-seen xr-used xr-count s) "
        "(setq xr-count 0) (xr-list) (foreach s (reverse xr-names) "
        "(if (xr-time) (xr-store s))) (if (xr-time) (xo-walk n)) "
        '(if (xr-time) "DONE" xr-fail))',
        '(defun xo-bound (n) (if (and (nr-bound) (= (getvar "DBMOD") 0) '
        '(= (getvar "CMDACTIVE") 4) (xo-gate)) (xo-scan n) "UNBOUND"))',
        '(defun xo-run (/ xr-start xr-fail n) (setq xr-start (getvar "MILLISECS") '
        'n (sslength sel)) (cond ((not (numberp xr-start)) "NO_TIMER") '
        f'((or (> n {selection.LIMIT}) (not (<= 2 nx-i {selection.TARGET_LIMIT}))) "LIMIT") '
        "(T (xo-bound n))))",
        "(defun xo-flush (/ p) (foreach p (reverse xr-lines) (write-line p xo-out)) "
        "(foreach p (reverse xo-rows) (write-line p xo-out)))",
        "(defun xo-body (/ r xr-lines xo-rows) (write-line (nm-mode) xo-out) "
        "(setq r (vl-catch-all-apply 'xo-run nil)) "
        '(if (vl-catch-all-error-p r) (setq r "ERROR")) '
        '(if (= r "DONE") (xo-flush)) (xo-end r))',
        "(defun xo-end (r) (write-line r xo-out) (write-line (nm-mode) xo-out) "
        '(write-line "END" xo-out))',
        f'(progn (setq xo-file "{target}") (princ))',
        '(defun xo-open () (if (setq xo-out (open xo-file "w")) (xo-body)))',
        "(defun xo-once (/ xo-out xo-in) (vl-catch-all-apply 'xo-open nil) "
        "(if xo-in (vl-catch-all-apply 'close (list xo-in))) "
        "(if xo-out (vl-catch-all-apply 'close (list xo-out))))",
        "(progn (vl-catch-all-apply 'xo-once nil) (princ))",
    ]
    _require(all(len(s) < 255 and s.isascii() for s in lines))
    return lines


def _baseline(observed, reverse):
    """Rebuild healthy ordinals from S. No comparison of ENAMEs across runs."""
    from .native_dwg import CORE

    _require(len(observed) <= selection.LIMIT)
    expected, others = [], []
    seen = set()
    missed = 0
    for i, line in enumerate(observed):
        if line == f"U:S:{i}:ENTGET_NIL":
            # Only token cardinality is used by the B/C replay. The original
            # mapping is checked separately against the sealed S/E evidence.
            expected.append(("T", str(missed)))
            missed += 1
            continue
        match = re.fullmatch(r"S:([1-9A-F][0-9A-F]{0,15}):([A-Z0-9]+)", line)
        _require(match is not None)
        handle, kind = match.groups()
        _require(handle not in seen and (kind == "OTHER" or kind in CORE))
        seen.add(handle)
        expected.append(("C", "1" if kind == "INSERT" else "0"))
        if kind == "OTHER":
            others.append(i)
    _require(len(others) <= MAX_ITEMS)
    prior = blkrefs._parse(reverse, expected)
    _require(prior["status"] == "done")
    targets = reverse[-3 - missed : -3]
    _require(targets == [f"T:{i}:-" for i in range(missed)])
    replay = reverse[2 : -3 - missed]
    remaining = {}
    for row in replay:
        tag, key, value = row.split(":")
        if tag == "B":
            remaining[key] = int(value)
        else:
            _require(tag == "C" and value in remaining)
            remaining[value] -= 1
    return others, replay, remaining


def _parse(lines, observed, reverse):
    """Only count pointer/name matches for the same calibrated reverse class."""
    _require(len(lines) >= 4 and lines[0].lower() == "source.dwg:0:4")
    _require(lines[-2:] == [lines[0], "END"] and reverse and lines[0] == reverse[0])
    if lines[-3] in (blkrefs.FAILURES - {"NO_GROUP"}) | {"NO_MODEL"}:
        _require(len(lines) == 4)
        return dict(status=lines[-3].lower())
    _require(lines[-3] == "DONE")
    ordinals, replay, remaining = _baseline(observed, reverse)
    _require(lines[1 : 1 + len(replay)] == replay)
    rows = lines[1 + len(replay) : -3]
    _require(len(rows) == len(ordinals))
    kinds, linked = Counter(), Counter()
    pointers, names_found = Counter(), Counter()
    for i, row in zip(ordinals, rows, strict=True):
        tag, ordinal, kind, ref, pointer, name = row.split(":")
        _require(tag == "O" and ordinal == str(i) and kind in (*TYPES, _UNLISTED))
        kinds[kind] += 1
        if ref != "-":
            _require(ref in remaining and remaining[ref] > 0)
            remaining[ref] -= 1
            linked[kind] += 1
        for field, counts in ((pointer, pointers), (name, names_found)):
            if field in ("-", "?"):
                counts[field] += 1
            else:
                _require(field == ref and field in remaining)
                counts["matched"] += 1
        if kind not in ("ACAD_TABLE", "TABLE"):
            _require(pointer in ("-", "?"))
            if kind != "DIMENSION":
                _require(name == "-")
    total = linked.total()
    return dict(
        status="done" if 0 < total < len(rows) else "insufficient_controls",
        observed=len(rows),
        types=dict(sorted(kinds.items())),
        linked_types=dict(sorted(linked.items())),
        linked=total,
        unlinked=len(rows) - total,
        pointer_matches=pointers["matched"],
        group2_matches=names_found["matched"],
        pointer_unresolved=pointers["?"],
        group2_unresolved=names_found["?"],
    )


def seal(probe, sealed, evidence, expected, reverse, *, extended=False):
    """Optional observation after successful identity and reverse-link seals."""
    try:
        parent, parent_sha = sealed
        sha, data = names._payload(probe / "blkrefs.json", 16384)
        _require(
            sha == parent_sha
            and data
            == json.dumps(parent, indent=2, allow_nan=False)
            .replace("\n", os.linesep)
            .encode("utf8")
        )
        script_sha, script = names._payload(probe / "job.scr", blkrefs.MAX_SCRIPT)
        _require(
            script == blkrefs._script(probe, expected, other_types=True, extended=extended)
            and script_sha == evidence["job.scr"] == parent["script_sha256"]
        )
        prior, rows = names._lines(probe / "blkrefs.txt", blkrefs.MAX_BYTES)
        _require(prior == evidence["blkrefs.txt"] == parent["raw_sha256"] and rows == reverse)
        _require(
            parent["result"] == blkrefs._parse(rows, expected)
            and parent["result"]["status"] == "done"
        )
        obs, observations = names._lines(probe / "observations.txt", MAX_OBSERVATIONS)
        _require(obs == evidence["observations.txt"] == parent["observations_sha256"])
        _require(observations[0].lower() == "source.dwg" and observations[-1] == "END")
        observed = observations[1 : 1 + len(expected)]
        _require(observations[1 + len(expected)].startswith(("E:", "U:E:")))
        _require(not any(s.startswith(("S:", "U:S:")) for s in observations[1 + len(expected) :]))
        raw, lines = names._lines(probe / "other-types.txt", MAX_BYTES)
        result = _parse(lines, observed, rows)
        hashes = {**evidence, "blkrefs.json": sha, "other-types.txt": raw}
        _require(all(checked_digest(probe / k) == v for k, v in hashes.items()))
        report = record(
            probe / "other-types.json",
            {
                **parent,
                "schema": "cader.native-other-types.v1",
                "scope": "readable_model_other_only",
                "blkrefs_sha256": sha,
                "raw_sha256": raw,
                "result": result,
            },
        )
        if extended and result["status"] == "done" and parent["target_count"] == 5:
            from . import native_extended_entget

            native_extended_entget.seal(probe, report, hashes, expected, reverse)
    except (OSError, ValueError, IndexError, TypeError, KeyError):
        return
