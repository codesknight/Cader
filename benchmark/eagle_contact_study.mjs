import { runContactStudy } from '@cader/profile';
import { contactStudyArgs, localReview } from './eagle_review_runtime.mjs';

const args=process.argv.slice(2);
const usage='Usage: node benchmark/eagle_contact_study.mjs p3113-20261230 <multi-sha256> <remote-sha256>';
if (args.length===1 && args[0]==='--help') {
  console.log(usage);
  console.log('Two external role digests bind six XML files. Read-only post-reveal contact studies.');
  console.log('One deterministic tool call and three snapshots. No CAD, provider, repair or sign-off.');
  process.exit(0);
}
if (!contactStudyArgs(args)) {
  console.error(usage);
  process.exit(2);
}
const [,multi_sha256,remote_sha256]=args;
const {offline,read,stats}=localReview('contacts',args);
const result=await runContactStudy(process.cwd(),{
  currentStudy:{multi_sha256,remote_sha256},authorized:()=>true,
  snapshot:signal=>read('snapshot',signal),inspect:signal=>read('inspect',signal),
},offline);
const metrics=stats();
if (result.status==='needs_evidence' && (metrics.streams!==1 || metrics.dispatches!==1)) {
  console.error('Contact study unverified.');
  process.exitCode=1;
} else {
  console.log(JSON.stringify({...metrics,...result}));
  if (result.status!=='needs_evidence') process.exitCode=1;
}
