import copy

import pytest

from cader_mcp.checkpoint_bridge import canonical_digest, compare_legacy_observation


def fixture():
    fields = dict(
        Layer="0",
        TextString="Literal",
        Height=1.0,
        ScaleFactor=1.0,
        Rotation=0.0,
        InsertionPoint=[0.0, 0.0, 0.0],
    )
    old = dict(
        object_id=1,
        type="AcDbText",
        layer="0",
        text_string="Literal",
        height=1.0,
        scale_factor=1.0,
        rotation_radians=0.0,
        insertion_point=[0.0, 0.0, 0.0],
    )
    new = dict(object_id="2", handle="A", type="AcDbText", fields=fields)
    return {"entities": [old]}, dict(
        contract="autocad-checkpoint-snapshot/1", scope="model_space", entities=[new]
    )


def test_unique_projection_is_never_historical_full_mapping_or_authorization():
    old, new = fixture()
    before = copy.deepcopy((old, new))
    result = compare_legacy_observation(old, new)
    assert result["projection_bijective"]
    assert len(result["unique_projection_candidates"]) == 1
    for key in ("historical_full_mapping_proven", "recovery_authorized", "quality_accepted"):
        assert result[key] is False
    assert (old, new) == before


def test_duplicates_are_ambiguous_not_paired_by_order():
    old, new = fixture()
    old["entities"].append({**old["entities"][0], "object_id": 3})
    new["entities"].append({**new["entities"][0], "object_id": "4", "handle": "B"})
    result = compare_legacy_observation(old, new)
    assert not result["projection_bijective"]
    assert len(result["ambiguous_groups"]) == 1
    assert not result["unique_projection_candidates"]


@pytest.mark.parametrize("value", [1.0000000000000002, 2.0])
def test_no_rounding_or_tolerance_hides_geometry_difference(value):
    old, new = fixture()
    new["entities"][0]["fields"]["Height"] = value
    result = compare_legacy_observation(old, new)
    assert not result["projection_bijective"]
    assert result["unmatched_legacy_ids"] == ["1"]
    assert result["unmatched_observed_handles"] == ["A"]


@pytest.mark.parametrize("change", ["missing", "nan", "wrong-scope", "duplicate-id"])
def test_bad_projection_rejected(change):
    old, new = fixture()
    if change == "missing":
        del old["entities"][0]["scale_factor"]
    elif change == "nan":
        old["entities"][0]["height"] = float("nan")
    elif change == "wrong-scope":
        new["scope"] = "paper_space"
    else:
        new["entities"].append(copy.deepcopy(new["entities"][0]))
    with pytest.raises(ValueError, match="CHECKPOINT_BRIDGE"):
        compare_legacy_observation(old, new)


def test_python_hash_retains_integer_float_distinction_and_unicode():
    assert canonical_digest({"a": 1}) != canonical_digest({"a": 1.0})
    assert canonical_digest({"b": "字", "a": 1.0}) == canonical_digest({"a": 1.0, "b": "字"})
