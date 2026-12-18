# 浅色笔画遗漏、独立残差与有界检查点

2026-11-29，REQ-053 / Issue #20，BUG140、141。承接用户延长时限继续处理以及显式批准attempt27受控恢复。原时间起点及22567714实际tokens、24M总上限和19:00:48截止均保留。

## 已证实的问题

1. 原图一处有意义的浅色斜杠最深灰度为173，全图Otsu阈值154，旧生成器没有提取；旧残差检查也用同一Otsu阈值，形成共同盲区。不是仅提示词或模型误判。独立背景对比检查在真实原生读回上发现11处较长漏笔画及细小残差候选。
2. attempt27真实MCP恢复3620实体成功、映射完整、0unknown；在模型调用前读取迁移manifest失败。`prepareCheckpointResume`把完整旧state（包含history）再次嵌入history，同时保留旧history，跨恢复呈指数增长；新文件368272553字节，超过256MiB读上限。测试驱动finally又读取该文件，导致owner退出。旧图、成功回执、claim、368MB失败文件均保留，不把这次元数据失败记成未知CAD写入。

## 实施

- 生成器v11保留Otsu强笔画，另保留与强分量分离且背景对比度至少32级的浅色分量，不扩大所有强字形。索引换新缓存目录，旧v10文件不覆盖。
- 独立验证直接比较背景灰度差，不复用生成器的Otsu/连通分量筛选；保留原坐标变换、2源像素容差、细标注保护和全局/实际渲染验收。仅对已独立通过源文字/原生文字/渲染的真实TEXT ID，允许排除其绑定的源文字框；错ID、未验证ID、错框拒绝。不能用文字框豁免尚未通过的整图视觉。
- 新只读helper提出当前Native未表达的源像素候选。Harness只允许追加索引，旧item和已确认状态保持原样；新item为pending，记录源hash、输入hash、Native快照、旧索引与新索引引用。恢复读取被冻结的确切索引，不因缓存升级换掉任务索引。
- 候选按512源像素空间格分组，每组最多32项；主Agent自主选择ID，经原source support、整批预算/权限预检、串行MCP和原生逐实体检查。每批按source-gap-batch施工范围复核局部源图/CAD图案，未提交邻近残差不倒灌成本批缺陷，不宣称逐微像素/实体映射。局部失败/uncertain阻止该批通过，之后仍强制每个完整源窗口、全局、图结构与DWG文件验收；最多3次索引扩充，不重放旧实体。
- 恢复history改为指向封存manifest和source item的哈希引用，包含旧state/history摘要及原生ID/操作ID，不递归复制。完整旧证据仍在旧文件。256MiB读上限没有提高。

## 实际证据与边界

- 使用留存的真实成功fork回执、完整映射及Native读回，通过生产迁移函数纯重建元数据：368272553→9438500字节，旧manifest未改、0模型/0Native调用。这不接管已失联连接，也不提升验收。
- attempt27副本额外完整严格只读核对98297ms：3620实体Handle/类型/全部Native字段与已审基线一致、ObjectID映射完整、Saved=true、原文件与副本hash相同，0unknown。当前无可复用旧backend，窗口保留。
- 生产helper与追加索引函数在真实Native读回上产生467个新pending项（现有TEXT框除外），旧3620源ID/Native状态保留。原图斜杠已在候选中；候选不是已绘制或已通过。
- 另将生产编译器的预期DTO追加到真实Native前缀，作明确标记的未来几何fixture：假设TEXT独立复核通过时，missing/extra/annotation_missing均0。不是实际CAD执行、不能代替真实回归。
- 新真实完整绘图/验收尚未执行。旧失败保留；需经审核的新grant恢复，主模型自主选择增量批次，再进行真实局部与整图验收。

私有证据：`attempt-27/restore-result.json`、`driver-failure.json`、`preserved-fork-proof/`、`offline-compaction-proof/`及`offline-gap-proposal-proof/`。不提交私有图纸、图像、完整Native或模型响应。完整测试命令/结果在testing.md续记。

