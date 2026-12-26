"""Local symbol evidence, independent of block names, identifiers and text.

Matching a drawing convention does not establish a part number, a pin layout,
or a safe connection. This module only issues category suggestions.
"""

import hashlib
import json
import math
import re
from collections import defaultdict
from dataclasses import dataclass


class _Unsupported(ValueError):
    pass


def _parts(entities, stack, budget):
    """Keep filled solids and circular geometry distinct from straight strokes."""
    for e in entities:
        budget[0] -= 1
        if budget[0] < 0:
            raise _Unsupported
        kind = e.dxftype()
        if kind in ("TEXT", "MTEXT", "ATTDEF", "ATTRIB", "POINT"):
            continue
        if e.dxf.get("invisible", 0):
            raise _Unsupported
        if kind == "LINE":
            if e.dxf.start == e.dxf.end:
                # Closed legacy symbols often repeat a corner. Preserve its place
                # and multiplicity without inventing a conducting segment.
                yield "marker", (e.dxf.start,), 0.0
            else:
                yield "line", (e.dxf.start, e.dxf.end), 0.0
        elif kind in ("CIRCLE", "ARC"):
            axis = e.dxf.extrusion
            if axis.x or axis.y or not axis.z or not 0 < e.dxf.radius < math.inf:
                raise _Unsupported
            center = e.ocs().to_wcs(e.dxf.center)
            if kind == "CIRCLE":
                yield "circle", (center,), e.dxf.radius
            else:
                start = e.dxf.start_angle
                sweep = (e.dxf.end_angle - start) % 360
                if not sweep:
                    raise _Unsupported
                yield "arc", tuple(e.vertices([start, start + sweep / 2, start + sweep])), 0.0
        elif kind == "SOLID":
            yield "solid", tuple(e.wcs_vertices(close=False)), 0.0
        elif kind in ("LWPOLYLINE", "POLYLINE"):
            if kind == "POLYLINE" and not e.is_2d_polyline:
                raise _Unsupported
            if len(e) < 2 or len(e) > budget[0]:
                raise _Unsupported
            # ezdxf omits some degenerate segments during decomposition.
            parts = list(e.virtual_entities())
            if len(parts) != len(e) - 1 + int(e.is_closed):
                raise _Unsupported
            yield from _parts(parts, stack, budget)
        elif kind == "INSERT":
            block = e.block()
            if (
                block is None
                or block.block.dxf.flags & 12
                or e.dxf.row_count != 1
                or e.dxf.column_count != 1
                or block.name in stack
                or len(stack) >= 5
            ):
                raise _Unsupported

            def reject(entity, reason):
                raise _Unsupported

            yield from _parts(
                e.virtual_entities(skipped_entity_callback=reject), stack | {block.name}, budget
            )
        else:
            raise _Unsupported


def _outline(parts):
    """A rotation and uniform-scale invariant multiset, preserving mirror handedness."""
    if sum(kind != "marker" for kind, _, _ in parts) < 2:
        return None
    points = [p for _, coords, _ in parts for p in coords]
    if any(p.z != points[0].z or not all(map(math.isfinite, p)) for p in points):
        return None
    origin = complex(
        math.fsum(p.x for p in points) / len(points),
        math.fsum(p.y for p in points) / len(points),
    )
    vectors = {complex(p.x, p.y) - origin for p in points}
    radius = max(map(abs, vectors))
    if not 0 < radius < math.inf:
        return None
    # Try all equally distant anchors to avoid using input entity order for symmetry.
    anchors = [v for v in vectors if abs(v) >= radius * (1 - 1e-8)]
    if len(anchors) > 32:
        return None

    def encode(anchor):
        def xy(p):
            v = (complex(p.x, p.y) - origin) / anchor
            return round(v.real * 100000), round(v.imag * 100000)

        for kind, coords, r in parts:
            seq = tuple(map(xy, coords))
            if kind == "solid":
                seq = min(s[i:] + s[:i] for s in (seq, seq[::-1]) for i in range(len(s)))
            else:
                seq = min(seq, seq[::-1])
            yield kind, seq, round(r / radius * 100000)

    canonical = min(sorted(encode(v)) for v in anchors)
    return hashlib.sha256(json.dumps(canonical, separators=(",", ":")).encode()).hexdigest()


