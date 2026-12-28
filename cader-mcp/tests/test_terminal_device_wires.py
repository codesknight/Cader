"""Device tags, hidden locators and explicit wire pointers remain observations."""

import json

import pytest

ezdxf = pytest.importorskip("ezdxf")

from cader_mcp import (  # noqa: E402
    engineering,
    terminal_device_contacts,
    terminal_device_wires,
    terminal_geometry,
)
from cader_mcp.terminal_plan import review_blockers  # noqa: E402
from cader_mcp.terminal_review import multi_stem_followup, review  # noqa: E402

APP = "VIA_WD_WNPTR"


def _attribute(block, ref, tag, x, text, *, hidden=False):
    flags = {"flags": int(hidden)}
    definition = block.add_attdef(tag, (x, 0), dxfattribs=flags)
    where = ref.matrix44().transform(definition.dxf.insert)
    attr = ref.add_attrib(tag, text, where, dxfattribs=flags)
    attr.dxf.owner = ref.dxf.handle
    return attr


def _example():
    doc = ezdxf.new("R2018")
    doc.appids.add(APP)
    m = doc.modelspace()
    symbol = doc.blocks.new("DEVICE", base_point=(2, 0))
    symbol.add_line((0, 0), (4, 0))
    ref = m.add_blockref("DEVICE", (1, 0), dxfattribs={"xscale": 0.5, "yscale": 0.5})
    attrs = {}
    for name, x, val in [
        ("TAG1", 2, "-Q1"),
        ("TERM01", 1, "12"),
        ("TERM02", 3, "13"),
        ("X4TERM01", 0, "900"),
        ("X1TERM02", 4, "901"),
    ]:
        attrs[name] = _attribute(symbol, ref, name, x, val, hidden=name.startswith("X"))
    label = doc.blocks.new("LABEL")
    wire = m.add_blockref("LABEL", (5, 3))
    attrs["WIRENO"] = _attribute(label, wire, "WIRENO", 0, "72")
    lines = [m.add_line((0, 0), (-10, 0)), m.add_line((12, 0), (2, 0))]
    for line in lines:
        line.set_xdata(APP, [(1002, "{"), (1005, wire.dxf.handle), (1002, "}")])
    return doc, ref, attrs, wire, lines


def _read(doc):
    return review(doc, "a" * 64, "b" * 64)


@pytest.mark.parametrize("binary", [False, True])
def test_exact_snapshot_attributes_and_pointer_are_read_only(tmp_path, binary):
    doc, ref, attrs, wire, lines = _example()
    source = tmp_path / "input.dxf"
    doc.saveas(source, fmt="bin" if binary else "asc")
    sha = engineering.digest(source)
    engineering.build(source, tmp_path, sha, terminal_plan=True)
    out = tmp_path / "sheet-1"
    report = json.loads((out / "terminal-review.json").read_bytes())
    plan = json.loads((out / "terminal-plan.json").read_bytes())
    assert report["unresolved"] == [{"reason": "device_wire_review", "count": 2}]
    assert not report["candidates"] and not report["multi_stem_paths"]
    for i, item in enumerate(report["device_wire_links"]):
        tag = ("X4TERM01", "X1TERM02")[i]
        assert item == dict(
            scope="attribute_wire_pointer",
            insert=ref.dxf.handle,
            tag_attribute=attrs["TAG1"].dxf.handle,
            locator=attrs[tag].dxf.handle,
            locator_tag=tag,
            terminal_attribute=attrs[tag[2:]].dxf.handle,
            line=lines[i].dxf.handle,
            side=("start", "end")[i],
            wire_insert=wire.dxf.handle,
            wire_attribute=attrs["WIRENO"].dxf.handle,
            wire_occurrences=1,
            device_identity_verified=False,
            electrical_verified=False,
            write_authorized=False,
        )
    tasks = multi_stem_followup(report)
    assert "device_evidence_unverified" not in tasks
    assert tasks["device_wire_links"] == 2 and tasks["repeated_wire_labels"] == 0
    assert tasks["shared_wire_targets"] == 1 and tasks["shared_wire_links"] == 2
    assert tasks["markers"] == tasks["paths"] == 0
    assert (
        tasks["tasks"]
        == plan["tasks"]
        == [
            "check_device_register",
            "trace_shared_wire_references",
            "verify_endpoints_and_cores",
            "repeat_diagnosis",
        ]
    )
    assert plan["status"] == "needs_evidence" and plan["blockers"]["device_wire_review"] == 1
    assert not plan["write_authorized"] and not (out / "terminal-edits.json").exists()
    assert engineering.digest(source) == sha == engineering.digest(out / "drawing.dxf")
    assert review_blockers({**report, "unresolved": []}, [])["device_wire_review"] == 1


