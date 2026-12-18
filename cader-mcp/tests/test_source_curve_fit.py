import copy
import hashlib
import math

import pytest

from cader_mcp.source_curve_fit import curve_candidate, fit_paths

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")


def fixture(tmp_path):
    image = np.full((120, 120), 255, np.uint8)
    cv2.circle(image, (60, 60), 28, 0, 1, cv2.LINE_AA)
    path = tmp_path / "circle-source.png"
    cv2.imwrite(str(path), image)
    points = [
        [60 + 28 * math.cos(i * math.pi / 6), 60 + 28 * math.sin(i * math.pi / 6)]
        for i in range(12)
    ]
    item = {
        "id": "known-source-path",
        "kind": "path",
        "points": points,
        "closed": True,
        "stroke_width": 1,
    }
    request = {
        "source": {
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "width": 120,
            "height": 120,
        },
        "items": [item],
    }
    return path, request


def test_curved_proposal_preserves_original_vertices_and_input(tmp_path):
    path, request = fixture(tmp_path)
    prior = copy.deepcopy(request)
    result = fit_paths(path, request)
    assert request == prior
    assert result["quality_accepted"] is False
    assert result["semantics"] == "not_verified"
    proposal = result["proposals"][0]
    points = proposal["path"]["points"]
    assert 12 < len(points) <= 256
    assert all(point in points for point in prior["items"][0]["points"])
    assert proposal["source_support"]["source_supported"]
    assert proposal["source_support"]["unexplained_pixels"] == 0


