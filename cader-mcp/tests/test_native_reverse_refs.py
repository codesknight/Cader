"""Read-only offline study, using synthetic group records and native receipts."""

import importlib.util
import json
import struct
from pathlib import Path
from uuid import UUID

import pytest

from cader_mcp.native_failure_summary import checked_digest, record

SPEC = importlib.util.spec_from_file_location(
    "native_reverse_refs", Path(__file__).resolve().parents[2] / "benchmark/native_reverse_refs.py"
)
study = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(study)


def _rows(version=2):
    head = [(0, "SECTION"), (2, "HEADER"), (9, "$ACADVER"), (1, "AC1032")]
    for name, code in [("$FINGERPRINTGUID", 1), ("$VERSIONGUID", version)]:
        head += [(9, name), (2, "{" + str(UUID(int=code)) + "}")]
    return [
        head,
        [(0, "ENDSEC")],
        [(0, "SECTION"), (2, "CLASSES")],
        [(0, "ENDSEC")],
        [(0, "SECTION"), (2, "TABLES")],
        [(0, "TABLE"), (2, "LAYER")],
        [(0, "LAYER"), (2, "0")],
        [(0, "LAYER"), (2, "sample")],
        [(0, "ENDTAB")],
        [(0, "TABLE"), (2, "BLOCK_RECORD")],
        [(0, "BLOCK_RECORD"), (5, "1"), (2, "*Model_Space"), (340, "A1")],
        [(0, "BLOCK_RECORD"), (5, "2"), (2, "private"), (102, "{BLKREFS"), (331, "41"), (102, "}")],
        [(0, "ENDTAB")],
        [(0, "ENDSEC")],
        [(0, "SECTION"), (2, "BLOCKS")],
        [(0, "BLOCK"), (5, "11"), (330, "1"), (2, "*Model_Space")],
        [(0, "ENDBLK"), (5, "12"), (330, "1")],
        [(0, "BLOCK"), (5, "21"), (330, "2"), (2, "private")],
        [(0, "ENDBLK"), (5, "22"), (330, "2")],
        [(0, "ENDSEC")],
        [(0, "SECTION"), (2, "ENTITIES")],
        [(0, "INSERT"), (5, "41"), (330, "1"), (8, "0"), (2, "private"), (10, 1.0), (20, 2.0)],
        [(0, "HATCH"), (5, "42"), (330, "1"), (8, "sample")],
        [
            (0, "INSERT"),
            (5, "ABCDEF"),
            (330, "1"),
            (100, "AcDbEntity"),
            (8, "0"),
            (100, "AcDbBlockReference"),
        ],
    ]


def _binary(rows):
    return b"AutoCAD Binary DXF\r\n\x1a\x00" + b"".join(
        struct.pack("<H", code)
        + (struct.pack("<d", v) if isinstance(v, float) else v.encode() + b"\0")
        for row in rows
        for code, v in row
    )


def test_reverse_group_cannot_be_replaced_with_the_containing_space():
    refs, summary = study._reverse(_rows(), {"41": "INSERT"}, {"41", "42"}, {"ABCDEF", "FF"})
    assert refs == {"41": "2"} and summary["audited_without_reverse_link"] == 2
    assert summary["reverse_links"] == summary["directly_matched_insert_names"] == 1


@pytest.mark.parametrize(
    "change",
    [
        lambda rows: rows[11].insert(-1, (331, "41")),
        lambda rows: rows[11].pop(),
        lambda rows: rows[11].pop(-2),
        lambda rows: rows[11].__setitem__(3, (102, "{ACAD_XDICTIONARY")),
        lambda rows: rows[11].insert(-1, (331, "00")),
        lambda rows: rows[11].insert(-1, (330, "AB")),
        lambda rows: rows[11].insert(-1, (102, "{BLKREFS")),
        lambda rows: rows[11].append((331, "AA")),
        lambda rows: rows[11].__setitem__(2, (2, "*Model_Space")),
        lambda rows: rows[-3].__setitem__(4, (2, "*Model_Space")),
        lambda rows: rows[-3].append((2, "private")),
    ],
)
def test_incomplete_ambiguous_or_different_links_fail_closed(change):
    rows = _rows()
    change(rows)
    with pytest.raises(ValueError):
        study._reverse(rows, {"41": "INSERT"}, {"41", "42"}, {"ABCDEF", "FF"})


@pytest.mark.parametrize("field", ["family", "source", "revision", "ids", "tail", "references"])
def test_only_distinct_revisions_with_common_controls_can_be_compared(field):
    a = dict(
        source=1,
        revision=2,
        family=3,
        tail="AA",
        ids={"AA", "BB"},
        references={"41": "2"},
        summary={},
    )
    b = dict(a, source=4, revision=5)
    assert study._compare(a, b)["same_record_identifiers"] == 1
    b[field] = a[field] if field in ("source", "revision") else {}
    with pytest.raises(ValueError):
        study._compare(a, b)


