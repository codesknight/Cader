"""Independent in-memory source, two writes, and intentionally malformed controls."""

import json
import math
import sys
from copy import deepcopy
from pathlib import Path

import pytest
from test_native_attribute_chain import LIMITS, _hash, _write

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "benchmark"))
try:
    import native_attribute_values as api
finally:
    sys.path.pop(0)

SOURCE = _hash(b"synthetic values recipe 1")
BOUNDARY = {**LIMITS, "scope": "synthetic_attribute_values"}
REFUSED = {**BOUNDARY, "status": "refused"}


def _encode(obj):
    return json.dumps(obj).encode()


def _expect(doc):
    def item(entity):
        d = entity.dxf
        row = {"kind": entity.dxftype(), "handle": d.handle, "layer": d.layer}
        if row["kind"] == "LINE":
            return {**row, "start": list(d.start), "end": list(d.end)}
        row["point"] = list(d.insert)
        if row["kind"] == "INSERT":
            return {**row, "name": d.name}
        if row["kind"] == "ATTDEF":
            row["lock"] = d.lock_position
        return {**row, "text": d.text, "tag": d.tag, "flags": d.flags}

    chains, attributes = [], []
    for ref in doc.modelspace().query("INSERT"):
        children = []
        for e in [*ref.attribs, ref.seqend]:
            child = {"handle": e.dxf.handle, "physical_owner": e.dxf.owner, "kind": e.dxftype()}
            if child["kind"] == "ATTRIB":
                child["lock"] = e.dxf.lock_position
                attributes.append(item(e))
            children.append(child)
        chains.append({"insert": ref.dxf.handle, "children": children})
    source = {"source_sha256": SOURCE, "basis": "synthetic_fixture"}
    witness = _encode(
        {
            **source,
            "schema": "cader.synthetic-attribute-chain.v1",
            "chains": chains,
            "layout": doc.modelspace().block_record_handle,
        }
    )
    values = _encode(
        {
            **source,
            "schema": "cader.synthetic-attribute-values.v1",
            "chain_sha256": _hash(witness),
            "blocks": [
                {
                    "handle": b.block_record_handle,
                    "name": b.name,
                    "base": list(b.block.dxf.base_point),
                    "members": [item(e) for e in b],
                }
                for b in doc.blocks
            ],
            "attributes": attributes,
        }
    )
    return {
        "left_source_sha256": SOURCE,
        "right_source_sha256": SOURCE,
        "witness": witness,
        "pinned_witness_sha256": _hash(witness),
        "values": values,
        "pinned_values_sha256": _hash(values),
    }


@pytest.fixture(scope="module")
def sample():
    doc = pytest.importorskip("ezdxf").new("R2018")
    part = doc.blocks.new("PrivatePart")
    part.add_line((0, 0), (1, 1))
    doc.blocks.new("Spare").add_line((0, 1), (1, 0))
    model = doc.modelspace()
    model.add_line((0, 2), (1, 2))
    for i in range(2):
        part.add_attdef(
            f"T{i}",
            (0, i),
            text="PrivateDefault",
            dxfattribs={"flags": 9 * i, "lock_position": 1 - i},
        )
    for x in range(2):
        ref = model.add_blockref("PrivatePart", (x, 0))
        for i in range(2):
            ref.add_attrib(
                f"T{i}", "PrivateValue", (x, i), dxfattribs={"flags": 9 * i, "lock_position": 1 - i}
            )
    pins = _expect(doc)
    return doc, pins, _write(deepcopy(doc)), _write(deepcopy(doc))


def _compare(a, b, options, **overrides):
    pins = {"left_sha256": _hash(a), "right_sha256": _hash(b), **options}
    return api.compare(a, b, **(pins | overrides))


def _same(doc, options):
    return _compare(_write(deepcopy(doc)), _write(deepcopy(doc)), options)


def test_scoped_counts_and_chain_unknowns_are_separate(sample):
    _, pins, a, b = sample
    result = _compare(a, b, pins)
    assert a != b and result["status"] == "compared"
    assert result.items() >= BOUNDARY.items()
    assert result["expected_records"] == 15 and result["expected_fields"] == 75
    assert result["left"] == result["right"]
    assert result["left"]["checked_fields"] == 74
    assert result["both_absent_definition_locks"] == 1
    assert result["chain"]["both_absent_locks"] == 2
    assert result["both_changed_fields"] == result["both_missing_records"] == 0
    assert result["both_extra_records"] == result["both_absent_expected_set_locks"] == 0
    assert "Private" not in json.dumps(result)
    assert _hash(a) not in json.dumps(result)
    assert _hash(pins["values"]) not in json.dumps(result)


