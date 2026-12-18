# 2026-12-02 / #20 — 窗口调度与实际运行时上界

## 来源与已证实问题

原始大图88完成64轮最后一个组后，0新增绘图操作、0unknown，保存3910实体待验稿并核对重开。用户随后明确批准仅将修正轮数上限从64提高到128，256M累计token、6000步、其它限额、原起点及12月2日23:00:48.777截止均保持；实际用量165216389 tokens、4616步没有重置。

BUG228：源码中的文字/几何表示迁移会正确退休全部旧验收报告，但“未检查窗口优先”排序只看会被清空的`window_review`。因此迁移后先前已检查的失败窗口重新成为“未见”，容易反复占据扫描开头。已通过确定性Harness复现；不据此声称它解释全部历史用量。

BUG229：先前128支持修改覆盖配置和执行授权，遗漏真实`createLiveRuntime`的硬编码64校验。88同owner续跑在实际模型/CAD调用前即初始化失败；旧测试还把65视为非法值。此前“代码完整支持128”判断不完整，旧成功测试与此次真实失败都保留。

BUG230：质量模式初始化失败时`quality`为空，终端却显示“验收计划未建立”“0/3”和不存在的新`quality.json`，掩盖原任务64轮及实际失败位置。ROOT私有监测又只读取最新已有quality，晚发现18:27已发生的初始化失败；误判为CAD读回等待。已补读最新verification与实际暂停记录，明确标为`paused-after-run-failure`。窗口只读检查未发现可操作CAD窗口，没有启动另一个CAD或操作其它应用；不能据此推断不存在隐藏模态提示。

## 复用与实施

- 在现有ProgressiveRegion记录`source_window_visit`，包含源图、原窗口、请求、连接/Native目标与文档绑定、实际报告哈希和时间。只用于调度排序，绝不作为Native、视觉或任务通过证据。表示迁移仍退休旧报告；同owner续跑保留检查次序，新恢复清除此提示。跨连接、目标、源图、窗口或请求不得继承。
- 真实运行时校验改用现有`MAX_CORRECTION_ROUNDS`，与配置和执行层一致。默认3、任务实际审批、累计预算、原时间及所有源/Native/视觉/文件门不变；代码支持128不自动批准任何任务。
- 仅白名单的`REPAIR_ROUND_LIMIT_INVALID`得到明确配置错误。未返回质量结果时终端指向实际`verification.json`并保留待验说明，不虚构0/3、计划状态或新的quality路径，不暴露任意异常/服务商响应。

本次没有新增协议、AgentLoop或MCP工具，没有修改Python/MCP产品。当前88仍加载ecc2d7f，修复不能宣称已热部署或实机通过；待安全保存证据核对后加载新版。

## 实际验证与限制

Node24 `pnpm typecheck`通过；`node --test dist/tests/unit/restored-window-routing.test.js dist/tests/unit/checkpoint-resume.test.js dist/tests/unit/progressive-runtime.test.js dist/tests/unit/task-failures.test.js`共103项通过。包括真实DSH离线构造65/128、拒绝0/129/非整数、累计token/起点不变、冷恢复清理提示、已退休失败不变通过、身份变化无效、失败终端与磁盘报告一致及任意异常不泄漏。

私有负对照只在副本恢复旧排序，两项迁移后公平调度测试均按预期失败；未修改生产编译文件、未调用模型或CAD。完整`pnpm test`、`pnpm smoke`、CI及新版本原始大图实测另记。原35窗/全局/最终DWG仍未通过，Issue20与草稿PR继续打开。

最终离线验证：复用现有terminalFacts避免排序过程中反复复制大执行账本后，重新运行typecheck、1459/1459全量（0skip）、smoke及旧排序负对照全部符合预期。smoke的realModelEvaluated/cadEvaluated/fullAppProfileEvaluated仍false；Python/MCP无产品变更未重测。CI与实际冷加载结果另记，不把离线通过作为整图通过。

19:03实际补记：提交0842485两组CI46864595244/46864584866均success。88当前/只读重开3910严格Native全字段一致，3910基线字段未变、Saved=true/0unknown，独立核对401719ms、0额外Open/SaveAs/Close/Activate。3605保护路径0变化、2原审核DWL例外；旧writer和已保存专用CAD正常退出、0额外保存，原失败及全部证据封存。

按既有已保存受控恢复授权加载89；实际128用户回执仍是绑定父任务88的原字节，ROOT审核不冒充新用户回答或新额度。新一次性请求真实恢复3910完整映射、独立新Native验证完成，实际Cader0842485/MCP ee93257六模块导入哈希匹配。新质量状态64/128，165216389 tokens、4616步及原起点/所有其它限额/截止保持，已进入原区域Native检查；此时尚无新付费模型结果，不宣称BUG228调度实机效果或全部验收成功。原35窗、全局、最终DWG仍待验，Issue20保持打开。