def _evidence(root, version):
    dwg, identity, slots = study.dwg, study.identity, study.slots
    run = root / f"engineering-{UUID(int=version)}"
    work = run / "dwg-read"
    first, second = work / "model-only", work / "identity-check"
    first.mkdir(parents=True)
    second.mkdir()
    for p in (run, work, first, second):
        (p / "source.dwg").write_bytes(b"AC1021" + bytes([version]) * 100)
    sha = checked_digest(run / "source.dwg")
    record(
        run / "failure.json", dict(stage="native-import", error="DXFStructureError", retry=False)
    )
    record(run / "claim.json", dict(source=sha, autocad=True))
    (work / "native.txt").write_text("source.dwg\n41:INSERT\nEND\n")
    dxf = work / "database.dxf"
    dxf.write_bytes(_binary(_rows(version)))
    _, cut, focus = dwg._truncation(run / "source.dwg", work, sha, dxf)
    refs = []
    for p in (first, second):
        extra = p == second
        script = [
            *dwg._model_prelude(p),
            *identity.prepare(p, focus),
            *slots.commands(p, identity=True),
            *identity.commands(p, crosscheck=extra, selection=extra, controls=[0]),
        ]
        (p / "job.scr").write_text("\n".join([*script, "_.QUIT", "_Y", ""]))
        (p / "observations.txt").write_text(
            "source.dwg\nS:41:INSERT\nS:42:OTHER\nU:S:2:ENTGET_NIL\nU:S:3:ENTGET_NIL\n"
            "E:41:INSERT:1,2,0\nE:42:OTHER:\nU:E:2:ENTGET_NIL\nU:E:3:ENTGET_NIL\nEND\n"
        )
        (p / "slots.txt").write_text(
            "source.dwg\nS:BEGIN:4\nS:0:OK\nS:1:OK\nS:2:ENTGET_NIL\nS:3:ENTGET_NIL\nS:END:4\n"
            "E:BEGIN\nE:0:OK\nE:1:OK\nE:2:ENTGET_NIL\nE:3:ENTGET_NIL\nE:END:4\nEND\n"
        )
        (p / "identity.txt").write_text(
            "source.dwg\nBOUND\nS:2:0:1\nS:3:1:0\nE:2:0:1\nE:3:1:0\nEND\n"
        )
        (p / "identity-audit.txt").write_text("source.dwg:0:4\nsource.dwg:0:4\nEND\n")
        (p / "console.log").write_text(
            "_.AUDIT\n_No\nAcDbBlockReference(ABCDEF)\n BTR Id invalid\n"
            "AcDbBlockReference(FF)\n BTR Id invalid\n"
            "共发现 2 个错误，已修复 0 个\n已删除 0 个对象\n_.QUIT",
            encoding="utf-16le",
        )
        ticks, _ = slots.inspect(p, script, None, {"41": "INSERT"}, sha, cut)
        _, th = record(p / "entity-slots.json", ticks)
        report = identity.inspect(p, focus, ticks, th)
        refs.append(record(p / "entity-identity.json", report)[1])
    (second / "targets.txt").write_bytes(b"ABCDEF\nFF\n")
    (second / "matches.txt").write_text("source.dwg\n0:0\n1:1\nEND\n")
    shared = dict(
        truncation_sha256=cut,
        initial_identity_sha256=refs[0],
        targets_sha256=checked_digest(second / "targets.txt"),
        retry=False,
    )
    _, dispatch = record(
        second / "dispatch.json",
        dict(operation="VERIFY_UNREADABLE_REFERENCES", source=sha, **shared),
    )
    proof = record(
        second / "verification.json",
        dict(
            schema="cader.native-unreadable-references.v1",
            source_sha256=sha,
            independent_identity_sha256=refs[1],
            dispatch_sha256=dispatch,
            matches_sha256=checked_digest(second / "matches.txt"),
            scope="audited_invalid_references_in_independent_scan",
            matched_identifiers=2,
            same_audit_ids=True,
            same_slot_pairs=True,
            tail_position_verified=True,
            review_only=True,
            ok=False,
            write_authorized=False,
            complete_database=False,
            engineering_verified=False,
            signoff_verified=False,
            plot_verified=False,
            **shared,
        ),
    )
    (second / "selection.txt").write_text(
        "source.dwg:0:4\nS:4\nF:insert:3\nF:not_insert:1\nF:default_layer:3\n"
        "F:other_layer:1\nF:intersection:3\n0:C:11:10101\n1:C:00:01010\n"
        "2:T:0:10101\n3:T:1:10101\nDONE\nsource.dwg:0:4\nEND\n"
    )
    study.selection.observe(second, proof, report["evidence"], {"0": (2, 2), "1": (3, 3)}, 4)
    return run


def test_exact_failed_run_replay_and_tamper_checks(tmp_path, monkeypatch, capsys):
    pytest.importorskip("ezdxf")
    root = tmp_path / ".cader" / "runs"
    monkeypatch.setattr(study, "ROOT", root)
    a, b = (_evidence(root, v) for v in (2, 3))
    assert study.main([a.name, b.name]) == 0
    text = capsys.readouterr().out
    assert "ABCDEF" not in text and a.name not in text and "private" not in text
    result = json.loads(text)
    assert result["same_drawing_family"] and result["distinct_revisions"]
    assert not result["source_btr_state_verified"] and not result["complete_database"]
    assert all(r["audited_without_reverse_link"] == 2 for r in result["observations"])
    for key in (
        "database.dxf",
        "source.dwg",
        "native.txt",
        "truncation.json",
        "model-only/identity.txt",
        "identity-check/selection.txt",
        "identity-check/selection.json",
        "identity-check/targets.txt",
        "identity-check/job.scr",
        "identity-check/verification.json",
        "identity-check/console.log",
    ):
        file = a / "dwg-read" / key
        original = file.read_bytes()
        file.write_bytes(original + b"changed")
        assert study.main([a.name, b.name]) == 1
        assert json.loads(capsys.readouterr().out) == {"status": "unverified"}
        file.write_bytes(original)
    (a / "manifest.json").write_text("{}")
    assert study.main([a.name, b.name]) == 1


def test_no_paths_or_raw_exception_text(capsys):
    assert study.main(["../private", "sensitive"]) == 1
    assert capsys.readouterr().out == '{"status":"unverified"}\n'


def _control_inputs():
    rows = _rows()
    rows.insert(12, [(0, "BLOCK_RECORD"), (5, "4"), (2, "control_2")])
    refs = {"41": "2", "43": "2", "44": "4", "45": "4"}
    observed = [
        "S:41:INSERT",
        "S:42:HATCH",
        "S:44:INSERT",
        "U:S:3:ENTGET_NIL",
        "S:43:INSERT",
        "U:S:5:ENTGET_NIL",
        "S:45:INSERT",
    ]
    selected = ["unused"] * 7 + [
        "0:C:11:10101",
        "1:C:00:01010",
        "2:C:11:10101",
        "3:T:1:10101",
        "4:C:11:10101",
        "5:T:0:10101",
        "6:C:11:10101",
        "DONE",
        "source.dwg:0:4",
        "END",
    ]
    raw = [
        "source.dwg:0:4",
        "N:2",
        "F:0:3:3",
        "F:1:2:4",
        "0:C:0:1001",
        "2:C:1:0110",
        "3:T:1:1001",
        "4:C:0:1001",
        "5:T:0:0101",
        "6:C:1:0110",
        "DONE",
        "source.dwg:0:4",
        "END",
    ]
    return rows, refs, observed, selected, raw, {"1": "AA", "0": "BB"}


def test_unfiltered_ascii_name_cannot_be_dropped_from_control_catalog():
    rows, refs, observed, selected, raw, ids = _control_inputs()
    refs["46"] = "5"
    rows.insert(13, [(0, "BLOCK_RECORD"), (5, "5"), (2, "plain")])
    observed.append("S:46:INSERT")
    selected.insert(-3, "7:C:11:10101")
    raw.insert(-3, "7:C:-:0101")
    raw[2:4] = ["F:0:3:4", "F:1:2:5"]
    with pytest.raises(ValueError):
        study._classes(rows, refs, observed, selected, raw, ids)
    rows[13][2] = (2, "含中文")
    assert study._classes(rows, refs, observed, selected, raw, ids)["skipped_count"] == 1


