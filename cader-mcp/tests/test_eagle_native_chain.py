"""Raw ownership, not the normalized ezdxf graph, controls repair review."""

import importlib
import math
import struct
from hashlib import sha256
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_native_chain")


def _table(name, handle, entries, native, *tail):
    sub = 2 if native and name == "BLOCK_RECORD" else 0
    return [
        [
            (0, "TABLE"),
            (2, name),
            (5, handle),
            (330, "0"),
            (100, "AcDbSymbolTable"),
            (70, len(entries) - sub),
            *tail,
        ],
        *entries,
        [(0, "ENDTAB")],
    ]


def _row(kind, handle, owner, *payload):
    return [(0, kind), (5, handle), (330, owner), (100, "AcDbEntity"), (8, "0"), *payload]


def _example(native):
    # Two coincident references with identical text. Swapping children or
    # redirecting the physical owner must still fail before normalization.
    rows = [
        [
            (0, "SECTION"),
            (2, "HEADER"),
            (9, "$ACADVER"),
            (1, "AC1032"),
            (9, "$INSUNITS"),
            (70, 4),
            (9, "$HANDSEED"),
            (5, "FFF"),
            (9, "$TDINDWG"),
            (40, 1.0),
            (9, "$TDUSRTIMER"),
            (40, 2.0),
        ],
        [(0, "ENDSEC")],
        [(0, "SECTION"), (2, "CLASSES")],
        [(0, "ENDSEC")],
        [(0, "SECTION"), (2, "TABLES")],
        *_table("STYLE", "1", [[(0, "STYLE"), (5, "11"), (330, "1")]], native),
        *_table(
            "DIMSTYLE",
            "2",
            [[(0, "DIMSTYLE"), (105, "22"), (330, "2")]],
            native,
            (100, "AcDbDimStyleTable"),
            (71, 1),
            (340, "22"),
        ),
    ]
    records, blocks = [], []
    for h, name, layout in (
        ("A", "*Model_Space", "AA"),
        ("B", "*Paper_Space", "BB"),
        ("C", "Unit", "0"),
    ):
        links = (
            [(102, "{BLKREFS"), (331, "D"), (331, "E"), (102, "}")] if native and h == "C" else []
        )
        records.append(
            [
                (0, "BLOCK_RECORD"),
                (5, h),
                (330, "3"),
                (100, "AcDbSymbolTableRecord"),
                (100, "AcDbBlockTableRecord"),
                (2, name),
                (340, layout),
                *links,
                (70, 0),
                (280, 1),
                (281, 0),
            ]
        )
        blocks.extend(
            [
                _row("BLOCK", h + "1", h, (100, "AcDbBlockBegin"), (2, name), (3, name)),
                _row("ENDBLK", h + "2", h, (100, "AcDbBlockEnd")),
            ]
        )
    rows.extend(
        [
            *_table("BLOCK_RECORD", "3", records, native),
            [(0, "ENDSEC")],
            [(0, "SECTION"), (2, "BLOCKS")],
            *blocks,
            [(0, "ENDSEC")],
            [(0, "SECTION"), (2, "ENTITIES")],
        ]
    )
    for parent in ("D", "E"):
        at = [(10, 0.0), (20, 2.0), (30, 0.0)]
        flags = (
            [(280, 0), (2, "REF"), (70, 1), (280, 0)]
            if native
            else [(2, "REF"), (70, 1), (71, 1), (72, 0)]
        )
        rows.extend(
            [
                _row(
                    "INSERT",
                    parent,
                    "A",
                    (100, "AcDbBlockReference"),
                    (66, 1),
                    (2, "Unit"),
                    *at,
                    (41, -1.0),
                    (50, 90.0),
                ),
                _row(
                    "ATTRIB",
                    parent + "1",
                    parent if native else "A",
                    (100, "AcDbText"),
                    *at,
                    (40, 1.0),
                    (1, "PRIVATE"),
                    (100, "AcDbAttribute"),
                    *flags,
                ),
                _row("SEQEND", parent + "2", parent),
            ]
        )
    rows.extend(
        [
            [(0, "ENDSEC")],
            [(0, "SECTION"), (2, "OBJECTS")],
            [(0, "LAYOUT"), (5, "AA"), (330, "777"), (100, "AcDbLayout"), (330, "A")],
            [(0, "LAYOUT"), (5, "BB"), (330, "777"), (100, "AcDbLayout"), (330, "B")],
            [(0, "ENDSEC")],
        ]
    )
    if native:
        rows.extend([[(0, "SECTION"), (2, "ACDSDATA"), (70, 2), (71, 8)], [(0, "ENDSEC")]])
    return [*rows, [(0, "EOF")]]


