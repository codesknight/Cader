"""Plan bounded DWG font changes without executing drawing data."""

import re
from collections import defaultdict
from dataclasses import dataclass, replace
from pathlib import Path

from .dwg_snapshot import HANDLE
from .font_delivery import PRIMARY, alias
from .font_pack import direct, sha

SAFE_ALIAS = re.compile(r"cf[0-9a-f]{16}\.shx")


@dataclass
class Plan:
    expected: dict
    changes: dict
    companions: dict
    status: dict
    missing: int
    probe: str | None


def matches(pack, digest, chars):
    values = "".join(sorted(chars))
    return all(pack.mask(digest, values[i : i + 24]) is not None for i in range(0, len(values), 24))


def local_name(name):
    if not name or len(name) > 240 or not name.isprintable() or name.strip(" .") != name:
        return False
    if re.fullmatch(
        r"(?i)con|prn|aux|nul|conin\$|conout\$|(?:com|lpt)[0-9¹²³]", name.split(".")[0].rstrip()
    ):
        return False
    return not any(c in name for c in '\\/:*?"<>|')


def plan(snapshot, pack, installed, sibling):
    """Only known SHX versions may be copied. Do not guess legacy Chinese code pages."""
    chars = defaultdict(set)
    probe = {}
    inline = set()
    for handle, (kind, name, text) in snapshot.labels.items():
        key = name.casefold()
        chars[key].update(c for c in text if c.isprintable() and not c.isspace())
        if kind in ("TEXT", "MTEXT"):
            probe.setdefault(key, handle)
        if kind == "MTEXT" and "\\f" in text.lower():
            inline.add(key)
    expected = snapshot.styles.copy()
    changes = {}
    companions = {}
    status = {}
    missing = 0
    target = None
    for handle, style in snapshot.styles.items():
        key = style.name.casefold()
        if key not in chars:
            status[handle] = "unused"
            continue
        if style.flags & (1 | 4 | 16 | 32) or key in inline:
            status[handle] = "manual_style"
            continue
        if any(not local_name(s) for s in (style.primary, style.big) if s):
            status[handle] = "external_path"
            continue
        primary = style.primary or "txt.shx"
        if "." not in primary:
            primary += ".shx"
        big = style.big
        if big and "." not in big:
            big += ".shx"
        latin = {c for c in chars[key] if c.isascii()}
        wide = chars[key] - latin
        shx = primary.lower().endswith(".shx")
        wants_chinese = any("\u4e00" <= c <= "\u9fff" for c in wide)
        a = primary.casefold() not in installed
        b = bool(big and big.casefold() not in installed)
        pending = {}
        fallback = False
        review_encoding = False
        unresolved = None
        if not shx:
            if a or b:
                missing += 1
                status[handle] = "outline_review"
            else:
                status[handle] = "installed"
            continue
        for role, face, needed in (("primary", primary, a), ("big", big, b)):
            if not needed:
                continue
            choices = pack.matches(face) if pack else []
            options = [
                h
                for h in choices
                if pack.objects[h]["kind"]
                in (("bigfont",) if role == "big" else ("unifont", "shapes"))
            ]
            digest = sibling(face, options)
            if digest == "conflict" or (len(options) > 1 and digest is None):
                unresolved = "conflict_review"
                break
            if digest is None:
                digest = options[0] if options else None
            elif role == "primary":
                a = False
            else:
                b = False
            if role == "primary":
                if digest and matches(pack, digest, latin or {"A"}):
                    primary = alias(digest)
                    pending[primary] = digest
                elif (
                    pack
                    and PRIMARY in installed
                    and any(matches(pack, h, latin or {"A"}) for h in pack.matches(PRIMARY))
                ):
                    primary = PRIMARY
                    fallback = True
                else:
                    unresolved = "primary_review"
                    break
            else:
                if not pack or not matches(pack, digest or pack.fallback, wide or {"电"}):
                    unresolved = "missing_glyph"
                    break
                # Keep an exact, renderable named BIGFONT ahead of the fallback.
                # A matching code range cannot prove the original source code page.
                review_encoding = bool(digest and digest != pack.fallback)
                fallback |= digest is None
                big = alias(digest or pack.fallback)
                pending[big] = digest or pack.fallback
        missing += int(a or b)
        # An ASCII match alone is insufficient when restoring a primary SHX
        # without an explicit BIGFONT. Check the remaining characters too.
        uncovered = (
            not big
            and wide
            and (
                (primary in pending and not matches(pack, pending[primary], wide))
                or (primary.casefold() in (PRIMARY, "txt.shx") and (fallback or wants_chinese))
            )
        )
        if not unresolved and uncovered:
            if wants_chinese and pack and matches(pack, pack.fallback, wide):
                big = alias(pack.fallback)
                pending[big] = pack.fallback
                fallback = True
            else:
                unresolved = "missing_glyph"
        if unresolved:
            status[handle] = unresolved
            continue
        companions.update(pending)
        # AutoCAD persists the implicit txt.shx primary when adding a BIGFONT.
        # Declare that value in the plan and require it explicitly on reopen.
        update = replace(
            style,
            primary=primary
            if primary in pending or (a and fallback) or (not style.primary and pending)
            else style.primary,
            big=big if big in pending else style.big,
        )
        if update != style:
            expected[handle] = update
            changes[handle] = update
        if pending or update != style:
            target = target or probe.get(key)
        status[handle] = (
            "substitute"
            if fallback
            else "restore"
            if (a or b)
            else "companion"
            if pending
            else "installed"
        )
        if review_encoding:
            status[handle] = "restored_review_encoding"
    return Plan(
        expected, changes, companions, status, missing, target or next(iter(probe.values()), None)
    )


