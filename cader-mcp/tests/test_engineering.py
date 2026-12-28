"""No live CAD, private fonts, recognition model or external service."""

import json

import pytest

from cader_mcp import engineering as eng

ezdxf = pytest.importorskip("ezdxf")
pytest.importorskip("pdfplumber")


def example(path):
    doc = ezdxf.new("R2010", units=4)
    doc.modelspace().add_line((2, 3), (25, 30))
    text = doc.modelspace().add_text("QF1", dxfattribs={"insert": (11, 20)})
    doc.saveas(path)
    return text.dxf.handle


def tiny_pdf(path, mixed=False):
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count 2 /Kids [3 0 R 7 0 R] >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 360 240] /Resources "
        b"<< /Font << /F1 4 0 R >> /XObject << /Im 6 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    content = (
        b"BT /F1 18 Tf 1 0 0 1 24 190 Tm (QF-12) Tj "
        b"0 1 -1 0 245 40 Tm (K12) Tj ET\n"
        b"24 160 m 170 160 l S 24 50 120 70 re S 50 45 m 78 5 90 7 140 45 c S\n"
    )
    if mixed:
        content += b"q 45 0 0 30 280 110 cm /Im Do Q\n"
    objects += [
        b"<< /Length %d >>\nstream\n" % len(content) + content + b"endstream",
        b"<< /Type /XObject /Subtype /Image /Width 2 /Height 2 /BitsPerComponent 8 "
        b"/ColorSpace /DeviceGray /Length 4 >>\nstream\n\x00\xff\xff\x00\nendstream",
    ]
    objects.append(objects[2])
    buf = b"%PDF-1.4\n"
    offsets = []
    for i, item in enumerate(objects, 1):
        offsets.append(len(buf))
        buf += b"%d 0 obj\n" % i + item + b"\nendobj\n"
    xref = len(buf)
    buf += b"xref\n0 8\n0000000000 65535 f \n"
    for off in offsets:
        buf += b"%010d 00000 n \n" % off
    buf += b"trailer\n<< /Size 8 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % xref
    path.write_bytes(buf)


def run(tmp_path, source, **options):
    root = tmp_path / "run"
    root.mkdir(exist_ok=True)
    return eng.build(source, root, eng.digest(source), **options)


def test_trial_refuses_native_input(tmp_path):
    source = tmp_path / "initial.dxf"
    example(source)
    with pytest.raises(ValueError, match="requires an image"):
        run(tmp_path, source, small_text_trial=True)


