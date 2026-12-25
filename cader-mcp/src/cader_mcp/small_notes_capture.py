"""Explicit offline capture for oblique notes. No CAD, network or default agent route."""

import hashlib
import math
import re
from importlib.util import find_spec
from pathlib import Path

from . import small_notes_adapt as adapt
from . import small_notes_review as notes

MODEL_SHA256 = "6f327246b50388f3c176ae304bd95767ea6dc0c9ae92153ef8cbe210b3c14884"
MAX_READS = 2048
_SCHEMA = "cader.notes-capture.v1"


def _check(condition):
    if not condition:
        raise ValueError("invalid or over-budget local note capture")


def _model_bytes():
    # Never invoke a model resolver. Feed only the validated bytes to ORT.
    spec = find_spec("rapidocr")
    if spec is None or not spec.origin:
        raise ValueError("local RapidOCR installation required")
    path = Path(spec.origin).parent / "models" / "PP-OCRv6_rec_small.onnx"
    _check(path.is_file() and path.stat().st_size == 21_234_383)
    raw = path.read_bytes()
    _check(hashlib.sha256(raw).hexdigest() == MODEL_SHA256)
    return raw


class _Reader:
    def __init__(self):
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self.net = ort.InferenceSession(
            _model_bytes(), sess_options=options, providers=["CPUExecutionProvider"]
        )
        self.input = self.net.get_inputs()[0].name
        keys = self.net.get_modelmeta().custom_metadata_map["character"].splitlines()
        self.chars = ["", *keys, " "]

    def _decode(self, scores, step, align):
        import numpy as np

        ids = scores.argmax(axis=1)
        peaks = scores[np.arange(len(ids)), ids]
        _check(((peaks > 0) & (peaks <= 1)).all())
        valid = np.flatnonzero((ids != 0) & np.r_[True, ids[1:] != ids[:-1]])
        _check(len(valid) <= 128)
        text = "".join(self.chars[ids[t]] for t in valid)
        values = [round(float(scores[t, ids[t]]), 5) for t in valid]
        confidence = float(np.mean(values).round(5)) if values else 0.0
        marks = []
        if align and text == text.strip():
            for t in valid:
                prob = scores[t]
                best = np.argpartition(-prob, 4)[:4]
                top = sorted(best, key=prob.__getitem__, reverse=True)
                alternatives = [[self.chars[k], round(float(prob[k]), 4)] for k in top]
                marks.append(
                    (float(t + 0.5) * step, self.chars[ids[t]], float(prob[ids[t]]), alternatives)
                )
        return [text.strip(), confidence], marks

    def read(self, images, *, align=False):
        """Match the local recognizer's aspect batching and keep optional CTC positions."""
        import cv2
        import numpy as np

        keys = [(im.shape, im.tobytes()) for im in images]
        results = dict.fromkeys(keys)
        unique = sorted(results, key=lambda e: e[0][1] / e[0][0])
        for start in range(0, len(unique), 32):
            group = unique[start : start + 32]
            ratios = [w / h for (h, w), _ in group]
            order = np.argsort(ratios)
            for offset in range(0, len(order), 6):
                indices = order[offset : offset + 6]
                width = int(48 * max(320 / 48, *(ratios[i] for i in indices)))
                _check(width <= 4096)
                batch = np.zeros((len(indices), 3, 48, width), np.float32)
                for j, i in enumerate(indices):
                    shape, raw = group[i]
                    size = min(width, math.ceil(48 * ratios[i]))
                    gray = np.frombuffer(raw, np.uint8).reshape(shape)
                    pixels = cv2.resize(cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR), (size, 48))
                    batch[j, :, :, :size] = pixels.transpose(2, 0, 1).astype("float32") / 127.5 - 1
                (scores,) = self.net.run(None, {self.input: batch})
                _check(
                    scores.ndim == 3 and scores.shape[2] == len(self.chars) and scores.shape[1] > 0
                )
                for i, pred in zip(indices, scores, strict=True):
                    step = group[i][0][0] * width / (48 * len(pred))
                    results[group[i]] = self._decode(pred, step, align)
                del scores, pred
        return [results[key] for key in keys]


