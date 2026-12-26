"""Paired punctuation checks on isolated synthetic pixels. No OCR or CAD."""

from copy import deepcopy
from hashlib import sha256

import pytest

from cader_mcp import small_notes_dash as dash
from cader_mcp import small_notes_geometry as geometry

TEXT = "核对设备QF-21接线及断路器。："
RUNS = [(0, 24), (30, 34), (40, 104), (110, 114), (120, 184), (190, 194), (200, 232)]


def row(y, text=TEXT):
    bounds = [10, y, 192, y + 16]
    return dict(
        kind="paragraph",
        frame=[0, 0, 200, 232],
        interval=bounds[:],
        box=bounds,
        deskew=0.0,
        rotation=0,
        review_only=True,
        grayscale=[text, 0.91],
        binary=[text.replace("21", "24"), 0.84],
    )


def rows():
    return [row(108), row(188, "𠀁复核线路电流与安全开关.：")]


def test_one_to_one_references_allow_preexisting_identifier_disagreement():
    a, b = rows()
    assert dash.pairs([a, b]) == dash.pairs([b, a]) == [(0, 1)]
    assert dash._period(a, b, RUNS)
    assert dash.pairs([a, b, row(28)]) == []
    assert not dash.pairs([a, a])


def test_small_frames_over_total_area_limit_cannot_trigger_pixel_review():
    first, second = rows(), rows()
    for sample in first:
        sample["frame"] = [0, 0, 1024, 1024]
    for sample in second:
        sample["frame"] = [1024, 0, 2048, 1024]
    assert dash.pairs(first) == dash.pairs(second) == [(0, 1)]
    assert not dash.pairs(first + second)


def test_isolated_colon_skips_the_geometry_pass(monkeypatch):
    from cader_mcp import agent_note_spacing

    monkeypatch.setattr(geometry, "review", lambda *_a, **_kw: pytest.fail("unnecessary decode"))
    assert agent_note_spacing._geometry(b"", {}, "", "", [rows()[0]], []) == ({}, {})


@pytest.mark.parametrize(
    "text",
    [
        "核对设备铭牌及线路标号：",
        "核对相邻断路器列表：",
        "核对线路标号QF-21.：",
        "核对线路标号QF-２１.：",
        "铭牌。:",
        "Verify relay QF21.:",
        "核对电流互感器(回路。:",
        "回路编号及线路说明。:1",
        "对照原图核对接线表：。",
    ],
)
def test_ordinary_titles_numbers_and_incomplete_clauses_do_not_get_a_flag(text):
    assert not dash.eligible(row(108, text))


@pytest.mark.parametrize(
    "fault",
    [
        "kind",
        "writable",
        "detached",
        "single",
        "angle",
        "frame",
        "overlap",
        "height",
        "zero",
        "width",
        "right",
        "area",
        "pressure",
        "third",
        "gray",
        "binary",
        "other",
        "duplicate",
    ],
)
def test_pairs_rejected_before_any_pixel_access(fault):
    data = rows()
    a, b = data
    if fault == "kind":
        a["kind"] = "callout"
    if fault == "writable":
        b["review_only"] = False
    if fault == "detached":
        b["interval"][2] += 10
    if fault == "single":
        data.pop()
    if fault == "angle":
        a["deskew"] = 1.0
    if fault == "frame":
        b["frame"][1] = 4
    if fault == "overlap":
        b["box"] = a["box"]
    if fault == "height":
        a["interval"][3] += 4
    if fault == "zero":
        b["interval"][1] = b["interval"][3]
    if fault == "width":
        b["interval"][0] = 162
    if fault == "right":
        a["interval"][2] = 210
    if fault == "area":
        a["frame"] = b["frame"] = [0, 0, 2048, 1024]
    if fault == "pressure":
        data.extend(row(n * 10) for n in range(15))
    if fault == "third":
        data.append(row(28))
    if fault == "gray":
        b["grayscale"][1] = 0.87
    if fault == "binary":
        b["binary"][1] = 0.77
    if fault == "other":
        b["binary"][0] = b["binary"][0][:-1]
    if fault == "duplicate":
        data.append(deepcopy(a))
    assert dash.compare(b"", {}, data, [], expected_sha256=None, packet_sha256=None) == {}


@pytest.mark.parametrize(
    "fault", ["short_dash", "wrong_period", "wide_dot", "gaps", "phase", "one_row", "detached"]
)
def test_interrupted_or_unrelated_stripe_is_not_evidence(fault):
    a, b = rows()
    runs = RUNS[:]
    if fault == "short_dash":
        runs[0] = (17, 24)
    if fault == "wrong_period":
        runs[:3] = [(0, 32), (38, 42), (48, 104)]
    if fault == "wide_dot":
        runs[3] = (107, 116)
    if fault == "gaps":
        runs[2] = (40, 109)
    if fault == "phase":
        a = row(97)
    if fault == "one_row":
        a = b
    if fault == "detached":
        runs[-1] = (200, 208)
    assert not dash._period(a, b, runs)


