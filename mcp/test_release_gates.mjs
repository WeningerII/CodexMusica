import assert from 'node:assert/strict';
import { test } from 'node:test';
import { gzipSync } from 'node:zlib';
import { mkdtempSync, mkdirSync, readFileSync, writeFileSync, rmSync, symlinkSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { REQUIRED_JOBS, validateCI, verifyCI } from '../scripts/verify_ci.mjs';
import { archiveBeforeDispatch } from '../scripts/battery_remote.mjs';
import { openArchive } from '../scripts/battery_archive.mjs';
import { allSongsExpected, sha256 } from '../scripts/battery_verdict.mjs';
import { qualifyBattery } from '../scripts/check_battery_acceptance.mjs';
import { runInNewContext } from 'node:vm';

const repository = 'owner/repo',
  sha = 'a'.repeat(40);
const run = {
  id: 12,
  run_attempt: 2,
  head_sha: sha,
  head_branch: 'main',
  event: 'push',
  head_repository: { full_name: repository },
  status: 'completed',
  conclusion: 'success',
};
const jobs = REQUIRED_JOBS.map((name) => ({ name, status: 'completed', conclusion: 'success' }));

test('lyrics image reclaims only unused hosted toolchains before building', () => {
  const yml = readFileSync(
    join(import.meta.dirname, '..', '.github', 'workflows', 'ci.yml'),
    'utf8'
  );
  const job = yml.match(/^ {2}lyrics-image:\n[\s\S]*?(?=^ {2}[\w-]+:)/m)?.[0];
  assert(job, 'lyrics-image job exists');
  const cleanup = job.match(
    / {6}- name: Reclaim unused hosted runner toolchains\n[\s\S]*?(?= {6}- )/
  )?.[0];
  assert(cleanup, 'disk cleanup must precede the image build');
  assert(job.indexOf(cleanup) < job.indexOf('- name: Build the deployed lyrics runtime'));
  assert.match(cleanup, /if: runner\.environment == 'github-hosted'/);
  assert.match(cleanup, /bash \.github\/scripts\/reclaim-lyrics-runner-space\.sh/);
  const reclaim = readFileSync(
    join(import.meta.dirname, '..', '.github', 'scripts', 'reclaim-lyrics-runner-space.sh'),
    'utf8'
  );
  assert.deepEqual(reclaim.match(/sudo rm[^\n]+/g), [
    'sudo rm -rf -- /usr/local/lib/android /usr/share/dotnet',
  ]);
  assert.match(cleanup, /for tool in docker node npm python3 git curl tar sha256sum; do/);
  assert.match(cleanup, /command -v "\$tool"/);
  assert.equal((reclaim.match(/df -B1 \/ \/var\/lib\/docker/g) || []).length, 2);
  assert.match(cleanup, /tee image-build-evidence\/disk\.txt/);
  assert.match(job, /path: image-build-evidence\//);
});

test('CI completion dispatches only an exact trusted head and preserves existing qualification findings', async () => {
  const yml = readFileSync(
    join(import.meta.dirname, '..', '.github', 'workflows', 'qualification-backstop.yml'),
    'utf8'
  );
  const section = yml.slice(yml.indexOf('  dispatch-after-ci:'), yml.indexOf('  backstop:'));
  assert(!section.includes('actions/checkout'), 'dispatch must execute no repository checkout');
  const script = section.match(/ {10}script: \|\n((?: {12}.*\n|\n)+)/)?.[1];
  assert(script, 'the actual dispatch script must be present');
  const code = `(async () => {\n${script.replace(/^ {12}/gm, '')}\n})()`;
  const invoke = async ({
    patch = {},
    existing = [],
    main = sha,
    created = true,
    createdPatch = {},
    dispatchError = null,
  } = {}) => {
    const source = { ...run, name: 'CI', workflow_id: 101, ...patch };
    let dispatches = 0;
    const qualificationRun = {
      id: 42,
      workflow_id: 202,
      event: 'workflow_dispatch',
      head_sha: sha,
      head_branch: 'main',
      head_repository: { full_name: repository },
      // Stamped at dispatch, as GitHub does (see the handoff test below).
      ...createdPatch,
    };
    await runInNewContext(code, {
      context: {
        eventName: 'workflow_run',
        repo: { owner: 'owner', repo: 'repo' },
        payload: { workflow_run: source },
      },
      core: { info() {}, warning() {} },
      setTimeout: (fn) => fn(),
      github: {
        rest: {
          repos: { getBranch: async () => ({ data: { commit: { sha: main } } }) },
          actions: {
            getWorkflow: async ({ workflow_id }) => ({
              data:
                workflow_id === 'ci.yml'
                  ? { id: 101, name: 'CI', path: '.github/workflows/ci.yml' }
                  : {
                      id: 202,
                      name: 'Production qualification',
                      path: '.github/workflows/production-qualification.yml',
                    },
            }),
            listWorkflowRuns: async () => ({
              data: { workflow_runs: dispatches && created ? [qualificationRun] : existing },
            }),
            createWorkflowDispatch: async ({ ref, workflow_id }) => {
              assert.equal(ref, 'main');
              assert.equal(workflow_id, 202);
              dispatches++;
              if (!('created_at' in createdPatch))
                qualificationRun.created_at = new Date().toISOString();
              if (dispatchError) throw dispatchError;
            },
          },
        },
      },
    });
    return dispatches;
  };
  assert.equal(await invoke(), 1);
  for (const patch of [
    { name: 'Other workflow' },
    { workflow_id: 303 },
    { event: 'pull_request' },
    { head_branch: 'other' },
    { head_repository: { full_name: 'fork/repo' } },
    { status: 'in_progress' },
    { conclusion: 'failure' },
    { head_sha: 'invalid' },
  ])
    await assert.rejects(invoke({ patch }));
  assert.equal(await invoke({ main: 'b'.repeat(40) }), 0);
  for (const conclusion of ['success', 'failure', null]) {
    assert.equal(
      await invoke({
        existing: [
          {
            workflow_id: 202,
            head_sha: sha,
            head_branch: 'main',
            head_repository: { full_name: repository },
            event: 'workflow_dispatch',
            conclusion,
          },
        ],
      }),
      0,
      'an existing failed or running finding must not be buried by redispatch'
    );
  }
  await assert.rejects(invoke({ created: false }), /no exact-head qualification/);
  await assert.rejects(
    invoke({ createdPatch: { head_sha: 'b'.repeat(40) } }),
    /no exact-head qualification/
  );
  // A 5xx that still created the run (323cfd2c, 2026-10-12) is a dispatch;
  // one that created nothing surfaces the API's own refusal, and neither
  // re-POSTs -- a second accepted dispatch would be a second qualification.
  const serverError = Object.assign(new Error('Server Error'), { status: 500 });
  assert.equal(await invoke({ dispatchError: serverError }), 1);
  await assert.rejects(invoke({ dispatchError: serverError, created: false }), /Server Error/);
});

test('a bot-dispatched qualification hands its deploy off itself, only at main, and never fails its own evidence', async () => {
  const yml = readFileSync(
    join(import.meta.dirname, '..', '.github', 'workflows', 'production-qualification.yml'),
    'utf8'
  );
  const start = yml.indexOf('\n  deploy-after-dispatch:\n');
  assert(start > 0, 'the deploy handoff job must exist');
  const section = yml.slice(start);
  // The gap it closes is GITHUB_TOKEN's: a schedule or a person's dispatch
  // already reaches the deploy through workflow_run, so the job must not run
  // for them, and must not run for an unsuccessful or non-main qualification.
  const condition = section.match(/ {4}if: >-\n((?: {6}.*\n)+)/)?.[1] ?? '';
  for (const clause of [
    "needs.qualification-result.result == 'success'",
    "github.event_name == 'workflow_dispatch'",
    "github.actor == 'github-actions[bot]'",
    "github.ref == 'refs/heads/main'",
  ])
    assert(condition.includes(clause), `handoff condition must require ${clause}`);
  assert.match(section, /^ {4}needs: qualification-result$/m);
  assert.match(section, /^ {4}permissions:\n {6}contents: read\n {6}actions: write\n/m);
  assert(!section.includes('actions/checkout'), 'the handoff must execute no repository checkout');
  assert(!section.includes('continue-on-error'), 'a failed job would still void the evidence');
  const top = yml.slice(0, yml.indexOf('\njobs:\n'));
  assert(!/actions: write/.test(top), 'actions: write stays scoped to the handoff job');

  const script = section.match(/ {10}script: \|\n((?: {12}.*\n|\n)+)/)?.[1];
  assert(script, 'the actual handoff script must be present');
  const code = `(async () => {\n${script.replace(/^ {12}/gm, '')}\n})()`;
  const invoke = async ({
    main = sha,
    head = sha,
    deploy = {},
    created = true,
    createdPatch = {},
    dispatchError = null,
  } = {}) => {
    let dispatches = 0;
    const errors = [];
    // GitHub creates the run after the POST, so it is stamped at dispatch
    // (below). Stamping it here, before the script floors its own start to
    // the second, failed whenever the two straddled a second boundary.
    const deployRun = { id: 77, workflow_id: 303, event: 'workflow_dispatch', ...createdPatch };
    // The script itself must never reject: verify_ci.mjs refuses a
    // qualification holding any failed job, so a throw here would void the
    // evidence this run just produced.
    await runInNewContext(code, {
      context: { repo: { owner: 'owner', repo: 'repo' }, sha: head },
      core: { info() {}, warning() {}, error: (message) => errors.push(message) },
      setTimeout: (fn) => fn(),
      github: {
        rest: {
          repos: { getBranch: async () => ({ data: { commit: { sha: main } } }) },
          actions: {
            getWorkflow: async ({ workflow_id }) => {
              assert.equal(workflow_id, 'deploy-connector.yml');
              return {
                data: {
                  id: 303,
                  name: 'Deploy connector to Render',
                  path: '.github/workflows/deploy-connector.yml',
                  ...deploy,
                },
              };
            },
            listWorkflowRuns: async ({ workflow_id, event }) => {
              assert.equal(workflow_id, 303);
              assert.equal(event, 'workflow_dispatch');
              return { data: { workflow_runs: dispatches && created ? [deployRun] : [] } };
            },
            createWorkflowDispatch: async ({ ref, workflow_id }) => {
              assert.equal(ref, 'main');
              assert.equal(workflow_id, 303);
              dispatches++;
              if (!('created_at' in createdPatch)) deployRun.created_at = new Date().toISOString();
              if (dispatchError) throw dispatchError;
            },
          },
        },
      },
    });
    return { dispatches, errors };
  };
  const clean = (result, dispatches) => {
    assert.deepEqual(result, { dispatches, errors: [] });
  };
  const failed = (result, dispatches, pattern) => {
    assert.equal(result.dispatches, dispatches);
    assert.equal(result.errors.length, 1);
    assert.match(result.errors[0], pattern);
    assert.match(result.errors[0], /This qualification stands/);
  };
  clean(await invoke(), 1);
  clean(await invoke({ main: 'b'.repeat(40) }), 0);
  failed(await invoke({ head: 'invalid' }), 0, /exact sha/);
  for (const deploy of [{ name: 'Other' }, { path: '.github/workflows/other.yml' }])
    failed(await invoke({ deploy }), 0, /identity/);
  failed(await invoke({ created: false }), 1, /no deploy run appeared/);
  // An older manual deploy is not this handoff.
  failed(
    await invoke({ createdPatch: { created_at: '2000-01-01T00:00:00Z' } }),
    1,
    /no deploy run appeared/
  );
  // A 5xx that still created the run is a handoff; one that created nothing
  // reports the API's own refusal, and neither re-POSTs.
  const serverError = Object.assign(new Error('Server Error'), { status: 500 });
  clean(await invoke({ dispatchError: serverError }), 1);
  failed(await invoke({ dispatchError: serverError, created: false }), 1, /Server Error/);
});

test('a manual deploy waits out only a qualification still finishing, and only for so long', () => {
  const yml = readFileSync(
    join(import.meta.dirname, '..', '.github', 'workflows', 'deploy-connector.yml'),
    'utf8'
  );
  const step = yml.slice(yml.indexOf('id: evidence'));
  const body = step.match(/\n {8}run: \|\n((?: {10}.*\n|\n)+)/)?.[1];
  assert(body, 'the evidence step body must be present');
  assert.equal(
    (
      body.match(/node scripts\/verify_ci\.mjs "\$TESTED_SHA" --production > verified-ci\.json/g) ||
      []
    ).length,
    1
  );
  const root = join(import.meta.dirname, '..');
  const pending = JSON.parse(
    spawnSync(
      process.execPath,
      [
        '--input-type=module',
        '-e',
        "import { QUALIFICATION_PENDING as p, QUALIFICATION_ABSENT as a } from './scripts/verify_ci.mjs'; console.log(JSON.stringify([p, a]))",
      ],
      { cwd: root, encoding: 'utf8' }
    ).stdout
  );
  const run = (event, answers) => {
    const dir = mkdtempSync(join(tmpdir(), 'deploy-evidence-'));
    try {
      symlinkSync(join(root, 'scripts'), join(dir, 'scripts'));
      writeFileSync(join(dir, 'answers.json'), JSON.stringify(answers));
      writeFileSync(
        join(dir, 'stub.mjs'),
        `
        import { readFileSync, writeFileSync, existsSync } from 'node:fs';
        const answers = JSON.parse(readFileSync('answers.json'));
        const n = existsSync('calls') ? Number(readFileSync('calls', 'utf8')) : 0;
        writeFileSync('calls', String(n + 1));
        const [rc, doc] = answers[Math.min(n, answers.length - 1)];
        console.log(JSON.stringify(doc));
        process.exitCode = rc;
      `
      );
      const script = body
        .replace(/^ {10}/gm, '')
        .replace(
          'node scripts/verify_ci.mjs "$TESTED_SHA" --production > verified-ci.json',
          'node stub.mjs > verified-ci.json'
        )
        .replaceAll('${{ github.event_name }}', event)
        .replaceAll('${{ github.repository_id }}', '1')
        .replace('sleep 15', ':');
      const out = join(dir, 'out');
      writeFileSync(out, '');
      const result = spawnSync('bash', ['-e', '-c', script], {
        cwd: dir,
        encoding: 'utf8',
        env: { ...process.env, TESTED_SHA: sha, GITHUB_OUTPUT: out },
      });
      return {
        status: result.status,
        calls: Number(readFileSync(join(dir, 'calls'), 'utf8')),
        output: readFileSync(out, 'utf8'),
      };
    } finally {
      rmSync(dir, { recursive: true, force: true });
    }
  };
  const ok = [0, { run_id: 12, run_attempt: 2, qualification: { run_id: 98, run_attempt: 1 } }];
  const waiting = [10, { stand_down: pending[0] }];
  const absent = [10, { stand_down: pending[1] }];
  // The handoff case: two answers of "still finishing", then the evidence.
  let r = run('workflow_dispatch', [waiting, waiting, ok]);
  assert.equal(r.status, 0);
  assert.equal(r.calls, 3);
  assert.match(r.output, /qualified=yes/);
  assert.match(r.output, /qualification_run_id=98/);
  // A workflow_run deploy never waits: it fired on a completed run.
  r = run('workflow_run', [waiting, ok]);
  assert.equal(r.calls, 1);
  assert.match(r.output, /qualified=no/);
  // Absent is not "finishing": no wait, the old stand-down.
  r = run('workflow_dispatch', [absent, ok]);
  assert.equal(r.calls, 1);
  assert.match(r.output, /qualified=no/);
  // Bounded: twenty asks, then the same stand-down as before.
  r = run('workflow_dispatch', [waiting]);
  assert.equal(r.status, 0);
  assert.equal(r.calls, 20);
  assert.match(r.output, /qualified=no/);
  // A real error is never waited on and still fails the step.
  r = run('workflow_dispatch', [[1, {}], ok]);
  assert.equal(r.calls, 1);
  assert.notEqual(r.status, 0);
});

test('release CI requires actual successful jobs at the exact trusted main push', () => {
  assert.equal(validateCI(run, jobs, { repository, sha }).run_id, 12);
  assert.equal(validateCI(run, jobs, { repository, sha }).run_attempt, 2);
  for (const patch of [
    { event: 'workflow_dispatch' },
    { conclusion: 'failure' },
    { head_sha: 'b'.repeat(40) },
    { head_repository: { full_name: 'fork/repo' } },
    { run_attempt: undefined },
    { run_attempt: 0 },
  ]) {
    assert.throws(() => validateCI({ ...run, ...patch }, jobs, { repository, sha }));
  }
  for (const name of REQUIRED_JOBS) {
    assert.throws(() =>
      validateCI(
        run,
        jobs.filter((job) => job.name !== name),
        { repository, sha }
      )
    );
    assert.throws(() =>
      validateCI(
        run,
        jobs.map((job) => (job.name === name ? { ...job, conclusion: 'skipped' } : job)),
        { repository, sha }
      )
    );
  }
});

test('CI evidence addresses the actual attempt and refuses a missing attempt before job lookup', async () => {
  const urls = [];
  const result = await verifyCI(sha, {
    repository,
    token: 'fixture',
    fetchImpl: async (url) => {
      urls.push(url);
      return {
        ok: true,
        json: async () =>
          url.includes('/runs?') ? { workflow_runs: [run] } : { jobs, total_count: jobs.length },
      };
    },
  });
  assert.equal(result.run_attempt, 2);
  assert(urls[1].includes('/attempts/2/jobs'));
  let requests = 0;
  await assert.rejects(
    verifyCI(sha, {
      repository,
      token: 'fixture',
      fetchImpl: async () => {
        requests++;
        return {
          ok: true,
          json: async () => ({ workflow_runs: [{ ...run, run_attempt: undefined }] }),
        };
      },
    }),
    /attempt identity/
  );
  assert.equal(requests, 1);
});

// THE IMAGE IS BOUND TO THE ATTEMPT IT WAS BUILT IN (2026-11-30). MEASURED on
// main at a9f8afc697: run 46337344538 failed one browser check on attempt 1,
// and "re-run failed jobs" re-ran that one job as attempt 2. GitHub lists the
// jobs it did not re-run again under attempt 2, as new job records stamped
// run_attempt 2 with the SAME started_at as the attempt-1 job that really ran
// (lyrics-image: id 141601543020 stamped 2, started 02:23:52Z, like attempt
// 1's 141591118686). The image's manifest carries attempt 1's release id, the
// release id was built from the run's latest attempt (2), and Production
// qualification 313 refused the image in all eight capacity cells: "Image
// manifest belongs to a different verified CI attempt." The image attempt is
// now resolved as the qualification already resolves its own components: by
// the attempt whose start precedes the job's start, every later listing's copy
// carrying the same execution.
const attemptStart = ['2026-11-30T02:19:00Z', '2026-11-30T02:55:00Z', '2026-11-30T03:20:00Z'];
const imageRun = {
  ...run,
  run_attempt: 2,
  run_started_at: attemptStart[1],
};
const imageJob = (fields) => ({
  name: 'lyrics-image',
  status: 'completed',
  conclusion: 'success',
  ...fields,
});
const carried = imageJob({
  started_at: '2026-11-30T02:23:52Z',
  completed_at: '2026-11-30T02:50:01Z',
});
const withImage = (job) => [...jobs.filter((j) => j.name !== 'lyrics-image'), job];
function attemptsServer(byAttempt, metas = {}) {
  const urls = [];
  const fetchImpl = async (url) => {
    urls.push(url);
    const attemptJobs = /\/attempts\/(\d+)\/jobs/.exec(url);
    const attemptMeta = /\/attempts\/(\d+)$/.exec(url.split('?')[0]);
    const body = url.includes('/runs?')
      ? { workflow_runs: [imageRun] }
      : attemptJobs
        ? { jobs: byAttempt[attemptJobs[1]], total_count: byAttempt[attemptJobs[1]].length }
        : attemptMeta
          ? (metas[attemptMeta[1]] ?? {
              id: imageRun.id,
              run_attempt: Number(attemptMeta[1]),
              head_sha: sha,
              head_branch: 'main',
              run_started_at: attemptStart[Number(attemptMeta[1]) - 1],
            })
          : {};
    return { ok: true, json: async () => body };
  };
  return { urls, fetchImpl };
}

test('a CI run re-run in part binds the image to the attempt that built it', async () => {
  // Only a failed job was re-run: the image ran in attempt 1.
  const partial = attemptsServer({ 1: withImage(carried), 2: withImage({ ...carried }) });
  const result = await verifyCI(sha, {
    repository,
    token: 'fixture',
    fetchImpl: partial.fetchImpl,
  });
  assert.equal(result.run_attempt, 2);
  assert.equal(result.image_attempt, 1);
  // Every job re-run: the image ran again in attempt 2, and no earlier
  // attempt is read.
  const rebuilt = imageJob({
    started_at: '2026-11-30T02:58:10Z',
    completed_at: '2026-11-30T03:19:00Z',
  });
  const full = attemptsServer({ 1: withImage(carried), 2: withImage(rebuilt) });
  const again = await verifyCI(sha, { repository, token: 'fixture', fetchImpl: full.fetchImpl });
  assert.equal(again.image_attempt, 2);
  assert(!full.urls.some((u) => /\/attempts\/1/.test(u)), full.urls.join('\n'));
  // A first attempt reads nothing more.
  const first = attemptsServer({ 1: withImage(carried) });
  const once = await verifyCI(sha, {
    repository,
    token: 'fixture',
    fetchImpl: async (url) =>
      url.includes('/runs?')
        ? {
            ok: true,
            json: async () => ({
              workflow_runs: [{ ...imageRun, run_attempt: 1, run_started_at: attemptStart[0] }],
            }),
          }
        : first.fetchImpl(url),
  });
  assert.equal(once.image_attempt, 1);
  // Refused: a copy that disagrees with the execution it copies, and a start
  // before the run's first attempt.
  await assert.rejects(
    verifyCI(sha, {
      repository,
      token: 'fixture',
      fetchImpl: attemptsServer({
        1: withImage({ ...carried, completed_at: '2026-11-30T02:51:00Z' }),
        2: withImage(carried),
      }).fetchImpl,
    }),
    /lyrics image/
  );
  await assert.rejects(
    verifyCI(sha, {
      repository,
      token: 'fixture',
      fetchImpl: attemptsServer(
        { 1: withImage(carried), 2: withImage(carried) },
        {
          1: {
            id: imageRun.id,
            run_attempt: 1,
            head_sha: sha,
            head_branch: 'main',
            run_started_at: '2026-11-30T02:30:00Z',
          },
        }
      ).fetchImpl,
    }),
    /lyrics image/
  );
});

test('the image is admitted and deployed under the attempt that built it', async () => {
  const { releaseIdOf } = await import('../scripts/qualification_image.mjs');
  assert.equal(
    releaseIdOf('77', { run_id: 12, run_attempt: 2, image_attempt: 1 }),
    '77:12:1:lyrics-image'
  );
  assert.throws(() => releaseIdOf('77', { run_id: 12, run_attempt: 2 }), /image attempt/);
  const deploy = readFileSync(
    join(import.meta.dirname, '..', '.github', 'workflows', 'deploy-connector.yml'),
    'utf8'
  );
  const line = deploy.split('\n').find((l) => l.includes('echo "release_id='));
  assert.match(line, /\.image_attempt'\)/);
  assert.doesNotMatch(line, /\.run_attempt'\)/);
});

test('a newer failed CI run cannot be replaced by an older success', async () => {
  const failed = { ...run, id: 13, conclusion: 'failure' };
  await assert.rejects(
    verifyCI(sha, {
      repository,
      token: 'fixture',
      fetchImpl: async (url) => ({
        ok: true,
        json: async () =>
          url.includes('/runs?')
            ? { workflow_runs: [run, failed] }
            : { jobs, total_count: jobs.length },
      }),
    }),
    /not succeeded/
  );
});

// THE LOOKUP ASKS AGAIN WHEN THE FAULT IS GITHUB'S, AND ONLY THEN -- 2026-11-27.
// MEASURED on main at `85cae190`: the site publish (sync run 832) failed twice
// in this lookup and nothing was wrong with the evidence. Attempt 1 printed
// `terminated` (the reply broke off while its body was being read) and attempt
// 2 `CI evidence lookup failed (HTTP 502)`, each after GitHub's own ten-second
// limit. One fault stopped the whole publish. A 4xx, a reply of the wrong
// shape and every "absent", "running" or "did not succeed" answer are answers,
// not faults: they are asked ONCE, exactly as before.
test('CI evidence lookup asks again on a server error or a broken connection, and only then', async () => {
  const { LOOKUP_TRIES } = await import('../scripts/verify_ci.mjs');
  assert(Number.isSafeInteger(LOOKUP_TRIES) && LOOKUP_TRIES >= 2 && LOOKUP_TRIES <= 5);
  const answer = (url) => ({
    ok: true,
    json: async () =>
      url.includes('/runs?') ? { workflow_runs: [run] } : { jobs, total_count: jobs.length },
  });
  // `faults` are served, in order, to the job-list requests before the answer.
  const ask = async (faults, { always = false, onRuns = false } = {}) => {
    const urls = [];
    const waits = [];
    let served = 0;
    const outcome = await verifyCI(sha, {
      repository,
      token: 'fixture',
      wait: async (ms) => {
        waits.push(ms);
      },
      fetchImpl: async (url) => {
        urls.push(url);
        if (url.includes('/runs?') !== onRuns) return answer(url);
        const fault = always ? faults[0] : faults[served++];
        return fault ? fault(url) : answer(url);
      },
    }).then(
      (value) => ({ value }),
      (error) => ({ error })
    );
    return { ...outcome, urls, waits };
  };
  const http = (status) => () => ({ ok: false, status });
  const brokenBody = () => ({
    ok: true,
    json: async () => {
      throw new TypeError('terminated', { cause: new Error('other side closed') });
    },
  });
  const brokenRequest = () => {
    throw new TypeError('fetch failed', { cause: new Error('connect ETIMEDOUT') });
  };
  const timedOut = () => {
    throw new DOMException('The operation was aborted due to timeout', 'TimeoutError');
  };

  // Each fault once, on the job list: the answer still arrives, after one wait.
  for (const fault of [http(502), http(500), http(503), brokenBody, brokenRequest, timedOut]) {
    const r = await ask([fault]);
    assert.equal(r.error, undefined, String(r.error));
    assert.equal(r.value.run_id, run.id);
    assert.equal(r.urls.length, 3, 'the run list, the faulted job list, the job list again');
    assert.equal(r.urls[1], r.urls[2], 'the SAME question is asked again');
    assert.equal(r.waits.length, 1);
    assert(r.waits[0] > 0);
  }
  // The run list is asked again the same way.
  let r = await ask([http(502)], { onRuns: true });
  assert.equal(r.value.run_id, run.id);
  assert.equal(r.urls.length, 3);
  assert.equal(r.urls[0], r.urls[1]);
  // ...and when it never answers, the message says it was the run list.
  r = await ask([http(502)], { onRuns: true, always: true });
  assert.match(r.error.message, /HTTP 502\) on the run list after/);
  assert.equal(r.urls.length, LOOKUP_TRIES, 'the job list is never reached');

  // A fault on every ask: red after exactly LOOKUP_TRIES requests, and the
  // message says what GitHub answered and how often it was asked.
  r = await ask([http(502)], { always: true });
  assert.match(r.error.message, /CI evidence lookup failed \(HTTP 502\)/);
  assert.match(r.error.message, new RegExp(`${LOOKUP_TRIES} tries`));
  assert.match(r.error.message, /on the job list, page 1 /, 'the message names the request');
  assert.equal(r.urls.length, 1 + LOOKUP_TRIES);
  assert.equal(r.waits.length, LOOKUP_TRIES - 1, 'no wait after the last try');
  r = await ask([brokenBody], { always: true });
  assert.match(r.error.message, /terminated/);
  assert.match(r.error.message, /other side closed/, 'the cause is printed, not the bare word');
  assert.equal(r.urls.length, 1 + LOOKUP_TRIES);

  // NOT faults. Each is asked once and never waited on.
  for (const status of [401, 403, 404, 422, 429]) {
    r = await ask([http(status)], { always: true });
    assert.match(r.error.message, new RegExp(`HTTP ${status}\\) on the job list, page 1\\.`));
    assert.equal(r.urls.length, 2, `HTTP ${status} is an answer: the run list, one job list`);
    assert.equal(r.waits.length, 0);
  }
  // A complete reply that is not JSON, or JSON of the wrong shape.
  r = await ask(
    [
      () => ({
        ok: true,
        json: async () => {
          throw new SyntaxError('Unexpected token < in JSON at position 0');
        },
      }),
    ],
    { always: true }
  );
  assert(r.error instanceof SyntaxError);
  assert.equal(r.urls.length, 2);
  assert.equal(r.waits.length, 0);
  r = await ask([() => ({ ok: true, json: async () => ({ jobs: 'none' }) })], { always: true });
  assert.match(r.error.message, /malformed/);
  assert.equal(r.urls.length, 2);
  // No run at this SHA, and a run that did not succeed: one request each.
  for (const [runs, why, requests] of [
    [[], /No trusted main push CI run/, 1],
    [[{ ...run, status: 'in_progress', conclusion: null }], /has not completed yet/, 1],
    [[{ ...run, conclusion: 'failure' }], /not succeeded/, 2],
  ]) {
    let asked = 0;
    const waits = [];
    await assert.rejects(
      verifyCI(sha, {
        repository,
        token: 'fixture',
        wait: async (ms) => {
          waits.push(ms);
        },
        fetchImpl: async (url) => {
          asked++;
          return {
            ok: true,
            json: async () =>
              url.includes('/runs?') ? { workflow_runs: runs } : { jobs, total_count: jobs.length },
          };
        },
      }),
      why
    );
    assert.equal(asked, requests);
    assert.equal(waits.length, 0);
  }
});

// THE JOB LIST IS ASKED FOR IN SMALL PAGES -- 2026-11-27. MEASURED the same
// morning on main's CI run 45944129693, which was on its SECOND attempt (71
// jobs): a plain listing of its jobs at 100 a page was answered `502 Server
// Error` 2 times in 5 asks, and at 30 a page 0 times in 4. A first-attempt run
// of the same 71 jobs answered at 100. The whole inventory is still read, and
// the bound on it is the same 2,000 jobs.
test('CI evidence reads the job list in small pages, all of it, inside the same bound', async () => {
  const { JOBS_PER_PAGE, MAX_JOBS } = await import('../scripts/verify_ci.mjs');
  assert(Number.isSafeInteger(JOBS_PER_PAGE) && JOBS_PER_PAGE >= 1 && JOBS_PER_PAGE <= 30);
  assert.equal(MAX_JOBS, 2000, 'the inventory bound did not shrink with the page');
  const filler = (count) =>
    Array.from({ length: count }, (_, i) => ({
      name: `shard-${i}`,
      status: 'completed',
      conclusion: 'success',
    }));
  const serve = (all, total = all.length) => {
    const urls = [];
    const fetchImpl = async (url) => {
      urls.push(url);
      if (url.includes('/runs?')) return { ok: true, json: async () => ({ workflow_runs: [run] }) };
      const query = new URL(url).searchParams;
      const size = Number(query.get('per_page'));
      const page = Number(query.get('page'));
      return {
        ok: true,
        json: async () => ({ jobs: all.slice((page - 1) * size, page * size), total_count: total }),
      };
    };
    return { urls, fetchImpl };
  };
  const seventyOne = [...filler(71 - jobs.length), ...jobs];
  let served = serve(seventyOne);
  const result = await verifyCI(sha, { repository, token: 'fixture', fetchImpl: served.fetchImpl });
  assert.equal(result.run_attempt, 2);
  const pages = served.urls.filter((url) => url.includes('/jobs?'));
  assert.equal(pages.length, Math.ceil(71 / JOBS_PER_PAGE));
  pages.forEach((url, index) => {
    assert(url.includes('/attempts/2/jobs'));
    assert.equal(new URL(url).searchParams.get('per_page'), String(JOBS_PER_PAGE));
    assert.equal(new URL(url).searchParams.get('page'), String(index + 1));
  });
  // A job that failed is seen wherever it sits, the last page included.
  for (const at of [0, JOBS_PER_PAGE, 70]) {
    const withFailure = filler(71 - jobs.length).concat(jobs);
    withFailure.splice(at, 0, { name: 'late', status: 'completed', conclusion: 'failure' });
    served = serve(withFailure);
    await assert.rejects(
      verifyCI(sha, { repository, token: 'fixture', fetchImpl: served.fetchImpl }),
      /unsuccessful job/
    );
  }
  // A required job on the last page is found there.
  const requiredLast = [...filler(60), ...jobs];
  served = serve(requiredLast);
  await verifyCI(sha, { repository, token: 'fixture', fetchImpl: served.fetchImpl });
  // The bound: exactly MAX_JOBS is read whole; one more is refused, after
  // asking for no more pages than the bound holds.
  served = serve([...filler(MAX_JOBS - jobs.length), ...jobs]);
  await verifyCI(sha, { repository, token: 'fixture', fetchImpl: served.fetchImpl });
  assert.equal(
    served.urls.filter((url) => url.includes('/jobs?')).length,
    Math.ceil(MAX_JOBS / JOBS_PER_PAGE)
  );
  served = serve([...filler(MAX_JOBS + 1 - jobs.length), ...jobs]);
  await assert.rejects(
    verifyCI(sha, { repository, token: 'fixture', fetchImpl: served.fetchImpl }),
    /bounded inventory/
  );
  assert(
    served.urls.filter((url) => url.includes('/jobs?')).length <=
      Math.ceil(MAX_JOBS / JOBS_PER_PAGE)
  );
});

test('song coverage rejects sparse arrays, omitted verdicts and naked exit reasons', () => {
  const good = { song: 0, exit_reason: 'finished', completion: { certified: true } };
  assert.equal(allSongsExpected({ songs: [good] }, 1, 'finished'), true);
  const sparse = new Array(2);
  sparse[1] = { ...good, song: 1 };
  assert.equal(allSongsExpected({ songs: sparse }, 2, 'finished'), false);
  assert.equal(allSongsExpected({ songs: [null, { ...good, song: 1 }] }, 2, 'survey'), false);
  assert.equal(allSongsExpected({ songs: [{ ...good, completion: null }] }, 1, 'finished'), false);
  assert.equal(allSongsExpected({ songs: [] }, 0, 'finished'), false);
});

test('remote pre-dispatch archive retains the capability after complete local loss', async () => {
  const root = mkdtempSync(join(tmpdir(), 'remote-recovery-test-'));
  const source = join(root, 'records');
  mkdirSync(source);
  const before = process.env.BATTERY_RECOVERY_KEY;
  process.env.BATTERY_RECOVERY_KEY = 'c'.repeat(64);
  try {
    const capability = { request_id: 'd'.repeat(64), body: { sig: 'private-fixture-signature' } };
    writeFileSync(join(source, 'intent.json'), JSON.stringify(capability));
    let remote;
    const result = await archiveBeforeDispatch(source, {
      required: true,
      upload: async (name, paths) => {
        remote = readFileSync(paths[0]);
        return { id: 123 };
      },
    });
    assert.equal(result.artifact_id, 123);
    assert.equal(remote.includes(Buffer.from(capability.body.sig)), false);
    rmSync(source, { recursive: true });
    const archive = join(root, 'remote.enc');
    writeFileSync(archive, remote);
    const restored = join(root, 'restored');
    openArchive({ archive, out: restored });
    assert.deepEqual(JSON.parse(readFileSync(join(restored, 'intent.json'))), capability);
    await assert.rejects(
      archiveBeforeDispatch(restored, {
        required: true,
        upload: async () => ({ id: null }),
      }),
      /not acknowledged/
    );
  } finally {
    if (before == null) delete process.env.BATTERY_RECOVERY_KEY;
    else process.env.BATTERY_RECOVERY_KEY = before;
    rmSync(root, { recursive: true, force: true });
  }
});

test('live qualification oracle rejects missing repairs, corrupt delivery and mismatched wall build', () => {
  const root = mkdtempSync(join(tmpdir(), 'qualification-oracle-'));
  const songs = join(root, 'songs'),
    wall = join(root, 'wall');
  mkdirSync(songs);
  mkdirSync(wall);
  const save = (directory, name, value) =>
    writeFileSync(join(directory, name), JSON.stringify(value));
  const build = {
    commit: sha,
    release_id: '123:456:1:lyrics-image',
    source_sha256: 'b'.repeat(64),
    config_sha256: 'c'.repeat(64),
    assets_sha256: 'e'.repeat(64),
    asset_manifest_sha256: 'f'.repeat(64),
  };
  const manifest = {
    expected_commit: sha,
    live_build: build,
    options: { 'require-recovery': true },
    base: 'https://fixture.invalid',
    brief_indices: [0],
  };
  const task = { domain: 'lyrics', brief: 'fixture', plan: {} };
  const completion = {
    certified: true,
    draft_fp: 'a'.repeat(10),
    delivery_sha256: sha256('final'),
    final_draft_sha256: sha256(JSON.stringify(['final'])),
    task_sha256: sha256(JSON.stringify(task)),
  };
  const artifact = { ...completion, text: 'final', final_draft: ['final'] };
  const row = {
    status: 200,
    reply: 'final',
    task,
    completion,
    artifact,
    tools: [
      { name: 'lyric_plan', exit_code: 0 },
      {
        ...completion,
        name: 'lyric_revise',
        exit_code: 0,
        writer: 'interview',
        run_id: 'fixture-run',
        folded: [
          {
            kind: 'propose',
            line: 1,
            attempt: 0,
            round: 1,
            answer: 'final',
            source: 'outcome',
            verdict: 'accepted',
          },
        ],
      },
    ],
  };
  const song = {
    song: 0,
    plan_observed: true,
    exit_reason: 'finished',
    completion,
    cycles: [{ accepted: 1 }],
  };
  try {
    save(songs, 'run.json', manifest);
    save(wall, 'run.json', manifest);
    save(songs, 'summary.json', { expected: true, expect: 'finished', songs: [song] });
    save(wall, 'summary.json', {
      expected: true,
      expect: 'turn-wall',
      songs: [
        { song: 0, exit_reason: 'turn_wall_continued', wall_continuation: { verified: true } },
      ],
    });
    save(songs, 'song0.jsonl', row);
    function wallFixture() {
      const initial = ['saved draft'];
      const journal = {
        version: 1,
        journal_id: '1'.repeat(32),
        input_draft: initial,
        input_fingerprint: sha256('saved draft'),
        accepted_lines: initial,
        config_key: 'same-plan-and-loop-configuration',
        proposer: 'call:fixture:make',
        round: 1,
        status: 'proposal_completed',
        proposals: [{ kind: 'propose', question_sha256: '2'.repeat(64), answer: 'final' }],
        answered: { propose: [{ line: 1, text: 'final' }], propose_group: [] },
        verified_outcomes: [],
        connector_declarations: { seed: 1, writer: 'kitchen' },
        connector_semantic_identity: '3'.repeat(64),
      };
      const bytes = Buffer.from(JSON.stringify(journal));
      const wire = JSON.stringify({
        connector_contract: 1,
        codec: 1,
        encoding: 'gzip+base64',
        semantic_identity: journal.connector_semantic_identity,
        decoded_bytes: bytes.length,
        sha256: sha256(bytes),
        payload: gzipSync(bytes).toString('base64'),
      });
      const plan = { request: { seed: 1 } };
      const task = {
        domain: 'lyrics',
        brief: 'fixture',
        plan: { args: plan.request, result: plan, sha256: sha256(JSON.stringify(plan)) },
      };
      const pending = {
        history: [{ role: 'model', parts: [{ text: 'pending' }] }],
        sig: 'checkpoint',
        workspace: null,
        task,
        reply: '',
        stopped: 'MAX_TURN_MS',
        lyric: {
          resumable: true,
          uncertain_proposal: false,
          run_id: 'run_' + '4'.repeat(64),
          checkpoint: wire,
          draft: initial,
          replay_draft: initial,
          final_draft: initial,
          decl: journal.connector_declarations,
        },
        tools: [
          {
            name: 'lyric_revise',
            writer: 'kitchen',
            status: 'interrupted',
            exit_code: 4,
            journal_id: journal.journal_id,
            final_draft: initial,
            verified_outcomes: [],
            verified_outcomes_error: null,
            verified_outcomes_draft_sha256: sha256(JSON.stringify(initial)),
          },
        ],
      };
      const after = structuredClone(row);
      after.history = [{ role: 'model', parts: [{ text: 'final' }] }];
      after.sig = 'continued';
      after.task = task;
      after.completion.task_sha256 = sha256(JSON.stringify(task));
      const native = { ...journal };
      delete native.connector_declarations;
      delete native.connector_semantic_identity;
      const outcome = {
        outcome_id: '5'.repeat(64),
        kind: 'propose',
        proposal_index: 0,
        question_sha256: journal.proposals[0].question_sha256,
        round: 1,
        attempt: 0,
        members: [1],
        accepted: true,
        applied: true,
        before_draft_sha256: sha256(JSON.stringify(initial)),
        after_draft_sha256: sha256(JSON.stringify(['final'])),
        applied_draft_sha256: sha256(JSON.stringify(['final'])),
      };
      Object.assign(after.tools[1], {
        writer: 'kitchen',
        status: 'finished_clean',
        journal_id: journal.journal_id,
        // A process cache capability can rotate; the persisted journal cannot.
        run_id: 'run_' + '6'.repeat(64),
        final_draft: ['final'],
        verified_outcomes: [outcome],
        verified_outcomes_error: null,
        verified_outcomes_draft_sha256: outcome.after_draft_sha256,
        resume_proof: {
          version: 1,
          journal_id: journal.journal_id,
          checkpoint_loaded: true,
          input_checkpoint_sha256: sha256(JSON.stringify(native) + '\n'),
          wire_checkpoint_sha256: sha256(wire),
          input_draft_sha256: sha256(JSON.stringify(initial)),
          accepted_draft_sha256_at_start: sha256(JSON.stringify(initial)),
          applied_outcome_ids_at_start: [],
          completed_proposals_at_start: 1,
          completed_proposals_replayed: 1,
          new_proposer_dispatches: 0,
          completed_proposal_redispatches: 0,
          replay_prefix_consumed: true,
        },
        resume_proof_error: null,
      });
      return { pending, after, journal };
    }
    const { pending: checkpoint, after: next } = wallFixture();
    const attempts = [
      { event: 'identity_checked', request_id: 'wall', build },
      { event: 'identity_checked', request_id: 'next', build },
      {
        event: 'response_received',
        request_id: 'wall',
        turn: 0,
        response: { status: 200, payload: checkpoint, build },
      },
      {
        event: 'request_started',
        request_id: 'next',
        turn: 1,
        body: { continuation_id: 'wall' },
      },
      {
        event: 'response_received',
        request_id: 'next',
        turn: 1,
        response: { status: 200, payload: next, build },
      },
    ];
    writeFileSync(join(wall, 'song0.attempts.jsonl'), attempts.map(JSON.stringify).join('\n'));
    assert.equal(qualifyBattery({ songs, wall }).qualified, true);
    const kitchenRow = structuredClone(row);
    kitchenRow.tools[1] = { ...next.tools[1], ...completion };
    save(songs, 'song0.jsonl', kitchenRow);
    assert.equal(qualifyBattery({ songs, wall }).accepted_repairs, 1);
    writeFileSync(
      join(songs, 'song0.jsonl'),
      [kitchenRow, kitchenRow].map(JSON.stringify).join('\n')
    );
    assert.equal(
      qualifyBattery({ songs, wall }).accepted_repairs,
      1,
      'replayed outcome counted once'
    );
    for (const outcomes of [null, undefined]) {
      save(songs, 'song0.jsonl', {
        ...kitchenRow,
        tools: [
          kitchenRow.tools[0],
          {
            ...kitchenRow.tools[1],
            verified_outcomes: outcomes,
          },
        ],
      });
      assert.throws(() => qualifyBattery({ songs, wall }), /evidence is unavailable/);
    }
    save(songs, 'song0.jsonl', row);
    // Two mutually matching responses from another build cannot be spliced
    // into a manifest for the intended deployment.
    const spliced = structuredClone(attempts);
    for (const event of spliced) {
      if (event.build) event.build.source_sha256 = '0'.repeat(64);
      if (event.response?.build) event.response.build.source_sha256 = '0'.repeat(64);
    }
    writeFileSync(join(wall, 'song0.attempts.jsonl'), spliced.map(JSON.stringify).join('\n'));
    assert.throws(() => qualifyBattery({ songs, wall }), /no exact signed continuation/);
    writeFileSync(join(wall, 'song0.attempts.jsonl'), attempts.map(JSON.stringify).join('\n'));

    save(songs, 'summary.json', {
      expected: true,
      expect: 'finished',
      songs: [{ ...song, cycles: [] }],
    });
    assert.throws(() => qualifyBattery({ songs, wall }), /mismatched repair counts/);
    save(songs, 'summary.json', { expected: true, expect: 'finished', songs: [song] });
    save(songs, 'song0.jsonl', { ...row, reply: 'altered' });
    assert.throws(() => qualifyBattery({ songs, wall }), /no matching final delivery/);
    save(songs, 'song0.jsonl', row);
    save(wall, 'run.json', {
      ...manifest,
      live_build: { ...build, config_sha256: 'd'.repeat(64) },
    });
    assert.throws(() => qualifyBattery({ songs, wall }), /same implementation and configuration/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

// Complete comparison evidence is separate from candidate-image CI.
test('release qualification refuses an absent, incomplete or duplicate capacity matrix', async () => {
  const { QUALIFICATION_JOBS } = await import('../scripts/verify_ci.mjs');
  const name = 'qualification-capacity-matrix';
  assert(QUALIFICATION_JOBS.includes(name));
  assert(!REQUIRED_JOBS.includes('capacity-matrix-result'));
  const qualificationRun = { ...run, event: 'workflow_dispatch' };
  const qualificationJobs = QUALIFICATION_JOBS.map((name) => ({
    name,
    status: 'completed',
    conclusion: 'success',
  }));
  const options = { repository, sha, qualification: true };
  assert.equal(validateCI(qualificationRun, qualificationJobs, options).run_id, run.id);
  const withoutMatrix = qualificationJobs.filter((job) => job.name !== name);
  // A successful matrix in CI is not the matrix in this qualification attempt.
  assert.throws(
    () =>
      validateCI(
        qualificationRun,
        [
          ...withoutMatrix,
          ...jobs,
          { name: 'capacity-matrix-result', status: 'completed', conclusion: 'success' },
        ],
        options
      ),
    /qualification-capacity-matrix/
  );
  for (const conclusion of ['skipped', 'cancelled', 'failure', 'timed_out', 'neutral', null]) {
    assert.throws(
      () =>
        validateCI(
          qualificationRun,
          [...withoutMatrix, { name, status: 'completed', conclusion }],
          options
        ),
      /qualification-capacity-matrix/
    );
  }
  for (const status of ['queued', 'in_progress']) {
    assert.throws(() =>
      validateCI(
        qualificationRun,
        [...withoutMatrix, { name, status, conclusion: 'success' }],
        options
      )
    );
  }
  assert.throws(() =>
    validateCI(
      qualificationRun,
      [...qualificationJobs, { name, status: 'completed', conclusion: 'success' }],
      options
    )
  );
});

test('production qualification requires each actual job in the exact trusted manual attempt', async () => {
  const { QUALIFICATION_JOBS } = await import('../scripts/verify_ci.mjs');
  const qualificationRun = { ...run, event: 'workflow_dispatch' };
  const qualificationJobs = QUALIFICATION_JOBS.map((name) => ({
    name,
    status: 'completed',
    conclusion: 'success',
  }));
  assert.equal(
    validateCI(qualificationRun, qualificationJobs, { repository, sha, qualification: true })
      .run_attempt,
    2
  );
  for (const name of QUALIFICATION_JOBS)
    assert.throws(() =>
      validateCI(
        qualificationRun,
        qualificationJobs.filter((j) => j.name !== name),
        { repository, sha, qualification: true }
      )
    );
  assert.throws(() => validateCI(run, qualificationJobs, { repository, sha, qualification: true }));
  const urls = [];
  await verifyCI(sha, {
    repository,
    token: 'fixture',
    qualification: true,
    fetchImpl: async (url) => {
      urls.push(url);
      return {
        ok: true,
        json: async () =>
          url.includes('/runs?')
            ? { workflow_runs: [qualificationRun] }
            : { jobs: qualificationJobs, total_count: qualificationJobs.length },
      };
    },
  });
  assert.match(urls[0], /production-qualification.yml/);
  assert.match(urls[1], /attempts\/2\/jobs/);
});

test('a SCHEDULED qualification is trusted exactly as a dispatched one is', async () => {
  // The nightly schedule (2026-09-16) emits `event: schedule`. Before that day
  // both the run lookup and the acceptance demanded `workflow_dispatch`, so a
  // scheduled qualification would have been reported ABSENT and every nightly
  // deploy would have stood down on evidence that existed -- M-287's shape.
  // This check fails on that code in BOTH halves, which is why it is two
  // assertions against one fixture and not one.
  const { validateCI, verifyCI, QUALIFICATION_JOBS, QUALIFICATION_EVENTS } =
    await import('../scripts/verify_ci.mjs');
  assert.deepEqual(QUALIFICATION_EVENTS, ['workflow_dispatch', 'schedule']);
  const scheduled = { ...run, event: 'schedule' };
  const jobs = QUALIFICATION_JOBS.map((name) => ({
    name,
    status: 'completed',
    conclusion: 'success',
  }));

  // (1) ACCEPTANCE: the scheduled run is a valid qualification.
  assert.equal(
    validateCI(scheduled, jobs, { repository, sha, qualification: true }).run_attempt,
    2
  );

  // (2) LOOKUP: the run query must not narrow to one event server-side, or the
  //     scheduled run never reaches the predicate above.
  const urls = [];
  const found = await verifyCI(sha, {
    repository,
    token: 'fixture',
    qualification: true,
    fetchImpl: async (url) => {
      urls.push(url);
      return {
        ok: true,
        json: async () =>
          url.includes('/runs?')
            ? { workflow_runs: [scheduled] }
            : { jobs, total_count: jobs.length },
      };
    },
  });
  assert.equal(found.run_id, run.id);
  assert.match(urls[0], /production-qualification\.yml/);
  assert.doesNotMatch(urls[0], /event=/);

  // AND THE NARROWING IS NOT SIMPLY GONE: a push run is still not a
  // qualification, so dropping the URL filter did not drop the requirement.
  assert.throws(() =>
    validateCI({ ...run, event: 'push' }, jobs, { repository, sha, qualification: true })
  );
});

test('an absent qualification is a stand-down with CI evidence kept; a failed one is still a failure', async () => {
  const { productionEvidence, QUALIFICATION_ABSENT } = await import('../scripts/verify_ci.mjs');
  const ciJobs = REQUIRED_JOBS.map((name) => ({
    name,
    status: 'completed',
    conclusion: 'success',
  }));
  const fetchFor = (qualificationRuns) => async (url) => ({
    ok: true,
    json: async () =>
      url.includes('/runs?')
        ? { workflow_runs: url.includes('production-qualification') ? qualificationRuns : [run] }
        : { jobs: ciJobs, total_count: ciJobs.length },
  });
  const absent = await productionEvidence(sha, {
    repository,
    token: 'fixture',
    fetchImpl: fetchFor([]),
  });
  assert.equal(absent.run_id, run.id);
  assert.equal(absent.qualification, null);
  assert.equal(absent.stand_down, QUALIFICATION_ABSENT);
  // Exists and did not succeed: red, never a stand-down.
  await assert.rejects(
    productionEvidence(sha, {
      repository,
      token: 'fixture',
      fetchImpl: fetchFor([{ ...run, event: 'workflow_dispatch', conclusion: 'failure' }]),
    }),
    /has not succeeded|did not complete/
  );
  // And CI missing is never masked by the qualification question.
  await assert.rejects(
    productionEvidence(sha, {
      repository,
      token: 'fixture',
      fetchImpl: async (url) => ({
        ok: true,
        json: async () => (url.includes('/runs?') ? { workflow_runs: [] } : { jobs: [] }),
      }),
    }),
    /No trusted main push CI run/
  );
});

// A RUNNING QUALIFICATION IS NEITHER EVIDENCE NOR A DEFECT, AND IT IS NOT THE
// NEWEST THING AT THE SHA THAT DECIDES -- 2026-09-18. Three deploy runs on main
// at `fae14b1b` are this section's whole population, and each names a different
// half of the same defect: 175 red because the only qualification at the SHA was
// still running, 176 red on run 24's SUCCESS because the newer nightly run 25
// was in flight and outranked it by id, 177 skipped because the workflow's own
// `if` had never been told about `schedule`. Two qualifications at one SHA is
// now the ordinary case, so none of this is a corner.
test('an in-flight qualification stands down, and never masks a completed one', async () => {
  const { productionEvidence, QUALIFICATION_JOBS, QUALIFICATION_ABSENT, QUALIFICATION_PENDING } =
    await import('../scripts/verify_ci.mjs');
  const ciJobs = REQUIRED_JOBS.map((name) => ({
    name,
    status: 'completed',
    conclusion: 'success',
  }));
  const qualJobs = QUALIFICATION_JOBS.map((name) => ({
    name,
    status: 'completed',
    conclusion: 'success',
  }));
  const done = {
    ...run,
    id: 20,
    event: 'workflow_dispatch',
    status: 'completed',
    conclusion: 'success',
  };
  const running = { ...run, id: 21, event: 'schedule', status: 'in_progress', conclusion: null };
  const failed = { ...done, id: 22, conclusion: 'failure' };
  // The jobs endpoint is keyed on the run id in the URL, so each fixture run
  // answers with its own inventory and the CI half stays the CI half.
  const fetchFor = (qualificationRuns) => async (url) => ({
    ok: true,
    json: async () =>
      url.includes('/runs?')
        ? { workflow_runs: url.includes('production-qualification') ? qualificationRuns : [run] }
        : url.includes(`/runs/${run.id}/`)
          ? { jobs: ciJobs, total_count: ciJobs.length }
          : { jobs: qualJobs, total_count: qualJobs.length },
  });
  const evidence = (runs) =>
    productionEvidence(sha, { repository, token: 'fixture', fetchImpl: fetchFor(runs) });

  // 1. RUNNING AND NOTHING ELSE: a stand-down, and NOT the absent one. The two
  //    reasons ask different things of whoever reads the deploy summary.
  const pending = await evidence([running]);
  assert.equal(pending.qualification, null);
  assert.equal(pending.stand_down, QUALIFICATION_PENDING);
  assert.notEqual(QUALIFICATION_PENDING, QUALIFICATION_ABSENT);
  assert.equal(pending.run_id, run.id); // CI's half is kept either way

  // 2. THE DEFECT ITSELF: a completed success beside a newer in-flight run is
  //    the evidence. Under the pre-2026-09-18 selection this threw.
  const both = await evidence([done, running]);
  assert.equal(both.stand_down, undefined);
  assert.equal(both.qualification.run_id, done.id);

  // 3. AND THE NARROWING IS COMPLETENESS, NOT SUCCESS. A completed FAILURE at
  //    the same SHA still wins the selection and is still red -- selecting the
  //    newest SUCCESSFUL run would promote evidence selectively, which is the
  //    weakening this repair is not.
  await assert.rejects(evidence([done, failed]), /has not succeeded/);
  await assert.rejects(evidence([done, failed, running]), /has not succeeded/);

  // 4. THE ORDER OF THE PAGE DECIDES NOTHING.
  assert.equal((await evidence([running, done])).qualification.run_id, done.id);

  // 5. AND A SCHEDULED QUALIFICATION IS EVIDENCE ONCE IT COMPLETES -- the half
  //    the deploy workflow's own `if` was refusing.
  const scheduled = await evidence([{ ...running, status: 'completed', conclusion: 'success' }]);
  assert.equal(scheduled.stand_down, undefined);
  assert.equal(scheduled.qualification.run_id, running.id);
});

// DOCTRINE 1 AT A SEAM NO IMPORT CAN CROSS. A workflow `if` cannot read a
// JavaScript constant, so `QUALIFICATION_EVENTS` is copied into
// `deploy-connector.yml` by hand -- and that copy went stale the day the
// nightly schedule landed, skipping the deploy on the first scheduled
// qualification that ever succeeded. The copy cannot be removed; this is the
// check that it agrees.
test('the deploy workflow trusts exactly the declared qualification events', async () => {
  const { QUALIFICATION_EVENTS } = await import('../scripts/verify_ci.mjs');
  const yml = readFileSync(
    join(import.meta.dirname, '..', '.github', 'workflows', 'deploy-connector.yml'),
    'utf8'
  );
  const expression = yml.match(/^ {4}if: >-\n((?: {6}.*\n)+)/m)?.[1];
  assert(expression, 'the deploy job must declare an `if` guard');
  const arm = expression.slice(expression.indexOf("'Production qualification'"));
  assert(arm.length, 'the guard must name the Production qualification producer');
  const named = [...arm.matchAll(/workflow_run\.event == '([a-z_]+)'/g)].map((m) => m[1]);
  assert.deepEqual([...named].sort(), [...QUALIFICATION_EVENTS].sort());
  // The CI producer's own trust condition is a different question and must not
  // have been folded in by this check reading too far.
  const ciArm = expression.slice(0, expression.indexOf("'Production qualification'"));
  assert.match(ciArm, /workflow_run\.event == 'push'/);
});

test('qualification artifact cannot cross source, attempt or incomplete component boundaries', async () => {
  const { COMPONENTS, expectedCommand, validateQualification } =
    await import('../scripts/verify_qualification.mjs');
  // The aggregate names only what every job shares; each receipt carries its
  // runner's full identity, whose inputs_sha256 may differ between jobs.
  const identity = {
    commit: sha,
    source_sha256: 'b'.repeat(64),
    portable_inputs_sha256: 'e'.repeat(64),
  };
  const runner = { ...identity, inputs_sha256: 'c'.repeat(64) };
  const receipt = {
    version: 1,
    scope: 'complete-maintained-mutation-and-calibration-comparisons',
    completed: true,
    identity,
    repository,
    run_id: 21,
    run_attempt: 2,
    components: [...COMPONENTS],
    mutation_inventory: ['M1', 'M4', 'M5', 'M9', 'M11'],
    receipts: COMPONENTS.map((component) => ({
      component,
      // READ, NOT RESTATED. This fixture used to spell the command table out
      // a fourth time -- after production_qualification.py, verify_
      // qualification.mjs and the workflow matrix -- with `/4` hard-coded in
      // it. Moving the shard count to 8 left this copy behind and the suite
      // went red on a table that was correct everywhere it is USED. A fixture
      // that restates the thing under test is not an independent check of it;
      // it is a fourth place to forget (doctrine 1).
      command: expectedCommand(component),
      inventory: ['M1', 'M4', 'M5', 'M9', 'M11'],
      status: 'completed',
      exit_code: 0,
      identity: runner,
      identity_after: runner,
      repository,
      run_id: 21,
      run_attempt: 2,
    })),
  };
  const manifest = {
    commit: sha,
    repository_source_sha256: identity.source_sha256,
    build: { source_sha256: 'd'.repeat(64) },
  };
  const verified = { commit: sha, qualification: { run_id: 21, run_attempt: 2, commit: sha } };
  assert(validateQualification(receipt, manifest, verified, repository));
  // Two runner image releases in one matrix (2026-10-20..22): a job whose full
  // inputs fingerprint differs, with the same portable one, still qualifies.
  const mixed = structuredClone(receipt);
  mixed.receipts[3].identity = mixed.receipts[3].identity_after = {
    ...runner,
    inputs_sha256: 'f'.repeat(64),
  };
  assert(validateQualification(mixed, manifest, verified, repository));
  for (const change of [
    (r) =>
      (r.receipts[2].identity = r.receipts[2].identity_after =
        { ...runner, portable_inputs_sha256: 'd'.repeat(64) }),
    (r) => (r.receipts[2].identity_after = { ...runner, inputs_sha256: 'd'.repeat(64) }),
    (r) => delete r.receipts[1].identity.inputs_sha256,
    (r) => delete r.identity.portable_inputs_sha256,
    (r) => r.receipts.pop(),
    (r) => (r.receipts[0].exit_code = 124),
    (r) => (r.run_attempt = 1),
    (r) => r.components.pop(),
    // BY NAME, NOT BY INDEX: `receipts[4]` was `song` at seven components and
    // is `mutation-5` at eleven. ~~The case being planted is a REDUCED
    // CALIBRATION SCOPE, so it has to land on a calibration component.~~
    // REPINNED 2026-11-29: the calibration components were deleted with the
    // scripts they ran (the owner's ruling of 2026-11-22), so no receipt is
    // `song`. The case kept is the one it planted: a receipt whose command
    // carries an argument its component's expected command does not.
    (r) => r.receipts.find((x) => x.component === 'mutation-5').command.push('--dry-run'),
    (r) => (r.identity.source_sha256 = 'd'.repeat(64)),
    (r) => (r.completed = false),
  ]) {
    const bad = structuredClone(receipt);
    change(bad);
    assert.throws(() => validateQualification(bad, manifest, verified, repository));
  }
});

test('qualification image reuse binds source, commit, repository and CI attempt', async () => {
  const { admitImage, checkPulledImage } = await import('../scripts/qualification_image.mjs');
  const source = 'b'.repeat(64);
  const options = {
    sha,
    repository: 'ghcr.io/owner/repo/lyrics',
    releaseId: '1:12:2:lyrics-image',
    source,
  };
  const manifest = {
    version: 1,
    commit: sha,
    repository: options.repository,
    repository_source_sha256: source,
    image_id: `sha256:${'c'.repeat(64)}`,
    digest: `sha256:${'d'.repeat(64)}`,
    build: {
      commit: sha,
      release_id: options.releaseId,
      source_sha256: 'e'.repeat(64),
      assets_sha256: 'f'.repeat(64),
      asset_manifest_sha256: '1'.repeat(64),
      node: 'v22.23.4',
      python: '3.11.2',
      nltk: '3.9.1',
    },
  };
  assert.equal(admitImage(manifest, options), `${options.repository}@${manifest.digest}`);
  const digests = [`${options.repository}@${manifest.digest}`];
  assert.equal(
    checkPulledImage(manifest, manifest.image_id, manifest.build, digests),
    manifest.image_id
  );
  const classicId = `sha256:${'2'.repeat(64)}`;
  assert.equal(checkPulledImage(manifest, classicId, manifest.build, digests), classicId);
  assert.throws(() => admitImage(manifest, { ...options, releaseId: undefined }));
  for (const change of [
    (m) => {
      m.commit = '2'.repeat(40);
    },
    (m) => {
      m.build.commit = '2'.repeat(40);
    },
    (m) => {
      m.repository = 'ghcr.io/fork/repo/lyrics';
    },
    (m) => {
      m.repository_source_sha256 = '2'.repeat(64);
    },
    (m) => {
      m.build.release_id = '1:12:1:lyrics-image';
    },
    (m) => {
      m.digest = 'latest';
    },
    (m) => {
      delete m.image_id;
    },
  ]) {
    const bad = structuredClone(manifest);
    change(bad);
    assert.throws(() => admitImage(bad, options));
  }
  assert.throws(() => checkPulledImage(manifest, manifest.image_id, manifest.build, []));
  assert.throws(() =>
    checkPulledImage(manifest, manifest.image_id, manifest.build, [
      `${options.repository}@sha256:${'3'.repeat(64)}`,
    ])
  );
  for (const field of Object.keys(manifest.build)) {
    assert.throws(() =>
      checkPulledImage(
        manifest,
        manifest.image_id,
        { ...manifest.build, [field]: 'changed' },
        digests
      )
    );
  }
});

test('qualification image selection without trusted evidence leaves the rebuild path selected', () => {
  const dir = mkdtempSync(join(tmpdir(), 'qualification-image-'));
  try {
    const output = join(dir, 'outputs');
    writeFileSync(output, '');
    const result = spawnSync(process.execPath, ['scripts/qualification_image.mjs', 'select'], {
      cwd: join(import.meta.dirname, '..'),
      encoding: 'utf8',
      env: { ...process.env, GH_TOKEN: '', GITHUB_OUTPUT: output },
    });
    assert.equal(result.status, 0, result.stderr);
    assert.equal(readFileSync(output, 'utf8'), '');
    assert.match(result.stdout, /rebuild required/);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('qualification image CLI verifies checkout source and inspected immutable image', async () => {
  const { runtimeSourceFingerprint } = await import('./build_identity.js');
  const dir = mkdtempSync(join(tmpdir(), 'qualification-cli-'));
  try {
    const manifest = {
      version: 1,
      commit: sha,
      repository: 'ghcr.io/owner/repo/lyrics',
      repository_source_sha256: runtimeSourceFingerprint(),
      image_id: `sha256:${'c'.repeat(64)}`,
      digest: `sha256:${'d'.repeat(64)}`,
      build: {
        commit: sha,
        release_id: '1:12:2:lyrics-image',
        source_sha256: 'e'.repeat(64),
        assets_sha256: 'f'.repeat(64),
        asset_manifest_sha256: '1'.repeat(64),
        node: 'v22.23.4',
        python: '3.11.2',
        nltk: '3.9.1',
      },
    };
    const file = join(dir, 'manifest.json'),
      output = join(dir, 'output'),
      calls = join(dir, 'calls');
    const localId = `sha256:${'2'.repeat(64)}`;
    const reference = `${manifest.repository}@${manifest.digest}`;
    const info = [{ Id: localId, RepoDigests: [reference] }];
    const docker = join(dir, 'docker');
    writeFileSync(
      docker,
      `#!${process.execPath}\nconst fs = require('node:fs');\nconst args = process.argv.slice(2);\nfs.appendFileSync(${JSON.stringify(calls)}, JSON.stringify(args) + '\\n');\nconsole.log(JSON.stringify(args[0] === 'image' ? ${JSON.stringify(info)} : JSON.parse(fs.readFileSync(${JSON.stringify(join(dir, 'build.json'))}, 'utf8'))));\n`,
      { mode: 0o700 }
    );
    const env = {
      ...process.env,
      GITHUB_SHA: sha,
      IMAGE_REPOSITORY: manifest.repository,
      VERIFIED_RELEASE_ID: manifest.build.release_id,
      GITHUB_OUTPUT: output,
      PATH: `${dir}:${process.env.PATH}`,
    };
    const invoke = (verb) => {
      writeFileSync(file, JSON.stringify(manifest));
      writeFileSync(output, '');
      return spawnSync(process.execPath, ['scripts/qualification_image.mjs', verb, file], {
        cwd: join(import.meta.dirname, '..'),
        encoding: 'utf8',
        env,
      });
    };
    let result = invoke('admit');
    assert.equal(result.status, 0, result.stderr);
    assert.equal(readFileSync(output, 'utf8'), `reference=${reference}\n`);
    manifest.repository_source_sha256 = '0'.repeat(64);
    result = invoke('admit');
    assert.notEqual(result.status, 0);
    assert.equal(readFileSync(output, 'utf8'), '');
    manifest.repository_source_sha256 = runtimeSourceFingerprint();
    writeFileSync(join(dir, 'build.json'), JSON.stringify(manifest.build));
    result = invoke('inspect');
    assert.equal(result.status, 0, result.stderr);
    assert.equal(readFileSync(output, 'utf8'), `image_id=${localId}\n`);
    const commands = readFileSync(calls, 'utf8').trim().split('\n').map(JSON.parse);
    assert.deepEqual(commands[0], ['image', 'inspect', reference]);
    assert.deepEqual(commands[1].slice(0, 5), [
      'run',
      '--rm',
      '--network=none',
      '--entrypoint=node',
      localId,
    ]);
    writeFileSync(
      join(dir, 'build.json'),
      JSON.stringify({ ...manifest.build, release_id: 'stale' })
    );
    result = invoke('inspect');
    assert.notEqual(result.status, 0);
    assert.equal(readFileSync(output, 'utf8'), '');
    const { checkPulledImage } = await import('../scripts/qualification_image.mjs');
    assert.throws(() => checkPulledImage(manifest, 'latest', manifest.build, [reference]));
    assert.throws(() =>
      checkPulledImage(manifest, localId, manifest.build, [
        `ghcr.io/fork/repo/lyrics@${manifest.digest}`,
      ])
    );
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('qualification select CLI binds the successful CI run and attempt to the release identity', async () => {
  const { createServer } = await import('node:http');
  const { spawn } = await import('node:child_process');
  // REPINNED 2026-11-27: ~~jobs?per_page=100&page=1~~. The lookup asks for the
  // job list `JOBS_PER_PAGE` at a time since that day (30; the site publish
  // failed twice on a job list asked for 100 at a time).
  const { JOBS_PER_PAGE } = await import('../scripts/verify_ci.mjs');
  const requests = [];
  const server = createServer((req, res) => {
    requests.push(req.url);
    res.setHeader('content-type', 'application/json');
    if (req.url.includes('/workflows/ci.yml/runs?'))
      res.end(JSON.stringify({ workflow_runs: [run] }));
    else if (
      req.url ===
      `/repos/owner/repo/actions/runs/12/attempts/2/jobs?per_page=${JOBS_PER_PAGE}&page=1`
    )
      res.end(JSON.stringify({ jobs, total_count: jobs.length }));
    else {
      res.statusCode = 404;
      res.end('{}');
    }
  });
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const dir = mkdtempSync(join(tmpdir(), 'qualification-select-'));
  try {
    const output = join(dir, 'output');
    const child = spawn(process.execPath, ['scripts/qualification_image.mjs', 'select'], {
      cwd: join(import.meta.dirname, '..'),
      env: {
        ...process.env,
        GH_TOKEN: 'fixture-token',
        GITHUB_SHA: sha,
        GITHUB_REPOSITORY: repository,
        GITHUB_REPOSITORY_ID: '1',
        GITHUB_OUTPUT: output,
        GITHUB_API_URL: `http://127.0.0.1:${server.address().port}`,
      },
    });
    let stderr = '';
    child.stdout.resume();
    child.stderr.on('data', (chunk) => {
      stderr += chunk;
    });
    const code = await new Promise((resolve, reject) => {
      child.on('error', reject);
      child.on('close', resolve);
    });
    assert.equal(code, 0, stderr);
    assert.equal(readFileSync(output, 'utf8'), 'run_id=12\nrelease_id=1:12:2:lyrics-image\n');
    assert.equal(requests.length, 2);
    assert.match(requests[0], new RegExp(`head_sha=${sha}&event=push&branch=main`));
  } finally {
    await new Promise((resolve) => server.close(resolve));
    rmSync(dir, { recursive: true, force: true });
  }
});

test('qualification workflow authorizes private image pulls and keeps reuse fail closed', () => {
  const workflow = readFileSync(
    join(import.meta.dirname, '..', '.github/workflows/capacity-matrix.yml'),
    'utf8'
  );
  const caller = readFileSync(
    join(import.meta.dirname, '..', '.github/workflows/production-qualification.yml'),
    'utf8'
  );
  const shard = workflow.split(/^ {2}shard:\n/m)[1]?.split(/^ {2}[\w-]+:/m)[0];
  assert(shard, 'capacity matrix shard job exists');
  const call = caller.match(/^ {2}capacity-matrix:\n[\s\S]*?(?=^ {2}[\w-]+:)/m)[0];
  assert.match(shard, /permissions:\n {6}contents: read\n {6}actions: read\n {6}packages: read/);
  assert.match(call, /permissions:\n {6}contents: read\n {6}actions: read\n {6}packages: read/);
  const pull = shard.match(/ {6}- name: Pull and verify[\s\S]*?(?= {6}- name:)/)[0];
  assert.match(pull, /if: needs.image-source.outputs.run_id != ''/);
  assert.match(pull, /GH_TOKEN: \$\{\{ github.token \}\}/);
  assert(pull.indexOf('docker login ghcr.io') < pull.indexOf('docker pull'));
  assert.match(pull, /--password-stdin/);
  assert.match(pull, /set -euo pipefail/);
  assert.match(pull, /qualification_image.mjs inspect/);
  assert.doesNotMatch(shard, /continue-on-error/);
  assert.match(
    shard,
    /Build the tested lyrics runtime for this shard\n {8}if: needs.image-source.outputs.run_id == ''/
  );
});
