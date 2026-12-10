import { createHash } from 'node:crypto';
import sharp from 'sharp';
import type { ToolDefinition } from '@deepseek-ai/dsh-tools';
import { readReferenceImage } from '@cader/config';
import type { AgentResult } from './live.js';
import type { PixelBox, ReferenceIndex } from './reference-index.js';
import { IMAGE_VIEW_PREPARATION, prepareImageView } from './image-view.js';
import { assertToolArguments } from './tool-validation.js';
export const SOURCE_GEOMETRY_ROLE_REVISION = 'source-geometry-role/1';
export interface SourceGeometryClassification {
    receipt_id: string; source_sha256: string; bounds: PixelBox; classification: 'nonliteral-graphic'|'frame-outline-intent';
    restoration?:{kind:'complete-frames';expected_count:number;description:string};
}
/** User facts classify only their bound source pixels, never proposed CAD. */
export function scopedGeometryClassifications(facts: readonly SourceGeometryClassification[], source: string, bounds: PixelBox): SourceGeometryClassification[] {
    if(facts.length>256)throw Error('SOURCE_GEOMETRY_CONFIRMATION_CAPACITY');
    const result:SourceGeometryClassification[]=[];
    for(const f of facts){
        const b=f?.bounds;
        if(!f||!(/^[a-f0-9]{64}$/.test(f.receipt_id))||!(/^[a-f0-9]{64}$/.test(f.source_sha256))||f.source_sha256!==source||!['nonliteral-graphic','frame-outline-intent'].includes(f.classification)||!Array.isArray(b)||b.length!==4||!b.every(Number.isSafeInteger)||b[0]<0||b[1]<0||b[2]<=b[0]||b[3]<=b[1]||Math.max(b[2]-b[0],b[3]-b[1])>512)throw Error('SOURCE_GEOMETRY_CONFIRMATION_INVALID');
        if(f.classification==='frame-outline-intent'?(!f.restoration||f.restoration.kind!=='complete-frames'||!Number.isSafeInteger(f.restoration.expected_count)||f.restoration.expected_count<1||f.restoration.expected_count>16||typeof f.restoration.description!=='string'||!f.restoration.description.trim()||f.restoration.description.length>1000):f.restoration!==undefined)throw Error('SOURCE_GEOMETRY_CONFIRMATION_INVALID');
        if(b[0]<bounds[2]&&b[2]>bounds[0]&&b[1]<bounds[3]&&b[3]>bounds[1])result.push({receipt_id:f.receipt_id,source_sha256:f.source_sha256,bounds:[...b],classification:f.classification,...f.restoration?{restoration:structuredClone(f.restoration)}:{}});
    }
    if(new Set(result.map(f=>f.receipt_id)).size!==result.length||result.length>8)throw Error('SOURCE_GEOMETRY_CONFIRMATION_CAPACITY');
    return result.sort((a,b)=>a.receipt_id.localeCompare(b.receipt_id));
}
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
    user_source_facts?: SourceGeometryClassification[];
    attempts: {
        id: string;
        reading: SourceGeometryRoleReading;
        view_sha256: string;
        context_sha256: string;
        blank_recheck?: {
            initial_id: string;
            initial_reading: SourceGeometryRoleReading;
            witness: SourceRoleInkWitness;
            max_rechecks: 1;
        };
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
/** A source-only contradiction witness, never a text reading or geometry approval. */
export interface SourceRoleInkWitness {
    contract: 'source-role-ink-witness/1';
    source_sha256: string;
    bounds: PixelBox;
    contrast_threshold: 64;
    contrast_pixels: number;
    region_pixels: number;
    contrast_bounds: PixelBox | null;
    quality_accepted: false;
}
async function sourceRoleInk(data: Buffer, source: string, bounds: PixelBox): Promise<SourceRoleInkWitness> {
    const raw=await sharp(data,{limitInputPixels:40_000_000}).flatten({background:'#ffffff'}).toColourspace('srgb').removeAlpha().raw().toBuffer({resolveWithObject:true});
    const at=(x:number,y:number)=>Array.from(raw.data.subarray((y*raw.info.width+x)*raw.info.channels,(y*raw.info.width+x)*raw.info.channels+3));
    const corners=[at(0,0),at(raw.info.width-1,0),at(0,raw.info.height-1),at(raw.info.width-1,raw.info.height-1)];
    const background=[0,1,2].map(c=>{const v=corners.map(p=>p[c]!).sort((a,b)=>a-b);return(v[1]!+v[2]!)/2;});
    let count=0,left=bounds[2],top=bounds[3],right=bounds[0],bottom=bounds[1];
    for(let y=bounds[1];y<bounds[3];y++)for(let x=bounds[0];x<bounds[2];x++){
        const offset=(y*raw.info.width+x)*raw.info.channels;
        if(background.some((v,c)=>Math.abs(raw.data[offset+c]!-v)>=64)){count++;left=Math.min(left,x);top=Math.min(top,y);right=Math.max(right,x+1);bottom=Math.max(bottom,y+1);}
    }
    return{contract:'source-role-ink-witness/1',source_sha256:source,bounds:[...bounds],contrast_threshold:64,contrast_pixels:count,region_pixels:(bounds[2]-bounds[0])*(bounds[3]-bounds[1]),contrast_bounds:count?[left,top,right,bottom]:null,quality_accepted:false};
}
/** Two actual-source-only observations classify the ROI, not a proposed CAD
 * shape. A literal/uncertain region cannot bypass the existing text gate. */
export async function observeSourceGeometry(run: (profile: string, instruction: string, request: any) => Promise<AgentResult>, profile: string, root: string, path: string, index: ReferenceIndex, bounds: PixelBox, signal?: AbortSignal, reserve: () => void = () => { }, confirmations: readonly SourceGeometryClassification[] = [], onRecheck:(event:{type:string;[key:string]:unknown})=>void=()=>{}): Promise<SourceGeometryRoleEvidence> {
    const image = await readReferenceImage(root, path), sha = createHash('sha256').update(image.data).digest('hex');
    if (sha !== index.source.sha256)
        throw Error('REFERENCE_CHANGED_RESELECT_REQUIRED');
    if (bounds.length !== 4 || !bounds.every(Number.isSafeInteger) || bounds[0] < 0 || bounds[1] < 0 || bounds[2] > image.width || bounds[3] > image.height || bounds[2] <= bounds[0] || bounds[3] <= bounds[1] || Math.max(bounds[2] - bounds[0], bounds[3] - bounds[1]) > 480)
        throw Error('SOURCE_GEOMETRY_ROLE_SCOPE');
    const facts=scopedGeometryClassifications(confirmations,sha,bounds);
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
        const factInstruction=facts.some(f=>f.classification==='frame-outline-intent')?'只有classification=nonliteral-graphic的事实确认该框是非文字图形。frame-outline-intent只确认目标应补全该框线的扫描断缝，不判定框内笔画是否字面文字，不批准候选或连接其它导线。本轮仍仅独立观察实际原图角色、可见性与空白；客观描述原始断缝，不把已确认的补框意图与源图角色混为一谈，不给CAD验收。':facts.length?'用户已明确确认下列原图像素框内为非文字图形。只在各事实框的像素范围内使用该分类；框外、源可观察性、空白、灰度/连接歧义仍须独立判定。事实不是拟议CAD、几何支持或验收通过，不提供任何预期形状。':'';
        const invoke=(extra='')=>run(profile, instruction + factInstruction +extra+ '\nSOURCE_OBSERVATION_INPUT\n' + JSON.stringify({ user_confirmed_source_classifications:facts.map(f=>({...f,base_intersection:[[(Math.max(f.bounds[0],bounds[0])-left)/crop.width,(Math.max(f.bounds[1],bounds[1])-top)/crop.height],[(Math.min(f.bounds[2],bounds[2])-left)/crop.width,(Math.min(f.bounds[3],bounds[3])-top)/crop.height]],coordinates:'normalized-unrotated-BASE-top-left-y-down'})), source_region_box: [[(bounds[0] - left) / crop.width, (bounds[1] - top) / crop.height], [(bounds[2] - left) / crop.width, (bounds[3] - top) / crop.height]], coordinates: 'normalized-unrotated-BASE-top-left-y-down' }), { image: path, imageView: view, sourceDetails: [{ path, view: context, label: 'ACTUAL SOURCE CONTEXT ONLY; not CAD or producer geometry; classify only the boxed BASE region.' }], independentEvidence: true, observationViewAware: true, observationFrame: [[left / image.width, top / image.height], [right / image.width, bottom / image.height]], signal, onlyTools: [tool.name], extraTools: [tool], maxImageViews: 0, maxModelSteps: 3, schemaRepair: { tool: tool.name, maxSteps: 1, preserveFields: ['status', 'source_region_observable', 'contains_literal_text', 'source_blank', 'uncertainties'] }, taskState: () => ({ phase: 'reference', source_sha256: sha, evidence_scope: 'Source ROI roles only, no proposed geometry, old CAD or prior reader verdict' }), resultText: () => reading ? JSON.stringify(reading) : undefined });
        let result=await invoke();
        if (result.status !== 'succeeded' || !reading)
            throw Error(result.errorCode ?? 'SOURCE_GEOMETRY_ROLE_REPORT_INVALID');
        let recheck:SourceGeometryRoleEvidence['attempts'][number]['blank_recheck'];
        if(reading.status==='clear'&&reading.source_region_observable&&reading.source_blank&&!reading.contains_literal_text&&!reading.uncertainties.length){
            const witness=await sourceRoleInk(image.data,sha,bounds);
            if(witness.contrast_pixels>0){
                recheck={initial_id:result.id,initial_reading:structuredClone(reading),witness,max_rechecks:1};
                onRecheck({type:'source.geometry_role_recheck',reason:'SOURCE_BLANK_CONTRADICTS_SOURCE_PIXELS',initial:recheck,view_sha256:pixels.audit.view_sha256,context_sha256:contextPixels.audit.view_sha256,quality_accepted:false});
                reserve();reading=undefined;
                result=await invoke('\n独立复核同一实际原图ROI。下列数据只统计该ROI相对原图页角背景的强对比像素，不是文字识别、候选形状、CAD结果或通过要求。请重新查看实际BASE指定框；可见墨迹与字面/图形分类仍须你独立判断，不确定就uncertain，不要为了匹配计数而改判。SOURCE_PIXEL_WITNESS\n'+JSON.stringify(witness));
                if(result.status!=='succeeded'||!reading)throw Error(result.errorCode??'SOURCE_GEOMETRY_ROLE_REPORT_INVALID');
                if(result.id===recheck.initial_id)throw Error('SOURCE_GEOMETRY_ROLE_RECHECK_ID_REQUIRED');
            }
        }
        attempts.push({ id: result.id, reading, view, view_sha256: pixels.audit.view_sha256, context_sha256: contextPixels.audit.view_sha256,...recheck?{blank_recheck:recheck}:{} });
    }
    return { contract: 'cader-source-geometry-role/1', report_schema_revision: SOURCE_GEOMETRY_ROLE_REVISION, image_preparation_revision: IMAGE_VIEW_PREPARATION, source_sha256: sha, bounds: [...bounds], quality_accepted: false, ...(facts.length?{user_source_facts:facts}:{}), attempts };
}