@pytest.mark.parametrize("same_pointer", [True, False])
@pytest.mark.parametrize("same_text", [True, False])
def test_shared_pointer_and_repeated_text_require_independent_checks(same_pointer, same_text):
    doc, _, _, _, lines = _example()
    second = doc.modelspace().add_blockref("LABEL", (20, 0))
    attr = second.add_attrib("WIRENO", "72" if same_text else "73", (20, 0))
    attr.dxf.owner = second.dxf.handle
    if not same_pointer:
        lines[1].set_xdata(APP, [(1002, "{"), (1005, second.dxf.handle), (1002, "}")])
    followup = multi_stem_followup(_read(doc))
    assert followup["device_wire_links"] == 2
    assert followup["shared_wire_targets"] == int(same_pointer)
    assert followup["shared_wire_links"] == (2 if same_pointer else 0)
    assert followup["repeated_wire_labels"] == (2 if same_text else 0)
    assert ("trace_shared_wire_references" in followup["tasks"]) is same_pointer
    assert ("compare_wire_labels" in followup["tasks"]) is same_text
    assert not followup["write_authorized"] and not followup["electrical_verified"]


def test_repeated_label_is_counted_without_following_a_nearer_unlinked_copy():
    doc, _, _, wire, _ = _example()
    second = doc.modelspace().add_blockref("LABEL", (0, 0))
    attr = second.add_attrib("WIRENO", "72", (0, 0))
    attr.dxf.owner = second.dxf.handle
    report = _read(doc)
    assert multi_stem_followup(report)["repeated_wire_labels"] == 2
    assert {v["wire_insert"] for v in report["device_wire_links"]} == {wire.dxf.handle}


@pytest.mark.parametrize("fault", ["attr_owner", "seqend_owner", "digest", "unbound_path"])
def test_raw_owners_cannot_be_repaired_by_loader_normalization(tmp_path, fault):
    doc, ref, attrs, wire, _ = _example()
    folder = tmp_path / "sheet-1"
    folder.mkdir()
    p = folder / "drawing.dxf"
    doc.saveas(p)
    if fault.endswith("_owner"):
        h = attrs["X4TERM01"].dxf.handle if fault == "attr_owner" else ref.seqend.dxf.handle
        raw = p.read_text(encoding="ascii")
        target = f"  5\n{h}\n330\n{ref.dxf.handle}\n"
        assert raw.count(target) == 1
        p.write_text(raw.replace(target, f"  5\n{h}\n330\n{wire.dxf.handle}\n"), encoding="ascii")
    loaded = ezdxf.readfile(p)
    expected = "f" * 64 if fault == "digest" else engineering.digest(p)
    path = folder / "another.dxf" if fault == "unbound_path" else p
    if path != p:
        path.write_bytes(p.read_bytes())
    result = review(loaded, expected, expected, source_path=path)
    assert "device_wire_links" not in result
    assert result["unresolved"] == [{"reason": "device_evidence_unverified"}]
    tasks = multi_stem_followup(result)
    assert tasks["markers"] == tasks["paths"] == 0 and tasks["device_evidence_unverified"]
    assert tasks["tasks"] == [
        "check_device_source",
        "verify_endpoints_and_cores",
        "repeat_diagnosis",
    ]


def _raw_change(path, entity, code, values, *, duplicate=False):
    """Change a physical record without letting the layout writer repair it."""
    tags = path.read_text(encoding="ascii").splitlines()
    h = entity.dxf.handle
    pos = next(i for i in range(0, len(tags), 2) if tags[i].strip() == "5" and tags[i + 1] == h)
    end = next(i for i in range(pos, len(tags), 2) if tags[i].strip() == "0")
    start = next(i for i in range(pos, end, 2) if tags[i].strip() == str(code))
    tags[start : start + (0 if duplicate else 2)] = values
    path.write_text("\n".join(tags) + "\n", encoding="ascii")


