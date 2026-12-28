"""Optional same-session group 10 membership, restricted to default-layer INSERTs.

The thresholds are derived in the native process. The existing E walk gives
an independent baseline for readable controls. No point, threshold, name, or
handle is added to the program, transcript, or report.
"""

import math
import re

from . import native_reference_names as names
from . import native_reference_selection as selection
from .native_failure_summary import checked_digest, record

BUDGET_MS = 12000
MAX_ITEMS = names.MAX_ITEMS
MAX_BYTES = 32 << 10
MAX_OBSERVATIONS = 2 << 20
GAP = 0.0001
MARGIN = 0.00001
BOUND = 100000000
KEYS = ("X1", "X2", "X3", "Y1", "Y2", "Y3")
_MASKS = {"00": "01010", "01": "01100", "10": "10010", "11": "10101"}
_NUMBER = re.compile(r"-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")


def commands(probe):
    # nm-* stream helpers validate the completed selection transcript again
    # against the current S slots. All their mutable state is local here.
    return [
        '(defun nb-time (/ n) (setq n (getvar "MILLISECS")) '
        f"(if (not (and (numberp n) (<= nb-start n (+ nb-start {BUDGET_MS - 200})))) "
        '(setq nm-fail "BUDGET")) (not nm-fail))',
        # Keep duplicates in both ordered multisets. Cap insertion work before
        # adding to them. The source supplied no point for an unreadable slot.
        "(defun nb-add (v xs / rev) (while (and xs (< (car xs) v)) "
        "(setq rev (cons (car xs) rev) xs (cdr xs))) (setq xs (cons v xs)) "
        "(while rev (setq xs (cons (car rev) xs) rev (cdr rev))) xs)",
        f"(defun nb-valid (v) (and (numberp v) (< (abs (float v)) {BOUND}.0)))",
        "(defun nb-point (p) (if (and (nb-valid (car p)) (nb-valid (cadr p))) "
        "(setq nb-xs (nb-add (car p) nb-xs) nb-ys (nb-add (cadr p) nb-ys)) "
        '(setq nm-fail "NO_CONTROL")))',
        "(defun nb-normal (i e d / k m) (setq k (nr-fields (cdr (assoc 0 d)) (cdr (assoc 8 d))) "
        "m (nm-mask k)) (nm-match i k m) (nm-count m) "
        '(if (= k "C:11") (progn (nm-store i e k) (if (nb-time) (nb-point (cdr (assoc 10 d)))))))',
        "(defun nb-slot (i / e k d) (setq e (ssname sel (float i)) k (nx-id e)) "
        '(if (/= k "UNMATCHED") (nm-target i e k) (nb-healthy i e (entget e))))',
        "(defun nb-healthy (i e d) (if (and (equal e (cdr (assoc -1 d))) "
        '(= "Model" (cdr (assoc 410 d)))) (nb-normal i e d) (setq nm-fail "UNBOUND")))',
        "(defun nb-check (/ h i nm-a nm-b nm-c nm-seen) "
        "(setq i 0 nm-a 0 nm-b 0 nm-c 0 h (nm-head)) "
        "(while (and (< i nm-n) (nb-time)) (nb-slot i) (setq i (1+ i))) "
        "(if (nb-time) (nm-tail h)))",
        # Minimise |4*j-q*n|, breaking ties towards the lower rank. A cut
        # must lie between well-separated observations, never on a control.
        "(defun nb-gap (a b i / d) (setq d (abs (- (* 4 i) nb-rank))) "
        f"(if (and (> (- b a) {GAP:.5f}) (or (null nb-best) (< d nb-best))) "
        "(setq nb-best d nb-index i nb-mid (/ (+ a b) 2.0))))",
        "(defun nb-cut (v q / nb-best nb-index nb-mid nb-rank i) "
        "(setq i 1 nb-rank (* q (length v))) (while (cdr v) (nb-gap (car v) (cadr v) i) "
        "(setq v (cdr v) i (1+ i))) (if nb-index (cons nb-index nb-mid)))",
        "(defun nb-zones (a b c n) (if (and a b c (<= 2 (car a)) (<= (+ 2 (car a)) (car b)) "
        "(<= (+ 2 (car b)) (car c)) (<= (+ 2 (car c)) n)) "
        "(list (cdr a) (cdr b) (cdr c))))",
        "(defun nb-cuts (v) (nb-zones (nb-cut v 1) (nb-cut v 2) (nb-cut v 3) (length v)))",
        # Exclude a strip around each cut. Orthogonal components are ignored
        # explicitly. Both halves are separate native selections, never NOT.
        "(defun nb-filter (axis op v / p tag) "
        '(if (= axis "X") (setq p (list v 0.0 0.0) tag (strcat op ",*,*")) '
        '(setq p (list 0.0 v 0.0) tag (strcat "*," op ",*"))) '
        '(append \'((410 . "Model") (0 . "INSERT") (8 . "0")) (list (cons -4 tag) (cons 10 p))))',
        "(defun nb-pick (axis op v) (if (nb-time) "
        '(vl-catch-all-apply \'ssget (list "_X" (nb-filter axis op v)))))',
        "(defun nb-pack (key p q) "
        '(write-line (strcat "F:" key ":" (nr-kind p) ":" (nr-kind q)) nb-out) '
        "(setq nr-sets (cons (nm-set q) (cons (nm-set p) nr-sets))))",
        "(defun nb-axis (axis cuts / i v) (setq i 0) "
        "(foreach v cuts (setq i (1+ i)) (if (nb-time) (nb-pack (strcat axis (itoa i)) "
        f'(nb-pick axis "<" (- v {MARGIN:.5f})) (nb-pick axis ">=" (+ v {MARGIN:.5f}))))))',
        "(defun nb-emit (/ p) (setq nr-sets (reverse nr-sets)) "
        "(foreach p (reverse nm-items) (if (nb-time) "
        "(write-line (strcat (cadr p) (nr-mask (car p))) nb-out))))",
        "(defun nb-predicates (x y / nr-sets) (if (and x y) "
        '(progn (nb-axis "X" x) (nb-axis "Y" y) (if (nb-time) (nb-emit))) '
        '(setq nm-fail "NO_CONTROL")))',
        "(defun nb-scan (/ nm-items nm-size-n nm-fail nb-xs nb-ys) (setq nm-size-n 0) "
        "(nb-check) (if (nb-time) (nb-predicates (nb-cuts nb-xs) (nb-cuts nb-ys))) "
        '(if (nb-time) "DONE" nm-fail))',
        '(defun nb-run (/ nb-start nm-n) (setq nb-start (getvar "MILLISECS") nm-n (sslength sel)) '
        '(cond ((not (numberp nb-start)) "NO_TIMER") '
        f'((or (> nm-n {selection.LIMIT}) (> nx-i {selection.TARGET_LIMIT})) "LIMIT") '
        "(T (nb-bound))))",
        '(defun nb-bound () (if (and (nr-bound) (= (getvar "DBMOD") 0) '
        '(= (getvar "CMDACTIVE") 4)) (nb-scan) "UNBOUND"))',
        "(defun nb-body (/ r) (write-line (nm-mode) nb-out) "
        "(setq r (vl-catch-all-apply 'nb-run nil)) "
        '(write-line (if (vl-catch-all-error-p r) "ERROR" r) nb-out) '
        '(write-line (nm-mode) nb-out) (write-line "END" nb-out))',
        f'(progn (setq nb-file "{(probe / "bands.txt").as_posix()}") (princ))',
        '(defun nb-open () (setq nm-in (open nr-file "r") nb-out (open nb-file "w")) '
        "(if (and nm-in nb-out) (nb-body)))",
        "(defun nb-once (/ nm-in nb-out) (vl-catch-all-apply 'nb-open nil) "
        "(if nm-in (vl-catch-all-apply 'close (list nm-in))) "
        "(if nb-out (vl-catch-all-apply 'close (list nb-out))))",
        "(progn (vl-catch-all-apply 'nb-once nil) (princ))",
    ]


