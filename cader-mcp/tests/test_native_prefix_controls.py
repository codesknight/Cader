"""Synthetic interrupted DXF and read transcripts. No CAD or source files."""

import importlib
from hashlib import sha256
from pathlib import Path

import pytest
from test_native_dimstyle import _row
from test_native_snapshot_coverage import _packed, _snapshot


@pytest.fixture(scope="module")
def api():
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
        yield importlib.import_module("native_prefix_controls")


_SURVEY = b"source.dwg\n102:INSERT\n100:INSERT\n103:INSERT\nEND\n"
_OBS = (
    b"source.dwg\nU:S:0:ENTGET_NIL\nS:100:INSERT\nS:103:INSERT\nS:102:INSERT\n"
    b"E:103:INSERT:7,6,0\nE:102:INSERT:5,6,0\nE:100:INSERT:0,0,0\n"
    b"U:E:3:ENTGET_NIL\nEND\n"
)


def _rows():
    rows = _snapshot(True)
    _row(rows, "INSERT", "103")[7] = (10, 7)
    return rows


def _pins(args):
    keys = ("sha256", "survey_sha256", "initial_sha256", "independent_sha256")
    return {k: sha256(v).hexdigest() for k, v in zip(keys, args, strict=True)}


def _run(api, rows=None, *, survey=_SURVEY, initial=_OBS, second=None):
    pytest.importorskip("ezdxf")
    stream = _packed(_rows() if rows is None else rows)
    args = stream, survey, initial, initial if second is None else second
    return api.inspect(*args, **_pins(args))


def _refused(result):
    assert result["status"] == "refused" and "selected_controls" not in result
    assert result["review_only"] and not result["write_authorized"] and not result["retry"]
    assert "Private" not in str(result) and "sensitive" not in str(result)


def test_all_bindings_precede_optional_decoder(api, monkeypatch):
    monkeypatch.setattr(api.coverage, "inspect", lambda *a, **kw: pytest.fail("decoder"))
    streams = _packed(_rows()), _SURVEY, _OBS, _OBS
    pins = _pins(streams)
    for key in pins:
        for wrong in ("0" * 64, pins[key].encode(), None):
            _refused(api.inspect(*streams, **{**pins, key: wrong}))
    for i in range(4):
        args = list(streams)
        args[i] = bytearray(args[i])
        _refused(api.inspect(*args, **pins))
    args = (*streams[:3], _OBS.replace(b"7,6,0", b"8,6,0"))
    _refused(api.inspect(*args, **_pins(args)))


def test_cannot_treat_identical_bytes_as_provenance(api, monkeypatch, capsys):
    def fail(*args, **kwargs):
        raise RuntimeError("sensitive")

    monkeypatch.setattr(api.coverage, "inspect", fail)
    args = _packed(_rows()), _SURVEY, _OBS, _OBS
    _refused(api.inspect(*args, **_pins(args)))
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("crlf", [False, True])
def test_select_by_forward_target_and_direct_record_order(api, crlf, monkeypatch):
    document = pytest.importorskip("ezdxf.document")
    monkeypatch.setattr(document.Drawing, "load", lambda *a, **kw: pytest.fail("loaded prefix"))
    obs = _OBS.replace(b"\n", b"\r\n") if crlf else _OBS
    rows = _rows()
    # First two readable S slots both reference D. The first pair in
    # traversal order references two different definitions, D and E.
    selected, _, _, _ = api._select(_packed(rows), api._survey(_SURVEY), obs)
    assert [(c.instance, c.block_record, c.selection_slot, c.traversal_slot) for c in selected] == [
        ("103", "D", 2, 0),
        ("102", "E", 3, 1),
    ]
    result = _run(api, rows, initial=obs)
    assert result["status"] == "observed"
    assert result["complete_model_inserts_in_prefix"] == 3
    assert result["distinct_visible_targets"] == result["selected_controls"] == 2
    assert result["eligible_pairs"] == 2 and result["unreadable_targets_verified"] == 0
    assert result["direct_controls_matched"] is result["direct_read_verified"] is False
    assert result["incomplete"] and result["review_only"]
    assert result["database_completeness"] == "unknown"
    assert all(
        result[k] is False
        for k in (
            "write_authorized",
            "source_authenticated",
            "target_block_verified",
            "retry",
            "source_btr_state_verified",
            "source_field_loss_verified",
            "complete_database",
            "engineering_verified",
            "independence_verified",
            "geometry_verified",
            "lossless_verified",
        )
    )
    assert not any(token in str(result) for token in ("Private", "103", "101", "F01"))


