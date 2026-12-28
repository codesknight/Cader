"""Only synthetic damaged sheets. No public files, geometry package or CAD required."""

import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_crossings")


def supplied(api):
    source = importlib.import_module("test_eagle_power_cross").supplied()
    devices, pads = api.boards.predict(source)
    snapshot = api.sheet.inspect_sheet(source, devices, pads)
    ((_, arms),) = api.crosses.bare_crosses(snapshot)
    changes = api.multi._injection([{"arms": arms}], api.multi._shortfalls(source, devices, pads))
    return api.sheet.patch(source, changes), devices, pads


def check_scope(report):
    assert report["review_only"]
    assert not report["write_authorized"] and not report["electrical_verified"]
    assert not report["portable"]
    assert not {"edit", "edits", "endpoint", "arms", "wires", "coords", "net"} & report.keys()


@pytest.mark.parametrize(
    "wire,points,marks,expected",
    [
        (((2, -1), (2, 1)), set(), set(), "clear"),
        (((1, -1), (1, 1)), set(), set(), "endpoint"),
        (((0, 0), (0, 1)), set(), set(), "endpoint"),
        (((0, -1), (0, 1)), set(), set(), "unmarked_interior"),
        (((0, -1), (0, 1)), {(0, 0)}, set(), "pin_or_mark"),
        (((0, -1), (0, 1)), set(), {(0, 0)}, "pin_or_mark"),
        (((0, 0), (2, 0)), set(), set(), "overlap_or_bend"),
        (((-1, -1), (1, 1)), set(), set(), "overlap_or_bend"),
    ],
)
def test_contacts_keep_markers_endpoints_and_overlaps_separate(api, wire, points, marks, expected):
    axis = ((-1, 0), (1, 0))
    assert api.crossing(axis, wire, points, marks) == expected
    assert api.crossing(wire[::-1], axis[::-1], points, marks) == expected


def test_clean_and_non_four_way_cases_are_not_successes(api):
    source = importlib.import_module("test_eagle_four_arm").cross()
    clean = api.inspect(source, *api.boards.predict(source))
    assert clean["status"] == "not_applicable"
    check_scope(clean)
    damaged, devices, pads = importlib.import_module("test_eagle_four_arm").example(api.sheet)
    result = api.inspect(damaged.replace(b'y1="10.6"', b'y1="10.61"'), devices, pads)
    assert result["status"] == "not_applicable"
    assert "areas" not in result
    check_scope(result)


@pytest.mark.parametrize("same_net", [False, True])
@pytest.mark.parametrize(
    "area,x,y",
    [("proposed", 0.2, 0), ("incident", 2, 0), ("branch", 2, 5), ("external_supply", 32, 0)],
)
def test_crossings_survive_strict_candidate_filter_in_their_own_area(api, area, x, y, same_net):
    source, devices, pads = supplied(api)
    wire = f'<wire x1="{x}" y1="{y - 1}" x2="{x}" y2="{y + 1}" layer="91"/>'
    segment = f"<segment>{wire}</segment>"
    if same_net:
        data = source.replace(b"</net>", f"{segment}</net>".encode())
    else:
        data = source.replace(b"</nets>", f'<net name="OTHER">{segment}</net></nets>'.encode())
    result = api.inspect(data, devices, pads)
    assert result["status"] == "counted"
    prefix = "same_net" if same_net else "other_net"
    assert result["areas"][area] == {f"{prefix}_unmarked_interior": 1}
    assert all(not counts for key, counts in result["areas"].items() if key != area)
    assert not result["contact_check_passed"]
    check_scope(result)


def test_counts_do_not_invoke_the_editor_or_publish_source_identifiers(api, monkeypatch):
    damaged, devices, pads = supplied(api)

    def no_edits(*args, **kwargs):
        pytest.fail("unexpected attempt to build or apply an edit")

    for name in ("repair", "plan", "segment_edits", "patch", "shortfalls"):
        monkeypatch.setattr(api.sheet, name, no_edits)
    result = api.inspect(damaged, devices, pads)
    assert result["status"] == "counted" and result["contact_check_passed"]
    assert not any(result["areas"].values()) and result["missing_pairs"] == 9
    assert result["external_supply_segments"] == 2
    assert "PWR" not in json.dumps(result)
    check_scope(result)