def _raw_observe(path):
    sha = engineering.digest(path)
    doc = ezdxf.readfile(path)
    result = review(doc, sha, sha, source_path=path)
    assert engineering.digest(path) == sha
    return result


def _mix_stems(doc):
    model = doc.modelspace()
    for i in range(6):
        x = -10 + 40 * i
        model.add_circle((x, 10), 2)
        model.add_text(str(i + 1), dxfattribs={"insert": (x, 10), "height": 2})
        model.add_line((x, 8), (x, 0))
        model.add_line((x, 12), (x, 18))


@pytest.mark.parametrize("binary", [True, False])
def test_mixed_wire_and_clue_may_share_an_insert_and_a_model_line(tmp_path, binary):
    doc, ref, attrs, _, lines = _example()
    attrs["TAG1"].dxf.text = "Q1"
    _mix_stems(doc)
    path = tmp_path / "sheet-1" / "drawing.dxf"
    path.parent.mkdir()
    doc.saveas(path, fmt="bin" if binary else "asc")
    report = _raw_observe(path)
    path = report["multi_stem_paths"][0]["paths"][0]
    (clue,) = path["device_clues"]
    first, _ = report["device_wire_links"]
    assert clue["path"] == [first["insert"]] == [ref.dxf.handle]
    assert clue["attribute"] == first["tag_attribute"]
    assert path["lines"][-1] == first["line"] == lines[0].dxf.handle
    assert clue["kind"] == "block_line_end" and clue["entity"] not in path["lines"]
    assert multi_stem_followup(report)["paths_with_device_clues"] == 1
    assert not report["write_authorized"]


@pytest.mark.parametrize(
    "fault",
    [
        "block",
        "endblk",
        "record",
        "model_record",
        "definition",
        "wire_definition",
        "attribute",
        "device",
        "block_line",
        "stem",
        "circle",
        "pointer",
        "duplicate_name",
        "duplicate_tag",
        "duplicate_position",
        "duplicate_anchor",
        "duplicate_hidden",
        "duplicate_owner",
    ],
)
def test_conflicting_raw_device_records_withhold_both_observations(tmp_path, fault):
    doc, ref, attrs, wire, lines = _example()
    attrs["TAG1"].dxf.text = "Q1"
    _mix_stems(doc)
    block = ref.block()
    definition = block.query("ATTDEF")[0]
    model = doc.modelspace()
    path = tmp_path / "sheet-1" / "drawing.dxf"
    path.parent.mkdir()
    doc.saveas(path)
    wrong = wire.block().block_record_handle
    if fault.startswith("duplicate_"):
        target, tags = {
            "duplicate_name": (ref, ["  2", "OTHER"]),
            "duplicate_tag": (definition, ["  2", "OTHER"]),
            "duplicate_position": (attrs["X4TERM01"], [" 10", "9", " 20", "0", " 30", "0"]),
            "duplicate_anchor": (lines[0], [" 10", "9", " 20", "0", " 30", "0"]),
            "duplicate_hidden": (attrs["X4TERM01"], [" 70", "0"]),
            "duplicate_owner": (definition, ["330", wrong]),
        }[fault]
        _raw_change(path, target, int(tags[0]), tags, duplicate=True)
    else:
        target = {
            "block": block.block,
            "endblk": block.endblk,
            "record": block.block_record,
            "model_record": model.block_record,
            "definition": definition,
            "wire_definition": wire.block().query("ATTDEF")[0],
            "attribute": attrs["TAG1"],
            "device": ref,
            "block_line": block.query("LINE")[0],
            "stem": model.query("LINE")[2],
            "circle": model.query("CIRCLE")[0],
            "pointer": lines[0],
        }[fault]
        # Keep each bad owner a real handle. Ownership is not a type check alone.
        if fault == "wire_definition":
            wrong = block.block_record_handle
        _raw_change(path, target, 330, ["330", wrong])
    report = _raw_observe(path)
    assert "device_wire_links" not in report
    assert review_blockers(report, [])["device_evidence_unverified"] == 1
    summary = multi_stem_followup(report)
    assert summary["device_evidence_unverified"] and summary["tasks"][0] == "check_device_source"
    assert not summary["paths_with_device_clues"] and summary["incomplete_device_scans"] == 1
    assert "check_device_register" in summary["tasks"] and not summary["write_authorized"]


