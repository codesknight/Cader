"""One extended entget attempt per pre-bound ENAME after two healthy controls.

No returned object names, handles or application data leave the native process.
An entity that becomes readable is a new observation, never an import or a
reason to continue through arbitrary pointers.
"""

import json
import os
from collections import Counter

from . import native_reference_blkrefs as blkrefs
from . import native_reference_names as names
from . import native_reference_selection as selection
from .native_failure_summary import checked_digest, record

COUNT = 5
MAX_BYTES = 1024
STATES = ("NIL", "ERROR", "INVALID", "NO_NAME", "EMPTY", "PRESENT")
FAILURES = ("NO_CONTROL", "NO_TIMER", "UNBOUND", "BUDGET", "LIMIT", "ERROR", "CONTROL_ERROR")


def _require(ok):
    if not ok:
        raise ValueError("unverified extended observation")


def commands(probe):
    """A literal query only. No lookup, dereference, evaluation or raw output."""
    target = (probe / "extended.txt").as_posix()
    _require(target.isascii() and all(32 <= ord(c) < 127 and c not in '"%\\' for c in target))
    lines = [
        # nr-bound checks the prior handent bijection. Also require one
        # occurrence in each of the model scans for every retained ENAME.
        "(defun xe-pair (e / p a) (foreach p ni-items (if (equal e (cadr p)) "
        "(setq a (cons (substr (car p) 1 2) a)))) "
        '(and (= (length a) 2) (member "S:" a) (member "E:" a)))',
        "(defun xe-all (/ p s) (setq s T) (foreach p ni-ids "
        "(if (not (xe-pair (cadr p))) (setq s nil))) "
        '(and s (/= (nx-id ni-target) "UNMATCHED")))',
        # The completed previous step can veto a read. No values in this
        # file are used as entities, function arguments, or expressions.
        '(defun xe-ready () (and (nr-bound) (xe-all) (= (getvar "DBMOD") 0) '
        '(= (getvar "CMDACTIVE") 4) (setq xo-in (open xo-file "r")) '
        "(equal (read-line xo-in) (nm-mode)) (xo-done)))",
        # Keep both normal and extended data local. Ignore -3 entirely.
        "(defun xe-read (e) (vl-catch-all-apply 'entget (list e '(\"*\"))))",
        '(defun xe-group (v) (cond ((equal v "}") (if xe-in (setq xe-in nil) '
        "(setq xe-bad T))) (xe-in (setq xe-bad T)) "
        '((member v \'("{ACAD_XDICTIONARY" "{ACAD_REACTORS")) (setq xe-in T)) '
        "(T (setq xe-bad T))))",
        "(defun xe-put (k v) (if (assoc k xe-data) (setq xe-bad T) "
        "(setq xe-data (cons (cons k v) xe-data))))",
        "(defun xe-field (k v) (cond ((= k 102) (xe-group v)) (xe-in nil) "
        "((= k 100) (setq xe-sub v)) ((member k '(-1 0 410 330)) (xe-put k v)) "
        '((and (= k 2) (equal xe-sub "AcDbBlockReference")) (xe-put k v))))',
        "(defun xe-valid (d e) (and (equal (xr-at d -1) e) "
        '(equal (xr-at d 0) "INSERT") (equal (xr-at d 410) "Model") '
        "(eq (type (xr-at d 330)) 'ENAME)))",
        "(defun xe-facts (d e / p xe-data xe-bad xe-in xe-sub) "
        "(if (and (listp d) (<= (length d) 4096)) (foreach p d (xe-field (car p) (cdr p)))) "
        "(if (and (not xe-in) (not xe-bad) (xe-valid xe-data e)) xe-data))",
        "(defun xe-same (a b p) (if (and a b (equal (xr-at a 330) (xr-at b 330)) "
        "(equal (xr-at a 2) (caddr p)) (equal (xr-at b 2) (caddr p))) "
        "(xr-at a 330)))",
        "(defun xe-control (p / e a b) (setq e (cadr p)) "
        '(if (= (nx-id e) "UNMATCHED") (progn '
        "(setq a (xe-facts (entget e) e) b (xe-read e)) "
        "(if (not (vl-catch-all-error-p b)) (xe-same a (xe-facts b e) p)))))",
        '(defun xe-pilot (n / a b) (xr-find n) (cond ((not xr-b) (xr-stop "NO_CONTROL")) '
        "((and (xr-time) (setq a (xe-control xr-a)) (xr-time) "
        '(setq b (xe-control xr-b)) (equal a b)) a) (T (xr-stop "CONTROL_ERROR"))))',
        # One guarded extended call per target. No normal entget, handle
        # lookup, pointer dereference or retry is allowed on these ENAMEs.
        '(defun xe-state (d e / a) (cond ((vl-catch-all-error-p d) "ERROR") '
        '((null d) "NIL") ((not (setq a (xe-facts d e))) "INVALID") '
        '((not (equal (xr-at a 330) xe-owner)) "INVALID") (T (xe-name a))))',
        '(defun xe-name (a) (cond ((not (assoc 2 a)) "NO_NAME") '
        '((equal (xr-at a 2) "") "EMPTY") ((nr-str (xr-at a 2)) "PRESENT") '
        '(T "INVALID")))',
        "(defun xe-one (p / e s) (setq e (cadr p) s (xe-state (xe-read e) e)) "
        '(setq xe-rows (cons (strcat "T:" (itoa (car p)) ":" s) xe-rows)))',
        "(defun xe-collect (n / xr-a xr-b xe-owner p) (if (setq xe-owner (xe-pilot n)) "
        "(progn (xe-pass) (foreach p (reverse ni-ids) (if (xr-time) (xe-one p))))) "
        '(if (and (xr-time) xe-owner) "DONE" xr-fail))',
        '(defun xe-pass () (setq xe-rows (list (strcat "P:" (itoa (car xr-a)) '
        '":" (itoa (car xr-b)) ":PASS:PASS"))))',
        "(defun xe-run (/ n xr-start xr-fail) "
        '(setq xr-start (getvar "MILLISECS") n (sslength sel)) '
        '(cond ((not (numberp xr-start)) "NO_TIMER") '
        f'((or (/= nx-i {COUNT}) (> n {selection.LIMIT})) "LIMIT") '
        '((xe-ready) (xe-collect n)) (T "UNBOUND")))',
        "(defun xe-body (/ r xe-rows p) (write-line (nm-mode) xe-out) "
        "(setq r (vl-catch-all-apply 'xe-run nil)) "
        '(if (vl-catch-all-error-p r) (setq r "ERROR")) '
        '(if (= r "DONE") (foreach p (reverse xe-rows) (write-line p xe-out))) (xe-end r))',
        "(defun xe-end (r) (write-line r xe-out) (write-line (nm-mode) xe-out) "
        '(write-line "END" xe-out))',
        f'(progn (setq xe-file "{target}") (princ))',
        '(defun xe-open () (if (setq xe-out (open xe-file "w")) (xe-body)))',
        "(defun xe-once (/ xe-out xo-in) (vl-catch-all-apply 'xe-open nil) "
        "(if xo-in (vl-catch-all-apply 'close (list xo-in))) "
        "(if xe-out (vl-catch-all-apply 'close (list xe-out))))",
        "(progn (vl-catch-all-apply 'xe-once nil) (princ))",
    ]
    _require(all(len(line) < 255 and line.isascii() for line in lines))
    return lines


