import copy
import hashlib
import math
import re
from pathlib import Path

import pytest

from cader_mcp.source_geometry_support import MAX_PRESERVED_PATH_POINTS, geometry_support

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")


def test_same_port_positions_and_component_counts_cannot_hide_rewiring(tmp_path):
    image = np.full((120, 160), 255, np.uint8)
    image[30:90, 50] = 0
    image[30:90, 90] = 0
    path = tmp_path / "parallel-source.png"
    cv2.imwrite(str(path), image)
    request = {
        "source": {
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "width": 160,
            "height": 120,
        },
        "bounds": [30, 30, 110, 90],
        "items": [
            {
                "id": "upper",
                "kind": "path",
                "points": [[50, 30], [50, 50], [90, 50], [90, 30]],
                "closed": False,
                "stroke_width": 1,
            },
            {
                "id": "lower",
                "kind": "path",
                "points": [[50, 89], [50, 70], [90, 70], [90, 89]],
                "closed": False,
                "stroke_width": 1,
            },
        ],
    }
    report = geometry_support(path, request)
    assert report["ports_match"]
    assert report["source_topology"]["components"] == report["proposal_topology"]["components"] == 2
    assert report["source_topology"]["holes"] == report["proposal_topology"]["holes"] == 0
    assert not report["port_groups_match"]
    assert not report["geometry_supported"]


def fixture(tmp_path):
    image = np.full((120, 160), 255, np.uint8)
    # Independent source pixel fixture: a frame and a disconnected short stroke.
    image[40, 40:101] = 0
    image[80, 40:101] = 0
    image[40:81, 40] = 0
    image[40:81, 100] = 0
    image[50:71, 60] = 0
    path = tmp_path / "source.png"
    cv2.imwrite(str(path), image)
    items = [
        {
            "id": "frame",
            "kind": "path",
            "points": [[40, 40], [100, 40], [100, 80], [40, 80]],
            "closed": True,
            "stroke_width": 1,
        },
        {
            "id": "stroke",
            "kind": "path",
            "points": [[60, 50], [60, 70]],
            "closed": False,
            "stroke_width": 1,
        },
    ]
    return (
        image,
        path,
        {
            "source": {
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "width": 160,
                "height": 120,
            },
            "bounds": [30, 30, 110, 90],
            "items": items,
        },
    )


def test_preserved_outside_width_is_not_a_new_candidate_limit(tmp_path):
    _, path, request = fixture(tmp_path)
    request["outside"] = [
        {
            "id": "legacy-wide",
            "kind": "path",
            "points": [[5, 10], [20, 10]],
            "closed": False,
            "stroke_width": 24.532,
        }
    ]
    report = geometry_support(path, request)
    assert report["geometry_supported"]


def test_new_inside_candidate_still_rejects_excessive_width(tmp_path):
    _, path, request = fixture(tmp_path)
    request["items"][0]["stroke_width"] = 24.532
    with pytest.raises(ValueError, match="SOURCE_GEOMETRY_SUPPORT_TARGET_OUTSIDE"):
        geometry_support(path, request)


def preserved_path(points, *, closed=True):
    return {
        "id": "preserved",
        "kind": "path",
        "points": [
            [
                10 + 2 * math.cos(i * 2 * math.pi / points),
                10 + 2 * math.sin(i * 2 * math.pi / points),
            ]
            for i in range(points)
        ],
        "closed": closed,
        "stroke_width": 1,
    }


def test_preserved_path_contract_matches_the_existing_typescript_index():
    root = Path(__file__).resolve().parents[2]
    text = (root / "packages/dsh-adapter/src/reference-index.ts").read_text(encoding="utf-8")
    match = re.search(r"export const MAX_REFERENCE_PATH_POINTS = (\d+);", text)
    assert match and int(match[1]) == MAX_PRESERVED_PATH_POINTS


@pytest.mark.parametrize("points", [256, 257, 4096])
@pytest.mark.parametrize("closed", [False, True])
def test_preserved_long_path_is_exact_context_not_a_new_proposal(tmp_path, points, closed):
    from cader_mcp.source_geometry_fidelity import geometry_fidelity

    _, path, request = fixture(tmp_path)
    request["outside"] = [preserved_path(points, closed=closed)]
    original = copy.deepcopy(request)
    report = geometry_fidelity(path, request)
    assert report["geometry_supported"]
    assert report["quality_accepted"] is False
    assert request == original


