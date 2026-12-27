"""In-memory XML fixtures independent of the public project and AutoCAD."""

import runpy
from pathlib import Path

import pytest

from cader_mcp.native_joint import validate_joint

api = runpy.run_path(str(Path(__file__).resolve().parents[2] / "benchmark/walrus_sheet.py"))


def sheet():
    def parts(name):
        return f'<part name="{name}" library="L" deviceset="D" device=""/>'

    def place(name, x, y):
        return f'<instance part="{name}" gate="G" x="{x}" y="{y}"/>'

    def pin(name):
        return f'<pinref part="{name}" gate="G" pin="P"/>'

    return f"""<eagle><drawing><schematic>
<libraries><library name="L"><symbols><symbol name="S">
<pin name="P" x="0" y="0"/></symbol></symbols>
<devicesets><deviceset name="D"><gates><gate name="G" symbol="S"/></gates>
<devices><device name="" package="K"><connects>
<connect gate="G" pin="P" pad="1"/></connects></device></devices></deviceset></devicesets>
</library></libraries>
<parts>{"".join(map(parts, "ABC"))}</parts>
<sheets><sheet><instances>{place("A", 0, 10)}{place("B", 10, 0)}{place("C", 10, 10)}</instances>
<nets><net name="N"><segment>
{"".join(map(pin, "ABC"))}<junction x="10" y="10"/>
<wire x1="0" y1="10" x2="9" y2="10" layer="91"/>
<wire x1="10" y1="9" x2="10" y2="0" layer="91"/>
</segment></net></nets></sheet></sheets></schematic></drawing></eagle>""".encode()


def repair(data, extra=None):
    devices = {k: {"Package": "K"} for k in "ABC"}
    pads = {(k, "1"): "N" for k in devices}
    return api["repair"](data, devices, {**pads, **(extra or {})}, api["D"]("2"))


def test_repair_marked_pin_and_compare_all_bytes():
    data = sheet()
    result, edits, before, after = repair(data)
    assert len(edits) == 2 and result == data.replace(b'="9"', b'="10"')
    assert before["faults"][0]["detached_marks"] == 1
    assert len(before["missing"]) == 3 and after["matched_pairs"] == 3
    assert not after["faults"] and not after["unexpected"]


def test_detached_mark_is_not_blanket_permission():
    data = sheet()
    with pytest.raises(ValueError, match="assignments"):
        repair(data, {("C", "1"): "M"})
    with pytest.raises(ValueError, match="pin off conductor"):
        repair(data.replace(b'<junction x="10" y="10"/>', b""))
    with pytest.raises(ValueError, match="unique pin"):
        api["inspect_sheet"](
            data.replace(b'<pinref part="C" gate="G" pin="P"/>', b""),
            {k: {"Package": "K"} for k in "ABC"},
            {(k, "1"): "N" for k in "AB"},
        )
    with pytest.raises(ValueError, match="unique target"):
        repair(data.replace(b'x2="9"', b'x2="4"'))


@pytest.mark.parametrize(
    "other", [((-2, 10), (8, 10)), ((10, 20), (10, 21)), ((10, 0), (10, 7)), ((0, 0), (9, 9))]
)
def test_independent_approach_rays_only(other):
    with pytest.raises(ValueError):
        validate_joint([((0, 10), (9, 10)), other], (10, 10), 2)


