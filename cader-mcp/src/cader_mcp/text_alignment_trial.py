"""Plan and recheck local TEXT/MTEXT trials from source pixels and measured prints.

All I/O here is local. A separate authorized live-smoke command produces each
specimen or page print. The post-freeze native benchmark remains independent.
"""

from itertools import product
from math import isfinite

import cv2
import numpy as np

from . import text_atlas as atlas
from .sheet_fidelity import similarity

PITCH = 84
PHASES = (0.0, 0.5)


def _variants(entry):
    """Change only the existing string's metrics. Restrict pairs to horizontal TTF."""
    row = entry["label"]
    x, y, r, b = entry["box"]
    if (
        row["type"] != "TEXT"
        or "align" in row
        or not 0 < min(r - x, b - y) <= max(r - x, b - y) <= 34
    ):
        raise ValueError("unsupported label")
    for h, f in product(atlas.SCALES, repeat=2):
        yield "atlas", [h, f], None
    if (
        row.get("rotation")
        or len(row["value"]) != 2
        or not row["value"].isalnum()
        or row.get("style", "CADER") not in ("CADER", "CADER_SONG")
        or not 0.4 <= row["factor"] <= 1.6
        or not 7 <= row["height"] <= 21
    ):
        return
    family = 2 if row.get("style") == "CADER_SONG" else 0
    for size, w, track in product((0.96, 1.0, 1.04), (0.94, 1.06, 1.17), (0.85, 1.0)):
        dims = [round(size * row["height"], 5), round(w * row["factor"], 6), track, row["factor"]]
        yield "glyph_pair", [*dims, family], None
        half = round(((r + x) / 2 - row["at"][0]) * 8) / 8
        if 0 < half <= 32 and abs(row["at"][1] + dims[0] / 2 + (y + b) / 2) <= 2:
            yield "glyph_pair", [*dims, family], half


def variant(entry, spec, dx, dy):
    field, settings, half = spec
    row = entry["label"]
    if field == "atlas":
        args = [*settings, dx, dy]
        return dict(entry, atlas=args, label=atlas.layout(row, *args))
    if field != "glyph_pair":
        raise ValueError("unsupported variant")
    args = [*settings[:-1], dx, dy, settings[-1]]
    label = atlas.paragraph(row, *args)
    adjusted = dict(entry, glyph_pair=args, label=label)
    if half is not None:
        adjusted.update(half_width=half, label=atlas.middle(label, entry["box"], half))
    return adjusted


