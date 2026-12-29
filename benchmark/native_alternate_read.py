"""Read-only, offline comparison of two exports bound to the same DWG.

Usage: native_alternate_read.py engineering-UUID engineering-UUID|alternate-UUID

The first input is a completed native read or a previously verified AC1021
failure. A second engineering run must have a completed native read. An
alternate folder contains source.dwg, result.dxf and evidence.json with
exactly schema=cader.alternate-export.v1, source_sha256 and export_sha256.
These are local byte bindings only. Neither producer independence, absence
of repair, nor the source block target is established by an export.
"""

import hashlib
import io
import json
import logging
import math
import re
import sys
from collections import Counter
from dataclasses import dataclass, field

from cader_mcp import native_dwg as dwg
from cader_mcp import native_truncation as truncation
from cader_mcp.native_failure_summary import checked_digest
from cader_mcp.sheet_font_inventory import direct

if __package__:
    from . import native_reverse_refs as reverse
elif __name__ != "__main__" or sys.argv[1:] != ["--help"]:
    # Standalone help also works under -I with the script directory excluded.
    import native_reverse_refs as reverse

LIMIT = 16 << 20
HANDLE = re.compile("[1-9A-F][0-9A-F]{0,15}")
SECTIONS = ("HEADER", "CLASSES", "TABLES", "BLOCKS", "ENTITIES", "OBJECTS")
BINARY = b"AutoCAD Binary DXF\r\n\x1a\x00"


def require(value):
    if not value:
        raise ValueError("unverified export")


class Inputs:
    def __init__(self, name):
        require(
            reverse.RUN.fullmatch(name)
            or (
                name.startswith("alternate-")
                and reverse.RUN.fullmatch(
                    "engineering-" + name.removeprefix("alternate-")
                )
            )
        )
        self.folder = reverse.ROOT / name
        self.files = {}
        self.check()

    def check(self):
        for path in (reverse.ROOT.parent, reverse.ROOT, self.folder):
            require(direct(path) and path.is_dir())
        for path, (sha, limit) in self.files.items():
            self.local(path)
            require(checked_digest(path, limit) == sha)

    def local(self, path):
        for ancestor in path.parents:
            require(direct(ancestor) and ancestor.is_dir())
            if ancestor == self.folder:
                break
        require(path.lstat().st_nlink == 1)

    def read(self, name, limit=1 << 20):
        path = self.folder / name
        self.local(path)
        sha = checked_digest(path, limit)
        require(self.files.setdefault(path, (sha, limit)) == (sha, limit))
        with path.open("rb") as f:
            data = f.read(limit + 1)
        require(len(data) <= limit and digest(data) == sha)
        return data

    def info(self, name):
        def distinct(entries):
            require(len(entries) == len(dict(entries)))
            return dict(entries)

        return json.loads(self.read(name), object_pairs_hook=distinct)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def _ascii(data):
    # Limit parsing to decimal group records. No repair, codepage guessing,
    # external references, file path dereferencing or entity construction.
    stream = io.BytesIO(data)
    row = []
    while code := stream.readline(32):
        require(code.endswith(b"\n") and re.fullmatch(rb"[0-9]{1,4}", code.strip()))
        key = int(code)
        line = stream.readline(65538)
        require(line and (len(line) < 65538 or line.endswith(b"\n")))
        value = line.removesuffix(b"\n").removesuffix(b"\r").decode("utf8")
        require("\0" not in value and "\r" not in value)
        if key == 0 and row:
            yield row
            row = []
        require(len(row) < 65536)
        row.append((key, value))
    if row:
        yield row


def _one(row, key, default=None):
    values = [v for code, v in row if code == key]
    require(len(values) <= 1)
    return values[0] if values else default


def _id(v):
    require(isinstance(v, str) and HANDLE.fullmatch(v))
    return v


def _owner(row):
    # Owner precedes subclasses. Reactor pointers and HATCH boundary IDs
    # elsewhere in the same entity are not a containing block record.
    owners = []
    group = False
    for key, value in row:
        if key == 100:
            break
        if key == 102:
            require((group and value == "}") or (not group and value.startswith("{")))
            group = not group
        elif key == 330 and not group:
            owners.append(_id(value))
    require(not group and len(owners) <= 1)
    return owners[0] if owners else None


