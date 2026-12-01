import { createHash } from 'node:crypto';
import type { ToolDefinition } from '@deepseek-ai/dsh-tools';
import { readReferenceImage } from '@cader/config';
import type { AgentResult } from './live.js';
import type { PixelBox, ReferenceIndex } from './reference-index.js';
import { IMAGE_VIEW_PREPARATION, prepareImageView } from './image-view.js';
import { assertToolArguments } from './tool-validation.js';
export const SOURCE_GEOMETRY_ROLE_REVISION = 'source-geometry-role/1';
export interface SourceGeometryRoleReading {
    status: 'clear' | 'uncertain' | 'reject';
    source_region_observable: boolean;
    contains_literal_text: boolean;
    source_blank: boolean;
    uncertainties: string[];
    evidence: string;
}
export interface SourceGeometryRoleEvidence {
    contract: 'cader-source-geometry-role/1';
    report_schema_revision: string;
    image_preparation_revision: string;
    source_sha256: string;
    bounds: PixelBox;
    quality_accepted: false;
    attempts: {
        id: string;
        reading: SourceGeometryRoleReading;
        view_sha256: string;
        context_sha256: string;
        view: {
            crop: {
                left: number;
                top: number;
                width: number;
                height: number;
            };
            display_scale: number;
        };
    }[];
}
/** Two actual-source-only observations classify the ROI, not a proposed CAD
 * shape. A literal/uncertain region cannot bypass the existing text gate. */