def outline_key(entities):
    """Return no match when any required part of a prototype cannot be projected."""
    try:
        return _outline(list(_parts(entities, set(), [512])))
    except (ValueError, ArithmeticError):
        return None


@dataclass(frozen=True)
class Prototype:
    family: str
    category: str
    outline: str


class EquipmentIndex:
    """Explicitly labelled prototypes. Repeated inserts do not add independent votes."""

    def __init__(self, prototypes):
        self._sources = defaultdict(lambda: defaultdict(set))
        for item in prototypes:
            if not all(
                isinstance(s, str) and s.strip() == s and s.isprintable() and s
                for s in (item.family, item.category, item.outline)
            ) or not re.fullmatch("[0-9a-f]{64}", item.outline):
                raise ValueError("invalid symbol evidence")
            self._sources[item.outline][item.category].add(item.family.casefold())

    def identify(self, entities, *, family):
        return self.identify_outline(outline_key(entities), family=family)

    def identify_pair(self, instance, definition, *, family):
        """A definition-only match can be useful to a reviewer, never to authorize a repair."""
        observed = self.identify_outline(instance, family=family)
        if observed["status"] in ("conflict", "unsupported") or definition == instance:
            return observed
        template = self.identify_outline(definition, family=family)
        if template["status"] == "conflict":
            return template
        if template["status"] == "suggested":
            if observed["status"] == "unmatched":
                return {**template, "status": "definition_only"}
            if observed["category"] != template["category"]:
                return {"status": "conflict", "categories": 2}
        return observed

    def identify_outline(self, key, *, family):
        """Evaluate an already frozen query outline without reading the source labels."""
        if not isinstance(family, str) or not family.strip() or family.strip() != family:
            raise ValueError("explicit query family required")
        family = family.casefold()
        if key is None:
            return {"status": "unsupported"}
        sources = self._sources.get(key, {})
        options = {k: s - {family} for k, s in sources.items() if s - {family}}
        if not options:
            return {"status": "unmatched"}
        if len(options) != 1:
            return {"status": "conflict", "categories": len(options)}
        category, evidence = next(iter(options.items()))
        return dict(status="suggested", category=category, supporting_families=len(evidence))


def check_equipment(doc, references, spec, issues):
    """Compare named INSERTs to a separately labelled, cross-family symbol index."""
    if (
        references is None
        or not isinstance(spec, dict)
        or set(spec) != {"family", "prototypes", "expected"}
        or not isinstance(spec["prototypes"], list)
        or not spec["prototypes"]
        or not isinstance(spec["expected"], dict)
        or not spec["expected"]
    ):
        raise ValueError("expected named equipment and cross-family prototypes")
    expected = spec["expected"]
    if not all(
        isinstance(v, str) and v and v.isprintable() and v.strip() == v
        for v in [spec["family"], *expected.keys(), *expected.values()]
    ):
        raise ValueError("invalid equipment reference")
    prototypes = []
    for row in spec["prototypes"]:
        if not isinstance(row, dict) or set(row) != {"family", "category", "outline"}:
            raise ValueError("invalid equipment prototype")
        prototypes.append(Prototype(**row))
    index = EquipmentIndex(prototypes)
    templates = {}
    records = {}
    for handle, name in references.items():
        insert = doc.entitydb[handle]
        block = insert.block()
        key = insert.dxf.name
        if key not in templates:
            templates[key] = outline_key(block) if block is not None else None
        decision = index.identify_pair(outline_key([insert]), templates[key], family=spec["family"])
        records[name] = dict(handle=handle, expected=expected.get(name), **decision)
        if decision["status"] != "suggested" or decision["category"] != expected.get(name):
            issues.append(dict(code="equipment_unverified", reference=name, handle=handle))
    for name in sorted(expected.keys() - records.keys()):
        issues.append(dict(code="missing_equipment", reference=name))
    return records
