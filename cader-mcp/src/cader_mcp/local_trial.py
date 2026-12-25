"""Local trial editing. Neither native references nor print scores are writer inputs."""

import json
from collections import Counter

import cv2

from .corpus_audit import digest
from .local_patch import splice
from .local_vectors import select
from .sheet_semantics import compare, network
from .small_replay import SINGLE, fingerprints, read


def _metrics(ink, drawing, plan, records, text):
    from .sheet_metrics import paint
    from .sheet_text import paint_text

    leads = [p for rec in records if "shapes" in rec for p in rec["ports"]]
    continuous = 0
    for p in leads:
        x, y = p["start"]
        u, v = p["end"]
        continuous += int(drawing[min(y, v) : max(y, v) + 1, min(x, u) : max(x, u) + 1].all())
    calibrated = {q["index"] for q in text["metrics"]}
    counts = Counter()
    for i, e in enumerate(plan["entities"]):
        kind = e["type"]
        counts[e["layer"] if kind == "LWPOLYLINE" else kind] += 1
        if kind in ("TEXT", "MTEXT"):
            if i in calibrated and not e.get("align") and paint(drawing, e):
                continue
            paint_text(drawing, e)
    kernel = cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))
    return dict(
        id=plan["source"]["id"],
        layers=counts,
        reference_ink=int(ink.sum()),
        output_ink=int(drawing.sum()),
        recalled=int((cv2.dilate(drawing, kernel) & ink).sum()),
        supported=int((cv2.dilate(ink, kernel) & drawing).sum()),
        leads=len(leads),
        continuous=continuous,
    )


def _write(path, data):
    with path.open("x") as f:
        json.dump(data, f)


def freeze(
    prior,
    predictions,
    output,
    item,
    ink,
    before,
    records,
    risk,
    guesses,
    outcomes,
    *,
    prior_plot=None,
    trusted=False,
    reviews=None,
):
    key = item["id"]
    evidence = dict(
        source=item,
        model=SINGLE,
        observations=digest(predictions / (key + ".json")),
        prior=fingerprints(prior, key),
        files={},
        preflight=0,
        attempted=len(guesses),
        engine="content-v3" if reviews is not None else "content-v2" if trusted else "local-v1",
    )
    if reviews is not None:
        evidence["arbitration"] = reviews
    styles = {e.get("style", "CADER") for e in before["entities"][: len(before["label_targets"])]}
    styles.add("CADER")
    outcomes = list(outcomes)
    pending = []
    for g in guesses:
        if g["label"].get("style", "CADER") in styles:
            pending.append(g)
        else:
            outcomes[g["window"]] = "style"
    plan, edits, cuts, states = select(ink, before, records, risk, pending, outcomes)
    _persist(
        prior, output, key, ink, before, records, evidence, plan, edits, cuts, states, prior_plot
    )
    return len(guesses), len(edits)


def _persist(
    prior, output, key, ink, before, records, evidence, plan, edits, cuts, states, prior_plot
):
    """Emit the same byte-level splice and geometry evidence for isolated print experiments."""
    from .small_guard import vectors

    evidence.update(outcomes=states, preflight=len(edits), added=len(edits))
    if edits:
        if prior_plot is not None:
            plan["prior_plot"] = prior_plot
        name = key + ".dxf"
        if plan.get("fonts"):
            from .font_delivery import bind, current

            if bind(current(), plan["entities"], output) != plan["fonts"]:
                raise ValueError("changed SHX")
        with (prior / name).open("rb") as src, (output / name).open("xb") as out:
            evidence["splice"] = splice(src, out, before, edits, cuts)
        image = vectors(output / name, plan, ink.shape)
        old = read(prior / (key + ".semantic.json"))
        graph = read(prior / (key + ".graph.json"))
        actual = network(image, records, graph)
        updated = dict(
            old,
            output_network=actual,
            after=compare(old["source_network"], actual),
            quality_accepted=False,
        )
        text = read(prior / (key + ".text.json"))
        text["recovery"]["coexist"] = dict(accepted=edits, outcomes=states)
        _write(output / (key + ".cad.json"), plan)
        _write(output / (key + ".text.json"), text)
        _write(output / (key + ".graph.json"), graph)
        _write(output / (key + ".semantic.json"), updated)
        _write(output / (key + ".metrics.json"), _metrics(ink, image, plan, records, text))
        evidence["files"] = fingerprints(output, key)
    _write(output / (key + ".receipt.json"), evidence)


def predict(ink, before, records, risk, rows, model_path):
    from .small_coexist import propose
    from .small_rescue import propose as rescue
    from .small_single import confirm, load_model

    model = load_model(model_path, SINGLE)
    guesses, states = propose(
        ink, before, records, risk, rows, lambda line, value: confirm(line, value, model)
    )
    additions = rescue(ink, before, records, risk, rows, states)
    guesses.extend(dict(q, rescue=states[q["window"]]) for q in additions["accepted"])
    return sorted(guesses, key=lambda q: q["window"]), states


