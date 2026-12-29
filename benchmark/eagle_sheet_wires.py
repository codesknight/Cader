"""Read-only P399 model lines and paper vectors from four registered exports.

The host verifies the XML-derived movements, independent native receipts, PDF
provenance and other ink. This checks one observed A3 plot dialect only. A pen
join is neither a visible pixel witness nor a statement about connectivity.
"""

import re
import zlib
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from itertools import pairwise
from math import dist

import eagle_native_chain as chain
import eagle_sheet_reexport as reexport
from cader_mcp.native_dimstyle import _one, _require
from eagle_sheet_support import _LAYERS
from eagle_six_delta import _Move

_STAGES = ("damaged", "clean", "fixed", "undo")
_SCALE = min(1191 / 360, 842 / 250)
_GRID = 0.12
# Measured monochrome A3 clipping rectangle and graphics state, 600 dpi.
_SETUP = b"""0.12 0 0 0.12 0 0 cm q
0 63 m 9921 63 l 9921 6952 l 0 6952 l 0 63 l W n
0 0 0 RG 0 0 0 rg /DeviceGray CS /GT255 gs 4 w 1 j 1 J""".split()
_PENS = {b"WIRE": 6, b"NOTES": 3}


@dataclass(frozen=True, repr=False)
class Proof:
    native: bytes
    pdf: bytes
    native_sha256: str
    pdf_sha256: str


@dataclass(frozen=True, repr=False)
class _View:
    model: tuple
    points: dict
    strokes: tuple
    frame: tuple
    error: float


def _native(proof):
    sections = chain._binary_sections(proof.native, proof.native_sha256)
    owner = chain._index(sections, True)[0]
    lines = {"WIRE": {}, "NOTES": {}}
    for name in lines:
        (row,) = [
            r for r in sections["TABLES"] if r[0] == (0, "LAYER") and (2, name) in r
        ]
        color, width = _LAYERS[name]
        _require(
            chain._codes(row) == (0, 5, 330, 100, 100, 2, 70, 62, 6, 370, 390, 347, 348)
        )
        _require(row[6:10] == [(70, 0), (62, color), (6, "Continuous"), (370, width)])
    for row in sections["ENTITIES"]:
        if row[0] != (0, "LINE"):
            continue
        _require(chain._codes(row) == reexport._LINE)
        _require(row[2:4] == [(330, owner), (100, "AcDbEntity")])
        _require(row[5] == (100, "AcDbLine"))
        item = lines[_one(row, 8)]
        handle = _one(row, 5)
        a, b = (tuple(_one(row, c + i) for c in (10, 20, 30)) for i in (0, 1))
        _require(
            handle not in item and a != b and a[2].hex() == b[2].hex() == (0.0).hex()
        )
        item[handle] = (a, b)
    _require(len(lines["WIRE"]) == 325 and len(lines["NOTES"]) == 8)
    _require(lines["WIRE"].keys().isdisjoint(lines["NOTES"]))
    return lines["WIRE"], lines["NOTES"]


def _coordinates(line):
    return tuple(float.hex(v) for p in line for v in p)


def _model(lines):
    return tuple((h, _coordinates(line)) for h, line in lines.items())


def _targets(wires, moves, repaired):
    _require(type(moves) is tuple and len(moves) == 4)
    old, new = wires.copy(), wires.copy()
    for m in moves:
        _require(type(m) is _Move and type(m.handle) is str)
        _require(type(m.side) is int and type(m.axis) is int)
        for pair in (m.before, m.after):
            _require(
                type(pair) is tuple
                and len(pair) == 2
                and all(
                    type(p) is tuple and len(p) == 3 and float.hex(p[2]) == (0.0).hex()
                    for p in pair
                )
            )
        source = m.after if repaired else m.before
        _require(_coordinates(wires[m.handle]) == _coordinates(source))
        _require(
            [
                (i, j)
                for i in range(2)
                for j in range(3)
                if m.before[i][j] != m.after[i][j]
            ]
            == [(m.side, m.axis)]
        )
        old[m.handle], new[m.handle] = m.before, m.after
    # Also checks all four exact decimal distances, sides and directions.
    reexport._arms(*[[a + b for a, b in lines.values()] for lines in (old, new)])
    return {m.handle for m in moves}


