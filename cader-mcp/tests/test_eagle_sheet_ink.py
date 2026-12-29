from importlib import import_module
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    for name in ("ezdxf", "pdfplumber", "pypdfium2", "numpy"):
        pytest.importorskip(name)
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return import_module("eagle_sheet_ink")


@pytest.fixture
def tips():
    end = (28.5, 30.5)
    return tuple(
        ((end[0] + x, end[1] + y), end) for x, y in ((0.84, 0), (-0.84, 0), (0, 1.32), (0, -1.32))
    )


def pages(api, tips, k):
    np = api.np
    box = api._viewport(tips, k)
    shape = ((box[3] - box[1]) * k, (box[2] - box[0]) * k)
    old = np.full(shape, 255, dtype=np.uint8)
    new = old.copy()
    j, i = np.indices((4 * k, 4 * k)) + 14 * k
    x, y = api._centers(j, i, box, k)
    mask = np.minimum(abs(x - 28.5), abs(y - 30.5)) < 0.34
    mask &= (abs(x - 28.5) < 0.84) & (abs(y - 30.5) < 1.32)
    new[j[mask], i[mask]] = 0
    return old, new, new.copy(), old.copy()


@pytest.mark.parametrize("k", [16, 32])
def test_exclusive_pixels_are_counted_in_each_arm(api, tips, k):
    data = pages(api, tips, k)
    result = api._diff(data, tips, k)
    assert result["dpi"] == k * 72 and not result["full_page"]
    assert min(result["exclusive_pixels_per_arm"]) > 0
    assert result["changed_pixels"] == int((data[1] == 0).sum())


@pytest.mark.parametrize("k", [1, 2])
def test_page_axes_and_far_corner(api, tips, k):
    np = api.np
    old = np.full((842 * k, 1191 * k), 255, dtype=np.uint8)
    new = old.copy()
    new[int((842 - 30.5) * k), int(28.5 * k)] = 10
    report = api._diff((old, new, new, old), tips, k)
    assert report["full_page"] and report["changed_pixels"] == 1
    new[0, -1] = 254
    with pytest.raises(ValueError):
        api._diff((old, new, new, old), tips, k)


@pytest.mark.parametrize("idx", range(4))
def test_reopen_undo_and_control_equality(api, tips, idx):
    data = pages(api, tips, 32)
    data[idx][-1, 0] = 1
    with pytest.raises(ValueError):
        api._diff(data, tips, 32)


@pytest.mark.parametrize(
    "mode", ["lost", "faint", "lighter", "far", "none", "full", "size", "type"]
)
def test_reject_shared_errors_and_missing_interior(api, tips, mode):
    old, new, *_ = pages(api, tips, 32)
    if mode == "lost":
        new[:, 16 * 32 :] = 255
    elif mode == "faint":
        new[new == 0] = 1
    elif mode == "lighter":
        old[0, 0] = 0
    elif mode == "far":
        new[10, 10] = 254
    elif mode == "none":
        old = new
    elif mode == "full":
        new.fill(0)
    elif mode == "size":
        new = new[:-1]
    else:
        new = new.astype(float)
    with pytest.raises(ValueError):
        api._diff((old, new, new, old), tips, 32)


def test_bounded_views_and_axis_only(api, tips):
    assert api._viewport(tips, 1) == (0, 0, 1191, 842)
    assert api._viewport(tips, 32) == (12, 14, 44, 46)
    for args in ((tips, 8), ((((0, 0), (1, 1)),), 32)):
        with pytest.raises(ValueError):
            api._viewport(*args)
    for p in (((1, 1), (2, 2)), ((1, 1), (1, 1))):
        with pytest.raises(ValueError):
            api._span(0, 0, p)


@pytest.mark.parametrize("why", ["duplicate", "parse", "text", "marks"])
def test_no_rendering_on_incomplete_evidence(api, tips, monkeypatch, why):
    def fail(*args, **kwargs):
        pytest.fail("premature render")

    monkeypatch.setattr(api, "_raster", fail)
    proofs = [api.Proof(b"private", b"", str(i), str(i)) for i in range(4)]
    if why == "duplicate":
        proofs[-1] = proofs[0]
        monkeypatch.setattr(api.wires, "compare", fail)
    elif why in ("marks", "text"):
        monkeypatch.setattr(api.wires, "compare", lambda *a, **kw: {})
        monkeypatch.setattr(api.wires, "tips", lambda *a, **kw: tips)
        if why == "text":
            monkeypatch.setattr(api.marks, "compare", lambda *a, **kw: {})
            monkeypatch.setattr(api.labels, "inspect", lambda *a, **kw: kw["native_sha256"])
    with pytest.raises(ValueError, match="^unverified sheet ink$"):
        api.inspect(*proofs, moves=(), font=b"", font_sha256="")
