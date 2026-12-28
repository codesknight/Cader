"""Optional, process-local property observations on unreadable block references.

Only the independent identity scan has targets from a prior no-fix audit. A
normal INSERT must first reproduce its entget values for each permitted key.
No value (including object names and coordinates) is written to the transcript.
"""

import hashlib
from collections import Counter

from .native_failure_summary import checked_digest, record

KEYS = ("Position", "Rotation", "ScaleFactors", "Normal", "Layer", "BlockTableRecord")
LIMIT = 8
BUDGET_MS = 1500
MAX_BYTES = 4096


def commands(probe, controls):
    # Ordinals come from verified S rows in the first scan, counting U:S as
    # slots. The second scan must reproduce that stream byte for byte.
    if (
        not 1 <= len(controls) <= 2
        or not all(type(i) is int and 0 <= i < 500000 for i in controls)
        or controls != sorted(set(controls))
    ):
        return []
    indices = " ".join(map(str, controls))
    names = " ".join(f'"{key}"' for key in KEYS)
    path = (probe / "properties.txt").as_posix()
    # The existing process timeout bounds a stalled native call. Check a much
    # smaller cooperative deadline before and after every individual property.
    return [
        '(defun np-mode () (write-line (strcat (getvar "DWGNAME") ":" '
        '(itoa (getvar "DBMOD")) ":" (itoa (getvar "CMDACTIVE"))) np-out))',
        '(defun np-time (/ now) (setq now (getvar "MILLISECS")) '
        f"(if (not (and (numberp now) (<= np-start now (+ np-start {BUDGET_MS})))) "
        "(setq np-over T)) (not np-over))",
        "(defun np-bound (/ ok p) (setq ok (and (not ni-over) (= nx-i (length ni-ids)) "
        "(= (length ni-items) (* 2 nx-i)))) (foreach p ni-ids "
        "(if (not (member (itoa (car p)) nx-seen)) (setq ok nil))) ok)",
        "(defun np-control (i / e d) (setq e (ssname sel (float i)) d (entget e)) "
        '(if (and (= "INSERT" (cdr (assoc 0 d))) (= "Model" (cdr (assoc 410 d))) '
        '(assoc 2 d) (assoc 10 d) (= (nx-id e) "UNMATCHED")) (list e d)))',
        "(defun np-controls (/ i a) (foreach i np-indices (setq a (np-control i)) "
        "(if a (setq np-good (cons a np-good)))) (setq np-good (reverse np-good)) "
        "(= (length np-indices) (length np-good)))",
        f'(defun np-host () (cond ((> nx-i {LIMIT}) "LIMIT") ((not (np-bound)) "UNBOUND") '
        '((not (np-safe)) "UNSUPPORTED") '
        "(T (np-ready))))",
        "(defun np-safe () (or (null (type getpropertyvalue)) "
        "(member (type getpropertyvalue) '(SUBR EXRXSUBR))))",
        '(defun np-ready () (cond ((not (np-controls)) "NO_CONTROL") '
        '((not (numberp np-start)) "NO_TIMER") ((null (type getpropertyvalue)) (np-direct)) '
        '(T "READY")))',
        # A missing symbol binding alone cannot distinguish an unavailable
        # host from one resolving a function on first use. Try one healthy
        # INSERT's Position only. Reuse this result instead of repeating it.
        "(defun np-direct (/ a r) (setq a (car np-good) "
        'r (np-call (car a) "Position" (cadr a))) '
        '(if (np-safe) (strcat "DIRECT_" r) "UNSUPPORTED"))',
        "(defun np-num (v) (and (numberp v) (<= (abs v) 1.0e99)))",
        "(defun np-vector (v) (and (listp v) (= (length v) 3) (np-num (car v)) "
        "(np-num (cadr v)) (np-num (caddr v))))",
        '(defun np-type (k v) (cond ((= k "Rotation") (np-num v)) '
        '((= k "Layer") (and (eq (type v) \'STR) (/= v ""))) '
        '((= k "BlockTableRecord") (eq (type v) \'ENAME)) (T (np-vector v))))',
        # Never dereference a property value. This lookup uses only the
        # known-good control's own block name, never the INSERT owner (330).
        '(defun np-block (d / b) (setq b (entget (tblobjname "BLOCK" (cdr (assoc 2 d))))) '
        '(cond ((= "BLOCK_RECORD" (cdr (assoc 0 b))) (cdr (assoc -1 b))) '
        '((= "BLOCK" (cdr (assoc 0 b))) (cdr (assoc 330 b)))))',
        '(defun np-expected (k d) (cond ((= k "Position") (trans (cdr (assoc 10 d)) '
        '(cdr (assoc -1 d)) 0)) ((= k "Rotation") (cdr (assoc 50 d))) '
        '((= k "Normal") (cdr (assoc 210 d))) (T (np-other k d))))',
        '(defun np-other (k d) (cond ((= k "ScaleFactors") (list (cdr (assoc 41 d)) '
        '(cdr (assoc 42 d)) (cdr (assoc 43 d)))) ((= k "Layer") (cdr (assoc 8 d))) '
        '((= k "BlockTableRecord") (np-block d))))',
        '(defun np-class (v k d) (cond ((vl-catch-all-error-p v) "ERROR") '
        '((null v) "NIL") ((not (np-type k v)) "TYPE") ((not d) "VALUE") '
        '((equal (np-expected k d) v 1.0e-8) "MATCH") (T "MISMATCH")))',
        "(defun np-query (e k d / v) (setq v (vl-catch-all-apply 'getpropertyvalue (list e k))) "
        "(np-class v k d))",
        "(defun np-call (e k d / r) (if (np-time) "
        "(setq r (vl-catch-all-apply 'np-query (list e k d)))) "
        '(cond ((not (np-time)) "BUDGET") ((vl-catch-all-error-p r) "ERROR") (T r)))',
        '(defun np-row (m i k r) (write-line (strcat m ":" (itoa i) ":" k ":" r) np-out))',
        '(defun np-sample (a i k) (if (and (= np-status "DIRECT_MATCH") '
        '(= i 0) (= k "Position")) "MATCH" (np-call (car a) k (cadr a))))',
        "(defun np-test (k / a i r ok) (setq ok T i 0) (foreach a np-good "
        '(setq r (np-sample a i k)) (np-row "C" i k r) '
        '(if (/= r "MATCH") (setq ok nil)) (setq i (1+ i))) '
        "(if ok (setq np-keys (cons k np-keys))))",
        '(defun np-target (p / k) (foreach k np-fields (np-row "T" (car p) k '
        '(if (member k np-keys) (np-call (cadr p) k nil) "SKIP"))))',
        "(defun np-read (/ k p) (foreach k np-fields (np-test k)) "
        "(foreach p (reverse ni-ids) (np-target p)))",
        f"(defun np-run (/ np-start np-over np-keys np-good np-status np-fields np-indices) "
        f"(setq np-start (getvar \"MILLISECS\") np-indices '({indices}) np-fields '({names})) "
        "(np-scan))",
        "(defun np-scan () (np-mode) (setq np-status (np-host)) (write-line np-status np-out) "
        '(if (member np-status \'("READY" "DIRECT_MATCH")) (np-read)) '
        '(np-mode) (write-line "END" np-out))',
        f'(progn (setq np-file "{path}") (princ))',
        '(defun np-open () (setq np-out (open np-file "w")) (if np-out (np-run)))',
        "(progn (setq np-out nil) (vl-catch-all-apply 'np-open nil) "
        "(if np-out (vl-catch-all-apply 'close (list np-out))) (princ))",
    ]


