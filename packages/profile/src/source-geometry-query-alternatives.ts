import type {PixelBox,ReferenceIndex,SourceGeometrySupportReport} from '@cader/dsh-adapter';
import type {SourceWorklist} from './source-worklist.js';
import {sourceGeometryGroup} from './source-geometry-group.js';
import type {SourceGeometryGroup,SourceGeometryRepairScope} from './source-geometry-group.js';

export const SOURCE_GEOMETRY_WIDTH_CAPABILITY={shape_width_supported:true,width_field:'geometry.shapes[].width',width_unit:'original source pixels',minimum:.25,maximum:20,requires:'A complete freshly queried text-free group and all unchanged source-role, ink/gray coverage, topology, Native and visual checks',not_write_approval:true} as const;
const overlaps=(a:PixelBox,b:PixelBox)=>a[0]<b[2]&&a[2]>b[0]&&a[1]<b[3]&&a[3]>b[1];
const area=(b:PixelBox)=>(b[2]-b[0])*(b[3]-b[1]);
export interface SourceGeometryBoundaryContext {
    contract:'source-geometry-boundary-context/1';
    source_sha256:string;
    original_bounds:PixelBox;
    source_topology:SourceGeometrySupportReport['source_topology'];
    raster_edges:{left:{x:number};right:{x:number};top:{y:number};bottom:{y:number}};
    raster_coordinate_system:'original-source-integer-pixel-indices; bounds right/bottom exclusive';
    suggestions:{padding:number;bounds:PixelBox;path_count:number;next_readonly_action:{tool:'cader_source_geometry_group';arguments:{bounds:PixelBox;coordinate_space:'source-pixels'}}}[];
    rejected_queries:{padding:number;bounds:PixelBox;reason:string}[];
    read_only:true;
    native_writes_dispatched:0;
    quality_accepted:false;
    meaning:string;
}

/** Border ink is a raster observation, not proof of a real external wire.
 * Offer a finite set of fresh queries, never change the original group or
 * choose a proposal. Each larger box still passes complete membership gates. */
export function sourceGeometryBoundaryContext(index:ReferenceIndex,work:SourceWorklist,group:SourceGeometryGroup,scope:SourceGeometryRepairScope,report:Pick<SourceGeometrySupportReport,'source_sha256'|'bounds'|'source_topology'>):SourceGeometryBoundaryContext{
    const current=sourceGeometryGroup(index,work,group.bounds,scope);
    if(current.group_ref!==group.group_ref||report.source_sha256!==index.source.sha256||JSON.stringify(report.bounds)!==JSON.stringify(group.bounds))throw Error('SOURCE_GEOMETRY_BOUNDARY_EVIDENCE_MISMATCH');
    const suggestions:{padding:number;bounds:PixelBox;path_count:number;next_readonly_action:{tool:'cader_source_geometry_group';arguments:{bounds:PixelBox;coordinate_space:'source-pixels'}}}[]=[];
    const rejected_queries:SourceGeometryBoundaryContext['rejected_queries']=[];
    if(report.source_topology.ports.length)for(const padding of [1,2,4,8]){
        const bounds:PixelBox=[group.bounds[0]-padding,group.bounds[1]-padding,group.bounds[2]+padding,group.bounds[3]+padding];
        try{
            const candidate=sourceGeometryGroup(index,work,bounds,scope);
            suggestions.push({padding,bounds,path_count:candidate.prior.length,next_readonly_action:{tool:'cader_source_geometry_group',arguments:{bounds,coordinate_space:'source-pixels'}}});
        }catch(error){
            // A rejected optional expansion cannot invalidate the already
            // certified primary group. Keep the exterior refusal as evidence;
            // never offer that box or relax its certificate.
            if(!/^SOURCE_GEOMETRY_(GROUP_SCOPE|OUTSIDE_PERCEPTION|LITERAL_TEXT_PROTECTED|GROUP_CAPACITY_OR_UNRELATED|EXTERIOR_CAPACITY|EXTERIOR_CHANGED|PORT_CAPACITY|OWNED_NATIVE_REQUIRED)$/.test((error as Error).message))throw error;
            rejected_queries.push({padding,bounds,reason:(error as Error).message});
        }
    }
    return {contract:'source-geometry-boundary-context/1' as const,source_sha256:index.source.sha256,original_bounds:[...group.bounds],source_topology:structuredClone(report.source_topology),raster_edges:{left:{x:group.bounds[0]},right:{x:group.bounds[2]-1},top:{y:group.bounds[1]},bottom:{y:group.bounds[3]-1}},raster_coordinate_system:'original-source-integer-pixel-indices; bounds right/bottom exclusive',suggestions,rejected_queries,read_only:true,native_writes_dispatched:0,quality_accepted:false,
        meaning:'Source edge pixels may be cropped closed shapes or genuine crossing strokes. Rejected optional expansions do not invalidate this certified primary group and never authorize those rejected bounds. They are not physical connection approval. Optional bounded queries may include NEW ink or literal text: Main must inspect and freshly query one complete relevant box, then submit its exact returned group_ref/bounds. No automatic expansion, old proposal reuse, topology relaxation, text masking or write. All original perception/480px/14px halo/source-role/coverage/ports/Native/visual gates remain.'};
}

