"""Pure fixtures for the isolated, read-only geometry pass. No model or CAD."""

import hashlib
from copy import deepcopy
from types import SimpleNamespace

import pytest

from cader_mcp import small_notes_geometry as geometry

RAW = b"local page fixture"
SOURCE = hashlib.sha256(RAW).hexdigest()
digest = geometry.adapt.digest
TITLE = "要求：<导线安装>>另见<<QF-01>>。"
LABEL = "川电压测量表"


class Patch:
    """Positive ink with the same five-pixel border as the deskewed reader."""

    def __init__(self, width, height=16):
        self.shape = height + 10, width + 10
        self.pixels = [[0] * (width + 10) for _ in range(height + 10)]

    def tolist(self):
        return deepcopy(self.pixels)


def make_row(n, text, width, kind="paragraph", *, binary=None, confidence=0.98):
    bounds = [0, 30 * n, width, 30 * n + 16]
    return dict(
        kind=kind,
        review_only=True,
        box=bounds,
        interval=bounds[:],
        frame=[0, 0, 600, 300],
        rotation=358,
        deskew=2,
        grayscale=[text, confidence],
        binary=[text if binary is None else binary, 0.89],
    )


def title_fixture(text=TITLE, *, dx=0, level=255, shape="double"):
    alt = text.replace("<导线", "<<导线")
    width = int(geometry.notes._width(alt) * 12)
    rows = [make_row(0, text, width, binary=text.replace("<导线", "《导线"))]
    rows.extend(make_row(i, "用于校准字距示例", 96) for i in (1, 2, 3))
    patch = Patch(width)
    for marker in ("<<导线", "<<QF"):
        left = round(12 * geometry.notes._width(alt[: alt.index(marker)]))
        for y in range(3, 14):
            x = abs(y - 8)
            if shape == "right":
                x = 5 - x
            if shape == "bars":
                x = 3
            for offset in (0, 6):
                if (shape == "single" and offset) or (
                    shape == "absent_reference" and marker == "<<QF"
                ):
                    continue
                patch.pixels[5 + y][5 + left + dx + x + offset] = level
    return rows, patch


def edge_fixture(*, dx=0, level=255):
    rows = [
        make_row(0, LABEL, 82, "callout", binary=LABEL[1:], confidence=0.85),
        make_row(1, LABEL[1:], 82, "callout"),
    ]
    patch = Patch(82)
    for line in patch.pixels:
        line[5 + dx : 7 + dx] = [level, level]
    for line in patch.pixels[9:15]:
        line[18:80] = [level] * 62
    return rows, patch


@pytest.fixture
def setup(monkeypatch):
    paragraphs, title = title_fixture()
    labels, edge = edge_fixture()
    for i, row in enumerate(labels, start=len(paragraphs)):
        row["box"] = row["interval"] = [0, i * 30, 82, i * 30 + 16]
    observations = paragraphs + labels
    boxes = [
        {k: v for k, v in row.items() if k not in ("grayscale", "binary")}
        for row in deepcopy(observations)
    ]
    patches = [title, Patch(96), Patch(96), Patch(96), edge, Patch(82)]
    packet = dict(
        schema="cader.small-text.v1",
        source_sha256=SOURCE,
        pixels_sha256=SOURCE,
        model_sha256=geometry.route.small_review.PINNED,
        page_origin="top-left",
        review_only=True,
        boxes="pixel, xyxy, half open",
        size=[600, 300],
        rows=[dict(rotation=0)],
        review_attempts=1440,
        oblique_rows=observations,
        tall_rows=[],
        code_rows=[],
        repeat_rows=[],
        steep=dict(attempts=0),
        spaced_rows=[],
    )
    capture = geometry.route.full
    monkeypatch.setattr(
        capture, "_page", lambda raw, source: (SimpleNamespace(shape=(300, 600)), boxes)
    )
    monkeypatch.setattr(capture, "_crops", lambda gray, rows: patches)
    monkeypatch.setattr(capture, "_Reader", lambda: pytest.fail("must not initialize OCR"))
    return packet


