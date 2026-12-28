"""Trace declared LINE changes through three read-only A3 plot runs.

Only observes stroked straight segments. A vector match is neither proof of
visibility nor evidence for a terminal assignment, a signature or a write.
"""

from collections import Counter
from ctypes import c_float, c_int
from math import dist, isfinite

from terminal_acceptance import _load, _proof_files, _render

# Measured on the current landscape A3 driver. Units are PDF points.
_REGISTRATION = 0.18
_NEIGHBOURHOOD = 1.0


def _segments(pdf):
    import pypdfium2 as pdfium
    import pypdfium2.raw as raw

    lines = Counter()
    with pdfium.PdfDocument(pdf) as doc:
        if len(doc) != 1:
            raise ValueError("expected one A3 page")
        page = doc[0]
        if (
            page.get_rotation() != 0
            or page.get_size() != (1191, 842)
            or page.get_bbox() != (0, 0, 1191, 842)
        ):
            raise ValueError("unsupported A3 page registration")
        for obj in page.get_objects():
            if obj.level or obj.type not in (
                raw.FPDF_PAGEOBJ_PATH,
                raw.FPDF_PAGEOBJ_TEXT,
            ):
                raise ValueError("unsupported plot object")
            if obj.type != raw.FPDF_PAGEOBJ_PATH:
                continue
            fill, stroke = c_int(), c_int()
            if not raw.FPDFPath_GetDrawMode(obj, fill, stroke):
                raise ValueError("missing plot draw mode")
            if not stroke.value:
                continue
            matrix = obj.get_matrix()
            last = None
            for i in range(raw.FPDFPath_CountSegments(obj)):
                part = raw.FPDFPath_GetPathSegment(obj, i)
                x, y = c_float(), c_float()
                if not part or not raw.FPDFPathSegment_GetPoint(part, x, y):
                    raise ValueError("missing plot segment")
                point = matrix.on_point(x.value, y.value)
                if not all(map(isfinite, point)):
                    raise ValueError("nonfinite plot coordinates")
                if (
                    last is not None
                    and raw.FPDFPathSegment_GetType(part) == raw.FPDF_SEGMENT_LINETO
                ):
                    lines[tuple(sorted((last, point)))] += 1
                # Never add a fictitious chord across a curve or a closed subpath.
                last = None if raw.FPDFPathSegment_GetClose(part) else point
    return lines


def _project(doc, handles, window):
    left, bottom, right, top = window
    result = {}
    for entity in doc.modelspace():
        key = entity.dxf.handle
        if key not in handles:
            continue
        if entity.dxftype() != "LINE" or entity.dxf.invisible or key in result:
            raise ValueError("expected a visible model LINE")
        layer = doc.layers.get(entity.dxf.layer)
        if layer.is_off() or layer.is_frozen() or not layer.dxf.plot:
            raise ValueError("expected a printable layer")
        pair = []
        for x, y, z in (entity.dxf.start, entity.dxf.end):
            if not (z == 0 and left <= x <= right and bottom <= y <= top):
                raise ValueError("expected an in-window planar LINE")
            pair.append(
                (
                    (x - left) / (right - left) * 420 * 72 / 25.4,
                    (y - bottom) / (top - bottom) * 297 * 72 / 25.4,
                )
            )
        if pair[0] == pair[1]:
            raise ValueError("degenerate model LINE")
        result[key] = tuple(pair)
    if result.keys() != set(handles):
        raise ValueError("missing model LINE")
    return result


def _error(a, b):
    def gap(pair):
        return max(
            abs(u - v)
            for p, q in zip(a, pair, strict=True)
            for u, v in zip(p, q, strict=True)
        )

    return min(gap(b), gap(b[::-1]))


def _locate(expected, full):
    """Reject ambiguous incidence, including repeated identical occurrences."""
    selected = {}
    for key, target in expected.items():
        candidates = [line for line in full if _error(target, line) <= _REGISTRATION]
        if len(candidates) != 1 or full[candidates[0]] != 1:
            raise ValueError("unresolved vector correspondence")
        selected[key] = candidates[0]
    if len(set(selected.values())) != len(selected):
        raise ValueError("shared vector correspondence")
    return selected


