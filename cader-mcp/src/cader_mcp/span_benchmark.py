"""Leave one native wire endpoint out. Keep the original out of the repair routine."""

import json
import math
from collections import Counter

from . import native_revision
from .corpus_audit import digest
from .native_benchmark import compare, snapshot
from .native_connections import verify_connections
from .native_dxf import _fingerprint, native_copy
from .native_legacy import _records
from .native_spans import DeviceSpans
from .native_tees import TeeIndex


def direct_spans(view):
    """Select observed two-device spans, supported by two other instances on each side."""
    for handle in view.lines:
        if not all((handle, i) in view.contacts for i in (0, 1)):
            continue
        result = view.inspect(handle, max_gap=2 * view.tol)
        if (
            result["status"] == "observed"
            and len({p[0] for p in result["ports"]}) == 2
            and min(map(len, result["witnesses"])) >= 2
        ):
            yield handle, result["ports"]


def _shorten(path, handle, side):
    a, b = path[side], path[1 - side]
    return dict(
        handle=handle,
        expected=list(map(list, path)),
        endpoint={("start", "end")[side]: list(a.lerp(b, 0.05))},
    )


def _patch_line(source, destination, edit, kind_expected):
    """Experiment only. Leave the legacy drawing's styles and all other bytes intact."""
    handle = edit["handle"].upper().encode("ascii")
    side = int("end" in edit["endpoint"])
    point = next(iter(edit["endpoint"].values()))
    found = False
    section = None
    with source.open("rb") as stream, destination.open("xb") as output:
        for record in _records(stream):
            kind = record[0][2].strip() if record[0][0] == 0 else None
            if kind == b"SECTION":
                section = next((v.strip() for c, _, v in record if c == 2), None)
            elif kind == b"ENDSEC":
                section = None
            ids = [v.strip().upper() for c, _, v in record if c == 5]
            if section == b"ENTITIES" and handle in ids:
                if found or kind != kind_expected or ids != [handle]:
                    raise ValueError("ambiguous legacy line")
                poly = kind == b"LWPOLYLINE"
                if poly and [c for c, _, _ in record if c in (10, 20)] != [10, 20, 10, 20]:
                    raise ValueError("expected two ordered vertices")
                for coord, (old, new) in enumerate(zip(edit["expected"][side], point, strict=True)):
                    if old == new:
                        continue
                    if poly and coord == 2:
                        raise ValueError("cannot change polyline elevation")
                    code = 10 * (coord + 1) + (0 if poly else side)
                    indices = [i for i, (c, _, _) in enumerate(record) if c == code]
                    if len(indices) != (2 if poly else 1):
                        raise ValueError("missing or repeated coordinate")
                    index = indices[side if poly else 0]
                    _, prefix, raw = record[index]
                    if float(raw) != old or not raw.endswith(b"\n"):
                        raise ValueError("stale legacy endpoint")
                    newline = b"\r\n" if raw.endswith(b"\r\n") else b"\n"
                    record[index] = code, prefix, repr(float(new)).encode("ascii") + newline
                found = True
            for _, prefix, value in record:
                output.write(prefix)
                output.write(value)
    if not found:
        raise ValueError("legacy line not found")


def _trial_copy(source, destination, edit, rollback=None):
    import ezdxf

    doc = ezdxf.readfile(source)
    entity = doc.entitydb[edit["handle"]]
    kind = entity.dxftype()
    if doc.dxfversion != "AC1015" or kind not in ("LINE", "LWPOLYLINE"):
        return native_copy(source, destination, [edit], rollback=rollback)
    targets, handles = native_revision.targets_for(doc, [edit])
    before = _fingerprint(doc)
    untouched = _fingerprint(doc, handles)
    inverse = native_revision.apply(targets, [edit])
    revision = native_revision.Revision(handles, before, untouched, inverse, None)
    if rollback:
        revision.check_plan(rollback)
    _patch_line(source, destination, edit, kind.encode("ascii"))
    reopened = ezdxf.readfile(destination)
    actual = _fingerprint(reopened)
    if actual != _fingerprint(doc) or _fingerprint(reopened, handles) != untouched:
        raise ValueError("legacy trial changed native entities")
    targets, _ = native_revision.targets_for(reopened, inverse)
    native_revision.apply(targets, inverse)
    if _fingerprint(reopened) != before:
        raise ValueError("legacy trial not reversible")
    result = dict(
        sha256=digest(destination),
        revision=dict(
            before=before[1], after=actual[1], unchanged_entities=untouched[0], inverse_checked=True
        ),
    )
    if rollback:
        revision.publish(rollback, result)
    return result


