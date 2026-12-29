"""Locate a native DXFOUT interruption. Never decode a prefix as a drawing."""

import re
import struct

from .native_block_graph import HANDLE

_SECTIONS = ("HEADER", "CLASSES", "TABLES", "BLOCKS", "ENTITIES")
_TABLES = {"VPORT", "LTYPE", "LAYER", "STYLE", "VIEW", "UCS", "APPID", "DIMSTYLE", "BLOCK_RECORD"}
_END = b"\x64\x00AcDbBlockReference\x00"
_TAIL = (0, 5, 330, 100, 8, 100)
_GROUPS = {"{ACAD_REACTORS": 330, "{ACAD_XDICTIONARY": 360}


def _rows(data):
    from ezdxf.lldxf.tagger import binary_tags_loader

    row = []
    for code, value in binary_tags_loader(data):
        if code == 0 and row:
            yield row
            row = []
        if len(row) >= 65536:
            raise ValueError("unsupported record size")
        row.append((code, value))
    if row:
        yield row


def _owner_kind(row):
    # A layout link alone does not distinguish paper space from model space.
    name = row[2].upper()
    linked = row.get(340, "0") != "0"
    if linked and not HANDLE.fullmatch(row[340]):
        raise ValueError("invalid layout link")
    if name == "*MODEL_SPACE" and linked:
        return "model_space"
    if re.fullmatch(r"\*PAPER_SPACE[0-9]*", name) and linked:
        return "paper_space"
    if not linked and not name.startswith(("*MODEL_SPACE", "*PAPER_SPACE")):
        return "block_definition"
    raise ValueError("unknown layout binding")


def _valid_handle(value):
    return isinstance(value, str) and not value.startswith("0") and bool(HANDLE.fullmatch(value))


def _hatch_sources(tags, marker):
    """Recognize counted associative boundary references in the observed HATCH profile."""
    subclasses = [i for i in range(marker + 1, len(tags)) if tags[i][0] == 100]
    if len(subclasses) != 1 or tags[subclasses[0]] != (100, "AcDbHatch"):
        return False
    if any(c in (71, 75, 91, 92, 97, 330) for c, _ in tags[marker + 1 : subclasses[0]]):
        return False
    start = subclasses[0] + 1
    loops = [i for i in range(start, len(tags)) if tags[i][0] == 92]
    stops = [i for i in range(start, len(tags)) if tags[i][0] == 75]
    if not loops or len(stops) != 1 or loops[-1] >= stops[0]:
        return False
    if [p for p in tags[start:] if p[0] in (71, 91)] != [(71, 1), (91, len(loops))]:
        return False
    if tags[loops[0] - 1][0] != 91 or any(
        c in (97, 330) for c, _ in tags[start : loops[0]] + tags[stops[0] :]
    ):
        return False
    for a, b in zip(loops, loops[1:] + stops, strict=True):
        # Multiple 97s can include spline fit-point counts. Do not guess
        # which one starts a source list in an unsupported boundary shape.
        positions = [i for i in range(a + 1, b) if tags[i][0] == 97]
        if len(positions) != 1:
            return False
        i = positions[0]
        if tags[i][1] != b - i - 1 or any(c == 330 for c, _ in tags[a + 1 : i]):
            return False
        if not all(c == 330 and _valid_handle(v) for c, v in tags[i + 1 : b]):
            return False
    return any(c == 330 for c, _ in tags[start:])


