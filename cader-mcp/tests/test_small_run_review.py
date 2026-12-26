"""Synthetic vector runs. No file access, CAD or recognition model is necessary."""

import hashlib
import importlib
from dataclasses import replace

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
pytest.importorskip("scipy")
pytest.importorskip("pypdfium2")
run = importlib.import_module("cader_mcp.small_run_review")


def stroke(x, y, width=14, height=12):
    points = np.asarray([(x, y), (x + width, y + height)])
    return run.small_stroke_paths.Stroke((x, y, x + width, y + height), points, (0,))


def sample(ink=False):
    gray = np.full((185, 140), 255, np.uint8)
    paths = {}
    observed, groups = [], []
    windows = []
    for i in range(6):
        y = 10 + i * 28
        start = 38 if i or not ink else 49
        k = i * 4
        paths[k] = stroke(10, y)
        if not i and ink:
            paths[k + 1] = stroke(31, y, 8)
            gray[y : y + 12, 32:35] = 0
            k += 1
        paths[k + 1] = stroke(start, y)
        pair = [
            run._Window("detail", max(0, i - 1) * 2 + j, (x - 2, y - 2, x + 16, y + 14), 0, 3)
            for j, x in enumerate([10, start])
        ]
        if i:
            groups.append(
                dict(
                    parts=[len(observed), len(observed) + 1],
                    box=[8, y - 2, start + 16, y + 14],
                    rotation=0,
                    spaces=[1],
                )
            )
            observed.extend(pair)
        else:
            windows.extend([replace(pair[0], source="primary"), replace(pair[1], source="stroke")])
    return gray, paths, 12, windows, observed, groups


def test_blank_requires_non_intersecting_spacing_witnesses():
    data = sample()
    gray, paths, _, windows, observed, groups = data
    (result,) = run._propose(*data)
    assert result["parts"] == [dict(source="primary", index=0), dict(source="stroke", index=1)]
    assert result["witnesses"] == 5 and result["spaces"] == [1]
    assert result["box"] == [8, 8, 54, 24] and result["review_only"]
    assert "observation" not in result
    assert not run._propose(*data[:-1], groups[:3])
    groups[0]["box"] = result["box"]
    assert not run._propose(*data[:-1], groups[:4])
    gray[11:21, 32] = 0
    assert not run._propose(*data)
    gray[:] = 255
    windows.append(run._Window("group", 3, (28, 9, 34, 24), 90, 2))
    assert not run._propose(*data)


def test_fragment_chain_keeps_order_and_rejects_branching():
    data = sample()
    _, paths, _, windows, _, _ = data
    paths[2] = stroke(66, 10)
    windows.insert(0, run._Window("group", 4, (64, 8, 82, 24), 0, 2))
    (result,) = run._propose(*data)
    assert result["spaces"] == [1, 1]
    assert [p["source"] for p in result["parts"]] == ["primary", "stroke", "group"]
    windows.append(replace(windows[-1], index=3))
    assert not run._propose(*data)


@pytest.mark.parametrize(
    "mode", ["empty", "rotation", "missing_path", "reversed", "different_baseline", "both_single"]
)
def test_abstain_on_ambiguous_geometry(mode):
    data = sample()
    _, paths, _, windows, _, _ = data
    if mode == "empty":
        windows[1] = replace(windows[1], length=0)
    elif mode == "rotation":
        windows[0] = replace(windows[0], rotation=180)
    elif mode == "missing_path":
        paths[2] = paths.pop(1)
    elif mode == "reversed":
        paths[0], paths[1] = paths[1], paths[0]
    elif mode == "different_baseline":
        paths[1] = stroke(38, 13)
    else:
        windows[:] = [replace(w, length=1) for w in windows]
    assert not run._propose(*data)


def test_ink_requires_an_ordered_local_path_and_a_new_read():
    data = sample(True)
    gray, paths, *_ = data
    (result,) = run._propose(*data)
    assert result["spaces"] == [None]
    gray[:, 32] = 0
    assert not run._propose(*data)
    gray[:, 32] = 255
    paths[1] = stroke(31, 10, 90)
    assert not run._propose(*data)
    paths[1] = stroke(31, 10, 8, 3)
    assert not run._propose(*data)
    paths[1] = stroke(31, 10, 8)
    gray[:] = 255
    assert not run._propose(*data)


