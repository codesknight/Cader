2026-12-03 / #20 / 渐进Main low配置：Node24 pnpm typecheck、pnpm test1501/1501（0skip）、pnpm smoke通过，日志reasoning-low-typecheck/tests/smoke。模型/服务和8192输出未改，原off路由的显式fixture仍通过。当前实机off在72轮安全边界前累计184323165tokens/5046步、无新几何写入，仅新恢复；已请求同owner安全保存，下一warm resume重新加载low。须核对实际model.route及有效源/Native/视觉改善，不把数据配置或离线通过当成效果；未改Python/MCP。

2026-12-03 / #20 / BUG234：Node24 pnpm typecheck；node --test dist/tests/unit/source-label-spacing.test.js dist/tests/unit/source-label-confirmation.test.js dist/tests/unit/source-label-revision.test.js dist/tests/unit/source-label-harness.test.js，168/168；pnpm test1501/1501（0skip）；pnpm smoke通过。当前纯源空格等价/raw保留、真分歧/旧版/绑定/墨迹门、真实DSH+Scheduler缓存正反例覆盖（模型/源/Native为确定性fixture）。新增较新真拒绝必须0读取0写入。早期错误的门层预期、tuple类型及未按生产canonical哈希的fixture失败保留，后者由反例暴露，修正后通过。实际旧45拒绝只读复放仍全部保留，新谓词0待问，0CAD/0模型；不是新版writer已加载。Python/MCP产品未改，CI与原图新版实机另记。见[记录](2026-12-03-source-label-spacing.md)。

2026-12-03 / #20 / BUG233：Node24 pnpm typecheck通过；node --test dist/tests/unit/source-label-query-feedback.test.js dist/tests/unit/source-label-harness.test.js，68/68；pnpm test1485/1485（0skip）；pnpm smoke通过。真实DSH+Scheduler空组拒绝的结构化事实进入下一模型请求，安全重查后原完整迁移/验收仍执行；70路径/4097顶点拒绝、非法cause隔离、缺能力不宣称入口及状态不变覆盖。初版误用scope外fixture导致1失败保留，另加合法空隙scenario后通过。模型/源/Native为确定性fixture，不能当新版实机或整图通过；旧91继续。Python/MCP产品未改。详见[记录](2026-12-03-label-query-feedback.md)。

2026-12-03 / #20 / progressive-drawing复合标注分解：`pnpm typecheck`、`pnpm test`（1480/1480，0skip）、`pnpm smoke`及`git diff --check`通过；smoke为DSH组件fixture，非付费模型/真实CAD。仅修改既有Skill资源及记录，无新测试镜像Markdown内容。实际Main加载哈希和选择效果待核，原始35窗口/全局/DWG尚未验收。Python/MCP产品未改，不重复其测试。私有日志`compound-skill-typecheck.log`、`compound-skill-tests.log`、`compound-skill-smoke.log`。

2026-11-25 REQ-045：最新typecheck、201/201测试、DSH组件smoke通过。覆盖MALFORMED_RESPONSE响应恢复的已确认/未知/耗尽边界、CAD视觉4请求×2轮无假通过，规划确认保持同轮。第33轮65确认/0unknown因格式损坏停止并保存18841字节待验DWG，第34轮明确源分歧0写入停止；同图第35轮执行中，尚未宣称完整交付。

2026-11-24源网仲裁前置：最新197/197、typecheck、DSH组件smoke通过。新增明确分歧实际DSH恢复原分组/三方冲突拒绝、漏项去重、Scheduler源分区反驳固定契约时不做无效几何修正。第32轮源期望不匹配97确认/0unknown且待验DWG20378字节保留，第33轮同原图实测继续。

2026-11-24规划分段/格式修复：最新194/194、typecheck、DSH组件smoke通过。新增源布局保持端子分组且记录规范化、真实DSH读取每轮3请求/两轮6失败仍uncertain、确认覆盖后仅标记人工解决并保留原failed。第31轮实机9标签+1连接分段确认及紧凑规划通过，源读取31次/30错误消耗132万Token导致待验；第32轮原图完整回归执行中。

2026-11-24复核预算/异常保存：最新192/192、typecheck、DSH组件smoke通过，源工作器不挤占Agent/最终视觉额度、受控视觉异常保存pending均覆盖。完整套件CLI帮助项曾耗时8336652ms，原因未证实；单项复验5956ms通过，不将墙钟异常冒充模型/AutoCAD故障。第30轮完整原图仍执行。

2026-11-24标注关联/确认增量：最新191/191、typecheck、DSH组件smoke通过；偏移框一对一关联、SI冲突保持uncertain、clear读取与真实用户值绑定、持久化失败回滚均覆盖。第29轮使用修复前代码继续留证，尚未当完整通过。

2026-11-24器件覆盖增量：最新typecheck、190/190测试、DSH组件smoke通过。新增器件位置/端子匹配、索引保留、非法假器件及实际DSH漏项补录；同一原图第29轮实机执行中，第28轮规划失败无CAD写入。

2026-11-24追加独立检查：第27轮自动11/11及原生同hash DWG重开77实体通过，8组网表及5类9处文字匹配，但独立源外观/闭合轮廓不符，完整质量仍失败；不能将自动quality=true与文件可读当作严格源图验收。BUG-062契约修复后188项/typecheck/smoke通过，第28轮执行中。

# 测试记录

2026-12-02 / #20 / BUG232：Node24.9.0/pnpm11.28.5，`pnpm typecheck`、64项几何端口定向、`pnpm test`1480/1480（0skip）及`pnpm smoke`通过。新增实际DSH+Scheduler夹具核对命名端点通过原完整迁移与视觉流程，模型/源/Native为确定性fixture。实际大图的组/报告哈希离线诊断0模型/0CAD；新版本未加载，真实端口引用、原35窗/全局/DWG仍待验。Python未改未重测。详见[BUG232](2026-12-02-geometry-port-references.md)，私有日志`bug232-typecheck-final.log`、`bug232-targeted.log`、`bug232-node-full.log`、`bug232-smoke.log`。

2026-11-24 REQ-045：`pnpm typecheck`、`pnpm test` **188/188**、`pnpm smoke`通过；smoke为真实DSH组件/确定性模型，不冒充真实模型或CAD。原始电路手稿多次真实模型+AutoCAD记录已保留：一轮完成21单元、95 committed/0 unknown，DWG23071字节/83实体经原生同hash副本只读打开及几何/文字核对，但质量待验（不是完整通过）。最新质量回归仍执行，见[逐次实际结果](../validation/2026-11-24-reference-circuit-fix.md)。此轮未修改独立AutoCAD-MCP或Cader Python产品代码；不把以前Python结果冒充本轮新验收。

2026-11-24 REQ-044只读审计：核对手稿重绘quality/events/verification、模型8192输出上限、目标DWG不存在、1个绘制模型步骤/0派发/0unknown及正常会话锁；源码验证多端/串联Schema缺口和首4标注覆盖。查看授权原图，未调用MCP/模型/原生CAD，未执行恢复或运行时变更；本轮不新增回归通过声明，原始失败保留。[记录](../validation/2026-11-24-reference-circuit-audit.md)。

## 2026-11-24 REQ-043：截图恢复与视觉状态

实现提交043fc93 / 736d40b远端CI：[Cader push 45334340149](https://github.com/codesknight/Cader/actions/runs/45334340149)、[PR 45334346010](https://github.com/codesknight/Cader/actions/runs/45334346010)及[MCP push 45334329245](https://github.com/codesknight/AutoCAD-MCP/actions/runs/45334329245)、[PR 45334339162](https://github.com/codesknight/AutoCAD-MCP/actions/runs/45334339162)全部success。CI不调用付费模型/真实CAD，另与下列显式实机结果分记。

最终本地 `pnpm typecheck`、`pnpm test` **139/139**、`pnpm smoke` 通过，`cader -v` 为0.4.0-dev.11；手册131本地链接/22锚点与diff检查通过。新增真实DSH业务结果×/!/✓、截图失败不计模型请求、真实stdio关联/错文档/错nonce/状态不一致/legacy冻结与未识别文档的无变更预检证明；fixture不冒充真实CAD。MCP独立全量pytest **246 passed/33 skipped**，5个改动Python文件isolated ruff I/F通过，发现基线仅export_current_view更新；Cader自身Python未改。

4轮均用显式`pnpm live-smoke --mcp configs/mcp/AutoCAD.local.yaml --quality --task "新建画布，画一个房子，红屋顶蓝墙，旁边有棵大树，儿童绘本风格。"`，无固定绘图计划。两轮完整成功5/5、8/8，36/35确认/unknown0；一轮先遇Layers.Add，保留unknown后修复方法解析；另一轮截图全部恢复正常，视觉仍风格uncertain，3轮修正后pending，未标为通过。两张复杂图共10次独立原生导出全部恢复/清理核对通过，不当成10次完整模型验收。仅关闭自建无unknown图，Drawing17及失败Drawing18和旧屏障/审计保留。[运行ID、hash、代码与限制](../validation/2026-11-24-capture-restoration-fix.md)。CI/提交后续补记；完整DSH app profile、任意任务和旧图解冻均未宣称通过。

2026-11-24 REQ-042只读排障：读取用户附件、quality/events/execution/锁及相关源码，核对6模型步骤、48确认CAD操作、51读回实体、402ms导出失败、视觉启动/图片请求/报告均0、预算未耗尽、无目标PNG。未运行模型/原生CAD、未重放或恢复；运行时代码未变，本轮未新增回归/真实绘图验收，旧123通过不覆盖本次导出异常。屏障SHA256为BD0DCFD61D19571427BB16C9528170EACA3E7FAE9A5C6071339417B27DC36045，未改写。[审计](../validation/2026-11-24-house-capture-audit.md)。

## 2026-11-18：DSH 切换

环境：Windows；便携 Node 24.9.0、pnpm 11.28.5、DSH 0.2.2-rc.4、Cordis 4.1.0；
Python 3.11.15、MCP SDK 1.28.1。配置与完整性哈希见两个锁文件。

| 检查 | 命令 | 实际结果 |
|---|---|---|
| TS 编译和类型 | pnpm typecheck | 通过 |
| DSH 组件 / 插件 | pnpm test | 2 passed：6 个 smoke 检查；后置 allow 无法绕过 guard |
| DSH CLI 与日志 | pnpm smoke | 6/6 检查通过，配置/事件/验证/摘要已写入 .cader/runs/ |
| Python lint | uv run --project cader-mcp ruff check cader-mcp | 通过 |
| Python format | uv run --project cader-mcp ruff format --check cader-mcp | 通过 |
| Python 测试 | uv run --project cader-mcp pytest -q cader-mcp/tests | 8 passed |
| MCP 协议 fixture | uv run --project cader-mcp cader-mcp smoke | 3/3 检查通过 |
| Windows / Linux CI | .github/workflows/ci.yml | 4/4 jobs 通过：Python MCP + DSH 组件各覆盖 Windows/Linux |
| 完整 DSH app / 真实模型 / 图像 / CAD 写入 | 未执行 | 保持 M0 待验证 |

DSH fixture 覆盖实际组件装配、参数 schema 校验、合成写入拒绝、预取消、事件和插件卸载。
预取消不触发普通 tools/result；CLI 单独记录取消。fixture 不计入真实 CAD 成功率。

## 历史基线（回填）

提交 `54d2ebf`：原 Deep Agents 基线 9 项 Python 测试通过，Windows/Linux CI 通过。
旧 runtime 已退出当前 CI，不将其 9 项计入迁移后的用例数。
实机：最初 tools/list 36 个工具、list_layers 2 个图层；之后两次 TimeoutError，仍未关闭。
详细证据见 docs/research/smoke-2026-11-18.md；本轮没有重跑实机或修改 AutoCAD 状态。

## 远端验收证据

代码提交：`ce7e9ce`。CI：[run 44324330594](https://github.com/codesknight/Cader/actions/runs/44324330594)，4 个任务全部 success。
DSH 原始组件 smoke 日志作为各平台 CI artifact 上传；该 CI 不执行真实模型或 AutoCAD。

## 2026-11-19：YAML / 真实 DSH / MCP

- TypeScript 配置与运行测试：9 passed，typecheck / frozen lock 通过；新增配置秘密隔离、非法 YAML、Pro 图像拒绝、5 槽队列、realpath 越界和实际 DSH loop 的离线消息/预算测试。
- 真实 CLI 7/7 检查通过：MCP 发现、实际 AutoCAD 只读调用、子返回主、主完成、子无委派入口、图片输入、独立视觉验证。
- 实际子 Agent 并行峰值 2；7 个 fixture 子任务测得峰值 5，无泄漏槽位。
- 图像测试为合成校准图，通过附件服务输入；不声称 MCP CAD 图片链路或图纸识别性能已验收。
- 实机上游 HEAD c9a348d1，既有 web 改动保持原样，MCP 发现 36 工具；没有 CAD 写入。
- CI 无密钥、无付费请求；真实运行输出仅在 .cader/runs。详见 docs/research/smoke-2026-11-19.md。

本轮 Python lint / format、8 项测试、协议 smoke 3/3，以及 DSH 组件 smoke 6/6 均通过。远端 [CI run 44353967017](https://github.com/codesknight/Cader/actions/runs/44353967017) 的 4 job 全部通过，对应提交 325a6cf。

## 2026-11-19：configs 迁移 / CLI First（#8）

环境：Windows、Node 24.9.0、pnpm 11.28.5；依赖锁未改。

| 实际检查 | 结果 |
|---|---|
| pnpm typecheck | 通过 |
| pnpm test | 9/9；实际 DSH loop 在无 provider I/O 下加载 configs 中的 Static 和 Skill，验证两阶段消息、角色隔离及共享预算 |
| pnpm smoke | 组件 fixture 6/6；本地记录 .cader/runs/dsh-component-2026-11-18T17-19-18-307Z-32c25bd6-f91c-4905-b6f9-645fc931b8dc |
| pnpm models | 三个 YAML profile 和运行配置有效，只输出 credentialConfigured，不发 API |
| loadMcp：configs/mcp 下 example 与 local YAML | 相对 cwd 与预期相邻 AutoCAD_MCP 一致，本机 command/cwd 存在；无进程启动 |
| uv run --project cader-mcp python：load_server | 三个迁移 JSON（HTTP 示例、stdio 示例、本机）有效，本机路径存在；无 MCP 连接 |
| git check-ignore | .env、configs/mcp/AutoCAD.local.yaml、configs/mcp/python.local.json 均忽略 |
| 新 CLI 原稿 SHA-256 | 与 D:/ChromeDownload/Cader_CLI_Design.md 一致；原稿不格式化 |
| 真实 API / CAD、社区 TUI、正式 cader bin / exec | 本轮未执行或未实施；不计入通过项 |

本轮不改 Python 源码，完整 Python lint / format / 8 项测试 / 协议 smoke 交由现有 Windows/Linux CI 回归。
原研究报告及历史日志的旧路径为当时证据，不作为当前命令示例；当前命令以 README 与 model-configuration.md 为准。

远端验收：提交 `08da13b`， [CI run 44357754943](https://github.com/codesknight/Cader/actions/runs/44357754943) 的 4 jobs 全部成功，覆盖 Windows/Linux DSH 与 Python。
发布前实际凭据扫描 26 个暂存文件、泄漏 0；10 个迁移文件逐字节一致；25 个当前变更文档相对链接有效；git diff --cached --check 通过。

## 2026-11-19：双语 README 与封面（#11）

- Windows / Node 24.9.0 / pnpm 11.28.5：pnpm typecheck、pnpm test（9/9）、pnpm run doctor 和 pnpm smoke（6/6）通过。
- README.md / README.zh-CN.md 的 48 个本地文件链接及自定义导航锚点有效；4 组 shell 块一致；pnpm 命令对应当前脚本，未把规划中的 cader 命令写成可用入口。
- PNG 签名和尺寸检查：2172×724、3:1、1,516,186 字节。已检查生成图中的 Cader / An extensible CAD agent / CLI FIRST 文案与构图；生成方式和最终提示词可追溯。
- pnpm doctor 首次验证执行了包管理器内置诊断，并非 Cader。更正 README 为 pnpm run doctor 后返回 Cader ok:true、DSH 0.2.2-rc.4 与 Node 版本；保留该发现于 BUG-004。
- 本轮不改 TS/Python 源码、不新增测试依赖。真实模型/CAD 未重跑；Python 全套由现有跨平台 CI 回归。
- GitHub GFM API：英文/中文各保留 4 张图片、4 张表格、1 个折叠区、语言切换及 pnpm run doctor。辅助检查最初误写 5 张表，核对文档实际结构后修正为 4，再次通过；不是渲染器丢表。
- 浏览器截图/点击视觉验收未执行成功：IAB 两次超时，Windows Computer Use 因无法可靠确认 URL 停止；保留该限制，不以 API 结构检查代替视觉通过。
- 发布前 8 文件凭据扫描泄漏 0；提示词文件末尾空行导致一次 diff --check 失败，修正后通过。
- 远端提交 0a417b2：[CI run 44360225897](https://github.com/codesknight/Cader/actions/runs/44360225897) 的 Windows/Linux DSH 与 Python 共 4/4 jobs 通过。

## 2026-11-19：CLI 反馈维护（#12）

- Node 24.9.0 / pnpm 11.28.5：typecheck 通过；13 项 TS 测试通过；组件 smoke 6/6；pnpm run cader --help 实际可用。
- 真实 DSH loop 的离线 QUOTA：覆盖 provider finish(error) 和抛出 LlmError 两条通路，故障同时注入清理异常；exec/live-smoke 的终态和 verification 保留 QUOTA/source/provider hint，事件与报告无 fixture 密钥。工具发现成功与 provider 故障独立。
- 用户任务实际进入模型消息，输出中文结果；工具 schema 保持只读范围。CLI 子进程在仓库外、无配置/凭据条件下验证帮助与空任务/缺失参数/未知 --write/烟测 --task 拒绝。
- MCP 启动异常、ConfigError 和不可信错误码覆盖来源区分与脱敏。
- Python ruff check/format 通过；10 项 pytest 通过；MCP 协议 smoke 3/3。新子进程在 PYTHONUTF8=0、PYTHONIOENCODING=gb18030 下验证重定向 JSON 及 stderr 中文可按严格 UTF-8 解码。
- 初次 TS 检查中，spawnSync 收到 URL 类型、CLI 测试路径多退一层导致失败，已修正；首次 thrown LlmError 漏报根因，补 agent/error 后通过。没有把这些初次失败记成成功。
- 本轮没有真实 API/CAD/写入测试。用户反馈的 QUOTA、40 工具及旧 GB18030 字节为外部实测线索，未声称本轮实机重现。
- 远端验收：实现 `92b79dd`，[CI run 44460992169](https://github.com/codesknight/Cader/actions/runs/44460992169) 的 4 jobs 全部通过，覆盖 Windows/Linux DSH 与 Python；22 文件实际凭据扫描泄漏 0，55 个本地文档链接和暂存 whitespace 检查通过。

## 2026-11-19：Skill 目录与重绘评估（#13）

- Windows / Node 24.9.0 / pnpm 11.28.5：typecheck、18 项 TS 测试、组件 smoke 6/6 通过；pnpm run cader skills list 与 skills show ... --resource assessment-format 实际输出正确 JSON。
- 新增 5 项有效场景：目录/角色/未注册文件；禁止脚本字段、重复名称、路径和大小；目录链接越界；坏 Skill/PNG 在 MCP/模型工厂前拒绝；真实 DSH loop 中的选定 Skill、按需资源、PNG 附件与只读 schema。
- CLI 进程在仅有 Skill 文件、没有 models/runtime 配置且无 API key 的临时工程中，list/show 成功；验证确定性发现不依赖 provider。
- 图片链路测试使用已存在的合成校准 PNG 和离线响应，不评估视觉正确性；只验证附件/上下文传递和权限。PNG 预检为边界、大小和头信息检查，不宣称完整解码或图像质量分析。
- 未执行上游脚本、真实 API/CAD、DWG/PDF/DXF 重绘或视觉指标计算；10 脚本的检查为静态分析，非第三方测试通过。
- 不改 Python 代码或依赖；完整 Python 回归由现有 Windows/Linux CI 执行。原设计、密钥与相邻 MCP 仓库未修改。
- 实现 `cda8c75` 的 [CI run 44462708123](https://github.com/codesknight/Cader/actions/runs/44462708123) 共 4/4 jobs 成功：Windows/Linux 的 18 项 TS、10 项 Python 及各自 smoke、Python lint/format 均通过。发布前实际凭据扫描 22 文件泄漏 0，63 个文档链接/锚点和暂存 whitespace 检查通过。

## 2026-11-19：用户图片与后端实测（#14）

- 原始资料16文件哈希前后相同；14/14 PNG/JPEG边界/头/大小预检通过，2 DWG未解析。
- 实际deepseek-flash经DSH/官方附件服务：2/2代表性识别案例通过事先独立期望。期望未进入模型任务，没有CAD工具或委派调用。不是全量14图识别，也不是绘图评分。
- 实际MCP：40工具，get_backend_status成功，COM后端不具备atomic batch/分页或当前受控文档/revision契约；实际CAD写入、保存和重开未执行，保留阻塞。
- 本地pnpm typecheck、20项TS、组件smoke6/6通过；新增头信息测试不是完整JPEG解码，真实JPEG请求才提供附件兼容证据。
- runner默认离线测试无Key；测试--live的缺凭据路径使用独立临时工作区和空Key，在provider装配前失败，无真实API请求，并验证独立期望快照。
- 原始运行、清单、任务与期望均在.cader；公开报告只保留聚合结论。根tests/images被忽略，不上传用户数据或将其放入CI。
- 远端：实现855b10a，[CI run 44467176367](https://github.com/codesknight/Cader/actions/runs/44467176367) 的4/4 jobs全部成功（Windows/Linux TS20项、Python10项及smoke）。20个暂存文件实际凭据扫描泄漏0；66个文档链接/锚点及暂存whitespace检查通过。

## 2026-11-19：受控执行与读图回归（#15）

- Node24.9.0/pnpm11.28.5：pnpm typecheck、pnpm test（32/32）通过；新增请求schema后最终复验另记。使用缓存依赖的pnpm install --offline已通过。
- 固定几何的内存MCP fixture覆盖新建→批处理→查询→保存→重开→再查询；合成文件明确不是真实DWG。覆盖授权/审核哈希/COM/操作缺失/路径/覆盖拦截，未知冻结、跨profile锁、只读对账、已知回滚、错误实例/请求/revision/几何/hash/重开、未知实体及分页循环。
- 合成事实回归覆盖OR/XOR、遗漏标签、110→1100、猜图号、错误跨线、unknown非null和缺少物理尺度；通过只代表校验器拒绝这些输入，不代表模型已看懂用户原图。
- 实际Sharp crop/rotation和仿射映射、源文件hash不变；实际DSH loop区域工具、请求图变体和Skill hash事件通过，无付费请求。公开schema、keyless CLI和只读工具边界测试通过。
- 真实MCP仅get_backend_status，当前COM，退出3/HTTP_BACKEND_REQUIRED，runtime_write_available=false，artifact=null，无写入/保存/重开；证据.cader/runs/managed-f47d2131-6938-410f-a7a4-a689e54c3d3c/verification.json。本轮不改MCP代码、配置或默认后端。
- Python源码未变；Windows/Linux完整Python lint/format/pytest/协议smoke由CI验证。真实HTTP、完整DWG与复杂图片识别未执行，保持未验收状态。
- 最终本地复验：pnpm install --offline --frozen-lockfile、pnpm typecheck、pnpm test（32/32）、pnpm smoke（6/6）通过。发布前增加拒绝未支持几何属性的验证后再执行必要复验；不重复付费模型或真实CAD写入。
- 实现提交d061b55已核对完整tree/commit并非强制同步GitHub；[CI run 44475849146](https://github.com/codesknight/Cader/actions/runs/44475849146) 的Windows/Linux DSH与Python共4/4 jobs成功，包含32项TS、10项Python及各自smoke和Python lint/format。
- 最后几何属性拒绝分支新增后，本地typecheck、32项TS、smoke6/6复验通过。发布前39文件实际凭据扫描0泄漏、15个Markdown的59个本地链接有效、暂存whitespace检查通过。
- 新增schema导出和请求校验均已进入上述CI；真实模型/复杂图片识别、真实HTTP写入及DWG闭环未执行，不标为通过。BUG-008的业务状态修复已由远端CI验收；BUG-010及#3/#14的实机门槛保持开放。

## 2026-11-19：MCP对齐修订2（#15）

- 本轮只执行离线验证；原始MCP文档及例子只读参考，不执行其check_cader_contract脚本，不调用真实MCP、模型或CAD。
- pnpm contract:export通过，生成draft_revision=2及schema/examples文件SHA-256，fixture含18个schema、11个操作对账和1个请求审计向量。hash不是Bridge原生去重hash，双方协议仍未冻结。
- pnpm test初次完整运行38/38通过；后续CLI阻塞原因与锁标记补充后最终复验见下。定向受控调度10项先前通过，包含只读重开、权威失败revision、非零初始revision与输出目录。
- 共享向量与运行时校验、schema导出/CLI一致及manifest精确字节校验均已覆盖；组件传输使用内存MCP及合成文件，非DWG。旧/篡改journal不得启动MCP连接。
- 新测试初次typecheck因assert.throws的undefined参数不满足Node类型定义失败，改为Error谓词后通过；保留该记录，不当作产品运行失败。
- 最终本地复验：pnpm typecheck、pnpm test（38/38）、pnpm smoke（6/6）通过；uv run --project cader-mcp cader-mcp smoke（离线协议3/3）通过。Python smoke有既有Pydantic lifespan前向引用警告，没有抑制或归因到本轮协议。
- 旧journal的真实CLI子进程返回退出3和LEGACY_REQUEST_REQUIRES_REVIEW，不建立MCP连接；失败核验锁标记、只读重开和请求审计补充均已进入本次最终复验。完整Python lint/pytest留给跨平台CI，Python源码未改。
- 远端实现eed2f33：[CI run 44480295260](https://github.com/codesknight/Cader/actions/runs/44480295260) 的Windows/Linux DSH及Python共4/4 jobs成功，含38项TS、10项Python、组件/协议smoke及Python lint/format。
- 发布前26文件实际凭据扫描0泄漏、11个Markdown的69个本地链接有效、schema/examples暂存字节与manifest一致、whitespace检查通过。普通git push因既有127.0.0.1:10809代理未监听失败，使用既有API回退核对完整tree/commit后非强制推进，未改系统代理或覆盖提交。
- 本轮无真实MCP/模型/CAD请求。schema与例子的Cader验证通过不等于MCP profile已实现或双方冻结；#15/#3/#14的真实验收条件继续开放。

## 2026-11-19：Cader原生CLI实机（#15）

- 实际pnpm build后，在专用HTTP实例运行node apps/cli/dist/index.js cad-test --backend http --mcp <私有运行profile> --plan benchmark/fixtures/managed-geometry.plan.json --output <新的.cader/artifacts DWG> --authorize-write。单次派发，exit0，8动作/4变更均confirmed，业务成功及verification passed。
- run managed-797c993f-798b-4bca-8df6-00f479854f54，31988字节真实DWG。独立读取磁盘摘要、另起DSH/stdio客户端查询源图及只读重开图通过；三实体所有受限参数匹配，unsupported为空；源/验收document_id不同。
- 首次额外源图读用revision16被拒，权威状态为25；仅刷新状态并读取后通过，未重放写入。源文件事件序号在保存/重开后可能不同，未逐事件分析具体增量来源。
- source.before与实测结束128 tracked文件逐字节hash相同；16用户输入hash不变，14图片输入有效、2DWG不解析/不开原图。共享snapshot e239266e/9e33ab75未改，安装DLL与settings前后相同。
- 首次启动/ROT身份拒绝、界面激活失败、收尾辅助依赖/信封守卫及RPC拒绝均见实机报告，不删除失败。成功实例只关闭3张自建图，正常Quit后无acad，写锁已释放，产物保留。
- 真实CAD仅此固定计划：未调用模型、未图片重绘、未真实写响应丢失注入。原MCP团队两轮验收属于外部证据，与本轮独立运行分开。原始完整日志和私有资料仅留.cader；仓库只提交合成图元的脱敏摘要。
- 文档/配置维护后本地pnpm typecheck、pnpm test（38/38）、pnpm smoke（6/6）通过；新增AutoCAD.managed.example.yaml实际经loadMcp解析，入口与两项env引用正确。没有新增与实现镜像的测试或修改运行时策略。
- 原schema e239266e和cases 9e33ab75仍完全相同，hash manifest未改；当前无acad进程。完整Python回归由跨平台CI执行，Python源码未改。
- 发布验收：提交3d471ea，[CI run 44525767262](https://github.com/codesknight/Cader/actions/runs/44525767262) 的Windows/Linux DSH与Python共4/4 jobs成功，覆盖38项TS、10项Python及各自smoke/lint/format。
- 发布前15文件扫描实际模型密钥和Bridge令牌两类凭据，泄漏0；82个本地文档链接有效，暂存whitespace通过。原始资料、DWG、完整request_json和私有日志未提交。普通Git因既有未监听代理失败，核对完整tree/commit后非强制API同步，不更改全局代理。


## 2026-11-19：持续终端与CLI入口（#16 / #10）

- Node24.9.0/pnpm11.28.5：pnpm install --offline通过；最终pnpm typecheck、pnpm test（44/44）、pnpm smoke（6/6）通过。新增6项测试含实际DSH loop与确定性模型，无付费请求。
- 新增测试初次把返回false误断言为undefined失败，修正测试后通过；没有隐藏最初失败。多轮历史/选择/域上下文、无工具压缩、取消后继续、resume、路径/hash变化和跨chunk凭据脱敏均通过。
- 用户Shell真实子进程验证中文UTF-8、逐条确认、deny/非TTY无批准、20秒Sleep取消，输出没有进入模型历史。会话/引用检查点与DWG能力缺口明确测试；不执行CAD。
- Windows实际PTY：TERM=dumb初期未启用Node原生Tab编辑，定位Readline简化分支，保留原生补全并加入提示；VT环境TERM=xterm-256color/FORCE_COLOR=1下，彩色CADER、/con→Tab→/context、中文、Shell确认、Esc取消及后续输入、保存退出通过。
- 实际安装：管理员所有的Node全局目录返回EPERM，没有改ACL；选择已在PATH中的用户.local/bin安装cader.cmd，cader --version及--help通过。不改PATH/PowerShell策略，无需pnpm.ps1。
- 一次真实TUI模型请求返回QUOTA，错误根因正确显示且界面继续运行；停止后续付费探测。真实模型多轮成功、实际Agent PTY取消、窗口resize、社区profile、真实CAD不标通过。
- 原始session/events/PTY诊断仅在.cader；公开[验证报告](../validation/2026-11-19-interactive-terminal.md)只包含合成用例结论。Python未变，完整Python检查由跨平台CI执行。CI结果待发布后补记。

- 发布验收：实现c68dffc的[CI run 44539527045](https://github.com/codesknight/Cader/actions/runs/44539527045)，Windows/Linux DSH及Python共4/4 jobs成功，覆盖44项TS、10项Python、组件/协议smoke及Python lint/format。Linux实际直接执行100755的bin/shebang通过。
- 暂存30文件实际模型凭据扫描0泄漏、79个本地Markdown链接有效、whitespace检查通过。Git push仍受既有未监听代理阻塞，核对完整tree/commit后以既有API回退非强制推进，未更改全局代理。


## 2026-11-19：CLI公开使用手册（#17）

- 文档及规范变更；Node24.9.0/pnpm11.28.5的pnpm typecheck、pnpm test共44/44通过。无Harness/Python源码变更，不新增镜像测试或调用付费模型。
- 本地私有审查脚本.cader/check-cli-manual.py核对两种语言的16根Slash、11个单次命令族及18个参数名；实际运行13次CLI子进程：裸非TTY、help、version、doctor、models、skills list/show/resource、cad-contract、harness-smoke、redraw阻塞、非法选项、chat --stdio。
- stdio会话覆盖16根Slash的离线分支，MCP未选择，/compact为空会话不发请求，Shell被deny拒绝；未做真实模型摘要、实际MCP连接或CAD操作。已有交互/DSH回归另由44项测试执行，不将示例核对计为真实CAD验证。
- harness-smoke六项组件检查通过；redraw返回退出3/WRITE_CAPABILITY_UNAVAILABLE且artifact=null，非法选项退出2。校准图裁剪示例在原图边界内。
- 初次完整手册检查167个相对链接、24个文档锚点有效，语言切换互通；最终记录追加后再查。原始检查JSON/会话在.cader，不上传私人输入或历史会话。Windows/Linux CI待发布后补记。

- 发布验收：实现fb2d766的[CI run 44551809258](https://github.com/codesknight/Cader/actions/runs/44551809258)共4/4 jobs成功，Windows/Linux 44项TS、10项Python、DSH/协议smoke及Python lint/format通过。最终手册与日志检查171个本地链接、24个锚点有效，16个暂存文件实际模型凭据扫描0泄漏，whitespace通过。
- 普通push因既有127.0.0.1:10809代理未监听失败，核对完整tree/commit后通过既有API回退非强制推进，未更改代理或覆盖提交。真实模型/MCP/CAD未执行，文档验证不改变历史能力验收。


## 2026-11-20：v0.3 Agent Execution Enablement（#18）
- 首次pnpm build/typecheck在PATH Node22.19执行，出现引擎警告；不作为受支持环境验收。随后切换24.22.1并最终使用仓库私有Node24.9.0，pnpm11.28.5。
- 独立MCP真实发现44工具；new_drawing/list_layers/query_entities创建新空白图并读取默认层与空实体，证据.cader/runs/execution-probe/result.json。
- pnpm test：原44/44通过；新增回归首次46/47（绝对私有路径误拦），修复后47/47通过；旧失败保留于本记录。
- pnpm live-smoke --mcp configs/mcp/AutoCAD.local.yaml --execution：首轮真实执行成功但矩形类型误判导致ok=false；第二轮13/13实测通过。第三轮增加断线后的真实模型引导并使用固定Node24.9，结果补记。
- 已测试：程序ask/read-only、workspace-write删除审批、未知写入持久冻结与无重放、文件写/编辑/Glob/私有与CAD路径保护。真实CAD响应丢失故障注入未执行；COM受控重开不可用。
- 真实模型自然语言运行与确定性组件fixture分开；原始记录留在.cader/runs，公开脱敏结论见[验收报告](../validation/2026-11-20-agent-execution.md)。本轮不修改Python MCP，无Python源码检查要求；CI仍运行其原有检查。

最终固定Node24.9.0：pnpm typecheck通过，pnpm test 47/47通过，pnpm smoke 6/6组件门槛通过；真实live-smoke第三轮15/15通过（含真实模型断线引导），无固定操作计划。CI等待提交后执行。

Windows真实PTY补测：直接启动 cader.cmd（0.3.0），自动发现44/暴露27项CAD工具；选择真实Pro模型，用自然语言新建空图并绘制半径2圆。分别在new_drawing和draw_circle审批框输入y，真实执行后query_entities回读一个AcDbCircle（中心0,0,0，半径2）。未保存，未执行Shell；/exit正常保存会话并释放MCP。此为真实终端审批，区别于自动验收回调。

CI acceptance: implementation commit `7709770`, [Windows/Linux CI](https://github.com/codesknight/Cader/actions/runs/44575837079) completed successfully, 4/4 jobs (DSH components and Python MCP on both OSes). No credentials, paid model or real CAD were used in CI. #18 core execution acceptance passed; #3 retains controlled reopen/reconciliation/fault-followup scope.


2026-11-20 / #19：Node24.9.0、pnpm11.28.5。初始46/47因新健康工具未纳入旧测试期望；随后新测试相对源码导入路径导致50/51，改从包导出后53/53通过。真实A每次3x100两轮套件均通过，B首轮各100通过（279159ms全图读回 vs 18991ms目标实体读回），后续new_drawing分别出现dispatch Name异常和ack后query RPC拒绝，两个套件均ok=false；E未完成不得标通过。真实CAD客户端边界故障注入11/11通过；不等同原生COM崩溃/网络丢包。真实Pro视觉纠错因export超时失败，未执行VisionAgent，晚到PNG仅作失败证据。根目录Drawing8屏障保留，MCP用户改动未修改。最终检查与CI另记。

#19本地最终检查：pnpm typecheck通过、pnpm test 53/53通过、pnpm smoke 6/6组件门槛通过。版本为0.4.0-dev.1，不代表完整v0.4实机门槛通过。分支codex/v0.4-reliable-execution供审阅，MCP修补授权仍待答复；CI待推送后执行。

补充：full-access下Agent Shell仍受CAD冻结屏障约束，新增断言确认无Shell派发。GitHub API可访问但普通Git HTTPS push多次连接失败；当前提交保留本地，CI不得标为通过。

## 2026-11-20 / REQ-027：提交前离线复核

固定 Node 24.9.0 / pnpm 11.28.5：`pnpm typecheck` 通过；`pnpm test` 53/53 通过；`pnpm smoke` 六项组件门槛全部通过，记录 `.cader/runs/dsh-component-2026-11-20T03-28-09-770Z-244c21ea-2202-45b3-9013-c4ec9bbd833a`。文档新增相对链接检查、`git diff --check` 通过；指导原文 SHA256 保持不变。本轮未重新调用付费模型或真实CAD，既有实机失败不变；CI实际结果待远端运行后追加。

REQ-027 远端复核：`55ad82f` 的 [CI 44667978153](https://github.com/codesknight/Cader/actions/runs/44667978153) 4/4 jobs成功：python-mcp/windows、python-mcp/ubuntu、dsh-components/windows、dsh-components/ubuntu。CI没有读取密钥、调用付费模型或真实CAD。本地53/53及上述CI不替代仍未通过的压力/生命周期和视觉纠错验收。

原文校验：提交后的指导文件blob与用户提供文件SHA256一致。将原文纳入暂存区后，`git diff --check` 报告原稿第3–5行Markdown换行用的尾部空格；按保留原文要求未改写。排除该原稿后，本次变更的 `git diff 55ad82f^ 55ad82f --check -- . ':!docs/designs/Cader_v0.4.0_Development_Guide.md'` 通过。此前历史推送失败保留，本次远端同步成功已在日志补记。

## 2026-11-20 / REQ-028 / #20：自主质量任务

Node24.9.0 / pnpm11.28.5。`pnpm typecheck`通过，`pnpm test`63/63通过；`pnpm smoke`六项组件门槛通过，运行`.cader/runs/dsh-component-2026-11-20T04-08-50-190Z-bb3cfd9b-b009-4a00-a05f-c025d589a2c3`。区分实际DSH+确定性模型、组件fixture与真实模型/CAD；上述离线检查不访问密钥或CAD。

初始视觉fixture/非纯JSON schema投影失败及后来ObjectID读回fixture失败保留为调试事实；修正后最终全测通过。新用例覆盖严格报告及截断修复、首错停止补丁、真实端口图的断路/支路/重叠/长线穿盒、任务审批范围、3轮上限、取消、陈旧连接/观察变化、恢复不重放。

`pnpm live-smoke --mcp configs/mcp/AutoCAD.local.yaml --quality`五次尝试，其中四次真实模型+CAD，一次知识文件frontmatter配置预检失败；四次完整质量验收全部ok=false，含实际自动视觉和局部修改。最后Drawing5在第4次导出未知派发后冻结，保留锁，停止实机写入。真实运行时间、逐工具计数、视觉报告/图片hash、验收状态及根因边界见[报告](../validation/2026-11-20-autonomous-quality.md)和[JSON](../validation/2026-11-20-autonomous-quality.evidence.json)。

最终非可定位uncertainty早停、视觉/程序清单分工及审计优化未重新进行实机写入，不能将旧运行标为这些改动已通过。保存原图的边缘检查离线检出实验C疑似裁切；不证明新导出成功。本轮没有Python改动或相邻MCP写入，Python本地检查未执行；CI按仓库原配置执行。代码提交CI另记。

提交前最终复核：`pnpm typecheck`、`pnpm test`63/63及`pnpm smoke`全部通过，最终组件运行`.cader/runs/dsh-component-2026-11-20T04-20-11-767Z-f513ea5d-5fb2-4cc5-98fe-b5e95e8d5919`。44个本轮变更文件的Markdown本地链接和不回显密钥的泄漏检查通过，`git diff --check`通过。原始设计及相邻MCP没有修改。

实现提交`187f658`正常推送；[CI 44673924887](https://github.com/codesknight/Cader/actions/runs/44673924887) Windows/Linux DSH组件与Python MCP四项全部成功。随后入口复核修正礼貌问句“能帮我画……吗”和“设计电路”的任务识别，补充断言及无计划时的明确阻断文案；未追加CAD调用。该补充提交CI单独跟踪，不能拿前一提交CI替代。

入口补充本地复验：typecheck、测试63/63及smoke通过；组件运行`.cader/runs/dsh-component-2026-11-20T04-24-22-416Z-0c5261d7-4b16-43b5-99ca-d645423c5e29`。8个补充文件的文档链接、密钥泄漏检查及diff检查通过；补充提交CI最终状态在[#20](https://github.com/codesknight/Cader/issues/20)记录，不改变完整CAD验收未通过结论。

补充代码提交`2d7b818`已正常推送；[CI 44674290412](https://github.com/codesknight/Cader/actions/runs/44674290412)四项全部成功：Windows/Linux DSH组件及Python MCP。离线 `cader --version` 返回`0.4.0-dev.2`。根目录原屏障及quality-e450…的Drawing5屏障均仍存在，后者为capture_dispatch/unknown/frozen；没有通过重连或删锁绕过。源码本地及CI通过，完整CAD质量案例仍未通过。

12:32用户日志排障：`.cader/probe-raw-schema.mjs`使用实际DSH+无副作用原始定义，缺必填height时body=1、isError=false，缺陷复现成功；server_called=false、cad_called=false。这不是预期行为通过，也不是修复回归通过。阅读用户原始审计确认参数拒绝及14确认/1未知，未执行真实CAD/模型复验，BUG-024未修复。报告见[排障](../validation/2026-11-20-user-log-1232.md)。

该文档审计本地复核：`pnpm typecheck`、`pnpm test`63/63、Markdown链接、密钥泄漏及`git diff --check`通过。未修改Harness/Python，无新增smoke或真实API/CAD执行。通过的旧测试不会覆盖本次已复现的参数预检缺陷。

## REQ-030 / dev.3：BUG-024代码修复

Node24.9.0 / pnpm11.28.5。最终`pnpm typecheck`通过；`pnpm test`69/69通过；`pnpm smoke`六项组件门槛通过，运行`.cader/runs/dsh-component-2026-11-20T05-13-44-396Z-53a701c0-1ec3-4616-89b7-5175b18949d8`。新负向回归使用raw ToolDefinition，含本地拒绝与伪造/远端类似validation错误的区分、合法纠参、整批预检、计数/缓存、持久屏障、捕获拒绝、恢复事件和实际流式去重；均不调用真实服务或付费模型。

修复过程中typecheck曾因validator异步类型及旧facts fixture新增字段失败，随后诊断结果union和测试fixture字面量类型失败，修正后上述检查通过。首次依赖查询因系统npm缓存不可写失败，使用本工作区私有cache和官方registry完成固定Ajv8.20.0安装，不改全局权限或配置。

真实集成显式执行`pnpm live-smoke --mcp configs/mcp/AutoCAD.local.yaml --quality`。首次测试入口负向预检在延迟连接前读取定义失败，未绘图；连接准备修正后，quality-77de84c9…通过真实schema缺height拒绝（未派发、未冻结），真实Flash确认17次CAD写入含文字2、unknown=0、审批1、自动视觉valid=true。完整图纸质量ok=false/pending，疑似裁切和计划计数范围仍未通过；原始日志、初次失败及[实际证据](../validation/2026-11-20-schema-preflight-fix.md)保留，不当作完整质量通过。

本轮Python/独立MCP无变更，本地Python检查未新增；CI仍运行原矩阵。`cader --version`为0.4.0-dev.3；Drawing6、旧Drawing5和原根屏障均保留，未自动迁移或重放。提交/远端CI结果另记。

2026-11-21收尾：实现提交`0c5eba3`的[CI 44680055023](https://github.com/codesknight/Cader/actions/runs/44680055023) Windows/Linux DSH组件与Python MCP四项全部成功。连接关闭原因补充断言此前已全量通过69/69及smoke，运行`.cader/runs/dsh-component-2026-11-20T05-19-11-904Z-c29128a5-073f-418e-af7d-2eb7309aa57b`；此日核对源码差异与日志，未新增付费模型/真实CAD复验。完整图纸质量仍未通过，补充提交的最终CI在#20记录。

补充代码`660153f`已推送，[CI 44783085937](https://github.com/codesknight/Cader/actions/runs/44783085937)成功。代码检查通过不改变完整图纸质量pending或历史unknown屏障；BUG-024修复验收与BUG-025/原生导出剩余项继续分开跟踪。

## 2026-11-21 / REQ-031 / dev.4：历史缺参屏障复核

Node24.9.0 / pnpm11.28.5；`pnpm typecheck`通过，`pnpm test`76/76通过，`pnpm smoke`六项通过，组件记录`.cader/runs/dsh-component-2026-11-21T05-30-53-295Z-16f5465e-4f06-4b7a-9137-ab1fff513ca0`。7项新增顶层回归涵盖四权限人工确认、原始证据归档/不重放/丢弃文档权限、未知结果拒绝、证据变化与互斥、模型前阻断/无MCP启动警告、CLI程序路由和损坏状态阻断。fixture不调用真实CAD/付费模型。最初fixture用defineTool传原始schema导致typecheck失败，改为真实形状的ToolDefinition；首次plan断言null而实际undefined，修正后74/74，补充CLI及损坏锁后76/76。

`node .cader/review-user-barrier.mjs`实际连接独立MCP发现schema并读取原用户Drawing6锁/日志，仅list_tools和get_backend_status。缺height候选核对通过；原锁前后hash相同，model_called/cad_write_called/resolution_called均false。私有结果`.cader/runs/barrier-readonly-preview/preview.json`；未调用draw/new/recover/resolve，未创建CAD工作图，不是原生无副作用证明。

本轮Python/独立MCP未修改；没有新增本地Python检查、付费模型或新图完整质量验收。用户真实归档确认未执行，屏障保留。CLI版本/实际启动验证及最终提交CI另记；BUG-025及原生导出/像素映射仍未解决。

CLI实际执行`node apps/cli/dist/index.js chat --stdio --workspace C:/Users/LiuYanhong`，输入`/mcp barrier`、原房子/树请求和`/exit`。exit0，dev.4启动明确警告，原记录候选可见，绘图请求直接blocked，未出现planning阶段，原锁hash不变。私有stdout/stderr/check结果在`.cader/runs/barrier-readonly-preview/`。这验证真实入口和服务发现，不是用户TTY审批或真实新图验收；现有`cader.cmd`仍指向本仓库构建，不需重新安装。文档链接检查旧私有脚本尚断言16个根命令，实际已有17个（含/quality），更新检查器后另记结果。

最终复跑typecheck、76/76 tests及smoke均通过，最终组件记录`.cader/runs/dsh-component-2026-11-21T05-33-56-678Z-90fd4fc0-63b6-45b4-8dd8-0a44ef1ad08b`；`cader --version`实际返回0.4.0-dev.4。`python .cader/check-cli-manual.py --links-only`通过2语言/17根命令/193本地链接/23锚点；`git diff --check`通过。提交及远端最终CI链接记录在[#20](https://github.com/codesknight/Cader/issues/20)，本地组件通过不替代CI或完整绘图验收。

代码`5638f41`已普通推送，[CI 44871945247](https://github.com/codesknight/Cader/actions/runs/44871945247)四项全部成功（Windows/Linux DSH组件及Python MCP）。工作树与远端一致，用户原锁最终hash仍与只读核对前一致。Git直连及旧端点超时后，确认当前系统代理10808正常、Git旧配置10809，单次参数10808完成fetch/push；不改全局配置或TLS校验。最终文档提交CI在#20补充。

## 2026-11-21 / REQ-032 / dev.5：依赖预检与部分执行

最终`pnpm typecheck`、`pnpm test`79/79、`pnpm smoke`六项通过，组件记录`.cader/runs/dsh-component-2026-11-21T09-51-50-083Z-0b727f69-f22d-43b1-8473-0e661a090f37`。依赖缺失/查询失败无写入无冻结，真实DSH组件收到错误后调用create_layer并只画一次；QUOTA/缺计划在规划阶段阻断。不是付费模型结果。

Cader Python检查：`uv run --project cader-mcp ruff check cader-mcp`、`ruff format --check cader-mcp`、`pytest -q cader-mcp/tests`均通过，10项测试；未修改该Python模块。独立MCP使用自身conda Python执行`python -m pytest -q`：221 passed/33 skipped；43新增定向案例包括38创建安全、5导出恢复。MCP未配置ruff，借用uv环境isolated I/F检查3个变更Python文件并修正imports；最初误用Cader严格BLE规则报告了旧代码和刻意cleanup捕获，不伪装为相邻仓库既有lint结果。

开发失败保留：最初MCP fixture缺InsertBlock、Cader无规划返回分类不匹配导致37/38与78/79，修正后全过；一次相邻环境误在Cader根跑pytest导致cader_mcp导入失败，正确目录执行后通过；不是实机产品故障。

真实CAD：`.cader/live-dependency-native.py`新图缺图层后count0、建层后多段线正常、后续无效setter仅清理第二个新增实体。加入导出修复后1.110秒有效PNG且系统变量/打印设置恢复一致，定向图纸均关闭。两轮自然语言入口：`pnpm live-smoke --mcp configs/mcp/AutoCAD.local.yaml --quality --task "新建一张空白图纸，绘制一个房子，旁边有棵树。"`。

首轮`quality-e2f051c5…`16确认，截图等待超时后文件延迟出现，capture_dispatch冻结，exit1；未篡改为成功。第二轮`quality-c7032bea…`18确认、unknown0、实际自动视觉有效并一轮修正，exit1/pending：计划类型/需求检查语义不当和截图边缘未通过。未执行固定绘图计划，未声称完整质量或保存DWG通过。完整私有工具/图像轨迹及清理证据见[报告](../validation/2026-11-21-dependency-and-partial-execution.md)。原用户Drawing2及其部分执行锁不修改。最终提交/CI另在#20记录。

Cader实现`89f31de`已推送，[CI 44891799500](https://github.com/codesknight/Cader/actions/runs/44891799500) Windows/Linux四项成功；MCP实现`538db9c`的[CI 44891530548](https://github.com/codesknight/AutoCAD-MCP/actions/runs/44891530548) offline/bridge-contracts成功。本地双语201链接/22锚点、staged30文件密钥扫描与diff-check通过。最终文档提交CI在#20记录。

已建立私有`.cader/workspaces/dev5`供独立新任务；真实CLI --stdio --workspace启动、/status、/exit检查exit0，dev.5且不继承用户旧冻结，旧Drawing2锁hash不变，没有调用模型或新建图纸。证据`.cader/runs/dev5-workspace-check.json`；这是隔离新任务，不是清除旧图屏障或对账完成。

REQ-033手稿日志审计：读取用户原始附件及实际verification/events、人工查看原始JPG，核对输入注册/任务路由/规划传参与旧图视觉评审。`node .cader/probe-redraw-image-input.mjs`应用装配复现通过：普通路径image=false，/open后同文件image=true；“复现”路由false，“绘制”路由true。runner在模型启动前立即中止，paid_model_calls=0、cad_calls=0；不是模拟工具成功或重绘验收。首次汇总PowerShell foreach直接接管道发生解析错误，改为先收集数组后读取成功，不是产品故障。只更新诊断文档，不修改运行时、权限、图纸或独立MCP，最终文档检查/CI在#20记录。

本轮`pnpm typecheck`、`pnpm test`79/79通过，双语手册根命令及52个改动文档本地链接、diff-check通过。Harness/Python无代码变更，未新增smoke/付费模型/真实CAD调用；这些通过不证明图片重绘已修复。文档提交CI与BUG-029/030未解决状态在#20同步。

### REQ-034，2026-11-21：手稿重绘执行修复

本轮实际`pnpm typecheck`、`pnpm test`88/88和`pnpm smoke`通过；有真实DSH装配，但CAD/视觉fixture明确为模拟断言。新增路径快照/续接请求、实际图片块、双图、新图/实体归属、local DWG文件核对、续验不重放和导线约束。真实模型+AutoCAD采用显式`pnpm live-smoke --mcp configs/mcp/AutoCAD.local.yaml --quality --task <手稿任务>`；前三轮记录真实新图/DWG与失败，完整质量没有冒充通过。MCP独立原生截图验证通过，221 passed/33 skipped；最终检查、实机结果及CI见[完整分层记录](../validation/2026-11-21-reference-redraw-fix.md)。

最终第四轮服务QUOTA中断于修正阶段，39确认/unknown0、两次有效源图对照及一轮修正已发生，仍有拓扑/外观未通过。新增模型失败后待验稿保存及更换源图后阻止裸“继续”的回归；最终88/88、typecheck、smoke通过。独立三份DWG重开保持几何/文字，末份为人工保存的测试稿，不代替应用QUOTA收尾实机验收。CLI手册检查17根命令、13个离线入口通过；首次新日志相对链接层级有误，已修复后重验。付费完整质量和新增收尾分支受服务限制未重跑。

实现199f34a的[Cader CI](https://github.com/codesknight/Cader/actions/runs/44900911369)及MCP f583b70的[CI](https://github.com/codesknight/AutoCAD-MCP/actions/runs/44899684701)均成功。本地最终88/88、typecheck、smoke，手册216本地链接/22锚点通过，实际cader -v为dev.6。CI与离线通过不改变完整真实质量未通过的状态，#20保持打开；后续文档CI在Issue记录。

### REQ-035，2026-11-21：完整绘图质量续验

显式`pnpm live-smoke --mcp configs/mcp/AutoCAD.local.yaml --quality --task <原始手稿请求>`及无`--task`的原始灯泡案例；原图及完整轨迹私有保存。初轮36确认/4次评审/3轮修正后pending；第二轮47确认后仍有未支持导线及步骤超限；off灯泡66确认后工具预算耗尽。low手稿一轮22确认虽complete，独立源图标注期望却失败，明确不计通过。加入真实裁图读取/文字绑定后相同请求31确认、17条件全过、应用DWG17435bytes/26实体，独立只读重开与原始期望一致。均无unknown，未补画或改写失败记录。

实际`pnpm typecheck`、`pnpm test`93/93、`pnpm smoke`通过；定向21项涵盖完整文字/数量/SI、定位断点、清单ID修复、原图裁图数据通路、清晰文字绑定与不确定稿仍绘制保存但不完成。这些fixture不是实际OCR或真实CAD证明；后者分层见[记录](../validation/2026-11-21-complete-quality-retest.md)。最终灯泡/手册/CI状态随后追加，不据此关闭全部v0.4验收。

2026-11-22最终收尾：typecheck、94/94测试、smoke通过；定向22项。实际最终手稿17/17及灯泡11/11通过，DWG分别17435/16991bytes，独立只读重开/源期望核对通过；灯泡文件从执行审计取得，未冒充手工保存。中间一次捕获Add.Delete导致unknown，原锁保留；独立MCP80a07bd修复后5次新图截图/恢复通过，227 passed/33 skipped及CI44914265701通过。无关全局视觉uncertain现在要求有界重报而非直接pass，组件任务也不得自设总线段上限。详细失败和证据层级见同一实测记录。

## 2026-11-23 REQ-037 / #20：能力与视觉路由

`pnpm typecheck`、`pnpm test`100/100、`pnpm smoke`通过；手册links-only及diff检查通过。新增实际DSH请求级目录/准入一致性与任务状态刷新、主动/兜底同份证据、写后失效/并发合并、裁切不通过、模型不能去掉必要视觉条件、偏好/历史不启动模型/CAD、继续不重放及视觉进度不解除修正阶段禁新图回归。最初96/98测试的失败及修复记录保留于[本轮实测](../validation/2026-11-23-capability-routing.md)，不覆盖旧失败。

两次显式 `pnpm live-smoke --mcp configs/mcp/AutoCAD.local.yaml --quality --task "新建一张空白图纸，绘制一个房子，旁边有棵树。"` 均真实模型/AutoCAD完成6/6，均Agent主动评审1次、Harness复用、1张真实图，unknown0；最终dev.8为20确认、8步骤、0修正。图片独立查看，未保存DWG，不冒充文件验收。非固定绘图计划，原始轨迹只在.cader/runs；CI另按实际结果追加。

远端交付（2026-11-23）：实现提交 `ab6c6b9` 已普通推送至 `codex/capability-vision-routing`，审阅入口 [PR #22](https://github.com/codesknight/Cader/pull/22)（草稿，未合并）。实现提交的 [CI 45127926273](https://github.com/codesknight/Cader/actions/runs/45127926273) 四项均成功：Windows/Ubuntu DSH与Python MCP。该记录后的文档提交不改执行代码，最新PR检查在交付时另核对；#20/Milestone 3保持打开。

2026-11-23 REQ-038审计：只读解析用户运行JSONL/quality，核对MCP连接/新建及pywin32源码；用conda环境Python执行GetActiveObject/只读Documents与ModelSpace.Count，15:17:52见1张空Drawing5。无Add/Save/Close/Dispatch启动、无模型调用、无重放或解锁。运行代码未变，本次没有重新执行单测或付费绘图；此前100/100不覆盖新故障。见[证据与待验证假设](../validation/2026-11-23-new-drawing-add-audit.md)。

## 2026-11-23 REQ-039修复验收

最终pnpm typecheck、pnpm test 112/112、pnpm smoke通过；实际stdio链路6项负测、原生故障注入8项、同图格式修复、视觉交接/父子时限与规划有限重试均分层验证。独立MCP pytest235 passed/33 skipped，已有uv环境isolated ruff I/F通过（conda无ruff）。手册links-only及diff检查通过，cader -v为dev.9。

真实原生连续3次新建且只新增1图/绑定正确，测试图全部关闭，用户Drawing5保留。原始红屋顶/蓝墙/大树绘本需求最终整体ok=true，8/8、47确认/0unknown、12步骤、1轮修正、2次主动视觉且Harness复用。只关闭本轮自建图；未保存DWG。各早期超时/截断/质量与汇总矛盾原结果保留，不改成通过。运行ID、截图hash与证据范围见[完整记录](../validation/2026-11-23-native-document-create-fix.md)。远端以相关PR对应提交CI与Issue交付记录为准。

2026-11-23 REQ-040只读审计：解析本次quality/events/execution，重建100次预算及最后Patch 6确认/1拒绝/25未派发，查看真实蓝色PNG，核对当前源代码与编译产物。独立GetActiveObject仅读取文档/布局/空间数量，未切换或改图；无模型调用、无恢复或重放。运行代码未变，本次未执行回归/真实绘图；此前112通过不覆盖此异常路径。[完整记录](../validation/2026-11-23-tool-budget-audit.md)。

## 2026-11-24 REQ-041 / #20

最终 `pnpm typecheck`、`pnpm test` 123/123、`pnpm smoke` 通过；CLI `cader -v` 为0.4.0-dev.10。手册links-only检查127个本地链接/22锚点通过，`git diff --check`通过。新增预算fixture、实际DSH续派/总限额/精确耗尽，以及原连接Scheduler异常交接测试；均不冒充真实模型/CAD。

显式真实测试使用 `pnpm live-smoke --mcp configs/mcp/AutoCAD.local.yaml --quality --round-cad-budget 4 --task <自然语言需求>`。第三例完整成功：自动续轮3次，同一Drawing16，12确认写入/unknown0，一次授权，10圆/视觉4项条件全过，独立原生核对10个不同ID绿色圆且互不重叠。第一例Plot恢复COM拒绝仍unknown，第二例实际10圆/DWG保存但文件/精确验收证据不完整仍pending，均保留失败。Python仅执行私有独立原生观察/文件核对/清理脚本，仓库Python代码未改、未重新声称Python回归或完整DSH app profile通过。[运行ID、图像hash、DWG证据与限制](../validation/2026-11-24-budget-continuation.md)。

远端实施提交8dfe3ae：[push CI 45324012147](https://github.com/codesknight/Cader/actions/runs/45324012147)、[PR CI 45324019005](https://github.com/codesknight/Cader/actions/runs/45324019005)均success，各4项Windows/Ubuntu DSH及Cader Python MCP检查全过。CI为无付费API/真实CAD的回归，与上述显式真实测试分开记。

2026-11-25 BUG071：`pnpm typecheck`、`pnpm test`（201/201）、`pnpm smoke`通过；本轮测试约28秒。证据`.cader/circuit-20261125-*-unit-recovery.txt`。真实第35轮失败保留，第36轮待执行。

2026-11-25 BUG072：`pnpm typecheck`、`pnpm test`（201/201）、`pnpm smoke`通过，证据`.cader/circuit-20261125-*-readback*.txt`。第36轮总额暂停，待验稿不作验收通过；第37轮待执行。

2026-11-25 BUG073：初始TS18048失败保留，明确guard后`pnpm typecheck`、201测试、`pnpm smoke`通过，fixed记录不覆盖失败。第37轮规划模型格式失败、CAD0写入，第38轮待执行。

2026-11-25 BUG074：`pnpm typecheck`、`pnpm test`（203/203）、`pnpm smoke`通过，证据`.cader/circuit-20261125-*-verdict.txt`。第38轮全部清单pass但整体uncertain反复修正后总预算暂停；DWG20826字节保留，未算完整通过。第39轮待执行。

2026-11-25 最终真实原稿回归：第39轮12/12、23语义单元、76committed/0unknown，964050tokens；两次真实MALFORMED响应安全续跑、一次轮预算续期，真实视觉pass。原生同SHA只读重开DWG20474字节、71实体匹配；独立8网/9标注/倒三角/10原生检查均通过，人工截图对照通过，5旧证据及原图hash未变。代码203测试/typecheck/DSH组件smoke及c9a17dd两套CI成功。原始证据私有保留，全部历史失败不回改。详见[完整记录](../validation/2026-11-24-reference-circuit-fix.md)。

2026-11-25 REQ-046文档/源码审计：`pnpm typecheck`、`pnpm test`（203/203）通过；`git diff --check`通过；双语命令/文档链接与锚点检查通过，最终计数及CI见Issue20收据。新文档准确区分已实现、静态确认缺口、待实施设计；未改运行时代码，未单独重跑smoke、未调用新付费模型/真实CAD，不把旧原稿实测算作本轮新增功能验收。原5项证据hash再核对不变。原始检查输出及审计收据保存在`.cader/runs/review-20261125-engineering/`。[复盘](2026-11-25-complex-redraw-engineering-review.md)及[MCP #44建议](../contracts/2026-11-25-cader-mcp-execution-evidence-proposal.md)已归档。


2026-11-25 REQ-047：`pnpm typecheck`、`pnpm test` **241/241**（26.54秒）、`pnpm smoke`通过。新增`execution-evidence.test` **38/38**，实际stdio＋DSH＋ExecutionSession；原生和服务数据为确定性夹具，不是模型/CAD结果。回执身份/阶段/副作用反例、ACK后独立读回失败、只读忙新ID重试、未覆盖旧操作、重连原锁不变、截图安全/未知/缺证明均覆盖。

显式`pnpm live-smoke --mcp configs/mcp/AutoCAD.local.yaml --execution-evidence`使用真实独立MCP47工具；5项通过（发现、缺参原生前拒绝、journal一致、错实例拒绝、查无不推导重放）；AutoCAD仅开始页，无活动文档，2项绑定为null，整体exit1，不记完整通过。真实run execution-evidence-f7dcddc3-bd59-4235-a354-f22d235a3908；前两轮绑定失败不覆盖。该入口无有效绘图、无付费模型；真实有效写入/视觉/DWG/HTTP本批未执行。

早期typed fixture缺字段、离线工具目录、标准JSONRPC额外方法及标量structuredContent夹具失败均保留，最终修复后通过。原始输出归档`.cader/runs/receipt-adaptation-20261125/checks/`；旧真实unknown不重放/不清除，真实历史锁另只读记录，不伪称前后hash验收。见[实施报告](../validation/2026-11-25-cader-execution-evidence.md)，当前提交CI在Issue20补记。


2026-11-25 REQ-048：基线14ada93，显式`pnpm live-smoke --mcp configs/mcp/AutoCAD.local.yaml --quality --task <原任务>`，真实模型/AutoCAD三次任务。冷态绘本blocked（Add ACK后Name观测失败）；热态绘本7/7、34确认/0未知、35实体/21116字节DWG同SHA只读重开；原始手稿93确认/0未知、2 MALFORMED/2 OUTPUT_TRUNCATED/1轮额度续接，修正后10项非视觉/8网/9标注/79实体DWG22697字节独立通过，视觉uncertain、整体pending。严格联合验收未通过。源图/16旧屏障/旧通过收据/旧DWG均不变，绘本原生几何在手稿后未变。

显式`--execution-evidence`在活动图纸下7/7、exit0；原无文档失败保留不回改。`pnpm typecheck`、`pnpm test` **241/241**（27.95秒）通过，原始输出在`.cader/runs/joint-regression-20261125/`。本批无运行时代码变更，不重复组件smoke/本地Python工程回归；额外Python仅独立原生读取/自建同SHA文件副本只读打开。当前报告提交的CI另在Issue20补记。[分层结果/BUG077–078](../validation/2026-11-25-original-joint-regression.md)。


2026-11-25 REQ-048人工验收补充：用户检查两最终DWG后明确无问题；只读重算SHA分别匹配8e44cb…e0c8/21116字节、fa7346…e0d/22697字节。新增独立human-acceptance.json，不回写原自动quality/summary，不重跑真实模型/CAD；两成品人工通过，冷态故障与通用自主链路未因此通过。文档校验、typecheck/test与当前提交CI在Issue20补记。


## 2026-11-25 REQ-049 / 前四 P0

`pnpm typecheck`、`pnpm test` 258/258、`pnpm smoke`（DSH组件）通过；源OCR别名保守certainty、源本体入口、人工状态查询均通过，最终原手稿12/12（82确认/0未知）、最终房子7/7（49确认/0未知，2轮自动修正）均真实模型/AutoCAD通过。MCP独立279通过/33跳过、33专项及改动文件Ruff I,F通过。实际命令、早期失败、真实模型/真实CAD/人工入口边界与产物摘要见[联合记录](../validation/2026-11-25-p0-quality-fixes.md)。原始房子冷态5/5，34确认/0未知，DWG同hash只读重开32实体一致；旧用户明确通过的两张同hash成品，正式人工入口2/2通过，原自动manifest不改写。不是full DSH app profile验收。

最终DWG分别20506字节/77实体、21428字节/48实体，独立同hash只读重开与8网/9标注/接地轮廓及红蓝绿原生填充核对通过。真实手稿经历一次OUTPUT_TRUNCATED、一次MALFORMED_RESPONSE和一次预算交接，均安全续跑。258测试及组件smoke对应运行代码b062b51；原始失败及17旧屏障保留，未将新成品借旧人工确认通过。最终提交CI在Issue20补记。


## 2026-11-26 REQ-050 / 普通COM文件交付P1

初次typecheck、271/271及DSH组件smoke通过；追加原路径UNC/父跳转与验收副本篡改反例后专项16/16通过，最终全量与真实两案例结果后补。专项是实际stdio/DSH执行边界配合确定性数据，不是原生DWG；独立MCP报告298/34skip为上游本机报告，不冒充本轮执行。早期编译/夹具失败和独立verifier调用GetBoundingBox的两次出参错误保留；改为明确InvokeTypes出参后原生只读验证成功，不改生产MCP、不放宽文件/图纸约束。参见[联合验证记录](../validation/2026-11-26-com-artifact-p1-integration.md)。


REQ-050封存检查：`pnpm typecheck`、`pnpm test` **280/280**、`pnpm smoke`通过；新增文件/状态/权限专项20例、源内容视图及人工验收边界两例。Cader Python兼容Ruff检查/格式、10/10 pytest和offline protocol smoke通过。原始房子6/6、57确认/0未知、37只读实体；原始手稿13/13、88确认/0未知、83只读实体及独立8网/9标注/三角地符号通过。房子Open1/Query2，电路Open1/Query1，独立Native verifier没有另行Open/SaveAs。前四轮源识别零写入阻断、两次Native verifier出参错误保留。详见本轮报告与机器摘要，CI随最终HEAD在Issue20记录。


2026-11-27 REQ-051：执行pnpm typecheck和pnpm test，阶段全量296/296通过；继续增补坐标、双份独立待验稿、断点与失败原子性测试，最终变更后重跑。显式pnpm live-smoke --quality --task使用原始4967×3509大图及真实独立AutoCAD实例，早期规划/源观察失败保留，不以圆形或固定计划替代。完整DSH夹具、真实模型、真实CAD、DWG交付状态见[最终验证记录](../validation/2026-11-27-progressive-drawing.md)。未完成项目不能标通过。

REQ-051最终代码离线检查：`pnpm typecheck`、`pnpm test` **316/316**、`pnpm smoke`全部通过。另验证真实回执新文档阶段结束、部分成功Patch交接、裁片坐标/候选独立复核、累计预算/scope恢复、失效缓存更新、同任务防重放、区域图层大小写保护和跨区原生导线连接。真实原图恢复回归25确认/0未知、1次新建，预算/任务/原连接/文档不变量通过；完整图纸仍待验，保存后独立Open被保留空图保护在原生前拒绝。公开结论与私有轨迹位置见验证报告，不能将本轮文件保存等同于整图通过。

最终补修离线typecheck/316项test/DSH smoke通过。真实原始大图最后一轮33确认/0未知、同连接检查点恢复不变量全部通过，17690字节16实体DWG的P1只读重开及额外原生支持字段核对通过；但4M累计token暂停且区域修正未完，整图未验收。通用渐进房子83确认/0未知、75实体DWG文件验证通过，区域三轮修正仍失败，不标完成。保留27份原始文件及新增unknown屏障摘要，邻仓不修改。详细命令/版本/不同回归预算/原始失败与局限以[最终回归报告](../validation/2026-11-27-progressive-drawing.md)为准；Issue20/PR22保持未关闭。

## REQ-052 / 局部证据合同与高清检查

用户要求四项修复并允许改进Skill，关联Issue20/Milestone3。补齐BASE裁片、冻结位置OCR、独立源/视觉上下文、按已核实trace编译待验稿清单、scope/目标实体约束、真实WCS局部PNG及小字/小图元近景。进一步实测修复未采集样式倒灌及背景触边误判；后者仅在目标原生bbox/窗口/configuration均已证明时成立，视觉/几何/全图要求保留。协同独立MCP7291468（Draft PR48），未改动其原有web/脚本修改。

实际`pnpm typecheck`、`pnpm test`331/331、`pnpm smoke`通过；Skill quick_validate通过。独立MCP python -m pytest -q为304通过/34跳过，实际stdio更新export_current_view schema。真实原始大图先有4M观察回归47确认/0未知、36实体P1文件通过但整图pending；最终2M默认回归7确认/0未知、1个整批通过、2份视觉pass和2份实际原生小图元近景，同连接中断恢复不变量通过。之后模型服务QUOTA（893326 tokens，未达本地2M），保存16826字节/3实体待验DWG，独立只读重开及额外原生支持字段核对通过，整图false。背景触边补修后只对留存真实证据重算、没有新模型/CAD全程复验；5个文字bbox动态差异反例另保留，不抹除或放宽verifier。旧30份文件摘要不变。

实施文件、精确命令、Skill摘要、分层实测和未解决项见[实施记录](2026-11-27-local-visual-scope.md)及[验证记录](../validation/2026-11-27-local-visual-scope.md)。原始轨迹保存在.cader/runs/progressive-scope-20261127/；模型额度/源清点稳定性与整图质量仍待后续回归，不关闭Issue20/PR22。

2026-11-27充值后REQ-052：dev.15离线typecheck、344/344、DSH组件smoke通过；请求重试专项4/4与source/vision故障传播反例通过（确定性模型/工具，非真实CAD）。同一留存真实PNG的新模型逐目标复核pass，0新CAD调用；独立源区新运行时50.191秒有效，仍保留一次流终止故障。原始全图attempt01三次同连接执行累计4.99M/61确认0未知、整图未通过；当前修复后的完整原图另跑，详见[回归](../validation/2026-11-27-whole-sheet-retest.md)。

REQ-052/dev.16继续：补修BUG101密集源细分、BUG102具名源视图与局部高清裁图，协同MCP修复BUG103只读重开后Count观测。attempt02保留31确认/0未知和文件ACK后失败屏障，未重放Open；新隔离实例210940用于后续原图真实回归。精确测试及最终状态见2026-11-27-whole-sheet-retest.md，不将部分图或源观察当作整图验收。

dev.16实际离线命令pnpm typecheck、pnpm test（353/353）、pnpm smoke均通过，Skill quick_validate通过。新增实际DSH视图/裁图/非法ref反例为确定性模型＋合成宽图夹具，0CAD；与真实源诊断及真实整图结果严格区分。

REQ-052补BUG104/105：文字失败附原生bbox与可信源范围；区域疑问/边界net复核补受控高清入口、BASE转换和阶段资源。typecheck、356/356 tests、DSH component smoke通过。当前attempt03仍使用启动时bab3e49内存基线，不能将本次补修离线通过冒充已做新的完整CAD复验；独立原生/模型实证另记。

BUG101追加真实密度反例：attempt03有273×526像素区包含33项文字，512²阈值仍会阻止合法细分。仅SOURCE_LABEL_INVENTORY_LIMIT分支允许继续到深度6，且两边必须大于64像素、面积大于128²；总区数64、未执行区限制和32项观察合同不变。普通语义不确定仍用原深度/面积限制。全量356测试/typecheck/组件smoke通过；合成永久溢出负例终止于64区/126次检查/62次细分、0CAD/未验收，验证不会无限拆分或冒充完整。当前真实attempt03仍是bab3e49基线，不把新代码离线结果冒充其运行效果。

充值后原始整图attempt03终止于显式20M任务总预算（非QUOTA）：146确认/0未知，37区仅22部分通过，quality=false。保存24361字节/141实体待验DWG，真实P1与额外独立native只读支持字段比较均通过，Count未复现；123检查点/146ID单调唯一、同连接同图，旧63项摘要不变。最新补修356测试及CI通过，未将其离线结果冒充启动基线bab3的整图实测，详见whole-sheet-retest。原图整体验收仍未完成，不关闭Issue20/PR22。

2026-11-28 REQ-053阶段验证：pnpm typecheck、pnpm test（361/361，含源ID账本及实际DSH预算交接）、pnpm smoke（组件，不是真实CAD/full app）通过；uv run --project cader-mcp ruff check cader-mcp、ruff format --check cader-mcp、pytest -q cader-mcp/tests（14通过）通过。MCP全量315通过/34跳过，真实native原始源图4实体组件检查0差异；完整原始图回归和最终CI待追加，见source-worklist-research。

2026-11-28连续轮廓补修：pnpm typecheck、pnpm test（365/365）、pnpm smoke通过；uv Ruff check/format及pytest（16）通过，MCP全量316通过/34未启用CAD跳过。真实source-only1817中心线全部支持，提案残差无显著分量，均不代表CAD验收。真实151实体native读回对照17.430/3.496/1.689秒且全部字段一致。attempt04原始源/视觉/154确认操作/停止与151实体保存证据保留；后续整图另记。

BUG107分层验收：实际pnpm typecheck、pnpm test（368/368，后续Scheduler专例另记）、pnpm smoke通过；uv Ruff check/format及pytest（20通过）。新增源标记/短边、标注完整组高清、错窗拒绝、primitive不能冒充full-region、部分确认前缀不重放；Scheduler夹具11项源清单测试中验证全源primitive完成后仍逐窗调用完整评审，uncertain区域保持blocked，不冒充真实模型/CAD。原图v7只读2169中心线全部源支持，但独立提案预检仍有116缺像素、其中57处于标注，严格保留失败；已增加基于实际源残差的局部细化候选，v8整图回归待记。原81份证据hash不变，扩展85份基线。

最终分层Scheduler基线：pnpm typecheck、pnpm test（369/369）、pnpm smoke均通过；Python20项通过、Ruff check/format通过。此前tsx不存在及新增测试snapshot字段不完整的开发命令失败均保留，已改用仓库build后node --test及补齐fixture字段；不能把那些失败命令报告通过。

CI db30d89真实失败已确认：基础Python环境未安装可选vision依赖，新refinement测试直接import numpy导致1失败/15通过/4跳过。补importorskip并新增独立source-vision-components CI作业，显式装vision extra运行合成源像素测试，无付费API/真实CAD/OCR权重下载。原失败不删除。追加源坐标精度一致的最多3轮只读细化；固定OCR提案预检0缺像素、0显著多余分量只是源预检，尚不代表CAD验收。

BUG108/109专项17项及typecheck通过（确定性worker/Scheduler，非真实CAD）。首次全量在本机并行Node测试进程中出现Zone Allocation failed/系统内存不足，保留tests-reobservation.txt，未将其当成产品用例失败或通过。测试入口限制4个并发文件，不关闭任何用户AutoCAD/其他进程、不提高内存限额；全量复验结果随后记录。attempt06操作账本只有75 draw_polyline、4 create_layer、1 new_drawing；未观察到移动，相关文档与聊天推断已纠正。

复验：pnpm typecheck通过；pnpm test在4个文件并发下375/375通过；pnpm smoke通过。最后仅将每实体视觉证据缩为本实体检查，避免全批覆盖矩阵在每个实体重复存储；typecheck及17项源读取/覆盖/Scheduler专项再次通过。真实回归仍需新运行，不能以夹具或前一基线局部通过代表整体。

BUG110-112：同一留存真实source两标注新VisionProfile只读探针clear，4次读取、0CAD；两份冲突旧报告继续保留。停止attempt07为175确认/0未知、171实体、62907字节，保护89旧项后建立93项基线。实际R10源提案3502路径/118文字，最大字形组197，源支持3502/3502，预渲染0缺像素/0显著多余分量，均不是CAD验收。新增大组64分批、未知/确认不重放、动态上下文不复制坐标、快照精确身份复用负例。最终离线和真实整图结果随后追加。

本基线最终实际命令：pnpm typecheck通过；pnpm test 379/379通过（4文件并发）；pnpm smoke通过；uv Ruff check/format及pytest 21通过。实际Cader/MCP完整原图仍待attempt08，不把源提案、源码投影节省或独立源读取当作CAD整图通过。

BUG113：真实Vision在同一留存真实AutoCAD截图上，原source-comparison报告fail，分离的CAD-render-only报告64/64 pass、0新CAD操作、quality_accepted=false；这是范围诊断，不是新CAD或当前任务验收。新增负例拒绝错误index、错误Native几何hash、缺少source/native证明，以及用无原图primitive报告替代完整区域。pnpm typecheck、pnpm test（380/380）、pnpm smoke通过。


2026-11-28 BUG114 / #20：pnpm typecheck、pnpm test（381/381）、pnpm smoke（真实DSH组件，非API/CAD）通过。新增索引直接图层写回执440KB进入provider消息的反例，确认精简后仍先执行独立回调、保留操作关联，显式查询不受影响。同一748实体真实留存postflight的DSH组件对照473987→47316消息字符，减少90.02%，无新CAD/API调用、quality=false。attempt09原始图新鲜真实执行到885确认/0未知后为应用新修复而安全保全874实体待验稿；不修改原quality或算完整验收。原97份保护hash相同，新基线103份。新版完整模型＋AutoCAD整图回归结果随后补记。


2026-11-28 BUG115 / #20：pnpm typecheck、pnpm test（393/393）、pnpm smoke（DSH组件、非API/CAD）通过。新增有界只读观察集成夹具：17源窗口全部评审、6次新鲜Native全读、3检查点；每组post-read之前零区域晋级。末次Native变化/失败、视觉取消、写入/断连/换图/换原生目标/frozen全为负例；无after hash的观察恒不能complete；无源对象的图层后钩子不重复Executor已有全读。7目标的3次补拍在2次全读之间完成，末次变化时所有源项保持committed。真实attempt10仅保全待验稿：557确认/0未知、547实体139527字节；旧103项hash相同，扩展109，quality未改写。


2026-11-28 BUG116 / #20：pnpm typecheck、pnpm test（398/398）、pnpm smoke（DSH组件）通过。新增ExecutionSession确定性MCP夹具验证局部快照只get_entity、不全扫、不覆盖全图计数，空/重复/过量/负ID与返回ID不符拒绝；同一局部对象不能复用成全图快照。补全检查点的历史源项变化/缺失/额外实体反例、局部观察成功但全图checkpoint失败不能释放、受控全图缓存5秒过期/未来时间反例、原生图层fresh查询复用与显式改色必须执行，以及primitive结束复用不省略完整源窗口新读。真实attempt11为应用新修复而安全保全：397确认/0未知、390实体104692字节，旧109份不变，115份新保护清单；quality原记录不修改。


2026-11-28 BUG117联合补修：Cader373e2bb（398 TS/typecheck/DSH component smoke、两组CI通过）＋MCP619696d（317 Python/34 CAD未启用跳过；Ruff isolated E4/E7/E9/F及触及文件format通过）。独立真实COM新文档2层后10次fresh读取全准确，0模型、0几何实体，组件DWG新路径；旧路该次未复现间歇错误。原始attempt12首次依赖预检缺层保留，未冒称新代码曾跑在旧Python进程；安全保全221确认/0未知/1派发前失败，218实体71609字节，旧115项不变，新基线123。新Cader＋MCP完整原图结果另记。

BUG118 / #20：typecheck、400/400 TS测试、DSH组件smoke通过；原始Native极小笔画同实体宽窗真实Vision通过仅作诊断，不是整图结果。959实体待验稿和132份保护基线留存。详见 [取景与实际验证](2026-11-28-tiny-source-framing.md)。

REQ053 / BUG119：pnpm typecheck、pnpm test 404/404、pnpm smoke通过；第一次config fixture把可选时长键当作显式默认导致失败，改测timeout回退；首次观察fixture返回类型失败后修正，原日志保留。新增尾项优先、编译层新建守卫、次数持久化/耗尽、64建议及显式6h/24h配置边界，默认仍30min/2Mtoken/400CAD。实际attempt14因研发辅助清理错误退出，Native2647项独立源检查通过并外部保全，非整图通过。见 [详细测试与限制](2026-11-28-source-observation-tails.md)。

BUG120 / #20：pnpm typecheck、pnpm test 411/411、pnpm smoke通过；uv Ruff check/format及pytest21通过。受限stderr、明确资源状态与未知终止区分、无凭证子环境、Scheduler即时停止、实际DSH一次失败后零后续模型/Native步骤夹具通过。原始32项本地helper组件复验一致，原始整图仍待真实完整验证；999 Native项保全并独立源码几何匹配不是整图通过。详情见 [实际证据和限制](2026-11-28-source-helper-resource-failure.md)。

BUG121 / #20：原始attempt16在298个已验证实体后检查点替换失败（301确认/0未知），旧catch丢失errno；保留原quality、完整临时候选和待验稿。新增Windows有限rename重试及stage/errno诊断、编译失败立即DSH交接。实际本机共享句柄复现EPERM，短占用释放后成功、持续占用失败且旧内容/候选保留；不把该复现断言为旧错误唯一原因。typecheck、417 tests及DSH组件smoke通过，完整原图仍待通过。详见[检查点修复](2026-11-28-checkpoint-replacement.md)。

BUG122 / #20：真实整图attempt17在2982已验＋32已确认待验时模型QUOTA。只读checkpoint错误继承provider停写门禁，保存后仍报QUOTA并覆盖错误阶段；旧检查点2985确认操作滞后于实际3018。新鲜Native3014项独立源检查全通过。补provider暂停只读checkpoint、原连接精确已确认后缀对账（参数/源ID/NativeID及完整几何），不改视觉结论、不接管新连接、不放行unknown。typecheck、431 tests、DSH smoke通过；旧已加载进程需要有归档和回执的一次受控迁移，不能冒称原生执行新分支。整图仍待验。详见[暂停对账](2026-11-28-provider-pause-reconciliation.md)。

BUG123 / #20：实际attempt17未成功续跑，旧CLI 16MB上限拒绝58.5MB质量记录，未捕获异常导致原驱动退出/连接释放。新增统一256MiB分块有界证据读取、已加载resume对象复用、尺寸/格式错误非致命reply，owner不dispose。434 tests/typecheck/smoke通过；同一实际失败记录新入口完整加载约330ms且字节hash不变。旧3014实体DWG和P1验证保留，整图未过；下一轮必须新工作图，不能虚称原连接仍在。见[大记录证据](2026-11-28-large-quality-manifest.md)。

BUG124 / #20：真实原图未执行源文字项出现宽图邻行串读、76×27微小TARGET一清晰一不确定。补所有生产/观察分歧必须两次目标证据、有界队列尾项保持uncertain、nearest整数显示放大和逆坐标、仅未执行源项可刷新。446 tests/typecheck/smoke通过；原始目标真实模型两次一致、0CAD，实际发送图与独立逐像素复制证明一致，原源图不改写。活跃attempt18仍a084，证据尚未导入质量文件，不能称Native/整图通过。见[目标证据](2026-11-28-literal-target-proof.md)。

REQ053 / BUG125 / #20：继续任务时发现旧writer及本机AutoCAD均不在，最后审计只读query准备，退出原因未证实。没有再从头重画、删锁或接管旧图。202/202保护hash相同，最大已保存3014实体待验DWG及只读副本文件头/字节/hash一致，整图仍未过。补CLI原连接丢失预检：原连接/文档/Native身份不一致在runner前返回ORIGINAL_TASK_CONNECTION_LOST；两种继续入口零模型/零CAD夹具通过。typecheck、455 tests、DSH组件smoke通过。新增MCP受控检查点副本/实体映射协同建议（未实现、未实测）。见[实际证据](2026-11-28-lost-owner-preflight.md)。

REQ053 / BUG126 / #20：接入MCP1866b07恢复候选。实际旧Native与readonly-02完整快照3014唯一投影对应、无二义，仍不证明历史缺字段；用户明确批准新恢复基线，审批另记。补受控fork回执/全映射校验、Harness-only一次恢复入口、新owner/新任务源ID重绑及全量待视觉复验、恢复观察批次额度。482 TS/typecheck/smoke、Python30/Ruff通过；MCP真实留存fork回执3014项生产parser通过仅组件。新实机恢复/模型续绘/整图验收待完成，草稿不合并。见[接入记录](2026-11-28-checkpoint-fork-adaptation.md)。

2026-11-28 / REQ-053 / BUG127 / #20：pnpm typecheck、pnpm test（484/484）、pnpm smoke通过；新增真实stdio延迟fixture两项通过，分别验证生命周期独立超时、普通工具短超时及同连接继续查询。此为协议传输组件，不是真实CAD成功恢复。真实attempt19超时未知，独立只读3014严格字段匹配仅为副作用核查；用户批准封存，新授权恢复另记。69390bf两项远程CI成功。

2026-11-28 / #20 / BUG128：Node24.9.0下typecheck、494/494 tests、DSH组件smoke通过，10项新参考图/异常来源持久化/真实任务装配测试通过。真实attempt21：fork恢复3014实体、总346846ms、新身份/映射/Native读回及文件通过，0 unknown；已启动真实模型续验，尚非整图通过。旧原图、claim、屏障及224项保全不改写。

2026-11-29 / #20 / BUG129：Node24.9.0下pnpm typecheck、pnpm test（496/496）、pnpm smoke通过。两项直接Harness反例验证恢复区域无checks时零主模型先新鲜读回/受控视觉，Native不符零视觉且committed待验。当前真实attempt21继续原owner，不冒称热加载新分支；最终原图尚待验。

2026-11-29 / #20 / BUG130：Node24.9.0 typecheck、500/500 tests、DSH组件smoke通过，源读取/刷新20项focused通过。测试文字为合成通用说明，不复制私有图纸内容。独立真实模型对原图单项复核3次，16287 tokens、双TARGET clear，0 CAD操作，未作为整图通过；主任务的未执行源事实迁移和完整验收待追加。

2026-11-29 / #20 / BUG131：Node24.9.0 pnpm typecheck、503/503 tests、pnpm smoke通过。真实MainAgent对3619项原执行facts的投影状态请求成功，6869 reported tokens、0工具/0CAD。只读保存检查点采集中；不标原图完成。[记录](2026-11-29-execution-context.md)。

2026-11-29 / #20 / BUG132：Node24.9.0 pnpm typecheck、509/509 tests、pnpm smoke通过；新增6项恢复完整窗口Harness组件反例。真实attempt22 fork3619项/158377ms通过，新修复路径未标实机通过。[记录](2026-11-29-restored-window-routing.md)。

2026-11-29 / #20 / BUG133：协同MCP checkpoint30 tests、全347 passed/34 skipped及两项远程CI通过；最低查询权限读取真实已退出writer38636 exit0，仍拒绝当前运行PID。attempt22独立65531ms完整3619项Native比对批准基线一致，Saved=false窗口保留；这不等于新视觉验收。当前attempt23真实回归未完成。

2026-11-29 BUG134/135 / #20：Node24.9.0 `pnpm typecheck`、`pnpm test` 521/521、`pnpm smoke`通过（真实DSH、模型/Native为确定性fixture，未测完整真实app）。`uv run --project cader-mcp ruff check cader-mcp`、`ruff format --check cader-mcp`、`pytest -q cader-mcp/tests`通过（36 passed）；原图helper CLI118/118隔离墨迹clear为源图本地检查，不是CAD验收。协同MCP `python -m pytest -q` 357 passed/34 skipped，含内存MCP协议回执关联。整图真实文字修复与新完整窗口未运行；旧attempt23有真实失败，保存3620实体，0unknown，20M cap触发。见[测试边界与证据](2026-11-29-source-typography.md)。

2026-11-29 BUG136：协同MCP `python -m pytest -q tests/test_checkpoint.py` 38 passed；全量365 passed/34 skipped。真实本机有限权限查询确认原Node45716 PID复用为Chrome；这是进程身份验证，不是CAD验收。attempt24恢复在Native派发前拒绝，0模型tokens/0Native/无claim。新同授权恢复25正在运行；此前Cader02e1233的完整typecheck/521 tests/DSH组件smoke及两组CI通过。

2026-11-29 BUG137 / #20：Node24.9.0 `pnpm typecheck`、`pnpm test`532/532、`pnpm smoke`通过。包含真实DSH装配的6张配对图片（确定性模型/Native capture fixture），分区覆盖及缺图、坐标、旋转、文档、恢复、分辨率反例。原始attempt25真实模型+CAD：118次refit全部确认/批次视觉通过，完整窗口7通过28待验；P1保存/重开及独立严格Native3620、Saved=true通过，整图未通过。生产source_residual读取实际P1 Native：0missing/extra/annotation_missing/unsupported，非实际渲染验收。MCP源码无新增变更，365/34skipped及两组CI此前通过；高清真实模型/CAD回归待执行。

2026-11-29 BUG138 / #20：Node24.9.0 `pnpm typecheck`、`pnpm test`540/540及`pnpm smoke`通过。含实际DSH两次独立模型调用，每次精确2张图片（合成PNG/确定性模型和Native回调，不代表真实CAD）。Schema/覆盖/Native/source/document/uncertain/分辨率拒绝反例通过。真实attempt26使用启动时d74ff0a版本，完整35窗口高清评审13通过22未通过；新代码未热注入旧owner。909ee74独立留存真实图像模型复核已执行（reassess-single-pair26.mjs），两个分区仍未通过，36236新增tokens纳入预算；未修改原始失败。probe-glyph-path-rendering.py真实AutoCAD组件实验完成，19路径与60同边trails渲染差56像素，非Agent完整任务通过。[结论](2026-11-29-final-window-evidence.md)。

2026-11-29 BUG139 / #20：Node24.9.0 pnpm typecheck、pnpm test（557/557）及pnpm smoke通过。新增结构化缺陷框和源框到WCS一次变换、原失败保留、所有局部与完整图合取、错框/错文档/丢证据/变更截图拒绝；实际DSH两图装配及local→复用原图再评（合成图片/确定性模型和capture），不是实际CAD。新实机回归待执行。详见[实现](2026-11-29-local-defect-reconciliation.md)。

2026-11-29 BUG140/141 / #20：Node24.9.0 pnpm typecheck、pnpm test（573/573）、pnpm smoke通过；含20代history有界、追加索引不改前缀、未知/活跃批次/错Native拒绝、frozen索引续跑、gap组构造/建议、Scheduler串行新项与旧恢复前缀分离、失败局部不能进入全窗、实际DSH两图gap施工范围（确定性模型/图片/Native）测试。uv run --project cader-mcp ruff check cader-mcp、ruff format --check cader-mcp及pytest -q cader-mcp/tests（39 passed）通过。原图实际Native读回helper提467待绘项；实际fork27恢复通过/0unknown后元数据失败、0模型调用，额外98297ms完整Native保全通过；新绘制/整图尚未通过。预期DTO残差0是明确标记fixture，不是实际CAD结果。

2026-11-29 BUG142/143 / #20：Node24.9.0 `pnpm typecheck`、`pnpm test`（579/579）和 `pnpm smoke` 通过。跨 owner 同512格分组、纯未执行元数据迁移及已确认前缀保护、Scheduler自动修复反例通过；实际DSH装配以确定性模型/工具证明内部错误和批次观察后只执行一个模型step即交回Scheduler。真实attempt28补绘21项、3641实体保存及P1重开通过；独立严格Native快照93297ms、Saved=true、文件hash不变、0unknown。离线生产迁移函数对真实Native投影重分组446未执行项，保留3641已确认item/state逐哈希一致，0新增CAD/模型调用。新修复尚未进行真实模型续绘回归；累计24017657 tokens达到24M上限，整图未通过，保持暂停。见[证据与限制](2026-11-29-gap-owner-and-handoff.md)。

2026-11-29 BUG144 / #20：注册Skill的单gap组选择与局部图案/逐实体范围说明修订后，Node24.9.0 `pnpm typecheck`、`pnpm test`579/579、`pnpm smoke`通过；未新增镜像Prompt字符串测试。真实attempt29恢复3641通过，同连接克服一次TRANSPORT后新增23项，前4项批次Native/视觉通过，19项批次视觉待验；3664实体已保存/P1验证、0unknown。新Skill将通过现有Loader在下一次评审读入，旧失败不覆盖，不宣称修订后已实机通过。[范围及实际证据](2026-11-29-gap-scope-skill.md)。

2026-11-29 BUG145 / #20：Node24.9.0 pnpm typecheck、pnpm test（596/596）、pnpm smoke通过。新增恢复/普通施工两套Harness fixture：局部uncertain不升级通过、完整窗口pass独立释放且保留原报告；完整窗口uncertain、Native变化、错source/document、截图恢复失败、具体缺陷及无效报告均不得释放；新fork清除旧owner待验标志。首轮4个普通路径回归已修正范围后全绿。真实旧进程保存3715实体/P1通过、0unknown、累计24521344tokens；新调度未加载至旧进程，严格快照与新回归待完成。见[门禁及证据](2026-11-29-gap-deferred-window.md)。

2026-11-29 BUG144/145后续 / #20：uncertainty与可见缺陷、中心线框及不支持的像素映射说明修订后，Node24.9.0 pnpm typecheck、pnpm test596/596、pnpm smoke通过。attempt30真实3715恢复通过，20:48实际新增106、0unknown；真实14项uncertain保留accepted:false并继续后批，证明待验交接，未代表完整区域/全图通过。原失败、实际配对图、Skill加载hash及首次交接证据保留。

2026-11-29 / #20：主Skill明确复用当前Available清单、合法单组及Scheduler续轮职责后，pnpm typecheck、pnpm test596/596、pnpm smoke通过（Node24.9.0）。不写镜像Prompt字符串测试。真实运行仍继续，混组拒绝发生在Native派发前，旧调用用量完整保留；不以知识修订或局部通过代替整图验收。

2026-11-29 BUG146/147 / #20：Node24.9.0 pnpm typecheck、pnpm test610/610、pnpm smoke通过。14项新增确定性测试验证子请求分类迁移不改变Native/账本/预算/观察hash，不允许全局取消、过早/总时限结束、unknown、冻结或错误证据；预检和预算恢复自身失败均不得把旧用量变0。真实attempt30视觉子请求120s取消后已保存/P1验证3919实体，0unknown，26150303已报告tokens另有未返回usage调用；旧进程输入迁移后的严格对账及后续实机验收待确认。[完整边界](2026-11-29-child-timeout-resume.md)。

2026-11-29 / #20：单seed知识说明后pnpm typecheck、610/610 tests、pnpm smoke通过。既有编译器单seed扩展及单组门禁复用，不新增镜像字符串测试。真实同连接对账3919全部Source/Native匹配、7suffix、0异常，原26150303tokens/起点恢复后继续32项；22:01实际4018实体/0unknown/69待绘。源窗口及最终验收未通过前不交付为完成。

2026-11-29 22:28 / #20 / BUG148: `pnpm typecheck` passed; `pnpm test` 610/610 passed,0 skipped; `pnpm smoke` passed (DSH component fixture, not real-model/CAD acceptance). Change only disambiguates current MainAgent scheduler state/instructions; program evidence gates are unchanged. Live attempt30 retains its previously loaded assembly and is still incomplete.

2026-11-29 22:49–23:00 / #20: REAL attempt30 saved4082 entities with0unknown; P1 distinct readonly reopen/query verified; separate strict Native read320671ms matched4082 source IDs and original3715 fields by Handle except ObjectID.853256-byte DWG SHA256cc3589bdf918d7002de526fc859628b2d0b79f691f03dbae27012110a29ff77e. Native read did not Open/SaveAs/Activate/Close.224 protected files and2 parent files unchanged. Full acceptance NOT passed,5 items and all35 new complete windows/global gates outstanding. Budget audit24521344+3502536=28023880,0 later model steps. Additional private per-pass cap guard17 pure assertions passed,15 invalid cases rejected; real amendment not exercised. Approved attempt31 fork started, pending Native result. Public code6d54068 CI46273052159/46273047414 passed.

2026-11-30 / #20 / BUG149–150: `pnpm typecheck` passed; full `pnpm test`612/612 passed,0 skipped; `pnpm smoke` DSH component fixture passed. `uv run --project cader-mcp ruff check cader-mcp`, `ruff format --check cader-mcp` and pytest58/58 passed. First full Node suite611/612 exposed the old uncertainty-continuation expectation; implementation narrowed to fail/invalid early handoff, original test retained; final suite612/612. Real source formula component45 paths×3 panels, new diagnostic PID10872, no model calls; initial overlapping-panel test INVALID and preserved, corrected spacing renders remained imperfect.23 weak bridge proposals produced false gray221 glyph connections; conservative contrast64 regression added and candidates not wired to writes. Actual attempt31 stopped32008370 tokens, saved/P1 verified4087 entities,0unknown. Strict independent Native read292421ms confirmed4087 IDs and original4082 fields, Saved/hash stable. Whole acceptance NOT passed; raw evidence private.

2026-11-30 / #20 / BUG151：`pnpm typecheck`通过；完整`pnpm test`637/637通过、0skip；`pnpm smoke`通过（DSH组件fixture）。新增单元及真实DSH确定性模型集成覆盖整批容量/source失败在付费前拒绝、直删绕过、完整窗口失败自动路由、已确认半批只续删除、unknown/参数/Native前缀变化拒绝、幂等回执、原图坐标裁片与segment交集、16项上下文限额。初次known-prefix测试重复使用call ID导致重复leaf拒绝，修正fixture为新的逻辑调用ID；初次直删测试暴露no-progress后仍扫窗口，程序补明确交回并保留失败。原图分数笔画真实AutoCAD组件，生产编译/回执核对/Native读回/截图/保存成功，旧索引不变，0付费调用；独立源批准为显式fixture，不是完整真实Agent回归。第一组件层操作不支持execution/1，not_dispatched原回执和空文档保留，新文档改走现有legacy层入口并单列日志；未重试unknown。私有证据`path-refinement-native-component-v2`，原4087待验图和全部历史证据未动。Python代码无新增修改；此前58项Python检查结果保留。

2026-11-30 / #20 / BUG151跟进：`pnpm typecheck`和完整639/639测试通过（0skip）。同轮两条受控路径均检查且只消耗最后一轮，第三轮已确认前缀只续删除不消耗新轮，均由真实DSH确定性fixture验证。较早637/637记录保留为此前版本结果；真实付费整图仍未复验。

2026-11-30 / #20 / BUG151路由补充：`pnpm typecheck`通过；完整641/641 Node测试通过、0skip。真实旧失败17窗口离线装配初版6区无首缺陷可修路径，修复为继续查找实际报告后续缺陷，17/17都有有界候选，最大11371bytes、0API/CAD。无目标fixture证明0Main调用且保持blocked。新代码的真实模型整图验收仍未执行，不能把可装配候选视作质量通过。

2026-11-30 / #20 / BUG152：`pnpm typecheck`通过，`pnpm test`653/653、0skip。真实DSH确定性fixture证明源拒绝的具体反馈进入下一模型请求并可重提案；观察已绑定失败报告后可继续修正、0重复截图；stale报告阻断，未变化提案0付费源复核。8种Native/源图/文档/恢复/清理/unknown-capture/ID绑定变体覆盖。观察fixture初版错误断言无图请求也注册图片工具，修正fixture断言范围，实际受控视觉入口完整执行；未冒充实际图片上传。真实Main/AutoCAD BUG152复验尚未执行，旧失败和实际已用32534569均保留。

2026-11-30 / #20 / BUG153：`pnpm typecheck`及完整657/657 Node通过（0skip）。4个无效round记录验证0授权/0模型调用，原budget12345保留；两种预算恢复/绑定预检失败验证累计round3未变。真实aefe169进程的round重置为已确认历史失败，不热更新，不宣称新计数逻辑已由该旧进程实测通过。

2026-11-30 BUG154 / #20：新增真实DSH确定性模型跨Native证据epoch/预算恢复反例，定向5/5通过；首次完整658/658通过。补齐视觉/源额度失败码后最终完整测试与smoke运行中，最终结果随后追加。attempt33实际Main路径修订已通过生产MCP、Native及批次检查，4087待验稿保存/P1验证、0unknown、33047966累计tokens；严格Native采集中，不标整图通过。见2026-11-30-evidence-budget.md。

2026-11-30 BUG154最终：Node24.9.0 pnpm typecheck通过，完整pnpm test 660/660通过、0skip，pnpm smoke通过（DSH组件fixture，非真实模型/CAD通过）。新增视觉/源额度失败码真实诊断，不再在CLI显示UNKNOWN。未修改Python，原Python58项结果保留。实际attempt33仍停在已保存待验边界，严格快照审查中。

2026-11-30 BUG154实机跟进：d553f26两组CI通过；129531ms严格快照核对4086原Handle字段未变及1条已确认替代，4087源ID全部对应，0unknown，224受保护文件未变。正常结束旧专用writer/已保存CAD、0Save后，attempt34生产MCP fork恢复4087通过；保留round2、33047966token起点及128M总上限。实际新窗口scope已派发且458个旧视觉scope计数全保留，0unknown；完整绘图质量仍未通过。另做只读配对画幅诊断（非质量代理放行），见2026-11-30-evidence-budget.md。

2026-11-30 BUG155–156 / #20：pnpm typecheck通过；最后一次已完成完整Node为666/666（0skip），candidate_ref及已确认prefix引用追加后最新完整回归执行中，最终结果随后追加。uv run --project cader-mcp ruff check、ruff format --check通过，pytest67/67，离线Python协议smoke3/3通过（既有Pydantic lifespan前向引用警告保留）。actual-source生产helper+合法SourcePathCandidate校验82→202点、400中心线像素0无支撑，0Native/模型调用；source-model/实际CAD新候选尚待验。旧原型368点超限和首helper失败反例未删。新helper失败fixture证明显式handoff后0CAD后续写入；配置4从累计3继续4，授权6显示并审计，非法13在审批前拒绝。真实attempt34保存4087/P1通过，双文档独立严格197797ms全字段相等、0unknown、33567813tokens、round3，质量仍未通过。

2026-11-30 BUG155–156最终发布复验：pnpm typecheck通过，pnpm test668/668（0skip）、pnpm smoke通过；Python Ruff check/format-check、pytest67/67、离线协议smoke3/3通过。新增actual DSH候选ref选择依然触发独立SourceModel、未知ref/外区ID拒绝、已确认前缀ref只续一次删除；配置4保留累计3并进入4，授权6明确显示并落审计。真实原图生产helper候选支持与合法范围通过，0Native/模型；新模型/CAD候选回归仍待冷加载，未以668单测代替整图验收。

2026-11-30 BUG157 / #20：pnpm typecheck、pnpm test671/671（0skip）、pnpm smoke通过。实际DSH fixture证明首组无候选转第二组同一最终轮、4组无候选后下一轮续第五组而不重复、Main选择host预备ref仍触发独立SourceModel。五组fixture首版有可选state类型及首ID拼写问题，已修正并保留失败记录；未归因产品。实际当前报告只读scan得到4个候选，0模型/CAD；首独立scan错误导入未导出helper发生在任何调用前，修正后使用封存状态。新实机调度未运行；旧attempt35 round4、34166726tokens、0几何修改/unknown，源图质量仍未通过。Python产品未新增变更，上一67/67与Ruff/协议smoke结果保留。

2026-11-30 BUG158 / #20：pnpm typecheck通过；定向21/21；pnpm test 672/672、0skip；pnpm smoke通过（actual DSH component，非真实模型/CAD）。私有bug158-tests.txt、bug158-smoke.txt、bug158-original-small-inputs35.json。最初2项测试对被fixture绕过的provider读取事件作错误假设，已改为实际DSH附件断言并复验；真实attempt36仍为旧6c307c7，未宣称新版实机通过。

2026-11-30 BUG158 f2e8064：两组CI46305549755/46305544898成功。BUG159新定向32/32及typecheck通过；其中数值预览3个fixture保留clear/reject及原图不变，非付费模型或CAD质量实测。

2026-11-30 BUG159：pnpm test 675/675、0skip，pnpm typecheck及pnpm smoke通过；私有bug159-tests.txt/bug159-smoke.txt。实际原图attempt36已有1个经独立源批准的受控路径替换、3个已确认操作（含恢复）、0unknown，整图仍未验收；当前owner未加载数值预览，不能据此宣称新诊断实机通过。

2026-11-30 真实原图：attempt36双文档严格Native/P1保存核对通过185422ms，4086未改字段相同、1替换对应ACK及源提案；未称视觉通过。attempt37恢复4087及真实Main自主补2项ACK通过，当前4089/0unknown；新显示与数值预览的实机效果及整图验收仍待。675组件测试及两组CI成功不替代这些待验条件。

2026-11-30 BUG160 / #20：pnpm typecheck、pnpm test 678/678（0skip）、pnpm smoke通过；定向22个Harness场景通过，包括精确重复/舍入等价抖动只源读1次/0写，改动提案合法通过，以及跨fork保留拒绝。初次retry fixture未改动二次几何导致失败，已更正并完整复验；私有bug160-final-tests.txt/bug160-smoke.txt。当前37未热加载该缓存，实机仍待。文档提交54ca228两组CI46308219144/46308215409通过。

2026-11-30 BUG161/162 / #20：pnpm typecheck、pnpm test 681/681（0skip）、pnpm smoke通过；定向37/37。新增路径tight几何、context完整规范/哈希/跨界路径/快照变更/非法上下文与reject保留；初次无效tuple fixture触发TypeScript错误，显式tuple修正后完整复验。私有bug161-162-tests.txt/smoke.txt。BUG160提交0f97db4两组CI46309480054/46309474547成功。当前37未加载新装配，整图仍未通过。

2026-11-30 受控修正设置：pnpm typecheck、pnpm test 683/683、pnpm smoke通过；定向53/53覆盖3/6/12/24、拒绝25、已用12即使预检失败也不归零、原用量/起点保留。私有correction24-tests.txt及smoke.txt。现有真实37仍上限12，未声称24实机通过。0c2182e两组CI46310561985/46310557455成功。

2026-11-30 BUG163：uv run --project cader-mcp ruff check cader-mcp、ruff format --check cader-mcp通过；pytest -q cader-mcp/tests 70/70；pnpm typecheck/test683/smoke通过；uv run --project cader-mcp cader-mcp smoke 3/3（既有Pydantic lifespan警告保留）。最初新增fixture格式检查失败，按Ruff格式化后全量通过。python -m cader_mcp.smoke仅导入模块不执行smoke，未计为测试；实际使用CLI入口验证。精确原2-point输入worker重跑返回unavailable，0paid/CADcalls；原连接新执行回合待验。

2026-11-30 BUG164：pnpm typecheck、pnpm test 689/689（0skip）、pnpm smoke通过，定向task-failures12/12。测试具体源worker终止与先前阶段步骤错误、QUOTA保留、其它模型错误保留；初次nullable quality.failure类型未兼容已修正，原检查失败不抹除。私有bug164-tests.txt及smoke.txt。BUG163 CI46312441102/46312436956成功；原2point精确worker输入离线通过，原连接新pass未重新选择该ID，不宣称相同ID实机触发已验证。

2026-11-30 BUG165/166 / Issue #20：pnpm typecheck通过；pnpm test 706/706、0skip；pnpm smoke通过（实际DSH组件、确定性provider与Native fixture，非真实模型/CAD整图）。68项定向检查通过后增加5项精确子集与优先级检查，完整706覆盖全部新用例。Python未变，沿用f4fd900的70/70及Ruff/Python smoke，不重复冒称新执行。真实attempt37已保存4091、0unknown、209062ms独立严格Native核对通过，视觉失败保留，新交接实机待冷加载。

2026-11-30 BUG167：pnpm typecheck、pnpm test（708/708、0skip）、pnpm smoke全部通过。定向70/70包含fork+路径修订+显式待验gap，以及跨owner队列保留；无新增Python产品变更。真实38生产fork和保存/P1通过4091，0unknown，41478997tokens不变，随后严格双文档核对进行中；0真实视觉调用，不能称局部修正或整图验收通过。

2026-11-30 BUG168：pnpm typecheck通过，pnpm test 709/709、0skip，pnpm smoke通过；实际DSH预算交接定向20/20，新例验证候选值持久于预算队列而不重解失效引用，原1234 fixture token不归零。产品Python未变。真实39旧Node1d236a4保留，same-owner普通续跑待准未派发目标；新BUG168 Node尚未实机加载，不能用fixture标为整图通过。

2026-11-30 BUG167对账跟进：pnpm typecheck、pnpm test（710/710、0skip）、pnpm smoke通过；SourcePath定向35/35。新用例在真实对账函数中确认另一个合法源ID的待办不被替换提交覆盖。旧39真实Native续跑已完成第三次创建/删除，0unknown，不代表加载新代码。

2026-11-30 BUG169最终离线复验：pnpm typecheck、pnpm test（757/757，0skip）、pnpm smoke全部通过。包含实际DSH组件+确定性源/Native的10项成组Harness分支、7项source-only独立读取分支、28项事务/账本用例及2项pending-group fork拒绝。原始源码和真实执行轨迹仍在私有attempt39；新组功能尚未实机加载，不标真实AutoCAD或full-app-profile通过。Python未改，不重复宣称新执行。详见2026-11-30-source-label-revision.md。

BUG170最终离线验证：`pnpm typecheck`、`pnpm test`（762/762，0失败、0跳过）、`pnpm smoke`通过。覆盖冻结缺陷清单、原游标迁移、到达轮次上限后只续本轮剩余组、两组文字逐批检查及首批失败停止后组。证据保存在私有 `whole-sheet-20261127/bug170-*`；这些是组件/确定性模型/DSH Harness 测试，不代表真实原图验收。运行中的attempt39仍加载旧版，待安全保存与严格Native核对后冷加载；128M累计预算、原截止时间及已用轮次保持。

受控回归计数复验：首次全量761/762，旧授权边界fixture仍以25为非法值，按新64上限修正为65，并实际检查64轮审批文字/审计。随后`pnpm typecheck`、`pnpm test`762/762、`pnpm smoke`通过；默认3、累计轮次/成本/原起点不变。真实39未热更，新调度尚待真实冷加载，不能以此宣称原图通过。

原图真实跟进：attempt39保存4091、27 committed/0 unknown，额外213219ms双文档严格核对通过（4082不变、9当前替换及3已删除中间替换均按回执对应），整图仍未通过。224保护文件未变，正常结束本轮已保存owner后新grant恢复attempt40，实际加载7a645b3，保留52462811 tokens/1834模型步/24轮及原截止。真实Main已完成两组路径替换与本批检查，当前第25轮继续40个实际缺陷分组；成组文字尚无实机迁移，不冒称通过。详见[受控续验](2026-11-30-controlled-whole-sheet-continuation.md)。

BUG171 / #20：真实Main已发现并调用成组文字工具，失败原因是派生TEXT未保留旧组件显式owner_point，中心点将标签分到邻窗。修复为仅在自然归属不同时继承既有单一归属锚点，文字实际bbox仍须在父感知窗口内；禁止遗漏框内其它归属的碎片。保持同归属旧target完全不变，避免破坏已准前缀。真实被拒绝提案的新只读预检通过（0源模型/0CAD/0付费，不是质量验收）；48定向、770/770全量、typecheck/smoke通过。新增测试首次错误导入未公开helper，已改独立边界断言且未扩大公开API。当前40仍加载7a645b3，不热替换执行器；真实文字Native迁移待安全交接后复验。

BUG172 / #20：真实文字读者的evidence为1296字符（上限600），Schema拒绝后正好耗尽4步；原判断是uncertain/exclusively_label=false，不能借格式修复变为通过。复用DSH现有工具结果与请求钩子，仅在同一读者最后一步报告Schema错误时，补最多1步、仅可重交该报告，锁定status/text/rotation/exclusively_label；其它工具、语义变更、权限绕过、全局预算越界均拒绝。两名独立读者仍隔离，失败/不确定仍拒绝Native。16定向、779/779全量、typecheck/smoke通过；初版通用测试漏生产校验和resultText，修正fixture后完整通过，旧日志保留。真实40仍旧Node7a645b3，新逻辑待冷加载。

环境限制：09:06（Asia/Shanghai）真实40模型返回QUOTA，报告用量61844140，31/40组已处理，当前23项committed、0unknown，程序自动保存待验稿。09:08官方余额查询is_available=true、total_balance=0.02 CNY；不能把QUOTA混同本地128M耗尽，公开错误事件没有HTTP状态，尚未伪称402。已向用户请求补充对应Key账户余额；原图/连接/计数保留，未重试付费请求。[官方错误分类](https://api-docs.deepseek.com/quick_start/error_codes/)区分余额不足与限流。原始诊断及旧失败放私有whole-sheet-20261127/provider-quota40.json、attempt-40/bug172-real-format-failure.json。

09:15严格保存复验完成：attempt40的4091实体与只读DWG重开完全一致，4081基线字段未变，10个当前替换和1个已确认删除的中间替换均与账本/源修订相符；190031ms、0新的Open/SaveAs/Close/Activate、0unknown。累计61844140 tokens、2047模型步、修正25轮、31/40个报告分组已处理；完整图纸仍未验收。待验DWG及全部快照/账本保留，writer28288与CAD72208原连接继续保持，未消费下一轮grant。224保护文件未变。等待对应API账户补充余额；128M与原截止不变。BUG171的CI46330804621/46330799333、BUG172的CI46333316506/46333309271均成功，实机新代码仍待冷加载。

10:50用户确认充值继续，官方只读余额接口已确认恢复可用；密钥、账户标识及新余额不提交仓库。原128M、6000模型步/64修正轮、原起点及23:00:48截止保持。新鲜278625ms双文档严格Native复验4091通过，哈希与等待前一致、0unknown；旧owner正常退出、0额外Save，224保护文件未变，另外三个CAD窗口保留。新grant41已消费并生产恢复4091，实际加载ebda3ee（含BUG171/172），11:04真实Main从25轮31/40续至32/40，原61844140 tokens/2047步均保留。未重放已确认操作，旧视觉通过不复用，整图仍待验。

本轮私有回归驱动另复用既有Scheduler executionStop接口，加入宿主单次检查点请求：绑定writer/task/connection/source，整批或已准前缀未结束时延后，unknown/frozen不解除；仅允许安全边界停存，不打断Native。5个确定性控制fixture通过（0模型/0CAD），当前未触发，不是新增CLI命令或产品权限。原始证据位于私有whole-sheet-20261127/attempt-41、provider-restored41.json和host-checkpoint41-review.json。

BUG173 / #20（2026-11-30）：真实 attempt41 的完整标注框因超出紧缺陷裁片而被 SOURCE_LABEL_OUTSIDE_REPAIR_SCOPE 拒绝；其中一次仅底边超出2像素。确认这是程序范围过窄，不能归因于模型服务或提示词。另有单条完整字形被最少2路径条件误拒。修复为有证据锚定的完整标注范围：同一父感知窗口内、最长512像素、与报告缺陷相交、必须包含本组已报告路径、全部同归属且完整选择；允许1–63条路径。两次独立源读取新增源图周边上下文，仅帮助区分字符与图形，BASE仍是字面值依据，不提供主Agent猜测或前次读者结论。新观察方法有版本，旧拒绝记录保留。独立读取、权限、预算、先TEXT后删除、未知写入冻结及批次/全窗/整图/DWG验收不变。

验证：pnpm typecheck、编译后69项定向测试、pnpm test（784/784、0跳过）及pnpm smoke通过。初次直接对TS运行测试因fixture的.js导入无法解析而失败，改用仓库标准编译输出后通过；第一次typecheck的数组索引未收窄已修正，旧日志保留。真实被拒绝的两提案仅做数值范围重检通过（0付费模型/0CAD写入），不是源字面值或视觉通过。attempt41实际加载ebda3ee，不能用这些新测试冒称已实机修复。私有证据：whole-sheet-20261127/bug173-*、attempt-41/bug173-real-scope-preflight.json。

attempt41经宿主绑定身份的单次安全检查点停存：累计63,766,836 tokens、2097模型步、第25轮37/40组；4091实体，2 committed（恢复与保存）、0unknown、0几何修改。完整图纸尚未通过，原128M及11月30日23:00:48截止保持；保留旧图/账本/视觉失败及另三个CAD窗口。独立严格Native保存核对与冷恢复结果另追加，不沿用旧视觉通过。
11:34受控冷恢复：attempt41安全停存后，401187ms额外双文档严格Native核对通过，4091实体全部基线字段一致，Saved=true，DWG只读重开相同；0unknown、0新几何写入。正常结束writer66304及专用CAD64432，0额外Save，224保护文件未变，保留5992/10872/60240。BUG173提交3d52394及Skill同步f356b1d已推送，后者CI46346899147/46346894204全部成功。新的一次性grant42经本地操作员审查后消费，真实恢复4091成功；writer59372、专用CAD72532，实际加载f356b1d。累计63,766,836 tokens、2097模型步、第25轮37/40组及原起点均保留，128M/原23:00:48截止不变。真实Main已自主调用质量诊断及局部原图工具，尚无新文字Native迁移；整图仍未通过，旧视觉不沿用。证据：私有whole-sheet-20261127/continuation-plan42.json、attempt-41/saved-checkpoint-proof-before42、attempt-42、bug173-ci-f356b1d.json、preservation-before42.json。
BUG174 / #20：真实大图完整窗口仍显示漏笔，实际A/B确认；全局gap_discoveries已用3次，而局部refine只允许替换旧路径，缺少受控追加路径。补齐失败报告绑定ROI、真实PNG哈希检查、新鲜完整Native前后对账、原坐标局部残差候选及既有add-only索引迁移；Main仍通过原source-batch自主选择，不自动执行固定计划。每个ROI无进展持久化防重复消耗，未知写入/文档变化/预算停止仍阻塞，新增后完整窗口/全局/DWG重验。14项定向调度与8项Python定向通过，真实原报告只读预检53ROI（0paid/0CAD）。真实42已安全保存4091、0unknown，65142605tokens/2139步/26轮3/43组保持；新代码尚未实机加载，整图未通过。详见[补绘入口](2026-11-30-reported-local-gap-recovery.md)，全量与真实结果另追加。
BUG174最终离线复验：pnpm typecheck通过；pnpm test 798/798、0失败/0跳过；pnpm smoke通过；uv run --project cader-mcp ruff check cader-mcp、ruff format --check cader-mcp、pytest -q cader-mcp/tests（78/78）及cader-mcp smoke（offline-protocol 3/3）通过。新增14项调度/8项Python范围检查，并重新覆盖完整既有回归。它们不代表真实原图通过；原owner安全停存，独立Native核对及实机冷恢复另记录。中间796项通过记录和所有早期失败原样保留。精确输出：私有whole-sheet-20261127/bug174-*-final.txt及bug174-python-smoke.txt。
12:18真实联合续验进展：attempt42的4091实体经过385047ms额外双文档严格Native核对通过，保存/只读重开一致，0unknown、0新增几何；累计65142605tokens/2139步/26轮3/43组保持。正常结束writer59372和专用CAD72532，0额外Save，224保护文件未变，保留其它三个CAD窗口。BUG174提交ef8b85b已推送，CI46350935332/46350929453成功。实际保存快照的只读预检得到53个报告ROI、23条新笔画候选（0模型/0CAD调用）。新grant43消费后真实恢复4091，writer73460/CAD62904实际加载ef8b85b；新鲜完整Native前后对账后，实际触发task.source_local_gap_candidates：53ROI、23pending、quality_accepted=false。旧4091状态未重放或改写，旧报告/分组进入历史，第26轮保留。独立源图模型正在核对新候选，尚未发生候选的Native执行，整图未通过。原128M及23:00:48截止不变，未修改独立AutoCAD-MCP产品代码。私有证据：continuation-plan43.json、attempt-42/saved-checkpoint-proof-before43、attempt-42/bug174-offline-residual-preflight、attempt-43、bug174-ci-ef8b85b.json、preservation-before43.json。
12:30真实进展/失败保留：实际Main已自主调用原cader_apply_source_batch，23个新增路径均取得succeeded/native_acknowledged回执；本轮24 committed含恢复1、绘图23，0unknown。新ID中12已批次verified，另11仍committed；后一批真实视觉报告valid=true但verdict=fail，实际A/B核对确认同一区域仍有粗线、断段和交叉笔画差异。Scheduler转correcting，未标任务完成、未重放23笔画或整图重建；4114仅为当前账本关联实体总数，最终保存/独立DWG和全部源窗尚待验。最新文档提交84d1f64的CI46352460375/46352453851成功；运行中的Native执行器仍ef8b85b。证据：attempt-43/regression-events.jsonl、execution-d18d3c93-f4d7-4701-900c-98586541e973/execution.jsonl、真实批次capture回执与root-gap-batch-source.png。此处记录真实局部失败，不能把BUG174入口修复等同于整图质量通过。
BUG175 / #20：真实Main正确识别局部粗线/断框，但圆弧专用fit_paths不能给出非圆框线/分支候选。保留圆弧路径，补齐原范围内的有限源墨迹连通拟合和源线宽估计，保留顶点顺序/重复/端点/闭合性；适配器检查锚点，不跨白缝或自动重建符号。原工具/独立源检查/权限/预算/串行Patch及全图验收不变。typecheck、803/803 test、DSH smoke、Ruff/format、83/83 pytest和Python offline smoke通过。实际6条失败路径的只读预检得到4个有效候选、2不可用（0paid/0CAD），尚非实机验收。真实Main已自主直接参数替换1条路径，Native26 committed/0unknown；不冒称使用了新版candidate_ref。原证据及预算保留，详见[源笔画拟合](2026-11-30-connected-source-stroke-fit.md)。
BUG176 / #20：真实失败窗口覆盖多个执行owner，原代码只给观察窗口自身找修正目标，邻区边缘路径无法直接排队。复用原crop/段相交上下文，按真实Source ID归属分发同一实际失败报告，保留原窗口未验收状态；不改owner、实体、权限或通过条件。9新定向、33项DSH/路由及typecheck/812全量/smoke通过。初次809/812的3个老fixture缺少失败定位，补为显式source_bounds后通过，旧失败保留；真实报告只读预检4owner，0paid/0CAD，尚未实机加载此路由。[路由及宿主问题](2026-11-30-overlap-owner-repair-routing.md)记录私有暂停V1旧输入跟踪故障、未来V2的10项控制fixture及Windows符号引用EPERM完整回滚；当前不篡改输入/账本或强停。原128M、原起点/截止、历史证据均保持，整图仍待验。
13:24私有宿主交接补记：符号引用EPERM已回滚；首次转发尝试因phase已进入drawing被严格前置条件拒绝，0文件修改。13:19在vision、0unknown、无active/pending Native批次、相同task/connection/document/source和未重置预算条件下，先将原恢复输入逐字节封存（SHA ade6f4…b054），再把程序真实当前quality输出逐字节复制到私有工作清单路径，收据记录两端SHA；没有修改当前生成清单、任何Native结果/快照/账本或预算字段，0模型/0CAD调用。不是伪造工具失败或绕过写屏障。13:24同一真实OPERATOR_CHECKPOINT_REQUESTED在当前验证单元结束后被程序消费，开始正常保存待验稿；累计66963795 tokens/2232模型步/第27轮，32 committed/0unknown，全部旧输入/证据和新用量保留。保存/P1及独立严格Native结果另追加，尚未宣称整图通过。证据：attempt-43/resume-quality.original-before-working-state-forward.json、cooperative-working-state-forward.json、controls/processed-source-geodesic-safe-cold-update.json；未来新进程使用已通过10项控制fixture的V2直接跟踪当前输出，不需要这次兼容转发。
BUG176恢复入口补齐：检查实际停存清单发现只保留观察区域的source_path_repair_requested；现在恢复时把同一份绑定源图的保留报告作为SOURCE ROI线索，按真实owner重新排队，记录report SHA+owner去重。当前活跃批次、已准文字/路径前缀不被重排；无本区目标的旧观察标记移交邻区，原fail报告和未验收条件保留。相同报告跨Scheduler重入不重复排队，不重放Native操作、不重置轮次/预算。新增retained-input集成与幂等断言，10项归属定向/34项DSH与路由定向、typecheck、pnpm test813/813（0skip）、pnpm smoke通过。Python未改，不将旧83项冒称新执行。此前812项及初版失败记录保留。完整版本需冷续验，当前4120项待验稿的严格Native核对仍进行中，未宣称整图通过。
BUG177 / #20（2026-11-30）：实际标注完整组查询漏掉邻区5条碎笔画（本区8条），执行完整性检查因此反复派发前拒绝。统一查询/执行校验，允许文字框在每个原owner感知窗口内的完整跨区组；保留原片段/实体/owner及ACK，不扩大跨文档权限，两次独立源读、先建后删、unknown冻结和各级验收仍必须通过。typecheck、62定向、823全量（0skip）及DSH smoke通过；实际失败框数值预检13条通过（0paid/0CAD，非质量通过）。新版本尚待受控冷续验，原128M/截止及已用预算保留。详见[跨区标注修复](2026-11-30-cross-owner-label-repair.md)，原始证据在私有bug177-*和attempt44；未修改AutoCAD-MCP产品。

BUG178 / #20（2026-11-30）：恢复调度入口完整Native校验后丢弃快照，首个恢复区再次全读。复用当前调用已有快照及前沿守卫，变化即重新读；不扩缓存TTL、不跨Runtime、不替代正式完整窗新鲜前/后两读或DWG验收。typecheck、24定向、825全量（0skip）及DSH smoke通过，Python未改。真实attempt45仍使用已加载dc4f43a、整图待验；暂不为该优化打断当前修正，不宣称已实机提速。详见[恢复读取复用](2026-11-30-restored-observation-reuse.md)，私有bug178-*保留测试证据；原预算/时间/原图/屏障不变。

BUG179 / #20（2026-11-30）：实际标签独立读者对数值片段纯文字性存在分歧，标签读取缺少直观路径组图。复用数值路径预览模块补齐与真实BASE严格对齐的组图；明确非源像素/非CAD/非批准，不提供Main猜测或其它读者结论。源/路径/裁片/PNG/规格均绑定摘要，读中改动拒绝；method/缓存版本3保留旧拒绝。原独立双读、Native/权限/预算/unknown和各级质量门不变。typecheck、初次38定向、补篡改测试后834全量（0skip）及DSH smoke通过；Python未改。实际两失败组各7路径仅数值对照通过（0paid/0CAD），尚待新版冷加载；不声称已解决实机分歧。详见[标签可视证据](2026-11-30-label-path-visual-evidence.md)，私有bug179-*及attempt45预检产物保留。

BUG180 / #20（2026-11-30）：真实Main因自身看图额度耗尽且不确定路径纯文字性，放弃包含实际替换的入口。增加动态只读cader_review_source_label，复用同一候选/独立双读；同提案后续写入复用源证据，但Native/权限/预算/ACK和最终验收全保留。缓存绑定源及有效几何，0Main看图额度可咨询，拒绝显示错误，服务失败立即交Scheduler；不增加上限。新提案规范字段顺序，旧ACK前缀原顺序/摘要保持。初次67/69两失败修复后69/69；补旧前缀用例后70/70，首次全量842/842及smoke通过，验证预留分类补齐后的最终复验另补，Python未改。新入口尚未实机加载，不声称整图通过。[只读标签复核](2026-11-30-readonly-label-review.md)记录原始原因、实现和私有证据。BUG179实际新预览已被双读者使用，但数学排版提案均拒绝，0对应写入；旧失败保持。

BUG180最终复验：加入既有验证预留分类后，pnpm typecheck通过；pnpm test 842/842、0失败/0跳过；pnpm smoke通过。最终日志bug180-typecheck-final4.txt、bug180-full-test-final.txt、bug180-smoke-final.txt保留；未冒称新Python测试或真实新入口通过。当前实机继续旧已加载版本，0unknown，完整验收尚未通过。

BUG180精确提案绑定补齐：有效证据缓存还绑定完整提案SHA，微小bounds变化不能误用四舍五入后相同的缓存键。新增0.0004源像素框变化必须重读的Harness用例；typecheck、标签定向71/71、pnpm test 843/843（0失败/跳过）及pnpm smoke通过。此前842项及早期失败保留。日志bug180-typecheck-exact-proposal.txt、bug180-targeted-exact-proposal.txt、bug180-full-test-exact-proposal.txt、bug180-smoke-exact-proposal.txt为实际输出。新入口未在旧实机进程热注入，仍待安全冷加载。


2026-11-30 / BUG181 / #20：pnpm typecheck通过（bug181-typecheck-final2.txt）；node --test dist/tests/unit/source-label-observation.test.js dist/tests/unit/source-label-harness.test.js 44/44、0skip通过（bug181-targeted-final.txt）。首轮typecheck误替换legacy fixture、首轮定向浮点ceil多1px失败均保留并修复。定位测试及DSH/模型/Native确定性fixture，不是真实模型或CAD验收；Python未变。全量及smoke结果后补。


BUG181最终复验 / #20：pnpm typecheck通过；58项标签/DSH/Schema定向通过；pnpm test 856/856、0失败/0跳过；pnpm smoke通过（真实DSH组件，确定性provider/Native，非付费模型/真实CAD/完整app profile）。初次全量850/851暴露可选保留字段导致格式修复无法触发，已修复为保留可选字段有无及值，新增5项禁止添加/删除/改写候选的用例。早期失败、修正及最终日志bug181-typecheck-final4.txt、bug181-targeted-final3.txt、bug181-full-test-final.txt、bug181-smoke-final.txt均保留。Python未改；真实新定位反馈及整图仍待验。


2026-11-30 / BUG182 / #20：pnpm typecheck通过（bug182-typecheck-final4.txt）；node --test dist/tests/unit/source-path-preview.test.js dist/tests/unit/source-path-refinement-harness.test.js dist/tests/unit/source-path-refinement.test.js 86/86、0skip通过（bug182-targeted-final2.txt）。首批pnpm test 869/869及pnpm smoke通过（bug182-full-test.txt/bug182-smoke.txt）；补重复拒绝用例后最终全量另记。首次typecheck测试导出错误保留。叠图/DSH模型与Native为确定性fixture，实际原始失败组额外预检0paid/0CAD；新实机及整图尚待验证。Python未改。


BUG182最终复验 / #20：pnpm typecheck通过；86项源预览/SourceWorklist/DSH定向全部通过；Skills同步后的pnpm test 870/870、0失败/0跳过，pnpm smoke通过（真实DSH组件＋确定性provider/Native，非付费模型、真实CAD或完整app profile）。日志bug182-typecheck-final4.txt、bug182-targeted-final2.txt、bug182-full-test-final-skills.txt、bug182-smoke-final-skills.txt。旧869及首次缺少测试导出的失败保留；Python未改。实际原始失败组的只读叠图与客户端请求SHA核对均0模型/0CAD，不升级为真实源批准或整图通过；真实运行再次命中同一旧拒绝，新代码需受控冷加载。


BUG182队列升级补齐 / #20：实际停存队列已完成旧版复核游标，单有新工具/证据格式不会再次选择该未解决提案。Scheduler现在仅在本区存在同源、未获4版对账的3版拒绝且路径仍有修正额度时，生成新的测量证据身份，安排新复核；旧组完整记录发出审计事件，Native实体/ACK/预算/累计轮次保持，仍须现有总轮次额度。4版拒绝后保持升级身份，避免来回切回旧键重复抽样。pending Native前缀、unknown、耗尽路径及无3版拒绝的队列不升级。增加旧已完成组真正进入新DSH复核的用例及5项身份/纯函数/拒绝后稳定/前缀/额度测试，typecheck和92定向通过；完整回归另记。


BUG182调度最终复验 / #20：新测量队列升级已通过pnpm typecheck、92项定向、pnpm test 876/876（0失败/0跳过）、pnpm smoke。真实DSH组件＋确定性provider/Native，非付费/真实CAD或完整app profile。日志bug182-typecheck-worklist-final.txt、bug182-targeted-worklist-final.txt、bug182-full-test-worklist-final.txt、bug182-smoke-worklist-final.txt。旧870/869及失败记录保留；Python未改。实际旧进程已因同一未解Source拒绝自然停存，6 committed含fork/save、0unknown；当前额外严格Native核对进行中，新代码尚未实机加载，整图尚未通过。


2026-11-30 / BUG183 / #20：pnpm typecheck通过（bug183-typecheck-final-prefix.txt）；100项源局部gap/修正/DSH定向通过（bug183-targeted-fair.txt）。覆盖新增pending不恢复、忙owner不覆盖、unknown/frozen/前缀不交接、源图错误/通过报告/坏或缺PNG不批准、最新先行与跨owner观察框、DSH进入原Patch及Native前缀优先。实际数据预检active_batch=true/pending_path=1，返回0恢复、0模型/0CAD，未通过清空标记制造正例。完整/实机结果另补；Python未改。


BUG183验证补记 / #20：最终typecheck通过；100定向通过；显式 node --test --test-concurrency=2 --test-reporter=tap dist/tests/unit/*.test.js 890/890、0失败/跳过通过，pnpm smoke通过（bug183-full-test-concurrency2-tap.txt、bug183-smoke-concurrency2.txt）。默认pnpm test首次889/890因无历史fixture省略operations而报错，已改无待办时不读facts、缺执行事实不恢复；随后两次各889/890，分别为单个worker整体退出无堆栈、CLI启动子进程exit1无stderr，两项单独复验通过，原因尚未查明，不断言内存或余额。CLI启动断言补充args/signal/error/stdout诊断，默认4并发交CI另验；不冒称本机默认命令全绿。已封存attempt48真实数据只读预检恢复source_tile_9历史22，Native/预算记录不变、0模型/0CAD（bug183-sealed48-worklist-preflight.json）；新调度尚未实机加载，整图未通过。


BUG183启动诊断补记：提交核对发现此前替换未命中同一行的测试断言，已用精确计数替换实际补齐CLI子进程args/status/signal/error/stdout/stderr；产品逻辑不变。pnpm typecheck及受影响CLI定向1/1通过（bug183-typecheck-cli-diagnostic.txt、bug183-cli-diagnostic-targeted.txt）；默认并发完整命令由新CI再验。旧默认并发失败和890低并发通过记录保持。

2026-11-30 / #20 / BUG184：pnpm typecheck通过；65项DSH/参考重绘定向、10项图像引用/BASE坐标契约定向通过；最终pnpm test 893/893、0失败/跳过，pnpm smoke通过。smoke仅真实DSH组件＋确定性provider/Native，非真实付费模型/AutoCAD/完整app profile。首次全量892/893的局部坐标回归已修，旧失败保留；最后用途字段补齐后再次全量和smoke通过。私有证据bug184-typecheck-final3.txt、bug184-full-test-final3.txt、bug184-smoke-final3.txt；实际新目录入口尚未冷加载，原图真实整图未通过。


2026-12-01 / BUG185：pnpm test911/911、typecheck/smoke、Python89/89、ruff check/format/Python smoke通过；MCP383通过34skip。原4121实体副本真实Native WMF→严格回执→2055×955 GDI PNG成功，0图元写入；旧未知诊断保留。最终代码复验与完整真实模型回归另补，不以辅助图测试代替整图验收。

2026-12-01 / BUG185最终执行层：912/912、typecheck/smoke及两组CI通过（7671f6f）。真实原始大图attempt53中一个原生选择辅助图＋真实DSH/DeepSeek局部affected-batch复核有效pass，0未知；全部35窗口/全局/DWG继续待验，不等同整图通过。attempt52安全暂停/严格双读未增加付费调用或重画实体。


2026-12-01 / BUG186/187：窗口及DSH早期17定向通过、补纸幅/比例/单位/窗口/后验断言后全量934通过；MCP385/34skip；真实原图只读副本两种窗口比例的纸幅前后观测/恢复及5Native顶点实际PNG落墨验证通过。最终全量及CI另补；整图35窗/全局/DWG未通过。

BUG186/187最终opt-in及隔离复验：pnpm test935/935、typecheck/smoke通过；MCP386/34skip；原图两种比例opt-in探针05/06、Native恢复及5顶点实际PNG对照通过。旧目录全量933/934失败保留，实际修复未观测引用泄漏并补Source-only CAD快照隔离。完整模型/35窗/DWG仍待验。


2026-12-01 / BUG188：pnpm test 942/942、typecheck、smoke通过。早期920/940、941/942失败保留并修复资格过宽、技术失败分类和缺operations fixture问题；未削弱旧验收断言。真实35窗/全局/DWG待冷加载，不以fixture替代。


2026-12-01 / BUG189：pnpm typecheck、test945/945（0skip）、DSH smoke通过；三个新增真实DSH调度＋确定性模型/Native用例验证有界组后的当前整窗、uncertain和后验变化，未使用真实CAD替代fixture声明。真实attempt55的源图/CAD批次通过3次、6处有ACK局部替换，0unknown；新调度真实冷加载及35窗/全局/DWG仍待验。私有bug189-*保留命令输出。


2026-12-01 / BUG190：pnpm typecheck、test954/954（0skip）、DSH smoke通过；新增9项完成修订恢复、历史ID保留、缺fork回执/外来/损坏/未完成/未映射拒绝和Native变化及有界组交接测试。Python未改。真实attempt56另完成1处有ACK局部替换与source-gap-batch通过，4121实体、0unknown；新分类实际冷加载/35窗/全局/DWG仍待验。

2026-12-01 / BUG191：93项定向、最终pnpm typecheck、test984/984（0skip）、DSH smoke通过；真实DSH v4源区域证据预检/复用/串行写入及独立验收fixture通过。983/984旧Schema fixture失败和首次fixture语法错误保留，已修正输入，未削弱uncertain/额度断言。真实新版本冷加载及整图待验，Python未改。


2026-12-01 / BUG192：typecheck、pnpm test992/992（0skip）、DSH smoke通过，新增源输入隔离、定位矛盾保留不确定/无效提示过滤、预览不可见证明及真实DSH v5预检到写入验收fixture。初次126/128标注定向失败为测试审计选到了前一padding PNG，已按当前尺寸选择，旧日志保留。Python未改。真实新版本冷续验及整图待验。


2026-12-01 / BUG193：41定向、typecheck、test1005/1005（0skip）、smoke通过；12组合逐像素与反变换中心、错误测量旧拒绝保留/新测量复验。独立旧红测45应有/0实际，原始源图修复后3角暗像素均18624，0CAD/0付费；真实冷加载/整图待验，Python未改。

2026-12-01 / BUG194 / #20：pnpm typecheck、pnpm test1006/1006、pnpm smoke通过；真实stdio负零拒绝/正零可用fixture通过，无CAD/API。MCP PYTHONPATH=工作树src，pytest395 passed/34 skipped，定向28 passed。实际attempt60截图返回未知，原连接日志随后确认succeeded/completed；未重放、未整图验收通过。环境导入/tsx首次命令失败及证据边界见2026-12-01-capture-json-numbers.md。

2026-12-01 / BUG195 / #20：pnpm typecheck、pnpm test1012/1012（0skip）、pnpm smoke通过；源观察/格式/图像目录定向58、DSH标签Harness30通过。包含两个读者各第四步Schema拒绝/第五步仅格式重交、语义漂移和伪造版本/候选拒绝、旧拒绝缓存保留。均为确定性provider/DSH fixture；Python未变，真实整图未通过。实际attempt61截图13次成功，源读者两次错误及原始证据保持。

2026-12-01 / BUG196/197 / #20：pnpm typecheck、pnpm test1030/1030、pnpm smoke通过；定位/文字迁移定向111项通过；uv run --project cader-mcp ruff check cader-mcp、ruff format --check cader-mcp、pytest -q cader-mcp/tests（103通过）、cader-mcp smoke（ok=true，已有pydantic前向引用警告）通过。原始图生产adapter+固定worker+parser取得13未批准候选；原混合框实际旧墨迹worker返回uncertain，Native已确认副作用和失败副本保留、不选择该副本为恢复基线。原始全图仍未通过，真实新入口绘图回归待续。

BUG197补充：检查点迁移必须拒绝现代源标注缺初始墨迹证明，不能用Native ACK将已知缺证据迁移为新源基线。增加不可变输入拒绝测试后，最终全量1031/1031、typecheck通过（前一轮1030同样通过）；原失败副本不改写。


2026-12-01 / BUG198 / #20：pnpm typecheck、pnpm test1038/1038（0skip）、pnpm smoke通过。增加唯一报告框错误名称、相反方向映射、新证据版本/方法与视图数量拒绝测试；有效方向证据仍不能越过墨迹证明。第一次扩展fixture未提供现代墨迹证明被正确拒绝，已将该断言明确为后续硬门，而非放松程序。原图生产adapter真实双读均clear且角度与独立源像素期望一致，新增10652tokens/2步另记；0CAD调用，不代表全图验收。Python未改。


2026-12-01 / BUG199/200 / #20：pnpm typecheck、pnpm test1049/1049（0skip）、pnpm smoke通过；Python ruff check/format --check、pytest112 passed、cader-mcp smoke通过（已有pydantic前向引用警告保留）。原图生产Node adapter/固定Python worker/严格parser返回source-ink-chord/1未批准候选，0CAD/0模型；DSH fixture验证两点候选自主选择、源复核、串行先建后删；完整窗口Harness证明未变失败不饿死未查窗口、不重采样、不提升旧失败。首轮TS测试fixture可空索引错误保留并修复。真实attempt64两处TEXT迁移（一次竖排），2批视觉pass；保存4074实体、严格Native/重开DWG一致、0unknown，完整图仍失败。修复版冷续验待执行。

2026-12-01 / BUG201 / #20：`pnpm typecheck`、`pnpm test`1123/1123（0skip）、`pnpm smoke`通过；`uv run --project cader-mcp ruff check cader-mcp`、`ruff format --check cader-mcp`、`pytest -q cader-mcp/tests`127 passed及`cader-mcp smoke`通过（已有pydantic警告保留）。新增实际DSH/确定性模型与Native fixture：局部几何迁移自主查询/提交、源拒绝/文字/QUOTA/Native变化/容量不足0写入、unknown不重放、视觉失败红色工具结果且不完成；组件测试含精确外部连接、端口接法、不可变索引、已确认部分续跑、Core恢复限定及计数保留。实际Node生产适配器→Python CV worker→严格Node parser合成源图通过，0模型/0CAD。首轮Schema条件漏array type、测试单tile/缺kind与格式错误均修正，原失败日志留私有运行目录。CI的vision组件作业显式覆盖新增CV测试。原始65仍Saved暂停、117664863tokens/3421steps/round43/0unknown，新增代码的真实模型/CAD/完整大图验收尚未执行，不能将离线结果算整图通过。详见[记录](2026-12-01-bounded-geometry-reconstruction.md)。

2026-12-01 / BUG202 / #20：`pnpm typecheck`、`pnpm test`1126/1126（0skip）、`pnpm smoke`通过；Python ruff check/format --check、pytest129 passed、cader-mcp协议smoke通过。原始索引实际只读核对3,954路径从3错误变为0错误，0模型/CAD。DSH证明组查询实现错误只耗1个fixture模型步后交回Scheduler；新增旧粗线跨框/不相关位置及新内部限制保留反例。真实66已自主选新工具，但尚无几何替换成功，119544668累计tokens/3445steps/round43保留；整图未验收。详见[记录](2026-12-01-existing-path-width-compatibility.md)。

2026-12-01 / BUG203 / #20：`pnpm typecheck`、`pnpm test`1139/1139（0skip）、`pnpm smoke`通过；Python/MCP未改，沿用已通过129项记录。新增10个缓存/补拍/Native/像素/invalid/QUOTA/范围组件反例、1个真实DSH确定性模型“新失败观察后同轮修正”场景、2个安全原因交接反例。首次fixture隐式any及错误类型属性编译失败已修正，原失败保留。真实67完成一处新TEXT替换及自动批次视觉pass、0unknown；第二处按完整已派发批次执行后安全保存。新的真实补拍和原35窗口/全局/DWG尚未通过。见[记录](2026-12-01-repair-inspection-fresh-capture.md)。


## 2026-12-01 BUG204 / #20
`pnpm typecheck`、`pnpm test`1142/1142、`pnpm smoke`通过。新增当前CAD修正观察、局部清晰跳过无谓编辑、精确端点拒绝可调整、已确认标注待验优先的DSH确定性fixture。首次测试失败（fixture未暴露CAD工具及缺少历史证据空值处理）保留，已修正并完整复跑。Python/MCP未改未重测。真实原始35窗口/全局/DWG仍未通过，不以离线结果替代。


## 2026-12-01 BUG205 / #20
pnpm typecheck、pnpm test1151/1151、pnpm smoke通过。配对范围、各自像素坐标、较大可复用源框、缺文件/框/尺寸/WCS、错WCS/越界/源不足/invalid拒绝及DSH装配fixture通过；69保留的3份实际观察与原PNG哈希只读兼容验证通过，0新API/CAD。真实新Main配对观察和原图全部验收待续。


## 2026-12-01 BUG206–207 / #20
pnpm typecheck、pnpm test1170/1170、pnpm smoke通过。实际DSH确定性fixture覆盖Native TEXT诊断/受控refit/禁止绕过，以及用户事实解决字面值冲突而原读数不改、反向提案拒绝、源/成员/路径/假回执拒绝。CLI明确源事实零模型/CAD、不改原manifest，问题汇总/幂等/显式替代/跨检查点单次局部重开通过。原始实机70完整Native/保存重开4061一致、0unknown；修复版真实Main仍待71验证。Python/MCP未改未重测。


## 2026-12-01 BUG208 / #20
pnpm typecheck、pnpm test1177/1177、pnpm smoke通过。同完整源路径组的小幅裁片变化可复用已确认事实；错ID、漏成员、旧索引、过远或无绑定拒绝。实际DSH确定性用户确认裁片变化迁移、已答复优先但Native前缀不越过通过。原始71实际路径替换ACK/Native/批次视觉pass，保存4061，0unknown；独立完整严格Native/重开核对进行中。修复版用户确认复用及35/全局/DWG实机未通过。


## 2026-12-01 BUG209 / #20
pnpm typecheck、pnpm test **1182/1182**、pnpm smoke通过。实际DSH/确定性模型与Native fixture覆盖完整源字形与邻近TEXT并列、确认迁移且邻近实体不变、明确文字图形路由零派发拒绝；局部交叠读上下文但禁止邻字refit、零路径诊断、路由升级单次局部重开且预算不变通过。初次新增fixture缺少合法源TEXT字段及合法确认raw_input而失败，修正fixture后全量通过；没有放宽生产门。72真实Main/AutoCAD保存4061、0unknown，独立完整Native/保存重开仍在核对；新版本原始整图验收未通过。Python/MCP未改未重测。


## 2026-12-01 BUG210 / #20
pnpm typecheck、pnpm test **1191/1191**、pnpm smoke最终通过。真实stdio/DSH确定性fixture覆盖截图迟到终态、处理中后原连接恢复、缺失/未恢复/错请求/错路径/非空实体变更拒绝、普通断连不额外查，所有路径只一次截图，原unknown审计保留且旧图不验收。新增fixture最初类型访问不完整联合类型导致typecheck失败，改为类型守卫后全量通过；未放宽生产校验。独立MCP worktree `python -m pytest -q tests` **396通过/34跳过**，成功capture详情深拷贝与不重放通过。Cader Python未修改未重测。旧73实机4057实体/4056未修改基线严格字段一致、新文字和布局正确、Saved=false；原capture unknown保留。修复版真实模型/35窗口/全局/DWG尚未重跑，不能标通过。


## 2026-12-01 BUG211 / #20
pnpm typecheck、pnpm test **1210/1210**、pnpm smoke通过；最终实际日志为私有bug211-final-{typecheck,tests,smoke}.txt。恢复边界32项（19个新增分支）含原unknown/manifest字节保留、明确审核后新映射、错审核/哈希/身份/终态/恢复ACK/实体变更/额外未知/图元未知、活动批次/未完标注/路径及新Native不符均拒绝。首次fixture漏retention导致严格回执拒绝，补齐fixture后通过；一次旧测试日志仍被占用，新重定向未执行，不把残留退出码当通过，改独立final日志完整重跑。待审操作员脚本无审批/执行参数时退出，AST检查通过，0CAD调用；该检查不是实际保存或恢复。原始73当前4057/Saved=false/原unknown1保留，修复后真实模型、全部35窗/全局/DWG待审核后执行。

## 2026-12-01 / BUG212 / #20 — 路径字形独立复核回退

`pnpm typecheck`、`pnpm test` **1222/1222**（0skip）及`pnpm smoke`通过；定向DSH/Scheduler源标注测试 **50/50**。新增12个确定性fixture覆盖有效曲线不触发回退、孤立假设、切边/不确定/方向冲突、跨范围拒绝、双读分歧、Main选择后源证据复用、重复查询缓存与资源/服务错误立即交接。首次服务错误仍多调用一次Main的测试失败保留；补齐额外工具错误的Runtime交接后复验通过。Python/MCP未改未重测。

提交989c190的CI 46650100023 / 46650089744均完成且success。真实原始大图保存检查点独立严格Native核对：4057实体，保存文件与哈希相同只读重开图完整字段相等；前一恢复基线4057实体字段未变，0新实体写入，0unknown。只读超时不解释为写入失败或允许重放。受控新恢复已派发一次，原始35窗口/全局/最终DWG视觉仍未通过；不可用fixture或单次重开检查替代。详见[记录](2026-12-01-path-label-role-fallback.md)。

## 2026-12-01 / BUG213 / #20 — 程序预算目录

`pnpm typecheck`、`pnpm test` **1228/1228**（0skip）、`pnpm smoke`通过；几何单元/Harness定向 **45/45**。新增6个配额反例覆盖旧路径历史独立、0/1/2/3真实组迁移、无关区域与共有lineage；查询/编译器实际复用计数，Harness模型输入获得真实预算及与schema一致的16-shape上限。没有增加原限额。Python/MCP未改未重测。原始大图真实Main误判次数和容量已记录，实际局部尚未修复、完整验收未通过；受控检查点保存中，0unknown。远程CI待本次提交后核对。

## 2026-12-01 / BUG212入口跟进 / #20

最终`pnpm typecheck`、`pnpm test` **1233/1233**（0skip）、`pnpm smoke`通过；源标注55项与几何Harness一起复验。新增5个直接查询入口场景，证明无fitter时仍有独立预审，重复结果复用，错误OCR必须由实际fixture字面值拒绝；分歧/服务/资源失败不写CAD。实际激活工具名、阶段注册列表及模式布尔值增加只读轨迹；Harness断言其与真实schema一致。清理过时Native返回类型说明和跨模式禁令，不提高权限/验收或查看额度。Python/MCP未改未重测。

真实76原始大图已由真实模型选择新增笔画，Native确认后局部source-gap-batch视觉pass，整图未通过。活动批次尚未结束时，Host检查点守卫正确拒绝切换（未派发控制文件），保留当前连接及全部已确认/未知证据。新版代码等待已知边界后加载，不热更新。用户明确仅延长总时限至12月2日23:00:48；256M及起点/已用量不变，实际运行限额待安全交接应用。

## 2026-12-01 / BUG214 / #20 — 显式修正坐标框

`pnpm typecheck`、`pnpm test` **1253/1253**（0skip）、`pnpm smoke`通过。新增20项：source/repair/group框架明确区分、不同源展示与缺陷框、像素边界浮点回环、所有形状/半径/线宽单位、默认兼容与未知框架拒绝、端口不变、错误参数后真实DSH同轮纠正且只执行有效fixture写入。两次fixture次序断言失败保留，生产检查未放宽。Python/MCP未改未重测。真实模型工具集可见与参数越界日志已证实；底层图像传输矩阵错误仍无证据。修复版真实原图回归待安全边界加载，不能报告完成。见[记录](2026-12-01-explicit-repair-coordinate-frames.md)。

2026-12-01 / #20 BUG214完整组反馈后续：Node24 `pnpm typecheck`、最终 `pnpm test` **1254/1254，0skip**、`pnpm smoke`通过。新增真实DSH/确定性源及Native fixture成员错误→派发前expected_ids→同回合正确组才写入；非真实CAD验收。最初定向tsx命令因依赖不存在失败；更正为已构建JS，修正fixture遗漏第三步后完整复验通过。失败记录保留于私有运行目录；Python/MCP未改未重测。真实77保存4058、0unknown，独立完整Native复核进行中；全35/全局/最终DWG仍未验收。

2026-12-02 / #20 BUG215：`pnpm typecheck`、`pnpm test`1266/1266（0skip）、`pnpm smoke`通过；`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`137/137、`uv run --project cader-mcp cader-mcp smoke`通过。定向Node27、Python8通过，覆盖原图坐标/反色/64上限/空白/坏输入/无批准、非法schema、真实DSH观测装配和资源失败0写入交接。实际原图只读诊断12条轴向墨迹跨度，源SHA匹配，未授予几何或任务通过。初次导入格式检查失败已修正；边界字段脚本断言退出未改动，未把未实现字段记通过；直接执行smoke模块无调用，正确CLI重跑协议通过。原支持worker未变、78未使用新观测，修复版真实模型/CAD冷加载待执行。

2026-12-02 / #20 BUG216：`pnpm typecheck`、`pnpm test`1298/1298（0skip）、`pnpm smoke`通过；定向89项及新增程序网格/实际DSH读者/错误目标路由/已知前缀用例通过。32项新增验证定位不能授予CAD写入、未知ID/跨source/crop/claim/伪造框拒绝、未决不进行局部CAD图请求且无整窗候选、原父框保留、正确定位后仍需独立局部和全窗通过。初次TS根包sharp依赖错误改为独立PNG fixture；AJV分支缺array类型被拒；fixture忽略双窗、旧测试使用旧报告被新保护隔离，均保留失败并修正/显式区分旧格式fixture。Python/MCP未改未重测。真实79数值观测已采用，首个复合修改正在执行，不能以fixture代替新定位实机验收。

2026-12-02 BUG217：Node24 pnpm typecheck、pnpm test 1310/1310（0skip）、pnpm smoke通过；uv run --project cader-mcp ruff check cader-mcp、ruff format --check cader-mcp、pytest -q cader-mcp/tests 146/146，以及cader-mcp smoke离线协议3/3通过。既有Pydantic lifespan警告保留。首轮fixture误把端点额外2像素断言为0，修正为旧容限内并全套通过；Ruff初次格式失败已修正。新增12项Node、9项Python，DSH fixture验证修复局部范围及原始全窗仍需检查。原始源图/候选离线重算比1.448拒绝，没有模型/CAD派发。真实79Saved4050实体，独立Native复核与新代码真实模型/CAD仍待完成；不作为整图验收证据。

2026-12-02 BUG218：Node24 pnpm typecheck、pnpm test1324/1324（0skip）、pnpm smoke通过；Python ruff/check format、pytest155/155及cader-mcp smoke离线3/3通过。新增13项Node严格schema+1项实际DSH切边反馈fixture、9项Python；真实原图通过新隔离Node/Python桥产生只读范围建议，原提案仍uncertain，0模型/CAD。实机80仍加载0e007f6，另一组Native文字迁移进行中；BUG218待安全冷加载，不把源码/fixture或离线源图观察当CAD验收。

2026-12-02 03:45 / BUG218真实联合部分复验：实际Main使用新component-box建议修正被拒框，重新查询7路径组；初始文字经独立源读者拒绝后依据源反馈更正并取得新证据。1原生TEXT+7旧路径删除8Native ACK、完整Native读回、真实affected-batch视觉pass、0unknown。不是fixture或整图通过。另有Saved4044严格Native/current+只读重开验证：4043旧字段未变、1新TEXT与源修订匹配、7旧实体删除。辅助脚本首轮路径错误失败保留，未计通过；修正后从头双份读取通过。81累计起点、256M/96h、142,781,506既用tokens和第53轮均保留；新修复进展继续累计。代码检查1324Node/155Python属于5e015a4；MCP未改、未重跑。35窗、全局、最终保存DWG未通过。

2026-12-02 BUG219最终交付：pnpm typecheck、pnpm test1344/1344（0skip）、pnpm smoke；uv run --project cader-mcp ruff check cader-mcp、ruff format --check cader-mcp、pytest167/167、cader-mcp smoke离线3/3全部通过。新增18Node schema+2DSH局部查询/越界拒绝+12Python组件数值检查。实际源图新Node/Python桥返回128组件/57行框、显式截断true，0模型/CAD。中间框内写入原型的1363项结果与失败保留为未交付试验，撤下源码及孤立编译产物后重新全套检查；当前交付不含该写入机制。MCP独立服务未修改、未重跑。新分析待冷加载，原35窗/全局/DWG尚未验收。
2026-12-02 / #20 / BUG220：Node24 pnpm typecheck、pnpm test1363/1363（0skip）、pnpm smoke通过；新增17项primitive参数/实际DSH派发前校验和2项空OCR后的实际DSH/Harness只读probe一致/分歧fixture，定向82/82。首个新DSH fixture遗漏启用CAD工具的注册前置，只执行1步导致断言失败；补齐禁止Native执行的注册fixture后通过，旧失败日志保留。Python/MCP未改未重测。真实82仍加载a2583eb、新代码待冷加载，原35窗/全局/最终DWG未通过。详见2026-12-02-tool-proposal-admission.md；1363为本提交实际完整套件，和此前撤下写入原型的同数量试验无关。
BUG220后续历史保护：将新路由状态限定为“本次locator fallback未读取”，不覆盖过往源读取/拒绝；增加相同被拒probe重试的实际DSH负例，仍只有1组独立读者、0 Native。typecheck、63项定向、完整1363/1363（0skip）与smoke重新通过；日志bug220-history-typecheck.log、bug220-history-targeted.log、bug220-history-node-final.log、bug220-history-smoke-final.log。实际82仍为旧装配，未把fixture结论当成实机修复通过。

## 2026-12-02 / BUG221 / #20

Node24 `pnpm typecheck`、`pnpm test`1388/1388（0skip）、`pnpm smoke`通过；定向90项覆盖strict presence/真实stdio与DSH装配、旧服务回退、损坏/异文档/仍在/读取错误、缓存不刷新及同连接恢复不重放。MCP隔离工作树定向68项；正确MCP工作目录执行完整pytest420通过/34跳过。初次错误工作目录collection失败及新fixture缓存字段typecheck失败均保留，修正后全量通过。Cader Python未改未重测。新优化尚未实际CAD部署或测时；已有83真实61路径迁移超时后0unknown，同所有者续跑，不代表整图通过。详见[记录](2026-12-02-delete-presence-readback.md)。

后续实机：83终态Saved3941，双份严格Native/current/既有只读重开一致，297250ms；3940未改实体字段不变，1新文字与源修订匹配，0unknown。新helper实际COM只读枚举3941 IDs为17688ms，准确present/absent，Saved/hash不变；不是完整MCP/自动工具时延，也不是视觉验收。be06c18 CI46759956757/46759943584、MCP831554a CI46759953923/46760273875全部success。未更新任何Python/CAD代码后重复离线测试。84原始模型/CAD回归进行中，全35窗/global/最终DWG未通过。证据与边界见同上记录。

## 2026-12-02 / BUG222 / #20

Node24 `pnpm typecheck`、`pnpm test`1399/1399（0skip）、`pnpm smoke`通过；73项定向。新增9项纯只读分区/保护/范围/能力编译边界及2项真实DSH/Scheduler确定性模型/源/Native fixture：从实际工具拒绝结果选建议、重查、源证据批准后宽2→1且TEXT字段不变；混入TEXT成员0源读/0Native拒绝。第一次新fixture尝试读取虚构source路径，补明确隔离的墨迹fixture后又被严格SourceIndex Text缺quad/score/alternatives拒绝，修正合法fixture与Native旋转后通过，未放宽产品校验。日志bug222-typecheck*/targeted*/full.log/smoke.log保留。Python/MCP本轮无代码变更未重测；真实新入口及原35窗/全局/DWG仍待验。见[记录](2026-12-02-text-free-geometry-queries.md)。

CI905e98a两组46768179807/46768169916成功。真实84Saved3941全字段current/只读重开一致、260250ms、0unknown，非整图pass。85真实MCP导入的6模块与163b444路径/哈希及当前instance匹配（不是Native/质量证据）；私有日志单wx文件冲突导致的pre-Native启动失败保留，0operations/未发restore/claim不存在、实际专用CAD0文档后另发一次性授权恢复；原未消费授权字节封存撤回。详见BUG222记录。新产品功能真实Main/Native调用及整图仍待验。

## 2026-12-02 / BUG223 / #20

Node24 typecheck、133/133定向、`pnpm test`1412/1412（0skip）、`pnpm smoke`通过。新增13项覆盖一次只读format/length恢复、失败限额、reject/分歧、已有tool/report、quota/取消/图变/预算、现代纯源及实际DSH失败run/全部usage保留与禁止失败碎片priming。最初错误码字段需类型收窄；新fixture误禁既有只读view/skill并把无停止值误写null，修正后通过，未改权限或接受规则。旧bug223-*失败日志保留。Python/MCP无产品代码变化未重测；真实新自动重试待冷加载，现85已同ownerwarm继续实际源/Native操作，不能以此代替新功能实测。BUG221真实删除+读回前两次15.462s/17.605s，scope与ACK/缺失/同文档匹配，不是整体质量通过。

08:33实际续跑记录：85严格current/磁盘只读重开3917实体、3916未改字段一致、1新TEXT与源修订一致、Saved/0unknown，299234ms；86实际加载b864b6e/ee93257后Main遭QUOTA，官方只读余额诊断HTTP200/is_available=false。3917待验稿保存与哈希相同只读重开摘要成功，原owner保留。真实BUG223自动重试未触发、完整35窗/全局/DWG未通过；不新增或虚报离线测试结果。独立严格Native复核进行中。

本次文档补记实际重新执行Node24 `pnpm typecheck`与`pnpm test`1412/1412（0skip），均成功；日志attempt86-doc-typecheck.log、attempt86-doc-tests.log。未修改Harness或Python产品代码，未重复smoke或Python检查。严格观察器首次误用了不存在的tools路径，0CAD调用即退出；定位到原有runs脚本后预检成功、再启动只读核对，旧命令失败保留，不计作Native验证通过。

08:39严格独立复核完成：86当前/既有只读重开3917实体全字段一致、全部3917基线字段未改、源账本ID准确、Saved=true/0unknown；294953ms，0新Open/SaveAs/Close/Activate，原owner保留。实际报告与双快照位于attempt-86/saved-checkpoint-proof-before87；不等于视觉或完整35窗/全局验收，未启动新恢复。

## 2026-12-02 / #20 / BUG224

Node24 `pnpm typecheck`、33/33定向、`pnpm test`1430/1430（0skip）、`pnpm smoke`通过；新增15项像素/Schema及3项实际DSH确定性模型测试，含非零偏移、四正交方向、显示放大、真实已知像素、跨Agent/图像、源字节变化前拒绝、旧原始像素及独立源BASE保留。最初错误使用未安装tsx，3个文件0用例即启动失败；使用本仓库编译JS入口后通过，日志bug224-targeted-initial.log与后续复验保留。无Python/MCP产品修改，未重复其测试；smoke明确realModelEvaluated/cadEvaluated/fullAppProfileEvaluated=false。

原始大图实际PNG只读统计证明两次真实裁剪为空白，按已显示框映射的对照有墨迹；0付费模型/0CAD，不是新工具实机调用。11:21官方接口已确认账户恢复，原owner86安全warm续跑，当前旧b864b6e实际Main完成1条路径新建/删除Native确认及局部视觉pass、继续后续源门；0unknown。新显示工具尚未加载，不代替全部35窗/全局/最终DWG验收。见[记录](2026-12-02-displayed-image-coordinates.md)。

后续实机：785ae50两组CI46805602921/46805597516成功。86新保存3917双份严格Native/current/磁盘只读重开一致，3916旧字段未变、1替换路径与源修订一致，556828ms；原8:39证明未覆盖。2902份保护文件无变化，2个已明确审核临时DWL例外。87真实完整3917恢复成功，当前MCP6模块实导入哈希匹配ee93257；Main自主使用新display-normalized的原图查看，实际返回crop/rotation/源SHA与同Agent登记的视图转换一致，未冒称真实CAD区域归一化查看或整图通过。私有bug224-real-main-tool-proof87.json与实际PNG离线数值对照保留。

87实际SourceLabel格式重试started/exhausted触发，两个无报告run输出281/305tokens且MALFORMED_RESPONSE、0工具/Native；没有自动恢复成功。仅在未结束第64轮内按原owner一次技术续跑，随后真实执行回合工具预算自动续、取得新完整框源证据、1TEXT+8删除9 Native确认和局部实际视觉pass，0unknown/3910实体。13:27保存及只读重开摘要成功，完整Native证明仍另需执行；13:30继续当前64轮未执行组，不追加额度、不重放。

显式修正上界支持：Node24 typecheck、18项定向、`pnpm test`1431/1431（0skip）、`pnpm smoke`成功，日志correction128-typecheck/targeted/node-full/smoke；默认3与其它全部资源限额未变，128授权拒绝/同意与129前检覆盖。实际87仍加载785ae50/64，未启用128。无Python/MCP产品修改未重测；smoke仍为组件验证，realModelEvaluated/cadEvaluated/fullAppProfileEvaluated=false。全部35窗/全局/最终DWG未通过。


2026-12-02 / #20 / BUG225：Node24 pnpm typecheck通过；node --test dist/tests/unit/source-geometry-boundary-context.test.js dist/tests/unit/source-geometry-query-alternatives.test.js dist/tests/unit/source-geometry-harness.test.js，38/38通过；pnpm test最终1441/1441、0skip通过；pnpm smoke、git diff --check通过。初次导出类型失败与新增fixture JSON引号匹配失败均保留并修正。原图SHA不变的只读边缘诊断0模型/0CAD，padding0/1/2/4接触数2/1/0/1，不是图纸验收。87尚未加载修复；另有保存前query_entities只读超时与Saved=false，原窗口保留并独立核验，整图未通过。Python/MCP产品未改，未重复其套件。


2026-12-02 / #20 / BUG226：Node24 pnpm typecheck、node --test dist/tests/unit/checkpoint-timeout.test.js（真实stdio延迟fixture，4/4）、pnpm test（1444/1444，0skip）、pnpm smoke、git diff --check通过。验证显式只读等待与原写入/保存/截图/检查点等待隔离，配置默认/边界及超时原证据/错误提示。不是付费模型/CAD验收；87旧运行尚未加载。Python/MCP产品无修改。

BUG225边缘明细补充：typecheck、1444/1444全量0skip、smoke与diff检查再次通过。真实索引候选均因相邻源文字保护拒绝；新增拒绝原因和实际raster边界坐标，不将空建议当成修复成功。私有亚像素诊断对全部4个真实旧提案仍拒绝，未部署替代判据。BUG226提交78f2adc的CI46841320328/46841308689均success；真实87继续旧版原owner验收。


2026-12-02 / #20 / BUG227：Node24 pnpm typecheck；node --test dist/tests/unit/source-native-text-context.test.js dist/tests/unit/source-window-pairs.test.js dist/tests/unit/source-window-pairs-runtime.test.js dist/tests/unit/source-window-hd.test.js，22项通过；pnpm test，1448/1448、0skip通过；pnpm smoke与git diff --check通过。实际DSH的配对/局部核对输入包括当前Native字面值，local-fail仍拒绝；纯源读者未添加Native内容。不是视觉正确性实测，旧87仍未冷加载。Python/MCP产品未改。

2026-12-02 / #20 / BUG228–230：Node24 pnpm typecheck通过；node --test dist/tests/unit/restored-window-routing.test.js dist/tests/unit/checkpoint-resume.test.js dist/tests/unit/progressive-runtime.test.js dist/tests/unit/task-failures.test.js，103/103通过。私有副本仅恢复旧排序的负对照2项按预期失败（控制组，不计产品测试失败或质量通过）。实际DSH构造65/128、非法边界、额度保留及初始化失败诊断已覆盖；无付费模型/Native调用。真实88旧版ecc2d7f初始化失败及尚未通过的整图仍保留；完整套件/smoke/CI和冷加载实测另记。

最终同一代码：pnpm typecheck、pnpm test1459/1459（0skip）、pnpm smoke及负对照再次符合预期，日志bug228-230-typecheck-final/node-full-final/smoke-final与bug228-negative-control。为避免排序反复深拷贝大账本复用当前已验证terminalFacts；Native前后括号及所有验收检查不改。smoke为组件验证，realModelEvaluated/cadEvaluated/fullAppProfileEvaluated=false；无Python/MCP产品变更，未重测其套件，真实原图与CI另记。

19:03：0842485的CI46864595244/46864584866均success。88真实保存3910独立双份严格Native/只读重开一致、Saved/0unknown，401719ms，0额外Open/SaveAs/Close/Activate。89一次性实际恢复3910及新Native完成，真实构造入口64/128，165216389tokens/4616步及所有既有预算/起点保留，进入完整区域检查。该时点无新付费模型结果，不能标为新模型纠错或原35窗/全局/DWG验收通过。证据私有attempt-88/saved-checkpoint-proof-before89、attempt-89/restore-result/restore-ready与原始轨迹；旧失败保留。
2026-12-02 / #20 / BUG231：pnpm typecheck；node --test dist/tests/unit/source-grounding.test.js dist/tests/unit/source-grounding-routing.test.js dist/tests/unit/source-window-pairs-runtime.test.js，44/44；pnpm test1467/1467、0skip；pnpm smoke通过。实际DSH输入排除真实传入的父type/location坐标标记，非法目标在源预算/模型前拒绝，合法坐标印字及旧证据拒绝有覆盖。私有旧载荷负对照1项预期失败且布尔探针确认真实输入泄漏；初版只看外层错误文本的诊断失败保留。Python/MCP产品未改。89真实旧版因TRANSPORT暂停，3910实体严格双Native/只读重开一致、Saved/0unknown/430047ms；新版模型/CAD、CI与35窗/全局/DWG仍待验。

2026-12-03 / #20 / BUG235：pnpm typecheck；node --test dist/tests/unit/source-geometry-scope-feedback.test.js dist/tests/unit/source-geometry-primitives.test.js dist/tests/unit/source-geometry-harness.test.js dist/tests/unit/source-geometry-port-references.test.js，51/51；pnpm test1507/1507、0skip；pnpm smoke通过。日志geometry-scope-typecheck/targeted/tests/smoke。真实DSH+Scheduler的确定性模型/源/Native夹具覆盖具体拒绝事实进入下一模型请求、0派发后合法修正仍执行原门；三条实际原图拒绝的只读算术复放0模型/0CAD，不能当实机通过。没有Python/MCP产品变更，未重复其本地套件；新版CI、实机和整图另记。

2026-12-03 / #20 / BUG235跟进：141c6db的push46951092972/PR46951114316，Windows/Linux DSH与Python、source-vision五项均success。真实92安全保存及独立双严格Native/只读重开核对3852实体通过（183593ms、Saved、0unknown），新增对象符合源账本，非图纸质量通过；93修复版实际恢复3852及身份/模块来源核对通过、原计数保留，当前真实Main/Skill已加载。4990保护路径0变化/0错误。scope_diagnostic实际模型行为和整图尚待验；正常Quit退出延迟导致的一次发grant预检拒绝已保留，没有绕过dead-owner门或重放请求。

2026-12-03 / #20 / BUG236候选Skill改进：pnpm typecheck、pnpm test1507/1507（0skip）、pnpm smoke通过，私有crossing-scope-typecheck/tests/smoke日志。沿用原pass与uncertainty矛盾拒绝及无效/取消/不确定不得完成的负例，没有镜像Markdown测试或修改Schema。只读查看原源裁片和已捕获实际CAD截图，0额外模型/Native调用；当前真实文字事务继续串行，不热改Node。真实新资源加载、分类效果与整图尚待验。

2026-12-03 / #20 / BUG237–238：pnpm typecheck（response-scope-typecheck-final2）；node --test dist/tests/unit/verification-scope-budget.test.js dist/tests/unit/progressive-response.test.js dist/tests/unit/progressive-runtime.test.js dist/tests/unit/source-window-pairs-runtime.test.js dist/tests/unit/task-failures.test.js dist/tests/unit/truncation-recovery.test.js，69/69通过。真实DSH与生产阶段包装器、确定性模型，原每范围重试负例保留；5000次切换不分配历史，旧0项过滤不改正计数、总用量和原输入。负对照恢复旧任意查询完成标记，1项按预期失败，日志单独保留，不混为CI通过。初版type/fixture凭据/重复hint失败保留。最终全量与smoke另记，Python/MCP产品未改。

04:46 / BUG237–238最终：pnpm typecheck（response-scope-typecheck-final3）；node --test dist/tests/unit/progressive-response.test.js dist/tests/unit/progressive.test.js dist/tests/unit/source-path-refinement-harness.test.js dist/tests/unit/verification-scope-budget.test.js，81/81。pnpm test1524/1524、0skip；pnpm smoke通过，日志response-scope-tests/smoke-final4。全量前一次过宽EMPTY分类使已确认路径批次未继续整窗复验，修正真实受控批次交接与查询空决策区分，旧fixture断言保持；新增DSH已确认前缀正常stop与max-tokens正反例，未知/冻结不交接。旧失败、负对照预期失败独立保留；真实新版与整图仍待验。

05:06 / BUG238实机恢复：b1e7d11的CI46967326091/46967315573五项success。93保存3831实体双严格Native/只读重开一致、0unknown，162344ms；94实际恢复3831全映射并重新绑定身份。scope-migration-observed94逐键确认425源/1523视觉正计数全部保留、1623零占位过滤，累计851及原预算/起点不变。5247保护路径无变化/读取错误。新模型响应恢复、35窗/全局/最终DWG尚未通过；此记录为实机恢复证据，无新产品代码或重复离线测试，Python/MCP产品未修改。

05:15 / 94模型服务限制：真实Vision 27次tool-calls结束、1次error/QUOTA，新Skill资源921已加载；无真实Main或截断恢复分支。安全保存后独立严格双Native3831实体全部基线字段相同、源ID一致、Saved/0unknown、157765ms，观察者0额外文档写操作。累计193389068tokens/5257步/76轮保留，原35窗/全局/DWG未通过；同一owner保留待用户处理provider额度，不重放/新建恢复。官方只读余额返回可用和小额正余额，未据QUOTA宣称余额为0；旧失败及证据保留。文档62684ee的完整五项CI46970875788成功。

2026-12-04 18:24 / #20原图同owner续跑：官方只读接口确认账户恢复可用；用户只批准延期至12月5日23:00:48。执行observe-known-saved-checkpoint-v2.py 94 --pause-pass=0 --proof-name=saved-checkpoint-proof-recharge-20261204，严格当前/只读重开3831实体一致、3831基线字段未变、源ID一致、Saved/0unknown、459969ms、0额外文档写操作。复用reviewPassBudget及原暂停命令，逐项核对任务/Native身份、全部预算与pending后，实际host接收同一任务新时限；不改原起点/193389068tokens/5257步/76轮，不新建fork或grant。没有产品代码/Python/MCP变更，未将旧1524项离线结果记成本日重测；真实模型和全部窗口质量另记。

18:27补记：pnpm typecheck、pnpm test本日实际执行通过，1524/1524、0skip、79330ms（resume-20261204-typecheck/tests）；属于组件/确定性模型测试，非原图通过。新质量清单确认同一任务/连接/Native、新时限及所有既有计数/上限正确，见same-owner-budget-observed-20261204。无Harness/Python代码变更，未重复本地smoke或Python套件。

19:22 / BUG239：pnpm typecheck；node --test dist/tests/unit/source-geometry-confirmation.test.js dist/tests/unit/source-geometry-observation.test.js dist/tests/unit/source-geometry-revision.test.js dist/tests/unit/source-geometry-harness.test.js，77/77；pnpm test1539/1539、0skip、73895ms；pnpm smoke通过（组件、realModelEvaluated/cadEvaluated/fullAppProfileEvaluated=false）。实际DSH+生产Scheduler的确定性模型证明用户事实入Main/源读取、拒绝即发澄清事件，事实不豁免literal/source-fail/Native/unknown/视觉门；用户CLI、持久性、篡改/任务/文字冲突/前缀/范围及幂等有覆盖。初版伪文字回执fixture先被原完整性门拒绝，改为真实登记冲突后通过，旧失败保留。中间1538全量不作为最终数。日志geometry-confirmation-*-final；无Python/MCP产品变化；原图新能力实机及CI另记。

19:38坐标跟进：ef8ecaf五项CI47324688929通过。修正分类框到每次BASE裁片的程序交集映射后，pnpm typecheck、相同77定向、pnpm test1539/1539（0skip、63081ms）、pnpm smoke通过。观察请求捕获验证两种padding与部分相交的精确归一化坐标，原始事实边界和所有负例保持。日志geometry-confirmation-frame-typecheck/targeted/full/smoke。真实新入口及该后续提交CI另记，不把组件图像代替原图实测。

19:59优先级跟进：6862604五项CI47327078499通过；补齐已回答、未尝试图形组的调度优先级及一次性退出验证后，typecheck、77定向、pnpm test1539/1539（0skip、75991ms）、smoke通过，日志geometry-confirmation-priority-*。94保存后observe-known-saved-checkpoint-v2.py 94 --pause-pass=1 --proof-name=saved-checkpoint-proof-before95实机通过：3831当前/只读重开严格一致，3828基线字段未变/3退休原Handle/3最终新路径，另3个确认中间版本已退休，0unknown/476484ms/观察者0Open/SaveAs/Close/Activate。这是6次路径替换的保存依据，不是6条独立路径或全图通过；新代码实际消费用户分类仍待测。


20:32 BUG239 实机接入失败保留：attempt95 的真实恢复回执确认3831实体，实际 `/quality clarify` 已登记用户的图形分类，但首次续跑在 reference 阶段因 SOURCE_REPAIR_GROUP_CHECKPOINT_INVALID 拒绝，未调用新模型或派发绘图。已安全保存，0 unknown；不是 CAD COM 故障，也不是符号已修复或整图通过。根因确认：新装配使用了非标准组键，且允许超过现有16个规划种子的组；已有 fixture 未把装配输出交给生产组校验器。

修复复用原校验器：规范摘要键、同成员组去重替换、按最多16个规划种子分组并保留全部路径；每个实际几何查询仍独立解析完整成员，不把规划种子冒充完整组。旧版已标记 applied 的失败组通过版本化派生迁移修复，原回执、完整旧组和尝试历史保留；其他组尝试按组身份映射，不重置预算、轮次或Native状态。加载时立即运行生产组校验器，避免再次延迟到模型阶段才失败。

同时补齐图形→文字的反向执行保护：有效分类事实内的完整路径不能作为文字替换成员，查询和实际派发共用 candidate 门；只是包围框相交的邻近文字不受此阻断，篡改回执拒绝。新增实际登记→加载→生产调度校验、旧 applied 组迁移幂等、33条规划路径完整覆盖与邻近文字负例。原始真实检查点只读预检9个已有组状态全部有效，预算/Native成员未变，0模型/0CAD；不是绘图通过。实际检查命令日志 geometry-canonical-*，全量结果及CI随后追加。

20:33 最终本地：pnpm typecheck；40项定向（source-geometry-confirmation/source-geometry-harness）；pnpm test 1542/1542、0skip、71905ms；pnpm smoke均通过。smoke的realModelEvaluated/cadEvaluated/fullAppProfileEvaluated仍为false；原始检查点预检不是实际模型/绘图回归。Python/MCP产品未修改。本次真实运行失败及其保存证据保留，CI与修复版实机续跑仍待核实。


20:45 实际证据：修复提交 d13029f 的完整五项CI47335375089通过。attempt95独立当前/只读重开严格Native核对3831/3831一致，490390ms，Saved=true、0unknown，所有原基线字段未变，观察者0Open/SaveAs/Close/Activate。5612份受保护文件0变化/0错误，既有两份授权正常退出产生的临时DWL例外保持原记录。依据用户既有保存/受控恢复授权进行ROOT本地审核，封存95，正常结束本轮writer及全部已保存专用CAD文档，0额外Save；没有向用户虚构新授权。新的单次恢复请求已在修复版独立实例派发一次，尚待回执/实际模型消费分类。197829232 tokens、5351 steps、77轮及原起点/256M/128轮/12月5日23:00:48均保留，原失败和待验状态不升级。


20:59 修复版attempt96真实恢复成功3831实体；实际用户命令保留原图形分类回执ID，不伪造新答复。真实质量清单已经通过版本化组迁移，450个源/1552个视觉正用量范围全部保留，原起点/额度未重置。局部source-window新评审一份pass仅代表该局部；另一范围fail两项，未升级整图完成。真实Main已加载verification-and-repair资源（SHA0bc62305741549b78c36d89d7c194a0a062ab6382a036913f8df1e4f9e682cfd），Flash/low自主选择view_image、source_label_group、review_source_label及refine-source-label批次，尚待Native回执与批次视觉。没有把CLI确认或离线夹具记作新的几何角色实机通过，35窗口/全局/保存重开DWG仍待验。实际scope-retention-observed、regression-events和原生账本留在私有运行目录。


21:05 实际局部修正已确认：真实Main按独立源字复核，将6条旧描边路径替换为1个原生TEXT；本轮计8个confirmed（恢复1+修正7），0unknown，当前活动索引3826实体，未重放任何旧操作。Main返回SOURCE_LABEL_BATCH_OBSERVED交回Scheduler，旧窗口失败不改成通过；后续区域视觉/整图检查继续。原始3831基线和完整退休/新建回执保留。此结果只证明一次真实模型受控修正，不是原图已验收或新图已最终保存。


## BUG240 — 截断恢复重复读取同一完整 Native 快照

来源Issue20、原始大图attempt96实机账本。模型一次局部建议在源证据门被拒（0写入），随后readonly几何组查询后的响应OUTPUT_TRUNCATED。生产恢复分支先checkpoint读取完整快照成功，紧接着又observe同一图纸；第二次读取超时。此后保存前身份检查超时，保存明确failed_before_dispatch（0unknown），没有保存成功回执；不能把working副本冒充已保存稿或重放旧写入。系统同期物理可用内存约1.2GB、工具执行出现长时间延迟；低内存是环境观察，尚未证明它是COM超时唯一原因。已主动请求用户释放非CAD程序内存，保留原CAD/writer与证据。

复用已有canReuseValidatedObservation：截断恢复只先做一次新的完整读回，把同一快照交给checkpoint进行对象token、连接、文档、Native目标及操作前沿校验和源检查，再组装有界恢复摘要。不是缓存旧快照、放宽Native检查或提高token。新增task.output_retry证据事件，失败读回仍暂停，0后续修正/重放。实际Scheduler集成fixture验证一次fresh read即可恢复并完成独立区域验收；readback-fail负例仍0绘图/0retry事件。初次新增测试有unknown类型编译错误，已修正测试类型，日志保留。typecheck及40定向已通过；全量/smoke/CI与修复版实机待记。运行中的旧进程未热更新。


22:54环境复核补充：Windows System/Kernel-Power506/507记录21:30:47进入新型待机（Lid），22:21:22恢复；22:21:55再次进入（Lid），22:46:26恢复。区间与Native读回、保存前校验的长墙钟延迟相吻合；此前“内存偏紧”的观察不能独自解释该时间缺口，保留旧诊断并追加这项已证实事实。没有修改系统电源策略，已提示回归期间接电开盖避免待机。恢复后的定向只读生命周期核对：原专用CAD PID/活动工作路径匹配，3826实体、Saved=false、ReadOnly=false、quiescent=true，1个文档；0写入。该轻量检查不是完整Native快照、Cader绑定清除或验收通过。原writer和未保存工作图保留，未启动新恢复或重放操作。


23:00 BUG240本地验证完成：pnpm typecheck、40项定向、pnpm build后显式--test-concurrency=1的1544/1544全量（246494ms、0skip）、pnpm test --test-concurrency=1（脚本内仍含默认并发参数，按实际命令记录；1544/1544、68972ms、0skip）及pnpm smoke通过。smoke仍声明realModelEvaluated/cadEvaluated/fullAppProfileEvaluated=false。未修改Python/MCP产品。实际旧进程单次续跑在get_backend_status失败，未产生新的绘图或保存回执；当前3826实体Saved=false。完整独立未保存Native审计已开始，原writer/图纸保持，不把轻量生命周期核对当严格基线。修复版实机及CI仍待核实。


23:12 BUG240后续：b2abf2a精确提交完整五项CI47360281743通过。旧进程同所有者续跑在get_backend_status失败，0新增Native写入；保持原writer/未保存窗口。独立未保存严格审计r2通过：3826实体源账本ID完整对应，3825未替换实体字段未变，6条旧Handle按已确认回执退休，1个新TEXT的字面值/旋转/边界与源修正一致，206641ms，0写入/0Open-SaveAs-Close-Activate。Saved=false；这不是原MCP保存回执或新基线批准。首次私有辅助脚本因切片端点组装错误漏入验证段，读取后NameError，未形成严格证明；failure.json和旧脚本保留，修正r2先保存实际读取再校验，未拿旧失败冒充通过。

一次性operatorSave97脚本及具体方案已完成、编译并验证未授权时拒绝，尚未SaveAs。此前actual user operator-save74回执明确scope=operator-reviewed-save74-once-and-controlled-fork，不能作为本次新的人工SaveAs批准；已请求新的明确受控保存/恢复决定。方案绑定当前严格Native证明、原清单/账本摘要、当前代码及CI，独占新目录、不覆盖旧图、不重放、保存后严格前后一致才能关闭本轮专用writer/CAD并另建工作副本。199131476tokens、5399steps、78轮、原起点/256M/128轮/12月5日23:00:48均保留。实际审批未收到，不创建approved回执、不消费新grant、不关闭原CAD。原始35窗口/全局/最终DWG仍未验收，Issue20保持打开。

2026-12-05 / Issue20：实际用户批准save97方案后，原始3826实体重新严格Native核对→一次SaveAs→第二次完整Native逐字段相等、Saved=true，原文件/账本/清单/布局未变。5807受保护文件0差异；本轮专用writer与已保存CAD正常退出，0额外Save。新fork只派发一次，尚待完整映射和修复版真实模型续绘；35窗口/全局/最终DWG未通过。不新增产品/Python变更，已通过的b2abf2a测试与CI未重复标作本次实机。


## BUG241 — 可选几何查询失败中止有效主查询

来源Issue20、attempt97真实模型/AutoCAD原始大图回归。主范围几何组校验证书实际通过；程序另外尝试padding1/2/4/8的只读建议时，8px候选出现SOURCE_GEOMETRY_EXTERIOR_CHANGED（外部重裁端点约2e-13像素差异，严格摘要拒绝）。未列入可选候选拒绝类型的错误冒泡，令有效的主查询也失败，并误触整个修正片段的evidence/model-failed交接。该次0绘图写入、0unknown，随后正常保存了未改变的3826实体待验稿。不是MCP执行故障，也不是模型已经修好。

离线重现使用实际冻结索引；主框、padding1/2/4均通过，padding8被拒，旧advisory整体报错。诊断中的topology-presence开关明确是合成测试输入，不是实际源观测、CAD结果或验收。首个只测主框的诊断未重现该异常，已保留，沿调用链定位到可选建议循环后才确认根因。

修复只隔离可选扩框/子框的该类拒绝，保留rejected_queries证据，绝不推荐失败范围；不改裁片数学、epsilon、外部摘要或任何主框/源/端口/Native/权限/视觉门。直接查询不通过的框仍失败。新增完全合成近重复顶点fixture：有效主框不受失败8px建议污染，原图/报告/账本不变；真实DSH/Scheduler集成完成主框受控事务并保留原负例。另澄清工具与Skill能力：优先参数化primitive，线宽是已实现覆盖参数，不等于支持HATCH/SOLID或任意填充；任何点状覆盖仍须独立源、拓扑及实际渲染校验。没有针对该图案硬编码几何。

类型检查、37定向、1546全量0skip（71670ms）和smoke已通过；随后补齐能力表述与提示语，最终复验和CI另记。原始待验稿正在独立严格Saved/只读重开复核；修复版实机尚待加载，不以离线诊断或单元通过冒充真实绘图完成。

BUG241最终复验：pnpm typecheck通过；pnpm test 1546/1546、0skip、75899ms；pnpm smoke通过（仅组件，非真实模型/CAD）。证据 advisory-exterior-*-final.log。

BUG241精确提交CI：b70f76990909a3aba20696b2e80a36664a1a86ba，47499409627，5/5 success。真实保存检查点核对：attempt97/saved-checkpoint-proof-before98/report.json，3826实体严格Native与只读重开一致，0unknown，516656ms；该证明是保存/恢复基础，不是几何/语义验收通过。修复版attempt98新受控副本恢复已启动，真实修正与原始35窗口/全局/DWG尚待执行。

attempt98真实BUG240分支：OUTPUT_TRUNCATED后task.output_retry attempt1，原owner仅一次完整Native读回再进入真实Main，未重复恢复/派发写入。自动单回合预算续接同连接通过；随后真实模型自主draw_polyline及delete_entity确认，受影响批次视觉有效且pass（16:55:51，0defects）。不等于原始窗口或整图通过；完整35窗口、全局及最终DWG仍待验。

新增Skill能力说明来自source-geometry-primitives.ts现有实现：≤0.15源像素弦误差、整圆≥24点，不是新原生圆能力。待执行本轮类型/全量/smoke检查及真实加载哈希核对；图纸仍未整图通过。

圆弧能力说明最终复验：curve-capability-typecheck.log、curve-capability-full.log（1546/1546，0skip，71061ms）、curve-capability-smoke.log均通过。仅Skill/说明补齐，实际新资源读取及几何选择另行记录，不以离线通过替代真实验收。

MainAgent渐进推理试验：原始大图同一局部3次max-tokens/OUTPUT_TRUNCATED，公开usage outputTokens8192，无推理细分。使用现有渐进专用off设置，等待类型/全量/smoke、CI及同owner实测。没有改变输出token上限，普通对话仍low；旧失败保留。

渐进推理off试验本地复验：pnpm typecheck、1546/1546全量（0skip，70442ms）与smoke通过。profile/resource/文档变更，真实同owner试验尚待保存复验和精确提交CI。当前累计201120194tokens/5435步、78修正轮及全部起点/上限保留，不能以离线结果宣称截断修复或图纸通过。

BUG242：构建通过，编译后的restored-window-routing/source-geometry-harness/source-path-refinement-harness共101项通过、0skip，16306ms；隔离83a2e87旧函数的negative-control-r2在“Keep the exact still-valid complete-window evidence”断言处预期失败，固定版通过。初次直接.ts命令和首版probe导入错误日志仍保留，不计为有效产品负向证据。类型/1551全量/smoke及CI结果后续记录；此处均为合成组件/Harness，真实修复版尚未加载。

BUG242最终typecheck、125定向与1551全量0skip（68478ms）及smoke通过。首轮full1550/1551的bootstrap时点假设失败保留；改用两个pending区域验证真实下一frontier保护，原3/2查询断言未降低。Saved观察器遇Saved=false失败保留，不计为恢复通过；新严格只读对照单列。

BUG243：typecheck与104项定向（5397ms，0skip）通过，覆盖新7项合成成员负例及真实DSH包装器的review-beyond-hint-prefix：先查询、两次源读证明、Main自主选择、Native事务与局部/完整窗口检查，保留16条无关已确认提示实体。源/模型/Native在该集成中均为明确的确定性fixture，不是原图实机通过。原图静态索引反例0付费模型/0Native/0写入；全量、旧函数负对照与真实恢复另记。

BUG243最终本地复验：pnpm typecheck、1561/1561全量（0skip，63152ms）和pnpm smoke通过；108项定向已覆盖纯Native文字诊断回归。隔离4b519ba旧runIndexedRegions的同一DSH新用例按预期失败于缺少create:text，当前实现通过，0真实模型/CAD调用。首轮1558/1559失败已保留：空路径提示被新scope错误拒绝，现保留空scope的原生文字诊断，并加无锚点不得批准路径及未定位fallback不得扩展的负例。原图冻结索引复查：同一完整子对象4成员可查询，当前缺陷内46个本owner已确认成员与16条提示分离，原key/index/work均不变；这仍不代表源纯文字或视觉通过。原始日志query-membership-*、旧函数负对照及label-child-membership-fixed-static-audit均在私有runs。待精确提交CI和真实受控恢复，整图仍未通过。

真实attempt99已成功committed恢复（337828ms）：3826完整映射，472源/1587视觉正额度范围、203667941tokens/5490步/78轮及所有累计计数原样保留，只合法使用新Dec6时限。原35窗口全部pending；新局部视觉valid=true/fail4，Main/Vision实际加载286476c5…新资源，Main为off并自主调用定位、拟合和受控修正。定位失败是请求超出owner观察范围，不是OCR服务失效。首个拟合候选由独立实际源读者拒绝为阶梯线，0Native派发；旧拒绝保持。

据现有工具Schema和本次真实选择补充Skill：独立读者拒绝拟合候选后，Main仍可通过已存在的单path直接proposal提出源图可见的简单笔画，不必把整段混合公式塞进graphic-group；candidate_ref与path互斥，全部源/Native/权限/视觉/修正次数门保持。只是已实现能力说明，不新增执行入口或承诺修复通过；后续实际资源加载和选择单列。BUG243精确提交958d9d2五项CI已通过，Issue20#issuecomment-7440367326已更新，原任务仍未整图通过。

单路径能力说明最终复验：pnpm typecheck、1561/1561全量（0skip，88678ms）及pnpm smoke通过。只补齐已有direct path/candidate_ref互斥能力的说明，未改工具Schema、Native执行或验收实现；真实采用及最终图纸质量仍待证据。

BUG244：pnpm typecheck与118项定向（6310ms，0skip）通过。新DSH定位越界用例验证0本地OCR/0源读者/0CAD写入，具体query错误及合法默认范围重试提示；端口用例验证真实编译器全部漏接索引和精确绑定反馈，非法索引不得生成反馈，数值边缘仍拒绝、不吸附。全量/旧函数负对照/CI另记，真实旧958d9d2进程尚未消费新TS。

BUG244最终复验：typecheck、118定向、1570/1570全量（0skip，60554ms）、smoke通过；隔离13ecb98旧编译器/旧Harness的两项新增断言均预期失败，固定版通过，0真实模型/Native调用。旧错误/日志均保留。真实进程仍为958d9d2，不能宣称已热加载新TS。

2026-12-06 / Issue20 / BUG245：pnpm typecheck、121项定向（0skip）、1586/1586全量（0skip，最终100432.8381ms）和pnpm smoke通过。新增真实DSH协议/Schema/双图片装配夹具与Scheduler持久化/取消/修复后完整窗口回归；图像、模型、Native均为确定性夹具，不能当真实CAD或视觉正确性通过。隔离72aec68旧sourceWindowPairsAccepted的新测试预期失败于“删除高清义务仍被接受”，新验证器拒绝；原日志和负对照保留在私有runs。初次targeted2项Native摘要假设失败、首轮full1583/1586失败均保留：空间目录不是完整Native摘要、条件ID超过共享Schema64限制及旧视觉计数/调度语义已分别修正并复验。最终增加归档pending路径覆盖后再次全量/typecheck/smoke通过。Python产品未修改，未另跑本地Python套件。

原始大图当前仍为旧958d9d2代码实机，专用writer71400/CAD15852，已确认28次、0unknown，安全边界请求已消费并执行既有保存机制。真实模型已完成两组文字迁移和一处单路径修正，其affected-batch视觉pass不等于整图。新用户事实独立sidecar已记录，等待安全resume加载；BUG245实际加载、完整35窗口/全局/DWG仍待验，CI结果后续单列。

2026-12-06 / BUG245冷恢复补充：pnpm typecheck、57项定向、1589/1589全量（0skip，101989.5033ms）与pnpm smoke通过。隔离a4463a1旧prepareCheckpointResume，失败/取消/已有义务三个新增断言均预期失败；当前函数均通过，旧清单SHA不变，新ID映射不变，0真实模型/Native调用。实际负对照为retained-detail-fork-negative-controls.json及对应旧日志。a4463a1远程两组CI均成功；精确五job校验证据continuation-ci-a4463a1.json保留。新冷恢复补充尚待提交CI与真实加载。

2026-12-06 / BUG246：typecheck、78定向、1593/1593全量（0skip，84367.9827ms）、smoke通过。真实冻结状态（非真实模型/Native新调用）曾在172个跨容器历史报告上拒绝；按真实源窗口重分配后459义务、8owner、关键旧高清失败均保留。隔离407旧迁移的邻窗归档用例预期失败，当前通过；私有日志detail-owner-*与实际状态审计保留，初始导入/文件重名失败不删除。当前已保存3805实体的两份完整严格Native、原源ID/ACK替换和文件哈希核对通过，外部只读观察688218ms，0写入/0模型调用；不是整图视觉通过。新代码CI/实机加载另记。

2026-12-06 / BUG247：typecheck、100项定向、1608/1608全量（0skip，63125.3562ms）及smoke通过。真实DSH组件夹具验证两个条件共享一次受控图像仍逐项验收，模型/Native为fixture；旧dbcfafc函数同例4次capture回调，修复版3次（含原两概览），旧函数隔离负对照预期失败。未知成员/缺条件/uncertain/小图/假padding/原生frame漂移/递归/取消均拒绝。局部子裁片仅复核可见交集，所有原框仍须共同覆盖。冻结实际清单零API/Native静态规划175组、459/459义务，无真实视觉通过结论。

真实attempt99已正常处置：已保存3805实体严格前后/重开Native一致、源账本及ACK替换匹配、0unknown；writer71400正常dispose，CAD15852仅在全部文档Saved且路径完全对应时正常Quit，0额外Save，未触及其它实例。全部原证据封存。新grant100尚未签发或消费；原209602428tokens/5621步/82轮及全部上限/截止保留。代码CI与新实机另记。

### 2026-12-06 / Issue20 / BUG248–250

Windows Node24.9.0、pnpm11.28.5：pnpm typecheck通过；定向node --test含source-user-facts、source-label-confirmation、source-readonly-reviews、source-repair-inspection、source-window-pairs-runtime等89/89通过。pnpm test 1616/1616（0skip、62622.0869ms）；pnpm smoke通过（明确realModelEvaluated/cadEvaluated/fullAppProfileEvaluated=false）。最后仅测试断言反馈文字调整，typecheck再次通过。

私有runs/whole-sheet-20261127/source-facts-final-r2-{full,smoke}.log及source-facts-final-r3-typecheck.log保留。confirmed-context-negative-controls-r3.json记录隔离0e2旧三个函数均在新断言预期失败，0付费模型/Native调用；前两次负对照装配失败日志保留，不能当产品失败或有效负对照。真实冻结seed修复前后审计、实际100双图片装配证据保留。

真实模型+CAD的attempt100仍运行0e2，已在受控检查点暂停；只读两次严格Native3805实体一致、Saved=true、0unknown，未完成整图验收。新TS未热加载，需精确CI后正常Known-Saved恢复。没有运行Python产品测试的新声明；Python产品未改。

2026-12-06 / 5b6484c真实消费补充：精确五job CI成功（47559074130）。已运行真实DSH/模型/COM AutoCAD恢复与原大图局部修正：严格3805映射、原用量/463条件全保留；实际局部36×42 A/B问题含真实确认事实，有效fail后Main自主选工具，单轮预算自动交接、7个真实Native修改确认；初次批次V uncertain后自动近景V pass，前后Native一致，批次pass且待验ID清除。是原始大图的一处局部回归，不是简单图替代，也不是整图验收。BUG250尚无真实共享解决记录消费证明。

私有连续性首版检查早于初始manifest而失败、后写死459而得到463，两次均保留；第二版用封存原清单精确key集合及原459子集通过。实际连续性、确认事实/截图摘要、工具轨迹在attempt-101。新owner当前活跃，保存/整图完成尚未报告。所有旧unknown/屏障保留，0重放。

### 2026-12-06 / Issue20 / BUG251

Node24.9.0、pnpm11.28.5，最终pnpm typecheck通过；pnpm test 1633/1633、0skip、56521.2557ms；pnpm smoke通过（真实模型/CAD/app-profile均false）。12个最初helper案例加2个范围对抗案例；三项真实DSH+确定性模型/Native的Scheduler场景覆盖显式复核、漏调用补做、独立fail不清除；旧路径首次观察兼容性一并复验。早期90定向与修复兼容后83定向通过。初次全量1631/1629通过/2失败，不能忽略；修复首次索取当前观察的语义后最终全量通过。私有日志reassessment251-*保留，Python产品未改。

Main low候选配置曾通过1616/1616（0skip、56414.8736ms）、typecheck/smoke，真实请求/工具/Native回执有一失败及后续局部成功，不能只报成功。候选初版CRLF重复被字节保护在变更前拒绝；第二版正确。审计证据首选首个low agent而缺工具，也被断言拒绝，改为关联实际成功agent并同时记录先前max-tokens失败。仓库默认已恢复off，新最终默认配置复验与精确CI另记。没有把候选或新TS静态通过冒充整图实测通过。

BUG251最终默认配置复验：恢复仓库Main渐进off后，pnpm typecheck、1633/1633全量（0skip、58435.1212ms）及smoke再次通过。隔离4769040旧runIndexedRegions运行新增三项真实DSH确定性场景，三项均在额外复核次数0而预期1的断言失败；当前实现通过，0真实模型/Native调用。旧全量/测试装配失败保留。当前Saved=true的3792实体严格Native与已保存重开副本一致，3789旧实体字段完全未变，其余变化全部对应本轮已ACK的局部替换，源ID完整、0unknown；只读观察492031ms、0新Open/SaveAs/Close/Activate。仍不是整图验收，新TS实机消费待验。

### 2026-12-06 / Issue20 / BUG251真实消费

c66fb5e在原始大图attempt102实际运行，Main自主调用受控视觉入口，独立重审已完成；实际图片证据及原要求相同、Native前后摘要一致，结果有效fail并保留4项缺陷，0unknown、quality_accepted=false。私有证明actual-readonly-reassessment-proof.json包含报告/原报告/manifest摘要及预算快照，不把该负向真实消费写成整图通过。此次仅更新脱敏文档，未改产品代码；文档提交的本地检查与CI另记。

文档提交本地复验：pnpm typecheck、pnpm test 1633/1633（0skip、59045.3184ms）及pnpm smoke通过。smoke明确realModelEvaluated/cadEvaluated/fullAppProfileEvaluated均为false；真实消费只引用上述独立attempt102证据。精确提交CI后续核对。

### 2026-12-06 / Issue20 / BUG252

先保留旧实现红测：Python4项因缺少coverage_diagnostics失败；适配器16项中14个非法反馈断言预期失败、2项兼容性通过。新增坐标/顺序/边界/截断/计数测试及独立源像素fixture区分2px单路径支持与1px整体覆盖。实现后pnpm typecheck、16项适配器及21项Python几何支持定向通过。全量/格式/协议smoke/精确CI及新worker实际消费另记，未宣称整图通过。

最终本地检查：pnpm typecheck、pnpm test 1649/1649（0skip，59613.3909ms）、pnpm smoke通过；uv run --project cader-mcp ruff check cader-mcp、ruff format --check cader-mcp、pytest -q cader-mcp/tests（171通过）及cader-mcp smoke（offline-protocol三项）通过。离线重放实际冻结输入，新旧全部原报告字段完全相同，仍为拒绝；新增6个位置与独立数值诊断完全对应，原允许值不变。上述重放0新模型/0新CAD调用，精确提交CI和真实新worker消费另记。

7de59e2的精确五job CI成功。真实原图/模型/COM回归：Main收到新反馈后修改同组提案，源支持通过、两角色clear；17个Native操作确认、局部实际视觉pass且读回摘要相等。全字段独立观察3799实体与保存/重开副本完全一致（Saved=true、0unknown，501031ms），所有源ID对应。该实机是旧Node c66加新独立worker/动态Skill7de的兼容路径，新适配器严格校验另有16项组件与冻结实际报告解析证明，不能写成完整新Node app-profile已实测。初版私有证据审计误把SourceWindowPairBundle当原始Review，被断言拒绝；按实际parts/accepted校验后才记录通过，旧审计错误保留。整图仍未验收。

真实消费文档提交复验：pnpm typecheck、pnpm test 1649/1649（0skip、58779.3652ms）和pnpm smoke通过。此次只更新脱敏文档，Python产品与Skill未再变动，沿用7de59e2的171项Python/格式/协议证明；精确文档提交CI另核。


### 2026-12-06 / Issue20 / BUG253

新增裸代码/精确历史截图错误映射及任意后缀、服务商消息负例，验证公开提示区分unknown冻结与已证实恢复的待验状态。测试不模拟真实CAD通过，也不修改现有任务；真实截图unknown仍保留。定向、全量、smoke与精确提交CI待记录。无Python产品变更。


BUG253本地复验：pnpm typecheck通过；定向task-failures 16/16；pnpm test 1655/1655（0skip，107338.2749ms）；pnpm smoke通过（真实模型/CAD/full app profile均未由该smoke评估）。实际冻结清单离线重放证明旧映射UNKNOWN、新映射CAD_CAPTURE_FAILED_FROZEN，原清单哈希不变，0新模型/0新CAD调用。未改Python产品，不重复Python检查；精确提交CI后续核对，真实冻结owner未热加载，整图仍未通过。


实际恢复补充：attempt103单次MCP fork及新Native读回通过，3799实体完整双射，原文件不改写，新连接0unknown；原截图unknown仍在封存清单。verify-continuity103.mjs通过：原请求/源哈希/全部源ID与累计起点保留，221540678 tokens／5944步／89轮起跑，6000步／256M／128轮等不变，仅按用户批准延长时限。560条source与1711条visual正用量范围记录全部保留，499项旧细节待验义务完整继承；这些计数不代表视觉通过或已证实499个缺陷。所有旧pass退役，真实CLI重新加载/1A等源事实，实际继续进入correcting，尚未原35窗口/全局/DWG验收。

本轮文档与操作记录复验：pnpm typecheck、pnpm test1655/1655（0skip，60192.149ms）、pnpm smoke通过；smoke自身realModelEvaluated/cadEvaluated/fullAppProfileEvaluated均false，真实Native恢复由上述独立attempt103证据支撑。未修改Python产品或相邻MCP。另为本轮活动执行临时保持系统运行，20分钟或owner暂停/退出即释放；不改变持久电源计划，不能保证人工待机后的请求恢复。私有完整轨迹、原文件和失败记录均保留，提交只含脱敏结论。


2026-12-07 BUG254–256最终本地检查：pnpm typecheck、96项及79项分阶段定向、pnpm test1672/1672（0skip，62520.2605ms）、pnpm smoke通过。首轮全量1670/1671保留：上下文观察历史需分别记录真实crop及原target_crop，否则会漏掉待验义务；已修复并保持原5次DSH评审要求，显式核对全部旧高清条件。真实1672检查不含新付费模型或实机修复版消费；旧Owner6000步暂停，不热更新。原图3799只读Native核对独立通过，Saved=false；后续保存/模型验收另记。

2026-12-07 进度保存实测补充：私有受控维护脚本只执行一次SaveAs和一次只读Open；3799实体保存前后Native相同，重开副本严格Native相同，Saved=true、0新增unknown、0新模型调用。writer正常退出，专用CAD保留；原失败MCP保存及所有旧证据不改写。report.json、三份Native快照和逐步actions.jsonl位于attempt-103/operator-progress-save104/。该维护保存不等于Cader BUG254新入口实测或整图验收通过。待审批104驱动node --check通过，授权文件未创建、grant未签发、新模型未启动。精确48158df跨平台五项CI全部成功；步骤6000上限已到，8000申请未获答复，时间授权独立生效。

保存记录文档跟进本地检查：pnpm typecheck通过，pnpm test1672/1672（0skip，59880.7059ms）通过；git diff --check通过。仅变更脱敏开发文档，未改Harness/Python/MCP，未重复smoke或发起付费调用。日志为save104-doc-followup-{typecheck,test}.log；本次文档提交精确CI另行留存，不将此前48158df的CI冒认为新提交CI。

2026-12-07 attempt104真实联合续跑：实际6000→8000步骤授权已单独记录，其他额度与总起点不变；重新固定ae9b09a及精确五项CI（47677358757）。新鲜3799完整Native与保存快照一致，两个文档Saved=true，仅正常Quit专用旧实例、0额外Save、0unknown，原文件哈希未变。PID复用及ROT host消失的两次预检拒绝保留；通过已有MCP映像身份机制和只读定位原CAD完成核查，不修改相邻MCP。一次新grant成功恢复3799完整双射，503项细节待验义务、全部源ID、历史正用量范围及原始请求保留，连续性检查通过。首个连续性检查早于新quality.json落盘，失败不当作产品根因；恢复清单和实际事实CLI回执随后一致。

真实Vision已消费新上下文/原目标双范围绑定，Native前后相同、图片SHA核对一致，有效fail保留5项差异。真实Main随后多轮工具调用，首个候选被源图独立证明在CAD派发前拒绝；调整后的draw_polyline和delete_entity均ACK，自动批次视觉有效pass后继续绘制。局部轨迹及图像/回执在私有attempt-104/actual-main-local-replacement-visual-proof.json，不是完整35窗口／全局／DWG验收通过。没有重放旧unknown，没有沿用旧视觉通过；BUG254新Cader保存入口尚待本轮最终保存实测。

本次脱敏文档本地复验：pnpm typecheck通过，pnpm test1672/1672（0skip，66838.8086ms）通过。仅文档变更，未修改产品Harness/Python/MCP、未重复smoke；原1672代码与smoke检查见前述记录。实际续跑使用ae9b09a，不声称文档提交后热加载。精确文档提交CI单独留存。
# 2026-12-07 BUG257 补框目标检查（Issue20）

`pnpm typecheck`、`pnpm test`1684/1684（0skip，78618.4262ms）、`pnpm smoke`通过；Python ruff check、ruff format --check、pytest185/185（12.41s）和`uv run --project cader-mcp cader-mcp smoke`通过。新增原图不变、窄确认/宽上下文、伪造回执/范围/线宽/见证拒绝、当前ACK目标数量、DSH视觉漏项拒绝、全图同一期望目标及无关导线仍失败等检查。旧实现隔离负对照按原扫描拒绝完整框，新实现仅在用户明确意图和源锚点成立时允许。都是组件/DSH夹具及离线协议，未代替真实模型/CAD/整图验收；详见[当日日志](2026-12-07.md)。旧fixture及格式失败、无入口的Python模块空运行保留，不记通过。原图实机续跑与精确CI另记。


2026-12-07 / BUG258：定向46/46（含实际DSH模型夹具），pnpm typecheck、pnpm test1686/1686（0skip，75278.6677ms）、pnpm smoke通过。预检检查完整意图的缺框/开口路径、局部进展合法、普通任务不受影响、0源候选调用/0派发。实际模型106此前只给1闭框且错误连接其它断续线，旧入口正确拒绝但耗费读回；新增前置数量反馈的实机消费尚未发生。BUG257精确35b709c五项CI成功；新目标在真实106数值支持里eligible=true，图纸仍未接受。Python未修改，不重复计算前轮185项为新增结果。

2026-12-07 / BUG259：定向75/75，pnpm typecheck、pnpm test1688/1688（0skip，83274.5766ms）、pnpm smoke通过。新增真实DSH夹具的“视觉pass但程序目标pending仍进入Main”、同事实旧缓存缺条件失效、当前ACK与必要视觉条件双约束、无关区域不阻断。首轮TS7006失败保留，已修正类型。真实107是旧实现负例：Main0调用、原通用观察pass导致错误跳过，未有绘图变化、未整图通过；完整证据私有保留。修复后真实消费和精确CI另记。

2026-12-07 / BUG259旧状态路由：63项定向、pnpm typecheck、pnpm test1690/1690（0skip，74993.6768ms）、pnpm smoke通过。真实108确认事实已应用但规划flag已被旧版clear，新增一次性Frame路由迁移；测试确认不重置用量/原始事实/历史尝试，不重开无关nonliteral，不重放活动前缀。新迁移尚待精确CI及真实消费。

2026-12-07 / BUG260–261：初步72项定向通过；新增完整旧/1回归后全量首次1693/1694（旧隐藏契约断言），失败保留。最终pnpm typecheck、pnpm test1694/1694（0skip，69363.8686ms）、pnpm smoke通过。加载器→Scheduler→实际DSH夹具验证准确局部目标与Canonical evidence同一；图片额度0/1及原2额度测试都保持上限，不附加超额图片、不开放CAD权限。真实109是旧实现负证据：整窗fallback、unknown tool、0绘图变更/0unknown；新代码实机及精确CI待验。

2026-12-07 / attempt110技能方法指导复验：pnpm typecheck、pnpm test1694/1694（0skip，95190.6793ms）、pnpm smoke通过。未改产品TS/Python或权限，不新增镜像实现测试；这些离线检查不代表真实图纸通过。运行时Skill Registry在每次read重新读取已注册资源，后续以skill.loaded的精确SHA证明实际消费；旧JS进程未热更新。

2026-12-07 / BUG262：pnpm typecheck、pnpm test1703/1703（0skip，84156.0764ms）、pnpm smoke通过。9项新增验证覆盖多代多目标证据大小不乘增、所有不同记录保留、原输入不变、保守次数不减少、非法计数拒绝、实际几何编译器原组审计保留、去重后单路径派发前仍受原上限约束。原读取超限/格式保护测试保持通过。首轮错误TS直跑和第二轮88/89的测试预期错误均保留，不记为产品修复成功证据。Python代码未变；原图严格Native/恢复消费及精确CI后续另记。

2026-12-07 / BUG263–264：158项定向通过（含实际DSH 1161px图形路径+空OCR可选兜底、严格恢复后ordering-only状态、真实Scheduler优先未见窗口与未经审核跨身份负例）；pnpm typecheck、pnpm test1723/1723（0skip，60753.1888ms）、pnpm smoke通过。源变化/provider/资源负例仍立即交接，候选拒绝没有读取/写入批准，旧验收在新owner全部退役。Python产品未变。真实112、精确CI及整图验收后续另记；没有把夹具当真实CAD。

2026-12-08 / Issue20 同一所有者续跑记录：本日重跑 `pnpm typecheck`、`pnpm test`1723/1723（0skip，75652.9049ms）、`pnpm smoke`，全部通过。产品代码仍为a32563e；Python未变，未重跑Python。真实112只读超时后新鲜Native成功、原连接安全保存校验并续跑，unknown=0；一处新局部source/CAD复核有效pass，全部窗口/细节/全局/最终DWG仍待验。详见[当日日志](2026-12-08.md)，原始证据私有保留，不以离线测试替代整图验收。

2026-12-08 / BUG265：旧实现真实DSH多步夹具第二步正文标记重复（2而非1），有效负例保留；首轮空回复的夹具错误单独保留。修复后最终 `pnpm typecheck`、`pnpm test`1724/1724（0skip，62511.7566ms）、`pnpm smoke`通过。三步请求89938／107195／124452字符，技能正文1／1／1份，每步新任务状态/预算仍可见，下一run独立切换资源；角色/权限/图像等现有全量回归保持通过。夹具无付费provider/无CAD，Python未改；当前旧writer在安全保存，不宣称真实加载或整图通过。

2026-12-08 / 原图113及现有测量方法资源：完整只读3803 Native当前/保存副本匹配；一次新目录进度SaveAs及只读重开全字段一致、Saved=true，旧creator正常退役。113恢复完整双射与全部531细节条件、额度/实际用户事实连续性通过，全部35窗口和最终DWG仍待验。实机Main已在99f3680执行多轮，但候选因坐标/线宽偏离源测量在派发前拒绝；原测量的独立只读假设数值/灰度通过，无CAD、无付费模型、未纳入验收。仅补Skill方法说明后再跑 `pnpm typecheck`、`pnpm test`1724/1724（0skip，60981.367ms）、`pnpm smoke`通过；Python产品未变。详见当日日志，真实新资源加载与最终图纸结果后续记录。

2026-12-08 / BUG266：两个旧实现真实DSH/Scheduler负例保留（额外Native读取、源检查期间Native漂移仍先调用源角色）；修复后73项定向、`pnpm typecheck`、`pnpm test`1725/1725（0skip，60362.3876ms）、`pnpm smoke`通过。数值拒绝无新增完整Native观察；支持候选必须有新的Native前检，漂移/unknown/角色拒绝/视觉失败继续禁止写入或完成。Python未改，实际113尚未加载排序修复，不以夹具当真实CAD速度或验收。新Skill说明的实际Main/Vision加载摘要另已验证，7961e62精确双CI成功。

2026-12-08 / Issue20 / measured_line_hypotheses：最终pnpm typecheck通过；pnpm test1737/1737、0skip、61180.7659ms；pnpm smoke通过（DSH组件，非真实模型/CAD/full app profile）。新增实际DSH模型夹具从只读查询中选择并提交候选，以及literal、数值拒绝不写入；纯函数验证原分数值/独立端口变体/缺失宽度/歧义/非法轴/16上限/不完整声明。私有measured-lines-final-*保留；此前准备脚本错误与旧版负例未抹除。Python未改，未记旧检查为新执行。精确CI及实机消费另记。

2026-12-08 / Issue20 / 114实机续跑：c633622两组精确CI48025518961／48025512150成功（完整五项检查另行私有归档）。严格113当前/保存重开3795实体和确认增删核对通过，445531ms、Saved=true、0unknown；新114真实fork完整映射与全部额度/541待验细节/35窗口保留核对通过，新连接首个批次视觉pass。不是整图/全部窗口/最终DWG验收通过；新候选对象的实际Main消费待验。无产品或Python新增改动，不将前述1737项或旧Python结果冒记为此次再运行。

2026-12-08 / Issue20 / 闭框规划资源前置：pnpm typecheck、pnpm test1737/1737（0skip，60205.6639ms）、pnpm smoke通过，资源57924bytes<65536。未新增与实现镜像的测试、产品TS/Python未改；组件smoke不是CAD/真实模型通过。另将真实Main三次数值拒绝与完整123行Native账本（14大行）交叉核查，无候选区间额外Native派发；这证明BUG266实际消费，非延迟因果基准或绘图成功。新方法资源实机消费另记。

2026-12-08 / Issue20 / compact verification resource：最终pnpm typecheck通过、pnpm test1737/1737（0skip，60939.5283ms）、pnpm smoke通过；Python未改。首次1736/1737的旧正文标记失败保留，改为稳定资源标题，仍验证实际DSH三步各1份、最新task/budget、下一阶段隔离。相同夹具请求字符92163/109420/126677→53402/70659/87916（组件，不调用模型/CAD）。资源57924→16465bytes，旧版/新版/摘要均私有保留。实际Vision新摘要已加载，不能算真实Main规划、绘图或全图验收通过。

2026-12-08 / BUG267：最终pnpm typecheck、pnpm test1752/1752（0skip，62711.3204ms）、pnpm smoke通过；Python未改。15项新增检查覆盖实际DSH同agent第9步继续/保留旧反馈/原累计step与0CAD，最大一次续片，重复/Native写入/unknown/换目标/pending/资源/总限/review期间换目标/非法角色与调用，及真实Source Scheduler第9步才准予几何写入并走原全部门。初次类型和过严范围校验失败保留。新代码实机待加载，当前114的真实标注写入不是新续片机制的成功证据。
2026-12-08 / 115真实恢复与同owner源事实续接：f11371f两组精确CI48045379400／48045367233成功，最终1752/1752、typecheck及smoke记录不变。3791实体严格当前/保存只读重开与源ID双射通过，旧实体未修改字段保持，0unknown。恢复加载新JS后，在安全保存边界使用既有Core记录实际用户源确认；同一任务/连接/Native暖续跑的持久状态确认receipt已加载、对应疑问解除、原预算与起点保留。无新增产品代码或Python变更，不把该源事实/恢复检查或此前局部pass当整图验收；全部35窗口/全局/最终DWG未通过。BUG267真正续片实机消费待观察，详见当日日志。

2026-12-08 / BUG268：旧实现实际DSH三步能力描述4／8／12份负例保留；修复后2／2／2，请求字符46831／50164／53497，Skill单份且每步状态刷新。新增同一DSH内工具启用→撤销，核对实际Schema与唯一当前catalog的available/schema_ref同步。最终pnpm typecheck、pnpm test1753/1753（0skip，63487.8619ms）、pnpm smoke通过；Python产品未改。115安全保存后的3786实体当前/保存重开严格Native一致、3785基线字段未改、1新TEXT与源修订匹配、6项确认删除退役、源ID完整、Saved=true、0unknown；原图/屏障保留，未计为整图通过。

2026-12-08 / 116：dd9226f精确CI48088459527／48088444896成功。严格恢复回执和不可变连续性复核确认3786完整源ID双射、556细节条件、646正source／1847正visual历史及实际用户事实保留；初始250935045 tokens／6534步／98轮和所有数量上限不变，仅按实际用户答复延至12月9日23:00:48。全部35窗口/旧通过重新待验，7个标记仅调度。实际新Vision局部clear不是整图通过；Main多步效果与最终验收继续执行。

2026-12-09 / BUG269：真实116暖续跑零新模型请求而循环保存；私有审计确认committed的pending路径缺失native_checks。有效旧代码负例6项失败；首次fixture遗漏生产路由标记和TS18048错误分别保留。新刷新初版范围过宽，全量1761/1767，收紧到明确待验的只读续验分支后全量通过。最终帮助同步后的pnpm typecheck、pnpm test1767/1767（0skip，64373.8816ms）、pnpm smoke通过。14项新增检查覆盖缓存缺失/空/旧失败、变化/超时/source/owner/frozen/unknown/prefix、65目标全量边界，以及Native缓存在视觉失败前持久化；普通Agent入口及原完整Native/视觉约束保持。Python产品未改，真实加载和原图完整验收待续。

2026-12-09 / BUG270：有效旧版长路径负例在SOURCE_GEOMETRY_EXTERIOR_CAPACITY失败；fixture类型与停止前缀退役遗漏另行保留。4项新测试及pnpm typecheck通过；pnpm test1771/1771（0skip，68937.5094ms）、pnpm smoke通过（DSH组件，无付费模型/真实CAD/full app profile）。原图三个拒绝查询的纯函数对照范围外证书完整相等，无Native调用，不能替代真实Main/CAD修正。另117实机已完成原遗留批次定向原生、实际截图、真实视觉pass及后置全量读回，未重放；35窗口/细节/全局/最终DWG仍待验。Python/MCP产品未变，精确CI与BUG270实机加载后续另记。


2026-12-09 / Issue20 / BUG271–272：实际DSH组件测试（非付费模型、非真实CAD）分别证明Available最新快照唯一、旧状态撤销且真实工具反馈保留；请求前预算不足0provider/0工具派发、真实usage计一次、并发共享预留、失败释放及在途检查点拒绝。首次预算fixture预期undefined而实际0，修正断言；首次全量1780/1781暴露queued continuation同轮反馈回归，修复工具来源observation且保留原安全断言。32项定向通过。最终pnpm typecheck、pnpm test 1781/1781（0skip，62718.9327ms）、pnpm smoke均通过，日志current-state-budget-final-r2-*保存在私有原始运行目录。Python/MCP未修改，未另跑Python测试；smoke明确realModelEvaluated/cadEvaluated/fullAppProfileEvaluated=false。

真实118旧版安全停止后，严格检查当前及保存重开DWG：3777实体全Native一致、源ID完整，3776旧项未变，10旧片段退役和1新文字匹配受控修订，Saved=true、0unknown，耗时537000ms。观察0 Open/SaveAs/Close/Activate，旧backend保留；不是全图视觉通过。证据attempt-118/saved-checkpoint-proof-before119/report.json。最终用量256223548/6632步/102修正轮全部保留；未经新token授权不派发付费模型。新修复尚无真实API/CAD消费，精确CI和后续回归单独记录。


BUG271/272提交86437b2的精确双CI48262429628／48262420115均成功，各5项检查；私有continuation-ci-86437b2.json已归档。真实新版本消费仍未执行，原额度耗尽且未获追加授权。


2026-12-09 / BUG273：window-context-typecheck通过；首次手工node --test误用tests/unit源码入口，因.js模块路径解析失败（非产品运行故障），日志保留。改为dist/tests/unit后58/58定向通过。新增20项上下文负例后全量1801/1801（0skip，63961.5781ms）、typecheck、smoke通过。随后新增实际DSH确定性模型两例：2次真实组件capture callback／3次确定性模型响应，复核复用相同image_ref，pass与仍uncertain分别按原条件接受或拒绝，实际预留归零；30/30定向通过。以上不是付费API或真实AutoCAD验收，最终全量另记。


BUG273最终pnpm typecheck、pnpm test 1803/1803（0skip，66221.7243ms）、pnpm smoke通过，window-context-final-r2-*原日志保留。22项新增用例包含2项实际DSH确定性流；Python/MCP产品未变。真实新机制消费及精确CI另记。


BUG273提交3e5381b精确双CI48271225800／48271216696成功，每组5项跨平台检查。119严格保存核对3777实体全未变、Saved=true、0unknown，0额外Native变更，400797ms；真实新机制待120实际消费，不因CI或恢复启动宣称视觉/整图通过。


2026-12-09 / BUG274 / 独立工作树：旧版通用跨层契约负例3失败/4通过；新增outside4096与新proposal256各自边界、开闭路径、aggregate8192、真实geometry_fidelity和TS常量一致检查。uv run --no-sync --project cader-mcp pytest -q cader-mcp/tests/test_source_geometry_support.py：31通过；完整pytest：195通过（13.41s，无skip）；ruff check／ruff format --check最终通过（41文件）。使用子进程PYTHONPATH指向工作树，UV_PROJECT_ENVIRONMENT借用既有环境且--no-sync不改editable安装；实际module.__file__已核对为工作树，运行根辅助程序无diff。

pnpm install --offline因C盘store缺tarball失败，保留日志；按锁定依赖正常install --ignore-scripts成功（37.7s），pnpm typecheck与pnpm test1803/1803（0skip，103580.7595ms）通过，pnpm smoke组件通过。python -m cader_mcp.cli空输出不算有效smoke；uv run --no-sync --project cader-mcp cader-mcp smoke实际三项协议检查通过，上游Pydantic forward-reference警告保留。以上均为离线/确定性测试，不是付费模型或AutoCAD验收；运行中120未加载候选。完整原日志legacy-geometry-worktree-*在原始工作目录私有运行区。


2026-12-09 / BUG275–276 / 隔离工作树：pnpm typecheck通过；pnpm test 1822/1822（0skip，94392.3968ms）；pnpm smoke通过（DSH组件，realModelEvaluated/cadEvaluated/fullAppProfileEvaluated=false）。73项定向通过，新增19项，其中实际DSH确定性流复用2次截图、3次响应，缺新口径checklist先拒绝、有限格式修复后才接受，未伪装真实模型。早期typecheck发现误引用progressive变量，已删除无关通用分支；原日志保留。Python无新增修改，BUG274的195项及离线MCP三检查仍见前条；精确新提交CI及真实加载另记。

120旧owner已安全暂停，独立当前及保存重开检查：3777实体完整Native及源ID一致、全部旧基线字段保持、Saved=true、0unknown，449765ms，观察0 Open/SaveAs/Close/Activate。实际258345384 tokens／6696步／102轮保持；这是保存/Native证据，不是35窗口、细节、全局或DWG视觉验收。

帮助和中英文手册同步后的最终检查：pnpm typecheck、pnpm test1822/1822（0skip，74533.1838ms）、pnpm smoke全部通过；criteria-feedback-final-*完整日志保留。未调用付费模型或CAD。


## 精确CI、用户口径实录与系统重启续接

BUG274候选41cd818精确CI48276804381成功；BUG275/276提交a1f4c5c已正常快进合入并推送主开发分支。1822/1822、typecheck、DSH组件smoke通过；精确CI48284962304及主开发分支双workflow48285903158／48285893273均成功，每组5项检查完整归档。未修改独立AutoCAD-MCP。

更正前条事件投影：120最终Core的修正轮数为103，并非102；258345384 tokens／6696模型步不变。close预检首先拒绝投影与Core不一致，之后按最终Core核实并保留103轮，没有重置额度。严格保存证明仍为3777实体完整Native一致、源ID完整、Saved=true、0unknown。按既有授权仅正常退出120专用writer/CAD，0额外Save、0强杀。

121恢复成功，原3777实体映射连续、568细节条件与所有正scope计数保留，14个迁移标记仅调度，35窗口全部重新pending。实际用户工程验收答复通过用户CLI写入criterion回执，实际Core已应用该receipt_id；不是OCR/视觉通过。之后仅两次完整只读查询返回，无新模型请求或续画。系统LastBootUpTime为12月9日19:14:23，恢复原进程均不再存在；未将中断解释为CAD错误或未知绘图。

独立持久化审计确认：121唯一写操作fork_checkpoint已committed、之后只读请求均有结果，0unknown、0模型请求、无pending事务；121保存工作副本与120严格已验证保存基线字节hash完全相同。保留121文件、消费授权、账本和失败状态，不接管旧副本、不重放未知请求。122在既有受控恢复授权下，以新一次性grant从未变的120严格保存基线另建工作副本，继续同一逻辑任务/验收口径。所有原用量、103修正轮、272M／8000步／128轮及Dec9 23:00:48截止保持；当前尚在恢复读取，未宣称整图通过。

私有证据：attempt-121/interruption-audit-before122.json、continuity121.json、reviewed-visit-migration121.json、user-fidelity-confirmation-cli.json及continuation-plan122.json。首次恢复host在空CAD进程列表的PowerShell管道未写文件而派发前失败，显式写入空JSON数组后正常启动；未消费第二次grant或隐瞒失败。原始35窗口、保留细节、全局与最终DWG仍须真实模型/AutoCAD验收，Issue20与Milestone保持打开。


## 磁盘空间恢复与123受控续接

122已获得成功fork回执和完整restored-quality.json，但resume-quality.json只写81264640bytes、driver-failure.json为0bytes；当时D盘实际free=0。未获得丢失异常正文，明确区分磁盘/截断事实与无法重建的具体错误栈，未把空报告当成功。writer/CAD保持原owner等待；没有后续模型请求/续画。只读统计测试缓存约133MB、运行证据约54.9GB，未删除任何原图/账本/运行证据。磁盘证据先独立保存C盘。

用户随后要求继续，D盘实际恢复约19GB空间。原Dec9 23:00:48时限已过，未据“继续”擅自追加付费执行。用户实际答复仅延至Dec10 23:00:48，272M tokens／8000模型步／128修正轮和全部258345384 tokens／6696步／103轮保持；actual user receipt独立封存，task_duration_ms=1036799223，原起点不变。

恢复文件只从完整封存state加回原driver唯一origin_receipt字段生成，逐字节证明截断的81264640bytes全部是重建JSON的精确前缀。原截断文件与封存件不改写，新独立文件和hash证明保留，不制造操作/验收结果。

独立只读Native检查122当前3777实体完整严格字段/Handle与基线一致、源ID双射、Saved=true、0unknown。122文件hash与已在120独立重开严格验证的不可变DWG完全相同；保存证明明确采用“当前严格Native＋字节相同的既有独立重开证明链”，没有谎称本次重新Open或拍图，0 Open/SaveAs/Close/Activate。随后按既有授权仅正常退休122专用writer/CAD，0额外Save、0强杀，原图和所有失败/消费grant保留。

123以新一次性授权从该3777实体保存文件创建工作副本，保留原请求、35窗口、细节、全部计数/起点、用户源事实及工程验收口径，不复用旧视觉通过。启动前再次检查D盘free>10GB，当前恢复读取中，不宣称完整回执或新模型验收。运行产品为7422b6c（产品代码a1f4c5c＋记录文档），精确双CI48305571794／48305561976成功，五项检查归档；产品无新修改，无无意义重复全量测试。Issue20/Milestone仍未完成。私有证据partial-state-reconstruction-proof.json、saved-checkpoint-proof-before123/report.json、user-time-extension-to-20261210.json、continuation-plan123.json及全部旧文件。后续真实35窗口/细节/全局/DWG验收继续。

2026-12-10 / BUG277：Python增加缺失边界但覆盖仍合格、额外右边界半开像素、歧义匹配、20总数/16样本及合法候选空诊断5项，pytest200通过（9.30s），实际离线MCP三检查通过；首次ruff E501保留并已拆行。TS增加透传不授权/旧报告兼容与9种篡改，43项定向通过。新增TS校验前的typecheck/1822/组件smoke均通过，最终新增后的全量另记。不把该隔离候选标为真实AutoCAD消费；原123真实两项ACK及后验与新诊断分开。

BUG277最终：pnpm typecheck、pnpm test1832/1832（0skip，67149.2578ms）、pnpm smoke通过；Python200/200（9.30s）、ruff check及format --check（41文件）通过，离线MCP discovery/round-trip/error-propagation三检查通过，上游lifespan forward-reference警告保留。5项Python与10项TS新增；最终日志topology-feedback-final-*私有保存。候选未加载123，精确CI及真实消费后续另记。

123实际自主局部修正：source_tile3的真实draw_polyline/delete_entity各1项确认，后续自动截图/真实视觉、Native后检及task.batch_verified=pass；随后继续其它区域。此为真实Main选择与受控执行，非ROOT固定计划；批次通过不升级整图，原35窗口/568细节/全局/最终DWG仍待验。

## 2026-12-10：BUG277真实消费与预算暂停核对

产品df2d458：typecheck、1832项TS测试、DSH组件smoke、200项Python测试、Ruff及离线MCP三检查通过，详细命令与原失败见当日日志。精确CI48346262637／48348920065／48348902949均成功，每组5项；CI不代表真实图纸验收。

124实际Main收到两份新拓扑诊断拒绝反馈，另一次26点路径局部替换真实ACK并经自动视觉／Native批次后验通过；仍有全图待验条件。两项实际用户源事实经同一用户确认处理器代录，暖续跑载入后未重复提问，0新增绘图写入，原预算与连接保持。最终Core271630009 tokens／7031步／106轮，下一请求在provider调用前因剩余369991小于390416预留而暂停；非provider QUOTA。

只读当前Native与已保存独立重开副本核对：3777实体完整严格字段／源ID一致，文件哈希不变、0unknown、177953ms。当前Saved=false，不据此关闭或fork，不伪称本窗口保存成功。观察0 Open／SaveAs／Close／Activate；原要求Saved=true的失败记录保留。当前Core无verified窗口，历史通过不越过后续Native失效。保持原35窗口、细节、全局及最终DWG未通过状态。

实际失败候选的离线数值重跑证明新增诊断不改变旧拒绝；8个短路径补入候选及邻近外侧路径候选均仍失败，未将假设当修复或真实CAD。上述私有工具、完整日志与提案见2026-12-10.md；本轮仅更新记录，产品代码未再修改。

后续实际用户批准仅280M：原owner加载既有预算审核回执，原始起点／所有已用量及Dec10截止不变，0关闭／fork／重放。真实Main的源文字替换3个写操作全部ACK，自动真实视觉／Native批次后验pass；稳定Core读回3776源项、2区域verified、272100646 tokens／7062步／108轮、0unknown／无冻结／无pending写入。其余区域、保留细节及全局／最终保存DWG仍待验，当前artifact_file_verified=false，不复用修改前保存证明。产品无新代码变更，未重复离线套件；详见当日日志及私有真实工具轨迹。

同一暖续跑再完成一项路径替换及自动批次后验pass；一项无source批次绑定的直接删除在派发前拒绝，0未知写入，未解除保护。02:40至13:44系统新型待机由Kernel-Power日志确认；唤醒后模型阶段取消／超时，Scheduler保存并独立重开验证待验DWG。pass-2最终274932880 tokens／7198步／113轮、0unknown／无冻结／无pending写入、3776源项、文件校验通过。后续Native改变使历史区域通过失效，当前无verified窗口，不冒称4个历史阶段事件为当前通过。一项实际用户方向答复已写限定sidecar，原manifest不变；完整Native对照与同owner后续续验另记。

独立只读全量Native对照198312ms通过：3776实体与保存且独立重开副本一致、源ID完整、Saved=true／文件hash不变，0 Open／SaveAs／Close／Activate；3774旧基线实体字段全未变，新增18点路径及TEXT严格匹配完整修订，26点历史替代路径的已确认退休不隐去。加载新用户源事实的同owner暖续跑已请求，原274932880 tokens／7198步／113轮和全部上限不变，仍待原35窗口／细节／全局／最终DWG质量；未将保存／Native证明升级为视觉通过。私有原日志与当日日志保留。

2026-12-10 / BUG278 / 隔离树：最终pnpm typecheck、pnpm test1853/1853（0skip，78506.3025ms）、pnpm smoke通过；query-owner-final-r2-*日志保留。21项新增包含纯门控正负例及Scheduler确定性模型集成：当前窗口不能完整查询时，首个Main回合获得合法相邻窗口及同一裁片；行政交接不重复计轮，实际目标尝试仍计数。实际DSH旧流、前缀／unknown、作用域／源／端口／Native／视觉负例随全量通过。Python及独立MCP未变，不重复其组件命令；smoke明确realModelEvaluated/cadEvaluated/fullAppProfileEvaluated=false。

原始124封存case纯复放：旧当前窗口拒绝、合法相邻窗口15成员可查询；候选选择同一相邻归属，保留同一crop与claim，0CAD／0模型／quality=false。不是新版实机、成功绘图或全图验收。首次运行路径、历史类型、待调度轮标记错误均保留并修正；最终peer view完整包含条件及执行冻结保护后再次跑完整1853项。精确CI与原图实机后续另记。


2026-12-10 / #20 / 实际用户批准save125：人工脚本一次SaveAs，3776实体完整Native前后相同、Saved=true、原manifest和账本hash未变；不是原MCP回执或整图验收。专用writer/CAD正常退出、0追加Save，随后真实MCP一次性fork成功，完整3776映射和新身份回执通过。Node24 root pnpm typecheck再次通过；verify-continuity125.mjs及verify-reviewed-visit125.mjs全部断言通过：619动态细节、全部文字/图形/工程口径确认、736/2026个正scope和277749007tokens/7284步/114轮/原起点/280M/8000步/128轮/Dec10截止保留，35窗口全部pending且旧视觉pass不复用。产品82c4981已有1853项全量和组件smoke及三组精确CI，不将离线或恢复通过当原图真实质量通过。此前文档patch上下文失配未产生部分修改，纠正后更新。完整日志私存，原图真实模型续验进行中。


2026-12-10 / #20 / 125补充：实际QUOTA后官方只读账户状态证实不可用，Scheduler保存并独立重开待验DWG，封存pass0为278308044 tokens/7323步/115轮、0unknown、3776实体，无新增绘图。实际充值答复后只读接口恢复可用，核对全部终态、无pending、同owner/连接/Native、相同预算/截止及文件验证后暖续跑。随后vision TRANSPORT有界请求重试未恢复，pass1安全暂停，278880869 tokens/7346步/115轮、0unknown、无冻结/无pending，待验DWG仍已验证；只读接口200且可用后一次有界同owner续跑。未重置计数、未fork或重放。

125源角色分歧独立像素审计：Node24 audit125-source-role-pixels.mjs复现真实两份view_sha256；生产路径与先crop物化再单独nearest放大路径逐通道比较，均0差异。实际两幅目标ROI均含横线而首份报告为blank=true，当前前置拒绝保持，0CAD/0模型调用；BUG279记录为单例源观察误判，未伪称已修复。原35窗口、619细节、全局及DWG质量仍未完成。无产品代码变更，不重复既有1853测试；原错误导入及实际失败证据保留。


2026-12-10 / #20 / BUG279隔离候选最终：Node24 pnpm typecheck、pnpm test1879/1879（0skip，79635.3129ms）、pnpm smoke通过；source-role-recheck-r4-*日志私存。新增26项含真实DSH组件+确定性流两例，覆盖逐调用预算、初次证据保留、仍blank/文字/uncertain不通过、QUOTA/预算传播、源/范围/计数/次数伪造拒绝及旧证据兼容。中间1877全量、76定向、26新增均通过；首次回调类型和新树临时目录13项环境失败保留。Python与独立MCP未改，未重复其套件。smoke realModelEvaluated/cadEvaluated/fullAppProfileEvaluated均false。

原始125实际两份裁片及SHA纯复放：新候选从相同源ROI检测强对比像素，按确定性初读错误/新读清晰脚本调用3次并保留初读；实际旧两份view_sha全部一致，0provider/0CAD，not quality accepted。此为真实源像素+确定性读者，不是实际模型自我纠正或新版AutoCAD回归。当前真实125在279602116 tokens/7363步/115轮、0unknown/无pending处因下一请求预留超过剩余额度而保存暂停；不能把剩余397884当可忽略的预算门。


2026-12-10 / #20 / 126实机受控加载：实际284M及一次性保存恢复授权已记录，原用量/起点/其余上限/截止不变。125只读全量Native及独立重开一致（3776实体、0unknown、417156ms）；当前Saved=false证明不授权关闭。一次SaveAs后完整Native前后相同且Saved=true，原manifest/账本hash未变；正常退出专用进程后真实MCP新副本fork成功。root pnpm typecheck通过；5fda45f候选及开发分支精确CI48520183451／48520824740／48520810370各5项全绿。独立连续性/迁移断言通过：3776映射、624细节、747/2040正scope、全部源事实与279602116tokens/7363步/115轮保留，284M有效，35窗口仍全部pending。Source-role修复已加载126但效果与整图质量仍需真实证明；不把恢复通过当绘图通过。


2026-12-10 / Issue20 / BUG280隔离候选：Node24 pnpm typecheck通过；定向source-geometry-preserve／harness／revision共114/114；pnpm test1916/1916、0skip、81261.8425ms；pnpm smoke通过（组件fixture，realModelEvaluated/cadEvaluated/fullAppProfileEvaluated均false）。比1879基线新增37项，含实际DSH/Scheduler与确定性源/Native/模型的8个场景，非真实AutoCAD证据。首次fixture组成员与状态不一致失败保留，修正fixture后全部通过；检查保留项ID/历史、组合源证据、仅删除仍自动视觉并做原窗口、所有ACK前缀/篡改、预算容量、Native漂移、文字/源失败/unknown均未放行。Python/MCP未改，不重复其套件。日志为隔离树.cader/preserve-typecheck-r7.log、preserve-targeted-r7.log、preserve-full-test.log、preserve-smoke.log。

实际126新源事实通过原用户处理器记录并由Core加载，0CAD/0模型调用；同一owner安全checkpoint为282079022tokens/7433步/116轮、3776实体、0unknown/无pending，保存DWG已独立重开验证。随后同连接暖续跑，未重放、未继承视觉pass、未改变284M/8000/128/截止。局部保留候选尚未加载实际126，真实质量与精确CI另记。


2026-12-10 / #20 / BUG280：07c25c3精确CI48535431263、48537389646、48537397691共15任务成功。126实际安全暂停后，独立全量Native与只读重开DWG逐字段一致，3776实体、0unknown、448860ms；Saved=false故未直接关闭。实际用户单次save127授权后一次SaveAs及前后完整Native一致、Saved=true、旧manifest/ledger不变，0额外保存或强杀；退休专用进程、新MCP fork3776映射成功。root Node24 pnpm typecheck显式exit0；第一次复合命令末尾Get-Process已退休PID导致整体1，未冒充编译失败或忽略，单独检查状态后通过。

127实机新回执及任务连续性：verify-continuity127.mjs、verify-reviewed-visit127.mjs全部断言通过，627细节、755/2052正scope计数、全部实际源事实（包括最新限定图形笔画）及282172047tokens/7437步/116轮/原起点/284M/8000/128/Dec10截止保持；35窗口全部pending且旧pass退休。回归host在首个付费模型请求前等待这些独立断言，检查通过才开放；不是固定绘图计划或新AgentLoop。真实模型续验开始，实际preserve_ids修复效果和原图完整验收仍未通过。私有报告、原失败、claim和旧账本全部保留；原图与其它实例未触碰。


2026-12-10 / Issue20 / BUG281：隔离codex/grounded-window-handoff复用既有工作树/依赖，Node24 pnpm typecheck通过；定向66项、补充41项及实际Scheduler+DSH两例通过。最终pnpm test1937/1937、0skip、72935.9336ms；pnpm smoke通过（realModelEvaluated/cadEvaluated/fullAppProfileEvaluated均false）。比1916基线新增21项；实际DSH确定性流验证父图1/双源读2/真实绑定局部1共4步后返回，非真实模型视觉正确性或AutoCAD验收。Scheduler正例继续自主工具查询与原受控Patch，Native漂移负例在Main前拒绝且0写入。首轮隐式any失败保留，修正类型后通过；Python/MCP未改，不重复其套件。日志window-handoff-typecheck-r1..r4、targeted-r2/r3、scheduler-r4、full-test、smoke私存。

真实127事件grounded-handoff-delay-audit.json确认首次可行动失败在第4步，实际共28步，之后24步才交回，尚无新的几何写入。旧版仅安全检查点暂停、保存并独立重开待验DWG；候选未热更新，原图新行为消费/完整验收和精确CI另记。


2026-12-10 / #20 / BUG281：e516dfd候选与整合三组精确CI共15任务成功。replay-grounded-handoff127.mjs按原实际完整Native query的准确hash恢复原输入（不从bbox重建），使用原两份A/B/独立源双读精确证据，返回第4步handoff；parent scope与全部required targets不变，partial仍false，0provider/0CAD/0Core改写。此为真实已录证据纯重放，不是新的实时模型/CAD执行。

127完整只读Saved证明407860ms：3776字段/独立重开/源ID一致、原文件hash不变、0unknown，Saved=true。ROOT本地known-Saved继续不新增用户批准或SaveAs；仅专用正常退出后签发并消费新grant。首次读取已释放lease的准备失败在任何grant/CAD调用前停止，改用已封存ledger路径/hash后通过。128冷构建pnpm typecheck exit0、verify-continuity128／verify-reviewed-visit128通过：629细节、763/2061正scope及全部源确认、282491888tokens/7465步/116轮/原起点/284M/8000/128/原截止保留；模型前独立检查门开放，35窗口仍pending。真实新handoff/局部写入/最终整图验收另记，不能以1937测试或恢复成功替代。

2026-12-12 / #20 / BUG282。Node 24 下 `pnpm typecheck` 通过，检查点定向 52/52，`pnpm test` 1951/1951、0 跳过，`pnpm smoke` 组件检查通过。补 14 项含成功分支及文件、回执、权限、未结操作和快照反例。离线读取实际旧执行证据通过新审查校验，篡改文件散列被拒绝，未发放恢复授权。

真实 AutoCAD 只读核验约 235 秒。当前文档与独立复开的同字节只读副本 3,776 个实体全部逐字段一致，其中 3,774 个与旧基线逐字段一致，两处替换与账本和源目标一致。文件 SHA-256 前后不变，0 unknown、0 新 CAD 写入。私有报告保存在第128轮的 `native-readonly-dwg-recovery-proof/report.json`。未运行新工作副本或付费模型，整图验收仍待执行。

2026-12-12 / #20 / BUG283：隔离分支 `pnpm typecheck` 通过。Skill、阶段装配与几何交接定向 35/35，全量 `pnpm test` 1953/1953、0 跳过，`pnpm smoke` 组件夹具通过。对照使用第129轮真实记录的同组原始提案和源支持拒绝回执进行离线 DSH 重放，旧记录 4 次拒绝，新版 2 次交回，0 新模型服务调用、0 CAD 派发，未产生验收通过。真实第129轮使用此前固定运行时继续，候选在真实模型和 CAD 下的新增交接行为待下一次受控载入验证。

容量反馈复验：`pnpm typecheck`、保留路径与规划续跑定向 43/43、全量 1953/1953 及组件 smoke 均通过。断言 16 个拟新增路径与 1 个保留路径超过合计 16 的限制，并验证只有回执明确未派发时才可规划续跑。

2026-12-12 / #20 / 接手复核：本地从30abc80快进到远端4fdb0b0。pnpm typecheck通过；pnpm test 1953/1953通过（70304.827ms，0skip）；pnpm smoke通过（DSH组件，无真实模型/CAD/full app profile）。真实CAD只读观察器对当前与已有独立只读复开副本重新逐字段核对3779实体通过（186000ms，未知0，无Open/SaveAs/Close/Activate），源图/DWG/manifest/账本/保存脚本/进程身份校验通过。Git原代理失败，单命令直连核实远端成功；裸gh无认证失败，既有凭据辅助程序查询Issue20与远端10项CI全部success。一次读取JSON未指定UTF-8失败，明确UTF-8后成功。证据位于原私有运行目录takeover-20261212-*及attempt-129/native-readonly-takeover20261212-pass1/；新版真实模型/CAD联合验收仍待。

2026-12-12 / #20 / 实际用户批准后save130：审核脚本成功执行一次SaveAs，Saved=true，前后完整Native digest相同（3779实体），0replay，旧文件/manifest/账本哈希保持；旧writer与CAD正常退出已核实。证据operator-reviewed-save130/report.json；新受控副本正在真实MCP恢复，未将保存或组件测试标作整图验收。

2026-12-12 / #20 / 192候选支持：pnpm typecheck通过；pnpm test 1953通过/0失败/0跳过（54864.7464ms）；pnpm smoke通过，仅DSH组件。扩展配置与实际运行时边界、执行审批拒绝/同意审计测试，默认3和现有128额度不变。真实第130轮保存后独立只读复开3693实体严格一致（181953ms），91删除与5新增对应、3688基线实体未变，未知0，Saved=true；完整35窗口/细节/全局未通过。现有0°/90°源读冲突保留，实际裁片已检查，未新增人工确认。Python产品代码未改，不重复Python回归。CI与192额度实际批准待取得。

2026-12-12 / #20：e736adb远端10项CI全部success，原始receipt在continuation-ci-e736adb.json。用户拒绝192续跑并要求保持暂停；manifest/执行账本/保存DWG哈希再次核对不变，专用进程身份仍匹配，无新关闭/保存/恢复/模型调用；原128额度不变。整图验收未通过。

2026-12-13 / #20 / 实际256轮+616M授权：pnpm typecheck通过；pnpm test1953通过/0失败/0skip（58411.7877ms）；pnpm smoke通过（DSH组件，无新真实模型/CAD/full app profile结论）。配置/实际DSH构造/执行审批同界测试覆盖新256与拒绝257，默认3不变。原始细节清单复核648项，原保留计划键无缺失。私有日志correction256-{typecheck,test,smoke}.log；真实CAD只读重新核对进行中。

2026-12-13 / #20：96ddc20 CI10项全success。真实CAD只读再核对3693实体与独立复开一致（232906ms，Saved=true，未知0），关闭前完整Native再次通过，旧专用进程正常退出且0SaveAs。首次require_dead状态查询WinError5失败；原托管会话结束后原检查器与require_dead通过，未绕过MCP守卫，随后签发一次性grant131。原失败保留，根因不作断言；新恢复映射与模型验证待完成。

2026-12-13 / #20 / 第131实机轨迹调查：同组3个实际几何参数在group_ref精确匹配的当前状态下纯编译器重放，均为SOURCE_GEOMETRY_TARGET_OUTSIDE_SCOPE，非源支持拒绝；2个旧状态因perception不符未重建成功，原失败保留。0新模型/0CAD调用/0验收声明，证据attempt-131/preflight-replay-investigation.json。当前源支持两次拒绝分支仍待实机触发。

2026-12-13 / 第131暂停0：真实Native独立只读复开3693逐字段一致（228328ms，Saved=true，未知0），3688基线未变、5退役/5新目标及1已知临时实体对账通过；模型TRANSPORT旧失败保留。预算预留/源事务均清，已有616M/256授权内同连接续跑，保留295137730 tokens/7839步/132轮，0新fork/SaveAs/重放。

2026-12-13 / BUG283 / #20：全量真实轨迹核对两组源支持拒绝交接通过：各第2次明确源支持拒绝(dispatched=false)后主Agent无后续模型步或工具派发，均0Native派发。全部提案数4/3，源支持拒绝2/2，其它拒绝2/1；首次混计断言失败及修正保留，0新API/CAD复演。证明attempt-131/actual-two-source-rejection-handoff-proof.json。此前只查看近期事件遗漏旧记录的结论由此证据替代；整图验收仍未通过。


2026-12-13 / #20 / BUG284提示退役：原实现定向18项17pass/1fail复现；修复后24项定向正反边界纳入全量。pnpm typecheck通过；pnpm test1977/1977、0skip（65348.4544ms）；pnpm smoke通过，仅DSH组件，无新真实模型/CAD或完整app profile。负例覆盖未知/未完成/缺Native快照、异源/成员/路径/边界、过期/不完整读数、方向/文字冲突、摘要/目标错误及畸形边界。原第130轨迹离线提示重放证据私有保留；不将提示消失标为整图通过。当前第131仍固定96ddc20运行时，已在8000模型步上限暂停；Saved=false，完整只读当前与保存DWG复开3693实体一致、0未知，新一次保存尚未授权或执行。


2026-12-13 / #20 / d35a5b2远端10项CI全success，BUG284提示退役尚待新实机轨迹验证。实际批准后的唯一SaveAs已核对Saved=true及完整3693实体前后一致，原DWG/manifest/账本不变；不将此保存当作新DWG独立复开或完整验收。冷恢复模型步总限10000，其余616M/256与原始起点保持，301888831 tokens/8000步/135修正继续累计。原始回执及单次保存证据全部留在原私有运行目录。


2026-12-13 / #20 / 第132真实AutoCAD/MCP复开与连续性门通过：3693实体全部映射，663细节条件、全部源事实、原请求/起点/累计用量保留；35窗口全新待验。新writer44952/CAD58220实际d35a5b2，模型在门通过后放行。8000已有步继续计入10000上限，616M/256及其余限额和截止不变。真实恢复输入的新版问题渲染0条旧澄清且工作单逐字节不变，0新模型/CAD调用；不是35窗口视觉通过或完整app profile验证。


2026-12-13 / #20 / 第132真实模型+CAD首次标注迁移回归：真实自主提案后1条TEXT创建、31条旧路径删除全committed/native_acknowledged，事务前缀清空、3663当前源映射、0未知。新局部视觉实际报告VISUAL_REPORT_PASS，0中间Native派发；前后证明绑定不可变quality、账本及事件前缀。35窗口因Native变更重新待验，尚未最终保存独立复开，不作完整验收。没有新确定性模型或固定绘图序列。


第132轮第139修正回合：真实模型另完成第2区单条路径替换，1条折线创建、1个旧路径删除均原生确认，path_revision.complete=true，仍3663当前源实体，未知0。北京时间04:37:13新的局部视觉VISUAL_REPORT_PASS，证明及不可变quality留first-path-repair-complete-proof.json。聊天最初按稍后调度活跃区将归属写为第9区，实体成员核对显示第2区，已主动更正并存owner-correction证据；原路径修正与通过证据保持。整图和最终新DWG保存独立复开仍未通过，继续原累计额度。


第132轮第140修正回合又完成第9区不同路径的替换：第二条新折线及对应旧路径删除已原生确认，revision.complete=true；第2区第一条新路径仍在，不是同一路径重复替换。北京时间05:01:36新的局部视觉VISUAL_REPORT_PASS，待执行前缀清空、当前3663源实体、0未知。不可变quality与事件前缀证明second-path-replacement-complete-proof.json同时绑定实际实体归属及首路径仍有效；整窗/全局与最终保存复开仍待验。


第132轮第140回合后续，第9区两个源路径新增Native折线并完成批次视觉核验，均work item.status=verified，不是整窗通过。当前已确认创建1TEXT/4折线、删除33，完整回执集合从初始3693映射精确推导到3665当前源实体，0未对账或临时实体，未知0。不可变quality和累计回执集合核对存additional-two-polylines-complete-proof.json；最初辅助审计以字符串直接匹配混合数值/字符串ID失败，改为两侧统一字符串后精确集合仍相等，旧辅助脚本及失败保留。未放宽源/Native/视觉门，未调用额外模型或CAD。最终保存独立复开仍待验。


2026-12-13 / #20 / 第132外部QUOTA停止后实际MCP保存/独立复开通过；人工只读补核完整Native181188ms，Saved=true/3665实体逐字段一致/3660基线字段未变/33退役及5新目标精确对账/0未知。API官方GET余额HTTP200且is_available=false、余额非正，0额外付费模型/CAD探测；本地任务额度未用尽。8391步、320319709 tokens、141修正和原始起点全部保留，未继续付费重试。模型QUOTA先发生，保存由该失败触发；安全停点请求始终未消费，后另行封存以防下一次重复停点。

BUG284真实停止回复回归通过：旧方向提问消失，5项人工事实与60项旧拒绝前缀完全相同；实际新代码已通过冷加载、真实Native修正和CLI停止回复路径，0伪造人工确认/0额外模型/CAD调用。整图仍不通过，不能把该分支复验或保存一致性当作35窗口/细节/全局完成。


2026-12-13 / #20 / 充值后第133轮真实MCP保存稿复开及连续性门通过：3665映射/691细节/全部用户事实/全部正向source与visual scope用量保留，35窗口重新待验。原进程已不存在且未由本回合关闭；新受控副本0 operator SaveAs、0旧CAD写入重放，模型门通过后放行，原始起点与累计320319709 tokens/8391步/141修正保留。此为真实恢复验证，不是完整35窗或最终全图通过。


第133轮首次新路径修正实际完成：实体成员核对属于source_tile_10，真实模型1条折线创建/1条旧路径删除均原生确认，path_revision.complete=true，3665映射/0未知。北京时间15:02:17实际局部视觉VISUAL_REPORT_PASS，事务前缀清空，旧写入不重放。不可变quality及事件前缀证明first-path-repair-complete-proof.json；整窗、35窗口细节/全局及最终保存独立复开仍待验，继续第15区等独立范围。


第133轮第15区标注迁移：1个TEXT创建、9条旧碎片路径删除原生确认，label revision.complete/全部前缀清空；结合第10区先前单路径替换，当前3657实体映射与完整创建删除回执集合精确相等、0未知。北京时间15:13:47新的局部视觉报告VISUAL_REPORT_PASS，实体归属按成员核对为source_tile_15。不可变quality、回执及事件前缀证明first-label-complete-proof.json/first-label-local-visual-proof.json。35窗口因修改重新待验，未宣称整窗、全局或最终保存复开通过。


第133轮正常待验停点完成MCP保存和框架复开；独立完整Native只读补核317750ms通过，Saved=true，3657实体与保存稿逐字段一致，3655基线实体不变，10退役/2新目标精确匹配，0临时实体/0未知。保存SHA256 1226a6caa23b88760cee41f9233c448b0de64c8363721c5d479225be05cd0ceb，809703字节；报告native-readonly-before134-pass0/report.json。当前阻塞为第9区SOURCE_FULL_REGION_VISUAL_PENDING，其他窗口尚待完整验收，failure=null；按已有继续授权同连接resume0，保留322139609 tokens/8447步/141修正及原起点/全部额度/截止，不重放旧写入，不新fork/关闭/额外operator SaveAs。

2026-12-13 / #20 / 实际133同组二次源支持拒绝交接回归：运行私有audit-handoff133.py，只读核对完整真实事件前缀。4次提案包含2次明确源支持拒绝及各1次范围/零长度拒绝，后两类不计入二次阈值；交接后同Actor模型步骤/工具调用0，Native派发0，事件前缀SHA256 2f5f25102a974cae8cac496547aa9226da8c3900e385d180d1b13d250900022d。额外模型/CAD审计调用0，源码6538593真实运行，非fixture；不是35窗口验收通过。

第133轮只读audit-skill-edit133.py核查按需资源加载：活动目录中短暂准备的候选已撤回隔离，候选资源实际加载0次；全部记录仍为HEAD原资源哈希。保留完整事件前缀哈希和草案，不声称候选通过真实验证，无发布源变更。

第133轮只读audit-second-label133.py核对第二笔新标签迁移：1TEXT/23删除Native确认，当前索引归属第10区、全部待续前缀清空，累计回执集合精确匹配3635映射实体，0未知。两次辅助脚本失败及原版保留，修正区域成员刷新时机和ID数值/字符串比较后通过；没有修改图元、验收或运行状态。审计额外模型/CAD调用0；局部视觉、新保存完整Native复开及整图仍待验。

audit-second-label-visual133.py进一步只读核对通过：新TEXT当前verified，实际16:47:44 VISUAL_REPORT_PASS与当前实体/绑定scope及两项目标覆盖pass完全对应。事件前缀SHA256 13316ec88fddfc604d25ddca9be4529df86475ced730ece997fe009b3704265a，0额外模型/CAD调用。仅primitive-only，完整窗口/全局和新3635实体保存独立复开仍待验；候选Skill未发布，无新增源码或模型参数变更。

第133轮安全停点pass1：已有Scheduler正常MCP保存/框架复开通过；额外独立只读observe-checkpoint133-before134.py 133 --pause-pass=1完整核对597360ms通过，Saved=true、3635实体逐字段相等、3632基线不变、33退役/3新目标精确对应、0未知。新保存SHA256 7a0300f454bd3b082c55c9086555287b97a60d1613e9ce580666838e3439bea4，802497字节；报告native-readonly-before134-pass1/report.json，0新增Open/SaveAs/Close/Activate。旧3657保存稿哈希不变。随后只读证据/身份/预算门通过，同owner resume1；原324809623 tokens/8516步/143修正保留，0新增operator SaveAs/fork/关闭/重放，整图仍不通过。私有安全停点在CLI显示UNKNOWN的原记录保留，实际未知写入0。

2026-12-13 / #20 / 隔离只读圆观测候选：`uv run --project cader-mcp --extra vision --frozen pytest -q cader-mcp/tests/test_source_circle_observations.py`：11 passed，含交叠圆/交叉线、分数像素/灰度线宽、部分越界、缺弧/网格/空白、上限和实际worker只读集成。`pnpm typecheck`通过；Node24.9.0 `--test dist/tests/unit/source-geometry-circle-hypotheses.test.js`：21 passed，含协议拒绝、范围、零授权和无默认线宽。首次ruff E501（101列）后修正，`ruff check cader-mcp`与`ruff format --check cader-mcp`均通过（43 files）。原图私有像素探测12初检→4测量候选，0模型/CAD，仅组件证据；未冷加载新版本或宣称原35窗口通过。全量测试/smoke/CI结果后记。

候选完整验证：`pnpm typecheck`通过；`pnpm test`1998 passed/0 failed/0 skipped（203308ms）；`pnpm smoke` exit0且realModelEvaluated/cadEvaluated/fullAppProfileEvaluated=false。`uv run --project cader-mcp --frozen pytest -q cader-mcp/tests`211 passed（115.21s，Windows已安装vision依赖）；`uv run --project cader-mcp --extra vision --frozen ruff check cader-mcp`及`ruff format --check cader-mcp`均通过；`uv run --project cader-mcp --frozen cader-mcp smoke` exit0/ok=true/discovery+round_trip+error_propagation全true，保留pydantic-settings Field lifespan forward-reference环境警告。日志位于隔离worktree私有.cader/runs/circle-validation/。CI及真实模型/AutoCAD候选联合验证尚待执行，活动原版的真实新标签迁移不能归因于候选。

06a4cd4候选分支5项push CI全部success（新分支没有PR双触发，实际5项，不能写成10项）。最终模块原图私有探测重跑仍为4测量候选/0模型/CAD，仅组件。活动原版第三标签迁移的只读回执集合/当前源索引归属核对通过，10退役+1TEXT后3626实体、0未知；绑定scope的18:49:57局部VISUAL_REPORT_PASS与当前实体/可见可读覆盖pass一致。两个证明及原始quality保留，未做候选真实联调或整图验收。
# 2026-12-13 / #20 新版真实冷加载与原始大图续跑134

此前候选1998项Node/211项Python、typecheck/Ruff/两类smoke及15项同提交CI全部通过，范围仍按各组件标注。新增实际运行证据：用户绑定批准的正常关闭（SaveAs=0、force-kill=0），3626实体保存独立完整Native复开一致；134一次性MCP受控恢复，实体/源图/事实/700条细节条件及原累计用量连续性门通过，旧视觉全部退役。真实Main/Vision加载新版资源、真实只读几何组查询返回4圆候选；真实单路径创建/删除完整、19:44:03局部视觉通过。审计脚本只读文件，0额外模型/CAD调用。详见[实际证据和限制](2026-12-13-checkpoint133-pass2.md)。未声称圆组、35窗口/全局或新最终DWG验收通过。

后续实机补证：真实Main精确选择4圆测量，组合源覆盖仍缺183像素（允许17）而保持拒绝；同组2次SOURCE_GEOMETRY_SOURCE_SUPPORT_REQUIRED及1次端口引用错误，第二次明确源拒绝后立即交接，Actor后续模型/工具0。外部QUOTA后正常保存，独立完整Native只读核对211219ms通过：Saved=true、3626逐字段一致、0未知。官方账户is_available=false是外部阻塞，330888493 tokens/8693步/151修正与全部上限/原时钟保持；该实机行为验证与局部修订不等于35窗口或全局验收。

2026-12-13 / BUG285候选：新增排序组件回归，覆盖35窗口中3当前失败/32旧提示的实际结构、继续核验及同owner表示修订、不匹配绑定、历史不变。该fixture只验证排序，不是模拟模型或整图CAD验收。完整typecheck/test/smoke、CI和真实原轨迹/冷加载证据待核对；实施见2026-12-13-window-review-freshness.md。

BUG285本地检查完成：pnpm typecheck通过；新增8项回归通过，pnpm test 2006/2006、0skip（63915.9327ms），pnpm smoke退出0且3项真实评估标志均false。实际134 manifest只读重排证明32个仅旧提示窗口优先于3个当前访问窗口，0模型/0CAD、不改变任何通过状态。CI/实际冷加载未执行不得标为整图或实机修复通过。

BUG285实现e8fbeae同提交15项CI随后全success；135受控恢复已按实际用户批准启动，付费前连续性门及真实排序验证尚待核对。134新增两笔文字迁移分别删除9/8旧实体，首笔局部PASS、次笔局部视觉待验；正常保存后独立完整Native只读核对518344ms通过，3611实体逐字段一致、0未知。原6AM以外额度及累计计数保留；“截至06:00”是用户批准的新执行上限，不是整图完成承诺。
2026-12-13 / BUG286候选：pnpm typecheck通过；node --test dist/tests/unit/source-repair-reassessment.test.js 19/19，pnpm test全量2011/2011、0skip（163235.3059ms）。新增跨history三种判定共享且零第二次入口调用、失败保留及跨runtime隔离5项回归。smoke/CI/真实冷加载待核对；组件fixture不代替真实原图验收，底层capture单次复验守卫未修改。

BUG286补充：pnpm smoke退出0（realModelEvaluated/cadEvaluated/fullAppProfileEvaluated=false），727ff46同提交15项CI全success。原135独立完整Native复开609672ms通过，3611实体逐字段一致、Saved=true、0未知；用户绑定批准新受控136，当前初始连续性/真实模型回归尚待核对，不将组件缓存回归或文件保存当作整图通过。

2026-12-14 / #20 / 实际136初始连续性门通过；私有只读seal-window-progress136.py封存本连接9/10/15/8区依次产生的新报告与当前owner标记、实际后置Native约束。336637000 tokens/8873步/155修正、0未知，原图accepted=false。第8区仍未通过，但不再仅反复旧3窗；真实排序证据与全35窗验收明确区分。当前独立复验完成不等于BUG286同epoch跨owner路径已触发。实现及文档CI结果见[当日记录](2026-12-14.md)，本次无源码变化，不新增重复付费探针或测试。

136后续原图实机：1TEXT替换6旧路径、两笔各1创建/1删除的路径替换均有实体/scope绑定局部PASS，回执集合精确匹配3606实体；窗口访问推进至9个。Scheduler自然正常保存pause0后，独立完整Native只读复开核对220891ms通过，Saved=true、3606逐字段相同、3603基线不变/8退役/3新目标、0未知/临时实体/新增审计Open等调用。DWG 18894084dc58e3d284d9fd44c3c2e05a0a5991b756c7f9bf01f1980dc1a86027，796572字节，原保存稿保留。同owner恢复前确认实际Saved/身份/账本/事实/额度，339160747 tokens/8945步/159修正保持，不冷启动、不重放；完整35窗口/细节/全局仍未通过。实际命令、证据和范围见当日记录。

136 resume0实机继续：3笔新增单路径局部PASS使本轮累计5笔，随后第21区完整窗口verified（2图对+2保留细节），第25区4创建/4删除组级局部PASS后依规退役旧窗口通过。当前访问14窗，不能计作14窗通过。正常保存pause1后，observe-checkpoint136-before137.py 136 --pause-pass=1独立完整Native复开283563ms通过，Saved=true/3606精确相同/3596基线不变/15退役/10新目标/0未知；原saved-quality/账本/旧保存稿保留。同owner resume1保留344148968 tokens/9076步/162修正/原时钟和额度，完整35窗/全局仍未通过。实机Skill资源加载哈希、空待澄清源事实列表和私有安全停点的CLI UNKNOWN原记录均据实保留，后者不等于未知写入。详见当日记录；本次无源码变化。

136 resume1后：node seal-current-verified-windows136.mjs只读核查4/5/0/7区各2图对的当前完整窗口verified及当前Native/bundle摘要通过，4窗通过/21窗访问/全图未通过；这是实际运行记录的文件审计，不是新增模型意见。自然pause2后完整Native独立复开401250ms确认3606逐字段一致/0未知，然而当前Saved=false、CAD执行delta=0、没有新save回执。错误的“预期新增1次save”只读预检已保留并修正，不能伪造新保存。一次性SaveAs方案、脚本及原连接续跑守卫已准备，py_compile通过；无标志运行SaveAs候选实际在COM前拒绝。待实际用户批准，不宣称新SaveAs/关闭/冷启动或整体验收完成。详见当日记录，docs9c04777的10项CI全success。

后续用户“继续处理剩余窗口”按已展示方案上下文记录授权。实际执行operator-reviewed-save136-pass2.py --execute-reviewed-save：一次Native SaveAs确认，Saved=true、3606实体完整Native前后相等、原manifest/账本/原文件不变；新保存3b85a9333c18b33fbc6be312edee2fa41c7dd790d55c0b0ee6f659d4e4c9a475，797753字节。未宣称新文件独立复开，也不冒充MCP回执。resume-saved136-pass2.py守卫通过，原owner/4窗通过/21访问记录及346736533 tokens/9144步/164修正均保留，继续实机原图；0关闭/冷fork/重放，临时hold释放。py_compile及git diff --check通过，本次仅更新脱敏记录，无生产源码变化。

BUG287隔离候选：pnpm typecheck通过；5个聚焦测试文件共80项通过/0skip（12943.2312ms），新增7项上下文/绑定/失效回归。DSH fixture为确定性provider、无真实模型/CAD；全量pnpm test正在执行。原图136实际裁片/报告定位证据及旧失败保留，候选未进入活动运行、未作新实机验收。详见2026-12-14-retained-detail-context.md。

BUG287最终本地检查：pnpm typecheck通过；pnpm test 2018/2018、0skip（89282.9954ms）；pnpm smoke退出0，真实模型/真实CAD/完整app profile均未执行。已注册Skill资源的8项检查通过。真实136仍固定727ff46，候选未冷加载、整图未验收，CI结果另记。

BUG287 d0e90f3的5项同提交CI全success，workflow 49154315343，私有continuation-ci-d0e90f3.json封存；未作候选真实验收。实际原图136在03:39完成当前连接35窗口访问，12窗口当前verified，twelve-current-window-passes-proof.json核对当前源/文档/Native/bundle绑定，未知0；保留未通过细节/窗口及全部旧记录。349850774 tokens / 9259步 / 169修正，所有上限、原起点和06:00截止保持。

实际136补证：10次同组第二次明确源支持拒绝交回Scheduler/dispatched=false已封存actual-two-rejection-handoff-proof.json，使用真实模型工具轨迹，额外审计模型/CAD调用0。pass3完整Native独立复开297188ms通过，3606精确相同/未知0但当前Saved=false。用户按绑定方案137实际批准后，唯一新operator SaveAs前后Native一致/Saved=true；正常关闭旧专用writer/CAD无强杀或额外保存，原账本不改写。候选d5f9b74的5项CI成功，root pnpm build通过；137真实MCP controlled fork已消费唯一grant、付费前连续性gate尚未开启，不宣称新视觉/整图通过。详见当日记录。

137付费gate首次正确阻止验证脚本的数字子串替换错误，原脚本/失败保留；仅恢复原权威源坐标断言后，open-reviewed-continuity137.py及两份独立Node验证全通过，3606映射/749历史细节/939 source与2472 visual既有正用量scope/全部源事实/原累计用量和上限保持，35窗旧视觉全部退役。MCP fork对新的operator保存文件严格复开验证通过，未产生额外SaveAs或旧写入重放。d5f9b74全部15项CI全success。gate在04:18实际开启；候选新上下文真实模型结论和整图验收仍待执行，详见当日记录。

137实机：Main/Vision新Skill加载哈希核对通过；1笔路径原子替换及局部source-gap图案PASS已绑定封存，不宣称逐实体可见性或完整窗口通过。旧batch格式target_coverage审计拒绝保留。QUOTA后正常MCP保存，完整Native独立复开210687ms通过，Saved=true/3606精确相同/3605基线不变/1退役1新目标/0未知；规范检查点和不可变saved-quality更新，所有旧失败保留。官方只读余额由可用变不可用，原计划重试未派发；用户实际充值后只读确认可用并核对同owner Saved/身份/账本/事实/额度，resume0原任务，0额外SaveAs/关闭/fork/旧写入重放。352490833 tokens/9333步/171修正及原上限/06:00截止保持；docs11c2d08全部10项CI成功。完整35窗/全局仍未通过，组件通过不等同整图验收。

137 resume0后模型实际恢复成功；第8区2完整图对pass，大于128像素的首项保留细节fail，原始大范围不扩大，不能宣称已验证小片段上下文修复。当前澄清问题函数为空。用户实际批准仅截止至12:00后，host安全pause1沿用真实缓存save，Native执行delta0；完整Native独立复开234594ms通过，3606逐字段一致/0未知但Saved=false，原已保存文件及Native哈希保持。现有reviewPassBudget审查时间更新通过，同owner身份/文档/账本/事实复核后resume1，新实际manifest确认duration1342751223，原353594980 tokens/9368步/173修正及其它全部上限和正用量scope不变。无新SaveAs/关闭/fork/模型或CAD小探针，不以Saved=false证明关闭权限。docs75a805b的10项CI全success，后续只有脱敏记录/私有授权执行，详见当日记录。

137 resume1完成2笔新路径的逐实体覆盖/局部PASS，本轮累计3笔（另1笔为局部source-gap图案PASS），Native实体完整映射3606、未知0。自然pause2新增正常MCP保存后，observe-checkpoint137-before138.py 137 --pause-pass=2完整Native独立复开247109ms通过：Saved=true/3606精确一致/3603基线不变/3退役3新目标。私有AST准备失败与封存发生在只读观察开始之后的真实顺序保留，完成时manifest/ledger哈希及Native均复核；无CAD写入或重复保存。官方账户只读检查可用后同owner resume2，保留355012261 tokens/9395步/173修正/原起点/全部上限/12:00截止。文件核查55项旧revision恢复门均符合、typography恢复门阻塞0，不用猜测修改生产代码。docs5f1a1a1全部10项CI成功；35窗口/细节/全局/最终验收仍待完成，详见当日记录。

2026-12-14 / #20 / BUG288隔离候选：pnpm typecheck通过；pnpm test 2018/2018、0skip（73013.2122ms）；pnpm smoke退出0，为确定性DSH组件fixture，非真实模型/CAD。uv run --project cader-mcp ruff check cader-mcp通过，ruff format --check 43文件通过，pytest -q cader-mcp/tests 215通过（9.80s），cader-mcp smoke离线协议discovery/round_trip/error_propagation通过；既有Pydantic forward-reference warning保留。实际原输入经导出的checkSourceGeometry启动新隔离Python进程重放，严格解析通过，报告逐字段对比仅geometry_supported从true变false，0额外模型/CAD调用；不是原图验收。初次Ruff排序及非法exterior fixture失败保留。CI和同owner安全装配/真实模型继续尚待执行。详见2026-12-14-observation-only-authority.md。

BUG288 c5e82c3的首批5项同提交CI全部success，已封存。137 host在既有前缀清空后正常MCP保存，pause3先封存manifest/ledger/身份，再完整Native独立复开282985ms通过：Saved=true、3606实体逐字段一致、3602基线不变、4现存新路径、2已确认中间实体退役、未知0。六次替换不是六个独立目标；原文件审计错误要求中间实体仍存活，纠正假设并保留失败，无CAD或模型影响。

在同owner安全阶段fast-forward到候选，仅Python观测生产者变化；实际Node/Skill仍固定d5f9b74，编译adapter哈希不变。真实原失败输入经root实际辅助子进程再次重放，严格解析通过且报告仅geometry_supported改变，输入/原图不变。官方只读账户可用后同owner resume3；保留357835438 tokens、9462模型步、174修正、原起点及全部上限/12:00截止。0新增operator SaveAs/关闭/fork/旧写入重放；所有35窗口/细节/全局/最终验收仍未通过，后续真实模型调用该修复待验。

私有审计报告旧not_authority_for_close_or_fork字段曾按Saved取反，不能解释为用户授权；保留原报告并加独立授权范围说明，未来报告恒明确不授予关闭或fork。索引封存脚本exec变量重绑定导致后续元数据注释失败，规范检查点已成功更新且没有CAD影响；保留失败记录，用独立路径变量完成注释，未重复保存或对账。

137实机补证：Main自主调用装配后的只读源几何观测5次，实际tool.result均isError=false，与原输入bounds及输出哈希逐一绑定，所有geometry_supported=false。5次底层数值支持原本也为false，明确不冒充旧true分支的再次实机触发；旧真实失败输入的新隔离子进程重放另有证据。候选c5e82c3的全部15项同提交CI成功，docs eadfe48全部10项CI成功，旧首5项封存不覆盖。

路径容量反馈亦在真实Main流程触发：13 proposed + 8 preserved > 16，dispatched=false，实际数量返回；随后3次更小合法源查询均成功，不将时序关系当作质量通过。第17区新完整窗口观察发现局部缺陷并交回Scheduler，当前owner访问6窗，整图未通过。后续第15区完成1次Native文字替换、删除7个旧描边实体，已确认创建/删除及revision complete，映射3600实体/未知0；新的实体映射与视觉正在复核，第16区进入新观察。原3606实体严格已保存检查点保留，不能宣称新3600实体状态已经独立复开通过。详见私有actual-source-observation-helper-loading-proof.json、actual-capacity-diagnostic-and-smaller-source-queries-proof.json与first-source-label-replacement-proof.json。

137自然pause4新增正常MCP保存后，prepare-audit137.py 4先封存，再完整Native独立复开341422ms通过：Saved=true、3600实体逐字段一致、3595基线字段未改、4现存新路径和1新文字目标、2已确认中间实体退役，未知0。新文字内容/旋转/原生边界逐项匹配修正目标，删除7旧描边均有回执。规范已保存检查点更新并保留旧3606检查点，原文件哈希均保留；原生完整审计未调用Open/SaveAs/Close/Activate。

原749细节目标的key、原源、裁片及每条旧claim全部保留，另有20新目标共769；一旧目标仅新增第5条claim、旧4条仍保留。初始文件审计把可追加清单误当完全相同、把历史数字Native ID直接与字符串比较，失败与纠正原因保留；仅更正只读审计比较，不修改任务数据。官方只读账户可用后resume4，同owner/同文档/账本/原请求及所有实际用户源事实保持，保留359301507 tokens/9508步/175修正、原起点、全部上限和12:00截止。0新增operator SaveAs/关闭/fork/旧写入重放，完整35窗口与最终验收仍待完成。docs0b9bcce的10项同提交CI全部成功。

137第178修正的真实Main几何组已封存：第26区普通提案的source geometry support=true，实际7笔Native操作（4新增路径、3删除）全部确认，2个新增项为原组的保留外段。完成记录与实际模型调用ID、全部回执、源支持原报告及哈希绑定；只读观测false/普通提案true分别生效，未放宽任何门。

自然pause5正常MCP保存后，完整Native独立复开406594ms通过：Saved=true、3601实体逐字段一致、3592基线未改、9现存新目标（含原生文字）、2已确认中间实体退役、未知0；新几何及保留外段坐标/闭合/OCS/线宽等逐项匹配，原文字内容/旋转/边界仍匹配。规范检查点更新，原3600/3606及全部旧文件保留。原749细节目标每个旧key/源/裁片/claim全部保持，当前新增目标后共775；所有实际用户源事实保持。官方账户只读确认可用后resume5，保留360892569 tokens/9570步/178修正、原起点与全部上限/12:00截止，仍同owner，0新增operator SaveAs/关闭/fork/旧写入重放。当前owner已访问11窗不等同验收，完整35窗/细节/全局/最终验收仍未通过。

137实机第21区通过当前图的完整窗口与保留细节验收：2个完整图对PASS、1个共享细节图对PASS，均匹配实际模型提交记录与当前源/文档/Native括号，current-window21-context-pass-proof.json及不可变quality封存；当前1/35整窗通过、14窗当前owner访问（访问不等于通过），未知0，整图仍未验收。

BUG287小目标上下文分支首次取得明确实机证据：原62x67、32x38源像素目标及旧claim未变，共享观察实际扩展至190x195，原图与真实CAD均带该上下文；2份resolution绑定同一完整Native局部投影、实际观察裁片域的源事实摘要和真实review bundle。没有绘制第21区新几何、改写旧claim或自动投票；组件回归与本次真实模型/CAD验证分开保留。原第8区大目标未通过和整图待验继续保留，BUG287实机小目标分支已验证，其余原问题保持追踪。

首版只读审计误要求detail源事实摘要等于整个窗口摘要，实际两者按各自观察裁片域计算；旧失败脚本保留，改为匹配实际detail bundle的摘要，原生产代码及任务数据未改。源码40d7350的10项同提交CI成功。

137第180修正第二个几何组完成：真实Main支持报告true，实际6新增/5删除全部确认，包含明确保留的外段；新4个首次组目标中3个被后续已确认替换，均保留为中间历史，不误计为当前实体。原生修改触发整窗复核，第21区先前真实完整通过及上下文证据独立归档，不沿用为修改后通过。

自然pause6正常MCP保存，先封存manifest/账本/身份后完整Native独立复开453563ms通过：Saved=true、3602实体逐字段一致、3590基线字段未改、12现存新目标、5个已确认中间实体退役、未知0。新增几何与保留外段的完整字段匹配当前计划，文字内容/旋转/边界保持。规范检查点更新，所有旧DWG、失败、屏障与账本保留。原749细节每个key/原源/裁片/旧claim全部保持，新增后共779；全部实际用户源事实保持。官方只读账户可用后同owner resume6，保留362632859 tokens/9640步/180修正、原起点及全部上限/12:00截止，0新增operator SaveAs/关闭/fork/旧写入重放。当前owner访问15窗不等同通过，35窗/细节/全局/最终验收仍未完成。

第二组只读证据封存首次早于handler最终tool.result，原生修正记录和11笔回执虽已完整，但审核正确拒绝提前宣称完整工具结果；旧失败保留，等真实最终结果后仅重跑文件审计并封存，未重放CAD。记录61196e6的10项同提交CI全部成功。

137第181修正遇真实模型QUOTA，16窗当前owner已访问，整图未验收。正常保存路径复用已验证的pause6 artifact，没有新增Native操作或SaveAs。官方只读接口最初仍available=true且正余额，未仅凭QUOTA推断余额不足；准备的单次同任务恢复始终未派发。pause7先封存账本/manifest/身份，完整Native独立复开468562ms通过：3602逐字段一致、Native快照和已保存DWG哈希与pause6完全相同、未知0，但当前Saved=false，保留真实状态，不把缓存save当作当前Saved=true。原749细节及所有旧claim/用户事实保持，新增后780目标。

恢复前再次官方只读查询确认available=false且所有余额非正，余额守卫在claim及operator-resume文件写入之前拒绝，付费重试0。实际用户充值/恢复问题已提出，专用writer/AutoCAD及全部窗口保留，不新增operator SaveAs/关闭/fork，不重放旧写入。现用363074778 tokens/9656步/181修正、原起点和616M/10000步/256修正及今日12:00截止均保持；等待期间原时钟继续，不自动延长截止或上限。provider-unavailable-safe-held-pause7.json与完整Native证据封存，规范strict Saved=true检查点仍为pause6。记录15cb064的10项同提交CI全成功。

2026-12-14接续：用户实际回复“已充值，继续”，官方只读接口确认账户恢复可用；UTC05:37即北京时间13:37，已超过12:00实际授权截止，未发起付费模型。旧writer36972及私有ROT桥已不在，AutoCAD58492创建身份保持；manifest、执行账本及已保存DWG哈希均未变，没有resume7，退出原因未建立，不声称正常退出。原私有别名只读访问失败保留；标准GetActiveObject只读连接核对HWND PID仍为58492，7文档保留，完整Native重新对账执行中。不关闭窗口、不新SaveAs、不发MCP grant；准备绑定具体新方案请求单次保存/正常退出/受控恢复与新截止，原额度/用量/起点保留。

2026-12-14 / #20 / 138授权恢复验证：用户单独批准一次性保存/正常关闭/受控恢复，并明确将截止延至12月15日12:00。标准ROT只读核对591062ms、SaveAs前后完整Native一致、Saved=true、正常CAD退出及新MCP副本3602实体映射均实际通过。`audit-retained138-before-paid.mjs`核对780旧目标每个字段/1056旧claim、原图哈希、原请求、用户事实、所有verification scope用量及累计起点不变；导出义务后共781细节。`open-reviewed-continuity138.py`通过完整连续性和35待验窗口调度迁移检查，才开放真实模型，未沿用旧视觉通过。新实例模块实际导入哈希匹配独立MCP提交；0未知写入、0旧写入重放。

本机`pnpm typecheck`退出0；`pnpm test`2018/2018通过、0跳过、55704.3739ms。私有Python恢复守卫`py_compile`及生成Node脚本`--check`通过，实际缺flag的保存拒绝与授权后的单次执行分别有证据。未修改生产Python/Harness代码，不重复声称旧场景再次实机触发；源码068f3fc的10项CI既有成功。新恢复原图已进入实际Vision观察并正常产生2次model.usage，尚无新的完整整窗/整图通过，不能将真实调用或恢复检查当作最终DWG验收。

138 pause0实机检查：Main自主2笔路径替换、第一条逐实体局部PASS与真实提交绑定，0未知；正常MCP保存及独立只读完整Native复开219110ms通过，Saved=true、3602逐字段一致/3600基线未改/2新目标匹配。原781目标全部字段及1057旧claim保留，新义务后785目标；全部用户事实、原始起点、累计usage scope及额度保留。15:07新账户只读可用、进程创建身份/活动文档/完整快照/manifest/账本/额度守卫实际通过后，same-owner resume0；0新operator SaveAs/关闭/fork/重放。操作员原图裁片观察单列，未冒充用户事实或模型验收。pnpm版本11.28.5、Node v24.9.0已实查；延用当前无生产改动的2018本地测试和typecheck结果。7ba2a91全部10项CI通过，最初1项运行中未提前封存为成功。所有35窗/细节/全局/最终DWG验收仍待完成。

138实机追加：pause1/2/3完整Native独立复开分别250625ms/260547ms/462875ms通过，均3602逐字段一致/3599基线未改/3新目标匹配/0未知；pause1 Saved=true，pause2/3 Saved=false且缓存artifact/Native均未改变，无新增save回执。官方QUOTA/余额不可用、用户实际充值及恢复后的账户可用均实际记录；过期余额证据曾在claim前被拒绝，随后同工具编排内顺序新检查+全部守卫通过才resume2，无付费盲重试或新operator SaveAs/关闭/fork。

实际138同Main/同组两次明确源支持拒绝即Scheduler交接已逐调用绑定，事件rejections=2/dispatched=false、Main随后结束；0新审计模型/CAD调用，非离线模型重放。48087d6全部10项CI通过。方案139预算组件只读试算使用真实ExecutionBudget.restore及原任务封存计数，保留12575工具/2299 CAD/371708979 tokens/141执行轮，提案剩7425工具/6088模型步；没有激活新额度或调用模型/CAD。待实际用户批准保存/关闭/受控恢复及提案模型步/工具上限；其余额度、9912已用模型步/192修正及原起点不变。私有Save/正常关闭守卫py_compile通过，未执行，初稿修正保存后文档路径元数据且保留旧稿。无生产源码改变，沿用已通过的2018组件测试/typecheck，整图仍未通过。

139在实际用户批准后执行成功：一次SaveAs Saved=true/前后全Native一致/旧文件与账本不变，正常writer/CAD退出、无强杀；一份MCP受控副本完整Native映射通过。`audit-retained139-before-paid.mjs`核对804旧目标每字段/1090旧claim、全部原用户事实和每项usage scope/实际预留计数/原始起点不变，导出义务后805目标。`open-reviewed-continuity139.py`验证新模型步16000、工具20000、余7425工具由20000-12575实际已用值推导、原始9912模型步/192修正保持；零审核模型/CAD调用，才打开付费门。所有35窗重新待验，旧视觉不复用；18:24官方账户可用后真实模型继续，实际Node/Skill固定48087d6。生成Node脚本在签发MCP grant之前及写入后均执行--check，Python AST/py_compile通过。未修改生产源码，延用2018组件测试/typecheck及48087d6的10项CI；全部整图条件尚未通过。

139第193修正真实模型/真实CAD：1笔路径替换及1笔Native文字迁移，共2创建/6删除全部有Native成功回执；文字两份独立原图读取一致，完整删除5旧轮廓，当前3598实体/0未知。`seal-first-local-path139.py`、`seal-first-label139.py`、`seal-first-label-visual139.py`文件审核实际退出0，真实提交绑定的新路径可见性与新文字可见性/可读性局部PASS分别保留。第9区完整窗口复验仍有其它读数与字形缺陷，真实失败及Scheduler交接保留；不是整窗/全图/最终DWG通过。审核不新增模型/CAD调用，未改变生产代码或验收门，沿用本次2018组件测试/typecheck及既有CI。

139 pause0：第二笔文字迁移1创建/8删除全部确认，`seal-second-label139.py`文件核对退出0；`seal-paused139.py 0`先封存后，`strict-read-with-transient-hold.py observe-checkpoint139.py 139 --pause-pass=0`实际退出0，独立完整Native复开423985ms通过，Saved=true、3591一致/3588基线未改/3新目标完整字段匹配/0未知。原805目标每个字段/旧claim保持、新增后809条义务；规范检查点及旧文件哈希保留。官方可用性检查与`resume-audited139.py 0`同一次编排顺序执行，守卫实际通过、同owner恢复，372896612 tokens/9945步/194修正与原起点/全部上限/截止保持。只读审计和续跑的临时系统唤醒请求均有释放条件，不改变持久电源配置；私有新守卫py_compile通过，生产代码未变。Main实际加载恢复阶段的事件哈希已封存；22f268b全部10项同提交CI成功，未齐时旧封存失败保留。新第二文字的局部视觉及所有完整窗口/最终DWG验收仍待执行，不能将保存核对或历史局部PASS当作交付。


2026-12-14 / #20 / BUG289隔离候选：pnpm typecheck通过；pnpm test 2030/2030、0skip（305139.7372ms）；pnpm smoke退出0，为确定性DSH组件fixture，非真实模型/CAD/app profile。uv run --project cader-mcp --extra vision ruff check cader-mcp通过，ruff format --check 43文件通过，pytest -q cader-mcp/tests 217通过（65.09s），cader-mcp smoke离线协议三项通过，既有Pydantic warning保留。两项新独立像素回归在原代码均因缺少raster_voids而失败，旧日志保留；候选38项聚焦Python与12项Node协议测试通过。首轮Ruff E501已修正并保留失败；两份真实139原输入的新隔离Python重放和候选严格适配器解析通过，去掉新增诊断后其它每一字段及拒绝完全不变，无额外模型/CAD调用。CI/实际新模型采用未执行，活动运行48087d6未改，不把诊断、离线重放或本地测试当作整图通过。详见2026-12-14-raster-void-diagnostics.md。

补充封闭白区不能接触ROI外缘的协议拒绝后，再次pnpm typecheck通过，最终pnpm test 2031/2031、0skip（355677.2708ms，含13项新协议回归），pnpm smoke再次退出0；所有标记仍明确为确定性组件fixture。最终两份真实原输入重放和严格解析再次通过，原报告除新增诊断外全部字段及拒绝保持，0模型/CAD调用。Python只再修正注释，Ruff复核通过，前述217全量及协议smoke结果范围不变。


139 pause1实机保存/核对通过：4笔Native文字迁移及1笔路径替换的全部回执保持，单目标真实局部可读/可见PASS与完整窗口验收分开；完整Native独立复开443047ms退出0，Saved=true、3561一致、3556基线未改、5新目标字段匹配、0未知。原805旧细节全部字段/claim保留，新增后815条；3份旧DWG逐哈希保持。seal-paused139.py 1、独立observe-checkpoint139.py 139 --pause-pass=1、同编排新官方余额检查+resume-audited139.py 1均实际通过，保持374379695 tokens/9993步/197修正、原起点与全部上限/截止，无新operator SaveAs/关闭/fork/重放。

81c8ed7全部5项同提交CI成功，含Linux/Windows DSH/Python及source-vision组件；这不是新模型/AutoCAD采用候选诊断。实际原root可编辑Python包的导入位置及字节仍匹配原代码，隔离候选未影响运行中48087d6。39份封存JSON NTFS压缩前后逐文件SHA256/逻辑长度一致，存储报告与每文件回执保留，无删除/移动或DWG/活动账本变更；该存储维护不授予CAD或质量通过。

2026-12-14 / #20 / BUG290独立有限边界端口：旧代码四个方向的新增几何反例失败，真实角点1项通过；候选已构建入口的组/端口引用/新增测试36/36通过（1035.6037ms）。首次以Node strip-types直接调用既有TS测试，其.js fixture无法解析，ERR_MODULE_NOT_FOUND旧日志保留，改用仓库编译后测试入口验证。pnpm typecheck退出0，pnpm test2036/2036、0skip（77621.8106ms），pnpm smoke退出0，realModel/CAD/fullAppProfile均false。真实139冻结清单/原查询离线重放前复现内部非法端口，候选只移除1个框外伪端口，10真实端口及其余每字段/外部几何/证书完全一致，旧非法组仍拒绝，无额外模型/CAD调用。Python未新增变更，既有候选217 Python及协议smoke范围保持；CI/实际新模型采用待验。

139 safe-pause2/3封存及完整Native独立读取均通过（526000ms/351125ms），3561实体严格一致、3556原实体保持、5新目标精确匹配、未知0；两次窗口Saved=false未夸称true。23:02官方账户不可用后保持暂停，实际用户充值回复及新官方可用证明绑定pause3，原resume-audited139.py 3 --after-actual-recharge退出0，同owner/同累计用量继续。此前有正余额的一次有界重试仅准备且未消耗。25份退出旧owner历史JSON/账本压缩前后逐SHA256/大小/mtime一致，数据不删除、不改原图/DWG/当前账本。原失败、原805细节字段和旧claims保持，整图尚未通过。

2026-12-15 / #20 / 原图140实机装配：ee4e4de全部15项同提交CI成功；原工作区pnpm typecheck退出0。批准的一次SaveAs前后完整Native一致且Saved=true，旧文件/账本/清单不变；正常退出旧专用进程，未强杀。新的实际MCP受控fork连续两次完整Native读取、3561实体双射和源文件指纹校验通过。额外audit-retained140-before-paid、verify-continuity140、verify-reviewed-visit140均退出0：819目标字段/1110旧claims、已确认事实、全部scopes、原始起点与376687289 tokens/10045步/198修正保留，35窗重新pending；官方可用检查通过后再开放模型入口。预算纯组件恢复另核对执行轮143/工具12769/CAD2350和剩余5955步/7231工具，未扩额或清零。

真实Main/Vision新版Skill加载的发布字节一致；三份实际Main源支持拒绝包含raster_voids，首份后同一Main继续实际模型请求，全部拒绝保持且0CAD派发，不等于改善几何。真实Main在第12区实际执行1创建/1删除路径替换，完整单目标Native及实际CAD局部视觉PASS（00:17:24），不是窗口/全图/已保存通过；未知0。原BUG290故障框的同查询新模型复验未观察。没有新增付费短任务或缩小替代图，既有2036 Node/217 Python及smoke仍明确属于离线组件范围。完整35窗/细节/全局/最终保存独立复开仍未通过。

2026-12-15 / #20 / 140真实交接补充：同一Main、同一group_ref第二次明确源支持拒绝时立即交回Scheduler，8ms后Main完成，两次均未派发CAD，实际调用/拒绝/交接与事件前缀哈希封存；不计绘图通过。75份封存JSON透明NTFS压缩逐文件SHA256/逻辑长度一致，回收3650778091字节，不改当前quality/ledger/原图/DWG。文档记录及私有诊断索引维护后，pnpm typecheck退出0，pnpm test2036/2036、0fail/skip（432479.7407ms）；未改运行中生产代码，既有Python/DSH smoke范围保持。

140 safe-pause0实机核对：seal-paused140.py 0、独立observe-checkpoint140.py 140 --pause-pass=0均退出0；完整Native读取722797ms，Saved=true、3561当前/独立复开实体逐字段一致、3560基线保持、1新路径精确匹配、0未知。819原目标/1110旧claims保持，822当前细节记录；原预算/起点/全部上限与截止未改。新官方可用检查后resume-audited140.py 0退出0，后续真实模型调用继续。额外纯只读原输入诊断确认实际几何迁移限制的3次消耗均有共同谱系，不是仅框重叠误计；空端口列表索引0的参数错误与BUG290旧自产端口错误分开。原图与实际CAD裁片另核实闭框/斜叉几何缺陷，非字体建议项；未改源图、未新增用户事实或质量通过。仅追加文档后pnpm typecheck退出0、pnpm test2036/2036、0fail/skip（148126.7711ms）；生产代码仍ee4e4de，未新增Python/Harness变更。全35窗口/细节/全局/最终交付仍未通过。

2026-12-15 / #20 / BUG291：新fixture接线错误的原日志保留，校正后同一5项对照旧生产者4失败/1通过；候选与既有框/几何协议36/36通过（1009.6061ms）。pnpm typecheck通过，pnpm test2041/2041、0fail/skip（69037.677ms），pnpm smoke退出0，仍为确定性DSH组件fixture、无真实模型/CAD/full-app验收。真实140辅助进程的原输入及原保留回执纯生产者重放通过：旧输出与原非法frame_completion完全相同，新候选及部分范围预检精确拒绝4候选/3唯一/1多余重复，原输入/root生产代码保持，额外模型/CAD/源辅助进程调用0。Python未变且原严格重复防线保留；候选CI及新实机采用待验，整图未通过。

2026-12-15 / #20 / 受控恢复141：pnpm typecheck退出0，67fc355全部15项CI成功；旧140独立复开3,539实体一致，关闭前完整Native再读一致，正常退出、0新增SaveAs/强杀。新fork完整Native连续读取/3,539映射通过；三个额外连续性/完整字段验证器退出0，838细节/1,140声明/全部事实/用量/原起点及预留保留，35窗无旧视觉复用。新官方账户证明后放行；当前是新版真实流程继续，尚非整图通过。见[记录](2026-12-15-controlled-restore141.md)。

恢复141文档补记后的实际离线检查：正常宿主环境pnpm typecheck退出0，pnpm test2041/2041、0fail/skip（285268.1915ms）。首次沙箱调用因pnpm系统缓存rename EPERM而未启动typecheck，原日志保留；未当作产品测试失败或通过。生产代码、Python与Harness均未新增改动，当前真实运行仍固定67fc355。

2026-12-15 / #20 / BUG292–293候选最终本地检查：pnpm typecheck退出0；pnpm test2059/2059、0fail/skip（366218.6797ms）；pnpm smoke退出0，仍为真实DSH组件与确定性提供者/源/Native fixture，realModelEvaluated/cadEvaluated/fullAppProfileEvaluated均false。uv run --project cader-mcp ruff check cader-mcp、ruff format --check cader-mcp、pytest -q cader-mcp/tests（218通过，33.49s）和cader-mcp smoke均退出0。

原完整141清单纯预检重放证明旧代码误报冻结、新候选不误造未知；冻结、未知和外来Native身份仍阻止，原清单哈希不变。真实WMF纯离线GDI重放只产生negative_only FAIL证据、0模型/CAD调用。首次新fixture缺少正式墨迹绑定、缓存字段次序错误及现代读者多余字段，修正前的失败日志保留；verifier-only重复观察是真实组件路径问题，修复回归已通过。首次全量2059中两项新回归失败（恢复终态不一致与现代fixture多余字段）已明确修正，最终全量通过。首次Ruff格式检查失败已仅格式化候选文件并完整复跑通过；未抹除旧失败。候选文档同步曾遇自动审批通道断连、动作未执行；原范围重试通过，无绕过。CI及新实机冷加载另行核对，整图未通过。

2026-12-15 / #20 / 恢复142实机范围：c53a7f4累计15项同提交CI全部成功；关闭旧专用进程后根工作区pnpm typecheck退出0。受控新MCP fork、3539 Native双射/连续读回，以及840目标所有字段/1143声明/全部用户事实/scopes/预留/原始起点用量的额外审计均通过，官方余额接口200可用后才开闸。实际空白选择的WMF/GDI负面FAIL和完整恢复/清理已验证，0视觉模型请求，不是源模型或整图通过。首轮正常保存/只读hash及summary核对完成，额外全字段独立复开正在进行。准备阶段的换行元数据失败在grant前发生，纯机械修正经完整无副作用前缀预检通过，原计划/批准/失败保留；没有重试已派发动作。见[范围与限制](2026-12-15-controlled-restore142.md)。

142首轮保存后的完整Native额外核对已完成：observe-checkpoint142.py 142 --pause-pass=0退出0，耗时462922ms，Saved=true、3,539实体逐字段与现成独立复开稿一致，全部3,539基线实体不变、无新增几何实体、未知0。封存原清单/账本/840目标与1143声明后，新官方可用检查通过，resume-audited142.py 0退出0；同owner保留387,729,825 tokens/10,303步/204修正及原起点和全部上限/截止，不新增operator SaveAs、关闭、fork、旧写入重放或视觉通过复用。新源模型实际采用及整图验收仍待观察。

恢复142证据文档补记后的实际检查：pnpm typecheck退出0，pnpm test2059/2059、0fail/skip（261274.4491ms）。仅文档变化，执行代码与配置/Skill仍固定c53a7f4；不新增Python/Harness源改动，既有218 Python及两类smoke范围保持。旧失败不删除。

## 2026-12-15 / Issue #20 / BUG294

隔离worktree候选修复：Native单成员源确认保持原回执的有界匹配。旧实现的新回归保留3项失败；修复后聚焦186/186，typecheck通过；pnpm typecheck、pnpm test 2070/2070（0fail/skip，298083.0598ms）、pnpm smoke（DSH组件fixture，ok=true）均exit0。实际失败输入仅作纯函数重放，新旧源/索引/确认哈希不变，无额外模型/CAD调用。当前142独立只读复开3539实体逐字段相同、0未知，Saved=false；候选真实模型/CAD采用及同提交CI待执行。详见[实施记录](2026-12-15-native-confirmation-binding.md)，原始私有证据保留在.cader/runs/。

后续实际结果：80b5c7c同提交15项CI全部success；用户方案143批准后，一次operator SaveAs的Saved=true及完整Native前后一致、原文件/账本/清单不变、旧专用进程正常退出均有实机回执。根目录快进后pnpm typecheck退出0。143受控恢复完整Native双读/映射3539、付费前全字段连续性与旧视觉退役审查通过（841细节/1145声明、全部源事实/scope/预留计数及累计用量保留）。真实Cader持久化的单Native确认成员观察为正；首段局部显示仍FAIL、0额外模型/几何写入，未计视觉或整图通过。后续Main派发/ACK/新视觉与最终验收待执行。

143首段暂停的额外完整Native只读复开核对通过：3539实体逐字段相同、全部基线实体未变、0未知、Saved=true，435094ms；沿同一owner继续，无新增operator SaveAs/关闭/fork。开发文档本机复核typecheck及2070/2070 Node测试（0fail/skip，170313.7345ms）通过；先前沙箱pnpm缓存rename EPERM发生在检查启动前，原环境失败日志保留。运行代码相对已通过15项CI的80b5c7c保持不变。

## 2026-12-15 / Issue20 / BUG295

仅隔离worktree修改读图提示/Schema语义，报告revision 3强制新读；原编译纯文字、墨迹和执行/视觉门不改。原实现新增4项回归2pass/2fail；首次tsx启动错误另存，不算回归。候选首次聚焦274/275，发现旧v2恢复隔离要求随revision升版被遗漏；补回v2/v3共同检查后typecheck及276/276聚焦通过（0fail/skip，23385.0446ms）。全量、DSH smoke、CI和新实机另记；旧拒绝不改成通过。

BUG295候选完整检查实际通过：pnpm typecheck；pnpm test 2075/2075、0fail/skip（296424.6894ms）；pnpm smoke（DSH组件fixture，ok=true、非付费模型/真实CAD）。无Python或MCP线协议变更。新报告v3必须新读取，旧v2恢复隔离门也有负对照，旧证据/失败保留；同提交CI及真实新代码采用待执行。

2026-12-16后续实际结果：530f73c同提交15项CI全部success，根目录typecheck及2075/2075复核通过（0fail/skip，301857.4446ms）。144受控恢复/付费前全字段连续性与首段额外完整Native独立复开对账通过（3539实体逐字段相同、0未知、Saved=true，767047ms）。随后真实Main自主提案，两个新report3读者确认源区域；程序按实际用户回执处理不同方向读数。AutoCAD新建TEXT/删除旧标签各一笔串行ACK，新的实际局部CAD渲染可见性与可读性pass。仅此局部实机闭环成立，未声称父窗口/35窗/细节/全局/最终DWG通过，也未声称未自然触发的两次拒绝交接分支已覆盖。[记录](2026-12-16.md)。

144后续自然回归：同一真实Main、同一几何组第二次明确派发前源支持拒绝后，实际发出SOURCE_GEOMETRY_GROUP_SOURCE_REJECTIONS（rejections=2、dispatched=false），Scheduler交接并进入下一窗口；该拒绝修正段0 CAD派发，非离线重放。上述早期“本轮未触发”限定在01:40时点，后续分支证据及范围见[当日记录](2026-12-16.md)。当前版本路径容量超限实际分支尚未自然覆盖，整图仍待验。2655302文档提交的两组共10项CI检查全部success，运行代码未热更。

144检查点1：第二处文字行的两次真实源读取一致，一笔新建TEXT/14笔碎片删除均Native ACK，新实际局部渲染可见性及可读性pass。Cader普通保存、独立复开后，额外只读完整Native对账3526实体逐字段一致（Saved=true、未知0、549844ms）；3524基线实体不变、15个退役及两个新TEXT均与源修正/ACK谱系匹配。仅沿同owner续跑，无新operator SaveAs/关闭/fork；仍0/35新整窗口通过，全部交付门未完成。实际用量、完整连续性、私有索引修正范围及CLI显示限制见[当日记录](2026-12-16.md)。b50f2d9文档提交两组CI完成success；本段未改运行代码，沿用已记录的2075项本地测试、typecheck、DSH组件smoke及530f73c同提交15项CI证据。

## 2026-12-16 / BUG296 / Issue20

隔离候选新增边界接触诊断，实际命令：pnpm typecheck；pnpm test（2093/2093、0fail/skip、267863.8128ms）；pnpm smoke（DSH组件fixture，非真实模型/CAD/完整app profile）；uv run --project cader-mcp ruff check cader-mcp；uv run --project cader-mcp ruff format --check cader-mcp；uv run --project cader-mcp pytest -q cader-mcp/tests（225/225、37.80s）；通过cader_mcp.smoke.run_smoke执行离线协议smoke，三项ok=true。聚焦Node101/101（34698.8743ms），Python22/22（1.16s）。原实现同一新增用例实际Node16fail/1pass（22272.4655ms）、Python6fail/1pass，旧失败保留。实际原图三框（两真实Main、一operator检查）旧字段/拒绝完全不变，候选Node解析新增诊断；不计模型选框或整图验收。CI及新实机另记；当前530f73c未热改。[详细范围](2026-12-16-source-cut-diagnostics.md)。

### 2026-12-16 第 145 轮受控恢复（#20）

d719c6e 的 CI [49641278022](https://github.com/codesknight/Cader/actions/runs/49641278022) 五项成功。主工作区 pnpm typecheck 首次在沙箱内因 pnpm 缓存 EPERM 未启动编译，使用本机 Node 24.9.0 与 pnpm 11.28.5 重试退出 0。真实 AutoCAD 完成旧图独立复开比对、授权一次另存与前后快照核对、新副本映射和连续性核对。私有证据见 native-readonly-pause144-pass2-renewal/report.json、save-report.json、reviewed-normal-close145/receipt.json、restore-result.json、retained145-before-paid-proof.json 和 reviewed-visit-migration145.json。旧视觉通过均已撤销。整图未通过。

### 2026-12-17 第 146 轮恢复核验（#20）

真实 AutoCAD 只读核对、单次 SaveAs、保存前后完整快照比对、退出前复核、受控副本恢复及付费前核验均通过。恢复准备脚本首次生成方案时变量重名，在生成审核文件阶段失败，修正后验证既有文件哈希再生成方案，无重复保存或恢复。旧图完整快照和新映射覆盖 3,526 个实体，原 853 条细节均保留。私有记录见 interruption145-review、save-report.json、reviewed-normal-close146/receipt.json、continuity146.json、retained146-before-paid-proof.json、background146-*.jsonl。没有修改运行时代码。整图验收未完成。

### 2026-12-17 第 146 轮检查点 0（#20）

真实轨迹中 12 次工具拒绝包含 cut_ink_diagnostic。私有 actual146-cut296-linked-evidence.json 核对两组完整链路，原组分别含 15 和 37 个对象。重选前后 IDs 相同、范围变化，后续提交参数与新预检一致，提交生成的源对象、局部视觉检查的实体和完整 Native 复核的新对象三方一致。另有 4 次同组两次源支持拒绝后交回 Scheduler。seal-paused146.py 0、observe-checkpoint146.py 146 --pause-pass=0、官方余额检查及 resume-audited146.py 0 均成功。完整报告在 native-readonly-pause146-pass0/report.json。此轮仅更新开发记录，未改运行时代码。

2026-12-18 #20 第 146 轮检查点 1、2 在真实 AutoCAD 和独立只读副本完成 3,415 个实体逐字段复核。两次完整快照和保存稿哈希分别相同。官方接口确认可用，同连接恢复通过。[详细记录](2026-12-18.md)

2026-12-18 #20 BUG297。pnpm typecheck、pnpm test（2,101 项）、pnpm smoke（离线 DSH 组件）及 node --test dist/tests/unit/restored-window-routing.test.js（42 项）通过。新增 8 项覆盖当前快照、旧快照、局部读、复读漂移、写入、换图、冻结与修正观察漂移。首次夹具遗漏错误回调且对冻结分支错误预期抛出，补齐并核对其提前返回且未通过。私有日志 readopt-{test,focus,smoke}.log。实机轨迹离线对照不授予视觉通过。[详细记录](2026-12-18.md)

2026-12-18 #20 BUG298。pnpm typecheck、pnpm smoke、node --test dist/tests/unit/restored-window-routing.test.js 通过（46 项）。新增有效同图窗口、过期摘要、Native 漂移及新增提交四个用例。私有 readopt-probe.mjs 重放真实报告，当前摘要拒绝旧结论。完整 pnpm test 日志 peer-test.log，远端 CI 按提交另查。[记录](2026-12-18.md)

## 2026-12-22 / #24 · 离线图纸 P0

- Windows，Node 24.9.0，pnpm 11.28.5，Python 3.11.15，uv 0.11.15。默认 Node 22 及沙箱工具缓存不可用，改用项目指定版本及可写本地 uv 缓存。
- `uv run --project cader-mcp ruff check cader-mcp` 通过，`uv run --project cader-mcp ruff format --check cader-mcp` 46 个文件通过。`uv run --project cader-mcp pytest -q cader-mcp/tests/test_corpus_audit.py` 8 项通过，`uv run --project cader-mcp pytest -q cader-mcp/tests` 233 项通过。
- `pnpm typecheck` 通过。`pnpm test` 沙箱首次 2,022 通过、83 失败，含附件硬链接 EPERM。未改代码用同版本在沙箱外复跑 2,105 通过、0 失败、0 跳过。日志在 `.cader/runs/corpus-p0-20261222/`。
- `uv run --project cader-mcp python -m cader_mcp.corpus_audit $datasetRoot` 真实离线数据 exit 0。与先行 inventory 对照 sources.jsonl 文件摘要一致。私有清单在 `.cader/runs/corpus-p0-20261222T073446304712Z/`。独立回读检查见[汇总](2026-12-22.md)。无 Harness 或协议变更，未在本地跑 smoke、模型、真实 AutoCAD 或完整 DSH app profile。CI 状态跟踪于 [#24](https://github.com/codesknight/Cader/issues/24)。

## 2026-12-22 / [#25](https://github.com/codesknight/Cader/issues/25) · P1

- Windows，Node 24.9.0 与 pnpm 11.28.5。沙箱外 `pnpm typecheck` 通过，`pnpm test` 2,105 通过，0 失败或跳过。
- Python 3.11.15、uv 0.11.15。独立 corpus 环境 `uv run --project cader-mcp ruff check cader-mcp` 通过，`uv run --project cader-mcp ruff format --check cader-mcp` 49 个文件通过。默认项目环境 `uv run --project cader-mcp pytest -q cader-mcp/tests` 初次受 hatchling 网络超时阻塞，主机复跑 233 通过、1 个可选模块跳过。`uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_corpus_benchmark.py` 5 通过。单独 corpus 环境全套 pytest 为 68 通过、29 跳过，未安装完整 vision 组。
- 真实数据按[构建流程](2026-12-22-corpus-benchmark.md)分段调用 fingerprints、select、verify、catalog。原始记录在 `.cader/runs/corpus-p1-20261222/`，候选目录 candidates.html，基准 benchmark/index.html。50 张跨组，回读输入与参考，250 条管理员链接。参考投影回放命中所有参考项，无额外预测；空预测以 `uv run --project cader-mcp --locked --group corpus python -m cader_mcp.corpus_score $benchmark $predictions` 复验，50 张缺失且三个命中数为 0。仅验证评分器，未测试真实绘制。未修改 Harness、MCP 协议或应用 CLI。

## 2026-12-22 / [#26](https://github.com/codesknight/Cader/issues/26) · P2

- Node 24.9.0、pnpm 11.28.5、Python 3.11.15、uv 0.11.15。执行 pnpm typecheck 和 pnpm test，2,105 通过，0 失败/跳过。uv run --project cader-mcp ruff check cader-mcp 通过，uv run --project cader-mcp ruff format --check cader-mcp 共 54 文件通过。uv run --project cader-mcp pytest -q cader-mcp/tests 为 233 通过、2 个可选模块跳过。补充 OCR 索引测试后使用 --no-sync 复跑以上 Python 检查结果相同。
- `uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_corpus_benchmark.py cader-mcp/tests/test_corpus_dataset.py` 先 12 通过，补充测试后 13 通过。覆盖保留族、嵌套变换、镜像、分层边界、复合破坏、文件改动、原文与渲染字串。
- 私有记录在 .cader/runs/corpus-p2-20261222/。真实本地数据分段执行 prepare、build、library、corpus_dataset --review、verify_exports 和 catalog。重算保留组与清单一致，143 份 DXF 由 ezdxf 独立读回，2,972 组四层文件逐像素核对，两个目录页本地文件引用分别 439 和 14,862 条，均存在。未调用模型、真实 CAD 或完整 DSH；无 Harness 和协议变化。[详见 P2](2026-12-22-corpus-p2.md)。

## 2026-12-22 / [#27](https://github.com/codesknight/Cader/issues/27) · P3

- Node 24.9.0、pnpm 11.28.5。pnpm typecheck 通过，pnpm test 为 2,108 通过，pnpm smoke 的 DSH 组件检查通过。使用确定性模型与模拟 Native 测试从实际 DSH 查询消息选择形状，未运行完整应用、真实大模型或 AutoCAD。
- Python 3.11.15、uv 0.11.15。uv run --project cader-mcp ruff check cader-mcp 及 uv run --project cader-mcp ruff format --check cader-mcp 通过，58 个文件。uv run --project cader-mcp pytest -q cader-mcp/tests 为 239 通过、2 个 corpus 模块跳过。uv run --project cader-mcp cader-mcp smoke 通过三项协议检查，仍有第三方 lifespan 注解警告。另用 .cader/corpus-env/Scripts/python.exe -m pytest -q cader-mcp/tests/test_corpus_benchmark.py cader-mcp/tests/test_corpus_dataset.py，14 通过。
- compile_drawing_priors 重跑校验相同，prior_benchmark predict / evaluate 实测本地 RapidOCR。取 50 张共 100 个局部窗口，复用相同摘要的 OCR 结果，按实际运行时阈值复算几何。私有证据 .cader/runs/p3-20261222/report.json 及 replay/。详细[命令及局限](2026-12-22-p3.md)。

## 2026-12-22 / [#28](https://github.com/codesknight/Cader/issues/28) · P3.1

- Node 24.9.0、pnpm 11.28.5。pnpm typecheck、pnpm test（2,108 通过）、pnpm smoke（DSH 组件 fixture）通过。Python 3.11.15，uv 0.11.15。uv run --project cader-mcp ruff check cader-mcp、uv run --project cader-mcp ruff format --check cader-mcp（60 文件）、uv run --project cader-mcp pytest -q cader-mcp/tests（243 通过、2 个可选模块跳过）、uv run --project cader-mcp cader-mcp smoke 通过。第三方 lifespan 注解警告仍有，增加零长度边拒绝后使用 --no-sync 复测。独立 .cader/corpus-env/Scripts/python.exe -m pytest -q cader-mcp/tests/test_corpus_benchmark.py cader-mcp/tests/test_corpus_dataset.py 另 14 通过。
- 本机 .cader/runs/p31-20261222/。执行 compile_drawing_priors --expanded、symbol_transfer --prepare、逐族回放、--preflight（191/4/18）、prior_benchmark predict 与 evaluate。全量 OCR 对照将 separation_view 临时替换为原 suppress，确认原始识别逐窗一致。复开两份离线 DXF。无付费推理、实机 CAD 或完整应用验证。[指标解释和命令](2026-12-22-p31.md)

## 2026-12-22 / [#29](https://github.com/codesknight/Cader/issues/29) · P3.2

- Node 24.9.0、pnpm 11.28.5。pnpm typecheck、pnpm test（2,109 项通过）、pnpm smoke（DSH 组件 fixture）通过。Python 3.11.15，uv 0.11.15。uv run --project cader-mcp ruff check cader-mcp 及 uv run --project cader-mcp ruff format --check cader-mcp 通过（64 文件）。uv run --project cader-mcp pytest -q cader-mcp/tests 为 247 通过、2 个可选模块跳过。uv run --project cader-mcp cader-mcp smoke 的三项协议检查通过，仍有第三方 lifespan 注解警告。另执行 .cader/corpus-env/Scripts/python.exe -m pytest -q cader-mcp/tests/test_corpus_benchmark.py cader-mcp/tests/test_corpus_dataset.py，14 通过。
- symbol_transfer --preflight、structure_benchmark、structure_windows 经过真实 TypeScript 路径编译及 Python 几何支持检查，复跑 1,451 项的逐例结果摘要一致。324 个字形及 84 个接线负例最终均拒绝。ezdxf 复开 3 份文件并逐条比对 1,199 / 1,263 / 18 条多段线。核对本地对照页 300 个引用均存在。未进行付费模型、完整 DSH 应用、真实 CAD 或整图验收。[复现和解读](2026-12-22-p32.md)

## 2026-12-22 / [#30](https://github.com/codesknight/Cader/issues/30) · P3.3

- Node 24.9.0、pnpm 11.28.5。pnpm typecheck、pnpm test（2110 通过）、pnpm smoke（DSH 组件 fixture）通过。初次沙箱内 84 项失败含硬链接 EPERM，主机复跑剩 1 项，处理旧夹具后完整复验。Python build_index 生成两个分块、三个提示，由实际 parseReferenceIndex 解析通过。
- Python 3.11.15、uv 0.11.15。在已有 vision 环境通过 uv run --project cader-mcp --no-sync 执行 ruff check cader-mcp、ruff format --check cader-mcp（67 个文件）、pytest -q cader-mcp/tests（251 通过，2 个语料模块和 1 项 DXF 可选测试跳过）、cader-mcp smoke（三项协议测试通过，第三方 lifespan 注解警告仍有）。另用 .cader/corpus-env/Scripts/python.exe -m pytest -q cader-mcp/tests/test_corpus_benchmark.py cader-mcp/tests/test_corpus_dataset.py，14 通过。合并本地依赖后 python -m pytest -q cader-mcp/tests/test_source_structure.py 为 9 通过，含 DXF 读回。
- 运行 structure_benchmark 及 sheet_benchmark 的 predict、score、redraw 和 verify。50 份 DXF 复开通过。对照索引检查全部预览、DXF 和提案文件存在。未执行真实模型、真实 AutoCAD 或完整 DSH 应用。详见[方法和命令](2026-12-22-p33.md)及本机 .cader/runs/p33-20261222/。

## 2026-12-23 / [#31](https://github.com/codesknight/Cader/issues/31) · P3.4

- Node 24.9.0、pnpm 11.28.5。pnpm typecheck 通过。pnpm test 首轮超时 1 项，原命令复跑 2110 项全部通过。pnpm smoke 通过 DSH 组件 fixture。实际 CLI --help 包含新命令，缺少 --authorize-write 退出 2。核对双语链接。
- Python 3.11、uv。以 uv run --project cader-mcp --no-sync 在已有 vision 环境执行 ruff check cader-mcp、ruff format --check cader-mcp（74 文件）、pytest -q cader-mcp/tests（255 通过、3 项可选依赖跳过）及 cader-mcp smoke（三项协议检查通过，第三方 lifespan 注解警告仍在）。另以 .cader/corpus-env/Scripts/python.exe -m pytest -q cader-mcp/tests/test_corpus_benchmark.py cader-mcp/tests/test_corpus_dataset.py，14 通过。合并依赖执行 python -m pytest -q cader-mcp/tests/test_source_structure.py cader-mcp/tests/test_sheet_engineering.py，13 通过。
- 执行 sheet_ocr、sheet_engineering、sheet_benchmark score / redraw / verify，50 张全图复开。通过 pnpm live-smoke --sheet-redraw <私有导出.cad.json> --authorize-write 实测本机 AutoCAD 2026 Core Console。合成探针 1 份，工程图 4 份，其中复杂接线图补点后另写一版。四个最终 DWG 共 56817 个实体回读相符。校验本机对照页 50 份链接及 ZIP 完整性。未调用付费模型或完整 DSH app。[复现及口径](2026-12-23-p34.md)

2026-12-23 / [#32](https://github.com/codesknight/Cader/issues/32)。Windows、Node 24.9.0、pnpm 11.28.5。主机 `pnpm typecheck`、`pnpm test`（2110/2110）、`pnpm smoke` 通过，组件 smoke 不代表真实模型或完整应用。拒绝缺少写授权及混入自定义任务的两组图片实机参数，均在执行前退出 2。用 `uv run --project cader-mcp --no-sync` 依次执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（79 个文件）、`pytest -q cader-mcp/tests`（259 通过、4 跳过）及 `cader-mcp smoke`，均通过。--no-sync 保留已装 vision 环境。独立 corpus 两个测试文件 14 通过。同环境叠加 corpus 依赖，完整 Python 测试 275 通过。独立 AutoCAD_MCP 环境 `python -m pytest -q tests/test_query_read_cost.py tests/test_source_index_geometry.py` 13 通过，默认 `python -m pytest -q tests` 368 通过、34 跳过。P1 50 张复开验证、两张陌生输入、Core Console 实机与真实模型结果分别见[详细报告](2026-12-23-p35.md)。原始记录仅在本机 `.cader/runs/p35-20261223/` 和各独立运行目录。

#32 复测增加 `pnpm live-smoke --verify-agent-save <quality-session>`。用独立 Core Console 在副本上核对已保存且 COM 复开因另有空图而阻断的 24 个实体，通过。不改写原测试结论。追加类型、位置、重复与缺失实体和越界路径负例后，Ruff 检查与格式检查（80 个文件）通过，Python 默认环境 260 通过、4 跳过，corpus 14 通过，合并环境 276 通过，Python smoke 通过。

2026-12-23 / [#33](https://github.com/codesknight/Cader/issues/33)。Node 24.9.0、pnpm 11.28.5，pnpm typecheck、pnpm test（2,116 通过）、pnpm smoke（DSH 组件）通过。缺少权限、只读、混入 MCP、实机未授权四项退出 2。uv sync --project cader-mcp --locked --extra vision --group corpus 后以 uv run --project cader-mcp --no-sync 执行 ruff check cader-mcp、ruff format --check cader-mcp（83 文件）、pytest -q cader-mcp/tests（286 通过）、cader-mcp smoke 通过。新合成测试纳入 source-vision-components。真实调用使用 pnpm live-smoke，未测试上游完整 app profile。[同图对照、真实 CAD 及模型实测](2026-12-23-p36.md) · [CI 结果随提交在工作项记录](https://github.com/codesknight/Cader/issues/33)

2026-12-23 / [#34](https://github.com/codesknight/Cader/issues/34)。pnpm typecheck、pnpm test（2,120 通过）、pnpm smoke（DSH 组件）通过。三个新实测入口缺授权均退出 2。保留已安装 vision 与 corpus 的环境，uv run --project cader-mcp --no-sync 依次执行 ruff check cader-mcp、ruff format --check cader-mcp（86 个文件）、pytest -q cader-mcp/tests（292 通过）及 cader-mcp smoke，均通过。真实 CAD 及配置模型单独实测，未运行上游完整 app profile。[50 张及交互实测命令、失败和复测](2026-12-23-p37.md) · [CI 与提交记录](https://github.com/codesknight/Cader/issues/34)

2026-12-23 / [#35](https://github.com/codesknight/Cader/issues/35) / Milestone 3。pnpm typecheck、pnpm test（2,122 通过）、pnpm smoke（DSH 组件）通过。uv run --project cader-mcp --no-sync 依次执行 ruff check cader-mcp、ruff format --check cader-mcp（92 个文件）、pytest -q cader-mcp/tests（302 通过）、cader-mcp smoke，均通过。50 张 DXF、8 张两版实机、两处两版真实模型评审分别计分。未测上游完整 app profile。[P3.8 证据与限制](2026-12-23-p38.md)

2026-12-23 / [#36](https://github.com/codesknight/Cader/issues/36) / Milestone 3。pnpm typecheck、pnpm test（2,123 通过）、pnpm smoke 通过。uv run --project cader-mcp --no-sync 依次执行 ruff check cader-mcp、ruff format --check cader-mcp（99 文件）、pytest -q cader-mcp/tests（307 通过）、cader-mcp smoke 均通过。CLI 验证技能读取，分项复算一致。区分真实 OCR、AutoCAD、主 Agent、受控反例和未运行的上游完整 app profile。[实测与边界](2026-12-23-p39.md)

2026-12-23 / [#37](https://github.com/codesknight/Cader/issues/37) / Milestone 3。pnpm typecheck、pnpm test（2,123 通过）、pnpm smoke 通过。uv run --project cader-mcp --no-sync 依次执行 ruff check cader-mcp、ruff format --check cader-mcp（110 文件）、pytest -q cader-mcp/tests（330 通过）、cader-mcp smoke 均通过。50 张重绘复核及独立迁移矩阵一致，8 张 AutoCAD 回读、两处局部模型复验与单图真实 Agent 分开记录。未运行上游完整 app profile。[P3.10 评测与边界](2026-12-23-p310.md)

2026-12-23 / [#38](https://github.com/codesknight/Cader/issues/38) / Milestone 3。pnpm typecheck、pnpm test（2,123 通过）、pnpm smoke 通过。uv run --project cader-mcp --no-sync 依次执行 ruff check cader-mcp、ruff format --check cader-mcp（120 文件）、pytest -q cader-mcp/tests（401 通过）、cader-mcp smoke 均通过。核对私有包、两份 DXF 副本、50 张导出、8 张实机、真实 Agent 与一次局部独立模型验收。未运行上游完整 app profile。[P3.11 实测与边界](2026-12-23-p311.md)

## P3.12 工程文字定位与字体兼容性

2026-12-23 / [#39](https://github.com/codesknight/Cader/issues/39) / Milestone 3。pnpm typecheck、pnpm test（2,123）、pnpm smoke 通过。uv run --project cader-mcp --no-sync 执行 ruff check cader-mcp、ruff format --check cader-mcp（130 文件）、pytest -q cader-mcp/tests（472）及 cader-mcp smoke 均通过。50 张离线、8 张本机、3 张旧图副本、独立 MTEXT、缺字体和齐全对照、真实单图 Agent 与局部模型复验分开记录。未跑上游完整 app profile。[P3.12 评测](2026-12-23-p312.md)

## P3.13 工程文字对齐与识别精度

2026-12-23 / [#40](https://github.com/codesknight/Cader/issues/40) / Milestone 3。pnpm typecheck、pnpm test（2,123）、pnpm smoke 通过。uv run --project cader-mcp --no-sync 执行 ruff check cader-mcp、ruff format --check cader-mcp（137 文件）、pytest -q cader-mcp/tests（497）及 cader-mcp smoke 通过。50 张本地回归、7 张冻结双版盲测、20 张新版真实 AutoCAD 复开。未调用付费模型、未运行上游完整 app profile。[P3.13 评测](2026-12-23-p313.md)

## P3.14 文字识别泛化与真实渲染校准

2026-12-24 · [#41](https://github.com/codesknight/Cader/issues/41) · Milestone 3 · [P3.14 评测](2026-12-24-p314.md)

本机 Node 24.9.0 与 pnpm 11.28.5。pnpm typecheck、pnpm test（2,123 项）、pnpm smoke 均通过。受限环境初测 83 项失败，日志含文件硬链接和符号链接 EPERM，改用本机正常权限原命令复测。使用已有 vision 与 corpus 环境及本地缓存，以 uv run --project cader-mcp --no-sync 执行 ruff check cader-mcp、ruff format --check cader-mcp（147 文件）、pytest -q cader-mcp/tests（543 项通过）、cader-mcp smoke。50 图固定回归、7 图旧盲集复测、两份新工程及其降质副本两版先冻结再评分。实机最终 23 份新版与 23 份校准对照复开，私有目录 .cader/runs/p314-20261224/。未调用付费模型及上游完整 DSH app profile。

## P3.15 工程文字识别与同图字体推断

2026-12-24 · [#42](https://github.com/codesknight/Cader/issues/42) · Milestone 3 · [P3.15 实测](2026-12-24-p315.md)

本机 Node 24.9.0 与 pnpm 11.28.5，pnpm typecheck、pnpm test（2,124 项）、pnpm smoke 均通过。用现有锁定环境执行 uv run --project cader-mcp --no-sync 后分别接 ruff check cader-mcp、ruff format --check cader-mcp（162 文件）、pytest -q cader-mcp/tests（586 项）、cader-mcp smoke，全部通过。另有 50 图缓存回归、19 张实机对照、11 次历史重放、1 份新项目两版盲测与同源诊断及两次成功付费 Agent 流程。前两次模型任务中断及 1 张 CAD 启动失败均保留证据。上游完整 DSH app profile 未执行。私有证据位于 .cader/runs/p315-20261224/。

## P3.16 文字实例分割与专项模型强化

2026-12-24 · [#43](https://github.com/codesknight/Cader/issues/43) · Milestone 3 · [P3.16 实测](2026-12-24-p316.md)

本地 Node 24.9.0、pnpm 11.28.5。pnpm typecheck、pnpm test（2,127 项）、pnpm smoke 通过。现有锁定环境运行 uv run --project cader-mcp --no-sync 后分别接 ruff check cader-mcp、ruff format --check cader-mcp（177 文件）、pytest -q cader-mcp/tests（620 项）、cader-mcp smoke，全部通过。独立执行 CUDA 训练及冻结测试、6 次百度请求（仅最后 1 次含授权 P1 局部窗口）、4 张合成试印、50 张 P1 本地重绘及 7 张 AutoCAD 独立复开。另复核同源清晰、降质、字体诊断与历史诊断。DXF 与 DWG 包逐项核对摘要与 CRC。上游完整 DSH app profile 与新的付费 Agent 整图任务未执行。证据在 .cader/runs/p316-20261224/。

## P3.17 真实试印强化训练与整图文字检测

2026-12-24 · [#44](https://github.com/codesknight/Cader/issues/44) · Milestone 3 · [P3.17 实测](2026-12-24-p317.md)

本机 Node 24.9.0、pnpm 11.28.5。pnpm typecheck、pnpm test（2,127 项）、pnpm smoke 通过。使用已有锁定视觉和语料环境执行 uv run --project cader-mcp --no-sync 后分别接 ruff check cader-mcp、ruff format --check cader-mcp（194 文件）、pytest -q cader-mcp/tests（661 项）、cader-mcp smoke，全部通过。独立执行本机 CUDA 强化训练、检测器训练、50 张原基准回归及三张新项目双版封存，完成 14 次 AutoCAD 保存、复开与打印验证。每批按回执复核导出，压缩包核对 CRC 及逐项摘要。真实付费模型和完整 DSH app profile 未运行。私有证据位于 .cader/runs/p317-20261224/。

## P3.18 文字安全写回与跨工程泛化

2026-12-24 · [#45](https://github.com/codesknight/Cader/issues/45) · Milestone 3 · [实测与交付边界](2026-12-24-p318.md)

Node 24.9.0 与 pnpm 11.28.5 下 pnpm typecheck、pnpm smoke 通过。pnpm test 在沙箱附件硬链接处报 EPERM，单测复现 ATTACHMENT_WRITE_FAILED。本机常规权限复测 2,127 项通过。固定现有视觉与语料依赖，使用 uv run --project cader-mcp --no-sync 执行 ruff check cader-mcp、ruff format --check cader-mcp（203 个文件）、pytest -q cader-mcp/tests（697 项）及 cader-mcp smoke 均通过。首轮单元格夹具多生成一行越界单元格，修复后新写回测试 15 项通过。

50 张 DXF 复开检查与评分均完成。pnpm live-smoke --sheet-series 在开发图首轮 3 张、正式版 10 张和新单位旧版 3 张上进行本地 AutoCAD 2026 验证。正式版 10 张均独立复开和核对实体。回执、输入摘要和局部竞争证据位于 .cader/runs/p318-20261224/。未运行完整 DSH app profile 或外部付费模型。

## P3.19 · 2026-12-24 · [#46](https://github.com/codesknight/Cader/issues/46) · Milestone 3

[图组、命令和局限](2026-12-24-p319.md) · [度量验证](2026-12-24-p319-metrics.md) · [独立评测](2026-12-24-p319-blind.md)

- Node 24.9.0、pnpm 11.28.5。执行 `pnpm typecheck`、`pnpm test`（2,127 项通过）和 `pnpm smoke`（组件通过）。执行 `uv run --project cader-mcp --no-sync ruff check cader-mcp`、`uv run --project cader-mcp --no-sync ruff format --check cader-mcp`（213 个文件）、`uv run --project cader-mcp --no-sync pytest -q cader-mcp/tests`（首轮 742 项，新增 RIGHT 防回归后 743 项通过）和 `uv run --project cader-mcp --no-sync cader-mcp smoke`。本地未使用线上模型及完整 DSH app profile。
- 实机使用 `pnpm live-smoke --sheet-series <新批次>/final --inputs <新批次>/inputs --authorize-write`，本机 AutoCAD 2026 独立工作图，保存、复开并逐行核对。试印度量 6 张，正式工程输出包括开发 6 张、盲测 3 张及同源降质 3 张、P1 新增文字涉及的 15 张，27 张工程输出均通过原生回读和本轮局部检查。P1 子集 224,118 个实体、8,188 条文字，严格命中 DXF 2,918 → DWG 2,935 / 14,411，平均打印 F1 94.87%。检查输出批次、DWG 摘要、图形类型、样式、位置、字体伴随文件和交付包。50 张全组仅做 DXF，严格命中 9,249/44,024。未把 P1 子集外推。
- 对照阶段曾有小数表 266→249 退化，限制二次位移后在新工作图保留 266。仍有一条开发图的严格命中在回读后丢失。两组盲测 DWG 分别为 179 和 85 / 894。私有 `.cader/runs/p319-20261224/validation.html` 由 Node 验证 105 项筛选、翻页与切换，独立无网络 Chrome 输出 ready-105。原始图、推断中间件、校准系数与实机回执不进 Git。

P3.19 追加验证 · [e83c636 CI](https://github.com/codesknight/Cader/actions/runs/51598169255) 在 Windows 及 Linux 的 MCP、DSH 与 Linux 视觉组件共五项均通过。运行私有 `field.py`，使用复开核验后的实体属性、打印 PDF 光栅及已冻结标签窗口，统计开发密集表格符合封闭大字和字体支持要求的 165 个单元格。全部有可测印迹。预测与复开印迹的平均中心距离为 1.946 px，P90 为 4.189 px，宽高平均绝对误差 0.741 / 0.871 px。预测中心到输入中心均值 7.367 px，实际印迹中心到输入中心均值 7.992 px。此项是已知图纸的事后检验，不能代表独立项目泛化。

## P3.20 · 2026-12-24 · [#47](https://github.com/codesknight/Cader/issues/47) · Milestone 3

- Node 24.9.0 与 pnpm 11.28.5。本机执行 `pnpm typecheck`、`pnpm test`（2,128 项通过）和 `pnpm smoke`（组件通过）。`uv run --project cader-mcp --no-sync ruff check cader-mcp`、`uv run --project cader-mcp --no-sync ruff format --check cader-mcp`（223 文件）、`uv run --project cader-mcp --no-sync pytest -q cader-mcp/tests`（801 项）及 `uv run --project cader-mcp --no-sync cader-mcp smoke` 均通过。
- 重绘 50 张 P1、6 张开发图及同源标准与降质各 3 张。[批次、命令与比较](2026-12-24-p320.md)。本机显式 `pnpm live-smoke --sheet-series <新批次>/final --inputs <新批次>/inputs --authorize-write` 依次用于 3 张合成图、开发对照、正式 12 张及密集图第二次独立工作图。12 个正式 DWG 均通过原生回读与试印复查，配套 DXF 二次读回，压缩包逐文件核验。未调用外部 API 或完整 DSH app profile。
- `.cader/runs/p320-20261224/` 中 `finish.py`、`metrics/probe.py bound final`、`node replay.mjs` 分别核对交付、重新计算 165 窗以及本机 Agent 回执。密集表格复开逐像素无外溢，两个独立工作图的打印 PNG、读回和排版记录逐字节一致。两种本机交互页的分页、筛选和图片绑定另做验证。

## P3.21 · 2026-12-25 · [#48](https://github.com/codesknight/Cader/issues/48)

- Node 24.9.0、pnpm 11.28.5。执行 `pnpm typecheck`、`pnpm test`（2,128 项通过，0 失败或跳过）和 `pnpm smoke`。首次受限环境中硬链接等操作出现 EPERM。底部附着夹具切换定位时没有更新回执的输入摘要，已修正。一次正常权限重跑跨本机时钟异常出现 stdio 超时，恢复后完整重跑通过。
- 运行 `uv run --project cader-mcp --no-sync ruff check cader-mcp`、`uv run --project cader-mcp --no-sync ruff format --check cader-mcp`（231 文件）、`uv run --project cader-mcp --no-sync pytest -q cader-mcp/tests`（846 项）及 `uv run --project cader-mcp --no-sync cader-mcp smoke`，均通过。初版小字测试未在断言前去除上一项模拟贯穿线，修正夹具后复测通过。
- [命令与成绩](2026-12-25-p321.md)。62 个已有样本和三个独立工程重建。AutoCAD 2026 通过 `pnpm live-smoke --sheet-series` 和 `--chat-redraw` 在独立工作图实测。12 张开发与质量对照完成联合检查。三张新图真实模型及 CAD 实测，一张需独立只读补验，视觉整图质量未通过。未测完整上游 DSH app。
- `.cader/runs/p321-20261225/` 内的 `replay.mjs` 用真实回执验证 7,913、13,199 和 7,642 个实体的三批次。四个压缩包逐文件核对，汇总页 65 条文件链接存在，`node metrics/verify.cjs p321` 核对 495 个同取景裁片、400 组轮廓和选择、筛选、缩放、分页。

## 2026-12-25 · P3.22 · #49

- Node 24.9.0、pnpm 11.28.5。执行 `pnpm typecheck`、`pnpm test`（2,129 通过）、`pnpm smoke` 通过。smoke 为 DSH 组件。交互端测试确认默认 ask、只读拒绝、本地路由和无回执拒绝。独立测试工作区完成两页 PDF 导入。
- `uv sync --project cader-mcp --locked --extra vision --group corpus --inexact` 后执行 `uv run --project cader-mcp --no-sync` 分别接 `ruff check cader-mcp`、`ruff format --check cader-mcp`（247 文件）、`pytest -q cader-mcp/tests`（942 通过）和 `cader-mcp smoke` 全部通过。此前一次 940 通过、1 失败，测试作用域已修复。
- `pnpm cader drawing --input <文件> --permissions workspace-write` 实测 DXF、PNG、矢量 PDF 指定页、混合和扫描 PDF。正确的 `--edits <计划> --network <网表>` 成功，故意错误网表拒绝。真实 AutoCAD 均经 `pnpm live-smoke --engineering <文件> --authorize-write`，含两张真实 DWG 和一张独立合成网表图。未使用付费模型或完整 DSH app profile。全量 DXF、字段差异、端口检查、两轮本地识别及限制见[记录](2026-12-25-p322.md)。

## 2026-12-25 · [#50](https://github.com/codesknight/Cader/issues/50) · P3.23

Windows · Node 24.9.0 · pnpm 11.28.5 · uv 0.11.15 · Python 3.11.15。基于已有 corpus 与 vision 的锁定环境。原始数据留在 `.cader/runs/p323-20261225/`。

- `pnpm typecheck`、`pnpm test`（2,129 通过）、`pnpm smoke` 通过。最后一项为 DSH 组件检查。真实模型、真实 CAD、完整 app profile 均未在此项执行。
- `uv run --project cader-mcp --no-sync` 分别运行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（265 文件）、`pytest -q cader-mcp/tests`（1,001 通过）和 `cader-mcp smoke`（发现、往返、错误传播）均通过。定向 `test_small_transfer.py` 前期暴露两例旋转错误，修正后加上最后阶段归因等共 20 项通过。
- `pnpm cader drawing --input .cader/runs/p322-20261225/circuit.png --permissions workspace-write --small-text` 使用本地模型和合成图跑通，4 个窗口，清单摘要核验成功，`review_only=true`、`engineering_verified=false`。CLI 双语手册同步更新。私有样本预览程序逐个验证了 5,465 张 PNG、旋转后框范围、JSON 条数及内嵌脚本语法和 CSP 摘要。未做浏览器外观验收。
- 真实原件目录 1,887 对，训练配准 5,465 对。P1 50 张在相同 4,738 个窗口下几何配对从 566 到 978、二值内容一致从 393 到 628。训练、分割、同图字体、旧图和独立子网的命令及统计分列[阶段报告](2026-12-25-p323.md)及所附三份专项记录。本轮未调用付费视觉服务或真实 AutoCAD。

50 张校正后使用 `small_trial` 与 `small_assess --previous … --trial …` 完成，27 张保留原产物，23 张新写 DXF 复开。6,429 条参考小字中严格命中从 1,072 增至 1,262，未配对从 4,826 降至 4,595。每页最多 1,440 个窗口的附加识别对照只评估候选。已检查阶段报告、配套开发文档和 CLI 手册的相对链接。

## 2026-12-25 · [#51](https://github.com/codesknight/Cader/issues/51) · P3.24

- Windows，Node 24.9.0，pnpm 11.28.5，Python 3.11.15，uv 0.11.15。`pnpm typecheck`、`pnpm test`（2,129 通过）、`pnpm smoke` 通过。后者为 DSH 组件，未调用付费模型、真实 CAD 或完整 app profile。
- 现有 corpus、vision 环境通过 `uv run --project cader-mcp --no-sync` 运行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（285 个文件）、`pytest -q cader-mcp/tests`（1,094 通过）及 `cader-mcp smoke` 的发现、往返与错误传播。
- `pnpm cader drawing --input <合成图> --permissions workspace-write --small-text-trial` 实测 0 新增。以 `node apps/cli/dist/index.js drawing` 对 P1 局部图做同参数试写，198 框，11 条新增，通过结构检查，离线预览下降约 0.00765 个百分点，主 DXF 字节未改，无正式交付。原小字复核模式仍可用。
- 实机通过 `pnpm live-smoke --sheet-series <目录>/final --inputs <目录>/inputs --authorize-write` 调用 AutoCAD 2026 Core Console。记录按独立目录留在 `.cader/runs/p324-20261225/`。分组、真实打印与复现程序见[阶段记录](2026-12-25-p324.md)。

## 2026-12-25 · P3.25 局部矢量编辑与文字替换

关联 [#52](https://github.com/codesknight/Cader/issues/52) · Milestone 3 · [实测报告](2026-12-25-p325.md)。`pnpm typecheck`、`pnpm test`（2,129 项）、`pnpm smoke` 通过。`uv run --project cader-mcp --no-sync` 分别执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`、`pytest -q cader-mcp/tests`（1,164 项）、`cader-mcp smoke` 均通过。首轮有 1 处 B905 和 1 个文件空格格式失败，修正后复跑通过。真实本机 OCR 和 CLI 试写 11 条，50 张离线重放无新增端口损失。显式 `pnpm live-smoke --sheet-series` 新建并复开 44 份 DWG，10 张中 7 张相对通过，严格内容仅确认 32/54。9 张原生混合编辑有 7 张通过回滚。无付费视觉、完整 DSH app 或新工程独立网表实测。证据在 `.cader/runs/p325-20261225/`。

## 2026-12-25 · P3.26 文字可信写回与工程级无损编辑

关联 [#53](https://github.com/codesknight/Cader/issues/53) · Milestone 3 · [实测报告](2026-12-25-p326.md)。

`pnpm typecheck`、`pnpm test`（2,132 通过）、`pnpm smoke`、`uv run --project cader-mcp --no-sync ruff check cader-mcp`、`ruff format --check cader-mcp`（同一 uv 环境，310 文件）、`pytest -q cader-mcp/tests`（同环境 1,233 通过）及 `cader-mcp smoke` 通过。已将新夹具纳入 CI 的 corpus 和 vision 测试组。

本机 P1 50 页离线回放与独立参考核对、3 张旧图真实复开打印、5 张存量 DWG 与独立构造网表实机测试、3 张新图经真实对话和视觉模型执行。盲测实机 3/3 回读，0/3 工程质量通过。详细命令、对照口径与局限见主报告及三个分项报告。

## 2026-12-25 · P3.27 多模型文字仲裁与跨工程可信重建

关联 [#54](https://github.com/codesknight/Cader/issues/54) · Milestone 3 · [实测报告](2026-12-25-p327.md)。

`pnpm typecheck`、`pnpm test`（2,133 通过）、`pnpm smoke` 和 `uv run --project cader-mcp --no-sync` 下的 `ruff check cader-mcp`、`ruff format --check cader-mcp`（318 文件）、`pytest -q cader-mcp/tests`（1,288 通过）及 `cader-mcp smoke` 通过。首轮 Ruff 变量名称问题已修复。两轮 P1 50 页离线重放，独立实印样张、旧工程打印和全新三图付费模型各自记录，详见阶段报告。

## 2026-12-25 · P3.28 原生文字渲染保真与无损写回

关联 [#55](https://github.com/codesknight/Cader/issues/55) · Milestone 3 · [实测报告](2026-12-25-p328.md)。 12 月 26 日，`pnpm typecheck`、`pnpm test`（2,133 项）、`pnpm smoke` 均通过。`uv run --project cader-mcp --no-sync` 分别执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（324 个文件）、`pytest -q cader-mcp/tests`（1,331 项）及 `cader-mcp smoke`，均通过。组件 smoke 无模型或 CAD。真实 AutoCAD、DeepSeek 及首张只读对账独立见报告。旧图 12 项重复通过，新图仅单项补测通过。整页 0/3，未测上游完整 DSH app profile。

### P3.28 最小环境复核 · [#55](https://github.com/codesknight/Cader/issues/55)

首轮基础 CI 在收集字形测试时无法导入可选的 OpenCV。修复后独立设置 `UV_PROJECT_ENVIRONMENT`，用 `uv run --project cader-mcp --locked pytest -q cader-mcp/tests --tb=short` 核对基础环境。另在已装视觉库的环境复跑完整 Python 套件、Ruff 和 smoke，复测及 CI 状态随工作项更新。基础环境的跳过项不计入视觉用例通过数。

## 2026-12-26 · P3.29 小字检测突破与跨工程渲染自适应

关联 [#56](https://github.com/codesknight/Cader/issues/56) · Milestone 3 · [实测报告](2026-12-26-p329.md)。 本机 Node 24、pnpm 11.28.5 下 `pnpm typecheck`、`pnpm test`（2,166 项）及 `pnpm smoke` 通过。smoke 仅覆盖组件。Python 使用 `uv run --project cader-mcp --no-sync` 分别执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`、`pytest -q cader-mcp/tests`（1,456 项）和 `cader-mcp smoke` 通过。独立无视觉依赖环境 `uv run --project cader-mcp --locked --offline pytest -q cader-mcp/tests --tb=short` 通过 151 项，跳过 196 项。将新增视觉测试加入 CI 的 vision 作业。

两张已授权的 `pnpm live-smoke --chat-redraw <PNG> --authorize-write` 经 InteractiveSession、真实 AutoCAD 复开和 DeepSeek 核验。两页几何执行完成，整页质量 0/2。另用本机独立的 `--sheet-series` 对照和 `--sheet-redraw` 校准，真实通过的是 3 处局部增量的相对检查。开发页复跑与独立盲测分列，未验证上游完整 DSH app profile。

### P3.29 同分辨率补偿和编号复用

[工作项 #56](https://github.com/codesknight/Cader/issues/56) · [首批 CI](https://github.com/codesknight/Cader/actions/runs/51824653475) 五项均通过。补入 `small_repeat_review` 与 `text_phase_fit` 后，在同一环境复跑 `pnpm typecheck`、`pnpm test`（2,166 项）、`pnpm smoke`。Python 经 `uv run --project cader-mcp --no-sync` 执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（340 文件）、`pytest -q cader-mcp/tests`（1,503 项）和 `cader-mcp smoke` 均通过。锁定基础环境通过 151 项，跳过 198 项。两组新视觉测试也纳入 CI。

`pnpm live-smoke --chat-redraw <PNG> --authorize-write --local-only` 复开 3 张新目录留出页，`--blind-dxf` 转换 18 份副本，`--sheet-redraw` 添加一份同版幅校准样张，`--sheet-series` 分别复印 A/B、独立重印两页的优胜方案，另对留出组 3 条新增候选单独实印。重印两份结果与此前优胜方案的 PNG 摘要均一致，留出批次未通过。图像按预测、实印、真值分步校验，详情见[阶段报告](2026-12-26-p329.md)。

### P3.29 第二轮复核接入

[工作项 #56](https://github.com/codesknight/Cader/issues/56) · [结果与限制](2026-12-26-p329.md)。执行 `pnpm typecheck`、`pnpm test`（2,188 项）和 `pnpm smoke` 均通过。使用 `uv run --project cader-mcp --no-sync` 分别执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（344 个文件）、`pytest -q cader-mcp/tests`（1,560 项）和 `cader-mcp smoke` 均通过。独立锁定的基础环境通过 177 项，跳过 200 项。新增视觉测试已加入对应 CI。本轮开发和 CLI 文档的 534 个本地链接均可解析。

另实测 8 页本机预测、3 个本机历史回执独立副本的真实子进程复核、1 次本地 CLI 整图解析。私有 HTML 包含 148 个窗口，数据条数及脚本语法均已检查。通过 `pnpm live-smoke --blind-dxf <新转换计划> --authorize-write` 完成两份新工作副本隔离转换，原件与工作副本摘要一致。没有新调用付费 API、上游完整 DSH app profile 或在这些历史任务上再次写入 CAD。

在新增两页上分别执行 `pnpm live-smoke --chat-redraw <PNG> --authorize-write --local-only`，真实回读 6,107 和 2,910 个实体。第一张有试写增量，追加单次 `pnpm live-smoke --sheet-series <冻结输出> --inputs <核验输入> --authorize-write`，实印成功但联合验收失败。两组本机离线预测和对话诊断所有窗口逐项一致。私有评分脚本首次导入误触了另一个评分入口，补上模块入口保护后仅重跑本机回执评分。未重放执行或外发图像。

### P3.29 字距与原灰度验证

[#56](https://github.com/codesknight/Cader/issues/56) 的 [开发评测](2026-12-26-p329-spacing.md)。执行 `pnpm typecheck`、`pnpm test`（2,196 项）、`pnpm smoke` 均通过。执行 `uv run --project cader-mcp --no-sync` 下的 `ruff check cader-mcp`、`ruff format --check cader-mcp`（347 文件）、`pytest -q cader-mcp/tests`（1,647 项）、`cader-mcp smoke` 均通过。首次重定向日志时路径内含斜杠，pytest 未启动，修正文件名后单独重跑并确认退出码和通过数量。独立基础环境 `uv run --project cader-mcp --locked --offline pytest -q cader-mcp/tests --tb=short` 通过 184 项，跳过 202 项。

`pnpm cader drawing --input <PNG> --permissions workspace-write --small-text` 实测 253 个正交、5 个高墨迹、17 个宽字距中文窗口，计 320 次尝试。历史父图副本经 Node 与 Python 实际子进程复核，17 项建议均与封存相同。`pnpm live-smoke --chat-redraw <目录第二页 PNG> --authorize-write --local-only` 验证 23,861 个实体的实际绘制、复开、打印、新版内容复核及独立试写。新旧 CAD 批次与复开 PNG 摘要一致，所有 95 项文字判定均与新版预测相同。未发送新图、未使用付费模型，未做全新跨单位盲测。

### 2026-12-26 P3.29 第四轮 [#56](https://github.com/codesknight/Cader/issues/56)

- `pnpm typecheck`、`pnpm test`（2,196 项）、`pnpm smoke` 通过。组件 smoke 未运行真实模型、CAD 或完整 DSH 应用。
- `uv run --project cader-mcp --no-sync` 依次运行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（351 文件）、`pytest -q cader-mcp/tests`（1,744 项）和 `cader-mcp smoke` 通过。另用精简环境 `uv run --project cader-mcp --locked --offline pytest -q cader-mcp/tests --tb=short` 通过 225 项，跳过 203 项。最初 DXF 样例缺少空文字列表，补齐后定向 89 项通过。
- [真实 AutoCAD 样张、整页、复开回读和保留否决](2026-12-26-p329-proof.md)与[旧密集图 160 个窗口的离线复核](2026-12-26-p329-adapt.md)单独记录。本轮未运行新的在线视觉模型或全新工程盲测。

### 2026-12-26 [P3.29 第五轮](2026-12-26-p329-transfer.md) · [#56](https://github.com/codesknight/Cader/issues/56)

- `pnpm typecheck`、`pnpm test`（2,196 项）、`pnpm smoke` 通过。组件 smoke 未评估真实模型、CAD 或完整应用。
- `uv run --project cader-mcp --no-sync` 分别运行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（355 文件）、`pytest -q cader-mcp/tests`（1,802 项）、`cader-mcp smoke` 通过。另用精简环境执行 `uv run --project cader-mcp --locked --offline pytest -q cader-mcp/tests --tb=short`，235 通过、227 跳过。首次局部检查有三处 E741，明确变量名后全局检查通过。
- 本机真实 AutoCAD 五组样张、六次整页均完成回读，私有 `audit5.py` 复算结果相同，两个首印被否决，四次微调后通过打印。另有[原始 PNG 两次本机 ONNX 识别](2026-12-26-p329-capture.md)。未运行新的付费模型或全新工程验收。

### 2026-12-26 [P3.29 第六轮](2026-12-26-p329-baseline.md) · [#56](https://github.com/codesknight/Cader/issues/56)

- `pnpm typecheck`、`pnpm test`（2,196 项）、`pnpm smoke` 通过。组件 smoke 不包含真实模型、CAD 和完整应用。
- `uv run --project cader-mcp --no-sync` 依次执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（360 文件）、`pytest -q cader-mcp/tests`（1,848 项）、`cader-mcp smoke` 均通过。精简环境 `uv run --project cader-mcp --locked --offline pytest -q cader-mcp/tests --tb=short` 通过 245 项、跳过 247 项。首次定向 Ruff 提示 I001，修正导入顺序后全局检查通过。
- 真实 AutoCAD 1,931 个标样与四个独立整页工作图完成校验。私有 `audit6.py` 重算通过。[预算复核](2026-12-26-p329-budget.md)另用本机模型测试，未使用付费模型。

### P3.29 第七轮 · [#56](https://github.com/codesknight/Cader/issues/56)

- `pnpm typecheck`、`pnpm test`（2,196 项）和 `pnpm smoke` 通过，组件 smoke 不包含完整应用、真实模型或 CAD。
- `uv run --project cader-mcp --no-sync` 执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（366 个文件）、`pytest -q cader-mcp/tests`（1,924 项）、`cader-mcp smoke` 均通过。定向 Ruff 首次发现未使用变量，移除后全局复查通过。精简环境 `uv run --project cader-mcp --locked --offline pytest -q cader-mcp/tests --tb=short` 通过 275 项，跳过 249 项。
- [实机校准](2026-12-26-p329-outline.md) 新增 225 个标样和四张工作图。五份标样复算及整页回读复验通过。合成测试另计 25 项轮廓、30 项路由、21 项图块，均已加入 CI。

### P3.29 第八轮 · [#56](https://github.com/codesknight/Cader/issues/56)

- `pnpm typecheck`、`pnpm test`（2,212 项）、`pnpm smoke`、`pnpm cader --help` 均通过。运行时帮助出现一次新增说明，英文和中文手册已同步。定向 `node --test dist/tests/unit/agent-text-trial.test.js` 通过 71 项。组件 smoke 不包含外部模型、CAD 或完整应用。
- `uv run --project cader-mcp --no-sync` 执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（371 个文件）、`pytest -q cader-mcp/tests`（1,995 项）和 `cader-mcp smoke` 均通过。精简环境 `uv run --project cader-mcp --locked --offline pytest -q cader-mcp/tests --tb=short` 通过 325 项，跳过 250 项。定向间距试验初次 56 通过、1 失败，修正错误预期并补例后 58 项全部通过。
- [本机交互与两张 AutoCAD 标样](2026-12-26-p329-inclined.md) 均走显式 live-smoke。回读和私有封存复算一致，主图质量未通过。标样生成首轮误查上一批未入选的字号，修复为只续测已有度量的标样，未重放 CAD 写入。

### 2026-12-26 · P3.29 第九轮

- `pnpm typecheck`、`pnpm test`（2,212 项）、`pnpm smoke` 和 `pnpm cader --help` 均通过。组件测试没有执行完整应用、在线模型或真实 AutoCAD。
- `uv run --project cader-mcp --no-sync` 执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（376 文件）、`pytest -q cader-mcp/tests`（2,091 项）和 `cader-mcp smoke` 均通过。精简环境 `uv run --project cader-mcp --locked --offline pytest -q cader-mcp/tests --tb=short` 通过 375 项，跳过 251 项。定向倾斜试验 45 通过、1 个错误消息预期失败，补正非空破损对照后全部 46 项通过。几何备选单测 50 项通过。
- [实机记录](2026-12-26-p329-inclined-proof.md) 包含 2 窗付费 OCR、两批共 3,411 个标样及三次冻结整页实印。首批整页因局部退化拒绝，后两批单处通过。独立真值只计最终试验副本新增 1 条严格命中。[盲测记录](2026-12-26-p329-blind-score.md) 已复核预测与参考封存顺序。

### 2026-12-26 · P3.29 第十轮

- `pnpm typecheck`、`pnpm test`（2,234 项）、`pnpm smoke` 和 `pnpm cader --help` 均通过，已核实几何复核提示并同步双语手册。组件 smoke 未评估完整 DSH App 或外部服务。
- `uv run --project cader-mcp --no-sync` 运行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（378 文件）、`pytest -q cader-mcp/tests`（2,151 项）和 `cader-mcp smoke` 均通过。精简环境 `uv run --project cader-mcp --locked --offline pytest -q cader-mcp/tests --tb=short` 通过 394 项，跳过 252 项。逐字标样定向测试首次 38 通过、2 失败，修复引用共享并增加邻接墨迹回归后 41 项通过。
- [四批标样与两个新工作图](2026-12-26-p329-weight.md) 完成显式实机验证，保留一批控制图不一致及一套坐标未通过的记录。[日常复核](2026-12-26-p329-geometry-route.md) 使用既有完整观察包和定向测试，不计为新的完整 Agent 绘图。另见[多尺度检测重放](2026-12-26-p329-micro-detect.md)与[重复区域边界对照](2026-12-26-p329-repeat-veto.md)。

### P3.29 第十一轮 · 原位路径和新字分两步验收

- [#56](https://github.com/codesknight/Cader/issues/56) · `pnpm typecheck`、`pnpm test`（2,234 项）、`pnpm smoke`、`pnpm cader --help` 均通过。此次没有改变 CLI。组件烟测未覆盖真实模型、CAD 或完整 DSH App。
- `uv run --project cader-mcp --no-sync` 运行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（380 文件）、`pytest -q cader-mcp/tests`（2,182 项）和 `cader-mcp smoke` 均通过。首次定向 Ruff 提示导入顺序与变量命名问题，修复后 `test_ruled_trial.py` 31 项通过。精简环境 `uv run --project cader-mcp --locked --offline pytest -q cader-mcp/tests --tb=short` 通过 394 项，跳过 253 项。
- [三批实印标样、一个完整诊断副本、两个新付费局部窗](2026-12-26-p329-ruled.md) 与本机离线复核分别计数。本轮未运行新的完整 Agent 交付。另见[短标注](2026-12-26-p329-short-content.md)、[小字预算](2026-12-26-p329-micro-budget.md)和[边界排序](2026-12-26-p329-prefix.md)的私有复验记录。

### P3.29 第十二轮 · 底线保护与新来源预测封存

- [#56](https://github.com/codesknight/Cader/issues/56) · `pnpm typecheck`、`pnpm test`（2,234 项）、`pnpm smoke` 和 `pnpm cader --help` 通过，未修改 CLI 行为。组件烟测不代表完整 Agent 或 CAD 验收。
- `uv run --project cader-mcp --no-sync` 执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（382 文件）、`pytest -q cader-mcp/tests`（2,208 项）、`cader-mcp smoke` 均通过。首次定向 Ruff 报导入顺序，已修复。加入三图联合复核后，`test_ruled_plate.py` 26 项全通过。精简环境 `uv run --project cader-mcp --locked --offline pytest -q cader-mcp/tests --tb=short` 通过 394 项，跳过 254 项。
- [显式 AutoCAD 复核](2026-12-26-p329-clearance.md) 在两个标样批次和一个独立整页工作副本实测。另做[同图重复证据](2026-12-26-p329-callout-reuse.md)、[14 页行窗回放](2026-12-26-p329-micro-lines.md)、[新来源登记](2026-12-26-p329-holdout-audit.md)、[成对组码配准](2026-12-26-p329-registration.md)和[四页离线预测与审核](2026-12-26-p329-new-inputs.md)。三页符合后续评分的几何条件。本轮未调用在线服务。

### P3.29 第十三轮 · 新工程计分、分辨率对照和同图复核

- [#56](https://github.com/codesknight/Cader/issues/56) · `pnpm typecheck`、`pnpm test`（2,254 项）、`pnpm smoke`、`pnpm cader --help` 通过。[同图三处对照](2026-12-26-p329-repeat-route.md) 的 CLI 中英文手册和帮助同步，旧回执及篡改反例另行核验。
- `uv lock --project cader-mcp --offline` 仅将已有 SciPy 锁定版本列入直接视觉依赖。`uv run --project cader-mcp --no-sync` 分别执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（388 文件）、`pytest -q cader-mcp/tests`（2,302 项）和 `cader-mcp smoke` 均通过。精简环境 `uv run --project cader-mcp --locked --offline pytest -q cader-mcp/tests --tb=short` 通过 438 项、跳过 263 项。
- [独立原生参照](2026-12-26-p329-visible-native.md) 和[三页首次计分](2026-12-26-p329-registered-score.md) 重算通过。[放大和限额补提](2026-12-26-p329-detail.md) 单列开发结果。另有[旧工程窗口归因](2026-12-26-p329-micro-rescue.md)和[一次独立 AutoCAD 标样实印](2026-12-26-p329-overlap.md)，回读 1,516 个 MTEXT 实体。没有调用外部模型或重测完整 DSH App。

### P3.29 第十四轮 · 线宽实测与重复位置复读

- [#56](https://github.com/codesknight/Cader/issues/56) · `pnpm typecheck`、`pnpm test`（2,254 项）、`pnpm smoke`、`pnpm cader --help` 均通过。未修改 CLI、模型权限或日常写入逻辑。
- `uv lock --project cader-mcp --offline` 将已有 pypdfium2 5.16.0 显式声明为 corpus 依赖。`uv run --project cader-mcp --no-sync` 分别执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（394 文件）、`pytest -q cader-mcp/tests`（2,357 项）和 `cader-mcp smoke` 通过。精简环境 `uv run --project cader-mcp --locked --offline pytest -q cader-mcp/tests --tb=short` 通过 438 项，跳过 265 项。新模块 55 项定向测试通过。修复 Ruff 报告的变量歧义、夹具长行及导入顺序。
- [三组线宽、限额合并和公共代码实测](2026-12-26-p329-vector-view.md)、[67 次复读与另三页匿名留出](2026-12-26-p329-paired-review.md)、[SHX 度量](2026-12-26-p329-glyph-check.md)、[旧页点划线和重复标注](2026-12-26-p329-note-check.md)均在本机验证。完整 Agent、真实 CAD 和新付费模型本轮未执行。

### P3.29 第十五轮 · 碎片组合与日常点划线复核

- [#56](https://github.com/codesknight/Cader/issues/56) · `pnpm typecheck`、`pnpm test`（2,287 项）、`pnpm smoke`、`pnpm cader --help` 通过。帮助、双语 CLI 手册与对话试写的只读点划线提示同步。四份有效附件通过，15 个篡改反例全部拒绝。
- 最终 `uv run --project cader-mcp --no-sync` 分别执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（399 文件）、`pytest -q cader-mcp/tests`（2,441 项）、`cader-mcp smoke` 通过。精简环境 `uv run --project cader-mcp --locked --offline pytest -q cader-mcp/tests --tb=short` 通过 491 项，跳过 284 项。新增宽框前一版通过 2,440 项，按最终复测记录。修复 Ruff 报告的变量歧义。
- `python -m pytest -q cader-mcp/tests/test_small_vector_view.py cader-mcp/tests/test_small_vector_groups.py --tb=short` 24 项通过。[真实 PDF 只读复跑与计数](2026-12-26-p329-vector-runs.md)、[独立盲测](2026-12-26-p329-fresh-score.md)、[点划线反例](2026-12-26-p329-dash-route.md)、[SHX 等形复核](2026-12-26-p329-false-agreement.md)均已记录。未调用外部模型、真实 AutoCAD 或完整 DSH 应用。原始日志在本机 `.cader/runs/p329-20261226/round15/`。

### P3.29 第十六轮 · 原笔宽短路径与同图单字

- [#56](https://github.com/codesknight/Cader/issues/56) · `pnpm typecheck`、`pnpm test`（2,320 项）、`pnpm smoke` 与 `pnpm cader --help` 通过。帮助及双语 CLI 文档已同步 `han_glyph`。5 份历史与现行附件通过，22 个篡改对照被拦截。
- `uv run --project cader-mcp --no-sync` 依次运行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（404 文件）、`pytest -q cader-mcp/tests`（2,537 项）、`cader-mcp smoke` 通过。精简环境 `uv run --project cader-mcp --locked --offline pytest -q cader-mcp/tests --tb=short` 通过 575 项，跳过 286 项。对 `test_small_stroke_review.py`、`test_small_vector_view.py` 两文件运行 `pytest -q --tb=short` 通过 22 项。
- [开发页实际 PDF 两路局部识别](2026-12-26-p329-stroke-review.md)经 `finalgrade16.py` 和 `tracefull16.py` 复算一致。[汉字和扰动对照](2026-12-26-p329-han-review.md)、[69 页同形字检查](2026-12-26-p329-shx-ambiguity.md)与[22 页实际字高核查](2026-12-26-p329-untouched.md)已记录。没有启动真实 CAD、付费模型或完整 Agent 交付。

### P3.29 第十七轮 · 片段组合与编号核对

- [#56](https://github.com/codesknight/Cader/issues/56) · `pnpm typecheck`、`pnpm test`（2,361 项）、`pnpm smoke` 与 `pnpm cader --help` 通过。双语 CLI 手册、帮助及日常试写同步记录只读争议字位。6 份新旧附件通过，33 个篡改反例均被拒绝。
- `uv run --project cader-mcp --no-sync` 依次运行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（408 文件）、`pytest -q cader-mcp/tests`（2,603 项）、`cader-mcp smoke` 通过。精简环境 `uv run --project cader-mcp --locked --offline pytest -q cader-mcp/tests --tb=short` 通过 618 项，跳过 299 项。定向 `python -m pytest -q cader-mcp/tests/test_small_run_review.py --tb=short` 11 项通过，已将两份新测试加入 CI。
- [真实 PDF 只读复放](2026-12-26-p329-run-review.md)的 `current17.py` 和 `gradecompare17.py` 重算后摘要分别为 `8be39fc19365` 和 `fdecdae66d1a`，与首次评分一致。[争议字位复验](2026-12-26-p329-code-review.md)、[局部 SHX 对照](2026-12-26-p329-local-shx.md)与[漏检核对](2026-12-26-p329-unseen.md)分别留档。没有调用外部模型、实际 AutoCAD 或完整 DSH 应用。

### P3.29 第十八轮 · 小字成分与斜线前缀

- [#56](https://github.com/codesknight/Cader/issues/56) · `pnpm typecheck`、`pnpm test`（2,361 项）、`pnpm smoke`、`pnpm cader --help` 通过。本轮未变更 CLI 或协议。
- `uv run --project cader-mcp --no-sync` 依次执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（412 文件）、`pytest -q cader-mcp/tests`（2,700 项）、`cader-mcp smoke` 通过。精简环境 `uv run --project cader-mcp --locked --offline pytest -q cader-mcp/tests --tb=short` 通过 659 项，跳过 332 项。新增数字 24 项和引线 73 项定向单测通过，均已加入 CI。
- 复算 [PDF 数字与 SHX 测试](2026-12-26-p329-digit-evidence.md)的 `grade18.py`、`joint18.py`、`synthgrade18.py`，摘要分别以 `e0e2fb23c1b3`、`ed2761da6561`、`e03d0ece0313` 开头，与首次封存一致。[旧页引线](2026-12-26-p329-note-transfer.md)、[真实 SHX 校准](2026-12-26-p329-local-calibration.md)、[40 个偏高整行](2026-12-26-p329-tall-paths.md)各自保留验证协议。未调用付费服务、真实 AutoCAD 或完整 DSH 交付。

### P3.29 第十九轮 · 字形核验与引线提示

- [#56](https://github.com/codesknight/Cader/issues/56) · `pnpm typecheck`、`pnpm test`（2,420 项）、`pnpm smoke`、`pnpm cader --help` 通过。引线复核行为同步了命令帮助和双语手册。[七份对话回执](2026-12-26-p329-leader-route.md)通过，48 组篡改均被拦截。
- `uv run --project cader-mcp --no-sync` 依次执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（414 文件）、`pytest -q cader-mcp/tests`（2,776 项）、`cader-mcp smoke` 通过。精简环境 `uv run --project cader-mcp --locked --offline pytest -q cader-mcp/tests --tb=short` 通过 703 项，跳过 333 项。新增 `test_small_digit_shapes.py` 定向 32 项通过并加入 CI。
- [字形实验](2026-12-26-p329-digit-shapes.md)对 20 种留出字体首次评分、同图共同误读和误判回溯分别以 `blindgrade19.py`、`counter19.py`、`fault19.py` 复算，摘要与首次锁定一致。[字形来源](2026-12-26-p329-font-holdout.md)和[三字符前缀证据](2026-12-26-p329-prefix-evidence.md)独立记录。本轮无新 OCR、实际 CAD、付费模型或完整 DSH 应用验收。

### P3.29 第二十轮 · 新增模板、逐行及逐页审计

- [#56](https://github.com/codesknight/Cader/issues/56) · `pnpm typecheck`、`pnpm test`（2,420 项）、`pnpm smoke`、`pnpm cader --help` 通过。
- `uv run --project cader-mcp --no-sync` 依次执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（416 文件）、`pytest -q cader-mcp/tests`（2,794 项）、`cader-mcp smoke` 通过。精简环境 `uv run --project cader-mcp --locked --offline pytest -q cader-mcp/tests --tb=short` 通过 703 项，跳过 334 项。新增 `test_small_digit_catalog.py` 定向 18 项通过，已加入 CI。
- [1,000 个字形初测、扰动和同图反例](2026-12-26-p329-digit-catalog.md)分别用 `grade20.py`、`gradeperturb20.py`、`screen20.py` 复算，摘要与封存一致。[2,481,500 对轮廓排重](2026-12-26-p329-font-extension.md)、[旧页逐行复核](2026-12-26-p329-dense-audit.md)及[工程来源审计](2026-12-26-p329-project-audit.md)各自独立复验。此轮未新增 OCR、真实 AutoCAD、外部模型或完整 DSH 交付。

### P3.29 收尾复验 · [#56](https://github.com/codesknight/Cader/issues/56)

- Windows，Node 24.9.0、pnpm 11.28.5、Python 3.11.15、uv 0.11.15。针对已推送的 [9cbec96](https://github.com/codesknight/Cader/commit/9cbec968fb0c71758be37220b06d071c4831a463)，受限进程首次 `pnpm test` 通过 2,337 项，失败 83 项，包含硬链接和符号链接的 `EPERM`。本机普通权限原样复跑 `pnpm typecheck`、`pnpm test`（2,420/2,420）、`pnpm smoke`、`pnpm cader --help` 全部通过。组件 smoke 明确未执行真实模型、真实 CAD 或完整 DSH 应用。
- `uv run --project cader-mcp --no-sync` 下的 `ruff check cader-mcp`、`ruff format --check cader-mcp`（416 文件）、`pytest -q cader-mcp/tests`（2,794 项）和 `cader-mcp smoke` 复跑通过。精简环境 `uv run --project cader-mcp --locked --offline pytest -q cader-mcp/tests --tb=short` 通过 703 项，跳过 334 项。
- 私有目录 `.cader/runs/p329-20261226/closeout/` 的 `receipts.py` 比对原图、批次、实印、DWG、试写副本与模型记录，9 份均一致，摘要前缀 `ae27e125aead`。`evidence.py` 按 [29 行封存数据](2026-12-26-p329-dense-audit.md)复算两路内容及位置，从早已保存的复开 PDF 提取打印页面，日常主图 PNG 与历史输出逐字节一致。本机对照 HTML 摘要前缀 `9bc151be2486`。
- `review-check.py` 最初在沙箱因 Chrome 启动管道失败中止，改用独立本机配置后首次获取 DOM 早于图片解码。等解码完成后，6 个筛选分别为 29、10、12、19、10、3 行，三份视图共 87 处均显示墨迹，逐行跳转、前后循环、空格显示和倍率切换均通过。图像只在本机查看，不随仓库分发。

### 2026-12-26 · [#57 工作档案](atlas/README.md)

- 执行 `node docs/development/atlas/build.mjs --verify`。首次四卷未齐时覆盖断言如期中止，成稿后通过。最终汇总 33 阶段、238 行指标、172 份记录、720 个分阶段证据引用、299 个文档相对链接，缺失和警告均为 0。索引快照含 143,241 个路径，包含测试夹具和历史副本，不代表真实执行次数。
- 1,887 个候选的 11,913 个文件引用通过路径检查。1,887 个原生分片、50 份输入和对应 DWG 及打印 PNG、4 组模型产物核对 SHA-256。16 批 × 50 页的逐图计数核对分母、总分、DXF、墨迹记录和计划位置。归档前另外核对 P3.4、P3.7、P3.8、P3.9 的 170 份 DWG 或 DXF 压缩包成员与原图或回执摘要。
- 本机隔离无头 Chrome 运行 `.cader/runs/atlas-20261226/check-ui.mjs shot`，首轮 24 项、扩展后 33 项通过。含 9 个栏目、关键词、中文专题、空结果、按行精确查找、50 图复开和 16 版本明细。已查看首页截图。
- 使用同级 `print.mjs` 打印 [简报](atlas/brief.html)，`pdfinfo` 核实 8 张 A4，`pdftoppm` 逐页渲染检查。第四页原底部留白不足，重新排版后各页内容与页脚最少相距 40 个浏览器像素。MiKTeX 的 `pdftotext` 曾提示本机临时数据库更名权限失败，改用 pdfplumber 核实中文、数据和 8 个页码。解析时有字体边框提示，渲染逐页可读。
- `pnpm typecheck` 和 `pnpm test` 通过 2,420 项。仓库变更限于开发文档和静态报告生成器，未更改 Harness、Python、产品命令或协议。此轮无付费工程模型、真实绘图或上游应用验收。

### 2026-12-26 · P3.30 [#32](https://github.com/codesknight/Cader/issues/32) 同源 DXF 目标图与独立网表

- `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp` 通过。格式检查覆盖 416 个文件。`uv run --project cader-mcp pytest -q cader-mcp/tests` 通过 2,802 项。
- `.cader/corpus-env/Scripts/python.exe -m pytest -q cader-mcp/tests/test_native_netcheck.py cader-mcp/tests/test_native_connections.py` 使用 ezdxf 1.4.4，通过 58 项，含 8 项新增测试。[故障分项](atlas/06-engineering.md)。原始输出在 `.cader/runs/p330-20261226/`。
- `pnpm typecheck` 通过。受限环境首次 `pnpm test` 2,337 通过、83 失败，含硬链接 EPERM。另在普通环境复核。未调用模型服务、真实 CAD、完整 DSH app 或训练。
- 普通本机环境使用 Node 24.9.0 与 pnpm 11.28.5 复跑 `pnpm typecheck` 和 `pnpm test`，类型检查通过，2,420 项测试通过，0 失败、0 跳过。原始记录为 `typecheck-local.log` 和 `node-local.log`。
- [29b565f 的 CI](https://github.com/codesknight/Cader/actions/runs/51911915505) 五项通过。执行 `node docs/development/atlas/build.mjs --verify`，34 阶段、242 项指标、305 条手册链接，缺失 0，警告 0。执行本机 `node .cader/runs/p330-20261226/check-ui.mjs`，沿用隔离无头 Chrome 脚本，更新阶段数并新增首页入口、P3.30 正文及四项指标检查，36 项通过。

### 2026-12-26 · P3.31 [#32](https://github.com/codesknight/Cader/issues/32) 设备识别与直段恢复

- Node 24.9.0、pnpm 11.28.5 普通本机环境运行 `pnpm typecheck` 通过，`pnpm test` 2,420 通过，0 失败、0 跳过。
- `uv run --project cader-mcp ruff check cader-mcp` 与 `uv run --project cader-mcp ruff format --check cader-mcp` 通过，格式覆盖 419 文件。`uv run --project cader-mcp pytest -q cader-mcp/tests` 2,824 项通过。
- `.cader/corpus-env/Scripts/python.exe -m pytest -q cader-mcp/tests/test_native_spans.py cader-mcp/tests/test_native_connections.py cader-mcp/tests/test_native_netcheck.py` 80 项通过，含 22 项新增测试。独立网表为合成夹具，覆盖误接、漏接、共用端点、歧义及逆操作。
- 本机 `.cader/runs/p331-20261226/` 使用上述 corpus Python 依次运行 cohort.py、extra.py、identify.py、final.py、final-summary.py，另用 audit.py 独立回读上一轮 checked 副本。最终 19/22 恢复，19 次局部接触一致且回滚可复开。未调用外部模型、OCR、实际 CAD 或完整 DSH app。[样本口径与证据](2026-12-26-p331.md)。
- [90c4c49 的 CI](https://github.com/codesknight/Cader/actions/runs/51916735340) 五项通过。`node docs/development/atlas/build.mjs --verify` 核实 35 阶段、247 项指标、308 条手册链接，无缺失或警告。`node .cader/runs/p331-20261226/check-ui.mjs` 使用隔离无头 Chrome，36 项通过，含 P3.31 入口和 5 项新增指标。

### 2026-12-26 · P3.32 [#32](https://github.com/codesknight/Cader/issues/32) 设备类别

- Node 24.9.0、pnpm 11.28.5 执行 `pnpm typecheck` 及 `pnpm test` 通过，2,420 项。执行 `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp` 通过，421 文件。`uv run --project cader-mcp pytest -q cader-mcp/tests` 2,833 通过。
- `.cader/corpus-env/Scripts/python.exe -m pytest -q cader-mcp/tests/test_native_equipment.py cader-mcp/tests/test_native_spans.py cader-mcp/tests/test_native_netcheck.py cader-mcp/tests/test_native_connections.py` 89 通过。CI 的 corpus 任务加入合成设备测试。
- 用上述 corpus Python 在仓库根执行 `.cader/runs/p332-20261226/` 下 inventory.py、resume.py、collect2.py、eval3.py、freeze.py。原始记录、已冻结输出及摘要仅在本机。[评估范围与结果](atlas/06-engineering.md)。

## 2026-12-26 · P3.33 分支试验 [#32](https://github.com/codesknight/Cader/issues/32)

- Node 24.9.0 / pnpm 11.28.5。执行 `pnpm typecheck`、`pnpm test`，通过 2,420。执行 `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`，通过 2,851。语料环境聚焦设备、直连、网表、连接与分支共 107 项通过，新增 18 项纳入两系统 corpus CI。
- 本机 `.cader/runs/p333-20261226/` 下用 corpus Python 执行 `alltee.py dev finaldev`、`alltee.py held finalheld`、`levels.py finaldev finalheld`，分母 411 + 173。首次结果 13 + 56，改规则后 13 + 90，454 处对照零候选。首次留出结果已用于开发。
- `reopen.py`、`summary.py` 在原图 SHA-256 约束下，检查每个案例的 ZIP 完整性、记录摘要、同一目标、附加变更及撤销后指纹。详见[工程图档案](atlas/06-engineering.md)。仅本机 DXF 注入，未执行真实模型、AutoCAD、DSH 或实际工程网表验收。

- 本机执行 `node docs/development/atlas/build.mjs --verify` 及隔离浏览器 `check-ui.mjs`，37 阶段、257 指标，缺失 0、警告 0，界面 36 项通过。

## 2026-12-26 · P3.34 网表约束修复 [#32](https://github.com/codesknight/Cader/issues/32)

- `pnpm typecheck`、`pnpm test` 通过 2,422 项，`pnpm smoke` 与 `uv run --project cader-mcp cader-mcp smoke` 通过，均为组件检查。执行 `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`，通过 2,876。聚焦语料环境 156 通过、1 个模块跳过，项目环境同组 174 项通过。新增 Python 25 项、Node 2 项。帮助已核对三处说明。
- 本机 `.cader/runs/p334-20261226/` 的 fixtures.py、transformed.py 自建四张图。运行 `pnpm cader drawing --input <dxf> --network <net> --repair-branch 0.5 --permissions workspace-write` 通过。用 `pnpm live-smoke --engineering <dxf> --authorize-write --network <net> --repair-branch 0.5 --save-dwg` 对两张图另存、复开。
- 先用 `pnpm live-smoke --engineering <dxf> --authorize-write --save-dwg` 建带缺口的 DWG，网表摘要改绑该 DWG。执行 `pnpm live-smoke --engineering <dwg> --authorize-write --network <net> --repair-branch <limit>`，直线与反向多段线上限 0.5，横向与斜向 0.6。用相同入口对结果 DWG 传 `--edits <dwg-save/rollback.json>`。每例读取原生数据库对照三个位号、主干与分支端点和导线句柄。后两例在新增写前一致性检查后执行。
- `cli-negative.py` 验证八项 CLI 拒绝。真实 DWG 用错误网表调用一次，退出 1，无另存目录、目标 DXF 或成功清单。用 `rotation-oracle.py` 核对同一回执和四组数据库。真实模型、完整 DSH、现场工程验收未执行。

- `node docs/development/atlas/build.mjs --verify` 与隔离浏览器 `check-ui.mjs` 通过。38 阶段、262 指标、无缺失或警告，36 项界面检查通过。

## 2026-12-26 · P3.35 图像设备和接点 [#32](https://github.com/codesknight/Cader/issues/32)

- `pnpm typecheck` 和 `pnpm test` 通过 2,422 项。执行 `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`，通过 2,897 项。端口、工程和语义聚焦 31 项通过。
- 使用项目 Python 执行 `-m cader_mcp.sheet_benchmark predict <P1> <out> --workers 3` 与 `-m cader_mcp.sheet_benchmark score <P1> <out>`，记录 base、trial1、trial2、trial3、final。逐项核对 50 张原有图。差异检查首版保留旧原型下标导致单项计分越界，移除该引用后重算边框，不改变预测。
- 本机 `.cader/runs/p335-20261226/`。用 board.py 生成三个输入与独立坐标、分组。运行 `pnpm live-smoke --chat-redraw <png> --authorize-write` 两次，alpha 改前 12,089 token、改后 12,173 token。均为真实模型和 AutoCAD，未通过质量验收。另加 `--local-only` 实测 alpha、beta、gamma，gamma 修正后再测。用 `pnpm live-smoke --engineering <结果 DWG> --authorize-write` 独立导出 5 份数据库。执行 score.py、audit.py、gaps.py、seams.py，原生几何与打印指标分列。没有完整 DSH app profile 或现场网表验收。

- `node docs/development/atlas/build.mjs --verify` 和隔离浏览器 `check-ui.mjs` 验证 39 阶段、267 指标，缺失与警告均为 0，界面 36 项通过。

## 2026-12-26 · P3.36 中心线与端点 [#32](https://github.com/codesknight/Cader/issues/32)

- 执行 `pnpm typecheck`、`pnpm test` 通过 2,422 项，`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests` 通过 2,926 项，聚焦 60 项。新增 29 项含六组 PNG 至 DXF 读回，纳入 vision CI。
- 私有 `.cader/runs/p336-20261226/`，`benchmark.py real2 50`、`benchmark.py real3 50`。固定 P3.35 的 50 张图预测与 P3.4 标签。仅切换对齐步骤，在临时目录分别执行完整语义重绘和 DXF 独立复开，留两份统计及摘要。real2 精确 2,368 处，双向核实后 real3 为 2,422 处。执行 `judge.py real3` 复算变动。
- `pnpm live-smoke --chat-redraw <png> --authorize-write --local-only` 复测先前三组和新建断口样本。新增竖向完整样本去掉 `--local-only`，规划 5,547、评审 6,570 token。每例用 `pnpm live-smoke --engineering <输出 DWG> --authorize-write` 独立读取。执行 native.py、audit.py、gaps.py 和 status.py。三组旧图使用双向端点保护前的代码，更新后重跑 DXF 仍为 48/48。真实 CAD 样本均先于新增 DXF 读回断言，未做完整 DSH app profile 验收。

- 增加复开断言后再以 `verify.py` 复跑 50 个重绘，50/50 通过，2,337 个修改端点全部在块内外找到。与独立坐标集比较有一处目标原本已有其他线端覆盖，因此净新增 2,336 处。两轮的实体接触集合、覆盖与拓扑计数完全相同。

- 本机 `node docs/development/atlas/build.mjs --verify` 验证 40 个阶段、272 项指标，缺失和警告为零。隔离浏览器 `check-ui.mjs` 36 项通过。

## 2026-12-26 · P3.37 端子修复 [#32](https://github.com/codesknight/Cader/issues/32)

- 运行 `pnpm typecheck`、`pnpm test`，2,423 项通过。执行 `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp` 和 `uv run --project cader-mcp pytest -q cader-mcp/tests`，2,958 项通过，相关模块 230 项通过。其中 28 项端子用例和 4 项 INSERT 角度用例为新增。运行 `pnpm smoke` 和 `uv run --project cader-mcp cader-mcp smoke`，离线冒烟均通过。
- `pnpm cader drawing --input <dxf> --network <net> --repair-terminal 0.5 --permissions workspace-write` 成功，复测分支与端子模式成功，混用退出 2。核对 CLI 帮助及两份手册。
- 本机 `.cader/runs/p337-20261226/`，examples.py 自建工作图。先执行 `pnpm live-smoke --engineering <dxf> --authorize-write --save-dwg`，绑定 DWG 新摘要，再执行 `pnpm live-smoke --engineering <dwg> --authorize-write --network <net> --repair-terminal 0.6`，用 `--edits <dwg-save/rollback.json>` 对修复结果回滚。audit37.py 用独立坐标、原生句柄及各阶段数据库核实。每个样本均由真实 AutoCAD 处理。实机后加强对轻微离面及端口对排序的检查，项目全套用例复测。未调用真实模型或完整 DSH app profile。

- 本机 `node docs/development/atlas/build.mjs --verify` 和隔离浏览器 `check-ui.mjs` 验证 41 个阶段、277 项指标，无缺失或警告，界面 36 项通过。

## 2026-12-26 · P3.38 多段线端子 [#32](https://github.com/codesknight/Cader/issues/32)

- `pnpm typecheck`、`pnpm test` 通过 2,423 项。执行 `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp` 和 `uv run --project cader-mcp pytest -q cader-mcp/tests`，通过 2,976 项。相关模块 248 项，端子模块 46 项，其中新增 18 项覆盖相邻段、旋转、反向、闭合、弧段、零长及内部歧义。
- 私有 `.cader/runs/p338-20261226/` 中执行 census.py、probe.py、`coupons.py base 2`、`coupons.py base 50`、`coupons.py poly 50`、`compare.py poly`。相同 688 个试验编号。每例保持原图摘要检查，局部工作图缩短 5%，延伸上限 250 且限制在现长四分之一内，容差 0.00001。成功例均复开 DXF、比较预期端点、确认单项网表纠错并回滚。
- native-examples.py 预选新增范围的每张图首个可用实例。用 `pnpm live-smoke --engineering <局部 DXF> --authorize-write --save-dwg` 另存，按新 DWG 摘要重新绑定试验网表。用 `pnpm live-smoke --engineering <DWG> --authorize-write --network <网表> --repair-terminal 250` 修正再以 `--edits <逆补丁>` 回滚。audit38.py 独立核对三阶段数据库，七组全部通过。未调用真实模型、完整 DSH，未在原始项目图上自动决定接线。

- 本机 `node docs/development/atlas/build.mjs --verify` 无缺失和警告，42 阶段、282 项指标。隔离浏览器 `check-ui.mjs` 36 项通过。

## 2026-12-26 · P3.39 多网络样图

- 按 [生成步骤](../../benchmark/README.md) 产生 5 组自建样图及原始摘要。两条单故障路径、6 次正常图或多故障或短接拒绝、两类错模式及错版本组合共 10 项通过。已加入 CI 的 corpus 组。
- `pnpm typecheck` 退出 0，`pnpm test` 2423 通过。运行 `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`，检查通过，2986 项通过。生成器单独 ruff format 和 check 通过。原生读改与样图合测 258 项通过。
- 对 branch、terminal 各用 `pnpm live-smoke --engineering <自建文件> --authorize-write`，依次加 `--save-dwg`、`--network <故障版网表> --repair-branch 7` 或 `--repair-terminal 7`、`--network <修复版网表>`、`--edits <DWG逆补丁>`。8 次成功。独立复算证据见 [阶段表](atlas/06-engineering.md)。未调用模型。

## 2026-12-26 · P3.40 原生校样

- `pnpm typecheck`、`pnpm test` 通过，2425 项。单跑 `node --test tests/unit/native-proof.test.ts` 覆盖窗口限制与 PDF 绑定。核对 `node apps/cli/dist/index.js --help` 的两处命令。运行 `pnpm smoke`、`uv run --project cader-mcp cader-mcp smoke` 退出 0。前者为组件检查，未验证完整 DSH 应用。
- `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp` 通过，`uv run --project cader-mcp pytest -q cader-mcp/tests` 3011 通过。原生专项 283 项。覆盖拒绝无效窗口、改图冲突、错误网表、非 CTB、空白、多页、纸幅、色彩异常，样图差分含断口、区外、回滚负例。
- 按 [复现步骤](../../benchmark/README.md) 执行 `pnpm live-smoke --engineering <样图.dwg> --authorize-write --proof-window 0,0,420,297 --proof-monochrome`，两份修复图另外提供各自的 `--network`。另试默认彩色和 `--proof-window -2,-1,230,299 --proof-monochrome`。最终版 8 次实机出图成功。早期彩色校样另行保留，不合并计数。
- `uv run --project cader-mcp ruff check benchmark/check_repair_plots.py` 通过。以项目虚拟环境运行 `python benchmark/check_repair_plots.py .cader/runs/p339-20261226/delivery`，51 个截面均检出墨迹，六份 PDF 摘要及统计保存在本机。P3.39 曾因 HTTPS 连接重置未推送，普通推送重试后 [5 项 CI 全通过](https://github.com/codesknight/Cader/actions/runs/51940839122)。

## 2026-12-26 · P3.41 局部校样开发回放

- 在七组原生回执内核对摘要后，对每个 DWG 执行 `pnpm live-smoke --engineering <版本.dwg> --authorize-write --proof-window <范围> --proof-monochrome`。按原导线中心、长边和短边预定范围，按纸幅适配再乘 1.24 留边。共 21 次横纵出图成功。
- 以 216 dpi 核对，允许修改区为原断口在纸上的范围外扩 0.75 mm，独立统计撤销与原始全窗口差异。断口两端各排除 1 mm，中心线左右各检查 0.5 mm。七组各 127 个截面，修复前有墨迹 2/889，修复后 889/889。第七组另对去掉两个试验位号的副本执行 `--save-dwg` 及同一出图流程，原断口未变，残留笔画消失。
- 本阶段没有产品代码变更。沿用 [P3.40 的 5 项 CI](https://github.com/codesknight/Cader/actions/runs/51942312948)，另跑本机独立检查及 `node docs/development/atlas/build.mjs --verify`。原始复核脚本和结果只存本机。

## 2026-12-26 · P3.42 设备、独立网表和整批端点修复

- `pnpm typecheck` 退出 0，`pnpm test` 2427 通过。另跑 `node --test tests/unit/multiple-repair.test.ts` 2 项通过。核对 `node apps/cli/dist/index.js --help` 及 [双语示例](../cli/README.zh-CN.md)。`pnpm smoke`、`uv run --project cader-mcp cader-mcp smoke` 通过。未运行完整 DSH 应用或付费模型。
- `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp` 通过。两项脚本另以相同 ruff 命令检查。运行 `uv run --project cader-mcp pytest -q cader-mcp/tests` 3033 项通过，原生专项 305 项通过，其中样图 34 项。覆盖独立参考、错类别、同族、镜像待复核、冲突、同网多断、2/4/8 项修复、9 项拒绝、相交端点与篡改逆补丁。
- 按 [样图说明](../../benchmark/README.md) 使用 `uv run --project cader-mcp --locked --group corpus python` 生成样图并单独导出目录，轮廓数组相同。真实 CLI 仅验网退出 1，定位两个断网、六对缺失。加 `--repair-multiple 7` 退出 0，改 2 个端点。交叉误接退出 1，识别两网合并、四对误接。
- `pnpm live-smoke --engineering <文件> --authorize-write` 配合 `--save-dwg`、`--network <绑定网表> --repair-multiple 7`、`--edits <逆补丁>` 和 `--proof-window 0,0,420,297 --proof-monochrome` 在自建图运行 6 次。7 组真实来源局部件组合图采用上限 250，另存、修复、验网、撤销共 4 次。10 次实机通过。独立脚本从各自复开库重算连接。P3.39 两份单处变化掩模的并集与本次变化逐像素相同。七组组合检查未做整图打印验收。
- 本机 `.cader/runs/p342-20261226/` 保留测试日志、原始脚本与三态结果。局部件重排并复用，按 7 个来源报告，不能当作 22 个新工程。

## 2026-12-26 · P3.43 同网多处断线

- `pnpm typecheck` 通过，`pnpm test` 2428 通过，`node --test tests/unit/multiple-repair.test.ts` 3 通过。 `pnpm smoke` 与 `uv run --project cader-mcp cader-mcp smoke` 退出 0，覆盖组件与协议。未运行真实模型或完整 DSH app profile。
- `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp` 通过。对 benchmark 的 make_repair_demo、walrus_sheet、walrus_cad 也做了 Ruff 检查及格式核验。 `uv run --project cader-mcp pytest -q cader-mcp/tests` 3043 通过，专项组合 315 通过。
- `pnpm cader drawing --help` 退出 2，使用根 `pnpm cader --help` 退出 0 并显示新边界。[手册](../cli/README.zh-CN.md) 的 same-net 样图不带修复退出 1，加 `--repair-multiple 7` 退出 0。真实 `pnpm live-smoke --engineering` 使用 `--authorize-write`，另存 DWG 后按新摘要绑定网表，修复和撤销各复开，三次 A3 校样 216 dpi 改变 462 像素，范围外及撤销差分均 0。
- [固定版本复现命令](../../benchmark/README.md) 中 `walrus_sheet.py --matrix` 在同一工程精确恢复 42/49，拒绝 7，交换分网、移除清单项均拒绝。另一次 VIN+ 双断线试验用 `walrus_cad.py` 投影与绑定，真实 AutoCAD 另存、按编辑表绘改、按 rollback 撤销及三次打印均成功。三次 `--check-copy` 匹配全部导线。432 dpi 两处差分各 39 和 30 像素，区域外 0，撤销 0。详见 [阶段档案](atlas/06-engineering.md)。

## 2026-12-26 · P3.44 原生接点和混合故障

- `pnpm typecheck` 通过，`pnpm test` 2429 通过，`node --test tests/unit/multiple-repair.test.ts` 4 通过。`pnpm smoke`、`uv run --project cader-mcp cader-mcp smoke` 退出 0。未测真实模型与完整 DSH app profile。
- `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp` 通过，`uv run --project cader-mcp pytest -q cader-mcp/tests` 3057 通过。单跑 test_repair_demo.py 52 通过，test_schematic_joint.py 6 通过。三份 benchmark 入口通过 Ruff 检查。
- `pnpm cader --help` 退出 0。[手册](../cli/README.zh-CN.md) 的 joint 与 mixed 执行结果分别为 0、1。mixed 留下 2 条桥线和 1 个跨网接点，未输出修改图。实机 `pnpm live-smoke --engineering` 带 `--authorize-write`，在自建图先 `--save-dwg`，将网表绑定到新摘要后 `--repair-multiple 7`，再按 `--edits` 使用 DWG 逆补丁。三版均执行 `--proof-window 0,0,420,297 --proof-monochrome`。独立比较复开线段、端口、块、实体和 A3 校样，16 → 19 → 16 对，74 个模型空间对象仅 2 个改变。216 dpi 差分 393 像素，区外与撤销差分均 0。另对 18 份现场候选副本执行无编辑的实机读取，其中 1 份被外部依赖检查拦截。
- 按 [公开工程复现命令](../../benchmark/README.md) 运行 walrus_sheet.py --matrix 与 eagle_holdout.py 两组。49 个原输入摘要一致，7 例旧拒绝全部恢复。第一批 4 张基线初次全拒，回放 179/179。第二批冻结首测 3/5 张进入试验，28/30 精确恢复。揭盲后复测 5/5 张进入，198/200 恢复，原 3 张的结果未变。复测不计入盲测。[阶段证据](atlas/06-engineering.md)。

## 2026-12-27 · P3.45 路径追踪与引脚复核

- `pnpm typecheck`、`pnpm test` 2429 项、`pnpm smoke` 和 `uv run --project cader-mcp cader-mcp smoke` 通过。未运行真实模型和完整 DSH app profile。
- `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests` 3073 通过。test_contact_chains.py 14 项和 test_schematic_joint.py 8 项单跑通过。4 个相关 benchmark 文件 Ruff 检查通过。
- `pnpm cader --help` 退出 0。按 CLI 手册运行 `pnpm cader drawing` 的 chains 示例退出 1，诊断文件有 6 对漏接、7 对误接、两条 chain 和一处 contact。真实 AutoCAD 用 `pnpm live-smoke --engineering <隔离副本> --authorize-write` 不带编辑选项读取 9 份，7 份通过。未把读入当作工程验收。
- [公开图命令](../../benchmark/README.md) 的 walrus_sheet.py --matrix 49/49，eagle_holdout.py 第一批 179/179，--holdout 复测 199/200，均为已揭盲回放。eagle_campaign.py --sizes 2 3 4 --sample 5 正常结束，枚举结果另记。

## 2026-12-27 · P3.46 清册回放与多段 DWG 拒绝验证

按 [离线说明](../../benchmark/README.md) 以本地清册结构测试比对器。运行 `uv run --project cader-mcp pytest -q cader-mcp/tests/test_cable_schedule.py` 10 通过。Ruff 检查及格式核对通过，`uv run --project cader-mcp pytest -q cader-mcp/tests` 3083 通过。按同一流程读取 7 组实机及存档 DXF。2 组有表，单值记录 44 加 1 行按序一致。其余 5 组未提取表格，不能推断原图无清册。外部 CSV 匹配和错误输入使用合成记录。

P3.45 追加实机 `pnpm live-smoke --engineering` 带 `--authorize-write` 在自建 chains 图先另存和校样，按实际 DWG 摘要绑定设计后执行 `--network` 与 `--repair-multiple 7`。退出 1，原件摘要一致，诊断 6 对漏接、7 对误接，未输出修改图。

## 2026-12-27 · P3.47 · #32

- `pnpm typecheck`、`pnpm test`（2,430）、`pnpm smoke`、`pnpm cader --help` 通过。首次加入圆心对账后实际 CLI 拒绝，修复后按手册的 `three-arm.dxf` 和配套 JSON 执行 `--repair-multiple 7 --permissions workspace-write` 成功。
- `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp` 和四个相关 benchmark 脚本的 Ruff 均通过。`uv run --project cader-mcp pytest -q cader-mcp/tests` 3,099 通过，`uv run --project cader-mcp cader-mcp smoke` 退出 0。
- 用生成器的三路样图执行 `pnpm live-smoke --engineering <源> --authorize-write`，首次用 `--save-dwg`，再用绑定原生摘要的 `--network <设计> --repair-multiple 7`，最后 `--edits <dwg-save/rollback.json>`。三版分别用 `--proof-window 0,0,420,297 --proof-monochrome` 真实打印复开。接通 16 → 19 → 16 对，零误接。216 dpi 像素变化 584，区域外 0，撤销差异 0。最终 TS 核验器重读 DXF 和 DWG 两份回执均为 3 项。自建图，无模型。
- `uv run --project cader-mcp --locked --group corpus python benchmark/eagle_campaign.py <Walrus> <公开板图根> <新报告> --sizes 2 3 4 --all` 在 P3.45 的三档分别恢复 1,974/1,999、13,438/13,623、66,750/68,022。P3.47 加入规模 5 重跑，前两档分别为 1,974 和 13,455。按工程、故障注入明细、损坏文件摘要逐行核对。已有项目回放，不是新盲测。
- 本机证据 `.cader/runs/p347-20261227/` 下的 `node2.log`、`python.log`、`three-cli.log`、`three-cli2.log`、`integrated/`、`proof.log`、`rechecked.log` 和 `compare3.log`。

- `node docs/development/atlas/build.mjs --verify` 通过，51 阶段、333 指标，缺失与告警均为 0。离线页面 36 项检查通过。

## 2026-12-27 · P3.48 · #32

- 1f5b856 首轮按冻结摘要调用 `eagle_holdout.measure`，2/4 张原理图通过。P3.48 用 `uv run --project cader-mcp --locked --group corpus python benchmark/eagle_holdout.py <输入> <报告> --sparkfun` 复测 4/4，185 个分网焊盘，473 对连接符合板图，71/71 组双断线恢复。另用默认组和 `--holdout` 验证 179/179、199/200，原重叠拒绝保留。旧版十张图的 `eagle_campaign.py --sizes 2 3 4 --sample 5` 完成，无错误接受。
- 同环境 `python benchmark/eagle_disagreements.py <输入> <新报告>` 四图分别为 764、1,022、936、1,005 组，合计 3,727。每组同时有缺失及多余端子对，全部吻合预期，写入许可为零。组合数按跨网焊盘对计，每对选择一个双断线版本，不是所有端点与焊盘变体的笛卡尔积。
- `pnpm typecheck`、`pnpm test` 2,430 通过。首次 `uv run --project cader-mcp ruff check cader-mcp` 提示测试 XML 行过长，已换行，复跑及 Ruff 格式检查通过。涉及的五份 benchmark 脚本 Ruff 通过。`uv run --project cader-mcp pytest -q cader-mcp/tests` 3,112 通过，换行后单独复验 11 项通过。Python MCP smoke 退出 0。无模型与 AutoCAD 调用。
- 本机证据复用 `.cader/runs/p347-20261227/` 下的 `holdout/`、`first.log`、`dup.log`、`sparkfun.json` 和 `disagree.jsonl`。

- `node docs/development/atlas/build.mjs --verify` 核验 52 个阶段、339 项指标，缺失与告警 0，离线交互 36 项通过。

## 2026-12-27 · P3.49 · #32

- 按 [跨工程 DWG 副本复核](../../benchmark/README.md) 对 bme680、tmp102、tmp117 和 q280 运行 `eagle_projection.py` 投影、`--bind` 与 `--check`。实机用 `pnpm live-smoke --engineering <图> --authorize-write` 分别配 `--save-dwg`、`--edits <计划或逆计划>` 和 `--proof-window "-12,-4,261,189" --proof-monochrome`。以每个新 DWG 的摘要及回读为依据。四图每版各一次实机打印，输入未改。原三轮资料分置于 `.cader/runs/p347-20261227/` 下的 `projections`、`readable`、`checked`。保留 TMP102 初次拒绝。
- 最终版四图端子对由 116、79、81、101 分别恢复至 154、97、99、123，撤销后回到初始值。216 dpi 栅格差分别有 54、52、55、37 个变化像素，端点变化包围框外扩 0.35 图纸单位后，框外像素差和撤销像素差均为 0。对照模型空间、块内图元和位号属性，每图的变化对象仅限预期的四条线。不是现场验收。
- P3.47 对 P3.45 逐案比对两至四处断线，摘要、工程、注入明细均一致，恢复 82,448/83,644，1,196 拒绝，旧成功变失败 0。见 `compare4.log`。
- `pnpm typecheck`、`pnpm test` 2,430 通过。初次 benchmark Ruff 导入顺序提示已修复，7 个相关脚本及 `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp` 通过。投影专项 28 项、`uv run --project cader-mcp pytest -q cader-mcp/tests` 3,140 通过，Python MCP smoke 退出 0。无付费模型。

- `node docs/development/atlas/build.mjs --verify` 核验 53 个阶段、345 项指标，缺失与告警 0，离线交互 36 项通过。

### P3.49 · 两种依赖环境

首次 [CI](https://github.com/codesknight/Cader/actions/runs/51989573714) Python 失败，保留结果。隔离 uv 缓存缺少 Ruff，默认缓存沙箱写入被拒。使用原生缓存与新 UV_PROJECT_ENVIRONMENT 运行 `uv sync --project cader-mcp --locked`，确认无 ezdxf 后 `uv run --project cader-mcp pytest -q cader-mcp/tests` 725 通过、353 跳过。另 `uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_projection.py` 28 项全过。含 CAD 库的原环境全量 3,140 项通过，Ruff 检查与格式、Python MCP smoke、`pnpm typecheck`、`pnpm test` 2,430 项通过。

## 2026-12-27 · P3.50 · #32

- `uv run --project cader-mcp --locked --group corpus python benchmark/eagle_audit.py` 分别使用 `--walrus` 和 `--sparkfun` 核对旧十图 2 至 5 处、新四图 2 至 6 处的 `--all` 报告。检查输入损坏摘要、网络数、去重和组合总数。另复核十图 2 至 4 处 `--sample 5` 的 150 条记录。核对器不重做求解，求解器在运行时断言编辑集及原始字节完全相同。
- `pnpm cader --help` 通过。按手册用新建 fork.dxf 和配套网表执行 `pnpm cader drawing --input <副本> --network <网表> --repair-multiple 7 --permissions workspace-write`，预期退出 1。用 `pnpm live-smoke --engineering <输入> --authorize-write` 对自建图 `--save-dwg`，真实 DWG 用 `--proof-window 0,0,420,297 --proof-monochrome` 打印。按复制件摘要重绑网表，实机多故障模式亦退出 1。分叉 (135,151) 分别经 1、1、3 根导线至三个网络，漏 5 对、多 24 对，输入摘要未变，无修改产物。最终核验器按真实校样的复开 DXF 对比 chains 与 fork 全部诊断分组、问题与数量，保持一致。
- 真实几何试验使用私有 `forkstress.py`、`forkstress2.py` 前后回放，人工布置三个端口，按原向、逆序、旋转缩放平移、三端同网、第二臂开断、两端同网六个条件检查。独立筛选 `forkcross2.py` 使用端点与其他线段间的面积和夹角计算距离，并检查新增点重合。原图和开断版均无额外触点的 11,712 个片段，70,272 个条件通过，其中 154 个未中分。额外触点组内 2,364 个开断变体未达到孤立路径的预期，保留为限制。原始 7,128 个多段片段复跑六变体共 42,768 项通过。
- `pnpm typecheck`、`pnpm test` 2,430、`pnpm smoke` 通过。分叉专项 27 项、核对及配套输入专项 12 项通过。最终 `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、8 个相关 benchmark 脚本 Ruff、`uv run --project cader-mcp pytest -q cader-mcp/tests` 3,154 项、Python MCP smoke 均通过。无真实模型调用。
- 证据位于 `.cader/runs/p347-20261227/` 下的 `old2to5.log`、`new2to6.log`、`local50.log`、`forkcross2.log`、`fork/log.txt`、`fork/readback-final.log` 及 `fork/final-*.log`。

- `node docs/development/atlas/build.mjs --verify` 核验 54 阶段、351 项指标，缺失与告警 0，离线交互 36 项通过。

## 2026-12-27 · P3.51 · #32

- 用 `uv run --project cader-mcp --locked --group corpus python benchmark/eagle_disagreements.py` 分别复核 SparkFun 与 `--walrus` 十图，另用 `--inventory` 检查器件反例。两版输出逐行核对冲突端子、断线位置及输入摘要，465 组保留局部通断，未把无法判定的关系计为已验证。
- 用 [评测说明](../../benchmark/README.md) 中的 `eagle_campaign.py` 和 `eagle_audit.py` 核验实际覆盖与文件摘要。旧十图 2 至 5 处全量、6 至 8 处每档每图最多 10,000 组，四张 SparkFun 2 至 8 处全部枚举。按网络数和规模累计 926,971 组，原规则精确恢复 826,713 组，拒绝 100,258 组，未观察到错误接受。
- 本地 `distance51.py 380` 在每图的 2、4、6、8 处各按固定种子取最多 380 组，15,573 组在基准、半长、1.25 倍及交替 0.25/1.5 倍下各恢复 13,147 组、拒绝 2,426 组，无结论翻转。0.61 mm 越界拒绝 15,077 组，496 组无线段满足长度条件。该试验在新规则前执行。
- 本地 `profile52.py`、`retry52.py`、`confirm51.py` 选择历史三臂拒绝组合，核对新规则逐字节恢复、逆编辑、原输入 SHA-256 和长度对照。新增 2,447 组精确恢复。只统计原拒绝项，禁止相加声称新规则全量通过。
- `pnpm typecheck`、`pnpm test` 2,430 项、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests` 3,172 项、`uv run --project cader-mcp cader-mcp smoke` 通过。9 个评测脚本按 `ruff check --config cader-mcp/pyproject.toml` 和默认格式检查通过。单独在根目录按默认 lint 规则检查还提示既有及新增 `dict()` 风格问题。无付费模型调用。
- 原始记录保存在 `.cader/runs/p347-20261227/` 的 `mixed-audit.log`、`invstats51.log`、`measure51.log`、`distsum.log`、`confirm51.log`、`fork-extra.log`、`contours/validate.log`、`contours/recheck/`。

- 通过 `benchmark/eagle_projection.py`、`pnpm live-smoke --engineering`、`--save-dwg`、`--edits`、回读 `--check` 和 `--proof-window "-12,-4,261,189" --proof-monochrome` 核对四图及新增 bme680-joint。后者复开核对 4,080 个对象，4 个端点改动，53 个差异像素全部位于窗口内，撤销差异零。证据在 `.cader/runs/p347-20261227/contours/bme680-joint/proof.log`。新增投影选项后复跑 `uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_schematic_joint.py cader-mcp/tests/test_eagle_projection.py cader-mcp/tests/test_eagle_holdout.py` 69 项通过。
- `node docs/development/atlas/build.mjs --verify` 55 个阶段、357 项指标，缺失和告警为零。档案离线交互 36 项通过。

- 本地六个可切换案例在 1440、950、390 像素宽度下的离线 Chromium 交互各 556 项通过。压缩包共 71 个文件，20 份 DWG 和对应 PDF，23 项端点编辑逐项核对逆操作。SHA-256 清单与 ZIP 解码回读一致。另含两种拒绝修复的故障图，已计入 20 份。

## 2026-12-27 · 下一阶段规划核验 · #32

[方案](2026-12-27-next-engineering.md) 的 4 个阶段标题、9 条本地链接和来自路线、日报的 2 条入口均经路径检查。用 P3.51 汇总记录复核单网分母及 Qwiic BME280 失败组数。`node docs/development/atlas/build.mjs --verify` 核对 55 个已记录阶段、357 项指标，零缺失、零告警。规划阶段未计入已完成阶段。`pnpm typecheck`、`pnpm test` 2,430 项通过。仅修改文档，未执行新盲测、Python 改动、实机写入或付费模型试验。

## 2026-12-27 · P3.52 · #32

- 本机只读扫描授权资料和 ZIP。DWG 摘要与 17 个原件路径一致。213 项表格按内容去重后可读 173 份，另 1 个临时锁文件。用 `benchmark/field_evidence.py` 的 `assess` 核验 9 个真实候选，全部报告依据不足。用规范化 CSV 构造错版、重复、缺项、明示未接及完整覆盖对照，即使两表完全一致也不出具签认结论。两张历史异常保留为未验证。没有向远端提交私有数据。
- `de669b8` 对第一批按固定原理图和板图 SHA-256 调用 `eagle_holdout.measure`，3/7 进入，268 组通过。第一版修正后 519/520，追加同点供电证据后 520/520。首批修正后冻结求解器，第二批首测 0/2，保留错误。按[复测说明](../../benchmark/README.md)运行 `uv run --project cader-mcp --locked --group corpus python benchmark/eagle_holdout.py` 的 `--generalization` 和 `--transfer` 两批，结果分别为 520/520 和 69/69。板图用于交叉核对，无法证明现场设备识别率。
- 离线交叉检查 `checks2.py` 重建九图全部同网双缺口，调用 `eagle_campaign.trial` 独立核对还原字节及逆编辑。对每图用种子 352 从所有异网焊盘对抽 32 对，循环配前 10 组或全部可用双断线，核对拒绝和已确定端子关系。首轮在零长度接点出现冲突中止。修复后 288/288 组拒绝，4 组保留部分诊断。设备反例 417 组拒绝，42 个标称值未明示。
- 以旧十图及 SparkFun 四图的原报告重建 4,877 个单网输入和 45 个 BME280 多网输入，按摘要逐个对比新旧结论。早期本地脚本两轮逐行一致。旧 20,722 组对调试验在本阶段改动前运行 `benchmark/eagle_disagreements.py`，两份 JSONL 对应摘要均与前次相同。未对最终版本重跑旧 20,722 组或完整 926,971 组。
- `pnpm typecheck`、`pnpm test` 2,430 项、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests` 3,190 项、`uv run --project cader-mcp cader-mcp smoke` 通过。评测脚本按项目 Ruff 配置及默认格式检查通过。锁定 corpus 组执行 test_eagle_holdout、test_schematic_joint、test_eagle_projection、test_field_evidence 共 87 项通过。未变更 Harness 或运行时 CLI。
- 证据根目录 `.cader/runs/p352-20261227/`。现场核查见 `register.json`、`extra.log`、`media.log`，首测见 `first.log`、`fresh/first.json`，复验见 `generalization.log`、`transfer.log`、`checks2.log`、`paired2.log` 和 `regression/`。离线复核页 `review.html` 在 1366 和 390 像素宽度下检查表格、页内导航、折叠及页面溢出，链接检查无缺失。

- 最终 `uv run --project cader-mcp ruff check --config cader-mcp/pyproject.toml benchmark/eagle_replay.py` 通过。用项目解释器执行 `benchmark/eagle_replay.py`，固定输入集合摘要后重建 4,922 个损坏输入，所有输出字段与前一次回放的对应字段逐条一致，见 `.cader/runs/p352-20261227/paired-final.log`。另用 `node docs/development/atlas/build.mjs --verify` 核对 56 阶段、363 项指标，零缺失零告警，档案交互 36 项通过。

### 2026-12-27 · P3.52 第三批和全量回归 · [#32](https://github.com/codesknight/Cader/issues/32)

本机记录在 `.cader/runs/p352b-20261227/`。下列命令以仓库为根，`$app` 为 cader-mcp 虚拟环境的 Python，`$base`、`$ada`、`$old` 分别指 P3.43、P3.44 和 P3.47 私有运行目录，`$log` 指本轮目录。

```powershell
& $app benchmark/eagle_holdout.py "$log/fresh" "$log/external.json" --external
& $app benchmark/eagle_replay.py $base $ada "$old/holdout" "$log/paired-final.jsonl" "$old/expanded.jsonl" "$old/sample678.jsonl" "$old/fourprojects.jsonl" "$old/seven.jsonl" "$old/eight.jsonl"
& $app benchmark/eagle_batch.py $base $ada "$old/holdout" $old "$log/batch.json"
& $app benchmark/make_repair_demo.py "$log/demo"
pnpm live-smoke --engineering "$source" --authorize-write --save-dwg
pnpm live-smoke --engineering "$dwg" --authorize-write --network "$binding" --repair-multiple 7
pnpm live-smoke --engineering "$fixed" --authorize-write --edits "$save/rollback.json"
```

- 起始版 `288b1395` 使用 `first.py` 和未修改的 `measure(..., predict_first=True)` 首测。第三批 4/5，准入后 225/225，复测一致。资料筛查记录为 `field.log` 与 `follow3.log`。
- `eagle_audit.py` 三批审计 345,141、215,649、366,181。整图 XML 重点回放同网 4,874/4,877，另 45/45。批处理 98 个图与阶数分组，逐例验证变更摘要和逆编辑，复用隔离的局部 XML 状态，263 个分层样本直接整图对照一致，919,002/926,971，拒绝 7,969。未发现错误放行。口径和限制见[当日日志](2026-12-27.md)。
- 实机 `demo` 三处首次回执失败后对账，回滚通过。`multi` 将 routed 图两条支线末端纵坐标由 211 改至 205，横坐标分别为 176 和 244。生成 DWG 后只重绑定设计声明中的源摘要。另一次实机自动求解 5 处，复开 19 对全符，未变 92 实体，回滚通过，见 `cad.log`。仅合成图，工程交付标志保持 false。
- `pnpm typecheck`、`pnpm test`（2,430）、`pnpm smoke`、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`（3,196）、`uv run --project cader-mcp cader-mcp smoke` 及专项 benchmark Ruff 检查、格式检查均通过。Harness 为组件测试，未测付费模型和完整 DSH app。

- `node docs/development/atlas/build.mjs --verify` 检查到 56 个阶段、366 条指标、零缺失，浏览器 36 项检查通过。续测目录增加单字母批次识别。三版 DWG、网表、回执、回滚与摘要在本机 `.cader/runs/p352b-20261227/P352-DWG-check.zip`，解包核对 12 项一致。

### 2026-12-27 · P3.53 · [#32](https://github.com/codesknight/Cader/issues/32)

复用 P3.52 目录变量，`$log` 换成本机 `.cader/runs/p353-20261227`。不提交现场明细及原始输出。

```powershell
& $app benchmark/eagle_replay.py $base $ada "$old/holdout" "$log/resolved.jsonl" "$log/refusals.jsonl" --remaining
& $app benchmark/eagle_batch.py $base $ada "$old/holdout" $old "$log/batch.json"
& $app benchmark/eagle_disagreements.py "$old/holdout" "$log/mixed4.jsonl"
& $app benchmark/eagle_disagreements.py $ada "$log/mixed10.jsonl" --walrus $base
& $app "$log/review.py"
pnpm live-smoke --engineering "$dwg" --authorize-write
& $app benchmark/make_repair_demo.py "$log/demo"
pnpm live-smoke --engineering "$source" --authorize-write --save-dwg
pnpm live-smoke --engineering "$copy" --authorize-write --network "$binding" --repair-multiple 7
pnpm live-smoke --engineering "$fixed" --authorize-write --edits "$save/rollback.json"
pnpm live-smoke --engineering "$stage" --authorize-write --proof-window "0,0,420,297" --proof-monochrome
```

- 原始拒绝集以受损输入 SHA-256 集合固定。7,966 个多网、3 个同网直接重建 XML，全部逐字节恢复且编辑集正确。固定回归 98 个分组、926,971 组全部通过，245 次分层整图对照一致。局部状态复用和高阶抽样口径见[复现说明](../../benchmark/README.md)。20,722 组错配合并断线均拒写，两份报告与上一阶段逐文件同摘要。
- 现场原生图仅执行不带编辑参数的读图，首测 4/8，追加 14/14。失败样本保留在 `blind/status.log`。审核辅助脚本按原生模型摘要复核设备表与电缆表，仅作字段定位。合成 `routed-mixed` DWG 实机三版文件和复开证据经 `verify.py`、`scale3.py`、`scale.py` 检查。3 倍版有一个边缘像素越界，6 倍版通过。核对压缩包内 15 个文件。
- 最终 `pnpm typecheck`、`pnpm test`（2,430 项）、`pnpm smoke`、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`（3,206 项）、`uv run --project cader-mcp cader-mcp smoke` 和 benchmark Ruff 检查均通过。本轮没有调用付费模型，未验完整 DSH app 或现场图自动修改。

## 2026-12-27 · P3.54 · [#32](https://github.com/codesknight/Cader/issues/32)

- `uv run --project cader-mcp pytest -q cader-mcp/tests/test_terminal_strip.py cader-mcp/tests/test_native_dwg_edit.py` 34 项通过，含重复标注、冲突、未知隔离、阻挡、混合候选和原生字体重导出正反例。模拟 CAD 与实机记录分开。
- 本机 `.cader/runs/p354-20261227/` 下用项目 Python 执行 `extract.py`、`freeze.py`、`report.py`，分别从原生读回快照提取、冻结和核对。执行 `uncertain.py` 与 `declared.py` 对比同一批 291 组局部注入，前者不设未知点分组，后者增加构造的隔离声明。输入不包含逆操作。两轮均未放行编辑。
- `damage.py` 生成受控试验。实机以 `pnpm live-smoke --engineering <输入副本> --authorize-write --edits <绑定计划>` 分别注入、纠错和回滚。B 注入未得到成功回执，`audit.py damaged98` 与 `check_reopen.py` 单独对账，未重放。A 注入成功。各轮先 `solve.py`，再 `score54.py`。最终 `verify54.py` 检查源文件摘要、两图端子关系与非目标实体、回滚摘要和原有偏差，结果见 `verified.json`。
- 初次 Ruff 报测试导入分组，修复后 `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp` 及 benchmark Ruff 均通过。`pnpm test` 首轮 2,429/2,430，D 盘空间不足导致 256 MiB 加一字节的截断测试 ENOSPC。改用系统临时目录后 2,430/2,430。保留上限和断言。`pnpm typecheck`、`pnpm smoke`、`uv run --project cader-mcp pytest -q cader-mcp/tests`（3,216 项）、`uv run --project cader-mcp cader-mcp smoke` 通过。未运行完整 DSH app profile 或付费模型。

## 2026-12-27 · P3.55 · [#32](https://github.com/codesknight/Cader/issues/32)

- `uv run --project cader-mcp pytest -q cader-mcp/tests/test_field_evidence.py cader-mcp/tests/test_terminal_strip.py` 24 项通过。重叠保护初版将同批待修缺口线列入额外复核，补充已登记缺口集合后通过。含跨网、版本冲突、重复芯线、分支阻断、多解和不完整清单。
- 本机 `.cader/runs/p355-20261227/` 的 `lock.py` 在读取模型前按来源和 SHA256 冻结。用 `pnpm live-smoke --engineering <副本> --authorize-write` 和 `score.py` 首测。3/3 复开，原端子模板 0/3。附件 `sign.py`、`fast.py` 与 `tracecheck.py` 比较输出一致，86/87 可读。执行 `bundles.py` 核对引线证据及旧网络不变，`revision.py` 对照 291 组及 86 组完整和删项清单。
- `buildmix.py` 冻结两组原图端子对并建立受控故障。每图三次 `pnpm live-smoke --engineering <副本> --authorize-write --edits <绑定计划>`。先用 `solve55.py` 或 `solve55A.py` 求解，再用对应 `check55` 脚本比对保留逆操作。执行 `verify.py`、`verifyA.py` 检查三版原生摘要及非目标实体。最终 `final.py` 重算端点与真实写入计划逐句柄完全吻合。首轮磁盘不足，使用 NTFS 无损压缩 P3.54 和 P3.55 隔离运行目录，未删除图纸。

- 本地回归通过。执行 `pnpm typecheck`、`pnpm test`（2,430 项）、`pnpm smoke`、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`（3,226 项）、`uv run --project cader-mcp cader-mcp smoke` 和 benchmark Ruff。执行 `node docs/development/atlas/build.mjs --verify`，59 个阶段、390 项指标、缺失和警告均为 0，本机页面 36 项通过。未调用付费模型，未验完整 DSH app。

## 2026-12-27 · P3.56 · [#32](https://github.com/codesknight/Cader/issues/32)

- `uv run --project cader-mcp pytest -q cader-mcp/tests/test_terminal_banks.py cader-mcp/tests/test_terminal_strip.py` 14 项通过。含隐藏属性、可见实例、双排共号、多解停写、越界视窗、打印摘要变更及受控混合修复。首次对离圆端点断言错误，见 bugs.md。
- 本机 `.cader/runs/p356-20261227/` 的 `fresh.py`、`hold.py` 用冻结脚本和摘要首测。旧图 140 个局部候选，新包 0/3。`paths.py` 重算 98 处同组路径并检查原网络不变。`replay.py` 复现 86 组重新编号案例与同锚点反例。
- 实机用 `pnpm live-smoke --engineering <工作副本> --authorize-write` 复开。自建 DXF 加 `--save-dwg`。另开只读运行加 `--proof-window <窗口> --proof-monochrome`。执行 `gateall.py` 和 `finalcheck.py`。现场 A、B 受损图 2× 与 4× 的变化像素分别 85/122 和 44/76，自建图为 478/1419。三组修复后均 0/0。现场两图回滚与受损版均 0/0。独立建图的句柄错位对照仍失败。检查新版 A3 整页，复核标题、编号和引用位置。报告 20 个本地链接可打开对应文件。
- `pnpm typecheck`、`pnpm test`（2,430 项）、`pnpm smoke`、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`（3,233 项）、`uv run --project cader-mcp cader-mcp smoke` 及 benchmark Ruff 均通过。未运行完整 DSH app 或付费模型。

### P3.57 · 2026-12-27 · #32

- `uv run --project cader-mcp pytest -q cader-mcp/tests/test_terminal_project.py cader-mcp/tests/test_terminal_banks.py` 修正测试边线后 16/16。覆盖四向旋转、非等距与冲突格、普通表、第三文件重号、并行电缆、过期摘要、同锚点、框外墨迹。Ruff 初检的两个 E741 变量名已修正。
- 本机 `.cader/runs/p357-20261227/` 的 `freeze57.py`、`measure.py dev`、`lock.py`、`measure.py held` 固定首次输入及方法，冻结版本保留在 frozen。留出目录分别 46/47、89/89、18/19，旧圆形模板 0/155。后验 `neg57.py`、`retest.py` 同侧字段复测为 45/47、87/89、18/19。旧三图仍 0/3。缺独立答案，均为候选覆盖。
- `project57.py` 以 P3.53 原生读回摘要重算，分别为 91 和 29 条电缆。两组各有 51 和 21 个起止名称，均只在本组建图。117 处归属中 28 处可索引回本地网络。`replay57.py` 重放 291 组混合故障，86 组普通锚点模拟通过，同锚点 60+22 组恢复、4 组拒改。隔离声明为构造输入。
- `checkframe.py` 对 P3.56 的实机打印回执离线复算，旧版两档像素差 0 但两框有右侧墨迹。新版修复双档差 0，损坏对照差 478、1,419。另两份现场模型窗未检测到相符大框。`aux57.py`、`thumb.py` 与 `retest.py` 筛查资料并对独立图页做双框检查，7 张中 6 张框外无墨迹，1 张待核。未重新调用 CAD、真实模型或完整 DSH app profile。
- `pnpm typecheck`、`pnpm test`（2,430 项）、`pnpm smoke`、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`（3,242 项）、`uv run --project cader-mcp cader-mcp smoke`、专项脚本 Ruff 检查与格式复查均通过。原始日志在同目录 qa。

- `node docs/development/atlas/build.mjs --verify` 检查 61 阶段、406 项指标、175 份文档，缺失 0、警告 0。离线 Chrome 运行本机 `check-ui.mjs` 36 项通过，`review-test.mjs` 核查复核页链接、图片、筛选与 120 条复位通过。

### P3.58 · 2026-12-27 · #32

- `uv run --project cader-mcp pytest -q cader-mcp/tests/test_terminal_cores.py cader-mcp/tests/test_terminal_banks.py cader-mcp/tests/test_terminal_project.py` 23 项通过。含同网芯号互换、隐藏属性、重复输入、网表矛盾、快照失配、穿越接点、非目标变化及跨框反例。
- 本机 `.cader/runs/p358-20261227/` 的 `intake58.py`、`intake_read.py` 扩展筛查资料。`reroute.py` 复算缺引线位置，`version.py` 重放 291 组，86 组同锚点仍为 82 组唯一、4 组多解，给出已冻结的构造追加前快照后 4 组全部模拟恢复。未把附加前提结果算作无条件解决。
- `source58.py` 准备两份独立测试副本和故障。运行 `pnpm live-smoke --engineering <副本> --authorize-write --edits <摘要绑定计划>` 注入。用 `native.py` 求解并用 `compare.py` 核验保留的逆操作后，以上述命令另存修复图。`audit.py` 核验原始摘要、回读 DXF、网络、图元和 24,617 / 15,021 个非目标实体。对四份新图分别执行 `pnpm live-smoke --engineering <副本> --authorize-write --proof-window <原窗口> --proof-monochrome`，基准来自 P3.56。运行 `gate58.py`、`sheetgate.py`，受损 A 和 B 整窗像素变化分别为 88/124、48/80，修复后两档均为零，模型可编辑。框外检查拒绝两图。未逐页实机打印，未调用真实模型或完整 DSH app profile。
- `pnpm typecheck`、`pnpm test`（2,430 项）、`pnpm smoke`、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`（3,249 项）、`uv run --project cader-mcp cader-mcp smoke` 及专项脚本的 Ruff 和格式检查均通过。日志见同目录 qa。

- `node docs/development/atlas/build.mjs --verify` 核对 62 个阶段、414 项指标、175 份文档，缺失与警告均为零。离线 Chrome 执行本机 `check-ui.mjs` 36 项通过，`review-test.mjs` 核对工作副本、证据链接、端子筛选及 98 条复位通过。

### P3.58 续 · 2026-12-28 · #32

- `uv run --project cader-mcp pytest -q cader-mcp/tests/test_terminal_cores.py cader-mcp/tests/test_terminal_banks.py cader-mcp/tests/test_terminal_project.py cader-mcp/tests/test_terminal_strip.py` 34 项通过。含正反方向圆内穿入、另一端有缺口、重复、穿过第三接点、错页、缺页、共有墨迹、缺边及过期引脚证据。
- 本机 `.cader/runs/p358-20261227/` 中 `witness.py` 在原版与实机修复副本逐项比对交点且验证原 98 条严格结果未变。`project58.py` 从两组经摘要核验的接线、布置与清册读回重建，277 + 69 处归属，新增 188 + 41 条有引脚路径，旧网络与原 117 条一致。没有新增线芯接通判定。`attribute_scan.py` 为二进制字段初筛，不能排除其他属性名、文字或嵌套结构。`morefiles.py`、`pattern58.py` 检查配套文件与未标注端子，重复模式不作为接线依据。
- `pnpm typecheck`、`pnpm test`（2,430 项）、`pnpm smoke`、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`（3,253 项）、`uv run --project cader-mcp cader-mcp smoke` 和相关 benchmark 的 Ruff 及格式检查均通过。以 qa4 日志为准。

- 本机执行 `pages58.py prepare`、`page-run.ps1`。对 57 个模型图框逐一运行两次 `pnpm live-smoke --engineering <只读副本> --authorize-write --proof-window <对应图框> --proof-monochrome`。每页核对来源、只读回执、窗口及摘要，`complete58.py` 重查成套覆盖及内框。两套 36/36、21/21 逐页一致。外框边缘未验证，整图模型仍有框外实体。未调用付费模型。

- `node docs/development/atlas/build.mjs --verify` 62 阶段、414 指标、176 份文档，0 缺失及警告。离线 Chrome `check-ui.mjs` 36 项通过。`review-test.mjs`、`pages-test.mjs` 核验本机 98 行复核表、全部单页 PDF 链接、57 行复位和 11 页端子筛选通过。

### P3.58 续 · 2026-12-28 · #32 · 外框复验

- `uv run --project cader-mcp pytest -q cader-mcp/tests/test_terminal_cores.py cader-mcp/tests/test_terminal_banks.py cader-mcp/tests/test_terminal_project.py cader-mcp/tests/test_terminal_strip.py` 36 项通过。含四角断开、边中断、粗内框、灰色框外墨迹、原窗和扩展窗口错配。
- `pnpm typecheck`、`pnpm test`（2,430 项）、`pnpm smoke`、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`（3,255 项）、`uv run --project cader-mcp cader-mcp smoke`、专项 Ruff 和格式检查均通过。日志在本机 `.cader/runs/p358-20261227/qa5/`。

- 在同一私有运行目录中执行 `guard_plan.py` 和 `guard-run.ps1`，先试两对后按既有回执继续另 55 对。使用 `pnpm live-smoke --engineering <工作副本> --authorize-write --proof-window <扩展窗口> --proof-monochrome`，横向每侧扩 5 单位，纵向每侧扩 5×297/420。未改原始 DWG。执行 `gate_guarded.py pages`、`gate_guarded.py guard`，分别核验原窗、保护窗口各 57 对的回执、摘要及两档像素。原窗每页仅两条边有完整长笔画。保护窗口 57 对四边连续且内外框检查通过，原版、恢复版像素差均为零。
- `edgevectors.py pages`、`edgevectors.py guard` 用 PyMuPDF 独立检查矢量长边，两种窗口分别为每页 2 条、4 条，与栅格复核一致。`guardreport.py` 生成两册审阅副本并逐页比对 2×、4× 渲染摘要，36 + 21 页一致。仅供复核，原窗外框风险及框外实体不清零。

- `node docs/development/atlas/build.mjs --verify` 62 阶段、414 指标、176 文档，缺失和警告均为零。离线 Chrome 检查 36 项、98 行筛选及原窗索引通过。初版缩印索引测试沿用了单链接行的 57 个链接断言，实际每行两个版本。修正测试后 `guarded-test.mjs` 验证 114 个分图链接、两份合订本路径与 11 页端子筛选通过。

### P3.58 续 · 2026-12-28 · #32 · 设备列反查

- `uv run --project cader-mcp pytest -q cader-mcp/tests/test_terminal_cores.py cader-mcp/tests/test_terminal_banks.py cader-mcp/tests/test_terminal_project.py cader-mcp/tests/test_terminal_strip.py cader-mcp/tests/test_terminal_channels.py` 46 项通过。覆盖隐藏文字、主次号漂移、错页、重复号、节距错误、设备多重归属、失效证据及备用冲突。
- `pnpm typecheck`、`pnpm test`（2,430 项）、`pnpm smoke`、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`（3,265 项）、`uv run --project cader-mcp cader-mcp smoke`、专项 Ruff 和格式检查均通过。本机日志 `.cader/runs/p358-20261227/qa6/`。
- 私有运行目录中以项目 Python 执行 `channelcheck.py`、`channel_gate.py`、`channel_report.py`。两组三图的原有字段逐项相同。原生恢复版读回复算 174 + 91 对，结果与基线一致。逐对在提取后的列字段中删主号、删次号或替换次号，共 795 项均拒绝对应候选。这是字段层负例。核对 173 对已知分组横线属图内对照，不能当作独立真值。

- `node docs/development/atlas/build.mjs --verify` 校验 62 阶段、414 指标，无缺项或警告。运行目录内 `check-ui.mjs`、`review-test.mjs`、`pages-test.mjs`、`guarded-test.mjs`、`channels-test.mjs` 离线 Chrome 通过，反查表双页链接存在，可筛出 6 个无次号位置并重置至 98 行。

### P3.58 续 · 2026-12-28 · #32 · 同锚点全部解释与重叠

- `uv run --project cader-mcp pytest -q cader-mcp/tests/test_terminal_cores.py cader-mcp/tests/test_terminal_banks.py cader-mcp/tests/test_terminal_project.py cader-mcp/tests/test_terminal_strip.py cader-mcp/tests/test_terminal_channels.py` 53 项通过。覆盖双解、三解、共同新增线、重叠、无隔离声明、异层、额外实体、重数和浮点偏差。
- 项目 Python 运行私有目录下 `assign_oracle.py`。穷举 4,680 组含必选约束的二部图，与独立排列对照一致。满 8×8 图枚举 40,320 解。执行 `ambiguity58.py`、`check_fixed.py`、`check_exact.py`。291 组注入中 86 组进入同锚点试验，82 组模拟恢复。4 组双解分别在完整 LINE 视图、句柄重排、方向倒置下复验。独立区间检查确认 8 处覆盖。增加无关线段后停发共同诊断。重算圆周与原坐标试算差异见[排障](bugs.md)。未写入 CAD。
- `strips58.py` 在两文件的图内编号上复查 32 排。另以 `git ls-files --cached --others --exclude-standard` 对 DWG、DXF、Excel、CSV 及 PDF 检查本地变动，00:38 后新增或更新为零。未覆盖被忽略的外部来源。
- `pnpm typecheck`、`pnpm test`（2,430 项）、`pnpm smoke`、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`（3,272 项）、`uv run --project cader-mcp cader-mcp smoke`、专项 Ruff 和格式检查通过。私有日志 `.cader/runs/p358-20261227/qa7/`。

- `node docs/development/atlas/build.mjs --verify` 通过，62 阶段、414 指标，缺项与警告均为零。私有脚本 `check-ui.mjs`、`review-test.mjs`、`pages-test.mjs`、`guarded-test.mjs`、`channels-test.mjs` 离线 Chrome 检查通过。

### P3.58 续 · 2026-12-28 · #32 · 三图电缆数量及跨组对照

- `uv run --project cader-mcp pytest -q cader-mcp/tests/test_terminal_cores.py cader-mcp/tests/test_terminal_banks.py cader-mcp/tests/test_terminal_project.py cader-mcp/tests/test_terminal_strip.py cader-mcp/tests/test_terminal_channels.py cader-mcp/tests/test_terminal_cable_review.py` 75 项通过。覆盖电缆跨排、路径失配、隐藏表格、重复证据、错号、缺号、并列规格和数量超限等。
- 私有目录中以项目 Python 运行 `header58.py`、`speccount.py`、`compare_labels.py`、`cablecheck.py`、`cableprobe.py` 和 `cabpage.py`。两组三图旧字段逐项不变，原始和恢复版读回对照一致。对 58 行清册在内存分别改小乘数、改为相同、隐藏、换成并列规格。前两档各 58 项正确标记超量、相等，后两档共 116 项停止比较。恢复后逐字段一致，无源文件变更。
- `pnpm typecheck`、`pnpm test`（2,430 项）、`pnpm smoke`、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`（3,294 项）、`uv run --project cader-mcp cader-mcp smoke` 和专项 Ruff 及格式检查通过。日志在 `.cader/runs/p358-20261227/qa8/`。

- `cover58.py` 验证两组各 3 个排末缺反号位置与整排未见号的交集逐项相同。`node docs/development/atlas/build.mjs --verify` 通过，62 阶段、414 指标，无缺项及警告。离线 Chrome 运行 `check-ui.mjs`、`review-test.mjs`、`pages-test.mjs`、`guarded-test.mjs`、`channels-test.mjs`、`cables-test.mjs`，新表能筛出 6 处跨组和 7 条关联电缆并复原 164 行。

### 2026-12-28 · P3.58 续 · #32 · 单带端子排

- `uv run --project cader-mcp pytest -q cader-mcp/tests/test_terminal_cores.py cader-mcp/tests/test_terminal_banks.py cader-mcp/tests/test_terminal_project.py cader-mcp/tests/test_terminal_strip.py cader-mcp/tests/test_terminal_channels.py cader-mcp/tests/test_terminal_cable_review.py cader-mcp/tests/test_terminal_single_band.py` 90 项通过。含三文件构造集、跨框、短格墙、缺尾号、隐藏排号、重名、重合及错位横线。
- 私有目录用项目 Python 执行 `branch62.py`、`grid62.py`、`project62.py`、`bar_gate62.py` 和 `bandpage.py`。两组三图原始与恢复版读回一致。对新增待查 62 条逐条反查 66 条横线，独立几何计数与竖线句柄集合均相符。分别隐藏引出线、电缆标注，124 项均停止输出对应路径。另对 4 组双横线轮流隐藏，8 次均只返回剩余横线，恢复后再度拒绝。仅修改内存中的读回对象。
- `pnpm typecheck`、`pnpm test`（2,430 项）、`pnpm smoke`、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`（3,309 项）、`uv run --project cader-mcp cader-mcp smoke`、专项 Ruff 和格式检查通过。见本机 `.cader/runs/p358-20261227/qa9/`。

- `node docs/development/atlas/build.mjs --verify` 校验 62 阶段、414 指标，无缺项和警告。离线 Chrome 执行 `check-ui.mjs`、`review-test.mjs`、`pages-test.mjs`、`guarded-test.mjs`、`channels-test.mjs`、`cables-test.mjs`、`bands-test.mjs` 通过，含 248 行新复核页的链接和筛选重置。

### P3.58 续 · 2026-12-28 · #32 · 数字引脚双向核验

- `uv run --project cader-mcp pytest -q cader-mcp/tests/test_terminal_cores.py cader-mcp/tests/test_terminal_banks.py cader-mcp/tests/test_terminal_project.py cader-mcp/tests/test_terminal_strip.py cader-mcp/tests/test_terminal_channels.py cader-mcp/tests/test_terminal_cable_review.py cader-mcp/tests/test_terminal_single_band.py cader-mcp/tests/test_terminal_numeric.py` 107 项通过。覆盖两种竖线、极性、重复、错号、错页、隐藏末对、行题多义、反查多解、残缺与过期引用。
- 私有目录内以项目 Python 执行 `align63.py`、`reverse63.py`、`check63.py`、`numeric_gate63.py`、`exchange63.py` 和 `numpage63.py`。两组三图既有字段不变，恢复版复核一致。逐列撤去引脚文字、端子号、正负号、行题、接点或竖线，962 次均停止识别对应排。去掉重复使用的行题后涉及 850 个不同实体。
- 对第二文件的恢复版读回仅在内存试换 16 处引用，模型标签多重集替换 16 项，图框归属、旧网组、旧引脚边及三图端子路径不变。撤回后实体与诊断一致。另以反号构造内部自洽基线，26 组整排重复均找出预设候选；26 组局部重复及 13 组双排互换均不生成整排替换假设。不能当作新工程盲测或独立故障真值。
- `pnpm typecheck`、`pnpm test`（2,430 项）、`pnpm smoke`、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`（3,326 项）、`uv run --project cader-mcp cader-mcp smoke`、专项 Ruff 及格式检查通过。日志在本机 `.cader/runs/p358-20261227/qa10/`。

- `node docs/development/atlas/build.mjs --verify` 校验 62 阶段、414 指标，无缺项或警告。离线 Chrome 校验 `check-ui.mjs`、`review-test.mjs`、`pages-test.mjs`、`guarded-test.mjs`、`channels-test.mjs`、`cables-test.mjs`、`bands-test.mjs`、`numeric-test.mjs` 通过。新表能分筛 96、16、16 处记录并重置到 128 行。

### 2026-12-28 · P3.58 · #32 · 框外实体与打印窗口

- `uv run --project cader-mcp pytest -q cader-mcp/tests/test_terminal_{cores,banks,project,strip,channels,cable_review,single_band,numeric,exterior}.py`（按文件名展开）120 项通过。首次 Ruff 报 B905，将相邻端点遍历改为 `pairwise` 后通过。包括块内文字等范围变化、新增不支持对象、跨层、分支、重复、交点、缺角、接触窗边和邻页等。
- 本机 `.cader/runs/p358-20261227/` 的 `verify64.py` 复核 36 + 21 页的原图与恢复版。`gate64.py` 复用 57 页 × 两版 × 两种窗口的已有实机打印，逐页核对两种分辨率下的像素差、边线复核清单、窗口隔离和框外实体记录。四套局部比对均通过，两图 `model_layout_clear` 均为假。未重新打印。位置索引由 `exterior64.py` 生成。
- `pnpm typecheck`、`pnpm test`（2,430 项）、`pnpm smoke`、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`（3,339 项）、`uv run --project cader-mcp cader-mcp smoke`、专项 Ruff 及格式检查通过。完整记录在本机 `.cader/runs/p358-20261227/qa11/`。

- `node docs/development/atlas/build.mjs --verify` 校验 62 阶段、414 指标，无缺项和警告。本机离线 Chrome 的 `check-ui.mjs`、`review-test.mjs`、`pages-test.mjs`、`guarded-test.mjs`、`channels-test.mjs`、`cables-test.mjs`、`bands-test.mjs`、`numeric-test.mjs`、`exterior-test.mjs` 全部通过。新表筛出 18 个文字、8 条直线、2 个块，重置后 28 行。

### 2026-12-28 · P3.58 · #32 · 端子区间与三图分组

- `uv run --project cader-mcp pytest -q cader-mcp/tests/test_terminal_{cores,banks,project,strip,channels,cable_review,single_band,numeric,exterior}.py`（按文件名展开）137 项通过。覆盖交错序号、跨页、重复、隐藏、移动、错序、整排错位、相同清单不同分段、重复反号、端子号句柄变更和路径损坏。
- 本机 `.cader/runs/p358-20261227/` 的 `bank65.py`、`spans65.py`、`tail65.py`、`through65.py`、`tips65.py` 只读检查接点和格位。首次探查误按数组取同组对象，修正为字典后重跑。另一次假设近端序号水平，未取得序号。按实际 90° 竖排位置找到 512 处。
- `check65.py` 对每个竖排序号分别删除、复制和加一，共 1,536 次内存扰动均拒绝对应整排区间推断。两组旧分析去除新增字段后完整一致。`restore65.py` 将恢复副本重新带入三图流程，除来源指纹外各字段一致。`interval65.py`、`impact65.py` 输出筛选表及逐号清单。此为实机既有读回复验，无新 CAD 或模型调用。

- `pnpm typecheck`、`pnpm test`（2,430 项）、`pnpm smoke`、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`（3,356 项）、`uv run --project cader-mcp cader-mcp smoke` 及专项 Ruff 和格式检查通过。最终全量记录在本机 `.cader/runs/p358-20261227/qa13/`。
- `node docs/development/atlas/build.mjs --verify` 校验 62 阶段、414 指标，无缺项和警告。离线 Chrome 执行 `check-ui.mjs`、`review-test.mjs`、`pages-test.mjs`、`guarded-test.mjs`、`channels-test.mjs`、`cables-test.mjs`、`bands-test.mjs`、`numeric-test.mjs`、`exterior-test.mjs` 和 `intervals-test.mjs` 通过。新增表可分筛 491、10、3、8 段和 4、2 处排末情况，重置后 512 行。

### 2026-12-28 · P3.58 · #32 · 图签与编号系列

- `uv run --project cader-mcp pytest -q cader-mcp/tests/test_terminal_{cores,banks,project,strip,channels,cable_review,single_band,numeric,exterior,titles}.py`（按文件名展开）153 项通过。覆盖不同尺度、分字标题、混组、重号、隐藏、转角、表线受损、同句柄换内容和多页覆盖。
- 本机 `.cader/runs/p358-20261227/` 的 `real66.py` 重新带入原图与恢复版，旧三图输出去除新增项后保持一致。四次联合检查图签均未改变。故障版分别有 88/124、48/80 个差异像素，恢复版两档均为零。整图未放行。`mix66.py` 逐个替换三个角色，两方向 6 次均拒绝混组。对 28 个图签逐项隐藏图号、项目、图名和 6 条表线，252 次均拒绝对应图签，撤回后结果一致。
- `receipts66.py`、`dup66.py` 和 `equipment66.py` 先查来源再比对内容。4 个输入在原收录目录没有回执，经指纹定位至此前盲测目录，未重复运行 CAD。`catalog66.py`、`checkcat66.py` 与 `report66.py` 用于本机目录试查。初查缺少私有脚本导入，修正路径和导入次序后复跑。未计作通用目录解析或独立签认。
- `pnpm typecheck`、`pnpm test`（2,430 项）、`pnpm smoke`、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`（3,372 项）、`uv run --project cader-mcp cader-mcp smoke` 及专项 Ruff 和格式检查通过。记录在本机 `.cader/runs/p358-20261227/qa14/`。

- `node docs/development/atlas/build.mjs --verify` 核验 62 阶段、414 指标，缺项与警告均为零。离线 Chrome 的 `check-ui.mjs`、`review-test.mjs`、`pages-test.mjs`、`guarded-test.mjs`、`channels-test.mjs`、`cables-test.mjs`、`bands-test.mjs`、`numeric-test.mjs`、`exterior-test.mjs`、`intervals-test.mjs` 和 `titles-test.mjs` 通过。新表复核 18 个图页链接，筛选重置 28 行。

### 2026-12-28 · P3.58 · #32 · 原生目录与图页定位

- `uv run --project cader-mcp pytest -q cader-mcp/tests/test_terminal_{cores,banks,project,strip,channels,cable_review,single_band,numeric,exterior,titles}.py`（按文件名展开）189 项通过。覆盖目录指纹、首行、连续行次、表线缺失、跨行、同页冲突、空页、重复句柄和引脚证据变化。
- 本机 `.cader/runs/p358-20261227/` 的 `routes67.py` 重放两组四文件。原版与恢复版目录记录和图页定位一致。去除目录来源和新增目录报告后，与旧三图结果逐字段相同。`report67.py` 从结果回查并输出审阅表。
- 初次 `controls67.py` 缺少 `pairwise` 导入，修正后复跑并以 `perturb67.py` 扩展。两方向混用目录均拒绝匹配。196 次单项撤除表头、竖线、目录自身或普通行字段和 50 次撤除完整行界均拒绝解析。8 次只去掉重线之一仍维持原记录。28 次替换图名、26 次改变张数、65 次去掉图页、22 次对调相邻图签均阻止相关分组。以上为读回副本内存扰动。
- `pnpm typecheck`、`pnpm test`（2,430 项）、`pnpm smoke`、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`（3,408 项）、`uv run --project cader-mcp cader-mcp smoke` 及专项 Ruff 和格式检查通过。记录在本机 `.cader/runs/p358-20261227/qa15/`。

- `node docs/development/atlas/build.mjs --verify` 校验 62 阶段、414 指标，缺项和警告均为零。本机离线 Chrome 的 `check-ui.mjs`、`review-test.mjs`、`pages-test.mjs`、`guarded-test.mjs`、`channels-test.mjs`、`cables-test.mjs`、`bands-test.mjs`、`numeric-test.mjs`、`exterior-test.mjs`、`intervals-test.mjs`、`titles-test.mjs` 和 `catalog-test.mjs` 通过。目录页检查 57 个页链接、18 处图签，电缆筛选为 58、58、4 条，重置 120 行。

### 2026-12-28 · P3.58 · #32 · 页内位号交叉核对

- `uv run --project cader-mcp pytest -q cader-mcp/tests/test_terminal_{cores,banks,project,strip,channels,cable_review,single_band,numeric,exterior,titles,identity}.py`（按文件名展开）211 项通过。覆盖编号、跨行、双标记、重复、缺失、旋转、结构证据、反号与未知连接状态。
- 本机 `.cader/runs/p358-20261227/` 中 `gate68.py` 复验两组原生读回与恢复版，新增结果一致，去掉新增字段后原四文件分析完全一致。`perturb68.py` 在两图内分别穷举无图签页的标题归属对调，共 417 组，含组内 140、跨组 277，受影响组均未通过。82 个标题分别重复、隐藏、撤结构证据和改号共 328 次，另 17 次撤行标记，均拒绝相关组。
- `swap68.py` 另做 10 次整页已归属实体的双向平移，重新计算图框、标题、目录和位号。目录仍相同，4 次组内、6 次跨组均定位到相应编号或系列冲突。均为内存构造负例，未保存 DWG。`page68.py` 输出本地审阅表。`delta68.py` 增量检查未见新文件。
- `pnpm typecheck`、`pnpm test`（2,430 项）、`pnpm smoke`、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`（3,430 项）、`uv run --project cader-mcp cader-mcp smoke`、专项 Ruff 及格式检查通过。记录在本机 `.cader/runs/p358-20261227/qa16/`。

- `node docs/development/atlas/build.mjs --verify` 核验 62 阶段、414 指标，缺失 0、警告 0。离线 Chrome 的 13 个检查脚本均通过。新增 `identity-test.mjs` 核验 98 行筛选、196 个链接、57 页及 16 处冲突。

### P3.58 · #32 · 2026-12-28 · 无编号独立端子排

- `uv run --project cader-mcp pytest -q cader-mcp/tests/test_terminal_{cores,banks,project,strip,channels,cable_review,single_band,numeric,exterior,titles,identity}.py`（按文件名展开）235 项通过。含单排完整性、外部标记、图框归属、错号、跨页、重线、缺码、重码及路径一致性。
- 本机 `.cader/runs/p358-20261227/` 内 `gate69v2.py` 核验两套原生读回及恢复版，四文件新增输出一致，原图模型未改动。非新工程首测。`other69.py` 复查相关模型空间文字，`bare69.py` 生成审阅表。
- `perturb69.py` 首轮因重线保留而未满足撤线断言，`exact69.py` 复查 11 对重合内边线。`perturb69v2.py` 在内存复制单页几何，829 次扰动中 825 次拒绝（含 595 次交换号码），另 4 次仍有一条完整重线，均正确保留。未改写现场文件。
- `pnpm typecheck`、`pnpm test`（2,430 项）、`pnpm smoke`、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`（3,454 项）、`uv run --project cader-mcp cader-mcp smoke`、端子与清册模块 Ruff 及格式检查均通过。初版记录 `qa17/`，补齐重线测试后复验记录 `qa18/`。Python smoke 仍有既有 lifespan 注解警告。

- `location69.py` 检查 4 个工程内重码，布置图两对坐标不同，接线图两对分属不同图页，均未自动去重。`node docs/development/atlas/build.mjs --verify` 核验 62 阶段、414 指标，缺失 0、警告 0。离线 Chrome 全部 14 个脚本通过，新增 `bare-test.mjs` 验证 150 个图页链接、30 处待核及缺码、重码筛选。

### P3.58 · #32 · 2026-12-28 · 同锚点双解

- `uv run --project cader-mcp pytest -q cader-mcp/tests/test_terminal_{cores,banks,project,strip,channels,cable_review,single_band,numeric,exterior,titles,identity}.py`（展开文件名）239 项通过。覆盖交换原线、多个独立争议点、已知追加记录仍多解和相反快照。
- 私有目录 `.cader/runs/p358-20261227/` 中 `oracle70.py` 将 74,584 组匹配约束与全排列独立比对。26,444 组多解的核对集合与分类计数均一致。8 个观测、7 或 8 条原线的完全图分别枚举 40,320 种分配。后者即使查清所有新增线仍有 40,320 解。
- `plan70.py` 重放 291 组构造试验，其中 86 组进入同锚点复核，82 组模拟复原，4 组双解。对 4 组所在图的 6,074 条基准 LINE 做 24 次顺序、句柄和方向扰动，端子对及条件计数均一致。原注入假设相反历史时 4 组全部转复核，`equal70.py` 精确对齐锚点后两种构造历史共 8 次均可模拟复原。`signature70v2.py` 排查断口方向，`verify70.py` 验证两对完全相同输入与相反历史。`delta70.py` 增量复查资料，`page70.py` 导出审阅。
- `pnpm typecheck`、`pnpm test`（2,430 项）、`pnpm smoke`、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`（3,458 项）、`uv run --project cader-mcp cader-mcp smoke`、端子及清册模块 Ruff 与格式检查均通过。见 `qa19/`。Python smoke 保留既有 lifespan 注解警告。

- `node docs/development/atlas/build.mjs --verify` 核验 62 阶段、414 指标，缺失与警告均为 0。离线 Chrome 的 15 个审阅脚本通过，新增 `ambiguity-test.mjs` 核对 4 组、8 个选项、4 个基准图链接和拒写提示。

### P3.58 · #32 · 2026-12-28 · 两处电缆标注

- `uv run --project cader-mcp pytest -q cader-mcp/tests/test_terminal_{cores,banks,project,strip,channels,cable_review,single_band,numeric,exterior,titles,identity,repeated}.py`（展开文件名）首次 262 通过、5 失败，调整表头夹具后 267 通过。正例覆盖跨页、同页、精确名称和规格数字三种相对关系，负例覆盖边界数字、重名、漏线与串页等。
- 本机 `.cader/runs/p358-20261227/` 的 `gate71v2.py` 核对两套原生读回和恢复版，新结果一致，移除新增字段后与上一轮的四文件输出逐项相同。`negative71v2.py` 逐一撤去 60 条引线、变更 60 个位置的页面归属、10 处改说明、10 处叠加横杆、10 处撤销标题支持及 20 次布置图、清册和前缀例证扰动。共 170 次均拒绝受影响的候选。全部只在内存或派生数据中执行。`page71.py` 导出私有复核表。

- `pnpm typecheck`、`pnpm test`（2,430 项）、`pnpm smoke`、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`（3,486 项）、`uv run --project cader-mcp cader-mcp smoke`、端子与清册模块 Ruff 及格式检查均通过，见 `qa20/`。Python smoke 保留既有 lifespan 注解警告。
- `node docs/development/atlas/build.mjs --verify` 核验 62 阶段、414 指标，缺失和警告均为 0。16 个离线 Chrome 审阅脚本通过。新增 `repeat-test.mjs` 核验 5 个电缆码、60 条路径、70 个图页链接及同页和跨页筛选。

### P3.58 · #32 · 2026-12-28 · 单标注电缆端点

- `uv run --project cader-mcp pytest -q cader-mcp/tests/test_terminal_{cores,banks,project,strip,channels,cable_review,single_band,numeric,exterior,titles,identity,repeated,endpoints}.py`（按文件名展开）初版 295 项通过，补充重复名称例证回归后 296 项通过。
- 本机 `.cader/runs/p358-20261227/` 中 `gate72v2.py` 复核两套原生图纸读回与恢复版的端点信息，新增输出一致，既有四文件输出逐项一致。`order72.py` 复现 43 处例证顺序不稳定。`challenge72v3.py` 复验顺序反转及 364 次派生数据扰动，包括 120 次错页、120 次重复说明、83 次编号变更和 41 次清册端点变化。编号变更后 65 次因反查非唯一而停止对应、18 次标记编号冲突。全部受影响的对向关系均拒绝。`delta72.py` 检查资料增量，`page72.py` 导出审阅表。

- `pnpm typecheck`、`pnpm test`（2,430 项）、`pnpm smoke`、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`（初版 3,514 项，复验 3,515 项）、`uv run --project cader-mcp cader-mcp smoke` 及清册和端子专项 Ruff 检查通过。见 `qa21/`、`qa22/`。Python smoke 保留既有 lifespan 注解警告。

- `node docs/development/atlas/build.mjs --verify` 核验 62 阶段、414 指标，缺失与警告均为 0。17 个离线 Chrome 审阅脚本通过，新增 `endpoints-test.mjs` 验证 120 条记录、41 对对向电缆、202 个图页链接及编号冲突筛选。

### P3.58 · #32 · 2026-12-28 · 接点假设与联合核对

- `uv run --project cader-mcp pytest -q cader-mcp/tests/test_terminal_{cores,banks,project,strip,channels,cable_review,single_band,numeric,exterior,titles,identity,repeated,endpoints,reachability}.py`（展开文件名）316 项通过。四节点 6 条边分别取无边、固定、待核状态，共 729 张图，对照独立的连通分组合并算法核验可达集合、关键接点和最小排除集合。另覆盖 8 条待核边全枚举、9 条超限、错页、重复实体与证据不一致。
- 本机 `.cader/runs/p358-20261227/` 内 `gate73v2.py` 对两套原生读回和恢复副本重建四文件结果，新增字段逐项一致，原有结果不变。`trim73.py` 在读回的内存模型中将所选线段端点调整至实际圆周交点，对 38 组局部条件重算线段与接点。164 次端子与局部条件组合的相邻电缆及引脚可达集合均与枚举相符。恢复后逐条复核直线原值，未保存 DWG。`page73.py` 生成本机审阅。

- `pnpm typecheck`、`pnpm test`（2,430 项）、`pnpm smoke`、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`（3,535 项）、`uv run --project cader-mcp cader-mcp smoke` 及端子与清册模块 Ruff 检查通过，见 `qa23/`。Python smoke 保留既有 lifespan 注解警告。

- `node docs/development/atlas/build.mjs --verify` 核验 62 阶段、414 指标，缺失与警告均为 0。18 个离线 Chrome 审阅脚本通过。新增 `contact-test.mjs` 验证 98 行、114 个链接、16 个接点开关及筛选，切换后可达电缆的位置从 23 变为 29，可达引脚的位置从 3 变为 7，复位后恢复。

### 2026-12-28 · P3.58 · #32 · 同排微斜端点与真实 CAD

本机证据位于 `.cader/runs/p358-20261227/`。通过 `delta72.py` 复查候选资料，未发现新增或变更。

- 运行 `probe74.py`、`trial74.py`。以原生读回为基准，49 条严格微斜线双向缩短，另有 86 个端点找到同侧可用错端。27 批共 184 项，逐项比对句柄、端点、坐标及分类一致。未作其余 12 个方向的错端实验。见 `trial74-final.log`。
- 运行 `source74.py freeze`、`run74.ps1`。用 `pnpm live-smoke --engineering <新副本> --authorize-write --edits <绑定计划>` 分别注入和修复，两套共 4 次。脚本依次求解、调用 `oracle74.py` 核对保留逆操作、另存新副本。`audit74.py` 比较原始摘要、只读 DXF、原生回执及未改动实体。两套各 8 个故障复原，其余 24,616 和 15,020 个实体摘要保持不变。模型标签最大坐标差 0。
- 用 `proof74.ps1`、`pages74.py prepare`、`pages74.ps1`、`pages74.py`、`gate74.py` 核查 `pnpm live-smoke --engineering <工作副本> --authorize-write --proof-window <窗口> --proof-monochrome` 输出。4 份整窗及 20 份图框打印，基准取之前已核实的同源只读打印。受损 A、B 各少 8 条严格接点，整窗 2× 和 4× 分别变化 100/143、80/142 个像素。修复后整窗与 5 个变动图框的两种窗口均零差异。图页引用 336、176 条复原。全模型检查保留框外与图签拒绝，未重新逐页打印其余 52 个图框。`cross74.py` 比较四文件结果，受损时仅同排连通及接点分析发生变化，恢复后除文件摘要外完全一致。
- 运行 `uv run --project cader-mcp pytest -q` 指定 14 个端子测试文件，修正误接对照后 348 项通过。`pnpm typecheck`、`pnpm test`（2,430 项）、`pnpm smoke`、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`（3,567 项）、`uv run --project cader-mcp cader-mcp smoke`、端子与线芯模块 Ruff 检查通过。见 `qa24/`。未运行付费模型或完整 DSH app profile。

- `node docs/development/atlas/build.mjs --verify` 核验 62 阶段、414 指标，缺失和警告均为零。18 个既有离线 Chrome 脚本通过。这些审阅页保留先前基准，未将旧打印计入本轮 CAD 实测。

### 2026-12-28 · P3.58 · #32 · 四文件版本与同网芯线排列

- 在本机 `.cader/runs/p358-20261227/` 运行 `project75.py`、`cases75v2.py`、`verified75.py`。两工程分别用 36 和 21 个图框，覆盖 790 个主模板端子、512 条直接引脚引用、120 条电缆、466 条端子分组记录、240 个电缆标注位置和 28 条目录记录。三版共 6 份重建与存档字段一致。改动仅发生在新 DXF 副本上，回填目标单元格后模型标签与原记录相同。
- 22 组结果见 `versions/verified/`。每套原生受损图各缺 8 条严格接点。单独交换清册端点、布置图标注和同设备引脚时，各检测到 2 项缺失及 2 项新增。分别改变目录张数、乘数、截面、并列文字时，各有 1 项缺失及 1 项新增。恢复接线加清册变化、四文件混合变化均检出。两套单独恢复的观测一致，线芯均为未观察到。无新实机 CAD、真实模型或完整 DSH app profile。
- `perms75.py` 生成构造清单与端点块，联合运行 `terminal_cores.compare` 和 `terminal_project_revision.compare`。4 芯同网 24 种排列包含 1 个原排列、6 个两处错、8 个三处错和 9 个四处错。全部按预期检出。构造文件没有完整工程目录，原排列的工程观测仍判为依据不足。
- `uv run --project cader-mcp pytest -q` 指定 15 个端子测试文件，371 项通过。执行 `pnpm typecheck`、`pnpm test`（2,430 项）、`pnpm smoke`、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`（3,590 项）、`uv run --project cader-mcp cader-mcp smoke` 和端子与清册模块 Ruff 检查，全部通过。证据见 `qa25/`。

- `node docs/development/atlas/build.mjs --verify` 核验 62 阶段及 414 指标，无缺失和警告。20 个离线 Chrome 审阅脚本通过，四文件比较页的 27 个链接、22 行、6 组仅新增明细检出的差异和两工程筛选符合预期。

### 2026-12-28 · P3.58 · #32 · 同锚点历史核查

- 本机 `.cader/runs/p358-20261227/` 运行 `history76v2.py`。在 4 组同锚点受控故障中，每次完整读回 6,074 条基准线，重排线序、句柄和方向。仅首尾 4 次均保留双解。只给一份中间记录时，24 次中 16 次在假设下唯一，8 次仍为双解。三个事件分开记录的 24 次均条件下唯一。另 16 个不一致次序全部拒绝。所有结果均无修改操作。
- `perm76.py` 用 3 组人工小图独立枚举动作次序和记录子集，11,520 条带来源轨迹归并成 2,743 个可区分观测。存活解释数、各线来源计数和全部最小核对集合与独立枚举一致。执行 `profile76v2.py`、`dxf76.py`，对 4 组各取 3 个中间状态，从既有原生读回生成隔离二进制 DXF，重排受影响句柄后复开并核实摘要。12 次中 8 次条件下唯一，4 次仍为双解。没有实际修订记录或新 CAD 操作。
- `uv run --project cader-mcp pytest -q` 指定 16 个端子测试文件，396 项通过。执行 `pnpm typecheck`、`pnpm test`（2,430 项）、`pnpm smoke`、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`（3,615 项）、`uv run --project cader-mcp cader-mcp smoke` 和基准端子模块 Ruff 检查通过。见 `qa26/`。执行 `node docs/development/atlas/build.mjs --verify`，62 阶段、414 指标，无缺失和警告。21 个离线 Chrome 审阅脚本通过，历史页 7 种选项、13 行和 8 个链接符合预期。
- 下一组探索运行 `adjacent76.py`、`adj76v2.py` 和 `reject76.py`。首版私有脚本直接切片 Vec3 出错，改成元组后重试。两套已知工程共 65 对共享端子的严格连接。只向局部求解器提供每对两条线、端子清单及原图端子对，构造 924 次双故障，859 次与原坐标和分类一致，65 次双错端因两线落到同一端子对而拒绝。未做整图复原或 DWG 写入，不并入历史核查样本。

### 2026-12-28 · P3.58 · #32 · 共享端子与原生工作副本

- 本机 `.cader/runs/p358-20261227/` 运行 `whole77.py`，两套分别 614/660、245/264 组复原，核对完整可见平面直线集合、变更端点及目标标签。65 组拒绝。执行 `scan77.py`，对拒绝组逐一交换线序、重编句柄并增加完全重合和近重合对照，共 195 组。验证只读来源分配和原修复器拒绝。另取 6 组完整模型验证属性、图层及来源核查。
- `source77.py freeze`、`run77.ps1`、`oracle77.py`、`audit77.py` 分别准备新副本、注入、求解、比对保留逆操作并复开。4 次 `pnpm live-smoke --engineering <新工作副本> --authorize-write --edits <摘要绑定计划>`。两套各 8 个故障，非目标 24,616 和 15,020 个实体未改动，复原后模型坐标差 0。执行 `cross77.py` 和 `version77.py`，受损时 16 和 12 个引线未明位置的记录变化，恢复后四文件观测相同，芯号仍未确认。
- `proof77.ps1`、`gate77.py`、`pages77.py prepare`、`pages77.ps1`、`pages77.py` 跑 4 份整窗和 16 份图框打印。使用 `pnpm live-smoke --engineering <工作副本> --authorize-write --proof-window <窗口> --proof-monochrome`。受损 A、B 的 2× 和 4× 整窗变化 94/142、70/105 个像素。复原后整窗及变动图框原窗与扩展窗均无像素差。其余 53 个图框本轮未逐页重印，整图框外和图签条件仍未通过。执行 `combined77.py` 再核联合验收和 6 组重复线对照。未使用付费模型或完整 DSH app profile。
- 首次格式检查路径展开错误已还原，见当日排障记录。显式指定文件后 Ruff 通过，`uv run --project cader-mcp pytest -q` 指定 16 个端子文件，415 项通过。`pnpm typecheck`、`pnpm test`（2,430 项）、`pnpm smoke`、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`（3,634 项）、`uv run --project cader-mcp cader-mcp smoke`、端子与清册模块 Ruff 通过，见 `qa27/`。

- `node docs/development/atlas/build.mjs --verify` 核验 62 阶段和 414 项指标，缺失与警告均为零。22 个离线 Chrome 脚本通过，新增审阅页验证 21 组输入与容差设置、32 个链接及 24 份三版样张。

### P3.58 续 · 2026-12-28 · #32 · A3 端点变化与微小断线

- 本机 `.cader/runs/p358-20261227/` 下运行 `source78.py freeze`、`run78.ps1`、`readback78.py`、`proof78.ps1`、`pages78.py prepare`、`pages78.ps1`、`pages78.py`、`gate78.py`、`version78.py`。实机入口为 `pnpm live-smoke --engineering`，新工作副本和另存恢复版各一次，整窗两份和受影响图框八份只读出图，基准样张复用。8 个受控微断端点与保留逆操作一致，恢复版另 15,020 个实体未变。整窗 2×、4× 均无差异，受损时严格接点缺失 8 条，四文件对照丢失 12 条电缆和 6 条引脚可达条件，复原后观测一致。见 `micro78/`，无真实模型、付费 API 或完整 DSH app profile 测试。
- 运行 `audit78c.py`、`iso78b.py`、`aggregate78.py` 和 `report78.py`。22 组三版图框对照含两轮旧试验 18 组与本轮 4 组。前两轮逐线隔离试验在内存中临时隐藏其他变更路径，验证两版背景一致、复显等于原样，复核摘要。128 项观测有 2 项局部差异为零。新试验的 8 处在两种窗口均无对应向量变化。见 `plot78/`。08:31 运行 `delta78.py`，授权目录内 48,022 份候选自 08:03 以来未见新增或变更。
- `uv run --project cader-mcp pytest -q` 指定 17 份端子测试，424 项通过。新增图框专项 9 项包含匿名 DXF、PDF 和模拟回执。执行 `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests`（3,643 项）、`uv run --project cader-mcp cader-mcp smoke`、`pnpm typecheck`、`pnpm smoke` 均通过。benchmark 28 文件 Ruff 复验通过。首次沙箱 Node 测试 2,347/2,430，获准本机重跑 `pnpm test` 后 2,430/2,430。见 `qa28/`。
- 沙箱首次离线页面测试未返回预期结果。本机运行 23 个离线 Chrome 脚本通过，新增页筛选依次为 2、12、114 和 128 条，链接和 12 份样张核实，见 `ui78.log`。

- `rename78.py` 将受损 DWG 的 DXF 读回中 30 条基准严格接线随机换序并全部换柄，4 份二进制 DXF 副本复开后各恢复 8 处微小断线，计划与换柄后的逆操作一致，未再写入原生图。这是同一注入的重排对照。见 `micro78/perm.json`。
- `node docs/development/atlas/build.mjs --verify` 核验 62 阶段、414 项指标，缺失和警告均为零。

### P3.59 · 2026-12-28 · #32 · 局部连通分区与新来源首测

本机证据目录为 `.cader/runs/p359-20261228/`。使用本地 Node 24.9.0、pnpm 11.28.5 和 cader-mcp 锁定环境。

- 运行上阶段 `delta78.py`、本阶段 `catalog59.py`、`probe59.py`、`hold59.py`，在首次 DWG 读回前冻结 2 个输入、指标及 28 个端子模块摘要。两次 `pnpm live-smoke --engineering <隔离副本> --authorize-write` 均报告 0 edits、原文件摘要未变。未提供编辑计划。`frozen_score59.py` 对首测使用的 28 个模块重新校验摘要，含恢复为冻结内容的局部分区脚本副本。结果见 `holdout.json`、`score8.json`、`score16.json`。揭盲后运行 `features.py`、`context*.py`、`retest.py`，8 份原生读回的旧候选字段不变，新增一组 4 个中段接触提示。
- `trial59.py`、`native59.py` 核对 2 份四文件基准、两套相邻及一套微小断线的受损和恢复读回，3 份受损的分区记录都变化，3 份恢复与基准一致。`cross59.py` 独立计算 12 组传递闭包并交叉枚举 65,536 种构造组合。两份工程各以三种构造登记复核，核对项数及严格接点冲突符合期望。`branch59.py` 比对 8 个二进制 DXF 分支，未覆盖源文件。原始日志见 `native.log`、`cross59.log`、`branch59.log`。
- `uv run --project cader-mcp pytest -q` 分区专项 17 项，含 729 个四节点图穷举和全部更短核对集反证。先行全量 Python 3,660 项。增加横线中段提示后端子专项 18 个文件 442 项，`uv run --project cader-mcp pytest -q cader-mcp/tests` 3,661 项，`pnpm test` 2,430 项，均通过。`pnpm typecheck`、`pnpm smoke`、`uv run --project cader-mcp cader-mcp smoke`、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp` 与 benchmark 端子、清册模块检查通过。见 `qa/` 和 `qa2/`。
- `report59.py` 和 `node .cader/runs/p359-20261228/test.mjs` 已在离线 Chrome 核对筛选 98、30、63、5、0 行，切换组合 65,536、32,768 和 1，核对 118 处本机链接。未将构造输入、历史复测或空白表作现场签认。

- 最终版 `verify_native.py` 重新载入 8 组四文件记录，基准报告与空白表来源一致，两个工程的分区结果与之前的重建相符。`node docs/development/atlas/build.mjs --verify` 核验 63 阶段、420 项指标，缺失与警告均为零。本轮仅本地验证，未执行远端 CI。

### P3.60 · 2026-12-28 · [#32](https://github.com/codesknight/Cader/issues/32) · Milestone 3

Node 24.9.0、pnpm 11.28.5、Python 3.11.15。本机下列相对证据均在 `.cader/runs/p360-20261228/`。

- `uv run --project cader-mcp pytest -q cader-mcp/tests/test_terminal_leads.py cader-mcp/tests/test_terminal_cores.py cader-mcp/tests/test_native_dxf.py` 53 项。组合路径增加重复引脚反例后引线文件 4 项重过。全量 `uv run --project cader-mcp pytest -q cader-mcp/tests` 两次均 3,669 项通过，见 `qa/final.log`。`uv run --project cader-mcp ruff check cader-mcp` 与 `uv run --project cader-mcp ruff format --check cader-mcp` 通过，benchmark/terminal*.py 与 cable_schedule.py 共 31 文件按 cader-mcp/pyproject.toml lint 和格式复查通过。
- `pnpm typecheck`、`pnpm test` 2,430 项、`pnpm smoke`、`uv run --project cader-mcp cader-mcp smoke` 均通过，见 `qa/results.log`。组件 smoke 未运行真实模型、付费 API 或完整 DSH app profile。
- 仓库根下用项目 Python 执行私有脚本 `base60.py`、`survey60.py`、`expand60.py`、`confirm60.py`。16 份既有原生读回核对摘要。每图每类取首个 ARC、LWPOLYLINE 或 POLYLINE 的首段起点，30 项中 25 个自身端点命中、4 隐藏、1 不支持。独立构造圆弧跨零、反法向、凸度和内部接触用例。已知基准 11、18、166 条引线全部逐项恢复，每批至多 8 处，合计 26 批，详见 `final60.log`、`confirmed.json`。这些是受控回放，不能外推工程族成功率。
- 原生 CAD 试验以 `pnpm live-smoke --engineering <隔离副本.dwg> --authorize-write --edits <含摘要计划.json>` 执行。首两图注入及恢复均通过。第三图首次中止，无目标写出。修复后新建独立副本再做注入、求解、核对逆操作、恢复及原生复读。三图共 12 处，6 次成功写后复开，最大几何偏差 0。见 `native/audit38.json`、`native/audit41.json`、`verified/audit43.json` 和 `confirm.log`。未证明真实芯号、全图电气、打印或现场签认。
- `node .cader/runs/p360-20261228/test.mjs` 在本机隔离 Chrome 中核对复核页，五档筛选分别为 6、46、40、3、3，空搜索结果为 0，20 个文件链接全部存在。

- 同步双语 CLI 手册后再次执行 `pnpm typecheck`、`pnpm test`，2,430 项全部通过。`node docs/development/atlas/build.mjs --verify` 复核 64 阶段、426 项指标，缺失 0，无告警。远端 CI 未运行。

### P3.61 · 2026-12-28 · [#32](https://github.com/codesknight/Cader/issues/32) · Milestone 3

Node 24.9.0、pnpm 11.28.5、Python 3.11.15。以下原始文件均在本机 `.cader/runs/p361-20261228/`。敏感值和工程图不入库。

- `uv run --project cader-mcp pytest -q cader-mcp/tests/test_terminal_blind.py cader-mcp/tests/test_terminal_cores.py` 18 项通过。含两种线段存储方向、重复候选、横线、图层锁、同几何排互证、嵌套变换、接点位置不符、换芯、错签、改版和摘要不符。签名用例临时生成两把测试密钥和模拟 DWG 文件头，不证明现场签认。
- `pnpm typecheck`、`pnpm test` 2,430 项、`pnpm smoke`、`uv run --project cader-mcp cader-mcp smoke`、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp pytest -q cader-mcp/tests` 3,678 项通过。benchmark 端子和电缆清册模块 lint 与格式检查通过。见 `qa/results.log`。未调用真实付费模型或完整 DSH app profile。
- 本机 `python .cader/runs/p361-20261228/field61.py` 使用既有只读解析依赖。项目 Python 运行 `inventory61.py`、`semantics61.py`、`source61.py` 复核已知图纸及旧项目来源。结果保存在 `field.json`、`inventory.json`、`placements16.json` 和 `junctions8.json`。
- 原生试验执行 `solve61.py first` 后才运行 `check61.py first` 和 `live61.py prep`。通过 `pnpm live-smoke --engineering <受损隔离副本.dwg> --authorize-write --edits <冻结计划.json>` 逐份写入。三份均复开通过，最大偏差 1.4211×10⁻¹³，低于既有 10⁻⁸ 容差。见 `native/audit38.json`、`native/audit41.json`、`native/audit43.json`。最终算法重算的三份方案与首次方案摘要完全相同。
- 私有离线脚本 `challenge61.py`、`holdout61.py`、`last61.py` 分别使用种子 361、149113、780231，每组 1 至 8 个注入，末批未参与规则调整。96 组初测 91 组完整，最终回放 95 组。192 组首次 184 组完整，最终回放 188 组。末批 240 组有 234 组完整，去重见 `verify61.py`、`quality.json`、`unresolved.log`。不得把这些故障组合算作独立图纸。16 份无注入对照均无提议。
- `node .cader/runs/p361-20261228/test.mjs` 本机隔离 Chrome 验证 346 个位置、图组筛选、引脚筛选、冲突筛选、无结果搜索和 19 个文件链接，均通过。

- `node docs/development/atlas/build.mjs --verify` 核验 65 个阶段、432 项指标，缺失 0，无告警。尚未执行远端 CI。

### P3.62 · 2026-12-28 · [#32](https://github.com/codesknight/Cader/issues/32) · Milestone 3

Node 24.9.0、pnpm 11.28.5、Python 3.11.15。相对证据根为本机 `.cader/runs/p362-20261228/`。未启用付费模型或完整 DSH app profile。

- `uv run --project cader-mcp pytest -q cader-mcp/tests/test_terminal_blind.py cader-mcp/tests/test_terminal_banks.py` 98 项通过。正式全量 `uv run --project cader-mcp pytest -q cader-mcp/tests` 3,688 项、`pnpm test` 2,430 项通过。另执行 `pnpm typecheck`、`pnpm smoke`、`uv run --project cader-mcp cader-mcp smoke`、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`，均通过。benchmark 全部 terminal*.py 和 cable_schedule.py 单独 lint、格式检查通过。见 `qa/results.log`。
- 项目 Python 执行 `focus.py`、`replay2.py`，三图分别按 P3.61 既有注入重放 96、192、240 组，整组通过分别为 96、191、240。另用种子 942862 新注入 144 组，648 端点全对。四批均未检出错误提议。16 个既有未注入模型无建议。见 `replay2.log`。受控 DXF 运行 `expandjoint.py`，48 组内存恢复后与预留模型独立核对全模型标签，输入保持原样。见 `joint-cases.json`。
- `blind.py freeze`、`pnpm live-smoke --engineering <新来源副本.dwg> --authorize-write`、`blind.py <组号> <锁摘要>`。两图原件不变，复用首轮读回，首次端子定位均未通过。见 `lock.json`、`score10.json`、`score15.json` 和保留的 `score15.log`、`score15frozen.log`。
- 原生执行 `pnpm live-smoke --engineering <隔离副本.dwg> --authorize-write --edits <摘要绑定计划.json>`。注入、求解、冻结、核验、恢复、对账过程见 `live62.py`、`verify62.py`、`native/audit.log`、`native/reconciled.json` 和 `native/audit.json`。在 8 处修复中 5 处使用两排对齐证据，复开最大坐标偏差为 0。
- `pnpm live-smoke --engineering <副本.dwg> --authorize-write --proof-window <相同窗口> --proof-monochrome` 共 4 份。首次纵向尺寸限制和实际差异均保留。执行 `control62.py`、`pdftoppm -gray -r 144 -singlefile`、`inspectplot.py`。原始和恢复校样在 72 与 144 dpi 有差异，严格验收失败。见 `native/proof.json`、`control.json` 和 `pop.log`。
- `node .cader/runs/p362-20261228/test.mjs` 在隔离 Chrome 验证 18 行数据、预览切换和 13 个本地文件链接，全部通过。

- `node docs/development/atlas/build.mjs --verify` 核对 66 阶段、438 项指标，缺失 0，无告警。远端 CI 未执行。

### P3.63 · 2026-12-28 · [#32](https://github.com/codesknight/Cader/issues/32) · Milestone 3

私有根目录为 `.cader/runs/p363-20261228/`，下称 R。所有现场文件与日志只保存在本机。控制试验使用前批固定源文件和私有计划，不能用公开夹具替代。

- `uv run --project cader-mcp ruff check cader-mcp` 初次 I001，按项目配置修正导入后通过，见 R/qa/lint2.log。`uv run --project cader-mcp ruff format --check cader-mcp` 462 份通过。对 benchmark/terminal*.py 和 benchmark/cable_schedule.py 执行 `uv run --project cader-mcp ruff check --config cader-mcp/pyproject.toml` 和 `uv run --project cader-mcp ruff format --check`，37 份通过。
- 双排夹具首次定向测试 45 过、1 失败，修改相邻编号窗口重叠的夹具后，`uv run --project cader-mcp pytest -q cader-mcp/tests` 全量 3,696 过。`pnpm typecheck`、`pnpm test` 2,430 过。`uv run --project cader-mcp cader-mcp smoke` 离线协议通过，仍有 lifespan 字段定义告警。`pnpm smoke` 通过 DSH 组件夹具。未运行完整 app profile、远端 CI 或真实模型。
- 私有脚本使用 cader-mcp 虚拟环境。R/details.py 仅读两份固定原生读回和 16 份历史图，新图分别提取 5 行与 1 排 6 孔，旧图新增命中 0。R/replay.py 对三张已知图运行初始 96、保留 192、后续 240、追加 144 组，分别恢复 432、864、1,080、648 个端点，误提案 0。追加批复用种子 942862。无注入对照 16/16 无提案。R/legacy.py 核对两组四文件摘要、16 个未答问题、98 个待核端子及 4 组双分支。
- 真实 AutoCAD 使用 `pnpm live-smoke --engineering <隔离副本.dwg> --authorize-write --edits <绑定计划.json>`。R/run63.ps1 与 R/mirror.ps1 各注入、冻结诊断、比对逆操作、修复、重开。两排试验首次严格摘要对账失败，另跑只读 R/diff6.py 及 R/mirror.py audit。最大漂移 3.64×10⁻¹²，两个试验各 2,509 个非目标实体核对一致。用 `pnpm live-smoke --engineering <副本.dwg> --authorize-write --proof-window <窗口> --proof-monochrome` 获取两张新图局部和两轮修复前后共 6 份 PDF。R/verifyprint.py 比较原案例的新旧基准、恢复图的字符位置，独立 `pdftoppm -gray -r 144 -singlefile` 对照零差异。
- R/runjoint.py 在两份真实模型的副本注入一对跨页互换与一条新增短接线，2/2 联合复原并重开 DXF，额外新增负例 2/2 拒绝。R/page63.ps1 注入跨页文字后，修正回执路径并核对逆操作，R/pagerestore.ps1 仅执行剩余恢复。原生副本分别复核 176、336 条引用，差异 0。未在原生图中新增或删除短接线。
- `node .cader/runs/p363-20261228/test.mjs` 核对 98 行、筛选交集、图样切换与 24 个链接通过。`node docs/development/atlas/build.mjs --verify` 核对 67 阶段、444 项指标，无缺失和告警。

### P3.64 · 2026-12-28 · [#32](https://github.com/codesknight/Cader/issues/32) · Milestone 3

本机证据根 R 为 `.cader/runs/p364-20261228/`。Node 24.9.0、pnpm 11.28.5、Python 3.11.15、uv 0.11.15。未使用付费模型或完整 DSH app profile。

- `pnpm typecheck`、`pnpm test` 2,434 项、`pnpm smoke` 通过。DSH smoke 为组件夹具。另用 `node --test --test-name-pattern="terminal review|terminal diagnosis|local engineering import|CLI help and invalid exec" dist/tests/unit/terminal-review.test.js dist/tests/unit/interactive.test.js dist/tests/unit/task-failures.test.js` 6 项通过，含 DSH 确定性流、禁用工具、取消、路径与历史隔离、报告字段与摘要核验。见 R/qa。
- `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp` 468 文件、`uv run --project cader-mcp pytest -q cader-mcp/tests` 3,719 项通过。`uv run --project cader-mcp cader-mcp smoke` 离线协议通过，原 lifespan 告警保留。对 benchmark 下 terminal*.py、eagle_holdout.py 和 cable_schedule.py 执行 `uv run --project cader-mcp ruff check --config cader-mcp/pyproject.toml` 与 `uv run --project cader-mcp ruff format --check` 共 38 份通过，额外格式检查差异见 [bugs](bugs.md)。
- 项目 Python 运行 R/scope.py、select64.py、freeze64.py，锁摘要前缀 4fc068f78b64。R/score64.py public 首次中断，见 first.log。R/isolated.py 使用冻结算法逐图复现。按 [benchmark](../../benchmark/README.md) 执行 `uv run --project cader-mcp python benchmark/eagle_holdout.py "$data" "$data/score-p364.json" --p364`，与 isolated.json、reproduce.json 反序列化一致。7/9 图准入，623/649 组恢复。`uv run --project cader-mcp pytest -q cader-mcp/tests/test_eagle_holdout.py cader-mcp/tests/test_engineering.py` 61 项通过。
- 真实 AutoCAD 执行 `pnpm live-smoke --engineering <隔离副本.dwg> --authorize-write --terminal-review`。六份新来源五份读回，按 R/score64.py 逐图核对原件、导出和冻结识别计数。第六份缺 ENDSEC。另三份已知受损副本与历史方案按 R/check-control.py 核实 12/12 个图元与端点侧，全程无 DWG 改图。R/compat.py 通过旧导入路径和新诊断回放已知图 672 组 3,024 个端点，核对象和方向，不计入陌生工程。
- `pnpm cader drawing --input <已读回.dxf> --permissions workspace-write --terminal-review` 得到四项候选，改动为零。`node .cader/runs/p364-20261228/session.mjs` 以同一真实 DXF、实际 Python 进程与确定性模型运行交互 `/drawing --terminal-review --explain`，验证四项候选、一次无工具 DSH 回合，无文件名或报告路径进入提示。见 session.log。
- 本机执行 R/field 下的 joint.py、archive.py、fieldocr.ps1 内命令及 check.py。复现方法见 R/field/README.md，局部枚举与 OCR 计数见 intersection.json、summary.json。云盘和邮件两轮关键词检索未取得签认依据。`python R/report.py`（项目 Python）核验归档与成果，`node .cader/runs/p364-20261228/test.mjs` 隔离 Chrome 核对四张表、21 行与 18 个本地链接通过。
- `node docs/development/atlas/build.mjs --verify` 检查 68 个阶段、452 项指标，无缺失或告警。R/links.py 逐项核对中英文手册各 77 个相对链接及锚点，另核对研究说明、日报、路线和档案共 133 个相对链接，均能定位。R/qa/links.log 保留计数。

### P3.65 · 2026-12-28 · [#32](https://github.com/codesknight/Cader/issues/32) · Milestone 3

R 为本机 `.cader/runs/p365-20261228/`。Node 24.9.0、pnpm 11.28.5、uv 锁定环境。新增 corpus 测试纳入 CI。详细范围见[当日记录](2026-12-28.md#p365-跨工程语义理解与自主诊断)和[基准步骤](../../benchmark/README.md#p365--跨工程诊断和整图复核)。

- `pnpm typecheck`、`pnpm test` 2,436 项、`pnpm smoke` 通过。另以 `node --test dist/tests/unit/terminal-review.test.js dist/tests/unit/interactive.test.js` 通过 24 项。覆盖权限变化、确认、任务消费、文件变化、失效与未知结果。DSH 为组件及确定性测试，未调用真实付费模型或完整 app profile。
- `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp` 478 文件、`uv run --project cader-mcp pytest -q cader-mcp/tests` 3,821 项、`uv run --project cader-mcp cader-mcp smoke` 离线协议均通过。首轮 3,804 项后增加接触及计划绑定回归。另按 cader-mcp 配置对 benchmark 下六个改动脚本运行 Ruff，六份格式通过，导入顺序修正后检查通过。见 R/qa 下 final-*、[排障记录](bugs.md)。
- 项目 Python 执行 R/freeze.py 固化代码及输入，再执行 `python benchmark/eagle_holdout.py <R/public> <新输出> --p365`。R/first.json 和 R/joints/reproduce.json 一致。R/joints/regress.py、four.py、verify_proj.py 复核旧错误、五批双断线和四份投影几何及编辑。四臂相关六个测试文件共 125 项通过。一次只统计相同的受损摘要，1,551 组包含本次 88 组。
- 四张新图按 R/check.py 和基准步骤，分别调用 `pnpm live-smoke --engineering <副本> --authorize-write` 配合 `--save-dwg`、两次 `--edits`、干净另存和四次 `--proof-window ... --proof-monochrome`，共 32 份真实 AutoCAD 成功回执。执行 `uv run --project cader-mcp --no-sync python benchmark/eagle_acceptance.py .cader/runs/p365-20261228 1 2 3 5` 验证 16 张 A3 及 4 组 DWG 链。见 R/new 与 R/multi/eagle-acceptance.json。
- `pnpm live-smoke --engineering <异常副本> --authorize-write --terminal-review` 如期退出 1。R/native/check.py model01 与 replay.py 核对五份源摘要、三份观测摘要、5,686 个句柄与类型，确认无有效数据库回执。七处重线用现有真实读回独立复查，见 R/multi/classified.json。
- `pnpm cader drawing --input <已读回.dxf> --permissions workspace-write --terminal-plan` 产生 4 项候选、0 次改动。`node .cader/runs/p365-20261228/session.mjs session3` 用真实 DXF、交互会话和本机 Python，篡改编辑文件后拒绝，再规划、单独确认修复及撤销各四处，重复请求拒绝。零模型调用。另用 live-smoke 真实 DWG 规划 3 份历史对照，1 份按已核方案修复、复开、撤销再复开，2 份阻断。编辑摘要校验上线后在独立副本重新验证该正对照。见 R/qa/*38.log、plan41.log、plan43.log。
- R/field/verify.py 重新绑定 16 个空项和三处路径，R/field/legacy.py 按摘要解析 11 DOC 的 47,454 个 UTF-16 单元与 7 XLS 的 33 张表、1,596 个字符串单元格。43 个目标电缆码和 6 个交集码均无命中。Drive 与邮件检索未取得签认。实际新增实测为 0。
- 项目 Python 执行 R/report.py，重查候选及模拟指纹、实机输出、校样和回执。Node 执行 R/test.mjs，用隔离无头 Chrome 核对四表 21 行和 25 个本机链接。R/links.py 核对中英文手册各 77 个及研究文档 144 个相对链接和锚点，无失效。`node docs/development/atlas/build.mjs --verify` 核对 69 阶段、462 项指标，零缺失、零警告。

### P3.66 · 2026-12-28 · [#32](https://github.com/codesknight/Cader/issues/32)

[当日实施与限制](2026-12-28.md#p366-原生异常与端子自动复检) · [基准步骤](../../benchmark/README.md#p366--四向接点复杂设备与端子自动复检)。R 为本机 `.cader/runs/p366-20261228/`，H 为 R/holdout。使用 Node 24.9.0、pnpm 11.28.5 和 cader-mcp 锁定环境。

- `pnpm typecheck`、`pnpm test` 2,437 项和 `pnpm smoke` 通过。另运行交互、端子和任务失败专项共 16 项。DSH 组件和确定性测试，未测付费模型与完整 app profile。
- `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp` 487 文件、`uv run --project cader-mcp pytest -q cader-mcp/tests` 3,906 项和 `uv run --project cader-mcp cader-mcp smoke` 均通过。按 cader-mcp 配置另查 7 份 benchmark 脚本，Ruff 与格式通过。原生块、端子和四臂专项纳入 corpus 测试。见 R/qa/final-*.log。
- 用项目 Python 执行 `benchmark/terminal_stem_cases.py` 重算 144 组夹具。R/semantics/inspect.py 及 extra/compare_replays.py 核对 74 组源与读回，另查 5 份受控对照。端子专项含净空和身份校验 87 项通过。用 `pnpm cader drawing` 分别执行 `--terminal-plan` 和附带 `--terminal-check` 的修复、撤销。另执行 `node .cader/runs/p366-20261228/session.mjs session3`，本机 DXF、真实交互路由，零模型调用。
- 用 `pnpm live-smoke --engineering <隔离副本> --authorize-write` 及 `--terminal-review` 检查主图和归档备份，均按预期失败，未产生有效整库回执。R/native/anchor_check.py、backup_compare.py 和 independent_geometry.py 交叉复核。另有一次隔离的清理损失试验，未保存 DWG。用同一入口对历史正对照分别规划、修复并复检、独立读回、撤销并复检、再读回。首次撤销写后校验失败经对账确认后，在全新副本上五步均通过。最终净空检查加入后，使用 R/recheck.py 对两份保留实机读回离线重验通过，未重放旧请求。
- 项目 Python 执行 `benchmark/eagle_four_arm.py <H/public> <新目录>`，复核首测、同题改进与隔离夹具。用 H/retained.py 重跑旧 1,551 组，H/labels.py 核对 54 对可解析原件和 442 组反例。3 例转换副本按基准调用 24 次真实 AutoCAD，另执行 `benchmark/eagle_acceptance.py <H> 6 7 8` 复核 12 份 PDF、连接、块、几何、文字、撤销和回执链。

- 项目 Python 运行 R/report.py，Node 执行 R/test.mjs，隔离无头 Chrome 核对本机三表 8 行及 24 个文件链接。R/links.py 核对中英文手册各 77 项和研究文档 159 个相对链接及锚点。首次 `node docs/development/atlas/build.mjs --verify` 提示已存在下一轮原料而缺阶段综述，补充真实首测后重验 71 阶段、474 项指标，无缺失和警告。

### P3.67 首测 · 2026-12-28 · [#32](https://github.com/codesknight/Cader/issues/32)

使用本机项目 Python 执行私有目录 `.cader/runs/p367-20261228/holdout/` 下 freeze.py、evaluate.py 和 review.py，保留 11 对输入首次预测、板端核对、49 组单处三臂、11 组双处三臂及 1 处四臂结果。参见[首测记录](2026-12-28.md#p367-异源多分叉盲测)。未将揭盲后的子集枚举或离线对照当作自动修复。

### P3.66 CI 环境复验 · 2026-12-28 · [#32](https://github.com/codesknight/Cader/issues/32)

为避免此前开发机的可选依赖遮蔽默认环境问题，指定独立 `UV_PROJECT_ENVIRONMENT` 并依次执行 `uv sync --project cader-mcp --locked`、`uv run --project cader-mcp --locked pytest -q cader-mcp/tests --tb=short`。首次收集失败，更正导入顺序后 904 项通过，408 项因条件不足跳过。另执行 `uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_terminal_contacts.py`，8 项通过，Ruff 和格式检查通过。详见 P3.66 的 qa/before-base.log、after-base.log 和 after-corpus.log。

### P3.67 · 2026-12-28 · [#32](https://github.com/codesknight/Cader/issues/32)

[当日记录](2026-12-28.md#p367--受控副本和只读诊断) · [复现参数](../../benchmark/README.md#p367--同段多接点与四态核对)。R 为本机 `.cader/runs/p367-20261228/`，H 为 R/holdout。Node 24.9.0、pnpm 11.28.5 和项目 Python。未经授权的图纸、内容、密钥及原始日志均不入库。

- 用项目 Python 执行 `benchmark/eagle_multi.py <H/public> <新目录>`。predictions、results 和 multi 三份汇总与 first 逐字节相同。旧输入、局部复用和敏感性分析见 H/freeze.json、segments.json。投影 `p367-1` 和 `p367-2`，逐例 `pnpm live-smoke --engineering <隔离副本> --authorize-write` 完成另存、6 端点修改、6 端点撤销、干净另存和四次单色校样。16 次全部成功。`benchmark/eagle_acceptance.py <H> 1 2 --p367` 复核几何、连接、可见性和 8 张 A3。重复 NAME 可见性收紧后再次离线核对相同证据，见 H/checked-acceptance.log。相关三文件专项 81 项通过。
- `pnpm live-smoke --engineering <新副本> --authorize-write --terminal-review` 原生主图按预期退出 1，实际失败报告含只读汇总、零修复零删除，输入及副本摘要不变。见 R/native/summary.log。主备归档读回用 R/native/product_validation_final.py 和 R/native/offline.mjs 在独立目录模拟失败链，宿主检查通过。测试脚本中的本地输入和已保存回执不代表再一次真实 CAD 运行。会话测试验证 `--explain` 失败不送模型。
- R/semantics 中 `public.py public3` 复核 4 个新结构和 6 个历史重点样本，`fixture_public.py confirmed-fixture.json` 对照 168 项。旧 74 份回放与 compare74.py 复核均为 0 对，原有字段不变。额外收紧同层要求后再复核 6 份有排或轴网图，其余无排不进入该规则。侧线专项 20 项通过。
- 首轮 `pnpm typecheck` 和 `pnpm test` 2,439 项、`pnpm smoke` 通过。补充跨空间核对和二进制截断检查后，用 `node --test dist/tests/unit/native-failure.test.js dist/tests/unit/interactive.test.js dist/tests/unit/terminal-review.test.js` 通过 27 项。仅组件和确定性测试，未运行付费模型或完整 app profile。首轮 `uv run --project cader-mcp pytest -q cader-mcp/tests` 3,960 项通过。基础环境仅收集新增三文件，4 通过、32 跳过，启用 corpus 后全量执行。

- 最终复验 `pnpm typecheck`、`pnpm test` 2,439 项、`pnpm smoke`、`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp` 492 个文件、`uv run --project cader-mcp pytest -q cader-mcp/tests` 3,976 项、`uv run --project cader-mcp cader-mcp smoke` 通过。按 cader-mcp 配置检查另 4 个 benchmark 脚本，Ruff 和格式通过。见 R/qa/confirmed-*.log。
- `node .cader/runs/p367-20261228/session.mjs observed` 用新宿主检查实际失败证据并回放交互，0 次模型请求、0 次重新派发，修复和撤销均无待执行任务。R/report.py 与 R/test.mjs 离线重新核对首测、实机内容、校样哈希和本机三张表 7 行、18 个链接。R/links.py 核对中英文手册各 77 个和研究文档 166 个相对链接与锚点。运行 `node docs/development/atlas/build.mjs --verify`，71 阶段、478 项指标，无缺失、无警告。

## P3.68 本机核查与实机失败对账

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · [当日记录](2026-12-28.md#p368-多引线核查任务与截断定位)。R 为本机 `.cader/runs/p368-20261228/`。Python 专项使用项目环境。未调用付费模型、真实模型或完整 DSH app profile。

- `pnpm live-smoke --engineering <全新隔离副本> --authorize-write --terminal-review` 两份旧 AC1021 各做两版探针试验，共 4 次。4 次均退出 1，独立核对输入、抽查及失败证据。改版后 2/2 返回 `native_truncation`，均未产出成功回执或模型索引。`python R/native/independent_slots.py` 核验两路可读标识、类型及原先各漏记的 37 项。`node R/check-cut.mjs probe`、`node R/check-cut.mjs slots` 复查 4 次中断。`node R/cut-session.mjs <新目录> <0或1>` 回放两份改版结果，含 `--explain` 仍失败，0 次模型调用，无重试或写入。原生 6 文件定向 pytest 183 项通过。
- `python R/semantics/replay.py first` 对比 4 份近期与 74 份旧图报告，除新增上下文字段外相同。旧 168 个构造对照全部禁写。多引线定向 126 项通过，18 项未选。Python 工程入口定向 4 项通过，47 项未选。宿主 `node R/replay.mjs` 复验 78/78。`node R/session.mjs session2` 通过交互宿主和 Python 读取 4 份 DXF，摘要与首轮一致，模型请求为 0，应用和撤销均被阻断。
- `pnpm live-smoke --engineering <全新隔离副本> --authorize-write --terminal-plan` 在 4 份同源 DWG 上实测。3 份待补证，另 1 份因依赖阻断退出 1，均核对两级工作图及源摘要，0 个编辑文件。详见 R/dwg-plan/audit.json。上述 8 次实机无另存、撤销或打印。
- 按 [benchmark/README](../../benchmark/README.md#p368-四臂交叉分区核对) 执行 `benchmark/eagle_crossings.py`，`python R/holdout/check.py crossings.json` 确认 61+3+2 份损伤摘要一致。与历史判定对照，6 组可分区统计，预期接触结果全部一致。默认环境专项 27 项、已安装 corpus 环境相关测试 198 项通过。另建隔离 corpus 环境时离线缓存缺少 pdfminer-six 20260107，未完成该次装配。
- `node --test dist/tests/unit/terminal-followup.test.js dist/tests/unit/terminal-review.test.js dist/tests/unit/native-failure.test.js dist/tests/unit/interactive.test.js` 33 项通过。基础 Python 环境使用 `uv run --project cader-mcp --locked pytest -q` 另查 test_terminal_lateral、test_eagle_crossings、test_native_truncation、test_native_entity_slots 和 test_engineering，75 通过、24 跳过。

- 最终 `pnpm typecheck`、`pnpm test` 2,445 项、`pnpm smoke` 通过。`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp` 498 文件、`uv run --project cader-mcp pytest -q cader-mcp/tests` 4,096 项、`uv run --project cader-mcp cader-mcp smoke` 通过。另用项目配置检查 benchmark/eagle_crossings.py，Ruff 和格式均通过。见 R/qa/final-*.log。
- `python R/report.py` 复验本机 review.html 三张表 9 行、13 个证据链接。R/links.py 核对两份手册各 77 个、其他文档 175 个相对链接与锚点。第一次 `node docs/development/atlas/build.mjs --verify` 因新阶段标题层级误用三级，报告缺少综述。修正为二级后重验 72 阶段、483 项指标，零缺失零警告。见 R/qa/atlas.log 和 atlas2.log。

## P3.69 只读补录与四臂复核

[实施](2026-12-28.md#p369-空名块索引与四臂盲测) · [工作项 #32](https://github.com/codesknight/Cader/issues/32)。R 为本机 `.cader/runs/p369-20261228/`，H 为 R/holdout。Python 专项使用 cader-mcp 本地解释器。

- `python -I R/blocks/verify.py index2` 复核 21 份空名块图，首尾、逐项原始身份、所属、顺序、非空名块及禁写检查通过。旧首轮仅 9 份通过，保留 index1。`python -I R/blocks/aggregate.py summary-recheck.json` 同口径另存复核。追加抽查 22/27 可用。空名块专项首轮 22 通过、2 失败，支持 HATCH 与 LWPOLYLINE 后关联 5 个文件 199 通过。后补排序键回归，和四臂及供电定向用例共 73 项通过。
- 两份异常图、一个空名块样本分别使用 `pnpm live-smoke --engineering <新副本> --authorize-write`。前两份附加 `--terminal-review`，均退出 1。后一份用 `--terminal-plan`，退出 0 且只读。原生历史 7 文件 206 项通过。`python R/native/independent_identity.py` 独立复核原生比对及审计。`python R/native/offline_replay.py fixture1` 在禁止调用外部进程的情况下回放 2 份旧 BLOCKS 与 2 份本轮 ENTITIES 的失败，4/4 一致。隔离基础环境用已有 Python 3.11.15 运行 test_native_entity_identity、test_native_truncation、test_native_entity_slots，69 通过、24 跳过。
- `node R/session.mjs session` 4 份 DXF 在交互宿主与 Python 路径下只读核查。空名块提示、12 对侧线和对照均通过。8 次应用和撤销请求均被阻断，未触发模型。`node --test dist/tests/unit/native-block-index.test.js dist/tests/unit/terminal-followup.test.js` 重新编译后 8 项通过。
- [Watterott 基准](../../benchmark/README.md#p369-watterott-四臂盲测与派生副本)先在 H/registered.json 封存来源、规则和既有摘要，固定 46 对、92 个文件。初次执行见 H/first。`python -B benchmark/eagle_p369.py <H/public> <H/replay>` 复核 predictions、results、audit 三份输出逐字节相同。`python -B benchmark/eagle_supply_review.py <H> <H/post2.json>` 对全部 23 处复测，和 post1 相同。EAGLE 相关定向 216 项通过。基础环境禁止加载 corpus 时 16 项通过、2 项按需跳过。
- 对两份派生图各运行 8 次 `pnpm live-smoke --engineering <私有输入> --authorize-write`。分别做受损另存、修复、撤销、干净另存及四态校样。每步检查摘要和复开，四态统一窗口 `20,0,240,170` 与单色打印。16 次均核对通过。`python -B benchmark/eagle_acceptance.py <H> 9 10` 验证整图覆盖、连接、文字位置和 72/144 dpi 差分。另用 H/offline/previous.py 重验历史 P3.65 四例、P3.66 三例、P3.67 两例，9/9 通过，无实机重放。连同原生组，本轮实机共 19 次，17 次成功、2 次原生失败。未调用付费模型或完整 DSH app profile。
- `pnpm typecheck`、`pnpm test` 2,447 项、`pnpm smoke` 通过。`uv run --project cader-mcp ruff check cader-mcp` 首轮 B904，见 qa/final-ruff.log。`uv run --project cader-mcp ruff format --check cader-mcp` 504 文件、`uv run --project cader-mcp pytest -q cader-mcp/tests` 4,185 项、`uv run --project cader-mcp cader-mcp smoke` 通过。另按项目配置检查 6 个基准脚本，Ruff、格式通过。

- 保留异常来源后重跑全部 Python 检查。Ruff 及格式 504 文件通过，pytest 4,185 项通过，Python smoke 和另 6 个基准脚本检查均通过，见 qa/verified-*.log。首轮 TypeScript 定向调用仅收集到原有 6 项，显式编译后完整运行 8 项，见 qa/target2-ts.log。
- `python R/report.py` 重读实机证据、19 次调用中的审计、模型及校样，5 张表 10 行与 16 个本机链接通过核对。R/links.py 检查 7 份文档 337 个相对链接与锚点，均匹配。`node docs/development/atlas/build.mjs --verify` 验证 73 阶段、489 项指标，零缺失、零警告。

## P3.70 逐项身份与四态复验

[实施](2026-12-28.md#p370-无效引用逐项复核与供电接点复验) · [工作项 #32](https://github.com/codesknight/Cader/issues/32)。本机 R 为 `.cader/runs/p370-20261228/`，H 为 R/holdout。专项命令使用 cader-mcp 本地解释器。测试证据与样本保留于私有运行目录。

- `python -I R/blocks/replay.py pass1` 检查 78 + 27 份，结论与原始字段和成员边界一致。基线 6,633 个有名布局、472,570 个成员，追加 4,174 个有名布局、234,400 个成员，指纹未变。空名块专项 56 项通过。用独立目录复核，避免覆盖首轮。
- `node R/session.mjs session1` 以真实本机 DXF 及确定性回调运行 4 次交互规划，均待核、禁止执行及撤销，模型调用为 0。4 个源 DWG 的新副本经 `pnpm live-smoke --engineering <副本> --authorize-write --terminal-plan` 有 3 次成功，索引统计匹配，编辑 0。另 1 次因外部图像定义失败。未重新派发。
- 2 份历史截断 DWG 的新副本各执行一次 `pnpm live-smoke --engineering <副本> --authorize-write --terminal-review`，退出 1。两份均有主导出、第一轮观测、独立副本核对。原件及各副本字节未变，无导入成功回执。`python R/native/independent.py`、`python R/native/hatch_review.py`、`python R/native/replay.py fixed` 核对实机原始记录与 6 组历史回执。原生关联 8 文件 234 通过，无 corpus 环境的 4 个文件 79 通过、42 跳过。
- 实机调用后接入主机可选计数，`node R/check-cut.mjs crosscheck` 离线读取新回执两份，均报告 5，模型索引仍拒绝。主机 2 个测试文件 6 项通过，覆盖更换目标、重复匹配、篡改审计与从属错误。原始实机日志没有事后新增字段。
- [复现方法](../../benchmark/README.md#p370-供电接点揭盲后复验)。按 11、12 号各运行 8 次 `pnpm live-smoke --engineering <副本> --authorize-write`，合计 16 次成功。`python -B benchmark/eagle_acceptance.py <H> 11 12` 核对各 790、797 个实体和 279、285 条文字注释。修复与干净对照、撤销与受损的几何、文字位置和两档像素差均为零。旧批次复读 11/11，专项初次 261 过、1 失败，修复后 262 通过。无首次成绩变更。
- `pnpm typecheck`、`pnpm test` 2,450 项、`pnpm smoke` 通过。`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp` 507 文件、`uv run --project cader-mcp pytest -q cader-mcp/tests` 4,267 项、`uv run --project cader-mcp cader-mcp smoke` 通过。5 个变更基准脚本 Ruff 检查及格式通过。日志见 qa/final-*。
- `python R/report.py` 按源摘要、运行目录和结果文件核对 22 次调用，19 成功、3 失败，5 表 12 行和 21 个本机链接有效。未调用付费模型或完整 DSH app profile。
- 无 corpus 的基础环境另测本轮 3 个新增或扩展的 Python 文件，12 过、40 跳过。`python R/links.py` 检查 7 个文档的相对链接，未发现无效项。`node docs/development/atlas/build.mjs --verify` 通过 74 阶段、495 项指标，缺失和警告均为 0。

## P3.71 多焊盘与只读工具复检

[实施](2026-12-28.md#p371-四臂接点与-agent-四态复检) · [工作项 #32](https://github.com/codesknight/Cader/issues/32)。R 为本机 `.cader/runs/p371-20261228/`，H 为 R/holdout，专项脚本用本地 Python 解释器。实机一共 18 次，16 次成功，2 次原生导入明确失败。运行记录已对账。

- 新家族的三对公开板图超过原读取额度。先执行 `python -I -B H/census.py register`，限定三个已登记文件的大小例外，再按许可和树对象核对、冻结、首测和复读。与旧 112 对没有重复。首测与复读的预测、结果、审计逐字节相同。`python -B benchmark/eagle_p371.py H/public H/investigation/repeat` 复现 3/3 双重准入，共 954 个焊盘，天然 0/3、派生 3/3。两个版本线形相同。揭盲后 `python -B benchmark/eagle_fanout.py H/public H/investigation/postcheck.json` 精确恢复 3/3，原默认规则继续拒绝。专项 31 项通过，旧 13 组 52 态仍可复核。
- 两份 AC1021 隔离副本各运行一次 `pnpm live-smoke --engineering <隔离副本> --authorize-write --terminal-review`，退出 1，均匹配 5 个引用，无修复、无重试。`python -I -B R/native/independent_properties.py`、`python -I -B R/native/controls/coverage.py` 核对首份缺少函数绑定、第二份正常对照直接读取出错。两份分别跳过 30 项异常对象属性，未生成整库索引。原生专项 5 文件 166 项通过，其中新增 45 项。
- `python -I R/semantics/replay.py after1` 对照 4 份冻结图、4 份补充样本和 5 份同源二进制。历史 74 份中 6 份重跑、68 份只查旧记录。72 处待核接触中有 12 处同层渐宽笔画，原始顶点及段宽核验 3 排各 4 个。专项 650 项通过，其中新增 30 项。`node R/session.mjs session1` 和 `session2` 用 4 份真实 DXF 离线核查 `--terminal-plan`，均为 needs_evidence，编辑数及模型回调为 0，执行和撤销均被拦截。通断表第 8、9、10 项及真实线芯待核。
- `python -B benchmark/eagle_projection.py H/public p371-13 H/new/13` 和对应的 14 号生成两种线形投影。各运行 8 次 `pnpm live-smoke --engineering <隔离副本> --authorize-write`，含受损和干净版另存 DWG、绑定后修复、逆操作及四态 `--check`，校样使用 `--proof-window -10,-10,400,275 --proof-monochrome`。`python -B benchmark/eagle_acceptance.py H 13 14` 核对 2,426 / 2,468 个实体、660 / 673 条 SHX 文字。连接对数 2,592 → 2,739、2,695 → 2,847。修复前后两档分别变化 8 和 21 像素，修复对干净、撤销对受损的几何、文字位置和两档像素差均为零。仅验证投影。
- `node benchmark/eagle_agent.mjs <campaign> <case> <fixed-run-id> <fixed-dwg-sha256>` 复核第 9–14 组真实历史回执，6/6 由 DSH 主 Agent 通过一次只读工具调用复检。错运行、错摘要、错样本 3/3 在调用模型前拦截。首次内存反例暴露自洽性问题，增加原生命令、修改范围、正逆模型及前后摘要重算，再复核 6/6 通过。见 agent/replay-*.json。采用确定性模型流，未调用付费模型，未验证完整 DSH app profile。
- `pnpm typecheck`、`pnpm test` 2,457 项、`pnpm smoke` 通过。`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp` 513 文件、`uv run --project cader-mcp pytest -q cader-mcp/tests` 及补充反例后带 `-rs` 的复跑、`uv run --project cader-mcp cader-mcp smoke` 通过。最终 Python 4,388 通过，2 项 Windows 符号链接权限跳过，硬链接用例通过。5 个基准脚本 Ruff 与格式通过。无 corpus 环境首次收集失败，移动可选依赖导入后 4 文件 87 通过、7 跳过。见 qa/confirmed-*、rechecked-*、lean3.log。
- `python R/report.py` 核对本机报告 5 表 15 行、22 个链接，原始文件与私有路径留在运行目录。
- `node docs/development/atlas/build.mjs --verify` 首次发现下轮目录缺少综述。补入实际已收集的 20 个仓库目录统计后通过，76 个阶段、502 个指标、缺失及警告均为 0。两本 CLI 手册各 78 个相对链接匹配。

## P3.72 筛选对照与新工程复验

[实施](2026-12-28.md#p372-设备线号与跨工程四臂盲测) · [#32](https://github.com/codesknight/Cader/issues/32)。R 指本机 `.cader/runs/p372-20261228/`，H 为 R/holdout。研究脚本使用 cader-mcp 本机解释器。18 次实机操作已逐个对账，无未知结果。

- 两个 AC1021 新副本分别运行一次 `pnpm live-smoke --engineering <副本> --authorize-write --terminal-review`。两次退出 1、禁止重试，均未生成成功回执。原件和隔离输入摘要不变。两次各 5 个异常引用，5 组筛选全部通过正常对象双向校准。各有 19 条审计错误，零修复和删除。`python -I -B R/native/independent_selection.py` 按原始序号独立重算，`python -B benchmark/native_reverse_refs.py <首份运行目录短名> <第二份运行目录短名>` 核对两版的 852 / 797 条反向链接，可读 INSERT 分别 814 / 767 均唯一命中。见 native/confirmed-reverse.json。新增筛选 36 项、反向核验 20 项通过。
- `python -B R/semantics/raw_control.py check4` 和 `python -B R/semantics/comparison.py comparison.json` 核对同源 ASCII、二进制两种格式共 16 条显式设备端子至线号引用。74 份旧图按应用标记筛查，3 份进入诊断，分别命中 16、0、0。另有 8 份旧图复读不变。设备专项 42 项通过。`node R/session.mjs session1` 和 `node R/old.mjs old1` 执行 2 + 4 份本机 DXF 交互计划，均为 needs_evidence，模型调用与编辑均为零，申请执行和撤销皆拒绝。8、9、10 项及线芯未作实测确认。
- `python -B H/census.py register` 后按 download、freeze、first、replay 分步执行。取回 70 份公开文件，32,374,628 字节。`python -B benchmark/eagle_p372.py H/public H/final-replay` 对照首次预测、结果、审计和并行实验四份内容完全相同。线形去重为 31 对，天然首测仍是两组 0/9。揭盲后仅 3 处单交叉精确复原。新增 36 项通过，既有 15 组 60 态兼容复读通过。
- 按[复现步骤](../../benchmark/README.md#p372-跨工程四臂首测及反向引用)用编号 15、16 建立隔离投影。每例 8 次 `pnpm live-smoke --engineering <工作副本> --authorize-write`，包含另存、绑定后修复、逆计划回退、独立对照和四态打印。每步确认后再继续。`python -B benchmark/eagle_acceptance.py H 15 16` 核对 362 / 435 个实体和 69 / 87 条 SHX 注释。修复后分别恢复 6 对连接，撤销回到受损态。两例修复前后 72 / 144 dpi 分别变化 13 / 29 像素。修复对干净及撤销对受损的几何、文字位置及两档像素差全为零。
- `node benchmark/eagle_agent.mjs p372-20261228 <编号> <修复运行目录短名> <修复DWG摘要>` 对 15、16 各运行一次。DSH 主 Agent 与确定性模型流各分派一次受限工具，均为 scoped_match，转人工复核，无写权限。未调用付费模型或完整 DSH app profile。`python -B R/report.py` 绑定 18 个独立运行目录，核对本机报告 4 表 8 行数据和 18 条本地链接。
- `pnpm typecheck`、`pnpm smoke` 通过。`pnpm test` 首次 1 项因合成句柄冲突失败，修正后 2,460 项通过。`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp` 519 文件、`uv run --project cader-mcp cader-mcp smoke` 通过。`uv run --project cader-mcp pytest -q cader-mcp/tests` 和附加 `-rs` 的复测均为 4,530 通过、2 项 Windows 链接权限跳过。精简环境 4 文件首次收集失败，修复后 92 通过、9 跳过。7 个变更的基准脚本 Ruff 和格式复测均通过。日志见 qa/full-*、final-*、checked-*、lean2.log。
- `node docs/development/atlas/build.mjs --verify` 校验 76 阶段、507 个指标、901 项证据，缺失和警告均为零。两本 CLI 手册各 78 个相对链接均可解析。

## P3.73 标注引用与图内线号

[实施](2026-12-29.md#p373-线号标注共用与重名) · [工作项 #32](https://github.com/codesknight/Cader/issues/32)。R 为本机 `.cader/runs/p373-20261229/`。所有专项均使用本机解释器，原始结果留在私有目录。

- `python -B -m pytest -q cader-mcp/tests/test_terminal_device_wires.py -p no:cacheprovider --tb=short` 46 项通过，含共用与重名四种组合。`node --test dist/tests/unit/terminal-followup.test.js dist/tests/unit/terminal-review.test.js` 18 项通过。篡改汇总、任务或实例绑定均被拒绝。`node apps/cli/dist/index.js --help` 退出 0，含新增字段。
- `node R/session.mjs trial1` 复读同源 ASCII、二进制 DXF。16 条链与 P3.72 原始报告逐字段一致。分别核对 10 个标注实例，引用次数分布均为 8 个单次及 2 个四次。共用与重名各涉及 8 条且完全重叠。计划均为 needs_evidence，编辑、模型调用为零，执行与撤销均被拒。见 trial1/summary.json。
- `python -I -B R/native/coverage.py` 及 prior_filters.py 离线核对两版默认层 226 / 217 个可读块引用与既有 50 份去重运行脚本。共同候选块名 9 类，尚未测试原生按名筛选。R/semantics 下 zero.py、physical.py 核对两个仅注册应用名的真实负对照。另有 263 份候选筛查中 96 份全读、167 份仅查前缀，不能由前缀阴性推出全图阴性。
- R/holdout 下 tree_verified.py 以已冻结的受损原理图和配套板图做揭盲后实验，6 份中 3 份恢复、3 份拒绝。恢复组保留原有 4 / 4 / 3 处交叉，按独立原件和逆修改核对。见 tree-verified.json。没有新增实机运行，未调用付费模型，未验证完整 DSH app profile。
- `pnpm typecheck`、`pnpm test` 2,461 项、`pnpm smoke` 通过。`uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp` 519 文件、`uv run --project cader-mcp pytest -q -rs cader-mcp/tests` 4,534 项通过，2 项 Windows 链接权限跳过，`uv run --project cader-mcp cader-mcp smoke` 通过。见 qa/full-*、final-*。
- `node docs/development/atlas/build.mjs --verify` 通过，77 阶段、511 项指标、904 个证据路径，缺失和警告均为零。中英文手册各 78 个相对链接有效。

## P3.74 原生筛选与设备证据

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · [实施](2026-12-29.md#p374-块名筛选和设备归属) · [排障](bugs.md#p374-属性错挂与异常块筛选)。在根目录运行，R 为本机 `.cader/runs/p374-20261229`，H 为 P3.72 的 holdout 目录。

1. **真实 CAD 读取**　对同族两版各一份新副本执行 `pnpm live-smoke --engineering <新副本> --authorize-write --terminal-review`。两次各退出 1，均为 ENGINEERING_UNVERIFIED、retry=false，未生成成功清单。源与各副本的摘要不变。原生审计只查各报 19 项错误，修复和删除均为零。两版与此前观测的引用选择、身份和目标记录一致。没有执行图纸编辑或重放。
2. **原生离线对账**　`python -I -B R/native/offline_recheck.py`、`python -B benchmark/native_reverse_refs.py --names <运行一> <运行二>`。两版反向表分别含 852 和 797 条引用，模型共有 583 个可对照实例。9 类名称每版至少 4 个阳性和 52 个阴性样本，默认层共核对 226 和 217 条正常记录。两版 5 个异常引用各自均无匹配。去掉 --names 后新旧两轮结果都与 P3.72 逐字节相同。旧回执缺少筛选附件，加 --names 退出 1。
3. **主 Agent 的离线交互**　`node R/session.mjs healthy1`、`node R/old.mjs earlier1` 验证既有 6 份 DXF。前两份同源导出的 16 条链与历史一致。另用 `python -I -B R/semantics/damaged.py` 生成仅一处 ATTDEF 归属差异的两图，`node R/damaged.mjs bad1` 验证健康图有两条共用标注记录，坏图先要求核对源，均不提供执行或撤销。模型调用数为零。`node R/semantics/mixed.mjs` 保留 3 个有效组合，拦下 11 个冲突。`python -I -B R/semantics/opposite.py` 交叉检查 16 条记录的远端。
4. **揭盲后分叉**　`python -B benchmark/eagle_branches.py H/public R/holdout/confirm` 复现四份首测和六例后验。直接加 -I 会隔离同目录模块，改用正常脚本入口后通过。Mic 三版分别恢复 12、12、9 对，整图 77、77、161 对，保留异网交叉 4、4、3 处。FTDI 三版拒绝。仅内存 XML 往返。未改默认求解器。
5. **回归**　`pnpm typecheck`、`pnpm test`（2,465 通过）、`pnpm smoke` 通过。DSH 组件与确定性模型，未评估完整 app profile。另跑两个端子测试文件 22 项及 CLI 帮助。Python 端 `uv run --project cader-mcp` 分别执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（523 文件）、`cader-mcp smoke` 和 `pytest -q -rs cader-mcp/tests`。首次 4 失败，修复正例后 4,665 通过，Windows 的符号链接和目录链接 2 项跳过。补测工程和反向表 90 项通过。新增反例的一处行宽及基准的字典格式已修正，按仓库根规则重跑两个 benchmark 文件 Ruff 检查、格式均通过。无 corpus 的四文件定向回归 121 通过、3 跳过。
6. **档案**　`python R/links.py` 核查双语手册和开发记录相对链接，`node docs/development/atlas/build.mjs --verify` 核对 78 个阶段。

## P3.75 跨层筛选与四态复检

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · [实施](2026-12-29.md#p375-模型空间对照和次级分叉) · [排障](bugs.md#p375-跨层对照与同图不同接点)。R 为本机 `.cader/runs/p375-20261229`，H 为 R/holdout。

1. **次级分叉与实机**　按[基准步骤](../../benchmark/README.md#p375-模型空间对照与次级分叉)生成 17、18。每份执行 8 次 `pnpm live-smoke --engineering`，涵盖受损另存、4 个端点修改、按实际逆计划退回、独立洁净另存及四次校样。16 份成功回执，源摘要未变。用 `python -B benchmark/eagle_acceptance.py H 17 18` 比对。原有 65/77、152/161，修复后各自增加 12 和 9 对，回退到原数，各态额外连接均为零。两个对照组均逐一核对 362、435 个实体，最大几何漂移为零。图中文字用 69、87 条带位置的 SHX 批注复核。
2. **只读 Agent**　`node benchmark/eagle_agent.mjs p375-20261229 <编号> <修复运行短名> <修复件摘要>`。两次均为 1 个确定性模型流、1 次工具派发、scoped_match、human_review。修复前后 PDFium 72、144 dpi 分别变化 9、33 像素。另用 `python -I -B H/location.py` 复核 Poppler 6、11 像素，独立配准最大残差小于 0.071 pt，变化像素中心到计划线段的最远距离小于 0.68 pt。两个渲染器各自的修复对洁净、回退对受损都为零像素差。输出整图目视核查，无外框裁切。技术文字局部密集，未作可读性签认。
3. **异常 DWG**　两份新副本各一次 `pnpm live-smoke --engineering <新副本> --authorize-write --terminal-review`。均退出 1，ENGINEERING_UNVERIFIED、retry=false、DXFStructureError，无成功清单。分别用 `python -I -B R/native/pilot.py post 0`、`post 1` 核实未改图。 `python -B benchmark/native_reverse_refs.py --model-names <运行一> <运行二>` 与 `python -I -B R/native/independent_model_names.py` 独立复核。803 和 756 个正常样本分别覆盖 14 类、13 类，两版共 13 类，每版各 5 个目标均在全部反集。最少正反控制分别为 2/334、4/287。默认模式及 --names 输出与 P3.72、P3.74 原始记录逐字节一致。旧脚本加 --model-names 退出 1。
4. **端子任务**　`python -I -B R/semantics/contacts.py` 独立统计两份编码，新增 8 处接触且其余诊断字段与旧版相同。分别执行 `node R/session.mjs healthy1`、`node R/old.mjs earlier1`、`node R/damaged.mjs bad1`。双编码各有六项核对任务，另四份历史输入和一组两份错挂对照均保持待核。无模型请求，未生成可执行的编辑。
5. **全量回归**　`pnpm typecheck`、`pnpm test`（2,471 项）、`pnpm smoke`、编译后 CLI 帮助及三文件定向 31 项通过。Python 用 `uv run --project cader-mcp` 分别执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（527 文件）、`cader-mcp smoke`、`pytest -q -rs cader-mcp/tests`（4,782 通过，Windows 符号链接及目录链接 2 项跳过）。无 corpus 的四文件回归 95 通过、26 项依赖跳过。EAGLE 和接点专项 408 通过、3 项宿主链接限制跳过。
6. **独立离线研究**　另一批按源摘要去重的 263 份导出中，167 份大于 2 MiB，96 份较小。有完整结尾与实体段标记的分别为 163 和 92 份。其余 8 份不能当作完整图，文本检索未命中不等于不存在。异源候选的双向 GROUP/340 和 ACAD_REACTORS/330 核验见 R/semantics/alternate-results.json。66 条中 8 条缺号，4 条设备标签有歧义，54 条中 2 条设备端号重复，保留 52 条。该图没有独立原生普查回执，未确认线号。
7. **FTDI 揭盲后实验**　按 H/ftdi/NOTES.md 分别运行 trial.py、controls.py、cuts.py。三版目标焊盘各 6 个，按板图线端和过孔核对 15 对。保留所有接点标签的条件下，坐标假设各有一种端点解，整图匹配 229、241、302 对。把重复标记拆分为两个身份后，各有两种把导线全归其一的解，不能唯一指定标记。24 项干扰和逐段断开的 68 项反例均拒绝，含重叠用例。默认及 P3.74 实验仍全部拒绝。
8. **仓库检查**　改动的 5 个 benchmark Python 文件按项目 Ruff 配置检查通过，按根目录格式检查通过。另用根目录默认 lint 有 13 条 C408 字典写法提示，逐文件与 HEAD 基线核对，eagle_projection 4 条、eagle_recheck 9 条，均为原有代码。保留原有写法。`python R/links.py` 与 `node docs/development/atlas/build.mjs --verify` 核对手册、工作项及 79 阶段档案。

## P3.76 图组双编码与原生筛选

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · [实施](2026-12-29.md#p376-异源设备端子和原生分区) · [排障](bugs.md#p376-端子点精度和重复标记)。R 为本机 `.cader/runs/p376-20261229`。所有私有脚本只用于同机复核。

1. **图组**　`python -I -B R/semantics/freeze.py view` 锁定 ASCII 对照，`node R/group.mjs baseline` 记录旧计划。仅一次 `python -I -B R/semantics/freeze.py source` 新建独立 DWG，`pnpm live-smoke --engineering <新副本> --authorize-write --terminal-plan` 退出 0。整库 1,987 个实体，模型空间 1,910 个。实机计划 42/52，编辑 0。用 `python -I -B R/semantics/inspect_group.py` 独立核实源、调查记录、DXF 和清单。核实 52 个 POINT、57 个 TEXT、62 个 LINE。原生清点不提供 GROUP 成员或端号真值。
2. **同回执离线复查**　`python -I -B R/semantics/binary-check.py` 逐项核对两个编码与原始组码。执行 `node R/dual.mjs final-dual`、`node R/session.mjs final-session`、`node R/old.mjs final-old`、`node R/damaged.mjs final-damaged`，分别用空目录。双编码各 52/52，5 个图组分布为 4、11、11、12、14。原 42 项未变。两种编码都生成核对清册、图组、两端及线芯、重诊断四项任务，拒绝执行或撤销未生成的计划。另 8 份历史和故障输入回归通过。使用交互组件，模型请求零，未验证完整 DSH app profile。
3. **异常原生读取**　两版各在新副本执行一次 `pnpm live-smoke --engineering <新副本> --authorize-write --terminal-review`，均为 ENGINEERING_UNVERIFIED、retry=false、DXFStructureError，退出 1，无成功清单。分别执行 `python -I -B R/native/pilot.py post 0` 和 `post 1`。两次之间只加强离线校验，首份命令和回执重演一致。按[分区步骤](../../benchmark/README.md#p376-分区与重复标记)及 `python -I -B R/native/independent_bands.py` 复核。226、217 个正常样本逐列匹配，各 5 项有 4 种双轴模式，跨版本 5/5 窗口相交。旧版缺少分区时退出 1。默认、--names、--model-names 与 P3.72、P3.74、P3.75 逐字节一致。
4. **重复标记**　按[只读基准](../../benchmark/README.md#p376-分区与重复标记)三版独立重算结果摘要一致。每版 6 个端子原有 2/15 对，四臂全补后 15/15。全图核对分别为 229、241、302 对。每版各 16 种端点子集与 16 种标记分配。逆变换还原受损 XML。另在内存中扰动，8 类共 24 项均拒绝。逐条移除 62 条走线和 6 个过孔也均拒绝，两组有重叠。
5. **回归**　`pnpm typecheck`、`pnpm test`（2,476 项）、`pnpm smoke`、编译后 CLI 帮助及三文件定向 36 项通过。用 `uv run --project cader-mcp` 分别执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（533 文件）、`cader-mcp smoke`、`pytest -q -rs cader-mcp/tests`（5,000 通过，Windows 符号链接和目录链接两项跳过）。无 corpus 的四文件回归 217 项通过，依赖 ezdxf 的三项跳过。端子专项 276 通过，EAGLE 和接点专项 484 通过、受限宿主的三个链接测试跳过。三个 benchmark Python 文件按默认与项目配置 lint 及默认格式检查通过。手册和档案核验使用 `python R/links.py`、`node docs/development/atlas/build.mjs --verify`。

## P3.77 固定分区与双焊盘投影

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · [实施](2026-12-29.md#p377-跨布局对照和引线衔接) · [排障](bugs.md#p377-分支多解和跨布局核对)。R 表示 `.cader/runs/p377-20261229`，H 表示 R/holdout。

1. **原生筛选**　两版新副本各执行一次 `pnpm live-smoke --engineering <新副本> --authorize-write --terminal-review`，退出 1、ENGINEERING_UNVERIFIED、retry=false、源未变、无成功清单。执行 `python -I -B R/native/pilot.py post 0` 和 `post 1` 对账。按[基准步骤](../../benchmark/README.md#p377-图纸空间对照与双焊盘接点)复核四个旧入口结果字节不变。旧记录使用 --origin、--paper-names 均退出 1。另用 `python -I -B R/native/independent_origin.py` 独立比对。两版 226、217 个可读对照，均有 1 个在原点小邻域。4 对筛选的 8 列逐项及总数一致，5 个目标均在邻域外，跨版同一审计对象的筛选模式 5/5 一致，两轴区间均有交集。图纸空间每版另有 11 个对照，4 个支持同一单名，4 个单例提供 6 组联合正反对照，排除 3 个。每组全部目标均只命中反集。
2. **设备端子**　`python -I -B R/semantics/verify-steps.py` 对照 P3.76 预先保留的两种编码和 52 项初段证据。运行 `node R/dual.mjs first-dual`、`node R/session.mjs first-session`，各指定新目录。两种编码均为 42 处衔接，下一段 9 处在起点、33 处在终点。二进制中 7 处直延差一个浮点间隔。原有另一资料族两种编码仍是 16 条链与 8 处接触。交互路径无模型请求，未产生编辑，拒绝应用与撤销。新 DWG 隔离副本首次执行本轮 `pnpm live-smoke --engineering <新副本> --authorize-write --terminal-plan` 退出 0。用 `python -I -B R/semantics/inspect_group.py` 核对 171 个既有实体和 42 个新增 LINE，全部明细与同源二进制离线计划一致。无改图。
3. **四臂**　按[复现步骤](../../benchmark/README.md#p377-图纸空间对照与双焊盘接点)重演 P3.69 首测和两份揭盲后复验。XBee 目标网含 11 个端子，23 条走线、2 个过孔和 1 个双面通孔构成的 26 条连接边逐条移除均拒绝。另用 `python -B H/review/cuts.py` 直接修改内存中的 XML，25 次移除及两次焊盘干扰均拒绝。两种切断验证不得相加。TMC 保留多解。
4. **实机整图和主 Agent**　XBee 受控投影 8 次 `pnpm live-smoke --engineering` 全部通过，受损、修复、撤销和洁净分别匹配 373、406、373、406 对，无多接。复开后逐项比对 883 个实体、240 条带位置的 SHX 批注。用 `python -I -B H/location.py` 独立检查 58 条未编辑线，配准残差小于 0.068 pt。PDFium 在 72、144 dpi 差异 10、31 像素，Poppler 为 6、14，距四段修改范围最远 0.823 pt。两档两套渲染下修复对洁净及撤销对受损均为零差异。整图目视外框完整，文字密集区未签认可读性。确定性 DSH 主 Agent 一次流、一次工具派发，结果 scoped_match、human_review。未验证真实模型和完整 app profile。
5. **回归**　`pnpm typecheck`、`pnpm test`（首次 2,478 通过、1 项夹具失败，修正后 2,479 全过）、`pnpm smoke`、三文件定向 39 项及 CLI 帮助通过。`uv run --project cader-mcp` 分别执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（540 文件）、`cader-mcp smoke`、`pytest -q -rs cader-mcp/tests`（5,204 通过，Windows 链接权限两项跳过）。无 corpus 环境五文件 236 通过、缺 ezdxf 跳过 4 项。端子专项 326 通过、原生专项 340 通过、EAGLE 与接点 524 通过及 3 项受限链接跳过。6 个 benchmark Python 文件项目配置 lint 和默认格式均通过，根默认 lint 仍为两个旧文件的 13 条 C408。用 `python R/links.py` 和 `node docs/development/atlas/build.mjs --verify` 核查手册与档案。

## P3.78 独立配板与四处断线

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · [问题](bugs.md#p378-双标记与远端线索) · [离线复现及实机步骤](../../benchmark/README.md#p378-陌生工程与远端复核)。本机 R 表示 `.cader/runs/p378-20261229`，H 为其 holdout 子目录。执行环境为 Windows、Node 24.9.0、pnpm 11.28.5 和 cader-mcp 的 uv 环境。本轮 11 次 AutoCAD 调用均从 `pnpm live-smoke --engineering` 发起，每次使用新建隔离运行目录。没有模型费用，未做完整 DSH app profile 验收。

1. **封存与盲测**　P3.77 预登记 16 个仓库、25 个算法文件和取样上限，2 个仓库缺配对、5 个未核实硬件许可，按每工程最多 5 对选取。运行 `python -I -B H/census.py`，依次使用 register、download、freeze、first、replay。取回 56 个文件共 19,563,443 字节，长度及 Git 对象摘要一致。与历史 150 组比对，无跨项目碰撞。同项目两组线形重复，另计去重结果。原理图先预测封存，再读板图 XML。首次与独立复算四份结果逐字节相同。公开脚本复现四份结果的换行归一摘要。
2. **首测分母**　28 对中独立焊盘映射通过 17 对，其余为 7 对信号不符、3 对多页、1 对重复引脚。完整准入 14 对，去重后 12/26、1,116 个已连接焊盘。天然四臂两处都在 Wattuino 同族，基线 0/2，供电、扇出、远端交叉、分支、双焊盘五种实验各 0/2。派生星形恢复 10，4 张不适用。去重为 9、3。未把不具备条件的输入替换。
3. **受控实机**　揭盲后在 12 个布局上另选四个不同的三臂位置。7 个精确逆向恢复，5 个找不到足够目标。投影预检通过 4 份，3 份因标签旋转拒绝。第一个通过的 Wattuino 20 号受控投影实机 8 次通过。受损、修复、撤销、洁净各匹配 88、114、88、114 对，无多接。逐一复核 59 条线、32 个实例、68 个引脚、211 条轮廓和 10 个接点标记，整图比对 515 个实体和 170 条定位 SHX 批注。复读同批回执与原结果一致。运行 `python -I -B H/common.py`，136 条共同控制线配准残差小于 0.066 pt。PDFium 在 72、144 dpi 改变 15、21 像素，Poppler 改变 6、9 像素。四处修改均可见，最远偏离 1.028 pt。修复对洁净、撤销对受损均为零像素差。确定性 DSH 组件两次独立只读验证，每次一条流、一次工具调用，均返回 scoped_match 并保留 human_review。
4. **远端复核**　运行 `python -I -B R/semantics/verify-far.py`、`node R/dual.mjs first-dual`、`pnpm live-smoke --engineering <新副本> --authorize-write --terminal-plan`、`python -B R/semantics/inspect_group.py`。两种编码的 52 处端子、42 处远端逐点一致，核对 213 个原生实体和 18 条相关候选线。25 处没有其他 LINE、14 处扩展数据改变，1 处多线、1 处近邻、1 处其他，跨组 0。真实 DWG 复核计划与二进制结果相同，needs_evidence，无授权编辑。交互拒绝应用与撤销，无模型调用。另一资料族保留 16 条链和 8 处接触。
5. **原生筛选**　两版同族 AC1021 在 `--terminal-review` 各退出 1，ENGINEERING_UNVERIFIED、DXFStructureError、retry=false。用 `python -I -B R/native/pilot.py post 0`、`post 1` 分别核对失败、源摘要和既有回执。运行 `native_reverse_refs.py --presence` 和 `python -I -B R/native/presence_recheck.py --current`。两版正常 INSERT 各 803、756，缺组 LINE 各 193、149。六列都通过校准，5 个目标各列命中总数同为 0、5、0、5、0、0。六个旧入口报告字节不变，旧记录按新入口复核退出 1。未重试或输出目标块结论。
6. **旧分支对照**　三次独立重演旧样本报告一致。外部 21 张图、1,362 段中 30 个多分叉段的 85 对分叉均可达。225 次单线切断有 51 次拆散分叉。TMC 子集 11、13、15 的次级分叉相连数为 3、3、6，对应本段端子 10、10、15 对。FTDI 两种标记身份在 9 条线和 3 个标签链接各自移除后保持相同分区，六份均未解禁。
7. **回归**　`pnpm typecheck`、`pnpm test`（2,481 通过）、`pnpm smoke`、3 文件定向 41 项和 CLI 帮助核对通过。`uv run --project cader-mcp` 分别执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（544 文件）、`cader-mcp smoke` 和 `pytest -q -rs cader-mcp/tests`（5,296 通过，Windows 链接权限跳过 2 项）。无 corpus 环境 159 通过、缺 ezdxf 跳过 4 项。新增盲测夹具首次 Ruff B023，绑定循环变量后通过。六个 benchmark 文件按项目配置检查通过，修正一处换行后格式通过。根默认检查仍有既有 13 条 C408。手册与档案使用 `python R/links.py` 和 `node docs/development/atlas/build.mjs --verify`。

## P3.79 引脚文字与导出对照

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · [问题](bugs.md#p379-同名校样与圆心歧义) · [复现方法](../../benchmark/README.md#p379-出版校样与多线圆填充)。R 为本机 `.cader/runs/p379-20261229`，H 为其 holdout 子目录。H0 为上轮封存的 holdout。实机使用 9 次 `pnpm live-smoke --engineering`，均在新隔离副本上执行，源文件未变。未调用付费模型，未验证完整 DSH app profile。

1. **独立核对出版页**　`python -B benchmark/eagle_published.py H0/public --survey H0/other-views` 和 `python -I -B R/published/all-wires.py` 分别核验同一发布方 27 份文件。首张原理图的直线与 PDF 首页绿色直线按方向校正后双向逐条配准，容限 0.12 pt。24 张 2,483 条线通过，最大误差 0.063205 pt。其余三张保留拒绝。再用 `python -B benchmark/eagle_published.py H/public`、Poppler 和独立字形定位检查。两版 841 分别有 59 和 55 条线，各 14 处标注，7 处输入旋转 180°，各 13 处文字相符。85 首版 45 条线、8/8 处文字相符，后版拒绝。出版页只用于同源交叉核对。
2. **四态实机验证**　`python -B benchmark/eagle_projection.py H/public p379-21 H/new/21` 复用 20 号四处受控缺口。四态实机操作及四态单色打印后运行 `python -B benchmark/eagle_acceptance.py H 21`。受损、修复、撤销、洁净分别为 88、114、88、114 对，均无额外连接。复开逐一检查 59 条线、32 个实例、68 个引脚、211 条轮廓和 10 个接点标记。整图核对 515 个实体和 170 条 SHX 批注，包括 14 个标注的内容与定位。
3. **打印和主 Agent**　`python -I -B H/common.py` 用 136 个共同控制配准，残差小于 0.066 pt。72、144 dpi 下四处均响应，PDFium 分别变 15、21 像素，Poppler 变 6、9 像素，最远 1.028 pt。修复与洁净、撤销与受损均相差 0 像素。`python -I -B H/contrast.py` 比较 20、21 号修复件，除 14 个标注和版本栏外的 155 条批注相同。两倍率分别改变 1,447、3,358 和 1,140、2,955 像素，区域外 0。离线复验 20 和 21 号结果不变。`node benchmark/eagle_agent.mjs p379-20261229 21 <修复运行短名> <修复件摘要>` 确定性组件每次一条流、一次只读工具调用，返回 scoped_match 和 review_published_labels。
4. **天然四臂**　`python -B benchmark/eagle_p379.py H0 R/branches/verified` 与独立回放摘要一致。两版分别从 108、189 对恢复到 114、195 对的唯一端点组合均需补齐四臂。板图顶层 5、7 段端点树各覆盖 6 对，任意单边失效剩 2 或 3 对，未核实实际铜皮。出版页先扣除四臂再按其余 55、51 条线配准。原长四臂最大误差 0.041016 pt，受损至少 1.177746 pt，圆心偏差 0.076023 pt。板图页按 0.09 pt 核对，首版 59/68 条对照和 3/5 条目标通过，后版 77/77、7/7 通过。均无标记身份结论。
5. **端子复核**　`python -I -B R/semantics/verify-fills.py`、`node R/dual.mjs first-dual`、`pnpm live-smoke --engineering <隔离副本> --authorize-write --terminal-plan` 和 `python -B R/semantics/inspect_group.py`。213 个实体核对一致，52 个线端、42 处远端分类未改变。两种编码的 17 个实心圆和邻线集合一致。6 个无近线，2 个邻两条过境线，6 个邻三条线，3 个邻四条线。仅原有多线远端中的 1 处满足条件。主 Agent 给出 compare_group_fill_legend，needs_evidence，0 项编辑。
6. **原生读取**　`python -B benchmark/native_alternate_read.py <基准运行短名> <对照短名>` 比对正常工程两次原生读取及另存的 ASCII 对照。原生清单 1,893 项与额外 17 个 HATCH 合计 1,910 个模型实体，36 处目标名称、块记录、反向引用和插入点均相符，12 个普通块成员序列相符。两版异常 AC1021 用异源或失败对照均 unverified。未重放，未认定整库无损。
7. **本地回归**　Node 24.9.0、pnpm 11.28.5 下 `pnpm typecheck`、`pnpm test`（2,484 通过）、`pnpm smoke`、3 文件定向 44 项与 CLI 帮助通过。`uv run --project cader-mcp` 执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（549 文件）、`cader-mcp smoke` 与 `pytest -q -rs cader-mcp/tests`（5,462 通过，Windows 链接权限跳过 2 项）。无 corpus 环境新测 56 通过，缺 ezdxf 或 pdfplumber 跳过 12 项。七个 benchmark 文件按 cader-mcp 配置检查、按所在目录格式检查通过。额外跨目录套用 cader-mcp 的格式规则提示七份换行差异，所在目录默认静态检查仍有 15 条既有 C408。链接和档案使用 `python R/links.py`、`node docs/development/atlas/build.mjs --verify`。 首次档案核验因表头缺少约定的“指标”列名而拒绝。统一表头后复验。

## P3.80 跨页核对与打印端点

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · [问题](bugs.md#p380-路径合并和中段横臂) · [复现步骤](../../benchmark/README.md#p380-网标方向与打印路径)。本机 R 为 `.cader/runs/p380-20261229`，H 为其 holdout 子目录。实机均经 `pnpm live-smoke --engineering` 发起，8 次投影副本操作和 1 次图组复核均在新建隔离目录执行，原件未变。未调用付费模型或完整 DSH app profile。

1. **同版资料**　按基准说明运行 `python -B benchmark/eagle_p380.py` 三次，新目录结果摘要相同。封存的 24/27 保留。揭盲后遍历 72 个颜色组，25/27 张首页各有唯一整组。CO2 三页各 129、120、45 条线，六个错页对照均拒绝。Nanite85 后版在 40 条控制外有两条正交线改为斜线，端点误差小于 0.042 pt。LoRa-Bee 后版的 37 条线与前版全部相符，D2 的 9 条本体线、两个引脚和字样均在旧位置。原理图横移 1.27 mm，板图另有纵移 −0.127 mm。
2. **网标**　`python -I -B H/probe.py`、`python -I -B H/flags.py`、`python -B benchmark/eagle_net_flags.py H/public`。WiFi-Bee 54 条线、13 对网标、112 个字符，LAN-Bee 两版 136、137 条线，各 8 对、52 个字符。三套发布页的箭头、字形和方向逐项相符。只在保留集揭盲后验证。运行 `python -I -B H/probe381.py` 预检两版 LAN-Bee，离线投影分别从 661、636 对恢复至 718、693 对，未启动两版实机。
3. **22 号实机**　`python -B benchmark/eagle_projection.py H/public p380-22 H/new/22` 生成受控输入。四个不同三臂位置各缩短一端。独立配板核实后在副本修复、复开、撤销和打印。运行 `python -B benchmark/eagle_acceptance.py H 22`，四态受损、修复、撤销、洁净分别匹配 91、112、91、112 对，无额外连接。复查 54 条线、33 个实例、81 个引脚、220 条轮廓、8 个接点标记、643 个实体和 165 条 SHX 批注。新增打印矢量复核用未改的 50 条线配准，四个计划端点外均未变。20、21 号离线复验结果不变。22 号增加矢量结果后再复算一致。确定性组件 `node benchmark/eagle_agent.mjs p380-20261229 22 <修复运行短名> <修复件摘要>` 只读复检，一条流、一次调用，scoped_match，转 review_plot_strokes。
4. **定位失败与复现**　`python -I -B H/common.py` 使用四态共同的 130 条控制，残差小于 0.070 pt。原 1.5 pt 局部变化断言在 Poppler 72 dpi 未过。另运行 `H/diagnostic.py`，按 72、144、216、288 dpi 记录各点响应。PDFium 改变 18、28、46、69 像素，四处均可见且无越界。Poppler 改变 25、12、23、44 像素，72 dpi 越界 17 个，144 和 216 dpi 各漏一个短缺口，288 dpi 四处响应且无越界。修复对洁净、撤销对受损始终 0 差异。临时脚本初试因缺少 pypdf、未解引用 PDF 对象失败，改用现有 pdfplumber 和底层内容流。`H/lines.py` 复核四态，`H/stroke_control.py` 在内存生成等端点分笔与连笔对照，72 dpi 精确复现 17 个范围外差异。
5. **图组端子**　`node R/dual.mjs first-dual`、`pnpm live-smoke --engineering <隔离副本> --authorize-write --terminal-plan`、`python -B R/semantics/inspect_group.py`、`python -I -B R/semantics/verify-spans.py`。同一 DWG 的 ASCII、原二进制及新二进制逐点相符。52 处图组端子和 42 处第二段分类不变。另查 28 个句柄，共核对 241 个实体。中段横 3、竖 11，12 处无其他直线，2 处有成对横臂。交互计划增加 check_group_profile_spans，needs_evidence，0 项编辑。应用与撤销均拒绝。
6. **原生块对照**　运行 `R/native/verify_instances.py`、`R/native/entity_scope.py`、`python -B benchmark/native_block_instances.py <上轮运行短名> <本轮运行短名>`。历史四对及本轮一对同源导出，各有 36 个根引用、15 个可达定义、77 个唯一成员、8 个嵌套引用，展开为 44 个插入和 172 个叶实例。216 组控制点在 1e-7 以内，本轮两个定义的 331 次序共 11 个位置变化。文字只查锚点，另有 1,874 个模型实体未参与嵌套控制。两版异常前缀 2,069、1,846 个候选指针都未命中各 5 个异常句柄，仍拒作完整对照。首次缺端点反例失败，修复后定向 168 项通过。
7. **回归**　Node 24.9.0 和 pnpm 11.28.5 下 `pnpm typecheck`、`pnpm test`（2,487 通过）、`pnpm smoke`、定向 47 项和 CLI 帮助核对在新增路径检查前后均通过。`uv run --project cader-mcp` 下 `ruff check cader-mcp`、`ruff format --check cader-mcp`（554 文件）、`cader-mcp smoke` 通过，`pytest -q -rs cader-mcp/tests` 5,654 通过，Windows 链接权限跳过 2 项。无 corpus 环境 75 通过，缺 ezdxf 跳过 9 项。九个 benchmark 文件修正导入顺序、两处字典写法后，按项目配置检查和所在目录格式检查通过。根默认检查仍有既有 15 条 C408。链接、工作档案使用 `python R/links.py` 和 `node docs/development/atlas/build.mjs --verify`。

## P3.81 错版对照与线端复核

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · [问题](bugs.md#p381-错版误接和文字争用) · [复现步骤](../../benchmark/README.md#p381-同位置网标的跨版核对)。R 为本机 `.cader/runs/p381-20261229`，H 为其 holdout 子目录。17 次实机均经 `pnpm live-smoke --engineering` 在新建隔离副本上执行。未调用付费模型，未运行完整 DSH app profile。

1. **版次与端子**　运行 `python -B benchmark/eagle_release_links.py H/public`、`python -I -B H/swap-controls.py`。WiFi-Bee 与两版 LAN-Bee 交叉替换参照，三套同版均匹配，六套错配的 PDF 及板图均拒绝。两版 LAN-Bee 按器件和焊盘键计有 626 个共同配对，旧版独有 92 对，新版独有 67 对。8 对跨段标注中两处换字，局部走线不变。首次冻结集用 `python -B benchmark/eagle_blind.py <P3.78 原目录> H/recheck378 --independent` 复算，五份结果逐字节相同。保留揭盲前分数。
2. **真实副本**　依基准说明以 p381-23、p381-24 生成带四处受控缺口的输入。按原窗口依次读回受损、修复、撤销、洁净态并打印。运行 `python -B benchmark/eagle_acceptance.py H 23` 和 24 号，四态分别为 661/718/661/718、636/693/636/693 对，无额外连接。复核 136/137 条线、67/70 个实例、156/158 个引脚、557/571 条轮廓、各 40 个接点标记、1,216/1,242 个实体和 269/274 条 SHX 批注。每页只有四个计划端点变化，导线描边由 86 笔变为 84/85 笔。20 至 24 号两次离线验收均与留存基线一致。
3. **字形与像素**　`python -I -B H/stroke_final.py` 逐页提取 16 个网标的黑色矢量描边，核对每对路径点列和平移后的形状，每个坐标最大相差 0.12 pt。每页 112 种不同内容的单次对调均被拒绝，八页共 896 次。先前探针有模块变量遮蔽、同名说明被多取及矩形笔画漏计，原日志保留。运行 `python -I -B H/diagnostic.py`，两版用 256/258 条共同控制线，残差小于 0.072 pt。按 72、144、216、288 dpi，PDFium 分别有 18/30/52/72 和 19/33/57/80 个改变像素，Poppler 为 7/16/34/52 和 8/18/36/57。四处均可见，1.5 pt 以外为 0，修复与洁净、撤销与受损均为 0 差异。
4. **只读主 Agent**　`node benchmark/eagle_agent.mjs p381-20261229 23 <修复运行短名> <修复件摘要>` 和 24 号使用确定性本地流。每版一条流、一次工具调用，分别确认恢复 57 对，返回 scoped_match 和 review_release_and_plot。加强字形核对后重新只读复检，输出逐字节一致。换版、缺另一版文件、计数篡改、移除复核任务和夹带授权均在测试中拒绝。
5. **工程引线**　`node R/dual.mjs first-dual`、`pnpm live-smoke --engineering <隔离副本> --authorize-write --terminal-plan`、`python -B R/semantics/inspect_group.py`、`python -I -B R/semantics/verify-text.py`。同一 DWG 两种编码与新回执逐项相符，保留 52 个组端子、42 处接续、14 处样式变化和 1 个圆填充。在 215 个直接文字中区分 75 个插入点和 140 个对齐点，后者均异于插入点。8 个近邻末端中 6 个涉及重名，2 个共用锚点。主机重新计算四项统计，增加 check_group_text_anchors，needs_evidence，0 项编辑，应用和撤销均拒绝。端子专项 693 项通过。
6. **原生导出**　运行 `python -I -B R/native/verify.py`、`python -I -B R/native/gaps.py` 与基准说明的多段线对照。正常控制图两个二进制导出相同，历史 ASCII 另比。1,552 个模型顶层和 278 个块成员中，经数字类型归一只有 248 条标签序列全等。74 个根沿 54 个定义展开为 92 个插入与 353 个叶实例，旧检查覆盖 225 个。新增 159 个开放双顶点成员，展开 220 个段实例，其中 85 个弧、12 个镜像弧。每段五站各取三点，全部在既有点距阈值内。另一图族的五对导出均保留 40 条含匿名定义的路径。定向 210 项通过。
7. **天然分叉**　按基准说明运行 `python -B benchmark/eagle_p381.py`，两次结果摘要相同，定向 161 项通过。Nanite85 两版各 1/4 组孔壁假设可连回两网，XBee 为 8/16。两张出版页的六条目标线均匹配，保留供电线冲突。两种次级分叉分别恢复 462→469、464→469 对。100 次仅删一条轨迹边的端点图反事实均失去至少一对。私有 `R/branches/outline.py` 在 TMC5160 三版上检查 16 种组合，仅全补吻合原件，默认仍拒绝。
8. **离线回归**　Node 24.9.0 和 pnpm 11.28.5 下 `pnpm typecheck`、`pnpm test`（2,491 通过）、`pnpm smoke`、定向 51 项及 CLI 帮助检查通过。使用 `uv run --project cader-mcp` 运行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（559 个文件）、`cader-mcp smoke` 通过。`pytest -q -rs cader-mcp/tests` 增加字形检查前 5,868 项通过，最终 5,870 项通过，两次均因 Windows 链接权限跳过 2 项。无 corpus 环境四个新增文件 72 项通过，缺 ezdxf 跳过 18 项。8 个 benchmark 文件按项目配置检查、按目录格式检查通过，根目录默认规则另报既有 13 条 C408。使用 `python R/links.py` 和 `node docs/development/atlas/build.mjs --verify` 核对文档。

## P3.82 偏移网标和六层分支

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · [问题](bugs.md#p382-同距线端与属性链归属) · [复现步骤](../../benchmark/README.md#p382-偏移网标与六层板证据)。R 为本机 `.cader/runs/p382-20261229`，H 为其 holdout 子目录。9 次实机均由 `pnpm live-smoke --engineering` 在新建隔离副本上执行。未调用付费模型，未运行完整 DSH app profile。

1. **偏移引线**　`python -B benchmark/eagle_offset_labels.py H/public`。沿用 P3.78 已揭盲 RedFly-Shield v14。对 97 根导线整页配准，最大端点误差 0.0561 pt 以内。提供原图文字位置和朝向，独立读取出版页 104 个字形，按 0.635 mm 网格复原打印线端。按几何选线时不使用分段身份、网名或配板，之后核对器件库端子及焊盘归属。20 个标签中 9 个向左、4 处等距，2 个网各有 3 处，7 个网各有 2 处。追到 24 根线和 30 个焊盘，有 6 个引脚与同段其他引脚重合。共 38 对，其中跨段 27 对。整图另有未使用网标的连接，分母不同。
2. **反例**　`python -I -B H/challenge.py`。整体逆序并调换所有线段端点后结果完全相同。逐一反转标签方向全部 20 次拒绝。交换任意两个不同名称的文本共 177 次，端子几何不变，各漏 3 至 10 对、误加 3 至 11 对。单独去掉每根导线，20 次无法定位，4 次结果改变，73 次不影响此子集。
3. **25 号实机**　`python -B benchmark/eagle_projection.py H/public p382-25 H/new/25`、`python -B benchmark/eagle_acceptance.py H 25`。四处受控缺口在受损、修复、撤销、洁净态分别匹配 741/755/741/755 对，无额外连接。读回 97 根线、86 个实例、195 个引脚、453 条轮廓、48 个接点标记、1,097 个实体和 323 条 SHX 批注。每态用读回的文字对齐点与未分组线段重建关联，打印只改变 4 个计划端点，导线从 62 笔重组为 59 笔。
4. **整图与 Agent**　`python -I -B H/diagnostic.py` 使用四态共同的 291 条控制线，误差小于 0.074 pt。72、144、216、288 dpi 下 PDFium 改变 16/29/52/70 像素，Poppler 改变 8/13/26/33 像素，全部四处可见，1.5 pt 以外均为 0。修复对洁净、撤销对受损均无像素差。20 至 25 号离线复核与基线相同。运行 `node benchmark/eagle_agent.mjs p382-20261229 25 <修复运行短名> <修复件摘要>`，一次确定性流、一次只读工具调用，scoped_match 后转 review_offset_labels。加入出版页独立解码后复检，回执相同。并未证明所有文字内容及遮挡均已验收。
5. **工程端子**　`node R/dual.mjs first-dual`、`pnpm live-smoke --engineering <新隔离副本> --authorize-write --terminal-plan`、`python -B R/semantics/inspect_group.py` 和 `python -I -B R/semantics/verify-context.py`。同一 DWG 两种编码与新回执匹配 POINT 52、TEXT 78、LINE 132。原 8 处远端文字含 1 个异线内部投影，14 个新首段锚点分属两个字面值，各占 5、9 个。check_group_text_context 提示复核，needs_evidence，应用及撤销均拒绝。端子专项 777 项通过。
6. **原生结构**　按基准说明的属性链入口和 `python -I -B R/native/verify_final.py`、`R/native/failed_scope.py` 对账。初查只识别 102 对，单列 331 顺序变化后共 107 对覆盖 55 个文件族标识，3 对旧失败、4 对旧脚本、4 对额外派发字段拒绝。每源计一次，共 21,533 个顶层实体、4,116 个属性链，含 3,926 个不可见属性。58 对二进制相同，44 对仅计时变化，3 对仅反链次序变化，2 对两项均变。5 对共 52 个次序位置变化。独立按字节复核差异边界，未发现属性内容变化。定向 261 项通过。
7. **天然四臂和次级分叉**　按基准说明运行 `python -B benchmark/eagle_p382.py`，两次带 PDF 输出摘要相同，除出版视图外与无 PDF 结果相同。v13/v14/v15 各检查 16 种组合。轨迹证据为 6/10、2/15、2/15 对，余 2、4、4 个候选。仅要求全部同网端子关联时各剩 1 个，分别恢复 341→350、362→375、407→420 对，默认仍拒绝。三版各核 167/170/175 条线、26/26/29 个标记。8 张板图按孔位配准，6 次错版均拒绝。每版在同名跨段网标成立的条件下有 4 个可区分全部修补的阳性端子对，缺少实测。定向 93 项通过。
8. **回归**　Node 24.9.0、pnpm 11.28.5 下 `pnpm typecheck`、`pnpm test`（2,495 通过）、`pnpm smoke`、定向 55 项及 CLI 帮助核对通过。`uv run --project cader-mcp` 下 `ruff check cader-mcp`、`ruff format --check cader-mcp`（564 个文件）、`cader-mcp smoke` 均通过。`pytest -q -rs cader-mcp/tests` 6,061 项通过，Windows 链接权限跳过 2 项。无 corpus 环境四个新文件 106 项通过，缺 ezdxf 跳过 2 项。6 个 benchmark 文件按项目配置检查、目录格式检查均通过，根目录默认规则另报既有 13 条 C408。使用 `python R/links.py` 及 `node docs/development/atlas/build.mjs --verify` 核对文档。
9. **后续样本**　`python -I -B H/prospects/meta.py freeze` 后再以 collect 取得预选 16 个项目的公开目录与小型许可文本。先行封存 36 个源文件摘要和筛选上限。该步骤未查看候选图纸或计分。

## P3.83 异源首测与四态复验

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · [复现步骤](../../benchmark/README.md#p383-新工程首测和供电四臂) · [问题记录](bugs.md#p383-同网异版和投影文字间距)。R 为本机 `.cader/runs/p383-20261229`，H 为 R/holdout。保留所有首轮拒绝。只在新建隔离副本上用 `pnpm live-smoke --engineering` 实机派发 17 次，其中 16 次核对两版四态与打印，另 1 次只读端子计划。无原图写入或模型付费请求。

1. **首测**　前一阶段封存目录和规则，`python -I -B H/census.py` 依次使用 register、download、freeze、first、replay。46 个文件按 Git 对象和字节数验证，16,321,806 字节。预测封存后才核对配板。四份结果逐字节重现。独立复验 `python -B benchmark/eagle_p383.py H/public H/check-public`，首轮脚本对 CRLF 与 LF 的摘要口径不同，统一为 LF 后四份均吻合。23 版独立映射通过 20 版，共同准入 16 版，涉及 1,239 枚连接焊盘。天然中心 5 例按相同损伤摘要归并，原基线独有 1，冻结专项独有 2，全部拒绝 2。去重后 22 版，19 版映射通过，15 版准入，1,166 枚连接焊盘，天然 4 例各为 1、1、2。派生对照在两种口径下均恢复 7 例，其余 9 或 8 版没有合格目标。
2. **供电四臂**　26、27 号按 `python -B benchmark/eagle_projection.py H/public p383-26 H/new/26` 及 27 生成试验。每版 4 次保存并复开，包括 --save-dwg、按 --bind 结果执行 --edits、按 rollback.json 撤销、保存洁净对照。四态均用 --proof-window -12,-12,275,192 和 --proof-monochrome 打印。运行 `python -B benchmark/eagle_acceptance.py H 26` 和 27。每版核对 58 根线、74 个引脚、7 个接点，分别 41/44 个实例，215/227 条轮廓，589/607 个图元。每版 9 对旗标共 92 个字形，打印导线由 44 笔重排为 42 笔，仅 4 个端点变化。16 种组合逐一核对两臂间焊盘的笛卡尔积，最佳非完整组合 322 对，完整组合 326 对。保留 1 处异网无标记相交和 2 个远端供电段供复查。
3. **反例与整图**　`python -I -B H/challenge.py` 互换配板，同网关系仍成立，但配板摘要、错版标题和异版运行绑定均拒绝。出版页方向互换及 184 次单字替换均拒绝。Poppler 读取新版 PDF 报可选内容组警告，按可见页与矢量核对。原差分探针要求 4 个不同中心，本例为同一点的 4 个方向，改用 `python -I -B H/diagnostic_cross.py` 要求单中心和四种方向。142 条未编辑控制线最大坐标残差 0.0673 pt 以内。PDFium、Poppler 以 72/144/216/288 dpi 检查，修复对洁净和撤销对受损均零差，受损对修复两版各为 10/24/37/63 与 4/14/27/46 像素，4 臂均覆盖，1.5 pt 以外零差。另以 `python -I -B H/overlap.py` 复核批注框，已列入验收输出和复核任务。
4. **Agent 复验**　`node benchmark/eagle_agent.mjs p383-20261229 <26 或 27> <修复运行短名> <修复件摘要>`。DSH + Cordis 确定性组件每版一次流、一次派发，scoped_match 后进 review_supply_arms。核查无标记交叉、远端供电、臂归属、文字间距、打印变化，写权限、工程结论及签认均为否。新两版各复验两次结果相同。旧 20 至 25 号复验与各自历史回执逐字节相同。未评估真实模型或完整 app profile。
5. **跨组标注**　`node R/dual.mjs checked-dual` 在 CLI 会话核对两种编码，均零模型请求、零编辑。实机 --terminal-plan 后 `python -B R/semantics/inspect_group.py` 和 `python -I -B R/semantics/verify-repeats.py` 核查 52 个 POINT、82 个 TEXT 和 132 个 LINE 身份。每种重复标注覆盖 5 组，原有/新增/未匹配分别为 9/0/0、5/3/1。旧 3 处空白未改变。初次 Python 夹具把两个观测当成两个阻断项，按单个阻断内的 count 修正。方向反例修复后 TS 43 项通过，Python 端子专项 827 项通过。
6. **原生排序**　`python -B -I R/native/verify_final.py`、failed_scope.py、blank_scope.py。最初以文件族标识缺失为由中断，改按同源摘要核对，空标识单列。14 对中的 3 个已知文件族与 1 对空标识不作 14 个独立工程。22 张表含 8 张空表，一对只计一份，共 219,049 个直接成员，其中 205,972 个有显式排序值，13,077 个按自身句柄排序。1,387 个有效块引用由三方核对。异常两版各有 14 个扩展词典指针，已有 852/797 条 331 均不指向缺失对象。6 个测试文件 308 项通过。
7. **已揭盲分支**　`python -B benchmark/eagle_robo.py H/public R/branches/recheck-public --scores H/check-public --pdf`。82 条控制线和 19 条目标线全中，21 个点路径对应 20 个中心。板页按 39 个过孔标定，分层核对 172/95 条线。Poppler 提示 Symbol 字体缺失，不作该字体可读性结论。供电对照从 919 到 985 对，双标记及折臂均从 979 到 985 对，各只有完整组合能复原。两处拒绝未计入首测成功，未派发实机。专项 38 项通过。
8. **本机回归**　`pnpm typecheck`、`pnpm test`（2,498 项）、`pnpm smoke`、`node --test dist/tests/unit/terminal-followup.test.js dist/tests/unit/terminal-review.test.js dist/tests/unit/repair-review.test.js`（58 项）、CLI 帮助字段核对通过。使用 `uv run --project cader-mcp` 分别执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`、`cader-mcp smoke`、`pytest -q -rs cader-mcp/tests`，最终 6,220 项通过，主机不允许创建文件和目录符号链接的 2 项跳过。四个新增文件在无绘图依赖的环境 109 项通过，1 个端子模块缺 ezdxf 跳过。9 个基准文件以 cader-mcp 的 Ruff 配置检查及格式核对均通过。按根目录另查仍有 projection 和 recheck 的 13 处既有 C408 提示，未作无关改写。

## P3.84 中心锚点与原生清单复核

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · [复现步骤](../../benchmark/README.md#p384-中心文字混合网标与空名块) · [问题](bugs.md#p384-文字接触和同端号歧义)。R 为本机 `.cader/runs/p384-20261229`，H 为 R/holdout。沿用 P3.83 已揭盲的源文件。仅在隔离副本经 `pnpm live-smoke --engineering` 完成 17 次实机派发，两版各 8 次和端子计划 1 次，全部对账。未调用付费模型。

1. **原始缺陷**　P3.83 的 qa/center-all.py、orient.py 对照源文件和出版页。每版 12 个底边中心、32 个字符，水平和竖直各 6 处。v11 从器件库继承，v12 显式声明。按笔画测得两供电文字横向外包重叠 2.64 pt，另有实际交点。仅看 DXF 预览未能发现。
2. **副本闭环**　`python -B benchmark/eagle_projection.py H/public p384-28 H/new/28` 及 29 各生成两份输入。每版依次 --save-dwg、按 --bind 指定受损件并用 --edits 修复、按 rollback.json 撤销、另存洁净对照。四态复开并按 --proof-window -12,-12,275,192 和 --proof-monochrome 打印。`python -B benchmark/eagle_acceptance.py H 28` 及 29 每版核对 58 根线、74 个引脚、7 个接点、41/44 个实例和 589/607 个实体。每版编辑 4 处，匹配数 317 → 326 → 317，洁净 326。每页 136 个 SHX 批注、18 个旗标的 92 个字符，居中名称和相邻供电文字共 55 笔摘要八页一致。20 至 29 号复验与各自有效结果一致。
3. **印刷与整图**　`python -I -B H/context.py`、H/compare.py 复查旧件和新件的局部 0.48 pt 折线。供电批注间隔由 −8 pt 变为 9 pt，笔画中心线横向相隔 14.4 pt。电阻区域仍有 3 对严格相交、1 对边界接触。H/diagnostic_cross.py 以 142 根未改线配准，最大坐标残差 0.0673 pt。PDFium、Poppler 按 72、144、216、288 dpi 检查，受损与修复各差 10/24/37/63 和 4/14/27/46 个像素，超出四臂 1.5 pt 邻域为零。修复对洁净、撤销对受损各档零差。
4. **反例与规划**　H/challenge.py 对每版逐项修改 32 个出版字符、12 个锚点和 96 项图元属性，分别删除 55 笔、移动 35 个内部顶点 0.005 pt 及替换异版运行，均拒绝。`node benchmark/eagle_agent.mjs p384-20261229 28 <修复运行短名> <修复件摘要>` 及 29 各复验两次。DSH + Cordis 确定性组件各 1 次流、1 次派发、6 项任务，scoped_match 后保留 review_resistor_contacts。无自动写权限，未运行完整 DSH app profile。
5. **端号冲突**　`node R/dual.mjs checked-dual`、`python -B R/semantics/inspect_group.py`、`python -I -B R/semantics/verify-conflicts.py`。同源双编码一致。实机 --terminal-plan 零编辑，新增 2 个 POINT、2 个 TEXT、3 条 LINE 的身份，共核对 54、84、135 个，合计 273 个。未匹配文字涉及两处同设备同端号位置，只有一处邻近，原 52 个映射不变。异源 16 条关联和 8 处接触均未改变。14 个测试文件 904 项通过。8、9、10 项与真实线芯仍待实测。
6. **空名块**　`python -I -B R/native/verify.py` 两次及 reverse_controls.py，公开入口 `python -B benchmark/native_unnamed_projection.py <同源运行一> <同源运行二>`。12 对回执涉及 2 个已知指纹，23 份旧清单未投影，1 份已投影。每源计一次直接成员从 178,259 到 178,395，增加 114 条线、12 个文字、2 个块引用、7 个标注、1 个圆弧。24 份清单合计差 246。复查 257 个块引用目标、7 个标注和 23 张表的 114,565 项及 10 个缩略图。模型顶层 142,044 和 141,843 的差异尚未解释。另查两版异常图 583 个共有健康引用，反链目标相符，未覆盖每版 5 个未读项。相关测试 362 项通过。
7. **Robo-Badge 文字**　`python -B benchmark/eagle_robo_labels.py <P3.83 资料目录> R/branches/confirmed --copies` 两次结果一致。101 根线、21 个点、110 条轮廓，22 个旗标 66 字、4 个线内标签 12 字、27 组 34 行说明 529 字、12 对名称和值 61 字，共 668 个出版字形。两份 DXF 离线复读及 8 组实样反例通过。专项 169 项通过。未派发该版 CAD。
8. **回归**　`pnpm typecheck`、`pnpm test`（2,500 项）、`pnpm smoke`、`node --test dist/tests/unit/terminal-followup.test.js dist/tests/unit/terminal-review.test.js dist/tests/unit/repair-review.test.js`（60 项）、CLI 帮助字段核对通过。`uv run --project cader-mcp` 下分别执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（574 个文件）、`cader-mcp smoke`、`pytest -q -rs cader-mcp/tests`，6,433 项通过，主机不允许创建文件和目录符号链接各跳过 1 项。4 个新增测试文件 213 项通过，无 ezdxf 环境 114 项通过、23 项跳过。8 个 benchmark 文件按项目配置检查和格式核对通过。修正 pairwise 和测试长行后根目录默认规则仍报 15 处既有 C408。文档另查 `python R/links.py` 和 `node docs/development/atlas/build.mjs --verify`。

## P3.85 折臂复开与原生反链

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · [复现步骤](../../benchmark/README.md#p385-单标记折臂与原生反链) · [问题](bugs.md#p385-多焊盘文字与反链缺口)。R 为本机 `.cader/runs/p385-20261229`，H 为 R/holdout。11 次实机均用 `pnpm live-smoke --engineering` 和新隔离副本。8 次折臂试验与 1 次端子计划成功，另 2 次异常导入保留 ENGINEERING_UNVERIFIED，均已对账，未重派。无付费模型。

1. **折臂**　`python -B benchmark/eagle_projection.py H/public p385-30 H/new/30`。仅用受损 XML 和配板诊断，核对原版及出版页。16 种组合仅全修复时匹配 985 对，最佳部分修复仍缺 3 对。上层 10 条边逐一切断各少 3 或 4 对，保留三个通孔及底层两条短线重算，结果不变。下层短尾中心线在方形焊盘内，计入宽度后超出 0.0392 mm。
2. **复开**　受损件 --save-dwg 后 --bind；绑定 dwg-edits.json，按 --edits 修复并用回执 rollback.json 撤销，另存洁净件。四态均复开，--proof-window -12,-12,275,192 和 --proof-monochrome 出图。`python -B benchmark/eagle_acceptance.py H 30` 两次结果逐字节一致，28 和 29 号旧版亦吻合。每态 101 根导线、72 实例、119 个引脚、423 条轮廓、21 个原始接点。核对 996 个实体，匹配数依次 979、985、979、985。101 根导线在出图时从 66 个笔画组变为 64 个，仅计划四端改变。R/branches/states.py 独立复查，challenges.py 对真实读回做 74 个内存反例全部拒绝。相关 137 项测试通过。
3. **图面**　`python -I -B H/diagnostic_cross.py` 以 205 根未变线配准，最大坐标残差 0.0785 pt。PDFium 和 Poppler 各 72、144、216、288 dpi 差分为 9/19/37/62 和 5/13/32/46 像素，四臂 1.5 pt 以外无差。修复对洁净、撤销对受损均零差。每页 197 条 SHX 批注及 2,506 条非导线路径一致。独立绑定 22 旗标、4 线内、34 说明和 24 个电阻名称或值，共 84 个位置。对照出版页 668 字形，另单独核查屏蔽脚 7 字形。H/contacts-final.py 比较展开后 66 笔与邻近 12 条路径，按千分之一点网格逐段统计 17 对严格相交、1 对边界接触。R/branches/usb.py 和 compact.py 复核 22 处多焊盘引脚，其中 16 处关闭显示，6 处均为缩写。
4. **主 Agent**　`node benchmark/eagle_agent.mjs p385-20261229 30 <修复运行短名> <修复件摘要>` 两次各 1 次流、1 次工具派发，结果一致。scoped_match 后保留 review_shield_caption 和六项待核任务，写入、工程结论、签认均为否。仅 DSH + Cordis 确定性组件，未运行付费模型或完整 app profile。
5. **端子**　`node R/dual.mjs checked-dual`、`python -B R/semantics/inspect_group.py`、`python -I -B R/semantics/verify-traces.py`。双编码与新 --terminal-plan 结果一致。新增 10 个 LINE 身份，共核对 54 个 POINT、84 个 TEXT、145 条 LINE。含原引线在内精确连续 10 段，止于第 11 段前。3 处属性变换后恢复。1,493 条模型 LINE 的简化对照中两类字段分别有 974、409 条。异源 16 条关联与 8 处接触不变。15 个文件 1,009 项通过。通断表第 8、9、10 项与真实线芯无实测。
6. **原生**　R/native/preflight.py 和 syntax.py 离线复核 36 个新函数、前置同名 0、最长行 242 字节。去掉新增部分，两份旧脚本逐字节吻合。分别在两版新副本用 --terminal-review 做两次独立身份核验流程，每版只派发一次。审计未修复，原图未改动。每版两健康引用正反交叉校准通过。`python -B benchmark/native_reverse_refs.py --blkrefs <运行一> <运行二>` 两次相符，旧 --presence 仍可读，新入口拒绝旧、混合和重复回执。6 文件原生专项 277 项通过，补入反例后两文件 169 项通过。
7. **独立交叉核查**　`python -I -B R/native/independent.py` 从匿名记录复查 51/42 个类别、14/13 类模型目标。两版 852/797 个反链成员包括模型健康 803/756、纸空间各 11、嵌套各 9、OTHER 29/21。后者均为单链接匿名类，含 9 LINE 和 5 MTEXT，未确认类型。跨版 611 条同句柄反链目标句柄一致，其中 583 个为健康模型。共同的 33 个块记录句柄中 10 个名称不同。同源新旧导出有 385/663 处 331 顺序变化，成员多重集不变。每版 5 个审计标识在原生反链中命中 0，不能认定真实目标或无损。
8. **回归**　`pnpm typecheck`、`pnpm smoke`、`node --test dist/tests/unit/terminal-followup.test.js dist/tests/unit/terminal-review.test.js dist/tests/unit/repair-review.test.js`（63 项）及 CLI 帮助核对通过。`pnpm test` 首次 2,420 通过、83 失败，主机重跑 2,503 通过。用 `uv run --project cader-mcp` 依次运行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（580 文件）、`cader-mcp smoke`、`pytest -q -rs cader-mcp/tests`，6,704 通过、2 项因 Windows 符号链接权限跳过。5 文件 375 项通过，缺 ezdxf 的环境 268 通过、3 跳过。7 个 benchmark 文件按项目配置检查和格式检查通过，根目录另有 13 处既有 C408。另查 `python R/links.py` 及 `node docs/development/atlas/build.mjs --verify`。

## P3.86 连接器四态与独立分支

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · [复现步骤](../../benchmark/README.md#p386-连接器文字与原生类型) · [问题](bugs.md#p386-标注净距与残余目标)。R 为本机 `.cader/runs/p386-20261229`，H 为 R/holdout。11 次实机仅用 `pnpm live-smoke --engineering` 处理新建隔离件。投影和校样 8 次、端子计划 1 次成功，两版异常导入各 1 次 ENGINEERING_UNVERIFIED，均已对账，未重派。无付费模型。

1. **版本与出版页**　`python -B benchmark/eagle_projection.py H/public p386-31 H/new/31`。核对器件名与值 25 字形、焊盘标注 33 字形、101 根导线。22 处多焊盘引脚中 16 处未显示，余 6 处均按首焊盘和数量缩写。9 个短引脚锚点最大偏差 0.026925 mm，另 1 个中等长度偏差 0.005646 mm。USB 竖排居中，ISP 补入混合大小写字段的值。R/branches/native-faults.py 对真实读回做 94 个内存变体均遭拒绝，print-faults.py 的 18 个校样反例均遭拒绝。
2. **四态实机**　受损件 --save-dwg 后 --bind，按 --edits 绑定四处端点、以新生成的 rollback.json 撤销，另存洁净对照。每次均复开，四态均 --proof-window -12,-12,275,192 和 --proof-monochrome 出图。每态 101 根导线、72 个实例、119 个引脚、423 条轮廓及 21 个原接点。16 种修复子集仅全修复时 985 对均吻合，最佳部分修复缺 3 对。受损与撤销各 979 对。底层短尾未参与连通计算。
3. **整图对照**　`python -B benchmark/eagle_acceptance.py H 31` 两次逐字节相同，旧 30 号通过原验收。四页各有 198 条 SHX 批注、2,496 条非导线路径，逐一定位 98 处标注。14 条屏蔽脚笔画含 40 段，核对周围 9 段轮廓及 101 段导线。导线笔画组 66 变 64，仅计划四端改变。`python -I -B H/diagnostic_cross.py` 用 205 条未变线配准，最大残差 0.0785 pt。PDFium 与 Poppler 在 72、144、216、288 dpi 各差 9/19/37/62 和 5/13/32/46 像素，计划外 1.5 pt 无差。洁净对修复、受损对撤销均零差。
4. **主 Agent**　`node benchmark/eagle_agent.mjs p386-20261229 31 <修复运行短名> <修复件摘要>` 两次结果逐字节一致，每次 1 次流、1 次工具派发。核对 997 个实体后 scoped_match，首项 check_bottom_stub。保留六项只读复核，写入、工程确认和签认均为否。仅 DSH + Cordis 确定性组件，未测真实模型或完整 app profile。
5. **端子**　`node R/dual.mjs checked-dual`、`python -B R/semantics/inspect_group.py`、`python -I -B R/semantics/verify-branches.py`。实机 --terminal-plan 与 ASCII 和二进制 DXF 输出一致。对侧已有首段追加 37 段，逐处核实端点，再核对 3 条独立臂。原生共 185 条 LINE、54 个 POINT 和 84 个 TEXT。17 处模型填充中 1 处圆心与本交汇重合。端子计划 needs_evidence，编辑 0。另一工程 16 条关联和 8 处接触未变。16 个相关测试文件 1,114 项通过。
6. **异常 DWG**　R/native/preflight.py 与 syntax.py 确认两份旧脚本逐字节复建，新增 4,682 字节，最长行 242 字节，29 个新定义无碰撞。两版新副本 --terminal-review 均保留原生整库失败，未修复。仅分类已读对象，40 和 32 项中分别有 29、21 个 ACAD_TABLE，另各 11 个 HATCH。前者逐项对应组 2 及独立匿名块，每块 9 条 LINE 和 5 个 MTEXT。CLASS 数量、两次只读审计和已有健康引用共同校准。每版组 342 命中 0，5 个未读引用在反链中仍命中 0。
7. **原生复验**　`python -B benchmark/native_reverse_refs.py --other-types <运行一> <运行二>` 两次输出相同，R/native/independent.py 另行对账。--blkrefs 兼容 v6 和 v7，--other-types 拒绝 v6。7 文件 389 项通过。另检出未读项均无连续可见子实体，不能从属性链推断目标。
8. **回归**　`pnpm typecheck`、`pnpm test`（2,506 项）、`pnpm smoke`、`node --test dist/tests/unit/terminal-followup.test.js dist/tests/unit/terminal-review.test.js dist/tests/unit/repair-review.test.js`（66 项）及 CLI 帮助核对通过。用 `uv run --project cader-mcp` 依次运行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（587 文件）、`cader-mcp smoke`、`pytest -q -rs cader-mcp/tests`，7,082 通过、2 项因 Windows 链接权限跳过。6 文件 497 项通过，缺 ezdxf 环境 338 通过、55 跳过。7 个 benchmark 文件按项目配置检查及格式检查通过。另查 `python R/links.py` 和 `node docs/development/atlas/build.mjs --verify`。

## P3.87 次级交汇与版间差分

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · [复现步骤](../../benchmark/README.md#p387-半周旋转属性与异常引用) · [问题](bugs.md#p387-填充差异与扩展读取)。R 为本机 `.cader/runs/p387-20261229`，H 为 R/holdout。仅通过 `pnpm live-smoke --engineering` 在新建隔离件上做 10 次实机派发。投影和校样 8 次、端子计划 1 次成功，异常图 1 次保留 ENGINEERING_UNVERIFIED，已对账，无重派和付费模型调用。

1. **次级交汇**　`node R/dual.mjs checked-dual`、`python -B R/semantics/inspect_group.py` 与 `python -I -B R/semantics/verify-secondary.py`。冻结同源 ASCII、二进制 DXF 和新 --terminal-plan 记录。带圆形填充的交汇外侧沿原三臂再核对 9 段、9 条新增臂，共 203 条 LINE、54 个 POINT 和 84 个 TEXT，身份均独立。三处均有四个相异正交方向，两倍半径内未见同类圆形填充。实际边段未触及，保留图例复核。52 处端子映射与已核引线均不变，计划 needs_evidence，零写入。异源工程未新增同类匹配。新增 129 项、相关 17 文件共 1,243 项通过。
2. **旋转属性**　`python -B benchmark/eagle_projection.py H/public p387-32 H/new/32`。101 条导线配准后按 12 个明确的 R180 锚点各自定位，42 个出版字符不复用，最大偏差 0.017851 mm。TXT.SHX 实测 10、36、18 个单位。R/branches/negatives.py 对原生和初始各做 109 个内存反例，校样另做 72 个绕过摘要的漏笔、重笔、错宽、漏注、触线、穿线反例，均拒绝。
3. **四态实机**　受损件 --save-dwg 后 --bind，按 --edits 执行绑定四端修复和回执撤销，另存洁净件。每态复开后在 --proof-window -12,-12,275,192 和 --proof-monochrome 下打印。`python -B benchmark/eagle_acceptance.py H 32` 两次结果逐字节相同，旧 30、31 号仍相符。每态 997 个核对实体、101 根导线、72 实例、119 引脚、423 条轮廓、21 个原接点。受损及撤销各 979 对，修复及洁净各 985 对。四页各 198 条 SHX 批注和 2,496 条非导线路径。12 处文字包含 62 笔，30 个字间空隙为 1.56 至 1.68 pt。D5、D6 对导线净距分别为 8.64、8.52 pt，名称与值间距各 2.88 pt。
4. **修复范围**　`python -I -B H/diagnostic_cross.py` 以 205 条不变线配准，最大残差 0.0785 pt。修复对洁净、撤销对受损在两种渲染器的四档分辨率均为零差。修复相对受损的差异在 PDFium 72/144/216/288 dpi 为 9/19/37/62 像素，Poppler 为 5/13/32/46 像素，均在四处端点 1.5 pt 范围内。
5. **版间独立差分**　`python -I -B H/edition_delta.py` 按状态一一比较 31 与 32 号。443 个模型图元中仅目标 12 个文字的对齐与插点和一个版号有变，深拷贝仅复原上述字段后 997 个实体通过核对。185 条批注不变。在 72 和 288 dpi 的两版差异，四态分别相同，PDFium 为 2,321/13,542 像素，Poppler 为 1,733/13,126 像素，所有差异均在上述文字新旧批注区域内。
6. **主 Agent**　`node benchmark/eagle_agent.mjs p387-20261229 32 <修复运行短名> <修复件摘要>` 两次结果相同。DSH + Cordis 确定性流各 1 次、工具派发各 1 次。最初 scoped_match 后列七项待核任务。高倍复查发现既有文字穿线后新增电阻核查，保留初版回执，再做两次离线验证，结果一致。现为八项任务，优先 review_resistor_contacts，其次 check_bottom_stub。写入、工程结论与签认均为否。真实模型和完整 app profile 未测。
7. **穿线复核**　R/branches/r9-contacts.py 定位出版页四条电阻标注，另对四态校样各核实 16 笔。R9 名称的 16 段和 R10 阻值的 19 段分别有 4、5 对与相邻水平导线严格相交，边界接触均为 0，其余两条文字未触交。以另外 95 段独立配准。限定检查不影响 12 个旋转属性的净距，也不能外推为全图无冲突。
8. **扩展查询**　R/native/history.py 核对两版同源 26 个历史运行的主脚本、模型读取和独立身份核查，未见同一扩展查询。preflight.py 及 syntax.py 逐字节复建旧脚本，新增 3,755 字节、22 个函数无碰撞。仅在首版新隔离件用 --terminal-review。两个健康引用校准通过，5 项各尝试一次，全部 nil，未继续第二版。R/native/independent.py 另核 803 个健康引用、40 个 OTHER 及 9 份旧材料。`python -B benchmark/native_reverse_refs.py --extended <运行短名>` 两次逐字节一致，拒绝旧 v7。--other-types 兼容异版 v8 和 v7，拒绝同版配对。相关 8 文件 455 项通过。
9. **跨轮复核**　`python -I -B R/qa/cross-campaign.py` 对 17 至 32 号逐次执行离线 inspect，核实 16 份修复件摘要各不相同、128 份既有隔离回执无重复。16 例的两组几何、文字位置与 72/144 dpi 整图对照均一致，历史确定性 Agent 的恢复对数和受限状态相符。含同图不同投影版本，不能计作 16 个陌生工程或 128 次新实机。未调用 CAD。
10. **回归**　`pnpm typecheck`、`pnpm test`（2,509 项）、`pnpm smoke`、`node --test dist/tests/unit/terminal-followup.test.js dist/tests/unit/terminal-review.test.js dist/tests/unit/repair-review.test.js`（69 项）与帮助检查通过。用 `uv run --project cader-mcp` 依次运行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（首次 593 文件，补入穿线测试后 594 文件）、`cader-mcp smoke`、`pytest -q -rs cader-mcp/tests`，首轮 7,398 项通过，新增穿线检查后整套重跑 7,428 项通过，两次均因 Windows 链接权限跳过 2 项。5 文件另有 475 项通过，缺 ezdxf 的环境 311 通过、36 跳过。新增穿线测试 30 项通过，缺 ezdxf 时 15 项通过、15 项跳过。8 个 benchmark 文件按项目配置检查及格式检查通过，根配置保留两文件原有 13 处 C408。另查 `python R/links.py` 及 `node docs/development/atlas/build.mjs --verify`。

## P3.88 同轴交汇与电源触点复核

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · [复现](../../benchmark/README.md#p388-同轴延续与配板触点) · [问题](bugs.md#p388-共享地网与跨版句柄)。R 表示本机 `.cader/runs/p388-20261229`。Node 24.9.0，pnpm 11.28.5。实机仅对新隔离件使用 `pnpm live-smoke --engineering`。共两份明确回执，无重放或付费模型调用。

1. **端子。** `node R/dual.mjs checked-dual` 核对两份新 CLI 工作副本。原有 52 项映射不变，三路各增 2 条直延和合计 8 条末臂。四臂、三臂、四臂依次无、有、有同型圆形填充。新增 14 个 LINE 与原 341 个实体无重复。两份计划均 needs_evidence，申请应用与撤销均被拒绝。对首次实机 `--authorize-write --terminal-plan` 的只读回执执行 `python -I -B R/semantics/inspect_group.py` 与 `python -I -B R/semantics/verify-forward.py`，217 LINE、54 POINT、84 TEXT 均核实。两处新增 HATCH 仅核对 DXF。三份输入同源。异源双编码仍为 16 条链和 8 处接触。Python 18 套专项共 1,350 项通过，含新增 107 项。
2. **配板。** `python -B R/branches/audit.py` 对照 51 套首测归档，原映射 51/51 相同，37 套匹配、9 套电源差异、5 套其他不支持。初期对空技术名过严，检查字段语义后修正。23 处删除显式引用和 27 处更改配板的内存变异全部归为其他差异。原准入仍为 30 套。电源专项 70 项通过，来源绑定另 6 项通过。初次 Windows 受限环境硬链接创建失败，记录保留。
3. **Agent。** `python -I -B R/qa/power-final.py` 对封存中的 9 套差异逐套调用 `node benchmark/eagle_power_agent.mjs`。新旧两个版本的组件输出一致。每例 1 次确定性流、1 次工具派发，均保留映射拒绝、补证、无写入和未签认。8 套首查单触点，1 套先查共享地网。用 32 号原参数再次执行 `node benchmark/eagle_agent.mjs`，与 P3.87 定稿相同，985 对及电阻文字穿线待核均保留。未测试真实模型或完整 DSH 应用。
4. **原生。** `python -I -B R/native/prefix.py` 对照两源的 15 与 14 份历史导出。另在已登记的同一资料归档中独立提取一份候选，新隔离副本仅一次 `--authorize-write --terminal-review`，退出 1、ENGINEERING_UNVERIFIED、retry=false。用 `python -I -B R/native/peer-verification.py` 和 `python -B benchmark/native_reverse_refs.py` 的 `--extended`、`--other-types` 对照族标识、修订、5 个审计身份及健康样本。第三版 840 个健康模型引用，891 条反链，无一提供五项的实际块目标。对照两旧版分别共享 651、576 个正常模型引用，三版共有 576 个。首版与第三版有 2 个表格与普通 INSERT 复用句柄的反例。六份来源与副本摘要一致。
5. **主机。** `pnpm typecheck`、`pnpm test`（2,515 项）、`pnpm smoke`、`node apps/cli/dist/index.js --help` 及 `node --test dist/tests/unit/power-review.test.js dist/tests/unit/repair-review.test.js dist/tests/unit/terminal-followup.test.js dist/tests/unit/terminal-review.test.js`（75 项）通过。Python 使用 `uv run --project cader-mcp` 依次执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（599 文件）、`cader-mcp smoke`、`pytest -q -rs cader-mcp/tests`。首轮 7,607 项通过、2 项因 Windows 链接权限跳过。
6. **最终复核。** 补入电源引脚和边界反例后重跑上述检查。Python 7,611 项通过，2 项因 Windows 链接权限跳过，Node 2,517 项通过，4 文件定向 77 项通过，类型、两端 smoke 与 Ruff 通过。两个新增 benchmark Python 文件按根目录配置运行 Ruff 检查和格式检查通过。额外指定 cader-mcp 子项目行宽会要求重排其中一个文件，保留 benchmark 原有格式。用 `python -I -B R/qa/bound-check.py` 对照 9 份新旧输出和原始独立清单，结果不变。再次按 32 号原参数复核，结果与原回执相同。另核对 `python R/links.py` 与 `node docs/development/atlas/build.mjs --verify`。

## P3.89 块实例与历史配对复验

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · [问题](bugs.md#p389-实例复用与九位小数) · 2026-12-29。下文 R 指本机私有目录 `.cader/runs/p389-20261229`。原始图、运行标识和摘要留在本机。

1. **几何预期。** `python -I -B R/semantics/audit-pairs.py` 和 `python -I -B R/qa/preflight.py` 在实现前以旧的三份导出独立核对 11 组。5 组可接受，2 组横向，3 组旋转 270°。两种编码各 19 个变异被拒绝。新增的 `test_terminal_group_symbols.py` 含 182 项，新旧端子相关 19 个测试文件用 `python -B -m pytest -q -p no:cacheprovider` 合跑 1,532 项通过。初次原始标签变异 23 通过、3 失败，修正后 26 项通过。详见 [问题记录](bugs.md#p389-实例复用与九位小数)。
2. **端子计划。** `node R/dual.mjs checked-dual` 对同源文本和二进制 DXF 运行交互命令。两份都保留旧 52 个端点、42 个续段及全部交汇。新增 5 组，`group_symbol_review` 一条，`check_group_symbol_pairs` 进入计划，申请执行和撤销均被阻止。一次全新隔离副本 `pnpm live-smoke --engineering "R/semantics/group.dwg" --authorize-write --terminal-plan` 成功，零编辑，原图未变。用 `python -I -B` 运行 R/semantics 下的 inspect_group.py、verify-implementation.py 和 audit-current.py。模型清单与回读逐项相符，227 个 LINE、64 个 POINT、84 个 TEXT、5 个 INSERT。3 条定义线对应 7 条实例内线段、10 个实例端点，另行核对。最终加固源码后用 `node R/dual.mjs verified-dual` 重跑两种编码，摘要相同。新实机回执按最终代码离线重算通过，未重复派发。异源对照双编码均保持 16 条设备线号链、8 处接触、无新配对。
3. **配板。** R/branches 先用 register.py 和 score.py 登记再首测，150 版初次 123 一致、8 电源差异、2 其他差异、17 不适用。independent.json 独立枚举 148 版 XML，另 2 版为二进制。R/qa/decimal-controls.py 对八位、九位各 12,000 个整数对照，R/branches/precision9.py 对照实际几何 7,152 次并核对 12 项反例。final.py 复验仅两版改变差异分类，两版同布局。原有 51 版逐项不变，50 个内存反例仍拒绝。
4. **只读 Agent。** `python -I -B R/qa/power389.py` 按已登记的两个文件摘要分别运行 `node benchmark/eagle_power_agent.mjs`。新增 10 版均定位为单触点。原有 9 版中 8 版优先核查单触点、1 版优先核查共享网。每版 1 次确定性流、1 次只读工具调用，均保留映射拒绝。跨批次、错配摘要和已排除族三项在流启动前拒绝。未评估付费模型或完整 DSH 应用。
5. **原生。** `python -I -B R/native/compare.py` 和 `python -I -B R/native/replay.py` 复核三对不同修订的历史失败回执。新 `--role-changes` 双向一致，旧 `--other-types` 共同健康模型引用 583、651、576 不变。三对模型同句柄异类型分别 51、137、0 处，共同反链异类型分别 0、2、0 处。两种计数口径分列。7 个内存反例与 4 个错误命令均拒绝。新旧原生专项 232 项通过。不补全目标，不重新读取失败 DWG。
6. **受控副本回归。** `python -I -B R/qa/repair389.py` 逐一调用 `node benchmark/eagle_agent.mjs`，以原修复运行及其 DWG 摘要绑定 9 至 32 号，重查受损、修复、撤销、洁净四态及各自打印回执。24/24 为 scoped_match，12 套转人工，12 套提示具体的版次、标注、分支或线端核对。32 号与上轮逐字段相同。均无写入权限或工程签认，未生成新图。
7. **全量。** `pnpm typecheck`、`pnpm test`（2,519 项）、`pnpm smoke`、`node apps/cli/dist/index.js --help` 均通过。用 `node --test` 运行 power-review、repair-review、terminal-followup、terminal-review 四份编译测试共 79 项通过。用 `uv run --project cader-mcp` 执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（603 个文件）、`cader-mcp smoke`、`pytest -q -rs cader-mcp/tests`，7,860 项通过、2 项因 Windows 不允许符号链接及目录链接而跳过。三份变更的 benchmark Python 文件在仓库根目录以 Ruff 单独检查及格式复核通过。
8. **归档。** `python -B R/links.py` 核对七份文档的相对链接。首次运行 `node docs/development/atlas/build.mjs --verify` 提示已开始盘点的 P3.90 缺少阶段综述，补入盘点口径后重新核验通过。94 个阶段，缺失和告警均为零。七份手册和记录共 476 个相对链接全部可解析。

## P3.90 竞争线段与共享网

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · 2026-12-29。用 `python -B .cader/runs/p390-20261229/branches/catalog.py` 对历史阶段目录运行两次只读盘点，结果相同。范围含 274 份原理图、250 份配板和 211 份压缩包的目录。未解包 6 份嵌套压缩件，未据此作全库无新资料的判断。

下文 R 为本机私有目录 `.cader/runs/p390-20261229`。单独列出已揭盲同版核对和下一批预登记。未改变以往首测分母。

1. **框与符号。** 在 R/semantics 中用 freeze.py、study.py 先锁定六项旧排除，再用 `python -I -B R/semantics/verify-implementation.py` 对照四份同源历史导出。空白标题框有 4 处接触与预期一一对应，另 2 处仍未入选。一处无符合条件的轴向线，另一处间隙约为 6.25 × 10⁻⁹ 图纸单位。旧 5 组、52 个端点和 42 段跟进不变。异源两种编码均保留 16 条链、8 处接触，无框命中。用 `python -B -m pytest -q -p no:cacheprovider` 执行 test_terminal_group_frames.py，180 项通过，与原 19 个端子文件合跑 1,712 项通过。初次截尾反例及改正见[缺陷](bugs.md#p390-空白标题与出版页差异)。
2. **主机与实机。** `node R/dual.mjs checked-dual`、`node R/mutations.mjs checked-dual` 在文本和二进制两份导出核对计划。分别拦截 214 个报告变异和执行、撤销请求。仅一次新隔离件 `pnpm live-smoke --engineering "R/semantics/group.dwg" --authorize-write --terminal-plan`，原图不变，零编辑。用 `python -I -B R/semantics/inspect_group.py` 核对 239 条线、72 个点、85 个文字和 9 个块实例，比原有 380 个新增 25 个不同身份。共一框四处，新增 group_frame_review 和 check_group_frame_contacts。最终版本改用 verified-dual 目录离线复核，两份摘要与前次相同，428 项变异仍全拒绝。复读已有实机证据，未再次派发。
3. **同版图面。** R/branches 下 pinned.py 核对三个输入，publication.py 复算 PDF 向量，raster.py 以 216、288、360 dpi 检查。两页各用 25 个非目标位置作栅格配准。矢量模式第一页用 90 条非目标线配准，29 条局部网线、28 根引脚、全页 37 个接点对应。第三个地脚距最近网线约 7.74 pt。另页以 3 个安装孔配准，56 次绘制对应 28 个焊盘。residual.py 冻结 171 对后，其余 33 条即使强制一一配对，最小的最大端点误差仍约 27.01 pt。
4. **只读 Agent。** `python -I -B R/qa/agent-publication.py` 运行[同版三文件命令](../../benchmark/README.md#p390-框边接触与同版地网)。缺 PDF 和三种摘要错配均为零流、零派发。有效三文件和原双文件各一次确定性流及一次只读派发。原理图 182 个显式触点与配板 184 个不同，单触点和共享网各一项。三文件新增对未配对网线的跟进任务。剔除附图观察及该任务后，输出与上轮相同。无写入或签认，未用付费模型或完整 DSH 应用。出版页专项 24 项，电源复核 13 项通过。
5. **原生审计。** `python -I -B R/native/implementation.py` 运行 `benchmark/native_reverse_refs.py --audit-phases`，4 份 v7/v8 回执的已核查块数依次 51、42、53、51，后者与第一份同源。每份两条独立探查记录，每条先 7 项再 12 项，均有未修复状态。4 份 v5/v6 回执和 56 例保持旧总数的变异均被拒绝。5 个旧入口各回归一次。原生专项 64 项，合跑 296 项通过。无新实机导入。
6. **全量。** `pnpm typecheck`、`pnpm test`（2,524 项）、`pnpm smoke` 和 `node apps/cli/dist/index.js --help` 通过。用 `node --test` 运行 power-review、repair-review、terminal-followup 和 terminal-review 四份编译测试共 84 项通过。用 `uv run --project cader-mcp` 执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（608 文件）、`cader-mcp smoke`、`pytest -q -rs cader-mcp/tests`，共 8,134 项通过，因 Windows 链接权限跳过 2 项。仓库根目录检查三份变更的 benchmark Python 文件时，首次 Ruff 提示一处多余空行。移除后检查、格式和电源复核均通过。
7. **后续盲测准备。** R/prospects 下 catalog.py、register.py 固定 10 仓库的版本、许可材料及选择顺序，入选 11 对。22 个 Git 对象与历史 201 对的 400 个不同对象无交集。R/qa/transfer 下用 `python -I -B run.py calibrate` 在旧资料逐项重现 21 份预测和 2 份拒绝，`seal` 冻结方法与分层。未按登记量计入通过数。
8. **归档。** `python -B R/links.py` 核对七份手册和记录共 481 个相对链接，未发现失效目标。`node docs/development/atlas/build.mjs --verify` 核对 94 个阶段，缺失和告警均为零。

## P3.91 跨工程盲测与双三臂修复

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · 2026-12-29 · [问题与保留项](bugs.md#p391-多页拒绝和六端点复核) · [原作者、版本及命令](../../benchmark/README.md#p391-多页触点与双三臂复核)

R 表示 `.cader/runs/p391-20261229`，H 为 R/holdout，T 为上轮预登记目录下的 `qa/transfer`。Python 使用锁定的 corpus 环境。原始文件、首轮、补采、重放和后验保持分离。

1. **封存。** 在预登记 7 工程共 11 对后，以 `python -I -B T/run.py seal` 绑定 17 份基准模块、2 份依赖和历史 201 对照。首次取得 4 对、7 对传输失败，`run.py predict` 冻结预测。用 `supplement.py lock` 预先固定补采规则，`recover` 只取 7 对的原登记对象，在独立目录与另 4 对重新绑定。补充 `predict` 后才用各自的 `score <预测摘要>` 读取配板 XML。原预测以 fd128ee0 开头、补齐后为 980f6095，评分分别为 08d897f8、8b21c6a3。用 `run.py replay`、`supplement.py replay-predict` 和 `supplement.py replay-score` 复算，四份输出均逐字节相同。原 4 对逐项不变。新 22 个文件摘要无历史碰撞。已保留冻结模块字节和初次失败。
2. **完整批次。** 按原定顺序的 7 个首版来自 6 个账号，原有准入 4 版共 392 个焊盘。4 个附版中 1 版准入，186 个焊盘。通过显式触点核对的首版、附版各 5、3 版，此项不足以准入。首版自然四臂 2 处、附版 4 处，原基线及五项实验均拒绝。单三臂恢复首版 25/50、附版 33/37。同段双三臂首版 5/11、附版 4/4。多标记中的单四臂与原始试验重复 2、3 处，未再计。合成对照首版 2 项恢复、2 项不适用，附版 1 项恢复。T 下 `supply_identity.py` 对账 199 版可读历史材料和本批 11 版，历史 2 版非 XML。新批 494 个无封装供电引用中 17 个引脚名与网名不同但实例值相符，另 6 个仅大小写不同，未按别名并网。
3. **多页。** `python -B R/pages/verify.py` 独立复算三对。两版 SOM 为 693/693、699/699，四页 uClouds 为 450/451。原映射均保留 expected one sheet。6 种跨版组合及 6 种字节变异全部拒绝。单测 65 项，与旧触点、出版页合跑 176 项通过。非正交旋转和实际铜层未验证。
4. **独立四臂实验。** `python -I -B R/trees/replay.py` 两次输出相同。输入为受损件和配板，候选后才比较注入及原文。首版仍 0/2，附版 1/4 恢复。唯一正例中 16 种组合仅完整项补齐 9 对。部分补齐 14 项、完整原件 1 项、逐一删除 6 条走线或 5 个触点共 26 个反例均拒。单测 43 项，与旧分支、四臂和双焊盘合跑 135 项通过。
5. **独立提案。** `python -I -B R/qa/register.py check` 核对原料，`python -I -B R/selection/check.py` 三次结果相同。双三臂第一组拒绝，第二组只把损伤原理图交给修复器，之后才读配板。6 处编辑和逆补丁逐字节核验，54 项坐标变异被拒。单测 61 项。运行 `python -B benchmark/eagle_projection.py H/public p391-33 H/new/33`，两份 DXF 各有 169 个顶层实体。R/qa/verified.py 核对 5 处 0.4 与 1 处 0.254 的增量。新 33 号只接受 6 个独立句柄。9 至 32 号的 4 项上限不变。
6. **真实 CAD。** `pnpm live-smoke --engineering` 在全新投影上调用 8 次，均显式授权工作副本。受损另存及首张校样复核后才使用该次原生读回绑定的计划。另存修复、撤销、洁净参照并逐一复开，另出 3 张单色校样。每次读取校验来源、目标、输出和回执，不覆盖输入。四态 `--proof-window -12,-12,275,192 --proof-monochrome`。运行 `python -B benchmark/eagle_acceptance.py H 33` 及 `python -B benchmark/eagle_recheck.py inspect p391-20261229 33 <修复运行短名> <修复件摘要>`。两者结果相同。按实际配板显式映射核对 52 个焊盘。六项的 64 种组合按端点独立建图，与原理图核查的每一个缺失集合相同。全补齐从 55/69 回到 69/69。少一项分别仍缺 5、5、5、5、8、8 对。
7. **独立整图复检。** `python -I -B R/selection/native_check.py` 单独核实 8 份派发、版本指纹和二进制编辑记录。375 个实体中 369 个不变，6 条 LINE 各变一个坐标。96 条导线中 90 条未编辑，逐条对应 PDF。94 条 SHX 批注不变。打印路径由 40 组变为 38 组。受损对撤销、洁净对修复在 72/144 dpi 均为零差。受损对修复相差 15/41 像素，全部在改动端点的线宽加像素误差范围内。逐线归因还须看矢量与模型。
8. **Agent。** `python -I -B R/qa/agent.py` 调用两个基准命令，新修复 1 份、多页 3 份各 1 次确定性流、1 次只读工具调用，4 个错误修复绑定与 6 个错配输入均在流之前拒绝。`python -I -B R/qa/repair-series.py` 对 9 至 32 号的结果与上轮逐文件摘要相同。未调用真实模型或执行完整 DSH 应用。
9. **回归。** `pnpm typecheck` 修正旧测试的结果类型后通过，`node --test dist/tests/unit/power-review.test.js dist/tests/unit/repair-review.test.js` 26 项通过。`pnpm test` 2,528 项、`pnpm smoke`、`node apps/cli/dist/index.js --help` 通过。受限环境下用 `python -B -m pytest -q -rs -p no:cacheprovider` 对八份相关文件测试，273 项通过、3 项 Windows 链接受限。主机 `uv run --project cader-mcp` 执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（612 份）、`cader-mcp smoke` 和 `pytest -q -rs cader-mcp/tests` 通过，8,334 项通过，2 项因 Windows 禁止符号链接及目录链接跳过。根目录对 9 份修改的 benchmark Python 文件单独执行 Ruff。格式检查通过。两份既有文件的 C408 字典写法提示共 13 处，与父提交的 4、9 处逐文件数量相同。排除此规则后其他检查通过。
10. **归档。** `python -B R/links.py` 核对手册、说明和开发记录共 498 个本地链接，均可解析。`node docs/development/atlas/build.mjs --verify` 核对 95 个阶段，缺失和告警均为零。

10. **CI 基础安装。** [0924e8a 的首轮 CI](https://github.com/codesknight/Cader/actions/runs/52477445988) 三项通过。Ubuntu Python 基础 pytest 在 33 号登记测试中因缺少 `ezdxf` 失败，Windows 同矩阵取消。禁用 `ezdxf` 后本机复现。将固定登记分支提前，回归测试显式阻断旧投影模块。独立临时 `UV_PROJECT_ENVIRONMENT` 离线执行 `uv sync --project cader-mcp --locked`，确认未装 ezdxf、numpy、pdfplumber 和 pypdfium2，再执行 `uv run --project cader-mcp --locked pytest -q cader-mcp/tests`，3,288 项通过、737 项跳过。完整环境重复第 9 项两条 Ruff、Python smoke 和 pytest，8,334 项通过、2 项链接权限跳过。只读 Agent 重新检查 4 项有效输入、10 项错误组合，逐字节一致。再次执行 `pnpm typecheck` 通过，受限环境中 `pnpm test` 有 83 项失败，含硬链接 EPERM。主机重跑 2,528 项全通过，`pnpm smoke` 通过。

## P3.92 框外四臂与单触点定位

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · 2026-12-29 · [边界和反例](bugs.md#p392-框外路径和镜像歧义) · [版本和命令](../../benchmark/README.md#p392-位置图与供电分支)

R 表示本机 `.cader/runs/p392-20261229`，Python 使用项目解释器，Node 24.9.0、pnpm 11.28.5、uv 0.11.15。原始材料及回执只留本机。所有本轮样本已揭盲，未增加首测工程数。

1. **框外识别。** 通过 `python -I -B R/semantics/independent.py` 在先前 5 份同源导出冻结判断。向上逐条验证精确端点、可见性、注册字段、交替顺序、无竞争及旧角色归属。每次在原有首段之后以三段为一组，最多 63 段。全框均可核对才附加观察。新 Python 用例 161 项，相关 21 份测试合计 1,873 项通过。含非零高度、厚度、隐藏交叉、相反端点、比较预算和读取间源改变。
2. **CLI 和实机。** `node R/dual.mjs checked-dual` 与 `node R/dual.mjs verified-dual` 各在两个独立 DXF 副本执行交互计划，摘要逐字节一致，无模型调用。分别运行 `node R/mutations.mjs <上述批次名>`，每种编码拒绝 1,598 项报告变异。两轮不累加。另一工程两种编码的 16 条显式链和 8 处接触保持原判。完整框的计划包含 `check_group_frame_contacts`、`check_frame_outer_junctions` 和原有核查步骤，不生成可用编辑或撤销。
3. **唯一新实机派发。** 在全新隔离副本执行一次 `pnpm live-smoke --engineering "R/semantics/group.dwg" --authorize-write --terminal-plan`。原图及副本摘要均未变，`needs_evidence`，零编辑。用 `python -I -B` 运行 R/semantics 下的 inspect_group.py 和 verify.py，对照原生清单、导出、预期、复读及两轮 CLI。280 条线、72 个点、85 个文字和 9 个块实例共 446 个模型身份。新增 30 段和 11 条新臂，已在旧清单中的 1 条北臂仅作引用。无新增同类圆形填充的结论仅适用于检查点，未核其余臂全长。
4. **供电分支。** `python -I -B R/trees/replay.py check` 对 2 个首版和 4 个附版案例重算。首版同一供电网六段、16 个触点。两处各核 22 项旧观察和 16 种组合，分别缺少本地 6、5 对及跨段 36、48 对。完整本地组合数为 1、2，加入远端各为 1。两处均有一个独立远端对照，全网 1 个焊盘有同层同网线端，本地均为 0。附版四项均不在该方法范围，旧五器件树结果保留。专项 43 项，相关五组共 263 项通过。
5. **位置核查。** `python -I -B R/pages/verify.py` 核对已登记原理图、配板及 57,924 字节的原作者位置图。三份文件各改一位均拒绝。38 个单义网络在 64 个组合中得到一个一致解，次高 8。源端对照 47 枚，43 枚位于同网线端，最大误差向上取整为 4,189 pm。位置图按 29 个器件的 123 个通孔定标，控制最大残差 0.106 pt 以内。隐藏目标，仅一个方向匹配其余 63 个，揭开后目标中心相差 0.0161 pt 以内。圆标本身支持两个方向。专项 28 项，相关四组共 204 项通过。
6. **只读 Agent。** `python -I -B R/qa/agent.py` 复核 [三文件命令](../../benchmark/README.md#p392-位置图与供电分支) 与原两文件命令。各一次确定性流和派发，原两文件报告逐字节不变。三处摘要错误和错误阶段均未派发，缺件、多件和路径参数均退出 2。新增任务核对镜像和未见端点的地脚，未签认导通。无真实模型或完整应用实测。
7. **块目标。** 用项目 Python `-I -B -` 复算上期 native-next/inline-check.txt 的健康对照。8 处已有记录对应 4 个 DWG、6 个不同 DXF 摘要。每份 17 个定义，136 次同库期望比较，2,176 个互换、1,088 个错角色及 408 个其他错误均拒绝。独立原始标签变异 96/96 拒绝。均为离线对照，未取得原生目标属性或重试故障源。
8. **本机回归。** 首次 `pnpm typecheck` 暴露测试回调类型过窄，修正后通过。运行 `node --test dist/tests/unit/terminal-followup.test.js dist/tests/unit/power-review.test.js`，70 项通过。主机 `pnpm test` 2,532 项通过，`pnpm smoke`、`node apps/cli/dist/index.js --help` 通过。独立临时环境离线 `uv sync --project cader-mcp --locked` 和 `uv run --project cader-mcp --locked pytest -q cader-mcp/tests`，3,364 通过、738 跳过。完整环境以 `uv run --project cader-mcp` 依次执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（616 份）、`cader-mcp smoke` 和 `pytest -q -rs cader-mcp/tests`，8,571 项通过，2 项因 Windows 链接权限跳过。4 份基准 Python 单独 Ruff 及格式通过，说明中的三文件 corpus 测试共 92 项通过。

## P3.93 北臂设备与供电差异

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · 2026-12-29 · [问题](bugs.md#p393-同文标注和电源差异) · [入口与资料准备](../../benchmark/README.md#p393-异名供电与局部地线)

R 为本机 `.cader/runs/p393-20261229`，Python 命令使用项目解释器。Node 24.9.0、pnpm 11.28.5、uv 0.11.15。原始材料仅在本机留存。均为已揭盲工程的后续验证。

1. **北臂。** 由上期独立原始标签核对从 13 个同结构组中筛出 11 个字段一致组、2 个复用目标定义组和 1 个精确对应北臂的组。先冻结结果，再检查 6 份同源导出和新实机回执。要求角度、比例、字段、标记、可见性、相反端及角色相符。碰到竞争或超过 64 个候选、200 万次比较预算则省略新增观察。专项 84 项通过，相关 22 份文件共 1,957 项通过。异源双编码对照保持 16 条显式链、8 处接触。
2. **交互。** 执行 `node R/dual.mjs checked-dual` 和 `node R/dual.mjs verified-dual`，各两份 DXF 摘要、任务和报告核对通过。两批分别运行 `node R/mutations.mjs <批次名>`，每种编码 114 个角色参与检查，拒绝 2,403 次变异，重复运行不累加。四处交汇仍有 30 个续段、一处旧端线复用。新增一组，`check_frame_north_labels` 紧接 `check_frame_outer_junctions`。计划不生成编辑文件，应用和撤销均拒绝。
3. **CAD。** 唯一一次 `pnpm live-smoke --engineering "R/semantics/group.dwg" --authorize-write --terminal-plan` 在新建健康隔离件上完成，原件和副本内容未变，`needs_evidence`，零编辑。以 `python -I -B` 依次运行 R/semantics 中的 inspect_group.py 和 verify.py，检查调度摘要、原生清单、导出、原始角色及 CLI。模型身份共 451 个，含 281 条线、74 个点、86 个文字、10 个块实例，组对象和共享定义线不重复计入。
4. **供电。** `python -I -B R/trees/replay.py check` 查核 117 个供电引用与 17 个同构对照，含同库修订 4 个、另版 13 个。显式分网与 157 个器件、559 个引脚（9 个多焊盘）、615 个已接焊盘、139 个信号共 21,072 对同网关系吻合。本段 5 个、远端 6 个、默认名网络 38 个。改归缺 30 对、多 190 对，整网合并多 418 对，隔离缺 30 对。四种标注反例均不改变配板关系。专项 35 项通过。
5. **出版图。** `python -I -B R/pages/verify.py` 排除目标 8 根印刷线后，用 115/196 条候选重新配准，仍有 90 个控制，变换不变。4 个位置有 24 种安排，器件体支持 6 种，70 笔名称唯一判位，另核 24 笔数值和 72 笔地符号。局部同色同宽灰线未见额外触交，外部 2.46 pt 重叠对照可检出。再核 8 段、16 个线端和 8 处板侧触点。不计入原 171/204。专项 32 项通过，五组 236 项通过，逆序互换端点不变，单比特替换拒绝。
6. **Agent。** `python -I -B R/qa/agent.py` 分别以两文件和三文件触发确定性核查。另查 P3.90、P3.92，两个旧输出逐字节不变。四条命令各一次派发，均为 `needs_evidence`。五处错误摘要、缺图、多图和三个跨阶段输入共十组无派发，路径及参数数目错误三组退出 2。保留 `mapping: refused`。未运行真实模型和完整 DSH 应用。
7. **原生指针。** `python -I -B R/native/roles.py check` 只读取既有记录。异常同族三版各有一个无布局、零反向引用的定义，均有两条标注样式的 342 引用。健康四族有两族出现同类结构。4 份样式对照的 28 组变异拒绝。扩展记录、扩展数据与样式不能给出 5 个异常目标。未派发异常 CAD。
8. **本机回归。** `pnpm typecheck`、`pnpm test`（2,537 项）、`pnpm smoke` 和 `node apps/cli/dist/index.js --help` 通过。`node --test dist/tests/unit/terminal-followup.test.js dist/tests/unit/power-review.test.js` 75 项通过。独立临时环境离线 `uv sync --project cader-mcp --locked` 和 `uv run --project cader-mcp --locked pytest -q cader-mcp/tests`，3,437 通过、739 跳过。含 corpus 的环境以 `uv run --project cader-mcp` 依次执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（621 文件）、`cader-mcp smoke` 和 `pytest -q -rs cader-mcp/tests`，8,728 项通过、2 项 Windows 链接权限跳过。4 份 benchmark Python 文件另验 Ruff 和格式通过，基准说明四文件命令共 178 项通过。

## P3.94 三侧路径与供电字形

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · 2026-12-29 · [问题与限制](bugs.md#p394-返回路径与首测拒绝) · [命令与来源](../../benchmark/README.md#p394-供电标注与样式依赖)

R 为本机 `.cader/runs/p394-20261229`，项目 Python 使用隔离解释器。Node 24.9.0、pnpm 11.28.5、uv 0.11.15。首测工程与历史材料的后验复核分开。

1. **预登记和排重。** 在 R/prospects 以项目 Python 运行 `catalog.py freeze`、`catalog.py collect`、`register.py`，固定基线 2a7cf72、作者版本、同名文件顺序与上限。14 个仓库中 13 个有同名对。33 对中排除超出项目上限 11 对、单文件超 2 MiB 的 4 对、许可限制 3 对和硬件声明版本不一 1 对。按登记执行一次 `fetch.py --download-registered`，14 对共 9,997,153 字节，逐件核对长度、Git 对象和 SHA-256。与此前 212 对的 422 种文件摘要、190 个非空平移签名核对，无历史或跨仓碰撞。排重不能排除所有改画来源。
2. **独立判分。** 令 T 为 R/qa/transfer。以 `python -I -B T/run.py` 依次执行 `calibrate`、`seal`、`predict`、`score <预测摘要>` 和 `replay`。用前批已揭盲 11 对校准，原判保持且重入均被隔离。登记时已锁求解器，传输后再封存本批评分环境。只读原理图得到全部 14 份预测，预测摘要 `bf717a78…7eee8b48` 落盘后才读取配板判分。两轮评分摘要 `aabb0e93…74e0676e`，预测和评分逐字节一致。
3. **新工程结果。** 首版 10 个仓库来自 4 个账户，9 份可比原理图与配板的 557 个已声明触点均匹配。其中 8 份共 272 个焊盘可进入故障核验。既有四臂注入 0/3 恢复，五种实验方法亦均为 0/3。多接点单三臂 15/18，双三臂 1/1，四臂 0/1。四臂与前述试验重合，另有 19 个不同受损版本。派生对照中 2 例恢复、6 例无适合网络。4 个附加版中 2 个准入，149 个焊盘，多接点单三臂 16/16、双三臂 1/2。附加版派生对照 1 例恢复、1 例无适合网络。保留所有原拒绝。
4. **揭盲后。** `python -I -B R/qa/preview.py projection` 对首版唯一一组双三臂复算。候选只使用受损 XML，六端点逆补丁与原图逐字节相符，独立配板 23 个焊盘的同网关系从 17/31 恢复至 31/31，未新增错误对。常规供电投影遇到镜像方向拒绝。另以 `trial.py projection`、`attachments.py` 离线核对两份试绘，36 条线、23 个实例、27 个引脚、8 个接点，10 个标签各仅对应一个线端。通用几何核对不覆盖镜像标注，完整显示检查未过。未在该工程派发 AutoCAD。
5. **三侧路径。** 独立原始标签与既有七份导出锁定三处角点。精确端点、三段配置、原始值及其余臂均需核对，只有末段可以反向复用同一原东臂。Python 专项 108 项，五文件 715 项通过。运行 `node R/dual.mjs checked-dual` 和 `node R/dual.mjs verified-dual`，各批运行 `node R/mutations.mjs <批次名>`，两种编码各拒绝 4,368 次角色、方向和计数变异。重复运行不合并计数，原有任务顺序及阻断保持。另一工程两种编码保留 16 条链、8 处接触。
6. **实机。** 在健康的全新隔离件仅派发一次 `pnpm live-smoke --engineering "R/semantics/group.dwg" --authorize-write --terminal-plan`。原件、副本摘要未变化。项目 Python 执行 R/semantics 的 inspect_group.py 和 verify.py，原生清单、导出与四份 CLI 回执一致。295 条线、74 个点、86 个文字、10 个实例共 465 个模型身份，含新增 8 条路径线和 6 条附属臂。只增加 `check_frame_side_paths` 提示，零编辑。
7. **供电印刷证据。** `python -I -B R/pages/verify.py` 对同版材料重算。675 根控制线定标，显式和默认网络分别保留 21、72 根，全部 768 根对应。两个 19 路径字形各 35 段，默认名字形 14 路径 32 段。删除 19 次、等数替换 342 次均拒绝。17 个同构对照中 13 个正向和 1 个旋转可复核，2 处穿界、1 处镜像待核。实际全页笔序重排和方向互换结论不变。专项 40 项，合并原两文件 75 项通过。
8. **只读 Agent。** `python -I -B R/qa/agent.py` 验证新增范围，P3.93 两个旧结果逐字节保持。三条有效命令各一次确定性流和派发，均为 `needs_evidence`。七组摘要、范围或版次不符时未派发，四组参数错误退出 2。未调用真实模型，未验证完整 DSH 应用。
9. **块定义依赖。** `python -I -B R/native/verify.py check` 复核三版异常的四次观察和四族健康源的八次导出。异常三版零反链非布局定义各 1 个，各有 2 个样式 342 引用。健康四族同类定义数分别为 22、9、2、7，其中观察到样式引用的为 1、1、0、0。既往 28 个反例和本次重算摘要后的 48 个错角色、12 个错摘要均拒绝。专项 77 项通过。没有再次派发故障图。
10. **本机回归。** 初版类型与测试断言修正后，`pnpm typecheck`、`pnpm test`（2,543 项）、`pnpm smoke` 和 `node apps/cli/dist/index.js --help` 通过。`node --test dist/tests/unit/terminal-followup.test.js dist/tests/unit/power-review.test.js` 81 项通过。独立离线环境 `uv sync --project cader-mcp --locked` 与 `uv run --project cader-mcp --locked pytest -q cader-mcp/tests`，3,483 通过、815 跳过。含 corpus 环境 `uv run --project cader-mcp` 依次执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`（626 文件）、`cader-mcp smoke` 与 `pytest -q -rs cader-mcp/tests`，8,957 通过、2 项因 Windows 链接权限跳过。另验 3 份 benchmark Python 的 Ruff 和格式，基准说明四文件命令共 256 项通过。

## P3.95 镜像标注与双三臂复核

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · 2026-12-29 · [排障与未决](bugs.md#p395-镜像基点与穿框) · [来源与步骤](../../benchmark/README.md#p395-五向开关副本核验)

R 为本机 `.cader/runs/p395-20261229`，H 为 R/holdout，D 为 H/new/34。Node 24.9.0、pnpm 11.28.5、uv 0.11.15。离线组件与实机回执分别计数。

1. **揭盲后复核。** 项目 Python 执行 `-I -B R/qa/register.py stage`、`check` 绑定上期公开版及两份摘要。初次私有统计脚本先得到 64 个子集，后因循环序号重名而在打印引脚时越界。独立运行 `R/qa/graph.py`、`R/qa/trial.py` 核实供电端点与两件 64 组结果。第 34 件受损同段五个焊盘和远端一个焊盘由两个显式供电引脚联系。按段分隔坐标，独立端点图与原理图算法在 64 组中逐对相符。缺少任意一个端点时各缺 5、5、5、5、8、8 对。另案四臂缺 13 对，拒绝保持。
2. **投影。** `python -B benchmark/eagle_projection.py H/public p395-34 D` 与另一次隔离试绘分别生成受损和洁净 DXF。两版各 36 线、23 实例、27 引脚、3,652 轮廓、8 接点。执行 `-I -B R/qa/pre.py`，逐一确认两份独立投影、36 个句柄和六个计划，四处 0.4 mm、两处 0.254 mm。固定位次拒绝 33 号替换。实机前相关组件 165 通过、3 跳过，编辑前四组定向 166 通过。
3. **原生验证。** 在本工程首次新建隔离批次，每步先登记输入摘要和派发标记。仅使用 `pnpm live-smoke --engineering <输入> --authorize-write`。受损和洁净 DXF 各通过 `--save-dwg` 新建一个 DWG。对受损复开件用同一投影脚本的 `--bind` 固定六项 `dwg-edits.json`，再依次以 `--edits` 应用六项计划和回执中的逆计划。每次保存后使用 `--check` 及对应的 `--version`，四张 DWG 各以 `--proof-window -12,-12,275,192 --proof-monochrome` 打印。会话恢复时清点到七份，先核实洁净保存与复开件后仅补最后一份打印。共八次派发，无重放。原件摘要不变。
4. **整图。** 首次 `R/qa/before.py` 在第一份校样遇到控制点纵向跨度不足。用四角与 30 条线联合复核后运行 `R/qa/second.py`、`R/qa/post.py fixed|undo|clean`。按四态运行 `python -B benchmark/eagle_acceptance.py H 34`、`python -B benchmark/eagle_recheck.py inspect p395-20261229 34 <修复运行短名> <修复件摘要>`。另以 `-I -B R/selection/native_check.py` 复算原生命令、指纹、XML 逆变换和 3,804 个实体的标签。3,798 个实体未变，含其余 30 条线，除导线外 5,690 条打印路径及 62 处文字位置不变。36 条线独立配准最大残差 0.074413 pt。受损与撤销、修复与洁净对照在 72 和 144 dpi 各零像素差。前后变化 14、33 像素，超出六处笔画邻域均为零，144 dpi 六处均有独立差异。Poppler 同窗放大对照另核两处穿框。
5. **文字。** `R/labels/plot/audit.py`、`contacts.py`、`contact-negative.py` 检查全部四版，保留首份校样漏拦。五组网络标签 76 笔、两个开关字段 37 笔，检查落点、字形和框角。电路区单独核 47 个文字，保留两处穿框。交叉诊断专项 14 项负例均拒绝，两个等价逆向对照通过。
6. **只读 Agent。** `node benchmark/eagle_agent.mjs --help` 和 `-I -B R/qa/agent.py` 调用 34 号命令，确定性 DSH/Cordis 一次流、一次只读派发，首项 `review_text_crossings`。八份错误绑定均零派发，三个非法编号返回 2。`R/qa/repair-series.py` 逐一复跑 9 至 33 号，25 份输出与历史记录逐字节一致。未调用真实模型，未验证完整 DSH 应用。
7. **完整回归。** `pnpm typecheck`、`pnpm test`、`pnpm smoke` 通过，Node 2,545 项。定向 `node --test dist/tests/unit/repair-review.test.js` 首次越界编号过期，修正后 19 项通过。`uv run --project cader-mcp ruff check cader-mcp` 和 `ruff format --check cader-mcp` 通过，631 个文件。项目 Python smoke 通过，既有 Pydantic 对 lifespan 前向引用的警告保留。`uv run --project cader-mcp pytest -q -rs cader-mcp/tests` 完整环境 9,172 项通过、两项因 Windows 链接权限跳过。独立临时环境离线 `uv sync --project cader-mcp --locked` 后无 corpus 测试 3,636 项通过、877 项跳过。另用 `--locked --group corpus` 复跑本轮十份相关测试文件，365 项通过、两项跳过。额外核对 11 份基准源码，格式全部通过。9 份 Ruff 通过，另两份共 13 个既有 C408 提示。逐项比较 2730bdd 与当前版本，触发规则、代码段和数量均未变。

## P3.96 两处标注净距与远端电源反例

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · 2026-12-29 · [排障](bugs.md#p396-穿框复验和局部误判) · [来源和步骤](../../benchmark/README.md#p396-五向开关净距与独立四臂诊断)

下文用 R 表示本机 `.cader/runs/p396-20261229`，H 表示 R/holdout，D 表示 H/new/35。原件、已有 34 号和既往评分未改。既有回执仅作只读复核。

1. **新投影。** 用项目 Python 的 `-I -B R/qa/register.py stage` 和 `check` 校验既有公开配对资料。先在隔离目录试绘，再以 `python -B benchmark/eagle_projection.py H/public p396-35 D` 生成 35 号。执行 `R/qa/pre.py`，双版投影复算各 3,804 个实体，逐一核实 36 条线与六个端点。四处移距 0.4 mm，两处 0.254 mm。实机前七份相关组件测试 217 项通过、3 项跳过。新旧投影只允许版本标题和两处标注变化。
2. **受控实机。** 经 `pnpm live-smoke --engineering <输入> --authorize-write`，受损和洁净投影各用一次 `--save-dwg`。投影脚本的 `--bind` 核定复开件，使用两次 `--edits` 分别应用六个端点计划和登记的逆计划。每次保存后执行 `--check` 及对应的 `--version`，再以 `--proof-window -12,-12,275,192 --proof-monochrome` 对四个结果分别打印。八份登记、回执和源摘要匹配，原件未变。依次执行 `R/qa/second.py`、`R/qa/post.py fixed|undo|clean`，末次核实八条派发。未开放对定义成员的编辑权限。
3. **四态复算。** 执行 `python -B benchmark/eagle_acceptance.py H 35` 和 `python -B benchmark/eagle_recheck.py inspect p396-20261229 35 <修复运行短名> <修复件摘要>`，观察逐项相同。用 `R/labels/native_check.py` 独立核对实体、未改指纹和 36 条打印导线，最大单轴残差 0.074413 pt，5,690 条非导线路径不变。72、144 dpi 分别变化 14、33 像素，均在六个端点邻域内。前后两组对照各零像素差，另用 Poppler 144 dpi 渲染亦分别相同。72 dpi 下两个端点缺少独占像素。
4. **标注。** `R/qa/probe.py before fixed undo clean` 比较 34 和 35 号同态实机输出，四次各有 236 笔未变，另八笔移位后字形网格一致。独立 `R/labels/paper.py`、`annotation_delta.py` 和 `controls.py` 核对字形、坐标与 20 个变异。两处纸面包络扣除半笔宽的保守净距为 1.26 和 1.32 pt，均超过本案例 1 pt 的复核下限。定向 `test_eagle_switch_contacts.py` 42 项通过。
5. **受损图与反例。** `R/branches/verify.py` 的 record 和 check 一致。受损 XML 单独输入时，两处重复中心拒绝，第三处得到两种本地候选和一种计入远端供电的候选。后验对照 16 个子集、15 种四臂分组、9 个反例与 16 种等效表示，证据只支持限定域内诊断。另用 `R/native/verify.py` 核对旧 4 份截断和 8 份成功导出，92 份重算摘要的变异和 12 个摘要错配均拒绝。没有重试原生读取。
6. **Agent。** 执行四个受影响入口的 `--help`，`node --test dist/tests/unit/repair-review.test.js` 21 项通过。用 `R/qa/agent.py` 核对 35 号一次确定性流和一次派发，11 份错绑定均零派发，三个非法编号返回 2。用 `R/qa/repair-series.py` 复跑 9 至 34 号，26 份输出与上期逐字节相同。未调用付费模型，未验证完整 DSH 应用。
7. **全量回归。** `pnpm typecheck`、`pnpm test`、`pnpm smoke` 通过，Node 2,547 项。执行 `uv run --project cader-mcp` 下的 `ruff check cader-mcp`、`ruff format --check cader-mcp`、`cader-mcp smoke`、`pytest -q -rs cader-mcp/tests`，格式 636 个文件，9,432 项通过、两项因 Windows 链接权限跳过。独立临时环境 `uv sync --project cader-mcp --locked` 后确认不含 corpus 依赖，3,733 项通过、1,040 项跳过。另用 `--locked --group corpus` 复跑 13 份相关文件，625 项通过、两项跳过。七份改动的基准 Python 文件格式均通过，五份 Ruff 无提示，另两份与 51aece5 逐块比较，4 和 9 个既有 C408 提示未变。

## P3.97 远端异网交叉与板侧图例

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · [当日记录](2026-12-29.md#p397-远端异网交叉与板侧图例) · [固定版次、命令与验收范围](../../benchmark/README.md#p397-远端异网交叉与板侧图例)。下文 R 指本机 `.cader/runs/p397-20261229/`。原始资料、回执及复核脚本仅本机保存。

1. **锁定输入。** 在项目 Python 环境用 `python -I -B R/qa/register.py stage` 首次排他登记后只用 `check` 校验。独立复核旧登记的顺序、摘要及原件字节。分别用 `python -I -S -B` 跑 `R/branches/verify.py check` 和 `R/board/verify.py check`。前者只把受损 XML 送入定位器，核对已有案例、选择器拒绝、内交点、16 个子集与两处次级分支。后者同时对照原件与损伤件，425 个变异均拒绝。原始导入顺序修订前的板侧回执保留，现用 verified-v2.json。专项 pytest 分别 58、137 项通过，供电联合三文件 155 项通过。
2. **走线。** `python -I -B R/qa/route-audit.py` 以百万分之一毫米整数坐标独立变换并查集复算，供电 22 个结点、15 对可达，地网 65 个显式结点、仅一对可达。逐个去除供电 21 条边后分别余 6、7、10 对，次数 9、3、9。地网 47 次去边有两次丢失仅有的一对，其余 45 次不改变配对数。68 次去边和七项额外对照都保留触点清单，却均被走线检查拒绝。`test_eagle_peer_routes.py`、`test_eagle_peer_review.py` 共 82 项通过。
3. **只读 Agent。** Python 与 Node 两个研究入口的 `--help` 通过。按基准手册执行 `snapshot`、`inspect` 和 Node 入口，绑定与离线结果一致。`node --test dist/tests/unit/power-review.test.js` 20 项通过。`python -I -B R/qa/agent.py` 复跑确认一条确定性 DSH 流、一次只读派发，状态 `needs_evidence`、映射 `refused`。七个绑定错误均在派发前退出 1，五个参数错误退出 2，三个历史模式与 P3.94 输出逐字节一致。未运行真实模型、CAD 或完整 DSH 应用。
4. **原生快照。** `python -I -B R/native/verify.py check` 核对三版四次截断和四族八次正常导出。三版未解析的不同指针值为 951、880、994，正常件均为零。五对双向核验只容许指定计时字段及同成员命名反链次序差异。52 个反例均拒绝，含删线、符号零、相邻浮点值和代理字节变化。专项 115 项、联合 302 项通过。停用 ezdxf 时两项通过、113 项跳过。未重试异常原图。
5. **全量回归。** `pnpm typecheck`、`pnpm test`、`pnpm smoke` 通过，Node 2,550 项。用 `uv run --project cader-mcp` 执行 `ruff check cader-mcp`、`ruff format --check cader-mcp`、`cader-mcp smoke`、`pytest -q -rs cader-mcp/tests`，格式 643 个文件，9,824 项通过、两项因 Windows 文件及目录链接权限跳过。独立临时环境 `uv sync --project cader-mcp --locked` 后 4,012 项通过、1,153 项跳过。以 `--locked --group corpus` 复跑八个相关文件，587 项通过。基准目录改动的六份 Python 文件 Ruff 与格式通过。`python -I -B R/qa/preflight.py` 核对版次、四份私有复验结果和 Agent 历史输出。

## P3.98 双面轮廓与孤立过孔

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · [当日记录](2026-12-29.md#p398-双面轮廓与孤立过孔) · [固定版本与示例](../../benchmark/README.md#p398-双面轮廓与孤立过孔)。下文 R 指本机 `.cader/runs/p398-20261229/`。用 Node 24.9.0、pnpm 11.28.5 和项目锁定的 Python 环境执行。

1. **配对登记。** `python -I -B` 下分别运行 `R/qa/register.py` 和 `R/qa/register-touch.py`，各首次排他 stage 后只运行 check。保留 P3.94 第十对、P3.90 第九对原始文件顺序及摘要。首次独立脚本停用 site 时缺 cader_mcp，显式加载项目源码后可复算。
2. **供电与接点。** `python -I -S -B` 下复跑 `R/branches/controls.py`、`experiments.py`。四份已揭盲对照一份符合限定判据。移除 13 个供电口、三处本地及五处旁证标签，重复两个三岔标记或在 38 段中逐段给主交点加标签，常规整图三项检查仍通过，专项拒绝 61/61。倒转网络、分段及每线首尾不改变输出。供电专项 pytest 70 项通过，联合 182 项通过。
3. **分层走线。** `R/qa/check.py`、`cuts.py` 同样使用 `-I -S -B`。五个相关信号逐条去掉 44 条边，触点映射均未变，分量复核拒绝 44/44。对调同一通孔附近两条走线的层别仍保留逐层焊盘及过孔端点次数，复核拒绝。三个无走线过孔各向左右平移 0.000001 mm，六份分量统计不变，版本复核全部拒绝。`test_eagle_island_review.py` 105 项通过。
4. **矩形几何。** `python -I -S -B R/board/verify.py`、`R/board/grid.py` 和 `R/qa/touch-check.py`。89 项变异均拒绝，含五个版次和 84 个结构对照。独立整数网格 441 个矩形含自身共 97,461 对，分类、长度和距离平方一致。专项 140 项通过。
5. **原生导出。** `python -I -B R/native/verify.py check` 对账三版四次截断、四族八次完整导出。30 项摘要、属主、声明、标志、调序及提前终止反例拒绝。另四个有效的实例隐藏位变化均检出并保留默认计数。专项 39 项通过。未重放旧失败。
6. **Agent。** 执行三个受影响入口的 `--help` 和手册两组示例。`node --test dist/tests/unit/power-review.test.js dist/tests/unit/repair-review.test.js` 48 项通过。`python -I -B R/qa/agent-final.py` 两份新观察分别一次确定性 DSH 流及一次派发，九个错绑定在派发前退出 1，六个参数错误退出 2，四份旧模式输出不变。`python -I -B R/qa/repair-series.py` 读取 9–35 号旧回执，27 件逐字节相同。`R/qa/preflight.py` 再对账。未接真实 CAD、付费模型或完整 DSH 应用。
7. **回归。** 在允许测试硬链接与本机缓存的环境执行 `pnpm typecheck`、`pnpm test` 和 `pnpm smoke`，2,557 项通过。执行 `uv run --project cader-mcp` 下的 `ruff check cader-mcp`、`ruff format --check cader-mcp`、`cader-mcp smoke` 及 `pytest -q -rs cader-mcp/tests`，649 份文件格式通过，10,178 项通过，两项 Windows 文件及目录链接权限跳过。另以 `uv sync --project cader-mcp --locked` 配置独立临时基础环境，不含 corpus 时 4,328 项通过、1,191 项跳过。使用 `--locked --group corpus` 定向八个文件，582 项通过。四个改动的基准 Python 文件 Ruff 和格式检查通过。

## P3.99 新工程首测与整板分层核对

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · 2026-12-29 · [首测结论](2026-12-29.md#p399-新工程首测与整板分层核对) · [公版复验](../../benchmark/README.md#p399-新工程首测与整板分层核对)

### 登记、首测与独立重放

使用 `.cader/runs/p399-20261229/` 私有目录，先按元数据登记，再以 [dba9706](https://github.com/codesknight/Cader/commit/dba970646567e270667d61527c5a6792440aa203) 为基线校准。前批 14 对预测和评分逐字节一致，历史 226 对共 450 个文件身份、204 个布局签名。14 个旧样本全部隔离，另测 9 组合成分组。首次预测阶段阻止打开板图，评分阶段才解释板图。下面记录已执行的一次性步骤，不在封存目录重复采集或评分。

| 阶段 | 本地 Python 驱动及参数 | 对照 SHA-256 |
|---|---|---|
| 选择 | `prospects/register.py stage` | `1f229c4477e4ecbaebed376d1c9f65933326184375d20292faeca113cbe8960f` |
| 登记 | `prospects/register.py check` 核对 | `471e69feb6cc77fa88cbdd07189dda20cf4952bfe28c6c81218f089909c9363f` |
| 校准与封存 | `qa/transfer/run.py calibrate`、`seal` | `f0f615e11f7d822223efb22049b312dcc381b0f02582214de61e884c74a5ff60` |
| 采集与接收 | `prospects/fetch.py --download-registered` 后执行 `receive <回执摘要>` | `41791fa6c19e458f187587212b2abfcb7bec9f146141a210a1c50ac251ab6f90` |
| 原理图 | `predict` | `292bfcbee4334c03d55ac2725496085005441e1f57f7e39e4bf31c9cc6a5de9c` |
| 配板与独立重放 | `score <预测摘要>`、`replay` | `05c868e83dbf3797397a407e20ad7ff25baef79976f63fc2738a69a49dfc5e28` |

唯一主组样本含 115 个器件，111 个接线，305 个引脚、305 个板触点、75 个信号，单侧多出及网名冲突均为零。原图 164 段、325 线，共 1,948 对关系一致。原有四臂首测为 0/3，附加五法合计拒绝 15 次。第一、三处首测诊断分别缺 189、12 对，第二处未给计数。额外多接点试验共 22 项，与四臂重合 2 项，另有派生例一项，分开记录。

### 揭盲后复核与反例

- `python -I -S -B` 运行本批 `qa/post.py` 与 `qa/adversarial.py`。第三处从 1,936 恢复到 1,948 对，16 个子集逐对复算，仅掩码 15 完整。14 个非空局部修复均拒绝再次定位。11 条目标线逐一删除、换层、移端、复制，44 次触点清单不变但均拒绝。反向注入与损伤图完全一致。另两处只读对照仍拒绝。
- `board/next/air.py` 分开核对端点、标称线宽和焊盘包络。删边后端点图丢失 5、8、9 对分别为 6、4、1 次。加入名义宽度及焊盘轮廓有 5 次仍保持几何连通。第二网的 19 层标记在另一段，未算作铜线。第一网另用 `branches/next/count.py` 对照 16 个子集和 15 种分组，本地各有二解，加入 18 个单线远端叶后均剩一解。未开放自动修复。
- `board/verify.py` 对已揭晓旧板核对 5 个版本反例及 304 个结构反例。46 次等计数换层、6 次无端过孔移至异网、8 次有端过孔移位、115 次单线换层、58 个板接点和 71 个原理图引用变异均拒绝。逐层附加叶的判定独立复算。
- `native/independent.py` 对 18 条合成预期先登记 152 个字段。双份同步删线、移端、改标签、变更隐藏归属、交换属性身份、改块身份均检出。188 次单键变异沿用旧摘要全部拒绝，换摘要后 126 次结构拒绝、62 次报告差异。事后连同预期一起重制及范围外共同遗漏仍可能完全吻合。
- 首批预检误取第二处缺失数，改为验证首轮无数值且拒绝，揭盲后才取 42。隔离示例漏加 `cader-mcp/src` 后已补齐并实跑两对。新增公版模块和测试早期未用导入、行长及原生三项边界失败已修正。[问题记录](bugs.md#p399-重复接点与双份共同缺失)保留限制。首次档案验证漏收本阶段指标，已将表头改回解析器要求的「指标」。

### 回归

```powershell
pnpm typecheck
pnpm test
pnpm smoke
uv run --project cader-mcp ruff check cader-mcp
uv run --project cader-mcp ruff format --check cader-mcp
uv run --project cader-mcp cader-mcp smoke
uv run --project cader-mcp pytest -q -rs cader-mcp/tests
uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_six_tree.py cader-mcp/tests/test_eagle_layer_audit.py cader-mcp/tests/test_native_witness_fields.py cader-mcp/tests/test_eagle_five_tree.py cader-mcp/tests/test_eagle_island_review.py cader-mcp/tests/test_eagle_peer_routes.py cader-mcp/tests/test_native_member_order.py cader-mcp/tests/test_native_snapshot_coverage.py
```

TypeScript 类型检查通过，2,557 项测试通过。DSH 组件 smoke 与 Python smoke 通过。Ruff 检查和格式通过，另对四个新增 benchmark 模块执行两项 Ruff 检查。主环境 Python 测试 10,468 通过，2 项主机链接能力跳过。八文件 646 通过。独立临时环境 `uv sync --project cader-mcp --locked` 后执行 `uv run --project cader-mcp --locked pytest -q cader-mcp/tests`，不装 corpus 时 4,587 通过、1,222 跳过。新增六端组 94、分层组 86、原生组 110 均已纳入 corpus 工作流。无真实模型、真实 AutoCAD 或完整 DSH app profile 测试。

## P3.100 四臂分项诊断与只读规划

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · 2026-12-29 至 30 · [命令示例](../../benchmark/README.md#p3100-四臂分项诊断与只读规划) · [问题](bugs.md#p3100-同位对象与整图显示漏项)

### 证据分层

- 旧版本登记、首测及重放均只读。以 P3.99 原件建立两份独立非链接副本。使用 `cader-mcp/.venv/Scripts/python.exe -I -B` 依次核对本机 `.cader/runs/p3100-20261229/` 中的 `qa/stage.py`、`qa/agent.py` 和 `qa/preflight.py`。未重新采集或覆盖上期盲测。首测四臂 0/3，揭盲后可精确逆补 1/3。
- `branches/verify.py` 对照第一处 16 个子集和 15 种分组。每个子集核对断开对身份。18 条单线远端叶逐一可区分本地二解。42 个触点清点不变的变异都被拒绝。独立移除一只无端过孔后只读观察如实计为 31，外层原件绑定与预期 32 会拒绝换件。
- `duplicate/verify.py` 用 64 个四顶点简单图得到 15 个不同分组。各子集原始 85 个接点记录按字节和次序保持。局部、加单线远端叶、全网三种口径下，零缺失的几何组合数为 2、1、1，分开标记对象后为 4、2、2。146 个拒绝对照含 14 个局部回接、21 个记录与分隔变异、21 个原理图引用、16 个板引用、52 条换层及其他边界。
- Python 两种专项合成各为 40、112 项。联测新入口和六端组 138 项，三个旧入口文件 201 项。检查相同内容换件、错误句柄、读取后件时前件被改写等。P3.100 新增测试共 196 项。资料换件、模拟授权撤销、超时信号、清理阶段变更及输出污染均保留拒绝。[排障](bugs.md#p3100-同位对象与整图显示漏项)保留早期失败。
- 实跑 `python benchmark/eagle_power_review.py --help`、`node benchmark/eagle_power_agent.mjs --help` 与手册的 snapshot、inspect 和 Agent 命令。确定性 DSH 组件接收一次工具请求，六项任务按 2、1、3 三处排序。历史六种输出逐字节相同，11 组跨版或摘要错误均零派发，7 组用法错误均返回 2。三次核对绑定，不开放写入。与现场证据及真实模型能力分开。
- 私有 `next/` 八份报告重算一致。四态内存端子对为 1,936、1,948、1,936、1,948，34 个编辑约束反例均拒绝。15 个外观反例中，原通用几何及字段检查共同漏掉 6 个，附加独立显示检查拒绝全部。另组控制删除 dot、改变三类线宽或改变标题参数，5 次仍各有 2,538 项相同。两组口径不合并，无真实 AutoCAD 或整图验收结论。

### 仓库回归

```powershell
pnpm typecheck
node --test dist/tests/unit/power-review.test.js dist/tests/unit/repair-review.test.js
pnpm test
pnpm smoke
uv run --project cader-mcp ruff check cader-mcp
uv run --project cader-mcp ruff format --check cader-mcp
uv run --project cader-mcp cader-mcp smoke
uv run --project cader-mcp pytest -q -rs cader-mcp/tests
uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_branch_review.py cader-mcp/tests/test_eagle_double_supply.py cader-mcp/tests/test_eagle_ground_leaves.py cader-mcp/tests/test_eagle_six_tree.py cader-mcp/tests/test_eagle_island_review.py cader-mcp/tests/test_eagle_power_review.py cader-mcp/tests/test_eagle_supply_pair.py cader-mcp/tests/test_eagle_layer_audit.py
```

TypeScript 类型检查通过。定向 Node 52 通过，全量 2,561 通过，DSH 组件 smoke 通过。Python Ruff 与 657 文件格式核对、协议 smoke 通过，额外四个 benchmark 模块的两项 Ruff 检查亦通过。Python 主环境 10,664 通过、2 项主机链接能力跳过。八文件 corpus 582 通过。在独立临时目录执行 `uv sync --project cader-mcp --locked` 和 `uv run --project cader-mcp --locked pytest -q cader-mcp/tests`，无 corpus 环境 4,783 通过、1,222 跳过。未运行付费模型、实机或完整 DSH app profile。

## P3.101 功能引脚与出版笔画

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · [实施](2026-12-30.md#p3101-功能引脚与出版笔画) · [复验命令](../../benchmark/README.md#p3101-功能引脚与出版笔画) · [问题](bugs.md#p3101-功能脚漏画与属性归属) · 2026-12-30

| 层次 | 实际命令或输入 | 结果 |
|---|---|---|
| 目标专项 | 虚拟环境 Python 的 `-I -B -m pytest -q cader-mcp/tests/test_eagle_pin_witness.py cader-mcp/tests/test_eagle_display_inventory.py` | 74 通过。三个基准模块和两个测试文件的 Ruff 检查与格式核对通过 |
| 真实公开资料 | 按基准页运行 `uv run --project cader-mcp --locked --group corpus python -I -B -` | Watterott 版 195 支脚、48 个实心接点、2 个空心圈。OpenEVSE 版源端 368 脚、1 支功能脚。低精度上下文复跑相同 |
| 笔画反例 | 本机 paper/verify.py 在各核验层分别构造删除与重复 | 390 次单脚、96 次接点、4 次轮廓、16 次控制点、8 次圆周节点、1 次去功能、15 次版本控制，合计 530 次预期拒绝。单脚试验逐条调用定向线段匹配 |
| 源端反例 | 本机 branches/verify.py，登记图对、三种原损伤及变异 | 59 次外层拒绝，其中 47 次另验内部结构也全部拒绝。平移两个对照的汇总保持，不能证明位置 |
| 其他出版资料 | 事前冻结目标目录所列 PDF，核对 Git 对象、207,589 字节和版本，使用 pdfplumber 及 pdftoppm 看整页与题栏 | 一页、8 个图像对象。手册中的板件标注页不用于原理线配准 |
| 合成原生 | ezdxf 1.4.4，内存写出前固定 21 项、173 个字段。首轮 17 对，补测 16 对，两轮各自复跑一致 | 14 类共同变异，显式字段或身份区分 9 类，加次序 10 类，再加逻辑父 11 类。1 类锁位缺证，2 类超范围。公版保持拒绝 |
| 属性与成员补测 | 5 个块记录下 13 个直接成员、10 个属性与属性定义锚点 | 另检出删成员和移属性。范围外同一线段端点仅变一个浮点末位时仍漏检 |
| 测试目录 | 本机 fixtures/verify.mjs、failure.mjs，两套组件与失败对照 | 首次新增路径断言 22/52，修正后 52/52。观察到两套各 590 与 440 个目录名，正常及失败收尾无残留，调换根身份时拒删。强制终止未验证 |
| Node | `pnpm typecheck`、`pnpm test`、`pnpm smoke` | 类型通过，2,561 通过。确定性组件 smoke 通过 |
| Python | `uv run --project cader-mcp` 后接 `ruff check cader-mcp`、`ruff format --check cader-mcp`、`cader-mcp smoke`、`pytest -q -rs cader-mcp/tests` | 检查通过，659 份格式符合。协议三项通过，有 lifespan 前向引用警告。10,738 通过，Windows 文件及目录符号链接各跳过一项 |
| 基础环境 | 独立临时环境执行 `uv sync --project cader-mcp --locked`，同环境 `uv run --project cader-mcp --locked pytest -q cader-mcp/tests` | 确认无 ezdxf、pdfplumber、numpy 和 pypdfium2，4,857 通过、1,222 跳过 |

下列 corpus 组的十个文件另跑 656 项通过。

```powershell
uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_display_inventory.py cader-mcp/tests/test_eagle_pin_witness.py cader-mcp/tests/test_eagle_branch_review.py cader-mcp/tests/test_eagle_double_supply.py cader-mcp/tests/test_eagle_ground_leaves.py cader-mcp/tests/test_eagle_six_tree.py cader-mcp/tests/test_eagle_island_review.py cader-mcp/tests/test_eagle_power_review.py cader-mcp/tests/test_eagle_supply_pair.py cader-mcp/tests/test_eagle_layer_audit.py
```

早期私有 DXF 探针曾误认为辅助函数保留 CLASS，改为独立核对 15 个原始行并确认返回空列表。初期脚本 lint 有 25 项问题，调整后九份脚本两项检查通过。真实模型、真实 CAD、完整 DSH app profile 均未运行，不改写旧实机结果。

## P3.102 六端树四态复验与属性归属

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · [实施](2026-12-30.md#p3102-六端树四态复验与属性归属) · [复验命令](../../benchmark/README.md#p3102-六端树四态复验与属性归属) · [问题](bugs.md#p3102-端点绑定与复开归属) · 2026-12-30

| 范围 | 实际命令或材料 | 结果 |
|---|---|---|
| 已揭盲图对 | 按基准页运行 `uv run --project cader-mcp --locked --group corpus python -I -B -`。另用 qa/verify.py 跟踪全部内存读取 | 原件及低精度上下文复跑一致，四态逐对象复核通过。23 次内存读回逐次核对 176 条链，首建两份各有 352 个字段被加载器规范化 |
| 端组与显示 | 本机 branches/verify.py、display/verify.py | 16 个子集写前和复开缺对数一致，只有第 16 种为零。47 个端组反例及 76 次显示拒绝。显示与拓扑各自不能发现目标树外的轮廓改动 |
| 计划与对象 | 本机 qa/mutate.py 初测及 qa/after.py 复验 | 60 次计划、24 次浮点末位、13 次换版、11 次绑定前控制、7 次越权、4 次批内陈旧、3 次错误损伤及 2 次跨层拒绝。个别控制有重叠，不累加为独立样本 |
| 已有回执 | 本机 qa/archive.py 复核 9 至 35 号受损副本 | 27 件，114 个操作，新旧绑定一致，7 个操作使用原生读数。没有写入或重放任何实机命令 |
| 合成二进制 | 本机 native/verify102.py 与 `uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_native_attribute_chain.py` | 11 项通过。22 对合成流中 21 对可比，缺子项的一对拒绝。两侧相反三循环有 3 个共同异常键，同错值为 0。旧原生读取均拒绝 |
| Node | `pnpm typecheck`、`pnpm test`、`pnpm smoke` | 类型通过，2,561 通过，确定性组件 smoke 通过 |
| Python | `uv run --project cader-mcp` 后接 `ruff check cader-mcp`、`ruff format --check cader-mcp`、`cader-mcp smoke`、`pytest -q -rs cader-mcp/tests` | 检查通过，663 份格式符合，协议三项通过，有 lifespan 前向引用警告。10,912 通过，Windows 文件及目录符号链接各跳过一项 |
| 独立基础环境 | `uv sync --project cader-mcp --locked` 与 `uv run --project cader-mcp --locked pytest -q cader-mcp/tests` | 首轮缺 ezdxf 有 12 项错误。分离可选绘图和纯 XML 用例后，4,862 通过、1,299 跳过。未把缺库环境当作绘图实测 |

四份新增测试文件另跑 174 项通过，含旧投影与分支回归的下列十份文件共 440 项通过。测试集有交叠。初次字体缓存出现 stringOffset 警告，复核没有改动系统字体。真实 CAD、真实模型与完整 DSH app profile 未运行。

```powershell
uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_six_replay.py cader-mcp/tests/test_eagle_six_topology.py cader-mcp/tests/test_eagle_six_display.py cader-mcp/tests/test_native_attribute_chain.py cader-mcp/tests/test_eagle_projection.py cader-mcp/tests/test_eagle_p375.py cader-mcp/tests/test_eagle_p377.py cader-mcp/tests/test_eagle_six_tree.py cader-mcp/tests/test_eagle_display_inventory.py cader-mcp/tests/test_eagle_branch_review.py
```

## P3.103 六端树复验接入只读规划

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · Milestone 3 进行中 · [当日日志](2026-12-30.md#p3103-六端树复验接入只读规划) · [命令与输入](../../benchmark/README.md#p3103-六端树复验接入只读规划) · [限制](bugs.md#p3103-复核结果隔离与文字定位)

| 执行项 | 结果 |
|---|---|
| `pnpm typecheck`、`pnpm test`、`pnpm smoke` | 类型检查通过，2,565 项通过。DSH 组件夹具通过 |
| `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp cader-mcp smoke` | 通过，格式检查覆盖 664 个文件，协议离线检查通过 |
| `uv run --project cader-mcp pytest -q -rs cader-mcp/tests` | 10,949 通过，Windows 文件与目录符号链接各跳过 1 项 |
| 新临时环境 `uv sync --project cader-mcp --locked` 和 `uv run --project cader-mcp --locked pytest -q cader-mcp/tests` | 独立确认不含 corpus 依赖，4,881 通过、1,317 跳过 |
| 两个改动的基准 Python 模块 | Ruff 检查与格式复检通过。绑定和属性值两文件 77 项通过，十文件专项 443 项通过，存在重叠 |

```powershell
uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_six_replay.py cader-mcp/tests/test_eagle_six_topology.py cader-mcp/tests/test_eagle_six_display.py cader-mcp/tests/test_native_attribute_chain.py cader-mcp/tests/test_eagle_projection.py cader-mcp/tests/test_native_attribute_values.py cader-mcp/tests/test_eagle_power_review.py cader-mcp/tests/test_eagle_six_tree.py cader-mcp/tests/test_eagle_display_inventory.py cader-mcp/tests/test_eagle_branch_review.py
```

- **本地图对。** 重新校验三组双摘要与目录身份，执行新批次的 `snapshot`、`inspect` 和确定性 Agent。三次快照、一次派发、一次工具结果。25 个汇总字段与 P3.102 观察一致。七条旧成功输出逐字节相同。11 组未登记、错序或跨批图对均零派发，另 7 组参数错误返回 2。
- **复核拒绝。** 分别扰动四态、16 个子集、全部计数和限制声明。确定性 DSH 故障注入另跑 13 组，含正常对照、三个阶段更换范围、复用旧回执、撤权及中止。未授权和初始绑定变化均零派发。清理后发现变化则不返回计划。
- **原生证据边界。** 24 项合成记录共列 127 个字段，健康件 125 个可比，另两个定义缺锁位。旧 22 对按原配方重建，21 对可比、1 对缺子项拒绝。另 7 对检出定义、基点、末位坐标和成员差异。旧原生入口对 29 对全部拒绝。两项额外字高负控分开计。
- **既有实机证据。** 9 至 32 号各核两份首读，另核 33 至 35 号。仅复查历史回执。35 号另做两个内存属主变异，原始组核对均拒绝。新件的 548 个可见文字含 228 项左对齐冗余次点、132 项非左对齐首点。13 个定向异常均被独立合成对照拒绝。没有执行新实机、模型服务或完整 DSH 应用。
- **目录隔离。** 定向 `node --test dist/tests/unit/agent-text-trial.test.js` 279 项通过。278 个新目录均释放，仓库原有同前缀目录集合未变。筛选、模拟初始化失败与同路径换目录分别复查。

## P3.104 原生属性归属与文字锚点

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · Milestone 3 进行中 · [当日日志](2026-12-30.md#p3104-原生属性归属与文字锚点) · [命令与输入](../../benchmark/README.md#p3104-原生属性归属与文字锚点) · [限制](bugs.md#p3104-原始属主被改写与重算误差)

| 执行项 | 结果 |
|---|---|
| `pnpm typecheck`、`pnpm test`、`pnpm smoke` | 类型检查通过，2,565 项通过，DSH 组件夹具通过 |
| `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp cader-mcp smoke` | 检查通过，667 文件格式通过，协议离线通过 |
| `uv run --project cader-mcp pytest -q -rs cader-mcp/tests` | 收窄长度前 11,117 通过，2 项跳过 |
| `uv run --project cader-mcp pytest -q -rs -p no:cacheprovider cader-mcp/tests` | 最终 11,118 通过，Windows 文件与目录符号链接各跳过 1 项 |
| 临时基础环境 `uv sync --project cader-mcp --locked`、`uv run --project cader-mcp --locked pytest -q cader-mcp/tests` | 最终 4,923 通过、1,444 跳过，新增 1 项需 corpus |
| 四个改动的 Python 基准模块 | Ruff 与格式复查通过。新增三测试文件 167 项通过，十文件专项 406 通过、2 项跳过，分母有重叠 |

```powershell
uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_native_chain.py cader-mcp/tests/test_eagle_native_text.py cader-mcp/tests/test_native_attribute_height.py cader-mcp/tests/test_eagle_recheck.py cader-mcp/tests/test_eagle_acceptance.py cader-mcp/tests/test_eagle_six_replay.py cader-mcp/tests/test_native_attribute_chain.py cader-mcp/tests/test_native_attribute_values.py cader-mcp/tests/test_eagle_projection.py cader-mcp/tests/test_native_dwg.py
```

- **已存实机回执。** 每案按清单复核 2 份投影、4 份保存读回、2 份编辑输入和 4 份校样输入。对 27 件已有读回各做 8 种内存变异，共 216 项全部拒绝，含 54 项解析后消失的错误属主。35 号另在 12 个输入位置逐一注入变更并重算摘要，均在相应位置停止。原文件不变。
- **确定性 Agent。** 逐案执行 `node benchmark/eagle_agent.mjs <批次> <编号> <修复运行短名> <修复件摘要>`。9 至 35 号均为一次流、一次只读派发，27 条输出与原记录逐字节相符。另核两份帮助与 35 号文档命令。
- **文字位置。** 24 案 48 对首次读回，10,066 项有效锚点。1,490 项允许多种步幅。十项越界变异拒绝，替换为另一已见步幅仍不可分。新工程只做内存校准对照，每份 119 个 TEXT 和 6 个隐藏属性。36 项定向变异和 125 次单项缺失均拒绝，双侧相同偏差未检出。
- **合成字高。** 15 对中 9 对位置相符可比较、6 对缺项或错位拒绝。原生旧入口 15 对均拒绝。没有执行新的实机调用、真实模型、完整应用或物理通断验证。

## P3.105 六端树双样件原生读回

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · Milestone 3 进行中 · [当日日志](2026-12-30.md#p3105-六端树双样件原生读回) · [输入及约束](../../benchmark/README.md#p3105-六端树双样件原生读回) · [排障](bugs.md#p3105-共同位移偏差与截断前缀属主)

| 执行项 | 结果 |
|---|---|
| `pnpm typecheck`、`pnpm test`、`pnpm smoke` | 首轮和更新帮助后均通过，最后一轮 2,565 项通过，DSH 组件夹具通过 |
| `pnpm build`，`node apps/cli/dist/index.js` 分别加 `--help`、`help`、`exec --help` | 构建通过，三个入口均含截断定位限制，帮助字节一致 |
| `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp cader-mcp smoke` | 通过，格式覆盖 669 个文件，离线协议通过 |
| `uv run --project cader-mcp pytest -q -rs -p no:cacheprovider cader-mcp/tests` | 11,289 通过，Windows 文件与目录符号链接各跳过 1 项 |
| 临时基础环境 `uv sync --project cader-mcp --locked`、`uv run --project cader-mcp --locked pytest -q -p no:cacheprovider cader-mcp/tests` | 确认不含 corpus，4,986 通过、1,552 跳过 |
| 基准脚本与专项 | 两个新基准模块 Ruff 及格式通过。下列四个文件 281 项通过，截断相关九文件 467 项通过，重叠项不累加 |

```powershell
uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_native_text.py cader-mcp/tests/test_eagle_panel_text.py cader-mcp/tests/test_native_truncation.py cader-mcp/tests/test_native_truncation_owner.py
```

**真实 CAD。** 两份全新隔离 DXF 使用 `pnpm live-smoke --engineering <已登记的独立样件> --authorize-write --save-dwg` 各执行一次。A、B 的输入及语义在派发前同时固定。A 的二进制读回通过物理链、原件及两级回执复核，冻结其观测后才派发 B。两次均为 0 编辑、原件不变。每件 95 个顶层对象，计入块内对象与隐藏属性后每件 137 个。首轮 A 离线探针因字高浮点值精确比较失败，后续全部使用已有回执，未重派。两份位移按 10 与 11 的原生差值及直角换轴比较。102 键全部通过内部 10⁻¹² mm 比较，公版成对比较上限 10⁻⁹ mm。

**离线交叉核对。** 75 种右对齐、25 种双向居中、2 种基线居中。分别注入 0.01、0.000001 和 −0.000001 mm 的双侧共同偏移。重算摘要后九组仍通过互校，固定字库对照拒绝了全部 18 个单件。48 对旧回执另测 1,568 项有水平位移的文字，成功识别 30 号换成另一已知步幅的反例。

**前缀与整图。** 28 份历史截断为三个旧版本的重复失败。26 个误定位反例均拒绝。另核 20,160 个控制组排列、256 个关联填充条件、5,040 个链顺序及 1,536 个属主分配。整图内存预演覆盖 16 个端点子集、32 项范围内变异、1 项范围外显示格式变异及 6 次解析前属主替换。未进行真实主图写入、打印、物理通断验证、真实模型或完整应用测试。

## P3.106 六端树整图原生往返

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · Milestone 3 进行中 · [当日日志](2026-12-30.md#p3106-六端树整图原生往返) · [输入及约束](../../benchmark/README.md#p3106-六端树整图原生往返) · [排障](bugs.md#p3106-原生差异与跨布局漏报)

| 执行项 | 结果 |
|---|---|
| `pnpm typecheck`、`pnpm test`、`pnpm smoke` | 通过，2,565 项通过，DSH 组件夹具通过 |
| `pnpm build`，`node apps/cli/dist/index.js` 分别加 `--help`、`help`、`exec --help` | 构建通过，三个帮助入口均包含全布局调查说明 |
| `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp cader-mcp smoke` | 通过，673 个文件已格式化，离线协议通过 |
| `uv run --project cader-mcp pytest -q -rs -p no:cacheprovider cader-mcp/tests` | 11,520 通过，Windows 文件与目录符号链接各跳过 1 项 |
| 独立临时环境 `uv sync --project cader-mcp --locked`、`uv run --project cader-mcp --locked pytest -q -p no:cacheprovider cader-mcp/tests` | 确认不含 corpus，5,011 通过、1,757 跳过 |
| 基准与专项 | 三个新增基准模块 Ruff 和格式通过，下列五文件 282 项通过，原生读取扩展专项 290 项通过，有重叠 |

```powershell
uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_sheet_pair.py cader-mcp/tests/test_eagle_sheet_support.py cader-mcp/tests/test_eagle_sheet_text.py cader-mcp/tests/test_native_layout_survey.py cader-mcp/tests/test_native_dwg.py
```

**实机。** 调查代码更新前，使用 `pnpm live-smoke --engineering <首次序列化的隔离投影> --authorize-write --save-dwg` 各一次。首次派发前离线检查因类顺序差异停止，复核后才执行。两件均原件不变、零编辑、保存并复开。两级回执和 176 条原始属性链分别复查。每件 325 根导线、176 个实例、368 个引脚、1,223 个轮廓及 85 个接点标记。离线重复验证用既有回执，未重派。

**文字与支持记录。** 每件 416 个左对齐文字，228 个冗余次点省略。132 次非左对齐位移相对 A、B 的最大差分别为 4.27 × 10⁻¹⁴、5.69 × 10⁻¹⁴ mm 以内。30 项重复文字变异和 7 项其他文字变异均拒绝。支持记录另查四对原始流，拒绝 160 项范围内变异和 8 个错误摘要。成对整图复核拒绝 17 项反例，包括调换原生来源后重新计算摘要、调整单个浮点位及替换属性属主。

**跨布局。** 调查更新后重读 274 份已登记调查及导出流，包括历史重复和本期两份，166 种不同字节内容。历史 272 份逐项核对原有顺序摘要。六档版本各含文本和二进制合成流。五类原先误收在 60 次试验中全部拒绝。另保留同型互换、坐标变更及原始属主被规范化后可通过的反例。

**离线预检。** 两份原生读回逐行对比，内存正向和逆向操作均与各自独立对照一致。按相同阶段重存的临时序列化也通过，拒绝 8 组错误计划及 6 组错误绑定。未测试真实编辑、撤销、实际打印、模型调用或完整应用。

## P3.107 六端树四端受控修复与撤销

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · Milestone 3 进行中 · [当日日志](2026-12-30.md#p3107-六端树四端受控修复与撤销) · [输入及约束](../../benchmark/README.md#p3107-六端树四端受控修复与撤销) · [排障](bugs.md#p3107-错配撤销与截断块探查)

| 执行项 | 结果 |
|---|---|
| `pnpm typecheck`、`pnpm test`、`pnpm smoke` | 通过，2,565 项通过，DSH 组件夹具通过 |
| `pnpm build`，`node apps/cli/dist/index.js` 分别加 `--help`、`help`、`exec --help` | 构建通过，三个帮助入口字节一致，含附加块探查条件 |
| `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp cader-mcp smoke` | 通过，677 个文件已格式化，离线协议通过 |
| `uv run --project cader-mcp pytest -q -rs -p no:cacheprovider cader-mcp/tests` | 11,752 通过，Windows 文件与目录符号链接各跳过 1 项 |
| 临时基础环境 `uv sync --project cader-mcp --locked`、`uv run --project cader-mcp --locked pytest -q -p no:cacheprovider cader-mcp/tests` | 确认不含 corpus，5,044 通过、1,956 跳过 |
| 基准与专项 | 三个新增基准模块 Ruff 和格式通过。下列六个文件 272 项通过，原生截断相关 13 个文件 624 项通过，有重叠 |

```powershell
uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_sheet_cycle.py cader-mcp/tests/test_eagle_sheet_revision.py cader-mcp/tests/test_eagle_sheet_reexport.py cader-mcp/tests/test_native_truncation_blocks.py cader-mcp/tests/test_native_block_graph.py cader-mcp/tests/test_native_failure_summary.py
```

**真实 CAD。** 在更新截断诊断之前，使用 `pnpm live-smoke --engineering <全新隔离副本.dwg> --authorize-write --edits <专属计划.json>` 共两次。首件从前期受损 DWG 取独立副本，4 个端点各改一次。两级读回与独立原版、正逆计划和实际命令均通过后，再复制已确认修复版，使用该次原生保存的回滚文件。两次均另存、复开、原输入不变、无重派。两阶段各有 2,541 个图形对象、724 项文字类对象，原生调查直接成员各 934 项。实际匹配端对依次为 1,936、1,936、1,948、1,948、1,936、1,948，顺序为受损、修改前、修复、撤销前、撤销、原版。

**反例和重导出。** 四处错误旧值、四处目标偏移一个浮点步和 48 处单命令字段变异均拒绝。原始导出比较另拒绝 24 项反例。联合核验拒绝 40 项反例，涉及版本复用、错误调查顺序、计划与命令、阶段对调及错误暂存对照。历史 216 对与本期 5 对实流复核通过。跨次比较不要求整个 DXF 字节相同，每份仍单独绑定自己的摘要。278 次调查包括历史重复，170 种导出内容，556 个布局及 87,254 个直接核心成员，前期 274 次的顺序摘要与计数均保持。

**截断验证。** 28 份历史流来自三个旧版本。核对 1,369 条块记录，672 个已完整读到的 INSERT 均有显式名称与对应声明。23,180 条反向引用中有 22,218 条与调查相交，类型冲突 0。中断项未在反向条目中出现。合成前缀与模拟派发另验调查、截断件或诊断回执变化时拒绝附加探查。此次没有重新打开异常 DWG，没有调用真实模型、完整应用或实机打印。

## P3.108 六端树四态整页校样

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · Milestone 3 进行中 · [当日日志](2026-12-30.md#p3108-六端树四态整页校样) · [输入及约束](../../benchmark/README.md#p3108-六端树四态整页校样) · [排障](bugs.md#p3108-纸面误判与审计错配)

| 执行项 | 结果 |
|---|---|
| `pnpm typecheck`、`pnpm test`、`pnpm smoke` | 通过，2,565 项通过，DSH 组件夹具通过 |
| `pnpm build`，`node apps/cli/dist/index.js` 分别加 `--help`、`help`、`exec --help` | 通过，三处字节一致，含完整审计回显条件 |
| `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp cader-mcp smoke` | 通过，682 个文件已格式化，离线协议通过 |
| `uv run --project cader-mcp pytest -q -rs -p no:cacheprovider cader-mcp/tests` | 11,964 通过，Windows 文件及目录符号链接各跳过 1 项 |
| 临时基础环境 `uv sync --project cader-mcp --locked`、`uv run --project cader-mcp --locked pytest -q -p no:cacheprovider cader-mcp/tests` | 无 corpus，5,086 通过、2,126 跳过 |
| 基准与专项 | 四个新增基准模块 Ruff 及格式通过。下列五个文件 212 项通过。原生相关九个文件 463 项通过，有重叠 |

```powershell
uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_sheet_ink.py cader-mcp/tests/test_eagle_sheet_labels.py cader-mcp/tests/test_eagle_sheet_marks.py cader-mcp/tests/test_eagle_sheet_wires.py cader-mcp/tests/test_native_audit_binding.py
```

**真实 CAD。** 在更新审计解析之前，针对已登记的受损、独立原版、修复和撤销四种 DWG，各自复制为全新隔离输入，分别执行一次 `pnpm live-smoke --engineering <隔离件> --authorize-write --proof-window "<登记窗口>" --proof-monochrome`。四次均为零编辑，已独立核对回执、调查、整图、完整窗口和来源。未派发新的异常件探查，未调用付费模型或完整 DSH 应用。

| 灰度栅格 | PDFium 差异像素 | Poppler 差异像素 | PDFium 每臂独占内点 |
|---|---:|---:|---|
| 72 dpi 整页 | 6 | 4 | 未计算 |
| 144 dpi 整页 | 18 | 11 | 未计算 |
| 1,152 dpi 局部 | 532 | 468 | 0、10、76、80 |
| 2,304 dpi 局部 | 1,950 | 1,844 | 42、63、365、376 |

- 两个渲染器分别核对四态，受损与撤销、独立原版与修复均逐像素相同。跨组无减墨、无区域外变化。不同渲染器的抗锯齿结果不能直接互比。
- 单页最大导线端点误差 0.08059 pt 以内。另用独立几何与 PDF 路径复算，1,141 个控制段误差低于 0.07585 pt，10,673 个字形线段低于 0.09905 pt。逐页各换一段文字、一段组件线或对调两个注释框均被拒绝。30 项重复位移漏改及另选的 30 例单格移位全部拒绝。
- 导线分层负例有 6,969 次拒绝断言，含 45 次公开接口调用。标记、栅格和来源另有 243 次检查，含 175 项逐个控制点扰动、12 次互换 PDF 和 8 次跨状态更新摘要。刻意交换四张同外观对照并重算摘要，图形比较仍成立，宿主对照预登记回执后四份全部拒绝。
- 旧审计解析复现 18 个合成误接收和 1,012 次回显变异。新解析均拒绝，46 份实际回显结果保持。24 份带审计的截断只有末项自身标识匹配，另 4 份缺回执。结果仅供复核。
- 早期导线合成期望误估为小于 0.09 pt，现精确复算为约 0.09561 pt，公版 0.12 pt 门槛未变。私有探索时的坐标变换、缩进、竖直半径除零及故障脚本同名变量问题均已修正，原日志保留。初次预检时专项格式日志尚未生成，随后补齐并重新核查。

八份文档相对链接检查无失配。首次执行 `node docs/development/atlas/build.mjs --verify` 提示本阶段缺少证据目录，已补入本机索引并重新核对。

## P3.109 六端树回执接入只读 Agent

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · Milestone 3 进行中 · [当日日志](2026-12-30.md#p3109-六端树回执接入只读-agent) · [输入及约束](../../benchmark/README.md#p3109-六端树回执接入只读-agent) · [排障](bugs.md#p3109-阶段串用与错误计划)

| 执行项 | 结果 |
|---|---|
| `pnpm typecheck`、`pnpm test`、`pnpm smoke`、`pnpm build` | 通过，2,572 项通过，DSH 组件夹具通过 |
| `node --test --test-concurrency=3 dist/tests/unit/sheet-review.test.js dist/tests/unit/power-review.test.js dist/tests/unit/repair-review.test.js` | 63 项通过，含新增 7 项 |
| 三个原有帮助入口及 `node benchmark/eagle_sheet_agent.mjs --help`、Python 只读复核模块的 `--help` | 均通过。首次检查新帮助时 PowerShell 参数位置错误，已显式指定路径和搜索词复查 |
| `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp cader-mcp smoke` | 通过，685 个文件已格式化，离线协议通过 |
| `uv run --project cader-mcp pytest -q -rs -p no:cacheprovider cader-mcp/tests` | 12,142 通过，Windows 文件及目录符号链接各跳过 1 项 |
| 临时基础环境 `uv sync --project cader-mcp --locked`、`uv run --project cader-mcp --locked pytest -q -p no:cacheprovider cader-mcp/tests` | 无 corpus，5,200 通过、2,190 跳过 |
| 专项 | 五个基准模块的 Ruff 及格式通过。下列四个文件 238 项通过 |

```powershell
uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_ground_probe.py cader-mcp/tests/test_eagle_sheet_prints.py cader-mcp/tests/test_eagle_sheet_review.py cader-mcp/tests/test_eagle_sheet_cycle.py
```

**原始回执与确定性 Agent。** 运行 `node benchmark/eagle_sheet_agent.mjs p3109-20261230 <登记索引摘要> <修复件摘要>`。一次模型流、一次只读工具调用，退出码 0。204 份材料和上期完整比较结果一致。错索引、错修复件均在调用前拒绝，退出码 1。两个摘要相同、错误活动或缺参数均返回 2。另用完整本地资料及同一 DSH 组件，只在退出后改变宿主第三次快照的证据摘要，返回 `unverified`，未泄露临时计划或计数。没有调用付费模型、完整应用或新 CAD 作业。

- 逐一改变索引及 204 个文件中的一位，另换 10 个运行归属，均在快照层拒绝。再绕过文件摘要层向内存对象注入 101 个角色、回执、打印、逆操作等冲突，全部拒绝。此处没有改动原始文件。
- 打印联合检查另拒绝 34 个变体。每份 PDF 实有三处相同日期字节，首个强负控按两处统计而中止。改按实测后，若同时改四页 12 处日期和相应回执摘要，图形核对不能区分，原始独立登记拒绝 4/4。
- 共享地网按受损图单独输入隔离进程，21 次输入的两轮结果一致。初期禁止文件读取也阻止标准库编解码器首次加载，改在隔离前初始化后保留禁读。另做 1,026 次逐针位移除，定位不变。仅用 325 条导线的私有消融共 32 次，覆盖三处损伤的八种组合及四个变换。原始相交候选为 2 至 4 处，排除延伸遇到第三条线后位置和四端均符合事后对照。公版仍只接受唯一候选，未扩展到多点修复。
- 原始排障保留。首次比较误把打印清单与命令行窗口数字当作同一 JSON 类型，随后又使用了上阶段候选登记的字段名。已按本期原始锁与实际派发逐项复核。未将暂存 DXF 的逆操作当作 DWG 的撤销回执。

## P3.110 原生四臂定位与共享地网独立复核

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · Milestone 3 进行中 · [当日日志](2026-12-30.md#p3110-原生四臂定位与共享地网独立复核) · [输入及约束](../../benchmark/README.md#p3110-原生四臂定位与共享地网独立复核) · [排障](bugs.md#p3110-假四臂与同数异对)

| 执行项 | 结果 |
|---|---|
| `pnpm typecheck`、`pnpm test`、`pnpm smoke`、`pnpm build` | 通过，2,572 项通过，DSH 组件夹具通过 |
| Cader 三个帮助入口、上轮 Node 和 Python 只读复核帮助 | 均通过，未改变 CLI |
| `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp cader-mcp smoke` | 通过，690 个文件已格式化，离线协议通过 |
| `uv run --project cader-mcp pytest -q -rs -p no:cacheprovider cader-mcp/tests` | 12,400 通过，Windows 文件及目录符号链接各跳过 1 项 |
| 单独临时环境 `uv sync --project cader-mcp --locked`、`uv run --project cader-mcp --locked pytest -q -p no:cacheprovider cader-mcp/tests` | 无 corpus，5,413 通过、2,235 跳过 |
| 专项 | 五份新基准脚本通过 Ruff 和格式检查。以下五个文件共 258 项通过 |

```powershell
uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_ground_board.py cader-mcp/tests/test_eagle_ground_scope.py cader-mcp/tests/test_eagle_ground_trial.py cader-mcp/tests/test_eagle_native_arms.py cader-mcp/tests/test_eagle_native_contacts.py
```

- **逐位对照。** 118 份重读共 12,994 段 WIRE、84,204 个设备线端、2,870 个 NET 圆心。另用模型空间遍历和递归展开核对顺序、方向、重数及浮点表示。先导 37 份中，若直接换轴取反，38,046 个设备端有 1,447 处末位不同，最大差约 2.84e-14。改按原变换矩阵展开后全部一致。重复设备端和标记分别保留 25,322 和 30 个。
- **定位。** 本地以 `qa/gather.py public check` 验证匿名数值投影，锁定后由独立前后差分评分。18 个单中心四臂例的受损、撤销共 36 份，加六端树 5 份为 41 个阳性读数。其他 41 个相应对照及 24 份分离四端、12 份双三叉共 77 份。逐个阳性读数作 30 项扰动。41 次重复标记保留端点但撤回唯一身份，其余 1,189 次均未给出单一候选。初次统计将 16 次只剩 3 条线而按输入下限拒绝的结果列为解析失败，复核后单列，保留两份记录。
- **联合验证。** `qa/joint.py check` 复核两份实际原理图损伤和同版配板。32 个掩码均生成真实 XML 并重读，各仅全四端时故障及缺对归零。六类逻辑端对各取一对即可区分 12 种集合，少一类则对应的两臂组合与空集混淆。该下限只针对本试题的逻辑集合。用既有原版的设备端与标记，先比对全部 325 段，再与三种损伤投影在内存组合，各变换 20 次，60 次端侧和目标相符。前两种没有新实机读数。
- **变异。** 两例逐个改变 66 个目标焊盘尺寸及其信号成员，分别拒绝。经移除过孔和中间焊盘交叉复查第二处的 52 条相关边。上一轮共享地网合成件有 37 个失败来自小数字符串缺少前导零，修正后 66 项通过，补充后 72 项通过。本轮再联测原入口与新范围共 140 项通过。保留失败及跳过记录。

## P3.111 共享地网分项复核与原生对照

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · Milestone 3 进行中 · [当日日志](2026-12-30.md#p3111-共享地网分项复核与原生对照) · [复现](../../benchmark/README.md#p3111-共享地网分项复核与原生对照) · [排障](bugs.md#p3111-同源读回串用与受保护交叉)

| 执行项 | 结果 |
|---|---|
| `pnpm typecheck`、`pnpm test`、`pnpm smoke`、`pnpm build` | 通过，2,576 项通过，DSH 组件夹具通过 |
| `node --test --test-concurrency=3 dist/tests/unit/sheet-review.test.js dist/tests/unit/power-review.test.js dist/tests/unit/repair-review.test.js` | 67 通过 |
| 既有三个 CLI 帮助入口、原生备用对照、Node 和 Python 复核帮助 | 通过，双语手册同步 |
| `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp cader-mcp smoke` | 通过，691 个文件已格式化，离线协议通过 |
| `uv run --project cader-mcp pytest -q -rs -p no:cacheprovider cader-mcp/tests` | 12,513 通过，Windows 文件及目录符号链接各跳过 1 项 |
| 单独临时环境 `uv sync --project cader-mcp --locked`、`uv run --project cader-mcp --locked pytest -q -p no:cacheprovider cader-mcp/tests` | 无 corpus，5,436 通过、2,325 跳过 |
| 专项 | 四份基准脚本通过 Ruff 和格式检查。下列三个文件 185 项通过 |

```powershell
uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_ground_projection.py cader-mcp/tests/test_eagle_sheet_review.py cader-mcp/tests/test_native_alternate_read.py
```

- **复核入口。** 使用独立登记的两个摘要运行 `node benchmark/eagle_sheet_agent.mjs p3109-20261230 <索引摘要> <修复件摘要> --ground`。确定性模型流 1 次，只读派发 1 次，三次快照一致。旧命令保持原输出。两个摘要分别改错在派发前退出 1，四种非法用法退出 2。实际运行结束后仅撤走第三次快照的范围，收到 `unverified` 且无计划。仅组件实测，未访问模型服务。
- **实际资料。** 宿主按六个角色重算原始登记，720 种排列只通过原顺序。另测只换字节或摘要各 15 次，外层逐份改动索引或文件一个比特共 205 次，均拒绝。设备及几何层逐次改动 3,900 个导线端、13,596 个设备线端、510 个圆心，另 12 次用合成件冒充实机，均拒绝。
- **备用对照。** `python -B benchmark/native_alternate_read.py <原运行短名> <对照短名>` 通过 54 对已登记读回，另核 54 份同档导出。旧原生及 ASCII 对照的返回逐字段不变。新增拒绝的误判反例保留。没有直接读取异常目标，也未宣称导出独立。
- **预登记。** 既有四批 28、23、11、14 对，来自 38 个仓库、12 个账号，73 种平移去重布局。取每仓首份且布局首次出现者为主组，保留 38 对，30 份过无故障基线，7 份含 15 个天然四臂点，预筛供电 2 个。全体 76 份配板中，52 通过、11 有差异、13 未能核实。首轮与复验各 139 次独立请求。全体 29 次单点损伤均按原规则在四向分别缩短 0.301、0.337、0.373、0.409。解题进程只读单份受损图，先封存结果后读板。全部 29 次第三线反例和 5 次供电名冲突均拒绝。首轮封存与复放结果一致。
- **早期失败。** 预登记后的私有启动脚本缺少模块搜索路径，在读图前退出，保留原锁，补登记启动器。宿主初测 46 通过、3 失败，合成目录漏了二元路径，补齐后 6 个分支用例通过。备用对照初测 58 通过、1 失败，修正错误类型后扩至 73 通过。独立基础环境初次 5,436 通过、2,263 跳过、62 项因未装 ezdxf 在导入时出错。投影专项依赖原生导出类，改按原生回读测试惯例声明可选依赖并明确列入 corpus CI。基础环境复查跳过该组，含依赖时 62 项全部执行。所有早期记录保留。

## P3.112 远端异网交叉与双标记复核

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · Milestone 3 进行中 · [当日日志](2026-12-30.md#p3112-远端异网交叉与双标记复核) · [复现](../../benchmark/README.md#p3112-远端异网交叉与双标记复核) · [排障](bugs.md#p3112-远端单脚支路与直接属主)

| 执行项 | 结果 |
|---|---|
| `pnpm typecheck`、`pnpm test`、`pnpm smoke`、`pnpm build` | 2,576 项通过，DSH 组件夹具通过，三种 CLI 帮助及 Node 和 Python 复核帮助通过 |
| `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp cader-mcp smoke` | 通过，697 份文件格式通过，离线协议通过 |
| `uv run --project cader-mcp pytest -q -rs -p no:cacheprovider cader-mcp/tests` | 12,767 通过，Windows 文件和目录符号链接各跳过 1 项 |
| 独立临时环境 `uv sync --project cader-mcp --locked`、`uv run --project cader-mcp --locked pytest -q -p no:cacheprovider cader-mcp/tests` | 无 corpus，5,632 通过、2,383 跳过 |
| 专项 | 4 份基准脚本通过 Ruff 和格式检查，以下 5 个文件 254 项通过 |

```powershell
uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_remote_board.py cader-mcp/tests/test_eagle_remote_crossings.py cader-mcp/tests/test_eagle_remote_supply.py cader-mcp/tests/test_eagle_remote_trial.py cader-mcp/tests/test_native_layer_direct.py
```

- 隔离进程每次只接收一份 XML，禁用目录、文件再读、外部进程和旧注入函数。两轮先封存后评分，输入、预测、评分及汇总四份记录均逐字节复现。76 份原输入、29 份第三线与 5 份错供电名均未提出修复。29 个损伤中几何位置唯一 25 个，只有 1 个通过全套复核。
- 实际重读四端的 16 个子集，缺口数量只有 5 种，缺失端对集合有 12 种，仅四端齐全通过。将四条导线各自反写或保持，配合四档缺口，共 64 个同源变体。原宽、0.75 倍、1.125 倍的 48 个均逐字节还原对应原件，半宽的 16 个因线宽包络冲突拒绝。三个登记摘要分别改错均拒绝。
- 交点、标记、锚点、标签及弧线变体 157/157 拒绝。板端逐一互换 26 个终端、修改 28 个焊盘尺寸、删除 48 条边均拒绝。独立有理数路径复算一致。额外内层反证覆盖 273 种跨网换键、84 种保总数换层及 112 种过孔移位。
- 原生关联测试 514 项通过。历史 162 份层级及覆盖通过，54 对同源比较通过，162 份成员核验因缺 ATTDEF 拒绝。旧 8 份完整和 4 份截断材料的成员报告逐字段不变。旧合成见证 7 组及 376 个变体重放一致。
- 原始记录在 `.cader/runs/p3112-20261230/`。未启动 CAD、付费模型或完整 DSH 应用。

## P3.113 多焊盘逻辑针与分层复核

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · Milestone 3 进行中 · [当日日志](2026-12-30.md#p3113-多焊盘逻辑针与分层复核) · [复现](../../benchmark/README.md#p3113-多焊盘逻辑针与分层复核) · [排障](bugs.md#p3113-多焊盘端对虚增与属性声明缺席)

| 执行项 | 结果 |
|---|---|
| `pnpm typecheck`、`pnpm test`、`pnpm smoke`、`pnpm build` | 2,593 项通过，DSH 组件夹具通过，构建通过 |
| `node --test --test-concurrency=3 dist/tests/unit/contact-study.test.js dist/tests/unit/sheet-review.test.js dist/tests/unit/power-review.test.js dist/tests/unit/repair-review.test.js` | 84 项通过 |
| 三种 CLI 帮助、两套 Agent 和 Python 复核帮助 | 通过，已同步双语手册 |
| `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp cader-mcp smoke` | 通过，701 份格式通过，离线协议通过 |
| `uv run --project cader-mcp pytest -q -rs -p no:cacheprovider cader-mcp/tests` | 12,959 通过，Windows 文件和目录符号链接各跳过 1 项 |
| 独立临时环境 `uv sync --project cader-mcp --locked`、`uv run --project cader-mcp --locked pytest -q -p no:cacheprovider cader-mcp/tests` | 无 corpus，5,777 通过、2,430 跳过 |
| 专项 | 4 份基准脚本 Ruff 及格式通过，以下 4 个文件 192 项通过。新旧分支复核文件联合测试 103 项通过 |

```powershell
uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_contact_study.py cader-mcp/tests/test_eagle_multi_contact.py cader-mcp/tests/test_eagle_multi_lands.py cader-mcp/tests/test_native_instance_attributes.py
```

**隔离重放。** 冻结 31 项程序、登记及观察，再以旧试题进行两轮各 139 次独立进程重放。每次仅给一份输入，不给配板、原件、题号、答案位置或损伤器。76 份原图、29 份第三线和 5 份错名对照均未触发诊断。29 个损伤中仅第 35 对第一处符合，结果与独立受损图复核一致。原图、试题、评分和汇总四份记录两轮逐字节复现。此入口没有修复输出。另有受损图 81 个变体均拒绝。配板 173 个单项变体均拒绝，保留交换后几何相同的反例。

**端对可辨性。** 分开重建受损图 16 态的缺失键对和完好版配板的逐层路径，在内存按真实键交集复核。全体 276 对中有 66 对随状态变化。只取 71 对显式路径时有 17 对随状态变化，漏供电臂仍可观察到其中 14 对。另排除 10 条孔内线后，58 对路径中仍有 16 对随状态变化，漏供电臂影响其中 13 对。三个集合最多都能区分 12 类。全不接和任一单臂接入的五种状态，端对关系完全相同，需另查几何。

在预设四端子集内，只辨别完整态至少需两个端对。仅限排除孔内线后仍有路径的键，可选组合共 13 种。要区分上述 12 类至少需 6 对，可选组合 80 种。以上均为原理图状态的区分能力，不能作为只测两对即可验收的依据。

**只读任务。** 对六份材料重排 720 次，仅原顺序通过。首中尾各改一位共 18 次、五种错原件和两次错板均拒绝。两次实际运行返回相同结果，各一次本地确定性流和一次 DSH 派发。互换或逐个改错两项摘要均在派发前退出 1，四类错误参数退出 2。另在运行时清理后变更范围、撤权，以及在工具返回前伪造满分或授权，四项均得到 `unverified`，无计划。

**原生。** 54 次原始保存重读、54 次打印前读取和 27 次编辑前读取共 135 对，跨组按字节去重后 77 份。串换同案两个原件并随之改写保存回执及摘要的 54 个对照均拒绝。另 135 次编辑衍生单列。全部 270 次按字节去重为 162 份、8,239 条实例。按顶层读取次数计也为 162 次，但对应 8,136 条实例和 130 份不同导出。两个分母不可混用。

私有复验材料在 `.cader/runs/p3113-20261230/`。未启动 CAD、付费模型或完整 DSH 应用。

## P3.114 四臂端对的可辨性与路径依赖

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · Milestone 3 进行中 · [实施](2026-12-30.md#p3114-四臂端对的可辨性与路径依赖) · [方法](../../benchmark/README.md#p3114-四臂端对的可辨性与路径依赖) · [排障](bugs.md#p3114-共用边导致冗余失效)

| 执行项 | 结果 |
|---|---|
| `pnpm typecheck`、`pnpm test`、`pnpm smoke`、`pnpm build` | 通过，2,593 项通过，确定性 DSH 组件夹具通过，CLI 与离线复核帮助正常 |
| `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp cader-mcp smoke` | 通过，702 份格式通过，离线协议通过 |
| `uv run --project cader-mcp pytest -q -rs -p no:cacheprovider cader-mcp/tests` | 13,001 通过，Windows 两项符号链接测试跳过 |
| 独立临时环境 `uv sync --project cader-mcp --locked`、`uv run --project cader-mcp --locked pytest -q -p no:cacheprovider cader-mcp/tests` | 无 corpus，5,819 通过、2,430 跳过 |
| `uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_contact_capacity.py` | 42 项通过，基准模块另过 Ruff 和格式检查 |

- **独立穷举。** 另一个实现逐次删去查询或某条边关联的全部查询。对 120 组历史端对子集和 360 组合成状态逐一比较可辨类数和四种最小值，结果一致。用 18 个有效查询验证上限，19 个拒绝。
- **实样对照。** 将已登记第 35 对的 16 个受损状态与同版配板显式路径按键配对。另由原件差异重建 16 态，分别穷举从 17 个和 16 个有效查询中选取 1 到 5 项的所有组合。逐个对照 15 个非完整态及 56 条或 46 条边的缺失，最少项数和组合数均一致。第 73 对以原件、受损和配板登记核实，零显式目标路径时三种判别完整态的方法都返回不可判。
- **回执审计。** 成功和失败清单共 1,191 份。80 次失败中 12 次无 CAD 派发、53 次未派发 DWG 写入、15 次已落盘。核对 139 次保存、242 次直接编辑的实际结果、复开副本、调查与读回。已有失败不改判。没有重放、真实模型调用或新实机作业。

私有记录在 `.cader/runs/p3114-20261230/` 和 `.cader/runs/p3113-20261230/native/`。

## P3.115 跨工程四臂候选与独立评分

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · Milestone 3 进行中 · [实施](2026-12-30.md#p3115-跨工程四臂候选与独立评分) · [问题](bugs.md#p3115-仅有本地供电与板端附加铜箔) · [基准接口](../../benchmark/README.md#p3115-跨工程四臂候选与独立评分)

Windows，Node 24.9.0、pnpm 11.28.5、Python 3.11，使用本机已锁定的离线依赖。三份新增测试一并登记到双平台 CI 语料组。未变更 CLI、模型或 CAD 权限。

| 本地命令 | 结果 |
|---|---|
| `pnpm typecheck`、`pnpm test`、`pnpm smoke`、`pnpm build` | 通过，2,593 项通过，确定性 DSH 组件夹具通过 |
| `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp cader-mcp smoke` | 通过，705 份格式通过，协议发现、往返、错误传播均通过 |
| `uv run --project cader-mcp pytest -q -rs -p no:cacheprovider cader-mcp/tests` | 13,160 通过，Windows 的文件和目录符号链接检查各跳过 1 项 |
| 独立临时环境 `uv sync --project cader-mcp --locked`、`uv run --project cader-mcp --locked pytest -q -p no:cacheprovider cader-mcp/tests` | 无 corpus，5,926 通过、2,482 跳过 |
| `uv run --project cader-mcp --locked --group corpus pytest -q -p no:cacheprovider cader-mcp/tests/test_eagle_branch_trial.py cader-mcp/tests/test_eagle_branch_candidate.py cader-mcp/tests/test_native_prefix_controls.py` | 159 项通过。六份新文件单独通过 Ruff 和格式检查 |

**四臂。** 已揭盲材料隔离 139 次，另换缺口、增加竞争交点或去中心标记各 29 次。基线 12/29 精确，其中去重主组 7/15。新数据登记与读取分离，按同一顺序对六份原件、七处缩短和七处阻挡分别运行独立进程。沿四个方向依次缩短 0.301、0.337、0.373、0.409。结果封存和重算一致后读取配板，重新生成题目评分两次，结果逐字节一致。6/7 精确，1/7 拒绝，原件和阻挡误提议均为 0，技术异常 0。全量配板匹配为 3/6，一份差异、两份不支持。与精确恢复同时成立的有 0/7。

**原生对照。** 28 份失败前缀中 22 份具备双轮记录，分三个修订各 11、10、1 份。每份 15 个可见完整引用涉及四个目标，有 79 组异目标对照可选。6 份历史匿名类别记录的 78 个其余引用均能按类核对。没有独立直接回传。1,333 条存档的版本均可读，1,323 条指纹有效，未发现同版。未发起 CAD、真实模型或完整 DSH app profile。

首测、回放、登记和日志保留在 `.cader/runs/p3115-20261230/` 的 `qa`、`branches`、`holdout` 与 `native`。供电规则的后续试验单列，不能替换首测。

## P3.116 本地供电四臂与显式板端路径

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · Milestone 3 进行中 · [实施](2026-12-30.md#p3116-本地供电四臂与显式板端路径) · [问题](bugs.md#p3116-同网名称不能补足路径证据) · [离线复验](../../benchmark/README.md#p3116-本地供电四臂与显式板端路径)

Windows，Node 24.9.0、pnpm 11.28.5、Python 3.11，已锁定离线依赖。新增两份合成测试，CI 的两个平台均登记了带语料依赖的复验。

| 实际命令 | 本机结果 |
|---|---|
| `pnpm typecheck`、`pnpm test`、`pnpm smoke`、`pnpm build` | 通过，2,593 项通过，确定性 DSH 组件夹具通过 |
| `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp cader-mcp smoke` | 通过，707 份格式通过，协议发现、往返、错误传播通过 |
| `uv run --project cader-mcp pytest -q -rs -p no:cacheprovider cader-mcp/tests` | 13,225 通过，Windows 的文件和目录符号链接各跳过 1 项 |
| 独立环境 `uv sync --project cader-mcp --locked`、`uv run --project cader-mcp --locked pytest -q -p no:cacheprovider cader-mcp/tests` | 5,991 通过、2,482 跳过 |
| `uv run --project cader-mcp --locked --group corpus pytest -q -p no:cacheprovider cader-mcp/tests/test_eagle_branch_trial.py cader-mcp/tests/test_eagle_branch_candidate.py cader-mcp/tests/test_native_prefix_controls.py cader-mcp/tests/test_eagle_local_supply.py cader-mcp/tests/test_eagle_branch_routes.py` | 224 项通过 |

- **合成。** 本地供电 44 项、显式路径 21 项。覆盖端点朝向、次级分支、供电重复或错误、缺臂、标签、错层、跨层、缺过孔、换摘要、异网接触、重复焊盘与环路。与上一阶段共 224 项定向测试通过。四份本次修改的 Python 文件单独通过 Ruff 检查与格式验证。
- **旧批。** 对六份资料按原试题顺序逐一生成输入，公版结果与私有原型的记录逐项一致。1/7 同时通过完整映射和显式路径检查。对 31 条显式边各做一次移除，单次影响 3 至 9 对。
- **新批。** 以 452 个旧文件摘要及另行锁定的 12 个摘要核对输入。18 份原件和 20 处单点损伤、20 份阻挡对照共 58 次观察。重算一致后才取同版配板，二次评分一致。保留主分母 18 对，完整配板比较匹配 6 对、差异 5 对、不支持 7 对。11 处响应同时命中原件和逆操作，9 处拒绝，38 份负控零误提议，技术错误 0。精确恢复且匹配配板的两处均未通过严格路径检查。
- **独立核算。** 第二份评分脚本未导入观察器与本次评分模块，复用相同的原理图基线解析。另行枚举和修改天然四臂，重建 58 份输入及评分，整份评分摘要相同。20 题来自 16 个不同试题网，显式原理图键 148 个，板端 150 个。
- **投影。** 第 12 对两题各用 176 根线、1,054 个设备线端与 56 个接点独立定位。四态内存核对每次 4 个端点变化，4,689 项不变。正逆共 64 个负控均拒绝。另用 `vertex_red.py` 在模型、布局、块三种位置逐一改动三角形与四边形的每个顶点坐标及厚度或隐藏边，234 个变体均未被现有复开通用检查识别。保留失败。
- **限制。** 预先锁定的私有元数据采集器保留两项 C408、两项 BLE001 提示，其余六个私有登记脚本通过检查。公开测试不依赖私有数据。没有调用真实模型或 CAD、运行完整 DSH 应用、修改权限或改变 CLI。

原始记录 `.cader/runs/p3116-20261230/qa/`，首轮预登记与观察记录 `.cader/runs/p3115-20261230/reserve/`。

## P3.117 原生复开面实体顶点核对

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · Milestone 3 进行中 · [实施](2026-12-30.md#p3117-原生复开面实体顶点核对) · [问题](bugs.md#p3117-面实体顶点与重复末点)

Windows，Node 24.9.0、pnpm 11.28.5、Python 3.11。已有 `test_native_dwg.py` 已在双平台语料组内。

| 实际命令 | 本机结果 |
|---|---|
| `pnpm typecheck`、`pnpm test`、`pnpm smoke`、`pnpm build` | 通过，2,593 项通过，确定性 DSH 组件夹具通过 |
| `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp`、`uv run --project cader-mcp cader-mcp smoke` | 通过，707 份格式通过，发现、往返及错误传播均符合预期 |
| `uv run --project cader-mcp pytest -q -rs -p no:cacheprovider cader-mcp/tests` | 13,262 通过，Windows 的文件和目录符号链接各跳过 1 项 |
| 默认临时环境 `uv sync --project cader-mcp --locked`、`uv run --project cader-mcp --locked pytest -q -p no:cacheprovider cader-mcp/tests` | 5,991 通过、2,482 跳过 |
| `uv run --project cader-mcp --locked --group corpus pytest -q -p no:cacheprovider cader-mcp/tests/test_native_dwg.py cader-mcp/tests/test_native_dwg_edit.py` | 122 项通过 |
| 项目解释器 `-I -B -m pytest -q --tb=short -p no:cacheprovider cader-mcp/tests/test_native_dwg.py -k face` | 改前 36 失败、1 通过，改后 37 通过。另有 52 项未选入本次筛选 |

**合成。** 三种实体、三种空间、两种面形，各做 12 次单一坐标漂移和一次专用字段变动。独立脚本同一批 234 次变异，修改前均被接纳，修改后均被拒绝。包含 3DFACE 的隐藏边与 SOLID、TRACE 的厚度。另测非有限数、未提供槽位、末点顺序及容差。模拟保存构造复开顶点变化，确认派发凭证和结果保留，未生成保存成功回执。实机命令替身不打开 CAD。

**历史导出核对。** 从绑定的 56 次首次保存复开中取 52 次有面记录的样本。共 14,912 个块内 SOLID、59,648 个顶点、178,944 个坐标分量。1,600 个实体的 3,248 个分量相差一个相邻浮点间隔，最大绝对差约 1.78e-15。若要求浮点逐位相等，14 次复开会被拒绝。另选两份含历史改线的工作记录，首读、已改和复开三份导出共核 38 个未改 TRACE 的 456 个坐标分量，逐值相同。两组均未取得 3DFACE 的真实正例。没有重新打开历史 DWG。

**新工程离线准入。** 第 12 对首题的受损版、参考版先确定初始视口，再分别封存首次序列化 DXF。独立重载两版核对 4,693 个实体和 3,535 个 SOLID。匿名定位所得四项与原理图预期相同，实际只在内存中应用与撤回。未派发新 CAD 作业或调用真实模型、完整 DSH 应用。原始记录在 `.cader/runs/p3117-20261230/`、`.cader/runs/p3116-20261230/history/` 和 `.cader/runs/p3116-20261230/projection/`。

## P3.118 新工程首题的隔离副本实机验证

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · Milestone 3 进行中 · [实施](2026-12-30.md#p3118-新工程首题的隔离副本实机验证) · [问题](bugs.md#p3118-任务来源与撤回记录错配)

在 Windows 使用 Node 24.9.0、pnpm 11.28.5 与项目 Python 3.11。本阶段只更新实验记录及索引。以下路径为工作副本占位符，每行独立执行一次。

| 实际命令 | 结果 |
|---|---|
| `pnpm live-smoke --engineering <受损.dxf> --authorize-write --save-dwg` | 复开通过，827 对，缺 6 对 |
| `pnpm live-smoke --engineering <参考.dxf> --authorize-write --save-dwg` | 复开通过，833 对，缺 0 对 |
| `pnpm live-smoke --engineering <受损副本.dwg> --authorize-write --edits <四端计划.json>` | 修复后复开通过，833 对，目标外 4,689 个不变 |
| `pnpm live-smoke --engineering <修复副本.dwg> --authorize-write --edits <原生逆操作副本.json>` | 撤回后复开通过，827 对，目标外 4,689 个不变 |
| `pnpm typecheck`、`pnpm test`、`pnpm smoke`、`pnpm build` | 通过，2,593 项通过，确定性 DSH 组件夹具通过 |
| `uv run --project cader-mcp cader-mcp smoke` | 发现、往返与错误传播通过 |
| `uv run --project cader-mcp --locked --group corpus pytest -q -p no:cacheprovider cader-mcp/tests/test_native_dwg.py cader-mcp/tests/test_native_dwg_edit.py` | 122 项通过 |

**交叉验证。** 私有记录位于 `.cader/runs/p3118-20261230/qa/`。以 `python -I -S -B` 运行 `gate.py` 与 `editctl.py` 登记和验证计划，`audit.py`、`edited.py` 校核每份保存作业，`postflight.py` 复查四份完整记录。开始时有 1,191 份工程目录，结束时 1,195 份，每次只增一份。依次核对 20、20、31、31 份文件及各自的 CLI 输出。确认受损 DWG 和修复 DWG 各自输出与下一次编辑输入逐字节相同，修复回执绑定的原生回滚文件与撤回输入逐字节相同。

四份复开几何两两比较。受损与撤回、参考与修复各自相同，其他四组只差同一组四端。非目标集合一致，均未发现额外端对。另对每份分别调换 CLI 结果、登记索引、来源摘要，再对两份编辑分别调换计划摘要。14 次均返回需对账，未给写权限或触发重试。未运行真实模型、完整 DSH 应用或打印。此处工程验收标志仍为否。

## P3.119 四态原生校样与细面保真

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · Milestone 3 进行中 · [实施](2026-12-30.md#p3119-四态原生校样与细面保真) · [问题](bugs.md#p3119-同窗裁剪与退化填充)

Windows，AutoCAD 2026，Node 24.9.0、pnpm 11.28.5、项目 Python 3.11。仅本地投影，原理图、板件及上一轮的四份 DWG 不修改。

| 实际命令 | 结果 |
|---|---|
| `pnpm live-smoke --engineering <本阶段独立副本.dwg> --authorize-write --proof-window <共同窗口> --proof-monochrome` | 分别执行四次，4/4 成功并独立重读，每次仅一页，没有保存或编辑指令 |
| `uv run --project cader-mcp cader-mcp smoke` | 发现、往返和错误传播通过 |
| `uv run --project cader-mcp --locked --group corpus pytest -q -p no:cacheprovider cader-mcp/tests/test_native_dwg.py cader-mcp/tests/test_engineering.py` | 141 项通过 |
| `pnpm typecheck`、`pnpm test`、`pnpm smoke`、`pnpm build` | 通过，2,593 项通过，确定性 DSH 组件夹具通过 |

**实机与独立验证。** 私有记录在 `.cader/runs/p3119-20261230/qa/`。工程目录从 1,195 增至 1,199。每次由 `proofgate.py` 核对上一阶段资料与窗口、工作副本来源、目录集合和登记状态，单次派发后由 `assess.py` 逐份核对 19 个文件、CLI 输出、工作目录、脚本、原生调查、实体指纹和打印日志，合计核清 76 个文件。四份校样分别用独立记录绑定对应阶段，没有按时间或文件大小推断来源。

**离线复核。** 用项目 Python 的 `-I -S -B` 启动宿主，向隔离的 `-I -B` 进程传递四份有界内存缓冲。旧版 `paper.py` 在固定裁剪框拒绝，保留结果。修订后的限定检查 `paper2.py` 逐页验证页面和路径、核对文字注释、匹配目标外导线、定位四端。整页 72/144 dpi 与局部 1,152/2,304 dpi 按各阶段同一坐标对齐，结果见[当日表格](2026-12-30.md#p3119-四态原生校样与细面保真)。纸面解析仅验证所列字段。实际设备配置文件、所有字体轮廓和像素的工程意义不在证明范围内。

**负控。** `negative2.py` 重验四份正例，另将同形的两个阶段对调，以及改动来源、角色、摘要、窗口数值类型、单色与只读标志，28 项均拒绝。再分别改动变换、裁剪、笔宽、端帽、填色或坐标等，40 项均拒绝，未改任何实体或 PDF。首版反例程序的计数错误和异常回溯限制另见问题记录。

**薄面。** 另在 `.cader/runs/p3119-20261230/fill-shapes/` 的 `units119.py` 按实际子路径计数。每页 1,093 个正面积矩形在打印网格上合计 31,733 平方格，正面积重叠为 0。2,442 条退化线全部落在这些面及其边界内，其中 565 条各只出现一次、637 组各出现两次、201 组各出现三次。1,877 条线记录仅凭印件不能逐一分辨。四页填色路径顺序、坐标及重数一致。用导线约束变换范围，逐轴独立拟合比例和偏移，按各轴排序后证明存在与全部原生面同时相容的舍入。若强制横纵等比且只进行一次最近整格舍入，按有理数比较，两轴允许的比例区间相隔约 114.28 ppm，无共同解。这只排除了所设的单步量化模型，不能据此认定打印设备形变，也不能反推每个面的身份。

## P3.120 双题四臂诊断接入只读 Agent

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · Milestone 3 进行中 · [实施](2026-12-30.md#p3120-双题四臂诊断接入只读-agent) · [问题](bugs.md#p3120-内部故障与预期几何拒绝) · [登记与复验说明](../../benchmark/README.md#p3120-双题四臂只读复核)

Windows，Node 24.9.0、pnpm 11.28.5、项目 Python 3.11。双题程序使用原理图、配板、观察三件，原始文件和实际摘要均保存在本地。

| 实际命令 | 结果 |
|---|---|
| `pnpm typecheck`、`pnpm test`、`pnpm smoke`、`pnpm build` | 通过，2,613 项通过，确定性 DSH 组件通过。新增第三次快照期间的三个反例之前为 2,610 项 |
| `node --test --test-concurrency=2 dist/tests/unit/pair-study.test.js dist/tests/unit/contact-study.test.js` | 首轮 34 项通过，后增的三个反例在全量中通过 |
| `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp` | 通过，709 份格式通过 |
| `uv run --project cader-mcp ruff check` 和 `ruff format --check` 指定 `benchmark/eagle_ground_probe.py` 与三份 `eagle_pair_*.py` | 4 份通过 |
| `uv run --project cader-mcp cader-mcp smoke` | 发现、往返及错误传播通过 |
| `uv run --project cader-mcp --locked --group corpus pytest -q -p no:cacheprovider cader-mcp/tests/test_eagle_contact_study.py cader-mcp/tests/test_eagle_pair_study.py cader-mcp/tests/test_eagle_pair_checks.py` | 117 项通过，新增两个测试文件已列入双平台语料组 |
| `uv run --project cader-mcp pytest -q -rs -p no:cacheprovider cader-mcp/tests` | 首轮 13,316 项通过，2 项跳过。修订后 13,334 项通过、2 项因本机不允许创建文件与目录符号链接跳过。 |
| 独立临时环境 `uv sync --project cader-mcp --locked` 后运行 `uv run --project cader-mcp --locked pytest -q -p no:cacheprovider cader-mcp/tests` | 默认依赖下双题专项 72 项通过，默认全量 6,063 项通过、2,482 项跳过 |
| `node benchmark/eagle_pair_study.mjs --help`、`node benchmark/eagle_pair_study.mjs p3119-20261230 <first-sha256> <second-sha256>` 以及倒序 | 正序退出 0，九项待核。倒序退出 1，零流、零工具、无任务。两份输出的全部字段分别与独立预期相符 |

**定向。** 用项目解释器 `-I -B -m pytest -q -p no:cacheprovider` 对 `test_eagle_pair_checks.py` 筛选 `-k 'inner_failure or empty_board'`，修改前五项均失败。修正后连同配对资料、定位与分支专项共 317 项通过。之后追加过孔坐标的有限值与重复检查，单文件 40 项及上述语料组通过。过孔只校验登记属性、坐标有限且互异、钻孔为正及显式直径大于孔径，不能作为导通证明。

**执行边界。** 测试组件检查了额外参数、调用次数、错误角色、重复回执、越权肯定、撤权、取消、清理失败及最后一次快照读取中的变化。真实本地三件上的确定性流调用一次工具，任务清单只在最终复核后发布。顺序错误在开流前被拒绝。两次复查输入文件一致。真实模型、真实 CAD 和完整 DSH 应用均未在本阶段运行。私有试验和原始回执保存在 `.cader/runs/p3120-20261230/`，原登记在 `.cader/runs/p3119-20261230/cases/`。

## P3.121 四臂复杂器件按实际放置计数

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · Milestone 3 进行中 · [实施](2026-12-30.md#p3121-四臂复杂器件按实际放置计数) · [问题](bugs.md#p3121-小乘积漏算焊盘与重复查表) · [入口](../../benchmark/README.md#p3121-四臂分阶段复核)

Windows，Node 24.9.0、pnpm 11.28.5、项目 Python 3.11。私有复跑位于 `.cader/runs/p3121-20261230/qa/`。

| 实际命令 | 结果 |
|---|---|
| `pnpm typecheck`、`pnpm test`、`pnpm smoke`、`pnpm build` | 全通过，2,613 项，确定性 DSH 组件通过 |
| `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp` | 通过，711 份格式通过。另对四份改动的 benchmark Python 文件运行相同两项检查，通过 |
| `uv run --project cader-mcp cader-mcp smoke` | 协议烟测通过 |
| `uv run --project cader-mcp --locked --group corpus pytest -q -p no:cacheprovider` 指定分支候选、试题、预算及其边界、接地探针和作用域、跨供电、双题与双题核查九个文件 | 411 项通过。新增 29 + 11 项，双平台语料组已列入 |
| `uv run --project cader-mcp pytest -q -rs -p no:cacheprovider cader-mcp/tests` | 13,374 项通过，两项符号链接因本机权限跳过 |
| 独立临时环境 `uv sync --project cader-mcp --locked` 后 `uv run --project cader-mcp --locked pytest -q -p no:cacheprovider cader-mcp/tests` | 默认组 6,103 通过，2,482 跳过。单独指定两份新文件 40 项通过 |
| `node benchmark/eagle_pair_study.mjs p3119-20261230 <first-sha256> <second-sha256>` 及调序 | 正序一次流、一次分派，九项待核。调序零分派。全部字段与独立预期相符 |

在仓库根由项目解释器带 `-I -S -B` 运行私有 `qa/compare.py register`、`observe <登记摘要>`、`score <登记摘要> <观察摘要>`。相同步骤另跑 `qa/baseline.py`。两批原件、受损与阻挡各由默认和显式入口独立复验，每版 78 个隔离观察进程。观察仅经标准输入收单份数据。评分阶段再核对原件字节、逆操作和同版配板映射。正式版本观察与评分摘要均与先前私有草稿一致。第一批无新增，第二批第 6 对两题新增精确恢复。封存首测结果与揭盲后复验分开报告。

## P3.122 第三批独立工程与异网重叠诊断

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · Milestone 3 进行中 · [实施](2026-12-30.md#p3122-第三批独立工程与异网重叠诊断) · [问题](bugs.md#p3122-配板单触点与重叠记录误判) · [基准](../../benchmark/README.md#p3122-异网导线与端子检查)

Windows，Node 24.9.0、pnpm 11.28.5、Python 3.11。全量回归最终对应 96 项新增测试。

| 实际命令 | 结果 |
|---|---|
| `pnpm typecheck`、`pnpm test`、`pnpm smoke`、`pnpm build` | 通过，2,613 项，确定性 DSH 组件通过 |
| `uv run --project cader-mcp ruff check cader-mcp`、`uv run --project cader-mcp ruff format --check cader-mcp` | 通过，712 份格式通过。另分别检查 `benchmark/eagle_net_review.py`，通过 |
| `uv run --project cader-mcp cader-mcp smoke` | 协议烟测通过 |
| `uv run --project cader-mcp --locked --group corpus pytest -q -p no:cacheprovider` 指定上阶段九个文件和 `test_eagle_net_review.py` | 早版 479 项，最终 507 项通过 |
| `uv run --project cader-mcp pytest -q -rs -p no:cacheprovider cader-mcp/tests` | 早版 13,442 项，最终 13,470 项通过，两项因主机符号链接权限跳过 |
| 临时默认环境 `uv sync --project cader-mcp --locked` 和 `uv run --project cader-mcp --locked pytest -q -p no:cacheprovider cader-mcp/tests` | 82 项专项版本时独立运行 6,185 通过，2,482 跳过 |
| 项目解释器 `-I -B -m pytest -p no:cacheprovider -q --tb=short cader-mcp/tests/test_eagle_net_review.py` | 67 过 1 败，修正后 68 过。扩充后 72 过 10 败、81 过 1 败、82 过，最终 96 过 |

**首测顺序。** 私有目录 `.cader/runs/p3121-20261230/blind/`，项目解释器带 `-I -S -B`。先 `register.py check` 验证 33 份材料，再以 `fetch.py check` 和 `host.py sample` 复核登记与旧样本，执行 `host.py freeze` 封存 63 份依赖。按外部摘要依次运行 `fetch.py schematic`、`host.py predict`、`host.py replay`、`fetch.py board`、`host.py grade`、`host.py regrade`。二次观察与评分均逐字节一致。每次仅经标准输入向独立进程传一份样本。观察者不读原件答案或配板，禁用后续文件、网络及子进程访问。所有原始许可、版本及权利人记录留在本地。

**独立复核。** 同级 `post-check/` 五个脚本复核九份成绩、配板缺口和重复布局。另在 `.cader/runs/p3122-20261230/` 用 `qa/proof.py` 分别核对三批 6、18、9 份。异网检查各有 4、12、8 份可核，逐对行列式和轴投影结果一致，另 9 份不支持。第三批四份损伤与四份阻挡复验未改变原有三类发现。未把独立几何检查记作盲测。

**专项。** 同目录 `net-audit/verify.py --record` 对 145,920 次线对进行独立算术比对。65,536 对边界通过，65,537 对拒绝。八组异常方向、尺寸、层与孔径均拒绝。反向、异序、同段和跨段复制的计数与见证归属符合预期。双侧见证、一个单焊盘与另一个多焊盘、单纯相交等情形分别覆盖。该阶段未启用真实模型、实机或完整应用。
