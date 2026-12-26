# 工程图纸联合检查

## P3.30 同源 DXF 的实体与连接联合检查

依据 [#32](https://github.com/codesknight/Cader/issues/32) · [路线](../roadmap.md) · [实施记录](../2026-12-26.md) · [离线检查](../../../cader-mcp/src/cader_mcp/native_netcheck.py) · [合成测试](../../../cader-mcp/tests/test_native_netcheck.py)

比较**已经包含预期改动**的独立目标 DXF 和实际候选副本。两者应保留同一套实体句柄。图纸都要符合另外给定的端口表。这样，错误的目标图即使被原样复制，也无法凭图形一致获得通过。

| 指标 | 基线 | 结果 | 口径与限制 |
|---|---|---|---|
| 正常副本 | 分项核对 | 1/1 通过 | 同源 DXF 两次独立读取，合成双设备、四端口、两网络 |
| 单故障拦截 | 分项核对 | 7/7 拦截 | 错字、符号变形、导线绕行、短接、断线、额外实体、关闭注释层各一例 |
| 两图相同但独立网表冲突 | — | 1/1 拦截 | 两图分别与外部端口期望冲突 |
| 误接与漏接定位 | — | 4 对误接、1 对漏接 | 两个不同的故障样本，计数单位为端口对 |

调用 Python 函数 `check_engineering_target` 时，预先冻结目标图摘要 `target_sha256`、独立 CSV 摘要 `expected_sha256` 和接线参数。CSV 列为 `net,device,pin`。提供导线图层、设备块端口相对坐标、位号属性和必要的接点。将这些期望与待测绘制流程隔离。输出的 `counts` 记录目标实体逐项保留情况，新增实体另计。`network.before` 对应目标图，`network.after` 对应候选图。汇总同时要求实体清单、文字与样式、几何、图块、规范化指纹及电气检查通过。

复现使用带 ezdxf 的 corpus 环境运行 `uv run --project cader-mcp --group corpus pytest -q cader-mcp/tests/test_native_netcheck.py cader-mcp/tests/test_native_connections.py`。本机实测记录在 `.cader/runs/p330-20261226/joint.log`。

独立性由评测组织者保证，摘要只能确认版本。检查覆盖已索引表项和实体、模型空间明示的 LINE 与开放直段 LWPOLYLINE 导线及指定块端口。它不能给全新句柄的重绘图评分，也没有验证实印、真实 DWG 或真实工程网表。`engineering_verified` 保持为假。下一步用独立工程样本验证端口定义与错误定位，再接入受控纠错。
全库离线回归记录在 `.cader/runs/p330-20261226/python-test.log` 和 `.cader/runs/p330-20261226/node-local.log`。

## P3.31 工程符号、局部接线与自动恢复

依据 [#32](https://github.com/codesknight/Cader/issues/32) · [试验方法与限制](../2026-12-26-p331.md) · [设备与接触关系](../../../cader-mcp/src/cader_mcp/native_spans.py) · [离线试验](../../../cader-mcp/src/cader_mcp/span_benchmark.py)

真实 DXF 提供设备块与几何。断线由试验注入，原图留作评分。自动恢复仅限试验副本，不触发生产写入。没有可独立对应的工程网表。

| 指标 | 基线 | 结果 | 口径与限制 |
|---|---|---|---|
| 设备符号匹配 | 隐去实例块名 | 289/370 | 后 300 张中 9 张符合条件。同图块定义匹配，42 歧义、39 未匹配，不能推断电气型号 |
| 直段故障定位和恢复 | 22 处受控断线 | 19/22 | 自动选线，恢复原句柄和两端几何端口。另 3 次无唯一可执行方案 |
| 接触关系复核 | 故障副本 22/22 有变化 | 恢复副本 19/19 一致 | 指定层重复计 6,139 条有向接触，无新增或丢失 |
| 原生指纹 | 22 次注入 | 9/22 完全相同 | 另 10 次端点有浮点偏差，最大约 5.82 × 10⁻¹¹ 图纸单位，3 次未恢复 |
| 文字保护和回滚 | 19 次实际试写 | 26,799/26,799 文字及样式记录一致 | 重复计算同图，19 次逆操作副本复开一致。未重跑 OCR 或打印 |

证据 `.cader/runs/p331-20261226/identify.log`、`.cader/runs/p331-20261226/final/summary.jsonl`、`.cader/runs/p331-20261226/audit.log`。同一图有多轮试验，样本可能来自相近工程，未进行独立跨工程盲测。
