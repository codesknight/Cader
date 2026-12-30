"""Core Console bridge for private, one-shot native DWG snapshots and new DWG copies.

No document supplied by the caller is ever opened for writing. DXFOUT exports the
database, including paper space and unreferenced blocks, without exploding it.
"""

import hashlib
import json
import math
import os
import re
import subprocess
from collections import Counter
from contextlib import suppress
from pathlib import Path

from . import native_failure_summary
from .dwg_fonts import console_path
from .sheet_font_inventory import direct

VERSIONS = {b"AC1014", b"AC1015", b"AC1018", b"AC1021", b"AC1024", b"AC1027", b"AC1032"}
LABELS = {"TEXT", "ATTRIB", "ATTDEF", "MTEXT"}
CORE = LABELS | {"INSERT", "LINE", "CIRCLE", "ARC", "LWPOLYLINE", "POINT", "ELLIPSE", "SPLINE"}
POINTS = ("insert", "align_point", "start", "end", "center", "location", "major_axis", "extrusion")
VALUES = (
    "height",
    "char_height",
    "width",
    "text_direction",
    "text_generation_flag",
    "ratio",
    "start_param",
    "end_param",
    "bulge",
    "start_width",
    "end_width",
    "radius",
    "start_angle",
    "end_angle",
    "rotation",
    "xscale",
    "yscale",
    "zscale",
    "oblique",
    "halign",
    "valign",
    "attachment_point",
    "row_count",
    "column_count",
    "row_spacing",
    "column_spacing",
    "const_width",
)
REMOTE = {"IMAGEDEF", "DWFDEFINITION", "DGNDEFINITION", "PDFDEFINITION", "POINTCLOUDDEF"}
REMOTE_PATH = re.compile(r"^(?:[/\\]{2}|[A-Za-z][A-Za-z0-9+.-]*://)")


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _local(path):
    if (
        not isinstance(path, Path)
        or ".." in path.parts
        or str(path).startswith(("\\\\", "//"))
        or ":" in str(path)[len(path.drive) :]
    ):
        raise ValueError("direct local file required")
    absolute = path.absolute()
    if os.name == "nt":
        from ctypes import windll

        if windll.kernel32.GetDriveTypeW(absolute.anchor) != 3:
            raise ValueError("fixed local drive required")
    for item in (*reversed(absolute.parents), absolute):
        if not direct(item):
            raise ValueError("indirect path")
    return absolute.resolve(strict=True)


def _check(path, extension):
    limit = 128 if extension == ".dwg" else 512
    if (
        path.suffix.lower() != extension
        or not path.is_file()
        or not direct(path)
        or not 64 <= path.stat().st_size <= limit * 1024**2
    ):
        raise ValueError("invalid local drawing")
    if extension == ".dwg":
        with path.open("rb") as f:
            if f.read(6) not in VERSIONS:
                raise ValueError("unsupported DWG version")


def _record(file, data):
    with file.open("x", encoding="utf8") as f:
        json.dump(data, f, indent=2, allow_nan=False)


def _stage(
    source, folder, extension, *, editing=False, plotting=False, model_only=False, crosscheck=False
):
    root = _local(Path(".cader/runs"))
    parent = _local(folder)
    source = _local(source)
    _check(source, extension)
    if (
        not root.is_relative_to(Path.cwd().resolve())
        or not parent.is_relative_to(root)
        or parent == root
        or not parent.is_dir()
        or not parent.as_posix().isascii()
        or any(c in parent.as_posix() for c in '"\n\r%')
        or (extension == ".dxf" and not source.is_relative_to(root))
    ):
        raise ValueError("private local working directory required")
    if plotting and (editing or extension != ".dwg"):
        raise ValueError("plot requires DWG copy")
    work = parent / ("dwg-read" if extension == ".dwg" and not editing else "dwg-save")
    if plotting:
        work = parent / "dwg-proof"
    if model_only or crosscheck:
        if editing or plotting or extension != ".dwg" or (model_only and crosscheck):
            raise ValueError("model index requires a DWG snapshot")
        work = parent / ("identity-check" if crosscheck else "model-only")
    work.mkdir()
    staged = work / ("source" + extension)
    sha = digest(source)
    with staged.open("xb") as out, source.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            out.write(chunk)
    if digest(staged) != sha:
        raise ValueError("source changed before dispatch")
    return source, work, staged, sha


