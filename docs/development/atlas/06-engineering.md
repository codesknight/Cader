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
