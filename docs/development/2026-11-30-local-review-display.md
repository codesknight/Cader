# Bounded source display for local rechecks

Issue20 / Milestone3; original large-sheet acceptance, 2026-11-30.

Actual attempt35 recorded17 source image.request events below200px, including78×45, while paired Native exports exceed2K. Private compact evidence: bug158-original-small-inputs35.json. Input asymmetry is confirmed; attribution of particular visual failures is still a hypothesis. No source/CAD quality pass is inferred.

sourceDefectScope now targets a768px long edge with an integer scale capped at8, using existing nearest-neighbor prepareImageView. Original crop edges, WCS and normalized source_bounds stay fixed. Returned view and hashed binding share the scaled specification. Existing original/view/attachment hashes and inverse transforms remain authoritative. Large crops stay1x; there are no additional model calls, invented pixels or exemptions.

Tests check exact crops/WCS,8x cap, binding/view equality, deterministic actual DSH attachments838×224 and inverse mapping[0.5,0,200,0,0.5,100], and unchanged conjunction of local/full reports. Initial assertions against image.request failed because deterministic llm interception bypasses provider image reads; retained output records this test error. Corrected attachment assertions pass21/21 with typecheck. Full test/smoke results recorded separately. These are component fixtures, not real visual correctness.

Attempt36 runs6c307c7 without this fix. Do not hot-load it or reuse an old report under the changed scope. Real revised inputs and fidelity require a fresh controlled owner and independent source/Native/visual checks.

## Numeric candidate illustration (BUG159)

Actual attempt36 Main selected source-pixel fitted candidates, but independent SourceModel rejected the first two without Native dispatch. A later separately checked proposal passed and completed the existing create/delete Patch,0unknown. These counterexamples show the gate is active; they do not establish that the earlier rejections were erroneous.

Code audit confirmed a presentation gap: SourceModel received the original crop plus potentially hundreds of numeric vertices but no direct illustration of the one proposed path. Controlled refinement now optionally supplies a content-addressed numeric preview, with original crop edges, source hash, complete proposal and preview byte hash. It is explicitly labeled NOT original pixels, NOT CAD and NOT acceptance. Other source strokes are intentionally absent from this single-path diagnostic, and closed denotes path traversal rather than a complete component. Original pixels remain separately supplied, independent rejection still prevents dispatch, and actual Native/visual/whole-sheet checks remain mandatory. No inferred topology or symbol templates are used.

The preview uses existing sharp to render only finite numeric geometry, at most256points,1024px long edge, legal width/crop; duplicate content must match existing bytes. Main never receives drawing authority from this helper. Enabled only in source-path refinement; ordinary source/text observation is unchanged. Component tests explicitly retain both clear and reject outcomes, verify preview bytes/binding and original immutability. Actual attempt36 still uses6c307c7; this new diagnostic has not yet been exercised by its real owner.

## Actual controlled continuation

Both CI workflows passed for f2e8064 (46305549755/46305544898) and3d2de3a (46306004855/46305999801). Original attempt36 independently saved/reopened4087 entities:185422ms strict two-document check,4086 untouched baseline entities exactly equal excluding per-process IDs,1 acknowledged replacement with exact target coordinates,0unknown. The source model rejected earlier candidates; no replay or inferred no-execution release occurred. Full-sheet quality remained unaccepted at reported36840149 tokens and cumulative round6.

A root operator review under the existing explicit128M/deadline sealed36 and normally ended only its saved private owner. A one-use grant created37 with fresh production strict Native mapping4087/4087. For this bounded development regression the configurable correction cap is12, preserving6 consumed passes; default3 and original paid/time limits stay unchanged. This is recorded as an operator choice, not a new user answer. Original files,224 protected evidence hashes and unrelated/unsaved CAD instances remain unchanged.

Actual model37 independently selected the2 previously unexecuted source items and production MCP acknowledged both creates:4089 current source entities,0unknown. Full windows, numeric preview effectiveness, final visual quality and final DWG acceptance remain pending; component tests and successful geometry receipt are not promoted to whole-sheet acceptance. Raw proof: attempt-36/saved-checkpoint-proof-before37, real-continuation37-first-creates.json, continuation-plan37.json, live37-operator-state.json and attempt-37. Previous failing reports remain sealed.


## Persistent source refusals (BUG160)

Private bug160-actual-repeated-source-proposals.json proves attempt36 read one identical full target twice on the same owner, both reject. An old deterministic fixture even allowed unchanged geometry to become clear on the second read. This is a confirmed scheduling/quality gap, not proof that either actual rejection was wrong.