@pytest.mark.parametrize(
    ("added", "safe", "issues", "status"),
    [
        (1, True, [], "candidate"),
        (0, True, [], "empty"),
        (1, False, ["lead"], "rejected"),
        (1, True, ["device"], "rejected"),
        (0, False, [], "rejected"),
    ],
)
def test_isolated_trial_checks(tmp_path, monkeypatch, added, safe, issues, status):
    from cader_mcp import small_review, small_staged

    source = tmp_path / "input.jpg"
    source.write_bytes(b"\xff\xd8\xffexample")
    pixels = tmp_path / "run/pixels.png"

    def plan(source, folder):
        pixels.write_bytes(b"pixels")
        sha = eng.digest(pixels)
        key = "B" + sha[:12]
        inputs = folder / "raster/inputs"
        inputs.mkdir(parents=True)
        (inputs / (key + ".png")).write_bytes(pixels.read_bytes())
        eng.write(inputs / "manifest.jsonl", dict(id=key, sha256=sha))
        original = folder / "raster/final" / (key + ".dxf")
        original.parent.mkdir()
        example(original)
        return original, dict(strategy="raster", warnings=[])

    def observe(image, source_hash, model, *, limit):
        assert image == pixels and limit == 1440
        return dict(
            source_sha256=source_hash,
            pixels_sha256=eng.digest(image),
            model_sha256=small_review.PINNED,
            review_only=True,
            rows=[{}],
        )

    def replay(inputs, prior, proposals, ocr, model, output, item):
        observed = json.loads((proposals / (item["id"] + ".json")).read_bytes())
        assert observed["source"] == item and observed["model"] == small_review.PINNED
        assert prior != output and item["sha256"] == eng.digest(pixels)
        eng.write(
            output / (item["id"] + ".receipt.json"),
            dict(
                source=item,
                engine="content-v3",
                added=added,
                arbitration={"0": {"eligible": bool(added)}},
                outcomes=["trial" if added else "arbitration_review"],
                observations=eng.digest(proposals / (item["id"] + ".json")),
            ),
        )
        if added:
            (output / (item["id"] + ".dxf")).write_bytes(b"trial")
        return added, added

    monkeypatch.setattr(eng, "image_plan", plan)
    monkeypatch.setattr(small_review, "review", observe)
    monkeypatch.setattr(small_review, "load_model", lambda: {})
    monkeypatch.setattr(small_staged, "_replay", replay)
    monkeypatch.setattr(
        small_staged, "_verify", lambda *_: dict(added=added, safe=safe, issues=issues)
    )
    report = run(tmp_path, source, small_text_trial=True)
    result = report["sheets"][0]["route"]
    assert result["small_text"]["review_only"] and not report["engineering_verified"]
    info = result["small_text_trial"]
    assert info["status"] == status and not info["printed"] and not info["delivery"]
    assert info["arbitration"]["suggested"] == 1 and info["arbitration"]["inserted"] == added
    root = pixels.parent
    assert (root / "sheet-1/drawing.dxf").read_bytes() == next(
        (root / "raster/final").glob("*.dxf")
    ).read_bytes()
    if status == "candidate":
        assert info["verification_sha256"] == eng.digest(
            root / "small-text-trial/verification.json"
        )
        assert info["sha256"] == eng.digest(root / info["file"])
    else:
        assert not {"file", "sha256", "verification_sha256"}.intersection(info)


def test_index_and_native_edit(tmp_path):
    f = tmp_path / "in.dxf"
    h = example(f)
    sha = eng.digest(f)
    plan = tmp_path / "edits.json"
    eng.write(plan, dict(sha256=sha, edits=[dict(handle=h, expected="QF1", text="断路器")]))
    result = run(tmp_path, f, edits=plan)
    assert eng.digest(f) == sha and result["edits"] == 1
    sheet = result["sheets"][0]
    assert not sheet["route"]["ocr"] and sheet["text_entities"] == 1
    root = tmp_path / "run" / sheet["directory"]
    model = json.loads((root / "model.json").read_bytes())
    assert model["drawing"]["entities"][-1]["text"] == "断路器"
    assert model["source"]["sha256"] == sha
    assert eng.digest(root / "drawing.dxf") == sheet["dxf_sha256"] == model["backing"]["sha256"]
    assert not result["engineering_verified"]
    with pytest.raises(FileExistsError):
        run(tmp_path, f)


def _multiple_leads(crossing):
    doc = ezdxf.new()
    model = doc.modelspace()
    for n in range(4):
        x = 50 * n
        model.add_circle((x, 0), 5)
        model.add_text(str(n + 1), dxfattribs={"height": 2, "insert": (x, 0)})
        for sign in (-1, 1):
            model.add_line((x, sign * 5), (x, sign * 20))
            model.add_line((x + 4, sign * 3), (x + 10, sign * 3))
            model.add_line((x + 10, sign * 3), (x + 10, sign * 10))
        if crossing:
            model.add_line((x - 8, 0), (x + 8, 0))
    device = doc.blocks.new("EQUIPMENT")
    device.add_line((0, 0), (1, 1))
    ref = model.add_blockref("EQUIPMENT", (0, 20))
    attr = ref.add_attrib("REF", "QF10", (0, 21))
    # An attached ATTRIB must name its INSERT, even if the reader reparents it.
    attr.dxf.owner = ref.dxf.handle
    return doc, ref, attr


