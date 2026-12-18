# 有界连通笔画与线宽拟合（BUG175）

2026-11-30，Issue #20 / Milestone 3；继续原始大图真实模型/AutoCAD验收，128M与原截止不变。

## 证据与原因

BUG174已真实发现并由Main自主绘制23条补充路径，Native全部ACK、0unknown；其中一批11条的真实视觉仍失败，实际A/B确认边框粗、断段与交叉笔画有差异。真实Main清楚指出过大的线宽和折返，却因只读拟合器返回NO_BOUNDED_CANDIDATE而无法取得可靠数值候选。源码fit_paths只进行Hough圆检测及圆弧加密，要求至少3段圆弧，框线/分支不适用。不能把它误诊为没有工具、模型服务失败或仅需增加Prompt。

## 修改

保留原圆弧算法，增加保守fallback：在原路径边界外4像素、最长512原图像素的ROI内，从实际源墨迹寻找原顶点之间的连通像素路径。有限A*搜索最多20000节点/段并限制绕行长度；不跨越白色断缝、不识别或硬编码符号。所有原顶点的顺序、重复节点、端点和闭合性保留；新增中间采样后仍不超过256点，否则返回不可用。按原图墨迹重新估计线宽，不沿用残差图的粗度。之后仍调用独立path_support，未通过不返回候选。

适配器另外检查原顶点的顺序/重复数及闭合性，拒绝伪造或丢失锚点的报告。沿用source-curve-candidate/1的保留顶点契约，增加可选fit_method说明采用圆弧或source-connected-stroke；旧报告兼容。Main看到原cader_fit_source_path的动态描述和候选方法，自主选择candidate_ref，经原独立源模型、整批预算、权限、串行Patch、Native读回与视觉检查执行。没有新的写入口、全图重建或验收豁免。

## 实际检查

- pnpm typecheck、pnpm test 803/803（0skip）、pnpm smoke通过。
- uv run --project cader-mcp ruff check cader-mcp、ruff format --check cader-mcp通过；pytest -q cader-mcp/tests 83/83；cader-mcp smoke的offline-protocol 3/3通过。
- Python17项拟合定向测试覆盖圆弧旧行为、框线、分支、重复闭合顶点、白缝拒绝、正确图形不制造变更、哈希与范围；新增TS5项顺序/重复锚点/闭合拒绝，和原DSH路径修正集成一起29项通过。
- 对本次真实失败清单的6条路径，最新版固定本地worker给出4个连通笔画/线宽候选，通过sourcePathCandidate原范围预检；2条保留不可用。0模型/0CAD调用、quality=false，不能当作视觉或Native通过。
- 首次重读预检时运行中的旧repair_item_ids已清理而失败，改为读取先前已封存的真实失败清单；原失败及两代helper SHA均保留。不是补造源清单。

真实attempt43的Main已直接提交一条2点、0.91宽度的局部替换，无candidate_ref，创建和删除均ACK；不把它冒称为本补丁候选的实机通过。当前26 committed（恢复1、补绘23、局部创建/删除2）、0unknown；最新记录65705598 tokens/2161步、第27轮。独立源/视觉仍待通过，全部35窗口与最终DWG未验收。运行Node为ef8b85b，Python只读helper按请求启动；新版预检单独记录文件SHA，完整版本继续受控复验。

私有证据：whole-sheet-20261127/bug175-*、attempt-43/bug175-readonly-preflight-v2、原Native账本和实际截图。原图、全部旧失败/屏障及其他CAD窗口保持；原始图纸/密钥/隐藏推理不提交Git。
15:16 BUG175真实链路验证：attempt45的Main自主通过candidate_ref选择source-connected-stroke/1候选，原源像素支持检查及独立源模型clear后串行新建/删除，2个Native committed（本轮合计3含恢复）、0unknown。该路径revision complete=true、宽度0.91、状态verified，自动批次视觉pass；不是固定计划或手抄候选。完整窗口/整图/DWG仍待验。累计71645202 tokens/2346步、第29轮，全部原授权不变。实际预览/报告/回执位于attempt45事件、quality.json及source-residuals/74ede046-da6f-4fa2-b510-04c0e6a80e7e-result.json；不将本路径通过扩大为整图通过。
