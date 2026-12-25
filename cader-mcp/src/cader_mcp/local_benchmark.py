"""Offline trial batch, layout competition and post-reopen evaluation.

A separate, explicitly authorized live-smoke run creates each proof. Only the
assessment step can open benchmark references. No automatic CAD dispatch.
"""

import argparse
import json
from pathlib import Path

import cv2

from .local_proof import measure, retry, select
from .local_trial import freeze, predict, replay
from .sheet_benchmark import load_sheet
from .sheet_layout_audit import receipt
from .sheet_series import manifest
from .small_compensate import compensate, load_model
from .small_guard import verify
from .small_replay import read
from .small_staged import MODEL


def prior_window(baseline, key):
    info = read(baseline / "final" / "acceptance" / key / "native" / "report.json")["calibration"]
    return info["proposed"] if info["accepted"] else None


def content_audit(before, after, reference):
    """Score additions independently. A relative print win cannot prove the OCR."""
    from .sheet_diagnostics import diagnose

    n = len(before["label_targets"])
    targets = after["label_targets"]
    assigned = {}
    diagnose(reference, after["entities"][: len(targets)], targets, assignments=assigned)
    by_entity = {i: status for status, i in assigned.values()}
    return [by_entity.get(i, "no_reference") for i in range(n, len(targets))]


def acceptance(issues, audit):
    """Never trade an uncertain character or displaced anchor for a cleaner print."""
    content = bool(audit) and all(s == "strict" for s in audit)
    return dict(
        needs_review=bool(issues) or not content,
        print_verdict="hold" if issues else "relative_pass",
        all_added_strict=content,
        verdict="relative_pass" if content and not issues else "hold",
        delivery=False,
    )


def evaluate(
    inputs, prior, predictions, baseline, experiment, reopened, reference, item, model=None
):
    from .sheet_joint import compare
    from .small_joint_verify import decision

    key = item["id"]
    calibration = load_model(model, item["sha256"]) if model else None
    checks = verify(
        inputs, prior, predictions, experiment, item, calibration=calibration, require_local=True
    )
    before = receipt(baseline, key)
    after = receipt(reopened, key)
    if "prior_plot" in after[2] and after[2]["prior_plot"] != prior_window(baseline, key):
        raise ValueError("unbound prior print window")
    local = measure(before, after, experiment, item)
    truth = read(reference / (key + ".json"))
    audit = content_audit(before[2], after[2], truth)
    joint = compare(
        item["sha256"],
        before,
        after,
        truth,
    )
    issues = decision(checks, joint, local["rows"])
    if local["existing_changes"]:
        issues.append("existing_text")
    if local["outside"]:
        issues.append("print_outside")
    return dict(
        source=item,
        added_content=audit,
        checks=checks,
        local=local,
        joint=joint,
        issues=issues,
        **acceptance(issues, audit),
    )


def variant(
    inputs, prior, predictions, output, item, model, *, baseline=None, variants=(), recheck=False
):
    """Freeze the translation-only experiment or one independent reprint of local winners."""
    key = item["id"]
    ink = load_sheet(inputs, item)
    old = read(prior / (key + ".cad.json"))
    records = read(prior / (key + ".json"))
    text = read(prior / (key + ".text.json"))
    packet = read(predictions / (key + ".json"))
    from .small_review import PINNED

    if packet["model"] != PINNED or any(v["source"] != item for v in (packet, old, records, text)):
        raise ValueError("different reconstruction input")
    args = ink, old, records["records"], text["preflight"]
    all_guesses, states = predict(*args, packet["rows"], MODEL)
    calibration = load_model(model, item["sha256"])
    if variants:
        original = receipt(baseline, key)
        choices = []
        for experiment, reopened in variants:
            proof = measure(original, receipt(reopened, key), experiment, item)
            edits = read(experiment / (key + ".text.json"))["recovery"]["coexist"]["accepted"]
            choices.append((proof, edits))
        guesses = retry(*choices[0]) if recheck else select(choices)
        permitted = {g["window"]: g for g in all_guesses}
        for e in guesses:
            g = permitted[e["window"]]
            row = g["label"]
            layouts = [
                row,
                *(compensate(row, g["box"], calibration, allow_scale=s) for s in (False, True)),
            ]
            if e["label"] not in layouts or e != dict(g, index=e["index"], label=e["label"]):
                raise ValueError("unverified layout choice")
        states = ["print" if v == "trial" else v for v in states]
    else:
        guesses = [
            dict(g, label=compensate(g["label"], g["box"], calibration)) for g in all_guesses
        ]
    return freeze(
        prior,
        predictions,
        output,
        item,
        *args,
        guesses,
        states,
        prior_plot=prior_window(baseline, key) if variants else None,
    )


def run(
    mode, inputs, prior, predictions, output, model=None, baseline=None, proofs=(), reference=None
):
    cv2.setNumThreads(1)
    if (
        (mode == "select" and not (baseline and model and proofs))
        or (mode == "recheck" and not (baseline and model and len(proofs) == 1))
        or (mode == "evaluate" and not (baseline and reference and len(proofs) == 1))
        or (mode == "shift" and not model)
    ):
        raise ValueError("missing calibration, proof or reference")
    items = manifest(inputs.resolve())
    output.mkdir()
    for item in items:
        key = item["id"]
        if mode == "evaluate":
            result = evaluate(
                inputs, prior, predictions, baseline, *proofs[0], reference, item, model
            )
            with (output / (key + ".json")).open("x") as f:
                json.dump(result, f)
            print(result["verdict"], result["issues"], flush=True)
        elif mode in ("direct", "trusted", "arbitrate"):
            print(
                *replay(
                    inputs,
                    prior,
                    predictions,
                    None,
                    MODEL,
                    output,
                    item,
                    trusted=mode == "trusted",
                    arbitration=mode == "arbitrate",
                ),
                flush=True,
            )
        else:
            print(
                *variant(
                    inputs,
                    prior,
                    predictions,
                    output,
                    item,
                    model,
                    baseline=baseline,
                    variants=proofs if mode in ("select", "recheck") else (),
                    recheck=mode == "recheck",
                ),
                flush=True,
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "mode", choices=("direct", "trusted", "arbitrate", "shift", "select", "recheck", "evaluate")
    )
    for field in ("inputs", "prior", "predictions", "output"):
        parser.add_argument(field, type=Path)
    for field in ("baseline", "model", "reference"):
        parser.add_argument("--" + field, type=Path)
    parser.add_argument(
        "--proof",
        metavar=("TRIAL", "REOPENED"),
        dest="proofs",
        type=Path,
        nargs=2,
        action="append",
        default=[],
    )
    run(**vars(parser.parse_args()))
