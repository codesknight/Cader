# P3.29 对话试写中的斜线与短标注首位核对

2026-12-26 · [#56](https://github.com/codesknight/Cader/issues/56) · Milestone 3 · [斜线图像对照](2026-12-26-p329-note-transfer.md) · [编号保护](2026-12-26-p329-code-review.md)

用户希望 Cader 在日常重绘中核对密集小字，避免把图形笔画误认成编号。此前在已揭盲的 P3.28 第二张开发页上发现两处短标注，左侧斜线接到了下方横线，灰度识别把它们分别读成标点和数字。本轮将已验证的图像对照接入对话试写，**只标记值得核对的首位，原读数和数字均保留。**

## 查看提示

在原有授权和 DWG 复开核验通过的 PNG 对话试写中，查看本机 `text-trial/review-only.json` 的 `inclined_notes.checks[].leader_review`。同时核对当前标注及两处原始参照。即使三处正文相同，当前标注也可能确实带有编号。

| 字段 | 含义 |
| --- | --- |
| `at` | 固定为 0，指向原始灰度读数的第一个字符 |
| `first`、`second` | 两个不同的 `oblique_rows` 参照索引，从零开始，按升序排列 |
| `protected` | 为真时表示首位是受保护数字。为假时也只允许核对 |

没有新增命令、权限、外发、识别请求或实体操作。提示中没有替换值。外层回执不包含这组索引和文字。已同步 [中文](../cli/README.zh-CN.md)、[英文](../cli/README.md) 手册及 CLI 帮助。

## 接入与兼容

- `agent_note_spacing.py` 先用未改动的 `small_notes_leader` 检查候选资格。有可比位置时才从原图、首次识别包和两个摘要重建图像证据。沿用最多 160 个斜向观察、8 个目标、每目标 12 条参照、合计 64 个关联上限。
- 目标首位仅限 10 个 ASCII 数字、15 个 Unicode 类别为 Po 的 ASCII 标点和 7 个常用中文标点。数字要求同一位置的二值读数已完整读出后续汉字。两个参照必须是高置信度的原始正文，三处位置互不重叠。已有排版或几何建议与该项冲突、需要依靠修正后的参照，或参照有编号分歧时，保留原有复核，撤回新提示。若本页候选使用了前述范围外的首位标点，保守跳过这一分支。
- 图像部分仍需验证首位存在连续斜线，其底端接上横线。目标与两个参照的正文，在三个尺度下两两匹配。原图必须通过，八组图像扰动至少六组保留同一对参照。详见[原型记录](2026-12-26-p329-note-transfer.md)。
- Python 验证输入、观察数量、回报摘要、只读标记、两处参照和保护状态。TypeScript 独立核对字位、行间距离与倾角、两路原读数、分歧标记、参照集合、窗口限制与整包摘要。沿用 `cader.inclined-notes.v2`，仅对实际命中的行扩展摘要输入。已有 v1、v2 可按原摘要核验。证据被改动时独立试写进入 `held`，不自动重放，不提高验收结果。

## 开发页复验

用原 PNG 和首次识别包复放 `agent_text_trial._review`，识别器设为禁止调用。两处提示与上轮封存的图像证据一致。首次任务的 1,280 个正交窗口、160 条斜向观察和 1,440 次总预算均未改变，写入候选队列与旧记录逐项相同。停用新分支时，上轮复核内容和绑定摘要均保持一致。

| 仅在评分脚本中模拟人工核对 | 逐行全等 | 规范化后全等 | 总编辑距离 |
| --- | ---: | ---: | ---: |
| 保持全部受保护位置，沿用上轮非编号建议 | 16/29 | 18/29 | 47 |
| 保持全部受保护位置，仅增加本轮标点核对 | 17/29 | 18/29 | 46 |
| 上轮人工已核实编号 | 17/29 | 19/29 | 46 |
| 上轮基础上再核对本轮标点和数字 | 19/29 | 20/29 | 44 |

规范化使用 NFKC 并保留字母、汉字和数字。评分沿用原 29 个几何配对。两处共用同一对参照，结果来自同一张已揭盲开发图。新增提示本身不会改写文字，表中 19 条命中需要人工确认。未在陌生工程、真实打印或实际编辑中验证该收益。

## 复验与排障

1. 7 份新旧附件配合模拟进程回执均通过，48 组篡改均被拦截。包括旧包替换、删除提示、自指、交换参照、改变首位、注入替换内容和关闭数字保护。
2. 初次比较把 `_review` 的局部返回与已包装的历史文件直接比较。补齐来源与模型字段后，对象相等，但不同的字段顺序和 JSON 序列化方式仍可能产生不同文件摘要。已分别按旧实验写法与 Agent 的 `engineering.write` 写法核验，不互换摘要。旧写法停用和启用该项时的摘要前缀分别为 `6689bd8f21fd`、`353b3da82afe`。实际文件写法对应 `e9bfe5db77af`、`8271a6876e3e`。TypeScript 分别接受了这两份按实际写法生成的文件。
3. 单独在读数的内存副本中逐一放入支持的 32 个前缀，产生 16 份合成读数附件，全部通过 Python 到 TypeScript 的复核。保护字段与数字类别一致，主队列不变。该组测试检查协议兼容性，未重新识别像素。

从仓库根目录执行。私有旧页复演需要已有记录和对应图像环境。

```powershell
$q = '.cader/runs/p329-20261226/notes-nineteenth'
$py = 'cader-mcp/.venv/Scripts/python.exe'
$ruff = 'cader-mcp/.venv/Scripts/ruff.exe'
$env:PYTHONPATH = 'cader-mcp/src'
$env:PYTHONUTF8 = '1'
$env:OPENBLAS_NUM_THREADS = '1'
$env:OPENCV_FOR_THREADS_NUM = '1'
$files = @('cader-mcp/src/cader_mcp/agent_note_spacing.py','cader-mcp/tests/test_agent_text_trial.py')
$tests = @($files[1],'cader-mcp/tests/test_small_notes_geometry.py','cader-mcp/tests/test_small_notes_triplet.py','cader-mcp/tests/test_small_notes_dash.py','cader-mcp/tests/test_small_notes_han.py','cader-mcp/tests/test_small_notes_code.py','cader-mcp/tests/test_small_notes_leader.py')
& $ruff format --check @files
& $ruff check @files
& $py -B -m pytest -p no:cacheprovider -q @tests --tb=short
& .cader/runs/p328-20261225/ci-basic/Scripts/python.exe -B -m pytest -p no:cacheprovider -q @tests --tb=short
node node_modules/typescript/bin/tsc -b packages/profile apps/cli --pretty false
node node_modules/typescript/bin/tsc --module NodeNext --moduleResolution NodeNext --target ES2023 --strict --noUncheckedIndexedAccess --skipLibCheck --outDir "$q" tests/unit/agent-text-trial.test.ts
node --test "$q/agent-text-trial.test.js"
node apps/cli/dist/index.js --help | Select-String -SimpleMatch -Pattern 'leader_review' -Quiet
foreach ($s in @('replay','exact','grade','parity')) {
  & $py -B "$q/$s.py"
  if ($LASTEXITCODE -ne 0) { throw "$s failed" }
}
foreach ($s in @('cert','wire','parity')) {
  node "$q/$s.mjs"
  if ($LASTEXITCODE -ne 0) { throw "$s failed" }
}
```

Ruff 检查与格式核验通过。定向 Python 506 项通过，精简环境 436 项通过、70 个图像依赖用例跳过。TypeScript 定向构建与 279 项测试通过，CLI 帮助包含新字段。未调用付费服务、实际 AutoCAD 或完整 DSH 对话。全库和 CI 由主线程另行记录。
