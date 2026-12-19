// Test fixture (stage 3, "state it or say draw"): a new-song sweep's
// arguments with every STATEABLE thing stated. What the call states stays as
// it is. A missing form stays missing: a new song's form is a catalog form,
// and leaving out both form fields is the statement that the sweep chooses
// one (#902; a legacy `form` is CREATION_FORM). Every other missing row is
// drawn. Nothing here is a hand-picked value: the rest is `draw`.
import { execFileSync } from 'node:child_process';
import {
  FORM_ROWS,
  nextSweepStart,
  drawList,
  recordCreation,
  statementsOf,
  withPlanLineage,
  withSessionOutcome,
  withSweepNext,
} from './lyric_workflow.js';

const roster = (functions) =>
  functions == null
    ? null
    : String(functions)
        .split(',')
        .map((f) => f.trim())
        .filter(Boolean);

// -> the FORM_ROWS rows a call with these `lines` and `functions` can plan.
// For a saved legacy job, or a raw call at the compatibility boundary.
export function formsFor(args = {}) {
  const fns = roster(args.functions);
  return FORM_ROWS.filter(
    (r) =>
      (args.lines == null || r.min_lines <= args.lines) &&
      (!fns || r.requires.every((f) => fns.includes(f)))
  );
}

// A test that stands in for a completed sweep, not a lost/corrupt result,
// returns the same complete empty-window shape as an actual dispatch.
export function completeEmptySweep(task, args) {
  const { seed_from, count } = args;
  if (!Number.isInteger(seed_from) || !Number.isInteger(count) || count < 1)
    throw new Error('A completed sweep fixture needs the effective interval');
  const v = {
    exit_code: 2,
    sweep_outcome: 'no seed kept',
    swept: count,
    planned: count,
    planner_refused: 0,
    accepted_count: 0,
    accepted_shown: [],
    accepted_truncated: false,
    window: { seed_from, count, next_seed_from: nextSweepStart(seed_from + count) },
  };
  return withSessionOutcome(
    task,
    'lyric_sweep',
    { content: [{ type: 'text', text: JSON.stringify(v) }] },
    null,
    args
  );
}

export function stated(args = {}) {
  const out = { ...args };
  const drawn = statementsOf(args)
    .missing.filter((r) => r.draw)
    .map((r) => r.field);
  if (drawn.length) out.draw = drawList([...(args.draw || []), ...drawn]);
  return out;
}

// The statement a sweep made before #902: a missing form is a FORM_ROWS row
// the call can plan, picked by `seed` among those, and the rest is drawn.
// Only for a saved legacy job (legacySweep) or the raw engine.
export function legacyStated(args = {}, seed = 0) {
  const out = stated(args);
  if (args.form === undefined && args.catalog_form === undefined) {
    const forms = formsFor(args);
    out.form = forms[Math.abs(seed) % forms.length].form;
  }
  return out;
}

// A JOB SAVED BEFORE #902. A new-song session's sweep refuses the legacy
// `form` now (CREATION_FORM), and a session whose recorded sweep already holds
// one keeps planning, grading and revising under it. This runs that sweep on
// the raw engine, the compatibility boundary that keeps `form`, and records it
// on a new-song task as the SDK client recorded it then: the receipt, and the
// result as the session published it. `task` is the job's task so far (a
// copy is recorded on); a new one when absent.
// -> { task, args, result, verdict, published }.
const verdictIn = (result) =>
  (result?.content || [])
    .map((block) => {
      try {
        return JSON.parse(block.text);
      } catch {
        return null;
      }
    })
    .find((v) => Number.isInteger(v?.exit_code)) ?? null;
export async function legacySweep(args, task = { domain: 'lyrics', phase: 'create' }) {
  const { buildServer } = await import('./tools.js');
  const { Client } = await import('@modelcontextprotocol/sdk/client/index.js');
  const { InMemoryTransport } = await import('@modelcontextprotocol/sdk/inMemory.js');
  const server = buildServer({ task: { domain: 'lyrics' } });
  const [a, b] = InMemoryTransport.createLinkedPair();
  await server.connect(a);
  const client = new Client({ name: 'legacy-job', version: '1' }, { capabilities: {} });
  await client.connect(b);
  try {
    const result = await client.callTool({ name: 'lyric_sweep', arguments: structuredClone(args) });
    const verdict = verdictIn(result);
    const held = structuredClone(task);
    recordCreation(held, 'lyric_sweep', structuredClone(args), verdict, !!result.isError);
    const published = withSessionOutcome(
      held,
      'lyric_sweep',
      withPlanLineage(held, 'lyric_sweep', withSweepNext(held, 'lyric_sweep', result, null)),
      null,
      args
    );
    return { task: held, args, result, verdict, published };
  } finally {
    await client.close();
    await server.close();
  }
}