def test_name_filters_use_verified_reverse_records_and_bound_tokens():
    rows, refs, observed, selected, raw, ids = _control_inputs()
    data = study._classes(rows, refs, observed, selected, raw, ids)
    assert data["matches"] == {"AA": "private"}
    assert data["controls"] == 4 and data["skipped_count"] == 0
    expected = study.names._parse(raw, selected)
    assert expected["single_match"] == expected["no_match"] == 1
    assert not expected["unknown"]
    # Same ordinal in another process does not prove a shared literal name.
    rows[11][2], rows[12][2] = (2, "control_2"), (2, "private")
    other = study._classes(rows, refs, observed, selected, raw, ids)
    result = study._common_names(data, other)
    assert result["differing_class"] == 1 and result["same_class"] == 0
    assert result["matched_in_both"] == 1 and result["shared_calibrated_classes"] == 2
    assert "private" not in json.dumps(result) and "AA" not in json.dumps(result)
    assert result["target_block_verified"] is False and result["geometry_verified"] is False
    assert study._common_names(data, data)["same_class"] == 1
    assert study._common_names(data, dict(other, matches={}))["matched_in_one"] == 1


@pytest.mark.parametrize(
    "index, replacement",
    [
        (2, "F:0:2:4"),
        (4, "0:C:1:0110"),
        (4, "0:C:0:0110"),
        (5, "2:C:1:1110"),
        (6, "3:T:0:1001"),
        (6, "3:T:1:1010"),
        (7, "4:C:-:0101"),
        (8, "3:T:0:0101"),
        (8, "5:T:0:1001"),
        (9, "6:C:1:1001"),
    ],
)
def test_name_control_disagreement_is_not_a_negative(index, replacement):
    rows, refs, observed, selected, raw, ids = _control_inputs()
    raw[index] = replacement
    with pytest.raises(ValueError):
        study._classes(rows, refs, observed, selected, raw, ids)


@pytest.mark.parametrize(
    "change", ["wrong_reverse", "case_alias", "duplicate_field", "wildcard", "outside_alphabet"]
)
def test_name_catalog_is_independently_bound(change):
    rows, refs, observed, selected, raw, ids = _control_inputs()
    if change == "wrong_reverse":
        refs["43"] = "4"
    elif change == "case_alias":
        rows[12][2] = (2, "PRIVATE")
    elif change == "duplicate_field":
        rows[12].append((2, "extra"))
    elif change == "outside_alphabet":
        rows[12][2] = (2, "Hôtel")
    else:
        rows[12][2] = (2, "wild*")
    with pytest.raises(ValueError):
        study._classes(rows, refs, observed, selected, raw, ids)


def test_replay_requires_opt_in_and_full_command_prefix(tmp_path, monkeypatch, capsys):
    pytest.importorskip("ezdxf")
    root = tmp_path / ".cader" / "runs"
    monkeypatch.setattr(study, "ROOT", root)
    a, b = (_evidence(root, v) for v in (2, 3))
    assert study.main(["--names", a.name, b.name]) == 1
    assert capsys.readouterr().out == '{"status":"unverified"}\n'
    # Keep the slot evidence internally consistent, but change its prelude.
    monkeypatch.setattr(study.dwg, "_model_prelude", lambda folder: ["(princ)"])
    assert study.main([a.name, b.name]) == 1
    assert capsys.readouterr().out == '{"status":"unverified"}\n'


def _layer_inputs(extra=1):
    rows, refs, observed, selected, raw, ids = _control_inputs()
    count = 2 + extra
    order = [0, 1, 0, 1] + [k for k in range(2, count) for _ in range(2)]
    for k in range(2, count):
        rows.insert(13, [(0, "BLOCK_RECORD"), (5, f"{k + 20:X}"), (2, f"extra_{k}")])
    for n, k in enumerate(order[4:], 7):
        handle = f"{n + 100:X}"
        refs[handle] = f"{k + 20:X}"
        observed.append(f"S:{handle}:INSERT")
        selected.insert(-3, f"{n}:C:10:10010")
    size = len(order) + 2
    full = [raw[0], f"N:{count}"]
    for k in range(count):
        positive = 2 + int(k in (0, count - 1))
        full.append(f"F:{k}:{positive}:{size - positive}")
    classes = iter(order)
    for line in selected[7:-3]:
        n, role, value, mask = line.split(":")
        if role == "C":
            if mask == "01010":
                continue
            index = next(classes)
            value = str(index)
        else:
            index = 0 if value == "1" else count - 1
        bits = "".join("10" if k == index else "01" for k in range(count))
        full.append(f"{n}:{role}:{value}:{bits}")
    full.extend(raw[-3:])
    return rows, refs, observed, selected, raw, full, ids


@pytest.mark.parametrize("extra", [1, 8, 12])
def test_more_layers_preserve_default_matches_and_count_new_classes(extra):
    rows, refs, observed, selected, raw, full, ids = _layer_inputs(extra)
    rows.insert(14, [(0, "BLOCK_RECORD"), (5, "A5"), (2, "unreferenced")])
    before = study._classes(rows, refs, observed, selected, raw, ids)
    after = study._classes(rows, refs, observed, selected, full, ids, all_layers=True)
    assert after["matches"] == {"AA": "private", "BB": f"extra_{extra + 1}"}
    assert before["matches"] == {"AA": "private"}
    counts = study._coverage(rows, before, after, len(refs))
    assert counts == dict(
        additional_calibrated_classes=extra,
        other_layer_controls=2 * extra,
        ordinary_definitions=extra + 3,
        ordinary_without_model_control=1,
        ordinary_without_calibration=1,
    )
    assert "private" not in json.dumps(counts)
    assert "extra_" not in json.dumps(counts)
    with pytest.raises(ValueError):
        study._classes(rows, refs, observed, selected, full, ids)
    with pytest.raises(ValueError):
        study._classes(rows, refs, observed, selected, raw, ids, all_layers=True)


@pytest.mark.parametrize(
    "change", ["different_hit", "lost_hit", "hidden_hit", "wrong_scope", "skipped", "duplicate"]
)
def test_expanded_predicates_must_satisfy_all_prior_observations(change):
    rows, refs, observed, selected, raw, full, ids = _layer_inputs()
    before = study._classes(rows, refs, observed, selected, raw, ids)
    after = study._classes(rows, refs, observed, selected, full, ids, all_layers=True)
    if change == "different_hit":
        after["matches"]["AA"] = "control_2"
    elif change == "lost_hit":
        del after["matches"]["AA"]
    elif change == "hidden_hit":
        after["matches"]["BB"] = "private"
    elif change == "wrong_scope":
        before["tested"].add("absent")
    elif change == "skipped":
        after["skipped"].add("private")
    else:
        rows[11].extend([(340, "0"), (340, "0")])
    with pytest.raises(ValueError):
        study._coverage(rows, before, after, len(refs))


