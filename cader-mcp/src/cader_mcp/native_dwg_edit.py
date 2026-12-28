"""Bound, handle-scoped AutoCAD changes on a new binary DWG working copy."""

import json
import math
import re
from dataclasses import replace

from . import native_dwg as dwg
from . import native_revision
from .native_block_index import require_writable
from .native_dxf import _fingerprint


def _number(value):
    # AutoLISP atof can miss the target by one ulp. Send two exact integer
    # limbs and a binary exponent instead. No command or eval parses the data.
    if not math.isfinite(value) or abs(value) > 1e14:
        raise ValueError("invalid native coordinate")
    num, den = float(value).as_integer_ratio()
    hi, lo = divmod(num, 1 << 26)
    return f"{hi}\n{lo}\n{1 - den.bit_length()}"


def _commands(doc, ops):
    """Emit only typed values from the independently round-tripped DXF model."""
    selected, handles = native_revision.targets_for(doc, ops)
    result = []
    for cmd in ops:
        entity, _ = selected[cmd["handle"]]
        kind = entity.dxftype()
        values = entity.dxf
        if "text" in cmd:
            if (
                kind not in dwg.LABELS
                or values.text != cmd["text"]
                or any(
                    not s.isprintable()
                    or not s.strip()
                    or (kind == "MTEXT" and len(s.encode()) >= 250)
                    for s in (cmd["expected"], values.text)
                )
            ):
                raise ValueError("unsupported native text replacement")
            result.append((entity, ["text", cmd["expected"], values.text]))
        elif "endpoint" in cmd:
            end = "start" not in cmd["endpoint"]
            if kind == "LINE":
                point = values.end if end else values.start
                result.append((entity, ["last" if end else "point", *map(_number, point)]))
            elif kind == "LWPOLYLINE":
                point = entity[-1 if end else 0][:2]
                result.append((entity, ["tail" if end else "head", *map(_number, point)]))
            else:
                raise ValueError("unexpected native endpoint")
        elif kind == "LWPOLYLINE":
            data = ["polyline", str(len(entity)), _number(values.elevation)]
            for xy in entity.get_points("xy"):
                data.extend(map(_number, xy))
            result.append((entity, data))
        elif kind == "LINE":
            result.append(
                (entity, ["line", *map(_number, values.start), *map(_number, values.end)])
            )
        else:
            for e in [entity, *getattr(entity, "attribs", [])]:
                d = e.dxf
                name = {
                    "POINT": "location",
                    "ARC": "center",
                    "CIRCLE": "center",
                    "ELLIPSE": "center",
                }.get(e.dxftype(), "insert")
                at = list(map(_number, getattr(d, name)))
                if e.dxftype() in ("TEXT", "ATTRIB", "ATTDEF") and (d.halign or d.valign):
                    result.append((e, ["line", *at, *map(_number, d.align_point)]))
                else:
                    result.append((e, ["point", *at]))
    if {e.dxf.handle for e, _ in result} != handles or len(result) != len(handles):
        raise ValueError("native command scope changed")
    lines = []
    for e, data in result:
        if not re.fullmatch("[0-9A-F]{1,16}", e.dxf.handle):
            raise ValueError("invalid native handle")
        lines.extend([e.dxf.handle, e.dxftype(), *data])
    return len(result), "\n".join(lines) + "\n"


