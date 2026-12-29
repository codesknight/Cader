"""Offline role comparisons. Synthetic entities, no binary DXF dependency."""

import json
from copy import deepcopy
from uuid import UUID

import pytest
from test_native_reverse_refs import _other_evidence, _other_example, study


def _case(*, collision=False, labels=("*T1", "*T2")):
    rows, observed, reverse, raw, audited = _other_example()
    # Same-size singleton classes remain distinct. One model INSERT in B
    # has the same handle as A's table. Keep one common ordinary control.
    if collision:
        rows[4][-2] = (331, "42")
        rows[5][-2] = (331, "47")
        observed[1:3] = ["S:42:INSERT", "S:47:OTHER"]
    survey = {"40": "INSERT", ("42" if collision else "41"): "INSERT", "48": "INSERT"}
    # One survey-only paper control, one nested INSERT. Neither is a model control.
    rows.insert(
        7,
        [
            (0, "BLOCK_RECORD"),
            (5, "7"),
            (2, "other"),
            (340, "0"),
            (102, "{BLKREFS"),
            (331, "48"),
            (331, "49"),
            (102, "}"),
        ],
    )
    reverse.insert(6, "B:4:2")
    raw.insert(5, "B:4:2")
    for i, label in enumerate(labels):
        rows[5 + i][2] = (2, label)
    index = 0x100
    for row in rows[8:]:
        kind = row[0][1]
        if kind == "SECTION":
            break
        row.insert(1, (5, format(index, "X")))
        index += 1
        if kind == "BLOCK":
            name = labels[int(dict(row)[330]) - 5]
            row[3] = (2, name)
            row.append((3, name))
        if kind in {"LINE", "MTEXT"}:
            row.extend([(10, 0.0), (20, 1.0), (30, 2.0)])
            if kind == "LINE":
                row.extend([(11, 1.0), (21, 2.0), (31, 3.0)])
            else:
                row.extend([(40, 1.0), (1, "secret text")])
    rows.insert(-3, [(0, "INSERT"), (5, "49"), (330, "3"), (2, "other")])
    observed.extend(f"U:S:{i + 6}:ENTGET_NIL" for i in range(2, 5))
    reverse[-3:-3] = [f"T:{i}:-" for i in range(2, 5)]
    return rows, survey, observed, reverse, raw, audited, {"55", "56", "57", "58", "59"}


def _inventory(case):
    rows, survey, observed, reverse, raw, audited, invalid = case
    model = {s.split(":")[1] for s in observed if s.startswith("S:")}
    refs, _ = study._reverse(rows, survey, model, invalid)
    captured = {}
    study._other_profile(rows, observed, reverse, raw, audited, roles=captured)
    return study._role_inventory(rows, survey, refs, invalid, captured)


def _first(rows, kind):
    return next(r for r in rows if r[0][1] == kind)


def test_collision_excludes_different_types_from_all_same_role_counts():
    a, b = _inventory(_case()), _inventory(_case(collision=True, labels=("*T2", "*T1")))
    result = study._role_changes(a, b)
    assert study._role_changes(b, a) == result
    assert result["model"] == {
        "shared_handles": 5,
        "different_types": 1,
        "different_types_involving_insert": 1,
    }
    reverse = result["reverse_links"]
    assert reverse["shared_handles"] == 5 and reverse["different_types"] == 1
    assert reverse["insert_scope_changed"] == 0
    for role in ("acad_table", "model_insert", "paper_insert", "nested_insert"):
        assert reverse["same_role"][role] == {
            "shared": 1,
            "same_record_identifier": 1,
            "different_record_identifier": 0,
        }
    anon = result["anonymous_tables"]
    assert anon["shared_names"] == anon["same_name_different_record"] == 2
    assert anon["same_name_different_referrer"] == 2
    assert anon["shared_records"] == 2 and anon["same_record_different_referrer"] == 1
    assert anon["same_record_and_referrer"] == anon["changed_name"]["compared"] == 1
    assert anon["unchanged_name"]["compared"] == 0
    assert result["excluded_unreadable_per_revision"] == 5
    assert result["review_only"] is True
    for key in ("target_block_verified", "source_identity_verified", "geometry_verified"):
        assert result[key] is False
    assert all(
        v not in json.dumps(result) for v in ("secret text", "*T1", "control-a", "source.dwg")
    )


