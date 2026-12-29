"""Offline comparison of bound EAGLE projections and their native A3 proofs.

Input: <runs>/<campaign>/public/ contains the pinned .sch and .brd. Each new/<case>/
contains before.dxf, clean.dxf, dwg-edits.json and eight successful CLI JSON logs
({before,fixed,undo,clean}.log and proof{before,fixed,undo,clean}.log). Preserve
the referenced sibling run directories. When present, the projection's summary.json
and wire-order.json are cross-checked against the pinned replay. P3.67 requires
both files and an explicit --p367 because case numbers overlap P3.65.
P3.69 derived controls (9, 10) and P3.70 supply replays (11, 12) require both.

No AutoCAD calls. Only aggregate observations are printed.
"""

import argparse
import json
from collections import Counter
from math import isfinite
from pathlib import Path

import eagle_blind as blind
import eagle_branches as branches
import eagle_centered as centered
import eagle_connectors as connectors
import eagle_double_tee as double_tee_checks
import eagle_fanout as fanout
import eagle_folded as folded
import eagle_net_flags as flags
import eagle_offset_labels as offsets
import eagle_p370 as supply
import eagle_p372 as mic
import eagle_p377 as dual
import eagle_print_paths as paths
import eagle_projection
import eagle_published as published
import eagle_release_links as releases
import eagle_shield as shield
import ezdxf
import numpy as np
import pdfplumber
import walrus_cad
from cader_mcp.native_dwg import _verify
from eagle_recheck import TEE_CAMPAIGNS, tee_edition
from terminal_acceptance import (
    _covers_model,
    _digest,
    _geometry,
    _load,
    _proof_files,
    _render,
)
from walrus_sheet import require, sha


def _json(file):
    return json.loads(file.read_bytes().decode("utf-8-sig"))


def _record(log, runs, source, edits, *, plot=False):
    raw = log.read_text(encoding="utf-8-sig")
    record = json.loads(raw[raw.index("{") :])
    folder = Path(record["runDirectory"]).resolve(strict=True)
    require(
        folder.parent == runs and folder.name.startswith("engineering-"), "foreign run"
    )
    manifest = _json(folder / "manifest.json")
    require(
        record == dict(manifest, ok=True, runDirectory=record["runDirectory"])
        and record["schema"] == "cader.engineering.v1"
        and record["ok"] is True
        and record["original_unchanged"] is True
        and record["engineering_verified"] is False
        and ("plot" in record) == plot
        and type(record["edits"]) is int
        and record["edits"] == edits
        and record["source"]["format"] == source.suffix[1:]
        and record["source"]["sha256"]
        == _digest(source)
        == _digest(folder / ("source" + source.suffix)),
        "source or manifest mismatch",
    )
    (sheet,) = record["sheets"]
    work = folder / "sheet-1"
    require(
        sheet["directory"] == work.name
        and sheet["route"]["strategy"] == "native"
        and sheet["dxf_sha256"] == _digest(work / "drawing.dxf")
        and sheet["model_sha256"] == _digest(work / "model.json"),
        "unbound sheet",
    )
    return folder, record


def _switch_geometry(doc, counts, original):
    """Bind the P3.95 model and readback to its exact board and damage state."""
    expected = {
        "wires": 36,
        "instances": 23,
        "pins": 27,
        "contours": 3652,
        "junctions": 8,
        "pairs": 31 if original else 17,
        "missed": 0 if original else 14,
        "extra": 0,
    }
    require(
        # Include both reference texts of the five-way switch.
        len(doc.modelspace()) == 100
        and counts == expected
        and all(type(value) is int for value in counts.values()),
        "different switch geometry",
    )


