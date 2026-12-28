"""Compare two read-only AutoCAD proof runs. Results are scoped, never sign-off."""

import json
from collections import Counter
from hashlib import sha256
from math import dist

import ezdxf
from terminal_copy import _links, signature
from terminal_revision import page_links
from terminal_strip import analyze


def _digest(file):
    if file.is_symlink() or not file.is_file():
        raise ValueError("expected a regular proof file")
    return sha256(file.read_bytes()).hexdigest()


def _proof_files(folder, record, *, portrait=False):
    pdf = folder / "dwg-proof/proof.pdf"
    dxf = folder / "dwg-read/database.dxf"
    receipt = json.loads((folder / "dwg-read/receipt.json").read_bytes())
    plot = record["plot"]
    digest = _digest(folder / "source.dwg")
    if (
        not record["ok"]
        or not record["original_unchanged"]
        or record["edits"] != 0
        or record["source"]["format"] != "dwg"
        or not receipt["original_unchanged"]
        or not (
            digest
            == record["source"]["sha256"]
            == receipt["source"]
            == plot["source_sha256"]
        )
        or receipt["dxf"] != _digest(dxf)
        or plot["sha256"] != _digest(pdf)
        or not plot["monochrome"]
        or plot["paper_mm"] != ([297, 420] if portrait else [420, 297])
    ):
        raise ValueError("inconsistent native proof")
    return dxf, pdf, receipt["dxf"]


def _load(folder, record, *, portrait=False):
    dxf, pdf, digest = _proof_files(folder, record, portrait=portrait)
    return ezdxf.readfile(dxf), pdf, digest


def _covers_model(doc, window):
    from ezdxf import bbox

    left, bottom, right, top = window
    bounds = bbox.extents(doc.modelspace(), fast=True)
    return bool(
        bounds.has_data
        and left <= bounds.extmin.x
        and bottom <= bounds.extmin.y
        and right >= bounds.extmax.x
        and top >= bounds.extmax.y
    )


def _render(file, scale, *, portrait=False):
    import pypdfium2 as pdfium

    with pdfium.PdfDocument(file) as doc:
        if len(doc) != 1:
            raise ValueError("expected a single proof page")
        page = doc[0]
        paper = (297, 420) if portrait else (420, 297)
        if any(
            abs(v * 25.4 / 72 - mm) > 0.5
            for v, mm in zip(page.get_size(), paper, strict=True)
        ):
            raise ValueError("unexpected print size")
        bitmap = page.render(scale=scale, grayscale=True)
        try:
            image = bitmap.to_numpy().copy().squeeze()
            if image.min() >= 250:
                raise ValueError("empty proof")
            return image
        finally:
            bitmap.close()


def _geometry(reference, result):
    """Strict model tags. Only LINE endpoint round-off may use a tolerance."""
    first = signature(reference)
    second = signature(result)
    if first == second:
        return True, 0.0
    # For unequal tags, require matching handles and identical non-coordinate tags.
    from ezdxf.lldxf.tagwriter import TagCollector

    def fields(doc):
        for e in doc.modelspace():
            collector = TagCollector(dxfversion=doc.dxfversion, optional=False)
            e.export_dxf(collector)
            yield e.dxf.handle, collector.tags

    rhs = dict(fields(result))
    largest = 0.0
    for key, tags in fields(reference):
        other = rhs.pop(key, None)
        if other is None or len(tags) != len(other):
            return False, None
        for (code, a), (other_code, b) in zip(tags, other, strict=True):
            if code != other_code:
                return False, None
            if a == b:
                continue
            if reference.entitydb[key].dxftype() != "LINE" or code not in {
                10,
                11,
                20,
                21,
                30,
                31,
            }:
                return False, None
            largest = max(largest, dist([a], [b]))
    return not rhs and largest <= 1e-8, largest


def _editable(doc, report):
    counts = Counter(e.dxftype() for e in doc.modelspace())
    handles = [hit["handle"] for hit in report["hits"] if hit["exact"]]
    return bool(
        handles
        and (counts["TEXT"] or counts["MTEXT"])
        and all(
            doc.entitydb[h].dxftype() == "LINE"
            and not doc.layers.get(doc.entitydb[h].dxf.layer).is_locked()
            for h in handles
        )
    )


