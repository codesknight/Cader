import {sourceDigest} from './source-worklist.js';
import type {ToolDefinition} from '@cader/dsh-adapter';

/** Only completed control submissions may replace an empty final response.
 * Successful observation/query tools do not complete the current stage. */
export function isProgressiveStageSubmission(name: string) {
    return ['cader_order_source_regions','cader_submit_progressive_plan','cader_submit_progressive_partition','cader_split_progressive_region','cader_submit_region_boundary_links','cader_submit_acceptance_plan','cader_finish_drawing_unit'].includes(name);
}

/** Shared by the real Scheduler and DSH boundary regression, so tests exercise
 * the production submission callback instead of copying its decision. */
export function progressiveStageTools(tools:ToolDefinition[]|undefined,onSubmitted:()=>void,onError:(error:unknown,tool:ToolDefinition,exec:Parameters<ToolDefinition['execute']>[1])=>Promise<void>) {
    return tools?.map(tool=>({...tool,async execute(args:unknown,exec:Parameters<ToolDefinition['execute']>[1]){
        try{const value=await tool.execute(args,exec);if(isProgressiveStageSubmission(tool.name))onSubmitted();return value;}
        catch(error){await onError(error,tool,exec);throw error;}
    }}));
}

/** A source repair ending with queries only still needs a decision. Do not
 * relabel native writes, cancellation, a real error or a verified handoff. */
export function progressiveResponseCode(result:{status:string;errorCode?:string;handoff?:unknown;tools:string[];text:string;public_text?:string},sourceBatch:boolean) {
    const readonly=['cader_source_geometry_group','cader_source_label_group','cader_locate_source_labels','cader_fit_source_path','cader_review_source_label','cader_view_image','cader_quality_diagnostics','cader_load_skill'];
    return result.errorCode??(sourceBatch&&result.status==='failed'&&!result.handoff&&!result.text.trim()&&!result.public_text?.trim()&&result.tools.length>0&&result.tools.every(name=>readonly.includes(name))?'EMPTY_RESPONSE':undefined);
}

/** The full checkpoint/Native ledger remains durable. Never copy thousands
 * of coordinates or text strings into a fresh model instruction after a
 * truncation; the model must re-query the current controlled local tools. */
export function progressiveRecoveryEvidence(newDocumentConfirmed: boolean, operationIds: readonly string[], snapshot: {document?:string|null;entities:Record<string,unknown>[]} | null) {
    return {
        new_document_confirmed: newDocumentConfirmed,
        confirmed_operations: { count: operationIds.length, sha256: sourceDigest(operationIds), recent_operation_ids: operationIds.slice(-32), omitted: Math.max(0,operationIds.length-32), authority:'Complete acknowledged history remains in the durable checkpoint; omitted IDs are not permission to replay.' },
        native_snapshot: snapshot ? {document:snapshot.document,entity_count:snapshot.entities.length,sha256:sourceDigest(snapshot.entities),authority:'Fresh readback summary only. Use existing controlled local queries for fields; this is not visual or task acceptance.'} : null,
        no_replay:true,quality_accepted:false,
    };
}