def review(packet, **changes):
    options = dict(expected_sha256=SOURCE, packet_sha256=digest(packet))
    return geometry.review(RAW, packet, **{**options, **changes})


def test_offers_bound_to_observations_keep_originals_and_all_identifiers(setup):
    before = deepcopy(setup)
    out = review(setup)
    assert out == review(setup) and setup == before
    assert out["checked"] == 6 and out["attempts"] == 0 and out["total_attempts"] == 1440
    assert out["review_only"] and not out["delivery"] and "rows" not in out
    assert out["alternatives_sha256"] == digest(out["alternatives"])
    title, label = out["alternatives"]
    assert title["index"] == 0 and label["index"] == 4
    assert title["reason"] == "double_chevron" and not title["content_changed"]
    assert title["alternative"] == TITLE.replace("<导线", "<<导线")
    assert label["reason"] == "left_bar" and label["content_changed"]
    assert label["alternative"] == LABEL[1:] and label["evidence"]["peers"] == [5]
    for z in (title, label):
        row = setup["oblique_rows"][z["index"]]
        assert z["window"] == geometry.notes.window_key(setup, row)
        assert z["original"] == row["grayscale"][0] and z["binary"] == row["binary"][0]
        assert geometry.notes._protected(z["original"]) == geometry.notes._protected(
            z["alternative"]
        )
        assert z["review_only"]


@pytest.mark.parametrize(("dx", "level"), [(1, 220), (-1, 255), (0, 200)])
def test_horizontal_jitter_and_reduced_contrast(dx, level):
    rows, patch = title_fixture(dx=dx, level=level)
    assert geometry._bracket(rows, 0, patch)[1]["calibration_lines"] == 3
    rows, patch = edge_fixture(dx=dx, level=level)
    assert geometry._edge(rows, 0, patch)[0] == LABEL[1:]


@pytest.mark.parametrize("shape", ["single", "right", "bars", "absent_reference"])
def test_imbalance_alone_is_not_a_second_chevron(shape):
    rows, patch = title_fixture(shape=shape)
    assert geometry._bracket(rows, 0, patch) is None


@pytest.mark.parametrize(
    "fault",
    [
        "balanced",
        "inequality",
        "operator",
        "unrelated_binary",
        "bad_confidence",
        "overlap",
        "too_few",
        "angle",
        "pitch",
        "weak",
        "changed_number",
    ],
)
def test_marker_refusals(fault):
    rows, patch = title_fixture()
    if fault == "balanced":
        rows[0]["grayscale"][0] = TITLE.replace("<导", "<<导")
    if fault == "inequality":
        rows[0]["grayscale"][0] = TITLE.replace("：<", "U<")
    if fault == "operator":
        rows[0]["grayscale"][0] = TITLE.replace("导线", "12")
    if fault == "unrelated_binary":
        rows[0]["binary"][0] = TITLE
    if fault == "bad_confidence":
        rows[0]["binary"][1] = 0.1
    if fault == "overlap":
        rows[-1] = deepcopy(rows[1])
    if fault == "too_few":
        rows.pop()
    if fault == "angle":
        rows[-1]["deskew"] += 3
    if fault == "pitch":
        rows[-1]["interval"][2] = 136
    if fault == "weak":
        rows[-1]["grayscale"][1] = 0.5
    if fault == "changed_number":
        rows[0]["grayscale"][0] = TITLE.replace("导线安装", "+22安装")
    assert geometry._bracket(rows, 0, patch) is None


def test_intact_marker_before_missing_marker_has_no_index_drift():
    rows, patch = title_fixture("另见<<QF-01>>，要求：<导线安装>>。")
    assert geometry._bracket(rows, 0, patch)[0] == "另见<<QF-01>>，要求：<<导线安装>>。"


