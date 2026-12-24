"""Recognize complete sheet borders around visible design-office signatures."""

import json
from collections import Counter, defaultdict
from itertools import combinations
from math import dist

import numpy as np

from . import corpus_blind as base
from . import corpus_organizations as org
from .corpus_benchmark import projected


def office_history(*, include_p318=False):
    """Add prior cohorts to the older title, family and near-duplicate screens."""
    from . import corpus_holdout as h

    secret, seen, sources, (images, geometry) = h._history()
    used = set()
    roots = [h.RUN, h.RUN / "supplement"]
    if include_p318:
        roots.extend([h.P318.folder, h.P318.folder / "supplement"])
    for root in roots:
        cases = root / "benchmark/cases.jsonl"
        if (
            base.digest(cases)
            != json.loads((root / "benchmark/summary.json").read_bytes())["cases_sha256"]
        ):
            raise ValueError("changed prior office screen")
        for case in base.load_rows(cases):
            row = case["row"]
            sig = row["source"]
            used.update(h._keyset(row))
            values = org.previous._text_values(h._source(sig).read_bytes())
            seen.update(org.previous._fields(values, secret)["all"])
            file = root / "eligible" / sig / "profiles.npz"
            if root == h.RUN / "supplement" and not file.exists():
                file = h.RUN / "eligible" / sig / "profiles.npz"
            if base.digest(file) != row["features_sha256"]:
                raise ValueError("changed prior office fingerprint")
            with np.load(file, allow_pickle=False) as prev:
                images = np.vstack((images, prev["image"]))
                geometry = np.vstack((geometry, prev["geometry"]))
    remaining = {k: r for k, r in sources.items() if r["family"] not in used}
    return secret, seen | used, remaining, (images, geometry)


def verify_office_sources(cohorts):
    """After all versions are sealed, recheck cohort membership against previous runs."""
    from . import corpus_holdout as h

    secret, seen, sources, (images, geometry) = office_history()
    for root in cohorts:
        for case in base.load_rows(root / "benchmark/cases.jsonl"):
            row = case["row"]
            sig = row["source"]
            if (
                sig not in sources
                or sources[sig]["family"] != row["family"]
                or h._keyset(row) & seen
            ):
                raise ValueError("reused office or source")
            dxf = h._source(sig)
            file = root / "eligible" / sig / "profiles.npz"
            if base.digest(file) != row["features_sha256"] or base.digest(dxf) != row["dxf_sha256"]:
                raise ValueError("changed office source")
            with np.load(file, allow_pickle=False) as data:
                pair = data["image"], data["geometry"]
                if base._similar(pair, (images, geometry)):
                    raise ValueError("near duplicate")
                images = np.vstack((images, pair[0]))
                geometry = np.vstack((geometry, pair[1]))
            doc = base.ezdxf.readfile(dxf)
            if (
                any(b.block.is_xref for b in doc.blocks)
                or org._drop_embedded(doc.modelspace()) != row["dropped"]
            ):
                raise ValueError("changed office attachments")
            frame = row["frame"]
            if frame not in office_frames(doc, *h._titles(doc, secret, seen)):
                raise ValueError("wrong title frame")
            h._crop(doc, frame)
            projects, units = h._titles(doc, secret, seen)
            if frame["units"][0] not in {u[0] for u in units} or (
                frame["project"] and frame["project"] not in {p[0] for p in projects}
            ):
                raise ValueError("cropped title lost")


