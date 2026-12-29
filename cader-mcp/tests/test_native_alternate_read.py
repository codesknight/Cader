"""An exported relationship never proves a source relationship or losslessness."""

import json
import sys
from pathlib import Path
from uuid import UUID

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "benchmark"))
try:
    import native_alternate_read as alt
finally:
    sys.path.pop(0)


def encode(rows):
    return "".join(f"{k}\n{v}\n" for k, v in rows).encode()


def drawing(case="ordinary"):
    label = "changed" if case == "renamed" else "sample"
    rows = [
        (0, "SECTION"),
        (2, "HEADER"),
        (9, "$ACADVER"),
        (1, "AC1021"),
        (0, "ENDSEC"),
        (0, "SECTION"),
        (2, "CLASSES"),
        (0, "ENDSEC"),
        (0, "SECTION"),
        (2, "TABLES"),
        (0, "TABLE"),
        (2, "BLOCK_RECORD"),
        (0, "BLOCK_RECORD"),
        (5, "1"),
        (2, "*Model_Space"),
        (340, "10"),
    ]
    if case == "conflict":
        rows += [(102, "{BLKREFS"), (331, "ABCDEF"), (102, "}")]
    rows += [(0, "BLOCK_RECORD"), (5, "2"), (2, label), (102, "{BLKREFS"), (331, "41")]
    if case not in ("conflict", "no_link"):
        rows.append((331, "ABCDEF"))
    rows += [(102, "}"), (0, "ENDTAB"), (0, "ENDSEC"), (0, "SECTION"), (2, "BLOCKS")]
    for key, name in (("1", "*Model_Space"), ("2", label)):
        rows += [
            (0, "BLOCK"),
            (5, key + "1"),
            (330, key),
            (2, name),
            (70, 4 if key == "2" and case == "external" else 0),
        ]
        if case == "substitute" and key == "2":
            rows += [(0, "LINE"), (5, "99"), (330, "2")]
        rows += [(0, "ENDBLK"), (5, key + "2"), (330, key)]
    rows += [
        (0, "ENDSEC"),
        (0, "SECTION"),
        (2, "ENTITIES"),
        (0, "INSERT"),
        (5, "41"),
        (330, "1"),
        (2, label),
        (10, 1),
        (20, 2),
    ]
    if case != "omitted":
        rows += [
            (0, "CIRCLE" if case == "reused" else "INSERT"),
            (5, "ABCDEF"),
            (330, "2" if case == "wrong_owner" else "1"),
        ]
        if case != "no_name":
            rows.append((2, "orphan" if case == "orphan" else label))
        if case != "no_point":
            rows += [(10, 3), (20, 4)]
    return encode([*rows, (0, "ENDSEC"), (0, "SECTION"), (2, "OBJECTS"), (0, "ENDSEC"), (0, "EOF")])


def reference():
    return alt.Baseline(
        "a" * 64,
        "failed_native_audits",
        {"41": "INSERT"},
        {"2": "sample"},
        {"41": "2"},
        {"41": (1, 2, 0)},
        {"ABCDEF"},
        {"41": "INSERT"},
        {"2": []},
    )


@pytest.mark.parametrize(
    "case,expected",
    [
        ("ordinary", "agreement_within_export_only"),
        ("external", "special_or_external_record"),
        ("omitted", "omitted"),
        ("renamed", "new_or_renamed_record"),
        ("no_link", "no_reverse_link"),
        ("conflict", "conflicting_reverse_link"),
        ("substitute", "changed_record_membership"),
        ("no_point", "no_insertion_point"),
        ("no_name", "no_name"),
        ("orphan", "unregistered_name"),
        ("wrong_owner", "outside_model_or_wrong_owner"),
        ("reused", "retyped_or_reused"),
    ],
)
def test_audited_outcome_stays_export_only(case, expected):
    report = alt._compare(reference(), alt._index(drawing(case)), "supplied_hashes_only")
    assert report["audited_export_observations"] == {expected: 1}
    assert not any(
        report[k]
        for k in (
            "ok",
            "write_authorized",
            "retry",
            "complete_database",
            "lossless_verified",
            "repair_excluded",
            "independent_producer_verified",
            "source_btr_state_verified",
        )
    )
    assert "ABCDEF" not in json.dumps(report) and "sample" not in json.dumps(report)


