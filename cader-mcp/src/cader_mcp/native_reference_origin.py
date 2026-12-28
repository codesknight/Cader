"""Fixed, gapped group 10 comparisons in the same session as the quantile scan.

The observations describe compatible selection predicates only. A match with
the central region does not distinguish a missing value from an actual point.
"""

import math

from . import native_reference_bands as bands
from . import native_reference_names as names
from . import native_reference_selection as selection
from .native_failure_summary import checked_digest, record

DELTA = 0.0001
MARGIN = bands.MARGIN
BUDGET_MS = bands.BUDGET_MS
MAX_BYTES = 16 << 10
KEYS = ("X1", "X2", "Y1", "Y2")


def commands(probe):
    # ng-complete checks a bounded EOF, DONE and the current host mode.
    # nb-check then binds fresh S membership to the closed selection file.
    # Reuse the earlier paired comparison code with fresh local state, a
    # separate timer and a separate stream. Never reissue the quantile scan.
    return [
        '(defun nz-ready (/ f v) (if (setq f (open nb-file "r")) '
        "(progn (setq v (vl-catch-all-apply 'ng-complete (list f))) (close f) (eq v T))))",
        f"(defun nz-side (a) (cond ((< a {-DELTA - MARGIN:.5f}) -1) "
        f"((> a {DELTA + MARGIN:.5f}) 1) ((< (abs a) {DELTA - MARGIN:.5f}) 0)))",
        "(defun nz-support (v / a k lo mid hi) (setq lo 0 mid 0 hi 0) "
        "(foreach a v (setq k (nz-side a)) (cond ((equal k -1) (setq lo (1+ lo))) "
        "((equal k 1) (setq hi (1+ hi))) ((equal k 0) (setq mid (1+ mid))))) "
        "(nz-enough lo mid hi (length v)))",
        "(defun nz-enough (a b c n) (and (>= a 2) (> b 0) (>= c 2) (= n (+ a b c))))",
        "(defun nz-select (/ cuts) (if (and (nz-support nb-xs) (nz-support nb-ys)) "
        f"(progn (setq cuts '({-DELTA:.5f} {DELTA:.5f})) (nb-predicates cuts cuts)) "
        '(setq nm-fail "NO_CONTROL")))',
        "(defun nz-scan (/ nm-items nm-size-n nm-fail nb-xs nb-ys) (setq nm-size-n 0) "
        '(nb-check) (if (nb-time) (nz-select)) (if (nb-time) "DONE" nm-fail))',
        '(defun nz-bound () (if (and (nr-bound) (= (getvar "DBMOD") 0) '
        '(= (getvar "CMDACTIVE") 4)) (nz-scan) "UNBOUND"))',
        '(defun nz-run (/ nb-start nm-n) (setq nb-start (getvar "MILLISECS") nm-n (sslength sel)) '
        '(cond ((not (numberp nb-start)) "NO_TIMER") '
        f'((or (> nm-n {selection.LIMIT}) (> nx-i {selection.TARGET_LIMIT})) "LIMIT") '
        "(T (nz-bound))))",
        "(defun nz-body (/ r) (write-line (nm-mode) nb-out) "
        "(setq r (vl-catch-all-apply 'nz-run nil)) "
        '(write-line (if (vl-catch-all-error-p r) "ERROR" r) nb-out) '
        '(write-line (nm-mode) nb-out) (write-line "END" nb-out))',
        f'(progn (setq nz-file "{(probe / "origin.txt").as_posix()}") (princ))',
        '(defun nz-open () (if (nz-ready) (progn (setq nm-in (open nr-file "r") '
        'nb-out (open nz-file "w")) (if (and nm-in nb-out) (nz-body)))))',
        "(defun nz-once (/ nm-in nb-out) (vl-catch-all-apply 'nz-open nil) "
        "(if nm-in (vl-catch-all-apply 'close (list nm-in))) "
        "(if nb-out (vl-catch-all-apply 'close (list nb-out))))",
        "(progn (vl-catch-all-apply 'nz-once nil) (princ))",
    ]


def _check(condition):
    if not condition:
        raise ValueError("invalid near-origin evidence")


