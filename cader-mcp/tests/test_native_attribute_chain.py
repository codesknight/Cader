"""Independent in-memory ezdxf fixture. Only malformed cases alter a written stream."""

import json
import sys
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import pytest

from cader_mcp import native_member_order, native_snapshot_bytes, native_snapshot_coverage

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "benchmark"))
try:
    import native_attribute_chain as chain
finally:
    sys.path.pop(0)

SOURCE = sha256(b"synthetic three-insert source recipe v1").hexdigest()
LIMITS = {
    "scope": "synthetic_attribute_chain",
    "review_only": True,
    "source_authenticated": False,
    "source_btr_state_verified": False,
    "target_block_verified": False,
    "engineering_verified": False,
    "complete_database": False,
    "database_completeness": "unknown",
    "visibility_verified": False,
    "write_authorized": False,
    "retry": False,
    "lossless_verified": False,
    "witness_independence_verified": False,
    "precommit_verified": False,
    "native_snapshot_verified": False,
    "export_independence_verified": False,
}
REFUSED = {**LIMITS, "status": "refused"}
UNCHANGED = {
    "changes": {"physical_owner": 0, "sequence_parent": 0, "position": 0, "lock": 0},
    "absent_locks": 3,
    "absent_expected_set_locks": 0,
}


def _hash(data):
    return sha256(data).hexdigest()


def _read(left, right, witness, **overrides):
    options = {
        "left_sha256": _hash(left),
        "right_sha256": _hash(right),
        "left_source_sha256": SOURCE,
        "right_source_sha256": SOURCE,
        "witness": witness,
        "pinned_witness_sha256": _hash(witness),
    }
    return chain.compare(left, right, **(options | overrides))


def _write(doc):
    out = BytesIO()
    doc.write(out, fmt="bin")
    return out.getvalue()


@pytest.fixture(scope="module")
def sample():
    ezdxf = pytest.importorskip("ezdxf")
    doc = ezdxf.new("R2018")
    definition = doc.blocks.new("PrivateFixture")
    model = doc.modelspace()
    for i in range(2):
        definition.add_attdef(f"T{i}", (0, i), dxfattribs={"lock_position": 1 - i})
    chains = []
    for x in range(3):
        ref = model.add_blockref("PrivateFixture", (x, 0))
        children = []
        for i in range(2):
            item = ref.add_attrib(
                f"T{i}", "PrivateText", (x, i), dxfattribs={"lock_position": 1 - i}
            )
            children.append(
                {
                    "kind": "ATTRIB",
                    "handle": item.dxf.handle,
                    "physical_owner": item.dxf.owner,
                    "lock": item.dxf.lock_position,
                }
            )
        children.append(
            {
                "kind": "SEQEND",
                "handle": ref.seqend.dxf.handle,
                "physical_owner": ref.seqend.dxf.owner,
            }
        )
        chains.append({"insert": ref.dxf.handle, "children": children})
    witness = json.dumps(
        {
            "schema": "cader.synthetic-attribute-chain.v1",
            "basis": "synthetic_fixture",
            "source_sha256": SOURCE,
            "layout": model.block_record_handle,
            "chains": chains,
        }
    ).encode()
    pin = _hash(witness)
    return doc, witness, pin, _write(deepcopy(doc)), _write(deepcopy(doc))


def test_two_fresh_streams_count_unknown_locks_and_keep_native_refusal(sample):
    _, witness, pin, a, b = sample
    assert a != b
    assert _read(a, b, witness, pinned_witness_sha256=pin) == {
        **LIMITS,
        "status": "compared",
        "byte_identical": False,
        "chains": 3,
        "attributes": 6,
        "left": UNCHANGED,
        "right": UNCHANGED,
        "both_changed_fields": 0,
        "same_wrong_values": 0,
        "both_absent_locks": 3,
        "both_absent_expected_set_locks": 0,
    }
    identical = _read(a, a, witness)
    assert identical["byte_identical"] and not identical["export_independence_verified"]
    for native in (native_snapshot_coverage, native_member_order):
        assert native.inspect(a, sha256=_hash(a))["status"] == "refused"


def _permuted(source, order):
    doc = deepcopy(source)
    refs = list(doc.modelspace())
    first = [ref.attribs[0] for ref in refs]
    for ref, index in zip(refs, order, strict=True):
        ref.attribs[0] = first[index]
    return _write(doc)


