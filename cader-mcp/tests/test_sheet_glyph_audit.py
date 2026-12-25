"""Binary synthetic windows. No private labels, CAD or OCR required."""

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
mod = pytest.importorskip("cader_mcp.sheet_glyph_audit")


def sample():
    target = np.zeros((40, 50), np.uint8)
    target[10:22, 14:17] = 1
    target[10:22, 23:26] = 1
    return target


def run(proof, *, text="11", source=None, kind="TEXT", anchor=(20, -17)):
    if source is None:
        source = sample()
    target = [14, 10, 26, 22]
    row = dict(value=text, type=kind, at=anchor, height=12, factor=1)
    plan = dict(entities=[row], label_targets=[target])
    spec = dict(
        index=0, value=text, target=target, region=[3, 2, 46, 34], at=[20, -17], reference=[20, 17]
    )
    return dict(mod.audit(source, proof, plan, [spec]), windows="same", hashes=dict(source="same"))


def test_translation_keeps_contour_and_stroke_separate_from_position():
    image = sample()
    data = run(np.roll(image, (4, -3), axis=(0, 1)))
    row = data["details"][0]
    assert row["print_parts"][0]["box"] == [11, 14, 14, 26]
    assert row["target_parts"][1]["gap"] == 6
    assert row["target_parts"][1]["pitch"] == 9
    assert "gap" not in row["glyphs"][0]
    for item in row["glyphs"]:
        assert item["center"] == 5 and item["center_y"] == 4 and item["center_x"] == -3
        assert item["contour"] == item["stroke"] == 0
    assert row["metrics"]["exact"] < 1
    assert row["glyphs"][1]["gap"] == row["glyphs"][1]["pitch"] == 0


def test_shape_and_gap_change_despite_matching_cell_center():
    image = sample()
    image[10:22, 17] = image[10:22, 22] = 1
    current = run(image, kind="MTEXT", anchor=[20, -18])
    line = current["details"][0]
    assert line["metrics"]["print_source"] == 0
    assert line["glyphs"][0]["stroke"] == 1
    assert line["glyphs"][1]["center_x"] == -0.5
    assert line["glyphs"][1]["gap"] == -2
    assert line["glyphs"][1]["pitch"] == -1
    score = mod.paired(run(sample()), current)
    assert score["MTEXT"]["moved"] == score["all"]["moved"] == 1
    assert score["digits2"]["glyphs"]["contour"]["regressed"] == 2
    assert score["digits"]["glyphs"]["gap"]["n"] == 1
    assert score["all"]["glyphs"]["gap"]["bias_after"] == -2
    assert score["all"]["glyphs"]["gap"]["after"] == 2


def test_holes_and_half_pixel_parity_contribute_to_distance():
    full = np.ones((13, 13), np.uint8)
    ring = full.copy()
    ring[5:8, 5:8] = 0
    assert mod.contour_distance(full, full) == 0
    assert mod.contour_distance(ring, full) == mod.contour_distance(full, ring) > 0
    assert mod.contour_distance(full, full[:, 1:]) == pytest.approx(0.5)


def test_compare_is_stable_across_last_bit_variation_of_sqrt(monkeypatch):
    ring = np.ones((13, 13), np.uint8)
    ring[5:8, 5:8] = 0
    filled = np.ones((12, 13), np.uint8)
    before = mod.contour_distance(ring, filled)
    transform = mod.cv2.distanceTransform

    def jitter(*args):
        values = transform(*args)
        return np.nextafter(values, np.float32(np.inf))

    monkeypatch.setattr(mod.cv2, "distanceTransform", jitter)
    assert before == mod.contour_distance(ring, filled)


@pytest.mark.parametrize("mode", ["merged", "split", "blank", "source"])
def test_ambiguous_characters_still_count_in_full_cell_comparison(mode):
    before = sample()
    after = sample()
    if mode == "merged":
        after[15, 16:24] = 1
    elif mode == "split":
        after[12, 31] = 1
    elif mode == "source":
        before[15, 16:24] = 1
    else:
        after.fill(0)
    initial, final = run(before, source=before), run(after, source=before)
    group = mod.paired(initial, final)["all"]
    assert group["characters"] == 2 and group["paired"] == 0
    assert group["excluded_after"] == [0]
    assert group["cells"]["exact"]["regressed"] == 1
    assert group["cells"]["f1"]["n"] == 1
    if mode == "blank":
        assert group["cells"]["f1"]["after"] == 0


@pytest.mark.parametrize("field", ["windows", "hashes", "repeat", "parts"])
def test_comparison_refuses_unmatched_inputs(field):
    base = run(sample())
    if field == "windows":
        base["windows"] = "other"
    elif field == "hashes":
        base["hashes"]["source"] = "other"
    elif field == "repeat":
        base["details"] *= 2
    else:
        base["details"][0]["target_parts"][0]["w"] += 2
    with pytest.raises(ValueError, match="changed"):
        mod.paired(base, run(sample()))


def test_rejects_outside_cells():
    with pytest.raises(ValueError, match="outside"):
        mod.segments(sample(), [-2, 0, 13, 15])


def test_keep_all_cells_but_only_compare_same_ordinal_glyphs():
    def trial(merged, shift):
        proof = sample()
        proof[16, 16:24] = 1
        cells = [run(sample())["details"][0] for _ in range(3)]
        cells[merged] = run(proof)["details"][0]
        cells[-1] = run(np.roll(sample(), shift, axis=0))["details"][0]
        for i, cell in enumerate(cells):
            cell["index"] = i
        return dict(windows="same", hashes=dict(source="same"), details=cells)

    initial, final = trial(0, 3), trial(1, 2)
    final["details"].reverse()
    result = mod.paired(initial, final)["all"]
    assert result["characters"] == 6
    assert result["excluded_before"] == [0] and result["excluded_after"] == [1]
    assert result["cells"]["f1"]["n"] == 3
    assert result["paired"] == result["glyphs"]["center"]["improved"] == 2
    assert result["glyphs"]["gap"]["n"] == 1