@pytest.mark.parametrize(
    "change",
    [
        lambda b: b[:-4],
        lambda b: b + b"0\nEOF\n",
        lambda b: b.replace(b"5\nABCDEF", b"5\n41"),
        lambda b: b.replace(b"5\n41\n", b"5\nAB\n5\n41\n"),
        lambda b: b.replace(b"102\n{BLKREFS", b"102\n{OTHER"),
        lambda b: b.replace(b"331\n41\n", b"331\n41\n331\n41\n"),
        lambda b: b.replace(b"2\nOBJECTS", b"2\nENTITIES"),
        lambda b: b.replace(b"20\n4\n", b"20\nNaN\n"),
        lambda b: b.replace(b"0\nENDSEC\n", b"", 1),
        lambda b: b.replace(b"AC1021", b"AC1009"),
        lambda b: b.replace(b"330\n1\n", b"330\n1\n330\n2\n"),
    ],
)
def test_duplicate_ambiguous_or_partial_exports_rejected(change):
    with pytest.raises(ValueError):
        alt._index(change(drawing()))


def test_other_handle_is_only_a_substitute():
    doc = alt._index(drawing().replace(b"ABCDEF", b"BEEF"))
    result = alt._compare(reference(), doc, "supplied_hashes_only")
    assert result["extra_model_handles"] == 1 and result["audited_export_observations"] == {
        "omitted": 1
    }


@pytest.mark.parametrize("change", ["none", "source", "export", "manifest", "duplicate"])
def test_external_digest_binding_without_producer_claim(tmp_path, monkeypatch, change):
    root = tmp_path / ".cader" / "runs"
    monkeypatch.setattr(alt.reverse, "ROOT", root)
    folder = root / f"alternate-{UUID(int=8)}"
    folder.mkdir(parents=True)
    source = b"AC1021" + b"X" * 70
    result = drawing()
    sha = alt.digest(source)
    record = json.dumps(
        dict(
            schema="cader.alternate-export.v1", source_sha256=sha, export_sha256=alt.digest(result)
        )
    )
    if change == "duplicate":
        record = '{"source_sha256":"bad",' + record[1:]
    if change == "manifest":
        record = record.replace(sha, "bad")
    (folder / "source.dwg").write_bytes(source + (b"!" if change == "source" else b""))
    (folder / "result.dxf").write_bytes(result + (b"!" if change == "export" else b""))
    (folder / "evidence.json").write_text(record)
    bundle = alt.Inputs(folder.name)
    if change == "none":
        assert alt._second(bundle, sha)[1] == "supplied_hashes_only"
        (folder / "evidence.json").write_text("{}")
        with pytest.raises(ValueError):
            bundle.check()
    else:
        with pytest.raises(ValueError):
            alt._second(bundle, sha)


def test_fail_closed_no_path_echo(capsys):
    assert alt.main(["../private", "alternate-ABC"]) == 1
    assert json.loads(capsys.readouterr().out) == {"status": "unverified"}


def test_help_reads_no_inputs(monkeypatch, capsys):
    monkeypatch.setattr(alt, "Inputs", lambda *_: pytest.fail("unexpected input access"))
    assert alt.main(["--help"]) == 0
    text = capsys.readouterr().out
    assert text.startswith("Usage: native_alternate_read.py engineering-UUID ")
    for word in ("AC1032", "ACDSDATA", "read-only", "single-attribute", "five schemas"):
        assert word in text
    assert alt.main(["--help", "private"]) == 1
    assert json.loads(capsys.readouterr().out) == {"status": "unverified"}