SourceState now retains bounded refusal entries containing source hash, full target hash, actual evidence digest, original crop and feedback. Lookup binds the stable source and target ID to the actual rounded CAD operation plus the numeric-preview observation contract. Equivalent numerical jitter cannot request another sample. Refused inputs stop before fresh Native observation or paid review. Changed geometry gets full new independent checks; known admitted prefixes continue only the outstanding deletion. Entries survive verified forks through existing state migration; The initial0f97db4 implementation stopped at32 entries; the follow-up below removes that separate bound while retaining all refusals. No cache entry grants acceptance. Existing earlier raw reports stay immutable.

The retry fixture now changes actual geometry after receiving feedback. New actual DSH deterministic tests prove exact duplicates and1e-12 width jitter perform only one source read and0writes; a separate checkpoint fixture preserves the refusal with visual acceptance cleared. Initial retry fixture failed because a text replacement did not change its second proposal; corrected geometry fixture passes. Current real37 is still loaded3d2de3a, without this cache; new real effectiveness remains pending.

Readonly guide-tracing prototypes were not integrated: five supported local proposals did not improve the synthetic raster comparison, and a weak-ink component trial is still unproven. These diagnostics call0paid models/CAD and do not count as acceptance or production fixes. The original numeric comparison initially omitted crossing paths; corrected comparison and both results remain private.

## Geometric closeups and numeric context (BUG161/162)

A source reading that became uncertain entered the same tight candidate branch as text: geometry was omitted and the candidate was called a literal-only source label. Path closeups now retain bounds/points and path type; only actual text uses literal-only submissions. Path pending reasons no longer invent a literal disagreement. Target-only confirmations remain independent and cannot promote the whole drawing.

Actual37 also produced reports saying candidate circles were supported but rejecting the partial path for not containing other independently drawn lines. Missing context is confirmed; whether any particular rejection is false remains unproven. Controlled refinement now first verifies the full Native/source checkpoint, then clips other known path geometry in the same original crop as gray numeric background and draws the proposed target red. It is explicitly a numeric proposal illustration, never source or CAD execution evidence. Original pixels remain independently supplied. Context is bounded to256 paths/16384 points; exceeding the bound retains target-only diagnostics with an explicit event. Inactive paths, source text and the old target are not fabricated as context. Crossing paths retain original coordinates and are clipped only for display.

The complete target/context/source/crop/snapshot specification is content-addressed in a private JSON beside the PNG; compact hashes/IDs go into the report and prompt. Long target coordinates appear once in the model instruction. Refusal lookup uses observation contract numeric-source-path-review/3 for the changed geometric input, preserving older entries. Existing task budgets bound refusals; the extra32-entry stopping rule is removed without eviction or write-authority changes.

Tests exercise uncertain-path geometry, both literal and path branches, context crossing pixels/specification hashes, Native epoch changes without pixel changes, invalid context and retained source rejects. Actual DSH fixture routing asserts context excludes the proposed target and matches the observed Native hash. An initial malformed-tuple test input failed TypeScript; the explicit tuple fixture is corrected. Current37 remains3d2de3a with the old assembly; no new real quality pass is claimed.

## Controlled regression allowance

The explicit correction setting now accepts1..24 while keeping default3 and consistent schema/runtime/task-approval validation. The next reviewed development continuation can use the improved assembly beyond the currently consumed passes; all cumulative rounds, reported tokens and original clock remain. Current37 is still capped at12. Existing128M and the original deadline bound the work; no additional paid/time permission or quality pass is implied. Tests cover3/6/12/24, reject25 and retain12 consumed passes even when preflight fails. Initial extended fixture omitted its configured getter and correctly failed validation; fixed fixture plus all683 tests/typecheck/smoke pass. Source defects and new real effectiveness remain pending.

## Two-point worker classification (BUG163)

Actual37 paused at round11/reported41222248 with9 committed mutations,0unknown and no saved artifact. A scoped readonly fit request chose a legitimate two-vertex path; the worker raised SOURCE_CURVE_PATH_INVALID and was classified as a worker failure. The CLI also displayed an invocation-step failure, while quality.json retained SOURCE_RESIDUAL_HELPER_FAILED; that error-precedence mismatch remains separately pending.

