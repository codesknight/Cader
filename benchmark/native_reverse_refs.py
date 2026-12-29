"""Offline comparison of failed AC1021 runs with confirmed model selections.

Only fixed files below the local run store are read. No DXF document is
constructed, no command is dispatched, and no identifiers leave this process.

--role-changes RUN RUN requires two distinct revisions with complete v7/v8
readable-type evidence. Equal handles are comparison keys only. Anonymous
table tags are decoded prefix observations, not source object identities.

--audit-phases RUN checks the paired no-fix audit transcripts of one such
failed run, including their already identified, readable HATCH controls.
"""

import hashlib
import json
import math
import os
import re
import sys
from collections import Counter
from pathlib import Path
from uuid import UUID

from cader_mcp import native_dwg as dwg
from cader_mcp import native_entity_identity as identity
from cader_mcp import native_entity_slots as slots
from cader_mcp import native_extended_entget as ext
from cader_mcp import native_identity_check as checks
from cader_mcp import native_model_names as model_names
from cader_mcp import native_other_types as other
from cader_mcp import native_paper_names as paper
from cader_mcp import native_reference_bands as bands
from cader_mcp import native_reference_blkrefs as blkrefs
from cader_mcp import native_reference_names as names
from cader_mcp import native_reference_origin as origin
from cader_mcp import native_reference_presence as presence
from cader_mcp import native_reference_selection as selection
from cader_mcp import native_truncation as truncation
from cader_mcp.native_failure_summary import checked_digest
from cader_mcp.sheet_font_inventory import direct

ROOT = Path(__file__).resolve().parents[1] / ".cader" / "runs"
RUN = re.compile(r"engineering-[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")


def require(ok):
    if not ok:
        raise ValueError("unverified reverse-reference evidence")


def _header(row, key):
    positions = [i for i, tag in enumerate(row) if tag == (9, key)]
    require(len(positions) == 1)
    code, value = row[positions[0] + 1]
    require(code == 2 and re.fullmatch(r"\{[0-9a-fA-F-]{36}\}", value))
    uid = UUID(value)
    require(uid.int != 0)
    return uid


def _reverse(rows, survey, model, invalid):
    # Only the named 102 group of a BLOCK_RECORD is a reverse link here.
    # Group 330 of the interrupted INSERT identifies its containing space.
    names, links, inserts = {}, {}, []
    for tags in rows[:-1]:
        data = dict(tags)
        if data[0] == "INSERT":
            require(sum(k == 2 for k, _ in tags) == 1)
            inserts.append((data[5], data[2]))
        if data[0] != "BLOCK_RECORD":
            continue
        require(data[2] not in names)
        names[data[2]] = data[5]
        group = None
        seen = False
        for code, value in tags:
            if code == 102:
                if value == "}":
                    require(group is not None)
                    group = None
                else:
                    require(
                        group is None and value in ("{BLKREFS", "{ACAD_XDICTIONARY")
                    )
                    group = value
                    if group == "{BLKREFS":
                        require(not seen)
                        seen = True
            elif code == 331 or group == "{BLKREFS":
                require(group == "{BLKREFS" and code == 331)
                require(
                    re.fullmatch("[1-9A-F][0-9A-F]{0,15}", value) and value not in links
                )
                links[value] = data[5]
        require(group is None)
    good = {h for h, k in survey.items() if k == "INSERT"}
    require(good and good <= links.keys() and good.isdisjoint(invalid))
    require(
        inserts
        and all(name in names and links.get(h) == names[name] for h, name in inserts)
    )
    references = {h: links[h] for h in model if h in good}
    require(references and invalid.isdisjoint(model))
    return references, {
        "block_records": len(names),
        "reverse_links": len(links),
        "directly_matched_insert_names": len(inserts),
        "linked_survey_inserts": len(good),
        "linked_model_inserts": len(references),
        "audited_references": len(invalid),
        "audited_without_reverse_link": len(invalid - links.keys()),
    }


def _same(left, right):
    require(
        json.dumps(left, sort_keys=True, allow_nan=False)
        == json.dumps(right, sort_keys=True, allow_nan=False)
    )


def _private(report, schema):
    require(report["schema"] == schema and report["review_only"] is True)
    for key in (
        "ok",
        "retry",
        "complete_database",
        "engineering_verified",
        "write_authorized",
        "signoff_verified",
        "plot_verified",
    ):
        require(report[key] is False)


class Evidence:
    def __init__(self, run):
        require(RUN.fullmatch(run))
        self.run = ROOT / run
        self.work = self.run / "dwg-read"
        self.first = self.work / "model-only"
        self.second = self.work / "identity-check"
        self.files = {}
        for folder in (ROOT.parent, ROOT, self.run, self.work, self.first, self.second):
            require(direct(folder) and folder.is_dir())
        self.failed()

    def failed(self):
        for path in (
            self.run / "manifest.json",
            self.work / "receipt.json",
            self.work / "identity-check-failure.json",
            *(
                d / name
                for d in (self.first, self.second)
                for name in (
                    "index.json",
                    "summary.json",
                    "entity-identity-failure.json",
                )
            ),
        ):
            require(not path.exists() and not path.is_symlink())

    def bind(self, path, limit=1 << 20):
        require(path.lstat().st_nlink == 1)
        digest = checked_digest(path, limit)
        require(self.files.setdefault(path, (digest, limit)) == (digest, limit))
        return digest

    def read(self, path, limit=1 << 20):
        digest = self.bind(path, limit)
        with path.open("rb") as stream:
            payload = stream.read(limit + 1)
        require(len(payload) <= limit and hashlib.sha256(payload).hexdigest() == digest)
        return payload

    def report(self, path):
        data = self.read(path)
        report = json.loads(data)
        require(
            data.replace(b"\r\n", b"\n")
            == json.dumps(report, indent=2, allow_nan=False).encode()
        )
        return report

    def unchanged(self):
        self.failed()
        for path, (digest, limit) in self.files.items():
            require(checked_digest(path, limit) == digest)


def _classes(
    rows, references, observations, selected, raw, audited, *, all_layers=False
):
    """Ground ordinal classes in independent 331 records, without returning names."""
    definitions = {}
    for tags in rows:
        if tags[0] != (0, "BLOCK_RECORD"):
            continue
        require(all(sum(k == code for k, _ in tags) == 1 for code in (2, 5)))
        rec = dict(tags)
        require(rec[5] not in definitions and rec[2])
        definitions[rec[5]] = rec[2]
    require(len({s.casefold() for s in definitions.values()}) == len(definitions))
    # Retain the original order across layers. Do not renumber using the
    # smaller intersection, or use a non-INSERT as a negative control.
    controls = {}
    seen = set()
    model = [v for v in observations if v.startswith(("S:", "U:S:"))]
    for index, (line, row) in enumerate(zip(selected[7:-3], model, strict=True)):
        pos, role, kind, mask = line.split(":")
        require(pos == str(index))
        if role == "T":
            require(
                mask == "10101" and row == f"U:S:{index}:ENTGET_NIL" and kind in audited
            )
            controls[pos] = (role, kind)
        else:
            domain, handle, entity = row.split(":")
            require(domain == "S" and role == "C")
            require(kind in {"00", "01", "10", "11"})
            require(
                mask
                == {"00": "01010", "01": "01100", "10": "10010", "11": "10101"}[kind]
            )
            require((entity == "INSERT") == (kind[0] == "1") == (handle in references))
            if entity != "INSERT":
                continue
            require(handle not in seen)
            seen.add(handle)
            if all_layers or kind == "11":
                controls[pos] = (role, definitions[references[handle]])
    require(seen == references.keys())

    # Source ordinals are local to one process. Reconstruct each class by
    # independently comparing the name on the block record of every control.
    count = int(raw[1].split(":")[1])
    require(
        2 <= count <= (model_names.MAX_CLASSES if all_layers else names.MAX_CLASSES)
    )
    catalog, skipped, probes, hits = {}, set(), {}, {}
    masks = []
    for (ordinal, (role, key)), entry in zip(
        controls.items(), raw[2 + count : -3], strict=True
    ):
        pos, kind, value, bits = entry.split(":")
        require(pos == ordinal and kind == role)
        require(len(bits) == count * 2 and re.fullmatch("(01|10)+", bits))
        masks.append(bits)
        if role == "T":
            require(value == key and key not in probes)
            probes[key] = bits
            continue
        if value == "-":
            # Never let an untested class become a positive or a second
            # spelling of an already tested class.
            require(key not in catalog and "1" not in bits[::2])
            # A legacy text engine may skip a non-ASCII name. Every literal
            # made of supported ASCII must have a class on either engine.
            require(not re.fullmatch(r"[a-zA-Z0-9_ $]{1,64}", key))
            skipped.add(key)
            continue
        require(
            key not in skipped
            and re.fullmatch(r"[a-zA-Z0-9_ $\u4e00-\u9fff]{1,64}", key)
        )
        index = catalog.setdefault(key, len(catalog))
        require(value == str(index) and index < count)
        require(bits == "01" * index + "10" + "01" * (count - index - 1))
        hits[key] = hits.get(key, 0) + 1

    require(len(catalog) == count and probes.keys() == audited.keys())
    require(all(2 <= n <= sum(hits.values()) - 2 for n in hits.values()))
    for i in range(count):
        yes = sum(row[2 * i] == "1" for row in masks)
        require(raw[2 + i] == f"F:{i}:{yes}:{len(masks) - yes}")
    labels = list(catalog)
    outcomes = {}
    for key, mask in probes.items():
        positives = mask[::2]
        require(positives.count("1") <= 1)
        if "1" in positives:
            outcomes[audited[key]] = labels[positives.index("1")]
    return {
        "tested": set(catalog),
        "skipped": skipped,
        "skipped_count": len(masks) - len(probes) - sum(hits.values()),
        "controls": len(masks) - len(probes),
        "matches": outcomes,
    }


