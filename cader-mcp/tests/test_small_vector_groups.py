"""Synthetic, no model or real CAD required."""

import hashlib
import importlib
import json

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
pytest.importorskip("scipy")
engine = importlib.import_module("cader_mcp.small_vector_groups")
runs = importlib.import_module("cader_mcp.small_vector_runs")


def sheet(*, rows=6, turn=0, gap=6, last=(6,), obstacle=False):
    # Rotate an upright scene, including the gap between word fragments.
    image = np.full((16 * rows, 120), 255, np.uint8)
    checks = []
    for line in range(rows):
        x = 3
        y = 3 + 16 * line
        for step in (0, *(last if line == rows - 1 else (gap,))):
            x += step
            r, b = x + 18, y + 10
            image[y:b, x:r:3] = 48
            box = {
                0: [x, y, r, b],
                90: [y, 120 - r, b, 120 - x],
                180: [120 - r, len(image) - b, 120 - x, len(image) - y],
                270: [len(image) - b, x, len(image) - y, r],
            }[turn]
            obs = dict(box=box, rotation=turn, binary=["ZX5", 0.99], grayscale=["ZX5", 0.97])
            checks.append(
                dict(
                    observation=obs,
                    rank=len(checks),
                    primary=None,
                    reason="additional",
                    review_only=True,
                )
            )
            x = r
    if obstacle:
        image[-16:, 23] = 192
    image = np.ascontiguousarray(np.rot90(image, turn // 90))
    view = dict(
        size=list(image.shape[::-1]),
        pixels_sha256=hashlib.sha256(image).hexdigest(),
        dpi=508,
        delivery=False,
        review_only=True,
    )
    return image, dict(
        schema="cader.vector-review.v1",
        prior_attempts=12,
        additional_attempts=len(checks),
        total_attempts=12 + len(checks),
        checks=checks,
        view=view,
        delivery=False,
        review_only=True,
    )


def groups(image, packet):
    pin = engine.digest(packet)
    result = engine.review(image, packet, expected_sha256=pin)
    assert result["review_only"] and not result["delivery"]
    assert result["source_sha256"] == pin == engine.digest(packet)
    assert result["total_attempts"] == packet["total_attempts"]
    assert "ZX5" not in json.dumps(result)
    assert len({i for q in result["groups"] for i in q["parts"]}) == sum(
        len(q["parts"]) for q in result["groups"]
    )
    return result["groups"]


@pytest.mark.parametrize("turn", [0, 90, 180, 270])
def test_reading_order_gap_counts_and_occlusion(turn):
    image, packet = sheet(turn=turn, last=(6, 12))
    values = groups(image, packet)
    assert len(values) == 6
    last = values[-1]
    assert last["parts"] == [10, 11, 12]
    assert last["rotation"] == turn
    assert last["spaces"] == [1, 2] and last["gaps"] == [6, 12]
    assert last["witnesses"] == 5 and last["separator_px"] == 6
    assert (image < 224).sum() == 13 * 60
    assert len(groups(*sheet(turn=turn, obstacle=True))) == 5


def test_other_lines_are_required_and_one_chain_gets_one_vote():
    assert not groups(*sheet(rows=4, last=(6, 6)))
    assert len(groups(*sheet(rows=5, last=(6, 6)))) == 5
    image, packet = sheet(rows=5)
    packet["checks"][-1]["observation"]["binary"][0] = "ZX6"
    # Only the last row has four independent spacing examples.
    assert [item["parts"] for item in groups(image, packet)] == [[8, 9]]
    assert len(groups(*sheet(gap=8, last=(8,)))) == 6
    assert groups(*sheet(gap=8, last=(8,)))[-1]["separator_px"] == 8


@pytest.mark.parametrize("last", [(1,), (3,), (9,), (21,), (6, 6, 6)])
def test_does_not_round_ambiguous_gaps_bridge_columns_or_split_long_chains(last):
    assert len(groups(*sheet(last=last))) == 5


def test_primary_links_intersections_and_forks_are_excluded():
    image, packet = sheet()
    packet["checks"][0].update(primary=1, reason="inspect_detail")
    assert len(groups(image, packet)) == 5
    image, packet = sheet()
    packet["checks"][-1]["observation"]["box"][1] += 5
    assert len(groups(image, packet)) == 5
    for angle in (0, 90):
        image, packet = sheet()
        copy = json.loads(json.dumps(packet["checks"][-1]))
        copy["rank"] = 21
        copy["observation"]["rotation"] = angle
        packet["checks"].append(copy)
        packet["total_attempts"] += 1
        packet["additional_attempts"] += 1
        assert len(groups(image, packet)) == 5


def test_input_pins_limits_and_receipt():
    image, packet = sheet()
    pin = engine.digest(packet)
    image[0, 0] = 0
    with pytest.raises(ValueError):
        engine.review(image, packet, expected_sha256=pin)
    image[0, 0] = 255
    packet["checks"][1]["observation"]["grayscale"][0] = "ZZZ"
    with pytest.raises(ValueError):
        engine.review(image, packet, expected_sha256=pin)
    for change in (
        dict(review_only=False),
        dict(delivery=True),
        dict(prior_attempts=1430, total_attempts=1442),
        dict(total_attempts=0),
        dict(view=dict(packet["view"], dpi=254)),
    ):
        with pytest.raises(ValueError):
            groups(image, dict(packet, **change))
    for change in (dict(primary=1), dict(rank=1), dict(rank=True), dict(review_only=0)):
        image, packet = sheet()
        packet["checks"][0].update(change)
        with pytest.raises(ValueError):
            groups(image, packet)
    for change in (dict(rotation=45), dict(box=[1, 2, 3, 800]), dict(binary=["X", 2])):
        image, packet = sheet()
        packet["checks"][0]["observation"].update(change)
        with pytest.raises(ValueError):
            groups(image, packet)


def _feature(x=10, width=64, turn=0):
    return dict(box=[x, 5, x + width, 21], rotation=turn, hits=2, features=[1])


def _widen(*, choices=((0, None),), primary=None, tail=None, proposals=None, weight=0.8):
    parent = dict(rows=primary or [], size=[100, 100])
    view = dict(size=[200, 200], profiles=[dict(height_254=7)])
    ranked = [_feature(10, 39), _feature(57, 17)] if tail is None else tail
    return runs.recover(
        parent,
        view,
        [_feature()] if proposals is None else proposals,
        None,
        ranked,
        choices,
        lambda rows, _: [weight] * len(rows),
    )


def test_full_run_replaces_one_slot_before_any_reading():
    choice, evidence = _widen()[0]
    assert choice == dict(box=[10, 5, 74, 21], rotation=0, detector=0.8, hits=2)
    assert evidence == dict(slot_box=[10, 5, 49, 21], members=[0, 1])
    assert _widen(tail=[_feature(10, 27), _feature(42, 10), _feature(56, 18)])
    assert not _widen(choices=((0, 0),))
    assert not _widen(choices=((0, None), (1, None)))
    assert not _widen(primary=[_feature(5, 16)])
    assert not _widen(weight=0.16)
    assert not _widen(proposals=[_feature(), _feature(9, 67)])
    assert not _widen(tail=[_feature(10, 39), _feature(57, 17, 90)])
    assert not _widen(tail=[_feature(10, 39), _feature(57, 30)])
    assert not _widen(tail=[_feature(10, 39), _feature(57, 17), _feature(73, 19)])
    assert not _widen(tail=[_feature()] * (runs.MAX_RANKED + 1))
    assert not _widen(proposals=[_feature()] * 8193)
