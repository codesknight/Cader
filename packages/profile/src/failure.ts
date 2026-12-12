import type { AgentResult, PublicEvent } from '@cader/dsh-adapter';

export type FailureSource = 'provider' | 'agent' | 'mcp' | 'configuration' | 'runtime' | 'verification' | 'usage';
const hints: Record<string, string> = {
  SOURCE_RETAINED_DETAIL_TARGET_INVALID:'修复观察的上下文、原候选范围或报告绑定不一致，已停止验收；保留原报告与图纸，校验范围后再继续，不能丢弃旧待验条件。',
  CAD_CAPTURE_FAILED_FROZEN: '截图请求的执行或状态恢复结果尚未确认，CAD写入已冻结；保留原连接、原请求审计和图纸，通过/mcp doctor核对原请求。不得重复导出、重连解锁或将已有PNG视为验收通过；原后端不可查询时须人工审核隔离范围后受控恢复。',
  CAD_CAPTURE_PENDING_VERIFICATION: '截图未形成可验收图像；原生回执已证明未发生打印修改或状态完整恢复，这与未知截图冻结不同。保留原报告并交回Scheduler，在原绑定和预算内重新核验；尚未通过视觉或整图验收。',
  SOURCE_REPAIR_GROUP_CHECKPOINT_INVALID:'源图待修组检查点不符合执行约束，未派发新操作；保留原图和检查点，校验成员摘要、规划组边界后受控续跑。',
  SOURCE_LABEL_EXPLICIT_GRAPHIC_PROTECTED:'这些源图笔画已由用户确认为图形符号，不能作为文字替换；使用图形修复入口并重新独立验证。',
  SOURCE_GEOMETRY_CONFIRMATION_INVALID:'源图图形分类回执无效，未派发；保留原证据，通过用户确认入口核对来源、区域和完整性。',
  SOURCE_GEOMETRY_CONFIRMATION_BINDING:'源图分类回执与本次独立读取绑定不符，未派发；不能把旧报告改成通过。',
  SOURCE_GEOMETRY_CONFIRMATION_TASK_CHANGED:'源图分类属于不同源图或原请求，拒绝复用；原图和已确认操作保留。',
  SOURCE_GEOMETRY_CONFIRMATION_SOURCE_CHANGED:'确认的原图哈希或像素边界不符，拒绝复用；重新核对实际源图。',
  SOURCE_GEOMETRY_CONFIRMATION_TEXT_CONFLICT:'图形分类与已确认文字区域冲突，未派发；先由用户核对两项源事实，不把文字当图形覆盖。',
  SOURCE_GEOMETRY_CONFIRMATION_PREFIX_PENDING:'当前还有未完成的原生批次或替换前缀，暂不装配新分类；保留连接并先完成读回与对账。',
  SOURCE_GEOMETRY_CONFIRMATION_TASK_REQUIRED:'需要当前未完成的源图重绘任务，不能对已完成或无源图的任务登记分类。',
  SOURCE_GEOMETRY_CONFIRMATION_CAPACITY:'源图分类回执数量达到存储边界，未丢弃历史或增加重试预算。',
  SOURCE_GEOMETRY_CONFIRMATION_REPAIR_GROUP_CAPACITY:'待重开的源组超过现有成员或组数边界，未派发；不能切片丢掉成员或重置历史。',
  CAD_OBSERVATION_TIMEOUT:'CAD只读全图观察超时，当前证据未验收；保留原连接、图纸与已确认操作。这不证明写入未知或保存完成。检查大图读回耗时与本机资源，可显式配置observation_timeout_ms；未知写入仍须先对账，不自动重放或解除屏障。',
  SOURCE_LABEL_PREFIX_PENDING:'标注替换尚有未完成步骤，保留原连接、已确认新文字和删除账本；只能继续剩余步骤，不重复创建。',
  SOURCE_LABEL_UNKNOWN_OUTCOME:'标注替换出现未知写入，停止后续删除；保留原图、连接和证据，先对账。',
  SOURCE_LABEL_NATIVE_CHANGED:'标注源检查期间Native状态改变，已停止派发；核对图纸与账本，不重放已确认操作。',
  SOURCE_LABEL_SOURCE_PROOF_REQUIRED:'独立原图读取未支持该完整标注替换，未派发；核对保留的字面值、方向和专属文字范围反馈。',
  SOURCE_LABEL_PREVIOUSLY_REJECTED:'同一原图和标注提案已被拒绝，未重复付费读取；查看反馈并改变有证据的提案。',
  SOURCE_LABEL_OBSERVATION_INVALID:'原图标注观察未形成有效报告，已交回调度；不继续删除旧字形或宣称完成。',
  SOURCE_LABEL_PREFIX_NATIVE_MISMATCH:'标注替换的已确认前缀与当前图纸不符，拒绝续写；保留原连接和账本核查。',
  SOURCE_LABEL_FINAL_NATIVE_MISMATCH:'标注组写入已回执，但完整Native核对不符，尚未提交新索引或验收；保留原连接与全部回执。',
  CHECKPOINT_RESUME_SOURCE_LABEL_MIGRATION_PENDING:'标注替换尚未完成原连接对账或索引提交，不能作为新检查点恢复基线；先在原连接安全续跑。',
  SOURCE_CURVE_REPORT_INVALID:'只读源拟合返回的ID、坐标或证据绑定不合法，已停止本阶段；保留原图和执行进度，不把辅助程序错误解释为源图不可辨。',
  SOURCE_HELPER_RESOURCE_EXHAUSTED:'本机源图辅助程序报告内存或启动资源不足，已停止新绘图和跨区重试；查看私有failure诊断，释放资源后在原连接上/quality resume。未把源图判为不可辨，未重放CAD操作。',
  SOURCE_RESIDUAL_HELPER_FAILED:'本机源图辅助程序失败，已暂停并保存退出码、stderr及输入哈希诊断；这不是CAD冻结或原图不清。修复本机辅助环境后再在原连接续跑。',
  SOURCE_GAP_BATCH_VISUAL_PENDING:'已补绘批次尚未通过源图/CAD视觉核验，已确认操作不重放；保留待验稿与批次报告，修正未通过条件后重新验证。DWG保存校验不等于整图质量通过。',
  SOURCE_VISUAL_REOBSERVATION_LIMIT:'同一原生写入边界的额外只读观察仍未确认全部图元，保留已确认实体和原始视觉报告；不新画、不重放、不宣称验收。',
  SOURCE_REGION_NO_PROGRESS:'本区域连续回合没有可核实进展；查看实际工具错误及未完成源ID，不把程序辅助器故障解释为原图不可辨。',
  PROGRESSIVE_PLAN_MISSING:'模型在有限重试后仍未提交有效分区计划；尚未允许绘图。查看本任务受控诊断，不重复整图清点。',
  INVOCATION_MODEL_STEP_BUDGET_EXCEEDED:'当前阶段的有限模型步骤已耗尽，仍未提交有效结果；查看本阶段工具校验错误。已保存任务进度，这不是CAD冻结或任务总预算归零。',
  PROGRESSIVE_AGENT_FAILED:'当前渐进阶段未形成有效模型结果，进度已保留；工具ACK不等于区域验收通过。',
  PROGRESSIVE_CHECKPOINT_CHANGED:'图纸读回与已保存检查点不同，已拒绝续写；核对变化来源，不重放确认操作。',
  PROGRESSIVE_LEDGER_CHANGED:'当前连接操作账本与检查点不一致，已拒绝续跑。',
  TASK_AUTHORIZATION_DENIED:'本任务没有获得CAD写入授权，未绕过审批。',
  REGION_REFERENCE_FAILED:'局部源证据未通过验证；会在范围和预算内细分未执行区域，其他独立区域可以继续。',
  REGION_SOURCE_UNCERTAIN:'局部必要符号或连接仍不确定，不猜测绘图；保留源证据及已完成区域。',
  REGION_BOUNDARY_UNCERTAIN:'跨区边界连接未获得一致独立证据；不拼接猜测的网络。',
  REGION_ACCEPTANCE_PENDING:'当前区域的结构或视觉验收仍未通过；已交回Scheduler做局部修正。',
  REGION_REPAIR_LIMIT:'该区域已达到配置的局部修正上限（默认3轮），保留现有图和缺陷，不宣称整图完成。',
  REGION_VISUAL_EVIDENCE_UNCERTAIN:'局部视觉证据仍不可判读或报告无效，暂缓本区验收；没有已证实几何缺陷时不盲目改图、不消耗绘图修正轮次。',
  CAD_LOCAL_CAPTURE_UNSUPPORTED:'当前MCP未提供原生局部截图参数，本次窗口请求未派发；需要配套MCP，不以全图放大替代局部高清验收。',
  REGION_NO_PROGRESS:'本轮没有可核实进展，已停止重复请求并保留检查点。',
  BATCH_VERIFICATION_PENDING:'当前批次的实际结构或视觉检查未通过，停止继续派发，由Scheduler处理。',

  TRANSPORT:'模型响应的传输或流终止失败；有界请求重试仍未恢复，任务已暂停并保留确认操作。这不是原图不可辨、余额判断或CAD冻结；连接与图纸仍有效时可继续未完成部分。',
  SERVER:'模型服务暂时失败；有限请求重试耗尽，保留当前进度，不继续清点其他区域或重放CAD写入。',
  EMPTY_RESPONSE:'模型未给出有效的最终内容；只读查询成功不代表阶段完成。保留当前进度，按有限次数检查点/读回/重新规划续跑，不能重放已确认CAD操作；这不等同CAD冻结或验收通过。',
  INVALID_REQUEST:'模型服务拒绝当前请求格式或参数；不盲目重复请求，检查受控参数与模型配置。',
  QUOTA: '模型服务拒绝请求（QUOTA）；请核对该API Key对应账户的余额、配额和模型访问权限。尚不能仅凭此码断言余额不足；MCP连接状态另行报告。',
  ACCEPTANCE_PLAN_MISSING: '模型未提交有效验收计划，尚未允许绘图。检查规划工具错误和模型运行记录；不会将此状态称为已绘图待验证。',
  TASK_EXECUTION_REQUIRED:'本任务没有新建图纸或实际绘图证据，已阻止使用旧图验收。请查看执行轨迹；未重放旧操作。',
  REFERENCE_INSPECTION_FAILED:'参考图未形成有效且匹配原图哈希的结构观察；尚未允许绘图。检查视觉模型响应和格式修复记录。',
  SOURCE_NET_REPORT_INVALID:'源图连接复核未提交有效结构报告（缺失/重复端子、错误索引或格式/响应失败），尚未允许绘图；这不等于已经证明原图接线不清楚。查看复核工具错误。',
  SOURCE_TOPOLOGY_UNCERTAIN:'原图外部连接经独立复核仍不确定，尚未允许绘图；查看net_review及原图局部证据，不按电路常识猜接线。',
  SOURCE_COMPONENT_INVENTORY_FAILED:'原图独立器件清点未形成完整且位置/端子一致的报告，尚未允许绘图；查看源图清点工具记录。不要用增加输出上限替代补齐源器件。',
  SOURCE_LABEL_INVENTORY_FAILED:'原图整图标注清点未形成有效结果，尚未允许绘图；查看源图清点调用记录。',
  DRAWING_UNIT_NOT_CLOSED:'当前绘图单元未提交有效读回检查点，已停止后续单元；现有确认操作保留，不能重放整图。',
  CHECKPOINT_READBACK_FAILED:'续跑检查点读回失败，已停止自动续写；保留执行账本及原图，先核对当前文档。',
  CHECKPOINT_PERSIST_FAILED:'检查点未能写入运行记录，已停止后续绘图单元；已确认操作不得重放。',
  CONTINUATION_BINDING_CHANGED:'续跑连接或图纸绑定发生变化，已停止；不能接管新连接或重放原写入。',
  TRUNCATION_RECOVERY_UNSAFE:'响应中断后存在冻结或连接变化，不满足自动续跑条件；未知写入不得重放。',
  REFERENCE_CHANGED_RESELECT_REQUIRED:'已授权的参考图快照发生变化；请重新选择原图，旧任务不会自动重放。',
  REFERENCE_TASK_MISMATCH:'恢复请求的原图或DWG目标与封存任务不一致；未重放绘图。请显式发起新的任务。',
  DWG_SAVE_FAILED:'DWG未完成保存或文件校验；查看保存操作的原始错误。未知保存结果不得重放或宣称交付。',
  DWG_DELIVERY_VERIFICATION_FAILED:'DWG已取得保存回执，但独立文件交付核验尚未通过；保留原回执、文件和只读验收文档，不重复保存或接管验收图。',
  ACCOUNT_QUOTA: 'Check provider account quota and billing before retrying.',
  AUTH: 'Check the configured provider credential and endpoint; do not share the key.',
  RATE_LIMIT: 'Wait for the provider rate limit to recover before retrying.',
  TIMEOUT: 'Check provider availability and configured timeouts.',
  OUTPUT_TRUNCATED: '模型输出达到长度上限；未形成完整结论。检查输出预算，已确认的CAD操作不得重放。',
  MALFORMED_RESPONSE: '模型服务返回了无效格式。仅在后续有效验证实际替代该失败时记录恢复；否则任务仍未通过。',
  NETWORK: 'Check provider network connectivity.',
  CONFIG_INVALID: 'Check model/MCP/Skill configuration, reference image limits and required credential environment variables.',
  CONFIG_NOT_FOUND: 'Check the configuration file path and run from the Cader repository root.',
  MCP_CONNECTION_FAILED: 'Check the MCP command, environment, working directory and server stderr.',
  LEGACY_REQUEST_REQUIRES_REVIEW: 'This journal predates draft revision 2. Keep the lock and review the original request; do not replay or auto-migrate it.',
  REQUEST_JOURNAL_MISMATCH: 'The persisted request does not match its audit data. Keep the lock and inspect the original journal before further action.',
  NO_FROZEN_REQUEST: 'No matching locked request was found. Check the run directory without deleting a lock or replaying a request.',
  RECONCILIATION_RESULT_UNVERIFIABLE: 'The response did not match the original operation, instance, documents or artifact. Keep the lock; do not replay.',
  RUNTIME_INIT_FAILED: 'Check runtime configuration and dependencies.',
  REPAIR_ROUND_LIMIT_INVALID: '修正轮数配置无效；必须是受支持范围内的整数，并符合本任务已授权上限。已有用量和检查点不重置，未通过质量验收。',
  VERIFICATION_FAILED: 'Inspect individual checks and verification.json; smoke is a fixed read-only test.',
  USAGE_ERROR: 'Check --help. exec accepts a task; live-smoke accepts --task only with --quality. Unknown options and empty values are rejected.',
  MODEL_STEP_BUDGET_EXCEEDED: '任务模型步骤达到总上限；质量任务已停止新操作并保留进度，续轮不会绕过总限额。',
  TOOL_BUDGET_EXCEEDED: '当前普通执行回合已达工具上限；质量任务使用检查点自动续轮，任务总限额仍然有效。',
  VISUAL_REVIEW_BUDGET_EXCEEDED: '当前证据范围的视觉重试额度已耗尽，保留待验状态和进度；相同证据不会因续跑重置额度。核查失败报告及范围绑定，图元修改后必须使用新的Native证据重新验证。任务累计成本和时限仍有效。',
  SOURCE_REVIEW_BUDGET_EXCEEDED: '当前源证据范围的分析额度已耗尽，保留未完成条件；核查源报告与范围绑定，不反复清点或重放CAD操作。任务累计成本和时限仍有效。',
  VERIFICATION_SCOPE_LIMIT:'验证范围历史达到任务预算派生的存储保护边界；保留检查点、实际重试计数和原图，核对范围分配及任务总预算。旧版空范围占位问题须用修复版核验续跑，不能清空历史绕过重试或重放CAD；这不是服务商余额或CAD写入未知。',
  VERIFICATION_SCOPE_INVALID:'验证范围ID不合法，未改变当前范围；保留图纸与执行记录，检查Harness生成的范围绑定。这不代表CAD写入未知或图纸已验收。',
  TASK_TOOL_BUDGET_EXCEEDED: '任务总工具预算已达上限，进度已保留；单轮续期不会重置总预算，尚未通过验收。',
  TASK_CAD_BUDGET_EXCEEDED: '任务总CAD操作预算已达上限，进度已保留；不会重放已确认操作。',
  TASK_TOKEN_BUDGET_EXCEEDED: '任务累计模型token用量达到配置上限，已停止新请求；进度待核验。这是用量限制，不是服务商余额判断。',
  TASK_TOKEN_REQUEST_BUDGET_INSUFFICIENT: '任务剩余额度不足以预留下一次模型输入与输出，已在请求前暂停；需保留进度，复核上下文或取得明确预算授权。这不表示服务商余额不足。',
  MODEL_REQUEST_ESTIMATE_INVALID: '无法安全估算下一次模型请求额度，已在请求前暂停；请保留进度并检查请求元数据。',
  EXECUTION_ROUND_LIMIT: '任务执行回合达到总上限，已安全暂停并保留检查点，尚未通过验收。',
  PATCH_EXCEEDS_ROUND_CAPACITY: '整批Patch超过单轮可容纳额度，尚未派发；调整批次大小或预算配置后再核验续跑，不能重放已确认操作。',
  CONTINUATION_OPERATION_FAILED: '未派发请求续跑时失败；已停止后续操作，查看原始执行记录。未知写入必须先对账。',
  CANCELLED_OR_TIMEOUT: 'The run was cancelled or timed out; inspect its recorded events.',
};
const known = new Set([...Object.keys(hints), 'EMPTY_RESPONSE', 'CONTEXT_WINDOW_EXCEEDED', 'NO_ADAPTER',
  'UNKNOWN', 'AGENT_FAILED', 'CHILD_FAILED', 'DELEGATION_BUDGET_EXCEEDED', 'CLEANUP_FAILED']);

