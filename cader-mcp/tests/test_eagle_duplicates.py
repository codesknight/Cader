"""Synthetic duplicate-junction review. No public corpus or CAD required."""

import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_duplicates")


def wire(x, y, u, v, layer=91):
    return f'<wire x1="{x}" y1="{y}" x2="{u}" y2="{v}" layer="{layer}" width="0.1524"/>\n'


DOT = '<junction x="0" y="0"/>'
FORK = '<junction x="0" y="5"/>'
VIA = '<via x="15" y="10" extent="1-16" drill="0.3"/>'


def sample():
    # Four independent arms (one with a fork) and two remote xref leads.
    places = {"A": (10, 0), "B": (0, -10), "C": (20, -15), "D": (20, -25)}
    pads = {"A": (0, 0), "B": (15, 0), "C": (10, 0), "D": (0, 10)}
    segments = [
        (
            "N",
            ["AP", "AQ", "AR", "BP"],
            FORK + DOT * 2,
            (-10, 0),
            [
                (10, 20, 0, 20),
                (0, 20, 0, 5),
                (0, 5, 10, 5),
                (0, 0, 10, 0),
                (-10, 0, 0, 0),
                (0, 0, 0, 5),
                (0, -10, 0, 0),
            ],
        ),
        ("N", ["CP"], "", (15, -15), [(15, -15, 20, -15)]),
        ("N", ["DP"], "", (15, -25), [(15, -25, 20, -25)]),
    ]
    for i, y in enumerate([10, 15, -5]):
        a, b = f"F{i}", f"G{i}"
        places[a], places[b] = (-5, y), (5, y)
        pads[a], pads[b] = (60, y), (65, y)
        segments.append((f"V{i}", [a + "P", b + "P"], "", None, [(-5, y, 5, y)]))
    parts, instances, elements = [], [], []
    for name, (x, y) in places.items():
        pkg = "A" if name == "A" else "K"
        parts.append(f'<part name="{name}" library="L" deviceset="{pkg}" device=""/>')
        instances.append(f'<instance part="{name}" gate="G" x="{x}" y="{y}"/>')
        u, v = pads[name]
        elements.append(
            f'<element name="{name}" library="L" package="{pkg}" value="" x="{u}" y="{v}"/>'
        )
    packages, symbols, models = [], [], []
    for pkg, coords in [
        ("A", [("P", 20, 0, 0), ("Q", 5, 10, 10), ("R", 0, 15, 10)]),
        ("K", [("P", 0, 0, 0)]),
    ]:
        copper, ports, links = [], [], []
        for pin, y, u, v in coords:
            ports.append(f'<pin name="{pin}" x="0" y="{y}"/>')
            copper.append(f'<smd name="{pin}" x="{u}" y="{v}" dx="0.5" dy="0.5" layer="1"/>')
            links.append(f'<connect gate="G" pin="{pin}" pad="{pin}"/>')
        packages.append(f'<package name="{pkg}">{"".join(copper)}</package>')
        symbols.append(f'<symbol name="{pkg}">{"".join(ports)}</symbol>')
        models.append(
            f'<deviceset name="{pkg}"><gates><gate name="G" symbol="{pkg}"/></gates>'
            f'<devices><device name="" package="{pkg}"><connects>{"".join(links)}</connects>'
            "</device></devices></deviceset>"
        )
    nets, signals = [], []
    for net in ["N", "V0", "V1", "V2"]:
        nets.append(f'<net name="{net}">')
        signals.append(f'<signal name="{net}">')
        for group, refs, marks, label, edges in segments:
            if group != net:
                continue
            nets.append("<segment>" + marks)
            for ref in refs:
                name, pin = ref[:-1], ref[-1]
                nets.append(f'<pinref part="{name}" gate="G" pin="{pin}"/>')
                signals.append(f'<contactref element="{name}" pad="{pin}"/>')
            if label:
                nets.append(
                    f'<label x="{label[0]}" y="{label[1]}" size="1.27" '
                    'layer="95" rot="R180" xref="yes"/>'
                )
            nets.extend(wire(*edge) for edge in edges)
            nets.append("</segment>")
        if net == "N":
            # A folded trace has one same-layer internal crossing. The two
            # vias are indispensable even though those interiors intersect.
            signals.extend(
                [
                    wire(0, 0, 10, 10, 1),
                    wire(10, 10, 15, 10, 1),
                    VIA,
                    wire(15, 10, 15, 0, 16),
                    VIA.replace('y="10"', 'y="0"'),
                    wire(15, 0, 10, 0, 1),
                    wire(10, 0, 0, 10, 1),
                ]
            )
        nets.append("</net>")
        signals.append("</signal>")
    library = f'<library name="L"><packages>{"".join(packages)}</packages>'
    source = f"""<eagle><drawing><schematic><libraries>{library}
<symbols>{"".join(symbols)}</symbols><devicesets>{"".join(models)}</devicesets>
</library></libraries><parts>{"".join(parts)}</parts>
<sheets><sheet><instances>{"".join(instances)}</instances>
<nets>{chr(10).join(nets)}</nets></sheet></sheets></schematic></drawing></eagle>"""
    board = f"""<eagle><drawing><board><libraries>{library}</library></libraries>
<elements>{"".join(elements)}</elements>
<signals>{"".join(signals)}</signals></board></drawing></eagle>"""
    return source.encode(), board.encode()