def test_no_separation_at_ambiguous_points(api):
    rows = _rows()
    for key in ("103", "102"):
        _row(rows, "INSERT", key)[7:] = [(10, 0), (20, 0), (30, 0)]
    obs = _OBS.replace(b"7,6,0", b"0,0,0").replace(b"5,6,0", b"0,0,0")
    _refused(_run(api, rows, initial=obs))
    # Distinct controls are still available when only one pair is coincident.
    result = _run(api, _snapshot(True), initial=_OBS.replace(b"7,6,0", b"5,6,0"))
    assert result["eligible_pairs"] == 1


def test_reverse_link_order_cannot_drive_selection(api):
    rows = _rows()
    record = _row(rows, "BLOCK_RECORD", "D")
    indices = [i for i, (k, _) in enumerate(record) if k == 331]
    first, last = indices[0], indices[-1]
    record[first], record[last] = record[last], record[first]
    result = _run(api, rows)
    assert result["status"] == "observed" and result == _run(api)
    assert api._select(_packed(rows), api._survey(_SURVEY), _OBS) == api._select(
        _packed(_rows()), api._survey(_SURVEY), _OBS
    )


@pytest.mark.parametrize(
    "mode",
    [
        "single_target",
        "missing_name",
        "duplicate_name",
        "wrong_target",
        "wrong_block",
        "indirect",
        "layer",
        "owner",
        "extra_position",
        "edit_marker",
        "tail_link",
        "complete",
    ],
)
def test_rebound_prefix_conflicts_are_not_controls(api, mode):
    rows = _rows()
    entity = _row(rows, "INSERT", "102")
    block = _row(rows, "BLOCK", "E1")
    if mode == "single_target":
        entity[6] = (2, "PrivateShared")
        record = _row(rows, "BLOCK_RECORD", "E")
        j = record.index((102, "{BLKREFS"))
        del record[j : j + 3]
        record = _row(rows, "BLOCK_RECORD", "D")
        record.insert(record.index((102, "}")), (331, "102"))
    elif mode == "missing_name":
        entity.pop(6)
    elif mode == "duplicate_name":
        entity.append(entity[6])
    elif mode == "wrong_target":
        entity[6] = (2, "PrivateShared")
    elif mode == "wrong_block":
        block[7] = (70, 4)
    elif mode == "indirect":
        block[-1] = (1, "sensitive")
    elif mode == "layer":
        entity[4] = (8, "PrivateLayer")
    elif mode == "owner":
        entity[2] = (330, "B")
    elif mode == "extra_position":
        entity.append((30, 1))
    elif mode == "edit_marker":
        rows[-1].append((2, "PrivateShared"))
    elif mode == "tail_link":
        record = _row(rows, "BLOCK_RECORD", "D")
        record.insert(record.index((102, "}")), (331, "101"))
    else:
        rows = _snapshot(False)
    _refused(_run(api, rows))