def test_new_model_proposal_still_has_256_point_limit(tmp_path):
    _, path, request = fixture(tmp_path)
    request["items"][0]["points"] = (request["items"][0]["points"] * 65)[:257]
    with pytest.raises(ValueError, match="SOURCE_GEOMETRY_SUPPORT_PATH_INVALID"):
        geometry_support(path, request)


def test_preserved_path_point_and_aggregate_caps_remain_bounded(tmp_path):
    _, path, request = fixture(tmp_path)
    request["outside"] = [preserved_path(4097)]
    with pytest.raises(ValueError, match="SOURCE_GEOMETRY_SUPPORT_PATH_INVALID"):
        geometry_support(path, request)
    request["outside"] = [{**preserved_path(4096), "id": str(i)} for i in range(3)]
    with pytest.raises(ValueError, match="SOURCE_GEOMETRY_SUPPORT_CAPACITY"):
        geometry_support(path, request)


def test_long_exterior_still_cannot_supply_missing_interior_geometry(tmp_path):
    _, path, request = fixture(tmp_path)
    request["outside"] = [
        {
            **preserved_path(300, closed=False),
            "points": [[i * 140 / 299, 50] for i in range(300)],
        }
    ]
    with pytest.raises(ValueError, match="SOURCE_GEOMETRY_EXTERIOR_CONTAINS_INTERIOR"):
        geometry_support(path, request)


def test_local_geometry_support_is_a_proposal_and_keeps_graph_structure(tmp_path):
    _, path, request = fixture(tmp_path)
    prior = copy.deepcopy(request)
    report = geometry_support(path, request)
    assert request == prior
    assert report["geometry_supported"]
    assert report["source_topology"]["components"] == 2
    assert report["source_topology"]["holes"] == 1
    assert report["quality_accepted"] is False
    assert report["semantics"] == "not_verified"


