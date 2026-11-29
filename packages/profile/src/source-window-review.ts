import type {ReferenceIndex,createLiveRuntime} from '@cader/dsh-adapter';
import {sourceWindowReviewScope,sourceDigest,sourceBatchReviewAccepted} from './source-worklist.js';
import {scopedNativeWindowContainsTargets} from './cad-review-scope.js';

type Runtime=Awaited<ReturnType<typeof createLiveRuntime>>;
type Review=Awaited<ReturnType<Runtime['reviewCadView']>>;
type WindowScope=ReturnType<typeof sourceWindowReviewScope>;
export interface SourceWindowPairBundle {
 contract:'cader-source-window-pairs/1';parent_scope:WindowScope['binding'];
 parts:{scope:WindowScope['binding'];review:Review}[];
 provenance:'Harness conjunction of independent real model reports; no synthesized model verdict or screenshot';
}

/** Each model sees exactly ONE source/CAD pair. The caller owns the fresh
 * Native before/after bracket, including for retained-image reassessment. */
export function sourceWindowPairScopes(index:ReferenceIndex,tile:number,entities:Record<string,any>[],document:string,snapshot:string){
 const parent=sourceWindowReviewScope(index,tile,entities,document,snapshot);
 const crops=parent.view.details?.map(d=>d.sourceView.crop)??[parent.view.sourceView.crop];
 const parts=crops.map((crop,i)=>{
  const tiles=index.tiles.map((t,j)=>j===tile?{...t,view:[crop.left,crop.top,crop.left+crop.width,crop.top+crop.height] as [number,number,number,number]}:t);
  const part=sourceWindowReviewScope({...index,tiles},tile,entities,document,snapshot,false);
  const {id:_id,...body}=part.binding;
  const binding={...body,region:body.region+':pair:'+i,source_window:{...body.source_window,parent_scope_id:parent.binding.id,part_index:i,part_count:crops.length}};
  return {...part,binding:{...binding,id:sourceDigest(binding)}};
 });
 return {parent,parts};
}

export async function reviewSourceWindowPairs(options:{runtime:Pick<Runtime,'setVerificationScope'|'reviewCadView'>;index:ReferenceIndex;tile:number;entities:Record<string,any>[];document:string;snapshot:string;sourcePath:string;task:string;signal?:AbortSignal;onReview?:(review:Review,part:number,bundle:SourceWindowPairBundle)=>Promise<void>|void}):Promise<SourceWindowPairBundle>{
 const {parent,parts}=sourceWindowPairScopes(options.index,options.tile,options.entities,options.document,options.snapshot);
 const result:SourceWindowPairBundle={contract:'cader-source-window-pairs/1',parent_scope:parent.binding,parts:[],provenance:'Harness conjunction of independent real model reports; no synthesized model verdict or screenshot'};
 for(let i=0;i<parts.length;i++){
  const part=parts[i]!;options.runtime.setVerificationScope('source-region-full:'+parent.binding.region+':pair:'+i);
  const requirements=[{id:'indexed_region_fidelity',description:'仅核对当前原图A与CAD图B这一对可见窗口：所有可见符号、线条、标注字形/文字及小数点、线宽、布局和窗口内连接一致，无遗漏或新增。两图采用同一原图像素边界，边界对象在两侧同时截断是预期取景，不把其他分区或窗口外内容当作本窗口缺失。仅按实际两张图像判断，不引用先前审查结论；跨窗口完整性及全图连接另由Harness验收。'}];
  const review=await options.runtime.reviewCadView(JSON.stringify({review_scope:part.binding,requirements,original_request:options.task,entity_snapshot:[],native_snapshot_summary:part.binding.native_window_catalog,verification_scope:'independent-source-window-pair',note:'Only this single A/B pair is supplied. Inspect every visible source detail, including content without matching Native geometry. checked_entity_ids and defect entity_ids must be empty. No individual pixel/entity mapping is claimed; every other part must independently pass before the whole window can pass.'}),options.signal,options.sourcePath,undefined,part.view);
  result.parts.push({scope:part.binding,review});await options.onReview?.(review,i,result);
 }
 return result;
}

export function sourceWindowPairsAccepted(bundle:SourceWindowPairBundle,index:ReferenceIndex,tile:number,entities:Record<string,any>[],document:string,before:string,after:string){
 if(bundle?.contract!=='cader-source-window-pairs/1'||before!==after)return false;
 const expected=sourceWindowPairScopes(index,tile,entities,document,before);
 if(sourceDigest(bundle.parent_scope)!==sourceDigest(expected.parent.binding)||bundle.parts.length!==expected.parts.length)return false;
 return bundle.parts.every((part,i)=>{
  const evidence=part.review.evidence as any;
  return sourceDigest(part.scope)===sourceDigest(expected.parts[i]!.binding)&&sourceDigest(evidence?.review_scope)===sourceDigest(part.scope)&&scopedNativeWindowContainsTargets(evidence)&&/^[a-f0-9]{64}$/.test(evidence?.sha256??'')&&Math.max(evidence?.width??0,evidence?.height??0)>=2048&&evidence?.capture_receipt?.stage==='complete'&&evidence?.capture_receipt?.mutation_uncertain===false&&evidence?.capture_receipt?.restoration_verified===true&&evidence?.capture_receipt?.cleanup_verified===true&&sourceBatchReviewAccepted(part.review,index.source.sha256,document,before,after,'indexed_region_fidelity');
 });
}
