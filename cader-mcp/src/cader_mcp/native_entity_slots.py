"""Account for unreadable slots during a layout-level native export failure."""

from collections import Counter

from .native_failure_summary import checked_digest

LIMIT = 500000
_FAILURES = {
    "NO_ENTITY",
    "ENTGET_NIL",
    "READ_ERROR",
    "NO_ID",
    "UNKNOWN_OWNER",
}
_EXCLUDED = {"SUBENTITY", "OTHER_LAYOUT"}


def commands(probe, *, identity=False):
    # cid, cpoint and mf are the unchanged model probe's prelude. Each read
    # runs once. There is no handle or coordinate in an unreadable slot.
    arg = " e" if identity else ""
    remember = '(if (= v "ENTGET_NIL") (ni-keep key e)) ' if identity else ""
    return [
        f'(setq nsf (open "{(probe / "slots.txt").as_posix()}" "w"))',
        '(write-line (getvar "DWGNAME") nsf)',
        "(defun ns-id (d / h k) (setq h (cdr (assoc 5 d)) k (cdr (assoc 0 d))) "
        '(and (eq (type h) \'STR) (/= h "") (eq (type k) \'STR) (/= k "")))',
        "(defun ns-layout (d / z) (setq z (cdr (assoc 410 d))) "
        '(if (and (eq (type z) \'STR) (/= z "")) z))',
        '(defun ns-format (d m) (list (if (= m "S") (cid d) '
        '(strcat (cid d) ":" (cpoint (cdr (assoc 10 d)))))))',
        "(defun ns-owner (d m / z) (cond "
        '((not (eq (type (cdr (assoc 330 d))) \'ENAME)) "UNKNOWN_OWNER") '
        '((and (= m "E") (member (cdr (assoc 0 d)) \'("ATTRIB" "VERTEX" "SEQEND"))) '
        '"SUBENTITY") (T (ns-space d m))))',
        '(defun ns-space (d m / z) (cond ((not (setq z (ns-layout d))) "UNKNOWN_OWNER") '
        '((= z "Model") (ns-format d m)) ((= m "E") "OTHER_LAYOUT") (T "UNKNOWN_OWNER")))',
        '(defun ns-read (e m / d) (cond ((not e) "NO_ENTITY") '
        '((not (setq d (entget e))) "ENTGET_NIL") ((not (ns-id d)) "NO_ID") '
        "(T (ns-owner d m))))",
        '(defun ns-result (e m / v) (cond ((vl-catch-all-error-p e) "SSNAME_ERROR") '
        "((vl-catch-all-error-p (setq v (vl-catch-all-apply 'ns-read (list e m)))) "
        '"READ_ERROR") (T v)))',
        '(defun ns-emit (m i e / v key) (setq v (ns-result e m) key (strcat m ":" (itoa i) ":")) '
        '(if (listp v) (progn (write-line (strcat m ":" (car v)) mf) (setq v "OK")) '
        f"(ns-fail key v{arg})) (write-line (strcat key v) nsf))",
        f"(defun ns-fail (key v{arg}) {remember}"
        '(if (not (member v \'("SUBENTITY" "OTHER_LAYOUT"))) '
        '(write-line (strcat "U:" key v) mf)))',
        '(defun ns-slot (s i) (ns-emit "S" i (vl-catch-all-apply \'ssname (list s (float i)))))',
        '(defun ns-select (s n / i) (setq i 0) (write-line (strcat "S:BEGIN:" (itoa n)) nsf) '
        f"(repeat (min n {LIMIT}) (ns-slot s i) (setq i (1+ i))) "
        '(write-line (strcat "S:END:" (itoa i)) nsf))',
        '(progn (setq sel (ssget "_X" \'((410 . "Model")))) '
        '(if sel (ns-select sel (sslength sel)) (write-line "S:ABORT" nsf)) (princ))',
        "(defun ns-next (e) (vl-catch-all-apply 'entnext (if e (list e) nil)))",
        '(defun ns-walk (/ e i) (write-line "E:BEGIN" nsf) (setq i 0 e (ns-next nil)) '
        f"(while (and e (not (vl-catch-all-error-p e)) (< i {LIMIT})) "
        '(ns-emit "E" i e) (setq i (1+ i) e (ns-next e))) (ns-end e i))',
        '(defun ns-end (e i) (write-line (strcat (if e "E:ABORT:" "E:END:") (itoa i)) nsf))',
        "(progn (ns-walk) (princ))",
        '(progn (write-line "END" mf) (close mf) (write-line "END" nsf) (close nsf) (princ))',
    ]


