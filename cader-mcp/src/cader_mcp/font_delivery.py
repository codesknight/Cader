"""Verified SHX companions for native output and new private copies of existing DXFs."""

import json
import os
import uuid
from collections import Counter, defaultdict
from pathlib import Path, PureWindowsPath

from .font_pack import current, direct, sha

HZ_STYLE = "CADER_HZ"
PRIMARY = "simplex.shx"


def alias(digest):
    return "cf" + digest[:16] + ".shx"


def materialize(pack, digest, folder):
    if pack.objects[digest]["kind"] not in ("bigfont", "shapes", "unifont"):
        raise ValueError("unsupported SHX")
    data = pack.raw(digest)
    target = folder / alias(digest)
    # Parallel redraw workers can share this one content-addressed companion.
    if not target.exists():
        temp = folder / ("font-" + uuid.uuid4().hex + ".tmp")
        with temp.open("xb") as out:
            out.write(data)
        try:
            if os.name == "nt":
                # Windows rename is atomic and refuses an existing destination.
                temp.rename(target)
            else:
                os.link(temp, target)
        except FileExistsError:
            pass
        finally:
            temp.unlink(missing_ok=True)
    if not direct(target) or sha(target.read_bytes()) != digest:
        raise ValueError("changed SHX companion")
    return target.name


def bind(pack, rows, folder):
    if not pack:
        raise ValueError("missing private font bundle")
    for row in rows:
        if row.get("style") == HZ_STYLE and pack.mask(pack.fallback, row["value"]) is None:
            raise ValueError("missing BIGFONT glyphs")
    return {materialize(pack, pack.fallback, folder): pack.fallback}


def dxf_style(doc, rows, folder):
    if not any(row.get("style") == HZ_STYLE for row in rows):
        return {}
    fonts = bind(current(), rows, folder)
    style = doc.styles.add(HZ_STYLE, font=PRIMARY)
    style.dxf.bigfont = next(iter(fonts))
    return fonts


def native_style(folder, rows, declared, drawing):
    if not any(row.get("style") == HZ_STYLE for row in rows):
        if declared:
            raise ValueError("unexpected font dependency")
        return []
    pack = current()
    if not pack or declared != {alias(pack.fallback): pack.fallback}:
        raise ValueError("changed BIGFONT binding")
    font = next(iter(bind(pack, rows, folder)))
    drawing.insert(
        2,
        drawing[1]
        .replace('"CADER"', '"CADER_HZ"')
        .replace("simhei.ttf", PRIMARY)
        .replace('(4 . "")', f'(4 . "{font}")'),
    )
    # Require the reopened drawing's STYLE record and the local font search to agree.
    return [
        '(setq hz (tblsearch "STYLE" "CADER_HZ"))',
        '(if (and hz (= (strcase (cdr (assoc 3 hz))) "SIMPLEX.SHX") '
        f'(= (strcase (cdr (assoc 4 hz))) "{font.upper()}") (findfile "{font}")) '
        '(progn (setq chk (open "font-check.txt" "w")) '
        f'(write-line (findfile "{font}") chk) (close chk)))',
    ]


def check_native(folder, fonts):
    for name, digest in fonts.items():
        font = Path((folder / "font-check.txt").read_text().strip())
        if not font.is_absolute():
            font = folder / font
        if (
            font.resolve(strict=True) != (folder / name).resolve(strict=True)
            or sha(font.read_bytes()) != digest
        ):
            raise ValueError("wrong native BIGFONT file")


def strings(doc):
    text = defaultdict(list)
    for entity in doc.entitydb.values():
        if not entity.is_alive or entity.dxftype() not in ("TEXT", "MTEXT", "ATTRIB", "ATTDEF"):
            continue
        text[entity.dxf.style.casefold()].append(entity.dxf.text)
    return dict(text)


def leaf(name):
    value = PureWindowsPath(name).name
    if name and (not value or not all(c.isprintable() and c not in ':<>|"*?' for c in value)):
        raise ValueError("invalid DXF font declaration")
    return value