@pytest.mark.parametrize("planning", [False, True])
@pytest.mark.parametrize("crossing", [False, True])
def test_multiple_leads_are_local_evidence_tasks_only(tmp_path, planning, crossing):
    doc, _, _ = _multiple_leads(crossing)
    source = tmp_path / "diagram.dxf"
    doc.saveas(source)
    receipt = run(tmp_path, source, terminal_plan=planning, terminal_review=not planning)
    route = receipt["sheets"][0]["route"]
    tasks = ["inspect_lead_contacts"] if crossing else []
    tasks += [
        "compare_symbol_legend",
        "check_device_register",
        "verify_endpoints_and_cores",
        "repeat_diagnosis",
    ]
    assert route["terminal_followup"] == {
        "status": "needs_evidence",
        "markers": 4,
        "paths": 8,
        "stopped_paths": 0,
        "paths_with_device_clues": 1,
        "incomplete_device_scans": 0,
        "lateral_pairs": 4,
        "lateral_lines": 16,
        "pairs_for_review": 4 if crossing else 0,
        "tasks": tasks,
        "review_only": True,
        "electrical_verified": False,
        "device_identity_verified": False,
        "write_authorized": False,
    }
    folder = tmp_path / "run" / "sheet-1"
    assert receipt["edits"] == 0 and not (folder / "terminal-edits.json").exists()
    if planning:
        plan = json.loads((folder / "terminal-plan.json").read_bytes())
        assert plan["tasks"] == tasks and plan["status"] == "needs_evidence"
        assert plan["blockers"]["multi_stem_paths"] == 4
    else:
        assert "terminal_plan" not in route


def test_misowned_attribute_stays_unverified_after_loader_reparenting(tmp_path):
    doc, ref, attr = _multiple_leads(False)
    attr.dxf.owner = doc.modelspace().block_record_handle
    source = tmp_path / "diagram.dxf"
    doc.saveas(source)
    raw = source.read_text(encoding="ascii")
    assert raw.count(f"  5\n{attr.dxf.handle}\n330\n{attr.dxf.owner}\n") == 1
    loaded = ezdxf.readfile(source)
    assert loaded.entitydb[attr.dxf.handle].dxf.owner == ref.dxf.handle != attr.dxf.owner
    receipt = run(tmp_path, source, terminal_plan=True)
    followup = receipt["sheets"][0]["route"]["terminal_followup"]
    assert followup["device_evidence_unverified"] and followup["tasks"][0] == "check_device_source"
    assert not followup["paths_with_device_clues"] and followup["incomplete_device_scans"] == 1
    folder = tmp_path / "run" / "sheet-1"
    plan = json.loads((folder / "terminal-plan.json").read_bytes())
    assert plan["status"] == "needs_evidence"
    assert plan["blockers"]["device_evidence_unverified"] == 1
    assert not plan["write_authorized"] and not (folder / "terminal-edits.json").exists()