@pytest.mark.parametrize(
    "before,after",
    [
        ("5\n99\n330\n2\n", "5\n99\n330\n1\n"),
        ("5\n99\n330\n2\n", "5\n99\n"),
        ("5\n99\n330\n2\n", "5\n99\n330\nBEEF\n"),
        ("5\n99\n330\n2\n", "5\n99\n100\nAcDbEntity\n330\n2\n"),
        ("5\n99\n330\n2\n", "5\n99\n330\n2\n67\n1\n"),
        ("5\n99\n330\n2\n", "5\n99\n330\n2\n410\nModel\n"),
        ("2\nsample\n70\n", "2\nsample\n3\nwrong\n70\n"),
        (
            "0\nENDTAB\n",
            "0\nENDTAB\n0\nTABLE\n2\nDIMSTYLE\n0\nDIMSTYLE\n105\nABCDEF\n0\nENDTAB\n",
        ),
        ("5\nABCDEF\n330\n1\n", "5\nABCDEF\n330\n1\n67\n1\n"),
        ("5\nABCDEF\n330\n1\n", "5\nABCDEF\n330\n1\n410\nLayout1\n"),
        ("5\nABCDEF\n330\n1\n", "5\nABCDEF\n330\n1\n100\nAcDbEntity\n330\n2\n"),
    ],
)
def test_false_member_or_layout_agreement_rejected(before, after):
    data = drawing("substitute")
    baseline = reference()
    baseline.members["2"] = [("LINE", "99")]
    report = alt._compare(baseline, alt._index(data), "supplied_hashes_only")
    assert report["audited_export_observations"] == {"agreement_within_export_only": 1}
    assert data.count(before.encode()) == 1
    with pytest.raises(ValueError):
        alt._index(data.replace(before.encode(), after.encode()))


def test_reactor_and_counted_hatch_boundary_are_not_owners():
    hatch = encode(
        [
            (0, "HATCH"),
            (5, "99"),
            (102, "{ACAD_REACTORS"),
            (330, "BEEF"),
            (102, "}"),
            (330, "2"),
            (100, "AcDbEntity"),
            (100, "AcDbHatch"),
            (71, 1),
            (91, 1),
            (92, 2),
            (97, 1),
            (330, "41"),
            (75, 0),
        ]
    )
    raw = drawing("substitute").replace(b"0\nLINE\n5\n99\n330\n2\n", hatch)
    assert alt._index(raw).members["2"] == [("HATCH", "99")]
    with pytest.raises(ValueError):
        alt._index(raw.replace(b"97\n1\n", b"97\n2\n"))


@pytest.mark.parametrize("parent,child", [("INSERT", "ATTRIB"), ("POLYLINE", "VERTEX")])
def test_embedded_children_bind_their_parent(parent, child):
    lead = encode([(0, parent), (5, "99"), (330, "2"), (66, 1)])
    if parent == "INSERT":
        lead += encode([(2, "sample"), (10, 0), (20, 0)])
    member = encode([(0, child), (5, "A1"), (330, "99")])
    end = encode([(0, "SEQEND"), (5, "A2"), (330, "99")])
    raw = drawing("substitute").replace(b"0\nLINE\n5\n99\n330\n2\n", lead + member + end)
    assert alt._index(raw).members["2"] == [(parent, "99"), (child, "A1"), ("SEQEND", "A2")]
    for broken in (
        raw.replace(lead, b""),
        raw.replace(member, b""),
        raw.replace(end, b""),
        raw.replace(b"330\n99\n", b"330\n2\n", 1),
        raw.replace(member, member + encode([(67, 1)])),
        raw.replace(end, end.replace(b"330\n99\n", b"330\n2\n")),
    ):
        with pytest.raises(ValueError):
            alt._index(broken)


