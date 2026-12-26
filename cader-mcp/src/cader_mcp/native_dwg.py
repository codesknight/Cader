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
from pathlib import Path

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


def _stage(source, folder, extension, *, editing=False, plotting=False):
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

    _check(file, ".dxf")
    doc = ezdxf.readfile(file)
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
    counts = Counter(item.dxftype() for item in _rows(doc))
    return dict(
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


def _native_check(work, doc):
    path = work / "native.txt"
    if not direct(path) or not path.is_file() or path.stat().st_size > 128 * 1024**2:
        raise ValueError("invalid native survey")
    with path.open(encoding="ascii") as stream:
        if stream.readline().strip().lower() != "source.dwg":
            raise ValueError("unbound native working copy")
        handles = set()
        counts = Counter()
        for line in stream:
            item = line.rstrip("\r\n")
            if item == "END":
                if stream.read():
                    raise ValueError("trailing native receipt")
                if any(
                    e.dxftype() in CORE and e.dxf.handle not in handles for e in doc.modelspace()
                ):
                    raise ValueError("incomplete model-space survey")
                return dict(sorted(counts.items()))
            handle, _, kind = item.partition(":")
            if (
                not re.fullmatch("[0-9A-F]{1,16}", handle)
                or kind not in CORE
                or handle in handles
                or not (e := doc.entitydb.get(handle))
                or e.dxftype() != kind
            ):
                raise ValueError("native handle mismatch")
            handles.add(handle)
            counts[kind] += 1
    raise ValueError("incomplete native receipt")


def _unchanged(source, staged, sha):
    if not all(direct(p) and digest(p) == sha for p in [source, staged]):
        raise ValueError("source changed during native operation")


def extract(source: Path, folder: Path) -> Path:
    """Export all native database tables, layouts and entities from a private DWG copy."""
    source, work, staged, sha = _stage(source, folder, ".dwg")
    target = work / "database.dxf"
    console = console_path()
    _record(work / "dispatch.json", dict(source=sha, target=target.name, operation="DXFOUT"))
    _command(console, work, staged, _export(work))
    _unchanged(source, staged, sha)
    doc = _database(target)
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
    return attrs


def _verify(before, after):
    """Compare every source graphical handle and the editable geometry at those handles."""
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
    source, work, staged, sha = _stage(source, folder, ".dxf")
    doc = _database(staged)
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
