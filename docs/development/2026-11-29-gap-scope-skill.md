# Gap construction review scope and live recovery

Work item: #20, Milestone 3. Source: approved continuation of the original large-sheet task and the requirement to keep Skill knowledge distinct from Harness enforcement.

## Confirmed observations

attempt29 successfully restored the saved 3641-entity checkpoint with a new acknowledged mapping, preserved all usage and the original start, and used the approved 28M token/21:00:48 task limits. The first model request failed with TRANSPORT after bounded retries, with no Native dispatch and zero reported new usage. The task saved a pending draft and retained its backend. A later unpaid authenticated models-endpoint check returned200; the same task and connection were resumed, without another fork.

The real MainAgent then selected source IDs and added23 entities. The first two batches (4 items total) passed Native and actual local visual checks. The following19-item batch remained pending because the visual model said it could not individually locate tiny targets and incorrectly described a local plot as whole-drawing extents. The retained actual image and capture receipt show a local380×327 source-pixel window plotted at2560×1440; restoration/cleanup were verified. This observation refutes the full-extents claim, but does not itself establish visual acceptance.

## Skill correction, with no gate change

The generic indexed-primitive instruction to identify every entity was insufficiently distinguished from the existing `source-gap-batch` contract, which checks the visible local pattern while independent program checks bind every admitted stroke to actual source support and exact Native geometry. The verification resource now states this distinction first. It also explains that image dimensions/aspect and fit margins do not identify the plotted extent. Real visible defects must still fail and genuinely insufficient evidence must remain uncertain; full-window/global/file gates remain mandatory.

The main Skill now states the existing one-gap-group-per-batch admission rule explicitly. Combining nearby groups is still rejected by code before dispatch. Recommended IDs propose a legal group but do not replace Agent choice. Both resources are read through the existing registered Skill Loader on each model invocation. No runtime code injection, historical verdict edit, grant reuse, or unknown replay is involved.

This is a knowledge correction to an already implemented execution contract, not implementation of progressive capability through Prompt alone. Whether it resolves this observed case requires a new real review with the preserved failure, current actual Native evidence, and independently recorded verdict. At this entry,3664 entities exist,0unknown,423 items remain unexecuted, and the whole task has NOT passed.

Private raw evidence remains under `attempt-29/`: original events, quality manifests, source/Native batches, actual captures, save receipts, and operator pause/resume records. Test results are recorded in testing.md; final real-task outcome must be recorded separately, without overwriting this failure.
