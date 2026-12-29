"""Synthetic binary snapshots. No source files, loader repair, or drawing software."""

import hashlib
import math
import struct
from copy import deepcopy

import pytest
from test_native_dimstyle import SCOPE, _row
from test_native_layer_roles import _fixture

from cader_mcp import native_snapshot_bytes as wire
from cader_mcp import native_snapshot_coverage as coverage

BOUNDARY = {**SCOPE, "database_completeness": "unknown"}
REFUSAL = {**BOUNDARY, "status": "refused"}


def _snapshot(interrupted=False):
    rows = _fixture(interrupted=interrupted)
    rows[0].extend(
        [
            (9, "$HANDSEED"),
            (5, "FFF"),
            (9, "$TDINDWG"),
            (40, 4.5),
            (9, "$TDUSRTIMER"),
            (40, 2.0),
            (9, "$LTSCALE"),
            (40, 1.0),
        ]
    )
    rows.insert(
        3,
        [
            (0, "CLASS"),
            (1, "PrivateClass"),
            (2, "Private"),
            (3, "Test"),
            (90, 1),
            (91, 1),
            (280, 0),
            (281, 1),
        ],
    )
    if interrupted:
        target = _row(rows, "BLOCK_RECORD", "D")
        target.insert(target.index((102, "}")), (331, "F01"))
    else:
        rows[-2:-2] = [
            [(0, "DICTIONARY"), (5, "777"), (330, "800"), (100, "AcDbDictionary"), (281, 1)],
            [(0, "DICTIONARY"), (5, "500"), (330, "C"), (100, "AcDbDictionary"), (281, 1)],
            [(0, "XRECORD"), (5, "990"), (330, "800"), (100, "AcDbXrecord"), (280, 1)],
            [
                (0, "ACAD_PROXY_OBJECT"),
                (5, "991"),
                (330, "800"),
                (100, "AcDbProxyObject"),
                (161, 24),
                (310, b"\x00\x80\xff"),
            ],
        ]
    return rows


def _packed(rows):
    data = bytearray(b"AutoCAD Binary DXF\r\n\x1a\0")
    for row in rows:
        for code, value in row:
            data.extend(struct.pack("<H", code))
            if code in (62, 66, 70, 71, 280, 281, 370, 1070):
                data.extend(struct.pack("<h", value))
            elif code in (90, 91, 94, 1071):
                data.extend(struct.pack("<i", value))
            elif code == 161:
                data.extend(struct.pack("<q", value))
            elif code in (290, 291):
                data.extend(struct.pack("<B", value))
            elif code in (10, 20, 30, 11, 21, 31, 40, 41, 42, 43, 50):
                data.extend(struct.pack("<d", value))
            elif code == 310:
                data.append(len(value))
                data.extend(value)
            else:
                data.extend(value.encode("utf8") + b"\0")
    return bytes(data)


def _digest(d):
    return hashlib.sha256(d).hexdigest()


def _inspect(rows):
    pytest.importorskip("ezdxf")
    data = _packed(rows)
    return coverage.inspect(data, sha256=_digest(data))


def _compare(a, b):
    pytest.importorskip("ezdxf")
    x, y = _packed(a), _packed(b)
    return coverage.compare(x, y, left_sha256=_digest(x), right_sha256=_digest(y))


def _swap(rows):
    row = _row(rows, "BLOCK_RECORD", "D")
    slots = [i for i, (c, v) in enumerate(row) if c == 331]
    a, b = slots[0], slots[-1]
    row[a], row[b] = row[b], row[a]


def test_digest_limits_types_and_crossed_stages_precede_decoder(monkeypatch):
    # Do not import the optional corpus packages to reject a bad envelope.
    monkeypatch.setattr(coverage.layers, "_count", lambda *_: pytest.fail("decoded"))
    data = _packed(_snapshot())
    prefix = _packed(_snapshot(True))
    digest = _digest(data)
    for bad in (None, digest.upper(), digest.encode(), "0" * 64):
        assert coverage.inspect(data, sha256=bad) == REFUSAL
        assert coverage.compare(data, data, left_sha256=digest, right_sha256=bad) == REFUSAL
        assert coverage.compare(data, data, left_sha256=bad, right_sha256=digest) == REFUSAL
    for bad in (None, "name.dxf", memoryview(data), bytearray(data)):
        assert coverage.inspect(bad, sha256=digest) == REFUSAL
    for bad in (b"", data[:-1], data[1:], data + b" ", data[:22] + b"x" * (16 << 20) + data[-6:]):
        assert coverage.inspect(bad, sha256=_digest(bad)) == REFUSAL
    assert (
        coverage.compare(data, prefix, left_sha256=digest, right_sha256=_digest(prefix)) == REFUSAL
    )


