"""Synthetic branch observability tests. No original answer, PCB or CAD required."""

import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_p378")


def wire(x, y, u, v):
    return f'<wire x1="{x}" y1="{y}" x2="{u}" y2="{v}" layer="91"/>'


def sample(*, reverse=False, duplicate=False):
    # The north and west leads independently reach the same logical supply.
    # Four secondary forks must be compared without traversing that supply.
    loc = {
        "A": (10, 0),
        "B": (-10, -10),
        "C": (10, 10),
        "D": (10, -10),
        "E": (10, -20),
        "F": (-10, -20),
        "S": (-10, 10),
        "G": (35, 0),
    }
    parts, instances = [], []
    for name, (x, y) in loc.items():
        model = "V" if name == "S" else "K"
        parts.append(f'<part name="{name}" library="L" deviceset="{model}" device=""/>')
        instances.append(f'<instance part="{name}" x="{x}" y="{y}" gate="G"/>')
    edges = [
        (0.4, 0, 10, 0),
        (-0.4, 0, -10, 0),
        (0, 0.4, 0, 10),
        (0, -0.4, 0, -10),
        (-10, 0, -10, -10),
        (-10, 0, -10, 10),
        (0, 10, 10, 10),
        (0, 10, 0, 20),
        (0, -10, 10, -10),
        (0, -10, 0, -20),
        (0, -20, 10, -20),
        (0, -20, -10, -20),
    ]
    if reverse:
        edges = [(u, v, x, y) for x, y, u, v in edges[::-1]]
    data = "".join(wire(*edge) for edge in edges)
    marks = [(0, 0)] * (1 + duplicate) + [(-10, 0), (0, 10), (0, -10), (0, -20)]
    dots = "".join(f'<junction x="{x}" y="{y}"/>' for x, y in marks)
    refs = "".join(f'<pinref part="{name}" gate="G" pin="V"/>' for name in "ABCDEFS")
    return f"""<eagle><drawing><schematic><libraries><library name="L">
<symbols><symbol name="K"><pin name="V" x="0" y="0"/></symbol>
<symbol name="S"><pin name="V" direction="sup" x="0" y="0"/></symbol></symbols>
<devicesets><deviceset name="K"><gates><gate name="G" symbol="K"/></gates>
<devices><device name="" package="K"><connects>
<connect gate="G" pin="V" pad="1"/></connects></device></devices></deviceset>
<deviceset name="V"><gates><gate name="G" symbol="S"/></gates>
<devices><device name=""/></devices></deviceset></devicesets>
</library></libraries><parts>{"".join(parts)}</parts><sheets><sheet>
<instances>{"".join(instances)}</instances><nets><net name="V">
<segment>{refs}{dots}<label x="0" y="20" xref="yes"/>{data}</segment>
<segment><pinref part="G" gate="G" pin="V"/><label x="30" y="0" xref="yes"/>
{wire(30, 0, 35, 0)}</segment></net></nets></sheet>
</sheets></schematic></drawing></eagle>""".encode()


def test_diagnostic_only_uses_observed_sheet_and_does_not_patch_it(api, monkeypatch):
    def forbidden(*args):
        pytest.fail("reference, mutation or grading requested")

    for module, member in [
        (api.sheet, "patch"),
        (api.sheet, "inspect_sheet"),
        (api.boards, "_inventory"),
        (api.boards, "_frozen_inputs"),
    ]:
        monkeypatch.setattr(module, member, forbidden)
    report = api.diagnose(sample())
    assert report["status"] == "refused" and report["review_only"]
    assert not report["write_authorized"] and not report["engineering_verified"]
    assert report["secondary_junctions"] == 4 and report["possible_secondary_pairs"] == 6
    assert report["local_labels"] == report["local_supplies"] == 1
    assert report["branch_continuous_masks"] == [15]
    assert [
        (r["mask"], r["secondary_pairs"], r["local_pin_pairs"], r["free_ends"])
        for r in report["terminal_matches"]
    ] == [(11, 3, 10, 1), (13, 3, 10, 1), (15, 6, 15, 0)]
    assert not {"edits", "projection", "fixed", "plan"} & report.keys()


def test_reordering_and_reversing_wires_does_not_select_a_marker(api):
    a, b = (api.diagnose(sample(reverse=flag)) for flag in (False, True))
    assert a["local_wire_shape"] == b["local_wire_shape"]
    assert b["branch_continuous_masks"] == [15]
    assert [r["secondary_pairs"] for r in b["terminal_matches"]] == [3, 3, 6]


def test_two_markers_are_exchanged_in_pairs_under_every_single_link_cut(api):
    fixture = importlib.import_module("test_eagle_duplicates")
    damaged, _ = fixture.damaged(api)
    report = api.diagnose(damaged)
    assert report["status"] == "refused" and report["marker_count"] == 2
    assert report["branch_continuous_masks"] is None
    assert report["secondary_junctions"] == 1
    assert report["symmetry"] == {
        "complete_assignments": [0, 15],
        "both_active_complete": 0,
        "complement_pairs": 8,
        "identical_cut_partitions": 12,
    }


def test_multiple_aliases_invalidate_the_two_assignment_hypothesis(api):
    with pytest.raises(ValueError, match="unexpected token assignments"):
        api.diagnose(sample(duplicate=True))


