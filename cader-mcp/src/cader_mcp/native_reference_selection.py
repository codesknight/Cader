"""Read-only selection predicates in the independent no-fix audit process.

All masks use model selection ordinals. Healthy rows carry two booleans from
entget, never a name, handle or point. A missing selection is not a negative
answer. The host must prove the mapping and both control polarities first.
"""

import hashlib
import re

from .native_failure_summary import checked_digest, record

LIMIT = 4096
TARGET_LIMIT = 8
BUDGET_MS = 8000
MAX_BYTES = 96 << 10
FILTERS = {
    "insert": '(0 . "INSERT")',
    "not_insert": '(-4 . "<NOT") (0 . "INSERT") (-4 . "NOT>")',
    "default_layer": '(8 . "0")',
    "other_layer": '(-4 . "<NOT") (8 . "0") (-4 . "NOT>")',
    "intersection": '(0 . "INSERT") (8 . "0")',
}


def commands(probe):
    # sel and ni-ids still belong to the same pre-audit process. Keep all
    # additional PICKSETs local. No further entget on an unreadable entity.
    filters = [
        f'(defun nr-f{i} () (nr-select "{name}" \'((410 . "Model") {value})))'
        for i, (name, value) in enumerate(FILTERS.items())
    ]
    return [
        '(defun nr-mode () (write-line (strcat (getvar "DWGNAME") ":" '
        '(itoa (getvar "DBMOD")) ":" (itoa (getvar "CMDACTIVE"))) nr-out))',
        '(defun nr-time (/ n) (setq n (getvar "MILLISECS")) '
        f"(and (numberp n) (<= nr-start n (+ nr-start {BUDGET_MS}))))",
        "(defun nr-bound (/ ok p) (setq ok (and (not ni-over) (= nx-i (length ni-ids)) "
        "(= (length ni-items) (* 2 nx-i)))) (foreach p ni-ids "
        "(if (not (member (itoa (car p)) nx-seen)) (setq ok nil))) ok)",
        '(defun nr-kind (p) (cond ((vl-catch-all-error-p p) "ERROR") '
        '((null p) "NIL") ((not (eq (type p) \'PICKSET)) "TYPE") '
        "(T (itoa (sslength p)))))",
        "(defun nr-select (k f / p) (if (nr-time) (progn "
        '(setq p (vl-catch-all-apply \'ssget (list "_X" f))) '
        '(write-line (strcat "F:" k ":" (nr-kind p)) nr-out) '
        "(setq nr-sets (cons (if (eq (type p) 'PICKSET) p) nr-sets)))))",
        *filters,
        '(defun nr-member (e s / v) (cond ((null s) "-") '
        '((not (setq v (ssmemb e s))) "0") ((equal e v) "1") (T "?")))',
        '(defun nr-mask (e / s a) (setq a "") (foreach s nr-sets '
        "(setq a (strcat a (nr-member e s)))) a)",
        '(defun nr-str (s) (and (eq (type s) \'STR) (/= "" s)))',
        "(defun nr-fields (k l) (if (and (nr-str k) (nr-str l)) "
        '(strcat "C:" (if (= k "INSERT") "1" "0") (if (= l "0") "1" "0"))))',
        "(defun nr-control (e / d) (setq d (entget e)) "
        '(if (and (equal e (cdr (assoc -1 d))) (= (cdr (assoc 410 d)) "Model")) '
        "(nr-fields (cdr (assoc 0 d)) (cdr (assoc 8 d)))))",
        "(defun nr-one (i / e k r) (setq e (ssname sel (float i)) k (nx-id e) "
        'r (if (= k "UNMATCHED") (nr-control e) (strcat "T:" k))) '
        '(write-line (strcat (itoa i) ":" r ":" (nr-mask e)) nr-out))',
        "(defun nr-walk (n / i) (setq i 0 nr-sets (reverse nr-sets)) "
        "(while (and (< i n) (nr-time)) (nr-one i) (setq i (1+ i))) "
        '(if (and (= i n) (nr-time)) "DONE" "BUDGET"))',
        '(defun nr-scan (n / nr-sets) (write-line (strcat "S:" (itoa n)) nr-out) '
        "(nr-f0) (nr-f1) (nr-f2) (nr-f3) (nr-f4) "
        '(if (= (length nr-sets) 5) (nr-walk n) "BUDGET"))',
        '(defun nr-run (/ nr-start) (setq nr-start (getvar "MILLISECS")) '
        '(cond ((not (numberp nr-start)) "NO_TIMER") ((not (nr-bound)) "UNBOUND") '
        f'((or (> nx-i {TARGET_LIMIT}) (> (sslength sel) {LIMIT})) "LIMIT") '
        "(T (nr-scan (sslength sel)))))",
        "(defun nr-body (/ r) (nr-mode) (setq r (vl-catch-all-apply 'nr-run nil)) "
        '(write-line (if (vl-catch-all-error-p r) "ERROR" r) nr-out) '
        '(nr-mode) (write-line "END" nr-out))',
        f'(progn (setq nr-file "{(probe / "selection.txt").as_posix()}") (princ))',
        '(defun nr-open () (setq nr-out (open nr-file "w")) (if nr-out (nr-body)))',
        "(progn (setq nr-out nil) (vl-catch-all-apply 'nr-open nil) "
        "(if nr-out (vl-catch-all-apply 'close (list nr-out))) (princ))",
    ]