def test_failure_is_redacted(monkeypatch, capsys):
    def fail(*_):
        raise RuntimeError("private decoder failure")

    monkeypatch.setattr(coverage.layers, "_count", fail)
    data = _packed(_snapshot())
    key = _digest(data)
    assert coverage.inspect(data, sha256=key) == REFUSAL
    assert coverage.compare(data, data, left_sha256=key, right_sha256=key) == REFUSAL
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("prefix", [False, True])
def test_all_stream_tags_and_source_identities_counted_once(prefix, monkeypatch):
    document = pytest.importorskip("ezdxf.document")
    monkeypatch.setattr(document.Drawing, "load", lambda *_: pytest.fail("document load"))
    rows = _snapshot(prefix)
    sections = {"TABLES": 21, "BLOCKS": 14, "ENTITIES": 4 if prefix else 3}
    if not prefix:
        sections["OBJECTS"] = 17
    # Identity breakdown excludes HEADER seed and the repeated group 5 sort key.
    # The 331 on SORTENTSTABLE contributes a pointer but never a BLKREFS member.
    assert _inspect(rows) == {
        **BOUNDARY,
        "status": "counted",
        "scope": "snapshot_coverage",
        "incomplete": prefix,
        "received_bytes_verified": True,
        "octets": 3914 if prefix else 5000,
        "tags": 419 if prefix else 538,
        "rows": 55 if prefix else 75,
        "identities": 39 if prefix else 55,
        "identities_by_section": sections,
        "nonzero_pointers": 55 if prefix else 87,
        "distinct_destinations": 26 if prefix else 34,
        "unresolved": 9 if prefix else 0,
        "unresolved_reverse": int(prefix),
        "unresolved_other": 8 if prefix else 0,
        "no_incoming_explicit_pointer": 22 if prefix else 21,
    }


@pytest.mark.parametrize("prefix", [False, True])
@pytest.mark.parametrize("timers", [0, 1, 2])
@pytest.mark.parametrize("swap", [False, True])
def test_only_two_header_timers_and_named_reverse_order_can_vary(prefix, timers, swap):
    a = _snapshot(prefix)
    b = deepcopy(a)
    if swap:
        _swap(b)
    for variable in ["$TDUSRTIMER", "$TDINDWG"][:timers]:
        b[0][b[0].index((9, variable)) + 1] = (40, 8.5)
    expected = {
        **BOUNDARY,
        "status": "compared",
        "scope": "snapshot_difference",
        "incomplete": prefix,
        "received_bytes_verified": True,
        "byte_identical": not (swap or timers),
        "changed_timers": timers,
        "changed_blocks": int(swap),
        "reverse_positions": 2 if swap else 0,
    }
    assert _compare(a, b) == _compare(b, a) == expected


@pytest.mark.parametrize("prefix", [False, True])
@pytest.mark.parametrize(
    "fault",
    [
        "ordinary_float",
        "signed_zero",
        "smallest_step",
        "class",
        "other_timer",
        "sort_order",
        "handle_alias",
        "style_identity",
        "layout",
        "annotation",
        "membership",
        "reorder_timers",
    ],
)
def test_recomputed_digests_and_equal_sizes_do_not_hide_differences(prefix, fault):
    left = _snapshot(prefix)
    right = deepcopy(left)
    line = _row(right, "LINE", "D2")
    record = _row(right, "BLOCK_RECORD", "D")
    head = right[0]
    if fault == "ordinary_float":
        line[-1] = (21, 1.25)
    elif fault == "signed_zero":
        line[line.index((10, 0))] = (10, -0.0)
        assert left == right and _packed(left) != _packed(right)
    elif fault == "smallest_step":
        line[-1] = (21, math.nextafter(1.0, math.inf))
    elif fault == "class":
        _row(right, "CLASS")[1] = (1, "UpdatedClass")
    elif fault == "other_timer":
        head[-1] = (40, 9.0)
    elif fault == "sort_order":
        i = right.index(_row(right, "INSERT", "100"))
        j = right.index(_row(right, "INSERT", "102"))
        right[i], right[j] = right[j], right[i]
    elif fault == "handle_alias":
        line[1] = (5, "D9")
    elif fault == "style_identity":
        _row(right, "DIMSTYLE")[1] = (105, "35")
    elif fault == "layout":
        _row(right, "INSERT", "100")[2] = (330, "B")
    elif fault == "annotation":
        _row(right, "STYLE")[-1] = (2, "Tĕt")
    elif fault == "membership":
        record[record.index((331, "103"))] = (331, "102")
    elif fault == "reorder_timers":
        head[-6:-2] = head[-4:-2] + head[-6:-4]
    assert len(_packed(left)) == len(_packed(right))
    for mixed in (False, True):
        if mixed:
            _swap(right)
        assert _compare(left, right) == REFUSAL