def test_two_coincident_pads_require_board_agreement_and_one_clear_lead():
    data = (
        sheet()
        .replace(b"</parts>", b'<part name="D" library="L" deviceset="D" device=""/></parts>')
        .replace(b"</instances>", b'<instance part="D" gate="G" x="10" y="0"/></instances>')
        .replace(
            b"<segment>", b'<segment><pinref part="D" gate="G" pin="P"/><junction x="10" y="0"/>'
        )
        .replace(b'y1="9"', b'y1="10"')
        .replace(b'y2="0"', b'y2="1"')
    )
    devices = {k: {"Package": "K"} for k in "ABCD"}
    pads = {(k, "1"): "N" for k in devices}
    result, edits, before, after = api["repair"](data, devices, pads, api["D"]("2"))
    assert result == data.replace(b'x2="9"', b'x2="10"').replace(b'y2="1"', b'y2="0"')
    assert len(edits) == 2 and after["matched_pairs"] == 6
    assert before["matched_pairs"] == 1 and (("B", "1"), ("D", "1")) not in before["missing"]
    a, b, c, d = ((k, "1") for k in "ABCD")
    partial = api["diagnose_sheet"](data, devices, {**pads, d: "M"})
    assert partial["uncertain_pairs"] == [(b, d)] and "missing" not in partial
    assert partial["partial"]["missing"] == [(a, b), (a, c), (b, c)]
    assert not partial["partial"]["unexpected"]
    assert partial["partial"]["faults"] == before["faults"]
    touching = data.replace(
        b"</segment>", b'<wire x1="8" y1="0" x2="12" y2="0" layer="91"/></segment>'
    )
    assert "partial" not in api["diagnose_sheet"](touching, devices, {**pads, d: "M"})
    with pytest.raises(ValueError, match="assignments"):
        api["repair"](data, devices, {**pads, ("D", "1"): "M"}, api["D"]("2"))
    with pytest.raises(ValueError, match="pin off conductor"):
        api["repair"](data.replace(b'<junction x="10" y="0"/>', b""), devices, pads, api["D"]("2"))
    with pytest.raises(ValueError, match="unique target"):
        api["repair"](
            data.replace(b'part="D" gate="G" x="10"', b'part="D" gate="G" x="0"').replace(
                b'<junction x="10" y="0"/>', b'<junction x="10" y="0"/><junction x="0" y="0"/>'
            ),
            devices,
            pads,
            api["D"]("2"),
        )


def test_overlapping_arms_are_not_two_repairable_breaks():
    data = (
        sheet()
        .replace(b'part="B" gate="G" x="10" y="0"', b'part="B" gate="G" x="3" y="10"')
        .replace(b'x1="10" y1="9" x2="10" y2="0"', b'x1="8" y1="10" x2="3" y2="10"')
    )
    with pytest.raises(ValueError, match="overlapping conductors"):
        repair(data)


def test_unoccupied_tee_needs_three_independent_board_anchored_arms():
    data = sheet().replace(b'part="C" gate="G" x="10"', b'part="C" gate="G" x="20"')
    line = b'<wire x1="20" y1="10" x2="11" y2="10" layer="91"/>'
    data = data.replace(b"</segment>", line + b"\n</segment>")
    restored, edits, before, after = repair(data)
    assert len(edits) == 3 and len(before["missing"]) == 3 and after["matched_pairs"] == 3
    assert restored == data.replace(b'="9"', b'="10"').replace(b'="11"', b'="10"')
    with pytest.raises(ValueError):
        repair(data.replace(b'<junction x="10" y="10"/>', b""))
    with pytest.raises(ValueError, match="independent devices"):
        api["repair"](
            data.replace(b'<pinref part="C" gate="G" pin="P"/>', b""),
            {k: {"Package": "K"} for k in "ABC"},
            {(k, "1"): "N" for k in "AB"},
            api["D"]("2"),
        )


def test_mixed_assignment_and_geometry_evidence_never_authorizes_repair():
    devices = {k: {"Package": "K"} for k in "ABC"}
    pads = {("A", "1"): "Z", ("B", "1"): "N", ("C", "1"): "N"}
    proof = api["diagnose_sheet"](sheet(), devices, pads)
    assert proof["assignments"] == [dict(terminal=("A", "1"), board="Z", schematic="N")]
    assert proof["faults"][0]["detached_marks"] == 1
    assert proof["missing"] == [(("B", "1"), ("C", "1"))] and not proof["unexpected"]
    with pytest.raises(ValueError, match="assignments"):
        api["repair"](sheet(), devices, pads, api["D"]("2"))
    fixed = sheet().replace(b'="9"', b'="10"')
    clean = api["diagnose_sheet"](fixed, devices, pads)
    assert not clean["faults"] and not clean["missing"]
    assert clean["unexpected"] == [(("A", "1"), ("B", "1")), (("A", "1"), ("C", "1"))]
    with pytest.raises(ValueError, match="inventory"):
        api["diagnose_sheet"](fixed, devices, {**pads, ("D", "1"): "N"})


