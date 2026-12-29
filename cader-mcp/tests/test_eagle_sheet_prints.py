"""Synthetic registrations and in-memory PDF pages. No CAD or private files."""

import importlib
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_eagle_sheet_cycle import export, sha


@pytest.fixture
def api(monkeypatch):
    for name in ("ezdxf", "numpy", "pdfplumber", "pypdfium2"):
        pytest.importorskip(name)
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_sheet_prints")


@pytest.fixture
def case(api):
    saved = tuple(export(api.cycle, i) for i in range(4))
    fresh = tuple(export(api.cycle, i, timer=1) for i in range(4))
    pdfs = tuple(b"%PDF-1.7\n" + str(i).encode() * 64 + b"\n%%EOF" for i in range(4))
    records = tuple(
        {
            "stage": stage,
            "plot": {
                "source_sha256": saved[i].dwg_sha256,
                "sha256": sha(pdfs[i]),
                "window": [-140, -60, 220, 190],
                "paper_mm": [420, 297],
                "review_only": True,
                "monochrome": True,
            },
            "sheet": {
                "dwg_sha256": None,
                "dxf_sha256": fresh[i].native_sha256,
                "entities": 2541,
                "text_entities": 724,
            },
            "insunits": 4,
            "warnings": [],
        }
        for i, stage in enumerate(("damaged", "clean", "fixed", "undo"))
    )
    return dict(
        saved=saved,
        fresh=fresh,
        pdfs=pdfs,
        records=records,
        moves=tuple(range(4)),
        font=b"font",
        font_sha256=sha(b"font"),
    )


def test_joins_only_the_print_rereads_in_order_and_returns_counts(api, case, monkeypatch):
    saved, fresh, pdfs = case["saved"], case["fresh"], case["pdfs"]
    pairs = []
    pages = []
    monkeypatch.setattr(api.cycle, "_versions", lambda group: pairs.append(group))
    monkeypatch.setattr(api, "_reread", lambda a, b: pairs.append((a, b)) or 2)
    monkeypatch.setattr(api, "_paper", lambda pdf: pages.append(pdf) or len(pages))

    def ink(*proofs, **options):
        assert pairs == [saved, *zip(saved, fresh, strict=True)]
        assert pages == list(pdfs)
        assert options == {k: case[k] for k in ("moves", "font", "font_sha256")}
        for p, e, pdf in zip(proofs, fresh, pdfs, strict=True):
            assert p == api.Proof(e.native, pdf, e.native_sha256, sha(pdf))
        return {"review_only": True}

    monkeypatch.setattr(api.ink, "inspect", ink)
    assert api.inspect(**case) == {
        "ink": {"review_only": True},
        "registered_prints": 4,
        "repeated_timer_fields": [2] * 4,
        "review_only": True,
        "write_authorized": False,
        "complete_database": False,
        "physical_continuity_verified": False,
        "engineering_verified": False,
    }


def _decline_before_decode(api, case, monkeypatch):
    def premature(*args, **kwargs):
        pytest.fail("unbound evidence reached a decoder")

    monkeypatch.setattr(api.cycle, "_versions", premature)
    monkeypatch.setattr(api, "_paper", premature)
    monkeypatch.setattr(api.ink, "inspect", premature)
    with pytest.raises(ValueError, match="^unverified registered sheet prints$"):
        api.inspect(**case)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("stage", "undo"),
        ("insunits", 4.0),
        ("warnings", ["unexpected"]),
        ("plot.source_sha256", "stale"),
        ("plot.sha256", "stale"),
        ("plot.window", [-140.0, -60, 220, 190]),
        ("plot.window", [-141, -60, 220, 190]),
        ("plot.paper_mm", [420.0, 297]),
        ("plot.paper_mm", [297, 420]),
        ("plot.monochrome", 1),
        ("plot.review_only", False),
        ("plot.file", "private"),
        ("sheet.entities", 2541.0),
        ("sheet.text_entities", 723),
        ("sheet.dwg_sha256", "different"),
        ("sheet.dxf_sha256", "stale"),
        ("unknown", None),
    ],
)
def test_exact_projection_and_field_types(api, case, monkeypatch, field, value):
    item = case["records"][2]
    obj, dot, key = field.partition(".")
    if dot:
        item[obj][key] = value
    else:
        item[obj] = value
    _decline_before_decode(api, case, monkeypatch)


