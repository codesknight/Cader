import {assertSourceLabelConfirmation} from './source-label-confirmation.js';
import {assertSourceGeometryConfirmation} from './source-geometry-confirmation.js';
import type {SourceWorklist} from './source-worklist.js';
import {sourceDigest} from './source-worklist.js';
export type SourceUserFacts=Pick<SourceWorklist,'source_sha256'|'source_label_confirmations'|'source_geometry_confirmations'>;
type Crop={left:number;top:number;width:number;height:number};
/** Actual CLI receipts only. Never infer a source fact from CAD strings or a
 * model vote, and never transmit facts for an unrelated source/crop. */
export function scopedSourceUserFacts(work:SourceUserFacts|undefined,source:string,crop:Crop){
 if(!work)return undefined;
 if(work.source_sha256!==source)throw Error('SOURCE_USER_FACT_SOURCE_CHANGED');
 const overlaps=(b:readonly number[])=>b[0]!<crop.left+crop.width&&b[2]!>crop.left&&b[1]!<crop.top+crop.height&&b[3]!>crop.top;
 const labels=(work.source_label_confirmations??[]).map(assertSourceLabelConfirmation),retired=new Set(labels.map(f=>f.supersedes));
 const geometry=(work.source_geometry_confirmations??[]).map(assertSourceGeometryConfirmation);
 if([...labels,...geometry].some(f=>f.source_sha256!==source))throw Error('SOURCE_USER_FACT_SOURCE_CHANGED');
 const visibleLabels=labels.filter(f=>!retired.has(f.receipt_id)&&overlaps(f.bounds)).map(f=>({confirmation_id:f.receipt_id,bounds:[...f.bounds],text:f.text,rotation:f.rotation}));
 const visibleGeometry=geometry.filter(f=>overlaps(f.bounds)).map(f=>({confirmation_id:f.receipt_id,bounds:[...f.bounds],classification:f.classification,...f.restoration?{restoration:structuredClone(f.restoration)}:{}}));
 if(!visibleLabels.length&&!visibleGeometry.length)return undefined;
 const body={contract:'cader-scoped-source-user-facts/1',source_sha256:source,crop:{...crop},labels:visibleLabels,geometry:visibleGeometry,quality_accepted:false,
  authority:visibleGeometry.some(f=>f.classification==='frame-outline-intent')?'Actual explicit user facts for these exact ORIGINAL source boxes and visible intersections, not OCR or model opinion. They resolve only the stated literal/orientation/classification or scoped frame-outline intent. Frame intent does not classify enclosed glyphs, change other wires, or authorize arbitrary connections. Do not contradict confirmed intent using scan breaks. Independently check actual CAD visibility, literal, placement and relationships; no Native or visual acceptance is granted, and unrelated boxes are not covered.':'Actual explicit user facts for these exact ORIGINAL source boxes and visible intersections, not OCR or model opinion. They resolve only source literal/orientation/classification. Do not contradict them using an ambiguous source-pixel guess. Independently check actual CAD visibility, literal, placement and relationships; no Native or visual acceptance is granted, and unrelated boxes are not covered.'};
 return{...body,sha256:sourceDigest(body)};
}
