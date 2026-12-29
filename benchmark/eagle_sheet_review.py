"""Recheck a registered six-terminal trial from original local evidence.

Only the trusted local launcher supplies the two registration hashes.
This reader cannot start CAD, write files, or authorize a change. Native
revisions and print reads are reconstructed from the captured files, never
from a previous report. The two calibration runs are outside the eight
runs that produced the four saved DWGs and the four independent proofs.
"""

import sys

import eagle_sheet_archive as archive
from cader_mcp.native_dimstyle import _require


def _same(left, right):
    # JSON equality in Python otherwise conflates true, 1 and 1.0.
    _require(archive._canonical(left) == archive._canonical(right))


def _history(a):
    previous = None
    ordinal = 0
    for n, tags in archive._ROLES.items():
        prior = "none" if n == 108 else None
        for tag in tags:
            origin, run = a.folders[n, tag]
            marker = a.record(origin + "/dispatch.json")
            obs = a.record(origin + "/observed.json")
            lock = (origin if n == 107 else origin.rsplit("/", 1)[0]) + "/lock.json"
            stage = {"A": "calibration", "B": "holdout"}.get(tag, tag)
            _require(
                marker["index"] == f"p3{n}-{tag}"
                and obs["stage"] == marker["stage"] == stage
            )
            _require(marker["lock"] == a.digests[lock] and marker["prior"] == prior)
            _require(
                obs["write_authorized"] is False
                and obs["engineering_verified"] is False
            )
            _require(obs["accepted" if n == 105 else "receipt_checked"] is True)
            if previous is not None:
                _require(marker["last"] == previous)
            if ordinal == 0:
                first = marker["previous_count"]
                _require(type(first) is int and first >= 0)
            _same(marker["previous_count"], first + ordinal)
            ordinal += 1
            previous, prior = run, a.digests[origin + "/observed.json"]


def _cli_plot(plot):
    # Python emits integral floats in the manifest and dispatch. Node serializes
    # the same four values as integers. No other coercions are allowed.
    values = plot["window"]
    _require(type(values) is list and len(values) == 4)
    _require(
        all(type(x) is float and x.is_integer() and 0 < abs(x) < 1e5 for x in values)
    )
    return {**plot, "window": [int(x) for x in values]}


def _manifest(a, n, tag):
    origin, run = a.folders[n, tag]
    record = a.record(run + "/manifest.json")
    cli = {**record, "ok": True, "runDirectory": str(a.runs / run)}
    if n == 108:
        cli["plot"] = _cli_plot(record["plot"])
    for name in ("result.log", "cli.out"):
        _same(a.record(origin + "/" + name), cli)
    ext = "dxf" if n < 107 else "dwg"
    edits = 4 if n == 107 else 0
    key = a.digests[origin + "/input." + ext]
    _require(
        key
        == a.digests[run + "/source." + ext]
        == a.record(origin + "/dispatch.json")["sha256"]
    )
    _same(record["source"], {"format": ext, "sha256": key})
    _same(record["edits"], edits)
    _require(
        record["schema"] == "cader.engineering.v1"
        and record["original_unchanged"] is True
    )
    _require(
        record["engineering_verified"] is False and ("plot" in record) == (n == 108)
    )
    (sheet,) = record["sheets"]
    root = run + "/sheet-1"
    _require(sheet["directory"] == "sheet-1" and sheet["network_passed"] is None)
    _require(sheet["route"]["strategy"] == "native")
    _same(sheet["route"]["insunits"], 4)
    _same(sheet["route"]["warnings"], [])
    _require(sheet["model_sha256"] == a.digests[root + "/model.json"])
    verify = a.record(root + "/model.json")["verification"]
    _same(verify["edits"], edits)
    _require(
        verify["sha256"] == sheet["dxf_sha256"] == a.digests[root + "/drawing.dxf"]
    )
    if n != 105:
        _same([sheet["entities"], sheet["text_entities"]], [2541, 724])
    if n < 107:
        _require(sheet["dxf_sha256"] == key)
    return key, sheet, verify


