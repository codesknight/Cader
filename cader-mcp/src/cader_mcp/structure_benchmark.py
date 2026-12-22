"""Replay a fixed P3.1 baseline and test template-free drawing on the full crop set."""

import argparse
import hashlib
import json
import subprocess
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

from .source_geometry_fidelity import geometry_fidelity
from .source_geometry_support import geometry_support
from .source_structure import reconstruct


def reasons(report):
    result = list(report["topology_diagnostics"]["failure_reasons"])
    if not report["ink_fidelity"]["matched"]:
        result.append("INK_MASS_MISMATCH")
    return result


def compile_observations(batch):
    process = subprocess.run(
        ["node", "benchmark/compile-structures.mjs"],
        input=json.dumps(batch),
        text=True,
        stdout=subprocess.PIPE,
        check=True,
    )
    return json.loads(process.stdout)


def evaluate(folder, baseline, out):
    out.mkdir(parents=True, exist_ok=False)
    cases = json.loads((folder / "manifest.json").read_bytes())
    prior = json.loads((folder / "holdout-proposals.json").read_bytes())
    jobs = json.loads((baseline / "paths.json").read_bytes())
    before = {}
    failures = Counter()
    primary = Counter()
    for i, (proposal, job) in enumerate(zip(prior, jobs, strict=True)):
        n = proposal["case"]
        image = baseline / f"{i}.png"
        actual = cv2.imdecode(np.frombuffer(image.read_bytes(), np.uint8), 0)[16:-16, 16:-16]
        if (
            hashlib.sha256(actual.tobytes()).hexdigest() != cases["cases"][n]["sha256"]
            or n in before
        ):
            raise ValueError("different or duplicate baseline case")
        result = geometry_fidelity(image, job["req"])
        codes = reasons(result)
        if not result["geometry_supported"]:
            if not codes:
                raise ValueError("unclassified failure")
            failures.update(codes)
            primary[codes[0]] += 1
        before[n] = codes

    totals = Counter()
    rows = []
    batch = []
    indices = []
    for i, case in enumerate(cases["cases"]):
        image = cv2.imdecode(np.frombuffer((folder / f"{i}.png").read_bytes(), np.uint8), 0)
        if hashlib.sha256(image.tobytes()).hexdigest() != case["sha256"]:
            raise ValueError("changed crop")
        novel = not (set(cases["origins"][case["template"]]["families"]) - {case["family"]})
        status = ("failed" if before[i] else "passed") if i in before else "absent"
        rows.append(
            dict(case=i, novel=novel, baseline=status, reasons=before.get(i, []), status="abstain")
        )
        totals[status] += 1
        # No class, template, prior geometry or reference answer enters the estimator.
        hint = reconstruct(255 - image.astype(np.float32))
        if hint is None:
            continue
        raw = cv2.imencode(".png", np.pad(image, 16, constant_values=255))[1].tobytes()
        path = out / f"{i}.png"
        path.write_bytes(raw)
        h, w = image.shape
        request = dict(
            source=dict(width=w + 32, height=h + 32, sha256=hashlib.sha256(raw).hexdigest()),
            bounds=[16, 16, w + 16, h + 16],
            ports=[],
            outside=[],
            items=[],
            observations_only=True,
        )
        report = geometry_support(path, request)
        report.update(geometry_supported=False, structure_hypothesis=hint)
        batch.append(dict(request=request, report=report))
        indices.append(i)

    supported = []
    compiled = compile_observations(batch)
    for i, job, plan in zip(indices, batch, compiled, strict=True):
        if not plan:
            rows[i]["status"] = "compile_abstain"
            continue
        request = job["request"]
        del request["observations_only"]
        request["items"] = plan["items"]
        report = geometry_fidelity(out / f"{i}.png", request)
        row = rows[i]
        row["after_reasons"] = reasons(report)
        totals["proposals"] += 1
        if not report["geometry_supported"]:
            row["status"] = "rejected"
            continue
        row["status"] = "supported"
        row["kinds"] = dict(Counter(s["kind"] for s in plan["shapes"]))
        totals["supported"] += 1
        totals[row["baseline"] + "_supported"] += 1
        if row["novel"]:
            totals["novel_supported"] += 1
            totals[row["baseline"] + "_novel_supported"] += 1
        supported.append(
            dict(
                i=i, kind="novel" if row["novel"] else "shared", req=request, shapes=plan["shapes"]
            )
        )
    summary = dict(totals=totals, primary=primary, overlapping=failures)
    for name, value in [("cases", rows), ("supported", supported), ("summary", summary)]:
        (out / f"{name}.json").write_text(json.dumps(value), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("folder", "baseline", "out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    evaluate(args.folder, args.baseline, args.out)
