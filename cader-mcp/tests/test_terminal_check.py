"""Exercise the user-facing copy and rollback boundary with actual DXF round trips."""

import json

import pytest

from cader_mcp import engineering as eng

ezdxf = pytest.importorskip("ezdxf")

from cader_mcp import terminal_check  # noqa: E402


def read(file):
    return json.loads(file.read_bytes())


def run(folder, source, edits=None, **kw):
    folder.mkdir()
    result = eng.build(
        source,
        folder,
        eng.digest(source),
        edits=edits,
        edits_sha256=eng.digest(edits) if edits else None,
        **kw,
    )
    assert result["original_unchanged"] and not result["engineering_verified"]
    (sheet,) = result["sheets"]
    return folder / sheet["directory"], sheet["route"]


@pytest.fixture
def sample(tmp_path):
    doc = ezdxf.new()
    m = doc.modelspace()
    for i in range(7):
        x = 5 * i
        m.add_circle((x, 0), 1)
        m.add_text(str(i + 1), dxfattribs=dict(insert=(x, 0), height=1.5))
        ends = [(x, 3 if i in (0, 5) else 1), (x, 8)]
        if i == 5:
            ends.reverse()
        m.add_line(*ends)
    source = tmp_path / "input.dxf"
    doc.saveas(source)
    plan, route = run(tmp_path / "plan", source, terminal_plan=True)
    assert route["terminal_review"]["candidates"] == 2
    return source, plan / "terminal-edits.json", route["terminal_plan"]["identity_sha256"]


def test_checked_repair_then_rollback(tmp_path, sample):
    source, edits, identity = sample
    original = eng.digest(source)
    for i, status in enumerate(("leads_restored", "damage_reproduced")):
        folder, route = run(
            tmp_path / str(i), source, edits, terminal_check=True, terminal_identity=identity
        )
        summary = route["terminal_check"]
        assert summary["identity_sha256"] == identity
        assert summary["status"] == status and summary["matched"] == 2
        assert summary["candidates_before"] == 2 * (1 - i)
        assert summary["candidates_after"] == 2 * i
        assert not summary["write_authorized"] and not summary["engineering_verified"]
        report = folder / summary["file"]
        assert eng.digest(report) == summary["sha256"]
        data = read(report)
        assert data["source_sha256"] == data["input_dxf_sha256"] == eng.digest(source)
        assert {row["side"] for row in data["targets"]} == {"start", "end"}
        assert data["signoff_verified"] is False and "targets" not in summary
        source, edits = folder / "drawing.dxf", folder / "rollback.json"
        assert data["output_sha256"] == data["readback_sha256"] == eng.digest(source)
        assert data["rollback_sha256"] == eng.digest(edits)
    assert eng.digest(sample[0]) == original


@pytest.mark.parametrize("problem", ["subset", "different", "identity", "text", "reordered"])
def test_changed_request_never_publishes_or_dispatches(tmp_path, sample, problem):
    source, edits, identity = sample
    data = read(edits)
    if problem == "subset":
        data["edits"].pop()
    elif problem == "different":
        data["edits"][0]["endpoint"] = {"start": [0, 1.75, 0]}
    elif problem == "identity":
        identity = "0" * 64
    elif problem == "text":
        data["edits"][0] = dict(handle="A", expected="x", text="z")
    else:
        data["edits"].reverse()
    tampered = tmp_path / "different.json"
    eng.write(tampered, data)
    out = tmp_path / "blocked"
    with pytest.raises(ValueError):
        run(out, source, tampered, terminal_check=True, terminal_identity=identity)
    assert not (out / "manifest.json").exists()
    assert not list((out / "sheet-1").glob("*"))


@pytest.mark.parametrize("problem", ["binding", "residual", "unresolved"])
def test_independent_final_readback_must_agree(tmp_path, sample, monkeypatch, problem):
    source, edits, identity = sample
    original = terminal_check.review

    def replace(doc, *args):
        report = original(doc, *args)
        if not (tmp_path / "apply/sheet-1/drawing.dxf").exists():
            return report
        if problem == "binding":
            report["rows"][0]["contacts"][0]["stems"][0] = ["FFF"]
        elif problem == "residual":
            report["status"] = "review"
        else:
            report["unresolved"] = [dict(reason="evidence_drift")]
        return report

    monkeypatch.setattr(terminal_check, "review", replace)
    out = tmp_path / "apply"
    with pytest.raises(ValueError, match="terminal"):
        run(out, source, edits, terminal_check=True, terminal_identity=identity)
    # Keep any produced artifact for reconciliation. No successful receipt or implicit retry.
    assert (out / "sheet-1/drawing.dxf").exists()
    assert not (out / "sheet-1/terminal-check.json").exists()
    assert not (out / "manifest.json").exists()


