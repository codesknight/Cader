# 截图结果的严格 JSON 兼容性（BUG194 / #20）

需求来自原始大图的真实模型、真实 AutoCAD 联合回归，继续使用用户批准的累计 128M tokens 和 12 月 1 日 23:00:48 截止时间；不重置原起点或既有用量。

## 已证实的现象与证据边界

attempt60 完成多次完整源窗及局部高清评审后，一次 `export_current_view` 返回被 DSH 拒绝：`INVALID_TOOL_OUTPUT / value is not lossless JSON`。Cader 保守记录为 unknown 并冻结，未重发截图。原连接 `get_execution_status` 随后返回同一实例、文档、请求的 succeeded/completed 回执，打印、恢复和清理均有 Native ACK；该只读查询没有解除旧屏障。导出的 PNG 和原审计都保留。

MCP 原 `capture.plain()` 使用 `round(value, 9)`，对微小负浮点数及负零产生 `-0.0`。Python JSON 保留负零，DSH 的严格 JSON 快照明确拒绝负零。独立真实 stdio + DSH fixture 复现完全相同的错误；正零通过且连接仍可用。本次被拒绝的原完整响应未持久化，不能据此宣称已逐字段证明本次线上响应究竟哪处不合法；负零为已证实的协议缺陷，与实际故障吻合。不能用重放旧截图来补证。

## 修复

在独立 AutoCAD-MCP 工作分支复用 `capture.plain()`：保留既有九位小数精度，只把已经舍入为零的数规范为正零。非零负数仍保留符号，NaN/Infinity 仍拒绝；不弱化 DSH 校验，不用 JSON round-trip 静默抹去其它非法值。MCP 的 plot-paper、layout 前后快照均复用该函数。接口、权限和工具数量没有变化。

Cader 增加实际 MCP stdio 和 DSH 输出管线回归：字面量负零必须被拒绝，规范正零必须完整传到调用方。测试使用独立协议 fixture，未调用付费模型或 AutoCAD，不能作为整图通过证据。旧 owner 无法安全加载新代码；保持其连接及冻结窗口，另做只读 Native 对账，不通过改写旧 unknown 记录或删除屏障恢复。

## 实际检查

- Cader：`pnpm typecheck`、`pnpm test` **1006/1006**、`pnpm smoke` 通过；新增 stdio fixture 通过。
- MCP：工作树 `PYTHONPATH=src`，`python -m pytest -q` **395 passed / 34 skipped**；新增九项覆盖负零、舍入成零、非零及非有限数。定向 **28 passed**。未启用 `--cad-integration`。
- 首次 MCP 定向命令漏设工作树 PYTHONPATH，导入了旧安装目录并发生模块缺失；修正路径后重跑上述结果。首次 Cader 定向命令错误使用仓库未安装的 tsx；改用 Node 原生类型剥离后通过。保留这些环境失败。
- 真实任务：本轮累计 **105,419,589 tokens / 3152 model steps / round35**；35 窗口、全局和最终 DWG 尚未全部通过。不得把若干局部 pass 当整图成功，也不把本轮未通过归因于余额不足。

私有原始证据位于 `.cader/runs/whole-sheet-20261127/attempt-60/`：原执行账本、`original-status-*.json`、PNG、任务状态以及只读 Native 观察。完整原图、历史屏障及未保存窗口不提交 Git。
