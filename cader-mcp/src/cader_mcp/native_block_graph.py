"""Read-only block reference observations after a truncated binary DXFOUT.

Never reconstruct a document from a prefix. Read only enough metadata to
identify the failing INSERT and ask AutoCAD about it on a fresh source copy.
"""

import math
import re
from collections import Counter, defaultdict, deque

from .sheet_font_inventory import direct

HANDLE = re.compile("[0-9A-F]{1,16}")


class UnsupportedAudit(ValueError):
    """The native audit format or locale is not established."""


def commands(folder, focus):
    # Only ASCII handles and fixed class names enter the diagnostic. Block names
    # remain in the native process and are never evaluated as code.
    with (folder / "focus.txt").open("x", encoding="ascii") as out:
        for key in ("owner", "block", "insert"):
            h = focus[key]
            if not HANDLE.fullmatch(h):
                raise ValueError("invalid block observation handle")
            out.write(h + "\n")
    return [
        f'(setq cbf (open "{(folder / "blocks.txt").as_posix()}" "w"))',
        '(write-line (getvar "DWGNAME") cbf)',
        "(defun cb-read (e / z) (if (and e (not (vl-catch-all-error-p "
        "(setq z (vl-catch-all-apply 'entget (list e)))))) z))",
        '(defun cb-h (d) (if (assoc 5 d) (cdr (assoc 5 d)) "-"))',
        "(defun cb-owner (d) (cb-h (cb-read (cdr (assoc 330 d)))))",
        '(defun cb-id (d) (if (= (cdr (assoc 0 d)) "BLOCK_RECORD") (cb-h d) (cb-owner d)))',
        "(defun cb-kind (d / k) (setq k (cdr (assoc 0 d))) "
        '(cond ((not d) "UNREADABLE") '
        '((member k \'("BLOCK_RECORD" "BLOCK" "ENDBLK" "INSERT" "DIMENSION")) k) '
        '(T "OTHER")))',
        "(defun cb-target (d / n b) (setq n (cdr (assoc 2 d))) "
        '(cond ((not n) "MISSING") ((= n "") "EMPTY") '
        '((setq b (cb-read (tblobjname "BLOCK" n))) (cb-id b)) (T "UNRESOLVED")))',
        "(defun cb-status (a / v) (setq v (vl-catch-all-apply 'entget a)) "
        '(cond ((vl-catch-all-error-p v) "ERROR") ((null v) "NIL") (T "READABLE")))',
        "(defun cb-focus (h / e d) (setq e (handent h) d (cb-read e)) "
        '(write-line (strcat "F:" h ":" (if e (cb-kind d) "NOT_FOUND") ":" '
        '(cb-h d) ":" (cb-owner d) ":" (cb-target d)) cbf))',
        f'(setq cbi (open "{(folder / "focus.txt").as_posix()}" "r"))',
        "(progn (repeat 2 (cb-focus (read-line cbi))) (setq cbh (read-line cbi)) "
        "(cb-focus cbh) (setq cbfailed (handent cbh)) (close cbi) (princ))",
        '(defun cb-ref (scope d) (write-line (strcat scope ":" (cb-owner d) ":" '
        '(cb-h d) ":" (cb-kind d) ":" (cb-target d)) cbf))',
        "(defun cb-walk (b / key d e first n state) "
        '(setq d (cb-read (tblobjname "BLOCK" (cdr (assoc 2 b)))) key (cb-id d) '
        'e (cdr (assoc -2 b)) first (cb-read e) n 0 state "END") '
        '(write-line (strcat "B:" key ":" (cb-h d) ":" (cb-h first) ":" (cb-kind first)) cbf) '
        "(while (and e (< n 250000)) (setq d (cb-read e)) "
        '(cond ((not d) (write-line (strcat "U:" key ":" '
        '(if (equal e cbfailed) "FOCUS" "OTHER") ":" (cb-status (list e)) ":" '
        '(cb-status (list e \'("*")))) cbf) '
        '(setq n (1+ n) state "UNREADABLE" e (vl-catch-all-apply \'entnext (list e))) '
        '(if (vl-catch-all-error-p e) (setq e nil state "BROKEN_CHAIN"))) '
        '((= (cdr (assoc 0 d)) "ENDBLK") (setq e nil)) '
        '(T (if (member (cdr (assoc 0 d)) \'("INSERT" "DIMENSION")) (cb-ref "I" d)) '
        "(setq n (1+ n) e (entnext e))))) "
        '(write-line (strcat "Z:" key ":" (itoa n) ":" (if e "LIMIT" state)) cbf))',
        '(progn (setq cbb (tblnext "BLOCK" T)) (while cbb (cb-walk cbb) '
        '(setq cbb (tblnext "BLOCK"))) (princ))',
        '(progn (setq cbs (ssget "_X" \'((0 . "INSERT,DIMENSION"))) cbi 0) '
        "(if cbs (repeat (sslength cbs) (setq cbd (cb-read (ssname cbs (float cbi)))) "
        '(cb-ref (if (= (cdr (assoc 410 cbd)) "Model") "M" "P") cbd) '
        "(setq cbi (1+ cbi)))) (princ))",
        '(defun cb-align (d k) (if (assoc k d) (itoa (cdr (assoc k d))) "0"))',
        '(progn (setq cbs (ssget "_X" \'((410 . "Model") (0 . "TEXT"))) cbi 0) '
        "(if cbs (repeat (sslength cbs) (setq cbd (cb-read (ssname cbs (float cbi)))) "
        '(write-line (strcat "T:" (cb-h cbd) ":" (cb-align cbd 72) ":" '
        '(cb-align cbd 73) ":" (cpoint (cdr (assoc 11 cbd)))) cbf) '
        '(setq cbi (1+ cbi)))) (write-line "END" cbf) (close cbf) (princ))',
        f'(setq cba (open "{(folder / "audit.txt").as_posix()}" "w"))',
        '(defun cb-mode () (write-line (strcat (getvar "DWGNAME") ":" '
        '(itoa (getvar "DBMOD")) ":" (itoa (getvar "CMDACTIVE"))) cba))',
        "(cb-mode)",
        "_.AUDIT",
        "_No",
        '(progn (cb-mode) (write-line "END" cba) (close cba) (princ))',
    ]


