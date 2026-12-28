"""Offline binary receipts with a model-layout thumbnail and attached attributes.

Usage: native_attribute_chains.py engineering-UUID engineering-UUID
Only the observed five-schema profile and single-attribute model INSERTs
are supported. The thumbnail is opaque. Never reconstruct a missing target
from a tag, a picture, a normalized SEQEND owner or an incomplete export.
"""

import hashlib
import json
import logging
import math
import sys
from dataclasses import dataclass, field

if __package__:
    from . import native_alternate_read as exports
else:
    import native_alternate_read as exports

require = exports.require
one = exports._one
MAX_PAYLOAD = 1 << 20
MAX_CHAINS = 10000
SECTIONS = (*exports.SECTIONS, "ACDSDATA")
HEADER = [(0, "SECTION"), (2, "ACDSDATA"), (70, 2), (71, 8)]
# These are literal format identifiers, not drawing-specific schema names.
ID = "AcDbDs::ID"
FIELDS = (
    ("AcDbDs::TreatedAsObjectDataSchema", "AcDbDs::TreatedAsObjectData", 1),
    ("AcDbDs::LegacySchema", "AcDbDs::Legacy", 1),
    ("AcDbDs::IndexedPropertySchema", "AcDs:Indexable", 1),
    ("AcDbDs::HandleAttributeSchema", "AcDbDs::HandleAttribute", 7),
)


def _schemas():
    first = [
        (0, "ACDSSCHEMA"),
        (90, 0),
        (1, "AcDb_Thumbnail_Schema"),
        (2, ID),
        (280, 10),
        (91, 8),
        (2, "Thumbnail_Data"),
        (280, 15),
        (91, 0),
    ]
    rows = [first]
    for i, (schema, name, kind) in enumerate(FIELDS, 1):
        first.extend(
            [
                (101, "ACDSRECORD"),
                (95, 0) if i <= 2 else (1, ID),
                (90, i),
                (2, name),
                (280, kind),
                (282 if i == 4 else 291, 1),
            ]
        )
        row = [
            (0, "ACDSSCHEMA"),
            (90, i),
            (1, schema),
            (2, name),
            (280, kind),
            (91, int(i == 4)),
        ]
        if i == 4:
            row.append((284, 1))
        rows.append(row)
    return rows


