"""Local proposal review. Synthetic pixels and deterministic unprompted OCR stand-ins."""

from importlib import import_module

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")
review = import_module("cader_mcp.text_trial_content")


def _proposal(word="K3", angle=0, kind="TEXT"):
    return dict(window=0, label=dict(value=word, type=kind, rotation=angle), box=[20, 20, 38, 38])


def _read(word="K3", left=20):
    return dict(
        binary=(word, 0.994),
        grayscale=(word, 0.992),
        rotation=0,
        box=[left, 20, left + 18, 38],
        ambiguity=False,
    )


@pytest.fixture
def page(monkeypatch):
    image = np.full((60, 130), 255, np.uint8)
    image[20:38, 20:38:4] = 0
    image[20:38, 37] = 0
    image[23:25, 20:38] = 0
    monkeypatch.setattr(review, "_fit", lambda source, word: (0.96, source))
    monkeypatch.setattr(review, "_alternatives", lambda word: ())
    monkeypatch.setattr(review, "read_images", lambda images: [("K3", 0.992)] * len(images))
    return image


@pytest.mark.parametrize(
    ("angle", "kind"), [(0, "TEXT"), (90.0, "TEXT"), (180, "MTEXT"), (270.0, "MTEXT")]
)
def test_preflight_never_substitutes_for_print(page, angle, kind):
    entry = _proposal(angle=angle, kind=kind)
    original = page.copy()
    assert review.inspect(page, [entry]) == [
        dict(window=0, state="eligible", source_ok=True, proof_ok=None)
    ]
    assert review.inspect(page, [entry], proof=page) == [
        dict(window=0, state="supported", source_ok=True, proof_ok=True)
    ]
    assert np.array_equal(page, original)
    assert entry == _proposal(angle=angle, kind=kind)


@pytest.mark.parametrize("rival", [0.96, 0.98])
def test_perfect_ocr_and_reprint_do_not_overrule_a_competing_shape(page, monkeypatch, rival):
    observations = [dict(_read(), binary=("K8", 0.44))]
    monkeypatch.setattr(review, "_fit", lambda src, word: (rival if word == "K8" else 0.96, src))
    (result,) = review.inspect(page, [_proposal()], observations, proof=page)
    assert result == dict(window=0, state="conflict", source_ok=False, proof_ok=False)


def test_missing_glyph_and_unconfirmed_single_are_not_accepted(page, monkeypatch):
    monkeypatch.setattr(review, "read_images", lambda images: [("字", 0.995)] * len(images))
    monkeypatch.setattr(review, "evidence", lambda *a: None)
    entry = _proposal("字")
    assert not review.inspect(page, [entry], proof=page)[0]["source_ok"]
    monkeypatch.setattr(review, "evidence", lambda *a: (0.83, {}))
    assert review.inspect(page, [entry], proof=page)[0]["proof_ok"]
    monkeypatch.setattr(review, "_fit", lambda *a: None)
    assert not review.inspect(page, [entry], proof=page)[0]["source_ok"]


def test_only_a_separate_similar_peer_can_help_with_a_small_positive_margin(page, monkeypatch):
    entry = _proposal()
    observations = [_read(), _read()]
    monkeypatch.setattr(review, "_alternatives", lambda word: ["K8"])
    monkeypatch.setattr(review, "_fit", lambda src, word: (0.954 if word == "K8" else 0.96, src))
    assert not review.inspect(page, [entry], observations)[0]["source_ok"]
    observations[1] = _read(left=74)
    assert not review.inspect(page, [entry], observations)[0]["source_ok"]
    page[20:38, 74:92] = page[20:38, 20:38]
    assert review.inspect(page, [entry], observations)[0]["source_ok"]
    observations[1]["ambiguity"] = True
    assert not review.inspect(page, [entry], observations)[0]["source_ok"]


def test_repeats_do_not_relax_digit_competition(page, monkeypatch):
    page[20:38, 74:92] = page[20:38, 20:38]
    monkeypatch.setattr(review, "_alternatives", lambda word: ["18"])
    monkeypatch.setattr(review, "_fit", lambda src, word: (0.954 if word == "18" else 0.96, src))
    monkeypatch.setattr(review, "read_images", lambda images: [("13", 0.999)] * len(images))
    assert not review.inspect(page, [_proposal("13")], [_read("13"), _read("13", 74)])[0][
        "source_ok"
    ]


@pytest.mark.parametrize(
    "bad", [None, (), ("", 0.99), ("K3", float("nan")), ("K3", True), ("K3", 1.2)]
)
def test_unavailable_or_malformed_vote_fails_closed(page, monkeypatch, bad):
    assert not review.inspect(page, [_proposal()], [dict(_read(), binary=bad)])[0]["source_ok"]
    monkeypatch.setattr(review, "read_images", lambda images: [bad, ("K3", 0.999)])
    assert not review.inspect(page, [_proposal()], proof=page)[0]["source_ok"]


