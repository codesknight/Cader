"""Read-only reconstruction of a flattened, orthogonal terminal strip drawing.

Only the observed strip template is supported. Local strip numbers, cross-
references and marker-to-marker links remain separate evidence channels.
"""

import argparse
import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from itertools import pairwise
from pathlib import Path

import ezdxf

DEVICE = re.compile(r"[A-Z]+-\d+")
PIN = re.compile(r"([A-Z]+)(\d+)")
REFERENCE = re.compile(r"([A-Z]+-\d+)-([A-Z]+\d+)")
STRIP = re.compile(r"[A-Z]+\d+")


def norm(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text)).upper()


def primitives(doc):
    labels, lines, circles = [], [], []
    for e in doc.modelspace().query("TEXT LINE CIRCLE"):
        if e.dxf.invisible or e.dxf.layer not in doc.layers:
            continue
        layer = doc.layers.get(e.dxf.layer)
        if layer.is_off() or layer.is_frozen() or tuple(e.dxf.extrusion) != (0, 0, 1):
            continue
        h = e.dxf.handle
        if e.dxftype() == "LINE":
            a, b = e.dxf.start, e.dxf.end
            if a.z == b.z == 0 and a != b:
                lines.append((a.x, a.y, b.x, b.y, h, e.dxf.layer))
        elif e.dxftype() == "CIRCLE":
            c = e.dxf.center
            if c.z == 0 and e.dxf.radius > 0:
                circles.append((c.x, c.y, e.dxf.radius, h))
        else:
            p = e.get_placement()[1]
            text = norm(e.plain_text())
            if p.z == 0 and e.dxf.height > 0 and text:
                labels.append((p.x, p.y, text, h, e.dxf.rotation % 360, e.dxf.height))
    return labels, lines, circles


def pin_catalog(labels, circles):
    """Match rotated pin labels to one socket and to one device heading."""
    headings = [p for p in labels if DEVICE.fullmatch(p[2]) and p[4] == 0]
    keys = Counter(p[2] for p in headings)
    groups = defaultdict(list)
    for x, y, pin, h, angle, height in labels:
        if angle != 90 or not PIN.fullmatch(pin):
            continue
        # Windows in text heights for a two-bank template.
        heads = [
            p
            for p in headings
            if 0 < x - p[0] < 65 * height and abs(y - p[1]) < 6 * height
        ]
        rings = [
            (a, b, k)
            for a, b, r, k in circles
            if height < r < 1.5 * height
            and 2 * height < x - a < 3 * height
            and 0 < b - y < height
        ]
        if len(heads) != 1 or len(rings) != 1:
            continue
        head = heads[0]
        a, b, k = rings[0]
        groups[head[2], y > head[1]].append((x, pin, h, k, head[3], a, b))
    found = defaultdict(list)
    uses = Counter()
    for (name, _), bank in groups.items():
        if keys[name] != 1 or len(bank) < 2:
            continue
        bank.sort()
        ids = [PIN.fullmatch(v[1]) for v in bank]
        if len({m[1] for m in ids}) != 1 or any(
            int(b[2]) != int(a[2]) + 1 for a, b in pairwise(ids)
        ):
            continue
        pitch = bank[1][0] - bank[0][0]
        if pitch <= 0 or any(
            abs(b[0] - a[0] - pitch) > 0.05 * pitch or abs(a[6] - b[6]) > 0.05 * pitch
            for a, b in pairwise(bank)
        ):
            continue
        for _, pin, h, k, heading, x, y in bank:
            uses[k] += 1
            found[name + "-" + pin].append(
                dict(
                    device=name,
                    pin=pin,
                    heading=heading,
                    label=h,
                    marker=k,
                    center=[x, y],
                )
            )
    return {
        k: v[0] for k, v in found.items() if len(v) == 1 and uses[v[0]["marker"]] == 1
    }


