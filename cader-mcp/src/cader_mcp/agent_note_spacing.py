"""Store private, indexed spacing and geometry hints from an existing Agent review.

No new OCR requests, cache reads, text strings or writable candidates. The
TypeScript boundary recomputes the association with each observed window.
"""

import hashlib
import json
import re

from . import small_notes_adapt as adapt
from . import small_notes_code as code
from . import small_notes_dash as dash
from . import small_notes_geometry as geometry
from . import small_notes_han as han
from . import small_notes_leader as leader
from . import small_notes_review as notes
from . import small_notes_route as route
from . import small_notes_triplet as triplet

_MARKER = re.compile(r"^([0-9]+[.．、])( *)(\S.*)$")


def _spaces(row, before, after):
    """Only suggest changing ASCII space count after an explicit list marker."""
    if row["kind"] != "paragraph" or before == after or len(before) < 16:
        return None
    a = _MARKER.fullmatch(before)
    b = _MARKER.fullmatch(after)
    if (
        a
        and b
        and a[1] == b[1]
        and a[3] == b[3]
        and not a[3][0].isdigit()
        and len(b[2]) <= 12
        and notes._protected(before) == notes._protected(after)
    ):
        return len(b[2])
    return None


def _supported(rows):
    # Some valid review packets exceed the geometric limits of the notes
    # experiment. Leave those observations as they are.
    volume = 0
    for row in rows:
        x, y, a, b = row["interval"]
        if not 8 <= b - y <= 128 or not 2 <= a - x <= 1024:
            return False
        if any(not adapt._text(row[key][0]) for key in ("grayscale", "binary")):
            return False
        volume += (a - x + 10) * (b - y + 10)
    return volume <= 2_000_000


