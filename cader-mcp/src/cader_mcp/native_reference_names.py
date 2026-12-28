"""Bounded model INSERT name predicates, with no names in any emitted records.

The fixed expressions operate only in the second, pre-audit process. The input
stream contains selection flags, never Lisp forms or block names. Names come
only from healthy INSERTs, and stay entirely within the native call.
"""

import hashlib
import json
import os
import re

from . import native_reference_selection as selection
from .native_failure_summary import checked_digest, record

MAX_CLASSES = 9
MAX_ITEMS = 512
MAX_BYTES = 64 << 10
BUDGET_MS = 8000


def commands(probe):
    return [
        *_forms(),
        f'(progn (setq nm-file "{(probe / "names.txt").as_posix()}") (princ))',
        '(defun nm-open () (setq nm-in (open nr-file "r") nm-out (open nm-file "w")) '
        "(if (and nm-in nm-out) (nm-body)))",
        "(progn (setq nm-in nil nm-out nil) (vl-catch-all-apply 'nm-open nil) "
        "(if nm-in (vl-catch-all-apply 'close (list nm-in))) "
        "(if nm-out (vl-catch-all-apply 'close (list nm-out))) (princ))",
    ]


def _forms(*, all_layers=False, classes=MAX_CLASSES, items=MAX_ITEMS, budget=BUDGET_MS):
    # Only fixed program text here: no working path or drawing data. A wider
    # scan uses a separate set of functions after this transcript is closed.
    accept = '(= (substr k 3 1) "1")' if all_layers else '(= k "C:11")'
    layer = "" if all_layers else ' (8 . "0")'
    # Revalidate the closed selection stream against the live selection and
    # all five predicate counts before attempting any name filter. Stop early
    # enough to close this optional transcript and continue the no-fix audit.
    return [
        '(defun nm-mode () (strcat (getvar "DWGNAME") ":" (itoa (getvar "DBMOD")) '
        '":" (itoa (getvar "CMDACTIVE"))))',
        '(defun nm-time (/ n) (setq n (getvar "MILLISECS")) '
        f"(if (not (and (numberp n) (<= nm-start n (+ nm-start {budget - 200})))) "
        '(setq nm-fail "BUDGET")) (not nm-fail))',
        '(defun nm-line (s) (if (not (equal (read-line nm-in) s)) (setq nm-fail "UNBOUND")))',
        '(defun nm-head (/ h i) (nm-line (nm-mode)) (nm-line (strcat "S:" (itoa nm-n))) '
        "(repeat 5 (setq h (cons (read-line nm-in) h))) (reverse h))",
        '(defun nm-size (k n) (strcat "F:" k ":" (itoa n)))',
        '(defun nm-sizes (a b c) (list (nm-size "insert" a) (nm-size "not_insert" (- nm-n a)) '
        '(nm-size "default_layer" b) (nm-size "other_layer" (- nm-n b)) '
        '(nm-size "intersection" c)))',
        '(defun nm-count (v) (if (= (substr v 1 1) "1") (setq nm-a (1+ nm-a))) '
        '(if (= (substr v 3 1) "1") (setq nm-b (1+ nm-b))) '
        '(if (= v "10101") (setq nm-c (1+ nm-c))))',
        # A legacy character engine may not round-trip non-ASCII values. Only
        # that control is then excluded from calibration, including negatives.
        "(defun nm-char (c / n) (setq n (ascii c)) (and (equal (chr n) c) "
        "(or (<= 65 n 90) (<= 97 n 122) (<= 48 n 57) (member n '(32 36 95)) "
        '(and (<= 19968 n 40959) (= (getvar "LISPSYS") 1)))))',
        "(defun nm-safe (s / ok i) (setq ok (and (nr-str s) (<= (strlen s) 64)) i 0) "
        "(while (and ok (< i (strlen s))) (setq i (1+ i) ok (nm-char (substr s i 1)))) "
        "(if ok (strcase s)))",
        "(defun nm-class (s / k a) (setq k (vl-catch-all-apply 'nm-safe (list s))) "
        '(cond ((or (vl-catch-all-error-p k) (not k)) "-") '
        "((setq a (assoc k nm-names)) (nm-existing a s)) (T (nm-new k s))))",
        '(defun nm-existing (a s) (if (not (equal (cadr a) s)) (setq nm-fail "UNBOUND")) '
        "(caddr a))",
        "(defun nm-new (k s / i) (setq i (length nm-names)) "
        f'(if (>= i {classes}) (setq nm-fail "LIMIT") '
        "(setq nm-names (cons (list k s (itoa i)) nm-names))) (itoa i))",
        "(defun nm-store (i e s) (setq nm-size-n (1+ nm-size-n)) "
        f'(if (> nm-size-n {items}) (setq nm-fail "LIMIT") '
        '(setq nm-items (cons (list e (strcat (itoa i) ":" s ":")) nm-items))))',
        '(defun nm-match (i k mask) (nm-line (strcat (itoa i) ":" k ":" mask)))',
        '(defun nm-mask (k) (cdr (assoc k \'(("C:00" . "01010") ("C:01" . "01100") '
        '("C:10" . "10010") ("C:11" . "10101")))))',
        "(defun nm-normal (i e d / k m) (setq k (nr-fields (cdr (assoc 0 d)) (cdr (assoc 8 d))) "
        "m (nm-mask k)) (nm-match i k m) (nm-count m) "
        f'(if {accept} (nm-store i e (strcat "C:" (nm-class (cdr (assoc 2 d)))))))',
        "(defun nm-control (i e / d) (setq d (entget e)) "
        '(if (and (equal e (cdr (assoc -1 d))) (= "Model" (cdr (assoc 410 d)))) '
        '(nm-normal i e d) (setq nm-fail "UNBOUND")))',
        '(defun nm-target (i e k / s) (setq s (strcat "T:" k)) (nm-match i s "10101") '
        '(if (member k nm-seen) (setq nm-fail "UNBOUND")) '
        "(setq nm-seen (cons k nm-seen)) (nm-store i e s))",
        "(defun nm-slot (i / e k) (setq e (ssname sel (float i)) k (nx-id e)) "
        '(if (= k "UNMATCHED") (nm-control i e) (nm-target i e k)))',
        '(defun nm-tail (h) (nm-line "DONE") (nm-line (nm-mode)) (nm-line "END") '
        "(if (or (read-line nm-in) (/= nx-i (length nm-seen)) "
        "(not (equal h (nm-sizes (+ nm-a nx-i) (+ nm-b nx-i) (+ nm-c nx-i))))) "
        '(setq nm-fail "UNBOUND")))',
        "(defun nm-polarity (/ n) (setq n (- nm-n nx-i)) "
        "(if (not (and (< 0 nm-a n) (< 0 nm-b n) (< 0 nm-c n) (> (length nm-names) 1))) "
        '(setq nm-fail "NO_CONTROL")))',
        "(defun nm-check (/ h i nm-a nm-b nm-c nm-seen) "
        "(setq i 0 nm-a 0 nm-b 0 nm-c 0 h (nm-head)) "
        "(while (and (< i nm-n) (nm-time)) (nm-slot i) (setq i (1+ i))) "
        "(if (nm-time) (progn (nm-tail h) (if (nm-time) (nm-polarity)))))",
        # Group 2 is constructed as a data pair. No text evaluation, command
        # interpolation, wildcard escaping or command-line value echo.
        "(defun nm-filter (name inv / tag) (setq tag (cons 2 name)) "
        f'(append \'((410 . "Model") (0 . "INSERT"){layer}) '
        '(if inv (list \'(-4 . "<NOT") tag \'(-4 . "NOT>")) (list tag))))',
        "(defun nm-pick (name inv) (if (nm-time) "
        '(vl-catch-all-apply \'ssget (list "_X" (nm-filter name inv)))))',
        "(defun nm-set (p) (if (eq (type p) 'PICKSET) p))",
        "(defun nm-pair (a / p q) (setq p (nm-pick (cadr a) nil) q (nm-pick (cadr a) T)) "
        '(write-line (strcat "F:" (caddr a) ":" (nr-kind p) ":" (nr-kind q)) nm-out) '
        "(setq nr-sets (cons (nm-set q) (cons (nm-set p) nr-sets))))",
        "(defun nm-emit (/ p) (setq nr-sets (reverse nr-sets)) "
        "(foreach p (reverse nm-items) (if (nm-time) "
        "(write-line (strcat (cadr p) (nr-mask (car p))) nm-out))))",
        '(defun nm-predicates (/ a nr-sets) (write-line (strcat "N:" (itoa (length nm-names))) '
        "nm-out) (foreach a (reverse nm-names) (if (nm-time) (nm-pair a))) "
        "(if (nm-time) (nm-emit)))",
        "(defun nm-scan (/ nm-size-n nm-names nm-items nm-fail) (setq nm-size-n 0) "
        '(nm-check) (if (nm-time) (nm-predicates)) (if (nm-time) "DONE" nm-fail))',
        '(defun nm-run (/ nm-start nm-n) (setq nm-start (getvar "MILLISECS") nm-n (sslength sel)) '
        '(cond ((not (numberp nm-start)) "NO_TIMER") '
        f'((or (> nm-n {selection.LIMIT}) (> nx-i {selection.TARGET_LIMIT})) "LIMIT") '
        "(T (nm-bound))))",
        '(defun nm-bound () (if (and (nr-bound) (= (getvar "DBMOD") 0) '
        '(= (getvar "CMDACTIVE") 4)) (nm-scan) "UNBOUND"))',
        "(defun nm-body (/ r) (write-line (nm-mode) nm-out) "
        "(setq r (vl-catch-all-apply 'nm-run nil)) "
        '(write-line (if (vl-catch-all-error-p r) "ERROR" r) nm-out) '
        '(write-line (nm-mode) nm-out) (write-line "END" nm-out))',
    ]


