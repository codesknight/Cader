"""Compare two fixed SHX reference sets for numeric evidence. Never modify a reading."""

import hashlib
import string
from zipfile import BadZipFile

import numpy as np

from . import font_pack, small_digit_evidence, small_digit_shapes, small_stroke_paths
from .small_scale_pairs import digest

# Only local content hashes from the calibration split. Do not resolve a drawing's
# font names or silently substitute the user's default font as independent evidence.
_ADDITIONAL = (
    "0b81eadca97e78a0e75fd613a776264b02110e2e64cde016bf7ccd0b5a9e4565",
    "0c8ba25d7934fe8fc26b51a632977c20cec8e1baaf16ffab74a70904a5f56fef",
    "1f648e5810ca11e66a6b951d3cb2bc1a470fd35bfa42395d597c39f002b80f97",
    "2fe082148a61e054f3e997a5e7b3d3f422cb42895a5c7119775279a189698f95",
    "38ae78c9bbaee58d7dea7ce6014f0e86b73e1da6d71439250bdd5d5bed29e3d7",
    "3a0a2743aa4116baf020ed55d3481b5259417c4e064576f1d1d11463943d315e",
    "506560572ab12e92cbaaf1308f6f3e0b411722ccbd0455577d33ffee36632e06",
    "5fda4ef2c752083e12561dced3e696c3c2261c412087040debcc631e106f5f3e",
    "6001b4b6618cab3a7bfe06cea491421ed2438d5f48fafa8643b527fcd155cf0d",
    "61a42360a2df59a422c1b9663f0774c72e304776c6880ece697ba3923f602b6c",
    "66043eef1f7a2c62edc5566e75cf687375421c5264e5affd96c0955901d46eba",
    "690701ff7082f0c9a713eea89e8b3b675250f14209757038d337655eb8100d67",
    "777ad31a3b26b185b94b360d5737e1997584d3788e202d64a378fbcd6cc26341",
    "8668053ed1d2a3a63c108a3240edd747c54123a0a88d92add020931d0d4619d7",
    "963317115446c32553e761f909012627a87d5217850c451ed74c69f6ad2913b4",
    "96a8cce537d99e5428e7cbb8670f3314ea57f82994634425e84d74b90b2472d3",
    "a312718d81da426e60922ef42ba1804f82245b2d6363554b862e24d8ad658974",
    "d4ec9b5e25d446c7f94a1e6e33d0bbd15ab15bd8df2b24927e2f48987892a414",
    "fed2efcd19c477bd2493f04c50948db9563f3ac8bf3399b000893ebe4345f0ae",
)


def _extend(base, bundle):
    if base is None or bundle is None:
        return None
    # Reconstruct the binary masks from the previous bank's support, not its
    # distance fields. The same code and outline must not get extra votes.
    side = small_digit_shapes._SIDE
    templates = [
        (c, (mask > 0).reshape(side, side).astype(np.uint8))
        for c, mask in zip(base.codes, base.ink, strict=True)
    ]
    for expected in _ADDITIONAL:
        raw = bundle.raw(expected)
        if hashlib.sha256(raw).hexdigest() != expected:
            return None
        glyphs = list(small_digit_shapes._glyphs(raw))
        if not set(string.digits).issubset(c for c, _ in glyphs):
            return None
        templates.extend(glyphs)
    return small_digit_shapes._bank(templates)


def _load():
    try:
        base = small_digit_shapes._load()
        return base, _extend(base, font_pack.current())
    except (OSError, KeyError, ValueError, BadZipFile, ImportError):
        return None, None


def _combine(initial, extended):
    if "unavailable" in (initial, extended):
        return "unavailable"
    if initial == "conflict" and extended == "supported":
        return "disagreement"
    return extended


def review(raw, parent, detail, strokes, *, expected_sha256, limit=1440):
    """Recompute the sealed evidence with an expanded bank and retain the original indices."""
    packet = small_digit_evidence.review(
        raw, parent, detail, strokes, expected_sha256=expected_sha256, limit=limit
    )
    if packet is None:
        return None
    checks = packet["checks"]
    retained = []
    rejected = []
    if checks:
        paths = small_stroke_paths.collect(raw, packet["view"])
        base, expanded = _load()
        initial, extended = (
            small_digit_shapes._filter(checks, strokes["checks"], paths, bank)
            for bank in (base, expanded)
        )
        for row, prior, current in zip(checks, initial, extended, strict=True):
            verdict = _combine(prior, current)
            if verdict == "supported":
                retained.append(row)
            else:
                rejected.append(
                    dict(stroke_index=row["stroke_index"], reason=verdict, review_only=True)
                )
    return dict(
        packet,
        schema="cader.digit-catalog.v1",
        reference_sha256=digest([small_digit_shapes._FONTS, _ADDITIONAL]),
        evidence_sha256=digest(packet),
        checks=retained,
        withheld=rejected,
    )
