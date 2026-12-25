"""An independent glyph-pair verifier. No OCR text logits, references or page ids."""

import math

import cv2
import numpy as np

from .sheet_fonts import fit, shape
from .sheet_spot_read import permitted

# Logistic fit on print data only, see text_verifier_train. These are not OCR priors.
CORPUS = "09a3c75528eab97f491323933b705edaf8aeb84fb5636cd60b758c333d1547f0"
WEIGHTS = (
    4.18553356,
    -7.85856598,
    30.61538742,
    10.36139241,
    -45.0382805,
    14.17284753,
    -7.67805872,
    -7.82543919,
    6.48378109,
    6.44772654,
    4.64780152,
    1.16182544,
    0.78307382,
    -0.45467575,
    -0.7629623,
    2.02976716,
)


def evidence(line, value):
    if (
        not isinstance(line, np.ndarray)
        or line.ndim != 2
        or line.dtype != np.uint8
        or not line.size
        or line.max() > 1
    ):
        return None
    pair = features(line, value)
    if not pair:
        return None
    vec, style = pair
    z = WEIGHTS[0] + math.fsum(w * x for w, x in zip(WEIGHTS[1:], vec, strict=True))
    return round(1 / (1 + math.exp(-max(-30, min(z, 30)))), 6), style


def _cosine(a, b):
    return float(np.dot(a.ravel(), b.ravel()) / (max(1e-7, np.linalg.norm(a) * np.linalg.norm(b))))


def features(line, text):
    """Fit a proposed word to the source, penalizing its worst local stroke disagreement."""
    if not permitted(text) or len(text) > 20 or line.ndim != 2 or not line.size:
        return None
    h, w = line.shape
    if not 7 <= h <= 160 or w > 720 or w < 0.15 * h or not 0.025 <= line.mean() <= 0.9:
        return None
    options = fit(line, text)
    if not options:
        return None
    style = options[0]
    glyph = shape(style["style"], text)[0]
    sample = cv2.resize(glyph, (w, h), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    source = line.astype(np.float32)
    # Soften single-pixel raster phase without removing isolated strokes.
    a, b = [cv2.GaussianBlur(im, (3, 3), 0.7) for im in (source, sample)]
    slices = min(w, len(text))
    idx = np.linspace(0, w, slices + 1, dtype=int)
    local = [
        _cosine(a[:, start:end], b[:, start:end])
        for start, end in zip(idx[:-1], idx[1:], strict=True)
    ]
    k = np.ones((3, 3), np.uint8)
    other = (sample > 0.39).astype(np.uint8)
    pixel = sum(
        float((x * (1 - cv2.dilate(y, k))).sum()) / max(1, int(x.sum()))
        for x, y in ((line, other), (other, line))
    )
    hist = [_cosine(a.sum(axis=i), b.sum(axis=i)) for i in (0, 1)]
    edges = [
        _cosine(cv2.Sobel(a, cv2.CV_32F, *d), cv2.Sobel(b, cv2.CV_32F, *d))
        for d in ((1, 0), (0, 1))
    ]
    values = [
        style["score"],
        _cosine(a, b),
        min(local),
        float(np.mean(local)),
        float(np.std(local)),
        pixel,
        *hist,
        *edges,
        abs(math.log(style["factor"])),
        abs(math.log(max(0.01, style["ink_ratio"]))),
        min(1, len(text) / 8),
        float(text.isascii()),
        float(len(text) == 1),
    ]
    return [round(float(q), 6) for q in values], style