def _pack(rows, native):
    if not native:
        return "".join(f"{k:3d}\r\n{v}\r\n" for row in rows for k, v in row).encode()
    out = bytearray(b"AutoCAD Binary DXF\r\n\x1a\0")
    for row in rows:
        for k, v in row:
            out.extend(struct.pack("<H", k))
            if k in (66, 70, 71, 72, 280, 281):
                out.extend(struct.pack("<h", v))
            elif k in (10, 20, 30, 40, 41, 50):
                out.extend(struct.pack("<d", v))
            else:
                out.extend(v.encode() + b"\0")
    return bytes(out)


def _feed(review, data, native):
    review.check(data, sha256(data).hexdigest(), native=native)


def _ready(api):
    review = api.ChainReview()
    for _ in range(2):
        _feed(review, _pack(_example(False), False), False)
    return review


def test_ten_exports_after_both_sources(api):
    pytest.importorskip("ezdxf")
    review = _ready(api)
    data = _pack(_example(True), True)
    for _ in range(10):
        _feed(review, data, True)
    assert review.finish() == 2
    with pytest.raises(ValueError, match="unverified raw"):
        _feed(review, data, True)
    with pytest.raises(ValueError, match="incomplete raw"):
        review.finish()


@pytest.mark.parametrize("mode", ["early", "too_few", "extra", "digest", "wrong_format", "bytes"])
def test_incomplete_or_wrong_stage(api, mode):
    review = api.ChainReview()
    data = _pack(_example(False), False)
    if mode == "too_few":
        with pytest.raises(ValueError, match="incomplete raw"):
            _ready(api).finish()
        return
    with pytest.raises(ValueError, match="^unverified raw reference chain$"):
        if mode == "early":
            _feed(review, _pack(_example(True), True), True)
        elif mode == "bytes":
            _feed(review, bytearray(data), False)
        elif mode == "digest":
            review.check(data, "0" * 64, native=False)
        elif mode == "extra":
            _feed(_ready(api), data, False)
        else:
            _feed(review, _pack(_example(True), True), False)


