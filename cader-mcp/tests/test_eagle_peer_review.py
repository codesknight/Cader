"""Bound peer review and independent post-reveal checks without original files."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_peer_review")


@pytest.mark.parametrize(
    "fault",
    ["none", "other", "pair", "reverse", "swap", "missing", "stale", "pdf", "action", "tamper"],
)
def test_only_the_bound_pair_reaches_the_peer_inspector(tmp_path, api, monkeypatch, fault):
    host = importlib.import_module("eagle_power_review")
    campaign = "p397-20261229"
    assert host._registered(campaign) == {api.NAME: (api.SOURCE_SHA256, api.BOARD_SHA256)}
    sch = api.sheet.sha(b"source")
    brd = api.sheet.sha(b"board")
    monkeypatch.setattr(api, "SOURCE_SHA256", sch)
    monkeypatch.setattr(api, "BOARD_SHA256", brd)
    base = tmp_path / ".cader" / "runs" / campaign / "holdout" / "public" / api.NAME
    base.parent.mkdir(parents=True)
    base.with_suffix(".sch").write_bytes(b"source")
    base.with_suffix(".brd").write_bytes(b"board")
    seen = []

    def inspect(*files):
        seen.append(files)
        return {"review_only": True}

    monkeypatch.setattr(api, "inspect", inspect)
    binding = {"scope": "supply_peer", "schematic_sha256": sch, "board_sha256": brd}
    assert host.review(tmp_path, "snapshot", campaign, sch, brd) == binding and not seen
    action, doc = "inspect", None
    match fault:
        case "none":
            assert host.review(tmp_path, action, campaign, sch, brd) == {
                "binding": binding,
                "observations": {"review_only": True},
            }
            assert seen == [(b"source", b"board")]
            return
        case "other":
            campaign = "p393-20261229"
        case "pair":
            sch = brd
        case "reverse":
            sch, brd = brd, sch
        case "swap":
            brd = "0" * 64
        case "missing":
            base.with_suffix(".brd").unlink()
        case "stale":
            base.with_suffix(".brd").write_bytes(b"altered")
        case "pdf":
            doc = "b" * 64
        case "action":
            action = "repair"
        case "tamper":
            base.with_suffix(".sch").write_bytes(b"other")
    with pytest.raises((ValueError, OSError)):
        host.review(tmp_path, action, campaign, sch, brd, doc)
    assert not seen


@pytest.mark.parametrize(
    "left,right", [(b"", b""), (None, b"x"), ("x", []), (b"PRIVATE", b"<board/>")]
)
def test_unregistered_pair_never_enters_prediction(api, monkeypatch, left, right):
    monkeypatch.setattr(api.boards, "predict", lambda *_: pytest.fail("read unregistered input"))
    with pytest.raises(ValueError, match="^unverified peer review$"):
        api.inspect(left, right)


@pytest.mark.parametrize(
    "fault", ["clean", "changed", "edit", "same", "device", "foreign", "missing", "multiple"]
)
def test_crossing_and_both_legs_must_predate_damage(api, fault):
    lines = [((0, 0), (5, 0)), ((2, -2), (2, 1)), ((5, 0), (7, 0))]
    second = ("a", "2")
    remote = ("power", [0, 2], {("a", "1"): None}, set(), set())
    original = lines.copy()
    edits = {9: None}
    if fault == "changed":
        original[2] = ((5, 0), (6, 0))
    if fault == "edit":
        edits = {1: None}
    if fault == "same":
        second = ("a", "1")
    if fault == "device":
        second = ("b", "2")
    if fault == "missing":
        lines[1] = ((2, 2), (2, 4))
    if fault == "multiple":
        lines[2] = ((5, 0), (1, 0))
    other = ("ground" if fault != "foreign" else "power", [1], {second: None}, set(), set())
    args = ((None, lines, [remote, other], None), (None, original), 0, edits)
    if fault == "clean":
        assert api._peer_keys(*args) == (("a", "1"), second)
    else:
        with pytest.raises(ValueError):
            api._peer_keys(*args)


@pytest.mark.parametrize(
    "fault", ["none", "incomplete", "subset", "extra", "false_match", "unexpected"]
)
def test_replay_compares_actual_gap_identities_for_all_subsets(api, monkeypatch, fault):
    attempted = []
    edits = {i: i for i in range(4)}
    masks = [{("a", "b")} for i in range(15)] + [set()]

    def inspect(data, *_):
        i = len(attempted)
        attempted.append(data)
        assert data == [j for j in range(4) if i & 1 << j]
        gaps = [] if i == 15 else [["a", "b"]]
        if i == 6 and fault == "subset":
            gaps = [["a", "c"]]
        return (
            {
                "matched_pairs": 2 if i == 15 else 1,
                "expected_pairs": 2,
                "missing": gaps,
                "unexpected": [1] if i == 1 and fault == "unexpected" else [],
                "faults": [1] if i == 15 and fault == "false_match" else [],
            },
        )

    monkeypatch.setattr(api.sheet, "inspect_sheet", inspect)
    monkeypatch.setattr(api.sheet, "patch", lambda _, selected: list(selected))
    if fault == "extra":
        edits[4] = 4
    if fault == "incomplete":
        masks.pop()
    if fault == "none":
        api._check_masks(b"trial", {}, {}, edits, masks)
        assert len(attempted) == 16
    else:
        with pytest.raises(ValueError):
            api._check_masks(b"trial", {}, {}, edits, masks)
