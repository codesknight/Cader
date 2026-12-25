"""Compare a pixel-only experimental redraw against preserved native text and wiring.

Every drawing stays private. Receipts record unchanged sheets explicitly. The
experimental files are never used as inputs to the interactive drawing route.
"""

import argparse
import json
import shutil
from pathlib import Path

from .corpus_audit import digest


def read(path):
    return json.loads(path.read_bytes())


def _screen(inputs, prior, predicted, item):
    import numpy as np

    from .sheet_benchmark import load_sheet
    from .small_writeback import restore

    ink = load_sheet(inputs, item)
    key = item["id"]
    packet = read(predicted / (key + ".json"))
    data = read(prior / (key + ".json"))
    cad = read(prior / (key + ".cad.json"))
    if any(t["source"] != item for t in (packet, data, cad)):
        raise ValueError("source mismatch")
    targets = list(cad["label_targets"])
    changes, _ = restore(ink, np.zeros_like(ink), data["records"], targets, packet["rows"])
    return len(changes)


def record(folder, prior, predicted, item, count):
    key = item["id"]
    files = (
        {
            suffix: digest(folder / (key + suffix))
            for suffix in (".cad.json", ".dxf", ".text.json", ".metrics.json", ".semantic.json")
        }
        if count
        else {}
    )
    receipt = dict(
        source=item,
        predictions=digest(predicted / (key + ".json")),
        prior=digest(prior / (key + ".cad.json")),
        screened=count,
        files=files,
    )
    with (folder / (key + ".receipt.json")).open("x") as stream:
        json.dump(receipt, stream)


def build(inputs, prior, predicted, ocr, dest):
    from .sheet_dxf import redraw

    dest.mkdir()
    for item in map(json.loads, (inputs / "manifest.jsonl").read_bytes().splitlines()):
        key = item["id"]
        count = _screen(inputs, prior, predicted, item)
        if count:
            filename = key + ".json"
            shutil.copyfile(prior / filename, dest / filename)
            packet = read(predicted / filename)
            redraw((inputs, item, dest, ocr, True), small=packet)
        record(dest, prior, predicted, item, count)


def _f1(metrics):
    if not metrics["recalled"] or not metrics["supported"]:
        return 0.0
    return 2 / (
        metrics["reference_ink"] / metrics["recalled"]
        + metrics["output_ink"] / metrics["supported"]
    )


def verify_trial(trial, prior, predicted, item):
    import ezdxf

    from .sheet_dxf import typed_export

    key = item["id"]
    receipt = read(trial / (key + ".receipt.json"))
    if (
        receipt["source"] != item
        or receipt["predictions"] != digest(predicted / (key + ".json"))
        or receipt["prior"] != digest(prior / (key + ".cad.json"))
    ):
        raise ValueError("trial binding mismatch")
    if not receipt["screened"]:
        if receipt["files"] or (trial / (key + ".dxf")).exists():
            raise ValueError("unexpected redraw for empty trial")
        return None, dict(unchanged=1)
    for suffix in (".cad.json", ".dxf", ".text.json", ".metrics.json", ".semantic.json"):
        if digest(trial / (key + suffix)) != receipt["files"][suffix]:
            raise ValueError("changed trial")
    cad = read(trial / (key + ".cad.json"))
    old = read(prior / (key + ".cad.json"))
    n = len(old["label_targets"])
    if (
        cad["source"] != item
        or old["source"] != item
        or old["label_targets"] != cad["label_targets"][:n]
        or old["entities"][:n] != cad["entities"][:n]
    ):
        raise ValueError("displaced prior text")
    doc = ezdxf.readfile(trial / (key + ".dxf"))
    if any(cad[k] != v for k, v in typed_export(doc, item).items()):
        raise ValueError("DXF readback mismatch")
    added = len(cad["label_targets"]) - n
    trace = read(trial / (key + ".text.json"))["recovery"]["small_writeback"]["accepted"]
    if len(trace) != added:
        raise ValueError("unaccounted writing")
    rows = read(predicted / (key + ".json"))["rows"]
    confirmed = {
        (tuple(row["box"]), row["rotation"], row["binary"][0])
        for row in rows
        if row["binary"][0] == row["grayscale"][0]
    }
    for i, entry in enumerate(trace, n):
        label = cad["entities"][i]
        if (
            entry["index"] != i
            or entry["box"] != cad["label_targets"][i]
            or (tuple(entry["box"]), label["rotation"], label["value"]) not in confirmed
        ):
            raise ValueError("unbound new label")
    before, after = (read(d / (key + ".metrics.json")) for d in (prior, trial))
    links1, links2 = (read(d / (key + ".semantic.json")) for d in (prior, trial))
    delta = _f1(after) - _f1(before)
    return cad, dict(
        reopened=1,
        added=added,
        preview_lower=int(delta < 0),
        preview_higher=int(delta > 0),
        total_delta=delta,
        lead_failure=int(
            after["continuous"] != after["leads"] or after["leads"] != before["leads"]
        ),
        link_change=int(links1["after"] != links2["after"]),
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ("inputs", "prior", "predicted", "ocr", "dest"):
        cli.add_argument(arg, type=Path)
    build(**vars(cli.parse_args()))
