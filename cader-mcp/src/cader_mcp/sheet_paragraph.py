"""Bounded numeric MTEXT layout. Empty formatting runs add no characters."""

import math
import re


def number(value, low, high):
    if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError("invalid MTEXT format")
    return f"{value:.5f}".rstrip("0").rstrip(".")


def attachment(row):
    if "paragraph" not in row:
        return 1
    p = row["paragraph"]
    if "spaced" in p:
        measured = "body" in p
        keys = {"head", "vertical", "track", "spaced", "width"}
        if measured:
            keys.update(("body", "left"))
            number(p["body"], 0.8, 1.25)
        if (
            set(p) != keys
            or row.get("factor") != 1
            or type(p["spaced"]) is not int
            or p["spaced"] not in (1, 2, 3)
            or (not measured and (p["head"] != 1 or p["vertical"] != 2))
            or (measured and (type(p["left"]) is not int or p["left"] not in (4, 7)))
            or row.get("rotation", 0)
            or row.get("style", "CADER") != "CADER"
            or len(row["value"]) > 24
            or not re.fullmatch(r"[\u3400-\u9fff]+(?: {1,4}[\u3400-\u9fff]+)+", row["value"])
        ):
            raise ValueError("invalid spaced label")
        return p.get("left", 7)
    if "bottom" in p:
        if p["bottom"] is not True or "runs" not in p or p["head"] != 1:
            raise ValueError("invalid bottom attachment")
        return 7
    return 5


def inclined(row):
    """A separately tagged left-bottom proof run, never raw formatting."""
    p = row["paragraph"]
    if "inclined" not in p:
        return False
    angle = row.get("rotation")
    if (
        set(p) != {"inclined", "bottom", "head", "vertical", "family", "bold", "track", "runs"}
        or p["inclined"] is not True
        or p["bottom"] is not True
        or p["vertical"] != 2
        or p["family"] != 1
        or p["bold"] not in (1, 2, 3)
        or p["track"] != 1
        or p["head"] != 1
        or type(angle) not in (float, int)
        or not 0 <= angle < 360
        or not 0.65 <= min(angle, 360 - angle) <= 4
        or row["type"] != "MTEXT"
        or row.get("layer") != "LABELS"
        or "align" in row
        or "style" in row
        or row["factor"] != 1
        or not re.fullmatch(r"[\u3400-\u9fff]{2,8}[:：]?", row["value"])
    ):
        raise ValueError("unsupported inclined specimen")
    return True


def settings(row):
    p = row["paragraph"]
    attachment(row)
    slope = inclined(row)
    vertical = p["vertical"]
    if (
        row["type"] != "MTEXT"
        or (
            row.get("rotation", 0) != 0
            and not slope
            and not (
                row["rotation"] == 270 and "bold" in p and "runs" in p and attachment(row) == 7
            )
        )
        or row.get("align")
        or type(vertical) is not int
        or vertical not in (0, 1, 2)
        or len(row["value"]) > 24
        or row.get("style", "CADER") not in ("CADER", "CADER_SONG")
    ):
        raise ValueError("unsupported middle paragraph")
    return (
        number(p["head"], 1, 1.45),
        str(vertical),
        number(row["factor"], 0.25, 2),
        number(p["track"], 0.76, 1.4),
    )


FAMILIES = ("", "SimHei|b1|i0|c134|p2", "SimSun|b0|i0|c134|p2", "Arial|b1|i0|c0|p34")

# Local, bottom-attached specimens use an explicitly bound face. These codes
# do not extend the positional family indices in the live substitution protocol.
BOLD_FACES = {
    1: "SimHei|b1|i0|c134|p2",
    2: "Microsoft YaHei|b1|i0|c134|p2",
    3: "DengXian|b1|i0|c134|p2",
    4: "Arial|b1|i0|c0|p34",
    5: "Arial Black|b0|i0|c0|p34",
    6: "Verdana|b1|i0|c0|p34",
    7: "Segoe UI|b1|i0|c0|p34",
}


def runs(row):
    """Only bounded numeric widths and advances, one pair per original character."""
    p = row["paragraph"]
    items = p["runs"]
    family = p["family"]
    if (
        type(family) is not int
        or family not in range(len(FAMILIES))
        or (family == 3 and not row["value"].isascii())
        or "tail" in p
        or not isinstance(items, list)
        or not 1 <= len(items) == len(row["value"]) <= 8
        or any(not isinstance(pair, list) or len(pair) != 2 for pair in items)
    ):
        raise ValueError("invalid glyph settings")
    return family, [(number(w, 0.25, 2), number(t, 0.76, 1.4)) for w, t in items]