def _links(row):
    active = None
    seen = False
    for key, value in row:
        if key == 102:
            if value == "}":
                require(active)
                active = None
            else:
                require(active is None and value.startswith("{"))
                active = value
                if active == "{BLKREFS":
                    require(not seen)
                    seen = True
        elif key == 331 or active == "{BLKREFS":
            require(active == "{BLKREFS" and key == 331)
            yield _id(value)
    require(active is None)


def _point(row):
    pair = [_one(row, k) for k in (10, 20)]
    if None in pair:
        return None
    xyz = tuple(float(v) for v in [*pair, _one(row, 30, 0)])
    require(all(math.isfinite(v) for v in xyz))
    return xyz


@dataclass
class Index:
    model: str = ""
    records: dict = field(default_factory=dict)
    names: dict = field(default_factory=dict)
    definitions: dict = field(default_factory=dict)
    reverse: dict = field(default_factory=dict)
    kinds: dict = field(default_factory=dict)
    members: dict = field(default_factory=dict)
    inserts: dict = field(default_factory=dict)
    model_items: dict = field(default_factory=dict)
    ids: set = field(default_factory=set)

    def record(self, h, row):
        name = _one(row, 2)
        require(name and name.casefold() not in self.names)
        self.records[h] = name
        self.names[name.casefold()] = h
        if name.upper() == "*MODEL_SPACE":
            _id(_one(row, 340))
            self.model = h
        for target in _links(row):
            require(target not in self.reverse)
            self.reverse[target] = h

    def entity(self, h, row, block):
        kind = row[0][1]
        self.kinds[h] = kind
        owner = _owner(row)
        if block:
            self.members[block].append((kind, h))
        if (
            not block
            and owner == self.model
            and kind not in ("VERTEX", "ATTRIB", "SEQEND")
        ):
            self.model_items[h] = kind
        if kind == "INSERT":
            self.inserts[h] = (_one(row, 2), _point(row))


def _drawing_owner(row):
    # Keep DXF subclass and reactor framing. HATCH has additional boundary
    # handles whose counts are decimal text in an ASCII export.
    if row[0] == (0, "HATCH"):
        row = [(k, int(v) if k in (71, 91, 97) else v) for k, v in row]
    return _id(truncation._drawing_owner(row))


def _layout(row, owner, doc):
    # Reject explicit contradictions only. These tags cannot establish an
    # owner or identify which paper layout a member belongs to.
    if owner == doc.model:
        require(int(_one(row, 67, 0)) == 0)
        require(_one(row, 410, "Model").casefold() == "model")
    elif owner in doc.records:
        if re.fullmatch(r"\*PAPER_SPACE[0-9]*", doc.records[owner].upper()):
            require(int(_one(row, 67, 1)) == 1)
            require(_one(row, 410, "").casefold() != "model")
        else:
            require(int(_one(row, 67, 0)) == 0 and _one(row, 410) is None)


