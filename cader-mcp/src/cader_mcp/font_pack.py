"""Local content-addressed CAD font bundle. Never extract a user-provided path."""

import argparse
import hashlib
import json
import os
import re
import uuid
import zipfile
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path, PureWindowsPath

from .sheet_font_inventory import SUFFIXES, direct, renderer

PACK = Path(".cader/skills/cad-fonts/cad-fonts.zip")
EXTRA = {".shp", ".pfb", ".pfm", ".pfa", ".fon", ".fnt", ".rsc", ".sxk", ".gsf", ".otc"}
MAX_FONT = 64 * 1024**2
DIGEST = re.compile("[a-f0-9]{64}")
SHX = ("bigfont", "shapes", "unifont")
OUTLINE = ("ttf", "ttc", "otf")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def kind(data):
    for name in SHX:
        if data.startswith(b"AutoCAD-86 " + name.encode() + b" "):
            return name
    return {b"\0\1\0\0": "ttf", b"ttcf": "ttc", b"OTTO": "otf"}.get(data[:4], "archive")


def entries(root):
    if not direct(root) or not root.is_dir():
        raise ValueError("invalid font directory")
    for folder, dirs, files in os.walk(root):
        base = Path(folder)
        dirs[:] = sorted(d for d in dirs if direct(base / d))
        for name in sorted(files):
            p = base / name
            if p.suffix.lower() in SUFFIXES | EXTRA and direct(p) and p.is_file():
                yield p


def build(library, fallback, target=PACK):
    """Bundle duplicate names as separate aliases. Store one immutable object per hash."""
    from .sheet_bigfont import BigFont

    if not direct(fallback) or fallback.suffix.lower() != ".shx":
        raise ValueError("expected a regular BIGFONT")
    if fallback.stat().st_size > MAX_FONT or not BigFont(fallback.read_bytes()).supports("电气"):
        raise ValueError("fallback must render Chinese electrical text")
    if not target.resolve().is_relative_to(Path.cwd().resolve()):
        raise ValueError("outside workspace")
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise FileExistsError("bundle exists, preserve it before rebuilding")
    temp = target.with_suffix("." + uuid.uuid4().hex + ".partial")
    rows = []
    seen = set()
    with zipfile.ZipFile(temp, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=2) as archive:
        archive.write("configs/skills/cad-fonts/SKILL.md", "SKILL.md")
        for path in [fallback, *entries(library)]:
            if path.stat().st_size > MAX_FONT:
                raise ValueError("oversized font resource")
            raw = path.read_bytes()
            digest = sha(raw)
            typ = kind(raw)
            if not rows and typ != "bigfont":
                raise ValueError("not a BIGFONT")
            name = (
                ("fallback/" + path.name)
                if not rows
                else "library/" + path.relative_to(library).as_posix()
            )
            rows.append(dict(path=name, sha256=digest, kind=typ, size=len(raw)))
            if digest not in seen:
                archive.writestr("objects/" + digest, raw)
                seen.add(digest)
        data = dict(version=1, fallback=rows[0]["sha256"], files=rows)
        archive.writestr("index.json", json.dumps(data, ensure_ascii=False).encode())
    pack = Pack(temp)
    for digest in pack.objects:
        pack.raw(digest)
    pack.close()
    if target.exists():
        raise FileExistsError("bundle exists, preserve it before rebuilding")
    temp.rename(target)
    return pack.summary()


