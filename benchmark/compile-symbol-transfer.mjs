// Offline bridge for the holdout replay only. No Native or model access.
import {readFileSync} from 'node:fs';
import {validSymbol} from '../packages/dsh-adapter/dist/drawing-priors.js';
import {sourceGeometryTargets} from '../packages/profile/dist/source-geometry-primitives.js';

const jobs = JSON.parse(readFileSync(0, 'utf8'));
const paths = jobs.map(({source,bounds,hint}) => {
    if (!validSymbol(hint,bounds)) throw Error('Invalid local hypothesis');
    const shapes = [hint,...hint.copies].flatMap(placement=>placement.shapes);
    const compile = items => sourceGeometryTargets(source,bounds,items);
    return {body:compile(shapes), combined:compile([...shapes,...hint.lead_shapes])};
});
process.stdout.write(JSON.stringify(paths));