@pytest.fixture
def native_rows(monkeypatch):
    pytest.importorskip("ezdxf")
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    import eagle_sheet_support
    import native_attribute_chains as attributes
    from test_eagle_sheet_support import _example, _pick

    _, rows = _example(eagle_sheet_support, 2)
    layout = dict(_pick(rows, "BLOCK_RECORD", "*Model_Space"))[340]
    thumbnail = [
        (0, "ACDSRECORD"),
        (90, 0),
        (2, "AcDbDs::ID"),
        (280, 10),
        (320, layout),
        (2, "Thumbnail_Data"),
        (280, 15),
        (94, 129),
        (310, b"a" * 127),
        (310, b"bc"),
    ]
    rows[-2:-2] = [*attributes._schemas(), thumbnail]
    return rows


def _binary(rows):
    from test_eagle_sheet_support import _pack

    return _pack(([], rows))[1]


def _registered(data, pin):
    import native_alternate_acds

    return native_alternate_acds.read(data, pin).index


def test_registered_profile_needs_digest_and_complete_binary(native_rows):
    from test_eagle_sheet_support import _pick

    data = _binary(native_rows)
    doc = _registered(data, alt.digest(data))
    assert len(doc.model_items) == 3 and len(doc.inserts) == len(doc.reverse) == 2
    assert dict(_pick(native_rows, "DIMSTYLE"))[105] in doc.ids
    with pytest.raises(ValueError):
        alt._index(data)
    with pytest.raises(ValueError):
        _registered(data, "0" * 64)
    for raw in (data[:-1], data + b"\x00", drawing()):
        with pytest.raises(ValueError):
            _registered(raw, alt.digest(raw))


@pytest.mark.parametrize(
    "kind,index,replacement",
    [
        ("ACDSSCHEMA", 2, (1, "other")),
        ("ACDSRECORD", 4, (320, "ABCDE")),
        ("ACDSRECORD", 7, (94, 128)),
        ("ACDSRECORD", 8, (310, b"x" * 126)),
        ("ACDSRECORD", 9, (310, b"x")),
        ("ACDSRECORD", 9, (311, b"bc")),
        ("ATTRIB", 2, (330, "ABCDE")),
        ("SEQEND", 2, (330, "ABCDE")),
        ("BLOCK", 2, (330, "ABCDE")),
        ("LINE", 2, (330, "ABCDE")),
        ("INSERT", 7, (2, "elsewhere")),
    ],
)
def test_rehashed_unsupported_native_records_rejected(native_rows, kind, index, replacement):
    from test_eagle_sheet_support import _pick

    row = _pick(native_rows, kind)
    assert row[index] != replacement
    row[index] = replacement
    raw = _binary(native_rows)
    with pytest.raises(ValueError, match="^unverified native export$"):
        _registered(raw, alt.digest(raw))


@pytest.mark.parametrize("kind", ["ACDSSCHEMA", "ACDSRECORD", "SEQEND", "ENDBLK", "EOF"])
def test_missing_native_body_or_thumbnail_rejected(native_rows, kind):
    from test_eagle_sheet_support import _pick

    native_rows.remove(_pick(native_rows, kind))
    raw = _binary(native_rows)
    with pytest.raises(ValueError, match="^unverified native export$"):
        _registered(raw, alt.digest(raw))