def grids(lines):
    """Find a run of equal columns between the two inner horizontal rules."""
    rows = defaultdict(list)
    vertical = set()
    for x, y, u, v, handle, _ in lines:
        if abs(y - v) < 1e-7:
            rows[round(min(x, u), 5), round(max(x, u), 5)].append((y, handle))
        if abs(x - u) < 1e-7:
            vertical.add((round(x, 5), round(min(y, v), 5), round(max(y, v), 5)))
    for (a, b), rr in rows.items():
        for (low, _), (mid, _), (top, _) in zip(
            sorted(rr)[:-2], sorted(rr)[1:-1], sorted(rr)[2:], strict=True
        ):
            height = mid - low
            if height <= 0 or abs(top - mid - height) > height * 1e-5:
                continue
            tol = height * 0.001
            walls = sorted(
                (x, y, z)
                for x, y, z in vertical
                if a - tol <= x <= b + tol and y < low and z > top
            )
            if (
                len(walls) < 3
                or abs(walls[0][0] - a) > tol
                or abs(walls[-1][0] - b) > tol
            ):
                continue
            pitch = (b - a) / (len(walls) - 1)
            if not 0.5 * height < pitch < 1.5 * height:
                continue
            if any(
                abs(x - a - j * pitch) > tol
                or abs(y - walls[0][1]) > tol
                or abs(z - walls[0][2]) > tol
                for j, (x, y, z) in enumerate(walls)
            ):
                continue
            yield walls, low, mid, top, pitch


def cells(labels, lines, circles):
    for walls, low, mid, top, pitch in grids(lines):
        left = walls[0][0]
        heads = [
            p
            for p in labels
            if left - pitch < p[0] < left
            and low < p[1] < top
            and p[4] == 90
            and STRIP.fullmatch(p[2])
        ]
        if len(heads) != 1:
            continue
        _, _, strip, heading, *_ = heads[0]
        for (a, floor, _), (b, _, _) in pairwise(walls):
            fields = [p for p in labels if a <= p[0] <= b and floor <= p[1] <= top]
            numbers = [
                p
                for p in fields
                if mid < p[1] < top
                and a < p[0] < b
                and p[4] == 90
                and p[2].isascii()
                and p[2].isdigit()
            ]
            if len(numbers) != 1:
                continue
            n = numbers[0]
            refs = [p for p in fields if p[1] < low]
            markers = [
                dict(x=x, y=y, r=r, handle=h)
                for x, y, r, h in circles
                if a < x < b and low < y < mid and r < pitch / 4
            ]
            port = dict(
                strip=strip,
                terminal=n[2],
                heading=heading,
                number=n[3],
                bounds=[a, floor, b, top],
                cap=walls[0][2],
                issues=[],
                reference_handles=[p[3] for p in refs],
            )
            if len(markers) == 1:
                port["marker"] = markers[0]
            elif markers:
                port["issues"].append("multiple_markers")
            if not refs:
                port["issues"].append("unlabelled")
            elif not all(
                p[4] == 90
                and a < p[0] < b
                and floor < p[1] < low
                and REFERENCE.fullmatch(p[2])
                for p in refs
            ):
                port["issues"].append("unsupported_label")
            elif len({p[:3] for p in refs}) != 1:
                port["issues"].append("ambiguous_label")
            else:
                port["reference"] = refs[0][2]
            yield port


def reconstruct(doc):
    labels, lines, circles = primitives(doc)
    remote = pin_catalog(labels, circles)
    ports = list(cells(labels, lines, circles))
    ids = Counter((p["strip"], p["terminal"]) for p in ports)
    refs = Counter(p["reference"] for p in ports if "reference" in p)
    strips = defaultdict(set)
    for p in ports:
        strips[p["strip"]].add(p["heading"])
    edges = []
    for p in ports:
        name = p["strip"], p["terminal"]
        if ids[name] != 1 or len(strips[name[0]]) != 1:
            p["issues"].append("duplicate_terminal")
        ref = p.get("reference")
        if ref and refs[ref] != 1:
            p["issues"].append("repeated_reference")
        if ref and ref not in remote:
            p["issues"].append("no_unique_pin")
        if not p["issues"]:
            pin = remote[ref]
            edges.append(
                dict(
                    local=list(name),
                    remote=[pin["device"], pin["pin"]],
                    evidence=[
                        p["heading"],
                        p["number"],
                        *p["reference_handles"],
                        pin["heading"],
                        pin["label"],
                        pin["marker"],
                    ],
                )
            )
    return dict(
        scope="observed-references",
        signoff_verified=False,
        write_authorized=False,
        ports=ports,
        pins=remote,
        edges=edges,
    )