def _read_names(ev, rows, refs, selected, ids, selection_info, *, default=None):
    folder = ev.second
    expanded = default is not None
    key, scope, limit = (
        ("model-names", "all_model", model_names.MAX_BYTES)
        if expanded
        else ("names", "default_layer", names.MAX_BYTES)
    )
    detail = ev.report(folder / f"{key}.json")
    schema = (
        "cader.native-model-names.v1" if expanded else "cader.native-reference-names.v1"
    )
    lines = ev.read(folder / f"{key}.txt", limit).decode("ascii")
    raw = lines.replace("\r\n", "\n").split("\n")
    require(raw.pop() == "" and raw[-3:] == ["DONE", "source.dwg:0:4", "END"])
    if expanded:
        parent = (
            ev.read(folder / "names.txt", names.MAX_BYTES).decode("ascii").splitlines()
        )
        parsed = model_names._parse(raw, selected, parent)
    else:
        parsed = names._parse(raw, selected)
    _same(
        detail,
        {
            "schema": schema,
            "scope": f"same_process_{scope}_insert_name_predicates",
            "source_sha256": selection_info["source_sha256"],
            "verification_sha256": ev.bind(folder / "verification.json"),
            "selection_sha256": ev.bind(folder / "selection.json"),
            **({"names_sha256": ev.bind(folder / "names.json")} if expanded else {}),
            "script_sha256": ev.bind(folder / "job.scr"),
            "raw_sha256": ev.bind(folder / f"{key}.txt", limit),
            "target_count": len(ids),
            "result": parsed,
            "btr_validity_verified": False,
            "geometry_verified": False,
            "complete_database": False,
            "review_only": True,
            "ok": False,
            "retry": False,
            "write_authorized": False,
            "engineering_verified": False,
            "signoff_verified": False,
            "plot_verified": False,
        },
    )
    audit = ev.read(folder / "matches.txt").decode("ascii").splitlines()[1:-1]
    audited = {line.split(":")[1]: h for line, h in zip(audit, ids, strict=True)}
    observations = ev.read(folder / "observations.txt").decode("ascii").splitlines()
    controls = _classes(
        rows, refs, observations, selected, raw, audited, all_layers=expanded
    )
    matches = len(controls["matches"])
    skipped = controls["skipped_count"]
    unknown = len(ids) - matches if skipped else 0
    _same(
        parsed,
        {
            "status": "unconfirmed" if unknown else "observed",
            "classes": len(controls["tested"]),
            "controls": controls["controls"],
            "skipped_controls": skipped,
            "calibrated_classes": len(controls["tested"]),
            "single_match": matches,
            "no_match": len(ids) - matches - unknown,
            "unknown": unknown,
            **(
                {
                    "default_classes": len(default["tested"]),
                    "additional_classes": len(controls["tested"] - default["tested"]),
                }
                if expanded
                else {}
            ),
        },
    )
    return controls, parsed


def _coverage(rows, default, model, expected):
    """Both filters queried the same targets. Reject contradictory matches."""
    regular = set()
    for row in rows:
        if row[0] != (0, "BLOCK_RECORD"):
            continue
        require(sum(code == 340 for code, _ in row) <= 1)
        data = dict(row)
        if data.get(340, "0") == "0" and not data[2].startswith("*"):
            regular.add(data[2])
    require(model["controls"] == expected and default["controls"] <= expected)
    require(
        default["tested"] <= model["tested"] and default["skipped"] <= model["skipped"]
    )
    require(model["tested"].isdisjoint(model["skipped"]))
    require(
        {
            h: label
            for h, label in model["matches"].items()
            if label in default["tested"]
        }
        == default["matches"]
    )
    available = model["tested"] | model["skipped"]
    return {
        "additional_calibrated_classes": len(model["tested"] - default["tested"]),
        "other_layer_controls": expected - default["controls"],
        "ordinary_definitions": len(regular),
        "ordinary_without_model_control": len(regular - available),
        "ordinary_without_calibration": len(regular - model["tested"]),
    }


def _bands(selected, observations, raw, tokens):
    """Recover the cuts from the E walk and audit all 12 columns separately."""
    from math import inf, isfinite

    s = [row for row in observations if row.startswith(("S:", "U:S:"))]
    default_handles = {
        slot.split(":")[1]
        for before, slot in zip(selected[7:-3], s, strict=True)
        if before.endswith(":C:11:10101")
    }
    coords = {}
    for entry in observations:
        if not entry.startswith("E:"):
            continue
        _, handle, kind, value = entry.split(":", 3)
        if kind != "INSERT":
            continue
        if handle not in default_handles:
            continue
        x, y, _ = map(float, value.split(","))
        require(isfinite(x) and isfinite(y) and handle not in coords)
        coords[handle] = (x, y)
    controls, unknown, masks = {}, {}, {}
    entries = iter(raw[7:-3])
    for n, (before, slot) in enumerate(zip(selected[7:-3], s, strict=True)):
        if not before.endswith(":10101"):
            continue
        pos, role, code, bits = next(entries, ":::").split(":")
        require(before == f"{pos}:{role}:{code}:10101" and pos == str(n))
        require(re.fullmatch("[01]{12}", bits))
        masks[pos] = bits
        if role == "C":
            _, handle, kind = slot.split(":")
            require(kind == "INSERT" and code == "11" and handle in coords)
            controls[pos] = coords.pop(handle)
        else:
            require(role == "T" and slot == f"U:S:{n}:ENTGET_NIL")
            require(code in tokens and tokens[code] not in unknown)
            unknown[tokens[code]] = bits
    require(not coords and not list(entries) and len(unknown) == len(tokens) >= 2)
    cuts = []
    for axis in range(2):
        data = sorted(p[axis] for p in controls.values())
        gaps = [j for j in range(1, len(data)) if data[j] - data[j - 1] > 0.0001]
        require(len(gaps) >= 3)
        positions = [
            min(gaps, key=lambda j: (abs(j - q * len(data) / 4), j)) for q in (1, 2, 3)
        ]
        require(
            all(
                b - a >= 2
                for a, b in zip([0, *positions], [*positions, len(data)], strict=True)
            )
        )
        cuts.append([(data[j] + data[j - 1]) / 2 for j in positions])
    for i, key in enumerate(("X1", "X2", "X3", "Y1", "Y2", "Y3")):
        axis, k = divmod(i, 3)
        t = cuts[axis][k]
        for pos, p in controls.items():
            require(abs(p[axis] - t) > 0.00001)
            require(masks[pos][2 * i : 2 * i + 2] == ("10" if p[axis] < t else "01"))
        low, high = (
            sum(b[j] == "1" for b in masks.values()) for j in (2 * i, 2 * i + 1)
        )
        require(raw[i + 1] == f"F:{key}:{low}:{high}")

    def interval(axis, bits):
        # Never assign a band when both selections or neither selected the
        # reference, or if the sequence is inconsistent with ordered cuts.
        patterns = ("101010", "011010", "010110", "010101")
        if bits not in patterns:
            return None
        i = patterns.index(bits)
        lo = cuts[axis][i - 1] + 0.00001 if i else -inf
        hi = cuts[axis][i] - 0.00001 if i < 3 else inf
        return lo, hi

    return {h: (interval(0, b[:6]), interval(1, b[6:])) for h, b in unknown.items()}


def _read_bands(ev, selected, ids, selection_info):
    folder = ev.second
    raw = ev.read(folder / "bands.txt", bands.MAX_BYTES).decode("ascii").splitlines()
    points = ev.read(folder / "observations.txt").decode("ascii").splitlines()
    parsed = bands._parse(raw, selected, points)
    _same(
        ev.report(folder / "bands.json"),
        {
            "schema": "cader.native-reference-bands.v1",
            "scope": "same_process_default_layer_insert_group10_predicates",
            "source_sha256": selection_info["source_sha256"],
            "selection_sha256": ev.bind(folder / "selection.json"),
            "verification_sha256": ev.bind(folder / "verification.json"),
            "observations_sha256": ev.bind(folder / "observations.txt"),
            "raw_sha256": ev.bind(folder / "bands.txt", bands.MAX_BYTES),
            "script_sha256": ev.bind(folder / "job.scr"),
            "target_count": len(ids),
            "result": parsed,
            "btr_validity_verified": False,
            "geometry_verified": False,
            "complete_database": False,
            "review_only": True,
            "ok": False,
            "retry": False,
            "write_authorized": False,
            "engineering_verified": False,
            "signoff_verified": False,
            "plot_verified": False,
        },
    )
    # The optional offline comparison needs all six calibrated predicate pairs.
    require(parsed.get("calibrated_pairs") == 6)
    audit = ev.read(folder / "matches.txt").decode("ascii").splitlines()[1:-1]
    tokens = {line.split(":")[1]: h for line, h in zip(audit, ids, strict=True)}
    require(len(tokens) == len(ids))
    info = _bands(selected, points, raw, tokens)
    require(parsed["x_known"] == sum(bool(x) for x, _ in info.values()))
    require(parsed["y_known"] == sum(bool(y) for _, y in info.values()))
    require(parsed["xy_known"] == sum(all(z) for z in info.values()))
    return info, parsed


def _compare_bands(a, b):
    """Compare only intervals. Equal ranks on different controls need not overlap."""
    require(a.keys() == b.keys())
    compared = disjoint = 0
    for key, first in a.items():
        second = b[key]
        if not all(first) or not all(second):
            continue
        compared += 1
        if any(
            max(u[0], v[0]) >= min(u[1], v[1])
            for u, v in zip(first, second, strict=True)
        ):
            disjoint += 1
    return {
        "paired_xy": compared,
        "disjoint": disjoint,
        "overlap": compared - disjoint,
        "unknown": len(a) - compared,
        "same_position_verified": False,
        "geometry_verified": False,
    }


def _refined(coarse, tokens, prior, data):
    """Intersect each coarse band with its own two fresh, gapped comparisons."""
    from math import inf

    bands_by_mask = {
        "1010": (-inf, -0.00011),
        "0110": (-0.00009, 0.00009),
        "0101": (0.00011, inf),
    }

    def intersect(base, bits):
        if bits not in bands_by_mask or not base:
            return None
        lower, upper = bands_by_mask[bits]
        lo, hi = max(lower, base[0]), min(upper, base[1])
        return (lo, hi) if lo + 1e-7 < hi else None

    result = {}
    masks = []
    for old, new in zip(prior[7:-3], data[5:-3], strict=True):
        require(old.rsplit(":", 1)[0] == new.rsplit(":", 1)[0])
        _, role, token, mask = new.split(":")
        require(re.fullmatch("[01]{8}", mask))
        masks.append(mask)
        if role != "T":
            require(role == "C" and token == "11")
            continue
        require(token in tokens and tokens[token] not in result)
        h = tokens[token]
        x, y = coarse[h]
        result[h] = (intersect(x, mask[:4]), intersect(y, mask[4:]))
    require(result.keys() == coarse.keys())
    for i, key in enumerate(("X1", "X2", "Y1", "Y2")):
        lo, hi = (sum(row[k] == "1" for row in masks) for k in (2 * i, 2 * i + 1))
        require(data[1 + i] == f"F:{key}:{lo}:{hi}")
    return result


