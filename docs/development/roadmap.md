# 阶段路线

## 2026-12-26 起 · 工程图纸整体正确性

用户确定下一阶段把研发重心从文字专项逐步扩展到整图。目标是让 Cader 理解工程需求、读取既有图纸、自主绘制和修改、检查工程错误，交付经过验证的可编辑 DWG。继续使用 DSH + Cordis 和 [CLI First](../architecture/cli-first.md)，沿用 [原生工程模型](../adr/0018-native-engineering-model.md)。

**当前在 Milestone 3 推进 [#32](https://github.com/codesknight/Cader/issues/32)**。[P3.30 至 P3.48](atlas/06-engineering.md) 从同源 DXF 联合检查扩展到真实图纸的跨资料族设备匹配、直连与垂直分支重建、连接复核与副本纠错。已接入跨工程设备类别表、独立网表分组诊断和单层多故障修复。[自建样图](../../benchmark/README.md) 的两处混合断线已验证复开、撤销和打印差分。来自七个来源的局部件组合图通过了七处修复和整批撤销。P3.43 在一张公开 EAGLE 整图上用随项目发布的 BOM 与 PCB 焊盘分网核对端子，49 组同网双断线注入有 42 组精确恢复，7 组拒绝。首个案例已在 AutoCAD 副本复开和撤销。P3.44 在相同注入集上恢复 49/49，新增保留集首测有 3/5 张进入试验，恢复 28/30。支持有引脚证据的双线接回和混合故障接触点诊断。P3.45 复测 199/200，原生模式支持沿多段接触路径定位误接。保留集剩余一组重叠导线拒绝。P3.46 从两张清册图提取 45 行可复核电缆记录，端子和签认仍无独立依据。P3.47 已验证三路同时脱离同一接点时的受限回接、复开与撤销。P3.48 跨作者四张新图首轮 2/4，库及丝印核对后 4/4，3,727 组带焊盘冲突的双断线均拒绝修复。下一步按以下优先级推进。图片重绘须分列识别、物理接触、网表及打印结果。文字识别作为专项维护。按任务、整页和错误类型分别记录，保留 [P3.29 的整页未通过结果](2026-12-26-p329-summary.md)。

### 当前优先级

1. **跨工程设备识别**。冻结新项目的符号库、设备清单和测试图，按工程族隔离。先解决定义与实际放置不一致、未匹配轮廓和小样本类别，分别统计漏识别、错分类、待复核。
2. **独立网表验证**。优先取得原生现场 DWG、配套设备清单和独立签认网表。公开项目的同版 PCB 分网只作交叉核对。对同一图交换部分端口构造反例，区分网络接错、位号不清和器件类别错误。
3. **多故障诊断**。继续验证无独立引脚的悬空接点、多跳短接路径和自然误接。证据不足时按受影响网络出报告，禁止将部分恢复当作整图通过。
4. **整图自主绘改**。从明确的设计变更要求生成局部绘改方案，检查设备与端口、变更范围和打印。用未参与优化的项目验证整页首轮成功、拒绝及撤销情况。

### 研发顺序与验收

| 工作 | 交付和退出条件 |
|---|---|
| 1. 固定需求与验收依据 | 每个任务明确输入版本、单位、页与图层、允许变更、保护对象和预期结果。区分新绘、局部修改、错误检查。缺少比例、位号或连接依据时记录待确认项。独立期望只供评测使用。 |
| 2. 读图与结构重建 | 原生 DWG/DXF 保留块、属性、坐标与布局。PDF 分离文字、矢量和嵌图，栅格图补足像素区域。按格式核对几何、符号、文字、图层和单位，单列未解析项。 |
| 3. 工程检查与错误定位 | 先用同源副本验证几何和独立网表，再扩展到无共同句柄的重绘图。对照端口表检查漏接、误接、悬空、交叉与接点，给出涉及的设备、端口和图元。未知连接不能计为正确。 |
| 4. 自主绘改与纠错 | 在授权工作副本执行，对照需求定位偏差、局部修改、复验或回滚。检查未选实体、保护线和选区外打印变化。遇到写入结果未知先对账，不自动重放。 |
| 5. DWG 交付 | 经真实 AutoCAD 另存、独立复开、读回目标实体、检查可编辑性和实际打印。各项必验条件分别报告通过、失败或未验证。任一必验项失败或证据缺失均不签发整图通过。 |
| 6. 跨工程验证 | 按工程与来源隔离开发集、训练集和盲测集，冻结首轮输入。分开统计整图通过率、误放行、漏接误接、修复回归、耗时和模型用量。历史回放、人工协助与自主首测分列。 |

### 并行工作与边界

- **文字专项**沿 [#56](https://github.com/codesknight/Cader/issues/56) 继续验证已读对小字的安全写回及新工程漏检。每次修改同时核对导线、块、文字位置和打印差分。
- **通用能力**沿 [#4](https://github.com/codesknight/Cader/issues/4) 建立 G01–G10 独立评分，沿 [#19](https://github.com/codesknight/Cader/issues/19) 和 [#20](https://github.com/codesknight/Cader/issues/20) 验证恢复和自主任务。单独记录完整 Headless、社区 TUI、真实模型与真实 CAD 的结果。
- **后续决策**按[离线数据计划](2026-12-22-corpus-plan.md)保留 P4 专用模型准入条件。基线稳定后再评估 Harness 优化、专业扩展、多后端、Web 和 CAD 内嵌。以上按验收推进，未规定工期或自动开放写入、训练、外发权限。

## 历史路线与当时状态（2026 年 11 月）

当前用户已确定 DSH；采用 CLI First，M0 目标是 Harness 与 CAD 能力集成。
先复用 DSH Headless、验证社区 TUI，随后形成 Cader CLI，最后开发 Web 与 CAD 内嵌。
完整阶段验收见 [CLI First 实施路线](../architecture/cli-first.md)。

| 工作项 | 当前状态 | 验收 / 下一步 |
|---|---|---|
| CADER-001 TS/Python workspace | 已完成本轮验收 | [Issue #5](https://github.com/codesknight/Cader/issues/5)，4/4 CI jobs 通过 |
| CADER-003 AutoCAD-MCP | 初次成功、稳定性未过 | [Issue #1](https://github.com/codesknight/Cader/issues/1)：干净后端复现 |
| CADER-004 DSH adapter/profile | 默认 loop / 官方 MCP / 真实角色模型只读已验证 | [Issue #2](https://github.com/codesknight/Cader/issues/2)：完整 Headless app、会话恢复与取消；Web 后置 |
| CADER-007 CAD 纵向闭环 | 固定计划真实闭环已过；模型驱动及真实故障条件待验 | [Issue #3](https://github.com/codesknight/Cader/issues/3)：图片计划、受控调度及故障验收 |
| CADER-010 基准评测 | G01–G10 规格 | [Issue #4](https://github.com/codesknight/Cader/issues/4)：独立 verifier / runner |
| REQ-003 持续过程记录 | 机制已验收 | [Issue #6](https://github.com/codesknight/Cader/issues/6)；后续每轮持续维护 |
| CADER-006 配置统一 / CLI First | 已验收，4/4 CI 通过 | [Issue #8](https://github.com/codesknight/Cader/issues/8)：configs 加载、引用与路线；后续功能见 #9 / #10 |
| CLI-001 社区 TUI | 已固定版本静态审查，运行兼容未验 | [Issue #9](https://github.com/codesknight/Cader/issues/9)：保留独立社区 profile 实测条件 |
| CLI-002 Cader CLI 基础 | 本地 bin/CMD、keyless help/version、裸命令退出语义与只读 exec 已实现 | [Issue #10](https://github.com/codesknight/Cader/issues/10)：跨平台入口测试与用户目录安装 |
| CADER-014 持续交互终端 | Node TTY/Readline、16命令入口、会话与上下文、引用、确认 Shell | [Issue #16](https://github.com/codesknight/Cader/issues/16)：Windows PTY及离线DSH通过；真实模型QUOTA，CAD打开/撤销尚无受控接口 |
| DOCS-001 开源CLI手册 | 独立中英文手册、文档导航与同提交同步规则 | [Issue #17](https://github.com/codesknight/Cader/issues/17)：安装、命令、配置、会话、脚本、能力限制及排障，随实现维护 |
| CADER-011 重绘评估 Skill | 调研后接入目录、角色、资源和 PNG 评估入口 | [Issue #13](https://github.com/codesknight/Cader/issues/13)：不包含完整 DWG 重绘引擎 |
| CADER-012 本地图片测试 | 14图输入、2例既有识别通过；图片重绘未执行 | [Issue #14](https://github.com/codesknight/Cader/issues/14)：固定几何实机基础已通过，图片计划与验收继续推进 |

Headless app、真实模型、视觉内容、取消/预算和实际 CAD 读写需要分别留证。
本轮 [#12](https://github.com/codesknight/Cader/issues/12) 交付只读用户任务、错误摘要与 Python UTF-8；
不是绘图能力。写入按[独立契约](../architecture/controlled-writes.md)在 #3 验收。
CLI 后续按原稿 CLI-003–010 逐项推进工程初始化、诊断、exec / JSONL、工作副本读写、
简单 REPL、配置与会话、受控 shell 和 Windows E2E；本轮按用户明确要求实现Cader终端，社区候选另保留独立兼容性验收。
CLI-012 评测与 #4 关联，避免重复实现。Gateway、动态路由和专业插件在基线建立后按需推进。

2026-11-19：[CADER-005 #7](https://github.com/codesknight/Cader/issues/7) 增加 YAML、两部分提示词、角色子树和真实只读/校准图验证。实际 CAD 预览、恢复和写入仍未完成；Web 移至后期阶段。

## 联合契约进展（2026-11-19 / #15）

Cader侧已具备程序写调度、任务业务状态、独立固定几何/文件/重开验收流程与读图证据门槛。
修订2/映射修订1已确认，专用profile与Cader独立固定几何HTTP实机闭环已通过，见[实机报告](../validation/2026-11-19-cader-cli-real-loop.md)。
下一步为模型计划的审核调度、图片事实到几何转换及DWG拓扑验收；#3的完整模型/故障条件和#14图片条件保持打开。
固定三实体成功不代表任意图片、真实模型规划或长期稳定性通过。


## 2026-11-20：用户纠偏后的优先级（#18 / v0.3.0）
1. Agent Can Act：持久MCP、实际schema、动态调用与程序权限（默认ask），优先于新UI/复杂协议/子Agent扩展。
2. Agent Can Draw：真实自然语言新建/图层/绘图/编辑/保存/查询，独立验收；COM受控重开与故障恢复边界另跟踪。
3. Agent Can Solve：图纸理解与复杂任务，在实际执行基线上推进。
4. Harness Optimization：上下文/路由/专家/Benchmark在核心链路稳定后推进。
真实Pro模型已自主完成基础绘图与保存，见[证据](../validation/2026-11-20-agent-execution.md)。旧M0/固定计划与视觉验收不自动视为v0.3全部完成。


2026-11-20 / #19：v0.4按可靠执行→视觉反馈→纠错推进。本轮Cader侧可靠性与图像路由代码已实施；实机揭示MCP文档就绪/RPC拒绝与导出延迟，完整P0压力/生命周期及P1视觉纠错未通过。批次审批、领域拓扑和更广Benchmark继续后置，不用通过的fixture替代这些门槛。

2026-11-20 / #20：最新用户优先级将任务状态机、自动质量门槛、视觉格式修复和任务审批前移。dev.2已实现这些Cader调度行为、局部批量补丁和串联端口图检查，未新增研究/多Agent平台。真实模型已自主调用视觉并修改，但完整电路案例仍失败；优先解决原生捕获、可信证据归并与冻结后安全核实，再扩大通用拓扑或专业研究功能，见[失败与边界](../validation/2026-11-20-autonomous-quality.md)。

dev.3按最新审计先修复Cader raw schema输入预检与误冻结路径、明确状态和恢复/输出。真实文字及自动视觉已复验；下一步仍为组件计数范围/计划质量、原生裁切与可信视觉闭环，保持完整质量门槛，不因参数修复而提前发布完整v0.4。

dev.4补齐旧缺参屏障的可审计用户复核及启动/模型前阻断；不自动解除真正未知、不迁移旧图权限。Drawing6仅做真实schema只读核对，未代替用户审定。完整质量、BUG-025、原生裁切和像素映射仍为后续门槛，#19/#20不关闭。

dev.5补齐文档内依赖预检及MCP部分实体清理，优先减少可避免错误；模型额度/规划失败独立报告。用户后来已批准Drawing6归档，Drawing2部分执行证据仍保留。要覆盖丢回执/进程崩溃，下一步复用现有managed profile原生事务、持久operation ID/终态对账并扩展实际几何覆盖，不能靠取消屏障或仅查实体数量放行。原生捕获/计划约束/完整质量继续单列，不重建AgentLoop。

dev.6补齐显式手稿像素、结构观察、原始需求/新图/目标DWG绑定与双图验收，实际新图/保存/独立重开已证实。质量仍需改进计划坐标与实际几何一致性、拓扑修正；最终真实模型QUOTA后保留失败，不以fixture替代完整自主质量验收。优先完善此执行基线，#20保持打开，不增加研究平台或新AgentLoop。见[分层记录](../validation/2026-11-21-reference-redraw-fix.md)。

2026-11-22 / dev.7：两个本地真实用例（参考图→新图→DWG→只读重开，以及电源/灯泡自主绘图）通过。已修复源标注漂移、无关全局视觉不确定性、计划自加条件及MCP截图清理；仍保留旧未知屏障和所有失败。未证明任意图、长期压力、并联拓扑或完整v0.4，#19/#20保持打开。