def test_bad_block_record_cannot_unblock_an_unrelated_geometric_candidate(tmp_path):
    doc, ref, _, wire, _ = _example()
    model = doc.modelspace()
    for i in range(6):
        x = 50 + i * 5
        model.add_circle((x, 0), 1)
        model.add_text(str(i + 1), dxfattribs={"height": 1, "insert": (x, 0)})
        model.add_line((x, 3 if i == 0 else 1), (x, 8))
    source = tmp_path / "input.dxf"
    doc.saveas(source)
    _raw_change(source, ref.block().block_record, 330, ["330", wire.block().block_record_handle])
    sha = engineering.digest(source)
    engineering.build(source, tmp_path, sha, terminal_plan=True)
    out = tmp_path / "sheet-1"
    report = json.loads((out / "terminal-review.json").read_bytes())
    plan = json.loads((out / "terminal-plan.json").read_bytes())
    assert len(report["candidates"]) == 1 and report["status"] == "review"
    tasks = multi_stem_followup(report)
    assert not report["multi_stem_paths"] and tasks["device_evidence_unverified"]
    assert tasks["tasks"] == plan["tasks"] and tasks["tasks"][0] == "check_device_source"
    assert plan["status"] == "needs_evidence" and not plan["write_authorized"]
    assert plan["blockers"] == {"device_evidence_unverified": 1}
    assert not (out / "terminal-edits.json").exists()
    assert engineering.digest(source) == sha


def test_an_unbound_file_is_not_a_memory_only_observation(tmp_path):
    doc, _, _, _, _ = _example()
    source = tmp_path / "sheet-1" / "drawing.dxf"
    source.parent.mkdir()
    doc.saveas(source)
    loaded = ezdxf.readfile(source)
    sha = engineering.digest(source)
    report = review(loaded, sha, sha)
    assert report["unresolved"] == [{"reason": "device_evidence_unverified"}]
    assert not report.get("device_wire_links")
    _, lines, _ = terminal_geometry.primitives(loaded)
    assert not terminal_device_wires.device_wire_links(loaded, lines, dxf_sha256=sha)
    assert (
        len(
            terminal_device_wires.device_wire_links(
                loaded, lines, source_path=source, dxf_sha256=sha
            )
        )
        == 2
    )


def test_unverified_colocated_placement_cannot_make_the_remaining_clue_unique(tmp_path):
    doc = ezdxf.new("R2018")
    _mix_stems(doc)
    doc.blocks.new("PIN")
    for name in ("Q1", "Q2"):
        ref = doc.modelspace().add_blockref("PIN", (-10, 0))
        attr = ref.add_attrib("DEVICE", name, (-10, 0))
        attr.dxf.owner = ref.dxf.handle
    path = tmp_path / "sheet-1" / "drawing.dxf"
    path.parent.mkdir()
    doc.saveas(path)
    first = _raw_observe(path)["multi_stem_paths"][0]["paths"][0]
    assert len(first["device_clues"]) == 2
    _raw_change(path, attr, 330, ["330", doc.modelspace().block_record_handle])
    report = _raw_observe(path)
    first = report["multi_stem_paths"][0]["paths"][0]
    assert not first["device_clues"] and first["device_scan_incomplete"]
    assert review_blockers(report, [])["device_evidence_unverified"] == 1


