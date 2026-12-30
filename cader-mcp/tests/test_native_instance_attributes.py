"""In-memory instance observations and malformed controls. No CAD or corpus."""

import importlib
import json
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

import pytest
from test_eagle_sheet_support import _example, _pack, _pick
from test_native_layer_direct import direct as direct

from cader_mcp import native_member_order

_A = "{11111111-1111-4111-8111-111111111111}"
_B = "{22222222-2222-4222-8222-222222222222}"
_C = "{33333333-3333-4333-8333-333333333333}"


@pytest.fixture(scope="module")
def api():
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
        yield importlib.import_module("native_instance_attributes")


def _digest(raw):
    return sha256(raw).hexdigest()


def _guid(rows, name, value):
    head = rows[0]
    head[head.index((9, name)) + 1] = (2, value)


@pytest.fixture(scope="module")
def pair(api, direct):
    text, _ = _example(importlib.import_module("eagle_sheet_support"), 2)
    native = deepcopy(direct)
    _pick(text, "INSERT").append((41, "-1.0"))
    for rows, version in ((text, _B), (native, _C)):
        _guid(rows, "$FINGERPRINTGUID", _A)
        _guid(rows, "$VERSIONGUID", version)
    return text, native


def _packet(pair):
    text, native = _pack(pair)
    start = pair[1].index(_pick(pair[1], "SECTION", "ENTITIES"))
    survey = ["source.dwg"]
    for row in pair[1][start + 1 :]:
        if row[0][1] == "ENDSEC":
            break
        if row[0][1] in ("INSERT", "LINE"):
            survey.append(f"{dict(row)[5]}:{row[0][1]}")
    observation = ("\r\n".join([*survey, "END", ""])).encode()
    save = {
        "source": _digest(text),
        "dwg": "a" * 64,
        "dxf": _digest(native),
        "reopened": True,
        "original_unchanged": True,
        "checked": 7,
        "labels": 2,
        "editable_geometry": 7,
        "excluded_viewports": 0,
        "omitted_ttf_files": 0,
    }
    read = {
        "source": save["dwg"],
        "dxf": _digest(native),
        "original_unchanged": True,
        "survey": _digest(observation),
        "native_top_level": {"INSERT": 2, "LINE": 1},
        "database": {
            "layouts": 2,
            "block_records": 4,
            "layers": 8,
            "styles": 1,
            "types": {"INSERT": 2, "ATTRIB": 2, "LINE": 3},
            "entities": 7,
            "labels": 2,
        },
    }
    params = {
        "source_sha256": save["source"],
        "native_sha256": read["dxf"],
        "dwg_sha256": save["dwg"],
        "saved_native_sha256": save["dxf"],
        "survey": observation,
    }
    _receipt(params, "save", save)
    _receipt(params, "read", read)
    return text, native, params


def _receipt(params, role, record):
    raw = json.dumps(record).encode() if isinstance(record, dict) else record
    params[role + "_receipt"] = raw
    params[role + "_receipt_sha256"] = _digest(raw)


def _refused(api, text, native, params):
    result = api.inspect(text, native, **params)
    assert result["status"] == "refused" and "matched_instances" not in result
    assert result["review_only"] and not result["write_authorized"]
    assert _A not in str(result) and "Note" not in str(result) and "secret" not in str(result)


def test_no_input_or_implicit_dispatch(api):
    _refused(
        api,
        b"",
        b"",
        {
            "source_sha256": "",
            "native_sha256": "",
            "saved_native_sha256": "",
            "dwg_sha256": "",
            "save_receipt": b"",
            "save_receipt_sha256": "",
            "read_receipt": b"",
            "read_receipt_sha256": "",
            "survey": b"",
        },
    )


@pytest.mark.parametrize("later", [False, True])
def test_observe_one_per_block_without_declarations(api, pair, later):
    source, native, params = _packet(pair)
    if later:
        save = json.loads(params["save_receipt"])
        save["dxf"] = params["saved_native_sha256"] = "b" * 64
        _receipt(params, "save", save)
    result = api.inspect(source, native, **params)
    assert result["status"] == "observed"
    assert result["matched_instances"] == result["hidden_instance_flags"] == 2
    assert result["ascii_layout_owners"] == result["native_insert_owners"] == 2
    assert result["observed_attdefs"] == 0
    assert result["database_completeness"] == result["defaults"] == result["overrides"] == "unknown"
    assert result["review_only"] is True
    assert all(
        result[k] is False
        for k in (
            "source_authenticated",
            "write_authorized",
            "retry",
            "target_block_verified",
            "source_btr_state_verified",
            "engineering_verified",
            "complete_database",
            "geometry_verified",
            "visibility_verified",
            "declarations_verified",
            "member_order_verified",
            "lossless_verified",
        )
    )
    assert "Note" not in str(result) and _A not in str(result)
    assert (
        native_member_order.inspect(native, sha256=params["native_sha256"])["status"] == "refused"
    )


@pytest.mark.parametrize(
    "key",
    [
        "source_sha256",
        "native_sha256",
        "dwg_sha256",
        "saved_native_sha256",
        "read_receipt_sha256",
        "save_receipt_sha256",
    ],
)
def test_independent_registration(api, pair, key):
    text, native, params = _packet(pair)
    params[key] = "e" * 64
    _refused(api, text, native, params)