def _export(a, path):
    import eagle_sheet_cycle as cycle

    folder = path + "/dwg-read/"
    return cycle.Export(
        a.content[folder + "source.dwg"],
        a.digests[folder + "source.dwg"],
        a.content[folder + "database.dxf"],
        a.digests[folder + "database.dxf"],
        a.content[folder + "native.txt"],
        a.record(folder + "dispatch.json"),
        a.record(folder + "receipt.json"),
    )


def _saved(a, n, tag, key, sheet):
    origin, run = a.folders[n, tag]
    obs = a.record(origin + "/observed.json")
    ext = "dxf" if n < 107 else "dwg"
    folder = run + "/sheet-1/dwg-save"
    _require(a.digests[folder + "/source." + ext] == obs["source_sha256"] == key)
    result = _export(a, folder)
    _require(
        a.digests[folder + "/result.dwg"]
        == sheet["dwg_sha256"]
        == obs["dwg_sha256"]
        == result.dwg_sha256
    )
    _require(obs["native_sha256"] == result.native_sha256)
    for field, expected in (
        ("source", result.dwg_sha256),
        ("dxf", result.native_sha256),
        ("survey", archive._sha(result.survey)),
        ("original_unchanged", True),
    ):
        _same(result.receipt[field], expected)
    _same(
        result.dispatch,
        {"source": result.dwg_sha256, "target": "database.dxf", "operation": "DXFOUT"},
    )
    if n < 107:
        _same(
            a.record(folder + "/dispatch.json"),
            {"source": key, "target": "result.dwg", "operation": "SAVEAS"},
        )
        receipt = a.record(folder + "/receipt.json")
        _require(
            receipt["source"] == key
            and receipt["dwg"] == result.dwg_sha256
            and receipt["dxf"] == result.native_sha256
        )
        _require(receipt["reopened"] is True and receipt["original_unchanged"] is True)
        _same(receipt["checked"], sheet["entities"])
        _same(receipt["labels"], sheet["text_entities"])
    return result


def _panels(a, n, font_hash):
    from eagle_panel_text import Panel

    lock = a.record(f"p3{n}-20261230/holdout/lock.json")
    _require(lock["host"]["txt.shx"] == font_hash)
    panels, saved = [], []
    for tag in archive._ROLES[n]:
        origin, _ = a.folders[n, tag]
        key, sheet, _ = _manifest(a, n, tag)
        item = _saved(a, n, tag, key, sheet)
        rows = lock["panels" if n == 105 else "sheets"][tag]
        _require(rows["dxf"] == key)
        panels.append(
            Panel(
                a.content[origin + "/input.dxf"],
                item.native,
                key,
                item.native_sha256,
                rows["roles"],
            )
        )
        saved.append(item)
    return panels, saved


def _rollback(a, run, verify, receipt):
    # Staged DXF rollback and DWG rollback name different byte targets.
    # Only the latter can confirm an actual undo of the saved DWG.
    work = run + "/sheet-1"
    staged = work + "/rollback.json"
    native = work + "/dwg-save/rollback.json"
    _same(verify["dwg_revision"], receipt["revision"])
    _same(
        verify["revision"]["rollback"],
        {"file": "rollback.json", "sha256": a.digests[staged]},
    )
    _require(verify["revision"]["rollback_verified"] is False)
    inverse = a.record(native)
    _same(a.record(staged), {**inverse, "sha256": verify["sha256"]})
    _require(inverse["sha256"] == receipt["dwg"])


