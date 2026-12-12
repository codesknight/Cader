# 真实检查点恢复超时与原连接保留

REQ-053 / BUG127 / [#20](https://github.com/codesknight/Cader/issues/20)，协同 MCP PR49。

## attempt19 实际结果

明确人工新基线授权后，Cader69390bf＋MCP1866b07通过生产入口发起一次fork_checkpoint。原请求 `2a87ec7a-f0d5-4b8d-927f-54f52f0eee0a`，backend `3b137c949f4445e491075bcb6afc297d`，独立测试AutoCAD PID5468，原驱动PID14368。本轮启动前没有AutoCAD，专用实例启动空图已核查并关闭，未触碰用户实例。

执行审计实际记录180050ms后`Request timed out`，没有成功回执。一次性claim存在，新独占目录和工作DWG存在，但这些事实不能证明完整Native/映射校验已经完成。Cader将结果保留为unknown并持久化屏障；没有派发模型或绘图，没有第二次消费grant，没有清除屏障。

测试驱动的初始恢复catch写完故障后进入finally.dispose，原Python backend不再存在，失去原journal；独立CAD host和AutoCAD仍在。不能把该现场称为已恢复、进程都退出或已经对账。已修改未来测试驱动：初始恢复失败后保留owner等待明确原请求查询/保全退出指令；本次已加载旧驱动，不会因改磁盘文件自动修好。

旧202项保护文件hash未变，加入本轮只读比较/审批及旧失败等，扩展216项。保留原DWG、全部失败、claim及屏障。工作副本当时被AutoCAD打开，PowerShell Get-FileHash遇共享拒绝；不填写不存在的副本hash，不把“无法读hash”猜成文件损坏。

## 配置与传输补修

原MCP调用统一等待上限180秒适用于普通操作，却不足以表达大图严格快照/恢复的生命周期等待。新增可选`checkpoint_timeout_ms`（1000..1800000ms），仅作用于显式 `execute_observed_operation` 的 `fork_checkpoint` / `get_checkpoint_snapshot`。

DSH原MCP插件仍复用同一连接、原序列工具及原请求；插件外层允许配置的生命周期预算，adapter每次调用通过独立AbortSignal仍执行对应预算。普通绘图/查询继续用`tool_timeout_ms`，不继承长等待；缺省时行为和原上限不变。达到任一截止仍不代表未执行，不重放，不自动解除屏障。此配置不是后台持久任务、状态进度接口或跨backend journal保证。

## 给 MCP 的实际协同缺口

目前成功实机组件回归不代表可在180秒CLI链路完成。建议在现有journal上提供不依赖Native操作结束的原请求进度查询，说明同步fork的预期时长/预算；优先提供有界提交和pending回执再查询同一请求的方式，而非客户端一直持有长HTTP/stdio请求。claim应保留请求关联和已确认阶段；重启查无journal时不能用claim存在猜测Native未执行或自动重放。

独立只读核查完成：单次严格 Native 快照129.406秒，3014实体全部字段与已批准基线一致，Saved=true，原文件hash未变，零CAD写入、零模型调用。生产fork需要两次快照，这说明普通180秒预算不足；没有测得原请求各内部阶段的精确时长。新观察不是原MCP回执，不伪补历史ACK。用户明确批准封存本次副作用后新建恢复；批准、旧unknown/claim/副本和新保全清单单独留存，不接管该副本、不改旧屏障。

## 测试

`pnpm typecheck`通过；`pnpm test`484/484通过；`pnpm smoke`通过（DSH组件，非真实模型/CAD）。新增真实stdio延迟fixture验证两种检查点操作获得独立等待、普通查询仍短等待、取消后连接仍可调用、配置上下限与缺省兼容。初次fixture输出换行转义错误使初始化超时，修复后还需对DSH新增server/discover探测返回标准-32601以进入legacy initialize；两项均已补齐，旧失败日志保留。最终真实恢复和CI另记。

私有证据：`.cader/runs/source-worklist-20261127/restore-timeout19.json`、`reviewed-grants19/`，及`.cader/runs/whole-sheet-20261127/attempt-19/driver-failure.json`和执行审计。新模型续绘、最终整图和DWG验收仍未完成。
