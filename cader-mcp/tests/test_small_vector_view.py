"""Synthetic local PDF paths only, without OCR, real drawings or CAD."""

import hashlib
import importlib

import pytest

np = pytest.importorskip("numpy")
pdf = pytest.importorskip("pypdfium2")
view = importlib.import_module("cader_mcp.small_vector_view")


def paths(*, n=72, width=0.8, other="", extra=""):
    # Many equal-sized paths, plus a long horizontal line and a filled box.
    content = [f"{width} w", "5 5 m 95 5 l S", "72 77 8 10 re f"]
    for i in range(n):
        x, y = 10 + 7 * (i % 9), 15 + 8 * (i // 9)
        content.append(f"{x} {y} m {x + 1} {y + 2} l {x + 2} {y} l S")
    data = ("\n".join([*content, other]) + "\n").encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 100 100] "
            f"/Resources << >> /Contents 4 0 R {extra} >>"
        ).encode(),
        f"<< /Length {len(data)} >>\nstream\n".encode() + data + b"endstream",
    ]
    blob = b"%PDF-1.4\n"
    offsets = []
    for n_obj, obj in enumerate(objects, 1):
        offsets.append(len(blob))
        blob += f"{n_obj} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(blob)
    blob += b"xref\n0 5\n0000000000 65535 f \n"
    for offset in offsets:
        blob += f"{offset:010d} 00000 n \n".encode()
    return blob + f"trailer\n<< /Root 1 0 R /Size 5 >>\nstartxref\n{xref}\n%%EOF\n".encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def plain(data, dpi=508):
    with pdf.PdfDocument(data) as document:
        page = document[0]
        result = page.render(scale=dpi / 72, grayscale=True, draw_annots=False)
        image = np.asarray(result.to_pil()).copy()
        result.close()
        page.close()
    return image


def test_measurement_only_uses_private_stroke_copy_and_repeats_exactly():
    raw = paths()
    before = plain(raw)
    pin = sha(raw)
    image, receipt = view.render(raw, expected_sha256=pin)
    assert receipt["source_sha256"] == sha(raw) == pin
    assert receipt["pixels_sha256"] == sha(image) and receipt["size"] == [706, 706]
    assert receipt["review_only"] and not receipt["delivery"]
    assert receipt["adjusted"] == 72
    assert len(receipt["profiles"]) == 1
    assert np.array_equal(plain(raw), before)
    assert (image < 224).sum() < (before < 224).sum()
    assert np.array_equal(image[-60:], before[-60:])  # long rule
    assert np.array_equal(image[:210, 495:], before[:210, 495:])  # filled shape
    assert view.render(raw, expected_sha256=pin)[1] == receipt


@pytest.mark.parametrize(
    "options",
    [
        {"n": 63},
        {"width": 0},
        {"width": 0.2},
        {"other": "1 1 m 2 3 4 5 6 7 c S"},
        {"extra": "/Rotate 90"},
        {"other": "q 2 0 0 2 0 0 cm 1 1 m 10 10 l S Q"},
    ],
)
def test_decline_insufficient_evidence_or_unsupported_transforms(options):
    data = paths(**options)
    assert view.render(data, expected_sha256=sha(data)) is None


def test_bounded_expected_bytes_checked_before_pdf_open():
    for blob in (b"", b"not a document", bytearray(paths())):
        with pytest.raises(ValueError, match="unbound PDF"):
            view.render(blob, expected_sha256="0" * 64)


def test_frequency_threshold_inclusive_and_different_pens_are_not_pooled():
    shape = (None, 2, 7, 4)
    assert not view._profile([shape] * 63 + [(None, 2.5, 7, 4)] * 63)
    assert view._profile([shape] * 64 + [(None, 2, 7, 0.5)] * 92) == {2: 7}
    assert not view._profile([(None, 1, 7, 4)] * 64)


@pytest.fixture
def review():
    pytest.importorskip("cv2")
    return importlib.import_module("cader_mcp.small_vector_review")


def test_path_ownership_preserves_order_scale_and_subpaths(review):
    strokes = importlib.import_module("cader_mcp.small_stroke_paths")
    raw = paths(other="60 10 m 60 12 l 62 12 m 62 10 l S")
    before = plain(raw)
    _, receipt = view.render(raw, expected_sha256=sha(raw))
    objects = strokes.collect(raw, receipt)
    # The filled rectangle between the wire and the repeated paths is excluded.
    assert 0 in objects and 1 not in objects and 2 in objects
    assert objects[2].width == pytest.approx(2 * 706 / 100)
    assert objects[2].center == pytest.approx(706 * (1 - 16 / 100))
    assert objects[max(objects)].starts == (0, 2)
    assert np.array_equal(plain(raw), before)