def packets(monkeypatch):
    gray = np.full((80, 120), 255, np.uint8)
    parent = dict(
        schema="cader.small-text.v1",
        review_only=True,
        model_sha256=run.small_stroke_review.small_review.PINNED,
        source_sha256="a" * 64,
        pixels_sha256="a" * 64,
        boxes="pixel, xyxy, half open",
        page_origin="top-left",
        size=[60, 40],
        rows=[],
        code_rows=[],
        repeat_rows=[],
        review_attempts=3,
    )
    view = dict(
        profiles=[dict(height_254=6, pen_254=2)],
        source_sha256="b" * 64,
        pixels_sha256=hashlib.sha256(gray).hexdigest(),
        size=[120, 80],
        dpi=508,
        review_only=True,
        delivery=False,
    )
    detail = dict(
        schema="cader.vector-review.v1",
        view=view,
        packet_sha256=run.digest(parent),
        checks=[],
        prior_attempts=3,
        additional_attempts=0,
        total_attempts=3,
        review_only=True,
        delivery=False,
    )
    checks = [
        dict(
            box=[2, 3, 22, 21],
            rotation=0,
            original=["12", 0.98],
            isolated=["12", 0.97],
            review_only=True,
        )
    ]
    strokes = dict(
        schema="cader.stroke-review.v1",
        packet_sha256=run.digest(detail),
        view=view,
        boxes=parent["boxes"],
        page_origin=parent["page_origin"],
        prior_attempts=3,
        additional_attempts=1,
        total_attempts=4,
        checks=checks,
        review_only=True,
        delivery=False,
    )
    monkeypatch.setattr(run.small_stroke_paths, "collect", lambda *args: {})
    monkeypatch.setattr(run.small_vector_view, "render", lambda *args, **kwargs: (gray, view))
    return parent, detail, strokes


def test_review_rechecks_every_input_before_recognition(monkeypatch):
    p, q, s = packets(monkeypatch)
    pin = run.digest(s)
    monkeypatch.setattr(run.small_read, "recognize", lambda *args: pytest.fail("unexpected OCR"))
    for limit in (True, 3, 1441):
        with pytest.raises(ValueError):
            run.review(b"", p, q, s, expected_sha256=pin, limit=limit)
    for t in (
        dict(s, delivery=True),
        dict(s, total_attempts=5),
        dict(s, prior_attempts=2),
        dict(s, additional_attempts=True),
    ):
        with pytest.raises(ValueError):
            run.review(b"", p, q, t, expected_sha256=run.digest(t))
    for args in (
        (dict(p, size=[59, 40]), q, s),
        (p, dict(q, review_only=False), s),
        (p, q, dict(s, packet_sha256="0" * 64)),
    ):
        with pytest.raises(ValueError):
            run.review(b"", *args, expected_sha256=pin)
    assert run.review(b"", p, q, s, expected_sha256=pin)["runs"] == []
    monkeypatch.setattr(run.small_vector_view, "render", lambda *args, **kwargs: None)
    with pytest.raises(ValueError, match="different run view"):
        run.review(b"", p, q, s, expected_sha256=pin)


def test_review_exhausted_slots_keep_only_blank_joins(monkeypatch):
    p, q, s = packets(monkeypatch)
    pin = run.digest(s)

    def plans(*args):
        return [dict(box=[x, 4, x + 6, 20], spaces=[None if x else 1]) for x in range(0, 110, 10)]

    monkeypatch.setattr(run, "_propose", plans)
    seen = []

    def recognize(gray, clean, requests):
        seen.append(len(requests))
        return [dict(z, grayscale=["AB", 0.99]) for z in requests]

    monkeypatch.setattr(run.small_read, "recognize", recognize)
    for limit, n in ((4, 0), (5, 1), (1440, 8)):
        result = run.review(b"", p, q, s, expected_sha256=pin, limit=limit)
        assert result["review_only"] and not result["delivery"]
        assert result["total_attempts"] == 4 + n
        assert len(result["runs"]) == 1 + n
        assert sum("observation" in row for row in result["runs"]) == n
        assert (
            run.digest(s) == pin
            and run.digest(q) == s["packet_sha256"]
            and run.digest(p) == q["packet_sha256"]
        )
    assert seen == [1, 8]
    monkeypatch.setattr(
        run.small_read, "recognize", lambda *args: [dict(box=[1, 2, 3, 4], rotation=0)]
    )
    with pytest.raises(ValueError, match="different whole-run geometry"):
        run.review(b"", p, q, s, expected_sha256=pin, limit=5)
