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
