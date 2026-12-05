import type {ReferenceIndex,SourceItem} from '@cader/dsh-adapter';
import type {SourceWorklist} from './source-worklist.js';
import {sourceItemOwner,verifySourceItem} from './source-worklist.js';

type Scope={tile:number;crop:{left:number;top:number;width:number;height:number}};
const intersects=(a:number[],b:number[])=>a[0]!<b[2]!&&a[2]!>b[0]!&&a[1]!<b[3]!&&a[3]!>b[1]!;
export function knownSourceTexts(index:ReferenceIndex,work:SourceWorklist,box:number[],scope:Scope){
 const view=index.tiles[scope.tile]?.view,c=scope.crop;
 if(!view||box.length!==4||!box.every(Number.isFinite)||box[2]!<=box[0]!||box[3]!<=box[1]!||Math.max(box[2]!-box[0]!,box[3]!-box[1]!)>512||box[0]!<view[0]||box[1]!<view[1]||box[2]!>view[2]||box[3]!>view[3]||!intersects(box,[c.left,c.top,c.left+c.width,c.top+c.height]))throw Error('SOURCE_TEXT_INSPECTION_SCOPE_INVALID');
 const items=index.items.filter((i):i is Extract<SourceItem,{kind:'text'}>=>i.kind==='text'&&intersects(i.bounds,box)&&['committed','verified'].includes(work.items[i.id]?.status??''));
 if(items.length>16)throw Error('SOURCE_TEXT_INSPECTION_CAPACITY');
 return items;
}
export function knownSourceTextObservation(index:ReferenceIndex,work:SourceWorklist,items:Extract<SourceItem,{kind:'text'}>[],entities:Record<string,any>[]){
 return items.map(item=>{
  const state=work.items[item.id]!;
  if(state.entity_ids.length!==1||verifySourceItem(index,item,state,entities).some(check=>check.status!=='pass'))throw Error('SOURCE_TEXT_INSPECTION_NATIVE_CHANGED');
  const entity=entities.find(e=>e.object_id===state.entity_ids[0])!;
  return {source_id:item.id,owner:sourceItemOwner(index,item),source_bounds:item.bounds,entity_ids:state.entity_ids,native_literal:entity.text_string,native_rotation:entity.rotation,native_bounds:entity.bounding_box,native_height:entity.height,native_width_factor:entity.width_factor,quality_accepted:false};
 });
}
/** Layout edits remain local even when the model has seen IDs elsewhere. */
export function assertSourceTextRefitScope(index:ReferenceIndex,ids:string[],localIds:Set<string>,scope?:Scope){
 if(ids.some(id=>!localIds.has(id)))throw Error('SOURCE_TEXT_REFIT_REGION_REQUIRED');
 if(!scope)return;
 const c=scope.crop,v=index.tiles[scope.tile]!.view;
 if(ids.some(id=>{const i=index.items.find(i=>i.id===id);return !i||i.kind!=='text'||sourceItemOwner(index,i)!==scope.tile||i.bounds[0]<v[0]||i.bounds[1]<v[1]||i.bounds[2]>v[2]||i.bounds[3]>v[3]||!intersects(i.bounds,[c.left,c.top,c.left+c.width,c.top+c.height])||(i.bounds[0]+i.bounds[2])/2<c.left||(i.bounds[0]+i.bounds[2])/2>c.left+c.width||(i.bounds[1]+i.bounds[3])/2<c.top||(i.bounds[1]+i.bounds[3])/2>c.top+c.height;}))throw Error('SOURCE_TEXT_REFIT_OUTSIDE_REPAIR_SCOPE');
}
