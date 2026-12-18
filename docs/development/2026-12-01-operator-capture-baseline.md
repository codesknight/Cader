# 人工审核截图终态后的新保存基线（BUG211，#20）

2026-12-01。73实际旧capture终态已成功，但旧回执没有新完整capture证明，原Cader仍冻结，当前Saved=false。BUG210不会回填旧证明；已有prepareCheckpointResume又严格拒绝任何旧冻结历史，因此仅保存文件还不足以合法进入新恢复。不得篡改旧manifest为frozen=false。

给既有Host-only恢复入口增加可选operator_capture_review，不注册为Agent工具或CLI越权命令。信任锚是独立明确用户审核，不声称从JSONL自动证明安全。仅允许原历史唯一一个未知操作为截图、派发已记录、冻结ID/原请求/实例/文档完全一致、原服务匹配成功终态、完整空实体变更集及恢复/清理ACK，并绑定原manifest SHA、新保存DWG SHA、严格快照SHA及用户审核回执SHA。人工Native/布局审核与保存前后严格相等均须明确确认。任何其它unknown、图元未知、ACK后失败、错身份/哈希/缺清理拒绝。

新MCP grant、独占文件、原进程退出、完整Handle映射、实际Native与源工作清单匹配、无未完成事务等原门保持。返回新任务的独立recovery_origin.operator_capture_baseline，注明原unknown/屏障保留及非机器证明；旧manifest字节不动、旧图像和旧视觉不接受、全部区域重验、预算由Host继续保留。没有把旧未知写入重放到原图。

32项恢复边界测试通过；新增19个分支覆盖明确审核/缺审核、错manifest/源/快照/回执哈希、未审核Native或保存、错请求/文档、非终态、缺清理、实体变更、额外未知、图元未知和新Native不匹配。fixture不是真实AutoCAD恢复。完整typecheck、1210/1210测试和smoke通过，结果见testing.md。真实恢复必须等待用户对待审方案明确决定；尚未创建授权、保存或关闭当前窗口。
