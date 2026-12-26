"""Explicit, isolated AutoCAD 2026 Core Console smoke on a typed sheet export."""

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import time
import uuid
from collections import Counter
from pathlib import Path

VERTICAL = {
    "RIGHT": 0,
    "MIDDLE": 0,
    "CENTER": 0,
    "BOTTOM_CENTER": 1,
    "MIDDLE_CENTER": 2,
    "TOP_CENTER": 3,
}


def horizontal(row):
    return {"RIGHT": 2, "MIDDLE": 4}.get(row.get("align"), int("align" in row))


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
        if "paragraph" in row:
            from .sheet_paragraph import content

            value = content(row, encoded=True)
        height = number(row["height"])
        if float(height) <= 0:
            raise ValueError("invalid height")
        style = row.get("style", "CADER")
        if style not in (
            "CADER",
            "CADER_ISO",
            "CADER_SIMPLEX",
            "CADER_SONG",
            "CADER_HZ",
            "CADER_TXT",
        ):
            raise ValueError("unapproved text style")
        if style == "CADER_TXT" and (
            kind != "TEXT" or not row["value"].isascii() or not row["value"].isalnum()
        ):
            raise ValueError("invalid TXT identifier")
        common = f'{point(row["at"])}(40 . {height})(7 . "{style}")(1 . "{value}")'
        if kind == "TEXT":
            angle = math.radians(row.get("rotation", 0))
            align = row.get("align")
            if align is not None and (
                align not in VERTICAL
                or ((VERTICAL[align] in (1, 3) or align == "RIGHT") and row.get("rotation", 0))
            ):
                raise ValueError("invalid justification")
            justify = ""
            vertical = ""
            if align:
                x, y = row["at"]
                justify = f"(72 . {horizontal(row)})(11 {number(x)} {number(y)} 0.0)"
                vertical = f"(73 . {VERTICAL[align]})"
            attrs = (
                f'(100 . "AcDbText"){common}(41 . {number(row["factor"])})'
                f'(50 . {number(angle)}){justify}(100 . "AcDbText"){vertical}'
            )
        else:
            from .sheet_paragraph import attachment, inclined

            attrs = f'(100 . "AcDbMText"){common}(71 . {attachment(row)})(41 . 0.0)'
            if row.get("rotation"):
                if "paragraph" in row and inclined(row):
                    angle = math.radians(row["rotation"])
                    attrs += f"(11 {number(math.cos(angle))} {number(math.sin(angle))} 0.0)"
                elif "paragraph" not in row or row["rotation"] != 270:
                    raise ValueError("unsupported paragraph direction")
                else:
                    attrs += "(11 0.0 -1.0 0.0)"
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


def run(script, folder, console, mode, expected=None, on_plot=None):
    from .sheet_paragraph_live import FILES

    target = folder / "result.dwg"
    path = folder / (mode + ".scr")
    commands = "\n".join(script)
    for name in (
        "result.dwg",
        "proof.pdf",
        "draft.pdf",
        "draft.ready",
        "window.dat",
        "confirm.dat",
        "calibrated.pdf",
        "calibrated.ready",
        "trial.pdf",
        "trial.ready",
        "changes.dat",
        "rollback.dat",
        "rewind.dat",
        "offsets.dat",
        "offsets.pdf",
        "offsets.ready",
        "faces.dat",
        "faces.pdf",
        "faces.ready",
        "winners.dat",
        "adopt.dat",
        "prior.ready",
        "prior.pdf",
        "refit.dat",
        "tuned.ready",
        "tuned.pdf",
        "reject.dat",
        "entities.dat",
        "blocks.dat",
        "names.dat",
        "created.txt",
        "counts.txt",
        "created.ids",
        "readback.txt",
        "font-check.txt",
        "txt-check.txt",
        *FILES,
    ):
        commands = commands.replace('"' + name + '"', '"' + (folder / name).as_posix() + '"')
    path.write_text(commands + "\n_.QUIT\n_Y\n", encoding="ascii")
    args = [str(console)]
    if expected:
        args.extend(["/i", str(target)])
    args.extend(["/s", str(path)])
    with (folder / (mode + ".log")).open("xb") as log:
        with subprocess.Popen(
            args,
            cwd=folder,
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW,
        ) as process:
            try:
                if on_plot:

                    def wait(name):
                        deadline = time.monotonic() + 600
                        while not (folder / (name + ".ready")).exists():
                            if process.poll() is not None or time.monotonic() > deadline:
                                raise RuntimeError("plot handshake failed")
                            time.sleep(0.1)

                    on_plot(wait)
                process.wait(timeout=600)
            except BaseException:
                if process.poll() is None:
                    process.kill()
                raise
    if process.returncode != 0:
        raise RuntimeError("console failed; inspect private receipt")