def damaged(api):
    clean, board = sample()
    bad = api.sheet.patch(
        clean,
        {
            3: ("x1", "0", "0.4"),
            4: ("x2", "0", "-0.4"),
            5: ("y1", "0", "0.4"),
            6: ("y2", "0", "-0.4"),
        },
    )
    return bad, board


def test_read_only_conditional_result_is_distinct_from_marker_identity(api):
    bad, board = damaged(api)
    devices, pads, _ = api.boards._inventory(bad, board)
    with pytest.raises(ValueError, match="unverified four-arm contact"):
        api.sheet.repair(bad, devices, pads, api.contacts.LIMIT)
    with pytest.raises(ValueError, match="target inventory"):
        api.prior.simulate(bad, board)
    report = api.review(bad, board)
    assert report["candidate_sha256"] == api.sha(sample()[0])
    assert report["marker_sha256"] == api.sha(DOT.encode())
    assert report["inverse"] and report["preserved_markers"] == 2
    assert report["preserved_crossings"] == report["preserved_xrefs"] == 3
    assert report["missing_before"] == 13 and report["matched_after"] == 18
    assert report["complete_subsets"] == 1
    assert report["complete_assignments"] == 2 and report["complete_with_both_active"] == 0
    assert report["pairs_by_extension_count"] == [
        [2],
        [2, 2, 2, 2],
        [3, 4, 4, 4, 4, 6],
        [7, 7, 10, 10],
        [15],
    ]
    assert report["board"] == {
        "terminals": 6,
        "connected_pairs": 15,
        "vertices": 8,
        "tracks": 5,
        "vias": 2,
        "cut_refusals": 7,
        "other_airwires": 0,
        "internal_crossings": 1,
    }
    assert not {"edits", "plan", "projection", "fixed"} & report.keys()
    assert report["review_only"] and not any(
        report[field]
        for field in (
            "projection_authorized",
            "write_authorized",
            "marker_identity_resolved",
            "engineering_verified",
        )
    )


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (DOT, ""),
        (DOT, DOT * 2),
        (DOT, DOT.replace("/>", ' class="x"/>')),
        (DOT, DOT.replace("/>", " />")),
        (DOT, DOT.replace('x="0"', 'x="0.0"')),
        (DOT, DOT.replace('x="0"', 'x="0.01"')),
        (DOT, '<junction x="0" y="0"><symbol/></junction>'),
        (DOT, DOT + '<label x="0" y="0"/>'),
        (FORK, ""),
        (FORK, FORK * 2),
        ('xref="yes"', 'xref="no"'),
        ('rot="R180"', 'rot="R0"'),
        ('layer="95"', 'layer="91"'),
        ('layer="91"', 'layer="95"'),
        ('size="1.27"', 'size="1.27" extra="yes"'),
        ('label x="15"', 'label x="16"'),
        ('instance part="C" gate="G" x="20"', 'instance part="C" gate="G" x="21"'),
        ('<pinref part="F0"', '<label x="0.15" y="0"/><pinref part="F0"'),
        ('<pinref part="F0"', '<label x="0.15" y="0.1"/><pinref part="F0"'),
        ('<pinref part="F0"', '<junction x="0" y="10"/><pinref part="F0"'),
        ('<pin name="R"', '<pin name="S" x="-9.9" y="0.1"/><pin name="R"'),
        ('<pin name="R"', '<pin name="S" x="-10" y="0"/><pin name="R"'),
        ('x1="0.4"', 'x1="0.7"'),
        (wire(10, 20, 0, 20), wire(10, 20, 0, 20) + wire(10, 20, 1, 20)),
        (wire(0, 5, 10, 5), wire(0, 5, 10, 5) + wire(0, 5, 0, 0.2)),
        ('<pinref part="D" gate="G" pin="P"/>', ""),
    ],
)
def test_changed_marks_labels_branches_and_approaches_refused(api, old, new):
    bad, board = damaged(api)
    data = bad.replace(old.encode(), new.encode(), 1)
    assert data != bad
    with pytest.raises(ValueError):
        api.review(data, board)


