"""Name predicates for INSERTs across all model layers, never paper space.

The earlier default-layer experiment keeps its own script, ordinals and
receipt. The only bridge between the two local name sets is the common S
slot of each readable control. Names never enter either receipt.
"""

from . import native_reference_names as names
from . import native_reference_selection as selection
from .native_failure_summary import checked_digest, record

MAX_CLASSES = 16
MAX_ITEMS = 1024
MAX_BYTES = 64 << 10
BUDGET_MS = 12000


def commands(probe):
    # Only rename symbols in fixed, path-free definitions, never user data.
    forms = names._forms(all_layers=True, classes=MAX_CLASSES, items=MAX_ITEMS, budget=BUDGET_MS)
    # A previous incomplete run, including a time limit, is not a reason to
    # try a wider selection. Read only the bounded, just-closed transcript.
    cap = names.MAX_ITEMS + names.MAX_CLASSES + 5
    return [
        *(line.replace("nm-", "ng-") for line in forms),
        "(defun ng-complete (f / x y z r i) (setq i 0) "
        f"(while (and (<= i {cap}) (setq r (read-line f))) "
        "(setq x y y z z r i (1+ i))) "
        f'(and (<= i {cap}) (equal x "DONE") (equal y (ng-mode)) (equal z "END")))',
        '(defun ng-ready (/ f v) (if (setq f (open nm-file "r")) '
        "(progn (setq v (vl-catch-all-apply 'ng-complete (list f))) (close f) (eq v T))))",
        f'(progn (setq ng-file "{(probe / "model-names.txt").as_posix()}") (princ))',
        "(defun ng-open () (if (ng-ready) (progn "
        '(setq ng-in (open nr-file "r") ng-out (open ng-file "w")) '
        "(if (and ng-in ng-out) (ng-body)))))",
        "(progn (setq ng-in nil ng-out nil) (vl-catch-all-apply 'ng-open nil) "
        "(if ng-in (vl-catch-all-apply 'close (list ng-in))) "
        "(if ng-out (vl-catch-all-apply 'close (list ng-out))) (princ))",
    ]


def _check(condition):
    if not condition:
        raise ValueError("invalid all-layer name evidence")


def _slots(lines, classes):
    # The shared parser has already checked row order and unique S ordinals.
    return {
        s: (role, key, bits)
        for s, role, key, bits in (row.split(":") for row in lines[2 + classes : -3])
    }


def _align(default, model):
    forward, reverse = {}, {}
    for slot, (role, key, _) in default.items():
        _check(slot in model and model[slot][0] == role)
        other = model[slot][1]
        if role == "T" or "-" in (key, other):
            _check(key == other)
        else:
            _check(
                forward.setdefault(key, other) == other and reverse.setdefault(other, key) == key
            )
    for slot, (role, _, bits) in default.items():
        if role == "T":
            # The same audited ENAME must return the same answer for each
            # shared name. An extra predicate may never hide a contradiction.
            for old, new in forward.items():
                i, j = 2 * int(old), 2 * int(new)
                _check(bits[i : i + 2] == model[slot][2][j : j + 2])
    return len(forward)


def _parse(lines, selection_lines, default_lines):
    earlier = names._parse(default_lines, selection_lines)
    _check(earlier["status"] == "observed")
    result = names._parse(
        lines, selection_lines, all_layers=True, max_classes=MAX_CLASSES, max_items=MAX_ITEMS
    )
    if "classes" not in result:
        return result
    shared = _align(_slots(default_lines, earlier["classes"]), _slots(lines, result["classes"]))
    _check(shared == earlier["classes"])
    return dict(result, default_classes=shared, additional_classes=result["classes"] - shared)


def observe(probe, bound):
    """Consume only the default report and hashes returned by this invocation."""
    (default, default_sha), hashes = bound
    try:
        _check(default["result"]["status"] == "observed")
        selection_sha, rows = names._lines(probe / "selection.txt", selection.MAX_BYTES)
        prior_sha, prior = names._lines(probe / "names.txt", names.MAX_BYTES)
        _check(selection_sha == hashes["selection.txt"] and prior_sha == default["raw_sha256"])
        _check(names._parse(prior, rows) == default["result"])
        sha, raw = names._lines(probe / "model-names.txt", MAX_BYTES)
        result = _parse(raw, rows, prior)
        evidence = {**hashes, "names.json": default_sha, "model-names.txt": sha}
        _check(all(checked_digest(probe / k) == digest for k, digest in evidence.items()))
        record(
            probe / "model-names.json",
            dict(
                schema="cader.native-model-names.v1",
                scope="same_process_all_model_insert_name_predicates",
                source_sha256=default["source_sha256"],
                verification_sha256=default["verification_sha256"],
                selection_sha256=default["selection_sha256"],
                names_sha256=default_sha,
                raw_sha256=sha,
                script_sha256=default["script_sha256"],
                target_count=default["target_count"],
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