def test_exact_library_identity_on_schematic():
    local = sheet().split(b"<libraries>")[1].split(b"</libraries>")[0]
    managed = local.replace(b'<library name="L">', b'<library name="L" urn="id">')
    data = sheet().replace(local, local.replace(b'package="K"', b'package="other"') + managed)
    assert len(repair(data.replace(b'library="L"', b'library="L" library_urn="id"'))[1]) == 2
    with pytest.raises(ValueError, match="package mismatch"):
        repair(data)
    with pytest.raises(ValueError, match="missing library identity"):
        repair(data.replace(b'library="L"', b'library="L" library_urn="unknown"'))


def test_disputed_touching_pins_report_membership_without_inventing_connectivity():
    scheme = api["ET"].fromstring(sheet())
    segment = scheme.find(".//segment")
    for element in list(segment):
        if element.tag != "pinref" or element.get("part") == "C":
            segment.remove(element)
    for inst in scheme.findall(".//instance"):
        if inst.get("part") in ("A", "B"):
            inst.set("x", "0")
            inst.set("y", "0")
    data = api["ET"].tostring(scheme)
    devices = {k: dict(Package="K") for k in "ABC"}
    a, b = ("A", "1"), ("B", "1")
    assert api["inspect_sheet"](data, devices, {a: "N", b: "N"})[0]["matched_pairs"] == 1
    contact = data.replace(
        b"</segment>",
        b'<junction x="0" y="0"/><wire layer="91" x1="0" y1="0" x2="0" y2="0"/></segment>',
    )
    assert api["inspect_sheet"](contact, devices, {a: "N", b: "N"})[0]["matched_pairs"] == 1
    assert not api["shortfalls"](contact, devices, {a: "N", b: "N"})
    disputed = api["diagnose_sheet"](contact, devices, {a: "N", b: "X"})
    assert disputed["uncertain_pairs"] == [(a, b)] and "missing" not in disputed
    assert not disputed["partial"]["unexpected"]
    with pytest.raises(ValueError, match="assignments"):
        api["repair"](contact, devices, {a: "N", b: "X"}, api["D"](".6"))
    for bad in (
        contact.replace(b'<junction x="0" y="0"/>', b""),
        contact.replace(b'x1="0"', b'x1="1"').replace(b'x2="0"', b'x2="1"'),
        contact.replace(b"</segment>", b'<wire layer="91" x1="0" y1="0" x2="0" y2="1"/></segment>'),
    ):
        with pytest.raises(ValueError, match="zero-length"):
            api["inspect_sheet"](bad, devices, {a: "N", b: "N"})
    changed = {a: "N", b: "P"}
    conflict = api["diagnose_sheet"](data, devices, changed)
    assert conflict["assignments"] == [dict(terminal=b, board="P", schematic="N")]
    assert conflict["unresolved"] == "unsupported segment without wires"
    assert conflict["uncertain_pairs"] == [(a, b)]
    assert not conflict["partial"]["unexpected"] and "unexpected" not in conflict
    with pytest.raises(ValueError, match="assignments"):
        api["repair"](data, devices, changed, api["D"]("0.6"))
    scheme.find(".//instance").set("x", "1")
    assert "partial" not in api["diagnose_sheet"](api["ET"].tostring(scheme), devices, changed)
    with pytest.raises(api["UnverifiedContact"]):
        api["diagnose_sheet"](api["ET"].tostring(scheme), devices, {a: "N", b: "N"})