def _script(work, count, *, legacy_endpoints=False):
    # All handles, numeric payloads and strings are data. No input value
    # becomes executable AutoLISP. Only an already staged source can be saved.
    path = (work / "source.dwg").as_posix().replace("/", "\\\\")
    version = "_2000" if legacy_endpoints else "_2018"
    return [
        '(setq ok (= (strcase (strcat (getvar "DWGPREFIX") (getvar "DWGNAME"))) '
        f'(strcase "{path}")))',
        f'(setq f (open "{(work / "edits.dat").as_posix()}" "r" "utf8"))',
        "(defun val326 (/ hi lo e) (setq hi (atoi (read-line f)) lo (atoi (read-line f)) "
        "e (atoi (read-line f))) (* (+ (* 67108864.0 hi) lo) (expt 2.0 e)))",
        "(defun pt326 () (list (val326) (val326) (val326)))",
        "(defun put326 (k v d / a) (if (setq a (assoc k d)) (subst (cons k v) a d)))",
        "(defun poly326 (d / n z) (setq n (atoi (read-line f)) z (val326)) "
        "(if (= n (cdr (assoc 90 d))) (mapcar (function (lambda (p) "
        "(cond ((= (car p) 10) (list 10 (val326) (val326))) "
        "((= (car p) 38) (cons 38 z)) (T p)))) d)))",
        "(defun end326 (d / seen) (mapcar (function (lambda (p) "
        "(if (and (not seen) (= (car p) 10)) (progn (setq seen T) "
        "(list 10 (val326) (val326))) p))) d))",
        "(defun edit326 (/ h k mode e d v) "
        "(setq h (read-line f) k (read-line f) mode (read-line f)) "
        "(and (setq e (handent h)) (setq d (entget e)) (= (cdr (assoc 0 d)) k) "
        "(= (cdr (assoc 5 d)) h) "
        '(setq v (cond ((= mode "text") (if (and (= (cdr (assoc 1 d)) (read-line f)) '
        '(not (and (= k "MTEXT") (assoc 3 d)))) (put326 1 (read-line f) d))) '
        '((= mode "polyline") (poly326 d)) '
        '((= mode "point") (put326 10 (pt326) d)) '
        '((= mode "last") (put326 11 (pt326) d)) '
        '((= mode "head") (end326 d)) '
        '((= mode "tail") (reverse (end326 (reverse d)))) '
        '((= mode "line") (setq d (put326 10 (pt326) d)) (put326 11 (pt326) d)))) '
        "(entmod v) (entupd e)))",
        f"(repeat {count} (if ok (setq ok (edit326))))",
        "(setq ok (and ok (not (read-line f)))) (close f)",
        f'(if ok (command "_.SAVEAS" "{version}" "{(work / "result.dwg").as_posix()}"))',
        f'(setq log326 (open "{(work / "created.txt").as_posix()}" "w"))',
        '(if ok (write-line (getvar "DWGNAME") log326)) (close log326)',
    ]


def _implicit_layer(path):
    from .native_legacy import _records

    with path.open("rb") as stream:
        if stream.peek(22).startswith(b"AutoCAD Binary DXF"):
            from ezdxf.lldxf.tagger import binary_tags_loader

            layer = False
            for tag in binary_tags_loader(stream.read()):
                if tag.code == 0:
                    if tag.value == "BLOCK":
                        break
                    layer = tag.value == "LAYER"
                elif layer and tag.code == 2 and tag.value.casefold() == "defpoints":
                    return False
            return True
        for record in _records(stream):
            kind = record[0][-1].strip()
            if kind == b"BLOCK":
                break
            if kind == b"LAYER" and any(
                c == 2 and v.strip().lower() == b"defpoints" for c, _, v in record
            ):
                return False
    return True


def _seal(doc, handles, synthetic=False):
    # Justified text has a derived first insertion point. Keep the exact
    # second point and mode. FIT and ALIGNED use both endpoints.
    for e in dwg._rows(doc):
        if (
            e.dxf.handle in handles
            and e.dxftype() in ("TEXT", "ATTRIB", "ATTDEF")
            and e.get_placement()[0].name
            not in (
                "LEFT",
                "FIT",
                "ALIGNED",
            )
        ):
            e.dxf.insert = e.dxf.align_point
    return (
        _fingerprint(doc, synthetic_defpoints=synthetic),
        _fingerprint(doc, handles, synthetic_defpoints=synthetic),
    )


def _verified_font_export(expected, actual, restoring):
    """Limit any comparison adjustment to a verified AutoCAD STYLE re-export."""
    stats = dwg._verify(expected, actual)
    changes = {}
    for style in expected.styles:
        name = style.dxf.name
        saved = actual.styles.get(name).dxf.font
        original = style.dxf.font
        if original == saved:
            continue
        # Never rebase an existing rollback target, introduce a new file,
        # change a path, or equate different named files. _verify also checks
        # family, bold and italic for an omitted TrueType filename.
        if (
            restoring
            or not original
            or any(c in original for c in ":/\\")
            or (
                saved
                and (
                    not original.isascii()
                    or not saved.isascii()
                    or original.lower() != saved.lower()
                )
            )
        ):
            raise ValueError("changed native font export")
        changes[name] = saved
    return stats, changes