def test_secondary_criterion_cannot_distinguish_forks_on_the_same_lead(api):
    # Remove the north and west physical taps. Both remaining forks live
    # on the south arm. No branch-to-branch path needs either labelled arm.
    data = sample()
    for token in [
        '<pinref part="B" gate="G" pin="V"/>',
        '<pinref part="C" gate="G" pin="V"/>',
        '<junction x="-10" y="0"/>',
        '<junction x="0" y="10"/>',
        wire(-10, 0, -10, -10),
        wire(-10, 0, -10, 10),
        wire(0, 10, 10, 10),
        wire(0, 10, 0, 20),
    ]:
        data = data.replace(token.encode(), b"")
    data = data.replace(b'part="S" x="-10" y="10"', b'part="S" x="-10" y="0"')
    data = data.replace(b'label x="0" y="20"', b'label x="0" y="10"')
    row = api.diagnose(data)
    assert row["secondary_junctions"] == 2
    assert row["branch_continuous_masks"] == [11, 13, 15]
    assert row["status"] == "refused" and not row["projection_authorized"]


def test_token_specific_wire_attachment_blocks_symmetry_claim(api):
    fixture = importlib.import_module("test_eagle_duplicates")
    bad, _ = fixture.damaged(api)
    attached = bad.replace(b"<wire ", b'<wire marker="second" ', 1)
    with pytest.raises(ValueError, match="incidence metadata"):
        api.diagnose(attached)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ('<junction x="0" y="10"/>', ""),
        ('<junction x="0" y="0"/>', '<junction x="0" y="0" id="alias"/>'),
        ('<junction x="0" y="0"/>', '<junction x="0.0" y="0"/><junction x="0" y="0"/>'),
        ('<junction x="0" y="0"/>', '<junction x="0" y="0"/>' * 3),
        ('<label x="30"', '<label x="31"'),
        ('xref="yes"', 'xref="no"'),
        ('x1="0.4"', 'x1="0.7"'),
        ("<segment>", '<segment><label x="0.1" y="0"/>'),
        ("<segment>", "<segment>" + wire(0.15, -2, 0.15, 2)),
    ],
)
def test_unsupported_contact_is_not_a_branch_witness(api, old, new):
    prior = sample()
    data = prior.replace(old.encode(), new.encode(), 1)
    assert data != prior
    with pytest.raises(ValueError):
        api.diagnose(data)


def control(*, joined=True, cycle=False):
    # Both fork vertices lose degree under a deletion. A detector which
    # rediscovers the fork set after cutting would miss this disconnection.
    edges = [(0, 0, 0, 3), (0, 0, 0, -3), (10, 0, 10, 3), (10, 0, 10, -3)]
    if joined:
        edges.append((0, 0, 10, 0))
    else:
        edges.extend([(0, 0, 4, 0), (10, 0, 6, 0)])
    if cycle:
        edges.append((0, 3, 10, 3))
    wires = "".join(wire(*e) for e in edges)
    return f"""<eagle><drawing><schematic><sheets><sheet><nets><net><segment>
<junction x="0" y="0"/><junction x="10" y="0"/>{wires}
</segment></net></nets></sheet></sheets></schematic></drawing></eagle>""".encode()


def test_non_separating_and_redundant_edges_are_not_false_positives(api):
    tree = api.control(control())
    assert tree["eligible"] == tree["connected"] == tree["separating_cuts"] == 1
    assert tree["cuts"] == 5 and tree["unchanged_cuts"] == 4
    redundant = api.control(control(cycle=True))
    assert redundant["cuts"] == redundant["unchanged_cuts"] == 6
    broken = api.control(control(joined=False))
    assert broken["disconnected"] == 1 and broken["connected"] == 0
    assert broken["connected_pairs"] == 0 and broken["expected_pairs"] == 1


def test_two_graph_methods_must_agree_even_with_isolated_observers(api, monkeypatch):
    result = api._check_partition([(1, 2), (3, 4)], {1, 3, 4, 5})
    assert result == {frozenset({1}), frozenset({3, 4}), frozenset({5})}
    monkeypatch.setattr(api, "_partition", lambda *_: frozenset())
    with pytest.raises(ValueError, match="inconsistent partition"):
        api.control(control())


def test_control_uses_only_digest_locked_schematics_and_deduplicates(api, monkeypatch, tmp_path):
    source = control()
    for i, batch in enumerate((366, 367)):
        cases = {f"test{i}": (api.sha(source), "never read")}
        directory = api._public(tmp_path, batch)
        directory.mkdir(parents=True)
        file = directory / f"test{i}.sch"
        file.write_bytes(source)
        owner = api.contacts.crosses if batch == 366 else api.contacts.multi
        monkeypatch.setattr(owner, f"P{batch}", cases)
    observed = api._controls(tmp_path)
    assert observed["366"]["eligible"] == observed["367"]["repeated_layout"] == 1
    file.write_bytes(source + b" ")
    with pytest.raises(ValueError, match="different control"):
        api._controls(tmp_path)


def test_replay_writes_only_counts_and_never_overwrites_older_evidence(api, tmp_path, monkeypatch):
    data = sample()
    assert len(api.DAMAGE) == 6 and len(set(api.DAMAGE.values())) == 6
    monkeypatch.setattr(api, "DAMAGE", {"synthetic": api.sha(data)})
    monkeypatch.setattr(api, "_controls", lambda _: {})
    monkeypatch.setattr(api, "_reproduce", lambda *_: data)
    folder = tmp_path / "report"
    result = api.measure(tmp_path, folder)
    assert result == json.loads((folder / "observations.json").read_bytes())
    assert list(folder.iterdir()) == [folder / "observations.json"]
    with pytest.raises(FileExistsError):
        api.measure(tmp_path, folder)
