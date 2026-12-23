"""Replay the frozen P3.9 text filters only for post-redraw attribution.

No answer-key objects enter select_text. Trace only existing caller-local objects,
never run generated code. Validate the replay against saved TEXT and MTEXT first.
"""

import argparse
import ast
import inspect
import json
import sys
from collections import Counter
from functools import cache
from pathlib import Path

import cv2
import numpy as np

from . import sheet_text
from .corpus_benchmark import projected, verify
from .sheet_benchmark import load_sheet
from .sheet_diagnostics import diagnose

EXACT = "unpaired_with_exact_reading"
# Names in execution order for candidate-level continues, excluding component loops.
STOPS = {
    "select_text": "eligibility skew size native_or_protected occupied components density width",
    "recover_labels": (
        "eligibility size token protected occupied_or_skew components density "
        "mixed_ink inner_fit orientation"
    ),
    "compact_labels": (
        "invalid single_ascii native_score score size token occupied_or_protected "
        "components density mixed_ink large_glyph width support support orientation orientation"
    ),
}
DEPTH = (
    "invalid",
    "single_ascii",
    "single",
    "score",
    "size",
    "skew",
    "token",
    "protected",
    "occupied",
    "components",
    "density",
    "mixed_ink",
    "large_glyph",
    "inner_fit",
    "width",
    "support",
    "orientation",
    "emitted",
)


@cache
def _branches(fn):
    source, start = inspect.getsourcelines(fn)
    tree = ast.parse("".join(source))
    outer = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.For)
        and isinstance(node.target, ast.Name)
        and node.target.id == "label"
    )
    nested = {
        n
        for loop in ast.walk(outer)
        if isinstance(loop, ast.For) and loop != outer
        for n in ast.walk(loop)
        if isinstance(n, ast.Continue)
    }
    stops = sorted(
        n.lineno + start - 1
        for n in ast.walk(outer)
        if isinstance(n, ast.Continue) and n not in nested
    )
    result = dict(zip(stops, STOPS[fn.__name__].split(), strict=True))
    (emit,) = [
        n
        for n in ast.walk(outer)
        if isinstance(n, ast.Expr)
        and (isinstance(n.value, ast.Yield) or ast.unparse(n) == "result.append(row)")
    ]
    result[emit.lineno + start - 1] = "emitted"
    return result


def _why(stop, scope, stage):
    if stop == "density":
        # Retain the original short-circuit order. A narrow assignment may also
        # be faint, but coverage is checked first in each P3.9 branch.
        if stage == "select_text":
            w, h = scope["r"] - scope["x"], scope["b"] - scope["y"]
            d, e = scope["w"], scope["h"]
            width, height, faint = 0.68, 0.55, 0.025
        else:
            w, h, d, e = (scope[k] for k in ("w", "h", "d", "e"))
            width, height = (0.65, 0.55) if stage == "recover_labels" else (0.54, 0.52)
            faint = 0.05
        if d < width * w:
            return "density.width_coverage"
        if e < height * h:
            return "density.height_coverage"
        if stage == "compact_labels" and min(d, e) < 6:
            return "density.small"
        return "density.faint" if scope["mask"].sum() / (d * e) <= faint else "density.heavy"
    if stop == "components":
        if stage == "select_text" and scope["bad"]:
            return "components.cross_or_long"
        return "components.few_isolated"
    if stop == "eligibility":
        if len(scope["label"]["text"]) == 1:
            return "single"
        return (
            "score" if scope["label"]["score"] < (0.95 if "value" in scope else 0.92) else "invalid"
        )
    if stop == "native_score":
        return "single" if scope["single"] else "score"
    if stop == "native_or_protected":
        if sheet_text.native_text_candidate(dict(scope["label"], bounds=scope["box"])):
            return "protected"
        return "token"
    if stop.startswith("occupied_or_"):
        if scope["used"][scope["y"] : scope["b"], scope["x"] : scope["r"]].any():
            return "occupied"
        return stop.removeprefix("occupied_or_")
    return stop