/** A refused mixed ROI stays refused. These are bounded readonly queries only;
 * every offered subbox has passed the ORIGINAL complete membership gate. */
export function sourceGeometryQueryAlternatives(index:ReferenceIndex,work:SourceWorklist,bounds:PixelBox,scope:SourceGeometryRepairScope){
    try{sourceGeometryGroup(index,work,bounds,scope);throw Error('SOURCE_GEOMETRY_TEXT_REFUSAL_REQUIRED');}
    catch(error){if((error as Error).message!=='SOURCE_GEOMETRY_LITERAL_TEXT_PROTECTED')throw error;}
    const texts=index.items.filter(i=>i.kind==='text'&&overlaps(i.bounds,bounds));
    let cells:PixelBox[]=[[...bounds]],partitionLimited=false;
    for(const text of texts){
        const box:PixelBox=[Math.floor(text.bounds[0]),Math.floor(text.bounds[1]),Math.ceil(text.bounds[2]),Math.ceil(text.bounds[3])];
        const next:PixelBox[]=[];
        for(const cell of cells){
            if(!overlaps(cell,box)){next.push(cell);continue;}
            const x0=Math.max(cell[0],box[0]),y0=Math.max(cell[1],box[1]),x1=Math.min(cell[2],box[2]),y1=Math.min(cell[3],box[3]);
            const parts:PixelBox[]=[[cell[0],cell[1],x0,cell[3]],[x1,cell[1],cell[2],cell[3]],[x0,cell[1],x1,y0],[x0,y1,x1,cell[3]]];
            next.push(...parts.filter(p=>area(p)>0));
        }
        if(next.length>512){partitionLimited=true;cells=[];break;}
        cells=next;
    }
    cells.sort((a,b)=>area(b)-area(a)||a[0]-b[0]||a[1]-b[1]||a[2]-b[2]||a[3]-b[3]);
    const suggestions:{bounds:PixelBox;group_ref:string;path_count:number;next_readonly_action:{tool:'cader_source_geometry_group';arguments:{bounds:PixelBox;coordinate_space:'source-pixels'}}}[]=[];
    let examined=0;
    for(const cell of cells){
        if(examined>=12||suggestions.length>=4)break;
        examined++;
        try{
            const group=sourceGeometryGroup(index,work,cell,scope);
            suggestions.push({bounds:[...cell],group_ref:group.group_ref,path_count:group.prior.length,next_readonly_action:{tool:'cader_source_geometry_group',arguments:{bounds:[...cell],coordinate_space:'source-pixels'}}});
        }catch(error){
            if(!/^SOURCE_GEOMETRY_(GROUP_SCOPE|OUTSIDE_PERCEPTION|LITERAL_TEXT_PROTECTED|GROUP_CAPACITY_OR_UNRELATED|EXTERIOR_CAPACITY|EXTERIOR_CHANGED|PORT_CAPACITY|OWNED_NATIVE_REQUIRED)$/.test((error as Error).message))throw error;
        }
    }
    return {contract:'source-geometry-query-alternatives/1' as const,source_sha256:index.source.sha256,index_sha256:work.index_sha256,requested_bounds:[...bounds],original_query_still_refused:true,
        protected_source_text:texts.slice(0,32).map(i=>({id:i.id,bounds:[...i.bounds],editable:false})),protected_source_text_count:texts.length,protected_source_text_truncated:texts.length>32,
        suggestions,examined_candidates:examined,omitted_candidates:cells.length-examined,partition_limit_reached:partitionLimited,
        source_geometry_capabilities:SOURCE_GEOMETRY_WIDTH_CAPABILITY,read_only:true,native_writes_dispatched:0,quality_accepted:false,
        meaning:'Optional text-free subqueries inside the refused box only, not a complete defect inventory, geometry proposal or source approval. Main must inspect the source and freshly query a relevant offered box; unchanged 480px/14px halo/perception/complete membership/exterior gates still apply. No text mask, excluded acceptance condition, widened scope, or fallback write.'};
}
