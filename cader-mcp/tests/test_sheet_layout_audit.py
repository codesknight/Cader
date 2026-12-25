"""Synthetic cells only, no new drawing or native renderer."""

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
mod = pytest.importorskip("cader_mcp.sheet_layout_audit")


def fixture():
    source = np.zeros((48, 64), dtype=np.uint8)
    source[8:24, 15:19] = 1
    source[8:24, 24:28] = 1
    row = dict(type="TEXT", value="11", at=[21, -16], factor=1, height=16)
    spec = dict(
        index=0,
        value="11",
        region=[5, 1, 40, 34],
        reference=[20, 16],
        target=[15, 8, 28, 24],
        at=[21, -16],
    )
    return source, row, spec


def predict(row):
    return dict(dx=1, dy=1, baseline=8, w=13, h=16)


def test_measurement_axes_and_physical_ink():
    src, row, spec = fixture()
    result = mod.cell_result(src, np.roll(src, 3, axis=0), row, spec, predict)
    assert result["prediction"]["center"] == [22, 17]
    assert result["print"]["center"] == [21, 18.5]
    assert result["target"] == [21, 15.5]
    assert result["anchor"] == [21, 16]
    assert result["reference"] == [20, 16]
    m = result["metrics"]
    assert m["print_prediction"] == pytest.approx(3.25**0.5)
    assert m["print_target"] == m["print_target_y"] == 3
    assert m["anchor_reference"] == 1 and m["source_target"] == 0
    assert m["print_gap"] == m["source_gap"] == 5
    assert m["print_stroke"] == 4
    assert m["source_above"] == 16 and m["source_below"] == -1
    assert m["print_above"] == 13 and m["print_below"] == 2


def test_mtext_prediction_is_optional_and_receives_full_paragraph():
    src, row, spec = fixture()
    row.update(type="MTEXT", paragraph=dict(head=1.25, track=0.8, vertical=1), at=[21, -18])

    def model(item):
        assert item["paragraph"]["track"] == 0.8
        return dict(dx=0, dy=0, w=13, h=16)

    m = mod.cell_result(src, src, row, spec, model)["metrics"]
    assert m["anchor_motion_y"] == 2
    assert m["print_prediction"] == 2.5
    assert "print_above" not in m
    n = mod.cell_result(src, src, row, spec, lambda r: None)["metrics"]
    assert "print_prediction" not in n and n["print_target"] == 0


@pytest.mark.parametrize("other", [dict(value="12"), dict(layer="OTHER"), dict(at=[21, -17])])
def test_paragraph_cannot_replace_content_layer_or_anchor(other):
    src, row, spec = fixture()
    row["layer"] = "LABEL"
    changed = dict(row, type="MTEXT", paragraph=dict(head=1.25, track=1, vertical=2))
    row["align"] = "MIDDLE"
    before = [row]
    with pytest.raises(ValueError, match="conversion"):
        mod.final_labels(before, 1, [dict(index=0, row=dict(changed, **other))])
    mod.final_labels(before, 1, [dict(index=0, row=changed)])
    assert before == [changed]
    with pytest.raises(ValueError, match="conversion"):
        mod.final_labels(before, 1, [dict(index=0, row=changed)])


def test_blanks_count_as_misses_and_keep_denominator():
    src, row, spec = fixture()
    group = mod.audit(
        src,
        np.zeros_like(src),
        dict(label_targets=[spec["target"]], entities=[row]),
        [spec],
        predict,
    )
    stats = group["summary"]["all"]
    assert stats["n"] == stats["blank"] == 1
    assert stats["metrics"]["f1"]["mean"] == 0
    assert "print_prediction" not in stats["metrics"]
    assert stats["metrics"]["prediction_target"]["n"] == 1


def test_merged_characters_do_not_invent_gap():
    src, row, spec = fixture()
    joined = src.copy()
    joined[20, 18:25] = 1
    result = mod.cell_result(src, joined, row, spec, predict)
    assert result["print"]["gaps"] is None and "gap_mae" not in result["metrics"]


def test_fixed_entity_identity():
    src, row, spec = fixture()
    changed = dict(label_targets=[[0, 0, 20, 30]], entities=[row])
    with pytest.raises(ValueError, match="target"):
        mod.audit(src, src, changed, [spec], predict)
    with pytest.raises(ValueError, match="content"):
        mod.cell_result(src, src, dict(row, value="12"), spec, predict)
    with pytest.raises(ValueError, match="duplicated"):
        mod.audit(src, src, changed, [spec, spec], predict)


def test_paired_keeps_same_subgroup_when_entity_kind_changes():
    src, row, spec = fixture()

    def group(img, kind):
        case = mod.cell_result(src, img, dict(row, type=kind), spec, predict)
        return dict(windows="frozen", hashes=dict(source="same"), details=[case])

    original = group(np.roll(src, 4, axis=0), "TEXT")
    new = group(src, "MTEXT")
    result = mod.paired(original, new)
    assert "TEXT" not in result
    assert result["MTEXT"]["metrics"]["print_target"] == dict(
        n=1, before=4, after=0, improved=1, regressed=0
    )
    assert result["all"]["metrics"]["f1"]["improved"] == 1
    with pytest.raises(ValueError, match="source"):
        mod.paired(original, dict(new, windows="different"))
    with pytest.raises(ValueError, match="population"):
        mod.paired(original, dict(new, details=[]))
