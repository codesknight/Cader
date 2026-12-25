"""Read-only, post-reopen measurements on frozen, isolated text cells."""

from __future__ import annotations

import json
from math import dist

import cv2
import numpy as np

from .cad_font_metrics import predict
from .cad_training import digest
from .corpus_benchmark import projected
from .sheet_benchmark import load_sheet
from .sheet_feedback import coverage
from .sheet_fidelity import windows
from .sheet_live import verify_entities


def read(path):
    return json.loads(path.read_bytes())


def final_labels(rows, count, decisions):
    """Replay only same-anchor, same-label paragraph conversions."""
    from .sheet_paragraph import attachment, content

    converted = set()
    for choice in decisions:
        i, row = choice["index"], choice["row"]
        if (
            type(i) is not int
            or not 0 <= i < count
            or i in converted
            or rows[i]["type"] != "TEXT"
            or row["type"] != "MTEXT"
            or "paragraph" not in row
            or rows[i].get("rotation")
            or rows[i].get("align") != (None if attachment(row) == 7 else "MIDDLE")
            or any(row[field] != rows[i][field] for field in ("value", "at", "layer"))
        ):
            raise ValueError("invalid paragraph conversion")
        content(row)
        converted.add(i)
        rows[i] = row


def apply_layout(native, data, report):
    stage = report["typeset"]
    file = native / "typeset.json"
    if (
        data.get("text_trials") != 1
        or not stage["verified"]
        or stage["outside_pixels"] != 0
        or digest(file) != stage["typeset_sha256"]
        or digest(native / "changes.json") != stage["changes_sha256"]
    ):
        raise ValueError("unverified layout")
    choices = read(file)["accepted"]
    if len(choices) != stage["accepted"] or len(choices) != stage["retained"]:
        raise ValueError("layout count mismatch")
    final_labels(data["entities"], len(data["label_targets"]), choices)


def prediction(row):
    if row["type"] == "MTEXT":
        from .sheet_paragraph import predict as paragraph

        return paragraph(row)
    return predict(row)


def receipt(folder, key):
    """Check the batch and original DWG receipt before measuring its proof."""
    final = folder / "final"
    native = final / "acceptance" / key / "native"
    report = read(native / "report.json")
    file = final / (key + ".cad.json")
    data = read(file)
    source = data["source"]
    if (
        source["id"] != key
        or not report["ok"]
        or not report["local_verified"]
        or (
            digest(native / "result.dwg") != report["dwg_sha256"]
            or digest(file) != report["batch_sha256"]
            or read(native.parent / "dispatch.json")
            != dict(source=source["sha256"], batch=report["batch_sha256"], target="native")
        )
    ):
        raise ValueError("unverified DWG or source")
    if "frozen" in report:
        from .frozen_render import restore

        parent = restore(native, data, report)
    rows = data["entities"]
    changes = read(native / "changes.json")["accepted"]
    if len(changes) != report["retained"] or len(rows) != report["verified_entities"]:
        raise ValueError("incorrect receipt counts")
    changed = set()
    for change in changes:
        i = change["index"]
        if i in changed or not 0 <= i < len(data["label_targets"]) or "substitution" in change:
            raise ValueError("invalid final layout")
        changed.add(i)
        rows[i].update({k: change[k] for k in ("at", "style", "height", "factor") if k in change})
    if "typeset" in report:
        apply_layout(native, data, report)
    elif (native / "typeset.json").exists():
        raise ValueError("missing layout receipt")
    verify_entities(
        native, rows + [r for block in data["blocks"].values() for r in block], layout=True
    )
    source_ink = load_sheet(folder / "inputs", source)
    proof = native / "proof.png"
    ink = (cv2.imdecode(np.frombuffer(proof.read_bytes(), np.uint8), 0) < 224).astype(np.uint8)
    score = coverage(source_ink, ink)
    if score != report["after"]:
        raise ValueError("native proof mismatch")
    hashes = dict(
        source=source["sha256"], batch=digest(file), dwg=report["dwg_sha256"], proof=digest(proof)
    )
    if "frozen" in report:
        hashes["frozen"] = parent
    return source_ink, ink, data, hashes