The process-per-call readonly worker now validates two-point inputs as valid but unavailable (INSUFFICIENT_CURVE_VERTICES), preserving source-hash checks and strict invalid-input rejection. Both ordinary and coincident endpoints are tested. Exact original input SHA8704af6d9251b87e926e894148ede7ef8bfd2d7c74bd74f9a6e748498074f8c3 now returns no proposal/false acceptance without CAD/model calls. Ruff checks,70Python tests,683Node tests/typecheck and both DSH/offline-protocol smoke pass.

The current owner remains held on its original connection. Its old worker process exited, every mutation is terminal known and no budget operation is pending. A compatible worker-only update is recorded at this safe Scheduler pause; the next process-per-call worker can load it without replacing the running Node modules, resetting counters or creating a new Native owner. The Node owner is still3d2de3a; new Harness context/refusal changes need a later reviewed cold continuation. No saved-checkpoint or final quality pass is claimed yet.

## Terminal failure precedence (BUG164)

The actual held37 manifest had SOURCE_RESIDUAL_HELPER_FAILED, but its CLI reply selected an earlier child invocation-step failure. Task reporting now supplies the terminal quality cause to existing agentFailure selection. Only concrete source-worker terminal causes supersede an earlier invocation-step/generic failure; real provider QUOTA and unrelated model failures remain intact. Successful complete independent acceptance still supersedes intermediate failures as before. This is diagnostic selection, not a quality-state or write-authority change. Typecheck,689Node tests and DSH smoke pass; current Node owner remains3d2de3a, so new reporting is pending cold loading.

Worker-only correction f4fd900 passed both CI workflows. Original owner resumed with consumed11 rounds/reported41222248 intact, and later completed another create/delete ACK under round12. No original2point ID was chosen again in that new pass, so direct worker exact-input testing and resumed real execution are recorded separately. Raw pause0, its old manifest and failure artifacts remain unchanged. Saving and full-sheet acceptance are pending. The private monitor now reads the latest execution manifest rather than the first directory when the same owner starts a new pass.


## BUG165/166：失败批次交回局部修正（Issue #20 / Milestone 3）

实际 attempt37 已保存 4,091 实体，14 项操作全部 committed，0 unknown；累计报告 41,478,997 tokens、已用 12 轮。独立只读双文档检查耗时 209,062ms，源 DWG 哈希稳定、Saved=true、源账本 ID 精确覆盖；4,083 个未替换基线实体严格字段不变，8 个当前新增/替换实体独立符合已记录数值候选。以上只证明保存和 Native 对照，整图质量仍未通过。

已证实 BUG166：新增残差批次的 Native 检查通过，但真实视觉报告为有效 fail，给出了局部 source_bounds；原 afterBatch 直接抛出 SOURCE_GAP_BATCH_VISUAL_PENDING，没有交回已有路径修正分支。粗块、接点外观不符来自实际视觉报告；具体是否由宽度或折线尖角渲染造成仍为待证假设。

复用现有 Scheduler/SourcePath/Patch：仅当源图、索引、目标文档、批次 Native 前后、截图恢复/清理及局部定位证据均有效，失败批次进入 correcting。使用明确标为 quality_accepted=false 的独立修正输入契约，绝不把批次报告伪装为完整窗口通过。失败批次 ID 优先装配，已有原图坐标与数值提案入口负责修正；独立源批准、整批额度预检、权限、串行新建后删除、读回及重新视觉保持。修正待办存在时禁止普通 create 和继续发现残差；陈旧、未定位、uncertain 或截图异常继续安全暂停。全窗口/全局/最终 DWG 验收保持必需；历史失败批次保留或归档，不能改写为 pass。

BUG165：已保存待验稿的输出不再无根据地宣称“模型中断”；SOURCE_GAP_BATCH_VISUAL_PENDING 有准确诊断建议。新代码需从上述已核对保存基线冷加载，原 Node owner 未热更新。下一受控开发回归显式允许最多 24 轮且保留已用 12 轮；默认仍为 3，128M 上限、原累计计数及原截止不变。

新增测试区分真实失败和 fixture：合法局部失败交接、不可用/陈旧证据拒绝、准确 Native 子集检查复用、失败 ID 排序，以及交接后不能普通绘制。确定性测试不能冒充真实模型整图通过。原始报告、DWG、账本和保护证据仅留私有 .cader/runs/whole-sheet-20261127/attempt-37。


## BUG167：恢复后待验队列与跳过批次规则冲突

