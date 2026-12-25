"""Read uncertain small type with trusted, disjoint glyphs from one input image.

No answer files, training corpus, installed CAD process or cross-sheet template cache.
Rows are native-pixel boxes and two OCR hypotheses as in small_text_probe.predict.
"""

import re
from collections import defaultdict
from dataclasses import dataclass
from statistics import median

import cv2
import numpy as np

from .sheet_calibration import separate
from .sheet_fonts import fit
from .sheet_regions import RULE_LENGTH


def _script(t):
    if re.fullmatch(r"[A-Za-z0-9()._+/:=-]{1,24}", t) and any(c.isalnum() for c in t):
        return "identifier"
    if re.fullmatch(r"[\u4e00-\u9fff]{1,16}", t):
        return "han"


def _touch(a, b):
    x, y, r, s = a
    u, v, j, k = b
    return max(x, u) < min(r, j) and max(y, v) < min(s, k)


@dataclass
class _Piece:
    index: int
    box: tuple
    angle: int
    ink: np.ndarray
    gray: np.ndarray
    text: str
    score: float
    alt: str
    confidence: float

    @property
    def sure(self):
        return self.text == self.alt and min(self.score, self.confidence) >= 0.94

    def legal(self, value):
        kind = _script(value)
        if not kind:
            return False
        h, w = self.ink.shape
        return 0.18 <= w / (h * len(value)) <= (1.65 if kind == "han" else 1.2)

    def segments(self):
        cuts = np.flatnonzero(np.diff(np.r_[0, self.ink.max(axis=0), 0]))
        return [(self.ink[:, a:b], self.gray[:, a:b]) for a, b in cuts.reshape(-1, 2)]


