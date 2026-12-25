# P3.29 对话试写中的只读字形复核

2026-12-26 · [#56](https://github.com/codesknight/Cader/issues/56) · Milestone 3 · [阶段记录](2026-12-26-p329.md) · [几何检查](2026-12-26-p329-note-geometry.md) · [只读复核入口](2026-12-26-p329-route.md)

用户希望把小字复核接入日常 Agent，同时保留可编辑工程图的可靠性。对话试写现在会在私有 `text-trial/review-only.json` 中标出两种可能的几何误读，分别是漏掉一个左尖括号和把边界竖线误读成首汉字。保持原灰度与二值读数，不把这两项建议送入绘制或交付流程。

## 接入方式

当原有要求已满足，包括核实工作区、写入许可、原图、已复开工作图与既有文字验收记录，`agent_note_spacing.evidence` 才会收到试写副本的观察包。先按既有流程核对灰度、二值、排版和编号分歧。包中有短标注或尖括号时，使用同一份原图字节和同一个完整观察包调用 `small_notes_geometry.review`。重新确认来源、观察摘要、窗口顺序、原文、二值读数、候选差异与受保护内容。该步骤不再调用识别器。已有其他排版或文字建议的行不会叠加几何建议。

没有几何建议时仍输出原有 `cader.inclined-notes.v1`。有几何建议的私有记录使用 `cader.inclined-notes.v2`。每条 `inclined_notes.checks` 继续使用原来的零基 `index`，仅有建议的行增加 `geometry`。字段含义如下。

| `reason` | `at` | `reference` |
| --- | --- | --- |
| `double_chevron` | 原灰度文字中需要核对的左尖括号 | 同一原文中完整双角标的起始位置 |
| `left_bar` | 首字符位置 0 | 同页另一处高置信度余串的 `oblique_rows` 序号 |

字符位置按 Unicode 码点计数。较高置信度的参考行仍需与目标分开，不取另一行的全文覆盖目标。标记中无替换全文、可写坐标或原生实体。汉字分歧模板研究未接入。原正交队列、1,440 窗总预算和控制写入的判定不变。未增加命令行选项、授权或网络请求。检查方法已同步到[中文手册](../cli/README.zh-CN.md)、[英文手册](../cli/README.md)和 CLI 帮助。

## 版本和篡改检查

- Python 与 TypeScript 都以原图摘要、实际观察次数、原窗口几何、双路读数、排版建议和分歧标记计算关联摘要。v2 在输入中另外加入版本号，每条记录附加三元组或空值。v1 继续沿用原序列，缺少新字段无需迁移。
- 私有 `verification.json` 继续绑定复核文件和关联摘要。v2 成功或无新增文字时，Python 子进程另把整个复核文件的 SHA-256 通过 `note_v2_sha256` 返回给启动者。TypeScript 对比磁盘文件后消费该字段，最终回执、对话与模型均不收到它。原有私有试写回执继续保留路径、文件摘要与候选数量。
- TypeScript 要求 v2 和进程摘要同时存在，v2 至少有一项几何建议，v1 不能附带几何标记。另检查原文偏移、角标方向与对照位置，首端竖线建议需有不同窗口、互不重叠且与剩余原文一致的高置信度标注。缺失、错序或矛盾时保留原工作图，试写处于 `held`，不重放 CAD。
- 进程摘要可发现进程返回后替换磁盘记录的情况，包括将复核和验证文件一起换回原来有效的 v1。此校验依赖可信本机进程和完整回执。单独持有一份没有外部摘要的旧文件，不能据此证明其来源。

## 复测结果

使用旧 P3.28 第二张开发页在第八轮完成的本地对话记录作对照。`round8/chat.lock.json` 原校验及 `inspect8.check()` 复验通过，原文件未改动。将相同完整观察包交给实际 `agent_text_trial._review`，用封存的读数替代首次 OCR，禁止启动复核识别器。首次封存本轮复核耗时 0.608 秒，包括两条路径的原图与几何核验，不含初始识别、CAD 或模型时间。

保留原正交观察 1,280 条、斜向观察 160 条，主输入整包与旧文件逐项相同。除新几何字段外，160 条排版和分歧检查均与 v1 一致。另标出双角标和边缘竖线各一处，先封存再独立按原几何配对评分。表中最后一行仅模拟人工采纳。

| 对照 | 原文全等 /29 | NFKC 后保留字母数字及汉字全等 /29 |
| --- | ---: | ---: |
| 原灰度读数 | 10 | 15 |
| 只采用原有间隔建议 | 12 | 15 |
| 再模拟接受两项几何建议 | 14 | 16 |

两项都在有参考的窗口内，原有命中无损失，受保护内容保持不变。采用历史文件及本轮私有记录进行 TypeScript 试写边界回放，使用模拟进程和隔离的临时目录。旧 v1 与新 v2 均维持原来的 `empty` 结果，去除一项、回退两份 v1、修改后重算外层摘要和遗漏子进程摘要四种情况均拦截。本轮未启动真实 CAD 或外部模型，未使用新盲测，也没有自动采纳、写入或完成新的 Agent 实机验收。

## 定向验证

```powershell
$q = '.cader/runs/p329-20261226/notes-tenth'
$node = '.cader/tools/node-v24.9.0-win-x64/node.exe'
$py = 'cader-mcp/.venv/Scripts/python.exe'
$env:PYTHONPATH = 'cader-mcp/src'
$env:PYTHONUTF8 = '1'
$files = @('cader-mcp/src/cader_mcp/agent_note_spacing.py',
           'cader-mcp/src/cader_mcp/agent_text_trial.py', 'cader-mcp/tests/test_agent_text_trial.py')
& cader-mcp/.venv/Scripts/ruff.exe check $files
& cader-mcp/.venv/Scripts/ruff.exe format --check $files
$tests = @('cader-mcp/tests/test_agent_text_trial.py', 'cader-mcp/tests/test_small_notes_geometry.py',
           'cader-mcp/tests/test_small_notes_route.py')
& $py -B -m pytest -p no:cacheprovider -q $tests
& .cader/runs/p328-20261225/ci-basic/Scripts/python.exe -B -m pytest -p no:cacheprovider -q $tests
& $node node_modules/typescript/bin/tsc -b packages/profile apps/cli --pretty false
& $node node_modules/typescript/bin/tsc --module NodeNext --moduleResolution NodeNext --target ES2023 --strict --noUncheckedIndexedAccess --skipLibCheck --outDir $q tests/unit/agent-text-trial.test.ts
& $node --test "$q/agent-text-trial.test.js"
& $node apps/cli/dist/index.js --help
```

Ruff、定向 TypeScript 编译、CLI 帮助检查通过。项目与精简 Python 环境各 157 项通过，TypeScript 93 项通过。首次合成测试把完整双角标起点误算成第 11 位，按原文零基码点复核为 12，已修正夹具。早期私有复验脚本误把锁内 `daily` 当作整个复核文件摘要，检查原锁实现后已分别核对原排版记录与完整文件。系统默认 Node 22 的 pnpm 版本探测遇到临时文件权限问题，定向验证改用项目内 Node 24.9.0 及已安装的 TypeScript。私有回放命令见 `.cader/runs/p329-20261226/notes-tenth/README.md`。全库测试和 CI 由主任务统一执行。
