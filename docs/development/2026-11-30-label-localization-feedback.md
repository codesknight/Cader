# BUG181：源标签拒绝后的局部定位反馈

关联 [Issue #20](https://github.com/codesknight/Cader/issues/20)，Milestone 3。来源：用户要求充值后继续原始大图完整验收；实际 attempt47 的 Main 已调用只读标签入口，但选框混合多个标签、表格线与碎片。两次独立源读均拒绝，0 对应 Native 写入。不能把该拒绝归因于余额，也不能降低纯文字归属门槛。

## 已证实缺口

拒绝结果只有文字说明，缺少机器可用的局部位置。现有索引含 156 个 annotation_blocks、178 个 outlined_ocr_ids；块可合并多个竖排标签，不是单标签边框。直接把索引块当作可靠标签会误删几何。Main 自身看图额度耗尽后，难以从叙述重新定位。

## 实施

复用 observeSourceLabel 现有两次独立、源图绑定、只读模型调用。拒绝或不确定时，读者可以省略位置，或提交最多两个完整单标签候选；坐标明确相对于其实际 CONTEXT 图片归一化，不能相对于 BASE 或数值路径预览。Harness 验证 Schema、顺序、范围、非空单行字面值、与原目标交集及最大512原图像素，使用实际 crop 仿射换算并向外取整；仅消除整数附近1e-9以内的浮点误差。

原始 reading 与每位读者自己的 context_view、换算后的 localization_hypotheses 一起保留。候选显式 quality_accepted=false，不是文字、成员、Native 或删除批准。Main 自主选择后仍须用原 cader_source_label_group 查询完整组，提出新 exact proposal，再经两次独立源读、源墨迹、Native前后读、权限、批量预算、串行ACK与实际CAD视觉检查。旧拒绝保留，不为获取候选重抽相同失败提案；没有增加工具/预算上限、关闭验收或硬编码图纸。

## 验证与限制

见 testing.md 的 BUG181 实际命令/结果。定位fixture覆盖独立context换算、浮点整数边界、越界/反向/不相交框、clear中夹带候选、空字面值与超量拒绝；DSH集成覆盖首次拒绝0写入、Main重新查询/提交新框、独立重读后才走原Native链路。它们不证明实际视觉定位正确。

当前实机进程尚加载 e38c2e0，没有热注入本次代码。真实新定位反馈及原始35完整窗口、全局和DWG质量仍待验；旧窗口fail、待验图、屏障和全部已用预算保留。只有受控冷续验加载后才能报告真实能力结果。Python未改，不冒称新Python测试。

BUG181最终复验 / #20：pnpm typecheck通过；58项标签/DSH/Schema定向通过；pnpm test 856/856、0失败/0跳过；pnpm smoke通过（真实DSH组件，确定性provider/Native，非付费模型/真实CAD/完整app profile）。初次全量850/851暴露可选保留字段导致格式修复无法触发，已修复为保留可选字段有无及值，新增5项禁止添加/删除/改写候选的用例。早期失败、修正及最终日志bug181-typecheck-final4.txt、bug181-targeted-final3.txt、bug181-full-test-final.txt、bug181-smoke-final.txt均保留。Python未改；真实新定位反馈及整图仍待验。


18:08实机续验 / #20：attempt47经403313ms额外双文档严格Native核对，4120实体唯一对应；4117未改基线字段保持，3个替换与Source修订/ACK一致，Saved=true、保存及只读重开一致、0unknown。正常结束writer69700和专用CAD71216，0额外Save；224保护文件及其它三个CAD窗口保留。BUG181 a51d5ea已推送，两组CI46392846753/46392835137成功、856全量/类型检查/DSH组件smoke通过。新grant48仅消费一次，writer74668/CAD78196真实恢复4120成功并加载新定位反馈；77752183 tokens、2500步、31轮及原起点保留，128M/23:00:48截止不变。新定位的实际自主使用、全部35窗口/全局/DWG质量继续验证，尚未通过。私有证据：attempt47/saved-checkpoint-proof-before48、continuation-plan48.json、attempt48/restore-ready.json、preservation-before48.json和bug181-ci-a51d5ea.json；未改相邻MCP产品。