@pytest.mark.parametrize("change", ["mask", "duplicate", "missing", "target", "reverse", "class"])
def test_full_model_must_bind_each_normal_insert_exactly_once(change):
    rows, refs, observed, selected, _, full, ids = _layer_inputs()
    if change == "mask":
        selected[-4] = "8:C:11:10010"
    elif change == "duplicate":
        observed[-1] = observed[-2]
    elif change == "missing":
        refs["CA"] = "16"
    elif change == "target":
        selected[10] = "3:T:1:10010"
    elif change == "reverse":
        refs["6C"] = "4"
    else:
        full[-4] = full[-4].replace("C:2", "C:1")
    with pytest.raises(ValueError):
        study._classes(rows, refs, observed, selected, full, ids, all_layers=True)


def _bound_layers(folder):
    rows, refs, observed, selected, raw, full, ids = _layer_inputs(12)
    ev = object.__new__(study.Evidence)
    ev.second, ev.files = folder, {}
    for file in ("verification.json", "selection.json", "job.scr"):
        (folder / file).write_text("test")
    (folder / "observations.txt").write_text("\n".join(observed) + "\n")
    (folder / "matches.txt").write_text("source.dwg\n0:1\n1:0\nEND\n")
    info = dict(source_sha256="c" * 64)
    for key, lines, scope in [
        ("names", raw, "default_layer"),
        ("model-names", full, "all_model"),
    ]:
        path = folder / f"{key}.txt"
        path.write_text("\n".join(lines) + "\n")
        data = dict(
            schema="cader.native-reference-names.v1",
            scope=f"same_process_{scope}_insert_name_predicates",
            raw_sha256=checked_digest(path),
            source_sha256=info["source_sha256"],
            verification_sha256=checked_digest(folder / "verification.json"),
            selection_sha256=checked_digest(folder / "selection.json"),
            script_sha256=checked_digest(folder / "job.scr"),
            target_count=2,
            result=study.names._parse(raw, selected),
            btr_validity_verified=False,
            geometry_verified=False,
            complete_database=False,
            review_only=True,
            ok=False,
            retry=False,
            write_authorized=False,
            engineering_verified=False,
            signoff_verified=False,
            plot_verified=False,
        )
        if key == "model-names":
            data.update(
                schema="cader.native-model-names.v1",
                names_sha256=checked_digest(folder / "names.json"),
                result=study.model_names._parse(full, selected, raw),
            )
        record(folder / f"{key}.json", data)
    return ev, rows, refs, selected, list(ids.values()), info


def test_full_layer_study_binds_both_transcripts(tmp_path):
    inputs = _bound_layers(tmp_path)
    base, _ = study._read_names(*inputs)
    model, result = study._read_names(*inputs, default=base)
    assert result["classes"] == 14 and result["additional_classes"] == 12
    assert result["controls"] == 28 and result["single_match"] == 2
    assert model["matches"] == {"AA": "private", "BB": "extra_13"}
    assert base["matches"] == {"AA": "private"}
    assert "extra_" not in json.dumps(result)


@pytest.mark.parametrize(
    "field",
    [
        "names_sha256",
        "raw_sha256",
        "verification_sha256",
        "scope",
        "result",
        "unexpected",
        "write_authorized",
        "target_count",
    ],
)
def test_full_layer_study_rejects_drift_before_counting(tmp_path, field):
    inputs = _bound_layers(tmp_path)
    base, _ = study._read_names(*inputs)
    path = tmp_path / "model-names.json"
    data = json.loads(path.read_bytes())
    data[field] = {"target_count": 2.0, "write_authorized": 0}.get(field, "wrong")
    path.write_text(json.dumps(data, indent=2))
    with pytest.raises(ValueError):
        study._read_names(*inputs, default=base)


def _bound_bands(folder):
    import test_native_reference_bands as sample

    ev = object.__new__(study.Evidence)
    ev.second, ev.files = folder, {}
    for file in ("verification.json", "selection.json", "job.scr"):
        (folder / file).write_text("test")
    (folder / "matches.txt").write_text("source.dwg\n0:1\n1:0\nEND\n")
    raw = sample.transcript()
    for path, lines in [
        ("selection.txt", sample.FLAGS),
        ("observations.txt", sample.POINTS),
        ("bands.txt", raw),
    ]:
        (folder / path).write_text("\n".join(lines) + "\n")
    info = dict(
        source_sha256="c" * 64,
        script_sha256=checked_digest(folder / "job.scr"),
        raw_sha256=checked_digest(folder / "selection.txt"),
        target_count=2,
        result=dict(
            status="confirmed", target_matches=dict(insert=2, intersection=2, default_layer=2)
        ),
        verification_sha256=checked_digest(folder / "verification.json"),
    )
    study.bands.observe(
        folder,
        (
            (info, checked_digest(folder / "selection.json")),
            {"observations.txt": checked_digest(folder / "observations.txt")},
        ),
    )
    return ev, sample.FLAGS, ["BB", "AA"], info


def test_bands_recover_ordered_intervals_without_publishing_points_or_tokens(tmp_path):
    pairs, report = study._read_bands(*_bound_bands(tmp_path))
    assert report["xy_known"] == 2 and report["controls"] == 8
    assert pairs == {
        "AA": ((float("-inf"), 0.5 - 1e-5), (2.5 + 1e-5, float("inf"))),
        "BB": ((1.5 + 1e-5, 2.5 - 1e-5), (0.5 + 1e-5, 1.5 - 1e-5)),
    }
    other = {"AA": ((-2, 1), (3, 6)), "BB": ((2.5, 3), (0, 1))}
    assert study._compare_bands(pairs, other) == dict(
        paired_xy=2,
        disjoint=1,
        overlap=1,
        unknown=0,
        same_position_verified=False,
        geometry_verified=False,
    )
    del other["AA"]
    with pytest.raises(ValueError):
        study._compare_bands(pairs, other)


@pytest.mark.parametrize("bits", ["001010", "111010", "100110", "011001", "010100"])
def test_both_neither_or_unordered_predicates_are_unknown_not_disjoint(bits):
    import test_native_reference_bands as sample

    def read(x):
        return study._bands(
            sample.FLAGS, sample.POINTS, sample.transcript(x=x), {"0": "AA", "1": "BB"}
        )

    observed = read(bits)
    assert observed["AA"][0] is None and observed["AA"][1] is not None
    result = study._compare_bands(read("101010"), observed)
    assert (result["overlap"], result["disjoint"], result["unknown"]) == (1, 0, 1)