@pytest.mark.parametrize("group", ["saved", "fresh", "pdfs", "records", "moves"])
@pytest.mark.parametrize("change", ["truncated", "extra", "list"])
def test_fixed_scope(api, case, monkeypatch, group, change):
    data = case[group]
    case[group] = {"truncated": data[:-1], "extra": data + data[:1], "list": list(data)}[change]
    _decline_before_decode(api, case, monkeypatch)


@pytest.mark.parametrize(
    "change",
    [
        "saved",
        "fresh",
        "pdfs",
        "records",
        "reused_pdf",
        "saved_as_fresh",
        "wrong_source",
        "different_survey",
        "rebound_survey",
        "pdf_header",
        "pdf_trailer",
        "pdf_type",
        "native_bytes",
        "saved_bytes",
        "dispatch",
        "receipt",
        "font",
    ],
)
def test_wrong_stage_or_rebound_subset(api, case, monkeypatch, change):
    record = case["records"][0]
    fresh = case["fresh"][0]
    if change in ("saved", "fresh", "pdfs", "records"):
        case[change] = case[change][::-1]
    elif change in ("reused_pdf", "pdf_header", "pdf_trailer", "pdf_type"):
        pdf = case["pdfs"][0]
        blob = {
            "reused_pdf": case["pdfs"][3],
            "pdf_header": b"x" + pdf,
            "pdf_trailer": pdf + b"x",
            "pdf_type": bytearray(pdf),
        }[change]
        case["pdfs"] = (blob, *case["pdfs"][1:])
        record["plot"]["sha256"] = sha(blob)
    elif change == "saved_bytes":
        case["saved"] = (replace(case["saved"][0], native=b"changed"), *case["saved"][1:])
    elif change == "dispatch":
        fresh.dispatch["operation"] = "PLOT"
    elif change == "receipt":
        fresh.receipt["original_unchanged"] = 1
    elif change == "font":
        case["font"] = b"changed"
    else:
        if change == "saved_as_fresh":
            fresh = case["saved"][0]
        elif change == "wrong_source":
            fresh = export(api.cycle, 8, timer=1)
        elif change == "native_bytes":
            fresh = replace(fresh, native=b"changed")
        else:
            fresh = export(api.cycle, 0, timer=1, survey=b"other")
            if change == "rebound_survey":
                case["saved"] = (export(api.cycle, 0, survey=b"other"), *case["saved"][1:])
        case["fresh"] = (fresh, *case["fresh"][1:])
        record["sheet"]["dxf_sha256"] = fresh.native_sha256
    _decline_before_decode(api, case, monkeypatch)


