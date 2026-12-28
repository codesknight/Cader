"""Offline identities, physical inventory, and mixed rejection on tiny public fixtures."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def fixture_api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_holdout")


def board(markup, *, name="U", urn='library_urn="urn:1"'):
    return f"""<eagle><drawing><board>
    <libraries>
      <library name="L"><packages><package name="S"><pad name="1"/></package></packages></library>
      <library name="L" urn="urn:1"><packages>
        <package name="S">{markup}</package></packages></library>
    </libraries>
    <elements>
      <element name="U" package="S" library="L" value="10k"/>
      <element name="M" package="S" library="L" {urn} value="label"/>
    </elements>
    <signals><signal name="N"><contactref element="{name}" pad="1"/></signal></signals>
    </board></drawing></eagle>""".encode()


@pytest.mark.parametrize("layer", ["21", "22"])
def test_only_pure_silkscreen_can_be_omitted(fixture_api, layer):
    data = board(f'<description>art</description><polygon layer="{layer}"/>')
    dev, pads, graphics = fixture_api.reference(data)
    assert graphics == ["M"] and set(dev) == {"U", "M"} and pads == {("U", "1"): "N"}
    with pytest.raises(ValueError, match="connected graphic"):
        fixture_api.reference(board('<circle layer="21"/>', name="M"))


def test_documentation_only_annotation_cannot_hide_a_contact(fixture_api):
    xml = board('<text layer="51">Instructions</text><wire layer="51"/>')
    no_value = xml.replace(b'value="label"', b'value=""')
    assert fixture_api.reference(no_value)[2] == ["M"]
    for changed in (
        xml,
        no_value.replace(b"<wire", b'<pad name="2"/><wire'),
        no_value.replace(b"51", b"1"),
    ):
        assert not fixture_api.reference(changed)[2]


def test_predict_without_board_and_report_each_assignment_error(fixture_api):
    sample = importlib.import_module("test_schematic_joint").sheet()
    prediction = fixture_api.predict(sample)
    assert prediction[1] == {(n, "1"): "N" for n in "ABC"}
    devices = {"A": {"Package": "other"}, "B": {"Package": "K"}, "D": {"Package": "K"}}
    pads = {("A", "1"): "P", ("B", "1"): "N", ("D", "1"): "N"}
    diff = fixture_api.compare_prediction(prediction, devices, pads)
    assert len(diff) == 6 and all(v == 1 for v in diff.values())


def frozen_pair(api, folder, name, *, duplicate=False, sch=None):
    if sch is None:
        sch = importlib.import_module("test_schematic_joint").sheet().replace(b'="9"', b'="10"')
    elements = "".join(f'<element name="{k}" package="K" library="L" value=""/>' for k in "ABC")
    refs = "".join(f'<contactref element="{k}" pad="1"/>' for k in ("ABCA" if duplicate else "ABC"))
    pcb = f"""<eagle><drawing><board><libraries><library name="L"><packages>
    <package name="K"><pad name="1"/></package></packages></library></libraries>
    <elements>{elements}</elements><signals><signal name="N">{refs}</signal></signals>
    </board></drawing></eagle>""".encode()
    (folder / (name + ".sch")).write_bytes(sch)
    (folder / (name + ".brd")).write_bytes(pcb)
    return api.sha(sch), api.sha(pcb)


def test_duplicate_board_pad_isolated_after_all_predictions(fixture_api, tmp_path, monkeypatch):
    api = fixture_api
    cases = {
        "bad": frozen_pair(api, tmp_path, "bad", duplicate=True),
        "ok": frozen_pair(api, tmp_path, "ok"),
    }
    with pytest.raises(ValueError, match="bad pad assignment"):
        list(api.inputs(tmp_path, cases))
    reads = []
    read = api.read

    def track(path):
        reads.append(path.name)
        return read(path)

    monkeypatch.setattr(api, "read", track)
    report = api.measure(tmp_path, cases, predict_first=True)
    assert reads[:2] == ["bad.sch", "ok.sch"]
    assert report["bad"] == {"status": "unsupported", "reason": "bad pad assignment"}
    assert report["ok"]["status"] == "checked" and not any(report["ok"]["comparison"].values())
    assert report["ok"]["recovered"] == len(report["ok"]["trials"]) == 1


@pytest.mark.parametrize("ext", [".sch", ".brd"])
def test_missing_or_changed_input_always_fails_batch(fixture_api, tmp_path, ext):
    api = fixture_api
    cases = {"bad": frozen_pair(api, tmp_path, "bad", sch=b"<broken/>")}
    path = tmp_path / ("bad" + ext)
    path.write_bytes(b"<changed/>")
    with pytest.raises(ValueError, match="unfrozen input"):
        api.measure(tmp_path, cases, predict_first=True)
    path.unlink()
    with pytest.raises(ValueError, match="invalid local input"):
        api.measure(tmp_path, cases, predict_first=True)


def test_incorrect_recovery_always_fails_batch(fixture_api, tmp_path, monkeypatch):
    api = fixture_api
    cases = {"ok": frozen_pair(api, tmp_path, "ok")}

    def incorrect(*args):
        raise ValueError("incorrect recovery")

    monkeypatch.setattr(api, "pair_matrix", incorrect)
    with pytest.raises(ValueError, match="incorrect recovery"):
        api.measure(tmp_path, cases)


@pytest.mark.parametrize(
    "value,expected", [("3.3V", "3.3V"), ("0V", "VCC"), ("GND", "VCC"), ("3V3", "VCC")]
)
def test_supply_override_scoped_to_positive_voltage(fixture_api, value, expected):
    scheme = fixture_api.ET.fromstring(
        f'<schematic><parts><part name="A" deviceset="VCC" value="{value}"/></parts></schematic>'
    )
    vcc = ("A", "G", "VCC")
    gnd = ("A", "G", "GND")
    assert fixture_api.supply_names(scheme, {vcc, gnd}) == {vcc: expected, gnd: "GND"}


@pytest.mark.parametrize(
    "shape",
    [
        '<polygon layer="1"/>',
        '<wire layer="16"/>',
        '<polygon layer="21"/><pad name="1"/>',
        '<circle layer="22"/><hole/>',
        "<text/>",
        "<description/>",
        "",
    ],
)
def test_pad_copper_hole_and_unknown_content_stay_in_inventory(fixture_api, shape):
    for data in (board(shape), board(shape).replace(b'value="label"', b'value=""')):
        assert not fixture_api.reference(data)[2]


def test_no_fallback_for_duplicate_or_foreign_libraries(fixture_api):
    data = board('<circle layer="21"/>')
    with pytest.raises(ValueError, match="duplicate library identity"):
        fixture_api.reference(data.replace(b' urn="urn:1"', b""))
    with pytest.raises(ValueError, match="missing library identity"):
        fixture_api.reference(data.replace(b'library_urn="urn:1"', b'library_urn="urn:2"'))
    assert not fixture_api.reference(data.replace(b'library_urn="urn:1"', b""))[2]


def test_campaign_sample_never_selects_two_ends_of_one_wire(fixture_api):
    campaign = importlib.import_module("eagle_campaign")
    options = {"A": [(1, "x1"), (1, "x2"), (2, "y2")], "B": [(3, "x1"), (4, "x1")]}
    groups = list(campaign.cases(options, 3, None))
    assert len(groups) == 7 and all(len({w for _, w, _ in g}) == 3 for g in groups)
    subset = list(campaign.cases(options, 3, 4))
    assert len(set(subset)) == 4 and set(subset) <= set(groups)
    assert list(campaign.cases(options, 3, 4)) == subset


def test_exhaustive_population_checks_damage_and_distinct_wires(fixture_api):
    audit = importlib.import_module("eagle_audit")
    sheet = audit.sheet
    data = b"""<eagle><drawing><schematic><sheets><sheet><nets><net><segment>