def _thumbnail(rows, layout):
    require(len(rows) == 6 and rows[:-1] == _schemas())
    row = rows[-1]
    require(
        row[:7]
        == [
            (0, "ACDSRECORD"),
            (90, 0),
            (2, ID),
            (280, 10),
            (320, layout),
            (2, "Thumbnail_Data"),
            (280, 15),
        ]
    )
    require(len(row) >= 9 and row[7][0] == 94)
    size = row[7][1]
    require(type(size) is int and 0 < size <= MAX_PAYLOAD)
    require(len(row) - 8 == (size + 126) // 127)
    digest = hashlib.sha256()
    for i, (code, data) in enumerate(row[8:]):
        require(
            code == 310
            and isinstance(data, bytes)
            and len(data) == min(127, size - i * 127)
        )
        digest.update(data)
    return digest.digest()


def _owner(row):
    require(one(row, 330) == exports._owner(row))
    return exports._id(one(row, 330))


def _chain(rows, model):
    parent, attr, end = rows
    h = exports._id(one(parent, 5))
    require(_owner(parent) == model and _owner(attr) == _owner(end) == h)
    require([k for k, v in parent[:11]] == [0, 5, 330, 100, 8, 100, 66, 2, 10, 20, 30])
    require(
        parent[3] == (100, "AcDbEntity") and parent[5] == (100, "AcDbBlockReference")
    )
    require(one(parent, 66) == 1 and one(parent, 2) and exports._point(parent))
    require(
        [k for k, v in parent[11:]]
        == [k for k in (41, 42, 43, 50) if one(parent, k) is not None]
    )
    require(
        all(math.isfinite(v) for k, v in parent[11:])
        and all(one(parent, k, 1) != 0 for k in (41, 42, 43))
    )
    require(
        [k for k, v in attr]
        == [0, 5, 330, 100, 8, 100, 10, 20, 30, 40, 1, 100, 280, 2, 70, 280]
    )
    require(
        [v for k, v in attr if k == 100] == ["AcDbEntity", "AcDbText", "AcDbAttribute"]
    )
    require([v for k, v in attr if k == 280] == [0, 0] and one(attr, 70) in (0, 1))
    require(one(attr, 2) and isinstance(one(attr, 1), str) and exports._point(attr))
    require(math.isfinite(one(attr, 40)) and one(attr, 40) > 0)
    require(
        [k for k, v in end] == [0, 5, 330, 100, 8] and end[3] == (100, "AcDbEntity")
    )
    return h


@dataclass
class Evidence:
    index: exports.Index = field(default_factory=exports.Index)
    layout: str = ""
    records: dict = field(default_factory=dict)
    objects: dict = field(default_factory=dict)
    attached: dict = field(default_factory=dict)
    data: list = field(default_factory=list)
    ordered_digest: bytes = b""
    payload_digest: bytes = b""
    normalized: int = 0
    timers: dict = field(default_factory=dict)

    def finish(self):
        idx = self.index
        require(
            idx.model and self.attached and idx.records.keys() == idx.definitions.keys()
        )
        require(self.attached.keys() == idx.reverse.keys() == idx.inserts.keys())
        require(self.layout in self.objects)
        layout = self.objects[self.layout]
        require(layout[0] == (0, "LAYOUT"))
        positions = [i for i, x in enumerate(layout) if x == (100, "AcDbLayout")]
        require(len(positions) == 1)
        _owner(layout[: positions[0]])
        layout_data = layout[positions[0] + 1 :]
        require(one(layout_data, 330) == idx.model and one(layout_data, 71) == 0)
        require(
            [k for k, v in self.records.items() if one(v, 340) == self.layout]
            == [idx.model]
        )
        for h, target in idx.reverse.items():
            require(
                one(self.records[target], 340, "0") == "0"
                and idx.definitions[target] == 0
            )
            require(idx.inserts[h][0] == idx.records[target])
        self.payload_digest = _thumbnail(self.data, self.layout)
        return self

    def counts(self):
        return {
            "surveyed_model_entities": len(self.index.model_items),
            "block_records": len(self.records),
            "model_inserts": len(self.attached),
            "attributes": len(self.attached),
            "invisible_attributes": sum(
                one(rows[1], 70) == 1 for rows in self.attached.values()
            ),
            "physical_seqend_insert_owners": len(self.attached),
            "loader_seqend_model_owners": self.normalized,
            "schemas": len(self.data) - 1,
            "model_layout_thumbnails": 1,
            "thumbnail_chunks": len(self.data[-1]) - 8,
            "thumbnail_bytes": self.data[-1][7][1],
        }


def _read(rows):
    evidence = Evidence()
    idx = evidence.index
    digest = hashlib.sha256()
    section = block = table = None
    tables = set()
    pending = []
    count = 0
    ended = False
    for i, row in enumerate(rows):
        require(i < 200000 and not ended and row and row[0][0] == 0)
        kind = row[0][1]
        # Track runtime counter changes and BLKREFS permutations separately.
        # Keep the exact byte comparison, even for a timer-only difference.
        if kind == "BLOCK_RECORD":
            links = iter(sorted(exports._links(row)))
            ordered = [(k, next(links) if k == 331 else v) for k, v in row]
        elif kind == "SECTION" and row[1:2] == [(2, "HEADER")]:
            ordered = row.copy()
            for j, (key, name) in enumerate(row):
                if key == 9 and name in ("$TDINDWG", "$TDUSRTIMER"):
                    require(name not in evidence.timers and j + 1 < len(row))
                    code, value = row[j + 1]
                    require(
                        code == 40 and type(value) is float and math.isfinite(value)
                    )
                    evidence.timers[name] = value
                    ordered[j + 1] = (40, None)
        else:
            ordered = row
        digest.update(repr(ordered).encode("utf8") + b"\n")
        if pending:
            require(kind == ("ATTRIB" if len(pending) == 1 else "SEQEND"))
        if kind == "SECTION":
            require(not section and count < len(SECTIONS))
            section = SECTIONS[count]
            count += 1
            require(len(row) >= 2 and row[1] == (2, section))
            if section == "HEADER":
                require(row[-1] != (9, "$ACADVER"))
                versions = [
                    row[j + 1] for j, v in enumerate(row) if v == (9, "$ACADVER")
                ]
                require(versions in ([(1, "AC1027")], [(1, "AC1032")]))
            elif section == "ACDSDATA":
                require(row == HEADER)
            else:
                require(len(row) == 2)
            continue
        if kind == "EOF":
            require(not section and count == len(SECTIONS) and len(row) == 1)
            ended = True
            continue
        require(section)
        if kind == "ENDSEC":
            require(not block and not table and len(row) == 1)
            section = None
            continue
        if section == "ACDSDATA":
            require(len(evidence.data) < 6)
            evidence.data.append(row)
            continue
        require(kind not in ("ACDSRECORD", "ACDSSCHEMA"))
        if kind in ("INSERT", "ATTRIB", "SEQEND"):
            require(section == "ENTITIES")
        if kind == "LAYOUT":
            require(section == "OBJECTS")
        h = one(row, 105 if kind == "DIMSTYLE" else 5)
        if h is not None:
            require(exports._id(h) not in idx.ids)
            idx.ids.add(h)
        if section == "TABLES":
            if kind == "TABLE":
                table_name = one(row, 2)
                require(not table and table_name and table_name not in tables)
                table = table_name
                tables.add(table)
            elif kind == "ENDTAB":
                require(table)
                table = None
            else:
                require(kind == table)
                if kind == "BLOCK_RECORD":
                    idx.record(exports._id(h), row)
                    evidence.records[h] = row
                    if h == idx.model:
                        evidence.layout = exports._id(one(row, 340))
        elif section == "BLOCKS":
            require(h and idx.model)
            if kind == "BLOCK":
                require(not block)
                block = _owner(row)
                require(block in idx.records and block not in idx.definitions)
                require(one(row, 2) == idx.records[block])
                idx.definitions[block] = one(row, 70, 0)
                idx.members[block] = []
            elif kind == "ENDBLK":
                require(block and _owner(row) == block)
                block = None
            else:
                require(block and _owner(row) == block)
                require(
                    kind
                    in (exports.dwg.CORE - {"INSERT", "ATTRIB", "ATTDEF"}) | {"SOLID"}
                )
                idx.entity(h, row, block)
        elif section == "ENTITIES":
            require(h)
            if kind in ("ATTRIB", "SEQEND"):
                require(pending)
                pending.append(row)
                if kind == "SEQEND":
                    require(len(evidence.attached) < MAX_CHAINS)
                    key = _chain(pending, idx.model)
                    evidence.attached[key] = pending
                    pending = []
            else:
                require(
                    kind in exports.dwg.CORE - {"ATTDEF"} and _owner(row) == idx.model
                )
                idx.entity(h, row, None)
                if kind == "INSERT":
                    pending = [row]
        elif section == "OBJECTS":
            require(
                kind
                not in ("INSERT", "ATTRIB", "SEQEND", "BLOCK_RECORD", "BLOCK", "ENDBLK")
            )
            if kind == "LAYOUT":
                evidence.objects[exports._id(h)] = row
        else:
            require(section == "CLASSES" and kind == "CLASS")
    require(ended and not pending)
    evidence.ordered_digest = digest.digest()
    return evidence.finish()


def _decoded(evidence, doc):
    idx = evidence.index
    require(doc.modelspace().block_record_handle == idx.model)
    require(list(doc.acdsdata.section_info) == HEADER)
    entities = doc.acdsdata.entities
    require(
        len(entities) == 6
        and [list(v.tags) for v in entities[:-1]] == evidence.data[:-1]
    )
    record = entities[-1]
    require(record.dxftype() == "ACDSRECORD" and record.flags == (90, 0))
    require(
        [tuple(v) for part in record.sections for v in part] == evidence.data[-1][2:]
    )
    normalized = 0
    for h, (parent, raw, end) in evidence.attached.items():
        insert = doc.entitydb[h]
        require(insert.dxftype() == "INSERT" and insert.dxf.handle == h)
        require(insert.dxf.owner == idx.model and insert.dxf.name == one(parent, 2))
        require(insert.block().block_record_handle == idx.reverse[h])
        require(len(insert.attribs) == 1)
        attr = insert.attribs[0]
        require(attr.dxftype() == "ATTRIB" and attr.dxf.handle == one(raw, 5))
        require(attr is doc.entitydb[one(raw, 5)] and attr.dxf.owner == h)
        require(attr.dxf.tag == one(raw, 2) and attr.dxf.text == one(raw, 1))
        require(
            attr.dxf.flags == one(raw, 70)
            and tuple(attr.dxf.insert) == exports._point(raw)
        )
        seq = insert.seqend
        require(seq.dxf.handle == one(end, 5))
        require(seq is doc.entitydb[one(end, 5)] and seq.dxftype() == "SEQEND")
        # ezdxf may transfer 330 to the containing block record while
        # linking the SEQEND. The original stream must still name INSERT.
        require(seq.dxf.owner in (h, idx.model))
        normalized += int(seq.dxf.owner == idx.model)
    evidence.normalized = normalized


def _native(bundle):
    require(exports.reverse.RUN.fullmatch(bundle.folder.name))
    work = bundle.folder / "dwg-read"
    require(
        not (work / "truncation.json").exists()
        and not (bundle.folder / "failure.json").exists()
    )
    src = bundle.read("source.dwg", exports.LIMIT)
    require(len(src) >= 64 and src[:6] in exports.dwg.VERSIONS)
    require(src == bundle.read("dwg-read/source.dwg", exports.LIMIT))
    sha = exports.digest(src)
    same = exports.reverse._same
    same(bundle.info("claim.json"), {"source": sha, "autocad": True})
    same(
        bundle.info("dwg-read/dispatch.json"),
        {"source": sha, "operation": "DXFOUT", "target": "database.dxf"},
    )
    script = bundle.read("dwg-read/job.scr").decode("ascii").splitlines()
    require(script == [*exports.dwg._export(work), "_.QUIT", "_Y"])
    raw = bundle.read("dwg-read/database.dxf", exports.LIMIT)
    require(raw.startswith(exports.BINARY) and raw.endswith(b"\0\0EOF\0"))
    text = bundle.read("dwg-read/native.txt")
    receipt = bundle.info("dwg-read/receipt.json")
    digest = exports.digest(raw)
    require(receipt["source"] == sha and receipt["dxf"] == digest)
    evidence = _read(exports.truncation._rows(raw))
    require(exports.dwg._survey(work) == evidence.index.model_items)
    doc = exports.dwg._database(work / "database.dxf")
    same(
        receipt,
        {
            "source": sha,
            "dxf": digest,
            "survey": exports.digest(text),
            "original_unchanged": True,
            "native_top_level": exports.dwg._native_check(work, doc),
            "database": exports.dwg._inventory(doc),
        },
    )
    _decoded(evidence, doc)
    bundle.check()
    return sha, digest, evidence


def _compare(left, right, identical):
    shared = left.attached.keys() & right.attached.keys()
    changed = sum(left.attached[h] != right.attached[h] for h in shared)
    positions = 0
    for h in left.records.keys() & right.records.keys():
        a, b = (list(exports._links(side.records[h])) for side in (left, right))
        if sorted(a) == sorted(b):
            positions += sum(x != y for x, y in zip(a, b, strict=True))
    timers = sum(
        left.timers.get(k) != right.timers.get(k)
        for k in left.timers.keys() | right.timers.keys()
    )
    if identical:
        require(
            left.ordered_digest == right.ordered_digest and not timers and not positions
        )
        status = "identical_exports"
    elif timers and not positions and left.ordered_digest == right.ordered_digest:
        status = "header_timer_changes_only"
    elif positions and not timers and left.ordered_digest == right.ordered_digest:
        status = "reverse_permutation_only"
    elif positions and timers and left.ordered_digest == right.ordered_digest:
        status = "header_timers_and_reverse_permutation"
    else:
        status = "differences"
    return {
        "schema": "cader.native-attribute-comparison.v1",
        "status": status,
        "source_bytes_equal": True,
        "export_bytes_equal": identical,
        "left": left.counts(),
        "right": right.counts(),
        "thumbnail_payload_equal": left.payload_digest == right.payload_digest,
        "attribute_chain_fields_changed": changed,
        "unpaired_insert_ids": len(left.attached.keys() ^ right.attached.keys()),
        "reverse_positions_changed": positions,
        "header_timers_changed": timers,
        "review_only": True,
        "thumbnail_content_interpreted": False,
        "source_btr_state_verified": False,
        "lossless_verified": False,
        "geometry_verified": False,
        "independent_producer_verified": False,
        "complete_database": False,
        "engineering_verified": False,
        "signoff_verified": False,
        "write_authorized": False,
        "retry": False,
        "ok": False,
    }


def compare(first, second):
    require(first != second)
    a, b = exports.Inputs(first), exports.Inputs(second)
    source, left_digest, left = _native(a)
    require(exports.digest(b.read("source.dwg", exports.LIMIT)) == source)
    other, right_digest, right = _native(b)
    require(source == other)
    result = _compare(left, right, left_digest == right_digest)
    a.check()
    b.check()
    return result


def main(argv):
    disabled = logging.root.manager.disable
    try:
        logging.disable(logging.CRITICAL)
        require(len(argv) == 2)
        result = compare(*argv)
    except Exception:  # noqa: BLE001
        print('{"status":"unverified"}')
        return 1
    finally:
        logging.disable(disabled)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