@pytest.mark.parametrize(
    "old,new",
    [
        (b"source.dwg", b"sensitive"),
        (b"END\n", b"END\nX\n"),
        (b"S:100:INSERT\n", b""),
        (b"S:100:INSERT", b"S:103:INSERT"),
        (b"S:102:INSERT", b"S:102:LINE"),
        (b"E:102:INSERT", b"E:100:INSERT"),
        (b"U:S:0", b"U:S:1"),
        (b"U:E:3", b"U:E:4"),
        (b"ENTGET_NIL", b"READ_ERROR"),
        (b"U:S:0:ENTGET_NIL\n", b""),
        (b"7,6,0", b"7.000000002,6,0"),
        (b"7,6,0", b"nan,6,0"),
        (b"7,6,0", b"7,6,"),
        (b"7,6,0", b"7,6,0,1"),
        (b"7,6,0", b""),
        (b"U:E:3:ENTGET_NIL\n", b""),
        (b"E:103:INSERT:7,6,0\nE:102:INSERT:5,6,0", b"E:102:INSERT:5,6,0\nE:103:INSERT:7,6,0"),
    ],
)
def test_matching_malformed_transcripts_are_refused(api, old, new):
    changed = _OBS.replace(old, new)
    assert changed != _OBS
    _refused(_run(api, initial=changed))


@pytest.mark.parametrize(
    "survey",
    [
        _SURVEY.replace(b"103:INSERT", b"103:LINE"),
        _SURVEY.replace(b"103:INSERT\n", b""),
        _SURVEY.replace(b"END", b"103:INSERT\nEND"),
        _SURVEY.replace(b"END", b"101:INSERT\nEND"),
        _SURVEY.replace(b"END", b"104:INSERT\nEND"),
    ],
)
def test_survey_cannot_borrow_missing_or_nested_members(api, survey):
    _refused(_run(api, survey=survey))


def _direct():
    pytest.importorskip("ezdxf")
    streams = _packed(_rows()), _SURVEY, _OBS, _OBS
    pins = _pins(streams)
    header = "prefix-controls-v1:" + ":".join(pins.values())
    packet = header.encode() + b"\n103:D:2:0\n102:E:3:1\nEND\n"
    return streams, pins, packet


def test_matching_control_packet_is_not_evidence_of_direct_read(api):
    streams, pins, packet = _direct()
    result = api.inspect(
        *streams, **pins, direct_controls=packet, direct_sha256=sha256(packet).hexdigest()
    )
    assert result["status"] == "observed" and result["direct_controls_matched"] is True
    assert result["unreadable_targets_verified"] == 0
    assert not any(
        result[k]
        for k in (
            "direct_read_verified",
            "independence_verified",
            "source_authenticated",
            "target_block_verified",
            "write_authorized",
            "retry",
        )
    )
    assert not any(value in str(result) for value in (*pins.values(), "103", "102", "Private"))
    _refused(api.inspect(*streams, **pins, direct_controls=packet))
    _refused(api.inspect(*streams, **pins, direct_sha256=sha256(packet).hexdigest()))
    _refused(api.inspect(*streams, **pins, direct_controls=packet, direct_sha256="b" * 64))


@pytest.mark.parametrize(
    "old,new",
    [
        (b"prefix-controls-v1", b"prefix-controls-v2"),
        (b"103:D", b"103:A"),
        (b"103:D", b"103:D1"),
        (b"103:D", b"103:E"),
        (b"103:D", b"101:D"),
        (b"103:D", b"104:D"),
        (b"103:D:2:0", b"103:D:1:0"),
        (b"103:D:2:0", b"103:D:2:1"),
        (b"103:D:2:0", b"103:D:02:0"),
        (b"103:D:2:0\n102:E:3:1", b"102:E:3:1\n103:D:2:0"),
        (b"102:E:3:1\n", b""),
        (b"END\n", b"END\nsensitive\n"),
    ],
)
def test_wrong_control_role_or_slots_rejected_even_if_repinned(api, old, new):
    streams, pins, packet = _direct()
    changed = packet.replace(old, new)
    assert changed != packet
    _refused(
        api.inspect(
            *streams, **pins, direct_controls=changed, direct_sha256=sha256(changed).hexdigest()
        )
    )


def test_rebinding_the_transcripts_also_invalidates_a_matching_pair(api):
    streams, _, packet = _direct()
    args = (*streams[:2], *(row.replace(b"\n", b"\r\n") for row in streams[2:]))
    assert api.inspect(*args, **_pins(args))["status"] == "observed"
    _refused(
        api.inspect(
            *args, **_pins(args), direct_controls=packet, direct_sha256=sha256(packet).hexdigest()
        )
    )
