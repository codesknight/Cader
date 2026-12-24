"""Optional CAD print specialist. Keep the original P3.16 recognizer independent."""

from pathlib import Path

from . import cad_sequence as sequence
from .sheet_font_inventory import direct

MODEL = Path(".cader/skills/cad-print-ocr/sequence.bin")
PINNED_SHA256 = "04b82e66b5efac3f866f2000c8a1121a1b90f5c7f500ab8d7144bcb2cef4cf76"


def current():
    try:
        path = MODEL.absolute()
        if (
            not PINNED_SHA256
            or not path.is_file()
            or not direct(path)
            or path.resolve(strict=True) != path
            or not path.is_relative_to(Path.cwd().resolve())
        ):
            return None
        stat = path.stat()
        if stat.st_size > sequence.LIMIT:
            return None
        model = sequence._load(
            path, PINNED_SHA256, (stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size)
        )
        return model if model[1].get("base") == sequence.PINNED_SHA256 else None
    except (OSError, ValueError, KeyError, TypeError, RuntimeError):
        return None


def read_line(ink):
    model = current()
    return sequence.infer(ink, model) if model else None


def accepted(result):
    model = current()
    return bool(model and sequence.passes(result, model[1]))