def _trace(references, owner):
    """Breadth first via readable references only. Never infer a missing target."""
    parents = defaultdict(list)
    for ref in references:
        parents[ref["target"]].append(ref)
    queue = deque([owner])
    reached = {owner}
    links, roots = [], []
    while queue:
        node = queue.popleft()
        for ref in parents[node]:
            links.append(ref["handle"])
            if ref["scope"] != "I":
                roots.append(ref["handle"])
            elif ref["owner"] not in reached:
                reached.add(ref["owner"])
                queue.append(ref["owner"])
    return dict(definitions=sorted(reached), links=links, layout_instances=roots)


def _inspect(lines, focus, model):
    records = focus["records"]
    owner, block, insert = (focus[k] for k in ("owner", "block", "insert"))
    if (
        lines[0].lower() != "source.dwg"
        or lines[-1] != "END"
        or lines[1].split(":")[:4] != ["F", owner, "BLOCK_RECORD", owner]
        or lines[2].split(":")[:5] != ["F", block, "BLOCK", block, owner]
        or lines[3] != f"F:{insert}:UNREADABLE:-:-:MISSING"
    ):
        raise ValueError("unbound failed block reference")
    current = None
    nodes, labels = {}, {}
    references, unknown = [], []
    seen = set()
    for line in lines[4:-1]:
        code, *parts = line.split(":")
        if code == "B":
            key, begin, _, _ = parts
            if (
                current
                or records.get(key) is not False
                or key in nodes
                or not HANDLE.fullmatch(begin)
                or (key == owner and begin != block)
            ):
                raise ValueError("invalid definition")
            current = key
        elif code == "Z":
            key, count, state = parts
            if key != current or state not in ("END", "UNREADABLE") or not count.isdigit():
                raise ValueError("incomplete definition traversal")
            nodes[key] = dict(visited=int(count), status=state)
            current = None
        elif code == "U":
            key, origin, plain, extended = parts
            if key != current or origin not in ("FOCUS", "OTHER"):
                raise ValueError("conflicting unreadable entity")
            if plain != "NIL" or extended != "NIL":
                raise ValueError("unconfirmed unreadable entity")
            unknown.append((key, origin))
        elif code == "T":
            h, ha, va, pt = parts
            point = [float(v) for v in pt.split(",")] if pt else None
            if (
                current
                or h in labels
                or int(ha) not in range(6)
                or int(va) not in range(4)
                or (point is not None and (len(point) != 3 or not all(map(math.isfinite, point))))
            ):
                raise ValueError("invalid text anchor")
            labels[h] = dict(halign=int(ha), valign=int(va), group11=point)
        elif code in ("I", "M", "P"):
            key, h, kind, target = parts
            if (
                current != (key if code == "I" else None)
                or records.get(key) != (code != "I")
                or kind not in ("INSERT", "DIMENSION")
                or not HANDLE.fullmatch(h)
                or h in seen
                or h == insert
                or records.get(target) is not False
            ):
                raise ValueError("invalid reference binding")
            seen.add(h)
            references.append(dict(scope=code, owner=key, handle=h, kind=kind, target=target))
        else:
            raise ValueError("unexpected block observation")
    missing = Counter(key for key, _ in unknown)
    accounted = Counter(ref["owner"] for ref in references if ref["scope"] == "I")
    accounted.update(missing)
    if (
        current
        or set(nodes) != {key for key, layout in records.items() if not layout}
        or any(v["visited"] < accounted[key] for key, v in nodes.items())
        or {key for key, v in nodes.items() if v["status"] != "END"} != set(missing)
        or [key for key, reason in unknown if reason == "FOCUS"] != [owner]
        or set(labels) != {r["handle"] for r in model if r["type"] == "TEXT"}
        or {v["handle"] for v in references if v["scope"] == "M" and v["kind"] == "INSERT"}
        != {r["handle"] for r in model if r["type"] == "INSERT"}
    ):
        raise ValueError("incomplete block observations")
    return dict(
        definitions=nodes,
        unreadable_by_definition=dict(missing),
        references=references,
        reverse=_trace(references, owner),
        model_text_alignment=labels,
    )