def test_same_coordinate_owned_by_another_net_is_not_a_duplicate(api):
    bad, board = damaged(api)
    token = DOT.encode()
    bad = bad.replace(token, b"", 1).replace(b'<pinref part="G1"', token + b'<pinref part="G1"')
    with pytest.raises(ValueError):
        api.review(bad, board)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (VIA, ""),
        (VIA, VIA * 2),
        ('extent="1-16"', 'extent="1-2"'),
        ('extent="1-16"', 'extent="1-16" layer="1"'),
        ('drill="0.3"', 'drill="0"'),
        ('drill="0.3"', 'drill="0.3" diameter="0.1"'),
        ('drill="0.3"', 'drill="0.3" diameter="500"'),
        ('via x="15"', 'via x="15.01"'),
        ('layer="16"', 'layer="1"'),
        ('layer="16"', 'layer="19"'),
        ('layer="16"', 'layer="2"'),
        ('width="0.1524"', 'width="0"'),
        ('width="0.1524"', 'width="NaN"'),
        ('width="0.1524"', 'width="0.1524" curve="90"'),
        ('dx="0.5"', 'dx="0"'),
        ('layer="1"', 'layer="16"'),
        ('layer="1"', 'layer="19"'),
        ('name="P" x="0"', 'name="P" x="0.1"'),
        ('name="P" x="0"', 'name="P"'),
        ('name="P" x="0"', 'name="P" rot="R45" x="0"'),
        ('element="D" pad="P"', 'element="D" pad="X"'),
        ('<contactref element="D" pad="P"/>', ""),
        ('x="60" y="10"', 'x="10" y="10"'),
        ('x="60" y="10"', 'x="5" y="5.1"'),
        ('x="60" y="10"', 'x="9.55" y="10.45"'),
        ('<signal name="N">', '<signal name="N"><polygon layer="1"/>'),
        ('<signal name="N">', '<signal name="N">' + wire(10, 10, 0, 10, 1)),
        ('<signal name="N">', '<signal name="N">' + wire(30, 30, 32, 30, 1)),
        ('<signal name="V0">', '<signal name="V0">' + wire(5, 4, 5, 6, 1)),
        ('<signal name="V0">', '<signal name="V0">' + wire(5, 5.1, 5, 6, 1)),
        ('<signal name="V0">', '<signal name="V0">' + wire(4, 4, 5, 5, 1)),
        ('<signal name="V0">', '<signal name="V0">' + wire(10, 10.3, 10, 12, 1)),
    ],
)
def test_damaged_board_never_supplies_an_implicit_connection(api, old, new):
    bad, board = damaged(api)
    data = board.replace(old.encode(), new.encode(), 1)
    assert data != board
    with pytest.raises(ValueError):
        api.review(bad, data)


def test_foreign_wire_on_a_different_layer_does_not_connect(api):
    bad, board = damaged(api)
    signal = b'<signal name="V0">'
    other = wire(5, 4, 5, 6, 16).encode()
    assert api.review(bad, board.replace(signal, signal + other)) == api.review(bad, board)


def test_all_tracks_and_vias_are_individually_cut_even_when_names_match(api):
    bad, board = damaged(api)
    root = api.sheet.ET.fromstring(board)
    signal = root.find("drawing/board/signals/signal")
    checked = 0
    for i, node in enumerate(list(signal)):
        if node.tag not in ("wire", "via"):
            continue
        signal.remove(node)
        # The logical pad inventory alone cannot detect these faults.
        broken = api.sheet.ET.tostring(root)
        assert api.lands.audit(bad, broken) == api.lands.audit(bad, board)
        with pytest.raises(ValueError, match="disconnected route|missing physical endpoint"):
            api.review(bad, broken)
        signal.insert(i, node)
        checked += 1
    assert checked == 7


@pytest.mark.parametrize("mode", ["other_subset", "active_split", "missing_assignment"])
def test_unique_geometry_and_ambiguity_of_marker_identity_are_both_checked(api, monkeypatch, mode):
    pairs = api._pairs

    def changed(wires, segments, members, found, mask, assignment=None):
        if mode == "other_subset" and mask == 7:
            return 15
        if mode == "active_split" and assignment == 9:
            return 15
        if mode == "missing_assignment" and assignment == 0:
            return 10
        return pairs(wires, segments, members, found, mask, assignment)

    monkeypatch.setattr(api, "_pairs", changed)
    with pytest.raises(ValueError, match="non-unique"):
        api.review(*damaged(api))


