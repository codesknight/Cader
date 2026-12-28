"""Offline evidence for an unnamed, unreferenced block in native binary exports.

Usage: native_unnamed_projection.py engineering-UUID engineering-UUID

An old receipt records the loading behavior at that time. Independently
measure the unprojected reader and today's in-memory membership projection.
No names, members or permissions are added to the stored drawing or receipt.
"""

import json
import logging
import math
import sys
from collections import Counter
from dataclasses import dataclass, field

if __package__:
    from . import native_sort_tables as sorts
else:
    import native_sort_tables as sorts

exports = sorts.exports
require = exports.require
one = exports._one
ident = exports._id
KINDS = (sorts.KINDS - {"ATTRIB", "POLYLINE"}) | {"DIMENSION", "HATCH"}
BLANK_KINDS = {"LINE", "ARC", "TEXT", "INSERT", "DIMENSION"}


@dataclass
class Physical:
    graph: sorts.Graph = field(default_factory=sorts.Graph)
    blank: str = ""
    body: dict = field(default_factory=dict)
    dimensions: dict = field(default_factory=dict)
    boundaries: list = field(default_factory=list)

    def record(self, row, h):
        idx = self.graph.idx
        name = one(row, 2)
        if name == "":
            # Identity comes solely from the physical record handle.
            # Never give a blank a searchable name, even a temporary one.
            require(not self.blank and one(row, 340) == "0" and one(row, 70) == 0)
            require(
                not list(exports._links(row)) and (102, "{ACAD_XDICTIONARY") not in row
            )
            self.blank = h
            idx.records[h] = ""
        else:
            require(name and name.strip())
            idx.record(h, row)
        self.graph.records[h] = row
        self.graph.members[h] = {}
        if (102, "{ACAD_XDICTIONARY") in row:
            d = sorts._extension(row)
            require(d not in self.graph.extensions)
            self.graph.extensions[d] = h

    def member(self, row, h, section, block):
        graph = self.graph
        kind = row[0][1]
        owner = exports._owner(row)
        require(kind in KINDS and owner in graph.records and not one(row, 66, 0))
        if section == "BLOCKS":
            require(block == owner and owner != graph.idx.model)
        else:
            require(one(graph.records[owner], 340, "0") != "0")
        if owner == self.blank:
            require(kind in BLANK_KINDS and len(self.body) < 10000)
            require(one(row, 330) == owner and not one(row, 67, 0))
            values = [(k, v) for k, v in row if 10 <= k <= 59]
            require(
                len(values) == len(dict(values))
                and all(math.isfinite(v) for _, v in values)
            )
            require(exports._point(row) is not None)
            if kind in ("TEXT", "ARC"):
                require(one(row, 40, 0) > 0)
            self.body[h] = row
        graph.members[owner][h] = kind
        graph.idx.kinds[h] = kind
        if owner == graph.idx.model:
            graph.idx.model_items[h] = kind
        if kind in ("INSERT", "DIMENSION"):
            name = one(row, 2)
            require(name and name.strip())
            if kind == "INSERT":
                graph.idx.inserts[h] = (name, exports._point(row))
            else:
                target = graph.idx.names.get(name.casefold())
                require(target and graph.idx.records[target] == name)
                self.dimensions[h] = target

    def finish(self):
        g = self.graph
        require(self.blank and self.body and len(self.boundaries) == 2)
        require(self.blank not in g.tables and self.blank not in g.idx.reverse.values())
        require(g.members[self.blank].keys() == self.body.keys())
        g.finish()
        for target in self.dimensions.values():
            require(
                g.idx.definitions[target] == 1
                and one(g.records[target], 340, "0") == "0"
            )
        return self


