"""Check native SORTENTSTABLE ownership, mappings and loader order offline.

Usage: native_sort_tables.py engineering-UUID engineering-UUID

The named extension dictionary binds a table to its containing block record.
The 331 entries identify direct members. Each following group 5 is a sort
key only. No display, pick order or source DWG block target is established.
"""

import json
import logging
import re
import sys
from dataclasses import dataclass, field

if __package__:
    from . import native_attribute_chains as chains
else:
    import native_attribute_chains as chains

exports = chains.exports
require = exports.require
one = exports._one
ident = exports._id
MAX_PAIRS = 32000
MAX_TABLES = 128
KINDS = exports.dwg.CORE | {"TRACE", "SOLID", "VIEWPORT", "POLYLINE"}
NAME = "ACAD_SORTENTS"


@dataclass(frozen=True)
class Table:
    handle: str
    dictionary: str
    record: str
    pairs: tuple


def _table(row):
    # The reactor and the object's actual owner name the same dictionary.
    require(len(row) >= 8 and len(row) % 2 == 0 and len(row) <= 8 + 2 * MAX_PAIRS)
    require([k for k, v in row[:8]] == [0, 5, 102, 330, 102, 330, 100, 330])
    require(row[0] == (0, "SORTENTSTABLE") and row[2] == (102, "{ACAD_REACTORS"))
    require(row[4] == (102, "}") and row[6] == (100, "AcDbSortentsTable"))
    require(row[3] == row[5])
    pairs = {}
    for i in range(8, len(row), 2):
        code, h = row[i]
        key, value = row[i + 1]
        require(code == 331 and key == 5 and ident(h) not in pairs)
        require(isinstance(value, str) and re.fullmatch("[0-9A-F]{1,16}", value))
        pairs[h] = value
    return Table(
        ident(row[1][1]), ident(row[5][1]), ident(row[7][1]), tuple(pairs.items())
    )


def _dictionary(row):
    require(len(row) >= 8 and len(row) % 2 == 0)
    require(
        row[:3]
        == [(0, "DICTIONARY"), (5, ident(one(row, 5))), (330, ident(one(row, 330)))]
    )
    require(row[3:6] == [(100, "AcDbDictionary"), (280, 1), (281, 1)])
    entries = {}
    for i in range(6, len(row), 2):
        code, name = row[i]
        target, h = row[i + 1]
        require(code == 3 and target == 360 and name and name.upper() not in entries)
        require(name.upper() != NAME or name == NAME)
        entries[name.upper()] = ident(h)
    require(NAME in entries and len(set(entries.values())) == len(entries))
    return one(row, 330), entries[NAME]


def _extension(row):
    require(
        row[2:5]
        == [(102, "{ACAD_XDICTIONARY"), (360, ident(one(row, 360))), (102, "}")]
    )
    require(row.count((102, "{ACAD_XDICTIONARY")) == 1)
    return row[3][1]


def _redraw(members, pairs):
    # Preserve physical order on ties. The zero key sorts last.
    replacements = dict(pairs)

    def weight(handle):
        value = int(replacements.get(handle, handle), 16)
        return value == 0, value

    return tuple(sorted(members, key=weight))


