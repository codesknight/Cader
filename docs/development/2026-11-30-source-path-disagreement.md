# BUG182：源几何检查与视觉拒绝冲突的证据升级

关联 [Issue #20](https://github.com/codesknight/Cader/issues/20)，Milestone 3。来源：用户要求继续原始大图完整验收；保留全部旧拒绝和执行证据。

## 实证与假设

attempt48 对同一源路径再次收到旧缓存拒绝，未重新派发写入。旧报告称部分候选边偏离原图；该候选的实际源墨迹检查为0未解释像素。额外只读比对原图与数值路径，观察到报告所称缺失边确实位于实际源墨迹。重建源裁片 SHA 与旧 image.attached / 三条 image.request SHA 完全一致（594×426客户端请求），无客户端错裁或传错图片的证据。该观察不能证明其它几何/语义拒绝也错误，也不能直接批准写入。

旧缓存按源/候选绑定永久拒绝相同几何，缺少在引入新测量证据后进行一次有限对账的途径。模型为何误读仍是模型感知假设，不能将其归为已证实的裁片装配BUG。

## 复用与实施

复用 source-path-preview、reviewIndexedSource、SourceWorklist、串行Patch、Native前后读和原预算。新增实际源像素副本上的半透明品红候选叠图，与未修改BASE及单独数值图同crop/scale；品红仅表示数值路径。保存源SHA、实际源crop SHA、完整目标SHA、PNG/规格SHA，读中篡改拒绝。原图文件不改；叠图不是实际CAD、未修改源图或批准。

源路径拒绝缓存升级为 numeric-source-path-review/4。旧3版拒绝保留；完全相同的旧提案若被Main再次自主选择，必须重新通过源墨迹及当前完整Native检查，再以新叠图取得两个不同调用的独立读取。不给读者旧拒绝或另一读者结论。两个都clear才支持源几何；任何reject/uncertain仍拒绝，缺少双读/叠图绑定或总体clear与子报告矛盾都交Scheduler。4版拒绝不重复抽样，CAD别处变化不使其失效。这个一次性升级由新证据格式触发，未增加模型/工具/任务预算或宣称语义/整图通过。

原生写入仍由Main自主发起，先新建后删除，所有权限、整批预算、ACK、unknown冻结、自动实际CAD视觉、完整源窗/全局/DWG验收保留。旧已确认前缀只完成原事务，不用新证据重新绘制。另把已有单路径3次修正上限前移到付费源复核之前；上限不变，避免不能派发的提案继续花模型额度。

## 验证状态

具体实际命令见 testing.md。组件覆盖原图/目标/crop/PNG/规格绑定、拒绝来源摘要变化、读中篡改；新测量两个独立读取中任一拒绝或不确定均不通过，同ID、缺少叠图拒绝。DSH集成覆盖保留旧3版拒绝、4版双读后才写、4版再次拒绝后同输入不抽样、伪造总体clear或缺少双读0写入、修正上限0付费读取。

额外实际失败组只读叠图预检为0模型/0CAD，不是实机修复通过。当前真实进程仍加载a51d5ea，保留4120实体、0unknown；新代码需经CI及受控检查点冷续验加载，整图尚未通过。Python未改。


BUG182最终复验 / #20：pnpm typecheck通过；86项源预览/SourceWorklist/DSH定向全部通过；Skills同步后的pnpm test 870/870、0失败/0跳过，pnpm smoke通过（真实DSH组件＋确定性provider/Native，非付费模型、真实CAD或完整app profile）。日志bug182-typecheck-final4.txt、bug182-targeted-final2.txt、bug182-full-test-final-skills.txt、bug182-smoke-final-skills.txt。旧869及首次缺少测试导出的失败保留；Python未改。实际原始失败组的只读叠图与客户端请求SHA核对均0模型/0CAD，不升级为真实源批准或整图通过；真实运行再次命中同一旧拒绝，新代码需受控冷加载。


BUG182队列升级补齐 / #20：实际停存队列已完成旧版复核游标，单有新工具/证据格式不会再次选择该未解决提案。Scheduler现在仅在本区存在同源、未获4版对账的3版拒绝且路径仍有修正额度时，生成新的测量证据身份，安排新复核；旧组完整记录发出审计事件，Native实体/ACK/预算/累计轮次保持，仍须现有总轮次额度。4版拒绝后保持升级身份，避免来回切回旧键重复抽样。pending Native前缀、unknown、耗尽路径及无3版拒绝的队列不升级。增加旧已完成组真正进入新DSH复核的用例及5项身份/纯函数/拒绝后稳定/前缀/额度测试，typecheck和92定向通过；完整回归另记。


BUG182调度最终复验 / #20：新测量队列升级已通过pnpm typecheck、92项定向、pnpm test 876/876（0失败/0跳过）、pnpm smoke。真实DSH组件＋确定性provider/Native，非付费/真实CAD或完整app profile。日志bug182-typecheck-worklist-final.txt、bug182-targeted-worklist-final.txt、bug182-full-test-worklist-final.txt、bug182-smoke-worklist-final.txt。旧870/869及失败记录保留；Python未改。实际旧进程已因同一未解Source拒绝自然停存，6 committed含fork/save、0unknown；当前额外严格Native核对进行中，新代码尚未实机加载，整图尚未通过。


19:00实机冷续验 / #20：attempt48经353828ms额外双文档严格Native核对，4120实体唯一对应；4118基线字段保持，2个替换与Source修订/ACK一致，保存DWG及只读重开一致、Saved=true、0unknown。正常结束writer74668和专用CAD78196，0额外Save；224保护文件及其它三个CAD窗口保持。BUG182含新测量队列调度的7abe2fa已推送，CI46402741831/46402732145成功，876全量、类型检查及DSH组件smoke通过。grant49仅消费一次，writer76380/CAD53024已真实恢复4120并加载修复版；78793757 tokens、2526步、31轮及原起点保留，128M/23:00:48截止不变。现在进入新的实际源证据对账及原始35窗口/全局/DWG验收，新双读批准和整图尚未通过。证据：私有attempt-48/saved-checkpoint-proof-before49、continuation-plan49.json、attempt-49/restore-ready.json、preservation-before49.json、bug182-ci-7abe2fa.json；未改相邻MCP产品。