@pytest.mark.parametrize(
    "left,right,common,same",
    [
        ((1, 0, 2), (1, 0, 2), 2, 2),
        ((1, 2, 0), (2, 0, 1), 3, 0),
        ((1, 0, 2), (0, 1, 2), 0, 0),
    ],
)
def test_same_slot_swaps_and_different_wrong_parents(sample, left, right, common, same):
    doc, witness, pin, _, _ = sample
    result = _read(_permuted(doc, left), _permuted(doc, right), witness, pinned_witness_sha256=pin)
    for side, order in (("left", left), ("right", right)):
        moved = sum(i != j for i, j in enumerate(order))
        assert result[side]["changes"] == {**UNCHANGED["changes"], "sequence_parent": moved}
    assert result["both_changed_fields"] == common
    assert result["same_wrong_values"] == same


def test_physical_owner_and_ordinal_can_change_without_changing_parent(sample):
    source, witness, _, a, _ = sample
    doc = deepcopy(source)
    model = doc.modelspace()
    first, second, _ = model
    first.attribs[0].dxf.owner = first.dxf.handle
    first.seqend.dxf.owner = model.block_record_handle
    second.attribs.reverse()
    result = _read(a, _write(doc), witness)
    assert result["left"] == UNCHANGED
    assert result["right"]["changes"] == {
        **UNCHANGED["changes"],
        "physical_owner": 2,
        "position": 2,
    }
    assert result["both_changed_fields"] == 0


def test_lock_omission_is_not_an_explicit_zero_or_a_wrong_value(sample):
    source, witness, _, _, _ = sample
    doc = deepcopy(source)
    first, second, _ = doc.modelspace()
    first.attribs[0].dxf.lock_position = 0
    second.attribs[1].dxf.lock_position = 1
    result = _read(_write(deepcopy(doc)), _write(deepcopy(doc)), witness)
    assert (
        result["left"]
        == result["right"]
        == {
            "changes": {**UNCHANGED["changes"], "lock": 1},
            "absent_locks": 3,
            "absent_expected_set_locks": 1,
        }
    )
    assert result["both_absent_expected_set_locks"] == 1
    assert result["both_changed_fields"] == result["same_wrong_values"] == 1


def test_equal_missing_counts_can_refer_to_different_children(sample):
    source, witness, _, _, _ = sample
    a, b = deepcopy(source), deepcopy(source)
    a.modelspace()[0].attribs[0].dxf.lock_position = 0
    b.modelspace()[1].attribs[0].dxf.lock_position = 0
    result = _read(_write(a), _write(b), witness)
    assert (
        result["left"]
        == result["right"]
        == {
            **UNCHANGED,
            "absent_locks": 4,
            "absent_expected_set_locks": 1,
        }
    )
    assert result["both_absent_locks"] == 3
    assert result["both_absent_expected_set_locks"] == 0
    assert result["both_changed_fields"] == 0


def test_inventory_must_match_all_insert_and_typed_child_identities(sample):
    _, witness, _, a, b = sample
    spec = json.loads(witness)
    spec["chains"].reverse()
    result = _read(a, b, json.dumps(spec).encode())
    assert result["left"] == result["right"] == UNCHANGED
    spec["chains"].pop()
    assert _read(a, b, json.dumps(spec).encode()) == REFUSED
    spec = json.loads(witness)
    children = spec["chains"][0]["children"]
    att, _, end = children
    att["handle"], end["handle"] = end["handle"], att["handle"]
    assert _read(a, b, json.dumps(spec).encode()) == REFUSED
    att["handle"], end["handle"] = "FFFFE", att["handle"]
    assert _read(a, b, json.dumps(spec).encode()) == REFUSED
    children.pop(0)
    assert _read(a, b, json.dumps(spec).encode()) == REFUSED