def _reference(root, folder, *, p367=False, publication=None):
    key = f"p366-{folder.name}"
    derived = f"p369-{folder.name}" in eagle_projection.P369_EXAMPLES
    direct = f"p372-{folder.name}" in mic.EXAMPLES
    fork = f"p375-{folder.name}" in branches.EXAMPLES
    xbee = f"p377-{folder.name}" in dual.EXAMPLES
    watt = f"p378-{folder.name}" in blind.EXAMPLES
    captions = f"p379-{folder.name}" in published.EXAMPLES
    oriented = flags.key_for(folder.name)
    offset = f"p382-{folder.name}" in offsets.EXAMPLES
    bent = f"p385-{folder.name}" == folded.KEY
    revised = connectors.CASES.get(folder.name)
    tee = tee_edition(int(folder.name)) if folder.name in ("33", "34", "35") else None
    if tee:
        require(
            not p367
            and folder == root / "new" / folder.name
            and (
                root.name != "holdout"
                or root.parent.name == TEE_CAMPAIGNS[int(folder.name)]
            ),
            "different double-tee campaign",
        )
    paired = (
        tee is not None
        or revised
        or bent
        or oriented
        or offset
        or captions
        or watt
        or xbee
        or fork
        or direct
        or f"p371-{folder.name}" in fanout.EXAMPLES
    )
    experimental = paired or f"p370-{folder.name}" in supply.P370_EXAMPLES
    if p367:
        key = f"p367-{folder.name}"
        require(
            key in eagle_projection.multi.P367_EXAMPLES,
            "case not in pinned projections",
        )
    elif tee:
        key = tee.KEY
    elif revised:
        key = revised
    elif bent:
        key = folded.KEY
    elif derived:
        key = f"p369-{folder.name}"
    elif offset:
        key = f"p382-{folder.name}"
    elif oriented:
        key = oriented
    elif captions:
        key = f"p379-{folder.name}"
    elif watt:
        key = f"p378-{folder.name}"
    elif xbee:
        key = f"p377-{folder.name}"
    elif fork:
        key = f"p375-{folder.name}"
    elif direct:
        key = f"p372-{folder.name}"
    elif paired:
        key = f"p371-{folder.name}"
    elif experimental:
        key = f"p370-{folder.name}"
    elif key not in eagle_projection.P366_EXAMPLES:
        key = f"p365-{folder.name}"
        require(key in eagle_projection.P365_EXAMPLES, "case not in pinned projections")
    trial = eagle_projection.replay(root / "public", key)
    damaged, clean, devices, pads, inverse, before, after = trial
    if publication is not None and flags.EXAMPLES.get(key) in flags.CAM_PDF:
        publication["supply_arms"] = flags.cohort.supply_evidence(
            root / "public", flags.EXAMPLES[key], trial
        )
    if tee:
        require(
            sha(damaged) == tee.DAMAGE
            and sha(clean) == tee.INPUTS[0]
            and len(inverse) == 6,
            "different double-tee trial",
        )
        if publication is not None:
            if folder.name in ("34", "35"):
                publication["switch_tee"] = double_tee_checks.switch_evidence(
                    root / "public", trial
                )
                if folder.name == "35":
                    # The separate four-arm refusal has its own damage and controls.
                    import eagle_supply_cross

                    publication["supply_cross"] = eagle_supply_cross.witness(
                        root / "public"
                    )
            else:
                publication["double_tee"] = double_tee_checks.evidence(
                    root / "public", trial
                )
    if publication is not None and key == folded.KEY:
        publication["folded_arms"] = folded.evidence(root / "public", trial)
    if publication is not None and key in connectors.EDITIONS:
        publication["connector_revision"] = connectors.evidence(
            root / "public", trial, halfturn=key == connectors.TURN_KEY
        )
    source = folder / "before.dxf"
    doc = ezdxf.readfile(source)
    handles = [e.dxf.handle for e in doc.modelspace().query('LINE[layer=="WIRE"]')]
    summary, order = folder / "summary.json", folder / "wire-order.json"
    if p367 or derived or experimental or summary.exists() or order.exists():
        require(summary.is_file() and order.is_file(), "incomplete projection metadata")
        expected = {
            "source": _digest(source),
            "damaged": sha(damaged),
            "fixed": sha(clean),
            "before": before,
            "after": after,
        }
        require(
            _json(summary) == json.loads(json.dumps(expected))
            and _json(order) == handles,
            "projection metadata mismatch",
        )
    options = (
        {"supply_review": True, "title": eagle_projection.mic_title(key)}
        if experimental
        else {}
    )
    if folder.name in ("34", "35"):
        require(options["title"] == tee.TITLE, "wrong switch title")
    for source_doc, schematic, original in (
        (doc, damaged, False),
        (ezdxf.readfile(folder / "clean.dxf"), clean, True),
    ):
        counts = eagle_projection.verify_geometry(
            source_doc, schematic, devices, pads, handles, **options
        )
        if folder.name in ("34", "35"):
            _switch_geometry(source_doc, counts, original)
    plans = walrus_cad.plans_for(damaged, devices, pads, inverse, handles)
    if p367:
        require(
            len(plans) == len({p["handle"] for p in plans}) == 6,
            "expected six independent leads",
        )
    elif derived:
        require(
            len(plans) == len(handles) == len(set(handles)) == 4
            and {p["handle"] for p in plans} == set(handles),
            "expected four independent leads",
        )
    elif tee:
        tee.check_plans(inverse, handles, plans, damaged=damaged)
    elif paired:
        fanout.check_plans(inverse, handles, plans)
    elif experimental:
        supply.check_plans(key, handles, plans)
    return clean, damaged, devices, pads, handles, plans