def test_explicit_shared_pad_mapping_is_different_from_colocated_pinrefs(api):
    damaged, devices, pads = supplied(api)
    shared = damaged.replace(b'pin="a" pad="1"', b'pin="a" pad="1 4"')
    report = api.inspect(shared, devices, {**pads, ("A", "4"): "PWR"})
    assert report["status"] == "counted" and not report["contact_check_passed"]
    assert (report["devices"], report["pins"], report["pads"]) == (1, 3, 4)
    assert report["pin_pad_count"] == [1, 1, 2] and report["multi_pad_pins"] == 1
    assert not report["coincident_pin_locations"]
    colocated = damaged.replace(b'name="b" x="0" y="5"', b'name="b" x="0" y="0"')
    other = api.inspect(colocated, devices, pads)
    assert other["status"] == "counted" and not other["contact_check_passed"]
    assert other["coincident_pin_locations"] == 1 and other["multi_pad_pins"] == 0
    assert other["pin_pad_count"] == [1, 1, 1]
    check_scope(report)
    check_scope(other)


def test_occupied_secondary_tee_is_never_an_independent_witness(api):
    damaged, devices, pads = supplied(api)
    extra = b'<junction x="0" y="5"/><wire x1="0" y1="5" x2="-5" y2="5" layer="91"/>'
    data = damaged.replace(b'<junction x="0" y="0"/>', b'<junction x="0" y="0"/>' + extra)
    result = api.inspect(data, devices, pads)
    assert result["status"] == "counted" and not result["contact_check_passed"]
    assert result["secondary_junctions"] == 1
    check_scope(result)


@pytest.mark.parametrize(
    "change", ["board", "absent_pad", "duplicate_pad", "duplicate_mark", "extra_ray", "bad_xml"]
)
def test_untrusted_inputs_never_get_partial_counts(api, change):
    data, devices, pads = supplied(api)
    if change == "board":
        pads["A", "2"] = "OTHER"
    elif change == "absent_pad":
        data = data.replace(b'pin="a" pad="1"', b'pin="a" pad="1 4"')
    elif change == "duplicate_pad":
        data = data.replace(b'pin="a" pad="1"', b'pin="a" pad="1 1"')
    elif change == "duplicate_mark":
        mark = b'<junction x="0" y="0"/>'
        data = data.replace(mark, mark * 2)
    elif change == "extra_ray":
        wire = b'<wire x1="4" y1="0" x2="0.3" y2="0" layer="91"/>'
        data = data.replace(b"</segment>", wire + b"</segment>", 1)
    else:
        data = b"<broken"
    result = api.inspect(data, devices, pads)
    assert result["status"] == "refused" and result["reason"]
    assert "areas" not in result and "contact_check_passed" not in result
    check_scope(result)


def test_replay_keeps_initial_refusals_separate_and_does_not_swallow_hash_errors(api, tmp_path):
    cases = importlib.import_module("test_eagle_multi").register(api, tmp_path)
    root = tmp_path / "public"
    report = api.measure(root, cases, multi_mark=True)
    assert report["counts"] == {"not_applicable": 4}
    assert not report["rejected_drawings"]
    original, _ = cases["pair"]
    board = root / "pair.brd"
    board.write_bytes(b"<wrong/>")
    with pytest.raises(ValueError, match="unfrozen input"):
        api.measure(root, cases)
    report = api.measure(root, {"pair": (original, api.sheet.sha(board.read_bytes()))})
    assert report["rejected_drawings"] and not report["counts"]
    board.unlink()
    with pytest.raises(ValueError, match="invalid local input"):
        api.measure(root, cases)
