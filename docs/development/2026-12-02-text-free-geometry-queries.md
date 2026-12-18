# 2026-12-02 / #20 — 混合范围拒绝后的安全子查询（BUG222）

## 实机证据与边界

原始大图84严格恢复3941实体后，已补做83文字事务的实际局部视觉pass；全窗仍报告符号结构、线宽和文字笔画问题，这些模型报告须继续定位/复核，不能直接当作已证实CAD缺陷。Main随后两次调用`cader_source_geometry_group`，查询框碰到源索引的文字项，正确被`SOURCE_GEOMETRY_LITERAL_TEXT_PROTECTED`拒绝，0Native派发。返回只有笼统的坐标反馈，没有受保护文字框或可继续查询的局部范围。

Main由此声称没有任何受控线宽修复能力。这一说法不符合现有代码：各几何primitive的`width`一直支持0.25–20原图像素，经过源证据批准可由原有几何迁移创建替代路径并保留外部片段；单路径fitter不能改宽度和当前大框被拒不等同整个能力不存在。本轮不新增直接修改线宽的MCP写入口，也不移除文字保护。

## 实施

新增纯只读`sourceGeometryQueryAlternatives`。它先通过原函数确认请求确因文字保护而拒绝，再从同一框内保守扣除全部源索引文字框，分解为整数像素子框。小数文字边界向外取整，不侵入文字。最多检查12个子框，每个重新通过原完整group函数的480px、14px halo、owner/perception、已确认Native成员、完整路径/精确外部片段和端口容量检查，最多提供4个下一步只读查询入口；标明未检查/截断数量，不宣称完整清点。复杂分割超过512块则不提供建议。

原混合查询保持拒绝，建议不是几何提案、源角色批准、写入批准或验收通过。Main须根据实际原图选择相关子框，重新查询当前完整group，再走原source-role双读、墨迹/灰度覆盖、拓扑/端口、预算/权限、串行Native及视觉检查。文字不被遮罩，不从完整窗口/全局/DWG验收排除。实际编译仍重新计算group_ref；旧ID或混入文字不能借建议派发。

工具成功结果和文字保护反馈都装配明确的现有width能力与单位，避免将某次拒绝误说成没有能力。Skill仅解释如何选择小的实际几何对象，真正的候选分区、合法性检查和写屏障由程序执行。没有按本次具体符号或图种硬编码坐标/操作。

## 实际检查与尚未完成

Node24 typecheck与73项定向测试通过，含纯只读分区、文字/全遮挡/未知/忙/索引变化/超出当前观察/无关成员拒绝、宽度边界与实际编译器一致，以及真实DSH/Scheduler装配的确定性模型/源证据/Native fixture。模型从真实工具错误结果读取建议、重查完整小框、经原证据门将旧宽2替代为宽1，受保护TEXT的ID/字面值/方向/bbox不变；故意把TEXT混入成员在源读和Native之前被拒。非真实模型或真实CAD成功声明。

首次新fixture漏隔离真实文字墨迹worker而读取虚构路径失败；补明确的确定性已对齐文字证据后，又因fixture缺quad/score/alternatives被源索引严格校验拒绝。补齐合法fixture与正确Native旋转后通过；旧失败日志`bug222-targeted*.log`保留，未放宽生产校验。新测试诊断保留详细工具错误以便区分拒绝与未知写入。

完整测试/smoke及CI另补。当前真实84仍加载be06c18，0unknown，本轮新代码未热加载；已请求原有Host在已知终态安全保存。必须严格核对Saved基线后冷加载，再验证Main实际使用新入口和真实Native/视觉结果。原始35窗、全局与最终DWG尚未通过，Issue20保持打开。MCP本轮无代码修改，BUG221的163b444隔离工作树与完整证据保留。

全量补记：Node24 `pnpm typecheck`、`pnpm test`1399/1399（0skip）、`pnpm smoke`通过；源几何定向73/73。相对BUG221新增11项，不以fixture代替真实模型/CAD。当前84已暂停于安全保存终态，独立Saved基线核对进行中。新代码提交后仍须CI通过再冷加载。

## 07:35 交接与回归驱动器证据修正

905e98a两组CI（46768179807/46768169916）通过。84严格双Native核对260250ms：3941实体全部原字段不变，Saved/current/只读重开一致，0unknown；没有任何新增实体修正，原批次视觉pass不替代全窗。正常封存84、退出其专用writer和已保存CAD，2561受保护路径0变化/0错误（仍仅2个原审核临时DWL例外）。85启动时保留155117921tokens/4245步骤/61轮、原起点、256M及12月2日时限。

审计发现私有回归模板的`regression-options.mcp_code_base`读取了旧工作树，84旧字段无资格证明实际加载版本；保留原文件，另存`attempt84-runtime-metadata-correction.json`。本次改为按实际MCP instance记录导入模块路径、原始字节哈希及LF规范化哈希，Cader驱动器在fork前匹配当前服务instance和审核Git commit的6个模块，不能仅据配置声明通过。85新backend的实际6模块与163b444匹配，证据`attempt-85/mcp-runtime-provenance.json`；它不是Native执行或质量回执。

首版新增日志使用单一wx文件，未处理启动时两次连接，导致FileExistsError。这是开发Agent加入回归驱动器的错误，不是CAD屏障：实际facts为0operations、native_target=null、未派发restore、grant claim不存在；旧失败进程正常退出，专用CAD实际Documents.Count=0。旧日志/失败文件保留，原未消费授权原字节移到撤回档案；经本地复核另发新一次性授权，只重新启动未进入CAD执行的连接，不重放任何请求或unknown。改为instance专属wx日志后，通过实际服务instance选择对应记录。复核/撤回/新授权见`attempt85-pre-native-startup-review.json`及`attempt85-unused-grant-revocation.json`，新轨迹为`attempt-85/regression-events-startup-retry1.jsonl`。历史未知窗口未触碰。

另量化私有manifest开销：83的恢复来源递归复制约47.65MB，生产恢复模块并不消费该`previous_origin`嵌套。新回归驱动器用原封存manifest路径+SHA引用完整历史，原文件不改写，不裁减任务状态、累计用量、Native映射或验收条件；实际内存/文件大小变化待运行测量。此次仅私有驱动器调整，未修改MCP产品代码或放宽产品验收。

当前85恢复请求进行中，必须等待原回执，不重发。新几何查询是否被真实Main选用、是否形成真实Native修正和视觉通过仍未证明；完整35窗/global/最终DWG仍未通过，Issue20与草稿PR保持打开。
