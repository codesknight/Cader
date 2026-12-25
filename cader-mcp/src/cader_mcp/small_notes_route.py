"""Explicit, local, read-only routing of an already authorized small_review packet.

review() never launches recognition. collect() is an optional separate call for open
slots authorized by the caller. Neither entry point dispatches tools or writes files.
"""

import hashlib
from statistics import median

from . import small_notes_adapt as adapt
from . import small_notes_budget as budget
from . import small_notes_capture as full
from . import small_notes_review as notes
from . import small_review

MAX_EXTRA = 64
_SCHEMA = "cader.notes-route.v1"


def _require(condition):
    if not condition:
        raise ValueError("unbound or incomplete local notes review")


def _inputs(raw, packet, source, signature):
    _require(isinstance(raw, bytes) and 0 < len(raw) <= 64_000_000)
    _require(hashlib.sha256(raw).hexdigest() == source)
    _require(adapt.digest(packet) == signature)
    _require(
        packet["schema"] == "cader.small-text.v1"
        and packet["source_sha256"] == packet["pixels_sha256"] == source
        and packet["model_sha256"] == small_review.PINNED
        and packet["review_only"] is True
        and packet.get("delivery", False) is False
        and packet["page_origin"] == "top-left"
        and packet["boxes"] == "pixel, xyxy, half open"
    )
    checked = small_review.supplements(packet, budget.MAX_READS)
    _require(
        all(type(z["rotation"]) is int and z["rotation"] in (0, 90, 270) for z in packet["rows"])
    )
    # Legacy packets recorded kept rows but not failed attempts. No spare slots
    # can be inferred from those counts.
    used = packet.get("review_attempts")
    oblique = checked["oblique_rows"]
    rows = [z for z in oblique if z["kind"] in ("paragraph", "callout")]
    _require(
        rows == oblique[: len(rows)]
        and all(z["kind"] == "steep_local" for z in oblique[len(rows) :])
    )
    if used is not None:
        _require({"spaced_rows", "steep", "tall_rows", "oblique_rows"} <= packet.keys())
        steep = packet["steep"]["attempts"]
        _require(type(steep) is int and steep >= len(oblique) - len(rows))
        retained = (
            len(packet["rows"])
            + len(rows)
            + sum(len(checked[k]) for k in ("tall_rows", "spaced_rows", "repeat_rows", "code_rows"))
        )
        _require(used >= retained + steep)
    if not rows:
        return used, rows, []
    gray, geometry = full._page(raw, source)
    _require(packet["size"] == list(gray.shape[::-1]))
    for row, box in zip(rows, geometry, strict=True):
        adapt._reading(row["binary"])
        adapt._reading(row["grayscale"])
        _require(row == dict(box, binary=row["binary"], grayscale=row["grayscale"]))
    return used, rows, full._crops(gray, rows)


def _requests(rows, patches, remaining):
    """Use only complete real batches. Charge even the discarded width references."""
    if remaining <= 0:
        return
    targets = {name: [] for name in ("thin", "wide", "scale4", "sharp")}
    for i, row in enumerate(rows):
        word, q = row["grayscale"]
        other = row["binary"][0]
        if not notes._balanced(word):
            targets["thin"].append(i)
        if " " in word.strip() or notes._NUMBER.match(word):
            targets["wide"].append(i)
        if word and word != other:
            targets["scale4"].append(i)
        if word and (q < 0.9 or not notes._balanced(word)):
            targets["sharp"].append(i)
    for name, selected in targets.items():
        if not selected:
            continue
        for batch in budget._batches(patches, rows, selected, name):
            # Repeated windows count as separate observations even if byte-identical.
            cost = sum(max(1, len(ids)) for _, ids in batch)
            if cost > remaining:
                continue
            yield name, batch, cost
            remaining -= cost
            if not remaining:
                return


def _available(used, authorized):
    _require(type(authorized) is int and 0 <= authorized <= budget.MAX_READS)
    return 0 if used is None else min(MAX_EXTRA, authorized, budget.MAX_READS - used)


def collect(raw, packet, *, expected_sha256, packet_sha256, authorized):
    """Optional OCR, only for a live packet whose caller reserved the remaining slots.

    Persist the digest independently and charge these attempts exactly once.
    Never call again on replay or if an earlier call may already have run.
    """
    try:
        used, rows, patches = _inputs(raw, packet, expected_sha256, packet_sha256)
    except (KeyError, IndexError, TypeError, AttributeError, OverflowError) as exc:
        raise ValueError("invalid notes parent") from exc
    available = _available(used, authorized)
    reader = None
    groups = []
    attempts = 0
    for name, batch, cost in _requests(rows, patches, available):
        if reader is None:
            reader = full._Reader()
        answers = reader.read([im for im, _ in batch])
        observations = []
        for (_, ids), (reading, _) in zip(batch, answers, strict=True):
            adapt._reading(reading)
            observations.extend([[i, reading] for i in ids])
        groups.append(dict(view=name, cost=cost, observations=observations))
        attempts += cost
    return dict(
        schema=_SCHEMA,
        packet_sha256=packet_sha256,
        source_sha256=expected_sha256,
        model_sha256=full.MODEL_SHA256,
        authorized=authorized,
        groups=groups,
        attempts=attempts,
        review_only=True,
        delivery=False,
    )


