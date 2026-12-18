# 局部PNG窗口与能力目录（BUG186/187，#20）

已证实：原始大图attempt53的新Native选择辅助图已被真实VisionAgent使用；affected-batch一次pass，但source-gap-batch仍uncertain。后者明确无法把源图框对应到2560×1440的居中适配页。实际图片显示Source裁片82×54与CAD纸幅比例不同，并非API额度或MCP断连。保留uncertain，没有改写通过。

BUG186复用现有MCP export_current_view及capture/1回执：配置与PlotToFile之后各读取GetPaperSize、GetPaperMargins、PaperUnits、PlotOrigin、WindowToPlot、CustomScale及配置标志，只有前后一致才附观察事实。纯读取失败或变化只声明不可用，不推断映射，不取消原有恢复/ACK检查。没有新增工具/AgentLoop/写入或重放入口。

Cader仅对观察齐备的像素单位、零页边距、俯视无扭转、窗口打印、无旋转、居中ScaleToFit、纸幅与真实PNG尺寸一致、原生窗口/缩放/居中原点交叉一致的情况计算名义投影。独立读取PNG尺寸后裁去纸幅留白，不重采样、不绘制替代几何。原始PNG、hash、原生回执及原图像素都保留，附图记录真实整数裁片和名义窗口，允许至多1个CAD栅格像素的取整误差。不是实体像素归属或权威文档revision，图纸仍必须视觉/Native/全局及DWG验收。非像素单位、非零边距、旋转、未知配置等沿用原图，不给虚构坐标；格式损坏保持待验，已确认恢复的截图不因此误记unknown或冻结。

实际探针使用原4121实体图的专用只读副本，无简单圆替代。Native观测：QHD2560×1440，PaperUnits=2，margin全0；原窗口PlotOrigin=(186.666666667,0)，纵向扩展窗口=(915.555555556,0)。两次配置/打印后事实一致、状态恢复确认、0图元写入。Cader实际解析与裁片分别为[186,0,2188,1440]和[915,0,730,1440]，用冻结严格Native快照的5个非共线路径顶点核对两份实际PNG，全部在2像素邻域观测到对应墨迹。这验证受限名义窗口投影，不宣称全图绘制质量通过。旧probe01/02及一次诊断Sharp导入失败均保留；修正本地加载方式后继续独立验证，没有改写旧回执。

参考官方[GetPaperMargins](https://help.autodesk.com/cloudhelp/2026/ENU/AutoCAD-ActiveX-Reference/files/GUID-2CF57709-4DBE-4CBE-A4AF-45D90C8F8B54.htm)、[PlotOrigin](https://help.autodesk.com/cloudhelp/2026/ENU/AutoCAD-ActiveX-Reference/files/GUID-CBA0BF04-AA4B-4605-98F9-7B50531E2CDE.htm)及[ScaleToFit](https://help.autodesk.com/cloudhelp/2024/DEU/AutoCAD-ActiveX/files/GUID-D881B237-0040-4A7C-99D5-E82FA8B1EFE0.htm)。不将一般纸幅说明套用于未验证单位：本实现另外要求实际PNG像素单位和原生居中/缩放读回相互吻合。

BUG187源码审计发现Main的image_refs已允许本runtime的CAD图片，但image_catalog仍被当前request图片集合过滤，导致Worker生成的已授权CAD引用缺尺寸/用途描述。现目录覆盖Main全部既有授权引用，加入无文件路径的CAD截图用途、hash、世界窗口和snapshot-only声明；独立Worker仍只见本次供应的图片，不扩展读取权限。Main可据目录选择源图和当前比较图，旧截图不自动代表当前CAD。补DSH先视觉后Main的集成断言，原BASE隔离仍保留。

测试：17项早期窗口/DSH定向通过，补单位/原生比例/窗口变化及打印后确认后全量934通过；实际stdio覆盖损坏纸幅元数据保持待验且不冻结，真实图片裁片、未支持不裁片、不把uncertain归一化为pass。MCP385通过34显式CAD用例skip。最终目录变更后全量/类型/smoke与CI另补。

原始证据：attempt53原工具/模型事件，Native paper探针及*-cader-proof.json位于私有 .cader/runs/source-worklist-20261127/native-target-diagnostic02。attempt53已安全保存/暂停，0unknown，4120旧实体严格字段未变、1处有ACK的局部替换已对照源修正核验；总数4121，累计90,608,870tokens/2825模型步/round33保留。完整35窗口、全局及最终DWG验收仍未通过。修复待冷加载实机，不因局部探针或fixture通过关闭Issue20。

兼容性补齐：纸幅观测默认关闭，新增include_plot_paper=false；Cader仅在COM声明能力且工具Schema支持时对局部PNG显式请求true。旧严格客户端回执保持原样，HTTP在派发前拒绝该能力。opt-in实机probe05/06与5顶点PNG核对通过。

目录首次完整复验933/934暴露未观测的预注册foreign引用被列入目录；现仅纳入当前授权或Main既有实际观测元数据，保留旧断言；Source-only读者即使供应图片以前是CAD截图也不接收其外部CAD快照元数据。最终pnpm test935/935、typecheck/smoke通过，MCP386通过34skip。程序数据与图像处理已验证，真实模型新整图验收仍待冷加载；旧uncertain及全部失败保留。
