# 局部文字定位与确定性拒绝门（BUG196/197 / #20）

来源：用户原始大图完整真实模型/AutoCAD 回归，保留 128M tokens、12 月 1 日 23:00:48 截止及全部原始证据，不硬编码图纸内容。

## 已证实问题

BUG196：真实 Main 将多个标签圈入一个文字框，源读者因框截字或混入其它文字拒绝；另一个读者还可能忽略实际框、误读上下文。人工查看原始裁片确认拒绝有依据。用仓库已安装的 RapidOCR 对同一局部区域独立试验，可在约数秒内取得各标签的原图坐标候选，无需全图重新清点、付费模型或 CAD 写入。

BUG197：后续一处迁移获得两名读者 clear，但实际源框仍含图框与邻近数值。已有 `inspectSourceTypography` 对该框返回 uncertain / CUT_CONNECTED_INK_OR_EMPTY；源码却只在 clear 时附加 inkProof，uncertain 时继续传 undefined，并获准创建 TEXT、删除旧片段。已保留原始源图裁片、负向确定性报告、两次可见读数及完整真实操作轨迹。不能把两名模型一致或 Native ACK 当作源图语义通过。

## 实施

- 复用已有 RapidOCR、Source Helper 隔离环境、资源失败处理及原图读取边界，新增固定局部定位 worker。最大512×512原图像素，0/90度只旋转同一裁片，程序把四边形边缘坐标逆变换至原图；最多16个候选，不全图清点、不重采样、不建立新图纸索引。
- Main 在当前文字修复范围动态获得 `cader_locate_source_labels`；该工具不接受路径或任意裁图参数。`cader_source_label_group` 也提供所提框周边的机器定位。父感知范围和当前原图哈希保持，外来参数拒绝；辅助失败不提供批准，资源耗尽交回 Scheduler。
- OCR 的文字、分数、旋转视图和像素隔离状态全是候选。输出恒为 source_approved=false / quality_accepted=false；旋转图像的角度不是 CAD 角度。采纳新框须重新查询完整所属路径组，不能复用旧框 ID 集合。独立读者不接收 OCR 提议值或此前判定。
- 把原有墨迹隔离检查改为新文字迁移的写前硬门；空区或裁断相连墨迹在付费源复核前即拒绝。只读文字预审与真实写入口复用同一检查，明确拒绝不能以双 clear 覆盖。现代报告直接编译但缺少明确 inkProof 也会拒绝；检查点迁移程序同样拒绝现代源标注缺少有效初始隔离证明的基线，即使 Native 已 ACK 且完整映射。
- 保留双独立源读、完整归属、Native 前后读回、先建后删、预算预检及全部局部/完整源窗/全局/DWG 验收。像素隔离本身不能证明文字正确或语义纯净；最终独立验收仍必要。

## 验证

实际原图的生产 Node adapter→固定 Python worker→严格 parser 取得13个未批准候选；这是局部源图处理证据，不是 CAD 或整图通过。非原点、非对称裁片的0/90度逆映射、原图不变、越界/非有限/错误哈希/假批准/错误墨迹范围均有组件测试。

真实 DSH Harness fixture 验证自主查询→完整组→独立读→串行迁移；外来路径参数未执行，资源失败立即交回，候选高分不能跳过读取。确定性 uncertain 即便模型将给出两次 clear 也不得派发 Native。Python ruff、format、103项pytest、离线协议smoke通过；pnpm typecheck、1031/1031 Node测试、pnpm smoke通过。初次外来参数定向测试暴露入口只声明Schema而未执行校验，已补显式参数预检并复验；辅助工具资源失败和墨迹uncertain均无Native派发。协议smoke仍有已有pydantic前向引用警告，ok=true，不隐去警告。

attempt62 的文字迁移已产生真实已确认副作用，保留其独立试验副本、原读数和账本；该源区域被人工与确定性证据否定，**不选作后续恢复基线**，也不声称其最终质量合格。安全交接后使用此前未进行该迁移的已保存检查点，重新验证，只从源图重选缺失/错误内容，不重放旧请求；用量、原起点及已消耗轮次不重置。

私有证据：`.cader/runs/whole-sheet-20261127/` 下 `local-ocr62-diagnostic.json`、`bug196-real-source-worker-proof*.json`、`pending-label62-actual-source.png`、`mixed-region62-ink.json` 及 attempt62 全部轨迹。未将私有图纸内容提交 Git。真实新修复整图尚待回归，不能以单元测试数量代替交付。
