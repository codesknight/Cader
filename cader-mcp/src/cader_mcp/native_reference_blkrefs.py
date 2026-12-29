"""Optional same-process BLOCK_RECORD reverse-link capability test.

Only a literal 102 {BLKREFS group on the verified block record is relevant.
Never interpret the 330 of an INSERT, a dictionary or a SORTENTSTABLE as a
reference target. Output uses session ordinals, never handles or names.
"""

import json
import os
import re

from . import native_reference_names as names
from . import native_reference_selection as selection
from .native_failure_summary import checked_digest, record

BUDGET_MS = 8000
MAX_RECORDS = 96
MAX_LINKS = 1536
MAX_CONTROLS = 1024
MAX_BYTES = 32 << 10
MAX_SCRIPT = 96 << 10
FAILURES = {
    "UNBOUND",
    "NO_CONTROL",
    "NO_BTR",
    "NO_GROUP",
    "CONFLICT",
    "MALFORMED",
    "NO_TIMER",
    "LIMIT",
    "BUDGET",
    "ERROR",
}


def _require(ok):
    if not ok:
        raise ValueError("unverified block-reference observation")


def commands(probe):
    target = (probe / "blkrefs.txt").as_posix()
    _require(target.isascii() and all(32 <= ord(c) < 127 and c not in '"%\\' for c in target))
    result = [
        "(defun xr-stop (s) (if (not xr-fail) (setq xr-fail s)) nil)",
        '(defun xr-time (/ n) (setq n (getvar "MILLISECS")) '
        f"(if (not (and (numberp n) (<= xr-start n (+ xr-start {BUDGET_MS - 200})))) "
        '(xr-stop "BUDGET")) (not xr-fail))',
        "(defun xr-push (s) (setq xr-lines (cons s xr-lines)))",
        "(defun xr-at (d k) (cdr (assoc k d)))",
        "(defun xr-entity (e / d) (if (and (eq (type e) 'ENAME) (setq d (entget e)) "
        "(equal e (xr-at d -1)) (<= (length d) 4096)) d))",
        # BLOCK.330 only identifies its own record. Require type, identity
        # and exact name from that record before looking for any group.
        '(defun xr-btr (s / d) (setq d (xr-entity (tblobjname "BLOCK" s))) '
        '(if (equal (xr-at d 0) "BLOCK") (setq d (xr-entity (xr-at d 330)))) '
        '(if (and (equal (xr-at d 0) "BLOCK_RECORD") (equal (xr-at d 2) s)) d (xr-stop "NO_BTR")))',
        '(defun xr-open-group (v) (cond ((= v "}") (if xr-group (setq xr-group nil) '
        '(xr-stop "MALFORMED"))) (xr-group (xr-stop "MALFORMED")) (T (xr-begin v))))',
        '(defun xr-begin (v) (cond ((and (= v "{BLKREFS") (not xr-found)) '
        '(setq xr-group 1 xr-found T)) ((= v "{ACAD_XDICTIONARY") (setq xr-group 2)) '
        '(T (xr-stop "MALFORMED"))))',
        '(defun xr-link (v) (cond ((not (eq (type v) \'ENAME)) (xr-stop "MALFORMED")) '
        f'((>= (length xr-used) {MAX_LINKS}) (xr-stop "LIMIT")) '
        '((member v xr-used) (xr-stop "CONFLICT")) (T (xr-add v))))',
        "(defun xr-add (v) (setq xr-refs (cons v xr-refs) xr-used (cons v xr-used)))",
        "(defun xr-field (k v) (cond ((= k 102) (xr-open-group v)) "
        "((and (= k 331) (equal xr-group 1)) (xr-link v)) "
        '((or (= k 331) (equal xr-group 1)) (xr-stop "MALFORMED"))))',
        "(defun xr-read (s / d p xr-group xr-found xr-refs) (if (setq d (xr-btr s)) "
        "(progn (foreach p d (if (xr-time) (xr-field (car p) (cdr p)))) "
        '(if xr-group (xr-stop "MALFORMED")) (list (xr-at d -1) xr-refs xr-found))))',
        # Every entry of ni-ids is skipped when reading healthy entities.
        "(defun xr-good (i / e d) (setq e (ssname sel (float i))) "
        '(if (= (nx-id e) "UNMATCHED") (if (and (setq d (xr-entity e)) '
        '(= (xr-at d 410) "Model")) (xr-insert i e d) (xr-stop "UNBOUND"))))',
        '(defun xr-insert (i e d / s) (if (= (xr-at d 0) "INSERT") '
        "(if (and (nr-str (setq s (xr-at d 2))) (<= (strlen s) 255)) "
        '(list i e s) (xr-stop "UNBOUND"))))',
        "(defun xr-find (n / i p) (setq i 0) (while (and (not xr-b) (< i n) (xr-time)) "
        "(if (setq p (xr-good i)) (if (not xr-a) (setq xr-a p) "
        "(if (not (equal (caddr p) (caddr xr-a))) (setq xr-b p)))) (setq i (1+ i))))",
        '(defun xr-test (d a b) (cond ((not (caddr d)) "NONE") '
        '((and (member (cadr a) (cadr d)) (not (member (cadr b) (cadr d)))) "PASS") (T "MISS")))',
        "(defun xr-pilot (/ a b xr-used) (setq a (xr-read (caddr xr-a))) "
        "(if (xr-time) (setq b (xr-read (caddr xr-b)))) (if (xr-time) "
        '(if (equal (car a) (car b)) (xr-stop "CONFLICT") (xr-grade a b))))',
        "(defun xr-grade (a b / x y) (setq x (xr-test a xr-a xr-b) y (xr-test b xr-b xr-a)) "
        '(write-line (strcat "P:" (itoa (car xr-a)) ":" (itoa (car xr-b)) ":" x ":" y) xr-out) '
        "(xr-pass x y))",
        '(defun xr-pass (x y) (cond ((or (= x "MISS") (= y "MISS")) (xr-stop "CONFLICT")) '
        '((or (= x "NONE") (= y "NONE")) (xr-stop "NO_GROUP"))))',
        # Do not iterate the table until both positive and both cross-negative
        # checks pass. Collect the names before doing further table lookups.
        '(defun xr-list (/ d s) (setq d (tblnext "BLOCK" T)) '
        "(while (and d (xr-time)) (setq s (xr-at d 2)) (xr-name s) "
        '(if (xr-time) (setq d (tblnext "BLOCK")))))',
        '(defun xr-name (s) (cond ((not (and (nr-str s) (<= (strlen s) 255))) (xr-stop "UNBOUND")) '
        f'((>= (length xr-names) {MAX_RECORDS}) (xr-stop "LIMIT")) '
        '((member s xr-names) (xr-stop "CONFLICT")) (T (setq xr-names (cons s xr-names)))))',
        "(defun xr-store (s / d i) (setq d (xr-read s) i (itoa (length xr-cat))) "
        '(if (xr-time) (if (member (car d) xr-seen) (xr-stop "CONFLICT") '
        "(xr-save s d i))))",
        "(defun xr-save (s d i) (setq xr-seen (cons (car d) xr-seen) "
        "xr-cat (cons (list s i (cadr d)) xr-cat)) "
        '(xr-push (strcat "B:" i ":" (itoa (length (cadr d))))))',
        "(defun xr-check (p / a) (setq a (assoc (caddr p) xr-cat) xr-count (1+ xr-count)) "
        f'(cond ((> xr-count {MAX_CONTROLS}) (xr-stop "LIMIT")) '
        '((not (member (cadr p) (caddr a))) (xr-stop "CONFLICT")) (T (xr-mark p a))))',
        '(defun xr-mark (p a) (xr-push (strcat "C:" (itoa (car p)) ":" (cadr a))))',
        "(defun xr-walk (n / i p) (setq i 0) (while (and (< i n) (xr-time)) "
        "(if (setq p (xr-good i)) (xr-check p)) (setq i (1+ i))) "
        '(if (< xr-count 2) (xr-stop "NO_CONTROL")))',
        '(defun xr-target (p / a s) (setq s "-") (foreach a xr-cat '
        "(if (member (cadr p) (caddr a)) (setq s (cadr a)))) "
        '(xr-push (strcat "T:" (itoa (car p)) ":" s)))',
        "(defun xr-scan (n / xr-names xr-cat xr-seen xr-used xr-count s p) "
        "(setq xr-count 0) (xr-list) (foreach s (reverse xr-names) (if (xr-time) (xr-store s))) "
        "(if (xr-time) (xr-walk n)) (if (xr-time) (xr-finish)))",
        "(defun xr-finish (/ p) (foreach p (reverse ni-ids) (if (xr-time) (xr-target p))))",
        "(defun xr-probe (n / xr-a xr-b xr-fail) (xr-find n) "
        '(if (not xr-b) (xr-stop "NO_CONTROL")) '
        '(if (xr-time) (xr-pilot)) (if (xr-time) (xr-scan n)) (if (xr-time) "DONE" xr-fail))',
        '(defun xr-run (/ xr-start n) (setq xr-start (getvar "MILLISECS") n (sslength sel)) '
        '(cond ((not (numberp xr-start)) "NO_TIMER") '
        f'((or (> n {selection.LIMIT}) (not (<= 2 nx-i {selection.TARGET_LIMIT}))) "LIMIT") '
        "(T (xr-bound n))))",
        '(defun xr-bound (n) (if (and (nr-bound) (= (getvar "DBMOD") 0) '
        '(= (getvar "CMDACTIVE") 4)) (xr-probe n) "UNBOUND"))',
        "(defun xr-body (/ r p xr-lines) (write-line (nm-mode) xr-out) "
        "(setq r (vl-catch-all-apply 'xr-run nil)) "
        '(if (vl-catch-all-error-p r) (setq r "ERROR")) '
        '(if (= r "DONE") (foreach p (reverse xr-lines) (write-line p xr-out))) (xr-end r))',
        "(defun xr-end (r) (write-line r xr-out) (write-line (nm-mode) xr-out) "
        '(write-line "END" xr-out))',
        f'(progn (setq xr-file "{target}") (princ))',
        '(defun xr-open () (if (setq xr-out (open xr-file "w")) (xr-body)))',
        "(defun xr-once (/ xr-out) (vl-catch-all-apply 'xr-open nil) "
        "(if xr-out (vl-catch-all-apply 'close (list xr-out))))",
        "(progn (vl-catch-all-apply 'xr-once nil) (princ))",
    ]
    _require(all(len(line) < 255 for line in result))
    return result