def _database(file):
    import ezdxf

    from .native_block_index import include_members

    _check(file, ".dxf")
    doc = ezdxf.readfile(file)
    include_members(doc, file)
    # Imported, embedded blocks can retain a former local filename in code 1.
    # Never resolve those strings. Reject flagged xrefs, URIs and UNC names.
    if (
        any(
            b.block.is_xref
            or b.block.is_xref_overlay
            or REMOTE_PATH.match(b.block.dxf.get("xref_path", "").strip())
            for b in doc.blocks
        )
        or any(e.dxftype() in REMOTE for e in doc.objects)
        or any(
            REMOTE_PATH.match(file.strip())
            for s in doc.styles
            for file in (s.dxf.font, s.dxf.bigfont)
        )
    ):
        raise ValueError("external drawing dependencies require review")
    return doc


def _rows(doc):
    for block in doc.blocks:
        for item in block:
            yield item
            if item.dxftype() == "INSERT":
                yield from item.attribs
            if item.dxftype() == "POLYLINE":
                yield from item.vertices


def _inventory(doc):
    from .native_block_index import summary

    counts = Counter(item.dxftype() for item in _rows(doc))
    block_index = summary(doc)
    return dict(
        **({"block_index": block_index} if block_index else {}),
        layouts=len(doc.layouts),
        block_records=len(doc.blocks),
        layers=len(doc.layers),
        styles=len(doc.styles),
        types=dict(sorted(counts.items())),
        entities=sum(counts.values()),
        labels=sum(counts[k] for k in LABELS),
    )


def _command(console, work, item, lines):
    script = work / "job.scr"
    with script.open("x", encoding="ascii") as stream:
        stream.write("\n".join([*lines, "_.QUIT", "_Y", ""]))
    env = {
        key: v
        for key, v in os.environ.items()
        if not re.search("KEY|TOKEN|SECRET|PASSWORD", key, re.IGNORECASE)
    }
    with (work / "console.log").open("xb") as log:
        subprocess.run(
            [str(console), "/i", str(item), "/s", str(script)],
            stdin=subprocess.DEVNULL,
            cwd=work,
            stdout=log,
            stderr=subprocess.STDOUT,
            check=True,
            timeout=240,
            env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )


def _export(work):
    # Never evaluate, print or interpolate label content in the Lisp source.
    # ssget is only an independent top-level cross-check, not the exporter.
    return [
        f'(setq nf (open "{(work / "native.txt").as_posix()}" "w"))',
        '(write-line (getvar "DWGNAME") nf)',
        '(setq selection (ssget "_X") i 0)',
        "(if selection (repeat (sslength selection) "
        "(setq row (entget (ssname selection (float i))) i (1+ i)) "
        "(if (member (cdr (assoc 0 row)) '("
        + " ".join(f'"{k}"' for k in sorted(CORE))
        + ')) (write-line (strcat (cdr (assoc 5 row)) ":" (cdr (assoc 0 row))) nf))))',
        '(write-line "END" nf) (close nf)',
        "_.DXFOUT",
        f'"{(work / "database.dxf").as_posix()}"',
        # Decimal DXFOUT (even precision 16) can change a binary64 coordinate
        # on the next edit. Use the same lossless coordinate path on reopening.
        "_Binary",
    ]