@pytest.mark.parametrize("fault", ["drop", "payload", "sort_key", "hidden_field", "int64"])
def test_pointer_resolution_and_equal_identity_sets_are_insufficient(fault):
    a = _snapshot()
    b = deepcopy(a)
    proxy = _row(b, "ACAD_PROXY_OBJECT")
    if fault == "drop":
        b.remove(_row(b, "LINE", "E2"))
    elif fault == "payload":
        proxy[-1] = (310, b"\x00\x80\xfe")
    elif fault == "sort_key":
        _row(b, "SORTENTSTABLE")[-1] = (5, "32")
    elif fault == "hidden_field":
        _row(b, "XRECORD", "990").extend([(1, "$TDINDWG"), (40, 1.0)])
        _row(a, "XRECORD", "990").extend([(1, "$TDINDWG"), (40, 2.0)])
    elif fault == "int64":
        proxy[-2] = (161, 25)
    x, y = _inspect(a), _inspect(b)
    assert x["unresolved"] == y["unresolved"] == 0
    if fault == "drop":
        assert x["identities"] == y["identities"] + 1
    else:
        assert x == y
    assert _compare(a, b) == REFUSAL


@pytest.mark.parametrize("prefix", [False, True])
@pytest.mark.parametrize(
    "fault",
    [
        "timer_alias",
        "timer_case",
        "timer_missing",
        "wrong_type",
        "missing_seed",
        "value_before_variable",
        "timer_extra",
        "timer_negative",
        "timer_nan",
        "unknown_code",
        "extra_data",
        "private_kind",
        "not_class",
        "duplicate_identity",
        "style_alias",
        "missing_handle",
        "oversize_string",
        "nonfinite",
        "lowercase_pointer",
        "bad_reverse",
        "extra_link",
        "bad_boolean",
        "key_in_class",
    ],
)
def test_invalid_shapes_fail_closed(prefix, fault):
    rows = _snapshot(prefix)
    head = rows[0]
    line = _row(rows, "LINE", "D2")
    btr = _row(rows, "BLOCK_RECORD", "D")
    if fault == "timer_alias":
        head.extend([(9, "$TDINDWG"), (40, 1)])
    elif fault == "timer_case":
        head[-6] = (9, "$tdindwg")
    elif fault == "timer_missing":
        del head[-6:-4]
    elif fault == "wrong_type":
        head[-5] = (1, "text")
    elif fault == "missing_seed":
        del head[4:6]
    elif fault == "value_before_variable":
        head[4:6] = head[4:6][::-1]
    elif fault == "timer_extra":
        head.insert(-4, (40, 1))
    elif fault == "timer_negative":
        head[-5] = (40, -1)
    elif fault == "timer_nan":
        head[-5] = (40, float("nan"))
    elif fault == "unknown_code":
        line.append((1099, "unrecognized"))
    elif fault == "extra_data":
        _row(rows, "ENDTAB").append((1, "extra"))
    elif fault == "private_kind":
        line[0] = (0, "PRIVATE")
    elif fault == "not_class":
        _row(rows, "CLASS")[0] = (0, "LINE")
    elif fault == "duplicate_identity":
        line[1] = (5, "31")
    elif fault == "style_alias":
        _row(rows, "DIMSTYLE").append((5, "DB"))
    elif fault == "missing_handle":
        line[1] = (5, "")
    elif fault == "oversize_string":
        line.append((1, "a" * 4097))
    elif fault == "nonfinite":
        line[-1] = (21, float("inf"))
    elif fault == "lowercase_pointer":
        line.append((330, "dc"))
    elif fault == "bad_reverse":
        btr[btr.index((102, "{BLKREFS"))] = (102, "{FAKE")
    elif fault == "extra_link":
        btr.insert(btr.index((102, "}")), (331, "103"))
    elif fault == "bad_boolean":
        line.append((290, 2))
    elif fault == "key_in_class":
        _row(rows, "CLASS").append((5, "DC"))
    assert _inspect(rows) == REFUSAL
    assert _compare(rows, rows) == REFUSAL


def test_unresolved_roles_are_not_poolable():
    rows = _snapshot()
    _row(rows, "XRECORD", "990").append((330, "F01"))
    assert _inspect(rows) == REFUSAL
    rows = _snapshot(True)
    # The same absent identity cannot be both a missing INSERT and an extension.
    _row(rows, "LINE", "D2").append((360, "F01"))
    assert _inspect(rows) == REFUSAL
    rows = _snapshot(True)
    _row(rows, "LINE", "D2").append((360, "101"))
    assert _inspect(rows) == REFUSAL