def lock(source, plan, reference):
    """Select windows once from the baseline plan. Never call during reconstruction."""
    points = np.array(
        [projected(t["anchor"], reference["transform"]) for t in reference["labels"]]
    ).reshape(-1, 2)
    specs = []
    targets = plan["label_targets"]
    for i, region in windows(source, plan["entities"], targets):
        a, c, d, e = region
        sel = np.flatnonzero(
            (points[:, 0] >= a) & (points[:, 0] < d) & (points[:, 1] >= c) & (points[:, 1] < e)
        )
        row = plan["entities"][i]
        anchor = None
        if len(sel) == 1:
            label = reference["labels"][sel[0]]
            if label["value"] == row["value"] and not label.get("rotation", 0):
                anchor = points[sel[0]].tolist()
        specs.append(
            dict(
                index=i,
                region=region,
                target=targets[i],
                reference=anchor,
                value=row["value"],
                at=row["at"],
            )
        )
    return specs


def runs(profile):
    """Half-open runs of occupied bins."""
    padded = np.pad(np.asarray(profile, dtype=np.int8), (1, 1))
    return np.flatnonzero(np.diff(padded)).reshape(-1, 2)


def stroke(local):
    """Median shorter axis run through foreground pixels. Diagonals bias this proxy high."""

    def spans(image):
        n = image.shape[1]
        x = np.arange(n)
        left = np.maximum.accumulate(np.where(image, -1, x), axis=1)
        right = np.minimum.accumulate(np.where(image, n, x)[:, ::-1], axis=1)[:, ::-1]
        return right - left - 1

    return float(np.median(np.minimum(spans(local), spans(local.T).T)[local != 0]))


def measure(local, region, count):
    if not local.any():
        return
    a, c, _, _ = region
    x, y, w, h = cv2.boundingRect(local)
    crop = local[y : y + h, x : x + w]
    start = a + x
    top = c + y
    spans = runs(crop.any(axis=0))
    gaps = (spans[1:, 0] - spans[:-1, 1]).tolist() if len(spans) == count else None
    return dict(
        center=[start + (w - 1) / 2, top + (h - 1) / 2],
        w=w,
        h=h,
        top=top,
        bottom=top + h - 1,
        ink=int(crop.sum()),
        stroke=stroke(crop),
        gaps=gaps,
        isolated=bool(local[3:-3, 3:-3].sum() == local.sum()),
    )


def delta(metrics, name, a, b):
    metrics[name] = dist(a, b)
    metrics[name + "_x"] = a[0] - b[0]
    metrics[name + "_y"] = a[1] - b[1]


def cell_result(src, plot, row, spec, model=prediction):
    """Report independent anchor, target, predicted and observed centres in image coordinates."""
    if (
        row["type"] not in ("TEXT", "MTEXT")
        or row["value"] != spec["value"]
        or row.get("rotation", 0)
    ):
        raise ValueError("different or rotated cell content")
    a, c, d, e = spec["region"]
    roi = np.s_[c:e, a:d]
    x, y, r, b = spec["target"]
    target = [(x + r - 1) / 2, (y + b - 1) / 2]
    text = row["value"]
    original = measure(src[roi], spec["region"], len(text))
    actual = measure(plot[roi], spec["region"], len(text))
    if not original or not original["isolated"]:
        raise ValueError("changed source cell")
    anchor = [row["at"][0], -row["at"][1]]
    ref = spec["reference"]
    info = {}
    delta(info, "source_target", original["center"], target)
    delta(info, "anchor_motion", anchor, [spec["at"][0], -spec["at"][1]])
    if ref is not None:
        delta(info, "anchor_reference", anchor, ref)
        info["within_5"] = int(info["anchor_reference"] <= 5)
    predicted = model(row)
    if predicted:
        predicted = dict(
            predicted, center=[anchor[0] + predicted["dx"], anchor[1] + predicted["dy"]]
        )
        delta(info, "prediction_target", predicted["center"], target)
    if actual:
        delta(info, "print_target", actual["center"], target)
        delta(info, "print_source", actual["center"], original["center"])
        info["f1"] = coverage(src[roi], plot[roi])["f1"]
        info["exact"] = 2 * int((src[roi] & plot[roi]).sum()) / (original["ink"] + actual["ink"])
        for key in ("stroke", "w", "h", "ink"):
            info["source_" + key] = original[key]
            info["print_" + key] = actual[key]
            info["diff_" + key] = actual[key] - original[key]
        if actual["gaps"] and original["gaps"]:
            info["source_gap"] = float(np.mean(original["gaps"]))
            info["print_gap"] = float(np.mean(actual["gaps"]))
            info["diff_gap"] = info["print_gap"] - info["source_gap"]
            info["gap_mae"] = float(np.mean(abs(np.subtract(actual["gaps"], original["gaps"]))))
        if predicted:
            delta(info, "print_prediction", actual["center"], predicted["center"])
            info["width_error"] = abs(actual["w"] - predicted["w"])
            info["height_error"] = abs(actual["h"] - predicted["h"])
            if predicted.get("baseline") is not None:
                # The CAD baseline is model-derived. It is not a source annotation.
                line = anchor[1] + predicted["baseline"]
                predicted["baseline_y"] = line
                for arm, ink in (("print", actual), ("source", original)):
                    info[arm + "_above"] = line - ink["top"]
                    info[arm + "_below"] = ink["bottom"] - line
    else:
        info.update(f1=0, exact=0)
    return dict(
        index=spec["index"],
        kind=row["type"],
        style=row.get("style", "CADER"),
        group="digits" if text.isdigit() else "ascii" if text.isascii() else "han",
        count=len(text),
        anchor=anchor,
        reference=ref,
        target=target,
        region=spec["region"],
        source=original,
        print=actual,
        prediction=predicted,
        metrics=info,
    )