def _trace(original, damaged, a, b):
    before, after = _locate(original, a), _locate(damaged, b)
    # A sub-grid model change can leave the same stroke in both PDF files.
    # Report this explicitly. Never cancel strokes belonging to different handles.
    changed = [k for k in before if before[k] != after[k]]
    if (
        Counter(before[k] for k in changed) != a - b
        or Counter(after[k] for k in changed) != b - a
    ):
        raise ValueError("unexplained or cancelled vector delta")
    return before, after


def _near(x, y, line):
    import numpy as np

    (a, b), (c, d) = line
    dx, dy = c - a, d - b
    if not (dx or dy):
        raise ValueError("collapsed plot segment")
    along = np.clip(((x - a) * dx + (y - b) * dy) / (dx * dx + dy * dy), 0, 1)
    return (x - a - along * dx) ** 2 + (y - b - along * dy) ** 2 <= _NEIGHBOURHOOD**2


def _pixels(images, before, after, scale):
    import numpy as np

    original, damaged, restored = images
    if original.shape != damaged.shape or original.shape != restored.shape:
        raise ValueError("inconsistent raster sizes")
    rows, cols = np.where(original != damaged)
    x, y = (cols + 0.5) / scale, (original.shape[0] - rows - 0.5) / scale
    regions = {k: _near(x, y, v) | _near(x, y, after[k]) for k, v in before.items()}
    coverage = np.sum(list(regions.values()), axis=0)
    return dict(
        changed=len(rows),
        outside=int((coverage == 0).sum()),
        shared=int((coverage > 1).sum()),
        restored=int(np.count_nonzero(original != restored)),
        lines={
            k: dict(near=int(mask.sum()), exclusive=int((mask & (coverage == 1)).sum()))
            for k, mask in regions.items()
        },
    )


def review_plot_changes(runs, source_digests, window, handles):
    """Audit original, damaged and restored runs against separately saved DWG digests.

    Requires stable, declared handles in all three readbacks. Counts nearby
    pixels, not causal attribution. Caller supplies only the affected sheet's
    lines. No inference is made for other pages or for hidden/merged changes.
    """
    if (
        len(runs) != 3
        or len(source_digests) != 3
        or len(set(source_digests)) != 3
        or len({folder.resolve() for folder, _ in runs}) != 3
        or not handles
        or len(set(handles)) != len(handles)
    ):
        raise ValueError("expected three independent proofs and distinct handles")
    left, bottom, right, top = window
    if not (
        all(map(isfinite, window))
        and right > left
        and top > bottom
        and abs((right - left) / (top - bottom) - 420 / 297) < 1e-7
    ):
        raise ValueError("expected a landscape A3 window")
    projected, pdfs, bindings = [], [], []
    for run, digest in zip(runs, source_digests, strict=True):
        record = run[1]
        if record["source"]["sha256"] != digest or not all(
            abs(a - b) <= 1e-6
            for a, b in zip(record["plot"]["window"], window, strict=True)
        ):
            raise ValueError("wrong plot source or window")
        doc, pdf, dxf_hash = _load(*run)
        projected.append(_project(doc, handles, window))
        pdfs.append(pdf)
        bindings.append((dxf_hash, record["plot"]["sha256"]))
        del doc
    original, damaged, restored = projected
    for key in handles:
        if any(
            dist(a, b) > 1e-8 for a, b in zip(original[key], restored[key], strict=True)
        ):
            raise ValueError("restored LINE differs from original")
        if (
            sum(
                dist(a, b) > 1e-8
                for a, b in zip(original[key], damaged[key], strict=True)
            )
            != 1
        ):
            raise ValueError("expected exactly one moved endpoint per LINE")
    a, b, c = map(_segments, pdfs)
    before, after = _trace(original, damaged, a, b)
    scales = {
        str(s): _pixels([_render(pdf, s) for pdf in pdfs], before, after, s)
        for s in (2, 4)
    }
    for run, (dxf_hash, pdf_hash) in zip(runs, bindings, strict=True):
        if _proof_files(*run)[2] != dxf_hash or run[1]["plot"]["sha256"] != pdf_hash:
            raise ValueError("plot binding changed")
    return dict(
        lines=len(handles),
        no_vector_change=[k for k in handles if before[k] == after[k]],
        max_error_pt=max(
            max(_error(original[k], before[k]), _error(damaged[k], after[k]))
            for k in handles
        ),
        neighbourhood_pt=_NEIGHBOURHOOD,
        restored_strokes_equal=a == c,
        scales=scales,
        engineering_verified=False,
        signoff_verified=False,
        write_authorized=False,
    )
