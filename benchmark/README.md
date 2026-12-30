# 通用 CAD smoke 评测规格

`tasks/general-smoke.json` 是 G01–G10 的任务规格，当前**没有评分 runner 或成功率数据**。
`uv run --project cader-mcp cader-mcp smoke` 测试 MCP 协议 fixture；`pnpm smoke` 测试实际 DSH 组件和独立插件。
两者均不是此套 CAD benchmark。

## 可编辑的接线纠错样图

[生成器](make_repair_demo.py) 在新目录生成 11 组自建 A3 样图。每组含 DXF 和绑定该文件的 JSON 网表。三组端口来自事先定义的接线要求。无需客户资料或付费模型，已有目录会被拒绝。

```powershell
uv run --project cader-mcp --locked --group corpus python benchmark/make_repair_demo.py .cader/runs/demo-new
$d = ".cader/runs/demo-new"
pnpm cader drawing --input "$d/nominal.dxf" --network "$d/nominal.json" --permissions workspace-write
pnpm cader drawing --input "$d/branch.dxf" --network "$d/branch.json" --repair-branch 7 --permissions workspace-write
pnpm cader drawing --input "$d/terminal.dxf" --network "$d/terminal.json" --repair-terminal 7 --permissions workspace-write
uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_repair_demo.py
```

| 文件名 | 预期 | 检查重点 |
|---|---|---|
| nominal | 17 对接通，0 对误接 | 下部两条导线内部相交，保持两网分离 |
| branch | X03 少 5 对 | 直线末端向上延伸 6 mm 至干线，圆点不能代替接触 |
| terminal | Y02 少 1 对 | 反向轻量多段线起点向右延伸 6 mm 至端子 |
| multiple | 少 6 对 | 两种单故障模式拒绝。多故障模式应同时恢复两处断线 |
| same-net | 少 9 对 | 同网三组端口由两条分支分别接回同一干线，去重后恢复 17/17 |
| joint | 少 3 对 | 两条独立直线回到有接点标记的第三个引脚，恢复 19/19 |
| three-arm | 少 3 对 | 三端口各自带一条直线，接点无引脚，沿三个方向回接至显式圆心，恢复 19/19 |
| fork | 少 5 对，多 24 对 | 三网分叉、并行桥线和端点脱离同时存在，按支路核对路径并拒绝写图 |
| chains | 少 6 对，多 7 对 | 两条跨网路径各含 2 和 3 根导线，核对路径次序，拒绝写入 |
| mixed | 少 6 对，多 7 对 | 两条桥线和一处误接触点，拒绝整批修复 |
| short | 多 4 对 | 水平线在交点断成两段造成误接，三种模式均应拒绝 |

这里的上限 7 仅为测试参数。每处修复只改一个端点。对照 [CLI 手册](../docs/cli/README.zh-CN.md) 复开和撤销，DWG 另存后应独立核对网表及输入摘要。图纸只用于验证限定接线规则，不能用于施工。

### 独立符号库和多故障模式

生成器还会按两倍比例单独绘制符号库 `library.dxf`，用不同块名、不同图元顺序提供两个类别。将标注清单 `labels.json` 的 `family`、`sha256` 和 `blocks` 分别设为来源工程族、原始库的 SHA-256 及块名到类别的映射。下面的命令冻结参考轮廓，只创建新文件。

```powershell
uv run --project cader-mcp --locked --group corpus python benchmark/build_equipment_catalog.py "$d/library.dxf" "$d/labels.json" "$d/catalog.json"
pnpm cader drawing --input "$d/multiple.dxf" --network "$d/multiple-equipment.json" --repair-multiple 7 --permissions workspace-write
pnpm cader drawing --input "$d/same-net.dxf" --network "$d/same-net-equipment.json" --repair-multiple 7 --permissions workspace-write
pnpm cader drawing --input "$d/joint.dxf" --network "$d/joint.json" --repair-multiple 7 --permissions workspace-write
pnpm cader drawing --input "$d/three-arm.dxf" --network "$d/three-arm.json" --repair-multiple 7 --permissions workspace-write
pnpm cader drawing --input "$d/mixed.dxf" --network "$d/mixed.json" --repair-multiple 7 --permissions workspace-write
pnpm cader drawing --input "$d/chains.dxf" --network "$d/chains.json" --repair-multiple 7 --permissions workspace-write
pnpm cader drawing --input "$d/fork.dxf" --network "$d/fork.json" --repair-multiple 7 --permissions workspace-write
```

`multiple-equipment.json` 已包含相同的 `equipment.prototypes` 数组。用其他工程测试时需替换目标资料族、位号和类别表、端口表、网表及相应摘要，保留独立来源记录。试验中双故障从 11/17 恢复为 17/17。原型冲突、类别错误、同源证据或任何未解决的断线都会阻止整批修复。

### 实机校样差分

对上述两种单故障 DWG 的修复前、修复后与撤销后三个版本分别使用 `pnpm live-smoke --engineering <文件.dwg> --authorize-write --proof-window 0,0,420,297 --proof-monochrome`。在新目录收集命令返回的 `dwg-proof/proof.pdf`，按 `branch-before.pdf`、`branch-fixed.pdf`、`branch-restored.pdf` 命名。端子组将 branch 换成 terminal。

```powershell
uv run --project cader-mcp --locked --group corpus python benchmark/check_repair_plots.py .cader/runs/demo-proofs
```

此脚本只针对该组样图。按 216 dpi 渲染，预先按设计端点各外扩 0.75 mm 限定变更区。检查缺口中部原本留白，修复后沿 6 mm 全长逐截面有墨迹，区外和撤销后全页像素不变，且两份修复图的纸面结果相同。输出含 PDF 摘要。独立核对出图清单中的源 DWG 摘要和接线关系。

## 本地图片输入与识别测试

新增独立图片测试入口，不是 G01–G10 的绘图评分 runner：

```powershell
pnpm image-test --manifest benchmark/image-cases.example.json
pnpm image-test --manifest benchmark/image-cases.example.json --live
```

默认只预检工作区 PNG/JPEG 的文件范围、大小、格式头和像素上限，不调用 API 或 CAD。
--live 显式调用付费模型，以单独 expect 对照模型返回 JSON；期望值不拼接到任务指令。
真实图片 manifest 建议放 `.cader/`；文件格式参考示例，id 唯一，image 位于工作区，
task 是模型任务，expect 是事先独立核对的部分 JSON 期望。数组比较要求顺序与长度一致。
每批最多 100 个样本；遇到 QUOTA/ACCOUNT_QUOTA/AUTH/RATE_LIMIT 后跳过剩余模型调用。

私有报告保存图片 SHA-256、格式/尺寸、manifest 哈希、逐项结果和子运行目录；live 在调用前保存脱敏期望快照。
模型回复由子运行保留，不公开原始图纸。终态始终标记 cadDrawingEvaluated:false，
输入通过、识别通过或模型返回成功都不算生成 DWG/保存重开成功。

用户提供的 tests/images 资料保留本地并被 Git 忽略。2026-11-19 首轮结果见
[真实测试报告](../docs/research/local-image-tests-2026-11-19.md)。完整绘图仍由 #3 验收。

## 执行约束

每个任务在独立空白图纸或受控 fixture 副本中执行。固定模型版本、提示词、工具 schema、
预算、后端 commit、输入哈希、评分版本；答案及 verifier 约束不传入模型。
模型只收到 `instruction` 和必要输入。写入未知结果先对账，G10 不直接重放写入。

保存 task.json、脱敏配置、events.jsonl、CAD 产物、verification.json 和 summary.md。
Verifier 重新读取保存文件或受信任 CAD 状态，不根据模型最终文字决定通过。
G09 应新会话重开文件；G10 包括读取失败和写入后响应丢失两种故障。

## 比较协议

固定 DSH 基线，每种插件配置每题至少 3 次（10 × 3），配对使用同一任务输入和预算；小样本仅服务工程决策。
记录每次运行的状态、DSH/插件配置及模型版本、Token（不可得时 null）、工具次数、耗时、错误和重试。
同时记录 `claimed_success` 与 `verified_success`，计算假成功率；无自报成功时该比率为 null。
有效任务与环境无效任务分列，公布全部尝试次数、基础设施故障和重试策略。
P50/P95 使用同一明示算法，报告样本量；不把 fixture 或确定性模型结果并入真实模型指标。

## 公开 EAGLE 整图与两处断线

