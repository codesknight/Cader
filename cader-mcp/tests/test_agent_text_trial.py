"""Isolated Agent trial boundary. Synthetic files only, no CAD or vision dependencies."""

import json
import os
import sys
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from cader_mcp import agent_text_trial as trial
from cader_mcp.engineering import digest, write

PNG = b"\x89PNG\r\n\x1a\nfixture"
DXF = b"0\nSECTION\n2\nENTITIES\n"


def read(path):
    return json.loads(path.read_bytes())


@pytest.fixture
def case(tmp_path, monkeypatch):
    workspace = tmp_path.resolve()
    job = workspace / ".cader/runs" / ("vector-" + "1" * 36)
    prior = job / "engine/final"
    native = job / "native"
    output = job / "text-trial"
    prior.mkdir(parents=True)
    native.mkdir()
    (job / "source.png").write_bytes(PNG)
    source = digest(job / "source.png")
    key = "B" + source[:12]
    item = dict(id=key, sha256=source)
    (native / "proof.png").write_bytes(PNG + b"proof")
    (native / "result.dwg").write_bytes(b"AC1032fixture")
    (prior / (key + ".dxf")).write_bytes(DXF)
    cad = dict(source=item, entities=[dict(type="TEXT")], label_targets=[[1, 1, 4, 6]])
    write(prior / (key + ".cad.json"), cad)
    for ext in (".json", *trial.FILES[2:]):
        write(prior / (key + ext), dict(source=item))

    binding = dict(
        source=source,
        dwg=digest(native / "result.dwg"),
        batch=digest(prior / (key + ".cad.json")),
        proof=digest(native / "proof.png"),
    )
    write(job / "claim.json", dict(source=source))
    write(job / "dispatch.json", dict(source=source, batch=binding["batch"], target="native"))
    write(job / "text-trial-claim.json", dict(binding, original=digest(prior / (key + ".dxf"))))
    audit = dict(binding, validator="print-pair-v1", decisions=["uncertain"])
    write(native / "content.json", dict(audit, stroke_check="weight-contrast-v1"))
    report = dict(
        ok=True,
        local_verified=True,
        run="native",
        batch_sha256=binding["batch"],
        dwg_sha256=binding["dwg"],
        verified_entities=1,
        content=dict(
            total=1,
            supported=0,
            uncertain=1,
            fragment=0,
            conflict=0,
            validator="print-pair-v1",
            sha256=digest(native / "content.json"),
        ),
    )
    write(native / "report.json", report)
    state = SimpleNamespace(
        workspace=workspace,
        job=job,
        key=key,
        item=item,
        source=source,
        prior=prior,
        output=output,
        report=report,
        added=1,
        review=dict(
            source_sha256=source,
            pixels_sha256=source,
            model_sha256=trial.small_review.PINNED,
            review_only=True,
            rows=[dict(rotation=0, box=[1, 4, 5, 8])],
            oblique_rows=[dict(rotation=357, deskew=3, review_only=True)],
        ),
        checks=dict(safe=True, added=1, issues=[]),
        replays=0,
        verified=0,
        run=lambda: trial.run(workspace, job, source),
    )

    def review(image, expected, model, *, limit):
        assert image == output / "inputs" / (key + ".png")
        assert digest(image) == expected == source
        assert limit == 1440
        return state.review

    def fingerprints(folder):
        return {ext: digest(folder / (key + ext)) for ext in trial.FILES}

    def replay(inputs, original, predictions, ocr, model, folder, found):
        state.replays += 1
        assert found == item and original == prior and folder == output
        observed = predictions / (key + ".json")
        assert set(read(observed)) == {"source", "model", "rows", "limit"}
        assert read(observed)["rows"] == state.review["rows"]
        if state.added:
            (output / (key + ".dxf")).write_bytes(DXF + b"0\nTEXT\n")
            for ext in trial.FILES[1:]:
                write(output / (key + ext), dict(source=item, added=1))
        receipt = dict(
            source=item,
            engine="content-v3",
            prior=fingerprints(prior),
            files=fingerprints(output) if state.added else {},
            added=state.added,
            observations=digest(observed),
            outcomes=["trial" if state.added else "protected"],
        )
        write(output / (key + ".receipt.json"), receipt)
        return 1, state.added

    def verify(*args):
        state.verified += 1
        return state.checks

    monkeypatch.setattr(trial, "_models", lambda: object())
    monkeypatch.setattr(trial.small_review, "review", review)
    monkeypatch.setattr(trial.small_staged, "_replay", replay)
    monkeypatch.setattr(trial.small_staged, "_verify", verify)
    return state


@pytest.mark.parametrize(
    "version", ["absent", "weight-contrast-v1", "weight-gray-v2", None, "unknown"]
)
def test_receipt_rejects_unknown_stroke_check(case, version):
    proof = case.job / "native" / "content.json"
    audit = read(proof)
    if version == "absent":
        del audit["stroke_check"]
    else:
        audit["stroke_check"] = version
    proof.write_text(json.dumps(audit))
    case.report["content"]["sha256"] = digest(proof)
    (case.job / "native/report.json").write_text(json.dumps(case.report))
    assert case.run()["status"] == ("held" if version in (None, "unknown") else "ready")


def test_spaced_label_stays_outside_editable_observations(case):
    row = dict(kind="spaced_han", review_only=True, proposal="电  流")
    case.review.update(spaced_rows=[row], code_rows=[], repeat_rows=[], review_attempts=3)
    assert case.run()["status"] == "ready"
    report = read(case.output / "review-only.json")
    assert report["spaced_rows"] == [row] and report["orthogonal"] == 1
    assert case.replays == 1