def _page(raw, expected):
    _check(isinstance(raw, bytes) and 0 < len(raw) <= 64_000_000)
    _check(hashlib.sha256(raw).hexdigest() == expected)

    from io import BytesIO

    import cv2
    import numpy as np
    from PIL import Image

    from .small_oblique import propose

    try:
        with Image.open(BytesIO(raw), formats=["PNG"]) as image:
            _check(image.width * image.height <= 64_000_000 and image.n_frames == 1)
            size = image.size
            image.verify()
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("a single valid local PNG is required") from exc
    gray = cv2.imdecode(np.frombuffer(raw, np.uint8), 0)
    _check(gray is not None and gray.shape[::-1] == size)
    if np.median(gray[np.ix_([0, -1], [0, -1])]) < 128:
        gray = 255 - gray
    rows = propose(gray, limit=160)
    _check(0 < len(rows) <= 160)
    return gray, rows


def _crops(gray, rows):
    import numpy as np

    from .small_oblique import _rotate

    last = None
    patches = []
    volume = 0
    for row in rows:
        lft, top, right, bottom = row["frame"]
        x, y, a, b = row["interval"]
        _check(0 <= lft < right <= gray.shape[1] and 0 <= top < bottom <= gray.shape[0])
        _check(0 <= x < a <= right - lft and 0 <= y < b <= bottom - top)
        _check(8 <= b - y <= 128 and 2 <= a - x <= 1024)
        volume += (a - x + 10) * (b - y + 10)
        _check(volume <= 2_000_000)
        frame = (*row["frame"], row["deskew"])
        if frame != last:
            ink, _ = _rotate(255 - gray[top:bottom, lft:right], row["deskew"])
            last = frame
        cropped = ink[max(0, y - 5) : b + 5, max(0, x - 5) : a + 5]
        dy, dx = max(0, 5 - y), max(0, 5 - x)
        h, w = cropped.shape
        padded = np.zeros((b - y + 10, a - x + 10), dtype=np.uint8)
        padded[dy : dy + h, dx : dx + w] = cropped
        patches.append(padded)
    return patches


def _tile(ink, scale=3, pad=2):
    import cv2
    import numpy as np

    return cv2.resize(
        255 - np.pad(ink, pad), None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC
    )


def _view(patch, name, row):
    import cv2
    import numpy as np

    ink = patch[5:-5, 5:-5]
    if name == "binary":
        base = 255 - np.pad(ink, 2)
        return cv2.threshold(base, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)[1]
    if name == "sharp":
        return _tile(cv2.addWeighted(ink, 1.65, cv2.GaussianBlur(ink, (3, 3), 0.85), -0.65, 0))
    if name == "scale2":
        return _tile(ink, 2)
    if name == "scale4":
        return _tile(ink, 4, 1)
    if name == "thin":
        return _tile(cv2.erode(ink, np.ones((1, 2), np.uint8)))
    if name == "gamma":
        return _tile(np.uint8(255 * np.power(ink / 255, 1.7)))
    if name == "margin":
        x, y, a, b = row["interval"]
        lft, top, right, bottom = row["frame"]
        expanded = patch[
            4 + (y == 0) : -4 - (b == bottom - top), 4 + (x == 0) : -4 - (a == right - lft)
        ]
        return _tile(expanded, 3, 1)
    if name == "gray":
        return _tile(ink)
    scale = {"wide": 1.36, "narrow": 0.85}[name]
    return cv2.resize(_tile(ink), None, fx=scale, fy=1, interpolation=cv2.INTER_CUBIC)


