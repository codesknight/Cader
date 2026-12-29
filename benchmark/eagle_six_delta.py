"""Exact LINE changes and ordered object comparisons for the six-terminal study.

All objects are local, disposable ezdxf documents. No file, CAD or caller-supplied
edit interface. The comparison covers the enumerated records, not a DXF database.
"""

import math
from dataclasses import dataclass

from cader_mcp.native_dwg import _rows
from ezdxf.lldxf.tagger import ascii_tags_loader
from ezdxf.lldxf.tags import group_tags
from ezdxf.lldxf.tagwriter import TagCollector
from walrus_sheet import D, require


def _number(value):
    require(
        type(value) in (float, int) and math.isfinite(value),
        "finite coordinate required",
    )
    return float(value).hex()


def _point(value):
    require(type(value) is list and len(value) == 3, "expected XYZ")
    return tuple(map(_number, value))


def _ends(points):
    require(type(points) is list and len(points) == 2, "two endpoints required")
    return tuple(map(_point, points))


def _xyz(p):
    x, y = p
    return [float(x), float(y), 0.0]


@dataclass(frozen=True)
class _Move:
    handle: str
    before: tuple
    after: tuple
    side: int
    axis: int

    def reverse(self):
        return _Move(self.handle, self.after, self.before, self.side, self.axis)

    def check(self, plan):
        require(
            type(plan) is dict
            and plan.keys() == {"handle", "expected", "endpoint"}
            and type(plan["handle"]) is str
            and plan["handle"] == self.handle
            and _ends(plan["expected"]) == _ends([list(v) for v in self.before]),
            "unbound starting line",
        )
        endpoint = plan["endpoint"]
        name = ("start", "end")[self.side]
        require(
            type(endpoint) is dict
            and endpoint.keys() == {name}
            and _point(endpoint[name]) == _point(list(self.after[self.side])),
            "unexpected destination",
        )


def movements(handles, old, new, edits):
    """Derive the only allowed tag changes from both XML inventories."""
    require(
        len(old) == len(new) == len(handles) == len(set(handles))
        and all(type(h) is str and h for h in handles)
        and len(edits) == 4
        and all(type(i) is int for i in edits)
        and list(edits)
        == [i for i, (a, b) in enumerate(zip(old, new, strict=True)) if a != b],
        "unexpected change inventory",
    )
    moves = []
    destinations = set()
    directions = set()
    distances = []
    for i, (key, prior, goal) in edits.items():
        require(key in {"x1", "x2", "y1", "y2"}, "not a planar coordinate")
        side, axis = int(key[1]) - 1, "xy".index(key[0])
        before = [_xyz(point) for point in old[i]]
        after = [_xyz(point) for point in new[i]]
        expected = [p.copy() for p in before]
        expected[side][axis] = float(goal)
        start = old[i][side][axis]
        finish = new[i][side][axis]
        opposite = old[i][1 - side][axis]
        require(
            start == D(prior)
            and finish == D(goal)
            and old[i][side][1 - axis] == old[i][1 - side][1 - axis]
            and new[i][1 - side] == old[i][1 - side]
            and new[i][side][1 - axis] == old[i][side][1 - axis]
            and (start - opposite) * (finish - start) > 0
            and _ends(expected) == _ends(after)
            and _ends(before) != _ends(after),
            "different span or endpoint",
        )
        directions.add((axis, finish > start))
        distances.append(abs(start - finish))
        destinations.add(new[i][side])
        moves.append(
            _Move(
                handles[i],
                tuple(map(tuple, before)),
                tuple(map(tuple, after)),
                side,
                axis,
            )
        )
    require(
        len(destinations) == 1
        and len(directions) == 4
        and sorted(distances) == [D(".254")] * 2 + [D(".4")] * 2
        and {(m.axis, m.side) for m in moves} == {(0, 0), (0, 1), (1, 0), (1, 1)},
        "different branch",
    )
    return tuple(moves)


def check_plan(moves, plans):
    require(type(plans) is list and len(moves) == len(plans) == 4, "incomplete plan")
    for move, plan in zip(moves, plans, strict=True):
        move.check(plan)


def apply(doc, moves):
    """Precheck the whole batch, then edit a disposable copy. Return the inverse."""
    lines = []
    require(len({m.handle for m in moves}) == len(moves), "repeated line")
    for move in moves:
        e = doc.entitydb.get(move.handle)
        require(
            e is not None
            and e.is_alive
            and e.dxftype() == "LINE"
            and e.dxf.handle == move.handle
            and e.dxf.layer == "WIRE"
            and e.dxf.owner == doc.modelspace().layout_key
            and _ends([list(e.dxf.start), list(e.dxf.end)])
            == _ends([list(v) for v in move.before]),
            "stale endpoint binding",
        )
        lines.append(e)
    for move, line in zip(moves, lines, strict=True):
        setattr(line.dxf, ("start", "end")[move.side], move.after[move.side])
    return tuple(m.reverse() for m in moves)