def _drawing_owner(tags):
    """Read the single physical owner before AcDbEntity without flattening 330s."""
    if len(tags) < 3 or tags[1][0] != 5:
        return None
    hatch = tags[0] == (0, "HATCH")
    associated = hatch and any(c in (71, 97) and v != 0 for c, v in tags)
    marker = next((i for i, (c, _) in enumerate(tags) if c == 100), None)
    if marker is None:
        # Marker-free records can only carry one ungrouped owner.
        if associated or tags[2][0] != 330 or any(c in (102, 330) for c, _ in tags[3:]):
            return None
        owner = tags[2][1]
    else:
        if (
            marker < 3
            or tags[marker] != (100, "AcDbEntity")
            or tags[marker - 1][0] != 330
            or tags.count((100, "AcDbEntity")) != 1
        ):
            return None
        owner = tags[marker - 1][1]
        i, groups = 2, set()
        while i < marker - 1:
            c, name = tags[i]
            if c != 102 or name not in _GROUPS or name in groups:
                return None
            groups.add(name)
            j = i + 1
            while j < marker - 1 and tags[j][0] == _GROUPS[name]:
                if not _valid_handle(tags[j][1]):
                    return None
                j += 1
            if j == i + 1 or j >= marker - 1 or tags[j] != (102, "}"):
                return None
            if name == "{ACAD_XDICTIONARY" and j != i + 2:
                return None
            i = j + 1
        body = tags[marker + 1 :]
        if any(c == 102 for c, _ in body):
            return None
        if associated or any(c == 330 for c, _ in body):
            if not hatch or not _hatch_sources(tags, marker):
                return None
    return owner if _valid_handle(owner) else None


def _block_table(rows):
    """Bind a single block table. Only the full profile can supply a block focus."""
    head = rows[0]
    if len(head) == 2:
        # Retain the abbreviated, marker-free location profile. Its records
        # cannot establish physical table ownership for a block observation.
        records, layouts = {}, {}
        for tags in rows[1:]:
            codes = tuple(k for k, _ in tags)
            if codes not in ((0, 5, 2), (0, 5, 2, 340)):
                if (
                    codes[:4] != (0, 5, 2, 102)
                    or tags[3][1] != "{BLKREFS"
                    or len(tags) < 6
                    or tags[-1] != (102, "}")
                    or not all(c == 331 and _valid_handle(h) for c, h in tags[4:-1])
                ):
                    return
            row = dict(tags)
            scope = _owner_kind(row)
            records[row[5]] = (row[2], scope)
            if scope != "block_definition":
                if row[340] in layouts:
                    return
                layouts[row[340]] = row[5]
        links = None
    else:
        # The observed native count omits the two initial space records.
        from .native_dimstyle import _records

        if (
            len(head) != 6
            or head[2][0] != 5
            or head[3:] != [(330, "0"), (100, "AcDbSymbolTable"), (70, len(rows) - 3)]
        ):
            return
        records, layouts, links = _records({"BLOCK_RECORD": rows})
    owners, names = {}, set()
    for key, (name, scope) in records.items():
        if not name.strip() or name != name.strip() or name.casefold() in names:
            return
        names.add(name.casefold())
        owners[key] = (scope, name)
    if not all(_valid_handle(h) for h in layouts):
        return
    return owners, layouts.keys(), links


def _boundary(tags, name, full):
    """Check the two name fields and the role of each block boundary."""
    begin = tags[0][1] == "BLOCK"
    classes = [v for k, v in tags if k == 100]
    if full or classes:
        expected = "AcDbBlockBegin" if begin else "AcDbBlockEnd"
        if classes != ["AcDbEntity", expected]:
            return False
        start = tags.index((100, expected)) + 1
        if begin and tags[start : start + 1] != [(2, name)]:
            return False
    fields = [p for p in tags if p[0] in (2, 3)]
    if not begin:
        return not fields
    return fields == [(2, name), (3, name)] or (not classes and fields == [(2, name)])


def _complete_reference(tags, owners, definitions, links):
    # An INSERT owns its attributes, but its own 330 names its container.
    # Verify the explicit forward name before considering a reverse entry.
    names = [v for c, v in tags if c == 2]
    if len(names) != 1 or names[0] not in definitions:
        return False
    if any(sum(c == code for c, _ in tags) != 1 for code in (10, 20)):
        return False
    if links is None:
        return True
    if [v for c, v in tags if c == 100] != ["AcDbEntity", "AcDbBlockReference"]:
        return False
    start = tags.index((100, "AcDbBlockReference")) + 1
    if [c for c, _ in tags[start:] if c in (2, 10, 20)] != [2, 10, 20]:
        return False
    target = links.get(tags[1][1])
    return owners.get(target) == ("block_definition", names[0])


