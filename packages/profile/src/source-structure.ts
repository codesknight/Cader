import type {SourceGeometrySupportReport} from '@cader/dsh-adapter';
import {sourcePrimitivePath} from './source-geometry-primitives.js';

type Point = [number,number];
type Observation = NonNullable<SourceGeometrySupportReport['structure_hypothesis']>;
type Entry = {item:Observation; topology:string};

/** Only live inside a single indexed redraw invocation. No global or disk cache. */
export class SourceStructureCatalog {
    private entries = new Map<string,Entry>();
    constructor(private readonly source:string){}

    known(){
        return this.entries.size ? {known_structure_keys:[...this.entries.keys()]} : {};
    }

    resolve(report:SourceGeometrySupportReport):{
        shapes:Observation['shapes'];
        source_topology:SourceGeometrySupportReport['source_topology'];
        reused:boolean;
        coordinate_space:'source-pixels';
        semantics:'not_verified';
        not_source_approval:true;
    } | undefined {
        const item=report.structure_hypothesis;
        if(!item)return;
        if(report.source_sha256!==this.source || report.geometry_supported ||
            report.proposed_item_ids.length)throw Error('SOURCE_STRUCTURE_CONTEXT_INVALID');
        const [x,y,right,bottom]=report.bounds;
        const t=report.source_topology;
        const topology=JSON.stringify([t.components,t.holes,t.port_groups,t.ports.map(p=>[
            p.side,p.coordinate-(['top','bottom'].includes(p.side)?x+item.offset[0]:y+item.offset[1])
        ])]);
        const entry=item.reused ? this.entries.get(item.key) : {item,topology};
        if(!entry || entry.topology!==topology)throw Error('SOURCE_STRUCTURE_REUSE_INVALID');
        const prior=entry.item;
        const shift=([u,v]:Point):Point=>[u+x+item.offset[0]-prior.offset[0],v+y+item.offset[1]-prior.offset[1]];
        const shapes=prior.shapes.map(shape=>{
            switch(shape.kind){
                case 'line': return {...shape,start:shift(shape.start),end:shift(shape.end)};
                case 'polyline': return {...shape,points:shape.points.map(shift)};
                default: return {...shape,center:shift(shape.center)};
            }
        });
        // A smaller blank margin must never clip an old path. Invalid fits abstain.
        try {
            for(const shape of shapes){
                const path=sourcePrimitivePath(shape);
                if(path.points.some(([u,v])=>u<x || u>=right || v<y || v>=bottom))return;
            }
        }catch(error){
            if(!(error instanceof Error) || !error.message.startsWith('SOURCE_GEOMETRY_'))throw error;
            return;
        }
        if(!item.reused && this.entries.size<64)this.entries.set(item.key,structuredClone(entry));
        return {shapes,source_topology:t,reused:item.reused,coordinate_space:'source-pixels',
            semantics:'not_verified',not_source_approval:true};
    }
}
