"""Synthetic rules, mock OCR and isolated catalog entries only."""

import gzip
import hashlib
import importlib
import json

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")
pytest.importorskip("ezdxf")
expand = importlib.import_module("cader_mcp.small_expand")
align = importlib.import_module("cader_mcp.small_expand_align")
probe = importlib.import_module("cader_mcp.small_expand_probe")


def test_only_line_primitives_count():
    records = [
        dict(type="LINE", start=[0, 1, 2], end=[1, 3, 5]),
        dict(type="LWPOLYLINE", points=[[3, 1], [9, 1], [9, 2]]),
        dict(type="TEXT"),
    ]
    counts = dict(LINE=1, LWPOLYLINE=1, TEXT=1)
    lines = align.segments(records, counts)
    assert lines.tolist() == [[[0, 1], [1, 3]], [[3, 1], [9, 1]], [[9, 1], [9, 2]]]
    with pytest.raises(ValueError, match="inventory"):
        align.segments(records, dict(counts, TEXT=0))


def design():
    rng = np.random.default_rng(9)
    offsets = rng.choice(np.arange(9, 470, 7), size=58, replace=False)
    strokes = []
    ink = np.zeros((1250, 1180), np.uint8)
    for u in offsets:
        strokes.extend([[[u, 0], [u, 475]], [[0, u], [475, u]]])
    lines = np.array(strokes)
    for a, b in lines * [2, -2] + [94, 1070]:
        cv2.line(ink, tuple(a), tuple(b), 1)
    return lines, ink


def test_axis_votes_can_ignore_extra_frame_marks():
    lines, ink = design()
    ink[1, 1] = 1
    ink[1190, 1120] = 1
    result = align.calibrate(lines, ink)
    assert np.allclose(result["transform"], [2, 94, 1070], atol=1)
    assert result["probes"] >= 210
    assert result["support"] >= 0.9 and result["support"] - result["control"] >= 0.12


def test_floor_on_disjoint_segments_and_controls():
    lines, ink = design()
    assert align.calibrate(lines, np.ones_like(ink)) is None
    assert align.calibrate(lines, np.zeros_like(ink)) is None
    repeated = np.concatenate((lines[:24], lines[:24, ::-1]))
    assert align.calibrate(np.tile(repeated, (2, 1, 1)), ink) is None
    assert align.calibrate(lines[:10], ink) is None


def catalog(tmp_path):
    key = "b" * 64
    entry = dict(id=key, eligible=True, split="train", scope="model", handle="1F")
    source = dict(png_sha256="P", dxf_sha256=key)
    item = dict(id=key, png_sha256="P", read_only=False, split="train", exclusions=[], family="f")
    path = tmp_path / "sheets" / (key + ".jsonl.gz")
    path.parent.mkdir()
    path.write_bytes(gzip.compress(json.dumps(entry).encode()))
    meta = dict(
        id=key, ok=True, split="train", sha256=hashlib.sha256(path.read_bytes()).hexdigest()
    )
    return source, item, meta, path


@pytest.mark.parametrize(
    "change",
    [
        dict(split="project_holdout"),
        dict(split="holdout"),
        dict(read_only=True),
        dict(exclusions=["stem"]),
        dict(png_sha256="other"),
        dict(family=None),
    ],
)
def test_reject_leakage_or_invalid_source(change, tmp_path):
    source, item, meta, _ = catalog(tmp_path)
    with pytest.raises(ValueError, match="training source"):
        expand.validate(source, {**item, **change}, meta, tmp_path)


def test_catalog_hash_and_training_entry(tmp_path):
    source, item, meta, path = catalog(tmp_path)
    result = expand.validate(source, item, meta, tmp_path)
    assert list(result) == ["1F"]
    path.write_bytes(gzip.compress(json.dumps(dict(result["1F"], split="holdout")).encode()))
    with pytest.raises(ValueError, match="training source"):
        expand.validate(source, item, meta, tmp_path)
    meta["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="native label"):
        expand.validate(source, item, meta, tmp_path)


def test_failures_do_not_produce_weak_pairs(tmp_path):
    assert expand.sample(None, None, None, {}, None, tmp_path)["failed_alignment"]
    assert expand.sample(
        None, None, dict(id="a", family="z"), {}, dict(transform=[1, 0, 0]), tmp_path
    )["no_usable_height"]
    assert not list(tmp_path.iterdir())


def test_proposal_is_bound_before_using_recognition():
    row = dict(box=[0, 0, 30, 10], detector=0.87, hits=2, rotation=0)
    result = dict(row, binary=["X1", 0.94], rotation=90)
    cache = probe._cache([row], [result])
    assert cache[(tuple(row["box"]), 0)]["rotation"] == 90
    assert (tuple(row["box"]), 90) not in cache
    for patch in (dict(box=[0, 0, 31, 10]), dict(hits=1), dict(detector=0.9)):
        with pytest.raises(ValueError):
            probe._cache([row], [dict(result, **patch)])


def test_measure_limits_image_windows_before_reference():
    ref = dict(
        transform=[1, 0, 20], labels=[dict(height=11, rotation=0, anchor=[12, 10], value="A")]
    )
    row = dict(box=[10, 2, 23, 15], rotation=0, binary=["B", 0.99])
    correct = dict(row, binary=["A", 0.99])
    packet = dict(
        budget=1,
        expanded=2,
        uncached=1,
        before=[row, row],
        after=[row, row],
        previous=[row],
        current=[correct],
    )
    result = probe.measure(ref, packet)
    assert result["before"] == result["after"] == result["before_expanded"] == 1
    assert result["improved"] == 1 and result["current_exact"] == 1
    with pytest.raises(ValueError, match="budget"):
        probe.measure(ref, dict(packet, budget=2))
