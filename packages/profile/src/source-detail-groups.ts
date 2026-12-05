import type {RetainedSourceDetailTarget,SourceDetailCrop} from './source-detail-obligations.js';
import {sourceDigest} from './source-worklist.js';

export interface SourceDetailReviewGroup {key:string;crop:SourceDetailCrop;target_keys:string[]}
const union=(a:SourceDetailCrop,b:SourceDetailCrop)=>{const left=Math.min(a.left,b.left),top=Math.min(a.top,b.top);return{left,top,width:Math.max(a.left+a.width,b.left+b.width)-left,height:Math.max(a.top+a.height,b.top+b.height)-top};};
/** A scheduling partition only: preserve every target and checklist condition.
 * Caller supplies ONE validated source window. Never enlarge a shared closeup beyond256 source pixels,
 * or exceed24 explicit conditions (leaving room in the32-row report Schema).
 * Larger original obligations retain their exact individual window. */
export function sourceDetailReviewGroups(targets:readonly RetainedSourceDetailTarget[]):SourceDetailReviewGroup[]{
 if(new Set(targets.map(t=>t.key)).size!==targets.length||new Set(targets.map(t=>t.source_sha256)).size>1)throw Error('SOURCE_DETAIL_GROUP_TARGETS_INVALID');
 const groups:{crop:SourceDetailCrop;targets:RetainedSourceDetailTarget[]}[]=[];
 for(const target of [...targets].sort((a,b)=>Math.max(b.crop.width,b.crop.height)-Math.max(a.crop.width,a.crop.height)||a.key.localeCompare(b.key))){
  const fits=groups.find(g=>{const c=union(g.crop,target.crop);return g.targets.length<24&&Math.max(c.width,c.height)<=256;});
  if(fits){fits.crop=union(fits.crop,target.crop);fits.targets.push(target);}else groups.push({crop:structuredClone(target.crop),targets:[target]});
 }
 return groups.map(g=>{const ordered=g.targets.sort((a,b)=>a.key.localeCompare(b.key));return{key:sourceDigest({contract:'retained-source-detail-group/1',crop:g.crop,targets:ordered}),crop:g.crop,target_keys:ordered.map(t=>t.key)};});
}

/** Actual calibrated rendered content, not padded PNG dimensions, must provide
 * >=4 Native pixels per original source pixel in BOTH directions for sharing.
 * Failure keeps obligations pending; no screen scaling invents new evidence. */
export function sourceDetailGroupImageResolved(evidence:unknown,crop:SourceDetailCrop){
 const e=evidence as any,frame=e?.plot_frame,px=frame?.crop,window=e?.review_scope?.view?.world_window;
 return Boolean(frame&&px&&Array.isArray(window)&&window.length===4&&window.every(Number.isFinite)&&Array.isArray(frame.world_window)&&frame.world_window.length===4&&frame.world_window.every(Number.isFinite)&&[px.left,px.top,px.width,px.height,e.width,e.height].every(Number.isSafeInteger)&&px.left>=0&&px.top>=0&&px.width>0&&px.height>0&&px.left+px.width<=e.width&&px.top+px.height<=e.height&&sourceDigest(frame.world_window)===sourceDigest(window)&&px.width/crop.width>=4&&px.height/crop.height>=4);
}
