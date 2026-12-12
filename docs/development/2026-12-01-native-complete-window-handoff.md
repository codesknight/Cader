# 完整 Native 证据下的整窗复核（BUG188 / #20）

来源：原始大图 attempt53 已确认实体全部存在，仍因历史 SOURCE_PATH_REFINEMENT_NO_PROGRESS 在整窗循环前返回；attempt54 在任何付费模型调用前安全暂停，保留 4,121 实体、0 unknown 和累计 90,608,870 tokens。此为已证实调度缺口；不推断视觉质量已合格。

复用现有 indexed-regions 调度。已验证恢复，或每个 Source ID 都有当前目标文档的成功 Native ACK，或原有合规等待整窗机制，才允许进入完整 Native 前后快照约束的只读整窗复核。只读取一次 owner facts 建立操作索引，避免逐实体克隆大型账本。历史无进展不成为通过证据；仅当前窗口全部独立配对评审通过且新鲜完整 Native 前后相同，才归档旧局部修复提示。旧计数、拒绝和报告保留。

活动批次、pending path/label、unknown、冻结和实体前缀不完整仍阻断。确定性文字布局错误仍须修复，不能交视觉忽略。技术证据失败或明确模型服务错误立即交回 Scheduler；只有没有文本输出而工具实际已确认，不再误当技术失败。外部路径 ID 的工具预检拒绝不等于视觉服务故障。

验证：pnpm test 942/942（0 skip）、pnpm typecheck、pnpm smoke 通过。新增恢复/当前 ACK 完整性、缺 ACK、uncertain 保留、通过后归档、同 epoch 不反复采样及 unknown/prefix/frozen 测试。原源路径 Harness 的全部旧断言保留。早期 920/940 暴露过宽放行，随后收紧 Native 资格并恢复文字布局硬门；941/942 暴露最小 owner fixture 未提供 operations，现仅无资格而非抛 TypeError。失败日志保留在私有 bug188-*，不改写失败为通过。

真实恢复待冷加载；35 窗口、全局及保存 DWG 独立验收尚未通过。未修改 AutoCAD-MCP，沿用已通过 CI 的 4854475 纸幅 opt-in 回执。保留所有原图、未知诊断窗口和屏障，不重放请求，不沿用旧视觉通过。