@pytest.fixture
def notes_case(case, monkeypatch):
    route = trial.agent_note_spacing.route
    frame = dict(
        kind="paragraph",
        review_only=True,
        box=[0, 0, 180, 16],
        interval=[0, 0, 180, 16],
        frame=[0, 0, 200, 50],
        rotation=358,
        deskew=2,
    )
    value = "1.核对编号A2并保持原始电气图纸的标注"
    row = dict(frame, grayscale=[value, 0.8], binary=[value.replace("A2", "A3"), 0.97])
    case.review.update(
        schema="cader.small-text.v1",
        size=[200, 50],
        page_origin="top-left",
        boxes="pixel, xyxy, half open",
        review_attempts=1440,
        oblique_rows=[row, dict(kind="steep_local", review_only=True)],
        steep={"attempts": 1},
        tall_rows=[],
        code_rows=[],
        repeat_rows=[],
        spaced_rows=[],
    )
    monkeypatch.setattr(
        route.full, "_page", lambda raw, source: (SimpleNamespace(shape=(50, 200)), [frame])
    )
    monkeypatch.setattr(route.full, "_crops", lambda gray, rows: [MagicMock()])
    monkeypatch.setattr(route.notes, "ink_profile", lambda crop: dict(width=180))
    monkeypatch.setattr(route.notes, "_spacing", lambda text, *_: text.replace(".", ".  "))
    monkeypatch.setattr(route.full, "_Reader", lambda: pytest.fail("unexpected OCR"))
    return case


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "empty",
        "blank",
        "prior",
        "offset",
        "decision",
        "missing-peer",
        "duplicate",
        "third",
        "self",
        "binding",
        "extra",
        "bool",
        "negative",
        "order",
        "choice",
        "summary",
    ],
)
def test_identifier_review_contains_only_bound_positions(notes_case, monkeypatch, fault):
    case = notes_case
    package = trial.agent_note_spacing
    text = "核对电气设备65Q62及开关55Q12与母线65"
    digit = text.replace("55Q", "556")
    at = text.index("55Q") + 2
    width = round(package.notes._width(text) * 16)
    frames, rows = [], []
    for i, word in enumerate((text, digit)):
        bounds = [0, 30 * i, width, 30 * i + 16]
        box = dict(
            kind="paragraph",
            review_only=True,
            rotation=359,
            deskew=1,
            box=bounds,
            interval=bounds,
            frame=[0, 0, 512, 90],
        )
        frames.append(box)
        rows.append(dict(box, grayscale=[word, 0.95], binary=[digit, 0.9]))
    case.review.update(oblique_rows=rows, size=[512, 90])
    if fault == "empty":
        case.added = case.checks["added"] = 0
    monkeypatch.setattr(
        package.route.full, "_page", lambda *_: (SimpleNamespace(shape=(90, 512)), frames)
    )
    monkeypatch.setattr(
        package.route.full, "_crops", lambda *_: [MagicMock(shape=(26, width + 10)) for _ in rows]
    )
    monkeypatch.setattr(
        package.code,
        "compare",
        lambda r, _, o: [] if fault == "blank" else package.code.candidates(r, o),
    )
    if fault == "prior":
        monkeypatch.setattr(package.route, "_layout", lambda row, *_: row["grayscale"][0] + " ")
    original = package.geometry.review

    def altered(*args, **kwargs):
        result = original(*args, **kwargs)
        links = result["identifier_offsets"]
        if fault == "offset":
            links[0]["at"] -= 1
        if fault == "decision":
            links[0]["preferred"] = True
        if fault == "missing-peer":
            links.pop()
        if fault == "duplicate":
            links.append(links[0])
        if fault == "third":
            links[0]["peer"] = 2
        if fault == "self":
            links[0]["peer"] = 0
        if fault == "extra":
            links[0]["text"] = digit
        if fault == "bool":
            links[0]["peer"] = True
        if fault == "negative":
            links[0]["index"] = -1
        if fault == "order":
            links.reverse()
        if fault == "choice":
            links[0]["choice"] = 0
        if fault == "summary":
            result["identifier_offsets"] = None
        result["offsets_sha256"] = (
            "a" * 64 if fault == "binding" else package.adapt.digest(result["identifier_offsets"])
        )
        return result

    monkeypatch.setattr(package.geometry, "review", altered)
    before = package.adapt.digest(case.review)
    result = case.run()
    assert package.adapt.digest(case.review) == before
    if fault not in ("none", "empty", "prior", "blank"):
        assert result["status"] == "held" and case.replays == case.verified == 0
        return
    assert result["status"] == ("empty" if fault == "empty" else "ready")
    assert case.replays == case.verified == 1
    report = read(case.output / "review-only.json")
    assert report["review_attempts"] == 1440 and report["oblique_rows"] == rows
    notes = report["inclined_notes"]
    assert notes["review_only"] and not notes["delivery"] and notes["additional_attempts"] == 0
    first, second = notes["checks"]
    assert first["identifier_disagreement"] and not second["identifier_disagreement"]
    assert "55Q" not in json.dumps(notes) and "556" not in json.dumps(notes["checks"])
    if fault in ("blank", "prior"):
        assert "note_v2_sha256" not in result
        assert notes["schema"] == "cader.inclined-notes.v1"
        assert all("identifier_review" not in z for z in notes["checks"])
        return
    assert first["identifier_review"] == dict(at=at, peer=1)
    assert second["identifier_review"] == dict(at=at, peer=0)
    assert notes["schema"] == "cader.inclined-notes.v2"
    assert result["note_v2_sha256"] == digest(case.output / "review-only.json")


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "punctuation",
        "prefix",
        "same-body",
        "empty",
        "no-evidence",
        "prior",
        "busy",
        "low",
        "different",
        "changed",
        "other-number",
        "foreign-mark",
        "near",
        "identical",
        "offset",
        "decision",
        "choice",
        "duplicate",
        "first",
        "index",
        "negative",
        "swapped",
        "self",
        "protected",
        "integer",
        "label",
        "shape",
        "digest",
        "source",
        "packet",
        "budget",
        "read",
        "promote",
        "delivery",
        "missing",
        "binding",
        "version",
        "checked",
        "overlap",
        "third",
        "mutate-flags",
        "bool",
        "order",
    ],
)
def test_leader_trial_reports_only_protected_or_punctuation_positions(
    notes_case, monkeypatch, fault
):
    case = notes_case
    package = trial.agent_note_spacing
    word = "断路器接线"
    prefix = {"punctuation": "，", "prefix": "\\", "same-body": "/", "foreign-mark": "•"}.get(
        fault, "1"
    )
    protected = prefix.isdigit()
    frames, rows = [], []
    for i in range(4):
        bounds = [0, i * 40, 94, i * 40 + 16]
        if fault == "overlap" and i == 2:
            bounds = [0, 44, 94, 60]
        frame = dict(
            kind="callout",
            review_only=True,
            deskew=1,
            rotation=359,
            box=bounds,
            interval=bounds,
            frame=[0, 0, 128, 160],
        )
        frames.append(frame)
        text = prefix + word if i == 0 else "断路器连线" if i == 3 else word
        other = (
            "断路器连线" if not i and fault in ("punctuation", "different") else text if i else word
        )
        if i == 2 and fault == "other-number":
            other = "8" + word
        rows.append(
            dict(
                frame,
                grayscale=[text, 0.87 if not i else 0.94 if i == 2 and fault == "low" else 0.99],
                binary=[other, 0.75],
            )
        )
    case.review.update(oblique_rows=rows, size=[128, 160])
    if fault == "empty":
        case.added = case.checks["added"] = 0
    monkeypatch.setattr(
        package.route.full, "_page", lambda *_: (SimpleNamespace(shape=(160, 128)), frames)
    )
    monkeypatch.setattr(
        package.route.full, "_crops", lambda *_: [MagicMock(shape=(26, 104)) for _ in rows]
    )
    if fault in ("prior", "changed"):
        changed = rows[0 if fault == "prior" else 1]
        monkeypatch.setattr(
            package.route,
            "_layout",
            lambda r, *_: r["grayscale"][0] + (" " if r == changed else ""),
        )
    if fault == "busy":
        previous = package._geometry

        def busy(*args, **kwargs):
            geometry, triplets, positions = previous(*args, **kwargs)
            geometry[1] = dict(reason="left_bar", at=0, reference=2)
            return geometry, triplets, positions

        monkeypatch.setattr(package, "_geometry", busy)

    def compare(*_):
        if fault in ("low", "different", "foreign-mark"):
            pytest.fail("no comparison without the original references")
        if fault == "no-evidence":
            return []
        return [dict(index=0, at=0, first=1, second=2, protected=protected)]

    monkeypatch.setattr(package.leader, "_stable", compare)
    original = package.leader.review

    def tamper(*args, **kwargs):
        data = original(*args, **kwargs)
        if fault == "no-evidence":
            return data
        marks = data["flags"]
        hint = marks[0]
        if fault == "offset":
            hint["at"] = 1
        if fault == "decision":
            hint["text"] = word
        if fault == "choice":
            hint["choice"] = 0
        if fault == "duplicate":
            marks.append(hint)
        if fault == "first":
            hint["first"] = True
        if fault == "index":
            hint["index"] = False
        if fault == "negative":
            hint["index"] = -1
        if fault == "swapped":
            hint.update(first=2, second=1)
        if fault == "self":
            hint["first"] = 0
        if fault == "protected":
            hint["protected"] = False
        if fault == "integer":
            hint["protected"] = 1
        if fault == "label":
            hint["second"] = 3
        if fault == "shape":
            data["flags"] = {}
        if fault == "near":
            hint["second"] = None
        if fault == "identical":
            hint["second"] = 1
        if fault == "source":
            data["source_sha256"] = "0" * 64
        if fault == "packet":
            data["packet_sha256"] = "1" * 64
        if fault == "budget":
            data["total_attempts"] = 1439
        if fault == "read":
            data["attempts"] = 1
        if fault == "promote":
            data["review_only"] = False
        if fault == "delivery":
            data["delivery"] = True
        if fault == "missing":
            del hint["protected"]
        if fault == "binding":
            data["packet_sha256"] = None
        if fault == "version":
            data["schema"] = "other"
        if fault == "checked":
            data["checked"] = 3
        if fault == "third":
            hint["second"] = 99
        if fault == "mutate-flags":
            data["flags"] = None
        if fault == "bool":
            hint["at"] = False
        if fault == "order":
            marks.reverse()
            marks.append(dict(hint, index=4))
        data["flags_sha256"] = (
            "0" * 64 if fault == "digest" else package.adapt.digest(data["flags"])
        )
        return data

    monkeypatch.setattr(package.leader, "review", tamper)
    before = package.adapt.digest(case.review)
    result = case.run()
    assert package.adapt.digest(case.review) == before
    retained = fault in ("none", "empty", "punctuation", "prefix", "same-body")
    omitted = fault in (
        "no-evidence",
        "prior",
        "busy",
        "changed",
        "low",
        "different",
        "other-number",
        "foreign-mark",
    )
    if not retained and not omitted:
        assert result["status"] == "held" and case.replays == case.verified == 0
        return
    assert result["status"] == ("empty" if fault == "empty" else "ready")
    assert case.replays == case.verified == 1
    packet = read(case.output / "review-only.json")
    notes = packet["inclined_notes"]
    assert packet["oblique_rows"] == rows and packet["review_attempts"] == 1440
    assert word not in json.dumps(notes, ensure_ascii=False)
    assert notes["review_only"] and not notes["delivery"] and notes["additional_attempts"] == 0
    marks = [z for z in notes["checks"] if "leader_review" in z]
    if omitted:
        assert not marks
        if fault != "busy":
            assert notes["schema"] == "cader.inclined-notes.v1" and "note_v2_sha256" not in result
        return
    assert notes["schema"] == "cader.inclined-notes.v2"
    assert result["note_v2_sha256"] == digest(case.output / "review-only.json")
    assert marks == [notes["checks"][0]]
    assert marks[0]["leader_review"] == dict(at=0, first=1, second=2, protected=protected)
    assert marks[0]["identifier_disagreement"] is protected


