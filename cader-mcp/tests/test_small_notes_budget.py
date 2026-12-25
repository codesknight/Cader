"""Budget tests use synthetic ink and a deterministic local recognizer fixture."""

import hashlib
import json
from copy import deepcopy

import pytest

from cader_mcp import small_notes_adapt as adapt
from cader_mcp import small_notes_budget as budget


def observation(text, y, *, ends=None, kind="callout"):
    return dict(kind=kind, box=[10, y, 220, y + 16], grayscale=[text, 0.92], ends=ends)


@pytest.mark.parametrize("value", [False, 0, -2, 10.1, 1441])
def test_invalid_limits_do_not_load_images_or_models(value):
    with pytest.raises(ValueError):
        budget.capture(b"image", expected_sha256="0" * 64, limit=value)


def test_schedule_uses_confidence_and_geometry_not_input_indices():
    rows = [
        observation("文字标注", 2, ends=[0.44, 0.8]),
        observation("普通短行", 50),
        observation("文字标注", 28, ends=[0.2, 0.9]),
    ]
    # Three initial reads, two possible references per view, one weak end.
    for order in (rows, rows[::-1], rows[1:] + rows[:1]):
        selected = budget._schedule(order, 49)
        assert [order[i]["box"][1] for i in selected] == [28]
    assert budget._schedule(rows, 3) == []
    with pytest.raises(ValueError):
        budget._schedule(rows, 2)


def test_reserves_whole_paragraph_neighbourhood_and_no_weak_ends_for_two_uncertain_edges():
    text = "图中编号表示线路相关设备"
    rows = [observation(text, k * 24, kind="paragraph") for k in range(2)]
    rows.append(observation("两端含糊", 80, ends=[0.41, 0.3]))
    assert budget._schedule(rows, 60) == []
    assert budget._schedule(rows, 61) == [0, 1]
    assert budget._schedule(rows, 1440) == [0, 1]


def test_only_numbers_and_simple_unambiguous_lines_never_trigger_local_changes():
    rows = [observation(s, i * 20) for i, s in enumerate(["51", "X1-02", "测试", "中文标注"])]
    assert budget._schedule(rows, 1440) == []


def test_weak_end_requires_agreement_with_ctc_trace():
    row = observation("测试标注", 10)
    q = budget._screen(row, [row["grayscale"], [(1, "测", 0.23, []), (2, "错", 0.86, [])]])
    assert q["ends"] is None
    with pytest.raises(ValueError):
        budget._screen(row, [["测试", 0.91], [(1, "测", float("nan"), []), (2, "试", 0.86, [])]])


def test_invalid_manifest_before_replay():
    with pytest.raises(ValueError):
        budget.replay(b"png", {}, expected_sha256="a" * 64, capture_sha256="b" * 64)


@pytest.fixture
def vision():
    return pytest.importorskip("numpy"), pytest.importorskip("cv2")


def test_reference_reproduces_widest_normalization_even_when_that_row_is_deferred(vision):
    np, _ = vision
    p = [np.full((26, w + 10), q, np.uint8) for w, q in [(190, 5), (220, 64), (300, 190)]]
    groups = list(budget._batches(p, [{}] * 3, [0], "thin"))
    assert len(groups) == 1 and [ids for _, ids in groups[0]] == [[0], []]
    assert groups[0][1][0].shape[1] == (300 + 4) * 3
    assert len(list(budget._batches(p, [{}] * 3, [2], "thin"))[0]) == 1


def test_actual_width_cost_can_release_a_complete_group_without_exceeding_limit(vision):
    np, _ = vision
    rows = [observation("1.现场说明", 0), observation("中", 20), observation("短", 40)]
    for row in rows:
        row.update(frame=[0, 0, 280, 80], interval=[5, 10, 235, 26])
    patches = [np.full((26, 240), n, np.uint8) for n in (5, 45, 200)]
    assert budget._schedule(rows, 12) == []
    assert budget._plan(rows, 12, patches) == [0]
    assert budget._plan(rows, 11, patches) == []


def test_reuse_requires_exact_same_pixels_and_shape(vision):
    np, _ = vision
    image = np.zeros((10, 14), np.uint8)
    reader = budget._ReuseGray(None, [image], [("text", [])], 1, [], [], [])
    reader.names = iter(["gray"])
    with pytest.raises(ValueError):
        reader.read([image + 1], align=True)


class FakeReader:
    def __init__(self, words):
        self.words = words
        self.calls = []

    def read(self, images, *, align=False):
        self.calls.append(len(images))
        if len(self.calls) == 1:
            assert align
            return [([s, 0.94], []) for s in self.words]
        return [([self.words[-1], 0.94], []) for im in images]