def _survey(work):
    path = work / "native.txt"
    if not direct(path) or not path.is_file() or path.stat().st_size > 128 * 1024**2:
        raise ValueError("invalid native survey")
    with path.open(encoding="ascii") as stream:
        if stream.readline().strip().lower() != "source.dwg":
            raise ValueError("unbound native working copy")
        handles = {}
        for line in stream:
            item = line.rstrip("\r\n")
            if item == "END":
                if stream.read():
                    raise ValueError("trailing native receipt")
                return handles
            handle, _, kind = item.partition(":")
            if not re.fullmatch("[0-9A-F]{1,16}", handle) or kind not in CORE or handle in handles:
                raise ValueError("native handle mismatch")
            handles[handle] = kind
    raise ValueError("incomplete native receipt")


def _native_check(work, doc):
    # ssget _X records handles and types across layouts, without order or layout IDs.
    # Ownership here is checked within the loaded document only.
    handles = _survey(work)
    owners = set()
    seen = set()
    for layout in doc.layouts:
        if not layout.is_alive:
            raise ValueError("invalid native layout")
        owner = layout.layout_key
        if (
            not isinstance(owner, str)
            or not re.fullmatch("[1-9A-F][0-9A-F]{0,15}", owner)
            or owner in owners
            or not layout.block_record.is_any_layout
            or doc.entitydb.get(owner) is not layout.block_record
        ):
            raise ValueError("invalid native layout")
        owners.add(owner)
        for entity in layout:
            kind = entity.dxftype()
            if kind not in CORE:
                continue
            # Linked attributes are never independent layout roots.
            if not entity.is_alive or kind == "ATTRIB":
                raise ValueError("invalid native layout member")
            handle = entity.dxf.handle
            if (
                entity.dxf.owner != owner
                or handle in seen
                or handles.get(handle) != kind
                or handle.startswith("0")
                or doc.entitydb.get(handle) is not entity
            ):
                raise ValueError("native handle mismatch")
            seen.add(handle)
    if seen != handles.keys():
        raise ValueError("native layout survey mismatch")
    return dict(sorted(Counter(handles.values()).items()))


def _model_prelude(work):
    # Only literal types, handles and numeric hints leave the native process.
    # Do not evaluate or log drawing text, block names or other user content.
    kinds = " ".join(f'"{k}"' for k in sorted(CORE))
    return [
        f'(setq mf (open "{(work / "observations.txt").as_posix()}" "w"))',
        '(write-line (getvar "DWGNAME") mf)',
        "(defun cid (row / k) (setq k (cdr (assoc 0 row))) "
        f'(strcat (cdr (assoc 5 row)) ":" (if (member k \'({kinds})) k "OTHER")))',
        '(defun cpoint (p) (if p (strcat (rtos (car p) 2 12) "," '
        '(rtos (cadr p) 2 12) "," (rtos (if (caddr p) (caddr p) 0.0) 2 12)) ""))',
    ]


def _model_commands(work):
    return [
        *_model_prelude(work),
        '(setq sel (ssget "_X" \'((410 . "Model"))) i 0)',
        '(if sel (repeat (sslength sel) (write-line (strcat "S:" '
        "(cid (entget (ssname sel (float i))))) mf) (setq i (1+ i))))",
        "(progn (setq obj (entnext)) (while obj (setq row (entget obj)) "
        '(if (and (= (cdr (assoc 410 row)) "Model") '
        '(not (member (cdr (assoc 0 row)) \'("ATTRIB" "VERTEX" "SEQEND")))) '
        '(write-line (strcat "E:" (cid row) ":" (cpoint (cdr (assoc 10 row)))) mf)) '
        "(setq obj (entnext obj))) (princ))",
        '(write-line "END" mf) (close mf)',
    ]


