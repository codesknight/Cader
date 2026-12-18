# 源读者工具目录与规范报告（BUG195 / #20）

来源：原始大图 attempt61，真实模型、真实 AutoCAD。截图修复后本轮连续 13 次窗口捕获成功、0 capture failure；两次源标注分支仍因 `MALFORMED_RESPONSE` 交回 Scheduler，未执行标注替换。累计用量 106,423,902 tokens、3186 模型步、round36 保留，任务未通过。

## 审计确认

真实事件显示一个独立源读者提交 `clear`、完整文字和方向，同时附加定位候选。旧适配器把该报告降为 uncertain。另一个读者在 `maxImageViews=0` 的报告调用中仍尝试 `cader_view_image`，收到 UNKNOWN_TOOL，随后出现 MALFORMED_RESPONSE。不能把后者仅归为账户余额或简单服务重试；同连接原样续跑一次也出现同类工具/报告行为。

原现代请求的 onlyTools 仍包含 view 工具，而注册条件已因额度为零使其不可调用；image_catalog.crop_allowed 又只看图像范围，未核对当前工具集合。可选候选与明确读数的关系只由执行后降级处理，Schema 没有表达互斥关系。

## 实施

- 复用原源读者入口：现代源标注观察只注册并允许报告提交工具，实际 BASE、CONTEXT 和可用正交旋转图直接附上。`Available.image_catalog.crop_allowed` 同时检查本步实际图像工具可用性；不开放额外裁图或 CAD。
- Schema 约束 clear 报告不得携带非空 candidates；有定位需求仍须报告 reject/uncertain。矛盾报告不自动通过、不静默升级，而是返回参数错误让同一读者重交一致报告。
- 复用现有最多一步、仅提交报告的格式修复。判断、字面值、纯文字判定及阅读方向仍不可漂移；可选定位候选属于规范化字段，允许移除。拒绝或不确定不会因修复变成 clear；每次实际模型调用及全局额度照常计费。
- 记录 `clear-without-relocation/2`，加入源复核缓存与预算 scope 绑定。旧拒绝留存；新契约下可重新观察，不改写旧结果，不重置累计用量。程序拒绝新格式下伪造的候选矛盾或未知格式版本。
- 两个独立源读者仍须对字面值、方向及纯文字一致；完整任务所有权、Native 新鲜读回、串行先建后删、写后视觉以及完整源窗/全局/DWG 门保持。

## 验证与限制

实际 DSH 确定性 fixture 验证两名读者各在第四步提交矛盾报告、第五步只修正格式；提交文字变化被拒绝。实际工具 schema 只有报告入口，图片目录的 crop_allowed=false。另测旧拒绝缓存保留并允许新契约复核、伪造候选/版本拒绝、真实 uncertain 保留。该 fixture 不代表真实读图正确或真实 CAD 绘图。

定向 58 项、原生 DSH 标签 Harness 30 项通过；最终 pnpm typecheck、pnpm test 1012/1012（0 skip）、pnpm smoke 通过。Python/MCP 本轮未变。attempt61 已安全暂停保存待验稿，独立完整 Native 双读中；须新进程载入修复，不能热改旧 owner，真实整图仍未通过。
