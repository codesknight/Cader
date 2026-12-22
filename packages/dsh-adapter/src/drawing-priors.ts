import type {PixelBox} from './reference-index.js';

const categories = ['ground','contact','indicator','transformer','current-transformer','diode',
    'coil','fuse','capacitor','meter','star','connector'] as const;
type Point = [number,number];

interface Prior {
    asset_sha256: string;
    not_source_approval: true;
}
export interface SymbolHypothesis extends Prior {
    category: typeof categories[number];
    similarity: number;
    bounds: PixelBox;
    shapes: ({kind:'line';start:Point;end:Point;width:number} |
        {kind:'circle';center:Point;radius:number;width:number})[];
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

export function validSymbol(value:SymbolHypothesis, outer:PixelBox){
    const point=(p:Point)=>Array.isArray(p) && p.length===2 && p.every(Number.isFinite) &&
        p[0]>=value.bounds[0] && p[0]<value.bounds[2] && p[1]>=value.bounds[1] && p[1]<value.bounds[3];
    return fields(value,['asset_sha256','not_source_approval','category','similarity','bounds','shapes']) &&
        prior(value) && categories.includes(value.category) && Number.isFinite(value.similarity) &&
        value.similarity>=0.91 && value.similarity<=1 && inside(value.bounds,outer) &&
        Array.isArray(value.shapes) && value.shapes.length<=16 &&
        value.shapes.every(s=>s && Number.isFinite(s.width) && s.width>=0.25 && s.width<=20 &&
            (s.kind==='circle' ? fields(s,['kind','center','radius','width']) &&
                point(s.center) && Number.isFinite(s.radius) && s.radius>=3 &&
                point([s.center[0]-s.radius,s.center[1]-s.radius]) &&
                point([s.center[0]+s.radius,s.center[1]+s.radius]) :
                fields(s,['kind','start','end','width']) && s.kind==='line' &&
                point(s.start) && point(s.end) && (s.start[0]!==s.end[0] || s.start[1]!==s.end[1])));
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
