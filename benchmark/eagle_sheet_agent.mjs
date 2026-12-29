import { runGroundReview, runSheetReview } from '@cader/profile';
import { localReview, sheetReviewArgs } from './eagle_review_runtime.mjs';

const args=process.argv.slice(2);
const usage='Usage: node benchmark/eagle_sheet_agent.mjs p3109-20261230 <index-sha256> <fixed-dwg-sha256> [--ground]';
if (args.length===1 && args[0]==='--help') {
  console.log(usage);
  console.log('Supply two distinct lowercase SHA-256 digests from outside the evidence set.');
  console.log('Read-only local review of the six-terminal drawing, rollback and four print proofs.');
  console.log('--ground also checks two post-reveal schematic trials and the board. Only trial 3 has native edits.');
  console.log('One deterministic tool call. No CAD, provider calls, editing or electrical sign-off.');
  console.log('The final receipt requires three matching snapshots, including one after cleanup.');
  process.exit(0);
}
const ground=args.at(-1)==='--ground';
if (ground) args.pop();
if (!sheetReviewArgs(args)) {
  console.error(usage);
  process.exit(2);
}

const [,index_sha256,fixed_dwg_sha256]=args;
const {offline,read,stats}=localReview(ground?'ground':'sheet',args);
const review=ground?runGroundReview:runSheetReview;
const result=await review(process.cwd(),{
  currentSheet:{index_sha256,fixed_dwg_sha256},authorized:()=>true,
  snapshot:signal=>read('snapshot',signal),inspect:signal=>read('inspect',signal),
},offline);
const metrics=stats();
if (result.status==='needs_evidence' && (metrics.streams!==1 || metrics.dispatches!==1)) {
  // Never publish a review plan from an extra turn.
  console.error('Sheet review unverified.');
  process.exitCode=1;
} else {
  console.log(JSON.stringify({...metrics,...result}));
  if (result.status!=='needs_evidence') process.exitCode=1;
}
