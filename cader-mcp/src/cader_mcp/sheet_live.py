"""Explicit, isolated AutoCAD 2026 Core Console smoke on a typed sheet export."""

import argparse
import json
import math
import os
import re
import subprocess
import uuid
from collections import Counter
from pathlib import Path


def number(value):
    if type(value) not in (int, float) or not math.isfinite(value) or abs(value) > 100000:
        raise ValueError("invalid coordinate")
    return f"{value:.7f}"


def point(p):
    x, y = p
    return f"(10 {number(x)} {number(y)})"


def literal(value):
    # Only plain printable OCR labels. Never evaluate text or accept CAD fields.
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= 160
        or not value.isprintable()
        or any(c in value for c in '{}\\%"')
        or any(ord(c) > 65535 for c in value)
    ):
        raise ValueError("invalid label")
    return "".join(c if ord(c) < 128 else f"\\\\U+{ord(c):04X}" for c in value)


def block_name(value):
    if not isinstance(value, str) or not re.fullmatch(r"CADER_[A-Z_]{1,24}_[0-9a-f]{20}", value):
        raise ValueError("invalid block name")
    return value


def entity(row):
    kind = row["type"]
    layer = row["layer"]
    if not isinstance(layer, str) or not re.fullmatch("[A-Z_]{1,30}", layer):
        raise ValueError("invalid layer")
    if kind == "LWPOLYLINE":
        pts = row["points"]
        if not 2 <= len(pts) <= 4096 or type(row["closed"]) is not bool:
            raise ValueError("invalid path")
        width = number(row["width"])
        if float(width) < 0:
            raise ValueError("invalid pen")
        attrs = (
            f'(100 . "AcDbPolyline")(90 . {len(pts)})(70 . {int(row["closed"])})'
            f"(43 . {width})" + "".join(map(point, pts))
        )
    elif kind == "INSERT":
        attrs = f'(100 . "AcDbBlockReference")(2 . "{block_name(row["name"])}"){point(row["at"])}'
    elif kind in ("MTEXT", "TEXT"):
        value = literal(row["value"])
        height = number(row["height"])
        if float(height) <= 0:
            raise ValueError("invalid height")
        common = f'{point(row["at"])}(40 . {height})(7 . "CADER")(1 . "{value}")'
        if kind == "TEXT":
            angle = math.radians(row.get("rotation", 0))
            attrs = (
                f'(100 . "AcDbText"){common}(41 . {number(row["factor"])})'
                f'(50 . {number(angle)})(100 . "AcDbText")'
            )
        else:
            attrs = f'(100 . "AcDbMText"){common}(71 . 1)(41 . 0.0)'
    else:
        raise ValueError("unsupported type")
    return f'((0 . "{kind}")(100 . "AcDbEntity")(8 . "{layer}"){attrs})'


def drawing_script(counts):
    # Fixed commands only. Never accept executable content from input.
    checks = []
    for kind, total in counts.items():
        code = {"LWPOLYLINE": 43, "INSERT": 41}.get(kind, 40)
        checks.append(f'(if (not (probe "{kind}" {total} {code})) (setq ok nil))')
    return [
        '(setq ok (and (= 0 (getvar "DWGTITLED")) (not (ssget "_X" \'((410 . "Model"))))))',
        (
            '(if ok (entmake \'((0 . "STYLE")(100 . "AcDbSymbolTableRecord")(100 . '
            '"AcDbTextStyleTableRecord")(2 . "CADER")(70 . 0)(40 . 0.0)(41 . '
            '1.0)(50 . 0.0)(71 . 0)(42 . 1.0)(3 . "simhei.ttf")(4 . ""))))'
        ),
        '(setq src (open "blocks.dat" "r"))',
        (
            "(if src (progn (while (and ok (setq row (read-line src))) "
            "(if (not (entmake (read row))) (setq ok nil))) (close src)) (setq ok nil))"
        ),
        '(setq src (open "entities.dat" "r"))',
        '(setq handles (open "created.ids" "w"))',
        (
            "(if src (progn (while (and ok (setq row (read-line src))) (if "
            "(entmake (read row)) (write-line (cdr (assoc 5 (entget (entlast)))) "
            "handles) (setq ok nil))) (close src)) (setq ok nil))"
        ),
        "(close handles)",
        (
            '(defun probe (k n c / s e d a b) (and (setq s (ssget "_X" (list '
            '(cons 0 k) (cons 410 "Model")))) (= n (sslength s)) (setq e (ssname '
            "s 0)) (setq d (entget e)) (setq a (assoc c d)) (setq b (cons c (+ "
            "0.25 (cdr a)))) (entmod (subst b a d)) (equal b (assoc c (entget e)) "
            "0.00001) (entmod d) (equal a (assoc c (entget e)) 0.00001)))"
        ),
        *checks,
        '(if ok (progn (command "_.ZOOM" "_E") (command "_.SAVEAS" "_2018" "result.dwg")))',
        (
            '(if ok (progn (setq out (open "created.txt" "w")) (write-line '
            '(getvar "DWGNAME") out) (close out)))'
        ),
    ]


