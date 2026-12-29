"""One registered six-terminal sheet against two separately bound TEXT panels.

The host binds the first serialization, its semantic roles and the readback
to the same stage, and provides the registered local TXT font. Damaged and
clean sheets with different wires can have indistinguishable labels. No
path lookup or repair. A matching displacement cannot establish the font
used by the host, ink bounds or print quality.
"""

from collections import Counter, defaultdict
from dataclasses import replace
from itertools import combinations
from math import dist

import eagle_native_chain as chain
import eagle_panel_text as panels
from cader_mcp.native_dimstyle import _one, _require
from eagle_native_text import _fields, _style

_SHIFT_TOL = 1e-12


def _panels(a, b, advances):
    from eagle_text_advance import _compare

    for panel in (a, b):
        _require(
            type(panel) is panels.Panel
            and type(panel.roles) is dict
            and len(panel.roles) == 119
        )
    a = replace(a, roles=a.roles.copy())
    b = replace(b, roles=b.roles.copy())
    panels.compare(a, b)
    observed = []
    for panel in (a, b):
        labels = panels._capture(panel)
        sections = chain._binary_sections(panel.native, panel.native_sha256)
        checked = sum(
            _compare(row, advances)
            for name in ("BLOCKS", "ENTITIES")
            for row in sections[name]
            if row[0][1] == "TEXT"
        )
        _require(checked == 102)
        observed.append(labels)
    return observed


def _inventory(sections, native):
    """Require exactly one supported insertion for every named definition."""
    identity = chain._inventory(sections, native)
    model, names, members, count = identity
    _require(count == len(names) == 176 and len(members) == 934)
    transforms = {}
    for row in sections["ENTITIES"]:
        if row[0][1] != "INSERT":
            continue
        d = _fields(row)
        key = names[d[2]]
        _require(key not in transforms and d[8] == "DEVICE" and d[30] == 0)
        _require(abs(d[10]) <= 1e6 and abs(d[20]) <= 1e6)
        transforms[key] = (d.get(50, 0), d.get(41, 1)), (d[10], d[20])
    _require({orientation for orientation, _ in transforms.values()} == panels._TURNS)

    # A nonzero block base would invalidate the affine transformation used
    # below. Preserve the physical boundaries and local order of all labels.
    boundaries = []
    for row in sections["BLOCKS"]:
        kind = row[0][1]
        if kind not in ("BLOCK", "ENDBLK"):
            continue
        owner = _one(row, 330)
        if owner not in transforms:
            continue
        fields = (0, 5, 330, 100, 8, 100)
        if kind == "BLOCK":
            fields += (2, 70, 10, 20, 30, 3, 1)
            _require(all(chain._number(_one(row, k)) == 0 for k in (70, 10, 20, 30)))
            _require(_one(row, 1) == "")
        marker = "AcDbBlockBegin" if kind == "BLOCK" else "AcDbBlockEnd"
        _require(chain._codes(row) == fields and row[3] == (100, "AcDbEntity"))
        _require(row[4] == (8, "0") and row[5] == (100, marker))
        boundaries.append((kind, owner, _one(row, 5)))
    _require(len(boundaries) == 352)

    labels = []
    by_space = Counter()
    for section, rows in sections.items():
        for row in rows:
            if row[0][1] != "TEXT":
                continue
            owner = _one(row, 330)
            _require(
                (section == "ENTITIES" and owner == model)
                or (section == "BLOCKS" and owner in transforms)
            )
            by_space[section] += 1
            labels.append(row)
    _require(by_space == {"ENTITIES": 340, "BLOCKS": 208})
    tables = sections["TABLES"]
    return (
        (identity, boundaries, _style(tables), panels._layers(tables)),
        transforms,
        labels,
    )