def content(row, *, encoded=False):
    from .sheet_live import literal

    escaped = literal(row["value"])
    head, vertical, width, track = settings(row)
    if "spaced" in row["paragraph"]:
        # Keep every space in one literal run. Formatting between adjacent
        # blanks can break editable word selection and alter the advance.
        face = BOLD_FACES[row["paragraph"]["spaced"]]
        width = number(row["paragraph"]["width"], 0.25, 2)
        prefix = rf"{{\H{head}x;}}\A{vertical};{{\f{face};\W{width};\T{track};"
        if "body" in row["paragraph"]:
            prefix += rf"\H{number(row['paragraph']['body'], 0.8, 1.25)}x;"
        raw = prefix + row["value"] + "}"
        return literal_runs(raw) if encoded else raw
    if "runs" in row["paragraph"]:
        family, pairs = runs(row)
        face = rf"\f{FAMILIES[family]};" if family else ""
        if "bold" in row["paragraph"]:
            code = row["paragraph"]["bold"]
            if (
                type(code) is not int
                or code not in BOLD_FACES
                or family != 1
                or attachment(row) != 7
                or (code >= 4 and not row["value"].isascii())
            ):
                raise ValueError("unsupported specimen face")
            face = rf"\f{BOLD_FACES[code]};"
        raw = rf"{{\H{head}x;}}\A{vertical};{{" + face
        for ch, (w, t) in zip(row["value"], pairs, strict=True):
            raw += rf"\W{w};\T{t};" + ch
        if len(raw) > 230:
            raise ValueError("long glyph paragraph")
        return literal_runs(raw + "}") if encoded else raw + "}"
    prefix = rf"{{\H{head}x;}}\A{vertical};{{\W{width};\T{track};"
    value = escaped if encoded else row["value"]
    if "tail" in row["paragraph"]:
        if not row["value"].isascii():
            raise ValueError("last-glyph tracking requires ASCII")
        tail = number(row["paragraph"]["tail"], 0.76, 1.4)
        value = value[:-1] + (r"\\T" if encoded else r"\T") + tail + ";" + value[-1]
    return (prefix.replace("\\", "\\\\") if encoded else prefix) + value + "}"


def literal_runs(value):
    # Formatting is generated above. Input characters have already passed literal().
    return "".join(
        (f"\\\\U+{ord(ch):04X}" if ord(ch) >= 128 else ch.replace("\\", "\\\\")) for ch in value
    )


def predict(row):
    """Estimated visible box in the original (x right, y down) image frame.

    Native middle attachment is the origin. For an upper-aligned numeric run,
    the empty formatting run contributes half the excess nominal height.
    CJK has its own ascent; the first part of this range does not move ink.
    """
    from .cad_font_metrics import predict as text_metrics

    settings(row)
    if row["paragraph"]["vertical"] != 2 or attachment(row) != 5:
        return
    # The zero-length leading run measured the same cap box for both
    # native styles on the probe sheet. Preserve the per-style bearings below.
    ref = dict(row, type="TEXT", align="MIDDLE", style="CADER")
    ref.pop("paragraph")
    metrics = text_metrics(ref)
    if not metrics:
        return
    size = row["height"]
    p = row["paragraph"]
    han = any("\u3400" <= ch <= "\u9fff" for ch in row["value"])
    movement = max(0.175, 0.0875 + (p["head"] - 1) / 2) if han else (p["head"] - 1) * 0.5
    metrics["dy"] = -size * movement if han else metrics["dy"] - size * movement
    if row.get("style", "CADER") == "CADER":
        metrics["dx"] += size * row["factor"] * (0.035 if han else 0.05)
        metrics["dy"] += size * (-0.013 if han else 0.017)
    pitch = metrics["w"] / len(row["value"])
    metrics["dx"] -= pitch * (p.get("tail", p["track"]) - 1) / 2
    metrics["baseline"] -= size * movement
    metrics["w"] *= 1 + (p["track"] - 1) * (len(row["value"]) - 1) / len(row["value"])
    return metrics
