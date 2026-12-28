"""Local group 2 comparison with real INSERT and missing-group LINE controls.

A sealed raw transcript carries no verdict. Only an offline comparison against
the survey, audited target identities and independent block-record links can
interpret these host-specific selection responses.
"""

from . import native_reference_names as names
from . import native_reference_selection as selection
from .native_failure_summary import checked_digest, record

MAX_BYTES = 32 << 10
MAX_ITEMS = 1280
BUDGET_MS = 10000
FILTERS = ("any", "not_any", "nonempty", "not_nonempty", "alpha", "other")


def commands(probe):
    # The first four sets also include LINE in their domain. A missing
    # group may be skipped by NOT on some hosts. The two leading-character
    # tests have their own positive and negative controls within INSERTs.
    filters = (
        '(2 . "*")',
        '(-4 . "<NOT") (2 . "*") (-4 . "NOT>")',
        '(2 . "?*")',
        '(-4 . "<NOT") (2 . "?*") (-4 . "NOT>")',
        '(2 . "[A-Za-z]*")',
        '(2 . "[~A-Za-z]*")',
    )
    tests = []
    for i, (key, clause) in enumerate(zip(FILTERS, filters, strict=True)):
        scope = "INSERT,LINE" if i < 4 else "INSERT"
        tests.append(
            f'(defun nu-f{i} () (if (nu-time) (nu-pick "{key}" '
            f'\'((410 . "Model") (0 . "{scope}") {clause}))))'
        )
    return [
        '(defun nu-time (/ n) (setq n (getvar "MILLISECS")) '
        f"(if (not (and (numberp n) (<= nu-start n (+ nu-start {BUDGET_MS - 200})))) "
        '(setq nu-fail "BUDGET")) (not nu-fail))',
        "(defun nu-pick (key filters / p) "
        '(setq p (vl-catch-all-apply \'ssget (list "_X" filters))) '
        '(write-line (strcat "F:" key ":" (nr-kind p)) nu-out) '
        "(setq nr-sets (cons (nm-set p) nr-sets)))",
        *tests,
        "(defun nu-kind (v / n) (if (nr-str v) (progn (setq n (ascii (substr v 1 1))) "
        '(if (or (<= 65 n 90) (<= 97 n 122)) "C:A" "C:B")) (setq nu-fail "UNBOUND")))',
        "(defun nu-control (e d / k) (setq k (cdr (assoc 0 d))) "
        '(cond ((not (and (equal e (cdr (assoc -1 d))) (= "Model" (cdr (assoc 410 d))) '
        '(nr-str k))) (setq nu-fail "UNBOUND")) (T (nu-class k d))))',
        '(defun nu-class (k d) (cond ((= k "INSERT") (nu-kind (cdr (assoc 2 d)))) '
        '((= k "LINE") (if (assoc 2 d) (setq nu-fail "UNBOUND") "C:L"))))',
        "(defun nu-emit (i e v) (setq nu-n (1+ nu-n)) "
        f'(if (> nu-n {MAX_ITEMS}) (setq nu-fail "LIMIT") '
        '(write-line (strcat (itoa i) ":" v ":" (nr-mask e)) nu-out)))',
        "(defun nu-row (i / e k v) (setq e (ssname sel (float i)) k (nx-id e) "
        'v (if (= k "UNMATCHED") (nu-control e (entget e)) (strcat "T:" k))) '
        "(if (and v (nu-time)) (nu-emit i e v)))",
        "(defun nu-walk (n / i) (setq i 0 nr-sets (reverse nr-sets)) "
        "(while (and (< i n) (nu-time)) (nu-row i) (setq i (1+ i))))",
        "(defun nu-scan (n / nr-sets nu-n nu-fail) (setq nu-n 0) "
        "(nu-f0) (nu-f1) (nu-f2) (nu-f3) (nu-f4) (nu-f5) "
        '(if (nu-time) (nu-walk n)) (if (nu-time) "DONE" nu-fail))',
        '(defun nu-run (/ nu-start n) (setq nu-start (getvar "MILLISECS") n (sslength sel)) '
        '(cond ((not (numberp nu-start)) "NO_TIMER") '
        f'((or (> n {selection.LIMIT}) (> nx-i {selection.TARGET_LIMIT})) "LIMIT") '
        "(T (nu-bound n))))",
        '(defun nu-bound (n) (if (and (nr-bound) (= (getvar "DBMOD") 0) '
        '(= (getvar "CMDACTIVE") 4)) (nu-scan n) "UNBOUND"))',
        "(defun nu-body (/ r) (write-line (nm-mode) nu-out) "
        "(setq r (vl-catch-all-apply 'nu-run nil)) "
        '(write-line (if (vl-catch-all-error-p r) "ERROR" r) nu-out) '
        '(write-line (nm-mode) nu-out) (write-line "END" nu-out))',
        f'(progn (setq nu-file "{(probe / "presence.txt").as_posix()}") (princ))',
        '(defun nu-open () (if (setq nu-out (open nu-file "w")) (nu-body)))',
        "(defun nu-once (/ nu-out) (vl-catch-all-apply 'nu-open nil) "
        "(if nu-out (vl-catch-all-apply 'close (list nu-out))))",
        "(progn (vl-catch-all-apply 'nu-once nil) (princ))",
    ]


def seal(probe, bound):
    """Seal only completed, bound evidence. Never infer a stored name here."""
    (parent, selection_sha), hashes = bound
    try:
        if parent["result"]["status"] != "confirmed":
            return
        raw, lines = names._lines(probe / "presence.txt", MAX_BYTES)
        if not (
            lines
            and lines[0].lower() == "source.dwg:0:4"
            and lines[-3:] == ["DONE", lines[0], "END"]
        ):
            return
        evidence = {**hashes, "selection.json": selection_sha, "presence.txt": raw}
        if not all(checked_digest(probe / k) == v for k, v in evidence.items()):
            return
        record(
            probe / "presence.json",
            dict(
                schema="cader.native-reference-presence.v1",
                scope="uninterpreted_model_group2_transcript",
                source_sha256=parent["source_sha256"],
                selection_sha256=selection_sha,
                observations_sha256=hashes["observations.txt"],
                verification_sha256=parent["verification_sha256"],
                script_sha256=parent["script_sha256"],
                raw_sha256=raw,
                target_count=parent["target_count"],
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
    except (OSError, ValueError):
        return
