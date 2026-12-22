"""Isolated grayscale proposal evidence; no CAD execution or semantic authority."""

import hashlib
import json
import math
import sys
from pathlib import Path


def geometry_fidelity(image_path, request):
    import cv2
    import numpy as np
    from PIL import Image, ImageDraw

    from .source_geometry_observations import observe_geometry
    from .source_geometry_support import geometry_support

    observations = request.get("observations_only") is True
    report = (observe_geometry if observations else geometry_support)(image_path, request)
    raw = Path(image_path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != request["source"]["sha256"]:
        raise ValueError("REFERENCE_CHANGED_RESELECT_REQUIRED")
    image = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_GRAYSCALE)
    corners = [image[0, 0], image[0, -1], image[-1, 0], image[-1, -1]]
    if np.median(corners) < 128:
        image = 255 - image
    if request.get("frame_completion") is not None and not observations:
        from .source_frame_target import frame_target

        image, _ = frame_target(
            image, request["frame_completion"], request["source"], request["bounds"]
        )
    background = float(np.median([image[0, 0], image[0, -1], image[-1, 0], image[-1, -1]]))
    if background < 32:
        raise ValueError("SOURCE_GEOMETRY_BACKGROUND_UNRESOLVED")
    left, top, right, bottom = request["bounds"]
    density = np.clip((background - image[top:bottom, left:right].astype(float)) / background, 0, 1)
    if observations:
        from .drawing_priors import Matcher, load_prior
        from .source_circle_observations import source_circle_observations
        from .source_structure import discover, reconstruct

        known = request.get("known_structure_keys", [])
        if (
            not isinstance(known, list)
            or len(known) > 64
            or any(not isinstance(k, str) or len(k) != 64 for k in known)
        ):
            raise ValueError("SOURCE_STRUCTURE_KEYS_INVALID")
        contrast = np.maximum(background - image[top:bottom, left:right].astype(np.float32), 0)
        structure = reconstruct(contrast, known, background)
        if structure:
            report["structure_hypothesis"] = structure
        regions = discover(contrast, (left, top), background)
        if regions:
            report["structure_regions"] = regions
        prior = load_prior()
        if prior:
            match = Matcher(prior[0]).match(density >= 0.35, (left, top))
            if match:
                report["symbol_hypothesis"] = {**match, "asset_sha256": prior[1]}
        report["source_circle_observations"] = source_circle_observations(density, left, top)
        for run in report["source_observations"]["runs"]:
            x0, y0 = run["start"]
            x1, y1 = run["end"]
            width = run["thickness"]
            if run["axis"] == "horizontal":
                x, y = round(x0) - left, round(y0 - (width - 1) / 2) - top
                values = density[y : y + width, x : round(x1) - left + 1]
                span = values.shape[1]
            else:
                x, y = round(x0 - (width - 1) / 2) - left, round(y0) - top
                values = density[y : round(y1) - top + 1, x : x + width]
                span = values.shape[0]
            run["effective_ink_width"] = float(values.sum() / max(1, span))
        report["source_observations"]["width_meaning"] = (
            "effective_ink_width is grayscale contrast mass / raw run length, in source pixels; "
            "binary thickness includes faint antialias edges. Intersections can inflate both."
        )
        return report

    # A binary mask with one-pixel dilation cannot distinguish a faint edge
    # from a solid wide stroke. Supersampling retains fractional CAD widths.
    scale = 16
    canvas = Image.new("L", ((right - left) * scale, (bottom - top) * scale))
    draw = ImageDraw.Draw(canvas)
    for item in request["items"] + request.get("outside", []):
        points = [((x - left) * scale, (y - top) * scale) for x, y in item["points"]]
        if item["closed"]:
            points.append(points[0])
        draw.line(points, fill=255, width=max(1, round(item["stroke_width"] * scale)))
    predicted = (
        np.asarray(canvas.resize((right - left, bottom - top), Image.Resampling.BOX), dtype=float)
        / 255
    )
    # The halo is not mutable. Omit its clipped stroke envelopes from this
    # *additional* mass check; existing coverage/topology still covers the ROI.
    margin = max([0] + [math.ceil(p["stroke_width"] / 2) + 1 for p in request.get("outside", [])])
    if margin * 2 >= min(density.shape):
        raise ValueError("SOURCE_GEOMETRY_FIDELITY_INTERIOR_UNRESOLVED")
    interior = (
        (slice(margin, -margin), slice(margin, -margin)) if margin else (slice(None), slice(None))
    )
    source_mass = float(density[interior].sum())
    proposal_mass = float(predicted[interior].sum())
    ratio = proposal_mass / source_mass if source_mass > 0 else None
    matched = ratio is not None and 0.7 <= ratio <= 1.35
    report["ink_fidelity"] = {
        "contract": "source-grayscale-ink-mass/1",
        "source_mass": source_mass,
        "proposal_mass": proposal_mass,
        "ratio": ratio,
        "interior_margin": margin,
        "supersampling": scale,
        "matched": matched,
        "not_source_approval": True,
    }
    report["geometry_supported"] = report["geometry_supported"] and matched
    return report


if __name__ == "__main__":
    image_path, input_path, output_path = sys.argv[1:]
    raw = Path(input_path).read_bytes()
    report = geometry_fidelity(image_path, json.loads(raw))
    report["input_sha256"] = hashlib.sha256(raw).hexdigest()
    with Path(output_path).open("x", encoding="utf-8") as output:
        json.dump(report, output, ensure_ascii=False)