def _index(data):
    require(0 < len(data) <= LIMIT)
    if data.startswith(BINARY):
        require(data.endswith(b"\0\0EOF\0"))
        records = truncation._rows(data)
    else:
        records = _ascii(data)
    out = Index()
    order = []
    section = table = block = None
    sequence = None
    tables = set()
    ended = False
    for i, row in enumerate(records):
        require(i < 200000 and not ended and row[0][0] == 0)
        kind = row[0][1]
        if sequence:
            parent, child, nonempty, container = sequence
            require(kind in (child, "SEQEND"))
        if kind == "SECTION":
            require(not section and len(row) > 1 and row[1][0] == 2)
            section = row[1][1]
            order.append(section)
            require(tuple(order) == (*SECTIONS, "THUMBNAILIMAGE")[: len(order)])
            if section == "HEADER":
                versions = [
                    row[j + 1] for j, item in enumerate(row) if item == (9, "$ACADVER")
                ]
                require(len(versions) == 1 and versions[0][0] == 1)
                require(versions[0][1] in ("AC1021", "AC1024", "AC1027", "AC1032"))
            else:
                require(len(row) == 2 or section == "THUMBNAILIMAGE")
            continue
        if kind == "EOF":
            require(not section and len(row) == 1 and len(order) >= len(SECTIONS))
            ended = True
            continue
        require(section)
        if kind == "ENDSEC":
            require(not block and not table and len(row) == 1)
            section = None
            continue
        require(kind not in ("ACDSSCHEMA", "ACDSRECORD"))
        if kind == "DIMSTYLE":
            require(table == "DIMSTYLE" and _one(row, 5) is None)
            h = _id(_one(row, 105))
        else:
            require(_one(row, 105) is None)
            h = _one(row, 5)
        if h is not None:
            require(_id(h) not in out.ids)
            out.ids.add(h)
        if section == "TABLES":
            if kind == "TABLE":
                require(not table)
                table = _one(row, 2)
                require(table and table not in tables)
                tables.add(table)
            elif kind == "ENDTAB":
                require(table)
                table = None
            else:
                require(kind == table)
                if kind == "BLOCK_RECORD":
                    out.record(_id(h), row)
        elif section in ("BLOCKS", "ENTITIES"):
            require(
                h
                and out.model
                and kind not in ("TABLE", "ENDTAB", "CLASS", "BLOCK_RECORD")
            )
            owner = _drawing_owner(row)
            _layout(row, container if sequence else owner, out)
            if kind == "BLOCK":
                require(section == "BLOCKS" and not block)
                block = owner
                require(block in out.records and block not in out.definitions)
                name = out.records[block]
                require(_one(row, 2) == _one(row, 3, name) == name)
                out.definitions[block] = int(_one(row, 70, 0))
                out.members[block] = []
            elif kind == "ENDBLK":
                require(block and block == owner)
                block = None
            else:
                require(section == "ENTITIES" or block)
                if sequence:
                    require(owner == parent)
                    if kind == "SEQEND":
                        require(nonempty)
                        sequence = None
                    else:
                        sequence = (parent, child, True, container)
                else:
                    require(kind not in ("ATTRIB", "VERTEX", "SEQEND"))
                    require(not block or owner == block)
                    if kind == "INSERT":
                        attached = int(_one(row, 66, 0))
                        require(attached in (0, 1))
                        if attached:
                            sequence = (h, "ATTRIB", False, owner)
                    elif kind == "POLYLINE":
                        sequence = (h, "VERTEX", False, owner)
                out.entity(h, row, block)
        else:
            require(section in ("CLASSES", "OBJECTS"))
    require(
        ended
        and out.model in out.definitions
        and out.records.keys() == out.definitions.keys()
    )
    return out


@dataclass
class Baseline:
    source: str
    role: str
    model: dict
    records: dict
    links: dict
    points: dict
    audited: set
    survey: dict
    members: dict


def _failed(bundle, sha):
    # Replay both no-fix investigations, including the independent identity,
    # ordinal, survey, failed DXF prefix and audit proofs. No DXF recovery.
    raw = bundle.read("dwg-read/database.dxf")
    observations = bundle.read("dwg-read/identity-check/observations.txt")
    bundle.read("dwg-read/identity-check/verification.json")
    bundle.read("dwg-read/native.txt")
    study = reverse._study(bundle.folder.name)
    require(study["source"] == sha)
    records, members = {}, {}
    block = None
    for row in truncation._rows(raw):
        if row[0] == (0, "BLOCK_RECORD"):
            records[_id(_one(row, 5))] = _one(row, 2)
        if row[0] == (0, "BLOCK"):
            block = _owner(row)
            require(block in records and block not in members)
            members[block] = []
        elif row[0] == (0, "ENDBLK"):
            require(block and _owner(row) == block)
            block = None
        elif block:
            members[block].append((row[0][1], _id(_one(row, 5))))
    require(not block and records.keys() == members.keys())
    model = {}
    points = {}
    for row in observations.decode("ascii").splitlines():
        if row.startswith("S:"):
            _, key, kind = row.split(":")
            require(key not in model)
            model[key] = kind
        elif row.startswith("E:"):
            _, key, kind, data = row.split(":")
            if kind == "INSERT":
                point = tuple(map(float, data.split(",")))
                require(len(point) == 3 and all(map(math.isfinite, point)))
                points[key] = point
    require(study["references"].keys() == points.keys())
    return Baseline(
        sha,
        "failed_native_audits",
        model,
        records,
        study["references"],
        points,
        study["ids"],
        dwg._survey(bundle.folder / "dwg-read"),
        members,
    )