def _physical(rows):
    # Separate opt-in parser. The existing sort-table route still rejects
    # a blank name. Reuse its ownership, reverse-link and thumbnail checks.
    data = Physical()
    g = data.graph
    idx = g.idx
    section = table = block = None
    tables = set()
    sections = []
    ended = False
    for i, row in enumerate(rows):
        require(i < 200000 and not ended and row and row[0][0] == 0)
        kind = row[0][1]
        if kind == "SECTION":
            require(not section and len(row) >= 2 and row[1][0] == 2)
            section = row[1][1]
            sections.append(section)
            require(tuple(sections) == sorts.chains.SECTIONS[: len(sections)])
            if section == "HEADER":
                p = [j for j, v in enumerate(row) if v == (9, "$ACADVER")]
                require(len(p) == 1 and p[0] + 1 < len(row))
                require(row[p[0] + 1] in ((1, "AC1032"), (1, "AC1027")))
            elif section == "ACDSDATA":
                require(row == sorts.chains.HEADER)
            else:
                require(len(row) == 2)
            continue
        if kind == "EOF":
            require(
                not section
                and len(row) == 1
                and tuple(sections) in (exports.SECTIONS, sorts.chains.SECTIONS)
            )
            ended = True
            continue
        require(section)
        if kind == "ENDSEC":
            require(not table and not block and len(row) == 1)
            section = None
            continue
        if section == "ACDSDATA":
            require(len(g.auxiliary) < 5 + sorts.MAX_TABLES)
            g.auxiliary.append(row)
            continue
        require(
            kind
            not in (
                "ACDSSCHEMA",
                "ACDSRECORD",
                "ATTRIB",
                "VERTEX",
                "POLYLINE",
                "SEQEND",
            )
        )
        if kind in ("DICTIONARY", "LAYOUT", "SORTENTSTABLE"):
            require(section == "OBJECTS")
        if kind in KINDS | {"BLOCK", "ENDBLK"}:
            require(section in ("BLOCKS", "ENTITIES"))
        if kind == "SORTENTSTABLE":
            sort = sorts._table(row)
            require(sort.record not in g.tables and len(g.tables) < sorts.MAX_TABLES)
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
                    data.record(row, ident(h))
        elif section in ("BLOCKS", "ENTITIES"):
            require(h and idx.model)
            if kind == "BLOCK":
                owner = exports._owner(row)
                require(section == "BLOCKS" and not block and owner in idx.records)
                require(
                    owner not in idx.definitions and one(row, 2) == idx.records[owner]
                )
                idx.definitions[owner] = one(row, 70, 0)
                block = owner
                if block == data.blank:
                    require(one(row, 3) == "" and not one(row, 1) and one(row, 70) == 0)
                    require(one(row, 330) == block)
                    data.boundaries.append(row)
            elif kind == "ENDBLK":
                require(block and exports._owner(row) == block)
                if block == data.blank:
                    require(one(row, 330) == block)
                    data.boundaries.append(row)
                block = None
            else:
                data.member(row, h, section, block)
        elif section == "OBJECTS":
            if kind == "DICTIONARY" and any(
                k == 3 and v.upper() == sorts.NAME for k, v in row
            ):
                g.dictionaries[ident(h)] = sorts._dictionary(row)
            if kind == "LAYOUT":
                p = [j for j, v in enumerate(row) if v == (100, "AcDbLayout")]
                require(len(p) == 1)
                g.layouts[ident(h)] = ident(one(row[p[0] + 1 :], 330))
        else:
            require(section == "CLASSES" and kind == "CLASS")
    require(ended and bool(g.auxiliary) == ("ACDSDATA" in sections))
    return data.finish()


def _membership(data, doc, projected):
    """Compare every ordered handle before counting. No inferred names."""
    g = data.graph
    seen = set()
    for block in doc.blocks:
        owner = block.block_record_handle
        require(
            owner in g.records
            and owner not in seen
            and g.idx.records[owner] == block.name
        )
        seen.add(owner)
        expected = g.members[owner] if projected or owner != data.blank else {}
        require([entity.dxf.handle for entity in block] == list(expected))
        for entity in block:
            key = entity.dxf.handle
            require(entity is doc.entitydb[key] and entity.dxf.owner == owner)
            require(entity.dxftype() == expected[key])
        if projected and owner == data.blank:
            require(
                [block.block.dxf.handle, block.endblk.dxf.handle]
                == [one(r, 5) for r in data.boundaries]
            )
    require(seen == g.records.keys())
    # Even the old reader kept these physical entities in entitydb. It
    # omitted them only from the block layout's ordered member sequence.
    for h, row in data.body.items():
        entity = doc.entitydb[h]
        d = entity.dxf
        kind = row[0][1]
        require(entity.dxftype() == kind and d.handle == h and d.owner == data.blank)
        base = {
            "LINE": "start",
            "TEXT": "insert",
            "INSERT": "insert",
            "DIMENSION": "defpoint",
            "ARC": "center",
        }[kind]
        require(tuple(getattr(d, base)) == exports._point(row))
        if kind == "LINE":
            require(tuple(d.end) == tuple(one(row, k) for k in (11, 21, 31)))
        elif kind == "TEXT":
            require(d.text == one(row, 1) and d.height == one(row, 40))
        elif kind == "ARC":
            require(
                (d.radius, d.start_angle, d.end_angle)
                == tuple(one(row, k) for k in (40, 50, 51))
            )
        elif kind == "DIMENSION":
            require(d.geometry == g.idx.records[data.dimensions[h]])
        elif kind == "INSERT":
            require(d.name == g.idx.records[g.idx.reverse[h]])
    sorts._decoded(g, doc)


def _bare_inventory(doc):
    # A plain reader with an empty layout cannot call today's non-empty
    # block-index summary. Measure the historical fields independently.
    counts = Counter(item.dxftype() for block in doc.blocks for item in block)
    return {
        "layouts": len(doc.layouts),
        "block_records": len(doc.blocks),
        "layers": len(doc.layers),
        "styles": len(doc.styles),
        "types": dict(counts),
        "entities": sum(counts.values()),
        "labels": sum(counts[k] for k in exports.dwg.LABELS),
    }


