# MCP 检查点恢复候选接入

REQ-053 / BUG125、BUG126 / [Cader #20](https://github.com/codesknight/Cader/issues/20)。输入为 MCP 草稿 [PR49](https://github.com/codesknight/AutoCAD-MCP/pull/49) / `1866b07` 及用户批准的新恢复基线。本轮不改相邻 MCP 源码，不合并草稿 PR。

## 历史证据和新基线

同一原始3014实体DWG的旧快照没有Handle及部分Native属性；这仍是事实。新增只读Python比较器对旧记录实际具有的类型、图层、坐标/宽度/闭合/OCS/鼓度和文字原生尺度/插入点逐字段精确比较，不用bbox、列表顺序、容差或工程猜测建立对应。真实旧快照与 MCP readonly-02 新完整快照形成3014个唯一投影候选，0二义/0缺失/0额外。该结果始终 `historical_full_mapping_proven=false`、`recovery_authorized=false`、`quality_accepted=false`；缺失的历史字段仍未证明。

用户在查看上述具体条件和报告后明确答复“批准使用新恢复基线”。审批原文、原图指纹、基线hash和报告路径记录在私有运行目录。它只授权新恢复基线，不修改旧快照、不解除unknown，也不等于完成图纸验收。一次性MCP grant依据该人工审批和原执行账本另行准备，不向主Agent暴露创建grant的工具。

## 代码实现

- adapter 新增 `parseCheckpointFork`：严格关联真实请求/回执、预期新文档、原实例/文档引用、grant/snapshot hash、源/工作文件指纹、独占输出路径以及每个Handle/旧新ID/类型一一映射和映射hash。成功也必须quality=false。mapping只有字符串字段，其规范hash可安全跨Python/JS计算；浮点snapshot的规范hash必须保留Python契约，不用普通JSON.parse/stringify冒充相同算法。
- `get_checkpoint_snapshot` 在原回执校验层按只读操作处理，不能错误要求Native写ACK。正式保存后的严格快照自动持久化仍需后续接入，不宣称此处已完成。
- `ExecutionSession.restoreReviewedCheckpoint` 是Harness-only API，主Agent工具表未暴露。要求新执行实例、无屏障/历史操作、真实源文件指纹及明确审批，持久化请求后仅调用一次生产fork。核验回执/身份、全量新Native ID集合及文件字节后才登记该新工作图的任务所有权。恢复记录为fork及`restored_entity_ids`，不伪造new_drawing或成千上万条draw成功结果。未知/ACK后失败冻结并保留lease/回执，不重放授权。
- `prepareCheckpointResume` 在新任务实例内，经审批基线、投影桥接、MCP真实映射与新鲜完整Native源几何校验，重绑源ID到新实体。旧源confirmed/verified均变为新图的committed待视觉复验；原报告进入历史且不计新视觉通过，旧记录不改写。pending内容仍待绘，不重新派发已有实体。原消耗记录在recovery_origin，新的执行预算另记；原请求/hash/分区计划保持不变。
- 恢复时一个区域可能有数百个committed实体，继续复用64项批次。恢复观察额度绑定当前64项ID集合及写边界；下一批集合变化可继续观察，同一集合不确定仍有界停止。普通原任务观察次数限制不变。

## 实际验证

`pnpm typecheck`、`pnpm test` **482/482**、`pnpm smoke`通过；Python `pytest -q cader-mcp/tests` **30通过**，Ruff check/format通过。新增投影差异/二义/缺字段、映射/身份/审批/路径错配、未知恢复不授予owner、恢复任务状态不复用视觉通过、保持旧消耗/原文件和原记录等反例。首次测试赋值紧接非空断言被TS解析成不等式，已修正，原失败日志保留。

MCP留存的真实fork-02回执通过Cader生产回执及恢复结果parser，映射3014项，hash与MCP报告相符。这是**留存回执解析组件**，0新模型/0新CAD，不是Cader实机恢复或续绘验收。初测曾把当前源码可选的actual_snapshot_sha256误当旧回执必需字段，依据版本契约修为可选、存在则校验；旧失败保留。

旧材料202项保全基线、原3014实体DWG、旧屏障及快照未改变。真实生产fork、模型只补缺失内容、整图高清及最终DWG验收仍须实际执行后逐项补记。私有证据位于 `.cader/runs/source-worklist-20261127/` 的 `mcp-checkpoint-bridge-review.json`、`new-baseline-user-approval.json`、`fork-parser-proof.json` 和 `restore-expectation19.json`。启动了独立空测试实例，其身份已登记；未经身份核验不操作其他实例。
