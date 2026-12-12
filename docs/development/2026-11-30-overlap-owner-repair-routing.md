# 重叠观察窗口到真实归属区域的修正路由（BUG176）

2026-11-30，Issue #20 / Milestone 3。继续用户原始大图真实联合验收；不是新领域框架或新的绘图计划。

## 已确认

源图感知窗口有重叠，Source Worklist执行归属互斥。当前完整窗口发现的边缘缺陷可能属于邻区的已确认路径；原调度只对失败观察窗口自身调用sourcePathRepairContext，丢掉邻区的可修正目标。真实保留报告的只读预检显示，一个失败窗口的目标分别归属4个区域；此前实际框线候选所在邻区不会由该完整窗口的失败直接排入修正。图纸仍待验，不能把Native ACK视为完整复现。

## 修改及边界

复用sourcePathRepairContext计算实际报告crop与已有已确认路径的段相交，将请求排到路径真实owner对应的区域。只接受绑定当前source hash的完整窗口报告；无定位、无关、已通过、未知状态路径或超修正上限不开放修正。保持原owner_point、Source ID、Native实体、目标文档与授权不变。

使用同一份实际失败报告作为修正输入，保留原窗口的失败证据及未验收状态；这不是把邻区或原窗口判为通过，也不声称精确CAD截图像素/实体映射。Main仍通过原source-batch选择有界候选，权限、独立源、Native、视觉、完整窗口、全局与DWG检查都保留。一次只给每个owner一个有效输入，未处理的其它失败不会被静默接受。

## 验证

pnpm typecheck、pnpm test 812/812（0skip）及pnpm smoke通过。新增9项测试覆盖跨窗口归属、原图不符、无绑定报告、无定位、无关区域、unknown和次数上限；Scheduler集成证明观察窗口没有本区路径时仍将Main调度到邻区，原失败报告保持，0实际模型/CAD调用。真实保留报告的只读预检得到4个owner路由、0模型/0CAD，仅为排队能力证据，不是当前Native判断或质量通过。

初次全量809/812：3个既有DSH fixture把失败报告写成无defects/定位。按真实接口补成显式source_bounds，并关闭这些纯路径调度fixture未模拟的可选图像重评；33项DSH/路由定向及全量随后通过。原失败保留。新增集成最初错误要求阶段必须固定blocked，实际既有Native读回可进入partial_verified；改验原窗口未verified且原fail报告仍存在，不放宽验收。

Python未变，本次未重跑其83项，将BUG175实际Ruff/83 pytest/offline smoke作为上一层证据。旧真实Node尚未加载本路由，新版完整实机结果另记录，当前整图未通过，Issue20/PR22不关闭。

## 回归宿主的单独问题

私有暂停辅助脚本V1只读取恢复输入，InteractiveSession在当前run返回后才更新qualityRun路径。因此新增ACK后，旧清单前沿与实际操作不一致，安全守卫不断延后暂停。这是宿主跟踪错误，不是CAD冻结；未知写入不被释放。V2只对后续进程生效，按同task/connection/Native身份选择当前生成的清单，半写文件或活跃批次继续延后；两组共10项确定性控制测试通过（0模型/0CAD）。

曾尝试在封存输入后仅建立到真实当前输出的符号引用，Windows以EPERM拒绝，已完整回滚，原输入SHA保持。原Native快照、账本、预算、来源图片未改写，不使用强停或伪造错误触发交接；当前进程继续到自然检查点。原始失败与收据保留，不能把该失败说成自动审批拒绝。

原始证据在私有whole-sheet-20261127/bug176-*、attempt-43/bug176-owner-routing-preflight-v2.json、cooperative-manifest-follow-review.json、host-checkpoint-frontier-fixture.mjs。当前原128M、原起点及11月30日23:00:48截止不变；所有图纸、旧屏障与其它CAD窗口保留。
13:24私有宿主交接补记：符号引用EPERM已回滚；首次转发尝试因phase已进入drawing被严格前置条件拒绝，0文件修改。13:19在vision、0unknown、无active/pending Native批次、相同task/connection/document/source和未重置预算条件下，先将原恢复输入逐字节封存（SHA ade6f4…b054），再把程序真实当前quality输出逐字节复制到私有工作清单路径，收据记录两端SHA；没有修改当前生成清单、任何Native结果/快照/账本或预算字段，0模型/0CAD调用。不是伪造工具失败或绕过写屏障。13:24同一真实OPERATOR_CHECKPOINT_REQUESTED在当前验证单元结束后被程序消费，开始正常保存待验稿；累计66963795 tokens/2232模型步/第27轮，32 committed/0unknown，全部旧输入/证据和新用量保留。保存/P1及独立严格Native结果另追加，尚未宣称整图通过。证据：attempt-43/resume-quality.original-before-working-state-forward.json、cooperative-working-state-forward.json、controls/processed-source-geodesic-safe-cold-update.json；未来新进程使用已通过10项控制fixture的V2直接跟踪当前输出，不需要这次兼容转发。
BUG176恢复入口补齐：检查实际停存清单发现只保留观察区域的source_path_repair_requested；现在恢复时把同一份绑定源图的保留报告作为SOURCE ROI线索，按真实owner重新排队，记录report SHA+owner去重。当前活跃批次、已准文字/路径前缀不被重排；无本区目标的旧观察标记移交邻区，原fail报告和未验收条件保留。相同报告跨Scheduler重入不重复排队，不重放Native操作、不重置轮次/预算。新增retained-input集成与幂等断言，10项归属定向/34项DSH与路由定向、typecheck、pnpm test813/813（0skip）、pnpm smoke通过。Python未改，不将旧83项冒称新执行。此前812项及初版失败记录保留。完整版本需冷续验，当前4120项待验稿的严格Native核对仍进行中，未宣称整图通过。

## 13:43 后的真实冷续验

attempt43保存待验稿的额外双文档严格Native核对完成，耗时392500ms：4120实体、全部Source ID唯一对应，原4091实体严格字段保持，29个当前新增目标与已确认修订一致；一个已确认删除的中间实体另保留账本。Saved=true，保存DWG与只读重开副本严格相同，0unknown。此为保存完整性证据，不是整图视觉通过。

正常结束该轮专用writer73460与已保存CAD62904，0额外Save；224保护文件哈希未变，保留其它三个CAD窗口。经既有授权的一次性grant44恢复4120实体，实际加载7f40fda，原66963795 tokens、2232模型步、27轮和原起点继续累计；128M及11月30日23:00:48截止不变。对应提交两组CI46360601443/46360594668成功。

13:49实际运行证明恢复路由已执行：同一source_tile_9保留失败报告排到9/10/8/2四个真实owner（分别16/6/7/4个目标），记录4条repair_owner_routes，retained_source_hint=true、quality_accepted=false。Main进入第28轮，首区33组，没有重放既有4120实体。13:53首个标注候选的两次独立源读取字面值相同，但对所选路径是否仅为字形意见不一致；工具以SOURCE_LABEL_SOURCE_PROOF_REQUIRED拒绝，dispatched=false，0新Native/0unknown。该分歧仍待处理，不能升级为标注或整图通过。

私有原始证据：attempt-43/saved-checkpoint-proof-before44/report.json、attempt44-continuation-authorization.json、preservation-before44.json、attempt-44/restore-ready.json、regression-events.jsonl及quality.json。恢复宿主V2直接跟踪本轮当前清单，未再次转发旧输入。完整35窗口、全局和最终DWG质量验收尚未通过。