def correspondence(rows, wiring, layout):
    """Same-project candidates only. Never turn a cable code into a pin."""

    def index(labels):
        found = defaultdict(list)
        for label in labels:
            found[label[2]].append(label)
        return found

    left, right = index(wiring), index(layout)
    counts = Counter(norm(code) for row in rows for code in row["fields"]["code"])
    matches = []
    for row in rows:
        if row["issues"]:
            continue
        values = {k: norm(v) for k, v in row["values"].items() if isinstance(v, str)}
        key = values.get("code")
        if (
            row["issues"]
            or not key
            or counts[key] != 1
            or len(left[key]) != 1
            or len(right[key]) != 1
        ):
            continue
        x, y, _, tag, angle, h = left[key][0]
        other = right[key][0]
        if angle != 90 or other[4] != 0:
            continue
        labels = [
            p
            for p in wiring
            if p[4] == 90 and 2 * h < p[0] - x < 3 * h and abs(p[1] - y) < 0.1 * h
        ]
        ends = [values.get(k) for k in ("start", "end")]
        if not all(ends) or len(set(ends)) != 2 or len(labels) != 1:
            continue
        label = labels[0]
        candidates = [s for s in ends if len(s) >= 3 and s in label[2]]
        record = dict(
            code=key,
            schedule=row["handles"],
            wiring=[tag, label[3]],
            layout=[other[3]],
            level="code_only",
        )
        if len(candidates) == 1:
            endpoint = candidates[0]
            record.update(level="description_candidate", device=endpoint)
            opposite = next(s for s in ends if s != endpoint)
            if len(right[opposite]) == 1 and not right[endpoint]:
                record.update(level="opposite_label_candidate", opposite=opposite)
                record["layout"].append(right[opposite][0][3])
        matches.append(record)
    return matches


def bundle_evidence(doc, ports, rows, matches, *, pin_edges=(), bar_reviews=None):
    """Trace visible stem → horizontal grouping bar → cable leader.

    A grouping bar describes a bundle. It must never electrically union the
    terminals under the bar or imply a particular conductor ordering.
    When requested, coincident bars go into a separate review queue. Never
    select a representative entity for these ambiguous paths.
    """
    labels, lines, _ = primitives(doc)
    bars, leaders = [], []
    for e in doc.modelspace().query("LWPOLYLINE"):
        if (
            len(e) != 2
            or e.closed
            or e.dxf.invisible
            or e.dxf.elevation != 0
            or tuple(e.dxf.extrusion) != (0, 0, 1)
            or e.dxf.layer not in doc.layers
        ):
            continue
        layer = doc.layers.get(e.dxf.layer)
        if layer.is_off() or layer.is_frozen():
            continue
        (x, y, a), (u, v, b) = e.get_points("xyb")
        if a or b:
            continue
        if abs(y - v) < 1e-6 and x != u:
            bars.append((min(x, u), max(x, u), y, e.dxf.handle))
        if abs(x - u) < 1e-6 and y != v:
            leaders.append((x, min(y, v), max(y, v), e.dxf.handle))
    counts = Counter(norm(c) for row in rows for c in row["fields"]["code"])
    register = {
        norm(r["values"]["code"]): r["handles"] for r in rows if not r["issues"]
    }
    cross = {m["code"]: m for m in matches}
    pins = defaultdict(list)
    for edge in pin_edges:
        pins[tuple(edge["local"])].append(edge)
    results = []
    for port in ports:
        pin = None
        if port["issues"] != ["unlabelled"]:
            key = (port["strip"], port["terminal"])
            if port["issues"] or "reference" not in port or len(pins[key]) != 1:
                continue
            pin = pins[key][0]
            source = [port["heading"], port["number"], *port["reference_handles"]]
            if (
                pin["evidence"][:-3] != source
                or not port["reference_handles"]
                or "-".join(pin["remote"]) != port["reference"]
            ):
                continue
        left, _, right, _ = port["bounds"]
        pitch = right - left
        top = port["cap"]
        eps = pitch * 0.001
        stems = [
            (x, max(y, v), h)
            for x, y, u, v, h, _ in lines
            if left < x < right
            and abs(x - u) < 1e-6
            and abs(min(y, v) - top) < eps
            and 0.4 * pitch < abs(y - v) < 1.3 * pitch
        ]
        if len(stems) != 1:
            continue
        x, y, stem = stems[0]
        group = [
            bar
            for bar in bars
            if bar[0] - eps <= x <= bar[1] + eps and abs(bar[2] - y) < eps
        ]
        if not group:
            continue
        a, b, level, bar = group[0]
        if len(group) > 1 and (
            bar_reviews is None
            or any(
                max(abs(left - a), abs(right - b), abs(z - level)) > 1e-6
                for left, right, z, _ in group
            )
        ):
            continue
        branches = [
            r
            for r in leaders
            if a < r[0] < b and abs(r[1] - level) < eps and r[2] - level > 3 * pitch
        ]
        if len(branches) != 1:
            continue
        center, y, _, leader = branches[0]
        fields = [
            (s, h)
            for u, v, s, h, rot, size in labels
            if rot == 90 and 0.3 * size < center - u < size and 0 < v - y < 3 * size
        ]
        if len(fields) != 1:
            continue
        code, label = fields[0]
        if len(group) > 1:
            bar_reviews.append(
                dict(
                    local=[port["strip"], port["terminal"]],
                    code=code,
                    paths=[
                        [port["number"], stem, key, leader, label]
                        for key in sorted(g[3] for g in group)
                    ],
                )
            )
            continue
        item = dict(
            local=[port["strip"], port["terminal"]],
            code=code,
            evidence=[port["number"], stem, bar, leader, label],
            level="drawing_only",
        )
        if pin is not None:
            item["pin"] = pin
        if counts[code] == 1 and code in register:
            item.update(schedule=register[code], level="schedule")
            if code in cross and cross[code]["wiring"][0] == label:
                item.update(layout=cross[code]["layout"], level="cross_drawing")
        results.append(item)
    return results