def _control(value):
    if value < -DELTA - MARGIN:
        return "1010"
    if value > DELTA + MARGIN:
        return "0101"
    if abs(value) < DELTA - MARGIN:
        return "0110"
    return ""


def _compatible(coarse, cuts, fine):
    # Intersect both sets of comparisons for one axis on this same S ordinal.
    # Unordered or non-complementary answers cannot give a positive width.
    if fine not in ("1010", "0110", "0101"):
        return False
    lo, hi = -math.inf, math.inf
    bits = coarse + fine
    for j, threshold in enumerate((*cuts, -DELTA, DELTA)):
        pair = bits[2 * j : 2 * j + 2]
        if pair == "01":
            lo = max(lo, threshold + MARGIN)
        elif pair == "10":
            hi = min(hi, threshold - MARGIN)
        else:
            return False
    # The traversal stores decimal controls. Treat a numerical sliver at
    # the boundary as unresolved, never as evidence of compatibility.
    return lo + 1e-7 < hi


def _parse(lines, selection_lines, observations, band_lines):
    _check(bands._parse(band_lines, selection_lines, observations)["status"] == "observed")
    if status := bands._status(lines):
        return dict(status=status)
    selected = [line.split(":") for line in selection_lines[7:-3]]
    expected, points = bands._samples(selected, observations)
    # Both transcripts must consume the very same slot, kind and identity
    # token in S order. A target cannot be reassigned to another window.
    _, _, previous = bands._rows(band_lines, expected, bands.KEYS)
    sizes, controls, targets = bands._rows(lines, expected, KEYS)
    patterns = [(_control(p[0]), _control(p[1])) for p in points]
    for axis in (0, 1):
        side = [p[axis] for p in patterns]
        if "" in side or "0110" not in side or min(side.count("1010"), side.count("0101")) < 2:
            return dict(status="no_control")
    good = bands._calibrated(sizes, controls, targets, [a + b for a, b in patterns])
    cuts = [bands._cuts(p[a] for p in points) for a in (0, 1)]
    x = y = near = outside = 0
    for old, new in zip(previous, targets, strict=True):
        valid_x = all(good[:2]) and _compatible(old[:6], cuts[0], new[:4])
        valid_y = all(good[2:]) and _compatible(old[6:], cuts[1], new[4:])
        x += int(valid_x)
        y += int(valid_y)
        if valid_x and valid_y:
            if new == "01100110":
                near += 1
            else:
                outside += 1
    unknown = len(targets) - near - outside
    return dict(
        status="unconfirmed" if unknown else "observed",
        controls=len(controls),
        calibrated_pairs=sum(good),
        x_known=x,
        y_known=y,
        xy_known=near + outside,
        near_origin=near,
        outside=outside,
        unknown=unknown,
    )


def observe(probe, bound):
    """Accept a verified quantile receipt from the current run only."""
    (parent, band_sha), hashes = bound
    try:
        _check(parent["result"]["status"] == "observed")
        raw_sha, raw = names._lines(probe / "origin.txt", MAX_BYTES)
        prior_sha, prior = names._lines(probe / "bands.txt", bands.MAX_BYTES)
        flags_sha, flags = names._lines(probe / "selection.txt", selection.MAX_BYTES)
        point_sha, points = names._lines(probe / "observations.txt", bands.MAX_OBSERVATIONS)
        _check(prior_sha == parent["raw_sha256"] and flags_sha == hashes["selection.txt"])
        _check(point_sha == parent["observations_sha256"])
        result = _parse(raw, flags, points, prior)
        evidence = {**hashes, "bands.json": band_sha, "origin.txt": raw_sha}
        _check(all(checked_digest(probe / key) == digest for key, digest in evidence.items()))
        record(
            probe / "origin.json",
            dict(
                schema="cader.native-reference-origin.v1",
                scope="same_process_default_layer_insert_origin_predicates",
                source_sha256=parent["source_sha256"],
                verification_sha256=parent["verification_sha256"],
                selection_sha256=parent["selection_sha256"],
                observations_sha256=point_sha,
                bands_sha256=band_sha,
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
    except (OSError, ValueError):
        return