@pytest.fixture
def geometry_case(notes_case, monkeypatch):
    """Mock only the offline stroke detector, which has its own pixel-level tests."""
    package = trial.agent_note_spacing
    route = package.route
    packet = notes_case.review
    original = "要求：<导线安装>>另见<<QF-01>>。"
    labels = [
        ("paragraph", original, original.replace("<导线", "《导线"), 0.99),
        ("callout", "川电压测量表", "电压测量表", 0.81),
        ("callout", "电压测量表", "电压测量表", 0.98),
    ]
    boxes = []
    observations = []
    for i, (kind, text, binary, confidence) in enumerate(labels):
        bounds = [0, i * 24, 180 if not i else 84, i * 24 + 16]
        box = dict(
            kind=kind,
            review_only=True,
            frame=[0, 0, 200, 90],
            box=bounds,
            interval=bounds,
            rotation=358,
            deskew=2,
        )
        boxes.append(box)
        observations.append(dict(box, grayscale=[text, confidence], binary=[binary, 0.87]))
    packet["oblique_rows"] = observations
    packet["size"] = [200, 90]
    monkeypatch.setattr(
        route.full, "_page", lambda *args: (SimpleNamespace(shape=(90, 200)), boxes)
    )
    monkeypatch.setattr(
        route.full, "_crops", lambda gray, rows: [MagicMock(shape=(26, 190)) for _ in rows]
    )
    monkeypatch.setattr(
        package.geometry,
        "_bracket",
        lambda *args: (original.replace("<导线", "<<导线"), dict(at=original.index("<"))),
    )
    monkeypatch.setattr(
        package.geometry,
        "_edge",
        lambda rows, i, img: ("电压测量表", dict(at=0, peers=[2])) if i == 1 else None,
    )
    return notes_case


