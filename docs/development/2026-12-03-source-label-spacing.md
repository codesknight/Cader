# 纯源标注空格差异与历史拒绝缓存

关联[Issue20](https://github.com/codesknight/Cader/issues/20)，BUG234。原始大图真实91的两个独立读者对同一设备参数行的字符、单位、方向均一致，仅普通空格数量不同，仍生成用户核对事件。旧严格字符比较、历史拒绝缓存和待核对列表三处需要保持一致。原事件/原始读数不改写，不生成用户答复或把旧失败标为通过。

仅对当前纯源区域协议、当前报告与方向版本、完整绑定及两次明确读数，允许连续ASCII空格数量差异作为字值比较中的排版差异；例如`A B`与`A  B`。不删除词间间隔，不做trim/NFKC，不忽略大小写、数值、正负号、单位、制表符、换行、NBSP或方向。模型提案、原始读数、用户明确确认和实际Native文字仍原样保留；实际字距与排版必须独立检查。

待核对列表仅跳过两次clear、当前协议、相同方向的这一类格式分歧，原失败记录仍在。用户明确确认仍按原始提案严格绑定。单纯“不再问空格”不授予任何执行或质量通过。

旧缓存只在完整重新验证后确认属于这种空格差异时，允许重新发起独立源读取，保留旧拒绝并记录recheck事件，不复用旧拒绝作为通过。按最近拒绝优先：新的真实分歧仍缓存拒绝，不能反复消费旧格式例外。源/路径/提案绑定、墨迹隔离、原Native/Patch/视觉、窗口/全局/DWG门及全部预算保持。没有重放写入或静默确认源事实。

测试覆盖当前证据允许空格差异但保留raw、真实字值/方向/uncertain/旧协议仍拒绝、缺墨迹证明仍禁止准备Native写入、历史格式问题不生成用户答复、伪绑定不可重查。真实DSH+Scheduler组件预置绑定的旧空格拒绝，要求新独立读取、实际迁移及原独立验收仍走通；追加较新真实拒绝则0读取/0写入，不能消费旧格式例外。模型、源、Native为确定性fixture，不以这些组件替代新版实机。

Node24/pnpm11.28.5：`pnpm typecheck`；`node --test dist/tests/unit/source-label-spacing.test.js dist/tests/unit/source-label-confirmation.test.js dist/tests/unit/source-label-revision.test.js dist/tests/unit/source-label-harness.test.js`，168/168；`pnpm test`1501/1501、0skip；`pnpm smoke`组件通过，真实模型/CAD/full-app flags均false。私有bug234-typecheck/targeted/tests/smoke-validated日志。保留中途失败：旧协议先被region门拒绝而初版测试误期望literal门；缓存fixture tuple编译错误；追加反例发现初版缓存正例未按生产canonical顺序哈希、未命中旧拒绝，修正ids-first后正反例均通过。未以这些失败放宽产品门。

原图实际证据只读复放：45条旧拒绝全部保留，新问题分类谓词得到0个待问问题，0模型/0CAD调用，运行中的writer未热改、未生成答复或通过。证据为私有spacing-question-policy-replay91.json，不宣称新版实际加载。

实机91随后通过另一轮完全一致的独立读数选择了完整子行，已进入文字迁移。运行中的旧代码没有热更新；本次变更待安全检查点后冷加载，不将这笔已开始事务归功于未加载代码。

只读审计还确认当前MCP`observe_entity_presence`使用完整ModelSpace ID枚举作为不存在证明，并在每条删除后验证，大图的单叶确认实际约30–43秒。当前不以COM异常代替不存在证明，不修改相邻MCP。批次级有界缺失证明是后续协同优化方向，尚未实施，不影响当前事务必须可靠完成的要求。