def verify_entities(folder, rows, layout=False):
    angled = any(row["type"] == "MTEXT" and row.get("rotation") for row in rows)
    styled = any("style" in row for row in rows)
    aligned = any("align" in row for row in rows)
    paragraphs = any("paragraph" in row for row in rows)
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
                if "paragraph" in row:
                    from .sheet_paragraph import content

                    same(content(row))
                else:
                    same(row["value"])
                if styled:
                    same(row.get("style", "CADER"))
                if layout and paragraphs and row["type"] == "MTEXT":
                    from .sheet_paragraph import attachment

                    close(attachment(row))
                    close(0)
                    if angled:
                        angle = math.radians(row.get("rotation", 0))
                        close(math.cos(angle))
                        close(math.sin(angle))
                        close(0)
                if layout and row["type"] == "TEXT":
                    close(math.radians(row.get("rotation", 0)))
                    close(row["factor"])
                    if aligned:
                        close(horizontal(row))
                        close(VERTICAL[row["align"]] if "align" in row else 0)
                points = [row["at"]]
            for x, y in points:
                close(x)
                close(y)
            same("END")
        if stream.read():
            raise ValueError("extra readback")


def plot_page(width, height, *, variable=False):
    if (
        type(width) is not int
        or type(height) is not int
        or min(width, height) < 32
        or max(width, height) > 32000
        or width * height > 64_000_000
    ):
        raise ValueError("invalid sheet dimensions")
    corners = f'"0,-{height}" "{width},0"'
    if variable:
        # The window centre is expressed in pixels, with Y inverted in CAD.
        corners = (
            f"(list (- wx (* {width / 2} ws)) (- (+ wy (* {height / 2} ws) {height}))) "
            f"(list (+ {width} wx (* {width / 2} ws)) (- (* {height / 2} ws) wy))"
        )
    return _a3_plot(width >= height, corners)


def _a3_plot(landscape, corners, *, weights=False, monochrome=False):
    style = '"_Yes" "monochrome.ctb"' if monochrome else '"_No" "."'
    width_mode = '"_Yes"' if weights else '"_No"'
    return [
        '(setvar "BACKGROUNDPLOT" 0)',
        # Reopening at zoom extents brings snap targets close to the paper window.
        '(setvar "OSMODE" 0)',
        '(setvar "OSNAPCOORD" 1)',
        '(setvar "FILEDIA" 0)',
        '(command "_.-PLOT" "_Yes" "" "DWG To PDF.pc3" '
        '"ISO full bleed A3 (420.00 x 297.00 \\U+6BEB\\U+7C73)" "_Millimeters" '
        f'"{"_Landscape" if landscape else "_Portrait"}" "_No" "_Window" '
        f'{corners} "_Fit" "_Center" {style} {width_mode} '
        '"" "proof.pdf" "_No" "_Yes")',
    ]