def test_raster_void_locations_keep_single_pixel_hole_and_original_coordinates(tmp_path):
    image, path, request = fixture(tmp_path)
    # An independent source-only 3x3 ring adds one enclosed white pixel.
    image[60:63, 70:73] = 0
    image[61, 71] = 255
    cv2.imwrite(str(path), image)
    request["source"]["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    before = copy.deepcopy(request)
    report = geometry_support(path, request)
    assert request == before
    diagnostic = report["topology_diagnostics"]["raster_voids"]
    assert diagnostic["not_source_approval"] is True
    assert diagnostic["source"]["count"] == report["source_topology"]["holes"] == 2
    assert diagnostic["proposal"]["count"] == report["proposal_topology"]["holes"] == 1
    assert diagnostic["source"]["samples"][0] == {
        "bounds": [71, 61, 72, 62],
        "pixels": 1,
        "raster_seed": [71, 61],
    }
    for row in [diagnostic["source"], diagnostic["proposal"]]:
        assert not row["truncated"]
        for sample in row["samples"]:
            x, y = sample["raster_seed"]
            assert sample["bounds"][0] <= x < sample["bounds"][2]
            assert sample["bounds"][1] <= y < sample["bounds"][3]
    assert "HOLE_COUNT_CHANGED" in report["topology_diagnostics"]["failure_reasons"]
    assert not report["geometry_supported"]


def test_raster_void_samples_are_bounded_without_losing_full_count(tmp_path):
    image, path, request = fixture(tmp_path)
    image[:] = 255
    for i in range(20):
        x, y = 40 + (i % 5) * 8, 40 + (i // 5) * 8
        image[y : y + 3, x : x + 3] = 0
        image[y + 1, x + 1] = 255
    cv2.imwrite(str(path), image)
    request["source"]["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    request["items"] = []
    report = geometry_support(path, request)
    voids = report["topology_diagnostics"]["raster_voids"]
    assert voids["source"]["count"] == report["source_topology"]["holes"] == 20
    assert len(voids["source"]["samples"]) == 16 and voids["source"]["truncated"]
    assert all(s["pixels"] == 1 for s in voids["source"]["samples"])
    assert voids["source"]["samples"] == sorted(
        voids["source"]["samples"], key=lambda s: (s["pixels"], *s["bounds"][:2])
    )
    assert voids["proposal"] == {"count": 0, "samples": [], "truncated": False}
    assert not report["geometry_supported"]


@pytest.mark.parametrize("fault", ["missing", "bridge", "broken_frame", "extra"])
def test_false_local_geometry_cannot_pass_coverage_or_topology(tmp_path, fault):
    _, path, request = fixture(tmp_path)
    if fault == "missing":
        request["items"].pop()
    if fault == "bridge":
        request["items"][1]["points"] = [[60, 40], [60, 70]]
    if fault == "broken_frame":
        request["items"][0]["closed"] = False
    if fault == "extra":
        request["items"].append(
            {
                "id": "extra",
                "kind": "path",
                "points": [[80, 50], [80, 60]],
                "closed": False,
                "stroke_width": 1,
            }
        )
    assert not geometry_support(path, request)["geometry_supported"]


def test_empty_geometry_is_supported_only_by_an_actually_blank_source(tmp_path):
    _, path, request = fixture(tmp_path)
    request["items"] = []
    assert not geometry_support(path, request)["geometry_supported"]
    cv2.imwrite(str(path), np.full((120, 160), 255, np.uint8))
    request["source"]["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    report = geometry_support(path, request)
    assert report["source_blank"] and report["geometry_supported"]
    assert report["quality_accepted"] is False


@pytest.mark.parametrize("bad_port", [False, True])
def test_preserved_boundary_port_must_match_real_source_ink(tmp_path, bad_port):
    image, path, request = fixture(tmp_path)
    image[:] = 255
    image[60, 20:121] = 0
    cv2.imwrite(str(path), image)
    request["source"]["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    request["items"] = [
        {
            "id": "wire",
            "kind": "path",
            "points": [[30, 60], [110, 60]],
            "closed": False,
            "stroke_width": 1,
        }
    ]
    request["outside"] = [
        {"points": [[20, 60], [30, 60]], "closed": False, "stroke_width": 1},
        {"points": [[110, 60], [120, 60]], "closed": False, "stroke_width": 1},
    ]
    request["ports"] = [
        {"side": "left", "coordinate": 72 if bad_port else 60},
        {"side": "right", "coordinate": 60},
    ]
    report = geometry_support(path, request)
    assert report["geometry_supported"] is not bad_port
    assert report["protected_ports_match"] is not bad_port


@pytest.mark.parametrize("fault", ["hash", "scope", "nan", "unknown_port", "outside"])
def test_geometry_support_refuses_invalid_input_before_authority(tmp_path, fault):
    _, path, request = fixture(tmp_path)
    if fault == "hash":
        request["source"]["sha256"] = "f" * 64
    if fault == "scope":
        request["bounds"] = [30, 30, 30, 40]
    if fault == "nan":
        request["items"][0]["points"][0][0] = float("nan")
    if fault == "unknown_port":
        request["ports"] = [{"side": "bad", "coordinate": 20}]
    if fault == "outside":
        request["items"][0]["points"][0] = [0, 0]
    with pytest.raises(ValueError):
        geometry_support(path, request)


def test_exterior_context_cannot_supply_all_missing_proposed_geometry(tmp_path):
    _, path, request = fixture(tmp_path)
    request["outside"] = request["items"]
    request["items"] = []
    with pytest.raises(ValueError, match="EXTERIOR_CONTAINS_INTERIOR"):
        geometry_support(path, request)


@pytest.mark.parametrize("kind", ["missing", "unexplained", "blank"])
def test_coverage_diagnostics_use_original_pixels_and_bound_samples(tmp_path, kind):
    image = np.full((80, 100), 255, np.uint8)
    if kind == "missing":
        image[30, 30:61] = 0
    path = tmp_path / "coverage-source.png"
    cv2.imwrite(str(path), image)
    request = {
        "source": {
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "width": 100,
            "height": 80,
        },
        "bounds": [20, 20, 80, 60],
        "items": [],
    }
    if kind == "unexplained":
        request["items"].append(
            {
                "id": "unsupported",
                "kind": "path",
                "points": [[30, 30], [60, 30]],
                "closed": False,
                "stroke_width": 1,
            }
        )
    report = geometry_support(path, request)
    diagnostic = report["coverage_diagnostics"]
    assert diagnostic["contract"] == "source-geometry-coverage-diagnostics/1"
    assert diagnostic["coordinate_system"] == "original-source-pixels"
    assert diagnostic["tolerance_pixels"] == 1 and diagnostic["sample_limit"] == 16
    assert diagnostic["not_source_approval"]
    for field in ["missing", "unexplained"]:
        row = diagnostic[field]
        if field == kind:
            assert row["count"] == 31
            assert row["samples"] == [[x, 30] for x in range(30, 46)]
            assert row["truncated"] and row["allowed"] == 1
        else:
            assert row == {"count": 0, "allowed": 1, "samples": [], "truncated": False}
    assert report["geometry_supported"] is (kind == "blank")
    assert report["quality_accepted"] is False


def test_per_path_support_does_not_hide_stricter_global_coverage_failure(tmp_path):
    image = np.full((80, 100), 255, np.uint8)
    image[30, 30:61] = 0
    path = tmp_path / "two-tolerances.png"
    cv2.imwrite(str(path), image)
    report = geometry_support(
        path,
        {
            "source": {
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "width": 100,
                "height": 80,
            },
            "bounds": [20, 20, 80, 60],
            "items": [
                {
                    "id": "offset",
                    "kind": "path",
                    "points": [[30, 32], [60, 32]],
                    "closed": False,
                    "stroke_width": 1,
                }
            ],
        },
    )
    assert report["path_checks"][0]["source_supported"]
    assert not report["geometry_supported"]
    assert report["coverage_diagnostics"]["missing"]["samples"][0] == [30, 30]
    assert report["coverage_diagnostics"]["unexplained"]["samples"][0] == [30, 32]


def test_missing_boundary_is_located_even_when_coverage_and_protected_source_match(tmp_path):
    image, path, request = fixture(tmp_path)
    image[60, 30:33] = 0
    cv2.imwrite(str(path), image)
    request["source"]["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    request["ports"] = [{"side": "left", "coordinate": 60}]
    report = geometry_support(path, request)
    assert report["missing_pixels"] <= report["coverage_diagnostics"]["missing"]["allowed"]
    assert report["protected_ports_match"]  # Existing source-observation meaning is retained.
    assert not report["ports_match"] and not report["geometry_supported"]
    d = report["topology_diagnostics"]
    assert d["protected_ports_observed_in_source"]
    assert "MISSING_BOUNDARY_CONTACT" in d["failure_reasons"]
    assert d["missing_source_contacts"] == {
        "count": 1,
        "samples": [{"side": "left", "coordinate": 60, "raster_contact": [30, 60]}],
    }
    assert d["not_source_approval"]
    assert "not CAD entity endpoints" in d["scope"]


def test_unexpected_contact_uses_last_pixel_of_half_open_crop(tmp_path):
    _, path, request = fixture(tmp_path)
    request["items"].append(
        {
            "id": "unexpected",
            "kind": "path",
            "points": [[107, 60], [109, 60]],
            "closed": False,
            "stroke_width": 1,
        }
    )
    report = geometry_support(path, request)
    assert not report["geometry_supported"]
    d = report["topology_diagnostics"]
    assert "UNEXPECTED_BOUNDARY_CONTACT" in d["failure_reasons"]
    assert d["unexpected_proposal_contacts"]["samples"] == [
        {"side": "right", "coordinate": 60, "raster_contact": [109, 60]},
    ]


def test_boundary_diagnostic_samples_are_bounded_without_hiding_counts(tmp_path):
    image, path, request = fixture(tmp_path)
    for y in range(31, 90, 3):
        image[y, 30:33] = 0
    cv2.imwrite(str(path), image)
    request["source"]["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    report = geometry_support(path, request)
    d = report["topology_diagnostics"]["missing_source_contacts"]
    assert d["count"] == 20 and len(d["samples"]) == 16
    assert not report["geometry_supported"]


def test_correct_geometry_has_no_failure_reasons_or_missing_contacts(tmp_path):
    _, path, request = fixture(tmp_path)
    report = geometry_support(path, request)
    assert report["geometry_supported"]
    d = report["topology_diagnostics"]
    assert d["failure_reasons"] == []
    assert d["missing_source_contacts"]["count"] == 0
    assert d["unexpected_proposal_contacts"]["count"] == 0


def test_ambiguous_port_matching_does_not_suggest_a_unique_connection(tmp_path):
    image, path, request = fixture(tmp_path)
    image[50, 30:33] = 0
    image[52, 30:33] = 0
    cv2.imwrite(str(path), image)
    request["source"]["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    request["items"].append(
        {
            "id": "merged-contacts",
            "kind": "path",
            "points": [[30, 51], [32, 51]],
            "closed": False,
            "stroke_width": 3,
        }
    )
    report = geometry_support(path, request)
    d = report["topology_diagnostics"]
    assert not report["geometry_supported"]
    assert "AMBIGUOUS_BOUNDARY_CONTACT" in d["failure_reasons"]
    assert d["ambiguous_contacts"]["count"] > 0
    assert not report["ports_match"]