def _central(info):
    return {
        h
        for h, xy in info.items()
        if all(z and -0.00009 <= z[0] < z[1] <= 0.00009 for z in xy)
    }


def _read_origin(ev, selected, ids, coarse):
    folder = ev.second
    points = ev.read(folder / "observations.txt").decode("ascii").splitlines()
    prior = ev.read(folder / "bands.txt", bands.MAX_BYTES).decode("ascii").splitlines()
    data = ev.read(folder / "origin.txt", origin.MAX_BYTES).decode("ascii").splitlines()
    parsed = origin._parse(data, selected, points, prior)
    base = ev.report(folder / "bands.json")
    _same(
        ev.report(folder / "origin.json"),
        {
            **base,
            "schema": "cader.native-reference-origin.v1",
            "scope": "same_process_default_layer_insert_origin_predicates",
            "bands_sha256": ev.bind(folder / "bands.json"),
            "raw_sha256": ev.bind(folder / "origin.txt", origin.MAX_BYTES),
            "result": parsed,
        },
    )
    require(parsed.get("calibrated_pairs") == 4)
    audit = ev.read(folder / "matches.txt").decode("ascii").splitlines()[1:-1]
    tokens = {line.split(":")[1]: h for line, h in zip(audit, ids, strict=True)}
    resolved = _refined(coarse, tokens, prior, data)
    require(parsed["x_known"] == sum(bool(x) for x, y in resolved.values()))
    require(parsed["y_known"] == sum(bool(y) for x, y in resolved.values()))
    require(parsed["xy_known"] == sum(all(t) for t in resolved.values()))
    require(parsed["near_origin"] == len(_central(resolved)))
    require(parsed["outside"] == parsed["xy_known"] - parsed["near_origin"])
    return resolved, parsed


def _paper_controls(rows, survey, refs):
    # A paper-only control must be present in the independent survey and
    # linked by exactly one 331 in a BLOCK_RECORD. Never use nested INSERTs.
    paper_ids = {h for h, k in survey.items() if k == "INSERT"} - refs.keys()
    records = {}
    flags = {}
    for tags in rows:
        d = dict(tags)
        if d[0] == "BLOCK":
            require(d[2] not in flags and sum(k == 70 for k, _ in tags) == 1)
            flags[d[2]] = int(d[70])
        elif d[0] == "BLOCK_RECORD":
            for code, h in tags:
                if code == 331 and h in paper_ids:
                    require(h not in records)
                    records[h] = d[2]
    require(records.keys() == paper_ids and set(records.values()) <= flags.keys())
    return records, flags