def _observations(source, rows, patches, used, signature, extra, digest, authorized):
    _require(adapt.digest(extra) == digest)
    _require(
        set(extra)
        == {
            "schema",
            "packet_sha256",
            "source_sha256",
            "model_sha256",
            "authorized",
            "groups",
            "attempts",
            "review_only",
            "delivery",
        }
    )
    _require(
        extra["schema"] == _SCHEMA
        and extra["model_sha256"] == full.MODEL_SHA256
        and extra["packet_sha256"] == signature
        and extra["source_sha256"] == source
        and extra["review_only"] is True
        and extra["delivery"] is False
        and type(extra["authorized"]) is int
        and extra["authorized"] == authorized
    )
    expected = _requests(rows, patches, _available(used, authorized))
    readings = [{} for _ in rows]
    spent = 0
    for (name, batch, cost), g in zip(expected, extra["groups"], strict=True):
        _require(set(g) == {"view", "cost", "observations"} and g["view"] == name)
        _require(type(g["cost"]) is int and g["cost"] == cost)
        cursor = 0
        for _, ids in batch:
            for i in ids:
                index, reading = g["observations"][cursor]
                _require(type(index) is int and index == i)
                adapt._reading(reading)
                if i != ids[0]:
                    _require(reading == readings[ids[0]][name])
                readings[i][name] = reading
                cursor += 1
        _require(cursor == len(g["observations"]))
        spent += cost
    _require(type(extra["attempts"]) is int and spent == extra["attempts"])
    return readings, spent


def _same_content(a, b):
    return notes._letters(a) == notes._letters(b) and notes._protected(a) == notes._protected(b)


def _layout(row, profile, pitch, extra):
    """Compete only over real readings. Changes to Han or identifiers are held."""
    text, score = row["grayscale"]
    views = {"gray": row["grayscale"], "binary": row["binary"], **extra}
    choice = max(views, key=lambda k: views[k][1])
    best, quality = views[choice]
    same = _same_content(text, best)
    selected = best if best and same and quality >= max(0.92, score + 0.02) else text
    proposal = notes._brackets(selected, views)
    if row["kind"] == "paragraph":
        proposal = notes._spacing(proposal, profile, pitch)
    if not _same_content(text, proposal):
        proposal = text
    return proposal


def _frozen(raw, source, rows, record, signature):
    """Replay supplied trusted prior work, never generate or search for a cache."""
    prior = budget.replay(raw, record, expected_sha256=source, capture_sha256=signature)
    for row, screen in zip(rows, record["screen"], strict=True):
        _require(dict(row, ends=screen["ends"]) == dict(screen, binary=row["binary"]))
    focus = record["focused"]
    if focus:
        for i, z in zip(record["selected"], focus["packet"]["oblique_rows"], strict=True):
            _require(z == rows[i])
    return prior


def review(
    raw,
    packet,
    *,
    expected_sha256,
    packet_sha256,
    extra=None,
    extra_sha256=None,
    authorized=0,
    prior=None,
    prior_sha256=None,
):
    """Review verified source observations without launching an OCR model.

    Callers supply independent digests and may pass either this task's strictly
    bounded extra evidence or a separately commissioned, already sealed capture.
    Neither branch can authorize a CAD write. No missing-cache fallback occurs.
    """
    try:
        used, rows, patches = _inputs(raw, packet, expected_sha256, packet_sha256)
        _require((prior is None) == (prior_sha256 is None))
        _require((extra is None) == (extra_sha256 is None))
        _require(type(authorized) is int and (extra is not None or authorized == 0))
        _require(prior is None or (extra is None and bool(rows)))
        additions = [{} for _ in rows]
        spent = 0
        frozen = None
        if prior is not None:
            frozen = _frozen(raw, expected_sha256, rows, prior, prior_sha256)
        elif extra is not None:
            additions, spent = _observations(
                expected_sha256, rows, patches, used, packet_sha256, extra, extra_sha256, authorized
            )
        profiles = [notes.ink_profile(p[5:-5, 5:-5]) for p in patches]
        widths = [
            profile["width"] / notes._width(row["grayscale"][0])
            for profile, row in zip(profiles, rows, strict=True)
            if row["kind"] == "paragraph"
            and len(row["grayscale"][0]) > 20
            and row["grayscale"][1] > 0.95
        ]
        pitch = median(widths) if len(widths) >= 3 else None
        suggestions = []
        for i, (row, profile, added) in enumerate(zip(rows, profiles, additions, strict=True)):
            original = row["grayscale"][0]
            proposal = _layout(row, profile, pitch, added)
            reused = frozen is not None and frozen["suggestions"][i]["reviewed"]
            if reused:
                proposal = frozen["suggestions"][i]["conservative"]
            _require(notes._protected(original) == notes._protected(proposal))
            alternatives = [row["binary"][0], *(value[0] for value in added.values())]
            suggestions.append(
                dict(
                    index=i,
                    window=notes.window_key(packet, row),
                    original=original,
                    conservative=proposal,
                    views=list(added),
                    content_disagreement=any(
                        word and not _same_content(original, word) for word in alternatives
                    ),
                    identifier_disagreement=any(
                        word and notes._protected(original) != notes._protected(word)
                        for word in alternatives
                    ),
                    prior_reused=reused,
                    review_only=True,
                )
            )
        return dict(
            source_sha256=expected_sha256,
            packet_sha256=packet_sha256,
            prior_sha256=prior_sha256,
            extra_sha256=extra_sha256,
            prior_attempts=frozen["capture_attempts"] if frozen else 0,
            suggestions=suggestions,
            suggestions_sha256=adapt.digest(suggestions),
            skipped_steep=len(packet.get("oblique_rows", [])) - len(rows),
            review_only=True,
            delivery=False,
            attempts=0,
            additional_attempts=spent,
            parent_attempts=used,
            total_attempts=None if used is None else used + spent,
        )
    except (KeyError, IndexError, TypeError, AttributeError, OverflowError) as exc:
        raise ValueError("invalid bound notes route") from exc
