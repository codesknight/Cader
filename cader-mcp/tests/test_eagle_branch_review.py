"""Read-only review of the three different post-reveal outcomes."""

import importlib
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def review(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_branch_review")


@pytest.fixture(params=["branch_diagnosis", "six_terminal_replay"])
def registered(review, tmp_path, monkeypatch, request):
    host = importlib.import_module("eagle_power_review")
    trial = review.trial
    campaign = host.REPLAY if request.param == "six_terminal_replay" else host.BRANCHES
    args = [campaign, review.sheet.sha(b"sheet"), review.sheet.sha(b"board")]
    monkeypatch.setattr(trial, "SOURCE_SHA256", args[1])
    monkeypatch.setattr(trial, "BOARD_SHA256", args[2])
    path = tmp_path / ".cader" / "runs" / args[0] / "holdout" / "public" / trial.NAME
    path.parent.mkdir(parents=True)
    sheet, board = (Path(str(path) + ext) for ext in (".sch", ".brd"))
    sheet.write_bytes(b"sheet")
    board.write_bytes(b"board")
    return host, args, sheet, board, request.param


@pytest.mark.parametrize(
    "fault",
    [
        "ok",
        "old",
        "other_scope",
        "pdf",
        "flip",
        "same",
        "case",
        "other",
        "empty",
        "different",
        "edit",
        "binding",
    ],
)
def test_bound_campaign_only(review, registered, tmp_path, monkeypatch, fault):
    host, args, sheet, board, scope = registered
    seen = []

    def observe(*data):
        seen.append(data)
        return {"review_only": True}

    # Stand in for the optional DXF backend even in the base CI environment.
    # An accidental call into the other scope must never yield this receipt.
    def wrong_backend(*_):
        pytest.fail("crossed review scopes")

    replay = scope == "six_terminal_replay"
    monkeypatch.setitem(
        sys.modules,
        "eagle_six_replay",
        SimpleNamespace(inspect=observe if replay else wrong_backend),
    )
    monkeypatch.setattr(review, "inspect", wrong_backend if replay else observe)
    snapshot = host.review(tmp_path, "snapshot", *args)
    assert snapshot == {
        "schematic_sha256": args[1],
        "board_sha256": args[2],
        "scope": scope,
    }
    assert not seen
    action = "inspect"
    match fault:
        case "ok":
            assert host.review(tmp_path, action, *args) == {
                "binding": snapshot,
                "observations": {"review_only": True},
            }
            assert seen == [(b"sheet", b"board")]
            return
        case "old":
            args[0] = host.BOARD_PATHS
        case "other_scope":
            args[0] = host.BRANCHES if replay else host.REPLAY
        case "pdf":
            args.append("3" * 64)
        case "flip":
            args[1], args[2] = args[2], args[1]
        case "same":
            args[1] = args[2]
        case "case":
            args[2] = args[2].upper()
        case "other":
            args[0] += "/.."
        case "empty":
            sheet.write_bytes(b"")
        case "different":
            board.write_bytes(b"other")
        case "edit":
            action = "repair"
        case "binding":
            args[1] = "a" * 64
    with pytest.raises((OSError, ValueError)):
        host.review(tmp_path, action, *args)
    assert not seen


@pytest.mark.parametrize(
    "slot", ["first", "second", "on_last_open", "wrong_handle", "alter_earlier"]
)
def test_files_must_stay_bound_during_one_comparison(registered, tmp_path, monkeypatch, slot):
    host, args, sheet, board, _ = registered
    original = Path.open
    replacement = tmp_path / "same-bytes"
    replacement.write_bytes(b"board" if slot == "second" else b"sheet")
    changed = []

    def open_file(p, *params, **kwargs):
        if not changed and p == (sheet if slot in ("first", "wrong_handle") else board):
            changed.append(p)
            if slot == "wrong_handle":
                return original(replacement, *params, **kwargs)
            if slot == "alter_earlier":
                sheet.write_bytes(b"drifted")
            else:
                replacement.replace(board if slot == "second" else sheet)
        return original(p, *params, **kwargs)

    monkeypatch.setattr(Path, "open", open_file)
    with pytest.raises(ValueError, match="^changed evidence$"):
        host.review(tmp_path, "snapshot", *args)
    assert len(changed) == 1


def observations():
    flags = dict(
        review_only=True,
        write_authorized=False,
        engineering_verified=False,
        physical_continuity_verified=False,
    )
    tree = dict(
        **flags,
        repair_authorized=False,
        projection_authorized=False,
        matched_before=1936,
        matched_after=1948,
        missing_pairs=12,
        complete_masks=[15],
        route={
            "other_signals": dict(
                unrouted=1,
                foreign_contacts=16,
                separate_stub_edges=1,
                centres_inside_one_pad=True,
                board_complete=False,
            )
        },
    )
    transfer = dict(
        **flags,
        status="post_reveal_only",
        baseline_refused=3,
        natural=3,
        still_refused=2,
        exact_inverses=1,
        projection_authorized=False,
        six_terminal=tree,
        supply_missing_pairs=189,
        duplicate_missing_pairs=42,
        duplicate_center_records=2,
        unrouted_on_duplicate_net=1,
    )
    leaves = dict(
        **flags,
        missing_local=5,
        local_pads=4,
        remote_pads=46,
        missing_network=189,
        single_wire_leaves=18,
        missing_with_leaves=77,
        missing_leaves_if_supply_omitted=72,
        board_contacts=50,
        matched_lands=22,
        board_tracks=0,
        pour_verified=False,
    )
    duplicate = dict(
        **flags,
        missing_pairs=42,
        three_arm_missing=39,
        local_pads=3,
        signal_pads=16,
        center_records=2,
        records_preserved=True,
        object_identity_verified=False,
        signal_object_solutions=2,
        leaf_object_solutions=2,
        other_segment=True,
        unrouted=1,
        separate_stub_edges=1,
        centres_inside_one_pad=True,
        board_complete=False,
    )
    return transfer, leaves, duplicate


@pytest.mark.parametrize(
    "fault",
    [
        "ok",
        "wrong_edition",
        "custom",
        "wrong_count",
        "other_marker",
        "incomplete",
        "ground",
        "airwire",
        "merged",
        "claims",
        "pour",
        "identity",
        "mask",
        "different_gap",
        "different_net",
        "wrong_pin",
        "authorization",
        "omitted",
        "partial",
        "contacts",
        "reveal",
        "clear",
        "predicted",
        "unrouted",
    ],
)
def test_diagnoses_receive_only_their_own_damage_and_board(review, monkeypatch, fault):
    transfer, leaves, duplicate = observations()
    tree = transfer["six_terminal"]
    calls = []

    def grade(*args):
        calls.append(("grade", *args))
        if fault == "wrong_edition":
            raise ValueError("PRIVATE")
        return transfer

    def first(*args):
        calls.append(("ground", *args))
        return leaves

    def second(*args):
        calls.append(("duplicate", *args))
        if fault == "partial":
            raise ValueError("PRIVATE")
        return duplicate

    monkeypatch.setattr(review.trial, "inspect", grade)
    monkeypatch.setattr(review.ground, "inspect", first)
    monkeypatch.setattr(review.duplicate, "inspect", second)
    monkeypatch.setattr(review, "_rebuild", lambda _: [b"1", b"2", b"3"])
    match fault:
        case "custom":
            transfer["status"] = "unseen"
        case "wrong_count":
            transfer["baseline_refused"] = 2
        case "other_marker":
            duplicate["other_segment"] = False
        case "incomplete":
            del duplicate["center_records"]
        case "ground":
            leaves["missing_network"] += 1
        case "airwire":
            tree["route"]["other_signals"]["unrouted"] = 0
        case "merged":
            duplicate["records_preserved"] = False
        case "claims":
            transfer["engineering_verified"] = True
        case "pour":
            leaves["pour_verified"] = True
        case "identity":
            duplicate["object_identity_verified"] = True
        case "mask":
            tree["complete_masks"] = [7, 15]
        case "different_gap":
            tree["matched_before"] += 1
        case "different_net":
            duplicate["signal_pads"] -= 1
        case "wrong_pin":
            leaves["single_wire_leaves"] -= 1
        case "authorization":
            tree["repair_authorized"] = True
        case "omitted":
            duplicate["signal_object_solutions"] = 1
        case "contacts":
            leaves["board_contacts"] -= 1
        case "reveal":
            transfer["still_refused"] = 0
        case "clear":
            duplicate["board_complete"] = True
        case "predicted":
            leaves["write_authorized"] = 0
        case "unrouted":
            duplicate["three_arm_missing"] = 42
    if fault != "ok":
        with pytest.raises(ValueError, match="^unverified branch review$"):
            review.inspect(b"source", b"board")
    else:
        assert review.inspect(b"source", b"board") == {
            "transfer": transfer,
            "ground": leaves,
            "duplicate": duplicate,
        }
    expected = [("grade", b"source", b"board")]
    if fault != "wrong_edition":
        expected.extend([("ground", b"1", b"board"), ("duplicate", b"2", b"board")])
    assert calls == expected
