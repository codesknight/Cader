# 跨归属区标注完整组修复（BUG177）

2026-11-30，Issue #20 / Milestone 3。来源为用户原始大图完整联合验收，不是领域专用策略。

## 已证实

attempt44真实Main调用cader_source_label_group后提交返回ID，反复得到SOURCE_LABEL_GROUP_INCOMPLETE。对原索引和当前状态的只读核查确认：同一个文字框含归属9的8条路径、归属8的5条路径。查询只枚举local，执行却检查整个索引的遗漏，形成模型无法解决的矛盾。没有CAD派发，不是未知写入或模型服务故障。

另一候选的两位读者字面值一致、路径纯文字性不同意，是独立证据分歧；查询修复不能将它升级为通过。

## 实施

复用sourceLabelCandidate、完整Native前后对账、原标签Patch、前缀恢复及不可变索引迁移。共用sourceLabelGroup查询完整框内任务路径，返回完整有序ID和原owner，当前修正区路径在首位。跨区仅允许文字框同时位于每个原owner的感知窗口内；仍须与实际缺陷相交并含当前区已报告路径。1–63路径、4096顶点、512像素、文档绑定和原授权不变。

仅refine-source-label允许经过上述验证的跨区组，其它批次继续要求本区ID。目标TEXT沿用首条路径归属；每条旧路径、状态、owner_point、实体和回执保留在prior及旧索引。未知、待修订、未确认、遗漏或超共同窗口拒绝。仍先建立TEXT并确认ACK再删除旧路径；unknown冻结不重放，完整ACK才迁移，批次/各区/全局/DWG均重新验证。没有关闭验收、跨文档授权或固定案例。中英CLI说明、工具描述和Skill验证参考同步。

## 实际测试及限制

pnpm typecheck通过；编译后两组标签定向62/62；pnpm test 823/823、0失败/跳过；pnpm smoke通过。新增10项覆盖跨区完整组及原归属、0/1/2/3个ACK续跑、未知/待修订/缺锚点/超共同窗口拒绝和实际DSH+Scheduler迁移。provider/Native是明确的确定性fixture，不是付费模型/CAD。Python未变，未冒称新跑83项。

实际失败框数值重检返回完整13路径（8+5）、目标归属9；0模型/0CAD，source_approved=false、quality_accepted=false。原图、旧屏障及失败保留。第一次诊断import相对目录多一级失败，修正后成功；0CAD影响。一次文档补丁因不存在的锚点被原子拒绝，修正后重做，未修改原失败证据。

attempt44已收到身份绑定的单次宿主安全检查点请求并正常保存待验稿；累计68605245 tokens/2266步/28轮不重置，原128M及11月30日23:00:48截止保持。新版本冷恢复和整图真实验收仍待执行，不能把823项或数值预检称为整图通过。

私有证据：whole-sheet-20261127/bug177-*、attempt-44/bug177-cross-owner-preflight.json、regression-events.jsonl及controls/processed-cross-owner-label-safe-update.json。未修改独立AutoCAD-MCP产品。

14:26实机续验：attempt44在477610ms额外双文档严格Native复核后确认4120实体全部字段与基线一致，Saved=true，保存DWG与只读重开一致，0unknown、0新增几何。正常结束旧writer76816及专用CAD73720，0额外Save；224保护文件哈希保持，其它CAD窗口5992/10872/60240保留。BUG177提交dc4f43a已推送，CI46364059950/46364054421成功。新grant45消费，writer69648/CAD35036实际恢复4120成功；68605245 tokens、2266步、28轮和原起点均保留，128M/23:00:48截止不变。新版完整真实标注修正与35窗口/全局/DWG验收继续中，尚未通过。证据：私有attempt-44/saved-checkpoint-proof-before45、continuation-plan45.json、attempt-45/restore-ready.json、preservation-before45.json及bug177-ci-dc4f43a.json。未修改相邻AutoCAD-MCP产品。