def _native(bundle, allow_failure):
    require(reverse.RUN.fullmatch(bundle.folder.name))
    src = bundle.read("source.dwg", LIMIT)
    sha = digest(src)
    require(
        len(src) >= 64
        and src[:6] in dwg.VERSIONS
        and digest(bundle.read("dwg-read/source.dwg", LIMIT)) == sha
    )
    reverse._same(bundle.info("claim.json"), {"source": sha, "autocad": True})
    work = bundle.folder / "dwg-read"
    if not (work / "receipt.json").exists():
        require(allow_failure)
        return _failed(bundle, sha)
    require(
        not (work / "truncation.json").exists()
        and not (bundle.folder / "failure.json").exists()
    )
    reverse._same(
        bundle.info("dwg-read/dispatch.json"),
        {"source": sha, "operation": "DXFOUT", "target": "database.dxf"},
    )
    script = bundle.read("dwg-read/job.scr").decode("ascii").splitlines()
    require(script == [*dwg._export(work), "_.QUIT", "_Y"])
    raw = bundle.read("dwg-read/database.dxf", LIMIT)
    require(raw.startswith(BINARY))
    text = bundle.read("dwg-read/native.txt")
    survey = dwg._survey(work)
    receipt = bundle.info("dwg-read/receipt.json")
    evidence = None
    if src[:6] == b"AC1032":
        # Only a complete native receipt can select this profile. No fallback
        # to the older six-section reader on any validation failure.
        if __package__:
            from . import native_alternate_acds as acds
        else:
            import native_alternate_acds as acds

        require(receipt["source"] == sha and receipt["dxf"] == digest(raw))
        if acds.has_acds(raw, receipt["dxf"]):
            evidence = acds.read(raw, receipt["dxf"])
    if evidence is not None:
        doc = evidence.index
        require(doc.model_items == survey)
    else:
        doc = _index(raw)
    # Re-evaluate the same native checks only on a completed native export,
    # never on independent files, failed exports or drawings with no receipt.
    native = dwg._database(work / "database.dxf")
    if evidence is not None:
        acds.attributes._decoded(evidence, native)
    measured = dwg._native_check(work, native)
    reverse._same(
        receipt,
        {
            "source": sha,
            "dxf": digest(raw),
            "survey": digest(text),
            "original_unchanged": True,
            "native_top_level": measured,
            "database": dwg._inventory(native),
        },
    )
    require(
        doc.model_items and all(doc.kinds.get(h) == kind for h, kind in survey.items())
    )
    if not allow_failure:
        return doc, "native_receipt_replay"
    links = {}
    points = {}
    for h, kind in doc.model_items.items():
        if kind == "INSERT":
            name, point = doc.inserts[h]
            require(name and point and h in survey)
            target = doc.names[name.casefold()]
            require(doc.reverse.get(h) == target)
            links[h] = target
            points[h] = point
    return Baseline(
        sha,
        "native_receipt_replay",
        doc.model_items,
        doc.records,
        links,
        points,
        set(),
        survey,
        doc.members,
    )


def _second(bundle, sha):
    if reverse.RUN.fullmatch(bundle.folder.name):
        doc, role = _native(bundle, False)
        require(bundle.files[bundle.folder / "source.dwg"][0] == sha)
        return doc, role
    require(bundle.folder.name.startswith("alternate-"))
    require(digest(bundle.read("source.dwg", LIMIT)) == sha)
    raw = bundle.read("result.dxf", LIMIT)
    reverse._same(
        bundle.info("evidence.json"),
        {
            "schema": "cader.alternate-export.v1",
            "source_sha256": sha,
            "export_sha256": digest(raw),
        },
    )
    return _index(raw), "supplied_hashes_only"


