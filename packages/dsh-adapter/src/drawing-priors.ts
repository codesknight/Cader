import type {PixelBox} from './reference-index.js';

const categories = ['ground','contact','indicator','transformer','current-transformer','diode',
    'coil','fuse','capacitor','meter','star','connector'] as const;
type Point = [number,number];

interface Prior {
    asset_sha256: string;
    not_source_approval: true;
}
interface Placement {
    similarity: number;
    bounds: PixelBox;
    shapes: ({kind:'line';start:Point;end:Point;width:number} |
        {kind:'circle';center:Point;radius:number;width:number})[];
}
export interface SymbolHypothesis extends Prior, Placement {
    category: typeof categories[number];
    basis?: 'registered'|'vector';
    copies?: Placement[];
    lead_shapes?: Placement['shapes'];
}
export interface SeparatedOCR extends Prior {
    removed_pixels: number;
    alternatives: {bounds:PixelBox;text_hypothesis:string;score_not_acceptance:number}[];
}

function fields(value:unknown, keys:string[]){
    return !!value && typeof value==='object' && !Array.isArray(value) &&
        Object.keys(value).length===keys.length && keys.every(k=>Object.hasOwn(value,k));
}
function prior(value:Prior){
    return value.not_source_approval===true && typeof value.asset_sha256==='string' &&
        /^[a-f0-9]{64}$/.test(value.asset_sha256);
}
function inside(box:PixelBox, outer:PixelBox){
    return Array.isArray(box) && box.length===4 && box.every(Number.isSafeInteger) &&
        box[0]>=outer[0] && box[1]>=outer[1] && box[2]<=outer[2] && box[3]<=outer[3] &&
        box[2]>box[0] && box[3]>box[1];
}

function placement(value:Placement, outer:PixelBox, threshold:number){
    const point=(p:Point)=>Array.isArray(p) && p.length===2 && p.every(Number.isFinite) &&
        p[0]>=value.bounds[0] && p[0]<value.bounds[2] && p[1]>=value.bounds[1] && p[1]<value.bounds[3];
    return Number.isFinite(value.similarity) &&
        value.similarity>=threshold && value.similarity<=1 && inside(value.bounds,outer) &&
        Array.isArray(value.shapes) && value.shapes.length<=16 &&
        value.shapes.every(s=>s && Number.isFinite(s.width) && s.width>=0.25 && s.width<=20 &&
            (s.kind==='circle' ? fields(s,['kind','center','radius','width']) &&
                point(s.center) && Number.isFinite(s.radius) && s.radius>=3 &&
                point([s.center[0]-s.radius,s.center[1]-s.radius]) &&
                point([s.center[0]+s.radius,s.center[1]+s.radius]) :
                fields(s,['kind','start','end','width']) && s.kind==='line' &&
                point(s.start) && point(s.end) && (s.start[0]!==s.end[0] || s.start[1]!==s.end[1])));
}

export function validSymbol(value:SymbolHypothesis, outer:PixelBox){
    const keys=['asset_sha256','not_source_approval','category','similarity','bounds','shapes'];
    const legacy=fields(value,keys);
    if(!legacy && (!fields(value,[...keys,'basis','copies','lead_shapes']) ||
        (value.basis!=='registered' && value.basis!=='vector')))return false;
    if(!prior(value) || !categories.includes(value.category) ||
        !placement(value,outer,value.basis==='vector' ? .97 : .91))return false;
    if(legacy)return true;
    const {copies,shapes,lead_shapes:leads,bounds:[x,y,r,b]}=value;
    if(!Array.isArray(copies)||copies.length>7||!Array.isArray(leads)||leads.length>8||
        (copies.length+1)*shapes.length+leads.length>16||((copies.length||leads.length) && !shapes.length)||
        !placement({shapes:leads,bounds:outer,similarity:1},outer,1))return false;
    const occupied=[value.bounds];
    for(const copy of copies){
        if(!fields(copy,['similarity','bounds','shapes']) || !placement(copy,outer,.96) ||
            copy.shapes.length!==shapes.length)return false;
        const [u,v,d,e]=copy.bounds;
        if(d-u!==r-x || e-v!==b-y || occupied.some(([l,t,a,h])=>u<a&&v<h&&d>l&&e>t))return false;
        occupied.push(copy.bounds);
        const moved=(p:Point,q:Point)=>Math.abs(q[0]-p[0]-u+x)<1e-6 && Math.abs(q[1]-p[1]-v+y)<1e-6;
        if(!shapes.every((s,i)=>{
            const other=copy.shapes[i]!;
            return s.kind==='line' ? other.kind==='line' && moved(s.start,other.start) && moved(s.end,other.end)
                : other.kind==='circle' && other.radius===s.radius && moved(s.center,other.center);
        }))return false;
    }
    return leads.every(s=>s.kind==='line' && [s.start,s.end].some(([px,py])=>
        occupied.some(([l,t,a,h])=>px>=l && px<a && py>=t && py<h)));
}

export function validSeparatedOCR(value:SeparatedOCR, crop:PixelBox){
    const [x,y,w,h]=crop;
    return fields(value,['asset_sha256','not_source_approval','removed_pixels','alternatives']) &&
        prior(value) && Number.isSafeInteger(value.removed_pixels) &&
        value.removed_pixels>=12 && value.removed_pixels<=w*h &&
        Array.isArray(value.alternatives) && value.alternatives.length>=1 &&
        value.alternatives.length<=4 && value.alternatives.every(a=>
            fields(a,['bounds','text_hypothesis','score_not_acceptance']) &&
            inside(a.bounds,[x,y,x+w,y+h]) && typeof a.text_hypothesis==='string' &&
            !!a.text_hypothesis.trim() && Array.from(a.text_hypothesis).length<=128 &&
            !/[\p{C}\p{Zl}\p{Zp}]/u.test(a.text_hypothesis) &&
            Number.isFinite(a.score_not_acceptance) && a.score_not_acceptance>=0.85 &&
            a.score_not_acceptance<=1);
}
