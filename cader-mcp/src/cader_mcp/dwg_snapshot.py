"""Read-only DXF-group audit of a private Core Console working copy."""

import hashlib
import re
from collections import Counter
from dataclasses import dataclass

from .sheet_live import run

HANDLE = re.compile("[0-9A-F]{1,16}")
LABELS = ("TEXT", "MTEXT", "ATTRIB", "ATTDEF")


@dataclass(frozen=True)
class Style:
    name: str
    primary: str
    big: str
    flags: int


@dataclass
class Snapshot:
    styles: dict
    labels: dict
    objects: dict
    counts: Counter


def survey():
    # Only fixed forms reach the command interpreter. Never read a drawing string as Lisp.
    return [
        '(setq f (open "readback.txt" "w" "utf8"))',
        '(defun attr (c d) (if (assoc c d) (cdr (assoc c d)) ""))',
        "(defun line (s) (write-line s f))",
        '(line (getvar "DWGNAME"))',
        '(setq st (tblnext "STYLE" T))',
        '(while st (setq d (entget (tblobjname "STYLE" (attr 2 st)))) '
        '(line "S") (line (attr 5 d)) (line (attr 2 d)) (line (attr 3 d)) '
        '(line (attr 4 d)) (line (itoa (attr 70 d))) (setq st (tblnext "STYLE")))',
        "(defun record (e / d k x) (setq d (entget e) k (attr 0 d)) "
        '(line "E") (line (attr 5 d)) (line k) '
        "(foreach x d (if (and (>= (car x) 0) (< (car x) 300) (/= (car x) 102)) (prin1 x f))) "
        '(line "") (if (member k \'("TEXT" "MTEXT" "ATTRIB" "ATTDEF")) '
        "(progn (line (attr 7 d)) (foreach x d (if (member (car x) '(1 3)) "
        '(princ (cdr x) f))) (line ""))))',
        '(setq sel (ssget "_X") j 0)',
        "(if sel (repeat (sslength sel) (setq e (ssname sel (float j)) j (1+ j)) "
        "(record e) (if (= 1 (attr 66 (entget e))) (while (and (setq e (entnext e)) "
        '(/= (attr 0 (entget e)) "SEQEND")) (record e)))))',
        '(setq blk (tblnext "BLOCK" T))',
        "(while blk (if (and (= 0 (logand 12 (attr 70 blk))) "
        '(not (wcmatch (strcase (attr 2 blk)) "`*MODEL_SPACE,`*PAPER_SPACE*"))) '
        "(progn (setq e (cdr (assoc -2 blk))) "
        '(while (and e (/= (attr 0 (entget e)) "ENDBLK")) '
        '(record e) (setq e (entnext e))))) (setq blk (tblnext "BLOCK")))',
        '(line "END") (close f)',
    ]


def parse(path):
    styles, labels, objects = {}, {}, {}
    counts = Counter()
    if path.stat().st_size > 256 * 1024**2:
        raise ValueError("excessive snapshot")
    with path.open(encoding="utf-8-sig") as stream:

        def line():
            value = stream.readline()
            if not value.endswith("\n"):
                raise ValueError("incomplete readback")
            return value[:-1]

        if line().lower() != "result.dwg":
            raise ValueError("wrong working copy")
        while (tag := line()) != "END":
            key = line()
            if not HANDLE.fullmatch(key) or key in styles or key in objects:
                raise ValueError("invalid object identity")
            if tag == "S":
                styles[key] = Style(line(), line(), line(), int(line()))
            elif tag == "E":
                typ = line()
                counts[typ] += 1
                objects[key] = hashlib.sha256(line().encode()).digest()
                if typ in LABELS:
                    labels[key] = (typ, line(), line())
            else:
                raise ValueError("corrupt audit")
        if stream.read() or not styles or not objects:
            raise ValueError("unsupported or incomplete drawing")
    return Snapshot(styles, labels, objects, counts)


def inspect(folder, console, phase, checks=()):
    run([*survey(), *checks], folder, console, phase, True)
    path = folder / (phase + ".txt")
    (folder / "readback.txt").rename(path)
    return parse(path)
