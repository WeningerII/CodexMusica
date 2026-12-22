// THE STATUS CENSUS (writer plan, stages 0 and 2). Every result a lyric tool
// can return says who acts next, as data: `outcome` is one of four kinds
// (lyric_workflow.js, outcomeOf). This file walks a list of CASES, not a list
// of labels: one row per kind of result, built as the verdict that result
// carries, with what its outcome must be. Every text in a row is a
// placeholder; no line of a song is used.
//
// Part 1 judges the verdict alone (the raw engine reads nothing else).
// Part 2 sends real calls through the raw engine and reads `outcome` off what
// comes back, so the field is known to be wired and not only derivable.
// Part 3 is a host that keeps receipts: the call it names is sent through its
// real gate. Part 4 is a session's receipt with no verdict (running,
// interrupted, retired, refused), read and followed through a real session
// server.
import assert from 'node:assert/strict';
import { test as nativeTest } from 'node:test';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js';
import { buildServer } from './tools.js';
import { createHash } from 'node:crypto';
import { cpSync, mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { drawBatch } from './corpus_lines.mjs';
import { SONG_IDLE_MS, SONG_SCOPE, songScopeOf } from './song_scope.js';
import { JobStore } from './job_store.js';
import { WorkflowSessions, executeNative, receiptOutcome, verdictOf } from './workflow_sessions.js';
import { buildWorkflowServer } from './workflow_tools.js';
import { requestContext, withExecutionContext } from './execution_context.js';
import { connectConnector } from './client.js';
import { continuationSemanticIdentity } from './state_codec.js';
import { LEXICON_MANIFEST } from './lexicon_basis.js';
import { _verdictInternals, MAX_WRITE_LINES, LYRIC_TOOL_SCHEMAS } from './lyric_tools.js';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import {
  completeEmptySweep,
  legacySession,
  legacyStated,
  legacySweep,
  stated,
} from './statement_fixture.mjs';
import { automaticFormCandidates, sweepCount } from './lyric_form.js';
import groupRegistry from '../scripts/ci_node_test_groups.js';
import {
  MAX_SWEEP_START,
  nextSweepStart,
  CREATION_FORM,
  DEFAULT_FORM,
  FORM_ROWS,
  OUTCOME_ACTORS,
  OUTCOME_KINDS,
  STATEABLE,
  catalogSelection,
  creationRefusal,
  noneKeptMeaning,
  outcomeOf,
  planShareBound,
  recordCreation,
  sessionOutcome,
  statementsOf,
  withOutcome,
  withSessionOutcome,
} from './lyric_workflow.js';

const groupedTests = groupRegistry.createRegistrar(nativeTest, 'mcp/test_status_census.mjs');
const test = groupedTests.test;

const RUN = { run_id: '<run>', run_revision: 3 };
// The Song Forms catalog's ids: a new song's form is one of them (#902).
const CATALOG_IDS = JSON.parse(
  readFileSync(new URL('../data/song-forms.json', import.meta.url), 'utf8')
).map((f) => f.id);
// A coverage record with one refused row. `row` decides whose choice it is:
// a row about words (a line, a word, a pair) or a row that is a declaration.
const coverage = (row) => ({
  scope: 'requested_layers',
  certified: false,
  obligations: [{ id: 'floor:draft', layer: 'floor', status: 'answered' }, row],
  refused_obligations: [row.id],
});
const WORD_ROW = { id: 'rhyme:1:2:0', layer: 'rhyme', status: 'refused' };
const DECLARED_ROW = {
  id: '<layer>:<declared>',
  layer: '<layer>',
  status: 'refused',
  code: '<CODE>',
};
const call = (tool, args = {}) => ({ tool, args });

// [what the result is, the tool, its verdict, the outcome it must carry]
const CASES_WINDOW = {
  seed_from: CATALOG_IDS.length,
  count: STATEABLE.length,
  next_seed_from: CATALOG_IDS.length + STATEABLE.length,
};
const emptyTally = (swept, planned = 0) => ({
  swept,
  planned,
  planner_refused: swept - planned,
  accepted_count: 0,
});
const CASES = [
  // ── lyric_sweep ──
  [
    'a sweep that accepted a seed',
    'lyric_sweep',
    { exit_code: 0, sweep_outcome: 'accepted', accepted_shown: [7] },
    { kind: 'next_call', by: 'writer', call: call('lyric_plan') },
  ],
  [
    'a sweep whose every seed the planner refused for the seed’s own draw',
    'lyric_sweep',
    {
      exit_code: 2,
      sweep_outcome: 'planner refused every seed',
      planner_refusals: [{ scope: 'seed', reason: '<reason>' }],
      ...emptyTally(CASES_WINDOW.count),
      window: CASES_WINDOW,
    },
    {
      kind: 'next_call',
      by: 'writer',
      call: call('lyric_sweep', { seed_from: CASES_WINDOW.next_seed_from }),
    },
  ],
  [
    'a sweep the planner refused for the request itself',
    'lyric_sweep',
    {
      exit_code: 2,
      sweep_outcome: 'planner refused every seed',
      planner_refusals: [{ scope: 'request', reason: '<reason>' }],
      ...emptyTally(CASES_WINDOW.count),
      window: CASES_WINDOW,
    },
    {
      kind: 'next_call',
      by: 'writer',
      call: call('lyric_sweep', { seed_from: CASES_WINDOW.next_seed_from }),
    },
  ],
  [
    'a sweep in which no planned seed held every predicate',
    'lyric_sweep',
    {
      exit_code: 2,
      sweep_outcome: 'no seed kept',
      ...emptyTally(CASES_WINDOW.count, CASES_WINDOW.count),
      window: CASES_WINDOW,
    },
    {
      kind: 'next_call',
      by: 'writer',
      call: call('lyric_sweep', { seed_from: CASES_WINDOW.next_seed_from }),
    },
  ],
  [
    'a sweep whose arguments were turned down',
    'lyric_sweep',
    { exit_code: 2, sweep_outcome: 'arguments refused', refusal: '<why>' },
    { kind: 'decision', by: 'writer', call: call('lyric_sweep') },
  ],
  // ── lyric_screen (the word-check) ──
  [
    'a word-check with no banned pair',
    'lyric_screen',
    { exit_code: 0, pairs: [] },
    { kind: 'next_call', by: 'writer', call: call('lyric_grade') },
  ],
  [
    'a word-check that names a banned pair',
    'lyric_screen',
    { exit_code: 3, pairs: [] },
    { kind: 'next_call', by: 'writer', call: call('lyric_grade') },
  ],
  [
    'a word-check that was refused',
    'lyric_screen',
    { exit_code: 2, refusal: '<why>' },
    { kind: 'decision', by: 'writer', call: call('lyric_screen') },
  ],
  // ── lyric_plan ──
  [
    'a plan',
    'lyric_plan',
    { exit_code: 0, next: '<sentence>', next_call: call('lyric_grade', { seed: 7 }) },
    { kind: 'next_call', by: 'writer', call: call('lyric_grade', { seed: 7 }) },
  ],
  [
    'a plan the planner refused',
    'lyric_plan',
    { exit_code: 2, refusal: '<why>' },
    { kind: 'unknown', by: 'writer', call: null },
  ],
  [
    'a plan refused for the request itself',
    'lyric_plan',
    { exit_code: 2, refusal: '<why>', plan_refusal: { version: 1, scope: 'request' } },
    { kind: 'decision', by: 'person', call: call('lyric_sweep') },
  ],
  [
    'a plan refused for what its seed drew',
    'lyric_plan',
    { exit_code: 2, refusal: '<why>', plan_refusal: { version: 1, scope: 'seed' } },
    { kind: 'next_call', by: 'writer', call: call('lyric_sweep') },
  ],
  [
    'a plan refused because a tool the planner reads gave no answer',
    'lyric_plan',
    { exit_code: 2, refusal: '<why>', plan_refusal: { version: 1, scope: 'repeat' } },
    { kind: 'next_call', by: 'writer', call: call('lyric_plan') },
  ],
  // ── lyric_grade ──
  [
    'a grade with nothing standing',
    'lyric_grade',
    { exit_code: 0, next: '<sentence>', next_call: call('lyric_revise', { seed: 7 }) },
    { kind: 'next_call', by: 'writer', call: call('lyric_revise', { seed: 7 }) },
  ],
  [
    'a grade with a flag standing',
    'lyric_grade',
    { exit_code: 3, next: '<sentence>', next_call: call('lyric_revise', { seed: 7 }) },
    { kind: 'next_call', by: 'writer', call: call('lyric_revise', { seed: 7 }) },
  ],
  [
    'a grade with a word that could not be judged',
    'lyric_grade',
    {
      exit_code: 2,
      measurement_status: 'graded',
      next: '<sentence>',
      coverage: coverage(WORD_ROW),
    },
    { kind: 'decision', by: 'writer', call: call('lyric_grade') },
  ],
  [
    'a grade with a flag standing and a word that could not be judged',
    'lyric_grade',
    {
      exit_code: 2,
      measurement_status: 'graded',
      flags: 1,
      next: '<sentence>',
      coverage: coverage(WORD_ROW),
    },
    { kind: 'decision', by: 'writer', call: call('lyric_grade') },
  ],
  [
    'a grade in which only a declaration could not be judged',
    'lyric_grade',
    {
      exit_code: 2,
      measurement_status: 'graded',
      next: '<sentence>',
      coverage: coverage(DECLARED_ROW),
    },
    { kind: 'decision', by: 'person', call: call('lyric_grade') },
  ],
  [
    'a grade that was refused with nothing measured',
    'lyric_grade',
    { exit_code: 2, measurement_status: 'refused', refusal: '<why>' },
    { kind: 'decision', by: 'writer', call: call('lyric_grade') },
  ],
  [
    'a grade in which the engine died',
    'lyric_grade',
    { exit_code: 1, stderr: '<trace>' },
    { kind: 'unknown', by: 'writer', call: null },
  ],
  // ── lyric_check (pasted lyrics) ──
  [
    'a check with nothing standing',
    'lyric_check',
    { exit_code: 0, findings_measured: true, certified: true },
    { kind: 'finished' },
  ],
  [
    'a check with a flag standing',
    'lyric_check',
    { exit_code: 3, next: '<sentence>', next_call: call('lyric_revise') },
    { kind: 'next_call', by: 'writer', call: call('lyric_revise') },
  ],
  [
    'a check with a word that could not be judged',
    'lyric_check',
    {
      exit_code: 2,
      measurement_status: 'graded',
      next: '<sentence>',
      coverage: coverage(WORD_ROW),
    },
    { kind: 'decision', by: 'writer', call: call('lyric_check') },
  ],
  [
    'a check that was refused',
    'lyric_check',
    { exit_code: 2, refusal: '<why>' },
    { kind: 'decision', by: 'writer', call: call('lyric_check') },
  ],
  // ── lyric_recover, lyric_verify ──
  [
    'pasted lyrics recovered whole',
    'lyric_recover',
    { exit_code: 0, lines: ['<line>'], mandate: {} },
    { kind: 'next_call', by: 'writer', call: call('lyric_check') },
  ],
  [
    'pasted lyrics recovered with a coordinate left to declare',
    'lyric_recover',
    { exit_code: 3, lines: ['<line>'], refusals: [{}] },
    { kind: 'decision', by: 'writer', call: call('lyric_check') },
  ],
  [
    'a recovery that was refused',
    'lyric_recover',
    { exit_code: 2, refusal: '<why>' },
    { kind: 'decision', by: 'writer', call: call('lyric_recover') },
  ],
  [
    'a verified rewrite, accepted or not',
    'lyric_verify',
    { exit_code: 0, accepted: true },
    { kind: 'decision', by: 'writer', call: call('lyric_revise') },
  ],
  // ── lyric_revise: each stop ──
  [
    'a revise waiting for an answer',
    'lyric_revise',
    { exit_code: 4, status: 'awaiting_proposal', ...RUN },
    { kind: 'decision', by: 'writer', call: call('lyric_revise', RUN) },
  ],
  [
    'a revise stopped at its time limit',
    'lyric_revise',
    { exit_code: 5, status: 'interrupted', ...RUN },
    { kind: 'next_call', by: 'writer', call: call('lyric_revise', RUN) },
  ],
  [
    'a finished revise',
    'lyric_revise',
    { exit_code: 0, status: 'finished_clean', certified: true, ...RUN },
    { kind: 'finished' },
  ],
  [
    'a revise that ended clean and uncertified',
    'lyric_revise',
    { exit_code: 0, status: 'uncertified', coverage: coverage(WORD_ROW), ...RUN },
    { kind: 'decision', by: 'writer', call: call('lyric_grade') },
  ],
  [
    'a revise stopped with lines open',
    'lyric_revise',
    { exit_code: 3, status: 'stopped_with_open_lines', loop_unresolved: 2, ...RUN },
    { kind: 'decision', by: 'writer', call: call('lyric_revise', RUN) },
  ],
  [
    'a revise stopped on a whole-draft flag',
    'lyric_revise',
    {
      exit_code: 3,
      status: 'stopped_with_whole_draft_flags',
      loop_unresolved: 0,
      loop_whole_flag_codes: ['<CODE>'],
      ...RUN,
    },
    { kind: 'decision', by: 'writer', call: call('lyric_revise', RUN) },
  ],
  [
    'an uncertified revise stop with lines open',
    'lyric_revise',
    {
      exit_code: 2,
      status: 'uncertified',
      loop_unresolved: 1,
      coverage: coverage(DECLARED_ROW),
      ...RUN,
    },
    { kind: 'decision', by: 'writer', call: call('lyric_grade') },
  ],
  [
    'an uncertified revise stop with no line open, a word unread',
    'lyric_revise',
    {
      exit_code: 2,
      status: 'uncertified',
      loop_unresolved: 0,
      coverage: coverage(WORD_ROW),
      ...RUN,
    },
    { kind: 'decision', by: 'writer', call: call('lyric_grade') },
  ],
  [
    'an uncertified revise stop with no line open, a declaration refused',
    'lyric_revise',
    {
      exit_code: 2,
      status: 'uncertified',
      loop_unresolved: 0,
      coverage: coverage(DECLARED_ROW),
      ...RUN,
    },
    { kind: 'decision', by: 'person', call: call('lyric_grade') },
  ],
  [
    'a revise whose last proposal has an unknown outcome',
    'lyric_revise',
    { exit_code: 5, status: 'uncertain_proposal', uncertain_proposal: true, ...RUN },
    { kind: 'unknown', by: 'writer', call: call('lyric_revise', { recover_only: true }) },
  ],
  [
    'a revise whose journal is full',
    'lyric_revise',
    { exit_code: 2, status: 'journal_capacity', resumable: false, new_run_required: true, ...RUN },
    { kind: 'decision', by: 'person', call: call('lyric_revise', { new_run: true }) },
  ],
  [
    'a recovery export',
    'lyric_revise',
    { exit_code: 0, status: 'recovered_artifact', resumable: false, new_run_required: true },
    { kind: 'decision', by: 'person', call: call('lyric_revise', { new_run: true }) },
  ],
  [
    'a revise that was refused',
    'lyric_revise',
    { exit_code: 2, status: 'refused', refusal: '<why>' },
    { kind: 'decision', by: 'writer', call: call('lyric_grade') },
  ],
  [
    'a revise in which the engine died',
    'lyric_revise',
    { exit_code: 1, stderr: '<trace>' },
    { kind: 'unknown', by: 'writer', call: null },
  ],
];

async function rawClient() {
  const server = buildServer({ task: { domain: 'lyrics' } });
  const [a, b] = InMemoryTransport.createLinkedPair();
  await server.connect(a);
  const client = new Client({ name: 'census', version: '1' }, { capabilities: {} });
  await client.connect(b);
  return { client, close: async () => (await client.close(), await server.close()) };
}

test('every case carries one of the four outcomes, with its actor and its call', async () => {
  const { client, close } = await rawClient();
  let served;
  try {
    served = new Set((await client.listTools()).tools.map((t) => t.name));
  } finally {
    await close();
  }
  const reached = new Set();
  for (const [what, tool, verdict, want] of CASES) {
    assert.ok(served.has(tool), `${what}: ${tool} is served`);
    // A revise for a seeded plan; the same stop with no seed is a revise of
    // lyrics the person supplied, and the tool that grades a changed draft
    // is then lyric_check.
    const got = outcomeOf(tool, verdict, tool === 'lyric_revise' ? { seed: 7 } : {});
    assert.deepEqual(got, want, what);
    if (tool === 'lyric_revise') {
      const supplied = outcomeOf(tool, verdict, {});
      assert.deepEqual(
        supplied,
        want.call?.tool === 'lyric_grade' ? { ...want, call: call('lyric_check') } : want,
        `${what}, on supplied lyrics`
      );
    }
    assert.ok(OUTCOME_KINDS.includes(got.kind), what);
    reached.add(got.kind);
    if (got.kind === 'finished') {
      assert.equal(verdict.exit_code, 0, what);
      if (tool === 'lyric_check') {
        assert.equal(verdict.findings_measured, true, what);
        assert.equal(verdict.certified, true, what);
      } else {
        assert.equal(tool, 'lyric_revise', what);
        assert.equal(verdict.status, 'finished_clean', what);
      }
      assert.deepEqual(Object.keys(got), ['kind'], what);
      continue;
    }
    assert.ok(OUTCOME_ACTORS.includes(got.by), what);
    if (got.call) {
      assert.ok(served.has(got.call.tool), `${what}: ${got.call.tool} is a served tool`);
      assert.deepEqual(Object.keys(got.call), ['tool', 'args'], what);
    }
    // The verdict's own named call and the outcome's are one object.
    if (verdict.next_call && got.kind === 'next_call') assert.equal(got.call, verdict.next_call);
    // An unknown result never names a call that does the action again: no
    // call, or the one that only reads what was kept.
    if (got.kind === 'unknown')
      assert.ok(got.call === null || got.call.args.recover_only === true, what);
    // No prose rides in the outcome: its strings are a kind, an actor, a tool
    // name and argument values.
    assert.ok(JSON.stringify(got).length < 200, what);
  }
  assert.deepEqual([...reached].sort(), [...OUTCOME_KINDS].sort(), 'every kind is reached');
  // Every lyric tool that answers with a verdict has a row.
  const covered = new Set(CASES.map(([, tool]) => tool));
  for (const name of served)
    if (name.startsWith('lyric_') && name !== 'lyric_types')
      assert.ok(covered.has(name), `${name} has no case`);
  // Each revise exit is a row.
  const reviseExits = new Set(
    CASES.filter(([, t]) => t === 'lyric_revise').map(([, , v]) => v.exit_code)
  );
  assert.deepEqual([...reviseExits].sort(), [0, 1, 2, 3, 4, 5]);
});

test('a status alone never finishes a check or grade; a verdict-less result has no outcome', async () => {
  for (const tool of ['lyric_grade', 'lyric_check', 'lyric_plan', 'lyric_sweep', 'lyric_screen'])
    for (const exit_code of [0, 3])
      assert.notEqual(outcomeOf(tool, { exit_code, status: 'finished_clean' })?.kind, 'finished');
  assert.equal(outcomeOf('lyric_grade', null), null);
  assert.equal(outcomeOf('lyric_grade', { refusal: '<text>' }), null);
  // The verdict block gets the field; the song block and a refusal's text do not change.
  const song = { type: 'text', text: '<song>' };
  const verdict = { exit_code: 0, status: 'finished_clean', certified: true };
  for (const certified of [false, undefined])
    assert.notEqual(outcomeOf('lyric_revise', { ...verdict, certified })?.kind, 'finished');
  const out = withOutcome('lyric_revise', {
    content: [song, { type: 'text', text: JSON.stringify(verdict) }],
  });
  assert.equal(out.content[0], song);
  assert.deepEqual(JSON.parse(out.content[1].text), { ...verdict, outcome: { kind: 'finished' } });
  const refused = { content: [{ type: 'text', text: 'Error: <refusal>' }], isError: true };
  assert.equal(withOutcome('lyric_revise', refused), refused);
  const recipe = { content: [{ type: 'text', text: JSON.stringify({ exit_code: 0 }) }] };
  assert.equal(withOutcome('render_recipe', recipe), recipe);
  const { expectedSharedSurface } = await import('./workflow_tools.js');
  const { tools } = await expectedSharedSurface({ domain: 'lyrics', compatibility: false });
  const served = new Set(tools.map((tool) => tool.name));
  const noted = new Set();
  const statusOnly = CASES.filter(([, , v]) => v.uncertain_proposal).map(
    ([name, tool, { uncertain_proposal: _flag, ...verdict }]) => [name, tool, verdict]
  );
  let reads = 0;
  for (const [, tool, verdict] of [...CASES, ...statusOnly]) {
    if (!['lyric_grade', 'lyric_revise'].includes(tool)) continue;
    const result = withOutcome(tool, {
      content: [{ type: 'text', text: JSON.stringify(verdict) }],
    });
    const outcome = verdictOf(result)?.outcome;
    if (!outcome || outcome.kind === 'finished') continue;
    const sessions = new WorkflowSessions({
      store: new JobStore(),
      execute: async (session) => ({ session, result }),
    });
    const { session_id } = sessions.open('lyrics');
    const { operation_id } = sessions.submit(session_id, 'lyrics', tool, {});
    await sessions.wait(operation_id);
    const receipt = sessions.status(operation_id, 'lyrics');
    const action = receipt.outcome ?? verdictOf(receipt.tool_result).outcome;
    const executable = action.by === 'writer' && !!action.call?.tool;
    assert.equal('note' in receipt, executable);
    noted.add(executable);
    if (!executable) continue;
    const move = receipt.note.split(' Show only after ')[0];
    const named = move.split(/\b/).filter((word) => served.has(word));
    assert.deepEqual(named, [action.call.tool]);
    if (action.kind === 'unknown') {
      assert.equal(action.call.args.recover_only, true);
      assert.ok(
        move.endsWith(
          `Follow outcome.call: ${action.call.tool} with the args it names. It is a read. Do not send the work again.`
        )
      );
      reads++;
    }
    if (verdict.exit_code === 4) assert.match(move, /pending question yourself/);
  }
  assert.ok(reads > 0);
  assert.deepEqual(noted, new Set([false, true]));
  const crash = { code: 1, stdout: '', stderr: '' };
  const saved = _verdictInternals.verdictOf({ ...crash, checkpoint: { accepted_lines: [] } });
  assert.equal(saved.meaning, _verdictInternals.EXIT_MEANING[crash.code]);
  assert.equal(_verdictInternals.verdictOf(crash).certified, false);
});

// Real calls through the raw engine: the field is on what comes back.
test('the raw engine publishes the outcome on real results', { timeout: 600_000 }, async () => {
  const { client, close } = await rawClient();
  const verdictOf = (r) => {
    for (const block of [...r.content].reverse()) {
      try {
        const v = JSON.parse(block.text);
        if (Number.isInteger(v?.exit_code)) return v;
      } catch {
        /* a song or a report */
      }
    }
    return null;
  };
  try {
    const sweep = verdictOf(
      await client.callTool({ name: 'lyric_sweep', arguments: { seed_from: 0, count: 20 } })
    );
    assert.equal(sweep.exit_code, 0);
    assert.deepEqual(sweep.outcome, outcomeOf('lyric_sweep', sweep));
    assert.equal(sweep.outcome.call.tool, 'lyric_plan');
    const seed = sweep.accepted_shown[0];
    const plan = verdictOf(await client.callTool({ name: 'lyric_plan', arguments: { seed } }));
    assert.equal(plan.exit_code, 0);
    assert.equal(plan.outcome.kind, 'next_call');
    assert.deepEqual(plan.outcome.call, plan.next_call);
    const lost = structuredClone(plan);
    delete lost.next;
    delete lost.outcome;
    delete lost.next_call;
    const publish = (v) =>
      verdictOf(
        withOutcome(
          'lyric_plan',
          { content: [{ type: 'text', text: JSON.stringify(v) }] },
          { seed }
        )
      );
    for (const v of [lost, { ...lost, next_call: null }, { ...lost, next_call: {} }])
      assert.deepEqual(publish(v), plan);
    const crash = outcomeOf('lyric_plan', { exit_code: 1 });
    for (const v of [
      { exit_code: 0 },
      { ...lost, plan_sha256: null },
      { ...lost, plan_request: null },
      { ...lost, plan_refusal: { scope: 'request' } },
      { ...plan, plan_refusal: { scope: 'request' } },
      { exit_code: 2, plan_refusal: {} },
    ])
      assert.deepEqual(outcomeOf('lyric_plan', v), crash);
    assert.deepEqual(outcomeOf('lyric_plan', lost, { seed: seed + 1 }), crash);
    // A seed outside every form's range is refused by the planner or the schema;
    // either way no result without a verdict gains a field.
    const types = await client.callTool({ name: 'lyric_types', arguments: {} });
    assert.equal(verdictOf(types)?.outcome, undefined);
  } finally {
    await close();
  }
});

test('windows the planner refused whole: one window names the next; a host that keeps receipts adds them up', () => {
  const refusedWindow = (from, count) => ({
    exit_code: 2,
    sweep_outcome: 'planner refused every seed',
    planner_refusals: [{ scope: 'seed', reason: '<reason>' }],
    window: { seed_from: from, count, next_seed_from: from + count },
    ...emptyTally(count),
    plan_share_bound: Math.round(planShareBound(count) * 1e4) / 1e4,
  });
  const sweepOn = (from) => ({
    kind: 'next_call',
    by: 'writer',
    call: call('lyric_sweep', { seed_from: from }),
  });
  const crash = outcomeOf('lyric_sweep', { exit_code: 1 });
  const tool = 'lyric_sweep';
  const task = { domain: 'lyrics', phase: 'create' };
  const refusal = { isError: true, content: [] };
  assert.equal(withOutcome(tool, refusal), refusal);
  const noVerdict = withSessionOutcome(task, tool, { content: [] });
  assert.deepEqual(JSON.parse(noVerdict.content.at(-1).text).outcome, crash);
  assert.equal(withSessionOutcome(task, tool, noVerdict), noVerdict);
  assert.deepEqual(receiptOutcome({ status: 'completed', tool }, null, 'lyrics'), crash);
  const { count, seed_from } = CASES_WINDOW;
  const catalog = { settings: CATALOG_IDS.length, planned_settings: count };
  const project = (fields) =>
    _verdictInternals.sweepVerdict(
      { exit_code: 2 },
      {
        code: 2,
        lyric_result: {
          version: 1,
          sweep: {
            version: 1,
            outcome: 'arguments refused',
            catalog,
            ...fields,
          },
        },
      },
      { from: seed_from, n: count }
    );
  assert.deepEqual(outcomeOf(tool, project({})), sweepOn(CASES_WINDOW.next_seed_from));
  for (const key of Object.keys(emptyTally(count)))
    assert.deepEqual(outcomeOf(tool, project({ [key]: count })), crash);
  assert.deepEqual(outcomeOf(tool, project({ catalog: { ...catalog, planned_settings: 0 } })), {
    kind: 'decision',
    by: 'writer',
    call: call(tool),
  });
  for (const start of [seed_from, MAX_SWEEP_START]) {
    const window = { seed_from: start, count };
    const legacy = { exit_code: 2, window, ...emptyTally(count, count) };
    const next = nextSweepStart(start + count);
    assert.deepEqual(outcomeOf(tool, legacy), sweepOn(next));
    assert.deepEqual(outcomeOf(tool, legacy, window), {
      kind: 'next_call',
      by: 'writer',
      call: call(tool, { ...window, seed_from: next }),
    });
    for (const sent of [{ seed_from: start }, window]) {
      assert.deepEqual(sessionOutcome(task, tool, legacy, null, sent), {
        kind: 'next_call',
        by: 'writer',
        call: call(tool, { ...sent, seed_from: next }),
      });
    }
    for (const broken of [
      null,
      {},
      { ...legacy, window: undefined },
      { ...legacy, swept: count - 1 },
      { ...legacy, planner_refused: count },
      { ...legacy, accepted_count: count },
      { ...legacy, accepted_shown: [start] },
      { ...legacy, window: { ...window, next_seed_from: start } },
      { ...legacy, sweep_outcome: 'planner refused every seed' },
      { ...legacy, sweep_outcome: 'no seed kept', planned: undefined },
    ]) {
      assert.deepEqual(outcomeOf(tool, broken), crash);
      assert.deepEqual(sessionOutcome(task, tool, broken, null, window), crash);
    }
    assert.deepEqual(outcomeOf(tool, legacy, { ...window, seed_from: next }), crash);
    assert.deepEqual(outcomeOf(tool, legacy, { ...window, count: count + 1 }), crash);
  }
  // Every window size the tool admits; no size is special.
  for (let count = 1; count <= 64; count++) {
    // The raw engine reads one window, and one window cannot say more than
    // "another seed may plan": at its own bound a further window of the same
    // size finds a plan 95 times in 100.
    assert.deepEqual(outcomeOf('lyric_sweep', refusedWindow(0, count)), sweepOn(count));
    for (const scopes of [['request', 'seed'], [], [undefined]]) {
      for (const start of [count, MAX_SWEEP_START]) {
        const window = refusedWindow(start, count);
        window.planner_refusals = scopes.map((scope) => ({ scope }));
        assert.deepEqual(
          sessionOutcome({ domain: 'lyrics', phase: 'create' }, 'lyric_sweep', window),
          sweepOn(start === MAX_SWEEP_START ? count - 1 : start + count)
        );
      }
    }
    // A host that keeps receipts counts the seeds refused in a row under one
    // request. The counts do not change the next call.
    const task = { domain: 'lyrics', phase: 'create' };
    const args = { catalog_form: CATALOG_IDS[count % CATALOG_IDS.length], count };
    let seeds = 0;
    while (seeds < count * STATEABLE.length * STATEABLE.length) {
      const v = refusedWindow(seeds, count);
      const sent = { ...args, seed_from: seeds };
      recordCreation(task, 'lyric_sweep', sent, v);
      seeds += count;
      assert.equal(task.workflow.refused_sweep.seeds, seeds);
      assert.deepEqual(sessionOutcome(task, 'lyric_sweep', v, null, sent), {
        kind: 'next_call',
        by: 'writer',
        call: call('lyric_sweep', { ...sent, seed_from: v.window.next_seed_from }),
      });
    }
    // A changed request starts the count again, and so does a window that planned.
    const again = refusedWindow(0, count);
    recordCreation(task, 'lyric_sweep', { ...args, lines: 12, seed_from: 0, count }, again);
    assert.deepEqual(sessionOutcome(task, 'lyric_sweep', again, null, {}), sweepOn(count));
    recordCreation(
      task,
      'lyric_sweep',
      { ...args, seed_from: 0, count },
      { exit_code: 0, sweep_outcome: 'accepted', accepted_shown: [0], swept: count }
    );
    assert.equal(task.workflow.refused_sweep, undefined);
  }
});

test('seeds that met a tool with no answer count toward no bound and no refused-in-a-row tally', () => {
  // Review of #1126: a seed refused with scope "repeat" was never judged.
  // Every window, count and id comes from the program or a seeded draw.
  const tool = 'lyric_sweep';
  const seed =
    Number(process.env.LYRIC_DRAW_SEED) ||
    Number(
      readFileSync(
        new URL('../lyric-harness/quality/corpus_lines.py', import.meta.url),
        'utf8'
      ).match(/^DEFAULT_SEED = (\d+)$/m)[1]
    );
  // A seeded draw (mulberry32): the same seed, the same values.
  let a = seed >>> 0;
  const r = () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  const n = CASES_WINDOW.count;
  assert.ok(n >= 2, 'PREMISE: a window holds a judged and an unjudged seed');
  const unjudgedOfMixed = 1 + Math.floor(r() * (n - 1));
  const judgedOfMixed = n - unjudgedOfMixed;
  const id = CATALOG_IDS[Math.floor(r() * CATALOG_IDS.length)];
  const seedsOf = (from, size) => Array.from({ length: size }, (_, i) => from + i);
  const bound = (k) => Math.round(planShareBound(k) * 1e4) / 1e4;
  const project = (from, sweep) =>
    _verdictInternals.sweepVerdict(
      { exit_code: 2 },
      {
        code: 2,
        lyric_result: {
          version: 1,
          sweep: {
            version: 1,
            swept: n,
            planned: 0,
            planner_refused: n,
            accepted_count: 0,
            outcome: 'planner refused every seed',
            ...sweep,
          },
        },
      },
      { from, n }
    );
  const message = `seed ${seed}, window ${n}, ${unjudgedOfMixed} unjudged in the mixed window`;
  const task = { domain: 'lyrics', phase: 'create' };
  const args = { catalog_form: id, count: n };
  const first = CASES_WINDOW.seed_from;
  const second = nextSweepStart(first + n);
  const third = nextSweepStart(second + n);
  // A judged window starts the run of refused windows.
  const judged = project(first, {
    planner_refusals: [{ scope: 'seed', seeds: seedsOf(first, n) }],
    plan_share_bound: bound(n),
  });
  recordCreation(task, tool, { ...args, seed_from: first }, judged);
  assert.equal(task.workflow.refused_sweep.seeds, n, message);
  // A window of only unjudged seeds: no bound, the meaning names the next
  // sweep, the outcome is that sweep, and the run's count stays as it was.
  const unjudged = project(second, {
    planner_refusals: [{ scope: 'repeat', seeds: seedsOf(second, n) }],
    unjudged: n,
  });
  assert.equal(unjudged.unjudged, n, message);
  assert.equal(unjudged.plan_share_bound, undefined, message);
  assert.match(unjudged.window_meaning, /gave no answer.*Sweep the next window\./, message);
  const sent = { ...args, seed_from: second };
  assert.deepEqual(
    outcomeOf(tool, unjudged, sent),
    { kind: 'next_call', by: 'writer', call: call(tool, { seed_from: third }) },
    message
  );
  recordCreation(task, tool, sent, unjudged);
  assert.equal(task.workflow.refused_sweep.seeds, n, message);
  const shown = JSON.parse(
    withSessionOutcome(
      task,
      tool,
      { content: [{ type: 'text', text: JSON.stringify(unjudged) }] },
      null,
      sent
    ).content[0].text
  );
  assert.equal(shown.refused_in_a_row, undefined, message);
  // A mixed window: the bound and the count use its judged seeds only.
  const mixed = project(third, {
    planner_refusals: [
      { scope: 'seed', seeds: seedsOf(third, judgedOfMixed) },
      { scope: 'repeat', seeds: seedsOf(third + judgedOfMixed, unjudgedOfMixed) },
    ],
    unjudged: unjudgedOfMixed,
    plan_share_bound: bound(judgedOfMixed),
  });
  assert.ok(
    mixed.window_meaning.includes(`None of the ${judgedOfMixed} seed(s) judged planned`),
    message
  );
  recordCreation(task, tool, { ...args, seed_from: third }, mixed);
  assert.equal(task.workflow.refused_sweep.seeds, n + judgedOfMixed, message);
});

test('a session states the seeds refused in a row beside the outcome it worked out from them', () => {
  const { count, seed_from } = CASES_WINDOW;
  const task = { domain: 'lyrics', phase: 'create' };
  const window = (from) => ({
    exit_code: 2,
    sweep_outcome: 'planner refused every seed',
    planner_refusals: [{ scope: 'seed', reason: '<reason>' }],
    window: { seed_from: from, count, next_seed_from: nextSweepStart(from + count) },
    ...emptyTally(count),
    window_meaning: '<one window>',
    next: '<sentence>',
  });
  const published = (from) => {
    const v = window(from);
    recordCreation(task, 'lyric_sweep', { seed_from: from, count }, v);
    const out = withSessionOutcome(
      task,
      'lyric_sweep',
      { content: [{ type: 'text', text: JSON.stringify(v) }] },
      null,
      {}
    );
    return JSON.parse(out.content[0].text);
  };
  const first = published(seed_from);
  assert.deepEqual(first.refused_in_a_row, {
    seeds: count,
    plan_share_bound: Math.round(planShareBound(count) * 1e4) / 1e4,
  });
  assert.equal(first.window_meaning, '<one window>', 'one window adds no second sentence');
  assert.equal(first.outcome.kind, 'next_call');
  const second = published(first.window.next_seed_from);
  const total = first.swept + second.swept;
  assert.equal(second.refused_in_a_row.seeds, total);
  assert.match(
    second.window_meaning,
    new RegExp(
      String.raw`^<one window> Across the windows refused in a row under this request, none of the ${total} seeds planned: at most \d+\.\d% of seeds plan \(95% bound\)\.$`
    )
  );
  // `next` stays the last field, with the outcome ahead of it.
  assert.deepEqual(Object.keys(second).slice(-2), ['outcome', 'next']);
});

// ── A window that planned and kept no seed ──────────────────────────────────
const followSweep =
  ' Follow `outcome.call` for the next lyric_sweep with the same declarations and predicates, and send nothing the person did not give.';
function checkSweepAdvice(v, follows) {
  const row = v.unkept_in_a_row;
  const measured = noneKeptMeaning(v, row && { seeds: row.seeds, bound: row.accept_share_bound });
  assert.equal(v.outcome.call?.tool === 'lyric_sweep', follows);
  assert.equal(v.window_meaning, measured + (follows ? followSweep : ''));
  assert.doesNotMatch(
    v.window_meaning,
    /ask the person|declare a target length|declare the section roster|dropping a predicate|change or remove a predicate|continue from next_seed_from/
  );
}

test('a window that kept no seed reports the measured counts and bound without advice', () => {
  const window = (count, held) => ({
    exit_code: 2,
    sweep_outcome: 'no seed kept',
    swept: count,
    planned: count,
    held_by: held.map((k, i) => ({ want: `<predicate ${i}>`, held: k })),
    accept_share_bound: Math.round(planShareBound(count) * 1e4) / 1e4,
    window: { seed_from: 0, count, next_seed_from: count },
  });
  for (let count = 1; count <= 64; count++) {
    const v = window(count, [0, count - 1, count]);
    const said = noneKeptMeaning(v);
    // Each predicate's own count is said, of the planned.
    assert.ok(
      said.includes(
        `Each predicate held on its own, of the ${count} planned: <predicate 0> on 0; <predicate 1> on ${count - 1}; <predicate 2> on ${count}.`
      ),
      said
    );
    assert.ok(
      said.includes(
        `None of the ${count} seed(s) swept was kept, so at most ${(100 * v.accept_share_bound).toFixed(1)}% of seeds are kept under this request (95% bound).`
      ),
      said
    );
    assert.doesNotMatch(
      said,
      /if you have not|`lines`|`functions`|in place of|ask the person|declare a target length/
    );
    assert.ok(said.endsWith('(95% bound).'));
    const rows = FORM_ROWS.filter((row) => row.requires.length);
    const row = rows[count % rows.length];
    const raw = { ...v, ...emptyTally(count, count), window_meaning: said };
    for (const length of [{}, { lines: row.min_lines }, { draw: ['lines'] }])
      for (const roster of [{}, { functions: row.requires.join(',') }]) {
        const result = withOutcome(
          'lyric_sweep',
          {
            content: [{ type: 'text', text: JSON.stringify(raw) }],
          },
          { ...length, ...roster }
        );
        const published = JSON.parse(result.content[0].text);
        checkSweepAdvice(published, true);
        assert.equal(published.window_meaning, said + followSweep);
      }
  }
});

test('a session adds up the windows that kept no seed and continues with the next window', () => {
  for (let count = 1; count <= 64; count++) {
    const task = { domain: 'lyrics', phase: 'create' };
    const args = { form: '<form>', lines: 12, want: ['<predicate>'] };
    let seeds = 0;
    const publish = (from, sent = args) => {
      const v = {
        exit_code: 2,
        sweep_outcome: 'no seed kept',
        ...emptyTally(count, count),
        held_by: [{ want: '<predicate>', held: 0 }],
        accept_share_bound: Math.round(planShareBound(count) * 1e4) / 1e4,
        window: { seed_from: from, count, next_seed_from: from + count },
        window_meaning: noneKeptMeaning({ swept: count, planned: count }),
        next: '<sentence>',
      };
      const call_ = { ...sent, seed_from: from, count };
      recordCreation(task, 'lyric_sweep', call_, v);
      return JSON.parse(
        withSessionOutcome(
          task,
          'lyric_sweep',
          { content: [{ type: 'text', text: JSON.stringify(v) }] },
          null,
          call_
        ).content[0].text
      );
    };
    for (let k = 1; k <= 8; k++) {
      const out = publish(seeds);
      seeds += count;
      const bound = Math.round(planShareBound(seeds) * 1e4) / 1e4;
      assert.deepEqual(
        out.unkept_in_a_row,
        { seeds, accept_share_bound: bound },
        `${count} seed(s) a window, window ${k}`
      );
      assert.deepEqual(out.outcome, {
        kind: 'next_call',
        by: 'writer',
        call: call('lyric_sweep', { ...args, count, seed_from: out.window.next_seed_from }),
      });
      assert.ok(!Object.hasOwn(out.unkept_in_a_row, 'spent'));
      assert.equal(
        out.window_meaning.includes(
          `Across the windows swept in a row under this request, none of the ${seeds} seeds was kept: at most ${(100 * bound).toFixed(1)}% of seeds are kept (95% bound).`
        ),
        k > 1,
        out.window_meaning
      );
      checkSweepAdvice(out, true);
      assert.equal(out.window_meaning.includes('sweeping on is not offered'), false);
      // `lines` was declared on every call, so it is never advised.
      assert.equal(out.window_meaning.includes('`lines`'), false, out.window_meaning);
      assert.deepEqual(Object.keys(out).slice(-2), ['outcome', 'next']);
    }
    // A changed request starts the count again.
    assert.equal(publish(0, { ...args, lines: 13 }).unkept_in_a_row.seeds, count);
    // So does a window that kept a seed.
    recordCreation(
      task,
      'lyric_sweep',
      { ...args, lines: 13, seed_from: 0, count },
      { exit_code: 0, sweep_outcome: 'accepted', accepted_shown: [0], swept: count }
    );
    assert.equal(task.workflow.unkept_sweep, undefined);
  }
});

// A draw and a want both survive the next call. Reordering a draw list
// leaves the request unchanged, so the windows still add up.
test('a window that kept no seed advises nothing the call stated by a draw or a want', () => {
  const { count, seed_from } = CASES_WINDOW;
  const rows = STATEABLE.filter((r) => ['lines', 'functions'].includes(r.field));
  const ways = (row) => [
    ['draw', { draw: [row.field] }],
    ...row.wants.map((k) => [
      'want',
      { want: [`${k.endsWith('.*') ? `${k.slice(0, -1)}<function>` : k}=1`] },
    ]),
  ];
  const v = (from) => ({
    exit_code: 2,
    sweep_outcome: 'no seed kept',
    ...emptyTally(count, count),
    held_by: [{ want: '<predicate>', held: 0 }],
    accept_share_bound: Math.round(planShareBound(count) * 1e4) / 1e4,
    window: { seed_from: from, count, next_seed_from: nextSweepStart(from + count) },
    window_meaning: '<one window>',
    next: '<sentence>',
  });
  const publish = (task, sent, from) => {
    const call_ = { ...sent, seed_from: from, count };
    recordCreation(task, 'lyric_sweep', call_, v(from));
    return JSON.parse(
      withSessionOutcome(
        task,
        'lyric_sweep',
        { content: [{ type: 'text', text: JSON.stringify(v(from)) }] },
        null,
        call_
      ).content[0].text
    );
  };
  for (const row of rows)
    for (const [way, said] of ways(row)) {
      const task = { domain: 'lyrics', phase: 'create' };
      const out = publish(task, { form: '<form>', ...said }, seed_from);
      assert.equal(out.window_meaning.includes(`\`${row.field}\``), false, `${way} ${row.field}`);
      const other = rows.find((r) => r !== row);
      assert.equal(out.window_meaning.includes(`\`${other.field}\``), false, `${way} ${row.field}`);
      checkSweepAdvice(out, true);
    }
  // Both drawn, the draw list sent in either order: the same request.
  const task = { domain: 'lyrics', phase: 'create' };
  const fields = rows.map((r) => r.field);
  const first = publish(task, { form: '<form>', draw: fields }, seed_from);
  const second = publish(
    task,
    { form: '<form>', draw: [...fields].reverse() },
    first.window.next_seed_from
  );
  assert.equal(second.unkept_in_a_row.seeds, first.swept + second.swept);
  for (const f of fields) assert.equal(second.window_meaning.includes(`\`${f}\``), false, f);
});

test('a window that kept no seed preserves a drawn or bounded length and the gate counts any bound', () => {
  const { count, seed_from } = CASES_WINDOW;
  // The planner's comparison operators, read from its table.
  const ops = JSON.parse(
    execFileSync(
      'python3',
      ['-c', 'import json, quality.plan as P; print(json.dumps(P.SWEEP_OPS))'],
      {
        cwd: fileURLToPath(new URL('../lyric-harness', import.meta.url)),
        encoding: 'utf8',
      }
    )
  );
  const [length] = STATEABLE.filter((r) => r.field === 'lines');
  const v = (from) => ({
    exit_code: 2,
    sweep_outcome: 'no seed kept',
    ...emptyTally(count, count),
    held_by: [{ want: '<predicate>', held: 0 }],
    accept_share_bound: Math.round(planShareBound(count) * 1e4) / 1e4,
    window: { seed_from: from, count, next_seed_from: nextSweepStart(from + count) },
    window_meaning: '<one window>',
    next: '<sentence>',
  });
  assert.ok(ops.includes('='));
  for (const name of length.wants)
    for (const op of ops) {
      const want = [`${name}${op}${MAX_WRITE_LINES}`];
      const pins = op === '=';
      // The creation gate: any want on the length states it.
      assert.equal(
        statementsOf({ want }).missing.some((r) => r.field === 'lines'),
        false,
        `${want} states the length to the gate`
      );
      for (const draw of [['functions'], ['functions', 'lines']]) {
        const task = { domain: 'lyrics', phase: 'create' };
        const call_ = { draw, want, seed_from, count };
        const verdict = v(seed_from);
        verdict.window_meaning = noneKeptMeaning(verdict);
        const raw = withOutcome(
          'lyric_sweep',
          { content: [{ type: 'text', text: JSON.stringify(verdict) }] },
          call_
        );
        checkSweepAdvice(JSON.parse(raw.content[0].text), true);
        const held = withSessionOutcome(
          task,
          'lyric_sweep',
          raw,
          { uncertain_proposal: true },
          call_
        );
        const stopped = JSON.parse(held.content[0].text);
        checkSweepAdvice(stopped, false);
        assert.deepEqual(stopped.outcome, {
          kind: 'unknown',
          by: 'writer',
          call: call('lyric_revise', { recover_only: true }),
        });
        recordCreation(task, 'lyric_sweep', call_, verdict);
        const out = JSON.parse(
          withSessionOutcome(task, 'lyric_sweep', raw, null, call_).content[0].text
        );
        const drawn = draw.includes('lines');
        checkSweepAdvice(out, true);
        assert.deepEqual(out.outcome.call.args, { ...call_, seed_from: out.window.next_seed_from });
        assert.doesNotMatch(out.window_meaning, /in place of `lines` in `draw`/);
        // A supplied value beside a draw still conflicts.
        if (!pins && drawn) {
          const beside = { ...call_, lines: MAX_WRITE_LINES };
          const inPlace = { ...beside, draw: draw.filter((f) => f !== 'lines') };
          assert.deepEqual(statementsOf(beside).conflict, ['lines'], `${want} beside`);
          assert.deepEqual(statementsOf(inPlace).conflict, [], `${want} in place`);
        }
      }
    }
});

// Real sweeps, the requests drawn by seed from the planner's own roster.
test(
  'real windows that keep no seed carry their counts and their bound',
  { timeout: 900_000 },
  async () => {
    const roster = JSON.parse(
      execFileSync(
        'python3',
        ['-c', 'import json, quality.plan as P; print(json.dumps(sorted(P.GENERATOR_ROSTER)))'],
        { cwd: fileURLToPath(new URL('../lyric-harness', import.meta.url)), encoding: 'utf8' }
      )
    );
    // A small seeded generator, so the draws repeat.
    let state = 20261116;
    const draw = (n) => {
      state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
      return state % n;
    };
    const { client, close } = await rawClient();
    let kept_none = 0;
    try {
      for (let i = 0; i < 12; i++) {
        const other = roster[draw(roster.length)];
        const count = 2 + draw(4);
        const args = {
          // The native default form, at the raw boundary that keeps `form`:
          // with neither form field the sweep chooses a catalog setting
          // instead (#902), and these are the native windows' counts.
          form: DEFAULT_FORM,
          // ~~More instances of one function than a drawn pattern holds~~:
          // since stage 4 a stated section count is built into the draw, so
          // it no longer empties a window. A rhyme group deeper than drawn
          // plans reach does, beside one section of a drawn function.
          want: [`group>=${12 + draw(4)}`, `sections.${other}>=1`],
          seed_from: draw(50),
          count,
          // A length stated as a value, drawn, or left out.
          ...(i % 2 ? { lines: 8 + draw(33) } : i % 4 ? {} : { draw: ['lines'] }),
        };
        const r = await client.callTool({ name: 'lyric_sweep', arguments: args });
        const v = JSON.parse(r.content[r.content.length - 1].text);
        if (v.sweep_outcome !== 'no seed kept') continue;
        kept_none++;
        assert.equal(v.accept_share_bound, Math.round(planShareBound(v.swept) * 1e4) / 1e4);
        checkSweepAdvice(v, true);
        assert.equal(v.outcome.call.args.seed_from, v.window.next_seed_from);
        for (const h of v.held_by)
          assert.ok(v.window_meaning.includes(`${h.want} on ${h.held}`), v.window_meaning);
        assert.equal(v.window_meaning.includes('`lines`'), false);
        assert.equal(v.window_meaning.includes('`functions`'), false);
        // The terminal report says the same bound and names the least-held predicate.
        assert.match(
          v.report,
          /at most \d+\.\d% of seeds are kept under this request \(95% bound\)/
        );
        const low = Math.min(...v.held_by.map((h) => h.held));
        assert.ok(
          v.report.includes(`held on its own least often (${low} of the ${v.planned} planned): `),
          v.report
        );
        assert.deepEqual(v.outcome, {
          kind: 'next_call',
          by: 'writer',
          call: call('lyric_sweep', { seed_from: v.window.next_seed_from }),
        });
      }
    } finally {
      await close();
    }
    assert.ok(kept_none >= 6, `only ${kept_none} of 12 drawn windows kept no seed`);
  }
);

// ── A host that keeps receipts: the call is the one its gate admits ─────────
// The real walk through a /mcp session is in mcp/test_chatgpt_parked.mjs (its
// own leaf: it runs the real harness for a minute). Here are the states that
// walk does not reach, built from receipts as the client records them, each
// followed through the gate itself (creationRefusal): a named call the gate
// refuses fails the row.
const sha = (v) => createHash('sha256').update(JSON.stringify(v)).digest('hex');
const LINES = ['<line one>', '<line two>'];
const REWRITTEN = ['<line one, rewritten>', '<line two>'];
function planReceipt(seed = 16) {
  const request = {
    seed,
    form: 'open',
    lines: null,
    relation: '',
    functions: null,
    title: '',
    narrative: null,
    wants: ['lines<=30'],
  };
  const plan = {
    plan_version: 3,
    request,
    total_lines: 2,
    line_slots: [{}, {}],
    sections: [{ name: '<SECTION>' }],
  };
  return { exit_code: 0, plan, plan_sha256: sha(plan), plan_request: request };
}
const V1 = LEXICON_MANIFEST.versions.find((v) => v.id === 'v1');
const gradeReceipt = (p, draft = LINES) => ({
  ..._verdictInternals.verdictOf({
    code: 3,
    stdout: '',
    stderr: '',
    lyric_result: {
      version: 1,
      status: 'graded',
      command: 'song',
      coverage: {
        scope: 'requested_layers',
        certified: true,
        pairs_mandated: 1,
        pairs_judged: 1,
        pairs_refused: 0,
        obligations: [
          { id: 'floor:draft', layer: 'floor', status: 'answered' },
          { id: 'rhyme:1:2:A', layer: 'rhyme', status: 'answered' },
        ],
        refused_obligations: [],
      },
      final_draft: draft,
      findings: [],
      lexicon: { supplement_id: V1.id, sha256: V1.sha256 },
    },
  }),
  plan_sha256: p.plan_sha256,
});
// A new-song task whose revision has started and stopped.
function started() {
  const t = { domain: 'lyrics', phase: 'create' };
  recordCreation(
    t,
    'lyric_sweep',
    { seed_from: 10, count: 10, want: ['lines<=30'] },
    {
      exit_code: 0,
      accepted_shown: [16, 17],
    }
  );
  const p = planReceipt();
  recordCreation(t, 'lyric_plan', { seed: 16, wants: ['lines<=30'] }, p);
  recordCreation(t, 'lyric_screen', { words: ['<word>', '<word>'] }, { exit_code: 0 });
  recordCreation(t, 'lyric_grade', { seed: 16, draft: LINES }, gradeReceipt(p));
  recordCreation(t, 'lyric_revise', { seed: 16, draft: LINES }, { exit_code: 3 });
  assert.ok(t.workflow.started, 'the receipts record');
  return t;
}
// A new-song task that has swept and not yet planned.
function swept() {
  const t = { domain: 'lyrics', phase: 'create' };
  recordCreation(
    t,
    'lyric_sweep',
    { seed_from: 10, count: 10, want: ['lines<=30'] },
    { exit_code: 0, accepted_shown: [16, 17] }
  );
  return t;
}
const parkedRun = (extra = {}) => ({
  key: 'seed:16',
  seed: 16,
  parked: true,
  exit_code: 3,
  uncertified: false,
  draft: LINES,
  final_draft: LINES,
  decl: { seed: 16 },
  open: [1],
  whole: [],
  ...extra,
});
const STOP = { exit_code: 3, status: 'stopped_with_open_lines', loop_unresolved: 1 };
const EDIT = { domain: 'lyrics', phase: 'edit' };

test('a host that keeps receipts names the call its own gate admits', () => {
  const rows = [
    // [what, task, tool, verdict, the run the host holds after it, args, outcome, the call as sent]
    [
      'a stop in a session that does not carry the run: grade the rewritten draft',
      started(),
      'lyric_revise',
      STOP,
      null,
      { seed: 16 },
      { kind: 'decision', by: 'writer', call: call('lyric_grade', { seed: 16 }) },
      { draft: REWRITTEN },
    ],
    [
      'a stop the chat carries: the rewritten draft goes to the same run',
      started(),
      'lyric_revise',
      STOP,
      parkedRun(),
      { seed: 16 },
      { kind: 'decision', by: 'writer', call: call('lyric_revise', { seed: 16 }) },
      { draft: REWRITTEN },
    ],
    [
      'a stop held uncertified: whether to go on here is the person’s',
      started(),
      'lyric_revise',
      { exit_code: 2, status: 'uncertified', loop_unresolved: 1, coverage: coverage(WORD_ROW) },
      parkedRun({ exit_code: null, uncertified: true }),
      { seed: 16 },
      { kind: 'decision', by: 'person', call: call('lyric_grade', { seed: 16 }) },
      { draft: REWRITTEN },
    ],
    [
      'a proposal with an unknown outcome, whatever tool answers next',
      started(),
      'lyric_grade',
      { exit_code: 3, next: '<sentence>', next_call: call('lyric_revise', { seed: 16 }) },
      { key: 'seed:16', seed: 16, uncertain_proposal: true, checkpoint: '<checkpoint>' },
      { seed: 16 },
      { kind: 'unknown', by: 'writer', call: call('lyric_revise', { recover_only: true }) },
      null,
    ],
    [
      'a plan whose catalog tool gave no answer: the same plan call again, admitted',
      swept(),
      'lyric_plan',
      { exit_code: 2, refusal: '<why>', plan_refusal: { version: 1, scope: 'repeat' } },
      null,
      { seed: 16, wants: ['lines<=30'] },
      {
        kind: 'next_call',
        by: 'writer',
        call: call('lyric_plan', { seed: 16, wants: ['lines<=30'] }),
      },
      {},
    ],
    [
      'supplied lyrics: a check with a flag',
      EDIT,
      'lyric_check',
      { exit_code: 3, next: '<sentence>', next_call: call('lyric_revise') },
      null,
      {},
      { kind: 'next_call', by: 'writer', call: call('lyric_revise') },
      { draft: LINES },
    ],
    [
      'supplied lyrics: a stop in a session that does not carry the run',
      EDIT,
      'lyric_revise',
      STOP,
      null,
      {},
      { kind: 'decision', by: 'writer', call: call('lyric_revise', { new_run: true }) },
      { draft: REWRITTEN },
    ],
    [
      'supplied lyrics: a pending question',
      EDIT,
      'lyric_revise',
      { exit_code: 4, status: 'awaiting_proposal', ...RUN },
      { args: { draft: LINES, state: '<state>' } },
      {},
      { kind: 'decision', by: 'writer', call: call('lyric_revise') },
      { answer: '<line>' },
    ],
    [
      'supplied lyrics: an uncertified stop is checked again',
      EDIT,
      'lyric_revise',
      { exit_code: 2, status: 'uncertified', loop_unresolved: 0, coverage: coverage(WORD_ROW) },
      null,
      {},
      { kind: 'decision', by: 'writer', call: call('lyric_check') },
      { lines: REWRITTEN },
    ],
  ];
  for (const [what, task, tool, verdict, carried, args, want, sent] of rows) {
    const got = sessionOutcome(structuredClone(task), tool, verdict, carried, args);
    assert.deepEqual(got, want, what);
    // The outcome never shows a run's private id: a session withholds it.
    assert.doesNotMatch(JSON.stringify(got), /run_id|run_revision/, what);
    if (!sent) continue;
    // Sent as named, with the words only the caller can supply: admitted.
    const refusal = creationRefusal(
      structuredClone(task),
      got.call.tool,
      { ...got.call.args, ...sent },
      got.call.tool === 'lyric_revise' && !got.call.args.new_run ? carried : null
    );
    assert.equal(refusal, null, `${what}: the gate admits the named call`);
  }
});

// THE WORD-CHECK FOLLOWS THE PLAN. A new song's calls come in the order sweep,
// plan, word-check, grade. The verdict alone names the next tool in that
// order. A host that keeps receipts names the call its gate admits, so a
// grade reached for under a plan with no word-check is that word-check.
const nextCall = (c) => ({ kind: 'next_call', by: 'writer', call: c });
test('the verdict alone: a kept sweep names the plan, an answered word-check names the grade', () => {
  const sweep = { exit_code: 0, sweep_outcome: 'accepted', accepted_shown: [16, 17] };
  assert.deepEqual(outcomeOf('lyric_sweep', sweep), nextCall(call('lyric_plan')));
  // Answered with no banned pair, and answered naming one.
  for (const exit_code of [0, 3])
    assert.deepEqual(
      outcomeOf('lyric_screen', { exit_code, pairs: [] }),
      nextCall(call('lyric_grade')),
      `exit ${exit_code}`
    );
});

test('a host that keeps receipts: after the plan the call is the word-check, and after the word-check the grade', () => {
  const t = { domain: 'lyrics', phase: 'create' };
  const sweepArgs = { seed_from: 10, count: 10, want: ['lines<=30'] };
  const sweep = { exit_code: 0, sweep_outcome: 'accepted', accepted_shown: [16, 17] };
  recordCreation(t, 'lyric_sweep', sweepArgs, sweep);
  // After the sweep: the plan, with the seed and the sweep's own wants. Sent
  // as named, it is admitted with no word-check on record.
  const planCall = call('lyric_plan', { seed: 16, wants: ['lines<=30'] });
  assert.deepEqual(
    sessionOutcome(structuredClone(t), 'lyric_sweep', sweep, null, sweepArgs),
    nextCall(planCall)
  );
  assert.equal(creationRefusal(t, planCall.tool, structuredClone(planCall.args)), null);
  const p = planReceipt();
  recordCreation(t, 'lyric_plan', planCall.args, p);
  assert.equal(t.workflow.plan?.sha256, p.plan_sha256, 'the plan records with no word-check');
  // After the plan: the word-check, whichever call the verdict itself names
  // (the raw plan's grade, or the word-check a session has already put there).
  for (const named of [call('lyric_grade', { seed: 16 }), call('lyric_screen')]) {
    const verdict = { ...p, next: '<sentence>', next_call: named };
    assert.deepEqual(outcomeOf('lyric_plan', verdict), nextCall(named));
    assert.deepEqual(
      sessionOutcome(structuredClone(t), 'lyric_plan', verdict, null, planCall.args),
      nextCall(call('lyric_screen')),
      `the plan verdict names ${named.tool}`
    );
  }
  // The grade is refused until then. The word-check, sent as named with the
  // words only the caller can supply, is admitted.
  assert.match(
    creationRefusal(structuredClone(t), 'lyric_grade', { seed: 16, draft: LINES }),
    /^CREATION_ORDER: lyric_grade needs one answered lyric_screen under this plan/
  );
  const words = { words: ['<word>', '<word>'] };
  assert.equal(
    creationRefusal(t, 'lyric_screen', { ...call('lyric_screen').args, ...words }),
    null
  );
  const screened = { exit_code: 0, pairs: [] };
  recordCreation(t, 'lyric_screen', words, screened);
  // After the word-check: the grade, with the plan's seed. Sent as named with
  // the draft, it is admitted.
  const afterScreen = sessionOutcome(structuredClone(t), 'lyric_screen', screened, null, words);
  assert.deepEqual(afterScreen, nextCall(call('lyric_grade', { seed: 16 })));
  assert.equal(
    creationRefusal(t, afterScreen.call.tool, { ...afterScreen.call.args, draft: LINES }),
    null
  );
});

// PART 4. A SESSION RECEIPT WITH NO VERDICT. A real session server over a real
// store; only the engine behind it is a stand-in, so an operation can be held
// running, cut off, or refused on purpose. Each receipt's `outcome` is read,
// then the call it names is sent as named and must be admitted.
function storeFor(t, options) {
  const directory = mkdtempSync(join(tmpdir(), 'census-sessions-'));
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  return { directory, store: new JobStore(directory, options) };
}
function withoutSong(session) {
  assert.ok(SONG_SCOPE(songScopeOf(session)));
  const fields = { ...session };
  delete fields.song;
  return fields;
}

async function sessionClient(t, sessions, fault) {
  const server = await buildWorkflowServer({ domain: 'lyrics', sessions });
  const [a, b] = InMemoryTransport.createLinkedPair();
  const client = new Client({ name: 'census-sessions', version: '1' }, { capabilities: {} });
  await server.connect(a);
  await client.connect(b);
  fault?.(b, a);
  t.after(async () => {
    await client.close();
    await server.close();
  });
  return client;
}
const receiptOf = (result) => {
  assert(result.structuredContent, JSON.stringify(result).slice(0, 600));
  return result.structuredContent;
};
const send = async (client, name, args) =>
  receiptOf(await client.callTool({ name, arguments: args }));
// The call an outcome names, sent as named from the session the receipt gives.
const follow = (client, receipt, extra = {}) => {
  const { tool, args } = receipt.outcome.call;
  const session = ['get_operation', 'resume_operation', 'begin_lyrics'].includes(tool)
    ? {}
    : { session_id: receipt.session_id };
  return client.callTool({ name: tool, arguments: { ...session, ...args, ...extra } });
};
const done = (name) => ({ content: [{ type: 'text', text: `<${name} result>` }] });

function recoverySweep(tag) {
  const { seed_from, count } = LYRIC_TOOL_SCHEMAS.lyric_sweep;
  return JSON.parse(
    execFileSync(
      'python3',
      [
        '-B',
        '-c',
        `
import json, random, sys
from quality import corpus_lines
rng = random.Random(f"{corpus_lines.seed()}/{sys.argv[1]}")
bounds = json.loads(sys.argv[2])
print(json.dumps({key: rng.randint(*span) for key, span in bounds.items()}))
`,
        tag,
        JSON.stringify({
          seed_from: [seed_from.minValue, seed_from.maxValue],
          count: [count.minValue, count.maxValue],
        }),
      ],
      { cwd: fileURLToPath(new URL('../lyric-harness/', import.meta.url)), encoding: 'utf8' }
    )
  );
}

async function checkLostSessionReplies(t) {
  const dropOnce = (transport, matches) => {
    const transmit = transport.send.bind(transport);
    let dropped;
    const lost = new Promise((resolve) => {
      dropped = resolve;
    });
    let removed = false;
    transport.send = async (message, options) => {
      if (!removed && matches(message)) {
        removed = true;
        dropped(message);
        return;
      }
      return transmit(message, options);
    };
    return lost;
  };
  const noReply = async (client, tool, args, lost) => {
    const result = assert.rejects(client.callTool({ name: tool, arguments: args }), /closed/i);
    const message = await lost;
    await client.close();
    await result;
    return message;
  };
  const isResult = (message) => Object.hasOwn(message, 'result');
  await t.test(
    'a completed opening reply is lost before the song has ever been used',
    async (u) => {
      let now = Date.now();
      const { store, directory } = storeFor(u, { now: () => now });
      const execute = u.mock.fn(executeNative);
      const drawSweepStart = u.mock.fn(() => recoverySweep(u.name).seed_from);
      const drawSweepCount = u.mock.fn(sweepCount);
      const sessions = new WorkflowSessions({ store, execute, drawSweepStart, drawSweepCount });
      let lost;
      const first = await sessionClient(u, sessions, (_fromClient, fromServer) => {
        lost = dropOnce(fromServer, isResult);
      });
      const opening = await noReply(first, 'begin_lyrics', {}, lost);
      const unusedId = receiptOf(opening.result).operation_id;
      // Read the durable bytes before retry, not merely the server's hidden response.
      const unused = JSON.parse(readFileSync(join(directory, `${unusedId}.json`), 'utf8'));
      assert.equal(unused.state, 'completed');
      assert.equal(unused.successor_id ?? null, null);
      assert.deepEqual(
        withoutSong(unused.response.body.session),
        withoutSong(sessions.fresh('lyrics'))
      );
      assert.equal(execute.mock.callCount(), 0);
      assert.equal(drawSweepStart.mock.callCount(), 0);
      assert.equal(drawSweepCount.mock.callCount(), 0);
      now += 1;
      const retry = await sessionClient(u, sessions);
      const fresh = await send(retry, 'begin_lyrics', {});
      assert.notEqual(fresh.session_id, unusedId);
      const newer = store.get(fresh.operation_id);
      assert.notEqual(
        songScopeOf(unused.response.body.session),
        songScopeOf(newer.response.body.session)
      );
      now += SONG_IDLE_MS - 1;
      store.prune();
      assert.equal(store.get(unusedId), null);
      assert.throws(() => readFileSync(join(directory, `${unusedId}.json`)), { code: 'ENOENT' });
      assert.equal(store.get(fresh.operation_id).state, 'completed');
      const sweep = await send(retry, 'lyric_sweep', { session_id: fresh.session_id });
      await sessions.wait(sweep.operation_id);
      const verified = await send(retry, 'get_operation', { operation_id: sweep.operation_id });
      assert.equal(verified.status, 'completed');
      assert.ok(verified.session_id);
      assert.equal(verdictOf(verified.tool_result).exit_code, 0);
      const outcome = verified.outcome ?? verdictOf(verified.tool_result).outcome;
      assert.equal(outcome.call.tool, 'lyric_plan');
      const plan = receiptOf(await follow(retry, { ...verified, outcome }));
      await sessions.wait(plan.operation_id);
      const planned = await send(retry, 'get_operation', { operation_id: plan.operation_id });
      assert.equal(planned.status, 'completed');
      assert.equal(verdictOf(planned.tool_result).exit_code, 0);
      assert.equal(execute.mock.callCount(), 2);
      assert.equal(drawSweepStart.mock.callCount(), 1);
      assert.equal(drawSweepCount.mock.callCount(), 1);
    }
  );
  await t.test(
    'known-session retry crosses a lost request and a lost response without replaying work',
    async (u) => {
      const { store } = storeFor(u);
      const execute = u.mock.fn(async (session, _name, args) => ({
        session,
        result: completeEmptySweep(session.native.task, args),
      }));
      const sessions = new WorkflowSessions({ store, execute });
      const start = await sessionClient(u, sessions);
      const opened = await send(start, 'begin_lyrics', {});
      const args = { session_id: opened.session_id, ...recoverySweep(u.name) };
      let lostRequest;
      const before = await sessionClient(u, sessions, (fromClient) => {
        lostRequest = dropOnce(fromClient, (message) => message.method === 'tools/call');
      });
      await noReply(before, 'lyric_sweep', args, lostRequest);
      assert.equal(store.get(opened.operation_id).successor_id ?? null, null);
      assert.equal(execute.mock.callCount(), 0);

      let lostResponse;
      const after = await sessionClient(u, sessions, (_fromClient, fromServer) => {
        lostResponse = dropOnce(fromServer, isResult);
      });
      const response = await noReply(after, 'lyric_sweep', args, lostResponse);
      const successor = store.get(opened.operation_id).successor_id;
      assert.equal(receiptOf(response.result).operation_id, successor);
      await sessions.wait(successor);

      const retry = await sessionClient(u, sessions);
      for (let i = 0; i < 2; i++)
        assert.equal((await send(retry, 'lyric_sweep', args)).operation_id, successor);
      const conflicting = await retry.callTool({
        name: 'lyric_sweep',
        arguments: { ...args, seed_from: nextSweepStart(args.seed_from + 1) },
      });
      assert.equal(conflicting.isError, true);
      assert.match(conflicting.content.map((block) => block.text).join(' '), /STALE_SESSION/);
      assert.equal(
        (await send(retry, 'get_operation', { operation_id: successor })).status,
        'completed'
      );
      assert.equal(execute.mock.callCount(), 1);
    }
  );
}

test('a running operation is read again and never sent again; a dropped connection reads it too', async (t) => {
  await checkLostSessionReplies(t);
  let release;
  const gate = new Promise((resolve) => {
    release = resolve;
  });
  let dispatched = 0;
  const drawnReplacement = recoverySweep(t.name + '/replacement').seed_from;
  const sessions = new WorkflowSessions({
    store: storeFor(t).store,
    drawSweepReplacementStart: () => drawnReplacement,
    execute: async (session, name) => {
      dispatched++;
      await gate;
      return { session, result: done(name) };
    },
  });
  let client = await sessionClient(t, sessions);
  const opened = await send(client, 'begin_lyrics', {});
  const sweep = { session_id: opened.session_id, ...recoverySweep(t.name) };
  const queued = await send(client, 'lyric_sweep', sweep);
  assert.equal(queued.status, 'pending');
  const poll = {
    kind: 'next_call',
    by: 'writer',
    call: { tool: 'get_operation', args: { operation_id: queued.operation_id } },
  };
  assert.deepEqual(queued.outcome, poll);
  const parent = await send(client, 'get_operation', { operation_id: opened.operation_id });
  assert.deepEqual(parent.outcome, poll);
  assert.equal(receiptOf(await follow(client, parent)).operation_id, queued.operation_id);
  // The same call sent twice is the same operation, still to be read.
  const twice = await send(client, 'lyric_sweep', sweep);
  assert.equal(twice.operation_id, queued.operation_id);
  assert.deepEqual(twice.outcome, poll);
  // Followed while it runs: admitted, and it says the same again.
  const reading = receiptOf(await follow(client, queued));
  assert.equal(reading.status, 'pending');
  assert.match(
    reading.note,
    /pending.*Poll get_operation.*finished_clean.*exit_code 0.*certified true/
  );
  assert.deepEqual(reading.outcome, poll);
  // The connection drops; the operation finishes; the named read still works.
  await client.close();
  release();
  await sessions.wait(queued.operation_id);
  client = await sessionClient(t, sessions);
  const finished = receiptOf(await follow(client, queued));
  assert.equal(finished.status, 'completed');
  assert.equal(finished.session_id, queued.operation_id);
  const old = sessions.store.get(queued.operation_id);
  const end = sweep.seed_from + sweep.count;
  const replacementFrom =
    drawnReplacement < end && sweep.seed_from < drawnReplacement + sweep.count
      ? nextSweepStart(end)
      : drawnReplacement;
  const replacementArgs = { seed_from: replacementFrom, count: sweep.count };
  assert.deepEqual(finished.outcome, nextCall(call('lyric_sweep', replacementArgs)));
  assert.equal(finished.tool_result, undefined);
  assert(replacementFrom >= end || replacementFrom + sweep.count <= sweep.seed_from);
  assert.equal(dispatched, 1, 'the work ran once');
  // WHEN THE HOST FAILS A CALL the server cannot speak, so the step is in what
  // an agent has already read: the description of the tool that reads an
  // operation. (Not the session guide: a host shows its first 4,096
  // characters, and they are full.) The step is the same call again. It is
  // that operation, finished or not, and the work is not run a second time.
  const tools = (await client.listTools()).tools;
  const described = tools.find((x) => x.name === 'get_operation');
  for (const text of [client.getInstructions(), described.description])
    assert.doesNotMatch(text, /stop and ask|outcome\.by is writer, resolve decisions/i);
  for (const text of [
    client.getInstructions(),
    tools.find((x) => x.name === 'lyric_grade').description,
  ])
    assert.match(text, /finished_clean, exit_code 0 and certified true/);
  assert.match(
    tools.find((x) => x.name === 'lyric_grade').description,
    /session restores the recorded plan declarations.*Without a session repeat/
  );
  assert.ok(
    described.description.includes(
      'If the reply to begin_lyrics was lost before you received a session_id, repeat begin_lyrics with the same phase. If a later call lost its reply, send the same call with the same session_id and arguments. A call that was queued is answered with that same operation and is never run twice.'
    ),
    described.description
  );
  const again = await send(client, 'lyric_sweep', sweep);
  assert.equal(again.operation_id, queued.operation_id);
  assert.equal(again.status, 'completed');
  const recovered = await send(client, 'get_operation', { operation_id: opened.operation_id });
  assert.deepEqual(recovered.outcome, poll);
  assert.deepEqual(receiptOf(await follow(client, recovered)), finished);
  assert.equal(dispatched, 1, 'the work still ran once');

  // The lost result, not the lost connection, admits one separately bound
  // window. Nothing above dispatches it while reading the original receipt.
  const replacement = receiptOf(await follow(client, finished));
  assert.notEqual(replacement.operation_id, queued.operation_id);
  const admitted = sessions.store.get(replacement.operation_id);
  assert.equal(admitted.intent.continuation_id, queued.operation_id);
  assert.equal(admitted.intent.sweep_replaces, old.digest);
  assert.equal(admitted.intent.effective_seed_from, replacementFrom);
  assert.equal(admitted.intent.effective_count, sweep.count);
  await sessions.wait(replacement.operation_id);
  assert.equal(dispatched, 2, 'the new window ran once after the original was read');
});

test('an interrupted operation is resumed only when that is safe', async (t) => {
  await t.test(
    'an interrupted opening, retired writer or incompatible engine reopens in phase',
    checkInterruptedReopen
  );
  // Resumable: a receipt written before dispatch is what a crash leaves.
  const { store, directory } = storeFor(t);
  let sessions = new WorkflowSessions({
    store,
    execute: async (session, name) => ({ session, result: done(name) }),
  });
  const opened = sessions.open('lyrics');
  const parent = store.get(opened.session_id);
  const cut = 'c'.repeat(64);
  store.begin(
    cut,
    {
      request_id: cut,
      continuation_id: opened.session_id,
      integration: parent.intent.integration,
      action: { tool: 'lyric_sweep', arguments: { seed_from: 1, count: 1 }, resumed: false },
    },
    {},
    { session: parent.response.body.session }
  );
  sessions = new WorkflowSessions({
    store: new JobStore(directory),
    execute: async (session, _name, args) => ({
      session,
      result: completeEmptySweep(session.native.task, args),
    }),
  });
  let client = await sessionClient(t, sessions);
  const safe = await send(client, 'get_operation', { operation_id: cut });
  assert.equal(safe.status, 'interrupted');
  assert.equal(safe.resumable, true);
  assert.deepEqual(safe.outcome, {
    kind: 'next_call',
    by: 'writer',
    call: { tool: 'resume_operation', args: { operation_id: cut } },
  });
  const resumed = receiptOf(await follow(client, safe));
  await sessions.wait(resumed.operation_id);
  assert.equal(
    (await send(client, 'get_operation', { operation_id: resumed.operation_id })).status,
    'completed'
  );

  // Not resumable: a revise cut off with no safe position. The writer chooses
  // the draft to keep; the call that takes it is named per kind of session.
  for (const [phase, call, extra] of [
    ['create', { tool: 'lyric_grade', args: {} }, { seed: 1, draft: ['<line>'] }],
    ['edit', { tool: 'lyric_revise', args: { new_run: true } }, { draft: ['<line>'] }],
  ]) {
    let lost = true;
    const cutting = new WorkflowSessions({
      store: storeFor(t).store,
      execute: async (session, name) => {
        if (name === 'lyric_revise' && lost) {
          lost = false;
          throw new Error('connection lost');
        }
        return { session, result: done(name) };
      },
    });
    client = await sessionClient(t, cutting);
    const begun = await send(client, 'begin_lyrics', { phase });
    const revise = await send(client, 'lyric_revise', {
      session_id: begun.session_id,
      draft: ['<line>'],
      ...(phase === 'create' ? { seed: 1 } : {}),
    });
    await cutting.wait(revise.operation_id);
    const read = await send(client, 'get_operation', { operation_id: revise.operation_id });
    assert.equal(read.status, 'interrupted', phase);
    assert.equal(read.resumable, false, phase);
    assert.deepEqual(read.outcome, { kind: 'decision', by: 'writer', call }, phase);
    const next = await follow(client, read, extra);
    assert.notEqual(next.isError, true, `${phase}: ${JSON.stringify(next).slice(0, 400)}`);
    assert.equal(receiptOf(next).status, 'pending', phase);
  }

  // A writer request that may already have been charged: read, never repeat.
  const uncertain = new WorkflowSessions({
    store: storeFor(t).store,
    execute: async () => {
      requestContext().onCheckpoint({
        version: 1,
        status: 'proposing',
        input_draft: ['<line>'],
        accepted_lines: ['<accepted line>'],
        answered: { propose: [], propose_group: [] },
        connector_declarations: { seed: 1, writer: 'interview' },
        connector_semantic_identity: continuationSemanticIdentity(),
      });
      requestContext().onProposerUsage({ in_flight: true });
      throw new Error('connection lost after the writer request was sent');
    },
  });
  client = await sessionClient(t, uncertain);
  const held = await send(client, 'begin_lyrics', { phase: 'edit' });
  const op = await send(client, 'lyric_revise', {
    session_id: held.session_id,
    draft: ['<line>'],
  });
  await uncertain.wait(op.operation_id);
  const unknown = await send(client, 'get_operation', { operation_id: op.operation_id });
  assert.equal(unknown.status, 'interrupted');
  assert.equal(unknown.uncertain_proposal, true);
  assert.equal(unknown.resumable, false);
  const phase = uncertain.record(held.session_id, 'lyrics').session.task.phase;
  assert.deepEqual(unknown.outcome, nextCall(call('lyric_revise', { recover_only: true })));
  const record = receiptOf(await follow(client, unknown));
  assert.deepEqual(record.accepted_draft, ['<accepted line>']);
  assert.equal(record.uncertain_proposal, true);
  assert.deepEqual(
    JSON.parse(record.tool_result.content[0].text).final_draft,
    unknown.accepted_draft
  );
  assert.deepEqual(record.outcome, nextCall(call('begin_lyrics', { phase })));
  const fresh = receiptOf(await follow(client, record));
  assert.deepEqual(
    withoutSong(uncertain.record(fresh.session_id, 'lyrics').session),
    withoutSong(uncertain.fresh('lyrics', { phase }))
  );
  assert.equal(uncertain.store.get(op.operation_id).successor_id, undefined);
  await t.test(
    'a latched write is read until restart and uncertainty without a journal never replays',
    checkLatch
  );
  await t.test(
    'a latched revision exports after restart and fresh native work certifies',
    checkLatchedRevisionArtifact
  );
});

async function checkLatch(t) {
  const { store, directory } = storeFor(t);
  const execute = t.mock.fn(async () => {
    requestContext().onProposerUsage({ in_flight: true });
    throw new Error();
  });
  const sessions = new WorkflowSessions({ store, execute });
  const client = await sessionClient(t, sessions);
  const opened = await send(client, 'begin_lyrics', {});
  const pending = await send(client, 'lyric_revise', { session_id: opened.session_id });
  const { operation_id } = pending;
  await sessions.wait(operation_id);
  store.failedCompletion(operation_id, new Error(t.name));
  const read = await send(client, 'get_operation', { operation_id });
  assert.equal(
    store.publicRecord(store.get(operation_id)).persistence_error,
    'Persistence failed; no new work is admitted.'
  );
  assert.ok(Number.isFinite(pending.retry_after_seconds) && pending.retry_after_seconds > 0);
  assert.equal(read.retry_after_seconds, pending.retry_after_seconds);
  assert.equal(
    read.note,
    'The operation store cannot accept work right now. Read this same operation with get_operation after the retry interval; do not resend the write.'
  );
  const blocked = await client.callTool({ name: 'begin_lyrics', arguments: {} });
  assert.equal(blocked.isError, true);
  assert.equal(execute.mock.callCount(), 1);
  assert.deepEqual(read.outcome, {
    kind: 'unknown',
    by: 'writer',
    call: call('get_operation', { operation_id }),
  });
  assert.deepEqual(receiptOf(await follow(client, read)), read);
  const current = new WorkflowSessions({ store: new JobStore(directory), execute });
  const after = await sessionClient(t, current);
  const recovered = receiptOf(await follow(after, read));
  assert.equal(recovered.uncertain_proposal, true);
  assert.equal(recovered.note, undefined);
  assert.equal(recovered.retry_after_seconds, undefined);
  assert.deepEqual(
    recovered.outcome,
    nextCall(call('begin_lyrics', { phase: current.fresh('lyrics').task.phase }))
  );
  const fresh = receiptOf(await follow(after, recovered));
  assert.deepEqual(
    withoutSong(current.record(fresh.session_id, 'lyrics').session),
    withoutSong(current.fresh('lyrics'))
  );
  assert.equal(execute.mock.callCount(), 1);
}

async function checkLatchedRevisionArtifact(t) {
  const { store, directory } = storeFor(t);
  // Sample one pair through the corpus drawer's default relation. The native
  // recovery receipt supplies the actual mandate; the fixture doesn't pick it.
  const [draft] = JSON.parse(
    execFileSync(
      'python3',
      [
        '-B',
        '-c',
        `
import json, sys
from quality import corpus_lines
where = corpus_lines.filter_from(letters=True, is_readable=True, plain=True)
print(json.dumps(corpus_lines.draw_pairs(1, sys.argv[1], where=where,
                                         spread=True, unlike_spelling=True)))
`,
        t.name,
      ],
      { cwd: fileURLToPath(new URL('../lyric-harness/', import.meta.url)), encoding: 'utf8' }
    )
  );
  let mandate;
  const execute = t.mock.fn(async (session, name, args) => {
    if (name !== 'lyric_revise') return executeNative(session, name, args);
    requestContext().onCheckpoint({
      version: 1,
      status: 'proposing',
      input_draft: draft,
      accepted_lines: draft,
      proposals: [],
      answered: { propose: [], propose_group: [] },
      connector_declarations: { ...mandate, writer: 'interview' },
      connector_semantic_identity: continuationSemanticIdentity(),
    });
    requestContext().onProposerUsage({ in_flight: true });
    throw new Error('fixture persistence interruption');
  });
  const sessions = new WorkflowSessions({ store, execute });
  const client = await sessionClient(t, sessions);
  const opened = await send(client, 'begin_lyrics', { phase: 'edit' });
  const prior = await send(client, 'lyric_recover', {
    session_id: opened.session_id,
    lines: draft,
  });
  await sessions.wait(prior.operation_id);
  const retained = store.get(prior.operation_id);
  assert.equal(retained.state, 'completed');
  const recoveredMandate = verdictOf(retained.response.body.result)?.mandate;
  assert.ok(recoveredMandate?.groups, 'native recover returned a nonempty group mandate');
  mandate = { groups: LYRIC_TOOL_SCHEMAS.lyric_revise.groups.parse(recoveredMandate.groups) };
  const revise = await send(client, 'lyric_revise', {
    session_id: prior.operation_id,
    draft,
    ...mandate,
  });
  await sessions.wait(revise.operation_id);
  await client.close();
  store.failedCompletion(revise.operation_id, new Error(t.name));
  const latched = await sessionClient(t, sessions);
  const read = await send(latched, 'get_operation', { operation_id: revise.operation_id });
  assert.ok(Number.isFinite(revise.retry_after_seconds) && revise.retry_after_seconds > 0);
  assert.equal(read.retry_after_seconds, revise.retry_after_seconds);
  assert.equal(read.resumable, false);
  assert.equal(receiptOf(await follow(latched, read)).operation_id, revise.operation_id);
  assert.equal(execute.mock.callCount(), 2);
  const current = new WorkflowSessions({ store: new JobStore(directory) });
  const after = await sessionClient(t, current);
  const known = await send(after, 'get_operation', { operation_id: prior.operation_id });
  assert.equal(known.status, 'completed');
  assert.equal(known.tool_error, undefined);
  assert.equal(known.successor_id, revise.operation_id);
  const recovered = receiptOf(await follow(after, read));
  assert.equal(recovered.operation_id, revise.operation_id);
  assert.equal(recovered.retry_after_seconds, undefined);
  assert.deepEqual(recovered.outcome, nextCall(call('lyric_revise', { recover_only: true })));
  const exported = receiptOf(await follow(after, recovered));
  assert.deepEqual(JSON.parse(exported.tool_result.content[0].text).final_draft, draft);
  assert.deepEqual(exported.outcome, nextCall(call('begin_lyrics', { phase: 'edit' })));
  const fresh = receiptOf(await follow(after, exported));
  const written = await send(after, 'lyric_revise', {
    session_id: fresh.session_id,
    draft,
    ...mandate,
    attempts: 0,
  });
  await current.wait(written.operation_id);
  const final = await send(after, 'get_operation', { operation_id: written.operation_id });
  const verdict = verdictOf(final.tool_result);
  assert.equal(verdict?.exit_code, 0, JSON.stringify(verdict));
  assert.equal(verdict.status, 'finished_clean');
  assert.equal(verdict.certified, true);
  assert.equal(current.store.get(revise.operation_id).successor_id, undefined);
  assert.equal(execute.mock.callCount(), 2);
}

async function checkOmittedStart(t) {
  const { store, directory } = storeFor(t);
  const start = recoverySweep(t.name).seed_from;
  const replacement = recoverySweep(sha(t.name)).seed_from;
  const original = new WorkflowSessions({
    store,
    drawSweepStart: () => start,
    execute: () => new Promise(() => {}),
  });
  const client = await sessionClient(t, original);
  const opened = await send(client, 'begin_lyrics', {});
  const { operation_id } = await send(client, 'lyric_sweep', { session_id: opened.session_id });
  const old = store.get(operation_id);
  assert.equal(old.intent.effective_seed_from, start);
  old.checkpoint.session.semantic_identity = sha(old.checkpoint.session.semantic_identity);
  store.write(old);
  const current = new WorkflowSessions({
    store: new JobStore(directory),
    drawSweepStart: () => replacement,
    execute: async (session, name) => ({ session, result: done(name) }),
  });
  const after = await sessionClient(t, current);
  const read = await send(after, 'get_operation', { operation_id });
  assert.deepEqual(read.outcome, nextCall(call('lyric_sweep')));
  const fresh = receiptOf(await follow(after, read));
  await current.wait(fresh.operation_id);
  const { intent } = current.store.get(fresh.operation_id);
  assert.deepEqual(intent.action.arguments, {});
  assert.notEqual(start, replacement);
  assert.equal(intent.effective_seed_from, replacement);
  assert.equal(
    intent.effective_count,
    sweepCount(replacement, LYRIC_TOOL_SCHEMAS.lyric_sweep.count)
  );
}

test('an interrupted sweep crosses engines with only the submitted inputs', async (t) => {
  await t.test('an omitted window stays omitted across an engine change', checkOmittedStart);
  const { store, directory } = storeFor(t);
  const original = new WorkflowSessions({ store, execute: () => new Promise(() => {}) });
  const client = await sessionClient(t, original);
  const opened = await send(client, 'begin_lyrics', {});
  const args = recoverySweep(t.name);
  const op = await send(client, 'lyric_sweep', { session_id: opened.session_id, ...args });
  const record = store.get(op.operation_id);
  const before = record.checkpoint.session;
  before.semantic_identity = sha(before.semantic_identity);
  const [setting] = await automaticFormCandidates(args);
  recordCreation(before.native.task, 'lyric_sweep', args, {
    exit_code: 0,
    accepted_shown: [args.seed_from],
    catalog_selection: catalogSelection({ song_form: setting }),
  });
  assert.ok(before.native.task.workflow.sweeps.length);
  store.write(record);
  const seen = [];
  const current = new WorkflowSessions({
    store: new JobStore(directory),
    execute: async (session, name, input) => {
      seen.push({ session, name, input });
      return executeNative(session, name, input);
    },
  });
  const after = await sessionClient(t, current);
  const read = await send(after, 'get_operation', { operation_id: op.operation_id });
  assert.equal(read.resumable, false);
  assert.deepEqual(read.outcome, nextCall(call('lyric_sweep', args)));
  const changed = await after.callTool({
    name: 'lyric_sweep',
    arguments: { session_id: read.session_id, ...stated(args) },
  });
  assert.equal(changed.isError, true);
  assert.match(changed.content[0].text, /CONTINUATION_MIGRATION_REQUIRED/);
  const replacement = receiptOf(await follow(after, read));
  assert.equal(receiptOf(await follow(after, read)).operation_id, replacement.operation_id);
  await current.wait(replacement.operation_id);
  const completed = receiptOf(await follow(after, replacement));
  assert.equal(completed.status, 'completed');
  assert.equal(completed.tool_error, undefined);
  const result = JSON.parse(completed.tool_result.content.at(-1).text);
  assert.equal(result.exit_code, 0);
  assert.equal(result.window.seed_from, args.seed_from);
  assert.equal(result.window.count, args.count);
  assert.deepEqual(
    seen.map(({ session, ...rest }) => ({ ...rest, session: withoutSong(session) })),
    [
      {
        session: {
          ...withoutSong(current.fresh('lyrics')),
          sweep_start_origin: 'given',
          given_sweep_count: args.count,
        },
        name: 'lyric_sweep',
        input: args,
      },
    ]
  );
  await t.test('a failed screen keeps its plan and never supplies the failed words', async (t) => {
    const plan = receiptOf(await follow(after, { ...completed, outcome: result.outcome }));
    await current.wait(plan.operation_id);
    const planned = await send(after, 'get_operation', { operation_id: plan.operation_id });
    assert.equal(planned.tool_error, undefined);
    const task = current.record(planned.session_id, 'lyrics').session.native.task;
    const { lines, request, sha256 } = task.workflow.plan;
    const schema = (await after.listTools()).tools.find(({ name }) => name === 'lyric_screen')
      .inputSchema.properties;
    const words = {
      n: schema.words.minItems,
      wordList: true,
      letters: true,
      maxChars: schema.words.items.maxLength,
    };
    const samples = drawBatch({
      first: { ...words, tag: t.name },
      second: { ...words, tag: t.name + sha256 },
      later: { ...words, tag: sha256 + t.name },
      draft: { n: lines, tag: sha256, plain: true },
    });
    const failed = samples.first.words.map((row) => row.word);
    const replacement = samples.second.words.map((row) => row.word);
    const later = samples.later.words.map((row) => row.word);
    assert.notDeepEqual(failed, replacement);
    const draft = samples.draft.lines.map((row) => row.line);
    const faults = new WorkflowSessions({
      store: current.store,
      execute: async (session, name, args) => {
        if (name === 'lyric_revise') throw new Error();
        if (name !== 'lyric_screen' || sha(args.words) === sha(replacement))
          return executeNative(session, name, args);
        const verdict = _verdictInternals.verdictOf({ code: 1, stdout: '', stderr: '' });
        recordCreation(session.native.task, name, args, verdict);
        return {
          session,
          result: withOutcome(name, { content: [{ type: 'text', text: JSON.stringify(verdict) }] }),
        };
      },
    });
    const c = await sessionClient(t, faults);
    const settle = async (op) => {
      await faults.wait(op.operation_id);
      const answer = await send(c, 'get_operation', { operation_id: op.operation_id });
      assert.equal(answer.tool_error, undefined);
      return answer;
    };
    const screen = async (session_id, words) =>
      settle(await send(c, 'lyric_screen', { session_id, words }));
    const retry = await screen(planned.session_id, failed);
    assert.deepEqual(retry.outcome, nextCall(call('lyric_screen')));
    assert.deepEqual(JSON.parse(retry.tool_result.content.at(-1).text).outcome, retry.outcome);
    assert.ok(
      retry.note &&
        creationRefusal(
          faults.record(retry.session_id, 'lyrics').session.native.task,
          'lyric_grade',
          { seed: request.seed }
        ).includes(retry.note)
    );
    const answered = await settle(receiptOf(await follow(c, retry, { words: replacement })));
    const kept = current.store.get(answered.operation_id);
    const prior = kept.response.body.session.native.task;
    assert.deepEqual(prior.workflow.screen.words, replacement);
    recordCreation(
      prior,
      'lyric_grade',
      { seed: request.seed, draft },
      gradeReceipt({ plan_sha256: sha256 }, draft)
    );
    assert.deepEqual(prior.workflow.grade.draft, draft);
    current.store.write(kept);
    const graded = await screen(answered.session_id, later);
    assert.deepEqual(graded.outcome, nextCall(call('lyric_revise', { seed: request.seed })));
    const cut = await settle(receiptOf(await follow(c, graded)));
    assert.equal(cut.status, 'interrupted');
    const interrupted = current.store.get(cut.operation_id);
    interrupted.checkpoint.accepted_lines = draft;
    current.store.write(interrupted);
    const get = () => send(c, 'get_operation', { operation_id: cut.operation_id });
    assert.deepEqual(
      (await get()).outcome,
      nextCall(call('lyric_grade', { seed: request.seed, draft }))
    );
    interrupted.checkpoint.accepted_lines = draft.slice(1);
    current.store.write(interrupted);
    const fresh = nextCall(call('begin_lyrics', { phase: task.phase }));
    assert.deepEqual((await get()).outcome, fresh);
    const saved = interrupted.checkpoint.session;
    saved.semantic_identity = sha(saved.semantic_identity);
    saved.recovery = JSON.stringify({ accepted_lines: draft });
    current.store.write(interrupted);
    const archived = await get();
    assert.deepEqual(archived.outcome, nextCall(call('lyric_revise', { recover_only: true })));
    const exported = receiptOf(await follow(c, archived));
    assert.deepEqual(JSON.parse(exported.tool_result.content[0].text).final_draft, draft);
    assert.deepEqual(exported.outcome, fresh);
  });
});

async function sessionPhases(client) {
  const begin = (await client.listTools()).tools.find((tool) => tool.name === 'begin_lyrics');
  const phases = begin.inputSchema.properties.phase.enum;
  assert.ok(phases.length);
  return phases;
}

async function checkInterruptedReopen(t) {
  const { store, directory } = storeFor(t);
  const original = new WorkflowSessions({ store, execute: () => new Promise(() => {}) });
  const before = await sessionClient(t, original);
  const cases = [];
  const writers = new Set([..._verdictInternals.WRITERS, null, undefined]);
  writers.delete(original.fresh('lyrics').writer);
  async function interrupt(phase, tool, args, change) {
    const opened = await send(before, 'begin_lyrics', { phase });
    const { operation_id, status } = await send(before, tool, {
      session_id: opened.session_id,
      ...args,
    });
    assert.equal(status, 'pending');
    const record = store.get(operation_id);
    change(record.checkpoint.session);
    store.write(record);
    cases.push({ phase, operation_id, parent: opened.operation_id });
  }
  const incompatible = (session) => {
    session.semantic_identity = sha(session.semantic_identity);
  };
  const sweep = recoverySweep(t.name);
  const creation = original.fresh('lyrics').task.phase;
  for (const phase of await sessionPhases(before)) {
    const cut = t.mock.method(store, 'complete', () => {});
    const opening = await send(before, 'begin_lyrics', { phase });
    cut.mock.restore();
    assert.equal(opening.status, 'pending');
    cases.push({ phase, operation_id: opening.operation_id });
    await interrupt(phase, 'lyric_revise', {}, incompatible);
    for (const writer of writers) {
      const retired = (session) => {
        session.writer = writer;
      };
      await interrupt(phase, 'lyric_revise', {}, retired);
      if (phase === creation) await interrupt(phase, 'lyric_sweep', sweep, retired);
    }
  }
  await interrupt(creation, 'lyric_plan', { seed: sweep.seed_from }, incompatible);
  const execute = t.mock.fn();
  const current = new WorkflowSessions({ store: new JobStore(directory), execute });
  const after = await sessionClient(t, current);
  for (const { operation_id, phase, parent } of cases) {
    const read = await send(after, 'get_operation', { operation_id });
    assert.equal(read.status, 'interrupted');
    assert.equal(read.resumable, false);
    assert.deepEqual(read.outcome, nextCall(call('begin_lyrics', { phase })));
    if (parent) {
      const previous = await send(after, 'get_operation', { operation_id: parent });
      assert.deepEqual(previous.outcome, nextCall(call('get_operation', { operation_id })));
      assert.deepEqual(receiptOf(await follow(after, previous)), read);
    } else {
      assert.equal(read.tool, undefined);
      assert.deepEqual(
        (await send(after, 'resume_operation', { operation_id })).outcome,
        read.outcome
      );
    }
    const fresh = receiptOf(await follow(after, read));
    assert.equal(fresh.status, 'completed');
    assert.notEqual(fresh.operation_id, operation_id);
    assert.deepEqual(
      withoutSong(current.record(fresh.session_id, 'lyrics').session),
      withoutSong(current.fresh('lyrics', { phase }))
    );
  }
  assert.equal(execute.mock.callCount(), 0);
}

async function checkDrawnFault(t) {
  const initial = recoverySweep(t.name).seed_from;
  const replacement = recoverySweep(sha(t.name)).seed_from;
  assert.notEqual(initial, replacement);
  for (const persistent of [false, true]) {
    const starts = [initial, replacement];
    const seen = [];
    const sessions = new WorkflowSessions({
      store: storeFor(t).store,
      drawSweepStart: () => starts.shift(),
      execute: async (session, name, args) => {
        seen.push(args.seed_from);
        if (!persistent && args.seed_from !== initial) return executeNative(session, name, args);
        const verdict = _verdictInternals.verdictOf({ code: 1, stdout: '', stderr: '' });
        return {
          session,
          result: withOutcome(name, { content: [{ type: 'text', text: JSON.stringify(verdict) }] }),
        };
      },
    });
    const c = await sessionClient(t, sessions);
    const fresh = nextCall(call('begin_lyrics', { phase: sessions.fresh('lyrics').task.phase }));
    const run = async ({ session_id }) => {
      const { operation_id } = await send(c, 'lyric_sweep', { session_id });
      assert.equal((await send(c, 'lyric_sweep', { session_id })).operation_id, operation_id);
      await sessions.wait(operation_id);
      return send(c, 'get_operation', { operation_id });
    };
    const first = await run(await send(c, 'begin_lyrics', {}));
    assert.deepEqual(first.outcome, fresh);
    const second = await run(receiptOf(await follow(c, first)));
    assert.deepEqual(seen, [initial, replacement]);
    if (persistent) {
      assert.deepEqual(second.outcome, fresh);
      assert.equal(receiptOf(await follow(c, second)).status, 'completed');
    } else assert.equal(JSON.parse(second.tool_result.content.at(-1).text).exit_code, 0);
  }
}

function assertCleanOpening(read, phase, previouslyUnrouted) {
  assert.deepEqual(read.outcome, nextCall(call('begin_lyrics', { phase })));
  assert.deepEqual(JSON.parse(read.tool_result.content.at(-1).text).outcome, read.outcome);
  assert.equal(
    read.note,
    'No result from the failed call was kept' +
      (previouslyUnrouted ? ' or replayed' : '') +
      ". Call begin_lyrics in the same phase and continue from the person's original request."
  );
}

async function checkStartOrigin(t, { given, continuation, manual, legacy }) {
  const drawn = recoverySweep(t.name);
  console.log(JSON.stringify({ origin: t.name, drawn }));
  const { seed_from } = drawn;
  const { store } = storeFor(t, { maxPayloadRecords: 2 });
  let refuse = continuation;
  const sessions = new WorkflowSessions({
    store,
    drawSweepStart: () => seed_from,
    execute: async (session, name, args) => {
      const v = refuse
        ? {
            exit_code: 2,
            sweep_outcome: 'planner refused every seed',
            ...emptyTally(args.count),
            window: { ...args, next_seed_from: nextSweepStart(args.seed_from + args.count) },
          }
        : _verdictInternals.verdictOf({ code: 1, stdout: '', stderr: '' });
      const task = session.native.task;
      recordCreation(task, name, args, v);
      // As executeNative and the client do together: a count the program drew is not copied
      // into the next call.
      const sent = { ...args };
      if (name === 'lyric_sweep' && session.given_sweep_count === undefined) delete sent.count;
      return {
        session,
        result: withSessionOutcome(
          task,
          name,
          { content: [{ type: 'text', text: JSON.stringify(v) }] },
          null,
          sent
        ),
      };
    },
  });
  const c = await sessionClient(t, sessions);
  const run = async (parent, args) => {
    const { operation_id } = await send(c, 'lyric_sweep', {
      session_id: parent.session_id,
      ...args,
    });
    await sessions.wait(operation_id);
    return send(c, 'get_operation', { operation_id });
  };
  let parent = await send(c, 'begin_lyrics', {});
  let args = given ? { seed_from } : {};
  if (continuation) {
    parent = await run(parent, args);
    const v = JSON.parse(parent.tool_result.content.at(-1).text);
    assert.equal(v.outcome.call.tool, 'lyric_sweep');
    args = manual
      ? {
          seed_from: nextSweepStart(
            seed_from + sweepCount(seed_from, LYRIC_TOOL_SCHEMAS.lyric_sweep.count)
          ),
        }
      : v.outcome.call.args;
    assert.deepEqual(args, v.outcome.call.args);
    refuse = false;
  }
  const { operation_id } = await run(parent, args);
  const record = store.get(operation_id);
  const saved = record.response.body.session;
  assert.equal(saved.sweep_start_origin, given ? 'given' : 'drawn');
  if (legacy) {
    delete saved.sweep_start_origin;
    store.write(record);
  }
  await send(c, 'begin_lyrics', {});
  assert.equal(store.get(parent.operation_id).state, 'retired');
  const read = await send(c, 'get_operation', { operation_id });
  assert.equal(Object.hasOwn(read, 'sweep_start_origin'), false);
  assertCleanOpening(read, saved.task.phase, given || legacy);
}

test('a bare crash reopens in the recorded phase for every start origin', async (t) => {
  await t.test(
    'a start-specific failure and an all-input failure both name a fresh call',
    checkDrawnFault
  );
  for (const [name, options] of Object.entries({
    'given start': { given: true },
    'drawn start': {},
    'continuation of a given start': { given: true, continuation: true },
    'continuation of a drawn start': { continuation: true },
    'independently submitted identical continuation': { continuation: true, manual: true },
    'missing origin': { legacy: true },
  }))
    await t.test(name, (child) => checkStartOrigin(child, options));
  const drawn = recoverySweep(t.name);
  console.log(JSON.stringify({ induced: t.name, drawn }));
  const { seed_from } = drawn;
  let fault;
  const sessions = new WorkflowSessions({
    store: storeFor(t).store,
    drawSweepStart: () => seed_from,
    execute: async (session, name, args) => {
      if (name !== fault) return executeNative(session, name, args);
      const verdict = _verdictInternals.verdictOf({ code: 1, stdout: '', stderr: '' });
      return {
        session,
        result: withOutcome(name, { content: [{ type: 'text', text: JSON.stringify(verdict) }] }),
      };
    },
  });
  const client = await sessionClient(t, sessions);
  const creation = sessions.fresh('lyrics').task.phase;
  const phases = await sessionPhases(client);
  const sendAndRead = async (session_id, name, args) => {
    const { operation_id } = await send(client, name, { session_id, ...args });
    await sessions.wait(operation_id);
    const read = await send(client, 'get_operation', { operation_id });
    assert.equal(read.status, 'completed');
    assert.equal(read.tool_error, undefined);
    return read;
  };
  const verdictOf = (read) => JSON.parse(read.tool_result.content.at(-1).text);
  async function checkCrash(session_id, name, args) {
    const { session } = sessions.record(session_id, 'lyrics');
    const phase = session.task.phase;
    fault = name;
    const read = await sendAndRead(session_id, name, args);
    const verdict = verdictOf(read);
    assert.equal(verdict.exit_code, 1);
    assert.equal(verdict.measurement_status, 'no_authenticated_verdict');
    assert.equal(verdict.certified, false);
    const saved = sessions.record(read.operation_id, 'lyrics').session;
    assertCleanOpening(read, phase, phase !== creation || saved.sweep_start_origin !== 'drawn');
    const again = receiptOf(await follow(client, read));
    assert.notEqual(again.session_id, session_id);
    assert.deepEqual(
      withoutSong(sessions.record(again.session_id, 'lyrics').session),
      withoutSong(sessions.fresh('lyrics', { phase }))
    );
  }
  for (const given of [true, false]) {
    const input = given ? { seed_from } : {};
    const open = async (phase) => (await send(client, 'begin_lyrics', { phase })).session_id;
    await checkCrash(await open(creation), 'lyric_sweep', input);
    const sweep = async () => {
      fault = null;
      const read = await sendAndRead(await open(creation), 'lyric_sweep', input);
      const { intent } = sessions.store.get(read.operation_id);
      assert.deepEqual(intent.action.arguments, input);
      assert.equal(intent.effective_seed_from, seed_from);
      const next = verdictOf(read).outcome.call;
      assert.equal(next.tool, 'lyric_plan');
      return { session_id: read.session_id, ...next };
    };
    const first = await sweep();
    await checkCrash(first.session_id, first.tool, first.args);
    const second = await sweep();
    const planned = await sendAndRead(second.session_id, second.tool, second.args);
    const { lines, request, sha256 } = sessions.record(planned.session_id, 'lyrics').session.native
      .task.workflow.plan;
    const { draft: sample } = drawBatch({ draft: { n: lines, tag: sha256, plain: true } });
    const draft = sample.lines.map((row) => row.line);
    console.log(JSON.stringify({ given, plan: request.seed, draw: sample.seed, draft }));
    await checkCrash(planned.session_id, 'lyric_revise', { seed: request.seed, draft });
    for (const phase of phases) {
      if (phase === creation) continue;
      const task = sessions.fresh('lyrics', { phase }).task;
      assert.ok(creationRefusal(task, 'lyric_sweep', input));
      await checkCrash(await open(phase), 'lyric_check', { lines: draft });
      await checkCrash(await open(phase), 'lyric_recover', { lines: draft });
      await checkCrash(await open(phase), 'lyric_revise', { draft });
    }
  }
});

test('a resumable operation stays with the writer through repeated process restarts', async (t) => {
  const { store, directory } = storeFor(t);
  const never = () => new Promise(() => {});
  let sessions = new WorkflowSessions({ store, execute: never });
  let client = await sessionClient(t, sessions);
  const opened = await send(client, 'begin_lyrics', {});
  const queued = await send(client, 'lyric_sweep', {
    session_id: opened.session_id,
    ...recoverySweep(t.name),
  });
  assert.equal(queued.status, 'pending');
  assert.equal(queued.restarts_in_a_row, undefined);
  // The process dies while it runs, and a new one opens the same store.
  const restart = async (execute) => {
    sessions = new WorkflowSessions({ store: new JobStore(directory), execute });
    client = await sessionClient(t, sessions);
  };
  await restart(never);
  const once = await send(client, 'get_operation', { operation_id: queued.operation_id });
  assert.equal(once.status, 'interrupted');
  assert.equal(once.interruption, 'process_restarted');
  assert.equal(once.resumable, true);
  assert.equal(once.restarts_in_a_row, 1);
  // One restart: resume it. The call is admitted on the restarted server.
  const resume = { tool: 'resume_operation', args: { operation_id: queued.operation_id } };
  assert.deepEqual(once.outcome, { kind: 'next_call', by: 'writer', call: resume });
  const resumed = receiptOf(await follow(client, once));
  assert.equal(resumed.status, 'pending');
  const newer = await send(client, 'get_operation', { operation_id: queued.operation_id });
  assert.deepEqual(
    newer.outcome,
    nextCall(call('get_operation', { operation_id: resumed.operation_id }))
  );
  // A new stage is recorded before the resume is cut.
  sessions.store.checkpoint(resumed.operation_id, { status: 'sweep_checked' });
  await restart(never);
  const twice = await send(client, 'get_operation', { operation_id: resumed.operation_id });
  assert.equal(twice.status, 'interrupted');
  assert.equal(twice.resumable, true);
  assert.equal(twice.restarts_in_a_row, 2);
  assert.deepEqual(
    twice.outcome,
    nextCall(call('resume_operation', { operation_id: resumed.operation_id }))
  );
  // Exercise the same changed-progress frontier in an independent copy,
  // allowing its resume to finish instead of forcing another restart.
  const completion = storeFor(t);
  cpSync(directory, completion.directory, { recursive: true });
  const finishing = new WorkflowSessions({
    store: new JobStore(completion.directory),
    execute: async (session, name, args) => {
      const { seed_from, count } = args;
      const verdict = {
        exit_code: 2,
        sweep_outcome: 'planner refused every seed',
        window: { seed_from, count, next_seed_from: nextSweepStart(seed_from + count) },
        ...emptyTally(count),
      };
      const result = withSessionOutcome(
        session.native.task,
        name,
        { content: [{ type: 'text', text: JSON.stringify(verdict) }] },
        null,
        args
      );
      return { session, result };
    },
  });
  const completing = await sessionClient(t, finishing);
  const admitted = receiptOf(await follow(completing, twice));
  assert.equal(admitted.status, 'pending');
  await finishing.wait(admitted.operation_id);
  const finished = await send(completing, 'get_operation', { operation_id: admitted.operation_id });
  assert.equal(finished.status, 'completed');
  assert.equal(finished.restarts_in_a_row, undefined);
  const completedSweep = JSON.parse(finished.tool_result.content[0].text);
  const effective = finishing.store.get(admitted.operation_id).intent;
  const from = effective.effective_seed_from;
  const count = effective.effective_count;
  assert.equal(completedSweep.exit_code, 2);
  assert.equal(completedSweep.sweep_outcome, 'planner refused every seed');
  assert.deepEqual(completedSweep.window, {
    seed_from: from,
    count,
    next_seed_from: nextSweepStart(from + count),
  });
  assert.equal(completedSweep.swept, count);
  assert.equal(completedSweep.planner_refused, count);
  assert.equal(completedSweep.accepted_count, 0);

  const third = receiptOf(await follow(client, twice));
  assert.equal(third.status, 'pending');
  sessions.store.checkpoint(third.operation_id, { status: 'sweep_checked' });
  await restart(never);
  const stalled = await send(client, 'get_operation', { operation_id: third.operation_id });
  assert.equal(stalled.status, 'interrupted');
  assert.equal(stalled.resumable, false);
  assert.equal(stalled.restarts_in_a_row, 3);
  assert.deepEqual(stalled.outcome, nextCall(call('begin_lyrics', { phase: 'create' })));
  assert.equal(
    stalled.note,
    'Work did not move across two restarts. Call begin_lyrics to continue with a fresh opening.'
  );
  assert.deepEqual(
    await send(client, 'resume_operation', { operation_id: third.operation_id }),
    stalled
  );
  assert.equal(sessions.store.get(third.operation_id).successor_id, undefined);
  const openedAgain = receiptOf(await follow(client, stalled));
  assert.notEqual(openedAgain.session_id, third.operation_id);
  // An interruption that is not a restart counts none.
  const cutting = new WorkflowSessions({
    store: storeFor(t).store,
    execute: async () => {
      throw new Error('connection lost');
    },
  });
  const other = await sessionClient(t, cutting);
  const begun = await send(other, 'begin_lyrics', { phase: 'edit' });
  const lost = await send(other, 'lyric_revise', {
    session_id: begun.session_id,
    draft: ['<line>'],
  });
  await cutting.wait(lost.operation_id);
  const read = await send(other, 'get_operation', { operation_id: lost.operation_id });
  assert.equal(read.status, 'interrupted');
  assert.notEqual(read.interruption, 'process_restarted');
  assert.equal(read.restarts_in_a_row, undefined);
  await t.test(
    'an unchanged restarted revision exports its retained journal without replay',
    checkStalledRevision
  );
});

async function checkStalledRevision(t) {
  const { store, directory } = storeFor(t);
  const execute = t.mock.fn(() => new Promise(() => {}));
  let sessions = new WorkflowSessions({ store, execute });
  let client = await sessionClient(t, sessions);
  const opened = await send(client, 'begin_lyrics', { phase: 'edit' });
  const draft = drawBatch({ draft: { n: 2, tag: t.name, plain: true } }).draft.lines.map(
    (row) => row.line
  );
  const queued = await send(client, 'lyric_revise', { session_id: opened.session_id, draft });
  const checkpoint = {
    version: 1,
    status: 'accepted',
    round: 1,
    input_draft: draft,
    accepted_lines: draft,
    proposals: [],
    answered: { propose: [], propose_group: [] },
    connector_declarations: { writer: 'interview' },
    connector_semantic_identity: continuationSemanticIdentity(),
  };
  const restart = async () => {
    sessions = new WorkflowSessions({ store: new JobStore(directory), execute });
    client = await sessionClient(t, sessions);
  };
  store.checkpoint(queued.operation_id, checkpoint);
  await restart();
  const once = await send(client, 'get_operation', { operation_id: queued.operation_id });
  assert.equal(once.resumable, true);
  assert.equal(
    once.note,
    'Continue the interrupted operation with resume_operation using this operation ID.'
  );
  const resumed = receiptOf(await follow(client, once));
  sessions.store.checkpoint(resumed.operation_id, checkpoint);
  await restart();
  const twice = await send(client, 'get_operation', { operation_id: resumed.operation_id });
  assert.equal(twice.restarts_in_a_row, 2);
  assert.equal(twice.resumable, false);
  assert.deepEqual(twice.outcome, nextCall(call('lyric_revise', { recover_only: true })));
  const calls = execute.mock.callCount();
  const exported = receiptOf(await follow(client, twice));
  assert.deepEqual(JSON.parse(exported.tool_result.content[0].text).final_draft, draft);
  assert.deepEqual(exported.outcome, nextCall(call('begin_lyrics', { phase: 'edit' })));
  assert.equal(sessions.store.get(resumed.operation_id).successor_id, undefined);
  assert.equal(execute.mock.callCount(), calls);
}

test('a retired id is followed to its successor, or the workflow is opened again', async (t) => {
  const store = storeFor(t, { maxPayloadRecords: 2 }).store;
  const sessions = new WorkflowSessions({
    store,
    execute: async (session, _name, args) => ({
      session,
      result: completeEmptySweep(session.native.task, args),
    }),
  });
  const client = await sessionClient(t, sessions);
  // No successor: three sessions opened, the store keeps two.
  for (const phase of await sessionPhases(client)) {
    const first = await send(client, 'begin_lyrics', { phase });
    sessions.open('lyrics');
    sessions.open('lyrics');
    const gone = await send(client, 'get_operation', { operation_id: first.operation_id });
    assert.equal(gone.status, 'retired');
    assert.match(gone.note, /saved state was retired.*begin_lyrics/);
    assert.doesNotMatch(gone.note, /failed call/);
    assert.deepEqual(gone.outcome, {
      kind: 'next_call',
      by: 'writer',
      call: { tool: 'begin_lyrics', args: { phase } },
    });
    const reopened = receiptOf(await follow(client, gone));
    assert.equal(reopened.status, 'completed');
    assert.equal(sessions.record(reopened.session_id, 'lyrics').session.task.phase, phase);
    const stub = store.get(first.session_id);
    assert.equal(stub.lyric_phase, phase);
    for (const key of ['intent', 'checkpoint', 'progress', 'proposer_usage', 'response'])
      assert.equal(stub[key], null);
  }
  // A successor: the session advanced before its saved state was retired.
  const parent = sessions.open('lyrics');
  const child = sessions.submit(parent.session_id, 'lyrics', 'lyric_sweep', { seed_from: 1 });
  await sessions.wait(child.operation_id);
  sessions.open('lyrics');
  sessions.open('lyrics');
  const advanced = await send(client, 'get_operation', { operation_id: parent.operation_id });
  assert.equal(advanced.status, 'retired');
  assert.equal(advanced.successor_id, child.operation_id);
  assert.deepEqual(advanced.outcome, {
    kind: 'next_call',
    by: 'writer',
    call: { tool: 'get_operation', args: { operation_id: child.operation_id } },
  });
  const successor = await follow(client, advanced);
  assert.notEqual(successor.isError, true);
  assert.equal(receiptOf(successor).operation_id, child.operation_id);
});

// A sweep can advance its window or recover from a duplicate draw declaration.
test('a new-song sweep advances and an explicit value takes precedence over its draw entry', async (t) => {
  const sessions = new WorkflowSessions({ store: storeFor(t).store });
  const client = await sessionClient(t, sessions);
  const settled = async (receipt) => {
    await sessions.wait(receipt.operation_id);
    return send(client, 'get_operation', { operation_id: receipt.operation_id });
  };
  const opened = await send(client, 'begin_lyrics', {});
  const fields = (await client.listTools()).tools.find((t) => t.name === 'lyric_sweep').inputSchema
    .properties;
  const seed_from = CASES_WINDOW.seed_from;
  const count = fields.count.minimum;
  const [setting] = await automaticFormCandidates({ seed_from });
  const sent = {
    seed_from,
    count,
    catalog_form: setting.id,
    want: [`group>=${STATEABLE.length ** 2}`],
  };
  const receipt = await settled(
    await send(client, 'lyric_sweep', { session_id: opened.session_id, ...sent })
  );
  assert.equal(receipt.tool_error, undefined, receipt.tool_result.content[0].text.slice(0, 300));
  const left = JSON.parse(receipt.tool_result.content.at(-1).text);
  assert.equal(left.sweep_outcome, 'no seed kept', left.meaning);
  assert.equal(left.window.next_seed_from, seed_from + count);
  assert.deepEqual(left.outcome, {
    kind: 'next_call',
    by: 'writer',
    call: call('lyric_sweep', { ...sent, seed_from: left.window.next_seed_from }),
  });
  checkSweepAdvice(left, true);
  const full = await send(client, 'get_operation', {
    operation_id: receipt.operation_id,
    detail: 'full',
  });
  const whole = JSON.parse(full.tool_result.content.at(-1).text);
  checkSweepAdvice(whole, true);
  assert.deepEqual(whole.outcome, left.outcome);
  assert.equal(whole.window_meaning, left.window_meaning);
  // At the maintained client boundary a drawn count is still part of the
  // dispatch. A different, internally consistent interval must not advance.
  const server = buildServer({ task: { domain: 'lyrics' } });
  const [a, b] = InMemoryTransport.createLinkedPair();
  const forward = a.send.bind(a);
  let alter = false;
  a.send = async (message, ...rest) => {
    if (alter && message.result?.content) {
      const v = JSON.parse(message.result.content.at(-1).text);
      v.window.count++;
      v.window.next_seed_from = nextSweepStart(v.window.seed_from + v.window.count);
      v.swept++;
      v.planned++;
      message.result.content.at(-1).text = JSON.stringify(v);
      alter = false;
    }
    return forward(message, ...rest);
  };
  await server.connect(a);
  const connector = await connectConnector({ task: 'lyrics', transport: b });
  try {
    const dispatch = async () =>
      JSON.parse(
        (
          await withExecutionContext({ drawnSweepCount: true }, () =>
            connector.call('lyric_sweep', sent)
          )
        ).content.at(-1).text
      );
    const drawn = await dispatch();
    checkSweepAdvice(drawn, true);
    const { count: _count, ...next } = left.outcome.call.args;
    assert.deepEqual(drawn.outcome, {
      kind: 'next_call',
      by: 'writer',
      call: call('lyric_sweep', next),
    });
    alter = true;
    const mismatched = await dispatch();
    assert.deepEqual(mismatched.outcome, outcomeOf('lyric_sweep', { exit_code: 1 }));
    assert.ok(!mismatched.window_meaning.includes(followSweep));
    assert.equal(alter, false);
  } finally {
    await connector.close();
    await server.close();
  }
  const resumed = await follow(client, { ...receipt, outcome: left.outcome });
  assert.notEqual(resumed.isError, true);
  const continued = await settled(receiptOf(resumed));
  assert.equal(
    JSON.parse(continued.tool_result.content.at(-1).text).window.seed_from,
    left.window.next_seed_from
  );
  // The legacy `form`, with every other row stated: refused before it runs.
  const legacyArgs = { ...stated({ seed_from: 0, count: 1 }), form: FORM_ROWS[0].form };
  const legacy = await settled(
    await send(client, 'lyric_sweep', { session_id: continued.session_id, ...legacyArgs })
  );
  assert.equal(legacy.tool_error, true);
  assert.equal(legacy.tool, 'lyric_sweep');
  const { form: _removedForm, ...correctedLegacy } = legacyArgs;
  assert.deepEqual(legacy.outcome, nextCall(call('lyric_sweep', correctedLegacy)));
  assert.ok(legacy.tool_result.content[0].text.startsWith(CREATION_FORM), legacy.tool_result);
  const twiceArgs = {
    ...stated({ seed_from: 0, count: 1 }),
    lines: FORM_ROWS[0].min_lines,
  };
  const twice = await settled(
    await send(client, 'lyric_sweep', { session_id: legacy.session_id, ...twiceArgs })
  );
  assert.equal(twice.tool_error, true);
  assert.equal(twice.tool, 'lyric_sweep');
  const conflict = ['lines'];
  assert.equal(
    twice.note,
    'Refused, not finished. lines has a value; its draw entry was removed. Call lyric_sweep with outcome.call.args. Show only after lyric_revise returns finished_clean, exit_code 0 and certified true.'
  );
  assert.deepEqual(twice.outcome, {
    kind: 'next_call',
    by: 'writer',
    call: call('lyric_sweep', {
      ...twiceArgs,
      draw: twiceArgs.draw.filter((field) => !conflict.includes(field)),
    }),
    conflict,
  });
  for (const kind of [twice.outcome.kind, left.outcome.kind, legacy.outcome.kind])
    assert.ok(OUTCOME_KINDS.includes(kind));
  // Send the corrected call unchanged. The gate admits this exact successor.
  const next = await follow(client, twice);
  assert.notEqual(next.isError, true);
  assert.equal(receiptOf(next).status, 'pending');
  const swept = await settled(receiptOf(next));
  // And the legacy sweep, followed without its `form` from the latest
  // session: admitted too.
  const { form: _legacy, ...without } = legacyArgs;
  const again = await client.callTool({
    name: legacy.tool,
    arguments: { session_id: swept.session_id, ...without },
  });
  assert.notEqual(again.isError, true);
  assert.equal(receiptOf(again).status, 'pending');
  await sessions.wait(receiptOf(again).operation_id);
});

test('a call refused in a new-song session names the call its gate admits', async (t) => {
  const sessions = new WorkflowSessions({
    store: storeFor(t).store,
    execute: async (session, name) =>
      name === 'lyric_grade'
        ? {
            session,
            result: { isError: true, content: [{ type: 'text', text: 'Error: <refusal>' }] },
          }
        : { session, result: done(name) },
  });
  const client = await sessionClient(t, sessions);
  const opened = await send(client, 'begin_lyrics', {});
  const refused = await send(client, 'lyric_grade', {
    session_id: opened.session_id,
    seed: 1,
    draft: ['<line>'],
  });
  await sessions.wait(refused.operation_id);
  const read = await send(client, 'get_operation', { operation_id: refused.operation_id });
  assert.equal(read.status, 'completed');
  assert.equal(read.tool_error, true);
  assert.match(read.note, /Refused, not finished.*lyric_sweep/);
  // Nothing is on record yet, so the gate's next call is the sweep.
  assert.deepEqual(read.outcome, {
    kind: 'next_call',
    by: 'writer',
    call: { tool: 'lyric_sweep', args: {} },
  });
  const next = await follow(client, read, { seed_from: 1, count: 1 });
  assert.notEqual(next.isError, true);
  assert.equal(receiptOf(next).status, 'pending');
});

// ── A plan reaches the caller at any length ─────────────────────────────────
// Stage 0's agents drew plans whose results were 100,520, 114,773 and 167,847
// characters; their client delivered none of them. Real sessions over the
// first seeds, undeclared so the planner draws the length. Each seed is a new
// song, whose sweep chooses a catalog setting at random (#902), and a job
// saved with the native default form, whose plans reach the longest lengths.
// New songs run at seeds 1 and 2 only: their long case is the settings named
// next (2026-12-04: six seeds of each kind spent 18 of this test's 39 s, and
// with them the census file ran out its 120 s limit in CI). Saved jobs keep
// seeds 1 to 6, since no named setting is a saved job, and their longest plan
// is held to the same length bound as the whole draw's.
// One more new song names, by property, the automatic draw's setting with the
// longest verified contract that plans: its plan's request is the longest a
// new song's plan carries, so the bound is met there on every run.
const settingKey = (c) => JSON.stringify([c.id, c.variant, c.counts]);
async function longestSetting() {
  const { client, close } = await rawClient();
  try {
    const size = (c) => JSON.stringify(c).length;
    // The planner's own census of seeds 1 to 6 (the one the longest briefs
    // below are ranked by) says which settings plan, so those are swept
    // first; the rest follow in case a sweep and the census disagree. Since
    // the counts are drawn by seed (#1126), many of the largest settings
    // plan at none of those seeds, and sweeping each in turn ran this
    // group out of its time.
    const { all: listed, ranked } = await automaticDrawCensus();
    const plans = new Set(ranked.map(([i]) => i));
    const bySize = (x, y) =>
      size(y) - size(x) ||
      (settingKey(x) < settingKey(y) ? -1 : settingKey(x) > settingKey(y) ? 1 : 0);
    const all = [
      ...listed.filter((_, i) => plans.has(i)).sort(bySize),
      ...listed.filter((_, i) => !plans.has(i)).sort(bySize),
    ];
    for (const contract of all) {
      const selection = catalogSelection({ song_form: contract });
      const r = await client.callTool({
        name: 'lyric_sweep',
        arguments: stated({ seed_from: 1, count: 6, ...selection }),
      });
      const seed = r.isError ? undefined : JSON.parse(r.content[0].text).accepted_shown?.[0];
      if (Number.isInteger(seed)) return { selection, seed, size: size(contract) };
    }
  } finally {
    await close();
  }
  assert.fail('no setting of the automatic draw plans seeds 1 to 6');
}
// THE LONGEST BRIEFS (2026-11-30, the owner's answer of 29 Nov: "so every
// setting fits"). The longest contract is not the longest brief. On main
// 476393d5fb the setting named above, halyard shanty 0000, published 42,089
// characters, while glee 0019 published 60,459 and glee 0021 56,280: this
// test was green with two settings over the bound. So the planner ranks every
// setting of the automatic draw by its writer brief, at the first of seeds 1
// to 6 that plans it, and the LONGEST_BRIEFS longest are published below.
const LONGEST_BRIEFS = 3;
const BRIEF_CENSUS = `
import json, sys
import quality.plan as P
out = []
for i, c in enumerate(json.load(sys.stdin)):
    for seed in range(1, 7):
        try:
            p = P.make_plan(seed=seed, song_form=c)
        except P.PlanRefused:
            continue
        out.append([i, seed, len(p["writer_brief"])])
        break
print(json.dumps(out))
`;
// One census per process: both searches above and below read it.
let drawCensus;
async function automaticDrawCensus() {
  drawCensus ??= (async () => {
    const all = await automaticFormCandidates({});
    const ranked = JSON.parse(
      execFileSync('python3', ['-B', '-c', BRIEF_CENSUS], {
        cwd: fileURLToPath(new URL('../lyric-harness', import.meta.url)),
        input: JSON.stringify(all),
        encoding: 'utf8',
        maxBuffer: 64 * 1024 * 1024,
      })
    );
    return { all, ranked };
  })();
  return drawCensus;
}
async function longestBriefSettings() {
  const { all, ranked } = await automaticDrawCensus();
  assert.ok(ranked.length > all.length / 2, `${ranked.length} of ${all.length} settings plan`);
  return ranked
    .map(([i, seed, chars]) => ({ contract: all[i], seed, chars }))
    .sort((x, y) => y.chars - x.chars || (settingKey(x.contract) < settingKey(y.contract) ? -1 : 1))
    .slice(0, LONGEST_BRIEFS)
    .map(({ contract, seed, chars }) => ({
      name: `${contract.id} ${contract.variant ?? 0}`,
      selection: catalogSelection({ song_form: contract }),
      seed,
      chars,
    }));
}
test(
  'a session publishes a plan as its brief and a verdict that does not grow with it',
  { timeout: 900_000 },
  async (t) => {
    const sessions = new WorkflowSessions({ store: storeFor(t).store });
    const client = await sessionClient(t, sessions);
    const settled = async (receipt) => {
      await sessions.wait(receipt.operation_id);
      return send(client, 'get_operation', { operation_id: receipt.operation_id });
    };
    // The smallest plan result a client is known to have dropped.
    const DROPPED = 100_520;
    let longest = 0;
    const newSong = async (seed) => {
      let at = await send(client, 'begin_lyrics', {});
      at = await settled(
        await send(
          client,
          'lyric_sweep',
          stated({ session_id: at.session_id, seed_from: seed, count: 1 })
        )
      );
      assert.equal(at.tool_error, undefined, at.tool_result.content[0].text.slice(0, 300));
      return at.session_id;
    };
    const savedJob = async (seed) => {
      const job = await legacySweep(legacyStated({ seed_from: seed, count: 1 }));
      assert.equal(job.result.isError, undefined, job.result.content[0].text.slice(0, 300));
      return legacySession(sessions, job.task);
    };
    const longest_ = await longestSetting();
    assert.ok(longest_.size > 2000, `the longest contract has ${longest_.size} characters`);
    const named = (setting) => async () => {
      let at = await send(client, 'begin_lyrics', {});
      at = await settled(
        await send(
          client,
          'lyric_sweep',
          stated({
            session_id: at.session_id,
            seed_from: setting.seed,
            count: 1,
            ...setting.selection,
          })
        )
      );
      assert.equal(at.tool_error, undefined, at.tool_result.content[0].text.slice(0, 300));
      return at.session_id;
    };
    const jobs = [[longest_.seed, named(longest_)]];
    for (const brief of await longestBriefSettings()) {
      t.diagnostic(
        `longest writer brief: ${brief.name}, seed ${brief.seed}, ${brief.chars} characters`
      );
      jobs.push([brief.seed, named(brief)]);
    }
    for (let seed = 1; seed <= 2; seed++) jobs.push([seed, newSong]);
    for (let seed = 1; seed <= 6; seed++) jobs.push([seed, savedJob]);
    let longestSaved = 0;
    for (const [seed, open] of jobs) {
      const plan = await settled(
        await send(client, 'lyric_plan', { session_id: await open(seed), seed })
      );
      assert.equal(plan.status, 'completed');
      const [brief, verdictBlock] = plan.tool_result.content;
      assert.equal(plan.tool_result.content.length, 2);
      const v = JSON.parse(verdictBlock.text);
      longest = Math.max(longest, v.plan_lines);
      if (open === savedJob) longestSaved = Math.max(longestSaved, v.plan_lines);
      // The verdict carries no structured copy, and its size does not follow the plan.
      assert.equal(Object.hasOwn(v, 'plan'), false);
      // `statements` (stage 3) is bounded by its own tables, not by the song:
      // each section function once. ~~Each relation type once~~: there is no
      // rhyme row since 2026-12-07 (owner's ruling, "Remove the setting").
      const statementChars = JSON.stringify(v.statements).length;
      assert.ok(
        verdictBlock.text.length - statementChars < 2000,
        `seed ${seed}: ${verdictBlock.text.length}`
      );
      const rows = Object.fromEntries(v.statements.rows.map((r) => [r.field, r.value]));
      assert.equal(Object.hasOwn(rows, 'relation'), false, 'no rhyme row');
      assert.equal(
        new Set(rows.functions.functions).size,
        rows.functions.functions.length,
        'each function once'
      );
      assert.ok(
        brief.text.length + verdictBlock.text.length < DROPPED / 2,
        `seed ${seed}: ${v.plan_lines} lines publish ${brief.text.length + verdictBlock.text.length} characters`
      );
      // Who acts next is on it, and the brief is the stored brief. The call
      // is the word-check this plan's grade needs first.
      assert.equal(v.outcome.kind, 'next_call');
      assert.deepEqual(v.outcome.call, v.next_call);
      assert.deepEqual(v.next_call, { tool: 'lyric_screen', args: {} });
      assert.equal(typeof v.next, 'string');
      const full = await send(client, 'get_operation', {
        operation_id: plan.operation_id,
        detail: 'full',
      });
      assert.equal(full.tool_result.content[0].text, brief.text);
      const stored = JSON.parse(full.tool_result.content[1].text);
      assert.equal(stored.plan.total_lines, v.plan_lines);
      // The structured copy is still there to read, alone.
      const part = await send(client, 'get_operation', {
        operation_id: plan.operation_id,
        detail: 'plan',
      });
      assert.deepEqual(JSON.parse(part.tool_result.content[0].text), {
        exit_code: 0,
        detail: 'plan',
        plan: stored.plan,
      });
      // A part a plan does not have is refused by name, and `lines` narrows no plan.
      for (const [args, code] of [
        [{ detail: 'report' }, /^DETAIL_NOT_APPLICABLE: a lyric_plan has detail plan, full/],
        [{ detail: 'plan', lines: [1] }, /^LINES_NOT_APPLICABLE: /],
      ]) {
        const refused = await client.callTool({
          name: 'get_operation',
          arguments: { operation_id: plan.operation_id, ...args },
        });
        assert.equal(refused.isError, true);
        assert.match(refused.content[0].text, code);
      }
    }
    // The draws reached a long plan, so the bound was met at length. Since
    // 2026-11-19 a new song is planned with at most MAX_WRITE_LINES (150)
    // lines (John, #902), so "long" is within a tenth of that cap; it was 400
    // of the old 463.
    assert.ok(longest >= MAX_WRITE_LINES * 0.9, `the longest plan drawn has ${longest} lines`);
    assert.ok(
      longestSaved >= MAX_WRITE_LINES * 0.9,
      `the longest saved job's plan has ${longestSaved} lines`
    );
  }
);

// ── A refused window's reason, whole, and its complete text on request ──────
// A real session. The roster is found in the planner's own table: the first
// one-function roster whose window is refused for what each seed drew.
test(
  'a session gives a refused window’s reasons whole, and their complete text as a detail',
  { timeout: 900_000 },
  async (t) => {
    const roster = JSON.parse(
      execFileSync(
        'python3',
        ['-c', 'import json, quality.plan as P; print(json.dumps(sorted(P.GENERATOR_ROSTER)))'],
        { cwd: fileURLToPath(new URL('../lyric-harness', import.meta.url)), encoding: 'utf8' }
      )
    );
    // The native default form's windows, which a new-song sweep refuses now
    // (#902): the session sweeps each as a saved job's sweep was run, on the
    // raw engine, and publishes the result as its own.
    const sessions = new WorkflowSessions({
      store: storeFor(t).store,
      execute: async (session, name, args) => {
        assert.equal(name, 'lyric_sweep');
        const job = await legacySweep({ ...args, form: DEFAULT_FORM });
        const next = structuredClone(session);
        next.native.task = job.task;
        return { session: next, result: job.published };
      },
    });
    const client = await sessionClient(t, sessions);
    let read = null;
    for (const fn of roster) {
      const opened = await send(client, 'begin_lyrics', {});
      const queued = await send(
        client,
        'lyric_sweep',
        stated({ session_id: opened.session_id, seed_from: 0, count: 2, functions: fn })
      );
      await sessions.wait(queued.operation_id);
      const done_ = await send(client, 'get_operation', { operation_id: queued.operation_id });
      const v = JSON.parse(done_.tool_result.content[0].text);
      if (v.sweep_outcome !== 'planner refused every seed') continue;
      if (!v.planner_refusals.every((g) => g.scope === 'seed')) continue;
      read = { receipt: done_, v };
      break;
    }
    assert(read, "some one-function roster is refused for the seed's own draw");
    // Published: each reason whole, no second copy of its text, and the note
    // that says where the rest is.
    for (const g of read.v.planner_refusals) {
      assert.match(g.reason, /[.)]$/, g.reason.slice(-40));
      assert.equal(Object.hasOwn(g, 'text'), false);
    }
    assert.match(read.v.detail, /detail "refusals"/);
    // Who acts stays after the note, as on every short view.
    const keys = Object.keys(read.v);
    assert.ok(keys.indexOf('detail') < keys.indexOf('outcome'), keys.join(','));
    // The detail read: the same reasons, each with the refusal's later lines.
    const detail = await send(client, 'get_operation', {
      operation_id: read.receipt.operation_id,
      detail: 'refusals',
    });
    const part = JSON.parse(detail.tool_result.content[0].text);
    assert.deepEqual(Object.keys(part), ['exit_code', 'detail', 'planner_refusals']);
    assert.deepEqual(
      part.planner_refusals.map(({ text: _text, ...g }) => g),
      read.v.planner_refusals
    );
    for (const g of part.planner_refusals) {
      assert.ok(g.text.startsWith(g.reason + '\n'), g.text);
      assert.ok(g.text.split('\n').length >= 2);
    }
  }
);

groupedTests.complete();