def _tags(e):
    collector = TagCollector(dxfversion=e.doc.dxfversion, optional=True)
    e.export_dxf(collector)
    # Do not mask a one-bit drift or signed zero with a geometry tolerance.
    return tuple((k, v.hex() if type(v) is float else v) for k, v in collector.tags)


def _parents(doc, *, initial):
    """Track raw creator ownership and the reloaded ezdxf chain separately."""
    relations = []
    for e in doc.modelspace().query("INSERT"):
        children = e.attribs
        end = e.seqend
        require(
            len(children) == 1
            and children[0].dxftype() == "ATTRIB"
            and end is not None
            and end.dxftype() == "SEQEND"
            and e.dxf.owner == doc.modelspace().layout_key
            and all(
                child.is_alive and doc.entitydb.get(child.dxf.handle) is child
                for child in (e, *children, end)
            ),
            "invalid reference chain",
        )
        attr = children[0]
        owners = e.dxf.owner, e.dxf.handle
        require(
            (attr.dxf.owner, end.dxf.owner) == (owners if initial else owners[::-1]),
            "unexpected ownership",
        )
        relations.append((e.dxf.handle, attr.dxf.handle, end.dxf.handle))
    require(
        len({h for row in relations for h in row}) == 3 * len(relations),
        "reused chain identity",
    )
    return tuple(relations)


def check_stream(stream, links, layout, *, initial):
    """Check the physical owner tags before the reader normalizes them.

    Only for the local writer, with exactly one ATTRIB on each INSERT.
    Matching the reloaded graph alone misses substitutions of group 330.
    """

    def field(row, code):
        (value,) = (v for k, v in row if k == code)
        return value

    groups = group_tags(ascii_tags_loader(stream))
    observed = []
    for group in groups:
        kind = group[0].value
        require(kind not in ("ATTRIB", "SEQEND"), "orphan child")
        if kind != "INSERT":
            continue
        require(
            field(group, 330) == layout and field(group, 66).strip() == "1",
            "different insert",
        )
        parent = field(group, 5)
        child = next(groups, None)
        end = next(groups, None)
        require(
            child and child[0].value == "ATTRIB" and end and end[0].value == "SEQEND",
            "missing child or terminator",
        )
        owners = layout, parent
        require(
            (field(child, 330), field(end, 330))
            == (owners if initial else owners[::-1]),
            "different serialized owners",
        )
        observed.append((parent, field(child, 5), field(end, 5)))
    require(tuple(observed) == links, "serialized parent mismatch")


def _support(doc):
    return (
        doc.dxfversion,
        doc.units,
        tuple(
            doc.header[name]
            for name in (
                "$ATTMODE",
                "$QTEXTMODE",
                "$FILLMODE",
                "$MIRRTEXT",
                "$PDMODE",
                "$PDSIZE",
                "$LTSCALE",
                "$LWDISPLAY",
                "$INSBASE",
            )
        ),
        tuple(_tags(e) for e in doc.layers),
        tuple(_tags(e) for e in doc.linetypes),
        tuple(_tags(e) for e in doc.styles),
        tuple(
            (_tags(b.block_record), _tags(b.block), _tags(b.endblk)) for b in doc.blocks
        ),
        _parents(doc, initial=False),
    )


@dataclass(frozen=True)
class Frame:
    support: tuple
    rows: dict


def capture(doc):
    """Capture ordered graphical entities. INSERT tags include their SEQEND."""
    rows = {}
    for e in _rows(doc):
        h = e.dxf.handle
        require(
            h and h not in rows and doc.entitydb.get(h) is e,
            "unowned or duplicate entity",
        )
        rows[h] = _tags(e)
    return Frame(_support(doc), rows)


def compare(left, right, moves):
    require(
        left.support == right.support and tuple(left.rows) == tuple(right.rows),
        "different support records or order",
    )
    expected = {m.handle: m for m in moves}
    changed = {k for k, v in left.rows.items() if v != right.rows[k]}
    require(
        len(expected) == len(moves) and changed == expected.keys(),
        "unexpected object delta",
    )
    for h, m in expected.items():
        code = 10 * (1 + m.axis) + m.side
        actual = [
            (a, b) for a, b in zip(left.rows[h], right.rows[h], strict=True) if a != b
        ]
        require(
            left.rows[h][0] == (0, "LINE")
            and actual
            == [
                (
                    (code, _number(m.before[m.side][m.axis])),
                    (code, _number(m.after[m.side][m.axis])),
                )
            ],
            "unexpected tag delta",
        )
    return len(changed)
