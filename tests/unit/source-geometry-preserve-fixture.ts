import {geometryFixture} from './source-geometry-fixture.js';
import {sourceGeometryGroup,sourceGeometryCandidate,sourceGeometrySupportInput,sourceDigest,createSourceWorklist,prepareSourceGeometryRevision} from '@cader/profile';
// Explicit deterministic source and Native fixtures, never real CAD evidence.
export function preservationFixture(crossing=false):any{
 const f=geometryFixture(crossing?{crossing:true}:undefined);
 const keep:any={id:'keep',kind:'path',status:'proposal',points:[[55,80],[85,80]],closed:false,stroke_width:1,bounds:[55,80,85,80],pixel_length:30};
 f.index.items.push(keep);f.work.index_sha256=sourceDigest(f.index);f.work.items.keep={...createSourceWorklist(f.index,'immutable-old').items.keep,status:'verified',entity_ids:[3],operation_ids:['keep-original'],history:[{reason:'original-stable-member'}]};f.entities.push(f.native(keep,f.work.items.keep,3));
 f.group=sourceGeometryGroup(f.index,f.work,[50,50,90,90],{tile:0,crop:{left:50,top:50,width:40,height:40},source_ids:['old']});
 f.proposal={...f.proposal,group_ref:f.group.group_ref,preserve_ids:['keep']};
 f.refresh=()=>{
  f.candidate=sourceGeometryCandidate(f.index,f.work,f.group,f.proposal);const input=sourceGeometrySupportInput(f.index,f.group,f.candidate.inside);
  const pixels=(i:any)=>i.id==='keep'?30:crossing?40:20,total=input.items.reduce((n:number,i:any)=>n+pixels(i),0);
  f.support={...f.support,input_sha256:sourceDigest(input),proposed_item_ids:input.items.map((i:any)=>i.id),source_blank:!input.items.length,source_pixels:total,proposal_pixels:total,source_topology:{...f.support.source_topology,components:input.items.length},proposal_topology:{...f.support.proposal_topology,components:input.items.length},path_checks:input.items.map((i:any)=>({id:i.id,source_supported:true,rendered_pixels:pixels(i),unexplained_pixels:0,width_envelope_pixels:pixels(i),width_envelope_unexplained_pixels:0}))};
  f.evidence={...f.evidence,group_ref:f.group.group_ref,targets_sha256:sourceDigest(f.candidate.inside),support:{path:'deterministic-support',report:f.support}};
 };f.refresh();
 f.prepare=(current=f.entities,capacity=crossing?4:2)=>prepareSourceGeometryRevision(f.index,f.work,f.group,f.proposal,f.evidence,current,'preserve-root',0,capacity);
 f.ack=(i:number)=>{const leaf=f.work.active_batch.geometry_operations[i],create=leaf.tool.endsWith('__draw_polyline');return{operation_id:'preserve-ack-'+i,tool_call_id:'preserve-root:patch:'+i,tool:leaf.tool,outcome:'committed',request_arguments_sha256:f.work.active_batch.arguments_sha256[i],created_entity_ids:create?[8+i]:[],execution_receipt:{status:'succeeded',native_acknowledged:true,affected_entities:{complete:true,created:create?[String(8+i)]:[],deleted:create?[]:[String(leaf.arguments.object_id)],modified:[]}}};};
 f.current=()=>{const r=f.work.pending_source_geometry;return[...f.entities.filter((e:any)=>!r.deleted_entity_ids.includes(e.object_id)),...r.targets.filter((t:any)=>t.entity_id).map((t:any)=>f.native(t.item,t.state,t.entity_id))];};
 return f;
}