// Older checkpoints contain these exact internal messages in failure.code.
// Do not parse arbitrary exception/provider prefixes or forward their suffixes.
const captureMessages = new Map([
  ['CAD_CAPTURE_FAILED_FROZEN: inspect /mcp doctor and original capture audit; no export replay', 'CAD_CAPTURE_FAILED_FROZEN'],
  ['CAD_CAPTURE_PENDING_VERIFICATION: native receipt proves no plot mutation or complete restoration; image review has not passed', 'CAD_CAPTURE_PENDING_VERIFICATION'],
]);
function captureFailureCode(value: unknown) {
  if (value === 'CAD_CAPTURE_FAILED_FROZEN' || value === 'CAD_CAPTURE_PENDING_VERIFICATION') return value;
  return typeof value === 'string' ? captureMessages.get(value) : undefined;
}
function savedArtifactFailureCode(value: unknown) {
  if(value==='DWG_SAVE_FAILED'||value==='DWG_DELIVERY_VERIFICATION_FAILED')return value;
  if(typeof value!=='string'||!value.startsWith('DWG_SAVE_FAILED: '))return;
  // Legacy invokeTool errors used a JSON envelope. Recognize the category
  // only; never forward nested messages, paths or provider bodies.
  try{const detail=JSON.parse(value.slice('DWG_SAVE_FAILED: '.length));if(detail&&typeof detail==='object'&&!Array.isArray(detail)&&typeof detail.message==='string')return 'DWG_SAVE_FAILED';}catch{}
}