@pytest.mark.parametrize("thumbnail", [True, False])
def test_native_registration_checks_loader_survey_and_receipt(
    native_rows, tmp_path, monkeypatch, thumbnail
):
    from test_eagle_sheet_support import _pick

    if not thumbnail:
        del native_rows[native_rows.index(_pick(native_rows, "SECTION", "ACDSDATA")) : -1]
    root = tmp_path / ".cader" / "runs"
    monkeypatch.setattr(alt.reverse, "ROOT", root)
    folder = root / f"engineering-{UUID(int=32)}"
    work = folder / "dwg-read"
    work.mkdir(parents=True)
    source = b"AC1032" + b"X" * 70  # Synthetic envelope only.
    sha = alt.digest(source)
    for directory in (folder, work):
        (directory / "source.dwg").write_bytes(source)
    (folder / "claim.json").write_text(json.dumps(dict(source=sha, autocad=True)))
    (work / "dispatch.json").write_text(
        json.dumps(dict(source=sha, operation="DXFOUT", target="database.dxf"))
    )
    commands = [*alt.dwg._export(work), "_.QUIT", "_Y"]
    (work / "job.scr").write_text("\n".join(commands), encoding="ascii")
    data = _binary(native_rows)
    pin = alt.digest(data)
    doc = _registered(data, pin) if thumbnail else alt._index(data)
    (work / "database.dxf").write_bytes(data)
    loaded = alt.dwg._database(work / "database.dxf")
    items = [f"{h}:{kind}" for h, kind in doc.model_items.items()]
    receipt = dict(
        source=sha, dxf=pin, original_unchanged=True, database=alt.dwg._inventory(loaded)
    )

    def survey(lines):
        text = "\n".join(["source.dwg", *lines, "END"]).encode()
        (work / "native.txt").write_bytes(text)
        receipt["survey"] = alt.digest(text)
        (work / "receipt.json").write_text(json.dumps(receipt))

    survey(items)
    receipt["native_top_level"] = alt.dwg._native_check(work, loaded)
    survey(items)
    bundle = alt.Inputs(folder.name)
    result, role = alt._native(bundle, False)
    bundle.check()
    assert role == "native_receipt_replay" and result.model_items == doc.model_items
    if thumbnail:
        with monkeypatch.context() as patch:
            first = next(iter(doc.inserts))
            loaded.entitydb[first].attribs[0].dxf.text = "changed"
            patch.setattr(alt.dwg, "_database", lambda path: loaded)
            with pytest.raises(ValueError):
                alt._native(alt.Inputs(folder.name), False)
    survey(items[:-1])
    with pytest.raises(ValueError):
        alt._native(alt.Inputs(folder.name), False)
    receipt["dxf"] = "0" * 64
    survey(items)
    with pytest.raises(ValueError):
        alt._native(alt.Inputs(folder.name), False)
    if thumbnail:
        _pick(native_rows, "ACDSSCHEMA")[2] = (1, "wrong")
        changed = _binary(native_rows)
        (work / "database.dxf").write_bytes(changed)
        receipt["dxf"] = alt.digest(changed)
        survey(items)
        monkeypatch.setattr(alt, "_index", lambda *_: pytest.fail("unexpected fallback"))
        with pytest.raises(ValueError, match="^unverified native export$"):
            alt._native(alt.Inputs(folder.name), False)


@pytest.mark.parametrize("change", ["layout", "identity", "extra", "absent", "header"])
def test_thumbnail_reader_rejects_rehashed_profile_changes(native_rows, change):
    from test_eagle_sheet_support import _pick

    if change == "layout":
        _pick(native_rows, "INSERT").append((67, 1))
    elif change == "identity":
        _pick(native_rows, "DIMSTYLE")[1] = (105, dict(_pick(native_rows, "INSERT"))[5])
    elif change == "extra":
        native_rows.insert(-2, _pick(native_rows, "ACDSRECORD"))
    elif change == "absent":
        del native_rows[native_rows.index(_pick(native_rows, "SECTION", "ACDSDATA")) : -1]
    else:
        _pick(native_rows, "SECTION", "ACDSDATA")[2] = (70, 1)
    data = _binary(native_rows)
    with pytest.raises(ValueError, match="^unverified native export$"):
        _registered(data, alt.digest(data))


@pytest.mark.parametrize("change", ["unknown", "mixed", "unclosed", "trailing"])
def test_select_reader_only_from_complete_framing(native_rows, change):
    import native_alternate_acds as acds
    from test_eagle_sheet_support import _pick

    head = _pick(native_rows, "SECTION", "ACDSDATA")
    if change == "unknown":
        head[1] = (2, "UNSUPPORTED")
    elif change == "mixed":
        row = _pick(native_rows, "ACDSSCHEMA")
        native_rows.remove(row)
        native_rows.insert(native_rows.index(head) - 1, row)
    elif change == "unclosed":
        del native_rows[-2]
    else:
        native_rows.append([(0, "EOF")])
    data = _binary(native_rows)
    with pytest.raises(ValueError):
        acds.has_acds(data, alt.digest(data))