@pytest.mark.parametrize(
    "kind,field,value,key",
    [
        ("ATTRIB", "text", "Different", "text"),
        ("ATTRIB", "tag", "Other", "tag"),
        ("ATTRIB", "insert", (6.0, 1.0, 0.0), "point"),
        ("ATTRIB", "flags", 1, "hidden"),
        ("ATTDEF", "text", "Changed default", "text"),
        ("ATTDEF", "tag", "Other", "tag"),
        ("ATTDEF", "insert", (0.0, -0.0, 0.0), "point"),
        ("ATTDEF", "flags", 8, "preset"),
        ("INSERT", "name", "Spare", "name"),
        ("LINE", "end", (math.nextafter(1.0, 2.0), 1.0, 0.0), "end"),
    ],
)
def test_selected_values_survive_a_pair_of_identical_faults(sample, kind, field, value, key):
    source, pins, _, _ = sample
    doc = deepcopy(source)
    ref = doc.modelspace().query("INSERT")[0]
    entity = {
        "INSERT": ref,
        "ATTRIB": ref.attribs[0],
        "ATTDEF": doc.blocks["PrivatePart"][1],
        "LINE": doc.blocks["PrivatePart"][0],
    }[kind]
    setattr(entity.dxf, field, value)
    result = _same(doc, pins)
    assert result["left"] == result["right"]
    assert result["left"]["changes"][kind][key] == 1
    assert result["both_changed_fields"] == result["same_wrong_values"] == 1
    assert result["chain"]["both_changed_fields"] == 0
    assert not result["target_block_verified"]


def test_unreferenced_geometry_missing_and_new_handles_are_separate(sample):
    source, pins, _, _ = sample
    doc = deepcopy(source)
    spare = doc.blocks["Spare"]
    spare[0].dxf.start = (-0.0, 1.0, 0.0)
    spare.block.dxf.base_point = (1, 2, 3)
    result = _same(doc, pins)
    assert result["left"]["changes"]["LINE"]["start"] == 1
    assert result["left"]["changes"]["BLOCK_RECORD"]["base"] == 1
    spare.delete_entity(spare[0])
    spare.add_line((0, 1), (1, 0))
    result = _same(doc, pins)
    assert result["both_missing_records"] == result["both_extra_records"] == 1
    assert result["left"]["missing_by_kind"]["LINE"] == 1
    assert result["left"]["extra_by_kind"]["LINE"] == 1
    assert result["left"]["missing_record_fields"] == 5
    assert result["left"]["checked_fields"] == 69
    assert result["both_changed_fields"] == 1


def test_direct_order_and_shifted_child_belong_to_different_scopes(sample):
    source, pins, _, _ = sample
    doc = deepcopy(source)
    part = doc.blocks["PrivatePart"]
    line = part[0]
    part.unlink_entity(line)
    part.add_entity(line)
    a, b = doc.modelspace().query("INSERT")
    a.attribs[0], b.attribs[0] = b.attribs[0], a.attribs[0]
    result = _same(doc, pins)
    assert result["left"]["changes"]["LINE"]["position"] == 1
    assert result["left"]["changes"]["ATTDEF"]["position"] == 2
    assert result["both_changed_fields"] == 3
    assert result["chain"]["left"]["changes"]["sequence_parent"] == 2


def test_locks_and_omissions_never_collapse_to_a_default(sample):
    source, pins, _, _ = sample
    doc = deepcopy(source)
    first, second = doc.blocks["PrivatePart"].query("ATTDEF")
    first.dxf.lock_position = 0
    second.dxf.lock_position = 1
    result = _same(doc, pins)
    assert result["both_absent_expected_set_locks"] == 1
    assert result["both_absent_definition_locks"] == 1
    assert result["left"]["changes"]["ATTDEF"]["lock"] == 1
    assert result["chain"]["both_absent_expected_set_locks"] == 0