@pytest.mark.parametrize(
    "change", ["header", "skip", "reverse", "duplicate", "target", "point", "role", "extra"]
)
def test_second_band_reader_checks_raw_counts_and_control_order(change):
    import test_native_reference_bands as sample

    raw = sample.transcript(
        reverse_controls=change == "reverse", skipped="NIL" if change == "skip" else None
    )
    points = list(sample.POINTS)
    tokens = {"0": "AA", "1": "BB"}
    if change == "header":
        raw[1] = "F:X1:1:9"
    if change == "duplicate":
        raw[8] = raw[7]
    if change == "target":
        tokens["1"] = "AA"
    if change == "point":
        points[-2] = points[-3]
    if change == "role":
        raw[9] = raw[9].replace(":T:", ":C:")
    if change == "extra":
        raw.insert(-3, raw[-4])
    with pytest.raises(ValueError):
        study._bands(sample.FLAGS, points, raw, tokens)


@pytest.mark.parametrize(
    "field",
    [
        "observations_sha256",
        "scope",
        "script_sha256",
        "selection_sha256",
        "target_count",
        "write_authorized",
        "geometry_verified",
        "result",
        "unexpected",
    ],
)
def test_band_study_requires_exact_local_receipt(tmp_path, field):
    inputs = _bound_bands(tmp_path)
    path = tmp_path / "bands.json"
    data = json.loads(path.read_bytes())
    data[field] = {"write_authorized": 0, "geometry_verified": True, "target_count": 2.0}.get(
        field, "wrong"
    )
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        study._read_bands(*inputs)


def _origin_input(folder):
    import test_native_reference_origin as sample

    ev = object.__new__(study.Evidence)
    ev.second, ev.files = folder, {}

    def put(name, data):
        (folder / name).write_text("\n".join(data) + "\n")

    put("matches.txt", ["source.dwg", "0:1", "1:0", "END"])
    put("observations.txt", sample.POINTS)
    put("selection.txt", sample.FLAGS)
    put("bands.txt", sample.PRIOR)
    put("origin.txt", sample.transcript())
    put("job.scr", ["offline"])
    evidence = {n: checked_digest(folder / n) for n in ("observations.txt", "job.scr")}
    _, h = record(folder / "entity-identity.json", dict(evidence=evidence))
    proof = record(
        folder / "verification.json",
        dict(source_sha256="c" * 64, matched_identifiers=2, independent_identity_sha256=h),
    )
    selected = study.selection.observe(folder, proof, evidence, sample.PAIRS, 11)
    bands = study.bands.observe(folder, selected)
    study.origin.observe(folder, bands)
    ids = ["BB", "AA"]
    coarse, _ = study._read_bands(ev, sample.FLAGS, ids, selected[0][0])
    return ev, sample.FLAGS, ids, coarse


def test_fixed_predicates_compare_refined_intervals_for_the_same_identity(tmp_path):
    inputs = _origin_input(tmp_path)
    refined, parsed = study._read_origin(*inputs)
    assert parsed["xy_known"] == 2 and parsed["near_origin"] == parsed["outside"] == 1
    assert study._central(refined) == {"AA"}
    assert refined["AA"] == ((-9e-5, 9e-5), (-9e-5, 9e-5))
    assert study._compare_bands(refined, inputs[3])["overlap"] == 2
    assert study._compare_bands(refined, {"AA": refined["BB"], "BB": (None, None)})["disjoint"] == 1


@pytest.mark.parametrize(
    "field",
    [
        "scope",
        "observations_sha256",
        "result",
        "bands_sha256",
        "raw_sha256",
        "target_count",
        "ok",
        "write_authorized",
        "geometry_verified",
        "unknown",
    ],
)
def test_origin_comparison_requires_complete_fresh_evidence(tmp_path, field):
    args = _origin_input(tmp_path)
    file = tmp_path / "origin.json"
    info = json.loads(file.read_bytes())
    info[field] = {"target_count": 2.0, "ok": 0, "geometry_verified": True}.get(field, "stale")
    file.write_text(json.dumps(info, indent=2))
    with pytest.raises(ValueError):
        study._read_origin(*args)


@pytest.mark.parametrize(
    "change", ["order", "token", "width", "count", "extra", "missing", "header"]
)
def test_origin_reader_independently_checks_each_slot_and_header(tmp_path, change):
    import test_native_reference_origin as sample

    _, _, _, coarse = _origin_input(tmp_path)
    raw = sample.transcript()
    t = {"0": "AA", "1": "BB"}
    if change == "order":
        raw[5], raw[6] = raw[6], raw[5]
    if change == "token":
        t["0"] = "BB"
    if change == "width":
        raw[6] += "0"
    if change == "count":
        raw[1] = "F:X1:2:7"
    if change == "extra":
        raw.insert(-3, raw[-4])
    if change == "missing":
        del raw[-4]
    if change == "header":
        raw[2] = raw[1]
    with pytest.raises(ValueError):
        study._refined(coarse, t, sample.PRIOR, raw)


def test_origin_reader_withholds_dead_bands_and_disjoint_coarse_intersections(tmp_path):
    import test_native_reference_origin as sample

    _, _, _, coarse = _origin_input(tmp_path)
    actual = study._refined(
        coarse,
        {"0": "AA", "1": "BB"},
        sample.PRIOR,
        sample.transcript(first="00100110", last="10100110"),
    )
    assert actual["AA"][0] is None and actual["AA"][1] is not None
    assert actual["BB"] == (None, None)
    assert not study._central(actual)


def _anonymous_records():
    def block(key, size):
        return [
            (0, "BLOCK_RECORD"),
            (5, key),
            (102, "{BLKREFS"),
            *((331, str(i)) for i in range(size)),
            (102, "}"),
        ]

    records = [[(0, "BLOCK_RECORD"), (5, k), (340, v)] for k, v in [("1", "A"), ("2", "B")]] + [
        block("3", 2),
        block("4", 3),
        block("5", 0),
    ]
    mode = "source.dwg:0:4"
    raw = [
        mode,
        "P:0:2:PASS:PASS",
        "B:0:3",
        "B:1:2",
        "B:2:0",
        "C:0:0",
        "C:1:0",
        "C:2:1",
        "T:0:-",
        "T:1:-",
        "DONE",
        mode,
        "END",
    ]
    expected = [("C", "1")] * 3 + [("T", "1"), ("T", "0")]
    observed = ["S:40:INSERT", "S:41:INSERT", "S:30:INSERT", "U:S:0", "U:S:1"]
    return records, raw, expected, observed, {"40": "4", "41": "4", "30": "3"}