def _initial(reader, packet, patches):
    rows = packet["oblique_rows"]
    evidence = [dict(profile=notes.ink_profile(p[5:-5, 5:-5]), views={}) for p in patches]
    alignment = []
    for name in ("binary", *notes.VIEWS):
        results = reader.read(
            [_view(p, name, row) for p, row in zip(patches, rows, strict=True)],
            align=name == "gray",
        )
        for row, e, (text, marks) in zip(rows, evidence, results, strict=True):
            if name == "binary":
                row["binary"] = text
                continue
            if name == "gray":
                row["grayscale"] = text
                alignment.append(marks)
            e["views"][name] = text
    for row, e in zip(rows, evidence, strict=True):
        e["window"] = notes.window_key(packet, row)
    return evidence, alignment


def _registration(first, second):
    """Blend only locally supported columns. Leave unmatched target pixels unchanged."""
    import cv2
    import numpy as np

    original = first[5:-5, 5:-5]
    h, w = original.shape
    span = round(1.8 * h)
    radius = max(round(1.3 * h), abs(w - (second.shape[1] - 10)) + 5)
    total = np.zeros_like(original, dtype="float32")
    weights = np.zeros(w, dtype="float32")
    scores = []
    for center in range(0, w, 9):
        x = max(0, center - span // 2)
        stop = min(w, x + span)
        part = original[:, x:stop]
        block = second[:, max(0, x + 5 - radius) : stop + 5 + radius]
        if block.shape[1] < stop - x or block.shape[0] < h or part.std() < 12:
            continue
        peaks = cv2.matchTemplate(block, part, cv2.TM_CCOEFF_NORMED)
        _, best, _, (u, v) = cv2.minMaxLoc(peaks)
        scores.append(best)
        if best < 0.43:
            continue
        alpha = np.hanning(stop - x + 2)[1:-1] * best**2
        weights[x:stop] += alpha
        total[:, x:stop] += block[v : v + h, u : u + stop - x] * alpha
    valid = weights > 0.08
    fraction = float(valid.mean())
    quality = float(np.median(scores)) if scores else 0.0
    if quality < 0.59 or fraction < 0.70:
        return None
    aligned = original.copy()
    aligned[:, valid] = np.clip(total[:, valid] / weights[valid], 0, 255).astype("uint8")
    mean = cv2.addWeighted(original, 0.45, aligned, 0.55, 0)
    views = dict(
        mean=mean,
        strict=np.minimum(original, aligned),
        sharp=cv2.addWeighted(mean, 1.6, cv2.GaussianBlur(mean, (3, 3), 0.88), -0.6, 0),
    )
    return quality, fraction, views


def _edges(patch):
    import cv2

    h, w = patch.shape
    for grow, shift, mode in adapt.EDGE_VIEWS:
        ink = patch[5 - grow + shift : h - 5 + grow + shift, 5 - grow : w - 5 + grow]
        if mode == "sharp":
            ink = cv2.addWeighted(ink, 1.6, cv2.GaussianBlur(ink, (3, 3), 0.8), -0.6, 0)
        yield _tile(ink, pad=1)


def _groups(rows, evidence, lines, patches, marks):
    groups = {}
    registered = {}
    for i, j in adapt._partners(rows, lines).items():
        if i > j or not adapt._disjoint(rows[i], rows[j]):
            continue
        w = evidence[i]["profile"]["width"]
        other = evidence[j]["profile"]["width"]
        if max(w, other) >= 1.2 * min(w, other) or abs(rows[i]["deskew"] - rows[j]["deskew"]) > 5:
            continue
        pair = [_registration(patches[i], patches[j]), _registration(patches[j], patches[i])]
        if any(entry is None for entry in pair):
            continue
        for a, b, (quality, fraction, views) in zip((i, j), (j, i), pair, strict=True):
            registered[a] = views
            groups[a] = dict(
                index=a,
                window=evidence[a]["window"],
                views={},
                partner=b,
                partner_window=evidence[b]["window"],
                fraction=fraction,
                quality=quality,
            )
    for i, (row, seq) in enumerate(zip(rows, marks, strict=True)):
        if row["kind"] != "callout" or not 3 <= len(adapt._HAN.findall(row["grayscale"][0])) <= 10:
            continue
        if not seq or "".join(z[1] for z in seq) != lines[i]:
            continue
        left, right = seq[0][2], seq[-1][2]
        if min(left, right) < 0.65 <= max(left, right):
            groups[i] = dict(
                index=i, window=evidence[i]["window"], ends=[lines[i], left, right], views=[]
            )
    _check(len(groups) <= 64)
    return [groups[k] for k in sorted(groups)], registered


def _secondary(reader, groups, registered, patches):
    pairs = [g for g in groups if "partner" in g]
    for name in adapt.FUSION_VIEWS:
        if not pairs:
            break
        answers = reader.read([_tile(registered[g["index"]][name]) for g in pairs])
        for g, (answer, _) in zip(pairs, answers, strict=True):
            g["views"][name] = answer
    edges = [g for g in groups if "ends" in g]
    if edges:
        answers = reader.read([view for g in edges for view in _edges(patches[g["index"]])])
        records = ((g, spec) for g in edges for spec in adapt.EDGE_VIEWS)
        for (g, spec), (answer, _) in zip(records, answers, strict=True):
            g["views"].append([*spec, answer])


def _local(group, seq, row, patch):
    """Select target-only clips after a single equal-length fusion disagreement."""
    line, candidate = row["baseline"], row["open_candidate"]
    if len(line) != len(candidate) or "".join(m[1] for m in seq) != line:
        return []
    diff = [k for k, c in enumerate(candidate) if line[k] != c]
    if len(diff) != 1 or len(seq) != len(line):
        return []
    k = diff[0]
    if not re.fullmatch(r"(?:[A-Za-z0-9]{2}|[\u3400-\u9fff]{2})", line[k] + candidate[k]):
        return []
    centers = [m[0] / 3 - 2 for m in seq]
    h, w = patch.shape[0] - 10, patch.shape[1] - 10
    if not all(0 <= x <= w for x in centers):
        return []
    local = dict(text=line, position=k, centers=centers, alternatives=seq[k][3], clips=[])
    pending = []
    for span, margin in ((5 * h, 0), (10 * h, 1)):
        if w <= span * 1.2:
            continue
        steps = math.ceil((w - span) / (0.46 * span))
        for t in range(steps + 1):
            start = round(t * (w - span) / steps)
            end = start + span
            if start <= centers[k] <= end:
                ink = patch[5 - margin : h + 5 + margin, start + 5 : end + 5]
                marks = []
                local["clips"].append([start, end, marks])
                pending.append((ink, start, end, marks))
    if pending:
        group["local"] = local
    return pending


def _cost(cache, n, limit):
    groups = cache["groups"]
    edges = sum("ends" in g for g in groups)
    local = [g["local"] for g in groups if "local" in g]
    secondary = (len(groups) - edges) * len(adapt.FUSION_VIEWS) + edges * len(adapt.EDGE_VIEWS)
    secondary += sum(len(item["clips"]) for item in local)
    attempts = (len(notes.VIEWS) + 1) * n + secondary
    # CTC alignment comes from the same grayscale inference, with no extra read.
    _check(secondary + edges + len(local) <= adapt.MAX_READS and attempts <= limit)
    return attempts


def _capture(reader, packet, patches, limit):
    rows = packet["oblique_rows"]
    evidence, marks = _initial(reader, packet, patches)
    layout = notes.review(packet, evidence)
    lines = [s["proposal"] for s in layout["suggestions"]]
    groups, registered = _groups(rows, evidence, lines, patches, marks)
    cache = dict(upstream_sha256=adapt.digest([layout, evidence]), groups=groups)
    _cost(cache, len(rows), limit)
    _secondary(reader, groups, registered, patches)
    first = adapt.review(packet, evidence, cache, expected_sha256=adapt.digest(cache))
    pending = []
    for group in groups:
        if "partner" in group:
            i = group["index"]
            pending.extend(_local(group, marks[i], first["suggestions"][i], patches[i]))
    attempts = _cost(cache, len(rows), limit)
    if pending:
        clips = reader.read([_tile(ink) for ink, *_ in pending], align=True)
        for (_, start, end, target), (_, seq) in zip(pending, clips, strict=True):
            for center, char, prob, _ in seq:
                x = start + center / 3 - 2
                if start <= x <= end:
                    target.append([x, char, prob])
        adapt.review(packet, evidence, cache, expected_sha256=adapt.digest(cache))
    return dict(
        schema=_SCHEMA,
        model_sha256=MODEL_SHA256,
        packet=packet,
        evidence=evidence,
        cache=cache,
        cache_sha256=adapt.digest(cache),
        attempts=attempts,
        limit=limit,
        delivery=False,
        review_only=True,
    )


def capture(raw, *, expected_sha256, limit=MAX_READS):
    """Detect and read a single PNG's oblique notes with a pinned local model.

    Store adapt.digest(result) separately at capture time. Never reinterpret a failed
    or incomplete capture as an empty review. This is a standalone research budget.
    """
    _check(type(limit) is int and 0 < limit <= MAX_READS)
    gray, rows = _page(raw, expected_sha256)
    _check(len(rows) * (1 + len(notes.VIEWS)) <= limit)
    packet = dict(
        source_sha256=expected_sha256,
        pixels_sha256=expected_sha256,
        size=list(gray.shape[::-1]),
        oblique_rows=rows,
        review_only=True,
    )
    patches = _crops(gray, rows)
    return _capture(_Reader(), packet, patches, limit)


def replay(raw, record, *, expected_sha256, capture_sha256):
    """Verify image, sealed capture, actual geometry and ink profiles before review.

    No model loading or OCR during replay. Both expected digests must come from a
    trusted manifest held separately from the record being checked.
    """
    try:
        _check(adapt.digest(record) == capture_sha256)
        fields = {
            "schema",
            "model_sha256",
            "packet",
            "evidence",
            "cache",
            "cache_sha256",
            "attempts",
            "limit",
            "delivery",
            "review_only",
        }
        _check(set(record) == fields)
        _check(record["schema"] == _SCHEMA and record["model_sha256"] == MODEL_SHA256)
        _check(record["delivery"] is False and record["review_only"] is True)
        packet = record["packet"]
        _check(
            set(packet)
            == {
                "source_sha256",
                "pixels_sha256",
                "size",
                "oblique_rows",
                "review_only",
            }
        )
        _check(packet["source_sha256"] == expected_sha256 == packet["pixels_sha256"])
        gray, actual = _page(raw, expected_sha256)
        _check(packet["size"] == list(gray.shape[::-1]) and packet["review_only"] is True)
        rows = packet["oblique_rows"]
        for expected, row in zip(actual, rows, strict=True):
            _check({k: v for k, v in row.items() if k not in ("binary", "grayscale")} == expected)
        evidence = record["evidence"]
        for patch, e in zip(_crops(gray, actual), evidence, strict=True):
            _check(set(e) == {"window", "profile", "views"})
            _check(notes.ink_profile(patch[5:-5, 5:-5]) == e["profile"])
        limit = record["limit"]
        _check(type(limit) is int and 0 < limit <= MAX_READS)
        _check(type(record["attempts"]) is int)
        _check(record["attempts"] == _cost(record["cache"], len(rows), limit))
        result = adapt.review(
            packet, evidence, record["cache"], expected_sha256=record["cache_sha256"]
        )
        return dict(result, capture_attempts=record["attempts"], capture_sha256=capture_sha256)
    except (TypeError, AttributeError, KeyError, IndexError, OverflowError) as exc:
        raise ValueError("invalid note capture") from exc