def test_same_key_different_wrong_text_and_a_one_sided_change(sample):
    source, pins, clean, _ = sample
    a, b = deepcopy(source), deepcopy(source)
    a.modelspace().query("INSERT")[0].attribs[0].dxf.text = "left"
    b.modelspace().query("INSERT")[0].attribs[0].dxf.text = "right"
    left, right = _write(a), _write(b)
    both = _compare(left, right, pins)
    assert both["both_changed_fields"] == 1 and both["same_wrong_values"] == 0
    one = _compare(left, clean, pins)
    assert one["both_changed_fields"] == 0
    assert one["left"]["changed_fields"] == 1 and one["right"]["changed_fields"] == 0


def test_unselected_height_is_not_a_claim_of_equivalence(sample):
    source, pins, original, _ = sample
    doc = deepcopy(source)
    doc.blocks["PrivatePart"][1].dxf.height = 3.5
    left, right = _write(deepcopy(doc)), _write(deepcopy(doc))

    def height(data):
        rows = api.chain.wire.checked_rows(data, None)
        return next(v for row in rows if row[0] == (0, "ATTDEF") for k, v in row if k == 40)

    assert height(original) != height(left) == height(right) == 3.5
    result = _compare(left, right, pins)
    assert result["both_changed_fields"] == 0 and not result["lossless_verified"]


def test_broken_chain_and_malformed_definition_refuse_without_counts(sample):
    source, pins, a, b = sample
    doc = deepcopy(source)
    doc.modelspace().query("INSERT")[0].attribs.pop()
    assert _compare(_write(doc), b, pins) == REFUSED
    from ezdxf.lldxf import types

    wire = api.chain.wire
    rows = list(wire.checked_rows(a, None))
    index = next(i for i, r in enumerate(rows) if r[0] == (0, "ATTDEF"))
    row = rows[index]
    for damaged in (
        row + [row[-1]],
        row[:11] + [(100, "AcDbAttribute")] + row[12:],
        row[:2] + [(330, "FFFFE")] + row[3:],
        row[:-2] + [(280, 1)] + row[-2:],
    ):
        altered = rows[:index] + [damaged] + rows[index + 1 :]
        raw = wire._MAGIC + b"".join(wire._encoded(r, types) for r in altered)
        assert _compare(raw, b, pins) == REFUSED
        assert _compare(b, raw, pins) == REFUSED


def test_prior_is_bound_to_the_chain_and_rejects_ambiguity_before_decode(sample, monkeypatch):
    _, pins, a, b = sample
    monkeypatch.setattr(api.chain, "compare", lambda *_, **kw: pytest.fail("decoded"))
    spec = json.loads(pins["values"])
    for key, value in (
        ("basis", "other"),
        ("schema", "other"),
        ("source_sha256", _hash(a)),
        ("chain_sha256", _hash(b)),
        ("attributes", spec["attributes"][:-1]),
        ("blocks", spec["blocks"] * 2),
    ):
        bad = _encode({**spec, key: value})
        assert _compare(a, b, pins, values=bad, pinned_values_sha256=_hash(bad)) == REFUSED
    for key, value in (
        ("flags", True),
        ("flags", 2),
        ("flags", 8),
        ("tag", "Contradiction"),
        ("point", [0, 1, 0]),
        ("point", [0.0, 1.0]),
        ("handle", spec["attributes"][1]["handle"]),
        ("unexpected", 1),
    ):
        altered = deepcopy(spec)
        altered["attributes"][0][key] = value
        bad = _encode(altered)
        assert _compare(a, b, pins, values=bad, pinned_values_sha256=_hash(bad)) == REFUSED
    assert _compare(a, b, pins, pinned_values_sha256="0" * 64) == REFUSED


def test_invalid_chain_envelope_does_not_require_optional_decoder(monkeypatch):
    monkeypatch.setattr(api.chain, "compare", lambda *_, **kw: pytest.fail("decoded"))
    pins = {
        "left_source_sha256": SOURCE,
        "right_source_sha256": SOURCE,
        "witness": b"{}",
        "pinned_witness_sha256": _hash(b"{}"),
        "values": b"{}",
        "pinned_values_sha256": _hash(b"{}"),
    }
    assert _compare(b"bad", b"bad", pins) == REFUSED
