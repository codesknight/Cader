"""One local, source-bound pipeline for native drawings, PDF pages and raster plans."""

import argparse
import hashlib
import json
import os
import re
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

SCHEMA = "cader.engineering.v1"
FORMATS = {
    ".dxf": "dxf",
    ".dwg": "dwg",
    ".pdf": "pdf",
    ".png": "png",
    ".jpg": "jpeg",
    ".jpeg": "jpeg",
}
LIMIT = 256 << 20


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write(path, value):
    with path.open("x", encoding="utf8") as dest:
        json.dump(value, dest, ensure_ascii=True, allow_nan=False, separators=(",", ":"))


def identify(path):
    """Reject a disguised source. A decoder still validates the complete contents."""
    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= LIMIT:
        raise ValueError("invalid source")
    kind = FORMATS.get(path.suffix.lower())
    with path.open("rb") as stream:
        head = stream.read(16384)
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        actual = "png"
    elif head.startswith(b"\xff\xd8\xff"):
        actual = "jpeg"
    elif head.startswith(b"%PDF-"):
        actual = "pdf"
    elif re.match(rb"AC10[0-9]{2}", head):
        actual = "dwg"
    elif head.startswith(b"AutoCAD Binary DXF\r\n\x1a\x00") or re.search(
        rb"(?im)^[ \t]*0[ \t]*\r?\n[ \t]*SECTION[ \t]*\r?\n", head.removeprefix(b"\xef\xbb\xbf")
    ):
        actual = "dxf"
    else:
        raise ValueError("unknown header")
    if kind != actual:
        raise ValueError("signature mismatch")
    return actual


def patch(path, source_hash, *, edits_sha256=None):
    if path is None:
        if edits_sha256 is not None:
            raise ValueError("missing bound edit plan")
        return None
    if path.is_symlink() or not path.is_file():
        raise ValueError("invalid edit plan")
    # Check the exact bytes consumed below before any CAD operation. The
    # interactive approval covers the original encoding and whitespace too.
    with path.open("rb") as stream:
        raw = stream.read(1024**2 + 1)
    if not 0 < len(raw) <= 1024**2:
        raise ValueError("invalid edit plan")
    if edits_sha256 is not None and hashlib.sha256(raw).hexdigest() != edits_sha256:
        raise ValueError("edit plan changed")
    data = json.loads(raw.decode("utf-8-sig"))
    if (
        not isinstance(data, dict)
        or set(data) not in ({"sha256", "edits"}, {"sha256", "edits", "restore"})
        or (
            "restore" in data
            and (
                not isinstance(data["restore"], str)
                or not re.fullmatch("[a-f0-9]{64}", data["restore"])
            )
        )
        or data["sha256"] != source_hash
        or not isinstance(data["edits"], list)
        or not 1 <= len(data["edits"]) <= 1000
    ):
        raise ValueError("edits must bind this input")
    return data


def raster_dxf(image, directory):
    from .sheet_workflow import run

    metrics = run(image, directory)
    if metrics["continuous"] != metrics["leads"]:
        raise ValueError("lead continuity lost")
    return directory / "final" / (metrics["id"] + ".dxf")


def image_plan(source, folder):
    from PIL import Image, ImageOps

    image = folder / "pixels.png"
    with Image.open(source) as view:
        if view.width * view.height > 64_000_000 or getattr(view, "n_frames", 1) != 1:
            raise ValueError("unsupported raster dimensions")
        rgba = ImageOps.exif_transpose(view).convert("RGBA")
        result = Image.new("RGB", rgba.size, "white")
        result.paste(rgba, mask=rgba.getchannel("A"))
        result.save(image)
    path = raster_dxf(image, folder / "raster")
    return path, dict(
        strategy="raster",
        ocr=True,
        review=True,
        units="pixel",
        image_size=list(result.size),
        coordinates="x right, y up, top-left origin",
        warnings=["inferred_geometry"],
    )


def _unique_fields(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError("duplicate network field")
    return obj


def network_params(file, source_hash):
    if file.is_symlink() or not file.is_file() or not 0 < file.stat().st_size <= 4 << 20:
        raise ValueError("invalid network reference")
    raw = file.read_bytes()
    params = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique_fields)
    if not isinstance(params, dict) or params.pop("sha256", None) != source_hash:
        raise ValueError("reference must bind this input")
    if "equipment" in params and not isinstance(params["equipment"], dict):
        raise ValueError("equipment reference must be an object")
    return params, hashlib.sha256(raw).hexdigest()


