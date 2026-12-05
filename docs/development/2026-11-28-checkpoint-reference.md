# 恢复后的参考图边界与来源持久化

REQ-053 / BUG128 / [#20](https://github.com/codesknight/Cader/issues/20)。原图、旧DWG、unknown及一次性claim均保留。

## 已证实的问题

用户批准封存attempt19副作用后，仅关闭其专用已保存实例。关闭后副本hash与原保存DWG一致；224项保护文件逐一校验。attempt20测试驱动误读expectation19，MCP以完整`failed_before_dispatch`回执拒绝旧grant，Native动作为空、无屏障；该失败保留，修正驱动后使用未消费的grant20，没有重放旧请求。

attempt21通过Cader生产`restoreReviewedCheckpoint`成功恢复3014实体。实际审计总耗时346846ms，包含MCP严格两次Native读取、身份/映射和Cader完整读回。新实例、新文档和完整映射通过，1项fork committed、0 unknown；没有伪造3014条draw成功记录。原文件未改变。该事实仅证明恢复，不证明整图完成。

首轮续跑在允许任何新绘图前被`File must stay inside the workspace`拦下。原质量记录的参考图指向旧工作区。`runTask`已复用`importReferenceImage`导入副本，却只更新`input.image`，未同步`referenceTask.image.path`，渐进质量检查仍读取旧路径。另确认普通和渐进状态序列化未保留新引入的`recovery_origin`，不能让原预算与审批来源只存在初始迁移记录。

## 修复与边界

- 任务装配更新实际不可变参考副本路径，同时验证hash和尺寸，恢复参数同步引用此副本；原请求、输出目标及工作区权限不扩大。
- Harness-only `stageCheckpointReference`复用现有导入器，要求已审定恢复来源、源索引hash、原请求hash、实际图片hash和尺寸一致；不产生CAD写入、所有权或视觉通过。渐进调度直接入口也执行同一检查。
- 普通和渐进质量状态持久化`recovery_origin`，保留原预算、旧任务及审批/映射来源；新执行成本继续独立累计。
- 实机owner已在原连接暂停，不能通过重启加载新代码。用生产导入helper校验并导入同hash图片，保存失败原质量记录、迁移回执，再由既有operator-resume入口继续同一任务。已加载的旧调度器仍不具备新增持久化字段，故其progressive检查点保留原始迁移文件的路径/hash作为来源回执，不声称热加载新调度器。旧文件包含全部原预算和来源。新调度器的自动装配/持久化另由Harness测试验证。

## 测试与当前实机状态

新增10项测试覆盖导入幂等、来源/请求/hash/尺寸/验收状态拒绝、普通和渐进异常持久化保留旧成本、真实任务装配在runtime之前使用工作区副本。Node24.9.0下`pnpm typecheck`、`pnpm test`494/494、`pnpm smoke`通过；10项focused通过。DSH smoke为组件，非真实CAD。曾将referenceTask改为可变导致闭包TS收窄失效，已恢复稳定绑定；失败记录保留。

attempt21已有真实模型调用和自动局部视觉评审事件；仍待全部恢复实体复验、缺失内容续绘、全图及最终DWG独立验收。不把初始恢复、组件测试或局部视觉当整图通过。私有原始证据位于`.cader/runs/whole-sheet-20261127/attempt-21/`及source-worklist目录；不提交私有图像/图纸和完整模型响应。
