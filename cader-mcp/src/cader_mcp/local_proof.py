"""Gate local TEXT on two verified AutoCAD receipts, never on benchmark answers."""

import cv2
import numpy as np

from .small_print_gate import compare_receipts
from .small_replay import read


def _counts(ink, plot):
    kernel = np.ones((3, 3), np.uint8)
    return np.array(
        [
            ink.sum(),
            plot.sum(),
            (ink & plot).sum(),
            (ink & cv2.dilate(plot, kernel)).sum(),
            (plot & cv2.dilate(ink, kernel)).sum(),
        ],
        dtype=np.int64,
    )


def _score(counts):
    source, output, exact, recalled, supported = counts
    return (
        2
        * float(recalled)
        * supported
        / max(1, float(source) * supported + float(output) * recalled),
        2 * float(exact) / max(1, source + output),
    )


def contribution(ink, original, trial, box, counts):
    """Predict page scores if only this cell survives, including the dilation halo."""
    x, y, r, b = box
    region = np.s_[max(0, y - 4) : b + 4, max(0, x - 4) : r + 4]
    page = original[region].copy()
    old = _counts(ink[region], page)
    x0, y0 = min(4, x) - 2, min(4, y) - 2
    page[y0 : y0 + b - y + 4, x0 : x0 + r - x + 4] = trial[y - 2 : b + 2, x - 2 : r + 2]
    new = _counts(ink[region], page)
    return _score(counts + new - old)


def measure(first, second, experiment, item):
    local = compare_receipts(first, second, experiment, item)
    ink, old, prior, _ = first
    _, new, plan, _ = second
    n = len(prior["label_targets"])
    local["existing_changes"] = sum(
        a != b for a, b in zip(prior["entities"][:n], plan["entities"][:n], strict=True)
    )
    edits = read(experiment / (item["id"] + ".text.json"))["recovery"]["coexist"]["accepted"]
    outside = old != new
    counts = _counts(ink, old)
    start = _score(counts)
    for entry, row in zip(edits, local["rows"], strict=True):
        x, y, r, b = box = entry["box"]
        outside[y - 2 : b + 2, x - 2 : r + 2] = False
        if row["keep"]:
            scores = contribution(ink, old, new, box, counts)
            row["marginal"] = [float(a - b) for a, b in zip(scores, start, strict=True)]
            row["propose"] = min(row["marginal"]) >= 0
    local["outside"] = int(outside.sum())
    for entry, row in zip(edits, local["rows"], strict=True):
        x, y, r, b = entry["box"]
        row["spill"] = int(outside[max(0, y - 6) : b + 6, max(0, x - 6) : r + 6].sum())
    return local


def retry(local, edits):
    """A failed proof can veto a window. It can never add a new one."""
    if len(local["rows"]) != len(edits):
        raise ValueError("unbound reprint")
    subset = []
    for row, entry in zip(local["rows"], edits, strict=True):
        if row["window"] != entry["window"] or row["index"] != entry["index"]:
            raise ValueError("changed reprint order")
        if row["keep"] and not row["spill"]:
            subset.append(entry)
    return subset


def select(reports):
    """Prefer the largest positive cell improvement with no estimated page regression."""
    chosen = {}
    identity = None
    for report, edits in reports:
        key = report["source"], report["before"], report["observations"]
        if identity is not None and identity != key:
            raise ValueError("different proof inputs")
        identity = key
        for row, entry in zip(report["rows"], edits, strict=True):
            i = row["window"]
            if i != entry["window"] or row["index"] != entry["index"]:
                raise ValueError("unbound print window")
            if row["keep"] and row.get("propose"):
                score = sum(row["after"])
                if i not in chosen or score > chosen[i][0]:
                    chosen[i] = (score, entry)
    return [chosen[i][1] for i in sorted(chosen)]