def primary(blob, handle):
    return dict(
        schema="cader.small-text.v1",
        rows=[dict(box=[10, 10, 34, 18], rotation=0, binary=["AB", 0.4], grayscale=["AP", 0.8])],
        review_only=True,
        model_sha256=handle.small_review.PINNED,
        source_sha256=sha(blob),
        pixels_sha256=sha(blob),
        page_origin="top-left",
        size=[353, 353],
        boxes="pixel, xyxy, half open",
        review_attempts=5,
        code_rows=[],
        repeat_rows=[],
    )


def variant(x=20, w=48, h=16):
    return dict(box=[x, 20, x + w, 20 + h], rotation=0)


def test_only_one_target_can_request_a_second_view(review):
    parent = primary(b"test", review)
    observation = dict(size=[706, 706], profiles=[dict(height_254=7)])
    rank = review._rank
    assert rank(parent, observation, [variant(), variant(100)], 2) == [(0, 0), (1, None)]
    assert rank(parent, observation, [variant(), variant(21)], 1) == []
    assert rank(parent, observation, [variant(180, 12), variant(220, 64, 23)], 2) == []
    assert rank(parent, observation, [variant(44)], 1) == []
    parent["rows"][0].update(grayscale=["Z", 0.98], binary=["Z", 0.94])
    assert rank(parent, observation, [variant(), variant(240)], 1) == [(1, None)]
    parent["rows"].append(dict(parent["rows"][0], box=[20, 10, 40, 18]))
    assert not rank(parent, observation, [variant(30)], 1)


def test_required_source_pixels_and_bounded_second_pass(review, monkeypatch):
    from io import BytesIO

    from PIL import Image

    def encode(data):
        b = BytesIO()
        Image.fromarray(data).save(b, format="PNG")
        return b.getvalue()

    source = paths()
    gray = plain(source, 254)
    png = encode(gray)
    first = primary(png, review)
    pin = review.digest(first)

    def local(blob, packet, limit=7):
        return review.review(
            source,
            blob,
            packet,
            pdf_sha256=sha(source),
            packet_sha256=review.digest(packet),
            limit=limit,
        )

    assert local(png, first, 5) is None
    with pytest.raises(ValueError):
        local(png, first, 4)
    with pytest.raises(ValueError):
        local(png, dict(first, review_only=False))
    with pytest.raises(ValueError):
        local(png, dict(first, size=[352, 353]))
    altered = gray.copy()
    altered[12, 12] ^= 255
    alt = encode(altered)
    with pytest.raises(ValueError, match="different PDF parent raster"):
        local(alt, primary(alt, review))
    with pytest.raises(ValueError, match="unbound PDF review"):
        review.review(source, png, first, pdf_sha256=sha(source), packet_sha256="bad")

    def recognize(image, mask, rows):
        assert len(rows) == 2
        return [dict(r, binary=["XX", 0.3], grayscale=["AQ", 0.98]) for r in rows]

    monkeypatch.setattr(review.small_review, "load_model", lambda: None)
    monkeypatch.setattr(
        review.small_read, "select", lambda *a: [variant(), variant(110), variant(180)]
    )
    monkeypatch.setattr(review.small_read, "recognize", recognize)
    monkeypatch.setattr(review.small_font_adapt, "adapt", lambda *a: {})
    result = local(png, first)
    assert result["total_attempts"] == 7 and result["additional_attempts"] == 2
    assert [p["reason"] for p in result["checks"]] == ["inspect_detail", "additional"]
    assert result["review_only"] and not result["delivery"]
    assert review.digest(first) == pin
    assert plain(source, 254).tobytes() == gray.tobytes()

    # The optional larger window is selected once, before either OCR view.
    requests = []

    def widen(parent, view, features, model, ranked, choices, scores):
        assert choices == [(0, 0), (1, None)]
        return {1: (variant(110, 95), dict(slot_box=ranked[1]["box"], members=[1, 2]))}

    def record(image, mask, rows):
        requests.append([r["box"] for r in rows])
        return recognize(image, mask, rows)

    monkeypatch.setattr(review.small_vector_runs, "recover", widen)
    monkeypatch.setattr(review.small_read, "recognize", record)
    options = dict(pdf_sha256=sha(source), packet_sha256=pin, limit=7)
    expanded = review.review(source, png, first, **options, recover_runs=True)
    assert requests == [[variant()["box"], variant(110, 95)["box"]]]
    assert expanded["checks"][0] == result["checks"][0]
    assert expanded["checks"][1]["run"]["slot_box"] == variant(110)["box"]
    assert expanded["total_attempts"] == 7 and expanded["additional_attempts"] == 2
    assert review.digest(first) == pin
    with pytest.raises(ValueError):
        review.review(source, png, first, **options, recover_runs=1)