def sibling_lookup(directory):
    def check(name, options):
        if not local_name(name):
            return "conflict"
        file = directory / name
        if not file.exists():
            return None
        if not direct(file) or not file.is_file() or file.stat().st_size > 32 * 1024**2:
            return "conflict"
        identity = sha(file.read_bytes())
        return identity if identity in options else "conflict"

    return check


def edit_forms(first, work):
    """Every executable operand is a validated database handle or a fixed font alias."""
    lines = [
        '(setq ok (and (= (strcase (getvar "DWGNAME")) "RESULT.DWG") (= 1 (getvar "DWGTITLED"))))'
    ]
    for handle, after in work.changes.items():
        if not HANDLE.fullmatch(handle):
            raise ValueError("unsafe style handle")
        old = first.styles[handle]
        lines.append(
            f'(setq e (handent "{handle}") d (entget e) ok (and ok (= (cdr (assoc 0 d)) "STYLE")))'
        )
        for field, prev, value in ((3, old.primary, after.primary), (4, old.big, after.big)):
            if prev == value:
                continue
            if value not in (PRIMARY, "txt.shx") and not SAFE_ALIAS.fullmatch(value):
                raise ValueError("unsafe font reference")
            lines.append(f'(if ok (setq d (subst (cons {field} "{value}") (assoc {field} d) d)))')
        lines.append("(setq ok (and ok (entmod d)))")
    if not work.probe or not HANDLE.fullmatch(work.probe):
        raise ValueError("no editable text for reversible proof")
    lines.extend(
        [
            f'(setq e (handent "{work.probe}") d (entget e) a (assoc 40 d))',
            '(setq ok (and ok (member (cdr (assoc 0 d)) \'("TEXT" "MTEXT")) a '
            "(setq b (cons 40 (+ (cdr a) 0.25))) "
            "(entmod (subst b a d)) (equal b (assoc 40 (entget e)) 0.00001) "
            "(entmod d) (equal a (assoc 40 (entget e)) 0.00001)))",
            '(if ok (progn (command "_.REGENALL") (command "_.QSAVE") '
            '(if (= 0 (getvar "DBMOD")) (progn (setq f (open "created.txt" "w")) '
            '(write-line (getvar "DWGNAME") f) (close f)))))',
        ]
    )
    return lines


def font_checks(work):
    if not all(SAFE_ALIAS.fullmatch(n) for n in work.companions):
        raise ValueError("invalid companion")
    return [
        '(setq chk (open "font-check.txt" "w" "utf8"))',
        *[f'(write-line (findfile "{name}") chk)' for name in sorted(work.companions)],
        "(close chk)",
    ]


def validate(first, second, work, folder):
    if (
        first.objects != second.objects
        or first.labels != second.labels
        or work.expected != second.styles
    ):
        raise ValueError("drawing changed beyond planned font substitutions")
    resolved = (folder / "font-check.txt").read_text(encoding="utf-8-sig").splitlines()
    for name, actual in zip(sorted(work.companions), resolved, strict=True):
        file = folder / name
        if (
            not direct(file)
            or (folder / Path(actual)).resolve(strict=True) != file.resolve(strict=True)
            or sha(file.read_bytes()) != work.companions[name]
        ):
            raise ValueError("wrong font loaded by AutoCAD")