@pytest.mark.parametrize("added", [0, 1])
def test_geometry_hints_are_process_bound_and_never_replayed(geometry_case, added):
    case = geometry_case
    case.added = case.checks["added"] = added
    before = json.dumps(case.review, sort_keys=True)
    result = case.run()
    assert result["status"] == ("ready" if added else "empty")
    assert result["note_v2_sha256"] == digest(case.output / "review-only.json")
    assert json.dumps(case.review, sort_keys=True) == before
    packet = read(case.output / "review-only.json")
    notes = packet["inclined_notes"]
    assert notes["schema"] == "cader.inclined-notes.v2" and notes["additional_attempts"] == 0
    title, bar, peer = notes["checks"]
    assert title["geometry"] == dict(reason="double_chevron", at=3, reference=12)
    assert bar["geometry"] == dict(reason="left_bar", at=0, reference=2)
    assert "geometry" not in peer
    assert "电压测量表" not in json.dumps(notes, ensure_ascii=False)
    assert packet["oblique_rows"] == case.review["oblique_rows"]
    bound = []
    for i, (row, check) in enumerate(zip(packet["oblique_rows"], notes["checks"], strict=True)):
        hint = check.get("geometry")
        bound.append(
            [
                i,
                row["kind"],
                row["frame"],
                row["interval"],
                row["box"],
                row["grayscale"][0],
                row["binary"][0],
                None,
                check["content_disagreement"],
                check["identifier_disagreement"],
                [hint["reason"], hint["at"], hint["reference"]] if hint else None,
            ]
        )
    encoded = json.dumps(
        [notes["schema"], case.source, 1440, bound], ensure_ascii=False, separators=(",", ":")
    ).encode()
    assert sha256(encoded).hexdigest() == notes["bindings_sha256"]
    assert (
        read(case.output / "verification.json")["inclined_notes_sha256"] == notes["bindings_sha256"]
    )
    assert case.replays == case.verified == 1


