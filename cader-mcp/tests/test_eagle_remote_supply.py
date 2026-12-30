"""Synthetic local branch, isolated witness and an opposing line.

The local tests stub the *other* network audit. The real crossing suite
checks the six intersections and the second pair of coincident markers.
"""

import importlib
from decimal import localcontext
from pathlib import Path

import pytest
from test_eagle_ground_probe import _forbidden, _sheet


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_remote_supply")


def small(reverse=0):
    raw = _sheet(tee=False, records=2, reverse=reverse, direct=False).decode()
    for key, x, y in (
        ("F", 34, 20),
        ("U", 41, 24),
        ("G", 54, 35),
        ("V", 60, 41),
        ("H", 37, 17),
        ("I", 37, 23),
    ):
        model = "Supply" if key in "UV" else "Package"
        raw = raw.replace(
            "</parts>", f'<part name="{key}" library="L" deviceset="{model}" device=""/></parts>'
        ).replace("</instances>", f'<instance part="{key}" gate="g" x="{x}" y="{y}"/></instances>')

    def seg(keys, points):
        tags = "".join(
            f'<pinref part="{k}" gate="g" pin="{"LineA" if k in "UV" else "P"}"/>' for k in keys
        )
        for (a, b), (x, y) in zip(points, points[1:], strict=False):
            tags += f'<wire x1="{a}" y1="{b}" x2="{x}" y2="{y}" width="0.1" layer="91"/>'
        return "<segment>" + tags + "</segment>"

    return raw.replace(
        "</net></nets>",
        seg("FU", [(34, 20), (41, 20), (41, 24)])
        + seg("GV", [(54, 35), (60, 35), (60, 41)])
        + '</net><net name="Opposite">'
        + seg("HI", [(37, 17), (37, 23)])
        + "</net></nets>",
    ).encode()


def peer(*_):
    return {
        "center_records": 2,
        "peer_center_records": 2,
        "networks": 2,
        "terminal_keys": 8,
        "segments": 5,
        "wires": 10,
        "crossings": 6,
        "marker_identity_unique": False,
        "electrical_isolation_verified": False,
    }


@pytest.mark.parametrize("directions", range(16))
def test_each_end_direction_needs_an_independent_foreign_review(api, monkeypatch, directions):
    data = small(directions)
    with pytest.raises(ValueError, match="^unverified remote supply$"):
        api.inspect(data)
    with pytest.raises(ValueError):
        api.scope.inspect(data)
    monkeypatch.setattr(api.crossings, "_check", peer)
    monkeypatch.setattr(api.probe.boards, "_inventory", _forbidden)
    monkeypatch.setattr(api.sheet, "patch", _forbidden)
    monkeypatch.setattr(Path, "read_bytes", _forbidden)
    with localcontext() as context:
        context.prec = 2
        candidate, edits, summary = api._scope(data)
    assert summary == api.inspect(data)
    assert summary["schematic_pairs_before"] == 4 and summary["schematic_pairs_after"] == 16
    assert summary["missing_network"] == 12 and summary["missing_local"] == 3
    assert summary["missing_with_leaves"] == 6 and summary["single_wire_witnesses"] == 1
    assert summary["crossed_members"] == 1 and summary["two_wire_members"] == 2
    assert summary["local_partition_solutions"] == 2 and summary["leaf_partition_solutions"] == 1
    assert summary["untouched_endpoints"] == 16 and summary["unchanged_wires"] == 6
    assert summary["inverse_byte_match"] and summary["review_only"] and summary["candidate_only"]
    assert summary["changed_endpoints"] == len(edits) == 4 and not summary["changed_markers"]
    assert candidate.count(b'<junction x="0" y="0"/>') == 2
    assert all(field in {"x1", "x2", "y1", "y2"} and new == "0" for field, _, new in edits.values())
    for k in (
        "marker_identity_unique",
        "electrical_isolation_verified",
        "reference_verified",
        "board_verified",
        "repair_authorized",
        "write_authorized",
        "engineering_verified",
        "physical_continuity_verified",
    ):
        assert summary[k] is False


@pytest.mark.parametrize("key", list(peer()))
def test_peer_evidence_must_match_before_any_proposal(api, monkeypatch, key):
    row = peer()
    row[key] = 0 if row[key] is False else float(row[key])
    monkeypatch.setattr(api.crossings, "_check", lambda *_: row)
    monkeypatch.setattr(api.scope, "_apply", _forbidden)
    with pytest.raises(ValueError, match="^unverified remote supply$"):
        api.inspect(small())


@pytest.mark.parametrize(
    "old,new",
    [
        (b'<junction x="0" y="0"/>', b""),
        (b'<junction x="0" y="0"/>', b'<junction x="0.0" y="0"/>'),
        (b'net name="LineA"', b'net name="Other"'),
        (b'x1="-8"', b'x1="-7"'),
        (b'x2="-1.3"', b'x2="-1.30"'),
        (b'part="H" gate="g" x="37" y="17"', b'part="H" gate="g" x="37" y="21"'),
        (b"37", b"45"),
        (b"37", b"41"),
        (b'part="V" gate="g" x="60"', b'part="V" gate="g" x="54"'),
        (b'pinref part="F"', b'pinref part="G"'),
        (b'width="0.1"', b'width="0"'),
        (b'layer="91"', b'layer="92"'),
    ],
)
def test_no_redirect_to_foreign_terminal_or_marker(api, monkeypatch, old, new):
    monkeypatch.setattr(api.crossings, "_check", peer)
    assert old in small()
    with pytest.raises(ValueError, match="^unverified remote supply$"):
        api.inspect(small().replace(old, new, -1 if old == b"37" else 1))


@pytest.mark.parametrize("case", ["key", "old", "target", "missing", "marker", "metadata", "other"])
def test_exact_edits_and_all_other_bytes_preserved(api, monkeypatch, case):
    monkeypatch.setattr(api.crossings, "_check", peer)
    raw = small()
    fixed, edits, report = api._scope(raw)
    i = min(edits)
    key, old, new = edits[i]
    if case == "key":
        edits[i] = "y1", old, new
    if case == "old":
        edits[i] = key, old + "0", new
    if case == "target":
        edits[i] = key, old, "1"
    if case == "missing":
        edits.pop(i)
    if case == "marker":
        fixed = fixed.replace(b'<junction x="0" y="0"/>', b"", 1)
    if case == "metadata":
        fixed += b"\n"
    if case == "other":
        fixed = fixed.replace(b"37", b"38")
    with pytest.raises(ValueError, match="^unbound changes$"):
        api._confirm(
            raw, fixed, edits, api.probe._discover(raw), api.probe.boards.predict(raw), report
        )