def check_network(doc, file, source_hash):
    from .native_connections import verify_connections

    params, _ = network_params(file, source_hash)
    return verify_connections(doc, **params)


def native_warnings(data, texts):
    warnings = []
    if data["unsupported"]:
        warnings.append("opaque_entities")
    if any(e.get("unresolved") for e in data["entities"]):
        warnings.append("unresolved_reference")
    if any(k in data["counts"] for k in ("IMAGE", "PDFUNDERLAY", "OLE2FRAME")):
        warnings.append("embedded_content_needs_visual_review")
    if not texts:
        warnings.append("no_native_labels_check_outlines_or_underlays")
    return warnings


def page_model(
    path,
    folder,
    source,
    route,
    audit,
    save_dwg,
    network,
    *,
    native_edit=None,
    proof=None,
    require_ctb=False,
    terminal_review=False,
    terminal_plan=False,
    terminal_trial=None,
):
    """Keep exact DXF bindings alongside the common query/edit index."""
    from .native_block_index import summary as block_summary
    from .native_dxf import describe
    from .native_index import load_for_index

    doc, read_only = load_for_index(path)
    if require_ctb and doc.header.get("$PSTYLEMODE") != 1:
        raise ValueError("monochrome proof requires CTB mode")
    data = describe(doc)
    recovered = block_summary(doc) if read_only else None
    if read_only:
        if save_dwg or audit["edits"] or (recovered and network):
            raise ValueError("index-only fallback")
        if recovered:
            route["block_index"] = recovered
            route["warnings"].append("unnamed_block_index_only")
        else:
            route["warnings"].append("empty_orphan_project_index_only")
    if read_only or terminal_review:
        for entity in data["entities"]:
            entity["editable"] = []
    if not isinstance(data["entities"], list) or not data["entities"]:
        raise ValueError("no engineering entities")
    if "units" not in route:
        route["units"] = "drawing"
    route["insunits"] = int(doc.header.get("$INSUNITS", 0))
    count = len(data["entities"])
    texts = sum(t.get("type") in {"TEXT", "MTEXT", "ATTDEF", "ATTRIB"} for t in data["entities"])
    if route["strategy"] == "native":
        route["warnings"].extend(native_warnings(data, texts))
        route["review"] = bool(route["warnings"])
    passed = None
    if network:
        audit["network"] = check_network(doc, network, source["sha256"])
        passed = audit["network"]["passed"]
        if not passed:
            write(folder / "network-failure.json", audit["network"])
            raise ValueError("reference network mismatch")
        if proof is not None and (
            digest(network) != proof["network_sha256"] or audit["network"] != proof["simulated"]
        ):
            raise ValueError("reopened drawing differs from simulation")
    drawing_hash = digest(path)
    if terminal_review:
        from .terminal_review import multi_stem_followup, review

        if drawing_hash != audit["sha256"]:
            raise ValueError("changed terminal review snapshot")
        # The unreferenced definition has its original objects back in the
        # index. Model-space observations are available, with planning blocked.
        observation = review(
            doc,
            source["sha256"],
            drawing_hash,
            index_only=read_only and not recovered,
            source_path=path,
        )
        target = folder / "terminal-review.json"
        write(target, observation)
        route["terminal_review"] = dict(
            file=target.name, sha256=digest(target), **observation["summary"]
        )
        if followup := multi_stem_followup(observation):
            route["terminal_followup"] = followup
        if terminal_plan:
            from .terminal_plan import plan

            route["terminal_plan"] = plan(
                path, observation, digest(target), warnings=route["warnings"]
            )
        route["review"] = True
    payload = dict(
        schema=SCHEMA,
        source=source,
        route=route,
        backing=dict(file="drawing.dxf", sha256=drawing_hash),
        drawing=data,
        verification=audit,
    )
    del data, doc
    dwg = None
    if save_dwg:
        from .native_dwg import save_copy

        if native_edit is None:
            dwg = save_copy(path, folder)
        else:
            from .native_dwg_edit import save_revision

            original, material, plan = native_edit
            dwg = save_revision(original, material, path, audit, plan)
        if network:
            reopened, limited = load_for_index(dwg.parent / "dwg-read/database.dxf")
            verdict = check_network(reopened, network, source["sha256"])
            write(folder / "network-reopened.json", verdict)
            if limited or not verdict["passed"]:
                raise ValueError("reopened DWG network mismatch")
    if terminal_trial is not None:
        from .terminal_check import verify_output

        route["terminal_check"] = verify_output(terminal_trial, folder, dwg, audit)
        route["review"] = True
    if digest(path) != drawing_hash:
        raise ValueError("changed backing file")
    write(folder / "model.json", payload)
    return dict(
        directory=folder.name,
        entities=count,
        text_entities=texts,
        network_passed=passed,
        model_sha256=digest(folder / "model.json"),
        dxf_sha256=drawing_hash,
        dwg_sha256=digest(dwg) if dwg else None,
        route=route,
    )


