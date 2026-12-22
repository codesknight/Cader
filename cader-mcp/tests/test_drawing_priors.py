import hashlib
from types import SimpleNamespace

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")
pytest.importorskip("skimage")

from cader_mcp import drawing_priors as priors  # noqa: E402
from cader_mcp.source_geometry_fidelity import geometry_fidelity  # noqa: E402
from cader_mcp.source_label_locations import inspect_payload  # noqa: E402


@pytest.fixture
def model(tmp_path, monkeypatch):
    monkeypatch.setattr(priors, "ASSET", tmp_path / "priors")
    return {
        "version": 1,
        "lines": [100] * priors.BINS,
        "templates": [
            {
                "category": "contact",
                "edges": [[[-500, -500], [500, -500]], [[500, -500], [500, 500]]],
            }
        ],
    }


def test_missing_or_malformed_asset_is_ignored(model):
    import json

    assert priors.load_prior() is None
    for bad in [b"not json", b"wrong\n{}"]:
        priors.ASSET.write_bytes(bad)
        assert priors.load_prior() is None
    for bad in [
        dict(model, lines=[0]),
        dict(model, version=True),
        dict(model, templates=[]),
        dict(
            model,
            templates=[dict(category="ground", edges=[[[0, 0], [0, 0]], [[0, 0], [200, 200]]])],
        ),
        dict(model, command="inject"),
        dict(model, templates=[{"category": "arbitrary", "edges": []}]),
    ]:
        body = json.dumps(bad).encode()
        priors.ASSET.write_bytes(hashlib.sha256(body).hexdigest().encode() + b"\n" + body)
        assert priors.load_prior() is None


def test_shape_crossing_crop_edge_or_ambiguous_or_blank_abstains(model):
    ink = np.zeros((100, 100), np.uint8)
    matcher = priors.Matcher(model)
    assert matcher.match(ink, (0, 0)) is None
    cv2.line(ink, (10, 70), (70, 70), 1)
    cv2.line(ink, (70, 70), (70, 10), 1)
    assert matcher.match(ink[:, 10:], (0, 0)) is None
    model["templates"].append(dict(model["templates"][0], category="connector"))
    assert priors.Matcher(model).match(ink, (0, 0)) is None


def test_observation_only_uses_asset_not_acceptance(tmp_path, model, monkeypatch):
    image = np.full((120, 120), 255, np.uint8)
    cv2.line(image, (20, 80), (80, 80), 0)
    cv2.line(image, (80, 80), (80, 20), 0)
    path = tmp_path / "input.png"
    path.write_bytes(cv2.imencode(".png", image)[1].tobytes())
    request = {
        "source": {
            "width": 120,
            "height": 120,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        },
        "bounds": [10, 10, 100, 100],
        "items": [],
        "observations_only": True,
    }
    assert "symbol_hypothesis" not in geometry_fidelity(path, request)
    monkeypatch.setattr(priors, "load_prior", lambda: (model, "b" * 64))
    observation = geometry_fidelity(path, request)
    hypothesis = observation["symbol_hypothesis"]
    assert hypothesis["bounds"] == [20, 20, 81, 81] and len(hypothesis["shapes"]) == 2
    assert hypothesis["not_source_approval"] and not observation["geometry_supported"]
    del request["observations_only"]
    assert "symbol_hypothesis" not in geometry_fidelity(path, request)


def test_extra_ocr_retains_original_and_does_not_claim_ink(tmp_path, model, monkeypatch):
    image = np.full((100, 100), 255, np.uint8)
    image[40, 10:90] = 0
    image[32:37, 32:38] = 0
    image[33:36, 33:37] = 255
    image[37, 32] = 0
    path = tmp_path / "source.png"
    path.write_bytes(cv2.imencode(".png", image)[1].tobytes())
    calls = []

    def engine(pixels):
        calls.append(pixels.copy())
        return SimpleNamespace(
            txts=["Q1" if len(calls) == 3 else "X1"],
            scores=[0.94],
            boxes=[[[10, 15], [40, 15], [40, 35], [10, 35]]],
        )

    payload = {
        "source_path": str(path),
        "source_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "crop": [10, 10, 80, 80],
    }
    original = inspect_payload(payload, engine)
    assert len(calls) == 2
    calls.clear()
    monkeypatch.setattr(priors, "load_prior", lambda: (model, "b" * 64))
    richer = inspect_payload(payload, engine)
    extra = richer.pop("separated_ocr")
    assert richer == original
    assert extra["removed_pixels"] == 80
    assert extra["alternatives"][0]["bounds"] == [20, 25, 50, 45]
    assert extra["not_source_approval"]
    assert calls[2][30, 30, 0] == 255 and calls[0][30, 30, 0] == 0
    assert hashlib.sha256(path.read_bytes()).hexdigest() == payload["source_sha256"]


