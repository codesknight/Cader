import {createHash} from 'node:crypto';
export interface SourceWindowVisitIdentity {
 region:string;view?:number[];source:string;request:string;connection?:string|null;
 native_target?:{instance_id:string;document_id:string}|null;document?:string|null;
}
export interface SourceWindowVisit {
 binding_sha256:string;review_sha256:string;observed_at:string;purpose:'scheduling-only';
 reviewed_fork_origin?:{original_manifest_sha256:string;original_binding_sha256:string;acceptance_reused:false};
}
const hash=(v:unknown)=>createHash('sha256').update(JSON.stringify(v)).digest('hex');
export function sourceWindowVisitKey(v:SourceWindowVisitIdentity){
 return hash({contract:'source-window-visit/1',region:v.region,view:v.view,source:v.source,request:v.request,connection:v.connection,native_target:v.native_target,document:v.document});
}
/** Scheduling only: an old owner's rebound hint cannot stand in for a fresh
 * window inspection on this connection. Retain its history between unseen
 * windows and windows already inspected by the current owner. */
export function sourceWindowReviewPriority(region:{window_review?:unknown;source_window_visit?:SourceWindowVisit},expectedBinding:string):0|1|2{
 if(region.window_review)return 2;
 const visit=region.source_window_visit;
 if(!visit||visit.purpose!=='scheduling-only'||visit.binding_sha256!==expectedBinding)return 0;
 return visit.reviewed_fork_origin?1:2;
}
/** Call only AFTER the existing reviewed checkpoint and complete new Native
 * mapping gates. Rebind ordering metadata; every old acceptance is retired. */
export function rebindReviewedSourceWindowVisit(marker:SourceWindowVisit|undefined,old:SourceWindowVisitIdentity,next:SourceWindowVisitIdentity,manifest:string):SourceWindowVisit|undefined{
 const complete=(v:SourceWindowVisitIdentity)=>v.connection&&v.document&&v.native_target?.instance_id&&v.native_target.document_id&&Array.isArray(v.view)&&v.view.length===4&&v.view.every(Number.isFinite);
 if(!marker||marker.purpose!=='scheduling-only'||!complete(old)||!complete(next)||marker.binding_sha256!==sourceWindowVisitKey(old)||!(/^[a-f0-9]{64}$/.test(marker.review_sha256)&&/^[a-f0-9]{64}$/.test(manifest))||!Number.isFinite(Date.parse(marker.observed_at))||old.region!==next.region||old.source!==next.source||old.request!==next.request||hash(old.view)!==hash(next.view))return undefined;
 return {binding_sha256:sourceWindowVisitKey(next),review_sha256:marker.review_sha256,observed_at:marker.observed_at,purpose:'scheduling-only',reviewed_fork_origin:{original_manifest_sha256:manifest,original_binding_sha256:marker.binding_sha256,acceptance_reused:false}};
}
