# 原任务连接丢失时的恢复预检

REQ-053 / BUG125 / [#20](https://github.com/codesknight/Cader/issues/20)。用户要求继续真实整图验收，本轮先检查运行现场，未启动下一次从空图重画。

## 事实与限制

attempt18旧writer PID345176已不在进程列表，当前没有观测到AutoCAD进程。console没有退出异常；最后执行审计为query_entities请求准备，最后模型事件为单轮预算交接。仅这些事实不能确认是内存不足、用户关闭CAD、测试宿主退出或其他进程生命周期原因。原quality停在1321 verified、32 accepted、1 uncertain、2266 pending，1324确认操作/0未知。该账本不是当前CAD仍在运行的证据。

所有202份保护基线文件hash相同。attempt17已保存待验DWG630383字节，SHA256 `640f55145281acb2f2a0d5e9f12f18f5662d331da39976c78358f03ecc493c19`；文件头、字节数、hash与只读验证副本再次一致。先前新鲜Native核对3014实体。此次没有AutoCAD进程，因此没有新的Native/视觉复验，不能称整图通过。

原18质量文件、旧锁、运行轨迹、17失败快照及源标注新证据均未修改；源刷新未导入失去owner的旧任务。未删锁、未自动重连、未派发新写入或付费模型调用。

## 代码变更

`qualityContinuationBlock`在CLI进入任务runner之前核对原本地连接、scratch、Native instance/document、冻结和unknown。`/quality resume`与自然语言继续均复用它。失去原owner返回`ORIGINAL_TASK_CONNECTION_LOST`及该任务已有待验文件（若有）；不先装配模型、MCP重连或生成新的绘图计划。

预检不等于Native验收；同一owner仍须Scheduler新鲜读回及完整hash/账本校验。Native身份比较逐字段，不依赖JSON属性顺序。可靠恢复完成的截图失败仍可沿原机制处理；未恢复截图和unknown继续阻断。尚未创建图纸的规划任务不误判成原图丢失。

跨进程恢复仍缺少MCP受控工作副本/实体映射入口，已形成[协同契约](../contracts/2026-11-28-checkpoint-fork-proposal.md)。它不是已实现功能，当前不能仅通过重启安全恢复旧图写权。

## 验证

实际命令：`pnpm typecheck`、`pnpm test`、`pnpm smoke`；结果见本轮测试日志。新增原连接/文档/实例改变、unknown/frozen、只读安全截图恢复和Native字段顺序反例，实际InteractiveSession两条继续路径断言零runner调用、原质量字节不变、连接不更换。第一次fixture错误地假定初始连接ID为null，改为比较实际原ID；原失败日志保留。

私有现场审计：`.cader/runs/source-worklist-20261127/environment-loss18.json`，包括旧writer状态、最后只读请求、202项保全结果和待验文件指纹。CI及最终测试数量在完成后更新。原始整图任务仍未验收，不因本轮代码修复关闭Issue。
