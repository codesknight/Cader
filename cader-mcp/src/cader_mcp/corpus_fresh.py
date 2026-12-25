"""Verify independent project membership and audit text after blind predictions are sealed."""

import json
import re
from collections import Counter

from .corpus_audit import digest
from .corpus_benchmark import load_rows
from .sheet_diagnostics import diagnose
from .sheet_review import labels


def _read(path):
    return json.loads(path.read_bytes())


def _check(path, expected):
    if path.is_symlink() or digest(path) != expected:
        raise ValueError("changed blind evidence")


def verify_inputs(root, expected):
    """Consume only the anonymous PNG side. Forbid extra files, including answers."""
    location = root / "inputs"
    manifest = location / "manifest.jsonl"
    _check(manifest, expected)
    rows = load_rows(manifest)
    if not rows or len(rows) > 50:
        raise ValueError("invalid blind set size")
    files = {"manifest.jsonl"}
    for item in rows:
        identity = item["sha256"]
        key = "B" + identity[:12]
        name = key + ".png"
        if (
            not re.fullmatch("[0-9a-f]{64}", identity)
            or item != {"id": key, "sha256": identity}
            or name in files
        ):
            raise ValueError("invalid blind identity")
        files.add(name)
        _check(location / name, identity)
    if {f.name for f in location.iterdir()} != files:
        raise ValueError("unexpected material in blind inputs")
    return rows


def verify_sources(root, inputs, expected):
    """Reconcile the original source roster, feature bank and answer bindings."""
    import numpy as np

    from . import corpus_blind as base

    manifest = root / "cases.jsonl"
    _check(manifest, expected)
    private = load_rows(manifest)
    parents = set()
    identities = set()
    anchors = set()
    profiles = []
    for case, item in zip(private, inputs, strict=True):
        row = case["row"]
        if (
            case["id"] != item["id"]
            or row["png_sha256"] != item["sha256"]
            or case["family"] != row["family"]
            or case["answer_sha256"] != row["answer_sha256"]
            or row["tier"] not in (4, 5)
            or not re.fullmatch("[0-9a-f]{64}", row["source"])
        ):
            raise ValueError("changed blind correspondence")
        keys = {row["source"], row["dxf_sha256"], row["png_sha256"]}
        if (
            len(keys) != 3
            or keys & identities
            or row["parent_family"] in parents
            or anchors.intersection(row["markers"])
        ):
            raise ValueError("overlapping blind sources")
        parents.add(row["parent_family"])
        identities.update(keys)
        anchors.update(row["markers"])
        source = root / "eligible" / row["source"]
        if _read(source / "source.json") != row:
            raise ValueError("changed source selection")
        _check(root / "reference" / (case["id"] + ".json"), row["answer_sha256"])
        _check(source / "profiles.npz", row["features_sha256"])
        with np.load(source / "profiles.npz", allow_pickle=False) as data:
            pair = data["image"], data["geometry"]
        if (
            not all(np.isfinite(v).all() and v.ndim == 1 and np.isclose(v @ v, 1) for v in pair)
            or not all(
                -1 <= v < limit
                for v, limit in zip(
                    row["peaks"], (base.IMAGE_LIMIT, base.GEOMETRY_LIMIT), strict=True
                )
            )
            or any(base._similar(pair, other) for other in profiles)
        ):
            raise ValueError("unverified blind similarity")
        profiles.append(pair)
    return private


def _rows(plan):
    entities = plan["entities"]
    rows = [e for e in entities if e["type"] in ("TEXT", "MTEXT")]
    if rows != entities[: len(rows)] or len(rows) != len(plan["label_targets"]):
        raise ValueError("invalid native order")
    return rows


def score(reference, plan, prior=None, *, decisions=None):
    """Count all frozen texts, prioritizing strict pairs before weaker matches.

    Writeback additions are tracked by entity identity. A new strict count can hide
    a lost old match, and a visually successful print can hide a wrong identifier.
    """
    rows = _rows(plan)
    linked = {}
    audit = diagnose(reference, rows, plan["label_targets"], assignments=linked)
    if labels(reference, rows, [])["oriented_matched"] != audit["strict"]:
        raise ValueError("strict counts disagree")
    groups = Counter()
    for i, entity in enumerate(reference["labels"]):
        value = entity["value"]
        height = abs(entity["height"] * reference["transform"][0])
        category = (
            "han"
            if re.search("[\u3400-\u9fff]", value)
            else "digits"
            if value.isdigit()
            else "identifier"
            if re.search("[A-Za-z]", value) and re.search("[0-9]", value)
            else "other"
        )
        tags = [category, "small" if height <= 20 else "large"]
        if 10 <= height < 15:
            tags.append("tiny")
        if round(entity["rotation"]) % 360:
            tags.append("rotated")
        for tag in tags:
            groups[tag] += 1
            groups[tag + "_strict"] += int(linked.get(i, (None,))[0] == "strict")
    result = dict(audit=audit, groups=groups)
    ids = {j: state for state, j in linked.values()}
    if decisions is not None:
        # The native readback and the plotted target ledger both use label order.
        # A missing reference must not be counted as either a correct or a wrong read.
        statuses = ("supported", "uncertain", "fragment", "conflict")
        if not isinstance(decisions, list) or len(decisions) != len(rows):
            raise ValueError("wrong decision count")
        result["content"] = {name: Counter() for name in statuses}
        for j, state in enumerate(decisions):
            if state not in statuses:
                raise ValueError("unknown decision")
            result["content"][state][ids.get(j, "no_reference")] += 1
    if prior is not None:
        original = _rows(prior)
        n = len(original)
        if (
            prior["source"] != plan["source"]
            or rows[:n] != original
            or plan["label_targets"][:n] != prior["label_targets"]
        ):
            raise ValueError("existing label changed")
        earlier = {}
        diagnose(reference, original, prior["label_targets"], assignments=earlier)
        old = {i for i, (state, _) in earlier.items() if state == "strict"}
        current = {i for i, (state, _) in linked.items() if state == "strict"}
        extras = Counter(ids.get(j, "no_reference") for j in range(n, len(rows)))
        result.update(
            additions=extras,
            change=dict(added=len(rows) - n, gained=len(current - old), lost=len(old - current)),
        )
    return result
