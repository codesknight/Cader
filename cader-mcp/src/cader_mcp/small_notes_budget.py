"""Offline note triage. Every observation keeps its own grayscale reading.

Only selected observations receive a complete set of extra views. Missing evidence
in a selected group never becomes a successful grayscale-only review.
"""

from . import small_notes_adapt as adapt
from . import small_notes_capture as full
from . import small_notes_review as notes

MAX_READS = 1440
_SCHEMA = "cader.notes-budget.v1"


def _check(ok):
    if not ok:
        raise ValueError("invalid or incomplete budgeted note review")


def _eligible(row):
    return row["kind"] == "paragraph" and len(adapt._compact(row["grayscale"][0])) >= 10


def _weak(row):
    ends = row["ends"]
    return (
        row["kind"] == "callout"
        and 3 <= len(adapt._HAN.findall(row["grayscale"][0])) <= 10
        and ends is not None
        and min(ends) < 0.65 <= max(ends)
    )


def _schedule(screen, limit, *, reserve_width=True):
    """Reserve complete groups before inference. Never break a paragraph neighbourhood."""
    free = limit - len(screen)
    _check(free >= 0)
    chosen = []
    secondary = 0
    groups = 0
    # Grayscale was already read. Remaining input is binary plus eight transforms.
    per_row = len(notes.VIEWS)
    # At most one actual width reference per six-image sub-batch in each
    # 32-image block. They cost real slots even though their text is discarded.
    if reserve_width:
        free -= per_row * min(len(screen) - 1, 6 * ((len(screen) + 31) // 32))
    long = [i for i, row in enumerate(screen) if _eligible(row)]
    if len(long) <= 64:
        lines = [row["grayscale"][0] for row in screen]
        linked = len(adapt._partners(screen, lines))
        # Each scale supplies at most four clips. When the 10-height scale
        # fits (>12 heights), the 5-height scale spans at most three per point.
        reserve = linked * (len(adapt.FUSION_VIEWS) + 1 + 7)
        total = per_row * len(long) + reserve
        if total <= free and reserve <= adapt.MAX_READS:
            chosen.extend(long)
            free -= total
            secondary = reserve
            groups = linked

    # Confidence and physical geometry determine priority, never detector order.
    priority = []
    for i, row in enumerate(screen):
        if _eligible(row):
            continue
        text, score = row["grayscale"]
        if _weak(row):
            risk = (0, min(row["ends"]))
        elif not notes._balanced(text):
            risk = (1, score)
        elif notes._NUMBER.match(text) or notes._MARKS.search(text) or " " in text.strip():
            risk = (2, score)
        else:
            continue
        priority.append((risk, tuple(row["box"]), i))
    for _, _, i in sorted(priority):
        extra = 1 + len(adapt.EDGE_VIEWS) if _weak(screen[i]) else 0
        if extra and (secondary + extra > adapt.MAX_READS or groups >= 64):
            continue
        if free < per_row + extra:
            continue
        chosen.append(i)
        free -= per_row + extra
        secondary += extra
        groups += bool(extra)
    return sorted(chosen)


def _batches(patches, rows, selected, name):
    """Reconstruct the full reader's normalization widths without reading every image."""
    import numpy as np

    keys = []
    bank = {}
    for patch, row in zip(patches, rows, strict=True):
        image = full._view(patch, name, row)
        key = image.shape, image.tobytes()
        keys.append(key)
        bank.setdefault(key, image)
    wanted = {}
    for index in selected:
        wanted.setdefault(keys[index], []).append(index)

    def ratio(key):
        h, w = key[0]
        return w / h

    ordered = sorted(bank, key=ratio)
    for i in range(0, len(ordered), 32):
        block = ordered[i : i + 32]
        indices = np.argsort([ratio(k) for k in block])
        for j in range(0, len(indices), 6):
            batch = [block[k] for k in indices[j : j + 6]]
            active = [k for k in batch if k in wanted]
            if not active:
                continue
            if ratio(batch[-1]) > max(320 / 48, ratio(active[-1])):
                active.append(batch[-1])
            yield [(bank[k], wanted.get(k, [])) for k in active]


def _references(patches, rows, selected):
    return sum(
        not ids
        for name in ("binary", *notes.VIEWS[1:])
        for batch in _batches(patches, rows, selected, name)
        for _, ids in batch
    )


def _plan(screen, limit, patches):
    """Use actual pixel geometry if a worst-case reserve would defer extra groups."""
    safe = _schedule(screen, limit)
    larger = _schedule(screen, limit, reserve_width=False)
    if len(larger) <= len(safe):
        return safe
    base = len(screen) + len(larger) * len(notes.VIEWS)
    base += _references(patches, screen, larger)
    base += sum(_weak(screen[i]) for i in larger) * len(adapt.EDGE_VIEWS)
    lines = [screen[i]["grayscale"][0] for i in larger]
    links = adapt._partners([screen[i] for i in larger], lines)
    for i, j in links.items():
        if i < j:
            a, b = patches[larger[i]], patches[larger[j]]
            if full._registration(a, b) is not None and full._registration(b, a) is not None:
                # Gray CTC positions were read already. Only reserve new OCR.
                base += 2 * (len(adapt.FUSION_VIEWS) + 7)
    return larger if base <= limit else safe


class _ReuseGray:
    """Serve the first aligned batch from the actual same-pixel screening pass."""

    def __init__(self, reader, views, reads, remaining, patches, rows, selected):
        self.reader = reader
        self.views = views
        self.reads = reads
        self.remaining = remaining
        self.reused = False
        self.inputs = patches, rows, selected
        self.names = iter(("binary", *notes.VIEWS))
        self.references = 0

    def _read(self, images, align):
        _check(len(images) <= self.remaining)
        self.remaining -= len(images)
        return self.reader.read(images, align=align)

    def read(self, images, *, align=False):
        name = next(self.names, None)
        if name is None:
            return self._read(images, align)
        if name == "gray":
            _check(align and not self.reused)
            _check(len(images) == len(self.views))
            for actual, old in zip(images, self.views, strict=True):
                _check(actual.shape == old.shape and actual.tobytes() == old.tobytes())
            self.reused = True
            return self.reads
        _check(not align)
        output = {}
        for batch in _batches(*self.inputs, name):
            answers = self._read([image for image, _ in batch], False)
            for (image, ids), answer in zip(batch, answers, strict=True):
                self.references += int(not ids)
                # Charge repeated selected pixels per observation, like full._cost.
                self.remaining -= max(0, len(ids) - 1)
                _check(self.remaining >= 0)
                for i in ids:
                    output[i] = (image, answer)
        result = []
        for i, view in zip(self.inputs[2], images, strict=True):
            image, answer = output[i]
            _check(view.shape == image.shape and view.tobytes() == image.tobytes())
            result.append(answer)
        return result


def _screen(row, answer):
    reading, marks = answer
    word, _ = adapt._reading(reading)
    ends = None
    if marks and "".join(m[1] for m in marks) == word:
        ends = [marks[0][2], marks[-1][2]]
        _check(all(adapt._number(t, 0, 1) for t in ends))
    return dict(row, grayscale=reading, ends=ends)


def _header(gray, key):
    return dict(source_sha256=key, pixels_sha256=key, size=list(gray.shape[::-1]), review_only=True)


def capture(raw, *, expected_sha256, limit=MAX_READS):
    """Capture an opt-in research record. Seal adapt.digest(record) separately."""
    _check(type(limit) is int and 0 < limit <= MAX_READS)
    gray, rows = full._page(raw, expected_sha256)
    _check(len(rows) <= limit)
    patches = full._crops(gray, rows)
    reader = full._Reader()
    views = [full._view(p, "gray", z) for p, z in zip(patches, rows, strict=True)]
    answers = reader.read(views, align=True)
    screen = [_screen(row, answer) for row, answer in zip(rows, answers, strict=True)]
    selected = _plan(screen, limit, patches)
    focused = None
    header = _header(gray, expected_sha256)
    attempts = len(rows)
    references = 0
    if selected:
        charged = _ReuseGray(
            reader,
            [views[i] for i in selected],
            [answers[i] for i in selected],
            limit - len(rows),
            patches,
            rows,
            selected,
        )
        packet = dict(header, oblique_rows=[rows[i].copy() for i in selected])
        focused = full._capture(
            charged, packet, [patches[i] for i in selected], limit - len(rows) + len(selected)
        )
        references = charged.references
        attempts += focused["attempts"] - len(selected) + references
        _check(charged.reused and attempts == limit - charged.remaining)
    return dict(
        header,
        schema=_SCHEMA,
        delivery=False,
        model_sha256=full.MODEL_SHA256,
        screen=screen,
        selected=selected,
        focused=focused,
        references=references,
        attempts=attempts,
        limit=limit,
    )


def _focus(bundle, header, screen, selected, patches, limit):
    _check(
        set(bundle)
        == {
            "schema",
            "model_sha256",
            "packet",
            "evidence",
            "cache",
            "cache_sha256",
            "attempts",
            "limit",
            "delivery",
            "review_only",
        }
    )
    _check(bundle["schema"] == full._SCHEMA and bundle["model_sha256"] == full.MODEL_SHA256)
    _check(bundle["delivery"] is False and bundle["review_only"] is True)
    allowance = limit - len(screen) + len(selected)
    _check(type(bundle["limit"]) is int and bundle["limit"] == allowance)
    cost = full._cost(bundle["cache"], len(selected), allowance)
    _check(type(bundle["attempts"]) is int and bundle["attempts"] == cost)
    packet = bundle["packet"]
    _check(packet == dict(header, oblique_rows=packet["oblique_rows"]))
    evidence = bundle["evidence"]
    for i, row, e in zip(selected, packet["oblique_rows"], evidence, strict=True):
        _check(set(e) == {"window", "profile", "views"})
        _check(dict(row, ends=screen[i]["ends"]) == dict(screen[i], binary=row["binary"]))
        _check(notes.ink_profile(patches[i][5:-5, 5:-5]) == e["profile"])
    for group in bundle["cache"]["groups"]:
        if "ends" in group:
            i = selected[group["index"]]
            _check(_weak(screen[i]) and group["ends"][1:] == screen[i]["ends"])
    review = adapt.review(packet, evidence, bundle["cache"], expected_sha256=bundle["cache_sha256"])
    return review, cost - len(selected)


def _replay(raw, record, expected, capture_sha256):
    _check(adapt.digest(record) == capture_sha256)
    _check(record["schema"] == _SCHEMA and record["model_sha256"] == full.MODEL_SHA256)
    _check(record["review_only"] is True and record["delivery"] is False)
    limit = record["limit"]
    _check(type(limit) is int and 0 < limit <= MAX_READS)
    gray, rows = full._page(raw, expected)
    header = _header(gray, expected)
    _check(
        set(record)
        == {
            *header,
            "schema",
            "model_sha256",
            "delivery",
            "limit",
            "attempts",
            "screen",
            "selected",
            "focused",
            "references",
        }
    )
    _check(all(record[k] == v for k, v in header.items()))
    screen = record["screen"]
    for row, s in zip(rows, screen, strict=True):
        adapt._reading(s["grayscale"])
        ends = s["ends"]
        _check(ends is None or (len(ends) == 2 and all(adapt._number(t, 0, 1) for t in ends)))
        _check(s == dict(row, grayscale=s["grayscale"], ends=ends))
    patches = full._crops(gray, rows)
    selected = _plan(screen, limit, patches)
    _check(selected == record["selected"] and all(type(i) is int for i in record["selected"]))
    attempts = len(screen)
    reviewed = {}
    cached = 0
    references = 0
    if selected:
        references = _references(patches, rows, selected)
        review, extra = _focus(record["focused"], header, screen, selected, patches, limit)
        attempts += extra + references
        cached = review["cached_reads"]
        for i, s in zip(selected, review["suggestions"], strict=True):
            peer = s["partner"]
            reviewed[i] = dict(
                s, index=i, partner=selected[peer] if peer is not None else None, reviewed=True
            )
    else:
        _check(record["focused"] is None)
    _check(type(record["references"]) is int and record["references"] == references)
    _check(type(record["attempts"]) is int and record["attempts"] == attempts <= limit)
    suggestions = []
    for i, row in enumerate(screen):
        if i in reviewed:
            suggestions.append(reviewed[i])
        else:
            word = row["grayscale"][0]
            suggestions.append(
                dict(
                    index=i,
                    window=notes.window_key(header, row),
                    original=word,
                    baseline=word,
                    conservative=word,
                    open_candidate=word,
                    partner=None,
                    reviewed=False,
                    original_support=None,
                    local_identifier_support=None,
                    blocked=True,
                    blocked_identifier=False,
                    review_only=True,
                )
            )
    return dict(
        header,
        suggestions=suggestions,
        suggestions_sha256=adapt.digest(suggestions),
        capture_sha256=capture_sha256,
        reviewed=len(selected),
        deferred=len(rows) - len(selected),
        attempts=0,
        capture_attempts=attempts,
        cached_reads=cached,
        delivery=False,
    )


def replay(raw, record, *, expected_sha256, capture_sha256):
    """Reproduce the selection and review from a trusted image and record manifest."""
    try:
        return _replay(raw, record, expected_sha256, capture_sha256)
    except (TypeError, KeyError, IndexError, OverflowError, AttributeError) as exc:
        raise ValueError("incomplete budgeted note capture") from exc