def _auxiliary():
    rows = _snapshot()
    rows[-1:-1] = [
        [(0, "SECTION"), (2, "ACDSDATA"), (70, 2), (71, 8)],
        *[
            [(0, "ACDSSCHEMA"), (90, i), (1, "PrivateSchema"), (2, "PrivateField")]
            for i in range(5)
        ],
        [
            (0, "ACDSRECORD"),
            (90, 0),
            (2, "AcDbDs::ID"),
            (280, 10),
            (320, "AA"),
            (2, "Thumbnail_Data"),
            (280, 15),
            (94, 128),
            (310, b"x" * 127),
            (310, b"z"),
        ],
        [(0, "ENDSEC")],
    ]
    return rows


@pytest.mark.parametrize(
    "fault",
    [
        "opaque",
        "too_many",
        "partial",
        "shape",
        "order",
        "source",
        "part",
        "empty",
        "overrun",
        "limit",
        "identity",
        "layout",
        "dropped",
        "length",
    ],
)
def test_auxiliary_framing_and_payload_are_accounted_for(fault):
    before = _auxiliary()
    rows = deepcopy(before)
    record = _row(rows, "ACDSRECORD")
    schema = _row(rows, "ACDSSCHEMA")
    if fault == "opaque":
        record[-1] = (310, b"y")
    elif fault == "too_many":
        rows.insert(-2, record.copy())
    elif fault == "partial":
        rows.remove(schema)
    elif fault == "shape":
        schema[3] = (1, "duplicate")
    elif fault == "order":
        schema[1] = (90, 3)
    elif fault == "source":
        record[2] = (2, "Replacement")
    elif fault == "part":
        record[-2:] = [(310, b"x" * 126), (310, b"yz")]
    elif fault == "empty":
        record[-1] = (310, b"")
    elif fault == "overrun":
        record[-2] = (310, b"x" * 128)
    elif fault == "limit":
        record[7] = (94, (1 << 20) + 1)
    elif fault == "identity":
        schema.append((5, "D2"))
    elif fault == "layout":
        record[4] = (320, "A")
    elif fault == "dropped":
        rows.remove(record)
    elif fault == "length":
        record[7] = (94, 127)
    assert _inspect(before)["nonzero_pointers"] == 88
    if fault == "opaque":
        assert _inspect(before) == _inspect(rows)
    else:
        assert _inspect(rows) == REFUSAL
    assert _compare(before, rows) == REFUSAL


@pytest.mark.parametrize("fault", ["zero", "drop", "cut", "ignore"])
def test_decoder_must_account_for_original_bytes(monkeypatch, fault):
    pytest.importorskip("ezdxf")
    rows = _snapshot()
    data = _packed(rows)
    original = wire.base.raw._rows

    def lost(raw):
        for line in original(raw):
            if line[:2] == [(0, "LINE"), (5, "D2")]:
                if fault == "zero":
                    line[line.index((10, 0.0))] = (10, -0.0)
                if fault == "drop":
                    continue
            if fault == "cut" and line[0] == (0, "ACAD_PROXY_OBJECT"):
                line[-1] = (310, b"\x00\x80")
            if fault == "ignore" and line[0] == (0, "EOF"):
                break
            yield line

    # Isolate the byte check from the existing structural gate.
    monkeypatch.setattr(wire.base.raw, "_rows", lost)
    with pytest.raises(ValueError):
        list(wire.checked_rows(data, None))


@pytest.mark.parametrize("fault", ["extra_tail", "clipped", "bad_unicode", "spill", "mutated"])
def test_binary_faults_with_fresh_or_stale_digest(fault):
    pytest.importorskip("ezdxf")
    data = _packed(_snapshot())
    if fault == "extra_tail":
        altered = data + data[-6:]
    elif fault == "clipped":
        altered = data[:-8] + data[-6:]
    elif fault == "bad_unicode":
        altered = data.replace(b"PrivateClass", b"\xffgnore")
    elif fault == "spill":
        altered = data.replace(b"\x03\x00\x80\xff", b"\xff\x00\x80\xff")
    elif fault == "mutated":
        altered = data.replace(b"PrivateClass", b"AlteredClass")
    assert data != altered
    assert coverage.inspect(altered, sha256=_digest(data)) == REFUSAL
    if fault != "mutated":
        assert coverage.inspect(altered, sha256=_digest(altered)) == REFUSAL
    assert (
        coverage.compare(data, altered, left_sha256=_digest(data), right_sha256=_digest(altered))
        == REFUSAL
    )
