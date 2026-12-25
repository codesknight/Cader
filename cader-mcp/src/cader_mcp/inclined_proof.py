"""Experimental, isolated text splices for corroborated shallow-angle Han labels.

A trusted caller freezes local observations with independently verified OCR
receipts. No model, network or CAD write is dispatched here. A successful
splice still needs a separate same-site plot and content review.
"""

import hashlib
import json
import math
import re

import cv2
import numpy as np

from .local_trial import _persist
from .local_vectors import select
from .sheet_benchmark import load_gray
from .small_oblique import _rotate, propose
from .small_replay import fingerprints, read
from .small_review import PINNED
from .spaced_proof import verify_splice
from .text_trial_content import _gray_votes, _score

ENGINE = "inclined-proof-v1"
_WORD = re.compile(r"[\u3400-\u9fff]{2,8}[:：]?")
_SHA = re.compile("[0-9a-f]{64}")


def _number(x):
    return type(x) in (int, float) and math.isfinite(x)


def _index(i):
    return type(i) is int and 0 <= i < 160


def validate_edit(edit):
    """Left-baseline TEXT, or one measured bottom-attached run at the same angle."""
    fields = {"label", "window", "box", "deskew", "contact", "witness", "corroborated_by"}
    label = edit["label"]
    if label.get("type") == "MTEXT":
        from .sheet_paragraph import content, inclined

        if "paragraph" not in label or not inclined(label):
            raise ValueError("unmarked inclined paragraph")
        content(label)
        if any(not 0.4 <= width <= 1.6 for width, _ in label["paragraph"]["runs"]):
            raise ValueError("unbounded inclined width")
        label = dict(label, type="TEXT")
        del label["paragraph"]
    x, y, r, b = box = edit["box"]
    a, c = label["at"]
    theta = edit["deskew"]
    if (
        set(edit) not in (fields, fields | {"index"})
        or ("index" in edit and (type(edit["index"]) is not int or edit["index"] < 0))
        or not _index(edit["window"])
        or not _index(edit["corroborated_by"])
        or edit["witness"] != "inclined"
        or edit["contact"] is not False
        or not isinstance(box, list)
        or any(type(z) is not int for z in box)
        or not (x >= 3 and y >= 3 and 10 <= r - x <= 220 and 8 <= b - y <= 48)
        or set(label) != {"type", "layer", "value", "at", "height", "factor", "rotation"}
        or label["type"] != "TEXT"
        or label["layer"] != "LABELS"
        or not _WORD.fullmatch(label["value"])
        or not isinstance(label["at"], list)
        or not all(
            _number(z) for z in (theta, a, c, label["height"], label["factor"], label["rotation"])
        )
        or not 0.65 <= abs(theta) <= 4
        or label["rotation"] != (-theta) % 360
        or abs(a - x) > 5
        or abs(c + b) > 6
        or not 0.38 * (b - y) <= label["height"] <= 1.15 * (b - y)
        or not 0.4 <= label["factor"] <= 1.6
    ):
        raise ValueError("invalid inclined edit")


def crop(gray, row):
    """Rebuild the exact unpadded source view selected by the local detector."""
    x, y, r, b = row["frame"]
    a, t, u, v = row["interval"]
    oriented, _ = _rotate(255 - gray[y:b, x:r], row["deskew"])
    return oriented[t:v, a:u].copy()


def crop_digest(ink):
    return hashlib.sha256(cv2.imencode(".png", 255 - ink)[1].tobytes()).hexdigest()


def _visually_related(first, second):
    """Verify both global shape and local strokes, with no partial-string donors."""
    if any(max(a, b) > 1.1 * min(a, b) for a, b in zip(first.shape, second.shape, strict=True)):
        return False
    resized = cv2.resize(first, second.shape[::-1], interpolation=cv2.INTER_AREA)

    def related(a, b, minimum):
        if a.std() < 12 or b.std() < 12:
            return False
        score = cv2.matchTemplate(a, b, cv2.TM_CCOEFF_NORMED)[0, 0]
        return score >= minimum

    return related(resized, second, 0.80) and all(
        related(a, b, 0.60)
        for a, b in zip(
            np.array_split(resized, 3, axis=1), np.array_split(second, 3, axis=1), strict=True
        )
    )


def _separate(a, b):
    return a[2] + 4 <= b[0] or b[2] + 4 <= a[0] or a[3] + 4 <= b[1] or b[3] + 4 <= a[1]


