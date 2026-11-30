# 只读标签复核与后续写入复用（BUG180）

2026-11-30，Issue #20 / Milestone 3，用户原始大图真实模型及AutoCAD联合验收。

## 已确认

真实Main在一组里读取完整标签路径后主动放弃：明确说明自己的局部看图次数已用完，不能确定孤立采样点是否属于该字形，因此不敢发起包含实际替换的refine-source-label。不是CAD冻结或API余额问题。原入口虽然会在写入前做独立源复核，但“复核与写入合并”的能力表达，不能满足Main只咨询独立读者、不派发Native的需要。

BUG179的新版路径图已在另一实际提案中被两位独立读者看到，源SHA匹配、PNG各自绑定；该数学排版提案两人均reject，仍未写入。它不是格式失败，也不能因为预览存在就升级通过。保留分歧及原图，不能把所有拒绝当成程序bug。

## 实施

在原修正阶段动态注册cader_review_source_label。输入完整有序IDs、原图bounds、暂定text/rotation；复用同一sourceLabelCandidate和两次独立原图/数值组复核，完全不派发CAD创建/删除。Main自身看图额度耗尽仍可显式调用；付费读者仍受原任务预算与源复核上限约束，该入口使用现有验证预留额度，没有增大任何上限。

通过只表示此提案的源字面值与路径归属得到支持；拒绝通过工具错误返回具体source_feedback，服务/资源/协议失败立即交回Scheduler，不能显示为批准。Main再决定是否提交相同refine-source-label；同一当前调用中复用对应源证据，实际写入仍重新做完整Native前后对账、权限/整批预算和ACK检查，并自动视觉及全图/DWG验收。

源证据缓存绑定真实源SHA、完整提案及有效路径几何摘要，几何变化重新独立读取。旧method/3拒绝仅在其PNG规格绑定的路径摘要一致时复用；不因新缓存格式重复采样同一拒绝。旧context/2证据不升级为method/3通过。缓存不是Native身份或权限授权，不跨Runtime继承CAD视觉通过。

新提案采用稳定字段顺序，避免同一提案的JSON属性顺序导致摘要不一致。已存在的部分ACK前缀保持原提案的字段顺序、target和证据摘要，只在语义完全一致时续原缺失叶；不改写旧绑定、不重复创建。

## 验证及剩余工作

typecheck、编译后标签Harness/迁移定向70/70通过。新增8项DSH+Scheduler fixture覆盖：0个Main看图额度下先只读后写、仅复核0Native、拒绝为错误且不重复采样、外来ID拒绝、几何变化重读、Native漂移阻断、服务失败立即交接，以及旧属性顺序的已确认前缀只补缺失删除。

首次定向67/69：只读/写入提案的属性顺序导致复用摘要失败，且单独concludeTurn未设置适配器handoff，服务错误多走一次Main步骤。修复后69/69；增加旧前缀兼容用例后70/70。旧失败输出保留。首次全量842/842、0跳过及smoke通过；随后把该只读入口纳入现有验证预留，最终复验另补。Python未改。fixture明确不是付费模型/CAD验证。

当前实机attempt46仍加载0e497a6，已自主完成新增路径替换及批次检查，0unknown，整图仍待验；新入口还未冷加载，不声称真实效果。原128M、原起点及11月30日23:00:48截止保持，原图和所有失败/屏障保留，没有修改AutoCAD-MCP产品。

私有证据：whole-sheet-20261127/bug180-*、attempt46模型公开回复与工具事件、quality.json。没有保存隐藏推理，仓库只提交脱敏结论。

BUG180最终复验：加入既有验证预留分类后，pnpm typecheck通过；pnpm test 842/842、0失败/0跳过；pnpm smoke通过。最终日志bug180-typecheck-final4.txt、bug180-full-test-final.txt、bug180-smoke-final.txt保留；未冒称新Python测试或真实新入口通过。当前实机继续旧已加载版本，0unknown，完整验收尚未通过。

BUG180精确提案绑定补齐：有效证据缓存还绑定完整提案SHA，微小bounds变化不能误用四舍五入后相同的缓存键。新增0.0004源像素框变化必须重读的Harness用例；typecheck、标签定向71/71、pnpm test 843/843（0失败/跳过）及pnpm smoke通过。此前842项及早期失败保留。日志bug180-typecheck-exact-proposal.txt、bug180-targeted-exact-proposal.txt、bug180-full-test-exact-proposal.txt、bug180-smoke-exact-proposal.txt为实际输出。新入口未在旧实机进程热注入，仍待安全冷加载。

17:16实机冷续验：attempt46经349344ms额外双文档严格Native核对，4120实体唯一对应；4116基线字段保持，4个替换与Source修订/ACK一致，Saved=true，保存DWG和只读重开一致、0unknown。正常结束writer73704及专用CAD61372，0额外Save；224保护文件与其它三个CAD窗口保持。BUG180 e38c2e0已推送，CI46383793052/46383783344成功，843项/类型检查/DSH组件smoke通过。grant47仅消费一次，writer69700/CAD71216真实恢复4120成功并加载新只读入口；75494937 tokens、2446步、30轮及原起点保留，128M/23:00:48截止不变。完整质量仍未通过。

本轮宿主启动检查先返回实例未就绪，但编排未据exit_code阻止下一步，这是执行疏漏。实际MCP握手前ready文件已生成，连接成功，唯一claim和完整恢复回执均保留，没有重新派发恢复请求或Native未知结果。以后须检查就绪成功再启动驱动。私有证据：attempt47-startup-review.json、attempt47-startup-completed.json、主机/驱动控制台及attempt47恢复回执；本次未修改源数据或绕过服务端就绪/授权检查。Source截图和旧失败不升级通过；新入口真实自主调用和最终整图验收继续验证。
