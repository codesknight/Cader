"""Private print experiments for isolated, widely spaced Chinese labels.

A layout here is a hypothesis tested against a frozen earlier drawing. Neither
the geometry check nor a printed improvement approves spelling or delivery.
There is no CLI, model dispatch or automatic promotion of this experiment.
"""

import hashlib
import json
import re
from itertools import product

import numpy as np

from .corpus_audit import digest
from .local_patch import check
from .local_trial import _persist
from .local_vectors import select
from .sheet_benchmark import load_gray
from .sheet_paragraph import content
from .small_guard import audit_geometry
from .small_replay import fingerprints, read
from .small_review import PINNED, supplements
from .small_spaced import _spacing, detect
from .text_trial_content import _cell, _gray_votes, _score

ENGINE = "spaced-proof-v1"


def refine(label, box):
    """Probe local size, spacing and plot phase around a measured candidate.

    Only offer more specimens. Every proposed layout needs a separate print.
    """
    validate_label(label, box)
    paragraph = label["paragraph"]
    x, y = label["at"]
    scales = (1.0, 0.965, 1.035)
    steps = (0.0, -0.25, 0.25, -0.5, 0.5, -1.0, 1.0)
    for scale, advance, tracking in product(scales, (1.0, 0.983, 1.017), (1.0, 0.96, 1.04)):
        # Independently vary width and tracking while holding the product
        # of size, width and tracking to the intended advance.
        p = dict(
            paragraph,
            track=round(paragraph["track"] * tracking, 5),
            width=round(paragraph["width"] * advance / (scale * tracking), 5),
        )
        for dx, dy in product(steps, repeat=2):
            candidate = dict(
                label,
                paragraph=dict(p),
                height=round(label["height"] * scale, 5),
                at=[x + dx, y + dy],
            )
            if candidate == label:
                continue
            try:
                validate_label(candidate, box)
            except ValueError:
                continue
            yield candidate


def validate_label(label, box):
    """Accept only one literal word per bounded, bottom-attached MTEXT."""
    x, y, r, b = box
    if (
        set(label) != {"type", "layer", "value", "at", "height", "factor", "paragraph"}
        or label["type"] != "MTEXT"
        or label["layer"] != "LABELS"
        or not re.fullmatch(r"[\u3400-\u9fff](?: {1,4}[\u3400-\u9fff]){1,7}", label["value"])
        or len(set(re.findall(" +", label["value"]))) != 1
        or "spaced" not in label["paragraph"]
        or (
            "body" in label["paragraph"]
            and (
                label["paragraph"]["body"] != 1
                or label["paragraph"]["head"] != 1
                or label["paragraph"]["left"] != 7
                or label["paragraph"]["vertical"] not in (0, 1)
            )
        )
        or not isinstance(label["at"], list)
        or len(label["at"]) != 2
        or any(
            type(q) not in (float, int) or not np.isfinite(q)
            for q in [*label["at"], label["height"]]
        )
        or not 0.53 * (b - y) <= label["height"] <= 1.1 * (b - y)
        or not 0.48 <= label["paragraph"]["width"] <= 1.55
        or not 0.88 <= label["paragraph"]["track"] <= 1.16
        or not abs(label["at"][0] - x) <= 3
        or not abs(label["at"][1] + b - 1) <= 3
    ):
        raise ValueError("invalid spaced proof layout")
    content(label)


def _choices(gray, rows, layouts):
    if (
        not isinstance(layouts, dict)
        or not layouts
        or any(type(i) is not int or not 0 <= i < len(rows) for i in layouts)
    ):
        raise ValueError("unknown proof window")
    entries = []
    claimed = set()
    for i in sorted(layouts):
        row, label = rows[i], layouts[i]
        box = row["box"]
        fragments = row["fragments"]
        if (
            row["rotation"] != 0
            or not _cell(gray, box, 0)
            or not fragments
            or not claimed.isdisjoint(fragments)
            or not row["review_only"]
            or row["kind"] != "spaced_han"
            or row["proposal"] != label["value"]
            or row["witnesses"] < 3
        ):
            raise ValueError("unbound spaced proof candidate")
        validate_label(label, box)
        x, y, r, b = box
        raw = row["grayscale"][0]
        if (
            raw != label["value"].replace(" ", "")
            or _spacing(gray[y:b, x:r], raw, row["pitch"]) != row["proposal"]
            or not 0.96 <= row["grayscale"][1] <= 1
            or (row["binary"][0] != raw and row["binary"][1] >= 0.95)
        ):
            raise ValueError("unconfirmed spaced source")
        claimed.update(fragments)
        entries.append(dict(box=box, window=i, label=label, contact=False, witness="spaced"))
    readings = _gray_votes(gray, [(q["box"], 0) for q in entries])
    for entry, votes in zip(entries, readings, strict=True):
        if _score(entry["label"]["value"].replace(" ", ""), votes) != "match":
            raise ValueError("source grayscale disagreement")
    return entries


