# 从原始图纸审计到逐行文字纠错

2026-12-22 至 2026-12-23 · Milestone 3 · P0 至 P3.9

最初的问题是原始 CAD、抽取的 JSON 和图像能否共同解释重绘误差。前三阶段确定了哪些图可用、哪些资料要隔离、哪些矢量和文字可作独立参考。P3 至 P3.3 逐步撤去预先给定的符号框，P3.4 至 P3.7 验证从图像到可编辑 DWG 的整条路径，P3.8 和 P3.9 再把文字问题拆到局部读数、位置和实际打印。

**读表约定**　“—”表示没有同口径对照。变化值以原始计数计算，百分比之间的差用百分点。锚点落框只要求参考点接近候选框，严格命中还核对文字和坐标。窗口、裁片、实体、图纸分别计数。开发时反复查看过的 P1 成绩属于固定回归结果。表中“复开”按各节注明的程序区分 DXF 文件检查和实际 AutoCAD DWG 回读。

**查找原件**　文中“文件”指当时工作区根目录下的本机记录。先看 P0 的时间戳目录和 P1 的 `candidates.html`。图纸仍在原数据目录，移动数据后原链接可能失效。运行记录、图纸及其预览只保留在本机，仓库中的源码链接用于定位实现，现版可能已演进。

## P0 原始数据盘点、去重和隔离

