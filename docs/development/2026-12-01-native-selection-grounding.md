# 批次原生实体定位证据（BUG185，#20）

需求来自原始大图 attempt51 的真实局部复核：模型无法从密集局部PNG定位本批新增/修正的对象，报告 uncertain 且没有可定位缺陷。已证实原生截图没有精确 pixel-to-WCS 变换；“模型为什么认不出”的内部原因仍未知，不把推测当根因。

复用 MCP export_current_view、执行回执/journal、文档身份、串行执行器、任务实体授权和统一视觉入口。仅在受支持的 COM 后端，为最多64个本任务实体附加实际 Native 选择集 WMF；不创建/修改/删除图元。Native严格字段、Handle、ID和文件SHA随回执记录。导出前检查模型空间、俯视/无扭转、完整目标窗口；非空私有选择集禁止交互选择，恢复视图/背景后仅删除该私有选择集。未知ACK不重发、不因恢复字段相等降级为安全。

旧PNG入口保持。原始源图和CAD局部PNG仍是保真度证据，Windows GDI/Pillow从实际WMF生成的PNG仅帮助识别本批实体；不存在精确像素映射或自动通过。无支持的服务器不伪造辅助图，保持原验收。可选能力协商、现有观察调用映射、附图授权、哈希及复核缓存绑定到相同任务范围/Native清单/需求；范围或图片变化拒绝复用。CLI与共享渐进Skill说明同一职责边界，不引入新AgentLoop或特定图纸序列。

调查参考：[Autodesk Export](https://help.autodesk.com/cloudhelp/2026/ENU/AutoCAD-ActiveX-Reference/files/GUID-893F1711-3591-4DDC-8D27-DF91052F5E5A.htm)说明WMF遵循非空选择集；[Pillow](https://pillow.readthedocs.io/en/stable/handbook/image-file-formats.html)说明Windows WMF渲染。[SoM](https://arxiv.org/abs/2310.11441)仅为视觉定位方法参考，不能据其论文推断DeepSeek实际准确率。

实际测试：pnpm test 911/911、0skip；typecheck、smoke通过。Cader Python89/89，ruff check/format及离线MCP smoke通过。MCP候选383通过、34项需显式AutoCAD环境的用例跳过。DSH集成使用确定性provider/合成PNG，不冒充真实模型；覆盖辅助图装配、能力未提供、绑定拒绝、范围变更及图片篡改、同图复核不重截图。初次检查暴露观察参数白名单丢entity_ids、局部模式错误套用整窗实体清单，已修复；fixture的geometry字段及损坏图片断言也修正，旧日志保留。

实机：原4121实体已保存检查点的专用只读副本，在AutoCAD2026隐藏窗口成功导出目标实体WMF；选择/视图/背景和目标Native字段前后一致，原图hash不变，0对应图元写入。Cader严格回执解析、源hash校验及Windows GDI渲染成功，PNG2055×955。这是实际CAD证据链测试，不是任务整体视觉通过。早期隐藏窗口ZoomWindow出现ACK未知，其专用诊断窗口和失败证据保留；未接管或重放。后来使用ActiveViewport的独立副本测试，不将旧unknown改写。

原始证据仅私有保存于 .cader/runs/whole-sheet-20261127/bug185-* 与 source-worklist-20261127/native-target-diagnostic02/report07.json、renderer07.json。早期PowerShell渲染脚本被执行策略拒绝，未绕过；改用现有Python渲染环境。真实测试还发现输出路径误用只读realpath，已改为校验现有父目录并独占新文件，需最终全量重跑。旧工作图保留，尚待冷加载联合真实模型、全部35窗口、全局及最终DWG验收；不关闭Issue20。

最终复验（输出父目录修复后）：pnpm test911/911、typecheck/smoke通过；实际Native07回执解析和GDI渲染成功。MCP b61d688已推送独立分支，原MCP工作区用户修改未纳入提交。CI及冷续验结果后续追加。

CI首次失败已定位：Windows测试环境只安装dev依赖，新增GDI渲染测试需要Pillow但它此前仅在vision extra，本地完整vision环境未暴露该缺口。现将同版本Pillow加入dev组并锁定，保证Windows CI实际执行该测试而非跳过。产品运行仍使用可选vision能力检测；旧CI失败保留。

进一步执行层审查发现本轮新增授权判断误将taskEntities（按task_id的Map）当作实体集合，导致合法批次也拒绝；此前DSH附图fixture未覆盖此执行层路径。改为当前taskGrant.created及目标文档一致性检查，并新增实际stdio＋DSH任务授权/创建/实体调用回归：foreign ID派发前拒绝，owned ID只派发一次，错误Native回执冻结且不假通过。912全量、类型及smoke通过。已派发的attempt52恢复不热补丁，预先安排同一任务在合法终点保存/暂停；随后严格复核并冷加载。保留该次执行和原用量，不将它报告为新视觉能力验证成功。

实机冷加载回归：attempt52在reference阶段按受控请求保存/暂停，0新绘制、0付费模型调用；4,121实体严格工作图/只读重开双读一致、全部基线字段不变。封存后用7671f6f和MCP b61d688创建attempt53，保留89,014,152 tokens、2,796模型步和round33。CI7671f6f的46461985829/46461974906及MCP46458973487均通过。attempt53已实际由DSH/真实DeepSeek完成一个affected-batch局部复核：实际Native选择集导出恢复/清理均确认，mutation_uncertain=false，WMF/PNG哈希绑定，review_valid=true、verdict=pass。此为原始4121实体大图中的已有批次，不是简单图案替代，也不是完整窗口/任务通过。证据bug185-real-entity-review53.json及原事件账本仅私有保留。

限制：辅助选择图仅支持检查点已支持的6类基础Native实体，最多64个；不支持类型在修改前拒绝。像素变换仍未声称权威，WMF边界可能触笔，只供身份定位；实际保真度仍看源图与原始PNG。全部35窗口、全局和最终DWG验收尚未通过，Issue20及草稿PR保持打开。