def _edit(a, tag, movement):
    import eagle_sheet_cycle as cycle

    origin, run = a.folders[107, tag]
    key, sheet, verify = _manifest(a, 107, tag)
    after = _saved(a, 107, tag, key, sheet)
    before = _export(a, run)
    _require(before.dwg_sha256 == key)
    obs = a.record(origin + "/observed.json")
    lock = a.record(origin + "/lock.json")
    plan = a.digests[run + "/edits.json"]
    _require(
        plan
        == a.digests[origin + "/edits.json"]
        == obs["plan"]
        == lock["plan"]
        == a.record(origin + "/dispatch.json")["plan"]
    )
    _require(
        lock["original_moves"] == movement
        and lock["stage"] == tag
        and lock["sha256"] == key
    )
    _require(
        verify["verified"] is True
        and obs["source_native_sha256"] == before.native_sha256
    )
    _same(verify["count"], 2541)
    work = run + "/sheet-1"
    save = work + "/dwg-save"
    receipt = a.record(save + "/receipt.json")
    _rollback(a, run, verify, receipt)
    _require(
        obs["staged"] == sheet["dxf_sha256"]
        and obs["rollback"] == a.digests[save + "/rollback.json"]
    )
    _require(lock["command"] == a.digests[save + "/edits.dat"])
    return cycle.Edit(
        before,
        after,
        a.content[run + "/edits.json"],
        plan,
        a.content[save + "/rollback.json"],
        a.content[save + "/edits.dat"],
        a.content[work + "/drawing.dxf"],
        a.record(save + "/dispatch.json"),
        receipt,
    )


def _print(a, tag, saved):
    origin, run = a.folders[108, tag]
    key, sheet, _ = _manifest(a, 108, tag)
    fresh = _export(a, run)
    proof = run + "/dwg-proof"
    pdf = a.content[proof + "/proof.pdf"]
    obs = a.record(origin + "/observed.json")
    marker = a.record(origin + "/dispatch.json")
    plot = a.record(run + "/manifest.json")["plot"]
    lock = a.record("p3108-20261230/holdout/lock.json")
    selected = lock["selected"][tag]
    _require(
        selected["dwg"]
        == saved.dwg_sha256
        == key
        == a.digests[proof + "/source.dwg"]
        == obs["dwg"]
    )
    _require(
        selected["native"] == saved.native_sha256
        and selected["survey"] == archive._sha(saved.survey)
    )
    _require(obs["native"] == fresh.native_sha256 == sheet["dxf_sha256"])
    _require(obs["survey"] == archive._sha(fresh.survey))
    _require(
        plot["file"] == "dwg-proof/proof.pdf"
        and plot["sha256"] == obs["pdf"] == archive._sha(pdf)
    )
    _require(marker["monochrome"] is lock["monochrome"] is True)
    _require(
        marker["window"]
        == lock["window"]
        == ",".join(map(str, _cli_plot(plot)["window"]))
    )
    _same(lock["stages"], list(archive.STAGES))
    _same(lock["paper"], plot["paper_mm"])
    _require(marker["commands"] == lock["commands"] == obs["registered_commands"])
    _same(marker["edits"], 0)
    _same(
        a.record(proof + "/dispatch.json"),
        {
            "operation": "PLOT",
            "source": key,
            "window": plot["window"],
            "monochrome": True,
        },
    )
    plot = _cli_plot(plot)
    return (
        fresh,
        pdf,
        {
            "stage": tag,
            "plot": {k: v for k, v in plot.items() if k != "file"},
            "sheet": {
                k: sheet[k]
                for k in ("entities", "text_entities", "dwg_sha256", "dxf_sha256")
            },
            "insunits": sheet["route"]["insunits"],
            "warnings": sheet["route"]["warnings"],
        },
    )


def _collect(a):
    _history(a)
    base = archive.CAMPAIGN + "/holdout/"
    font = a.content[base + "txt.shx"]
    digest = archive._sha(font)
    ab, _ = _panels(a, 105, digest)
    panels, (start, reference) = _panels(a, 106, digest)
    movement = a.record("p3106-20261230/holdout/lock.json")["movement_digest"]
    fixed, undo = (_edit(a, t, movement) for t in ("fixed", "undo"))
    saved = (start, reference, fixed.after, undo.after)
    fresh, pdfs, records = zip(
        *(_print(a, t, e) for t, e in zip(archive.STAGES, saved, strict=True)),
        strict=True,
    )
    # The same DWG can produce byte-identical re-exports. Distinct run
    # bindings matter, but equal hashes alone do not imply a repeated run.
    inputs = (a.content[base + "source.sch"], a.content[base + "source.brd"], *panels)
    options = {
        "start": start,
        "reference": reference,
        "fixed": fixed,
        "undo": undo,
        "digest": movement,
        "calibration": {"a": ab[0], "b": ab[1], "font": font, "font_sha256": digest},
    }
    prints = {
        "saved": saved,
        "fresh": fresh,
        "pdfs": pdfs,
        "records": records,
        "font": font,
        "font_sha256": digest,
    }
    return inputs, options, prints