@pytest.mark.parametrize(
    ("variant", "status", "reason", "candidates"),
    [
        ("normal", "no_proposal", None, 0),
        ("gap", "review", None, 1),
        ("locked", "blocked", "protected_line", 1),
        ("competing", "ambiguous", "competing_assignments", 2),
        ("bus", "no_proposal", "shared_bus", 0),
        ("missing", "no_proposal", "no_observed_stem", 0),
    ],
)
def test_terminal_review_is_bound_and_has_no_edit_plan(
    tmp_path, variant, status, reason, candidates
):
    doc = ezdxf.new()
    m = doc.modelspace()
    for i in range(6):
        x = 5 * i
        m.add_circle((x, 0), 1)
        m.add_text(str(i + 1), dxfattribs=dict(insert=(x, 0), height=1.5))
        if i or variant != "missing":
            m.add_line((x, 1 if i or variant == "normal" else 3), (x, 8))
    if variant == "locked":
        doc.layers.get("0").lock()
    elif variant == "competing":
        m.add_line((0, 5), (0, 8))
    elif variant == "bus":
        m.add_line((-1, 8), (26, 8))
    source = tmp_path / "in.dxf"
    doc.saveas(source)
    original = eng.digest(source)
    result = run(tmp_path, source, terminal_review=True)
    assert result["edits"] == 0 and result["engineering_verified"] is False
    sheet = result["sheets"][0]
    assert sheet["dwg_sha256"] is None and sheet["route"]["review"]
    root = tmp_path / "run" / sheet["directory"]
    assert {p.name for p in root.iterdir()} == {"model.json", "drawing.dxf", "terminal-review.json"}
    model = json.loads((root / "model.json").read_bytes())
    assert all(not e["editable"] for e in model["drawing"]["entities"])
    assert model["route"] == sheet["route"]
    info = sheet["route"]["terminal_review"]
    path = root / info["file"]
    assert eng.digest(path) == info["sha256"]
    detail = json.loads(path.read_bytes())
    assert detail["schema"] == "cader.terminal-review.v1"
    assert detail["source_sha256"] == eng.digest(source) == original
    assert detail["dxf_sha256"] == eng.digest(root / "drawing.dxf") == original
    assert {**detail["summary"], "file": path.name, "sha256": eng.digest(path)} == info
    assert info["status"] == status and info["review_only"]
    assert info["rows"] == 1 and info["contacts"] == 6
    assert info["candidates"] == len(detail["candidates"]) == candidates
    assert info["unresolved"] == len(detail["unresolved"])
    assert not detail["signoff_verified"]
    for flag in ("engineering_verified", "write_authorized"):
        assert detail[flag] is info[flag] is False
    assert "edits" not in detail
    for item in detail["candidates"]:
        assert item["fault"] == "gap" and item["side"] == "start"
        assert not set(item).intersection({"edit", "edits", "endpoint", "expected"})
    if reason:
        assert reason in {q["reason"] for q in detail["unresolved"]}
    else:
        assert not detail["unresolved"]


@pytest.mark.parametrize(
    "case", ["gap", "ambiguous", "clean", "simulation", "bus", "cross", "tap", "tip", "poly"]
)
def test_terminal_plan_dry_run_and_copy_only(tmp_path, monkeypatch, case):
    from cader_mcp import terminal_plan

    doc = ezdxf.new()
    m = doc.modelspace()
    for i in range(6):
        x = i * 5
        m.add_circle((x, 0), 1)
        m.add_text(str(i + 1), dxfattribs=dict(insert=(x, 0), height=1.5))
        m.add_line((x, 1 if i or case == "clean" else 3), (x, 8))
    if case == "ambiguous":
        m.add_line((0, 5), (0, 8))
    if case == "bus":
        m.add_line((-1, 8), (26, 8))
    if case == "tip":
        m.add_line((-2, 1), (0, 1))
    if case == "poly":
        m.add_lwpolyline([(-2, 2), (0, 2)])
    if case in ("cross", "tap"):
        m.add_line((-1 if case == "cross" else 0, 2), (1, 2))
    if case == "simulation":
        monkeypatch.setattr(terminal_plan, "bank_state", lambda _: [])
    source = tmp_path / "sheet.dxf"
    doc.saveas(source)
    original = eng.digest(source)
    report = run(tmp_path, source, terminal_plan=True)
    assert report["edits"] == 0 and report["engineering_verified"] is False
    route = report["sheets"][0]["route"]
    summary = route["terminal_plan"]
    root = tmp_path / "run/sheet-1"
    assert eng.digest(root / summary["file"]) == summary["sha256"]
    detail = json.loads((root / summary["file"]).read_bytes())
    assert detail["source_sha256"] == detail["dxf_sha256"] == eng.digest(source) == original
    assert detail["review_sha256"] == route["terminal_review"]["sha256"]
    assert detail["write_authorized"] is summary["write_authorized"] is False
    assert detail["tasks"] and not (root / "rollback.json").exists()
    if case != "gap":
        assert summary["status"] == "needs_evidence" and detail["blockers"]
        assert not (root / "terminal-edits.json").exists() and "edits_file" not in summary
        if case in ("simulation", "cross", "tap", "tip", "poly"):
            assert "simulation_failed" in detail["blockers"]
        return
    assert not detail["blockers"] and summary["status"] == "ready_for_review"
    edits = root / summary["edits_file"]
    assert eng.digest(edits) == detail["edits_sha256"] == summary["edits_sha256"]
    assert detail["simulation"]["scoped_entities"] == 1
    (tmp_path / "apply").mkdir()
    fixed = run(tmp_path / "apply", source, edits=edits)
    assert fixed["edits"] == 1 and eng.digest(source) == original
    working = tmp_path / "apply/run/sheet-1"
    (tmp_path / "undo").mkdir()
    undo = run(tmp_path / "undo", working / "drawing.dxf", edits=working / "rollback.json")
    assert undo["edits"] == 1 and eng.digest(source) == original


