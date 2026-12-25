"""Only isolated trials may consume corroborated, shallow-angle observations."""

import hashlib
import importlib
import json

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
ip = importlib.import_module("cader_mcp.inclined_proof")
freeze = importlib.import_module("cader_mcp.frozen_render")
guard = importlib.import_module("cader_mcp.small_guard")
sheet = importlib.import_module("cader_mcp.sheet_text")
plate = importlib.import_module("cader_mcp.inclined_plate")


def example():
    label = dict(
        type="TEXT",
        layer="LABELS",
        value="试验：",
        rotation=358.75,
        at=[11.25, -23.5],
        height=12.5,
        factor=0.75,
    )
    return dict(
        label=label,
        window=0,
        box=[10, 10, 42, 26],
        deskew=1.25,
        witness="inclined",
        contact=False,
        corroborated_by=0,
    )


@pytest.mark.parametrize(
    "change",
    [
        {"style": "CADER"},
        {"value": "试验1"},
        {"value": "试验；"},
        {"value": "试验\\P"},
        {"value": "试"},
        {"value": "试验%<x>"},
        {"type": "MTEXT"},
        {"align": "MIDDLE"},
        {"height": True},
        {"height": float("nan")},
        {"factor": 0.28},
        {"at": [16, -25]},
        {"at": [11, -19]},
        {"rotation": 0},
        {"rotation": 1.25},
        {"layer": "LINES"},
    ],
)
def test_literal_horizontal_insertion_and_bounded_face(change):
    e = example()
    ip.validate_edit(e)
    with pytest.raises(ValueError):
        ip.validate_edit(dict(e, label=dict(e["label"], **change)))


@pytest.mark.parametrize(
    "change",
    [
        {"window": True},
        {"index": False},
        {"index": -1},
        {"corroborated_by": 160},
        {"deskew": 1.5},
        {"contact": True},
        {"witness": "spaced"},
        {"arbitration": {}},
        {"box": [10, 10, 42, 14]},
        {"box": [10, 10, 42, 26.0]},
    ],
)
def test_edit_is_specific_to_one_tilt(change):
    with pytest.raises(ValueError):
        ip.validate_edit(dict(example(), **change))


def sources(monkeypatch):
    # Two non-overlapping, identical crops with nontrivial ink in all thirds.
    gray = np.full((48, 116), 255, np.uint8)
    gray[10:26, 10:42] = np.random.default_rng(7).integers(0, 256, (16, 32), dtype=np.uint8)
    gray[10:26, 70:102] = gray[10:26, 10:42]
    word = example()["label"]["value"]
    records = {}
    base = []
    for i, x in enumerate((10, 70)):
        box = [x, 10, x + 32, 26]
        pos = dict(
            box=box,
            frame=box,
            interval=[0, 0, 32, 16],
            deskew=1.25,
            kind="paragraph",
            review_only=True,
        )
        base.append(pos)
        row = dict(
            pos, grayscale=[word, 0.996], binary=[word, 0.991] if i == 0 else ["实验：", 0.81]
        )
        check = dict(
            value=word if i == 0 else "",
            crop_sha256=ip.crop_digest(ip.crop(gray, row)),
            receipt_sha256=str(i + 1) * 64,
        )
        records[i] = dict(window=i, row=row, independent=check)
    monkeypatch.setattr(ip, "propose", lambda gray, limit: base[:limit])
    monkeypatch.setattr(
        ip, "_gray_votes", lambda gray, cells: [[(word, 0.99), (word, 0.97)] for _ in cells]
    )
    return gray, records


def test_disjoint_local_peer_needs_a_real_positive_anchor(monkeypatch):
    gray, data = sources(monkeypatch)
    assert ip._corroborate(gray, data) == {0: 0, 1: 0}
    data[0]["independent"]["value"] = ""
    with pytest.raises(ValueError, match="independent"):
        ip._corroborate(gray, data)


def test_local_reread_and_shape_can_independently_veto(monkeypatch):
    gray, data = sources(monkeypatch)
    gray[10:26, 92:102] = 255
    data[1]["independent"]["crop_sha256"] = ip.crop_digest(ip.crop(gray, data[1]["row"]))
    assert ip._corroborate(gray, data) == {0: 0}
    gray, data = sources(monkeypatch)
    monkeypatch.setattr(ip, "_gray_votes", lambda *a: [(), ()])
    assert ip._corroborate(gray, data) == {}
    assert not ip._separate([1, 2, 40, 19], [42, 3, 81, 19])


@pytest.mark.parametrize(
    "reason", ["conflict", "crop", "illegal", "confidence", "receipt", "reused", "index"]
)
def test_conflicting_or_stale_evidence_is_rejected(monkeypatch, reason):
    gray, data = sources(monkeypatch)
    check = data[1]["independent"]
    if reason == "conflict":
        check["value"] = "维修"
    if reason == "crop":
        gray[10:20, 70:80] = 0
    if reason == "illegal":
        data[1]["row"]["deskew"] = 2.5
    if reason == "confidence":
        data[1]["row"]["binary"][1] = 0.95
    if reason == "receipt":
        check["receipt_sha256"] = "a"
    if reason == "reused":
        check["receipt_sha256"] = data[0]["independent"]["receipt_sha256"]
    if reason == "index":
        data[1]["window"] = True
    with pytest.raises(ValueError):
        ip._corroborate(gray, data)