def _corroborate(gray, records):
    # A positive independent reading must also match two local views. Empty
    # replies can never corroborate another label. A disagreement is a veto.
    if not 1 <= len(records) <= 32:
        raise ValueError("invalid inclined proof size")
    positions = propose(gray, limit=160)
    views = {}
    anchors = set()
    receipts = set()
    for i, entry in records.items():
        row = entry["row"]
        word, confidence = row["grayscale"]
        other, quality = row["binary"]
        check = entry["independent"]
        if (
            not _index(i)
            or type(entry["window"]) is not int
            or entry["window"] != i
            or i >= len(positions)
            or row != dict(positions[i], grayscale=row["grayscale"], binary=row["binary"])
            or row["review_only"] is not True
            or row["kind"] not in ("paragraph", "callout")
            or not _WORD.fullmatch(word)
            or not isinstance(other, str)
            or not _number(confidence)
            or not 0.98 <= confidence <= 1
            or not _number(quality)
            or not 0 <= quality <= 1
            or (other != word and quality >= 0.95)
            or set(check) != {"receipt_sha256", "crop_sha256", "value"}
            or not isinstance(check["receipt_sha256"], str)
            or not _SHA.fullmatch(check["receipt_sha256"])
            or check["receipt_sha256"] in receipts
            or check["value"] not in ("", word)
        ):
            raise ValueError("unconfirmed local label")
        receipts.add(check["receipt_sha256"])
        patch = crop(gray, row)
        if (
            min(patch.shape) < 8
            or max(patch.shape) > 220
            or crop_digest(patch) != check["crop_sha256"]
        ):
            raise ValueError("different inclined pixels")
        views[i] = patch
        if check["value"] == word == other and quality >= 0.98:
            anchors.add(i)
    if not anchors:
        raise ValueError("missing independent reading")
    cells = [(entry["row"]["box"], 0) for entry in records.values()]
    votes = _gray_votes(gray, cells)
    matched = {
        i
        for i, q in zip(records, votes, strict=True)
        if _score(records[i]["row"]["grayscale"][0], q) == "match"
    }
    anchors &= matched
    result = {i: i for i in anchors}
    for i in sorted(matched - anchors):
        row = records[i]["row"]
        # Only a directly confirmed, disjoint observation can serve as a donor.
        donors = [
            j
            for j in sorted(anchors)
            if records[j]["row"]["grayscale"][0] == row["grayscale"][0]
            and _separate(records[j]["row"]["box"], row["box"])
            and _visually_related(views[i], views[j])
        ]
        if len(donors) == 1:
            result[i] = donors[0]
    return result


def _bind(inputs, prior, packet, expected, item, layouts):
    gray = load_gray(inputs, item)
    key = item["id"]
    payload = packet.read_bytes()
    if hashlib.sha256(payload).hexdigest() != expected:
        raise ValueError("changed inclined observations")
    data = json.loads(payload)
    if (
        data["schema"] != ENGINE
        or data["source"] != item
        or data["model"] != PINNED
        or data["review_only"] is not True
        or data["delivery"] is not False
    ):
        raise ValueError("unbound inclined source")
    records = {q["window"]: q for q in data["observations"]}
    if (
        len(records) != len(data["observations"])
        or not layouts
        or any(not _index(i) or i not in records for i in layouts)
    ):
        raise ValueError("invalid inclined window selection")
    confirmed = _corroborate(gray, records)
    guesses = []
    for i in sorted(layouts):
        row = records[i]["row"]
        label = layouts[i]
        if i not in confirmed or label["value"] != row["grayscale"][0]:
            raise ValueError("unconfirmed inclined edit")
        guesses.append(
            dict(
                label=label,
                window=i,
                box=row["box"],
                deskew=row["deskew"],
                witness="inclined",
                contact=False,
                corroborated_by=confirmed[i],
            )
        )
    before = read(prior / (key + ".cad.json"))
    raw = read(prior / (key + ".json"))
    text = read(prior / (key + ".text.json"))
    if any(record["source"] != item for record in (before, raw, text)):
        raise ValueError("wrong inclined parent")
    ink = (gray < 224).astype(np.uint8)
    result = select(
        ink,
        before,
        raw["records"],
        text["preflight"],
        guesses,
        ["held"] * (max(records) + 1),
        inclined_proof=True,
    )
    if len(result[1]) != len(guesses):
        raise ValueError("inclined strokes not owned")
    trace = dict(
        engine=ENGINE,
        source=item,
        observations=expected,
        prior=fingerprints(prior, key),
        delivery=False,
    )
    return ink, before, raw, result, trace


def prepare(inputs, prior, packet, expected, item, layouts, destination):
    """Create a new research copy only. No original drawing is opened for writing."""
    ink, before, raw, result, trace = _bind(inputs, prior, packet, expected, item, layouts)
    destination.mkdir()
    _persist(prior, destination, item["id"], ink, before, raw["records"], trace, *result, None)


def verify(inputs, prior, packet, expected, item, layouts, output):
    """Independently reconstruct every edit and verify bytes, devices and network."""
    return verify_splice(
        prior, output, item["id"], *_bind(inputs, prior, packet, expected, item, layouts)
    )