def _model_rows(path, survey):
    if not direct(path) or not path.is_file() or path.stat().st_size > 128 * 1024**2:
        raise ValueError("invalid model probe")
    selected, walked = {}, {}
    rows = []
    with path.open(encoding="ascii") as stream:
        if stream.readline().strip().lower() != "source.dwg":
            raise ValueError("unbound model probe")
        for line in stream:
            item = line.rstrip("\r\n")
            if item == "END":
                if stream.read() or not selected or selected != walked:
                    raise ValueError("inconsistent model probe")
                return len(selected), len(walked), rows
            method, h, k, *point = item.split(":")
            group = selected if method == "S" else walked
            if (
                method not in ("S", "E")
                or len(point) != int(method == "E")
                or not re.fullmatch("[0-9A-F]{1,16}", h)
                or h in group
                or (k not in CORE and k != "OTHER")
                or survey.get(h, "OTHER") != k
            ):
                raise ValueError("invalid model observation")
            group[h] = k
            if method == "E":
                p = [float(v) for v in point[0].split(",")] if point[0] else None
                if p is not None and (len(p) != 3 or not all(map(math.isfinite, p))):
                    raise ValueError("invalid model point")
                rows.append(dict(handle=h, type=k, group10=p))
    raise ValueError("incomplete model probe")


def _model_index(source, work, sha, console, incomplete, interruption=None):
    """Collect a second, strictly partial observation. Never import the broken DXF."""
    from . import native_block_graph, native_entity_identity, native_entity_slots

    native = work / "native.txt"
    survey_hash = native_failure_summary.checked_digest(native)
    incomplete_hash = digest(incomplete)
    survey = _survey(work)
    focus = entity_break = None
    if interruption:
        report, truncation_sha, capture = interruption
        if (
            report["source_sha256"] != sha
            or report["incomplete_dxf_sha256"] != incomplete_hash
            or report["survey_sha256"] != survey_hash
            or native_failure_summary.checked_digest(work / "truncation.json") != truncation_sha
        ):
            raise ValueError("changed native interruption")
        location = report["location"]
        if location["section"] == "ENTITIES":
            entity_break = interruption
        elif (
            location["section"] == "BLOCKS"
            and location["owner_kind"] == "block_definition"
            and capture
        ):
            focus = capture
        else:
            raise ValueError("unbound native interruption")
    original, probe, staged, expected = _stage(source, work, ".dwg", model_only=True)
    if expected != sha:
        raise ValueError("different model source")
    _record(probe / "dispatch.json", dict(source=sha, operation="MODEL_OBSERVATIONS"))
    if entity_break:
        commands = _model_prelude(probe)
        if capture:
            commands.extend(native_entity_identity.prepare(probe, capture))
        commands.extend(native_entity_slots.commands(probe, identity=bool(capture)))
        if capture:
            commands.extend(native_entity_identity.commands(probe))
    else:
        # An inconclusive prefix cannot supply block handles. Preserve the
        # independent model observation without reinterpreting the DXF.
        commands = _model_commands(probe)
    if focus:
        commands.extend(native_block_graph.commands(probe, focus))
    try:
        _command(console, probe, staged, commands)
    finally:
        _unchanged(original, staged, sha)
        _unchanged(original, work / "source.dwg", sha)
    observed = probe / "observations.txt"
    observed_hash = native_failure_summary.checked_digest(observed)
    if entity_break:
        slots, parsed = native_entity_slots.inspect(
            probe, commands, _model_rows, survey, sha, truncation_sha
        )
        _, slot_hash = native_failure_summary.record(probe / "entity-slots.json", slots)
        if not parsed:
            if capture and slots["status"] == "unreadable":
                try:
                    identity = native_entity_identity.inspect(probe, capture, slots, slot_hash)
                    bound = native_failure_summary.record(probe / "entity-identity.json", identity)
                except (OSError, ValueError) as exc:
                    _record(
                        probe / "entity-identity-failure.json",
                        dict(source=sha, error=type(exc).__name__, retry=False),
                    )
                else:
                    from . import native_identity_check

                    try:
                        native_identity_check.verify(
                            original, work, console, entity_break, bound, survey
                        )
                    except (OSError, ValueError, subprocess.SubprocessError) as exc:
                        _record(
                            work / "identity-check-failure.json",
                            dict(source=sha, error=type(exc).__name__, retry=False),
                        )
            raise ValueError("unreconciled native entity slots")
        selected, walked, rows = parsed
    else:
        selected, walked, rows = _model_rows(observed, survey)
    if (digest(native), digest(incomplete), digest(observed)) != (
        survey_hash,
        incomplete_hash,
        observed_hash,
    ):
        raise ValueError("changed native observations")
    model = native_failure_summary.record(
        probe / "index.json",
        dict(
            schema="cader.model-observations.v1",
            source_sha256=sha,
            incomplete_dxf_sha256=incomplete_hash,
            survey_sha256=survey_hash,
            observations_sha256=observed_hash,
            scope="model_space_main_entities_group_410",
            excluded=["block_definitions", "paper_space", "subentities", "full_geometry"],
            coordinates="first DXF group 10 only, native OCS or WCS, rounded, no transform",
            survey_core_entities=len(survey),
            selection_count=selected,
            traversal_count=walked,
            counts=dict(sorted(Counter(v["type"] for v in rows).items())),
            rows=rows,
            review_only=True,
            write_authorized=False,
            engineering_verified=False,
            complete_database=False,
        ),
    )
    blocks = None
    if focus:
        try:
            evidence = native_failure_summary.evidence(probe)
            script = probe / "job.scr"
            if not direct(script) or script.read_text("ascii").splitlines() != [
                *commands,
                "_.QUIT",
                "_Y",
            ]:
                raise ValueError("unbound observation script")
            graph = native_block_graph.observe(probe, focus, rows)
            if evidence != native_failure_summary.evidence(probe):
                raise ValueError("changed block observations")
            blocks = native_failure_summary.record(
                probe / "block-observations.json",
                dict(
                    schema="cader.block-observations.v1",
                    source_sha256=sha,
                    incomplete_dxf_sha256=incomplete_hash,
                    evidence=evidence,
                    scope="readable INSERT and DIMENSION references only",
                    focus=focus,
                    **graph,
                    complete_database=False,
                    write_authorized=False,
                    engineering_verified=False,
                    review_only=True,
                ),
            )
        except (ValueError, IndexError, OSError) as exc:
            _record(
                probe / "block-observation-failure.json",
                dict(
                    source_sha256=sha,
                    model_index_sha256=model[1],
                    error=type(exc).__name__,
                    block_evidence_verified=False,
                    retry=False,
                ),
            )
    return model, blocks


