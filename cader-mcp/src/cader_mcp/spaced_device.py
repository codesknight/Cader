"""Compare CID glyph placements inside a verified AutoCAD A3 proof.

A nominally identical glyph can rasterize differently at another sample site.
The searchable text matrix may be invisible (3 Tr). It only predicts position.
Use spaced_outline for filled polygons, then verify the entire same-site print.
"""

import hashlib
import io
from itertools import groupby

import numpy as np

from .spaced_baseline import samples
from .text_phase_fit import _device


def read_glyphs(raw, expected_pdf, labels):
    """Read a single, caller-pinned, horizontal MTEXT specimen sheet in emission order."""
    import pdfplumber

    if (
        not isinstance(raw, bytes)
        or not 0 < len(raw) <= 32_000_000
        or hashlib.sha256(raw).hexdigest() != expected_pdf
        or not 1 <= len(labels) <= 2048
    ):
        raise ValueError("unbound device proof")
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        if len(pdf.pages) != 1:
            raise ValueError("single page required")
        page = pdf.pages[0]
        if (page.width, page.height) != (1191, 842) or page.rotation:
            raise ValueError("unexpected device media")
        letters = iter(page.chars)
        results = []
        for label in labels:
            if label["type"] != "MTEXT" or label.get("rotation", 0) != 0:
                raise ValueError("horizontal specimen required")
            runs = []
            for char in label["value"]:
                event = next(letters, None)
                if (
                    event is None
                    or event["text"] != char
                    or not event["upright"]
                    or not event["fontname"]
                ):
                    raise ValueError("different text or order on device")
                runs.append((event["fontname"], *event["matrix"], event["adv"], event["size"]))
            results.append(runs)
        if next(letters, None) is not None:
            raise ValueError("extra printed glyph")
    return results


def _relative(control, run, move):
    """Check every glyph including internal spaces at the plotter step of 0.12 pt."""
    if not control or len(run) != len(control):
        raise ValueError("missing glyphs")
    before, after = (np.asarray([q[1:] for q in seq], dtype=float) for seq in (control, run))
    if (
        before.shape != (len(control), 8)
        or after.shape != before.shape
        or not np.isfinite([before, after]).all()
        or not np.allclose(before[:, :4], [0.12, 0, 0, 0.12], atol=1e-7, rtol=0)
        or not np.allclose(move, np.rint(move), atol=1e-4, rtol=0)
    ):
        raise ValueError("unmeasured device grid")
    if any(a[0] != b[0] for a, b in zip(control, run, strict=True)):
        return False
    delta = after - before
    delta[:, 4:6] -= 0.12 * np.rint(move)
    return bool(np.abs(delta).max() < 1e-6)


def choose(original, box, bearings, registration, printed, glyphs):
    """Compare a verified row of physical samples to its control and choose a stable offset.

    Only take the center of a range of at least three matching positions.
    This avoids using a single boundary point favored by grid rounding.
    """
    _device(registration.size, 600, (1191, 842))
    width, height = registration.size
    units = 600 / 25.4 * min(420 / width, 297 / height)
    scale = 1 + registration.applied[2]
    candidates = [original, *samples(original, box, bearings)]
    hits = []
    for i, (label, device, run) in enumerate(zip(candidates, printed, glyphs, strict=True)):
        if (
            len(run) != len(label["value"])
            or {**label, "at": device["at"], "height": round(label["height"] / scale, 7)} != device
        ):
            raise ValueError("different sample style or geometry")
        if not i:
            control = run
            start = np.asarray(device["at"])
        move = np.asarray(device["at"]) - start - (np.asarray(label["at"]) - original["at"]) / scale
        if _relative(control, run, move * units) and i:
            hits.append((i, label["paragraph"]["vertical"]))
    options = []
    for _, seq in groupby(enumerate(hits), key=lambda pair: (pair[1][0] - pair[0], pair[1][1])):
        indices = [hit[0] for _, hit in seq]
        if len(indices) >= 3:
            i = indices[len(indices) // 2]
            label = candidates[i]
            options.append((abs(label["at"][1] + box[3] - 1), -len(indices), i))
    return candidates[min(options)[-1]] if options else None