def _require(condition):
    if not condition:
        raise ValueError("invalid native selection evidence")


def _expected(probe, evidence, pairs, count):
    # Only the validated first phase of the independent S/E observation is
    # relevant. A model group classified as OTHER is still not an INSERT.
    _require(2 <= len(pairs) <= TARGET_LIMIT and len(pairs) < count <= LIMIT)
    marked = {s: token for token, (s, _) in pairs.items()}
    _require(len(marked) == len(pairs) and all(0 <= i < count for i in marked))
    path = probe / "observations.txt"
    _require(checked_digest(path) == evidence[path.name])
    result = []
    with path.open(encoding="ascii") as stream:
        _require(stream.readline(32).rstrip("\r\n").lower() == "source.dwg")
        for i in range(count):
            row = stream.readline(96).rstrip("\r\n")
            if i in marked:
                _require(row == f"U:S:{i}:ENTGET_NIL")
                result.append(("T", marked[i]))
            else:
                _require(re.fullmatch(r"S:[0-9A-F]{1,16}:[A-Z0-9]+", row))
                result.append(("C", "1" if row.endswith(":INSERT") else "0"))
        _require(stream.readline(96).startswith(("E:", "U:E:")))
    _require(checked_digest(path) == evidence[path.name])
    return result


def _parse(lines, expected):
    _require(len(lines) >= 4 and lines[-1] == "END")
    _require(lines[0].lower() == lines[-2].lower() == "source.dwg:0:4")
    if lines[-3] in {"NO_TIMER", "UNBOUND", "LIMIT", "BUDGET", "ERROR"}:
        return dict(status=lines[-3].lower())
    count = len(expected)
    _require(lines[-3] == "DONE" and lines[1] == f"S:{count}" and count <= LIMIT)
    _require(len(lines) == count + 5 + len(FILTERS))
    declared = []
    for name, line in zip(FILTERS, lines[2:7], strict=True):
        tag, key, size = line.split(":")
        _require((tag, key) == ("F", name))
        if size in ("NIL", "ERROR", "TYPE"):
            declared.append(size)
        else:
            _require(re.fullmatch(r"[1-9][0-9]{0,3}", size) and int(size) <= count)
            declared.append(int(size))
    controls, targets = [], []
    for i, ((phase, known), line) in enumerate(zip(expected, lines[7:-3], strict=True)):
        ordinal, kind, detail, mask = line.split(":")
        _require((ordinal, kind) == (str(i), phase) and len(mask) == 5)
        _require(
            all(
                bit in ("01" if isinstance(n, int) else "-")
                for n, bit in zip(declared, mask, strict=True)
            )
        )
        if kind == "T":
            _require(detail == known)
            targets.append(mask)
        else:
            _require(re.fullmatch(known + r"[01]", detail))
            a, b = detail
            bits = a + str(1 - int(a)) + b + str(1 - int(b)) + str(int(a == b == "1"))
            controls.append((mask, bits))
    _require(controls and 2 <= len(targets) <= TARGET_LIMIT)
    return _assess(declared, controls, targets)


