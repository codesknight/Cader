# 2026-12-16 / Issue20 / BUG296：源文字裁断拒绝的边界诊断

真实144在固定530f73c上跨修正上下文重复收到SOURCE_LABEL_REGION_NOT_ISOLATED。原框把邻近贯穿边框或下一行笔画带入，现有3像素halo、Otsu及8连通检查正确拒绝；实际原图裁片可辨认文字，本处不是需要用户再次确认的字面事实。原回执只给CUT_CONNECTED_INK_OR_EMPTY、像素数及可选完整框假设；贯穿搜索边缘的线条不会产生完整框假设，模型继续盲目扩框仍不能定位接触处。原失败、原图和全部实机记录保留。

隔离候选仅为已被原隔离门拒绝的跨框连通分量增加cut_ink_diagnostic（source-cut-ink-boundary/1）：原图坐标、原8连通及最多3像素halo、跨框分量/框内像素数、四边接触总数和每边最多16个像素样本及截断标志。没有新框、文字、分类、CAD坐标或批准；不改变隔离判定、二次独立源读取、完整Native所属组、权限、ACK或视觉门。空框和clear回执不新增此字段，旧clear回执逐字段保持。Node验证坐标确在原框对应像素边界、计数与采样上限/截断一致、契约和无批准标志，拒绝未知语义字段或把诊断附到clear回执。注册的修正Skill及中英文CLI说明同步提醒重看源图，区分裁断字形和纳入邻线/邻行，不能盲目扩大或当成删除授权。

新测试在旧实现实际失败：Python6fail/1pass；Node16fail/1pass（22272.4655ms），不是启动失败。候选pnpm typecheck退出0；聚焦Node101/101、0fail/skip（34698.8743ms），聚焦Python22/22（1.16s）。完整pnpm test2093/2093、0fail/skip（267863.8128ms）；pnpm smoke退出0（DSH组件fixture，realModelEvaluated/cadEvaluated/fullAppProfileEvaluated均false）。Python按项目命令ruff check、ruff format --check均通过，pytest -q cader-mcp/tests225/225（37.80s），离线MCP协议smoke三个检查ok=true，不连接真实CAD。没有MCP服务工具、依赖或相邻AutoCAD-MCP源码变更。

实际原图离线重放含两份真实Main失败框和一份独立operator像素检查框；三框仍uncertain，旧所有字段及原拒绝与候选逐字段相同，新增诊断均通过候选Node边界解析。独立operator框同样被拒绝，不伪称它是模型选择、可用替代框或验收。原图字节哈希前后相同，额外付费模型/CAD调用均0；原输入/新回执/逐字段比较在私有cut296-actual-source-replay-*.json和cut296-actual-replay-comparison.json。组件用例采用通用线条/孤立墨迹、对角连通、截断计数和错误契约，均不代表真实整图通过。

当前原始整图仍由530f73c在专用owner上继续，未热改代码、Skill或Python helper；此前两处真实文字修正及3526实体Saved/完整独立复开核对保持历史证据。616M/16000步/20000工具/256修正及北京时间12月16日12:00截止、原始起点与累计用量不变。候选CI、新版真实模型读取诊断、重新选框及CAD/视觉闭环仍待验证；激活需安全保存后按用户原第2步单独批准专用进程正常关闭及一次性受控冷启动。全部35窗口、细节、全局及最终保存DWG独立复开是交付条件，Issue20保持OPEN。