@pytest.mark.parametrize("fault", [None, "child", "stroke", "attribute"])
def test_nested_clue_uses_the_actual_parent_and_block_record(tmp_path, fault):
    doc = ezdxf.new("R2018")
    model = doc.modelspace()
    _mix_stems(doc)
    stroke = doc.blocks.new("PIN").add_line((1, 0), (1.5, 0))
    group = doc.blocks.new("GROUP")
    child = group.add_blockref("PIN", (1, 0))
    tag = child.add_attrib("DEVICE", "QF1", (3, 0))
    tag.dxf.owner = child.dxf.handle
    parent = model.add_blockref("GROUP", (-10, -4), dxfattribs={"rotation": 90, "xscale": 2})
    model.add_blockref("GROUP", (700, 900))
    path = tmp_path / "sheet-1" / "drawing.dxf"
    path.parent.mkdir()
    doc.saveas(path)
    if fault:
        target = {"child": child, "stroke": stroke, "attribute": tag}[fault]
        _raw_change(path, target, 330, ["330", model.block_record_handle])
    report = _raw_observe(path)
    result = report["multi_stem_paths"][0]["paths"][0]
    if fault:
        assert not result["device_clues"] and result["device_scan_incomplete"]
        assert review_blockers(report, [])["device_evidence_unverified"] == 1
    else:
        (clue,) = result["device_clues"]
        assert clue["path"] == [parent.dxf.handle, child.dxf.handle]
        assert clue["attribute"] == tag.dxf.handle and clue["entity"] == stroke.dxf.handle
        assert clue["occurrences"] == 2


def _pointer_line(doc, wire, a, b):
    line = doc.modelspace().add_line(a, b)
    line.set_xdata(APP, [(1002, "{"), (1005, wire.dxf.handle), (1002, "}")])
    return line


def _second_device(ref, wire, dx, dy, name="Q2"):
    doc = ref.doc
    other = doc.modelspace().add_blockref(
        "DEVICE", (1 + dx, dy), dxfattribs={"xscale": 0.5, "yscale": 0.5}
    )
    for attr in ref.attribs:
        tag = attr.dxf.tag
        value = name if tag == "TAG1" else attr.dxf.text
        copy = other.add_attrib(tag, value, attr.dxf.insert + (dx, dy, 0))
        copy.dxf.flags = attr.dxf.flags
        copy.dxf.owner = other.dxf.handle
    # Left-hand placement uses its right port. Others use their left port.
    x = dx + 2 if dx < 0 else dx
    return _pointer_line(doc, wire, (x, dy), (-10, dy))


@pytest.mark.parametrize("binary", [False, True])
def test_pointer_contacts_are_exact_far_end_observations_only(tmp_path, binary):
    doc, _, _, wire, lines = _example()
    first = _pointer_line(doc, wire, (-10, -5), (-10, 5))
    second = _pointer_line(doc, wire, (12, 8), (12, 0))
    assert "device_wire_contacts" not in _read(doc)  # No bound original.
    source = tmp_path / "source.dxf"
    doc.saveas(source, fmt="bin" if binary else "asc")
    sha = engineering.digest(source)
    result = engineering.build(source, tmp_path, sha, terminal_plan=True)
    root = tmp_path / "sheet-1"
    report = json.loads((root / "terminal-review.json").read_bytes())
    followup = result["sheets"][0]["route"]["terminal_followup"]
    assert followup == multi_stem_followup(report)
    plan = json.loads((root / "terminal-plan.json").read_bytes())
    assert report["device_wire_contacts"] == [
        dict(
            scope="same_pointer_line_geometry",
            line=line.dxf.handle,
            far_side=far,
            other=peer.dxf.handle,
            other_side=side,
            wire_insert=wire.dxf.handle,
            device_identity_verified=False,
            electrical_verified=False,
            write_authorized=False,
        )
        for line, far, peer, side in (
            (lines[0], "end", first, "interior"),
            (lines[1], "start", second, "end"),
        )
    ]
    assert followup["device_wire_contacts"] == followup["device_wire_links"] == 2
    assert followup["wire_interior_contacts"] == followup["wire_endpoint_contacts"] == 1
    assert (
        followup["tasks"]
        == plan["tasks"]
        == [
            "check_device_register",
            "check_wire_contacts",
            "trace_shared_wire_references",
            "verify_endpoints_and_cores",
            "repeat_diagnosis",
        ]
    )
    assert plan["status"] == "needs_evidence" and not plan["write_authorized"]
    assert plan["blockers"]["device_wire_review"] == 1
    assert not (root / "terminal-edits.json").exists() and engineering.digest(source) == sha


