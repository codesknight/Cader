"""Locate a native DXFOUT interruption. Never decode a prefix as a drawing."""

import re
import struct

from .native_block_graph import HANDLE

_SECTIONS = ("HEADER", "CLASSES", "TABLES", "BLOCKS", "ENTITIES")
_TABLES = {"VPORT", "LTYPE", "LAYER", "STYLE", "VIEW", "UCS", "APPID", "DIMSTYLE", "BLOCK_RECORD"}
_END = b"\x64\x00AcDbBlockReference\x00"
_TAIL = (0, 5, 330, 100, 8, 100)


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


def _locate(records, survey, core, capture=None):
    section = table = block = tail = None
    sections = 0
    owners, seen, layers, begun = {}, set(), set(), set()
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
            if block or table or len(tags) != 1:
                return
            section = None
            continue
        # A duplicate ID must not disappear when projecting tags to a mapping.
        # Other codes can legitimately repeat (e.g. 330 in reactor data).
        if sum(code == 5 for code, _ in tags) > 1:
            return
        row = dict(tags)
        if 5 in row:
            if not HANDLE.fullmatch(row[5]) or row[5] in seen:
                return
            seen.add(row[5])
        if section == "TABLES":
            if kind == "TABLE":
                if table or row.get(2) not in _TABLES:
                    return
                table = row[2]
            elif kind == "ENDTAB":
                if not table or len(tags) != 1:
                    return
                table = None
            elif kind != table:
                return
            elif kind == "BLOCK_RECORD":
                if not row[2] or any(sum(code == k for code, _ in tags) > 1 for k in (2, 340)):
                    return
                owners[row[5]] = (_owner_kind(row), row[2])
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
            or 5 not in row
            or 330 not in row
        ):
            return
        if kind == "BLOCK":
            if section != "BLOCKS" or block or row[330] in begun or owners[row[330]][1] != row[2]:
                return
            block = row[330]
            begun.add(block)
        elif kind == "ENDBLK":
            if not block or row[330] != block:
                return
            block = None
        elif section == "BLOCKS" and not block:
            return
        elif kind == "INSERT" and not (row.get(2) and {10, 20}.issubset(row)):
            return
        elif kind in core and row.get(330) in owners:
            if block and row[330] != block:
                return
            if owners[row[330]][0] == "block_definition":
                if not block:
                    return
            else:
                layout_core[row[5]] = kind
        if (
            capture is not None
            and section == "ENTITIES"
            and row[330] in owners
            and owners[row[330]][0] == "model_space"
            and kind not in ("ATTRIB", "VERTEX", "SEQEND")
        ):
            model_prefix.append((row[5], kind if kind in core else "OTHER"))
    if section not in ("BLOCKS", "ENTITIES") or not tail:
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
        or not HANDLE.fullmatch(final[5])
        or final[5] in seen
        or final[8] not in layers
        or final[330] not in begun
        or sum(scope == "model_space" for scope, _ in owners.values()) != 1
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
