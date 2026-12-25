"""Independently reconcile experimental DXF labels, lines, ports and network partitions."""

import cv2
import numpy as np

from .corpus_audit import digest
from .sheet_benchmark import load_gray, load_sheet
from .sheet_dxf import flattened, typed_export
from .sheet_semantics import compare, network
from .sheet_spotter import isolate_rules
from .small_replay import SINGLE, fingerprints, read
from .small_review import PINNED
from .small_trial import _f1


def vectors(file, plan, shape):
    import ezdxf

    doc = ezdxf.readfile(file)
    audit = doc.audit()
    actual = typed_export(doc, plan["source"])
    for entity, raw, proposed in zip(
        doc.modelspace(), actual["entities"], plan["entities"], strict=True
    ):
        if "paragraph" in proposed:
            from .sheet_paragraph import attachment, content

            if (
                raw["type"] != "MTEXT"
                or raw["value"] != content(proposed)
                or entity.dxf.attachment_point != attachment(proposed)
                or entity.dxf.get("width", 0) != 0
                or entity.plain_text() != proposed["value"]
            ):
                raise ValueError("changed paragraph formatting or text")
            raw.update(value=proposed["value"], paragraph=proposed["paragraph"])
    if audit.errors or audit.fixes or any(v != plan.get(k) for k, v in actual.items()):
        raise ValueError("changed editable entities")
    image = np.zeros(shape, np.uint8)
    for entity in flattened(doc.modelspace()):
        if entity.dxftype() in ("TEXT", "MTEXT"):
            continue
        pts = np.asarray(entity.get_points("xy")) * [1, -1]
        cv2.polylines(
            image,
            [np.rint(pts).astype(np.int32)],
            entity.closed,
            1,
            max(1, round(entity.dxf.const_width)),
        )
    return image


def changes(ink, previous, current, boxes):
    # All changed strokes must be local to chosen cells. A long line can be
    # rebuilt from fewer fragments but no formerly present source pixel on
    # such a line may be lost.
    allowed = np.zeros_like(ink)
    for x, y, r, b in boxes:
        if not (3 <= x < r <= ink.shape[1] - 3 and 3 <= y < b <= ink.shape[0] - 3):
            raise ValueError("edit outside source")
        allowed[y - 2 : b + 2, x - 2 : r + 2] = 1
    axes = ink - isolate_rules(ink)
    return dict(
        outside=int(np.count_nonzero((previous != current) & (allowed == 0))),
        line_loss=int((axes & previous & (1 - current)).sum()),
        line_recovered=int((axes & current & (1 - previous)).sum()),
    )


def validate_text(prior, plan, edits, rows, outcomes, *, corroborated=()):
    n = len(prior["label_targets"])
    if (
        prior["entities"][:n] != plan["entities"][:n]
        or prior["label_targets"] + [e["box"] for e in edits] != plan["label_targets"]
        or sum(t["type"] in ("TEXT", "MTEXT") for t in plan["entities"]) != n + len(edits)
        or [i for i, s in enumerate(outcomes) if s == "trial"] != [e["window"] for e in edits]
        or len(outcomes) != len(rows)
    ):
        raise ValueError("displaced or unaccounted labels")
    for i, e in enumerate(edits, n):
        label = plan["entities"][i]
        row = rows[e["window"]]
        arbitrated = (
            "arbitration" in e
            and e["window"] in corroborated
            and e["arbitration"]["eligible"] is True
            and e["arbitration"]["value"] == label["value"]
            and label["value"] in (row["binary"][0], row["grayscale"][0])
        )
        # The DXF reader materializes a zero rotation for left-to-right TEXT.
        if (
            label != {"rotation": 0, **e["label"]}
            or label["type"] != ("MTEXT" if "glyph_pair" in e or "bold" in e else "TEXT")
            or i != e["index"]
            or e["box"] != row["box"]
            or label.get("rotation", 0) != row["rotation"]
            or ("arbitration" in e and not arbitrated)
            or not (arbitrated or label["value"] == row["binary"][0] == row["grayscale"][0])
            or row["ambiguity"]
            or (
                min(row["binary"][1], row["grayscale"][1]) < 0.982
                and e["window"] not in corroborated
            )
        ):
            raise ValueError("unconfirmed content")


def devices(plan, semantic):
    # DXF handles are local to one database. Extra TEXT before INSERT changes
    # handles. Compare actual block instances, geometry, device IDs and ports.
    inserts = [e for e in plan["entities"] if e["type"] == "INSERT"]
    labels = [{k: v for k, v in d.items() if k != "handle"} for d in semantic["devices"]]
    return plan["blocks"], inserts, labels


def lead_loss(records, before, after):
    missing = 0
    for rec in records:
        for lead in rec["ports"]:
            x, y = lead["start"]
            r, b = lead["end"]
            area = np.s_[min(y, b) : max(y, b) + 1, min(x, r) : max(x, r) + 1]
            # Only recognized devices had explicit lead repair. Also require
            # no loss of existing pixels on leads of tentative devices.
            if ("shapes" in rec and not after[area].all()) or (before[area] > after[area]).any():
                missing += 1
    return missing