def _parse(lines, expected):
    _require(4 <= len(lines) and lines[-2:] == [lines[0], "END"])
    _require(lines[0].lower() == "source.dwg:0:4")
    state = lines[-3]
    rows = lines[1:-3]
    _require(state in FAILURES or state == "DONE")
    controls = [i for i, x in enumerate(expected) if x == ("C", "1")]
    targets = [x for k, x in expected if k == "T"]
    _require(2 <= len(targets) <= selection.TARGET_LIMIT and len(expected) <= selection.LIMIT)
    tokens = list(map(str, range(len(targets))))
    _require(set(tokens) == set(targets))
    result = dict(status=state.lower())
    if not rows:
        _require(state in FAILURES - {"NO_GROUP"})
        return result
    tag, a, b, x, y = rows[0].split(":")
    _require(len(controls) >= 2 and tag == "P" and a == str(controls[0]))
    _require(b in {str(i) for i in controls[1:]} and {x, y} <= {"NONE", "PASS", "MISS"})
    if "MISS" in (x, y):
        _require(state == "CONFLICT" and len(rows) == 1)
        return result
    if "NONE" in (x, y):
        _require(state == "NO_GROUP" and len(rows) == 1)
        return result
    if state != "DONE":
        _require(
            state in {"BUDGET", "ERROR", "LIMIT", "UNBOUND", "NO_BTR", "CONFLICT", "MALFORMED"}
            and len(rows) == 1
        )
        return result
    sizes = {}
    while len(sizes) + 1 < len(rows) and rows[len(sizes) + 1].startswith("B:"):
        _, key, n = rows[len(sizes) + 1].split(":")
        _require(key == str(len(sizes)) and re.fullmatch(r"0|[1-9][0-9]{0,3}", n))
        sizes[key] = int(n)
    _require(2 <= len(sizes) <= MAX_RECORDS and sum(sizes.values()) <= MAX_LINKS)
    _require(len(controls) <= MAX_CONTROLS)
    links = sum(sizes.values())
    samples = rows[1 + len(sizes) :]
    _require(len(samples) == len(controls) + len(tokens))
    groups = {}
    for i, row in zip(controls, samples[: len(controls)], strict=True):
        tag, ordinal, key = row.split(":")
        _require(tag == "C" and ordinal == str(i) and key in sizes)
        groups[ordinal] = key
        sizes[key] -= 1
    _require(next((k for k, v in groups.items() if v != groups[a]), None) == b)
    for token, row in zip(tokens, samples[len(controls) :], strict=True):
        tag, index, key = row.split(":")
        _require(tag == "T" and index == token)
        if key != "-":
            _require(key in groups.values())
            sizes[key] -= 1
    _require(min(sizes.values()) >= 0)
    return dict(**result, control_count=len(groups), block_records=len(sizes), links=links)


