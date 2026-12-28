"""Small controls for the folded contact and shield print diagnostics."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_folded")


@pytest.fixture
def shield(api):
    return importlib.import_module("eagle_shield")


def glyphs():
    return [
        {"text": c, "matrix": (-1, 0, 0, -1, -95.036 - i * 1.26, 210.479)}
        for i, c in enumerate("SHLD1*8")
    ]


def test_registration_uses_positions_instead_of_pdf_order(shield):
    chars = glyphs()
    for c in chars:
        a, b, u, d, x, y = c["matrix"]
        c["matrix"] = a, b, u, d, x * 2 - 30, y * 2 + 100
    assert shield.published_word(reversed(chars), (100, 30), 2) == 7
    assert len(shield.EXPANDED) == 47


@pytest.mark.parametrize("index", range(7))
@pytest.mark.parametrize("change", ["move", "letter", "orientation", "copy", "omit"])
def test_ambiguous_short_caption(shield, index, change):
    chars = glyphs()
    c = chars[index]
    if change == "copy":
        chars.append(c)
    if change == "omit":
        chars.pop(index)
    if change == "orientation":
        c["matrix"] = (0, 1, -1, 0, *c["matrix"][-2:])
    if change == "move":
        c["matrix"] = (*c["matrix"][:-1], 210.59)
    if change == "letter":
        c["text"] = "?"
    with pytest.raises(ValueError):
        shield.published_word(chars, (0, 0), 1)


def test_only_fixed_pair_allowed(api):
    seen = set()
    assert api.TITLE == "P3.85" and api.KEY == "p385-30"
    for blob in (*api.robo.PAIR, api.labels.DC, api.robo.PDF):
        assert len(bytes.fromhex(blob)) == 32 and blob not in seen
        seen.add(blob)
    with pytest.raises(ValueError, match="different folded trial"):
        api.diagnose(b"wrong", b"source")
    with pytest.raises(ValueError, match="wrong folded edition"):
        api.check(None, b"wrong", None, None, [], native=True)


@pytest.fixture
def injury(api, monkeypatch):
    bad, board = b"test damage", b"test board"
    monkeypatch.setattr(api.labels, "DC", api.sha(bad))
    monkeypatch.setattr(api.robo, "PAIR", (api.sha(b"fixed"), api.sha(board)))
    diagnosis = {
        "case": "two_right_angle_leaves",
        "baseline": "refused",
        "preserved_markers": 1,
        "inverse": True,
        "subsets": {"complete": [15], "fault_free": [15]},
        "conditional_sha256": api.sha(b"fixed"),
    }
    before = {"faults": [{"segment": 4}], "matched_pairs": 979, "missing": list(range(6))}
    after = {
        "matched_pairs": 985,
        "expected_pairs": 985,
        "unexpected": [],
        "missing": [],
        "faults": [],
    }
    monkeypatch.setattr(api.robo, "review", lambda raw, pcb: diagnosis)
    monkeypatch.setattr(api.robo.blind.boards, "_inventory", lambda *a: ({}, {}, None))
    monkeypatch.setattr(
        api.sheet, "inspect_sheet", lambda raw, *a: [before if raw == bad else after]
    )
    monkeypatch.setattr(api.robo, "_bent", lambda *a: (None, dict.fromkeys(range(4))))
    monkeypatch.setattr(api.sheet, "patch", lambda *a: b"fixed")
    return (bad, board), diagnosis, before, after


@pytest.mark.parametrize(
    "key,value",
    [
        ("case", "duplicate_with_crossings"),
        ("baseline", "recovered"),
        ("preserved_markers", 2),
        ("inverse", False),
        ("subsets", {"complete": [7, 15], "fault_free": [15]}),
        ("subsets", {"complete": [15], "fault_free": [7]}),
        ("conditional_sha256", "0" * 64),
    ],
)
def test_refuse_unbound_candidate(api, injury, key, value):
    args, diagnosis, _, _ = injury
    assert api.diagnose(*args)[0][1] == b"fixed"
    diagnosis[key] = value
    with pytest.raises(ValueError):
        api.diagnose(*args)


@pytest.mark.parametrize(
    "key,value",
    [
        ("matched_pairs", 984),
        ("expected_pairs", 986),
        ("unexpected", [1]),
        ("missing", [1]),
        ("faults", [1]),
    ],
)
def test_refuse_residual_defect(api, injury, key, value):
    args, _, _, after = injury
    after[key] = value
    with pytest.raises(ValueError):
        api.diagnose(*args)


@pytest.mark.parametrize("alter", ["tail", "use", "holes", "width", "cuts", "edits", "score"])
def test_bottom_tail_cannot_supply_a_path(api, shield, injury, monkeypatch, tmp_path, alter):
    args, diagnosis, _, _ = injury
    tail = dict(
        centreline_inside_square=True,
        width_inside_square=False,
        edges=2,
        used_for_connectivity=False,
        max_overhang_mm="0.0392",
    )
    route = dict(
        top_edges=10,
        top_pairs=6,
        lost_pairs_by_single_top_cut=[3] * 9 + [4],
        square_through_pads=3,
        bottom_tail=tail,
    )
    diagnosis["board"] = {"routes": {"joint": route}}
    diagnosis["subsets"]["matched_pairs"] = [979] * 14 + [982, 985]
    monkeypatch.setattr(api.sheet, "read", lambda p: args[1])
    monkeypatch.setattr(shield, "publication", lambda _: 7)
    monkeypatch.setattr(
        api.labels, "witness", lambda _: {"distinct_glyphs": 668, "flags": 22, "inline": 4}
    )
    trial, _ = api.diagnose(*args)
    result = api.evidence(tmp_path, trial)
    assert result["best_partial_missing"] == 3 and not result["tail_used"]
    if alter == "tail":
        tail["max_overhang_mm"] = "0"
    elif alter == "use":
        tail["used_for_connectivity"] = True
    elif alter == "holes":
        route["square_through_pads"] = 2
    elif alter == "width":
        tail["width_inside_square"] = True
    elif alter == "cuts":
        route["lost_pairs_by_single_top_cut"][0] = 4
    elif alter == "score":
        diagnosis["subsets"]["matched_pairs"][-1] = 986
    else:
        trial = (*trial[:4], {}, *trial[5:])
    with pytest.raises(ValueError):
        api.evidence(tmp_path, trial)


def test_ink_digest_keeps_inner_vertices_and_order(shield):
    assert shield._stamp([[1, 2], [2, 3], [4, 5]]) != shield._stamp([[1, 2], [2, 4], [4, 5]])
    assert shield._stamp([[1, 2], [2, 3]]) != shield._stamp([[2, 3], [1, 2]])
    with pytest.raises(ValueError):
        shield.contacts([])
    with pytest.raises(ValueError):
        shield._stamp([float("inf")])