def replay(ink, records, proposals):
    labels = proposals["labels"]
    local = proposals.get("local", [])
    all_labels = labels + local
    ids = {id(t): i for i, t in enumerate(all_labels)}
    trace = [{} for _ in all_labels]
    emitted = {}
    functions = {getattr(sheet_text, k).__code__: _branches(getattr(sheet_text, k)) for k in STOPS}

    def listen(frame, event, arg):
        if event == "call":
            return listen if frame.f_code in functions else None
        if event == "line" and (stop := functions[frame.f_code].get(frame.f_lineno)):
            scope = frame.f_locals
            key = ids.get(id(scope["label"]))
            if key is None:  # recursive fit on a newly constructed, tight crop
                return listen
            stage = frame.f_code.co_name
            trace[key][stage] = _why(stop, scope, stage)
            if stop == "emitted":
                emitted[id(scope["row"])] = key
        return listen

    previous = sys.gettrace()
    targets = []
    try:
        sys.settrace(listen)
        rows, _ = sheet_text.select_text(ink, records, labels, True, targets, local)
    finally:
        sys.settrace(previous)
    output = {emitted[id(row)]: j for j, row in enumerate(rows)}
    if len(output) != len(rows) or any(
        len(t) != (3 if i < len(labels) else 1) for i, t in enumerate(trace)
    ):
        raise ValueError("P3.9 filter control flow changed")
    return rows, targets, trace, output


def classify(ref, assignments, proposals, trace, output):
    """One record per reference. Prefer an emitted candidate, then the deepest gate."""
    labels = proposals["labels"] + proposals.get("local", [])
    boxes = np.asarray([t["quad"] for t in labels]).reshape(-1, 4, 2)
    lo, hi = boxes.min(1) - 5, boxes.max(1) + 5
    claimed = {row for _, row in assignments.values() if row is not None}
    result = []
    for i, (category, _) in assignments.items():
        if category != EXACT:
            continue
        target = ref["labels"][i]
        xy = projected(target["anchor"], ref["transform"])
        matches = [
            int(j)
            for j in np.flatnonzero(((lo <= xy) & (xy <= hi)).all(1))
            if labels[j]["text"] == target["value"]
        ]

        def depth(reason):
            return DEPTH.index(reason.partition(".")[0])

        def quality(j):
            return max(depth(reason) for reason in trace[j].values()), labels[j]["score"], -j

        j = max(matches, key=quality)
        reason = max(trace[j].values(), key=depth)
        if j in output:
            reason = "claimed_elsewhere" if output[j] in claimed else "anchor_outside"
        result.append(
            dict(
                reference=i,
                proposal=j,
                alternatives=len(matches),
                reason=reason,
                alignment=target.get("alignment"),
                rotation=round(target.get("rotation", 0)) % 360,
                passes=trace[j],
                output=output.get(j),
            )
        )
    return result


def evaluate(base, run):
    verify(base)
    totals = Counter()
    stages = {k: Counter() for k in STOPS}
    details = {}
    shared = 0
    multi = 0
    scores = json.loads((run / "final/review.json").read_bytes())["details"]
    cv2.setNumThreads(1)
    for item in map(json.loads, (base / "inputs/manifest.jsonl").read_bytes().splitlines()):
        k = item["id"]
        sheet = json.loads((run / "final" / (k + ".json")).read_bytes())
        props = json.loads((run / "ocr" / (k + ".json")).read_bytes())
        cad = json.loads((run / "final" / (k + ".cad.json")).read_bytes())
        if any(obj["source"] != item for obj in (sheet, props, cad)):
            raise ValueError("wrong P3.9 source")
        rows, targets, trace, output = replay(
            load_sheet(base / "inputs", item), sheet["records"], props
        )
        stored = [t for t in cad["entities"] if t["type"] in ("TEXT", "MTEXT")]

        def identity(t):
            return t["type"], t["value"], t["at"], t.get("rotation", 0)

        if targets != cad["label_targets"] or list(map(identity, rows)) != list(
            map(identity, stored)
        ):
            raise ValueError("replayed text differs from original")
        ref = json.loads((base / "reference" / (k + ".json")).read_bytes())
        assignments = {}
        counts = diagnose(ref, rows, targets, props, assignments=assignments)
        records = classify(ref, assignments, props, trace, output)
        if counts["strict"] != scores[k]["oriented_matched"] or len(records) != counts[EXACT]:
            raise ValueError("attribution drift")
        totals.update(r["reason"] for r in records)
        for r in records:
            for name, reason in r["passes"].items():
                stages[name][reason] += 1
        shared += len(records) - len({r["proposal"] for r in records})
        multi += sum(r["alternatives"] > 1 for r in records)
        details[k] = records
    return dict(
        references=sum(totals.values()),
        shared=shared,
        multiple_candidates=multi,
        reasons=totals,
        passes=stages,
        details=details,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("benchmark", type=Path)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    print(json.dumps(evaluate(args.benchmark, args.run)))
