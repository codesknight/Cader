"""Offline fixtures. No image library, model, CAD or reference data required."""

from copy import deepcopy

import pytest

from cader_mcp import small_notes_adapt as adapt
from cader_mcp import small_notes_review as notes

LINE = "图中编号A1表示设备位置"
PEER = "图中编号A2表示设备位置"
OTHER = "图中编号A1表示设备位直"


def sample(words=(LINE, PEER), kind="paragraph"):
    packet = dict(
        source_sha256="1" * 64,
        pixels_sha256="2" * 64,
        size=[480, 3000],
        review_only=True,
        oblique_rows=[],
    )
    evidence = []
    for i, word in enumerate(words):
        y = 25 * i
        gray = [word, 0.87]
        row = dict(
            kind=kind,
            frame=[0, 0, 480, 3000],
            interval=[0, y, 220, y + 16],
            box=[5, y, 225, y + 20],
            deskew=2,
            rotation=358,
            grayscale=gray,
            binary=gray.copy(),
            review_only=True,
        )
        packet["oblique_rows"].append(row)
        evidence.append(
            dict(
                window=notes.window_key(packet, row),
                profile=dict(height=16, width=220, onset=None, spans=[]),
                views={name: gray.copy() for name in notes.VIEWS},
            )
        )
    return packet, evidence


def fusion(evidence, text=OTHER):
    result = []
    for i, word in enumerate((text, PEER)):
        result.append(
            dict(
                index=i,
                window=evidence[i]["window"],
                partner=1 - i,
                partner_window=evidence[1 - i]["window"],
                fraction=0.83,
                quality=0.76,
                views={k: [word, 0.93] for k in adapt.FUSION_VIEWS},
            )
        )
    return result


def edge(evidence, i, word):
    return dict(
        index=i,
        window=evidence[i]["window"],
        ends=[word, 0.41, 0.96],
        views=[[pad, y, mode, [word[1:], 0.96]] for pad, y, mode in adapt.EDGE_VIEWS],
    )


def bind(packet, evidence, groups):
    return dict(
        upstream_sha256=adapt.digest([notes.review(packet, evidence), evidence]), groups=groups
    )


def replay(packet, evidence, groups):
    cache = bind(packet, evidence, groups)
    before = deepcopy((packet, evidence, cache))
    result = adapt.review(packet, evidence, cache, expected_sha256=adapt.digest(cache))
    assert (packet, evidence, cache) == before
    assert result["cache_sha256"] == adapt.digest(cache)
    assert result["upstream_sha256"] == cache["upstream_sha256"]
    assert result["suggestions_sha256"] == adapt.digest(result["suggestions"])
    assert result["attempts"] == 0 and result["review_only"] and not result["delivery"]
    assert "rows" not in result and all(z["review_only"] for z in result["suggestions"])
    return result


def test_empty_or_sparse_preserves_original_indices_without_fallback():
    p, e = sample(())
    assert replay(p, e, [])["suggestions"] == []
    p, e = sample()
    q = replay(p, e, [])
    assert q["cached_reads"] == 0
    for i, z in enumerate(q["suggestions"]):
        assert z["index"] == i and z["window"] == e[i]["window"]
        assert z["original"] == z["conservative"] == z["baseline"] == z["open_candidate"]


def test_peer_text_never_supplies_a_vote_and_fusion_alone_is_exploratory():
    p, e = sample()
    g = fusion(e, LINE)
    assert replay(p, e, g)["suggestions"][0]["open_candidate"] == LINE
    g = fusion(e)
    z = replay(p, e, g)["suggestions"][0]
    assert z["open_candidate"] == OTHER and z["conservative"] == LINE
    assert z["blocked"] and not z["blocked_identifier"] and not z["original_support"]
    e[0]["views"]["margin"] = [OTHER, 0.89]
    q = replay(p, e, g)
    assert q["cached_reads"] == 6
    assert q["suggestions"][0]["conservative"] == OTHER
    assert q["suggestions"][1]["conservative"] == PEER