/** Never expose arbitrary exception names/messages or provider response bodies as diagnostics. */
export function describeFailure(code: unknown, source: FailureSource) {
  const candidate = source === 'verification' ? captureFailureCode(code) ?? savedArtifactFailureCode(code) ?? code : code;
  const errorCode = typeof candidate === 'string' && (known.has(candidate) || /^HTTP_[1-5][0-9]{2}$/.test(candidate))
    ? candidate : 'UNKNOWN';
  return { errorCode, source, hint: hints[errorCode] ?? 'Inspect sanitized run events and verification.json for this failure.' };
}

export function failureFromError(error: unknown, source: FailureSource = 'runtime') {
  const value = error as { name?: string; code?: string; message?: string } | null;
  const captureCode = captureFailureCode(value?.message);
  if (captureCode) return describeFailure(captureCode, 'verification');
  const artifactCode=savedArtifactFailureCode(value?.message);
  if(artifactCode)return describeFailure(artifactCode,'verification');
  if(value?.name==='CadObservationTimeoutError'&&value.code==='CAD_OBSERVATION_TIMEOUT')return describeFailure(value.code,'verification');
  if (value?.name === 'CadControlError' && ['LEGACY_REQUEST_REQUIRES_REVIEW', 'REQUEST_JOURNAL_MISMATCH',
    'NO_FROZEN_REQUEST', 'RECONCILIATION_RESULT_UNVERIFIABLE'].includes(value.code ?? ''))
    return describeFailure(value.code, 'verification');
  if (value?.name === 'ConfigError') return describeFailure('CONFIG_INVALID', 'configuration');
  if(value?.message==='REPAIR_ROUND_LIMIT_INVALID')return describeFailure(value.message,'configuration');
  if (value?.message === 'INVALID_ENV_FILE' || value?.message === 'SMOKE_REQUIRES_ROLE_PROFILES')
    return describeFailure('CONFIG_INVALID', 'configuration');
  if(value?.message==='REFERENCE_MCP_REQUIRED')return describeFailure('MCP_CONNECTION_FAILED','mcp');
  if(value?.message&&['REFERENCE_CHANGED_RESELECT_REQUIRED','REFERENCE_TASK_MISMATCH'].includes(value.message))return describeFailure(value.message,'verification');
  if (value?.code === 'ENOENT') return describeFailure('CONFIG_NOT_FOUND', 'configuration');
  if (value?.message === 'USAGE_ERROR') return describeFailure('USAGE_ERROR', 'usage');
  return describeFailure(source === 'mcp' ? 'MCP_CONNECTION_FAILED' : 'RUNTIME_INIT_FAILED', source);
}