def _check(condition):
    if not condition:
        raise ValueError("inconsistent reference properties")


def _parse(lines, count, controls):
    _check(len(lines) >= 4 and lines[-1] == "END")
    _check(lines[0].lower() == lines[-2].lower() == "source.dwg:0:4")
    host = lines[1]
    # HOST_MISSING was recorded by the symbol-only probe. A failed direct
    # call on a control cannot be used to diagnose loss of a source field.
    direct = {f"DIRECT_{s}" for s in ("MATCH", "MISMATCH", "TYPE", "ERROR", "NIL", "BUDGET")}
    _check(
        host in direct | {"READY", "LIMIT", "HOST_MISSING", "UNSUPPORTED", "NO_CONTROL", "NO_TIMER"}
    )
    _check(2 <= count <= 64 and 1 <= controls <= 2 and (count > LIMIT) == (host == "LIMIT"))
    if host not in {"READY", "DIRECT_MATCH"}:
        _check(len(lines) == 4)
        return dict(status=host.lower(), attempted=0, not_attempted=count * len(KEYS))
    _check(len(lines) == 4 + (controls + count) * len(KEYS))
    rows = iter(lines[2:-2])
    exhausted = False

    def read(phase, index, key, enabled=True):
        nonlocal exhausted
        row = next(rows)
        state = row.split(":")[-1]
        _check(row == f"{phase}:{index}:{key}:{state}")
        if not enabled:
            _check(state == "SKIP")
        elif exhausted:
            _check(state == "BUDGET")
        else:
            allowed = {"MATCH", "MISMATCH"} if phase == "C" else {"VALUE"}
            _check(state in (allowed | {"BUDGET", "NIL", "TYPE", "ERROR"}))
            exhausted = state == "BUDGET"
        return state

    samples = {k: [read("C", i, k) for i in range(controls)] for k in KEYS}
    _check(host != "DIRECT_MATCH" or samples["Position"][0] == "MATCH")
    enabled = {k for k in KEYS if all(s == "MATCH" for s in samples[k])}
    fields = {key: Counter() for key in KEYS}
    for i in range(count):
        for key in KEYS:
            fields[key][read("T", i, key, key in enabled)] += 1
    skipped = sum(c["SKIP"] for c in fields.values())
    timed = sum(c["BUDGET"] for c in fields.values())
    return dict(
        status="budget_exceeded"
        if exhausted
        else "observed"
        if enabled
        else "no_matching_controls",
        direct_control_match=host == "DIRECT_MATCH",
        controls=samples,
        calibrated_keys=sorted(enabled),
        target_states={k: dict(v) for k, v in fields.items()},
        completed=count * len(KEYS) - skipped - timed,
        not_attempted=skipped,
        budget_unconfirmed=timed,
    )


