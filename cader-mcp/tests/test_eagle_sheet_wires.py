"""Synthetic raw rows, pen commands and page stubs only. No CAD files or renderer."""

import importlib
import zlib
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace as Obj

import pytest


@pytest.fixture(scope="module")
def api():
    pytest.importorskip("ezdxf")
    pytest.importorskip("pdfminer")
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
        yield importlib.import_module("eagle_sheet_wires")


def _sha(data):
    return sha256(data).hexdigest()


def _line(name, layer, p, q):
    xyz = list(zip((10, 20, 30, 11, 21, 31), p + q, strict=True))
    return [
        (0, "LINE"),
        (5, name),
        (330, "A"),
        (100, "AcDbEntity"),
        (8, layer),
        (100, "AcDbLine"),
        *xyz,
    ]


def _pen(vertices):
    tokens = []
    for i, (x, y, _) in enumerate(vertices):
        # Deliberately offset both axes of the synthetic page from nominal.
        u = 4962 + round((x - 40) * 1191 / 360 / 0.12)
        v = 3508 + round((y - 65) * 1191 / 360 / 0.12)
        tokens.extend((str(u), str(v), "l" if i else "m"))
    return (" ".join(tokens) + " S").encode()


def _sample(api, repaired):
    from itertools import pairwise

    paths, rows, moves = [], [], []
    for i, n in enumerate([1] * 107 + [2] * 48 + [3] * 25 + [4] * 7 + [5] * 3):
        vertices = [(-125.0 + i % 12 * 27 + j * 2, -45.0 + i // 12 * 14, 0.0) for j in range(n + 1)]
        paths.append(_pen(vertices))
        for a, b in pairwise(vertices):
            if i % 2:
                a, b = b, a
            rows.append(_line(f"{len(rows) + 100:X}", "WIRE", a, b))
    center = (40.0, 65.0, 0.0)
    for i, (axis, side) in enumerate(((0, 1), (0, 0), (1, 1), (1, 0))):

        def at(gap, axis=axis, side=side):
            p = list(center)
            p[axis] += (-1 if side else 1) * gap
            return tuple(p)

        other = at(4.0)
        damage = at((0.4, 0.254)[axis])
        a, b = ((other, tip) if side else (tip, other) for tip in (damage, center))
        m = api._Move(f"{800 + i:X}", a, b, side, axis)
        moves.append(m)
        pair = m.after if repaired else m.before
        rows.append(_line(m.handle, "WIRE", *pair))
        if not repaired or axis == 0:
            paths.append(_pen(pair))
        elif i == 3:
            paths.append(_pen((*moves[-2].after, other)))
    notes = []
    for x, y in ((-135.0, -55.0), (-50.0, 165.0)):
        u, v = (210.0, 183.0) if y < 0 else (80.0, 177.0)
        loop = [(x, y, 0.0), (x, v, 0.0), (u, v, 0.0), (u, y, 0.0), (x, y, 0.0)]
        for a, b in pairwise(loop):
            rows.append(_line(f"{1000 + len(rows):X}", "NOTES", a, b))
        notes.append(_pen(loop))
    tables = [
        [
            (0, "LAYER"),
            (5, str(i)),
            (330, "8"),
            (100, "AcDbSymbolTableRecord"),
            (100, "AcDbLayerTableRecord"),
            (2, name),
            (70, 0),
            (62, color),
            (6, "Continuous"),
            (370, width),
            (390, "F"),
            (347, "E"),
            (348, "0"),
        ]
        for i, (name, color, width) in enumerate((("WIRE", 4, 25), ("NOTES", 7, 13)), 1)
    ]
    return Obj(rows=rows, tables=tables, moves=tuple(moves), paths=paths, notes=notes)


class _Ref(dict):
    def __init__(self, i, name):
        super().__init__(Name=name, Type=Obj(name="OCG"))
        self.objid = i


def _page(data):
    compressed = zlib.compress(data)
    stream = Obj(
        attrs={
            "Filter": Obj(name="FlateDecode"),
            "Length": len(compressed),
            "DecodeParms": {"Predictor": 1},
        },
        get_rawdata=lambda: compressed,
    )
    layers = [b"DEVICE", b"PINS", b"REF", b"NOTES", b"NET", b"WIRE"]
    props = {f"g{i}": _Ref(i, name) for i, name in enumerate(layers, 1)}
    refs = list(props.values())
    oc = {"OCGs": refs, "D": {"Order": refs.copy(), "OFF": []}}
    style = {"Type": Obj(name="ExtGState"), "CA": 1.0, "ca": 1.0, "BM": Obj(name="Normal")}
    return Obj(
        mediabox=(0, 0, 1191, 842),
        cropbox=(0, 0, 1191, 842),
        rotate=0,
        attrs={},
        resources={"ProcSet": [], "ExtGState": {"GT255": style}, "Properties": props},
        doc=Obj(catalog={"OCProperties": oc}),
        contents=[stream],
    )


def _commands(api, s):
    notes = s.notes + [b"1 70 m 4 70 l S"] * 3
    return b" ".join(
        [
            *api._SETUP,
            b"3 w",
            *(b"/OC /g4 BDC " + line + b" EMC" for line in notes),
            b"4 w /OC /g5 BDC 25 140 m 90 140 l S EMC",
            b"6 w /OC /g6 BDC",
            *s.paths,
            b"EMC 4 w /OC /g3 BDC 34 95 m 62 95 l S EMC Q",
        ]
    )


@pytest.fixture
def case(api, monkeypatch):
    from pdfminer.pdfpage import PDFPage

    samples = {}
    pages = {}

    def sections(data, digest):
        assert digest == _sha(data)
        s = samples[data]
        return {"ENTITIES": s.rows, "TABLES": s.tables}

    monkeypatch.setattr(api.chain, "_binary_sections", sections)
    monkeypatch.setattr(api.chain, "_index", lambda *args: ("A", {}, {}))
    monkeypatch.setattr(PDFPage, "get_pages", lambda stream: pages[stream.read()])

    def build(repaired=False):
        sample = _sample(api, repaired)
        key = str(len(samples)).encode()
        native = b"synthetic" + key
        marker = b"%PDF-MARKER-" + key + b"%%EOF"
        samples[native] = sample
        sample.proof = api.Proof(native, marker, _sha(native), _sha(marker))
        sample.pages = pages[marker] = [_page(_commands(api, sample))]
        sample.stage = "fixed" if repaired else "damaged"
        return sample

    return build


def _inspect(api, s):
    p = s.proof
    return api.inspect(
        p.native,
        p.pdf,
        native_sha256=p.native_sha256,
        pdf_sha256=p.pdf_sha256,
        moves=s.moves,
        stage=s.stage,
    )


def test_complete_synthetic_comparison(api, case):
    a, b, c, d = case(), case(True), case(True), case()
    assert _inspect(api, a)["wire_strokes"] == 194
    assert _inspect(api, b)["wire_strokes"] == 193
    result = api.compare(a.proof, c.proof, b.proof, d.proof, moves=a.moves)
    assert result.pop("max_error_pt") == pytest.approx(0.09561238, abs=1e-8)
    assert result == dict(
        printed_wires=325,
        control_wires=321,
        control_endpoints=642,
        frame_segments=8,
        frame_strokes=2,
        changed_endpoints=4,
        added_joins=1,
        before_strokes=194,
        fixed_strokes=193,
        review_only=True,
        engineering_verified=False,
        write_authorized=False,
    )
    tips = api.tips(a.proof, b.proof, moves=a.moves)
    assert len(tips) == 4 and len({p for p, q in tips}) == 4 and len({q for p, q in tips}) == 1
    assert "synthetic" not in repr(a.proof) and "synthetic" not in repr(result)


@pytest.mark.parametrize(
    "fault",
    [
        "native hash",
        "pdf hash",
        "stage",
        "axis",
        "side",
        "bool",
        "repeated",
        "unplanned",
        "lineage",
        "distance",
        "owner",
        "width",
        "frozen layer",
        "disabled layer",
        "linetype",
        "z",
        "hidden",
        "inventory",
        "frame order",
        "tiny frame gap",
        "frame model extra",
        "wrong end",
    ],
)
def test_reject_unbound_model(api, case, fault):
    s = case()
    m = s.moves[0]
    if fault == "native hash":
        s.proof = replace(s.proof, native_sha256="0" * 64)
    elif fault == "pdf hash":
        s.proof = replace(s.proof, pdf_sha256="0" * 64)
    elif fault == "stage":
        s.stage = "before"
    elif fault == "axis":
        m = replace(m, axis=1)
    elif fault == "side":
        m = replace(m, side=0)
    elif fault == "bool":
        m = replace(m, side=True)
    elif fault == "repeated":
        m = s.moves[1]
    elif fault == "unplanned":
        m = replace(m, handle=s.rows[0][1][1])
    elif fault == "lineage":
        s.stage = "fixed"
    elif fault == "distance":
        m = replace(m, after=(m.after[0], (40.001, 65.0, 0.0)))
    elif fault == "owner":
        s.rows[0][2] = (330, "B")
    elif fault == "width":
        s.tables[0][9] = (370, 13)
    elif fault == "frozen layer":
        s.tables[0][6] = (70, 1)
    elif fault == "disabled layer":
        s.tables[1][7] = (62, -7)
    elif fault == "linetype":
        s.tables[0][8] = (6, "Dashed")
    elif fault == "z":
        s.rows[0][-1] = (31, -0.0)
    elif fault == "hidden":
        s.rows[0].append((60, 1))
    elif fault == "inventory":
        s.rows.pop(1)
    elif fault == "frame order":
        s.rows[-1][-6:] = s.rows[-2][-6:]
    elif fault == "tiny frame gap":
        s.rows[-2][-2] = (21, 165.001)
    elif fault == "frame model extra":
        s.rows[0][4] = (8, "NOTES")
    elif fault == "wrong end":
        s.rows[321][-3] = (11, 39.601)
    s.moves = (m, *s.moves[1:])
    with pytest.raises(ValueError, match="^unverified paper vectors$"):
        _inspect(api, s)


@pytest.mark.parametrize(
    "fault",
    [
        "extent",
        "rotate",
        "crop",
        "pages",
        "opacity",
        "off",
        "ref",
        "duplicated layer",
        "compressed",
        "mask",
        "external resource",
        "external stream",
    ],
)
def test_reject_wrong_page(api, case, fault):
    s = case()
    p = s.pages[0]
    oc = p.doc.catalog["OCProperties"]
    if fault == "extent":
        p.mediabox = (0, 0, 1190, 842)
    elif fault == "rotate":
        p.rotate = 90
    elif fault == "crop":
        p.attrs["CropBox"] = p.mediabox
    elif fault == "pages":
        s.pages.append(p)
    elif fault == "opacity":
        p.resources["ExtGState"]["GT255"]["CA"] = 0.99
    elif fault == "off":
        oc["D"]["OFF"] = [oc["OCGs"][-1]]
    elif fault == "ref":
        oc["D"]["Order"][0] = oc["D"]["Order"][1]
    elif fault == "duplicated layer":
        oc["OCGs"][-1]["Name"] = b"PINS"
    elif fault == "compressed":
        p.contents[0].attrs["Length"] += 1
    elif fault == "mask":
        p.resources["ExtGState"]["GT255"]["SMask"] = 0
    elif fault == "external resource":
        p.resources["XObject"] = {}
    elif fault == "external stream":
        p.contents[0].attrs["F"] = b"external"
    with pytest.raises(ValueError, match="^unverified paper vectors$"):
        _inspect(api, s)


@pytest.mark.parametrize(
    ("token", "change"),
    [
        (b"1 J", b"0 J"),
        (b"1 j", b"0 j"),
        (b"W n", b"W W n"),
        (b"0 0 0 RG", b"1 0 0 RG"),
        (b"6 w", b"5 w"),
        (b"3 w", b"4 w"),
        (b"6 w", b"[1 0] 0 d 6 w"),
        (b"/g6 BDC", b"/g2 BDC"),
        (b"/g5 BDC", b"/g2 BDC"),
        (b"/g3 BDC", b"/g2 BDC"),
        (b"34 95 m 62 95 l S", b""),
        (b"/g6 BDC", b"/g6 BDC EMC /OC /g6 BDC"),
        (b"/g6 BDC", b"/g6 BDC q 1 0 0 1 0 0 cm"),
        (b" l S ", b" l b "),
        (b" l S ", b" l h S "),
        (b" l S ", b" l 1 2 m 3 4 l S "),
        (b"EMC Q", b"EMC Q Q"),
        (b"EMC Q", b"EMC /X Do Q"),
    ],
)
def test_reject_unexpected_pen_commands(api, case, token, change):
    s = case()
    raw = _commands(api, s)
    assert token in raw
    s.pages[0] = _page(raw.replace(token, change, 1))
    with pytest.raises(ValueError, match="^unverified paper vectors$"):
        _inspect(api, s)


@pytest.mark.parametrize(
    "fault",
    [
        "duplicate",
        "extra",
        "missing",
        "split",
        "merge",
        "reversed",
        "restored",
        "unaffected",
        "frame",
        "shift",
        "scale",
        "wrong proof",
        "wrong target",
    ],
)
def test_reject_registration_and_group_changes(api, case, fault):
    a, b, c, d = case(), case(True), case(True), case()
    s = b
    if fault == "duplicate":
        s.paths[1] = s.paths[0]
    elif fault == "extra":
        s.paths.append(s.paths[0])
    elif fault == "missing":
        s.paths.pop()
    elif fault == "split":
        x, y, z = s.paths[-1].split(b" m ")[0], *s.paths[-1].split(b" m ")[1].split(b" l ")[:2]
        s.paths[-1:] = [x + b" m " + y + b" l S", y + b" m " + z + b" l S"]
    elif fault == "merge":
        s.paths[:2] = [s.paths[0][:-2] + b" " + s.paths[1]]
    elif fault == "reversed":
        x, y = s.paths[0].split(b" m ")
        s.paths[0] = y[:-4] + b" m " + x + b" l S"
    elif fault == "restored":
        s = d
        s.paths[0], s.paths[1] = s.paths[1], s.paths[0]
    elif fault == "unaffected":
        s.paths[0], s.paths[1] = s.paths[1], s.paths[0]
    elif fault == "frame":
        s.notes.reverse()
    elif fault == "shift":
        w = s.paths[0].split()
        w[0] = str(int(w[0]) + 3).encode()
        s.paths[0] = b" ".join(w)
    elif fault == "scale":
        for row in s.rows[:321]:
            for index in (6, 9):
                code, x = row[index]
                row[index] = (code, 40 + (x - 40) * 0.9989)
    elif fault == "wrong proof":
        s = b
        b.proof = a.proof
    elif fault == "wrong target":
        a.moves = (*a.moves[:-1], a.moves[1])
    s.pages[0] = _page(_commands(api, s))
    if fault in ("unaffected", "reversed", "frame"):
        # Even matching fixed/clean inventories cannot authorize a new pen order.
        c.pages[0] = s.pages[0]
        assert _inspect(api, b)["wire_strokes"] == 193
    with pytest.raises(ValueError, match="^unverified paper vector comparison$"):
        api.compare(a.proof, c.proof, b.proof, d.proof, moves=a.moves)
    if fault != "restored":
        with pytest.raises(ValueError, match="^unverified paper tips$"):
            api.tips(a.proof, b.proof, moves=a.moves)