def summarize(cases):
    out = {}
    for k in sorted({k for c in cases for k in c["metrics"]}):
        values = np.array([c["metrics"][k] for c in cases if k in c["metrics"]])
        out[k] = dict(
            n=len(values),
            mean=float(values.mean()),
            median=float(np.median(values)),
            mae=float(np.abs(values).mean()),
            p90=float(np.quantile(values, 0.9)),
            max=float(values.max()),
        )
    return dict(
        n=len(cases),
        blank=sum(c["print"] is None for c in cases),
        edge=sum(bool(c["print"] and not c["print"]["isolated"]) for c in cases),
        metrics=out,
    )


def audit(source, proof, plan, specs, model=prediction):
    if (
        not specs
        or len(set(c["index"] for c in specs)) != len(specs)
        or source.shape != proof.shape
    ):
        raise ValueError("missing, duplicated or mismatched windows")
    cases = []
    for spec in specs:
        i = spec["index"]
        if not 0 <= i < len(plan["label_targets"]) or plan["label_targets"][i] != spec["target"]:
            raise ValueError("target order changed")
        cases.append(cell_result(source, proof, plan["entities"][i], spec, model))
    groups = {"all": summarize(cases)}
    for field in ("group", "kind", "style"):
        for value in sorted({r[field] for r in cases}):
            groups[value] = summarize([r for r in cases if r[field] == value])
    return dict(summary=groups, details=cases)


def paired(baseline, final):
    """Use the same entity IDs on both sides, including when TEXT became MTEXT."""
    if (
        baseline["windows"] != final["windows"]
        or baseline["hashes"]["source"] != final["hashes"]["source"]
    ):
        raise ValueError("unmatched source or windows")
    old = {c["index"]: c for c in baseline["details"]}
    latest = {c["index"]: c for c in final["details"]}
    if (
        old.keys() != latest.keys()
        or len(old) != len(baseline["details"])
        or len(latest) != len(final["details"])
    ):
        raise ValueError("changed layout population")
    result = {}
    for kind in ["all", "TEXT", "MTEXT"]:
        members = [i for i, v in latest.items() if kind == "all" or v["kind"] == kind]
        if not members:
            continue
        metrics = {}
        for key in (
            "anchor_reference",
            "print_target",
            "prediction_target",
            "print_prediction",
            "width_error",
            "height_error",
            "f1",
            "exact",
            "gap_mae",
            "diff_stroke",
            "diff_w",
            "diff_h",
        ):
            subset = [
                i for i in members if key in old[i]["metrics"] and key in latest[i]["metrics"]
            ]
            if not subset:
                continue
            before, after = (
                np.array([abs(group[i]["metrics"][key]) for i in subset]) for group in (old, latest)
            )
            gain = (after - before) if key in ("f1", "exact") else (before - after)
            metrics[key] = dict(
                n=len(subset),
                before=float(before.mean()),
                after=float(after.mean()),
                improved=int((gain > 1e-9).sum()),
                regressed=int((gain < -1e-9).sum()),
            )
        result[kind] = dict(
            n=len(members),
            moved=sum(old[i]["anchor"] != latest[i]["anchor"] for i in members),
            metrics=metrics,
        )
    return result
