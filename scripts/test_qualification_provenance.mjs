import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readFileSync, mkdtempSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { spawnSync } from 'node:child_process';
import {
  qualificationProvenance,
  requireLegacyQualification,
} from './qualification_provenance.mjs';
import { COMPONENTS, expectedCommand, validateQualification } from './verify_qualification.mjs';
import { QUALIFICATION_JOBS } from './verify_ci.mjs';

const repository = 'WeningerII/CodexMusica',
  runId = 44462290084;
const sha = '4ce5735855f478e976b0d227da6df88a1c1fabeb';
function fixture() {
  const read = (name) =>
    JSON.parse(
      readFileSync(
        new URL(`./fixtures/qualification_rerun_44462290084/${name}.json`, import.meta.url)
      )
    );
  return {
    metas: [read('attempt-1'), read('attempt-2')],
    jobs: [read('jobs-1'), read('jobs-2')],
    artifacts: read('artifacts'),
  };
}
function resolve(f = fixture(), attempt = 2, branch) {
  const get = async (path) => {
    const m = path.match(/attempts\/(\d+)(\/jobs)?/);
    return m ? (m[2] ? f.jobs : f.metas)[Number(m[1]) - 1] : f.artifacts;
  };
  return qualificationProvenance({ get, repository, runId, attempt, sha, branch });
}
function rerun(f, component) {
  const j = f.jobs[1].jobs.find((j) => j.name === `qualification-${component}`);
  j.started_at = '2026-11-19T05:35:00Z';
  j.completed_at = '2026-11-19T05:45:00Z';
  const old = f.artifacts.artifacts.find((a) => a.name === `qualification-${component}-1`);
  f.artifacts.artifacts.push({
    ...old,
    id: old.id + 1000000,
    name: `qualification-${component}-2`,
    created_at: '2026-11-19T05:44:00Z',
  });
  f.artifacts.total_count++;
}

// REPINNED 2026-11-29: ~~nineteen~~ sixteen components. The three calibration
// comparisons (song, short, curves) were deleted with the scripts they ran, by
// the owner's ruling of 2026-11-22. The recorded run below still lists their
// jobs; the reader looks jobs up by component name, so it does not read them.
test('#883 recorded partial retry selects every original execution, not relisted ids', async () => {
  const p = await resolve();
  assert.deepEqual(
    p.map((x) => x.component),
    COMPONENTS
  );
  assert(
    p.every(
      (x) =>
        x.executed_attempt === 1 && x.lookup_attempt === 2 && x.execution_job_id !== x.lookup_job_id
    )
  );
  assert.equal(p.find((x) => x.component === 'mutation-7').artifact_id, 14501419609);
});
test('branch validation binds both attempts and artifacts without widening deployment scope', async () => {
  const branch = 'codex/validation';
  const expected = await resolve();
  const f = fixture();
  for (const meta of f.metas) {
    meta.head_branch = branch;
    meta.event = 'workflow_dispatch';
  }
  for (const artifact of f.artifacts.artifacts) artifact.workflow_run.head_branch = branch;
  await assert.rejects(resolve(f), /foreign attempt 1/);
  assert.deepEqual(await resolve(f, 2, branch), expected);
  const artifact = f.artifacts.artifacts.find((a) => a.name === expected[0].artifact_name);
  artifact.workflow_run.head_branch = 'main';
  await assert.rejects(resolve(f, 2, branch), /foreign, expired or unbound artifact/);
  artifact.workflow_run.head_branch = branch;
  f.metas[0].event = 'schedule';
  await assert.rejects(resolve(f, 2, branch), /foreign attempt 1/);
});
test('a recorded run that still lists the deleted calibration jobs resolves without reading them', async () => {
  const f = fixture();
  const old = ['song', 'short', 'curves'];
  assert(old.every((c) => f.jobs[1].jobs.some((j) => j.name === `qualification-${c}`)));
  const p = await resolve(f);
  assert.deepEqual(
    p.map((x) => x.component),
    COMPONENTS
  );
  assert(!p.some((x) => old.includes(x.component)));
  // The same run with those jobs and artifacts gone resolves to the same answer.
  const g = fixture();
  for (const list of g.jobs) {
    list.jobs = list.jobs.filter((j) => !old.some((c) => j.name === `qualification-${c}`));
    list.total_count = list.jobs.length;
  }
  g.artifacts.artifacts = g.artifacts.artifacts.filter(
    (a) => !old.some((c) => a.name.startsWith(`qualification-${c}-`))
  );
  g.artifacts.total_count = g.artifacts.artifacts.length;
  assert.deepEqual(await resolve(g), p);
});
test('mixed and full retries select latest executions only', async () => {
  assert(
    (await resolve(fixture(), 1)).every((x) => x.executed_attempt === 1 && x.lookup_attempt === 1)
  );
  const f = fixture();
  rerun(f, 'mutation-7');
  assert.equal((await resolve(f)).filter((x) => x.executed_attempt === 2).length, 1);
  for (const c of COMPONENTS.filter((c) => c !== 'mutation-7')) rerun(f, c);
  assert((await resolve(f)).every((x) => x.executed_attempt === 2));
});