def test_broken_framing_crossed_chains_or_ambiguous_identities_refuse(sample):
    _, witness, _, a, b = sample
    from ezdxf.lldxf import types

    rows = list(native_snapshot_bytes.checked_rows(a, None))
    first = next(i for i, row in enumerate(rows) if row[0] == (0, "INSERT"))
    parent, one, two, end, other = rows[first : first + 5]
    last = next(row for row in reversed(rows) if row[0] == (0, "SEQEND"))
    table = next(row for row in rows if row[:2] == [(0, "TABLE"), (2, "BLOCK_RECORD")])
    layout = next(row for row in rows if row[0] == (0, "LAYOUT"))

    def refuse(altered):
        damaged = native_snapshot_bytes._MAGIC + b"".join(
            native_snapshot_bytes._encoded(row, types) for row in altered
        )
        assert _read(damaged, b, witness) == REFUSED
        assert _read(b, damaged, witness) == REFUSED

    # Same rows and identities, but a premature end, a nested INSERT or
    # interleaved SEQENDs. The witness cannot supply a new chain boundary.
    for left, right in ((one, end), (two, other), (end, last)):
        i, j = rows.index(left), rows.index(right)
        swapped = rows.copy()
        swapped[i], swapped[j] = swapped[j], swapped[i]
        refuse(swapped)

    for old, new in (
        (end, []),
        (last, []),
        (one, []),
        (one, [one, one]),
        (table, [table[:-1] + [(70, 1)]]),
        (layout, [layout[:-1] + [(330, parent[1][1])]]),
        (parent, [parent[:6] + [(66, 0)] + parent[7:]]),
        (one, [one + [one[2]]]),
        (two, [two[:2] + [(330, other[1][1])] + two[3:]]),
        (two, [two[:1] + [one[1]] + two[2:]]),
        (end, [end[:2] + [(330, other[1][1])] + end[3:]]),
        (one, [one[:-2] + [(280, 1)] + one[-2:]]),
        (two, [two[:-2] + [(280, 2)] + two[-2:]]),
        (one, [one[:5] + [(100, "PrivateOther")] + one[6:]]),
    ):
        offset = rows.index(old)
        refuse(rows[:offset] + new + rows[offset + 1 :])
    assert _read(a, b + b"\0\0EOF\0", witness) == REFUSED
    stop = b"AcDbBlockReference\0"
    assert _read(a, b[: b.index(stop) + len(stop)], witness) == REFUSED


def test_source_and_witness_contradictions_refuse_before_decoding(sample, monkeypatch):
    _, witness, _, a, b = sample
    monkeypatch.setattr(chain.wire, "checked_rows", lambda *_: pytest.fail("decoded"))
    spec = json.loads(witness)
    for key, value in [
        ("source_sha256", _hash(a)),
        ("schema", "cader.native-expected-fields.v1"),
        ("basis", "independent_pre_export"),
        ("layout", spec["chains"][0]["insert"]),
        ("chains", []),
        ("chains", spec["chains"] * 2),
        ("unexpected", True),
    ]:
        altered = json.dumps({**spec, key: value}).encode()
        assert _read(a, b, altered) == REFUSED
    for key, value in [
        ("handle", spec["chains"][1]["children"][1]["handle"]),
        ("physical_owner", spec["chains"][0]["insert"]),
        ("kind", "SEQEND"),
        ("lock", True),
        ("lock", 1.0),
        ("lock", 2),
    ]:
        altered = deepcopy(spec)
        altered["chains"][0]["children"][0][key] = value
        assert _read(a, b, json.dumps(altered).encode()) == REFUSED
    repeated = b'{"basis":"synthetic_fixture",' + witness[1:]
    assert _read(a, b, repeated) == REFUSED
    for source in (_hash(a), _hash(b)):
        altered = json.dumps({**spec, "source_sha256": source}).encode()
        assert (
            _read(a, b, altered, left_source_sha256=source, right_source_sha256=source) == REFUSED
        )


def test_bad_pins_and_out_of_bounds_inputs_need_no_decoder(monkeypatch):
    monkeypatch.setattr(chain.wire, "checked_rows", lambda *_: pytest.fail("decoded"))
    data = native_snapshot_bytes._MAGIC + b"\0\0EOF\0"
    valid = json.dumps(
        {
            "schema": "cader.synthetic-attribute-chain.v1",
            "basis": "synthetic_fixture",
            "source_sha256": SOURCE,
            "layout": "A",
            "chains": [
                {
                    "insert": "1",
                    "children": [
                        {"handle": "2", "physical_owner": "A", "kind": "ATTRIB", "lock": 0},
                        {"handle": "3", "physical_owner": "1", "kind": "SEQEND"},
                    ],
                }
            ],
        }
    ).encode()
    for name in ("left_sha256", "right_sha256", "pinned_witness_sha256", "right_source_sha256"):
        assert _read(data, data, valid, **{name: SOURCE.upper()}) == REFUSED
    over_limit = data * ((256 << 10) // len(data) + 1)
    for bad in (b"", data[:-1], over_limit, bytearray(data)):
        assert _read(bad, data, valid) == REFUSED
        assert _read(data, bad, valid) == REFUSED
    for bad in (b"", b"[" * 65537, b"\xff", b"{" * 128, b"[]"):
        assert _read(data, data, bad) == REFUSED
