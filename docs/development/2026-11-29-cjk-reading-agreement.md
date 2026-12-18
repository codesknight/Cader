# 中文排版空格导致源文字误判

REQ-053 / BUG130 / [#20](https://github.com/codesknight/Cader/issues/20)。

## 已证实原因

原始大图attempt21的说明文字出现uncertain，尚未派发Native操作。实际工具轨迹中，宽图和两次独立TARGET均明确读出相同汉字、数字、单位、大小写及标点；差异是数字列表前缀后的空格，以及相邻汉字间的排版空格。旧`sourceLiteralKey`只折叠连续空白，不合并有/无空格，因而两次clear的TARGET仍被程序判为不一致。不是API余额、CAD屏障或真实字形无法识别。

## 修复

引入独立的`sourceReadingAgreementKey`，仅比较时忽略相邻汉字间空格、数字列表前缀与汉字之间的空格。不将这个去排版间隔的比较键作为输出文字；保留所选读值，沿用已有NFC/重复空白规范化。拉丁词边界、单位大小写、数值、小数标点及旋转仍严格区分。源读取和`refreshUnexecutedSourceReadings`使用同一比较规则；刷新仍要求同源hash、精确单项TARGET裁片、不同worker的两次clear读数、相同方向、零Native实体/操作。

本修复不把源读取当CAD通过，不修改已执行实体，不关闭视觉/结构门禁。Native字面值、布局和完整原图外观仍单独验收。旧矛盾与原始读数留存，不把人工排版空格差异升级为用户必须澄清的内容问题；真实字形/单位歧义仍须澄清。

## 验证

Node24.9.0：`pnpm typecheck`、`pnpm test`500/500、`pnpm smoke`通过（DSH组件）；20项源读取/刷新focused通过。新增反例保留A B/AB、混合标识符、1. 5/1.5、K/k、µ/m、不同小数标点、不同句点字形等差异；验证输出保留选中读值中的间隔。

同一原图、同一源ID的真实模型source-only回归：3次调用、16287 reported tokens，两次独立精确TARGET读数为clear；保留原始字面差异和crop/图像hash证据，0 CAD操作、quality=false。旧owner运行中不热替换源码；等其安全暂停后，经原有未执行源事实刷新入口导入，保全迁移前质量文件并加计独立复核用量，随后仍需实际绘制/验收。此次真实模型组件通过不等于整图通过。

私有证据：source-worklist目录`spacing-target-proof21/report.json`、`result.json`、`events.jsonl`。原任务工具轨迹及全部图纸、屏障继续保留。真实任务当前其余内容仍在原owner执行，最终状态另记。
