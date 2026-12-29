import assert from 'node:assert/strict';
import { lstatSync, mkdirSync, mkdtempDisposableSync, readFileSync, realpathSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { after, beforeEach } from 'node:test';
import { loadConfig } from '@cader/config';
import type { createLiveRuntime } from '@cader/dsh-adapter';

// Only the repair suite runs a deterministic DSH turn. It loads the main
// prompt and validates every registered Skill, including its named resources.
const repairAssets = [
  'prompts/static/MainAgent.md',
  'skills/catalog.yaml',
  'skills/cad-fonts/SKILL.md',
  'skills/text-recovery/SKILL.md',
  'skills/progressive-drawing/SKILL.md',
  'skills/progressive-drawing/references/task-decomposition.md',
  'skills/progressive-drawing/references/source-observation.md',
  'skills/progressive-drawing/references/verification-and-repair.md',
  'skills/progressive-drawing/references/checkpoint-and-recovery.md',
  'skills/cad-execution/SKILL.md',
  'skills/electrical-quality/SKILL.md',
  'skills/cad-inspection/SKILL.md',
  'skills/cad-redraw-review/SKILL.md',
  'skills/cad-redraw-review/references/assessment-format.md',
];

/** Each suite owns one temporary workspace. The real review still allocates
 * and retains its per-dispatch audit directories until the suite finishes. */
export function useReviewFixture(kind: 'power' | 'repair', ready: (root: string) => void) {
  let dispose: (() => void) | undefined;
  let setup: Promise<void> | undefined;
  after(() => dispose?.());
  // Node can run a file's before hook but skip after when every test is
  // filtered out. Allocate once when the first selected test starts.
  beforeEach(() => setup ??= prepare());
  async function prepare() {
    const repo = realpathSync(process.cwd());
    const temp = mkdtempDisposableSync(join(realpathSync(tmpdir()), 'cader-' + kind + '-review-'));
    const root = temp.path;
    const owner = lstatSync(root, { bigint: true });
    dispose = () => {
      const current = lstatSync(root, { bigint: true });
      assert.ok(current.isDirectory() && current.dev === owner.dev && current.ino === owner.ino);
      assert.equal(realpathSync(root), root);
      temp.remove();
    };
    const write = (name: string, text: string) => {
      const file = join(root, 'configs', name);
      mkdirSync(dirname(file), { recursive: true });
      writeFileSync(file, text, { flag: 'wx', mode: 0o600 });
    };
    // Serialize only validated settings and environment variable names.
    const { runtime, profiles } = await loadConfig(repo);
    write('runtime.yaml', JSON.stringify(runtime));
    for (const profile of profiles) write('models/' + profile.id + '.yaml', JSON.stringify(profile));
    if (kind === 'repair') {
      for (const name of repairAssets) {
        const from = join(repo, 'configs', name);
        assert.equal(realpathSync(from), from);
        write(name, readFileSync(from, 'utf8'));
      }
    }
    ready(root);
  }
}

export function assertReviewWorkspace(root: string, config: Parameters<typeof createLiveRuntime>[0]) {
  assert.equal(config.root, root);
  assert.equal(config.workspaceRoot, config.runDirectory);
  assert.equal(dirname(realpathSync.native(config.runDirectory)), join(realpathSync.native(root), '.cader', 'runs'));
}
