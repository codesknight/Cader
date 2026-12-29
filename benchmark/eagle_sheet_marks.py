"""Independent non-line marks on one known AC1032 model and A3 window.

The caller checks the original DWGs, full native surveys and stage manifests.
Operate only on the bound exports. Geometry within a plot tolerance is not
proof of an intact database, physical continuity or even ink at a zero-length
stroke. Never infer an electrical node by collapsing coincident circles.
"""

from collections import Counter
from io import BytesIO
from math import ceil, cos, dist, radians, sin, tan

import eagle_sheet_labels as labels
from cader_mcp.native_dimstyle import _require
from eagle_sheet_wires import Proof
from ezdxf.disassemble import recursive_decompose
from ezdxf.document import Drawing
from ezdxf.lldxf.tagger import binary_tags_loader
from pdfminer.pdfdevice import PDFDevice
from pdfminer.pdfinterp import PDFPageInterpreter, PDFResourceManager
from pdfminer.pdfpage import PDFPage
from pdfminer.pdftypes import resolve1
from pdfminer.utils import apply_matrix_pt

_GRID = 0.12  # One plotter step, in PDF points.
_COUNTS = {
    ("NET", "CIRCLE"): 85,
    ("DEVICE", "CIRCLE"): 10,
    ("DEVICE", "LWPOLYLINE"): 16,
    ("DEVICE", "POINT"): 4,
    ("DEVICE", "SOLID"): 60,
}


def _paper(pdf):
    # _project has already checked the graphics operators, clipping, size,
    # groups and visibility. Now retain the full cubic controls and subpaths.
    (page,) = PDFPage.get_pages(BytesIO(pdf))
    groups = resolve1(page.resources["Properties"])
    rows = []
    stack = []

    class Reader(PDFDevice):
        def begin_tag(self, tag, props):
            stack.append(resolve1(groups[props.name])["Name"].decode("ascii"))

        def end_tag(self):
            stack.pop()

        def paint_path(self, g, stroke, fill, evenodd, path):
            code = "".join(cmd for cmd, *_ in path)
            if "c" not in code and g.linewidth and not fill:
                return
            _require(stroke and not evenodd and len(rows) < 175)
            if fill:
                _require(code == "mllhmllhh" and g.linewidth == g.linejoin == 0)
                kind = "SOLID"
            elif not g.linewidth:
                _require(code == "ml" and g.linejoin == 1)
                kind = "POINT"
            else:
                _require(g.linewidth == 0.48 and g.linejoin == g.linecap == 1)
                _require(code in ("mc", "mcc", "mccc", "mcccc"))
                kind = "CIRCLE" if code == "mcccc" else "LWPOLYLINE"
            points = tuple(
                apply_matrix_pt(self.ctm, p)
                for row in path
                for p in zip(row[1::2], row[2::2], strict=True)
            )
            _require(all(1 < x < 1189 and 9 < y < 833 for x, y in points))
            rows.append((stack[-1], kind, points))

    resources = PDFResourceManager()
    PDFPageInterpreter(resources, Reader(resources)).process_page(page)
    _require(not stack and Counter(row[:2] for row in rows) == _COUNTS)
    return tuple(rows)


def _cubic(center, radius, theta, sweep, n):
    step = sweep / n
    factor = 4 * tan(step / 4) / 3

    def point(t, tangent=0):
        x, y = cos(t), sin(t)
        return (
            center[0] + radius * (x - tangent * y),
            center[1] + radius * (y + tangent * x),
        )

    points = [point(theta)]
    for _ in range(n):
        points.extend(
            (point(theta, factor), point(theta + step, -factor), point(theta + step))
        )
        theta += step
    return tuple(points)


def _ring(points):
    # Quarter cubics, possibly with the local coordinate system rotated.
    from math import atan2, tau

    _require(len(points) == 13 and points[0] == points[-1])
    center = tuple((a + b) / 2 for a, b in zip(points[0], points[6], strict=True))
    x, y = (a - b for a, b in zip(points[0], center, strict=True))
    radius = dist(points[0], center)
    expected = _cubic(center, radius, atan2(y, x), tau, 4)
    _require(radius > 0 and _error(points, expected) < 0.0001)
    return center, radius


def _arc(item):
    (entity,) = item.virtual_entities()
    _require(entity.dxftype() == "ARC" and not item.has_width and not item.closed)
    d = entity.dxf
    sweep = (d.end_angle - d.start_angle) % 360
    n = ceil(sweep / 90 - 1e-9)
    _require(1 <= n <= 3)
    points = _cubic(d.center, d.radius, radians(d.start_angle), radians(sweep), n)
    return tuple(entity.ocs().to_wcs(p) for p in points)