def _unchanged(source, staged, sha):
    if not all(direct(p) and digest(p) == sha for p in [source, staged]):
        raise ValueError("source changed during native operation")


def _missing_binary_end(path):
    with path.open("rb") as f:
        binary = f.read(22) == b"AutoCAD Binary DXF\r\n\x1a\x00"
        f.seek(-6, os.SEEK_END)
        return binary and f.read() != b"\x00\x00EOF\x00"


def _truncation(source, work, sha, target):
    """Independent of the later model probe, which may itself fail."""
    from .native_truncation import diagnose

    native = work / "native.txt"
    survey_hash = native_failure_summary.checked_digest(native)
    incomplete_hash = native_failure_summary.checked_digest(target, 512 << 20)
    capture = {}
    try:
        location = diagnose(target, _survey(work), CORE, capture)
    except ValueError:
        location = None
    if (
        native_failure_summary.checked_digest(native) != survey_hash
        or native_failure_summary.checked_digest(target, 512 << 20) != incomplete_hash
    ):
        return
    _unchanged(source, work / "source.dwg", sha)
    bound = native_failure_summary.record(
        work / "truncation.json",
        dict(
            schema="cader.native-truncation.v1",
            source_sha256=sha,
            incomplete_dxf_sha256=incomplete_hash,
            survey_sha256=survey_hash,
            status="located" if location else "insufficient",
            reason="insert_break_after_subclass" if location else "unverified_breakpoint",
            location=location,
            ok=False,
            retry=False,
            review_only=True,
            write_authorized=False,
            complete_database=False,
            signoff_verified=False,
            engineering_verified=False,
            plot_verified=False,
        ),
    )
    if location and (location["section"] == "ENTITIES" or capture):
        return *bound, capture