def build(
    source,
    folder,
    expected,
    *,
    edits=None,
    edits_sha256=None,
    network=None,
    repair_branch=None,
    repair_terminal=None,
    repair_multiple=None,
    proof_window=None,
    proof_monochrome=False,
    page=None,
    autocad=False,
    save_dwg=False,
    small_text=False,
    small_text_trial=False,
    terminal_review=False,
    terminal_plan=False,
    terminal_check=False,
    terminal_identity=None,
):
    """Source is a private immutable snapshot. Never write to a supplied source path."""
    kind = identify(source)
    if digest(source) != expected:
        raise ValueError("source changed")
    if terminal_identity is not None and (
        not terminal_check or not re.fullmatch("[a-f0-9]{64}", terminal_identity)
    ):
        raise ValueError("unbound terminal identity")
    if terminal_check and (terminal_review or terminal_plan or edits is None):
        raise ValueError("terminal check requires a separate edit request")
    if terminal_review and terminal_plan:
        raise ValueError("choose one terminal mode")
    if (terminal_review or terminal_plan or terminal_check) and (
        kind not in ("dxf", "dwg")
        or (edits is not None and not terminal_check)
        or network is not None
        or repair_branch is not None
        or repair_terminal is not None
        or repair_multiple is not None
        or proof_window is not None
        or proof_monochrome
        or page is not None
        or save_dwg
        or small_text
        or small_text_trial
    ):
        raise ValueError("terminal review requires an unedited DXF or DWG without other modes")
    if not autocad and (kind == "dwg" or save_dwg):
        raise ValueError("AutoCAD authorization required")
    if proof_monochrome and proof_window is None:
        raise ValueError("monochrome requires proof window")
    if proof_window is not None and (
        kind != "dwg"
        or save_dwg
        or edits is not None
        or repair_branch is not None
        or repair_terminal is not None
        or repair_multiple is not None
    ):
        raise ValueError("proof window requires an unedited DWG snapshot")
    if page is not None and (kind != "pdf" or type(page) is not int or page < 1):
        raise ValueError("invalid PDF page")
    if (edits or network) and kind not in ("dxf", "dwg"):
        raise ValueError("edit the verified DXF for inferred input")
    modes = dict(branch=repair_branch, terminal=repair_terminal, multiple=repair_multiple)
    requested = [(key, limit) for key, limit in modes.items() if limit is not None]
    if len(requested) > 1:
        raise ValueError("choose one repair mode")
    repair_kind, repair_limit = requested[0] if requested else ("branch", None)
    proof_name = f"{repair_kind}-repair.json"
    if repair_limit is not None and (not network or edits is not None):
        raise ValueError("repair requires a network without edits")
    proof = None
    plan = patch(edits, expected, edits_sha256=edits_sha256)
    operations = plan["edits"] if plan else None
    if terminal_check:
        from .terminal_check import validate_endpoints

        validate_endpoints(operations)
    if small_text or small_text_trial:
        if kind not in ("png", "jpeg"):
            raise ValueError("small-text review requires an image")
        from .small_review import load_model

        ranker = load_model()
    meta = dict(format=kind, sha256=expected)
    results = []

    def produce(index, material, route, native=False):
        dest = folder / f"sheet-{index}"
        dest.mkdir()
        target = dest / "drawing.dxf"
        if proof is not None:
            write(dest / proof_name, proof)
        trial = None
        if native and operations:
            from .native_dxf import native_copy

            restore = plan.get("restore") if kind == "dxf" else None
            if terminal_check:
                from .terminal_check import preflight

                with TemporaryDirectory(dir=dest) as scratch:
                    candidate = Path(scratch) / "drawing.dxf"
                    inverse = candidate.with_name("rollback.json")
                    result = native_copy(
                        material, candidate, operations, restore=restore, rollback=inverse
                    )
                    trial = preflight(
                        material, candidate, plan, terminal_identity, result, native=kind == "dwg"
                    )
                    for file in (candidate, inverse):
                        with file.open("rb") as src, (dest / file.name).open("xb") as out:
                            shutil.copyfileobj(src, out)
                    if digest(dest / inverse.name) != result["revision"]["rollback"]["sha256"]:
                        raise ValueError("changed staged inverse")
            else:
                result = native_copy(
                    material, target, operations, restore=restore, rollback=dest / "rollback.json"
                )
            if not result["verified"] or result["sha256"] != digest(target):
                raise ValueError("native roundtrip unverified")
        else:
            # Keep the original DXF byte for byte on a read, including opaque custom objects.
            # DWG export and PDF/raster reconstruction already produced a new DXF.
            shutil.copyfile(material, target)
            if digest(target) != digest(material):
                raise ValueError("drawing changed during import")
            result = dict(
                method={"dxf": "exact_copy", "dwg": "autocad_export"}.get(kind, "generated"),
                edits=0,
                sha256=digest(target),
            )
        item = page_model(
            target,
            dest,
            meta,
            route,
            result,
            save_dwg or (kind == "dwg" and bool(operations)),
            network,
            native_edit=(source, material, plan) if kind == "dwg" and operations else None,
            proof=proof,
            require_ctb=proof_monochrome,
            terminal_review=terminal_review or terminal_plan,
            terminal_plan=terminal_plan,
            terminal_trial=trial,
        )
        results.append(item)

    if kind in ("dwg", "dxf"):
        material = source
        if kind == "dwg":
            from .native_dwg import extract

            if proof_window is not None:
                from .native_proof import window

                window(proof_window)
            material = (
                extract(source, folder, terminal_review=True)
                if terminal_review
                else extract(source, folder)
            )
        if repair_limit is not None:
            from .native_branch_repair import plan_branch
            from .native_multiple_repair import plan_multiple
            from .native_terminal_repair import plan_terminal

            params, network_hash = network_params(network, expected)
            planner = dict(branch=plan_branch, terminal=plan_terminal, multiple=plan_multiple)
            try:
                proof = planner[repair_kind](material, params, max_gap=repair_limit)
            except ValueError:
                if repair_kind == "multiple" and digest(network) == network_hash:
                    import ezdxf

                    from .native_connections import verify_connections

                    diagnostic = verify_connections(ezdxf.readfile(material), **params)
                    write(folder / "network-diagnostic.json", diagnostic)
                raise
            if digest(network) != network_hash:
                raise ValueError("changed network")
            proof.update(sha256=expected, network_sha256=network_hash)
            operations = proof["edits"]
            plan = dict(sha256=expected, edits=operations)
        produce(1, material, dict(strategy="native", ocr=False, review=False, warnings=[]), True)
    elif kind == "pdf":
        from .engineering_pdf import convert

        for index, path, route in convert(source, folder, page):
            produce(index, path, route)
    else:
        path, route = image_plan(source, folder)
        if small_text or small_text_trial:
            from .small_review import review, supplements

            extra = review(
                folder / "pixels.png", expected, ranker, limit=1440 if small_text_trial else None
            )
            extra_path = folder / "small-text.json"
            diagnostic = supplements(extra, 1440 if small_text_trial else 960)
            write(extra_path, extra)
            route["small_text"] = dict(
                file=extra_path.name,
                sha256=digest(extra_path),
                candidates=len(extra["rows"]),
                oblique_candidates=len(extra.get("oblique_rows", [])),
                tall_candidates=len(extra.get("tall_rows", [])),
                code_candidates=len(diagnostic["code_rows"]),
                repeat_candidates=len(diagnostic["repeat_rows"]),
                spaced_candidates=len(diagnostic["spaced_rows"]),
                review_attempts=diagnostic["review_attempts"],
                review_only=True,
            )
            if small_text_trial:
                from .small_staged import stage

                route["small_text_trial"] = stage(folder, path, expected, extra)
        produce(1, path, route)
    if not results or digest(source) != expected:
        raise ValueError("unverified run")
    report = dict(
        schema=SCHEMA,
        source=meta,
        original_unchanged=True,
        sheets=results,
        edits=len(operations or []),
        engineering_verified=False,
    )
    if proof_window is not None:
        from .native_proof import plot_snapshot

        if any("block_index" in item["route"] for item in results):
            raise ValueError("index-only fallback")
        report["plot"] = plot_snapshot(source, folder, expected, proof_window, proof_monochrome)
    if proof is not None:
        if digest(network) != proof["network_sha256"]:
            raise ValueError("changed network")
        report[repair_kind + "_repair"] = dict(
            sha256=digest(folder / "sheet-1" / proof_name),
            gap=proof["gap"],
            missed_pairs=proof["missed_pairs"],
        )
    write(folder / "manifest.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("digest")
    parser.add_argument("--authorize-write", action="store_true", required=True)
    parser.add_argument("--autocad", action="store_true")
    parser.add_argument("--save-dwg", action="store_true")
    parser.add_argument("--edits", action="count", default=0)
    parser.add_argument("--edits-sha256", action="append", default=[])
    parser.add_argument("--network", action="store_true")
    parser.add_argument("--repair-branch", type=float)
    parser.add_argument("--repair-terminal", type=float)
    parser.add_argument("--repair-multiple", type=float)
    parser.add_argument("--proof-window")
    parser.add_argument("--proof-monochrome", action="store_true")
    parser.add_argument("--small-text", action="store_true")
    parser.add_argument("--small-text-trial", action="store_true")
    parser.add_argument("--terminal-review", action="store_true")
    parser.add_argument("--terminal-plan", action="store_true")
    parser.add_argument("--terminal-check", action="store_true")
    parser.add_argument("--terminal-identity")
    parser.add_argument("--page", type=int)
    args = parser.parse_args()
    if (
        args.edits > 1
        or args.edits != len(args.edits_sha256)
        or any(not re.fullmatch("[a-f0-9]{64}", value) for value in args.edits_sha256)
    ):
        parser.error("--edits requires one matching --edits-sha256")
    root = (Path.cwd() / ".cader/runs").resolve(strict=True)
    folder = args.directory.resolve(strict=True)
    if (
        not root.is_relative_to(Path.cwd().resolve())
        or folder.parent != root
        or not re.fullmatch(r"engineering-[a-f0-9-]{36}", folder.name)
        or not re.fullmatch("[a-f0-9]{64}", args.digest)
        or (args.autocad and os.name != "nt")
    ):
        raise ValueError("invalid run")
    items = list(folder.glob("source.*"))
    if len(items) != 1 or items[0].resolve().parent != folder:
        raise ValueError("invalid source binding")
    edits = folder / "edits.json" if args.edits else None
    network = folder / "network.json" if args.network else None
    if any(file and file.resolve().parent != folder for file in (edits, network)):
        raise ValueError("invalid reference binding")
    with (folder / "claim.json").open("x") as f:
        json.dump({"source": args.digest, "autocad": args.autocad}, f)
    try:
        build(
            items[0],
            folder,
            args.digest,
            edits=edits,
            edits_sha256=args.edits_sha256[0] if args.edits else None,
            network=network,
            repair_branch=args.repair_branch,
            repair_terminal=args.repair_terminal,
            repair_multiple=args.repair_multiple,
            proof_window=args.proof_window,
            proof_monochrome=args.proof_monochrome,
            small_text=args.small_text,
            small_text_trial=args.small_text_trial,
            terminal_review=args.terminal_review,
            terminal_plan=args.terminal_plan,
            terminal_check=args.terminal_check,
            terminal_identity=args.terminal_identity,
            page=args.page,
            autocad=args.autocad,
            save_dwg=args.save_dwg,
        )
    except Exception as err:
        write(
            folder / "failure.json",
            dict(stage="native-import", error=type(err).__name__, retry=False),
        )
        raise


if __name__ == "__main__":
    main()