def _check(condition):
    if not condition:
        raise ValueError("invalid native name evidence")


def _parse(
    lines, selection_lines, *, all_layers=False, max_classes=MAX_CLASSES, max_items=MAX_ITEMS
):
    """Require all selected controls in S order, including excluded names."""
    _check(len(lines) >= 4 and lines[-1] == "END")
    _check(lines[0].lower() == lines[-2].lower() == "source.dwg:0:4")
    if lines[-3] in {"NO_TIMER", "UNBOUND", "LIMIT", "BUDGET", "ERROR", "NO_CONTROL"}:
        return dict(status=lines[-3].lower())
    _check(lines[-3] == "DONE" and re.fullmatch(r"N:[1-9][0-9]?", lines[1]))
    classes = int(lines[1][2:])
    masks = (":10101", ":10010") if all_layers else (":10101",)
    selected = [line.split(":") for line in selection_lines[7:-3] if line.endswith(masks)]
    _check(2 <= classes <= max_classes and len(selected) <= max_items)
    _check(len(lines) == 5 + classes + len(selected))
    sizes = []
    for i, row in enumerate(lines[2 : 2 + classes]):
        key, ordinal, pos, neg = row.split(":")
        _check((key, ordinal) == ("F", str(i)))
        for v in (pos, neg):
            if v in {"NIL", "ERROR", "TYPE"}:
                sizes.append(None)
            else:
                _check(re.fullmatch(r"[1-9][0-9]{0,3}", v) and int(v) <= len(selected))
                sizes.append(int(v))
    found = set()
    controls, targets = [], []
    for prior, line in zip(selected, lines[2 + classes : -3], strict=True):
        ordinal, kind, detail, mask = line.split(":")
        _check(prior[:2] == [ordinal, kind] and len(mask) == len(sizes))
        _check(
            all(
                bit in ("01" if size is not None else "-")
                for bit, size in zip(mask, sizes, strict=True)
            )
        )
        if kind == "T":
            _check(prior[2] == detail and prior[3] == "10101")
            targets.append(mask)
        else:
            _check(kind == "C" and prior[2] == ("11" if prior[3] == "10101" else "10"))
            if detail != "-":
                _check(re.fullmatch(r"0|[1-9][0-9]?", detail) and int(detail) <= len(found))
                found.add(int(detail))
            controls.append((detail, mask))
    _check(len(found) == classes and 2 <= len(targets) <= selection.TARGET_LIMIT)
    return _assess(classes, sizes, controls, targets)


