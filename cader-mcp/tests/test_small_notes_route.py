"""Synthetic trials of note routing. No model, image engine, CAD or external I/O."""

import hashlib
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from cader_mcp import small_notes_route as route

RAW = b"local fixture bytes"
SOURCE = hashlib.sha256(RAW).hexdigest()
digest = route.adapt.digest


@pytest.fixture
def setup(monkeypatch):
    geometry = dict(
        kind="paragraph",
        review_only=True,
        box=[0, 0, 180, 16],
        interval=[0, 0, 180, 16],
        frame=[0, 0, 200, 50],
        rotation=358,
        deskew=2,
    )
    row = dict(geometry, grayscale=["编号A2（示例", 0.81], binary=["编号A3（示例", 0.95])
    packet = dict(
        schema="cader.small-text.v1",
        source_sha256=SOURCE,
        pixels_sha256=SOURCE,
        model_sha256=route.small_review.PINNED,
        page_origin="top-left",
        review_only=True,
        boxes="pixel, xyxy, half open",
        size=[200, 50],
        rows=[dict(rotation=0)],
        review_attempts=1438,
        oblique_rows=[row],
        tall_rows=[],
        code_rows=[],
        repeat_rows=[],
        steep=dict(attempts=0),
        spaced_rows=[],
    )
    monkeypatch.setattr(
        route.full, "_page", lambda raw, source: (SimpleNamespace(shape=(50, 200)), [geometry])
    )
    monkeypatch.setattr(route.full, "_crops", lambda gray, rows: [MagicMock()])
    monkeypatch.setattr(
        route.notes, "ink_profile", lambda patch: dict(width=180, height=16, onset=None, spans=[])
    )
    calls = []

    def read(images):
        calls.append(len(images))
        return [(["编号A2（示例）", 0.96], []), (["不属于当前行", 0.99], [])]

    def batches(patches, rows, selected, name):
        yield [(object(), [0]), (object(), [])]

    monkeypatch.setattr(route.budget, "_batches", batches)
    monkeypatch.setattr(route.full, "_Reader", lambda: SimpleNamespace(read=read))
    return packet, calls


def review(packet, **kwargs):
    return route.review(RAW, packet, expected_sha256=SOURCE, packet_sha256=digest(packet), **kwargs)


def collect(packet, authorized=64):
    return route.collect(
        RAW, packet, expected_sha256=SOURCE, packet_sha256=digest(packet), authorized=authorized
    )


def test_read_only_reuses_actual_input_without_ocr_or_candidate_promotion(setup):
    packet, calls = setup
    before = deepcopy(packet)
    outcome = review(packet)
    assert not calls and packet == before
    assert outcome["attempts"] == outcome["additional_attempts"] == 0
    assert outcome["parent_attempts"] == outcome["total_attempts"] == 1438
    assert outcome["review_only"] and not outcome["delivery"] and "rows" not in outcome
    z = outcome["suggestions"][0]
    assert z["review_only"] and z["identifier_disagreement"] and z["content_disagreement"]
    assert z["original"] == z["conservative"]


def test_real_binary_can_only_supply_layout_and_punctuation(setup):
    packet, calls = setup
    packet["oblique_rows"][0]["binary"] = ["编号A2（示例）", 0.99]
    z = review(packet)["suggestions"][0]
    assert z["conservative"] == "编号A2（示例）" and not calls


def test_sealed_extra_batch_charges_reference_and_does_not_reissue_on_replay(setup):
    packet, calls = setup
    before = deepcopy(packet)
    extra = collect(packet)
    assert extra["attempts"] == 2 and calls == [2]
    assert extra["groups"][0]["observations"] == [[0, ["编号A2（示例）", 0.96]]]
    for _ in range(2):
        out = review(packet, authorized=64, extra=extra, extra_sha256=digest(extra))
        assert out["total_attempts"] == 1440 and out["attempts"] == 0
        assert out["suggestions"][0]["conservative"] == "编号A2（示例）"
    assert calls == [2] and packet == before


@pytest.mark.parametrize(("used", "granted"), [(1440, 64), (1439, 64), (1430, 0), (1420, 1)])
def test_no_incomplete_batch_or_overdraft(setup, used, granted):
    packet, calls = setup
    packet["review_attempts"] = used
    extra = collect(packet, granted)
    assert extra["attempts"] == 0 and extra["groups"] == [] and calls == []


