"""Native six-terminal TXT labels versus a registered monochrome A3 proof.

Only for the pre-bound AC1032 sheet and its fixed model-space window. The
caller binds the source, stage, printer and trusted TXT bytes. A matching
stroke inventory does not establish electrical connectivity, hardware output
or which font the host selected. No paths, commands, images or writes.
"""

import zlib
from collections import Counter, defaultdict
from io import BytesIO
from itertools import combinations, pairwise, product
from math import dist, floor

import eagle_panel_text as panels
import eagle_sheet_text as sheet
import eagle_text_advance as advance
import pdfplumber
from cader_mcp.native_dimstyle import _require
from pdfminer.pdfinterp import PDFContentParser
from pdfminer.pdftypes import PDFStream, resolve1
from pdfminer.psparser import PSEOF, PSKeyword, PSLiteral
from pdfminer.utils import apply_matrix_pt, mult_matrix

# Native colour, hundredths of a millimetre and the corresponding integer
# PDF pen width before the CAD export's 0.12 pt transform.
_PENS = {
    "PINS": ("7", "13", 3),
    "NOTES": ("7", "13", 3),
    "REF": ("2", "18", 4),
    "NET": ("3", "15", 4),
    "DEVICE": ("7", "18", 4),
    "WIRE": ("4", "25", 6),
}
_STEP = 0.12
_SCALE = min(1191 / 360, 842 / 250)
_BOX = (0, 0, 1191, 842)
_CLIP = ((0, 63), (9921, 63), (9921, 6952), (0, 6952), (0, 63))


def _name(token):
    _require(isinstance(token, PSLiteral))
    return token.name


def _resources(catalog, resources):
    """Resolve every optional layer, including default visibility and opacity."""
    _require(set(resources) == {"ExtGState", "Properties", "ProcSet"})
    _require([_name(v) for v in resolve1(resources["ProcSet"])] == ["PDF"])
    ((key, value),) = resolve1(resources["ExtGState"]).items()
    state = resolve1(value)
    _require(set(state) == {"Type", "ca", "CA", "BM"})
    _require(_name(state["Type"]) == "ExtGState" and _name(state["BM"]) == "Normal")
    _require(state["CA"] == state["ca"] == 1)
    oc = resolve1(catalog["OCProperties"])
    _require(set(oc) == {"OCGs", "D"})
    default = resolve1(oc["D"])
    _require(set(default) == {"Order", "OFF"} and resolve1(default["OFF"]) == [])
    groups = resolve1(resources["Properties"])
    ids = {ref.objid for ref in groups.values()}
    _require(len(groups) == len(ids) == 6)
    for collection in (oc["OCGs"], default["Order"]):
        refs = resolve1(collection)
        _require(len(refs) == 6 and {r.objid for r in refs} == ids)
    layers = {}
    for k, ref in groups.items():
        prop = resolve1(ref)
        _require(set(prop) == {"Name", "Type"} and _name(prop["Type"]) == "OCG")
        layers[k] = prop["Name"].decode("ascii")
    _require(set(layers.values()) == _PENS.keys())
    return key, layers


def _operators(stream):
    """Parse just the single bounded content stream of this CAD export."""
    _require(set(stream.attrs) == {"Length", "Filter", "DecodeParms"})
    _require(_name(stream["Filter"]) == "FlateDecode")
    _require(stream["DecodeParms"] == {"Predictor": 1})
    data = stream.get_rawdata()
    _require(len(data) == stream["Length"])
    decoder = zlib.decompressobj()
    raw = decoder.decompress(data, 2**21)
    _require(decoder.eof and not decoder.unused_data and not decoder.unconsumed_tail)
    parser = PDFContentParser([PDFStream({}, raw)])
    values = []
    for _ in range(150000):
        try:
            _, value = parser.nextobject()
        except PSEOF:
            _require(not values)
            return
        if isinstance(value, PSKeyword):
            yield value.name, tuple(values)
            values.clear()
        else:
            _require(len(values) < 6)
            values.append(value)
    raise ValueError("excess plot operators")


