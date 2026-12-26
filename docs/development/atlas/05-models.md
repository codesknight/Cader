# 模型、API、权重与技能

2026-12-26 · [档案工作项 #57](https://github.com/codesknight/Cader/issues/57) · [用户手册](../../cli/README.zh-CN.md) · [角色和技能注册表](../../../configs/skills/catalog.yaml)

## 当前配置与调用职责

| 配置或组件 | 模型和接口 | 在 Cader 中的作用 | 证据和限制 |
|---|---|---|---|
| [MainAgent](../../../configs/models/MainAgent.yaml) | `deepseek-flash`，文本与图像，最多 8,192 输出 tokens | 统筹、选择工具、任务规划，允许主角色委派 | [P3.6](../2026-12-23-p36.md) 将逐实体规划转为批次审查。常规重绘的几何来自本机引擎 |
| [SubAgent](../../../configs/models/SubAgent.yaml) | `deepseek-v4-pro`，文本，最多 2,048 输出 tokens | 有界只读分析 | 不承担看图、写 CAD、继续委派或最终交付。角色配置不等于每轮实测调用 |
| [VisionAgent](../../../configs/models/VisionAgent.yaml) | `deepseek-flash`，图像和文本，最多 8,192 输出 tokens | 比较原图与复开打印，分别核对布局、符号、文字、连线 | 视觉一致不能取代独立文字与连接真值 |
| [局部 OCR 调用](../../../packages/profile/src/sheet-ocr.ts) | `https://api.deepseek.com/v1/tools/ocr`，版式 `rich_layout_recognition` 或单行 `text_recognition` | 只向接口发对应局部图，缓存和接收状态按图像与窗口绑定 | P3.8 选用局部 OCR，未启用需要上传文件的文档解析流程。整表读数缺少单字定位 |
| [BaiduOcr](../../../configs/models/BaiduOcr.yaml) | `unlimited-ocr-2`，`https://qianfan.baidubce.com/v2`，2,048 输出 tokens | [百度适配](../../../packages/profile/src/baidu-ocr.ts)将受限窗口放在同一编号页交叉诊断 | 非默认视觉角色。真实 P1 仅发过一张含 12 个局部窗的编号页 |
| 本机引擎 | RapidOCR、OpenCV、CAD 专项分类与序列权重 | 多方向检测、分离导线、切字、判向、字形复核 | 已有原生实体优先直接读取。模型间可能共同误读，重复高分仍需独立核验 |

三个 DeepSeek 角色均以 `https://api.deepseek.com` 为根地址，引用 `DEEPSEEK_API_KEY`。百度只引用 `BAIDU_API_KEY`。四份角色配置当前超时均为 120,000 ms，采用 OpenAI 兼容提供方。根目录 `.env` 或进程环境只提供密钥，不随档案复制，不核验或显示密钥内容。此表描述仓库配置快照，具体实验采用当时回执。用户提供的[接口文档首页](https://api-docs.deepseek.com/zh-cn/)、[OCR](https://api-docs.deepseek.com/zh-cn/guides/ocr/)和[文档解析](https://api-docs.deepseek.com/zh-cn/guides/document_parsing/)作为历史方案来源保留。

## 本机部署清单

| 文件，相对仓库根目录 | 用途及来源 | 核对 |
|---|---|---|
| `.cader/skills/cad-fonts/cad-fonts.zip` | 字库、索引清单、技能说明，含指定中文回退字库 | 451,492,673 字节，4,513 条记录，2,214 种不同内容 |
| `.cader/skills/cad-fonts/cad-fonts.index.sqlite` | 按名称、摘要与可解析字面查找 | 只读查询，不能把收录数当作可解码数 |
| `.cader/skills/cad-font-metrics/metrics.json` | 真实 CAD 标样度量 | 19,334 字节，SHA-256 前缀 `7e25246120bb4c` |
| `.cader/skills/cad-character-ocr/characters.bin` | `.cader/runs/p315-20261224/dataset/model/characters.bin` | 10,965,975 字节，`343aa5e5b385f6` |
| `.cader/skills/cad-sequence-ocr/sequence.bin` | `.cader/runs/p316-20261224/sequence/sequence.bin` | 1,235,864 字节，`802ed537190d38` |
| `.cader/skills/cad-print-ocr/sequence.bin` | `.cader/runs/p317-20261224/sequence/sequence.bin` | 1,255,333 字节，`04b82e66b5efac` |
| `.cader/skills/cad-instance-detector/regions.bin` | `.cader/runs/p317-20261224/detector/regions.bin` | 41,988 字节，`bb81cc53753c74` |
| `.cader/skills/cad-small-text/single.bin` | 原生配准辅助的单字核验 | 21,221,900 字节，结合 [P3.23](../2026-12-25-p323.md) 与 [P3.24](../2026-12-25-p324-single.md) 读数 |
| `.cader/skills/cad-small-text/ranker.json` | 小字候选排序 | 1,442 字节，仍要复核字符、保护区和独占笔画 |

上表单字、序列、实印序列和检测器四个文件已分别与训练产物做 SHA-256 比对。`.cader/skills/` 存私有资源。[cad-fonts](../../../configs/skills/cad-fonts/SKILL.md) 和 [text-recovery](../../../configs/skills/text-recovery/SKILL.md) 的指导文档在 `configs/skills/` 注册。两者不自行获得写图或模型外发权限。字体包只按需选用，未知编码、外部依赖、缺字和坏文件仍有风险。

## 真实调用、失败和缓存

| 批次 | 已核实的记录 | 不能据此推断的内容 |
|---|---|---|
| [P3.5](../2026-12-23-p35.md) 到 [P3.6](../2026-12-23-p36.md) 同工程图 | 交互任务报告 1,865,931 → 10,151 tokens。后者规划 4,006 和评审 6,145 | 两次后端、任务组织与生成物不同，不能用作通用节费率 |
| [P3.7](../2026-12-23-p37.md) 实机 50 页 | 最终 103 个模型步，529,769 tokens。首张偏移版另有 17,037。额外交互两次 10,107 和 10,281 | 后三项未并入 50 页正式评测。50 页用批次核验，未逐页聊天绘制 |
| [P3.8](../2026-12-23-p38.md) | 单窗文本试验后，版式 136 窗有 126 完整、10 不完整，覆盖 50 页。四次局部评审共 34,461 tokens | 关闭云端支持后同一选择器严格 2,768，启用后 2,769。全部增益不能归给云端 OCR |
| [P3.9](../2026-12-23-p39.md) | v1 共 25 请求，因旋转裁切顺序问题隔离。v2 在此前未发的 38 图各取一窗，37 完整。独立 Agent 另 2 次新调用、1 次缓存，报告 10,746 tokens | 隔离的响应不作有效单行证据。缓存不计新增外发 |
| P3.10、11、12、15 | 核对 73 个计划窗口，去重后 61 个新请求，56 次完成、5 次失败或未确认，另有 10 次缓存和 2 次既有失败复用 | 含 P3.10 50 个窗口的专项重试批次。5 条未完成不得无条件重发 |
| 同四阶段的主任务与局部评审 | 按 15 个不同运行目录回执汇总，分别为 64,757、20,518、32,227、39,869，合计 157,371 tokens | 包含未完成任务，和上述 OCR 请求不是同一计量单位 |
| [P3.16](../2026-12-24-p316.md) 百度 | 合成单窗探针 3 次，错误合成页、修正对照页、P1 困难编号页各 1 次，共 6 次，6 份回执 7,778 tokens | 真实外发仅 12 个不同 P1 局部裁片。困难窗本地 4、百度 3、缓存 DeepSeek 6、专项模型 0，百度独有正确 1 个。样本不能作通用排名 |
| [P3.21](../2026-12-25-p321-blind.md) | 3 图，40,417 tokens，计入取消的规划 5,562 和后续补验 10,831 | 第三张仅补验已有图，未再绘制 |
| [P3.26](../2026-12-25-p326-blind.md) | 3 图，36,917 tokens。三张都完成对话，质量 0/3 | 不能证明来自三个独立设计单位 |
| [P3.27](../2026-12-25-p327-blind.md) | 3 图，36,365 tokens，三张对话完成，质量 0/3 | 该组缺 10 至不足 15 px 目标 |
| [P3.28](../2026-12-25-p328-blind.md) | 3 图，35,092 tokens。首图本地回执枚举校验失败，后续只读核对和补验 | 两张完整对话，首图补验不能另算一张 |
| 上述四批小计 | 12 张不同图，10 次单次完整对话，2 张补验，最终 DWG 与复开 PNG 均核对摘要。规划 70,414、复核 78,377，共 148,791 tokens | 累计 223,986 个回读实体，工程通过 0/12。25 次模型调用含一次规划取消，另有一次本机零 token 失败 |
| [P3.29](../2026-12-26-p329-summary.md) | 2 张在线、6 个缩放视图，4 个模型步共 24,542 tokens。另 8+5+2+2 共 17 个 OCR 窗均返回，1 个空读数 | 共 21 次应用层步骤与请求。未取得完整底层重试和账单。授权于中午结束 |

**查询方式**　模型报告 token、OCR 请求次数、窗口数、返回页数和图纸数各自统计。这是可按批次复核的记录，未得到云服务账单和所有流式失败用量，不能填报整个项目的实际费用。P3.29 的限时授权已结束，历史实测记录不会被档案程序重放。

- 主任务按 `runDirectory` 进入 `verification.json`、`events.jsonl`、`native/report.json`。若存在 OCR 再看 `line-plan.json`、`line-receipt.json`。一次补验与原任务按源图摘要去重。
- P3.7 用 `.cader/runs/p37-20261223/acceptance.json` 的 `details` 关联 `model/` 与最终 `fixed/acceptance/` 或 `replay/acceptance/`。P3.10 查看 `.cader/runs/p310-20261223/paid.log` 和 `retry.json`。
- 本地缓存按 `.cader/runs/ocr-layout-v1/`、`ocr-line-v1/`、`ocr-line-v2/`、`baidu-line-v1/`、`baidu-page-v1/` 区分。P3.16 在 `.cader/runs/p316-20261224/` 内查 `probe.log`、`probe2.log`、`synth.log`、`control.log`、`p1.log`、`control-results.json`、`p1-results.json`。
- P3.21 从 `.cader/runs/p321-20261225/agent-folders.json` 获取工作根，补验见 `review.log`。P3.26–28 在对应根查 `agent0.path` 至 `agent2.path`，P3.28 另查 `review0.log`。P3.29 的 `.cader/runs/p329-20261226/closeout/verified.json` 收录 9 个任务和四批局部回执摘要。
