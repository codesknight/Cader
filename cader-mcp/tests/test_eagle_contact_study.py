"""Anonymous registration, custody, role and denial checks for contact studies."""

import hashlib
import importlib
import itertools
from pathlib import Path

import pytest


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    monkeypatch.chdir(tmp_path)
    return importlib.import_module("eagle_contact_study")


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def lock(role, blobs):
    return sha(
        ("cader.branch-study.v1\n" + role + "\n" + "".join(sha(b) + "\n" for b in blobs)).encode()
    )


@pytest.fixture
def study(api):
    base = Path(".cader/runs/p3113-20261230/cases")
    base.mkdir(parents=True)
    files = []
    pins = []
    for name in ("multi", "remote"):
        raw = []
        for suffix in ("-damaged.sch", "-source.sch", ".brd"):
            f = base / (name + suffix)
            raw.append(b"PRIVATE" + f.name.encode())
            f.write_bytes(raw[-1])
            files.append(f)
        pins.append(lock(name, raw))
    return files, pins


def test_pin_and_capture_order(api, study, monkeypatch):
    files, pins = study
    a, b = pins
    expected = {"scope": "branch_contacts", "multi_sha256": a, "remote_sha256": b}

    def check(stamp, first, second):
        assert stamp == expected
        assert (*first, *second) == tuple(f.read_bytes() for f in files)
        return 123

    monkeypatch.setattr(api, "_inspect", check)
    assert api.review("snapshot", api.CAMPAIGN, *pins) == expected
    assert api.review("inspect", api.CAMPAIGN, *pins) == 123


@pytest.mark.parametrize("index", range(6))
@pytest.mark.parametrize("action", ("snapshot", "inspect"))
def test_pin_mismatch_before_parsing(api, study, monkeypatch, index, action):
    files, pins = study
    monkeypatch.setattr(api, "_inspect", lambda *_: pytest.fail("read happened"))
    files[index].write_bytes(b"PRIVATE")
    with pytest.raises(ValueError, match="^unverified branch review$"):
        api.review(action, api.CAMPAIGN, *pins)


@pytest.mark.parametrize("i,j", tuple(itertools.combinations(range(6), 2)))
def test_reordered_roles(api, study, i, j):
    files, pins = study
    x, y = files[i], files[j]
    a, b = x.read_bytes(), y.read_bytes()
    x.write_bytes(b)
    y.write_bytes(a)
    with pytest.raises(ValueError):
        api.review("snapshot", api.CAMPAIGN, *pins)


def test_reject_duplicate_bytes_under_distinct_role_hashes(api, study):
    files, pins = study
    files[-1].write_bytes(files[2].read_bytes())
    pins[1] = lock("remote", [f.read_bytes() for f in files[3:]])
    with pytest.raises(ValueError):
        api.review("snapshot", api.CAMPAIGN, *pins)


@pytest.mark.parametrize(
    "mode", ["scope", "action", "equal", "upper", "short", "bytes", "reversed"]
)
def test_invalid_selection(api, study, mode):
    _, (a, b) = study
    action, scope = "snapshot", api.CAMPAIGN
    if mode == "scope":
        scope = "../PRIVATE"
    if mode == "action":
        action = "repair"
    if mode == "equal":
        b = a
    if mode == "upper":
        a = a.upper()
    if mode == "short":
        b = b[:-1]
    if mode == "bytes":
        a = a.encode()
    if mode == "reversed":
        a, b = b, a
    with pytest.raises(ValueError, match="^unverified branch review$"):
        api.review(action, scope, a, b)


def test_host_errors_are_redacted(api, study, monkeypatch):
    _, pins = study

    def fail(*_a):
        raise RuntimeError("PRIVATE")

    monkeypatch.setattr(api, "_inspect", fail)
    with pytest.raises(ValueError, match="^unverified branch review$") as err:
        api.review("inspect", api.CAMPAIGN, *pins)
    assert err.value.__suppress_context__


def parts():
    flags = dict(
        review_only=True,
        write_authorized=False,
        physical_continuity_verified=False,
        engineering_verified=False,
        private="PRIVATE",
    )
    first = dict(
        **flags,
        logical_pairs=314,
        terminal_pairs=985,
        missing_logical=42,
        missing_terminals=66,
        target_logical_pins=16,
        target_terminals=24,
        same_pin_terminal_pairs=81,
        target_three_key_pins=4,
        single_wire_leaves=3,
        local_complete_subsets=2,
        leaf_complete_subsets=1,
        complete_subsets=1,
        subsets=16,
        remote_crossings=4,
        board_verified=False,
        repair_authorized=False,
    )
    board = dict(
        **flags,
        target_terminals=24,
        target_pairs=276,
        matched_terminals=20,
        multi_pin_groups=4,
        explicit_pairs=71,
        hole_tracks=9,
        other_hole_tracks=1,
        within_pin_pairs=12,
        explicit_within_pin_pairs=4,
    )
    second = dict(
        **flags,
        schematic_pairs_before=40,
        schematic_pairs_after=52,
        missing_network=12,
        changed_endpoints=4,
        untouched_endpoints=74,
        changed_markers=0,
        marker_identity_unique=False,
        repair_authorized=False,
        board_verified=False,
        reference_verified=False,
        electrical_isolation_verified=False,
        crossing_review=dict(crossings=6, center_records=2, peer_center_records=2),
    )
    paired = dict(
        **flags,
        declared_pairs=52,
        explicit_pairs=37,
        target_pairs=15,
        target_explicit_pairs=0,
        unwitnessed_pairs=15,
        pour_verified=False,
    )
    trial = dict(
        **flags,
        schematic=second,
        paired_board=paired,
        subsets=dict(subsets_reparsed=16, complete_subsets=1, missing_without_supply=9),
        status="post_reveal_only",
        inverse_byte_match=True,
        reference_byte_match=True,
        electrical_isolation_verified=False,
        repair_authorized=False,
        native_cycle_verified=False,
    )
    return first, board, trial


def test_select_only_bound_counts(api):
    a, b, c = parts()
    out = api._combine({}, a, b, c)
    assert "PRIVATE" not in str(out)
    assert out["multi"]["logical_missing"] == 42 and out["multi"]["terminal_missing"] == 66
    assert out["multi"]["explicit_pairs"] == 71
    assert out["remote"]["target_explicit_pairs"] == 0
    assert out["repair_authorized"] is out["write_authorized"] is False


@pytest.mark.parametrize(
    "key", ["first", "lands", "trial", "schematic", "paired_board", "subsets", "crossing_review"]
)
def test_every_required_value_matters(api, key):
    a, b, c = parts()
    row = {
        "first": a,
        "lands": b,
        "trial": c,
        "crossing_review": c["schematic"]["crossing_review"],
        **c,
    }[key]
    for field, value in list(row.items()):
        if field == "private" or type(value) is dict:
            continue
        for other in (
            (int(value), not value)
            if type(value) is bool
            else (float(value), value + 1)
            if type(value) is int
            else ("unknown",)
        ):
            row[field] = other
            with pytest.raises(ValueError):
                api._combine({}, a, b, c)
        row[field] = value