def trusted_predict(ink, before, records, risk, rows, model_path, *, gray=None, weighted=False):
    from .small_recover import propose as recover
    from .text_trust import filter_content

    args = ink, before, records, risk, rows
    guesses, states = predict(*args, model_path)
    additions = recover(*args, states, guesses)
    ordered = sorted(guesses + additions, key=lambda g: g["window"])
    if len({g["window"] for g in ordered}) != len(ordered):
        raise ValueError("duplicate content claim")
    accepted, reasons = filter_content(ink, before, rows, ordered, states)
    if gray is None:
        return accepted, reasons
    from .text_arbitration import extend
    from .text_reinstate import reinstate

    accepted, reasons = reinstate(*args, ordered, accepted, reasons)
    return extend(gray, *args, accepted, reasons, weighted=weighted)


def replay(
    inputs,
    prior,
    predictions,
    ocr,
    model_path,
    output,
    item,
    *,
    trusted=False,
    arbitration=False,
    weighted=False,
):
    from .sheet_benchmark import load_gray, load_sheet
    from .small_review import PINNED

    cv2.setNumThreads(1)
    key = item["id"]
    ink = load_sheet(inputs, item)
    raw = read(prior / (key + ".json"))
    before = read(prior / (key + ".cad.json"))
    risk = read(prior / (key + ".text.json"))
    packet = read(predictions / (key + ".json"))
    if (
        not all(f["source"] == item for f in (raw, before, risk, packet))
        or packet["model"] != PINNED
    ):
        raise ValueError("unbound local predictions")
    args = ink, before, raw["records"], risk["preflight"]
    if arbitration:
        guesses, states, reviews = trusted_predict(
            *args, packet["rows"], model_path, gray=load_gray(inputs, item), weighted=weighted
        )
        return freeze(prior, predictions, output, item, *args, guesses, states, reviews=reviews)
    guesses, states = (trusted_predict if trusted else predict)(*args, packet["rows"], model_path)
    return freeze(prior, predictions, output, item, *args, guesses, states, trusted=trusted)


def reconcile(
    prior, key, ink, before, after, records, rows, edits, evidence, calibration, *, gray=None
):
    """Repeat OCR gates and ownership on source pixels before admitting any new TEXT."""
    from .local_patch import check
    from .small_staged import MODEL

    risk = read(prior / (key + ".text.json"))["preflight"]
    args = ink, before, records, risk
    if evidence["engine"] == "content-v3":
        if gray is None:
            raise ValueError("missing grayscale for arbitration")
        weighted = any(q.get("weight_checked") for q in evidence["arbitration"].values())
        candidates, states, reviews = trusted_predict(
            *args, rows, MODEL, gray=gray, weighted=weighted
        )
        if reviews != evidence["arbitration"]:
            raise ValueError("unconfirmed arbitration")
    else:
        infer = trusted_predict if evidence["engine"] == "content-v2" else predict
        candidates, states = infer(*args, rows, MODEL)
    available = {q["window"]: q for q in candidates}
    choices = []
    rescued = set()
    for edit in edits:
        i = edit["window"]
        if i not in available:
            raise ValueError("unconfirmed local edit")
        g = available[i]
        if "rescue" in g or "recover" in g or "arbitration" in g:
            rescued.add(i)
        calibrated = calibration is not None and evidence["engine"] in ("content-v2", "content-v3")
        if "bold" in edit and calibrated:
            from .text_atlas import bold

            g = dict(g, bold=edit["bold"], label=bold(g["label"], *edit["bold"]))
        elif "glyph_pair" in edit and calibrated:
            from .text_atlas import middle, paragraph

            g = dict(
                g, glyph_pair=edit["glyph_pair"], label=paragraph(g["label"], *edit["glyph_pair"])
            )
            if "half_width" in edit:
                g = dict(
                    g,
                    half_width=edit["half_width"],
                    label=middle(g["label"], g["box"], edit["half_width"]),
                )
        elif "atlas" in edit and calibrated:
            from .text_atlas import layout

            g = dict(g, atlas=edit["atlas"], label=layout(g["label"], *edit["atlas"]))
        elif calibration is not None and evidence["engine"] != "content-v3":
            from .small_compensate import compensate

            variants = [
                compensate(g["label"], g["box"], calibration, allow_scale=s) for s in (False, True)
            ]
            if edit["label"] in variants:
                g = dict(g, label=edit["label"])
        choices.append(g)
    expected, confirmed, cuts, _ = select(*args, choices, states)
    if calibration is not None and "prior_plot" in after:
        expected["prior_plot"] = after["prior_plot"]
    if expected != after or edits != confirmed:
        raise ValueError("local edit not reproducible")
    check(
        prior / (key + ".dxf"),
        evidence["files"][".dxf"],
        before,
        confirmed,
        cuts,
        evidence["splice"],
    )
    return rescued