def observe(probe, verified, script_sha, controls):
    """A missing or incomplete sidecar cannot invalidate the identity proof."""
    proof, sha = verified
    path = probe / "properties.txt"
    if not controls:
        return
    try:
        raw = checked_digest(path, MAX_BYTES)
        with path.open("rb") as stream:
            payload = stream.read(MAX_BYTES + 1)
        _check(len(payload) <= MAX_BYTES and hashlib.sha256(payload).hexdigest() == raw)
        count = proof["matched_identifiers"]
        lines = payload.decode("ascii").replace("\r\n", "\n").split("\n")
        _check(lines.pop() == "")
        result = _parse(lines, count, len(controls))
        _check(
            checked_digest(path, MAX_BYTES) == raw
            and checked_digest(probe / "verification.json") == sha
            and checked_digest(probe / "job.scr") == script_sha
        )
        record(
            probe / "properties.json",
            dict(
                schema="cader.native-reference-properties.v1",
                scope="same_process_property_shapes_only",
                source_sha256=proof["source_sha256"],
                verification_sha256=sha,
                script_sha256=script_sha,
                raw_sha256=raw,
                control_count=len(controls),
                target_count=count,
                result=result,
                btr_validity_verified=False,
                source_field_loss_verified=False,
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
    except (OSError, ValueError):
        # Preserve the raw evidence for private analysis. Never infer values
        # from an absent, truncated, unsupported or changed transcript.
        return
