"""Independent spelling veto for isolated local TEXT and MTEXT proposals.

Source evidence is computed before considering the plot. A plot of a mistaken
transcription can read perfectly. No decision grants permission to edit.
"""

import re
from collections import defaultdict
from numbers import Real

import cv2
import numpy as np

from .sheet_glyph_verify import read_images
from .sheet_spotter import isolate_rules
from .text_corroborate import _alternatives, _fit, _overlap
from .text_trust import SUPPORT, clearance
from .text_verifier import evidence

_SPELLING = re.compile(r"[0-9A-Za-z一-龥]+")
_CONTENT = SUPPORT | {"adjudicated", "supported", "whole_cell", "whole_views", "whole_fragment"}


def _readable(vote):
    return (
        isinstance(vote, (tuple, list))
        and len(vote) == 2
        and isinstance(vote[0], str)
        and bool(vote[0])
        and isinstance(vote[1], Real)
        and not isinstance(vote[1], bool)
        and 0 <= vote[1] <= 1
    )


def _crop(image, box, turn, pad=0):
    x, y, r, b = box
    return np.rot90(image[y - pad : b + pad, x - pad : r + pad], -int(turn) // 90)


def _gray_votes(image, cells):
    """Two related views of the raw grayscale. Do not prompt the recognizer."""
    result = []
    for start in range(0, len(cells), 16):
        views = []
        for box, turn in cells[start : start + 16]:
            for margin in (0, 2):
                roi = _crop(image, box, turn, margin)
                h, w = roi.shape
                view = cv2.resize(roi, (round(w * 48 / h), 48), interpolation=cv2.INTER_CUBIC)
                views.append(cv2.cvtColor(view, cv2.COLOR_GRAY2BGR))
        readings = read_images(views)
        if not readings or len(readings) != len(views):
            result.extend([()] * (len(views) // 2))
        else:
            result.extend(zip(readings[::2], readings[1::2], strict=True))
    return result


def _score(word, votes):
    if len(votes) != 2 or not all(map(_readable, votes)):
        return "uncertain"
    if any(t and t != word and p >= 0.97 for t, p in votes):
        return "conflict"
    if all(t == word and p >= 0.93 for t, p in votes) and max(p for _, p in votes) >= 0.98:
        return "match"
    return "uncertain"


def _soft(mask):
    return cv2.GaussianBlur(mask.astype(np.float32), (3, 3), 0.6)


def _cell(image, box, angle):
    if (
        type(angle) not in (int, float)
        or angle not in (0, 90, 180, 270)
        or not isinstance(box, (list, tuple))
        or len(box) != 4
        or any(type(v) is not int for v in box)
    ):
        return False
    x, y, r, b = box
    h, w = (r - x, b - y) if angle % 180 else (b - y, r - x)
    return (
        2 <= x < r <= image.shape[1] - 2
        and 2 <= y < b <= image.shape[0] - 2
        and 7 <= h <= 160
        and 0.2 * h <= w <= min(720, 16 * h)
    )


def _donors(clean, observations):
    """Find agreeing readings, then check visual independence at use time."""
    peers = defaultdict(list)
    for o in observations:
        if (
            not isinstance(o, dict)
            or o.get("ambiguity") is not False
            or not (
                _readable(o.get("binary"))
                and _readable(o.get("grayscale"))
                and _cell(clean, o.get("box"), o.get("rotation"))
            )
        ):
            continue
        a, p = o["binary"]
        b, q = o["grayscale"]
        if a == b and min(p, q) >= 0.8 and max(p, q) >= 0.98:
            peers[a, o["rotation"]].append(o["box"])
    return peers


def _repeated(clean, line, box, turn, donors):
    x, y, r, b = box
    h, w = line.shape
    for a, c, d, e in donors:
        if a < r and d > x and c < b and e > y:
            continue
        peer = _crop(clean, [a, c, d, e], turn)
        if not (0.8 <= peer.shape[0] / h <= 1.25 and 0.8 <= peer.shape[1] / w <= 1.25):
            continue
        resized = cv2.resize(peer.astype(np.float32), (w, h), interpolation=cv2.INTER_AREA)
        if _overlap(_soft(line), _soft(resized)) >= 0.95:
            return True
    return False


def _segments(source, render, length, floor):
    """Approximate the weakest part, so a missing character cannot hide in the mean."""
    cuts = np.linspace(0, source.shape[1], length + 1, dtype=int)
    for a, b in zip(cuts[:-1], cuts[1:], strict=True):
        left, right = source[:, a:b], render[:, a:b]
        if a == b or min(left.mean(), right.mean()) < 0.01 or not _overlap(left, right) >= floor:
            return False
    return True


def _check_shape(line, word, alternatives, repeat):
    """A disjoint repeat may resolve a small positive margin, never a losing one."""
    if not 0.025 <= line.mean() <= 0.90:
        return "uncertain"
    source = _soft(line)
    fit = _fit(source, word)
    if not fit or not 0.0 <= fit[0] <= 1:
        return "uncertain"
    score, render = fit
    for alt in sorted(set(_alternatives(word)) | alternatives):
        if not alt or alt == word:
            continue
        if len(alt) > 12 or not _SPELLING.fullmatch(alt):
            return "uncertain"
        rival = _fit(source, alt)
        if not rival or not 0.0 <= rival[0] <= 1:
            return "uncertain"
        margin = (score - rival[0]) * len(word)
        if margin <= 0:
            return "conflict"
        if margin < 0.015 and not (repeat and margin >= 0.01 and not word.isdigit()):
            return "uncertain"
    if score < 0.92:
        return "uncertain"
    if len(word) == 1:
        paired = evidence(line, word)
        if not paired or not 0.5 <= paired[0] <= 1:
            return "uncertain"
    if not _segments(source, render, len(word), 0.82 if word.isascii() else 0.88):
        return "uncertain"
    return "match"


def _match(clean, entry, observations, peers, source_votes):
    label = entry["label"]
    word = label["value"]
    box = entry["box"]
    angle = label.get("rotation", 0)
    line = _crop(clean, box, angle)
    compact = word.isdigit() and len(word) == 2 and line.shape[1] <= line.shape[0]
    if clearance(clean, box, angle) < (0.5 if compact else 1 if len(word) == 1 else 0.9):
        return "fragment"
    if (result := _score(word, source_votes)) != "match":
        return result
    alternatives = set()
    if observations is not None:
        i = entry["window"]
        if type(i) is not int or not 0 <= i < len(observations):
            return "unbound"
        observation = observations[i]
        if (
            not isinstance(observation, dict)
            or observation.get("box") != box
            or observation.get("rotation") != angle
            or observation.get("ambiguity") is not False
        ):
            return "unbound"
        votes = (observation.get("binary"), observation.get("grayscale"))
        if not all(map(_readable, votes)) or not any(t == word and p >= 0.93 for t, p in votes):
            return "uncertain"
        if any(t and t != word and p >= 0.97 for t, p in votes):
            return "conflict"
        alternatives.update(t for t, _ in votes if t and t != word)
    repeat = _repeated(clean, line, box, angle, peers[word, angle])
    return _check_shape(line, word, alternatives, repeat)


def _plot_match(original, candidate, length):
    """Only compensate a thinner print after both raw grayscale views agree."""
    x, y, w, h = cv2.boundingRect(candidate)
    if not w:
        return False
    model = cv2.resize(candidate[y : y + h, x : x + w].astype(np.float32), original.shape[::-1])
    source = _soft(original)
    raw = _soft(model)
    if not _segments(source, raw, length, 0.55):
        return False
    score = _overlap(source, raw)
    if score >= 0.75:
        return True
    if score < 0.70 or model.mean() > 0.8 * original.mean():
        return False
    thicker = cv2.dilate(model, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
    return _overlap(source, _soft(thicker)) >= 0.78


def inspect(gray, entries, observations=None, *, proof=None):
    """Return one review status per input entry. Inputs are original 8-bit grayscale.

    Observations, when provided, are indexed by the existing proposal window.
    Without them a stricter contrast margin is required. Only a matching
    independently reopened proof can yield 'supported'. A caller must still
    verify the job's source, DWG, entities, local overlap and electrical graph.
    """
    if gray is None or any(
        not isinstance(img, np.ndarray)
        or img.ndim != 2
        or img.dtype != np.uint8
        or img.shape != gray.shape
        or not img.size
        for img in (gray, proof)
        if img is not None
    ):
        raise ValueError("invalid content image")
    considered = []
    rows = []
    for i, e in enumerate(entries):
        rows.append(
            dict(
                window=e.get("window") if isinstance(e, dict) else None,
                state="unsupported",
                source_ok=False,
                proof_ok=None if proof is None else False,
            )
        )
        if not isinstance(e, dict) or not isinstance(e.get("label"), dict):
            continue
        label = e["label"]
        word = label.get("value")
        turn = label.get("rotation", 0)
        if "content" in e and (not isinstance(e["content"], str) or e["content"] not in _CONTENT):
            continue
        if "state" in e and e["state"] not in ("supported", "eligible"):
            continue
        if (
            label.get("type") not in ("TEXT", "MTEXT")
            or not isinstance(word, str)
            or not 1 <= len(word) <= 8
            or not _SPELLING.fullmatch(word)
            or (len(word) == 1 and word.isascii())
            or type(e.get("window")) is not int
            or e["window"] < 0
            or not _cell(gray, e.get("box"), turn)
        ):
            continue
        considered.append((i, (e["box"], turn)))
    if not considered:
        return rows
    clean = isolate_rules((gray < 224).astype(np.uint8))
    peers = _donors(clean, observations or [])
    cells = [cell for _, cell in considered]
    waiting = []
    for (i, cell), votes in zip(considered, _gray_votes(gray, cells), strict=True):
        result = _match(clean, entries[i], observations, peers, votes)
        if result != "match":
            rows[i]["state"] = result
            continue
        rows[i].update(state="eligible", source_ok=True)
        waiting.append((i, cell))
    if proof is not None and waiting:
        plotted = isolate_rules((proof < 224).astype(np.uint8))
        reads = _gray_votes(proof, [cell for _, cell in waiting])
        for (i, (box, turn)), votes in zip(waiting, reads, strict=True):
            word = entries[i]["label"]["value"]
            result = _score(word, votes)
            if result == "match":
                candidate = _crop(plotted, box, turn, 2)
                if not _plot_match(_crop(clean, box, turn), candidate, len(word)):
                    result = "uncertain"
            rows[i].update(
                state="supported" if result == "match" else "proof_" + result,
                proof_ok=result == "match",
            )
    return rows
