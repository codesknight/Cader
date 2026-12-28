"""Read-only comparison against the first page of published Wattuino drawings.

The source is Watterott's CC BY-SA 4.0 hardware/ directory at the same
revision as eagle_blind.P378. A matching layout does not establish that a
published label is correct. Never substitute its text into the schematic.
"""

import argparse
import io
import json
import math
import re
from itertools import pairwise
from pathlib import Path

import eagle_blind as cohort
import walrus_sheet as sheet
from walrus_sheet import require, sha

EXAMPLES = {"p379-21": cohort.WATT}
NANITE = "Wattuino/Wattuino-Nanite"
PDF = {
    cohort.WATT: "db23f7683ada3a9e8bee321dbcabe38db0d8a6cc5dc4355cf97f3ca9933d811f",
    NANITE
    + "841_v11": "6960306ddcc3bd21bc7c3262fdd3361deb1b0a68e68fb491c927cf642c2f8af9",
    NANITE
    + "85_v10": "9ff7bc2470982d2bd8cf633fc72db3a26e3319a0e734a2bf9199c0a55beef227",
    NANITE
    + "85_v11": "bd0fa21f1c1b3f24fa30aca4bf60d3e2e1dc7e04685b37a0f42678832158ec31",
}


# The other 23 releases are only surveyed for registration of sheet 1.
# The 28th P3.78 pair has no co-named published PDF.
SHEET_ONE = {
    **PDF,
    "Wattuino/Wattuino-Pro-Mini-PB_v10": (
        "f42a8244f1c5a84da7b4925b3a249c940daee2e3f4126bc389fa6ce29b97ccdc"
    ),
    "FabScan-Shield/FabScan-Shield_v10": (
        "57c74d6bbd01b9b78f0c12ebbeafd9e81d439e5c3034f3ea019ef6733f034f8f"
    ),
    "FabScan-Shield/FabScan-Shield_v11": (
        "bd410d10027ed3b7ba8c75d20563fc6c3937bfc2a9d5fed86737abb85d2c45fe"
    ),
    "LoRa-Bee/LoRa-Bee_v10": (
        "bc17505848a268ffb60d1fbbdd5cc959460ef9f20b315ade2f6971eaf1816b5d"
    ),
    "LoRa-Bee/LoRa-Bee_v11": (
        "ffc407bcee594831d43b76d4173be0a7d68ae64e84b6a1d8e579a3fababea861"
    ),
    "LoRa-Bee/LoRa-Bee_v12": (
        "50a7562ab25b57d9b46e42d380a6f2053f892d169e620e28de4ec8064fb0d2e1"
    ),
    "LAN-Bee/LAN-Bee_v10": (
        "869aaa15ee519ba121d49ec7fa9aa6f1d77568223e406ab3902aac50ba95724d"
    ),
    "LAN-Bee/LAN-Bee_v11": (
        "a2b5a50b015c3bd083aabf0804cbd43276cc5c0532b4559516afed98e790e84b"
    ),
    "LAN-Bee/LAN-Bee_v12": (
        "df2a550ca1617021e614e2f6eb76514ec33f71381cfd94f1fce12ba4757d4f65"
    ),
    "CO2-Ampel/CO2-Ampel-Pro_v12": (
        "99d989b77e3ea7666206f05ebc7e29708927735b0bff68b041d9db2f05fe742e"
    ),
    "CO2-Ampel/CO2-Ampel_v10": (
        "84b69c44015b3334efac7138f142579b9788cf9db6eacfcdcf13907545155775"
    ),
    "CO2-Ampel/CO2-Ampel_v11": (
        "f71fd23a647a49d8d51c8b02c97cdd07dccb1eab38f75ec0d0f459c4c0daf60a"
    ),
    "mSD-Shield/mSD-Shield-Mega_v10": (
        "5486660bf4c7af6ee95385c0ebf9f2625d099b8afb4467466ec3088bac5e3042"
    ),
    "mSD-Shield/mSD-Shield-Mega_v11": (
        "764598553d53012865a55305fe2262a8bfd9b94f356790e7ec0f887a7dfb6c85"
    ),
    "mSD-Shield/mSD-Shield-Mega_v12": (
        "1b07401b661b6b13ceb3c211ed5fcbea2269f6886a636c8aea6b07bd52d9456c"
    ),
    "mSD-Shield/mSD-Shield_v10": (
        "f6669f8c86b99893d1f2803aaa543fbe12b1ab7cbf9fd3fadf4cdf95c12254e2"
    ),
    "mSD-Shield/mSD-Shield_v11": (
        "12cff434d55e66e833ffeccccf38fe869f5d7b5faf7eb1bbf99581f2aa26654a"
    ),
    "RedFly-Shield/RedFly-Shield_v11": (
        "6d12f6374bfe6bb97320b6f7a3b981db4a5d371b2f99963b46566cff8b4af82b"
    ),
    "RedFly-Shield/RedFly-Shield_v12": (
        "bdbc2281db79c7642a6aad884cde4e3f6f34f5f0db7c9e35213b957674de95ef"
    ),
    "RedFly-Shield/RedFly-Shield_v13": (
        "b3f3c311268576937a6a21be69ff6860cabf8c36eb35543937e7e167fbb534b3"
    ),
    "RedFly-Shield/RedFly-Shield_v14": (
        "094edb52bf7d31de2e6ff2792bef453d436d5e697968ce18d150a7a85c9aa04e"
    ),
    "WiFi-Bee/WiFi-Bee_v10": (
        "f12f18f58f6cbef7cf8658c32397abbcfabd87d2481f54562d01bf50724d9f1b"
    ),
    "WiFi-Bee/WiFi-Bee_v11": (
        "e1027a025f4b0646ce945c32b1807437c132fa7e868150206270fbca0328cabb"
    ),
}