def _runs(folder, *, p367=False):
    if (
        p367
        or f"p366-{folder.name}" in eagle_projection.P366_EXAMPLES
        or f"p369-{folder.name}" in eagle_projection.P369_EXAMPLES
        or f"p370-{folder.name}" in supply.P370_EXAMPLES
        or f"p371-{folder.name}" in fanout.EXAMPLES
        or f"p372-{folder.name}" in mic.EXAMPLES
        or f"p375-{folder.name}" in branches.EXAMPLES
        or f"p377-{folder.name}" in dual.EXAMPLES
        or f"p378-{folder.name}" in blind.EXAMPLES
        or f"p379-{folder.name}" in published.EXAMPLES
        or f"p385-{folder.name}" == folded.KEY
        or folder.name in ("33", "34", "35")
        or folder.name in connectors.CASES
        or flags.key_for(folder.name) is not None
        or f"p382-{folder.name}" in offsets.EXAMPLES
    ) and folder.parents[1].name == "holdout":
        return folder.parents[3]
    return folder.parents[2]


def _saved(folder, tag, source, plan=None, *, p367=False):
    request = _json(plan) if plan else None
    n = len(request["edits"]) if request else 0
    run, record = _record(folder / f"{tag}.log", _runs(folder, p367=p367), source, n)
    saved = run / "sheet-1/dwg-save"
    doc, digest = eagle_projection.read_copy(saved)
    receipt = _json(saved / "receipt.json")
    reopening = _json(saved / "dwg-read/receipt.json")
    require(
        digest == receipt["dwg"] == record["sheets"][0]["dwg_sha256"]
        and receipt["source"] == record["source"]["sha256"]
        and receipt["reopened"] is True
        and receipt["original_unchanged"] is True
        and reopening["original_unchanged"] is True
        and receipt["dxf"] == reopening["dxf"],
        "stale native save or reopen",
    )
    if request:
        revision = receipt["revision"]
        require(
            request == _json(run / "edits.json")
            and request["sha256"] == receipt["source"]
            and revision["inverse_checked"] is True
            and revision["rollback_verified"] is (tag == "undo")
            and revision["rollback"]["sha256"] == _digest(saved / "rollback.json"),
            "unbound edit or rollback",
        )
    else:
        require(
            receipt["source"] == record["sheets"][0]["dxf_sha256"], "altered import"
        )
    _verify(ezdxf.readfile(run / "sheet-1/drawing.dxf"), doc)
    return saved, doc