def correction_script(page, *, compete=False, fidelity=False, typeset=False):
    # Resolve handles only from this session's created.ids. Numeric edits never
    # supply AutoLISP, handles, filenames, commands, layers or replacement text.
    script = [
        "(defun adjust (file / f ids i next h d x y z p a w s txt) "
        '(setq f (open file "r") ids (open "created.ids" "r") i 0 next (read-line f)) '
        "(while (and ok next (setq h (read-line ids))) "
        "(if (= i (atoi next)) (progn (setq d (entget (handent h)) "
        "x (atof (read-line f)) y (atof (read-line f)) z (atof (read-line f)) "
        'w (atof (read-line f)) s (assoc 41 d) txt (= (cdr (assoc 0 d)) "TEXT") '
        "p (assoc (if (and txt (member (cdr (assoc 72 d)) '(1 2 4))) 11 10) d) a (assoc 40 d)) "
        '(if (not (and (or (= (cdr (assoc 0 d)) "MTEXT") (and txt s (< 0.8 (/ w (cdr s)) 1.25))) '
        "(< (distance (cdr p) (list x y 0.0)) 32) (< 0.8 (/ z (cdr a)) 1.25) "
        "(entmod (subst (cons 40 z) a (subst (list (car p) x y 0.0) p "
        "(if txt (subst (cons 41 w) s d) d)))) "
        "(entupd (handent h)))) (setq ok nil)) (setq next (read-line f)))) "
        "(setq i (1+ i))) (close ids) (close f) (if next (setq ok nil)))",
    ]

    def handshake(name, reply):
        script.extend(
            [
                f'(if ok (progn (close (open "{name}.ready" "w")) (setq n 0)))',
                f'(while (and ok (< n 3000) (not (findfile "{reply}.dat"))) '
                '(command "_.DELAY" 100) (setq n (1+ n)))',
                f'(if (not (findfile "{reply}.dat")) (setq ok nil))',
            ]
        )

    script.extend(line.replace("proof.pdf", "draft.pdf") for line in plot_page(*page))
    handshake("draft", "window")
    # Numeric response only. Keep the command, plot device and files fixed.
    script.append(
        '(if ok (progn (setq wc (open "window.dat" "r") wx (atof (read-line wc)) '
        "wy (atof (read-line wc)) ws (atof (read-line wc))) (close wc) "
        "(if (or (> (abs wx) 10) (> (abs wy) 10) (> (abs ws) 0.002)) (setq ok nil))))"
    )
    command = plot_page(*page, variable=True)[-1].replace("proof.pdf", "calibrated.pdf")
    script.append(f"(if (and ok (or (/= wx 0) (/= wy 0) (/= ws 0))) {command})")
    handshake("calibrated", "changes")
    script.extend(
        [
            '(if ok (progn (setq wc (open "confirm.dat" "r")) '
            "(if (/= 1 (atof (read-line wc))) (setq wx 0.0 wy 0.0 ws 0.0)) (close wc) "
            '(adjust "changes.dat")))',
            "(if ok " + plot_page(*page, variable=True)[-1].replace("proof.pdf", "trial.pdf") + ")",
        ]
    )
    if compete:
        from .sheet_competition import script_lines

        script.extend(script_lines())
        handshake("trial", "offsets")
        script.append('(if ok (adjust "rewind.dat"))')
        for name, reply, allow in (("offsets", "faces", "nil"), ("faces", "winners", "T")):
            script.append(f'(if ok (rival "{name}.dat" {allow}))')
            command = plot_page(*page, variable=True)[-1].replace("proof.pdf", name + ".pdf")
            script.append(f"(if (and ok saved) {command})")
            handshake(name, reply)
            script.append("(if ok (restoretrial))")
        script.extend(['(if ok (adjust "adopt.dat"))', '(if ok (rival "winners.dat" nil))'])
    else:
        handshake("trial", "rollback")
        script.append('(if ok (adjust "rollback.dat"))')
    if fidelity:
        # The final pass cannot address a different entity type, move the
        # alignment point, substitute characters or change a text style.
        script.append(
            script[0]
            .replace("defun adjust", "defun locked")
            .replace(
                "(< (distance (cdr p) (list x y 0.0)) 32)",
                "(and txt (= (cdr (assoc 72 d)) 4) (equal (cdr p) (list x y 0.0) 0.000001))",
            )
        )
        for name, reply in (("prior", "refit"), ("tuned", "reject")):
            command = plot_page(*page, variable=True)[-1].replace("proof.pdf", name + ".pdf")
            script.append(f"(if ok {command})")
            handshake(name, reply)
            script.append(f'(if ok (locked "{reply}.dat"))')
    if typeset:
        from .sheet_paragraph_live import TRIALS
        from .sheet_paragraph_live import script_lines as swap_script

        script.extend(swap_script())
        for name, reply in zip(TRIALS, (*TRIALS[1:], "choose"), strict=True):
            if name != "body":
                script.append(f'(if ok (swaplabels "{name}.dat" nil))')
            command = plot_page(*page, variable=True)[-1].replace("proof.pdf", name + ".pdf")
            condition = "ok" if name == "body" else "(and ok pairs)"
            script.append(f"(if {condition} {command})")
            handshake(name, reply)
            if name != "body":
                script.append("(if ok (unswap))")
        script.extend(
            [
                '(if ok (swaplabels "choose.dat" T))',
                '(if (and ok pairs (not (probe "MTEXT" (sslength (ssget "_X" '
                '\'((0 . "MTEXT")(410 . "Model")))) 40))) (setq ok nil))',
            ]
        )
    return script