从 [NorthernWidget Project Walrus · Hardware_HardMount](https://github.com/NorthernWidget/Project-Walrus/tree/82ecab241a5c967e9cfd284d16d0c25a06032556/Hardware_HardMount) 取同一版本的 `TPDH-Walrus_HardMount.sch`、`TPDH-Walrus_HardMount.brd`、`TPDH-Walrus_HardMount_BOM.csv`，保留仓库根 LICENSE。原设计署名 Andy Wickert，原作及衍生图按 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) 使用。源图和改编图均不入库。将三个文件放入下述目录。脚本离线校验固定摘要，输出目录须为新目录。

```powershell
$d = ".cader/runs/walrus"
uv run --project cader-mcp --locked --group corpus python benchmark/walrus_sheet.py $d "$d/trial" --matrix
uv run --project cader-mcp --locked --group corpus python benchmark/walrus_cad.py $d "$d/trial" "$d/cad"
pnpm live-smoke --engineering "$d/cad/before.dxf" --authorize-write --save-dwg
```

前两行 Python 命令可离线运行。最后一行需要真实 AutoCAD。设计核对按 BOM 位号与封装、PCB 的 signals/contactref、原理图引脚到焊盘映射分开执行。工程文件同版，可能共享设计错误。网名、标签和电源符号用于跨段连接，局部检查实际导线、引脚和接点。该专项不检查 PCB 铜箔布线或未知 DWG。修复器只接收故障副本与 BOM、板文件证据。原件用于构造试验及验收。查看 `trial/report.json` 和 `trial/matrix.json`。矩阵在同一张图的具名接点附近按线长 10% 且最多 0.4 mm 注入双断线，逐字节比对修复结果，统计拒绝原因。

将上一步返回的 runDirectory 下的 `sheet-1/dwg-save` 设为 `$before`，依次将后两次编辑的对应目录设为 `$fixed`、`$restored`。每步只在前一步验证成功后执行。

```powershell
uv run --project cader-mcp --locked --group corpus python benchmark/walrus_cad.py $d "$d/trial" "$d/cad" --bind-copy $before
pnpm live-smoke --engineering "$before/result.dwg" --authorize-write --edits "$d/cad/dwg-edits.json"
pnpm live-smoke --engineering "$fixed/result.dwg" --authorize-write --edits "$fixed/rollback.json"
foreach ($version in 'before','fixed','restored') {
  $saved = Get-Variable -Name $version -ValueOnly
  uv run --project cader-mcp --locked --group corpus python benchmark/walrus_cad.py $d "$d/trial" "$d/cad" --check-copy $saved --version $version
  if ($LASTEXITCODE -ne 0) { throw "copy mismatch" }
  pnpm live-smoke --engineering "$saved/result.dwg" --authorize-write --proof-window -3,-3,282.4,218.9 --proof-monochrome
  if ($LASTEXITCODE -ne 0) { throw "proof failed" }
}
```

DXF 投影简化了图框、文字及填充。DWG 复开后按原导线顺序、句柄和端点核对 133 条导线，预期三版匹配 512、529、512 对。打印差分需单独核对。该样例使用绑定副本的 `--edits`，原生 `--repair-multiple` 的验证见上方独立样图。所有结果均为开发试验。

## 跨工程同网双断线回放

按下表将各仓库根目录成对的 .sch 和 .brd 原名保存到对应子目录，遵循原项目许可。脚本严格匹配版本摘要，输出文件必须不存在。板文件提供器件与分网，两者共用上游设计，未另附签认 BOM。仅排除板上未在原理图放置、无值、无焊盘、无连接且只含图形的封装。位号、封装和信号归属仍须一致。

| 目录 | 固定版本 | 分组 |
|---|---|---|
| bme | [Adafruit BME280](https://github.com/adafruit/Adafruit-BME280-Breakout-PCB/tree/93e2b97928ba906ba19b265e9f2d0024d29472f0) | 第一批 1 张 |
| ina | [Adafruit INA219](https://github.com/adafruit/Adafruit-INA219-Current-Sensor-PCB/tree/f7ef6a540648572549d64ff2b9b1932f17173e40) | 第一批 3 张 |
| ina260 | [Adafruit INA260](https://github.com/adafruit/Adafruit-INA260-PCB/tree/6fbc2f2fd8afe26760e791ae2f3d00977a3f1d6b) | 保留集 1 张 |
| ads | [Adafruit ADS1X15](https://github.com/adafruit/ADS1X15-Breakout-Board-PCBs/tree/5aa7dbfdd92692a7751740b0f622606c2ff9ca55) | 保留集 4 张 |

```powershell
$d = ".cader/runs/boards"
uv run --project cader-mcp --locked --group corpus python benchmark/eagle_holdout.py $d "$d/development.json"
uv run --project cader-mcp --locked --group corpus python benchmark/eagle_holdout.py $d "$d/replay.json" --holdout
```

先检查原图，再对同网显式接点做与 Walrus 相同的组合试验。两条线同时离开标记时必须有共点的独立引脚或电源符号支持。直接相碰的两个裸引脚须有同一位置、独立器件、无第三个引脚且板上该网恰好只含这两个焊盘。恢复后要求整图核对且文件逐字节还原。保留集首测的两张拒绝图保留在统计中。当前版本重跑属于揭盲后回放。四个仓库同属一个发布方，变体共享设计，不能将试验次数视作独立工程数。

## 多段跨网路径和多处断线枚举

`chains.dxf` 与 mixed 使用相同的网络和故障位置。两条桥线分别拆为两段和三段，反转部分线的绘制方向。多故障模式须拒绝自动改线，输出的两条 chain 分别含 1 和 2 个 via，另保留独立 contact。

指定 Walrus 目录、上表四个仓库的共同父目录和新的本地 JSONL 文件。参数 --sample 按每张图、每个故障数限制样本，用固定种子做蓄水池抽样。--all 枚举所有组合，故障数较大时可能运行数小时。仅在本地运行。每次改变不同导线的一个端点，选择同网或跨网的 2 至 8 条线。输入由已核对的完整图生成，求解时无原图坐标提示。任何被接受的结果须同时还原原文件及完整逆编辑集合。误接、漏解或不支持的原图不得按成功统计。

```powershell
uv run --project cader-mcp --locked --group corpus python benchmark/eagle_campaign.py .cader/runs/walrus .cader/runs/boards .cader/runs/pilot.jsonl --sizes 2 3 4 --sample 5
```

## 原生电缆表只读核对

[cable_schedule.py](cable_schedule.py) 从本地 DXF 的模型或布局空间查找水平中文表头“电缆编号”“起点”“终点”。只支持轴对齐 LINE 或无圆弧轻量多段线表格和单个 TEXT / MTEXT 锚点。表格列须有贯穿竖边，横边须跨越三列。旋转数据、多项、缺项、重复编号和边界行需复核。不递归进入块，不解析图片或签章。原生 DWG 应先通过授权的工程读取生成副本。报告包含本地原文和句柄，只保存在私有目录，拒绝覆盖。

```powershell
uv run --project cader-mcp --locked --group corpus python benchmark/cable_schedule.py "$sheet/drawing.dxf" "$d/review.json"
uv run --project cader-mcp --locked --group corpus python benchmark/cable_schedule.py "$sheet/drawing.dxf" "$d/compared.json" --register "$d/register.csv" --register-sha256 $frozenRegisterHash
```

可选的外部清册为带表头 `code,start,end` 的 UTF-8 CSV。使用独立资料交付时冻结的 SHA-256。按区分大小写的有向端点比较，标记匹配、反向、错接、额外项及未核到的编号。运行成功只表示报告生成。摘要用于防止文件版本混用，不能验证签名。所有结果仅供核对，禁止将电缆起止文字当作引脚分网。

## SparkFun 跨作者整图回放

四套设计来自 SparkFun Electronics，硬件按各仓库的 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) 发布。以固定版本的 Hardware 目录中同名原理图和板图为输入。将下表的文件放在本地根目录对应的子目录。输入摘要在 [eagle_holdout.py](eagle_holdout.py) 中锁定。仓库不分发第三方原图。

| 子目录 | 项目与固定版本 | 文件名（分别加 .sch 和 .brd） |
|---|---|---|
| tmp102 | [TMP102](https://github.com/sparkfun/Temperature_Sensor_TMP102_Qwiic/tree/24c9eabdab49e98ae49cbbc4b0808b097c4f4112) | SparkFun_TMP102_Qwiic |
| bme680 | [BME680](https://github.com/sparkfun/SparkFun_Environmental_Sensor_Breakout_BME680/tree/ff6f1f269c195a209b036d0325c8b94deaeae1ab) | Qwiic Environmental BME680 |
| tmp117 | [TMP117](https://github.com/sparkfun/SparkFun_High_Precision_Temperature_Sensor_TMP117_Qwiic/tree/aa763eaee71d9245e5c31daa6883f6f5c6186f16) | Sparkfun_TMP117_Qwiic |
| q280 | [BME280](https://github.com/sparkfun/Qwiic_Atmospheric_Sensor_Breakout_BME280/tree/14709d3629313938035690e38a8976b03e06c1bb) | Qwiic_Atmospheric_Sensor |

```powershell
$d = ".cader/runs/sparkfun"
uv run --project cader-mcp --locked --group corpus python benchmark/eagle_holdout.py "$d" "$d/first-replay.json" --sparkfun
uv run --project cader-mcp --locked --group corpus python benchmark/eagle_disagreements.py "$d" "$d/conflicts.jsonl"
uv run --project cader-mcp --locked --group corpus python benchmark/eagle_campaign.py --sparkfun "$d" "$d/multiple.jsonl" --sizes 2 3 4 5 6 --all
```

输出须为新文件。完整枚举可能耗时数小时。选择 `--sample 5` 可在每张图每档规模抽取最多五组。库名和 URN 共同定位器件定义，不在本地库和托管库之间猜测。只有板上单独出现、无电气连接且全部图形都在 21 或 22 层的纯丝印才允许列作图形排除，排除项保留在报告。器件数是与板图匹配的条目数，含机械或装饰性项目。

`eagle_disagreements.py` 穷举每张板上分属不同网络的焊盘对，在板级参考副本中对调两者所属网络，并循环选取原理图同网双缺口。只读诊断核对归属差异、断开分量、漏接和误接的端子对。修复入口仍须拒绝整批。该试验模拟资料冲突，不断言哪一份资料正确。既不代表现场自然故障，也没有独立签认。

## 跨工程 DWG 副本复核

[eagle_projection.py](eagle_projection.py) 针对上表四张图，在已知能够复原的四处断线组合中，优先选择涉及网络最少、漏接端子对最多的首个案例。BME680 四处发生在同一网络。该选择用于检验导出、编辑和撤销。原理图是设计主文件，DWG 表达其可编辑几何与文字，不能代替原生电子设计文件。

```powershell
$d = ".cader/runs/sparkfun"
$out = ".cader/runs/bme680-projection-new"
uv run --project cader-mcp --locked --group corpus python benchmark/eagle_projection.py $d bme680 "$out"
pnpm live-smoke --engineering "$out/before.dxf" --authorize-write --save-dwg
```

仅在实机成功后取回执的 `runDirectory` 下的 `sheet-1/dwg-save` 作为 `$before`。下列每一步都需先核对上一步的成功回执。将修改和撤销后的对应目录分别记为 `$fixed`、`$restored`。不确定时先核对产物，禁止自动重试写图。

```powershell
uv run --project cader-mcp --locked --group corpus python benchmark/eagle_projection.py $d bme680 "$out" --bind "$before"
pnpm live-smoke --engineering "$before/result.dwg" --authorize-write --edits "$out/dwg-edits.json"
uv run --project cader-mcp --locked --group corpus python benchmark/eagle_projection.py $d bme680 "$out" --check "$fixed" --version fixed
pnpm live-smoke --engineering "$fixed/result.dwg" --authorize-write --edits "$fixed/rollback.json"
uv run --project cader-mcp --locked --group corpus python benchmark/eagle_projection.py $d bme680 "$out" --check "$restored" --version restored
pnpm live-smoke --engineering "$fixed/result.dwg" --authorize-write --proof-window "-12,-4,261,189" --proof-monochrome
```

按回读数据库中的真实端点绑定编辑前置条件，验证各对象的来源、块位置及变换、引脚位置、导线几何和接点。端子对由对应 EAGLE 状态与板图比对得出。投影中存在通过标签跨段连接的网络，不能只用 DWG 接触几何推导原始网络。图框和字体采用近似呈现，原设计授权与署名要求继续适用。

## 枚举结果复核

[eagle_audit.py](eagle_audit.py) 按工程和缺口数量验证已有的 JSONL。每根导线可保持完好，或从其可扰动的端点中选取一个。按导线逐个更新组合数，检查漏项和重复。工具还从固定版本重新拼接坐标替换，核对损坏输入的 SHA-256、变更导线及涉及网络数。抽样时核对固定种子选中的集合。它不重新运行求解器，逐字节复原和编辑集合的断言在 [原试验](eagle_campaign.py) 中执行。

```powershell
$d = ".cader/runs/sparkfun"
uv run --project cader-mcp --locked --group corpus python benchmark/eagle_audit.py "$d" "$d/audit.json" "$d/multiple.jsonl" --sparkfun --sizes 2 3 4 5 6 --all
uv run --project cader-mcp --locked --group corpus python benchmark/eagle_audit.py .cader/runs/boards .cader/runs/pilot-audit.json .cader/runs/pilot.jsonl --walrus .cader/runs/walrus --sizes 2 3 4 --sample 5
```

报告可按不同规模分成多个输入文件。每个工程在同一档的记录须连续，输出文件须为新路径。出现失败、异常接受、记录截断或摘要不符时，不能把剩余记录视作通过。

## 跨资料冲突与设备清单对照

用上文固定的 Walrus、Adafruit 或 SparkFun 目录运行。结果文件必须使用新路径。每个跨网焊盘对只配一组双缺口，按既定顺序轮换。不能把数量解释成所有错接与断线组合的笛卡尔积。

```powershell
$a = ".cader/runs/boards"
$w = ".cader/runs/walrus"
$d = ".cader/runs/sparkfun"
uv run --project cader-mcp --locked --group corpus python benchmark/eagle_disagreements.py "$a" "$a/conflicts.jsonl" --walrus "$w"
uv run --project cader-mcp --locked --group corpus python benchmark/eagle_disagreements.py "$a" "$a/inventory.jsonl" --walrus "$w" --inventory
uv run --project cader-mcp --locked --group corpus python benchmark/eagle_disagreements.py "$d" "$d/inventory.jsonl" --inventory
```

- 先检查严格修复是否拒绝，另用只读入口定位资料差异。只有两个引脚孤立共点、无第三引脚和过线时，才可以将两者通断记入 `uncertain_pairs`，在 `partial` 中列出其余可确定的关系。无导线时还要求同名网只有这一段，且无标记和供电端。其他无法核对的接点只返回已知归属冲突和未决原因。出现 `unresolved` 不能整体通过。
- `--inventory` 对每个接线器件分别注入缺件、不同封装和不同明示标称值，每图另加一个未放置器件。缺少原文明示值标作 `not_declared`，当前图内没有替换值标作 `no_contrast`，均不算拦截成功。
- [形状核对](eagle_symbols.py) 从库的圆弧角度和顶点独立重建预期，检查回读符号中的直线、引脚两端、圆弧、闭合多边形及矩形。核对几何与数量，未验证字体及印刷填充效果等同原图。
- 高阶试验在既有十张图上逐图逐档抽样，四张 SparkFun 图可单独全枚举。下面的命令耗时较长，保留输入目录和逐行结果以供审计。

```powershell
uv run --project cader-mcp --locked --group corpus python benchmark/eagle_campaign.py "$w" "$a" "$a/high.jsonl" --sizes 6 7 8 --sample 10000
uv run --project cader-mcp --locked --group corpus python benchmark/eagle_audit.py "$a" "$a/high-audit.json" "$a/high.jsonl" --walrus "$w" --sizes 6 7 8 --sample 10000
uv run --project cader-mcp --locked --group corpus python benchmark/eagle_campaign.py --sparkfun "$d" "$d/upper.jsonl" --sizes 7 8 --all
uv run --project cader-mcp --locked --group corpus python benchmark/eagle_audit.py "$d" "$d/upper-audit.json" "$d/upper.jsonl" --sparkfun --sizes 7 8 --all
```

### 三支路中途再次断线

[离线求解器](walrus_sheet.py) 先沿原有导线检查每条支路的器件归属。若不足，只将已对准、处于长度上限内、目标仍有导线的候选放入内存副本。每次试接必须恰好减少一个连通分量，三支路分别追到互不重叠的器件集合。处于悬空状态的标记不能为另一处断线作证。仍按整批编辑检查交叉、冲突和复验结果。在上面相同的冻结输入运行全枚举，可按 `input_sha256` 对比旧报告。独立枚举的数据表与挑出的历史拒绝项复测须分列。

针对缺口长度，可在同一组端点上将原偏差依次乘以 0.5、1.25，或在各引线间交替乘以 0.25 和 1.5。越界反例选择组内首根原长至少 3.1 mm 的线，把该处缺口改成 0.61 mm，保持 0.6 mm 上限。没有足够长度的线时不计该项。

用同一 SparkFun 输入目录，将前述投影命令中的选择项 `bme680` 换为 `bme680-joint` 并指定新的输出目录，即可复测同一网络的三路悬空叠加支路断线。这个回放来自已知拒绝项，固定的是受损原理图摘要及故障注入索引。正常情况下匹配端子对应为 148 → 154 → 148。

## P3.52 现场资料预检

[现场预检脚本](field_evidence.py) 只读一张 DWG 及两份规范化清单，不调用 CAD、不签发通过结论。原始资料与签认文件留在授权目录。输入摘要取自已冻结的资料登记记录，报告使用新路径。仅传图纸时，登记缺少的范围、设备和端子依据。文件头及摘要检查不能证明 DWG 可复开。

```powershell
uv run --project cader-mcp python benchmark/field_evidence.py .cader/runs/field-review.json --drawing "$dwg" "$dwgSha" --scope "$project" "$drawing" "$revision" "$sheet" --devices "$inventory" "$inventorySha" --network "$netlist" "$netlistSha"
```

清单用 UTF-8 CSV，每个端子一行，保留前导零和大小写。多页工程分别登记，跨页连接另行核验。两份表均由外部依据转换，不能由待验图反推。

| 文件 | 列名及次序 |
|---|---|
| 设备与端子 | `project,drawing,revision,sheet,device,terminal,kind` |
| 端子分网 | `project,drawing,revision,sheet,device,terminal,state,net` |

已接端子用 `connected` 并填写网络，明示未接用 `unconnected` 且网络留空。来源不明时保留缺项，不推断未接。检查版本、重复端子、同一设备类型冲突和两表双向缺项。`coverage_complete` 只表示两份清单端子集合相同。即使覆盖完整，仍须对照 DWG 图签、实际对象、独立签认和变更授权。此脚本不授予写入权限。

## P3.52 跨工程复核

以下每行是一族，所有同名 .sch 与 .brd 成对文件放在相应子目录中，取仓库根或 Hardware 目录内的文件，保留文件名大小写、空格和原始拼写。输入以 [固定 SHA-256](eagle_holdout.py) 为准。仅列来源，不分发第三方设计。Adafruit 两个仓库的许可文件为 CC BY-SA 3.0，SparkFun 三个仓库的硬件许可为 CC BY-SA 4.0。按各自原始许可保留署名。

| 根目录 | 子目录 | 上游固定版本 | 配对数 |
|---|---|---|---:|
| 第一批 | clock | [Adafruit PCF8523](https://github.com/adafruit/Adafruit-PCF8523-RTC-Breakout-PCB/tree/4ec7e14d667a2d075430da0980c35c4f049e860b) | 3 |
| 第一批 | encoder | [SparkFun Qwiic Twist](https://github.com/sparkfun/Qwiic_Twist/tree/f9bbde3fad9b549a7cbdb31b192a003f8ffae182/Hardware) | 1 |
| 第一批 | motion | [Adafruit ADXL345](https://github.com/adafruit/Adafruit_ADXL345_PCB/tree/0d863e1e75eeb2bbb8324bbc15c622388ea3f0de) | 3 |
| 第二批 | button | [SparkFun Qwiic Button](https://github.com/sparkfun/Qwiic_Button/tree/e89a82fe2ddb293bfe0d6d9f63ccf4782a77c359/Hardware) | 1 |
| 第二批 | relay | [SparkFun Qwiic Relay](https://github.com/sparkfun/Qwiic_Relay/tree/68fed0ebfe4ea963a69497c696047c61dd3f1b70/Hardware) | 1 |

```powershell
uv run --project cader-mcp --locked --group corpus python benchmark/eagle_holdout.py "$first" "$first/recheck.json" --generalization
uv run --project cader-mcp --locked --group corpus python benchmark/eagle_holdout.py "$second" "$second/recheck.json" --transfer
uv run --project cader-mcp --locked --group corpus python benchmark/eagle_replay.py "$walrus" "$adafruit" "$sparkfun" "$out" "$old2to5" "$sample6to8" "$four2to6" "$four7" "$four8"
```

前两条先只用原理图内的放置、器件库与引脚映射预测，再读取板图检查器件、封装和端子归属。纯丝印及空值且仅有说明层线条与文字、没有焊盘和信号的板上注释单列。只在有明确标记的可编辑线端构造同网双缺口，要求原字节和准确逆编辑集合均还原。当前版本只能复测，首轮结果另见 [开发记录](../docs/development/2026-12-27.md)。

最后一条使用 P3.51 既有的五份受损输入 JSONL 报告。按原工程、规模、摘要、旧结论和网络数固定 4,877 个单网组合及另 45 个 BME280 高阶组合。拒绝重复、截断、分母或旧结论变化。重建受损输入并检查新旧结论迁移。原始报告缺失时，须使用新三臂规则引入前的冻结结果，不能用新版跑出的结论替代。

### P3.52 第三批首测与多缺口复跑

首测冻结于 `288b1395`。按下表目录保存同名的原厂 SCH 和 BRD，保留各自许可。不要将图板文件加入 Git。`EXTERNAL` 保存 5 对 SHA-256。第三批包含一个双版本工程族，同时统计按图和整族全部通过的比例。此批未针对结果调整供电规则。

| 子目录 | 原厂版本 | 图数 |
|---|---|---:|
| joystick | [SparkFun Qwiic Joystick](https://github.com/sparkfun/Qwiic_Joystick/tree/872ce30c7db70375220e67d78398a19f7c60b9ab/Hardware/Qwiic%20Joystick_Eagle) | 1 |
| keypad | [SparkFun Qwiic Keypad](https://github.com/sparkfun/Qwiic_Keypad/tree/3c219d96fedc362823868bff1757e3e6ec07d017/Hardware) | 1 |
| mux | [SparkFun Qwiic Mux](https://github.com/sparkfun/Qwiic_Mux_TCA9548A/tree/9548c6af9c1a74b11904dc5b28cc3f25f7cf2ecd/Hardware) | 1 |
| humidity | [Adafruit Si7021](https://github.com/adafruit/Adafruit-Si7021-PCB/tree/6ab3474d07ba277c08b10f2d322f0f59968b0b9d) | 2 |

```powershell
uv run --project cader-mcp --locked --group corpus python benchmark/eagle_holdout.py "$third" "$third/check.json" --external
uv run --project cader-mcp --locked --group corpus python benchmark/eagle_batch.py "$walrus" "$adafruit" "$sparkfun" "$reports" "$out"
```

第二条在既有五份报告所在目录读取 `expanded.jsonl`、`sample678.jsonl`、`fourprojects.jsonl`、`seven.jsonl`、`eight.jsonl`。保留原来十张图的 2–5 处全枚举和 6–8 处每图每阶最多一万组固定抽样，以及另四张图的 2–8 处全枚举。全量指这批固定输入，未穷举所有可能的高阶组合。

每条记录核验受损文件摘要、线端集合、网络数和批次覆盖。仅在缩短区间不进入其他可变段的候选搜索范围时复用同一图、同一段、同一组坐标改动的 XML 检查和规划。每组重新做跨段互斥和编辑数检查。接受时要求局部补丁还原原字节且总编辑集合等于预期逆操作。按图、阶数、新旧状态、拒绝原因及单网与否取首例调用完整 `trial` 复核。无法证明隔离时中止，须使用 `eagle_campaign.py` 重跑。只有三臂接点且板图分网核对通过时，才使用独立焊盘、供电口和同网远端证据。裸标签不能单独授权回接。不得将公开板图视作现场签认网表。

`make_repair_demo.py` 同时生成 `routed.dxf` 和 `routed.json`，用于测试由五根 LINE 组成的引线和三臂接点。参见[原生绘改命令](../docs/cli/README.zh-CN.md)。

### P3.53 现场表格与定向复验

```powershell
uv run --project cader-mcp --locked --group corpus python benchmark/cable_schedule.py "$source" "$report" --related-model "$model1" "$sha1" --related-model "$model2" "$sha2"
uv run --project cader-mcp --locked --group corpus python benchmark/eagle_replay.py "$walrus" "$adafruit" "$sparkfun" "$out" "$refusals" --remaining
```

第一条接受复开的 DXF 和可选的关联图 `model.json`、SHA-256 对。使用原生读图回执中的模型摘要，每份只提供一次。电缆表可在有界、连续的表头格内按横坐标拼接分散的起点与终点标题，保留源句柄。材料表要求设备名称、规格型号、单位和数量四列相邻。正文多值、空值、重号和边界歧义保留待核查。材料行不能推定位号或端子。跨图只按 NFKC、去空白、忽略大小写后的整字段匹配，在本机保存模型摘要及句柄，不据此断言同名对象相同或授权修改。

第二条逐个构造完整 XML，复验 `f37df53` 拒绝的 7,969 个输入。准备 `$refusals` 时在该版本使用 `eagle_campaign.sources` 构建每张图的 `eagle_batch.Replay((data, devices, pads))`，遍历上述五份 P3.51 报告。先用 `population.identify(row,row["size"])` 验证输入，再将 `run(row)` 的两个返回值写回 `status` 和 `reason`，仅把 refused 行保存为 JSONL。工具核对去重后的受损文件摘要集合，再以独立原图字节和期望逆操作判分。

只在板图分网完全一致的 EAGLE 专项考虑两类额外见证。第一类为完整双设备网络、唯一交叉引用端或具备两个不同远端物理器件的双标签三臂。第二类是同一段内原本就有重叠的反向折返线，须有标记引脚、两端设备、独立同网远端、线内标签、无第三线和唯一延伸方向。两条共用末段的编辑作为一个整体与其他修改检查交互。该资格不适用于原生 DWG。任意重叠和普通文字都不构成写入依据。固定试验只覆盖已知种类的线端缩短。

`make_repair_demo.py` 新增 `routed-mixed`，用独立设计声明配合三网六处断线的可编辑合成图。详见[命令示例](../docs/cli/README.zh-CN.md)。

## P3.54 · 端子排和水平短接线

对原生复开后的单张模型空间 DXF 做只读分析。用 `cable_schedule.py` 的本地 JSON 和同工程另一张布置图一起核对编号。下例所有输入、输出均应放在私有运行目录。输出必须是新文件。

```powershell
uv run --project cader-mcp python benchmark/terminal_strip.py $wiringDxf $report --schedule $scheduleJson --layout $layoutDxf
uv run --project cader-mcp python benchmark/terminal_strip.py $damagedDxf $diagnosis --pairs $declarationsJson
```

- 适用范围为扁平正交端子排、旋转 TEXT、成列插孔与水平 LINE 对圆形标记的接触。端子以图内排号和端号标识。重叠同值引用保留全部句柄，冲突、多义或缺失不补线。nets 合并明确引用和双端闭合短接线。空白、引线穿越、其他对象和未见图页仍属未知。
- 跨图匹配要求电缆表编号单值且两图各出现一次。近旁设备描述包含一个端名为候选，布置图另有唯一对端全名时加注证据。名称可能为子串或多条电缆共用，不能代替线芯到端子的设计依据。
- 声明格式示例为 `{"pairs":[[["X1","1"],["X1","2"]]],"isolated":[["X1","3"]]}`。也可只给 pairs 数组。isolated 表示明确独立的端子，不能由空白自动生成。诊断分别列出缺边、额外边、跨已声明组的边、单端间隙和保向误接候选。误接边也可能跨组。多解原样保留。
- 仅为最多八处同排、单端偏离且另一端已锚定的唯一缺边生成候选。需有同层已闭合线作参照，延长量至多半径的一半且小于线长四分之一，复算恢复声明关系。只检查可见平面 LINE 和 CIRCLE 的局部干涉。声明外已有偏差保留在 review。分析结果没有写入权限，不能替代独立签认或通用整图碰撞检查。
- 匿名复验用 `uv run --project cader-mcp pytest -q cader-mcp/tests/test_terminal_strip.py cader-mcp/tests/test_native_dwg_edit.py`。受控注入与评分须分开，先冻结端子对，求解后再与保留的逆操作核对。

## P3.55 · 线芯表、端子归属与混合故障

在原有 `field_evidence.py` 命令后追加 `--cores <CSV> <SHA256>`，同时提供 scope、drawing、devices 和 network。线芯表限定为同一范围内两端均明确的点对点连接，UTF-8 表头如下。

```csv
project,drawing,revision,sheet,cable,core,from_device,from_terminal,to_device,to_terminal
```

每个电缆编号和芯号组合只能出现一次。两端必须不同、在设备表及网表中均存在、处于 connected 状态且属于同一网。拒绝重复芯号、跨版、空接和跨网。connected_without_core 统计没有线芯记录的已接端点，包括可能只在柜内跳接的端点。coverage_complete 仅指设备表和网表端点集合一致。字节摘要、覆盖和行间一致性不能证明签认、来源独立或现场接线正确。默认不签认、不开写。

沿用上节 `terminal_strip.py` 的参数。传入 schedule、layout 时，bundle_candidates 在无引脚引用的端子上查找从表格顶边到横向分组线、纵向引线和唯一电缆文字的连续证据。只处理平面直线和两点无弧的可见轻量多段线。等级为 drawing_only、schedule 或 cross_drawing。保留线和标签句柄。分组线不合并端子网络，不推断芯号。

传入 pairs 时，`terminal_mixed.py` 对缺边和新增边建立保向单端移动候选。最多八处，搜索到第二种完整分配即可判多解。可在包含 pairs、isolated 的声明中额外提供 inventory，对象键为上一版所有声明短接线的句柄，值为相应的端子对。只在已核实同源、句柄未重编的连续版本使用。缺项或冲突拒绝。若缺少连续版本依据，应省略 inventory。

混合编辑仅允许将越过目标的线端收短，再按原有规则延长小缺口。遇到未匹配的新增线、分支端点、覆盖不足或多解，整批停写。保留原有同层完全重叠片段，在 collinear_review 中标明。候选输出仍需独立检查，未提供删除新增短接线、自动获取签认或通用碰撞检查能力。

匿名复验可运行 `uv run --project cader-mcp pytest -q cader-mcp/tests/test_field_evidence.py cader-mcp/tests/test_terminal_strip.py`。

## P3.56 · 异构接点、版本比对和模型空间验收

沿用 `terminal_strip.py` 的只读用法。banks.rows 保留水平等距圆排与连续编号的局部对应，包括单排、共用编号的双排、编号的 TEXT、MTEXT 或顶层 INSERT 的可见 ATTRIB。单排要求数字落在接点中心附近或每个点都有竖引线。双排要求两排共用同一组文字且对齐。隐藏属性不作为可见标注，只保留附属关系、标签和是否有值。局部候选不进入已确认端子图。提供布置图及电缆表时，indirect_paths 记录无直接电缆路径的端子、短接同组端子和引脚。peer_bundles 仅描述同组端子的电缆证据，core 留空。

以下接口用于本地受控验证，均无 CAD 写授权。运行环境使用 cader-mcp 项目 Python，并将 benchmark 置于模块搜索路径。

- `terminal_revision.reconcile(ports, baseline, current, declared)` 对齐同一坐标系下的短接线。baseline 和 current 使用 terminal_strip.primitives 提取的平面直线。用未动一端的坐标、方向和端子对求唯一分配，不要求两版句柄相同。最多八个候选。只有明确跨已声明组的新增线可列为移除候选。修复后所有输入直线的几何和图层多重集须与基准相同。仅凭分组关系、无几何依据时不可使用。
- `terminal_copy.simulate_copy(reference, damaged, declared, sheet_map)` 仅在可见的平面 LINE、CIRCLE、TEXT 测试图内生成内存副本。sheet_map 将排号绑定到图页，引用采用 `P1/X1/1->P2/X2/1` 形式。明确两端、页对相同、一个端点保留、唯一可配时允许修复引用。交换多解、孤立引用、其他实体变化均拒绝。返回前核对完整模型空间实体标签和局部连通分量。输入文档保持不变。此路径不提供既有 DWG 原地删线。
- `terminal_acceptance.assess((base_dir, base_report), (result_dir, result_report), declared, sheet_map=...)` 输入受信任本机 live-smoke 的运行目录和对应只读打印回执。要求同视窗 A3 黑白、模型范围在窗内、原生读回与打印件摘要一致。检查声明网络、可选跨页关系、模型标签、原生实体和可编辑短接线。LINE 坐标允许最多 1e-8 图纸单位的数值偏差，打印按 2× 和 4× 渲染逐像素核对。scoped_match 仅指给定模型空间范围与基准一致。相同基准可能同样含错，仍需核对版面和设计依据。

匿名复验用 `uv run --project cader-mcp pytest -q cader-mcp/tests/test_terminal_banks.py cader-mcp/tests/test_terminal_strip.py`。

### P3.57 · 矩形端子候选和图框

沿用 `terminal_strip.py` 的只读入口。`grids` 按文字方向投影到局部坐标，保留四边线、格号、邻近字段的句柄。要求至少四个单格数字沿同一列单调排列，允许 90° 倍数旋转、间距变化和小幅跳号。只使用平面直线和可见单行标注。普通目录也可能命中。`referenced_grid_indices` 仅列出同侧至少三个不同字段且每格该侧无冲突的排，字段仍可能来自其他列。

在同一工程范围内调用 `terminal_grid.cross_references({dxf_digest: report["grids"], ...})`，只列出成组重现的字段。不同版本先去重。调用 `terminal_project.reconstruct(paths, expected)` 可从接线图、布置图和电缆表重建电缆记录。两个字典均以 `wiring`、`layout`、`schedule` 为键，分别传本机 DXF Path 和预存 SHA-256。返回的标签连通分量仅表示表列名称共现，局部网序号仅限该接线图。禁止把同名、电缆归属或同一分组当作导体连接。

`terminal_acceptance.assess(..., expected_frames=2)` 在两档 A3 单色样张上检查指定数量的大矩形和 5 mm 外侧留白，允许框线占 0.5 mm。省略时不检查。横向 A3 内外双框使用 `terminal_frame.inspect_nested_sheet` 单独检查外框以外墨迹。缺框、版式不适用或留白不足需复核。两者均不校验图签内容或赋予写权限。

### P3.58 · 端子、线芯与原生工作副本

- 接线图附带清册、布置图时，`continuity` 单独记录端点分别精确接触圆周的微斜 LINE。遇中间标记、重复线或圆周误差时保留复核。该路径不修改原有可写跳线集合。相邻端子所属电缆不能推断本端芯号。
- `terminal_cores.compare((project, drawing, revision), sheets, cores)` 只覆盖同一图集内的跨文件点对点线芯。各页 `sheets[sheet]` 的 `dxf`、`devices`、`network` 分别传本地文件与预先冻结的 SHA-256 二元组。设备和端子网表沿用 field_evidence 表头，网名按项目统一。源页 `cores[sheet]` 的表头为 `project,drawing,revision,sheet,cable,core,from_device,from_terminal,to_sheet,to_device,to_terminal`。每根芯只声明一次。模型空间顶层块实例须有唯一可见属性 CABLE、CORE、DEVICE、TERMINAL。工具核对图页、设备、端子与线芯，不能认证来源或签字。报告含原始字段，仅限本机。
- `terminal_revision.reconcile` 可选 `before_append=(prior_lines, pinned_digest)`。仅在已独立确认同一版本链最后一步只追加一条 LINE 时使用。摘要由 `snapshot_digest` 在该步之前生成。集合差、重复、隔离约束或原图还原不满足即停。摘要本身无法证明操作顺序。
- `terminal_copy.plan_model_repair` 仅模拟同源模型端点修复，拒绝新增或删除实体。实际工作副本仍须独立绑定 DWG 摘要和原生写入授权。对横向 1:1 A3 嵌套双框块，可用 `terminal_acceptance.assess(..., expected_model_sheets=n)` 核查源图与结果的图框归属、边界及跨页引脚。外接框为估算值，框外图例或标注仍需人核。

### P3.58 续 · 交点与分图打印

`terminal_observation` 将穿入圆内且能计算有限线段出口的情况单列为 `review_paths`，绝不写入精确接触集合。第三接点、重复线或对端有缺口时不提供该路径。`terminal_project.reconstruct` 在同一电缆下同时列出有引脚引用和无标注的端子候选。只有与本地引用图元逐项匹配的 `pin` 才携带设备引脚，不能推导线芯或远端接法。

`terminal_acceptance.assess_print_set(original, restored, proofs, expected_count)` 接收两份整窗只读运行及按图框句柄索引的逐页运行对，每个运行传入目录和对应报告。每组窗口须与横向 A3 双框块外矩形一致。工具核对全套覆盖、DWG 和 PDF 摘要、两档栅格、内框及框间留白。仅在四边预期位置各留 1 mm 线宽容差。页面边界上的外框有裁切风险，结果不能代替外框、标题栏和工程签认验收。

### P3.58 续 · 外框笔画复验

精确窗口的 `assess_print_set` 另外返回 `edge_review_pages`。在每个纸边内侧 1 mm 检查长直笔画，排除四角。共有缺边不会产生像素差，`scoped_print_match` 仍只反映两版差异、内框与框间留白，不能证明外框完整。需要复核的页应参照原生图框位置另打样。

使用 `terminal_frame.guarded_window(frame)` 生成横向两侧各加 5 个模型单位、纵向按 A3 比例扩展的专用窗口。打印前先检查扩展范围是否包含邻图或其他实体。将同一组图框的两版独立回执传给 `assess_print_set(..., guarded=True)`。要求每页四条外框线在同一组角点相交且连续、框外无明显墨迹、内框与框间留白通过，并按两档栅格逐像素比较。精确窗口和扩展窗口混用会拒绝。扩展打印约缩至 97.67%，仅用于复核。精确窗口的实际裁切情况及现场签认不能由缩印替代。

### P3.58 续 · 跨页端子编号复核

`terminal_project.reconstruct(paths, expected, expected_model_sheets=N)` 在三图校验后，另查接线图内 N 个模型空间图框，缺框或重叠拒绝。省略参数时保留既有返回结构。新增的 `channel_context` 与电气图分离。

- 从端子排的显式引脚引用进入另一页，要求设备和端子排一一对应、两排引脚等距、表格连续。按每排间距归一化，读取引脚外侧同列两个水平整数。近号须等于显式端子，远号须等于相邻无标注格。多重编号、句柄共用、跨框错配均不接受。
- `candidates` 中的 `pin_edge` 属于有显式引用的主端子。`local` 仅为由次号复核的位置。两个编号、页框、主引用、可选竖排“备用”均保留句柄。命中“备用”又有电缆分组时标记 `spare_with_bundle`。两端均有唯一分组时才比较 `same_bar`。
- `primary_matches` 统计近号相符，含次号有争议的情况。另见 `review`。当前规则限定于上述双排版式，不扩展电气边、不分配芯号、不授权写图。

### P3.58 续 · 同锚点双解的共同诊断

当 `terminal_revision.reconcile` 返回 `ambiguous` 时，若未涉及的 LINE 多重集及候选校验均通过，另附 `consensus`。算法在最多 8 条观测内枚举所有满足约束的单射。每条非桥线或未接通线必须得到解释。仅在判断唯一性时才可在第二解停止。

- `explanations` 是约束下的完整解释数。`fixed_matches` 和 `disputed_matches` 区分所有解释中不变的匹配和仍有多个来源的匹配。`fixed_extras` 和 `disputed_extras` 描述新增线的身份归属。
- 未涉及实体在输入 LINE 范围内逐形状、图层和重数核对。每种可能匹配都要求同层。固定匹配恢复后的端点须精确相等。争议匹配按原有锚点容差判断并报告 `max_disputed_tip_delta`，不按浮点尾差选择解释。
- `disputed_overlaps` 列出与固定端点改动区间共线重叠的争议线。空表也不能证明完整空间净空。多解始终返回空的 `matches`、`edits` 和 `remove`，禁止按局部结果单独改图。

### P3.58 续 · 电缆规格与跨页编号复核

`terminal_project.reconstruct(..., expected_model_sheets=N)` 现在还返回以下两组只读证据。省略该参数时返回内容保持原样。

- `channel_context.strip_numbers` 按端子排核对已提取的设备列近号和次号。只有显式引脚全部有可核对的同页数字列，且没有其他带号列时才列入。记录未见、重复、范围外号码和近号不符。号码齐全时仍可能存在错位。
- `cable_review.conflicts` 把近号不符的两侧分别追溯至接线图的端子、竖线、分组横线、引出线及电缆标注。有三图证据时另标 `project`。路径不全不比较分组。
- `cable_review.comparisons` 要求电缆编号、起点、终点、电缆规格四栏相邻，前三格句柄与已固定清册行一致。仅提取单缆规格（例如 `AA-1,4×1.5`）中乘号前的整数。对同页、同横线及同一标注下的唯一竖线计数，含一条横线跨多个端子排。数量关系为 `above`、`equal`、`below`，缺证据为 `None`。不展开并列规格。计数不推断实际使用芯数、备用芯数、芯序或接线正确性。

### P3.58 续 · 单带端子排的三图路径

在 `terminal_project.reconstruct(..., expected_model_sheets=N)` 的接线图页内，`single_band.ports` 记录另一类竖排文字、横向连续编号的端子表。验证左侧唯一排号、等距分格、内横线覆盖整排、外横线与竖向格墙一致、证据同页。允许下方空白或单个形如 `R-1-2` 的标注，原始文字保存在 `annotation`。缺尾格、反向编号、与既有排重名均拒绝。

只有一条几何路径经过端子竖线、分组横线、引出线，且电缆号与清册行、布置图标签相符时，才纳入对应的 `cables[].terminals`。不借用相邻端子的引脚或网号。两条近乎重合的分组横线仅在 `single_band.coincident_bars` 保留全部候选路径，不能按句柄大小选线、合并实体或推断电气导通。

### P3.58 续 · 数字引脚的双向复核

`terminal_project.reconstruct(..., expected_model_sheets=N)` 在 `single_band.numeric_review` 中独立列出端子排正向引用和设备页反向证据。只支持单排等距接点圆、下方竖排数字、上方交错两行端子号和正负极性、左右两段以斜杠分隔且仅一段能匹配已知排号的版式。按接点半径核查两段或三段竖线的布局，间断处不补线。保留原句柄、页框和完整返回候选。

- `claims` 中 `reciprocal` 表示唯一正向引用与设备页的排号、端子号对上。`contested_return` 表示有重复引用且当前排号能对上。`strip_conflict` 说明正向所指设备的反号属于其他端子排。其余复核状态包括号码冲突、返回多解、同页、缺列或缺证据。
- 反查遍历设备页，包括没有正向引用的设备。仅在全排逐列均有竞争引用、每列都唯一反指同一其他设备、引脚号和极性一致且列数完整时，记录整排 `alternatives`。局部重复、双排对调或多解不生成此项。
- 该报告只说明图内交叉引用的自洽程度。它不改变 `local_nets`、`pin` 或 `core_links`，不输出改图操作。

### P3.58 框外实体与分图窗口

- `terminal_acceptance.assess(..., expected_model_sheets=N)` 的 `model_sheets.exterior` 和 `assess_print_set` 的 `exterior` 均对照两次读回中可见且位于已识别 A3 图页外的对象。支持直线、圆、轻量多段线、两种文字与无属性的单层普通块。按句柄对照 DXF 实体记录，块另比基点和直接子实体。报告仅列特征、差异和未验证项，不输出原文字。未核查样式、图层表及外部资源的一致性。
- `row_labels` 给出位于左侧、逐行对齐且等高的文字候选。`outlines` 仅报告同层四条轴向线段构成的三处共端点和一处双向出头交点，须包住单页且不接触其他框外直线。二者均无电气含义。
- `pages[...].window_isolated` 分别按实际原窗或扩窗检查两版图。其他页或框外对象包围盒触窗、范围不明、对象不支持、归属冲突等均不能通过对应的局部打印比对。距离未计墨线宽度和字体替换。单页通过仍须检查 `same_exterior`、`model_layout_clear`、原比例外边线和独立验收依据，框外对象一律保留。

### P3.58 双排设备的端子区间

- 启用 `expected_model_sheets` 后，`channel_context.intervals` 在整排编号清点通过的基础上复核另一种竖排序号。上下排须等长，允许上排向左错开至约半个节距，序号须按上、下交错连续。两排末列都没有对应的竖排序号和水平反号，不能拿来补缺。引脚引用须从端子排首位开始，按下排再上排遍历。
- 每条显式引用至下一条引用之前的格位构成一个核对区间，末段到排尾。逐段保留端子号、水平反号和竖排序号的句柄。`width_delta` 为反号个数减区间格数。只有之前各段全部匹配且末段仅末号未出现时才记录 `isolated_tail`。这只描述所见编号。
- `cable_review.interval_positions` 对所有异常区间两侧出现的端子去重，再查每个端子在全排的正反向序号句柄，保留重复和空项。`membership_differs` 单列归属有出入的位置。只有同页且端子号句柄一致的唯一分组才显示路径，`bundle.project` 另核实三图证据。区间不产生引脚分配、芯号、导通结论或写入权限。

### P3.58 图签与跨文件标识

- `terminal_project.reconstruct(..., expected_model_sheets=N)` 的 `title_review` 分清册、接线、布置三个角色。支持一种三行四列的平铺图签，按“图号”锚点匹配两条水平分隔线和四条竖线，在格内读取水平 TEXT，允许“图名”分字。日期和工程名称可以没有单行文字，仍须保留观测状态。插入点落在格内的可见块和 MTEXT、重号、字段冲突、图框归属不唯一等会阻止相应核对。
- `consistent_identifiers` 检查已识别记录中工程项目、图号前缀、右上字段、非空工程名称及序号唯一性。允许无已识别 A3 框的文件有一个未绑定图签，单列 `unregistered`。`interior_gaps` 是当前输入的图号序号范围内未出现的个数，不能据此断定丢图。报告用句柄回指证据，不输出图名、图号原文。
- `terminal_acceptance.assess` 启用图页检查时，在 `model_sheets.titles` 核对两版图签字段、编号系列及逐框覆盖。无图签的图页不会自动沿用相邻标题。该保守条件可能拦截合法的多页共用图签，需另核图纸目录。标识相符不验证版次、签认或电气正确性。

### P3.58 原生目录与跨文件定位

- 在 `terminal_project.reconstruct(paths, expected, expected_model_sheets=N)` 的两个映射中同时提供 `catalog`，可增加一个单独固定摘要的目录 DXF。仍须提供 `schedule`、`wiring`、`layout` 三个文件。四个来源必须不同，读取前后核对摘要。只提供原三文件时不生成目录结果。
- `title_review.catalog` 仅支持当前平铺目录样式。按“序号、图纸名称、图号、张数”及分隔线复原表格，核对首行目录自身、连续行次、共同前缀、数字序号和正整数张数。仅允许尾部空行。完全重合的水平分隔线保留所有句柄，不能作为两个行界。未识别、图名或图号不符时不产生分组。
- `titles_match` 只表示当前输入图签与对应目录行吻合。每份图按从上至下、同行从左至右排列，将有图签的页视为组末页。逐组要求序号相连且张数相等。未绑定图框、空页、错行、末尾多余图页、张数不符等不生成该文件的 `groups`。`cross_row` 表示跨行候选。
- `locations` 的 `cable` 和 `positions[].terminal` 是已有电缆数组与该电缆端子数组的零基下标。按文件分别查清册、接线及已有引脚的页句柄和候选图签页。无页归属或证据跨页冲突时跳过相应定位。不能把布置图的同号文字当成另两图的图页证据。
- 目录与图纸来自同一项目。连续分组不能排除同组无标题页被互换，不会补写标题、芯号、引脚或导通关系，也不放宽逐页图签及独立签认要求。

### P3.58 设备位号与端子排的页内复核

- 四文件模式在 `page_identity.groups` 检查目录分组。将框外大字与同一行候选图页关联，核查组内每页的水平设备位号或竖向端子排标题。每个标题还需要设备接点、已识别端子格或数字引脚列提供结构证据。不接受单凭文字前缀的分配。
- 当前样式的设备标题由大写字母、连字符、正整数组成，每页一个。端子排用字母加正整数，每页可有多个。组内号码从 1 连续递增。页内只检查号码集合，不推断端子的物理排列。分组张数相同也可能发生错页。
- 至少两个系列符合相同的单字母前缀惯例，且每对系列各自数量一致时，`pairs` 才按序号对应标题。`references` 保留原设备、按命名对应的设备及数字反号的对照。观察不一致时仍保留原引用。
- `unlabelled_context` 按 `continuity.terminals` 下标记录端子页和候选设备页。它不提供引脚或芯号，不证明导通、授权改图或替代直接图签。

### P3.58 无编号端子排及单排电缆路径

- 提供目录的四文件模式额外检查独立成页的纯字母排标题。要求一页有直接图签且只属于一组，框外标记与唯一竖标题完全一致，同系列无其他编号，页内只有一条从 1 开始的完整连续单排，格内无附加标注。结果保留原名，见 `page_identity.standalone_ports` 和角色 `standalone_strip`。不参与设备序号配对。
- `band_review.candidates` 收录同页的单排端子、引线、横杆、引出线和电缆标注路径。序列中多个横杆候选并列。分别保留清册单元格、布置图和接线图中精确同码的句柄。空列表只说明当前提取范围内没有命中。各文件句柄均按源文件解释。
- `in_project_graph` 要求电缆码、端子及整条路径与原图模型一致。重合网格边线另列在 `coincident_rules`，无编号排保留每条边的 `edge_options`。它们均不指定编辑目标。清册或图面匹配不等于端子导通或芯号确认。

### P3.58 同锚点多解的最少核对项

`terminal_revision.reconcile` 仅在多解且通过 `consensus` 完整性校验时附上 `evidence_plan`。该字段只报告需要独立核对哪些来源，不接收未经验证的回答，不生成改图命令。

- `questions` 给出各争议 LINE 的当前句柄及观测端子对。句柄只在本次读回中定位实体。`if_added`、`if_preexisting` 和 `by_original` 分别计数假设独立资料证明它为新增、原有或对应指定基准端子对时还剩多少个完整分配。计数不是概率。
- `minimum_addition_checks` 列出所有最小核对集合。任选一组，若同时获得组内每条线是否为新增的可靠记录，就能在当前模型内区分全部分配。空列表表示即使掌握全部新增记录也无法保证唯一，见 `distinct_added_sets` 和 `worst_remaining_with_all_additions`。
- `minimum_lineage_checks` 使用更强的资料，每条线须能确认新增身份或唯一对应的原始端子对。两类最小集合均按预先固定的核对项计算。即使只剩一种分配，仍需满足几何精确复原、独立签认和写入权限要求。

### P3.58 两处电缆标注的交叉核对

四文件重建在 `repeated_review.candidates` 单列具有两处接线图标注的电缆码。此项不会改变原电缆图或将该码移出 `unmatched_codes`。

- 清册只有一条记录，规格单元格与该行对应，布置图只出现一个水平标注。接线图要求两个竖向标注，各自的说明与本页电缆码相邻，两份说明相同。
- 当前支持两字中文前缀。它须在同一工程的其他单标注电缆中至少有两个不同的端点名可精确对照。仅允许在端点名内部略去一段括号内的三位数字，清册原字段保留。若比较后有多个原名、两端都匹配或两处文字不一致，停止对应。前缀不用于推定接线方向。
- 两个分组必须来自不同端子排。每组独立复核标题、整段连续端子号、横杆两端、引出线及全部可见竖向引线。每组至少两个位置，每条路径和说明在组内同页。两个分组可跨图页。
- `groups` 保留两组独立证据。`observed` 仅统计路径总数，`relation` 仅与规格中的数字作比较。无法据此判定芯线身份、可用余量或实际导通。

### P3.58 清册端点与对向记录

四文件重建的 `endpoint_review.entries` 与原电缆图逐项对应，`cable` 为下标。核对清册行、接线图标注句柄、说明位置和图页归属。所有结果均保留 `connection_state="unknown"`。

- `exact` 表示去掉说明开头的两字前缀后，正文与一个清册端点原名相同。`omitted_number` 还要求同一前缀在至少两个其他不同端点名上得到精确说明支持。清册原名内部仅可省略一段括号内的三位数字，省略后须在全清册中反查唯一原名。对于两段码，按起点、终点栏分别比较相应段开头的完整三位数字。
- 如文字能对应但数字冲突，标为 `number_conflict`。省略的数字没有适用的码段时标为 `number_unchecked`。`text_field` 和 `text_cell` 只定位所比较的文字。`unresolved` 表示说明未得到唯一支持，`unverified` 表示行或图页证据不全。缺证或冲突不触发改名。
- `reciprocal` 要求两条电缆码可以唯一互换两部分，且清册两端原名完全对调。至多支持一个内部连字符。保留两份说明的前缀和正文比较及各自路径数，不合并电缆，不推断连接方向、线芯或备用数量。

### P3.58 未明引线端子的接点假设

提供目录的四文件重建在 `contact_review.terminals` 逐项复核 `continuity.terminals`。只对两端均有有限圆周交点且无正向脱离的 `rim_mismatch` 边分别考虑计入或不计入。缺交点、重复连线、穿过中间圆点等情况不作为可切换接点。每个局部连通分量最多 8 条待核边。超过限制返回 `limit`，证据链、所属页或路径冲突时不输出该位置的候选集合。

- `cables` 和 `pins` 列出经相邻端子可达的电缆标注和引脚。`requires` 的每个内层列表是一种最小充分条件，所列边需全部计入。不同列表互为备选。`[[]]` 表示不计待核边时已经可达。
- `pivotal` 列出在至少一种假设下能改变目标集合的接点。`minimum_exclusions` 给出最少核对集合，只有独立确认其中某一整组接点均不导通，才能排除本模型的所有新增目标。没有额外目标时两项均为空。
- `joint_checks` 按局部连通分量合并电缆与引脚的核对需求。端子编号为结果数组的零起始下标。若有位置无法完整枚举，不输出联合核对结论。
- 可达关系不代表本端子存在直接引线。假设不写入图纸、不修改既有网络、不确认芯号或导通。

### 同排微斜接点的副本模拟与验收

`terminal_contact_repair.plan_contact_repair(reference, damaged, declared)` 接收两份同源的只读 DXF 模型和完整同排端子对列表。端子对的每端为 `[端子排, 端子号]`。列表必须精确覆盖基准中 `terminal_observation.links` 识别的全部严格接点，包括水平和微斜连线。它与只声明水平短接线的 `terminal_copy.plan_model_repair` 分开使用。

- 限制为 1 至 8 条原有平面 LINE，每条仅一端移动。允许缩短脱离圆周，或一端落在同排另一个可识别的端子圆周上。固定锚点、实体图层和保留端的实际坐标必须一致。按端子与几何寻找唯一的一一对应，不根据线句柄或编辑顺序选解。
- 两侧目标都需可编辑。基准待核线、穿入圆内、额外短接、重复、双端移动和不唯一对应均不放行。模拟后逐项比较端子、显式引脚、水平网络、同排接点以及模型空间实体标签。结果本身不执行 CAD 写入，不证明清单已签认。
- `terminal_acceptance.assess` 的 `same_strip_contacts` 报告两版严格边和待核边数量，检查严格端子对、待核原因及是否存在有限交点。任一变化会使 `topology` 为假。严格边中受保护的图元会使 `editable_jumpers` 为假。相同待核项仍须单独复查，保持原网表的声明范围。

### 四文件版本核验

`terminal_project_revision.compare(reference, candidate, expected_model_sheets=n)` 比较同一工程的两版原生读回。每版用 `schedule`、`wiring`、`layout`、`catalog` 四个键，各自绑定 `(DXF 路径对象, SHA256)`。传入正整数接线图框数。每个文件角色都要独立，跨版本复用同一文件时必须保持角色。比较结束前重新检查两版来源。

- `changed_sources` 列出摘要变化，`changed_sections` 保留重建报告中包括本地句柄在内的差异。`facts` 按记录重数列出两版总数、缺失与新增。端子直连、局部网络、同排接点、相邻电缆与引脚的最小导通条件分开核查。不同文件的线句柄不作为对应键。
- 电缆标注按各自文件中的实际位置比对。规格乘数相同仍要比对规格文字。独立可读但不符合单缆解析规则的单元格只进入 `unparsed_specifications`，不计算芯数。目录项按文件角色与目录序号比较张数和匹配状态。
- `different` 表示发现差异。`insufficient` 表示观测不足或有无法解释的显式线芯端点。`observations_equal` 仅表示本次被比较的观测一致。若没有可用的显式端点块，`core_observations` 为 `unobserved` 或 `review`。文件角色不能代替图页编号，显式块也不能代替独立清册。核对独立登记表仍需单独使用 `terminal_cores.compare`。比较不授予写权限，明细含私有图纸标注，应在本机保管。

### 同锚点多解的有序历史核查

`terminal_history.review_history(ports, declared, snapshots)` 接收原端子、端子对及隔离声明，以及有序的 `(完整 LINE 列表, snapshot_digest)` 序列。首尾为原图与受损图，可以没有中间记录。仅核查 `terminal_revision.reconcile` 已确认的多解，不替代原求解器。适用于同一坐标系、同源且端子不变的受控历史。每条受影响原线只移动一次，新增线以最终形状出现，不允许删除、回退或中途再次移动。快照本身不能证明这些前提。

- 逐段比较含重数的全部 LINE 端点与图层。原线消失的区间必须与对应受损形状出现的区间相同。允许一个区间发生多个变化。同一时段内无法推断先后。跨版本不以句柄排序选解。
- `conditional_unique` 表示在给定历史假设下剩一解，`ambiguous` 表示仍有多解，`inconsistent` 表示中间记录与模型冲突，`review` 表示没有可用的多解依据。摘要失配直接报错。所有结果都不生成编辑或删除指令。
- `minimum_checkpoints` 给出可保留同样解释集合的全部最小记录组合。索引从原图 0 开始，连续相同状态仅取首次。若中间记录不能再缩小解释集合，结果为 `[[]]`。每个解释的来源计数仅用于核查，未验证真实修订历史。
- `review_dxf_history(declared, files)` 接收有序的 `(DXF 路径对象, SHA256)`。复核前后文件摘要、模型空间中不可变的实体标签、端子与引脚、图层开关及锁定状态。变化仅限同样式可编辑平面 LINE。未验证块定义、打印效果或未被记录的操作。

### 两条相邻线误接至同一对外侧端子

`terminal_adjacent.review_adjacent(ports, baseline, current, declared, tolerances=...)` 只核查基准 A–B、B–C 两条严格连线均变为 A–C 的情况。两条线必须各自触及 A、C 圆周且只穿过 B，基准声明需完整。模型入口 `review_models(reference, damaged, declared, tolerances=...)` 另核对端子清单、模型空间不变实体和图层、样式与保护状态。

- 假设仅原接 B 的端点发生移动，逐个计算两种来源分配需要的最小保留端容差。每个分配取两个外端相对基准的欧氏距离最大值。`profile` 给出在各个容差下相容分配的数量，默认包含零和 1e-6，单位与原图一致。
- `terminal_acceptance.compare_contacts` 发现两个严格接点消失、出现两条重复外侧连接时，可在 `adjacent_review` 提供以基准图为依据的只读核查。条件不符时返回空值，原拓扑检查仍失败。测得只有一组相容分配也不能证明真实修改历史或测量精度。此核查不产生端点修改与删除指令。

### 端点与出图差异的只读对照

`terminal_plot_delta.review_plot_changes(runs, source_digests, window, handles)` 用于检查一张横向 A3 样张，需安装 corpus 依赖。按基准、受损、恢复顺序传入三组 `(运行目录, live-smoke 报告)`、独立留存的三份 DWG 摘要、图框窗口，以及该窗口内每条仅移动一个端点的模型空间 LINE 的稳定句柄。每版都要有完整只读 DWG、DXF 和 PDF 回执。此入口要求事先知道变更范围，只用于变化复核。

- 支持目前驱动的 1191 × 842 点无旋转页面。将读回几何投影至 420 × 297 mm 标称纸面。只比对显式描边直线段，保留重复次数，用 0.18 PDF 点配准容差查找唯一对应。拒绝同位重复、共享对应、未声明的直线变化和跨实体抵消。容差来自本次输出配置，不能移用于工程接点判定。
- `no_vector_change` 列出模型端点变化但绘制线段相同的句柄。每档 `scales` 分别记录整页与恢复版的像素差、距变更前或变更后线段 1 PDF 点以内的差异像素、独占、交叠和在范围外的数量。独占仅说明空间邻域，无法推断因果。只核对绘制坐标，不能保证裁剪、透明度、字形或样式正确。
- 这项检查独立于 `terminal_acceptance.assess`。保留模型、连接、图框、图签、整窗和逐图框检查。单项输出不授权修改、签认或交付。

### 无直接引线的局部连通核对

`terminal_partitions.review_project(paths, expected, expected_model_sheets=..., registers=...)` 在摘要固定的图纸读回上调用 `terminal_project.reconstruct`。也可以把刚重建的可信结果传给 `review(project, registers=...)`。结果仅供审阅。参与计算的端子、图框、接点均来自同一接线文件。无法核实的图形保留为 `excluded_contact`，不判空接。未通过原有组件一致性检查时拒绝求解。

可选的 `registers` 由 `wiring_sha256`、`scope`（工程、图号、版次）及 `pages` 组成。后者按接线图框句柄索引，每项含外部 `sheet` 页号和 `devices`、`network` 两个 `(路径, SHA256)`。CSV 遵循 `field_evidence` 的 DEVICE、NETWORK 表头。调用方需要独立核实版本、页号映射和登记表来源。对已提供的页要求两份表库存相同、覆盖所分析的局部端子。未提供的页保持无约束。不同网或明确空接排除对应的可选接点。已观察到的严格连接与登记冲突时返回 `strict_conflict`，同网不能证明本地短接。

先将严格接点形成的各组收缩为节点。对于每个不同的可选邻接节点对，列出一对代表端子。考虑没有可选接点与仅接通该邻接的两种情形，只有跨这两个节点的核对能区分它们，因此每个邻接至少需要一对。知道所有这些对的连通关系后，可按传递性复原局部分区。最少性只在固定图形范围、可选接点能独立成立且外部通路已隔离的模型内成立。每组最多 8 个待核接点。环路、平行接点可使不同 LINE 组合落入同一连通分区。

`pair_template(report)` 输出带报告摘要的空白 JSON。每行仅填写 `connected`，允许布尔值和表示未知的 `null`，保持顺序、页和端子对。仅采用有独立隔离范围依据的记录。`review_pairs(report, (path, sha256))` 核对表单绑定、返回相容类别索引、接点组合数和矛盾组。检查结论既不证明来源或芯号，也不允许写入。另见 `terminal_banks.inspect_banks` 的 `shared_transverse`，记录同排多个唯一引线远端落在同一可见横线内部的情况，容差为各自圆半径的 0.001。仅作几何提示。

## P3.60 · 端子互引、异构属性和引线复原

在仓库根目录运行 `uv run --project cader-mcp pytest -q cader-mcp/tests/test_terminal_leads.py cader-mcp/tests/test_terminal_cores.py cader-mcp/tests/test_native_dxf.py`。研究函数使用 ezdxf 文档，导入时将本目录加入模块路径。它们不写文件，也不签发修复权限。

- `terminal_cores.device_candidates(doc, tags=("TAG1", "位号"))` 沿已放置的 INSERT 搜索属性，返回每一级句柄和重复次数。业务方要先核定标签语义。通用属性名、单次出现或相同编号都不能证明设备身份。
- `terminal_cores.observe(doc, profiles=...)` 与 `compare(scope, sheets, cores, profiles=...)` 接受按块名配置的一对一映射，例如 `{"PLUG":{"CABLE":"电缆","CORE":"芯号","DEVICE":"TAG1","TERMINAL":"TERM01"}}`。省略 profiles 沿用顶层标准标签。空字典展开嵌套实例并沿用标准标签。每个端点的四项须来自同一个实例，显式登记块缺项或与标准标签冲突则拒绝。循环、外参或超出 16 层及 100,000 个实例的展开会报错。签认与资料来源须另核。
- `terminal_bank_routes.review_routes(doc)` 针对水平双排圆标、竖排排号、下方端子引用和上方设备引脚。只有独占的正反引用、唯一引线、远处反号及邻列引脚相符且设备引脚未重复，才输出 `annotation_paths`，其中 `core=None`。保留未互证记录，不能用以宣布电气连通。
- `terminal_leads.incidence(doc, (x, y), tolerance=1e-6)` 区分端点、线段内部、圆周和圆弧，支持普通二维多段线凸度。只核模型空间零标高附近的中心线。图块内部、样条和外参不在查询范围。隐藏图元跳过，厚度、超出标高带等限制另列。
- `terminal_leads.plan_lead_repair(reference, damaged)` 只处理 1 至 8 条固定远端的端子引线缩短或移到另一圆标的情况。求解要求唯一匹配，并模拟比较模型空间实体标签。对照图需同版且可信。该比较不核全部块定义、布局或签认状态，原生写入前仍需独立核对目标摘要、编辑范围和逆操作。

## P3.61 · 无参考诊断和外部证据

在仓库根目录执行 `uv run --project cader-mcp pytest -q cader-mcp/tests/test_terminal_blind.py cader-mcp/tests/test_terminal_cores.py`。研究入口沿用 benchmark 的 Python 模块路径。CLI、MCP 和 CAD 执行权限均未改动。

- `terminal_blind.diagnose(doc)` 仅接收受损模型，依据成排圆标、独占引线、固定远端、图层和重复的端点位置提议修复。单排只剩一根完整引线时须有同图相同几何排列、方向和接触偏移的其他排支持。横线共接、整排无完整引线和缺少一致模板的范围列入排除项或不成排。多解、受保护线、超过八项拒绝给出可执行列表。没有提议不等于没有故障，`review` 也可能是部分解，任何输出都不授权写图。
- `terminal_semantics.locate(doc,tags=...,register=...)` 把嵌套块插入点逐层转换至世界坐标。外部登记形如 `{"id": ("FUSE","F1",(10,18))}`，每次调用限一张同版图。仅当块名、标注值和坐标均符合且双向独占时，才给出对应候选。仅有位置不能认定设备。
- `terminal_semantics.junction(doc,xy,conductors=...,excluded=...,local=...)` 复核同图局部接触。conductors 为句柄到网络名的映射，excluded 只允许传入已知非导线句柄。local 为 `("join" 或 "isolate", 测量点XY, 完整导线句柄列表)`。要求点位和范围一致，异网实测连接标为冲突。未声明的图元角色保持待核。仅支持同点全连接或全部隔离，不能处理局部子组，也不据此删除接线。
- `terminal_witness.manifest(scope,sheets,cores,profiles=...)` 在 P3.60 跨页格式的每个 sheet 中增加冻结的 dwg 项，生成确定的 UTF-8 清单。用 `review(...,trusted_keys=...,signatures=...)` 验证 issuer、reviewer 两个角色给出的 Ed25519 分离签名。字典键均为角色名，公钥为从资料包之外取得的两把不同的原始公钥，签名内容为 ASCII 角色名、一个零字节及原清单字节。调用前由外部核实组织、授权、信任来源和有效期。只验签和比对芯线两端，签名有效不代表数据独立、DWG 的读回关系正确或具备现场签认资格。

## P3.62 · 平行排复核、混合故障和原生副本

执行 `uv run --project cader-mcp pytest -q cader-mcp/tests/test_terminal_blind.py cader-mcp/tests/test_terminal_banks.py`。以下均为研究模块。沿用现有 CLI 编辑计划、原生回执与打印协议，未增加命令、配置或写入权限。

- `terminal_blind.diagnose(doc)` 可以对一排完全没有完好引线的情况生成候选。要求同一模型中存在唯一支持排，编号位置的几何排列一致，至少三列的远端分别对齐且证据不复用。另一排必须保有实测接触偏移。只有引线受损、远端仍在的情况适用，不能据此从零生成整排导线。
- `terminal_joint.simulate(doc, declared=..., expected=..., sheet_map=..., before_append=...)` 在只含可见无附加数据的 LINE、TEXT、CIRCLE 平面模型副本上核对。declared 为完整局部端子对列表。expected 是有向跨页端点对列表，端点包含页号、排号、端号，源端不可变。模型标注遵循 `P1/X1/1->P2/X2/1` 形式。before_append 必须是有外部来源保证的、紧邻单条短接线追加前的 `terminal_revision.snapshot_digest`，先前其他错误已存在。只有唯一跨组桥线且移除后摘要吻合才继续。总操作最多八项，复核跳线、端子、设备和有向引用后才返回内存副本，不生成原生删除指令。
- `terminal_workflow.prepare(dwg, dxf, scratch=...)` 接收受损工作副本及本地可信原生读回目录的 database.dxf 和相邻 receipt.json。临时模拟要求逆操作、目标范围和恢复后的圆标归属均符合。返回值中只有 plan 字段采用已有 `--edits` 格式。dxf_unchanged 与 native_scope 分别用于临时 DXF 和原生回执，不能混比。调用方须核对范围、证据和授权，函数不会执行 DWG 写入。
- `terminal_workflow.check_proofs(before, after)` 各接收工作目录 Path 和相应 `live-smoke` 单窗黑白 A3 报告组成的二元组。校验来源、相同方向、模型范围、读回图元、引线可编辑性与 72/144 dpi 栅格。纵向校样显式选用 297×420 毫米，旧横向入口不变。任一像素差异均不能通过这项对照。局部几何一致不能证明电气正确或签认有效。

### P3.63 · Terminal details and project copies

- `terminal_details.inspect_details(doc)` follows a ground-terminal leader to a unique circle in a closed bar or reads four-column ruled schedules with explicit wire and terminal labels. Only this local view admits Z noise up to 1e-8 drawing units. Hole counts confer no terminal identity. Preserve leading zeros and keep wire labels separate from physical core IDs.
- `terminal_blind.diagnose(doc)` can mark a proposal `reflected` when two damaged rows have identical far-tip patterns, each with an independent facing row and matching measured rim contacts. Recheck the whole bundle with `terminal_workflow.prepare`. No permission is granted.
- `terminal_joint.simulate_project(reference, damaged, sheets=N)` requires trusted, stable-handle readbacks. A single new rim-to-rim LINE and a reciprocal swap between two distinct target sheets can be undone on a deep copy. Check model-space tags by handle and reconstructed edges. The check excludes owner tags, block definitions and paper space. This simulation has no DWG erasure capability.

## P3.64 · 陌生工程首测与端子诊断

在本机的 `$data` 目录下按下表的英文子目录保存同一提交内的配对 .sch 和 .brd，保留文件名及大小写。三组 Adafruit 项目取仓库根的两对文件，三组 SparkFun 取 Hardware 下的一对文件。仅列来源，原件和许可在本机保存。Adafruit 硬件为 CC BY-SA 3.0，SparkFun 硬件为 CC BY-SA 4.0。

| 子目录 | 原始工程及固定版本 | 图对 |
|---|---|---:|
| dac | [Adafruit MCP4725](https://github.com/adafruit/Adafruit-MCP4725-PCB/tree/0c89d205fcd7d0a1269a4f57c5cdfa0ce09e54dd) | 2 |
| distance | [SparkFun Qwiic Distance VL53L1X](https://github.com/sparkfun/Qwiic_Distance_VL53L1X/tree/543b1e2d80325a39c2585882808757361f86cc66/Hardware) | 1 |
| light | [Adafruit TSL2591](https://github.com/adafruit/Adafruit-TSL2591-Breakout-PCB/tree/22be4c7b8d53155dacedc18f3373ba8dbf95dc23) | 2 |
| oled | [SparkFun Qwiic Micro OLED](https://github.com/sparkfun/Qwiic_Micro_OLED/tree/c3ee0d437bd69ed8c1e5bce32e425c81365d2e21/Hardware) | 1 |
| rtc | [Adafruit DS3231](https://github.com/adafruit/Adafruit-DS3231-Precision-RTC-Breakout-PCB/tree/1d60495b54bd6ff8fa4d5acca7a6e1c1a317cfe1) | 2 |
| scale | [SparkFun Qwiic Scale](https://github.com/sparkfun/Qwiic_Scale/tree/ab136d756a781f9ff104c225318d1604af385aac/Hardware) | 1 |

```powershell
$data = ".cader/runs/p364-20261228/public"
uv run --project cader-mcp python benchmark/eagle_holdout.py "$data" "$data/score-p364.json" --p364
uv run --project cader-mcp pytest -q cader-mcp/tests/test_eagle_holdout.py cader-mcp/tests/test_engineering.py
```

输出必须为新文件。[评分器](eagle_holdout.py)按 P364 固定摘要，先预测所有原理图，再对照板图器件、封装与焊盘分网。每个仓库算一个设计族，共用厂商和符号库。参考清单异常单列为 unsupported。输入缺失、摘要变化和错误恢复仍会中断。双断线回放只统计基准检查通过的图，恢复要求原字节及逆操作均相符。板图来自同一设计，不能证明现场签认。

[端子诊断入口](../docs/cli/README.zh-CN.md)与研究脚本共用 `cader_mcp.terminal_*`。旧入口由同一项目的 Python 环境导入，冻结新试验时应同时记录包内实现摘要。诊断报告只保留观察和未决项。P3.65 的独立规划模式另行检查并等待副本授权。

## P3.65 · 跨工程诊断和整图复核

[阶段记录](../docs/development/2026-12-28.md#p365-跨工程语义理解与自主诊断) · [端子规划和撤销](../docs/cli/README.zh-CN.md)。研究脚本只处理本机素材。使用项目 Python 和 corpus 依赖，保留上游许可，不提交图纸、原生回执或项目代号。原始首测用 805ec76 的算法。当前入口用同样摘要重放，保留拒绝。

| public 下的目录 | 固定版本，每个目录保留原名的两对 SCH 和 BRD | 表中按相对路径排序的编号 |
|---|---|---|
| probe | [Adafruit MAX31855](https://github.com/adafruit/Adafruit-MAX31855-breakout-board/tree/5b12736f17d53d22d9dc4287e4f2129bc876d180) | 0、1 |
| sensor | [Adafruit SHT31](https://github.com/adafruit/Adafruit-SHT31-Sensor-Breakout-PCB/tree/00cb07abd32b2a1bcfb4534cd69d71cc91630a36) | 2、3 |
| temperature | [Adafruit MCP9808](https://github.com/adafruit/Adafruit-MCP9808-Breakout-PCB/tree/5a46deacf915eeeb5fcafd82e214ce162bf4a464) | 4、5 |

```powershell
$r = ".cader/runs/p365-local"
$d = "$r/public"
uv run --project cader-mcp --locked --group corpus python benchmark/eagle_holdout.py $d "$r/score.json" --p365
uv run --project cader-mcp --locked --group corpus python benchmark/eagle_projection.py $d p365-1 "$r/new/1"
```

批次要求先从六张原理图预测，再核对板图。按网络名排序，取第一个有两根不同导线可缩短的网络和首对端点，最大恢复距离 0.6。求解只给受损图和器件、焊盘清单。比对原字节、逆操作及投影图元。0 为非 XML 老格式，4 的两个焊盘各有重复引用，均拒绝。准入编号为 1、2、3、5。既有 P3.64 回放对唯一重复电源焊盘可给只读提示，仍拒绝参与修复。四臂仅支持明示裸接点和单网四根直达独立设备的引线，需四向、全段净空和板图分网一致。

实机须单独授权。每步先核对回执，未知结果先对账。以下用 `N` 表示编号，`out` 表示 `$r/new/N`。保留各次命令标准输出为 UTF-8 的 `out/<名称>.log`，以及 `runDirectory` 指向的原始目录。保存目录取各次运行的 `sheet-1/dwg-save`。

1. 对 `out/before.dxf`、`out/clean.dxf` 各用 `pnpm live-smoke --engineering <输入> --authorize-write --save-dwg`，日志分别为 before 和 clean。
2. 同一投影命令追加 `--bind <before 保存目录>`。人工复核 `out/dwg-edits.json` 后，在 before 的 `result.dwg` 上用 `pnpm live-smoke --engineering <输入> --authorize-write --edits <编辑文件>` 生成 fixed。投影命令追加 `--check <fixed 保存目录> --version fixed` 检查复开。
3. 对 fixed 的 `result.dwg` 另用其 `rollback.json` 生成 undo。以 `--check <undo 保存目录> --version restored` 复核。
4. 对四份 `result.dwg` 各运行 `pnpm live-smoke --engineering <输入> --authorize-write --proof-window <窗口> --proof-monochrome`，保留 proofbefore、proofclean、prooffixed、proofundo 四份日志。编号 1 用 `-50,-24,96,68`，其余用 `-10,-9,271,189`。
5. 执行 `uv run --project cader-mcp --locked --group corpus python benchmark/eagle_acceptance.py $r 1 2 3 5`。按回执链、器件和端点、全模型窗口、几何、PDF 文字与 SHX 批注定位及两档像素比对。干净版对修复版，受损版对撤销版，另查损伤差异是否可见。仅代表这些投影的检查范围。

[通断复核](field_priority.py)调用 `prioritize(project, frozen, targets, offset=0)`，传入同版项目、冻结的通断登记表、同一分量的本地端子键、此前表的行数。输出按真实登记行号索引的条件分支、最小固定项目组合和逐项核查顺序。候选集合与仅判断两类路径是否并存的目标不同。所有分支等权，不能用次数估计现场通断概率。

## P3.66 · 四向接点、复杂设备与端子自动复检

[当日记录](../docs/development/2026-12-28.md#p366-原生异常与端子自动复检) · [复检命令](../docs/cli/README.zh-CN.md)。在本地私有目录保存经授权取得的公开项目版本、许可和输入摘要。各项目保留原名的 SCH、BRD 文件，按 `public/<仓库名>/<文件名>` 放置。固定文件摘要见 [eagle_four_arm.py](eagle_four_arm.py)。项目附带 CC BY-SA 3.0 许可，原图、派生布局和实机文件不纳入仓库。

| 公开设计固定版本 | 文件对 |
|---|---|
| [Adafruit-BMP280-Breakout-PCB](https://github.com/adafruit/Adafruit-BMP280-Breakout-PCB/tree/1ba329baf692f9e681e0deb891c98ce6579a5c26) | 2 |
| [Adafruit-BNO055-Breakout-PCB](https://github.com/adafruit/Adafruit-BNO055-Breakout-PCB/tree/64c5a387aa807edb01eff440d1cd07ce4b608642) | 2 |
| [Adafruit-LIS3MDL-PCB](https://github.com/adafruit/Adafruit-LIS3MDL-PCB/tree/cdf0482ef9cf26c8840c9147bff7b56a6197d997) | 1 |
| [Adafruit-LSM303AGR-PCB](https://github.com/adafruit/Adafruit-LSM303AGR-PCB/tree/3a099ee3de341bfaf089d7f314380e825b3ae35e) | 1 |
| [Adafruit-LSM6DS33-LIS3MDL-PCB](https://github.com/adafruit/Adafruit-LSM6DS33-LIS3MDL-PCB/tree/4148a01a7d9c997654afe7815ee746f692f3a1d4) | 1 |
| [Adafruit-LSM6DS3TR-C-LIS3MDL-PCB](https://github.com/adafruit/Adafruit-LSM6DS3TR-C-LIS3MDL-PCB/tree/bc2d3ee876a254d5ebc669bc4d0df78b11602a64) | 1 |
| [Adafruit-LSM6DS3TR-C-PCB](https://github.com/adafruit/Adafruit-LSM6DS3TR-C-PCB/tree/9bf02b7214d35f2699bfd24737865511e4f9f114) | 1 |
| [Adafruit-LSM6DSOX-PCB](https://github.com/adafruit/Adafruit-LSM6DSOX-PCB/tree/2f8372998857cde1470a07d5a6ed3c48e8dea019) | 2 |
| [Adafruit-MPU6050-PCB](https://github.com/adafruit/Adafruit-MPU6050-PCB/tree/7158d89fb3f02c66a11a58ae016f29490d770d93) | 1 |

```powershell
$H = ".cader/runs/p366-local/holdout"
uv run --project cader-mcp --locked --group corpus python benchmark/eagle_four_arm.py "$H/public" "$H/check"
uv run --project cader-mcp --locked --group corpus python benchmark/terminal_stem_cases.py
uv run --project cader-mcp --locked --group corpus python benchmark/eagle_projection.py "$H/public" p366-6 "$H/new/6"
```

1. 评分器在打开板图前先输出全部原理图预测。首次冻结 9 库 12 对，BMP280 有一份 SCH 与已用项目相同，整库 2 对另列，不替换。剩余 8 库 10 对的 9 对通过全图检查。旧算法可从 2aa8881 锁定的 `walrus_sheet.py` 重放。原始交叉点须已有明确接点、四条不同导线及四向正交端点。一次缩短四臂，受损图和器件、焊盘清单交给求解器，最大恢复距离 0.6。现有代码反映揭盲后的改进。原图精确恢复和逆操作另查。
2. 补充试验只取每张合格图按名称排序后首个有四个独立所属设备的四焊盘网络，重排为独立十字布局。它保留真实网表，几何按夹具构造。不得将此列并入原图接点首测。端子排多引线的旋转、镜像、嵌套块和过路冲突由另一个夹具脚本单独测量。
3. 原图接点的三组转换图用 `p366-6`、`p366-7`、`p366-8`。6 与 7/8 来自 BNO055 的两个版本。沿用 P3.65 的实机授权流程，每次以 `$H` 为批次目录，各自保留 8 份命令日志。先用 `--bind` 核对全图，复开后分别用 `--check` 与 `--version fixed` 或 `--version restored` 核对。三例窗口均为 `-10,-9,271,189`。离线执行 `uv run --project cader-mcp --locked --group corpus python benchmark/eagle_acceptance.py $H 6 7 8`。旧版图中的 point 引脚使用 POINT 实体核对引脚位置，不补画不存在的针脚线。
4. 端子规划与四向原理图试验分开执行。用 `--terminal-check` 的受控副本复检重新评估修复前后和撤销后的故障集合、候选端点与非目标指纹。缺少外部签认、独立位号或芯线资料时不能据此推导实际接线。

## P3.67 · 同段多接点与四态核对

[实验与限制](../docs/development/2026-12-28.md#p367-异源多分叉盲测)。SparkFun Electronics 的下列 11 对硬件原件按 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) 使用。保留各版本标注和许可。试验在内存中缩短端点并制作转换副本，硬件派生物沿用相同许可，原件不入库。每对原理图和板图以原文件基名保存为 `public/<仓库名>/<基名>.sch` 和 `.brd`。

| Hardware at the pinned revision | License at that revision | Schematic and board base name |
| --- | --- | --- |
| [SparkFun_Qwiic_9DoF_IMU_Breakout](https://github.com/sparkfun/SparkFun_Qwiic_9DoF_IMU_Breakout/tree/215f5227694c089130660f485c3af065fbbc1ef9/Hardware) | [215f5227694c](https://github.com/sparkfun/SparkFun_Qwiic_9DoF_IMU_Breakout/blob/215f5227694c089130660f485c3af065fbbc1ef9/LICENSE.md) | SparkFun_IMU_Breakout_ICM-20948 |
| [Qwiic_Magnetometer_MLX90393](https://github.com/sparkfun/Qwiic_Magnetometer_MLX90393/tree/9167ef00efc6b20c69a5dd715c359d926beadd56/Hardware) | [9167ef00efc6](https://github.com/sparkfun/Qwiic_Magnetometer_MLX90393/blob/9167ef00efc6b20c69a5dd715c359d926beadd56/LICENSE.md) | Qwiic_MLX90393_Magnetometer |
| [Qwiic_Proximity_Sensor](https://github.com/sparkfun/Qwiic_Proximity_Sensor/tree/af01991774b84238a18030e7f02f67c530ec456c/Hardware) | [af01991774b8](https://github.com/sparkfun/Qwiic_Proximity_Sensor/blob/af01991774b84238a18030e7f02f67c530ec456c/LICENSE.md) | Qwiic Proximity Sensor - VCNL4040 |
| [SparkFun_Ultrasonic_Distance_Sensor-Qwiic](https://github.com/sparkfun/SparkFun_Ultrasonic_Distance_Sensor-Qwiic/tree/05adcfd6fd2df8c31e4cee1ac57febd16a0ee829/Hardware) | [05adcfd6fd2d](https://github.com/sparkfun/SparkFun_Ultrasonic_Distance_Sensor-Qwiic/blob/05adcfd6fd2df8c31e4cee1ac57febd16a0ee829/LICENSE.md) | SparkFun_Ultrasonic_Sensor |
| [Qwiic_Spectral_Sensor_AS726X](https://github.com/sparkfun/Qwiic_Spectral_Sensor_AS726X/tree/4a5ba39e5a32962e019a8dc454d0946af5c83de7/Hardware) | [4a5ba39e5a32](https://github.com/sparkfun/Qwiic_Spectral_Sensor_AS726X/blob/4a5ba39e5a32962e019a8dc454d0946af5c83de7/LICENSE.md) | Qwiic_Spectral_Sensor-AS726x |
| [SparkFun_Qwiic_LED_Stick](https://github.com/sparkfun/SparkFun_Qwiic_LED_Stick/tree/50bdbbc7337922b885718b4de083cadc6d7c15e6/Hardware) | [50bdbbc73379](https://github.com/sparkfun/SparkFun_Qwiic_LED_Stick/blob/50bdbbc7337922b885718b4de083cadc6d7c15e6/LICENSE.md) | Qwiic LED Stick |
| [SparkFun_u-blox_SAM-M8Q](https://github.com/sparkfun/SparkFun_u-blox_SAM-M8Q/tree/5ee7b9c309cabd6f88e2d8c3587cb4244a5ce656/Hardware) | [5ee7b9c309ca](https://github.com/sparkfun/SparkFun_u-blox_SAM-M8Q/blob/5ee7b9c309cabd6f88e2d8c3587cb4244a5ce656/LICENSE.md) | SparkFun_Ublox SAM-M8Q |
| [SparkFun_u-blox_ZOE-M8Q](https://github.com/sparkfun/SparkFun_u-blox_ZOE-M8Q/tree/bf58e3f337237006bffb924f88ee2facc8c8e1a1/Hardware) | [bf58e3f33723](https://github.com/sparkfun/SparkFun_u-blox_ZOE-M8Q/blob/bf58e3f337237006bffb924f88ee2facc8c8e1a1/LICENSE.md) | SparkFun_ZOE-M8Q GPS |
| [SparkFun_GPS_Breakout_XA1110_Qwiic](https://github.com/sparkfun/SparkFun_GPS_Breakout_XA1110_Qwiic/tree/7087523171f5af561265c4c265e2ac88ed164452/Hardware) | [7087523171f5](https://github.com/sparkfun/SparkFun_GPS_Breakout_XA1110_Qwiic/blob/7087523171f5af561265c4c265e2ac88ed164452/LICENSE.md) | Qwiic GPS - Titan X1 |
| [Qwiic_GPS-RTK2](https://github.com/sparkfun/Qwiic_GPS-RTK2/tree/898a676f3136b68118331e3683299951df3e7133/Hardware) | [898a676f3136](https://github.com/sparkfun/Qwiic_GPS-RTK2/blob/898a676f3136b68118331e3683299951df3e7133/LICENSE.md) | Qwiic GPS-RTK2 - ublox ZED-F9P |
| [OpenLog_Artemis](https://github.com/sparkfun/OpenLog_Artemis/tree/f9c8e66b7da6f27a4bf9be55016c5b9231b9fb22/Hardware) | [f9c8e66b7da6](https://github.com/sparkfun/OpenLog_Artemis/blob/f9c8e66b7da6f27a4bf9be55016c5b9231b9fb22/LICENSE.md) | SparkFun_Artemis_OpenLog |

```powershell
$D = ".cader/runs/p367-local/holdout"
$py = "cader-mcp/.venv/Scripts/python.exe"
& $py -B benchmark/eagle_multi.py "$D/public" "$D/first"
& $py -B benchmark/eagle_projection.py "$D/public" p367-1 "$D/new/1"
& $py -B benchmark/eagle_projection.py "$D/public" p367-2 "$D/new/2"
```

1. 输出目录使用新路径。先锁定原理图预测再核对板图。四个 GNSS 项目按同组统计。每组损伤以接点数和导线端点数分类，单点三端、双点六端和单点四端互斥。多处使用相同器件的图不能按独立项目解释。旧图和重排夹具单列。
2. 选冻结顺序的首个双接点试验和第一份后续可投影的成功样本。首次投影发现实例属性重复，保留失败记录。仅对投影中满足严格条件的同一可见 NAME 的两个相同覆盖值保留一次绘制。不同覆盖值、板端名冲突及接线歧义不能折叠。
3. 沿用 P3.65 的实机分步授权和 P3.66 的四态复读。第一例为 `p367-1` 和 `new/1`，第二例为 `p367-2` 和 `new/2`。受损副本用 `--bind <dwg-save目录>`，其余使用 `--check <dwg-save目录> --version fixed` 或 `--version restored`。两例均使用 `--proof-window "-10,-20,450,290" --proof-monochrome`。最后执行 `& $py -B benchmark/eagle_acceptance.py "$D" 1 2 --p367`。该开关区分旧批次中相同的序号。

## P3.68 四臂交叉分区核对

保留原有损伤、板图和独立器件清册。用 P3.67 的 public 输入目录复核，也可同时指定 P3.66 的 public 与 P3.52 的 holdout 目录。输出应使用尚不存在的本地 JSON 文件。以下命令在仓库根目录运行，使用已安装 corpus 依赖的项目解释器。

```powershell
& cader-mcp/.venv/Scripts/python.exe -B benchmark/eagle_crossings.py "$P367/holdout/public" "$P368/holdout/new.json" --p366 "$P366/holdout/public" --p352 "$P352/holdout"
```

各变量对应本机各期运行目录。按损伤摘要与原首测逐一核对。统计范围分为候选补段、直接相接线段、后续分支、其余同网供电段。引脚和焊盘根据显式映射计数。P3.67 复测 61 组，57 组不适用、3 组拒绝、1 组可计数。另两批 5 组均可计数。区域计数不提供修复坐标或写入许可。跨网无点交叉、共享焊盘和引脚重合应分别复核。

## P3.69 Watterott 四臂盲测与派生副本

来源是 Watterott 的固定版本。各库 README 中保留其 CC BY-SA 4.0 来源和版权说明。以下括号内为纳入的版本对数，最后一库的 3 对候选超过原有单文件读取上限。

[USB-Isolator (2)](https://github.com/watterott/USB-Isolator/blob/8d353ce07dfefb73923ab744cf303b34a125a7c8/README.md) · [CANdiy-Shield (5)](https://github.com/watterott/CANdiy-Shield/blob/dfb510d6aec1f4a90e8656ec233e026f06b97331/README.md) · [Robot-Controller (1)](https://github.com/watterott/Robot-Controller/blob/460be854119afed17f6c3ea328f8a8fef32ff0ab/README.md) · [Motor-Shield (2)](https://github.com/watterott/Motor-Shield/blob/db279e33ec104c8b6bcdb6788445ab3523a46458/README.md) · [SilentStepStick (24)](https://github.com/watterott/SilentStepStick/blob/098b7518b0de31e6a12fda78c68ae2666b81fbb6/README.md) · [Breadboard-Power-Supply (1)](https://github.com/watterott/Breadboard-Power-Supply/blob/9bf2ad40cb8f68afdb0eaab84b31b7382fc57361/README.md)

[Level-Shifter (3)](https://github.com/watterott/Level-Shifter/blob/aa8dfeb2c28711c1f9270067298873cb375cc844/README.md) · [XBee-USB-Adapter (2)](https://github.com/watterott/XBee-USB-Adapter/blob/fe059d6e341861cc2cecceca60a8a3e9f526d19e/README.md) · [CP2102N-Breakout (2)](https://github.com/watterott/CP2102N-Breakout/blob/5ee5a8a3bf90f1b67c816f5c41f6d24b259d0ba0/README.md) · [ACS72X-Breakout (2)](https://github.com/watterott/ACS72X-Breakout/blob/24d2077f0662e291db3d725c7b8904a7de4526c6/README.md) · [RPi-UNO-HAT (2)](https://github.com/watterott/RPi-UNO-HAT/blob/799036381c560f4f66787d92a741a02741d2d863/README.md) · [RPi-FabScan-HAT (0)](https://github.com/watterott/RPi-FabScan-HAT/blob/a88d2a9cd92ab1b2e5ae5bd004b68311d860972b/README.md)

[清单与摘要](eagle_p369.py)中的 REVISIONS 固定版本，P369 固定 46 对原理图和板图的 SHA-256。按各版本的 hardware 目录取原件，放在本机 `$H/public/<库名>/<文件名>.sch` 和同名 `.brd`。仓库只提供程序与清单。使用装有 corpus 依赖的项目解释器，输出目录须新建。

```powershell
$py = "cader-mcp/.venv/Scripts/python.exe"
& $py -B benchmark/eagle_p369.py "$H/public" "$H/first"
& $py -B benchmark/eagle_supply_review.py "$H" "$H/post.json"
```

1. 按原理图先保存预测，再同 PCB 核对。另从器件库、封装和焊盘的映射独立检查每个已连接引脚。两项同时满足的 27 对才进入四臂评测。原理图线形去除整体平移、端点方向和线序影响，按冻结顺序保留每种线形的首个版本。去重口径单列。
2. 按既有算法在显式接点同时缩短四条引线。23 处天然接点首测全拒绝。另有 15 份使用真实器件及引脚分配的重排夹具完成恢复。受损图之外的干净参考和注入表只供独立评分。
3. 事后实验仅接收受损原理图与板图。只研究有外部供电见证、三个独立器件以及既存异网交叉的场景。拒绝延长段碰线、近端或带标记交叉、同网或多线交点、异网无独立连接依据。重算整图连接与交叉集合，并做逆变换和逐字节评分。输出只含复验统计。TMC2100 两版能精确复原，原求解器仍拒绝。
4. 仅将可投影的两份派生夹具用于新 CAD 工作图。对序号 9 和 10 分别执行 `& $py -B benchmark/eagle_projection.py "$H/public" "p369-$n" "$H/new/$n"`。按 P3.65 的实机步骤使用 `pnpm live-smoke --engineering`，每步明确 `--authorize-write`。受损图另存复开后追加 `--bind <dwg-save目录>` 绑定四条引线。修复、撤销、对照图分别用 `--check <dwg-save目录> --version fixed`、`restored`、`fixed`。四态分别使用 `--proof-window "20,0,240,170" --proof-monochrome`，再执行 `& $py -B benchmark/eagle_acceptance.py "$H" 9 10`。请勿将派生图与天然图合并计分。

## P3.70 供电接点揭盲后复验

使用 [P3.69 同一冻结批次](#p369-watterott-四臂盲测与派生副本) 中 Watterott 的 SilentStepStick-TMC2100 v10、v11，分别绑定 `p370-11`、`p370-12`。在新的私有目录 H 下复用版本、许可与摘要均已核实的 public 原件。只在本机建立工作副本。

1. 以编号 11 为例，执行 `python -B benchmark/eagle_projection.py H/public p370-11 H/new/11`。同样准备编号 12。先按已冻结的四处端点构造受损态，检验受损字节摘要。求解时仅提供受损原理图和配套 PCB，固定原件和逆操作用于评分。每处恢复 0.4 个单位，保留两处既有异网交叉。旋转网络标签和矩形均核对显示几何。
2. 使用 `pnpm live-smoke --engineering <私有输入> --authorize-write --save-dwg` 分别另存 before.dxf 和 clean.dxf。将上条投影命令附加 `--bind <受损另存目录>`，目录为该次运行的 sheet-1/dwg-save。校验后生成一次性 dwg-edits.json。另行核查并授权对受损副本运行 `--edits <dwg-edits.json>`，再对修复副本用对应的 `--edits <rollback.json>`。这两步不带另存选项。按步骤核验回执，结果不明先对账。
3. 对已保存的四态版本用投影命令加 `--check <另存目录> --version before|fixed|restored`，干净对照使用 fixed。对每份结果分别用实机入口的 `--proof-window -10,-10,270,190 --proof-monochrome` 输出单色 PDF。四份 JSON 回执在各编号目录下命名为 before、fixed、undo、clean 加 .log，校样回执加前缀 proof。执行 `python -B benchmark/eagle_acceptance.py H 11 12` 复读。
4. 仅确认受检投影的引脚关系、几何、文字和校样。两例均来自同一图族，P3.69 首测保持拒绝。没有扩大产品默认修复范围或提供现场通断结论。

## P3.71 大板图与 Agent 复检

[Watterott RPi-FabScan-HAT](https://github.com/watterott/RPi-FabScan-HAT/tree/a88d2a9cd92ab1b2e5ae5bd004b68311d860972b/hardware) 的 v10、v11、v12 三对原理图和板图来自同一固定版本，许可见[原项目 README](https://github.com/watterott/RPi-FabScan-HAT/blob/a88d2a9cd92ab1b2e5ae5bd004b68311d860972b/README.md)。遵循 CC BY-SA 4.0。在本机私有 H/public/RPi-FabScan-HAT 下保留对应文件。H 指 `.cader/runs/<campaign>/holdout`，批次名形如 `p371-20261228`。不分发原图。Python 使用 cader-mcp 锁定环境与 corpus 依赖。

1. 执行 `python -B benchmark/eagle_p371.py H/public H/repeat`。预测、原判分与引脚焊盘独立检查必须逐字节符合首次锁定结果。只有三份指定板图可使用小于 3 MiB 的上限，按大小、Git 对象和 SHA-256 核对，普通读取规则不变。v11 与 v12 属于相同线形。
2. 另行执行 `python -B benchmark/eagle_fanout.py H/public H/post.json`。这一步属于揭盲后复验。将 4 个端点分别沿原臂缩短，恢复实验只接收受损原理图和配套板图。与原始字节及逆操作核对后才进入下一步。
3. 对 v10、v11 分别用编号 13、14 和键 `p371-13`、`p371-14`，例如 `python -B benchmark/eagle_projection.py H/public p371-13 H/new/13`。按 [P3.70 的另存、绑定、修复和回退过程](#p370-供电接点揭盲后复验)使用全新隔离副本，四态打印改用 `--proof-window -10,-10,400,275 --proof-monochrome`。仅在明确授权后从 `pnpm live-smoke` 启动真实 CAD。核验命令为 `python -B benchmark/eagle_acceptance.py H 13 14`。
4. 对已完成的结果，从当前已核实的修复回执独立取得运行目录的末级名称和修复 DWG 的 SHA-256。构建后在仓库根目录执行以下命令，将参数替换为对应的实际值。使用 `cader-mcp/.venv`，每次仅复核一个案例。

```powershell
pnpm build
node benchmark/eagle_agent.mjs <campaign> <case> <fixed-run-id> <fixed-dwg-sha256>
```

本节覆盖 9 至 14 号。前两项是派生对照，11、12 是 P3.70 的供电接点，13、14 是本批多焊盘接点。后续批次见各节，当前范围用 `node benchmark/eagle_agent.mjs --help` 查询。该离线入口以 DSH 和确定性模型流验证一次无参数、只读的主 Agent 工具调用。复核基于原始四态回执，独立重算已保存的命令和逆计划，不再调用 AutoCAD。两组几何、文字位置、72 与 144 dpi 像素对照须全部一致，修复前后两档均需出现变化。返回 `scoped_match` 时仍需人工复核。错误绑定、证据变化或未完成检查均退出 1，不得据此写入或签认。

## P3.72 跨工程四臂首测及反向引用

[工作项 #32](https://github.com/codesknight/Cader/issues/32)。基准只使用本机的已登记样本。请在根目录使用 cader-mcp 的锁定环境及 corpus 依赖，输出目录须新建。原始外部图纸和私有记录不入库。

1. 在 H/public 中按 [eagle_p372.py](eagle_p372.py) 锁定的仓库、版本、路径和摘要放置原理图与配套板图。Watterott 和 NorthernWidget 来源采用 CC BY-SA 4.0，OpenEnergyMonitor 的 EmonGLCD 采用 CC BY-SA 3.0。登记 35 对后按线形排除跨项目重合的两族，保留 33 对。仅 ALog-Shield 指定的原理图可超出 2 MiB，仍须小于 3 MiB。
2. 执行 `python -B benchmark/eagle_p372.py H/public H/repeat`。独立核对预测、评分、审计、双焊盘实验四份输出。两条路线对天然接点都拒绝 9/9。另列的 Mic 三版单交叉实验是揭盲后复验，不能修改首测。只有受损图与配套板图可参与求解，原件用于判分。对于仅绕中心旋转 180° 的实心矩形，只在限定投影内核对等价边界。
3. 用 `python -B benchmark/eagle_projection.py H/public p372-15 H/new/15`、对应的 p372-16 分别准备 Mic-Breakout v10、v13。按照 [另存和回退流程](#p370-供电接点揭盲后复验)在全新隔离副本上使用 `pnpm live-smoke --engineering`，四态均取 `--proof-window -10,-10,275,190 --proof-monochrome`。用 `python -B benchmark/eagle_acceptance.py H 15 16` 复核整图。两例现已支持 [Agent 复检命令](#p371-大板图与-agent-复检)，编号为 15、16。只读复检不会启动 CAD。
4. 异常 DWG 的独立复核使用 `python -B benchmark/native_reverse_refs.py <第一份工程运行目录名> <第二份工程运行目录名>`，分别提供本机 .cader/runs 下不同的 engineering 目录短名。仅对同族不同版的明确失败回执离线重算。反向表只描述已导出的记录，不能由映射缺失断言源块已删除。

## P3.74 块名筛选与次级分叉

- 对两份新的异常 DWG 核验失败记录执行 `python -B benchmark/native_reverse_refs.py --names <第一份工程运行目录名> <第二份工程运行目录名>`。使用本机运行目录短名，仅离线读取。按 331 反向记录、相同进程的引用次序和已审计的引用逐项对照。跨版比较使用实际引用身份和经核对的块名。输出只含统计。旧版无筛选附件可继续使用默认模式。缺少附件不能作为零命中。
- 使用 [P3.72 样本](#p372-跨工程四臂首测及反向引用)，执行 `python -B benchmark/eagle_branches.py H/public H/branches-repeat`。第二个目录须不存在。先验证首轮受损摘要和两套原始拒绝记录，再核对剩余 6 例。3 例深一层的分支可以从受损图及板图推导，复原结果必须与原件字节相同，并能逆向恢复损坏态。另 3 例中心标记存在歧义，继续拒绝。此步骤仅作揭盲后复核，既不调用 CAD，也不改变首测。

## P3.75 模型空间对照与次级分叉

1. 在本机运行 `python -B benchmark/native_reverse_refs.py --model-names <第一份工程运行目录名> <第二份工程运行目录名>`。沿用前两版的目录限制，复核同进程默认层、全模型两组筛选和独立的 331 反向引用。对照按引用和名称匹配，类别序号限各自的采集过程。旧记录仍可用 --names 或默认入口。未出现的名称不计入阴性结论。
2. 新建活动目录，令 H 为其中的 holdout 子目录。使用 [P3.72 样本](#p372-跨工程四臂首测及反向引用)中锁定的 Mic-Breakout v10、v13 两组原理图与板图。依次执行 `python -B benchmark/eagle_projection.py H/public p375-17 H/new/17` 和对应的 p375-18。两者测第一处天然四臂接点，15、16 号测同图的另一处。二者不得交换故障摘要、标题、计划或任何实机凭证。
3. 按[另存和回退流程](#p370-供电接点揭盲后复验)只对全新工作副本使用 `pnpm live-smoke --engineering`，四态校样窗口都是 `--proof-window -10,-10,275,190 --proof-monochrome`。如结果未知，先核查原始回执。复检用 `python -B benchmark/eagle_acceptance.py H 17 18`。按[只读 Agent 复检](#p371-大板图与-agent-复检)分别传入 17、18 号及各自修复件的运行短名和摘要。结果只说明限定投影的修复件与历史回执一致。原始首测不重计。

## P3.76 分区与重复标记

1. 用 `python -B benchmark/native_reverse_refs.py --bands <运行一> <运行二>` 在本机读取两份同族、不同版本、原生读取失败的运行目录。只接受运行短名。复核源摘要、脚本、两轮身份、选择记录、12 列分区结果与可读参照。以每版实际阈值比较区间，不输出名称、坐标、句柄或阈值。某轴正反同时命中、同时未中或不单调时保留未知。任一筛选对未通过正常样本校准，比较直接失败。区间相交不保证同一坐标。只测名称仍用 `--model-names`。
2. 用 `python -B benchmark/eagle_duplicates.py <已锁定的公共样本目录> <全新结果目录>`，输入同 [P3.72](#p372-跨工程四臂首测及反向引用)。先复验两轨首测及 P3.74 的拒绝，再单独分析 FTDI 三版。比较 16 种端点补齐组合和 16 种标记分配，保留两个标记，另核对目标网焊盘、线宽、过孔和逐边去除的影响。仅在内存中比较条件解并逆向还原，报告写入 `duplicates.json`。没有投影或改图入口，结果不得计入首测。

## P3.77 图纸空间对照与双焊盘接点

1. 运行 `python -B benchmark/native_reverse_refs.py --origin <运行一> <运行二>`。两份同族失败记录都要包含原有分位区间和固定比较。两个轴均用 ±0.0001 作阈值，分别留出 0.00001 的间隔，校验同一对象两种筛选相容。另用 `--paper-names` 核对原生调查、块表反向记录、模型及图纸空间的各次选择。只以受支持且非外参的图纸空间名称生成新筛选。至少两个同名正常引用才能单独测。仅出现一次的名称两两组合，联合响应不等同于单名验证。两项均只供本机离线复核。
2. 使用 [P3.69 锁定的公共样本](#p369-watterott-四臂盲测与派生副本)，运行 `python -B benchmark/eagle_p377.py <既有公共样本目录> <全新结果目录>`。先核对三份首测摘要，再检查 TMC 与 XBee 各 16 种端点补齐子集，结果在 `subsets.json`。多解即拒绝。新结果只计入揭盲后核对。
3. 将 XBee-USB-Adapter/XBee-Adapter_v11 的 .sch、.brd 保留相对路径复制到新活动目录 H/public，H 是本机活动的 holdout 子目录。执行 `python -B benchmark/eagle_projection.py H/public p377-19 H/new/19`，按[隔离另存与撤销流程](#p370-供电接点揭盲后复验)逐份用 `pnpm live-smoke --engineering`，四个状态均用 `--proof-window -12,-12,275,192 --proof-monochrome`。如有未知结果先对账。用 `python -B benchmark/eagle_acceptance.py H 19` 核对复开和校样。按[主 Agent 复检步骤](#p371-大板图与-agent-复检)运行 `node benchmark/eagle_agent.mjs <活动目录短名> 19 <修复运行短名> <修复件摘要>`。

## P3.78 陌生工程与远端复核

1. 公开原料使用 [Watterott](https://github.com/watterott) 的八个工程和 [NorthernWidget](https://github.com/NorthernWidget/LiIon-18650-Parallel) 的电池板，均按 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) 署名。原始仓库、版本及文件摘要见 [eagle_blind.py](eagle_blind.py) 的 `REVISIONS` 和 `P378`。Watterott 文件来自 `hardware/`，电池板来自仓库根目录。将同名 .sch 与 .brd 按 `H/public/仓库名/文件主名` 放置。H 是本机活动的 holdout 目录。只分发核查代码，原图与变更副本留在本机。
2. 用 `python -B benchmark/eagle_blind.py H/public <新结果目录> --independent` 重演两轮实验。先锁全批原理图预测，再对板图和焊盘逐项核验。首测要通过四个报告的固定摘要。每个合格的天然四臂接点都要接受同一处损伤下的五项独立复验，任一不正确恢复都终止。两处同族重复保留原成绩，另计去重结果。可省略 `--independent` 跳过揭盲后实验。该实验依次在不同网络挑选四个三臂接点，每处只缩短一条线，自动解算时只提供受损图和配板数据。记录缺少目标的图，禁止计作天然四臂恢复。
3. `python -B benchmark/eagle_p378.py .cader/runs <新结果目录>` 在原始活动目录上核对 P3.66、P3.67 外部参照及 P3.69、P3.72 六份旧故障。只向分析函数传入受损原理图。标记交换、单边切断和次级分叉成对可达均不提供改图授权。
4. 20 号受控投影是 Wattuino-Nanite841_v10 的四个不同三臂接点。运行 `python -B benchmark/eagle_projection.py H/public p378-20 H/new/20`，按[隔离流程](#p370-供电接点揭盲后复验)逐状态使用 `pnpm live-smoke --engineering`。四次校样均加 `--proof-window -12,-12,275,192 --proof-monochrome`，使用 `python -B benchmark/eagle_acceptance.py H 20` 核对复开、撤销和整图校样。按[主 Agent 复检步骤](#p371-大板图与-agent-复检)运行 `node benchmark/eagle_agent.mjs <活动目录短名> 20 <修复运行短名> <修复件摘要>`。
5. 两版异常 DWG 的本地失败记录使用 `python -B benchmark/native_reverse_refs.py --presence <运行短名一> <运行短名二>` 复核。仅校准后的组码 2 通配及反集、两种首字符筛选可比较。与缺组 LINE 响应一致也不能推定实际内容。

## P3.79 出版校样与多线圆填充

1. 沿用 [P3.78 的来源、版本与许可](#p378-陌生工程与远端复核)。H0 是保留初测的 holdout 目录，H 是本轮独立目录。将公开的 Watterott 同版本同名 PDF 放在 H0/other-views 下，保留与 H0/public 相同的子目录。运行 `python -B benchmark/eagle_published.py H0/public --survey H0/other-views`。固定 27 份 PDF 摘要，首张原理图与首页指定颜色的直线必须双向唯一匹配。该步骤不校验端子或 PCB。
2. 按 [PDF 清单](eagle_published.py) 将四套 Nanite 的 .sch、.brd 和 .pdf 同名放入 H/public/Wattuino。运行 `python -B benchmark/eagle_published.py H/public`，先查线，再查整行文字与方向。保留校样冲突，不替换源文。运行 `python -B benchmark/eagle_projection.py H/public p379-21 H/new/21`，仅此例启用两列标注的正向投影。沿用 [20 号四态隔离和打印步骤](#p378-陌生工程与远端复核)，编号改为 21。用 `python -B benchmark/eagle_acceptance.py H 21` 和 `node benchmark/eagle_agent.mjs <活动目录短名> 21 <修复运行短名> <修复件摘要>` 复检，主 Agent 将未决文字交给 review_published_labels。
3. 在已封存的活动目录运行 `python -B benchmark/eagle_p379.py H0 <新结果目录>`。需有 H0/first 的四份初测报告、H0/other-views/receipts.json 的原始登记和两套 841 资料。两份校样各自扣除四臂再配准，分别考察导线、圆标记、顶层板线。坐标可还原时也保留标记身份歧义。全程离线，禁止借此投影或修复。
4. `python -B benchmark/native_alternate_read.py <工程运行短名> <对照短名>` 只读比较同一 DWG 的两个现存导出，输入位于 .cader/runs。首项可用已核验的原生整库失败记录。第二项须为完成读取的另一 engineering-UUID，或本机 alternate-UUID。后者包括 source.dwg、result.dxf 和 evidence.json。JSON 仅含 schema（cader.alternate-export.v1）、source_sha256、export_sha256。拒绝重复路径、不同源、摘要变化、残缺文件和失败对照。退出 0 仅表示完成观测。来源独立性、无修复、原生目标和无损性仍需独立证据。
5. 用 [终端复核命令](../docs/cli/README.zh-CN.md) 检查已授权的隔离副本。多线远端可补充圆心共端的几何观察。须将原始 HATCH 边界和独立图例分别核对，不将种子点、填充外观或临近文字直接用于电气连接。

## P3.80 网标方向与打印路径

1. 沿用 [P3.78 的 Watterott 版本及 CC BY-SA 4.0 许可](#p378-陌生工程与远端复核)。H0 为该轮的 holdout，需有原始配对和 [27 份同名 PDF](#p379-出版校样与多线圆填充)。将 P3.79 的 survey.json 首测保留原样，运行 `python -B benchmark/eagle_p380.py H0 <survey.json> <新结果目录>`。逐页枚举每个完整颜色组，只有唯一匹配才记录。单独核对转角和器件位移，不以局部对应替代全页通过。
2. 在本轮 H/public 下按相同目录结构放置 WiFi-Bee_v10、LAN-Bee_v10、LAN-Bee_v12 三套 .sch、.brd 和 .pdf。运行 `python -B benchmark/eagle_net_flags.py H/public`。按原理图确定各自唯一的标注线端，以出版页整组导线配准后再查每个箭头、闭合边、排字方向和完整字串。遇到重用字形、错侧、附加文字或身份歧义时拒绝。
3. `python -B benchmark/eagle_projection.py H/public p380-22 H/new/22` 仅使用 WiFi-Bee 的受控缺口。按 [20 号副本流程](#p378-陌生工程与远端复核)将编号改为 22，四态均用原窗口。运行 `python -B benchmark/eagle_acceptance.py H 22` 对照复开几何、打印文字、矢量路径和 PDFium 像素。0.72 pt 单色路径在此案例中对应导线。先用未编辑线校准，逐一核对端点，检查差异是否只落在计划中的四个端点。路径合并会影响其他渲染器的像素输出。
4. `node benchmark/eagle_agent.mjs <活动目录短名> 22 <修复运行短名> <修复件摘要>` 的只读复检绑定三份原始文件、受损输入、修复计划和回执。保留 review_plot_strokes。其他渲染器的局部差异需另行复核，不能据此报告整图签认。
5. `python -B benchmark/native_block_instances.py <工程运行短名> <对照短名>` 沿用 [同源导出对照](#p379-出版校样与多线圆填充) 的私有目录。首项须为完成读取的原生回执。检查模型空间 INSERT 可达的块成员、变换、控制点和 331 反链。集合和顺序分列，文字只检查锚点。循环引用、缺字段、不支持的变换或不完整输入均不会得到完整通过。

## P3.81 同位置网标的跨版核对

1. 复用 [Watterott 原始配对和校样](#p380-网标方向与打印路径)。按原目录把 LAN-Bee_v10 和 LAN-Bee_v12 的 .sch、.brd、.pdf 放入 H/public/LAN-Bee。保留 Watterott 署名与 CC BY-SA 4.0 许可。运行 `python -B benchmark/eagle_release_links.py H/public`。分别核对原理图、板图与出版首页，再对照同坐标标注的局部导线树、关联引脚位置及焊盘。只在内存替换两端标签，计算会丢失和误加的配对数。两版的部件和封装有变更，不能把所有同名焊盘当作物理上同一个端子。
2. 分别运行 `python -B benchmark/eagle_projection.py H/public p381-23 H/new/23`、`python -B benchmark/eagle_projection.py H/public p381-24 H/new/24`。按 [20 号副本流程](#p378-陌生工程与远端复核)分别生成两组四态 DWG 和同窗单色打印。运行 `python -B benchmark/eagle_acceptance.py H 23` 及对应的 24 号命令。除网标批注外还对照各对网标的描边路径。仅允许平移和一个打印网格间隔的坐标误差。两处同时误印相同字形仍可能通过这项相对检查。
3. `node benchmark/eagle_agent.mjs <活动目录短名> 23 <修复运行短名> <修复件摘要>` 及对应的 24 号命令各绑定两版共六份资料和各自的四态回执。只读结果保留 review_release_and_plot，任何一版资料变更均需重新核验。
4. `python -B benchmark/eagle_p381.py <P3.78 的 holdout> <P3.69 的 holdout> <P3.67 的 holdout> <新目录>` 对照斜向交叉、重复标记及次级分叉。输出 branches.json。孔壁假设和删除轨迹边仅用于比较端点图，不能代表制造后的导通状态。
5. `python -B benchmark/native_polyline_instances.py <工程运行短名> <对照短名>` 沿用 [嵌套块对照](#p380-网标方向与打印路径)。在局部坐标分别计算开放双顶点轻量多段线的中心、左右半宽，再按每条插入路径变换。末点无出边，保留原字段并单独核对。采样无法证明整条描边或源库无损。

## P3.82 偏移网标与六层板证据

1. 沿用 [P3.78 Watterott 配对](#p378-陌生工程与远端复核) 和同版 PDF。将 RedFly-Shield_v14 的 .sch、.brd、.pdf 置于 H/public/RedFly-Shield，保留 Watterott 署名及 CC BY-SA 4.0。运行 `python -B benchmark/eagle_offset_labels.py H/public`。先按整页导线配准，将出版页端点还原到该版 0.635 mm 网格，以原图文字位置与朝向找完整字形。根据有向偏移选线，沿端点图追到器件库给出的端子坐标。定位时不提供信号名、分段归属和配板网络，再与原理图引脚集合及板图对照。只支持已核对的标注方式。
2. `python -B benchmark/eagle_projection.py H/public p382-25 H/new/25` 生成受损件和洁净件。按 [20 号副本流程](#p378-陌生工程与远端复核) 执行四态读回与同窗单色打印，运行 `python -B benchmark/eagle_acceptance.py H 25`。按读回的 TEXT 对齐点和模型空间导线复算，不采信旧汇总。再运行 `node benchmark/eagle_agent.mjs <活动目录短名> 25 <修复运行短名> <修复件摘要>`。返回 review_offset_labels 时按顺序核查等距引线、同位引脚、跨段焊盘和打印路径。该任务不授权编辑。
3. `python -B benchmark/eagle_p382.py <P3.69 的 holdout> <新目录> --pdf <同版 PDF 目录>`。使用 [Watterott SilentStepStick 固定版本](https://github.com/watterott/SilentStepStick/tree/098b7518b0de31e6a12fda78c68ae2666b81fbb6/hardware) 的 SilentStepStick-TMC5160_v13、v14、v15 三份 PDF。不传 --pdf 时只验证配对数据。保留重复标记，分别计算显式走线、贯孔、远端同名和假定铺铜下的候选。原理图与外层板视图不能证明内层铜面连通。
4. `python -B benchmark/native_attribute_chains.py <工程运行短名> <另一工程运行短名>` 仅复核本机既有完整回执，保留副本、脚本、原生记录和调查的绑定。分开报告原生属性链、加载器中 SEQEND 的归属、ACDSDATA 中缩略图与模型布局的关联、反向引用次序及计时字段差异。拒绝未覆盖的附加段、旧失败和无法对账的记录。

## P3.83 新工程首测和供电四臂

1. 按 [eagle_p383.py](eagle_p383.py) 的 ROOTS 取 [Watterott](https://github.com/watterott) 与 [NorthernWidget](https://github.com/NorthernWidget) 各固定提交中的配对 .sch 和 .brd，原作采用 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)。前者从 hardware 取，后者按 SUBDIRECTORIES 取。按 P383 的键放入 H/public/项目名/文件名，扩展名保留。文件只在本机使用。执行 `python -B benchmark/eagle_p383.py H/public H/scores`，使用从未写过的输出目录。依次核对 predictions、results、audit 和 fanout，按同一损伤分别列基线和五项实验的结果。对同一布局出现两版时同时列出全量和仅保留首版两组计数。
2. 将 [Robo-Badge_v10](https://github.com/watterott/Robo-Badge/tree/5cd5952e1d620822b65d208229b6f4f841f77ac7/hardware) 同名 PDF 置于原理图旁，运行 `python -B benchmark/eagle_robo.py H/public H/robo --scores H/scores --pdf`。省略 --pdf 可仅检查配板。保留两处重合标记和两条尾线，按每一组合检查假设，比较原始字节和逆变换。结果只作揭盲后复核，不覆盖首测或签发写权限。
3. 从 [CAM-M8Q-Breakout](https://github.com/watterott/CAM-M8Q-Breakout/tree/8a38b3b679b355d963e4c16aeb7896612da2d831/hardware) 同版目录取 v11、v12 两份同名 PDF 放在配对原理图旁。26 号用 `python -B benchmark/eagle_projection.py H/public p383-26 H/new/26`，27 号相应替换。按 [20 号副本流程](#p378-陌生工程与远端复核) 在新建副本上复开、撤销、保存洁净参照和同窗打印。运行 `python -B benchmark/eagle_acceptance.py H 26` 及 27，复算各臂焊盘集合、全部 16 种组合、出版页旗标和打印批注框。两个版本计同一布局。印刷版式检查只针对各自固定的 PDF。
4. `node benchmark/eagle_agent.mjs <活动目录短名> 26 <修复运行短名> <修复件摘要>`，27 号同理。review_supply_arms 依次核对无标记交叉、远端供电、四臂归属、供电文字间距和打印笔画。两版供电批注框都有重叠，scoped_match 仅说明与该版洁净投影一致。
5. `python -B benchmark/native_sort_tables.py <运行短名一> <运行短名二>` 核对同一 DWG 的两份既有导出。明示排序键与默认排序分列，组码 331 的成员和组码 5 的排序值分开解析。块目标另由引用名、块记录反向表和加载器核对。缺成员、词典归属、加载器数据或完整导出时保持拒绝。

## P3.84 中心文字、混合网标与空名块

1. 沿用 [P3.83 的固定 CAM 资料](#p383-新工程首测和供电四臂)，新建活动目录 H。分别放入同版 .sch、.brd、.pdf。从 `python -B benchmark/eagle_projection.py H/public p384-28 H/new/28` 开始，按 [20 号副本流程](#p378-陌生工程与远端复核) 绑定并重新打开 4 态及同窗打印，再运行 `python -B benchmark/eagle_acceptance.py H 28`。v12 相应使用 p384-29 与 29。旧 p383-26 和 p383-27 仍按原锚点复验，不能互换运行。
2. [eagle_centered.py](eagle_centered.py)由以上流程导入。以原理图器件库及实例字段分别还原 12 个底边中心，按固定页面的线端变换核验出版字形。新 DXF 使用基线中心对齐。复开时分别核对对齐点和按 TXT.SHX 字宽回算的插入点。打印检查按各自字符的笔画数量和外接范围筛选，另用首次实机核验的顶点摘要检查同版重算。印刷文字接触仅统计局部 0.48 pt 折线中心线，未覆盖所有线宽、字库与布局。两点之间的边界接触与严格内部相交分开计数。
3. `node benchmark/eagle_agent.mjs <活动目录短名> 28 <修复运行短名> <修复件摘要>`，29 号同理。review_resistor_contacts 提醒核查相邻电阻的文字与外框。批注框分开、全部四臂复原仍不足以签发工程结论。
4. `python -B benchmark/eagle_robo_labels.py H/public <新目录> --copies` 使用 [Robo-Badge 的 P3.83 固定材料](#p383-新工程首测和供电四臂)。默认核验原理图、配板和出版页的多端旗标、线内标签、说明及电阻文字。--copies 另行生成 DC 受损与原始状态的本地 DXF，复查两份副本。未接入真实 CAD。4.98 mm 旗框和 34.70 mm 的半转文字宽度只适用该固定版。
5. `python -B benchmark/native_unnamed_projection.py <运行短名一> <运行短名二>` 限两份同源的本机回执。复读空名块边界、原生归属与全部直接成员。历史回执按实际留存的清单分别匹配未投影或投影后的内存结果。导出已存在的空名块成员保留原句柄，未补块名、未覆盖旧清单。

## P3.85 单标记折臂与原生反链

1. 复用 [P3.83 的 Robo-Badge](#p383-新工程首测和供电四臂) 原理图、配板和 PDF，在新 H/public 下保留 Robo-Badge/Robo-Badge_v10 的层次和三个文件扩展名。运行 `python -B benchmark/eagle_projection.py H/public p385-30 H/new/30`。此例已揭盲，默认诊断拒绝。仅对固定的单标记和两折臂样本比较全部 16 种组合，双标记不进入此流程。
2. 按 [20 号四态流程](#p378-陌生工程与远端复核) 绑定本次受损件后，在授权副本上执行四处端点编辑、撤销、洁净对照和同窗打印。运行 `python -B benchmark/eagle_acceptance.py H 30` 和 `node benchmark/eagle_agent.mjs <活动目录短名> 30 <修复运行短名> <修复件摘要>`。eagle_shield.py 的打印摘要来自首张受损校样，只检验后续笔画一致性。另按出版页的线路配准读取真实缩写。review_shield_caption 要求检查屏蔽脚展开文字和相邻线条。不得据此认定底层短尾、双标记或整图电气验收已通过。
3. 对于已采集的新原生回执，`python -B benchmark/native_reverse_refs.py --blkrefs <同族版本一运行短名> <同族版本二运行短名>` 限于失败且独立身份核验完整的两份 AC1021 读回。离线重建本次脚本，核验同进程两个已知块引用的正反对照、所有健康模型引用的分组、非布局记录成员数分布和审计项缺口。缺组、脚本旧版、混合回执、标识碰撞或出现新的目标命中均拒绝给出本轮缺失结论。此命令不会启动或重试 CAD。

## P3.86 连接器文字与原生类型

1. 复用 [30 号的公开三件套](#p385-单标记折臂与原生反链)。在独立活动目录运行 `python -B benchmark/eagle_projection.py H/public p386-31 H/new/31`。31 号仅适用已揭盲的单标记投影。按同版的器件库、板上封装与出版页确定 USB 和 ISP 名称、器件值及对齐方式。只压缩有版面证据的六处多焊盘标注，保留底层映射及隐藏属性。
2. 按 [四态绑定流程](#p378-陌生工程与远端复核) 分别保存受损件、执行绑定的四端修复、按修复回执撤销、另存洁净对照，并在相同窗口打印四态。运行 `python -B benchmark/eagle_acceptance.py H 31` 及 `node benchmark/eagle_agent.mjs <活动目录短名> 31 <修复运行短名> <修复件摘要>`。原生插点偏移和非导线、批注摘要取自首份受损读回与校样，仅检查版式复现。出版页及配板单独核对。check_bottom_stub 要求复核底层短尾。未授权将此规则直接用于其他图。
3. `python -B benchmark/native_reverse_refs.py --other-types <第一份运行短名> <第二份运行短名>` 在本地两份独立 AC1021 失败回执上复核新增类型、组 2、反向成员和匿名块内容。只接受本轮含新增段的完整脚本和已知观察范围。新目标、可解析的组 342、未知实体组合或混杂的运行记录均需重新核查。旧 --blkrefs 可复验本轮及上轮的反链部分。上述离线复验不触发 CAD。

## P3.87 半周旋转属性与异常引用

1. 复用 [31 号公开版本和设备核对流程](#p386-连接器文字与原生类型)。用 `python -B benchmark/eagle_projection.py H/public p387-32 H/new/32` 生成独立受损件和洁净对照。12 条显式 R180 属性由出版页配准确认右端和基线。排除重名说明、竖排电源与仅实例旋转的电阻。仅此锁定版本使用该规则。
2. 完成 [四态绑定流程](#p378-陌生工程与远端复核) 后运行 `python -B benchmark/eagle_acceptance.py H 32` 与 `node benchmark/eagle_agent.mjs <活动目录短名> 32 <修复运行短名> <修复件摘要>`。四张打印件均核对字形路径、器件及导线间距，首张受损校样只提供版式复现基准。主 Agent 优先提示 review_resistor_contacts，核对 R9 名称和 R10 阻值的穿线。另保留 check_bottom_stub 和 review_halfturn_clearance 核对底层短尾及移位后的留白。31 号和 32 号回执不能互换。
3. `python -B benchmark/native_reverse_refs.py --extended <运行短名>` 只接受一份含本轮扩展检查的失败回执。两个已知可读 INSERT 校准后才对已绑定的五个目标各做一次扩展读取。仅汇总枚举，无原始扩展文字。离线复验成功只表示观察记录一致，ok、retry、写入和整库均为否。出现其他结果须独立复核。原 --other-types 可对照不同版本的 v7 和 v8 回执。

## P3.88 同轴延续与配板触点

- 端子规划沿用 [P3.87](#p387-半周旋转属性与异常引用) 的原资料与只读边界。用 `/drawing --terminal-plan "sheet.dxf"` 核对 `separate_branch.secondary.forward`。三处次级交汇须分别有唯一向前臂及两条精确延续段，末端另有两臂或三臂。按图例核对圆形实填。原线间隙、未解释的线号和物理通断保持待核。
- 已获授权的两批公开工程，按 P3.78、P3.83 的登记目录分别存放在 `.cader/runs/p378-20261229/holdout/public`、`.cader/runs/p383-20261229/holdout/public`。对应文件与摘要见 `eagle_blind.P378` 和 `eagle_p383.P383`。设置好本机 Python 项目环境并运行 `pnpm build` 后，用 `node benchmark/eagle_power_agent.mjs <活动目录短名> <原理图SHA256> <配板SHA256>` 检查一套已登记配对。P3.88 支持上述两期。新增批次见下节。原始 XML 和摘要留在主机。
- `eagle_power_contacts.inspect` 在内存核对引脚、封装、焊盘和网名。额外触点须能单独追溯至 pwr 引脚。单触点信号不应另有走线或同名原理网。共享信号的其余触点须全部与原理图显式映射一致。其他差异保留拒绝。已揭盲的只读诊断不改变首测成绩。
- 独立的确定性 DSH 组件只允许一次 `cader_review_power_contacts` 调用，无模型密钥、网络或 CAD 写入。仅当基线仍拒绝、差异可定位且前后两份文件摘要一致时，返回 `needs_evidence`，共享信号优先复查。其余情形返回 `unverified`。此专用入口不为匹配样本签认，也不判断敷铜或物理连接。

## P3.89 块实例线端与跨版差异

- 按[端子手册](../docs/cli/README.zh-CN.md#p389-2026-12-29--核对块实例两侧的线端)检查图组。仅处理有本地左右标记、正均匀比例、旋转角为 0° 或 270° 的简单平面实例。两侧需同时核实成员、插入变换、内外线端与外部线段属性。坐标按加载器双精度相等核对，邻近只用于排查竞争。缺证不修复。
- 在[上一节](#p388-同轴延续与配板触点)的只读命令中也可使用 `p369-20261228` 和 `p372-20261228`。按 `benchmark/eagle_p369.py` 和 `benchmark/eagle_p372.py` 中登记的版本、许可和目录，在对应活动目录的 `holdout/public` 下存放获授权的文件。P3.69 登记 46 套，P3.72 排除原有两个复用族后允许 33 套。摘要顺序为原理图、配板。坐标最多九位小数，既有映射拒绝保留。禁止将跨版文件拼成一套。
- 在两份同族、不同修订的完整失败回执上运行 `python -B benchmark/native_reverse_refs.py --role-changes <运行短名一> <运行短名二>`。分别核对共同模型句柄、反向引用及匿名表块的名称、成员和标签差异。结果只适用于两版均读出的部分，不补写未读目标，不重新启动 CAD。

## P3.90 框边接触与同版地网

1. 在[端子复核](../docs/cli/README.zh-CN.md#p390-2026-12-29--区分框边与引线)中检查空白标题框的上边。每个框保留独立标题槽位、四条框线和沿上边排序的符号实例。只记录几何观察。独立的符号组和来源待核原因继续保留。
2. 从 [Watterott 的固定版本](https://github.com/watterott/TOS100-Shield/tree/84bd2d763405ca38a9785621f13cdd1a7c1f0a02/hardware) 取得 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) 发布的 `TOS100-Shield_v16.sch`、同名 `.brd` 和 `.pdf`。将三份文件一并放在 `.cader/runs/p390-20261229/holdout/public/TOS100-Shield/`。在本机执行 `uv sync --project cader-mcp --locked --group corpus` 和 `pnpm build` 后运行下列离线命令。三个公开摘要按原理图、配板、出版页排序。缺件或换版不回退到两文件模式。P3.89 的双文件入口保持独立。

```sh
node benchmark/eagle_power_agent.mjs p390-20261229 a765c8f4d24beb2cbad12ba4a4b815a0153861e60cdec544e9139294537031f1 c27a071f68e2ba8d0b25a218a98d475b20bc76cd47c24e563213413f844d8e2a 14c51fee7d65cccf97a7a70a80dc67ab565b2a3941819b5c4bd72cc75f2176c7
```

3. 先核对 `verify_shared_power_net`。原理图上第三个地脚处未见接线，另两个显式地脚是正对照。配板页同一位置的重复笔画只计一个焊盘。按 `review_unmatched_publication_wires` 核对 33 条未能配上的线段，其中 4 条涉及该地网。最近绿色线段的距离以千分之一 PDF 点记录。局部相符不等于整页通过，保留原映射拒绝、未核实覆铜和实物通断。
4. `python -B benchmark/native_reverse_refs.py --audit-phases <运行短名>` 在一次已有的 v7 或 v8 失败运行中，对照模型和身份检查的两份完整中文审计记录。逐阶段核实每项问题及随后的未修复状态，对照已绑定的对象和非布局块计数。只读回放不启动 CAD，不确定未读目标，不签发整库通过。

## P3.91 多页触点与双三臂复核

本节只适用已登记的公开版次。根目录运行 `uv sync --project cader-mcp --locked --group corpus` 与 `pnpm build`，下文 Python 指这个环境的解释器。H 表示本机 `.cader/runs/p391-20261229/holdout`。请保留现有运行，勿在同一目录覆盖生成。

### 材料与许可

每一行在相应提交中取同名 `.sch` 和 `.brd`。本批只引用原作以进行局部投影、受控缺口和复验。公开提交不包含原图或派生图。除特别标出的一行，其余均为 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)。

| 原作者或项目与固定版本 | 仓库内文件主名 | 版数 |
|---|---|---:|
| [C. Schnarel · uChip](https://github.com/uChip/VoltageReferenceProgrammable/tree/3bb1a2b9694786bde43b86c7517c1e5dfa608293/Hardware) | Hardware/VoltageReferenceProgrammableRevD | 1 |
| [Technoblogy](https://github.com/technoblogy/universal-tft-display-backpack/tree/03a08592fd0ad6b2d7bc87f5cd29e9248ad16b58) | TFTBackpack | 1 |
| [Particle SOM](https://github.com/particle-iot/som-eval-board/tree/b56ffd205ce809b10079fc44913dd3007d8c8ded/eagle) | eagle/v1.0.1/SOM EVAL BOARD V101 和 eagle/v1.1/SOM EVAL BOARD V1.1 | 2 |
| [Particle Boron](https://github.com/particle-iot/boron/tree/bc0e56015aaea350d627b8f199ba69fc7943cad1/eagle/boron-v1.00) | eagle/boron-v1.00/boron-v1.00 | 1 |
| [HeTPro](https://github.com/HeTpro/HeTPro_RaspDuino_eagle_sch_brd/tree/9d5acf2f8b99984997b17fccdad8ce1b9323a3c2) | pi_shield_R4 | 1 |
| [Mutable Instruments 与 Jason H. J. Lim](https://github.com/jhjlim/AsmallerClouds/tree/0c076fbbaf58add3205aad5e1864e80aedb8e17d) · [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) | uClouds_002 | 1 |
| [Cleveland Music Co.](https://github.com/clevelandmusicco/open-source-pedals/tree/d128145407931f273000ef2ec0bb7d3c7c7a1ada) | hothouse/eagle 下的 hothouse-io-no-branding、hothouse-no-branding、hothouse-switching-no-branding，以及 superior/eagle/superior-no-branding | 4 |

### 33 号隔离副本

1. 将 [eagle_backpack.py](eagle_backpack.py) 登记的同版两个文件放在 `H/public/universal-tft-display-backpack/`。运行 `python -B benchmark/eagle_projection.py H/public p391-33 H/new/33`。同段两处三臂按既定顺序检查，第一组因缺独立设备拒绝。第二组只用受损原理图产生六个线端提案，再对照原件和配板。只有这次登记可用 33 号。
2. 按 [20 号的隔离流程](#p378-陌生工程与远端复核)，对新建的受损投影执行 `pnpm live-smoke --engineering <before.dxf> --authorize-write --save-dwg`。读回并核对该副本后，在第 1 步命令末尾追加 `--bind <本次运行的 sheet-1/dwg-save>`，检查六个独立句柄、原坐标和目标端点。经授权对受损副本用 `--edits <dwg-edits.json>`，对修复副本用相应的 `--edits <rollback.json>`，均不附加另存选项。另用洁净投影新建参照。逐步看保存及复开回执，结果不明先对账，勿重复执行。
3. 受损、修复、撤销、洁净四次保存的 DWG 各单独经 `pnpm live-smoke --engineering <DWG> --authorize-write --proof-window -12,-12,275,192 --proof-monochrome` 打印。保持 [验收器要求的八份日志](eagle_acceptance.py)。运行 `python -B benchmark/eagle_acceptance.py H 33`，复核 96 条线、两组三臂、64 种端点组合、整图几何、打印路径、文字与像素。
4. `node benchmark/eagle_agent.mjs p391-20261229 33 <修复运行短名> <修复件SHA256>` 只读取已存资料。确认 `check_both_tees` 和其余三项跟进。面板中的 64 种组合只是既有六项修改的子集，完整恢复仅见于全选。不能外推为任意走线中的全局唯一解。

### 三份多页材料

将同版输入平铺在 `H/public/som-eval-board/` 或 `H/public/AsmallerClouds/`，保留文件名中的空格。按 [eagle_power_pages.py](eagle_power_pages.py) 的 P391 取每份资料按原理图、配板排序的摘要。例如用下列命令核对四页的 uClouds。

```sh
node benchmark/eagle_power_agent.mjs p391-20261229 a6f298cd626f58052b6dc2be218c263395c606f06c78372b4cd761d1968f31fd b04cfff1fa93df2800e5bf72850cc3653c512d579b89e029e189a92cdb2d1670
```

多页只对显式器件、门、引脚和焊盘引用。两版 SOM 的逐项对应仍需复核跨页电源名、纯标签段与仅有轮廓的信号。uClouds 有一处板侧单触点，另查非正交放置。原单页映射继续拒绝。没有从同名地网、近邻或覆铜推导实物通断。

四臂的揭盲后实验用 [eagle_five_tree.py](eagle_five_tree.py) 中的 `simulate(damaged, board)`，只接受已受损的单页原理图与对应配板字节。独立的 `grade` 再以原文和注入记录查验。它仅支持五个独立器件的单段树及可核对的显式板线。用 `uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_five_tree.py` 复验合成用例。拒绝的旧样本保留原始评分。

## P3.92 位置图与供电分支

### 单触点的双重定位

材料来自 [jhjlim/AsmallerClouds 固定提交](https://github.com/jhjlim/AsmallerClouds/tree/0c076fbbaf58add3205aad5e1864e80aedb8e17d)，沿用该项目 CC BY-SA 3.0 和原作者署名。位置图与 P3.91 已揭盲的四页样本同版。取该版原文件 `uClouds_002.sch`、`uClouds_002.brd`、`uClouds_PCB_MAP.pdf` 放在本机 `.cader/runs/p392-20261229/holdout/public/AsmallerClouds/`。三份文件按原字节核验，不接收任意路径。保留 P3.91 两文件核对的原目录。先完成仓库构建和 Python corpus 依赖安装，再从根目录执行。

```sh
node benchmark/eagle_power_agent.mjs p392-20261229 a6f298cd626f58052b6dc2be218c263395c606f06c78372b4cd761d1968f31fd b04cfff1fa93df2800e5bf72850cc3653c512d579b89e029e189a92cdb2d1670 63a7587d8f759414440caeb28f22c088c7734ea6dbc741e9acdae4f7425ce6b5
```

这条命令调用确定性的 DSH 只读组件。由 [位置核查](eagle_pad_site.py) 检查板侧唯一新增触点。先排除该触点，从同层端点和 38 个独立网络反求姿态与平移，再检查声明的放置。另由 [位置图核查](eagle_pad_map.py) 用其他器件的 123 个通孔定标，在 16 个候选方向上先比较其余 63 个焊盘中心，再查目标。以 0.12 pt 对照原版。若放宽到 0.18 pt，镜像错误也能匹配全部中心，且交换 1 和 64 号。

`pad_site.target_position_supported` 只表示在这些条件下两种方法支持该位置。原单页映射仍拒绝，`pages.board_geometry_verified` 仍为假。位置图与 XML 同源，印刷框尺寸与铜形尺寸不同。四个地脚缺少同层同网中心端点，不能从覆铜轮廓、图例圆点或图面间距推断通断。错版、缺文件或资料变化均不能给出定位结论。

### 供电四臂的本地与远端

[eagle_supply_masks.py](eagle_supply_masks.py) 提供只读函数 `inspect(damaged, board)`，输入受损原理图和同版配板的原始字节。限四个独立断臂、显式供电端、符合约束的次级节点和至少一个严格远端对照。仅枚举四臂是否到达同一已标点的 16 种假设。比较 `local_complete` 与 `with_remote_complete`。若 `requires_remote` 为真，本地引脚关系不足以决定哪几臂需要补齐。标签、无标记穿越和覆铜轮廓不参与连通判断。

`counted` 只给计数，`refused` 不给局部答案。即使唯一也不生成修复或投影。它与 P3.91 五器件树的显式走线条件分开。用合成样本复核两个组件，无需下载图纸。

```sh
uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_pad_site.py cader-mcp/tests/test_eagle_power_review.py cader-mcp/tests/test_eagle_supply_masks.py
```

## P3.93 异名供电与局部地线

先从仓库根执行 `pnpm build` 和 `uv sync --project cader-mcp --locked --group corpus`。两种核查各用固定版次，按原文件字节计算 SHA-256。下列作者材料均按 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) 发布，保留原作者署名。测试不需要下载图纸。

| 核查 | 资料来源与文件 | 本机目录 |
|---|---|---|
| 供电值和库内引脚名 | [Particle Boron](https://github.com/particle-iot/boron/tree/bc0e56015aaea350d627b8f199ba69fc7943cad1/eagle/boron-v1.00) 的 `boron-v1.00.sch` 和 `boron-v1.00.brd` | `.cader/runs/p393-20261229/holdout/public/boron/` |
| 四处地线位置 | [Watterott TOS100-Shield](https://github.com/watterott/TOS100-Shield/tree/84bd2d763405ca38a9785621f13cdd1a7c1f0a02/hardware) 的 `TOS100-Shield_v16.sch`、同名 `.brd` 和 `.pdf` | `.cader/runs/p393-20261229/holdout/public/TOS100-Shield/` |

准备好对应的一行后，执行该行的命令。原理图、配板、出版图按此顺序传入摘要。

```sh
node benchmark/eagle_power_agent.mjs p393-20261229 2ea2a08fd765075f5003c33a75bd2b41e8843855b2edd43e0a7d7b6492649110 2add0ca28950d72f27b56d1f2a5669498f76f8a3b40e21c4f6ae6af2311fd888
node benchmark/eagle_power_agent.mjs p393-20261229 a765c8f4d24beb2cbad12ba4a4b815a0153861e60cdec544e9139294537031f1 c27a071f68e2ba8d0b25a218a98d475b20bc76cd47c24e563213413f844d8e2a 14c51fee7d65cccf97a7a70a80dc67ab565b2a3941819b5c4bd72cc75f2176c7
```

- [供电核对](eagle_supply_alias.py)返回 `supply_alias`。默认名改归会漏 30 对、新增 190 对同网焊盘。整网合并会新增 418 对。孤立本段会漏 30 对。四种标注错误对照均能保留配板分组。因此先对照实例值和显式网络，再查同版作者出版文字与实测，不能自动合并别名。
- [局部位置核对](eagle_ground_site.py)返回 `ground_sites`。保留 P3.90 的同版核查。在剩余四处位置用[器件名笔画](eagle_ground_glyphs.py)限制归属，再检验对应线段。原全页仍为 171/204。局部条件下各找回 4 段地线和对侧线，出版图中电阻翻转半周仍同形。请核对脚序和工程记录。原 P3.90 命令和目录保持独立。

两路均在本地使用确定性 DSH 和只读工具。成功核查返回 `needs_evidence`、`mapping: refused`，没有写权限。资料不完整、版次错配或混用核查范围时不派发检查。用以下命令运行合成用例。

```sh
uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_ground_site.py cader-mcp/tests/test_eagle_power_review.py cader-mcp/tests/test_eagle_supply_alias.py cader-mcp/tests/test_terminal_group_north.py
```

## P3.94 供电标注与样式依赖

### 对照作者原理图出版页

取 [Particle Boron 的固定提交](https://github.com/particle-iot/boron/tree/bc0e56015aaea350d627b8f199ba69fc7943cad1)。保留作者署名和 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)。将该版 `eagle/boron-v1.00/` 下的 `boron-v1.00.sch`、`boron-v1.00.brd` 和 [pdfs/boron-v1.00-schematic.pdf](https://github.com/particle-iot/boron/blob/bc0e56015aaea350d627b8f199ba69fc7943cad1/pdfs/boron-v1.00-schematic.pdf) 按原名放到本机 `.cader/runs/p394-20261229/holdout/public/boron/`。执行 `pnpm build` 及 `uv sync --project cader-mcp --locked --group corpus`，在仓库根运行以下命令。

```sh
node benchmark/eagle_power_agent.mjs p394-20261229 2ea2a08fd765075f5003c33a75bd2b41e8843855b2edd43e0a7d7b6492649110 2add0ca28950d72f27b56d1f2a5669498f76f8a3b40e21c4f6ae6af2311fd888 bb144f4a39cadbd9b3c026e2b3245b3f0ab14abd78f4e3a0c1bdcfb46ae1af90
```

三个参数分别为原理图、配板和出版页的 SHA-256。该入口先核对原版次的 [供电分网差异](eagle_supply_alias.py)，再进行[出版图核查](eagle_supply_print.py)与[矢量笔画比对](eagle_supply_glyphs.py)。P3.93 的两份文件仍按原方式核对。缺件、混用范围或输入变化时本次不出判定，不降为两文件。

`supply_print.instance_matches_explicit` 和 `instance_matches_default` 表示争议位置的笔画分别能否与显式网络标签和默认名网络标签逐笔对应。本版前者相符，后者不同。核对相同定义时，两个窗口有穿界笔画，一个实例有镜像，均留待复查。原始输出 `mapping` 为 `refused`。同一作者的一组资料不足以证明标注可读、意图、额定电压或实际导通。

### 查看标注样式的块依赖

[标注样式核查](../cader-mcp/src/cader_mcp/native_dimstyle.py)是独立只读函数。向 `cader_mcp.native_dimstyle.inspect(dxf, sha256=expected)` 传入受支持的原始二进制 DXF 字节和事先核定的小写 SHA-256。调用方须先独立核对来源。返回 `counted` 时，只清点指定表和块记录。用 `dimstyle_zero_reverse` 查没有实例反向引用但有明确样式引用的非布局块。其余计入 `zero_reverse_without_observed_dimstyle`，仍可能存在其他依赖。遇到不支持或不一致的记录则返回 `refused`。两种结果都不能证明实例的直接目标或无损整库读取。

执行以下命令复核三项组件和主机测试，无需作者图纸、真实模型或 AutoCAD。

```sh
uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_supply_print.py cader-mcp/tests/test_eagle_power_review.py cader-mcp/tests/test_native_dimstyle.py cader-mcp/tests/test_terminal_group_side.py
```

### 新工程首测来源

本批将同一路径下同名的原理图和配板算作一对。固定 Git 版本、许可记录、基线程序、分层和大小上限后按登记顺序取样。只将每个项目排重后的首版计入主组。保留来源和作者署名，按各项目 [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) 或 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) 处理原件。下表按仓库列出，七个 SparkFun 仓库共用一个账户。样本仅用于图纸核查。详情见[首测和回放](../docs/development/testing.md#p394-三侧路径与供电字形)。

| 项目和提交 | 作者许可 | 文件对数 | 首版结果 |
|---|---|---:|---|
| [acrobotic/Ai_Ardushield_Motor](https://github.com/acrobotic/Ai_Ardushield_Motor/tree/e1f5599a3dfc79d7c7cdf427314383f5973a0c83) | CC BY-SA 3.0 | 1 | 拒绝映射 |
| [satshakit/satshakit-flight-controller](https://github.com/satshakit/satshakit-flight-controller/tree/f431668fa02a13005b0ebd08126b12f4b3355616) | CC BY-SA 4.0 | 2 | 可核对 |
| [jsphuebner/inverter-hardware](https://github.com/jsphuebner/inverter-hardware/tree/355c9b6b0e0ce81bfe0d113424ba4c5b27866404) | CC BY-SA 4.0 | 4 | 分网相符，基线不支持 |
| [sparkfun/Humidity_Sensor_Breakout-HIH-4030](https://github.com/sparkfun/Humidity_Sensor_Breakout-HIH-4030/tree/f2c4f8a17795046a75e773e91c835f36dae7af8f) | CC BY-SA 4.0 | 1 | 可核对 |
| [sparkfun/INA169_Breakout](https://github.com/sparkfun/INA169_Breakout/tree/42a78dbe618fe314bf3a39a4d541c42765d4087b) | CC BY-SA 3.0 | 1 | 可核对 |
| [sparkfun/Gyro_Breakout-LPY503AL](https://github.com/sparkfun/Gyro_Breakout-LPY503AL/tree/6293e034e962cd9ccbc718bb12b840d01dd280fa) | CC BY-SA 4.0 | 1 | 可核对 |
| [sparkfun/MPL3115A2_Breakout](https://github.com/sparkfun/MPL3115A2_Breakout/tree/d80362a56081f9dc7d808d2cca5a535589d9becb) | CC BY-SA 4.0 | 1 | 可核对 |
| [sparkfun/LMD1820x_Breakout](https://github.com/sparkfun/LMD1820x_Breakout/tree/a5f587671d761e775864aad88fc55bd919d203dc) | CC BY-SA 4.0 | 1 | 可核对 |
| [sparkfun/5-Way_Tactile_Switch_Breakout](https://github.com/sparkfun/5-Way_Tactile_Switch_Breakout/tree/ba558422b3eddeba99230d5ac3602fa488fd3dfd) | CC BY-SA 4.0 | 1 | 可核对 |
| [sparkfun/XBee_Module_Breakout_Board](https://github.com/sparkfun/XBee_Module_Breakout_Board/tree/5fea5904f06a562172f03b6a42cb37f4769b4e84) | CC BY-SA 4.0 | 1 | 可核对 |

四个账户的 10 个首版中有 9 个与配板分网匹配，8 个可进入基线核查。按原图既有四臂点构造的 3 个故障均未恢复。多接点试验中有一项与前者重叠，两种统计不能相加。4 个附加版本单列，不能替补失败的首版。没有将图纸原件放入仓库。

## P3.95 五向开关副本核验

本节是 [P3.94 首轮](#新工程首测来源)揭盲后复验。采用 [SparkFun 五向开关](https://github.com/sparkfun/5-Way_Tactile_Switch_Breakout/tree/ba558422b3eddeba99230d5ac3602fa488fd3dfd) 的 [CC BY-SA 4.0 登记版本](https://creativecommons.org/licenses/by-sa/4.0/)。保留原图框中的署名、链接及其 3.0 字样。只在本机对副本注入故障、重建投影及校样。原理图、配板和生成件均不随代码提交。

1. 设 H 为全新隔离批次下的 `holdout`。按 [固定文件名和摘要](eagle_switch.py)在 `H/public/5-Way_Tactile_Switch_Breakout` 放置同版的 `SparkFun_5-Way_Tactile_Switch_Breakout.sch`、`.brd`。使用含 corpus 依赖的项目 Python 执行 `python -B benchmark/eagle_projection.py H/public p395-34 H/new/34`。输出目录必须尚不存在。保留受损、洁净两份 DXF，线序和摘要须匹配。中央四臂故障单列，必须保持原拒绝。
2. [镜像标注](eagle_switch_labels.py)只适用于该版的七个正向与三个右对齐标签。起笔基线抬高 0.508 mm，保留线端和原方向，补上开关的两个混合大小写字段。核验标题、可见文字、隐藏属性及块内引脚。独立重算五个本地焊盘与一个远端供电焊盘的关系，六项编辑的 64 个子集仅全选恢复。这个结果只覆盖登记的候选集。
3. 本机已有八份实机回执时，直接做第 4 步。需要新实机验证时，先确认工作件、授权和目标摘要，按 [33 号隔离顺序](#p391-多页触点与双三臂复核)执行。每次只派发一个明确的 `pnpm live-smoke --engineering` 工序。以受损 DXF 另存，复开核对后在第 1 步投影命令末尾加 `--bind <本次运行的 sheet-1/dwg-save>`，用本次生成的原生六项端点计划修复。撤销只能用该修复件的逆计划，洁净参考从独立的 DXF 另存。复开各版以 `--check <保存目录> --version before|fixed|restored` 校验，洁净版用 `fixed`。四次打印均单独使用 `--proof-window -12,-12,275,192 --proof-monochrome`。状态不明时先核对回执，不重派。
4. 在保有本机资料时执行 `python -B benchmark/eagle_acceptance.py H 34`。核对 [整图](eagle_acceptance.py)、[四角与打印文字](eagle_switch_plot.py)和[电路文字交叉](eagle_switch_contacts.py)。未编辑线纵向跨度只有 33.02 mm，按已知框边补四角校准，核对全部 36 条线。字形摘要从首张原生校样归一化，作用是检出后续变动，同版印刷适用。既有两处文字穿框会保留为复核项。
5. 仅对已登记的 `.cader/runs/p395-20261229/holdout` 执行 `node benchmark/eagle_agent.mjs p395-20261229 34 <修复运行短名> <修复件摘要>`。结果先安排 `review_text_crossings`。旧 33 号回执不接受新版本的计划和图纸。此处验证只读工具、原生复开及校样，未启用真实模型，不签认物理接线。

## P3.96 五向开关净距与独立四臂诊断

[工作项 #32](https://github.com/codesknight/Cader/issues/32)。35 号沿用 [34 号已登记的原理图和配板](#p395-五向开关副本核验)，属于揭盲后复验。两版共用同一组双三臂损伤，投影标题、文字位置、修复计划和回执按批次隔离。保留 34 号的两处穿框警告及首轮四臂试验的拒绝记录。

1. 下文用 H 表示 `.cader/runs/p396-20261229/holdout`，执行时替换为实际路径。有完整回执时直接从第 3 步复核。首次生成时按 34 号相同目录结构放置原始文件，确认 `H/new/35` 不存在，再用含 corpus 依赖的项目 Python 执行 `python -B benchmark/eagle_projection.py H/public p396-35 H/new/35`。[新投影](eagle_switch_layout.py)把 S1 块内小号 GND 左移 0.762 mm、上移 0.127 mm，JP1 位号在世界坐标下移 1.143 mm，标题为 P3.96。两处文字在生成投影时定位，不需对已有 DWG 的块定义执行编辑。
2. 仅在获准进行实机验证时，按 [34 号第 3 步](#p395-五向开关副本核验)经 `pnpm live-smoke --engineering` 操作全新隔离件。使用本版命令加 `--bind` 绑定受损件，计划只含两个三臂接点的六个线端。以本次逆计划撤销，另存独立洁净件。四态逐次复开、检查和打印，窗口均为 `--proof-window -12,-12,275,192 --proof-monochrome`。保留四份保存回执、四份校样回执及其关联运行目录。未知结果先对账，禁止重放。
3. 运行 `python -B benchmark/eagle_acceptance.py H 35`。受损、修复、撤销、洁净四态分别匹配 31 对焊盘关系中的 17、31、17、31 对。核对 36 条线及六个端点，中央四臂不变。受损与撤销、修复与洁净两组均须通过 3804 个实体的几何与文字位置比对，72 和 144 dpi 的两组像素差均为零。损伤与修复之间的变化另查矢量路径。
4. [纸面检查](eagle_switch_contacts.py)在每张校样的电路区核对 47 组 SHX 文字、244 条笔画路径和 693 段直线。两处移位须保持字形且位于对应外框正确一侧。扣除双方半线宽后，两处保守净距均须达到 1 pt。本版四张校样的电路区均无文字穿框或触碰，GND 与 JP1 的净距分别为 1.26 和 1.32 pt。模型空间算得的约 230、267 µm 只用于 DXF 布局检查。
5. [中央四臂诊断](eagle_supply_cross.py)另用同版原理图的一处独立损伤。只从受损 XML 识别四个自由端和两处次级分叉，再用[后验检查](eagle_supply_cross_checks.py)对照原件、配板及逆操作。此试验由 18/31 恢复到 31/31，不能与第 3 步相加。16 个端点子集和 15 种四臂分组各有两种满足本地焊盘，计入远端供电后各剩一种。另有 16 种线段表示均满足配对，仅一种逐字节还原原件。诊断保留 `bounded_candidate_only`，不输出写入计划。
6. 运行 `node benchmark/eagle_agent.mjs p396-20261229 35 <修复运行短名> <修复件摘要>`。当前编号为 9 至 35。使用本版修复运行的目录末级名及修复 DWG 的 64 位小写十六进制 SHA-256。确定性只读复检从 `check_label_clearance` 开始，核对 `switch_tee.contacts` 下以千分之一磅计的两处净距 1260、1320。另按 `compare_supply_partitions` 与 `check_secondary_forks` 复核 `supply_cross`。不得把 `scoped_match` 用作写入许可、现场通断证明或工程签认。

以下离线测试使用已安装的项目环境和已构建的 Node 测试，不调用真实 CAD 或付费模型。

```powershell
python -B -m pytest -q cader-mcp/tests/test_eagle_switch_layout.py cader-mcp/tests/test_eagle_switch_contacts.py cader-mcp/tests/test_eagle_supply_cross.py cader-mcp/tests/test_eagle_tee_acceptance.py
node --test dist/tests/unit/repair-review.test.js
```

## P3.97 远端异网交叉与板侧图例

[工作项 #32](https://github.com/codesknight/Cader/issues/32)。本节复用[材料清单](#材料与许可)中 Cleveland Music Co. 的 [Hothouse 固定版本](https://github.com/clevelandmusicco/open-source-pedals/tree/d128145407931f273000ef2ec0bb7d3c7c7a1ada/hothouse/eagle)。这是揭盲后的跨工程对照，保留原有拒绝记录。仅在本机准备同版 `hothouse-no-branding.sch` 和 `hothouse-no-branding.brd` 两份原件，放在下例目录。保持原始字节，避免转换换行、使用链接或覆盖已有资料。

在仓库根目录使用项目的锁定 Python 环境和已构建的 Node 包。PowerShell 示例按原理图、配板顺序计算两个不同的 64 位小写十六进制 SHA-256。请对照 [eagle_peer_review.py](eagle_peer_review.py) 的 `SOURCE_SHA256` 和 `BOARD_SHA256`，不传内存损伤摘要 `DAMAGE` 或出版图摘要。

```powershell
$dir = ".cader/runs/p397-20261229/holdout/public/open-source-pedals"
$sch = (Get-FileHash -LiteralPath "$dir/hothouse-no-branding.sch" -Algorithm SHA256).Hash.ToLowerInvariant()
$brd = (Get-FileHash -LiteralPath "$dir/hothouse-no-branding.brd" -Algorithm SHA256).Hash.ToLowerInvariant()
python -B benchmark/eagle_power_review.py snapshot p397-20261229 $sch $brd
python -B benchmark/eagle_power_review.py inspect p397-20261229 $sch $brd
node benchmark/eagle_power_agent.mjs p397-20261229 $sch $brd
```

[Python 入口](eagle_power_review.py)的 `snapshot` 验证两个原件并返回含 `scope=supply_peer` 的绑定。`inspect` 另返回 `observations`，其四组结果对应 [只读 Agent](eagle_power_agent.mjs) 的 `supply_peer`。可分别用 `python -B benchmark/eagle_power_review.py --help` 和 `node benchmark/eagle_power_agent.mjs --help` 查参数。

| 结果 | 复核内容 |
| --- | --- |
| `traces` | 首先执行 `review_unassigned_pad_touch`。一个无信号、无引脚映射的矩形焊盘与同器件共享地网焊盘的同层包络相切。此项独立于原理图两条引线交叉。用[板上走线](eagle_peer_routes.py)核查 6 个供电端、19 条走线和 2 个过孔。共享地网的 33 个焊盘中，19 个命中显式端点，14 个没有。 |
| `schematic` | 复核[远端交叉](eagle_supply_peer.py)。两条异网引线各有一个供电口和一个物理端，分别接到同一器件的不同引脚。交点位于两线内部且无标记。供电侧引脚有板上走线端点，地网侧没有。地网共 22 段，其他段另有 7 处交叉。 |
| `inventory` | [eagle_board_legend.inspect(schematic, board)](eagle_board_legend.py)核对 51 个器件和 53 个板侧元件。板侧独有的两包图例分别含第 21 层单多边形，以及第 47 至 49 层的 86 条线、38 个圆、8 个尺寸和 3 个文字。逐项查验专用库、封装、引用、层与几何，排除图例中的铜、孔、接点和未知子项。共核对 171 个放置焊盘，155 个显式关联 44 个信号。旧清单只排除一包，仍差一个元件。 |
| `trial` | 在内存重建第六处四臂故障。只从受损原理图提出候选，再与原件和配板核对。匹配关系由 675/688 回到 688/688，原有交叉未改变。16 个端点子集与 15 种分组各有两个符合本地条件，计入远端后各剩一个。16 种等效表示中仅一种逐字节还原。 |

第 16 层只用 12 个轮廓顶点的连弦围成多边形。6 个供电和 33 个地网焊盘中心的投影都在其内部。该对照未重建圆弧、实际铺铜或绝缘间距。另有一条零长走线位于两个目标信号以外，专用检查要求该点恰有两个同网、同层、同宽且方向相反的邻接线端。只在内存副本中处理这条记录，通用走线入口仍拒绝。

Python 检查失败时退出 1 并提示 `unverified`。Node 参数不合法时退出 2，绑定或证据不符时退出 1。Node 退出 0 表示确定性 DSH 流已完成一次只读派发，并返回 `needs_evidence` 与 `mapping=refused`。按 `review_tasks` 核对焊盘相切、共享地网、远端引脚、无标记交叉、分组、图例和同版资料。本流程不调用 CAD 或付费模型，不授权写入，也未验证物理导通、绝缘、铺铜或工程签认。

## P3.98 双面轮廓与孤立过孔

[工作项 #32](https://github.com/codesknight/Cader/issues/32) · [材料与许可](#材料与许可)。使用已经登记的两对原始资料复验，保留两批首次成绩。将以下文件按原始字节放在 `.cader/runs/p398-20261229/holdout/public/` 下的对应子目录。不要覆盖其他批次的原件或使用链接。

| 版本 | 本机子目录及文件名，分别取 .sch 和 .brd | 接口和观察 |
|---|---|---|
| [SparkFun 陀螺仪板](https://github.com/sparkfun/Gyro_Breakout-LPY503AL/tree/6293e034e962cd9ccbc718bb12b840d01dd280fa/Hardware) | `Gyro_Breakout-LPY503AL/SparkFun_Gyro_Breakout-LPY503AL` | [eagle_island_review](eagle_island_review.py) 复核五脚器件、走线和过孔 |
| [Cleveland Music Co. Hothouse](https://github.com/clevelandmusicco/open-source-pedals/tree/d128145407931f273000ef2ec0bb7d3c7c7a1ada/hothouse/eagle) | `open-source-pedals/hothouse-no-branding` | [eagle_pad_touch](eagle_pad_touch.py) 复核上一批的一处未分网焊盘 |

在仓库根目录使用项目 Python 环境及已构建的 Node 包。可只选择其中一对。第一对的两个摘要对照 `eagle_island_review.py`，第二对沿用 `eagle_peer_review.py` 中的原件摘要。两种模式均不接收 PDF。

```powershell
$root = ".cader/runs/p398-20261229/holdout/public"
$names = @("Gyro_Breakout-LPY503AL/SparkFun_Gyro_Breakout-LPY503AL", "open-source-pedals/hothouse-no-branding")
foreach ($name in $names) {
    $sch = (Get-FileHash -LiteralPath "$root/$name.sch" -Algorithm SHA256).Hash.ToLowerInvariant()
    $brd = (Get-FileHash -LiteralPath "$root/$name.brd" -Algorithm SHA256).Hash.ToLowerInvariant()
    python -B benchmark/eagle_power_review.py snapshot p398-20261229 $sch $brd
    python -B benchmark/eagle_power_review.py inspect p398-20261229 $sch $brd
    node benchmark/eagle_power_agent.mjs p398-20261229 $sch $brd
}
```

- **供电内交。** [eagle_supply_pair.inspect](eagle_supply_pair.py) 单独接收原理图字节。两条供电支路各接一只物理脚和一个供电符号。用两网的分支结构区分两侧。五脚器件余下三脚各有独立标签引线，也与分支供电网相交。遇多个候选或额外接触时拒绝选择。交叉不增加接点。
- **走线分量。** `supply_islands.board` 按层和相同端点构图，只有显式过孔提供跨层边。供电侧 14 条边分别去除都会影响六端可达性。共享地侧的分量按焊盘、走线、过孔计为 (3,2,0)、(1,1,1) 及三组 (0,0,1)。原先从端点出发的检查仍会拒绝。两个矩形同时包住全部 58 个焊盘中心，这一条件不判定铜覆盖。三个附加信号在设计中共八对，其中六对有显式走线通路。一只通孔在上下层分别处于不同树，检查不补入假想镀孔边。
- **焊盘共边。** `pad_touch` 先核对封装及引脚，依据三条独立信号的端点核对姿态，再比较 90 个顶层矩形焊盘的 4,005 对关系。仅一对共边，长 1,000 µm，重叠面积为零。其余配对的最小间隙为 300 µm。文件内 127 µm 仅用作比较值。结果不证明工艺符合性、设计意图或实物导通。
- **Agent 读取时序。** `eagle_power_agent.mjs` 和 `eagle_agent.mjs` 都在运行前、工具交付观察前、运行时清理后复核绑定。只读派发仍为一次。第二次核对不符会阻止工具交付，清理期间的变更会阻止最终确认。返回 `unverified` 时不采纳中间观察。这里没有发起 CAD、修复或模型服务请求。

## P3.99 新工程首测与整板分层核对

本节为离线 Python 复验。只使用本机已有的公开版本，保持原始字节。未随代码分发设计文件或派生图。

- 新工程由 OpenEVSE 发布，见 [OpenEVSE_PLUS v6.5.1](https://github.com/OpenEVSE/OpenEVSE_PLUS/tree/36abfe2cfb95c7b80b22b3f91f8e871537d80b83/OpenEVSE_PLUS_v6.5.1) 与[署名及许可说明](https://github.com/OpenEVSE/OpenEVSE_PLUS/blob/36abfe2cfb95c7b80b22b3f91f8e871537d80b83/README.md)。登记许可为 [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/)。按 `OpenEVSE_PLUS/OpenEVSE_PLUS_v6.5.1` 存放同名原理图和板图。上传、转换换行或另存均不属于本次复验。
- 旧工程沿用 [P3.98 的 SparkFun 配对](#p398-双面轮廓与孤立过孔)。[逐层核对](eagle_layer_audit.py)将 58 个物理焊盘与 68 个面位置分开计数，逐网检查端点树和过孔。2,145 个等层数重分配中，137 个保持逐焊盘的接线次数，46 个还保持逐面过孔次数，但这 46 个都有多余悬空叶。不能据此判断覆铜或焊孔电镀。

在仓库根目录执行以下命令。若只核对一对，可移除另一行元组。两个入口均在解析前核实本次原件摘要。

```powershell
$root = ".cader/runs/p399-20261229/prospects/inputs"
$prior = ".cader/runs/p398-20261229/holdout/public"
$python = "cader-mcp/.venv/Scripts/python.exe"
@'
from pathlib import Path
import sys
sys.path[:0] = ["benchmark", "cader-mcp/src"]
import eagle_p399 as trial
import eagle_layer_audit as layers
for mod, folder, stem in [
    (trial, sys.argv[1], trial.NAME),
    (layers, sys.argv[2], "Gyro_Breakout-LPY503AL/SparkFun_Gyro_Breakout-LPY503AL"),
]:
    result = mod.inspect(*[(Path(folder) / (stem + suffix)).read_bytes()
                           for suffix in [".sch", ".brd"]])
    print(result)
'@ | & $python -B -I -S - $root $prior
```

[复验器](eagle_p399.py)按原有四臂接点分别重建损伤，核对已登记的三份损伤摘要及旧方法拒绝，再判定回补及逆向操作是否与原文完全一致。该复验发生在揭盲后。原盲测预测与配板评分分开执行，结果见[测试记录](../docs/development/testing.md#p399-新工程首测与整板分层核对)。

[六端定位器](eagle_six_tree.py)的 `inspect(damaged)` 只接收有缺口的原理图字节。`simulate(damaged, board)` 另取配板原件，返回内存候选、四项编辑和计数。要求单处故障、两个明确的次级三臂，物理脚分布为 3+1+1+1 或 2+2+1+1，16 种组合的逐对关系与端数预测相符。只有前一种分布在本次新工程上取得精确逆补。另一种有合成测试。

[未布线检查](eagle_route_gap.py)允许单独描述另一网络上的一条 19 层标记。该网 16 个触点同属显式主树，另有一条无端子短线。标记和短线中心线在一只表贴焊盘内，短线名义外缘仍可超出焊盘。标记不作导线。返回的六端证据只适用于目标网，整板仍待核。全部入口均不生成 CAD 写入、投影或工程签认许可。

## P3.100 四臂分项诊断与只读规划

沿用 [OpenEVSE 的登记版本、署名及许可](#p399-新工程首测与整板分层核对)。本轮只复验已揭盲样本。将同版两个文件的独立副本置于 `.cader/runs/p3100-20261229/holdout/public/OpenEVSE_PLUS/`。文件名保留 `OpenEVSE_PLUS_v6.5.1.sch` 和 `OpenEVSE_PLUS_v6.5.1.brd`，不转换行尾、不用链接。安装项目依赖并执行 `pnpm build` 后，在仓库根目录运行以下命令。

```powershell
$root = ".cader/runs/p3100-20261229/holdout/public"
$stem = "$root/OpenEVSE_PLUS/OpenEVSE_PLUS_v6.5.1"
$sch = (Get-FileHash -LiteralPath "$stem.sch" -Algorithm SHA256).Hash.ToLowerInvariant()
$brd = (Get-FileHash -LiteralPath "$stem.brd" -Algorithm SHA256).Hash.ToLowerInvariant()
$python = "cader-mcp/.venv/Scripts/python.exe"
& $python -B benchmark/eagle_power_review.py snapshot p3100-20261229 $sch $brd
& $python -B benchmark/eagle_power_review.py inspect p3100-20261229 $sch $brd
node benchmark/eagle_power_agent.mjs p3100-20261229 $sch $brd
```

[只读复验](eagle_branch_review.py)先用 [P3.99 评分器](eagle_p399.py)复核原件和三个既有损伤摘要，再仅据原理图重建三次注入。以下两项观察单独接收受损原理图及配板，均不返回编辑。受损样本的对象身份及位置不会交给 Agent。

- [第一处](eagle_ground_leaves.py)四个本地脚分为 2、1、1，第四臂只有供电符号。局部缺 5 对关系，另缺 4×46 对远端关系。18 条单线叶来自 17 个器件，与本地合计 22 个焊盘可复核封装。其余 13 段 28 脚只计声明成员。18 叶加本地共缺 77 对，仅接回三条物理臂后仍缺 72 对。该网未列显式走线，保留铺铜与导通疑问。
- [第二处](eagle_double_supply.py)保留两条相同的接点记录。只看三个本地脚有两种接回组合，加上一个严格远端叶后，16 个子集和 15 种端组各剩一解。分开考虑两个对象时，16 种归属中仍有两解。全网缺 42 对，仅接回物理臂仍缺 39 对。唯一一条 19 层标记在同网另一段，不作导线。
- 第三处沿用 [六端树](eagle_six_tree.py) 的内存对照。三个试验各自由洁净原件构造，不能累加缺失数。Agent 以同一条未布线记录校验第二、三处的观察，仍不认定整板完整。

两次读取若发现版本变更或记录不全，优先核对两份独立副本及授权。命令输出、六项任务及退出码见[中文手册](../docs/cli/README.zh-CN.md#p3100--复核三处四臂试验)。

## P3.101 功能引脚与出版笔画

两组试验仅用于已揭盲版本的对照。先按 [P3.82](#p382-偏移网标与六层板证据) 在 `.cader/runs/p382-20261229/holdout/public/` 放置 Watterott 原件三份，保留署名与 CC BY-SA 4.0。按 [P3.100](#p3100-四臂分项诊断与只读规划) 放置 OpenEVSE 的原理图和配板，来源与许可见 [P3.99](#p399-新工程首测与整板分层核对)。在仓库根运行以下离线分析。两个函数只接收原始字节，版本不符即停止。

```powershell
@'
from pathlib import Path
import sys
sys.path[:0] = ["benchmark", "cader-mcp/src"]
import eagle_display_inventory as source
import eagle_pin_witness as page
import eagle_p399 as trial

def read(folder, name, types):
    root = Path(".cader/runs") / folder / "holdout/public"
    return [(root / (name + "." + ext)).read_bytes() for ext in types]

print(page.inspect(*read("p382-20261229", page.NAME, ("sch", "brd", "pdf"))))
print(source.inspect(*read("p3100-20261229", trial.NAME, ("sch", "brd"))))
'@ | uv run --project cader-mcp --locked --group corpus python -I -B -
```

[第一项](eagle_pin_witness.py)在 Watterott 图对上核对 154 个已接焊盘。用 97 条线配准 PDF 首页，按实例变换得到 195 条有方向的引脚跨度。[独立读页](eagle_pin_paper.py)只看跨度和矢量笔画，不接收引脚名、网名、功能或候选序号。将 48 个实心接点逐一对应后，区分 193 条整长线与两条接空心圈的短线。最后回查两支功能脚、各自的符号边界、接点、焊盘与所属网络。输出长度字段后缀 `mpt` 表示千分之一 PDF 点。半径试算在图纸坐标中以微米为单位。0.12 和 0.15 点是本次灵敏度试算的两个阈值，不能用于放行其他图纸。

[第二项](eagle_display_inventory.py)在 OpenEVSE 的 176 个放置实例上复核引脚声明、实例标注、偏移网标、笔宽及接点。唯一显式功能脚在试验树外。图层 93 源端不可见，不能单凭层开关认定最终印刷中没有引脚笔画。

另查了 Chris Howell 同目录的 [OpenEVSE v6.5 单页](https://github.com/OpenEVSE/OpenEVSE_PLUS/blob/36abfe2cfb95c7b80b22b3f91f8e871537d80b83/OpenEVSE_PLUS_v6.5.1/OpenEVSE_v6.5.pdf)。题栏标注 `CC SA BY 4.0`，与仓库说明分列。该页展示板件照片与连接器引脚，无法核验 v6.5.1 的原理图笔画。该页不用于上述脚本，也不作版次、线芯或导通依据。

## P3.102 六端树四态复验与属性归属

沿用 [P3.99](#p399-新工程首测与整板分层核对) 的公开 OpenEVSE 原件与许可，按 [P3.100](#p3100-四臂分项诊断与只读规划) 放置图对。这个基准只测第三处既有故障。两份原件必须是登记字节，读入后只在内存写出、解析 DXF，返回汇总。在已准备好 corpus 依赖的仓库根目录执行以下命令。

```powershell
@'
import json
import sys
from pathlib import Path
sys.path[:0] = ["benchmark", "cader-mcp/src"]
import eagle_p399 as edition
import eagle_six_replay as replay

base = Path(".cader/runs/p3100-20261229/holdout/public")
def read(ext):
    return (base / (edition.NAME + "." + ext)).read_bytes()

print(json.dumps(replay.inspect(read("sch"), read("brd")), indent=2))
'@ | uv run --project cader-mcp --locked --group corpus python -I -B -
```

[四态复验](eagle_six_replay.py)先核两份原件，按原顺序分别重建三处损伤。第三处的[定位器](eagle_six_tree.py)只看受损原理图，随后加入配板证据。另用原件评估精确补丁和逆向还原。前两处的供电证据和重合接点疑问不变。

- `matched_pairs` 依次是受损、修复、撤销、独立洁净对照的同网端子对命中数，预期为 1,936、1,948、1,936、1,948。[端点核对](eagle_six_topology.py)从 10 条线、6 个触点与 3 个接点复算端组。按中央四线在源 XML 中的先后次序从低位编号，`subset_missing_pairs` 第一个元素对应全不补，最后一个对应全部补。只有最后一个元素为零。
- [逐对象比较](eagle_six_delta.py)要求 2,541 项中恰有 4 个 LINE 各变一个平面坐标。属性的物理属主与逻辑归属分开核对。对重新解析的对象核对顺序、导出组值及选定表项。图层与[文字复核](eagle_six_display.py)按源实例检查 340 个模型文字、208 个块内文字和 176 个隐藏标识。两条同位置接点记录各保留自己的身份。
- 导线端点绑定只收唯一模型导线、有限平面坐标、一个已知端名和单轴位移。存在多余字段、目标冲突或零长度结果时停止。历史实机对照允许源坐标与读数相差至多 1e-8 个图纸单位。此内存试验在绑定前后另核精确浮点值。
- 功能脚的显示、实际线宽和印刷效果均待验证。此处按既有图层约定检查几何，未采用其他工程的圆圈半径。独立洁净态与受损态使用同一种构造器，仍须同版外部资料复核。正例不授予 DWG 输出、修复或工程签认。

另有一项独立的[合成属性链检查](native_attribute_chain.py)。复测命令为 `uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_native_attribute_chain.py`。先在合成对象图中固定每个引用、子属性及终止记录的预期，再与两次 AC1032 二进制写出的组 330、链内归属、次序及显式锁位比较。组 280 缺失单列，不能补零。该基准不接收用户 DWG，不用作原生读取失败后的替代通道。

## P3.103 六端树复验接入只读规划

沿用 [OpenEVSE 已登记版次及许可](#p399-新工程首测与整板分层核对)。在 `.cader/runs/p3103-20261230/holdout/public/OpenEVSE_PLUS/` 下放入 `OpenEVSE_PLUS_v6.5.1.sch` 和 `OpenEVSE_PLUS_v6.5.1.brd` 的独立普通副本。保留原字节，禁用链接。准备好 Node 依赖和 Python 的 corpus 组后在仓库根目录执行。

```powershell
pnpm build
uv sync --project cader-mcp --locked --group corpus --inexact
$campaign = "p3103-20261230"
$stem = ".cader/runs/$campaign/holdout/public/OpenEVSE_PLUS/OpenEVSE_PLUS_v6.5.1"
$sch = (Get-FileHash -LiteralPath "$stem.sch" -Algorithm SHA256).Hash.ToLowerInvariant()
$brd = (Get-FileHash -LiteralPath "$stem.brd" -Algorithm SHA256).Hash.ToLowerInvariant()
$python = "cader-mcp/.venv/Scripts/python.exe"
& $python -B benchmark/eagle_power_review.py snapshot $campaign $sch $brd
& $python -B benchmark/eagle_power_review.py inspect $campaign $sch $brd
node benchmark/eagle_power_agent.mjs $campaign $sch $brd
```

[Python 入口](eagle_power_review.py)按本批目录和双摘要重读原件。`snapshot` 只核绑定，`inspect` 另运行[第三处四态复验](#p3102-六端树四态复验与属性归属)。[Agent](eagle_power_agent.mjs) 独立执行一次复验，无需先运行前两条诊断命令。旧批次 `branch_diagnosis` 和本批 `six_terminal_replay` 共用原始字节，各自的绑定与回执不能互换。

[规划代码](../packages/profile/src/board-observations.ts)按中央四线在源文件中的次序核对 1、1、3、1 个端子的分布。任意两臂之间若断开，缺失的端子对数等于两臂端子数的乘积。先按此规则独立计算 16 个组合，再逐项比对内存读回结果。四臂全部断开时缺 12 对。第三臂独缺时丢失 3 × 3 = 9 对，故优先核查其两个次级接点。其余各臂独缺时丢失 1 × 5 = 5 对。顺序号只用于这次复核，不能拿来定位 CAD 对象。

在 `needs_evidence` 下，`mapping=matched` 只表示原理图与配板清单相符。`review_tasks` 不带写入参数。显示、原生复开和整图打印仍需另验，另一信号的未布线段也未消除。故障一与二沿用 [P3.100](#p3100-四臂分项诊断与只读规划) 的结论。若报告 `unverified`，丢弃先前观察，核对输入和依赖。更多输出说明见[中文手册](../docs/cli/README.zh-CN.md#p3103--复核第三处六端树)。

另有[合成属性内容比较](native_attribute_values.py)，以 [P3.102 属性链](native_attribute_chain.py) 和另一份导出前固定的清单为前提，复测命令为 `uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_native_attribute_values.py`。比较选定块成员、次序、文字、标签、位置、标志与线段端点。组 280 缺失仍单列。两侧改动相同字段时，另报其新值是否也相同。仅改属性字高的两个对照说明，所选字段无差异仍不能证明完整保真。未解析异常 DWG 的缺失目标。

## P3.104 原生属性归属与文字锚点

沿用 [35 号](#p396-五向开关净距与独立四臂诊断) 的原投影、八份回执及其引用的运行目录。仅限本机已有资料。安装 corpus 依赖并完成 `pnpm build` 后，可在仓库根目录运行。

```powershell
$campaign = "p396-20261229"
$fixed = Get-Content -Raw -Encoding utf8 ".cader/runs/$campaign/holdout/new/35/fixed.log" | ConvertFrom-Json
$run = Split-Path -Leaf $fixed.runDirectory
$sha = $fixed.sheets[0].dwg_sha256
node benchmark/eagle_agent.mjs $campaign 35 $run $sha
```

[只读 Agent](eagle_agent.mjs) 仍支持 9 至 35 号。`snapshot` 重核各文件和绑定。`inspect` 的[复核入口](eagle_recheck.py)在同一批字节上另做[原始属性链检查](eagle_native_chain.py)。两份 ASCII 投影分别对应受损和洁净版。已有二进制读回包含四次保存、修复和撤销各自的输入、四次打印输入。它们由八次历史运行产生。

- 限定每个模型空间 INSERT 对应一个 ATTRIB 和一个紧邻的 SEQEND。按顺序与身份核对这三个对象。ASCII 原投影中的属性实体属于布局，终止项属于该实例。既有原生导出的两个子项均属于该实例。组 66、属性隐藏位及两个不同位置的 280 都单独核对。解析后的归属值不能替代原始组 330。
- 对照插入变换、正向块名与导出反向引用，核对标签、属性内容、层、位置和字高。线段端点变动仍交给原有修复及撤销检查。这套约束仅针对已登记的单属性投影，不能据此补齐异常图缺失的块目标。
- [文字锚点检查](eagle_native_text.py)另行研究 9 至 32 号首次读回。左对齐以组 10 为锚点，其余所测对齐使用组 11。已观测到的首点位移可能有多种解释，保留字形宽度未知。该检查不参与 Agent 的通过判定。
- [合成属性字高核验](native_attribute_height.py)独立固定属性定义及实例的身份与正字高，先核位置，再比 AcDbText 的组 40。只返回选中记录的计数。它没有直接读取 DWG，也没有测量实际印刷高度。

无历史原件时可仅跑合成测试。以下命令不启动 CAD 或模型。

```powershell
uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_native_chain.py cader-mcp/tests/test_eagle_native_text.py cader-mcp/tests/test_native_attribute_height.py
```

## P3.105 六端树双样件原生读回

[双样件核对](eagle_panel_text.py)用于六端树的单独校准件与预留的第二份样件。每份包括 119 条可见文字、6 个隐藏属性、6 个块参照与 6 条短方向线。两份同时冻结首次写出的 ASCII DXF 和每个文字句柄的语义。复开后另存 DXF 会改变原始属主组码。请保留初次写出的文件、源摘要、各自的原生保存与复开回执以及二进制读回。

- 对各自经过宿主核对的记录，分别构造 `Panel(source, native, source_sha256, native_sha256, roles)`。两个文件参数均为字节。`roles` 是源端已登记的文字句柄到语义的字典。先执行 `inspect(**vars(a))`，冻结观测，再读第二份。最后执行 `compare(a, b)`。光凭字符串长度不能替代精确键。左对齐只核对角色、原文、有效锚点和次点处理。
- [字体步幅对照](eagle_text_advance.py)另以 `inspect(**vars(a), font=font, font_sha256=pin)` 核单件，对第二件也要独立执行。仅限已登记宿主提供的可信本地 TXT 单线字体字节和事先核好的摘要。9 至 32 号历史记录用相同关键字，不传 `roles`。禁止将图纸附带的未知字库交给此离线检查。合成测试自建简化字体。
- 按水平对齐、宽度因子、角度和镜像还原首点位移。在这批字高为六个字体单位的样本中，用每个字符的笔尖前进量之和减去两个单位，再按字高缩放。这是观察得到的修正量，不能外推到其他字体。没有横向位移的记录单列。输出不包含文字、字库和位移向量，也不给出字体实际加载、印刷或修复许可结论。

[异常读取](../cader-mcp/src/cader_mcp/native_truncation.py)另行核对导出前缀。只有能区分实体属主、反应器与关联 HATCH 边界来源，并且子项链完整时，才允许提供截断位置。下列测试均离线运行，覆盖两类检查。

```powershell
uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_native_text.py cader-mcp/tests/test_eagle_panel_text.py cader-mcp/tests/test_native_truncation.py cader-mcp/tests/test_native_truncation_owner.py
```

## P3.106 六端树整图原生往返

[实施记录](../docs/development/2026-12-30.md#p3106-六端树整图原生往返) · [证据与限制](../docs/development/testing.md#p3106-六端树整图原生往返)

在仓库根目录运行以下离线专项。测试使用合成材料，不需要真实工程文件或 CAD。

```powershell
uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_sheet_pair.py cader-mcp/tests/test_eagle_sheet_support.py cader-mcp/tests/test_eagle_sheet_text.py cader-mcp/tests/test_native_layout_survey.py cader-mcp/tests/test_native_dwg.py
```

对已揭盲第三处的实流复核使用 `eagle_sheet_pair.inspect(source, board, damaged, clean, a=a, b=b, font=font, font_sha256=font_sha256)`。前两项是已登记的独立工程资料字节。四个 `eagle_panel_text.Panel` 分别持有受损件、原版、标定 A 和 B 的输入、原生二进制读回、各自预登记的摘要与文字角色。字库内容和摘要来自受信本机记录。宿主先核对每份的来源、阶段、未改动的首次序列化、保存及复开回执。不要将待验字节自行算出的摘要当作预登记值。

- `eagle_sheet_support` 比较表头、样式、线型、图层、布局和块引用，`eagle_sheet_text` 比对文字的原始锚点、变换、同键重复项与字库校准。两图在这两个范围内相同。
- 成对复核另查物理链、块内相邻浮点值、导线的精确坐标、独立端对和逐对象差异。在内存执行四个端点的正反操作，对照每步结果。输出只供复核，不返回写入计划，不能证明实机修复、纸面效果、完整数据库或物理导通。

## P3.107 六端树四端受控修复与撤销

[实施记录](../docs/development/2026-12-30.md#p3107-六端树四端受控修复与撤销) · [证据与限制](../docs/development/testing.md#p3107-六端树四端受控修复与撤销)

以下专项在仓库根目录执行，使用离线合成件与模拟回执。

```powershell
uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_sheet_cycle.py cader-mcp/tests/test_eagle_sheet_revision.py cader-mcp/tests/test_eagle_sheet_reexport.py cader-mcp/tests/test_native_truncation_blocks.py cader-mcp/tests/test_native_block_graph.py cader-mcp/tests/test_native_failure_summary.py
```

复核已揭盲第三处的实机关联时，从可信记录装配 `eagle_sheet_cycle.inspect(source, board, damaged, clean, start=start, reference=reference, fixed=fixed, undo=undo, movement_digest=movement_digest, a=a, b=b, font=font, font_sha256=font_sha256)`。

- 工程资料、原始投影、校准样件及字库沿用前一阶段的输入。`start` 和 `reference` 为受损与原版两个 `Export`。每个导出包含登记 DWG、二进制 DXF 及各自摘要、调查、派发和回执。宿主先验证来源、实际文件、时间顺序、独立运行目录、主清单和各级回执。摘要取自相应登记。
- `fixed`、`undo` 是两个 `Edit`，各含本次输入重读及结果复开的 `Export`。另传完整原始计划字节及预登记摘要、原生回滚文件、命令载荷、暂存图、直接编辑派发及保存回执。`movement_digest` 对应绑定前的正向动作列表，不能用绑定后的列表或完整计划文件摘要替代。
- `eagle_sheet_revision` 检查授权范围、坐标、命令及原生正反计划。`eagle_sheet_reexport` 分别核对同一 DWG 的两份导出、独立原版与修复件、受损件与撤销件，以及受损件到修复件的来源。联合核验还检查跨次版本、调查顺序、实际回滚文件和整图逐行结果。
- 输出的 `observed_pairs` 按受损投影、修改前重读、修复复开、撤销前重读、撤销复开和独立原版排列。接口只读，不授予写入或工程签认权限。纸面、真实通断和未列入的数据库内容需独立复核。

## P3.108 六端树四态整页校样

[实施记录](../docs/development/2026-12-30.md#p3108-六端树四态整页校样) · [证据与限制](../docs/development/testing.md#p3108-六端树四态整页校样)

以下命令只运行合成数据和离线测试。无需 CAD、模型或实际图纸。

```powershell
uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_sheet_ink.py cader-mcp/tests/test_eagle_sheet_labels.py cader-mcp/tests/test_eagle_sheet_marks.py cader-mcp/tests/test_eagle_sheet_wires.py cader-mcp/tests/test_native_audit_binding.py
```

四态实机复核使用 `eagle_sheet_ink.inspect(damaged, clean, fixed, undo, moves=moves, font=font, font_sha256=font_sha256)`。此处只接受已登记的六端树、固定窗口、单页单色 A3 和所观察的原生导出及打印格式。

- 每个参数为 `eagle_sheet_wires.Proof(native, pdf, native_sha256, pdf_sha256)`。前两项是同次独立运行的原生二进制 DXF 和 PDF 字节。摘要从预先核对的回执读取。宿主先按上阶段的来源关系验证四份 DWG、时间顺序、窗口、驱动命令、原生重读、调查和独立目录。交换外观一致的校样再重算摘要会失去来源约束。
- `moves` 为独立源资料重建的四个正向动作的有序元组。字体字节及摘要与上阶段一致。`eagle_sheet_wires` 检查方向和笔组，`eagle_sheet_labels` 匹配整页文字及控制线，`eagle_sheet_marks` 核对圆、弧、三角面和点路径。纸面误差限仅适用于此打印配置。线和实心面顶点按 0.12 pt 核对，圆心 0.18 pt、半径 0.07 pt，弧控制点 0.24 pt。
- `raster` 的前两项覆盖 72 和 144 dpi 整页，后两项是接点周围 32 pt 见方的 1,152 和 2,304 dpi 局部。`exclusive_pixels_per_arm` 仅在局部计算，顺序同 `moves`。零表示该分辨率未取得完整内点。接口仅返回汇总，不落盘图像。核验失败时保留原始运行记录，不能据此重放或授权 CAD 写入。

## P3.109 六端树回执接入只读 Agent

[实施](../docs/development/2026-12-30.md#p3109-六端树回执接入只读-agent) · [测试](../docs/development/testing.md#p3109-六端树回执接入只读-agent) · [只读使用说明](../docs/cli/README.zh-CN.md#p3109--复核已保存的六端树修复)

在仓库根目录运行以下离线测试。测试不需要真实图纸、模型或 CAD。

```powershell
uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_ground_probe.py cader-mcp/tests/test_eagle_sheet_prints.py cader-mcp/tests/test_eagle_sheet_review.py cader-mcp/tests/test_eagle_sheet_cycle.py
```

**已登记工作区。** 需要现有 Node 构建产物及 `cader-mcp/.venv` 的锁定 corpus 依赖。索引为 `.cader/runs/p3109-20261230/holdout/index.json`。离线保管人须先独立核实全部来源和实机回执，固定索引字节及修复后 DWG 两个摘要。不要从待核文件自动生成信任依据。

- 索引为 `cader.sheet-cycle.v1`，只含 `schema`、`fixed_dwg_sha256` 和 `files`。后者按相对运行目录的路径映射到 SHA-256，含原理图、同版配板、本地 TXT 字库、两份校准样件、原始投影、实际回滚材料、四态打印输入和读回。读取器按登记角色确定路径，索引不能新增目标。每份材料先固定字节，再用同一份内容重算。
- `eagle_sheet_review.review(action, campaign, index_sha256, fixed_dwg_sha256)` 接受 `snapshot` 或 `inspect`，活动固定为 `p3109-20261230`。前者返回三个摘要，后者从原始材料重建修改、逆操作、端对和整页校样。完整材料及摘要由本机保管，仓库内的离线测试不能替代真实记录。
- `eagle_ground_probe.inspect(damaged)` 独立接收一份受损原理图的字节，先从导线和实例端点搜索四臂交点，再用供电符号、接点及远端单线叶核查。只返回候选计数和限制。多个交点、笔宽侵入、供电证据不足等情况拒绝。此探查与第三处的只读回执复核分开运行。

## P3.110 原生四臂定位与共享地网独立复核

[实施](../docs/development/2026-12-30.md#p3110-原生四臂定位与共享地网独立复核) · [测试](../docs/development/testing.md#p3110-原生四臂定位与共享地网独立复核) · [排障](../docs/development/bugs.md#p3110-假四臂与同数异对)

从仓库根运行脱敏专项。无网络、模型或 CAD 依赖。

```powershell
uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_ground_board.py cader-mcp/tests/test_eagle_ground_scope.py cader-mcp/tests/test_eagle_ground_trial.py cader-mcp/tests/test_eagle_native_arms.py cader-mcp/tests/test_eagle_native_contacts.py
```

在已安装 corpus 依赖的本地 Python 环境中从 `benchmark/` 导入以下模块。调用方先在独立登记中核实每份来源及版本。原件、坐标及原生几何只留本机。

- `eagle_native_arms.inspect(native, native_sha256=expected)` 接收一份登记的 AC1032 二进制 DXFOUT 和外部预期摘要。几何抽取限于 `eagle_native_contacts` 核实的二维块、图层与实体链。设备端排除、不同分量的叶端支持和精确的中心标记均满足时才报告候选。多处可行、标记冲突或无候选不能用于判定整图通过。
- `eagle_ground_scope.inspect(damaged)` 只看一份受损 EAGLE XML 字节，报告四端候选范围和原样退回情况。`eagle_ground_board.inspect(damaged, board)` 另对同版独立配板核实实际声明和显式路径。调用时不传原件或题号。
- `eagle_ground_trial.inspect(source, board)` 为已揭盲登记题的独立评分入口。先重建两份损伤并分别取得候选，随后逐字节核原件、回退，逐臂组合复读，再与配板观察对照。任何一处失配拒绝整组。各层的布尔结论只对应所在环节，单图定位器本身始终没有原件或配板证明。

这些接口只报告匿名汇总，不给出命令、端子、目标句柄或写权限。缺对属于原理图逻辑差异。重复标记、未布线提示、覆铜和实际线芯仍需独立依据。

## P3.111 共享地网分项复核与原生对照

[实施](../docs/development/2026-12-30.md#p3111-共享地网分项复核与原生对照) · [测试](../docs/development/testing.md#p3111-共享地网分项复核与原生对照) · [中文手册](../docs/cli/README.zh-CN.md#p3111--分项复核两处共享地网) · [English](../docs/cli/README.md#p3111--review-two-shared-ground-branches)

沿用 [P3.109 版本登记](#p3109-六端树回执接入只读-agent)、两个独立预期摘要及已构建的 Node 组件。仓库根目录的脱敏回归和本地研究入口如下。

```powershell
uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_ground_projection.py cader-mcp/tests/test_eagle_sheet_review.py cader-mcp/tests/test_native_alternate_read.py
node benchmark/eagle_sheet_agent.mjs p3109-20261230 <索引摘要> <修复件摘要> --ground
uv run --project cader-mcp --locked --group corpus python -B benchmark/native_alternate_read.py <工程运行短名> <对照短名>
```

- `--ground` 只能放在最后。Python 的 `eagle_sheet_review.py snapshot|inspect` 在相同位置接受该选项，快照增加 `scope=shared_ground`。模型不能选择路径、版本、范围或动作。旧范围的回执不能跨用。新增 `eagle_ground_projection.inspect` 要求宿主先核对同一登记中的六个角色，次序为受损、修复前、修复后、撤销前、撤销后、原版。其中受损、修复前及撤销后应定位到四臂。另两处是内存试验。
- 备用对照输入为两个不同的短名，首项 `engineering-UUID`，次项为另一个成功的 `engineering-UUID` 或 `alternate-UUID`。备用目录须含 `source.dwg`、`result.dxf` 及 `evidence.json`，后者仅含 `schema=cader.alternate-export.v1`、`source_sha256`、`export_sha256`。该声明只绑定字节。新增含 ACDSDATA 的 AC1032 路径仅适用于原生完成回执及已验证的单属性、模型空间导出类型。严格复核段、缩略图及控制关系。未识别结构不得降级推断块目标。
- 新损伤试验仅使用已登记、已揭盲的四批输入。使用全部原理图作为不应触发候选的对照。在无故障单页上枚举天然四臂，再独立按供电臂、三条局部臂、次级三叉和远端单线叶预筛。逐份封存候选后才比较配板。未通过不改原图，原始输出仅留本机。

## P3.112 远端异网交叉与双标记复核

[实施](../docs/development/2026-12-30.md#p3112-远端异网交叉与双标记复核) · [测试](../docs/development/testing.md#p3112-远端异网交叉与双标记复核) · [问题](../docs/development/bugs.md#p3112-远端单脚支路与直接属主)

在仓库根运行合成回归，无需图纸、CAD 或网络模型。

```powershell
uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_remote_board.py cader-mcp/tests/test_eagle_remote_crossings.py cader-mcp/tests/test_eagle_remote_supply.py cader-mcp/tests/test_eagle_remote_trial.py cader-mcp/tests/test_native_layer_direct.py
```

在获授权的隔离宿主内，`eagle_remote_supply.inspect(damaged)` 仅接收受损原理图字节。先封存其结果，再调用 `eagle_remote_trial.inspect(damaged, reference, board, expected=pins)`。三项摘要按受损、原件、配板次序由外部登记给出。不要在评分时用待核材料自行生成期望摘要。

该方法只覆盖已揭盲的特定供电结构。多线支路包含异网内交时，逐一核对两侧角色、第三线、接点和间距。另用独立单线证人检查漏接供电臂。评分重读全部 16 个子集，检查其余端点、原始标记和正反字节变化，再比较同版板图的显式路径。不能凭原理图恢复或板网声明推断实物通断。方法不输出补丁、不写图，也不改既有首测。实际资料仅留 `.cader/runs/p3112-20261230/`。

## P3.113 多焊盘逻辑针与分层复核

[实施](../docs/development/2026-12-30.md#p3113-多焊盘逻辑针与分层复核) · [测试](../docs/development/testing.md#p3113-多焊盘逻辑针与分层复核) · [排障](../docs/development/bugs.md#p3113-多焊盘端对虚增与属性声明缺席) · [调用](../docs/cli/README.zh-CN.md#p3113--复核多焊盘逻辑针与远端交叉)

在仓库根运行合成回归。离线 Agent 另需获授权的两组历史登记和本地 Python 环境。

```powershell
uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_contact_study.py cader-mcp/tests/test_eagle_multi_contact.py cader-mcp/tests/test_eagle_multi_lands.py cader-mcp/tests/test_native_instance_attributes.py
node benchmark/eagle_contact_study.mjs p3113-20261230 <multi-sha256> <remote-sha256>
```

只读六份固定文件。根目录为 `.cader/runs/p3113-20261230/cases/`。两个角色依次为 `multi`、`remote`，文件名由角色名分别加上 `-damaged.sch`、`-source.sch`、`.brd`。六份文件必须互异，每份小于 2 MiB。每组登记摘要按下列方法计算。

1. 从独立保存的版次与试题登记取出三项小写 SHA-256，按受损、原件、配板排序。不得从待验目录反向登记。
2. 将 `cader.branch-study.v1`、角色名、三项摘要各写为一行，用 ASCII 和 LF 编码，最后一行也以 LF 结束。对这五行求 SHA-256 小写十六进制摘要。
3. 宿主在三次快照和只读复核时各重读六份文件。某角色换版、互换文件、摘要不符或权限失效时均不得发布计划。复核的两类证据分别为多焊盘针的分层计数与远端交叉的可逆候选，不合计为修复数。

原生实例核验另用 `native_instance_attributes.inspect`，由获授权的宿主绑定 ASCII、保存与导出回执、实际导出及调查摘要。它只核对既有实例属性链，不补造缺失的属性定义，也不授权重试。

## P3.114 四臂端对的可辨性与路径依赖

[实施](../docs/development/2026-12-30.md#p3114-四臂端对的可辨性与路径依赖) · [测试](../docs/development/testing.md#p3114-四臂端对的可辨性与路径依赖) · [问题](../docs/development/bugs.md#p3114-共用边导致冗余失效)

```powershell
uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_contact_capacity.py
```

`eagle_contact_capacity.inspect(states, paths)` 用于已登记的离线观测。按索引 0 到 15 提供元组，每项为该四臂状态缺失键对的 `frozenset`。每个键是两个字符串组成的 `(part, pad)`，两个键按升序组成端对。四位分别表示接入的四臂，接入后缺失集合只能缩小，最后状态须为空。路径字典将端对映射到非空、无重复的整数边号元组。反向经过同一条边也要使用同一编号。宿主须事先独立核对版本、网络、端子与路径。

- 标签 `classes` 表示能区分的状态类数。`min_classes` 对应达到该上限的最小固定查询数。
- `min_full`、`min_drop`、`min_edge` 分别为正常、缺一次查询、缺任意一条边上的所有查询时隔离完整态的最小固定查询数。无法区分时返回 `None`。对应的 `choices_*` 给出最优组合数。
- 每态至多 4,096 对，最多 4,096 条路径，每条至多 256 步，总步数不超过 32,768。至多 18 个能改变观察结果的端对，超出时拒绝，不截断。模块不读文件、不输出键名，不给出实物通断结论、测量规程或写入许可。

## P3.115 跨工程四臂候选与独立评分

[实施](../docs/development/2026-12-30.md#p3115-跨工程四臂候选与独立评分) · [测试](../docs/development/testing.md#p3115-跨工程四臂候选与独立评分) · [问题](../docs/development/bugs.md#p3115-仅有本地供电与板端附加铜箔)

```powershell
uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_branch_trial.py cader-mcp/tests/test_eagle_branch_candidate.py cader-mcp/tests/test_native_prefix_controls.py
```

- `eagle_branch_candidate.inspect(damaged)` 只接收单份受损原理图字节。若四臂各有独立端子、全图缺失端对吻合且四个端点可逆，返回匿名统计。多解和证据不足抛出 `ValueError`。没有原件和板端输入，不输出编辑指令。
- `eagle_branch_trial.predict(source, observer)` 使用一份原理图，逐一产生完整输入、天然标记四臂的缩短样本和有阻挡的负控。宿主负责隔离，每次观察只能看见当次 XML。观察结果包含输入摘要 `sample`、状态 `refused`、`error` 或 `proposed`。提议还要提供候选原始字节与四项修改的 SHA-256，字段为 `candidate`、`edits`。后者按导线序号排序，编码为无多余空白的 ASCII JSON 数组，每项为序号和包含字段名、旧值、新值的数组。封存返回的私有记录后方可开板。
- `eagle_branch_trial.grade(source, board, sealed, expected=(a, b, c))` 依次核对三份字节和外部锁定的小写 SHA-256，独立重建试题。恢复原件和命中逆动作同时成立才计为精确。全量器件、封装和已接焊盘映射同步通过才计入 `exact_with_board_map`。分开报告不支持、误提议和技术失败。摘要本身不能证明取样先后与观察进程隔离。
- `native_prefix_controls.inspect` 接收已截断的 DXF、调查、两轮直接身份观测和各自摘要。只从截断前的完整同层引用选不同目标，核对选择位次和遍历位次。可选 `direct_controls` 及 `direct_sha256` 按函数说明比较两个直接目标，无法由包内容确认采集独立性。无修复、写入或通断权限。

## P3.116 本地供电四臂与显式板端路径

[实施](../docs/development/2026-12-30.md#p3116-本地供电四臂与显式板端路径) · [测试](../docs/development/testing.md#p3116-本地供电四臂与显式板端路径) · [问题](../docs/development/bugs.md#p3116-同网名称不能补足路径证据)

```powershell
uv run --project cader-mcp --locked --group corpus pytest -q cader-mcp/tests/test_eagle_local_supply.py cader-mcp/tests/test_eagle_branch_routes.py
```

`eagle_branch_candidate.inspect` 的 `local_supply_leaf` 表示只有一个本地供电入口、没有同网远端，供电臂仍有实体端子。供电符号必须是独立端点，不得与接点标记重合或另有标签。保留四臂缺失端对全量核查。

先封存单图观察，随后才可使用 `eagle_branch_routes.inspect(damaged, board, expected=(a, b, c))`。前两项是受损原理图和配板的原始字节。三个外部摘要依次绑定受损图、配板和独立原件。宿主负责验证来源、版本、观察隔离和登记时序。

- 函数在内存中核对恢复的原件、整份器件和封装清单、引脚及焊盘归网。先按图层和坐标还原连通分量，再比较目标网络。只支持 4 至 32 个单面贴装端子组成的显式无环网络。全图至多 1,024 个放置焊盘、4,096 条显式边，目标分量至多 256 条边。
- 每段导线或过孔单独视为一条边。逐一删除并重算两侧连通分量，返回受影响的原理图缺失端对数量上下限。额外支线、内交、孤岛、目标覆铜、未布线路径、身份不符或证据不足均拒绝。其他铜箔、工艺和实测没有得到全面验证，报告不允许写入或签认。

## P3.120 双题四臂只读复核

本地确定性 DSH 与 Cordis 入口见[中文手册](../docs/cli/README.zh-CN.md#p3120--分别复核两道四臂试题)及[英文手册](../docs/cli/README.md#p3120--review-two-separate-four-arm-trials)。本研究仅用于复核第 12 对资料中已经揭盲的两道独立试题，保留首次观察。

```text
uv sync --project cader-mcp --locked --group corpus
pnpm build
node benchmark/eagle_pair_study.mjs --help
node benchmark/eagle_pair_study.mjs p3119-20261230 <first-sha256> <second-sha256>
```

登记方预先核对版本及首测封存，登记目录限定为 `.cader/runs/p3119-20261230/cases/`，按顺序为 `source.sch`、`source.brd` 与 `observation.json`。前两份各小于 2 MiB，观察至多 4,096 字节。观察记录须为 `cader.four-arm.v1` 规范 JSON，含两个按原序登记的 `sites`。每题的外部摘要取下列六行 ASCII 的 SHA-256，各行末均有一个 LF，使用小写十六进制。

1. 固定字符串 `cader.branch-pair.v1`。
2. 第一题为 `first`，第二题为 `second`。
3. 原理图原始字节摘要。
4. 配板原始字节摘要。
5. 完整观察原始字节摘要。
6. 对应题目对象的规范 JSON 摘要，使用 `eagle_sheet_archive._canonical`。

摘要只核对材料绑定，登记来源和时间仍由外部保证。复核器从原图重建两个单题，逐项比对观察记录、完整恢复、逆操作、原件和阻挡拒绝，以及叠加损伤拒绝。每题枚举 16 个端点组合，检查端对及本地显式路径。整板路径仍被拒绝，单条共用边丢失可能影响多项端对观察。工具仅向 Agent 返回聚合事实。九项复核任务在运行时清理及最后一次授权快照通过后才发布，不能作为写入许可。

## P3.121 四臂分阶段复核

从仓库根运行，使用项目解释器，模块搜索路径加入 `benchmark` 和 `cader-mcp/src`。输入为单份原理图的原始字节。原入口 `eagle_branch_candidate.inspect(damaged)` 保留历史上界。对已获准的本地样本可显式调用 `eagle_branch_candidate.inspect_staged(damaged)`，成功仅返回聚合诊断，失败按原接口拒绝。两种入口都不接受配板、原件答案或写入指令。

分阶段入口先沿实际放置链检查符号，交点唯一后才检查器件变体、接线与焊盘展开。每类重复成本每轮不超过 8,192，重用同一库定义的不同实例独立计数。该值不能用来推算全程序的总步数。未使用的库定义、板端线路和现场通断仍需另核。参见[分阶段回归](../docs/development/testing.md#p3121-四臂复杂器件按实际放置计数)。

## P3.122 异网导线与端子检查

在项目解释器的模块搜索路径中加入 `benchmark` 与 `cader-mcp/src`。本地调用 `eagle_net_review.inspect(schematic)`，参数为一份有读取授权的原始 EAGLE XML 字节串。接口不读取配板、损伤答案或工作图。结果仅给出计数和只读边界，输入不支持时抛出 `ValueError`，不能将拒绝记为零风险。

- `overlapping_pairs` 为异网共线且重叠长度大于零的**导线记录对**。同一记录不得与自身配对。仅相交、端点相接、同网重叠均不计入。两侧、单侧和无见证三项按每侧是否有唯一放置引脚与单焊盘端点严格落在对侧内部统计。重复线会增加记录对数量。
- `bare_spans_between_nets` 表示某网仅有一个无端子、标记或标签的单线段，两端各与另一个不同网络的单一线端同位。段内不允许针脚、导线端点、接点或标签，不因无标记的内部穿越建立连边。
- 沿用单页和分阶段上限，最多 512 个已声明焊盘。所有同直线正长度重叠至多遍历 65,536 对，含同网。孤立跨度的重复保留点检查至多 262,144 次。结果不证明实物导通、短接或可以改线。参见[实测与反例](../docs/development/testing.md#p3122-第三批独立工程与异网重叠诊断)。
