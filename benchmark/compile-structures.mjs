// Offline reconstruction replay. Only compile verified read-only observations.
import {readFileSync} from 'node:fs';
import {parseSourceGeometrySupport} from '../packages/dsh-adapter/dist/source-geometry-support.js';
import {SourceStructureCatalog} from '../packages/profile/dist/source-structure.js';
import {sourceGeometryTargets} from '../packages/profile/dist/source-geometry-primitives.js';

const jobs=JSON.parse(readFileSync(0,'utf8'));
let catalog, source;
const results=jobs.map(({request,report})=>{
    if(source!==request.source.sha256){
        source=request.source.sha256;
        catalog=new SourceStructureCatalog(source);
    }
    const input={...request,...catalog.known()};
    const hint=catalog.resolve(parseSourceGeometrySupport(report,input));
    if(!hint)return null;
    return {...hint,items:sourceGeometryTargets(input.source,input.bounds,hint.shapes)};
});
process.stdout.write(JSON.stringify(results));