test('current job listing lag settles within a bound and still fails closed after it', async () => {
  for (const recovers of [true, false]) {
    const f = fixture();
    let reads = 0,
      pauses = 0;
    const get = async (path) => {
      const m = path.match(/attempts\/(\d+)(\/jobs)?/);
      if (!m) return f.artifacts;
      if (!m[2]) return f.metas[Number(m[1]) - 1];
      const list = structuredClone(f.jobs[Number(m[1]) - 1]);
      if (m[1] === '2' && (++reads === 1 || !recovers)) {
        list.jobs[0].status = 'in_progress';
        list.jobs[0].completed_at = null;
      }
      return list;
    };
    const pending = qualificationProvenance({
      get,
      repository,
      runId,
      attempt: 2,
      sha,
      settleReads: 1,
      pause: async () => {
        pauses++;
      },
    });
    // REPINNED 2026-11-29: ~~19~~ the components' count, 16 (see the first test).
    if (recovers) assert.equal((await pending).length, COMPONENTS.length);
    else await assert.rejects(pending);
    assert.equal(reads, 2);
    assert.equal(pauses, 1);
  }
});
test('a newer failed or artifact-less execution never falls back to an old success', async () => {
  for (const fault of ['failure', 'missing']) {
    const f = fixture();
    rerun(f, 'mutation-7');
    if (fault === 'failure')
      f.jobs[1].jobs.find((j) => j.name === 'qualification-mutation-7').conclusion = 'failure';
    else {
      f.artifacts.artifacts.pop();
      f.artifacts.total_count--;
    }
    await assert.rejects(resolve(f));
  }
});
test('contradictory jobs, missing coverage and foreign/expired/undigested artifacts refuse', async () => {
  const corruptions = [
    (f) => {
      f.jobs[0].jobs[0].conclusion = 'failure';
    },
    (f) => {
      f.jobs[0].jobs[0].completed_at = '2026-11-19T05:01:00Z';
    },
    (f) => {
      f.jobs[1].jobs.pop();
      f.jobs[1].total_count--;
    },
    (f) => {
      f.jobs[1].jobs.push(f.jobs[1].jobs[0]);
      f.jobs[1].total_count++;
    },
    (f) => {
      f.jobs[1].jobs[0].run_id++;
    },
    (f) => {
      f.metas[0].head_sha = 'a'.repeat(40);
    },
    (f) => {
      f.metas[1].run_started_at = f.metas[0].run_started_at;
    },
    (f) => {
      f.artifacts.artifacts[0].expired = true;
    },
    (f) => {
      f.artifacts.artifacts[0].digest = null;
    },
    (f) => {
      f.artifacts.artifacts[0].workflow_run.head_repository_id++;
    },
    (f) => {
      f.artifacts.artifacts[0].created_at = '2026-11-20T00:00:00Z';
    },
    (f) => {
      f.artifacts.artifacts.push(f.artifacts.artifacts[0]);
      f.artifacts.total_count++;
    },
    (f) => {
      f.artifacts.total_count++;
    },
  ];
  for (const corrupt of corruptions) {
    const f = fixture();
    corrupt(f);
    await assert.rejects(resolve(f));
  }
});
test('deployment requires independent provenance and keeps exact source, completeness and legacy gates', async () => {
  const p = await resolve();
  const identity = {
    commit: sha,
    source_sha256: 'b'.repeat(64),
    portable_inputs_sha256: 'c'.repeat(64),
    inputs_sha256: 'd'.repeat(64),
  };
  const value = {
    version: 2,
    completed: true,
    scope: 'complete-maintained-mutation-and-calibration-comparisons',
    repository,
    run_id: runId,
    run_attempt: 2,
    identity,
    components: COMPONENTS,
    mutation_inventory: ['M1'],
    provenance: p,
    receipts: COMPONENTS.map((component) => ({
      component,
      command: expectedCommand(component),
      inventory: ['M1'],
      status: 'completed',
      exit_code: 0,
      run_id: runId,
      run_attempt: 1,
      repository,
      identity,
      identity_after: identity,
    })),
  };
  const image = { commit: sha, repository_source_sha256: identity.source_sha256 };
  const verified = { commit: sha, qualification: { commit: sha, run_id: runId, run_attempt: 2 } };
  assert(validateQualification(value, image, verified, repository, p));
  const routed = structuredClone(value);
  routed.version = 3;
  for (const receipt of routed.receipts) {
    receipt.version = 2;
    receipt.execution = { route: 'full', detectors: [] };
  }
  const split = (component, offset) => ({
    route: 'split',
    detectors: ['revise', 'other'].map((part, i) => ({
      part,
      artifact_id: 30 + offset + i,
      artifact_name: `qualification-detectors-${component}-${part}-1`,
      artifact_digest: 'sha256:' + 'f'.repeat(64),
      receipt_sha256: 'f'.repeat(64),
      job_id: 40 + offset + i,
      runner_id: 50 + offset + i,
      runner_name: `GitHub Actions ${50 + offset + i}`,
      identity: { ...identity, runtime: { platform: 'Linux' } },
    })),
  });
  routed.receipts[6].execution = split('mutation-7', 0);
  routed.receipts[13].execution = split('mutation-14', 2);
  const originals = structuredClone(routed.receipts);
  assert(validateQualification(routed, image, verified, repository, p, originals));
  assert.throws(() => validateQualification(routed, image, verified, repository, p));
  for (const corrupt of [
    (rows) => rows[6].execution.detectors.pop(),
    (rows) => (rows[6].execution.detectors[0].artifact_digest = 'sha256:' + '7'.repeat(64)),
    (rows) => (rows[6].execution.detectors[0].runner_name = 'another runner'),
    (rows) => (rows[6].execution = { route: 'full', detectors: [] }),
    (rows) => (rows[7].execution = split('mutation-7', 4)),
    (rows) => (rows[13].execution.detectors[0].runner_id = 0),
  ]) {
    const changed = structuredClone(routed);
    corrupt(changed.receipts);
    assert.throws(
      () => validateQualification(changed, image, verified, repository, p, originals),
      /archive-verified execution receipts/
    );
  }
  const unsplit = structuredClone(routed);
  unsplit.receipts[14].execution = split('mutation-15', 6);
  assert.throws(
    () => validateQualification(unsplit, image, verified, repository, p, unsplit.receipts),
    /archive-verified execution receipts/
  );
  const jobs = [{ name: 'qualification-detectors-mutation-7-other' }];
  await assert.rejects(
    requireLegacyQualification(async () => ({ jobs, total_count: jobs.length }), runId, 2),
    /split-capable workflows require execution receipts/
  );
  // Exercise the real CLI and its independently fetched provenance, including
  // module loading (a circular top-level import must not deadlock promotion).
  const dir = mkdtempSync(join(tmpdir(), 'qualification-provenance-'));
  try {
    for (const [name, object] of Object.entries({ value, image, verified }))
      writeFileSync(join(dir, name + '.json'), JSON.stringify(object));
    const f = fixture();
    const preload = `const f=${JSON.stringify(f)}; globalThis.fetch=async url=>{
      const m=url.match(/attempts\\/(\\d+)(\\/jobs)?/);
      return {ok:true,json:async()=>m?(m[2]?f.jobs:f.metas)[Number(m[1])-1]:f.artifacts};};`;
    const result = spawnSync(
      process.execPath,
      [
        '--import=data:text/javascript,' + encodeURIComponent(preload),
        new URL('./verify_qualification.mjs', import.meta.url).pathname,
        ...['value', 'image', 'verified'].map((name) => join(dir, name + '.json')),
      ],
      {
        env: { ...process.env, GH_TOKEN: 'fixture-only', GITHUB_REPOSITORY: repository },
        encoding: 'utf8',
        timeout: 10000,
      }
    );
    assert.equal(result.status, 0, result.stderr);
    assert.match(result.stdout, /Complete maintained comparisons match/);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
  assert.throws(() => validateQualification(value, image, verified, repository));
  for (const corrupt of [
    (v) => {
      v.version = 1;
    },
    (v) => {
      v.provenance[0].artifact_digest = 'sha256:' + '0'.repeat(64);
    },
    (v) => {
      v.receipts[0].run_attempt = 2;
    },
    (v) => {
      v.receipts.pop();
    },
    (v) => {
      v.receipts[0].identity.commit = 'a'.repeat(40);
    },
    (v) => {
      v.receipts[0].exit_code = 1;
    },
    (v) => {
      v.receipts[0].command = [];
    },
  ]) {
    const v = structuredClone(value);
    corrupt(v);
    assert.throws(() => validateQualification(v, image, verified, repository, p));
  }
});

// ADDED 2026-11-29, with the calibration components' deletion. The deploy
// gate's job list (verify_ci.mjs), the component list (verify_qualification)
// and the workflow that runs the jobs were three copies kept by hand, and the
// first kept three deleted jobs while every test read it against itself.
// Each qualification-<component> job name is a component, each component has
// its job, and the workflow runs exactly the jobs the deploy gate requires.
test('the deploy gate requires exactly the jobs the qualification workflow runs, one per component', () => {
  const own = new Set(['capacity-proof', 'capacity-matrix', 'result']);
  const named = QUALIFICATION_JOBS.map((j) => {
    assert.match(j, /^qualification-/, j);
    return j.slice('qualification-'.length);
  });
  assert.equal(new Set(named).size, named.length, 'a job name repeats');
  assert.deepEqual(
    named.filter((c) => !own.has(c)),
    [...COMPONENTS],
    'every qualification-<component> job is a component, and every component has its job'
  );
  // Read as text: the job that runs this file installs no npm packages, so
  // a YAML library is not there. Only two things are read: each job's id and
  // its job-level `name:` (four spaces in), and the component matrix list.
  const lines = readFileSync(
    new URL('../.github/workflows/production-qualification.yml', import.meta.url),
    'utf8'
  ).split('\n');
  const jobs = new Map();
  let job = null;
  let inJobs = false;
  const bodies = new Map();
  for (const line of lines) {
    if (/^jobs:\s*$/.test(line)) {
      inJobs = true;
      continue;
    }
    if (!inJobs) continue;
    if (/^\S/.test(line)) break;
    const id = /^ {2}([a-z][a-z0-9_-]*):\s*$/.exec(line);
    if (id) {
      job = id[1];
      jobs.set(job, job);
      bodies.set(job, []);
      continue;
    }
    const name = /^ {4}name:\s*(\S.*?)\s*$/.exec(line);
    if (name && job) jobs.set(job, name[1]);
    if (job) bodies.get(job).push(line);
  }
  const matrix = (id) => {
    const list = bodies
      .get(id)
      .join('\n')
      .match(/^ {8}component:\s*\[([^\]]+)\]/m);
    assert.ok(list, id);
    return list[1]
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);
  };
  const splitGroups = [
    ['detectors', 'component-joined'],
    ['detectors-remaining', 'component-joined-remaining'],
    ['detectors-10-11', 'component-joined-10-11'],
    ['detectors-13-14', 'component-joined-13-14'],
  ];
  const components = ['component', ...splitGroups.map(([, comparison]) => comparison)];
  for (const id of components) assert.equal(jobs.get(id), 'qualification-${{ matrix.component }}');
  assert.deepEqual(components.flatMap(matrix).sort(), [...COMPONENTS].sort());
  for (const [detector, comparison] of splitGroups) {
    assert.deepEqual(matrix(detector), matrix(comparison));
    assert.equal(matrix(detector).length, 2);
    assert.ok(bodies.get(detector).includes('        part: [revise, other]'));
    assert.ok(bodies.get(comparison).includes(`    needs: [capacity-proof, ${detector}]`));
    assert.equal(
      jobs.get(detector),
      'qualification-detectors-${{ matrix.component }}-${{ matrix.part }}'
    );
  }
  const ran = [...jobs.entries()]
    .filter(([id]) => !splitGroups.some(([detector]) => id === detector))
    .flatMap(([id, n]) =>
      components.includes(id) ? matrix(id).map((c) => `qualification-${c}`) : [n]
    )
    .filter((n) => n.startsWith('qualification-'));
  assert.deepEqual([...ran].sort(), [...QUALIFICATION_JOBS].sort());
});
