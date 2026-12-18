# BUG236：局部配对窗口之外的文字被当作未验条件

来源：[Issue20](https://github.com/codesknight/Cader/issues/20)，原始大图真实93日志。两次视觉提交给出窗口内 `pass`，同时把两图同样被边界截去的文字延续写入 `uncertainties`，被既有“Pass conflicts with unresolved evidence”检查拒绝。Schema拒绝是正确行为；已观察到的缺口是任务范围分类。只读查看实际源裁片与真实CAD截图，确认后一例的可见边界和部分文字均为配对裁切，不是CAD单侧丢字；不据此确认完整字面值或整图。

现有Harness已经提供 `source_window.scope`，校验原图/WCS/实际捕获边界，并要求完整窗口并集、全局及DWG验收。候选改进只澄清已注册progressive-drawing验证资源：仅当本次程序Scope明确允许、配对边界实际一致时，匹配的边缘片段不额外承担窗口外完整字串的验收；不能声称已读出不可见字符。实际窗内缺损、CAD单侧截断、必要目标不可观察或无效捕获仍须fail/uncertain，完整对象另经已有入口复核。

没有删除模型不确定项、改写旧报告、降低Schema约束、修改验收状态或引入新工具/权限。资源按现有逐步加载机制生效，不热改Node或重启AutoCAD。此项是范围说明的候选改进，不能仅凭Skill修改宣称误阻塞已经消失；须核对实际Vision资源哈希和后续同类真实报告。

私有证据为93原始事件（两次矛盾提交及修复后报告均保留）、真实截图、`root-crossing-scope93`原始裁片诊断和现有质量manifest。原图/Native不被诊断修改，0额外模型/CAD调用。`pnpm typecheck`、`pnpm test` 1507/1507（0skip）及 `pnpm smoke` 通过；沿用原Schema矛盾报告及不确定不得完成的负例，实机效果与整图仍待验。