def _script(probe, expected, *, other_types=False, extended=False):
    from . import native_dwg as dwg
    from . import native_entity_identity as identity
    from . import native_entity_slots as slots

    controls = [i for i, x in enumerate(expected) if x == ("C", "1")][:2]
    _require(controls)
    lines = [
        *dwg._model_prelude(probe),
        *identity.setup_commands(),
        *slots.commands(probe, identity=True),
        *identity.commands(
            probe,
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
            other_types=other_types,
            extended=extended,
        ),
        "_.QUIT",
        "_Y",
        "",
    ]
    return os.linesep.join(lines).encode("ascii")


def seal(probe, bound, pairs, count, *, other_types=False, extended=False):
    """Bind the optional experiment only to a complete, current verification."""
    try:
        (parent, selection_sha), hashes = bound
        expected = selection._expected(probe, hashes, pairs, count)
        sha, data = names._payload(probe / "selection.json", 16384)
        _require(
            sha == selection_sha
            and data
            == json.dumps(parent, indent=2, allow_nan=False)
            .replace("\n", os.linesep)
            .encode("utf8")
        )
        script_sha, script = names._payload(probe / "job.scr", MAX_SCRIPT)
        _require(
            script == _script(probe, expected, other_types=other_types, extended=extended)
            and script_sha == parent["script_sha256"] == hashes["job.scr"]
        )
        selected, rows = names._lines(probe / "selection.txt", selection.MAX_BYTES)
        result = selection._parse(rows, expected)
        _require(
            selected == parent["raw_sha256"] == hashes["selection.txt"]
            and parent["schema"] == "cader.native-reference-selection.v1"
            and parent["verification_sha256"] == hashes["verification.json"]
            and parent["result"] == result
            and result["status"] == "confirmed"
            and result["target_matches"]["insert"] == parent["target_count"] == len(pairs)
            and re.fullmatch("[0-9a-f]{64}", parent["source_sha256"])
        )
        raw, lines = names._lines(probe / "blkrefs.txt", MAX_BYTES)
        observation = _parse(lines, expected)
        evidence = {**hashes, "selection.json": sha, "blkrefs.txt": raw}
        _require(all(checked_digest(probe / k) == v for k, v in evidence.items()))
        sealed = record(
            probe / "blkrefs.json",
            dict(
                schema="cader.native-reference-blkrefs.v1",
                scope="uninterpreted_block_record_reverse_links",
                source_sha256=parent["source_sha256"],
                selection_sha256=sha,
                observations_sha256=hashes["observations.txt"],
                verification_sha256=parent["verification_sha256"],
                script_sha256=script_sha,
                raw_sha256=raw,
                target_count=len(pairs),
                result=observation,
                btr_validity_verified=False,
                geometry_verified=False,
                complete_database=False,
                review_only=True,
                ok=False,
                retry=False,
                write_authorized=False,
                engineering_verified=False,
                signoff_verified=False,
                plot_verified=False,
            ),
        )
        if other_types and observation["status"] == "done":
            from . import native_other_types

            if extended:
                native_other_types.seal(probe, sealed, evidence, expected, lines, extended=True)
            else:
                native_other_types.seal(probe, sealed, evidence, expected, lines)
    except (OSError, ValueError, IndexError, TypeError, KeyError):
        return