class Pack:
    def __init__(self, path):
        self.path = path
        self.reader = lru_cache(maxsize=12)(self._reader)
        self.zip = zipfile.ZipFile(path)
        entries = self.zip.infolist()
        if (
            len({e.filename for e in entries}) != len(entries)
            or self.zip.getinfo("index.json").file_size > 16 * 1024**2
        ):
            raise ValueError("invalid bundle")
        meta = json.loads(self.zip.read("index.json"))
        if meta["version"] != 1:
            raise ValueError("unsupported bundle")
        self.fallback = meta["fallback"]
        self.aliases = defaultdict(list)
        self.objects = {}
        self.rows = meta["files"]
        for row in self.rows:
            digest = row["sha256"]
            if not DIGEST.fullmatch(digest):
                raise ValueError("invalid identity")
            self.objects[digest] = row
            name = PureWindowsPath(row["path"]).name.casefold()
            if digest not in self.aliases[name]:
                self.aliases[name].append(digest)
        if self.objects[self.fallback]["kind"] != "bigfont":
            raise ValueError("missing BIGFONT")

    def close(self):
        self.reader.cache_clear()
        self.zip.close()

    def summary(self):
        return dict(
            files=len(self.rows),
            unique=len(self.objects),
            names=len(self.aliases),
            conflicts=sum(len(v) > 1 for v in self.aliases.values()),
            formats=Counter(x["kind"] for x in self.rows),
            fallback=self.fallback,
        )

    def raw(self, digest):
        row = self.objects[digest]
        info = self.zip.getinfo("objects/" + digest)
        if not 0 <= info.file_size == row["size"] <= MAX_FONT:
            raise ValueError("wrong resource size")
        raw = self.zip.read(info)
        if sha(raw) != digest or kind(raw) != row["kind"]:
            raise ValueError("font changed")
        return raw

    def _reader(self, digest):
        typ = self.objects[digest]["kind"]
        if typ == "archive":
            return None
        raw = self.raw(digest)
        if typ == "bigfont":
            from .sheet_bigfont import BigFont

            return BigFont(raw, legacy=True).mask
        if typ == "shapes" and len(raw) > 2 * 1024**2:
            return None
        try:
            return renderer(raw, typ)
        except (ImportError, MemoryError):
            raise
        except Exception:
            if typ != "shapes":
                raise
            from .sheet_bigfont import LegacyShapes

            return LegacyShapes(raw).mask

    def mask(self, digest, text):
        if not 1 <= len(text) <= 128 or not text.isprintable():
            return None
        try:
            render = self.reader(digest)
            if render:
                return render(text)
        except (ImportError, MemoryError):
            raise
        except Exception:
            # Malformed or unsupported shapes cannot become a glyph claim.
            return None

    def matches(self, name):
        leaf = PureWindowsPath(name).name.casefold()
        if re.fullmatch(r"cf[0-9a-f]{16}\.shx", leaf):
            return sorted(
                d
                for d in self.objects
                if d.startswith(leaf[2:18]) and self.objects[d]["kind"] in SHX
            )
        if not PureWindowsPath(leaf).suffix:
            leaf += ".shx"
        return sorted(self.aliases.get(leaf, ()))

    def resolve(self, name, text, preferred=None):
        choices = self.matches(name)
        if preferred and preferred not in choices:
            raise ValueError("requested version does not match font")
        fallback = self.matches("simplex.shx") if text.isascii() else [self.fallback]
        candidates = [preferred] if preferred else [*choices, *fallback]
        for digest in dict.fromkeys(candidates):
            typ = self.objects[digest]["kind"]
            if not text.isprintable() or not text.strip() or len(text) > 128:
                break
            if typ == "bigfont":
                chinese = "".join(c for c in text if not c.isascii())
                latin = "".join(c for c in text if c.isascii() and not c.isspace())
                if not chinese or not all(
                    self.mask(digest, chinese[i : i + 32]) is not None
                    for i in range(0, len(chinese), 32)
                ):
                    continue
                if latin and not any(
                    self.mask(d, latin) is not None for d in self.matches("simplex.shx")
                ):
                    continue
            elif self.mask(digest, text) is None:
                continue
            return dict(
                digest=digest,
                substitute=digest not in choices,
                versions=len(choices),
                kind=typ,
                conflict_review=not preferred and len(choices) > 1,
                glyph_verified=True,
                primary="simplex.shx" if typ == "bigfont" else None,
                encoding_review=typ == "bigfont" and digest != self.fallback,
            )
        return dict(
            digest=None,
            substitute=False,
            versions=len(choices),
            kind="unresolved",
            glyph_verified=False,
        )


@lru_cache(maxsize=2)
def opened(path, stamp):
    return Pack(path)


def current():
    if not PACK.is_file():
        return None
    path = PACK.resolve(strict=True)
    if not path.is_relative_to(Path.cwd().resolve()) or not direct(PACK):
        raise ValueError("misplaced font pack")
    return opened(path, path.stat().st_mtime_ns)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="op", required=True)
    make = subs.add_parser("build")
    make.add_argument("library", type=Path)
    make.add_argument("fallback", type=Path)
    subs.add_parser("status")
    subs.add_parser("scan")
    search = subs.add_parser("search")
    search.add_argument("text")
    prepare = subs.add_parser("prepare")
    prepare.add_argument("source", type=Path)
    find = subs.add_parser("lookup")
    find.add_argument("name")
    find.add_argument("text")
    find.add_argument("--sha256")
    args = parser.parse_args()
    if args.op == "build":
        result = build(args.library, args.fallback)
    elif args.op == "prepare":
        from .font_delivery import prepare

        result = prepare(args.source)
    else:
        bundle = current()
        if not bundle:
            parser.error("no local font bundle")
        if args.op == "status":
            result = bundle.summary()
        elif args.op == "scan":
            from .font_index import scan

            result = scan(bundle)
        elif args.op == "search":
            from .font_index import search_faces

            faces = search_faces(bundle, args.text)
            for item in faces:
                item["name"] = PureWindowsPath(bundle.objects[item["digest"]]["path"]).name
            result = dict(candidates=faces, glyph_verified=False)
        else:
            result = bundle.resolve(args.name, args.text, args.sha256)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
