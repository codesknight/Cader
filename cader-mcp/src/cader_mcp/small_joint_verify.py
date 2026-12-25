"""Report a joint decision on frozen full-sheet AutoCAD receipts and DXF trials."""

import argparse
import json
from pathlib import Path

from .corpus_benchmark import verify as verify_benchmark
from .sheet_series import manifest
from .small_guard import verify
from .small_print_gate import review
from .small_replay import read


def decision(geometry, print_result, local):
    """Fail closed on lost entities, degraded pages or local regressions."""
    issues = set(geometry["issues"]) | set(print_result["regressions"])
    if not geometry["safe"]:
        issues.add("geometry")
    if not print_result["passed"]:
        issues.add("page")
    if not geometry["added"] or len(local) != geometry["added"]:
        issues.add("count")
    if any(not t["keep"] for t in local):
        issues.add("local")
    return sorted(issues)


def assess(benchmark, prior, predictions, baseline, experiment, reopened, item):
    key = item["id"]
    if read(experiment / (key + ".receipt.json")).get("engine") == "content-v2":
        from .local_benchmark import evaluate

        return evaluate(
            benchmark / "inputs",
            prior,
            predictions,
            baseline,
            experiment,
            reopened,
            benchmark / "reference",
            item,
        )
    checks = verify(benchmark / "inputs", prior, predictions, experiment, item)
    measurements = review(baseline, reopened, experiment, item)
    reference = read(benchmark / "reference" / (key + ".json"))
    result = evaluate(baseline, reopened, key, reference)
    issues = decision(checks, result, measurements["rows"])
    return dict(
        source=item,
        checks=checks,
        local=measurements,
        joint=result,
        issues=issues,
        verdict="hold" if issues else "relative_pass",
    )


def run(benchmark, prior, predictions, baseline, experiment, reopened, dest):
    verify_benchmark(benchmark)
    verified = manifest((benchmark / "inputs").resolve())
    subset = manifest((reopened / "inputs").resolve())
    if any(item not in verified for item in subset):
        raise ValueError("unknown sheet")
    dest.mkdir()
    for item in subset:
        report = assess(benchmark, prior, predictions, baseline, experiment, reopened, item)
        with (dest / (item["id"] + ".json")).open("x") as f:
            json.dump(report, f, indent=2)
        print(report["verdict"], report["issues"], report["joint"]["recovered"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("benchmark", "prior", "predictions", "baseline", "experiment", "reopened", "dest"):
        parser.add_argument(name, type=Path)
    run(**vars(parser.parse_args()))