<wire x1="0" y1="0" x2="4" y2="0" layer="91"/>
<wire x1="4" y1="0" x2="4" y2="4" layer="91"/>
<wire x1="4" y1="4" x2="0" y2="4" layer="91"/>
</segment></net></nets></sheet></sheets></schematic></drawing></eagle>"""
    options = {
        "N": [(0, ("x1", "0", "1")), (0, ("x2", "4", "3")), (1, ("y1", "0", "1"))],
        "M": [(2, ("x1", "4", "3"))],
    }
    pop = audit.Population(data, options)

    def trial(group):
        edits = {i: edit for _, i, edit in group}
        return dict(
            input_sha256=sheet.sha(sheet.patch(data, edits)),
            changes=[(i, e[0]) for i, e in edits.items()],
            nets=len({n for n, _, _ in group}),
            status="recovered",
            missing=1,
        )

    def cases(sample=None):
        return [trial(g) for g in audit.eagle_campaign.cases(options, 2, sample)]

    rows = cases()
    assert pop.counts[2:4] == [5, 2]
    result = audit.check_group(pop, 2, None, rows)
    assert result["tested"] == 5 and result["by_nets"][1]["recovered"] == 2
    assert audit.check_group(pop, 2, 2, cases(2))["tested"] == 2
    with pytest.raises(ValueError, match="different sample"):
        audit.check_group(pop, 2, 2, [r for r in rows if r not in cases(2)][:2])
    with pytest.raises(ValueError, match="duplicate case"):
        audit.check_group(pop, 2, None, rows[:-1] + rows[:1])
    with pytest.raises(ValueError, match="incomplete"):
        audit.check_group(pop, 2, None, rows[:-1])
    for change in [
        dict(nets=5),
        dict(input_sha256="0" * 64),
        dict(status="wrong"),
        dict(status="refused"),
        dict(changes=[(0, "x1"), (0, "x2")]),
    ]:
        with pytest.raises(ValueError):
            audit.check_group(pop, 2, None, [{**rows[0], **change}, *rows[1:]])


def test_mixed_failure_does_not_invent_continuity(fixture_api, monkeypatch):
    api = importlib.import_module("eagle_disagreements")
    a, b = ("A", "1"), ("B", "1")
    pads = {a: "T1", b: "T2"}

    def reject(*args):
        raise ValueError("schematic pad assignments disagree with board")

    conflicts = [
        dict(terminal=a, board="T2", schematic="T1"),
        dict(terminal=b, board="T1", schematic="T2"),
    ]

    def unsupported(*args):
        return dict(assignments=conflicts, unresolved="unsupported segment without wires")

    monkeypatch.setattr(api.sheet, "repair", reject)
    monkeypatch.setattr(api.sheet, "diagnose_sheet", unsupported)
    row = api.disagree(b"", {}, pads, {}, a, b)
    assert row == dict(
        repair="refused", unresolved="unsupported segment without wires", assignments=conflicts
    )
    monkeypatch.setattr(api.sheet, "diagnose_sheet", reject)
    with pytest.raises(ValueError, match="assignments"):
        api.disagree(b"", {}, pads, {}, a, b)
    monkeypatch.setattr(api.sheet, "repair", lambda *args: None)
    with pytest.raises(AssertionError, match="ignored"):
        api.disagree(b"", {}, pads, {}, a, b)


def test_inventory_rejects_missing_extra_and_wrong_value(fixture_api):
    api = importlib.import_module("eagle_disagreements")
    fixture = importlib.import_module("test_schematic_joint")
    source = (
        fixture.sheet()
        .replace(b'="9"', b'="10"')
        .replace(b'name="A" library', b'name="A" value="R1" library')
    )
    devices = {k: {"Package": "K", "Value": "R1" if k == "A" else "R2"} for k in "ABC"}
    original = {k: dict(v) for k, v in devices.items()}
    rows = list(api.check_inventory(source, devices, {(k, "1"): "N" for k in devices}))
    assert devices == original
    assert [r["case"] for r in rows if r["status"] == "refused"] == [
        "absent",
        "Value",
        "absent",
        "absent",
        "extra",
    ]
    assert [r["reference"] for r in rows if r["status"] == "not_declared"] == ["B", "C"]
    assert sum(r["status"] == "no_contrast" for r in rows) == 3
