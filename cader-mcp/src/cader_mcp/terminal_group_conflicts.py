"""Evidence for a withheld two-position address, never a terminal assignment."""

from collections import Counter

from .native_block_index import _one, _rows
from .terminal_device_source import _require, _snapshot
from .terminal_device_wires import _TOL
from .terminal_geometry import norm
from .terminal_group_branches import observe_separate_branches
from .terminal_group_fills import _layer
from .terminal_group_source import _MAX_RECORDS, DEVICE, PORT, SLOT, _registered_steps
from .terminal_group_steps import observe_group_steps
from .terminal_group_text import _anchor, _verify_display
from .terminal_group_text_context import _lead
from .terminal_group_traces import observe_conflict_traces, trace_line_layout

_MAX_COMPARISONS = 1_000_000
_POSITION = ("point", "terminal_text", "stroke", "line", "side")


def _strings(row, obj):
    """Compare every extension field, including strings of unknown meaning."""
    start = next((i for i, (code, _) in enumerate(row) if code == 1001), len(row))
    _require(start < len(row))
    _require(not any(c >= 1000 for c, _ in row[:start]))
    _require((len(row) - start) % 2 == 0 and len(row) - start <= 32)
    data = {}
    for i in range(start, len(row), 2):
        marker, app = row[i]
        code, value = row[i + 1]
        _require(marker == 1001 and code == 1000 and app not in data)
        _require(0 < len(value) <= 128 and value.isprintable())
        _require(list(obj.get_xdata(app)) == [(1000, value)])
        data[app] = value
    _require(data.keys() == obj.xdata.data.keys())
    return data


def _verify_members(doc, path, rows):
    positions = [p for row in rows for p in row["positions"]]
    wanted = {p[k] for p in positions for k in ("point", "terminal_text", "stroke")}
    layers = {doc.entitydb[h].dxf.layer.casefold() for h in wanted}
    lead_layers = {doc.entitydb[p["line"]].dxf.layer.casefold() for p in positions}
    layer_counts = Counter()
    plotted = set()
    trace_lines = {}
    found = {}
    names = set()
    registered = Counter()
    section = None
    for index, record in enumerate(_rows(path)):
        _require(index < _MAX_RECORDS)
        kind = record[0][1]
        if kind == "SECTION":
            section = record[1][1]
        elif kind == "ENDSEC":
            section = None
        elif section == "TABLES" and kind == "APPID":
            registered[_one(record, 2).casefold()] += 1
        elif section == "TABLES" and kind == "LAYER":
            name = _one(record, 2).casefold()
            layer_counts[name] += 1
            if name in layers:
                _layer(doc, record)
                _require(name not in names)
                names.add(name)
            if name in lead_layers:
                try:
                    _layer(doc, record)
                except (KeyError, ValueError, AttributeError, TypeError, OverflowError):
                    continue
                plotted.add(name)
        elif section == "ENTITIES" and kind in ("TEXT", "POINT", "LINE"):
            h = _one(record, 5)
            if kind == "LINE" and trace_line_layout(record):
                trace_lines[h] = dict(record)[8].casefold()
            if h not in wanted:
                continue
            obj = doc.entitydb[h]
            _require(h not in found and obj.dxftype() == kind)
            if kind != "TEXT":
                codes = {c for c, _ in record}
                _require(
                    codes
                    <= {0, 5, 102, 330, 100, 8, 62, 67, 60, 10, 20, 30, 11, 21, 31, 1001, 1000}
                )
                _require(
                    [v for c, v in record if c == 100] == ["AcDbEntity", "AcDb" + kind.title()]
                )
                _require((int(_one(record, 62)) if 62 in codes else 256) == obj.dxf.color)
            _require(1 <= obj.dxf.color <= 256)
            found[h] = _strings(record, obj)
    _require(set(found) == wanted and names == layers)
    apps = {k for d in found.values() for k in d}
    _require(_registered_steps(doc, registered, path, apps))
    for p in positions:
        point = found[p["point"]]
        _require({k: v for k, v in point.items() if k != DEVICE} == found[p["terminal_text"]])
    return {h for h, name in trace_lines.items() if name in plotted and layer_counts[name] == 1}