def run(script, folder, console, mode, expected=None):
    target = folder / "result.dwg"
    path = folder / (mode + ".scr")
    commands = "\n".join(script)
    for name in (
        "result.dwg",
        "entities.dat",
        "blocks.dat",
        "names.dat",
        "created.txt",
        "counts.txt",
        "created.ids",
        "readback.txt",
    ):
        commands = commands.replace('"' + name + '"', '"' + (folder / name).as_posix() + '"')
    path.write_text(commands + "\n_.QUIT\n_Y\n", encoding="ascii")
    args = [str(console)]
    if expected:
        args.extend(["/i", str(target)])
    args.extend(["/s", str(path)])
    with (folder / (mode + ".log")).open("xb") as log:
        process = subprocess.run(
            args,
            cwd=folder,
            stdout=log,
            stderr=subprocess.STDOUT,
            timeout=240,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    if process.returncode != 0:
        raise RuntimeError("console failed; inspect private receipt")


def verify_entities(folder, rows, layout=False):
    with (folder / "readback.txt").open(encoding="utf-8-sig") as stream:
        for row in rows:

            def same(expected, stream=stream):
                if stream.readline().rstrip("\r\n") != expected:
                    raise ValueError("changed native attribute")

            def close(expected, stream=stream):
                if not math.isclose(float(stream.readline()), expected, abs_tol=1e-5):
                    raise ValueError("changed native geometry")

            same(row["type"])
            same(row["layer"])
            if row["type"] == "LWPOLYLINE":
                close(row["width"])
                close(int(row["closed"]))
                points = row["points"]
            elif row["type"] == "INSERT":
                same(row["name"])
                points = [row["at"]]
            else:
                close(row["height"])
                same(row["value"])
                if layout and row["type"] == "TEXT":
                    close(math.radians(row.get("rotation", 0)))
                    close(row["factor"])
                points = [row["at"]]
            for x, y in points:
                close(x)
                close(y)
            same("END")
        if stream.read():
            raise ValueError("extra readback")


def execute(source):
    import winreg

    root = (Path.cwd() / ".cader/runs").resolve(strict=True)
    file = source.resolve(strict=True)
    if (
        not root.is_relative_to(Path.cwd().resolve())
        or not file.is_relative_to(root)
        or not file.name.endswith(".cad.json")
        or file.stat().st_size > 64000000
    ):
        raise ValueError("private sheet export required")
    with winreg.OpenKey(
        winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Autodesk\AutoCAD\R25.1\ACAD-9101:804"
    ) as key:
        console = Path(winreg.QueryValueEx(key, "AcadLocation")[0]) / "accoreconsole.exe"
    data = json.loads(file.read_bytes())
    rows = data["entities"]
    blocks = data.get("blocks", {})
    if {row["name"] for row in rows if row["type"] == "INSERT"} != set(blocks):
        raise ValueError("mismatched block references")
    if not rows or len(rows) + sum(map(len, blocks.values())) > 150000:
        raise ValueError("empty or oversized sheet")
    counts = Counter(row["type"] for row in rows)
    folder = root / ("sheet-cad-" + uuid.uuid4().hex)
    folder.mkdir()
    print(json.dumps(dict(run=folder.name)), flush=True)
    with (folder / "blocks.dat").open("x", encoding="ascii") as stream:
        for name, paths in blocks.items():
            if not paths:
                raise ValueError("empty block")
            stream.write(f'((0 . "BLOCK")(2 . "{block_name(name)}")(70 . 0)(10 0.0 0.0 0.0))\n')
            for path in paths:
                if path["type"] != "LWPOLYLINE":
                    raise ValueError("invalid block member")
                stream.write(entity(path) + "\n")
            stream.write('((0 . "ENDBLK"))\n')
    (folder / "names.dat").write_text("".join(k + "\n" for k in blocks), encoding="ascii")
    with (folder / "entities.dat").open("x", encoding="ascii") as stream:
        for row in rows:
            stream.write(entity(row) + "\n")
    run(drawing_script(counts), folder, console, "draw")
    dwg = folder / "result.dwg"
    if not dwg.exists() or (folder / "created.txt").read_text().strip().lower() != dwg.name:
        raise RuntimeError("new drawing not verified")
    script = ['(setq f (open "counts.txt" "w"))', '(write-line (getvar "DWGNAME") f)']
    for kind in counts:
        script.append(
            f'(write-line (itoa (sslength (ssget "_X" \'((0 . "{kind}")(410 . "Model"))))) f)'
        )
    script.extend(
        [
            "(close f)",
            '(setq ids (open "created.ids" "r") out (open "readback.txt" "w" "utf8"))',
            "(defun num (x) (write-line (rtos x 2 8) out))",
            (
                "(defun dump (d / k) (setq k (cdr (assoc 0 d))) (write-line k out) "
                '(write-line (cdr (assoc 8 d)) out) (cond ((= k "LWPOLYLINE") '
                "(num (cdr (assoc 43 d))) (num (logand 1 (cdr (assoc 70 d))))) "
                '((= k "INSERT") (write-line (cdr (assoc 2 d)) out)) '
                "(T (num (cdr (assoc 40 d))) (write-line (cdr (assoc 1 d)) out) "
                '(if (= k "TEXT") (progn (num (cdr (assoc 50 d))) (num (cdr (assoc 41 d))))))) '
                "(foreach field d (if (= (car field) 10) (progn (num (cadr field)) "
                '(num (caddr field))))) (write-line "END" out))'
            ),
            "(while (setq h (read-line ids)) (dump (entget (handent h))))",
            "(close ids)",
            '(setq ids (open "names.dat" "r"))',
            (
                "(while (setq name (read-line ids)) "
                '(setq e (cdr (assoc -2 (tblsearch "BLOCK" name)))) '
                "(while e (dump (entget e)) (setq e (entnext e))))"
            ),
            "(close ids)",
            "(close out)",
        ]
    )
    run(script, folder, console, "verify", True)
    name, *actual = (folder / "counts.txt").read_text().splitlines()
    if name.lower() != dwg.name or list(map(int, actual)) != list(counts.values()):
        raise RuntimeError("native readback failed")
    verify_entities(folder, rows + [p for paths in blocks.values() for p in paths], layout=True)
    report = dict(
        ok=True,
        run=folder.name,
        counts=counts,
        verified_entities=len(rows),
        verified_blocks=len(blocks),
        edited_and_restored=list(counts),
        redraw_passes=1,
        correction_passes=0,
        quality_accepted=False,
    )
    (folder / "report.json").write_text(json.dumps(report))
    print(json.dumps(report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sheet-redraw", type=Path, required=True)
    parser.add_argument("--authorize-write", action="store_true", required=True)
    opts = parser.parse_args()
    if os.name != "nt":
        raise SystemExit("AutoCAD 2026 Windows required")
    execute(opts.sheet_redraw)