def extract(source: Path, folder: Path, *, terminal_review=False) -> Path:
    """Export all native database tables, layouts and entities from a private DWG copy."""
    from ezdxf.lldxf.const import DXFStructureError

    source, work, staged, sha = _stage(source, folder, ".dwg")
    target = work / "database.dxf"
    console = console_path()
    _record(work / "dispatch.json", dict(source=sha, target=target.name, operation="DXFOUT"))
    _command(console, work, staged, _export(work))
    _unchanged(source, staged, sha)
    try:
        doc = _database(target)
    except DXFStructureError as exc:
        # A completed but truncated export is never a database. On explicit
        # review only, retain a separate native observation without retrying
        # the export, writing a success receipt or authorizing another action.
        if terminal_review and "missing ENDSEC tag" in str(exc) and _missing_binary_end(target):
            interruption = None
            with suppress(ValueError, OSError):
                interruption = _truncation(source, work, sha, target)
            try:
                model, blocks = _model_index(source, work, sha, console, target, interruption)
                summary = native_failure_summary.build(work, sha, model, blocks)
                _unchanged(source, staged, sha)
                _record(work / "model-only" / "summary.json", summary)
            except (ValueError, OSError, subprocess.SubprocessError) as failure:
                # A diagnostic I/O failure must not mask the import error.
                with suppress(OSError):
                    _record(
                        work / "model-observation-failure.json",
                        dict(source=sha, error=type(failure).__name__, retry=False),
                    )
            _unchanged(source, staged, sha)
        raise
    native = _native_check(work, doc)
    _record(
        work / "receipt.json",
        dict(
            source=sha,
            dxf=digest(target),
            original_unchanged=True,
            native_top_level=native,
            database=_inventory(doc),
            survey=digest(work / "native.txt"),
        ),
    )
    return target


def _equal(first, second):
    if isinstance(first, str) or first is None or second is None:
        return first == second
    if isinstance(first, (int, float)):
        return math.isclose(first, second, rel_tol=1e-13, abs_tol=1e-7)
    return len(first) == len(second) and all(
        _equal(x, y) for x, y in zip(first, second, strict=True)
    )


def _fields(e):
    kind = e.dxftype()
    attrs = {"layer": e.dxf.layer, "owner": e.dxf.owner}
    for k in (*VALUES, *POINTS, "name", "tag", "style", "closed", "elevation"):
        if not e.dxf.is_supported(k):
            continue
        if kind in ("TEXT", "ATTRIB", "ATTDEF") and k in ("align_point", "insert"):
            # AutoCAD may derive a different first point for centred text.
            # The effective anchor, including both FIT endpoints, is mandatory.
            align, a, b = e.get_placement()
            attrs.update(align=align.name, at=a, end=b)
            continue
        attrs[k] = getattr(e.dxf, k)
    if kind in LABELS:
        attrs["text"] = e.dxf.text
    if kind == "LWPOLYLINE":
        attrs["points"] = e.get_points("xyseb")
        attrs["closed"] = int(e.closed)
    if kind == "SPLINE":
        attrs.update(control=list(e.control_points), fit=list(e.fit_points))
    if kind in ("SOLID", "TRACE", "3DFACE"):
        # Compare DXF vertex slots in their stored order. A persisted
        # triangle repeats its third vertex. Never infer a missing slot.
        for key in ("vtx0", "vtx1", "vtx2", "vtx3"):
            point = e.dxf.get(key)
            if point is None or not all(math.isfinite(v) for v in point):
                raise ValueError(f"invalid face vertex {key}")
            attrs[key] = point
        if kind == "3DFACE":
            attrs["invisible_edges"] = e.dxf.invisible_edges
        else:
            if not math.isfinite(e.dxf.thickness):
                raise ValueError("invalid face thickness")
            attrs["thickness"] = e.dxf.thickness
    return attrs