def _lines(stream):
    for line in stream:
        yield line.rstrip("\r\n")


def _phase(slots, raw, phase):
    start = next(slots)
    if phase == "S":
        prefix = "S:BEGIN:"
        if not start.startswith(prefix) or not start[len(prefix) :].isdigit():
            raise ValueError("missing selection size")
        declared = int(start[len(prefix) :])
        if not 0 < declared <= LIMIT:
            raise ValueError("invalid selection size")
    elif start != "E:BEGIN":
        raise ValueError("missing traversal start")
    failures, skipped = Counter(), Counter()
    matched = 0
    for i in range(LIMIT + 1):
        line = next(slots)
        if line == f"{phase}:END:{i}":
            if phase == "S" and i != declared:
                raise ValueError("incomplete selection")
            return dict(
                visited=i,
                readable=matched,
                unreadable=sum(failures.values()),
                failures=dict(failures),
                excluded=dict(skipped),
            )
        head = f"{phase}:{i}:"
        if not line.startswith(head):
            raise ValueError("non-contiguous slot")
        state = line[len(head) :]
        if state == "OK":
            if not next(raw).startswith(phase + ":"):
                raise ValueError("missing readable observation")
            matched += 1
        elif phase == "E" and state in _EXCLUDED:
            skipped[state] += 1
        elif state in _FAILURES or (phase == "S" and state == "SSNAME_ERROR"):
            if next(raw) != "U:" + line:
                raise ValueError("missing unreadable observation")
            failures[state] += 1
        else:
            raise ValueError("unrecognized slot")
    raise ValueError("unterminated phase")


def _counts(probe):
    with (
        (probe / "slots.txt").open(encoding="ascii") as ticks,
        (probe / "observations.txt").open(encoding="ascii") as data,
    ):
        slots, raw = _lines(ticks), _lines(data)
        if next(slots).lower() != "source.dwg" or next(raw).lower() != "source.dwg":
            raise ValueError("unbound probe")
        selection = _phase(slots, raw, "S")
        traversal = _phase(slots, raw, "E")
        for stream in (slots, raw):
            if next(stream) != "END" or next(stream, None) is not None:
                raise ValueError("incomplete probe")
        return dict(selection=selection, traversal=traversal)


def _evidence(probe):
    return {
        name: checked_digest(probe / name)
        for name in ("job.scr", "slots.txt", "observations.txt", "console.log")
    }


def inspect(probe, script, read_model, survey, source_sha, truncation_sha):
    """Validate both phase boundaries *before* using the original, unfiltered parser."""
    hashes = _evidence(probe)
    counts = parsed = None
    status = "incomplete"
    try:
        if (probe / "job.scr").read_text("ascii").splitlines() != [*script, "_.QUIT", "_Y"]:
            raise ValueError("unbound probe script")
        counts = _counts(probe)
    except (ValueError, StopIteration):
        pass
    else:
        if any(item["unreadable"] for item in counts.values()):
            status = "unreadable"
        else:
            try:
                parsed = read_model(probe / "observations.txt", survey)
            except ValueError:
                status = "inconsistent"
            else:
                status = "enumerated"
    if (
        hashes != _evidence(probe)
        or checked_digest(probe.parent / "truncation.json") != truncation_sha
    ):
        raise ValueError("changed probe evidence")
    report = dict(
        schema="cader.native-entity-slots.v1",
        source_sha256=source_sha,
        truncation_sha256=truncation_sha,
        evidence=hashes,
        ordinal_base=0,
        status=status,
        counts=counts,
        ok=False,
        retry=False,
        review_only=True,
        complete_database=False,
        engineering_verified=False,
        write_authorized=False,
    )
    return report, parsed
