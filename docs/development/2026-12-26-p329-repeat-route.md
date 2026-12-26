# P3.29 同图三处汉字对照接入对话复核

2026-12-26 · [#56](https://github.com/codesknight/Cader/issues/56) · Milestone 3 · [阶段记录](2026-12-26-p329.md) · [前次图像实验和反例](2026-12-26-p329-callout-reuse.md)

用户要求提高小字内容的可信度，并在日常 Agent 中保留可复核的依据。已揭盲密集开发页上有一处短标注，原灰度读数很有把握却读错一个汉字。同页另外两个位置的图像和读数能为复核提供线索。现在对话试写在 `text-trial/review-only.json` 中指出这一个字和两处对照位置。**原读数、试写队列和交付图纸均不变。**

## 只读条件

- `small_notes_geometry.review` 在对话路径选用 `with_triplets=True`。新增的 `small_notes_triplet.py` 复用同一批原图裁片，不重新定位窗口、不查历史识别结果、不增加识别请求。独立几何复核的默认返回格式保持原样。
- 只比较短中文标注。一个位置须通过既有 `left_bar` 几何检查，另一个位置的原始灰度置信度至少为 0.95，且原文与前者除疑似竖线外的文字相同。目标原文与这两处正文等长，仅差一个汉字。三处图像区域要两两分离，倾角差不超过 2°。有编号分歧、其他修改、竞争来源或共用窗口时放弃建议。超过 8 个候选组三处对照全部放弃，保留旧几何建议。
- 按实际墨迹估算正文宽高，要求 9 至 30 像素的墨迹高度和近似方形的字距。额外核实边界竖线确实穿出字高。对三对图像分别在原尺寸、0.75 倍和 1.25 倍下比较。每对每种尺度都须通过整行相关系数 0.65、分字平均 0.74、最差单字 0.55 的下限。三种尺度来自同一张图，不能算三次独立识别。
- Python 和 TypeScript 对字符范围采用相同的 U+3400–U+4DBF 和 U+4E00–U+9FFF。两端固定排除 59 个数字用字，按 CPython 3.11、Unicode 14 顺序枚举两个区间中满足 `c.isnumeric() or c == "两"` 的字符。本机脚本逐项比对了两个列表和范围。

## 回执与使用

`agent_note_spacing.py` 复验图像、读数、几何建议和对照组的绑定。新标记只含 `at`、`literal` 和 `bar`，分别表示目标字位、保留全部原文的对照行、含疑似竖线的对照行。三个索引都从零开始。[中文手册](../cli/README.zh-CN.md) 和 [英文手册](../cli/README.md) 提供读法，CLI 帮助也已同步。

仅在产生标记的 v2 行追加对应的三元组参与摘要。TypeScript 复核字位、同行关系、原文、数字、角度、区域分离和进程返回的整包摘要。v1 不能带新标记，旧 v2 的摘要不需重算。对照内容不进入模型上下文、试写实体、外层回执或交付判定。既有写授权、DWG 复开前置检查和失败不重放规则保持不变。

## 封存后独立计分

复放 P3.28 第二张已揭盲开发图在首次任务中的 PNG 和已封存识别结果。核对 1,280 条正交记录、160 条斜向记录和原始图纸回执，禁用识别器，生成的新附件单独封存，摘要前缀 `65b0509efed1`。随后才由单独评分脚本读取原生参考。三组都使用同一批 29 条斜向配对。

| 仅模拟人工采纳这些建议 | 原文全等 | 忽略空白后全等 |
| --- | ---: | ---: |
| 已有间隔建议 | 12/29 | 15/29 |
| 再计入原有两条几何建议 | 14/29 | 16/29 |
| 再计入一条三处对照建议 | **15/29** | **17/29** |

原有 14 个全等项均保留，没有无参考窗口发生变化。结果来自同一张开发图的模拟采纳，不能推断陌生图的命中率或自动写回效果。先前 30 个原文分歧对照仍保留，其中 14 个有参考，直接照搬对方原文会错 10 个。独立字体检索也未能确认本次分歧字。

在隔离的图像比较函数中，依次以其他标注裁片替换三处中的一处，264 次对照均未通过。另用空白或反色裁片替换的 6 次也全部被拒。其他裁片可能也是真实重复，以上用于检查图像条件是否生效，不能当作独立负样本误报率。

## 本机定向验证

从仓库根目录，使用既有虚拟环境和本机 Node.js 24.9.0。

```powershell
$q = '.cader/runs/p329-20261226/notes-thirteenth'
$py = 'cader-mcp/.venv/Scripts/python.exe'
$ruff = 'cader-mcp/.venv/Scripts/ruff.exe'
$env:PYTHONPATH = 'cader-mcp/src'
$env:PYTHONUTF8 = '1'
$env:OPENBLAS_NUM_THREADS = '1'
$env:OPENCV_FOR_THREADS_NUM = '1'
$tests = @('cader-mcp/tests/test_agent_text_trial.py','cader-mcp/tests/test_small_notes_geometry.py','cader-mcp/tests/test_small_notes_triplet.py')
$files = @('cader-mcp/src/cader_mcp/agent_note_spacing.py','cader-mcp/src/cader_mcp/small_notes_geometry.py','cader-mcp/src/cader_mcp/small_notes_triplet.py') + $tests[0,2]
& $ruff check @files
& $ruff format --check @files
& $py -B -m pytest -p no:cacheprovider -q @tests --tb=short
& .cader/runs/p328-20261225/ci-basic/Scripts/python.exe -B -m pytest -p no:cacheprovider -q @tests --tb=short
node node_modules/typescript/bin/tsc -b packages/profile apps/cli --pretty false
node node_modules/typescript/bin/tsc --module NodeNext --moduleResolution NodeNext --target ES2023 --strict --noUncheckedIndexedAccess --skipLibCheck --outDir "$q" tests/unit/agent-text-trial.test.ts
node --test "$q/agent-text-trial.test.js"
node apps/cli/dist/index.js --help | Select-String -SimpleMatch -Pattern 'triplet'
& $py -B "$q/replay.py"
& $py -B "$q/controls.py"
& $py -B "$q/uniform.py"
& $py -B "$q/grade.py"
node "$q/cert.mjs"
```

- Ruff 检查和格式校验均通过。Python 图像环境 178 通过。基础环境 171 通过，因缺少图像依赖跳过 7 个像素用例。首次模拟已有建议的测试误将短标注接到段落间距函数，1 项失败。改在实际的 `_layout` 输出上注入冲突后，定向 8 项复测通过。
- 纯色中心带反差边框的裁片与其反色图在 OpenCV 中相关性曾达到 1.0。增加中心模板标准差下限 18 后，反例得分降为 0.0，复验旧页仍为 15/29。
- TypeScript 编译和 113 个测试通过，帮助输出含新提示。本机以前次 v1、前次 v2、新 v2 的实际附件加模拟进程分别核验，均保留 160 个斜向观察。删除标记、篡改字位、以旧包替换新包、去掉几何证据、降级、修改几何或缺失进程摘要共 7 项全部返回 `held`。
- 本轮为定向组件测试和历史回放。未启动 CAD、模型、在线服务或新工程盲测。全库和 CI 结果另由主线程记录。