def _verify(before, after):
    """Compare every source graphical handle and the editable geometry at those handles."""
    from .native_block_index import require_writable

    require_writable(before)
    require_writable(after)
    for table in ("layers", "styles", "blocks", "layouts"):
        old, new = (getattr(doc, table) for doc in [before, after])
        if any((e.name if table in ("blocks", "layouts") else e.dxf.name) not in new for e in old):
            raise ValueError("missing reopened table entry")
    omitted_ttf_files = 0
    for style in before.styles:
        other = after.styles.get(style.dxf.name)
        family = style.get_extended_font_data()
        if (
            family != other.get_extended_font_data()
            or style.dxf.bigfont.casefold() != other.dxf.bigfont.casefold()
        ):
            raise ValueError("changed native font")
        original, reopened = (s.dxf.font.casefold() for s in (style, other))
        if original != reopened:
            # AutoCAD may omit STYLE group 3 on re-export of a TrueType
            # family. Require its explicit ACAD family, bold and italic
            # metadata on both sides. Never equate different named files.
            if not (
                family[0] and "" in (original, reopened) and (original or reopened).endswith(".ttf")
            ):
                raise ValueError("changed native font")
            omitted_ttf_files += 1
    keys = {}
    for e in _rows(after):
        if e.dxftype() != "VIEWPORT":
            keys[e.dxf.handle] = e
    counts = Counter()
    for e in _rows(before):
        if e.dxftype() == "VIEWPORT":
            continue
        check = keys.pop(e.dxf.handle, None)
        if not check or check.dxftype() != e.dxftype():
            raise ValueError("missing reopened entity")
        fields = _fields(e)
        current = _fields(check)
        for key, val in fields.items():
            if e.dxftype() == "INSERT" and key == "rotation":
                # DXF group 50 uses degrees. AutoCAD may write -30 back as 330.
                # Only whole turns are equivalent. Do not normalize coordinates or scales.
                delta = math.remainder(val, 360) - math.remainder(current[key], 360)
                if not _equal(math.remainder(delta, 360), 0):
                    raise ValueError("reopened entity changed rotation")
                continue
            if not _equal(val, current[key]):
                raise ValueError(f"reopened entity changed {key}")
        counts[e.dxftype()] += 1
    if keys:
        raise ValueError("extra reopened entity")
    return dict(
        checked=sum(counts.values()),
        omitted_ttf_files=omitted_ttf_files,
        labels=sum(counts[k] for k in LABELS),
        editable_geometry=sum(counts[k] for k in CORE),
        excluded_viewports=_inventory(before)["types"].get("VIEWPORT", 0),
    )


def save_copy(source: Path, folder: Path) -> Path:
    """Save a checked local DXF as a new DWG and independently reopen that DWG."""
    from .native_block_index import require_writable

    source, work, staged, sha = _stage(source, folder, ".dxf")
    doc = _database(staged)
    require_writable(doc)
    target = work / "result.dwg"
    console = console_path()
    _record(work / "dispatch.json", dict(source=sha, target=target.name, operation="SAVEAS"))
    _command(
        console,
        work,
        staged,
        [
            f'(command "_.SAVEAS" "_2018" "{target.as_posix()}")',
            f'(setq nf (open "{(work / "created.txt").as_posix()}" "w"))',
            '(write-line (getvar "DWGNAME") nf) (close nf)',
        ],
    )
    _check(target, ".dwg")
    if (work / "created.txt").read_text().strip().lower() != target.name:
        raise ValueError("save unconfirmed")
    saved = digest(target)
    verified = extract(target, work)
    stats = _verify(doc, _database(verified))
    _unchanged(source, staged, sha)
    if digest(target) != saved:
        raise ValueError("changed DWG on reopening")
    _record(
        work / "receipt.json",
        dict(
            source=sha,
            dwg=saved,
            dxf=digest(verified),
            reopened=True,
            original_unchanged=True,
            **stats,
        ),
    )
    return target
