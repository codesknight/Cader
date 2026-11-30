# 失败区域的增量补绘入口（BUG174）

2026-11-30，Issue #20 / Milestone 3。来源：用户充值后要求继续原始大图整图验收；复用现有渐进绘图、残差检查、Source Worklist、串行 Patch、权限和恢复。

## 已证实的问题

真实 attempt42 的完整源图/CAD 窗口与独立高清复核未通过。额外查看实际 A/B 图像确认存在漏掉的图形笔画，不只是字体偏好。当前源账本中全部4091实体均已确认并不代表源图已完整复现。

源码有两个明确约束：全局缺口发现最多3次，当前账本已用3次；现有局部修正只接受替换已有路径或成组文字，不能添加原账本缺失的笔画。两者叠加后，继续重试已有路径不能完整解决漏画。尚未证明所有漏画都由同一生成算法造成，不将假设记作根因。

## 执行方式

- Scheduler 从实际失败报告的源图坐标提取区域，核对 source hash、scope、真实PNG hash、截图恢复/清理回执。保留报告可作为源图ROI线索，不能当作当前CAD判断或验收通过。
- ROI在原父感知窗口内，分成每边最多512原图像素的范围，每次最多64个。原始坐标不重新配准，不补造源细节。本次原报告只读预检取得53个绑定区域，0模型/0CAD调用。
- 再取新鲜完整Native快照并核对整个源账本；固定本地只读helper只在ROI并集内计算实际缺失源墨迹，排除现有TEXT区域。报告绑定当前Native、文档及ROI证据，helper和适配器都检查范围。
- 之后再读完整Native，确认连接/文档/操作前沿及实体都未变化，才沿用已有add-only索引迁移。保持所有旧ID、状态和回执，不重放已确认操作。
- 新候选仅为pending。MainAgent通过原有source-batch自主选择，依次经过源像素支持、独立源复核、权限、整批预算、串行MCP和批次视觉检查。不是固定绘图计划，也没有新的Shell/COM入口。
- 原失败报告、分组游标和旧检查进入历史；新增内容后重做完整窗口/全局/DWG验收，不沿用旧通过。修正轮次、成本、模型步数和原起点不重置。
- 每个报告ROI的无进展结果也持久化；相同证据不反复重采直到碰巧通过。新的实际报告可以触发新的有界检查，总任务预算/时间及unknown屏障继续约束。

## 验证及边界

14项调度定向测试覆盖3次全局发现之后仍可合法补图、add-only状态、旧证据只作ROI线索、无进展去重、图像/连接/图纸/Native变化、unknown和预算停止；包括Scheduler将pending候选交回Main选择的集成fixture。Python8项定向测试覆盖源坐标、范围外墨迹不被采纳、非法范围拒绝和已存在文字不重描。它们是组件/调度fixture，不是真实模型或AutoCAD通过。

初版类型检查对两类报告的local_reviews联合类型处理失败、初版fixture用了不合法含连字符source ID、Ruff要求调整import顺序，均已修正并保留原失败日志。完整检查与真实续验结果追加在当日日志和testing.md。

真实attempt42已安全停存：65142605 reported tokens、2139模型步、第26轮3/43组，4091实体、恢复与保存2项committed、0unknown、0新几何修改。原128M及11月30日23:00:48截止不变；原图、未知操作历史和其它CAD窗口保持。该新代码尚未加载真实writer，不能据离线测试宣称原图已通过。

私有原始证据保留于 `.cader/runs/whole-sheet-20261127/attempt-42`、`bug174-*` 和 `strict-proof42-console.txt`。私有图纸、源图内容、完整响应和密钥不提交Git。
BUG174最终离线复验：pnpm typecheck通过；pnpm test 798/798、0失败/0跳过；pnpm smoke通过；uv run --project cader-mcp ruff check cader-mcp、ruff format --check cader-mcp、pytest -q cader-mcp/tests（78/78）及cader-mcp smoke（offline-protocol 3/3）通过。新增14项调度/8项Python范围检查，并重新覆盖完整既有回归。它们不代表真实原图通过；原owner安全停存，独立Native核对及实机冷恢复另记录。中间796项通过记录和所有早期失败原样保留。精确输出：私有whole-sheet-20261127/bug174-*-final.txt及bug174-python-smoke.txt。
12:18真实联合续验进展：attempt42的4091实体经过385047ms额外双文档严格Native核对通过，保存/只读重开一致，0unknown、0新增几何；累计65142605tokens/2139步/26轮3/43组保持。正常结束writer59372和专用CAD72532，0额外Save，224保护文件未变，保留其它三个CAD窗口。BUG174提交ef8b85b已推送，CI46350935332/46350929453成功。实际保存快照的只读预检得到53个报告ROI、23条新笔画候选（0模型/0CAD调用）。新grant43消费后真实恢复4091，writer73460/CAD62904实际加载ef8b85b；新鲜完整Native前后对账后，实际触发task.source_local_gap_candidates：53ROI、23pending、quality_accepted=false。旧4091状态未重放或改写，旧报告/分组进入历史，第26轮保留。独立源图模型正在核对新候选，尚未发生候选的Native执行，整图未通过。原128M及23:00:48截止不变，未修改独立AutoCAD-MCP产品代码。私有证据：continuation-plan43.json、attempt-42/saved-checkpoint-proof-before43、attempt-42/bug174-offline-residual-preflight、attempt-43、bug174-ci-ef8b85b.json、preservation-before43.json。
12:30真实进展/失败保留：实际Main已自主调用原cader_apply_source_batch，23个新增路径均取得succeeded/native_acknowledged回执；本轮24 committed含恢复1、绘图23，0unknown。新ID中12已批次verified，另11仍committed；后一批真实视觉报告valid=true但verdict=fail，实际A/B核对确认同一区域仍有粗线、断段和交叉笔画差异。Scheduler转correcting，未标任务完成、未重放23笔画或整图重建；4114仅为当前账本关联实体总数，最终保存/独立DWG和全部源窗尚待验。最新文档提交84d1f64的CI46352460375/46352453851成功；运行中的Native执行器仍ef8b85b。证据：attempt-43/regression-events.jsonl、execution-d18d3c93-f4d7-4701-900c-98586541e973/execution.jsonl、真实批次capture回执与root-gap-batch-source.png。此处记录真实局部失败，不能把BUG174入口修复等同于整图质量通过。