def test_roles_and_changed_target_identifiers_are_not_name_matches():
    a = _inventory(_case())
    b = deepcopy(a)
    # Same type across different spaces. Different BTRs within a role.
    b["roles"]["48"], b["roles"]["49"] = "nested_insert", "paper_insert"
    b["links"]["41"] = "3"
    result = study._role_changes(a, b)["reverse_links"]
    assert result["different_types"] == 0 and result["insert_scope_changed"] == 2
    assert result["same_role"]["model_insert"] == {
        "shared": 2,
        "same_record_identifier": 1,
        "different_record_identifier": 1,
    }
    assert result["same_role"]["nested_insert"]["shared"] == 0
    assert result["same_role"]["paper_insert"]["shared"] == 0


@pytest.mark.parametrize("change", ["none", "record", "boundary", "order", "position", "text"])
def test_definition_comparison_masks_only_the_three_checked_name_values(change):
    a = _inventory(_case())
    second = _case(labels=("*T3", "*T2"))
    rows = second[0]
    if change == "record":
        rows[5].append((280, 1))
    if change == "boundary":
        _first(rows, "ENDBLK").append((8, "other"))
    if change == "order":
        rows[9], rows[10] = rows[10], rows[9]
    if change == "position":
        row = _first(rows, "MTEXT")
        row[row.index((20, 1.0))] = (20, 1.0 + 1e-12)
    if change == "text":
        row = _first(rows, "MTEXT")
        row[-1] = (1, "other secret")
    result = study._role_changes(a, _inventory(second))["anonymous_tables"]
    changed = result["changed_name"]
    assert changed["compared"] == 1
    assert changed["all_tags_equal_except_names"] == int(change == "none")
    assert changed["record_tags_differ_except_name"] == int(change == "record")
    assert changed["boundary_tags_differ_except_name"] == int(change == "boundary")
    assert changed["member_identifiers_or_order_differ"] == int(change == "order")
    assert changed["member_tags_differ"] == int(change in ("position", "text", "order"))
    assert changed["member_tags_equal"] + changed["member_tags_differ"] == 1
    assert result["unchanged_name"]["all_tags_equal_except_names"] == 1
    assert "secret" not in json.dumps(result)


@pytest.mark.parametrize(
    "change",
    [
        "name",
        "duplicate_name",
        "case_alias",
        "name_inconsistent",
        "duplicate_owner",
        "member_owner",
        "duplicate_id",
        "nan",
        "missing_point",
        "extra_coord",
        "lost_nested",
        "unknown_referrer",
        "missing_paper",
        "invalid_link",
        "invalid_owner",
        "wrong_type",
        "nested_is_model",
        "missing_O",
        "forged_342",
        "swapped_classes",
        "extra_331",
        "unreadable_count",
    ],
)
def test_role_profile_rejects_unbound_or_ambiguous_members(change):
    case = _case()
    rows, survey, _, _, raw, _, invalid = case
    first = _first(rows, "BLOCK")
    member = _first(rows, "MTEXT")
    if change == "name":
        first.pop()
    elif change == "duplicate_name":
        first.append((3, "*T1"))
    elif change == "case_alias":
        rows[3][2] = (2, "*t1")
    elif change == "name_inconsistent":
        first[-1] = (3, "*T2")
    elif change == "duplicate_owner":
        member.append((330, "5"))
    elif change == "member_owner":
        member[2] = (330, "6")
    elif change == "duplicate_id":
        member[1] = _first(rows, "LINE")[1]
    elif change == "nan":
        member[4] = (20, float("nan"))
    elif change == "missing_point":
        member.pop(4)
    elif change == "extra_coord":
        member.append((20, 1.0))
    elif change == "lost_nested":
        rows.pop(-4)
    elif change == "unknown_referrer":
        rows[7][-2] = (331, "99")
    elif change == "missing_paper":
        survey.pop("48")
    elif change == "invalid_link":
        rows[7][-2] = (331, "55")
    elif change == "invalid_owner":
        member.append((360, "56"))
    elif change == "wrong_type":
        survey["42"] = "TEXT"
    elif change == "nested_is_model":
        rows[-4][2] = (330, "1")
    elif change == "missing_O":
        raw.pop(8)
    elif change == "forged_342":
        raw[8] = "O:2:ACAD_TABLE:2:2:2"
    elif change == "swapped_classes":
        raw[8:10] = ["O:2:ACAD_TABLE:3:?:3", "O:3:ACAD_TABLE:2:?:2"]
    elif change == "extra_331":
        rows[5].append((331, "FF"))
    elif change == "unreadable_count":
        invalid.remove("59")
    with pytest.raises((ValueError, KeyError)):
        _inventory(case)