def test_terminal_planning_requires_separate_request(tmp_path):
    source = tmp_path / "in.dxf"
    example(source)
    for mode in ("edits", "save_dwg", "network", "terminal_review"):
        with pytest.raises(ValueError, match="terminal"):
            run(tmp_path, source, terminal_plan=True, **{mode: True})


@pytest.mark.parametrize(
    "mode",
    [
        "edits",
        "network",
        "repair_branch",
        "repair_terminal",
        "repair_multiple",
        "page",
        "proof_window",
        "proof_monochrome",
        "save_dwg",
        "small_text",
        "small_text_trial",
    ],
)
def test_terminal_review_rejects_other_modes_before_processing(tmp_path, mode):
    source = tmp_path / "in.dxf"
    example(source)
    with pytest.raises(ValueError, match="terminal review"):
        run(tmp_path, source, terminal_review=True, **{mode: True})
    assert not list((tmp_path / "run").iterdir())


def test_terminal_review_requires_native_input_and_available_index(tmp_path, monkeypatch):
    from cader_mcp import native_index

    pdf = tmp_path / "in.pdf"
    tiny_pdf(pdf)
    with pytest.raises(ValueError, match="terminal review"):
        run(tmp_path, pdf, terminal_review=True)
    source = tmp_path / "in.dxf"
    example(source)
    monkeypatch.setattr(native_index, "load_for_index", lambda p: (ezdxf.readfile(p), True))
    report = run(tmp_path, source, terminal_review=True)
    assert report["sheets"][0]["route"]["terminal_review"]["status"] == "unavailable"
    data = json.loads((tmp_path / "run/sheet-1/terminal-review.json").read_bytes())
    assert data["unresolved"] == [{"reason": "index_only_fallback"}] and not data["candidates"]


def test_terminal_review_distinguishes_source_and_readback(tmp_path, monkeypatch):
    from cader_mcp import native_dwg

    source = tmp_path / "source.dwg"
    source.write_bytes(b"AC1032stub")
    readback = tmp_path / "snapshot.dxf"
    example(readback)
    monkeypatch.setattr(native_dwg, "extract", lambda *_, **kwargs: readback)
    with pytest.raises(ValueError, match="authorization"):
        run(tmp_path, source, terminal_review=True)
    result = run(tmp_path, source, autocad=True, terminal_review=True)
    assert result["sheets"][0]["dwg_sha256"] is None
    data = json.loads((tmp_path / "run/sheet-1/terminal-review.json").read_bytes())
    assert data["source_sha256"] == eng.digest(source)
    assert data["dxf_sha256"] == eng.digest(readback)
    assert data["unresolved"] == [{"reason": "no_supported_terminal_evidence"}]