def _review(source, native, roles, controls, advances):
    from eagle_text_advance import _compare

    first, transforms, inputs = _inventory(source, False)
    saved, exported, reads = _inventory(native, True)
    _require(first == saved and transforms == exported)
    _require({_one(row, 5) for row in inputs} == roles.keys())
    a, b = controls
    groups = defaultdict(list)
    font_checks = 0
    positions = []
    for input_row, output_row in zip(inputs, reads, strict=True):
        # _measure checks the raw 10/11 convention, the effective anchor
        # in local and world coordinates, and the transformed orientation.
        key, item = panels._measure(input_row, output_row, roles, transforms)
        _require(key in a and key in b)
        checked = _compare(output_row, advances)
        _require(checked == (item.shift is not None))
        if checked:
            # Compare raw native 10 minus native 11, even on a repeat.
            # Using the source anchor in that subtraction changes rounding.
            for reference in (a[key], b[key], *groups[key]):
                _require(dist(item.shift, reference.shift) <= _SHIFT_TOL)
            font_checks += 1
        groups[key].append(item)
        positions.append(item.world)
    _require(groups.keys() == a.keys() == b.keys())
    _require(all(dist(x, y) > panels._TOL for x, y in combinations(positions, 2)))

    # Panel A selected the first occurrence and B the last in each group.
    # LEFT is calibrated by role only; intermediate strings must still match
    # their own source record, but have no measurable advance.
    for key, items in groups.items():
        _require(items[0].text == a[key].text and items[-1].text == b[key].text)
        if key.align != panels._LEFT:
            _require(dist(a[key].shift, b[key].shift) <= _SHIFT_TOL)
    left = {k: len(rows) for k, rows in groups.items() if k.align == panels._LEFT}
    derived = {k: len(rows) for k, rows in groups.items() if k not in left}
    omitted = sum(n for k, n in left.items() if k.explicit)
    _require(len(left) == 17 and sum(left.values()) == 416 and omitted == 228)
    _require(sum(n for k, n in left.items() if k.explicit and k.angle == 90) == 64)
    _require(len(derived) == 102 and sum(derived.values()) == font_checks == 132)
    # Thirty extra occurrences form 72 within-key pairs. A fixed total and
    # singleton count alone would also accept a redistribution of repeats.
    _require(Counter(derived.values()) == {1: 90, 2: 4, 3: 5, 5: 1, 6: 1, 8: 1})
    return {
        "texts": len(inputs),
        "model_texts": sum(len(v) for k, v in groups.items() if k.transform is None),
        "block_texts": sum(
            len(v) for k, v in groups.items() if k.transform is not None
        ),
        "left": sum(left.values()),
        "left_omitted_11": omitted,
        "left_keys": len(left),
        "derived": sum(derived.values()),
        "derived_keys": len(derived),
        "repeated": sum(n - 1 for n in derived.values()),
        "font_checks": font_checks,
        "contexts": len({axis for axis, _ in transforms.values()}),
        "host_font_verified": False,
        "glyph_width_verified": False,
        "engineering_verified": False,
        "write_authorized": False,
    }


def inspect(
    source: bytes,
    native: bytes,
    *,
    source_sha256: str,
    native_sha256: str,
    roles: dict[str, str],
    a: panels.Panel,
    b: panels.Panel,
    font: bytes,
    font_sha256: str,
) -> dict:
    """Return only aggregate observations, or reject the entire comparison."""
    try:
        from eagle_text_advance import _advances, _bound

        _bound(source, source_sha256, chain.base._LIMIT)
        _bound(native, native_sha256, chain.base._LIMIT)
        _require(type(roles) is dict and len(roles) == 548)
        roles = roles.copy()
        _require(all(type(k) is str and type(v) is str for k, v in roles.items()))
        advances = _advances(font, font_sha256)
        controls = _panels(a, b, advances)
        return _review(
            chain._ascii_sections(source),
            chain._binary_sections(native, native_sha256),
            roles,
            controls,
            advances,
        )
    except Exception:  # noqa: BLE001 - raw parser errors can contain text or font data
        raise ValueError("unverified sheet text") from None