def test_no_geometry_overlay_on_prior_spacing_or_content_suggestion(geometry_case, monkeypatch):
    case = geometry_case
    route = trial.agent_note_spacing.route
    monkeypatch.setattr(route, "_layout", lambda row, *args: row["grayscale"][0] + " ")
    assert "note_v2_sha256" not in case.run()
    hints = read(case.output / "review-only.json")["inclined_notes"]
    assert hints["schema"] == "cader.inclined-notes.v1"
    assert not any("geometry" in check for check in hints["checks"])


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "empty",
        "prior",
        "target",
        "missing",
        "at",
        "self",
        "bool",
        "text",
        "other",
        "identifier",
        "label",
        "flag",
        "reason",
        "signature",
    ],
)
def test_han_glyph_offers_leave_the_original_observations_and_trial_unchanged(
    notes_case, monkeypatch, fault
):
    case = notes_case
    package = trial.agent_note_spacing
    word = "请核对设备接线方案与开关说明。"
    pos = word.index("线")
    frames, rows = [], []
    for i in range(2):
        bounds = [0, i * 30, 13 * len(word), i * 30 + 16]
        box = dict(
            kind="paragraph",
            review_only=True,
            rotation=359,
            deskew=1,
            box=bounds,
            interval=bounds,
            frame=[0, 0, 200, 80],
        )
        frames.append(box)
        rows.append(
            dict(
                box,
                grayscale=[word if i else word.replace("线", "钱"), 0.99 if i else 0.91],
                binary=[word if i else word.replace("线", "浅"), 0.96 if i else 0.86],
            )
        )
    case.review.update(oblique_rows=rows, size=[200, 80])
    if fault == "empty":
        case.added = case.checks["added"] = 0
    monkeypatch.setattr(
        package.route.full, "_page", lambda *_: (SimpleNamespace(shape=(80, 200)), frames)
    )
    monkeypatch.setattr(
        package.route.full,
        "_crops",
        lambda *_: [MagicMock(shape=(26, 13 * len(word) + 10)) for _ in rows],
    )
    monkeypatch.setattr(
        package.han, "compare", lambda *_: {} if fault == "missing" else {0: (1, pos)}
    )
    if fault in ("prior", "target"):
        changed = rows[int(fault == "prior")]
        monkeypatch.setattr(
            package.route,
            "_layout",
            lambda row, *_: row["grayscale"][0] + (" " if row == changed else ""),
        )
    original = package.geometry.review

    def altered(*args, **kwargs):
        data = original(*args, **kwargs)
        if fault == "missing":
            return data
        (hint,) = data["alternatives"]
        if fault == "at":
            hint["evidence"]["at"] -= 1
        if fault == "self":
            hint["evidence"]["reference"] = 0
        if fault == "bool":
            hint["evidence"]["reference"] = True
        if fault == "text":
            hint["evidence"]["text"] = word
        if fault == "other":
            hint["alternative"] = word.replace("线", "浅")
        if fault == "identifier":
            hint["identifier_disagreement"] = True
        if fault == "label":
            hint["alternative"] = word.replace("线", "A")
        if fault == "flag":
            hint["content_changed"] = False
        if fault == "reason":
            hint["reason"] = "left_bar"
        data["alternatives_sha256"] = package.adapt.digest(data["alternatives"])
        if fault == "signature":
            data["alternatives_sha256"] = "c" * 64
        return data

    monkeypatch.setattr(package.geometry, "review", altered)
    before = package.adapt.digest(case.review)
    result = case.run()
    assert package.adapt.digest(case.review) == before
    if fault not in ("none", "empty", "prior", "target", "missing"):
        assert result["status"] == "held" and case.replays == case.verified == 0
        return
    assert result["status"] == ("empty" if fault == "empty" else "ready")
    report = read(case.output / "review-only.json")
    notes = report["inclined_notes"]
    assert report["oblique_rows"] == rows and report["review_attempts"] == 1440
    assert not notes["delivery"] and notes["additional_attempts"] == 0
    target, peer = notes["checks"]
    assert "geometry" not in peer and target["content_disagreement"]
    assert case.replays == case.verified == 1
    if fault in ("prior", "target", "missing"):
        assert "geometry" not in target and "note_v2_sha256" not in result
        assert notes["schema"] == "cader.inclined-notes.v1"
        return
    assert result["note_v2_sha256"] == digest(case.output / "review-only.json")
    assert target["geometry"] == dict(reason="han_glyph", at=pos, reference=1)
    assert "设备" not in json.dumps(notes, ensure_ascii=False)


