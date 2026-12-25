"""Original grayscale may veto, but never introduce, a weight-based recovery."""

import hashlib
from importlib import import_module

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")
trust = import_module("cader_mcp.text_trust")
trial = import_module("cader_mcp.text_trial_content")
glyphs = import_module("cader_mcp.sheet_glyph_verify")
contrast = import_module("cader_mcp.text_corroborate")
live = import_module("cader_mcp.sheet_live")

LABEL = dict(type="TEXT", value="KA37")
BOX = [15, 15, 39, 30]
SAME = ("KA37", 0.999)
ALT = ("WA37", 0.999)
WEIGHT = {"verify_glyphs": True, "check_weight": True}


@pytest.fixture
def gray(monkeypatch):
    page = np.full((48, 75), 247, np.uint8)
    page[15:30, 15:39:3] = 64
    page[19:23, 15:39] = 132
    page[15:30, 38] = 110
    monkeypatch.setattr(glyphs, "read_images", lambda images: [SAME] * len(images))
    monkeypatch.setattr(trust, "glyph_check", lambda *args: "uncertain")
    monkeypatch.setattr(contrast, "corroborate", lambda *args: "supported")
    return page


def _review(gray, **kwargs):
    ink = (gray < 224).astype(np.uint8)
    return trust.inspect(ink, ink.copy(), [LABEL], [BOX], **WEIGHT, **kwargs)


def test_historical_replay_does_not_claim_to_read_grayscale(monkeypatch, gray):
    monkeypatch.setattr(trial, "read_images", lambda *_: pytest.fail("unexpected source read"))
    assert _review(gray)[1] == ["supported"]
    with pytest.raises(ValueError, match="grayscale source"):
        _review(gray, source_gray=None)


@pytest.mark.parametrize(
    ("votes", "expected"),
    [
        ([SAME, SAME], "supported"),
        ([SAME, ("KA37", 0.93)], "supported"),
        ([ALT, ALT], "conflict"),
        ([SAME, ALT], "conflict"),
        ([("WA37", 0.96), SAME], "uncertain"),
        ([("KA37", 0.88), SAME], "uncertain"),
        ([("KA37", 0.95)] * 2, "uncertain"),
        ([("KA37", float("nan")), SAME], "uncertain"),
        ([("KA37", True), SAME], "uncertain"),
        ([("", 1.0), SAME], "uncertain"),
        ([SAME], "uncertain"),
        ((), "uncertain"),
    ],
)
def test_dual_binary_support_and_good_print_are_insufficient(monkeypatch, gray, votes, expected):
    monkeypatch.setattr(trial, "read_images", lambda images: votes)
    counts, states = _review(gray, source_gray=gray)
    assert states == [expected]
    assert counts[expected] == counts["total"] == 1
    assert sum(v for k, v in counts.items() if k != "total") == 1


def test_no_read_keeps_initial_fragment(monkeypatch, gray):
    monkeypatch.setattr(trust, "glyph_check", lambda *args: "fragment")
    monkeypatch.setattr(trial, "read_images", lambda *_: ())
    assert _review(gray, source_gray=gray)[1] == ["fragment"]


