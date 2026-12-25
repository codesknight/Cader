"""Pin an already verified AutoCAD layout for a local, additive print trial."""

import json
import shutil
from pathlib import Path

from .corpus_audit import digest
from .sheet_plot_calibration import stable_window
from .small_replay import read


def pin(plan, baseline, trial, edits, *, spaced_proof=False, inclined_proof=False):
    """Check every untouched entity, including order, before replacing the prefix."""
    from .local_vectors import _index, _owned
    from .sheet_spotter import isolate_rules

    ink, _, solved, hashes = baseline
    boxes = plan["label_targets"]
    n = len(boxes)
    if solved["label_targets"] != boxes or solved["entities"][n:] != plan["entities"][n:]:
        raise ValueError("changed baseline geometry")
    cuts = set()
    if edits:
        clean = isolate_rules(ink)
        index = _index(plan["entities"])
        for i, edit in enumerate(edits, n):
            if edit.get("witness") == "ruled":
                raise ValueError("measurement only")
            if inclined_proof:
                from .inclined_proof import validate_edit

                if spaced_proof:
                    raise ValueError("mixed proof profiles")
                validate_edit(edit)
            elif edit.get("witness") == "inclined":
                raise ValueError("unmarked inclined trial")
            if spaced_proof:
                from .spaced_proof import validate_label

                if (
                    edit.get("witness") != "spaced"
                    or edit.get("contact") is not False
                    or "arbitration" in edit
                ):
                    raise ValueError("invalid spacing witness")
                validate_label(edit["label"], edit["box"])
            elif edit.get("witness") == "spaced":
                raise ValueError("unmarked spacing trial")
            status, ids = _owned(
                ink,
                clean,
                plan["entities"],
                index,
                edit["box"],
                dense="arbitration" in edit or spaced_proof or inclined_proof,
                flat=edit.get("arbitration", {}).get("weight_checked", False),
            )
            if status != "trial" or cuts.intersection(ids) or edit["index"] != i:
                raise ValueError("unowned local stroke")
            cuts.update(ids)
    entities = plan["entities"][:n] + [{"rotation": 0, **e["label"]} for e in edits]
    entities.extend(row for i, row in enumerate(plan["entities"]) if i >= n and i not in cuts)
    expected = dict(plan, entities=entities, label_targets=boxes + [e["box"] for e in edits])
    if {**trial, "prior_plot": None} != {**expected, "prior_plot": None}:
        raise ValueError("unexpected change outside local splice")
    return dict(before=hashes, labels=solved["entities"][:n], added=len(edits), removed=len(cuts))


def apply(data, lock, sha, size):
    """Apply only measured typesetting to the original labels. No code or file paths."""
    labels = lock["labels"]
    n = len(labels)
    if (
        lock["batch"] != sha
        or lock["before"]["source"] != data["source"]["sha256"]
        or n + lock["added"] != len(data["label_targets"])
        or n > len(data["entities"])
    ):
        raise ValueError("stale frozen render")
    window = lock["window"]
    stable_window(size, None, window)
    if window is None:
        raise ValueError("missing frozen window")
    for original, solved in zip(data["entities"][:n], labels, strict=True):
        if (
            original["type"] not in ("TEXT", "MTEXT")
            or solved["type"] not in (original["type"], "MTEXT")
            or any(original[k] != solved[k] for k in ("layer", "value"))
            or original.get("rotation", 0) != solved.get("rotation", 0)
        ):
            raise ValueError("frozen content mismatch")
    data["entities"][:n] = labels
    return tuple(window)