@pytest.mark.parametrize("version", [7, 8])
def test_role_capture_requires_v7_or_v8_exact_receipt(tmp_path, version):
    args = _other_evidence(tmp_path, version)
    roles = {}
    result = study._read_blkrefs(*args, other_types=True, roles=roles)
    assert ("extended_entget" in result) == (version == 8)
    assert roles["tables"] == {"5", "6"}
    assert roles["model"] == {
        "40": "INSERT",
        "41": "INSERT",
        "42": "ACAD_TABLE",
        "43": "ACAD_TABLE",
        "44": "HATCH",
        "45": "HATCH",
    }
    assert roles["links"] == {"40": "3", "41": "4", "42": "5", "43": "6"}


@pytest.mark.parametrize(
    ("version", "change"),
    [
        (6, "old"),
        (7, "unexpected_extension"),
        (7, "needs_v8"),
        (7, "missing_receipt"),
        (7, "changed_digest"),
        (8, "missing_extension"),
        (8, "stale_extension"),
        (8, "changed_receipt"),
    ],
)
def test_invalid_binding_cannot_return_a_role_inventory(tmp_path, version, change):
    args = _other_evidence(tmp_path, version)
    folder = args[0].second
    if change == "unexpected_extension":
        (folder / "extended.json").write_text("{}")
    elif change == "missing_receipt":
        (folder / "other-types.json").unlink()
    elif change == "changed_digest":
        path = folder / "other-types.txt"
        path.write_bytes(path.read_bytes().replace(b":HATCH:", b":TABLE:"))
    elif change == "missing_extension":
        (folder / "extended.txt").unlink()
    elif change == "stale_extension":
        path = folder / "extended.txt"
        path.write_bytes(path.read_bytes().replace(b"T:2:NIL", b"T:2:PRESENT"))
    elif change == "changed_receipt":
        path = folder / "extended.json"
        path.write_bytes(path.read_bytes().replace(b'"retry": false', b'"retry": true'))
    roles = {}
    with pytest.raises((ValueError, OSError)):
        study._read_blkrefs(*args, other_types=True, roles=roles, extended=change == "needs_v8")
    assert not roles


def test_role_mode_requires_two_separate_studies_and_prior_evidence(monkeypatch, capsys):
    flags = []

    def stop(run, **kwargs):
        flags.append(kwargs)
        raise ValueError("private failure")

    monkeypatch.setattr(study, "_study", stop)
    for argv in [[], ["a"], ["a", "a"], ["a", "b", "c"], ["a", "b"]]:
        assert study.main(["--role-changes", *argv]) == 1
        assert json.loads(capsys.readouterr().out) == {"status": "unverified"}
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
            role_changes=True,
        )
    ]


@pytest.mark.parametrize(
    "change", ["none", "family", "revision", "source", "tail", "ids", "roles", "drift"]
)
def test_cli_pair_requires_same_family_and_rechecks_first_input(
    tmp_path, monkeypatch, capsys, change
):
    # Exercise the final command binding separately from the transcript tests.
    monkeypatch.setattr(study, "ROOT", tmp_path)
    for fn in ("_common_presence", "_compare_bands", "_common_paper", "_common_names"):
        monkeypatch.setattr(study, fn, lambda x, y: {})
    monkeypatch.setattr(study, "_central", lambda x: set())
    runs = [f"engineering-{UUID(int=i)}" for i in (1, 2)]
    paths = []
    for run in runs:
        base = tmp_path / run / "dwg-read"
        (base / "model-only").mkdir(parents=True)
        (base / "identity-check").mkdir()
        paths.append(base / "identity-check" / "other-types.json")
        paths[-1].write_text("initial")

    def bound(run, **options):
        assert options["role_changes"] and options["other_types"]
        i = runs.index(run)
        evidence = study.Evidence(run)
        evidence.bind(paths[i])
        inv = _inventory(_case(collision=bool(i)))
        result = {
            "family": "same",
            "revision": i,
            "source": i,
            "tail": "55",
            "ids": {"55", "56", "57", "58", "59"},
            "references": {
                h: inv["links"][h] for h, k in inv["roles"].items() if k == "model_insert"
            },
            "summary": {},
            "roles": inv,
            "evidence": evidence,
            "presence": None,
            "paper": None,
            "membership": None,
            "refined": None,
            "catalog": None,
            "all_names": None,
        }
        if i and change == "drift":
            paths[0].write_text("changed")
        elif i and change == "roles":
            inv["links"]["40"] = "4"
        elif i and change in ("family", "tail", "ids", "source", "revision"):
            result[change] = 0
        return result

    monkeypatch.setattr(study, "_study", bound)
    rc = study.main(["--role-changes", *runs])
    stdout = capsys.readouterr().out
    if change != "none":
        assert rc == 1 and json.loads(stdout) == {"status": "unverified"}
    else:
        assert rc == 0 and json.loads(stdout)["role_changes"]["model"]["different_types"] == 1
        assert all(secret not in stdout for secret in (*runs, "*T1", "secret text"))
