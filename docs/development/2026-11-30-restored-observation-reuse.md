# 恢复调度的重复 Native 读取（BUG178）

2026-11-30，Issue #20 / Milestone 3，原始大图完整验收续研。

实际调度持续在先前已确认区与当前修正区间往返。源码审查确认：入口observeRecentFull已经读取并完整校验恢复后的全图，却只保留knownLayers；随后第一个恢复区又无条件observe相同全图。大图COM全字段读取慢，该重复发生在每次组交接的调度重入中。

将这份刚校验的快照和同连接/Native目标/操作前沿守卫保存在当前函数已有restoredObservation中。区域初始化可直接复用；前沿变化、冻结或绑定变化使守卫失效，仍重新读取。没有跨Runtime缓存，没有放宽既有5秒复用规则，没有复用旧视觉通过。完整源窗仍必须新鲜前读、视觉检查和新鲜后读；写入、保存及DWG验收边界不变。

实际测试：pnpm typecheck通过；source-readonly-reviews定向24/24；pnpm test 825/825、0失败/跳过；pnpm smoke通过。两个新增确定性Scheduler用例检查同前沿不增加调度全读、前沿变化增加一次读取，并确认完整窗前后两读仍存在。provider/Native为fixture，不能冒称真实CAD或完整模型质量通过。Python未变。

当前真实attempt45继续使用已加载dc4f43a，没有中断绘制来加载这项优化；0unknown，整图待验。新版本的实机读取次数和延迟改善尚待冷续验，不用fixture耗时推算真实收益。原128M、起点/截止、原图和屏障保持，未修改独立AutoCAD-MCP产品。私有测试输出在whole-sheet-20261127/bug178-*。