def test_disjoint_edits_applied_right_to_left_and_only_with_two_fused_votes():
    p, e = sample()
    t = "图纸中编号A1表示设备位直"
    e[0]["views"]["sharp"] = [t, 0.92]
    g = fusion(e, t)
    g[0]["views"]["strict"] = [LINE, 0.98]
    assert replay(p, e, g)["suggestions"][0]["conservative"] == t
    g[0]["views"]["mean"] = [LINE, 0.91]
    assert replay(p, e, g)["suggestions"][0]["open_candidate"] == LINE
    g[0]["views"] = {v: [t, 0.90] for v in adapt.FUSION_VIEWS}
    assert replay(p, e, g)["suggestions"][0]["open_candidate"] == LINE


@pytest.mark.parametrize(
    "alt",
    [
        PEER,
        "图中编号A2表示设备位直",
        "图中编号A汉1表示设备位置",
        "图中编号A1表示Δ设备位置",
    ],
)
def test_even_corroborated_non_han_and_split_identifiers_block_whole_line(alt):
    p, e = sample()
    e[0]["views"]["sharp"] = [alt, 0.93]
    z = replay(p, e, fusion(e, alt))["suggestions"][0]
    assert z["blocked_identifier"] and z["open_candidate"] == alt
    assert z["conservative"] == LINE


@pytest.mark.parametrize("alt", ["图中编号A-1表示设备位置", "图中编号Ａ1表示设备位置"])
def test_punctuation_or_character_width_alone_does_not_enter_either_path(alt):
    p, e = sample()
    z = replay(p, e, fusion(e, alt))["suggestions"][0]
    assert z["conservative"] == z["open_candidate"] == LINE


def local(k, alt):
    x = 10 + 15 * k
    return dict(
        text=LINE,
        position=k,
        centers=[10 + 15 * j for j in range(len(LINE))],
        alternatives=[[LINE[k], 0.59], [alt, 0.35]],
        clips=[[x - 40, x + 40, [[x, alt, 0.80]]], [40, 200, [[x + 1, alt, 0.85]]]],
    )


def test_target_clips_are_optional_and_never_unlock_identifiers():
    p, e = sample()
    g = fusion(e, PEER)
    e[0]["views"]["wide"] = [PEER, 0.88]
    g[0]["local"] = local(5, "2")
    q = replay(p, e, g)
    assert q["cached_reads"] == 9
    z = q["suggestions"][0]
    assert z["local_identifier_support"] and z["conservative"] == LINE
    g[0]["local"]["clips"][1][2][0][0] += 9
    assert replay(p, e, g)["suggestions"][0]["local_identifier_support"] is False


def test_han_requires_same_position_ctc_and_crop_support_without_original_view():
    p, e = sample()
    g = fusion(e)
    g[0]["local"] = local(len(LINE) - 1, OTHER[-1])
    assert replay(p, e, g)["suggestions"][0]["conservative"] == OTHER
    g[0]["local"]["alternatives"][1][1] = 0.01
    assert replay(p, e, g)["suggestions"][0]["conservative"] == LINE


@pytest.mark.parametrize("fault", ["duplicate", "drift", "position", "score", "rank", "text"])
def test_local_evidence_requires_correct_position_and_two_boundaries(fault):
    p, e = sample()
    g = fusion(e, PEER)
    item = g[0]["local"] = local(5, "2")
    if fault == "duplicate":
        item["clips"] *= 2
    if fault == "drift":
        item["centers"][3] = 999
    if fault == "position":
        item["position"] = 4
    if fault == "score":
        item["clips"][0][2][0][2] = True
    if fault == "rank":
        item["alternatives"][1][1] = 0.96
    if fault == "text":
        item["text"] = PEER
    with pytest.raises(ValueError):
        replay(p, e, g)


def test_single_weak_edge_requires_diverse_views_and_preserves_digits():
    words = ["误标注文字", "3标注文字"]
    p, e = sample(words, "callout")
    g = [edge(e, i, t) for i, t in enumerate(words)]
    q = replay(p, e, g)
    assert q["cached_reads"] == 38
    first, second = q["suggestions"]
    assert first["conservative"] == "标注文字" == second["open_candidate"]
    assert second["conservative"] == words[1]
    for entry in g[0]["views"]:
        if entry[0] != 2:
            entry[-1][1] = 0.75
    g[1]["ends"][2] = 0.34
    assert [z["open_candidate"] for z in replay(p, e, g)["suggestions"]] == words