@pytest.mark.parametrize(
    "fault",
    [
        "no_upper",
        "no_lower",
        "broken",
        "blank_after_bar",
        "filled",
        "wide",
        "offset",
        "digit",
        "chinese_number",
        "embedded_number",
        "number_in_binary",
        "missing_binary",
        "local_agreement",
        "missing_peer",
        "unreliable_peer",
        "overlap",
        "suffix",
        "strong_original",
        "unrelated_binary",
    ],
)
def test_no_han_deletion_without_local_and_disjoint_peer_evidence(fault):
    rows, patch = edge_fixture(dx=2 if fault == "offset" else 0)
    if fault in ("no_upper", "no_lower", "broken"):
        y = {"no_upper": 3, "no_lower": -4, "broken": 9}[fault]
        patch.pixels[y][5:7] = [0, 0]
    if fault == "blank_after_bar":
        for row in patch.pixels:
            row[18:80] = [0] * 62
    if fault == "filled":
        for row in patch.pixels[7:18]:
            row[7:17] = [255] * 10
    if fault == "wide":
        for row in patch.pixels:
            row[7:10] = [255] * 3
    if fault == "digit":
        rows[0]["grayscale"][0] = "0" + LABEL[1:]
    if fault == "chinese_number":
        rows[0]["grayscale"][0] = "三" + LABEL[1:]
    if fault == "embedded_number":
        rows[0]["grayscale"][0] = LABEL + "1"
    if fault == "number_in_binary":
        rows[0]["binary"][0] += "2"
    if fault == "missing_binary":
        rows[0]["binary"] = ["", 0.0]
    if fault == "local_agreement":
        rows[0]["binary"][0] = LABEL
    if fault == "missing_peer":
        rows.pop()
    if fault == "unreliable_peer":
        rows[1]["grayscale"][1] = 0.9
    if fault == "overlap":
        rows[1]["box"] = rows[0]["box"]
    if fault == "suffix":
        rows[0]["grayscale"][0] = LABEL[1:] + LABEL[0]
    if fault == "strong_original":
        rows[0]["grayscale"][1] = 0.98
    if fault == "unrelated_binary":
        rows[0]["binary"][0] = "工程标注"
    assert geometry._edge(rows, 0, patch) is None


@pytest.mark.parametrize("fault", ["signature", "source", "packet", "box", "budget", "reading"])
def test_binding_and_limits(setup, fault):
    opts = {}
    if fault == "signature":
        opts["packet_sha256"] = "a" * 64
    if fault == "source":
        opts["expected_sha256"] = "b" * 64
    if fault == "packet":
        setup["delivery"] = True
    if fault == "box":
        setup["oblique_rows"][0]["box"][1] += 1
    if fault == "budget":
        setup["review_attempts"] = 1441
    if fault == "reading":
        setup["oblique_rows"][1]["grayscale"] = ["x" * 129, 0.6]
    with pytest.raises(ValueError):
        review(setup, **opts)


def test_no_alternative_if_identifier_guard_disagrees(setup, monkeypatch):
    monkeypatch.setattr(geometry, "_bracket", lambda *args: ("工程编号QF-02", {}))
    assert [z["reason"] for z in review(setup)["alternatives"]] == ["left_bar"]


def test_no_overlong_alternative(setup, monkeypatch):
    monkeypatch.setattr(geometry, "_edge", lambda *args: ("字符" * 65, {}))
    assert [z["reason"] for z in review(setup)["alternatives"]] == ["double_chevron"]


def test_broken_bars_do_not_combine_into_one_continuous_stroke():
    rows, patch = edge_fixture()
    patch.pixels[3][5] = 0
    patch.pixels[-4][6] = 0
    assert geometry._edge(rows, 0, patch) is None


def test_binary_disagreement_is_visible_and_never_rewrites_the_identifier(setup):
    row = setup["oblique_rows"][0]
    row["binary"][0] = row["binary"][0].replace("QF-01", "QF-11")
    title = review(setup)["alternatives"][0]
    assert title["identifier_disagreement"]
    assert "QF-01" in title["alternative"] and "QF-11" in title["binary"]


def test_no_steep_fallback_and_no_inferred_legacy_capacity(setup):
    setup["oblique_rows"] = [dict(review_only=True, kind="steep_local")]
    for key in ("review_attempts", "steep", "code_rows", "repeat_rows", "spaced_rows"):
        setup.pop(key)
    out = review(setup)
    assert out["checked"] == 0 and out["total_attempts"] is None and not out["alternatives"]
