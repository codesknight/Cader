# 恢复图元的只读检查优先级

REQ-053 / BUG129 / [#20](https://github.com/codesknight/Cader/issues/20)。

原图真实attempt21在恢复3014实体后已复验1756项，0 unknown。进入新区域时，主模型多次翻页读取清单，随后才请求受控视觉；该区域开始阶段约增加110万reported tokens。工具轨迹确认存在重复清单查询，不将全部token增量都归因为单个调用。

根因是恢复迁移清除了旧区域checks，而源对象已有新Native检查。`runIndexedRegions`的只读优先分支同时要求区域checks非空，因此首次恢复区域仍交给模型；后续本批检查后又恢复自动观察。修复仅允许有`recovered_checkpoint`且对象Native检查均通过的缺失区域checks场景直接进入原有afterBatch。afterBatch仍重新读回、验证Native，再做真实视觉。已有失败检查不绕过，普通非恢复任务行为不变；没有视觉通过、CAD权限或写入结果的提升。

两个直接Harness测试验证：零主模型调用先读回并进入既有受控视觉入口；Native字段不符时零模型/零视觉，保留committed并交回待验。测试在视觉入口主动停止，不使用假图或假视觉通过。实机owner仍运行先前已加载调度器，本修复没有热注入或重启它；完整原图及该新分支的后续实机覆盖分别记录。

Node24.9.0下`pnpm typecheck`、`pnpm test`496/496、`pnpm smoke`通过（DSH组件，非真实模型/CAD）；2项focused通过。CI另记。初次编辑重复导出已有函数导致类型检查失败，已移除重复导出，失败日志保留。私有测试及实机证据在`.cader/runs/source-worklist-20261127/`与`whole-sheet-20261127/attempt-21/`。