def _assess(declared, controls, targets):
    masks = [mask for mask, _ in controls] + targets
    positive = [sum(bits[j] == "1" for _, bits in controls) for j in range(5)]

    def state(j):
        size = declared[j]
        if not 0 < positive[j] < len(controls):
            return "missing_control"
        if not isinstance(size, int):
            return "no_pickset"
        if sum(mask[j] == "1" for mask in masks) != size:
            return "count_mismatch"
        if any(mask[j] != bits[j] for mask, bits in controls):
            return "control_mismatch"
        return "calibrated"

    states = [state(j) for j in range(5)]
    result = {}
    for j, key in ((0, "insert"), (2, "default_layer")):
        if states[j] == states[j + 1] == "calibrated":
            if all(mask[j] != mask[j + 1] for mask in targets):
                result[key] = sum(mask[j] == "1" for mask in targets)
            else:
                states[j] = states[j + 1] = "target_conflict"
    if len(result) == 2 and states[4] == "calibrated":
        if all((mask[4] == "1") == (mask[0] == mask[2] == "1") for mask in targets):
            result["intersection"] = sum(mask[4] == "1" for mask in targets)
        else:
            result.clear()
            states[4] = "target_conflict"
    return dict(
        status="confirmed" if len(result) == 3 else "partial" if result else "unconfirmed",
        controls=len(controls),
        positive_controls=dict(zip(FILTERS, positive, strict=True)),
        selections=dict(zip(FILTERS, declared, strict=True)),
        checks=dict(zip(FILTERS, states, strict=True)),
        target_matches=result,
    )


def observe(probe, verified, evidence, pairs, count):
    """Optional only. Never feed selection results back into the identity chain."""
    proof, verification_sha = verified
    path = probe / "selection.txt"
    try:
        raw = checked_digest(path, MAX_BYTES)
        with path.open("rb") as stream:
            payload = stream.read(MAX_BYTES + 1)
        _require(len(payload) <= MAX_BYTES and hashlib.sha256(payload).hexdigest() == raw)
        lines = payload.decode("ascii").replace("\r\n", "\n").split("\n")
        _require(lines.pop() == "")
        _require(len(pairs) == proof["matched_identifiers"])
        expected = _expected(probe, evidence, pairs, count)
        result = _parse(lines, expected)
        _require(
            checked_digest(path, MAX_BYTES) == raw
            and checked_digest(probe / "verification.json") == verification_sha
            and checked_digest(probe / "entity-identity.json")
            == proof["independent_identity_sha256"]
            and all(checked_digest(probe / k) == v for k, v in evidence.items())
        )
        report = record(
            probe / "selection.json",
            dict(
                schema="cader.native-reference-selection.v1",
                scope="same_process_model_selection_membership",
                source_sha256=proof["source_sha256"],
                verification_sha256=verification_sha,
                raw_sha256=raw,
                script_sha256=evidence["job.scr"],
                target_count=len(pairs),
                result=result,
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
        return report, {
            **evidence,
            "selection.txt": raw,
            "verification.json": verification_sha,
            "entity-identity.json": proof["independent_identity_sha256"],
        }
    except (OSError, ValueError):
        return