def _fit(reference, published, *, quantized=False):
    """Match every individual wire in landscape drawing coordinates, in PDF points."""
    require(len(reference) == len(published) > 0, "different wire inventory")

    def extent(lines, i):
        axis = [p[i] for line in lines for p in line]
        span = max(axis) - min(axis)
        require(span > 0, "degenerate extent")
        return min(axis), span

    def fit(i):
        a, b = extent(reference, i)
        c, d = extent(published, i)
        if quantized:
            # Grid rounding at either extreme biases the scale on short axes.
            # Fit the sorted marginal distributions, then still demand a unique
            # two-end match for every single line under the original tolerance.
            from statistics import linear_regression

            return linear_regression(
                sorted(p[i] for pair in reference for p in pair),
                sorted(p[i] for pair in published for p in pair),
            )
        return d / b, c - a * d / b

    sx, tx = fit(0)
    sy, ty = fit(1)
    require(3 < sx < 3.1 and abs(sx - sy) < 0.001, "incompatible scale")

    def transform(p):
        return (p[0] * sx + tx, p[1] * sy + ty)

    def residual(line, other):
        a, b = map(transform, line)
        c, d = other
        return min(
            max(math.dist(a, c), math.dist(b, d)), max(math.dist(a, d), math.dist(b, c))
        )

    used = set()
    maximum = 0
    for line in reference:
        hits = [(i, residual(line, pair)) for i, pair in enumerate(published)]
        hits = [v for v in hits if v[1] <= 0.12]
        require(
            len(hits) == 1 and hits[0][0] not in used, "unmatched or ambiguous wire"
        )
        index, delta = hits[0]
        used.add(index)
        maximum = max(maximum, delta)
    return transform, sy, maximum


def columns(page):
    labels = []
    for obj in page.findall("plain/text"):
        if obj.get("layer") != "97" or obj.get("align") != "center-left":
            continue
        require(
            set(obj.attrib) <= {"x", "y", "size", "layer", "align", "rot"}
            and obj.get("rot", "R0") in ("R0", "R180")
            and not len(obj)
            and re.fullmatch("[A-Z0-9]{1,8}", obj.text or "")
            and obj.get("size") == "1.778",
            "unsupported pin caption",
        )
        labels.append(
            (tuple(map(float, sheet.xy(obj))), obj.get("rot") == "R180", obj.text)
        )
    require(
        len(labels) and len({p for p, _, _ in labels}) == len(labels),
        "ambiguous pin columns",
    )
    return labels


