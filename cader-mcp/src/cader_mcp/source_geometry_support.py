"""Readonly local geometry PROPOSAL coverage/topology, never Native evidence."""

import hashlib
import math
from pathlib import Path

# Same preserved-path contract as ReferenceIndex.MAX_REFERENCE_PATH_POINTS.
# These are exact old geometry, never newly admitted model proposals.
MAX_PRESERVED_PATH_POINTS = 4096


def geometry_support(image_path, request):
    import cv2
    import numpy as np

    from .source_residual import path_support, raster_path

    cv2.setNumThreads(1)
    source, box = request["source"], request["bounds"]
    data = Path(image_path).read_bytes()
    if hashlib.sha256(data).hexdigest() != source["sha256"]:
        raise ValueError("REFERENCE_CHANGED_RESELECT_REQUIRED")
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_GRAYSCALE)
    if image is None or image.shape != (source["height"], source["width"]):
        raise ValueError("SOURCE_GEOMETRY_DIMENSIONS_INVALID")
    if (
        len(box) != 4
        or any(type(n) is not int for n in box)
        or not 0 <= box[0] < box[2] <= source["width"]
        or not 0 <= box[1] < box[3] <= source["height"]
        or max(box[2] - box[0], box[3] - box[1]) > 480
    ):
        raise ValueError("SOURCE_GEOMETRY_SUPPORT_SCOPE")
    items, outside, protected = (
        request["items"],
        request.get("outside", []),
        request.get("ports", []),
    )
    if len(items) > 16 or len(outside) > 48 or len(protected) > 128:
        raise ValueError("SOURCE_GEOMETRY_SUPPORT_CAPACITY")
    if len({i["id"] for i in items}) != len(items):
        raise ValueError("SOURCE_GEOMETRY_SUPPORT_IDS")
    paths = items + outside
    if sum(len(p.get("points", [])) for p in paths) > 8192:
        raise ValueError("SOURCE_GEOMETRY_SUPPORT_CAPACITY")
    for position, p in enumerate(paths):
        point_limit = 256 if position < len(items) else MAX_PRESERVED_PATH_POINTS
        if (
            not 2 <= len(p.get("points", [])) <= point_limit
            or type(p.get("closed")) is not bool
            or not math.isfinite(p.get("stroke_width", 0))
            or p["stroke_width"] <= 0
            or any(
                len(point) != 2
                or not all(math.isfinite(v) for v in point)
                or not 0 <= point[0] < source["width"]
                or not 0 <= point[1] < source["height"]
                for point in p["points"]
            )
        ):
            raise ValueError("SOURCE_GEOMETRY_SUPPORT_PATH_INVALID")
    for p in items:
        if (
            not 0.25 <= p["stroke_width"] <= 20
            or p.get("kind") != "path"
            or any(not box[0] <= x <= box[2] or not box[1] <= y <= box[3] for x, y in p["points"])
        ):
            raise ValueError("SOURCE_GEOMETRY_SUPPORT_TARGET_OUTSIDE")
    # Preserved context must not secretly supply missing replacement geometry.
    # Exact float interval checks avoid rounding a crossing into a harmless touch.
    for p in outside:
        vertices = p["points"] + ([p["points"][0]] if p["closed"] else [])
        for first, last in zip(vertices, vertices[1:], strict=False):
            dx, dy, low, high = last[0] - first[0], last[1] - first[1], 0.0, 1.0
            for rate, delta in [
                (-dx, first[0] - box[0]),
                (dx, box[2] - first[0]),
                (-dy, first[1] - box[1]),
                (dy, box[3] - first[1]),
            ]:
                if abs(rate) < 1e-8:
                    if delta < 0:
                        high = -1
                    continue
                if rate < 0:
                    low = max(low, delta / rate)
                else:
                    high = min(high, delta / rate)
            if high - low > 1e-8 and math.dist(first, last) > 1e-8:
                raise ValueError("SOURCE_GEOMETRY_EXTERIOR_CONTAINS_INTERIOR")
    if np.median([image[0, 0], image[0, -1], image[-1, 0], image[-1, -1]]) < 128:
        image = 255 - image
    background = float(np.median([image[0, 0], image[0, -1], image[-1, 0], image[-1, -1]]))
    frame_report = None
    if request.get("frame_completion") is not None:
        from .source_frame_target import frame_target

        image, frame_report = frame_target(image, request["frame_completion"], source, box)
    left, top, right, bottom = box
    ink = ((background - image[top:bottom, left:right].astype(np.float32)) >= 32).astype(
        np.uint8
    ) * 255
    rendered = np.zeros_like(ink)
    for p in paths:
        raster_path(
            rendered,
            np.asarray(p["points"], dtype=float) - [left, top],
            p["closed"],
            max(1, round(p["stroke_width"])),
        )
    predicted = (rendered > 127).astype(np.uint8) * 255
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    source_pixels, proposal_pixels = int((ink > 0).sum()), int((predicted > 0).sum())
    missing_mask = (ink > 0) & (cv2.dilate(predicted, kernel) == 0)
    extra_mask = (predicted > 0) & (cv2.dilate(ink, kernel) == 0)
    missing = int(missing_mask.sum())
    extra = int(extra_mask.sum())

    def coverage_locations(mask, count, allowed):
        # The SAME composite raster and tolerance as the gate, not the wider
        # per-path check or a union of separately antialiased path masks.
        rows, columns = np.nonzero(mask)
        return {
            "count": count,
            "allowed": allowed,
            "samples": [
                [int(x + left), int(y + top)] for y, x in zip(rows[:16], columns[:16], strict=True)
            ],
            "truncated": count > 16,
        }

    def topology(mask):
        count, labels = cv2.connectedComponents(mask, connectivity=8)
        components = count - 1
        _, hierarchy = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
        holes = 0 if hierarchy is None else sum(int(row[3] >= 0) for row in hierarchy[0])
        ports, port_labels = [], []
        for side, values, origin in [
            ("top", mask[0], left),
            ("bottom", mask[-1], left),
            ("left", mask[:, 0], top),
            ("right", mask[:, -1], top),
        ]:
            start = None
            for i, active in enumerate(list(values > 0) + [False]):
                if active and start is None:
                    start = i
                if not active and start is not None:
                    ports.append({"side": side, "coordinate": origin + (start + i - 1) / 2})
                    row, col = {
                        "top": (0, start),
                        "bottom": (mask.shape[0] - 1, start),
                        "left": (start, 0),
                        "right": (start, mask.shape[1] - 1),
                    }[side]
                    port_labels.append(int(labels[row, col]))
                    start = None
        groups = [
            [i for i, value in enumerate(port_labels) if value == label]
            for label in sorted(set(port_labels))
        ]
        return {
            "components": int(components),
            "holes": int(holes),
            "ports": ports,
            "port_groups": sorted(groups),
        }

    a, b = topology(ink), topology(predicted)

    def raster_voids(mask, expected):
        # White regions use the dual connectivity of the existing 8-connected
        # foreground. Keep every hole, including a single-pixel void: these
        # observations explain a refusal and never reclassify or remove it.
        count, labels, stats, _ = cv2.connectedComponentsWithStats(255 - mask, connectivity=4)
        exterior = set(np.concatenate((labels[0], labels[-1], labels[:, 0], labels[:, -1])))
        holes = [i for i in range(1, count) if i not in exterior]
        if len(holes) != expected:
            raise ValueError("SOURCE_GEOMETRY_RASTER_VOID_COUNT_INVALID")
        holes.sort(key=lambda i: (int(stats[i, 4]), int(stats[i, 0]), int(stats[i, 1])))
        samples = []
        for i in holes[:16]:
            x, y, width, height, pixels = map(int, stats[i])
            # A seed is an observed white pixel, not a geometric centre or a
            # point to connect. Boxes bound the region, not an all-white rectangle.
            row, column = np.argwhere(labels[y : y + height, x : x + width] == i)[0]
            samples.append(
                {
                    "bounds": [left + x, top + y, left + x + width, top + y + height],
                    "pixels": pixels,
                    "raster_seed": [int(left + x + column), int(top + y + row)],
                }
            )
        return {"count": len(holes), "samples": samples, "truncated": len(holes) > 16}

    def matches(p, q):
        return p["side"] == q["side"] and abs(p["coordinate"] - q["coordinate"]) <= 1.5

    if any(
        p.get("side") not in {"top", "bottom", "left", "right"}
        or not math.isfinite(p.get("coordinate", math.nan))
        for p in protected
    ):
        raise ValueError("SOURCE_GEOMETRY_PROTECTED_PORT_INVALID")
    ports_match = (
        len(a["ports"]) == len(b["ports"])
        and all(sum(matches(p, q) for q in b["ports"]) == 1 for p in a["ports"])
        and all(sum(matches(p, q) for p in a["ports"]) == 1 for q in b["ports"])
    )
    protected_match = all(any(matches(p, q) for q in a["ports"]) for p in protected)
    port_groups_match = False
    if ports_match:
        mapping = [next(i for i, q in enumerate(a["ports"]) if matches(p, q)) for p in b["ports"]]
        port_groups_match = sorted(a["port_groups"]) == sorted(
            sorted(mapping[i] for i in group) for group in b["port_groups"]
        )
    checks = (
        path_support(
            image_path,
            {"source": source, "items": items},
            expected_image=image if frame_report else None,
        )["checks"]
        if items
        else []
    )
    supported = (
        (frame_report is None or frame_report["eligible"])
        and missing <= max(1, math.floor(source_pixels * 0.015))
        and extra <= max(1, math.floor(proposal_pixels * 0.01))
        and a["components"] == b["components"]
        and a["holes"] == b["holes"]
        and ports_match
        and port_groups_match
        and protected_match
        and all(
            c["source_supported"]
            and c["width_envelope_unexplained_pixels"]
            <= max(1, math.floor(c["width_envelope_pixels"] * 0.01))
            for c in checks
        )
    )

    # Observations only: locate a rejected boundary condition without suggesting
    # a connection, changing the proposal or weakening the original decision.
    def contact(p):
        x, y = {
            "top": (p["coordinate"], top),
            "bottom": (p["coordinate"], box[3] - 1),
            "left": (left, p["coordinate"]),
            "right": (box[2] - 1, p["coordinate"]),
        }[p["side"]]
        return {**p, "raster_contact": [x, y]}

    missing_contacts = [p for p in a["ports"] if not any(matches(p, q) for q in b["ports"])]
    extra_contacts = [q for q in b["ports"] if not any(matches(p, q) for p in a["ports"])]
    ambiguous_contacts = [p for p in a["ports"] if sum(matches(p, q) for q in b["ports"]) > 1] + [
        q for q in b["ports"] if sum(matches(p, q) for p in a["ports"]) > 1
    ]
    failures = [
        code
        for code, failed in [
            ("MISSING_BOUNDARY_CONTACT", bool(missing_contacts)),
            ("UNEXPECTED_BOUNDARY_CONTACT", bool(extra_contacts)),
            ("AMBIGUOUS_BOUNDARY_CONTACT", bool(ambiguous_contacts)),
            ("BOUNDARY_CONNECTIVITY_CHANGED", ports_match and not port_groups_match),
            ("COMPONENT_COUNT_CHANGED", a["components"] != b["components"]),
            ("HOLE_COUNT_CHANGED", a["holes"] != b["holes"]),
            ("SOURCE_INK_MISSING", missing > max(1, math.floor(source_pixels * 0.015))),
            ("PROPOSAL_INK_UNEXPLAINED", extra > max(1, math.floor(proposal_pixels * 0.01))),
            ("PROTECTED_CONTACT_NOT_OBSERVED_IN_SOURCE", not protected_match),
            ("FRAME_TARGET_UNSUPPORTED", frame_report is not None and not frame_report["eligible"]),
            (
                "PATH_SOURCE_SUPPORT_FAILED",
                any(
                    not c["source_supported"]
                    or c["width_envelope_unexplained_pixels"]
                    > max(1, math.floor(c["width_envelope_pixels"] * 0.01))
                    for c in checks
                ),
            ),
        ]
        if failed
    ]
    return {
        "method": "source-geometry-candidate-support/1",
        **({"frame_completion": frame_report} if frame_report is not None else {}),
        "source_sha256": source["sha256"],
        "bounds": box,
        "proposed_item_ids": [i["id"] for i in items],
        "geometry_supported": supported,
        "source_blank": source_pixels == 0,
        "source_pixels": source_pixels,
        "proposal_pixels": proposal_pixels,
        "missing_pixels": missing,
        "unexplained_pixels": extra,
        "coverage_diagnostics": {
            "contract": "source-geometry-coverage-diagnostics/1",
            "coordinate_system": "original-source-pixels",
            "tolerance_pixels": 1,
            "sample_limit": 16,
            "missing": coverage_locations(
                missing_mask, missing, max(1, math.floor(source_pixels * 0.015))
            ),
            "unexplained": coverage_locations(
                extra_mask, extra, max(1, math.floor(proposal_pixels * 0.01))
            ),
            "not_source_approval": True,
        },
        "source_topology": a,
        "proposal_topology": b,
        "ports_match": ports_match,
        "port_groups_match": port_groups_match,
        "protected_ports_match": protected_match,
        "topology_diagnostics": {
            "contract": "source-geometry-topology-diagnostics/1",
            "failure_reasons": failures,
            "coordinate_system": "original-source-pixels; half-open crop",
            "sample_limit": 16,
            "raster_voids": {
                "contract": "source-geometry-raster-voids/1",
                "source": raster_voids(ink, a["holes"]),
                "proposal": raster_voids(predicted, b["holes"]),
                "not_source_approval": True,
                "scope": (
                    "Enclosed white raster regions at the unchanged topology threshold, "
                    "smallest first. Bounds and seeds use original source pixels, not CAD. "
                    "Size does not identify an artifact or function, authorize edits, "
                    "discard a hole or relax any gate. "
                    "Reobserve the actual source before replanning."
                ),
            },
            "missing_source_contacts": {
                "count": len(missing_contacts),
                "samples": [contact(p) for p in missing_contacts[:16]],
            },
            "unexpected_proposal_contacts": {
                "count": len(extra_contacts),
                "samples": [contact(p) for p in extra_contacts[:16]],
            },
            "ambiguous_contacts": {
                "count": len(ambiguous_contacts),
                "samples": [contact(p) for p in ambiguous_contacts[:16]],
            },
            "protected_ports_observed_in_source": protected_match,
            "not_source_approval": True,
            "scope": (
                "Boundary raster observations, not CAD entity endpoints "
                "or connection instructions. "
                "Query actual source geometry around a missing contact before replanning; preserve "
                "its separate component and connectivity. Do not connect unrelated groups to make "
                "counts match. protected_ports_match checks source observation only; proposal "
                "ports_match, port_groups_match and every existing gate still apply."
            ),
        },
        "path_checks": checks,
        "semantics": "not_verified",
        "quality_accepted": False,
        "scope": (
            "Numeric proposal coverage/graph only; not CAD, literal or engineering meaning. "
            "Independent source roles, Native and actual visual checks remain mandatory."
        ),
    }
