"""Local synthetic classification and counterfactual correction probe with installed fonts."""

import collections
import json

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from cader_mcp.sheet_decision import repair_rows
from cader_mcp.sheet_fonts import STYLES, fit, shape


def probe():
    t = collections.Counter()
    for style, fontname in STYLES.items():
        if shape(style, "QF12") is None:
            raise ValueError("probe requires installed font: " + fontname)
        for value in [
            "QF12",
            "KM38",
            "AC220",
            "MOTOR",
            "RLY",
            "ABC",
            "KX15",
            "PLC",
            "AV",
            "WI",
            "FX",
            "DN",
        ]:
            for h in [16, 28, 54]:
                if style != "CADER_SIMPLEX":
                    face = ImageFont.truetype(fontname, h)
                    im = Image.new("L", (h * 12, h * 3))
                    ImageDraw.Draw(im).text((4, 4), value, fill=255, font=face)
                    roi = (np.array(im) > 120).astype(np.uint8)
                else:
                    roi = (
                        cv2.resize(
                            shape(style, value)[0],
                            None,
                            fx=h * 0.008,
                            fy=h * 0.008,
                            interpolation=cv2.INTER_AREA,
                        )
                        > 80
                    ).astype(np.uint8)
                x, y, w, ht = cv2.boundingRect(roi)
                glyph = roi[y : y + ht, x : x + w]
                ranked = fit(glyph, value)
                t[style + "_total"] += 1
                t[style + "_top"] += int(bool(ranked) and ranked[0]["style"] == style)
                if style != "CADER":
                    continue
                rows = [
                    dict(type="TEXT", value="I" + value[1:], height=ht, at=[0, 1 - ht], factor=1)
                ]
                votes = [
                    dict(
                        text=value,
                        score=0.99,
                        angle=0,
                        confirmed=True,
                        quad=[[0, 0], [w - 1, 0], [w - 1, ht - 1], [0, ht - 1]],
                    )
                ]
                log = repair_rows(glyph, rows, [[0, 0, w, ht]], votes)
                t["fixed"] += int(bool(log) and rows[0]["value"] == value)
                rows[0].update(value=value, height=ht, factor=1)
                votes[0]["text"] = "I" + value[1:]
                if rows[0].get("style"):
                    del rows[0]["style"]
                t["wrong"] += len(repair_rows(glyph, rows, [[0, 0, w, ht]], votes))

    return t


if __name__ == "__main__":
    print(json.dumps(probe()))