def _locate(records, survey, core, capture=None):
    section = table = block = tail = None
    parent = child = None
    child_count = 0
    sections = 0
    owners, seen, layers, begun = {}, set(), set(), set()
    tables, block_rows = set(), []
    layouts, definitions = set(), set()
    block_id = links = None
    block_tags = matched_links = 0
    layout_core = {}
    model_prefix = []
    for pending in records:
        # Keep the final record separate. It is not a readable reference.
        tags, tail = tail, pending
        if tags is None:
            continue
        if tags[0][0] != 0:
            return
        kind = tags[0][1]
        if kind == "SECTION":
            if (
                section
                or sections >= len(_SECTIONS)
                or len(tags) < 2
                or tags[1] != (2, _SECTIONS[sections])
                or (sections and len(tags) != 2)
            ):
                return
            section = _SECTIONS[sections]
            sections += 1
            continue
        if not section or kind == "EOF":
            return
        if kind == "ENDSEC":
            if block or table or parent or len(tags) != 1:
                return
            section = None
            continue
        # DIMSTYLE identifies the record with 105. A group 5 there is not an ID.
        identity = 105 if kind == "DIMSTYLE" else 5
        row = dict(tags)
        if identity in row:
            key = row[identity]
            if not _valid_handle(key) or key in seen or sum(k == identity for k, _ in tags) != 1:
                return
            seen.add(key)
        elif kind == "DIMSTYLE":
            return
        if section == "TABLES":
            if kind == "TABLE":
                name = row.get(2)
                if table or name not in _TABLES or name in tables:
                    return
                if tags[1] != (2, name) or sum(k == 2 for k, _ in tags) != 1:
                    return
                table = name
                tables.add(name)
                if name == "BLOCK_RECORD":
                    block_rows.append(tags)
            elif kind == "ENDTAB":
                if not table or len(tags) != 1:
                    return
                if table == "BLOCK_RECORD":
                    try:
                        result = _block_table(block_rows)
                    except (KeyError, IndexError, TypeError, ValueError):
                        return
                    if not result:
                        return
                    owners, layouts, links = result
                    definitions = {
                        name for scope, name in owners.values() if scope == "block_definition"
                    }
                    block_rows.clear()
                table = None
            elif kind != table:
                return
            elif kind == "BLOCK_RECORD":
                block_tags += len(tags)
                if block_tags > 500000 or 5 not in row:
                    return
                block_rows.append(tags)
            elif kind == "LAYER" and row[2]:
                layers.add(row[2])
            continue
        if section not in ("BLOCKS", "ENTITIES"):
            if section != "CLASSES" or kind != "CLASS":
                return
            continue
        if (
            kind in ("TABLE", "ENDTAB", "CLASS")
            or kind in _TABLES
            or not _valid_handle(row.get(5))
            or 330 not in row
        ):
            return
        owner = _drawing_owner(tags)
        flags = [v for c, v in tags if c == 66]
        if flags and (kind not in ("INSERT", "POLYLINE") or flags not in ([0], [1])):
            return
        if parent:
            # Only adjacent subentities with the actual parent as owner
            # belong to this sequence. Never publish them as layout roots.
            if owner != parent or kind not in (child, "SEQEND"):
                return
            if kind == "SEQEND":
                if not child_count:
                    return
                parent = child = None
            else:
                child_count += 1
            continue
        if kind in ("ATTRIB", "VERTEX", "SEQEND") or owner not in owners:
            return
        if kind == "BLOCK":
            if section != "BLOCKS" or block or owner in begun:
                return
            if not _boundary(tags, owners[owner][1], links is not None):
                return
            block = owner
            block_id = row[5]
            begun.add(block)
            continue
        if kind == "ENDBLK":
            if not block or owner != block or not _boundary(tags, None, links is not None):
                return
            block = block_id = None
            continue
        scope = owners[owner][0]
        if section == "BLOCKS" and owner != block:
            return
        if section == "ENTITIES" and scope == "block_definition":
            return
        if kind == "INSERT":
            if not _complete_reference(tags, owners, definitions, links):
                return
            matched_links += 1
        if kind == "POLYLINE" or flags == [1]:
            if flags == [0]:
                return
            parent = row[5]
            child = "VERTEX" if kind == "POLYLINE" else "ATTRIB"
            child_count = 0
        if kind in core and scope != "block_definition":
            layout_core[row[5]] = kind
        if capture is not None and section == "ENTITIES" and scope == "model_space":
            model_prefix.append((row[5], kind if kind in core else "OTHER"))
    if section not in ("BLOCKS", "ENTITIES") or not tail or parent:
        return
    # Match only the observed native format. In particular, group 66, extra
    # subclass markers, or any token after the marker change the diagnosis.
    codes = tuple(code for code, _ in tail)
    if codes not in (_TAIL, (*_TAIL[:-1], 6, 100), (*_TAIL[:-1], 62, 100)):
        return
    final = dict(tail)
    if (
        final[0] != "INSERT"
        or tail[3][1] != "AcDbEntity"
        or tail[-1][1] != "AcDbBlockReference"
        or not _valid_handle(final[5])
        or not _valid_handle(final[330])
        or final[5] in seen
        or final[5] in layouts
        or not layouts.isdisjoint(seen)
        or not layouts.isdisjoint(survey)
        or final[8] not in layers
        or final[330] not in begun
        or sum(scope == "model_space" for scope, _ in owners.values()) != 1
    ):
        return
    if links is not None and (
        final[5] in links
        or not layouts.isdisjoint(links)
        or any(survey[h] != "INSERT" for h in links if h in survey)
        or sum(h in seen for h in links) != matched_links
    ):
        return
    scope = owners[final[330]][0]
    if section == "BLOCKS":
        if final[330] != block or scope != "block_definition":
            return
    elif scope == "block_definition" or begun != owners.keys():
        return
    # A survey is over all layouts. No ordering or model-only inference is valid.
    shared = seen.intersection(survey)
    if (
        shared != layout_core.keys()
        or any(survey[h] != layout_core[h] for h in shared)
        or (final[5] in survey and (section != "ENTITIES" or survey[final[5]] != "INSERT"))
    ):
        return
    if capture is not None and section == "ENTITIES" and scope == "model_space":
        # Keep the handle and prefix local to this invocation, never in the summary.
        capture.update(insert=final[5], prefix=model_prefix)
    elif capture is not None and section == "BLOCKS" and links is not None:
        capture.update(
            records={h: kind != "block_definition" for h, (kind, _) in owners.items()},
            owner=block,
            block=block_id,
            insert=final[5],
        )
    return dict(
        section=section,
        owner_kind=scope,
        entity="INSERT",
        last_subclass="AcDbBlockReference",
        missing_export_fields=["block_name", "insertion_point"],
        source_field_loss_verified=False,
        visibility_verified=False,
        survey_scope="all_layouts_core_types",
        survey_core=len(survey),
        matched_before_break=len(shared),
        interrupted_in_survey=final[5] in survey,
        survey_absent_from_prefix=len(survey) - len(shared) - int(final[5] in survey),
    )


def diagnose(path, survey, core, capture=None):
    from ezdxf.lldxf.const import DXFError

    if path.stat().st_size > 64 << 20:
        return None
    data = path.read_bytes()
    if not data.endswith(_END):
        return None
    try:
        return _locate(_rows(data), survey, core, capture)
    except (DXFError, ValueError, IndexError, KeyError, TypeError, struct.error):
        return None