def installed_covers(name, chars):
    from io import BytesIO

    from fontTools.ttLib import TTFont

    path = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / name
    if not path.is_file() or not direct(path) or path.stat().st_size > 64 * 1024**2:
        return False
    try:
        with TTFont(BytesIO(path.read_bytes()), fontNumber=0, lazy=True) as font:
            cmap = font.getBestCmap() or {}
            return all(ord(c) in cmap for c in chars if not c.isspace())
    except Exception:
        return False


def prepare(source):
    """Work only on a new copy. Leave unavailable outlines and inline overrides explicit."""
    import ezdxf

    pack = current()
    if (
        not pack
        or source.suffix.lower() != ".dxf"
        or not source.is_file()
        or source.stat().st_size > 128 * 1024**2
    ):
        raise ValueError("a local bundle and DXF are required")
    dest = Path(".cader/runs") / ("font-copy-" + uuid.uuid4().hex)
    if not dest.resolve().is_relative_to(Path.cwd().resolve()):
        raise ValueError("invalid private output")
    doc = ezdxf.readfile(source)
    before = strings(doc)
    dest.mkdir(parents=True)
    report = Counter()
    bindings = {}
    styles = {}
    for style in doc.styles:
        for field in ("font", "bigfont"):
            declared = style.dxf.get(field, "")
            if declared and leaf(declared) != declared:
                style.dxf.set(field, leaf(declared))
                report["path_removed"] += 1
        values = before.get(style.dxf.name.casefold())
        if not values:
            continue
        report["styles"] += 1
        if any("\\f" in s.lower() for s in values):
            report["inline_review"] += 1
        chars = set("".join(values))
        cjk = "".join(sorted(c for c in chars if ord(c) > 127))
        ascii_text = "".join(
            sorted(c for c in chars if c.isascii() and c.isprintable() and not c.isspace())
        )
        primary = style.dxf.font or ""
        big = style.dxf.bigfont or ""
        if primary.lower().endswith((".ttf", ".ttc", ".otf")):
            # AutoCAD looks up outline fonts through the host. Never install them.
            if installed_covers(primary, chars):
                continue
            report["outline_review"] += 1
            if not cjk:
                continue

        def supports(digest, text):
            return all(
                pack.mask(digest, text[i : i + 32]) is not None for i in range(0, len(text), 32)
            )

        faces = [
            d for d in pack.matches(primary) if pack.objects[d]["kind"] in ("unifont", "shapes")
        ]
        if len(faces) > 1:
            report["conflict_review"] += 1
        matched = next((d for d in faces if supports(d, ascii_text or "A")), None)
        if matched:
            name = materialize(pack, matched, dest)
            bindings[name] = matched
            style.dxf.font = name
            report["shx_exact"] += 1
        else:
            style.dxf.font = PRIMARY
            report["primary_substitute"] += 1
            if ascii_text and not any(supports(d, ascii_text) for d in pack.matches(PRIMARY)):
                report["primary_review"] += 1
        if big or (cjk and not (matched and supports(matched, cjk))):
            options = [d for d in pack.matches(big) if pack.objects[d]["kind"] == "bigfont"]
            if len(options) > 1:
                report["conflict_review"] += 1
            chosen = next((d for d in [*options, pack.fallback] if supports(d, cjk or "电")), None)
            if chosen:
                name = materialize(pack, chosen, dest)
                bindings[name] = chosen
                style.dxf.bigfont = name
                report["bigfont_exact" if chosen in options else "bigfont_fallback"] += 1
                if chosen != pack.fallback:
                    report["encoding_review"] += 1
            else:
                report["unresolved"] += 1
        styles[style.dxf.name] = (style.dxf.font, style.dxf.bigfont or "")
    output = dest / "drawing.dxf"
    doc.saveas(output)
    reread = ezdxf.readfile(output)
    if strings(reread) != before:
        raise ValueError("text changed during DXF round trip")
    for name, expected in styles.items():
        style = reread.styles.get(name)
        if (style.dxf.font, style.dxf.bigfont or "") != expected:
            raise ValueError("font change during DXF round trip")
    result = dict(
        path=output.as_posix(),
        counts=report,
        fonts=bindings,
        strings_preserved=True,
        visual_verified=False,
    )
    (dest / "fonts.json").write_text(json.dumps(result, indent=2))
    return result
