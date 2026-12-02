# 标签查询拒绝的有界反馈

关联[Issue20](https://github.com/codesknight/Cader/issues/20)，BUG233。来源为原始大图真实91：Main查询完整局部框后收到`SOURCE_LABEL_GROUP_CAPACITY_OR_INCOMPLETE`，随后退出该组；此前技能补充已由实际Main加载，仍不足以消除程序反馈缺口。

只读复现同一查询的容量阶段，实际70条包含路径、514顶点，超过63条上限。`sourceLabelGroup`原错误cause已有计数，工具包装却丢失，且空组和超容量使用同码。旧失败和原执行证据完整保留，未把容量复现当作完整组准入或原图字值批准。

复用原组查询、错误cause及现有定位入口，增加白名单`membership_diagnostic`（计数、原63/4096上限、空组/路径超量/顶点超量原因）。仅当前实际具备定位工具时提供`next_readonly_action`，参数为空，继续使用当前修复区域；不附加源值、不创建子组、不扩大权限或范围、不丢路径，不执行CAD。子组仍须完整查询、独立双源读取及原Native/Patch/视觉/窗口/全图/DWG检查。未经验证的cause及额外属性不反射给模型。

测试包括实际组拒绝的0/70/4097三种边界、状态不变、非法cause隔离，以及真实DSH+Scheduler组件的空组拒绝反馈进入下一模型请求、正常重查仍走完整迁移与验收。组件中的源、模型和Native为确定性fixture，不能代替真实回归。

Node24 / pnpm11.28.5实际执行：`pnpm typecheck`；`node --test dist/tests/unit/source-label-query-feedback.test.js dist/tests/unit/source-label-harness.test.js`，68/68；`pnpm test`，1485/1485、0skip；`pnpm smoke`通过（组件fixture，realModelEvaluated/cadEvaluated/fullAppProfileEvaluated=false）。初版把旧scope外重试当空组，新增provider断言触发该测试失败，旧日志保留；修正为合法修复区内实际空隙的新scenario后通过，不改变旧scope拒绝或产品门。没有Python/MCP产品修改，不重复其本地检查。原始日志在私有bug233-typecheck-final/targeted-final/tests/smoke中。CI待推送后核对。

旧91继续原运行时代码，不安全热更新；实机接入仅能在已确认操作安全保存后，按既有授权与严格快照另建受控副本，不重放旧操作。原35窗口/全局/DWG仍未通过。