def _assess(classes, sizes, controls, targets):
    masks = [mask for _, mask in controls] + targets
    skipped = sum(key == "-" for key, _ in controls)

    def calibrated(index):
        # A skipped value cannot supply either calibration polarity, but it
        # must be accounted for, and a collision would invalidate this class.
        positive = sum(k == str(index) for k, _ in controls)
        if min(positive, len(controls) - skipped - positive) < 2:
            return False
        j = 2 * index
        return all(
            size is not None and sum(m[i] == "1" for m in masks) == size
            for i, size in enumerate(sizes[j : j + 2], start=j)
        ) and all(mask[j : j + 2] == ("10" if k == str(index) else "01") for k, mask in controls)

    good = sum(calibrated(i) for i in range(classes))
    single = none = 0
    if good == classes:
        for mask in targets:
            if all(mask[i : i + 2] in ("10", "01") for i in range(0, len(mask), 2)):
                matches = mask[::2].count("1")
                single += int(matches == 1)
                none += int(matches == 0 and not skipped)
    unknown = len(targets) - single - none
    return dict(
        status="unconfirmed" if unknown else "observed",
        classes=classes,
        controls=len(controls),
        skipped_controls=skipped,
        calibrated_classes=good,
        single_match=single,
        no_match=none,
        unknown=unknown,
    )


