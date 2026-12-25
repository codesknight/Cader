"""Closed MTEXT trials on this session's newly created modelspace labels."""

from .sheet_paragraph import FAMILIES, runs, settings
from .sheet_paragraph import number as decimal

GLYPH_TRIALS = ("letters", "face", "adjusted", "spaced")
TRIALS = ("body", "regular", "compact", "serif", "fitted", "bearing", "weight", *GLYPH_TRIALS)
FILES = (
    "layout.ids",
    "choose.dat",
    *(s + ext for s in TRIALS for ext in (".dat", ".pdf", ".ready")),
)


def send(folder, name, candidates):
    temp = folder / (name + ".tmp")
    last = -1
    with temp.open("x", encoding="ascii") as stream:
        for candidate in candidates:
            i, row = candidate["index"], candidate["row"]
            if type(i) is not int or i <= last:
                raise ValueError("invalid layout order")
            last = i
            from .sheet_live import number

            style = int(row.get("style") == "CADER_SONG")
            head, vertical, width, track = settings(row)
            tail = (
                decimal(row["paragraph"]["tail"], 0.76, 1.4) if "tail" in row["paragraph"] else "0"
            )
            extra = ""
            if "runs" in row["paragraph"]:
                family, pairs = runs(row)
                tail = str(family + 2)
                extra = str(len(pairs)) + "\n" + "".join(f"{w}\n{t}\n" for w, t in pairs)
            stream.write(
                f"{i}\n{number(row['height'])}\n{style}\n{head}\n{vertical}\n{width}\n{track}\n{tail}\n"
                + extra
            )
    temp.rename(folder / (name + ".dat"))


def script_lines():
    # No handles, content, coordinates, layers, paths, commands or arbitrary
    # format strings in the feedback files. Construct the new paragraph from
    # this document's original TEXT. Trial pairs are reversed before every pass.
    fonts = " ".join('"' + ("\\\\f" + v + ";" if v else "") + '"' for v in FAMILIES)
    return [
        "(defun layoutnum (f lo hi / s) (setq s (read-line f)) "
        '(if (and s (<= 1 (strlen s) 14) (not (wcmatch s "*[~0-9.]*")) '
        '(<= lo (atof s) hi)) s (progn (setq ok nil) "0")))',
        "(defun glyphs (f word code / n i s w t1) "
        "(setq n (atoi (layoutnum f 1 8)) i 1 "
        f"s (nth (- (atoi code) 2) '({fonts}))) "
        "(if (/= n (strlen word)) (setq ok nil)) "
        "(while (and ok (<= i n)) (setq w (layoutnum f 0.25 2) t1 (layoutnum f 0.76 1.4) "
        r's (strcat s "\\W" w ";\\T" t1 ";" (substr word i 1)) i (1+ i))) s)',
        "(defun swaplabels (file final / f ids dst h d a i next z st "
        "head va wd tr str old new tail word n) "
        '(setq f (open file "r") ids (open "created.ids" "r") next (read-line f) i 0 pairs nil) '
        '(if final (setq dst (open "layout.ids" "w"))) '
        "(while (and ok (setq h (read-line ids))) "
        "(if (and next (= i (atoi next))) (progn "
        "(setq old (handent h) d (entget old) a (cdr (assoc 40 d)) "
        'z (atof (layoutnum f 1 280)) st (if (= (layoutnum f 0 1) "1") "CADER_SONG" "CADER") '
        "head (layoutnum f 1 1.45) va (layoutnum f 0 2) "
        "wd (layoutnum f 0.25 2) tr (layoutnum f 0.76 1.4) "
        "tail (layoutnum f 0 5) word (cdr (assoc 1 d)) n (strlen word)) "
        '(if (member tail \'("2" "3" "4" "5")) (setq word (glyphs f word tail)) '
        '(progn (if (/= tail "0") (if (not (<= 0.76 (atof tail) 1.4)) (setq ok nil) '
        '(setq word (strcat (if (> n 1) (substr word 1 (1- n)) "") '
        r'"\\T" tail ";" (substr word n))))) '
        r'(setq word (strcat "\\W" wd ";\\T" tr ";" word)))) '
        '(if (and ok (= (cdr (assoc 0 d)) "TEXT") '
        "(or (= (cdr (assoc 72 d)) 4) (and (= (cdr (assoc 72 d)) 0) "
        '(= (cdr (assoc 73 d)) 0) (= head "1") (member tail \'("2" "3" "4" "5")))) '
        '(= (cdr (assoc 50 d)) 0.0) (member va \'("0" "1" "2")) '
        '(<= 0.72 (/ z a) 1.35) (tblsearch "STYLE" st) '
        r'(setq str (strcat "{\\H" head "x;}\\A" va ";{" word "}")) '
        '(entmake (list \'(0 . "MTEXT") \'(100 . "AcDbEntity") (assoc 8 d) '
        '\'(100 . "AcDbMText") (if (= (cdr (assoc 72 d)) 4) '
        "(cons 10 (cdr (assoc 11 d))) (assoc 10 d)) "
        "(cons 40 z) (cons 7 st) (cons 1 str) (cons 71 (if (= (cdr (assoc 72 d)) 4) 5 7)) "
        "'(41 . 0.0))) (setq new (entlast)) "
        '(= (cdr (assoc 0 (entget new))) "MTEXT") (entdel old)) '
        "(setq pairs (cons (cons old new) pairs) h (cdr (assoc 5 (entget new)))) "
        "(setq ok nil)) (setq next (read-line f)))) "
        "(if final (write-line h dst)) (setq i (1+ i))) "
        "(close f) (close ids) (if final (close dst)) (if next (setq ok nil)))",
        "(defun unswap (/ p) (foreach p pairs "
        "(if (not (and (entdel (cdr p)) (entdel (car p)))) (setq ok nil))) (setq pairs nil))",
    ]
