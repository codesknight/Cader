# Cader CLI 使用手册

## P3.97 (2026-12-29) · 复核未关联焊盘与远端异网交叉

按[固定版次与示例](../../benchmark/README.md#p397-远端异网交叉与板侧图例)准备 Hothouse 的原始 `.sch` 和 `.brd`。在仓库根目录运行 `node benchmark/eagle_power_agent.mjs --help`。本批次只接受两个文件摘要，按原理图、配板顺序传入各自的 64 位小写十六进制 SHA-256，不传受损件摘要或 PDF。

```text
node benchmark/eagle_power_agent.mjs p397-20261229 <原理图摘要> <配板摘要>
```

1. 先按 `next=review_unassigned_pad_touch` 核对 `supply_peer.traces`。一个没有引脚映射或信号归属的矩形焊盘与同一器件的共享地网焊盘在同层包络相切。请核对封装和同版工艺资料。
2. 另查 `supply_peer.schematic`。原理图两条异网引线在远端交叉，交点无标记，两线分别连接同一器件的不同引脚。板上供电侧引脚有走线端点，地网侧没有。第 16 层只比较焊盘中心投影与顶点连弦围成的区域，无法判断实际铺铜或导通。按 `review_tasks` 继续核对分组、板侧图例和同版记录。
3. 退出 0 时仍为 `needs_evidence`、`mapping=refused`。退出 1 且返回 `unverified` 时核对版次、路径和摘要。参数数量或摘要格式错误、摘要重复时退出 2。此命令通过确定性 DSH 只读复核，不调用 CAD 或付费模型，不授权修复或签认。

## P3.96 (2026-12-29) · 复核 35 号开关的文字净距和远端供电

在仓库根目录运行 `node benchmark/eagle_agent.mjs --help`。只读复检支持 9 至 35 号。35 号使用与 34 号相同的原理图和配板，重新排布了两处文字。请使用 [35 号的投影、计划和八份回执](../../benchmark/README.md#p396-五向开关净距与独立四臂诊断)，从修复回执取运行目录末级名和修复 DWG 的 64 位小写十六进制 SHA-256，替换下列占位符。

```text
node benchmark/eagle_agent.mjs p396-20261229 35 <修复运行短名> <修复件摘要>
```

- 按 `next=check_label_clearance` 查看 `switch_tee.contacts`。四张校样中，S1 的 GND 焊盘文字和 JP1 位号均未接触器件外框。纸面净距分别为 1.26 和 1.32 pt。字段 `ground_pad_gap_mpt`、`connector_name_gap_mpt` 以千分之一磅为单位，读数为 1260、1320。34 号仍须按 `review_text_crossings` 复核原有两处穿框。
- 按 `review_tasks` 核查远端供电、两个三臂接点及六个修复端点。修复恢复了 14 对焊盘关系。另看 `supply_cross` 的中央四臂试验，按 `compare_supply_partitions` 和 `check_secondary_forks` 核查分组与两处次级分叉。只看本地有两种分组符合条件，计入远端焊盘后剩一种。`bounded_candidate_only` 仅适用于此次候选集。
- 命令使用确定性 DSH 流，不启动 AutoCAD 或付费模型。`scoped_match` 不授权改图、交付或电气签认。若退出 1 并返回 `unverified`，核对批次、修复件和回执，勿重放写操作。参数格式或编号错误时退出 2。

## P3.95 (2026-12-29) · 复核 34 号开关的双三臂与文字穿框

在仓库根目录运行 `node benchmark/eagle_agent.mjs --help` 查看已登记编号。34 号使用 `node benchmark/eagle_agent.mjs p395-20261229 34 <修复运行短名> <修复件摘要>`。参数取自本机修复回执的运行目录末级名和修复 DWG 的 64 位小写 SHA-256。须有同批次原理图、配板、投影及[八份回执](../../benchmark/README.md#p395-五向开关副本核验)。命令通过确定性 DSH 只读复核，不启动 AutoCAD 或付费模型。

- 先处理 `review_text_crossings`。在 `switch_tee.contacts` 中查看开关地线焊盘文字与左框、连接器名称与下框的笔画穿越。两处文字共六对线段相交。核对远端供电、两个三臂接点、六个端点和中央四臂，然后比对镜像标签与校样。
- `scoped_match` 表示此次回执与预期修复范围相符。四张校样都有上述穿框，仍需人工核对。结果不授权写图、交付或电气签认。33 号使用原批次，即使编辑数相同也不可互换。
- 退出码 1 和 `unverified` 表示证据未通过，请核对批次、修复件与全部回执，避免重放写操作。参数格式或编号不合法时退出 2。

## P3.94 (2026-12-29) · 沿三边核对返回路径和供电标注

在交互模式运行 `/drawing --terminal-plan "sheet.dxf"` 或 `/drawing --terminal-review "sheet.dxf"`。若同文设备组的上引线能经东、南、西三边精确回到原东臂，按 `check_frame_side_paths` 对照角点、线型和接点图例。检查在三处新角点记录附属臂，未追到这些臂的远端。

- `terminal_followup.group_frame_side_paths` 统计符合条件的路径。`group_frame_side_steps` 包含末段，每条路径的末段均反向复用已知东臂。
- `group_frame_side_arms` 是各新角点的其他线臂总数。计数缺失时请再查原图。这些几何证据不能判定短接或导通。

按[固定版次和示例](../../benchmark/README.md#p394-供电标注与样式依赖)准备 Boron 的原理图、配板和作者原理图 PDF，在仓库根运行 `node benchmark/eagle_power_agent.mjs p394-20261229 <原理图摘要> <配板摘要> <出版图摘要>`。查看 `supply_print` 中的显式网络和默认名标签比较，按 `review_excluded_supply_symbols` 查穿界和镜像对照，按 `confirm_supply_intent` 核实设计意图。核查仍为只读，保留 `needs_evidence` 和原两文件命令。

## P3.93 (2026-12-29) · 复核北臂设备标注和供电差异

在交互模式运行 `/drawing --terminal-plan "sheet.dxf"` 或 `/drawing --terminal-review "sheet.dxf"`。若框外四臂的北向引线接到一个有两侧点位的块实例，且原始字段、标注文字、端点和已有块定义均相符，`terminal_followup.group_frame_north_labels` 给出符合条件的组数。核查只覆盖指定端点附近。未出现该计数时仍须查原图。按 `check_frame_north_labels` 查设备台账，同文不能确认设备身份、线芯或导通。

按[资料清单和示例](../../benchmark/README.md#p393-异名供电与局部地线)准备已登记版次，在仓库根目录运行 `node benchmark/eagle_power_agent.mjs p393-20261229 <原理图摘要> <配板摘要> [出版图摘要]`。

- Boron 只用前两份资料。按 `check_supply_value_override` 核对实例值、库内默认名与显式网络。
- TOS100-Shield 必须提供三份资料。先查共享供电网，再按 `compare_shifted_ground_sites` 和 `verify_printed_pin_order` 核对局部位置和脚序。

两种核查都保留 `needs_evidence`，不自动写图。

## P3.92 (2026-12-29) · 核对框外四臂和单触点位置

在交互模式执行 `/drawing --terminal-plan "sheet.dxf"` 或 `/drawing --terminal-review "sheet.dxf"`。对同一空白标题框，只有所有已识别的上边引线都能按相同规则追到四臂线端，才会显示以下计数。

- `terminal_followup.group_frame_outer_junctions` 是核对到的四臂交汇数。`group_frame_outer_steps` 只统计首段之后的路径段。
- `group_frame_outer_reused` 统计已在独立块实例上见过的北向端线。同一条线只计一次。按 `check_frame_outer_junctions` 核对交替属性、四个线端和接点图例。未显示这组计数时不能断定不存在交汇。检查止于该点，不推断远端或导通，不提供编辑。

[完成同版资料准备](../../benchmark/README.md#p392-位置图与供电分支)后，在仓库根目录运行 `node benchmark/eagle_power_agent.mjs p392-20261229 <原理图摘要> <配板摘要> <位置图摘要>`。此入口只核对已登记的 uClouds 三份资料。先查板侧单触点，再按 `compare_pin_one_orientation` 核对 1 号脚与镜像，按 `check_unmatched_ground_pads` 查缺少同网端点的地脚。只读计划保持 `needs_evidence`。位置图不能证明实物导通，原两文件入口不变。

## P3.91 (2026-12-29) · 核对多页供电与双三臂修复

以下为根目录的只读基准入口，需先按[样本说明](../../benchmark/README.md#p391-多页触点与双三臂复核)准备同版资料。两条命令均使用本地确定性模型。

- `node benchmark/eagle_power_agent.mjs p391-20261229 <原理图摘要> <配板摘要>` 复核已登记的两版 SOM 或四页 uClouds。遇到 `check_single_contact_signals` 先检查板侧单触点，再查旋转及镜像。遇到 `check_cross_page_labels` 先检查同名网和仅含标签的段。显式触点一致仍保留原单页限制。
- `node benchmark/eagle_agent.mjs p391-20261229 33 <修复运行短名> <修复件摘要>` 复核 33 号隔离件的八份已有回执。按 `check_both_tees` 检查同一段的两个三臂接点，再逐个核对六个端点、分支归属与打印路径。结果只覆盖该次副本和校样。命令不启动 CAD、修改图纸或签认工程。

## P3.90 (2026-12-29) · 区分框边与引线

执行 `/drawing --terminal-review "sheet.dxf"` 或 `/drawing --terminal-plan "sheet.dxf"`。引线端的标记点可能同时落在矩形框上边的中段。若标题为空白且能一起核对至少两处这样的接触，`terminal_followup.group_frame_contacts` 统计框数，`group_frame_symbols` 统计相关块实例数。这些接触与 `group_symbol_pairs` 分开计数。

请按 `check_group_frame_contacts` 对照图例区分框边与引线，并查设备台账补核缺失的编号。不能按相同的空白标题合并设备。这项接触检查只覆盖上边。计划保持 `needs_evidence`，不提供编辑，也不判定导通。

## P3.89 (2026-12-29) · 核对块实例两侧的线端

执行 `/drawing --terminal-plan "sheet.dxf"` 或 `/drawing --terminal-review "sheet.dxf"`。对于含一个简单块实例和两个侧标点的图组，Cader 逐点核对块内线端与外部引线。`terminal_followup.group_symbol_pairs` 按两侧都能核实的实例计数。同一实例内一根线的两个相反端点只计一组。私有报告按每条线的原始方向记录起点或终点。

出现 `check_group_symbol_pairs` 时，请对照图例和设备记录核实符号。若出现 `group_symbol_unverified`，按 `check_device_source` 复核源图和组成员。即使没有端子行，这两种结果都会让计划保持 `needs_evidence`，不提供编辑。点位重合不能证明线号、线芯归属或导通。

## P3.88 (2026-12-29) · 核对同轴延续末端的交汇

执行 `/drawing --terminal-plan "sheet.dxf"` 或 `/drawing --terminal-review "sheet.dxf"` 时，若三处次级交汇都能沿原方向再核实两条延长线段，`check_group_crossing_symbols` 后会出现 `compare_group_forward_fills`。请按图例对照末端的三臂、四臂及圆形填充。

`terminal_followup.group_forward_stops` 统计这批交汇。`group_forward_fills` 统计有同类圆形填充的交汇，`group_forward_three_arms` 统计三臂交汇，两项都可能为零。私有报告的 `separate_branch.secondary.forward.stops` 沿用次级交汇顺序。原间隙保留，观察结果不判定通断，也不授权改图。

## P3.87 (2026-12-29) · 对照相邻交汇的接点符号

在 `/drawing --terminal-plan "sheet.dxf"` 和 `/drawing --terminal-review "sheet.dxf"` 中，`check_group_crossing_symbols` 提醒核对一处带圆形填充的四向交汇及其三臂各自到达的下一处交汇。三条路径须全部通过几何核验。后续交汇未见同类圆形填充，请对照图例和端子记录判断。

`terminal_followup.group_secondary_crossings` 统计次级交汇数。`group_secondary_lines` 只合计原三臂与次级交汇之间新增的线段，不含原三臂和各终点的其余三臂。私有报告 `separate_branch.secondary.crossings` 按原三臂顺序排列。原间隙仍待核，缺少同类填充不能证明断路，也不授权改图。

## P3.86 (2026-12-29) · 单独核对间隙另一侧的分支

运行 `/drawing --terminal-plan "sheet.dxf"` 或 `/drawing --terminal-review "sheet.dxf"`。看到 `check_group_branch_legend` 时，按图例核实四向交汇中心的实心圆形填充。原引线仍止于间隙。另一条路径从对侧垂线开始，独立追踪端点精确重合的线段。

`terminal_followup.group_separate_branches` 统计此类交汇数。`group_separate_lines` 统计到达交汇前的线段数，每支计入一次对侧垂线，另三臂不计入。私有报告 `group_point_conflicts[].other_trace.separate_branch` 列出追加线段、其余三臂及填充。不能由此判定导通、指定线号或跨接改图。

## P3.85 (2026-12-29) · 追踪另一侧引线，止于间隙

运行 `/drawing --terminal-plan "sheet.dxf"` 或 `/drawing --terminal-review "sheet.dxf"`。同一标注涉及两个点位时，`terminal_followup.group_conflict_traces` 统计另一侧在垂线前遇到非零间隙的引线数，`group_conflict_spans` 合计这些引线上属性发生变化后又恢复的区段数。仅在连续线段可核对时同时显示两项。

按 `check_group_trace_gaps` 核对原始坐标和两端线号。私有报告的 `group_point_conflicts[].other_trace.near_line` 记录间隙另一侧的垂线，追踪到间隙前即停止。不同 DXF 编码下微小间距可能变化，不能据此确认导通或跨接改图。

## P3.84 (2026-12-29) · 核对同设备同端号的不同点位

运行 `/drawing --terminal-plan "sheet.dxf"` 或 `/drawing --terminal-review "sheet.dxf"`。若未匹配的重复标注靠近一处引线，且同组两个点位的设备码和端号相同、位置字段不同，`terminal_followup.group_point_conflicts` 统计这类待核标注。每个冲突只计一次，保留在 `group_unmatched_texts` 内。没有完整证据时省略该项。原有已匹配端子数不变。

按 `check_group_point_conflicts` 查验同版设备表、位置字段和两端线芯记录。私有报告的 `group_point_conflicts[].positions` 保留两个候选，`near_point` 标示靠近文字的一侧，`step_line` 记录该侧的接续线。邻近关系不能决定标注属于哪一端，也不能确认导通或授权改图。

## P3.83 (2026-12-29) · 区分不同图组中的同文标注

运行 `/drawing --terminal-plan "sheet.dxf"` 或 `/drawing --terminal-review "sheet.dxf"`。若首段文字内容在至少两个图组中出现，且可复核全部同文标注，`terminal_followup.group_text_repeats` 统计这类文字有多少种。`group_additional_lead_texts` 统计已有不同末端文字、又在首段旁发现同文标注的点位。`group_unmatched_texts` 统计其余无法唯一对应的同文标注。前一阶段的首段和末端计数保持原义。

按 `compare_group_text_repeats` 逐一核对同版资料。私有报告 `group_text_repeats` 中的 `anchors` 引用原有首段文字，`additional` 指向新增观察，`unmatched` 仅列未匹配文字。缺少合格证据时省略三项计数。重复标注不能确定线号、线芯、导通或写入许可。

## P3.82 (2026-12-29) · 核查引线首段文字和附近的其他线段

运行 `/drawing --terminal-plan "sheet.dxf"` 或 `/drawing --terminal-review "sheet.dxf"`。末端附近的文字锚点若同时靠近另一条已核实中段的内部，`terminal_followup.group_text_interiors` 会统计这类观察。它是 `group_text_ends` 的子集。私有记录 `continuation.far_end.interior_line` 指向该中段。

直线接续的远端缺少合格文字时，`group_lead_text_ends` 统计首段旁有文字锚点的引线，`group_repeated_lead_text_ends` 统计其中内容重复的引线。无此类观察时两项均省略。私有记录位于 `continuation.far_end.lead_text`。按 `check_group_text_context` 检查附近的其他线段，对照原图和同版线号表核实文字归属。统计结果不能确定线号、导通或改图权限。

## P3.81 (2026-12-29) · 核对引线末端附近的文字

运行 `/drawing --terminal-plan "sheet.dxf"` 或 `/drawing --terminal-review "sheet.dxf"`。引线末端未见其他 LINE 接续时，程序会检查附近 TEXT 的位置和方向。有符合条件的记录时，`terminal_followup.group_text_ends` 统计末端数，`group_text_anchors` 统计去重后的文字实体数。前者中，所见字面内容在模型空间中重复出现的末端数记为 `group_repeated_text_ends`，与其他末端共用同一文字实体的末端数记为 `group_shared_text_ends`。两类可以重叠。没有符合条件的记录时省略全部四项。

按 `check_group_text_anchors` 核对原图文字位置及同版线号表。私有记录位于 `continuation.far_end.nearby_text`。仅凭邻近关系无法确定线号、导通或线芯归属，该任务不授权改图。

## P3.80 (2026-12-29) · 核查线段样式与扩展数据的变化

运行 `/drawing --terminal-plan "sheet.dxf"` 或 `/drawing --terminal-review "sheet.dxf"`。在 `group_far_ends.profile_change` 中，若一段直线的样式和扩展数据与两侧不同，而两侧彼此一致，`terminal_followup.group_profile_spans` 会统计核实到的中段。其中，两条方向相反的垂线在中段内部同一点结束的数量记为 `group_transverse_spans`，可以为零。未核实到符合条件的中段时，两项均省略。

按 `check_group_profile_spans` 对照接点符号、原图和线号表。私有记录位于 `continuation.far_end.profile_span`。不能据此判定通断、分配线号或授权改图。

## P3.79 (2026-12-29) · 核查多线交会处的圆形填充

运行 `/drawing --terminal-plan "sheet.dxf"` 或 `/drawing --terminal-review "sheet.dxf"`。若三条或四条不同方向的线臂共端，且端点与异层实心圆 HATCH 的中心重合，`terminal_followup.group_round_fills` 会单列核实到的数量。本地明细在 `continuation.far_end.round_fill`。这些位置已计入 `group_far_ends.multiple`，不要重复相加。

按 `compare_group_fill_legend` 对照同版图例和端子记录。圆形填充不能证明电气连接，也不授权改图。没有这项计数时，符号含义仍待核。

## P3.78 (2026-12-29) · 核查第二段引线的远端

运行 `/drawing --terminal-plan "sheet.dxf"` 或 `/drawing --terminal-review "sheet.dxf"`。若有 `terminal_followup.group_far_ends`，每条追到的第二段引线都有本地记录 `continuation.far_end`。六类计数之和等于 `group_line_steps`。

- `no_line` 表示未见其他模型空间 LINE，`multiple` 表示有两条或更多候选线段。
- `near` 表示仅有近邻，`group` 表示图组端点，`profile_change` 表示直延处扩展数据发生变化。`other` 需逐处复核。

按 `check_group_far_ends` 在原图上检查。未见其他 LINE 不能证明断路。线号和导通仍需独立依据，清单不授权改图。

原生读取失败后，本地 `dwg-read/identity-check/presence.json` 可能绑定一份组码 2 筛选记录。需离线比对正常参照。未命中不能证明缺少块名，也不能确定目标块。

## P3.77 (2026-12-29) · 核查图组引线的下一段

运行 `/drawing --terminal-plan "sheet.dxf"` 或 `/drawing --terminal-review "sheet.dxf"`。`terminal_followup.group_line_steps` 统计能唯一追到下一条线段的引线，`group_line_elbows` 统计其中的直角转弯。若直延衔接处仅相差一个浮点数间隔，`adjacent_group_steps` 会单列这部分数量。它与设备端的 `adjacent_group_ends` 分开计数，同一条引线可能在两项中出现。本地诊断会在对应记录附上 `continuation`。

按 `check_group_leads` 核查衔接、转向和后续分支。目前只看模型空间的下一条 LINE，要求同层、样式一致且三项扩展数据设置相同。这些设置不能识别线号。没有记录或存在多个方向时，后续路径仍待核。清单不授权改图。

DWG 读取失败时，本机 `dwg-read/identity-check/origin.json` 可能记录固定坐标筛选与原点小邻域是否相容。`paper-names.json` 仅绑定供离线比对的图纸空间对照记录。两者都不确认精确坐标、目标块或整库读取成功。

## P3.76 (2026-12-29) · 核对图组中的设备端子

运行 `/drawing --terminal-plan "sheet.dxf"` 或 `/drawing --terminal-review "sheet.dxf"`。部分图纸用扩展数据记录设备和端号。程序会交叉核对原始 GROUP 成员、反向引用、可见文字、设备轮廓和外部线段。`terminal_followup.grouped_terminal_ends` 统计可相互核对的端子点与线端，`terminal_device_groups` 统计涉及的不同图组。缺少依据或有歧义的关联不计入。

若部分线端与端子点只有一个坐标相差一个浮点数间隔，`adjacent_group_ends` 会单列这部分数量，本地诊断明细用 `adjacent_coordinate: true` 标记，请对照原图复核。按 `check_group_terminals` 的提示核对图组、端号文字、设备清册和独立线号表。若出现 `group_terminal_unverified`，请先核查原始 DXF。这些结果均不授权改图，也不能确定线号、导通或实物线芯归属。

DWG 读取失败时，本机可能留下 `dwg-read/identity-check/bands.json`。它只统计在经校准的 X、Y 分区筛选中有一致响应的引用数，无法确认插入点或块定义。读取失败仍返回退出码 1。

## P3.75 (2026-12-29) · 核查设备引线的远端

运行 `/drawing --terminal-plan "sheet.dxf"` 或 `/drawing --terminal-review "sheet.dxf"`。若设备引线远端接触唯一一条同层正交线段，且两条线都明确指向同一线号标注，`terminal_followup.device_wire_contacts` 会统计这些远端。`wire_interior_contacts` 与 `wire_endpoint_contacts` 分别统计接触在另一条线段内部和端点的次数。多条引线可能接触同一条线。未显示计数时，接触情况仍未知。

按 `check_wire_contacts` 对照原图核查接触位置和接点符号。目前只核对模型空间水平引线与竖直 LINE，存在歧义、超出范围或原始记录未通过核验的接触会被省略。几何接触无法证明导通或实物线芯归属。该计划只提供复核任务。

部分 DWG 读取失败时，本机还可能保留 `dwg-read/identity-check/model-names.json`，把默认层块名核查扩至模型空间其他图层。零命中只适用于已校准的名称，未测名称及异常引用的块归属仍待核。

## P3.74 (2026-12-29) · 核对原始 DXF 的设备证据

运行 `/drawing --terminal-review "sheet.dxf"` 或 `/drawing --terminal-plan "sheet.dxf"` 时，系统会回查原始记录。读图程序可能在打开文件时把错挂的属性自动挂回设备。若块定义、属性归属或引线几何未通过核验，本次报告会撤下相关设备线索。看到 `terminal_followup.device_evidence_unverified` 为真时，先按 `check_device_source` 对照源图的块定义、属性归属和引线端点，重新导出后再诊断。即使没有多引线标记，计划仍为 `needs_evidence`，不能执行修改。

部分 DWG 读取失败后，本机可能保留 `dwg-read/identity-check/names.json`，记录块名正反筛选的统计结果。零命中仅适用于模型空间默认层已有对照且经过测试的名称，不能据此认定块丢失、整库读取成功或可以重试。

## P3.73 (2026-12-29) · 核对共用标注与同名线号

运行 `/drawing --terminal-plan "sheet.dxf"` 后，若发现设备端子至线号的显式引用，`terminal_followup` 会分别统计以下情况。

- `shared_wire_targets` 是被至少两条端子记录指向的线号标注实例数，`shared_wire_links` 是对应的记录条数。请按同一标注实例逐条复核线段和端子。
- `repeated_wire_labels` 是指向重名线号的记录条数。请分开核对不同标注实例。两项记录统计可能重叠，不能直接相加。
- 例如两条记录指向同一标注，且图内没有同名标注，三项依次为 1、2、0。规划只追加共用标注核查。即使两项核查都通过，仍需核对两端实测资料，计划不会因此获准写入。

## P3.72 (2026-12-28) · 设备端子与线号核对

在本机执行 `/drawing --terminal-plan "sheet.dxf"`。若设备端子、线段端点和线号块之间存在可核对的图内引用，交互消息会给出两项计数。即使没有多引线，也可出现这份待核清单。

- `terminal_followup.device_wire_links` 统计有显式线号指针、可见端子标注和唯一线段端点的记录。当前仅支持水平的 X4TERM01 和 X1TERM02 定位属性。定位属性值不能代替端子号。
- `repeated_wire_labels` 统计上述记录中指向同名线号的条数。同名不能证明同一线芯。请对照设备清册、两端端子和对应版本的实测通断表。计划保持 `needs_evidence`，不会生成可执行编辑。
- 既有 DWG 读取受阻时，私有目录 `dwg-read/identity-check/selection.json` 可保存按类型、图层和交集核对的结果。仅在可读对象正反对照齐全时采信相应筛选。无效引用即便通过筛选，仍不能确定目标块、位置或整图完整性。导入失败时请保留回执，勿自动重试。

## P3.71 (2026-12-28) · 渐宽笔画与修复复检

用 `/drawing --terminal-plan "sheet.dxf"` 核查引线接触。在安装了 AutoCAD 的 Windows 上，可以运行 `pnpm live-smoke --engineering "copy.dwg" --authorize-write --terminal-review` 复核新建副本。

- 可选字段 `terminal_followup.tapered_overlays` 统计需复核的接触点上有多少处同层渐宽笔画重合。请核对图例和设备清册。该观察不能确认设备身份或电气通断，接触点仍留在核查清单中。
- 独立核对未读引用时，Cader 可先在可读块上检验固定属性列表。本机 `dwg-read/identity-check/properties.json` 可记录未发现函数绑定或正常对象校验出错。跳过的属性仍未知，导入退出码仍为 1。
- [离线修复基准](../../benchmark/README.md#p371-大板图与-agent-复检)使用已有本机回执和确定性模型流，调用一次只读 Agent 工具。限定范围内的一致性结论需核对当前修复副本、撤销、独立对照及四态整图校样。该结果不授予编辑或签认权限。

## P3.70 (2026-12-28) · 逐项核对未读引用

在安装 AutoCAD 的 Windows 上，用新建副本执行一次本机复核。

```powershell
pnpm live-smoke --engineering "review.dwg" --authorize-write --terminal-review
```

- 导出在模型空间的 INSERT 处截断时，若只读审计已确认截断引用，且两种枚举的未读对象一一对应、数量为 2 至 64 并与无效引用数相同，本次复核可在另一份新副本上增加一次只读扫描。待查标识只取自本次审核。
- 退出码仍为 1。可选字段 `native_truncation.audited_references` 表示逐个与两种枚举匹配的无效引用数。数值为 5 表示确认了 5 个引用，无法据此还原几何或推算全部错误。任一轮证据不足时省略该数。详细记录仅存于本次运行的 `dwg-read/identity-check/`。不会自动重试、保存或修复。
- 空名块的 `block_index.members` 和 `types` 只统计直接成员，现支持 POINT。可选 `linked` 单列带属性的 INSERT 数、ATTRIB 数与 SEQEND 数。`linked.seqend_owner` 记录已核实的原始归属与内存加载归属差异。索引保持只读，真正空块和不支持的外部依赖仍可导致导入拒绝。

## P3.69 (2026-12-28) · 空名块的只读索引

普通导入、`--terminal-review` 和 `--terminal-plan` 会检查解析器可能跳过的空名块。交互示例为 `/drawing --terminal-plan "sheet.dxf"`。使用新的 DWG 工作副本时，在安装了 AutoCAD 的 Windows 上运行以下命令。

```powershell
pnpm live-smoke --engineering "sheet.dwg" --authorize-write --terminal-plan
```

- 当原始块表、首尾、对象标识、类型和归属均能核对时，系统可将单个未引用空名块的受支持成员纳入内存索引。原 DXF 逐字节保留。结果含 `sheets[0].route.block_index`，显示成员总数和各类型数量。该索引只读，`complete_database` 和 `write_authorized` 均为 `false`。
- 可在本机查看模型空间的多引线核查任务。该图的端子规划停在 `needs_evidence`，不提供可执行编辑。编辑、另存 DWG、网络验收和整图校样均受阻。请用同版原图核对图块名称、定义和引用关系。不能唯一核实或含不支持结构时，保留导入失败。
- 另有一类 DWG 的导出在实体段块引用处截断。单独运行 `--terminal-review` 后，失败目录下可能出现 `dwg-read/model-only/entity-identity.json`。它仅核对同一原生进程中的未读位置、截断尾对象和只读审计结果。审计错误总数、未读对象对数和已确认标识数应分开看。命令仍退出 1，不自动重试。

## P3.68 (2026-12-28) · 多引线核查任务与导出中断位置

在会话中执行 `/drawing --terminal-plan "sheet.dxf"` 查看修复前需核查的事项。若使用 DWG 副本，请在安装了 AutoCAD 的 Windows 上执行以下命令。

```powershell
pnpm live-smoke --engineering "sheet.dwg" --authorize-write --terminal-plan
```

- 成功运行 `--terminal-review` 或 `--terminal-plan` 后，多引线标记可在 `sheets[0].route.terminal_followup` 中触发核查清单。按提示检查路径中断处，用同版图例核对成对侧线，有设备线索时对照清册，再核对两端端子及实测通断表。补齐依据后重新诊断。状态为 `needs_evidence` 的规划没有可执行编辑。
- 本机 `terminal-review.json` 的 `lateral_pair.line_context` 仅检查圆周及圆内、直径与竖向路径附近的可见平面 LINE。出现 `review` 时需复核相关事件。即使显示 `observed` 或该项缺省，也不能认定周围无干涉。使用 `--explain` 时核查清单仍保留在本机。
- 单独执行 DWG `--terminal-review` 失败后，即使模型枚举未核实，也可能通过 `native_truncation` 定位到 BLOCKS 或 ENTITIES 内的 INSERT。导出中缺少块名和插入点，无法断定原图丢失字段。抽查计数涵盖各布局中的指定对象类型。详见当次 `dwg-read/truncation.json` 和可选的 `dwg-read/model-only/entity-slots.json`。两路枚举的不可读数不能相加或视为损坏对象数。命令仍退出 1，不自动重试或修复。
- 如果截断点之前的记录无法确定实体的物理属主，或连续子项链不完整，Cader 会省略 `native_truncation`。组 330 还可能指向反应器或带计数的 HATCH 边界来源。请保留本次导出和回执供复核。定位缺省时，块目标仍待核验。
- 对截断导出执行端子复核时，附加块探查须有已核实的前缀，且诊断回执及关联材料均未变化。块记录、布局关联或完整 INSERT 的目标名称有冲突时，可能只保留独立的模型空间观察。不能用反向引用补全中断 INSERT 的块名。请保留失败记录供核对。 若有受支持的完整 AUDIT 回显，审计模式、答复、逐条诊断及合计必须一致。存在冲突时不能据此确认块目标，请一并保留审计日志。
- 完整 DWG 读回时，Cader 会双向核对原生调查的核心实体类型与句柄，范围包括模型空间和所有图纸布局的直接成员，也包括非活动布局。漏报成员、将块内对象列为顶层等情况均不能通过。附属属性单独核对。两侧清单都为空，只能说明没有观察到直接核心实体。调查不含布局编号或几何，不能据此识别两个同型对象互换布局。保存结果不明时请保留本次运行记录先对账。

## P3.67 (2026-12-28) · DWG 读取失败时的局部诊断

在交互终端运行 `/drawing --terminal-review "sheet.dwg"`，或在 PowerShell 中执行以下命令。需要 Windows AutoCAD 和本次创建工作副本的权限。

```powershell
pnpm live-smoke --engineering "sheet.dwg" --authorize-write --terminal-review
```

DWG 整库导出截断时，命令仍以 1 退出，返回 `ENGINEERING_UNVERIFIED`、`ok: false`、`retry: false`。不要重复派发。仅在本次运行的来源、两路模型枚举和导出证据可核实时，才会附加 `native_failure`。交互终端会显示可核实的计数，即使指定 `--explain` 也不会把这次失败送给模型。

- `partial_model` 只确认模型主对象数 `model.main_entities` 和其中的核心对象数 `model.survey_core`。块引用仍待核。
- `partial_model_and_block_audit` 另有 `blocks`。查看 `invalid_reference_ids`、`unreadable_slots` 和按可读引用追踪的 `reachable_model_roots`、`reachable_paper_roots`。无效标识和不可读位置分别统计，不能相加或推算可见的缺失图形数。
- 本地详单在失败运行的 `dwg-read/model-only/summary.json`。证据不足时仅显示原失败。局部诊断不会生成修复计划、授予写权限或证明打印和签认。请核对同图号、同版的完好原件。
- 成功诊断时，`terminal-review.json` 的 `multi_stem_paths[].lateral_pair` 可记录重复出现的成对横向线段、同排支持数和可选的内部直径线 `diameter_line`。该字段只说明几何关系，不能据此认定设备、线芯或电气连通。

## P3.66 (2026-12-28) · 修复与撤销后的端子复检

在本次会话执行 `/drawing --apply-terminal-plan` 和 `/drawing --undo-terminal` 时，确认后自动复检。每次只创建一个工作副本，使用原生流程产生的复开读回，不调用在线模型。源图、编辑文件、端子标记、引线、端点侧和故障类型必须与已确认的规划一致。

批处理用 `--terminal-check` 配合 `--edits`。例中 `$edits` 是已经核对的 `terminal-edits.json` 工作区路径，`$copy` 和 `$undo` 分别来自同一次成功修复的输出和对应 `rollback.json`。每一行均为单独授权的一次操作。

```powershell
pnpm cader drawing --input "sheet.dxf" --permissions workspace-write --edits "$edits" --terminal-check
pnpm cader drawing --input "$copy" --permissions workspace-write --edits "$undo" --terminal-check
pnpm live-smoke --engineering "sheet.dwg" --authorize-write --edits "$edits" --terminal-check
```

- 本选项只允许一份 DXF 或 DWG 和完整的端子端点计划，不能同时规划、诊断、指定网表、另存、打印或使用其他图纸模式。单独的 `--edits` 沿用原流程。
- 在实机写入前，程序从受损状态重算全部 1 至 8 项候选，并核查禁写条件和模拟指纹。复读后检查接点对应、非目标对象及逆操作。撤销时还要重新识别原来那组故障。DXF 使用发布副本，DWG 使用新 DWG 的实际原生再导出。
- 查看 `sheets[0].route.terminal_check` 和同一运行的 `sheet-1/terminal-check.json`。`leads_restored` 表示原有候选均已对应到引线且没有剩余候选。`damage_reproduced` 表示撤销恢复了原候选集合。核对 `matched`、`candidates_before`、`candidates_after` 和 `unchanged_entities`。真实线芯、打印结果与工程签认仍需单独核查。
- 若报 `ENGINEERING_UNVERIFIED`，不要重复执行。检查 `failure.json`、`stderr.log` 及 `sheet-1/dwg-save` 内的派发、另存和读回凭证。最终复检失败时，原生副本可能已经生成。
- 多引线报告中的 `coincident_markers` 和 `stem_contacts` 用于复核重合圆、线段内部接触等几何冲突。没有独立依据时，设备线索不证明真实接线。

在端子规划和复检中，曲线包围范围或嵌套块与修复线段相交可能触发保守拒绝。

如果单独运行 `--terminal-review` 时 DWG 导出在块定义中截断，请检查失败运行的 `dwg-read/model-only/`。条件满足时，`block-observations.json` 记录块引用和受影响的模型实例。探查失败可见 `block-observation-failure.json`。这些文件仅供定位，命令仍返回失败。不要将局部索引或自动清理后的图当作完整源图。

## P3.65 (2026-12-28) · 规划和复核端子修复

交互终端输入 `规划端子修复 "图纸.dxf"`、`plan terminal repair "sheet.dxf"` 或 `/drawing --terminal-plan "图纸.dxf"`。规划完全在本机进行，不调用模型。与下方端子诊断使用相同的创建副本权限，须单独使用，不能加 `--explain` 或其他绘图模式。DXF 可离线运行，DWG 需要 Windows AutoCAD。

```powershell
pnpm cader drawing --input "sheet.dxf" --permissions workspace-write --terminal-plan
pnpm live-smoke --engineering "sheet.dwg" --authorize-write --terminal-plan
```

1. 打开 `runDirectory/sheet-1/terminal-plan.json` 查看 `tasks` 和 `blockers`。状态在 `sheets[0].route.terminal_plan`。即使命令正常退出，`needs_evidence` 也只提示下一步核查，不产生编辑文件。建筑轴网、共享横线、多条引线、图纸警告、缺失依据或模拟失败均阻断整批。没有候选也要对照独立记录。
2. `ready_for_review` 表示 1 至 8 项唯一候选在临时副本模拟通过，复读后接点对应、未修改对象及逆操作已核对。对照原图、设备端子与线芯记录，逐项检查同目录的 `terminal-review.json` 和 `terminal-edits.json`。报告未经签认，真实线芯仍须独立核实。
3. 核实后在同一会话输入 `/drawing --apply-terminal-plan`。即使使用 `workspace-write` 或 `full-access`，仍需单独确认。仅在新副本执行，复读后请继续做整图与电气验收。要生成撤销副本，输入 `/drawing --undo-terminal` 并另行确认。通用 `/undo` 不执行这项操作。
4. 每次派发消耗当前待办。新导入、切换工作区、清空或恢复会话后不能沿用。源图或编辑文件摘要不符时重新规划。结果未核实时，先查运行目录的回执和实际副本，禁止直接重试。

批处理使用现有 `--edits` 单独批准已复核的编辑文件，须自行核对文件摘要和目标。撤销时对本次输出使用它自己的 `rollback.json`，DXF 在 `sheet-1`，DWG 在 `sheet-1/dwg-save`。不要指向原件。

本机诊断文件新增 `grid_axes` 和 `multi_stem_paths`。前者保留整排建筑轴网的排除依据，后者记录同层引线和嵌套设备属性的几何线索，不能作为电气连接依据。仅 `--terminal-review` 在原生进程正常退出、二进制导出缺 ENDSEC 和 EOF 时，另取隔离副本交叉枚举模型空间。若成功，查看 `runDirectory/dwg-read/model-only/index.json`。原命令仍退出 1。该索引只含主对象类型、句柄和原始组码 10 位置线索，缺少完整几何、块定义、子实体和图纸空间，不能用于编辑。

## P3.64 (2026-12-28) · 只读端子诊断

在交互终端输入 `诊断端子 "图纸.dxf"` 或 `/drawing --terminal-review "图纸.dxf"`。英文形式为 `review terminals "sheet.dxf"`。一次只处理一份本地 DXF 或 DWG。仅在工作区创建私有快照和报告，原图保持不变。默认 ask 会先确认，read-only 和写入冻结时不能创建副本。DXF 可离线诊断，DWG 需要 Windows 上的 AutoCAD Core Console。

```powershell
pnpm cader drawing --input "sheet.dxf" --permissions workspace-write --terminal-review
pnpm live-smoke --engineering "sheet.dwg" --authorize-write --terminal-review
```

批处理 `drawing` 也接受 `full-access`。单独使用 `--terminal-review`，不要组合编辑、网表、修复、另存、页码、校样或小字选项。它不需要在线模型。若希望当前模型说明计数，可在**交互终端**使用 `/drawing --terminal-review --explain "图纸.dxf"`。这一步可能计费，只传本次诊断状态和七项计数，不附加文件名、路径、摘要哈希、标注、坐标或对话历史。解读回合禁用工具。解读失败仍保留本机报告。

查看 `runDirectory/sheet-1/terminal-review.json`，对应摘要在 `sheets[0].route.terminal_review`。依次核对端子排、接点、表内行、接地排、互引标注路径、引线候选和待核项。候选给出图元句柄、端点方向及依据，不包含编辑计划。完整报告可能含工程标注，请留在本机。

| 引线诊断状态 | 如何处理 |
|---|---|
| `review` | 有候选，逐项核对实体和端点 |
| `ambiguous` / `blocked` | 存在多解或触发保护条件，查看 `unresolved` |
| `no_proposal` | 没有引线提案。仍可能存在表格、孔位或未识别结构 |
| `unavailable` | 仅生成降级索引，诊断未执行 |

命令行退出 0 仅表示收到可核对的产物，仍须看状态。若导入或回执校验失败，查看运行目录的 `failure.json` 和 `stderr.log`。本功能只覆盖支持的模型空间几何，孔位、图内互引和无提案都不能证明真实芯号或整图正确。禁止把报告用作写入授权。普通 `/drawing` 保持原行为。

## P3.29 (2026-12-26) · 斜向小字检测与对话试写

在 Windows AutoCAD 2026 上，用 `pnpm live-smoke --chat-redraw <sheet.png> --authorize-write --local-only` 验证本机对话重绘。日常对话中授权重绘单张整页 PNG，DWG 复开回读通过且写权限仍有效时，Agent 会在本次任务的私有目录里尝试一次局部小字替换。试写本身不调用在线模型。省略 `--local-only` 时原有整页视觉验收仍可能发送原图和复开打印图并产生费用。

`text-trial-receipt.json` 记录结果。`ready` 表示可检查独立的 `text-trial/candidate.dxf`，`empty` 表示没有新增文字，`held` 或 `unavailable` 表示未通过或环境不具备条件。试写要求本地视觉依赖及固定版本的小字模型。超时或拒绝后不会重放 CAD 操作。几何预检通过的副本仍需逐字核对和独立试印，原 DXF 和已复开的 DWG 均保持不变。

密集说明区内的小角度斜排文字只供复核。对话中有斜向候选时查看 `text-trial/review-only.json`。使用 `drawing --small-text` 或 `--small-text-trial` 时，`route.small_text.candidates` 统计正交窗口，`oblique_candidates` 单列斜向窗口。详情在小字文件的 `oblique_rows` 中。两类窗口共用 960 个名额，试写时共用 1,440 个名额。候选数量不能当作确认文字数。

在对话试写中，符合条件的浅倾角说明还会在同一份私有文件中生成 `inclined_notes.checks`。按从零开始的 `index` 对应 `oblique_rows`。例如 `spaces_after_marker` 为 2 时，建议在行首序号和正文之间保留两个半角空格，为 0 时建议去掉空格，为 `null` 时无改动建议。`content_disagreement` 和 `identifier_disagreement` 提醒你检查两路读数中的文字和编号分歧。这一步复用现有灰度和二值读数，不增加 OCR 窗口，不向模型发送这些建议，也不修改 DXF 或 DWG。大倾角、超出复核尺寸或缺少对应记录时保留原观察。

若有需要核对的字形，`cader.inclined-notes.v2` 会在对应行的检查项中增加 `geometry`。看到 `double_chevron` 时，请对照同一条灰度原文中 `reference` 处的完整双角标，确认 `at` 处的 `<` 是否少读了一个。两个位置都按 Unicode 码点从零计数。看到 `left_bar` 时，请核对开头的汉字是否由竖线误读而来。此时 `at` 为 0，`reference` 指向 `oblique_rows` 中余下文字相同的另一条观察。修改前请查看原图。这些标记不会改写原读数、添加文字或删除线条。只有排版复核时仍使用 v1。

v2 的可选 `triplet` 标记提示同图三处短标注的一个汉字存在分歧。例如 `{"at":1,"literal":4,"bar":8}` 表示对照当前行和 `oblique_rows[4]` 的第 2 个字，再检查 `oblique_rows[8]` 中疑似竖线之后的第 2 个字。请在原图上逐处核对。三个区域的字形相似也可能读错，系统不会用多数意见替换原文。该检查复用裁片，不增加 OCR 次数。旧记录可能没有此标记。

当 `geometry.reason` 为 `dash_dot` 时，请放大两行末尾及其上下区域，查看冒号是否来自同一条竖向点划线。两条检查中的 `reference` 互指对方的 `oblique_rows` 索引，`at` 指各自灰度原文末尾的冒号。例如第 3 行的 `reference` 为 6 时，应同时查看索引 2 和 6 的原图区域。编号分歧仍需另行核对。该提示不增加 OCR 次数，不会删除标点、修改编号或擦除线条。

当 `geometry.reason` 为 `han_glyph` 时，请对照同页两条中文长行的同一字位。例如 `at` 为 5、`reference` 为 2 时，查看当前行和 `oblique_rows[2]` 灰度原文中的第 6 个字，并核对两处图像。参照行的字形更吻合，但两行也可能本来就使用不同的字。该提示只使用原有读数和本机 8 个已校准版本的 Windows 字体文件。缺少对应版本或证据冲突时不提示。不增加 OCR 次数，不改写文字，含编号的行不参与。

可选的 `identifier_review` 提示两段相近说明里有一处字母与数字需要核对。例如 `at` 为 12、`peer` 为 3 时，查看当前行灰度原文的第 13 个字，再按 `inclined_notes.checks[3].identifier_review.at` 查找 `oblique_rows[3]` 灰度原文里的对应字位。两处均按原文的 Unicode 码点从零计数，先前的标点建议不计入，两个位置可能不同。请分别核对两处原图，设备编号本来就可能不同。此项只在本机定位分歧，不指定正确值，不增加 OCR 调用，不修改任何编号。

当出现 `leader_review` 时，请核对短标注的第一个字符。接入横线的斜笔画可能被读成标点或数字。`at` 固定为 0。例如 `first` 为 2、`second` 为 5 时，对照原图查看 `oblique_rows[2]` 和 `oblique_rows[5]` 的对应区域。这两处有相同的正文，当前标注仍可能确实带有前缀。`protected` 为 `true` 表示首位是受保护的数字，需要人工核实。此项不删字，不建议替换值，也不增加 OCR 调用。

如还有空余名额，会补查实际墨迹高度为 20–21 像素的区域，上限 96 个。工程摘要的 `tall_candidates` 和对话回执的 `review_only.tall` 单列计数，详情见 `tall_rows`。这些补充候选不进入试写，也不占用原有正交窗口的名额。

剩余名额还可用于复核疑似断开的编号、跨方向数字及同图重复短码。稀疏页面有明显倾斜长线时，系统在长线附近校正约 5°–20° 的局部图块，分离导线后复读中文短标签。结果仅供检查，主识别列表不变。适合先用 `pnpm cader drawing --input "sheet.png" --permissions workspace-write --small-text` 查看。

| 本机结果 | 工程摘要字段 | 详细记录 |
| --- | --- | --- |
| 编号复核 | `code_candidates` | `code_rows`，拆分建议的 `covered` 指向原正交队列的零起始序号 |
| 重复短码 | `repeat_candidates` | `repeat_rows`，检查原图两侧是否还有相邻字符 |
| 宽字距中文 | `spaced_candidates` | `spaced_rows` 保留两路读数，`proposal` 是含推测空格的建议，`fragments` 指向正交窗口 |
| 局部倾斜中文 | 计入 `oblique_candidates` | `oblique_rows` 中的 `steep_local` |
| 总尝试数 | `review_attempts` | 包含尝试后舍弃的窗口，不能按保留数量推算剩余名额 |

编号和短码各最多尝试 192 个窗口，较大角度的复核最多使用 20 个图块和 104 个窗口，仍受共用上限限制。有新增复核结果时，聊天回执中的 `review_only.code` 和 `review_only.repeat` 记录数量，不会增加 `added`。复核提示保留在本机聊天记录中，后续发送给模型的对话历史及 `/compact` 摘要请求会略去这一行。旧回执可缺少新增字段。

宽字距复核最多用剩余的 96 个名额。它从同页至少三个不同的紧排中文词估算每字占宽，检查水平及 90° 标注。请对照 `pitch`（像素）、`witnesses`（校准词数）和原图确认分隔位置。空白也可能来自字宽、不同实体或表格列。聊天回执的 `review_only.spaced` 只统计复核建议，试写不采用这些推测的空格或合并结果。

对话重绘后，可在本次工作目录的 `native/content.json` 核对 `stroke_check`。新版 `weight-gray-v2` 对原本字形证据不足、仅靠粗笔画拟合恢复支持的文字，额外复读原图灰度紧框及外扩两像素的区域。两次读数都支持时才恢复该项。高置信异文会标为 `conflict`，不会把替代读数自动写进 DWG。旧记录保留原判定。

## P3.28 (2026-12-26) · 局部试印时冻结原有排版

对话重绘仅在原图和复开打印图均支持同一读数、字形复核仍存疑或疑似截断时，追加笔画粗细和近形字竞争检查。私有 `content.json` 记录 `stroke_check=weight-contrast-v1`。原图与打印图读数冲突时继续待审。

对于已准备的研究批次，运行 `pnpm live-smoke --sheet-series <trial/final> --inputs <trial/inputs> --authorize-write`。本机 Python 函数 `cader_mcp.frozen_render.stage` 用核验过的基线和独立检查过的局部副本准备输入及对应的 `<id>.freeze.json`。两份来源目录都需要保留在 `.cader/runs/`。执行器会重查绑定、沿用复开后的原有文字参数与打印窗口、跳过全图排版修正，并在新 DWG 上复开回读。零改动对照无需局部副本。没有冻结文件的常规批次沿用原有排版流程。

先用 `frozen_render.inspect_trial` 比较复开图，再独立核对文字内容。CAD 命令运行成功不代表打印通过或允许交付。含 270° MTEXT 的字体试验只写工作副本。圆头预览告警允许单独诊断试印，仍拦截自动验收。

## P3.27 (2026-12-25) · 小字多模型仲裁与局部矢量试写

原有的 `--small-text-trial` 现在会对最多 384 个符合条件的分歧或低分窗口补充本地识别。两个新裁片用于复核同一识别器的稳定性，另用单字、整行模型、实际 AutoCAD 打印训练的独立字形分类器和相邻笔画核对内容。低分同读的纯数字需要专项模型支持。此选项不会向外部服务发送裁片。

`route.small_text_trial.arbitration` 分别给出建议数 `suggested`、可进入几何检查的数量 `eligible` 和实际进入实验图的数量 `inserted`。这三项只计仲裁分支，`added` 是所有分支合计。私有目录下的 `small-text-trial/B<像素摘要前12位>.receipt.json` 以从 0 起算的窗口序号记录建议内容及逐窗结论，文件摘要是 `receipt_sha256`。建议仍可能因导线、字体或笔画归属问题被拦截。使用前须复核。

整图对话重绘对两次 OCR 均支持的文字增加本地字形复核 `print-pair-v1`。字形证据不足可能使正确文字也被降为待复核。旧版回执仍可检查，不能据此通过新版质量验收。实验 DXF 中的候选不会自动合并到对话 DWG。

```powershell
pnpm cader drawing --input "sheet.png" --permissions workspace-write --small-text-trial
pnpm live-smoke --engineering "sheet.jpg" --authorize-write --small-text-trial
```

此选项只接受 PNG、JPG、JPEG，自动包含下节的小字复核，每图最多 1,440 个窗口。原有 `--small-text` 单独使用时仍为 960 个窗口。除本机 OCR 和排序器外，试写还需 `.cader/skills/cad-small-text/single.bin`，由 `small_replay.py` 中的固定摘要校验。模型缺失或摘要不符会停止。试写会增加本机分析、绘图与复开时间。

试写仅替换 Cader 的 `TEXT_HINT` 和 `OUTLINES` 层中可归属给候选文字的完整笔画。其余实体保留原句柄和原始字节。遇到共享笔画、受保护的引线或归属不明的区域会跳过。新增复核候选须有逐字拟合、重复文字或本机识别模型的佐证。复开时核对编辑记录、原有实体、导线、固定端口连接，以及文字框外扩 2 像素以外的矢量变化。

试写会先沿基线检查文字是否可能被截断，再用本机字符、序列识别和重复字形证据复核。即使两次 OCR 都支持同一读数，仍可能因为它只是长编号的一部分而保留原笔画。额外模型不可用时跳过缺乏证据的补入项。`content_review_required` 为真，表示需独立复核文字。

标准结果始终是 `runDirectory/sheet-1/drawing.dxf`，另存 DWG 也仅使用该标准结果。额外试写保留在本机独立子目录。查看 `manifest.json` 中的 `sheets[0].route.small_text_trial`。

整图对话重绘和 `live-smoke --chat-redraw` 在真实 DWG 复开后，对比输入图和复开打印图中的同位置文字。结果在 `native/content.json` 中按文字序号记录，`receipt.content` 汇总支持、冲突、疑似截断及未确认数量。最多处理前 1,800 个文字框，其余计入未确认。证据缺失、没有可复读文字或任一项未获支持，都会阻止质量通过。两图复读一致仍可能同错。此项只做检查，不会自动删除或修改文字，也不会自动采用隔离试写候选。

- `candidate` 表示新增文字通过离线复开、既有实体和连线检查。`file` 给出相对于 `runDirectory` 的实验 DXF 路径，`sha256` 绑定该文件，`verification_sha256` 绑定 `small-text-trial/verification.json`。
- `empty` 表示未新增文字。`rejected` 表示检查不通过。两者都不提供候选文件链接。运行中断或摘要不符时整个命令可能返回 `ENGINEERING_UNVERIFIED`。

`added` 是实验新增条数。`ok` 只表示流程成功。`delivery` 和 `printed` 都为假，试写未经真实打印、文字真值或外部工程网表验收，须复核后另行处理。所有读数、试写和核验记录都应留在本机。

## P3.23 (2026-12-25) · 图片小字复核

```powershell
pnpm cader drawing --input "sheet.png" --permissions workspace-write --small-text
pnpm live-smoke --engineering "sheet.png" --authorize-write --small-text
```

在仓库根目录使用下节 Python 环境。此可选项只接受 PNG、JPG、JPEG，要求本地已配置 OCR 权重及 `.cader/skills/cad-small-text/ranker.json`。排名模型来自[本地训练](../development/2026-12-25-p323.md)，本机已安装，仓库不分发。缺失或与 `small_review.py` 固定的 SHA-256 不符时停止。省略该选项可使用原有绘图流程。每图额外处理最多 960 个窗口，对密集图耗时会增加。

在返回的 `runDirectory` 打开 `small-text.json`。结果含原始文件和标准化 PNG 摘要、左上原点的左闭右开像素框、方向、估计字符框、二值和灰度读数。同图建议 `adaptation.readings` 按 `rows` 的顺序排列。`route.small_text` 提供文件名、摘要及窗口数。`review_only` 表示该步骤只输出复核证据，保留原有 CAD 重建结果。文件可能含有工程原文，请留在本机。

下节 `--network` 的 JSON 可增加 `"reference_attribute":"REFDES"`，用位号组成端口名，如 `"R1:p"`。属性标签匹配忽略大小写，每个受检 INSERT 需有唯一的同名属性，位号非空、唯一并与预期精确匹配。字段或歧义会阻止通过。省略时按句柄匹配。

## P3.63 (2026-12-28) · 旧版 DWG 打印复验

源图为 AC1015 且非空 `--edits` 计划全部为端点修改时，原生写入保留 DWG 2000 格式。输出版本变化会导致验证失败。其他计划沿用 DWG 2018 另存路径。例如先运行 `pnpm live-smoke --engineering <copy.dwg> --authorize-write --edits <plan.json>`，再对原图和重开的副本分别运行 `pnpm live-smoke --engineering <reopened.dwg> --authorize-write --proof-window X1,Y1,X2,Y2 --proof-monochrome`，两次使用相同窗口。请逐项核对打印差异与计划修改。保留版本不能单独证明打印一致或电气正确。

## P3.60 (2026-12-28) · 保留源块属性标志

`live-smoke --engineering` 导出副本时，若 DXF 写出器仅清除了源 BLOCK 的属性定义标志位，Cader 会保留其原值。复读仍检查完整指纹，差异未消除就停止导出。端子规划和只读诊断共用[核对规则](../../benchmark/README.md)，两种报告均不授予写入权限。

## P3.50 (2026-12-27) · 跨工程设备核对和多故障修复

先用独立的设计网表检查原生 DXF 或 DWG。网表必须绑定本次输入摘要。电气参考中的 `expected_nets` 给出应当相通的各组端口。不可用待检图纸推断出的接线自证正确。可用 [自建样图和符号库](../../benchmark/README.md) 复现。

```powershell
uv run --project cader-mcp --locked --group corpus python benchmark/make_repair_demo.py .cader/runs/dual-new
$d = ".cader/runs/dual-new"
pnpm cader drawing --input "$d/multiple.dxf" --network "$d/multiple-equipment.json" --permissions workspace-write
pnpm cader drawing --input "$d/multiple.dxf" --network "$d/multiple-equipment.json" --repair-multiple 7 --permissions workspace-write
pnpm cader drawing --input "$d/same-net.dxf" --network "$d/same-net-equipment.json" --repair-multiple 7 --permissions workspace-write
pnpm cader drawing --input "$d/joint.dxf" --network "$d/joint.json" --repair-multiple 7 --permissions workspace-write
pnpm cader drawing --input "$d/three-arm.dxf" --network "$d/three-arm.json" --repair-multiple 7 --permissions workspace-write
pnpm cader drawing --input "$d/routed.dxf" --network "$d/routed.json" --repair-multiple 7 --permissions workspace-write
pnpm cader drawing --input "$d/routed-mixed.dxf" --network "$d/routed-mixed.json" --repair-multiple 7 --permissions workspace-write
pnpm cader drawing --input "$d/mixed.dxf" --network "$d/mixed.json" --repair-multiple 7 --permissions workspace-write
pnpm cader drawing --input "$d/chains.dxf" --network "$d/chains.json" --repair-multiple 7 --permissions workspace-write
pnpm cader drawing --input "$d/fork.dxf" --network "$d/fork.json" --repair-multiple 7 --permissions workspace-write
pnpm live-smoke --engineering "faults.dwg" --authorize-write --network faults.json --repair-multiple 7
```

第一条绘图命令预期退出 1，复核 `runDirectory/sheet-1/network-failure.json`。其中 `issues` 给出具体问题。`fault_groups` 按完整网络分组，`net` 与 `nets` 的序号从 0 开始，对应 `expected_nets`。`split_net` 表示需要接通的端口仍然分离，`merged_nets` 表示不同网络被接通，`unresolved_net` 含无法判定的端口。一个故障可能造成多对连接缺失。

`--repair-multiple` 允许在新副本整批延伸 2 至 8 个独立端点，按全图编辑数计。同网分支可垂直接回同一条完好干线。还支持 `joint` 样图中的三端口网络。两条来自不同设备的孤立直线须能沿不同的水平或垂直方向无阻挡地接回第三个设备的唯一空闲引脚，且 `junctions` 中有重合的接点。`three-arm` 示例中，三条直线各自连接一台独立设备，沿三个不同方向接回同一个无引脚接点。网表必须声明该点，模型空间须有唯一可见的同心圆标记，半径大于容差且小于最短缺口。回执中的 `junction` 会记录圆的句柄和接点坐标。三处均通过核验后才恢复 19 对连接。`routed` 样例的一条引线由五根直线组成。两种接点修复都允许从单个物理端口沿同平面、无分叉的正交直线逐段追踪。多段引线的 `arm_handles` 按追踪顺序记录句柄。只允许延伸末段，四分之一的限长按末段计算。出现折返、回环、接触歧义或中途断线时整批拒绝。使用 `--repair-multiple` 时，两端子网络也可以由连续正交 LINE 组成。多段路径的 `terminal` 记录包含 `arm_handles`。两个实物引脚均须朝向相邻线段，仅允许沿末段直线补至悬空引脚，沿用相同缺口上限。`routed-mixed` 样例包含三个网络的六处缺口。单故障模式 `--repair-terminal` 仍要求单根直线。`same-net` 示例用两次编辑补回 9 对连接。每个断口的延伸上限为指定图纸单位数与现有线长四分之一中的较小值。只允许完整的单层具名网表。与其他修复模式、`--edits` 和 `--proof-window` 互斥。不能消除全部问题、误接、交叉延伸、链式修复、同网干线不唯一或证据不足时整批拒绝。若已完成诊断，可检查运行目录的 `network-diagnostic.json`。`mixed` 示例应退出 1 且不生成修改图。`merged_nets` 中的 `split_members` 列出同时存在断线的网络，`contact_evidence` 按直接端口证据记录单根导线冲突（`wire`）、跨网接触点（`contact`）和连接不同网络的桥线（`bridge`）。`chains` 示例应退出 1。它包含两条分别经过 2 根和 3 根无直接端口标识导线的跨网路径。`chain` 中的 `wires` 按遍历顺序列出句柄，`contacts` 标明两端接触点及对应的网络序号，`via` 记录中间接点。无标记的内部交叉不建立连接。`fork` 示例应退出 1，报告独立桥线、三网分叉与断线。仅当三条支路从同一 `point` 沿导线端点分别连至三个不同的已知网络时生成 `fork`。每个 `arms` 条目按从中心向外的顺序列出 `wires`、`via` 和唯一的终点 `contact`。悬空、中途搭接、再次分叉、环路或缺少端口依据时可能无法给出此证据。不能按列表长度推断真实故障数或自动删线。成功时 `sheet-1/multiple-repair.json` 保留改前、各项决策、编辑和模拟结果，`gap` 为最大位移。复开后核对整图。使用对应版本的 `rollback.json` 整批撤销，DWG 使用 `sheet-1/dwg-save/rollback.json`。实机异常先对账。

可在网表 JSON 中加入 `equipment`，提供目标工程族 `family`、位号到预期类别的完整映射 `expected` 和来自其他资料族的轮廓清单 `prototypes`。每个原型含 `family`、`category` 和 `outline`。用独立复核的符号库和分类制作清单，方法见上述样图。相同工程族不计入支持。程序依赖提供者如实划分来源，不能自动证明两份资料独立。实例轮廓未匹配、仅定义匹配（`definition_only`）、冲突及类别不符均阻止验收和修复。成功时见 `sheet-1/model.json` 的 `verification.network.equipment`。省略此字段不核验设备类别。类别匹配不能证明型号、接线要求或整图工程合格。

## P3.40 (2026-12-26) · 为指定 DWG 窗口出 A3 校样

在 Windows AutoCAD 2026 和 corpus 环境中，按世界坐标输入模型空间左下角和右上角。先检查原生数据库和可选网表，再用相同摘要的新工作副本打印。示例使用自建 A3 样图的窗口。

```powershell
pnpm cader drawing --input "before.dwg" --permissions workspace-write --proof-window 0,0,420,297
pnpm live-smoke --engineering "fixed.dwg" --authorize-write --network fixed.json --proof-window 0,0,420,297 --proof-monochrome
```

- `--proof-window X1,Y1,X2,Y2` 只接受 DWG。四个十进制坐标以英文逗号分隔，不含空格，每项最多 6 位小数，绝对值不超过 10 亿。要求 X2 > X1 且 Y2 > Y1。禁止同时编辑、自动修复或 `--save-dwg`。请先保存修复结果，再对其单独出图。若要核验网络，JSON 必须绑定当前 DWG。
- 使用 `DWG To PDF.pc3`，按窗口方向选择横向或纵向 A3，保留线宽、居中适配纸幅。默认按图元颜色出图。`--proof-monochrome` 需要 CTB 模式和本机 `monochrome.ctb`。不改原图或其页面设置，不能据此推断指定比例、布局或现场打印机输出。
- 在 `runDirectory` 打开 `dwg-proof/proof.pdf`。清单 `plot` 给出原图及 PDF 摘要、窗口、纸幅、黑白选项和 `review_only`。检查单页、方向、纸幅、非空，并对黑白校样抽查栅格颜色。缺少证据时停止。仍需核验内容、文字和接线，`engineering_verified` 保持为假。

## P3.37 (2026-12-26) · 修复一条设备直连线

```powershell
pnpm cader drawing --input "pins.dxf" --network pins.json --repair-terminal 0.5 --permissions workspace-write
pnpm live-smoke --engineering "pins.dwg" --authorize-write --network pins.json --repair-terminal 0.5
```

`--repair-terminal` 接受正的有限距离上限，单位与图纸相同。按下一节准备绑定输入摘要的单层网表。若两个 LOAD 块的 REF 属性为 X1 和 X2，且各有一根引脚结束于块基点，可用以下格式。

```json
{"sha256":"<输入文件 SHA-256 小写十六进制>","wire_layers":["WIRE"],"reference_attribute":"REF","block_ports":{"LOAD":{"p":[0,0,0]}},"expected_nets":[["X1:p","X2:p"]]}
```

仅处理一根孤立直导线，要求一端接在具名端口，另一端沿原方向正对不同设备的空闲端口，恰缺这对连接。两个块内都需有方向相对、唯一可核对的引脚末端。支持 LINE 和无圆弧的开放 LWPOLYLINE。多段线按端点旁的第一段判断朝向，内部顶点重合、闭合或零长度引脚拒绝自动修改。拒绝偏轴、异面、绕过障碍、超出线长四分之一或图块范围不明确的延伸。不得与 `--repair-branch` 或 `--edits` 同用。网表、写权限、复开和撤销规则与分支模式相同。检查结果中的 `terminal_repair` 和私有 `sheet-1/terminal-repair.json`，整图仍需另行验收。

## P3.36 (2026-12-26) · 核对图块端点

整页重绘只在原图和去除图块后的线路都能证明线段连续时，对齐有唯一对应关系的端口与外线。修正记录在私有 `engine/final/*.semantic.json` 中，`aligned_endpoints` 表示重开 DXF 后确认重合的修正端点数，不包含未调整端点。请另查打印缺口、位号和实际电气网表。

## P3.35 (2026-12-26) · 图像中的端口和交点

整图重绘会核对空心矩形的两端、圆形轮廓、粗线中心和实心接点。无点十字交叉保留为待确认，不据此合并两条支路。设备位置和端口来自图像观察，不能确认设备类别或设计意图。请分别核对端口连接、可编辑实体和复开打印，留意器件引线处的细小缺口。

## P3.34 (2026-12-26) · 按位号网表修复一处断开的垂直分支

```powershell
pnpm cader drawing --input "sheet.dxf" --network nets.json --repair-branch 0.5 --permissions workspace-write
pnpm live-smoke --engineering "sheet.dwg" --authorize-write --network nets.json --repair-branch 0.5
```

`--repair-branch` 的值是沿原直线延伸的距离上限，采用图纸单位，必须为正有限数。延伸还受当前线长四分之一的限制。仅限原生 DXF 或 DWG，要求 `--network`，与 `--edits` 互斥。DXF 加 `--save-dwg` 可另存 DWG。网表必须根据独立设计要求填写，绑定本次输入文件的 SHA-256。下例适用于三个 PIN 块，REF 属性分别为 A、B、C，端口在块基点。换用其他输入时需重新核对摘要、图层、块和预期接线。重复 JSON 字段会被拒绝。

```json
{"sha256":"<输入文件 SHA-256 小写十六进制>","wire_layers":["WIRE"],"reference_attribute":"REF","block_ports":{"PIN":{"p":[0,0,0]}},"expected_nets":[["A:p","B:p","C:p"]],"tolerance":0.000001}
```

只处理一个导线层，容差上限为 0.00001。必须只有一个开路线端、有缺失连接且无误接。固定端需对应唯一具名端口，另一端沿线延伸只能到达一条垂直主干的段内。歧义、已接通、多个错误或试修后未通过网表时停止。程序只检查声明的导线层和端口，无法证明其他图层、器件选型或额定值正确。

成功时 `branch_repair.gap` 与 `missed_pairs` 分别记录延伸距离和修复前缺失的端口对数。私有 `sheet-1/branch-repair.json` 保存输入与网表摘要、原始检查、单项补丁和试修结果。实际副本复开后重新验证。DWG 的复核记录见 `network-reopened.json`。按下节回滚，恢复到断线状态时不要把修复目标网表当作回滚验收依据。整图仍标记 `engineering_verified=false`。

## P3.22 (2026-12-25) · 解析原图与编辑副本

已有 DXF 或 DWG 时优先提供原件。仓库根目录用 `uv sync --project cader-mcp --locked --group corpus --extra vision` 准备 Python 环境。下列命令在本机处理，没有付费模型请求。DWG 读写和 `--save-dwg` 会启动 Windows AutoCAD 2026 Core Console，只应使用可信文件。输入为单个本地常规文件，最大 256 MiB，扩展名与文件头必须一致。

```powershell
pnpm cader drawing --input "sheet.dxf" --permissions workspace-write
pnpm cader drawing --input "sheet.pdf" --page 2 --permissions workspace-write
pnpm cader drawing --input "sheet.dxf" --edits plan.json --network nets.json --permissions workspace-write
pnpm live-smoke --engineering "sheet.dwg" --authorize-write --edits plan.json
```

`drawing` 必须显式选 `workspace-write` 或 `full-access`。实机核验入口用 `live-smoke --engineering <文件> --authorize-write`。两者均支持可选项 `--edits`、`--network`、`--repair-branch`、`--page` 和 `--save-dwg`。对话中可输入 `/drawing "sheet.dxf"` 或 `解析图纸 "sheet.dxf"` 新建副本。默认 ask 先确认，只读模式和冻结工作区拒绝。此入口不在当前 AutoCAD 文档中打开或覆盖原件，`/open` 继续用于原有引用流程。

- DXF 直接读库，无修改时逐字节复制。DWG 从隔离副本导出数据库，附加属性与块内实体保留句柄关联。编辑 DWG 会自动另存并复开。其他输入加 `--save-dwg` 才额外生成 DWG。AutoCAD 打开 DWG 后才能检查其外部依赖，含活动外参的导出会停止。
- 另存 DWG 后，复开时按句柄核对 `SOLID`、`TRACE`、`3DFACE` 存储顺序中的四个顶点，包括纸空间与块定义。另查前两类的厚度及三维面的隐藏边。缺少坐标或变化超过现有数值容差时停止验收。此时副本可能已经落盘，请保留输出和派发记录，先对账再决定是否重新保存。外观和填充效果仍须单独检查。
- 矢量 PDF 提取文字、线和曲线。混合页对嵌图区域调用本机 OCR 并遮挡已读文字。轮廓字保留线条，识别建议单独存放。扫描页、PNG 和 JPG/JPEG 走像素重建。PDF 默认处理全部页，超过 50 页用从 1 开始的 `--page` 指定单页。图纸毫米与像素都不代表实际工程尺寸。字体替代、重叠内容、填充和纸面比例需要复核。
- 查看返回的 `runDirectory`。成功时 `manifest.json` 绑定源摘要与每页文件摘要。`sheet-N/model.json` 的 `drawing.entities` 含 `handle`、`type`、`layer`、`geometry`、`editable` 等字段。每页有 `drawing.dxf`，另存的 DWG 在 `dwg-save/result.dwg`。图片或 PDF 要继续编辑时，以上一步的 DXF 为新输入，绑定 `backing.sha256`。模糊处查 `route.review` 和 `route.warnings`，不自动上传视觉服务。

编辑和网表文件均为工作区内 UTF-8 JSON，只用于 DXF/DWG。下例的摘要、句柄、原文及坐标须从当前输入的索引替换。每个句柄只允许一个操作。新文字为简单纯文本。平移按当前 `anchor` 和同单位增量执行。锁定层、复杂格式、块定义内文字、未确认旧值及不支持的操作会拒绝。旧式 AC1015 箭头缺块时，简单 TEXT、ATTRIB 及短单行纯文本 MTEXT 可尝试原始组码替换。MTEXT 新旧值按原编码均须短于 250 字节，仅一条组码 1，无组码 3、分栏或格式。

```json
{"sha256":"源文件的64位小写摘要","edits":[{"handle":"3A","expected":"QF-1","text":"QF-2"},{"handle":"40","expected":[10,20,0],"move":[2,0,0]}]}
```

`move` 作用于 INSERT 时会同步移动该实例的附加属性。要单独改一条属性的内容，请用该 ATTRIB 的句柄和 `text`。同批不能再改父实例。对 `editable` 含 `endpoint` 的 LINE 或水平面内无弧开放 LWPOLYLINE，复制索引的 `endpoints` 作为 `expected`，用 WCS 绝对坐标指定 `start` 或 `end` 其中一端。省略 Z 表示 0，多段线必须保留原标高。

```json
{"sha256":"源文件的64位小写摘要","edits":[{"handle":"51","expected":[[0,0,0],[8,0,0]],"endpoint":{"end":[10,0,0]}}]}
```

编辑会核对未选实体并在复读的 DXF 上试做逆操作。无法精确恢复实体指纹时会拒绝，包括部分有浮点舍入的平移。完成后在 `sheet-1/model.json` 查看 `verification.revision`，在同目录获取含原值的私有 `rollback.json`。下例将 `RUN` 换成成功编辑返回的 `runDirectory`，以那次的 DXF 为输入，生成另一份恢复副本。

```sh
pnpm cader drawing --input "RUN/sheet-1/drawing.dxf" --edits "RUN/sheet-1/rollback.json" --permissions workspace-write
```

回滚会校验输入文件摘要和恢复后的实体指纹，成功时 `verification.revision.rollback_verified` 为真。校验范围是规范化的 DXF 实体和索引表项，文件字节、DWG 和打印效果另行验收。端点编辑可能改变连接关系。若要验证连接，编辑和回滚各自提供绑定当次输入摘要的 `--network`。[实测与限制](../development/2026-12-25-p325-edit.md)

P3.26 用二进制 DXFOUT 建立 DWG 索引并复开核验。此前十进制导出的坐标末位可能有差异，使用旧计划前请重新读取索引并核对预期原值。

在 `--edits` 接收 DWG 时，按句柄直接修改新建的二进制工作副本。要恢复为另一份 DWG，请使用已验收的 `result.dwg` 和它旁边的逆计划。DXF 投影另有一份专属的逆计划。两者绑定的文件摘要不同。

```sh
pnpm live-smoke --engineering "RUN/sheet-1/dwg-save/result.dwg" --authorize-write --edits "RUN/sheet-1/dwg-save/rollback.json"
```

在 `sheet-1/model.json` 的 `verification.dwg_revision` 查看记录，回滚后确认 `rollback_verified` 为真。校验依据是复开后 AutoCAD 导出的实体与索引表项，包括未选对象。原始 DWG 保留不动。简单 MTEXT 换字要求新旧内容分别短于 250 个 UTF-8 字节。代理实体、OLE 数据或坐标发生意外变化都会阻止验收。此时保留原件，核对回执后再决定是否继续写入。[DWG 实测与限制](../development/2026-12-25-p326-dwg.md)

可选独立网表以块基点为端口偏移原点，按插入句柄和端口名分组。仅核对模型空间指定图层的 LINE 与无弧开放 LWPOLYLINE。端点接触、T 接连通，内部交叉仅按显式 WCS 结点连通。未知插入、悬空或漏接误接都会阻止通过。

```json
{"sha256":"源文件的64位小写摘要","wire_layers":["WIRE"],"block_ports":{"T":{"p":[0,0]}},"expected_nets":[["31:p","33:p"]],"junctions":[]}
```

成功退出为 0。无效参数或未授权返回非零。`ENGINEERING_UNVERIFIED` 时检查私有目录的 `stderr.log`、`failure.json` 和已有回执。有网络差异时查 `sheet-N/network-failure.json` 或 `network-reopened.json`。不要将残留文件直接交付或重复执行未确认的写入。`network_passed: null` 表示未提供网表。`engineering_verified: false` 表示尚未验收完整工程。[验证与限制](../development/2026-12-25-p322.md)

## P3.21 (2026-12-25) · 逐字排版与复开验收

对话重绘、`--vector-redraw` 和 `--sheet-series` 复用同一个本机批次执行器，授权方式保持不变。先用列位置、重复编号和同格留白复核工程锚点。查看私有 `*.text.json` 的 `alignment`。原生打印阶段在有本地字体度量时最多选择 320 个互不相交的区域，增加一次基准试印和最多十次候选试印。下面 P3.20 的六次上限已更新。

居中文字按可分离的字形估计字宽、字距及笔画差异。小字要求四周有留白，必要时纳入浅灰边缘。获选段落在 `native/typeset.json` 中记录逐字的 `runs`（宽度系数和字距系数）、`family`（本机候选字体编号）。有 `bottom: true` 时沿用原左基线定位点作为 MTEXT 左下附着点，其他获选段落使用中部附着。两者都保留试印前的正文与工程定位点。清除行内格式或换机缺字体时外观可能变化。

请检查 `native/report.json` 中 `local_verified`。排版替换要逐窗对照复开打印，且选区外无像素变化。Agent 的 `verification.json` 单列视觉模型判断及 `quality_accepted`。仅凭成功保存或局部通过不能确认电气连接和整图质量。参见[实机记录](../development/2026-12-25-p321.md)。

## P3.20 (2026-12-24) · 原生文字排版补偿

本地重绘会对封闭格内的单数字和编号补做字形检查，并从灰度图中分离模糊文字。低清补写需至少 8 条近似同字高、跨行列的独立候选通过复读。查看私有 `*.text.json` 中的 `recovery.residual_writeback` 和 `recovery.lowres_writeback`。

在已授权的 `--vector-redraw` 和 `--sheet-series` 实机任务中，具备适用本地字体度量的语义批次可能在 P3.19 之后增加一次基准试印及最多六次排版试印。最多 320 个大字单元格参与。保留上一轮 TEXT 的插入点与正文，仅在实际印迹通过验证时改为中部附着的可编辑 MTEXT。其开头的空格式段控制行高，编辑时清除格式可能改变外观。

请同时核对 `native/changes.json`、`native/typeset.json`、`native/report.json` 和 `native/proof.pdf`。前一阶段修正数量与排版替换数量可能重叠。对已有批次复验时请保留两份修正记录和完整目录。原始引擎 DXF 是试印前版本。[P3.20 评测与限制](../development/2026-12-24-p320.md)

## P3.19 (2026-12-24) · 核对文字定位与试印

重绘会识别多列重复、末端对齐的水平小数，支持 RIGHT。请在私有 `*.text.json` 查看 `alignment` 和 `recovery.additional_writeback`。补写阶段每图最多检查 192 个窗口，要求本机复读一致、笔画可分离且字形相符。单个数字另需独立字符确认。证据不足时保留几何笔画。

已授权的原生试印使用 `text_trials=1` 且本机 `.cader/skills/cad-font-metrics/metrics.json` 与字体匹配时，符合条件的大字 MIDDLE 单元格可在 P3.18 的比较之后再试印两次。字宽和字高试验锁定上一轮胜出文字的内容、字体、方向及插入点。交付前请检查 `native/fidelity.json` 与复开打印的 `proof.pdf`。缺少适用度量时跳过此步，无需安装新字体。参见[实测数据库](../development/2026-12-24-p319-metrics.md)及[验收限制](../development/2026-12-24-p319.md)。

## P3.18 (2026-12-24) · 文字补写与复验

PNG 重绘每图最多复核 512 个尚未写入的 OCR 窗口。流程分离有延伸证据的贯穿线，比较本地字体字形，并在分离后复读。单字还需本地字符模型确认，证据不足时保留笔画。可在 `engine/final/*.text.json` 查看 `writeback.counts`、`writeback.labels` 和 `alignment`。穿过 OCR 外框的线可能只是邻近表格边界，请另行核对文字紧框和周围接线。

新语义绘图批次带有 `text_trials=1`。在原有的绑定原图和 CAD 写入授权下，本机可额外试印至多两次，比较位置、字体及形近字方案。请核对 `native/competition.json`、`changes.json` 与复开后的 `proof.pdf`。形近字竞争只提示复核，不自动替换编号。新增的 `MIDDLE` 对齐使用完整字体高度。表格内需要同时检查插入点和打印外观。参见 [P3.18 结果与限制](../development/2026-12-24-p318.md)。

## P3.17 (2026-12-24) · 补充文字检测

现有 PNG 重绘流程可以在先前 OCR 框之外寻找小字和旋转文字。该步骤需要本机已核验的 `.cader/skills/cad-instance-detector/regions.bin`，缺失时跳过。可选试印模型 `.cader/skills/cad-print-ocr/sequence.bin` 优先复核小字和编号。补写前可比对原图与分离图读数。此本地流程不触发新的云端调用，不改变授权开关。

在 `engine/ocr/*.json` 查看候选框 `detected`、实际送读的不同视图数 `detector_views` 和已转写提案 `instances`。只有已转写的提案计入 OCR 覆盖。在 `engine/final/*.text.json` 的 `recovery` 查看复核数量和最终补写数 `detection_recovered`。每张图最多新增 2,400 个检测区域，读取 2,200 个不同视图并复验 480 个窗口。密集图纸可能额外耗时数分钟。交付前请复核编号、方向及连接关系。参见[训练与评测](../development/2026-12-24-p317.md)。

## P3.16 (2026-12-24) · 输入预检与可选 OCR 对照

本地重绘在 `engine/final/*.text.json` 的 `preflight` 中报告低分辨率、异常字符和连续空框风险。补写未占用文字时可使用本地序列模型佐证，缺失时跳过。已安装视觉和语料依赖的环境可用 `python -m cader_mcp.sheet_preflight sheet.png` 单独预检，换为 DXF 可检查原生 TEXT 定义和本机字体解析。预先准备好 RapidOCR 权重后，可为 PNG 加 `--ocr` 估计字高。

**付费发送给百度时须单独授权。** 在进程环境或根目录私有 `.env` 中设置 `BAIDU_API_KEY`，执行 `pnpm live-smoke --sheet-ocr .cader/runs/plan.json --line --baidu --authorize-model`。私有计划为 JSON 数组，例如 `[{"path":"inputs/sheet.png","sha256":"<64 位小写十六进制摘要>","windows":[[20,30,80,24,0]]}]`。路径相对 `.cader/runs`，窗口依次为原图像素左、上、宽、高、顺时针角度，角度取 0、90 或 270。每边 16 至 680 像素，每份计划最多 12 个窗口，同一来源的合计面积不超过原图四分之一。仅发送由裁片组成的编号页。`readable` 是成功分配到行的数量，准确率要另行核对。私有回执保存到运行目录下 `baidu-page-v1/<page>.json`，同一页已有请求标记时不会自动重发。此命令不改图，日常重绘不调用百度。

Windows 安装 AutoCAD 2026 后，可执行 `pnpm live-smoke --cad-training pilot --authorize-write` 生成合成试印图。将 `pilot` 换成 `a`、`b`、`c` 分别生成常规、小字和旋转批次。每批仅在 `.cader/runs/p316-20261224/cad` 新建一次工作图，拒绝覆盖。参见[训练前置条件、导出和只读复核](../development/2026-12-24-p316-cad.md)。

## P3.14 (2026-12-24) · 文字复读与打印校准

本地 PNG 重绘对最多 128 个低置信度窄字窗口做两种字宽复读。候选须再通过源笔画、字体和局部 OCR 检查。贯穿文字框的长线、端口、已占用区域和有争议的编号受保护。查看 `engine/final/*.text.json` 中的 `recovery.local_recovered` 和其中的 `width_recovered` 子集。旋转推断记录在 `alignment`。清晰图和压缩图的识别质量可能不同。

使用带原图的 `live-smoke --sheet-series` 或 `--vector-redraw` 时，AutoCAD 会从初稿中遮掉文字区域，用周围线条估计打印窗口偏移和统一缩放。控制点不足时沿用初稿窗口。只有重新打印后整图 F1 提高至少 0.002 且可测文字窗口平均分不下降才采用校准。校准不移动 DWG 实体，也不修改用户的默认打印设置。随后进行局部试改、回退和复开。工作目录的 `native/calibration.json` 记录原始与候选分数，`report.json` 中的 `before` 和 `after` 分别对应局部修正前与复开后的打印结果。请同时检查文字内容和电气连接。

维护者可在本机准备好相应来源清单后，按下节相同格式使用 `.cader/runs/p314-20261224/blind/` 目录。已有转换不可重放。详见 [P3.14 实测](../development/2026-12-24-p314.md)。

## P3.13 (2026-12-23) · 水平文字与独立工程盲测

PNG 重绘会自动检查水平数字表格、列中心、两侧笔画及单侧表线，对部分 TrueType 文字测量字形边距、字宽和基线。查看 `engine/final/*.text.json` 的 `alignment`、`metrics` 和 `recovery` 可追溯每次定位调整和编号分歧。上下文复核只检查已取得的候选，遇到数字或字母冲突可能保留原读法。位置匹配与打印效果须分开验收。[实测与限制](../development/2026-12-23-p313.md)。

以下命令仅供维护者在已有 P0、P1、P2 数据的 Windows 评测工作区准备新盲测输入。需要简体中文 AutoCAD 2026 及下节 Python 环境。

```powershell
pnpm live-smoke --blind-dxf .cader/runs/p313-20261223/blind/batch.json --authorize-write
```

清单须位于上述私有盲测目录。`root` 为本机可信数据集的绝对路径，`drawings` 为 1 至 40 个不重复、可通过独立性初筛的 DWG SHA-256 字符串。仅转换已核对摘要的私有副本，不调用模型。输出存放在 `converted/<摘要>/source.dxf`，同时核对 `converted.json`。不覆盖已有目录。缺少写入授权、输入不合格或任一转换未确认时返回非零状态，请检查私有回执。

## P3.12 (2026-12-23) · 已有 DWG 的字体检查与副本修复

在安装简体中文 AutoCAD 2026 的 Windows 上，使用下节的 Python 环境和私有字体包。旧包执行一次 `pnpm cader fonts scan` 可重建旧式 SHX 和 BIGFONT 索引。以下命令只在本机运行，适用于可信的本地 DWG，支持从 AC1014 至 AC1032 的常用版本，文件上限 128 MiB。

```powershell
pnpm live-smoke --dwg-fonts "D:\work\example.dwg"
pnpm live-smoke --dwg-fonts "D:\work\example.dwg" --authorize-write
```

- 第一条在独立工作目录检查文字样式、块内文字及属性，不保存改动。第二条以新副本执行修复。仅改可核验的样式，按需附带 `cf*.shx`，不安装系统字体。原文件不写入。缺失的中文大字体可回退到建包时指定的文件，前提是通过字形检查。
- 在 `.cader/runs/font-dwg-*/` 查看 `audit.json` 的逐样式状态及 `report.json`。仅取用同时满足 `ok`、`edited_and_restored`、`reopened` 和 `original_unchanged` 的 `result.dwg`，同目录配套字体一起保留。旧文件副本可能升级至 AC1032。程序会临时改变一个 TEXT 或 MTEXT 的高度，恢复后保存，再独立复开核对。
- `manual_review` 包括待确认的字体编码、轮廓字体、同名冲突或复杂样式。复开通过仍须核对字形和外部参照。若返回非零状态，检查运行目录中的回执。有 `save-dispatch.json` 且没有最终回执时保存结果未确认，不自动重放。
- PNG 重绘自动补查小字、检查旋转文字的对齐证据。局部打印检查的 `registration` 提供周围线条的偏移估计，仅用于诊断。[实测范围及限制](../development/2026-12-23-p312.md)。

## P3.11 (2026-12-23) · CAD 字体

`pnpm cader skills show cad-fonts` 查看主 Agent 与视觉角色可读的字体技能。技能不授予写入、安装或联网权限。以下本机命令使用项目 Python 环境，依赖可用 `uv sync --project cader-mcp --locked --extra vision --group corpus` 准备。

```powershell
pnpm cader fonts status
pnpm cader fonts search "电气回路"
pnpm cader fonts lookup missing.shx "电气QF-12"
pnpm cader fonts prepare "D:\work\example.dxf"
```

- 首次建包用 `pnpm cader fonts build <字体目录> <中文大字体.shx>`，再用 `pnpm cader fonts scan` 生成索引。已建包的工作区可直接使用。迁移时将私有包放在新工作区的 `.cader/skills/cad-fonts/cad-fonts.zip` 后重建索引。构建不覆盖已有包，不运行库中的脚本。
- `search` 初筛最多 20 个字体面，`lookup` 核验所选文件的实际字形。可用 `--sha256 <完整摘要>` 钉住同名版本。缺少中文 SHX 时尝试用户指定的大字体，英文和数字使用主字体。检查 `encoding_review`、`conflict_review` 和 `unresolved`。无字形时不会编造字符。
- `prepare` 仅对 DXF 生成新的私有副本 `.cader/runs/font-copy-*/drawing.dxf`，同时写出用到的 SHX 和 `fonts.json`。保留原始文件，核对文字串与样式。内联格式、已有错误编码和跨机器替换需要人工复核。该命令不改现有 DWG，也不安装系统字体。
- PNG 重绘自动尝试本机包。采用 `CADER_HZ` 的输出使用 `simplex.shx` 与按内容摘要命名的 `cf*.shx` 配对。**移动或打开 DWG、DXF 时请把同目录的配套 SHX 一起保留。** 缺少本机包时继续使用原有字体流程。[评测与限制](../development/2026-12-23-p311.md)。

## P3.10 (2026-12-23) · 原生文字恢复

PNG 重绘会检查未入图的读数、小字簇和表格单元格，分离长线与文字笔画，并拟合原生 TEXT 的插入点。在 `engine/final/*.text.json` 的 `recovery` 和 `alignment` 中查看新增文字计数、放弃的分歧和锚点变更。未入图的复读窗口计入原有 `--authorize-ocr` 上限。外部字体库仅用于离线诊断。[实测与限制](../development/2026-12-23-p310.md)。

## P3.9 (2026-12-23) · 文字复读与字体拟合

- `pnpm cader skills show text-recovery` 查看主 Agent 和视觉角色可读的技能。PNG 重绘自动在本机补读字行，有明确字间空隙时拆字复读，比较已安装字体，并在放大图和原尺寸上核查候选改字。读取技能不授予工具。对话重绘沿用现有写图授权，不启用额外计费的 OCR 接口。
- `pnpm live-smoke --vector-redraw <sheet.png> --authorize-write --authorize-ocr` 额外授权对不同类别的最多两处难行使用 DeepSeek OCR 计费复读。预算允许时，首处分歧由视觉模型独立抄录同一窗口一次。仍执行常规模型规划与最终视觉评审。省略 `--authorize-ocr` 时 OCR 仅在本机执行。改用 `--local-only` 可关闭所有模型调用，两者互斥。触发复读后查看私有运行目录的 `line-receipt.json`。即使命中 OCR 缓存，新视觉复读仍需授权。第三方读不清时放弃该次改写。
- 2026-12-24 起可选用[本地 CAD 字符分类器](../development/2026-12-24-p315-dataset.md)核对未入图的文字。工作目录下的私有文件 `.cader/skills/cad-character-ocr/characters.bin` 缺失或摘要不匹配时，`engine/final/*.text.json` 中会记录 `recovery.cad_unavailable`，现有本地 OCR 继续执行。分别查看 `cad_checked`、`cad_recovered` 和 `adaptive` 字体试排记录。字体匹配或复开打印通过不能证明文字内容正确。
- `pnpm live-smoke --sheet-ocr .cader/runs/plan.json --line --authorize-model` 按显式计划对每个窗口单独调用 text_recognition。沿用 P3.8 计划格式及每批上限，每边最多 680 像素，裁剪转正后放大三倍。缓存及请求标记在 .cader/runs/ocr-line-v2。冲突、截断或未经复验的读数不能直接改图。[实测与限制](../development/2026-12-23-p39.md)。

## P3.8 (2026-12-23) · 原分辨率 OCR 和局部验收

- 单图 PNG 重绘会在本机额外识别原尺寸字行。现有重绘命令加 `--local-only` 关闭模型调用。原生结果目录的 inspection.json 提供按差异排序的复查窗口、墨量和对齐提醒。坐标均以原图左上角为原点。
- `pnpm live-smoke --sheet-ocr .cader/runs/plan.json --authorize-model` 显式使用视觉配置中的凭据，向 DeepSeek OCR 发送计费 PNG 局部图。计划是包含 1–50 项的数组，每项形如 `{"path":"inputs/sheet.png","sha256":"<64位小写十六进制>","windows":[[10,20,640,512,0]]}`。路径相对 .cader/runs。每张 1–24 个窗口，顺序为左、上、宽、高、顺时针角度，宽高各 16–2048 像素，角度限 0、90、270。私有结果及请求标记位于 .cader/runs/ocr-layout-v1。失败或结果未知的请求不自动重发，累计四次失败后停止调度后续图纸。先核对摘要和请求标记，再决定如何处理。[本机融合与评分步骤](../development/2026-12-23-p38.md)。普通重绘不会调用该接口。
- 在 `pnpm live-smoke --review-sheet <exports> --image <authorized.png> --authorize-model` 后加 `--window 10,20,640,512`，计费复核原图与复开打印图同位置的局部。规划仍发送全图概览。查看 verification.json 中的 review_window 和 review。局部评审不授予整图通过。退出码 0 表示流程成功，1 表示失败，2 表示用法错误。

## P3.7 (2026-12-23) · 在对话中上传 PNG 自动重绘

在 Windows 仓库根目录启动 `pnpm cader chat --workspace "D:\drawings"`，工作区目录必须已存在。使用默认主模型和无待续任务的新会话。先用 `/open "D:\drawings\sheet.png"` 选图，再输入 **完整重绘这张图**。也可一次输入 `请完整重绘 @"D:\drawings\sheet.png"`。只选图不会画图。系统通过绑定的主 Agent 工具在新工作图中生成 DWG，回复给出文件路径、实体数、修正数和验收状态。输入“继续”只显示上次记录。需要新任务时明确提出新的重绘请求。

- 默认 ask 需要确认。read-only 或已有写入屏障会拒绝绘制。workspace-write 与 full-access 仍只在新图写入。默认会向配置的模型发送版式概览、原图视图与实际打印视图，可能收费。输入 **仅本机重绘这张图** 可跳过模型。本机请求不符合条件时会提示。前置依赖同下节。
- 自动选路处理单张 PNG 的整图复现。显式输出文件名、定制修改、选择了专用 Skill 或已有待续质量任务等仍由既有路径处理。通用模型图片限制不变。矢量入口接受不超过 10 MiB、6,400 万像素的 PNG。超过 600 万像素时独立评审使用最长边不超过 2,304 像素的成对视图，重建和像素检查仍用完整原图。小字需要单独复核。
- 交互实测使用 `pnpm live-smoke --chat-redraw <sheet.png> --authorize-write [--local-only]`。它创建独立测试工作区，执行真实 InteractiveSession。不会替现有会话解除屏障。
- 本机批量实测使用 `pnpm live-smoke --sheet-series <exports> --inputs <inputs> --authorize-write [--wait-for-exports]`。两个目录均在 .cader/runs 内。inputs 含 1–50 个不同原图的 manifest.jsonl 和 PNG。exports 含同源 .cad.json、.semantic.json 与 .metrics.json。可选等待模式最多等一小时让同名预览 PNG 发布。结果在 exports/acceptance 下，逐图复开并检查局部变化。目录已存在则拒绝重放。失败看 summary.json 和对应 native 记录，先核对原件。
- 对单张已有批量结果做真实模型评审使用 `pnpm live-smoke --review-sheet <exports> --image <authorized.png> --authorize-model`。计费并生成独立审查快照，保留原 DWG。先核验批次，查看 verification.json 中的 review 和 quality_accepted。三种实测入口均使用退出码 0 表示流程与本机核验通过，1 表示失败，2 表示参数错误。视觉或工程质量另行判断。

## P3.6 (2026-12-23) · 从一张 PNG 自动重绘可编辑 DWG

在仓库根目录运行。此命令需要 Windows、简体中文版 AutoCAD 2026 Core Console、DWG To PDF.pc3 的 A3 全出血纸张、黑体、PATH 下的 pdftoppm 和可用的 RapidOCR 权重。输入使用本地 PNG，最长边不超过 32000 像素，最短边至少 32 像素，总计不超过 6400 万像素。图纸坐标按像素生成，实际工程比例需要校核。

~~~powershell
uv sync --project cader-mcp --locked --extra vision --group corpus
pnpm cader redraw --image "D:\drawings\sheet.png" --permissions workspace-write
~~~

默认调用配置的主 Agent 和视觉模型，向模型发送版式缩略图、原图和复开后的打印图，可能产生费用。仅限已获授权的图片。加 `--local-only` 可只做本机重建、AutoCAD 绘制、局部纠错和复开，不请求模型。预先备齐 OCR 权重。非交互命令需要明确指定 `--permissions workspace-write` 或 `full-access`，两者都只在新建的私有工作图中写入。缺失、ask、read-only 或混用 --mcp 均拒绝。原先的 `exec --intent redraw` 仍使用 MCP 流程。

等价的实机验收入口为 `pnpm live-smoke --vector-redraw <sheet.png> --authorize-write [--local-only]`，每次运行都创建新任务。复核既有私有批次可使用 `pnpm live-smoke --sheet-redraw <private.cad.json> --authorize-write [--plot-size WxH]`，指定原始宽高时另输出 proof.pdf，此入口不做自动排版修正。

- 按输出的 runDirectory 查看 `.cader/runs/vector-*/`。最终交付为 `native/result.dwg`，对照 `native/draft.png` 与 `native/proof.png`，在 `native/changes.json` 查看修正与回退，在 `verification.json` 查看模型评语及核验。engine 中的 DXF 早于原生排版修正。
- 一轮修正只调整符合条件的水平 MTEXT 字高和位置。退出 0 表示流程与本机检查成功，1 表示失败，参数错误为 2。视觉模型对任一项无法确认或发现差异时，仍可输出供复核的 DWG。应另看 `quality_accepted`，仅在四项视觉判断一致、局部核验通过且内部连接对照无差异时为真。本机模式该值为假。工程正确性需要独立原始网表、文字和比例校核，`engineering_verified` 始终为假。若写入状态不明，保留目录并核对 dispatch.json、原生文件和回读记录，避免盲目重复运行。

## P3.5 交互式重绘

**P3.5（2026-12-23）**　使用已授权的本地 PNG 或 JPG 对完整交互式重绘流程做一次实机测试。先确认图纸和截图允许发给配置的模型，调用可能计费。用自己的路径替换示例。

```powershell
pnpm live-smoke --mcp configs/mcp/AutoCAD.local.yaml --quality --image .cader/runs/sample.png --authorize-write
```

该组合使用固定的重绘请求和新会话，允许本次任务在绑定的新工作图中写入并尝试交付带随机后缀的 redraw-xxxxxxxx.dwg。不可同时传入 `--task` 或 `--expected-image`。查看 `.cader/runs/quality-*/verification.json` 的原图绑定、质量状态和文件校验，按 `redraw.runDirectory` 核对实际修正轮次及 DWG 路径。非零退出时先查执行凭据，禁止自动重放。实机流程通过也需要独立复核器件和接线。

新建 v14 索引的 `sheet_hints` 可含 `device_hint`。分数只表示编号的 OCR 置信度，分类是待核对的假设，不增加权限。下方独立的 `--sheet-redraw` 还可复开检查受限块定义、INSERT 及旋转 TEXT。它不会启动 Agent。[离线语义重建、局部纠错与限制](../development/2026-12-23-p35.md)

若已保存且最后一次复开在派发前被 `OTHER_EMPTY_DOCUMENT_OPEN` 拒绝，Windows 中文 AutoCAD 2026 可独立检查已保存副本。把下方占位符换成运行目录名。只接受当前工作区中可信的本机会话。检查文件路径、长度、摘要和保存凭据后，在独立目录复开副本，逐项对照保存前的 LINE、CIRCLE、TEXT 快照。其他类型或验证失败返回非零。不会重放 COM 写入、改变原图、解除屏障或改写原会话验收状态。

```powershell
pnpm live-smoke --verify-agent-save quality-<会话UUID>
```

**P3.4（2026-12-23）**　新建 v13 索引可在 `cader_source_worklist` 用 `assembly_hints` 提示疑似开触点和被导线分开的符号。逐处核对，保留断口。这些框不新增可写 ID。

在 Windows 中文版 AutoCAD 2026 上，可对[离线流程](../development/2026-12-23-p34.md)从已复开的 DXF 生成的私有实体清单做实机验收。先将示例中的文件名替换为本次导出的名称。

```powershell
pnpm live-smoke --sheet-redraw .cader/runs/p34-new/final/SHEET.cad.json --authorize-write
```

该独立模式只接受 `.cader/runs/` 下的 `.cad.json`，要求显式写授权。使用本仓库 Python 环境和本机 Core Console，固定新建空白工作图，输出到独立 `.cader/runs/sheet-cad-*/result.dwg`。分别抽查每种实体一次可逆编辑，复开逐实体比较，结果见同目录 report.json。无需 MCP 或付费模型，不能与其他 live-smoke 参数组合使用。参数错误退出 2，失败退出 1，先核对运行目录，勿自动重放。成功退出 0 仅代表本次序列化和编辑检查通过。

**P3.3（2026-12-22）**　新建 v12 索引时扫描全图。渐进重绘的 `cader_source_worklist` 可显示当前页附近最多 8 条 `sheet_hints`。例如 `paired: true` 表示两个相向端口间有连续的水平或竖直墨迹，`branch` 表示遇到分支停止追踪。仍须逐处核对文字、交叉线和变换后的副本。提示不增加可选 ID 或写权限。无提示时检查 OCR 框重叠和引线长度。在线索引仍限 4000 万像素。[整图离线回放](../development/2026-12-22-p33.md)

**P3.2（2026-12-22）**　受控 `cader_source_geometry_group` 查询可通过 `structure_regions` 按相同墨迹给出局部查询框。在当前授权区域逐处复查，`structure_hypothesis.shapes` 可在没有符号库时建议线段、折线、圆弧和圆。`reused` 表示本次重绘内从同张图的相同结构平移复用。仍须核对接点、字形和当前成员。像素接触不能证明电气导通。见[复现与局限](../development/2026-12-22-p32.md)。

**P3.1（2026-12-22）**　[扩展库](../development/2026-12-22-p31.md)支持八种方向。`basis` 区分有原图支持和仅有矢量的样本。`copies[].shapes` 提示当前查询范围内同尺寸、同方向的重复位置，`lead_shapes` 单独测量局部引线。逐处核对字形、接点和端口后再选择提案，不自动放置。仅在邻线附近存在疑似字形时追加 OCR。将 v2.json 移出缓存即可恢复 v1 符号检索。

**本地 P2 提示（2026-12-22）**　安装[私有数据文件](../development/2026-12-22-p3.md)后，`cader_source_geometry_group` 可能返回 `symbol_hypothesis`，含暂定类别、边界框和最多 16 个原图像素坐标下的线段或圆。形状为空时只提示类别。文字查询可能从淡化邻线的副本额外识别出 `separated_ocr.alternatives`。可据此定位细节，再到原图核实。Main 仍须选择提案，通过源图检查、权限检查和视觉验收。未出现提示时可核对工作目录和文件摘要。缺少数据文件或文件无效时仍可使用原有工具。

受控 `cader_source_geometry_group` 查询可在线段测量之外提供 `measured_circle_hypotheses`。它们是未分类、可能不完整的原图像素测量，包含灰度线宽；字形圆环和误检仍可能出现。仅完整落在查询框内的圆进入可选形状，越界遗漏及检测上限明确报告，不夹紧坐标、不自动扩大范围、不替模型选择绘图计划。Main 仍需提出覆盖其它笔画的完整提案，保留 Native 成员也须一起通过源支持。源角色、覆盖/灰度/拓扑、Native、权限、预算和实际视觉验收条件全部保留。


完整源图检查中，若已取得独立源定位和绑定实际源图/CAD裁片的有效局部失败报告，可先交回Scheduler修正，再检查其余内容。未查看的片段和历史细节全部保持待验，部分报告不能通过验收；交回前仍有新鲜Native后查询。仅有猜测框、定位不明或截图绑定失效时，不能据此提名编辑。修正后的局部完整复核及最终完整窗口、全局和DWG检查仍必须通过。


受控组合图形修复时，`cader_source_geometry_group` 返回当前 `preservation_options`。Main 可通过现有 `cader_apply_source_batch` 的 `geometry.preserve_ids` 明确选择保留正确且完全位于内部的成员；外层 `ids` 仍必须提交完整查询组。保留成员的 Native ID 和操作历史不变，替换形状与保留路径合起来接受原整块源图、角色、拓扑及 Native 检查。新增内部形状加保留路径最多16条，保留路径各最多256点；跨边界、文字或 unknown 成员不能保留。至少替换或删除一个原成员，全保留的空操作／纯新增提案拒绝；仅删除也必须通过组合源支持和实际局部视觉检查。原完整窗口、全局、DWG验收、权限和累计上限均保留。省略 `preserve_ids` 沿用原完整替换行为。

视觉重试额度绑定源图、文档及当前 Native 证据；已修改图元必须重新验证，相同证据的重试限制在续跑后仍保留。任务累计成本和时限不重置，局部通过不能替代整图及 DWG 验收。

`configs/runtime.yaml` 的 `max_correction_rounds` 默认 `3`，可显式配置为 `1..256`。这是支持的配置范围，不会自动追加现有任务预算；`ask` 模式的任务审批会披露实际轮数，拒绝扩展不会写入新的授权记录。审批、任务状态和 CLI 显示实际上限；增加上限保留已用轮次、成本和原起点，不解除屏障或降低验收条件。主 Agent 不能自行修改此值。复杂路径修正时，若动态工具清单提供 `cader_fit_source_path`，可先取得局部源像素曲线候选，再经原有受控入口审核与执行；该只读工具不授予写入或质量通过。

一组缺陷没有安全进展时，Scheduler 可在同一修正轮内转到其它已定位组；每轮最多4组，后续轮保留已尝试组和游标。程序也可准备本组最多8条路径的只读数值候选，主 Agent 仍自主选择操作，全部源、原生及视觉检查继续执行。


[English](README.md) · **简体中文** · [项目首页](../../README.zh-CN.md) · [文档导航](../README.md)

**适用版本：Cader 0.4.0-dev.17 · 更新日期：2026-11-28**

## dev.17：大图源对象工作清单

至少800万像素的黑白线稿参考重绘，在安装可选视觉环境且AutoCAD-MCP支持`draw_polyline.width`、`draw_text.fit_box`时，可使用本机OCR/路径候选索引。仓库内显式安装：`uv sync --project cader-mcp --extra vision`；启动不会自动装包。缺少依赖或不支持的彩色图片使用既有渐进式观察流程，简单绘图不加载索引。明确要求工程分析、网表或BOM的任务仍保留语义验收。

主Agent选择区域顺序和稳定源ID，Harness编译坐标，复用原Patch整批预检、权限、串行执行及原生/实际渲染批次验证。同一有效连接和文档只继续未完成项；确认或unknown操作不可重放。孤立OCR字形与不适合单行TEXT的排版保留为可编辑原生路径，不冒称已识别语义。清单完成或残差指标不能代替整图覆盖、原生读回、受控视觉及所请求DWG验收。本机可选环境与AutoCAD-MCP的conda环境独立，详见[调研、实现和真实证据](../development/2026-11-27-source-worklist-research.md)。

索引绘制中，直接CAD写工具与源批次均向模型返回精简确认。完整原生写后读回仍保留在执行审计和独立Verifier中；创建图层不再把整图实体复制进模型历史。显式实体查询仍返回原生结果，不改变验收或权限检查。

有界纯只读高清复核共享真实批前/批后原生快照；完整源图窗口每组最多8个，每个窗口仍须检查。末次新鲜全图读回之前，观察结果不能使图元或区域通过；几何变化、本地写入、连接/目标改变、冻结或读回失败均阻断通过。COM仍无权威revision，这属于受控快照比较，不冒称原生版本计数。

批次原生观察只查询本批确切实体ID，不覆盖全图计数/缓存；整图检查点仍查询并核验所有已确认/已验源实体（含此前批次），拒绝额外实体。区域图元交接和紧邻的预算续轮，仅可在5秒内复用同一受控全图快照，保留原时间；过期、身份或操作清单变化均重新全读。完整源窗口和最终验收仍须新鲜全读。仅名称的图层请求经实时list_layers确认已存在时复用并返回native_creation_dispatched:false；显式改色仍实际派发并验证。

索引图元局部取景每侧至少保留十个原图像素的上下文，且不小于两倍原生线宽，避免一个像素的残留笔画填满整个窗口。实体ID、精确原生几何检查和最终配对完整源图窗口仍受验收约束；调整取景不会修改几何或直接判定通过。

索引绘图中，本区域已确认但尚待图元验证的实体优先于新绘图批次。Harness在同一原生写入边界最多再做两轮受控只读观察，不占用CAD修正轮次，也不重放创建；仍看不清则阻塞该区域。源ID建议可跨32项展示页填充最多64个空间相近的ID；主Agent仍可选择其他子集/顺序，执行预检不变。

本机源图helper失败时，任务按实际错误暂停，私有诊断保留有限stderr及退出状态；明确资源不足单独报告。Harness停止继续模型/跨区重试及自动SaveAs，保留进度，不把软件故障解释为原图不可辨。修复资源/依赖后，`/quality resume`仍要求原有有效连接和文档绑定，不授权新进程继承旧图写入权限。固定CV辅助程序仅用单线程数值库，不接收模型密钥。

## dev.16：具名源图视图

局部源图观察按BASE、DETAIL_n或工具实际返回的LOOKUP_n视图提交各自0..1坐标，换算由Harness负责；不再向局部观察混入整图尺寸与裁片原点。局部裁图工具也使用BASE归一化坐标，主Agent全图查看仍使用原始像素接口。裁图视图不可重绑或越区。密集且尚未绘制的区域可在深度、像素面积和区域数上限内进一步细分；批次通过不替代整图验收。


区域疑问与边界net复核可调用同一受控高清裁图入口，每阶段最多两次；锚点位置由Harness换算到BASE。待验稿文字几何失败会给出实际原生包围盒及允许源范围；视觉可读不能覆盖位置未通过。

真实标注数量溢出时，小型未执行区也可在深度6、最小像素尺寸和既有64区上限内继续细分；不提高单次标注上限，也不豁免完整覆盖。

## dev.15：请求重试与逐目标视觉合同

模型请求使用DSH有界瞬时重试（最多2次），只适用于TRANSPORT/TIMEOUT/SERVER/RATE_LIMIT/EMPTY_RESPONSE。重试同一未完成模型步骤，不重放已确认CAD操作；总token/时间仍累计。QUOTA和认证失败不自动重试。耗尽后保留进度并暂停任务，不将服务失败当源图不可辨继续分区。geometry_only报告必填逐实体检查，独立源/视觉可读取已注册、角色允许的Skill，权限不变。

## dev.14：局部源图与视觉验收

区域分析统一使用BASE裁片坐标；索引标注OCR只读取已绑定位置，不重新提交位置框。部分待验稿清单由已核实片段生成，不要求未获准绘制的内容；全图覆盖仍独立待验。

每批视觉报告绑定实际文档、快照、scope ID和实体ID。需更新后的AutoCAD-MCP才能执行原生WCS局部PNG导出和小字近景；不支持时明确待验证，不把全图裁切放大当作高清。截图窗口、真实像素尺寸、文件hash及打印状态恢复均检查。报告不确定且没有已证实几何缺陷时保留REGION_VISUAL_EVIDENCE_UNCERTAIN，不盲目消耗绘图修正次数。`/quality`和同连接`/quality resume`保留这些证据；不会清除unknown或跨进程接管旧图。

待验稿只检查已独立采集的图元与文字；尚未采集的线宽、填充、颜色、字体及完整拓扑仍待后续验收。小字和细小图元按实际原生包围盒追加近景，最多三份。独立源观察/视觉不继承其他区域的旧截图状态。

局部图中的背景线可能触边；只有原生窗口配置已验证、窗口与scope一致且本批目标包围盒全部在窗内时，背景触边才不阻断本批。视觉和几何检查仍需通过。

geometry_only局部视觉报告必须逐实体提交geometry_checks（可见性、文字可读性、删除后的缺席），与批次结论一致。整图样式、覆盖与拓扑的待验状态继续由Harness保留，不混作本批图元不可见；真实不可观察仍保持待验。

## 渐进式复杂绘图（dev.13）

只读查询成功不算阶段提交，不能掩盖输出截断或空回复。渐进绘制/修正沿用有限的检查点、读回和重新规划续跑；不提高输出上限，不重放已确认操作。恢复上下文保留完整证据哈希、计数和最近32个操作ID，省略项仍留在持久账本中。

验证scope切换不消耗重试名额；仅实际检查预留计数。旧检查点的0占位可被新运行时忽略，所有正计数、同范围重试限制和任务累计预算保持。`VERIFICATION_SCOPE_LIMIT`/`VERIFICATION_SCOPE_INVALID`是可诊断的范围账本/绑定问题，不等同API余额不足、CAD冻结或验收通过；不能清空历史来绕过。

程序明确标为允许跨边裁切的配对source-window，只检查当前窗口内的实际内容；相同的边界文字片段不代表已验证窗口外完整字串，也不应单独产生窗外待验警告。窗内真实不可观察、错位、单侧截断仍保持待验；原完整窗口并集、全局和DWG验收要求不变。含未解决必要条件的报告不能通过。

几何候选越界时，工具可返回有界的 `scope_diagnostic`：从0开始的图元/点序号、解析后的原图像素坐标，以及中心线和笔宽包络各自允许的边界。它是拒绝原因，不是绘图批准；该请求不派发。Agent须核对原图后更正提案，或在原授权范围内重新查询完整组，不能直接吸附、放宽边界或跳过验收。

批次检查只装配本批已提交的需求与实体证据；区域及整图检查仍装配完整原需求。未画树冠不能当作树干批次的缺陷，批次交接也不会直接触发区域完整性验收。最多允许两个没有实体/确认操作变化的只读准备片段（每片段最多12个DSH模型步骤），连续第三个无进展片段安全停止；确认创建图层等准备操作计入实际进度。

`configs/models/MainAgent.yaml` 的可选 `generation.progressive_reasoning_effort` 用于渐进分区、局部清单、绘制/修正的受限步骤（当前渐进阶段为 `off`，普通主Agent为 `low`），8192输出上限不变。删除该选项则继承普通配置。实际路由记在 `model.route`；此设置不取代验收或保证模型不截断，原任务预算与输出截断恢复机制继续适用。


`progressive-drawing` 已注册为主 Agent / VisionAgent 的只读工作流技能。参考图达到 800 万像素、请求明确复杂或要求分区/分批时自动选择；普通直线、圆、房子等简单任务继续短流程。目录描述会动态暴露，正文和分解、验证、恢复 reference 按阶段加载，`skill.loaded` 记录资源及摘要。技能本身不授予写权限。

每次 Agent 运行按需加载的技能正文在该次运行内保持不变，放入稳定提示区，避免随每步预算变化重复写入历史。任务阶段、权限、额度和图像证据仍逐步更新；下一阶段重新按需选择资源。此优化不压缩或清空操作账本，不重置用量，也不扩大权限或构成验收通过。

验证/修复资源按主Agent规划与证据角色分节，前置完整组、图元数量及边界、端口和明确修复目标的检查方法；历史故障留在开发记录中。仍使用原注册入口及按阶段加载机制。资源加载与提示词变短不能代替实际写入和独立验收。

索引修正规划到达8步骤切片时，若存在新的、明确未派发的可纠正预检拒绝，程序可审查并在同一DSH对话续一次切片。源图、连接、图纸必须仍绑定，且不能有CAD写入、unknown、活动批次或待完成修订；重复原样拒绝不续。最多再规划8步，保留原反馈、累计用量及看图额度，具体调用与总任务上限仍有效。已有写入或待对账状态继续交回原调度与验收，不因续规划获得写入批准。

局部几何候选先做纯源图数值预检，数值不支持时直接返回原有拒绝原因，无需为该候选额外读取整张CAD。通过后仍须新鲜Native前检、独立源角色与后置Native括号，最后才可进入原有审批、串行写入和视觉验收；已知部分前缀仍按原事务恢复。

只读几何组查询还可将已有轴向量测呈现为`measured_line_hypotheses`：最多16个未分类直线候选，保留原始分数坐标和有效墨迹宽度；端口引用另列为可选方案。主Agent结合源图自主选择，使用同一完整组的IDs、group_ref和source-pixels坐标提交。候选列表不完整，不构成自动绘图计划或批准；曲线和短笔画可能缺席。源覆盖、独立角色、Native、授权、预算和视觉验收均照常执行，简单任务不因此加载渐进绘图上下文。

小图短流程若在原生写入前因源语义门禁失败，可在同一任务/运行时自动选择渐进技能一次，预算不归零；已有CAD进度、服务商或预算失败不走此回退。

Harness 先取得覆盖请求范围的分区计划（完整矩形，或由模型选择切线后程序生成全部格子），再依原权限批准新建工作图，逐区分析及绘制。每个有效批次自动读回并做结构和视觉检查；失败交回调度器，局部最多修正三轮。无法完整识别的区域可细分；两次独立源观察一致的几何片段只能进入**部分待验稿**，不能抵扣遗漏或被报告为整图完成。整体验收还包括全部区域、共享边界、跨区条件及 DWG 交付验证。

同一仍存活连接内，`/quality resume` 对渐进任务核对原需求、源图/计划摘要、工作图、已确认操作和新鲜实体状态，跳过已验区域，仅继续未完成内容。累计预算、视觉证据和修正次数保留。重启、重连、图纸被外部修改、未知写入、读回或检查点保存失败均不能自动续写。检查点通过临时文件、fsync 与 rename 保存，失败保留旧文件及临时证据。

```text
新建画布，分区域逐步复现这张复杂图纸：D:\CAD\source.png，完成后保存为 D:\CAD\result.dwg。
/quality
/quality resume
```

默认总任务模型步数 `max_task_model_steps: 400` 与普通调用 `max_model_steps: 100` 分开；默认总任务时间仍为 30 分钟，token / 工具 / CAD / 执行轮上限保持有效。可显式配置 `max_task_duration_ms`（不超过 24 小时，例如六小时为 `21600000`）；续跑不会刷新起始时间或总额度。可配置上限增大不代表自动授予时间或token额度。每个区域的源审查/视觉次数各自受限，同时共享任务总用量；不能通过分区无限续费。大图可能因源信息不清或总预算暂停，注册 Skill 不代表任意大图已支持完整重建。[实际回归及限制](../validation/2026-11-27-progressive-drawing.md)。


本批原始两任务新P1实测：房子6/6、复杂手稿13/13；实际只读验收图分别37/83实体并经独立原生检查，电路8网/9标注通过。

2026-11-26 普通COM文件交付P1：支持新契约的MCP会把DWG保存到请求父目录下的独占`artifact-*`目录；请使用返回的实际路径，旧意图路径另记为`requested_path`。不覆盖/移回原位置，同一工作图后续保存继续使用原请求父目录。SaveAs改变工作图标签/FullName，生命周期ID不变。

主Agent可调用`cader_verify_dwg_artifact`，Harness在完成交付前也会补验；它只处理当前已授权任务的已登记产物，不接受任意路径或文档ID。只读验收图与工作图身份分开，不能写入/接管验收图。重复核验重查已有验收图，不重复Open。`/quality`展示实际路径、SHA、文件交付状态和`legacy_summary_partial`范围；文件复核计数与既有CAD写入分别显示。未知文件派发或ACK后文件观测失败保留屏障，不能用几何`recover`解除；原生前拒绝可针对同一产物安全重验。旧服务保留旧保存路径并明确未评估独立重开。[接入与联合验证](../validation/2026-11-26-com-artifact-p1-integration.md)。


本轮最终实测（b062b51）：原始红屋顶蓝墙/大树7/7、原始复杂手稿12/12，自动修正/验收及DWG独立只读重开通过；原图和旧屏障保留。[最终记录及边界](../validation/2026-11-25-p0-quality-fixes.md)。

当前P0修补增加以下行为（实机完整回归状态见开发记录）：

- 参考电路的完整自定布局必须与源观察共享同一轴向缩放/平移框架；组件、端口和文字提示统一转换。布局漂移在CAD前拒绝，可改用`source_layout:true`。当前该入口不支持任意逐组件重排或旋转。
- 必要确定性检查通过而视觉仍uncertain时，Harness至多追加一次证据复核，校验并复用同一截图；不改写原报告或强制pass。仍未决则保持待验。
- `/quality accept [复核说明]`是用户专用人工复核入口；明确表示“我已人工检查这张图，没有问题”也进入同一确认流程。终端会对具备已验证DWG、仅视觉待决的任务主动询问。普通CAD工具批准不等于人工验收。
- 人工接受绑定任务、原自动记录、源图/图像及DWG摘要；文件或证据变化会使接受失效。`/quality`分别显示原自动结果和用户结果。人工接受只覆盖交付DWG，不授予续写权限，不解除unknown屏障，不覆盖结构失败。重启后的文件复核也不接管旧CAD工作图。

2026-11-25 人工验收补充：用户实际检查上述两张最终DWG后确认均无问题；文件摘要与回归产物一致，两成品现均人工验收通过。原自动视觉uncertain单独保留，不当作模型pass；也不再据此断言最终手稿有缺陷。当时记录的冷态新建和坐标框架缺口已进入本轮P0修补，当前实测状态见[修补报告](../validation/2026-11-25-p0-quality-fixes.md)。[人工结论与自动历史](../validation/2026-11-25-original-joint-regression.md)。

此前自动联合回归（14ada93）：热态房子/红屋顶蓝墙/大树通过7/7及DWG独立重开；冷态新建出现MCP名称读取失败；复杂手稿的8网/9标注/DWG结构通过，但相对布局视觉仍待验，整体未完成。该历史版本存在完整自定参考布局与标注投影未同步的缺口；本轮已增加共同框架校验，不能把历史缺口描述当作当前代码状态。活动图纸下只读回执契约7/7通过，不能替代绘图验收。[本次结果及待修复项](../validation/2026-11-25-original-joint-regression.md)。此前原稿成功为另一轮历史结果。

2026-11-25 执行证据适配：连接声明支持 `autocad-backend-evidence/1` 的 COM 服务后，执行层按操作白名单使用新回执；模型继续调用受控 CAD 工具。程序在派发前持久化请求，并核对 instance/document/request 身份、原生 ACK、观测阶段及实体集合。未覆盖的多段线、图层等仍走旧入口并核对工作图身份，不能宣称获得相同回执保证。旧服务继续兼容；已声明但不完整的契约会拒绝连接，派发失败不切回旧入口重试。

文档名称只是标签；同名不同 ID 拒绝写入，同 ID 的 SaveAs 名称变化不转移所有权。状态区分缓存标签与最近一次显式身份观察，COM revision 仍不支持。新建图纸不要求先有活动图；只有本连接新建且验证身份的工作图获得写入资格。

| 新回执的有效证据 | 执行层处理 |
| --- | --- |
| `not_dispatched`，未调用原生接口且无副作用声明 | 派发前失败，不冻结；修正后使用新的请求 ID |
| 原生全部 ACK，随后 `observation_failed` | 已提交、观测失败；原连接且原工作图可只读对账 |
| 无 ACK、矛盾/错身份/缺失回执、派发超时 | unknown，冻结；不重放、不自动解锁 |

支持新契约时主 Agent 可调用 `cader_cad_execution_status`，只查询本连接记录的原请求，不接受模型指定任意请求 ID。终端明确显示“只读执行记录查询，写屏障状态不变”；查无、过期、重启或错身份都不证明未执行。该入口尚不自动提升未知操作的结果。截图仍须验证独立的打印状态恢复回执，新执行 ACK 不能替代恢复证明。

显式契约检查：`pnpm live-smoke --mcp configs/mcp/AutoCAD.local.yaml --execution-evidence`。不调用付费模型、不提交有效绘图操作、不接管现有图纸；仅做真实服务发现、显式文档只读观察、故意缺参的原生前拒绝及 journal 反例。没有活动图纸时文档身份检查为未执行，报告非零退出；其他已执行检查仍保留。它不是绘图或质量验收。[实现、真实结果与限制](../validation/2026-11-25-cader-execution-evidence.md)。

2026-11-25实测：原始复杂电路手稿在真实模型/AutoCAD中12/12通过，含安全响应/预算续跑；额外原生DWG只读重开、8网、9处人工确认标注及源符号轮廓检查通过。这是一个有真实确认的参考案例，不代表任意图OCR或物理比例尺认证。CLI默认保存验文件头/hash及保存后CAD查询，原生重开是本次额外回归。[证据及限制](../validation/2026-11-24-reference-circuit-fix.md)。

dev.12：手稿电路使用模型规划的组件、具名端口及外部netlist；三端器件和分支不再强制满足串联闭环。Harness逐组件、网络和标注批次调度，每单元实际读回登记，全部完成后仍需几何、拓扑、源图对照和DWG验收。登记进度不等于验收通过；终端显示当前单元和截断续跑次数。

源标注单元附转换后的位置框及字号建议，绘制后需核对实际文字边界、不压器件。纯标点的极性/箭头由组件单元表达，不在标注单元重复绘制，也不擅自要求文字实体数量。活动单元只携带本单元数据，不再重复整份源图报告；完整证据仍保留。

参考电路的明确标注确认按最多4项分段调度，然后处理连接确认和验收规划。内部规划工具可选择`source_layout:true`并提交条件，引用模型已观察的对象/源网，避免复制整份图谱。程序记录近似图像端口投影到组件边界的调整，在审批前执行相同计划校验；这是语义布局引用，不是CAD操作序列或物理比例尺，完整自定义计划仍可用。

每个组件还收到原图`source_appearance`及封存`appearance_requirements`；抽象kind不能覆盖实际轮廓、填充、极性或箭头，不能擅自替换为仅功能相似的制式。视觉模型仍可能漏检，通过的模型报告不单独证明符号完全忠实。

各绘图单元都收到封存的可测条件及所需图层；setup创建这些层，组件和标注遵守计划的显式图层约束。TEXT、SYMBOL等示例名不能覆盖已批准计划。

单次模型输出仍为8192 token。绘制/修正输出截断、模型响应格式损坏或模型响应超时时，每个独立绘图单元最多自动恢复2次（无单元的任务仍为全任务2次）：保存账本、核对原连接和图纸、读回当前实体，只生成未完成的小批（质量任务Patch最多8项）。原生CAD超时不重放。未知写入、读回失败、连接/图纸变化或总预算耗尽时停止。单元共享轮预算，不能借新单元重置额度；默认任务上限为400次累计模型步骤、30分钟、16次Agent主动委派，工具/CAD/Token累计限额仍有效。API单次请求超时保持不变。自动续跑只限原进程，`/quality resume` 对渐进任务可安全续绘，其他任务保留原重验语义。

规划确认单元也共享执行轮额度，不因新单元重置。CAD视觉报告最多两轮格式尝试、每轮最多4次模型请求，复用同次截图；仍无有效报告保持待验。

内部源图复核按原有有界阶段单独预留次数（最多48：片段观察2、初读2、器件清点1、源网2、标注清点1、首轮8批、逐标签重试32），不占Agent委派槽。最终视觉继续受截图次数/格式修复上限控制；各阶段仍共享同一任务Token、时间和成本上限。视觉受控异常时，仅在原绑定、已知写入、执行层新鲜读回及文件保护允许时保存待验稿；未知写入仍不保存。

追踪电路源网前，先独立整图清点器件，包括无标注符号，按位置/端子数量核对覆盖。保留已有端子索引；补入器件的连接先记未知，必须实际追线。原有器件无法对齐时以`SOURCE_COMPONENT_INVENTORY_FAILED`阻止绘图。此检查独立于文字清点，不保证每次视觉解释均正确。

程序独立核对原图端子分组，并清点所有标注（同值不同位置分别保留），按不确定项优先每批最多4处裁图复核，再对未确认项扩大范围复核一次。仍不清楚的标注或连接保持待验证，不能猜值交付。`series_cycle`仅适用明确的简单两端串联闭环；netlist验证实际直线导线的外部连接，纯交叉不自动接通，声明内部交叉接点还需实际小圆标记。它不模拟晶体管电气行为，也不证明电路可正常工作。

明确源观察彼此冲突时，绘图前须用已有的有界局部复核仲裁；原分组获得佐证可恢复，未佐证的新分组不能直接封存。历史分歧仍须最终源图对照。最终明确源分区反驳封存计划时，Scheduler保存待验并停止按旧契约做几何修正，即使原生几何尚未通过。

后续明确的源读取可以纠正初读疑点，其他不确定关系仍待验；仅双边明确的关系作为硬冲突，有界局部复核保留已明确分组。

源网复核动态提供`membership`：每个已有端子均为必填属性，程序从一端子一连接组的映射生成网表，并核对补报器件端子。`SOURCE_NET_REPORT_INVALID`表示复核未提交有效结构报告，不等于已证明手稿模糊；源关系仍有冲突或不确定则另报`SOURCE_TOPOLOGY_UNCERTAIN`。

需要最终源图拓扑对照时，Vision通过`source_topology`报告原图端子分组，程序与CAD分组及原生验证状态比较。源分组明确匹配且CAD关系已证明时，不能再以T接点缺少额外圆点或CAD微小间隙在像素上不可辨来否定该条件；源图确实不清或分组不匹配仍不通过。重叠缺陷附导线ID及区间，便于局部修正。规划每次运行最多2次补充裁图，已附原图和独立观察仍可用。

模糊标注可随原请求补充明确确认；程序记录请求原文、原图hash/位置及原OCR读数，不把人工确认冒充OCR成功。网表的uncertain不等于确定断开：仅当其他明确端子关系一致时才可保留待验候选；最终必须通过专门的`source_topology_fidelity`原图对照条件。仍有明确冲突或最终视觉不确定时不能完成。最终评审附对应原图局部及其坐标变换，复用同次CAD截图。

批量标注重读只返回索引/文字/确定性，不重新估计位置框；单项复核可修正原图坐标框。每次读取最多3次模型请求，格式修复耗尽保留uncertain。随后真实用户确认可解决任务证据，但原读取及失败状态保留，明确记为人工解决，不算OCR成功。每次源读取补充裁图最多2次。

两份标注观察一对一关联，以独立清点框作为裁读目标，不再用偏移旧框扩张到邻近文字。大小写折叠仅用于关联读数，不能证明SI值；字面冲突仍需重读或真实确认。

请求含明确确认时，规划必须逐项审定剩余不确定标签；显式`补充确认`、`标注确认`或`label clarification`还要求审定所有必要标签，包括clear读数，未涵盖索引说明原因并保留原certainty。确认工具串行执行，持久化失败回滚。适用值绑定真实原文，不涵盖的索引显式记为`unconfirmed`及理由，仍保持待验。原始观察事件为不可变快照。图片中的符号不等于用户要求CAD图块；未请求的块引用数量门槛在绘图前拒绝。

源连接有歧义时，可在请求中追加`连接确认：`（或`connection confirmation:`）及实际确认的关系。封存计划前，Agent必须通过`cader_confirm_source_connections`绑定逐字原文和源端子，或记录不能适用的原因。当前仅支持确认合并，不支持拆分网络；未覆盖的疑点仍待验。独立源网复核收到确认，最终报告分别保留原始读取和确认后的分组。人工确认不解除CAD未知写屏障，不授权接管其他文档，也不冒充纯图像识别成功。

电路重绘中的“手绘”默认描述输入介质；仅在用户明确要求时，才将粗糙笔触或手写字体列为输出条件。最终视觉独立对照源图和CAD，不附先前模型的判断意见，减少结论诱导。

预算续轮后，待派发Patch若遇到有账本证明的派发前拒绝，模型会收到真实部分结果并重新规划缺失操作。仅在原连接、原图纸且账本未冻结时允许；已确认叶操作不重放，未知原生结果仍停止。失败操作的预算预留不退还。

符号必须实际接到声明端口；多段线bbox不能代替端点证据。已证实的同坐标端口允许直接接触，不画零长度导线。最终Patch可用`unit_complete`请求程序读回登记，不必额外一轮模型确认；缺少端口时返回已确认结果和缺失项，继续补齐而非重放。

Cader CLI 是基于 DeepSeek Harness 的 CAD Agent 终端：在一个持续会话中描述任务、选择模型和技能、引用图片、查看 CAD 状态，或用单次命令接入脚本。

本手册随代码在同一仓库维护，描述当前实现。设计提案与待开发功能见[开发路线](../development/roadmap.md)。

dev.11 将视觉工具的业务结果与控制交接分开：`× cader_review_cad_view` 表示视觉缺陷，`!` 表示截图/读回失败、报告无效、裁切或不确定；仅有效pass报告显示 `✓`，且任务仍须通过Harness独立验收。`/quality`及历史状态分别报告截图尝试和已准入的视觉模型请求步骤；截图失败不会被算成已调用视觉模型，也不等同于已付费次数。

配合更新后的独立AutoCAD-MCP，截图在改动打印参数前预检，并在恢复后读回核对。只有完整、匹配本请求/图纸/路径的原生证据证明未修改或已恢复，失败才保持待验证而不冻结；其余情况继续保护写入。当前捕获要求模型布局，纸布局会在变更前拒绝，不自动切换用户布局。重启CLI及其MCP子进程后新行为生效；历史unknown屏障不会因此解除，旧图不会自动接管。见[原始绘本真实回归](../validation/2026-11-24-capture-restoration-fix.md)。

dev.10 的质量任务支持原进程内自动续轮：单轮额度将尽时停止派发、读回并保存检查点，在同一任务/连接/工作图/授权下继续。整批 Patch 先预留父入口及全部子操作的额度，额度不足时整批不派发；下一轮由 Scheduler 通过原工具执行仅未派发的请求，再让主 Agent 继续推理。已确认和未知写入均不重放；连接/图纸变化、读回失败或 unknown 阻止自动续写。视觉或视觉后的读回失败也会立即交回 Scheduler，不能留在绘制阶段盲改。

在 [`configs/runtime.yaml`](../../configs/runtime.yaml) 中，`max_tool_calls: 100` 是单执行回合额度；`max_task_tool_calls: 600` 为任务总工具额度（含 Patch 父/叶及视觉工具），`max_cad_operations_per_round: 64` / `max_cad_operations: 400` 分别限制单轮/任务 CAD 写请求；计数是派发前保守预留，不是成功实体数。`validation_tool_reserve: 8` 给验证保留工具额度。Patch schema 按单轮容量动态缩小，最多32项。总工具/CAD/回合上限不会随续轮重置；`max_execution_rounds: 12`、`max_task_model_steps: 400`、默认总任务时间30分钟继续约束整个任务；`max_model_steps: 100` 仍用于普通调用。

`max_task_tokens: 2000000` 根据服务商已报告用量停止后续模型/工具请求，用作成本代理；不是精确货币额度，也不能撤销正在执行的付费请求。CLI 显示“预算检查点 / 自动续轮 / 任务总限额暂停”；完整读回、原连接标识、已确认操作、未派发队列与预算记录在当前任务 `quality.json`。总限额暂停仍未通过验收。自动续跑限于原进程内；重启不恢复写授权，`/quality resume` 只在原有效绑定下继续渐进未完成区域或安全重验，不能重放已确认绘图或绕过屏障。

显式真实验收可用 `pnpm live-smoke --mcp configs/mcp/AutoCAD.local.yaml --quality --round-cad-budget 4 --task "新建图纸，画10个互不重叠的圆并验证"`。`--round-cad-budget` 仅用于 `--quality`，范围1–64；只降低本次真实测试单轮 CAD 额度，报告还要求实际发生自动续轮。命令调用付费模型与真实 AutoCAD，并在私有测试工作区绘图；不是离线测试。详见[实现与实测](../validation/2026-11-24-budget-continuation.md)。

## 目录

- [安装与启动](#install)
- [第一次对话](#first-session)
- [交互命令](#slash-commands)
- [文件引用、快捷键与 Shell](#interaction)
- [模型、MCP 与 Skill 配置](#configuration)
- [单次命令与脚本](#commands)
- [会话与数据](#sessions)
- [CAD 能力与验收](#cad)
- [常见问题](#troubleshooting)
- [更新与反馈](#updates)

<a id="install"></a>

## 安装与启动

### 环境要求

| 依赖 | 要求 |
|---|---|
| Node.js | 24.9.0 或更新版本 |
| pnpm | 11.28.5；以下安装示例要求 Corepack 已可用 |
| Git | 获取、更新源码 |
| AutoCAD 与 AutoCAD-MCP | 仅真实 CAD 操作需要；使用独立的 MCP 环境 |
| uv / Python | 可选，供 Python MCP 诊断使用 |

当前采用**源码构建与本地启动器**，尚未发布可通过 `npm install -g` 安装的公共包。启动终端、查看帮助和离线 smoke 不需要模型密钥或 AutoCAD。

### Windows PowerShell

确保支持的 Node.js 已在 PATH 中，再执行：

```powershell
git clone https://github.com/codesknight/Cader.git
cd Cader
corepack.cmd enable
corepack.cmd prepare pnpm@11.28.5 --activate
pnpm.cmd install --frozen-lockfile
pnpm.cmd build
.\cader.cmd
```

使用 `.cmd` 可避免 PowerShell 将 `pnpm` 解析到被执行策略阻止的 `pnpm.ps1`，无需放宽执行策略。

要直接输入 `cader`，将启动器安装到**已经在 PATH 中**且当前用户可写的目录。例如，仅当下列用户目录已在 PATH 中时：

```powershell
pnpm.cmd run cli:install --bin-dir "$env:USERPROFILE\.local\bin"
cader --version
cader
```

安装器不修改 PATH，不覆盖其他来源的同名启动器，并拒绝可能遮蔽 CMD 的现有 `cader.ps1`。没有合适目录时，继续使用仓库内 `.\cader.cmd`。
启动器指向当前源码目录，移动或删除仓库后需重新安装。若本仓库已准备 `.cader/tools/node-v24.9.0-win-x64/node.exe`，Windows 启动器可优先使用它；全新克隆不会自动下载该运行时。

### Linux / macOS

```sh
git clone https://github.com/codesknight/Cader.git
cd Cader
corepack enable
corepack prepare pnpm@11.28.5 --activate
pnpm install --frozen-lockfile
pnpm build
pnpm exec cader
```

本手册后续示例用 `cader` 表示已安装的入口；未安装全局启动器时，Windows 替换为 `.\cader.cmd`，Linux/macOS 替换为 `pnpm exec cader`。除交互会话的工作目录切换外，命令示例均在仓库根目录执行。

<a id="first-session"></a>

## 第一次对话

首次创建根 `.env`，已有文件请直接编辑：

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Linux/macOS 对应命令为 `test -f .env || cp .env.example .env`。在本机编辑器中填写 `DEEPSEEK_API_KEY`，不要提交或分享 `.env`；也可以由进程环境提供。自然语言任务与 `/compact` 会调用模型并产生费用。

运行 `cader` 后，在彩色 CADER 标识下输入：

```text
/help
/model
/skills list
/domain electrical
说明检查一张电路图时，需要确认哪些符号、文字和连接关系。不要调用工具。
/context
/exit
```

这是输入示例，模型回答不保证逐字相同。首次真实 CAD 使用前，先完成下文的 MCP 配置。启动时自动连接 `configs/mcp/AutoCAD.local.yaml`（若存在），显示服务连接状态、发现与暴露的工具数量。COM 状态的 `not_probed` 不代表已经探测到 CAD 版本；执行实际 CAD 工具才会建立原生连接。

| 启动方式 | 行为 |
|---|---|
| `cader` | 在交互终端中持续运行；非 TTY 输入输出时显示帮助，退出 0 |
| `cader chat --workspace "路径"` | 在指定工作目录进入会话，目录必须存在 |
| `cader chat --stdio` | 显式接收管道文本；仍输出面向人的文字，Shell 无法获得交互批准 |
| `cader --help` / `cader --version` | 不加载项目配置、不调用模型或 MCP |

<a id="slash-commands"></a>

## 交互命令

Slash 命令在 Cader 会话内部输入。尖括号表示需要替换的参数，方括号表示可选参数；输入时不要保留这些括号。

| 命令 | 用法与当前行为 |
|---|---|
| `/help` | 查看命令及快捷键 |
| `/open <路径>` | 选择 PNG/JPEG 供后续对话使用；DWG 仅登记元数据，明确返回 `CAD_OPEN_UNAVAILABLE`，未在 AutoCAD 中打开 |
| `/cd [路径]` | 查看或切换工作目录，清空原附件引用；不改变父 Shell 目录 |
| `/status` | 查看目录、模型、权限、MCP连接与工作图绑定；COM仅返回生命周期状态 |
| `/model [ID]` | 列出或选择已配置模型，例如 `/model MainAgent`；只影响当前主会话模型选择 |
| `/mcp list` | 列出配置文件 |
| `/mcp barrier` | 只读核对旧缺参屏障、原始审计及当前工具schema，显示人工复核资格 |
| `/mcp resolve` | 仅用户可发起的旧缺参复核；证据符合且明确确认后归档原屏障，要求新建工作图 |
| `/mcp use <配置路径>` | 选择 MCP 配置，例如 `/mcp use configs/mcp/AutoCAD.local.yaml` |
| `/mcp tools` / `/mcp off` | 发现服务工具或禁用后续 MCP 连接；发现工具不等于授权 Agent 使用全部工具 |
| `/skills list` | 查看主 Agent 可见的 Skill |
| `/skills use <名称>` / `/skills off` | 选择或取消预加载；角色可见的 Skill 目录仍可按需加载 |
| `/domain [ID]` | 列出或选择专业指导，当前为 `general`、`electrical` |
| `/context` | 查看文字 token 估算、最近 provider usage 及引用数量；估算不含图片和工具 token |
| `/compact` | 调用模型生成摘要，保留原对话；该请求关闭工具、MCP 与委派，失败时保留原上下文 |
| `/clear` | 保存旧会话，开始空白会话，保留模型等偏好 |
| `/resume [会话ID]` | 列出或恢复可见对话、摘要和选择，不重放工具、Shell 或 CAD 请求 |
| `/undo` | 通用撤销返回 `CAD_UNDO_UNAVAILABLE`。本会话的端子修复副本另用 `/drawing --undo-terminal` |
| `/checkpoint` | 保存会话及工程引用哈希清单；不备份 DWG 或创建 CAD 数据库恢复点 |
| `/permissions [模式]` | read-only / ask（默认）/ workspace-write / full-access；另支持 shell ask / shell deny |
| `/quality` / `/quality resume` | 查看质量阶段及未完成项；同一连接安全重验，不重放绘图，累计最多3轮修正 |
| `/exit` | 保存会话并退出 |

上表按子命令展开，包含 17 个 Slash 根命令。MCP连接跨轮保持；`/mcp off`、切换配置、工作目录、清空/恢复会话或退出时释放。恢复会话重置为 ask，不恢复 CAD 写入绑定；新连接必须新建工作图。

| 模式 | 查询 | 工作图绘制/编辑 | 删除、覆盖 |
|---|---|---|---|
| read-only | 自动 | 拒绝 | 拒绝 |
| ask（默认） | 自动 | 每次审批 | 每次审批 |
| workspace-write | 自动 | 本连接工作图内自动 | 审批 |
| full-access | 自动 | 本连接工作图内自动 | 授权范围内自动 |

CAD写入只作用于本连接通过 `new_drawing` 新建的工作图；不继承桌面既有图纸的写权限。保存工作区外路径在 workspace-write 下仍需审批。写后查询实际实体；失败或结果不明保留 `.cader/locks/managed-write.json` 并冻结，当前 COM 无请求日志自动对账，需人工检查原记录与图纸，不删除锁后重试。另一固定计划调度器共用写锁。

<a id="interaction"></a>

## 文件引用、快捷键与 Shell

### 引用图片与图纸

```text
评估 @benchmark/fixtures/vision-calibration.png 中可直接确认的信息。
/open "tests/images/我的参考图.png"
列出当前参考图中不可读或需要局部放大的区域。
请记录 @drawing.dwg 的文件身份，不要推断其中的实体。
```

除仓库内的校准图外，上述文件名是示例，使用前替换为当前工作区中的真实文件。

- 支持 `@draft.png`、`@"路径有空格.jpg"`、直接粘贴本地 JPG/PNG 路径和 `/open <路径>`。显式选择的外部图片会复制为工作区 `.cader/references/` 下的哈希快照，不扩大 Agent 文件/Shell 权限；含空格路径须加引号。DWG 引用仍须位于工作区内。
- PNG/JPEG 上限为 10 MiB、4000 万像素；当前每轮最多一张活动原图，新图会替换它。图片选择会保留到后续轮次，发送给配置声明支持图片的模型。
- DWG 上限为 64 MiB，只校验文件头并记录大小与 SHA-256，不解析图纸内容。PDF 尚未支持。
- 每轮前复核已选快照哈希，快照变化后要求重新选择；外部原文件变化不会暗中替换已选图片。`/cd` 清空引用和未完成重绘请求。图片、Skill 与 DWG 引用均不授予写权限。

```text
根据 "D:\sketches\draft.jpg"，新建空白图纸复现图中符号、可读文字和连接，保存为 result.dwg。
```

也可先 `/open "D:\sketches\draft.jpg"`，再发送绘图任务。未提供图片时会保留请求并提示选择；随后输入路径或 `/open` 后说“继续”，无需 GUI 上传。程序先读取手稿结构，再规划/绘图，对照原图和真实 CAD 截图验证，最后报告实际 DWG 路径。未指定路径时在工作区生成唯一文件名。批准任务包含该目标的新文件保存，覆盖其他或已改动文件仍另行审批。只有质量和文件检查均通过才完成；未通过但可安全保存时生成明确标记的待验稿，不把它当合格成品。

同一连接内说“继续”或 `/quality resume` 可继续未完成重绘，保留原始需求、原图哈希、目标和修正上限，不重放已确认几何。已经完成的任务不会因“继续”重复绘图。重启/重连不继承旧 CAD 写权限，也不解除未知写屏障。

### 快捷键

| 按键 | 行为 |
|---|---|
| Tab | 补全 Slash 名称、`@` 引用及 `/open`、`/cd` 路径；含空格的路径自动补引号 |
| ↑ / ↓ | 查看本进程输入历史 |
| Esc | 中断运行中的任务；空闲时清空当前输入 |
| Ctrl+C | 运行中请求中断并等待清理；空闲时退出 |
| Ctrl+D | 关闭输入并退出 |

取消后会等待当前运行清理完成，不自动重放请求。支持 VT 的终端提供完整编辑体验；`TERM=dumb` 使用简化输入。

### 执行用户 Shell

```text
!dir
/permissions shell deny
/permissions shell ask
```

`!` 仅响应用户直接输入，逐条展示命令与工作目录，输入 `y` 批准本次执行；默认拒绝。Windows 使用 PowerShell，Linux/macOS 使用 `/bin/sh`。
命令以本机账号执行，**不是沙箱**。用户 `!` 命令与 Agent 的 `cader_shell` 分开：前者始终逐条审批且输出不入模型上下文；后者输出回传模型，在 read-only 禁止，ask/workspace-write 逐条审批，full-access 自动执行。`shell deny` 隐藏 Agent Shell 并禁止用户 Shell。
执行时间上限为 30 秒，输出上限为 64 KiB；取消针对本次进程树，已有副作用不自动回滚。管道会话不批准 Shell。

<a id="configuration"></a>

## 模型、MCP 与 Skill 配置

所有可维护配置位于仓库 `configs/`，密钥来自根 `.env` 或环境变量。修改配置后重启终端。

| 路径 | 用途 |
|---|---|
| [`configs/models/`](../../configs/models/) | 模型地址、名称、`api_key_env`、输入能力与生成参数 |
| [`configs/runtime.yaml`](../../configs/runtime.yaml) | 注册 profile、预算、只读工具和委派限制 |
| [`configs/mcp/`](../../configs/mcp/) | 独立 MCP 进程的启动与环境引用 |
| [`configs/skills/catalog.yaml`](../../configs/skills/catalog.yaml) | Skill 名称、角色可见性与资源注册 |
| [`configs/domains/catalog.yaml`](../../configs/domains/catalog.yaml) | 专业指导目录 |
| [`configs/prompts/static/`](../../configs/prompts/static/) | 稳定统筹与角色提示词 |

### 选择模型

| 配置 ID | 当前模型 | 声明输入 |
|---|---|---|
| `MainAgent` | `deepseek-flash` | 文字、图片 |
| `SubAgent` | `deepseek-v4-pro` | 文字 |
| `VisionAgent` | `deepseek-flash` | 文字、图片 |

```text
/model SubAgent
/model MainAgent
```

配置通过 `api_key_env: DEEPSEEK_API_KEY` 引用凭据，当前 `base_url` 为 `https://api.deepseek.com`。不要在 YAML 中填写密钥值。
`/model` 不改变子 Agent 的模型配置或工具权限；只有主 Agent 可委派，最多 5 个并行子 Agent、深度 1。模型声明支持图片不等于图片识别准确度已通过验证。

### 连接 MCP 与自然语言绘图

先复制示例，已有本机配置请直接编辑：

```powershell
if (-not (Test-Path configs/mcp/AutoCAD.local.yaml)) {
  Copy-Item configs/mcp/AutoCAD.example.yaml configs/mcp/AutoCAD.local.yaml
}
```

按独立 AutoCAD-MCP 环境设置 `command` 为其 Python 可执行文件，设置 `cwd` 为该项目目录；相对 `cwd` 以 YAML 所在目录解析。启动所需 CAD 后，在 Cader 内输入：

```text
/mcp use configs/mcp/AutoCAD.local.yaml
/mcp tools
/status
只读取当前图层并总结，不修改图纸。
```

MCP 配置路径以 Cader 配置根目录为基准，须在其中。普通 profile 与受控 HTTP profile 用途不同，不能互换；`/mcp use` 不自动启动 AutoCAD 或切换后端。

受控检查点服务可选配置 `checkpoint_timeout_ms: 600000`（范围 1000–1800000 毫秒）。仅 `execute_observed_operation` 中的 `fork_checkpoint`、`get_checkpoint_snapshot` 使用此等待时间；普通工具仍使用 `tool_timeout_ms`，未配置时沿用普通超时。大图完整 Native 快照可能需要数分钟。超时仍须保留未知结果和原连接进行对账，不自动重放、重连或解除写屏障；此选项不提供后台任务或跨连接恢复。

也可用短文件名 `/mcp use AutoCAD.local.yaml`；配置选择后在 `/mcp tools`、状态查询或下一轮任务建立连接。发现44个工具不代表全部开放：当前动态执行审核普通 COM 工具的子集，不开放不匹配的 HTTP 原子接口、VQA 或任意脚本入口。

```text
/permissions ask
新建空白工作图，在红色图层上画100×60矩形和中心半径15的圆，然后查询验证。
把刚才的圆向右移动5个单位，保存为工作目录下 test.dwg。
```

模型自主选择工具，程序展示具体参数并等待 `y`；新建空白图无需提供已有DWG或参考图。模型还可使用 `cader_read_file`、`cader_write_file`、`cader_edit_file`、`cader_glob`、`cader_list_files` 和受控 Shell。文件工具限工作区、64KiB文本，排除 `.env*`、`.git`、`.cader` 与CAD文件；覆盖和Edit需要审批（full-access除外）。Glob跳过符号链接及私有目录。Shell是用户显式授权的本机通道，不提供文件沙箱保证。
当前 Agent 仅暴露已审查的后端状态、图层、符号库读取工具；工具发现清单可能更长。

### 使用 Skill 与专业指导

```text
/skills use cad-redraw-review
/domain electrical
评估 @benchmark/fixtures/vision-calibration.png，区分可确认事实与未知信息。
```

| 内置 Skill | 选择方式 |
| --- | --- |
| `progressive-drawing` | 大图、复杂任务、显式分阶段、渐进式检查点续跑，或符合条件的整图源门失败时自动启用。主 Agent 和 VisionAgent 按阶段加载资料。 |
| `cad-execution` | 无参考图、未手动指定 Skill 时，作为 CAD 质量流程的默认指导。 |
| `cad-redraw-review` | 渐进式路径之外，有授权图像且未手动指定 Skill 的任务默认加载。 |
| `electrical-quality` | 验收计划识别为电气原理图后加载的领域指导。 |
| `cad-inspection` | 主 Agent、通用子 Agent 和视觉角色可按需读取，指导只读 CAD 检查。 |

`/skills list` 显示当前角色可见的 Skill，`/skills use <名称>` 设置手动预加载，`/skills off` 清除手动选择。Scheduler 会继续加载任务当前阶段必需的资料。新增 Skill 须在目录中显式注册。

渐进式修正中，同一几何组在一个修正回合内第二次因源图支持不足被拒绝时，程序在该提案派发 CAD 前交回 Scheduler，保留该组待验状态，并继续可处理的其他范围。
Skill 和专业指导用于规划与检查，不授予 Shell、COM 或 CAD 写权限。详细配置见[模型与 MCP 指南](../development/model-configuration.md)。

<a id="commands"></a>

## 单次命令与脚本

### 命令总览

| 命令 | 用途 | 模型 / CAD 调用 |
|---|---|---|
| `cader --help` / `cader --version` | 帮助 / 版本；别名 `help`、`-v` | 无 |
| `cader chat [--workspace <目录>] [--stdio]` | 持续会话 | 按实际输入决定 |
| `cader doctor` | 检查 Node 版本，不是完整 CAD 诊断 | 无 |
| `cader models` | 显示模型配置及凭据是否设置，脱敏输出 | 无 |
| `cader skills list` | 列出主 Agent 可见的技能 | 无 |
| `cader skills show <名称> [--resource <ID>]` | 读取已注册正文或资源 | 无 |
| `cader exec "<任务>" [选项]` | 单次自然语言任务，默认 ask；非交互时需要审批的调用拒绝 | 调用模型；可选 MCP |
| `cader harness-smoke` | 离线 DSH 组件检查；pnpm 脚本名为 `smoke` | 无真实模型/CAD |
| `cader live-smoke --mcp <配置> [--image <图片> --expected-image <JSON>]` | 固定只读诊断，图片期望参数可选 | 真实模型及所选 MCP/CAD |
| `cader cad-contract` | 导出受控 CAD 契约 | 无 |
| `cader cad-test --backend http --mcp <配置> --plan <JSON> --output <DWG> [--authorize-write]` | 已审查固定几何的受控闭环 | 无模型；授权后真实 CAD 写入 |
| `cader cad-reconcile --run <运行目录> --mcp <配置>` | 查询未知请求结果，不重放或解锁 | 所选 MCP |
| `cader assessment-check --assessment <JSON> --expect <JSON>` | 独立事实和抽象连通图检查 | 无 |

### 单次任务与图片区域

```powershell
cader exec "读取图层并总结，不修改图纸" --mcp configs/mcp/AutoCAD.local.yaml
cader exec "评估图中信息" --skill cad-redraw-review --image benchmark/fixtures/vision-calibration.png
cader exec "检查左上区域" --image benchmark/fixtures/vision-calibration.png --crop 0,0,128,128 --rotate 90
```

裁剪示例须匹配所选原图尺寸。`exec` 支持 `--permissions read-only|ask|workspace-write|full-access`、`--mcp`、`--skill`、`--image`、`--crop x,y,w,h`、`--rotate 0|90|180|270` 和 `--intent assess|redraw`；先按原图像素裁剪，再顺时针旋转。exec无交互审批；需要自动绘图时显式选 workspace-write，并在同一任务先新建工作图。
`assess` 为默认；`redraw` 需要 `--image`、可用 MCP 和写权限，走同一源图/新图/文件质量流程。只读或无图时仍返回 `blocked / WRITE_CAPABILITY_UNAVAILABLE`。示例：`cader exec "根据参考图新建空白图纸重绘，保存为 result.dwg" --intent redraw --image draft.jpg --mcp configs/mcp/AutoCAD.local.yaml --permissions workspace-write`。非覆盖的工作区文件可自动保存；需要审批的操作在 exec 中不会自动批准。
交互会话的 `/model`、`/mcp`、`/skills` 选择不影响另一次 `exec`，单次任务从配置及本次参数装配。

### JSON 与退出码

需要严格 JSON 时直接使用构建后的入口，避免 `pnpm run cader` 的构建日志混入：

```powershell
node apps/cli/dist/index.js exec "说明检查步骤，不调用工具"
```

单次任务报告为 stdout 的一个 JSON 对象，启动异常为 stderr 的脱敏 JSON，帮助为普通文本。交互终端和 `chat --stdio` 不是稳定 JSONL 接口。

| 退出码 | 意义 |
|---|---|
| 0 | 命令正常或运行成功；只读任务可能仍为 `task_status=unverified` |
| 1 | 运行、配置、模型或连接失败 |
| 2 | 参数或命令错误 |
| 3 | 业务阻塞或验收未通过；`cad-reconcile` 保留冻结状态，也返回 3 |

同时读取 `run_status`、`task_status`、`verification`、`blocked_reasons` 与 `artifact`。`ok=true` 或模型正文不能证明已生成并验收 DWG。

<a id="sessions"></a>

## 会话与数据

```text
/context
/compact
/checkpoint
/resume
/resume session-00000000-0000-0000-0000-000000000000
```

最后一行是 ID 格式示例，实际使用 `/resume` 列出的 ID。`/clear` 保存原会话并新建空白会话；恢复不会重放任何操作。

| 位置 | 内容 |
|---|---|
| 配置根 `.cader/sessions/` | 可见对话、摘要、配置选择与引用身份；Shell 审计事件单独记录 |
| 配置根 `.cader/checkpoints/` | 会话与工程引用清单，不是图纸备份 |
| 当前工作目录 `.cader/runs/` | Agent 事件与任务验证报告 |
| `.cader/artifacts/` | 显式指定的私有输出目录；固定 CAD 测试在此保存 DWG |

交互配置根从当前目录向上发现 Cader 配置，或回到启动器所在仓库；`/cd` 仅切换工作目录。不要把这理解为任意项目配置合并或工程初始化。
可见用户输入和模型正文可能包含项目内容；即使凭据已脱敏，也应将 `.cader/` 保持私有。图片会在明确的模型调用链路中发送，运行记录可能包含附件；原始资料和完整会话不要随 Issue 上传。

<a id="cad"></a>

## CAD 能力与验收

交互 Agent 与 `exec` 默认 ask。真实文本模型已经自主完成新建、建层、直线/矩形/圆、移动圆、保存DWG与独立查询验收，见[执行验收](../validation/2026-11-20-agent-execution.md)。另外，固定计划调度器仍保留其HTTP保存/重开验收；COM动态路径尚无受控重开能力，不将两条链路的验收混用。

显式真实模型/真实CAD验收命令（会付费、创建新工作图并保存到私有运行目录；仅审批CAD操作）：

```powershell
pnpm live-smoke --mcp configs/mcp/AutoCAD.local.yaml --execution
```

高级集成测试先参照[受控执行指南](../development/cli.md#controlled-execution)，配置专用 HTTP profile、认证 Bridge 和新的输出文件名。此命令会真实写入新工作图，仅在准备好环境并决定执行时运行：

```powershell
cader cad-test --backend http --mcp configs/mcp/AutoCAD.managed.local.yaml --plan benchmark/fixtures/managed-geometry.plan.json --output .cader/artifacts/geometry-001.dwg --authorize-write
```

`--backend http` 是能力要求，不会自动切换服务端后端。仅允许审核哈希对应的固定计划；默认不覆盖文件。未知写入结果会冻结后续写入，只按原请求对账，不自动重放，也不要删除锁后重复提交。

尚未开放：任意既有 DWG 受控编辑、COM受控重开、CAD 撤销、CAD 快照恢复、图片到 DWG 的完整闭环、稳定 RunEvent JSONL、公共 npm 发布。
边界和证据见[受控写入设计](../architecture/controlled-writes.md)、[真实固定几何报告](../validation/2026-11-19-cader-cli-real-loop.md)和[交互终端验证](../validation/2026-11-19-interactive-terminal.md)。

<a id="troubleshooting"></a>

## 常见问题

| 现象 / 错误 | 处理方式 |
|---|---|
| `pnpm.ps1` 被禁止运行 | 使用 `pnpm.cmd`、`.\cader.cmd`；无需修改 PowerShell 执行策略 |
| 找不到 `cader` | 先在仓库运行 `.\cader.cmd` 或 `pnpm exec cader`；检查本地启动器目录是否已在 PATH 中 |
| Node 版本过低 / 尚未构建 | 检查 `node --version`；使用 Node >=24.9，执行安装及 `pnpm build`；便携 Node 不是克隆自带依赖 |
| 启动器安装 `EPERM` | 选择当前用户可写且已在 PATH 的目录，或继续用仓库启动器 |
| `QUOTA` / `ACCOUNT_QUOTA` | 检查 provider 余额、配额与模型权限；不能据此认定 MCP 不通 |
| `AUTH` / `RATE_LIMIT` | 检查凭据与端点，或等待限流恢复；不要在 Issue 粘贴密钥 |
| `CONFIG_NOT_FOUND` / `CONFIG_INVALID` | 单次命令从仓库根执行；检查模型/MCP/Skill YAML、环境引用与图片限制 |
| `MCP_CONNECTION_FAILED` | 检查独立 MCP Python、`cwd`、启动环境及服务端 stderr；普通与 managed profile 用途不同 |
| `MODEL_IMAGE_UNSUPPORTED` | 切换到声明图片输入的 profile，例如 `/model MainAgent` |
| `REFERENCE_CHANGED_RESELECT_REQUIRED` | 文件内容已变化，重新 `/open` 或 `@` 选择后再请求 |
| Tab 无补全或无颜色 | 检查是否 TTY、`TERM=dumb` 或 `NO_COLOR`；仅支持 VT 的终端可用 `TERM=xterm-256color`，`FORCE_COLOR=1` 显式开启颜色 |
| `/undo` 或 DWG `/open` 显示不可用 | 当前接口缺口，不是模型故障；不要通过扩大只读工具清单绕过 |

最近一次真实交互模型探测返回 `QUOTA`；离线多轮与 Windows 终端交互已验证，真实模型多轮成功仍待验收。历史测试结论与当前账户状态需分开判断。

<a id="updates"></a>

## 更新与反馈

源码更新后重新安装锁定依赖并构建，再启动终端：

```powershell
git pull --ff-only
pnpm.cmd install --frozen-lockfile
pnpm.cmd build
```

Linux/macOS 将 `pnpm.cmd` 换为 `pnpm`。保留自己的 `.env`、`*.local.yaml` 与 `.cader/`；升级前处理本地 Git 变更，不使用强制覆盖。

在 [GitHub Issues](https://github.com/codesknight/Cader/issues) 反馈时提供 Cader/Node 版本、操作系统与终端、命令、脱敏 `errorCode` 和预期/实际行为；图片需明确允许公开后再上传。

CLI 功能变更须在同一提交中同步两种语言手册、帮助与示例；若行为不同，先修正文档或实现，再标记验收。[开发流程](../development/process.md)记录检查要求，未实现能力保留明确状态。


## v0.4 研发快照：执行事实、恢复与视觉反馈

`0.4.0-dev.1` 引入以下可靠性行为；当前 dev.2 的质量调度见下节，仍不是 v0.4 全量验收发布。

- `/mcp doctor`：通过实际查询诊断读能力，分别报告传输、缓存观察、工作图与冻结状态。当前COM可能惰性启动CAD，空文档时可能由后端创建默认图；不是独立的原生无副作用health接口。
- `/mcp recover`：在**同一原连接**对账已确认写入后的postflight读回失败。截图超时还可查询该原后端的同一请求：必须具备匹配终态身份、完整 `autocad-capture/1` 恢复/清理证明、当前文档绑定及新鲜Native读回。截图刚超时时也自动只查一次原状态。此过程不重拍、不重放、不采纳旧图片，视觉仍待验。缺失/处理中/过期证明、其它未知写入、重连和历史屏障均保留；命令不会删锁、关闭或重启AutoCAD。
- `cader_cad_health` / `cader_cad_recover`：模型可调用相同诊断/恢复能力。冻结后写工具从后续模型步骤移除；同批已排队请求返回 `blocked_not_dispatched`，不同于首个已派发操作的 `unknown`。
- 写入分别记录preflight、dispatch、acknowledgement、postflight、artifact verification。原MCP错误、HRESULT（可提取时）、调用/操作ID及异常栈留在私有执行JSONL。当前后端没有提供的COM线程ID、权威revision与MCP wire ID不伪造。
- 实体操作优先通过实际返回ObjectID调用get_entity核验，响应标记 `observation_scope=affected_entity`；它不是全图实体列表。文档级操作和显式最终查询仍读全图。健康状态里的全图数量是带时间戳的缓存。
- 三维多段线/填充要求每个点明确为有限的 `[x,y,z]`；不自动补零或展平错误点。非法参数在派发前拒绝且不冻结。
- 工具审计生成 `execution_evidence`；冻结强制 `ok=false` / `task_status=blocked`，即使模型本轮正常结束。终端显示确认操作数、未知数和未派发阻断数；操作数不是实体数。
- `cader_review_cad_view`：主Agent可导出本连接工作图的真实视图，并自动把图片附件交给视觉模型；不要求用户参考图或先存DWG。导出会改变视口/打印设置并写私有PNG，受现有权限及串行控制。默认每轮最多4次，配置 `max_visual_reviews_per_turn`（1–5）。当前后端未提供像素到CAD的权威映射；修改仍需查询实体坐标。真实导出已有超时失败记录，因此完整视觉纠错尚未验收。

显式实机入口（互斥，均会创建隔离草稿；后两种不以固定计划冒充模型推理）：

```powershell
pnpm live-smoke --mcp configs/mcp/AutoCAD.local.yaml --reliability
pnpm live-smoke --mcp configs/mcp/AutoCAD.local.yaml --faults
pnpm live-smoke --mcp configs/mcp/AutoCAD.local.yaml --visual
```

`--reliability` 是真实CAD确定性A/B/E复现，不调用模型；`--faults` 在真实CAD写入外注入客户端响应抑制/读回失败/取消，不冒充原生COM崩溃或真实网络丢包。`--visual` 使用付费真实模型自主绘制带缺陷房屋并请求视觉纠错；是否通过只看实际报告，不能以代码存在代替验收。

边界与失败证据见[本轮报告](../validation/2026-11-20-reliable-execution.md)。原Drawing8未知结果屏障仍保留；full-access和切换模型不能清除它。相邻MCP修补需另有授权，当前未修改。

CAD失败行现在直接显示错误码、阶段与“已派发/未派发”，完整异常留在私有JSONL。

冻结同时隐藏并阻止Agent Shell，即使full-access也不能经Shell绕开写屏障；用户主动!命令仍是独立逐条审批通道。

## dev.2：自主绘图质量任务

绘图、设计/生成图纸、重绘、示意图、布局及添加文字等请求会进入程序控制的质量任务。“能帮我画……吗”也按任务处理；“你能画什么”属于能力咨询。简单移动/旋转沿用工具后的确定性读回，不强制视觉往返。复杂图纸默认自动路由 VisionAgent，无需用户要求视觉检查或切换模型。

CLI 显示规划、绘制、几何验证、拓扑验证、视觉验证、修正和完成/待验证/阻断。模型提交不可中途修改的验收清单和组件绝对坐标布局，程序在绘图前拒绝组件重叠、内部端口及不存在的实体类型；随后查询实际 CAD 图元，检查支持的数量/标注、线段与包围盒交叉以及两端组件的串联闭环。电气任务自动加载 `electrical-quality` 知识，不提供固定绘图序列，也不扩张权限。

默认 ask 会审批具体任务计划及当前工作图。一次批准覆盖创建图层、绘图、视图检查和本任务新建实体的安全局部修正，累计最多3轮；本任务实体删除已在授权描述中明确列出。删除其他实体、保存/覆盖、文件及 Shell 操作仍按原策略处理。任务结束即撤销授权。`cader_apply_cad_patch` 可批量绘制/修改/删除；每项沿用原工具 schema、审批、串行写入和审计，首项失败停止，已确认项不得重放。

视觉报告用严格 schema 提交；最多一次格式修复复用同一图片，MainAgent 和 VisionAgent 默认输出上限均为8192。质量任务共享400次累计模型步骤、任务总工具/CAD/时间与用量限额；单轮100次工具额度可自动续期，4次视图评审及最多3轮质量修正不因续轮重置。普通非调度回合仍受100次工具上限约束。取消、格式无效、视觉未通过、未知实体引用、观察期间图元变化或疑似视图裁切均不能标为完成。非必要观察和程序已证明的几何精度不应充当视觉缺陷；无可定位缺陷但结论仍不确定时保留待验证，不推测性改图。

```text
画一个带有 5V 电源和一个灯泡的串联电路图。
/quality
/quality resume
```

这是输入示例，**不代表该完整实机案例已通过**。`/quality` 显示最新清单与证据路径；`resume` 在同一仍存活的 MCP 连接与工作图上重新查询/评审；渐进任务继续未完成区域，其他任务跳过原始绘图，不重置3轮上限。切换连接、退出或恢复普通会话后，旧连接身份失效，不能自动继承写权限；冻结仍须按 `/mcp recover` 的原有条件处理，`/quality resume` 不解除屏障。

私有 `quality.json`、`verification.json`、`events.jsonl` 及执行日志记录请求、阶段、每轮检查、视觉结果、image hash、查询状态摘要及失败。原生 `document_revision` 和 `pixel_to_cad` 当前均不可用，明确为 null；ObjectID 必须能在实际查询中找到，像素不能单独决定编辑。边缘像素检查只是保守的裁切提示，不证明图片完整。

显式实机入口（会调用付费模型并创建真实工作图，使用隔离工作目录）：

```powershell
pnpm live-smoke --mcp configs/mcp/AutoCAD.local.yaml --quality
```

该入口使用默认 MainAgent（当前 Flash）完成上述一个自然语言需求，由 Harness 自动调用 Flash 视觉，并先用真实发现的 schema 做漏参负向预检；审批回调仅授权 CAD 操作，不是人工终端按键验收。它不保存 DWG，也不测试任意电路、原生文档修订或像素映射。查看[真实结果、失败和未完成项](../validation/2026-11-20-autonomous-quality.md)。

## dev.3：参数拒绝、诊断与恢复显示

直接CAD调用与程序MCP客户端在发送前执行schema校验；批量补丁先验证整个批次的schema，再执行任何一项。缺少height等必填项、类型/枚举/嵌套不符会明确显示`TOOL_ARGUMENTS_INVALID`或`CAD_FAILED_BEFORE_DISPATCH`、`preflight`、`未派发`，不会因此冻结。程序不替模型填默认值、不强制转换参数；Agent可以纠参后重新提交未执行的请求。补丁不是原子事务：后续权限/原生执行失败时，已经确认的项仍可能保留，禁止整批盲目重放。

远端isError、超时、丢响应不能仅凭“validation”等报错文字认定无副作用。没有成功确认的写入仍unknown/frozen；只允许既有同连接、已确认写入后的postflight读回恢复。本次不会自动清理旧版本的Drawing6或任何持久unknown锁。

状态新增`counts_scope`、`operation_mark`、`session_counts`、`freeze_operation`/`freeze_evidence`、`recovery.eligible/reason`及`cad_observation.stale_due_to_mutations`。CLI尾行明确区分本轮与会话累计；重开进程后历史屏障不计入新会话计数，仍会显示其来源及首发错误。缓存值过时或过滤查询为空不能证明全图为空，COM生命周期空字段也不能证明断连。

```text
为什么阻塞了
为何冻结
查看冻结原因
恢复
/mcp recover
```

上述自然诊断/恢复短语由程序处理，不调用模型；受限恢复不成功会明确显示“未恢复”及资格原因。模型调用恢复工具返回`recovered:false`时也不再显示成功勾号。冻结期间受控查询仍可用，重连/重启不会赋予旧文档权限。已经流式显示的回答只追加程序状态，失败时不再重打全文。

原连接已关闭或更换时，恢复原因是`ORIGINAL_CONNECTION_REQUIRED`；连接仍在但派发未获确认时是`DISPATCH_OUTCOME_UNCONFIRMED`。两者都不能通过重复恢复来放行写入。

本次真实Flash/AutoCAD验证已越过文字绘制并进入自动视觉，缺参负向预检未派发、未冻结；完整电路仍因疑似导出裁切和计划约束未通过。详见[dev.3修复与实际结果](../validation/2026-11-20-schema-preflight-fix.md)。

## dev.4：历史缺参屏障复核

启动时即读取工作区屏障并显示冻结原因，包括没有配置MCP的情况。已知冻结的绘图质量任务直接进入`blocked`，不再先付费调用模型生成计划；报告记录`model_run_status: not_started`。`run_status: succeeded`仅表示程序处理完成，业务仍为`ok: false`、`task_status: blocked`。本轮确认0不能推翻历史屏障。

旧版缺height记录不会因升级而自动消失。先退出仍在运行的旧Cader会话，在使用原工作目录的新会话中输入：

```text
/mcp barrier
/mcp resolve
```

需先选择原MCP配置。程序把原始缺参错误、请求、目标图、日志和当前schema关联核对；已确认写入、超时、截图、原生错误、证据变化或另一原写入进程仍活跃均拒绝。`eligible: true`只表示可人工复核，**不证明CAD未执行**。即使`full-access`也必须确认：原请求未执行、已结束且无运行中或延迟操作。无法确认时回答否，保留屏障；不要手动删锁。该入口不是通用reset，Agent没有对应工具。

用户审定后，原始unknown屏障、日志快照及带hash的决定记录保存到工作区`.cader/barriers/`，不修改旧unknown、不重放、不接管原图。程序关闭当前连接并丢弃任务授权及文档绑定；重新发送任务时必须新建工作图。`/quality resume`不能续接旧任务。复核互斥锁或文件读写失败均阻断；不自动清理崩溃遗留的复核锁。

Drawing6实际记录已用真实MCP schema完成只读复核，原屏障保持不变；真实用户批准归档及完整新绘图未代替用户执行。详见[诊断与边界](../validation/2026-11-21-legacy-barrier-review.md)。

## dev.5：减少可避免的写入屏障

指定图层的写入在派发前实时查询`list_layers`。图层不存在、无法查询或返回无效数据时，本次修改不发送，记为`failed_before_dispatch`，不冻结；Agent会收到先`create_layer`再提交未执行项的明确反馈。程序不会偷偷创建图层或重复已提交的批次。补丁失败结果新增`not_dispatched`索引列表，已确认项不得重放。

原生执行失败仍可能留下部分实体。工具结果及最终CLI会显示首发原生错误；若没有可信的执行终态，仍保留屏障。相邻AutoCAD-MCP本轮增加创建前图层检查及仅清理本次新建实体的防护；这是尽力清理，不是事务证明，清理失败/丢回执仍须保留现场。旧Drawing2的部分执行屏障不会被升级自动清除，`/mcp resolve`也不适用于它。

本轮MCP导出同时改为前台打印、显式fit-to-page及完整打印设置恢复，拒绝覆盖已有输出。减少背景任务延迟触发的截图冻结；未知导出异常仍不会自动重打或宣称完成。需重启Cader使其MCP子进程加载更新。

规划模型失败现在进入`blocked`并记录`quality.failure`与规划`model_runs`，明确显示QUOTA等原因及“尚未允许绘图”；不再笼统显示质量待验证。没提交有效计划显示`ACCEPTANCE_PLAN_MISSING`。QUOTA只表示服务侧配额/访问拒绝分类，不足以单独断言余额不足。

可通过显式实机入口重跑任意质量任务（付费模型、真实CAD；默认任务仍为串联电路）：

```powershell
pnpm live-smoke --mcp configs/mcp/AutoCAD.local.yaml --quality --task "新建一张空白图纸，绘制一个房子，旁边有棵树。"
```

`--task`仅随`--quality`接受；其它smoke模式仍拒绝。测试入口给模型自然语言需求，不提交固定操作序列。实测、失败及未解决边界见[依赖预检与部分执行报告](../validation/2026-11-21-dependency-and-partial-execution.md)。

旧任务已经部分执行而被冻结时，不要使用缺参复核来强行续写旧图。需要保留现场并开始独立新任务时，可从Cader源码目录使用新的工程工作区（不复用旧图或重放旧请求）：

```powershell
New-Item -ItemType Directory -Force .cader/workspaces/new-task
cader chat --workspace .cader/workspaces/new-task
```

此工作区仍默认ask、必须新建工作图，并受相同写屏障保护；新建工作区不代表旧操作已对账或旧图质量已通过。

## dev.6：手稿到新图与DWG

显式图片路径会注册实际像素，不再要求GUI上传；“复现/临摹/重绘”进入质量任务。阶段新增“读取手稿”和“保存DWG”。Agent可用 `cader_open_image` 打开工作区PNG/JPEG并获取裁图工具；文本Read不等于图片语义读取。程序要求本任务新建图、确认几何、原图哈希及目标文件一致，不能把旧图评审当重绘结果。

MainAgent/VisionAgent默认最多8192输出token，仍受总预算和一次格式修复限制。计划禁止的穿组件导线在派发前拒绝；视觉报告的不存在实体ID要求模型纠正。模型在绘制/修正阶段失败时，若本任务已有确认几何、未冻结、未取消且仍满足文件保护条件，程序尝试保存待验稿；保留QUOTA等首发失败，绝不因此标为完成。冻结/取消/没有几何时不自动保存或重放。

真实手稿运行已生成并独立重开DWG，但完整质量仍有未通过条件；[证据及已知问题](../validation/2026-11-21-reference-redraw-fix.md)。重启CLI后 `cader -v` 应显示dev.6；MCP子进程也需重启加载截图边距修复。

## dev.7：完整质量复验与标注保护

原图观察后，程序对最多4个标注区域附带实际裁图重新读取；清晰标注必须保留在计划文字检查中，不能替换数值或SI前缀。仍不确定时会绘图并保存待验稿，保持待验证，不猜测标注后宣称完成。这一复核只用于有标注的参考图，不增加简单移动任务的视觉调用。

文字检查忽略排版空白及兼容字形，支持数学负号与普通短横的规范化，但完整核对标注、保留SI大小写并检查数量；`5V`不等于`15V`，`m`不等于`M`。视觉清单必须使用程序提供的验收ID各一次，错误会返回模型纠正。

拓扑失败证据新增断点坐标、度数、导线ID、最近端点距离、组件边界与未支持实体。当前串联验证需要导线图层使用`AcDbLine`；该MCP未提供多段线/圆弧导线端点，程序会在创建前提示改用线段，符号层仍可使用这些图元。未请求保存的普通绘图任务不能凭空增加保存验收项。

普通组件绘图未指定总线段数时，也不能自设总线段数量硬上限。视觉总评“不确定”必须关联具体未通过的必要项；全部清单通过却只提出无关不确定性时，程序要求有限重报，不直接改为通过。更新日期：2026-11-22；本地手稿和电源/灯泡两例真实通过，仍不保证任意图纸质量。

主模型默认`reasoning_effort: low`，视觉模型仍为`off`；输出、步骤、工具与修正上限不变。MainAgent模型YAML可调整；有界推理仍会产生服务费用，不保证每张图都通过。重启后 `cader -v` 应显示dev.7。[真实复验及限制](../validation/2026-11-21-complete-quality-retest.md)。

## dev.9：原生新图与有界恢复（2026-11-23）

配套AutoCAD-MCP连接不再隐式造图；新建前只读解析Documents.Add的方法标识并有界等待，实际创建仅一次，绑定须确认新增文档。旧活动图不等于新建成功。

新MCP的new_drawing可接收request_id用于关联，不代表幂等或重放权限；成功图纸名兼容。Cader自动使用操作ID，只有完整且匹配的结构化证据证明native_invoked=false、无隐式创建，才避免冻结，界面显示“MCP已送达，原生未调用”。旧文本、请求不符、原生调用后的异常/超时继续冻结。

主动视觉返回后主Agent立即交回Scheduler，程序继续核验与最多3轮修正。单次模型API超时不变；受调度主回合使用既有任务总时限（默认600秒），避免绘图耗时将子视觉提前取消。子视觉时限、步骤/工具预算与用户取消仍有效。

规划或确认遇截断、格式损坏或模型响应超时时仅紧凑重试一次，不执行CAD、不重试QUOTA。普通插画可不声明连接端口；模型自定、用户未要求的图元上限被拒。视觉格式异常/截断可用同图修复一次；只有当前必要验收全部通过，才关联此前失败视觉尝试的替代结果，原失败日志保留。主模型失败或未通过条件不能被隐藏。

旧unknown屏障不追溯解除。退出旧CLI后在新工作区启动新任务以加载新MCP；recover/resolve不能审定旧Add未知结果，新目录也不表示旧操作已确认或旧图被接管。`cader -v`应显示dev.9。见[修复与分层实测](../validation/2026-11-23-native-document-create-fix.md)。

## dev.8：能力目录、主动视觉与任务证据（2026-11-23）

主Agent每步收到按当前角色/阶段装配的统一能力目录：工具、子Agent与Skills包含用途、触发条件、输入/输出、调用入口、可用状态及不可用原因。工具输入引用该步实际函数schema，目录按DSH本步toolSet投影；目录存在不代表写入已获批准。模型角色配置支持可选description/when_to_use，技能目录支持可选when_to_use。技能仍只从显式catalog注册，正文与资源按需读取，不授予权限。

主Agent可自主调用 `cader_review_cad_view`。质量任务将它路由到Harness受控入口，以封存需求和实际CAD查询绑定评审；主Agent漏调用时Harness补验，不能仅凭模型回答完成。有效报告在同一任务、连接、文档、写入记录、实体快照与参考图一致时复用，不再重复截图；修改后重新验证。复用不是原生revision证明，不跨任务、进程或恢复继承。裁切、无效/取消报告、观察变化及未知写入继续阻断验收。

动态 `task_state` 包含阶段、原始需求、视觉调用次数、最近报告/图像hash、检查结果和未通过原因。`/quality` 同样显示这些证据；历史证据不代表当前实时图纸。CLI显示“Agent主动调用 / Harness验收”“第N次 / 复用有效报告”；无参考图时显示“视觉验证”。

```text
每次绘图都做视觉检查。
是否使用了视觉验证？
继续
以后按需做视觉检查。
```

第一句保存会话视觉偏好（恢复会话后保留），不创建验收计划或调用CAD。第二句读取已保存任务证据，不调用模型猜历史或重复截图。第三句在原连接/图纸身份仍有效且已有封存计划时安全重验，不重放原绘图；已完成则不重复执行。第四句恢复按任务复杂度检查，必要视觉验收仍强制。规则说明不能关闭强制验收、扩张权限或清除屏障；不明确的继续请求不会猜测并重放旧写入。

静态MainAgent提示词仅保留稳定统筹和权限/证据规则，CAD工作流迁入注册 `cad-execution` Skill；视觉角色使用独立提示词。无参考图的新建任务不要求源图。已绑定本仓库的本地启动器在 `pnpm build` 后重启即可更新，`cader -v` 应显示dev.8。单个真实房子/树用例已验证主动视觉及兜底复用；不代表任意手稿、DWG保存或全部v0.4验收通过，详见[实施与测试](../validation/2026-11-23-capability-routing.md)。

恢复仅向模型发送最近8项操作记录，完整审计继续保存。完成一个单元不重置共享Token、时间、步骤或执行轮预算。

Scheduler在每个绘图单元开始时提供实际几何/文字读回。标注确认候选原文来自实际请求，索引和值仍由模型选择、程序核对。终端区分单元恢复额度与任务累计次数。

视觉报告不能在全部必要条件通过时仍给整体uncertain，即使列有minor建议。模型必须指出具体受影响的必要条件或重新提交一致报告；同图有限格式修复不会由程序把不确定直接改成通过。

## 长对话与用户核对：当前行为

当前不会在对话上限自动压缩并新开会话。可见文字估算超过20000（不含图片/工具）或当前输入超过24000字符会提示手动`/compact`或`/clear`；消息超过1900或会话状态超过1600000字节会提示`/clear`。这些守卫不等于服务商真实上下文容量。`/compact`关闭工具并保留原对话；`/clear`结束当前执行对象，不能用来无缝继承原图写授权。工具预算自动续轮与聊天上下文压缩是两套机制，任务总限额不自动归零。

工具审批的y/N不是对原图标注/连接的事实确认。当前可绑定实际原文确认，但尚无完善的结构化待答清单、批量主动提问和答复续跑管理；必要歧义仍不能报完成。本轮提出的稳定源事实、主动澄清及安全自动压缩方案为待实现功能，详见[工程复盘](../development/2026-11-25-complex-redraw-engineering-review.md)。

内部单元/恢复/续轮调用使用新的DSH模型session并注入结构化任务状态与读回；它不同于用户ChatSession达到上限后自动摘要或分卷，也不改变原生CAD绑定与任务总预算。

显式大图运行的配置校验上限为总工具30000、CAD操作20000、累计回合500；默认600/400/12不变。单轮限制、验证预留、总时间/token和权限仍生效。索引在绘制前报告候选规模，上限不是验收标准。

索引线稿通过独立像素检查放行有源证据的中心线，TEXT字面仍由视觉读取；连续源边可合成原生路径并保留溯源，不跨空白造边。字形组整组派发，批次视觉绑定源ID、实际实体和当前裁片，须匹配源hash/文档/最新原生状态。Agent仅接收精简回执，完整审计不删；最终图面连接图、残差和视觉仍必验，不等于功能网表认证。

大图源批次先检查实际提交图元；`partial_verified`仅表示进度，不代表完整区域通过。全部源对象存在后，Harness逐一对比高清原图/CAD同窗的完整内容，再执行整图与文件验收。低置信OCR可保留为可编辑字形路径，不代表已认证工程网表。

源文字复核仅归一连续空白，保留大小写、单位及数值标点差异；宽裁片冲突须经两次一致的目标紧裁片复核。原生源几何正确而图中暂不能辨认时，Harness有界补拍实际局部高清图并阻止无必要的几何移动，保留各次矛盾报告；仍须完整区域和整体验收。

源ID编译器按实际Patch容量跨页补齐同组pending/accepted对象；超大组合法分批，剩余对象继续待办，仍须完整窗口及全图验收。单纯文字读取不装配整图规划上下文。OCR框截断实际笔画时保留原生字形路径，避免损坏二维排版。Available仅装配证据标识和必要缺陷，完整原生/视觉快照保留在私有manifest。

索引绘制阶段先独立核查源像素支持及Native精确几何，再只看实际CAD图检查本批图元渲染，不把完整原图当作图元批次的完成条件。全部源对象存在后，仍强制逐窗高清原图/CAD对比及整图、文件验收；无原图的primitive报告不能通过完整原图保真门禁。

Windows检查点替换遇到短暂文件占用时，程序会对同一已同步候选有限重试（总退避不足5秒），不会重发CAD操作。仍失败则暂停，保留旧检查点、候选及私有原始错误，报告CHECKPOINT_PERSIST_FAILED；修复文件占用或权限后仅在原会话连接内使用 /quality resume，重启不继承旧图写权限。

源索引绘图遇到模型服务中断时，Harness仍会执行受控只读checkpoint。原连接 /quality resume 可对账明确确认但检查点滞后的源绘图和保存后缀：要求旧账本精确前缀、请求参数与源对象绑定、完整新鲜原生读回一致；未知、额外实体、改参或破坏性操作仍拒绝。此对账不改变视觉验收状态，也不向新连接授予旧图写权。

私有质量证据记录的加载上限为256MiB，与模型上下文/token预算分离；读取按实际字节有界进行。/quality、resume、继续任务及人工复核共用入口。QUALITY_MANIFEST_TOO_LARGE / QUALITY_MANIFEST_INVALID 返回错误但保持会话及连接，原记录不改写；resume复用已解析对象，避免重复加载大图证据。该修复不支持由新连接接管旧图。

源标注与生产假设有分歧时，Harness要求两个独立单目标读数；重复的宽图读数不作替代。微小目标可nearest显示放大，日志记录原始裁片、显示倍率和逆坐标；这不会增加源信息。新证据只可刷新尚未执行的源文字，已确认图元仍须受控修改和重新验收；读不清的目标保持待确认。

/quality resume 与自然语言继续会在调用模型前核对原任务连接/文档/Native身份。原owner已丢失时返回ORIGINAL_TASK_CONNECTION_LOST并列出本任务已登记的待验文件（若有），不自动重连或重放。重新启动不能继承旧图写权；当前尚未提供跨进程检查点恢复命令。
检查点恢复候选已提供Harness内部接入口，尚无公开跨进程恢复斜杠命令。仅明确人工审批的新基线和MCP一次性grant可以创建全新受控副本；原记录和unknown不改写，旧视觉结论不能当作新图通过。恢复操作记录为fork及restored实体，不伪造new_drawing/draw回执。正式联合续绘验收前不将此候选标为一般可用功能。

恢复后的参考图须按原hash和尺寸导入新工作区的不可变副本；不扩大文件工具访问范围。后续质量检查点保留恢复来源和原执行预算，新执行预算另记；旧图的视觉通过仍须在新文档重新验证。

恢复图元已有独立Native检查而区域检查尚未建立时，Harness先做新鲜只读读回和视觉复验，不等待主模型反复查询清单。Native不符或已有失败检查仍停止该自动分支，不能借恢复标记跳过验收。

源文字的独立读数比较可忽略相邻汉字间、数字列表前缀后的排版空格；不把比较键当作输出文字。单位大小写、数字标点、方向及拉丁词边界仍严格核对，实际布局继续视觉验收。新的源证据只可更新尚未绘制的文字；不得据此改写已确认实体或宣称CAD通过。

模型所见执行状态使用有界的近期操作及回执身份摘要，保存后的全图文件查询数据保留在Harness审计中。计数、文档绑定、冻结状态与恢复资格持续可见；预览不能授权重放，也不能替代Native证据。

具有有效fork回执的索引源图恢复任务优先处理未绘区域。恢复区域的Native检查通过后显示awaiting_region_review，源项仍为committed；新的完整源图/CAD配对窗口和新鲜Native前后读回均通过才提升。旧视觉不能认证新文档。新绘批次继续自动验证，整体保真与DWG交付检查仍须通过。

### 源文字局部排版修复（2026-11-29）

索引重绘任务中，仅当已连接 COM 后端声明受控 `refit_text` 能力时，`cader_apply_source_batch` 才提供 `mode: refine-text-layout`。Agent 选择已有源文字 ID，Harness 根据固定源图 hash 与隔离墨迹计算 fit，保留文字内容及实体 ID，沿用任务授权、串行 Patch 预算、审计及 unknown 屏障。它不是任意文字替换命令；不支持的旋转/对齐、锁定图层或墨迹不清保持未完成。新建源文字也使用相同墨迹证明。

修改批次必须重新 Native 和视觉检查，重叠完整窗口的旧通过失效。完整窗口通过配对源图/CAD图、目录数量/hash及新鲜 Native 读回验收，不宣称逐ID像素绑定或精确打印像素变换。局部通过不能替代整图、全局及文件验收。原始大图排版修复已实现并通过组件测试，真实 CAD 回归仍待检查点及预算审核。

### 完整源窗口的高清证据（2026-11-29）

较大的索引源窗口存在Native内容时，自动附带两个有重叠的原图/CAD高清配对分区，复用受控WCS窗口导出。它们补充总览、并集覆盖完整原图像素边界，不缩减验收范围。程序要求两张实际局部截图、对应源裁片/Native窗口、相同文档及截图恢复/清理回执全部匹配，才允许完整窗口通过；小窗口不额外截图。精确打印像素映射仍未支持，局部取景沿用声明的源坐标到WCS变换，不猜CAD像素位置。新整图高清回归待执行，原粗图失败均保留。

完整窗口的两个分区分别评审，每次模型仅接收一对原图/CAD图片。Harness保留两份原始报告并检查合取及覆盖，不合成模型总报告或总截图。复用留存截图独立重评时须记录原采集与hash、保留旧失败、加计新增模型用量；历史图片重评与当前CAD/整体验收明确区分。

完整窗口报告中的缺陷必须绑定当前源裁片的归一化框。Harness自动取得对应真实CAD高清局部，逐项核实后复用原完整配对图再评一次；保留初评及全部局部结果。每个局部与完整配对都须通过，缺图、错框、文档/Native变化、局部失败或uncertain均阻止完成。这是有预算上限的只读观察，不递归重评，也不因模型声称缺线就自动增画。确证缺陷仍须走受控Patch与独立验收。

浅色线稿采用独立背景对照发现漏笔画，可在保留原索引与已确认实体的基础上追加pending候选。主Agent选择空间组，经原权限、整批预算、串行绘图和逐实体Native检查后，核对实际局部源图/CAD图案；不要求对微小抗锯齿点建立不存在的逐像素实体映射。局部通过仍不能替代完整窗口、全局、连接及文件验收。恢复使用任务冻结索引；历史以封存文件哈希引用保留，避免每次恢复递归复制旧历史。

空间组同时遵守独占区域归属，不能因重叠取景跨区展开。旧任务只有未执行gap项的分组可由程序重排，已确认和未知项不重放；内部元数据错误交回Scheduler。每批自动检查后及时交接，再由主Agent选择下一批；新鲜Native已证明存在的图层无需重复查询。总任务额度耗尽仍会保存进度并暂停，失败调用用量不会被清零。
索引残差施工中，若局部视觉仅为 `uncertain` 且没有具体缺陷，并且源图、原生及截图检查完整通过，可保持 `pending_complete_window` 并继续其它获准批次；该项及原报告**尚未验收**。只有新的完整源图/CAD配对窗口、完整Native前后核对通过后才能另记解决凭证，之后仍需全局及DWG检查。具体缺陷、无效/缺失证据、Native变化或未知写入仍阻断受影响执行，不增加预算或恢复权限。

渐进任务续跑在预检前恢复原预算；续跑被拒绝不能显示为新的零用量额度。任务信号仍有效时，视觉子请求中断允许受控只读检查点；已验证保存的文件不消除原视觉失败，未知写入仍不得重放。

Available同时给主Agent提供当前区域待绘、待本批检查和待完整窗口的数量。`pending_complete_window`交由Scheduler后续完整窗口处理，不提示主Agent反复调用同一局部检查；自主视觉入口和全部程序验收条件保留。

完整源窗口明确失败或证据无效时，Scheduler在完成本轮Native前后核对后先交回修正，不继续付费扫描其它窗口；未测试区域仍待验。相同Runtime的Native/源图/文档和请求未变时保留失败结果，不自动反复付费；显式新运行时可重新观察，用量和原计时不清零。源图像素连接候选不会直接变成绘图授权；图元数量齐全仍可能因字形、公式或轮廓失真而无法交付。

复杂源窗口失败后，主 Agent 可通过动态工具 `cader_apply_source_batch` 的 `refine-source-path` 模式提出单条已确认路径的局部替换。坐标采用原图像素、左上原点、y向下；最多256点，限制在原目标边界外4像素内。Harness先核对墨迹和独立源图外观，再执行受控创建/删除、Native读回及视觉检查；已确认创建的半批只续剩余删除，未知结果禁止重放。原索引、旧实体记录和旧评审保留，旧完整窗口通过失效，必须重新整图/文件验收。该入口不等于公式语义排版或整块重建；真实模型的大图修复效果尚待回归，32M任务已暂停，不能凭组件测试交付为完成。

### 修正回合的观察与拒绝反馈

修正回合开放`cader_view_image`和受控`cader_review_cad_view`。小裁片及后续局部查看可做最多8倍最近邻显示放大，不增加源信息。默认裁剪坐标仍为原始图像像素；对实际已显示的裁片，可用其`display_view_ref`与`coordinate_space: "display-normalized"`，将`left/top/width/height`写为该显示视图内的0..1比例，程序转换裁片偏移、旋转和显示放大。此模式的`rotation`是在原显示方向上追加顺时针旋转。视图引用绑定本次Agent调用、对应image_ref和源字节；跨Agent、跨图像、超出视图或源字节变化均拒绝，不自动猜测或回退坐标。它复用已授权图像，不重新截图，不提供实体像素归属或质量通过。受限独立源观察仍使用原有BASE/LOOKUP_n协议，不能用此模式越界。

已有评审只有在文档/源图/当前Native快照、截图恢复清理及PNG字节均仍匹配时才能复用；有效fail/uncertain可作为主Agent重新规划的输入，不代表通过。失效证据仍交回Scheduler，写入后自动验证失败仍停止批次。路径拒绝会返回具体`source_feedback`与源裁片；未改变的提案在付费复核前拒绝。全部原始窗口/全局/DWG仍需独立验收；额度与截止以实际授权记录为准，不因续跑重置，历史超限记录保留。

续跑和经审核检查点恢复保留累计修正轮数；无效或超出0..3的轮次记录在重新获得授权/模型调用前拒绝，预算和原失败记录保留。

缺陷局部复核现以整数最近邻倍率显示原图（最多8倍，目标长边768像素）。原裁片、WCS窗口及归一化缺陷坐标不变，倍率纳入scope哈希与逆坐标审计。这只增加显示像素，不增加源信息或放宽验收；已运行owner需经核查后冷续跑才能加载。

受控源路径修正还向独立源模型提供明确标注的数值候选预览，只示意原裁片中的提案坐标，不是原图或CAD截图；预览哈希及完整提案留证。独立源拒绝仍阻断绘图派发，Native与视觉验收仍须分别通过。

源路径拒绝现会持久化。相同提案（含舍入后CAD参数相同的微小数值变化）在再次Native观察或付费源复核之前返回原反馈；真正改动的提案仍须全部检查。拒绝记录跨已核对检查点恢复保留，其他CAD变化不能解除源图疑义。观察由现有任务步数、成本和时间预算约束，拒绝记录不自动淘汰。

路径近景保留几何候选，不再套用仅文字标签的读取请求。源修正诊断可在实际原图旁显示灰色的其它Native匹配数值路径和红色候选；这些示意既非源像素也非CAD截图。完整规范/PNG哈希及Native快照绑定留证，失效或不确定的读取仍待验，完整窗口仍须通过。

合法的双顶点源路径不适用于曲线拟合；`cader_fit_source_path` 返回 unavailable／`INSUFFICIENT_CURVE_VERTICES`，不再误报 worker 故障。这不会派发CAD或批准路径，单顶点及非法输入仍拒绝。

具体源worker故障终止质量任务时，终端优先展示该原因，避免被较早子模型的阶段步骤/泛化失败遮盖。真实服务商配额及其它模型错误仍保留其诊断。这只调整原因展示，质量验收与CAD恢复规则继续执行。

复杂原图重绘中，新增残差批次若有可靠、定位明确的视觉缺陷，Harness 自动进入已有局部路径修正。待修正时不继续普通补绘；证据不完整或失效则暂停。局部修正仍经独立源批准、权限、串行 Patch 和重新验证，历史失败保留；批次通过不等于整图验收。已保存的待验稿会明确标为尚未通过全部质量条件。

恢复检查点后，明确待检查的批次仍需新检查；其它区域的待验队列不会阻塞本区检查，当前批次完成只移除自己的待办。恢复不会沿用旧视觉通过，也不会重放已确认图元。

数值路径候选遇到整批预算交接时，续跑保存已解析的精确提案值；临时candidate_ref不是跨回合执行凭证。新回合仍重新检查源、Native和已确认前缀，不能据此重放已完成操作。

路径替换的回执对账也会合并待验队列，保留其它已确认但仍待检查的源项。

对于复杂重绘中由碎片路径构成、可读性不合格的标注，修正阶段可动态提供 `cader_source_label_group` 与 `cader_apply_source_batch` 的 `refine-source-label` 模式。Main 根据已报告源缺陷选择一个完整文字框；两次独立原图读取必须确认准确字面值、大小写、单位、方向，以及所选路径全部仅属于该文字。当前范围为本任务 1–63 条已确认路径、合计最多 4096 顶点、每边不超过 512 原图像素，方向支持 0/90/180/270 度。跨相邻归属区的碎片仅在完整文字框位于每个原归属区的感知窗口内时合并；工具返回完整有序 ID 和原归属，首项保留当前修正区的目标归属。旧片段归属和实体回执保留在迁移记录中，不跨文档授权。超范围或含图形/导线则拒绝，不删除重画整图。

程序沿用任务权限、整批额度预检和串行 Patch，先新建原生 TEXT，再删除该组旧路径；旧索引、源状态与回执均归档，新索引保持真实 Native 归属。中断只续未完成步骤，未知写入停止删除；未完成组不能另建检查点恢复基线。完成后自动重新进行批次、完整窗口及最终 DWG 验收，不能把源读取一致称为任务通过。此模式按任务动态装配，简单绘图不加载它。

修正轮次对应一份已报告缺陷工作清单。程序最多保留64组源范围和稳定ID，同一轮可跨调度回合继续这些组；索引迁移不重编号或重试已处理组，处理4组不会自动消耗新修正轮。达到上限时仍可安全续完本轮既有清单，不能新增一轮或重置任务总预算。新的文字组先完成自动批次检查，失败则停止后续组；清单处理后仍需新鲜完整窗口验收。
成组标注修订保留原组件的显式归属锚点，实际文字框仍受原感知窗口约束；中心点落在重叠邻窗不再单独改变归属。框内漏选其它归属碎片仍拒绝，主Agent不能指定新锚点。该修复需新执行器加载，不能解除历史屏障或替代源读取/视觉验收。
文字组独立源读取若在最后一步遇到报告Schema错误，可额外进行一次仅报告格式修复；该步骤不得调用其他工具，也不能改变原判断、文字、方向或纯标签成员判断。不确定、provider失败及全局预算停止仍保留，不能自动改为验收通过。

完整文字框可超出紧缺陷裁片，但须留在原父感知窗口内（最多512原图像素）、与缺陷相交且包含本组已报告路径，支持完整单条字形。两名独立读者均可查看实际原图周边上下文，不能看到主Agent猜测或另一读者结果；仍需新鲜Native、批次及完整窗口验收。

完整源图/CAD窗口报告漏画时，Scheduler可在已报告区域内发现增量笔画候选，不受初始3次全局发现已用完的限制。程序核对保留的源图证据、局部只读helper前后的新鲜完整Native；现有TEXT范围不重描。每个区域每边最多512原图像素，每次最多64区域；相同无进展证据持久化，不反复重采。候选仍为待处理，由Main通过原source-batch自主选择，并接受权限、串行执行和源/Native/视觉检查。旧操作不重放，完整窗口/全局/DWG验收仍为必要条件；没有新增CLI命令或全局写入授权。
`cader_fit_source_path`在圆弧拟合不适用时，也可提供有界的真实源墨迹连通路径与线宽候选。程序保留原顶点顺序（含重复分支锚点）、端点和闭合性，不跨白色断缝，超限或不可用仍拒绝。Main通过原source-batch自主选择，独立源/Native/视觉及最终DWG检查继续强制执行，不等于授权整块符号重建。
复杂重绘的观察窗口可以重叠，执行归属保持互斥。某窗口发现的边缘缺陷会按已确认Source ID的真实归属交给相邻区域修正；原失败证据和未验收状态保持，不更改owner、文档绑定或写入权限。无需用户手动切换区域，修改后仍须新的独立完整窗口验收。
检查点续跑也会按真实归属重排保留的源区域修正线索，同一报告只排队一次；已准操作前缀和全部累计计数保持。旧线索不能当作当前视觉验收通过。

受控标签读者可收到与未修改源图裁片对齐、绑定内容摘要的所选路径数值预览。该图明确不是源像素、不是 AutoCAD 截图，也不授予批准；准确源读数、路径归属、Native 核对及最终质量验收仍必需，预览文件被修改则拒绝。

源标签修正时，Main 可调用动态提供的 cader_review_source_label，输入完整 IDs、原图 bounds、暂定字面值和方向。该入口只咨询独立源读者，不创建或删除 CAD；Main 自身看图次数为 0 时仍可调用。后续完全相同的 refine-source-label 提案复用有效源证据，Native、权限及最终验收仍重新检查。拒绝返回错误和具体源反馈，服务失败交回 Scheduler。


标签拒绝报告可能包含 localization_hypotheses：Harness 已从独立读者各自实际 CONTEXT 裁片换算到原图像素的有限单标签候选。它们仅是未批准假设；Main 必须重新查询完整路径组并对新提案独立双读，不能据此直接删除或将任务标为完成。没有可靠候选时仍保留拒绝。


源路径修正可能附带与 BASE 完全同框的“源图副本＋品红数值叠图”，用于核对候选位置，BASE 仍是未修改像素依据。旧版源拒绝保留，新证据升级必须经两次独立读取均确认；升级版再次拒绝后不会反复重抽。该对账不授予 CAD 写入或任务验收。已达单路径修正上限的提案会在付费复核之前拒绝。


复杂重绘的源索引增量更新会保留未完成缺陷线索：新图元完成后，由 Scheduler 续排并在多个 owner 之间交接报告组。旧报告只用于定位，当前图纸仍重新验证；历史交接不会重放已确认CAD操作。正在执行的批次及Native前缀优先，缺失证据保持待验。

主Agent图像查看会在附图坐标证据和动态 `Available.image_catalog` 中标明同一 `image_ref`、用途、原始尺寸及裁剪坐标约定。局部独立观察器的目录保持BASE归一化约定，不注入整图尺寸或原点。主Agent须选择对应原图引用，不能把整图像素坐标用于数值预览或CAD裁片。局部独立读者的归一化裁剪仅允许当前BASE引用；越界返回所选图像的尺寸和原因，不自动平移、裁切或换图。新打开的工作区图片会进入后续目录；这些元数据不授予写入或验收权限。


复杂任务的受控局部视觉检查在服务器声明支持时，会附加本任务实体的实际Native选择集图（COM、最多64个、WMF经Windows GDI渲染）。它仅帮助识别本批实体；源图、原始CAD PNG和独立验收仍必需，不声明精确像素映射。依赖可选vision环境中的Pillow；缺少后端/本地渲染能力时仍保留原检查。视图/选择集恢复或ACK不明时停止，不能重放。相同范围的有效图片可复用一次；改范围、Native清单/需求或图片hash会拒绝复用。


局部源图对比可依据MCP打印前后确认的纸幅事实裁去CAD PNG留白：仅支持像素单位、零边距、无旋转、俯视且居中适配的窗口，并交叉检查原生比例/原点、窗口及真实PNG尺寸。只裁片、不重采样，保留原图与哈希；名义窗口有至多1个CAD像素的取整误差，不代表实体像素归属或验收通过。参数不可验证则保留原取景并待验。Main能力目录列出当前runtime既有授权CAD引用的尺寸、用途及snapshot-only状态；源图独立读者仍保持局部隔离。

纸幅观测由Cader按COM能力与工具Schema自动协商并显式请求（MCP参数include_plot_paper默认false），无需用户手工切换。旧服务端或旧严格客户端保留原回执，不会因新增观测字段被迫升级为未知写入。


完整 Native 证据已验证时，历史局部路径修复无进展不会禁止只读整窗复核；只有当前独立视觉通过且完整 Native 前后未变才撤下旧修复提示。未知写入、活动批次、未完成路径/标注及确定性文字布局错误仍阻断。该交接不自动续写、不重置预算、不替代全局或保存 DWG 验收。


已验证检查点恢复的复杂重绘，在所有源项已确认且无未完成事务时，Scheduler 每个区域处理一个局部缺陷组后交回完整窗口验证，保留其余历史组及尝试次数。不会先无限递归消耗旧提示；新验收仍须当前图片及完整 Native 前后核对，未通过不会报告完成。


已完成的路径修订经严格检查点恢复后，可在当前fork映射、源图和目标摘要均匹配时进入新的完整窗口验收。程序保留历史创建ID，以新映射绑定当前实体；不会沿用旧视觉通过，也不会仅因恢复为committed而重新逐笔清点。未完成、未知、未映射或证据不符仍阻断。


修复损坏描边文字时，程序先检查完整任务所属路径组的受限范围，再由两名独立源读者确认框内只有一个完整可读文字标签。旧描边允许破损；导线、器件、相邻文字和不清字面值仍拒绝。竖向标签可使用实际源像素旋转附图，程序把字符阅读方向换算为CAD角度，不混用读图旋转角。新证据不继承旧视觉通过，写后和全图验收仍必需。


标注字面值读者只接收实际源图及其旋转视图，旧数值描边预览保留在程序审计而不供应读者。专用读取使用已提供的受限图片；定位矛盾保留不确定，无效可选空间提示被丢弃并说明原因。程序仍检查完整旧路径组、新鲜Native和双读一致性，不直接授予绘图或完成权限。


旋转查看按“原图坐标裁切→裁片局部旋转→nearest显示放大”处理，保留真实源像素与原图。图像审计记录处理版本；错误旧测量的拒绝仍保留，修复后的新测量可重新验证，不能据此直接放行绘图或完成任务。

现代独立源标注观察仅开放报告提交入口；源图及可用旋转图已直接附上，图片查看额度为0时动态目录不会宣称可追加裁图。clear报告不能混填非空重定位候选，须在有限格式修复内重交一致报告；判断、字面值和方向保持，真实拒绝/不确定不提升为通过。新报告契约重新绑定缓存，旧失败及累计用量保留。

当前源路径文字修复可动态提供只读工具 cader_locate_source_labels，cader_source_label_group 也可返回局部机器定位。依赖本地 vision 环境，只处理当前父感知范围内最多512×512原图像素；OCR读数、分数和墨迹隔离状态均不是批准。选择新框须重新查询完整所属组并经双独立读取。空区或裁断相连源墨迹会在新文字迁移前硬拒绝，不再跳过确定性失败；旧副本和失败证据保持，最终整图/DWG验收仍须通过。


源文字读者只在程序选定的唯一图像坐标系报告字符首尾方向（竖长框用READING_90，其余用BASE）；Schema拒绝其它框名，Harness逆变换为CAD角度。未旋转上下文仍是位置依据，不代表文字获准或可跳过独立验收。


局部只读拟合器可提供`source-ink-chord/1`：对近直线的开路径保留端点、方向，在整段真实源墨迹连续的条件下移除最多1.25像素的内部数字化折点。禁止跨白缝、改分支/闭环；候选须由Main选择并通过原有独立源复核、Native及视觉验收。该方法不代表复杂几何问题均已修复。


完整源窗口优先检查尚无报告的窗口；同一Native/原图/owner的未变失败仍保持阻塞、不重采样，但不挡住其它待验窗口。旧失败不会转为通过。


当实际局部图形的旧路径表示失真时，动态 Available 可提供只读 `cader_source_geometry_group` 及 `cader_apply_source_batch` 的 `refine-source-geometry` 模式。它只处理报告缺陷附近、父感知范围内的有界原图区域；通用直线、矩形、圆/弧和折线编译为可编辑多段线，不承诺原生圆类型、文字、填充或颜色重建。保留跨框路径的外部中心线/线宽、旧索引和计数；源像素覆盖、孔洞/连通/边界端口连接、两次独立源角色读取、完整Native前后读回、整批容量/权限/串行回执及自动局部实际视觉均必须通过。最多3次重叠或同谱系迁移，已确认前缀只续缺失操作；未知结果先对账，未完成迁移不能冷恢复。局部通过仍不能代替原有完整窗口、全局及保存DWG验收。

组查询中的二值`thickness`包含灰色边缘；`effective_ink_width`按原图灰度质量估计有效墨迹宽度，交叉处可偏大，不能视为已批准提案。几何候选增加灰度质量异常筛查，防止二值误差容限放过明显粗线；实际视觉仍独立必需。局部修复评审检查可修改的`bounds`，只读`effect_bounds`仍受Native与原始全窗验收约束，不属于本批自动修复承诺。

新候选线宽限制不用于缩细或拒绝合法旧路径；受保护外部片段保留原宽度。局部组查询遇到索引实现错误会立即交回调度器，保持待验，避免跨组重复付费重试。

修复阶段的受控视觉入口先复用源图、当前文档/Native、裁片范围和图像字节都匹配的结果；无有效结果时自动补拍当前局部源/CAD图。单纯图元可见性不替代源图对比。有效fail会返回Agent用于修正；技术失败、invalid或图纸变化交回调度器并显示安全原因码。局部观察保留独立历史，不完成窗口或整图。


修正规划现在由Scheduler先完成已确认批次的待验检查，再取得当前局部源/CAD对照。可复用的当前证据不会重复截图；局部观察通过只跳过对应旧缺陷的修改，仍须完整窗口和最终DWG验收。源图清晰不代表CAD正确。未派发的精确保护端点错误返回边界/端口用于同轮调整，不冻结CAD；真实未知写入、Native变化或技术失败仍按原可靠性策略暂停。


修正主Agent会直接收到同一当前观察范围的原图A与CAD B。原图使用报告源裁片，CAD使用已观测plot_frame像素裁片；不由模型手算原始PNG偏移，也不把原图坐标用于CAD像素。缺少可靠配对范围或证据变化时保持待验。


旧问题仅涉及方向时，若对应Native标注迁移已完成，且新鲜的两次独立一致读取绑定相同源图、完整原路径成员及匹配的邻近边界，则不再重复提示该旧问题；不生成人工确认或视觉通过，文字数值分歧及原拒绝历史继续保留。

复杂重绘的源标注读取冲突会主动显示原图框、候选读数和 /quality clarify 回复入口；相关项保持待验，可继续其它区域。命令只登记源事实，不是整图人工验收：

```text
/quality clarify
/quality clarify {"bounds":[100,100,140,160],"text":"R1","rotation":90,"note":"已人工核对原图"}
/quality clarify {"kind":"geometry","bounds":[100,100,140,160],"classification":"nonliteral-graphic"}
/quality resume
```

bounds为原图左上原点、y向下的像素边界；rotation为CAD WCS角度：0向右、90向上、180向左、270向下。确认仅绑定相同源图/原请求，保留旧OCR和视觉失败；同值幂等，改值必须在JSON中明确supersedes旧receipt_id。模型不能自行调用用户命令或修改确认值。跨检查点仅重开对应标注，旧Native操作不重放；两次独立纯文字成员证明、权限、Native及视觉门仍必须通过。

只有人工确认指定原图框内是图形短笔而非字母/数字时，才使用`kind:"geometry"`。回执绑定源图哈希、原请求和原始像素框，每边最大512px，不授予绘图权限或视觉通过。仅相交的确认进入Main及两次新的独立源图读取；读取仍须确认整个拟修改ROI可观察，确认框以外的内容仍独立判定。任何不确定/文字判定、源墨迹或拓扑不符、Native变化、权限拒绝仍阻止写入，原始分歧不改写。同一事实只重开对应现有源组一次，保留全部用量；与已确认文字冲突时拒绝。`/quality clarify`同时列出两类事实及待确认分类问题，Agent不能自行调用该用户命令。

已回答的图形源组获得调度优先级，但未完成的Native前缀和已确认标注续写仍先处理。该回答对应的组已尝试后，不持续抢占优先级或无限重开。

标签查询同时保留完整框内路径组和独立读回的邻近Native TEXT字符串/方向/范围；邻近文字框轻微相交不能隐藏路径或决定其语义。Main仅可对当前owner且中心位于实际缺陷范围内的文字选择refine-text-layout，保持字符串与实体ID。用户明确确认的文字路径不能改按图形重建；完整成员/源墨迹、独立读取、串行Patch、批次及完整图纸验收仍保留。


同一标注在定位时裁片略变，只有源图和当前索引一致、完整源路径ID集合完全相同、各边变化不超过8px并保持相交，才复用用户确认；不按“附近看起来相像”复用。当前成员观察单独记录，不改旧回执。已回答的未完成标注优先续做，但已派发原生前缀/未知结果仍须先处理。已完成对应原生迁移后，不因旧读取冲突重复询问同一源事实；视觉及整图验收仍独立。

单个历史截图超时经明确本地人工审核后，可信Host可装配新的已保存检查点：须原匹配成功终态、空实体变更/恢复ACK、明确Native/布局及保存前后审核、原manifest哈希、用户审核回执和新DWG/快照哈希。此流程不解除或编辑旧屏障，也不让`/quality resume`接管旧窗口；其它未知写入仍禁止，完整fork映射、Native/源及新视觉门不变。没有Agent工具可创建这项授权。

### 路径字形的独立复核

复杂重绘中的路径也可能表示文字。局部曲线拟合无候选时，Harness可自动复用已有局部定位和独立文字读者，对一个完整、孤立、当前范围内的文字假设进行只读复核。主Agent可选择获支持的精确提案进行局部迁移；OCR与只读复核不授予写入权限，也不表示整图通过。服务或证据失败仍暂停交回调度器；全部区域、全局及DWG验收保持必要。

局部几何组查询中的`migration_budget`由编译器使用的同一程序函数计算。旧路径修正历史不消耗这项独立组迁移额度；旧路径数量也不等于新图元数量。主Agent应按实际提案中的形状数量和返回上限判断表示容量，剩余额度本身不表示源证据、权限或验收通过。

完整路径文字组查询也可直接补做同一有界独立源复核，无需先调用曲线拟合。实际可见工具集变化以`agent.tools_active`记录，用于区分模型自述与程序装配；该记录不改变权限或验收。

### 修正坐标框

复杂源图修正的组查询默认使用原图像素，也可显式设置`coordinate_space=repair-normalized`，以本轮最初附带的主原图裁片为0..1坐标框。它不指CAD图或后续查看裁片。几何提案可用`geometry.coordinate_space=group-normalized`，相对于查询返回的`source_crop`；仍须复制原始`bounds/group_ref`，圆/弧半径按短边归一化，线宽仍为原图像素。程序先转换，再执行原有范围、归属、端口、权限与验收检查；越界不会被自动钳入允许范围。错误反馈包含实际源图框和当前缺陷框，二者不可混用。

几何组查询还区分报告成员与额外局部/穿越成员。仅在`bounds`内提案，`effect_bounds`为只读验证halo；框外段由程序精确保留。不完整成员列表在派发前返回`expected_ids`，允许同一受控回合纠正；独立源图、Native、权限与视觉检查继续执行。

几何组查询可返回受限的`source_observations`：原图像素坐标的横竖墨迹跨度。裁片可能切断笔画，交点可能合并，曲线/斜线可能无结果；可见墨迹厚度不是已批准的CAD线宽。模型仍须自主选择完整的源支持提案，并通过独立源角色、覆盖、拓扑、Native和视觉检查。源处理程序资源失败时不写CAD，交回Scheduler。

原图窗口的模型缺陷框只是搜索线索。在局部复核成为修正目标前，两次独立纯源读取选择程序编号区域，再由Harness换算原图坐标并保存读取结果和图像哈希。定位缺失或冲突时保持待验，不能退回整窗任意实体候选。定位不批准CAD写入或完成任务。旧的未核对定位线索归档后重新评审；已准入的已知操作前缀继续遵循原恢复检查。

同一任务运行中，只有源SHA、裁片、请求描述和网格版本完全相同的有效纯源定位结果可复用；每次先校验当前源哈希，未决不缓存。它不复用CAD图或旧CAD验收，不清零调用用量。

文字预检仍会拒绝切断原图墨迹的框。若返回`completion_hypothesis`，它只是最多向外8个原图像素、经连通分量及原隔离检查得到的完整框建议，不是文字识别或执行批准。Agent可选择建议，重新查询完整当前实体组并请求两次独立源读取；原拒绝记录不升级为通过，owner、权限、Native和视觉检查不变。贯穿搜索边缘的导线/边框不会得到此建议。

源图局部修正时，Agent的`cader_locate_source_labels`可用可选`bounds`与`coordinate_space`缩小当前缺陷附近的只读查询。`source_ink_regions`提供最多128个连通墨迹框、64个横/纵行框假设及独立截断标记；它们不是文字、CAD实体或写入批准。原图框线也可能是一个大组件。Agent应结合实际原图，选择一个完整可读的字符串，重新查询其全部路径并通过原有两次独立源读取和全部执行/验收门。局部列表截断无需阻止已观察小块的渐进绘图，未观察区域仍待验。

标签成员容量拒绝可附`membership_diagnostic`，区分空组、路径超量、顶点超量，返回实际计数及原63/4096上限。当前具备定位工具时，`next_readonly_action`指向原有当前修复区域的只读定位入口；应选择完整对象后重新查询。计数不是源图读值，也不允许丢路径、切字、提高上限或绕过归属、源、Native与视觉检查。

当前完整绑定的纯源标注中，两个clear读者方向一致且仅连续ASCII普通空格数量不同时，将其作为排版差异，原始字符串保留；大小写、数值、单位、正负号、缺失词间隔及其它空白仍严格比较。不生成用户确认或验收通过；经完整校验的历史空格差异拒绝可触发新的独立源读取，原失败保留，真正或较新的分歧继续拒绝。Native字值、实际字距及版式视觉检查仍须通过。
局部文字查询缺少完整OCR候选时，程序可在核对完整当前归属组后，通过`next_readonly_action`提供已有的`cader_review_source_label`独立只读复核入口。Main仍须据实际原图提出字面值和方向；定位器为空不等于源模型已拒绝，也不授予写入批准。图形修复的Schema明确各类形状的必填字段，多段线须显式提供`closed`；错误参数在源编译和Native派发前拒绝。

MCP明确声明`query_entity_presence`能力时，删除成功的Native ACK后可用完整ModelSpace ID枚举核对准确目标已缺失，避免读取每个实体的几何摘要。它不刷新全图缓存，不替代批次、几何、视觉及保存/重开DWG检查。旧服务仍使用原全图读回。已声明的新观察无效或失败时保留写屏障；COM查找报错不能证明实体不存在。

几何查询碰到源索引文字时，原查询仍被拒绝。`query_alternatives`可在同一框内提供最多4个不含文字、经原完整group门核对的只读子查询（最多检查12个候选，明确省略/容量标记）。主模型须据原图选择相关小框并重新查询；建议不遮罩文字、不授权写入。现有几何primitive的`width`单位为原图像素、范围0.25–20，仍须通过源角色、墨迹/灰度覆盖、拓扑、外部保留、Native、视觉和完整图纸验收。

独立源文字读者遇到畸形或截断JSON，只有在没有提交任何报告、没有执行工具时，才可对同一原图只读重试一次，并检查原图哈希、取消与原任务额度，所有实际用量继续累计。已有reject/uncertain、已提交报告、CAD/文件/Shell操作及QUOTA不经该入口重试。`source.label_format_retry`只表示技术报告恢复，不能当作源判断或绘图验收通过。


局部几何修正的`cader_source_geometry_group`可返回`source_boundary_context`：源像素边缘接触及最多4个经原完整组门预检的重新查询入口。它们不是物理连线判断或写入批准；Agent须结合原图重新查询，并通过全部源、拓扑、Native及视觉门。实际运行中的旧进程不会热更新。


大图全量只读观察可显式配置`observation_timeout_ms: 600000`（1000–1800000ms）；未配置时沿用`tool_timeout_ms`。仅旧`query_entities`和受控操作`query_entities`、`query_verification_entities`使用它，绘图、保存、截图仍按普通超时，检查点仍按`checkpoint_timeout_ms`。不增加总任务额度，不重放或重连；`CAD_OBSERVATION_TIMEOUT`保持待验，不证明写入未知或保存完成。配置改变须新建受控连接，不热改现有进程。

局部文字/几何表示迁移仍使旧验收报告失效，但同一连接和文档会保留“已实际检查窗口”的排序提示，优先检查尚未观察的窗口。提示不是通过证据，跨恢复/连接/原图/窗口变化失效；全部原窗口、全局及DWG仍须通过独立验收。修正上界1–256由配置、真实DSH运行时和执行授权共同校验，默认3、当前任务实际授权及其它预算不自动改变。初始化失败未返回质量结果时，以`verification.json`为诊断入口，不显示虚构的0/3或新quality路径；原检查点继续待验。

`source_boundary_context.raster_edges`明确原图栅格的四边像素索引（右/下为bounds减1），不等于几何外部端口；`rejected_queries`说明候选为何触发文字、感知或完整组保护。候选全被拒绝时保持空建议，不绕过原门。


整窗/局部配对视觉检查可获得`native_window_catalog.observed_text`：当前CAD查询中的文字与WCS框，最多32条、2048字符，并显示省略数和哈希。它用于核对视觉读字分歧，不是原图期望、逐字像素对应或可读性通过。原图独立读取、实际图像及所有完整验收条件仍必需。
完整源窗口的视觉缺陷需提供`reference_target={description,literal?}`：对象描述不含父报告坐标，真正印在图上的数值/坐标可作为待查literal。独立编号原图定位只接收语义目标，不接收父type/location/猜测框；`source-object-grid/2`与旧报告隔离。定位不是文字事实、CAD缺陷或写入批准，无法定位仍待验；所有源/Native/完整窗口/全局/DWG门保留。

局部几何修正的查询会提供绑定当前组的`protected_port_references`。支持该Schema的运行时允许line端点/polyline顶点使用`{protected_port:index}`，由程序解析为精确几何边界点；它不同于裁片最后一个像素，且不代表源图或写入批准。普通数字不会自动吸附，错组、非法引用及缺失连接仍被拒绝；完整源、Native、权限和视觉检查继续执行。进行中的旧运行时不会热更新。

受保护端口位于查询框的有限边界上。原外部端点即使落在边的延长线上，也只原样保留在外部路径中，不作为端口提供。真实角点保留相邻两条边的引用；程序不钳制坐标，不放宽提案验证。

已确认图形的完整源路径不能转为文字实体；邻近文字不会仅因包围框相交而被禁止。旧分类派生组在保留原证据与用量后按当前调度约束迁移，规划种子不等于几何完整成员，实际替换仍需完整成员和独立验证。

响应截断的自动恢复使用一次新的完整Native读回，同时校验检查点与有界恢复摘要，并记录task.output_retry；不会拼接不完整JSON或重放操作。读回/身份校验超时仍暂停。failed_before_dispatch的保存不是成功DWG，原工作图和证据应保留。

几何只读查询可同时返回有效主组与rejected_queries：可选扩大/子框的拒绝不否定已认证主组，也不授权被拒范围。只能使用实际返回的主框或重新成功查询的候选框；证书失败范围仍不可写。width为声明的线条覆盖参数，不提供HATCH/SOLID任意填充；任何点状墨迹复现仍须源、拓扑、Native与实际视觉校验。

源图修正的参数化圆/圆弧会编译为可编辑多段线，弦误差不超过0.15源像素，可用于细化粗折线；这不承诺原生CIRCLE/ARC类型，也不豁免实际源图、拓扑和渲染检查。

MainAgent配置的generation.progressive_reasoning_effort对Harness渐进阶段使用off，普通请求仍用reasoning_effort: low。这是已有的按阶段设置，不增加工具权限、不豁免验收；输出上限和任务总预算仍独立，实际采用值以model.route事件为准。

只读局部修正观察不等于原窗口完成。只有原完整窗口验证器再次确认其仍绑定当前新鲜Native、源图和文档时，才保留无关已验窗口；陈旧证据仍须重验。恢复就绪未变化时省去短暂drawing状态写入，原有全部Native校验保留。

复杂局部修复展示的前16条路径是规划提示，不是完整对象白名单。Harness在同一已定位缺陷范围内重新计算本owner的已确认成员，允许主Agent查询提示以外的完整小标签或图形；查询与执行仍共用完整成员、独立源图证据、Native、权限及视觉门。范围外对象和不完整/未知写入不会因此获准。

单路径修正既支持拟合器的candidate_ref，也支持主Agent提交原图像素坐标中的path假设，二者互斥。拟合候选被源图复核拒绝不等于该入口失效；直接提案仍须通过相同源图、Native、权限、修正次数和视觉门。

局部分析越界会显示SOURCE_LABEL_LOCATION_SCOPE_INVALID和当前源图frame/owner范围，可在原缺陷默认范围内重新查询；不等于OCR服务失效。几何提案漏接边界时，connection_diagnostic列出所有缺少的protected_port精确引用；程序保持拒绝，须重提完整受验证方案，不会自动补线或吸附。

## 高清缺陷保留与源事实交互

已发现的局部高清差异保持独立待验，较大窗口的视觉pass不能抹除。Harness复用受控视觉入口补做绑定原图范围的真实局部配对，并要求显式复核旧主张；旧报告不是标准答案，允许用当前像素证据否定误报。取消/无效结果继续待验；当前局部Native内容、文档、源图或待验主张变化会使旧解决记录失效。共享包围框而内部几何变化也算变化。原完整窗口、全局与保存重开DWG验收仍必需。进行中的旧进程不会热加载该修复。

受控检查点恢复先保留旧窗口里的高清待验范围，再移除旧owner视觉通过和解决记录；新图纸必须重新拍摄并明确复核，原图、旧报告及账本保留。

历史容器可能包含邻窗报告；待验细节按报告实际绑定的源窗口分配。声明与crop冲突仍拒绝，归档位置不会扩大查询或绘图范围。

相邻待验细节可共用受控高清取景：共享窗口最长边最多256源像素，每组最多24项独立条件；较大原窗口单独检查。每项必须明确通过，原生实际内容像素密度、源/文档/Native绑定不足则继续待验。图片放大或大PNG空白边不能代替真实清晰度；共享不豁免原完整窗口、全局和DWG验收。

用户通过现有澄清流程确认的原图文字、方向或图形分类，会按原图SHA和当前裁片交集传给主Agent及视觉复核。确认只解决源图含义；CAD中的字形、位置和连接仍独立验收。确认变化会使相关旧视觉缓存/细节解决记录失效，其他区域的已用额度不会重置。冷恢复保留局部修复范围；共享高清复核仍逐项保存独立条件与实际报告摘要。旧进程需在正常保存检查点受控恢复后加载这些修复。

渐进局部修正中，`cader_review_cad_view` 首先提供绑定当前源图/CAD的观察。已有观察后的新问题（最多2000字符）可请求一次独立复核；问题只是假设，不改变原任务、范围或条件。同一原观察/Native/源事实epoch复用有效结果，改写问题不会重复投票。Main只读结束而漏调用时，Harness可补做同一入口。取消、无效报告或Native变化保持待验；局部pass仍不能替代细节、完整窗口、全局及DWG验收。

### 局部几何覆盖拒绝的位置反馈

`SOURCE_GEOMETRY_SOURCE_SUPPORT_REQUIRED` 可携带 `source_feedback.coverage_diagnostics`：缺失和多余像素的完整计数、现有允许值，以及每类最多16个原图像素位置（左上原点、y向下）。`truncated` 表示仅列出部分位置；这些不是CAD坐标、绘图指令或验收通过。适配器核对原范围、计数、样本容量、顺序及截断标志；旧报告可不含此字段。单路径2px支持与组合图形1px覆盖是不同检查，前者通过不能覆盖后者失败。所有原容差、源角色、拓扑/端口、Native、视觉及完整图纸验收保持不变。


截图失败诊断：`CAD_CAPTURE_FAILED_FROZEN`表示截图执行或状态恢复结果未确认，保留原请求与图纸并通过`/mcp doctor`核查；不得重复导出、重连解锁或把已有PNG当作验收。原后端不可查询时，先人工审核隔离范围再受控恢复。`CAD_CAPTURE_PENDING_VERIFICATION`表示原生回执证明未发生打印修改或状态完整恢复，但没有形成可验收图像；仍交回Scheduler核验，不能宣称完成。旧清单中的这两条固定内部消息也会映射到对应诊断，不改写原审计。


受控检查点恢复会沿用该次审核的MCP输出根。程序后续保存保留原文件名，并在返回值中同时给出原请求别名`original_requested_path`、管理目录下请求路径`requested_path`和实际独占产物`path`；`/quality`分别显示请求别名与`managed_requested_path`。新路径仍按当前权限审批，旧别名的授权不自动覆盖另一目录；MCP固定根与禁止覆盖不变。若保存末端失败，具体`DWG_SAVE_FAILED`或`DWG_DELIVERY_VERIFICATION_FAILED`不会再被较早的输出截断/空响应盖住；原模型失败和详细原生错误仍在审计中保留。


小范围修复观察会为长边小于128原图像素的候选补充同一父窗口内32–64像素上下文，Source/CAD均按实际新观察框配对。它帮助辨认被裁断的结构，不能增加原图分辨率、扩展写入框或替代最终验收。缓存既要覆盖真实上下文，也要覆盖该次原候选目标；上下文中的用户确认事实变化也重新核对。


若用户明确要求修复某处扫描断缝、按完整矩形框线重绘，可由用户确认入口记录限定范围的目标意图：

```text
/quality clarify {"kind":"geometry","bounds":[100,100,200,180],"classification":"frame-outline-intent","restoration":{"kind":"complete-frames","expected_count":2,"description":"只补此处框线的扫描断缝，不连接其它导线"}}
/quality resume
```

范围为原始源图像素，框数和描述必须来自用户实际确认；Agent没有创建确认的工具。当前仅支持有真实角点和至少三条边证据、受测量线宽约束的轴对齐矩形框。意图不判定框内笔画是文字还是图形，也不是写权限或验收通过。Harness保留原图与原墨迹，仅生成绑定回执的有限期望框边；候选源支持和全图残差使用同一目标，外部端点、原有内容、两次独立源角色、串行写入、Native读回、实际视觉及最终DWG检查继续生效。未完成的框数和缺失视觉条件阻止完成，不能全局降低像素阈值或自动闭合其它导线。

完整确认范围内的局部组若没有表达足量闭合框，批次预检返回`SOURCE_FRAME_INTENT_INCOMPLETE`，在昂贵Native/源图检查之前拒绝，附确认数量与候选数量。可在现有缺陷/归属权限内重新查询较小完整组做增量修复，不能修改旧group_ref/bounds，也不能免除最终已确认框数及独立视觉检查。

局部修复观察不能因“与原始扫描相符”的视觉pass而清除尚未完成的补框目标。Harness会将适用的框线条件注入观察/复核，拒绝复用遗漏这些条件的旧缓存，并通过source_frame_goal_state向主Agent显示程序进度。当前已确认目标不足时仍必须进入规划，视觉复核不能代替该程序条件；没有修复进展则显示SOURCE_FRAME_INTENT_PENDING。局部进展和无关区域仍遵守原权限与验收规则。

候选框边界完全相同时，在源辅助进程前返回`SOURCE_FRAME_TARGET_DUPLICATE`，附候选数、唯一框数、多余重复数及重复边界、候选框索引/ID；局部查询同样适用。不同起点、绕行方向或线宽不能让同一边界成为两个框。Main可在同一有界回合观察原图并修正提案；程序不静默删除或去重候选，完整成员、最终框数、写权限和全部质量门继续生效。

恢复旧检查点时，若历史调度已清除已确认补框组的待办，新版会一次性迁移该规划路由，复用原事实并保留旧尝试记录；不清零任务用量、Native证据或几何迁移上限，不重开无关图形分类任务。未完成Native前缀必须先完成对账/观察，不能借路由迁移重放。

已确认补框的规划范围采用确认框本身，观察上下文另行标识，不能把padding当作修复目标。确认加载器与Scheduler使用同一个规范证据标识，避免局部种子被静默丢弃并回退整窗；旧补框路由一次性迁移至frame-goal-clearance/2，历史与用量保留。看图额度耗尽后工具仍可发现，返回IMAGE_VIEW_BUDGET_EXHAUSTED，image_catalog.crop_allowed为false；不增加图片额度、文件权限或CAD权限。


质量状态采用紧凑JSON。几何替换保留每份不同祖先路径记录、完整原组审计及原保守修正计数，避免相同历史在每个子目标重复放大。只改变存储，不改变源图/Native/视觉门、额度或256MiB读取上限。旧超限记录继续保留并阻止执行，须由可信流程核对同值存储迁移；不能截断历史、修改计数或重绘来绕开。


可选只读文字假设违反原尺寸、完整成员或已确认图形保护时，返回不可用，不再误判为技术证据故障；不授予写入，须另选完整局部并重新查询。资源、供应商、源文件变化与Native故障仍暂停。严格审核的新检查点恢复可将有效的窗口调度标记绑定到新owner，并记录原清单来源；仅保留检查顺序，旧报告、Native/视觉验收和细节通过仍清除，所有窗口/全局/DWG条件必须重新验证。

能力目录在每次模型请求时按当前Registry和toolSet重新装配为当前提示段，保留用途、触发条件、输入输出和可用状态；不再将相同长描述复制到每步预算历史。Available继续刷新当前工具名、任务阶段、预算、图片及权限。描述和旧快照都不授予调用权限，实际工具Schema、执行guard和质量验收仍强制生效。

已提交图元遇截图、视觉或后续读回中断时，`/quality resume` 会先重新检查待验项的实际Native状态，再继续受控视觉检查；旧检查缓存缺失、为空或记录旧失败，不再导致循环等待。检查结果会先持久化，但不等于视觉或整图通过，也不会重放已确认绘制。剩余批次待验使用`SOURCE_PENDING_BATCH_VERIFICATION_REQUIRED`提示；历史旧代码保持原样。源/连接变化、未知写入和未完成前缀仍按原对账机制处理。

局部几何修正中，编译器精确保留的范围外历史路径沿用源索引的4096点上限；不再误用模型新提案的256点限制。原顶点、线宽和闭合状态保留，不做简化或拆分。模型新提案仍最多256点，原完整成员、范围外等价证明、批次预检、Native读回和视觉验收仍必需；超限不会自动放行。旧运行进程不会热更新。


Available任务、预算和图片状态每步只装配当前快照，原工具结果保留在对话中；queued续执行结果以明确的程序工具观察反馈，不代表用户授权。绘图任务在每次模型请求前共享预留输入估计和输出额度；不足返回`TASK_TOKEN_REQUEST_BUDGET_INSUFFICIENT`，无法估计返回`MODEL_REQUEST_ESTIMATE_INVALID`，交回Scheduler保留进度。预估不是精确计费保证，实际provider用量始终累计，超额也不抹去；不会自动提高任务总上限。请求结束或失败释放在途预留，带非零`model_token_reservations`的检查点不能当作已结算状态恢复。旧进程需受控加载新版本，不能热改用量或绕过原验收。


完整窗口的一个裁片若有效但待确认、没有具体缺陷，Harness可复用当前相邻裁片的有效通过证据，对同一原截图做一次独立上下文复核。原完整条件不变；新报告仍须明确通过，失败/取消/继续待确认均不能完成任务。旧报告、相邻证据绑定和复核结果保留，Native/source变更、无有效相邻证据或循环证明不会放行，也不追加截图或重置重试额度。细节和整图验收仍单独必需。


精确保留的历史范围外路径在 TypeScript 与 Python 源图检查层均沿用4096点契约；模型新建提案仍最多256点。历史路径不会因进入另一个校验层而被当作新提案拒绝，也不会被简化或拆分；整体资源上限、范围外不得穿入内部、源支持/灰度/拓扑/Native和视觉检查仍生效。


### 用户确认源图验收口径

源图驱动的渐进式任务可通过用户命令明确选择验收口径：

```text
/quality clarify {"kind":"fidelity","mode":"engineering","note":"按工程内容与可读性验收"}
/quality resume
```

`engineering`仍强制满足元件、准确文字/数值/单位、连接、相对布局、可读性和全部明确要求，包括已确认闭框。仅未指定且不改变含义、不遮挡/重叠的轻微字体、字距和线宽差异列为建议；漏线、错连、错字和压线仍不通过。`source-appearance`要求原图外观保真。不自动替用户选择口径。

回执绑定原请求和源图，是用户决定，不是Agent工具、源图观察、写权限或验收通过。改模式须以`supersedes`引用当前回执ID；同模式幂等，不刷新重试额度。原manifest和旧报告保持不变；续验保留实体、操作、所有用量和原起点，废止旧视觉通过，重新完成绑定新口径的窗口、细节、全局及保存DWG检查。unknown/frozen或未完成Native前缀仍先对账。

图元参数错误现在优先显示对应kind分支的具体错误路径，例如端口引用的错误层级；原Schema校验仍是授权依据，诊断改进不放行非法参数。

几何预检可返回`topology_diagnostics`：列出缺失、新增或歧义的边界像素接触与失败原因。坐标属于原图半开裁片，右/下接触像素为`right-1`/`bottom-1`；它们用于继续查询源几何，不是CAD实体端点或连线指令。总数完整、每类最多16样本，Harness复核原因与位置。旧`protected_ports_match`仍只说明源图观测到受保护接触；候选必须另行满足全部边界、连接及其它准入门。

源图修正中的感知窗口可以重叠，路径归属仍各自独立。当当前归属无法查询完整对象，而相邻归属对**同一已定位裁片与缺陷**能通过现有只读完整成员校验时，Scheduler会记录`SOURCE_QUERY_OWNER_HANDOFF`，重新装配目标窗口后交由主Agent规划。它保留旧队列、报告摘要、实际用量及失败条件，不自动绘图或授予通过；重复交接不刷新目标队列。unknown、未完成写入前缀、不同活动任务或已到尝试上限时不交接。没有合法归属时仍保留待验，不放大范围或改写所有权。无需新增用户命令。


非文字源区的独立观察若报告clear空白，但同一原图ROI中有相对页角背景的强对比像素，Harness会保留初始报告并触发该读者最多一次新的独立源图复核，记录`source.geometry_role_recheck`。像素计数仅用于发现矛盾，不识字、不批准几何、不改判结果；文字、uncertain或reject不会因此被覆盖。每次实际复核照常计入模型及源复核预算，最多两位读者各补一次。仍有分歧、取消、额度不足或服务失败就交回Scheduler；原两次独立角色、源支持、拓扑、Native和最终视觉验收继续强制执行。旧证据不改写，无新增用户命令。
经审核的检查点恢复到新连接后，窗口按核验新鲜度排序：没有有效访问记录、上个owner重绑定的排序提示、当前owner已核验窗口。旧提示保留溯源，不作为当前视觉报告或验收通过；表示修订仍废止视觉通过，同时保留有效的同owner调度历史。这里只改变核验顺序，Native前缀、源图/视觉/细节/全局及最终保存DWG检查仍强制执行，不增加命令或权限。
同一实际运行中，重叠修正窗口共享同一源图/CAD证据状态已经独立核对的一次复验。原登记、报告或拒绝保留在原历史中；切换窗口或改写问题不增加复验票数。只在已完成报告仍有效、仍与当前凭证一致时复用；失败或过期证据继续阻断，图像凭证守卫保持，不代表窗口或整图通过。不增加命令或权限。

保留细节核验会为小于128源像素的窄小目标显示同一原图/实际CAD中的周围上下文，最多向各侧补64源像素并受原窗口边界约束。原目标框、历史主张和每条检查条件保留；上下文不扩大编辑或细节验收范围，历史局部框也不证明它包含完整字形。共享图对仍限256源像素和24条条件，原生图像的实际像素密度门不变。细节通过还绑定实际观察上下文的完整Native投影和源事实，上下文变化会重新待验；旧裁断范围的通过不能代替新的上下文核验。完整窗口、细节、全局与DWG复开仍须分别通过，无新增命令或权限。

只读源几何观测始终返回`geometry_supported=false`，即使保留路径的线宽包络已覆盖整个目标。测量与拓扑仍仅供诊断；提案源支持、独立源读、Native和视觉验收继续分别执行，无命令或权限变化。

几何反馈可含`topology_diagnostics.raster_voids`：实际源/提案栅格的封闭白区完整计数，以及每类最小的最多16项样本。样本提供白像素数、原图像素半开边界和一个实际白像素`raster_seed`；`truncated`表示省略了其它样本。单像素孔洞仍计数，适配器核对计数、范围、顺序及容量。位置与大小不能分类扫描噪点、授权编辑或豁免原拓扑/覆盖/源角色/Native/视觉门；旧报告可不含该字段，无新增命令或权限。

Native选择导出明确恢复并清理截图现场后，可保留观察失败而不误造未知写入；冻结、未知和未恢复操作仍阻止续跑。严格校验的仅窗口/调色板WMF经Windows GDI真实解码为空白时，可产生negative_only程序证据：只可判可见性/可读性失败，不证明对象缺失、Vision通过或质量通过。

有界修正可重读一个已确认由机器生成的Native标签。替换须通过两次新的独立原图读取、新版方向上下文绑定、墨迹隔离、当前Native核对、精确串行创建/删除ACK和新视觉验证。用户确认祖先、未知结果及无关旧Native文字继续保护，三次谱系上限跨恢复保留。小字形增加原图方向上下文，不扩大目标或写权限；独立读者不接收当前/猜测Native字面值。

源确认可在候选仅有少量留白变化时，按同一当前Native TEXT完整成员绑定，仍限于原8像素、当前索引和完整IDs。仅当确认框中没有完整path成员且恰有一个完整包含的TEXT成员时启用；原path组行为不变，歧义Native组或部分框外Native不新增绑定。原确认框/回执不改；该观察不授予旧Native编辑权限，不豁免谱系、归属、纯文字、墨迹、Native、ACK或视觉门。

源文字报告revision 3把字面值/方向不确定与完整纯文字归属分开：能确认完整单一文字标签但读不清时可报告uncertain及null字面值/方向，不因识字不清自动pure_text_region=false。导线、框线、图符、邻字、截字或文字/图形类别不明仍须false。只有实际需要重定位才给候选。有效同源用户事实可解决字面值/方向；两次新归属观察及全部墨迹、Native、权限、ACK和视觉门保持。旧报告保留为历史，新编辑仍需新读取。

裁断墨迹的拒绝可附带`cut_ink_diagnostic`（`source-cut-ink-boundary/1`）：在原有3像素隔离halo内，给出跨框连通分量接触各边的计数和最多16个原图像素样本，截断样本不丢总数。它不是字形、替代框、源读取或写入批准；空框及已隔离框不新增该诊断。应重看实际源图，再重新查询一个完整纯文字组；隔离、双独立源读取、Native、授权和视觉门均不变。

### 原生 DWG 副本的字体复核

`live-smoke --engineering` 的原生修改回执在 `revision.reexported_font_names` 记录复开后重新核对的字体文件名数量。只在字体家族及粗斜体等检查通过后处理 ASCII 文件名大小写变化或有明确家族的 TTF 文件名省略。回滚不接受新的文件名漂移。回执不证明出图视觉一致或电气签认。端子候选分析见 [benchmark](../../benchmark/README.md)。

## P3.98 (2026-12-29) · 复核只有过孔的分量与未分网焊盘

按[原件目录与示例](../../benchmark/README.md#p398-双面轮廓与孤立过孔)准备一对已登记的原理图和配板。使用各自的 64 位小写十六进制 SHA-256，不传 PDF。可用 `node benchmark/eagle_power_agent.mjs --help` 查看语法。

```text
node benchmark/eagle_power_agent.mjs p398-20261229 <原理图摘要> <配板摘要>
```

- SparkFun 陀螺仪板返回 `supply_islands`。从 `next=review_via_only_components` 开始，逐一核对三个只含过孔的分量。共享地有五个焊盘没有显式走线端点。另一个信号的一只通孔在上下层分别接到两棵树。请按 `review_tasks` 查实际铺铜、镀孔及同版记录。
- Hothouse 返回 `pad_touch`。从 `next=confirm_unassigned_pad_intent` 开始，核实一个无引脚映射、无信号归属的焊盘为何与另一焊盘共边 1 mm。要查看上一批的远端交叉及四臂对照，仍使用 `p397-20261229` 和对应批次原件。
- 成功退出 0 仍为 `needs_evidence`、`mapping=refused`。退出 1 且返回 `unverified` 时核对目录、版次、摘要及权限。参数数量或摘要格式错误、重复摘要均退出 2。只读复核不判定导通、工艺合格或工程签认，不启动 CAD 或付费模型。
- 电源和修复回执的 Agent 现在均在运行前、工具输出前、运行时清理后核对同一目标。只派发一次。最终核对未通过时，以 `unverified` 为准，不据中间输出继续修复。

## P3.100 · 复核三处四臂试验

按[登记的 OpenEVSE 图对与准备方法](../../benchmark/README.md#p3100-四臂分项诊断与只读规划)放好同版文件。依次传入原理图和配板的 SHA-256，各为 64 位小写十六进制字符。不传 PDF。

```text
node benchmark/eagle_power_agent.mjs p3100-20261229 <原理图摘要> <配板摘要>
```

确定性 Agent 只读派发一次。`mapping=matched` 仅表示完整图对的 305 个接点匹配，任务仍为 `status=needs_evidence`。三处缺口分别在内存注入。`branch_diagnosis.transfer` 分列首轮三处拒绝及揭盲后一处精确逆补。命令不改原件，不调用 CAD 或模型服务。

按 `blockers` 的优先级处理。`review_tasks` 共六项，从 `next=verify_duplicate_marker_identity` 开始。

| 试验 | 待核证据 |
|---|---|
| 2 | 回到源编辑器核对两个同位接点的对象身份。两种对象归属均能解释接线。另查该信号另一段的未布线标记和短线。 |
| 1 | 核对远端供电锚点和实际覆铜。单线远端叶可区分本地两解，板图未提供该地网的显式走线。 |
| 3 | 对照同版记录核验六端树投影。精确逆补仅经过内存试验。 |

退出码 0 不授予修复或投影许可。退出码 1 表示 `unverified`，应舍弃临时观察并检查图对、授权及文件稳定性。参数个数有误、摘要格式错误或重复时退出码为 2。运行开始前、工具交付前及清理后均复查绑定。单次读取内发现换件即拒绝，包括等字节替换。上述检查不持续锁定文件。

第三处另有[四态离线复验](../../benchmark/README.md#p3102-六端树四态复验与属性归属)，可将修复和撤销后的端点分别与对照件比较。该复验独立于上面的命令。真实印刷、原生 DWG 行为和实际导通仍待核。

## P3.103 · 复核第三处六端树

按[图对和依赖准备说明](../../benchmark/README.md#p3103-六端树复验接入只读规划)放置独立副本。两个摘要与 P3.100 相同，使用新的批次目录。此命令**只复核第三处**。

```text
node benchmark/eagle_power_agent.mjs p3103-20261230 <原理图摘要> <配板摘要>
```

从 `next=check_secondary_branch_anchors` 开始，沿第三臂核对两个次级接点和三个端子。中央四臂按源文件导线顺序从 1 编号。`arm_review` 中的 `missing_if_omitted` 表示其他三臂都接回时，单缺这一臂还会丢失多少对端子关系。少第三臂缺 9 对，单缺其他任一臂各缺 5 对。这些集合相互重叠，不能相加。

- `six_terminal_replay.matched_pairs` 依次给出受损、修复、撤销和单独构造的洁净对照四态命中数，预期为 1,936、1,948、1,936 和 1,948。16 种组合只有全补时恢复全部关系。
- `review_tasks` 还列出端点身份与逆操作、同版功能脚图形、笔宽、其他信号的未布线段、原生复开撤销和整页打印比对。工具不下发编辑指令。
- 退出码 0 返回 `needs_evidence`。本次使用确定性 Agent 和内存 DXF，实机、印刷外观及物理通断仍待验证。退出码 1 时丢弃结果，检查登记副本、corpus 依赖及权限。退出码 2 表示参数有误，不要传入 PDF。

## P3.104 · 复核修复副本的原始属性归属

继续使用所选案例的[八份已登记回执](../../benchmark/README.md#p3104-原生属性归属与文字锚点)。命令参数和成功输出不变。以 35 号为例，从修复态回执取出运行目录末级名和修复 DWG 的摘要。

```text
node benchmark/eagle_agent.mjs p396-20261229 35 <修复运行短名> <修复件摘要>
```

工具先读取两份源投影和十份已有二进制 DXF，再核对绘图读取器解析前的记录。每个属性与序列终止项都要归属正确的块引用，并核对属性身份、内容、标签、字高和位置。十份读回包括四次保存、两次编辑输入和四次打印输入。复查不会重新启动 CAD。

如果 Agent 返回 `unverified`，请丢弃临时结果，检查两份源投影、原始读回和各自的回执。另存 DXF 可能覆盖原始归属证据，应保留原始字节，不重派编辑。返回 `scoped_match` 也不授予写入或工程签认。

## P3.109 · 复核已保存的六端树修复

在[原登记工作区](../../benchmark/README.md#p3109-六端树回执接入只读-agent)依次提供独立登记的索引文件和修复 DWG 的 SHA-256。两者均为 64 位小写十六进制，且不能相同。索引摘要覆盖登记文件的完整字节。

```powershell
node benchmark/eagle_sheet_agent.mjs p3109-20261230 <索引摘要> <修复件摘要>
```

确定性 DSH 与 Cordis 组件调用一次只读工具，联合核对原始资料、两个独立保存件、实机修复与撤销、四份校样。另有两次先前的校准运行。命令不启动 CAD 或模型服务。

- 退出码 0 返回 `needs_evidence`。`sheet_cycle.observed_pairs` 依次对应受损件、修复前重读、修复复开、撤销前重读、撤销复开及独立原版。四个像素计数的前两项为整页，后两项为局部。`isolated_arms` 仅对应两次局部渲染。
- `review_tasks` 列出两处共享地网、实物通断与线芯归属。该计划不授予写入或工程签认权限。
- 退出码 1 表示未核实，应丢弃临时结果并检查原登记和依赖。工具执行后证据再变化也会撤回计划。退出码 2 表示参数不合要求，可用 `--help` 查看。不能靠从待核材料重新计算期望摘要来补全缺失回执。

## P3.111 · 分项复核两处共享地网

在[原登记工作区](../../benchmark/README.md#p3111-共享地网分项复核与原生对照)使用 P3.109 的两个独立 SHA-256 摘要，均用小写十六进制。在末尾加上选项。

```powershell
node benchmark/eagle_sheet_agent.mjs p3109-20261230 <索引摘要> <修复件摘要> --ground
```

本地 DSH 与 Cordis 组件按确定性输入调用一次只读工具。先复核六端树实机回执，再核两处揭盲后的原理图试题及配板。省略选项仍执行 P3.109 复核。

- 退出码 0 时，`sheet_cycle` 对应第三处。只有这处有实际保存的原生修复和撤销。`ground_cases` 的两项均为原理图内存试验。各自的两个端对数依次对应受损和候选状态。`missing_by_role` 将缺对分为本地、单线叶、同点触点及其余远端。
- 最终快照一致后，`needs_evidence` 通过 `review_tasks` 列出第一处覆铜、第二处重复标记及未布线提示，再列出两处缺少的原生闭环、实物通断和线芯归属。图上有路径仍需现场核实。
- 退出码 1 时应丢弃临时结果，核查登记、范围、原始导出和本机依赖。退出码 2 表示参数有误。命令不启动 CAD 或模型服务，不编辑、重试或签认。

要对比同一 DWG 的两次既有导出，请用锁定的 corpus 环境运行离线对照。

```powershell
uv run --project cader-mcp --locked --group corpus python -B benchmark/native_alternate_read.py <工程运行短名> <对照短名>
```

使用 `.cader/runs/` 中的运行短名。第二项也可为[已绑定的备用导出](../../benchmark/README.md#p3111-共享地网分项复核与原生对照)。受限 AC1032 读取要求原生完成回执。退出码 0 仅返回对比计数。退出码 1 时保留原有资料，核对来源和绑定。未知块目标继续待核。

## P3.113 · 复核多焊盘逻辑针与远端交叉

在仓库根目录使用已锁定的 Python 环境和获授权的[六文件登记](../../benchmark/README.md#p3113-多焊盘逻辑针与分层复核)。先构建工作区，再运行离线复核。

```powershell
pnpm build
node benchmark/eagle_contact_study.mjs --help
node benchmark/eagle_contact_study.mjs p3113-20261230 <multi-sha256> <remote-sha256>
```

依次传入可信登记提供的两项不同的小写 SHA-256 摘要。Agent 无权选择文件。通过一次确定性 DSH 工具调用，分别对照两份受损图、原件及同版配板。三次快照须一致，最后一次在运行时关闭后读取。

- 退出码 0 且状态为 `needs_evidence` 时，列出六项待核任务。`multi.logical_missing` 按逻辑针对计，`multi.terminal_missing` 按焊盘键对计，二者不能相加。`unwitnessed_board_pairs` 分项列出目标网上没有显式端点路径的对数，不能据此判为开路。
- 退出码 1 时丢弃计划，核查输入版本、授权和本地依赖。退出码 2 表示参数错误。
- 两例均为揭盲后复核。命令不调用模型服务或 CAD，不能授权修复、验证实物通断或签认图纸。

## P3.120 · 分别复核两道四臂试题

在仓库根目录执行。按试题顺序填入可信登记方提供的两项不同的小写 SHA-256 摘要。命令只读已登记的原理图、配板和原始观察，不接受文件路径。详见[登记约定](../../benchmark/README.md#p3120-双题四臂只读复核)。

```text
uv sync --project cader-mcp --locked --group corpus
pnpm build
node benchmark/eagle_pair_study.mjs --help
node benchmark/eagle_pair_study.mjs p3119-20261230 <first-sha256> <second-sha256>
```

- 退出码 0 且状态为 `needs_evidence` 时返回九项待核任务，从核对八角形过孔开始。`first` 和 `second` 分别表示同一设计中的两次单独损伤。每题各恢复六个端对，不能相加或合并操作。
- 退出码 1 且状态为 `unverified` 时不发布清单。检查登记、题序、本地依赖和授权。退出码 2 表示参数错误。
- 确定性 DSH 只调用一次只读工具，复核前、复核后和运行时关闭后的三次快照必须一致。本次揭盲后复核不调用 CAD 或模型服务，不授权修复，不确认整板、现场通断或线芯归属。