def test_reverse_controls_compare_populations_not_table_positions():
    inputs = _anonymous_records()
    parsed, summary = study._blkrefs(*inputs)
    assert parsed == {"status": "done", "control_count": 3, "block_records": 3, "links": 5}
    assert summary == dict(
        record_classes=3,
        record_populations_match=True,
        control_target_classes=2,
        matching_model_controls=3,
        unmatched_audit_tokens=2,
        layout_records_excluded=2,
        target_block_verified=False,
        review_only=True,
    )
    inputs[0].reverse()
    assert study._blkrefs(*inputs) == (parsed, summary)


@pytest.mark.parametrize(
    "failure",
    [
        "omitted",
        "layout",
        "layout_link",
        "duplicate_layout",
        "record",
        "control",
        "type",
        "missing",
        "collision",
        "sizes",
        "positive",
        "probe",
        "alias",
    ],
)
def test_reverse_controls_refuse_incomplete_or_new_findings(failure):
    inp = _anonymous_records()
    records, raw, _, observed, refs = inp
    if failure == "omitted":
        records.pop()
    elif failure == "layout":
        records[0].pop()
    elif failure == "layout_link":
        records[0].append((331, "A1"))
    elif failure == "duplicate_layout":
        records.append(records[0])
    elif failure == "record":
        records[2].append((331, "A2"))
    elif failure == "control":
        observed[1] = "S:40:INSERT"
    elif failure == "type":
        observed[0] = "S:40:LINE"
    elif failure == "missing":
        observed.pop()
    elif failure == "collision":
        refs["30"] = "4"
    elif failure == "sizes":
        raw[2:4] = ["B:0:2", "B:1:3"]
    elif failure == "positive":
        raw[8] = "T:0:0"
    elif failure == "probe":
        raw[1:-2] = ["P:0:2:NONE:NONE", "NO_GROUP"]
    elif failure == "alias":
        refs["41"] = "3"
    with pytest.raises(ValueError):
        study._blkrefs(*inp)


def test_new_control_mode_is_opt_in_and_needs_two_distinct_local_runs(capsys):
    for argv in [["--blkrefs"], ["--blkrefs", "a", "a"], ["--blkrefs", "..", "b"]]:
        assert study.main(argv) == 1
        assert json.loads(capsys.readouterr().out) == {"status": "unverified"}


def _other_example():
    rows = [
        [(0, "CLASS"), (1, "ACAD_TABLE"), (2, "AcDbTable"), (91, 2), (281, 1)],
        [(0, "BLOCK_RECORD"), (5, "1"), (2, "*Model_Space"), (340, "F1")],
        [(0, "BLOCK_RECORD"), (5, "2"), (2, "*Paper_Space"), (340, "F2")],
    ]
    for i, name in enumerate(("control-a", "control-b", "*T1", "*T2")):
        rows.append(
            [
                (0, "BLOCK_RECORD"),
                (5, str(i + 3)),
                (2, name),
                (340, "0"),
                (102, "{BLKREFS"),
                (331, str(40 + i)),
                (102, "}"),
            ]
        )
    for owner, name in (("5", "*T1"), ("6", "*T2")):
        rows.append([(0, "BLOCK"), (330, owner), (2, name), (70, 1)])
        rows.extend([[(0, k), (330, owner)] for k in ["LINE"] * 9 + ["MTEXT"] * 5 + ["ENDBLK"]])
    rows.extend(
        [
            [(0, "SECTION"), (2, "ENTITIES")],
            [(0, "HATCH"), (5, "44"), (330, "1")],
            [(0, "INSERT"), (5, "55"), (330, "1")],
        ]
    )
    observed = [
        "S:40:INSERT",
        "S:41:INSERT",
        *(f"S:{h}:OTHER" for h in range(42, 46)),
        "U:S:6:ENTGET_NIL",
        "U:S:7:ENTGET_NIL",
    ]
    mode = "source.dwg:0:4"
    head = ["B:0:1", "B:1:1", "B:2:1", "B:3:1", "C:0:0", "C:1:1"]
    reverse = [mode, "P:0:1:PASS:PASS", *head, "T:0:-", "T:1:-", "DONE", mode, "END"]
    raw = [
        mode,
        *head,
        "O:2:ACAD_TABLE:2:?:2",
        "O:3:ACAD_TABLE:3:?:3",
        "O:4:HATCH:-:-:-",
        "O:5:HATCH:-:-:-",
        "DONE",
        mode,
        "END",
    ]
    return rows, observed, reverse, raw, {"44"}


def test_v7_other_controls_distinguish_type_name_and_pointer():
    result, summary = study._other_profile(*_other_example())
    assert result["types"] == {"ACAD_TABLE": 2, "HATCH": 2}
    assert summary == dict(
        observed=4,
        acad_table=2,
        hatch=2,
        matched_anonymous_table_bodies=2,
        group2_matches=2,
        group342_unresolved=2,
        group342_matches=0,
        hatch_in_dxf_prefix=1,
        hatch_in_both_audits=1,
        hatch_observation_only=1,
        target_block_verified=False,
        geometry_verified=False,
        review_only=True,
    )
    assert all(key not in json.dumps(summary) for key in ("*T1", "control-a", "O:2", "44"))


