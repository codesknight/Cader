# BUG131：保存回执进入动态上下文导致超限

REQ-053 / [Issue #20](https://github.com/codesknight/Cader/issues/20)，Milestone 3。用户要求保留原图与未知操作证据，继续原始大图完整真实模型/AutoCAD验收。

## 已证实问题

真实 attempt21 已恢复并重新核查原3014实体，再自主补绘605项，3619项独立源/Native检查通过，1项文字经source-only双TARGET澄清后尚未派发。待验DWG已保存并经P1只读重开读回，0 unknown。再次续跑在最后1项绘制前报 CONTEXT_WINDOW_EXCEEDED。

动态 Available 对 operations 仅留最后8条，却用 rest 原样保留全部 file_operations。query_verification_entities 的 execution_receipt.file_result.items 包含整图实体数据，约3.9MB，被反复注入主模型。该问题是工程上下文边界缺失，不是模型无法画图或CAD写屏障。

## 修复

新增 modelExecutionState 白名单投影：保留绑定、冻结、恢复资格、计数、文件hash和文件验证状态，操作最多8条，文件操作最多3条，只传回执身份及状态，禁止整图file_result进入动态上下文。长诊断和ID预览有界，并明确预览不完整，不能作为恢复/重放依据。ExecutionSession完整facts、原回执及不可变账本不修改。

健康、恢复和原回执状态工具复用同一模型边界；Harness内部查询和审计仍保留完整证据。独立视觉worker本就不接收该执行状态，未改视觉通过标准，也未删源/Native验证。

## 实测

Node24.9.0：pnpm typecheck、pnpm test（503/503）、pnpm smoke（DSH组件fixture）通过。新增3项测试包含真实DSH请求装配及3620项巨量文件回执、冻结/绑定/恢复资格保留、证据不变与ID预览不伪完整。

真实MainAgent使用原3619项执行facts，动态上下文投影后请求成功，6869 reported tokens、0工具、0CAD。完整facts 4,835,114 bytes，投影13,061 bytes。仅验证模型状态请求，不是原图最终验收；原图仍3619 verified +1 accepted。

原owner仍加载旧模块，不能把磁盘build当作热更新。已只读采集并严格核对3619项完整Native检查点，134328ms，原DWG hash不变、Saved=true、源ID集合完全相同。用户明确批准从该检查点另建恢复；已封存6项关键证据摘要，结束专用writer38636，核验两张专用文档均Saved后Quit专用CAD40496（0 Save调用），旧文件/账本/锁均保留。独立MCP新grant保留原预算和旧失败；修复版真实完整续绘与全图验收尚未通过。

## 私有证据

`.cader/runs/whole-sheet-20261127/attempt-21/operator-pause-2.json`、该run的quality与原执行账本、`context-projection-proof21/report.json`。私有文字/图形/模型完整响应不提交。
