# 2026-12-15 / Issue #20：恢复观察失败与小字形重读

关联[Issue #20](https://github.com/codesknight/Cader/issues/20)，Milestone v0.4.0。用户要求原大图继续、累计用量及全部失败保留，最新实际时间批准仅延至北京时间2026-12-16 12:00。141仍安全暂停，生产运行固定67fc355；候选在隔离worktree开发，未热装。

## 实际证据

真实Main自主替换两条路径，获得单目标Native和局部CAD视觉PASS，不是完整窗口通过。此后独立读取器在窄框内把旋转字母判作标点，模型生成Native TEXT后实际导出没有可见墨迹。扩大未修改原图上下文可见字符排列；未添加虚构用户事实，也不把当前Native字面值当作源事实。无墨迹的确切AutoCAD原因仍未证明。

实际WMF有效但没有绘图记录，原渲染器拒绝空白的正向可见性是正确行为。回执证明截图现场恢复/清理完成、目标指纹不变，frozen=false、未知0。Scheduler正常保存后，额外完整Native独立只读复开确认3,539实体逐字段一致，3,536基线实体不变，3个新实体与已确认操作一致。Saved=true，但新文字的源字面值、方向和可读性未通过。838旧目标所有字段与1,140旧claims保留。当前387,729,825 tokens /10,303步/204修正；原起点、616M/16,000步/20,000工具/256修正及其它上限不变。

一次受控同owner续验在模型/CAD派发前返回CAD_WRITE_FROZEN：入口只认capture_restored，遗漏entity_capture_restored；不是再次执行失败导出。全部旧失败、屏障、WMF、原图裁片、DWG和账本保留。

## 候选变更与边界

- 同owner预检及审核冷恢复统一识别未冻结且明确恢复的两类导出观察终态；未知、未恢复和冻结仍拒绝。冷恢复仍需实际用户批准、完整Native双射及一次性MCP副本授权，旧失败不删除。
- 仅完整校验正确、只含窗口/调色板记录、Windows GDI真实解码无墨迹的WMF可保存实际空白PNG并标negative_only。未知/逃逸/损坏记录及含绘图记录的空白仍拒绝。该程序负面证据只能FAIL可见性/可读性，不能证明对象不存在、Vision通过或质量通过。
- 有界修正可重读一个已确认由机器生成的Native文字；两次新的独立原图读取、方向上下文、纯文字/墨迹、完整Native、精确串行创建/删除ACK及新视觉门全部保留。用户确认祖先、未知结果和无关旧Native文字保护；三次谱系上限跨恢复保留。
- 小字形另附约768×768未修改原图方向上下文（按像素向外取整）；邻字只帮助辨认，不增加目标成员、编辑权限或验收范围。当前Native与Main猜测字面值不提供给独立读者。证据缓存绑定新上下文版本。
- 实际DSH/Scheduler确定性回归发现verifier-only会重复负面观察并提前返回；修正后交回Main源重读，失败目标仍pending，不合成正向报告。

## 验证范围

原失败WMF离线重放保留原SHA，真实GDI输出1549×720空白PNG、negative_only=true、quality_accepted=false，额外模型/CAD调用0。实际DSH/Scheduler组件回归已验证一次负面观察后新独立源证明和对应创建/删除，保留两代历史。该回归的提供者、源读取和Native是确定性fixture，不是实机验收。

本地完整检查与CI结果另行追加；未执行的实机冷加载不得标通过。当前35窗口、细节、全局连接/布局/可读性及最终DWG独立复开仍待验。141生命周期授权已消耗，候选代码/检查/方案齐备后按原指令单独请求正常关闭与受控恢复批准；时间批准不追加保存或关闭权限。

2026-12-15 / #20 / BUG292–293候选最终本地检查：pnpm typecheck退出0；pnpm test2059/2059、0fail/skip（366218.6797ms）；pnpm smoke退出0，仍为真实DSH组件与确定性提供者/源/Native fixture，realModelEvaluated/cadEvaluated/fullAppProfileEvaluated均false。uv run --project cader-mcp ruff check cader-mcp、ruff format --check cader-mcp、pytest -q cader-mcp/tests（218通过，33.49s）和cader-mcp smoke均退出0。

原完整141清单纯预检重放证明旧代码误报冻结、新候选不误造未知；冻结、未知和外来Native身份仍阻止，原清单哈希不变。真实WMF纯离线GDI重放只产生negative_only FAIL证据、0模型/CAD调用。首次新fixture缺少正式墨迹绑定、缓存字段次序错误及现代读者多余字段，修正前的失败日志保留；verifier-only重复观察是真实组件路径问题，修复回归已通过。首次全量2059中两项新回归失败（恢复终态不一致与现代fixture多余字段）已明确修正，最终全量通过。首次Ruff格式检查失败已仅格式化候选文件并完整复跑通过；未抹除旧失败。候选文档同步曾遇自动审批通道断连、动作未执行；原范围重试通过，无绕过。CI及新实机冷加载另行核对，整图未通过。