def _word(chars, anchor, left, height):
    """Read the complete text at this anchor, without looking for an expected string."""
    x, y = anchor
    glyphs = []
    for i, c in enumerate(chars):
        a, b, u, d, _, _ = c["matrix"]
        lo, hi = c["y0"], c["y1"]
        # PDF page coordinates are rotated 90 degrees relative to the sheet.
        if (
            abs((c["x0"] + c["x1"]) / 2 + y) > height * 0.58
            or abs((lo + hi) / 2 - x) > 8 * height
        ):
            continue
        if ((lo + hi) / 2 - x) * (-1 if left else 1) < -0.15:
            continue
        require(
            a == d == 0
            and b > 0 > u
            and hi > lo
            and abs(c["matrix"][4] + y - height / 2) < 0.16
            and len(c["text"]) == 1
            and c["text"].isascii()
            and c["text"].isprintable(),
            "unexpected caption orientation",
        )
        glyphs.append((lo, hi, c["text"], i))
    glyphs.sort()
    require(
        glyphs and abs((glyphs[-1][1] if left else glyphs[0][0]) - x) < 0.15,
        "unbound caption",
    )
    require(
        all(abs(e[1] - f[0]) < 0.15 for e, f in pairwise(glyphs)),
        "discontinuous caption",
    )
    return "".join(c[2] for c in glyphs), {c[3] for c in glyphs}


def _lines(page, view):
    def wire(obj):
        color = obj["stroking_color"]
        return (
            isinstance(color, tuple)
            and len(color) == 3
            and color[0] == color[2] == 0
            and 0.45 < color[1] < 0.55
        )

    reference = [
        [(float(e.get("x" + s)), float(e.get("y" + s))) for s in "12"]
        for e in page.findall("nets/net/segment/wire")
    ]
    physical = [
        [(view.height - y, -x) for x, y in e["pts"]] for e in view.lines if wire(e)
    ]
    return reference, physical


def compare(page, view):
    reference, physical = _lines(page, view)
    convert, sy, residual = _fit(reference, physical)
    labels = columns(page)
    disagreements = []
    used = set()
    for index, (point, left, word) in enumerate(labels):
        published, indices = _word(view.chars, convert(point), left, 1.778 * sy)
        require(not indices & used, "reused caption")
        used.update(indices)
        if word != published:
            disagreements.append(index)
    return {
        "registered_wires": len(reference),
        "max_error_pt": round(residual, 4),
        "upright_labels": len(labels),
        "half_turn_inputs": sum(left for _, left, _ in labels),
        "matched_text": len(labels) - len(disagreements),
        "disputed_text": len(disagreements),
        "disputed_indices": disagreements,
    }


def _inputs(folder, pictures, name):
    raw = sheet.read(folder / (name + ".sch"))
    require(sha(raw) == cohort.P378[name][0], "unfrozen schematic")
    pdf = sheet.read(pictures / (name + ".pdf"))
    require(sha(pdf) == SHEET_ONE[name], "unfrozen publication")
    return sheet.ET.fromstring(raw).find("drawing/schematic/sheets/sheet"), pdf


def inspect(folder, name):
    import pdfplumber

    require(name in PDF, "unregistered caption set")
    page, pdf = _inputs(folder, folder, name)
    with pdfplumber.open(io.BytesIO(pdf)) as book:
        require(len(book.pages) == 2, "unexpected page count")
        return compare(page, book.pages[0])


def _caption_check(space, page):
    """Verify the stored source string, alignment point, glyph direction and visibility."""
    labels = columns(page)
    require(len(labels) == 14, "wrong caption set")
    layer = space.doc.layers.get("NOTES")
    style = space.doc.styles.get("Standard").dxf
    require(
        not layer.is_off()
        and not layer.is_frozen()
        and layer.dxf.plot == 1
        and style.font.casefold() == "txt"
        and not style.bigfont
        and not style.flags
        and not style.generation_flags
        and style.oblique == style.height == 0
        and style.width == 1,
        "unsupported caption layer or style",
    )
    texts = [e.dxf for e in space.query('TEXT[layer=="NOTES"]')]
    for (x, y), left, value in labels:
        nearby = [
            d
            for d in texts
            if math.dist(tuple(d.get("align_point") or d.insert), (x, y, 0)) < 0.001
        ]
        require(len(nearby) == 1, "missing or competing caption")
        d = nearby[0]
        require(
            d.text == value
            and d.style.casefold() == "standard"
            and d.hasattr("align_point")
            and math.dist(tuple(d.align_point), (x, y, 0)) < 1e-8
            and d.halign == (2 if left else 0)
            and d.valign == 2
            and abs(d.height - 1.778 * 0.82) < 1e-8
            and abs(d.width - 0.81) < 1e-8
            and d.rotation % 360 == 0
            and not d.text_generation_flag
            and not d.invisible
            and not d.hasattr("transparency")
            and not d.hasattr("true_color")
            and d.color == 256
            and d.thickness == d.oblique == 0
            and tuple(d.extrusion) == (0, 0, 1),
            "altered or hidden caption",
        )


