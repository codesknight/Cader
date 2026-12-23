"""Keep measurements relative to independent surrounding ink, never the disputed label."""

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")


def test_control_shift_uses_neighbouring_ink_only():
    from cader_mcp.sheet_inspection import rank
    from cader_mcp.sheet_registration import measure

    ref = np.zeros((300, 300), np.uint8)
    for i in (43, 88, 214):
        ref[i, 35 : i + 40] = 1
        ref[10:160, i] = 1
    box = (120, 130, 151, 160)
    ref[130:155, 122] = 1
    plot = np.roll(ref, (1, -5), axis=(0, 1))
    result = measure(ref, plot, [], box)
    assert result["control_shift"] == (-5, 1)
    assert result["registered"] == 1 and result["raw"] < 0.4
    review = rank(ref, plot, [box])
    assert not review["quality_accepted"]
    assert review["issues"][0]["registration"] == result
    plot[115:175, 110:160] = 0
    assert measure(ref, plot, [], box)["registered"] == 0
    assert measure(ref, plot, [(0, 0, 300, 300)], box)["control_shift"] is None


def test_no_score_for_ambiguous_or_clipped_control():
    from cader_mcp.sheet_registration import measure

    ref = np.zeros((220, 220), np.uint8)
    ref[::4, :] = 1
    ref[:, ::4] = 1
    info = measure(ref, ref, [], [80, 70, 100, 100])
    assert info["control_shift"] is None and "registered" not in info
    assert measure(ref, ref, [], [2, 10, 40, 50]) is None
    with pytest.raises(ValueError):
        measure(ref, ref[1:], [], [20, 20, 60, 60])