def indirect_paths(report):
    """Expose same-net paths from unlabelled terminals without assigning cores."""
    labels = {tuple(b["local"]): b for b in report["bundle_candidates"]}
    nets = {
        tuple(node[1:]): net
        for net in report["nets"]
        for node in net
        if node[0] == "strip"
    }
    paths = []
    for port in report["ports"]:
        key = (port["strip"], port["terminal"])
        if port["issues"] != ["unlabelled"] or key in labels:
            continue
        net = nets.get(key, [])
        peers = [list(n[1:]) for n in net if n[0] == "strip" and tuple(n[1:]) != key]
        adjacent = [labels[tuple(p)] for p in peers if tuple(p) in labels]
        pins = [list(n[1:]) for n in net if n[0] == "pin"]
        paths.append(
            dict(
                local=list(key),
                peers=peers,
                pins=pins,
                peer_bundles=adjacent,
                marker="marker" in port,
                core=None,
            )
        )
    return paths


def analyze(doc, declarations=None):
    from terminal_banks import inspect_banks
    from terminal_grid import aligned_references, inspect_grids
    from terminal_jumper import contacts, networks
    from terminal_mixed import mixed

    result = reconstruct(doc)
    _, lines, circles = primitives(doc)
    hits = contacts(result["ports"], lines)
    result.update(
        hits=hits,
        nets=networks(result, hits),
        banks=inspect_banks(doc, lines, circles, norm),
        grids=inspect_grids(doc, lines, norm),
    )
    result["referenced_grid_indices"] = [
        i for i, row in enumerate(result["grids"]) if any(aligned_references(row))
    ]
    if declarations is not None:
        result["diagnosis"] = mixed(result, lines, circles, declarations)
    return result


def main(source, report, *, layout=None, schedule=None, pairs=None):
    files = {}

    def read(path, suffix):
        if path.is_symlink() or path.suffix.lower() != suffix or not path.is_file():
            raise ValueError("expected local " + suffix)
        data = path.read_bytes()
        files[path] = hashlib.sha256(data).hexdigest()
        return json.loads(data) if suffix == ".json" else ezdxf.readfile(path)

    if (layout is None) != (schedule is None):
        raise ValueError("supply both schedule and layout")
    doc = read(source, ".dxf")
    result = analyze(doc, read(pairs, ".json") if pairs else None)
    result["source_sha256"] = files[source]
    if pairs:
        result["pairs_sha256"] = files[pairs]
    if layout:
        from terminal_observation import trace_unlabelled

        data = read(schedule, ".json")
        other = read(layout, ".dxf")
        if files[layout] == files[source]:
            raise ValueError("expected distinct drawings")
        rows = [row for table in data["tables"] for row in table["rows"]]
        result.update(
            layout_sha256=files[layout],
            schedule_sha256=files[schedule],
            matches=correspondence(rows, primitives(doc)[0], primitives(other)[0]),
        )
        result["bundle_candidates"] = bundle_evidence(
            doc, result["ports"], rows, result["matches"]
        )
        result["indirect_paths"] = indirect_paths(result)
        result["continuity"] = trace_unlabelled(
            result, primitives(doc)[1], result["bundle_candidates"]
        )
    for path, digest in files.items():
        if digest != hashlib.sha256(path.read_bytes()).hexdigest():
            raise ValueError("source changed")
    with report.open("x", encoding="utf8") as dest:
        json.dump(result, dest, allow_nan=False)
    print(
        len(result["ports"]),
        len(result["pins"]),
        len(result["edges"]),
        len(result["nets"]),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--schedule", type=Path)
    parser.add_argument("--layout", type=Path)
    parser.add_argument("--pairs", type=Path)
    main(**vars(parser.parse_args()))