@pytest.mark.parametrize(
    "change",
    ["none", "timers", "paper", "survey", "owner", "lookup", "layout", "inventory", "window"],
)
def test_reread_binding_uses_the_loaded_model(api, case, monkeypatch, change):
    before, after = case["saved"][0], case["fresh"][0]

    class Layout(list):
        is_alive = True

    model, paper = Layout(), Layout()
    db = {}
    for layout, key in ((model, "A001"), (paper, "A002")):
        layout.layout_key = key
        layout.block_record = db[key] = SimpleNamespace(is_any_layout=True)
    survey = ["source.dwg"]
    for kind, count in after.receipt["native_top_level"].items():
        for _ in range(count):
            handle = f"{len(model) + 1:X}"
            db[handle] = SimpleNamespace(
                dxf=SimpleNamespace(handle=handle, owner=model.layout_key),
                is_alive=True,
                dxftype=lambda k=kind: k,
            )
            model.append(db[handle])
            survey.append(f"{handle}:{kind}")
    if change == "survey":
        survey[1] = survey[2]
    if change == "paper":
        paper.append(model.pop())
    if change == "owner":
        model[0].dxf.owner = paper.layout_key
    if change == "lookup":
        db["1"] = model[1]
    if change == "layout":
        paper.layout_key = model.layout_key
    doc = SimpleNamespace(modelspace=lambda: model, layouts=[model, paper], units=4, entitydb=db)
    after = replace(after, survey="\r\n".join([*survey, "END", ""]).encode("ascii"))

    def repeat(left, right, mode):
        assert (left, right, mode) == (before, after, "repeat")
        return 0 if change == "timers" else 2

    info = {} if change == "inventory" else after.receipt["database"]
    monkeypatch.setattr(api.cycle, "_drawing", lambda _: doc)
    monkeypatch.setattr(api.cycle, "_relation", repeat)
    monkeypatch.setattr(api, "_inventory", lambda _: info)
    monkeypatch.setattr(api.replay, "_covers_model", lambda d, w: change != "window")
    monkeypatch.setattr(api.delta, "capture", lambda d: d)
    monkeypatch.setattr(api.delta, "compare", lambda a, b, m: 0)
    if change == "none":
        assert api._reread(before, after) == 2
    else:
        with pytest.raises(ValueError):
            api._reread(before, after)


def _pdf(color, page=b"", created=b"D:20240229080001", changed=None):
    """A standalone vector rectangle with a real cross-reference table."""
    marks = color + b" 10 10 30 30 re f"
    parts = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        b"<< /Type /Page /Parent 2 0 R /Resources <<>> /MediaBox [0 0 1191 842] "
        + page
        + b" /Contents 4 0 R >>",
        b"<< /Length %d >>\nstream\n" % len(marks) + marks + b"\nendstream",
        b"<< /CreationDate (%s) /ModDate (%s) >>" % (created, changed or created),
    ]
    data = b"%PDF-1.4\n"
    entries = b"xref\n0 6\n0000000000 65535 f \n"
    for i, part in enumerate(parts, 1):
        entries += b"%010d 00000 n \n" % len(data)
        data += b"%d 0 obj\n" % i + part + b"\nendobj\n"
    return (
        data
        + entries
        + b"trailer\n<< /Size 6 /Root 1 0 R /Info 5 0 R >>\nstartxref\n%d\n%%%%EOF" % len(data)
    )


def test_real_in_memory_rgb_blank_and_page_controls(api):
    assert api._paper(_pdf(b"0 g")).day == 29
    for bad in (
        _pdf(b"1 g"),
        _pdf(b"1 0 0 rg"),
        _pdf(b"0 g", b"/Rotate 90"),
        _pdf(b"0 g", b"/CropBox [1 1 1190 841]"),
        _pdf(b"0 g", created=b"D:20230229080001"),
        _pdf(b"0 g", created=b"D:20240229080001Z"),
        _pdf(b"0 g", changed=b"D:20240229080002"),
    ):
        with pytest.raises(ValueError):
            api._paper(bad)


def test_pdf_engines_must_agree_even_when_both_dates_match_within_each(api):
    reader = SimpleNamespace(get_metadata_value=lambda key: "D:20240229080002")
    with pytest.raises(ValueError):
        api._stamp(_pdf(b"0 g"), reader)


@pytest.mark.parametrize("times", [(1, 2, 2, 4), (4, 3, 2, 1), (1, 3, 2, 4)])
def test_same_ink_stale_print_order_cannot_reach_ink_review(api, case, monkeypatch, times):
    monkeypatch.setattr(api.cycle, "_versions", lambda group: None)
    monkeypatch.setattr(api, "_reread", lambda a, b: 2)
    monkeypatch.setattr(api, "_paper", lambda pdf: times[case["pdfs"].index(pdf)])
    monkeypatch.setattr(api.ink, "inspect", lambda *a, **kw: pytest.fail("unbound print order"))
    with pytest.raises(ValueError, match="^unverified registered sheet prints$"):
        api.inspect(**case)