def specimens(entries):
    """Measure both attachment styles from the same contact sheet."""
    columns = atlas.SIZE[0] // PITCH
    n = 0
    for i, entry in enumerate(entries):
        x, y, _, _ = entry["box"]
        for spec in _variants(entry):
            for u, v in product(PHASES, repeat=2):
                left, top = 20 + PITCH * (n % columns), 20 + PITCH * (n // columns)
                if top + 57 > atlas.SIZE[1]:
                    raise ValueError("split the specimen batch")
                label = variant(entry, spec, u, v)["label"]
                label["at"] = [label["at"][0] + left - x, label["at"][1] - top + y]
                yield label, (i, spec, u, v, left, top)
                n += 1


def batch(entries):
    return {"entities": [v for v, _ in specimens(entries)]}


def _fit(target, view, sample, spec, u, v, left, top):
    """Compensate measured glyph bearing and pixel phase, in page pixels."""
    h, w = target.shape
    x, y, width, height = cv2.boundingRect(sample)
    if (
        not width
        or not x
        or not y
        or x + width >= sample.shape[1]
        or y + height >= sample.shape[0]
        or abs(width - w) > 4
        or abs(height - h) > 4
    ):
        return
    crop = sample[y : y + height, x : x + width]
    wx, wy, scale = view
    shift_x = u + 14 - x + wx + (left - atlas.SIZE[0] / 2) * scale
    shift_y = v + 14 - y + wy + (top - atlas.SIZE[1] / 2) * scale
    origin = np.pad(target, 2)
    for a, b in product(range(-2, 3), repeat=2):
        if a + width > w + 2 or b + height > h + 2:
            continue
        dx = round((shift_x + a) * 4) / 4
        dy = round((shift_y + b) * 4) / 4
        if max(abs(dx), abs(dy)) > 3:
            continue
        candidate = np.zeros_like(origin)
        candidate[b + 2 : b + 2 + height, a + 2 : a + 2 + width] = crop
        overlap, exact = similarity(origin, candidate)
        if overlap < 0.9 or exact < 0.58:
            continue
        # A different attachment needs an observable image advantage.
        change = 0.012 * (spec[0] == "glyph_pair") + 0.018 * (spec[2] is not None)
        score = 2 * overlap + exact - 0.005 * (abs(dx) + abs(dy)) - change
        yield (score, overlap, exact), dx, dy


def propose(entries, targets, views, plate, folder):
    """Require verified DWG/readback, rerender its PDF, then rank independent layouts."""
    if not entries or len(entries) != len(targets) or len(entries) != len(views):
        raise ValueError("unbound sample list")
    for entry, ink, view in zip(entries, targets, views, strict=True):
        x, y, r, b = entry["box"]
        if (
            ink.shape != (b - y, r - x)
            or ink.dtype != np.uint8
            or ink.max() != 1
            or len(view) != 3
            or not all(isfinite(v) and abs(v) <= 10 for v in view)
            or abs(view[2]) > 0.002
        ):
            raise ValueError("invalid sample target or registration")
    proof = atlas._verified(batch(entries)["entities"], plate, folder)
    choices = [{} for _ in entries]
    for _, (i, spec, u, v, left, top) in specimens(entries):
        h, w = targets[i].shape
        sample = proof[top - 14 : top + h + 14, left - 14 : left + w + 14]
        kind = "middle" if spec[2] is not None else spec[0]
        for score, dx, dy in _fit(targets[i], views[i], sample, spec, u, v, left, top):
            if kind in choices[i] and score <= choices[i][kind][0]:
                continue
            try:
                entry = variant(entries[i], spec, dx, dy)
            except ValueError:
                continue
            choices[i][kind] = (score, entry)
    return choices


def select(reports, *, preserve_attachment=False):
    """Keep one verified print per source window. An estimated gain is never delivery."""
    candidates = {}
    identity = None
    observed = {}
    for evidence, entries in reports:
        key = (evidence["source"], evidence["before"], evidence["observations"])
        if identity is not None and key != identity:
            raise ValueError("incompatible print evidence")
        identity = key
        seen = set()
        for stat, entry in zip(evidence["rows"], entries, strict=True):
            i = entry["window"]
            label = entry["label"]
            source = (
                entry["box"],
                label["value"],
                label.get("rotation", 0),
                label.get("style", "CADER"),
            )
            if (
                i in seen
                or entry["index"] != stat["index"]
                or i != stat["window"]
                or observed.setdefault(i, source) != source
            ):
                raise ValueError("conflicting text or geometry")
            seen.add(i)
            if (
                evidence["existing_changes"]
                or (preserve_attachment and "half_width" in entry)
                or not stat["keep"]
                or not stat.get("propose")
                or stat["spill"]
                or stat["lost"]
            ):
                continue
            rank = (sum(stat["after"]), label["type"] == "TEXT", "half_width" not in entry)
            if i not in candidates or rank > candidates[i][0]:
                candidates[i] = (rank, entry)
    return [candidates[i][1] for i in sorted(candidates)]


def review(before, experiments, item):
    """Remeasure plots from disk. Ignore previously stored decisions."""
    from .local_proof import measure
    from .sheet_layout_audit import receipt
    from .small_replay import read

    key = item["id"]
    baseline = receipt(before, key)
    for experiment, reopened in experiments:
        proof = receipt(reopened, key)
        record = read(experiment / (key + ".receipt.json"))
        if record["engine"] not in ("content-v2", "content-v3"):
            raise ValueError("missing independent content gate")
        local = measure(baseline, proof, experiment, item)
        edits = read(experiment / (key + ".text.json"))["recovery"]["coexist"]["accepted"]
        yield local, edits


def _rebuild(source, chosen):
    """Replay the numeric parameters against the independently recovered string."""
    if "bold" in chosen:
        result = dict(
            source, bold=chosen["bold"], label=atlas.bold(source["label"], *chosen["bold"])
        )
    elif "atlas" in chosen:
        h, f, dx, dy = chosen["atlas"]
        result = variant(source, ("atlas", [h, f], None), dx, dy)
    elif "glyph_pair" in chosen:
        h, w, t, q, dx, dy, *family = chosen["glyph_pair"]
        if len(family) > 1:
            raise ValueError("invalid font binding")
        spec = (
            "glyph_pair",
            [h, w, t, q, *family] if family else [h, w, t, q, 0],
            chosen.get("half_width"),
        )
        result = variant(source, spec, dx, dy)
        if not family:
            result["glyph_pair"] = result["glyph_pair"][:-1]
    else:
        raise ValueError("missing measured layout")
    if dict(result, index=chosen["index"]) != chosen:
        raise ValueError("changed text trial")
    return result


def freeze_selection(inputs, prior, predictions, baseline, output, item, choices):
    """Independently infer the strings again before creating a separate local copy."""
    from .local_benchmark import prior_window
    from .local_trial import freeze, trusted_predict
    from .sheet_benchmark import load_sheet
    from .small_replay import read
    from .small_review import PINNED
    from .small_staged import MODEL

    key = item["id"]
    ink = load_sheet(inputs, item)
    plan = read(prior / (key + ".cad.json"))
    records = read(prior / (key + ".json"))
    risk = read(prior / (key + ".text.json"))
    packet = read(predictions / (key + ".json"))
    if packet["model"] != PINNED or any(d["source"] != item for d in (plan, records, risk, packet)):
        raise ValueError("changed observations")
    args = ink, plan, records["records"], risk["preflight"]
    reviews = None
    if any("arbitration" in e or e.get("content", "").startswith("whole_") for e in choices):
        from .sheet_benchmark import load_gray

        proposals, states, reviews = trusted_predict(
            *args,
            packet["rows"],
            MODEL,
            gray=load_gray(inputs, item),
            weighted=any(e.get("arbitration", {}).get("weight_checked") for e in choices),
        )
    else:
        proposals, states = trusted_predict(*args, packet["rows"], MODEL)
    available = {g["window"]: g for g in proposals}
    ids = [entry["window"] for entry in choices]
    if not ids or ids != sorted(set(ids)) or not set(ids) <= available.keys():
        raise ValueError("unconfirmed trial")
    rows = [_rebuild(available[e["window"]], e) for e in choices]
    states = ["print" if s == "trial" else s for s in states]
    return freeze(
        prior,
        predictions,
        output,
        item,
        *args,
        rows,
        states,
        trusted=True,
        reviews=reviews,
        prior_plot=prior_window(baseline, key),
    )


def reprint(
    inputs, prior, predictions, baseline, experiments, output, item, *, preserve_attachment=True
):
    """Keep the original attachment by default. No CAD dispatch, references or delivery."""
    winners = select(review(baseline, experiments, item), preserve_attachment=preserve_attachment)
    if not winners:
        return (0, 0)
    return freeze_selection(inputs, prior, predictions, baseline, output, item, winners)


def plan(inputs, prior, predictions, output, sheets, plate, folder):
    """Build a first local trial for each sheet from one bound specimen batch.

    Each sheet is a tuple (source, baseline directory, ordered candidate list).
    Use the layout of the physical specimen page to pool drift for portrait inputs.
    """
    from .local_benchmark import prior_window
    from .sheet_benchmark import load_sheet

    sheets = list(sheets)
    seen = set()
    rows = []
    cutouts = []
    calibrations = []
    valid = []
    for item, baseline, entries in sheets:
        key = item["id"]
        if key in seen or not entries:
            raise ValueError("duplicate or empty trial page")
        seen.add(key)
        ink = load_sheet(inputs, item)
        view = prior_window(baseline, key) if ink.shape == atlas.SIZE[::-1] else None
        if view is not None:
            valid.append(view)
        for entry in entries:
            x, y, r, b = entry["box"]
            rows.append(entry)
            cutouts.append(ink[y:b, x:r].copy())
            calibrations.append(view)
        del ink
    if not valid:
        raise ValueError("missing specimen page calibration")
    pooled = np.median(valid, axis=0).tolist()
    options = propose(rows, cutouts, [v or pooled for v in calibrations], plate, folder)
    offset = 0
    results = {}
    for item, baseline, entries in sheets:
        subset = options[offset : offset + len(entries)]
        offset += len(entries)
        chosen = [
            max(candidates.values(), key=lambda v: v[0])[1] for candidates in subset if candidates
        ]
        results[item["id"]] = (
            freeze_selection(inputs, prior, predictions, baseline, output, item, chosen)
            if chosen
            else (0, 0)
        )
    return results