@pytest.mark.parametrize(
    "fault",
    [
        "source",
        "window",
        "other",
        "index",
        "peer",
        "score",
        "geometry",
        "duplicate",
        "missing",
        "ambiguous",
        "digest",
        "caption",
        "budget",
    ],
)
def test_malformed_or_mixed_groups_fail_closed(fault):
    p, e = sample((LINE, PEER, OTHER) if fault == "ambiguous" else (LINE, PEER))
    if fault == "geometry":
        r = p["oblique_rows"][1]
        r["box"] = [10, 1, 224, 20]
        e[1]["window"] = notes.window_key(p, r)
    g = fusion(e)
    if fault == "window":
        g[0]["window"] = "f" * 64
    if fault == "other":
        g[0]["partner_window"] = g[0]["window"]
    if fault == "index":
        g[0]["index"] = False
    if fault == "peer":
        g[0]["partner"] = 0
    if fault == "score":
        g[0]["views"]["mean"][1] = 1.01
    if fault == "duplicate":
        g.append(g[0])
    if fault == "missing":
        g.pop()
    if fault == "budget" or fault == "caption":
        words = ["首端标注"] * 21
        p, e = sample(words, "callout")
        g = [edge(e, i, t) for i, t in enumerate(words)]
        if fault == "caption":
            g = g[:1]
            g[0]["views"][1] = g[0]["views"][0]
    cache = bind(p, e, g)
    sig = adapt.digest(cache)
    if fault == "source":
        p["source_sha256"] = "a" * 64
    if fault == "digest":
        g[0]["views"]["strict"][0] = LINE
    with pytest.raises(ValueError):
        adapt.review(p, e, cache, expected_sha256=sig)


def test_even_unused_input_view_is_bound_to_upstream_digest():
    p, e = sample()
    cache = bind(p, e, fusion(e))
    e[1]["views"]["scale2"][1] = 0.0123
    with pytest.raises(ValueError):
        adapt.review(p, e, cache, expected_sha256=adapt.digest(cache))


@pytest.mark.parametrize(
    "fault", ["quality", "coverage", "overlap", "rotation", "width", "control"]
)
def test_registration_requires_distinct_locations_and_bounded_text(fault):
    p, e = sample()
    r = p["oblique_rows"][1]
    if fault == "overlap":
        r["interval"] = p["oblique_rows"][0]["interval"].copy()
    if fault == "rotation":
        r["rotation"] = 90
    if fault == "width":
        r["interval"][2] = e[1]["profile"]["width"] = 120
    e[1]["window"] = notes.window_key(p, r)
    groups = fusion(e)
    if fault == "quality":
        groups[0]["quality"] = 0.58
    if fault == "coverage":
        groups[0]["fraction"] = 0.68
    if fault == "control":
        groups[0]["views"]["strict"][0] = "\0"
    with pytest.raises(ValueError):
        replay(p, e, groups)


def test_no_votes_for_large_rewrites():
    p, e = sample()
    changed = "准备工作" + LINE[4:]
    e[0]["views"]["sharp"] = [changed, 0.91]
    z = replay(p, e, fusion(e, changed))["suggestions"][0]
    assert z["conservative"] == z["open_candidate"] == LINE


def test_weak_second_fusion_read_does_not_count_as_another_vote():
    p, e = sample()
    groups = fusion(e)
    groups[0]["views"]["sharp"] = [LINE, 0.98]
    groups[0]["views"]["strict"] = [OTHER, 0.42]
    z = replay(p, e, groups)["suggestions"][0]
    assert z["conservative"] == z["open_candidate"] == LINE


def test_only_one_supported_span_does_not_authorize_mixed_row():
    p, e = sample()
    e[0]["views"]["wide"] = [OTHER, 0.95]
    mixed = "图纸中编号A1表示设备位直"
    z = replay(p, e, fusion(e, mixed))["suggestions"][0]
    assert z["open_candidate"] == mixed and z["conservative"] == LINE
    assert z["blocked"] and not z["original_support"]