def _parse(lines, reverse, expected):
    _require(blkrefs._parse(reverse, expected)["status"] == "done")
    _require(sum(k == "T" for k, v in expected) == COUNT)
    _require(reverse[-3 - COUNT : -3] == [f"T:{j}:-" for j in range(COUNT)])
    _require(len(lines) >= 4 and lines[0] == reverse[0] and lines[-2:] == [lines[0], "END"])
    if lines[-3] in FAILURES:
        _require(len(lines) == 4)
        return dict(status=lines[-3].lower(), controls_verified=False)
    _require(lines[-3] == "DONE" and len(lines) == COUNT + 5 and lines[1] == reverse[1])
    counts = Counter()
    for i, line in enumerate(lines[2:-3]):
        tag, key, state = line.split(":")
        _require((tag, key) == ("T", str(i)) and state in STATES)
        counts[state] += 1
    return dict(
        status="done",
        controls_verified=True,
        attempted=COUNT,
        outcomes={k.lower(): counts[k] for k in STATES},
    )


def seal(probe, bound, hashes, expected, reverse):
    try:
        parent, digest = bound
        sha, data = names._payload(probe / "other-types.json", 16384)
        _require(
            sha == digest
            and data
            == json.dumps(parent, indent=2, allow_nan=False)
            .replace("\n", os.linesep)
            .encode("utf8")
        )
        _require(parent["result"]["status"] == "done" and parent["target_count"] == COUNT)
        script_sha, script = names._payload(probe / "job.scr", blkrefs.MAX_SCRIPT)
        _require(
            script_sha == hashes["job.scr"] == parent["script_sha256"]
            and script == blkrefs._script(probe, expected, other_types=True, extended=True)
        )
        previous, rows = names._lines(probe / "blkrefs.txt", blkrefs.MAX_BYTES)
        _require(previous == hashes["blkrefs.txt"] and reverse == rows)
        raw, lines = names._lines(probe / "extended.txt", MAX_BYTES)
        result = _parse(lines, reverse, expected)
        evidence = {**hashes, "other-types.json": sha, "extended.txt": raw}
        _require(all(checked_digest(probe / k) == v for k, v in evidence.items()))
        record(
            probe / "extended.json",
            {
                **parent,
                "schema": "cader.native-extended-entget.v1",
                "scope": "existing_unreadable_identity_only",
                "other_types_sha256": sha,
                "raw_sha256": raw,
                "result": result,
            },
        )
    except (OSError, ValueError, IndexError, TypeError, KeyError):
        return