def _print(folder, tag, saved, doc, *, p367=False):
    proof = _record(
        folder / f"proof{tag}.log",
        _runs(folder, p367=p367),
        saved / "result.dwg",
        0,
        plot=True,
    )
    plot = proof[1]["plot"]
    require(
        plot["review_only"] is True
        and plot["monochrome"] is True
        and plot["file"] == "dwg-proof/proof.pdf"
        and len(plot["window"]) == 4
        and all(type(v) in (int, float) and isfinite(v) for v in plot["window"]),
        "unsupported proof settings",
    )
    printed, pdf, digest = _load(*proof)
    require(
        digest == proof[1]["sheets"][0]["dxf_sha256"]
        and _geometry(doc, printed)[0]
        and all(_covers_model(model, plot["window"]) for model in (doc, printed)),
        "incompatible readback or clipped plot",
    )
    _verify(doc, printed)
    return proof, pdf, printed


def _positioned_text(page):
    # AutoCAD often draws SHX as strokes plus positioned annotations. They
    # are separate from the selectable PDF characters, even when one is empty.
    chars = Counter(
        (c["text"], c["fontname"], *c["matrix"], c["x0"], c["y0"], c["x1"], c["y1"])
        for c in page.chars
    )
    shx = Counter(
        (a["contents"], *a["data"]["Rect"])
        for a in page.annots
        if "SHX" in (a["title"] or "").upper() and a["contents"]
    )
    return chars, shx


def _difference(a, b):
    require(a.shape == b.shape, "incompatible raster sizes")
    return int(np.count_nonzero(a != b))


def _compare(proofs, *, cam=False):
    windows = [proof[1]["plot"]["window"] for proof, _, _ in proofs.values()]
    require(all(window == windows[0] for window in windows), "different print windows")
    text = {}
    for key, (_, pdf, _) in proofs.items():
        with pdfplumber.open(pdf) as book:
            (page,) = book.pages
            text[key] = _positioned_text(page)
    pairs = {"before_undo": ("before", "undo"), "clean_fixed": ("clean", "fixed")}
    results = {}
    for key, (a, b) in pairs.items():
        left, right = proofs[a][2], proofs[b][2]
        match, drift = _geometry(left, right)
        try:
            checked = _verify(left, right)["checked"]
        except ValueError:
            checked = 0
        positioned = text[a] == text[b] if any((*text[a], *text[b])) else None
        results[key] = {
            "geometry": match and bool(checked),
            "drift": drift,
            "checked": checked,
            "text_positions": positioned,
            "changed_pixels": {},
        }
    changed = {}
    for scale in (1, 2):
        rasters = {key: _render(pdf, scale) for key, (_, pdf, _) in proofs.items()}
        dpi = str(72 * scale)
        for key, (a, b) in pairs.items():
            results[key]["changed_pixels"][dpi] = _difference(rasters[a], rasters[b])
        changed[dpi] = _difference(rasters["before"], rasters["fixed"])
    for proof, _, _ in proofs.values():
        require(
            _proof_files(*proof)[2] == proof[1]["sheets"][0]["dxf_sha256"],
            "proof readback changed",
        )
    return {
        **({"supply_spacing": flags.cohort.supply_spacing(text)} if cam else {}),
        "pairs": results,
        "text": {
            k: {"characters": a.total(), "shx_annotations": b.total()}
            for k, (a, b) in text.items()
        },
        "before_fixed_changed_pixels": changed,
        "repair_visible": any(changed.values()),
        "scoped_match": all(
            v["geometry"]
            and v["text_positions"] is True
            and not any(v["changed_pixels"].values())
            for v in results.values()
        ),
    }