def _paper(raw, model_rows, controls, flags, catalog, tokens):
    """Require a complete calibration over all model and paper controls.

    A singleton contributes only to OR filters. A pattern matching a set
    of these filters is never reported as a literal name confirmation.
    """
    mode = "source.dwg:0:4"
    require(raw[0] == mode and raw[-3:] == ["DONE", mode, "END"])
    require(
        2 <= len(controls) <= paper.MAX_PAPER
        and len(model_rows) <= model_names.MAX_ITEMS
    )
    start = len(raw) - len(controls) - 3
    first = start - len(model_rows)
    require(1 < first <= 1 + paper.MAX_CLASSES * (paper.MAX_CLASSES - 1) // 2)
    names_by_index = {}
    index_by_name = {}
    counts = {}
    seen = set()
    available = catalog["tested"] | catalog["skipped"]
    require(set(controls.values()).isdisjoint(available))
    expected = []
    for row in raw[start:-3]:
        tag, h, key, bits = row.split(":")
        require(tag == "P" and h in controls and h not in seen)
        seen.add(h)
        label = controls[h]
        if flags[label] in (0, 2) and re.fullmatch(r"[a-zA-Z0-9_ $]{1,64}", label):
            idx = index_by_name.setdefault(label, str(len(index_by_name)))
            require(key == idx)
            names_by_index[key] = label
            counts[key] = counts.get(key, 0) + 1
        else:
            require(key == "-")
        expected.append((key, bits))
    require(seen == controls.keys() and len(counts) <= paper.MAX_CLASSES)
    filters = []
    for a, n in counts.items():
        if n > 1:
            filters.append((a, a))
        else:
            filters.extend(
                (a, b) for b, m in counts.items() if m == 1 and int(b) > int(a)
            )
    require(len(filters) == first - 1)
    masks = []
    targets = {}
    for prior, item in zip(model_rows, raw[first:start], strict=True):
        require(prior.rsplit(":", 1)[0] == item.rsplit(":", 1)[0])
        _, role, key, bits = item.split(":")
        if role == "T":
            require(key in tokens and tokens[key] not in targets)
            targets[tokens[key]] = bits
        else:
            require(role == "C" and key != "-")
            # All the calibrated names are absent from the model controls.
            expected.append(("-", bits))
    require(targets.keys() == set(tokens.values()) and len(tokens) >= 2)
    # Unqueried names are checked for collisions but do not supply calibration.
    require(len(model_rows) - len(targets) >= 2)
    for k, bits in expected:
        require(bits == "".join("10" if k in pair else "01" for pair in filters))
        masks.append(bits)
    masks.extend(targets.values())
    require(
        all(
            len(v) == len(filters) * 2 and re.fullmatch(r"(10|01)+", v)
            for v in targets.values()
        )
    )
    for i, (a, b) in enumerate(filters):
        require(sum(counts[k] for k in {a, b}) >= 2)
        yes = sum(bits[2 * i] == "1" for bits in masks)
        require(raw[i + 1] == f"F:{a}:{b}:{yes}:{len(masks) - yes}")
    single = {names_by_index[a] for a, b in filters if a == b}
    paired = {names_by_index[k] for pair in filters if pair[0] != pair[1] for k in pair}
    responses = {}
    for h, bits in targets.items():
        hits = {
            frozenset(names_by_index[t] for t in pair)
            for i, pair in enumerate(filters)
            if bits[2 * i] == "1"
        }
        if hits:
            require(h not in catalog["matches"])
            require(
                any(
                    all(
                        (k in pair) == (bits[i * 2] == "1")
                        for i, pair in enumerate(filters)
                    )
                    for k in counts
                )
            )
        responses[h] = hits
    info = {
        "paper_controls": len(controls),
        "excluded_controls": sum(k == "-" for k, _ in expected[: len(controls)]),
        "single_name_tests": len(single),
        "paired_name_tests": len(filters) - len(single),
        "names_in_pairs": len(paired),
        "single_name_hits": sum(
            any(len(hit) == 1 for hit in v) for v in responses.values()
        ),
        "pair_responses": sum(
            any(len(hit) == 2 for hit in v) for v in responses.values()
        ),
        "negative_for_tested_filters": sum(not v for v in responses.values()),
        "target_block_verified": False,
    }
    return (single, paired, responses), info


def _read_paper(ev, rows, survey, refs, ids, catalog):
    folder = ev.second
    parent = ev.report(folder / "model-names.json")
    data = (
        ev.read(folder / "paper-names.txt", paper.MAX_BYTES)
        .decode("ascii")
        .splitlines()
    )
    _same(
        ev.report(folder / "paper-names.json"),
        {
            **{k: v for k, v in parent.items() if k not in ("result", "names_sha256")},
            "schema": "cader.native-paper-names.v1",
            "scope": "uninterpreted_paper_control_transcript",
            "model_names_sha256": ev.bind(folder / "model-names.json"),
            "survey_sha256": ev.bind(ev.work / "native.txt"),
            "raw_sha256": ev.bind(folder / "paper-names.txt", paper.MAX_BYTES),
        },
    )
    prior = (
        ev.read(folder / "model-names.txt", model_names.MAX_BYTES)
        .decode("ascii")
        .splitlines()
    )
    model_rows = prior[2 + parent["result"]["classes"] : -3]
    controls, flags = _paper_controls(rows, survey, refs)
    audit = ev.read(folder / "matches.txt").decode("ascii").splitlines()[1:-1]
    tokens = {line.split(":")[1]: h for line, h in zip(audit, ids, strict=True)}
    return _paper(data, model_rows, controls, flags, catalog, tokens)


def _common_paper(a, b):
    one, pairs, left = a
    other, more, right = b
    require(left.keys() == right.keys() and one == other and pairs == more)
    return {
        "shared_single_name_tests": len(one),
        "shared_names_in_pairs": len(pairs),
        "same_filter_response": sum(left[h] == right[h] for h in left),
        "target_block_verified": False,
    }


def _common_names(a, b):
    # Ordinals can change across runs. Compare the literal names in memory
    # only, after resolving the target identity separately in both processes.
    left, right = a["matches"], b["matches"]
    both = left.keys() & right.keys()
    same = sum(left[h] == right[h] for h in both)
    return {
        "shared_calibrated_classes": len(a["tested"] & b["tested"]),
        "matched_in_both": len(both),
        "same_class": same,
        "differing_class": len(both) - same,
        "matched_in_one": len(left.keys() ^ right.keys()),
        "target_block_verified": False,
        "geometry_verified": False,
    }


def _presence(raw, selected, observed, labels, line_ids, tokens):
    """Compare literal host responses, never infer a stored or missing group."""
    require(raw[0].lower() == "source.dwg:0:4" and raw[-3:] == ["DONE", raw[0], "END"])
    domain = []
    controls = {"A": "101010", "B": "101001", "L": "010100"}
    seen = set()
    for i, (flags, row) in enumerate(zip(selected[7:-3], observed, strict=True)):
        ix, kind, key, mask = flags.split(":")
        require(ix == str(i))
        if kind == "T":
            require(row == f"U:S:{i}:ENTGET_NIL" and mask == "10101" and key in tokens)
            domain.append((ix, kind, key))
            continue
        phase, h, obj = row.split(":")
        require(kind == "C" and phase == "S" and h not in seen)
        seen.add(h)
        require(
            (obj == "INSERT") == (h in labels) and (obj == "LINE") == (h in line_ids)
        )
        if obj == "INSERT":
            name = labels[h]
            require(name and key in ("10", "11"))
            domain.append((ix, kind, "A" if re.match("[A-Za-z]", name) else "B"))
        elif obj == "LINE":
            require(key in ("00", "01"))
            domain.append((ix, kind, "L"))
    require(labels.keys() <= seen and len(domain) <= presence.MAX_ITEMS)
    require(len(raw) == len(domain) + 10)
    sizes = []
    for name, line in zip(presence.FILTERS, raw[1:7], strict=True):
        tag, key, v = line.split(":")
        require((tag, key) == ("F", name))
        if v in {"NIL", "ERROR", "TYPE"}:
            sizes.append(None)
        else:
            require(re.fullmatch("[1-9][0-9]{0,3}", v) and int(v) <= len(domain))
            sizes.append(int(v))
    truth = []
    counts = [0] * 6
    responses = {}
    for expected, line in zip(domain, raw[7:-3], strict=True):
        index, role, key, bits = line.split(":")
        require((index, role, key) == expected)
        for j, (bit, size) in enumerate(zip(bits, sizes, strict=True)):
            require(bit in ("-" if size is None else "01"))
            counts[j] += int(bit == "1")
        if role == "T":
            require(tokens[key] not in responses)
            responses[tokens[key]] = bits
        else:
            truth.append((controls[key], bits))
    require(len(responses) == len(tokens) and set(responses) == set(tokens.values()))
    require(all(n is None or n == counts[j] for j, n in enumerate(sizes)))
    population = {k: sum(a == code for a, b in truth) for k, code in controls.items()}
    require(min(population.values()) >= 2)
    good = [
        size is not None and all(a[i] == b[i] for a, b in truth)
        for i, size in enumerate(sizes)
    ]

    # Observe each available positive test independently. The first two
    # complement pairs can fail to cover a missing group on some hosts.
    def hits(i):
        return sum(m[i] == "1" for m in responses.values()) if good[i] else None

    def conflict(m):
        return (
            any(good[j] and good[j + 1] and m[j] == m[j + 1] for j in (0, 2))
            or (good[0] and good[2] and m[0:3:2] == "01")
            or (
                all(good[4:])
                and (m[4:] == "11" or (good[2] and (m[2] == "1") != ("1" in m[4:])))
            )
        )

    bad = {h for h, m in responses.items() if conflict(m)}
    tested = good[0] and good[2] and all(good[4:])
    masks = {
        h: tuple(bit if ok else None for bit, ok in zip(m, good, strict=True))
        for h, m in responses.items()
        if h not in bad
    }
    return (good, masks), {
        "healthy_insert_controls": population["A"] + population["B"],
        "missing_group_line_controls": population["L"],
        "calibrated": dict(zip(presence.FILTERS, good, strict=True)),
        "any_matches": hits(0),
        "nonempty_matches": hits(2),
        "exclusive_prefix_matches": sum(
            m[4:] in ("01", "10") for m in responses.values()
        )
        if all(good[4:])
        else None,
        "no_positive_response": sum(
            m[0] == m[2] == "0" and m[4:] == ("0", "0") for m in masks.values()
        )
        if tested
        else None,
        "any_only": sum(
            m[0] == "1" and m[2] == "0" and m[4:] == ("0", "0") for m in masks.values()
        )
        if tested
        else None,
        "conflicting_responses": len(bad),
        "stored_group_verified": False,
        "target_block_verified": False,
    }


def _read_presence(ev, rows, survey, refs, ids, selected, parent):
    b = ev.second
    _same(
        ev.report(b / "presence.json"),
        {
            **{k: v for k, v in parent.items() if k != "result"},
            "schema": "cader.native-reference-presence.v1",
            "scope": "uninterpreted_model_group2_transcript",
            "selection_sha256": ev.bind(b / "selection.json"),
            "observations_sha256": ev.bind(b / "observations.txt"),
            "raw_sha256": ev.bind(b / "presence.txt", presence.MAX_BYTES),
        },
    )
    raw = (
        ev.read(b / "presence.txt", presence.MAX_BYTES)
        .decode("ascii")
        .replace("\r\n", "\n")
        .split("\n")
    )
    require(raw.pop() == "")
    names = {
        dict(row)[5]: dict(row)[2] for row in rows if row[0] == (0, "BLOCK_RECORD")
    }
    labels = {h: names[ref] for h, ref in refs.items()}
    line_ids = {h for h, k in survey.items() if k == "LINE"}
    observed = [
        r
        for r in ev.read(b / "observations.txt").decode("ascii").splitlines()
        if r.startswith(("S:", "U:S:"))
    ]
    audit = ev.read(b / "matches.txt").decode("ascii").splitlines()[1:-1]
    tokens = {line.split(":")[1]: h for line, h in zip(audit, ids, strict=True)}
    return _presence(raw, selected, observed, labels, line_ids, tokens)


def _blkrefs(rows, raw, expected, observed, refs):
    """Check anonymous record classes without equating ordinals across processes."""
    result = blkrefs._parse(raw, expected)
    require(result["status"] == "done" and result["control_count"] == len(refs))
    require(len(expected) == len(observed))
    # _reverse already validates the 102 groups, their nesting, and unique
    # 331 links. Only compare non-layout populations, never table positions.
    records = {}
    layouts = set()
    for row in rows:
        if row[0] != (0, "BLOCK_RECORD"):
            continue
        fields = dict(row)
        handle = fields[5]
        require(handle not in records and handle not in layouts)
        if fields.get(340, "0") != "0":
            layouts.add(handle)
            require(not any(code == 331 for code, _ in row))
        else:
            records[handle] = sum(code == 331 for code, _ in row)
    require(len(layouts) == 2 and layouts.isdisjoint(records))
    sizes, mapping, controls = {}, {}, set()
    missed = 0
    for line in raw[2:-3]:
        kind, number, value = line.split(":")
        if kind == "B":
            sizes[number] = int(value)
        elif kind == "C":
            tag, h, typ = observed[int(number)].split(":")
            require(tag == "S" and typ == "INSERT" and h in refs and h not in controls)
            controls.add(h)
            key = refs[h]
            require(
                mapping.setdefault(key, value) == value
                and key in records
                and sizes[value] == records[key]
            )
        else:
            # A first positive target needs separate investigation. Do not let
            # this absence-only comparison promote it to a resolved reference.
            require(kind == "T" and value == "-")
            missed += 1
    require(
        controls == refs.keys()
        and len(set(mapping.values())) == len(mapping)
        and Counter(records.values()) == Counter(sizes.values())
    )
    return result, {
        "record_classes": len(sizes),
        "record_populations_match": True,
        "control_target_classes": len(mapping),
        "matching_model_controls": len(controls),
        "unmatched_audit_tokens": missed,
        "layout_records_excluded": len(layouts),
        "target_block_verified": False,
        "review_only": True,
    }


def _read_blkrefs(
    ev, rows, expected, refs, parent, *, other_types=False, extended=False, roles=None
):
    b = ev.second
    require(other_types or (not extended and roles is None))
    script = ev.read(b / "job.scr")
    if roles is not None:
        # Bind all v8 evidence when present. Never accept an incomplete v8
        # receipt as an older read, or an extension beside a v7 script.
        has_extension = script == blkrefs._script(
            b, expected, other_types=True, extended=True
        )
        require(not extended or has_extension)
        extended = has_extension
        if not extended:
            for path in (b / "extended.txt", b / "extended.json"):
                require(not path.exists() and not path.is_symlink())
    require(
        len(script) <= blkrefs.MAX_SCRIPT
        and (
            (not other_types and script == blkrefs._script(b, expected))
            or (
                not extended
                and script == blkrefs._script(b, expected, other_types=True)
            )
            or script == blkrefs._script(b, expected, other_types=True, extended=True)
        )
    )
    raw = (
        ev.read(b / "blkrefs.txt", blkrefs.MAX_BYTES)
        .decode("ascii")
        .replace("\r\n", "\n")
        .split("\n")
    )
    require(raw.pop() == "")
    observed = [
        s
        for s in ev.read(b / "observations.txt").decode("ascii").splitlines()
        if s.startswith(("S:", "U:S:"))
    ]
    result, summary = _blkrefs(rows, raw, expected, observed, refs)
    _same(
        ev.report(b / "blkrefs.json"),
        {
            **parent,
            "schema": "cader.native-reference-blkrefs.v1",
            "scope": "uninterpreted_block_record_reverse_links",
            "selection_sha256": ev.bind(b / "selection.json"),
            "observations_sha256": ev.bind(b / "observations.txt"),
            "raw_sha256": ev.bind(b / "blkrefs.txt", blkrefs.MAX_BYTES),
            "result": result,
        },
    )
    captured = {} if roles is not None else None
    if other_types:
        summary["other_types"] = _read_other(ev, rows, observed, raw, roles=captured)
    if extended:
        summary["extended_entget"] = _read_extended(ev, raw, expected)
    if roles is not None:
        roles.update(captured)
    return summary


def _field(row, key):
    values = [v for k, v in row if k == key]
    require(len(values) == 1)
    return values[0]


def _other_prefix(rows):
    """Strict ACAD_TABLE/HATCH profile for this pair of failed surveys."""
    records = []
    tables = {}
    links = {}
    model = None
    class_counts = []
    for row in rows[:-1]:
        kind = row[0][1]
        if kind == "CLASS" and (
            dict(row).get(1) == "ACAD_TABLE" or dict(row).get(2) == "AcDbTable"
        ):
            require(_field(row, 1) == "ACAD_TABLE" and _field(row, 2) == "AcDbTable")
            require(_field(row, 281) == 1)
            class_counts.append(_field(row, 91))
        if kind != "BLOCK_RECORD":
            continue
        key, name = _field(row, 5), _field(row, 2)
        _field(row, 340)
        space = truncation._owner_kind(dict(row))
        if space == "model_space":
            require(model is None)
            model = key
        if space != "block_definition":
            continue
        # _reverse has already rejected out-of-group or duplicate 331s.
        members = [v for k, v in row if k == 331]
        index = str(len(records))
        records.append((key, len(members)))
        for handle in members:
            require(handle not in links)
            links[handle] = index
        if re.fullmatch(r"\*T[0-9]+", name):
            require(len(members) == 1 and key not in tables)
            tables[key] = name
    require(model and tables and class_counts == [len(tables)])
    # Inspect the complete anonymous bodies in BLOCKS and the complete
    # model HATCH records in the readable prefix only. Never repair the tail.
    verified = set()
    hatches = set()
    body = None
    in_entities = False
    for row in rows[:-1]:
        kind = row[0][1]
        if row[:2] == [(0, "SECTION"), (2, "ENTITIES")]:
            require(body is None and not in_entities)
            in_entities = True
        if in_entities:
            if kind == "HATCH" and _field(row, 330) == model:
                key = _field(row, 5)
                require(key not in hatches)
                hatches.add(key)
            continue
        if kind == "BLOCK" and dict(row).get(330) in tables:
            owner = _field(row, 330)
            require(body is None and owner not in verified)
            require(_field(row, 2) == tables[owner] and _field(row, 70) == 1)
            body = Counter()
        elif body is not None:
            require(_field(row, 330) == owner)
            if kind == "ENDBLK":
                require(body == Counter(LINE=9, MTEXT=5))
                verified.add(owner)
                body = None
            else:
                body[kind] += 1
    require(body is None and verified == tables.keys() and hatches and in_entities)
    return records, links, verified, hatches


def _other_profile(rows, observed, reverse, raw, audited, *, roles=None):
    """Recompute every O field observable in this narrow historical profile.

    DXF order is an extra consistency check, not proof that a numeric class
    is a handle. An actual 342 hit would be a new finding needing review.
    """
    parsed = other._parse(raw, observed, reverse)
    require(parsed["status"] == "done")
    records, links, tables, prefix = _other_prefix(rows)
    index = {j: s.split(":")[1] for j, s in enumerate(observed) if s.endswith(":OTHER")}
    # Cross-check the order hypothesis on every healthy INSERT and size.
    sizes = [f"B:{i}:{n}" for i, (_, n) in enumerate(records)]
    require(reverse[2 : 2 + len(sizes)] == sizes)
    seen = set()
    for line in reverse:
        if line.startswith("C:"):
            _, position, cls = line.split(":")
            phase, h, typ = observed[int(position)].split(":")
            require((phase, typ) == ("S", "INSERT") and links.get(h) == cls)
            seen.add(cls)
    require(len(seen) >= 2)
    positives = set()
    negatives = set()
    other_kinds = {}
    items = [line for line in raw if line.startswith("O:")]
    for (j, h), line in zip(index.items(), items, strict=True):
        if h in links:
            cls = links[h]
            key, count = records[int(cls)]
            require(
                count == 1
                and key in tables
                and key not in positives
                and cls not in seen
            )
            require(line == f"O:{j}:ACAD_TABLE:{cls}:?:{cls}")
            positives.add(key)
            other_kinds[h] = "ACAD_TABLE"
        else:
            require(line == f"O:{j}:HATCH:-:-:-" and h not in negatives)
            negatives.add(h)
            other_kinds[h] = "HATCH"
    require(positives == tables and prefix <= audited <= negatives)
    count, n = len(positives), len(negatives)
    result = {
        "status": "done",
        "observed": count + n,
        "types": {"ACAD_TABLE": count, "HATCH": n},
        "linked_types": {"ACAD_TABLE": count},
        "linked": count,
        "unlinked": n,
        "pointer_matches": 0,
        "group2_matches": count,
        "pointer_unresolved": count,
        "group2_unresolved": 0,
    }
    _same(parsed, result)
    if roles is not None:
        # Reuse only the exact O rows proven above, never a count or a class
        # ordinal compared across processes. No audited unreadable row enters.
        model = {}
        for line in observed:
            if line.startswith("S:"):
                _, h, kind = line.split(":")
                require(h not in model)
                model[h] = other_kinds[h] if kind == "OTHER" else kind
        roles.update(
            model=model,
            tables=tables,
            links={h: records[int(i)][0] for h, i in links.items()},
        )
    return result, {
        "observed": count + n,
        "acad_table": count,
        "hatch": n,
        "matched_anonymous_table_bodies": count,
        "group2_matches": count,
        "group342_unresolved": count,
        "group342_matches": 0,
        "hatch_in_dxf_prefix": len(prefix),
        "hatch_in_both_audits": len(audited),
        "hatch_observation_only": len(negatives - audited),
        "target_block_verified": False,
        "geometry_verified": False,
        "review_only": True,
    }


def _hatch_ids(data):
    before, body = data.decode("utf-16le").split("_.AUDIT")
    require(before and "_.QUIT" in body)
    body = body.split("_.QUIT")[0]
    hits = re.findall(r"AcDbHatch\(([A-Fa-f0-9]{1,16})\)", body)
    require(hits and body.count("AcDbHatch(") == len(hits))
    return Counter(h.upper() for h in hits)


def _read_other(ev, rows, observed, reverse, *, roles=None):
    b = ev.second
    first = _hatch_ids(ev.read(ev.first / "console.log"))
    second = _hatch_ids(ev.read(b / "console.log"))
    audit = ev.report(b / "entity-identity.json")["audit"]
    require(first == second and set(first.values()) == {4})
    require(audit["errors"] == 2 * len(first) + audit["invalid_reference_ids"])
    raw = (
        ev.read(b / "other-types.txt", other.MAX_BYTES)
        .decode("ascii")
        .replace("\r\n", "\n")
        .split("\n")
    )
    require(raw.pop() == "")
    result, summary = _other_profile(
        rows, observed, reverse, raw, set(first), roles=roles
    )
    _same(
        ev.report(b / "other-types.json"),
        {
            "schema": "cader.native-other-types.v1",
            "scope": "readable_model_other_only",
            "source_sha256": ev.bind(ev.run / "source.dwg", 16 << 20),
            "selection_sha256": ev.bind(b / "selection.json"),
            "observations_sha256": ev.bind(b / "observations.txt"),
            "verification_sha256": ev.bind(b / "verification.json"),
            "script_sha256": ev.bind(b / "job.scr"),
            "raw_sha256": ev.bind(b / "other-types.txt", other.MAX_BYTES),
            "blkrefs_sha256": ev.bind(b / "blkrefs.json"),
            "target_count": sum(s.startswith("U:S:") for s in observed),
            "result": result,
            "btr_validity_verified": False,
            "geometry_verified": False,
            "complete_database": False,
            "review_only": True,
            "ok": False,
            "retry": False,
            "write_authorized": False,
            "engineering_verified": False,
            "signoff_verified": False,
            "plot_verified": False,
        },
    )
    return summary


def _read_extended(ev, reverse, expected):
    """Accept only this observed all-nil outcome, never a new positive claim."""
    b = ev.second
    parent = ev.report(b / "other-types.json")
    require(parent["target_count"] == 5 and parent["result"]["status"] == "done")
    data = ev.read(b / "extended.txt", ext.MAX_BYTES)
    raw = data.decode("ascii").replace("\r\n", "\n").split("\n")
    require(raw.pop() == "")
    parsed = ext._parse(raw, reverse, expected)
    # Reconstruct the two controls from the sealed normal INSERT classes.
    controls = [s.split(":")[1:] for s in reverse if s.startswith("C:")]
    a, cls = controls[0]
    second = next(k for k, v in controls if v != cls)
    keys = [value for phase, value in expected if phase == "T"]
    require(len(keys) == 5 and set(keys) == set("01234"))
    require(
        raw
        == [
            reverse[0],
            f"P:{a}:{second}:PASS:PASS",
            *(f"T:{i}:NIL" for i in range(5)),
            "DONE",
            reverse[0],
            "END",
        ]
    )
    result = {
        "status": "done",
        "controls_verified": True,
        "attempted": 5,
        "outcomes": {
            "nil": 5,
            "error": 0,
            "invalid": 0,
            "no_name": 0,
            "empty": 0,
            "present": 0,
        },
    }
    _same(parsed, result)
    _same(
        ev.report(b / "extended.json"),
        {
            **parent,
            "schema": "cader.native-extended-entget.v1",
            "scope": "existing_unreadable_identity_only",
            "other_types_sha256": ev.bind(b / "other-types.json"),
            "raw_sha256": ev.bind(b / "extended.txt", ext.MAX_BYTES),
            "result": result,
        },
    )
    return {
        "healthy_insert_controls": 2,
        "extended_attempts": 5,
        "extended_nil": 5,
        "target_block_verified": False,
        "source_field_loss_verified": False,
    }


def _table_body(group, label):
    """Keep ordered decoded tags. Mask the three checked label values only."""
    record, begin, *members, end = group
    require(_field(record, 2) == _field(begin, 2) == _field(begin, 3) == label)
    require(_field(begin, 70) == 1 and end[0] == (0, "ENDBLK"))
    require(Counter(r[0][1] for r in members) == Counter(LINE=9, MTEXT=5))
    owner = _field(record, 5)
    for row in group:
        require(row is record or _field(row, 330) == owner)
        require(all(math.isfinite(v) for _, v in row if isinstance(v, float)))
    for row in members:
        keys = (10, 20, 30)
        if row[0][1] == "LINE":
            keys += (11, 21, 31)
        else:
            _field(row, 1)
            keys += (40,)
        require(all(math.isfinite(_field(row, k)) for k in keys))

    # Preserve field positions. Matching names alone never join two records.
    return {
        "record": [(k, None if k == 2 else v) for k, v in record],
        "boundary": ([(k, None if k in (2, 3) else v) for k, v in begin], end),
        "member_ids": [_field(row, 5) for row in members],
        "members": members,
    }


def _role_inventory(rows, survey, refs, invalid, captured):
    """Partition all verified 331 links. Never join a nested or paper control
    to a readable model entity solely because it has the same identifier.
    """
    model, tables, links = (captured[k] for k in ("model", "tables", "links"))
    require(
        len(invalid) == 5
        and invalid.isdisjoint(model)
        and invalid.isdisjoint(links)
        and invalid.isdisjoint(survey)
    )
    # _reverse already checked the unique, grouped 331s. The O evidence
    # accounts for *every* OTHER in the verified S/E observation.
    roles = {}
    for h, kind in model.items():
        if kind in dwg.CORE:
            require(survey.get(h) == kind)
        else:
            require(kind in ("ACAD_TABLE", "HATCH") and h not in survey)
        if kind == "INSERT":
            roles[h] = "model_insert"
        elif kind == "ACAD_TABLE":
            require(links[h] in tables)
            roles[h] = "acad_table"
        else:
            require(h not in links)
    require({h: links[h] for h in model if model[h] == "INSERT"} == refs)
    paper_ids = {h for h, k in survey.items() if k == "INSERT"} - refs.keys()
    require(paper_ids.isdisjoint(model))
    roles.update(dict.fromkeys(paper_ids, "paper_insert"))

    names, spaces, groups, seen = {}, {}, {}, set()
    active = None
    # _locate already proves section, BLOCK/ENDBLK and entity boundaries.
    # The final interrupted INSERT has an owner only. Never consume it here.
    for row in rows[:-1]:
        require(
            not any(
                v in invalid
                for k, v in row
                if k in (5, 105, 480, 481, 1005) or 320 <= k <= 369 or 390 <= k <= 399
            )
        )
        kind = row[0][1]
        if kind == "SECTION" or not any(k == 5 for k, _ in row):
            continue
        h = _field(row, 5)
        require(h not in seen and h not in invalid)
        seen.add(h)
        if h in model:
            require(kind == model[h] and spaces[_field(row, 330)] == "model_space")
        if kind == "BLOCK_RECORD":
            names[h] = _field(row, 2)
            spaces[h] = truncation._owner_kind(dict(row))
            if h in tables:
                groups[h] = [row]
        elif kind == "BLOCK" and _field(row, 330) in tables:
            active = _field(row, 330)
            require(len(groups[active]) == 1)
            groups[active].append(row)
        elif active is not None:
            groups[active].append(row)
            if kind == "ENDBLK":
                active = None
        elif kind == "INSERT":
            space = spaces[_field(row, 330)]
            require(names[links[h]] == _field(row, 2))
            if space == "block_definition":
                require(h not in survey and h not in model)
                roles[h] = "nested_insert"
            else:
                require(
                    roles[h]
                    == ("model_insert" if space == "model_space" else "paper_insert")
                )
        if h in links:
            # In this narrow profile the readable ACAD_TABLEs are all past
            # the break. A complete table would require direct field checks.
            require(kind == "INSERT")
    require(active is None and roles.keys() == links.keys())
    require(len(names) == len({n.casefold() for n in names.values()}))
    require(tables == groups.keys())
    require(all((r == "acad_table") == (links[h] in tables) for h, r in roles.items()))
    bodies = {key: _table_body(group, names[key]) for key, group in groups.items()}
    owners = {links[h]: h for h in roles if roles[h] == "acad_table"}
    require(
        owners.keys() == tables
        and len(owners) == list(roles.values()).count("acad_table")
    )
    return {
        "model": model,
        "links": links,
        "roles": roles,
        "names": names,
        "bodies": bodies,
        "owners": owners,
    }


def _body_differences(left, right, keys):
    # These are overlapping counts, not a tolerance test. A change anywhere
    # in the member sequence, including an ID or owner, changes its tags.
    result = {
        "compared": len(keys),
        "record_tags_differ_except_name": 0,
        "boundary_tags_differ_except_name": 0,
        "member_identifiers_or_order_differ": 0,
        "member_tags_differ": 0,
        "member_tags_equal": 0,
        "all_tags_equal_except_names": 0,
    }
    for key in keys:
        x, y = left[key], right[key]
        result["record_tags_differ_except_name"] += x["record"] != y["record"]
        result["boundary_tags_differ_except_name"] += x["boundary"] != y["boundary"]
        result["member_identifiers_or_order_differ"] += (
            x["member_ids"] != y["member_ids"]
        )
        result["member_tags_differ"] += x["members"] != y["members"]
        result["member_tags_equal"] += x["members"] == y["members"]
        result["all_tags_equal_except_names"] += x == y
    return result


def _anonymous_changes(a, b):
    # Compare full bodies only for the same ACAD_TABLE member and the same
    # unique record key. Count label collisions separately, never as matches.
    x, y = a["owners"], b["owners"]
    common = x.keys() & y.keys()
    paired = {k for k in common if x[k] == y[k]}
    renamed = {k for k in paired if a["names"][k] != b["names"][k]}
    left = {a["names"][k]: k for k in x}
    right = {b["names"][k]: k for k in y}
    labels = left.keys() & right.keys()
    return {
        "shared_names": len(labels),
        "same_name_different_record": sum(left[k] != right[k] for k in labels),
        "same_name_different_referrer": sum(x[left[k]] != y[right[k]] for k in labels),
        "shared_records": len(common),
        "same_record_different_referrer": len(common - paired),
        "same_record_and_referrer": len(paired),
        "changed_name": _body_differences(a["bodies"], b["bodies"], renamed),
        "unchanged_name": _body_differences(a["bodies"], b["bodies"], paired - renamed),
    }


def _role_changes(a, b):
    x, y = a["model"], b["model"]
    shared = x.keys() & y.keys()
    mismatch = {h for h in shared if x[h] != y[h]}
    links = a["links"].keys() & b["links"].keys()
    same = {}
    for role in ("model_insert", "paper_insert", "nested_insert", "acad_table"):
        matching = {h for h in links if a["roles"][h] == b["roles"][h] == role}
        stable = sum(a["links"][h] == b["links"][h] for h in matching)
        same[role] = {
            "shared": len(matching),
            "same_record_identifier": stable,
            "different_record_identifier": len(matching) - stable,
        }
    changed = {h for h in links if a["roles"][h] != b["roles"][h]}
    across_types = sum("acad_table" in (a["roles"][h], b["roles"][h]) for h in changed)
    require(len(links) == len(changed) + sum(v["shared"] for v in same.values()))
    return {
        "scope": "readable_model_and_complete_prefix_reverse_links",
        "model": {
            "shared_handles": len(shared),
            "different_types": len(mismatch),
            "different_types_involving_insert": sum(
                "INSERT" in (x[h], y[h]) for h in mismatch
            ),
        },
        "reverse_links": {
            "shared_handles": len(links),
            "different_types": across_types,
            "insert_scope_changed": len(changed) - across_types,
            "same_role": same,
        },
        "anonymous_tables": _anonymous_changes(a, b),
        "comparison": "ordered_decoded_tags_no_tolerance",
        "excluded_unreadable_per_revision": 5,
        "source_identity_verified": False,
        "target_block_verified": False,
        "geometry_verified": False,
        "review_only": True,
    }


def _audit_events(rows, step):
    """One observed Chinese audit phase. Every problem has a paired status."""
    require(next(rows, None) == f"第 {step} 阶段图元核查")
    progress = rf"阶段 {step} 已核查 ([1-9][0-9]{{0,5}}) +个对象"
    events = []
    checkpoint = None
    for _ in range(7 if step == 1 else 12):
        line = next(rows, "")
        # The first progress marker and the subsequent diagnosis share a
        # physical line. Do not silently strip unknown text before an ID.
        marker = re.match(progress, line)
        if marker:
            require(checkpoint is None)
            checkpoint = (len(events), int(marker[1]))
            line = line[marker.end() :]
        match = re.fullmatch(
            r"(AcDbHatch|AcDbBlockReference)\(([1-9A-F][0-9A-F]{0,15})\) +(.+)", line
        )
        require(match is not None)
        kind, handle, message = match.groups()
        require(re.fullmatch(rf"{kind}\({handle}\) +未修复。", next(rows, "")))
        if kind == "AcDbHatch":
            require(message in ("无闭合的图案填充边界环", "显示了 0 条直线"))
            tag = "open_loop" if message == "无闭合的图案填充边界环" else "zero_lines"
        else:
            require(step == 2 and message == "BTR Id invalid")
            tag = "invalid_reference"
        events.append((handle, tag))
    end = re.fullmatch(progress, next(rows, ""))
    require(checkpoint and end and checkpoint[1] < int(end[1]) <= slots.LIMIT)
    require(len({h for h, _ in events}) == len(events))
    hatches = [tag for _, tag in events if tag != "invalid_reference"]
    require(hatches == ["open_loop"] * 5 + ["zero_lines"] * 2)
    require(checkpoint[0] == len(events) - 2)
    require(all(tag == "zero_lines" for _, tag in events[-2:]))
    return events, (checkpoint[1], int(end[1]))


def _audit_transcript(raw, script):
    """Check command echoes and both stages for the v7/v8 console format."""
    text = raw.decode("utf-16le")
    require("\x00" not in text and text.endswith("\r\n"))
    require(text.count("_.AUDIT") == text.count("_.QUIT") == 1)
    require(
        script[-6:]
        == [
            "(ni-mode)",
            "_.AUDIT",
            "_No",
            '(progn (ni-mode) (write-line "END" nia) (close nia) (princ))',
            "_.QUIT",
            "_Y",
        ]
    )
    prompt = "命令: "
    lines = text.split("\r\n")
    require(not any("\r" in s or "\n" in s for s in lines))
    echoes = [s[len(prompt) :] for s in lines if s.startswith(prompt)]
    require(echoes == ["输入 BACKSPACE 以终止脚本。", *script[:-4], *script[-3:-1]])
    before, section = text.split(prompt + "_.AUDIT\r\n")
    require(before.endswith('命令: (ni-mode)\r\n"source.dwg:0:4"\r\n\r\n'))
    require(
        not any(
            s in before
            for s in (
                "BTR Id invalid",
                "未修复。",
                "共发现 ",
                "已删除 ",
                "阶段图元核查",
                "_Yes",
                "_No",
            )
        )
    )
    require(not re.search(r"AcDb[A-Za-z0-9]+\(", before))
    require(len(section) <= 8192)
    # Blank separators are fine between sections, not inside a pair.
    require(not re.search(r"\r\n\r\n[^\r\n]*未修复。", section))
    rows = iter(s for s in section.split("\r\n") if s)
    for expected in (
        "是否更正检测到的任何错误？[是(Y)/否(N)] <N>: _No",
        "CoreHeartBeat",
        "核查表头",
        "核查表",
    ):
        require(next(rows, None) == expected)
    first, progress = _audit_events(rows, 1)
    second, repeated = _audit_events(rows, 2)
    require(progress == repeated)
    require(first == [(h, k) for h, k in second if k != "invalid_reference"])
    require(next(rows, None) == "核查块")
    blocks = re.fullmatch(r" 已核查 ([1-9][0-9]{0,2}) +个块", next(rows, ""))
    require(blocks is not None)
    require(
        list(rows)
        == [
            "正在核查 AcDsRecords",
            "共发现 19 个错误，已修复 0 个",
            "已删除 0 个对象",
            prompt + script[-3],
            prompt + "_.QUIT",
            "_Y",
            "是否确实要放弃对图形所做的全部修改？? <N> _Y",
            "LogFilePath has been restored to ''.",
        ]
    )
    return second, progress, int(blocks[1])


def _audit_sequence(observations, positions, events):
    # Positions come from the verified S/E bijection and handent matches.
    # Never infer which object a missing row refers to from audit order.
    slots_by_key = {
        (phase, str(i)): h
        for h, pair in positions.items()
        for phase, i in zip("SE", pair, strict=True)
    }
    require(len(positions) == 5 and len(slots_by_key) == 10)
    expected = [h for h, _ in events]
    hatches = set(expected) - positions.keys()
    seen = {"S": [], "E": []}
    for row in observations:
        if row.startswith("U:"):
            _, phase, ordinal, state = row.split(":")
            require(state == "ENTGET_NIL" and (phase, ordinal) in slots_by_key)
            seen[phase].append(slots_by_key.pop((phase, ordinal)))
        else:
            phase, h, kind, *_ = row.split(":")
            if h in hatches:
                require(kind == "OTHER")
                seen[phase].append(h)
    # This is a consistency check for the audited subset of these failed
    # revisions only. No ordering rule for arbitrary drawings is assumed.
    require(not slots_by_key and seen["E"] == expected == seen["S"][::-1])


def _audit_summary(single):
    ev = single["evidence"]
    summary = single["summary"]
    controls = summary["native_reverse_controls"]
    expected = single["ids"]
    positions = single["audit_slots"]
    require(single["tail"] in expected and expected == positions.keys())
    require(
        summary["audited_references"]
        == summary["audited_without_reverse_link"]
        == controls["unmatched_audit_tokens"]
        == len(expected)
        == 5
    )
    transcripts = []
    for folder in (ev.first, ev.second):
        require(
            ev.read(folder / "identity-audit.txt")
            == b"source.dwg:0:4\r\n" * 2 + b"END\r\n"
        )
        # _study already matched both complete scripts, verified their
        # respective identity digests, and bound every raw file read here.
        script = ev.read(folder / "job.scr").decode("ascii").splitlines()
        transcript = _audit_transcript(ev.read(folder / "console.log"), script)
        events, _, blocks = transcript
        require(blocks == controls["record_classes"] == summary["block_records"] - 2)
        invalid = [h for h, k in events if k == "invalid_reference"]
        require(set(invalid) == expected and invalid[0] == single["tail"])
        require(
            all(
                single["roles"]["model"].get(h) == "HATCH"
                for h, tag in events
                if tag != "invalid_reference"
            )
        )
        observations = ev.read(folder / "observations.txt").decode("ascii").splitlines()
        _audit_sequence(observations[1:-1], positions, events)
        transcripts.append(transcript)
    require(transcripts[0] == transcripts[1])
    sequence, _, checked_blocks = transcripts[0]
    counts = Counter(tag for _, tag in sequence)
    hatch_count = counts["open_loop"] + counts["zero_lines"]
    require(controls["other_types"]["hatch_in_both_audits"] == hatch_count)
    hatch_counts = {
        "open_loop": counts["open_loop"],
        "zero_displayed_lines": counts["zero_lines"],
    }
    # Each hatch occurs in both phases and each reference only in phase 2.
    diagnostics = hatch_count + len(sequence)
    ev.unchanged()
    return {
        "schema": "cader.native-audit-phases.v1",
        "scope": "failed_ac1021_paired_no_fix_audits",
        "audits": len(transcripts),
        "per_audit": {
            "first_phase": {**hatch_counts, "invalid_references": 0},
            "second_phase": {
                **hatch_counts,
                "invalid_references": counts["invalid_reference"],
            },
            "distinct_hatches": hatch_count,
            "distinct_objects": len(sequence),
            "diagnostics": diagnostics,
            "matched_unrepaired_statuses": diagnostics,
            "repaired": 0,
            "erased": 0,
            "checked_blocks": checked_blocks,
        },
        "same_ordered_diagnostics": True,
        "audited_subset_matches_traversal_and_reversed_selection": True,
        "nonlayout_record_count_matches": True,
        "source_btr_state_verified": False,
        "target_block_verified": False,
        "source_field_loss_verified": False,
        "complete_database": False,
        "engineering_verified": False,
        "write_authorized": False,
        "ok": False,
        "retry": False,
        "review_only": True,
    }


def _extended_summary(single):
    # Unlike the cross-revision modes this experiment needs only one run.
    # Do not serialize the internal family IDs, selections or token maps.
    profile = single["summary"]
    controls = profile["native_reverse_controls"]
    require(
        profile["audited_references"]
        == profile["audited_without_reverse_link"]
        == controls["unmatched_audit_tokens"]
        == 5
    )
    return {
        "schema": "cader.extended-entget-observation.v1",
        "run_count": 1,
        "matching_model_controls": controls["matching_model_controls"],
        "other_controls": controls["other_types"]["observed"],
        **controls["extended_entget"],
        "complete_database": False,
        "engineering_verified": False,
        "source_btr_state_verified": False,
        "write_authorized": False,
        "ok": False,
        "retry": False,
        "review_only": True,
    }


def _common_presence(a, b):
    ga, ma = a
    gb, mb = b
    cols = [j for j in range(6) if ga[j] and gb[j]]
    shared = ma.keys() & mb.keys() if cols else set()
    return {
        "shared_calibrated_predicates": len(cols),
        "comparable_targets": len(shared),
        "same_responses": sum(all(ma[h][j] == mb[h][j] for j in cols) for h in shared),
        "stored_group_verified": False,
        "target_block_verified": False,
    }


def _scan(
    ev,
    folder,
    source,
    cut,
    capture,
    survey,
    with_names=False,
    expanded=False,
    with_bands=False,
    recent=False,
    with_presence=False,
    strict_script=False,
):
    for name in (
        "job.scr",
        "slots.txt",
        "observations.txt",
        "console.log",
        "identity.txt",
        "identity-audit.txt",
        "identity-target.txt",
    ):
        ev.bind(folder / name)
    require(ev.bind(folder / "source.dwg", 16 << 20) == source)
    payload = ev.read(folder / "job.scr")
    script = payload.decode("ascii").splitlines()
    if strict_script:
        require(
            len(payload) <= blkrefs.MAX_SCRIPT
            and payload == os.linesep.join([*script, ""]).encode("ascii")
        )
    ticks, _ = slots.inspect(folder, script[:-2], None, survey, source, cut)
    _same(ticks, ev.report(folder / "entity-slots.json"))
    require(ticks["status"] == "unreadable")
    result = identity.inspect(
        folder, capture, ticks, ev.bind(folder / "entity-slots.json")
    )
    _same(result, ev.report(folder / "entity-identity.json"))
    report_sha = ev.bind(folder / "entity-identity.json")
    controls = []
    ids = checks._targets(folder, (result, report_sha), capture, survey, controls)
    require(controls and 2 <= len(ids) <= selection.TARGET_LIMIT)
    extra = folder == ev.second
    prefix = [
        *dwg._model_prelude(folder),
        *identity.setup_commands(),
        *slots.commands(folder, identity=True),
    ]
    require(script[: len(prefix)] == prefix and script.count("_.AUDIT") == 1)
    # Accept the exact previous script for historical comparisons only.
    # All probes live in the independent scan. The bands check requires its
    # own script segment, but does not rely on names to establish geometry.
    minimum = (
        5
        if with_presence
        else 4
        if recent
        else 3
        if with_bands
        else 2
        if expanded
        else 1
        if with_names
        else 0
    )
    variants = range(minimum, 9) if extra else (0,)
    require(
        any(
            script[len(prefix) :]
            == [
                *identity.commands(
                    folder,
                    crosscheck=extra,
                    controls=controls,
                    selection=extra,
                    names=version >= 1,
                    model_names=version >= 2,
                    bands=version >= 3,
                    origin=version >= 4,
                    paper_names=version >= 4,
                    presence=version >= 5,
                    blkrefs=version >= 6,
                    other_types=version >= 7,
                    extended=version >= 8,
                ),
                "_.QUIT",
                "_Y",
            ]
            for version in variants
        )
    )
    pairs, tail = checks._pairs(folder)
    return result, report_sha, ids, pairs, tail, ticks["counts"]["selection"]["visited"]


def _study(
    run,
    *,
    with_names=False,
    expanded=False,
    with_bands=False,
    fixed=False,
    papers=False,
    with_presence=False,
    with_blkrefs=False,
    other_types=False,
    extended=False,
    role_changes=False,
):
    other_types = other_types or extended or role_changes
    with_blkrefs = with_blkrefs or other_types
    with_presence = with_presence or with_blkrefs
    fixed = fixed or other_types
    papers = papers or other_types
    with_bands = with_bands or fixed
    expanded = expanded or papers
    with_names = with_names or expanded
    ev = Evidence(run)
    work, a, b = ev.work, ev.first, ev.second
    source = ev.bind(ev.run / "source.dwg", 16 << 20)
    require(ev.bind(work / "source.dwg", 16 << 20) == source)
    require(ev.read(work / "source.dwg", 16 << 20).startswith(b"AC1021"))
    _same(
        json.loads(ev.read(ev.run / "failure.json")),
        {"stage": "native-import", "error": "DXFStructureError", "retry": False},
    )
    _same(
        json.loads(ev.read(ev.run / "claim.json")), {"source": source, "autocad": True}
    )
    tr = ev.report(work / "truncation.json")
    _private(tr, "cader.native-truncation.v1")
    cut = ev.bind(work / "truncation.json")
    require(
        tr["source_sha256"] == source
        and tr["survey_sha256"] == ev.bind(work / "native.txt")
    )
    require(tr["incomplete_dxf_sha256"] == ev.bind(work / "database.dxf"))
    data = ev.read(work / "database.dxf")
    require(data.endswith(truncation._END))
    survey = dwg._survey(work)
    capture = {}
    rows = list(truncation._rows(data))
    location = truncation._locate(rows, survey, dwg.CORE, capture)
    _same(location, tr["location"])
    require(tr["status"] == "located" and tr["reason"] == "insert_break_after_subclass")
    # The input copies are AC1021. Core Console exports their prefix as AC1032.
    require(
        dict(rows[-1])[8] == "0" and rows[0][2:4] == [(9, "$ACADVER"), (1, "AC1032")]
    )
    first, sha1, old_ids, old_pairs, _, _ = _scan(
        ev, a, source, cut, capture, survey, strict_script=other_types
    )
    second, sha2, ids, pairs, tail, n = _scan(
        ev,
        b,
        source,
        cut,
        capture,
        survey,
        with_names,
        expanded,
        with_bands,
        fixed or papers,
        with_presence,
        strict_script=other_types,
    )
    require(
        checks._eligible(location, first)
        and ids == old_ids
        and set(pairs.values()) == set(old_pairs.values())
    )
    for key in ("identity", "audit"):
        _same(first[key], second[key])
    for name in ("slots.txt", "observations.txt"):
        require(first["evidence"][name] == second["evidence"][name])
    proof = ev.report(b / "verification.json")
    _private(proof, "cader.native-unreadable-references.v1")
    require(proof["scope"] == "audited_invalid_references_in_independent_scan")
    require(proof["source_sha256"] == source and proof["truncation_sha256"] == cut)
    require(
        proof["initial_identity_sha256"] == sha1
        and proof["independent_identity_sha256"] == sha2
    )
    require(proof["matches_sha256"] == ev.bind(b / "matches.txt"))
    require(
        proof["targets_sha256"] == ev.bind(b / "targets.txt")
        and proof["dispatch_sha256"] == ev.bind(b / "dispatch.json")
    )
    require(proof["matched_identifiers"] == len(ids))
    require(
        all(
            proof[k] is True
            for k in ("same_audit_ids", "same_slot_pairs", "tail_position_verified")
        )
    )
    _same(
        ev.report(b / "dispatch.json"),
        {
            "operation": "VERIFY_UNREADABLE_REFERENCES",
            "source": source,
            "truncation_sha256": cut,
            "initial_identity_sha256": sha1,
            "targets_sha256": proof["targets_sha256"],
            "retry": False,
        },
    )
    require(ev.read(b / "targets.txt").decode("ascii").splitlines() == ids)
    matches = ev.read(b / "matches.txt").decode("ascii").splitlines()
    checks._match(
        matches,
        ids,
        pairs,
        tail,
        capture["insert"],
    )
    detail = ev.report(b / "selection.json")
    _private(detail, "cader.native-reference-selection.v1")
    require(
        detail["scope"] == "same_process_model_selection_membership"
        and detail["btr_validity_verified"] is False
        and detail["geometry_verified"] is False
    )
    require(
        detail["source_sha256"] == source
        and detail["verification_sha256"] == ev.bind(b / "verification.json")
    )
    require(
        detail["target_count"] == len(ids)
        and detail["script_sha256"] == ev.bind(b / "job.scr")
    )
    require(detail["raw_sha256"] == ev.bind(b / "selection.txt", selection.MAX_BYTES))
    expected = selection._expected(b, second["evidence"], pairs, n)
    raw = ev.read(b / "selection.txt", selection.MAX_BYTES)
    lines = raw.decode("ascii").replace("\r\n", "\n").split("\n")
    require(lines.pop() == "")
    parsed = selection._parse(lines, expected)
    _same(parsed, detail["result"])
    require(
        parsed["status"] == "confirmed"
        and parsed["target_matches"]
        == dict.fromkeys(("insert", "default_layer", "intersection"), len(ids))
    )
    model = {
        line.split(":")[1]
        for line in ev.read(b / "observations.txt").decode("ascii").splitlines()
        if line.startswith("S:")
    }
    refs, summary = _reverse(rows, survey, model, set(ids))
    catalog = None
    if with_names:
        catalog, summary["name_predicates"] = _read_names(
            ev, rows, refs, lines, ids, detail
        )
    all_names = None
    if expanded:
        all_names, summary["model_name_predicates"] = _read_names(
            ev, rows, refs, lines, ids, detail, default=catalog
        )
        summary["model_name_coverage"] = _coverage(rows, catalog, all_names, len(refs))
    membership = None
    if with_bands:
        membership, summary["band_predicates"] = _read_bands(ev, lines, ids, detail)
    paper_info = None
    if papers:
        paper_info, summary["paper_predicates"] = _read_paper(
            ev, rows, survey, refs, ids, all_names
        )
    refined = None
    if fixed:
        refined, summary["origin_predicates"] = _read_origin(ev, lines, ids, membership)
    presence_info = None
    if with_presence:
        presence_info, summary["group2_predicates"] = _read_presence(
            ev, rows, survey, refs, ids, lines, detail
        )
    captured = {} if role_changes else None
    if with_blkrefs:
        require(summary["audited_without_reverse_link"] == len(ids))
        summary["native_reverse_controls"] = _read_blkrefs(
            ev,
            rows,
            expected,
            refs,
            detail,
            other_types=other_types,
            extended=extended,
            roles=captured,
        )
    private = {}
    if role_changes:
        private["roles"] = _role_inventory(rows, survey, refs, set(ids), captured)
        private["evidence"] = ev
        private["audit_slots"] = {
            h: pairs[line.split(":")[1]]
            for h, line in zip(ids, matches[1:-1], strict=True)
        }
    ev.unchanged()
    return {
        **private,
        "presence": presence_info,
        "paper": paper_info,
        "refined": refined,
        "family": _header(rows[0], "$FINGERPRINTGUID"),
        "revision": _header(rows[0], "$VERSIONGUID"),
        "source": source,
        "ids": set(ids),
        "tail": capture["insert"],
        "references": refs,
        "catalog": catalog,
        "all_names": all_names,
        "membership": membership,
        "summary": summary,
    }


def _compare(a, b):
    require(
        a["family"] == b["family"]
        and a["revision"] != b["revision"]
        and a["source"] != b["source"]
    )
    require(a["ids"] == b["ids"] and a["tail"] == b["tail"])
    shared = a["references"].keys() & b["references"].keys()
    require(shared)
    return {
        "schema": "cader.reverse-reference-comparison.v1",
        "same_drawing_family": True,
        "distinct_revisions": True,
        "same_audited_identifiers": True,
        "shared_model_inserts": len(shared),
        "same_record_identifiers": sum(
            a["references"][h] == b["references"][h] for h in shared
        ),
        "observations": [a["summary"], b["summary"]],
        "source_btr_state_verified": False,
        "complete_database": False,
        "write_authorized": False,
        "engineering_verified": False,
        "review_only": True,
    }


def main(argv):
    try:
        if argv[:1] == ["--audit-phases"]:
            require(len(argv) == 2)
            single = _study(argv[1], role_changes=True)
            print(json.dumps(_audit_summary(single), indent=2))
            return 0
        if argv[:1] == ["--extended"]:
            require(len(argv) == 2)
            single = _study(argv[1], extended=True)
            print(json.dumps(_extended_summary(single), indent=2))
            return 0
        role_changes = argv[:1] == ["--role-changes"]
        other_types = role_changes or argv[:1] == ["--other-types"]
        fixed = other_types or argv[:1] == ["--origin"]
        papers = other_types or argv[:1] == ["--paper-names"]
        with_blkrefs = other_types or argv[:1] == ["--blkrefs"]
        with_presence = with_blkrefs or argv[:1] == ["--presence"]
        with_bands = fixed or argv[:1] == ["--bands"]
        expanded = papers or argv[:1] == ["--model-names"]
        with_names = expanded or argv[:1] == ["--names"]
        runs = argv[1:] if with_names or with_bands or with_presence else argv
        require(len(runs) == 2 and runs[0] != runs[1])
        a, b = (
            _study(
                run,
                with_names=with_names,
                expanded=expanded,
                with_bands=with_bands,
                fixed=fixed,
                papers=papers,
                with_presence=with_presence,
                with_blkrefs=with_blkrefs,
                other_types=other_types,
                **({"role_changes": True} if role_changes else {}),
            )
            for run in runs
        )
        result = _compare(a, b)
        if with_presence:
            result["group2_comparison"] = _common_presence(a["presence"], b["presence"])
        if fixed:
            result["origin_comparison"] = {
                **_compare_bands(a["refined"], b["refined"]),
                "near_in_both": len(_central(a["refined"]) & _central(b["refined"])),
            }
        if papers:
            result["paper_comparison"] = _common_paper(a["paper"], b["paper"])
        if with_bands:
            result["band_comparison"] = _compare_bands(a["membership"], b["membership"])
        if with_names:
            result["name_controls"] = _common_names(a["catalog"], b["catalog"])
        if expanded:
            result["model_name_controls"] = _common_names(
                a["all_names"], b["all_names"]
            )
        if role_changes:
            detail = _role_changes(a["roles"], b["roles"])
            models = detail["reverse_links"]["same_role"]["model_insert"]
            require(models["shared"] == result["shared_model_inserts"])
            require(
                models["same_record_identifier"] == result["same_record_identifiers"]
            )
            result["role_changes"] = detail
            for evidence in (a["evidence"], b["evidence"]):
                evidence.unchanged()
    # Third-party DXF decoding errors can embed private values and file paths.
    except Exception:  # noqa: BLE001
        print('{"status":"unverified"}')
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