def _ground_reads(a, options):
    # Recheck the order at the interface to the locator. A second read of
    # the same DWG can have identical geometry and a different export.
    fixed, undo = options["fixed"], options["undo"]
    reads = (
        options["start"],
        fixed.before,
        fixed.after,
        undo.before,
        undo.after,
        options["reference"],
    )
    for item, n, tag, before in (
        (reads[0], 106, "damaged", False),
        (reads[1], 107, "fixed", True),
        (reads[2], 107, "fixed", False),
        (reads[3], 107, "undo", True),
        (reads[4], 107, "undo", False),
        (reads[5], 106, "clean", False),
    ):
        origin, run = a.folders[n, tag]
        directory = run if before else run + "/sheet-1/dwg-save"
        field = "source_native_sha256" if before else "native_sha256"
        _require(
            archive._sha(item.native)
            == item.native_sha256
            == a.digests[directory + "/dwg-read/database.dxf"]
            == a.record(origin + "/observed.json")[field]
        )
    return reads


def _inspect(bound, a):
    import eagle_sheet_cycle as cycle
    import eagle_sheet_prints as prints

    inputs, options, pages = _collect(a)
    _require(options["fixed"].after.dwg_sha256 == bound["fixed_dwg_sha256"])
    with cycle.pair.replay.trial.tree._validation():
        report, moves = cycle._verified_cycle(*inputs, **options)
    paper = prints.inspect(**pages, moves=moves)
    _same(paper["registered_prints"], 4)
    _same(paper["repeated_timer_fields"], [2, 2, 2, 2])
    result = {
        "binding": bound,
        "cycle": report,
        "ink": paper["ink"],
        "print_reads": paper["registered_prints"],
        "distinct_runs": len(
            {path for (n, _), (_, path) in a.folders.items() if n != 105}
        ),
        "review_only": True,
        "engineering_verified": False,
        "write_authorized": False,
        "signoff_verified": False,
    }
    if "scope" in bound:
        from eagle_ground_projection import inspect as inspect_ground

        _require(bound["scope"] == "shared_ground")
        # Reuse the exact captured bytes and stage order from _verified_cycle.
        exports = _ground_reads(a, options)
        result["ground"] = inspect_ground(inputs[0], inputs[1], exports)
    return result


def review(action, campaign, index_sha256, fixed_dwg_sha256, *, ground=False):
    try:
        _require(type(ground) is bool and action in ("snapshot", "inspect"))
        binding, a = archive.open_registered(campaign, index_sha256, fixed_dwg_sha256)
        if ground:
            binding = {**binding, "scope": "shared_ground"}
        return binding if action == "snapshot" else _inspect(binding, a)
    except Exception:  # noqa: BLE001 - discard any private context and paths
        raise ValueError("unverified sheet review") from None


if __name__ == "__main__":
    if sys.argv[1:] == ["--help"]:
        print(
            "Usage: python benchmark/eagle_sheet_review.py snapshot|inspect "
            "p3109-20261230 <index-sha256> <fixed-dwg-sha256> [--ground]"
        )
        print(
            "Read the registered four-stage trial. No CAD, model or repair authorization."
        )
        print(
            "--ground also checks two post-reveal schematic cases and their board. "
            "Only trial 3 has native edits."
        )
        raise SystemExit(0)
    try:
        args = sys.argv[1:]
        _require(len(args) == 4 or (len(args) == 5 and args[-1] == "--ground"))
        receipt = review(*args[:4], ground=len(args) == 5)
        print(archive._canonical(receipt).decode("ascii"))
    except Exception:  # noqa: BLE001 - never emit the underlying exception
        raise SystemExit("unverified") from None
