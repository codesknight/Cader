import type {ReferenceIndex,SourceItem,SourceFrameTargetInput} from '@cader/dsh-adapter';
import {scopedGeometryClassifications} from '@cader/dsh-adapter';
import type {SourceGeometryConfirmation} from './source-geometry-confirmation.js';
import {assertSourceGeometryConfirmation} from './source-geometry-confirmation.js';
import {sourceDigest} from './source-worklist.js';

/** Recognize only a closed axis-aligned frame; a general polygon is not a
 * frame-completion authority, even inside a confirmed context box. */
export function sourceRectangle(item:SourceItem){
 if(item.kind!=='path'||!item.closed)return null;
 const points=item.points.length===5&&sourceDigest(item.points[0])===sourceDigest(item.points[4])?item.points.slice(0,4):item.points;
 if(points.length!==4||points.some(p=>p.length!==2||p.some(n=>!Number.isFinite(n)))||new Set(points.map(p=>sourceDigest(p))).size!==4)return null;
 const xs=points.map(p=>p[0]),ys=points.map(p=>p[1]),bounds:[number,number,number,number]=[Math.min(...xs),Math.min(...ys),Math.max(...xs),Math.max(...ys)];
 if(bounds[2]-bounds[0]<4||bounds[3]-bounds[1]<4||points.some(([x,y],i)=>![bounds[0],bounds[2]].includes(x)||![bounds[1],bounds[3]].includes(y)||(x!==points[(i+1)%4]![0]&&y!==points[(i+1)%4]![1])))return null;
 return bounds;
}
export function sourceFrameTarget(index:ReferenceIndex,box:[number,number,number,number],targets:SourceItem[],facts:readonly SourceGeometryConfirmation[]=[]):SourceFrameTargetInput|undefined{
 if(!facts.some(f=>f.classification==='frame-outline-intent'))return undefined;
 for(const f of facts.filter(f=>f.classification==='frame-outline-intent'))assertSourceGeometryConfirmation(f);
 const visible=scopedGeometryClassifications(facts,index.source.sha256,box).filter(f=>f.classification==='frame-outline-intent');
 if(!visible.length)return undefined;
 const frames:SourceFrameTargetInput['frames']=[],used=new Map<string,typeof visible[number]>();
 for(const item of targets){const bounds=sourceRectangle(item);if(!bounds)continue;const width=item.kind==='path'?item.stroke_width??1:1;if(!Number.isFinite(width)||width<.5||width>3||bounds[0]<=box[0]||bounds[1]<=box[1]||bounds[2]>=box[2]||bounds[3]>=box[3])continue;
  const eligible=visible.filter(f=>bounds[0]>f.bounds[0]&&bounds[1]>f.bounds[1]&&bounds[2]<f.bounds[2]&&bounds[3]<f.bounds[3]);if(!eligible.length)continue;if(eligible.length!==1)throw Error('SOURCE_FRAME_INTENT_AMBIGUOUS');const f=eligible[0]!;used.set(f.receipt_id,f);frames.push({item_id:item.id,confirmation_id:f.receipt_id,bounds,width});
 }
 const byBounds=new Map<string,number[]>();
 frames.forEach((frame,i)=>{const key=sourceDigest(frame.bounds),indices=byBounds.get(key)??[];indices.push(i);byBounds.set(key,indices);});
 const duplicate_groups=[...byBounds.values()].filter(indices=>indices.length>1).map(indices=>({bounds:frames[indices[0]!]!.bounds,frame_indices:indices,item_ids:indices.map(i=>frames[i]!.item_id)}));
 if(duplicate_groups.length)throw Error(JSON.stringify({code:'SOURCE_FRAME_TARGET_DUPLICATE',dispatched:false,source_bounds:box,candidate_frame_count:frames.length,unique_frame_count:byBounds.size,duplicate_frame_count:frames.length-byBounds.size,duplicate_groups,proposal_not_modified:true,feedback:'Each confirmed frame needs a distinct outline. Equal frame bounds remain duplicates with different IDs, winding, start corners or widths. Inspect the actual source and correct the proposed shapes or preservation choice while retaining complete source membership and the exact queried group_ref/bounds. The proposal is unchanged; all source, Native, visual, count and budget gates still apply.'}));
 for(const f of used.values())if(frames.filter(r=>r.confirmation_id===f.receipt_id).length>f.restoration!.expected_count)throw Error('SOURCE_FRAME_TARGET_COUNT');
 if(!frames.length)return undefined;
 return {contract:'source-user-frame-target/1',confirmations:[...used.values()],frames};
}

export function sourceFrameVisualRequirements(facts:{geometry:{confirmation_id:string;classification:string;restoration?:{expected_count:number;description:string}}[]}|undefined){
 return (facts?.geometry??[]).filter(f=>f.classification==='frame-outline-intent'&&f.restoration).map(f=>({id:'source_frames_intent_'+f.confirmation_id.slice(0,16),description:'按该处明确用户意图核对当前可见交集的框边完整、笔画及相对布局：'+f.restoration!.description+'。允许该框线补全所需的扫描断缝变化，不自动连接其它导线，不改变框内文字/图形类别；缺陷范围外不豁免。完整目标共'+f.restoration!.expected_count+'框，跨当前取景部分由其它窗口及整图另验。用户意图不是CAD通过，必须观察实际CAD。'}));
}

/** A complete queried scope must express the complete confirmed frame goal.
 * Partial queries remain legal and final acknowledged counts are still required.
 * Run before Native snapshots/source readers, without changing any proposal. */
export function assertSourceFrameCandidate(index:ReferenceIndex,box:[number,number,number,number],targets:SourceItem[],facts:readonly SourceGeometryConfirmation[]=[]){
 // Partial proposals also need unique frame targets before source workers.
 const target=sourceFrameTarget(index,box,targets,facts);
 const complete=facts.filter(f=>f.classification==='frame-outline-intent'&&box[0]<=f.bounds[0]&&box[1]<=f.bounds[1]&&box[2]>=f.bounds[2]&&box[3]>=f.bounds[3]);
 if(!complete.length)return;
 const counts=complete.map(f=>{assertSourceGeometryConfirmation(f);return{confirmation_id:f.receipt_id,bounds:f.bounds,expected_closed_frames:f.restoration!.expected_count,proposed_closed_frames:target?.frames.filter(r=>r.confirmation_id===f.receipt_id).length??0};});
 if(counts.some(c=>c.proposed_closed_frames!==c.expected_closed_frames))throw Error(JSON.stringify({code:'SOURCE_FRAME_INTENT_INCOMPLETE',dispatched:false,source_bounds:box,frame_intent_counts:counts,proposal_not_modified:true,feedback:'This query covers the complete user-confirmed frame scope. Express every requested complete frame as an observed axis-aligned rectangle or closed four-corner path; an open C/U polyline is not a completed frame. Keep interior strokes and other wires/source gaps and protected ports unchanged. Alternatively query a smaller complete local group within existing defect/owner limits; final acknowledged frame count still must satisfy the full intent. Do not alter this group_ref/bounds, invent corners, join other wires, drop members or bypass independent source/Native/visual checks.'}));
}
