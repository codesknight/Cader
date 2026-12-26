"""Independent named terminal lists for checking native DXF revisions.

The CSV is supplied by the caller, never derived from either drawing. Both
drawings must agree with it. A second check compares conductor geometry even
when the electrical groups would not reveal a moved segment or terminal.
"""

import csv
import hashlib
import io
from collections import Counter, defaultdict
from pathlib import Path

from .corpus_audit import digest
from .native_connections import verify_connections


def terminal_groups(data: bytes, *, expected_sha256: str) -> list[list[str]]:
    """Read a frozen UTF-8 net,device,pin table. Names are literal and case-sensitive."""
    if not isinstance(data, bytes) or not 0 < len(data) <= 4 << 20:
        raise ValueError("invalid terminal list")
    if hashlib.sha256(data).hexdigest() != expected_sha256:
        raise ValueError("terminal list changed")
    rows = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    groups = defaultdict(list)
    names = {}
    pins = set()
    try:
        if next(rows, None) != ["net", "device", "pin"]:
            raise ValueError("expected net,device,pin header")
        for row in rows:
            if len(row) != 3 or any(not s or not s.isprintable() or s.strip() != s for s in row):
                raise ValueError("invalid terminal row")
            net, ref, pin = row
            if ":" in ref or ":" in pin:
                raise ValueError("ambiguous terminal separator")
            for column, name in enumerate((net, ref)):
                if names.setdefault((column, name.casefold()), name) != name:
                    raise ValueError("ambiguous spelling")
            terminal = f"{ref}:{pin}"
            if terminal.casefold() in pins:
                raise ValueError("repeated terminal")
            pins.add(terminal.casefold())
            groups[net].append(terminal)
    except csv.Error as exc:
        raise ValueError("malformed terminal list") from exc
    if not groups:
        raise ValueError("empty terminal list")
    return sorted(sorted(group) for group in groups.values())


def _conductors(doc, layers):
    """A directed multiset independent of handles and model-space entity order."""
    selected = {s.casefold() for s in layers}
    signatures = Counter()
    for entity in doc.modelspace():
        kind = entity.dxftype()
        if kind not in ("LINE", "LWPOLYLINE"):
            continue
        d = entity.dxf
        layer = d.layer.casefold()
        if layer not in selected:
            continue
        if kind == "LINE":
            path = (tuple(d.start), tuple(d.end))
            widths = ()
        else:
            path = tuple(map(tuple, entity.vertices_in_wcs()))
            widths = (d.const_width, tuple(map(tuple, entity.get_points("se"))))
        signatures[layer, kind, path, widths] += 1
    return signatures


def _blocks(doc, report):
    return {
        ref: doc.entitydb[handle].dxf.name.casefold()
        for ref, handle in report["reference_handles"].items()
    }


def check_text_revision(
    before,
    after,
    *,
    terminal_csv: bytes,
    expected_sha256: str,
    wire_layers: list[str],
    block_ports: dict[str, dict[str, list[float]]],
    reference_attribute: str,
    junctions: list[list[float]] | None = None,
    tolerance: float = 1e-6,
):
    """Check two independently reopened documents using the same explicit port definitions.

    Scope is model-space conductors and named device contacts. Other artwork,
    text accuracy and printed appearance require separate checks. Deliberately
    reject rewiring, even an electrically equivalent split, on this path.
    """
    if before is after:
        raise ValueError("independently reopened DXF revisions required")
    if not isinstance(reference_attribute, str) or not reference_attribute.strip():
        raise ValueError("explicit designator attribute required")
    params = dict(
        expected_nets=terminal_groups(terminal_csv, expected_sha256=expected_sha256),
        wire_layers=wire_layers,
        block_ports=block_ports,
        reference_attribute=reference_attribute,
        junctions=junctions,
        tolerance=tolerance,
    )
    first = verify_connections(before, **params)
    second = verify_connections(after, **params)
    a = _conductors(before, wire_layers)
    b = _conductors(after, wire_layers)
    ports_unchanged = first["ports"] == second["ports"]
    devices_unchanged = _blocks(before, first) == _blocks(after, second)
    return {
        "passed": (
            first["passed"]
            and second["passed"]
            and a == b
            and ports_unchanged
            and devices_unchanged
        ),
        "reference_sha256": expected_sha256,
        "before": first,
        "after": second,
        "ports_unchanged": ports_unchanged,
        "devices_unchanged": devices_unchanged,
        "wires_removed": (a - b).total(),
        "wires_added": (b - a).total(),
    }


def check_engineering_target(
    target: Path,
    candidate: Path,
    *,
    target_sha256: str,
    terminal_csv: bytes,
    expected_sha256: str,
    wire_layers: list[str],
    block_ports: dict[str, dict[str, list[float]]],
    reference_attribute: str,
    junctions: list[list[float]] | None = None,
    tolerance: float = 1e-6,
):
    """Read-only comparison against a frozen, independently prepared desired DXF.

    The target includes intended changes. Both files must share entity handles.
    Exact native fidelity and named electrical connectivity are separate checks.
    A pass covers neither plotted appearance nor a released DWG.
    """
    import ezdxf

    from .native_benchmark import compare, snapshot
    from .native_dxf import _fingerprint

    if target.samefile(candidate):
        raise ValueError("separate target and candidate required")
    if digest(target) != target_sha256:
        raise ValueError("target changed")
    candidate_sha256 = digest(candidate)
    expected = ezdxf.readfile(target)
    actual = ezdxf.readfile(candidate)
    if digest(target) != target_sha256 or digest(candidate) != candidate_sha256:
        raise ValueError("drawing changed during read")

    # A geometric junction in the benchmark is not proof of electrical contact.
    counts = compare(snapshot(expected), snapshot(actual), defaults=Counter())
    network = check_text_revision(
        expected,
        actual,
        terminal_csv=terminal_csv,
        expected_sha256=expected_sha256,
        wire_layers=wire_layers,
        block_ports=block_ports,
        reference_attribute=reference_attribute,
        junctions=junctions,
        tolerance=tolerance,
    )
    checks = {
        "entity_inventory": counts["retained"] == counts["entities"] and not counts["new_entities"],
        "text": counts.get("texts", 0) == counts.get("same_texts", 0)
        and counts.get("texts", 0) == counts.get("same_text_styles", 0),
        "geometry": counts.get("geometry", 0) == counts.get("same_geometry", 0)
        and counts.get("shapes", 0) == counts.get("same_shapes", 0),
        "blocks": counts["blocks"] == counts["same_blocks"]
        and not counts["new_blocks"]
        and counts.get("links", 0) == counts.get("same_links", 0),
        "native_fingerprint": _fingerprint(expected) == _fingerprint(actual),
        "target_network": network["before"]["passed"],
        "candidate_network": network["after"]["passed"],
        "conductors": not (network["wires_removed"] or network["wires_added"]),
        "devices": network["ports_unchanged"] and network["devices_unchanged"],
    }
    return {
        "scope": "same-handle-dxf-target-and-explicit-ports",
        "target_sha256": target_sha256,
        "candidate_sha256": candidate_sha256,
        "checks": checks,
        "counts": counts,
        "network": network,
        "passed": all(checks.values()) and network["passed"],
        "engineering_verified": False,
    }
