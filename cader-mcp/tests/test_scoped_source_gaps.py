import copy

import pytest
from test_pale_source_ink import fixture

from cader_mcp.source_residual import propose_gaps


def test_scoped_gaps_keep_original_coordinates_and_do_not_fill_other_missing_ink(tmp_path):
    cv2 = pytest.importorskip("cv2")
    import hashlib

    image, path, native = fixture(tmp_path)
    cv2.line(image, (80, 80), (105, 80), 0, 1)
    cv2.imwrite(str(path), image)
    native["source"]["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    native["gap_scope"] = {"boxes": [[45, 35, 66, 66]], "evidence_sha256": "a" * 64}
    result = propose_gaps(path, native)
    assert result["gap_scope"] == native["gap_scope"]
    assert result["proposals"] and not result["quality_accepted"]
    assert all(45 <= x < 66 and 35 <= y < 66 for p in result["proposals"] for x, y in p["points"])
    assert result["native_residual"]["missing_pixels"] > 0
    # A reviewed empty ROI is not clearance for ink elsewhere.
    native["gap_scope"]["boxes"] = [[5, 5, 10, 10]]
    empty = propose_gaps(path, native)
    assert not empty["proposals"] and empty["native_residual"]["missing_pixels"] > 0


@pytest.mark.parametrize(
    "scope",
    [
        "foreign",
        {},
        {"boxes": [], "evidence_sha256": "a" * 64},
        {"boxes": [[0, 0, 121, 80]], "evidence_sha256": "a" * 64},
        {"boxes": [[0, 0, 80, 80]], "evidence_sha256": "wrong"},
        {"boxes": [[0, 0, 80.5, 80]], "evidence_sha256": "a" * 64},
    ],
)
def test_scoped_gaps_reject_unbound_or_invalid_pixel_scopes(tmp_path, scope):
    _, path, native = fixture(tmp_path)
    native["gap_scope"] = copy.deepcopy(scope)
    with pytest.raises(ValueError, match="SOURCE_GAP_SCOPE_INVALID"):
        propose_gaps(path, native)


def test_scoped_gaps_do_not_retrace_existing_literal_text(tmp_path):
    _, path, native = fixture(tmp_path)
    native["excluded_source_text_bounds"] = [[44, 34, 67, 67]]
    native["gap_scope"] = {"boxes": [[45, 35, 66, 66]], "evidence_sha256": "a" * 64}
    assert not propose_gaps(path, native)["proposals"]
