# 原始大图的文字排版修复与完整窗口证据

关联 REQ-053、Issue #20 / Milestone 3；来源为用户要求原始大图真实续绘及完整独立验收。BUG134、BUG135，2026-11-29。

## 已观察事实

attempt23 使用 Cader 0429ea2、MCP 62c346a，真实模型自主选择并绘制最后一项文字。全部 3,620 个源条目已有 Native 实体，最终新批次的 Native、可见性及文字可读性检查通过；整图窗口评审发现标注偏大和重叠等真实缺陷，不能交付为已验收。保存及 P1 文件重开查询完成，另独立只读严格快照记录 Saved=true、3,620 个实体与源账本精确对应、0 unknown。该快照不是原 MCP snapshot 成功回执。

原窗口包含 571 个 Native 目标，范围元数据 236,185 字节，被重复加入视觉上下文。完整窗口审查需要比较两张配对图，不应同时要求逐 Native ID 像素点名。新范围仅传窗口、源图及完整 Native hash、目标目录 count/hash；该实际窗口投影为 1,098 字节。完整目录仍保存在 Harness。此数值为留存证据组件测量，不是真实新视觉调用结果。

118 项源文字中 112 项实际墨迹高度不足 OCR 框的 80%，中位高度比例约 0.652。旧文字 fit_box 使用含留白 OCR 框，把文字拉高；原图与真实 Native 截图支持该根因。固定本地图像辅助程序对原始 118 框均获得隔离墨迹范围，不改变文字内容、源索引或 CAD。这不代表新文字排版已通过真实 CAD 验收。

## 实施

- 复用源批次入口增加 `mode: refine-text-layout`；仅后端声明支持 `refit_text` 时装配。模型选择本区源 ID，Harness 从固定源图 hash、原 OCR 框、已确认旋转及真实墨迹构造参数，禁止自由坐标或字面值替换。
- 固定 Python helper 执行 Otsu/连通域与边界隔离检查，保留源图、框、墨迹 hash。无法隔离时停止该修复，不猜测文字。新绘文字也使用同一经校验墨迹范围，防止重复生成过大文字。
- MCP COM 受控 observed operation 复用已有文字 fit 实现。仅模型空间、本任务已知单行文字、原文精确匹配、正向 XY 法线、正交旋转、左对齐、可写图层；保留实体身份与文字。回执为 modified，丢失 ACK 仍 unknown，不重放。多属性调整不是原子事务。
- 整批预检、预算、任务授权、串行写入、审计和恢复沿用现有模块。新修复必须重新 Native/批次视觉检查；重叠窗口原通过失效，之后重新完整窗口和全局验收。最多三轮修正，无进展或不支持时保留未完成。
- 完整窗口使用新鲜 Native 前后读回及配对图像，不声明逐实体像素绑定；`checked_entity_ids: []` 不代表空图。打印截图的精确 pixel-to-world 仍未获得，不把 WCS 取景冒充精确打印像素变换。

## 实际验证与剩余工作

Node 24.9.0 / pnpm 11.28.5：typecheck 通过；测试及 DSH 组件 smoke 通过，具体数量见 testing.md。Cader Python Ruff/check-format、36 项测试通过。协同 MCP 357 passed / 34 skipped，含真实内存 MCP transport 的 refit 回执/状态关联；跳过项未启用真实 AutoCAD。

新增确定性 DSH/Harness 测试覆盖模型选择修复模式、整批准入、ID/原文保留、修复后 Native/视觉强制，以及直接调用绕过源证明的拒绝。纯组件覆盖源 hash/框/旋转错配、未知结果、旧创建意图不可改写、完整窗口目录有界投影。

当前原 owner 保持安全暂停，累计 20,055,482 reported tokens，原 20M 上限已触发；时间起点及计数未重置。新代码没有热加载到该 owner。后续需人工审核已保存 3,620 实体新基线及下一次恢复授权，并明确批准总任务预算/时间扩展；在此之前不进行新付费模型或 Native 写入。attempt22 的 Saved=false 窗口及旧 unknown/claim/屏障全部保留。

私有证据：`.cader/runs/whole-sheet-20261127/attempt-23/` 下 `saved-checkpoint-proof/report.json`、`all-text-ink.json`、`window-metadata-sizing.json` 及原质量记录、视觉报告、执行账本。原 DWG 与图像不提交公开仓库。最终整图验收尚未通过。

恢复前合同复核发现，实际 COM Text 查询提供 rotation_radians，而 degrees 的 rotation 仅用于其他投影。已修正源文字 Native 角度比较，新增90度/完整圈/弧度投影/缺字段反例；留存真实P1文字回执也确认该字段。521 tests/typecheck/DSH smoke重新通过，0新CAD/API。两仓库前述提交CI各两组通过；追加角度修复仍待新CI。原始224项保护文件再核查224/224未变，attempt23两个文档Saved=true，attempt22旧窗口仍Saved=false，均未关闭。