def _check_annotations(labels, annotations, size):
    """Require one positioned SHX annotation on the correct side of each wire row."""
    width, height = size
    require((width, height) == (1191, 842), "unexpected print size")
    scale = min(width / 287, height / 204)
    used = set()
    for (x, y), left, value in labels:
        anchor = (x - 131.5) * scale + width / 2
        baseline = (y - 90) * scale + height / 2
        matches = []
        for i, (word, bounds) in enumerate(annotations):
            a, b, c, d = bounds
            lo, hi = sorted((a, c))
            if (
                abs((b + d) * 0.5 - baseline) > 1.25
                or abs((hi if left else lo) - anchor) > 4.5
            ):
                continue
            require(
                8 <= abs(d - b) <= 15
                and 7 <= hi - lo <= 30
                and (lo + hi < 2 * anchor) == left,
                "caption moved",
            )
            matches.append((i, word))
        require(
            len(matches) == 1 and matches[0][0] not in used and matches[0][1] == value,
            "missing or different printed caption",
        )
        used.add(matches[0][0])


def check_plot(schematic, proof, file):
    import pdfplumber

    require(proof["window"] == [-12, -12, 275, 192], "unexpected caption window")
    page = sheet.ET.fromstring(schematic).find("drawing/schematic/sheets/sheet")
    labels = columns(page)
    require(len(labels) == 14, "wrong printed caption count")
    with pdfplumber.open(file) as book:
        (view,) = book.pages
        records = [
            (a["contents"], a["data"]["Rect"])
            for a in view.annots
            if "SHX" in (a["title"] or "").upper() and a["contents"]
        ]
        _check_annotations(labels, records, (view.width, view.height))


def witness(folder):
    info = inspect(folder, cohort.WATT)
    require(
        info["registered_wires"] == 59
        and info["upright_labels"] == 14
        and info["half_turn_inputs"] == 7
        and info["matched_text"] == 13
        and info["disputed_text"] == 1
        and info["disputed_indices"] == [10],
        "different publication comparison",
    )
    return {
        k: v for k, v in info.items() if k not in ("disputed_indices", "max_error_pt")
    } | {
        "source_text_preserved": True,
        "review_only": True,
    }


def survey(folder, pictures):
    """No board, sheet wiring inference, or filename substitution on failure."""
    import pdfplumber

    results = {}
    for name in SHEET_ONE:
        page, pdf = _inputs(folder, pictures, name)
        with pdfplumber.open(io.BytesIO(pdf)) as book:
            reference, physical = _lines(page, book.pages[0])
            row = {"schematic_wires": len(reference), "colored_lines": len(physical)}
            try:
                _, _, error = _fit(reference, physical)
            except ValueError as exc:
                row.update(status="unverified", reason=str(exc))
            else:
                row.update(status="wire_geometry_only", max_error_pt=round(error, 4))
            results[name] = row
    return results


def review(folder):
    results = {}
    for name in PDF:
        try:
            results[name] = inspect(folder, name)
        except ValueError as err:
            if str(err) != "different wire inventory":
                raise
            results[name] = {"refused": str(err)}
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument(
        "--survey",
        type=Path,
        help="check first-page wires against all 27 PDFs under this folder",
    )
    args = parser.parse_args()
    result = survey(args.folder, args.survey) if args.survey else review(args.folder)
    print(json.dumps(result, indent=2))
