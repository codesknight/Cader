"""Compare two local indexes for the same font bundle. Never copy or emit font bytes."""

from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from itertools import zip_longest

from .font_index import VERSION, _binding, _read, _shx
from .sheet_bigfont import BigFont


def _results(index, identity):
    with closing(_read(index)) as db:
        if db.execute("SELECT identity,version FROM bundle").fetchone() != (identity, VERSION):
            raise ValueError("different bundle or index version")
        yield from db.execute(
            "SELECT digest,kind,face,status,ranges FROM faces ORDER BY digest,face"
        )


def compare(pack, baseline):
    """Recheck newly discovered candidates, including concurrent requests to cached readers."""
    identity = _binding(pack)
    current = pack.path.with_suffix(".index.sqlite")
    counts = Counter()
    kinds = defaultdict(Counter)
    probes = defaultdict(Counter)
    changes = defaultdict(Counter)
    missed = defaultdict(Counter)
    prior = _results(baseline, identity)
    latest = _results(current, identity)
    with closing(prior), closing(latest), ThreadPoolExecutor(max_workers=4) as pool:
        for old, new in zip_longest(prior, latest):
            if old is None or new is None or old[:3] != new[:3]:
                raise ValueError("identity mismatch")
            digest, kind, _, state, _ = new
            if pack.objects[digest]["kind"] != kind:
                raise ValueError("object mismatch")
            counts["entries"] += 1
            if old[3] == "indexed":
                counts["prior_indexed"] += 1
                counts["prior_changed"] += old != new
            if old[3] == state:
                continue
            changes[kind][old[3] + "_to_" + state] += 1
            if state != "indexed" or kind not in ("shapes", "bigfont"):
                continue
            if kind == "bigfont":
                encoding = BigFont(pack.raw(digest), legacy=True).encoding
                label = "bigfont_" + encoding
                text = "電氣回路" if encoding == "big5" else "电气回路"
            else:
                label = "shapes_ascii"
                text = "QF12"
            expected = pack.mask(digest, text)
            if expected is None:
                if not set(map(ord, text)) <= _shx(pack.raw(digest), kind):
                    missed[kind]["no_key"] += 1
                elif any(pack.mask(digest, ch) is None for ch in text):
                    missed[kind]["no_glyph"] += 1
                else:
                    missed[kind]["combined"] += 1
            kinds[kind]["added"] += 1
            kinds[kind]["rendered"] += expected is not None
            probes[label]["added"] += 1
            probes[label]["rendered"] += expected is not None
            counts["parallel_checks"] += 4
            for actual in pool.map(lambda key: pack.mask(*key), [(digest, text)] * 4):
                if expected is None:
                    counts["parallel_differences"] += actual is not None
                else:
                    counts["parallel_differences"] += int(
                        actual is None
                        or actual.shape != expected.shape
                        or actual.tobytes() != expected.tobytes()
                    )
    if identity != _binding(pack):
        raise ValueError("bundle changed")
    return dict(
        counts=counts,
        changes=dict(changes),
        by_kind=dict(kinds),
        probes=dict(probes),
        missed=dict(missed),
    )
