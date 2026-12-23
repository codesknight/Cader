"""Check or repair text styles on a fresh, private DWG copy. No in-place edits."""

import argparse
import json
import os
import uuid
from collections import Counter
from pathlib import Path

from .dwg_repair import edit_forms, font_checks, plan, sibling_lookup, validate
from .dwg_snapshot import inspect
from .font_delivery import materialize
from .font_pack import current, direct, sha
from .sheet_live import run


def console_path():
    import winreg

    with winreg.OpenKey(
        winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Autodesk\AutoCAD\R25.1\ACAD-9101:804"
    ) as key:
        return Path(winreg.QueryValueEx(key, "AcadLocation")[0]) / "accoreconsole.exe"


def stage(source):
    if (
        source.suffix.lower() != ".dwg"
        or not source.is_file()
        or not direct(source)
        or not 64 <= source.stat().st_size <= 128 * 1024**2
    ):
        raise ValueError("expected regular DWG file")
    content = source.read_bytes()
    if content[:6] not in (
        b"AC1032",
        b"AC1027",
        b"AC1024",
        b"AC1021",
        b"AC1018",
        b"AC1015",
        b"AC1014",
    ):
        raise ValueError("unsupported DWG version")
    folder = Path(".cader/runs").resolve() / ("font-dwg-" + uuid.uuid4().hex)
    if not folder.is_relative_to(Path.cwd().resolve()) or any(c in str(folder) for c in '"\n\r'):
        raise ValueError("bad working directory")
    folder.mkdir(parents=True)
    with (folder / "result.dwg").open("xb") as out:
        out.write(content)
    (folder / "dispatch.json").write_text(
        json.dumps(dict(source=sha(content), target="result.dwg"))
    )
    return folder, sha(content)


def process(source, authorize=False):
    folder, digest = stage(source)
    print(json.dumps(dict(run=folder.name)), flush=True)
    console = console_path()
    first = inspect(folder, console, "before")
    counts = dict(styles=len(first.styles), labels=len(first.labels), objects=len(first.objects))
    pack = current()
    installed = {
        p.name.casefold()
        for root in [console.parent / "Fonts", Path(os.environ["WINDIR"]) / "Fonts"]
        if root.exists()
        for p in root.iterdir()
        if p.is_file()
    }
    work = plan(first, pack, installed, sibling_lookup(source.parent))
    status = Counter(work.status.values())
    blocked = sum(
        v
        for k, v in status.items()
        if k not in ("unused", "installed", "companion", "restore", "substitute")
    )
    result = dict(
        audit=counts,
        missing_styles=work.missing,
        status=status,
        manual_review=blocked,
        style_edits=len(work.changes),
        companions=work.companions,
        write_authorized=authorize,
        edited_and_restored=False,
        reopened=False,
        visual_verified=False,
    )
    (folder / "audit.json").write_text(json.dumps(dict(result, style_status=work.status), indent=2))
    target = folder / "result.dwg"
    if authorize and (work.changes or work.companions or not blocked):
        if sha(source.read_bytes()) != digest or sha(target.read_bytes()) != digest:
            raise ValueError("working copy changed before dispatch")
        for name, identity in work.companions.items():
            if materialize(pack, identity, folder) != name:
                raise ValueError("wrong companion")
        forms = edit_forms(first, work)
        with (folder / "save-dispatch.json").open("x") as marker:
            json.dump(dict(input=digest, phase="save_dispatched"), marker)
        run(forms, folder, console, "apply", True)
        if (folder / "created.txt").read_text().strip().lower() != target.name:
            raise ValueError("unconfirmed save")
        saved = sha(target.read_bytes())
        after = inspect(folder, console, "reopen", font_checks(work))
        validate(first, after, work, folder)
        if saved != sha(target.read_bytes()):
            raise ValueError("drawing changed on reopen")
        result.update(
            edited_and_restored=True,
            reopened=True,
            dwg_sha256=saved,
            output_version=target.read_bytes()[:6].decode("ascii"),
            artifact=target.relative_to(Path.cwd().resolve()).as_posix(),
        )
    if sha(source.read_bytes()) != digest:
        raise ValueError("source changed during run")
    result.update(original_unchanged=True, ok=not authorize or result["reopened"])
    (folder / "report.json").write_text(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--authorize-write", action="store_true")
    args = parser.parse_args()
    result = process(args.file, args.authorize_write)
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 3)
