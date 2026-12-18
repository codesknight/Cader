"""Compare legacy evidence with a new observation; never authorize restoration.

An exact match on a projection is not proof of fields the legacy writer omitted.
The output is an explicit operator-review candidate, not a historical mapping.
"""

import hashlib
import json
import math
from collections import defaultdict

POLY = {
    "layer": "Layer",
    "coordinates": "Coordinates",
    "closed": "Closed",
    "normal": "Normal",
    "elevation": "Elevation",
    "constant_width": "ConstantWidth",
    "bulges": "Bulges",
}
TEXT = {
    "layer": "Layer",
    "text_string": "TextString",
    "height": "Height",
    "scale_factor": "ScaleFactor",
    "rotation_radians": "Rotation",
    "insertion_point": "InsertionPoint",
}


def canonical_digest(value):
    """The MCP Python contract hash, preserving JSON integer/float distinctions."""
    raw = json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def exact_key(value):
    if isinstance(value, bool):
        return ("bool", value)
    if isinstance(value, (float, int)):
        if not math.isfinite(value):
            raise ValueError("CHECKPOINT_BRIDGE_NONFINITE")
        return ("number", float(value).hex())
    if isinstance(value, str):
        return ("string", value)
    if isinstance(value, list):
        return ("array", tuple(exact_key(v) for v in value))
    raise ValueError("CHECKPOINT_BRIDGE_FIELD_TYPE")


def compare_legacy_observation(legacy, observed):
    if observed.get("contract") != "autocad-checkpoint-snapshot/1":
        raise ValueError("CHECKPOINT_BRIDGE_NEW_CONTRACT_REQUIRED")
    if observed.get("scope") != "model_space":
        raise ValueError("CHECKPOINT_BRIDGE_SCOPE")
    old_rows, new_rows = legacy["entities"], observed["entities"]
    if len(old_rows) > 100000 or len(new_rows) > 100000:
        raise ValueError("CHECKPOINT_BRIDGE_ENTITY_LIMIT")
    for rows in (old_rows, new_rows):
        if len({str(r["object_id"]) for r in rows}) != len(rows):
            raise ValueError("CHECKPOINT_BRIDGE_DUPLICATE_ID")
    if len({r["handle"] for r in new_rows}) != len(new_rows):
        raise ValueError("CHECKPOINT_BRIDGE_DUPLICATE_HANDLE")

    def project(row, fresh):
        kind = row["type"]
        fields = POLY if kind == "AcDb2dPolyline" else TEXT if kind == "AcDbText" else None
        if not fields:
            raise ValueError("CHECKPOINT_BRIDGE_UNSUPPORTED_TYPE")
        if not fresh and kind == "AcDb2dPolyline" and row.get("coordinate_dimension") != 3:
            raise ValueError("CHECKPOINT_BRIDGE_COORDINATE_DIMENSION")
        values = row["fields"] if fresh else row
        names = list(fields.values()) if fresh else list(fields)
        if any(name not in values for name in names):
            raise ValueError("CHECKPOINT_BRIDGE_MISSING_PROJECTION_FIELD")
        return kind, tuple(exact_key(values[name]) for name in names)

    old_groups, new_groups = defaultdict(list), defaultdict(list)
    for row in old_rows:
        old_groups[project(row, False)].append(row)
    for row in new_rows:
        new_groups[project(row, True)].append(row)
    candidates, ambiguous, missing, extra = [], [], [], []
    for key, rows in old_groups.items():
        matches = new_groups.get(key, [])
        if len(rows) == len(matches) == 1:
            candidates.append(
                {
                    "legacy_object_id": str(rows[0]["object_id"]),
                    "observed_object_id": matches[0]["object_id"],
                    "observed_handle": matches[0]["handle"],
                    "type": rows[0]["type"],
                }
            )
        elif not matches:
            missing.extend(str(r["object_id"]) for r in rows)
        else:
            ambiguous.append(
                {
                    "legacy_object_ids": [str(r["object_id"]) for r in rows],
                    "observed_handles": [r["handle"] for r in matches],
                }
            )
    for key, rows in new_groups.items():
        if key not in old_groups:
            extra.extend(r["handle"] for r in rows)
    return {
        "kind": "legacy-projection-to-new-observation-review-candidate",
        "legacy_entities": len(old_rows),
        "observed_entities": len(new_rows),
        "unique_projection_candidates": candidates,
        "ambiguous_groups": ambiguous,
        "unmatched_legacy_ids": missing,
        "unmatched_observed_handles": extra,
        "projection_bijective": len(candidates) == len(old_rows) == len(new_rows),
        "new_snapshot_sha256": canonical_digest(observed),
        "historical_full_mapping_proven": False,
        "recovery_authorized": False,
        "quality_accepted": False,
        "unproven_legacy_fields": [
            "Handle",
            "Color",
            "Linetype",
            "LinetypeScale",
            "Lineweight",
            "Visible",
            "Thickness",
            "Widths",
            "Type",
            "Normal(Text)",
            "TextAlignmentPoint",
            "Alignment",
            "ObliqueAngle",
            "StyleName",
            "Backward",
            "UpsideDown",
        ],
        "required_next_step": "Explicit operator review of a NEW recovery baseline; "
        "retain original legacy evidence; do not issue a grant automatically",
    }
