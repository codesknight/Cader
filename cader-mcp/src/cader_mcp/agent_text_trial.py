"""One source-bound local DXF trial after native redraw. Never launch or modify CAD."""

import argparse
import json
import re
import shutil
import sys
from collections import Counter
from contextlib import redirect_stdout
from pathlib import Path

from . import agent_note_spacing, small_review, small_staged
from .engineering import LIMIT, digest, identify, write
from .sheet_font_inventory import direct

MAX_WINDOWS = 1440
FILES = (".dxf", ".cad.json", ".text.json", ".metrics.json", ".graph.json", ".semantic.json")
STATES = ("supported", "fragment", "uncertain", "conflict")


def _file(path):
    if (
        not direct(path)
        or not path.is_file()
        or path.resolve(strict=True) != path
        or path.stat().st_nlink != 1
        or not 0 < path.stat().st_size <= LIMIT
    ):
        raise ValueError("invalid private file")
    return path


def _read(path):
    return json.loads(_file(path).read_bytes())


def _copy(source, target, expected):
    with _file(source).open("rb") as src, target.open("xb") as dst:
        shutil.copyfileobj(src, dst)
    if digest(_file(target)) != expected:
        raise ValueError("changed private copy")


def _job(workspace, job, source):
    if (
        not re.fullmatch(r"[0-9a-f]{64}", source)
        or not re.fullmatch(r"vector-[0-9a-f-]{36}", job.name)
        or job.parent != workspace / ".cader" / "runs"
        or any(
            not path.is_dir() or not direct(path) or path.resolve(strict=True) != path
            for path in (
                workspace,
                workspace / ".cader",
                job.parent,
                job,
                job / "native",
                job / "engine",
                job / "engine/final",
            )
        )
    ):
        raise ValueError("invalid local job")
    return dict(id="B" + source[:12], sha256=source)


def _snapshot(job, item):
    """Verify the dispatch, the reopened proof and each count of the bound content review."""
    key = item["id"]
    prior = job / "engine/final"
    native = job / "native"
    previous = {ext: digest(_file(prior / (key + ext))) for ext in FILES}
    claim = _read(job / "text-trial-claim.json")
    binding = dict(
        source=digest(_file(job / "source.png")),
        original=previous[".dxf"],
        dwg=digest(_file(native / "result.dwg")),
        proof=digest(_file(native / "proof.png")),
        batch=previous[".cad.json"],
    )
    if (
        claim != binding
        or binding["source"] != item["sha256"]
        or _read(job / "claim.json") != {"source": item["sha256"]}
        or _read(job / "dispatch.json")
        != dict(source=item["sha256"], batch=binding["batch"], target="native")
    ):
        raise ValueError("changed trial parent")
    for file in (
        job / "source.png",
        prior / (key + ".dxf"),
        native / "result.dwg",
        native / "proof.png",
    ):
        identify(file)
    data = _read(prior / (key + ".cad.json"))
    report = _read(native / "report.json")
    summary = report["content"]
    audit = _read(native / "content.json")
    decisions = audit["decisions"]
    if (
        data["source"] != item
        or report["ok"] is not True
        or report["local_verified"] is not True
        or report["run"] != "native"
        or report["dwg_sha256"] != binding["dwg"]
        or report["batch_sha256"] != binding["batch"]
        or type(report["verified_entities"]) is not int
        or not isinstance(data["entities"], list)
        or report["verified_entities"] != len(data["entities"])
        or summary["validator"] != "print-pair-v1"
        or audit["validator"] != summary["validator"]
        or audit.get("stroke_check", "weight-contrast-v1")
        not in ("weight-contrast-v1", "weight-gray-v2")
        or digest(native / "content.json") != summary["sha256"]
        or any(audit[k] != binding[k] for k in ("source", "dwg", "batch", "proof"))
        or not isinstance(decisions, list)
        or set(decisions) - set(STATES)
        or any(type(summary[k]) is not int for k in (*STATES, "total"))
        or len(decisions) != summary["total"]
        or len(decisions) != sum(e["type"] in ("TEXT", "MTEXT") for e in data["entities"])
        or not isinstance(data["label_targets"], list)
        or len(decisions) != len(data["label_targets"])
        or any(summary[k] != v for k, v in _counts(decisions).items())
    ):
        raise ValueError("unverified content parent")
    return dict(
        binding=binding,
        prior=previous,
        content=summary["sha256"],
        report=digest(native / "report.json"),
        records=digest(_file(prior / (key + ".json"))),
    )


def _counts(decisions):
    counts = Counter(decisions)
    return {k: counts[k] for k in STATES}


def _models():
    from .small_replay import SINGLE

    path = small_staged.MODEL.absolute()
    if not small_review.RANKER.is_file():
        raise FileNotFoundError("missing small-text ranker")
    if digest(_file(path)) != SINGLE:
        raise ValueError("invalid local OCR model")
    return small_review.load_model()


