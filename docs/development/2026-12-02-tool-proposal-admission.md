# 2026-12-02 / #20 — OCR 缺候选与几何参数契约（BUG220）

## 已证实的问题

真实82自主调用了BUG219的新局部分析，实际产出绑定原图的组件/行框，证明能力已装配；这不证明Main正确使用结果或已修好文字。随后一次宽文字框在纯源隔离检查被拒，Main缩小并重新查询了完整组。自动OCR fallback没有找到完整候选，Main将其解释为没有受控修复入口，未调用实际已提供的`cader_review_source_label`。原门拒绝并不因此错误，也不能将未独立读取的小框当作已被源模型否决。

独立原像素检查确认该处存在多行文字，原宽框混入相邻行笔画。数值裁片不批准字面值；不能根据这个观察替Main填正确参数、跳过源隔离或删除外框。

同轮几何提案的polyline遗漏`closed`。Agent所见Schema仅要求`kind`，编译器实际要求`points`与`closed`，导致参数已经进入源编译才被`SOURCE_GEOMETRY_PRIMITIVE_INVALID`拒绝。该次0 Native派发，不能记作unknown屏障。源覆盖、精确端口和灰度拒绝是另一些仍有效的检查，未因本修复放宽。

## 实施

- `cader_source_label_group`的自动定位没有OCR候选时，程序重新校验完整当前组、所有者/范围和事务状态，再返回结构化`next_readonly_action`。它绑定原图SHA、索引SHA、完整IDs与bounds，指向现有`cader_review_source_label`；Main仍须依据实际源图提出字面值和方向。
- 状态明确为“本次定位fallback未执行独立读取”，不对旧读取历史作未读取断言，保留`unresolved`与0写入/非验收标记。不把组件框当文字、不自动生成候选、不批准字面值、不调用写工具。不能提供完整组时不发出该入口；真正的源拒绝、资源失败、pending与unknown维持原处理。
- 几何Schema按line/rectangle/circle/arc/polyline完整区分必填字段和允许字段。polyline必须显式给`closed`，闭合路径至少3点；角度、半径、线宽与编译器限制一致。程序不补默认闭合、不改坐标。Schema前检失败仍在Native派发之前。
- 复用DSH、原SourceLabelRevision/SourceGeometryRevision与所有Native/权限/批次/恢复/视觉/全部原图验收入口；未新增AgentLoop或CAD写入路线。

## 实际验证及限制

typecheck及82项定向测试通过，包含真实DSH/Harness装配但provider/源读取/Native均为明确fixture。空OCR后Main选择独立只读probe，既验证一致读取的可用入口，也验证两次读取分歧仍拒绝、0 Native写入。另有各primitive字段/混合字段/无默认注入，以及实际DSH缺closed在源编译之前拒绝、纠参后才进入编译的用例。

第一版新DSH fixture遗漏用于启用CAD工具装配的注册fixture，实际只走了一步，断言失败；补齐一个禁止执行的Native工具注册后重跑通过。旧失败日志保留，不改生产逻辑迎合测试。完整Node与smoke结果另补；Python/MCP未改变，不以旧Python数量充当本轮新测试。

最终Node24 `pnpm typecheck`、`pnpm test`1363/1363（0skip）、`pnpm smoke`通过；相对a2583eb新增19项，均属于新参数契约与空OCR复核路由，和BUG219撤下的写入试验无关。私有日志为`bug220-typecheck-retry.log`、`bug220-node-final.log`、`bug220-smoke-final.log`，定向修正后的82/82另存`bug220-targeted-retry.log`。本轮Python/MCP无代码变更，未重测。

真实82仍加载a2583eb，已实际完成另一单路径替换的2次Native确认，0unknown，但局部及整图仍有失败；本修复未热更新，待已知事务完成、严格保存核对和安全冷加载后验证。原35窗口、全局与最终DWG未全部通过，Issue20保持打开。

路由另明确保留历史源拒绝。分歧fixture再次发起完全相同的只读probe，旧拒绝立即返回、独立读者仍只执行1组，0 Native写入；不会把没有OCR候选用作重采样至通过的理由。
