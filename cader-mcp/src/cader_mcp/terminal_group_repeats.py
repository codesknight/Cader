"""Compare repeated literal TEXT across groups without exporting or assigning it."""

from collections import defaultdict

from .terminal_device_source import _snapshot
from .terminal_group_text import _anchor, _unmarked, _verify_display
from .terminal_group_text_context import _lead

_MAX_COMPARISONS = 1_000_000


def _observe(doc, entries, members, source_path, expected):
    seeds = defaultdict(list)
    nearby = set()
    stops = []
    for item in entries:
        step = item.get("continuation", {})
        end = step.get("far_end", {})
        if hit := end.get("lead_text"):
            if hit["literal_occurrences"] > 1:
                value = doc.entitydb[hit["text"]].dxf.text
                seeds[value].append((item["group"], hit))
        if prior := end.get("nearby_text"):
            nearby.add(prior["text"])
            if step["turn"] == "straight" and end["kind"] == "no_line":
                stops.append((item, prior))
    if not seeds:
        return []
    model = doc.modelspace()
    texts = list(model.query("TEXT"))
    lines = {e.dxf.handle: (e.dxf.start, e.dxf.end) for e in model.query("LINE")}
    if len(stops) * (len(texts) + len(lines)) > _MAX_COMPARISONS:
        return []
    anchors = [(t, _anchor(t)) for t in texts]
    occurrences = defaultdict(list)
    for text in texts:
        if text.dxf.text in seeds:
            occurrences[text.dxf.text].append(text)

    # The original end observation remains unchanged. Test the first lead
    # independently, keeping every competitor and the one-height limit.
    candidates = defaultdict(list)
    for item, prior in stops:
        result = _lead(doc, item, lines, anchors, members, separate_end_text=prior["text"])
        if result:
            h, direction = result
            candidates[h].append((item, direction))

    rows = []
    selected = {}
    for value, known in seeds.items():
        family = occurrences[value]
        if any(hit["literal_occurrences"] != len(family) for _, hit in known):
            continue
        # A partial list could conceal a different use of the same literal.
        if any(t.dxf.handle in nearby or not _unmarked(doc, t, members) for t in family):
            continue
        groups = {group for group, _ in known}
        existing = [hit["text"] for _, hit in known]
        used = set(existing)
        additional = []
        unmatched = []
        for text in family:
            d = text.dxf
            if d.handle in used:
                continue
            possible = candidates.get(d.handle, ())
            if len(possible) != 1:
                unmatched.append(d.handle)
                continue
            item, direction = possible[0]
            groups.add(item["group"])
            additional.append(
                dict(
                    point=item["point"],
                    text=d.handle,
                    anchor="align" if d.halign or d.valign else "insert",
                    line_direction=direction,
                    rotation=int(d.rotation),
                )
            )
        if len(groups) < 2:
            continue
        selected.update((t.dxf.handle, t) for t in family)
        rows.append(
            dict(
                scope="group_text_repeat",
                anchors=existing,
                additional=additional,
                unmatched=unmatched,
                wire_number_verified=False,
                electrical_verified=False,
                write_authorized=False,
            )
        )
    if selected:
        _verify_display(doc, _snapshot(doc, source_path, expected), selected)
    return rows


def group_text_repeats(doc, entries, members, source_path, expected):
    """Require complete, source-bound families spanning distinct GROUP records."""
    try:
        return _observe(doc, entries, members, source_path, expected)
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError):
        return []