def canvas(data):
    np = pytest.importorskip("numpy")
    pytest.importorskip("cv2")
    image = np.zeros((232, 200), np.uint8)
    for start, end in RUNS:
        image[start:end, 184:188] = 245
    for item in data:
        _, y, _, s = item["interval"]
        image[y:s, 12:148:3] = 180
    return image


@pytest.mark.parametrize(
    "change", ["clear", "solid", "extra", "margin", "blank", "wide", "isolated", "short", "shift"]
)
def test_actual_colons_and_missing_context_abstain(change):
    a, b = data = rows()
    image = canvas(data)
    original = image.copy()
    assert dash._support(image, a, b)
    if change == "clear":
        image[30:34, :] = 0
    if change == "solid":
        image[:, 184:188] = 220
    if change == "extra":
        image[116, 184:188] = 220
    if change == "margin":
        image[108:124, 162:182] = 225
    if change == "blank":
        image[:, :150] = 0
    if change == "wide":
        image[108:124, 178:188] = 240
    if change == "isolated":
        image[:] = 0
        for lo in (108, 188):
            image[lo : lo + 16] = original[lo : lo + 16]
    if change == "short":
        image[205:] = 0
    if change == "shift":
        image[188:204, :] = original[188:204, ::-1]
    assert not dash._support(image, a, b)
    if change in ("isolated", "clear", "short"):
        for lo in (108, 188):
            assert (image[lo : lo + 16] == original[lo : lo + 16]).all()


def fixture(monkeypatch, inverted=False):
    data = rows()
    image = canvas(data)
    from cader_mcp import small_oblique

    raw = small_oblique.cv2.imencode(".png", image if inverted else 255 - image)[1].tobytes()
    signature = sha256(raw).hexdigest()
    packet = dict(
        schema="cader.small-text.v1",
        model_sha256=geometry.route.small_review.PINNED,
        review_only=True,
        delivery=False,
        source_sha256=signature,
        pixels_sha256=signature,
        page_origin="top-left",
        boxes="pixel, xyxy, half open",
        size=[200, 232],
        rows=[dict(rotation=0)],
        oblique_rows=data,
        tall_rows=[],
        spaced_rows=[],
        code_rows=[],
        repeat_rows=[],
        review_attempts=1440,
        steep=dict(attempts=0),
    )
    geometry_rows = [
        {k: v for k, v in item.items() if k not in ("grayscale", "binary")}
        for item in deepcopy(data)
    ]
    monkeypatch.setattr(small_oblique, "propose", lambda gray, limit: geometry_rows)
    monkeypatch.setattr(geometry.route.full, "_Reader", lambda: pytest.fail("unexpected OCR"))
    return raw, packet, dict(expected_sha256=signature, packet_sha256=dash.adapt.digest(packet))


@pytest.mark.parametrize("inverted", [True, False])
def test_explicit_geometry_option_uses_bound_original_page(monkeypatch, inverted):
    raw, packet, kwargs = fixture(monkeypatch, inverted)
    before = deepcopy(packet)
    assert not geometry.review(raw, packet, **kwargs)["alternatives"]
    report = geometry.review(raw, packet, with_dash=True, **kwargs)
    assert report["delivery"] is False and report["review_only"] is True
    assert report["attempts"] == 0 and report["total_attempts"] == 1440
    assert len(report["alternatives"]) == 2 and before == packet
    for n, item in enumerate(report["alternatives"]):
        text = packet["oblique_rows"][n]["grayscale"][0]
        assert item["reason"] == "dash_dot" and item["index"] == n
        assert item["evidence"] == dict(at=len(text) - 1, reference=1 - n)
        assert item["original"] == text and item["alternative"] == text[:-1]
        assert item["content_changed"] is False and item["identifier_disagreement"] is (n == 0)
        assert dash.notes._protected(text) == dash.notes._protected(item["alternative"])


@pytest.mark.parametrize(
    "fault", ["input", "signature", "foreign", "size", "crop", "delivery", "cost"]
)
def test_tampered_pixels_and_receipts_are_rejected(monkeypatch, fault):
    raw, packet, kwargs = fixture(monkeypatch)
    if fault == "input":
        raw += b"x"
    if fault == "signature":
        kwargs["packet_sha256"] = "c" * 64
    if fault == "foreign":
        packet["oblique_rows"][1]["interval"][0] += 1
    if fault == "size":
        packet["size"][0] += 1
    if fault == "delivery":
        packet["delivery"] = True
    if fault == "cost":
        packet["review_attempts"] = 1441
    if fault in ("foreign", "size", "delivery", "cost"):
        kwargs["packet_sha256"] = dash.adapt.digest(packet)
    if fault == "crop":
        original = geometry.route.full._crops

        def stale(*args):
            panels = original(*args)
            panels[-1][6, 6] ^= 255
            return panels

        monkeypatch.setattr(geometry.route.full, "_crops", stale)
    with pytest.raises(ValueError):
        geometry.review(raw, packet, with_dash=True, **kwargs)