def test_terminal_check_is_explicit_and_exclusive(tmp_path, sample):
    source, edits, _ = sample
    for i, mode in enumerate(
        (dict(), dict(edits=edits, terminal_review=True), dict(edits=edits, network=edits))
    ):
        with pytest.raises(ValueError, match="terminal"):
            run(tmp_path / str(i), source, terminal_check=True, **mode)
    _, route = run(tmp_path / "ordinary", source, edits)
    assert "terminal_check" not in route


@pytest.mark.parametrize("bad", [[0, 1], [0, 1, 1], [0, 1, False], [None, 1, 0]])
def test_invalid_inverse_is_rejected_before_staging(tmp_path, sample, bad):
    source, edits, _ = sample
    fixed, _ = run(tmp_path / "repair", source, edits, terminal_check=True)
    inverse = read(fixed / "rollback.json")
    inverse["edits"][0]["endpoint"]["start"] = bad
    path = tmp_path / "changed.json"
    eng.write(path, inverse)
    with pytest.raises(ValueError, match="planar terminal coordinates"):
        run(tmp_path / "blocked", fixed / "drawing.dxf", path, terminal_check=True)
    assert not (tmp_path / "blocked/sheet-1").exists()


@pytest.mark.parametrize("implicit", [False, True])
def test_native_rollback_uses_original_layer_inventory(tmp_path, sample, monkeypatch, implicit):
    """The temporary DXF writer may have materialized a missing Defpoints layer."""
    from cader_mcp import native_dwg_edit, native_dxf

    source, edits, identity = sample
    fixed, _ = run(tmp_path / "forward", source, edits, terminal_check=True)
    material = fixed / "drawing.dxf"
    inverse = read(fixed / "rollback.json")
    stage = tmp_path / "staged.dxf"
    audit = native_dxf.native_copy(
        material, stage, inverse["edits"], rollback=tmp_path / "rollback.json"
    )
    handles = {e["handle"] for e in inverse["edits"]}
    before, _ = native_dwg_edit._seal(ezdxf.readfile(source), handles, implicit)
    inverse["restore"] = before[1]
    monkeypatch.setattr(native_dwg_edit, "_implicit_layer", lambda p: implicit and p == material)
    trial = terminal_check.preflight(material, stage, inverse, identity, audit, native=True)
    assert trial.scope["synthetic_defpoints"] is implicit
    assert trial.scope["before"] == before[1]
    inverse["restore"] = "0" * 64
    with pytest.raises(ValueError, match="unbound native rollback"):
        terminal_check.preflight(material, stage, inverse, identity, audit, native=True)


def test_native_readback_binding_rejects_wrong_scope(tmp_path, sample):
    from cader_mcp.native_dxf import native_copy

    source, edits, identity = sample
    stage = tmp_path / "candidate.dxf"
    audit = native_copy(source, stage, read(edits)["edits"], rollback=tmp_path / "rollback.json")
    trial = terminal_check.preflight(source, stage, read(edits), identity, audit, native=True)
    work = tmp_path / "dwg-save"
    view = work / "dwg-read"
    view.mkdir(parents=True)
    dwg = work / "result.dwg"
    dwg.write_bytes(b"fixture, never opened as DWG")
    (view / "database.dxf").write_bytes(stage.read_bytes())
    eng.write(
        view / "receipt.json",
        dict(source=eng.digest(dwg), dxf=eng.digest(stage), original_unchanged=True),
    )
    revision = dict(audit["revision"], **trial.scope)
    audit["dwg_revision"] = revision
    for key in ("before", "after", "unchanged_sha256", "synthetic_defpoints"):
        prev = revision[key]
        revision[key] = not prev if isinstance(prev, bool) else "0" * 64
        with pytest.raises(ValueError, match="DWG diverged"):
            terminal_check.verify_output(trial, tmp_path, dwg, audit)
        revision[key] = prev
    assert not (tmp_path / "terminal-check.json").exists()
    result = terminal_check.verify_output(trial, tmp_path, dwg, audit)
    assert result["identity_sha256"] == identity