def _segments(ops, key, layers):
    """Keep the layer and width of each printed line. No unhandled painting,
    masks, extra clipping, text, images, form calls or layer suppression."""
    prefix = [
        (b"cm", (_STEP, 0, 0, _STEP, 0, 0)),
        (b"q", ()),
        *((b"l" if i else b"m", p) for i, p in enumerate(_CLIP)),
        (b"W", ()),
        (b"n", ()),
        (b"RG", (0, 0, 0)),
        (b"rg", (0, 0, 0)),
    ]
    for item in prefix:
        _require(next(ops) == item)
    for kind, name in ((b"CS", "DeviceGray"), (b"gs", key)):
        code, (arg,) = next(ops)
        _require(code == kind and _name(arg) == name)
    _require(
        [next(ops) for _ in range(3)] == [(b"w", (4,)), (b"j", (1,)), (b"J", (1,))]
    )
    matrix, width = (1, 0, 0, 1, 0, 0), 4
    stack, tags = [(matrix, width)], []
    result = defaultdict(list)
    other = Counter()
    path, current = [], None
    for op, args in ops:
        _require(stack)
        if op == b"BDC":
            tag, ref = args
            _require(_name(tag) == "OC" and not tags and not path)
            tags.append(layers[_name(ref)])
            continue
        _require(all(type(x) in (int, float) and abs(x) < 1e6 for x in args))
        if op == b"EMC":
            _require(not args and not path)
            tags.pop()
        elif op == b"q":
            _require(not args and not path and len(stack) < 16)
            stack.append((matrix, width))
        elif op == b"Q":
            _require(not args and not path)
            matrix, width = stack.pop()
        elif op == b"cm":
            _require(not path and len(args) == 6 and len(stack) == 2)
            _require(args[:4] in ((0, 1, -1, 0), (-1, 0, 0, -1)))
            matrix = mult_matrix(args, matrix)
        elif op == b"w":
            (width,) = args
            _require(not path and width in (0, 3, 4, 6))
        elif op in (b"j", b"M"):
            _require(
                not path and len(stack) == 2 and args == ((0,) if op == b"j" else (10,))
            )
        elif op in (b"m", b"l", b"c", b"h"):
            _require(tags and len(args) == {b"m": 2, b"l": 2, b"c": 6, b"h": 0}[op])
            if op == b"m":
                _require(current is None)
                current = []
                path.append(current)
            _require(current is not None)
            if op == b"h":
                _require(width == 0 and len(stack) == 2)
                current = None
                continue
            current.append((op, apply_matrix_pt(matrix, args[-2:])))
        elif op in (b"S", b"b"):
            _require(tags and path and not args)
            layer = tags[-1]
            if op == b"b" or width == 0:
                _require(layer == "DEVICE" and width == 0)
                other[op] += 1
                if op == b"b":
                    _require(current is None and len(path) == 2)
                    _require(
                        all(
                            [k for k, _ in triangle] == [b"m", b"l", b"l"]
                            for triangle in path
                        )
                    )
                else:
                    (dot,) = path
                    _require(
                        [k for k, _ in dot] == [b"m", b"l"] and dot[0][1] == dot[1][1]
                    )
            else:
                _require(width == _PENS[layer][2] and len(path) == 1)
                (points,) = path
                _require(points[0][0] == b"m" and len(points) > 1)
                if points[1][0] == b"c":
                    other[layer] += 1
                    _require(
                        layer in {"DEVICE", "NET"}
                        and all(k == b"c" for k, _ in points[1:])
                    )
                else:
                    _require(len(stack) == 1)
                    _require(all(k == b"l" for k, _ in points[1:]))
                    _require(all(type(v) is int for _, p in points for v in p))
                    line = [(x * _STEP, y * _STEP) for _, (x, y) in points]
                    _require(all(1 < x < 1189 and 9 < y < 833 for x, y in line))
                    result[layer].extend(pairwise(line))
            path, current = [], None
        else:
            raise ValueError("unsupported plot content")
    _require(not path and not stack and not tags)
    _require(
        {k: len(v) for k, v in result.items()}
        == {
            "PINS": 3364,
            "REF": 5288,
            "NOTES": 265,
            "NET": 1764,
            "DEVICE": 1133,
            "WIRE": 325,
        }
    )
    return result, other