def _known_lines(entries):
    for item in entries:
        yield item["line"]
        if step := item.get("continuation"):
            yield step["line"]
            if span := step.get("far_end", {}).get("profile_span"):
                yield span["middle"]
                yield span["opposite"]


def _observe(doc, entries, unmatched, duplicates, fields, members, profiles, path, expected):
    model = doc.modelspace()
    texts = list(model.query("TEXT"))
    lines = {e.dxf.handle: (e.dxf.start, e.dxf.end) for e in model.query("LINE")}
    if 2 * len(duplicates) * (len(lines) + len(texts)) > _MAX_COMPARISONS:
        return []
    labels = Counter(
        (members.get(t.dxf.handle), norm(fields[t.dxf.handle][PORT]))
        for t in texts
        if PORT in fields[t.dxf.handle]
    )
    strokes = {(e["group"], e["stroke"]) for e in entries}
    titles = {e["group"]: e["device_text"] for e in entries}
    used = set(_known_lines(entries))
    starts = Counter(item["line"] for pair in duplicates.values() for item in pair)
    anchors = [(t, _anchor(t)) for t in texts]
    claims = [item for pair in duplicates.values() for item in pair]
    # Inspect steps separately: nothing here enters the accepted ends, step
    # census or their far-end observations. Both leads have to stand alone.
    observe_group_steps(doc, claims, profiles, members)
    rows = []
    selected = {}
    for (_, pin), pair in duplicates.items():
        if len(pair) != 2:
            continue
        group = pair[0]["group"]
        if (
            labels[group, pin] != 2
            or any(p["group"] != group or (group, p["stroke"]) not in strokes for p in pair)
            or len({int(fields[p["point"]][SLOT]) for p in pair}) != 2
            or len({p["terminal_text"] for p in pair}) != 2
            or doc.entitydb[pair[0]["point"]].dxf.location.distance(
                doc.entitydb[pair[1]["point"]].dxf.location
            )
            <= _TOL
        ):
            continue
        hits = []
        for item in pair:
            step = item.get("continuation", {})
            if (
                step.get("turn") != "straight"
                or step.get("adjacent_coordinate")
                or "far_end" not in step
                or item["line"] in used
                or step["line"] in used
                or starts[item["line"]] != 1
            ):
                break
            if (
                step["far_end"]["kind"] == "no_line"
                and (hit := _lead(doc, item, lines, anchors, members))
                and hit[0] in unmatched
            ):
                hits.append((hit[0], item["point"], step["line"]))
        else:
            if len(hits) != 1:
                continue
            text, near, step_line = hits[0]
            for h in (titles[group], *(p["terminal_text"] for p in pair)):
                selected[h] = doc.entitydb[h]
            rows.append(
                dict(
                    scope="group_point_conflict",
                    group=group,
                    text=text,
                    near_point=near,
                    step_line=step_line,
                    positions=[{key: p[key] for key in _POSITION} for p in pair],
                    device_identity_verified=False,
                    wire_number_verified=False,
                    electrical_verified=False,
                    write_authorized=False,
                )
            )
    if not rows:
        return []
    original = _snapshot(doc, path, expected)
    _verify_display(doc, original, selected, grouped=True)
    trace_lines = _verify_members(doc, original, rows)
    counts = Counter(row["text"] for row in rows)
    accepted = [row for row in rows if counts[row["text"]] == 1]
    verified = {h: v for h, v in profiles.items() if h in trace_lines}
    observe_conflict_traces(doc, accepted, claims, verified, lines, used)
    observe_separate_branches(doc, entries, accepted, verified, lines, members, original, used)
    return accepted


def group_point_conflicts(
    doc, entries, repeats, duplicates, fields, members, profiles, path, expected
):
    """An unmatched repeated TEXT may warrant inspection of a duplicate address."""
    unmatched = {h for row in repeats for h in row["unmatched"]}
    if not unmatched:
        return []
    try:
        return _observe(
            doc, entries, unmatched, duplicates, fields, members, profiles, path, expected
        )
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, OverflowError):
        return []