@pytest.mark.parametrize(
    "mode",
    [
        "valid",
        "empty",
        "prior",
        "without",
        "index",
        "half",
        "self",
        "foreign",
        "altered",
        "flag",
        "changed_text",
        "identifier",
        "text",
        "bool",
        "signature",
        "reason",
    ],
)
def test_dashed_terminal_marks_always_stay_paired_and_read_only(notes_case, monkeypatch, mode):
    case = notes_case
    package = trial.agent_note_spacing
    boxes, rows = [], []
    for n, text in enumerate(("𠀁请核对设备编号QF-05及线路。：", "请检查保护回路及接线端子。:")):
        interval = [10, 40 + n * 80, 190, 56 + n * 80]
        shape = dict(
            kind="paragraph",
            box=interval,
            interval=interval,
            frame=[0, 0, 200, 200],
            review_only=True,
            rotation=359,
            deskew=1,
        )
        boxes.append(shape)
        rows.append(dict(shape, grayscale=[text, 0.97], binary=[text.replace("05", "03"), 0.9]))
    case.review.update(oblique_rows=rows, size=[200, 200])
    if mode == "empty":
        case.added = case.checks["added"] = 0
    monkeypatch.setattr(
        package.route.full, "_page", lambda *_: (SimpleNamespace(shape=(200, 200)), boxes)
    )
    monkeypatch.setattr(
        package.route.full, "_crops", lambda *_: [MagicMock(shape=(26, 190)) for _ in rows]
    )
    # The separate pixel tests exercise raster matching. Do not require cv2 in basic CI.
    monkeypatch.setattr(
        package.dash, "compare", lambda *args, **kwargs: {} if mode == "without" else {0: 1, 1: 0}
    )
    if mode == "prior":
        monkeypatch.setattr(
            package.route,
            "_layout",
            lambda row, *_: row["grayscale"][0] + (" " if row == rows[0] else ""),
        )
    original = package.geometry.review

    def changed(*args, **kwargs):
        data = original(*args, **kwargs)
        if not data["alternatives"]:
            return data
        first = data["alternatives"][0]
        if mode == "index":
            first["evidence"]["at"] -= 1
        if mode == "half":
            data["alternatives"].pop()
        if mode == "self":
            first["evidence"]["reference"] = 0
        if mode == "foreign":
            first["evidence"]["reference"] = 11
        if mode == "bool":
            first["evidence"]["reference"] = True
        if mode == "text":
            first["evidence"]["text"] = "extra content"
        if mode == "altered":
            first["alternative"] = first["alternative"][:-1]
        if mode == "changed_text":
            first["alternative"] = first["alternative"].replace("05", "03")
        if mode == "flag":
            first["content_changed"] = True
        if mode == "identifier":
            first["identifier_disagreement"] = False
        if mode == "reason":
            first["reason"] = "remove"
        data["alternatives_sha256"] = package.adapt.digest(data["alternatives"])
        if mode == "signature":
            data["alternatives_sha256"] = "a" * 64
        return data

    monkeypatch.setattr(package.geometry, "review", changed)
    baseline = package.adapt.digest(case.review)
    result = case.run()
    assert package.adapt.digest(case.review) == baseline
    if mode not in ("valid", "prior", "empty", "without"):
        assert result["status"] == "held" and case.replays == case.verified == 0
        return
    assert result["status"] == ("empty" if mode == "empty" else "ready")
    assert case.replays == case.verified == 1
    packet = read(case.output / "review-only.json")
    notes = packet["inclined_notes"]
    assert packet["review_attempts"] == 1440 and packet["orthogonal"] == 1
    assert packet["oblique_rows"] == rows and notes["additional_attempts"] == 0
    assert notes["checks"][0]["identifier_disagreement"] is True
    if mode in ("prior", "without"):
        assert notes["schema"] == "cader.inclined-notes.v1"
        assert all("geometry" not in c for c in notes["checks"])
        assert "note_v2_sha256" not in result
        return
    assert result["note_v2_sha256"] == digest(case.output / "review-only.json")
    assert "QF" not in json.dumps(notes)
    for n, check in enumerate(notes["checks"]):
        assert check["geometry"] == dict(
            reason="dash_dot", at=len(rows[n]["grayscale"][0]) - 1, reference=1 - n
        )


@pytest.mark.parametrize(
    "fault", ["none", "prior", "identifier", "altered", "duplicate", "boolean", "extra", "digest"]
)
def test_triplet_points_to_sources_without_promoting_readings(geometry_case, monkeypatch, fault):
    case = geometry_case
    package = trial.agent_note_spacing
    rows = case.review["oblique_rows"]
    bounds = [0, 72, 84, 88]
    rows.append(dict(rows[2], box=bounds, interval=bounds, grayscale=["电压测童表", 0.98]))
    if fault == "identifier":
        rows[-1]["binary"] = ["电压测量表A1", 0.85]
    boxes = [{k: v for k, v in row.items() if k not in ("grayscale", "binary")} for row in rows]
    monkeypatch.setattr(
        package.route.full, "_page", lambda *args: (SimpleNamespace(shape=(90, 200)), boxes)
    )
    monkeypatch.setattr(package.triplet, "_tile", lambda *args: (1,))
    monkeypatch.setattr(package.triplet, "_linked", lambda *args: True)
    original = package.geometry.review

    def altered(*args, **kwargs):
        proof = original(*args, **kwargs)
        refs = proof["triplets"]
        assert refs == [dict(index=3, at=3, literal=2, bar=1)]
        if fault == "altered":
            refs[0]["at"] = 1
        if fault == "duplicate":
            refs.append(dict(refs[0]))
        if fault == "boolean":
            refs[0]["bar"] = True
        if fault == "extra":
            refs[0]["text"] = "电压测量表"
        proof["triplets_sha256"] = "1" * 64 if fault == "digest" else package.adapt.digest(refs)
        return proof

    monkeypatch.setattr(package.geometry, "review", altered)
    if fault == "prior":
        monkeypatch.setattr(
            package.route, "_layout", lambda row, *_: row["grayscale"][0].replace("童", "同")
        )
    before = package.adapt.digest(rows)
    result = case.run()
    if fault not in ("none", "prior", "identifier"):
        assert result["status"] == "held" and case.replays == case.verified == 0
        return
    assert result["status"] == "ready" and case.replays == case.verified == 1
    assert result["note_v2_sha256"] == digest(case.output / "review-only.json")
    packet = read(case.output / "review-only.json")
    assert before == package.adapt.digest(packet["oblique_rows"]) == package.adapt.digest(rows)
    assert packet["review_attempts"] == 1440 and packet["orthogonal"] == 1
    checks = packet["inclined_notes"]["checks"]
    assert all("triplet" not in check for check in checks[:3])
    if fault == "none":
        assert checks[3]["triplet"] == dict(at=3, literal=2, bar=1)
    else:
        assert "triplet" not in checks[3]
    assert "电压" not in json.dumps(checks, ensure_ascii=False)