@pytest.mark.parametrize(
    "condition", ["clear", "same_device", "loose", "label_only", "blocked", "too_far"]
)
def test_three_detached_arms_with_a_second_gap_on_the_way_to_a_device(condition):
    dec = api["D"]
    offset = dec("0.4")
    gap = dec("0.61") if condition == "too_far" else offset
    lines = [
        ((-10, 0), (-offset, 0)),
        ((offset, 0), (10, 0)),
        ((0, offset), (0, 5 - offset if condition == "loose" else 5)),
        ((0, 5 + gap), (0, 10)),
    ]
    pins = {("A", "1"): (-10, 0), ("B", "1"): (10, 0)}
    if condition != "label_only":
        pins[("A" if condition == "same_device" else "C", "2")] = (0, 10)
    if condition == "blocked":
        lines.append(((-1, dec("5.2")), (1, dec("5.2"))))
    segment = ("N", [0, 1, 2, 3], pins, {(0, 10)}, {(0, 0), (0, 5)})
    snapshot = (
        {"faults": [{"segment": 0}], "unexpected": []},
        lines,
        [segment],
        set(pins.values()),
    )
    original = lines.copy()
    if condition == "clear":
        assert api["plan"](snapshot, dec(".6")) == {
            0: ("x2", "-0.4", "0"),
            1: ("x1", "0.4", "0"),
            2: ("y1", "0.4", "0"),
            3: ("y1", "5.4", "5"),
        }
    else:
        with pytest.raises(ValueError):
            api["plan"](snapshot, dec(".6"))
    assert original == lines


def test_passive_bend_requires_two_clear_ends_and_no_crossing():
    bend = ((2, 0), (4, 2))
    left, right = ((0, 0), (2, 0)), ((4, 2), (6, 2))
    wires = [left, bend, right]
    check = api["check_bend"]
    check(wires, range(3), 1, set())
    assert api["contains"](bend, (3, 1)) and not api["contains"](bend, (3, 2))
    assert not api["intersects"](bend, ((2, 2), (3, 2)))
    for lines, reserved in [
        (wires, {(3, 1)}),
        (wires[:2], set()),
        (wires + [((3, 0), (3, 2))], set()),
        (wires + [((2, 0), (2, 2))], set()),
        ([left, ((2, 0), (5, 2)), right], set()),
    ]:
        with pytest.raises(ValueError):
            check(lines, range(len(lines)), 1, reserved)


def test_coincident_supply_requires_exact_network_and_no_third_pin():
    raw = (
        sheet()
        .replace(
            b"</symbols>",
            b'<symbol name="POWER"><pin name="N" x="0" y="0" direction="sup"/></symbol></symbols>',
        )
        .replace(
            b"</devicesets>",
            b'<deviceset name="POWER"><gates><gate name="G" symbol="POWER"/></gates>'
            b'<devices><device name=""/></devices></deviceset></devicesets>',
        )
        .replace(b"</parts>", b'<part name="P" library="L" deviceset="POWER" device=""/></parts>')
        .replace(b"</instances>", b'<instance part="P" gate="G" x="10" y="10"/></instances>')
        .replace(b"<segment>", b'<segment><pinref part="P" gate="G" pin="N"/>')
    )
    assert len(repair(raw)[1]) == 2
    with pytest.raises(ValueError, match="wrong supply"):
        repair(raw.replace(b'pin name="N"', b'pin name="Z"').replace(b'pin="N"', b'pin="Z"'))
    with pytest.raises(ValueError, match="floating junction"):
        repair(
            raw.replace(
                b'<symbol name="POWER">', b'<symbol name="POWER"><pin name="Z" x="0" y="0"/>'
            )
        )


def test_batch_xml_replay_checks_hash_and_disallows_neighbour_interference(monkeypatch):
    import importlib

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    batch = importlib.import_module("eagle_batch")
    data = sheet().replace(b'="9"', b'="10"')
    devices = {k: dict(Package="K") for k in "ABC"}
    source = (data, devices, {(k, "1"): "N" for k in "ABC"})
    replay = batch.Replay(source)
    record = batch.campaign.trial(*source, list(replay.tokens.values()))
    result = replay.replay([record], 2, None)
    assert result["transitions"] == {"recovered->recovered": 1}
    assert result["xml_checks"] == 1
    with pytest.raises(ValueError, match="hash mismatch"):
        replay.replay([dict(record, input_sha256="0" * 64)], 2, None)
    with pytest.raises(ValueError, match="dependent segments"):
        batch.isolation(
            [((0, 10), (10, 10)), ((10, 10), (10, 0))], [("N", [0]), ("M", [1])], replay.tokens
        )