def save_revision(original, material, expected, audit, plan):
    """Check the expected model and inverse before any native write, then reopen."""
    folder = expected.parent
    source, work, staged, sha = dwg._stage(original, folder, ".dwg", editing=True)
    snapshot = json.loads((material.parent / "receipt.json").read_bytes())
    inv = folder / "rollback.json"
    if (
        sha != plan["sha256"]
        or sha != snapshot["source"]
        or dwg.digest(material) != snapshot["dxf"]
        or dwg.digest(expected) != audit["sha256"]
        or dwg.digest(inv) != audit["revision"]["rollback"]["sha256"]
    ):
        raise ValueError("unbound native edit")
    old = dwg._database(material)
    doc = dwg._database(expected)
    require_writable(old)
    require_writable(doc)
    ops = plan["edits"]
    count, data = _commands(doc, ops)
    with staged.open("rb") as stream:
        # Upgrading old text styles during endpoint-only SAVEAS can move
        # unrelated glyphs on paper even when DXF coordinates are unchanged.
        legacy_endpoints = (
            bool(ops) and stream.read(6) == b"AC1015" and all("endpoint" in op for op in ops)
        )
    _, handles = native_revision.targets_for(old, ops)
    synthetic = _implicit_layer(material)
    before, untouched = _seal(old, handles, synthetic)
    del old
    after, others = _seal(doc, handles, synthetic)
    if others != untouched or (plan.get("restore") and plan["restore"] != after[1]):
        raise ValueError("native scope or restore mismatch")
    undo = json.loads(inv.read_bytes())
    rev = native_revision.Revision(handles, before, untouched, undo["edits"], plan.get("restore"))
    rollback = work / "rollback.json"
    rev.check_plan(rollback)
    target = work / "result.dwg"
    with (work / "edits.dat").open("x", encoding="utf8", newline="\n") as f:
        f.write(data)
    console = dwg.console_path()
    dwg._record(
        work / "dispatch.json",
        dict(
            source=sha,
            target=target.name,
            operation="DIRECT_EDIT",
            expected=audit["sha256"],
            edits=dwg.digest(work / "edits.dat"),
            scope=count,
        ),
    )
    if target.exists() or target.is_symlink():
        raise FileExistsError("native destination exists")
    dwg._unchanged(source, staged, sha)
    dwg._command(console, work, staged, _script(work, count, legacy_endpoints=legacy_endpoints))
    dwg._check(target, ".dwg")
    if legacy_endpoints:
        with target.open("rb") as stream:
            if stream.read(6) != b"AC1015":
                raise ValueError("legacy endpoint edit changed DWG version")
    if (work / "created.txt").read_text().strip().lower() != target.name:
        raise ValueError("native edit unconfirmed")
    saved = dwg.digest(target)
    reopened = dwg.extract(target, work)
    actual = dwg._database(reopened)
    stats, changes = _verified_font_export(doc, actual, rev.restore)
    if changes:
        # Recompute both sides with exactly the exported filenames. Do not
        # modify either on-disk snapshot or mask any other table attributes.
        old = dwg._database(material)
        for name, font in changes.items():
            old.styles.get(name).dxf.font = font
            doc.styles.get(name).dxf.font = font
        before, untouched = _seal(old, handles, synthetic)
        after, others = _seal(doc, handles, synthetic)
        if others != untouched:
            raise ValueError("native font comparison changed scope")
        rev = replace(rev, before=before, untouched=untouched)
        del old
    if synthetic != _implicit_layer(reopened) or _seal(actual, handles, synthetic) != (
        after,
        untouched,
    ):
        raise ValueError("reopened native edit mismatch")
    candidate = dwg._database(reopened)
    targets, keys = native_revision.targets_for(candidate, rev.inverse)
    native_revision.apply(targets, rev.inverse)
    if keys != handles or _seal(candidate, keys, synthetic) != (before, untouched):
        raise ValueError("native reverse plan failed")
    dwg._unchanged(source, staged, sha)
    if dwg.digest(target) != saved or dwg.digest(expected) != audit["sha256"]:
        raise ValueError("changed native candidate")
    result = dict(
        sha256=saved,
        revision=dict(
            before=before[1],
            after=after[1],
            scoped_entities=len(handles),
            unchanged_entities=untouched[0],
            unchanged_sha256=untouched[1],
            synthetic_defpoints=synthetic,
            reexported_font_names=len(changes),
            inverse_checked=True,
            rollback_verified=bool(rev.restore),
        ),
    )
    rev.publish(rollback, result)
    audit["dwg_revision"] = result["revision"]
    dwg._record(
        work / "receipt.json",
        dict(
            source=sha,
            dwg=saved,
            dxf=dwg.digest(reopened),
            reopened=True,
            original_unchanged=True,
            revision=result["revision"],
            **stats,
        ),
    )
    return target
