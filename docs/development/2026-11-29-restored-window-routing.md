# BUG132：恢复任务重复微图元视觉点名

REQ-053 / [#20](https://github.com/codesknight/Cader/issues/20) / Milestone3。

## 已证实

attempt22 的严格恢复3619项成功（158377ms，Native ACK与全映射通过，0 unknown）。但恢复后的每64个路径仍逐个要求视觉模型 primitive_visibility；细小字形轮廓在宽图中不能被模型逐ID可靠识别，触发每3项一次的高清复查，之后还要再次完整区域/全图验收。新鲜复验383项已累计31次视觉模型调用，继续这种调度会重复消耗原任务预算。没有证据表明这些已通过精确Native检查的坐标应被移动。

## 修复与约束

只对具有真实 committed fork_checkpoint、native_acknowledged、匹配当前 document_id 和非空完整恢复ID记录的任务启用恢复专用调度；仅有质量文件 recovery marker 不足以启用。

1. 优先调度仍有未绘内容的区域；这些新批次继续现有权限、串行Patch、原生读回和批次视觉检查。
2. 已恢复区域由新鲜完整 source checkpoint 检查进入 awaiting_region_review；这不是视觉通过，源项保持 committed。
3. 原Native完整快照仅在同一连接/文档/操作frontier不变时供只读区域准备复用；写入后重新读回。每组最多8个完整配对源图/CAD窗口仍由独立的新鲜Native前后读回夹持。
4. 所有源项均有Native后，执行既有完整 source-window 视觉检查，包括无匹配实体的源内容、标注、线宽及窗口内连接。只有新的报告通过且完整Native前后hash一致，才把该区域内源项提升verified。uncertain、图纸变化或Native偏差均不提升。
5. 最终源图结构/残差、跨区域整体视觉和保存后P1独立读回不删除；旧视觉结论仍只在历史证据中。

不是扩大批次上限、合成逐图元视觉结果或复用旧通过。把恢复内容的新视觉检查放在包含全部源内容的配对窗口，保留比仅检查图元可见性更完整的交付条件。

## 实际检查

Node24.9.0 pnpm typecheck、509/509 tests、pnpm smoke通过。6项新增Harness组件用例覆盖201个细小路径的一次新完整窗口（无主Agent清点或逐图元census）、不确定/后读回变化不提升、Native不符零模型调用、未绘区域优先，以及缺真实fork回执不能进入此路径。fixture明确不是实机模型结果。

真实attempt22仍加载2844247，其新鲜微图元观察证据保留；不冒称热更新。修复分支的真实完整恢复续绘验收待执行。原图、未知屏障、224项保护文件未变化，attempt21已封存，新用户审核基线仍为其已保存3619项DWG。

补充安全边界：完整窗口恢复分支仅处理真实fork.mapping覆盖的committed ID；新派发且尚未通过批次视觉的ID不能借恢复标记进入该分支。另增1项反例，共510 tests/typecheck/smoke通过。实机attempt23加载0429ea2，后补ID边界未冒称热加载；独立最终验证将额外检查每个新绘ID确有通过的批次Native/视觉覆盖。