def _geometry(raw, packet, source, signature, rows, suggestions, *, with_codes=False):
    """Retain only reasons and offsets. Never persist alternative text."""
    allowed = dash.pairs(rows)
    glyphs = han.candidates(rows)
    if (
        not glyphs
        and not allowed
        and not any(row["kind"] == "callout" or "<" in row["grayscale"][0] for row in rows)
        and not (with_codes and code.candidates(rows, {}))
    ):
        return ({}, {}, {}) if with_codes else ({}, {})
    report = geometry.review(
        raw,
        packet,
        expected_sha256=source,
        packet_sha256=signature,
        with_triplets=True,
        with_dash=True,
        with_han=True,
        with_codes=with_codes,
    )
    entries = report["alternatives"]
    if (
        report["schema"] != "cader.notes-geometry.v1"
        or report["source_sha256"] != source
        or report["packet_sha256"] != signature
        or report["review_only"] is not True
        or report["delivery"] is not False
        or type(report["attempts"]) is not int
        or report["attempts"] != 0
        or report["total_attempts"] != packet["review_attempts"]
        or report["checked"] != len(rows)
        or report["alternatives_sha256"] != adapt.digest(entries)
        or report["triplets_sha256"] != adapt.digest(report["triplets"])
        or (with_codes and report["offsets_sha256"] != adapt.digest(report["identifier_offsets"]))
        or signature != adapt.digest(packet)
    ):
        raise ValueError("unverified note geometry")
    result = {}
    partners = {}
    last = -1
    for entry in entries:
        i = entry["index"]
        if type(i) is not int or not last < i < len(rows):
            raise ValueError("unordered note geometry")
        last = i
        row = rows[i]
        text, binary = row["grayscale"][0], row["binary"][0]
        candidate = entry["alternative"]
        reason = entry["reason"]
        evidence = entry["evidence"]
        at = evidence["at"]
        if (
            type(at) is not int
            or not 0 <= at < len(text)
            or entry["review_only"] is not True
            or entry["window"] != notes.window_key(packet, row)
            or entry["original"] != text
            or entry["binary"] != binary
            or entry["content_changed"] is not (notes._letters(candidate) != notes._letters(text))
            or entry["identifier_disagreement"]
            is not (notes._protected(binary) != notes._protected(text))
            or not adapt._text(candidate)
            or notes._protected(text) != notes._protected(candidate)
        ):
            raise ValueError("unbound note geometry")
        if reason == "double_chevron":
            reference = text.find("<<")
            if (
                row["kind"] != "paragraph"
                or reference < 0
                or text[at] != "<"
                or at in (reference, reference + 1)
                or text.count("<") != 3
                or text.count(">") != 4
                or candidate != text[:at] + "<" + text[at:]
                or not notes._balanced(candidate)
            ):
                raise ValueError("invalid double chevron")
        elif reason == "han_glyph":
            reference = evidence["reference"]
            if (
                type(reference) is not int
                or set(evidence) != {"at", "reference"}
                or glyphs.get(i) != (reference, at)
                or candidate != rows[reference]["grayscale"][0]
                or entry["identifier_disagreement"]
                or not entry["content_changed"]
                or suggestions[i]["content_disagreement"] is not True
            ):
                raise ValueError("invalid Han glyph comparison")
            # No hint may reuse a changed source or suppress an existing warning.
            if any(
                suggestions[j]["conservative"] != rows[j]["grayscale"][0]
                or suggestions[j]["identifier_disagreement"]
                for j in (i, reference)
            ):
                continue
        elif reason == "dash_dot":
            reference = evidence["reference"]
            if (
                type(reference) is not int
                or set(evidence) != {"at", "reference"}
                or (min(i, reference), max(i, reference)) not in allowed
                or at != len(text) - 1
                or candidate != text[:-1]
            ):
                raise ValueError("invalid dash-dot comparison")
            partners[i] = reference
        elif reason == "left_bar":
            reference = evidence["peers"][0]
            if (
                row["kind"] != "callout"
                or at != 0
                or candidate != text[1:]
                or not geometry._HAN_LABEL.fullmatch(text)
                or text[0] in geometry._NUMERAL
                or type(reference) is not int
                or not 0 <= reference < len(rows)
                or rows[reference]["kind"] != "callout"
                or rows[reference]["grayscale"][0] != candidate
                or rows[reference]["grayscale"][1] < 0.95
                or not adapt._disjoint(row, rows[reference])
            ):
                raise ValueError("invalid edge bar")
        else:
            raise ValueError("unknown note geometry")
        # Never stack a content change on an existing spacing or punctuation proposal.
        if suggestions[i]["conservative"] == text:
            result[i] = dict(reason=reason, at=at, reference=reference)
    for i, j in partners.items():
        if partners.get(j) != i:
            raise ValueError("incomplete dash-dot comparison")
        if j not in result:
            # A prior suggestion on either line takes precedence over both flags.
            result.pop(i, None)
    edges = {
        item["index"]: item["evidence"]["peers"][0]
        for item in entries
        if item["reason"] == "left_bar"
    }
    eligible = triplet.candidates(rows, edges)
    agreed = {}
    seen = set()
    for group in report["triplets"]:
        if (
            group not in eligible
            or any(type(v) is not int for v in group.values())
            or group["index"] in seen
        ):
            raise ValueError("unbound note triplet")
        i, literal, bar = group["index"], group["literal"], group["bar"]
        seen.add(i)
        if bar in result and all(
            suggestions[j]["conservative"] == rows[j]["grayscale"][0]
            and not suggestions[j]["identifier_disagreement"]
            for j in (i, literal, bar)
        ):
            agreed[i] = dict(at=group["at"], literal=literal, bar=bar)
    if not with_codes:
        return result, agreed
    offsets = report["identifier_offsets"]
    # Keep both raw offsets even when earlier punctuation checks move the
    # corresponding glyph. A prior layout proposal takes precedence.
    raw_offers = {
        item["index"]: dict(reason=item["reason"], at=item["evidence"]["at"]) for item in entries
    }
    positions = {}
    if offsets != []:
        if (
            not offsets
            or offsets != code.candidates(rows, raw_offers)
            or any(type(n) is not int for hint in offsets for n in hint.values())
        ):
            raise ValueError("unbound identifier positions")
        if (
            offsets == code.candidates(rows, result)
            and all(
                suggestions[h["index"]]["conservative"] == rows[h["index"]]["grayscale"][0]
                and h["index"] not in agreed
                for h in offsets
            )
            and all(
                suggestions[h["index"]]["identifier_disagreement"]
                or not code.disputed(rows[h["index"]], h["at"])
                for h in offsets
            )
        ):
            positions = {h["index"]: dict(at=h["at"], peer=h["peer"]) for h in offsets}
    return result, agreed, positions


# ASCII Po from unicodedata.category(chr(i)) == "Po" for i in range(128),
# plus common full-width punctuation. Kept identical to the TypeScript gate.
_LEADER_PREFIX = frozenset("!\"#%&'*,./:;?@\\，。；：、！？0123456789")


