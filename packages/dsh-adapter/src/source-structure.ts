import type {SourceGeometryPrimitive, SourceGeometrySupportInput} from './source-geometry-support.js';

type Point = [number, number];
type Shape = Exclude<SourceGeometryPrimitive, {kind:'rectangle'}> & {width:number};
export interface StructureObservation {
    key: string;
    offset: Point;
    reused: boolean;
    shapes: Shape[];
    not_source_approval: true;
}

function fields(value:object, names:string[]) {
    return Object.keys(value).length===names.length && names.every(k=>Object.hasOwn(value,k));
}

/** Local pixels only. A cache hit carries no geometry from the worker. */
export function validStructure(v:StructureObservation,input:SourceGeometrySupportInput) {
    const [x,y,r,b]=input.bounds;
    const inside=(p:Point)=>Array.isArray(p) && p.length===2 && p.every(Number.isFinite) &&
        p[0]>=0 && p[0]<r-x && p[1]>=0 && p[1]<b-y;
    if(!v || typeof v!=='object' || !fields(v,['key','offset','reused','shapes','not_source_approval']) ||
        typeof v.key!=='string' || !/^[a-f0-9]{64}$/.test(v.key) || v.not_source_approval!==true ||
        !inside(v.offset) || !v.offset.every(Number.isSafeInteger) ||
        !Array.isArray(v.shapes) || v.shapes.length>16) return false;
    if(v.reused===true) return v.shapes.length===0 && input.known_structure_keys?.includes(v.key)===true;
    if(v.reused!==false || v.shapes.length<2)return false;
    let vertices=0;
    for(const s of v.shapes){
        if(!s || typeof s!=='object' || !Number.isFinite(s.width) || s.width<.25 || s.width>20)return false;
        if(s.kind==='line'){
            if(!fields(s,['kind','start','end','width']) || !inside(s.start) || !inside(s.end) ||
                (s.start[0]===s.end[0] && s.start[1]===s.end[1]))return false;
            vertices+=2;
        }else if(s.kind==='polyline'){
            if(!fields(s,['kind','points','closed','width']) || typeof s.closed!=='boolean' ||
                !Array.isArray(s.points) || s.points.length<3 || s.points.length>128 ||
                !s.points.every(inside))return false;
            vertices+=s.points.length;
        }else if(s.kind==='circle'||s.kind==='arc'){
            const arc=s.kind==='arc';
            if(!fields(s,['kind','center','radius','width',...arc?['start_degrees','sweep_degrees']:[]]) ||
                !Array.isArray(s.center) || s.center.length!==2 || !s.center.every(Number.isFinite) ||
                !Number.isFinite(s.radius) || s.radius<4 || s.radius>256)return false;
            if(arc && (!Number.isFinite(s.start_degrees)||Math.abs(s.start_degrees)>180 ||
                !Number.isFinite(s.sweep_degrees)||Math.abs(s.sweep_degrees)<35||Math.abs(s.sweep_degrees)>=360))return false;
            // Use the same chord rule as sourcePrimitivePath, including partial arcs.
            const sweep=arc?s.sweep_degrees:360;
            const full=Math.max(24,Math.ceil(Math.PI/Math.acos(1-.15/s.radius)));
            const steps=Math.max(2,Math.ceil(full*Math.abs(sweep)/360));
            for(let i=0;i<steps+Number(arc);i++){
                const angle=((arc?s.start_degrees:0)+sweep*i/steps)*Math.PI/180;
                if(!inside([s.center[0]+s.radius*Math.cos(angle),s.center[1]+s.radius*Math.sin(angle)]))return false;
            }
        }else return false;
    }
    return vertices<=176;
}
