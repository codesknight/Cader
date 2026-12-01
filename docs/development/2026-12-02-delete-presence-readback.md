# 2026-12-02 / #20 — 删除确认的受控 ID 读回（BUG221）

需求来自原始大图真实回归：一次61旧字形路径迁移到1个Native TEXT的事务，每次删除后均重新读取约四千实体的完整几何摘要，单次约30秒。实际事务触发调用超时；已确认前缀保持0 unknown，原连接仍存活。开发端核对已确认前缀、Native回执、图纸/连接/任务身份和原预算后，使用既有同所有者恢复通道续跑剩余5个删除。没有重建已确认文字或重放删除，也没有将超时报告升级为验收通过。

## 实施与契约

- 复用独立AutoCAD-MCP的`execute_observed_operation`，增加可选只读操作`query_entity_presence`，不增加公开工具数量。仅在服务实际声明该operation时启用；旧服务保留原全图读回。
- MCP完整遍历ModelSpace的原生ObjectID，检查遍历前后Count、唯一ID数量和文档身份。输出仅含请求ID的存在/缺失分区与计数，契约为`autocad-entity-presence/1`。COM、枚举或属性错误不能成为“不存在”的证据。它仍是完整ID遍历，并非O(1)数据库查询。
- 删除必须先有成功Native ACK、完整affected且只删除准确目标。Cader严格校验读回schema、请求、文档、分区和计数，确认目标缺失后记录`observation_scope=affected_entity_absence`。该对象不会被当作空图纸列表，不刷新全图缓存。
- 已声明的新操作返回错误、残缺或目标仍在时，保留已提交但观察失败的屏障，不回退掩盖错误、不重放。原连接恢复仍需可靠全图查询证明目标确实缺失；错误/重复ID的全图列表不能解冻。
- 批次完整快照、几何/源图/视觉、保存与重新打开DWG检查保持原约束。非原子COM读取的revision仍明确为null/unsupported，不能宣称一致性快照。范围仅为ModelSpace，与现有查询范围相同。

## 实际测试与限制

Node24：`pnpm typecheck`、`pnpm test`1388/1388（0skip）、`pnpm smoke`通过；定向90项通过。新增严格parser、真实stdio/DSH/Owner装配fixture，覆盖能力缺失的旧回退、仍存在、损坏/异文档/读失败、全图缓存不刷新，以及同连接可靠恢复且删除只派发一次。fixture不代表真实CAD或加速结果。

协同MCP隔离工作树：定向68项通过；完整`python -m pytest -q`420通过、34跳过。第一次完整测试因从Cader目录启动而无法导入MCP仓库`scripts`/`benchmarks`，保留失败日志，切到正确工作目录重跑后通过；不是修改产品绕过测试。Cader最初typecheck因新fixture误用缓存字段名失败，纠正为实际`stale_due_to_mutations`后通过。Cader自带Python服务本轮未修改、未重测。

私有日志位于`.cader/runs/whole-sheet-20261127/bug221-*`。当前实机83仍加载旧版本cc2f477及旧MCP adf8f45；新优化未热加载，尚无真实时延测量，不能宣称已加速或整图完成。必须等已知事务完成、严格Saved检查点核对和安全冷加载后验证新操作。原35窗口、全局与最终DWG仍未全部通过，Issue20及相关草稿PR保持打开。

## 06:42 实机交接补记

原连接续跑5个剩余删除完成，61旧路径全部删除、1个TEXT创建均有确认，0unknown。既有Host仅在事务终态消费检查点请求；保存后独立观察当前稿与既有只读重开副本，完整严格Native字段一致，实际3941实体，原3940保留实体字段未变，新文字的源归属/字面值/方向/实际bbox均对应已完成修订。双份独立核对297250ms；未调用额外Open/SaveAs/Close/Activate，不继承视觉通过。第一次中断的pause0与部分保存稿仍保留；核对显式选择完成后的pause1，不能混用旧前缀稿。

在该Saved/暂停的专用AutoCAD上单独实测新只读helper：完整3941个Native ID枚举17688ms，正确区分一个保留目标和一个已删除目标；Saved及文件哈希不变，0写入/视图/打开操作。这是真实COM helper测量，尚不是完整MCP传输/回执/自动删除链路测量。旧链路实际逐删除约30–40秒，不能将两种不同范围的测量描述成完整工具加速比。证据：`attempt-83/entity-presence-native-measurement.json`及`saved-checkpoint-proof-before84/report.json`。

Cader be06c18两组CI、MCP831554a推送及PR CI均通过，协同草稿[MCP PR51](https://github.com/codesknight/AutoCAD-MCP/pull/51)未合并。正常dispose旧writer/正常Quit已保存专用CAD，0附加Save；第一次发grant因正常退出尚未结束被`CHECKPOINT_OWNER_STILL_RUNNING`拒绝，未创建grant、未恢复或派发CAD。待确认退出后才发一次性grant84。2363受保护路径0变更/0错误，仅原明确授权的2个临时DWL消失；六个历史保护CAD进程未触碰。

84已用新代码/独立MCP工作树启动唯一恢复请求，保留152858325 tokens、4141步骤、第60/64修正轮、原始起点及256M/12月2日23:00:48上限。恢复未返回前保留backend且不重发。当前126项文字墨迹报告的只读诊断实际无typography候选，不能将先前5个pending窗口直接推断成排版候选循环；本轮未据该假设修改调度或放宽64上限。原始35窗、全局与最终DWG仍待验，未宣称任务通过。

07:54实机补记：85经instance绑定的实际MCP6模块与163b444匹配后，真实Main选择新TEXT与旧字形删除，`affected_entity_absence`已在真实Native ACK→MCP观察→Cader严格解析链路使用。最先两次完整删除+读回15462ms/17605ms，ID枚举计数3941/3940、目标缺失/同文档/ACK均匹配，未刷新全图缓存，0unknown。证据仍在原`attempt-85/.cader/runs/execution-*/execution.jsonl`，不把开发端helper测量当作本次链路测量。批次仍执行中，局部视觉和原35窗/全局/DWG尚未通过，不以每条ACK冒充整体完成。