依据 [报告](../2026-12-22-corpus-plan.md) · [#24](https://github.com/codesknight/Cader/issues/24) · [审计实数](../2026-12-22.md)

**要解决的问题**　先判断一张导出图能否沿着暂存文件追到原件。扫描源 CAD、暂存 DWG/DXF、实体 JSON 和 PNG，比较同类型文件摘要，对 JSON 按对象键排序并保留实体顺序。DWG、DXF、PNG 或实体序列任一相同就合组，包括传递重复。先把缺项、空实体和图像多义关联隔离，每个合格组只选一个代表。

| 指标 | 基线 | 结果 | 口径与限制 |
| --- | --- | --- | --- |
| 原始 DWG 文件 / 不同内容 | — | 38,908 / 19,973 | 按文件哈希计，无法由相同副本确定首个来源 |
| 原始 DXF 文件 / 不同内容 | — | 1,210 / 1,210 | 与后续暂存转换件分开统计 |
| 暂存 DWG / DXF / JSON / PNG | — | 2,099 / 2,098 / 2,098 / 2,075 | 暂存 DWG 均可回查原件，1,318 个键对应多份同内容原件 |
| 暂存实体 / 不同非空序列 | — | 6,634,568 / 1,952 | JSON 实体序列可能缺对齐信息和块内几何 |
| 候选 / 重复 / 隔离 | — | 1,887 / 144 / 68 | 正好覆盖 2,099 个键，未删除原件 |
| 候选实体与初筛 | — | 6,165,979 条，1,006 份过初筛 | 每图至少 10 个文字、100 个直线或轻量多段线、5 个块引用，仅描述构成 |

**目录核验**　正式输出在带时间戳的目录。同日短目录仅有源索引和日志，缺完整汇总。`candidate.jsonl` 实计 1,887 行，原始分级 P1/P2/P3 分别占 375、470、1,042，目录标号与研发阶段无关。68 个隔离键含 PNG 关联不唯一 46 个、实体为空 21 个、同时缺三种派生文件 1 个。无孤立 PNG 也不能排除一图多解。

**交给下一阶段**　文件级检查覆盖 DWG 签名、DXF 段落与结尾、PNG 结构及校验和。候选仍需验证图像是否确与 CAD 对齐，并隔离同系列图纸。未训练、绘图或调用模型。

源码 [corpus_audit.py](../../../cader-mcp/src/cader_mcp/corpus_audit.py)

文件 `.cader/runs/corpus-p0-20261222T073446304712Z/summary.json`、`.cader/runs/corpus-p0-20261222T073446304712Z/candidate.jsonl`、`.cader/runs/corpus-p0-20261222T073446304712Z/duplicate.jsonl`、`.cader/runs/corpus-p0-20261222T073446304712Z/quarantine.jsonl`、`.cader/runs/corpus-p0-20261222T073446304712Z/sources.jsonl`、`.cader/runs/corpus-p0-20261222T073446304712Z/unmatched-images.jsonl`

## P1 冻结 50 张图及独立矢量参考

依据 [报告](../2026-12-22-corpus-benchmark.md) · [#25](https://github.com/codesknight/Cader/issues/25)

**定位候选**　直接在本机打开 `corpus-p1-20261222/candidates.html`。核对得 7,548 个本地文件链接，DWG、DXF、JSON、PNG 各 1,887 个。这是检索目录。实际用于预测的是 `benchmark/inputs` 内单独存放的 50 张匿名 PNG 和摘要清单，参考在同级 `reference` 内的 50 份 JSON。

**选样与验证**　按原件父目录、归一化序列名、48×48 墨迹密度和几何密度做传递分组，图像余弦达到 0.93 或几何达到 0.96 即合组。按不同主类别轮换选样，每族至多一页。用模型空间 DXF 核对文字多重集和实体类型，将可见线段统一缩放、翻转 Y 轴并平移到 PNG。部分线段参与拟合，其余在线段内部取七点检查。

| 指标 | 基线 | 结果 | 口径与限制 |
| --- | --- | --- | --- |
| 候选族 / 初筛可选族 / 实际入选族 | — | 211 / 147 / 50 | 同族排除只能降低泄漏风险，尚未证明 50 家不同设计单位 |
| 文字密集 / 复杂接线 / 重复符号 / 综合工程 | — | 13 / 13 / 12 / 12 张 | 主类互斥，按原始目录 P1/P2/P3 分别为 14/12/24 张 |
| 留出范围 | — | 1,179 个候选，清单 1,286 行 | 后者含同组重复及隔离项，余 708 个候选供 P2 筛选 |
| 留出探针墨迹支持率 | — | 最低 92.52%，中位 99.90% | 门槛 90%，十字方向 3 px 邻域可能命中邻线 |
| 有效参考 | — | 44,024 条 TEXT、94,989 条线段、2,012 个重复块实例 | 仅模型空间子集，文字投影高度至少 10 px |
| 评分器自检 | 空预测三项均 0 | 参考坐标回送三项全中 | 人工构造输入，只用于查评分逻辑和缺页分母 |

**怎样计分**　按参考顺序在 5 px 半径内找最近未使用预测，文字要求字面相同并比较对齐锚点，线段允许反向但两个端点都要满足。块内纳入的线段全部命中才计一次覆盖。未配对预测可能来自参考范围外。193 次选样失败是尝试次数，不能从候选总量直接减去。该集偏向可配准的 CAD 导出图，未验证扫描件、字体可见性、曲线、块内文字和电气导通。

源码 [corpus_benchmark.py](../../../cader-mcp/src/cader_mcp/corpus_benchmark.py) · [corpus_score.py](../../../cader-mcp/src/cader_mcp/corpus_score.py)

文件 `.cader/runs/corpus-p1-20261222/candidates.html`、`.cader/runs/corpus-p1-20261222/features.npz`、`.cader/runs/corpus-p1-20261222/benchmark/summary.json`、`.cader/runs/corpus-p1-20261222/benchmark/index.html`、`.cader/runs/corpus-p1-20261222/benchmark/inputs/manifest.jsonl`、`.cader/runs/corpus-p1-20261222/benchmark/cases.jsonl`、`.cader/runs/corpus-p1-20261222/benchmark/holdout.jsonl`、`.cader/runs/corpus-p1-20261222/self-check.json`、`.cader/runs/corpus-p1-20261222/empty-check.json`

## P2 电气符号原型与文字分层样本

依据 [报告](../2026-12-22-corpus-p2.md) · [#26](https://github.com/codesknight/Cader/issues/26)

**隔离与制备**　复验 P1 清单并重建保留族，余下 161 族共 708 张。展开可见 INSERT，保留变换、比例、旋转、实体来源与省略项。把几何长边归一至 1,000，消除平移、等比尺度和直角旋转，保留镜像差异。圆和弧按不大于 10° 的角步长折线化。根据六页图集按外形初筛。

| 指标 | 基线 | 结果 | 口径与限制 |
| --- | --- | --- | --- |
| 可提取 / 可配准 | — | 448 / 339 张 | 从 708 张中依次筛选，纸空间等原因排除 260 张，另 109 张未通过配准 |
| 图块候选 / 归一化外形 | — | 8,170 个实例 / 547 种 | 量化及曲线离散可能掩盖小差异 |
| 入库 | — | 143 个原型，12 类，3,188 个实例 | 来自 82 页，保留 143 个独立 DXF，分类未经电气专家确认 |
| 有原图局部支持 | — | 68 个原型、1,458 个实例 | 每段取五点，7×7 邻域墨迹命中至少 90%，其余有矢量可查 |
| 文字样本 | 去重前 3,500 组 | 2,972 组，去除 528 组 | 211 页、59 族，每图最多 36 组 |
| 文字与几何关系 | — | 重叠 582、近邻 520、分离 1,870 | 近邻指前景切比雪夫距离 1–3 px，仅描述合成层 |

**使用边界**　`symbols.jsonl` 可回查归一化形状与实例，独立 DXF 只有归一化 LINE 块及引用。`ocr.jsonl` 关联混合图、文字层、几何层和原图裁片，`samples.jsonl` 另存锚点及变换。按实际对齐方式投影邻线，再用本机替代字体合成文字，逐像素核验分层合成。原图裁片可能含别的笔画，不能直接当真实分割标签。后续按族切分，先从有图像支持的原型和去线统计试用。

源码 [corpus_dataset.py](../../../cader-mcp/src/cader_mcp/corpus_dataset.py) · [corpus_symbols.py](../../../cader-mcp/src/cader_mcp/corpus_symbols.py) · [corpus_layers.py](../../../cader-mcp/src/cader_mcp/corpus_layers.py)

文件 `.cader/runs/corpus-p2-20261222/inventory.jsonl`、`.cader/runs/corpus-p2-20261222/review.json`、`.cader/runs/corpus-p2-20261222/symbols/shapes.jsonl`、`.cader/runs/corpus-p2-20261222/dataset/summary.json`、`.cader/runs/corpus-p2-20261222/dataset/index.html`、`.cader/runs/corpus-p2-20261222/dataset/symbols.jsonl`、`.cader/runs/corpus-p2-20261222/dataset/ocr.jsonl`、`.cader/runs/corpus-p2-20261222/dataset/samples.jsonl`、`.cader/runs/corpus-p2-20261222/dataset/text.html`

## P3 可受控调用的符号候选与消线辅助识别

依据 [报告](../2026-12-22-p3.md) · [#27](https://github.com/codesknight/Cader/issues/27)

**从样本转到绘图查询**　编译 68 个有图像支持的原型及 2,972 组文字掩膜的统计量。每个原型检索四个直角方向，双向骨架覆盖至少 0.91 且跨类别得分差大于 0.035 才保留。文字按跨度、连续长度和触边关系分 288 箱，99 箱达到纯几何前景占比 88% 的阈值，只在副本抑制长线并追加一次正向 OCR。`symbol_hypothesis` 给主 Agent 复核，`separated_ocr` 只提供定位线索。

| 指标 | 基线 | 结果 | 口径与限制 |
| --- | --- | --- | --- |
| 50 张图、100 个窗口的文字候选 | 1,001 | 1,258，增加 257 | 每图取两块接近 6% 墨迹密度的 448×448 区域 |
| 参考锚点命中 | 281/755，37.22% | 292/755，38.68%，+1.46 个百分点 | 仅 5 页增加 11 条，要求去首尾空白后相同、锚点距候选框不超过 5 px |
| OCR 调用累计时间 | 646.29 秒 | 933.60 秒，增加 287.31 秒 | 加做 90 次，未计完整任务时间 |
| 线段命中 | 272 | 272，无新增 | 1,476 次几何查询，6,762 条轴线，模板提示为 0 |
| 同源真实裁片 | — | 1,451 个中 83 个类别一致，32 个带形状，4 个预检通过 | 1,401 个有触边笔画，框由原块投影提供 |
| 同源合成原型 | — | 68 个中 51 个返回形状，33 个通过 | 与真实裁片难度不同 |

**为什么继续改符号**　另给出 1,891 个适用的 P1 已知块框，仍未返回模板提示。两份离线 DXF 分别包含 12 和 177 条多段线，通过 ezdxf 复开、顶点、闭合与线宽对照。未运行实际 AutoCAD。局部锚点在框内均记零距离，P95 为零无法证明插入点准确。消线的时间成本和带导线符号的低检出率成为下一轮重点。

源码 [compile_drawing_priors.py](../../../cader-mcp/src/cader_mcp/compile_drawing_priors.py) · [drawing_priors.py](../../../cader-mcp/src/cader_mcp/drawing_priors.py) · [prior_benchmark.py](../../../cader-mcp/src/cader_mcp/prior_benchmark.py)

文件 `.cader/runs/p3-20261222/report.json`、`.cader/runs/p3-20261222/evaluation-aligned.json`、`.cader/runs/p3-20261222/replay/jobs.json`、`.cader/runs/p3-20261222/replay/paths.json`、`.cader/runs/p3-20261222/replay/supported.json`、`.cader/runs/p3-20261222/replay/crop-proposals.dxf`、`.cader/runs/p3-20261222/replay/synthetic-proposals.dxf`

## P3.1 拆分导线、跨族检索和同图复用

依据 [报告](../2026-12-22-p31.md) · [#28](https://github.com/codesknight/Cader/issues/28)

**升级方式**　引入 37 个项目族的 143 个矢量原型，分别有原图支持 68 个、仅矢量 75 个。制备三种尺度、八个方向共 3,432 个视图。细化副本上分离长直线，匹配主体，再单独测引线，检查外接证据和反向骨架覆盖。同一查询内最多复用七个同尺寸同方向副本，每处重查宽度、墨迹和端口。只在消线处附近仍有适合读字的连通域时启动附加 OCR。

| 指标 | 基线 | 结果 | 口径与限制 |
| --- | --- | --- | --- |
| 完整库类别符合 / 返回形状 | 83 / 32 | 199 / 195 | 同一批 1,451 个 P2 已知裁片，含本族原型 |
| 留出本族类别符合 / 返回形状 | 40 / 28 | 195 / 191，分别增加 155、163 | 23 族逐族排除，类别命中只涉及 6 族 |
| 其余族有 / 无相同原型 | — | 187/1,018、8/433 类别符合 | 无相同原型的 8 个均未过几何预检 |
| 返回形状的原预检 | 主体 4/191 | 主体加实测引线 18/191，多 14 组 | 剩 173 组失败，全部通过项属于其他族已有外形 |
| P1 小范围参考线段命中 | 272 | 274，多 2 条 | 三个局部符号提示均未通过补充预检 |
| 辅助 OCR 次数 / 备选条数 | 90 / 257 | 82 / 240，减少 8 次 | 锚点均为 292/755，同机两轮附加耗时 57.77 和 48.97 秒，按被跳过窗口原记录为 4.53 秒 |

**复验与遗留**　三灯合成例三种笔宽均定位两个副本，只有细线整组通过。两份 DXF 各含 79、15 条多段线。合成字符 324 个和纯接线 84 个均未返回，但 P1 抽查已见重复字形混淆并据此调整外接限制。留族回放检验给定框下的迁移，P1 后续用作回归。真正未见外形仍需摆脱模板依赖。

源码 [symbol_search.py](../../../cader-mcp/src/cader_mcp/symbol_search.py) · [symbol_transfer.py](../../../cader-mcp/src/cader_mcp/symbol_transfer.py) · [prior_benchmark.py](../../../cader-mcp/src/cader_mcp/prior_benchmark.py)

文件 `.cader/runs/p31-20261222/report.json`、`.cader/runs/p31-20261222/transfer-final.json`、`.cader/runs/p31-20261222/transfer/manifest.json`、`.cader/runs/p31-20261222/transfer/views.npz`、`.cader/runs/p31-20261222/transfer/holdout-proposals.json`、`.cader/runs/p31-20261222/leadtest/supported.json`、`.cader/runs/p31-20261222/leadtest/shared-proposals.dxf`、`.cader/runs/p31-20261222/repeat/repeat-proposals.dxf`、`.cader/runs/p31-20261222/all-ocr.json`

## P3.2 从骨架、圆弧和端口重建陌生外形

依据 [报告](../2026-12-22-p32.md) · [#29](https://github.com/codesknight/Cader/issues/29)

**诊断冻结的 173 个失败项**　按首个拦截理由，缺少原笔画 96 组、边界接点缺失 58 组、多画笔画 18 组、孔洞变化 1 组。按全部原因统计，缺画和多画分别涉及 152、121 组，可同时出现。保留原预检阈值，新增 `structure_regions` 定位局部区域，`structure_hypothesis` 追踪端点、分支、闭环和拐点，弧拟合失败保留折线，只沿连续可见的笔画补回退缩端口。相同源图和端口分组才允许平移复用。

| 指标 | 基线 | 结果 | 口径与限制 |
| --- | --- | --- | --- |
| 固定 191 组的预检通过 | 18/191 | 保留旧通过项并计新增，177/191，增加 159 | 新分支救回 159/173，旧 18 组中仅 14 组也通过新分支 |
| 全部已知框的结构重建 | — | 777/1,451 返回可编译路径，732 组通过 | 其中 559 组来自此前无形状的 1,260 组，不能与 159 组重复相加 |
| 其他族无相同原型 | — | 124/433，28.64% | 13 族、24 个原型、92 个不同裁片摘要，仅验几何 |
| P1 无标注窗口 | — | 52/100 个窗口有定位，135/146 组通过，含 3 次复用 | 19 个通过框包含参考文字锚点，尚不能全判为器件 |

**后续风险**　余下 14 组中 13 组涉及接点、11 组涉及孔洞。结构分支最初只处理 12–480 px、有 1–8 个边界触点的局部框，孤立器件仍可能漏检。三份样图分别排版 124 个陌生外形、159 个救回项和 3 个复用项，按像素单位翻转 Y 轴后经 ezdxf 复开。全图找框、文字排除和接点恢复尚待下一阶段。

源码 [source_structure.py](../../../cader-mcp/src/cader_mcp/source_structure.py) · [structure_benchmark.py](../../../cader-mcp/src/cader_mcp/structure_benchmark.py) · [structure_windows.py](../../../cader-mcp/src/cader_mcp/structure_windows.py)

文件 `.cader/runs/p32-20261222/baseline/supported.json`、`.cader/runs/p32-20261222/final/cases.json`、`.cader/runs/p32-20261222/final/summary.json`、`.cader/runs/p32-20261222/final/supported.json`、`.cader/runs/p32-20261222/windows/summary.json`、`.cader/runs/p32-20261222/index.html`、`.cader/runs/p32-20261222/unseen.dxf`、`.cader/runs/p32-20261222/recovered.dxf`、`.cader/runs/p32-20261222/reused.dxf`

## P3.3 从已知框扩展到整页自主发现与拓扑观察

依据 [报告](../2026-12-22-p33.md) · [#30](https://github.com/codesknight/Cader/issues/30)

**实施**　按 1,536 px 分块，外扩 260 px，以主体中心确定唯一归属。在两个尺度移除长轴线、合并窄缝碎片，再回原图检查接触、文字行和孔洞。端口须有至少 14 px 的连续外接笔画，遇分支或缺口停止。按拓扑、四个正交方向和 32×32 灰度占用图查找同图原型，允许 0.5–2 倍尺度变化。复用仍须核对目标的孔洞、连通和双向墨迹。在线索引只给受限提示，50 张大图另走原尺寸离线程序。

| 指标 | 基线 | 结果 | 口径与限制 |
| --- | --- | --- | --- |
| P2 裁片结构预检 | 732/1,451 | 937/1,451，增加 205 | 同一批已知框，细化多孔路径并沿已有笔画补端点 |
| 跨族无相同原型的裁片 | 124/433，28.64% | 195/433，45.03%，增加 71 | 不含全图寻找候选的难度 |
| 模板或结构任一通过 | 177/191 | 189/191，再恢复 12 组 | 余两组分别缺边界接触、混有字形与多余碎片 |
| 参考块定位 | 首版 49/2,012 | 113/2,012，5.62%，增加 64 | P1 全图，交并比至少 0.50，按分数一对一配框 |
| 含参考文字锚点的候选 | 1,374/7,794，17.63% | 426/4,532，9.40% | 合法器件也可能带编号，此项只估计误收风险 |
| 输出结构 / 同图复用 | — | 2,653 / 1,604 处 | 复用含 259 处旋转、61 处面积变化超过 10%，可交叠 |
| DXF 复开核对 | — | 50 页、1,568,218 条轻量多段线 | ezdxf 离线检查，沿用像素单位，文字仍为轮廓 |

**为何外观和结构差距很大**　1 px 十字邻域下原图墨迹覆盖 98.80%，输出墨迹支持 99.18%，但按 5 px 端点容差只有 34,069/94,989 条线段匹配。271 个块实例的受支持线段全部命中，其中可包含普通轮廓路径，所以与独立定位的 113 个不同。7,834 条引线形成 980 个互相可见的配对，已拟合区域 4,237 条引线复开后连续。局部连线仍可能是表格或笔画，未判定电气网络。后续需要合成长线并恢复多部件器件。

源码 [sheet_structure.py](../../../cader-mcp/src/cader_mcp/sheet_structure.py) · [sheet_benchmark.py](../../../cader-mcp/src/cader_mcp/sheet_benchmark.py) · [source_structure.py](../../../cader-mcp/src/cader_mcp/source_structure.py)

文件 `.cader/runs/p33-20261222/index.html`、`.cader/runs/p33-20261222/scan/score.json`、`.cader/runs/p33-20261222/final/score.json`、`.cader/runs/p33-20261222/final/verify.json`、`.cader/runs/p33-20261222/repair3/summary.json`、`.cader/runs/p33-20261222/repair3/cases.json`、`.cader/runs/p33-20261222/repair3/supported.json`、`.cader/runs/p33-20261222/14-cases.json`

## P3.4 工程级矢量重建与 AutoCAD 首次抽样复开

依据 [报告](../2026-12-23-p34.md) · [#31](https://github.com/codesknight/Cader/issues/31)

**实施**　复用 P3.3 预测，加入 716 个开触点候选和 877 个对称残片组合。保留真实空隙、三通、实心点和框格角点，按原图拉直 30,081 条路径，合并 18,144 次，补回 2,855 处缩进端点。RapidOCR 得到 27,196 个初选，只把横排、分数至少 0.95、尺寸可拟合且避开保护区域的独立笔画转为 TEXT 或 MTEXT。

| 指标 | 基线 | 结果 | 口径与限制 |
| --- | --- | --- | --- |
| 参考块定位 | 113/2,012，5.62% | 343/2,012，17.05%，增加 230 | 另有 30,097 个框格候选，未加入主指标 |
| 两端匹配的参考线段 | 34,069/94,989 | 36,005/94,989，增加 1,936 | 5 px 容差，支持线段全部命中的块从 271 增至 290 |
| 长轴线端点命中 | 8,093/32,623 | 8,827/32,623，增加 734 | 主轴跨度至少 100 px，另一轴小于 1 px |
| 原生文字 / 内容与锚点相符 | 0 / 0 | 1,866 / 400 | 48 页生成 1,573 个 TEXT、293 个 MTEXT，参考共 44,024 条 |
| DXF 原图墨迹覆盖 / 输出支持 | 98.80% / 99.18% | 97.57% / 96.01% | 预览用替代黑体，原生化后两项均回退 |
| AutoCAD 抽样复开 | — | 4 页、56,817 个实体 | 重复符号 4,867、复杂接线 17,199、综合工程 12,896、文字密集 21,855 |

**连接和实机边界**　用原图事件和复开几何重栅格化对照，保留 T 接 18,652/19,476、疑似实心点 74/82、未定交叉 8,304/8,507、断口 3,609/3,641。首版实心点仅保持 2 处，经局部墨迹核实后补宽环，再恢复 72 处。接线图原 17,136 个实体已通过序列化检查，拓扑复查才发现圆点丢失，另建一张修正版增加 63 个宽环。

四张最终版均在 AutoCAD 2026 Core Console 中按类型抽样修改并恢复，在另一进程按句柄回读。已核对压缩包内四份 DWG 条目及对应工作目录的回执摘要。此时未调模型、交互 MCP 或图形界面。可编辑性已有证据，真实连接关系还需独立核验。

源码 [sheet_engineering.py](../../../cader-mcp/src/cader_mcp/sheet_engineering.py) · [sheet_wires.py](../../../cader-mcp/src/cader_mcp/sheet_wires.py) · [sheet_parts.py](../../../cader-mcp/src/cader_mcp/sheet_parts.py) · [sheet_ocr.py](../../../cader-mcp/src/cader_mcp/sheet_ocr.py) · [sheet_live.py](../../../cader-mcp/src/cader_mcp/sheet_live.py)

文件 `.cader/runs/p34-20261223/index.html`、`.cader/runs/p34-20261223/prior.json`、`.cader/runs/p34-20261223/final/score.json`、`.cader/runs/p34-20261223/first-verify.json`、`.cader/runs/p34-20261223/final/verify.json`、`.cader/runs/p34-20261223/receipts.json`、`.cader/runs/p34-20261223/Cader-P34-DWG.zip`

## P3.5 器件语义、网络纠错与两条实机路径

依据 [报告](../2026-12-23-p35.md) · [#32](https://github.com/codesknight/Cader/issues/32)

**固定集开发**　按字形紧框、字宽、边界接触和双向重叠选择排版，保留相邻导线。相同路径、线宽、闭合及类别的主体经平移对齐后共享块定义。邻近编号只提供类型假设，还要检查端口数、长宽比和冲突。`final` 是首轮，`repaired` 是补线中间版，最终 50 页应查 `release`。

| 指标 | 基线 | 结果 | 口径与限制 |
| --- | --- | --- | --- |
| P1 文字严格命中 | 400/44,024 | 1,412/44,024，增加 1,012 | 同文、5 px 内、方向取整相同，输出 4,816 个 TEXT、566 个 MTEXT |
| 中文 / 编号 / 竖排 / 框格锚点命中 | 139 / 3 / 0 / 66 | 608 / 6 / 28 / 549 | 参考分别为 8,373、635、18,961、14,866，各项有交集 |
| 参考线段 / 原图墨迹覆盖 | 36,005 / 97.57% | 35,939 / 95.64% | 端点少 66 条，输出支持率也从 96.01% 降至 93.51% |
| CAD 块 | — | 1,448 个定义，2,653 个 INSERT | 复用 1,205 次，只有 8 个实例有器件类型假设 |
| 疑似漏接 / 误接 | 本轮修正前 72 / 3 | 62 / 3 | 7,834 个端口分成 6,423 组，1,309 组有多个端口 |
| 工程图两条路径 | 独立 Core Console 1,842 个实体 | 交互 Agent 只保存 13 条 LINE | 同一幅 2,808×1,986 输入，组成和执行方式不同 |

**网络与反例**　无标记十字沿各自方向延续，不穿越器件主体。修正 116 个 T 接、2 个实心点及 3 处断口，新增 158 段可见短线，三张图少了 10 对疑似漏接。初轮 27 个有编号的块混入框格、接线点和局部笔画，收紧后仅余断路器 2、接触器 3、端子 1、熔断器 1、按钮 1。继电器只在合成样例验证。

**实机分开记账**　确定性程序独立复开合成小图 13 个实体、工程图 1,842 个、P1 抽样 37,721 个。工程图有 9 个块定义、12 个块参照及 18 条文字，块身份均未确认。另一条 Cader + DSH + MCP/COM 路径对小图运行三次、工程图两次，无一次同时满足全部检查。经专项授权修改相邻项目的只读属性重试后，小图一次通过 10 项内容检查，但启动空图阻挡复开。另验保存副本得到 18 条线、3 个圆、3 条文字，新会话则发生输出截断。工程图复测逐实体回读中位 0.103 秒，却在报告 1,865,931 tokens 后因预算不足停止，有效视觉评审为零。不能把不同会话的成功步骤拼成一次交付。下一阶段由 Agent 调用已验证的整批程序。

源码 [sheet_workflow.py](../../../cader-mcp/src/cader_mcp/sheet_workflow.py) · [sheet_semantics.py](../../../cader-mcp/src/cader_mcp/sheet_semantics.py) · [sheet_repair.py](../../../cader-mcp/src/cader_mcp/sheet_repair.py) · [sheet_review.py](../../../cader-mcp/src/cader_mcp/sheet_review.py)

文件 `.cader/runs/p35-20261223/index.html`、`.cader/runs/p35-20261223/final/review.json`、`.cader/runs/p35-20261223/repaired/verify.json`、`.cader/runs/p35-20261223/release/review.json`、`.cader/runs/p35-20261223/release/verify.json`、`.cader/runs/p35-20261223/receipts.json`、`.cader/runs/p35-20261223/agent-results.json`

## P3.6 将确定性批量绘制接入 Agent

依据 [报告](../2026-12-23-p36.md) · [#33](https://github.com/codesknight/Cader/issues/33)

**设计决定**　用 P3.5 同一张工程图做回归。主 Agent 读取最长边 896 px 的概览，调用一次 `cader_rebuild_sheet`。本机基于原分辨率完成提取、OCR、组块、绘制与重开。独立会话只比较原图和打印图，调用 `cader_submit_sheet_review`。模型不再逐项接收实体数组。总预算上限 786,432 tokens，预留 655,360 给评审，预留量不计实际用量。参见 [批量调用架构决定](../../adr/0017-vector-agent-batch.md)。

| 指标 | 基线 | 结果 | 口径与限制 |
| --- | --- | --- | --- |
| 同图实际保存实体 | P3.5 交互 13 条 LINE | 1,842 个，增加 1,829 个 | 1,812 条轻量多段线、12 个 INSERT、18 个 MTEXT，另验 9 个块定义 |
| 模型报告 tokens | 1,865,931 | 10,151，减少约 99.46% | 规划 4,006，独立评审 6,145，后端也已变化 |
| 有效独立视觉评审 | 0 | 1 | 布局、符号、文字、连接均报一致，评语仍有小字难辨 |
| 排版试改 | 0 | 一轮保留 10 处 | 仅小幅调整长行 MTEXT 字高和位置，不换文字内容 |
| 本轮 AutoCAD 打印 F1 | 修正前 80.537% | 复开后 85.338%，约 +4.80 个百分点 | 1 px 方形容差，不能直接与离线 DXF 十字容差比较 |

**复核与故障**　试改要求预测局部 F1 增益超过 0.045，实印至少增加 0.02 才保留，再查最终整图。曾有进程返回成功但未出图，改为核对 PDF 和渲染。其他三次启动在原生写入前停止，最终成功来自一个独立会话。付费版与本机对照的复开打印摘要相同，DWG 文件摘要不同，两个文件各自匹配其回执。中间 DXF 不含原生排版修正。

本次使用 DSH + Cordis 与 Core Console，没有经由交互式 MCP/COM。21 个器件候选、35 条候选导线、13 个候选网络未发现内部配对变化，依然没有独立工程网表。流程内通过不等于工程合格，同一张样图也不能回答跨图泛化问题。

源码 [vector-redraw.ts](../../../packages/profile/src/vector-redraw.ts) · [sheet_workflow.py](../../../cader-mcp/src/cader_mcp/sheet_workflow.py) · [sheet_live.py](../../../cader-mcp/src/cader_mcp/sheet_live.py) · [sheet_feedback.py](../../../cader-mcp/src/cader_mcp/sheet_feedback.py)

文件 `.cader/runs/p36-20261223/index.html`、`.cader/runs/p36-20261223/real1.log`、`.cader/runs/p36-20261223/real2.log`、`.cader/runs/p36-20261223/real3.log`、`.cader/runs/p36-20261223/real4.log`、`.cader/runs/p36-20261223/final-local.log`

## P3.7 50 张固定集实机复开和日常对话入口

依据 [报告](../2026-12-23-p37.md) · [#34](https://github.com/codesknight/Cader/issues/34)

**两条验收线**　50 张 P1 图按原始分辨率执行本机生成、DXF 复开、AutoCAD 绘制、试改、保存和独立进程回读。已获授权的主 Agent 和独立视觉会话只读核查已有批次，分别收到最长边 896 px 的概览和 2,304 px 的成对预览。另一条线用 P3.6 的同一张工程图验证聊天会话调用批量绘图。没有把 50 张逐一当作新对话重绘。

| 指标 | 基线 | 结果 | 口径与限制 |
| --- | --- | --- | --- |
| 本机绘制与回读通过 | 首轮 38/50 | 最终 50/50 | 8 张打印窗口偏移，4 张竖图保存前停止，对账后分 11 张和 1 张复测 |
| 最终回读 | — | 1,167,225 个实体，1,512 个块定义 | 1,158,217 条轻量多段线、5,789 个 TEXT、566 个 MTEXT、2,653 个 INSERT |
| 原生打印平均 F1 | 本轮试改前 69.46% | 69.63%，约 +0.17 个百分点 | 方形 1 px 容差，按页平均，26 页保留 175 项，2 项回滚 |
| 严格文字命中 | P3.5 为 1,412/44,024 | 1,661/44,024，3.77%，增加 249 | 文字密集 419、重复符号 393、复杂接线 402、综合工程 447 |
| 中文 / 小字 / 电气编号 | 608 / 284 / 6 | 779 / 417 / 16 | 参考分母 8,373、19,254、635，小字指投影高度不超过 20 px |
| 疑似漏接 / 误接 | P3.5 为 62 / 3 | 6 / 3，漏接少 56 对 | 加入 281 处短端口修复和 264 段路由补线，仍用同源检测器 |
| 参考线段 / 长轴线命中 | 35,939 / 8,827 | 35,935 / 8,826 | 少 4 条和 1 条，不能只以端口对照代表几何质量 |
| 模型与内部检查联合通过 | — | 2/50 | 最终 103 个模型步，报告 529,769 tokens，另有首张偏移版 17,037 未并入 |

**为何改做局部验收**　文字仅 2 张被判一致，17 张有差异，31 张不确定。即使两张联合通过图，严格文字也仅为 38/807 和 7/206。网络和符号各只有 18 张被判一致，无独立工程网表。另测聊天时，历史写入冻结仍会阻止新图，独立工作区两次得到 1,672 和 1,828 个实体。收紧竖排大字处理后，打印 F1 由 84.13% 提高至 85.33%，仍有文字加粗的视觉反馈。

**资料定位**　`replay` 保存整页 DXF 和首次实机验收，`fixed`、`last` 是后续工作副本。`acceptance.json` 及 `checked.json` 记录最终选用的逐图结果。`final` 只有 50 份 JSON，最终 DWG 汇集在下列压缩包。批次实机、交互实机以及上游完整 DSH 应用的测试范围要分别注明，本轮未测最后一项。

源码 [sheet_acceptance.py](../../../cader-mcp/src/cader_mcp/sheet_acceptance.py) · [sheet_series.py](../../../cader-mcp/src/cader_mcp/sheet_series.py) · [sheet_review.py](../../../cader-mcp/src/cader_mcp/sheet_review.py) · [interactive.ts](../../../packages/profile/src/interactive.ts)

文件 `.cader/runs/p37-20261223/acceptance.json`、`.cader/runs/p37-20261223/checked.json`、`.cader/runs/p37-20261223/replay/review.json`、`.cader/runs/p37-20261223/replay/verify.json`、`.cader/runs/p37-20261223/replay/acceptance/summary.json`、`.cader/runs/p37-20261223/fixed/acceptance/summary.json`、`.cader/runs/p37-20261223/last/acceptance/summary.json`、`.cader/runs/p37-20261223/index.html`、`.cader/runs/p37-20261223/验收明细.csv`、`.cader/runs/p37-20261223/Cader-P37-DWG.zip`

## P3.8 原分辨率局部 OCR 与固定插入点的打印验收

依据 [报告](../2026-12-23-p38.md) · [#35](https://github.com/codesknight/Cader/issues/35)

**把检测、识别和排版分开**　在 P2 的 59 族、2,972 个分层样本上比较七种横竖结构元，选取 96 px。分离规则线后按原分辨率分水平方向和转正方向复读，每图每方向上限 180 行。已有合格区域保持不变，新候选经过连通域、受保护器件、已有文字、拟合和可打印字符检查，再生成 9,020 个 TEXT 和 566 个 MTEXT。

| 指标 | 基线 | 结果 | 口径与限制 |
| --- | --- | --- | --- |
| P2 合成文字层像素 F1 | 64.77% | 93.46%，+28.69 个百分点 | 保留 99.62% 文字像素，属于校准集内分离质量 |
| P1 严格文字 | 1,661/44,024，3.77% | 2,769/44,024，6.29%，增加 1,108 | 同文、同向且锚点距离不超过 5 px，一对一 |
| 中文 / 小字 / 旋转 | 779 / 417 / 70 | 867 / 965 / 404 | 参考分别为 8,373、19,254、18,961 |
| 编号 / 框格内锚点 | 16 / 632 | 66 / 1,142 | 参考分别为 635、14,866，类别可重叠 |
| DXF 汇总墨迹 F1 / 线段命中 | 94.34% / 35,935 | 93.32% / 35,934 | 逐像素汇总，原生文字更多但外观仍退化 |
| 仅切换云端版式支持的严格命中 | 2,768 | 2,769，多 1 条 | 新增 3,231 个原生文字中 8 个来自条件放宽 |
| 8 页可移动插入点试验 | 严格 619、平均打印 F1 69.71% | 573、70.69%，严格少 46 条 | 保留 642 处试改，外观提升掩盖定位损失 |
| 同 8 页固定 TEXT 插入点和方向 | 严格 619、平均打印 F1 69.71% | 619、69.96% | 207,910 个实体，307 项试改保留 304，3 项还原 |
| 疑似漏接 / 误接 | 6 / 3 | 0 / 0 | 15 段补线中 11 段有独立投影线段支持，另 4 段待查 |

**外部 OCR 与实机分开核验**　先试一窗文本识别，整表返回缺少逐行位置。再按原图摘要和区域绑定 PNG，调用 DeepSeek 版式 OCR，未使用文档上传解析。四批版式请求返回完整结果 3/3、74/78、24/28、25/27，共 126/136 窗，48 张图至少一窗可用。10 个未完成窗保留失败标记。9,474 个本地候选中 171 个得到同串支持，严格增量必须按开关对照计算。

**局部检查的限制**　8 张样图来自 5 张网络疑点图和 3 张文字图。1,640 个差异目标中 941 处有墨量提醒，附近导线也会增加墨量。两处 640×512 原尺寸区域在两版共做四次真实视觉复核，共 34,461 tokens，固定版两处均仍有文字差异。独立网表接口仅用四种合成案例、24 对关系验证，P1 没有经审核的实图网表。归档中的 50 份 DXF 与 8 份 DWG 分开看，未重做 50 页整批实印。

源码 [sheet_calibration.py](../../../cader-mcp/src/cader_mcp/sheet_calibration.py) · [sheet_regions.py](../../../cader-mcp/src/cader_mcp/sheet_regions.py) · [sheet_fusion.py](../../../cader-mcp/src/cader_mcp/sheet_fusion.py) · [sheet_truth.py](../../../cader-mcp/src/cader_mcp/sheet_truth.py) · [sheet_inspection.py](../../../cader-mcp/src/cader_mcp/sheet_inspection.py) · [sheet-ocr.ts](../../../packages/profile/src/sheet-ocr.ts)

文件 `.cader/runs/p38-20261223/calibration.json`、`.cader/runs/p38-20261223/ablation.json`、`.cader/runs/p38-20261223/final/review.json`、`.cader/runs/p38-20261223/final/verify.json`、`.cader/runs/p38-20261223/sample-summary.json`、`.cader/runs/p38-20261223/locked-summary.json`、`.cader/runs/p38-20261223/locked/acceptance/summary.json`、`.cader/runs/p38-20261223/index.html`、`.cader/runs/p38-20261223/P38-dxf.zip`、`.cader/runs/p38-20261223/P38-samples.zip`

## P3.9 字符与单行复读、字体候选和失配拆解

依据 [报告](../2026-12-23-p39.md) · [#36](https://github.com/codesknight/Cader/issues/36)

**新增能力**　以只读 `text-recovery` 技能提供查字依据。每方向最多 540 个候选，新增 7,801 行，在空白投影处分出 46,102 个字符框。对低至中置信行每图最多复读 120 个字符，实际复读 3,102 次。粘连无空隙时保留原始读数或笔画。按字体形状、墨量和基线拟合宽高，同时保留插入点。主 Agent 和视觉角色可以查阅技能，技能不授予写入或外发权限。

| 指标 | 基线 | 结果 | 口径与限制 |
| --- | --- | --- | --- |
| 50 页严格命中 | 2,769/44,024，6.29% | 3,971/44,024，9.02%，增加 1,202 | 30 页提高，20 页持平，结果为 12,489 个 TEXT 和 566 个 MTEXT |
| 中文 / 小字 / 旋转 | 867 / 965 / 404 | 975 / 1,751 / 667 | 同 P3.8 分母，分别增加 108、786、263 |
| 编号 / 框格内锚点 | 66 / 1,142 | 168 / 1,793 | 分别增加 102、651，不能与前三类相加 |
| 只比同页字符串多重集 | 5,805 | 8,041，增加 2,236 | 忽略方向和位置 |
| 只比 5 px 内位置 | 3,615 | 5,080，增加 1,465 | 忽略内容和方向，此项与同串判断各自配对 |
| 同文同向但偏移 / 同文异向 | 2,154 / 38 | 3,014 / 38 | 宽松半径为 1.5 倍字高，限制在 12–80 px |
| 同向同位置但异文 / 其他邻近差异 | 845 / 668 | 1,108 / 931 | 先扣除严格命中，再按次序互斥配对 |
| 未配到原生文字 | 37,550 | 34,962，减少 2,588 | 与严格、偏移、异向、异文和其他差异合计 44,024 |
| 未配对中无框 / 有框无同串 / 已有同串 | 19,732 / 8,125 / 9,693 | 17,505 / 7,966 / 9,491 | 按 OCR 框外扩 5 px 检查锚点，同一读数可邻近多个锚点 |
| DXF 汇总墨迹 F1 / 线段命中 | 93.32% / 35,934 | 93.34% / 35,934 | 4,237 条引线保持连续，未新增独立实图网表 |
| 同 8 页实印严格命中 | P3.8 为 619 | 973，增加 354 | 本轮排版前后均为 973，不能把增量归给排版 |
| 本轮 8 页平均打印 F1 | 试改前 69.692% | 69.959%，+0.267 个百分点 | 上版最终 69.956%，本轮 415 项保留 411、回滚 4 |

**云端增量有多大**　单行窗口经裁切、旋转、三倍放大后独立送检。首版出现裁片越界，25 次旧请求全部隔离，改为逐步物化图像。新版对 38 个此前未发送的页面各试一行，37 个完整返回、28 个可作行证据、10 个与本机一致。保留 P3.8 版式佐证，只关闭新增单行外部证据，原生文字减少 5 条，严格命中少 1 条。主要增益来自本机识别范围扩大。50 页没有通过改字门槛的自动内容替换。

**字体与负例**　50 页中 2,220 处选用宋体、832 处 Simplex SHX、42 处 ISO 工程字体。P1 只有图纸级字体声明，不能据此算逐条字体正确率。四种字体的合成试验首选正确 119/144，其中 ISO 仅 15/36，Simplex 的样例与识别共用轮廓。在提供正确备选的条件下，黑体注入错误恢复 34/36，反向错误备选接受 0/36。

**交付边界和下一步**　8 页实机回读 195,402 个顶层实体及 2,334 条文字，含 357 条非默认样式。两处局部模型复核仍报文字差异。另一次原始 PNG 真实 Agent 测试选三行、两次新调用和一次缓存命中，两条可用结果均与本机冲突。复开 6,161 个实体、保留 26 项排版修正，模型报告 10,746 tokens，未通过视觉验收。下一步应追查 9,491 个已有同串的未配对参考、17,505 个无框目标与 3,014 个锚点偏移。未配对预测另有 3,993 条，参考不完整，不能统算误绘。

源码 [sheet_specialist.py](../../../cader-mcp/src/cader_mcp/sheet_specialist.py) · [sheet_decision.py](../../../cader-mcp/src/cader_mcp/sheet_decision.py) · [sheet_diagnostics.py](../../../cader-mcp/src/cader_mcp/sheet_diagnostics.py) · [sheet_font_check.py](../../../cader-mcp/src/cader_mcp/sheet_font_check.py) · [SKILL.md](../../../configs/skills/text-recovery/SKILL.md)

文件 `.cader/runs/p39-20261223/index.html`、`.cader/runs/p39-20261223/diagnose38.json`、`.cader/runs/p39-20261223/diagnose39.json`、`.cader/runs/p39-20261223/agent.log`、`.cader/runs/p39-20261223/ablation.json`、`.cader/runs/p39-20261223/fontcheck.json`、`.cader/runs/p39-20261223/sample.json`、`.cader/runs/p39-20261223/final/review.json`、`.cader/runs/p39-20261223/P39-DXF.zip`、`.cader/runs/p39-20261223/P39-DWG.zip`