export async function observeSourceGeometry(run: (profile: string, instruction: string, request: any) => Promise<AgentResult>, profile: string, root: string, path: string, index: ReferenceIndex, bounds: PixelBox, signal?: AbortSignal, reserve: () => void = () => { }): Promise<SourceGeometryRoleEvidence> {
    const image = await readReferenceImage(root, path), sha = createHash('sha256').update(image.data).digest('hex');
    if (sha !== index.source.sha256)
        throw Error('REFERENCE_CHANGED_RESELECT_REQUIRED');
    if (bounds.length !== 4 || !bounds.every(Number.isSafeInteger) || bounds[0] < 0 || bounds[1] < 0 || bounds[2] > image.width || bounds[3] > image.height || bounds[2] <= bounds[0] || bounds[3] <= bounds[1] || Math.max(bounds[2] - bounds[0], bounds[3] - bounds[1]) > 480)
        throw Error('SOURCE_GEOMETRY_ROLE_SCOPE');
    const attempts: SourceGeometryRoleEvidence['attempts'] = [];
    for (const padding of [3, 1]) {
        reserve();
        const left = Math.max(0, bounds[0] - padding), top = Math.max(0, bounds[1] - padding), right = Math.min(image.width, bounds[2] + padding), bottom = Math.min(image.height, bounds[3] + padding), crop = { left, top, width: right - left, height: bottom - top }, view = { crop, display_scale: Math.min(8, Math.max(1, Math.ceil(768 / Math.max(crop.width, crop.height)))) };
        const cx = Math.max(0, bounds[0] - 32), cy = Math.max(0, bounds[1] - 32), context = { crop: { left: cx, top: cy, width: Math.min(image.width, bounds[2] + 32) - cx, height: Math.min(image.height, bounds[3] + 32) - cy }, display_scale: 2 };
        const pixels = await prepareImageView(root, path, view), contextPixels = await prepareImageView(root, path, context);
        if (pixels.audit.source_sha256 !== sha || contextPixels.audit.source_sha256 !== sha)
            throw Error('REFERENCE_CHANGED_RESELECT_REQUIRED');
        let reading: SourceGeometryRoleReading | undefined;
        const tool: ToolDefinition = { name: 'cader_submit_source_geometry_observation', description: 'Classify the actual boxed source ROI only: observable graphic/blank versus literal text or uncertainty. Never approve a proposed shape, Native operation or final task.', parameters: { type: 'object', additionalProperties: false, properties: { status: { type: 'string', enum: ['clear', 'uncertain', 'reject'] }, source_region_observable: { type: 'boolean' }, contains_literal_text: { type: 'boolean' }, source_blank: { type: 'boolean' }, uncertainties: { type: 'array', maxItems: 8, items: { type: 'string', minLength: 1, maxLength: 160 } }, evidence: { type: 'string', minLength: 1, maxLength: 600 } }, required: ['status', 'source_region_observable', 'contains_literal_text', 'source_blank', 'uncertainties', 'evidence'], allOf: [{ if: { properties: { status: { const: 'clear' } }, required: ['status'] }, then: { properties: { source_region_observable: { const: true }, contains_literal_text: { const: false }, uncertainties: { type: 'array', maxItems: 0 } } } }] }, output: { schema: { type: 'string' }, render: (_a, v) => [{ type: 'text', text: String(v) }] }, async execute(args, exec) { assertToolArguments(tool, args); reading = structuredClone(args as SourceGeometryRoleReading); exec.concludeTurn(); return JSON.stringify({ reading, quality_accepted: false }); } };
        const instruction = '只观察实际原图，不执行CAD，不推断工程常用值。本轮仅提交cader_submit_source_geometry_observation；实际BASE与未旋转原图CONTEXT已直接附上，无view工具入口。判断BASE指定框内是否为可直接观察的图形区域或明确空白，不做全图清点，不数所有组件，不设计新图。若框内含任何字面标注（数字、单位、型号、中文或普通文字），contains_literal_text=true并reject/uncertain，交回既有文字门；不能借几何重建改字。仅在上下文明确表明是图形短笔/交叉线时才将其视为图形，不把符号猜成字符；无法区分则uncertain。边界外CONTEXT只用于辨别，不把框外文字算入框内。灰度细节或连接存在歧义则保持uncertain并列出；不得凭工程知识补线。clear必须区域完整可观察、无字面文字、uncertainties为空。source_blank只描述框内实际是否无可见源墨迹；放大不增加源信息。不要给CAD或任务完成结论。';
        const result = await run(profile, instruction + JSON.stringify({ source_region_box: [[(bounds[0] - left) / crop.width, (bounds[1] - top) / crop.height], [(bounds[2] - left) / crop.width, (bounds[3] - top) / crop.height]], coordinates: 'normalized-unrotated-BASE-top-left-y-down' }), { image: path, imageView: view, sourceDetails: [{ path, view: context, label: 'ACTUAL SOURCE CONTEXT ONLY; not CAD or producer geometry; classify only the boxed BASE region.' }], independentEvidence: true, observationViewAware: true, observationFrame: [[left / image.width, top / image.height], [right / image.width, bottom / image.height]], signal, onlyTools: [tool.name], extraTools: [tool], maxImageViews: 0, maxModelSteps: 3, schemaRepair: { tool: tool.name, maxSteps: 1, preserveFields: ['status', 'source_region_observable', 'contains_literal_text', 'source_blank', 'uncertainties'] }, taskState: () => ({ phase: 'reference', source_sha256: sha, evidence_scope: 'Source ROI roles only, no proposed geometry, old CAD or prior reader verdict' }), resultText: () => reading ? JSON.stringify(reading) : undefined });
        if (result.status !== 'succeeded' || !reading)
            throw Error(result.errorCode ?? 'SOURCE_GEOMETRY_ROLE_REPORT_INVALID');
        attempts.push({ id: result.id, reading, view, view_sha256: pixels.audit.view_sha256, context_sha256: contextPixels.audit.view_sha256 });
    }
    return { contract: 'cader-source-geometry-role/1', report_schema_revision: SOURCE_GEOMETRY_ROLE_REVISION, image_preparation_revision: IMAGE_VIEW_PREPARATION, source_sha256: sha, bounds: [...bounds], quality_accepted: false, attempts };
}