@pytest.mark.parametrize(
    "change",
    [
        "class_count",
        "class_kind",
        "flag",
        "anonymous",
        "missing_member",
        "owner",
        "reverse",
        "record_order",
        "group2",
        "resolved",
        "absent",
        "name_absent",
        "probe_reordered",
        "swap_classes",
        "negative_link",
        "negative_type",
        "type",
        "negative_pointer",
        "negative_in_prefix",
        "negative_audit",
        "negative_audit_missing",
        "hidden_control",
    ],
)
def test_v7_refuses_unsupported_members_and_forged_polarities(change):
    rows, observed, reverse, raw, audited = _other_example()
    if change == "class_count":
        rows[0][3] = (91, 1)
    elif change == "class_kind":
        rows[0][2] = (2, "Unknown")
    elif change == "flag":
        rows[7][-1] = (70, 0)
    elif change == "anonymous":
        rows[5][2] = (2, "*D1")
    elif change == "missing_member":
        rows.pop(8)
    elif change == "owner":
        rows[8][1] = (330, "6")
    elif change == "reverse":
        rows[5][-2] = (331, "44")
    elif change == "record_order":
        rows[3], rows[4] = rows[4], rows[3]
    elif change == "group2":
        raw[7] = "O:2:ACAD_TABLE:2:?:3"
    elif change == "resolved":
        raw[7] = "O:2:ACAD_TABLE:2:2:2"
    elif change == "absent":
        raw[7] = "O:2:ACAD_TABLE:2:-:2"
    elif change == "name_absent":
        raw[7] = "O:2:ACAD_TABLE:2:?:-"
    elif change == "probe_reordered":
        raw[7], raw[8] = raw[8], raw[7]
    elif change == "swap_classes":
        raw[7:9] = ["O:2:ACAD_TABLE:3:?:3", "O:3:ACAD_TABLE:2:?:2"]
        assert study.other._parse(raw, observed, reverse)["status"] == "done"
    elif change == "negative_link":
        raw[9] = "O:4:HATCH:2:-:-"
    elif change == "negative_type":
        raw[10] = "O:5:UNLISTED:-:-:-"
    elif change == "type":
        raw[7] = "O:2:TABLE:2:?:2"
    elif change == "negative_pointer":
        raw[9] = "O:4:HATCH:-:?:-"
    elif change == "negative_in_prefix":
        rows[-2][1] = (5, "42")
    elif change == "negative_audit":
        audited.add("42")
    elif change == "negative_audit_missing":
        audited.clear()
    elif change == "hidden_control":
        observed[4] = "S:44:LINE"
    with pytest.raises(ValueError):
        study._other_profile(rows, observed, reverse, raw, audited)


def _other_evidence(root, version=7):
    rows, observed, reverse, raw, _ = _other_example()
    ev = object.__new__(study.Evidence)
    ev.run = root
    ev.first = root / "first"
    ev.second = root / "second"
    ev.files = {}
    ev.first.mkdir()
    b = ev.second
    b.mkdir()
    expected = [("C", "1")] * 2 + [("C", "0")] * 4 + [("T", "0"), ("T", "1")]
    if version == 8:
        expected.extend(("T", str(i)) for i in range(2, 5))
        observed.extend(f"U:S:{i + 6}:ENTGET_NIL" for i in range(2, 5))
        reverse[-3:-3] = [f"T:{i}:-" for i in range(2, 5)]
    target_count = sum(phase == "T" for phase, value in expected)
    for folder in (ev.first, b):
        (folder / "console.log").write_text(
            "start _.AUDIT _No " + "AcDbHatch(44)\n" * 4 + "_.QUIT", "utf-16le"
        )
    (root / "source.dwg").write_bytes(b"AC1021")
    record(
        b / "entity-identity.json",
        dict(audit=dict(errors=2 + target_count, invalid_reference_ids=target_count)),
    )
    (b / "job.scr").write_bytes(
        study.blkrefs._script(b, expected, other_types=version >= 7, extended=version == 8)
    )
    for name, lines in (("observations", observed), ("blkrefs", reverse), ("other-types", raw)):
        (b / (name + ".txt")).write_text("\n".join(lines) + "\n", "ascii")
    _, sel = record(b / "selection.json", {"fixture": True})
    _, verified = record(b / "verification.json", {"fixture": True})
    base = dict(
        source_sha256=checked_digest(root / "source.dwg"),
        verification_sha256=verified,
        script_sha256=checked_digest(b / "job.scr"),
        target_count=target_count,
        btr_validity_verified=False,
        geometry_verified=False,
        complete_database=False,
        review_only=True,
        ok=False,
        retry=False,
        write_authorized=False,
        engineering_verified=False,
        signoff_verified=False,
        plot_verified=False,
    )
    report, sha = record(
        b / "blkrefs.json",
        dict(
            **base,
            schema="cader.native-reference-blkrefs.v1",
            scope="uninterpreted_block_record_reverse_links",
            selection_sha256=sel,
            observations_sha256=checked_digest(b / "observations.txt"),
            raw_sha256=checked_digest(b / "blkrefs.txt"),
            result=study.blkrefs._parse(reverse, expected),
        ),
    )
    prior, digest = record(
        b / "other-types.json",
        {
            **report,
            "schema": "cader.native-other-types.v1",
            "scope": "readable_model_other_only",
            "blkrefs_sha256": sha,
            "raw_sha256": checked_digest(b / "other-types.txt"),
            "result": study.other._parse(raw, observed, reverse),
        },
    )
    if version == 8:
        lines = [*reverse[:2], *(f"T:{i}:NIL" for i in range(5)), *reverse[-3:]]
        (b / "extended.txt").write_text("\n".join(lines) + "\n", "ascii")
        record(
            b / "extended.json",
            {
                **prior,
                "schema": "cader.native-extended-entget.v1",
                "scope": "existing_unreadable_identity_only",
                "other_types_sha256": digest,
                "raw_sha256": checked_digest(b / "extended.txt"),
                "result": study.ext._parse(lines, reverse, expected),
            },
        )
    return ev, rows, expected, {"40": "3", "41": "4"}, base


@pytest.mark.parametrize("version", [6, 7])
def test_existing_blkrefs_can_read_both_scripts_but_only_v7_certifies_extension(tmp_path, version):
    args = _other_evidence(tmp_path, version)
    assert "other_types" not in study._read_blkrefs(*args)
    if version == 6:
        with pytest.raises(ValueError):
            study._read_blkrefs(*args, other_types=True)
    else:
        assert study._read_blkrefs(*args, other_types=True)["other_types"]["hatch"] == 2


@pytest.mark.parametrize(
    "change",
    [
        "old_job",
        "line_end",
        "audit",
        "duplicate",
        "scope",
        "extra",
        "authority",
        "parent",
        "source",
        "observations",
        "selection",
        "verification",
        "result",
        "hashed_raw",
    ],
)
def test_v7_evidence_requires_whole_script_and_exact_report(tmp_path, change):
    args = _other_evidence(tmp_path)
    ev = args[0]
    b = ev.second
    path = b / "other-types.json"
    data = json.loads(path.read_bytes())
    if change == "old_job":
        (b / "job.scr").write_bytes(study.blkrefs._script(b, args[2]))
    elif change == "line_end":
        job = b / "job.scr"
        job.write_bytes(job.read_bytes().replace(b"\n", b"\r\n", 1))
    elif change == "audit":
        (ev.first / "console.log").write_text("start _.AUDIT _No AcDbHatch(45) _.QUIT", "utf-16le")
    elif change == "duplicate":
        path.write_bytes(path.read_bytes() + b"\n")
    elif change == "scope":
        data["scope"] = "anything"
    elif change == "extra":
        data["ignored"] = False
    elif change == "authority":
        data["write_authorized"] = True
    elif change == "parent":
        data["blkrefs_sha256"] = "f" * 64
    elif change in ("source", "observations", "selection", "verification"):
        data[change + "_sha256"] = "e" * 64
    elif change == "result":
        data["result"]["pointer_matches"] = 1
    elif change == "hashed_raw":
        raw = b / "other-types.txt"
        raw.write_bytes(raw.read_bytes().replace(b"O:2:ACAD_TABLE:2:?:2", b"O:2:ACAD_TABLE:2:2:2"))
        data["raw_sha256"] = checked_digest(raw)
        data["result"].update(pointer_matches=1, pointer_unresolved=1)
    if change != "duplicate":
        path.write_text(json.dumps(data, indent=2), "utf8")
    with pytest.raises(ValueError):
        study._read_blkrefs(*args, other_types=True)


