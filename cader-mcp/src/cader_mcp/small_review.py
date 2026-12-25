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


def supplements(packet, budget):
    """Validate the bound between the primary queue and the non-writing evidence."""
    primary = packet["rows"]
    fields = ("oblique_rows", "tall_rows", "code_rows", "repeat_rows", "spaced_rows")
    groups = [packet.get(field, []) for field in fields]
    modern = ("code_rows", "repeat_rows", "review_attempts")
    if any(k in packet for k in (*modern, "spaced_rows")) and not all(k in packet for k in modern):
        raise ValueError("incomplete supplemental evidence")
    if not isinstance(primary, list) or any(not isinstance(group, list) for group in groups):
        raise ValueError("invalid small-text queues")
    kept = len(primary) + sum(map(len, groups))
    attempts = packet.get("review_attempts", kept)
    if (
        type(attempts) is not int
        or not kept <= attempts <= budget
        or any(len(group) > cap for group, cap in zip(groups, (160, 96, 192, 192, 96), strict=True))
        or any(
            not isinstance(q, dict) or q.get("review_only") is not True
            for group in groups
            for q in group
        )
        or any(q.get("kind") != "tall_ink" for q in groups[1])
        or any(q.get("kind") != "repeated_code" for q in groups[3])
        or any(q.get("kind") != "spaced_han" for q in groups[4])
        or any(
            not isinstance(q, dict)
            or q.get("review_only")
            or "polygon" in q
            or "deskew" in q
            or q.get("kind")
            in (
                "repeated_code",
                "axis_digit",
                "number_suffix",
                "number_prefix",
                "tall_ink",
                "steep_local",
                "spaced_han",
            )
            for q in primary
        )
    ):
        raise ValueError("unbound supplemental observations")
    return dict(zip(fields, groups, strict=True), review_attempts=attempts)


def _extend(gray, packet, model, budget):
    """Spend only unclaimed slots. Never replace a row in the editable input."""
    from . import small_number_review, small_repeat_review, small_spaced, small_steep

    oblique = packet["oblique_rows"]
    used = len(packet["rows"]) + len(oblique) + len(packet["tall_rows"])
    codes, repeats = [], []
    if used < budget <= 1440 and packet["rows"]:
        numbers = small_number_review.review(gray, packet, model, limit=budget)
        codes = [
            dict(part, covered=group["covered"])
            for group in numbers["splits"]
            for part in group["parts"]
        ]
        codes.extend(numbers["digit_rows"])
        extra = small_repeat_review.review(gray, numbers, limit=budget)
        repeats = extra["repeat_rows"]
        used = extra["total_attempts"]
    free = min(budget - used, min(160, budget // 8) - len(oblique), small_steep.MAX_WINDOWS)
    steep, stats = small_steep.detect(gray, limit=free)
    used += stats["attempts"]
    spaced, tried = small_spaced.detect(gray, packet["rows"], limit=budget - used)
    result = dict(
        packet,
        oblique_rows=oblique + steep,
        steep=stats,
        code_rows=codes,
        repeat_rows=repeats,
        spaced_rows=spaced,
        review_attempts=used + tried,
    )
    supplements(result, budget)
    return result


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
    packet = dict(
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
    return _extend(gray, packet, model, budget)