// THE FIRST SEED WHOSE PLAN HOLDS A PREMISE. A test that needs a plan of a
// given shape (a line's function, a redrawn seed) reads its seed off the
// planner instead of naming a seed the planner once drew: from `from` up, the
// raw engine plans `args` at each seed, and the first plan that `holds`
// accepts gives the seed. Running out fails and names the premise.
// -> the seed (an integer).
export async function firstPlannedSeed(args, holds, premise, { from = 0, limit = 400 } = {}) {
  const { buildServer } = await import('./tools.js');
  const { Client } = await import('@modelcontextprotocol/sdk/client/index.js');
  const { InMemoryTransport } = await import('@modelcontextprotocol/sdk/inMemory.js');
  const server = buildServer({ task: { domain: 'lyrics' } });
  const [a, b] = InMemoryTransport.createLinkedPair();
  await server.connect(a);
  const client = new Client({ name: 'premise-seed', version: '1' }, { capabilities: {} });
  await client.connect(b);
  try {
    for (let seed = from; seed < from + limit; seed++) {
      const result = await client.callTool({
        name: 'lyric_plan',
        arguments: { ...structuredClone(args), seed },
      });
      const verdict = verdictIn(result);
      if (verdict?.exit_code === 0 && verdict.plan && holds(verdict.plan)) return seed;
    }
  } finally {
    await client.close();
    await server.close();
  }
  throw new Error(`PREMISE: no seed in ${from}..${from + limit - 1} plans ${premise}`);
}

// THE FIRST SEEDS WHOSE PLAN IS REDRAWN, IN ONE PLANNER PROCESS (2026-12-08).
// `firstPlannedSeed` asks the connector seed by seed, and each `lyric_plan`
// starts a planner of its own: a scan of some fifty seeds took a session test
// past its two-minute limit on the hosted runners. This asks the planner the
// connector's `lyric_plan` runs (`make_plan(seed, form=..., lines=...)`) for
// every seed in one process. The caller still plans each seed through the
// connector and must find the redraw disclosed there.
// -> the first `n` seeds from `from` (integers) whose plan is redrawn.
export function firstRedrawnSeeds({ form, lines }, n, premise, { from = 0, limit = 400 } = {}) {
  const harness = new URL('../lyric-harness/', import.meta.url).pathname;
  const code = [
    'import json, sys',
    'from quality.plan import make_plan, PlanRefused',
    'form, lines, n, lo, hi = json.loads(sys.argv[1])',
    'found = []',
    'for seed in range(lo, hi):',
    '    try:',
    '        plan = make_plan(seed, form=form, lines=lines)',
    '    except PlanRefused:',
    '        continue',
    '    if plan["choices"].get("seed_redraw"):',
    '        found.append(seed)',
    '        if len(found) == n:',
    '            break',
    'print(json.dumps(found))',
  ].join('\n');
  const found = JSON.parse(
    execFileSync('python3', ['-c', code, JSON.stringify([form, lines, n, from, from + limit])], {
      cwd: harness,
      encoding: 'utf8',
    })
  );
  if (found.length < n)
    throw new Error(
      `PREMISE: ${found.length} of ${n} seeds in ${from}..${from + limit - 1} plan ${premise}`
    );
  return found;
}

// -> the SDK client's saved snapshot of that task (connectConnector `session`).
export async function legacySnapshot(task) {
  const { CONNECTOR_CONTRACT_VERSION } = await import('./contract_version.js');
  return {
    version: 1,
    connector_contract: CONNECTOR_CONTRACT_VERSION,
    task: structuredClone(task),
    continuation: null,
  };
}

// -> the id of a session in `sessions` holding that task, written into its
// store as WorkflowSessions.open writes a session. `base` is the session the
// job had so far (a copy is written); a fresh one when absent.
export async function legacySession(sessions, task, base = null) {
  const { INTEGRATION } = await import('./workflow_sessions.js');
  const { randomBytes } = await import('node:crypto');
  const session = base ? structuredClone(base) : sessions.fresh('lyrics');
  session.native.task = structuredClone(task);
  const id = randomBytes(32).toString('hex');
  sessions.store.begin(
    id,
    { request_id: id, integration: INTEGRATION, action: 'open' },
    sessions.build,
    { session }
  );
  sessions.store.complete(id, 200, { session, result: { content: [] } });
  return id;
}
