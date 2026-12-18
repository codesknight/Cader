import {createHash} from 'node:crypto';
import type {SourceState} from './source-worklist.js';
import type {SourcePathRevision} from './source-path-refinement.js';

/** Copies of one ancestor are storage duplication, not new CAD operations.
 * Retain every distinct revision and the old conservative quota count. The
 * original complete group states remain in the geometry transaction audit. */
export function sourcePathRevisionCount(state:SourceState){
 const omitted=state.path_revision_history_duplicate_count??0;
 if(!Number.isSafeInteger(omitted)||omitted<0)throw Error('SOURCE_PATH_HISTORY_COUNT_INVALID');
 const count=omitted+(state.path_revision_history?.length??0)+(state.path_revision?1:0);
 if(!Number.isSafeInteger(count))throw Error('SOURCE_PATH_HISTORY_COUNT_INVALID');
 return count;
}
export function uniqueSourcePathRevisions(revisions:SourcePathRevision[]){
 const seen=new Set<string>();
 return revisions.filter(r=>{const sha=createHash('sha256').update(JSON.stringify(r)).digest('hex');if(seen.has(sha))return false;seen.add(sha);return true;});
}
export function sourceGeometryPathHistory(states:SourceState[]){
 const count=states.reduce((n,s)=>n+sourcePathRevisionCount(s),0);
 if(!Number.isSafeInteger(count))throw Error('SOURCE_PATH_HISTORY_COUNT_INVALID');
 const history=uniqueSourcePathRevisions(states.flatMap(s=>[...s.path_revision_history??[],...s.path_revision?[s.path_revision]:[]]));
 return {history,duplicate_count:count-history.length};
}
