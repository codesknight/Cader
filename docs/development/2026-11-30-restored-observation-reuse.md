# 恢复调度的重复 Native 读取（BUG178）

2026-11-30，Issue #20 / Milestone 3，原始大图完整验收续研。

实际调度持续在先前已确认区与当前修正区间往返。源码审查确认：入口observeRecentFull已经读取并完整校验恢复后的全图，却只保留knownLayers；随后第一个恢复区又无条件observe相同全图。大图COM全字段读取慢，该重复发生在每次组交接的调度重入中。

将这份刚校验的快照和同连接/Native目标/操作前沿守卫保存在当前函数已有restoredObservation中。区域初始化可直接复用；前沿变化、冻结或绑定变化使守卫失效，仍重新读取。没有跨Runtime缓存，没有放宽既有5秒复用规则，没有复用旧视觉通过。完整源窗仍必须新鲜前读、视觉检查和新鲜后读；写入、保存及DWG验收边界不变。

实际测试：pnpm typecheck通过；source-readonly-reviews定向24/24；pnpm test 825/825、0失败/跳过；pnpm smoke通过。两个新增确定性Scheduler用例检查同前沿不增加调度全读、前沿变化增加一次读取，并确认完整窗前后两读仍存在。provider/Native为fixture，不能冒称真实CAD或完整模型质量通过。Python未变。

当前真实attempt45继续使用已加载dc4f43a，没有中断绘制来加载这项优化；0unknown，整图待验。新版本的实机读取次数和延迟改善尚待冷续验，不用fixture耗时推算真实收益。原128M、起点/截止、原图和屏障保持，未修改独立AutoCAD-MCP产品。私有测试输出在whole-sheet-20261127/bug178-*。

15:46实机续验：attempt45的4120实体经434938ms额外双文档严格Native核对通过；4119基线字段不变，1个23顶点已确认替换匹配源修订，保存/只读重开一致、Saved=true、0unknown。正常结束writer69648及专用CAD35036，0额外Save；224保护文件及其它三个CAD窗口保持。BUG178 ce951d4与BUG179 0e497a6已推送，后者CI46372730460/46372724666成功。新grant46消费并真实恢复4120成功，writer73704/CAD61372实际加载0e497a6；71979611 tokens、2354步、29轮及原起点继续累计，128M/23:00:48截止不变。新观察方法正在实机核验，完整35窗口/全局/DWG仍未通过；没有将只读数值预检升级为源批准。私有证据：attempt-45/saved-checkpoint-proof-before46、continuation-plan46.json、attempt-46/restore-ready.json、preservation-before46.json及bug179-ci-0e497a6.json。