def _annotation(ref):
    item = resolve1(ref)
    _require(set(item) == {"Subtype", "Rect", "Contents", "T", "F", "Border"})
    _require(
        _name(item["Subtype"]) == "Square"
        and type(item["F"]) is int
        and item["F"] == 64
    )
    _require(item["Border"] == [0, 0, 0] and item["T"] == b"AutoCAD SHX Text")
    rect = tuple(item["Rect"])
    _require(len(rect) == 4 and all(type(v) is int for v in rect))
    _require(0 <= rect[2] < rect[0] <= 1191 and 0 <= rect[1] < rect[3] <= 842)
    raw = item["Contents"]
    _require(type(raw) is bytes and raw.startswith(b"\xfe\xff") and 4 <= len(raw) <= 40)
    literal = raw[2:].decode("utf-16-be")
    _require(literal.isascii() and literal.isprintable() and literal == literal.strip())
    return literal, rect


def _paper(pdf, digest):
    advance._bound(pdf, digest, 2**21)
    with pdfplumber.open(BytesIO(pdf)) as book:
        (page,) = book.pages
        _require(page.rotation == 0 and page.mediabox == page.cropbox == _BOX)
        obj = page.page_obj
        _require(obj.attrs.get("UserUnit", 1) == 1 and "Group" not in obj.attrs)
        _require(
            not ({"OpenAction", "AA", "AcroForm", "Names"} & book.doc.catalog.keys())
        )
        _require(not ({"AA", "OC", "PresSteps"} & obj.attrs.keys()))
        key, layers = _resources(book.doc.catalog, obj.resources)
        (stream,) = obj.contents
        segments, other = _segments(_operators(resolve1(stream)), key, layers)
        # Geometry of the remaining curved or filled objects requires its own
        # review. Reject added overlays and missing whole paths here.
        _require(other == {b"b": 60, b"S": 4, "DEVICE": 26, "NET": 85})
        refs = resolve1(obj.annots)
        _require(len(refs) == 548)
        tags = Counter(map(_annotation, refs))
        _require(len(tags) == 548)
    return segments, tags


def _controls(sections, transforms):
    items = defaultdict(list)
    for section in ("BLOCKS", "ENTITIES"):
        for row in sections[section]:
            if row[0] != (0, "LINE") or (8, "WIRE") in row:
                continue
            _require(
                sheet.chain._codes(row)
                == (0, 5, 330, 100, 8, 100, 10, 20, 30, 11, 21, 31)
            )
            d = dict(row)
            _require(d[30] == d[31] == 0 and row[5] == (100, "AcDbLine"))
            if section == "BLOCKS":
                _require(d[8] == "0")
                (turn, sign), (x, y) = transforms[d[330]]
                layer = "DEVICE"
            else:
                _require(d[8] == "NOTES")
                turn, sign, x, y = 0, 1, 0, 0
                layer = "NOTES"
            line = []
            for k in (10, 11):
                u, v = panels._rotate(sign * d[k], d[k + 10], turn)
                line.append((u + x, v + y))
            items[layer].append(tuple(line))
    _require(len(items["NOTES"]) == 8 and len(items["DEVICE"]) == 1133)
    return items


class _Index:
    def __init__(self, segments):
        self.grid = defaultdict(list)
        self.used = set()
        self.pairs = []
        self.total = 0
        for layer, lines in segments.items():
            if layer == "WIRE":
                continue
            for a, b in lines:
                for p, q in ((a, b), (b, a)):
                    self.grid[layer, floor(p[0]), floor(p[1])].append(
                        (self.total, p, q)
                    )
                self.total += 1

    def match(self, layer, line, project, limit):
        u, v = map(project, line)
        x, y = floor(u[0]), floor(u[1])
        (hit,) = (
            (key, p, q)
            for i, j in product((-1, 0, 1), repeat=2)
            for key, p, q in self.grid.get((layer, x + i, y + j), ())
            if max(dist(u, p), dist(v, q)) <= limit
        )
        key, p, q = hit
        _require(key not in self.used)
        self.used.add(key)
        self.pairs.extend(zip(line, (p, q), strict=True))
        return p, q


