# 完整源窗口的高清配对证据

2026-11-29，REQ-053 / Issue #20，BUG137。用户要求原始大图完整验收，不能凭单元测试或降低标准交付。

## 实际结果与证据边界

attempt25使用真实模型及AutoCAD，3620实体恢复后自主选择源ID，完成118项同ID文字局部refit，全部批次Native/视觉通过，0unknown。35个完整窗口7通过、28待验；报告包含细笔画、缺少细小符号和位置差异，不能把局部通过升级为整图通过。

已保存757257字节DWG并通过P1精确副本重开/完整Native查询；另只读严格快照3620/3620对应，Saved=true、源hash不变、0unknown。累计21749970 reported tokens。独立使用实际P1 Native读回的生产source_residual辅助程序：missing=0、extra=0、annotation_missing_pixels=0、unsupported=0；这是声明坐标的Native几何代理检查，不能代表实际打印/字体像素通过。

实际TEXTFILL=1、FILLMODE=1、QTEXTMODE=0，排除关闭文字/面填充这一假设。保留原图与Native截图，存在粗图视觉判断与可见细小线段的分歧；并未证明全部28项都是模型误判。Native渲染差异仍需高清证据核对。

## 程序变更

完整窗口有Native内容且最大源尺寸大于768像素时，按同一原始像素边界构造两个重叠32像素的分区，转换为准确的声明WCS取景，复用已有captureCadView/details及独立Vision评审。高清图来自新Native窗口导出，不是插值总览图；总览加分区仍覆盖整个窗口，无逐实体像素映射主张。特别宽的图沿宽度分，其他沿高度分，小图不加载额外图片。

完整窗口程序验收强制核验两分区的覆盖、源裁片（含旋转）、WCS、文档、图像hash/尺寸、Native取景确认及恢复/清理回执。即使总览称pass且没有裁边警告，缺少或错配分区也不能通过。沿用新鲜Native前后括号、全部源项、独立整图/文件验证、未知屏障和原预算，不修改原失败证据或Source Index。

## 测试与剩余

纯组件覆盖完整/宽/小窗口、缺图、裁片错位、错误Native窗口、文档、恢复、分辨率、覆盖空隙、旋转反例；实际DSH装配测试验证总览与两个真实capture回调fixture的配对图片共6张，并检查无虚假的逐ID像素主张。它是确定性模型/Native fixture，不是真实CAD。实际命令及数量见testing.md。

原owner已安全暂停并保留，不能热更新调度器后冒充旧运行使用了新实现。后续需要审核当前保存检查点的一次性恢复授权及明确预算扩展，再进行原始图真实高清完整回归。截止时间仍为用户批准的15:00:48，原起点/已用量不得重置。私有证据在attempt-25下saved-checkpoint-proof、independent-saved-native-raster-check及完整运行账本/视觉记录；不提交私有图纸。
