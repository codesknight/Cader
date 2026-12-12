# 截图超时后的原请求恢复证据（BUG210，#20）

2026-12-01。来源：原始大图attempt73，实际模型自主将已确认标注从五条路径迁移为一个Native TEXT，六个写操作ACK/readback及自动批次视觉通过；当前4057实体。局部首轮可读性误判保留，自动复核实际通过；该结果不是35窗口/全局/保存DWG通过。

## 已证实的阻塞

随后一次export_current_view客户端超时，Cader记录unknown并冻结。原仍存活MCP的get_execution_status返回同请求succeeded/completed、全部恢复/清理动作ACK、完整空实体变更集。旧服务只在失败时将capture证明放进native_detail，成功状态查询缺完整恢复证明；Cader又仅观察原状态，不处理迟到截图回执。不能把动作ACK或磁盘PNG冒充完整capture证明，也不能增加超时后自动重拍。

独立只读观察：4057实体与源工作清单完全对应，4056未修改实体严格字段与保存基线一致，新文字字面值/角度正确，布局与最近成功capture.after一致；当前Saved=false。原DWG哈希不变。原unknown、屏障、当前连接及全部历史窗口保留。累计127539903 tokens、3594步、46轮，128M及原12月1日23:00:48截止不变。

## 联合修改

MCP复用原journal，在成功capture的终态回执保留深拷贝native_detail，get_execution_status即可读取原完整恢复证明；没有新工具、自动写重试或新持久性承诺，仍受原backend lifetime/TTL限制。失败、不完整证明不改成成功。

Cader仅对明确TimeoutError的受控截图查询一次原请求状态。必须通过原请求/实例/文档/操作身份校验、成功终态、空完整实体变更集及完整capture恢复/清理/路径/文档/请求证明，才记为committed_observation_failed并交回Scheduler；旧图片不进入视觉。原超时unknown事件单独保留。尚在处理或证明不足继续冻结。同一原连接的/mcp recover可随后重查完整终态及Native绑定/读回，原unknown对象先完整归档再变更当前分类，不接受重连/旧锁/其它未知写入。

## 实际验证与限制

pnpm typecheck、pnpm test1191项和pnpm smoke；最终重测结果见testing.md。真实stdio/DSH离线fixture覆盖迟到成功、处理中后恢复、缺证明、错误请求/路径、未恢复、错误实体变更及普通断连，均最多一次截图，不复用旧图。MCP396通过/34跳过；新增成功回执深拷贝及只读查询不重放测试。fixture不是修复版真实AutoCAD验收。

旧attempt73的原成功回执缺新增完整native_detail，不能事后拼造，也不能热更新原writer；当前屏障未解除、当前未保存窗口未关闭。后续恢复需要明确审核当前只读证据、保留原unknown，合法保存检查点并建立一次性恢复授权。修复版真实模型、35窗口、全局及独立重开DWG仍未通过。