def _stream(proof):
    from pdfminer.pdfpage import PDFPage
    from pdfminer.pdftypes import resolve1

    pdf = proof.pdf
    _require(type(pdf) is bytes and 0 < len(pdf) <= 2 << 20)
    _require(pdf.startswith(b"%PDF-") and pdf.rstrip().endswith(b"%%EOF"))
    _require(
        type(proof.pdf_sha256) is str and sha256(pdf).hexdigest() == proof.pdf_sha256
    )
    (p,) = PDFPage.get_pages(BytesIO(pdf))
    _require(p.mediabox == p.cropbox == (0, 0, 1191, 842) and not p.rotate)
    _require(not {"UserUnit", "CropBox", "Rotate", "Group", "AA"} & p.attrs.keys())
    _require(p.resources.keys() == {"ProcSet", "ExtGState", "Properties"})
    ext = resolve1(p.resources["ExtGState"])
    _require(ext.keys() == {"GT255"})
    style = resolve1(ext["GT255"])
    _require(
        style.keys() == {"Type", "CA", "ca", "BM"} and style["CA"] == style["ca"] == 1
    )
    _require(style["Type"].name == "ExtGState" and style["BM"].name == "Normal")
    props = resolve1(p.resources["Properties"])
    oc = resolve1(p.doc.catalog["OCProperties"])
    default = resolve1(oc["D"])
    _require(
        oc.keys() == {"OCGs", "D"}
        and default.keys() == {"Order", "OFF"}
        and default["OFF"] == []
    )
    ids = {ref.objid for ref in props.values()}
    _require(len(ids) == len(props) == 6)
    for refs in (oc["OCGs"], default["Order"]):
        _require(len(refs) == 6 and {r.objid for r in refs} == ids)
    names = {}
    for key, ref in props.items():
        layer = resolve1(ref)
        _require(layer.keys() == {"Name", "Type"} and layer["Type"].name == "OCG")
        names[b"/" + key.encode("ascii")] = layer["Name"]
    _require(
        set(names.values()) == {b"WIRE", b"NOTES", b"DEVICE", b"PINS", b"NET", b"REF"}
    )
    (ref,) = p.contents
    stream = resolve1(ref)
    _require(stream.attrs.keys() == {"Length", "Filter", "DecodeParms"})
    raw = stream.get_rawdata()
    _require(
        stream.attrs["Filter"].name == "FlateDecode"
        and stream.attrs["DecodeParms"] == {"Predictor": 1}
    )
    _require(len(raw) == stream.attrs["Length"])
    decoder = zlib.decompressobj()
    data = decoder.decompress(raw, 1 << 20)
    _require(decoder.eof and not decoder.unused_data)
    return data, names


def _paths(data, names):
    # Read the unnormalised subpaths. A renderer can turn one stroked
    # polyline into several lines and silently erase a pen break.
    _require(re.fullmatch(rb"[\r\n\t -~]+", data))
    words = data.split()
    _require(words[: len(_SETUP)] == _SETUP and words[-1] == b"Q")
    output = {key: [] for key in _PENS}
    width, join, transformed = 4, 1, False
    stack, args, path = [], [], []
    layer = None
    order = []
    painted = False
    for op in words[len(_SETUP) : -1]:
        if op.startswith(b"/") or re.fullmatch(rb"-?\d+(?:\.\d+)?", op):
            _require(len(args) < 6)
            args.append(op)
            continue
        if op in (b"m", b"l", b"c", b"h"):
            _require(layer and (path or op == b"m"))
            _require(len(args) == {b"m": 2, b"l": 2, b"c": 6, b"h": 0}[op])
            _require(all(not v.startswith(b"/") for v in args))
            if layer in output:
                _require(op == (b"l" if path else b"m"))
                _require(all(v.isdigit() and len(v) <= 4 for v in args))
                x, y = map(int, args)
                _require(0 <= x <= 9921 and 63 <= y <= 6952)
                path.append((x * _GRID, y * _GRID))
            else:
                path.append(None)
        elif op in (b"S", b"b"):
            _require(path and not args and (layer == b"WIRE") == (width == 6))
            if layer in output:
                _require(op == b"S" and len(path) >= 2 and not transformed)
                _require(width == _PENS[layer] and join == 1)
                output[layer].append(tuple(path))
            path = []
            painted = True
        else:
            _require(not path)
            if op == b"BDC":
                _require(not layer and len(args) == 2 and args[0] == b"/OC")
                layer = names[args[1]]
                painted = False
            elif op == b"EMC":
                _require(layer and not args and painted)
                order.append(layer)
                layer = None
            elif op in (b"w", b"j"):
                (value,) = args
                if op == b"w":
                    width = int(value)
                else:
                    join = int(value)
            elif op == b"q":
                _require(not args and not stack)
                stack.append((width, join, transformed))
            elif op == b"Q":
                _require(not args)
                width, join, transformed = stack.pop()
            elif op == b"cm":
                _require(stack and len(args) == 6)
                transformed = True
            else:
                _require(op == b"M" and args == [b"10"] and stack)
        args = []
    _require(not (stack or path or args or layer))
    # NET circles precede the single wire layer. A final REF run follows it.
    _require(order[-4:] == [b"NOTES", b"NET", b"WIRE", b"REF"])
    _require(
        order.count(b"WIRE") == order.count(b"NET") == 1 and order.count(b"NOTES") == 5
    )
    return output[b"WIRE"], output[b"NOTES"]