def test_no_implicit_switch_to_a_writable_route(tmp_path, monkeypatch):
    monkeypatch.setattr(guard, "load_sheet", lambda *a: None)
    (tmp_path / "x.receipt.json").write_text(json.dumps(dict(engine=ip.ENGINE)))
    (tmp_path / "x.json").write_text("{}")
    with pytest.raises(ValueError, match="unverified reconstruction"):
        guard.verify(tmp_path, tmp_path, tmp_path, tmp_path, dict(id="x"))
    plan = dict(entities=[], label_targets=[])
    base = (np.zeros((60, 120), np.uint8), None, plan, {})
    edit = dict(example(), index=0)
    for flags, err in [
        ({}, "unmarked"),
        (dict(inclined_proof=True), "unowned"),
        (dict(spaced_proof=True, inclined_proof=True), "mixed"),
    ]:
        with pytest.raises(ValueError, match=err):
            freeze.pin(plan, base, plan, [edit], **flags)


def test_frozen_packet_cannot_relabel_a_confirmed_window(tmp_path, monkeypatch):
    gray, data = sources(monkeypatch)
    monkeypatch.setattr(ip, "load_gray", lambda *a: gray)
    item = dict(id="x")
    packet = tmp_path / "packet"
    packet.write_text(
        json.dumps(
            dict(
                schema=ip.ENGINE,
                source=item,
                model=ip.PINNED,
                observations=list(data.values()),
                delivery=False,
                review_only=True,
            )
        )
    )
    sha = hashlib.sha256(packet.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="unconfirmed inclined"):
        ip._bind(None, None, packet, sha, item, {0: dict(example()["label"], value="试用：")})
    packet.write_bytes(packet.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="changed inclined"):
        ip._bind(None, None, packet, sha, item, {0: example()["label"]})


@pytest.mark.parametrize("dtype", [np.uint8, bool])
def test_fractional_tilt_uses_left_baseline_and_clips_safely(dtype):
    canvas = np.zeros((50, 120), dtype)
    pixels = np.ones((1, 81), bool)
    sheet._inclined_preview(canvas, pixels, [10, -20], 357.5)
    y, x = np.nonzero(canvas)
    assert canvas[20, 10] and x.max() >= 89 and y.max() == 23 and y.min() == 20
    sheet._inclined_preview(canvas, pixels, [-70, -2], 1.25)
    assert canvas[:4, :12].any()
    old = canvas.copy()
    sheet._inclined_preview(canvas, pixels, [-170, -12], 1.25)
    assert np.array_equal(canvas, old)


def placed():
    edit = dict(example(), box=[800, 500, 832, 516], index=0)
    edit["label"]["at"] = [801.25, -513.5]
    return edit


@pytest.mark.parametrize(
    "change",
    [
        {"dpi": 300},
        {"points": (1190, 842)},
        {"window": (0, 1, 0)},
        {"window": (False, 0, 0)},
        {"size": (6000, 4200)},
    ],
)
def test_do_not_transfer_device_phase_to_an_unmeasured_plot(change):
    args = dict(size=(5940, 4200), dpi=600, window=(0, 0, 0), points=(1191, 842))
    with pytest.raises(ValueError):
        plate.specimens(placed(), **{**args, **change})


def test_specimen_grid_preserves_angle_and_content_and_repeats_controls():
    edit = placed()
    cells = plate._layout(edit, (5940, 4200), (0, 0, 0), 600, (1191, 842))
    assert len(cells) == 1789 and sum(q.control for q in cells) == 25
    assert cells[0].sample == edit["label"] and cells[0].site == (800, 500)
    assert len({q.site for q in cells}) == len(cells)
    for q in cells:
        ip.validate_edit(dict(edit, label=q.label))
        assert q.sample["rotation"] == 358.75 and q.sample["value"] == edit["label"]["value"]
        if q.control:
            assert q.label == edit["label"]


def test_calibrated_candidate_needs_unchanged_controls_and_new_proof(monkeypatch):
    edit = dict(example(), index=0)
    label = edit["label"]
    variant = dict(label, height=12.4)
    rows = []
    ink = np.zeros((180, 220), np.uint8)
    ink[12:24:2, 12:40:2] = 1
    old = ink.copy()
    old[14:20, 12:40] = 0
    trial = ink.copy()
    trial[18, 12:18] = 0
    board = np.zeros_like(ink)
    for j in range(13):
        x, y = 10 + j % 4 * 50, 10 + j // 4 * 40
        control = j != 12
        glyph = label if control else variant
        rows.append(plate._Sample(glyph, dict(glyph, at=[x, -y]), (x, y), control))
        board[y : y + 16, x : x + 32] = (trial if control else ink)[10:26, 10:42]
    monkeypatch.setattr(plate, "_layout", lambda *args: rows)
    a = dict(batch="a")
    b = dict(batch="b", frozen=a)
    first = (ink, old, dict(source="s", label_targets=[], entities=[]), a)
    second = (ink, trial, dict(source="s", label_targets=[edit["box"]], entities=[label]), b)
    actual = plate.compare_window(ink, old, trial, np.zeros_like(ink), edit["box"])
    result = dict(
        print_pass=True,
        delivery=False,
        reprint=[0],
        local=dict(
            before=a, after=b, existing_changes=0, outside=0, rows=[dict(actual, window=0, index=0)]
        ),
    )
    args = (first, second, edit, [q.sample for q in rows], board)
    kwargs = dict(decision=result, reading=["match"], window=(0, 0, 0), dpi=600, points=(1191, 842))
    choice = plate.predict(*args, **kwargs)
    assert choice["eligible"] == 1 and choice["proposal"]["label"] == variant
    assert choice["proposal"]["expected"] == [1, 1]
    assert not choice["delivery"] and choice["reprint_required"]
    for bad in (dict(reading=["uncertain"]), dict(decision=dict(result, print_pass=False))):
        with pytest.raises(ValueError, match="unverified"):
            plate.predict(*args, **{**kwargs, **bad})
    board[10:26, 10:28] = 0
    with pytest.raises(ValueError, match="controls"):
        plate.predict(*args, **kwargs)