def _mutate(rows, fault):
    insert, peer = [r for r in rows if r[0][1] == "INSERT"]
    a, b = [r for r in rows if r[0][1] == "ATTRIB"]
    end = next(r for r in rows if r[0][1] == "SEQEND")
    layout = next(r for r in rows if r[0][1] == "LAYOUT")
    block = next(r for r in rows if r[0][1] == "BLOCK_RECORD" and (5, "C") in r)
    match fault:
        case "owner":
            a[2] = (330, "E")
        case "seq_owner":
            end[2] = (330, "E")
        case "duplicate_owner":
            a.insert(3, a[2])
        case "swapped":
            a[1], b[1] = b[1], a[1]
        case "same_handle":
            a[1] = b[1]
        case "table_collision":
            a[1] = (5, "11")
        case "child_orphan":
            rows.remove(insert)
        case "missing":
            rows.remove(end)
        case "second_child":
            rows.insert(rows.index(end), [*a[:1], (5, "F"), *a[2:]])
        case "reordered":
            rows.remove(end)
            rows.insert(rows.index(a), end)
        case "wrong_space":
            insert[2] = (330, "B")
        case "foreign_layout":
            layout[-1] = (330, "B")
        case "insert_flag":
            insert[6] = (66, 0)
        case "no_end":
            rows.pop()
        case "extra_end":
            rows.append([(0, "EOF")])
        case "split_section":
            rows.insert(rows.index(peer), [(0, "ENDSEC")])
        case "units":
            rows[0][5] = (70, 1)
        case "duplicate_version":
            rows[0].extend(rows[0][2:4])
        case "text":
            a[10] = (1, "OTHER")
        case "invisible":
            a[a.index((70, 1))] = (70, 0)
        case "height":
            a[9] = (40, math.nextafter(1.0, 2))
        case "nonfinite":
            a[9] = (40, math.nan)
        case "signed_zero":
            a[6] = (10, -0.0)
        case "angle":
            insert[-1] = (50, 180.0)
        case "reflect":
            insert.pop(-2)
        case "tag":
            a[a.index((2, "REF"))] = (2, "OTHER")
        case "layer":
            a[4] = (8, "OTHER")
        case "subclass":
            a[11] = (100, "AcDbText")
        case "unbound_name":
            insert[7] = (2, "OTHER")
        case "source_owner":
            a[2] = (330, "D")
        case "ascii_slot":
            a[-2] = (71, 0)
        case "lost_first":
            a.pop(12)
        case "lost_second":
            a.pop()
        case "first":
            a[12] = (280, 1)
        case "second":
            a[-1] = (280, 1)
        case "wrong_order":
            a[12], a[13] = a[13], a[12]
        case "reverse":
            block[block.index((331, "E"))] = (331, "F")
        case "extra_ref":
            block.insert(block.index((102, "}")), (331, "F"))
        case "previous_owner":
            a[2] = (330, "A")
        case "extra_byte" | "truncated":
            pass
        case _:
            raise AssertionError(fault)


@pytest.mark.parametrize("native", [False, True])
@pytest.mark.parametrize(
    "fault",
    [
        "owner",
        "seq_owner",
        "duplicate_owner",
        "swapped",
        "same_handle",
        "table_collision",
        "child_orphan",
        "missing",
        "second_child",
        "reordered",
        "wrong_space",
        "foreign_layout",
        "insert_flag",
        "no_end",
        "extra_end",
        "split_section",
        "units",
        "duplicate_version",
        "text",
        "invisible",
        "height",
        "nonfinite",
        "signed_zero",
        "angle",
        "reflect",
        "tag",
        "layer",
        "subclass",
        "unbound_name",
        "extra_byte",
        "truncated",
    ],
)
def test_no_replacement_even_with_a_fresh_digest(api, native, fault):
    if native:
        pytest.importorskip("ezdxf")
    review = _ready(api) if native else api.ChainReview()
    if not native:
        _feed(review, _pack(_example(False), False), False)
    rows = _example(native)
    _mutate(rows, fault)
    raw = _pack(rows, native)
    if fault == "extra_byte":
        raw += b"\0"
    if fault == "truncated":
        raw = raw[:-8]
    with pytest.raises(ValueError, match="^unverified raw reference chain$"):
        _feed(review, raw, native)
    with pytest.raises(ValueError, match="incomplete raw"):
        review.finish()


@pytest.mark.parametrize(
    "fault",
    [
        "source_owner",
        "ascii_slot",
        "lost_first",
        "lost_second",
        "first",
        "second",
        "wrong_order",
        "reverse",
        "extra_ref",
        "previous_owner",
    ],
)
def test_distinct_writer_conventions(api, fault):
    native = fault not in ("source_owner", "ascii_slot")
    if native:
        pytest.importorskip("ezdxf")
    rows = _example(native)
    _mutate(rows, fault)
    review = _ready(api) if native else api.ChainReview()
    with pytest.raises(ValueError, match="^unverified raw reference chain$"):
        _feed(review, _pack(rows, native), native)