@pytest.mark.parametrize(
    "fault",
    [
        "source",
        "signature",
        "delivery",
        "extra_cost",
        "changed_packet",
        "unreviewed",
        "index",
        "window",
        "drop_number",
        "marker",
        "binary",
        "digest",
        "peer",
        "prior",
        "duplicate",
        "text",
    ],
)
def test_geometry_tampering_stops_before_writer(geometry_case, monkeypatch, fault):
    case = geometry_case
    package = trial.agent_note_spacing
    original = package.geometry.review

    def changed(*args, **kwargs):
        data = original(*args, **kwargs)
        a, b = data["alternatives"]
        if fault == "source":
            data["source_sha256"] = "b" * 64
        if fault == "signature":
            data["packet_sha256"] = "b" * 64
        if fault == "delivery":
            data["delivery"] = True
        if fault == "extra_cost":
            data["attempts"] = 1
        if fault == "changed_packet":
            args[1]["rows"].clear()
        if fault == "unreviewed":
            a["review_only"] = False
        if fault == "index":
            a["index"] = False
        if fault == "window":
            a["window"] = b["window"]
        if fault == "drop_number":
            a["alternative"] = a["alternative"].replace("01", "02")
        if fault == "marker":
            a["evidence"]["at"] = 0
        if fault == "binary":
            b["binary"] = b["original"]
        if fault == "peer":
            b["evidence"]["peers"] = [1]
        if fault == "prior":
            b["original"] = "其他文字"
        if fault == "duplicate":
            data["alternatives"].append(b)
        if fault == "text":
            b["alternative"] = "其他文字"
        data["alternatives_sha256"] = package.adapt.digest(data["alternatives"])
        if fault == "digest":
            data["alternatives_sha256"] = "0" * 64
        return data

    monkeypatch.setattr(package.geometry, "review", changed)
    assert case.run()["status"] == "held"
    assert case.replays == case.verified == 0


def test_note_indices_and_only_space_counts_are_persisted(notes_case):
    case = notes_case
    assert case.run()["status"] == "ready"
    packet = read(case.output / "review-only.json")
    notes = packet["inclined_notes"]
    assert (
        packet["oblique_rows"] == case.review["oblique_rows"] and packet["review_attempts"] == 1440
    )
    assert notes["checks"] == [
        dict(
            index=0,
            spaces_after_marker=2,
            review_only=True,
            content_disagreement=True,
            identifier_disagreement=True,
        )
    ]
    assert notes["additional_attempts"] == 0 and notes["review_only"] and not notes["delivery"]
    z = packet["oblique_rows"][0]
    payload = [
        case.source,
        1440,
        [
            [
                0,
                z["kind"],
                z["frame"],
                z["interval"],
                z["box"],
                z["grayscale"][0],
                z["binary"][0],
                2,
                True,
                True,
            ]
        ],
    ]
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
    assert sha256(raw).hexdigest() == notes["bindings_sha256"]
    assert (
        read(case.output / "verification.json")["inclined_notes_sha256"] == notes["bindings_sha256"]
    )
    assert case.replays == case.verified == 1


@pytest.mark.parametrize(
    "fault", ["source", "packet", "index", "review", "cost", "window", "geometry"]
)
def test_unbound_note_review_holds_before_writer(notes_case, monkeypatch, fault):
    case = notes_case
    route = trial.agent_note_spacing.route
    original = route.review

    def corrupt(*args, **kwargs):
        data = original(*args, **kwargs)
        if fault == "source":
            data["source_sha256"] = "0" * 64
        if fault == "packet":
            args[1]["rows"].clear()
        if fault == "index":
            data["suggestions"][0]["index"] = 1
        if fault == "review":
            data["delivery"] = True
        if fault == "cost":
            data["additional_attempts"] = 1
        if fault == "window":
            data["suggestions"][0]["window"] = "0" * 64
        data["suggestions_sha256"] = route.adapt.digest(data["suggestions"])
        return data

    if fault == "geometry":
        case.review["oblique_rows"][0]["deskew"] = 3
    monkeypatch.setattr(route, "review", corrupt)
    assert case.run()["status"] == "held" and not case.replays


@pytest.mark.parametrize("fault", ["width", "long", "height"])
def test_out_of_profile_notes_keep_original_observations_only(notes_case, fault):
    row = notes_case.review["oblique_rows"][0]
    if fault == "width":
        row["interval"][2] = 1025
    if fault == "height":
        row["interval"][3] = 7
    if fault == "long":
        row["grayscale"][0] = "x" * 129
    assert notes_case.run()["status"] == "ready"
    packet = read(notes_case.output / "review-only.json")
    assert "inclined_notes" not in packet and packet["oblique_rows"][0] == row


@pytest.mark.parametrize(
    "before,after,expected",
    [
        ("1.2", "1.  2", None),
        ("1.  X", "1.X", None),
        ("1.  字", "1.字", 0),
        ("1. X", "1.  Y", None),
        ("2、号", "2、 号", 1),
        ("3.字", "3.              字", None),
        ("1.1", "2.1", None),
        ("1. 字", "1. (字)", None),
    ],
)
def test_only_marker_spacing_is_suggested(before, after, expected):
    tail = "只检查空白不自动写入图纸字符"
    for kind in ("paragraph", "callout"):
        slots = trial.agent_note_spacing._spaces({"kind": kind}, before + tail, after + tail)
        assert slots == (expected if kind == "paragraph" else None)


