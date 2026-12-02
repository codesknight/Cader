# BUG235：几何越界拒绝的具体位置反馈

来源：[Issue20](https://github.com/codesknight/Cader/issues/20)，原始大图真实模型/AutoCAD续跑。三条真实拒绝提案经只读编译复放证实：候选圆的采样中心线或候选线的起点超出已查询完整组。原越界门正确拒绝，但工具包装只返回总码、框和通用建议，未指出具体图元。没有把此缺口推断为所有绘图失败的原因。

复用 `sourceGeometryTargets` 原中心线/笔宽包络检查，以 Error cause 记录首个实际越界图元、点或笔宽包络；白名单反馈校验组边界、有限数字、序号及枚举，不透传未知 cause。`indexed-regions` 将有界诊断交回实际下一模型请求。索引从0开始，坐标为帧转换后的原图像素；返回字段不改变输入或生成替代图元。阈值、完整成员、端口、源支持、双源读者、Native前后核对、权限、串行事务及视觉验收全部保持。

Skill 补充如何使用实际诊断、何时重查完整组及禁止盲目缩小/吸附；中英文手册同步。没有新增工具、协议或任务授权，没有修改AutoCAD-MCP，也没有热改正在运行的writer。

验证：`pnpm typecheck`；`node --test dist/tests/unit/source-geometry-scope-feedback.test.js dist/tests/unit/source-geometry-primitives.test.js dist/tests/unit/source-geometry-harness.test.js dist/tests/unit/source-geometry-port-references.test.js`，51/51通过。覆盖中心线/笔宽区别、归一化解析后坐标、外来/非有限cause拒绝、输入不变和原门仍拒绝。新增真实DSH+Scheduler装配测试使用确定性模型/源/Native夹具，证明首个越界请求0派发/0独立读者、具体诊断进入下一模型请求，修正后仍执行原独立读取、Native和完整窗口检查；不是实机通过。

私有证据：`geometry-scope-typecheck.log`、`geometry-scope-targeted.log`、`geometry-scope-diagnostic92.json`及实际92事件/账本。诊断复放无模型/CAD调用，不将算术诊断当源事实、视觉通过或整图验收。全量 `pnpm test` 1507/1507（0skip）与 `pnpm smoke` 通过；CI及新版实机效果分别补记；原35窗口、全局与保存/重开DWG尚未通过。

03:43复验跟进：代码141c6db两组CI（46951092972、46951114316）均五项success。真实92安全保存后独立核对3852实体当前/只读重开严格Native、原基线及确认替换通过；正常封存，93一次性恢复3852、新身份与实际模块来源通过，原189426385 tokens/5131步/74轮及所有上限/起点继承。真实Main已加载当前Skill；尚无本轮scope_diagnostic实际触发，不宣称新反馈已使模型修正成功或原图整体验收通过。恢复后4990保护路径无变化/错误。