def test_signatures_and_outdated_plans(tmp_path):
    f = tmp_path / "in.dxf"
    f.write_bytes(b"AC1032")
    with pytest.raises(ValueError, match="signature"):
        eng.identify(f)
    example(f)
    with pytest.raises(ValueError, match="source changed"):
        eng.build(f, tmp_path, "f" * 64)
    plan = tmp_path / "changes.json"
    eng.write(plan, dict(sha256="0" * 64, edits=[{}]))
    with pytest.raises(ValueError, match="bind"):
        run(tmp_path, f, edits=plan)
    with pytest.raises(ValueError, match="authorization"):
        run(tmp_path, f, save_dwg=True)
    assert not (tmp_path / "run" / "manifest.json").exists()


def test_small_text_probe_assigns_geometry_once_before_comparing_content():
    from cader_mcp.small_text_probe import measure

    labels = [
        dict(anchor=[10, 10], rotation=0, height=h, value=t)
        for h, t in [(14, "QF"), (14, "KF"), (15, "QF")]
    ]
    window = dict(box=[9, 8, 26, 20], rotation=0, binary=["KF", 0.99], grayscale=["KF", 0.99])
    score = measure(dict(labels=labels, transform=[1, 0, 20]), [window], {0: ("strict", 1)})
    assert score["reference"] == 2 and score["strict"] == 1
    assert score["paired_window"] == score["agreement"] == 1
    assert score["agreement_exact"] == score["binary_exact"] == 0


def network_fixture(folder):
    src = folder / "wire.dxf"
    doc = ezdxf.new("R2010", units=4)
    doc.layers.add("WIRE")
    doc.blocks.new("T").add_circle((0, 0), 0.25)
    msp = doc.modelspace()
    msp.add_line((0, 0), (20, 0), dxfattribs={"layer": "WIRE"})
    ids = [msp.add_blockref("T", (x, 0)).dxf.handle + ":p" for x in (0, 20)]
    text = msp.add_text("QF-1", dxfattribs={"height": 2, "insert": (1, 3)})
    doc.saveas(src)
    sha = eng.digest(src)
    spec = dict(
        sha256=sha, wire_layers=["WIRE"], block_ports={"T": {"p": [0, 0]}}, expected_nets=[ids]
    )
    eng.write(folder / "nets.json", spec)
    eng.write(folder / "wrong.json", dict(spec, expected_nets=[[i] for i in ids]))
    eng.write(
        folder / "plan.json",
        dict(sha256=sha, edits=[dict(handle=text.dxf.handle, expected="QF-1", text="QF-2")]),
    )
    return src


@pytest.mark.parametrize("ok", [True, False])
def test_explicit_network_gates_publication(tmp_path, ok):
    src = network_fixture(tmp_path)
    folder = tmp_path / "run"
    if ok:
        result = run(tmp_path, src, network=tmp_path / "nets.json", edits=tmp_path / "plan.json")
        assert result["sheets"][0]["network_passed"]
        assert result["edits"] == 1
        assert not result["engineering_verified"]
    else:
        with pytest.raises(ValueError, match="network mismatch"):
            run(tmp_path, src, network=tmp_path / "wrong.json", edits=tmp_path / "plan.json")
        assert not (folder / "manifest.json").exists()
        failure = json.loads((folder / "sheet-1/network-failure.json").read_bytes())
        assert failure["false_pair_count"] == 1


def test_network_is_rechecked_on_reopened_dwg(tmp_path, monkeypatch):
    from cader_mcp import native_dwg

    def disconnected_copy(path, folder):
        doc = ezdxf.readfile(path)
        doc.modelspace().query("LINE").first.dxf.end = (12, 0)
        work = folder / "dwg-save"
        (work / "dwg-read").mkdir(parents=True)
        doc.saveas(work / "dwg-read" / "database.dxf")
        return work / "result.dwg"

    monkeypatch.setattr(native_dwg, "save_copy", disconnected_copy)
    src = network_fixture(tmp_path)
    with pytest.raises(ValueError, match="reopened DWG network mismatch"):
        run(tmp_path, src, network=tmp_path / "nets.json", autocad=True, save_dwg=True)
    verdict = json.loads((tmp_path / "run/sheet-1/network-reopened.json").read_bytes())
    assert verdict["missed_pair_count"] == 1
    assert not (tmp_path / "run/manifest.json").exists()