_AUDIT_MARKERS = re.compile(r"AcDb[A-Za-z0-9_]+[ \t]*\(|BTR Id invalid|未修复|已修复|共发现|已删除")


def _audit_window(console, focus, initial):
    # Bind one no-fix operation. The native command echo also identifies the
    # probe that wrote the mode file. Never mix bare and echoed delimiters.
    console = console.replace("\r\n", "\n")
    start = re.search(r"(?m)^(命令: )?_\.AUDIT\n", console)
    end = re.search(r"(?m)^(命令: )?_\.QUIT$", console)
    if (
        not start
        or not end
        or end.start() <= start.end()
        or start[1] != end[1]
        or console.count("_.AUDIT") != 1
        or console.count("_.QUIT") != 1
        or _AUDIT_MARKERS.search(console, 0, start.start())
        or _AUDIT_MARKERS.search(console, end.end())
    ):
        raise ValueError("unbound audit interval")
    body = console[start.end() : end.start()].strip("\n")
    echoed = bool(start[1])
    answer = "是否更正检测到的任何错误？[是(Y)/否(N)] <N>: _No" if echoed else "_No"
    if (
        "\x00" in body
        or "\r" in body
        or console.count("_No", start.end()) != 1
        or console.find("_Yes", start.end()) >= 0
        or "_." in body
        or body.partition("\n")[0] != answer
    ):
        raise ValueError("unconfirmed no-fix audit")
    if "共发现" not in body and "已删除" not in body:
        raise UnsupportedAudit("unsupported native audit format")
    if echoed:
        mode, stream = ("cb", "cba") if "block" in focus else ("ni", "nia")
        opening = console[: start.start()].rstrip("\n").rsplit("\n", 2)[-2:]
        close = f'命令: (progn ({mode}-mode) (write-line "END" {stream}) (close {stream}) (princ))'
        body, _, last = body.rpartition("\n")
        if opening != [f"命令: ({mode}-mode)", f'"{initial}"'] or last != close:
            raise ValueError("unbound audit mode commands")
    elif "命令:" in console:
        raise ValueError("mixed audit delimiters")
    totals = re.search(
        r"\n共发现 ([1-9][0-9]*) 个错误，已修复 0 个\n+已删除 0 个对象\Z", body.rstrip("\n")
    )
    if not totals or "命令:" in body:
        raise ValueError("unconfirmed audit totals")
    return iter(body[: totals.start()].split("\n")[1:]), int(totals[1]), echoed


