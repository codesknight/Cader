# 2026-12-02 / #20 — 大图只读观察超时分层

真实87保存流程在全图`query_entities`读回时返回TimeoutError，原审计没有新增SaveAs或绘图派发，0未知写入。任务仍为待验；当前CAD Saved=false，严格的已保存检查点准入正确拒绝。独立只读比较随后用488453ms完成3910个实体的全部Native字段、源账本和既有只读重开副本核验：实体一致、3909旧实体未改、1个已回执文字替换对应源修订。该证据不等于Saved=true，不授权关闭未保存窗口，也不代表整图通过。原始窗口、文件、错误与原连接保留。

实施：MCP连接配置新增可选`observation_timeout_ms`，范围1000–1800000ms，未配置时仍使用`tool_timeout_ms`。只适用于明确列出的全图只读观察：旧`query_entities`工具及`execute_observed_operation`中的`query_entities`、`query_verification_entities`。绘图、SaveAs、截图、其它操作不继承；检查点操作继续使用独立`checkpoint_timeout_ms`。底层传输上界取三类配置最大值，每次调用仍有各自取消信号。没有延长总任务时限、tokens、轮次、权限，没有自动重连、重放或清除屏障。

这些只读观察的真实超时保留原协议错误，返回`CAD_OBSERVATION_TIMEOUT`，质量任务不再把它显示为UNKNOWN或暗示写入未知/保存完成。写入或截图超时仍按原未知结果及对账机制处理，不能从该只读分类解除屏障。

真实stdio延迟fixture验证：显式观察超时允许延迟全图/验证副本查询；普通绘图、保存、截图、未配置检查点和伪造operation名称仍按原短超时拒绝，连接仍可查询。配置边界、未配置兼容及错误提示分别验证。初步4项超时测试通过，最终typecheck/全量/smoke/CI另记。Python/MCP产品未改。

当前87仍为旧已加载版本，不能热改其客户端超时。已在原连接依据完整只读证明有界续跑一次，所有累计用量及64轮上限保留；相同Native边界不会反复提交同一技术续跑。若仍失败，须按实际保存状态准备受控保存/恢复，不能为部署此配置丢弃未保存图纸。全部35窗、全局与最终DWG验收仍未通过。

最终离线验证：Node24 typecheck、实际stdio超时4项、1444/1444完整套件（0skip）、smoke及diff检查通过。新typed错误保留原协议失败对象，describeFailure/failureFromError均准确归为待验。CI及真实冷加载另记；当前87仍旧超时策略。