@pytest.mark.parametrize("oblique", [True, False])
def test_isolated_candidate_requires_verification_and_cannot_repeat(case, oblique):
    if not oblique:
        del case.review["oblique_rows"]  # P3.28 review packets
    else:
        case.review["tall_rows"] = [dict(review_only=True, kind="tall_ink", rotation=0)]
    before = {p: digest(p) for p in case.job.rglob("*") if p.is_file()}
    result = case.run()
    candidate = case.output / "candidate.dxf"
    assert result == dict(
        status="ready", safe=True, added=1, delivery=False, sha256=digest(candidate)
    )
    assert digest(candidate) != digest(case.prior / (case.key + ".dxf"))
    verification = read(case.output / "verification.json")
    assert verification["content_review_required"] and not verification["printed"]
    assert verification["review_only_sha256"] == digest(case.output / "review-only.json")
    review = read(case.output / "review-only.json")
    assert review["review_only"] and not review["delivery"] and review["orthogonal"] == 1
    assert review["oblique_rows"] == case.review.get("oblique_rows", [])
    assert review["tall_rows"] == case.review.get("tall_rows", [])
    rollback = read(case.output / "rollback.json")
    assert not rollback["applied"] and not rollback["delivery"]
    assert rollback["original"]["binding"] == read(case.job / "text-trial-claim.json")
    assert case.run()["status"] == "held"
    assert case.replays == case.verified == 1
    assert all(digest(p) == signature for p, signature in before.items())


@pytest.mark.parametrize("reason", ["missing", "empty", "unsafe", "issue", "wrong-count"])
def test_no_candidate_if_missing_empty_or_unsafe(case, reason, monkeypatch):
    if reason == "missing":

        def unavailable():
            raise FileNotFoundError

        monkeypatch.setattr(trial, "_models", unavailable)
    if reason == "empty":
        case.added = case.checks["added"] = 0
    if reason == "unsafe":
        case.checks["safe"] = False
    if reason == "issue":
        case.checks["issues"] = ["network"]
    if reason == "wrong-count":
        case.checks["added"] = True
    result = case.run()
    assert result["status"] == {"missing": "unavailable", "empty": "empty"}.get(reason, "held")
    assert result["safe"] == (reason == "empty") and not result["delivery"]
    assert "sha256" not in result and not (case.output / "candidate.dxf").exists()
    assert case.replays == case.verified == int(reason != "missing")


@pytest.mark.parametrize("problem", ["workspace", "dispatch", "report", "proof", "content", "link"])
def test_parent_binding_checked_before_reading_text(case, problem, monkeypatch):
    if problem == "workspace":
        assert trial.run(case.workspace.parent, case.job, case.source)["status"] == "held"
    else:
        if problem == "dispatch":
            (case.job / "dispatch.json").write_bytes(b"{}")
        if problem == "report":
            case.report["content"].update(supported=1, uncertain=0)
            (case.job / "native/report.json").write_text(json.dumps(case.report))
        if problem == "proof":
            (case.job / "native/proof.png").write_bytes(PNG)
        if problem == "content":
            (case.job / "native/content.json").write_bytes(b"{}")
        if problem == "link":
            dwg = case.job / "native/result.dwg"
            try:
                os.link(dwg, case.workspace / "elsewhere.dwg")
            except PermissionError:
                # The Windows sandbox may deny new links even in a pytest temp directory.
                original = Path.stat

                def linked(path, *args, **kwargs):
                    info = original(path, *args, **kwargs)
                    if path == dwg and kwargs.get("follow_symlinks", True):
                        return os.stat_result((*info[:3], 2, *info[4:]))
                    return info

                monkeypatch.setattr(Path, "stat", linked)
        assert case.run()["status"] == "held"
    assert not case.output.exists() and case.replays == 0


@pytest.mark.parametrize(
    "problem",
    [
        "tilt",
        "deskew",
        "flag",
        "budget",
        "stale",
        "unmarked",
        "primary-repeat",
        "primary-spaced",
        "partial",
        "inconsistent",
        "excess",
        "writable",
    ],
)
def test_quarantine_oblique_or_unbound_evidence(case, problem):
    row = case.review["rows"][0]
    if problem == "tilt":
        row["rotation"] = 357
    if problem == "deskew":
        row["deskew"] = 3
    if problem == "flag":
        row["review_only"] = True
    if problem == "budget":
        case.review["oblique_rows"] *= 1440
    if problem == "stale":
        case.review["pixels_sha256"] = "1" * 64
    if problem == "unmarked":
        case.review["oblique_rows"][0]["review_only"] = False
    if problem == "primary-repeat":
        row["kind"] = "repeated_code"
    if problem == "primary-spaced":
        row["kind"] = "spaced_han"
    if problem == "partial":
        case.review["review_attempts"] = 2
    if problem in ("inconsistent", "excess", "writable"):
        case.review.update(
            review_attempts={"inconsistent": 2, "excess": 1441, "writable": 3}[problem],
            code_rows=[dict(review_only=problem != "writable")],
            repeat_rows=[],
        )
    assert case.run()["status"] == "held" and case.replays == 0


@pytest.mark.parametrize(
    "path",
    [
        "native/content.json",
        "native/result.dwg",
        "text-trial/review-only.json",
        "text-trial/{key}.graph.json",
        "text-trial/{key}.receipt.json",
        "text-trial/observations/{key}.json",
        "engine/final/{key}.dxf",
    ],
)
def test_tampered_verification_cannot_publish(case, path, monkeypatch):
    def change(*args):
        (case.job / path.format(key=case.key)).write_bytes(b"changed")
        return case.checks

    monkeypatch.setattr(trial.small_staged, "_verify", change)
    assert case.run()["status"] == "held" and case.replays == 1
    assert not (case.output / "candidate.dxf").exists()


def test_main_stdout_is_one_bounded_status_line(case, monkeypatch, capsys):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "agent_text_trial",
            "--workspace",
            str(case.workspace),
            "--job",
            str(case.job),
            "--source",
            case.source,
        ],
    )
    monkeypatch.setattr(trial, "_models", lambda: print("local startup"))
    trial.main()
    streams = capsys.readouterr()
    assert len(streams.out.splitlines()) == 1
    assert json.loads(streams.out)["status"] == "ready"
    assert "local startup" in streams.err
    assert case.source not in streams.out