def _check(condition):
    if not condition:
        raise ValueError("invalid default layer predicate evidence")


def _cuts(samples):
    data = sorted(samples)
    n = len(data)
    choices = [i for i in range(1, n) if data[i] - data[i - 1] > GAP]
    _check(len(choices) >= 3)
    indices = [min(choices, key=lambda i: abs(4 * i - q * n)) for q in (1, 2, 3)]
    _check(all(b - a >= 2 for a, b in zip([0, *indices], [*indices, n], strict=True)))
    return [(data[i - 1] + data[i]) / 2 for i in indices]


def _samples(selected, observations):
    # Reconstruct only the calibrated default layer controls via the independent
    # E traversal. The S and E orders need not agree.
    n = len(selected)
    _check(0 < n <= selection.LIMIT and len(observations) == 2 * n + 2)
    _check(observations[0].lower() == "source.dwg" and observations[-1] == "END")
    controls, targets = {}, {}
    expected, readable = [], {}
    for i, (prior, row) in enumerate(zip(selected, observations[1 : n + 1], strict=True)):
        ordinal, role, key, mask = prior
        _check(ordinal == str(i))
        if role == "T":
            _check(row == f"U:S:{i}:ENTGET_NIL" and mask == "10101")
            _check(re.fullmatch("0|[1-9][0-9]?", key) and key not in targets)
            targets[key] = i
        else:
            phase, handle, kind = row.split(":")
            _check(phase == "S" and role == "C" and handle not in readable)
            _check(re.fullmatch("[1-9A-F][0-9A-F]{0,15}", handle))
            _check(_MASKS.get(key) == mask and (kind == "INSERT") == (key[0] == "1"))
            readable[handle] = kind
            if mask == "10101":
                _check(key == "11")
                controls[handle] = None
        if mask == "10101":
            expected.append((ordinal, role, key))
    _check(2 <= len(targets) <= selection.TARGET_LIMIT and len(expected) <= MAX_ITEMS)
    missing = []
    for row in observations[n + 1 : -1]:
        phase, handle, kind, detail = row.split(":")
        if phase == "U":
            _check(handle == "E" and detail == "ENTGET_NIL")
            _check(re.fullmatch("0|[1-9][0-9]{0,5}", kind))
            _check(not missing or int(kind) > missing[-1])
            missing.append(int(kind))
            continue
        _check(phase == "E" and readable.pop(handle, None) == kind)
        if handle in controls:
            point = detail.split(",", 3)
            _check(len(point) == 3 and all(len(v) <= 64 and _NUMBER.fullmatch(v) for v in point))
            values = tuple(map(float, point))
            _check(all(math.isfinite(v) and abs(v) < BOUND for v in values[:2]))
            _check(math.isfinite(values[2]))
            controls[handle] = values
    _check(not readable and len(missing) == len(targets))
    return expected, list(controls.values())


