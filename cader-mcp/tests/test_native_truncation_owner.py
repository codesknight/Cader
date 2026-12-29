"""Synthetic DXFOUT prefixes. A location is never a usable drawing."""

import pytest
from test_native_truncation import SURVEY, _prefix

from cader_mcp import native_truncation as location

CORE = {"LINE", "INSERT", "ATTRIB"}
_REACTORS = [(102, "{ACAD_REACTORS"), (330, "E"), (330, "F"), (102, "}")]
_EXTENSION = [(102, "{ACAD_XDICTIONARY"), (360, "D"), (102, "}")]


def _entity(kind, handle, owner, *extra):
    return [(0, kind), (5, handle), (330, owner), (100, "AcDbEntity"), (8, "synthetic"), *extra]


def _ref(owner="1"):
    return _entity(
        "INSERT",
        "801",
        owner,
        (100, "AcDbBlockReference"),
        (66, 1),
        (2, "private"),
        (10, 0.0),
        (20, 0.0),
    )


def _hatch(owner="1", count=1):
    # Do not depend on a fixed offset for AcDbHatch or assume 330 means owner.
    boundary = [
        (92, 2),
        (72, 0),
        (73, 1),
        (93, 3),
        (10, 0.0),
        (20, 0.0),
        (10, 1.0),
        (20, 0.0),
        (10, 1.0),
        (20, 1.0),
        (97, 1),
        (330, "41"),
    ]
    return _entity(
        "HATCH",
        "42",
        owner,
        (62, 2),
        (100, "AcDbHatch"),
        (71, 1),
        (91, count),
        *(boundary * count),
        (75, 0),
    )


def _reject(rows, survey=SURVEY):
    capture = {}
    assert location._locate(rows, survey, CORE, capture) is None
    assert capture == {}


@pytest.mark.parametrize(
    "group", [_REACTORS, _EXTENSION, _REACTORS + _EXTENSION, _EXTENSION + _REACTORS]
)
def test_control_groups_precede_the_owner(group):
    rows = _prefix()
    rows[-3] = _entity("LINE", "41", "1", (100, "AcDbLine"))
    rows[-3][2:2] = group
    capture = {}
    result = location._locate(rows, SURVEY, CORE, capture)
    assert result == location._locate(_prefix(), SURVEY, CORE)
    assert capture["prefix"] == [("41", "LINE"), ("42", "OTHER")]


@pytest.mark.parametrize(
    "group",
    [
        [(330, "1")],
        [(330, "3")],
        _REACTORS * 2,
        _REACTORS[:-1],
        [_REACTORS[0], _REACTORS[-1]],
        [_REACTORS[0], (330, "0"), _REACTORS[-1]],
        [(102, "{OTHER"), (330, "1"), (102, "}")],
        [_EXTENSION[0], (330, "1"), _EXTENSION[-1]],
        [_EXTENSION[0], (360, "1"), (360, "2"), _EXTENSION[-1]],
        [(100, "AcDbEntity")],
    ],
)
def test_ambiguous_preamble_cannot_be_flattened(group):
    rows = _prefix()
    rows[-3] = _entity("LINE", "41", "1")
    rows[-3][2:2] = group
    _reject(rows)


@pytest.mark.parametrize(
    "index,replacement",
    [
        (-7, _entity("LINE", "32", "ABC")),
        (-7, _entity("LINE", "32", "1")),
        (-2, _entity("HATCH", "42", "ABC")),
        (-2, _entity("HATCH", "42", "3")),
        (-3, _entity("LINE", "41", "2", (330, "1"))),
        (-3, _entity("LINE", "41", "1", *_REACTORS)),
        (-3, _entity("LINE", "41", "1", (100, "AcDbEntity"))),
        (-3, [(0, "LINE"), (5, "41"), (330, "2"), (330, "1")]),
        (-3, [(0, "LINE"), (5, "41"), (100, "AcDbEntity"), (330, "1")]),
        (-3, [(0, "LINE"), (5, "41"), (330, "1"), (100, "AcDbLine")]),
        (-3, [(0, "LINE"), (330, "1"), (5, "41")]),
        (-2, [(0, "HATCH"), (5, "42"), (330, "1"), (71, 1)]),
        (-2, _entity("HATCH", "42", "1", (100, "AcDbHatch"), (71, 1))),
    ],
)
def test_misplaced_owner_or_wrong_scope_even_for_non_core(index, replacement):
    rows = _prefix()
    rows[index] = replacement
    _reject(rows)


@pytest.mark.parametrize("owner, count", [("1", 1), ("1", 2), ("2", 1)])
def test_hatch_boundary_sources_do_not_determine_space(owner, count):
    rows = _prefix()
    rows[-2] = _hatch(owner, count)
    rows[-2][2:2] = _REACTORS
    capture = {}
    assert location._locate(rows, SURVEY, CORE, capture) == location._locate(
        _prefix(), SURVEY, CORE
    )
    assert capture["prefix"] == [("41", "LINE")] + ([("42", "OTHER")] if owner == "1" else [])