def _audit_references(rows, errors, echoed):
    # Native progress can share a line with the next object. A diagnosis
    # never transfers to a different object or to another class of object.
    failed, roles = set(), {}
    observed = 0
    for row in rows:
        if not _AUDIT_MARKERS.search(row):
            continue
        event = re.fullmatch(
            r"(?:阶段 [12] 已核查 [1-9][0-9]* +个对象)?"
            r"(AcDb[A-Za-z0-9_]+)\(([1-9A-Fa-f][0-9A-Fa-f]{0,15})\)(?: +(\S.*))?",
            row,
        )
        if not event:
            raise ValueError("ambiguous audit diagnosis")
        kind, handle, message = event.groups()
        key = handle.upper()
        if roles.setdefault(key, kind) != kind:
            raise ValueError("inconsistent audit object type")
        if kind == "AcDbBlockReference":
            if not echoed and message is None:
                message = next(rows, "").lstrip(" ")
            if message != "BTR Id invalid" or key in failed:
                raise ValueError("unverified block diagnosis")
            failed.add(key)
        elif not message or _AUDIT_MARKERS.search(message):
            raise ValueError("ambiguous audit diagnosis")
        if echoed:
            obj, _, status = next(rows, "").partition(" ")
            if obj != f"{kind}({handle})" or status.lstrip(" ") != "未修复。":
                raise ValueError("unbound audit status")
        observed += 1
    # Bare summaries can omit unrelated diagnostics. A full native echo
    # must account for each reported error, including repeated hatches.
    if observed > errors or (echoed and observed != errors):
        raise ValueError("inconsistent audit totals")
    return sorted(failed)


def _audit(modes, console, focus):
    if len(modes) != 3 or modes[-1] != "END":
        raise ValueError("missing end of audit")
    values = []
    for line in modes[:2]:
        source, modified, active = line.split(":")
        if source.lower() != "source.dwg" or active != "4" or not modified.isdigit():
            raise ValueError("unbound audit")
        values.append(int(modified))
    rows, errors, echoed = _audit_window(console, focus, modes[0])
    failed = _audit_references(rows, errors, echoed)
    if focus["insert"] not in failed:
        raise ValueError("audit does not confirm failed reference")
    return dict(
        errors=errors,
        repaired=0,
        erased=0,
        invalid_block_references=failed,
        dbmod=values,
    )


def observe(folder, focus, model):
    for name in ("audit.txt", "blocks.txt", "console.log", "focus.txt"):
        path = folder / name
        if not direct(path) or not path.is_file() or not 0 < path.stat().st_size <= 128 * 1024**2:
            raise ValueError("invalid block survey")
    if (folder / "focus.txt").read_text("ascii").splitlines() != [
        focus[key] for key in ("owner", "block", "insert")
    ]:
        raise ValueError("different block survey")
    result = _inspect((folder / "blocks.txt").read_text("ascii").splitlines(), focus, model)
    result["audit"] = _audit(
        (folder / "audit.txt").read_text("ascii").splitlines(),
        (folder / "console.log").read_text("utf-16le"),
        focus,
    )
    return result