def _baseline(selected, observations):
    expected, points = _samples(selected, observations)
    cuts = [_cuts(p[a] for p in points) for a in (0, 1)]
    patterns = []
    for point in points:
        bits = ""
        for axis, axis_cuts in enumerate(cuts):
            for t in axis_cuts:
                _check(abs(point[axis] - t) > MARGIN)
                bits += "10" if point[axis] < t else "01"
        patterns.append(bits)
    return expected, patterns


def _calibrated(sizes, controls, targets, patterns):
    masks = controls + targets

    def calibrated(j):
        for k in (2 * j, 2 * j + 1):
            actual = [m[k] for m in controls]
            if actual != [p[k] for p in patterns] or min(actual.count("1"), actual.count("0")) < 2:
                return False
            if sizes[k] != sum(m[k] == "1" for m in masks):
                return False
        return True

    return [calibrated(i) for i in range(len(sizes) // 2)]


def _assess(sizes, controls, targets, patterns):
    good = _calibrated(sizes, controls, targets, patterns)
    # A band is monotone in increasing cut order. Both hits, neither hit
    # (including a margin case), and a non-monotone answer remain unknown.
    legal = {"01" * j + "10" * (3 - j) for j in range(4)}
    x = [all(good[:3]) and m[:6] in legal for m in targets]
    y = [all(good[3:]) and m[6:] in legal for m in targets]
    both = sum(a and b for a, b in zip(x, y, strict=True))
    return dict(
        status="observed" if both == len(targets) else "unconfirmed",
        controls=len(controls),
        calibrated_pairs=sum(good),
        x_known=sum(x),
        y_known=sum(y),
        xy_known=both,
        unknown=len(targets) - both,
    )


def _status(lines):
    _check(len(lines) >= 4 and lines[-1] == "END")
    _check(lines[0].lower() == lines[-2].lower() == "source.dwg:0:4")
    if lines[-3] in {"NO_TIMER", "UNBOUND", "LIMIT", "BUDGET", "ERROR", "NO_CONTROL"}:
        return lines[-3].lower()
    _check(lines[-3] == "DONE")


def _rows(lines, expected, keys):
    start = 1 + len(keys)
    _check(len(lines) == len(expected) + start + 3)
    sizes = []
    for name, header in zip(keys, lines[1:start], strict=True):
        tag, key, low, high = header.split(":")
        _check(tag == "F" and key == name)
        for size in (low, high):
            if size in ("NIL", "ERROR", "TYPE"):
                sizes.append(None)
            else:
                _check(re.fullmatch("[1-9][0-9]{0,2}", size) and int(size) <= len(expected))
                sizes.append(int(size))
    controls, targets = [], []
    for meta, row in zip(expected, lines[start:-3], strict=True):
        ordinal, role, key, mask = row.split(":")
        _check((ordinal, role, key) == meta and len(mask) == len(sizes))
        _check(all(bit in ("-" if n is None else "01") for bit, n in zip(mask, sizes, strict=True)))
        (targets if role == "T" else controls).append(mask)
    return sizes, controls, targets


def _parse(lines, selection_lines, observations):
    if status := _status(lines):
        return dict(status=status)
    selected = [line.split(":") for line in selection_lines[7:-3]]
    expected, patterns = _baseline(selected, observations)
    return _assess(*_rows(lines, expected, KEYS), patterns)


def observe(probe, bound):
    """Consume only this run's selection receipt, independently of name probes."""
    (parent, selection_sha), hashes = bound
    try:
        selected = parent["result"]
        _check(selected["status"] == "confirmed")
        _check(
            selected["target_matches"]
            == dict.fromkeys(("insert", "default_layer", "intersection"), parent["target_count"])
        )
        raw_sha, raw = names._lines(probe / "bands.txt", MAX_BYTES)
        flags_sha, flags = names._lines(probe / "selection.txt", selection.MAX_BYTES)
        point_sha, points = names._lines(probe / "observations.txt", MAX_OBSERVATIONS)
        _check(flags_sha == parent["raw_sha256"] and point_sha == hashes["observations.txt"])
        result = _parse(raw, flags, points)
        evidence = {**hashes, "selection.json": selection_sha, "bands.txt": raw_sha}
        _check(all(checked_digest(probe / key) == digest for key, digest in evidence.items()))
        report = record(
            probe / "bands.json",
            dict(
                schema="cader.native-reference-bands.v1",
                scope="same_process_default_layer_insert_group10_predicates",
                source_sha256=parent["source_sha256"],
                verification_sha256=parent["verification_sha256"],
                selection_sha256=selection_sha,
                observations_sha256=point_sha,
                script_sha256=parent["script_sha256"],
                raw_sha256=raw_sha,
                target_count=parent["target_count"],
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
        return report, evidence
    except (OSError, ValueError):
        return
