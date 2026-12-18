import type {SourceGeometryInputPrimitive,SourceGeometrySupportReport} from '@cader/dsh-adapter';
import type {SourceGeometryGroup} from './source-geometry-group.js';
import {MAX_SOURCE_GEOMETRY_SHAPES} from './source-geometry-primitives.js';

type Point=[number,number];
type Line=Extract<SourceGeometryInputPrimitive,{kind:'line'}>;

/** Readonly presentation of existing measurements, never a selected plan.
 * Literal coordinates are unchanged. Explicit port variants remain optional
 * hypotheses and still pass the existing port/coverage/role/Native gates. */
export function sourceGeometryLineHypotheses(group:Pick<SourceGeometryGroup,'group_ref'|'source_sha256'|'bounds'|'protected_ports'>,observations:SourceGeometrySupportReport['source_observations']){
 const bounds=group.bounds,runs=observations?.runs??[];
 const hypotheses:{run_index:number;shape:Line;port_bound_shape?:Line;port_bindings?:{endpoint:'start'|'end';protected_port:number}[];port_binding_ambiguous?:true}[]=[];
 const omitted:{run_index:number;reason:string}[]=[];
 const point=(p:Point)=>Array.isArray(p)&&p.length===2&&p.every(Number.isFinite)&&p[0]>=bounds[0]&&p[0]<bounds[2]&&p[1]>=bounds[1]&&p[1]<bounds[3];
 for(const [i,run]of runs.entries()){
  if(hypotheses.length>=MAX_SOURCE_GEOMETRY_SHAPES)break;
  const horizontal=run.axis==='horizontal',along=horizontal?0:1,cross=horizontal?1:0,w=run.effective_ink_width;
  const reason=!['horizontal','vertical'].includes(run.axis)||!point(run.start)||!point(run.end)||run.start[cross]!==run.end[cross]||run.start[along]>=run.end[along]?'INVALID_AXIS_RUN':typeof w!=='number'||!Number.isFinite(w)||w<.25||w>20?'EFFECTIVE_WIDTH_UNAVAILABLE_OR_OUTSIDE_LIMIT':undefined;
  if(reason){if(omitted.length<8)omitted.push({run_index:i,reason});continue;}
  const shape:Line={kind:'line',start:[...run.start],end:[...run.end],width:w};
  const matches=(endpoint:'start'|'end')=>{
   const p=run[endpoint],side=horizontal?(endpoint==='start'?'left':'right'):(endpoint==='start'?'top':'bottom');
   const rasterEdge=horizontal?(endpoint==='start'?bounds[0]:bounds[2]-1):(endpoint==='start'?bounds[1]:bounds[3]-1);
   if(Math.abs(p[along]-rasterEdge)>1e-6)return [];
   return group.protected_ports.flatMap((port,index)=>port.side===side&&Math.abs(port.coordinate-p[cross])<=.5?[index]:[]);
  };
  const start=matches('start'),end=matches('end'),ambiguous=start.length>1||end.length>1;
  const bindings:{endpoint:'start'|'end';protected_port:number}[]=[];
  if(!ambiguous){if(start.length===1)bindings.push({endpoint:'start',protected_port:start[0]!});if(end.length===1)bindings.push({endpoint:'end',protected_port:end[0]!});}
  hypotheses.push({run_index:i,shape,...ambiguous?{port_binding_ambiguous:true as const}:{},...bindings.length?{
   port_bound_shape:{...shape,start:start.length===1?{protected_port:start[0]!}:[...run.start],end:end.length===1?{protected_port:end[0]!}:[...run.end]},port_bindings:bindings,
  }:{}});
 }
 return {contract:'source-measured-line-hypotheses/1' as const,source_sha256:group.source_sha256,group_ref:group.group_ref,bounds:[...bounds],coordinate_space:'source-pixels' as const,hypotheses,
  observed_run_count:runs.length,offered_count:hypotheses.length,not_offered_count:runs.length-hypotheses.length,omitted_preview:omitted,source_observations_truncated:observations?.truncated??false,
  complete_drawing_plan:false,read_only:true,native_writes_dispatched:0,quality_accepted:false,
  meaning:'Optional unclassified measured line shapes, NOT a complete group, semantic interpretation or approval. Main selects relevant shapes with coordinate_space=source-pixels and the exact queried group_ref/complete IDs. Curves, short strokes and other content may be absent. Literal coordinates/widths are not shifted or clamped. A port_bound_shape is a separate optional hypothesis using explicit references in THIS group, not an automatic snap. All existing complete membership, source coverage/grayscale/topology/roles, Native, budget, permissions and visual gates remain.'};
}