def _bind(inputs, prior, packet, expected, item, layouts):
    gray = load_gray(inputs, item)
    key = item["id"]
    raw = packet.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("unbound spacing evidence")
    data = json.loads(raw)
    supplements(data, 1440)
    if not (
        data["source_sha256"] == data["pixels_sha256"] == item["sha256"]
        and data["model_sha256"] == PINNED
        and data["review_only"] is True
        and data["size"] == list(gray.shape[::-1])
    ):
        raise ValueError("wrong spaced source")
    rows = data["spaced_rows"]
    # Only complete diagnostic sweeps qualify. A budget-truncated list must
    # not be treated as the full set of competing windows.
    replay, used = detect(gray, data["rows"], limit=96)
    remaining = data["review_attempts"] - sum(
        len(data[q]) for q in ("rows", "oblique_rows", "tall_rows", "code_rows", "repeat_rows")
    )
    if replay != rows or used > remaining:
        raise ValueError("unreproducible spaced proposals")
    candidates = _choices(gray, rows, layouts)
    before = read(prior / (key + ".cad.json"))
    records = read(prior / (key + ".json"))
    text = read(prior / (key + ".text.json"))
    if any(record["source"] != item for record in (before, records, text)):
        raise ValueError("wrong parent")
    ink = (gray < 224).astype(np.uint8)
    result = select(
        ink,
        before,
        records["records"],
        text["preflight"],
        candidates,
        ["held"] * len(rows),
        spaced_proof=True,
    )
    if len(result[1]) != len(candidates):
        raise ValueError("not all strokes owned")
    return ink, before, records, result


def _trace(item, expected, prior):
    return dict(
        engine=ENGINE,
        source=item,
        observations=expected,
        prior=fingerprints(prior, item["id"]),
        delivery=False,
    )


def prepare(inputs, prior, packet, expected, item, layouts, destination):
    """Emit an independent sibling trial. Existing destinations never get reused."""
    evidence = _trace(item, expected, prior)
    ink, before, source, result = _bind(inputs, prior, packet, expected, item, layouts)
    destination.mkdir()
    _persist(
        prior, destination, item["id"], ink, before, source["records"], evidence, *result, None
    )


def verify(inputs, prior, packet, expected, item, layouts, output):
    """Recompute all decisions, byte ownership, topology and print eligibility."""
    key = item["id"]
    ink, before, source, result = _bind(inputs, prior, packet, expected, item, layouts)
    bound = _trace(item, expected, prior)
    return verify_splice(prior, output, key, ink, before, source, result, bound)


def verify_splice(prior, output, key, ink, before, source, result, bound):
    """Check a recomputed private splice against the complete on-disk geometry and journal."""
    plan, edits, cuts, states = result
    path = output / (key + ".receipt.json")
    evidence = read(path)
    if (
        evidence
        != dict(
            bound,
            preflight=len(edits),
            added=len(edits),
            outcomes=states,
            files=fingerprints(output, key),
            splice=evidence["splice"],
        )
        or read(output / (key + ".cad.json")) != plan
        or read(output / (key + ".text.json"))["recovery"]["coexist"]
        != dict(accepted=edits, outcomes=states)
    ):
        raise ValueError(
            "changed inclined trial"
            if bound["engine"] == "inclined-proof-v1"
            else "changed spaced trial"
        )
    check(
        prior / (key + ".dxf"), evidence["files"][".dxf"], before, edits, cuts, evidence["splice"]
    )
    stats = audit_geometry(prior, output, key, ink, before, plan, edits, source, evidence)
    return dict(stats, receipt=digest(path), delivery=False, content_review_required=True)