def _recover_copy(damaged, directory, *, wire_layer, max_gap, tolerance, tee):
    """Only operate on an injected fault in a separate experiment directory."""
    import ezdxf

    params = dict(wire_layers=[wire_layer], tolerance=tolerance)
    before = DeviceSpans(ezdxf.readfile(damaged), **params)
    if tee:
        candidates = TeeIndex(before).proposals(max_gap=max_gap)
    else:
        candidates = []
        for handle in before.lines:
            item = before.inspect(handle, max_gap=max_gap)
            if item["status"] == "proposal":
                candidates.append(item)
    if len(candidates) != 1:
        return {"status": "ambiguous" if candidates else "no_proposal"}
    proposal = candidates[0]
    handle = proposal["edit"]["handle"]
    restored = directory / "trial.dxf"
    result = _trial_copy(damaged, restored, proposal["edit"], rollback=directory / "undo.json")
    after = DeviceSpans(ezdxf.readfile(restored), **params)
    if tee:
        end = int("end" in proposal["edit"]["endpoint"])
        actual = TeeIndex(after).branches().get((handle, end))
        expected = (proposal["anchor"], proposal["target"])
    else:
        actual = after.inspect(handle, max_gap=max_gap).get("ports")
        expected = proposal["ports"]
    if actual != expected:
        raise ValueError("proposed ports not recovered")
    return dict(
        status="trial",
        repaired_handle=handle,
        ports=actual,
        revision=result["revision"],
        endpoint=list(proposal["edit"]["endpoint"].values())[0],
    )


def run_trial(
    source,
    directory,
    *,
    sha256,
    wire_layer,
    handle,
    side,
    max_gap,
    tolerance=1e-6,
    network=None,
    tee=False,
):
    """Score one controlled fault on a full DXF. Never edit a supplied file."""
    import ezdxf

    if type(side) is not int or side not in (0, 1) or digest(source) != sha256:
        raise ValueError("invalid side or changed source")
    doc = ezdxf.readfile(source)
    original = DeviceSpans(doc, wire_layers=[wire_layer], tolerance=tolerance)
    if tee:
        ports = TeeIndex(original).branches().get((handle, side))
    else:
        ports = dict(direct_spans(original)).get(handle)
    if ports is None or original.blockers:
        raise ValueError("expected supported contacts on an isolated wire layer")
    path = original.wires[handle]
    if path[0].distance(path[1]) * 0.05 <= tolerance:
        raise ValueError("fault smaller than tolerance")
    directory.mkdir(exist_ok=False)
    damaged = directory / "damaged.dxf"
    fault = _trial_copy(source, damaged, _shorten(path, handle, side))
    result = _recover_copy(
        damaged,
        directory,
        wire_layer=wire_layer,
        max_gap=max_gap,
        tolerance=tolerance,
        tee=tee,
    )
    report = dict(
        source_sha256=sha256,
        handle=handle,
        side=side,
        geometry="tee" if tee else "direct",
        status=result["status"],
        electrical_verified=False,
        engineering_verified=False,
    )
    broken = ezdxf.readfile(damaged)
    opts = dict(wire_layers=[wire_layer], tolerance=tolerance)
    expected_contacts = original.contact_graph()
    damaged_contacts = DeviceSpans(broken, **opts).contact_graph()
    report["missing_before"] = len(expected_contacts - damaged_contacts)
    report["added_before"] = len(damaged_contacts - expected_contacts)
    if result["status"] == "trial":
        trial = directory / "trial.dxf"
        restored = ezdxf.readfile(trial)
        undo = json.loads((directory / "undo.json").read_bytes())
        if digest(trial) != undo["sha256"] or len(undo["edits"]) != 1:
            raise ValueError("rollback binding changed")
        rollback = directory / "undo.dxf"
        _trial_copy(trial, rollback, undo["edits"][0])
        if _fingerprint(ezdxf.readfile(rollback)) != _fingerprint(broken):
            raise ValueError("reopened trial rollback mismatch")
        contacts = DeviceSpans(restored, **opts).contact_graph()
        report.update(
            expected_contacts=len(expected_contacts),
            missing_after=len(expected_contacts - contacts),
            added_after=len(contacts - expected_contacts),
            same_handle=result["repaired_handle"] == handle,
            same_ports=result["ports"] == ports,
            endpoint_error=math.dist(result["endpoint"], path[side]),
            exact_native=result["revision"]["after"] == fault["revision"]["before"],
            unchanged=result["revision"]["unchanged_entities"],
            inverse_checked=result["revision"]["inverse_checked"],
            undo_reopened=True,
            comparison=compare(snapshot(doc), snapshot(restored), defaults=Counter()),
        )
        if network is not None:
            # The recovery routine receives neither the netlist nor the original.
            report["network"] = {
                label: verify_connections(drawing, wire_layers=[wire_layer], **network)
                for label, drawing in (("source", doc), ("damaged", broken), ("trial", restored))
            }
            report["electrical_verified"] = all(
                report["network"][k]["passed"] for k in ("source", "trial")
            )
    if digest(source) != sha256:
        raise ValueError("source changed during experiment")
    return report
