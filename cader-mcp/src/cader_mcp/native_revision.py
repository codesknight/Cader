"""Authorise handle-scoped DXF changes and prepare a source-bound inverse plan."""

import hashlib
import json
import math
from dataclasses import dataclass

from .native_dxf_view import anchor, editable, members, wire_endpoints


@dataclass(frozen=True)
class Revision:
    handles: set[str]
    before: tuple[int, str]
    untouched: tuple[int, str]
    inverse: list[dict]
    restore: str | None

    def _plan(self, digest):
        data = dict(sha256=digest, restore=self.before[1], edits=self.inverse)
        return json.dumps(data, allow_nan=False, separators=(",", ":")).encode("ascii")

    def check_plan(self, path):
        if path.exists() or path.is_symlink():
            raise FileExistsError("rollback plan already exists")
        if len(self.inverse) > 1000 or len(self._plan("0" * 64)) > 1024**2:
            raise ValueError("rollback plan too large")

    def publish(self, path, result):
        payload = self._plan(result["sha256"])
        with path.open("xb") as stream:
            stream.write(payload)
        result["revision"]["rollback"] = dict(
            file=path.name, sha256=hashlib.sha256(payload).hexdigest()
        )


def _point(value):
    if (
        not isinstance(value, list)
        or len(value) not in (2, 3)
        or any(type(n) not in (int, float) or not math.isfinite(n) for n in value)
    ):
        raise ValueError("expected finite coordinates")
    return [*value, 0.0] if len(value) == 2 else value


def targets_for(doc, edits):
    """An INSERT move includes attached labels. An ATTRIB edit never includes its siblings."""
    if not isinstance(edits, list) or len(edits) > 5000:
        raise ValueError("invalid edit list")
    keys = set()
    for cmd in edits:
        if not isinstance(cmd, dict) or set(cmd) not in (
            {"handle", "expected", "text"},
            {"handle", "expected", "move"},
            {"handle", "expected", "endpoint"},
        ):
            raise ValueError("invalid edit")
        key = cmd["handle"]
        if not isinstance(key, str) or key in keys or not key:
            raise ValueError("invalid or repeated handle")
        keys.add(key)
    targets = {e.dxf.handle: (e, parent) for e, parent in members(doc) if e.dxf.handle in keys}
    if keys != set(targets):
        raise ValueError("unknown handle")
    for e, _ in targets.values():
        if e.dxftype() == "INSERT":
            children = {a.dxf.handle for a in e.attribs}
            if children & keys:
                raise ValueError("overlapping INSERT and attribute edits")
            keys.update(children)
    return targets, keys


def _endpoint(e, cmd):
    expected = cmd["expected"]
    new = cmd["endpoint"]
    old = wire_endpoints(e)
    if (
        not isinstance(expected, list)
        or len(expected) != 2
        or [_point(p) for p in expected] != old
        or not isinstance(new, dict)
        or set(new) not in ({"start"}, {"end"})
    ):
        raise ValueError("invalid or stale wire endpoints")
    end = next(iter(new))
    i = 0 if end == "start" else -1
    point = _point(new[end])
    if point in old:
        raise ValueError("unchanged or collapsed wire")
    if e.dxftype() == "LINE":
        setattr(e.dxf, end, point)
    else:
        if point[2] != e.dxf.elevation or any(tuple(p[:2]) == tuple(point[:2]) for p in e):
            raise ValueError("off-plane or coincident polyline endpoint")
        # Use the original start/end widths and bulge even for the last vertex.
        e[i] = (*point[:2], *e[i][2:])
    proposed = old.copy()
    proposed[i] = point
    if wire_endpoints(e) != proposed:
        raise ValueError("wire endpoint mismatch")
    return dict(handle=e.dxf.handle, expected=proposed, endpoint={end: old[i]})


def apply(targets, edits):
    inverse = []
    for cmd in edits:
        e, parent = targets[cmd["handle"]]
        permitted = editable(e, parent)
        if "text" in cmd:
            new = cmd["text"]
            if (
                "text" not in permitted
                or e.dxf.text != cmd["expected"]
                or not isinstance(new, str)
                or not new.strip()
                or not new.isprintable()
                or len(new) > 255
                or any(c in new for c in ("\\", "{", "}", "%%", "%<", ">%"))
            ):
                raise ValueError("unsafe or stale text edit")
            e.dxf.text = new
            if e.dxf.text != new:
                raise ValueError("unrepresentable text")
            inverse.append(dict(handle=e.dxf.handle, expected=new, text=cmd["expected"]))
        elif "endpoint" in cmd:
            if "endpoint" not in permitted:
                raise ValueError("unsupported wire edit")
            inverse.append(_endpoint(e, cmd))
        else:
            current = anchor(e)
            if "move" not in permitted or current is None or current != _point(cmd["expected"]):
                raise ValueError("unsafe or stale anchor edit")
            delta = _point(cmd["move"])
            proposed = [a + b for a, b in zip(current, delta, strict=True)]
            if not all(map(math.isfinite, proposed)) or proposed == current:
                raise ValueError("invalid translation")
            e.translate(*delta)
            moved = anchor(e)
            if moved is None or math.dist(moved, proposed) > 1e-8:
                raise ValueError("anchor mismatch")
            inverse.append(dict(handle=e.dxf.handle, expected=moved, move=[-x for x in delta]))
    return inverse