def test_no_source_curve_produces_no_authorized_edit(tmp_path):
    path, request = fixture(tmp_path)
    cv2.imwrite(str(path), np.full((120, 120), 255, np.uint8))
    request["source"]["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    result = fit_paths(path, request)
    assert result["proposals"] == []
    assert result["unavailable"][0]["reason"] == "NO_BOUNDED_CANDIDATE"
    assert not result["quality_accepted"]


def test_source_hash_change_rejects_before_fitting(tmp_path):
    path, request = fixture(tmp_path)
    request["source"]["sha256"] = "f" * 64
    with pytest.raises(ValueError, match="REFERENCE_CHANGED"):
        fit_paths(path, request)


@pytest.mark.parametrize("coincident", [False, True])
def test_valid_two_point_path_is_unavailable_not_a_worker_failure(tmp_path, coincident):
    path, request = fixture(tmp_path)
    item = request["items"][0]
    item["closed"] = False
    item["points"] = [[60, 32], [60, 32] if coincident else [62, 32]]
    before = path.read_bytes()
    result = fit_paths(path, request)
    assert result["proposals"] == []
    assert result["unavailable"] == [{"id": item["id"], "reason": "INSUFFICIENT_CURVE_VERTICES"}]
    assert result["quality_accepted"] is False
    assert path.read_bytes() == before


@pytest.mark.parametrize("kind", ["outside", "point_limit", "nonfinite", "wide", "text", "single"])
def test_invalid_curve_inputs_are_bounded(tmp_path, kind):
    path, request = fixture(tmp_path)
    item = request["items"][0]
    if kind == "outside":
        item["points"][0] = [-1, 10]
    if kind == "point_limit":
        item["points"] *= 30
    if kind == "nonfinite":
        item["points"][0] = [math.nan, 10]
    if kind == "wide":
        item["stroke_width"] = 1000
    if kind == "text":
        item["kind"] = "text"
    if kind == "single":
        item["points"] = [[60, 32]]
    with pytest.raises(ValueError, match="SOURCE_CURVE_PATH_INVALID"):
        fit_paths(path, request)


def test_straight_endpoints_and_order_are_retained():
    item = {"points": [[0, 0], [5, 0], [10, 0]], "closed": False}
    candidate, curved = curve_candidate(item, [])
    assert candidate == item
    assert curved == 0


@pytest.mark.parametrize("branch,repeat_close", [(False, False), (False, True), (True, False)])
def test_connected_source_strokes_offer_measured_width_without_losing_ordered_anchors(
    tmp_path, branch, repeat_close
):
    image = np.full((120, 120), 255, np.uint8)
    points = [[20, 20], [80, 20], [80, 80], [20, 80]]
    if branch:
        points = [[20, 40], [50, 40], [50, 80], [50, 40], [80, 40]]
    if repeat_close:
        points = points + points[:1]
    cv2.polylines(image, [np.asarray(points)], not branch, 0, 1)
    path, request = fixture(tmp_path)
    cv2.imwrite(str(path), image)
    request["source"]["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    request["items"][0].update(points=points, closed=not branch, stroke_width=3)
    prior = copy.deepcopy(request)
    result = fit_paths(path, request)
    assert request == prior
    p = result["proposals"][0]
    assert p["fit_method"] == "source-connected-stroke/1"
    assert 0.5 <= p["path"]["stroke_width"] <= 1.1
    assert p["path"]["closed"] is not branch
    # Check multiplicity and order, not just unordered vertex membership.
    cursor = iter(p["path"]["points"])
    assert all(any(q == point for q in cursor) for point in points)
    assert p["source_support"]["source_supported"]
    assert p["source_support"]["unexplained_pixels"] == 0
    assert not result["quality_accepted"]


def test_connected_stroke_candidate_refuses_to_bridge_source_whitespace(tmp_path):
    image = np.full((120, 120), 255, np.uint8)
    cv2.line(image, (20, 20), (80, 20), 0, 1)
    cv2.line(image, (20, 80), (80, 80), 0, 1)
    path, request = fixture(tmp_path)
    cv2.imwrite(str(path), image)
    request["source"]["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    request["items"][0].update(points=[[20, 20], [80, 20], [80, 80]], closed=False, stroke_width=3)
    result = fit_paths(path, request)
    assert not result["proposals"]
    assert result["unavailable"][0]["reason"] == "NO_BOUNDED_CANDIDATE"


def test_correct_straight_frame_is_not_replaced_to_manufacture_progress(tmp_path):
    image = np.full((120, 120), 255, np.uint8)
    points = [[20, 20], [80, 20], [80, 80], [20, 80]]
    cv2.polylines(image, [np.asarray(points)], True, 0, 1)
    path, request = fixture(tmp_path)
    cv2.imwrite(str(path), image)
    request["source"]["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    request["items"][0].update(points=points, closed=True, stroke_width=1)
    assert not fit_paths(path, request)["proposals"]


@pytest.mark.parametrize("vertical", [False, True])
@pytest.mark.parametrize("gap", [False, True])
def test_thin_straight_ink_can_remove_a_small_old_kink_but_never_bridge_gap(
    tmp_path, vertical, gap
):
    from cader_mcp.source_curve_fit import straight_stroke_candidate

    image = np.full((48, 64), 255, np.uint8)
    points = [[18, 17], [20, 18], [29, 18], [30, 17]]
    cv2.line(image, (18, 17), (30, 17), 0, 1)
    if gap:
        image[17, 24] = 255
    if vertical:
        image = image.T.copy()
        points = [[y, x] for x, y in points]
    item = {
        "id": "thin-source",
        "kind": "path",
        "points": points,
        "closed": False,
        "stroke_width": 1,
    }
    prior = copy.deepcopy(item)
    result = straight_stroke_candidate(item, image, 0, 0)
    assert item == prior
    if gap:
        assert result is None
    else:
        assert result["points"] == [points[0], points[-1]]
        path = tmp_path / "thin.png"
        cv2.imwrite(str(path), image)
        report = fit_paths(
            path,
            {
                "source": {
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                    "width": image.shape[1],
                    "height": image.shape[0],
                },
                "items": [item],
            },
        )
        assert report["proposals"][0]["fit_method"] == "source-ink-chord/1"
        assert report["proposals"][0]["source_support"]["unexplained_pixels"] == 0
        assert report["quality_accepted"] is False


@pytest.mark.parametrize("fault", ["branch", "backtrack", "closed", "unchanged"])
def test_source_chord_does_not_erase_branch_loop_or_rebuild_correct_geometry(fault):
    from cader_mcp.source_curve_fit import straight_stroke_candidate

    image = np.zeros((40, 60), np.uint8)
    item = {"points": [[10, 20], [20, 21], [30, 20]], "closed": False, "stroke_width": 1}
    if fault == "branch":
        item["points"][1] = [20, 25]
    if fault == "backtrack":
        item["points"] = [[10, 20], [25, 20], [20, 20], [30, 20]]
    if fault == "closed":
        item["closed"] = True
    if fault == "unchanged":
        image[:] = 255
        image[20, 10:31] = 0
        item["points"][1] = [20, 20]
    assert straight_stroke_candidate(item, image, 0, 0) is None


def test_two_point_source_stroke_can_correct_measured_width_without_rebuilding_correct_line(
    tmp_path,
):
    image = np.full((40, 60), 255, np.uint8)
    cv2.line(image, (12, 18), (32, 18), 0, 1)
    path = tmp_path / "width.png"
    cv2.imwrite(str(path), image)
    item = {
        "id": "width-only",
        "kind": "path",
        "points": [[12, 18], [32, 18]],
        "closed": False,
        "stroke_width": 3,
    }
    request = {
        "source": {
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "width": 60,
            "height": 40,
        },
        "items": [item],
    }
    proposal = fit_paths(path, request)["proposals"][0]
    assert proposal["fit_method"] == "source-ink-chord/1"
    assert proposal["path"]["points"] == item["points"]
    assert 0.5 <= proposal["path"]["stroke_width"] <= 1.1
    item["stroke_width"] = 1
    assert fit_paths(path, request)["proposals"] == []