def _payload(path, limit):
    sha = checked_digest(path, limit)
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    _check(len(data) <= limit and hashlib.sha256(data).hexdigest() == sha)
    return sha, data


def _lines(path, limit):
    sha, data = _payload(path, limit)
    rows = data.decode("ascii").replace("\r\n", "\n").split("\n")
    _check(rows.pop() == "")
    return sha, rows


def observe(probe, verified, evidence, pairs, count):
    """The old selection proof is complete before this optional report."""
    proof, verification_sha = verified
    try:
        _check(len(pairs) == proof["matched_identifiers"])
        parent_sha, parent_data = _payload(probe / "selection.json", 16384)
        selection_sha, rows = _lines(probe / "selection.txt", selection.MAX_BYTES)
        selected = selection._parse(rows, selection._expected(probe, evidence, pairs, count))
        _check(selected["status"] == "confirmed")
        _check(
            selected["target_matches"]
            == dict.fromkeys(("insert", "default_layer", "intersection"), len(pairs))
        )
        flags = dict(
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
        )
        # Reconstruct the producer's exact bytes. Parsing and comparing a
        # mapping would discard duplicate fields in an altered transcript.
        expected = dict(
            schema="cader.native-reference-selection.v1",
            scope="same_process_model_selection_membership",
            source_sha256=proof["source_sha256"],
            verification_sha256=verification_sha,
            raw_sha256=selection_sha,
            script_sha256=evidence["job.scr"],
            target_count=len(pairs),
            result=selected,
            **flags,
        )
        canonical = json.dumps(expected, indent=2, allow_nan=False).replace("\n", os.linesep)
        _check(parent_data == canonical.encode("utf8"))
        sha, raw = _lines(probe / "names.txt", MAX_BYTES)
        result = _parse(raw, rows)
        hashes = {
            **evidence,
            "verification.json": verification_sha,
            "entity-identity.json": proof["independent_identity_sha256"],
            "selection.json": parent_sha,
            "selection.txt": selection_sha,
            "names.txt": sha,
        }
        _check(all(checked_digest(probe / key) == digest for key, digest in hashes.items()))
        report = record(
            probe / "names.json",
            dict(
                schema="cader.native-reference-names.v1",
                scope="same_process_default_layer_insert_name_predicates",
                selection_sha256=parent_sha,
                raw_sha256=sha,
                result=result,
                source_sha256=proof["source_sha256"],
                verification_sha256=verification_sha,
                script_sha256=evidence["job.scr"],
                target_count=len(pairs),
                **flags,
            ),
        )
        return report, hashes
    except (ValueError, OSError):
        return