1465b5c两组CI通过。真实attempt38生产fork恢复4091成功、0unknown、预算/轮次保留；尚未付费调用模型，也无图元修改。随后source_tile_9在两次空afterBatch后报SOURCE_VISUAL_REOBSERVATION_LIMIT。证实：恢复实体的canAwaitWindow排除了仍有明确pending_review_ids的残差，而当前区域另有修订路径不能跳过；afterBatch仍只按全局残差ID选取，从候选集中选到0项，耗尽只读观察次数。

修复不增额度：明确待检ID不能因恢复而跳过；pending队列按当前owner区域与eligible项选择，别区队列不能挡住本区可检查项；本批通过或交接只清除本批ID，保留其它区域待办。观察次数键只绑定本区实际待验集合。仍最多两次同一frontier观察，未知写入不恢复、旧视觉不沿用。新增fixture重现fork+先前路径修订+待验gap组合，以及跨owner队列不丢失；新鲜fail进入既有修正分支，0 Native新增。首个fixture漏装恢复时存在的native_checks，修正fixture后定向70/70通过，未修改真实旧报告。attempt38旧进程不能热载入，需完成保存和严格核对后受控冷恢复。


## BUG168：原子预算交接遗失候选值

真实39已证明BUG166/167交接：生产fork4091后新鲜视觉fail进入round13，真实Main独立查看原图并自主选择两次路径替换；两次源复核和4个串行Native创建/删除回执完整，0unknown。第一处批次视觉通过，另一处仍有实际邻接外观问题，完整窗口报告还证实部分路径化文字缺笔/粘连，不能宣布整图通过。原始链保存在attempt-39/bug166-167-real-handoff.json，包含观察时的事件前缀哈希，不冒充最终封存。

round14遇到BUG168：sourceBatch.compile已保存经独立源批准的pending目标，但整批额度预检正确拒绝（0叶写入）。队列保存原candidate_ref；该引用绑定编译前状态，pending目标建立后curveState改变，续跑重新resolve时报SOURCE_CURVE_CANDIDATE_STALE_OR_UNKNOWN，最终CONTINUATION_OPERATION_FAILED。实际42190782累计reported tokens、1495 model steps，已保存/P1，6 committed含fork/save和4修改，0unknown。

修复复用原队列/Patch：候选引用在编译前成功解析一次后，原子Patch交接保存精确resolved path参数，剔除临时引用；后续仍重新compile并经过同一源/Native/已确认前缀检查，不直接保存裸Native写入、不开重放权限。新增实际DSH+确定性源/Native测试重现编译使引用失效、原子额度拒绝0写入、新轮精确值续跑只写一次，并保留旧token计数。定向20/20通过，完整复验进行中。

当前39保持旧Node1d236a4；在已暂停、0unknown、所有操作terminal committed、保存哈希/P1稳定且pending目标created_entity_id为空/operations为空时，根操作员记录same-owner-review-resume0.json，普通/quality resume启动新Runtime继续同一已准提案，原连接/图纸/授权/14已用轮与所有预算均不改。未热替换Node，也未声称旧进程已加载BUG168。

### 图像对照与外部方法研究边界

独立只读裁片对照确认部分标注被离散路径化，出现缺笔与粘连；这不是可直接豁免的视觉误报。现有路径修订和原生TEXT布局修订可复用，但尚无将多个已提交字形路径原子迁移为原生TEXT、同时保留源ID/恢复账本/验收关联的成组入口。不能偷偷删除旧ID、伪造一对一映射或把多条线替换成一个文字后仍宣称旧Native检查通过。

Autodesk的[Vectorizing Raster Text](https://help.autodesk.com/cloudhelp/2022/ENU/AutoCAD-RasterDesign/files/GUID-4936CADD-DA2D-4C39-AA88-D1B0C891D871.htm)明确采用文字识别并转换为TEXT/MTEXT；[Converting Raster Entities to Vector](https://help.autodesk.com/cloudhelp/2023/ENU/AutoCAD-RasterDesign/files/GUID-907A2991-A772-4134-A6C4-AFF74F6A138D.htm)将几何向量化与文字识别分开。由此推断，逐碎笔画修补不能代替有独立OCR、边界与来源关系的文字表示；成组表示迁移仍是需要设计/测试的新能力，本次未实现、未授权外部软件安装、也未借此放宽现有验收。

BUG167对账跟进：审查SourcePath完成分支又发现pending_review_ids直接赋单元素，可能丢其它待办；改为去重合并，当前批次观察仍只清本批。新增真实SourceWorklist+回执fixture覆盖幂等reconcile和其它源ID保留，定向35/35；不冒称旧owner已热载入。
