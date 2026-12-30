"""Single-sheet observations. All inputs are synthetic, including the controls."""

import importlib
from decimal import localcontext
from itertools import combinations
from pathlib import Path

import pytest
from test_eagle_ground_probe import _forbidden, _sheet
from test_eagle_ground_scope import _swap, _translate


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_branch_candidate")


def local_only(**options):
    # Give the upper arm a physical pad, with no off-segment supply aliases.
    raw = _sheet(leaf=False, direct=False, **options)
    return raw.replace(b'deviceset="Supply"', b'deviceset="Package"').replace(
        b'part="S" gate="g" pin="LineA"', b'part="S" gate="g" pin="P"'
    )


@pytest.mark.parametrize("reverse", range(16))
@pytest.mark.parametrize("tee", [False, True])
def test_no_remote_leaf_required(api, monkeypatch, reverse, tee):
    damaged = _translate(local_only(reverse=reverse, tee=tee, records=1 if tee else 2))
    for name in ("patch", "repair", "plan", "combine", "shortfalls", "candidates", "segment_edits"):
        monkeypatch.setattr(api.sheet, name, _forbidden)
    monkeypatch.setattr(api.probe.supply.tree, "_inputs", _forbidden)
    monkeypatch.setattr(api.probe.supply, "_center", _forbidden)
    monkeypatch.setattr(api.probe.boards, "_inventory", _forbidden)
    monkeypatch.setattr(Path, "read_bytes", _forbidden)
    with localcontext() as ctx:
        ctx.prec = 2
        candidate, edits, report = api._observe(damaged)
        assert api.inspect(damaged) == report
    assert report["changed_endpoints"] == len(edits) == 4
    assert _swap(damaged, edits) == candidate
    assert _swap(candidate, edits, True) == damaged
    assert report["arm_groups"] == 4 and report["remote_pads"] == 0
    assert report["missing_before"] == (9 if tee else 6)
    assert report["partitions"] == 15 and report["partitions_restored"] == 1
    assert report["changed_markers"] == 0
    assert report["marker_identity_unique"] is tee
    assert report["inverse_byte_match"] and report["review_only"] and report["candidate_only"]
    assert all(type(v) in (int, bool) for v in report.values())
    assert not any(report[k] for k in report if k.endswith(("_verified", "_authorized")))
    with pytest.raises(ValueError):
        api._observe(candidate)


@pytest.mark.parametrize("leaf,direct", [(False, True), (True, True), (True, False)])
def test_independent_terminal_group_via_symbol(api, leaf, direct):
    raw = _sheet(leaf=leaf, direct=direct)
    report = api.inspect(raw)
    assert report["remote_pads"] == leaf + direct
    assert report["missing_before"] == 5 + 4 * (leaf + direct)
    with pytest.raises(ValueError):
        api.inspect(_sheet(leaf=False, direct=False))


def test_multiple_lands_do_not_create_additional_arms(api):
    raw = local_only(tee=False)
    raw = raw.replace(
        b"</package>", b'<smd name="2" layer="16" x="1" y="0" dx="1" dy="1"/></package>'
    )
    raw = raw.replace(b'pad="1"', b'pad="1 2"')
    report = api.inspect(raw)
    assert report["arm_groups"] == 4 and report["missing_before"] == 24


@pytest.mark.parametrize(
    "old,new",
    [
        (b'<junction x="0" y="0"/>', b""),
        (b'<junction x="0" y="0"/>', b'<junction x="0" y="0"/><junction y="0" x="0"/>'),
        (b'<junction x="-8" y="0"/>', b""),
        (b'net name="LineA"', b'net name="Other"'),
        (b'y1="0.27"', b'y1="0.01"'),
        (b'y1="0.27"', b'y1="0"'),
        (b'x2="-1.3"', b'x2="-1.30"'),
        (b"<wire ", b'<wire x1="-0.1" y1="0" x2="0.1" y2="0" width="0.1" layer="91"/><wire '),
        (b"<wire ", b'<label x="0" y="0"/><wire '),
        (b"<wire ", b'<wire curve="45" '),
        (b"<wire ", b'<wire extra="secret" '),
        (b"<sheets>", b"<sheets><sheet/>"),
        (b"<wire ", b"<!--ignored--><wire "),
    ],
)
def test_unsupported_geometry_and_identity(api, old, new):
    raw = _sheet()
    assert old in raw
    with pytest.raises(ValueError, match="^unverified branch candidate$"):
        api._observe(raw.replace(old, new, 1))


def test_competing_intersection_vetoes_before_net_checks(api, monkeypatch):
    distractors = b"".join(
        f'<wire x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" width="0.1" layer="91"/>'.encode()
        for x1, y1, x2, y2 in (
            (90, 100, 99, 100),
            (101, 100, 110, 100),
            (100, 90, 100, 99),
            (100, 101, 100, 110),
        )
    )
    raw = local_only().replace(b"</segment>", distractors + b"</segment>")
    monkeypatch.setattr(api.probe.boards, "predict", _forbidden)
    with pytest.raises(ValueError):
        api.inspect(raw)


def test_old_crossing_must_not_silently_attach_an_endpoint(api):
    line = ((-4, 0), (4, 0))
    acute = ((1, 3), (-2, -1))
    api._isolated([line, acute], [0], {}, set(), set())
    with pytest.raises(ValueError):
        api._isolated([line, ((1, 3), (1, 0))], [0], {}, set(), set())
    for owners, foreign in [({(1, 0): 1}, set()), ({}, {(1, 0)})]:
        with pytest.raises(ValueError):
            api._isolated([line], [0], owners, set(), foreign)


def test_every_pair_required_and_groups_must_be_disjoint(api):
    groups = [{x} for x in range(4)]
    all_pairs = set(combinations(range(4), 2))
    assert api._partitions(groups, all_pairs) == (15, 1)
    for pair in all_pairs:
        with pytest.raises(ValueError):
            api._partitions(groups, all_pairs - {pair})
    for last in (set(), {1, 3}):
        with pytest.raises(ValueError):
            api._partitions(groups[:3] + [last], all_pairs)


@pytest.mark.parametrize("raw", [None, b"", b"<!ENTITY x>", b"<private>", b"x" * (2**21)])
def test_no_input_echo(api, raw):
    with pytest.raises(ValueError, match="^unverified branch candidate$"):
        api.inspect(raw)
