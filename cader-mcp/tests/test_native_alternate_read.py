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