def _nominal(p):
    # World window [-140,-60,220,190], centered and scaled to fit.
    return 1191 / 2 + (p[0] - 40) * _SCALE, 842 / 2 + (p[1] - 65) * _SCALE


def _rectangles(groups, lines):
    vertices = set()
    _require(len(groups) == 2)
    for group in groups:
        _require(len(group) == 4)
        edges = [(lines[k][d], lines[k][1 - d]) for k, d in group]
        for i, (a, b) in enumerate(edges):
            _require(edges[i - 1][1] == a and ((a[0] == b[0]) ^ (a[1] == b[1])))
            vertices.add(a)
        _require(all(len({p[j] for p, _ in edges}) == 2 for j in (0, 1)))
    _require(len(vertices) == 8)


def _match(lines, paths, *, frame=False):
    inventory = [
        (i, j, a, b)
        for i, path in enumerate(paths)
        for j, (a, b) in enumerate(pairwise(path))
    ]
    if frame:
        _require(sum(dist(a, b) > 200 for _, _, a, b in inventory) == 6)
    else:
        _require(len(inventory) == len(lines))
    points, used = {}, {}
    for handle, (a, b) in lines.items():
        u, v = _nominal(a), _nominal(b)
        hits = [
            (i, j, d, l, r)
            for i, j, p, q in inventory
            for d, l, r in ((0, p, q), (1, q, p))
            if dist(u, l) < 1 and dist(v, r) < 1
        ]
        _require(len(hits) == 1)
        i, j, d, l, r = hits[0]
        _require((i, j) not in used)
        points[handle] = (l, r)
        used[i, j] = (handle, d)
    indices = sorted({k for k, _ in used})
    _require(sum(len(paths[i]) - 1 for i in indices) == len(used))
    groups = tuple(tuple(used[i, j] for j in range(len(paths[i]) - 1)) for i in indices)
    if frame:
        _rectangles(groups, lines)
        _rectangles(groups, points)
    return points, groups


def _error(lines, assigned, excluded):
    pairs = [
        (p[:2], q, h)
        for h, line in lines.items()
        for p, q in zip(line, assigned[h], strict=True)
    ]
    # Preserve coincident endpoints without inventing new coincidences.
    _require(
        len({p for p, _, _ in pairs})
        == len({(p, q) for p, q, _ in pairs})
        == len({q for _, q, _ in pairs})
    )
    controls = [(p, q) for p, q, h in pairs if h not in excluded]
    _require(len(controls) == 642)

    def axis(i):
        data = [(p[i], q[i]) for p, q in controls]
        xs, ys = zip(*data, strict=True)
        _require(max(xs) - min(xs) > 205)
        x0, y0 = sum(xs) / len(xs), sum(ys) / len(ys)
        slope = sum((x - x0) * (y - y0) for x, y in data) / sum(
            (x - x0) ** 2 for x in xs
        )
        _require(abs(slope - _SCALE) < 0.003)
        return slope, y0 - slope * x0

    (sx, tx), (sy, ty) = axis(0), axis(1)
    error = max(dist((sx * x + tx, sy * y + ty), q) for (x, y), q, _ in pairs)
    _require(error <= _GRID)
    return error


