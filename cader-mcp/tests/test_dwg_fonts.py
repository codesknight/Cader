"""No Windows registry, CAD process or user fonts are required by these tests."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from cader_mcp import dwg_fonts as job
from cader_mcp import dwg_repair as repair
from cader_mcp.dwg_snapshot import Style, parse
from cader_mcp.font_pack import sha

BIG = sha(b"chinese")
OTHER = sha(b"named")
LATIN = sha(b"alphabet")
DEFAULT = repair.alias(BIG)


class Pack:
    objects = {BIG: {"kind": "bigfont"}, OTHER: {"kind": "bigfont"}, LATIN: {"kind": "shapes"}}
    fallback = BIG

    def matches(self, name):
        return {
            "known.shx": [OTHER],
            "both.shx": [BIG, OTHER],
            "simplex.shx": [LATIN],
            DEFAULT: [BIG],
        }.get(name, [])

    def mask(self, digest, text):
        if digest == LATIN and text.isascii() or digest in (BIG, OTHER) and text == "电":
            return True

    def raw(self, digest):
        assert digest == BIG
        return b"chinese"


@pytest.fixture
def drawing(tmp_path):
    file = tmp_path / "snapshot.txt"
    file.write_text(
        "result.dwg\nS\nAF\nSample\n\nlost.shx\n0\nE\n1F\nTEXT\nobject\nSample\nQF电\nEND\n",
        encoding="utf8",
    )
    return parse(file)


def build(drawing, **changes):
    drawing.styles["AF"] = replace(drawing.styles["AF"], **changes)
    return repair.plan(drawing, Pack(), {"txt.shx", "simplex.shx"}, lambda *_: None)


def test_bigfont_fallback_and_default_primary(drawing, tmp_path):
    p = build(drawing)
    assert p.status == {"AF": "substitute"} and p.missing == 1
    assert p.expected["AF"] == Style("Sample", "txt.shx", DEFAULT, 0)
    code = "\n".join(repair.edit_forms(drawing, p))
    assert DEFAULT in code and "QF电" not in code and "lost.shx" not in code
    assert code.count("QSAVE") == 1
    assert "findfile" in "\n".join(repair.font_checks(p))
    (tmp_path / DEFAULT).write_bytes(b"chinese")
    (tmp_path / "font-check.txt").write_text(DEFAULT + "\n")
    after = replace(drawing, styles=p.expected)
    repair.validate(drawing, after, p, tmp_path)
    for changed in [drawing, replace(after, objects={}), replace(after, labels={})]:
        with pytest.raises(ValueError, match="beyond planned"):
            repair.validate(drawing, changed, p, tmp_path)
    (tmp_path / DEFAULT).write_bytes(b"changed")
    with pytest.raises(ValueError, match="wrong font"):
        repair.validate(drawing, after, p, tmp_path)


@pytest.mark.parametrize(
    ("big", "expected"),
    [
        ("known.shx", "restored_review_encoding"),
        ("both.shx", "conflict_review"),
        ("../missing.shx", "external_path"),
        ("nul.shx", "external_path"),
        ('bad"font.shx', "external_path"),
    ],
)
def test_preserve_or_abstain(drawing, big, expected):
    p = build(drawing, big=big)
    assert p.status["AF"] == expected
    if big == "known.shx":
        assert p.expected["AF"].big == repair.alias(OTHER)
    else:
        assert not p.changes and not p.companions


def test_skip_external_styles_and_missing_glyphs(drawing):
    assert build(drawing, flags=16).status["AF"] == "manual_style"
    assert build(drawing, flags=0, primary="missing.ttf").status["AF"] == "outline_review"
    drawing.labels["1F"] = ("MTEXT", "Sample", r"\fFont;QF")
    assert build(drawing).status["AF"] == "manual_style"
    drawing.labels["1F"] = ("TEXT", "Sample", "气")
    p = build(drawing, primary="txt.shx")
    assert p.status["AF"] == "missing_glyph" and not p.changes


def test_known_sibling_must_match_bytes(tmp_path, drawing):
    file = tmp_path / DEFAULT
    drawing.styles["AF"] = Style("Sample", "txt.shx", DEFAULT, 0)
    file.write_bytes(b"chinese")

    def get():
        return repair.plan(drawing, Pack(), {"txt.shx"}, repair.sibling_lookup(tmp_path))

    p = get()
    assert p.missing == 0 and not p.changes and p.companions == {DEFAULT: BIG}
    file.write_bytes(b"other")
    assert get().status["AF"] == "conflict_review"


def test_primary_match_must_also_cover_non_ascii(drawing, monkeypatch):
    monkeypatch.setattr(Pack, "matches", lambda self, name: [LATIN])
    p = build(drawing, primary="latin.shx", big="")
    assert p.expected["AF"].big == DEFAULT
    assert p.status["AF"] == "substitute"
    drawing.labels["1F"] = ("TEXT", "Sample", "QF气")
    assert build(drawing).status["AF"] == "missing_glyph"


def test_script_requires_fixed_operands(drawing):
    p = build(drawing)
    p.probe = '1")'
    with pytest.raises(ValueError, match="editable"):
        repair.edit_forms(drawing, p)
    p.probe = "1F"
    p.changes["AF"] = replace(p.expected["AF"], big="unknown.shx")
    with pytest.raises(ValueError, match="unsafe"):
        repair.edit_forms(drawing, p)


@pytest.mark.parametrize(
    "fragment",
    [
        "wrong.dwg\n",
        "result.dwg\nS\n1\n",
        "result.dwg\nS\n1\ns\n\n\n0\nE\n1\n",
        "result.dwg\nE\nbad!\n",
    ],
)
def test_incomplete_or_ambiguous_snapshot(tmp_path, fragment):
    file = tmp_path / "test"
    file.write_text(fragment)
    with pytest.raises(ValueError):
        parse(file)


def test_bad_header_is_rejected_before_cad(tmp_path):
    source = tmp_path / "bad.dwg"
    source.write_bytes(b"x" * 80)
    with pytest.raises(ValueError, match="unsupported"):
        job.stage(source)


@pytest.mark.parametrize("mode", ["audit", "repair", "unknown", "drift"])
def test_real_copy_fake_console(monkeypatch, tmp_path, drawing, mode):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("WINDIR", str(tmp_path))
    fonts = tmp_path / "Fonts"
    fonts.mkdir()
    (fonts / "txt.shx").touch()
    original = tmp_path / "original.dwg"
    content = b"AC1018" + bytes(110)
    original.write_bytes(content)
    drawing.labels["1F"] = ("MTEXT", "Sample", "电")
    expected = build(drawing)
    monkeypatch.setattr(job, "current", Pack)
    monkeypatch.setattr(job, "console_path", lambda: tmp_path / "accoreconsole.exe")
    calls = []

    def read(folder, console, phase, checks=()):
        calls.append(phase)
        target = folder / "result.dwg"
        if phase == "before":
            assert target != original and target.read_bytes() == content
            if mode == "drift":
                target.write_bytes(b"changed")
            return drawing
        assert phase == "reopen" and checks
        (folder / "font-check.txt").write_text(DEFAULT + "\n")
        return replace(drawing, styles=expected.expected)

    def save(forms, folder, console, phase, authorized):
        assert authorized and (folder / "save-dispatch.json").is_file()
        assert "MTEXT" in "\n".join(forms)
        calls.append(phase)
        if mode == "unknown":
            raise TimeoutError
        (folder / "result.dwg").write_bytes(b"AC1032" + bytes(90))
        (folder / "created.txt").write_text("RESULT.DWG")

    monkeypatch.setattr(job, "inspect", read)
    monkeypatch.setattr(job, "run", save)
    if mode in ("unknown", "drift"):
        with pytest.raises(TimeoutError if mode == "unknown" else ValueError):
            job.process(original, True)
        assert calls == (["before", "apply"] if mode == "unknown" else ["before"])
    else:
        result = job.process(original, mode == "repair")
        assert result["ok"] and not result["visual_verified"]
        assert result["reopened"] == (mode == "repair")
        assert calls == (["before", "apply", "reopen"] if mode == "repair" else ["before"])
    folder = next(Path(".cader/runs").iterdir())
    assert json.loads((folder / "audit.json").read_bytes())["style_status"] == {"AF": "substitute"}
    assert original.read_bytes() == content
    assert (folder / "save-dispatch.json").exists() == (mode in ("repair", "unknown"))
    assert (folder / "report.json").exists() == (mode in ("repair", "audit"))
