# 2026-12-02 / #20 — 未提交只读源报告的有限重试（BUG223）

实际85的新源文字观察在未提交任何工具报告时，以`MALFORMED_RESPONSE`失败。输出计数293，不是token额度用尽；底层DSH适配器将已结束但工具参数JSON无效的响应归为该错误。原文字观察虽配置schemaRepair，但它只处理已解析并提交、随后Schema校验失败的报告，未覆盖这一传输层缺失报告。Main正确交回Scheduler、安全保存，0unknown；用户不应为一次这种技术失败重新创建图纸。

在原连接/任务/文档、全部已确认操作及预算保持一致时，开发端使用既有安全恢复入口续跑，未重新fork或重放CAD请求。续跑后实际Main完成源读并开始新的TEXT迁移。此时新格式重试代码尚未加载，不能把这次人工触发的warm resume当作程序自动重试实测。

实现只限`observeSourceLabel`的独立源观察：当且仅当run为failed、没有任何reading、工具执行清单确为空、错误为MALFORMED_RESPONSE或OUTPUT_TRUNCATED时，检查取消信号和当前原图SHA，重新预留源观察预算，对同一输入最多再调用一次。没有已接受判断可锁定时，重新独立读同一像素；不携带前次残缺内容、producer字面值或其它读者答案。两个独立padding读者仍各须形成有效报告并经原一致性/隔离/Native/视觉门。

已有reject/uncertain或已提交报告不重采样；执行过工具、不明执行列表、QUOTA、取消、图变及预算失败均不走该入口。重试仍失败即原样交回Scheduler。不适用于Main、CAD、文件或Shell请求，不重试任何写入。已有字段Schema修复仍锁定语义字段，不以本功能替代它。

失败run保留failed/errorCode/usage，只有新的有效结构化报告返回后才加`recovered_by`及`source_readonly_format_retry`类型；成功只表示报告可用，reject/分歧仍不通过源门。Evidence追加可选format_retries，事件`source.label_format_retry`区分started/recovered_report_only/exhausted，全部quality_accepted=false、0Native。每个实际读都计入源review预约、模型步骤/用量及原任务总限，不增加token上限。

Node24 typecheck、定向133/133、全量1412/1412（0skip）、smoke通过。新增13项覆盖Malformed/length单次恢复、持续失败上限、reject/分歧不升级、已有工具/报告不重试、取消、源变、额度、现代纯源无数字预览/producer priming，以及真实DSH确定性模型的旧失败/三次usage保留、两份有效独立报告和无CAD工具。首次typecheck需显式收窄错误码类型；新DSH fixture最初错误地禁止既有只读view/skill工具、后又断言无停止值为null（实际undefined），修正fixture后通过，未放宽产品权限或语义门。旧失败日志保留于私有bug223-*。

Python/MCP产品代码未变，未重复其测试。新代码待CI及下一个已知安全检查点冷加载，当前真实85仍运行905e98a，已实际使用BUG222子查询和BUG221受控删除读回，但本BUG223自动重试尚无真实模型实测。原35窗、全局与最终DWG仍待验，Issue20保持打开。

08:33后续：b864b6e的两组CI成功（46774605493、46774598583），在85已知Saved/0unknown、严格双Native核对后，86已实际加载新代码；MCP ee93257实际导入路径/哈希与当前instance匹配。尚无真实format_retry事件，不能声称自动重试已实机触发。86的失败来自Main QUOTA，不属于本只读报告重试适用范围；官方账户诊断确认is_available=false，程序安全保存并保留原连接等待账户恢复，未尝试以格式重试绕过额度错误。原35窗/全局/最终DWG仍未通过。

13:08实际补记：87已真实触发started/exhausted分支，两个未提交报告的读取分别输出281、305 tokens，均MALFORMED_RESPONSE，0工具/0Native；有限重试没有自动恢复成功，按原规则交回Scheduler并保存。SDK本地实现表明这是完成的工具参数解析错误且结束原因不是length；现有事件没有底层具体JSON解析消息，不能认定是哪一个字符或Schema字段导致。后续只在未结束第64轮内人工触发一次同owner续跑，保留全部旧失败/成本/轮次，新的完整框取得有效源证据并产生局部Native与视觉成功；不是原格式错误被重写成通过。

官方调查：DeepSeek的[严格工具输出模式](https://api-docs.deepseek.com/guides/tool_calls/)要求Beta端点、全部函数启用strict及符合其支持子集的Schema，各对象字段需全必填、禁止额外属性；不能把当前全部工具未经兼容测试直接切换。普通[JSON输出模式](https://api-docs.deepseek.com/guides/json_mode/)也有空白响应等需处理的情况。未来可评估独立只读报告的约束输出与安全解析诊断；本轮未启用Beta、未改API配置，也不以调高token上限或重复采样宣称根治。