def _reconcile(data, unprojected, projected, reported):
    """Both measurements must agree with the physical delta, independently
    of which of the two exact inventory shapes the old receipt contains."""
    same = exports.reverse._same
    members = Counter(data.graph.members[data.blank].values())
    require(members and set(members) <= BLANK_KINDS)
    original = Counter(
        kind
        for h, rows in data.graph.members.items()
        if h != data.blank
        for kind in rows.values()
    )
    same(unprojected["types"], dict(original))
    require(unprojected["entities"] == sum(original.values()))
    require(unprojected["labels"] == sum(original[k] for k in exports.dwg.LABELS))
    current = original + members
    expected = dict(
        unprojected,
        types=dict(current),
        entities=sum(current.values()),
        labels=sum(current[k] for k in exports.dwg.LABELS),
        block_index={
            "scope": "unnamed_definition",
            "members": sum(members.values()),
            "types": dict(members),
            "review_only": True,
            "write_authorized": False,
            "complete_database": False,
        },
    )
    same(projected, expected)
    if "block_index" in reported:
        same(reported, projected)
        return "projected"
    same(reported, unprojected)
    return "unprojected"


@dataclass
class Snapshot:
    physical: Physical
    basis: str
    historical: int
    bare: int
    projected: int
    surveyed: int

    def counts(self):
        data = self.physical
        g = data.graph
        return {
            "receipt_basis": self.basis,
            "recorded_entities": self.historical,
            "unprojected_entities": self.bare,
            "projected_entities": self.projected,
            "recorded_delta_to_projection": self.projected - self.historical,
            "surveyed_top_level": self.surveyed,
            "model_entities": len(g.idx.model_items),
            "unnamed_definition_members": len(data.body),
            "unnamed_member_types": dict(
                sorted(Counter(g.members[data.blank].values()).items())
            ),
            "all_insert_targets": len(g.idx.reverse),
            "dimension_targets": len(data.dimensions),
            "sort_tables": len(g.tables),
            "sort_entries": sum(len(t.pairs) for t in g.tables.values()),
            "thumbnail_records": len(g.thumbnails),
        }


def _native(bundle):
    import ezdxf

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
    data = _physical(exports.truncation._rows(raw))
    survey = exports.dwg._survey(work)
    require(all(data.graph.idx.kinds.get(h) == kind for h, kind in survey.items()))
    require(
        all(
            survey.get(h) == kind
            for h, kind in data.graph.idx.model_items.items()
            if kind in exports.dwg.CORE
        )
    )
    # Run the current trusted read path and its dependency guards before
    # asking the plain library to read the same immutable native snapshot.
    path = work / "database.dxf"
    current = exports.dwg._database(path)
    _membership(data, current, True)
    projected = exports.dwg._inventory(current)
    native = exports.dwg._native_check(work, current)
    bundle.check()
    original = ezdxf.readfile(path)
    _membership(data, original, False)
    bare = _bare_inventory(original)
    same(exports.dwg._native_check(work, original), native)
    recorded = receipt["database"]
    basis = _reconcile(data, bare, projected, recorded)
    same(
        receipt,
        {
            "source": sha,
            "dxf": digest,
            "survey": exports.digest(text),
            "original_unchanged": True,
            "native_top_level": native,
            "database": projected if basis == "projected" else bare,
        },
    )
    bundle.check()
    return (
        sha,
        digest,
        Snapshot(
            data,
            basis,
            recorded["entities"],
            bare["entities"],
            projected["entities"],
            len(survey),
        ),
    )


def _compare(left, right):
    a, b = left.physical, right.physical
    first, second = a.graph, b.graph
    order = sorts._compare(first, second)
    same_body = (
        a.blank == b.blank
        and first.records[a.blank] == second.records[b.blank]
        and a.boundaries == b.boundaries
        and list(a.body.items()) == list(b.body.items())
    )
    same_members = first.members.keys() == second.members.keys() and all(
        tuple(first.members[h].items()) == tuple(second.members[h].items())
        for h in first.members
    )
    same_targets = (
        first.idx.records == second.idx.records
        and first.idx.reverse == second.idx.reverse
        and a.dimensions == b.dimensions
    )
    same = (
        same_body
        and same_members
        and same_targets
        and order["status"] == "same_sort_scope"
        and order["thumbnail_payloads_equal"]
    )
    return {
        "schema": "cader.unnamed-projection.v1",
        "status": "same_projection_scope" if same else "differences",
        "left": left.counts(),
        "right": right.counts(),
        "matching_receipt_basis": left.basis == right.basis,
        "same_unnamed_member_fields": same_body,
        "same_ordered_memberships": same_members,
        "same_reference_targets": same_targets,
        "sort_scope": order["status"],
        "same_thumbnail_payloads": order["thumbnail_payloads_equal"],
        "receipt_replaced": False,
        "block_name_inferred": False,
        "review_only": True,
        "display_order_verified": False,
        "geometry_verified": False,
        "independent_producer_verified": False,
        "source_btr_state_verified": False,
        "lossless_verified": False,
        "complete_database": False,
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