export function agentFailure(results: readonly AgentResult[], events: readonly PublicEvent[], mainId?: string,terminalCause?:{code:string;source?:string;stage?:string}|null) {
  const main = results.find(result => result.id === mainId);
  const failed = main?.status !== 'succeeded' ? main : results.find(result => result.status !== 'succeeded'&&!result.recovered_by);
  if (!failed) return undefined;
  const provider = events.find(event => event.type === 'model.error' && event.agentId === failed.id);
  const selected=describeFailure(failed.errorCode ?? provider?.code ?? 'AGENT_FAILED', provider ? 'provider' : 'agent');
  const fileCause=terminalCause?.source==='verification'&&terminalCause.stage==='saving'?savedArtifactFailureCode(terminalCause.code):undefined;
  if(fileCause&&['OUTPUT_TRUNCATED','EMPTY_RESPONSE','AGENT_FAILED','INVOCATION_MODEL_STEP_BUDGET_EXCEEDED'].includes(selected.errorCode))return describeFailure(fileCause,'verification');
  // A failed earlier bounded reader is not the cause of a later, concrete
  // terminal worker failure. Preserve provider quota/auth/time failures.
  if(terminalCause?.source==='verification'&&['SOURCE_RESIDUAL_HELPER_FAILED','SOURCE_HELPER_RESOURCE_EXHAUSTED'].includes(terminalCause.code)&&['INVOCATION_MODEL_STEP_BUDGET_EXCEEDED','AGENT_FAILED'].includes(selected.errorCode))return describeFailure(terminalCause.code,'verification');
  return selected;
}