def _leader_positions(raw, packet, source, signature, rows, suggestions, busy):
    """Check the independent image report. Both witnesses must remain literal."""
    pool = leader._pool(rows)
    if not pool or any(rows[i]["grayscale"][0][0] not in _LEADER_PREFIX for i in pool):
        return {}
    report = leader.review(raw, packet, expected_sha256=source, packet_sha256=signature)
    flags = report["flags"]
    if (
        report["schema"] != "cader.notes-leader.v1"
        or report["source_sha256"] != source
        or report["packet_sha256"] != signature
        or report["delivery"] is not False
        or report["review_only"] is not True
        or type(report["attempts"]) is not int
        or report["attempts"] != 0
        or type(report["total_attempts"]) is not int
        or report["total_attempts"] != packet["review_attempts"]
        or type(report["checked"]) is not int
        or report["checked"] != len(rows)
        or type(flags) is not list
        or len(flags) > len(pool)
        or report["flags_sha256"] != adapt.digest(flags)
        or signature != adapt.digest(packet)
    ):
        raise ValueError("unverified leader comparison")
    approved = {}
    last = -1
    for record in flags:
        if (
            type(record) is not dict
            or set(record) != {"index", "at", "first", "second", "protected"}
            or any(type(record[k]) is not int for k in ("index", "at", "first", "second"))
        ):
            raise ValueError("invalid leader offset")
        i, first, second = record["index"], record["first"], record["second"]
        if (
            i <= last
            or i not in pool
            or record["at"] != 0
            or first >= second
            or first not in pool[i]
            or second not in pool[i]
            or not leader._independent(rows[first], rows[second])
        ):
            raise ValueError("unbound leader witnesses")
        last = i
        text, other = rows[i]["grayscale"][0], rows[i]["binary"][0]
        protected = text[0].isdigit()
        if (
            record["protected"] is not protected
            or any(rows[j]["grayscale"][0] != text[1:] for j in (first, second))
            or suggestions[i]["identifier_disagreement"] is not protected
            or suggestions[i]["content_disagreement"] is not (protected or text[1:] != other)
        ):
            raise ValueError("inconsistent leader readings")
        # Do not override a pre-existing hint or rely on corrected text.
        if any(
            j in busy or suggestions[j]["conservative"] != rows[j]["grayscale"][0]
            for j in (i, first, second)
        ) or any(suggestions[j]["identifier_disagreement"] for j in (first, second)):
            continue
        approved[i] = dict(at=0, first=first, second=second, protected=protected)
    return approved


def evidence(image, packet, source):
    rows = [r for r in packet.get("oblique_rows", []) if r.get("kind") in ("paragraph", "callout")]
    if (
        not rows
        or "review_attempts" not in packet
        or image.stat().st_size > 64_000_000
        or not _supported(rows)
    ):
        return None
    signature = adapt.digest(packet)
    raw = image.read_bytes()
    report = route.review(raw, packet, expected_sha256=source, packet_sha256=signature)
    attempts = packet["review_attempts"]
    if (
        report["source_sha256"] != source
        or report["packet_sha256"] != signature
        or report["delivery"] is not False
        or report["review_only"] is not True
        or report["attempts"]
        or report["additional_attempts"]
        or report["prior_attempts"]
        or report["parent_attempts"] != attempts
        or report["total_attempts"] != attempts
        or report["suggestions_sha256"] != adapt.digest(report["suggestions"])
        or signature != adapt.digest(packet)
    ):
        raise ValueError("unverified notes review")
    offers, groups, positions = _geometry(
        raw, packet, source, signature, rows, report["suggestions"], with_codes=True
    )
    leaders = _leader_positions(
        raw,
        packet,
        source,
        signature,
        rows,
        report["suggestions"],
        offers.keys() | groups.keys() | positions.keys(),
    )
    checks = []
    bound = []
    for i, (row, entry) in enumerate(zip(rows, report["suggestions"], strict=True)):
        gray = row["grayscale"][0]
        if (
            entry["index"] != i
            or entry["window"] != notes.window_key(packet, row)
            or entry["original"] != gray
            or entry["prior_reused"]
            or entry["views"]
            or entry["review_only"] is not True
        ):
            raise ValueError("unbound note suggestion")
        slots = _spaces(row, gray, entry["conservative"])
        conflict = entry["content_disagreement"]
        identifier = entry["identifier_disagreement"]
        checks.append(
            dict(
                index=i,
                spaces_after_marker=slots,
                content_disagreement=conflict,
                identifier_disagreement=identifier,
                review_only=True,
            )
        )
        # An integer/string tuple gives JS and Python the same byte encoding
        # without serializing floating-point deskew angles or model scores.
        bound.append(
            [
                i,
                row["kind"],
                row["frame"],
                row["interval"],
                row["box"],
                gray,
                row["binary"][0],
                slots,
                conflict,
                identifier,
            ]
        )
    schema = "cader.inclined-notes.v1"
    payload = [source, attempts, bound]
    if offers or positions or leaders:
        schema = "cader.inclined-notes.v2"
        payload.insert(0, schema)
        for i, link in enumerate(bound):
            offer = offers.get(i)
            if offer:
                checks[i]["geometry"] = offer
            link.append([offer["reason"], offer["at"], offer["reference"]] if offer else None)
            # Only extend affected tuples. Historical v2 digests stay byte-identical.
            if i in groups:
                hint = groups[i]
                checks[i]["triplet"] = hint
                link.append([hint["at"], hint["literal"], hint["bar"]])
            if i in positions:
                pair = positions[i]
                checks[i]["identifier_review"] = pair
                link.append(["identifier_review", pair["at"], pair["peer"]])
            if i in leaders:
                mark = leaders[i]
                checks[i]["leader_review"] = mark
                link.append(
                    ["leader_review", mark["at"], mark["first"], mark["second"], mark["protected"]]
                )
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf8")
    return dict(
        schema=schema,
        review_only=True,
        delivery=False,
        additional_attempts=0,
        checks=checks,
        bindings_sha256=hashlib.sha256(raw).hexdigest(),
    )