@dataclass
class Graph:
    idx: exports.Index = field(default_factory=exports.Index)
    records: dict = field(default_factory=dict)
    layouts: dict = field(default_factory=dict)
    extensions: dict = field(default_factory=dict)
    dictionaries: dict = field(default_factory=dict)
    tables: dict = field(default_factory=dict)
    members: dict = field(default_factory=dict)
    orders: dict = field(default_factory=dict)
    attached: dict = field(default_factory=dict)
    normalized: int = 0
    auxiliary: list = field(default_factory=list)
    thumbnails: dict = field(default_factory=dict)

    def _check_thumbnails(self):
        if not self.auxiliary:
            return
        require(6 <= len(self.auxiliary) <= 5 + MAX_TABLES)
        for record in self.auxiliary[5:]:
            layout = ident(one(record, 320))
            require(layout in self.layouts and layout not in self.thumbnails)
            owner = self.layouts[layout]
            require(one(self.records[owner], 340) == layout)
            self.thumbnails[layout] = chains._thumbnail(
                [*self.auxiliary[:5], record], layout
            )

    def finish(self):
        idx = self.idx
        require(idx.model and idx.records.keys() == idx.definitions.keys())
        require(self.tables and len(self.tables) == len(self.dictionaries))
        for h, record in self.records.items():
            layout = one(record, 340, "0")
            if layout != "0":
                require(self.layouts.get(layout) == h)
        for layout, h in self.layouts.items():
            require(h in self.records and one(self.records[h], 340) == layout)
        self._check_thumbnails()
        # These 331s belong to BLOCK_RECORD, not SORTENTSTABLE. Require
        # separate evidence for each reference, including unsorted ones.
        require(idx.inserts.keys() == idx.reverse.keys())
        for h, target in idx.reverse.items():
            require(one(self.records[target], 340, "0") == "0")
            require(
                idx.inserts[h][0] == idx.records[target]
                and idx.inserts[h][1] is not None
            )
            require(idx.definitions[target] in (0, 1, 2, 3))
        for record, table in self.tables.items():
            require(record in self.records and table.dictionary in self.dictionaries)
            require(self.extensions.get(table.dictionary) == record)
            require(self.dictionaries[table.dictionary] == (record, table.handle))
            require(idx.definitions[record] in (0, 1, 2, 3))
            members = self.members[record]
            for h, _ in table.pairs:
                require(h in members)
            self.orders[record] = _redraw(members, table.pairs)
        return self

    def counts(self):
        pairs = [pair for t in self.tables.values() for pair in t.pairs]
        keys = [key for _, key in pairs]
        direct = sum(len(self.members[r]) for r in self.tables)
        return {
            "sort_tables": len(self.tables),
            "empty_tables": sum(not t.pairs for t in self.tables.values()),
            "model_tables": int(self.idx.model in self.tables),
            "direct_members_in_table_owners": direct,
            "explicit_entries": len(pairs),
            "fallback_handles": direct - len(pairs),
            "insert_entries_with_independent_target": sum(
                self.idx.kinds[h] == "INSERT" for h, _ in pairs
            ),
            "all_inserts_with_target": len(self.idx.inserts),
            "keys_matching_insert_target_by_value": sum(
                self.idx.reverse.get(h) == key for h, key in pairs
            ),
            "keys_equal_to_paired_handle": sum(h == key for h, key in pairs),
            "keys_equal_to_defined_handles": sum(key in self.idx.ids for key in keys),
            "keys_without_defined_handle": sum(key not in self.idx.ids for key in keys),
            "zero_keys": keys.count("0"),
            "duplicate_keys_within_tables": sum(
                len(t.pairs) - len({key for _, key in t.pairs})
                for t in self.tables.values()
            ),
            "direct_positions_reordered": sum(
                x != y
                for r, order in self.orders.items()
                for x, y in zip(self.members[r], order, strict=True)
            ),
            "layout_thumbnail_records": len(self.thumbnails),
            "all_direct_entities": sum(map(len, self.members.values())),
            "model_entities": len(self.idx.model_items),
            "subordinate_entities_excluded": sum(
                len(children) for children in self.attached.values()
            ),
            "physical_parent_chains": len(self.attached),
            "loader_seqend_record_owners": self.normalized,
        }