@pytest.mark.parametrize("conflict", [False, True])
def test_shared_carrier_preserves_separate_anchors_but_rejects_a_contested_end(tmp_path, conflict):
    doc, ref, _, wire, lines = _example()
    other = _pointer_line(doc, wire, (-10, 0), (-10, 20))
    high = _second_device(ref, wire, 0, 5)
    top = _second_device(ref, wire, 0, 10, "Q3")
    if conflict:
        _second_device(ref, wire, -22, 0, "Q4")
    path = tmp_path / "sheet-1" / "drawing.dxf"
    path.parent.mkdir()
    doc.saveas(path)
    report = _raw_observe(path)
    assert len(report["device_wire_links"]) == 4 + int(conflict)
    hits = report["device_wire_contacts"]
    assert {h["other"] for h in hits} == {other.dxf.handle}
    expected = {high.dxf.handle: "interior", top.dxf.handle: "interior"}
    if not conflict:
        expected[lines[0].dxf.handle] = "start"
    assert {h["line"]: h["other_side"] for h in hits} == expected
    tasks = multi_stem_followup(report)
    assert tasks["wire_endpoint_contacts"] == int(not conflict)
    assert tasks["wire_interior_contacts"] == 2 and not tasks["electrical_verified"]


@pytest.mark.parametrize(
    "fault",
    [
        "hidden",
        "other_layer",
        "unlabelled",
        "same_text_other_insert",
        "invalid_pointer",
        "ambiguous",
        "hidden_competitor",
        "other_layer_competitor",
        "near_competitor",
        "source_overlap",
        "carrier_overlap",
        "collinear",
        "slanted",
        "outside_segment",
        "inside_but_near_end",
        "almost_touching",
        "elevated",
        "thick",
        "nonplanar",
        "paper",
        "budget",
        "coarse_grid",
        "owner",
        "duplicate_point",
        "duplicate_owner",
        "duplicate_visibility",
        "duplicate_pointer",
        "duplicate_layer_visibility",
        "duplicate_layer_flags",
    ],
)
def test_inconclusive_remote_geometry_withholds_only_optional_evidence(
    tmp_path, monkeypatch, fault
):
    doc, _, _, wire, _ = _example()
    model = doc.modelspace()
    doc.layers.add("other")
    peer = _pointer_line(doc, wire, (-10, -10), (-10, 10))
    if fault == "hidden":
        peer.dxf.invisible = 1
    elif fault == "other_layer":
        peer.dxf.layer = "other"
    elif fault == "unlabelled":
        peer.discard_xdata(APP)
    elif fault == "same_text_other_insert":
        copy = model.add_blockref("LABEL", (70, 70))
        attr = copy.add_attrib("WIRENO", "72", (70, 70))
        attr.dxf.owner = copy.dxf.handle
        peer.set_xdata(APP, [(1002, "{"), (1005, copy.dxf.handle), (1002, "}")])
    elif fault == "invalid_pointer":
        peer.set_xdata(APP, [(1005, wire.dxf.handle)])
    elif fault == "ambiguous":
        _pointer_line(doc, wire, (-10, 0), (-20, 12))
    elif fault == "hidden_competitor":
        model.add_line((-10, 0), (-20, 12)).dxf.invisible = 1
    elif fault == "other_layer_competitor":
        model.add_line((-10, 0), (-20, 12)).dxf.layer = "other"
    elif fault == "near_competitor":
        model.add_line((-10, 1e-9), (-20, 12))
    elif fault == "source_overlap":
        model.add_line((-8, 0), (-4, 0))
    elif fault == "carrier_overlap":
        model.add_line((-10, 6), (-10, 8))
    elif fault == "collinear":
        peer.dxf.start, peer.dxf.end = (-10, 0), (-20, 0)
    elif fault == "slanted":
        peer.dxf.start = (-10 + 1e-9, -10)
    elif fault == "outside_segment":
        peer.dxf.start = (-10, 1e-9)
    elif fault == "inside_but_near_end":
        peer.dxf.start = (-10, -1e-9)
    elif fault == "almost_touching":
        peer.dxf.start, peer.dxf.end = (-10 + 1e-9, -10), (-10 + 1e-9, 10)
    elif fault == "elevated":
        peer.dxf.start = (-10, -10, 3)
    elif fault == "thick":
        peer.dxf.thickness = 1
    elif fault == "nonplanar":
        peer.dxf.extrusion = (0, 1, 0)
    elif fault == "paper":
        model.move_to_layout(peer, doc.layout())
    elif fault == "budget":
        monkeypatch.setattr(terminal_device_contacts, "_MAX_COMPARISONS", 1)
    elif fault == "coarse_grid":
        model.add_line((1e12, 3), (1e12, 4))
    path = tmp_path / "sheet-1" / "drawing.dxf"
    path.parent.mkdir()
    doc.saveas(path)
    if fault in ("owner", "duplicate_owner"):
        wrong = wire.block().block_record_handle
        _raw_change(path, peer, 330, ["330", wrong], duplicate=fault == "duplicate_owner")
    elif fault == "duplicate_point":
        _raw_change(path, peer, 10, [" 10", "1", " 20", "1", " 30", "0"], duplicate=True)
    elif fault == "duplicate_visibility":
        _raw_change(path, peer, 8, [" 60", "1", " 60", "0"], duplicate=True)
    elif fault == "duplicate_pointer":
        tags = ["1001", APP, "1002", "{", "1005", wire.dxf.handle, "1002", "}"]
        _raw_change(path, peer, 1001, tags, duplicate=True)
    elif fault == "duplicate_layer_visibility":
        _raw_change(path, doc.layers.get("0"), 62, [" 62", "-7"], duplicate=True)
    elif fault == "duplicate_layer_flags":
        _raw_change(path, doc.layers.get("0"), 70, [" 70", "1"], duplicate=True)
    report = _raw_observe(path)
    assert len(report["device_wire_links"]) == 2 and "device_wire_contacts" not in report
    tasks = multi_stem_followup(report)
    assert "device_wire_contacts" not in tasks and "check_wire_contacts" not in tasks["tasks"]
    assert review_blockers(report, []) == {"device_wire_review": 1}


