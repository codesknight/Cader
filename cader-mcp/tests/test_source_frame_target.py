import copy
import hashlib

import pytest

from cader_mcp.source_frame_target import frame_target
from cader_mcp.source_geometry_fidelity import geometry_fidelity

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")


def fixture(tmp_path):
    image = np.full((100, 100), 255, np.uint8)
    # Three real frame sides and all four corner anchors; top is scanned out.
    for a, b in [((20, 20), (20, 50)), ((20, 50), (60, 50)), ((60, 50), (60, 20))]:
        cv2.line(image, a, b, 0, 1)
    cv2.line(image, (5, 85), (95, 85), 0, 1)  # Unrelated wire is never repaired.
    path = tmp_path / "source.png"
    cv2.imwrite(str(path), image)
    source = {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "width": 100, "height": 100}
    fact = {
        "receipt_id": "a" * 64,
        "source_sha256": source["sha256"],
        "bounds": [10, 10, 80, 80],
        "classification": "frame-outline-intent",
        "restoration": {
            "kind": "complete-frames",
            "expected_count": 1,
            "description": "Restore this frame only; do not connect other wires",
        },
    }
    policy = {
        "contract": "source-user-frame-target/1",
        "confirmations": [fact],
        "frames": [
            {
                "item_id": "frame",
                "confirmation_id": fact["receipt_id"],
                "bounds": [20, 20, 60, 50],
                "width": 1,
            }
        ],
    }
    item = {
        "id": "frame",
        "kind": "path",
        "points": [[20, 20], [60, 20], [60, 50], [20, 50]],
        "closed": True,
        "stroke_width": 1,
    }
    request = {
        "source": source,
        "bounds": [15, 15, 70, 60],
        "items": [item],
        "outside": [],
        "ports": [],
        "context_sha256": "b" * 64,
    }
    return image, path, source, policy, request


def test_confirmed_target_retains_source_and_never_rewrites_image_or_other_wire(tmp_path):
    image, path, source, policy, _ = fixture(tmp_path)
    original = path.read_bytes()
    before = image.copy()
    target, proof = frame_target(image, policy, source)
    assert proof["eligible"] and proof["added_pixels"] > 0
    assert not proof["quality_accepted"]
    assert np.array_equal(image, before) and path.read_bytes() == original
    assert np.array_equal(target[image < 223], image[image < 223])
    assert np.array_equal(target[70:], image[70:])
    assert proof["witnesses"][0]["anchored"]


def test_raw_topology_rejects_closed_frame_but_scoped_confirmed_target_can_support_it(tmp_path):
    _, path, _, policy, request = fixture(tmp_path)
    raw = geometry_fidelity(path, request)
    assert not raw["geometry_supported"] and "frame_completion" not in raw
    target = geometry_fidelity(path, {**request, "frame_completion": policy})
    assert target["geometry_supported"], target
    assert target["frame_completion"]["eligible"]
    assert target["source_topology"] == target["proposal_topology"]
    assert target["source_sha256"] == request["source"]["sha256"]
    assert target["quality_accepted"] is False


@pytest.mark.parametrize(
    "bad", ["source", "classification", "count", "receipt", "outside", "duplicate", "group_edge"]
)
def test_invalid_or_out_of_scope_intent_cannot_create_target(tmp_path, bad):
    image, _, source, policy, _ = fixture(tmp_path)
    if bad == "source":
        policy["confirmations"][0]["source_sha256"] = "f" * 64
    if bad == "classification":
        policy["confirmations"][0]["classification"] = "nonliteral-graphic"
    if bad == "count":
        policy["confirmations"][0]["restoration"]["expected_count"] = 0
    if bad == "receipt":
        policy["frames"][0]["confirmation_id"] = "f" * 64
    if bad == "outside":
        policy["frames"][0]["bounds"][0] = 9
    if bad == "duplicate":
        policy["frames"].append(copy.deepcopy(policy["frames"][0]))
    with pytest.raises(ValueError, match="SOURCE_FRAME"):
        frame_target(image, policy, source, [20, 10, 80, 80] if bad == "group_edge" else None)


@pytest.mark.parametrize("kind", ["invented", "too_wide"])
def test_user_intent_without_real_anchors_or_width_support_is_not_eligible(tmp_path, kind):
    image, _, source, policy, _ = fixture(tmp_path)
    if kind == "invented":
        policy["frames"][0]["bounds"] = [25, 57, 65, 75]
    else:
        policy["frames"][0]["width"] = 3
    target, proof = frame_target(image, policy, source)
    assert not proof["eligible"]
    assert proof["added_pixels"] == 0
    assert np.array_equal(target, image)


def test_subpixel_frame_at_image_edge_is_uncertain_not_an_index_error(tmp_path):
    image, _, source, policy, _ = fixture(tmp_path)
    policy["confirmations"][0]["bounds"] = [10, 10, 100, 100]
    policy["frames"][0]["bounds"] = [20, 20, 99.9, 50]
    target, proof = frame_target(image, policy, source)
    assert not proof["eligible"]
    assert np.array_equal(target, image)
    assert np.isfinite(proof["witnesses"][0]["corner_max_distance"])


def test_confirmed_frame_does_not_approve_a_different_new_wire(tmp_path):
    _, path, _, policy, request = fixture(tmp_path)
    wire = {
        "id": "wire",
        "kind": "path",
        "points": [[25, 30], [55, 30]],
        "closed": False,
        "stroke_width": 1,
    }
    report = geometry_fidelity(
        path, {**request, "items": [*request["items"], wire], "frame_completion": policy}
    )
    assert not report["geometry_supported"]
    assert report["unexplained_pixels"] > 0


def test_final_native_residual_uses_same_confirmed_target_and_still_catches_other_wires(tmp_path):
    from cader_mcp.source_residual import compare

    _, path, source, policy, _ = fixture(tmp_path)
    entity = {
        "object_id": 1,
        "type": "AcDbPolyline",
        "coordinates": [200, 800, 600, 800, 600, 500, 200, 500],
        "coordinate_dimension": 2,
        "normal": [0, 0, 1],
        "elevation": 0,
        "constant_width": 10,
        "closed": True,
    }
    unrelated = {**entity, "object_id": 2, "coordinates": [50, 150, 950, 150], "closed": False}
    native = {
        "source": source,
        "entities": [entity, unrelated],
        "snapshot_sha256": "b" * 64,
        "document": {"instance_id": "fixture", "document_id": "fixture"},
        "verified_text_entity_ids": [],
    }
    raw = compare(path, native)
    assert not raw["geometry_residual_clear"]
    complete = compare(path, {**native, "frame_completion": policy})
    assert complete["geometry_residual_clear"], complete
    assert complete["frame_completion"]["eligible"]
    assert complete["quality_accepted"] is False
    native["entities"].append({**unrelated, "object_id": 3, "coordinates": [200, 300, 700, 300]})
    assert not compare(path, {**native, "frame_completion": policy})["geometry_residual_clear"]
