"""Fixed synthetic text sheets for explicit Windows Core Console runs. No external input."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

ROOT = Path(".cader/runs/p316-20261224/cad")
BATCHES = ("pilot", "a", "b", "c")
CHINESE = ("低压配电柜", "断路器", "接触器", "继电器", "电源指示灯", "控制回路")
IDS = ("QF1", "KM12", "KA03", "XT1-02", "SB7", "HL2")
MIXED = ("1号配电箱", "QF2断路器", "KM3接触器", "电压220V", "电流16A", "端子X1-08")
EXTRA = (
    "辅助触点",
    "配电箱",
    "隔离开关",
    "热继电器",
    "直流电源",
    "交流电源",
    "启动按钮",
    "停止按钮",
    "信号灯",
    "电流表",
    "电压表",
    "互感器",
    "熔断器",
    "变压器",
    "指示灯",
    "接地线",
    "联锁开关",
    "母线",
    "电源开关",
    "电源回路",
    "事故照明",
    "配电系统",
    "接线端子",
    "急停按钮",
    "接触器线圈",
    "远程控制",
    "就地控制",
    "故障报警",
    "输入端子",
    "输出端子",
)
FONTS = {
    "CADER": "simhei.ttf",
    "CADER_SONG": "simsun.ttc",
    "CADER_HZ": "simplex.shx",
    "CADER_ISO": "isocp___.ttf",
    "CADER_SIMPLEX": "simplex.shx",
    "CADER_TXT": "txt.shx",
}


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def write_json(path, obj):
    with path.open("x", encoding="utf-8") as out:
        json.dump(obj, out, ensure_ascii=False, allow_nan=False)


def _entries(batch):
    if batch == "pilot":
        for style in ("CADER", "CADER_SONG"):
            for text in CHINESE + IDS + MIXED:
                yield text, style
        for style in ("CADER_HZ", "CADER_ISO", "CADER_SIMPLEX", "CADER_TXT"):
            for text in CHINESE if style == "CADER_HZ" else IDS:
                yield text.replace("-", "") if style == "CADER_TXT" else text, style
        for n in range(48):
            yield (CHINESE + IDS + MIXED)[n % 18], ("CADER", "CADER_SONG")[n % 2]
        return
    prefixes = ("QF", "KM", "KA", "XT", "SB", "HL", "FU", "FR", "QS", "SA", "TA", "TV")
    for n in range(160 if batch == "c" else 180):
        index = n + 360 * ("a", "b", "c").index(batch)
        k = index // 10
        symbol = prefixes[(k + n) % len(prefixes)]
        code = f"{symbol}{(k * 17 + 3 * n) % 100:02}"
        ch = (EXTRA + CHINESE)[(k + 7 * n) % 36]
        slot = n % 10
        if slot < 3:
            yield ch, ("CADER", "CADER_SONG", "CADER_HZ")[slot]
        elif slot < 5:
            suffix = ("断路器", "接触器", "指示灯", "端子", "开关", "回路")[k % 6]
            yield code + suffix, ("CADER", "CADER_SONG")[slot - 3]
        else:
            style = ("CADER_ISO", "CADER_SIMPLEX", "CADER_TXT", "CADER", "CADER_SONG")[slot - 5]
            yield code + (f"-{(index * 3) % 20:02}" if slot in (5, 6, 9) else ""), style
    han = "".join(
        dict.fromkeys(
            "".join(EXTRA + CHINESE)
            + "变频器高压低压进线出线三相四极二次一次并联串联补偿保护装置"
            + "阻容感元件正反转闭锁手动自动分闸合闸红绿黄蓝白黑零地"
            + "消防应急排风水泵动力柜机房照明负载供电切换备用测量仪表显示"
            + "总线信号屏蔽光纤通信接口端口外部内部连接常开常闭主辅触头"
            + "过流短路漏电跳闸复位欠压延时报警按钮整流逆变双向运行状态"
            + "现场远方按钮电缆型号规格编号设备名称电气原理图备注说明"
        )
    )
    ascii_set = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    glyphs = [(ch, style) for ch in han for style in ("CADER", "CADER_SONG", "CADER_HZ")]
    glyphs.extend((ch, style) for ch in ascii_set for style in FONTS if style != "CADER_HZ")
    for n in range(72 * 24):
        yield glyphs[n % len(glyphs)]


def plan(batch):
    if batch not in BATCHES:
        raise ValueError("unknown synthetic batch")
    width, height, cols, rows = {
        "pilot": (4200, 2970, 6, 18),
        "a": (8400, 5940, 12, 30),
        "b": (8400, 5940, 12, 30),
        "c": (8400, 5940, 40, 8),
    }[batch]
    margin = 60
    line_count = rows * cols if batch == "pilot" else rows * cols // 2
    texts = []
    labels = []
    for n, (value, style) in enumerate(_entries(batch)):
        if n < line_count:
            dx, dy = (width - 2 * margin) // cols, (height - 2 * margin) // rows
            x, y = margin + dx * (n % cols), margin + dy * (n // cols)
            padding = 36
        else:
            dx, dy = (width - 2 * margin) // 72, (height // 2 - margin) // 24
            x, y = (
                margin + dx * ((n - line_count) % 72),
                height // 2 + dy * ((n - line_count) // 72),
            )
            padding = 17
        if batch == "pilot":
            h = (48, 42, 40, 36, 28, 22, 18, 14, 12)[n // 12]
            a = 0
        else:
            sizes = {
                "a": (24, 30, 36, 42, 48),
                "b": (10, 12, 14, 16, 18, 20),
                "c": (14, 18, 24, 30, 36, 42),
            }
            h = sizes[batch][(n + n // 10) % len(sizes[batch])]
            a = (90 if (n // 10) % 2 else 270) if batch == "c" else 0
        factor = (0.7, 0.8, 0.9, 1.0, 1.1)[(n + 3 * (n // 10)) % 5]
        if a == 0:
            anchor = [x + padding, -(y + dy // 2 + h // 2)]
        elif a == 90:
            anchor = [x + dx // 2 + h // 2, -(y + dy - padding)]
        else:
            anchor = [x + dx // 2 - h // 2, -(y + padding)]
        texts.append(
            dict(
                type="TEXT",
                layer="SAMPLES",
                style=style,
                value=value,
                at=anchor,
                height=h,
                rotation=a,
                factor=factor,
            )
        )
        labels.append(dict(index=n, window=[x, y, dx, dy]))
    if len(labels) != line_count + (0 if batch == "pilot" else 72 * 24):
        raise ValueError("wrong sample count")
    markers = []
    for x in (30, width - 30):
        for y in (30, height - 30):
            for v, w in [(12, 0), (0, 12)]:
                markers.append(
                    dict(
                        type="LWPOLYLINE",
                        layer="REGISTRATION",
                        points=[[x - v, -(y - w)], [x + v, -(y + w)]],
                        width=3,
                        closed=False,
                    )
                )
    return dict(
        batch=batch, page=[width, height], labels=labels, entities=texts + markers, blocks={}
    )


def _root(batch):
    if batch not in BATCHES:
        raise ValueError("unknown synthetic batch")
    folder = Path.cwd().resolve() / ROOT / batch
    from .font_pack import direct

    for path in (folder, *folder.parents):
        if path == Path.cwd().resolve():
            break
        if path.is_symlink() or (path.exists() and (not direct(path) or not path.is_dir())):
            raise ValueError("indirect output")
    if folder.resolve() != folder or any(c in folder.as_posix() for c in ('"', "\n", "\r")):
        raise ValueError("invalid private output")
    return folder


def _installation():
    import winreg

    with winreg.OpenKey(
        winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Autodesk\AutoCAD\R25.1\ACAD-9101:804"
    ) as handle:
        return Path(winreg.QueryValueEx(handle, "AcadLocation")[0])


def bind(data):
    from .font_delivery import alias, installed_covers
    from .font_pack import current
    from .sheet_fonts import installed_txt

    pack = current()
    txt = installed_txt()
    if not pack or not txt:
        raise ValueError("verified font pack and native TXT required")
    data.update(fonts={alias(pack.fallback): pack.fallback}, txt_sha256=txt[1])
    paths = {}
    for style, name in FONTS.items():
        chars = {r["value"] for r in data["entities"] if r.get("style") == style}
        if not chars:
            raise ValueError("missing style family")
        if name.endswith(".shx"):
            path = _installation() / "Fonts" / name
            if style == "CADER_HZ" and any(
                pack.mask(pack.fallback, value) is None for value in chars
            ):
                raise ValueError("missing BIGFONT coverage")
        else:
            path = Path(os.environ["WINDIR"]) / "Fonts" / name
            if not installed_covers(name, set("".join(chars))):
                raise ValueError("missing native glyphs")
        paths[style] = dict(name=name, sha256=digest(path))
    data["styles"] = paths


def _audit_style(native):
    from .sheet_live import run

    path = (native / "styles.txt").as_posix()
    program = [
        f'(setq out (open "{path}" "w" "utf8"))',
        '(defun field (s) (write-line (if s s "") out))',
        '(defun styleinfo (name / d f) (setq d (tblsearch "STYLE" name) f (cdr (assoc 3 d))) '
        "(field (cdr (assoc 2 d))) (field f) (field (cdr (assoc 4 d))) (field (findfile f)))",
        *(f'(styleinfo "{s}")' for s in FONTS),
        "(close out)",
        f'(setq out (open "{(native / "bounds.txt").as_posix()}" "w" "utf8"))',
        '(setq src (open "created.ids" "r"))',
        "(while (setq h (read-line src)) (setq d (entget (handent h))) "
        '(if (= (cdr (assoc 0 d)) "TEXT") (progn (field h) (setq b (textbox d)) '
        "(foreach p b (field (rtos (car p) 2 8)) (field (rtos (cadr p) 2 8))))))",
        "(close out) (close src)",
    ]
    run(program, native, _installation() / "accoreconsole.exe", "styles", True)


def generate(batch, *, authorize=False):
    if not authorize or os.name != "nt":
        raise ValueError("explicit native permission required on Windows")
    from .sheet_live import execute

    folder = _root(batch)
    data = plan(batch)
    bind(data)
    folder.mkdir(parents=True, exist_ok=False)
    source = folder / "synthetic.cad.json"
    write_json(source, data)
    native = folder / "native"
    result = execute(source, page=data["page"], expected_sha=digest(source), target=native)
    if not result["ok"] or result["dwg_sha256"] != digest(native / "result.dwg"):
        raise ValueError("unverified native drawing")
    _audit_style(native)
    if result["dwg_sha256"] != digest(native / "result.dwg"):
        raise ValueError("changed after style inspection")
    from .sheet_feedback import raster

    raster(native, "proof", data["page"])
    write_json(
        folder / "receipts.json",
        {
            name: digest(native / name)
            for name in (
                "proof.pdf",
                "proof.png",
                "readback.txt",
                "created.ids",
                "styles.txt",
                "bounds.txt",
                "report.json",
                "result.dwg",
            )
        },
    )
    print(json.dumps(dict(batch=batch, count=len(data["labels"]), reopened=True)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", choices=BATCHES)
    parser.add_argument("--authorize-write", required=True, action="store_true")
    args = parser.parse_args()
    generate(args.batch, authorize=args.authorize_write)
