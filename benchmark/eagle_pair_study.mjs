import { runPairStudy } from '@cader/profile';
import { pairStudyArgs, localReview } from './eagle_review_runtime.mjs';

const args=process.argv.slice(2);
const usage='Usage: node benchmark/eagle_pair_study.mjs p3119-20261230 <first-sha256> <second-sha256>';
if (args.length===1 && args[0]==='--help') {
  console.log(usage);
  console.log('Two ordered digests bind one schematic, one board and two separate recorded trials. Read-only after reveal.');
  console.log('One deterministic tool call and three snapshots. No CAD, provider, repair or sign-off.');
  process.exit(0);
}
if (!pairStudyArgs(args)) {
  console.error(usage);
  process.exit(2);
}
const [,first_sha256,second_sha256]=args;
const {offline,read,stats}=localReview('pair',args);
const result=await runPairStudy(process.cwd(),{
  currentStudy:{first_sha256,second_sha256},authorized:()=>true,
  snapshot:signal=>read('snapshot',signal),inspect:signal=>read('inspect',signal),
},offline);
const metrics=stats();
if (result.status==='needs_evidence' && (metrics.streams!==1 || metrics.dispatches!==1)) {
  console.error('Paired review unverified.');
  process.exitCode=1;
} else {
  console.log(JSON.stringify({...metrics,...result}));
  if (result.status!=='needs_evidence') process.exitCode=1;
}