def _reference(h, baseline, other):
    if h not in other.ids:
        return "omitted"
    if other.kinds.get(h) != "INSERT":
        return "retyped_or_reused"
    if h not in other.model_items:
        return "outside_model_or_wrong_owner"
    name, point = other.inserts[h]
    if not name:
        return "no_name"
    if point is None:
        return "no_insertion_point"
    target = other.names.get(name.casefold())
    if not target:
        return "unregistered_name"
    if name.startswith("*") or other.definitions[target] & 13:
        return "special_or_external_record"
    if baseline.records.get(target) != name:
        return "new_or_renamed_record"
    if baseline.members.get(target) != other.members.get(target):
        return "changed_record_membership"
    if h in other.reverse and other.reverse[h] != target:
        return "conflicting_reverse_link"
    if h not in other.reverse:
        return "no_reverse_link"
    return "agreement_within_export_only"


def _compare(base, other, role):
    # A handle retained by an alternate producer can still contain a
    # substitute. Compare model location, type, record identity and point
    # independently. No reported match authorizes use of the geometry.
    expected = base.model.keys() | base.audited
    common = base.model.keys() & other.model_items.keys()
    changed = unknown = 0
    for h in common:
        before = base.model[h]
        if base.role == "failed_native_audits" and before == "OTHER":
            unknown += 1
        elif before != other.model_items[h]:
            changed += 1
    same_record = same_point = same_reverse = 0
    for h, ref in base.links.items():
        if other.model_items.get(h) != "INSERT":
            continue
        name, point = other.inserts[h]
        if name == base.records[ref] and other.names.get(name.casefold()) == ref:
            same_record += 1
            same_reverse += int(other.reverse.get(h) == ref)
        if point and all(
            abs(x - y) <= 1e-7 for x, y in zip(point, base.points[h], strict=True)
        ):
            same_point += 1
    outcomes = Counter(_reference(h, base, other) for h in base.audited)
    return {
        "schema": "cader.alternate-read-comparison.v1",
        "reference_basis": base.role,
        "comparison_basis": role,
        "source_bytes_equal": True,
        "native_survey_controls": len(base.survey),
        "survey_handle_type_matches": sum(
            other.kinds.get(h) == k for h, k in base.survey.items()
        ),
        "model_controls": len(base.model),
        "shared_control_handles": len(common),
        "missing_model_controls": len(base.model) - len(common),
        "different_model_types": changed,
        "unclassified_original_types": unknown,
        "extra_model_handles": len(other.model_items.keys() - expected),
        "insert_controls": len(base.links),
        "same_record_name_and_handle": same_record,
        "same_record_and_reverse_link": same_reverse,
        "same_record_member_sequences": sum(
            other.records.get(h) == name and base.members[h] == other.members.get(h)
            for h, name in base.records.items()
            if not name.startswith("*")
        ),
        "ordinary_record_controls": sum(
            not name.startswith("*") for name in base.records.values()
        ),
        "compatible_control_insert_points": same_point,
        "audited_unreadable": len(base.audited),
        "audited_export_observations": dict(sorted(outcomes.items())),
        "independent_producer_verified": False,
        "source_btr_state_verified": False,
        "repair_excluded": False,
        "lossless_verified": False,
        "geometry_verified": False,
        "complete_database": False,
        "engineering_verified": False,
        "review_only": True,
        "ok": False,
        "retry": False,
        "write_authorized": False,
        "signoff_verified": False,
        "plot_verified": False,
    }


def compare(primary, alternate):
    require(primary != alternate and reverse.RUN.fullmatch(primary))
    first = Inputs(primary)
    second = Inputs(alternate)
    base = _native(first, True)
    other, role = _second(second, base.source)
    report = _compare(base, other, role)
    first.check()
    second.check()
    return report


def main(argv):
    if argv == ["--help"]:
        print(
            "Usage: native_alternate_read.py engineering-UUID engineering-UUID|alternate-UUID\n"
            "Compare existing exports of one DWG offline, read-only.\n"
            "Registered AC1032 binary reads with ACDSDATA require the model-only,\n"
            "single-attribute profile and five schemas for one model layout thumbnail.\n"
            "No CAD dispatch, repair, write permission or proof of source block targets."
        )
        return 0
    disabled = logging.root.manager.disable
    try:
        logging.disable(logging.CRITICAL)
        require(len(argv) == 2)
        result = compare(*argv)
    except Exception:  # noqa: BLE001
        # DXF decoders may include identifiers and local paths in exceptions.
        print('{"status":"unverified"}')
        return 1
    finally:
        logging.disable(disabled)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