def _samples(gray, rows):
    mask = separate((gray < 224).astype("uint8"), RULE_LENGTH)
    for i, r in enumerate(rows):
        x, y, a, b = r["box"]
        angle = r["rotation"]
        if angle not in (0, 90, 180, 270) or not (
            0 <= x < a <= gray.shape[1] and 0 <= y < b <= gray.shape[0]
        ):
            raise ValueError("invalid pixel window")
        ink = np.rot90(mask[y:b, x:a], -angle // 90)
        h, w = ink.shape
        if not (6 <= h <= 48 and 2 <= w <= min(600, 22 * h) and 0.035 < ink.mean() < 0.64):
            continue
        raw = np.rot90(255 - gray[y:b, x:a], -angle // 90)
        t, c = r["binary"]
        u, d = r["grayscale"]
        if not (0 <= c <= 1 and 0 <= d <= 1):
            raise ValueError("invalid OCR confidence")
        yield _Piece(i, tuple(r["box"]), angle, ink, raw, t, c, u, d)


def _signature(pair, width):
    channels = []
    for patch in pair:
        z = cv2.resize(patch.astype(np.float32), (width, 20), interpolation=cv2.INTER_LINEAR)
        channels.append(z.ravel() / max(1e-7, float(np.linalg.norm(z))))
    return np.stack(channels)


def _profiles(seeds):
    # Reduce repetitions to one vote per string per orientation. A sheet full
    # of the same number must not decide the typeface by itself.
    groups = defaultdict(lambda: defaultdict(dict))
    for s in seeds:
        key = s.angle, _script(s.text)
        group = groups[key]
        if s.text in group or len(group) >= 96:
            continue
        group[s.text] = {v["style"]: v for v in fit(s.ink, s.text)}
    profiles = {}
    for (angle, script), group in groups.items():
        if len(group) < 3:
            continue
        styles = set().union(*group.values())
        choices = []
        for style in sorted(styles):
            trials = [t[style] for t in group.values() if style in t]
            if len(trials) < max(3, len(group) * 0.65):
                continue
            # Unrenderable witnesses cannot raise a style's mean.
            score = sum(t["score"] for t in trials) / len(group)
            choices.append(
                dict(
                    style=style,
                    rotation=angle,
                    script=script,
                    distinct=len(trials),
                    score=round(score, 5),
                    factor=round(median(t["factor"] for t in trials), 4),
                )
            )
        choices.sort(key=lambda z: -z["score"])
        if len(choices) < 2 or choices[0]["score"] < 0.72:
            continue
        margin = round(choices[0]["score"] - choices[1]["score"], 5)
        if margin >= 0.008:
            profiles[angle, script] = dict(choices[0], margin=margin)
    return profiles


def _typeface(target, profiles):
    if target.alt == target.text or target.confidence < 0.60 or not target.legal(target.alt):
        return
    profile = profiles.get((target.angle, _script(target.alt)))
    if not profile:
        return
    scores = []
    for t in (target.text, target.alt):
        trial = (
            fit(target.ink, t, styles=(profile["style"],))
            if target.legal(t) and _script(t) == profile["script"]
            else []
        )
        scores.append(trial[0] if trial else None)
    base, alt = scores
    if not alt or not 0.72 <= alt["factor"] / profile["factor"] <= 1.39:
        return
    before = base["score"] if base else 0
    if alt["score"] >= max(0.785 if base else 0.84, before + 0.065):
        return dict(
            route="typeface",
            text=target.alt,
            score=alt["score"],
            prior_score=before,
            style=profile["style"],
        )


@dataclass
class _Witness:
    source: _Piece
    value: str
    width: int
    vector: np.ndarray


def _match(target, part, choices, size, threshold):
    # Both the stroke-only mask and original grayscale must match. Competing
    # values rank independently of their frequency in the sheet.
    test = _signature(part, size)
    winners = defaultdict(dict)
    for choice in choices:
        s = choice.source
        if abs(s.ink.shape[0] - target.ink.shape[0]) > max(3, target.ink.shape[0] * 0.24):
            continue
        ratio = part[0].shape[1] * s.ink.shape[0] / (target.ink.shape[0] * choice.width)
        if not 0.72 <= ratio <= 1.39 or _touch(s.box, target.box):
            continue
        score = min(1.0, float((choice.vector * test).sum(axis=1).min()))
        entries = winners[choice.value]
        entries[s.index] = max(entries.get(s.index, 0), score)
    ranked = sorted(
        ((max(scores.values()), value) for value, scores in winners.items()), reverse=True
    )
    if not ranked:
        return
    score, value = ranked[0]
    gap = score - (ranked[1][0] if len(ranked) > 1 else 0)
    if score < threshold or gap < 0.045:
        return
    support = [i for i, s in winners[value].items() if s >= threshold - 0.025]
    return dict(text=value, score=round(score, 5), margin=round(gap, 5), witnesses=support[:8])


def _word(target, words):
    hit = _match(target, (target.ink, target.gray), words, 80, 0.87)
    if not hit:
        return
    if hit["text"] not in (target.alt, target.text) and (
        len(hit["witnesses"]) < 2 or hit["score"] < 0.92
    ):
        return
    return dict(route="word", **hit)


def _letters(target, letters):
    parts = target.segments()
    if not 1 <= len(parts) <= 18:
        return
    # Restrict free decoding to one changed letter in an otherwise agreeing
    # identifier, and require two disjoint source words to back that letter.
    direct = len(parts) == len(target.text) and target.legal(target.text)
    alternate = len(parts) == len(target.alt) and target.legal(target.alt)
    missing = not direct and not alternate and max(target.score, target.confidence) < 0.65
    if not direct and not alternate and not missing:
        return
    output = []
    votes = []
    for k, pair in enumerate(parts):
        old = target.text[k] if direct else ""
        alt = target.alt[k] if alternate else ""
        if old == alt and not missing:
            output.append(old)
            continue
        hit = _match(target, pair, letters, 16, 0.89)
        if (
            hit
            and hit["text"] != old
            and (
                hit["text"] == alt
                or (
                    (direct or missing)
                    and len(hit["witnesses"]) >= 2
                    and hit["score"] >= 0.94
                    and hit["margin"] >= 0.08
                )
            )
        ):
            output.append(hit["text"])
            votes.append(hit)
        elif direct:
            output.append(old)
        else:
            return
    proposed = "".join(output)
    if not votes or not target.legal(proposed) or proposed == target.text:
        return
    if not missing and proposed != target.alt and len(votes) > 1:
        return
    return dict(
        route="glyph",
        text=proposed,
        score=min(t["score"] for t in votes),
        margin=min(t["margin"] for t in votes),
        witnesses=sorted({i for v in votes for i in v["witnesses"]})[:12],
    )


def adapt(gray, rows):
    """Return hypotheses in the original order, leaving OCR evidence unchanged.

    The caller provides one 8-bit grayscale sheet on white. A revised reading
    is evidence for further verification, never permission to edit a drawing.
    """
    if gray.ndim != 2 or gray.dtype != np.uint8:
        raise ValueError("grayscale sheet required")
    pieces = list(_samples(gray, rows))
    seeds = []
    for piece in pieces:
        if (
            piece.sure
            and piece.legal(piece.text)
            and not any(_touch(piece.box, s.box) for s in seeds)
        ):
            seeds.append(piece)
    words = defaultdict(list)
    letters = defaultdict(list)
    for s in seeds:
        words[s.angle].append(_Witness(s, s.text, s.ink.shape[1], _signature((s.ink, s.gray), 80)))
        segments = s.segments()
        if len(segments) != len(s.text):
            continue
        for value, pair in zip(s.text, segments, strict=True):
            if value.isalnum():
                letters[s.angle].append(_Witness(s, value, pair[0].shape[1], _signature(pair, 16)))
    profiles = _profiles(seeds)
    readings = [dict(text=r["binary"][0], route="baseline") for r in rows]
    for target in pieces:
        if target.sure or target.score >= 0.94 or any(_touch(target.box, s.box) for s in seeds):
            continue
        word = _word(target, words[target.angle])
        if word and word["text"] == target.text:
            continue
        candidates = [
            word,
            _letters(target, letters[target.angle]),
            _typeface(target, profiles),
        ]
        trials = [c for c in candidates if c]
        if not trials:
            continue
        if len({q["text"] for q in trials}) == 1:
            readings[target.index] = dict(trials[0], support=[v["route"] for v in trials])
        else:
            readings[target.index]["conflict"] = True
    return dict(
        readings=readings,
        seed_words=len(seeds),
        seed_glyphs=sum(map(len, letters.values())),
        profiles=list(profiles.values()),
    )
