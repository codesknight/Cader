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
