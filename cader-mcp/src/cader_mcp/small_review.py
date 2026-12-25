"""Optional, locally pinned OCR review. The observations never authorize an edit."""

import hashlib
import json
from pathlib import Path

from .sheet_font_inventory import direct

PINNED = "c5279e90697da8483fd91d76deb543898d2b1c5306509b349d8f798e9cd59695"
RANKER = Path(".cader/skills/cad-small-text/ranker.json")


def load_model():
    path = RANKER.absolute()
    if (
        not path.is_file()
        or not 0 < path.stat().st_size < 65536
        or not direct(path)
        or path.resolve(strict=True) != path
        or not path.is_relative_to(Path.cwd().resolve())
    ):
        raise ValueError("local small-text model required")
    with path.open("rb") as f:
        raw = f.read(65536)
    if hashlib.sha256(raw).hexdigest() != PINNED:
        raise ValueError("unverified small-text model")
    return json.loads(raw)["model"]


def review(image, source_hash, model, *, limit=None):
    import cv2
    import numpy as np

    from .small_font_adapt import adapt
    from .small_oblique import propose, recognize
    from .small_read import detect_review

    # Match the benchmark decoder on the transposed, flattened snapshot.
    raw = image.read_bytes()
    gray = cv2.imdecode(np.frombuffer(raw, np.uint8), 0)
    if gray is None:
        raise ValueError("invalid raster snapshot")
    if np.median(gray[np.ix_([0, -1], [0, -1])]) < 128:
        gray = 255 - gray
    budget = 960 if limit is None else limit
    if type(budget) is not int or not 0 < budget <= 2400 or gray.size > 64000000:
        raise ValueError("invalid small-text request")
    # Quarantine non-orthogonal proposals: the writer and font adaptor operate
    # in cardinal directions only. Both detectors share the same OCR budget.
    extra = propose(gray, min(160, budget // 8))
    rows, tall = detect_review(gray, model, limit=budget - len(extra))
    oblique = recognize(gray, extra)
    adaptation = adapt(gray, rows)
    return dict(
        schema="cader.small-text.v1",
        source_sha256=source_hash,
        pixels_sha256=hashlib.sha256(raw).hexdigest(),
        model_sha256=PINNED,
        boxes="pixel, xyxy, half open",
        size=[gray.shape[1], gray.shape[0]],
        page_origin="top-left",
        rows=rows,
        oblique_rows=oblique,
        tall_rows=tall,
        adaptation=adaptation,
        review_only=True,
    )
