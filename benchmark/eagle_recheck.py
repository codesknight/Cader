"""Read-only evidence binding for a repair review requested by the host.

Inspect checks raw single-attribute ownership on both projections and all
ten binary reads of a registered repair. Snapshot binds files only.
Run from the workspace root. No CAD process, external dependency resolution,
model, network or new exports. Only the profile's trusted launcher supplies IDs.
"""

import argparse
import hashlib
import json
import os
import re
import stat
from pathlib import Path

from walrus_sheet import require, sha

RUN = re.compile("engineering-[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
STATES = ("before", "fixed", "undo", "clean")
TEE_CAMPAIGNS = {33: "p391-20261229", 34: "p395-20261229", 35: "p396-20261229"}


def tee_edition(case):
    """Keep equal-size edit scopes tied to their respective registered drawings."""
    if type(case) is not int or case not in TEE_CAMPAIGNS:
        return None
    if case == 33:
        import eagle_backpack as edition

        expected = ("p391-33", "P3.91")
    elif case == 34:
        import eagle_switch as edition

        expected = ("p395-34", "P3.95")
    else:
        import eagle_switch_layout as edition

        expected = ("p396-35", "P3.96")
    require((edition.KEY, edition.TITLE) == expected, "different double-tee edition")
    return edition


def _tee_inventory(case, order, request):
    """A matching edit count alone must not cross from one board to another."""
    edits = request.get("edits") if type(request) is dict else None
    require(
        type(order) is list
        and len(order) == (96 if case == 33 else 36)
        and all(
            type(h) is str and re.fullmatch(r"[1-9A-Fa-f][0-9A-Fa-f]{0,15}", h)
            for h in order
        )
        and len({h.upper() for h in order}) == len(order)
        and type(edits) is list
        and len(edits) == 6
        and all(type(e) is dict and e.get("handle") in order for e in edits)
        and len({e["handle"] for e in edits}) == 6,
        "different double-tee wire inventory",
    )


def _unique(items):
    result = {}
    for key, value in items:
        require(key not in result, "ambiguous JSON")
        result[key] = value
    return result


def _direct(file, directory):
    info = file.lstat()
    require(
        not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        and (
            stat.S_ISDIR(info.st_mode)
            if directory
            else stat.S_ISREG(info.st_mode) and info.st_nlink == 1
        ),
        "indirect evidence",
    )
    return info


def _replay(folder, request, revision, reverse, data_sha, *, edit_count=4):
    """Rebuild the command payload and fingerprints in memory. Never dispatch."""
    import ezdxf
    from cader_mcp import native_dwg_edit, native_revision

    sheet = folder / "sheet-1"
    initial = ezdxf.readfile(folder / "dwg-read/database.dxf")
    expected = ezdxf.readfile(sheet / "drawing.dxf")
    actual = ezdxf.readfile(sheet / "dwg-save/dwg-read/database.dxf")
    ops = request["edits"]
    scope, commands = native_dwg_edit._commands(expected, ops)
    require(
        scope == edit_count and sha(commands.encode("utf8")) == data_sha,
        "command payload differs",
    )
    targets, handles = native_revision.targets_for(initial, ops)
    before, untouched = native_dwg_edit._seal(initial, handles)
    after, others = native_dwg_edit._seal(expected, handles)
    require(
        revision["synthetic_defpoints"] is False
        and revision["reexported_font_names"] == 0
        and before[1] == revision["before"] != revision["after"] == after[1]
        and untouched
        == others
        == (revision["unchanged_entities"], revision["unchanged_sha256"])
        and native_dwg_edit._seal(actual, handles) == (after, others)
        and native_revision.apply(targets, ops) == reverse["edits"]
        and native_dwg_edit._seal(initial, handles) == (after, others),
        "edit or inverse differs",
    )


def _revision(
    verification, receipt, plan, reverse, rollback_sha, undo, *, edit_count=4
):
    rev = receipt["revision"]
    require(
        rev == verification["dwg_revision"]
        and verification["verified"] is True
        and verification["count"] == receipt["checked"]
        and len(plan["edits"])
        == len({op["handle"] for op in plan["edits"]})
        == rev["scoped_entities"]
        == edit_count
        and rev["unchanged_entities"] + edit_count == receipt["checked"]
        and rev["rollback"] == {"file": "rollback.json", "sha256": rollback_sha}
        and rev["inverse_checked"] is True
        and rev["rollback_verified"] is undo
        and plan["sha256"] == receipt["source"]
        and (plan.get("restore") == rev["after"] if undo else "restore" not in plan)
        and reverse["sha256"] == receipt["dwg"]
        and reverse["restore"] == rev["before"],
        "inconsistent revision",
    )


def _same_file(expected, actual):
    require(
        os.path.samestat(expected, actual)
        and expected.st_nlink == actual.st_nlink == 1
        and expected.st_size == actual.st_size
        and expected.st_mtime_ns == actual.st_mtime_ns,
        "file changed",
    )


class Inventory:
    """Allow only fixed paths and eight distinct directly nested run folders."""

    def __init__(self, runs, replay=False, *, case=None):
        # The scope follows the registered case, never the submitted plan.
        self.edit_count = 6 if type(case) is int and case in TEE_CAMPAIGNS else 4
        self.replay = replay
        self.chains = None
        if replay:
            from eagle_native_chain import ChainReview

            self.chains = ChainReview()
        self.runs = runs
        self.files = {}
        _direct(runs.parent, True)
        _direct(runs, True)

    def add(self, path, limit=64 << 20, *, record=False, cli=False, native=None):
        name = path.relative_to(self.runs)
        require(
            ".." not in name.parts and path not in self.files,
            "duplicate or foreign evidence",
        )
        parent = self.runs
        for part in name.parts[:-1]:
            parent = parent / part
            _direct(parent, True)
        before = _direct(path, False)
        require(0 < before.st_size <= limit, "unexpected size")
        with path.open("rb") as handle:
            _same_file(before, os.fstat(handle.fileno()))
            raw = handle.read(before.st_size + 1)
            _same_file(before, os.fstat(handle.fileno()))
        _same_file(before, _direct(path, False))
        require(len(raw) == before.st_size, "file changed")
        self.files[path] = sha(raw)
        if native is not None and self.chains is not None:
            # Use the exact bytes included in this snapshot. The caller binds
            # each digest to its own import, edit, save or proof receipt.
            self.chains.check(raw, self.files[path], native=native)
        if record or cli:
            text = raw.decode("utf-8-sig")
            return json.loads(
                text[text.index("{") :] if cli else text, object_pairs_hook=_unique
            )
        return self.files[path]

    def record(self, path):
        return self.add(path, 1 << 20, record=True)

    def fingerprint(self):
        entries = sorted(
            (p.relative_to(self.runs).as_posix(), h) for p, h in self.files.items()
        )
        return hashlib.sha256(
            json.dumps(entries, separators=(",", ":")).encode()
        ).hexdigest()

    def export(self, folder, expected):
        reader = folder / "dwg-read"
        receipt = self.record(reader / "receipt.json")
        require(
            self.record(reader / "dispatch.json")
            == {"source": expected, "target": "database.dxf", "operation": "DXFOUT"}
            and self.add(reader / "source.dwg") == receipt["source"] == expected
            and self.add(reader / "database.dxf", native=True) == receipt["dxf"]
            and self.add(reader / "native.txt") == receipt["survey"]
            and receipt["original_unchanged"] is True,
            "unbound database",
        )

    def run(self, log, source, *, plot=False, edit=False):
        body = self.add(log, 1 << 20, cli=True)
        folder = Path(body["runDirectory"])
        require(
            folder.parent == self.runs
            and RUN.fullmatch(folder.name)
            and str(folder) == body["runDirectory"],
            "invalid run",
        )
        _direct(folder, True)
        require(not (folder / "failure.json").exists(), "failed dispatch")
        require(
            body
            == dict(
                self.record(folder / "manifest.json"), ok=True, runDirectory=str(folder)
            )
            and self.record(folder / "claim.json")
            == {"source": source, "autocad": True}
            and type(body["edits"]) is int
            and body["edits"] == (self.edit_count if edit else 0)
            and body["source"]["sha256"] == source
            and body["original_unchanged"] is True
            and body["engineering_verified"] is False,
            "invalid run receipt",
        )
        ext = ".dwg" if edit or plot else ".dxf"
        require(self.add(folder / ("source" + ext)) == source, "wrong source")
        if ext == ".dwg":
            self.export(folder, source)
        (sheet,) = body["sheets"]
        target = folder / "sheet-1"
        model = self.add(target / "model.json", record=True)
        audit = model["verification"]
        require(
            self.add(target / "drawing.dxf") == sheet["dxf_sha256"] == audit["sha256"]
            and self.files[target / "model.json"] == sheet["model_sha256"]
            and model["source"] == body["source"]
            and model["backing"]
            == {"file": "drawing.dxf", "sha256": sheet["dxf_sha256"]}
            and audit["edits"] == body["edits"]
            and len(model["drawing"]["entities"]) == sheet["entities"],
            "unbound model",
        )
        if plot:
            proof = folder / "dwg-proof"
            require(
                self.add(proof / "source.dwg") == source
                and self.add(proof / "proof.pdf") == body["plot"]["sha256"]
                and self.record(proof / "dispatch.json")
                == {
                    "source": source,
                    "operation": "PLOT",
                    "window": body["plot"]["window"],
                    "monochrome": True,
                },
                "unbound proof",
            )
            return
        saved = target / "dwg-save"
        expected = {"source": source, "target": "result.dwg", "operation": "SAVEAS"}
        if edit:
            request = self.record(folder / "edits.json")
            reverse = self.record(saved / "rollback.json")
            local = self.record(target / "rollback.json")
            require(
                audit["revision"]["rollback"]
                == {
                    "file": "rollback.json",
                    "sha256": self.files[target / "rollback.json"],
                }
                and local == dict(reverse, sha256=sheet["dxf_sha256"]),
                "unbound local inverse",
            )
            expected.update(
                operation="DIRECT_EDIT",
                scope=self.edit_count,
                edits=self.add(saved / "edits.dat"),
                expected=sheet["dxf_sha256"],
            )
        receipt = self.record(saved / "receipt.json")
        digest = self.add(saved / "result.dwg")
        require(
            self.record(saved / "dispatch.json") == expected
            and self.add(saved / ("source" + ext)) == receipt["source"] == source
            and sheet["dwg_sha256"] == receipt["dwg"] == digest
            and digest != source
            and receipt["reopened"] is True,
            "unbound native save",
        )
        self.export(saved, digest)
        if edit:
            _revision(
                audit,
                receipt,
                request,
                reverse,
                self.files[saved / "rollback.json"],
                log.stem == "undo",
                edit_count=self.edit_count,
            )
            if self.replay:
                _replay(
                    folder,
                    request,
                    receipt["revision"],
                    reverse,
                    expected["edits"],
                    edit_count=self.edit_count,
                )
        return folder.name, digest


def _reference(case):
    if edition := tee_edition(case):
        return edition.NAME, edition.INPUTS

    from eagle_branches import EXAMPLES as branches
    from eagle_fanout import EXAMPLES
    from eagle_net_flags import EXAMPLES as flag_examples
    from eagle_net_flags import key_for
    from eagle_p369 import P369
    from eagle_p370 import P370_EXAMPLES
    from eagle_p371 import P371
    from eagle_projection import P369_EXAMPLES

    if case in (30, 31, 32):
        from eagle_robo import NAME, PAIR

        return NAME, PAIR
    if case == 25:
        from eagle_blind import P378
        from eagle_offset_labels import NAME

        return NAME, P378[NAME]
    if key := key_for(case):
        from eagle_blind import P378
        from eagle_net_flags import CAM_PDF
        from eagle_p383 import P383

        name = flag_examples[key]
        return name, P383[name] if name in CAM_PDF else P378[name]
    if case in (20, 21):
        from eagle_blind import P378, WATT

        return WATT, P378[WATT]
    if case == 19:
        from eagle_p377 import XBEE

        return XBEE, P369[XBEE]
    if case in (15, 16, 17, 18):
        from eagle_p372 import EXAMPLES as single_crossings
        from eagle_p372 import P372

        name = (
            branches[f"p375-{case}"]
            if case in (17, 18)
            else single_crossings[f"p372-{case}"]
        )
        return name, P372[name]
    if case in (13, 14):
        name = EXAMPLES[f"p371-{case}"]
        return name, tuple(row[2] for row in P371[name])
    if case in (9, 10):
        name = P369_EXAMPLES[f"p369-{case}"][0]
    else:
        name = P370_EXAMPLES[f"p370-{case}"][0]
    return name, P369[name]


def snapshot(root, case, run, current, replay=False):
    require(
        type(case) is int
        and 9 <= case <= 35
        and root.name == "holdout"
        and re.fullmatch(r"p[1-9][0-9]{2,3}-[0-9]{8}", root.parent.name)
        and root.parents[1] == Path.cwd() / ".cader/runs"
        and RUN.fullmatch(run)
        and re.fullmatch("[0-9a-f]{64}", current),
        "invalid review request",
    )
    if case in TEE_CAMPAIGNS:
        require(
            root.parent.name == TEE_CAMPAIGNS[case], "different double-tee campaign"
        )
    edition = tee_edition(case)
    inv = Inventory(root.parents[1], replay, case=case)
    name, pins = _reference(case)
    for ext, expected in zip((".sch", ".brd"), pins, strict=True):
        require(
            inv.add(root / "public" / (name + ext), 3 << 20) == expected,
            "wrong reference",
        )
    from eagle_net_flags import key_for

    flag_case = key_for(case) is not None
    if case in (21, 25, 30, 31, 32) or flag_case:
        from eagle_net_flags import CAM_PDF
        from eagle_published import SHEET_ONE
        from eagle_robo import NAME as robo_name
        from eagle_robo import PDF as robo_pdf

        PDF = {**SHEET_ONE, **CAM_PDF, robo_name: robo_pdf}

        require(
            inv.add(root / "public" / (name + ".pdf"), 1 << 20) == PDF[name],
            "wrong publication",
        )
    if flag_case:
        from eagle_blind import P378
        from eagle_release_links import EDITIONS

        if name in EDITIONS:
            for peer in EDITIONS:
                if peer != name:
                    for ext, digest in zip(
                        (".sch", ".brd", ".pdf"), (*P378[peer], PDF[peer]), strict=True
                    ):
                        require(
                            inv.add(root / "public" / (peer + ext), 3 << 20) == digest,
                            "unbound release comparison",
                        )
    folder = root / "new" / str(case)
    summary = inv.record(folder / "summary.json")
    order = inv.record(folder / "wire-order.json")
    request = inv.record(folder / "dwg-edits.json")
    if edition:
        _tee_inventory(case, order, request)
    sources = {
        k: inv.add(folder / f"{k}.dxf", native=False) for k in ("before", "clean")
    }
    pin_damage = (
        case in (15, 16, 17, 18, 19, 20, 21, 25, 30, 31, 32)
        or flag_case
        or edition is not None
    )
    if pin_damage:
        # Pin each reviewed damage, even when pristine schematics coincide.
        from eagle_blind import DAMAGE as watt_damage
        from eagle_branches import DAMAGE as branch_damage
        from eagle_net_flags import DAMAGE as flag_damage
        from eagle_offset_labels import DAMAGE as offset_damage
        from eagle_p372 import DAMAGE as direct_damage
        from eagle_p377 import DAMAGE as dual_damage
        from eagle_robo import NAME as folded_name
        from eagle_robo_labels import DC

        expected = (
            {edition.NAME: edition.DAMAGE}
            if edition
            else {folded_name: DC}
            if case in (30, 31, 32)
            else offset_damage
            if case == 25
            else flag_damage
            if flag_case
            else watt_damage
            if case in (20, 21)
            else dual_damage
            if case == 19
            else branch_damage
            if case in (17, 18)
            else direct_damage
        )
        label = (
            name.split("/")[0]
            if flag_case or case in (25, 30, 31, 32) or edition
            else "Wattuino"
            if case in (20, 21)
            else "XBee"
            if case == 19
            else "Mic"
        )
        require(
            summary["source"] == sources["before"]
            and summary["fixed"] == pins[0]
            and summary["damaged"] == expected[name],
            f"wrong {label} fault",
        )
    for tag in STATES:
        identity, result = inv.run(
            folder / f"{tag}.log", sources[tag], edit=tag in ("fixed", "undo")
        )
        if tag == "before":
            if pin_damage:
                require(request["sha256"] == result, f"wrong {label} repair source")
            sources["fixed"] = result
        if tag == "fixed":
            require(identity == run and result == current, "wrong repaired copy")
            sources["undo"] = result
        inv.run(folder / f"proof{tag}.log", result, plot=True)
    if inv.chains is not None:
        # Four saves, two direct-edit inputs and four proof inputs.
        inv.chains.finish()
    return {"drawing_sha256": current, "evidence_sha256": inv.fingerprint()}


def inspect(root, case, run, current):
    from eagle_acceptance import assess

    binding = snapshot(root, case, run, current, True)
    result = assess(root, case)
    require(
        snapshot(root, case, run, current) == binding, "changed during verification"
    )
    return {"binding": binding, "observations": result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["snapshot", "inspect"])
    parser.add_argument("campaign")
    parser.add_argument("case", type=int, choices=range(9, 36))
    parser.add_argument("run")
    parser.add_argument("current")
    args = parser.parse_args()
    require(
        re.fullmatch(r"p[1-9][0-9]{2,3}-[0-9]{8}", args.campaign), "invalid campaign"
    )
    folder = Path.cwd() / ".cader/runs" / args.campaign / "holdout"
    handler = inspect if args.action == "inspect" else snapshot
    print(
        json.dumps(handler(folder, args.case, args.run, args.current), allow_nan=False)
    )


if __name__ == "__main__":
    main()
