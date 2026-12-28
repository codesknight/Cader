"""Optional, local-only name controls from paper space, before the no-fix audit.

All filter data comes from already resident INSERTs. No file paths, names,
XREF loads or prompts from the drawing are used. A closed transcript is not
a name verdict. The offline comparison must first tie its control handles
and ordinals back to the independent survey and BLOCK_RECORD links.
"""

from . import native_reference_names as names
from . import native_reference_selection as selection
from .native_failure_summary import checked_digest, record

MAX_BYTES = 96 << 10
MAX_PAPER = 64
MAX_CLASSES = 6


def commands(probe):
    # Rebuild the already checked model INSERT list in the current session,
    # using ng-check and its 12 s timer. Keep the original selection intact.
    # Only printable ASCII literals accepted by nm-safe may be filter values.
    return [
        "(defun nw-ascii (s / i ok) (setq i 1 ok T) "
        "(while (and ok (<= i (strlen s))) (setq ok (< (ascii (substr s i 1)) 128) i (1+ i))) ok)",
        "(defun nw-key (s / k b) (if (and (setq k (nm-safe s)) (nw-ascii s) "
        '(not (assoc k ng-names)) (setq b (tblsearch "BLOCK" s)) '
        "(member (cdr (assoc 70 b)) '(0 2)) (equal (cdr (assoc 2 b)) s)) k))",
        '(defun nw-class (s / k a) (cond ((not (setq k (nw-key s))) "-") '
        "((setq a (assoc k nw-names)) (nw-more a s)) (T (nw-add k s))))",
        "(defun nw-add (k s / i) (setq i (itoa (length nw-names))) "
        f'(if (>= (length nw-names) {MAX_CLASSES}) (setq ng-fail "LIMIT") '
        "(setq nw-names (cons (list k s i 1) nw-names))) i)",
        '(defun nw-more (a s) (if (not (equal (cadr a) s)) (setq ng-fail "UNBOUND") '
        "(setq nw-names (subst (list (car a) s (caddr a) (1+ (nth 3 a))) a nw-names))) (caddr a))",
        "(defun nw-ok (e d) (and (equal e (cdr (assoc -1 d))) "
        '(= (cdr (assoc 0 d)) "INSERT") (= (cdr (assoc 67 d)) 1) '
        '(nr-str (cdr (assoc 410 d))) (/= (cdr (assoc 410 d)) "Model") '
        '(nr-str (cdr (assoc 5 d))) (= (nx-id e) "UNMATCHED")))',
        "(defun nw-slot (e / d p) (setq d (entget e)) (if (nw-ok e d) "
        '(progn (setq p (strcat "P:" (cdr (assoc 5 d)) ":" (nw-class (cdr (assoc 2 d))) ":")) '
        '(setq nw-items (cons (list e p) nw-items))) (setq ng-fail "UNBOUND")))',
        '(defun nw-read (/ s i) (setq s (ssget "_X" \'((0 . "INSERT") (67 . 1))) i 0) '
        f"(if (and s (<= 2 (sslength s) {MAX_PAPER})) "
        "(while (and (< i (sslength s)) (ng-time)) (nw-slot (ssname s (float i))) "
        '(setq i (1+ i))) (setq ng-fail "NO_CONTROL")))',
        # A repeated paper name can supply two positives by itself. Test
        # singletons only in pairs. Never promote a pair to an individual test.
        "(defun nw-tags (a b / v) (setq v (cons 2 (cadr a))) "
        '(if (equal a b) (list v) (list \'(-4 . "<OR") v (cons 2 (cadr b)) \'(-4 . "OR>"))))',
        "(defun nw-choose (tags inv / f) (if (ng-time) (progn "
        '(if inv (setq tags (append \'((-4 . "<NOT")) tags \'((-4 . "NOT>"))))) '
        '(setq f (cons \'(0 . "INSERT") tags)) '
        '(vl-catch-all-apply \'ssget (list "_X" f)))))',
        "(defun nw-pair (a b / v p q) (setq v (nw-tags a b) p (nw-choose v nil) q (nw-choose v T)) "
        '(write-line (strcat "F:" (caddr a) ":" (caddr b) ":" (nr-kind p) ":" (nr-kind q)) ng-out) '
        "(setq nr-sets (cons (nm-set q) (cons (nm-set p) nr-sets))))",
        "(defun nw-pairs (xs / a b) (while (and xs (ng-time)) (setq a (car xs) xs (cdr xs)) "
        "(if (> (nth 3 a) 1) (nw-pair a a) (foreach b xs (if (and (ng-time) "
        "(= (nth 3 b) 1)) (nw-pair a b))))))",
        "(defun nw-filters (/ nr-sets) (nw-pairs (reverse nw-names)) "
        "(if (and nr-sets (ng-time)) (progn (setq ng-items (append nw-items ng-items)) (ng-emit)) "
        '(if (ng-time) (setq ng-fail "NO_CONTROL"))))',
        "(defun nw-scan (/ ng-size-n ng-names ng-items ng-fail nw-names nw-items) "
        "(setq ng-size-n 0) (ng-check) (if (ng-time) (nw-read)) "
        '(if (ng-time) (nw-filters)) (if (ng-time) "DONE" ng-fail))',
        '(defun nw-run (/ ng-start ng-n) (setq ng-start (getvar "MILLISECS") ng-n (sslength sel)) '
        '(if (and (numberp ng-start) (nr-bound) (= (getvar "DBMOD") 0) '
        f'(= (getvar "CMDACTIVE") 4) (<= ng-n {selection.LIMIT}) '
        f'(<= nx-i {selection.TARGET_LIMIT})) (nw-scan) "UNBOUND"))',
        "(defun nw-body (/ r) (write-line (nm-mode) ng-out) "
        "(setq r (vl-catch-all-apply 'nw-run nil)) "
        '(write-line (if (vl-catch-all-error-p r) "ERROR" r) ng-out) '
        '(write-line (nm-mode) ng-out) (write-line "END" ng-out))',
        # An incomplete all-model probe never triggers a broader scan.
        "(defun nw-complete (f / x y z v i) (setq i 0) "
        "(while (and (< i 1046) (setq v (read-line f))) (setq x y y z z v i (1+ i))) "
        '(and (< i 1046) (equal x "DONE") (equal y (nm-mode)) (equal z "END")))',
        '(defun nw-start (/ f ok) (if (setq f (open ng-file "r")) '
        "(progn (setq ok (vl-catch-all-apply 'nw-complete (list f))) (close f) (eq ok T))))",
        f'(progn (setq nw-file "{(probe / "paper-names.txt").as_posix()}") (princ))',
        "(defun nw-open () (if (nw-start) (progn "
        '(setq ng-in (open nr-file "r") ng-out (open nw-file "w")) '
        "(if (and ng-in ng-out) (nw-body)))))",
        "(defun nw-once (/ ng-in ng-out) (vl-catch-all-apply 'nw-open nil) "
        "(if ng-in (vl-catch-all-apply 'close (list ng-in))) "
        "(if ng-out (vl-catch-all-apply 'close (list ng-out))))",
        "(progn (vl-catch-all-apply 'nw-once nil) (princ))",
    ]


def seal(probe, bound, survey_sha):
    """Bind raw bytes only. An incomplete run must not yield comparison evidence."""
    (parent, selection_sha), hashes = bound
    try:
        if parent["result"]["status"] != "confirmed":
            return
        raw, lines = names._lines(probe / "paper-names.txt", MAX_BYTES)
        if not (
            lines
            and lines[0].lower() == "source.dwg:0:4"
            and lines[-3:] == ["DONE", lines[0], "END"]
        ):
            return
        model = checked_digest(probe / "model-names.json")
        evidence = {
            **hashes,
            "paper-names.txt": raw,
            "model-names.json": model,
            "selection.json": selection_sha,
        }
        if checked_digest(probe.parent / "native.txt") != survey_sha or any(
            checked_digest(probe / key) != value for key, value in evidence.items()
        ):
            return
        record(
            probe / "paper-names.json",
            dict(
                schema="cader.native-paper-names.v1",
                scope="uninterpreted_paper_control_transcript",
                source_sha256=parent["source_sha256"],
                selection_sha256=selection_sha,
                verification_sha256=parent["verification_sha256"],
                model_names_sha256=model,
                survey_sha256=survey_sha,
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