@pytest.mark.parametrize("mode", ["annotation", "inverse", "crossings", "mapping"])
def test_no_result_on_drift_after_the_internal_counterfactual(api, monkeypatch, mode):
    bad, board = damaged(api)
    if mode == "annotation":
        original = api.sheet.patch

        def changed(*args):
            return original(*args).replace(DOT.encode(), b"", 1)

        monkeypatch.setattr(api.sheet, "patch", changed)
        reason = "annotation changed"
    elif mode == "inverse":
        monkeypatch.setattr(api.prior, "_inverse", lambda _: {})
        reason = "inverse failed"
    else:
        owner, method = (api.supply, "_existing") if mode == "crossings" else (api.lands, "audit")
        original = getattr(owner, method)
        first = True

        def changed(*args):
            nonlocal first
            if first:
                first = False
                return original(*args)
            return {}

        monkeypatch.setattr(owner, method, changed)
        reason = "incomplete restoration" if mode == "mapping" else "changed crossing"
    with pytest.raises(ValueError, match=reason):
        api.review(bad, board)


def register(api, monkeypatch):
    source, board = sample()
    bad, _ = damaged(api)
    key = api.CASES[0]
    monkeypatch.setattr(api, "CASES", (key,))
    monkeypatch.setattr(api.prior.previous, "P372", {key: (api.sha(source), api.sha(board))})
    monkeypatch.setattr(api.prior, "DAMAGE", {key: api.sha(bad)})
    return key, source, board


def test_real_case_digests_stay_in_the_previous_refused_cohort(api):
    assert len(api.CASES) == 3
    assert {k for k in api.prior.DAMAGE if k.startswith(api.prior.FTDI)} == set(api.CASES)
    assert set(api.CASES) < api.prior.previous.P372.keys()
    assert set(api.CASES).isdisjoint(api.prior.EXAMPLES.values())


def test_unregistered_input_and_changed_damage_stop_replay(api, monkeypatch):
    key, source, board = register(api, monkeypatch)
    for pair in ((source + b" ", board), (source, board + b" ")):
        with pytest.raises(ValueError, match="unfrozen input"):
            api._trial(key, *pair)
    monkeypatch.setitem(api.prior.DAMAGE, key, "0" * 64)
    with pytest.raises(ValueError, match="different trial"):
        api._trial(key, source, board)


def test_wrong_candidate_and_default_recovery_cannot_be_scored(api, monkeypatch):
    key, source, board = register(api, monkeypatch)
    monkeypatch.setattr(api, "review", lambda *_: {"candidate_sha256": "0" * 64})
    with pytest.raises(ValueError, match="incorrect conditional result"):
        api._trial(key, source, board)
    monkeypatch.setattr(api.sheet, "repair", lambda *_: None)
    with pytest.raises(AssertionError, match="unexpected default recovery"):
        api._trial(key, source, board)


def test_replay_requires_the_original_refusal_and_exact_read_only_report(
    api, monkeypatch, tmp_path
):
    key, source, board = register(api, monkeypatch)
    (tmp_path / key).parent.mkdir()
    (tmp_path / (key + ".sch")).write_bytes(source)
    (tmp_path / (key + ".brd")).write_bytes(board)
    earlier = {"digest": api.prior.DAMAGE[key], "status": "refused", "reason": "target inventory"}
    monkeypatch.setattr(api.prior, "measure", lambda *_: {key: earlier})
    results = {key: api._trial(key, source, board)}
    raw = json.dumps(results, indent=2).encode()
    monkeypatch.setattr(api, "REFERENCE", api.sha(raw))
    path = tmp_path / "out"
    assert api.measure(tmp_path, path) == results
    assert list(path.iterdir()) == [path / "duplicates.json"]
    assert (path / "duplicates.json").read_bytes() == raw
    with pytest.raises(FileExistsError):
        api.measure(tmp_path, path)
    earlier["status"] = "exact"
    with pytest.raises(ValueError, match="different P3.74 evidence"):
        api.measure(tmp_path, tmp_path / "changed")
    earlier["status"] = "refused"
    monkeypatch.setattr(api, "REFERENCE", "0" * 64)
    with pytest.raises(ValueError, match="different duplicate review"):
        api.measure(tmp_path, tmp_path / "drift")
