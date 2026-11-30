# BUG183：源索引增量后的未完成修正交接

关联 [Issue #20](https://github.com/codesknight/Cader/issues/20)，Milestone 3。来源：用户要求继续原始大图整图验收、渐进绘图后保留待办与断点。实际 attempt49 新增一条漏画路径后，旧4个owner修正队列从活动状态清空；后续完整窗口再次失败才重新排队。单一区域24个组又会一直先于相邻owner执行。该现象造成重复检查和延迟，不是API余额不足，也不是Native未知写入。

## 根因与复用

source-local-gap 已把 window、pending报告及groups存入 source_path_review_history，但随后删除当前标记；Scheduler只读活动标记，不续排这些历史待办。保留失败报告必须区分它作为源ROI线索和作为当前CAD验收，两者不能一并丢掉。

复用现有历史、SourceWorklist、reportedGapScopes的源图/捕获/恢复/PNG哈希校验及实际owner路由。增量发现时同时保存原定位IDs、失败代码和请求标记；新ID仍优先交Main绘制，不从历史自动重放CAD操作。全部pending新增ID已committed/verified、没有活动批次/文字或路径前缀、没有unknown/frozen时，最新未交接历史可重新安排一次。当前正在修正的owner优先，旧待办留在历史；其它owner可恢复，不覆盖新报告。

恢复仅写 pending source hint、原groups/游标/定位IDs，显式不恢复window_review、final_sha或任何Native/视觉通过。跨owner报告按原观察窗口校验，不误用修正owner的裁片。缺失或改动的PNG只会让该旧线索不可用并记录原因；需新证据，不将它批准。每条记录有已交接标记，后续调用幂等；旧失败正文保持fail。

同时将每个已处理报告组作为调度单元，持久保存最后服务的owner；下一组给其它owner机会，避免24组的单区挤占旁区1组。已有Native前缀（包括create批次、路径和跨owner文字事务）始终先完成，缺失前缀owner会停止；普通待绘ID优先级仍保留。没有并行CAD写入、没有更改原操作/预算/累计修正轮数或增加上限。

## 实际验证边界

定向组件及DSH集成已验证历史恢复后Main真实进入原受控Patch接口、仅执行当前新请求、旧失败不改写；fixtures的模型、源读取和Native结果是确定性测试，不是真实CAD。额外实际运行数据只读预检在active Native前缀期间返回0恢复，遵循保护条件，没有清空活动标记或改当前清单来制造通过。新机制仍需CI和受控冷续验加载，再用原始大图检查。原图、4120基线及后续新增图元、全部旧日志/屏障保留。Python/MCP产品未改；完整35窗口/全局/DWG仍待验。


BUG183验证补记 / #20：最终typecheck通过；100定向通过；显式 node --test --test-concurrency=2 --test-reporter=tap dist/tests/unit/*.test.js 890/890、0失败/跳过通过，pnpm smoke通过（bug183-full-test-concurrency2-tap.txt、bug183-smoke-concurrency2.txt）。默认pnpm test首次889/890因无历史fixture省略operations而报错，已改无待办时不读facts、缺执行事实不恢复；随后两次各889/890，分别为单个worker整体退出无堆栈、CLI启动子进程exit1无stderr，两项单独复验通过，原因尚未查明，不断言内存或余额。CLI启动断言补充args/signal/error/stdout诊断，默认4并发交CI另验；不冒称本机默认命令全绿。已封存attempt48真实数据只读预检恢复source_tile_9历史22，Native/预算记录不变、0模型/0CAD（bug183-sealed48-worklist-preflight.json）；新调度尚未实机加载，整图未通过。