def test_verified_joint_requires_remote_pad_for_label_and_distinct_lead_groups():
    entries = api["NetEntries"]()
    entries.add((0, 10))
    wires = [((-10, 0), (-1, 0)), ((1, 0), (10, 0)), ((0, 1), (0, 10))]
    pins = {("A", "1"): (-10, 0), ("B", "2"): (10, 0)}
    segment = ("N", [0, 1, 2], pins, entries, {(0, 0)})

    def valid():
        return api["board_arms"](wires, [{0}, {1}, {2}], segment, [0, 1, 2])

    entries.peers.add("C")
    assert not valid()
    entries.verified = True
    assert valid()
    entries.peers = {"A"}
    assert not valid()
    entries.supplies.update(entries)
    assert valid()
    pins["A", "2"] = pins.pop(("B", "2"))
    assert not valid()
    entries.peers = {"C"}
    assert valid()
    assert not api["board_arms"](wires, [{0, 1}, {2}], segment, [0, 1, 2])
    pins["A", "3"] = (0, 10)
    assert not valid()
    pins["B", "3"] = pins.pop(("A", "3"))
    assert valid()


def test_folded_pair_requires_independent_board_peer_and_no_foreign_contact():
    dec = api["D"]
    ends = {(0, 0), (20, 0)}
    pins = {("A", "1"): (0, 0), ("B", "1"): (20, 0)}
    entries = api["NetEntries"]()
    entries.add((10, 0))
    entries.label_count = 1
    entries.verified = entries.distinct_pins = True
    entries.owners = {"A", "B", "C"}
    entries.peers = {"C"}
    wires = [((0, 0), (dec("19.6"), 0)), ((dec("19.8"), 0), (17, 0))]
    segment = ("N", [0, 1], pins, entries, {(20, 0)})
    limit = dec("0.6")

    def plan(lines, pts):
        return api["plan"](
            ({"faults": [{"segment": 0}], "unexpected": []}, lines, [segment], pts), limit
        )

    assert plan(wires, ends) == {0: ("x2", "19.6", "20"), 1: ("x1", "19.8", "20")}
    for unsafe, points in [
        (wires + [((19, -1), (19, 1))], ends),
        (wires, ends | {(17, 0)}),
        ([wires[0], wires[1][::-1]], ends),
        ([wires[0], ((19, 0), (17, 0))], ends),
    ]:
        with pytest.raises(ValueError):
            plan(unsafe, points)
    entries.peers = {"A"}
    with pytest.raises(ValueError):
        plan(wires, ends)
    entries.peers = {"C"}
    entries.verified = False
    with pytest.raises(ValueError):
        plan(wires, ends)


def test_labelled_arms_require_explicit_cross_reference_or_separate_board_peers():
    entries = api["NetEntries"]()
    entries.verified = entries.distinct_pins = entries.local_pair = True
    entries.add((10, 0))
    entries.label_count = 1
    wires = [((-10, 0), (-1, 0)), ((10, 0), (1, 0)), ((0, 10), (0, 1))]
    pins = {("A", "1"): (-10, 0), ("B", "1"): (0, 10)}
    segment = ("N", [0, 1, 2], pins, entries, {(0, 0)})
    found = [(i, 1, int(i == 2), (0, 0)) for i in range(3)]

    def ok():
        return api["labelled_tee"](wires, segment, found, (0, 0))

    assert not ok()
    entries.xrefs.add((10, 0))
    assert ok()
    entries.local_pair = False
    assert not ok()
    entries.xrefs.clear()
    del pins["B", "1"]
    entries.add((0, 6))
    entries.label_count = 2
    entries.owners = {"A", "B", "C"}
    entries.peers = {"B"}
    entries.inline_peers = {"B"}
    assert not ok()
    entries.inline_peers = {"C"}
    assert ok()
    entries.label_count += 1
    assert not ok()