def assess(root, case, *, p367=False):
    require(type(case) is int and case >= 0, "expected a nonnegative case index")
    root = root.resolve(strict=True)
    folder = root / "new" / str(case)
    tee = tee_edition(case)
    experimental = (
        f"p370-{case}" in supply.P370_EXAMPLES
        or f"p371-{case}" in fanout.EXAMPLES
        or f"p372-{case}" in mic.EXAMPLES
        or f"p375-{case}" in branches.EXAMPLES
        or f"p377-{case}" in dual.EXAMPLES
        or f"p378-{case}" in blind.EXAMPLES
        or f"p379-{case}" in published.EXAMPLES
        or f"p385-{case}" == folded.KEY
        or tee is not None
        or str(case) in connectors.CASES
        or flags.key_for(case) is not None
        or f"p382-{case}" in offsets.EXAMPLES
    )
    title = (
        (tee.TITLE if case in (34, 35) else None)
        or connectors.EDITIONS.get(connectors.CASES.get(str(case)))
        or eagle_projection.mic_title(f"p385-{case}")
        or eagle_projection.mic_title(f"p382-{case}")
        or eagle_projection.mic_title(flags.key_for(case))
        or eagle_projection.mic_title(f"p379-{case}")
        or eagle_projection.mic_title(f"p378-{case}")
        or eagle_projection.mic_title(f"p377-{case}")
        or eagle_projection.mic_title(f"p375-{case}")
        or eagle_projection.mic_title(f"p372-{case}")
    )
    publication = {}
    clean, damaged, devices, pads, handles, plans = _reference(
        root, folder, p367=p367, publication=publication
    )
    counts = {}
    proofs = {}
    saved = {}
    vector_states = {}
    shield_checks = []
    switch_checks = []
    for tag in ("before", "fixed", "undo", "clean"):
        prev = {"fixed": "before", "undo": "fixed"}.get(tag)
        source = saved[prev] / "result.dwg" if prev else folder / f"{tag}.dxf"
        plan = (
            folder / "dwg-edits.json"
            if tag == "fixed"
            else saved["fixed"] / "rollback.json"
            if tag == "undo"
            else None
        )
        saved[tag], doc = _saved(folder, tag, source, plan, p367=p367)
        if tag == "before":
            expected = eagle_projection.bind_endpoints(doc, plans)
            require(
                _json(folder / "dwg-edits.json")["edits"] == expected,
                "unexpected native edits",
            )
        original = tag in ("clean", "fixed")
        schematic = clean if original else damaged
        counts[tag] = eagle_projection.verify_geometry(
            doc,
            schematic,
            devices,
            pads,
            handles,
            supply_review=experimental,
            title=title,
            native=True,
        )
        if case in (34, 35):
            _switch_geometry(doc, counts[tag], original)
        require(
            not counts[tag]["extra"] and (counts[tag]["missed"] == 0) == original,
            "unexpected connectivity evidence",
        )
        proofs[tag] = _print(folder, tag, saved[tag], doc, p367=p367)
        if (
            tee
            or title in (offsets.TITLE, folded.TITLE, *connectors.EDITIONS.values())
            or title in flags.TITLES.values()
        ):
            plot, file = proofs[tag][0][1]["plot"], proofs[tag][1]
            if title in (folded.TITLE, *connectors.EDITIONS.values()):
                if title == connectors.TURN_TITLE:
                    import eagle_halfturn_plot as plotter
                elif title == connectors.TITLE:
                    import eagle_connector_plot as plotter
                else:
                    plotter = shield
                printed, inspection = plotter.plot(proofs[tag][2], plot, file)
                shield_checks.append(inspection)
            elif tee:
                require(
                    plot["window"] == [-12, -12, 275, 192],
                    "different double-tee plot window",
                )
                with pdfplumber.open(file) as book:
                    (page,) = book.pages
                    printed = paths.strokes(page)
                    if case in (34, 35):
                        import eagle_switch_contacts as switch_contacts
                        import eagle_switch_plot as switch_plot

                        frame, switch_review = switch_plot.check(doc, schematic, page)
                        require(switch_review, "missing switch label evidence")
                        switch_review["contacts"] = (
                            switch_contacts.inspect_layout(doc, page)
                            if case == 35
                            else switch_contacts.inspect(doc, page)
                        )
                        switch_checks.append(switch_review)
            elif title == offsets.TITLE:
                printed = offsets.check_plot(schematic, plot, file)
            else:
                printed = flags.check_plot(
                    schematic,
                    plot,
                    file,
                    release=flags.EXAMPLES[flags.key_for(case)] in releases.EDITIONS,
                )
            wires = {
                h: (
                    tuple(doc.entitydb[h].dxf.start)[:2],
                    tuple(doc.entitydb[h].dxf.end)[:2],
                )
                for h in handles
            }
            changed = {p["handle"] for p in plans}
            vector_states[tag] = (
                paths._register(wires, printed, changed, frame)
                if case in (34, 35)
                else paths.register(wires, printed, changed)
            )
        if title == "P3.79":
            published.check_plot(schematic, proofs[tag][0][1]["plot"], proofs[tag][1])
        if experimental:
            printed_counts = eagle_projection.verify_geometry(
                proofs[tag][2],
                schematic,
                devices,
                pads,
                handles,
                supply_review=True,
                title=title,
                native=True,
            )
            if case in (34, 35):
                _switch_geometry(proofs[tag][2], printed_counts, original)
    if tee:
        publication["print_paths"] = paths.compare(
            vector_states, plans, double_tee=True
        )
    if case in (34, 35):
        require(
            len(switch_checks) == 4
            and isinstance(switch_checks[0], dict)
            and bool(switch_checks[0])
            and all(row == switch_checks[0] for row in switch_checks),
            "different switch print controls",
        )
        publication["switch_tee"].update(switch_checks[0], verified_prints=4)
    if title in (folded.TITLE, *connectors.EDITIONS.values()):
        require(
            len(shield_checks) == 4
            and all(row == shield_checks[0] for row in shield_checks),
            "different folded contact controls",
        )
        label = "folded_arms" if title == folded.TITLE else "connector_revision"
        publication[label].update(shield_checks[0], verified_prints=len(shield_checks))
        publication["print_paths"] = paths.compare(vector_states, plans)
    if title == offsets.TITLE:
        publication["offset_links"] = offsets.witness(root / "public")
        publication["print_paths"] = paths.compare(vector_states, plans)
    if key := flags.key_for(case):
        if title in flags.CENTERED:
            publication["centered_captions"] = centered.grade(
                root / "public", flags.CENTERED[title], proofs
            )
        if flags.EXAMPLES[key] in releases.EDITIONS:
            publication["release_links"] = releases.inspect(root / "public")
        publication["print_paths"] = paths.compare(vector_states, plans)
        publication["net_flags"] = flags.witness(root / "public", flags.EXAMPLES[key])
    if f"p379-{case}" in published.EXAMPLES:
        publication["publication"] = published.witness(root / "public")
    return dict(
        case=case,
        **publication,
        counts=counts,
        covered=True,
        **_compare(
            proofs, cam="supply_arms" in publication and title not in flags.CENTERED
        ),
        engineering_verified=False,
        signoff_verified=False,
        write_authorized=False,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign", type=Path)
    parser.add_argument("cases", type=int, nargs="+")
    parser.add_argument(
        "--p367", action="store_true", help="use the pinned double-tee projections"
    )
    args = parser.parse_args()
    results = [assess(args.campaign, case, p367=args.p367) for case in args.cases]
    print(json.dumps(results, indent=2, allow_nan=False))
    raise SystemExit(0 if all(result["scoped_match"] for result in results) else 1)