def _bound(baseline, experiment, item):
    """Derive the complete lock only from an independent, reopened baseline and a local splice."""
    from .sheet_layout_audit import receipt

    key = item["id"]
    original = baseline / "final"
    prior = receipt(baseline, key)
    raw = read(original / (key + ".cad.json"))
    report = read(original / "acceptance" / key / "native/report.json")
    if raw["source"] != item or "frozen" in report:
        raise ValueError("first-generation baseline required")
    selected = experiment or original
    batch = selected / (key + ".cad.json")
    trial = read(batch)
    edits = []
    spaced = False
    inclined = False
    if experiment is not None:
        trace = read(experiment / (key + ".receipt.json"))
        checks = read(experiment / (key + ".verified.json"))
        spaced = trace.get("engine") == "spaced-proof-v1"
        inclined = trace.get("engine") == "inclined-proof-v1"
        if (spaced or inclined) and (
            trace.get("delivery") is not False
            or checks.get("delivery") is not False
            or checks.get("content_review_required") is not True
            or checks.get("receipt") != digest(experiment / (key + ".receipt.json"))
            or checks.get("safe") is not True
            or checks.get("issues") != []
        ):
            raise ValueError("unbound inclined proof" if inclined else "unbound spaced proof")
        preview_only = checks.get("round_cap_preview") and checks["issues"] == ["outside"]
        if (
            (not preview_only and (not checks["safe"] or checks["issues"]))
            or checks["added"] != trace["added"]
            or trace["source"] != item
            or trace["prior"][".cad.json"] != prior[3]["batch"]
            or any(
                digest(experiment / (key + ext)) != trace["files"][ext]
                for ext in (".cad.json", ".text.json", ".metrics.json", ".semantic.json", ".dxf")
            )
        ):
            raise ValueError("unverified local trial")
        edits = read(experiment / (key + ".text.json"))["recovery"]["coexist"]["accepted"]
        if not edits or len(edits) != checks["added"]:
            raise ValueError("changed edit count")
    lock = pin(raw, prior, trial, edits, spaced_proof=spaced, inclined_proof=inclined)
    calibration = report["calibration"]
    lock.update(
        batch=digest(batch),
        window=calibration["proposed"] if calibration["accepted"] else [0, 0, 0],
    )
    apply(trial, lock, lock["batch"], prior[0].shape[::-1])
    root = (Path.cwd() / ".cader/runs").resolve(strict=True)
    lock["baseline"] = baseline.resolve(strict=True).relative_to(root).as_posix()
    lock["experiment"] = (
        experiment.resolve(strict=True).relative_to(root).as_posix() if experiment else None
    )
    return lock


def validate(lock, item):
    """Re-derive the state at dispatch. Never accept a caller-provided layout on its own."""
    root = (Path.cwd() / ".cader/runs").resolve(strict=True)

    def directory(name):
        if not name or Path(name).anchor or ".." in Path(name).parts or ":" in name:
            raise ValueError("invalid private render directory")
        folder = (root / name).resolve(strict=True)
        if not folder.is_relative_to(root):
            raise ValueError("external render directory")
        return folder

    baseline = directory(lock["baseline"])
    experiment = directory(lock["experiment"]) if lock["experiment"] else None
    if _bound(baseline, experiment, item) != lock:
        raise ValueError("unverified frozen layout")


def stage(baseline, experiment, destination, item):
    """Stage a private series directory. Use experiment=None for an unmodified control."""
    key = item["id"]
    lock = _bound(baseline, experiment, item)
    selected = experiment or baseline / "final"
    destination.mkdir()
    inputs, final = destination / "inputs", destination / "final"
    inputs.mkdir()
    final.mkdir()
    shutil.copyfile(baseline / "inputs" / (key + ".png"), inputs / (key + ".png"))
    (inputs / "manifest.jsonl").write_text(json.dumps(item) + "\n")
    for ext in (".cad.json", ".metrics.json", ".semantic.json"):
        shutil.copyfile(selected / (key + ext), final / (key + ext))
    (final / (key + ".freeze.json")).write_text(json.dumps(lock))
    return lock["added"]


def restore(native, data, report):
    path = native / "frozen.json"
    if (
        digest(path) != report["frozen"]["sha256"]
        or report["correction_passes"]
        or any(report[k] for k in ("retained", "corrected", "proposed"))
        or "typeset" in report
    ):
        raise ValueError("changed frozen receipt")
    lock = read(path)
    apply(data, lock, report["batch_sha256"], None)
    if report["calibration"]["proposed"] != lock["window"] or report["frozen"]["existing"] != len(
        lock["labels"]
    ):
        raise ValueError("changed print window")
    return lock["before"]


def inspect_trial(baseline, experiment, trial, item):
    """Separate a local print win from authorization to deliver a drawing."""
    from .local_proof import measure
    from .sheet_layout_audit import receipt

    key = item["id"]
    prior = receipt(baseline, key)
    after = receipt(trial, key)
    if after[3].get("frozen") != prior[3]:
        raise ValueError("unrelated frozen trial")
    local = measure(prior, after, experiment, item)
    return verdict(local, read(experiment / (key + ".verified.json")))


def verdict(local, geometry):
    stable = not local["outside"] and not local["existing_changes"]
    winners = [
        v["window"]
        for v in local["rows"]
        if stable and v["keep"] and not v["spill"] and v.get("propose")
    ]
    passed = (
        bool(winners)
        and len(winners) == len(local["rows"]) == geometry["added"]
        and (
            geometry["safe"]
            and not geometry["issues"]
            and all(
                b >= a for a, b in zip(local["before_score"], local["after_score"], strict=True)
            )
        )
    )
    return dict(local=local, reprint=winners, print_pass=passed, delivery=False)
