"""Offline comparison of two failed AC1021 runs with confirmed model selections.

Only fixed files below the local run store are read. No DXF document is
constructed, no command is dispatched, and no identifiers leave this process.
"""

import hashlib
import json
import re
import sys
from pathlib import Path
from uuid import UUID

from cader_mcp import native_dwg as dwg
from cader_mcp import native_entity_identity as identity
from cader_mcp import native_entity_slots as slots
from cader_mcp import native_identity_check as checks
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


def _scan(ev, folder, source, cut, capture, survey):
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
    script = ev.read(folder / "job.scr").decode("ascii").splitlines()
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
    suffix = [
        *slots.commands(folder, identity=True),
        *identity.commands(
            folder, crosscheck=extra, controls=controls, selection=extra
        ),
        "_.QUIT",
        "_Y",
    ]
    require(script[-len(suffix) :] == suffix and script.count("_.AUDIT") == 1)
    pairs, tail = checks._pairs(folder)
    return result, report_sha, ids, pairs, tail, ticks["counts"]["selection"]["visited"]


def _study(run):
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
    first, sha1, old_ids, old_pairs, _, _ = _scan(ev, a, source, cut, capture, survey)
    second, sha2, ids, pairs, tail, n = _scan(ev, b, source, cut, capture, survey)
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
    checks._match(
        ev.read(b / "matches.txt").decode("ascii").splitlines(),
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
    ev.unchanged()
    return {
        "family": _header(rows[0], "$FINGERPRINTGUID"),
        "revision": _header(rows[0], "$VERSIONGUID"),
        "source": source,
        "ids": set(ids),
        "tail": capture["insert"],
        "references": refs,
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
        require(len(argv) == 2 and argv[0] != argv[1])
        result = _compare(*map(_study, argv))
    # Third-party DXF decoding errors can embed private values and file paths.
    except Exception:  # noqa: BLE001
        print('{"status":"unverified"}')
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