@pytest.mark.parametrize("turn", [0, 90, 180, 270.0])
def test_read_tight_and_padded_raw_grayscale_in_text_direction(monkeypatch, gray, turn):
    def oracle(images):
        assert len(images) == 2
        x, y, r, b = BOX
        for image, pad in zip(images, (0, 2), strict=True):
            crop = np.rot90(gray[y - pad : b + pad, x - pad : r + pad], -int(turn) // 90)
            h, w = crop.shape
            raw = cv2.resize(crop, (round(48 * w / h), 48), interpolation=cv2.INTER_CUBIC)
            assert np.array_equal(image, cv2.cvtColor(raw, cv2.COLOR_GRAY2BGR))
        return [SAME, SAME]

    monkeypatch.setattr(trial, "read_images", oracle)
    ink = (gray < 224).astype(np.uint8)
    original = gray.copy()
    row = dict(LABEL, type="MTEXT", rotation=turn)
    assert trust.inspect(ink, ink, [row], [BOX], source_gray=gray, **WEIGHT)[1] == ["supported"]
    assert np.array_equal(original, gray)


@pytest.mark.parametrize("state", ["supported", "fragment", "uncertain", "conflict"])
def test_no_extra_reads_without_a_recovery(monkeypatch, gray, state):
    monkeypatch.setattr(trust, "glyph_check", lambda *args: state)
    monkeypatch.setattr(contrast, "corroborate", lambda *args: args[-1])
    monkeypatch.setattr(trial, "read_images", lambda *_: pytest.fail("unexpected source read"))
    assert _review(gray, source_gray=gray)[1] == [state]


def test_original_conflict_cannot_be_promoted_by_the_weight_checker(monkeypatch, gray):
    monkeypatch.setattr(glyphs, "read_images", lambda images: [ALT, SAME])
    monkeypatch.setattr(trial, "read_images", lambda *_: pytest.fail("unexpected source read"))
    assert _review(gray, source_gray=gray)[1] == ["conflict"]


def test_batch_boundaries_and_unaffected_rows_are_preserved(monkeypatch, gray):
    stages = iter(["supported"] + ["uncertain"] * 16 + ["conflict", "fragment"])
    monkeypatch.setattr(trust, "glyph_check", lambda *args: next(stages))
    calls = []

    def oracle(images):
        calls.append(len(images))
        return [SAME] * 32 if len(calls) == 1 else [ALT, SAME]

    monkeypatch.setattr(trial, "read_images", oracle)
    ink = (gray < 224).astype(np.uint8)
    counts, states = trust.inspect(ink, ink, [LABEL] * 19, [BOX] * 19, source_gray=gray, **WEIGHT)
    assert calls == [32, 2]
    assert states == ["supported"] * 17 + ["conflict", "conflict"]
    assert counts == dict(total=19, supported=17, conflict=2, fragment=0, uncertain=0)


@pytest.mark.parametrize("bad", ["shape", "channels", "float", "other", "empty"])
def test_missing_or_changed_source_is_not_a_legacy_request(monkeypatch, gray, bad):
    value = {
        "shape": gray[:-1],
        "channels": gray[:, :, None],
        "float": gray.astype(float),
        "other": 255 - gray,
        "empty": gray[:0],
    }[bad]
    monkeypatch.setattr(glyphs, "read_images", lambda *_: pytest.fail("OCR before binding"))
    with pytest.raises(ValueError, match="grayscale source"):
        _review(gray, source_gray=value)


@pytest.mark.parametrize("flags", [{}, {"verify_glyphs": True}, {"check_weight": True}])
def test_no_silent_partial_review(gray, flags):
    ink = (gray < 224).astype(np.uint8)
    with pytest.raises(ValueError, match="incomplete"):
        trust.inspect(ink, ink, [LABEL], [BOX], source_gray=gray, **flags)


def _png(image):
    ok, raw = cv2.imencode(".png", image)
    assert ok
    return raw.tobytes()


@pytest.fixture
def source(tmp_path, gray):
    root = tmp_path.resolve() / "engine"
    (root / "inputs").mkdir(parents=True)
    (root / "final").mkdir()
    raw = _png(gray)
    digest = hashlib.sha256(raw).hexdigest()
    key = "B" + digest[:12]
    image = root / "inputs" / (key + ".png")
    image.write_bytes(raw)
    batch = root / "final" / (key + ".cad.json")
    return batch, dict(id=key, sha256=digest), image


def test_native_source_checks_digest_even_when_binary_mask_does_not_change(source, gray):
    batch, item, image = source
    ink = (gray < 224).astype(np.uint8)
    assert np.array_equal(gray, live._review_source(batch, item, ink, gray.shape[::-1]))
    modified = gray.copy()
    modified[22, 20] += 1
    assert np.array_equal(modified < 224, ink)
    image.write_bytes(_png(modified))
    with pytest.raises(ValueError, match="input changed"):
        live._review_source(batch, item, ink, gray.shape[::-1])


@pytest.mark.parametrize("bad", ["key", "hash", "batch", "resolution", "mask", "path", "missing"])
def test_reject_unbound_native_source(source, gray, bad):
    batch, item, image = source
    page = gray.shape[::-1]
    ink = (gray < 224).astype(np.uint8)
    if bad == "key":
        item["id"] = "B" + "0" * 12
    if bad == "hash":
        item["sha256"] = "0" * 64
    if bad == "batch":
        batch = batch.with_name("other.cad.json")
    if bad == "resolution":
        page = gray.shape
    if bad == "mask":
        ink[0, 0] = 1
    if bad == "path":
        batch = batch.parent.parent / batch.name
    if bad == "missing":
        image.unlink()
    with pytest.raises((ValueError, FileNotFoundError)):
        live._review_source(batch, item, ink, page)