def test_index_only_cannot_be_converted_or_edited(tmp_path, monkeypatch):
    from cader_mcp import native_index

    src = tmp_path / "readonly.dxf"
    example(src)
    monkeypatch.setattr(native_index, "load_for_index", lambda p: (ezdxf.readfile(p), True))
    result = run(tmp_path, src)
    assert result["sheets"][0]["route"]["review"]
    assert result["sheets"][0]["dxf_sha256"] == eng.digest(src)
    model = json.loads((tmp_path / "run/sheet-1/model.json").read_bytes())
    assert all(not e["editable"] for e in model["drawing"]["entities"])
    dest = tmp_path / "other"
    dest.mkdir()
    with pytest.raises(ValueError, match="index-only"):
        eng.build(src, dest, eng.digest(src), save_dwg=True, autocad=True)


def test_dwg_extraction_is_bound(tmp_path, monkeypatch):
    from cader_mcp import native_dwg

    source = tmp_path / "drawing.dwg"
    source.write_bytes(b"AC1032stub")

    def mock(path, folder):
        assert path == source
        file = folder / "stub.dxf"
        example(file)
        return file

    monkeypatch.setattr(native_dwg, "extract", mock)
    with pytest.raises(ValueError, match="authorization"):
        run(tmp_path, source)
    result = run(tmp_path, source, autocad=True)
    assert result["source"]["format"] == "dwg"
    assert result["sheets"][0]["route"]["strategy"] == "native"


def test_vector_pages(tmp_path):
    f = tmp_path / "source.pdf"
    tiny_pdf(f)
    report = run(tmp_path, f)
    assert len(report["sheets"]) == 2
    sheet = report["sheets"][0]
    assert not sheet["route"]["ocr"]
    assert sheet["route"]["units"] == "mm"
    doc = ezdxf.readfile(tmp_path / "run/sheet-1/drawing.dxf")
    model = doc.modelspace()
    texts = {e.dxf.text: e for e in model.query("TEXT")}
    assert texts["QF-12"].dxf.insert.isclose((24 * 25.4 / 72, 190 * 25.4 / 72, 0))
    assert texts["K12"].dxf.rotation == pytest.approx(90)
    assert len(model.query("LINE")) == 5
    assert len(model.query("SPLINE")) == 1
    assert model.query("LINE").first.dxf.start.isclose((24 * 25.4 / 72, 160 * 25.4 / 72, 0))
    with pytest.raises(ValueError, match="outside"):
        run(tmp_path, f, page=3)


@pytest.mark.parametrize("kind", ["scan", "mixed", "jpeg"])
def test_raster_import(tmp_path, monkeypatch, kind):
    from PIL import Image

    from cader_mcp import engineering_pdf

    f = tmp_path / ("in.jpeg" if kind == "jpeg" else "in.pdf")
    if kind == "mixed":
        tiny_pdf(f, mixed=True)
    else:
        Image.new("RGB", (360, 240), "grey").save(f)

    def mock(image, folder):
        with Image.open(image) as pixels:
            if kind == "mixed":
                assert pixels.crop((55, 85, 300, 210)).convert("L").getextrema() == (255, 255)
        folder.mkdir()
        path = folder / "predicted.dxf"
        example(path)
        return path

    monkeypatch.setattr(eng, "raster_dxf", mock)
    monkeypatch.setattr(engineering_pdf, "raster_dxf", mock)
    report = run(tmp_path, f, page=2 if kind == "mixed" else None)
    assert len(report["sheets"]) == 1
    item = report["sheets"][0]
    assert item["route"]["ocr"] and item["route"]["review"]
    assert (
        item["route"]["strategy"] == dict(scan="pdf-raster", mixed="pdf-mixed", jpeg="raster")[kind]
    )
    assert item["text_entities"] == (3 if kind == "mixed" else 1)