def test_legacy_without_attempt_counter_can_never_infer_free_capacity(setup):
    packet, calls = setup
    for k in ("review_attempts", "steep", "code_rows", "repeat_rows", "spaced_rows"):
        del packet[k]
    assert collect(packet)["attempts"] == 0 and not calls
    result = review(packet)
    assert result["parent_attempts"] is None and result["total_attempts"] is None


def test_steep_rows_are_counted_but_never_reinterpreted_as_shallow(setup):
    packet, _ = setup
    packet["oblique_rows"].append(dict(kind="steep_local", review_only=True))
    packet["steep"]["attempts"] = 5
    out = review(packet)
    assert out["skipped_steep"] == 1 and len(out["suggestions"]) == 1
    packet["review_attempts"] = 3
    with pytest.raises(ValueError):
        review(packet)


@pytest.mark.parametrize(
    "fault",
    [
        "source",
        "pixels",
        "model",
        "delivery",
        "missing",
        "overspend",
        "rotation",
        "foreign",
        "reorder",
        "amount",
        "legacy",
        "bounds",
    ],
)
def test_parent_binding_and_known_geometry(setup, fault):
    p, calls = setup
    if fault == "source":
        p["source_sha256"] = "a" * 64
    if fault == "pixels":
        p["pixels_sha256"] = "1" * 64
    if fault == "model":
        p["model_sha256"] = "0" * 64
    if fault == "delivery":
        p["delivery"] = True
    if fault == "missing":
        del p["oblique_rows"][0]["binary"]
    if fault == "overspend":
        p["review_attempts"] = 1441
    if fault == "rotation":
        p["rows"][0]["rotation"] = 23
    if fault == "foreign":
        p["oblique_rows"][0]["kind"] = "other"
    if fault == "reorder":
        p["oblique_rows"].insert(0, dict(kind="steep_local", review_only=True))
    if fault == "amount":
        p["review_attempts"] = False
    if fault == "legacy":
        del p["review_attempts"]
    if fault == "bounds":
        p["oblique_rows"][0]["box"] = [0, 0, 187, 16]
    with pytest.raises(ValueError):
        collect(p)
    assert calls == []


@pytest.mark.parametrize(
    "fault", ["undercharge", "group", "shuffle", "stale", "pin", "limit", "index", "nan"]
)
def test_extra_is_indivisible_and_bound_to_original_packet(setup, fault):
    p, _ = setup
    extra = collect(p)
    seal = digest(extra)
    if fault == "undercharge":
        extra["attempts"] = 1
    if fault == "group":
        extra["groups"] = []
    if fault == "shuffle":
        extra["groups"][0]["view"] = "wide"
    if fault == "stale":
        extra["groups"][0]["observations"][0][1][0] = "伪造"
    if fault == "pin":
        extra["model_sha256"] = "b" * 64
    if fault == "limit":
        extra["authorized"] = 12
    if fault == "index":
        extra["groups"][0]["observations"][0][0] = False
    if fault == "nan":
        extra["groups"][0]["observations"][0][1][1] = float("nan")
    if fault not in ("stale", "nan"):
        seal = digest(extra)
    with pytest.raises(ValueError):
        review(p, authorized=64, extra=extra, extra_sha256=seal)


def test_prior_is_separately_accounted_and_never_copied_from_another_window(setup, monkeypatch):
    packet, calls = setup
    packet["review_attempts"] = 1440
    row = packet["oblique_rows"][0]
    screen = dict(row, ends=None)
    del screen["binary"]
    record = dict(
        screen=[screen], focused=dict(packet=dict(oblique_rows=[deepcopy(row)])), selected=[0]
    )

    def replay(raw, record, *, expected_sha256, capture_sha256):
        assert expected_sha256 == SOURCE and digest(record) == capture_sha256
        return dict(
            capture_attempts=811, suggestions=[dict(reviewed=True, conservative="编号A2（示例）")]
        )

    monkeypatch.setattr(route.budget, "replay", replay)
    out = review(packet, prior=record, prior_sha256=digest(record))
    assert out["prior_attempts"] == 811 and out["total_attempts"] == 1440 and not calls
    assert out["suggestions"][0]["prior_reused"]
    with pytest.raises(ValueError):
        review(packet, prior=record)
    with pytest.raises(ValueError):
        review(packet, prior=record, prior_sha256=digest(record), extra={}, extra_sha256=digest({}))
    record["focused"]["packet"]["oblique_rows"][0]["binary"] = ["其他", 1]
    with pytest.raises(ValueError):
        review(packet, prior=record, prior_sha256=digest(record))