def fixture_page(vision, monkeypatch):
    np, cv2 = vision
    from cader_mcp import small_oblique

    gray = np.full((130, 320), 255, np.uint8)
    ink = np.random.default_rng(2).integers(0, 255, (16, 210), dtype=np.uint8)
    entries = []
    for i in range(3):
        y = 40 * i + 9
        w = 270 if i == 0 else 210
        gray[y : y + 16, 8:218] = ink
        entries.append(
            dict(
                kind="paragraph",
                box=[8, y, w + 8, y + 16],
                frame=[0, y - 8, w + 20, y + 24],
                interval=[8, 8, w + 8, 24],
                deskew=1.0,
                rotation=359,
                review_only=True,
            )
        )
    raw = cv2.imencode(".png", gray)[1].tobytes()
    key = hashlib.sha256(raw).hexdigest()
    sample = "成对的相似段落保留自己的原始编号"
    reader = FakeReader(["A2", sample, sample])
    monkeypatch.setattr(small_oblique, "propose", lambda gray, limit: deepcopy(entries))
    monkeypatch.setattr(budget.full, "_Reader", lambda: reader)
    return raw, key, reader


def test_roundtrip_restores_original_indices_and_conservative_budget(vision, monkeypatch):
    raw, key, reader = fixture_page(vision, monkeypatch)
    record = budget.capture(raw, expected_sha256=key)
    assert record["selected"] == [1, 2]
    assert record["references"] > 0
    assert record["attempts"] == 3 + 2 * 9 + 2 * 3 + record["references"]
    # Identical pixels can share a recognizer result. Charge all selected views.
    assert record["attempts"] >= sum(reader.calls)
    seal = adapt.digest(record)
    monkeypatch.setattr(budget.full, "_Reader", lambda: pytest.fail("unexpected OCR"))
    replay = budget.replay(
        raw, json.loads(json.dumps(record)), expected_sha256=key, capture_sha256=seal
    )
    assert replay["reviewed"] == 2 and replay["deferred"] == 1
    assert replay["attempts"] == 0 and replay["capture_attempts"] == record["attempts"]
    assert replay["review_only"] and not replay["delivery"] and "rows" not in replay
    a, b, c = replay["suggestions"]
    assert a["blocked"] and not a["reviewed"] and a["conservative"] == "A2"
    assert b["index"] == 1 and b["partner"] == 2 and c["partner"] == 1
    assert replay["suggestions_sha256"] == adapt.digest(replay["suggestions"])


def test_screening_only_is_explicit_and_cannot_hide_partial_evidence(vision, monkeypatch):
    raw, key, reader = fixture_page(vision, monkeypatch)
    record = budget.capture(raw, expected_sha256=key, limit=3)
    assert reader.calls == [3] and record["focused"] is None
    out = budget.replay(raw, record, expected_sha256=key, capture_sha256=adapt.digest(record))
    assert out["reviewed"] == 0 and out["deferred"] == 3
    assert all(not q["reviewed"] and q["blocked"] for q in out["suggestions"])
    record["focused"] = {}
    with pytest.raises(ValueError):
        budget.replay(raw, record, expected_sha256=key, capture_sha256=adapt.digest(record))


@pytest.mark.parametrize(
    "fault",
    [
        "changed",
        "order",
        "window",
        "ctc",
        "views",
        "selection",
        "charge",
        "deferred",
        "model",
        "focus",
        "width",
        "delivery",
        "source",
        "key",
    ],
)
def test_replay_rejects_tampering_or_missing_evidence(vision, monkeypatch, fault):
    raw, key, _ = fixture_page(vision, monkeypatch)
    record = budget.capture(raw, expected_sha256=key)
    seal = adapt.digest(record)
    if fault == "changed":
        record["screen"][0]["grayscale"][0] = "A5"
    if fault == "order":
        record["screen"].reverse()
    if fault == "window":
        record["focused"]["evidence"][0]["window"] = "1" * 64
    if fault == "ctc":
        record["screen"][0]["ends"] = [True, 0]
    if fault == "views":
        del record["focused"]["evidence"][0]["views"]["gray"]
    if fault == "selection":
        record["selected"].reverse()
    if fault == "charge":
        record["attempts"] -= 1
    if fault == "deferred":
        record["selected"] = []
    if fault == "model":
        record["model_sha256"] = "0" * 64
    if fault == "focus":
        record["focused"] = None
    if fault == "width":
        record["references"] += 1
    if fault == "delivery":
        record["delivery"] = True
    if fault == "source":
        raw += b"x"
    if fault == "key":
        record["focused"]["cache_sha256"] = "0" * 64
    if fault != "changed":
        seal = adapt.digest(record)
    with pytest.raises(ValueError):
        budget.replay(raw, record, expected_sha256=key, capture_sha256=seal)