def test_localization_trims_leads_but_preserves_original_pixels():
    ink = np.zeros((70, 70), np.uint8)
    ink[30, 0:56] = 1
    cv2.rectangle(ink, (15, 15), (55, 55), 1)
    original = ink.copy()
    assert priors.interior_box(ink) == (15, 15, 41, 41)
    assert np.array_equal(ink, original)


def test_chord_ring_compression_requires_whole_circle():
    ink = np.zeros((70, 70), np.uint8)
    cv2.circle(ink, (35, 35), 20, 1)
    angle = np.arange(36) * np.pi / 18
    points = np.stack([np.cos(angle), np.sin(angle)], axis=1) * 20 + 35
    edges = np.stack([points, np.roll(points, 1, axis=0)], axis=1)
    shapes = priors.primitives(ink, edges, [4, 10])
    assert len(shapes) == 1 and shapes[0]["kind"] == "circle"
    assert shapes[0]["center"] == [39, 45] and shapes[0]["radius"] == 20
    assert priors.primitives(ink, edges[:-1], [4, 10]) == []
    edges[0] = edges[1]
    assert priors.primitives(ink, edges, [4, 10]) == []


def test_v2_connected_repeats_are_bounded_and_locally_verified(model):
    import json

    angle = np.arange(36) * np.pi / 18
    points = np.rint(np.stack([np.cos(angle), np.sin(angle)], axis=1) * 500).astype(int)
    edges = np.stack([points, np.roll(points, 1, axis=0)], axis=1).tolist()
    edges.extend([[[-354, -354], [354, 354]], [[-354, 354], [354, -354]]])
    model.update(version=2, templates=[dict(category="indicator", basis="registered", edges=edges)])
    raw = json.dumps(model).encode()
    priors.ASSET.with_name("v2.json").write_bytes(
        hashlib.sha256(raw).hexdigest().encode() + b"\n" + raw
    )
    matcher = priors.Matcher(priors.load_prior()[0])
    ink = np.zeros((112, 300), np.uint8)
    for x in (55, 155, 255):
        cv2.circle(ink, (x, 55), 30, 1)
        cv2.line(ink, (x - 21, 34), (x + 21, 76), 1)
        cv2.line(ink, (x - 21, 76), (x + 21, 34), 1)
        cv2.line(ink, (x, 0), (x, 25), 1)
        cv2.line(ink, (x, 85), (x, 111), 1)
    original = ink.copy()
    result = matcher.match(ink, (10, 20))
    assert np.array_equal(ink, original)
    assert result["not_source_approval"] and result["category"] == "indicator"
    assert len(result["copies"]) == 2 and result["basis"] == "registered"
    assert len(result["lead_shapes"]) == 6
    assert sorted(p["shapes"][0]["center"] for p in [result, *result["copies"]]) == [
        [65, 75],
        [165, 75],
        [265, 75],
    ]
    ink[45:66, 245:266] = 0
    assert len(matcher.match(ink, (0, 0))["copies"]) == 1
    assert matcher.match(np.zeros((200, 481)), (0, 0)) is None


def test_vector_only_requires_context_and_unambiguous_category(model):
    from cader_mcp.symbol_search import has_context

    model.update(version=2)
    template = model["templates"][0]
    template["basis"] = "vector"
    ink = np.zeros((90, 90), np.uint8)
    cv2.line(ink, (10, 70), (70, 70), 1)
    cv2.line(ink, (70, 70), (70, 10), 1)
    assert not has_context(ink, (10, 10, 71, 71), [])
    assert priors.Matcher(model).match(ink, (0, 0)) is None
    ink[70, :10] = 1
    assert has_context(ink, (10, 10, 71, 71), [])
    model["templates"].append(dict(template, category="connector"))
    assert priors.Matcher(model).match(ink, (0, 0)) is None
    template["basis"] = "wrong"
    with pytest.raises(ValueError):
        priors.checked_model(model)


def test_extra_ocr_skips_isolated_line_distant_from_glyph(model):
    from cader_mcp.source_label_locations import separated_readings

    patch = np.full((96, 96, 3), 255, np.uint8)
    patch[7, :] = 0
    cv2.rectangle(patch, (20, 50), (27, 60), (0, 0, 0), 1)

    def unexpected(_):
        pytest.fail("third OCR should be skipped")

    assert separated_readings(patch, unexpected, [0, 0, 96, 96], [], (model, "a" * 64)) is None


def test_leave_project_out_downgrades_evidence_and_removes_unique_prototypes():
    from cader_mcp.symbol_transfer import held_out

    origins = [{"families": [1, 2], "registered": [1]}, {"families": [1], "registered": [1]}]
    result = held_out([{"category": "ground"}, {"category": "fuse"}], origins, 1)
    assert result == [{"category": "ground", "basis": "vector"}]
