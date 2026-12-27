"""Compare single cable captions and reciprocal schedule entries without joining them."""

import re
from collections import Counter, defaultdict

from terminal_repeated import NUMBER, _caption, _descriptions, _short
from terminal_strip import norm

FIELDS = ("start", "end")


def _numbers(code, ends):
    """Compare only a leading three-digit group on the corresponding side."""
    tokens = code.split("-")
    if len(tokens) != 2 or not all(tokens):
        return []
    comparisons = []
    for field, token, name in zip(FIELDS, tokens, ends, strict=True):
        if _short(name) == name:
            continue
        digits = NUMBER.search(name)[0][1:-1]
        match = re.fullmatch(r"([0-9]{3})(?:[A-Z]+[0-9]*)?", token)
        comparisons.append(
            dict(field=field, agrees=match[1] == digits if match else None)
        )
    return comparisons


def _reverse(code, inventory):
    """Look for a single swap of two nonempty code parts, allowing one inner dash."""
    parts = code.split("-")
    if len(parts) not in (2, 3) or not all(parts):
        return None
    options = []
    for split in range(1, len(parts)):
        other = "-".join(parts[split:] + parts[:split])
        if other != code and inventory[other]:
            options.append(other)
    if len(options) == 1 and inventory[options[0]] == 1:
        return options[0]
    return None


def _pairs(checked, captions, inventory):
    pairs = []
    for code in sorted(captions):
        other = _reverse(code, inventory)
        if (
            not other
            or code >= other
            or other not in captions
            or _reverse(other, inventory) != code
        ):
            continue
        a, b = checked[code], checked[other]
        if a["ends"] != b["ends"][::-1]:
            continue
        a_label, b_label = captions[code], captions[other]
        if a_label[3] == b_label[3]:
            continue
        pairs.append(
            dict(
                codes=[code, other],
                descriptions=[a_label[3], b_label[3]],
                same_prefix=a_label[2][:2] == b_label[2][:2],
                same_body=a_label[2][2:] == b_label[2][2:],
                counts=[len(a["terminals"]), len(b["terminals"])],
            )
        )
    return pairs


def review_endpoints(rows, cables, words, owners):
    """Use the existing graph's unique tags and retain unknowns in its denominator."""
    tags = defaultdict(list)
    for word in words:
        tags[word[2]].append(word)
    descriptions = _descriptions(rows, tags, words, owners, copies=1)
    inventory = Counter(norm(c) for r in rows for c in r["fields"]["code"])
    register = {norm(r["values"]["code"]): r for r in rows if not r["issues"]}
    counts = Counter(c["evidence"]["code"] for c in cables)
    checked = {}
    captions = {}
    entries = []
    for i, cable in enumerate(cables):
        e = cable["evidence"]
        code = e["code"]
        entry = dict(
            cable=i,
            code=code,
            state="unverified",
            numbers=[],
            connection_state="unknown",
        )
        entries.append(entry)
        row = register.get(code)
        if (
            not row
            or counts[code] != 1
            or inventory[code] != 1
            or len(tags[code]) != 1
            or row["handles"] != e["schedule"]
            or [norm(row["values"][k]) for k in FIELDS] != cable["ends"]
        ):
            continue
        tag = tags[code][0]
        label = _caption(tag, words, owners)
        if (
            not label
            or [tag[3], label[3]] != e["wiring"]
            or not re.fullmatch(r"[\u4e00-\u9fff]{2}.{3,}", label[2])
        ):
            continue
        checked[code] = cable
        captions[code] = label
        entry.update(
            state="unresolved",
            numbers=_numbers(code, cable["ends"]),
            sheet=owners[tag[3]],
            caption=label[3],
        )
        desc = descriptions.get(code)
        if not desc or desc["labels"] != [label[3]]:
            continue
        field = desc["field"]
        # An abbreviated caption alone cannot corroborate a missing identifier.
        numbers = {v["field"]: v["agrees"] for v in entry["numbers"]}
        state = "exact"
        if False in numbers.values():
            state = "number_conflict"
        elif desc["omitted_number"]:
            state = "omitted_number" if numbers.get(field) else "number_unchecked"
        entry.update(
            state=state,
            text_field=field,
            text_cell=row["handles"][field][0],
            witnesses=desc["witnesses"],
        )
    return dict(
        entries=entries,
        reciprocal=_pairs(checked, captions, inventory),
        write_authorized=False,
        signoff_verified=False,
    )