def test_raw_competitor_missing_from_model_view_still_blocks_contact(tmp_path):
    doc, _, _, wire, _ = _example()
    _pointer_line(doc, wire, (-10, -5), (-10, 5))
    competing = doc.modelspace().add_line((-10, 0), (-20, -5))
    path = tmp_path / "sheet-1" / "drawing.dxf"
    path.parent.mkdir()
    doc.saveas(path)
    sha = engineering.digest(path)
    loaded = ezdxf.readfile(path)
    loaded.modelspace().delete_entity(loaded.entitydb[competing.dxf.handle])
    report = review(loaded, sha, sha, source_path=path)
    assert "device_wire_contacts" not in report and len(report["device_wire_links"]) == 2
    assert engineering.digest(path) == sha


def test_paper_line_and_distant_hidden_line_do_not_compete_in_model_space(tmp_path):
    doc, _, _, wire, _ = _example()
    _pointer_line(doc, wire, (-10, 0), (-10, 12))
    doc.layout().add_line((-10, 0), (-10, 5))
    doc.modelspace().add_line((40, 2), (40, 15)).dxf.invisible = 1
    path = tmp_path / "sheet-1" / "drawing.dxf"
    path.parent.mkdir()
    doc.saveas(path)
    result = multi_stem_followup(_raw_observe(path))
    assert result["device_wire_contacts"] == result["wire_endpoint_contacts"] == 1
    assert result["wire_interior_contacts"] == 0


def test_valid_device_evidence_blocks_an_independent_geometric_candidate():
    doc, _, _, _, _ = _example()
    model = doc.modelspace()
    for i in range(6):
        x = 50 + i * 5
        model.add_circle((x, 0), 1)
        model.add_text(str(i + 1), dxfattribs={"height": 1, "insert": (x, 0)})
        model.add_line((x, 3 if i == 0 else 1), (x, 8))
    report = _read(doc)
    assert len(report["candidates"]) == 1
    assert review_blockers(report, []) == {"device_wire_review": 1}
    assert not report["write_authorized"]