def test_other_types_mode_binds_every_previous_stage(monkeypatch, capsys):
    flags = []

    def replaced(run, **kwargs):
        flags.append(kwargs)
        raise ValueError("private failure")

    monkeypatch.setattr(study, "_study", replaced)
    assert study.main(["--other-types", "a", "b"]) == 1
    assert flags == [
        dict(
            with_names=True,
            expanded=True,
            with_bands=True,
            fixed=True,
            papers=True,
            with_presence=True,
            with_blkrefs=True,
            other_types=True,
        )
    ]
    assert json.loads(capsys.readouterr().out) == {"status": "unverified"}


def test_v8_historical_lower_level_modes_omit_extension(tmp_path):
    args = _other_evidence(tmp_path, 8)
    assert "extended_entget" not in study._read_blkrefs(*args, other_types=True)
    assert "extended_entget" not in study._read_blkrefs(*args)
    result = study._read_blkrefs(*args, other_types=True, extended=True)
    assert result["extended_entget"] == dict(
        healthy_insert_controls=2,
        extended_attempts=5,
        extended_nil=5,
        target_block_verified=False,
        source_field_loss_verified=False,
    )
    with pytest.raises(ValueError):
        study._read_blkrefs(*args, extended=True)


@pytest.mark.parametrize("version", [6, 7])
def test_v8_never_adopts_a_prior_command(tmp_path, version):
    with pytest.raises(ValueError):
        study._read_blkrefs(*_other_evidence(tmp_path, version), other_types=True, extended=True)


@pytest.mark.parametrize(
    "failure",
    [
        "scope",
        "schema",
        "parent",
        "other",
        "hash",
        "identity",
        "control",
        "count",
        "nil",
        "extra",
        "approval",
        "sampled",
        "prefix",
        "forged_positive",
        "forged_error",
        "controls_swapped",
        "extra_bytes",
        "same_size",
        "duplicate",
        "oversize",
    ],
)
def test_v8_refuses_unbound_claims_and_forged_discoveries(tmp_path, failure):
    args = _other_evidence(tmp_path, 8)
    b = args[0].second
    path = b / "extended.json"
    data = json.loads(path.read_bytes())
    raw = b / "extended.txt"
    if failure == "scope":
        data["scope"] = "source"
    elif failure == "schema":
        data["schema"] = "old"
    elif failure == "parent":
        data["other_types_sha256"] = "0" * 64
    elif failure == "other":
        (b / "other-types.txt").write_bytes(b"x")
    elif failure == "hash":
        data["raw_sha256"] = "b" * 64
    elif failure == "identity":
        data["verification_sha256"] = "c" * 64
    elif failure == "control":
        data["result"]["controls_verified"] = 1
    elif failure == "count":
        data["target_count"] = 4
    elif failure == "nil":
        data["result"]["outcomes"]["nil"] = 4
    elif failure == "extra":
        data["read_object"] = "private"
    elif failure == "approval":
        data["write_authorized"] = True
    elif failure == "sampled":
        data["result"]["attempted"] = 1
    elif failure == "prefix":
        file = b / "job.scr"
        file.write_bytes(b"(princ)\n" + file.read_bytes())
    elif failure.startswith("forged_"):
        state = "PRESENT" if failure == "forged_positive" else "ERROR"
        raw.write_bytes(raw.read_bytes().replace(b"T:0:NIL", f"T:0:{state}".encode()))
        data["result"]["outcomes"]["nil"] = 4
        data["result"]["outcomes"][state.lower()] = 1
        data["raw_sha256"] = checked_digest(raw)
    elif failure == "controls_swapped":
        raw.write_bytes(raw.read_bytes().replace(b"P:0:1:", b"P:1:0:"))
        data["raw_sha256"] = checked_digest(raw)
    elif failure == "extra_bytes":
        raw.write_bytes(raw.read_bytes() + b"\n")
        data["raw_sha256"] = checked_digest(raw)
    elif failure == "same_size":
        raw.write_bytes(raw.read_bytes().replace(b"T:2:NIL", b"T:1:NIL"))
        data["raw_sha256"] = checked_digest(raw)
    elif failure == "duplicate":
        path.write_bytes(path.read_bytes() + b"\n")
    elif failure == "oversize":
        raw.write_bytes(b"x" * (study.ext.MAX_BYTES + 1))
        data["raw_sha256"] = checked_digest(raw)
    if failure != "duplicate":
        path.write_text(json.dumps(data, indent=2), "utf8")
    with pytest.raises(ValueError):
        study._read_blkrefs(*args, other_types=True, extended=True)


def test_extended_mode_accepts_only_one_run_and_exports_only_counts(tmp_path, monkeypatch, capsys):
    args = _other_evidence(tmp_path, 8)
    result = study._read_blkrefs(*args, other_types=True, extended=True)
    calls = []

    def fake(run, **flags):
        calls.append((run, flags))
        return {
            "family": "private",
            "summary": {
                "audited_references": 5,
                "audited_without_reverse_link": 5,
                "native_reverse_controls": result,
                "sensitive": "private",
            },
        }

    monkeypatch.setattr(study, "_study", fake)
    for argv in (["--extended"], ["--extended", "older", "second"]):
        assert study.main(argv) == 1
        assert json.loads(capsys.readouterr().out) == {"status": "unverified"}
    assert study.main(["--extended", "current"]) == 0
    assert calls == [("current", {"extended": True})]
    raw = capsys.readouterr().out
    assert "private" not in raw and "current" not in raw and "T:0" not in raw
    info = json.loads(raw)
    assert info["run_count"] == 1 and info["extended_nil"] == 5 and info["review_only"]
    assert not any(
        info[k]
        for k in (
            "write_authorized",
            "retry",
            "source_btr_state_verified",
            "ok",
            "complete_database",
            "engineering_verified",
        )
    )
