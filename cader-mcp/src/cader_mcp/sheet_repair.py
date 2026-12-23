"""Small raster-difference edits to the private vector draft. Never issue CAD commands."""

from collections import defaultdict

import cv2
import numpy as np

from .sheet_wires import continuous, junction


def repair_nets(source, drawn, records, graph, expected, emit):
    """Retry only missing relations, on original measured paths. Reject new shorts."""
    from .sheet_semantics import compare, network

    baseline = network(drawn, records, graph)
    diff = compare(expected, baseline)
    affected = {pid for pair in diff["missing"] for pid in pair}
    if not affected:
        return []
    trial = drawn.copy()
    proposals = []
    for net in expected["nets"]:
        if not affected.intersection(net["ports"]):
            continue
        for i in net["wires"]:
            a, b = expected["wires"][i]
            if continuous(trial, a, b) or not continuous(source, a, b):
                continue
            n = max(abs(a[0] - b[0]), abs(a[1] - b[1])) + 1
            pts = np.rint(np.linspace(a, b, n)).astype(np.int32)
            missing = trial[pts[:, 1], pts[:, 0]] == 0
            for start, stop in np.flatnonzero(np.diff(np.r_[False, missing, False])).reshape(-1, 2):
                if stop - start > 8:
                    continue
                path = pts[[max(0, start - 1), min(n - 1, stop)]]
                cv2.polylines(trial, [path], False, 1, 1)
                proposals.append((i, path))
    if not proposals:
        return []
    after = compare(expected, network(trial, records, graph))
    if not (
        set(after["missing"]) < set(diff["missing"])
        and set(after["unexpected"]) <= set(diff["unexpected"])
    ):
        return []
    for _, path in proposals:
        emit("REPAIR", path, False, 1)
    return [dict(kind="wire", wire=i, path=path.tolist()) for i, path in proposals]


def repair(model, source, drawn, graph, emit):
    """Accept edits only if changed pixels agree with source and the event is restored."""
    log = []
    gaps = [(a, b) for a, b in graph["breaks"] if continuous(drawn, a, b)]
    windows = defaultdict(list)
    for i, (a, b) in enumerate(gaps):
        for p in (a, b):
            windows[tuple(p)].append(i)
    candidates = defaultdict(list)
    nearby = defaultdict(list)
    if gaps:
        for entity in model.query("LWPOLYLINE"):
            pts = np.rint(np.asarray(entity.get_points("xy")) * [1, -1]).astype(np.int32)
            pen = max(1, round(entity.dxf.const_width))
            x, y, w, h = cv2.boundingRect(pts)
            for i, ((left, t), (r, b)) in enumerate(gaps):
                if (
                    x <= r + pen + 4
                    and y <= b + pen + 4
                    and x + w >= left - pen - 4
                    and y + h >= t - pen - 4
                ):
                    nearby[i].append((entity, pts, pen))
            if len(pts) == 2 and not entity.closed and entity.dxf.layer in ("LINES", "OUTLINES"):
                for end in (0, 1):
                    for i in windows.get(tuple(pts[end]), []):
                        candidates[i].append((entity, pts, end, pen))
    for i, (a, b) in enumerate(gaps):
        if not continuous(drawn, a, b) or continuous(source, a, b):
            continue
        x, y = a
        u, v = b
        # Remove only surplus round caps, never cut through an original stroke.
        if min(x, y, source.shape[1] - u, source.shape[0] - v) < 12:
            continue
        region = np.s_[y - 10 : v + 11, x - 10 : u + 11]
        before = drawn[region]
        truth = source[region]
        origin = np.array([x - 10, y - 10], np.int32)
        for entity, pts, end, pen in candidates[i]:
            if pen > 7:
                continue
            vec = pts[1 - end] - pts[end]
            if not (vec[0] == 0 or vec[1] == 0) or max(abs(vec)) < 14:
                continue
            trial_pts = pts.copy()
            trial_pts[end] += np.sign(vec)
            trial = np.zeros_like(before)
            for other, path, width in nearby[i]:
                cv2.polylines(
                    trial,
                    [(trial_pts if other is entity else path) - origin],
                    other.closed,
                    1,
                    width,
                )
            if continuous(trial, a - origin, b - origin):
                continue
            # Other layers and blocks can contribute to the patch. Require an exact
            # reconstruction before replacing a pen cap.
            original = trial.copy()
            cv2.polylines(original, [pts - origin], False, 1, pen)
            if not np.array_equal(original, before) or np.any((trial != before) & (trial != truth)):
                continue
            entity.set_points(trial_pts * [1, -1], format="xy")
            pts[:] = trial_pts
            before[:] = trial
            log.append(
                dict(kind="gap", at=a, end=b, handle=entity.dxf.handle, tip=pts[end].tolist())
            )
            break
    # Only fill absent source pixels, in the core of an already observed junction.
    for node in graph["nodes"]:
        kind = node["kind"]
        x, y = node["at"]
        if (
            kind not in ("dot", "tee")
            or junction(drawn, x, y) == kind
            or junction(source, x, y) != kind
        ):
            continue
        if min(x, y, source.shape[1] - x, source.shape[0] - y) < 8:
            continue
        region = np.s_[y - 7 : y + 8, x - 7 : x + 8]
        mask = source[region] & (1 - drawn[region])
        trial = drawn[region].copy()
        paths = []
        for j, row in enumerate(mask):
            for left, r in np.flatnonzero(np.diff(np.r_[0, row, 0])).reshape(-1, 2):
                if r <= 3 or left >= 12 or not 2 <= j <= 12:
                    continue
                points = np.array([[left, j], [max(left + 0.25, r - 1), j]])
                cv2.polylines(trial, [np.rint(points).astype(np.int32)], False, 1, 1)
                paths.append(points + [x - 7, y - 7])
        if (
            paths
            and junction(trial, 7, 7) == kind
            and not np.any((trial != drawn[region]) & (trial != source[region]))
        ):
            for path in paths:
                emit("REPAIR", path, False, 1)
            log.append(dict(kind=kind, at=[x, y], added=len(paths)))
    return log