def _model(native, project):
    doc = Drawing.load(binary_tags_loader(native, errors="strict"))
    rows = []
    other = Counter()
    for e in recursive_decompose(doc.modelspace()):
        kind = e.dxftype()
        if kind in ("LINE", "TEXT", "ATTRIB"):
            other[kind] += 1
            continue
        _require(
            len(rows) < 175 and e.dxf.layer in ("0", "NET") and e.dxf.lineweight == -1
        )
        layer = "DEVICE" if e.dxf.layer == "0" else "NET"
        if kind == "SOLID":
            p = tuple(project(v) for v in e.wcs_vertices())
            _require(len(p) == len(set(p)) == 4)
            points = tuple(p[j] for j in (0, 3, 1, 3, 1, 2))
        elif kind == "POINT":
            points = (project(e.dxf.location),) * 2
        elif kind == "CIRCLE":
            center = e.ocs().to_wcs(e.dxf.center)
            edge = (center[0] + e.dxf.radius, center[1])
            points = (project(center), dist(project(center), project(edge)))
        else:
            _require(kind == "LWPOLYLINE")
            points = tuple(project(p) for p in _arc(e))
        rows.append((layer, kind, points))
    _require(other == {"LINE": 1466, "TEXT": 548, "ATTRIB": 176})
    _require(Counter(row[:2] for row in rows) == _COUNTS)
    return tuple(rows)


def _error(a, b):
    return max(dist(x, y) for x, y in zip(a, b, strict=True))


def _accept(kind, expected, actual):
    if kind == "CIRCLE":
        # Odd grid diameters and separately rounded centres in this driver.
        a, r = expected
        b, s = _ring(actual)
        return dist(a, b) <= 1.5 * _GRID and abs(r - s) <= 0.07
    if len(expected) != len(actual):
        return False
    if kind == "LWPOLYLINE":
        # Every control, including the tangent handles, within half a pen.
        return min(_error(expected, q) for q in (actual, actual[::-1])) <= 2 * _GRID
    if kind == "POINT" and actual[0] != actual[1]:
        return False
    if kind == "SOLID" and (actual[1:3] != actual[3:5] or len(set(actual)) != 4):
        return False
    return _error(expected, actual) <= _GRID


def _match(model, paper):
    # One duplicate NET mark exists. Count exact multiplicities on BOTH
    # sides. Neither a nearby second choice nor a missing repeat is valid.
    pool = Counter(paper)
    used = set()
    for (layer, kind, points), count in Counter(model).items():
        (key,) = (
            row
            for row in pool
            if row[:2] == (layer, kind) and _accept(kind, points, row[2])
        )
        _require(key not in used and pool[key] == count)
        used.add(key)
    _require(used == pool.keys())


def _check(proof):
    _require(type(proof) is Proof)
    project = labels._project(
        proof.native,
        proof.pdf,
        native_sha256=proof.native_sha256,
        pdf_sha256=proof.pdf_sha256,
    )
    paper = _paper(proof.pdf)
    model = _model(proof.native, project)
    _require(len(set(model)) == len(set(paper)) == 174)
    _require(len({p for layer, k, p in model if layer == "NET"}) == 84)
    _match(model, paper)
    return model, paper


def _junction(paper, tip):
    # Lower bound on the radius available for an interior ink test.
    ((center, radius),) = [
        _ring(p)
        for layer, k, p in paper
        if layer == "NET" and k == "CIRCLE" and dist(_ring(p)[0], tip) < 0.12
    ]
    _require(abs(radius - 1.38) < 1e-6 and radius - dist(center, tip) > 1.2)


def compare(
    damaged: Proof, clean: Proof, fixed: Proof, undo: Proof, *, tip: tuple
) -> dict:
    """Require all four registered non-line inventories and the junction ring."""
    try:
        proofs = (damaged, clean, fixed, undo)
        _require(
            len({p.native_sha256 for p in proofs})
            == len({p.pdf_sha256 for p in proofs})
            == 4
        )
        result = _check(damaged)
        for item in (clean, fixed, undo):
            _require(_check(item) == result)
        _junction(result[1], tip)
        return {
            "net_circles": 85,
            "distinct_net_circles": 84,
            "device_circles": 10,
            "arcs": 16,
            "solid_faces": 60,
            "filled_triangles": 120,
            "point_paths": 4,
            "review_only": True,
            "engineering_verified": False,
            "write_authorized": False,
        }
    except Exception:  # noqa: BLE001 - keep coordinates and records private
        raise ValueError("unverified sheet marks") from None