def _review(image, item, model):
    review = small_review.review(image, item["sha256"], model, limit=MAX_WINDOWS)
    rows = review["rows"]
    extra = small_review.supplements(review, MAX_WINDOWS)
    # Keep all diagnostic observations outside the primary writer input.
    if (
        review["source_sha256"] != item["sha256"]
        or review["pixels_sha256"] != item["sha256"]
        or review["model_sha256"] != small_review.PINNED
        or review["review_only"] is not True
        or any(
            type(row["rotation"]) is not int or row["rotation"] not in (0, 90, 270) for row in rows
        )
    ):
        raise ValueError("unbound or nonorthogonal OCR observations")
    notes = agent_note_spacing.evidence(_file(image), review, item["sha256"])
    if notes is not None:
        extra["inclined_notes"] = notes
    return dict(source=item, model=small_review.PINNED, rows=rows, limit=MAX_WINDOWS), extra


def _result(status, added=0):
    return dict(status=status, added=added, safe=status in ("empty", "ready"), delivery=False)


def _attempt(workspace, job, source):
    item = _job(workspace, job, source)
    key = item["id"]
    before = _snapshot(job, item)
    output = job / "text-trial"
    output.mkdir()
    # Rollback is by retaining the exact original. No operation here can apply a trial.
    write(output / "rollback.json", dict(original=before, applied=False, delivery=False))
    try:
        model = _models()
    except (ImportError, FileNotFoundError):
        return _result("unavailable")
    inputs = output / "inputs"
    predictions = output / "observations"
    inputs.mkdir()
    predictions.mkdir()
    image = inputs / (key + ".png")
    _copy(job / "source.png", image, source)
    packet, extra = _review(image, item, model)
    evidence = output / "review-only.json"
    write(
        evidence,
        dict(
            source=item,
            model=small_review.PINNED,
            review_only=True,
            delivery=False,
            limit=MAX_WINDOWS,
            orthogonal=len(packet["rows"]),
            **extra,
        ),
    )
    evidence_hash = digest(evidence)
    observations = predictions / (key + ".json")
    write(observations, packet)
    signature = digest(observations)
    prior = job / "engine/final"
    _, added = small_staged._replay(
        inputs, prior, predictions, job / "engine/ocr", small_staged.MODEL, output, item
    )
    trace = output / (key + ".receipt.json")
    trace_hash = digest(_file(trace))
    receipt = _read(trace)
    if (
        type(added) is not int
        or not 0 <= added <= len(packet["rows"])
        or receipt["source"] != item
        or receipt["engine"] != "content-v3"
        or receipt["prior"] != before["prior"]
        or receipt["observations"] != signature
        or type(receipt["added"]) is not int
        or receipt["added"] != added
        or not isinstance(receipt["outcomes"], list)
        or len(receipt["outcomes"]) != len(packet["rows"])
        or receipt["outcomes"].count("trial") != added
    ):
        raise ValueError("unbound local replay")
    artifact = output / (key + ".dxf")
    if added:
        for ext in FILES:
            if digest(_file(output / (key + ext))) != receipt["files"][ext]:
                raise ValueError("changed trial output")
    checks = small_staged._verify(inputs, prior, predictions, output, item)
    if (
        checks["added"] != added
        or type(checks["added"]) is not int
        or type(checks["safe"]) is not bool
        or not isinstance(checks["issues"], list)
        or any(not isinstance(reason, str) for reason in checks["issues"])
        or (
            added
            and any(digest(_file(output / (key + ext))) != receipt["files"][ext] for ext in FILES)
        )
        or digest(_file(trace)) != trace_hash
        or digest(_file(observations)) != signature
        or digest(_file(evidence)) != evidence_hash
        or digest(_file(image)) != source
        or _snapshot(job, item) != before
    ):
        raise ValueError("local verification mismatch")
    write(
        output / "verification.json",
        dict(
            checks=checks,
            receipt_sha256=trace_hash,
            review_only_sha256=evidence_hash,
            **(
                {"inclined_notes_sha256": extra["inclined_notes"]["bindings_sha256"]}
                if "inclined_notes" in extra
                else {}
            ),
            printed=False,
            delivery=False,
            content_review_required=True,
        ),
    )
    if not checks["safe"] or checks["issues"]:
        return _result("held", added)
    # A v2 subprocess pin prevents an on-disk downgrade to a legacy spacing-only
    # receipt. The TypeScript boundary consumes it before returning the result.
    pin = {}
    if extra.get("inclined_notes", {}).get("schema") == "cader.inclined-notes.v2":
        pin["note_v2_sha256"] = evidence_hash
    if not added:
        return dict(_result("empty"), **pin)
    checksum = receipt["files"][".dxf"]
    if checksum == before["binding"]["original"] or digest(_file(artifact)) != checksum:
        raise ValueError("changed candidate")
    identify(artifact)
    _copy(artifact, output / "candidate.dxf", checksum)
    return dict(_result("ready", added), sha256=checksum, **pin)


def run(workspace, job, source):
    """Return only bounded status fields. The caller owns the private receipt."""
    try:
        return _attempt(workspace, job, source)
    except ImportError:
        return _result("unavailable")
    except Exception:
        # The Agent must never replay the CAD batch on a failed optional diagnostic.
        return _result("held")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--job", type=Path, required=True)
    parser.add_argument("--source", required=True)
    args = parser.parse_args()
    with redirect_stdout(sys.stderr):
        result = run(args.workspace, args.job, args.source)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