def _review_source(batch, item, ink, page):
    """Reopen the exact PNG named by the bound batch, never a reconstructed binary image."""
    from .sheet_benchmark import load_gray
    from .text_trust import validate_source

    if (
        not isinstance(item, dict)
        or not isinstance(item.get("sha256"), str)
        or not re.fullmatch("[0-9a-f]{64}", item["sha256"])
        or item.get("id") != "B" + item["sha256"][:12]
        or batch.name != item["id"] + ".cad.json"
        or batch.parent.name != "final"
    ):
        raise ValueError("unbound source for text review")
    inputs = batch.parent.parent / "inputs"
    image = inputs / (item["id"] + ".png")
    if image.resolve(strict=True) != image:
        raise ValueError("unexpected text review source path")
    gray = load_gray(inputs, item)
    validate_source(ink, gray)
    if gray.shape[::-1] != page:
        raise ValueError("changed review page dimensions")
    return gray


def execute(
    source,
    *,
    page=None,
    expected_sha=None,
    target=None,
    ink=None,
    verify_content=False,
    frozen=None,
):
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
    raw = file.read_bytes()
    if expected_sha and hashlib.sha256(raw).hexdigest() != expected_sha:
        raise ValueError("changed CAD batch")
    if page:
        plot_page(*page)
    data = json.loads(raw)
    if verify_content:
        if not expected_sha or ink is None or frozen is not None:
            raise ValueError("unbound text review")
        source_gray = _review_source(file, data.get("source"), ink, page)
    window = (0.0, 0.0, 0.0)
    if frozen is not None:
        from .frozen_render import apply

        if (
            ink is None
            or verify_content
            or not expected_sha
            or not target
            or ink.shape[::-1] != page
        ):
            raise ValueError("frozen renders require a bound local series")
        window = apply(data, frozen, expected_sha, page)
    rows = data["entities"]
    blocks = data.get("blocks", {})
    if {row["name"] for row in rows if row["type"] == "INSERT"} != set(blocks):
        raise ValueError("mismatched block references")
    if not rows or len(rows) + sum(map(len, blocks.values())) > 150000:
        raise ValueError("empty or oversized sheet")
    counts = Counter(row["type"] for row in rows)
    folder = target if target else root / ("sheet-cad-" + uuid.uuid4().hex)
    if not folder.resolve().is_relative_to(root):
        raise ValueError("private target required")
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
    drawing = drawing_script(counts)
    from .font_delivery import check_native, native_style

    font_checks = native_style(folder, rows, data.get("fonts", {}), drawing)
    styles = {row["style"] for row in rows if "style" in row}
    if styles:
        from .sheet_fonts import OUTPUT_STYLES

        for name in sorted(styles - {"CADER", "CADER_HZ"}):
            drawing.insert(
                2,
                drawing[1]
                .replace('"CADER"', f'"{name}"')
                .replace("simhei.ttf", OUTPUT_STYLES[name]),
            )
    if "CADER_TXT" in styles:
        from .sheet_fonts import installed_txt

        bound = installed_txt()
        if not bound or bound[1] != data.get("txt_sha256"):
            raise ValueError("changed TXT font binding")
        font_checks.append(
            '(if (and (= (strcase (cdr (assoc 3 (tblsearch "STYLE" "CADER_TXT")))) "TXT.SHX") '
            '(findfile "txt.shx")) (progn (setq chk (open "txt-check.txt" "w" "utf8")) '
            '(write-line (findfile "txt.shx") chk) (close chk)))'
        )
    on_plot = None
    layout = []
    if ink is not None and frozen is None:
        from .sheet_feedback import feedback

        if ink.shape[::-1] != page or not expected_sha or not target:
            raise ValueError("source mismatch")
        compete = data.get("text_trials") == 1
        regions = []
        if compete:
            from .sheet_fidelity import refine, windows

            regions = list(windows(ink, rows, data["label_targets"]))
            from .sheet_typeset import windows as paragraph_windows

            layout = list(paragraph_windows(ink, rows, data["label_targets"]))
        drawing[-2:-2] = correction_script(
            page, compete=compete, fidelity=bool(regions), typeset=bool(layout)
        )

        def on_plot(wait):
            nonlocal window
            window = feedback(
                folder,
                ink,
                rows,
                data["label_targets"],
                wait,
                calibrate_page=True,
                compete=compete,
                prior_plot=data.get("prior_plot"),
            )
            if regions:
                refine(folder, ink, rows, regions, wait)
            if layout:
                from .sheet_typeset import compete as render_candidates

                render_candidates(folder, ink, rows, data["label_targets"], layout, wait)

    run(drawing, folder, console, "draw", on_plot=on_plot)
    dwg = folder / "result.dwg"
    if not dwg.exists() or (folder / "created.txt").read_text().strip().lower() != dwg.name:
        raise RuntimeError("new drawing not verified")
    counts = Counter(row["type"] for row in rows)
    styles = {row["style"] for row in rows if "style" in row}
    handles = "layout.ids" if layout else "created.ids"
    script = ['(setq f (open "counts.txt" "w"))', '(write-line (getvar "DWGNAME") f)']
    aligned = any("align" in row for row in rows)
    paragraphs = any("paragraph" in row for row in rows)
    angled = any(row["type"] == "MTEXT" and row.get("rotation") for row in rows)
    for kind in counts:
        script.append(
            f'(write-line (itoa (sslength (ssget "_X" \'((0 . "{kind}")(410 . "Model"))))) f)'
        )
    script.extend(
        [
            "(close f)",
            f'(setq ids (open "{handles}" "r") out (open "readback.txt" "w" "utf8"))',
            "(defun num (x) (write-line (rtos x 2 8) out))",
            (
                "(defun dump (d / k) (setq k (cdr (assoc 0 d))) (write-line k out) "
                '(write-line (cdr (assoc 8 d)) out) (cond ((= k "LWPOLYLINE") '
                "(num (cdr (assoc 43 d))) (num (logand 1 (cdr (assoc 70 d))))) "
                '((= k "INSERT") (write-line (cdr (assoc 2 d)) out)) '
                "(T (num (cdr (assoc 40 d))) (write-line (cdr (assoc 1 d)) out) "
                + ("(write-line (cdr (assoc 7 d)) out) " if styles else "")
                + (
                    '(if (= k "MTEXT") (progn (num (cdr (assoc 71 d))) (num (cdr (assoc 41 d))))) '
                    if paragraphs
                    else ""
                )
                + ('(if (= k "MTEXT") (foreach v (cdr (assoc 11 d)) (num v))) ' if angled else "")
                + '(if (= k "TEXT") (progn (num (cdr (assoc 50 d))) (num (cdr (assoc 41 d))) '
                + ("(num (cdr (assoc 72 d))) (num (cdr (assoc 73 d))) " if aligned else "")
                + ")))) "
                '(if (and (= k "TEXT") (member (cdr (assoc 72 d)) \'(1 2 4))) '
                "(setq d (list (cons 10 (cdr (assoc 11 d)))))) "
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
    if page:
        if ink is not None:
            dx, dy, scale = window
            script.append(f"(setq wx {number(dx)} wy {number(dy)} ws {scale:.8f})")
        script.extend(plot_page(*page, variable=ink is not None))
    script.extend(font_checks)
    run(script, folder, console, "verify", True)
    check_native(folder, data.get("fonts", {}))
    if "CADER_TXT" in styles:
        path = Path((folder / "txt-check.txt").read_text(encoding="utf-8-sig").strip())
        if path != bound[0] or installed_txt() != bound:
            raise ValueError("wrong native TXT font")
    name, *actual = (folder / "counts.txt").read_text().splitlines()
    if name.lower() != dwg.name or list(map(int, actual)) != list(counts.values()):
        raise RuntimeError("native readback failed")
    verify_entities(folder, rows + [p for paths in blocks.values() for p in paths], layout=True)
    if page and not (folder / "proof.pdf").read_bytes().startswith(b"%PDF-"):
        raise ValueError("missing AutoCAD plot")
    report = dict(
        ok=True,
        dwg_sha256=hashlib.sha256(dwg.read_bytes()).hexdigest(),
        batch_sha256=hashlib.sha256(raw).hexdigest(),
        run=folder.name,
        counts=counts,
        verified_entities=len(rows),
        verified_blocks=len(blocks),
        edited_and_restored=list(counts),
        redraw_passes=1,
        correction_passes=int(ink is not None and frozen is None),
        quality_accepted=False,
    )
    if frozen is not None:
        from .sheet_feedback import coverage, raster

        final = raster(folder, "proof", page)
        payload = json.dumps(frozen).encode()
        (folder / "frozen.json").write_bytes(payload)
        (folder / "changes.json").write_text(json.dumps(dict(accepted=[], proposed=[])))
        report.update(
            frozen=dict(sha256=hashlib.sha256(payload).hexdigest(), existing=len(frozen["labels"])),
            calibration=dict(accepted=any(window), proposed=window),
            after=coverage(ink, final),
            proposed=0,
            corrected=0,
            retained=0,
            local_verified=True,
        )
    elif ink is not None:
        from .sheet_feedback import accepted, coverage, raster
        from .sheet_inspection import rank

        final = raster(folder, "proof", page)
        findings = rank(ink, final, data["label_targets"])
        (folder / "inspection.json").write_text(json.dumps(findings))
        calibration = json.loads((folder / "calibration.json").read_bytes())
        draft = raster(folder, "calibrated" if calibration["accepted"] else "draft", page)
        updates = json.loads((folder / "changes.json").read_bytes())
        retained = accepted(ink, draft, final, updates["accepted"])
        result = coverage(ink, final)
        report.update(
            calibration=calibration,
            before=updates["before"],
            after=result,
            proposed=len(updates["proposed"]),
            corrected=len(updates["accepted"]),
            retained=len(retained),
            local_verified=len(retained) == len(updates["accepted"])
            and result["f1"] >= updates["before"]["f1"] - 0.0001,
        )
        if regions:
            from .sheet_fidelity import verify

            report["fidelity"] = verify(folder, ink, final, result)
            report["local_verified"] &= report["fidelity"]["verified"]
        if layout:
            from .sheet_typeset import verify as verify_typeset

            report["typeset"] = verify_typeset(folder, ink, final, result)
            report["local_verified"] &= report["typeset"]["verified"]
        if verify_content:
            from .text_trust import inspect

            summary, states = inspect(
                ink,
                final,
                rows,
                data["label_targets"],
                verify_glyphs=True,
                check_weight=True,
                source_gray=source_gray,
            )
            audit = dict(
                validator="print-pair-v1",
                stroke_check="weight-gray-v2",
                source=data["source"]["sha256"],
                batch=report["batch_sha256"],
                dwg=report["dwg_sha256"],
                proof=hashlib.sha256((folder / "proof.png").read_bytes()).hexdigest(),
                decisions=states,
            )
            payload = json.dumps(audit).encode()
            with (folder / "content.json").open("xb") as f:
                f.write(payload)
            report["content"] = dict(
                summary, validator=audit["validator"], sha256=hashlib.sha256(payload).hexdigest()
            )
    (folder / "report.json").write_text(json.dumps(report))
    print(json.dumps(report))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sheet-redraw", type=Path, required=True)
    parser.add_argument("--authorize-write", action="store_true", required=True)
    parser.add_argument("--plot-size")
    opts = parser.parse_args()
    if os.name != "nt":
        raise SystemExit("AutoCAD 2026 Windows required")
    execute(
        opts.sheet_redraw,
        page=tuple(map(int, opts.plot_size.split("x"))) if opts.plot_size else None,
    )