def _read(rows):
    g = Graph()
    idx = g.idx
    section = table = block = parent = None
    sections = []
    tables = set()
    ended = False
    for i, row in enumerate(rows):
        require(i < 200000 and not ended and row and row[0][0] == 0)
        kind = row[0][1]
        if parent:
            expected = "ATTRIB" if idx.kinds[parent] == "INSERT" else "VERTEX"
            require(kind in (expected, "SEQEND"))
        if kind == "SECTION":
            require(not section and len(row) >= 2 and row[1][0] == 2)
            section = row[1][1]
            sections.append(section)
            require(tuple(sections) == chains.SECTIONS[: len(sections)])
            if section == "HEADER":
                versions = [j for j, v in enumerate(row) if v == (9, "$ACADVER")]
                require(len(versions) == 1 and versions[0] + 1 < len(row))
                require(row[versions[0] + 1] in ((1, "AC1027"), (1, "AC1032")))
            elif section == "ACDSDATA":
                require(row == chains.HEADER)
            else:
                require(len(row) == 2)
            continue
        if kind == "EOF":
            require(
                not section
                and tuple(sections) in (exports.SECTIONS, chains.SECTIONS)
                and len(row) == 1
            )
            ended = True
            continue
        require(section)
        if kind == "ENDSEC":
            require(not table and not block and len(row) == 1)
            section = None
            continue
        if section == "ACDSDATA":
            require(len(g.auxiliary) < 5 + MAX_TABLES)
            g.auxiliary.append(row)
            continue
        require(kind not in ("ACDSRECORD", "ACDSSCHEMA"))
        if kind in ("DICTIONARY", "LAYOUT"):
            require(section == "OBJECTS")
        if kind in KINDS | {"BLOCK", "ENDBLK", "VERTEX", "SEQEND"}:
            require(section in ("BLOCKS", "ENTITIES"))
        if kind == "SORTENTSTABLE":
            require(section == "OBJECTS" and len(g.tables) < MAX_TABLES)
            sort = _table(row)
            require(sort.record not in g.tables)
            g.tables[sort.record] = sort
            h = sort.handle
        else:
            h = one(row, 105 if kind == "DIMSTYLE" else 5)
        if h is not None:
            require(ident(h) not in idx.ids)
            idx.ids.add(h)
        if section == "TABLES":
            if kind == "TABLE":
                require(not table)
                table = one(row, 2)
                require(table and table not in tables)
                tables.add(table)
            elif kind == "ENDTAB":
                require(table)
                table = None
            else:
                require(kind == table)
                if kind == "BLOCK_RECORD":
                    idx.record(ident(h), row)
                    g.records[h] = row
                    g.members[h] = {}
                    if (102, "{ACAD_XDICTIONARY") in row:
                        link = _extension(row)
                        require(link not in g.extensions)
                        g.extensions[link] = h
        elif section in ("BLOCKS", "ENTITIES"):
            require(h and idx.model)
            owner = exports._owner(row)
            marker = next((j for j, (k, _) in enumerate(row) if k == 100), len(row))
            require(not any(k == 330 for k, _ in row[marker:]))
            if kind == "BLOCK":
                require(section == "BLOCKS" and not block and owner in idx.records)
                require(
                    owner not in idx.definitions and one(row, 2) == idx.records[owner]
                )
                idx.definitions[owner] = one(row, 70, 0)
                block = owner
            elif kind == "ENDBLK":
                require(block and owner == block)
                block = None
            elif kind in ("ATTRIB", "VERTEX", "SEQEND"):
                require(parent and owner == parent)
                children = g.attached[parent]
                require(kind != "SEQEND" or children)
                children.append(h)
                if kind == "SEQEND":
                    parent = None
            else:
                require(kind in KINDS and kind != "ATTRIB" and owner in g.records)
                if section == "BLOCKS":
                    require(block == owner and owner != idx.model)
                else:
                    require(one(g.records[owner], 340, "0") != "0")
                g.members[owner][h] = kind
                idx.kinds[h] = kind
                if owner == idx.model:
                    idx.model_items[h] = kind
                if kind == "INSERT":
                    idx.inserts[h] = (one(row, 2), exports._point(row))
                if kind in ("INSERT", "POLYLINE"):
                    flag = one(row, 66, 0)
                    require(flag in (0, 1) and (kind != "POLYLINE" or flag))
                    if flag:
                        parent = h
                        g.attached[h] = []
        elif section == "OBJECTS":
            require(
                kind
                not in KINDS | {"BLOCK", "ENDBLK", "BLOCK_RECORD", "VERTEX", "SEQEND"}
            )
            if kind == "DICTIONARY" and any(
                k == 3 and v.upper() == NAME for k, v in row
            ):
                g.dictionaries[ident(h)] = _dictionary(row)
            if kind == "LAYOUT":
                pos = [j for j, v in enumerate(row) if v == (100, "AcDbLayout")]
                require(len(pos) == 1)
                g.layouts[ident(h)] = ident(one(row[pos[0] + 1 :], 330))
        else:
            require(section == "CLASSES" and kind == "CLASS")
    require(ended and not parent)
    require(bool(g.auxiliary) == ("ACDSDATA" in sections))
    return g.finish()


