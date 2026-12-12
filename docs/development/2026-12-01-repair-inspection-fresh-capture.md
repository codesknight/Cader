# 受控修复视觉入口补拍（BUG203，#20）

## 实机证据与根因

原始大图67中，真实Main自主取得几何组并调用`cader_review_cad_view`。但随后只有Native查询和`VISUAL_REVIEW_FAILED`交接，没有新的CAD视觉报告。源码确认`inspectRepair`只遍历当前batch/window缓存；缓存与当前Native不匹配时抛`SOURCE_REPAIR_INSPECTION_EVIDENCE_UNAVAILABLE`，从未补拍。一次成功标注修改会使其它旧全图快照失效，冷恢复也改变文档身份，因此该入口不能满足“查不到有效缓存则获取当前证据”。

这不是模型没有选择视觉工具，也不是此处又显示绿色通过：实际工具业务结果为pending。旧包装只保留通用失败码，进一步隐藏了原因。应修执行分支与错误交接，不能只追加Prompt。

## 修改与职责

Main沿用同一个受控入口。程序先查源图哈希、当前文档/Native快照、裁片覆盖范围、局部像素密度和已保存图像字节；有效源图/CAD证据复用。单纯CAD图元可见性报告不替代源图语义比较。

无合格缓存时，复用既有`sourceWindowReviewScope`、实际CAD捕获与VisionAgent，对当前允许的局部源图和CAD图做新检查。源坐标/父感知范围、Native前后快照、连接写前沿、截图恢复/清理回执及图像字节必须一致；保存完整观察历史。有效fail可供Main继续规划，invalid、Native变化或技术错误交回Scheduler，保持未验，避免跨组继续消费。

检查使用独立`indexed_repair_observation`条件，记录`quality_accepted=false`；不写入全窗口验收状态、不改原35窗口定义、不授权CAD写入。后续候选仍须原有源、Native、权限、回执和自动局部/全局/DWG门。失败包装仅回传安全的错误码，业务状态保持pending，非错误码的私有诊断不回显。

## 验证与真实状态

`pnpm typecheck`、`pnpm test`1139/1139、`pnpm smoke`通过。包括有效缓存不重复截图、缓存过时/裁片不符/render-only补拍、Native或像素变化/invalid/QUOTA拒绝，以及真实DSH确定性模型fixture：陈旧缓存→新有效失败报告→Main同轮自主提交受控修正，全部原有源/回执/视觉门保留。安全原因交接与私有诊断不回显也通过。fixture不是实际CAD或原图质量通过；Python/MCP代码未改。

实机67已完成第一处新标注替换（1个TEXT/8条旧描边），独立Native和自动affected-batch视觉pass，0unknown。第二处替换在安全暂停请求前已进入串行执行，暂停按已确认边界等待，不中断Native。保留当前实际用量、源文件与全部旧证据；修复版的真实补拍及原始35窗口/全局/DWG仍待冷加载后完整续验。