@pytest.mark.parametrize(
    "bad", [dict(box=[20, 20, 38, 39]), dict(rotation=90), dict(ambiguity=True)]
)
def test_old_data_or_misbound_observation_is_not_used(page, bad):
    assert review.inspect(page, [_proposal()], [_read() | bad])[0]["state"] == "unbound"
    assert review.inspect(page, [_proposal()], [])[0]["state"] == "unbound"


@pytest.mark.parametrize(
    "bad",
    [
        dict(state="unknown"),
        dict(content="unknown"),
        dict(content="uncertain"),
        dict(content="conflict"),
        dict(window=-1),
        dict(label=None),
        dict(box=[0, 12, 19, 30]),
        dict(box=[5, 6, 7, 8]),
    ],
)
def test_unsupported_or_previously_held_cannot_be_promoted(page, bad):
    (row,) = review.inspect(page, [_proposal() | bad], proof=page)
    assert row["state"] == "unsupported"
    assert not row["source_ok"] and not row["proof_ok"]


def test_blank_source_or_blank_plot_fails_even_with_matching_votes(page):
    blank = np.full_like(page, 255)
    assert not review.inspect(blank, [_proposal()], proof=page)[0]["source_ok"]
    assert review.inspect(page, [_proposal()], proof=blank)[0]["state"] == "proof_uncertain"


def test_source_prefix_is_not_rescued_by_the_plot(page):
    page[24:30, 40] = 0
    assert review.inspect(page, [_proposal()], proof=page)[0]["state"] == "fragment"


@pytest.mark.parametrize(
    ("reading", "state"), [((), "proof_uncertain"), ([("K8", 0.99)] * 2, "proof_conflict")]
)
def test_proof_is_read_again_even_if_source_is_confident(page, monkeypatch, reading, state):
    votes = iter([[("K3", 0.99)] * 2, reading])
    monkeypatch.setattr(review, "read_images", lambda images: next(votes))
    (row,) = review.inspect(page, [_proposal()], proof=page)
    assert row == dict(window=0, state=state, source_ok=True, proof_ok=False)


def test_missing_middle_glyph_cannot_hide_in_the_mean():
    word = np.zeros((22, 120), np.uint8)
    word[:, ::4] = 1
    word[:, -1] = 1
    plotted = word.copy()
    plotted[:, 45:60] = 0
    assert not review._plot_match(word, plotted, 8)


def test_one_pixel_pen_compensation_is_only_for_thinner_plots():
    thin = np.zeros((25, 31), np.uint8)
    thin[:, ::5] = 1
    thick = cv2.dilate(thin, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
    assert 0.70 <= review._overlap(review._soft(thin), review._soft(thick)) < 0.75
    assert review._plot_match(thick, thin, 3)
    assert not review._plot_match(thin, thick, 3)


def test_real_competition_with_synthetic_typeface(monkeypatch):
    renderer = import_module("cader_mcp.text_corroborate")
    glyph = np.zeros((100, 126), np.uint8)
    glyph[:, :10] = 255
    glyph[:, 70:80] = 255
    glyph[46:54, 70:] = 255
    glyph[90:, 0:40] = 255
    monkeypatch.setattr(
        renderer,
        "shape",
        lambda style, word: (glyph if word == "L3" else np.flip(glyph, axis=0).copy(), 100, 0),
    )
    monkeypatch.setattr(review, "read_images", lambda images: [("L3", 0.99)] * len(images))
    bold = cv2.dilate(np.pad(glyph, 3), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)))
    tile = cv2.resize(bold, (35, 29), interpolation=cv2.INTER_AREA)
    entry = dict(_proposal("L3"), box=[12, 12, 47, 41])
    gray = np.pad(255 - tile, 12, constant_values=255)
    assert review.inspect(gray, [entry], proof=gray)[0]["proof_ok"]
    assert not review.inspect(np.flipud(gray), [entry], proof=gray)[0]["source_ok"]


def test_bad_images_rejected_before_crop(page):
    for invalid in (None, page.astype(bool), page[:, :, None], page[:0]):
        with pytest.raises(ValueError, match="invalid content image"):
            review.inspect(invalid, [_proposal()])
    with pytest.raises(ValueError, match="invalid content image"):
        review.inspect(page, [_proposal()], proof=page[:30])


def test_preserve_order_and_drop_incomplete_ocr_batch(page, monkeypatch):
    entries = [dict(_proposal(), window=i) for i in range(17)]
    monkeypatch.setattr(review, "read_images", lambda images: [("K3", 0.99)] * min(31, len(images)))
    results = review.inspect(page, entries)
    assert [r["window"] for r in results] == list(range(17))
    assert [r["state"] for r in results] == ["uncertain"] * 16 + ["eligible"]