def _read(proof, stage, moves):
    _require(type(proof) is Proof and type(stage) is str and stage in _STAGES)
    repaired = stage in ("fixed", "clean")
    wires, frame = _native(proof)
    changed = _targets(wires, moves, repaired)
    paths, notes = _paths(*_stream(proof))
    points, groups = _match(wires, paths)
    _require(
        Counter(map(len, groups))
        == {1: 111 - 2 * repaired, 2: 48 + repaired, 3: 25, 4: 7, 5: 3}
    )
    corners, loops = _match(frame, notes, frame=True)
    error = _error(wires | frame, points | corners, changed | frame.keys())
    return _View(
        _model(wires),
        points,
        groups,
        (_model(frame), corners, loops),
        error,
    )


def _change(a, b, moves):
    _require(a.frame == b.frame)
    moving = {m.handle for m in moves}
    _require([h for h, _ in a.model] == [h for h, _ in b.model])
    _require(
        [x for x in a.model if x[0] not in moving]
        == [x for x in b.model if x[0] not in moving]
    )
    _require({h for h, pair in a.points.items() if pair != b.points[h]} == moving)
    result = []
    for m in moves:
        old, new = a.points[m.handle], b.points[m.handle]
        i, j = m.side, m.axis
        _require(
            old[1 - i] == new[1 - i]
            and old[i][1 - j] == new[i][1 - j] == old[1 - i][1 - j]
        )
        diff = new[i][j] - old[i][j]
        _require(diff * (old[i][j] - old[1 - i][j]) > 0)
        _require(round(abs(diff), 6) == (1.32, 0.84)[j])
        result.append((old[i], new[i]))
    _require(len({q for p, q in result}) == 1)
    # Only the two adjacent vertical singletons form a new pen group.
    vertical = {m.handle: m.side for m in moves if m.axis == 1}
    (i,) = [
        i
        for i, g in enumerate(b.strokes)
        if len(g) == 2 and {h for h, d in g} == vertical.keys()
    ]
    (h, d), (k, e) = b.strokes[i]
    _require(1 - d == vertical[h] and e == vertical[k])
    _require(a.strokes == b.strokes[:i] + (((h, d),), ((k, e),)) + b.strokes[i + 1 :])
    return tuple(result)


def _summary(error):
    return {
        "printed_wires": 325,
        "control_wires": 321,
        "control_endpoints": 642,
        "frame_segments": 8,
        "frame_strokes": 2,
        "max_error_pt": error,
        "review_only": True,
        "engineering_verified": False,
        "write_authorized": False,
    }


def inspect(
    native: bytes,
    pdf: bytes,
    *,
    native_sha256: str,
    pdf_sha256: str,
    stage: str,
    moves: tuple,
) -> dict:
    """Verify one receipt against the independent forward movement tuple."""
    try:
        view = _read(Proof(native, pdf, native_sha256, pdf_sha256), stage, moves)
        return {**_summary(view.error), "wire_strokes": len(view.strokes)}
    except Exception:  # noqa: BLE001 - suppress private parser details
        raise ValueError("unverified paper vectors") from None


def compare(
    damaged: Proof, clean: Proof, fixed: Proof, undo: Proof, *, moves: tuple
) -> dict:
    """Compare every measured endpoint, pen sequence and frame in all four states."""
    try:
        a, c, b, u = (
            _read(p, t, moves)
            for p, t in zip((damaged, clean, fixed, undo), _STAGES, strict=True)
        )
        _require(a == u and b == c)
        tips_checked = _change(a, b, moves)
        return {
            **_summary(max(a.error, b.error)),
            "changed_endpoints": len(tips_checked),
            "before_strokes": len(a.strokes),
            "fixed_strokes": len(b.strokes),
            "added_joins": 1,
        }
    except Exception:  # noqa: BLE001
        raise ValueError("unverified paper vector comparison") from None


def tips(damaged: Proof, fixed: Proof, *, moves: tuple) -> tuple:
    """In-memory raster probes only. Ordered (old,new) PDF points, origin bottom left."""
    try:
        return _change(
            _read(damaged, "damaged", moves), _read(fixed, "fixed", moves), moves
        )
    except Exception:  # noqa: BLE001
        raise ValueError("unverified paper tips") from None