def _borders(model, height):
    """Four native edges can describe a frame without a single polyline."""
    horizontal = defaultdict(set)
    vertical = set()
    for line in model.query("LINE"):
        p, q = line.dxf.start, line.dxf.end
        x0, x1 = sorted((round(p.x, 5), round(q.x, 5)))
        y0, y1 = sorted((round(p.y, 5), round(q.y, 5)))
        if y1 == y0 and x1 - x0 >= height:
            horizontal[x0, x1].add(y0)
        if x1 == x0 and y1 - y0 >= height:
            vertical.add((x0, y0, y1))
    for (x0, x1), levels in horizontal.items():
        if len(levels) > 128:
            continue
        for y0, y1 in combinations(sorted(levels), 2):
            if (x0, y0, y1) in vertical and (x1, y0, y1) in vertical:
                yield (x0, y0), (x1, y1), "LINE"
    for line in model.query("LWPOLYLINE"):
        if len(line) not in {4, 5} or line.has_arc:
            continue
        points = [(round(float(x), 5), round(float(y), 5)) for x, y in line.get_points("xy")]
        if len(points) == 5:
            if points[0] != points[-1]:
                continue
            points.pop()
        elif not line.closed:
            continue
        if len(set(points)) == 4 and all(
            (x == u) != (y == v)
            for (x, y), (u, v) in zip(points, points[1:] + points[:1], strict=True)
        ):
            yield min(points), max(points), "LWPOLYLINE"


def office_frames(doc, projects, units):
    if not units or len(units) > 100 or len(projects) > 100 or any(h <= 0 for _, _, h in units):
        return []
    model = doc.modelspace()
    copies = Counter(k for k, p, h in units)
    found = []
    for low, high, kind in _borders(model, 35 * min(h for k, p, h in units)):
        x, y = low
        w, d = high[0] - x, high[1] - y
        if min(w, d) <= 0 or not 1.2 <= max(w, d) / min(w, d) <= 1.9:
            continue

        def inside(point, x=x, y=y, w=w, d=d):
            return x <= point[0] <= x + w and y <= point[1] <= y + d

        offices = [
            (k, p, h)
            for k, p, h in units
            if inside(p) and min(w, d) >= 35 * h and (p[1] <= y + 0.25 * d or p[0] >= x + 0.75 * w)
        ]
        keys = {k for k, p, h in offices}
        if len(keys) != 1:
            continue
        key = next(iter(keys))
        matched = {
            t
            for t, a, size in projects
            if inside(a) and any(0.15 <= dist(a, p) / max(size, h) <= 85 for k, p, h in offices)
        }
        if len(matched) > 1:
            continue
        count = sum(inside(e.get_placement()[1]) for e in model.query("TEXT"))
        if count < 10:
            continue
        found.append(
            dict(
                project=next(iter(matched), None),
                units=[key],
                copies=copies[key],
                count=count,
                border=kind,
                low=list(low),
                high=list(high),
            )
        )
    return sorted(found, key=lambda f: (not f["project"], -f["count"], f["low"], f["high"]))


def paired_coverage(ref, ocr, assignments, earlier=None):
    """Separate OCR-box coverage from transcription and one-to-one native recovery."""
    words = [
        word
        for group in ("labels", "local", "discovery", "rereads", "instances")
        for word in ocr.get(group, [])
    ]
    quads = np.asarray([w["quad"] for w in words]).reshape(-1, 4, 2)
    low, high = quads.min(axis=1) - 5, quads.max(axis=1) + 5
    indices = set(range(len(ref["labels"])))
    if assignments.keys() != indices or (earlier is not None and earlier.keys() != indices):
        raise ValueError("different reference assignments")
    total = Counter(
        reference=len(indices),
        detector_regions=len(ocr.get("detected", [])),
        detector_transcriptions=len(ocr.get("instances", [])),
    )
    for i, label in enumerate(ref["labels"]):
        anchor = projected(label["anchor"], ref["transform"])
        adjacent = np.flatnonzero(((low <= anchor) & (anchor <= high)).all(axis=1))
        correct = any(words[j]["text"] == label["value"] for j in adjacent)
        strict = assignments[i][0] == "strict"
        total.update(
            covered=int(bool(len(adjacent))),
            same=int(correct),
            same_strict=int(correct and strict),
            strict=int(strict),
        )
        if earlier is None:
            continue
        state = earlier[i][0]
        if state == "strict":
            total["retained" if strict else "lost"] += 1
        elif strict:
            total["gained"] += 1
            total["from_" + state] += 1
        if state == "unpaired_with_exact_reading":
            total["exact_unpaired_to_" + assignments[i][0]] += 1
    return total