@pytest.mark.parametrize(
    "code, replacement",
    [
        (71, [(71, 0)]),
        (91, [(91, 2)]),
        (92, []),
        (97, []),
        (97, [(97, 2)]),
        (97, [(97, 0), (97, 1)]),
        (97, [(330, "A"), (97, 1)]),
        (330, []),
        (330, [(330, "0")]),
        (330, [(330, "A"), (330, "B")]),
        (75, []),
        (75, [(75, 0), (330, "1")]),
    ],
)
def test_hatch_rejects_unbound_list_or_trailing_owner(code, replacement):
    rows = _prefix()
    rows[-2] = _hatch()
    index = next(i for i, (c, _) in enumerate(rows[-2]) if c == code and i > 2)
    rows[-2][index : index + 1] = replacement
    _reject(rows)


def test_hatch_requires_actual_sources_with_no_controls_before_the_subclass():
    rows = _prefix()
    rows[-2] = _hatch()
    rows[-2][-3:-1] = [(97, 0)]
    _reject(rows)
    rows[-2] = _hatch()
    rows[-2].insert(rows[-2].index((100, "AcDbHatch")), (71, 0))
    _reject(rows)


_ATTR = _entity("ATTRIB", "802", "801")
_END = _entity("SEQEND", "803", "801")
_POLY = _entity("POLYLINE", "804", "1")
_VERTEX = _entity("VERTEX", "805", "804")
_STOP = _entity("SEQEND", "806", "804")
_WITH_REF = {**SURVEY, "801": "INSERT"}


@pytest.mark.parametrize("flag", [[], [(66, 1)]])
def test_nonempty_adjacent_chains_publish_only_roots(flag):
    rows = _prefix()
    rows[-1:-1] = [
        _ref(),
        _ATTR,
        _entity("ATTRIB", "807", "801"),
        _END,
        _POLY + flag,
        _VERTEX,
        _STOP,
    ]
    capture = {}
    result = location._locate(rows, _WITH_REF, CORE, capture)
    assert result["matched_before_break"] == 2
    assert capture["prefix"] == [
        ("41", "LINE"),
        ("42", "OTHER"),
        ("801", "INSERT"),
        ("804", "OTHER"),
    ]
    _reject(rows, {**_WITH_REF, "802": "ATTRIB"})


@pytest.mark.parametrize(
    "sequence",
    [
        [_ATTR],
        [_END],
        [_VERTEX],
        [_ref(), _END],
        [_POLY, _STOP],
        [_ref(), _ATTR],
        [_POLY, _VERTEX],
        [_ref(), _POLY, _VERTEX, _STOP, _ATTR, _END],
        [_ref(), _entity("ATTRIB", "802", "1"), _END],
        [_ref(), _ATTR, _entity("SEQEND", "803", "1")],
        [_ref(), _entity("VERTEX", "802", "801"), _END],
        [_POLY, _entity("ATTRIB", "805", "804"), _STOP],
        [_POLY + [(66, 0)], _VERTEX, _STOP],
        [_ref() + [(66, 1)], _ATTR, _END],
        [[(c, 0 if c == 66 else v) for c, v in _ref()], _ATTR, _END],
        [[(c, 2 if c == 66 else v) for c, v in _ref()], _ATTR, _END],
        [_ref(), _ATTR + [(66, 1)], _END],
    ],
)
def test_orphan_empty_interleaved_or_unfinished_sequence(sequence):
    rows = _prefix()
    rows[-1:-1] = sequence
    _reject(rows, _WITH_REF)


def test_child_sequence_cannot_cross_endblk():
    rows = _prefix()
    rows[-6:-6] = [_ref("3"), _ATTR, _END]
    assert location._locate(rows, SURVEY, CORE) == location._locate(_prefix(), SURVEY, CORE)
    rows[-6], rows[-7] = rows[-7], rows[-6]
    _reject(rows)


def test_binary_association_and_sequence_are_checked_before_publication():
    pytest.importorskip("ezdxf")
    from ezdxf.lldxf import types

    from cader_mcp import native_snapshot_bytes as wire

    rows = _prefix()
    rows[-2] = _hatch()
    rows[-1:-1] = [_ref(), _ATTR, _END]
    capture = {}
    for valid in (True, False):
        data = wire._MAGIC + b"".join(wire._encoded(row, types) for row in rows)
        assert data.endswith(location._END)
        result = location._locate(location._rows(data), _WITH_REF, CORE, capture)
        if valid:
            assert result["matched_before_break"] == 2
            assert capture["prefix"] == [("41", "LINE"), ("42", "OTHER"), ("801", "INSERT")]
            capture.clear()
            rows.pop(-2)
        else:
            assert result is None and capture == {}