def _common_grid(samples):
    """Require a common half-step rounding interval on both axes.

    The independent registration and one-to-one assignments are fixed first.
    This check can only reject. If the two extreme intercepts disagree, the
    order of their model coordinates rules out one entire half of the range.
    """
    for axis in (0, 1):
        rows = {(p[axis], q[axis]) for p, q in samples}
        low, high = _SCALE - 0.003, _SCALE + 0.003
        for _ in range(48):
            scale = (low + high) / 2
            offsets = [(y - scale * x, x) for x, y in rows]
            a, x = min(offsets)
            b, y = max(offsets)
            if b - a <= _STEP + 1e-9:
                break
            _require(y != x)
            if y > x:
                low = scale
            else:
                high = scale
        else:
            raise ValueError("inconsistent plot rounding")


def _nominal(p):
    return (p[0] - 40) * _SCALE + 595.5, (p[1] - 65) * _SCALE + 421


def _axis(samples):
    # Each coordinate is quantized to a 0.12 pt grid. Intersect the feasible
    # scale intervals from every pair, then the translation intervals.
    rows = sorted(set(samples))
    _require(4 <= len(rows) <= 1024 and rows[-1][0] - rows[0][0] > 40)
    low, high = 0.0, float("inf")
    for (x, p), (y, q) in combinations(rows, 2):
        if y - x > 1e-6:
            low = max(low, (q - p - _STEP) / (y - x))
            high = min(high, (q - p + _STEP) / (y - x))
    scale = (low + high) / 2
    _require(low <= high and abs(scale - _SCALE) < 0.003)
    offsets = [p - x * scale for x, p in rows]
    _require(max(offsets) - min(offsets) <= _STEP + 1e-9)
    return scale, (min(offsets) + max(offsets)) / 2


def _fit(samples):
    (sx, tx), (sy, ty) = (_axis((a[i], b[i]) for a, b in samples) for i in (0, 1))
    return lambda p: (sx * p[0] + tx, sy * p[1] + ty)


def _register(index, controls):
    pairs = []
    project = _nominal
    for layer, limit in (("NOTES", 1), ("DEVICE", 0.25)):
        for line in controls[layer]:
            observed = index.match(layer, line, project, limit)
            pairs.extend(zip(line, observed, strict=True))
        project = _fit(pairs)
    _require(all(dist(project(p), q) <= _STEP for p, q in pairs))
    return project


def _prepare(native, pdf, native_sha256, pdf_sha256):
    sections = sheet.chain._binary_sections(native, native_sha256)
    inventory, tr, labels = sheet._inventory(sections, True)
    layers = inventory[-1]
    _require(all(layers[k][2:] == spec[:2] for k, spec in _PENS.items()))
    lines, annotations = _paper(pdf, pdf_sha256)
    index = _Index(lines)
    project = _register(index, _controls(sections, tr))
    return project, index, annotations, tr, labels


def _project(native: bytes, pdf: bytes, *, native_sha256: str, pdf_sha256: str):
    """Model millimetres to PDF points from bottom left, without using text or wires."""
    try:
        return _prepare(native, pdf, native_sha256, pdf_sha256)[0]
    except Exception:  # noqa: BLE001 - never disclose source records
        raise ValueError("unverified sheet registration") from None


def _glyphs(font, alphabet):
    """Decode the independently bound pen paths, with no fallback characters."""
    symbols = advance.shx_load(font)
    glyphs = {}
    for char in alphabet:
        pen = advance.ShapeRenderer(advance.Path(), symbols.get_codes)
        pen.render(ord(char))
        traces = []
        for stroke in pen.p.sub_paths():
            if not len(stroke):
                continue
            _require(len(stroke) <= 32 and len(traces) < 32)
            _require(all(cmd.type.name == "LINE_TO" for cmd in stroke))
            vertices = [stroke.start, *(cmd.end for cmd in stroke)]
            traces.append(tuple((v.x, v.y) for v in vertices))
        _require(bool(traces) == (char != " "))
        glyphs[char] = traces
    return glyphs


def _placement(d, transform):
    # Group 10 is the actual native baseline origin. The alignment point
    # for non-left text was already checked against the font advance.
    angle, flags = d.get(50, 0), d.get(71, 0)
    base = panels._world((d[10], d[20]), angle, flags, transform)
    a, b = panels._rotate(-1 if flags & 2 else 1, 0, angle)
    (turn, sign), _ = transform
    axis = panels._rotate(sign * a, b, turn)
    return base, axis