@pytest.mark.parametrize(
    "role,field,value",
    [
        ("save", "reopened", 1),
        ("save", "extra", "secret"),
        ("save", "source", "c" * 64),
        ("save", "editable_geometry", 6),
        ("save", "omitted_ttf_files", False),
        ("read", "source", "c" * 64),
        ("read", "dxf", "c" * 64),
        ("read", "native_top_level", {"INSERT": 2}),
        ("read", "original_unchanged", False),
        ("read", "database", {}),
    ],
)
def test_rebound_receipt_does_not_replace_checks(api, pair, role, field, value):
    text, native, params = _packet(pair)
    record = json.loads(params[role + "_receipt"])
    record[field] = value
    _receipt(params, role, record)
    _refused(api, text, native, params)


def test_duplicate_key_even_if_equal(api, pair):
    text, native, params = _packet(pair)
    _receipt(params, "read", b'{"source": "' + b"a" * 64 + b'", ' + params["read_receipt"][1:])
    _refused(api, text, native, params)


@pytest.mark.parametrize("stream", [0, 1])
def test_incomplete_stream_with_updated_receipts(api, pair, stream):
    rows = deepcopy(pair)
    assert rows[stream].pop() == [(0, "EOF")]
    _refused(api, *_packet(rows))


def test_two_coordinated_edits_still_require_an_external_record(api, pair):
    rows = deepcopy(pair)
    for stream in rows:
        _pick(stream, "ATTRIB")[10] = (1, "secret")
    text, native, params = _packet(rows)
    _refused(api, text, native, _packet(pair)[2])
    result = api.inspect(text, native, **params)
    assert result["status"] == "observed" and "secret" not in str(result)
    assert not result["source_authenticated"] and not result["lossless_verified"]


@pytest.mark.parametrize("mode", ["duplicate", "child", "wrong_type", "trailing", "no_end"])
def test_rebound_survey_needs_exact_roots(api, pair, mode):
    text, native, params = _packet(pair)
    lines = params["survey"].splitlines(keepends=True)
    if mode == "duplicate":
        lines[2] = lines[1]
    elif mode == "child":
        lines[1] = (dict(_pick(pair[1], "ATTRIB"))[5] + ":INSERT\r\n").encode()
    elif mode == "wrong_type":
        lines[1] = lines[1].replace(b"INSERT", b"LINE")
    elif mode == "trailing":
        lines.append(b"secret")
    else:
        lines.pop()
    params["survey"] = b"".join(lines)
    record = json.loads(params["read_receipt"])
    record["survey"] = _digest(params["survey"])
    _receipt(params, "read", record)
    _refused(api, text, native, params)


@pytest.mark.parametrize(
    "mode",
    [
        "fingerprint",
        "same_version",
        "duplicate_header",
        "wrong_slot",
        "ascii_owner",
        "native_owner",
        "swap_children",
        "missing_end",
        "different_height",
        "different_value",
        "foreign_tag",
        "declared",
        "block_flag",
        "visible",
        "displaced_both",
        "duplicate_style",
        "ambiguous_layout",
        "wrong_layer",
        "block_order",
        "malformed_attr_position",
    ],
)
def test_rebound_drawings_need_raw_identity_and_attribute_structure(api, pair, mode):
    a, b = deepcopy(pair)
    left, right = (_pick(rows, "ATTRIB") for rows in (a, b))
    if mode == "fingerprint":
        _guid(a, "$FINGERPRINTGUID", "{44444444-4444-4444-8444-444444444444}")
    elif mode == "same_version":
        _guid(b, "$VERSIONGUID", _B)
    elif mode == "duplicate_header":
        a[0].extend([(9, "$VERSIONGUID"), (2, _B)])
    elif mode == "wrong_slot":
        right[-1] = (280, 1)
    elif mode == "ascii_owner":
        left[2] = right[2]
    elif mode == "native_owner":
        right[2] = left[2]
    elif mode == "swap_children":
        first, second = [r for r in a if r[0][1] == "ATTRIB"]
        first[1], second[1] = second[1], first[1]
    elif mode == "missing_end":
        a.remove(_pick(a, "SEQEND"))
    elif mode == "different_height":
        left[9] = (40, "2.5000000000000004")
    elif mode == "different_value":
        left[10] = (1, "secret")
    elif mode == "foreign_tag":
        left[12] = right[13] = (2, "OTHER")
    elif mode == "declared":
        a.insert(a.index(_pick(a, "SECTION", "OBJECTS")) + 1, [(0, "ATTDEF"), (5, "F1234")])
    elif mode == "block_flag":
        r = _pick(a, "BLOCK", "Example_0")
        r[r.index((70, "0"))] = (70, "2")
    elif mode == "displaced_both":
        left[6], right[6] = (10, "0.125"), (10, 0.125)
    elif mode == "duplicate_style":
        record = _pick(b, "STYLE")
        extra = list(record)
        extra[1] = (5, "F1234")
        b.insert(b.index(record) + 1, extra)
        _pick(b, "TABLE", "STYLE")[5] = (70, 2)
    elif mode == "ambiguous_layout":
        _pick(a, "LINE").append((67, "1"))
    elif mode == "wrong_layer":
        layer = _pick(a, "LAYER", "REF")
        layer[layer.index((2, "REF"))] = (2, "OTHER")
    elif mode == "block_order":
        first = a.index(_pick(a, "BLOCK_RECORD", "Example_0"))
        a[first], a[first + 1] = a[first + 1], a[first]
    elif mode == "malformed_attr_position":
        left[6] = (10, "-0.0")
    else:
        left[13] = (70, "0")
        right[14] = (70, 0)
    _refused(api, *_packet((a, b)))