def compare_contacts(left, right, a, b):
    """Compare observed same-strip links, including tilted and disputed edges.

    No contact is promoted into the declared horizontal jumper network. The
    check can veto a match even when that network alone looks unchanged.
    """
    from terminal_contact_repair import editable_line
    from terminal_observation import links
    from terminal_strip import primitives

    def collect(doc, report):
        hits = links(report["ports"], primitives(doc)[1])
        strict = Counter(h["pair"] for h in hits if not h["review"])
        review = Counter(
            (h["pair"], h["review"], bool(h["intersections"]))
            for h in hits
            if h["review"]
        )
        return hits, strict, review

    _, expected, pending = collect(left, a)
    hits, observed, review = collect(right, b)
    result = dict(
        strict=[expected.total(), observed.total()],
        review=[pending.total(), review.total()],
        missing=(expected - observed).total(),
        unexpected=(observed - expected).total(),
        review_unchanged=pending == review,
        match=expected == observed and pending == review,
        protected=sum(
            not editable_line(right, h["line"]) for h in hits if not h["review"]
        ),
    )
    if (
        result["missing"] == 2
        and not result["unexpected"]
        and any(
            reason == "duplicate_link" and n == 2
            for (_, reason, _), n in (review - pending).items()
        )
    ):
        from terminal_adjacent import review_models

        # Only an observation from the reference, never an independent
        # declaration. A blocked comparison must remain blocked.
        try:
            detail = review_models(left, right, list(expected))
        except ValueError:
            result["adjacent_review"] = None
        else:
            result["adjacent_review"] = dict(detail, basis="reference_observation")
    return result


def assess(
    before,
    after,
    declared,
    *,
    sheet_map=None,
    expected_frames=None,
    expected_model_sheets=None,
):
    """Each argument is (trusted local run directory, corresponding live-smoke report)."""
    import numpy as np
    from cader_mcp.native_dwg import _verify

    left, pdf1, sha1 = _load(*before)
    right, pdf2, sha2 = _load(*after)
    if before[1]["plot"]["window"] != after[1]["plot"]["window"]:
        raise ValueError("incompatible print windows")
    if not all(
        _covers_model(doc, before[1]["plot"]["window"]) for doc in (left, right)
    ):
        raise ValueError("print window clips model")
    a, b = analyze(left, declared), analyze(right, declared)
    pages = None
    if sheet_map is not None:
        expected = _links(left, a, sheet_map)
        current = _links(right, b, sheet_map)
        pages = bool(expected) and page_links(expected, current)["status"] == "match"
    contacts = compare_contacts(left, right, a, b)
    topology = (
        contacts["match"]
        and a["nets"] == b["nets"]
        and all(v["diagnosis"]["status"] == "declared_pairs_match" for v in [a, b])
    )
    geometry, drift = _geometry(left, right)
    try:
        _verify(left, right)
        native = True
    except ValueError:
        native = False
    editable = _editable(right, b) and contacts["protected"] == 0
    model_sheets = None
    if expected_model_sheets is not None:
        from terminal_exterior import compare_exterior
        from terminal_frame import inspect_model_sheets, sheet_references
        from terminal_titles import compare_titles

        layouts = [
            inspect_model_sheets(d, expected_model_sheets) for d in (left, right)
        ]
        paths = [sheet_references(v, r) for v, r in zip(layouts, (a, b), strict=True)]
        titles = compare_titles((left, right), layouts)
        model_sheets = dict(
            titles=titles,
            exterior=compare_exterior((left, right), layouts),
            frame_counts=[len(v["frames"]) for v in layouts],
            issues=[v["issues"] for v in layouts],
            empty_text=[v["empty_text"] for v in layouts],
            margins=[
                sum(len(f["margin"]) for f in v["frames"].values()) for v in layouts
            ],
            references=[len(p["paths"]) for p in paths],
            same_references=paths[0] == paths[1],
            same_layout=layouts[0] == layouts[1],
            ok=titles["same_fields"]
            and titles["complete_coverage"]
            and titles["consistent_series"]
            and all(v["ok"] for v in layouts)
            and layouts[0] == layouts[1]
            and paths[0] == paths[1]
            and not paths[0]["unresolved"],
        )
    pixels = {}
    frames = {}
    for scale in (2, 4):
        x, y = _render(pdf1, scale), _render(pdf2, scale)
        if x.shape != y.shape:
            raise ValueError("print dimensions differ")
        pixels[str(scale)] = int(np.count_nonzero(x != y))
        if expected_frames is not None:
            from terminal_frame import inspect_frames

            frames[str(scale)] = [inspect_frames(im, expected_frames) for im in (x, y)]
    for (folder, report), expected in ((before, sha1), (after, sha2)):
        if (
            _digest(folder / "dwg-proof/proof.pdf") != report["plot"]["sha256"]
            or _digest(folder / "source.dwg") != report["source"]["sha256"]
            or _digest(folder / "dwg-read/database.dxf") != expected
        ):
            raise ValueError("proof changed")
    return dict(
        scope="declared jumpers and model-space proof",
        topology=topology,
        same_strip_contacts=contacts,
        model_geometry=geometry,
        maximum_coordinate_delta=drift,
        native_comparison=native,
        editable_jumpers=editable,
        changed_pixels=pixels,
        frame_checks=frames or None,
        model_sheets=model_sheets,
        review_contacts=len(b["diagnosis"]["review"]),
        page_links=pages,
        scoped_match=all((topology, geometry, native, editable))
        and not any(pixels.values())
        and all(check["ok"] for pair in frames.values() for check in pair)
        and (model_sheets is None or model_sheets["ok"])
        and pages is not False,
        engineering_verified=False,
        signoff_verified=False,
        write_authorized=False,
    )