def _strokes(d, base, axis, glyphs, steps):
    height = d[40] / 6
    width = d[41] * height
    advance_units = 0
    for char in d[1]:
        for trace in glyphs[char]:
            path = []
            for u, v in trace:
                dx, dy = (advance_units + u) * width, v * height
                path.append(
                    (
                        base[0] + dx * axis[0] - dy * axis[1],
                        base[1] + dy * axis[0] + dx * axis[1],
                    )
                )
            yield path
        advance_units += steps[char]


def _match(index, layer, paths, project):
    # CAD can merge pen strokes. Preserve every consecutive segment and
    # its endpoints, irrespective of the PDF subpath grouping.
    ink = []
    for trace in paths:
        last = None
        for segment in pairwise(trace):
            p, q = index.match(layer, segment, project, _STEP)
            _require(last is None or last == p)
            ink.extend((p, q))
            last = q
    x, y = zip(*ink, strict=True)

    # This plotter uses integer SHX annotation rectangles. Quantized positions
    # are 3/25 pt; use the integer grid so float roundoff cannot change floor().
    def cell(value):
        return round(value / _STEP) * 3 // 25

    return cell(max(x)) + 3, cell(min(y)) - 3, cell(min(x)) - 3, cell(max(y)) + 3


def _inspect(project, index, annotations, transforms, rows, font, font_sha256):
    steps = advance._advances(font, font_sha256)
    labels = [panels._label(r, True) for r in rows]
    letters = "".join(d[1] for d in labels)
    _require(
        len(letters) == 1975 and len(set(letters)) == 61 and letters.count(" ") == 3
    )
    _require(len({d[1] for d in labels}) == 280)
    glyphs = _glyphs(font, set(letters))
    turns = Counter()
    shifts = Counter()
    frame = Counter()
    matched = Counter()
    paths_count = segments_count = 0
    for row, d in zip(rows, labels, strict=True):
        _require(len(d[1]) <= 19 and "%%" not in d[1] and "\\" not in d[1])
        local = transforms.get(d[330])
        layer = d[8]
        frame[layer, local is not None] += 1
        if advance._compare(row, steps):
            key = (
                local[0] if local else None,
                *(d.get(code, 0) for code in (1, 8, 40, 41, 50, 71, 72, 73)),
            )
            shifts[key] += 1
        base, axis = _placement(d, local or ((0, 1), (0, 0)))
        turns[axis] += 1
        paths = list(_strokes(d, base, axis, glyphs, steps))
        paths_count += len(paths)
        segments_count += sum(len(p) - 1 for p in paths)
        rect = _match(index, layer, paths, project)
        matched[d[1], rect] += 1
    _require(
        frame
        == {
            ("REF", False): 264,
            ("PINS", True): 199,
            ("NET", False): 71,
            ("NOTES", False): 5,
            ("NOTES", True): 9,
        }
    )
    _require(turns == {(1, 0): 430, (0, 1): 118})
    _require(Counter(shifts.values()) == {1: 90, 2: 4, 3: 5, 5: 1, 6: 1, 8: 1})
    _require(len(index.used) == index.total == 11814)
    _common_grid(index.pairs)
    _require(paths_count == 3015 and segments_count == 10673)
    _require(len(matched) == 548 and matched == annotations)
    return {
        "texts": len(labels),
        "horizontal": turns[1, 0],
        "vertical": turns[0, 1],
        "derived": shifts.total(),
        "derived_keys": len(shifts),
        "repeated": shifts.total() - len(shifts),
        "shx_annotations": len(annotations),
        "characters": len(letters),
        "glyph_strokes": paths_count,
        "ink_segments": segments_count,
        "device_lines": 1133,
        "frame_lines": 8,
        "visible_layers": len(_PENS),
        "host_font_verified": False,
        "printed_appearance_verified": False,
        "engineering_verified": False,
        "write_authorized": False,
    }


def inspect(
    native: bytes,
    pdf: bytes,
    *,
    native_sha256: str,
    pdf_sha256: str,
    font: bytes,
    font_sha256: str,
) -> dict:
    """Independently require both literal and stroke coverage on one bound page."""
    try:
        fields = _prepare(native, pdf, native_sha256, pdf_sha256)
        return _inspect(*fields, font, font_sha256)
    except Exception:  # noqa: BLE001 - never disclose text, paths or font data
        raise ValueError("unverified sheet labels") from None