@pytest.mark.parametrize(
    "change",
    [
        "duplicate_tag",
        "duplicate_device",
        "duplicate_definition",
        "missing_terminal",
        "empty_terminal",
        "equal_terminals",
        "hidden_label",
        "visible_locator",
        "unicode_label",
        "wrong_locator_owner",
        "wrong_definition_owner",
        "wrong_wire_owner",
        "wrong_tag_position",
        "wrong_definition_position",
        "missing_wire_number",
        "wire_target_paper",
        "moved_device",
        "array",
        "rotation",
        "reflection",
        "missing_app",
        "budget",
    ],
)
def test_unproven_device_or_wire_is_not_reported(change, monkeypatch):
    doc, ref, attrs, wire, lines = _example()
    if change == "duplicate_tag":
        ref.add_attrib("TAG1", "-Q2", (1, 0))
    if change == "duplicate_device":
        doc.modelspace().add_blockref("DEVICE", (40, 0)).add_attrib("TAG1", "-Q1", (40, 0))
    if change == "duplicate_definition":
        ref.block().add_attdef("TAG1", (1, 0))
    if change == "missing_terminal":
        ref.delete_attrib("TERM02")
    if change == "empty_terminal":
        attrs["TERM02"].dxf.text = ""
    if change == "equal_terminals":
        attrs["TERM02"].dxf.text = attrs["TERM01"].dxf.text
    if change == "hidden_label":
        attrs["TAG1"].dxf.flags = 1
    if change == "visible_locator":
        attrs["X1TERM02"].dxf.flags = 0
    if change == "unicode_label":
        attrs["TERM01"].dxf.text = "１２"
    if change == "wrong_locator_owner":
        attrs["X4TERM01"].dxf.owner = wire.dxf.handle
    if change == "wrong_definition_owner":
        ref.block().query("ATTDEF")[0].dxf.owner = wire.block().block_record_handle
    if change == "wrong_wire_owner":
        attrs["WIRENO"].dxf.owner = ref.dxf.handle
    if change == "wrong_tag_position":
        attrs["TAG1"].dxf.insert = (19, 0, 0)
    if change == "wrong_definition_position":
        ref.block().query("ATTDEF")[0].dxf.insert = (0.1, 0)
    if change == "missing_wire_number":
        attrs["WIRENO"].dxf.text = ""
    if change == "wire_target_paper":
        doc.modelspace().move_to_layout(wire, doc.layout())
    if change == "moved_device":
        ref.dxf.insert = (1, 0, 1)
    if change == "array":
        ref.dxf.column_count = 2
    if change == "rotation":
        ref.dxf.rotation = 90
    if change == "reflection":
        ref.dxf.xscale = -0.5
    if change == "missing_app":
        doc.appids.remove(APP)
    if change == "budget":
        monkeypatch.setattr(terminal_device_wires, "_MAX_COMPARISONS", 1)
    report = _read(doc)
    assert not report.get("device_wire_links") and multi_stem_followup(report) is None
    assert report["unresolved"] == [{"reason": "no_supported_terminal_evidence"}]


@pytest.mark.parametrize(
    "change",
    [
        "missing",
        "wrong_handle",
        "wrong_code",
        "multiple_pointers",
        "wrong_side",
        "interior",
        "ambiguous",
        "crosses",
        "hidden",
        "paper",
        "thick",
        "wrong_owner",
    ],
)
def test_one_bad_line_does_not_fabricate_a_second_chain(change):
    doc, ref, _, wire, (line, other) = _example()
    model = doc.modelspace()
    if change == "missing":
        line.discard_xdata(APP)
    if change == "wrong_handle":
        line.set_xdata(APP, [(1002, "{"), (1005, ref.dxf.handle), (1002, "}")])
    if change == "wrong_code":
        line.set_xdata(APP, [(1002, "{"), (1000, wire.dxf.handle), (1002, "}")])
    if change == "multiple_pointers":
        ptr = (1005, wire.dxf.handle)
        line.set_xdata(APP, [(1002, "{"), ptr, ptr, (1002, "}")])
    if change == "wrong_side":
        line.dxf.end = (1, 0)
    if change == "interior":
        line.dxf.start = (1, 0)
    if change == "ambiguous":
        model.add_line((0, 0), (0, 10))
    if change == "crosses":
        model.add_line((0, -5), (0, 5))
    if change == "hidden":
        line.dxf.invisible = 1
    if change == "paper":
        model.move_to_layout(line, doc.layout())
    if change == "thick":
        line.dxf.thickness = 1
    if change == "wrong_owner":
        line.dxf.owner = ref.dxf.handle
    report = _read(doc)
    (only,) = report["device_wire_links"]
    assert only["line"] == other.dxf.handle and not only["write_authorized"]
