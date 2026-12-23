"""Independent Core Console check for a saved Agent draft whose COM reopen was blocked."""

import argparse
import hashlib
import json
import math
import re
import uuid
from pathlib import Path

from .sheet_live import run


def expected_row(entity):
    kind = entity["type"]
    if kind == "AcDbLine":
        return ("LINE", entity["layer"], *entity["start_point"], *entity["end_point"])
    if kind == "AcDbCircle":
        return ("CIRCLE", entity["layer"], *entity["center"], entity["radius"])
    if kind == "AcDbText":
        return (
            "TEXT",
            entity["layer"],
            *entity["insertion_point"],
            entity["height"],
            entity["rotation_radians"],
            entity["scale_factor"],
            entity["text_string"],
        )
    raise ValueError("unsupported snapshot entity")


def compare_rows(expected, actual):
    remaining = list(expected)
    for row in actual:
        for i, want in enumerate(remaining):
            if len(row) == len(want) and all(
                s == v
                if isinstance(v, str)
                else math.isclose(float(s), v, abs_tol=0.00001, rel_tol=0)
                for s, v in zip(row, want, strict=True)
            ):
                remaining.pop(i)
                break
        else:
            raise ValueError("changed or extra entity")
    if not expected or remaining:
        raise ValueError("empty or missing entities")


def saved_snapshot(root, session):
    if not re.fullmatch("quality-[0-9a-f-]{36}", session):
        raise ValueError("quality session required")
    directory = (root / session).resolve(strict=True)
    if directory.parent != root:
        raise ValueError("invalid run")
    [journal] = directory.glob(".cader/runs/execution-*/execution.jsonl")
    if not journal.resolve().is_relative_to(directory):
        raise ValueError("invalid journal path")
    events = [json.loads(line) for line in journal.read_bytes().splitlines()]
    last = events[-1]
    if (
        last["phase"] != "file_verification_failed"
        or "OTHER_EMPTY_DOCUMENT_OPEN" not in last["error"]["message"]
    ):
        raise ValueError("requires a recorded empty-document preflight refusal")
    saved = last["artifact"]
    receipt = saved["file_contract"]
    path = Path(saved["path"]).resolve(strict=True)
    if (
        not path.is_relative_to(directory)
        or path.parent.parent != directory
        or path.parent.name != "artifact-" + receipt["artifact_id"]
        or path.suffix.lower() != ".dwg"
        or receipt["path"] != saved["path"]
        or receipt["state"] != "saved"
        or path.stat().st_size != receipt["byte_size"]
        or path.stat().st_size > 64000000
    ):
        raise ValueError("unexpected artifact path or size")
    data = path.read_bytes()
    if not hashlib.sha256(data).hexdigest() == saved["sha256"] == receipt["sha256"]:
        raise ValueError("saved bytes changed")
    confirmed = next(e for e in reversed(events) if e["phase"] == "confirmed")
    snap = next(e for e in reversed(events) if e["phase"] == "quality_snapshot")
    if (
        confirmed["tool"] != "save_drawing"
        or confirmed["outcome"] != "committed"
        or confirmed["target"] != snap["target"]
        or snap["tool"] != "query_entities"
        or confirmed["execution_receipt"]["file_result"] != receipt
    ):
        raise ValueError("snapshot mismatch")
    return data, [expected_row(e) for e in snap["observed"]]


def audit(session):
    import winreg

    root = (Path.cwd() / ".cader/runs").resolve(strict=True)
    if not root.is_relative_to(Path.cwd().resolve()):
        raise ValueError("private runs required")
    data, expected = saved_snapshot(root, session)
    with winreg.OpenKey(
        winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Autodesk\AutoCAD\R25.1\ACAD-9101:804"
    ) as key:
        console = Path(winreg.QueryValueEx(key, "AcadLocation")[0]) / "accoreconsole.exe"
    folder = root / ("agent-audit-" + uuid.uuid4().hex)
    folder.mkdir()
    (folder / "result.dwg").write_bytes(data)
    script = [
        '(setq f (open "readback.txt" "w" "utf8") s (ssget "_X" \'((410 . "Model"))) i 0)',
        "(defun num (n) (write-line (rtos n 2 8) f))",
        "(defun pt (n) (foreach v (cdr (assoc n d)) (num v)))",
        "(repeat (sslength s) (setq d (entget (ssname s i)) i (1+ i) k (cdr (assoc 0 d))) "
        "(write-line k f) (write-line (cdr (assoc 8 d)) f) (pt 10) "
        '(cond ((= k "LINE") (pt 11)) ((= k "CIRCLE") (num (cdr (assoc 40 d)))) '
        '((= k "TEXT") (foreach n \'(40 50 41) (num (cdr (assoc n d)))) '
        "(write-line (cdr (assoc 1 d)) f))))",
        '(write-line "DONE" f) (close f)',
    ]
    run(script, folder, console, "verify", True)
    it = iter((folder / "readback.txt").read_text(encoding="utf-8-sig").splitlines())
    actual = []
    for kind in it:
        if kind == "DONE":
            break
        n = {"TEXT": 8, "LINE": 7, "CIRCLE": 5}[kind]
        actual.append([kind] + [next(it) for _ in range(n)])
    else:
        raise ValueError("incomplete readback")
    if list(it):
        raise ValueError("trailing records")
    compare_rows(expected, actual)
    report = dict(
        run=folder.name,
        session=session,
        verified=len(expected),
        sha256=hashlib.sha256(data).hexdigest(),
        quality_accepted=False,
        mode="independent-saved-copy",
    )
    (folder / "report.json").write_text(json.dumps(report))
    print(json.dumps(report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session")
    audit(parser.parse_args().session)