def _decoded(g, doc):
    require(doc.modelspace().block_record_handle == g.idx.model)
    for h, reference in g.idx.reverse.items():
        insert = doc.entitydb[h]
        target = insert.block()
        require(insert.dxftype() == "INSERT" and insert.dxf.handle == h)
        require(insert.dxf.name == g.idx.records[reference])
        require(target is not None and target.block_record_handle == reference)
    normalized = 0
    for h, children in g.attached.items():
        parent = doc.entitydb[h]
        linked = parent.attribs if g.idx.kinds[h] == "INSERT" else parent.vertices
        require(len(linked) + 1 == len(children))
        for member, child in zip(linked, children[:-1], strict=True):
            require(member is doc.entitydb[child] and member.dxf.owner == h)
        seq = parent.seqend
        require(seq is doc.entitydb[children[-1]] and seq.dxftype() == "SEQEND")
        require(seq.dxf.owner in (h, parent.dxf.owner))
        normalized += int(seq.dxf.owner == parent.dxf.owner)
    g.normalized = normalized
    if g.auxiliary:
        data = doc.acdsdata
        require(
            list(data.section_info) == chains.HEADER
            and len(data.entities) == len(g.auxiliary)
        )
        require([list(v.tags) for v in data.entities[:5]] == g.auxiliary[:5])
        for item, row in zip(data.entities[5:], g.auxiliary[5:], strict=True):
            require(item.dxftype() == "ACDSRECORD" and item.flags == (90, 0))
            require([tuple(v) for part in item.sections for v in part] == row[2:])
    for record, table in g.tables.items():
        block = doc.blocks.get(g.idx.records[record])
        require(
            block is not None
            and block.block_record_handle == record
            and block.block_record.has_extension_dict
        )
        extension = block.block_record.extension_dict
        dictionary = extension.dictionary
        obj = extension[NAME]
        require(
            dictionary.dxf.handle == table.dictionary and dictionary.dxf.owner == record
        )
        require(
            dictionary is doc.entitydb[table.dictionary]
            and obj is doc.entitydb[table.handle]
        )
        require(obj.dxftype() == "SORTENTSTABLE" and obj.dxf.handle == table.handle)
        require(
            obj.dxf.owner == table.dictionary and obj.dxf.block_record_handle == record
        )
        require(tuple(block.get_redraw_order()) == table.pairs)
        members = g.members[record]
        require(tuple(e.dxf.handle for e in block) == tuple(members))
        for entity in block:
            h = entity.dxf.handle
            require(
                entity is doc.entitydb[h]
                and entity.dxf.owner == record
                and entity.dxftype() == members[h]
            )
        require(
            tuple(x.dxf.handle for x in block.entities_in_redraw_order())
            == g.orders[record]
        )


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
    require(
        bundle.read("dwg-read/job.scr").decode("ascii").splitlines()
        == [*exports.dwg._export(work), "_.QUIT", "_Y"]
    )
    raw = bundle.read("dwg-read/database.dxf", exports.LIMIT)
    require(raw.startswith(exports.BINARY) and raw.endswith(b"\0\0EOF\0"))
    text = bundle.read("dwg-read/native.txt")
    receipt = bundle.info("dwg-read/receipt.json")
    digest = exports.digest(raw)
    require(receipt["source"] == sha and receipt["dxf"] == digest)
    graph = _read(exports.truncation._rows(raw))
    survey = exports.dwg._survey(work)
    require(all(graph.idx.kinds.get(h) == kind for h, kind in survey.items()))
    require(
        all(
            survey.get(h) == kind
            for h, kind in graph.idx.model_items.items()
            if kind in exports.dwg.CORE
        )
    )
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
    _decoded(graph, doc)
    bundle.check()
    return sha, digest, graph


def _compare(left, right):
    common = left.tables.keys() & right.tables.keys()
    missing = len(left.tables.keys() ^ right.tables.keys())
    fields = sequences = order = members = targets = changed = 0
    for record in common:
        a, b = left.tables[record], right.tables[record]
        fields += int((a.handle, a.dictionary) != (b.handle, b.dictionary))
        sequences += int(a.pairs != b.pairs)
        order += int(left.orders[record] != right.orders[record])
        members += int(
            tuple(left.members[record].items()) != tuple(right.members[record].items())
        )
        x, y = dict(a.pairs), dict(b.pairs)
        changed += sum(x.get(k) != y.get(k) for k in x.keys() | y.keys())
        targets += sum(
            left.idx.reverse.get(h) != right.idx.reverse.get(h)
            or (
                h in left.idx.inserts
                and h in right.idx.inserts
                and left.idx.inserts[h][0] != right.idx.inserts[h][0]
            )
            for h in x.keys() & y.keys()
        )
    status = (
        "differences"
        if any((missing, fields, sequences, order, members, targets, changed))
        else "same_sort_scope"
    )
    return {
        "schema": "cader.native-sort-comparison.v1",
        "status": status,
        "left": left.counts(),
        "right": right.counts(),
        "unpaired_block_records": missing,
        "changed_table_or_dictionary": fields,
        "changed_pair_sequences": sequences,
        "changed_key_assignments": changed,
        "changed_physical_member_lists": members,
        "changed_loader_orders": order,
        "changed_reference_targets": targets,
        "thumbnail_payloads_equal": left.thumbnails == right.thumbnails,
        "review_only": True,
        "display_order_verified": False,
        "source_btr_state_verified": False,
        "independent_producer_verified": False,
        "complete_database": False,
        "geometry_verified": False,
        "lossless_verified": False,
        "engineering_verified": False,
        "signoff_verified": False,
        "write_authorized": False,
        "ok": False,
        "retry": False,
    }


def compare(first, second):
    require(first != second)
    a, b = exports.Inputs(first), exports.Inputs(second)
    sha, da, left = _native(a)
    require(exports.digest(b.read("source.dwg", exports.LIMIT)) == sha)
    source, db, right = _native(b)
    require(source == sha)
    result = _compare(left, right)
    result.update(source_bytes_equal=True, export_bytes_equal=da == db)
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
