import type { ReferenceIndex, SourceItem, SourceTypographyReport } from '@cader/dsh-adapter';
import { sourceDigest, sourceTextRefitOperation, sourceTextBounds, verifySourceItem } from './source-worklist.js';
import type { SourceWorklist, SourceTextInkProof } from './source-worklist.js';
import { cadRequestDigest } from './cad-arguments.js';

export function sourceTypographyInputs(items: SourceItem[], work: SourceWorklist) {
  return items.filter(i => i.kind === 'text').map(item => ({ id: item.id, bounds: item.bounds, rotation: work.items[item.id]!.rotation ?? (item.bounds[2]-item.bounds[0] >= item.bounds[3]-item.bounds[1] ? 0 : 90) }));
}
export function inkProof(report: SourceTypographyReport, id: string): SourceTextInkProof {
  const proposal = report.items.find(p => p.id === id);
  if (!proposal || proposal.status !== 'clear') throw Error('SOURCE_TEXT_INK_UNCERTAIN: '+id);
  return { source_sha256: report.source_sha256, method: report.method, proposal, report_sha256: sourceDigest(report) };
}
/** Pure admission preparation; caller supplies a NEW observed Native snapshot.
 * No geometry or source literal is changed until acknowledged leaves reconcile. */
export function prepareTextRefitBatch(index: ReferenceIndex, work: SourceWorklist, ids: string[], report: SourceTypographyReport, entities: Record<string,any>[], root: string, mark: number, tool: string) {
  if (!ids.length || new Set(ids).size !== ids.length || ids.length > 64) throw Error('SOURCE_TEXT_REFIT_IDS_INVALID');
  const proofs: Record<string,SourceTextInkProof> = {};
  const operations = ids.map(id => {
    const item=index.items.find(i=>i.id===id), state=work.items[id];
    if (!item || item.kind!=='text' || !state || !['committed','verified'].includes(state.status) || state.entity_ids.length!==1) throw Error('SOURCE_TEXT_REFIT_TARGET_INVALID');
    if (verifySourceItem(index,item,state,entities).some(c=>c.status!=='pass')) throw Error('SOURCE_TEXT_REFIT_NATIVE_PRECONDITION_FAILED');
    const proof=inkProof(report,id), target=sourceTextBounds(index,item,state,proof), current=sourceTextBounds(index,item,state);
    if (sourceDigest(target)===sourceDigest(current)) throw Error('SOURCE_TEXT_LAYOUT_ALREADY_ALIGNED: '+id);
    proofs[id]=proof;
    return {...sourceTextRefitOperation(index,item,state,proof),tool};
  });
  // All leaves/proofs validated before persisting any pending source change.
  work.active_batch={root_call_id:root,ids,operation_mark:mark,arguments_sha256:operations.map(o=>cadRequestDigest(o.tool,o.arguments)),mode:'refine-text-layout',typography_proofs:proofs};
  for(const id of ids)work.items[id]!.pending_typography=proofs[id];
  return {operations};
}
export function typographyCandidates(index:ReferenceIndex, work:SourceWorklist, report:SourceTypographyReport) {
  return report.items.flatMap(proposal=>{
    const item=index.items.find(i=>i.id===proposal.id), state=work.items[proposal.id];
    if(!item||item.kind!=='text'||!state||!['committed','verified'].includes(state.status)||state.entity_ids.length!==1||proposal.status!=='clear')return [];
    const target=sourceTextBounds(index,item,state,inkProof(report,item.id)),current=sourceTextBounds(index,item,state);
    if(sourceDigest(target)===sourceDigest(current))return [];
    return [{id:item.id,text:state.text??item.text,entity_ids:state.entity_ids,original_ocr_bounds:item.bounds,current_fit_bounds:current,source_ink_bounds:target,rotation:proposal.rotation,scope:'Original raster ink, not OCR padding; preserves exact literal and Native identity'}];
  });
}