def verify(
    inputs,
    prior,
    predictions,
    output,
    item,
    *,
    calibration=None,
    require_local=False,
    require_content=False,
    require_arbitration=False,
):
    ink = load_sheet(inputs, item)
    key = item["id"]
    evidence = read(output / (key + ".receipt.json"))
    observations = predictions / (key + ".json")
    packet = read(observations)
    if (
        evidence.get("engine") in ("spaced-proof-v1", "inclined-proof-v1", "ruled-proof-v1")
        or evidence["prior"] != fingerprints(prior, key)
        or (
            require_local and evidence.get("engine") not in ("local-v1", "content-v2", "content-v3")
        )
        or (require_content and evidence.get("engine") not in ("content-v2", "content-v3"))
        or (require_arbitration and evidence.get("engine") != "content-v3")
        or (("arbitration" in evidence) != (evidence.get("engine") == "content-v3"))
        or evidence["source"] != item
        or evidence["observations"] != digest(observations)
        or packet["source"] != item
        or packet["model"] != PINNED
        or evidence["model"] != SINGLE
    ):
        raise ValueError("unverified reconstruction inputs")
    if not evidence["preflight"]:
        if (
            evidence["files"]
            or evidence.get("added")
            or (output / (key + ".dxf")).exists()
            or "trial" in evidence["outcomes"]
        ):
            raise ValueError("unexpected output")
        return dict(added=0, safe=True, issues=[])
    if evidence["files"] != fingerprints(output, key):
        raise ValueError("changed trial files")
    before, after = [read(d / (key + ".cad.json")) for d in (prior, output)]
    source = read(prior / (key + ".json"))
    if any(x["source"] != item for x in (before, after, source)):
        raise ValueError("source mismatch")
    audit = read(output / (key + ".text.json"))["recovery"]["coexist"]
    edits = audit["accepted"]
    if (
        len(edits) != evidence["added"]
        or audit["outcomes"] != evidence["outcomes"]
        or ("allow" in evidence and any(e["window"] not in evidence["allow"] for e in edits))
    ):
        raise ValueError("unaccounted trial")
    corroborated = set()
    if evidence.get("engine") in ("local-v1", "content-v2", "content-v3"):
        from .local_trial import reconcile

        corroborated = reconcile(
            prior,
            key,
            ink,
            before,
            after,
            source["records"],
            packet["rows"],
            edits,
            evidence,
            calibration,
            gray=load_gray(inputs, item) if evidence.get("engine") == "content-v3" else None,
        )
    validate_text(
        before, after, edits, packet["rows"], audit["outcomes"], corroborated=corroborated
    )
    return audit_geometry(prior, output, key, ink, before, after, edits, source, evidence)


def audit_geometry(prior, output, key, ink, before, after, edits, source, evidence):
    """Rebuild both DXFs and compare the network on the same fixed graph sites."""
    result = dict(
        added=len(edits),
        contact=sum(t["contact"] for t in edits),
        single=sum(t["witness"] == "single" for t in edits),
    )
    old_image, new_image = [
        vectors(d / (key + ".dxf"), plan, ink.shape)
        for d, plan in ((prior, before), (output, after))
    ]
    result.update(changes(ink, old_image, new_image, [e["box"] for e in edits]))
    old, new = [read(d / (key + ".semantic.json")) for d in (prior, output)]
    graph = read(prior / (key + ".graph.json"))
    # Hold all port, tee and crossing sites fixed. Recomputing sites on both
    # versions independently can hide a lost junction.
    fixed = [network(image, source["records"], graph) for image in (old_image, new_image)]
    if fixed[0] != old["output_network"]:
        raise ValueError("prior topology drift")
    if evidence.get("engine") in (
        "local-v1",
        "content-v2",
        "content-v3",
        "spaced-proof-v1",
        "inclined-proof-v1",
        "ruled-proof-v1",
    ) and (
        fixed[1] != new["output_network"]
        or new["source_network"] != old["source_network"]
        or read(output / (key + ".graph.json")) != graph
    ):
        raise ValueError("trial topology drift")
    delta = compare(*fixed)
    issues = [k for k in ("outside", "line_loss") if result[k]]
    if result["outside"] and any(e.get("arbitration", {}).get("weight_checked") for e in edits):
        from .text_stroke_trial import cap_preview

        result["round_cap_preview"] = cap_preview(ink, old_image, new_image, before, edits)
    if devices(before, old) != devices(after, new):
        issues.append("device")
    if delta["missing"] or delta["unexpected"] or old["after"] != new["after"]:
        issues.append("port_change")
    if lead_loss(source["records"], old_image, new_image):
        issues.append("lead")
    a, b = [read(d / (key + ".metrics.json")) for d in (prior, output)]
    if b["continuous"] != b["leads"] or a["leads"] != b["leads"]:
        issues.append("lead")
    result.update(
        preview_delta=_f1(b) - _f1(a),
        missed=len(delta["missing"]),
        false=len(delta["unexpected"]),
        safe=not issues,
        issues=sorted(set(issues)),
    )
    return result
