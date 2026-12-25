"""Single-sheet evidence only. Synthetic glyphs and no installed AutoCAD requirement."""

import copy
import hashlib
import json

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")
sf = pytest.importorskip("cader_mcp.small_font_adapt")
probe = pytest.importorskip("cader_mcp.small_font_adapt_probe")


def symbol(letter):
    lines = {
        "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
        "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
        "C": ["01111", "10000", "10000", "10000", "10000", "10000", "01111"],
        "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    }[letter]
    return np.kron(np.array([list(row) for row in lines], np.uint8), np.ones((2, 2), np.uint8))


def examples(items, angle=0):
    gray = np.full((len(items) * 45, 90), 255, np.uint8)
    rows = []
    for i, case in enumerate(items):
        word, base, alt = case if isinstance(case, tuple) else (case, case, case)
        image = np.rot90(
            np.hstack([np.pad(symbol(s), ((0, 0), (1, 1))) for s in word]), angle // 90
        )
        h, w = image.shape
        y = i * 45
        gray[y : y + h, :w] = 255 - image * 255
        confident = not isinstance(case, tuple)
        rows.append(
            dict(
                box=[0, y, w, y + h],
                rotation=angle,
                binary=[base, 0.99 if confident else 0.51],
                grayscale=[alt, 0.99 if confident else 0.62],
            )
        )
    return gray, rows


@pytest.mark.parametrize("angle", [0, 90, 180, 270])
def test_same_sheet_only_and_original_evidence_retained(angle):
    gray, rows = examples(["AC", ("AC", "AT", "AC")], angle)
    original = copy.deepcopy(rows)
    report = sf.adapt(gray, rows)
    assert rows == original and report["seed_words"] == 1
    a, b = report["readings"]
    assert a["route"] == "baseline" and b["route"] == "word" and b["text"] == "AC"
    assert b["witnesses"] == [0]
    assert sf.adapt(gray, rows[1:])["readings"] == [{"route": "baseline", "text": "AT"}]


def test_reuse_individual_character_across_words():
    gray, rows = examples(["AC", ("TC", "TB", "TC")])
    proposal = sf.adapt(gray, rows)["readings"][1]
    assert proposal["route"] == "glyph" and proposal["text"] == "TC"
    assert proposal["witnesses"] == [0]


def test_no_self_support_or_repeated_vote_on_one_instance():
    gray, rows = examples(["AC", ("AC", "", "")])
    proposal = sf.adapt(gray, [rows[0]] * 3 + [rows[1]])["readings"][-1]
    assert not proposal["text"]
    rows[1]["box"] = rows[0]["box"]
    rows[1]["grayscale"] = ["AC", 0.88]
    assert not sf.adapt(gray, rows)["readings"][-1]["text"]


def test_unreadable_character_needs_independent_sources():
    gray, rows = examples(["AC", "TC", ("C", "", "")])
    proposal = sf.adapt(gray, rows)["readings"][2]
    assert proposal["route"] == "glyph" and proposal["text"] == "C"
    assert proposal["witnesses"] == [0, 1]


def test_typeface_decision_requires_distinct_agreement(monkeypatch):
    gray, rows = examples(["AC", "TA", "CC", ("BB", "BX", "BB")])

    def fit(image, text, styles=None):
        return [
            dict(style=s, score=(0.88 if s == "face1" and text != "BX" else 0.67), factor=1.0)
            for s in styles or ("face1", "face2")
        ]

    monkeypatch.setattr(sf, "fit", fit)
    report = sf.adapt(gray, rows)
    assert report["profiles"][0]["distinct"] == 3
    assert report["readings"][-1]["route"] == "typeface"
    assert report["readings"][-1]["text"] == "BB"
    assert not sf.adapt(gray, rows[1:])["profiles"]


def test_disagreement_retains_initial(monkeypatch):
    gray, rows = examples(["AC", ("AC", "AT", "AC")])
    monkeypatch.setattr(sf, "_typeface", lambda *args: dict(text="TC", route="typeface"))
    last = sf.adapt(gray, rows)["readings"][-1]
    assert last["text"] == "AT" and last["conflict"]


def test_invalid_window_rejected():
    gray, rows = examples(["AC"])
    rows[0]["box"][0] = -1
    with pytest.raises(ValueError, match="window"):
        sf.adapt(gray, rows)


def test_predict_without_reference_and_reject_post_freeze_changes(tmp_path):
    gray, rows = examples(["AC", ("AC", "AT", "AC")])
    raw = cv2.imencode(".png", gray)[1].tobytes()
    digest = hashlib.sha256(raw).hexdigest()
    key = "B" + digest[:12]
    source = dict(id=key, sha256=digest)
    inputs = tmp_path / "inputs"
    ocr = tmp_path / "ocr"
    dest = tmp_path / "frozen"
    inputs.mkdir()
    ocr.mkdir()
    (inputs / (key + ".png")).write_bytes(raw)
    (inputs / "manifest.jsonl").write_text(json.dumps(source))
    (ocr / (key + ".json")).write_text(json.dumps(dict(source=source, rows=rows)))
    assert probe.predict(inputs, ocr, dest) == dict(pages=1, frozen=True)
    output = dest / (key + ".json")
    assert json.loads(output.read_bytes())["readings"][1]["text"] == "AC"
    output.write_bytes(b"{}")
    pytest.importorskip("ezdxf")
    with pytest.raises(ValueError, match="changed OCR or predictions"):
        probe.score(tmp_path, ocr, dest)


def test_score_ignores_text_when_pairing_and_reports_both_regressions_and_gains():
    pytest.importorskip("ezdxf")
    _, rows = examples(["AC", ("AC", "AT", "AC")])
    reference = dict(
        transform=[1, 0, 0],
        labels=[dict(height=12, anchor=[0, -y], rotation=0, value="AC") for y in (0, 45, 45)],
    )
    data = dict(
        seed_words=1,
        seed_glyphs=2,
        profiles=[],
        readings=[dict(text=t, route="word") for t in ("AT", "AC")],
    )
    report = probe.measure(reference, rows, data)
    assert report["reference"] == 3 and report["paired"] == 2
    assert report["loss"] == report["gain"] == 1
    assert report["binary_exact"] == report["adapted_exact"] == 1