def assess_print_set(original, restored, proofs, expected_count, *, guarded=False):
    """Compare each model-frame proof with the same frame of a second revision.

    The two trusted whole-window runs establish document identity. Each key
    in proofs must be a frame handle with exactly two separate read-only runs.
    Guarded proofs use a separate, slightly reduced scale to show the paper
    boundary. They must never substitute for the unpadded print set.
    """
    import numpy as np
    from terminal_exterior import compare_exterior
    from terminal_frame import (
        guarded_window,
        inspect_guarded_frame,
        inspect_model_sheets,
        inspect_registered_frame,
        paper_edge_review,
    )

    inspect = inspect_guarded_frame if guarded else inspect_registered_frame

    anchors = [original, restored]
    models = [_load(*anchor)[0] for anchor in anchors]
    layouts = [inspect_model_sheets(model, expected_count) for model in models]
    frames = layouts[0]["frames"]
    if (
        len(frames) != expected_count
        or set(frames) != set(proofs)
        or layouts[1]["frames"].keys() != frames.keys()
    ):
        raise ValueError("incomplete or unexpected sheet proof set")
    for key, frame in frames.items():
        other = layouts[1]["frames"][key]
        if any(frame[k] != other[k] for k in ("outer", "inner")):
            raise ValueError("sheet geometry changed")
    exterior = compare_exterior(models, layouts)
    mode = "guarded" if guarded else "exact"
    bounded = not exterior["unverified"] and all(
        not view["unbounded"] and not (set(layout["issues"]) - {"outside"})
        for view, layout in zip(exterior["views"], layouts, strict=True)
    )
    pages = {}
    used = set()
    for key, frame in frames.items():
        inputs = proofs[key]
        window = guarded_window(frame) if guarded else frame["outer"]
        pdfs = []
        for run, anchor in zip(inputs, anchors, strict=True):
            folder, record = run
            if (
                folder.resolve() in used
                or record["source"]["sha256"] != anchor[1]["source"]["sha256"]
                or len(record["plot"]["window"]) != 4
                or not all(
                    abs(x - y) <= 1e-6
                    for x, y in zip(record["plot"]["window"], window, strict=True)
                )
            ):
                raise ValueError("stale, reused or misplaced sheet proof")
            used.add(folder.resolve())
            pdfs.append(_proof_files(folder, record)[1])
        pixels = {}
        checks = {}
        for scale in (2, 4):
            a, b = (_render(f, scale) for f in pdfs)
            if a.shape != b.shape:
                raise ValueError("sheet dimensions differ")
            pixels[str(scale)] = int(np.count_nonzero(a != b))
            checks[str(scale)] = [inspect(im, frame) for im in (a, b)]
            if not guarded:
                for check, image in zip(checks[str(scale)], (a, b), strict=True):
                    check["missing_edge_strokes"] = paper_edge_review(image)
        for run in inputs:
            _proof_files(*run)
        isolated = bounded and all(
            not view["contacts"][mode][key] for view in exterior["views"]
        )
        pages[key] = dict(
            window_isolated=isolated,
            changed_pixels=pixels,
            checks=checks,
            match=isolated
            and not any(pixels.values())
            and all(
                z["inner_clear"] and (not guarded or z["guarded_outer_clear"])
                for pair in checks.values()
                for z in pair
            ),
        )
    for anchor in anchors:
        _proof_files(*anchor)
    return dict(
        pages=pages,
        exterior=exterior,
        proof_kind="guarded" if guarded else "exact_window",
        edge_review_pages=None
        if guarded
        else [
            handle
            for handle, item in pages.items()
            if any(
                z["missing_edge_strokes"]
                for pair in item["checks"].values()
                for z in pair
            )
        ],
        scoped_print_match=all(item["match"] for item in pages.values()),
        model_layout_clear=all(layout["ok"] for layout in layouts),
        outer_clipping_verified=False,
        engineering_verified=False,
        signoff_verified=False,
        write_authorized=False,
    )
