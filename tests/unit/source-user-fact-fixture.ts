import {sourceDigest} from '@cader/profile';
// Synthetic complete receipts for deterministic component/DSH tests only;
// never evidence of a real user answer, source reading or CAD execution.
export function labelFact(source:string,bounds:[number,number,number,number],text='R1',supersedes?:string){
 const body={contract:'cader-source-label-confirmation/1' as const,origin:'interactive-user-command' as const,task_id:'fixture',request_sha256:'b'.repeat(64),manifest_sha256:'c'.repeat(64),source_sha256:source,bounds,text,rotation:0 as const,raw_input:JSON.stringify({bounds,text,rotation:0,...supersedes?{supersedes}:{}}),at:'2026-01-01T00:00:00Z',...supersedes?{supersedes}:{},quality_accepted:false as const,not_ocr_success:true as const};
 return {...body,receipt_id:sourceDigest(body)};
}
export function geometryFact(source:string,bounds:[number,number,number,number]){
 const body={contract:'cader-source-geometry-confirmation/1' as const,origin:'interactive-user-command' as const,task_id:'fixture',request_sha256:'b'.repeat(64),manifest_sha256:'c'.repeat(64),source_sha256:source,bounds,classification:'nonliteral-graphic' as const,raw_input:JSON.stringify({kind:'geometry',bounds,classification:'nonliteral-graphic'}),at:'2026-01-01T00:00:00Z',quality_accepted:false as const,not_source_observation:true as const};
 return {...body,receipt_id:sourceDigest(body)};
}
export function frameFact(source:string,bounds:[number,number,number,number],count=1){
 const {receipt_id:_id,...base}=geometryFact(source,bounds),restoration={kind:'complete-frames' as const,expected_count:count,description:'Explicit scoped frame intent fixture; preserve enclosed glyphs and unrelated wires'};
 const body={...base,classification:'frame-outline-intent' as const,restoration,raw_input:JSON.stringify({kind:'geometry',bounds,classification:'frame-outline-intent',restoration})};
 return {...body,receipt_id:sourceDigest(body)};
}
