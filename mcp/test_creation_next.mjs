// P2 F1: every CREATION_* refusal, and a create session's sweep report, names
// the next call the gate admits — one derivation (nextCreationCall), appended
// at the maintained client and at /chat. This walks every gate state in three
// sweep shapes, sends wrong moves, and follows each NEXT the way a caller
// would: through the gate alone, through the real client, and through /chat's
// own wander and parked refusals with a stubbed model. The last case runs the
// real harness (sweep, plan, screen; no grade, so about 26 s here) on the
// client and on a /mcp session, so it runs in test:production:offline, whose
// CI job stages the tagger the harness reads, as test_chatgpt_parked.mjs does.

import assert from 'node:assert/strict';
import test from 'node:test';
import { createHash } from 'node:crypto';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import {
  SWEEP_COORDINATES,
  DRAWABLE,
  CREATION_FORM,
  FORM_ROWS,
  creationRefusal,
  creationQualified,
  recordCreation,
  nextCreationCall,
  formatNextCall,
  withNextCall,
  withSweepNext,
  planNext,
  planChangedResult,
  planRefusedRefusal,
  sessionOutcome,
} from './lyric_workflow.js';
import { runTurn, LIMITS } from './gemini_agent.js';
import { LYRIC_TOOL_SCHEMAS, _verdictInternals } from './lyric_tools.js';
import { LEXICON_MANIFEST } from './lexicon_basis.js';
import { encodeState } from './state_codec.js';
import { CONNECTOR_CONTRACT_VERSION } from './contract_version.js';
import { connectConnector } from './client.js';
import { buildServer } from './tools.js';
import { JobStore } from './job_store.js';
import { buildWorkflowServer } from './workflow_tools.js';
import { WorkflowSessions, executeNative, verdictOf, receiptOutcome } from './workflow_sessions.js';
import {
  completeEmptySweep,
  legacySession,
  legacyStated,
  legacySweep,
  stated,
} from './statement_fixture.mjs';
import { drawLines } from './corpus_lines.mjs';

const sha = (v) => createHash('sha256').update(JSON.stringify(v)).digest('hex');
const clone = (v) => structuredClone(v);
// Every line and word here is drawn by seed from the real song collection
// (the owner's rule, 1 Dec 2026: no typed writing in tests). Five lines make
// the draft, a rewritten first line and another draft; the screen words are
// the draft's own last words, and the pinned pronunciation is the first
// line's last word with its dictionary reading.
const DRAWN = drawLines({
  n: 5,
  tag: 'creation-next/draft',
  words: '4-8',
  plain: true,
  readable: true,
});
const SEED = `corpus draw seed ${DRAWN.seed}`;
const [d0, d1, r0, o0, o1] = DRAWN.lines;
const draft = [d0.line, d1.line];
const rewritten = [r0.line, d1.line];
const other = [o0.line, o1.line];
assert.notEqual(rewritten[0], draft[0], SEED);
// The answer the walk sends to a pending question: a drawn line of its own
// tag, so the draws above stay as they were.
const ANSWER = drawLines({ n: 1, tag: 'creation-next/answer', words: '3-8', plain: true }).lines[0]
  .line;
const SCREEN_WORDS = [d0.last_word, d1.last_word];
const PRONOUNCED = `${d0.last_word}=${d0.last_phones}`;
// Word pairs for the screens that run on the real engine, of the relation
// each one names: rhyming for RHYME, sharing vowels for ASSONANCE.
const [RHYMED, RHYMED_2] = drawLines({
  n: 2,
  tag: 'creation-next/rhymed',
  wordPairs: 'rhyme',
}).word_pairs;
const [ASSONANT] = drawLines({
  n: 1,
  tag: 'creation-next/assonant',
  wordPairs: 'assonance',
}).word_pairs;
const TITLE = drawLines({ n: 1, tag: 'creation-next/title', words: '2-4', letters: true })
  .lines[0].line.replace(/[^A-Za-z' ]/g, '')
  .trim();
const escapeRe = (t) => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const melody = '{"notes":[60,62]}';

// A relation from the planner's eligible types (the table the Lyrics page
// reads, written from `type_eligibility`), picked by seed.
const ELIGIBLE = JSON.parse(
  readFileSync(new URL('../src/pages/lyric_types.json', import.meta.url), 'utf8')
).types.map((t) => `schema:${t[1]}`);
const relation = ELIGIBLE[16 % ELIGIBLE.length];
// A form from the planner's form table, picked by seed.
const everyForm = FORM_ROWS[17 % FORM_ROWS.length].form;
// Three sweep shapes: nothing declared, want only, and every coordinate
// declared. Each sweep states form, length, sections and time (~~rhyme~~ since 2026-12-07; stage
// 3): what a shape leaves out is drawn (statement_fixture.mjs). Each is a job
// saved before #902, its sweep recorded with a legacy `form` (legacyStated):
// a new-song sweep refuses `form` now (CREATION_FORM), a saved job keeps
// planning under it, and a sweep a NEXT names is sent without it.
const SHAPES = {
  none: { sweep: legacyStated({}), plan: {}, request: {} },
  want: {
    sweep: legacyStated({ want: ['lines<=30'] }),
    plan: { wants: ['lines<=30'] },
    request: { wants: ['lines<=30'] },
  },
  every: {
    sweep: {
      form: everyForm,
      lines: 2,
      functions: 'verse,chorus',
      melody,
      want: ['lines<=30', 'before=verse,chorus'],
    },
    plan: {
      form: everyForm,
      lines: 2,
      functions: 'verse,chorus',
      melody,
      wants: ['before=verse,chorus', 'lines<=30'],
    },
    request: {
      form: everyForm,
      lines: 2,
      functions: ['verse', 'chorus'],
      melody: { notes: [60, 62] },
      wants: ['before=verse,chorus', 'lines<=30'],
    },
  },
};

// The sweep's NEXT before any sweep, and the form a stated shape names.
const SWEEP_LINE =
  "NEXT: lyric_sweep with what the person gave and nothing else. The program draws the rest from the catalog by seed; the plan repeats the sweep's form, lines, functions, melody and `want`.";
const FORM = JSON.stringify(SHAPES.none.sweep.form);

function planReceipt(shape, seed) {
  const request = {
    seed,
    // The planner echoes the form it planned: `open` when the request
    // names none (2026-10-27, D7).
    form: 'open',
    lines: null,
    relation: '',
    functions: null,
    title: '',
    narrative: false,
    wants: [],
    ...shape.request,
  };
  const plan = {
    plan_version: 3,
    request,
    total_lines: 2,
    line_slots: [{}, {}],
    sections: [{ name: 'VERSE' }],
  };
  return { exit_code: 0, plan, plan_sha256: sha(plan), plan_request: request };
}
const coverage = () => ({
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
});
const V1 = LEXICON_MANIFEST.versions.find((v) => v.id === 'v1');
function gradeReceipt(p, lines = draft) {
  return {
    ..._verdictInternals.verdictOf({
      code: 3,
      stdout: '',
      stderr: '',
      lyric_result: {
        version: 1,
        status: 'graded',
        command: 'song',
        coverage: coverage(),
        final_draft: lines,
        findings: [],
        lexicon: { supplement_id: V1.id, sha256: V1.sha256 },
      },
    }),
    plan_sha256: p.plan_sha256,
  };
}

const fresh = () => ({
  version: 2,
  domain: 'lyrics',
  phase: 'create',
  brief: 'New love song.',
  completedSteps: [],
});

// Every gate state, built only from recordCreation.
function states(shapeName) {
  const shape = SHAPES[shapeName];
  const sweepArgs = { seed_from: 10, count: 10, ...shape.sweep };
  const planArgs = (seed) => ({ seed, ...shape.plan });
  const at = {};
  const t = fresh();
  at.empty = clone(t);
  recordCreation(t, 'lyric_sweep', sweepArgs, { exit_code: 0, accepted_shown: [16, 17] });
  at.swept = clone(t);
  // The plan is recorded with no word-check; the word-check is recorded for it.
  const p = planReceipt(shape, 16);
  recordCreation(t, 'lyric_plan', planArgs(16), p);
  assert(t.workflow.plan, `${shapeName}: the plan receipt records`);
  at.planned = clone(t);
  recordCreation(t, 'lyric_screen', { words: [...SCREEN_WORDS] }, { exit_code: 0 });
  assert.equal(
    t.workflow.screen?.plan_sha256,
    p.plan_sha256,
    `${shapeName}: the screen receipt records for its plan`
  );
  at.screened = clone(t);
  const later = clone(t);
  recordCreation(
    later,
    'lyric_sweep',
    { ...sweepArgs, seed_from: 20 },
    {
      exit_code: 0,
      accepted_shown: [23, 24],
    }
  );
  at.later_page = later;
  recordCreation(t, 'lyric_grade', { seed: 16, draft }, gradeReceipt(p));
  assert(t.workflow.grade, `${shapeName}: the grade receipt records`);
  at.graded = clone(t);
  recordCreation(t, 'lyric_revise', { seed: 16, draft }, { exit_code: 3 });
  assert(t.workflow.started, `${shapeName}: the started receipt records`);
  at.started = clone(t);
  const replan = clone(t);
  recordCreation(replan, 'lyric_revise', { seed: 16, draft }, { exit_code: 0 });
  recordCreation(replan, 'lyric_plan', planArgs(17), planReceipt(shape, 17));
  assert.equal(replan.workflow.plan?.request.seed, 17, `${shapeName}: the re-plan records`);
  // The screen on record is the first plan's: the re-plan has none of its own.
  at.replanned = replan;
  return { at, sweepArgs, planArgs, shape };
}

// The carried runs a started state can hold: the client's continuation, and
// /chat's carried records.
function carriedRuns(planArgs) {
  const decl = { ...planArgs(16) };
  const pending = encodeState({
    version: 1,
    input_draft: draft,
    accepted_lines: draft,
    connector_declarations: { writer: 'interview' },
    answered: {},
    pending: { kind: 'propose', prompt: 'Rewrite line one', record: { line: 1 } },
  });
  return {
    client: {
      answer: { seed: 16, args: { ...decl, draft, state: 'carried-state' } },
      resume: { seed: 16, args: { ...decl, draft, checkpoint: 'carried-checkpoint' } },
    },
    chat: {
      suspended: { key: 'seed:16', seed: 16, state: pending, draft, decl },
      resumable: {
        key: 'seed:16',
        seed: 16,
        resumable: true,
        uncertain_proposal: false,
        checkpoint: 'carried-checkpoint',
        draft,
        replay_draft: draft,
        decl,
      },
      parked: {
        key: 'seed:16',
        seed: 16,
        parked: true,
        exit_code: 3,
        uncertified: false,
        coverage: null,
        draft,
        final_draft: draft,
        decl,
        stop: null,
        open: [1],
        whole: [],
        standing: [],
      },
      // Held back: /chat refuses to continue these in this task, so NEXT is absent.
      uncertified_parked: {
        key: 'seed:16',
        seed: 16,
        parked: true,
        exit_code: null,
        uncertified: true,
        coverage: null,
        draft,
        final_draft: draft,
        decl,
        stop: null,
        open: [],
        whole: [],
        standing: [],
      },
      uncertain_proposal: {
        key: 'seed:16',
        seed: 16,
        resumable: false,
        uncertain_proposal: true,
        checkpoint: 'carried-checkpoint',
        draft,
        replay_draft: draft,
        final_draft: draft,
        decl,
      },
    },
  };
}
const HELD = new Set(['uncertified_parked', 'uncertain_proposal']);

// Sixteen wrong moves (some are admitted in some states, which is fine).
const wrongMoves = (planArgs) => [
  ['lyric_sweep', { seed_from: 10, count: 10, form: everyForm }],
  ['lyric_screen', { words: [...SCREEN_WORDS] }],
  ['lyric_plan', { seed: 99 }],
  ['lyric_plan', { seed: 16, form: '<another form>' }],
  ['lyric_check', { draft }],
  ['lyric_recover', { draft_text: draft.join('\n') }],
  ['lyric_grade', { seed: 99, draft }],
  ['lyric_grade', { seed: 16 }],
  ['lyric_grade', { seed: 16, draft: [draft[0]] }],
  ['lyric_grade', { seed: 16, draft, draft_text: other.join('\n') }],
  ['lyric_grade', { seed: 16, draft, scheme: 'AA' }],
  ['lyric_grade', { ...planArgs(16), draft, lines: 99 }],
  ['lyric_revise', { seed: 16, draft: other }],
  ['lyric_revise', { seed: 16, draft, pronunciations: [PRONOUNCED] }],
  ['lyric_revise', { seed: 16 }],
  ['lyric_revise', { seed: 16, draft: other, new_run: true }],
];

// The fifteen texts creationRefusal can return, by their fixed words (the
// screen's names the sweep only while none is on record).
const GATE_TEXTS = [
  /^CREATION_FORM: a new song's form is a catalog form\. .* Nothing ran\.$/,
  /^CREATION_ORDER: a new song's lyric_screen comes after its lyric_plan, and its receipt is recorded for that plan\. Call (lyric_sweep, then lyric_plan,|lyric_plan) before lyric_screen\.$/,
  /^CREATION_PLAN: lyric_(check|recover) is for lyrics the user supplied\./,
  /^CREATION_ORDER: execute a successful lyric_sweep before planning or writing a new song\.$/,
  /^CREATION_ORDER: lyric_grade needs one answered lyric_screen under this plan, and none is on record for it\./,
  /^CREATION_PLAN: plan a seed an accepted lyric_sweep returned/,
  /^CREATION_PLAN: execute lyric_plan successfully before grading or revising/,
  /^CREATION_PLAN: hand-authored mandate or placement fields/,
  /^CREATION_PLAN: \w+ differs from the recorded program plan\./,
  /^CREATION_DRAFT: conflicting draft and draft_text/,
  /^CREATION_DRAFT: the exact complete draft is required\./,
  /^CREATION_DRAFT: the draft line count differs/,
  /^CREATION_GRADE: lyric_grade must answer for this exact draft/,
  /^CREATION_GRADE: no graded draft is on record for this plan, and this call sent none\./,
  /^CREATION_GRADE: \w+ differs from the graded reading/,
];
const gateText = (text) => GATE_TEXTS.findIndex((re) => re.test(text));

// Parse a NEXT line the way a caller would: the named calls, with the
// arguments it names, and the caller's own words, draft and melody.
function parseNext(text, ctx) {
  const m = /(?:^| )NEXT: (.*)$/s.exec(text);
  assert(m, `no NEXT in: ${text}`);
  const line = m[1];
  // A sweep is sent with no legacy `form` (#902): the refused call's other
  // arguments where the line names them, or else the shape's own sweep.
  const formless = ({ form: _legacy, ...rest }) => rest;
  if (
    line.startsWith(
      'lyric_sweep with the form the person named in `catalog_form`, or with neither form field if the person named none.'
    )
  )
    return [['lyric_sweep', formless(clone(ctx.refused))]];
  if (line.startsWith('lyric_sweep')) return [['lyric_sweep', formless(clone(ctx.sweepArgs))]];
  if (line.startsWith('lyric_plan with ')) {
    const args = {};
    const re =
      /\b(seed|form|catalog_form|catalog_variant|catalog_counts|lines|functions|relation|wants) (-?\d+|"(?:[^"\\]|\\.)*"|\[(?:"(?:[^"\\]|\\.)*"(?:,"(?:[^"\\]|\\.)*")*)?\]|\[[^\]]*\])/g;
    for (const [, key, value] of line.matchAll(re)) args[key] = JSON.parse(value);
    if (line.includes("melody: the sweep's melody unchanged")) args.melody = ctx.sweepArgs.melody;
    return [['lyric_plan', args]];
  }
  let r;
  // A plan with no word-check under it: the screen, with the caller's own
  // words, then the grade the line names.
  if (
    (r =
      /^lyric_screen with candidate words for this plan's rhymes; then lyric_grade with seed (-?\d+) and the complete (\d+)-line draft\.$/.exec(
        line
      ))
  ) {
    assert.equal(Number(r[2]), draft.length);
    return [
      ['lyric_screen', { words: [...SCREEN_WORDS] }],
      ['lyric_grade', { seed: Number(r[1]), draft: ctx.newDraft }],
    ];
  }
  if ((r = /^lyric_grade with seed (-?\d+) and the complete (\d+)-line draft\.$/.exec(line))) {
    assert.equal(Number(r[2]), draft.length);
    return [['lyric_grade', { seed: Number(r[1]), draft: ctx.newDraft }]];
  }
  if ((r = /^lyric_revise with seed (-?\d+) and `answer` to the run's pending question/.exec(line)))
    return [['lyric_revise', { seed: Number(r[1]), answer: ANSWER }]];
  if ((r = /^lyric_revise with seed (-?\d+) to resume the interrupted run/.exec(line)))
    return [['lyric_revise', { seed: Number(r[1]) }]];
  if (
    (r =
      /^lyric_revise with seed (-?\d+) and the complete rewritten (\d+)-line draft as draft_text\.$/.exec(
        line
      ))
  ) {
    assert.equal(Number(r[2]), draft.length);
    return [['lyric_revise', { seed: Number(r[1]), draft_text: rewritten.join('\n') }]];
  }
  // The record holds the graded draft: the call sends none, and the gate
  // fills it in (writer plan, stage 2).
  if (
    (r =
      /^lyric_revise with seed (-?\d+)(, new_run: true)? and no draft; the (\d+)-line draft lyric_grade graded is taken from the record\. To change a line, grade the changed draft first\.$/.exec(
        line
      ))
  ) {
    assert.equal(Number(r[3]), draft.length);
    return [['lyric_revise', { seed: Number(r[1]), ...(r[2] ? { new_run: true } : {}) }]];
  }
  // A grade receipt written before the draft's text was kept: the caller
  // sends the graded draft again.
  if (
    (r =
      /^lyric_revise with seed (-?\d+)(, new_run: true)? and the exact (\d+)-line draft lyric_grade graded\. To change a line, grade the changed draft first\.$/.exec(
        line
      ))
  ) {
    assert.equal(Number(r[3]), draft.length);
    return [
      [
        'lyric_revise',
        { seed: Number(r[1]), draft: ctx.graded, ...(r[2] ? { new_run: true } : {}) },
      ],
    ];
  }
  assert.fail(`unparsed NEXT: ${line}`);
}

// Success receipts for the stubbed tools. A plan answers for the seed asked.
function stubResult(shape, name, args) {
  const v =
    name === 'lyric_sweep'
      ? { exit_code: 0, accepted_shown: [16, 17] }
      : name === 'lyric_screen'
        ? { exit_code: 0 }
        : name === 'lyric_plan'
          ? planReceipt(shape, args.seed)
          : { exit_code: 2, refusal: 'stub' };
  return { content: [{ type: 'text', text: JSON.stringify(v) }] };
}

// ── 1. The gate alone ───────────────────────────────────────────────────────
function walkGate(shapeName, tally) {
  const { at, sweepArgs, planArgs } = states(shapeName);
  const runs = carriedRuns(planArgs);
  const ctx = { sweepArgs, newDraft: draft, graded: draft };
  const cases = Object.entries(at).map(([state, task]) => [state, task, null]);
  for (const [k, c] of Object.entries(runs.client)) cases.push([`started+${k}`, at.started, c]);
  // The client restores its carried run's arguments before the gate reads them.
  const gate = (task, name, args, carried) => {
    if (name === 'lyric_revise' && carried && !args.new_run)
      for (const [k, v] of Object.entries(carried.args))
        if (args[k] === undefined) args[k] = clone(v);
    return creationRefusal(task, name, args, carried);
  };
  for (const [state, base, carried] of cases) {
    for (const [name, args] of wrongMoves(planArgs)) {
      const task = clone(base);
      const refusal = gate(task, name, clone(args), carried);
      if (!refusal) continue;
      const i = gateText(refusal);
      assert(i >= 0, `${shapeName}/${state}: unknown gate text ${refusal}`);
      tally.texts.add(i);
      if (i === 0) assert.equal(refusal, CREATION_FORM, 'the legacy form is refused whole');
      const text = withNextCall(refusal, task, carried, name, clone(args));
      assert(text.startsWith(refusal + ' NEXT: '), `${shapeName}/${state} ${name}: ${text}`);
      assert.equal(text.indexOf('NEXT: '), refusal.length + 1, 'the gate text stays first');
      // Never a draft, title, narrative or melody text.
      for (const secret of [...draft, melody, '60,62']) assert(!text.includes(secret), text);
      let follow = clone(base);
      for (const [n, a] of parseNext(text, { ...ctx, refused: args })) {
        const got = gate(follow, n, clone(a), carried);
        assert.equal(
          got,
          null,
          `${shapeName}/${state} ${name} -> ${n} ${JSON.stringify(a)}: ${got}`
        );
        if (n === 'lyric_screen') recordCreation(follow, n, a, { exit_code: 0 });
      }
      tally.followed++;
    }
  }
}

test('every gate refusal in every state names a NEXT the gate admits', (t) => {
  const tally = { texts: new Set(), followed: 0 };
  for (const shape of Object.keys(SHAPES)) walkGate(shape, tally);
  assert.equal(tally.texts.size, GATE_TEXTS.length, `gate texts reached: ${[...tally.texts]}`);
  assert(tally.followed > 200, `followed ${tally.followed}`);
  t.diagnostic(`gate: ${tally.followed} refusals followed and admitted`);
});

// ── 1b. The word-check follows the plan ─────────────────────────────────────
// A create session enforces sweep, plan, screen, grade, revise. The screen's
// receipt names the plan it ran under, and a grade needs the receipt of its
// own plan. Each walk is built from recordCreation alone, and every refusal's
// NEXT is parsed and sent back through the gate.
const LINES = ['<line 1>', '<line 2>'];
const WORDS = { words: [...SCREEN_WORDS] };
const SCREEN_AFTER_PLAN =
  "CREATION_ORDER: a new song's lyric_screen comes after its lyric_plan, and its receipt is recorded for that plan. Call lyric_sweep, then lyric_plan, before lyric_screen.";
// The same refusal once a sweep is on record: the plan is what is missing.
const SCREEN_AFTER_SWEPT_PLAN =
  "CREATION_ORDER: a new song's lyric_screen comes after its lyric_plan, and its receipt is recorded for that plan. Call lyric_plan before lyric_screen.";
const GRADE_NEEDS_SCREEN =
  'CREATION_ORDER: lyric_grade needs one answered lyric_screen under this plan, and none is on record for it.';
// The call a plan with no word-check under it names: after "NEXT: " in a
// refusal, after "Call " in the plan verdict's `next`.
const screenThenGradeCall = (seed, lines = LINES.length) =>
  `lyric_screen with candidate words for this plan's rhymes; then lyric_grade with seed ${seed} and the complete ${lines}-line draft.`;
const screenThenGrade = (seed, lines) => `NEXT: ${screenThenGradeCall(seed, lines)}`;
const WALK = {
  sweepArgs: legacyStated({ seed_from: 10, count: 10 }),
  newDraft: LINES,
  graded: LINES,
};
// A task that has swept and planned seed 16, with no screen.
function sweptAndPlanned() {
  const t = fresh();
  recordCreation(t, 'lyric_sweep', WALK.sweepArgs, { exit_code: 0, accepted_shown: [16, 17] });
  const p = planReceipt(SHAPES.none, 16);
  recordCreation(t, 'lyric_plan', { seed: 16 }, p);
  return { t, p };
}
// The refusal as a caller reads it, with each call its NEXT names sent through
// the gate: all must be admitted. A screen it names is recorded as answered.
function followNext(task, refusal, name, ctx = WALK) {
  const text = withNextCall(refusal, task, null, name);
  for (const [n, a] of parseNext(text, ctx)) {
    assert.equal(creationRefusal(task, n, clone(a), null), null, `${n}, after: ${text}`);
    if (n === 'lyric_screen') recordCreation(task, n, a, { exit_code: 0 });
  }
  return text;
}

// THE WAY ON AFTER AN ENGINE CHANGE STOPS A HELD RUN, in the maintained
// client (the owner's ruling of 29 Nov 2026; the stop's own words are pinned
// in test_state_codec.mjs). The stop names two calls: the export, and for a
// planned song a grade of the lines it returns. A guard: the gate lets the
// export through, admits that grade while the stopped run is still held, and
// then admits a new run of those lines.
test('a held run an engine change stopped: the export is not gated and the grade the stop names is admitted', () => {
  const { t, p } = sweptAndPlanned();
  recordCreation(t, 'lyric_screen', clone(WORDS), { exit_code: 0 });
  recordCreation(t, 'lyric_grade', { seed: 16, draft: LINES }, gradeReceipt(p, LINES));
  const held = { seed: 16, args: { seed: 16, draft: LINES, state: 'carried-state' } };
  const before = JSON.stringify(t);
  assert.equal(
    creationRefusal(t, 'lyric_revise', { recover_only: true, state: 'carried-state' }, held),
    null
  );
  recordCreation(t, 'lyric_revise', { recover_only: true, state: 'carried-state' }, null);
  assert.equal(JSON.stringify(t), before, 'the export leaves the receipts as they were');
  // The lines the export returns are the run's accepted lines, not the graded draft.
  const recovered = [...LINES.slice(1), LINES[0]];
  assert.equal(creationRefusal(t, 'lyric_grade', { seed: 16, draft: recovered }, held), null);
  recordCreation(t, 'lyric_grade', { seed: 16, draft: recovered }, gradeReceipt(p, recovered));
  assert.equal(
    creationRefusal(t, 'lyric_revise', { seed: 16, draft: recovered, new_run: true }, held),
    null
  );
});

test('the word-check follows the plan: a screen before it and a grade without it are refused, and each NEXT is admitted', () => {
  const shape = SHAPES.want;
  const ctx = { ...WALK, sweepArgs: { seed_from: 10, count: 10, ...shape.sweep } };
  const t = fresh();
  // Nothing on record: the screen is refused, and its NEXT is the sweep.
  assert.equal(creationRefusal(t, 'lyric_screen', clone(WORDS)), SCREEN_AFTER_PLAN);
  assert.equal(
    followNext(t, SCREEN_AFTER_PLAN, 'lyric_screen', ctx),
    `${SCREEN_AFTER_PLAN} ${SWEEP_LINE}`
  );
  // A sweep and no plan: the refusal names the plan alone, as its NEXT does.
  recordCreation(t, 'lyric_sweep', ctx.sweepArgs, { exit_code: 0, accepted_shown: [16, 17] });
  assert.equal(creationRefusal(t, 'lyric_screen', clone(WORDS)), SCREEN_AFTER_SWEPT_PLAN);
  assert.equal(
    followNext(t, SCREEN_AFTER_SWEPT_PLAN, 'lyric_screen', ctx),
    `${SCREEN_AFTER_SWEPT_PLAN} NEXT: lyric_plan with seed 16, form ${FORM}, wants ["lines<=30"].`
  );
  // A screen that ran all the same leaves nothing: there is no plan to record it for.
  recordCreation(t, 'lyric_screen', WORDS, { exit_code: 0 });
  recordCreation(t, 'lyric_screen', WORDS, { exit_code: 2 });
  assert.equal(t.workflow.screen, null);
  assert.equal(t.workflow.screen_attempt, undefined);
  // The plan is admitted and recorded with no screen.
  const planArgs = { seed: 16, ...shape.plan };
  assert.equal(creationRefusal(t, 'lyric_plan', clone(planArgs)), null);
  const p = planReceipt(shape, 16);
  recordCreation(t, 'lyric_plan', planArgs, p);
  assert.equal(t.workflow.plan?.sha256, p.plan_sha256);
  // The grade, and a revise with nothing graded under the plan, are refused
  // for the screen, with or without a draft.
  for (const [name, args] of [
    ['lyric_grade', { seed: 16, draft: LINES }],
    ['lyric_grade', { seed: 16 }],
    ['lyric_revise', { seed: 16, draft: LINES }],
    ['lyric_revise', { seed: 16 }],
  ])
    assert.equal(creationRefusal(t, name, clone(args)), GRADE_NEEDS_SCREEN, name);
  // Followed: the screen is admitted and recorded for this plan, then the grade is admitted.
  assert.equal(
    followNext(t, GRADE_NEEDS_SCREEN, 'lyric_grade', ctx),
    `${GRADE_NEEDS_SCREEN} ${screenThenGrade(16)}`
  );
  assert.deepEqual(t.workflow.screen, {
    words: [...SCREEN_WORDS],
    relation: null,
    plan_sha256: p.plan_sha256,
  });
  assert.equal(creationRefusal(t, 'lyric_grade', { seed: 16, draft: LINES }), null);
});

test('a replacement plan needs a word-check of its own before its grade', () => {
  const { t, p: a } = sweptAndPlanned();
  recordCreation(t, 'lyric_screen', WORDS, { exit_code: 0 });
  assert.equal(t.workflow.screen?.plan_sha256, a.plan_sha256);
  assert.equal(creationRefusal(t, 'lyric_grade', { seed: 16, draft: LINES }), null);
  // Plan B is admitted with no screen of its own, and replaces plan A.
  const b = planReceipt(SHAPES.none, 17);
  assert.notEqual(b.plan_sha256, a.plan_sha256);
  assert.equal(creationRefusal(t, 'lyric_plan', { seed: 17 }), null);
  recordCreation(t, 'lyric_plan', { seed: 17 }, b);
  assert.equal(t.workflow.plan?.sha256, b.plan_sha256);
  // The screen on record is plan A's: plan B's grade is refused until its own.
  assert.equal(t.workflow.screen.plan_sha256, a.plan_sha256);
  assert.equal(creationRefusal(t, 'lyric_grade', { seed: 17, draft: LINES }), GRADE_NEEDS_SCREEN);
  assert.equal(
    followNext(t, GRADE_NEEDS_SCREEN, 'lyric_grade'),
    `${GRADE_NEEDS_SCREEN} ${screenThenGrade(17)}`
  );
  assert.equal(t.workflow.screen.plan_sha256, b.plan_sha256);
  assert.equal(creationRefusal(t, 'lyric_grade', { seed: 17, draft: LINES }), null);
  // The same plan recorded again is the same plan: its screen still stands.
  recordCreation(t, 'lyric_plan', { seed: 17 }, b);
  assert.equal(creationRefusal(t, 'lyric_grade', { seed: 17, draft: LINES }), null);
});

test('a planner changed between plan and grade: the grade names a new plan, and the way on through a new plan is admitted', () => {
  const { t, p } = sweptAndPlanned();
  recordCreation(t, 'lyric_screen', WORDS, { exit_code: 0 });
  // The grade builds seed 16's plan again, and a deployed planner builds a
  // different one: no receipt can be written under the recorded plan.
  const rebuilt = planReceipt(SHAPES.none, 16);
  rebuilt.plan.sections = [{ name: 'VERSE' }, { name: 'VERSE' }];
  rebuilt.plan_sha256 = sha(rebuilt.plan);
  assert.notEqual(rebuilt.plan_sha256, p.plan_sha256);
  recordCreation(t, 'lyric_grade', { seed: 16, draft: LINES }, gradeReceipt(rebuilt, LINES));
  assert.equal(t.workflow.grade, null);
  assert.equal(t.workflow.grade_attempt.cause, 'plan_changed');
  const CHANGED =
    "CREATION_ORDER: lyric_grade rebuilt seed 16's plan and got a different plan from the one on record (the planner changed after lyric_plan ran), so no grade under the recorded plan can be written. Call lyric_plan again with seed 16; then lyric_screen and lyric_grade under the new plan.";
  // Grading again, or revising with nothing graded, is refused with the way on.
  for (const [name, args] of [
    ['lyric_grade', { seed: 16, draft: LINES }],
    ['lyric_revise', { seed: 16 }],
    ['lyric_revise', { seed: 16, draft: LINES }],
  ])
    assert.equal(creationRefusal(t, name, clone(args)), CHANGED, name);
  assert.equal(
    followNext(t, CHANGED, 'lyric_grade'),
    `${CHANGED} NEXT: lyric_plan with seed 16, form ${FORM}.`
  );
  // The new plan replaces the old one; its own screen, then its grade, are admitted.
  recordCreation(t, 'lyric_plan', { seed: 16 }, rebuilt);
  assert.equal(t.workflow.plan.sha256, rebuilt.plan_sha256);
  assert.equal(creationRefusal(t, 'lyric_grade', { seed: 16, draft: LINES }), GRADE_NEEDS_SCREEN);
  followNext(t, GRADE_NEEDS_SCREEN, 'lyric_grade');
  assert.equal(creationRefusal(t, 'lyric_grade', { seed: 16, draft: LINES }), null);
  recordCreation(t, 'lyric_grade', { seed: 16, draft: LINES }, gradeReceipt(rebuilt, LINES));
  assert.equal(t.workflow.grade?.plan_sha256, rebuilt.plan_sha256);
});

test('a stale plan is planned again under its own sweep, not the newest one, and with none on record under the newest sweep', () => {
  // Two sweeps that differ in length; the lengths come from the form table.
  const row = FORM_ROWS.find((r) => r.form === SHAPES.none.sweep.form);
  const [own, other] = [row.min_lines, row.min_lines + 1];
  for (const relation of [undefined, 'draw']) {
    const t = fresh();
    const first = legacyStated({ seed_from: 30, count: 2, lines: own });
    const later = legacyStated({ seed_from: 32, count: 2, lines: other });
    if (relation) {
      first.draw = [...new Set([...(first.draw || []), 'relation'])];
      later.draw = [...new Set([...(later.draw || []), 'relation'])];
    }
    recordCreation(t, 'lyric_sweep', first, { exit_code: 0, accepted_shown: [31] });
    const p = planReceipt({ request: { form: first.form, lines: own } }, 31);
    recordCreation(t, 'lyric_plan', { seed: 31, form: first.form, lines: own }, p);
    assert.equal(t.workflow.plan?.sha256, p.plan_sha256);
    recordCreation(t, 'lyric_sweep', later, { exit_code: 0, accepted_shown: [32] });
    recordCreation(t, 'lyric_screen', WORDS, { exit_code: 0 });
    const rebuilt = planReceipt({ request: { form: first.form, lines: own } }, 31);
    rebuilt.plan.sections = [{ name: 'VERSE' }, { name: 'VERSE' }];
    rebuilt.plan_sha256 = sha(rebuilt.plan);
    recordCreation(t, 'lyric_grade', { seed: 31, draft: LINES }, gradeReceipt(rebuilt, LINES));
    assert.equal(t.workflow.grade_attempt.cause, 'plan_changed');
    // The named plan carries the stale plan's own sweep's length, and is admitted.
    const next = nextCreationCall(t, null, 'lyric_grade');
    assert.equal(next.tool, 'lyric_plan');
    assert.equal(next.args.seed, 31);
    assert.equal(next.args.lines, own);
    assert.equal(
      creationRefusal(t, 'lyric_plan', clone(next.args), null),
      null,
      JSON.stringify(next.args)
    );
    // A session that no longer holds that sweep plans the newest sweep's own
    // seed and coordinates, which the gate admits; so does a later sweep.
    t.workflow.sweeps = t.workflow.sweeps.slice(1);
    for (const fresh_ of [null, legacyStated({ seed_from: 100, count: 2, lines: own })]) {
      if (fresh_) recordCreation(t, 'lyric_sweep', fresh_, { exit_code: 0, accepted_shown: [100] });
      const newest = t.workflow.sweeps[t.workflow.sweeps.length - 1];
      for (const after of ['lyric_grade', 'lyric_sweep', 'lyric_plan']) {
        const n = nextCreationCall(t, null, after);
        assert.equal(n.tool, 'lyric_plan', after);
        assert.equal(n.args.seed, newest.accepted[0], after);
        assert.equal(
          creationRefusal(t, 'lyric_plan', clone(n.args), null),
          null,
          JSON.stringify(n.args)
        );
      }
    }
  }
});

test('a sweep recorded after the grade found the plan stale names the plan to make, not the stale one', () => {
  // The lengths come from the form table: the stale plan's sweep, then the
  // person's newer one.
  const row = FORM_ROWS.find((r) => r.form === SHAPES.none.sweep.form);
  const [own, newer] = [row.min_lines, row.min_lines + 1];
  const t = fresh();
  const first = legacyStated({ seed_from: 30, count: 2, lines: own });
  recordCreation(t, 'lyric_sweep', first, { exit_code: 0, accepted_shown: [31] });
  const p = planReceipt({ request: { form: first.form, lines: own } }, 31);
  recordCreation(t, 'lyric_plan', { seed: 31, form: first.form, lines: own }, p);
  recordCreation(t, 'lyric_screen', WORDS, { exit_code: 0 });
  const rebuilt = planReceipt({ request: { form: first.form, lines: own } }, 31);
  rebuilt.plan.sections = [{ name: 'VERSE' }, { name: 'VERSE' }];
  rebuilt.plan_sha256 = sha(rebuilt.plan);
  recordCreation(t, 'lyric_grade', { seed: 31, draft: LINES }, gradeReceipt(rebuilt, LINES));
  assert.equal(t.workflow.grade_attempt.cause, 'plan_changed');
  const later = legacyStated({ seed_from: 40, count: 2, lines: newer });
  recordCreation(t, 'lyric_sweep', later, { exit_code: 0, accepted_shown: [41] });
  for (const after of ['lyric_grade', 'lyric_sweep', 'lyric_plan', undefined]) {
    const next = nextCreationCall(t, null, after);
    assert.equal(next.tool, 'lyric_plan', String(after));
    assert.equal(next.args.seed, 41, String(after));
    assert.equal(next.args.lines, newer, String(after));
    assert.equal(creationRefusal(t, 'lyric_plan', clone(next.args), null), null);
  }
  // The grade's refusal names no seed of its own beside that NEXT.
  const refusal = creationRefusal(t, 'lyric_grade', { seed: 31, draft: LINES });
  assert.match(refusal, /Call lyric_plan again; then lyric_screen/);
  assert.match(
    withNextCall(refusal, t, null, 'lyric_grade'),
    new RegExp(`NEXT: lyric_plan with seed 41, form ${FORM}, lines ${newer}\\.$`)
  );
});

test('a grade or revise that sends a recorded declaration in another spelling runs on the recorded spelling', () => {
  // The plan request holds each declaration as the planner recorded it; the
  // call sends the same declaration reordered or in another case.
  const request = {
    functions: [...SHAPES.every.request.functions],
    wants: [...SHAPES.every.request.wants],
    melody: { ...SHAPES.every.request.melody, bars: 1 },
    narrative: { atoms: ['<A>', '<B>'], junctions: ['<J>'] },
  };
  const sent = {
    functions: [...request.functions].reverse().join(','),
    wants: [...request.wants].reverse(),
    melody: JSON.stringify(Object.fromEntries(Object.entries(request.melody).reverse())),
    narrative: '<a>,<b>/<j>',
  };
  const recorded = {
    functions: request.functions.join(','),
    wants: request.wants,
    melody: JSON.stringify(request.melody),
    narrative: '<A>,<B>/<J>',
  };
  for (const key of Object.keys(sent)) assert.notDeepEqual(sent[key], recorded[key], key);
  const t = fresh();
  const sweep = legacyStated({
    seed_from: 10,
    count: 10,
    form: SHAPES.every.sweep.form,
    lines: 2,
    functions: recorded.functions,
    melody: recorded.melody,
    want: recorded.wants,
  });
  recordCreation(t, 'lyric_sweep', sweep, { exit_code: 0, accepted_shown: [16] });
  const p = planReceipt({ request: { form: sweep.form, lines: 2, ...request } }, 16);
  const planCall = {
    seed: 16,
    form: sweep.form,
    lines: 2,
    functions: recorded.functions,
    melody: recorded.melody,
    wants: recorded.wants,
    narrative: recorded.narrative,
  };
  recordCreation(t, 'lyric_plan', planCall, p);
  assert.equal(t.workflow.plan?.sha256, p.plan_sha256, 'the plan records');
  recordCreation(t, 'lyric_screen', WORDS, { exit_code: 0 });
  for (const name of ['lyric_grade', 'lyric_revise']) {
    if (name === 'lyric_revise')
      recordCreation(t, 'lyric_grade', { seed: 16, draft: LINES }, gradeReceipt(p, LINES));
    for (const key of Object.keys(sent)) {
      const args = { seed: 16, draft: LINES, [key]: clone(sent[key]) };
      assert.equal(creationRefusal(t, name, args), null, `${name} ${key}`);
      assert.deepEqual(args[key], recorded[key], `${name} ${key}`);
    }
    // A section function's name keeps its case: the roster in upper case is
    // another roster.
    const upper = { seed: 16, draft: LINES, functions: recorded.functions.toUpperCase() };
    assert.notEqual(upper.functions, recorded.functions);
    assert.match(creationRefusal(t, name, upper), /^CREATION_PLAN: functions differs/, name);
  }
});

test('a run under way keeps the spelling it was started with; a new run takes the recorded one', () => {
  // A run started before the gate restored the recorded spelling holds the
  // roster as it was sent, and so does its continuation; the run compares each
  // call with its own declarations byte for byte.
  const request = { functions: [...SHAPES.every.request.functions] };
  const recorded = request.functions.join(',');
  const sent = [...request.functions].reverse().join(',');
  assert.notEqual(sent, recorded);
  const t = fresh();
  const sweep = legacyStated({ seed_from: 10, count: 10, functions: recorded });
  recordCreation(t, 'lyric_sweep', sweep, { exit_code: 0, accepted_shown: [16] });
  const p = planReceipt({ request: { form: sweep.form, ...request } }, 16);
  recordCreation(t, 'lyric_plan', { seed: 16, form: sweep.form, functions: recorded }, p);
  recordCreation(t, 'lyric_screen', WORDS, { exit_code: 0 });
  recordCreation(t, 'lyric_grade', { seed: 16, draft: LINES }, gradeReceipt(p, LINES));
  t.workflow.started = { plan_sha256: t.workflow.plan.sha256 };
  const runArgs = { seed: 16, form: sweep.form, functions: sent, draft: LINES };
  const continuation = { seed: 16, args: clone(runArgs) };
  const call = { ...clone(continuation.args), answer: 'a' };
  assert.equal(creationRefusal(t, 'lyric_revise', call, continuation), null);
  assert.equal(call.functions, sent, 'the continuing call keeps the run spelling');
  const fresh_ = { ...clone(runArgs), new_run: true };
  assert.equal(creationRefusal(t, 'lyric_revise', fresh_, continuation), null);
  assert.equal(fresh_.functions, recorded, 'a new run takes the recorded spelling');
});

test('a continuing revise that resends a declaration in another spelling is carried on the run spelling', () => {
  // The run opened on the spelling the plan recorded (the gate wrote it back);
  // a later call sends the same roster reversed, and is given the run's.
  const request = { functions: [...SHAPES.every.request.functions] };
  const recorded = request.functions.join(',');
  const sent = [...request.functions].reverse().join(',');
  assert.notEqual(sent, recorded);
  const t = fresh();
  const sweep = legacyStated({ seed_from: 10, count: 10, functions: recorded });
  recordCreation(t, 'lyric_sweep', sweep, { exit_code: 0, accepted_shown: [16] });
  const p = planReceipt({ request: { form: sweep.form, ...request } }, 16);
  recordCreation(t, 'lyric_plan', { seed: 16, form: sweep.form, functions: recorded }, p);
  recordCreation(t, 'lyric_screen', WORDS, { exit_code: 0 });
  recordCreation(t, 'lyric_grade', { seed: 16, draft: LINES }, gradeReceipt(p, LINES));
  t.workflow.started = { plan_sha256: t.workflow.plan.sha256 };
  for (const [run, call] of [
    [recorded, sent],
    [sent, recorded],
  ]) {
    // Both shapes a host holds a run in: the SDK's `args`, the chat's `decl`.
    for (const held of [
      { seed: 16, args: { seed: 16, form: sweep.form, functions: run, draft: LINES } },
      { seed: 16, decl: { seed: 16, form: sweep.form, functions: run } },
    ]) {
      const args = { seed: 16, functions: call, draft: LINES, answer: 'a' };
      assert.equal(creationRefusal(t, 'lyric_revise', args, held), null);
      assert.equal(args.functions, run, `${call} is carried as the run's ${run}`);
    }
  }
});

test('a run whose first revise was interrupted keeps its own spelling on resume', () => {
  // The run opened on the caller's spelling (a session saved before the gate
  // wrote the recorded one back); its first revise stopped at exit 5, so no
  // start is on record, and the host holds the run.
  const request = { functions: [...SHAPES.every.request.functions] };
  const recorded = request.functions.join(',');
  const sent = [...request.functions].reverse().join(',');
  assert.notEqual(sent, recorded);
  const t = fresh();
  const sweep = legacyStated({ seed_from: 10, count: 10, functions: recorded });
  recordCreation(t, 'lyric_sweep', sweep, { exit_code: 0, accepted_shown: [16] });
  const p = planReceipt({ request: { form: sweep.form, ...request } }, 16);
  recordCreation(t, 'lyric_plan', { seed: 16, form: sweep.form, functions: recorded }, p);
  recordCreation(t, 'lyric_screen', WORDS, { exit_code: 0 });
  recordCreation(t, 'lyric_grade', { seed: 16, draft: LINES }, gradeReceipt(p, LINES));
  const opening = { seed: 16, form: sweep.form, functions: sent, draft: LINES };
  recordCreation(t, 'lyric_revise', opening, { exit_code: 5, state: 'S' });
  assert.equal(t.workflow.started ?? null, null, 'an interrupted revise records no start');
  for (const held of [
    { seed: 16, args: { ...clone(opening), state: 'S' } },
    { seed: 16, decl: { seed: 16, form: sweep.form, functions: sent } },
  ]) {
    const args = { seed: 16, functions: sent, draft: LINES };
    assert.equal(creationRefusal(t, 'lyric_revise', args, held), null);
    assert.equal(args.functions, sent, 'the resumed run keeps the spelling it opened on');
  }
  const fresh_ = { ...clone(opening), new_run: true };
  assert.equal(
    creationRefusal(t, 'lyric_revise', fresh_, { seed: 16, args: { state: 'S' } }),
    null
  );
  assert.equal(fresh_.functions, recorded, 'a new run takes the recorded spelling');
});

test('an edit run resent a declaration in another spelling continues; a moved one is refused', async () => {
  const dir = mkdtempSync(join(tmpdir(), 'edit-respelled-'));
  try {
    const sessions = new WorkflowSessions({ store: new JobStore(dir) });
    const session = sessions.fresh('lyrics', { phase: 'edit' });
    session.native.continuation = { args: { draft: other, scheme: 'AA', relation } };
    // The same relation in another case is the run's own declaration.
    const respelled = relation.toUpperCase();
    assert.notEqual(respelled, relation);
    let refused = null;
    try {
      await executeNative(session, 'lyric_revise', { relation: respelled });
    } catch (error) {
      refused = error;
    }
    assert.doesNotMatch(String(refused?.message), /SESSION_CONTINUATION/);
    const moved = ELIGIBLE.find((r) => r.toLowerCase() !== relation.toLowerCase());
    await assert.rejects(
      executeNative(session, 'lyric_revise', { relation: moved }),
      /^Error: SESSION_CONTINUATION: relation differs from the recorded run/
    );
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('a stale plan whose own sweep is no longer on record names no seed of its own', () => {
  // The session keeps its newest eight sweeps: eight more accepted sweeps push
  // out the one the plan was made from. Lengths come from the form table.
  const row = FORM_ROWS.find((r) => r.form === SHAPES.none.sweep.form);
  const [own, newer] = [row.min_lines, row.min_lines + 1];
  const t = fresh();
  const first = legacyStated({ seed_from: 30, count: 2, lines: own });
  recordCreation(t, 'lyric_sweep', first, { exit_code: 0, accepted_shown: [31] });
  const p = planReceipt({ request: { form: first.form, lines: own } }, 31);
  recordCreation(t, 'lyric_plan', { seed: 31, form: first.form, lines: own }, p);
  for (let i = 0; i < 8; i++)
    recordCreation(
      t,
      'lyric_sweep',
      legacyStated({ seed_from: 100 + 10 * i, count: 2, lines: newer }),
      {
        exit_code: 0,
        accepted_shown: [101 + 10 * i],
      }
    );
  assert.ok(t.workflow.sweeps.every((s) => !s.accepted.includes(31)));
  recordCreation(t, 'lyric_screen', WORDS, { exit_code: 0 });
  const rebuilt = planReceipt({ request: { form: first.form, lines: own } }, 31);
  rebuilt.plan.sections = [{ name: 'VERSE' }, { name: 'VERSE' }];
  rebuilt.plan_sha256 = sha(rebuilt.plan);
  recordCreation(t, 'lyric_grade', { seed: 31, draft: LINES }, gradeReceipt(rebuilt, LINES));
  assert.equal(t.workflow.grade_attempt.cause, 'plan_changed');
  assert.equal(t.workflow.grade_attempt.swept_after, undefined);
  const refusal = creationRefusal(t, 'lyric_grade', { seed: 31, draft: LINES });
  assert.match(refusal, /Call lyric_plan again; then lyric_screen/);
  const next = nextCreationCall(t, null, 'lyric_grade');
  assert.equal(next.args.seed, 171);
  assert.equal(creationRefusal(t, 'lyric_plan', clone(next.args), null), null);
  assert.match(
    creationRefusal(t, 'lyric_plan', { ...clone(next.args), seed: 31 }, null),
    /No recorded sweep accepted seed 31/
  );
});

test('a stale plan planned again keeps the title and per-group types it declared, and says when it cannot keep them', () => {
  const row = FORM_ROWS.find((r) => r.form === SHAPES.none.sweep.form);
  const own = row.min_lines;
  const declared = { title: '<title>', group_types: [{ group: 1, type: 2 }] };
  const t = fresh();
  const sweep = legacyStated({ seed_from: 30, count: 2, lines: own });
  recordCreation(t, 'lyric_sweep', sweep, { exit_code: 0, accepted_shown: [31] });
  const p = planReceipt({ request: { form: sweep.form, lines: own, ...declared } }, 31);
  recordCreation(t, 'lyric_plan', { seed: 31, form: sweep.form, lines: own, ...declared }, p);
  assert.equal(t.workflow.plan?.sha256, p.plan_sha256);
  recordCreation(t, 'lyric_screen', WORDS, { exit_code: 0 });
  const rebuilt = planReceipt({ request: { form: sweep.form, lines: own, ...declared } }, 31);
  rebuilt.plan.sections = [{ name: 'VERSE' }, { name: 'VERSE' }];
  rebuilt.plan_sha256 = sha(rebuilt.plan);
  recordCreation(t, 'lyric_grade', { seed: 31, draft: LINES }, gradeReceipt(rebuilt, LINES));
  // The published call carries what the plan declared, and the gate admits it.
  const next = nextCreationCall(t, null, 'lyric_grade');
  assert.equal(next.args.title, declared.title);
  assert.deepEqual(next.args.group_types, declared.group_types);
  assert.equal(creationRefusal(t, 'lyric_plan', clone(next.args), null), null);
  // The NEXT line names them without printing the title's text.
  const line = formatNextCall(next);
  assert.ok(!line.includes(declared.title), line);
  assert.match(line, /title: the plan's title unchanged/);
  // Under another seed the title still holds; the group types, which named
  // the old seed's groups, are not carried, and the call says so.
  t.workflow.sweeps = [];
  const other = legacyStated({ seed_from: 100, count: 2, lines: own });
  recordCreation(t, 'lyric_sweep', other, { exit_code: 0, accepted_shown: [100] });
  const moved = nextCreationCall(t, null, 'lyric_grade');
  assert.equal(moved.args.seed, 100);
  assert.equal(moved.args.title, declared.title);
  assert.equal(moved.args.group_types, undefined);
  assert.deepEqual(moved.dropped, ['group_types']);
  assert.match(
    formatNextCall(moved),
    /no group_types: the recorded plan's group_types named seed 31's groups/
  );
  assert.equal(creationRefusal(t, 'lyric_plan', clone(moved.args), null), null);
  // The published outcome says the same as data, and leaves going on without
  // them to the person: after the sweep, and on a refused tool's receipt.
  const dropped = [{ field: 'group_types', from_seed: 31 }];
  const verdict = { exit_code: 0, sweep_outcome: 'accepted', accepted_shown: [100] };
  const after = sessionOutcome(clone(t), 'lyric_sweep', verdict, null, other);
  assert.equal(after.kind, 'decision');
  assert.equal(after.by, 'person');
  assert.deepEqual(after.dropped, dropped);
  assert.equal(creationRefusal(clone(t), after.call.tool, clone(after.call.args), null), null);
  const receipt = receiptOutcome(
    { operation_id: 'x', status: 'completed', tool_error: true, tool: 'lyric_grade' },
    { task: { domain: 'lyrics' }, native: { task: clone(t) } },
    'lyrics',
    { seed: 31, draft: LINES }
  );
  assert.equal(receipt.kind, 'decision');
  assert.equal(receipt.by, 'person');
  assert.deepEqual(receipt.dropped, dropped);
  assert.equal(creationRefusal(clone(t), receipt.call.tool, clone(receipt.call.args), null), null);
});

test('a word-check that ran under this plan and did not answer adds its note; one under another plan does not', () => {
  const { t, p } = sweptAndPlanned();
  const NOTE = ' lyric_screen ran in this session but did not answer (exit 2)';
  const NEEDS = 'A grade needs one lyric_screen under its plan that answers (exit 0 or 3): ';
  recordCreation(t, 'lyric_screen', WORDS, { exit_code: 2, refusal: '<why>' });
  assert.equal(t.workflow.screen, null, 'an attempt is not a receipt');
  assert.deepEqual(t.workflow.screen_attempt, {
    exit_code: 2,
    cause: 'other',
    plan_sha256: p.plan_sha256,
  });
  const told = creationRefusal(t, 'lyric_grade', { seed: 16, draft: LINES });
  assert.equal(
    told,
    `${GRADE_NEEDS_SCREEN}${NOTE}; its report names why. ${NEEDS}call lyric_screen again once that cause is fixed.`
  );
  // One that printed past what the connector carries names a smaller request.
  recordCreation(t, 'lyric_screen', WORDS, {
    exit_code: 2,
    refusal: '<screen> printed more than this connector can carry',
  });
  assert.equal(
    creationRefusal(t, 'lyric_revise', { seed: 16 }),
    `${GRADE_NEEDS_SCREEN}${NOTE}: it printed more than this connector can carry, so screening the same request again returns the same result. ${NEEDS}call lyric_screen again with a smaller request.`
  );
  // The NEXT is the same call; once the screen answers, the note and the refusal go.
  assert.equal(followNext(t, told, 'lyric_grade'), `${told} ${screenThenGrade(16)}`);
  assert.equal(t.workflow.screen_attempt, undefined);
  assert.equal(creationRefusal(t, 'lyric_grade', { seed: 16, draft: LINES }), null);
  // An attempt under plan A says nothing about plan B.
  const { t: u, p: a } = sweptAndPlanned();
  recordCreation(u, 'lyric_screen', WORDS, { exit_code: 2, refusal: '<why>' });
  recordCreation(u, 'lyric_plan', { seed: 17 }, planReceipt(SHAPES.none, 17));
  assert.equal(u.workflow.screen_attempt.plan_sha256, a.plan_sha256);
  assert.equal(creationRefusal(u, 'lyric_grade', { seed: 17, draft: LINES }), GRADE_NEEDS_SCREEN);
});

test('a session opened before the screen named its plan: one screen at the grade, and what already stands is not sent back', () => {
  // Receipts as recordCreation writes them, then the screen receipt as a
  // session stored before this change holds it: with no plan named.
  const stored = (...steps) => {
    const { t, p } = sweptAndPlanned();
    recordCreation(t, 'lyric_screen', WORDS, { exit_code: 0 });
    for (const [name, verdict] of steps)
      recordCreation(t, name, { seed: 16, draft: LINES }, verdict(p));
    delete t.workflow.screen.plan_sha256;
    assert.deepEqual(t.workflow.screen, { words: [...SCREEN_WORDS], relation: null });
    return t;
  };
  const grade = ['lyric_grade', (p) => gradeReceipt(p, LINES)];
  // Planned, never graded: refused once at the grade, admitted after one screen.
  const planned = stored();
  assert.equal(
    creationRefusal(planned, 'lyric_grade', { seed: 16, draft: LINES }),
    GRADE_NEEDS_SCREEN
  );
  assert.equal(
    followNext(planned, GRADE_NEEDS_SCREEN, 'lyric_grade'),
    `${GRADE_NEEDS_SCREEN} ${screenThenGrade(16)}`
  );
  assert.equal(planned.workflow.screen.plan_sha256, planned.workflow.plan.sha256);
  assert.equal(creationRefusal(planned, 'lyric_grade', { seed: 16, draft: LINES }), null);
  // A grade already under the plan: a revise takes the graded draft from the
  // record, and the next call the receipts name is that revise. No new screen.
  const graded = stored(grade);
  assert.ok(graded.workflow.grade, 'the grade receipt records');
  const taken = { seed: 16 };
  assert.equal(creationRefusal(graded, 'lyric_revise', taken), null);
  assert.deepEqual(taken.draft, LINES);
  assert.equal(creationRefusal(graded, 'lyric_revise', { seed: 16, draft: LINES }), null);
  assert.equal(
    formatNextCall(nextCreationCall(clone(graded), null, 'lyric_revise')),
    'NEXT: lyric_revise with seed 16 and no draft; the 2-line draft lyric_grade graded is taken from the record. ' +
      'To change a line, grade the changed draft first.'
  );
  assert.deepEqual(graded.workflow.screen, { words: [...SCREEN_WORDS], relation: null });
  // A run under way continues without one.
  const running = stored(grade, ['lyric_revise', () => ({ exit_code: 4 })]);
  assert.equal(
    creationRefusal(
      running,
      'lyric_revise',
      { seed: 16, draft: LINES, answer: '<answer>' },
      { seed: 16 }
    ),
    null
  );
  // A finished song stays qualified.
  const finished = stored(grade, ['lyric_revise', () => ({ exit_code: 0 })]);
  assert.equal(creationQualified(finished), true);
});

// A HOST'S OUTCOME CALL IS FOLLOWED AS DATA. A client that reads only
// `outcome.call` sends exactly its tool and args, with nothing added from the
// NEXT line's prose, and the gate admits it: the sweep's melody is in it.
test("a host's outcome call after a sweep is admitted as sent, the sweep's melody included", () => {
  const verdict = { exit_code: 0, sweep_outcome: 'accepted', accepted_shown: [16, 17] };
  for (const shape of Object.keys(SHAPES)) {
    const { at, sweepArgs } = states(shape);
    const out = sessionOutcome(clone(at.swept), 'lyric_sweep', verdict, null, sweepArgs);
    assert.equal(out.kind, 'next_call', shape);
    assert.equal(out.call.tool, 'lyric_plan', shape);
    assert.deepEqual(Object.keys(out.call).sort(), ['args', 'tool'], shape);
    const task = clone(at.swept);
    assert.equal(creationRefusal(task, out.call.tool, clone(out.call.args)), null, shape);
    assert.equal(
      out.call.args.melody,
      sweepArgs.melody,
      `${shape}: the call carries the sweep's own melody, or none`
    );
    // Recorded as sent, the plan stands as the session's plan.
    recordCreation(task, 'lyric_plan', clone(out.call.args), planReceipt(SHAPES[shape], 16));
    assert.ok(task.workflow.plan, `${shape}: the plan records`);
  }
});

test('the derivation reads the receipts: plan coordinates, later pages, re-plans, held runs', () => {
  const { at, planArgs } = states('every');
  // A sweep and no plan: the plan with every coordinate, and no screen first.
  assert.equal(
    formatNextCall(nextCreationCall(clone(at.swept), null, 'lyric_plan')),
    'NEXT: lyric_plan with seed 16, ' +
      `form ${JSON.stringify(everyForm)}, lines 2, functions "verse,chorus", wants ["before=verse,chorus","lines<=30"], ` +
      "melody: the sweep's melody unchanged."
  );
  // A plan with no word-check under it: the screen, then the grade it is for.
  // The call names no words (they are the writer's); the seed is the grade's.
  assert.deepEqual(nextCreationCall(clone(at.planned), null, 'lyric_grade'), {
    tool: 'lyric_screen',
    args: {},
    seed: 16,
    lines: 2,
  });
  for (const reached of ['lyric_grade', 'lyric_revise', undefined])
    assert.equal(
      formatNextCall(nextCreationCall(clone(at.planned), null, reached)),
      "NEXT: lyric_screen with candidate words for this plan's rhymes; " +
        'then lyric_grade with seed 16 and the complete 2-line draft.'
    );
  // The screen on record under the plan: the grade.
  assert.equal(
    formatNextCall(nextCreationCall(clone(at.screened), null, 'lyric_grade')),
    'NEXT: lyric_grade with seed 16 and the complete 2-line draft.'
  );
  // ~~relation~~ is no coordinate since 2026-12-07 (owner's ruling, "Remove the setting").
  assert.deepEqual(SWEEP_COORDINATES, ['form', 'lines', 'functions', 'melody']);
  // A later sweep page: the plan the caller is reaching for is that page's.
  assert.match(
    formatNextCall(nextCreationCall(clone(at.later_page), null, 'lyric_plan')),
    /^NEXT: lyric_plan with seed 23, /
  );
  // ... and a grade still answers for the recorded plan.
  assert.equal(
    formatNextCall(nextCreationCall(clone(at.later_page), null, 'lyric_grade')),
    'NEXT: lyric_grade with seed 16 and the complete 2-line draft.'
  );
  // A re-plan: the screen on record is the first plan's, so the new plan's
  // grade is reached through a screen of its own.
  assert.equal(
    formatNextCall(nextCreationCall(clone(at.replanned), null, 'lyric_revise')),
    "NEXT: lyric_screen with candidate words for this plan's rhymes; " +
      'then lyric_grade with seed 17 and the complete 2-line draft.'
  );
  const rescreened = clone(at.replanned);
  recordCreation(rescreened, 'lyric_screen', { words: [...SCREEN_WORDS] }, { exit_code: 0 });
  assert.equal(
    formatNextCall(nextCreationCall(rescreened, null, 'lyric_revise')),
    'NEXT: lyric_grade with seed 17 and the complete 2-line draft.'
  );
  const none = states('none');
  assert.equal(
    formatNextCall(nextCreationCall(clone(none.at.swept), null, 'lyric_plan')),
    `NEXT: lyric_plan with seed 16, form ${FORM}.`
  );
  assert.equal(
    formatNextCall(nextCreationCall(clone(none.at.empty), null, 'lyric_screen')),
    SWEEP_LINE
  );
  const runs = carriedRuns(planArgs);
  assert.match(
    formatNextCall(nextCreationCall(clone(at.started), runs.chat.parked, 'lyric_grade')),
    /^NEXT: lyric_revise with seed 16 and the complete rewritten 2-line draft as draft_text\.$/
  );
  // E28: an uncertified parked run (and an unknown-outcome proposal) names nothing.
  for (const held of HELD) {
    for (const state of Object.keys(at)) {
      assert.equal(nextCreationCall(clone(at[state]), runs.chat[held], 'lyric_grade'), null);
      const text = 'CREATION_DRAFT: the exact complete draft is required.';
      assert.equal(withNextCall(text, clone(at[state]), runs.chat[held], 'lyric_grade'), text);
    }
  }
  // A carried run that does not continue the plan: a fresh run, said so.
  assert.equal(
    formatNextCall(nextCreationCall(clone(at.graded), runs.client.answer, 'lyric_revise')),
    'NEXT: lyric_revise with seed 16, new_run: true and no draft; the 2-line draft lyric_grade graded is taken from the record. ' +
      'To change a line, grade the changed draft first.'
  );
  // A grade receipt written before the draft's text was kept holds only its
  // fingerprint: the caller is still told to send the graded draft, and that
  // call is admitted.
  const legacy = clone(at.graded);
  delete legacy.workflow.grade.draft;
  const told = formatNextCall(nextCreationCall(legacy, null, 'lyric_revise'));
  assert.equal(
    told,
    'NEXT: lyric_revise with seed 16 and the exact 2-line draft lyric_grade graded. ' +
      'To change a line, grade the changed draft first.'
  );
  const ctx = { newDraft: draft, graded: draft };
  for (const [name, args] of parseNext(told, ctx))
    assert.equal(creationRefusal(legacy, name, args, null), null);
});

test('edit sessions, recipe tasks, other texts and raw results pass through unchanged', () => {
  const edit = { domain: 'lyrics', phase: 'edit' };
  const text = 'CREATION_DRAFT: the exact complete draft is required.';
  assert.equal(nextCreationCall(clone(edit), null, 'lyric_grade'), null);
  assert.equal(withNextCall(text, clone(edit), null, 'lyric_grade'), text);
  assert.equal(withNextCall(text, { domain: 'recipe' }, null, 'lyric_grade'), text);
  assert.equal(withNextCall(text, null, null, 'lyric_grade'), text);
  const { at } = states('want');
  for (const plain of ['REFUSED by the connector: x', 'SESSION_EMPTY: y', 'Error: z'])
    assert.equal(withNextCall(plain, clone(at.swept), null, 'lyric_plan'), plain);
  const report = 'ACCEPTED\n    NEXT: lyric_plan with seed 16\n';
  const sweep = {
    content: [{ type: 'text', text: JSON.stringify({ exit_code: 0, report }) }],
  };
  assert.equal(withSweepNext(clone(edit), 'lyric_sweep', sweep, null), sweep);
  assert.equal(withSweepNext(clone(at.swept), 'lyric_plan', sweep, null), sweep);
  assert.equal(
    withSweepNext(clone(at.swept), 'lyric_sweep', { ...sweep, isError: true }, null).content,
    sweep.content
  );
  // A held run: the harness's raw plan line goes, and nothing replaces it.
  const { at: started, planArgs } = states('want');
  for (const held of HELD) {
    const carried = carriedRuns(planArgs).chat[held];
    const out = withSweepNext(clone(started.started), 'lyric_sweep', sweep, carried);
    const shown = JSON.parse(out.content[0].text).report;
    assert.equal(shown, 'ACCEPTED\n', `${held}: ${shown}`);
  }
  const got = withSweepNext(clone(at.swept), 'lyric_sweep', sweep, null);
  assert.equal(
    JSON.parse(got.content[0].text).report,
    `ACCEPTED\n    NEXT: lyric_plan with seed 16, form ${FORM}, wants ["lines<=30"].\n`
  );
});

// ── 2. The maintained client ────────────────────────────────────────────────
async function stubClient(shape, session, dispatched) {
  const { McpServer } = await import('@modelcontextprotocol/sdk/server/mcp.js');
  const { z } = await import('zod');
  const server = new McpServer(
    { name: 'stub', version: '1' },
    { instructions: '=== LYRICS TASK ===\nstub' }
  );
  const any = z.object({}).passthrough();
  for (const name of [
    'lyric_sweep',
    'lyric_screen',
    'lyric_plan',
    'lyric_grade',
    'lyric_revise',
    'lyric_check',
    'lyric_recover',
  ])
    server.registerTool(name, { inputSchema: any.shape }, async (args) => {
      dispatched.push([name, args]);
      return stubResult(shape, name, args);
    });
  const [a, b] = InMemoryTransport.createLinkedPair();
  await server.connect(a);
  const c = await connectConnector({ task: 'lyrics', transport: b, session, verifySurface: false });
  return { c, close: async () => (await c.close(), await server.close()) };
}
const sessionOf = (task, continuation = null) => ({
  version: 1,
  connector_contract: CONNECTOR_CONTRACT_VERSION,
  task: clone(task),
  continuation: clone(continuation),
});

test('the maintained client appends NEXT to every refusal and the NEXT is admitted', async (t) => {
  let followed = 0;
  for (const shapeName of Object.keys(SHAPES)) {
    const { at, sweepArgs, planArgs, shape } = states(shapeName);
    const runs = carriedRuns(planArgs);
    const ctx = { sweepArgs, newDraft: draft, graded: draft };
    const cases = Object.entries(at).map(([state, task]) => [state, task, null]);
    for (const [k, c] of Object.entries(runs.client)) cases.push([`started+${k}`, at.started, c]);
    // A carried run the plan's revision did not start (its draft is not the
    // graded one): the revise NEXT names must start a fresh run.
    cases.push([
      'graded+stale-run',
      at.graded,
      { seed: 16, args: { ...planArgs(16), draft: other, state: 'carried-state' } },
    ]);
    for (const [state, task, carried] of cases) {
      const moves = [
        ...wrongMoves(planArgs),
        // Both CREATION_CONTINUATION texts.
        ['lyric_revise', { seed: 16, draft: other }],
        ['lyric_revise', { seed: 16, draft, state: 'forged' }],
      ];
      for (const [name, args] of moves) {
        const dispatched = [];
        const { c, close } = await stubClient(shape, sessionOf(task, carried), dispatched);
        try {
          let message = null;
          try {
            await c.call(name, clone(args));
          } catch (error) {
            assert.equal(error.beforeDispatch, true);
            message = error.message;
          }
          if (message === null) continue;
          assert.match(message, /^CREATION_(FORM|ORDER|PLAN|DRAFT|GRADE|CONTINUATION): /, message);
          const head = message.slice(0, message.indexOf(' NEXT: '));
          assert(message.indexOf(' NEXT: ') > 0, `${shapeName}/${state} ${name}: ${message}`);
          if (!head.startsWith('CREATION_CONTINUATION')) assert(gateText(head) >= 0, head);
          for (const [n, a] of parseNext(message, { ...ctx, refused: args })) {
            const before = dispatched.length;
            await c.call(n, clone(a));
            assert.equal(dispatched.length, before + 1, `${shapeName}/${state} -> ${n}`);
          }
          followed++;
        } finally {
          await close();
        }
      }
    }
  }
  assert(followed > 200, `followed ${followed}`);
  t.diagnostic(`client: ${followed} refusals followed and admitted`);
});

test('the client names both CREATION_CONTINUATION texts with an admitted NEXT', async () => {
  const { at, planArgs, sweepArgs, shape } = states('want');
  const runs = carriedRuns(planArgs);
  const ctx = { sweepArgs, newDraft: draft, graded: draft };
  for (const [task, carried, args, expected] of [
    [
      at.started,
      runs.client.answer,
      { seed: 16, draft: other },
      "CREATION_CONTINUATION: draft differs from the recorded run. To answer its pending question, call lyric_revise with only `answer` or `answers`; to revise a different draft, grade it with lyric_grade, then call lyric_revise with that exact draft and `new_run: true`. NEXT: lyric_revise with seed 16 and `answer` to the run's pending question; the recorded run supplies its draft and declarations.",
    ],
    [
      at.graded,
      null,
      { seed: 16, draft, state: 'forged' },
      'CREATION_CONTINUATION: this session has no receipt for that run. Send lyric_revise without `state` or `checkpoint`; to start a run, grade the draft with lyric_grade, then call lyric_revise with that exact draft. NEXT: lyric_revise with seed 16 and no draft; the 2-line draft lyric_grade graded is taken from the record. To change a line, grade the changed draft first.',
    ],
  ]) {
    const dispatched = [];
    const { c, close } = await stubClient(shape, sessionOf(task, carried), dispatched);
    try {
      await assert.rejects(c.call('lyric_revise', args), (e) => e.message === expected);
      for (const [n, a] of parseNext(expected, ctx)) await c.call(n, a);
      assert.equal(dispatched.length, 1);
    } finally {
      await close();
    }
  }
});

// ── 3. /chat, with a stubbed model ──────────────────────────────────────────
const nativeFetch = globalThis.fetch;
const TOOLS = [
  'lyric_sweep',
  'lyric_screen',
  'lyric_plan',
  'lyric_grade',
  'lyric_revise',
  'lyric_check',
  'lyric_recover',
];
const surface = {
  instructions: '=== RECIPE TASK === Recipes. === LYRICS TASK === Lyrics.',
  declarations: TOOLS.map((name) => ({ name, parameters: { type: 'object', properties: {} } })),
  workspaceTools: new Set(),
  stateTools: new Set(['lyric_revise']),
};
const reply = (parts) => ({
  ok: true,
  status: 200,
  json: async () => ({
    candidates: [{ content: { parts }, finishReason: 'STOP' }],
    usageMetadata: { promptTokenCount: 10, candidatesTokenCount: 10, thoughtsTokenCount: 0 },
  }),
});
const fc = (name, args) => ({ functionCall: { name, args } });
const lastResponses = (init) =>
  JSON.parse(init.body)
    .contents.at(-1)
    .parts.map((p) => p.functionResponse)
    .filter(Boolean);

// One /chat turn: the wrong move, then whatever its NEXT names.
async function chatTurn({ shape, task, lyric, name, args, ctx }) {
  const dispatched = [];
  let step = 0;
  let refusal = null;
  let seen = null;
  let follow = [];
  globalThis.fetch = async (_url, init) => {
    step++;
    if (step === 1) return reply([fc(name, args)]);
    if (step === 2) {
      const [r] = lastResponses(init);
      seen = r?.response?.error ?? null;
      refusal = seen;
      if (!refusal || !/^CREATION_/.test(refusal) || !refusal.includes(' NEXT: '))
        return reply([{ text: 'done' }]);
      follow = parseNext(refusal, { ...ctx, refused: args });
      return reply(follow.map(([n, a]) => fc(n, a)));
    }
    return reply([{ text: 'done' }]);
  };
  try {
    const out = await runTurn({
      apiKey: 'offline',
      surface,
      userText: 'New love song.',
      limits: { ...LIMITS, maxSteps: 8, maxTurnMs: 5000, maxTurnUsd: 0 },
      task: clone(task),
      lyric: clone(lyric),
      callTool: async (n, a) => {
        dispatched.push([n, a]);
        return stubResult(shape, n, a);
      },
    });
    return { out, refusal, seen, follow, dispatched };
  } finally {
    globalThis.fetch = nativeFetch;
  }
}

test('/chat: the model reads NEXT, the calls row keeps the gate text, and NEXT passes wander, parked and the gate', async (t) => {
  let followed = 0,
    held = 0,
    wandered = 0,
    stepNine = 0;
  for (const shapeName of Object.keys(SHAPES)) {
    const { at, sweepArgs, planArgs, shape } = states(shapeName);
    const runs = carriedRuns(planArgs);
    const ctx = { sweepArgs, newDraft: draft, graded: draft };
    const cases = Object.entries(at).map(([state, task]) => [state, task, null]);
    for (const [k, r] of Object.entries(runs.chat)) cases.push([k, at.started, r]);
    for (const [state, task, lyric] of cases) {
      for (const [name, args] of wrongMoves(planArgs)) {
        const { out, refusal, seen, follow, dispatched } = await chatTurn({
          shape,
          task,
          lyric,
          name,
          args: clone(args),
          ctx,
        });
        const row = out.calls[0];
        // A held run names no NEXT in ANY text the model reads: the gate's,
        // and /chat's own parked refusal, which for an uncertified run is
        // F7 step 9's note (the page path, and the in-task route only on the
        // person's request).
        if (HELD.has(state) && seen) {
          const where = `${shapeName}/${state} ${name}`;
          assert(!/(?:^| )NEXT: /.test(seen), `${where}: a held run names no NEXT: ${seen}`);
          if (
            state === 'uncertified_parked' &&
            /^(?:Error: )?REFUSED by the connector/.test(seen)
          ) {
            for (const phrase of ['Start independent work', '`new_run: true`'])
              assert(seen.includes(phrase), `${where}: step 9's note: ${seen}`);
            stepNine++;
          }
        }
        if (row?.refused_by_connector && !/^CREATION_/.test(row.error)) wandered++;
        if (!row?.error || !/^CREATION_/.test(row.error)) continue;
        const where = `${shapeName}/${state} ${name}`;
        assert(
          gateText(row.error) >= 0,
          `${where}: the row keeps the gate's own text: ${row.error}`
        );
        assert.equal(row.not_run, true);
        if (HELD.has(state)) {
          assert.equal(refusal, row.error, `${where}: no NEXT for a held run`);
          held++;
          continue;
        }
        assert(refusal.startsWith(row.error + ' NEXT: '), `${where}: ${refusal}`);
        assert(follow.length, where);
        const rows = out.calls.slice(1);
        assert.equal(rows.length, follow.length, `${where}: ${JSON.stringify(out.calls)}`);
        for (const r of rows)
          assert(!r.refused_by_connector && !r.not_run, `${where} -> ${r.name}: ${r.error}`);
        assert.deepEqual(
          dispatched.map(([n]) => n),
          follow.map(([n]) => n),
          where
        );
        followed++;
      }
    }
  }
  assert(followed > 200, `followed ${followed}`);
  assert(held > 0, 'the held runs were reached');
  assert(wandered > 0, "/chat's own refusals were reached");
  assert(stepNine > 0, "the uncertified run's parked refusal was reached");
  t.diagnostic(
    `/chat: ${followed} refusals followed and admitted; ${held} held runs named nothing; ${stepNine} parked refusals carried step 9's note and no NEXT; ${wandered} moves refused by wander/parked before the gate`
  );
});

// A new-song sweep sends no legacy `form` (#902): the shape's sweep without
// it, as a model sends it, and the catalog setting such a sweep reports it
// chose, picked from the catalog by seed.
const CATALOG_IDS = JSON.parse(
  readFileSync(new URL('../data/song-forms.json', import.meta.url), 'utf8')
).map((f) => f.id);
const chosen = {
  catalog_form: CATALOG_IDS[16 % CATALOG_IDS.length],
  catalog_variant: 0,
  catalog_counts: [],
};
const automatic = ({ form: _legacy, ...rest }) => rest;

test('a stale catalog plan retains its declared groups through later sweeps', () => {
  const t = fresh();
  const original = CATALOG_IDS.length;
  const sweep = { ...chosen, seed_from: original, count: FORM_ROWS.length };
  const declared = { group_types: [{ group: 1, type: 2 }] };
  const planArgs = { ...chosen, seed: original, ...declared };
  const song_form = { id: chosen.catalog_form, variant: chosen.catalog_variant, counts: {} };
  const p = planReceipt({ request: { song_form, ...declared } }, original);
  recordCreation(t, 'lyric_sweep', sweep, { exit_code: 0, accepted_shown: [original] });
  recordCreation(t, 'lyric_plan', planArgs, p);
  recordCreation(t, 'lyric_screen', WORDS, { exit_code: 0 });
  const rebuilt = clone(p);
  rebuilt.plan.sections.push(...p.plan.sections);
  rebuilt.plan_sha256 = sha(rebuilt.plan);
  recordCreation(t, 'lyric_grade', { seed: original, draft: LINES }, gradeReceipt(rebuilt, LINES));
  assert.equal(t.workflow.grade_attempt.cause, 'plan_changed');
  for (const seed of CATALOG_IDS.keys()) {
    recordCreation(
      t,
      'lyric_sweep',
      { ...sweep, seed_from: seed },
      { exit_code: 0, accepted_shown: [seed] }
    );
  }
  const expected = {
    kind: 'next_call',
    by: 'writer',
    call: { tool: 'lyric_plan', args: planArgs },
  };
  const accepted = t.workflow.sweeps.at(-1);
  const result = { exit_code: 0, sweep_outcome: 'accepted', accepted_shown: accepted.accepted };
  assert.deepEqual(sessionOutcome(t, 'lyric_sweep', result, null, accepted.args), expected);
  assert.deepEqual(
    receiptOutcome(
      { operation_id: 'x', status: 'completed', tool_error: true, tool: 'lyric_grade' },
      { task: { domain: 'lyrics' }, native: { task: clone(t) } },
      'lyrics',
      { seed: original, draft: LINES }
    ),
    expected
  );
  assert.equal(creationRefusal(t, expected.call.tool, clone(expected.call.args)), null);
});

test('/chat: a sweep result shows the derived NEXT to the model', async () => {
  const { at, sweepArgs } = states('every');
  const report = 'ACCEPTED\n      16, 17\n    NEXT: lyric_plan with seed 16\n';
  let seen = null,
    step = 0;
  globalThis.fetch = async (_url, init) => {
    step++;
    if (step === 1) return reply([fc('lyric_sweep', automatic(sweepArgs))]);
    seen = lastResponses(init)[0]?.response;
    return reply([{ text: 'done' }]);
  };
  try {
    await runTurn({
      apiKey: 'offline',
      surface,
      userText: 'New love song.',
      limits: { ...LIMITS, maxSteps: 8, maxTurnMs: 5000, maxTurnUsd: 0 },
      task: clone(at.empty),
      callTool: async () => ({
        content: [
          {
            type: 'text',
            text: JSON.stringify({
              exit_code: 0,
              accepted_shown: [16, 17],
              catalog_selection: chosen,
              report,
            }),
          },
        ],
      }),
    });
  } finally {
    globalThis.fetch = nativeFetch;
  }
  assert.equal(
    seen.report,
    'ACCEPTED\n      16, 17\n    NEXT: lyric_plan ' +
      `with seed 16, catalog_form ${JSON.stringify(chosen.catalog_form)}, catalog_variant 0, catalog_counts [], lines 2, functions "verse,chorus", wants ["before=verse,chorus","lines<=30"], ` +
      "melody: the sweep's melody unchanged.\n"
  );
});

test('/chat: a sweep during an unknown-outcome proposal shows no plan line at all', async () => {
  const { at, sweepArgs, planArgs } = states('every');
  const report = 'ACCEPTED\n      16, 17\n    NEXT: lyric_plan with seed 16\n';
  let seen = null,
    step = 0;
  globalThis.fetch = async (_url, init) => {
    step++;
    if (step === 1) return reply([fc('lyric_sweep', automatic(sweepArgs))]);
    seen = lastResponses(init)[0]?.response;
    return reply([{ text: 'done' }]);
  };
  try {
    await runTurn({
      apiKey: 'offline',
      surface,
      userText: 'New love song.',
      limits: { ...LIMITS, maxSteps: 8, maxTurnMs: 5000, maxTurnUsd: 0 },
      task: clone(at.started),
      lyric: clone(carriedRuns(planArgs).chat.uncertain_proposal),
      callTool: async () => ({
        content: [
          {
            type: 'text',
            text: JSON.stringify({ exit_code: 0, accepted_shown: [16, 17], report }),
          },
        ],
      }),
    });
  } finally {
    globalThis.fetch = nativeFetch;
  }
  assert(seen, 'the sweep ran');
  assert.equal(seen.report, 'ACCEPTED\n      16, 17\n');
});

// ── 4. The real harness: the client and a /mcp session ─────────────────────
// #671 B9/C4: a grade verdict keeps its `next` sentence and gains `next_call`,
// the same call as {tool, args}. A session (the maintained client) and /chat
// read their receipts after the grade is recorded; a raw grade knows only its
// seed.
test('a grade verdict names its next call from the receipts, in a session and in /chat', () => {
  const graded = (task, carried) => {
    const p = planReceipt(SHAPES.none, 16);
    const v = { ...gradeReceipt(p), next: 'raw sentence', next_call: { tool: 'x', args: {} } };
    const result = {
      content: [
        { type: 'text', text: 'the rendered song' },
        { type: 'text', text: JSON.stringify(v) },
      ],
    };
    return JSON.parse(withSweepNext(task, 'lyric_grade', result, carried).content[1].text);
  };
  const { at } = states('none');
  const runs = carriedRuns((seed) => ({ seed }));
  // No run yet: lyric_revise with the seed, no new_run.
  const first = graded(clone(at.graded), null);
  assert.deepEqual(first.next_call, { tool: 'lyric_revise', args: { seed: 16 } });
  // The receipt holds the graded draft, so the call sends none.
  assert.match(
    first.next,
    /^Call lyric_revise with this grade's seed and no draft: the graded draft and its declarations are taken from the record; /
  );
  assert.doesNotMatch(first.next, /new_run|this exact draft/);
  // A run open (the client's continuation, /chat's suspended record), or
  // stopped under this plan: a new run, as the stop's CONTINUE note says.
  for (const carried of [runs.client.answer, runs.chat.suspended, runs.chat.parked, null]) {
    const v = graded(clone(at.started), carried);
    assert.deepEqual(v.next_call, { tool: 'lyric_revise', args: { seed: 16, new_run: true } });
    assert.match(v.next, /^Call lyric_revise with this grade's seed, new_run: true and no draft: /);
  }
  // A grade receipt written before the draft's text was kept: the caller
  // sends the graded draft again, as the sentence always said.
  for (const [state, run] of [
    [
      'graded',
      /^Call lyric_revise with this exact draft, unchanged, and this grade's seed and declarations; /,
    ],
    ['started', /^Call lyric_revise with this exact draft, unchanged, .*, with new_run: true; /],
  ]) {
    const legacy = clone(at[state]);
    delete legacy.workflow.grade.draft;
    const v = graded(legacy, null);
    assert.match(v.next, run);
    assert.deepEqual(Object.keys(v.next_call), ['tool', 'args']);
  }
  // A held run, or a grade with no receipt for this plan (with or without the
  // plan's word-check on record), names none.
  for (const [task, carried] of [
    [at.started, runs.chat.uncertified_parked],
    [at.planned, null],
    [at.screened, null],
  ]) {
    const v = graded(clone(task), carried);
    assert.equal(Object.hasOwn(v, 'next'), false);
    assert.equal(Object.hasOwn(v, 'next_call'), false);
  }
  // An edit session and a raw call keep the raw grade's own fields.
  const edit = graded({ domain: 'lyrics', phase: 'edit' }, null);
  assert.equal(edit.next, 'raw sentence');
});

// Writer plan, stage 2: a finished plan names the call that takes it on. The
// CLI's closing lines are cut from the plan report and nothing replaced them.
// As with the grade, a session reads its receipts after the plan is recorded.
test('a plan verdict names its next call from the receipts, in a session and in /chat', () => {
  const planned = (task, carried) => {
    const p = planReceipt(SHAPES.none, 16);
    const v = { exit_code: 0, ...p, next: 'raw sentence', next_call: { tool: 'x', args: {} } };
    const result = {
      content: [
        { type: 'text', text: 'the plan report' },
        { type: 'text', text: JSON.stringify(v) },
      ],
    };
    return JSON.parse(withSweepNext(task, 'lyric_plan', result, carried).content[1].text);
  };
  const { at } = states('none');
  const runs = carriedRuns((seed) => ({ seed }));
  const lines = at.planned.workflow.plan.lines;
  assert.ok(
    Number.isInteger(lines) && lines > 0,
    `the plan receipt holds its line count (${lines})`
  );
  // A plan with no word-check under it, as a plan just recorded is: the
  // screen, which its grade needs first. The call names no words.
  const unscreened = planned(clone(at.planned), null);
  assert.deepEqual(unscreened.next_call, { tool: 'lyric_screen', args: {} });
  assert.equal(
    unscreened.next,
    "Call lyric_screen with candidate words for this plan's rhymes; " +
      `then lyric_grade with seed 16 and the complete ${lines}-line draft.`
  );
  assert.equal(
    unscreened.next,
    planNext(nextCreationCall(clone(at.planned), null), lines),
    'the sentence is the NEXT line the gate prints'
  );
  // The word-check already on record under this same plan, and nothing
  // graded under it: write the lines, then the grade.
  const first = planned(clone(at.screened), null);
  assert.deepEqual(first.next_call, { tool: 'lyric_grade', args: { seed: 16 } });
  assert.equal(first.next, planNext(first.next_call, lines));
  assert.ok(first.next.includes(`Write the ${lines} lines`) && first.next.includes('lyric_grade'));
  // A grade already stands under this same plan: the revise, on the graded draft.
  const regraded = planned(clone(at.graded), null);
  assert.equal(regraded.next_call.tool, 'lyric_revise');
  assert.match(regraded.next, /^Call lyric_revise with seed 16 /);
  // A held run names none, and neither does a session whose receipts hold no
  // plan (no accepted sweep, or a plan that was not recorded).
  for (const [task, carried] of [
    [at.started, runs.chat.uncertified_parked],
    [at.empty, null],
    [at.swept, null],
  ]) {
    const v = planned(clone(task), carried);
    assert.equal(Object.hasOwn(v, 'next'), false);
    assert.equal(Object.hasOwn(v, 'next_call'), false);
  }
  // An edit session and a raw call keep the raw plan's own fields.
  const edit = planned({ domain: 'lyrics', phase: 'edit' }, null);
  assert.equal(edit.next, 'raw sentence');
});

// #671 B1: an edit session refuses the calls that make a new song, as a
// create session refuses lyric_check and lyric_recover. The supplied-lyrics
// path, and a recovery export, stay open.
test('an edit session refuses a new song and keeps the supplied-lyrics path', () => {
  const edit = () => ({ domain: 'lyrics', phase: 'edit' });
  for (const [name, args] of [
    ['lyric_sweep', { seed_from: 0, count: 5 }],
    ['lyric_plan', { seed: 1 }],
    ['lyric_grade', { seed: 1, draft }],
    ['lyric_revise', { seed: 1, draft }],
    // A held seeded run: the session restores its seed before the gate reads it.
    ['lyric_revise', { seed: 1, answer: 'x', state: 'carried-state' }],
  ]) {
    const refusal = creationRefusal(edit(), name, args);
    assert.match(refusal, /^CREATION_PLAN: .*begin_lyrics phase 'create'/, name);
    assert.equal(withNextCall(refusal, edit(), null, name), refusal, 'no NEXT in an edit session');
  }
  for (const [name, args] of [
    ['lyric_recover', { lines: draft }],
    ['lyric_check', { lines: draft, scheme: 'AA' }],
    ['lyric_screen', { words: [...SCREEN_WORDS] }],
    ['lyric_verify', { before: draft, after: draft, scheme: 'AA' }],
    ['lyric_revise', { lines: draft, scheme: 'AA' }],
    ['lyric_revise', { seed: 1, recover_only: true, state: 'x' }],
  ])
    assert.equal(creationRefusal(edit(), name, args), null, name);
  // A held seeded run is refused even when the caller leaves the seed out:
  // the SDK's continuation and the chat's carried record both name it (3PO).
  for (const held of [{ args: { seed: 1 } }, { seed: 1 }, { decl: { seed: 1 } }]) {
    for (const args of [{ answer: 'x' }, { state: 'carried-state' }, { draft }]) {
      const refusal = creationRefusal(edit(), 'lyric_revise', args, held);
      assert.match(refusal, /^CREATION_PLAN: lyric_revise with a seed .*phase 'create'/);
    }
    // Recovery still exports it, and a fresh seedless run is still the edit route.
    assert.equal(
      creationRefusal(edit(), 'lyric_revise', { recover_only: true, state: 'x' }, held),
      null
    );
    assert.equal(
      creationRefusal(edit(), 'lyric_revise', { lines: draft, scheme: 'AA', new_run: true }, held),
      null
    );
  }
  // A held seedless run continues as before.
  for (const held of [{ args: { scheme: 'AA' } }, { seed: null, key: 'mandate:x' }])
    assert.equal(creationRefusal(edit(), 'lyric_revise', { answer: 'x' }, held), null);
});

// #671 C2: a raw sweep's NEXT carries the sweep's own declarations — lines
// and wants — not the seed alone.
test(
  'a raw lyric_sweep names the plan call with its lines and wants',
  { timeout: 300_000 },
  async () => {
    const raw = buildServer({ task: { domain: 'lyrics' } });
    const [ra, rb] = InMemoryTransport.createLinkedPair();
    await raw.connect(ra);
    const client = new Client({ name: 'raw', version: '1' }, { capabilities: {} });
    await client.connect(rb);
    try {
      const r = await client.callTool({
        name: 'lyric_sweep',
        arguments: { seed_from: 0, count: 20, form: 'open', lines: 12, want: ['sections>=3'] },
      });
      const { report, accepted_shown } = JSON.parse(r.content[0].text);
      assert.match(
        report,
        new RegExp(
          `NEXT: lyric_plan with seed ${accepted_shown[0]}, form "open", lines 12, wants \\["sections>=3"\\]\\.`
        )
      );
    } finally {
      await client.close();
      await raw.close();
    }
  }
);

test(
  "the real chain: the sweep's NEXT is followed, a screen before the plan names the plan, and the plan names the screen its grade needs",
  { timeout: 300_000 },
  async (t) => {
    // A new song's sweep names no form, so it chooses an executable catalog
    // setting (#902), at random and on each surface its own. The plan line is
    // rebuilt from the sweep's own arguments and the setting it reports
    // (#671, C2), the same call a fresh session names; the native form's
    // line is the raw engine's (the test above).
    const sweepArgs = stated({ seed_from: 31, count: 1, lines: 12 });
    const planOf = (v) => {
      const chose = v?.catalog_selection;
      assert(chose, JSON.stringify(v).slice(0, 600));
      const plan = { seed: v.accepted_shown[0], ...chose, lines: 12 };
      const named = Object.entries(plan).map(([k, x]) => `${k} ${JSON.stringify(x)}`);
      return { plan, line: `NEXT: lyric_plan with ${named.join(', ')}.` };
    };
    // Raw /mcp/lyrics (no client).
    const raw = buildServer({ task: { domain: 'lyrics' } });
    const [ra, rb] = InMemoryTransport.createLinkedPair();
    await raw.connect(ra);
    const rawClient = new Client({ name: 'raw', version: '1' }, { capabilities: {} });
    await rawClient.connect(rb);
    try {
      const r = await rawClient.callTool({ name: 'lyric_sweep', arguments: sweepArgs });
      const v = JSON.parse(r.content[0].text);
      assert(
        v.report.split('\n').some((l) => l.trim() === planOf(v).line),
        v.report
      );
    } finally {
      await rawClient.close();
      await raw.close();
    }
    const ctx = { sweepArgs };
    const words = { ...WORDS, relation: 'class:ASSONANCE' };
    const placeholders = (lines) => Array.from({ length: lines }, (_, i) => `<line ${i + 1}>`);

    // /chat: the same real sweep through runTurn, whose wrapper rewrites the
    // report the model reads.
    const chatServer = buildServer({ task: { domain: 'lyrics' } });
    const [ca, cb] = InMemoryTransport.createLinkedPair();
    await chatServer.connect(ca);
    const chatClient = new Client({ name: 'chat', version: '1' }, { capabilities: {} });
    await chatClient.connect(cb);
    let chatSeen = null,
      chatStep = 0;
    globalThis.fetch = async (_url, init) => {
      chatStep++;
      if (chatStep === 1) return reply([fc('lyric_sweep', sweepArgs)]);
      chatSeen = lastResponses(init)[0]?.response;
      return reply([{ text: 'done' }]);
    };
    try {
      await runTurn({
        apiKey: 'offline',
        surface,
        userText: 'New love song.',
        limits: { ...LIMITS, maxSteps: 4, maxTurnMs: 240_000, maxTurnUsd: 0 },
        task: fresh(),
        callTool: (n, a) => chatClient.callTool({ name: n, arguments: a }),
      });
    } finally {
      globalThis.fetch = nativeFetch;
      await chatClient.close();
      await chatServer.close();
    }
    assert(chatSeen?.report?.includes(planOf(chatSeen).line), JSON.stringify(chatSeen));
    assert(!/NEXT: lyric_plan with seed \d+$/m.test(chatSeen.report), chatSeen.report);

    // The maintained client.
    const server = buildServer({ task: { domain: 'lyrics' } });
    const [a, b] = InMemoryTransport.createLinkedPair();
    await server.connect(a);
    const c = await connectConnector({ task: 'lyrics', transport: b });
    try {
      const swept = await c.call('lyric_sweep', sweepArgs);
      const sv = JSON.parse(swept.content[0].text);
      const { line: expected, plan: own } = planOf(sv);
      const { report } = sv;
      const seed = own.seed;
      assert(report.includes(expected), report);
      assert(!/NEXT: lyric_plan with seed \d+$/m.test(report), report);
      const [[, plan]] = parseNext(report.match(/NEXT: .*$/m)[0], ctx);
      assert.deepEqual(plan, own);
      // A screen before the plan is refused, and names the plan.
      await assert.rejects(
        c.call('lyric_screen', words),
        (e) => e.message === `${SCREEN_AFTER_SWEPT_PLAN} ${expected}`
      );
      const planned = await c.call('lyric_plan', plan);
      assert(!planned.isError, JSON.stringify(planned));
      const recorded = c.snapshot().task.workflow.plan;
      assert(recorded, 'the plan NEXT named is admitted and recorded, with no screen');
      // The plan's verdict names the screen its grade needs first.
      const v = verdictOf(planned);
      assert.deepEqual(v.next_call, { tool: 'lyric_screen', args: {} });
      assert.equal(v.next, `Call ${screenThenGradeCall(seed, recorded.lines)}`);
      // A grade before that screen is refused, and names the screen, then the grade.
      const lines = placeholders(recorded.lines);
      await assert.rejects(
        c.call('lyric_grade', { seed, draft: lines }),
        (e) => e.message === `${GRADE_NEEDS_SCREEN} ${screenThenGrade(seed, recorded.lines)}`
      );
      // Followed: the screen is admitted and recorded for the plan, and the
      // gate then admits the grade (not run here).
      await c.call('lyric_screen', words);
      const held = c.snapshot().task;
      assert.equal(held.workflow.screen?.plan_sha256, held.workflow.plan.sha256);
      assert.equal(creationRefusal(clone(held), 'lyric_grade', { seed, draft: lines }), null);
    } finally {
      await c.close();
      await server.close();
    }

    // A real /mcp session (the client in-process): the same texts.
    const directory = mkdtempSync(join(tmpdir(), 'creation-next-'));
    t.after(() => rmSync(directory, { recursive: true, force: true }));
    const sessions = new WorkflowSessions({ store: new JobStore(directory) });
    let session_id = sessions.open('lyrics').session_id;
    const run = async (name, args) => {
      const q = sessions.submit(session_id, 'lyrics', name, args);
      await sessions.wait(q.operation_id);
      const r = sessions.status(q.operation_id, 'lyrics');
      if (r.session_id) session_id = r.session_id;
      return r;
    };
    const text = (r) => r.tool_result.content.map((block) => block.text).join('\n');
    const swept = await run('lyric_sweep', sweepArgs);
    const { line: expected, plan: own } = planOf(verdictOf(swept.tool_result));
    const seed = own.seed;
    assert(verdictOf(swept.tool_result).report.includes(expected), JSON.stringify(swept));
    const early = await run('lyric_screen', words);
    assert(text(early).includes(`${SCREEN_AFTER_SWEPT_PLAN} ${expected}`), text(early));
    const planned = await run('lyric_plan', { seed, lines: 12 });
    assert(!planned.tool_error, JSON.stringify(planned));
    const v = verdictOf(planned.tool_result);
    assert.equal(v.exit_code, 0, JSON.stringify(planned));
    assert.deepEqual(v.next_call, { tool: 'lyric_screen', args: {} });
    assert.equal(v.next, `Call ${screenThenGradeCall(seed, v.plan_lines)}`);
    const lines = placeholders(v.plan_lines);
    const ungated = await run('lyric_grade', { seed, draft: lines });
    assert(
      text(ungated).includes(`${GRADE_NEEDS_SCREEN} ${screenThenGrade(seed, v.plan_lines)}`),
      text(ungated)
    );
    const screened = await run('lyric_screen', words);
    assert(!screened.tool_error, JSON.stringify(screened));
    const kept = sessions.record(session_id, 'lyrics').session.native.task;
    assert.equal(kept.workflow.screen?.plan_sha256, kept.workflow.plan.sha256);
    assert.equal(creationRefusal(clone(kept), 'lyric_grade', { seed, draft: lines }), null);
  }
);

test(
  'real plans retain already-satisfied wants and admit the next grade',
  { timeout: 240_000 },
  async () => {
    const server = buildServer({ task: { domain: 'lyrics' } });
    const [a, b] = InMemoryTransport.createLinkedPair();
    await server.connect(a);
    const client = new Client({ name: 'satisfied-wants', version: '1' }, { capabilities: {} });
    await client.connect(b);
    try {
      for (const wants of [[], ['lines<=30', 'lines>=12']]) {
        const task = fresh();
        const call = async (name, args) => {
          const result = await client.callTool({ name, arguments: args });
          const verdict = verdictOf(result);
          assert(!result.isError, JSON.stringify(result));
          assert.equal(verdict.exit_code, 0, JSON.stringify(verdict));
          recordCreation(task, name, args, verdict);
          return verdict;
        };
        const sweep = await call('lyric_sweep', {
          seed_from: 31,
          count: 1,
          form: 'open',
          lines: 12,
          want: wants,
        });
        const seed = sweep.accepted_shown[0];
        const plan = await call('lyric_plan', { seed, form: 'open', lines: 12, wants });
        assert.deepEqual(plan.plan_request.wants, wants);
        assert(task.workflow.plan, 'a successful plan must be recorded before grading');
        assert.equal(task.workflow.plan.sha256, plan.plan_sha256);
        await call('lyric_screen', { words: [...RHYMED] });
        assert.equal(
          creationRefusal(task, 'lyric_grade', {
            seed,
            draft: drawLines({
              n: plan.plan.total_lines,
              tag: 'creation-next/complete-draft',
              words: '3-8',
              plain: true,
            }).lines.map((d) => d.line),
          }),
          null,
          'the complete draft is admitted under the recorded plan'
        );
      }
    } finally {
      await client.close();
      await server.close();
    }
  }
);

// #676: a session that plans a returning, rhymed, titled song and then plans
// again with none of that declared is admitted, as before. What changed is
// that the replacement's own result, and the grade under it, now say so. The
// real harness on a real /mcp session: two sweeps, two plans, a screen under
// each, and a grade read back as the short verdict.
test(
  'the real chain: a replaced plan says what it is not asked that the first was, on the plan and on the grade',
  { timeout: 420_000 },
  async (t) => {
    const directory = mkdtempSync(join(tmpdir(), 'plan-lineage-'));
    t.after(() => rmSync(directory, { recursive: true, force: true }));
    const sessions = new WorkflowSessions({ store: new JobStore(directory) });
    let session_id = sessions.open('lyrics').session_id;
    const run = async (name, args) => {
      const q = sessions.submit(session_id, 'lyrics', name, args);
      await sessions.wait(q.operation_id);
      const r = sessions.status(q.operation_id, 'lyrics');
      if (r.session_id) session_id = r.session_id;
      assert(!r.tool_error, `${name}: ${JSON.stringify(r).slice(0, 2000)}`);
      return verdictOf(r.tool_result);
    };
    // A JOB SAVED BEFORE #902: both its sweeps hold a native form, which a
    // new-song sweep refuses now. Each is swept on the raw engine and recorded
    // on the session's own task (legacySweep); the session plans, screens and
    // grades under them for real.
    const sweptBefore = async (args) => {
      const { session } = sessions.record(session_id, 'lyrics');
      const job = await legacySweep(args, session.native.task);
      assert(!job.result.isError, JSON.stringify(job.result).slice(0, 2000));
      session_id = await legacySession(sessions, job.task, session);
      return job.verdict;
    };
    const asked = { lines: 12, form: 'verse-chorus' };
    // SWEPT FROM 32, NOT 31 (re-measured 2026-11-15). A chorus that recurs is
    // repeated line for line in every form since the owner's ruling of that
    // day, and seed 31's `open` plan draws its chorus twice, so it plans the
    // same returns the first plan did and has no drop to report. Seed 32's
    // `open` plan draws no section twice.
    // What the sweep leaves out it draws. ~~The plan's relation is the
    // sweep's own~~: a plan states no relation since 2026-12-07 (owner's
    // ruling, "Remove the setting").
    const sweep1 = await sweptBefore(legacyStated({ seed_from: 32, count: 1, ...asked }));
    const seed1 = sweep1.accepted_shown[0];
    const plan1 = await run('lyric_plan', {
      seed: seed1,
      ...asked,
      title: TITLE,
    });
    assert.equal(plan1.exit_code, 0, JSON.stringify(plan1).slice(0, 2000));
    assert.equal(Object.hasOwn(plan1, 'plan_lineage'), false, 'a first plan has no lineage');
    await run('lyric_screen', { words: [...RHYMED_2], relation: 'class:RHYME' });

    // Swept again with only the length declared, and planned.
    const sweep2 = await sweptBefore(legacyStated({ seed_from: 32, count: 1, lines: 12 }));
    const seed2 = sweep2.accepted_shown[0];
    const plan2 = await run('lyric_plan', { seed: seed2, lines: 12 });
    assert.equal(plan2.exit_code, 0, JSON.stringify(plan2).slice(0, 2000));
    const lineage = plan2.plan_lineage;
    assert(lineage, 'the replacement plan carries its lineage');
    assert.deepEqual(lineage.first_plan, { seed: seed1, plan_sha256: plan1.plan_sha256 });
    assert.equal(lineage.plans_recorded, 2);
    assert.deepEqual(lineage.declared_changes, [
      { field: 'form', first: 'verse-chorus', now: 'open' },
      { field: 'title', first: TITLE, now: null },
    ]);
    // The first plan planned a hook and returning lines; this `open` plan
    // declares no hook and repeats no section, so it plans neither.
    const drawn = Object.fromEntries(lineage.drawn_changes.map((c) => [c.what, c]));
    assert.deepEqual(drawn.hook, { what: 'hook', first: true, now: false });
    assert.equal(drawn.returns.now, 0);
    assert.match(lineage.note, /^PLAN REPLACED: this is not the first plan this session recorded/);
    assert.match(lineage.note, new RegExp(`title ${escapeRe(TITLE)} → none`));

    // The grade under the replacement, read back as the short verdict. The
    // screen on record is the first plan's: the replacement gets its own first.
    await run('lyric_screen', { words: [...SCREEN_WORDS] });
    // The session publishes a plan without its structured copy; the count is its own field.
    const lines = plan2.plan_lines;
    const draft = drawLines({
      n: lines,
      tag: 'creation-next/replacement-grade',
      words: '4-8',
      plain: true,
    }).lines.map((d) => d.line);
    const graded = await run('lyric_grade', { seed: seed2, draft });
    assert(Number.isInteger(graded.exit_code), JSON.stringify(graded).slice(0, 2000));
    assert.deepEqual(graded.plan_lineage, lineage, 'the grade carries the same lineage');
    assert(Array.isArray(graded.blocking), 'this is the short verdict');
  }
);

// THE PLAN A REVISE RUNS UNDER (the owner's ruling of 29 Nov 2026). A grade
// builds its seed's plan again and says when a planner changed since has made
// it another plan. A revise built it again inside the engine and said
// nothing: the gate compares the hashes the receipts hold, which are all the
// recorded plan's. So the maintained client's saved session (the one host
// with no engine identity on what it saves: a /mcp session and a /chat
// conversation saved under another engine are refused whole) revised a
// graded draft under a plan nobody had recorded, with no notice.
//
// THE STAND-IN FOR ANOTHER PLANNER. A session knows the plan it recorded by
// its hash alone. Receipts that hold a hash today's planner does not build
// for the seed are a session an earlier planner saved; the request and the
// line count are unchanged, as when a planner moves a seed's sections or
// groups and not its length.
function savedUnderAnotherPlanner(task) {
  const earlier = clone(task);
  const w = earlier.workflow;
  const sha256 = sha({ planner: 'earlier', plan: w.plan.sha256 });
  for (const receipt of [w.screen, w.grade, w.started])
    if (receipt?.plan_sha256 === w.plan.sha256) receipt.plan_sha256 = sha256;
  if (earlier.plan?.sha256 === w.plan.sha256) earlier.plan.sha256 = sha256;
  for (const key of ['sha256', 'last'])
    if (w.first_plan?.[key] === w.plan.sha256) w.first_plan[key] = sha256;
  w.plan.sha256 = sha256;
  return earlier;
}
const reviseFoundPlanChanged = (seed, named = true) =>
  `CREATION_ORDER: lyric_revise rebuilt seed ${seed}'s plan and got a different plan from the one on record (the planner changed after lyric_plan ran), so no revise under the recorded plan can be run. Call lyric_plan again${named ? ` with seed ${seed}` : ''}; then lyric_screen and lyric_grade under the new plan.`;

test('a revise the tool built under another plan starts nothing: the receipts record a stale plan', () => {
  for (const exit_code of [0, 3, 4]) {
    const { t, p } = sweptAndPlanned();
    recordCreation(t, 'lyric_screen', WORDS, { exit_code: 0 });
    recordCreation(t, 'lyric_grade', { seed: 16, draft: LINES }, gradeReceipt(p, LINES));
    assert.equal(t.workflow.grade?.plan_sha256, p.plan_sha256);
    assert.equal(creationRefusal(t, 'lyric_revise', { seed: 16 }), null);
    // The same plan, or a verdict that names none (a call that continues a
    // run builds no plan of its own), starts the run as before.
    for (const verdict of [{ exit_code }, { exit_code, plan_sha256: p.plan_sha256 }]) {
      const same = clone(t);
      recordCreation(same, 'lyric_revise', { seed: 16, draft: LINES }, verdict);
      assert.deepEqual(same.workflow.started, { plan_sha256: p.plan_sha256 });
      assert.equal(same.workflow.grade?.plan_sha256, p.plan_sha256);
      assert.equal(same.workflow.grade_attempt, undefined);
    }
    // Another plan: nothing is started, no grade stands, and every later
    // grade or revise is told the way on, which is a new plan.
    const other = sha({ another: p.plan_sha256 });
    recordCreation(
      t,
      'lyric_revise',
      { seed: 16, draft: LINES },
      { exit_code, plan_sha256: other, final_draft: LINES }
    );
    assert.equal(t.workflow.started, null);
    assert.equal(t.workflow.grade, null);
    assert.equal(t.workflow.left ?? null, null);
    assert.deepEqual(t.workflow.grade_attempt, {
      plan_sha256: p.plan_sha256,
      draft_sha256: sha(LINES),
      exit_code: null,
      cause: 'plan_changed',
      found_by: 'lyric_revise',
    });
    assert.equal(creationQualified(t), false);
    for (const [name, args] of [
      ['lyric_grade', { seed: 16, draft: LINES }],
      ['lyric_revise', { seed: 16 }],
      ['lyric_revise', { seed: 16, draft: LINES }],
      ['lyric_revise', { seed: 16, new_run: true }],
    ])
      assert.equal(creationRefusal(t, name, clone(args)), reviseFoundPlanChanged(16), name);
    assert.equal(
      followNext(t, reviseFoundPlanChanged(16), 'lyric_revise'),
      `${reviseFoundPlanChanged(16)} NEXT: lyric_plan with seed 16, form ${FORM}.`
    );
    // The new plan clears it; its own screen, then its grade, are admitted.
    const rebuilt = planReceipt(SHAPES.none, 16);
    rebuilt.plan.sections = [{ name: 'VERSE' }, { name: 'VERSE' }];
    rebuilt.plan_sha256 = sha(rebuilt.plan);
    recordCreation(t, 'lyric_plan', { seed: 16 }, rebuilt);
    assert.equal(t.workflow.plan.sha256, rebuilt.plan_sha256);
    assert.equal(t.workflow.grade_attempt, undefined);
    assert.equal(creationRefusal(t, 'lyric_grade', { seed: 16, draft: LINES }), GRADE_NEEDS_SCREEN);
  }
});

// THE PLANNER GIVES NO PLAN FOR THE RECORDED SETTINGS (review of the check
// above, 30 Nov 2026). The tool stopped a revise whose plan it could build and
// which was another one. A plan step the planner refused was passed by, the
// loop refused in the planner's words, and the receipts were never told: the
// plan, screen and grade stood, so the next call the gate named was the same
// revise, refused the same way each time.
const reviseFoundPlanRefused = (seed, reason, named = true) =>
  `CREATION_ORDER: lyric_revise could not rebuild seed ${seed}'s plan: the planner now refuses the settings the plan on record was made with (the planner changed after lyric_plan ran), so no revise under the recorded plan can be run.${reason ? ` The planner's reason: ${reason}` : ''} ${named ? `Call lyric_plan again with seed ${seed}: it gives the planner's answer in full. A new plan then needs its own lyric_screen and lyric_grade.` : 'Call lyric_plan again; then lyric_screen and lyric_grade under the new plan.'}`;

test('a revise whose recorded settings the planner now refuses: the receipts record a stale plan and name lyric_plan', () => {
  const LINE = 'these counts fit no section pattern the planner builds';
  // The planner's line is kept as it was given, closed with a full stop once.
  for (const [given, kept] of [
    [LINE, `${LINE}.`],
    [`${LINE}.`, `${LINE}.`],
    [
      `${LINE}. That happens when a count is too large`,
      `${LINE}. That happens when a count is too large.`,
    ],
    ['', ''],
    // A line longer than the receipts keep is cut there and marked as cut.
    [`${'count '.repeat(300)}end`, `${'count '.repeat(200).trimEnd()}…`],
  ]) {
    const { t, p } = sweptAndPlanned();
    recordCreation(t, 'lyric_screen', WORDS, { exit_code: 0 });
    recordCreation(t, 'lyric_grade', { seed: 16, draft: LINES }, gradeReceipt(p, LINES));
    const tool = planRefusedRefusal(16, given);
    // The tool's words: the one code a host matches, what the tool saw, the
    // planner's line whole and closed with one full stop, both ways it
    // happens, that nothing ran, and the call.
    const whole = given && !/[.!?]$/.test(given) ? `${given}.` : given;
    assert.equal(
      tool,
      `PLAN_CHANGED: lyric_revise could not build seed 16's plan from this call's settings, because the planner refuses them, so the plan this call was sent for is not a plan these settings give.${whole ? ` The planner's reason: ${whole}` : ''} That happens when the planner changed after that plan was made, or when this call's settings are not the ones that plan was made with. Nothing was run. Call lyric_plan with seed 16 and these settings: it gives the planner's answer in full. A new plan then needs its own lyric_screen and lyric_grade.`
    );
    const result = planChangedResult(
      t,
      'lyric_revise',
      { seed: 16, draft: LINES },
      { isError: true, content: [{ type: 'text', text: `Error: ${tool}` }] }
    );
    const said = reviseFoundPlanRefused(16, kept);
    assert.equal(result.isError, true);
    assert.equal(result.content[0].text, `${said} NEXT: lyric_plan with seed 16, form ${FORM}.`);
    assert.equal(t.workflow.started, null);
    assert.equal(t.workflow.grade, null);
    assert.deepEqual(t.workflow.grade_attempt, {
      plan_sha256: p.plan_sha256,
      draft_sha256: sha(LINES),
      exit_code: null,
      cause: 'plan_changed',
      found_by: 'lyric_revise',
      planner_refused: true,
      ...(kept ? { planner_reason: kept } : {}),
    });
    assert.equal(creationQualified(t), false);
    for (const [name, args] of [
      ['lyric_grade', { seed: 16, draft: LINES }],
      ['lyric_revise', { seed: 16 }],
      ['lyric_revise', { seed: 16, draft: LINES }],
      ['lyric_revise', { seed: 16, new_run: true }],
    ])
      assert.equal(creationRefusal(t, name, clone(args)), said, name);
    assert.equal(
      followNext(t, said, 'lyric_revise'),
      `${said} NEXT: lyric_plan with seed 16, form ${FORM}.`
    );
    // A plan the planner accepts clears it, as it clears a plan found changed.
    const rebuilt = planReceipt(SHAPES.none, 16);
    rebuilt.plan.sections = [{ name: 'VERSE' }, { name: 'VERSE' }];
    rebuilt.plan_sha256 = sha(rebuilt.plan);
    recordCreation(t, 'lyric_plan', { seed: 16 }, rebuilt);
    assert.equal(t.workflow.grade_attempt, undefined);
    assert.equal(creationRefusal(t, 'lyric_grade', { seed: 16, draft: LINES }), GRADE_NEEDS_SCREEN);
  }
  // A sweep recorded after it: the plan named next is that sweep's own, so
  // the sentence does not promise the planner's answer for the old settings.
  {
    const { t, p } = sweptAndPlanned();
    recordCreation(t, 'lyric_screen', WORDS, { exit_code: 0 });
    recordCreation(t, 'lyric_grade', { seed: 16, draft: LINES }, gradeReceipt(p, LINES));
    planChangedResult(
      t,
      'lyric_revise',
      { seed: 16, draft: LINES },
      { isError: true, content: [{ type: 'text', text: `Error: ${planRefusedRefusal(16, LINE)}` }] }
    );
    assert.equal(
      creationRefusal(t, 'lyric_revise', { seed: 16 }),
      reviseFoundPlanRefused(16, `${LINE}.`)
    );
    recordCreation(t, 'lyric_sweep', WALK.sweepArgs, { exit_code: 0, accepted_shown: [16, 17] });
    assert.equal(t.workflow.grade_attempt.swept_after, true);
    const said = reviseFoundPlanRefused(16, `${LINE}.`, false);
    assert.match(
      said,
      /can be run\. The planner's reason: .*\. Call lyric_plan again; then lyric_screen and lyric_grade under the new plan\.$/
    );
    for (const [name, args] of [
      ['lyric_grade', { seed: 16, draft: LINES }],
      ['lyric_revise', { seed: 16 }],
    ])
      assert.equal(creationRefusal(t, name, clone(args)), said, name);
    followNext(t, said, 'lyric_revise');
  }
  // Any other refusal of a revise is not this one, and records nothing.
  const { t, p } = sweptAndPlanned();
  recordCreation(t, 'lyric_screen', WORDS, { exit_code: 0 });
  recordCreation(t, 'lyric_grade', { seed: 16, draft: LINES }, gradeReceipt(p, LINES));
  const before = clone(t);
  assert.equal(
    planChangedResult(
      t,
      'lyric_revise',
      { seed: 16 },
      { isError: true, content: [{ type: 'text', text: 'Error: REFUSED: something else' }] }
    ),
    null
  );
  assert.deepEqual(t, before);
});

test(
  'the real chain: a revise from a saved grade is refused before it runs when the seed no longer plans as recorded',
  { timeout: 420_000 },
  async (t) => {
    const connect = async (session) => {
      const server = buildServer({ task: { domain: 'lyrics' } });
      const [a, b] = InMemoryTransport.createLinkedPair();
      await server.connect(a);
      const c = await connectConnector({ task: 'lyrics', transport: b, session });
      return {
        call: c.call,
        snapshot: c.snapshot,
        close: () => c.close().then(() => server.close()),
      };
    };
    // The draft is put together here from dictionary words by position
    // (the pool is quality/fixtures/seeded_lines.py's, as in mcp/test.mjs):
    // no line of it was written.
    const POOL = drawLines({ n: 8, tag: 'creation-next/pool', wordList: true }).words.map(
      (w) => w.word
    );
    const built = (i) => [0, 1, 2, 3, 4].map((k) => POOL[(i * 3 + k) % POOL.length]).join(' ');

    // A new song up to its grade, on the real engine.
    let c = await connect();
    let saved, seed, plan_sha256;
    try {
      const swept = verdictOf(
        await c.call('lyric_sweep', stated({ seed_from: 31, count: 1, lines: 12 }))
      );
      seed = swept.accepted_shown[0];
      const planned = verdictOf(await c.call('lyric_plan', { seed, lines: 12 }));
      assert.equal(planned.exit_code, 0, JSON.stringify(planned).slice(0, 2000));
      plan_sha256 = planned.plan_sha256;
      await c.call('lyric_screen', { words: [...ASSONANT], relation: 'class:ASSONANCE' });
      const draft = Array.from({ length: c.snapshot().task.workflow.plan.lines }, (_, i) =>
        built(i)
      );
      const graded = verdictOf(await c.call('lyric_grade', { seed, draft }));
      assert.equal(graded.measurement_status, 'graded', JSON.stringify(graded).slice(0, 2000));
      saved = c.snapshot();
      assert.equal(saved.task.workflow.grade?.plan_sha256, plan_sha256);
      assert.equal(saved.task.workflow.started, null);
    } finally {
      await c.close();
    }

    // THE FINDING: the same session, saved under another planner. Today's
    // planner builds another plan for the seed than the one on record.
    const earlier = { ...clone(saved), task: savedUnderAnotherPlanner(saved.task) };
    const recorded = earlier.task.workflow.plan.sha256;
    assert.notEqual(recorded, plan_sha256);
    // Nothing the receipts hold tells the gate: it admits the revise.
    assert.equal(creationRefusal(clone(earlier.task), 'lyric_revise', { seed }), null);
    c = await connect(clone(earlier));
    try {
      const refused = await c.call('lyric_revise', { seed });
      // Refused in the gate's own words, with the call that works. No run
      // was started, no question was asked and no state came back.
      assert.equal(refused.isError, true, JSON.stringify(refused).slice(0, 2000));
      assert.equal(refused.content.length, 1);
      const text = refused.content[0].text;
      assert(
        text.startsWith(`${reviseFoundPlanChanged(seed)} NEXT: lyric_plan with seed ${seed}, `),
        text
      );
      assert.equal(verdictOf(refused), null);
      const held = c.snapshot();
      assert.equal(held.continuation, null);
      const w = held.task.workflow;
      assert.equal(w.started, null);
      assert.equal(w.grade, null);
      assert.equal(w.grade_attempt.cause, 'plan_changed');
      assert.equal(w.grade_attempt.found_by, 'lyric_revise');
      assert.equal(w.grade_attempt.plan_sha256, recorded);
      // Every later grade or revise is refused before dispatch, the same way.
      for (const [name, args] of [
        ['lyric_revise', { seed }],
        ['lyric_revise', { seed, new_run: true }],
        ['lyric_grade', { seed, draft: saved.task.workflow.grade.draft }],
      ])
        await assert.rejects(
          c.call(name, clone(args)),
          (e) => e.beforeDispatch === true && e.message === text,
          name
        );
      // Followed: the plan the NEXT names is admitted, and is today's plan.
      const next = nextCreationCall(held.task, null, 'lyric_revise');
      assert.equal(next.tool, 'lyric_plan');
      const again = verdictOf(await c.call('lyric_plan', clone(next.args)));
      assert.equal(again.exit_code, 0, JSON.stringify(again).slice(0, 2000));
      assert.equal(again.plan_sha256, plan_sha256);
      const after = c.snapshot().task.workflow;
      assert.equal(after.plan.sha256, plan_sha256);
      assert.equal(after.grade_attempt, undefined);
    } finally {
      await c.close();
    }

    // THE CONTROL: the session as it was saved. The revise runs, its verdict
    // names the plan it ran under, and the run is started under that plan.
    c = await connect(clone(saved));
    try {
      const ran = await c.call('lyric_revise', { seed });
      assert(!ran.isError, JSON.stringify(ran).slice(0, 2000));
      const v = verdictOf(ran);
      assert(Number.isInteger(v?.exit_code), JSON.stringify(ran).slice(0, 2000));
      assert.equal(v.plan_sha256, plan_sha256, 'the revise verdict names the plan it ran under');
      assert.deepEqual(c.snapshot().task.workflow.started, { plan_sha256 });
    } finally {
      await c.close();
    }

    // A /mcp session runs the client in-process, so it answers the same way:
    // the operation completes as a refusal and its session carries on. (A
    // session saved under another ENGINE is refused whole before this; the
    // one here is today's engine holding another plan's receipts.)
    const directory = mkdtempSync(join(tmpdir(), 'plan-changed-'));
    t.after(() => rmSync(directory, { recursive: true, force: true }));
    const sessions = new WorkflowSessions({ store: new JobStore(directory) });
    let session_id = await legacySession(sessions, earlier.task);
    const run = async (name, args) => {
      const q = sessions.submit(session_id, 'lyrics', name, args);
      await sessions.wait(q.operation_id);
      const r = sessions.status(q.operation_id, 'lyrics');
      if (r.session_id) session_id = r.session_id;
      return r;
    };
    const first = await run('lyric_revise', { seed });
    assert.equal(first.status, 'completed', JSON.stringify(first).slice(0, 2000));
    assert.equal(first.tool_error, true);
    assert(first.session_id, 'the refused call still continues the session');
    const said = first.tool_result.content[0].text;
    assert(
      said.startsWith(`${reviseFoundPlanChanged(seed)} NEXT: lyric_plan with seed ${seed}, `),
      said
    );
    const kept = sessions.record(session_id, 'lyrics').session.native.task.workflow;
    assert.equal(kept.started, null);
    assert.equal(kept.grade, null);
    assert.equal(kept.grade_attempt.found_by, 'lyric_revise');
    const second = await run('lyric_revise', { seed });
    assert.equal(second.tool_error, true);
    assert.equal(second.tool_result.content[0].text, said);

    // THE PLANNER GIVES NO PLAN FOR THE RECORDED SETTINGS (review, 30 Nov
    // 2026). The stand-in: the same session, recorded with one more wanted
    // count that today's planner refuses for a song of this length, as a
    // session saved under a planner that planned it would hold. The sweep and
    // the plan both carry it, so the receipts agree with each other.
    const UNPLANNED = 'sections.interlude=13';
    const unplanned = clone(saved);
    for (const s of unplanned.task.workflow.sweeps) s.args.want = [UNPLANNED];
    unplanned.task.workflow.plan.request.wants = [UNPLANNED];
    assert.equal(creationRefusal(clone(unplanned.task), 'lyric_revise', { seed }), null);
    c = await connect(clone(unplanned));
    try {
      const refused = await c.call('lyric_revise', { seed });
      // The tool's refusal reached the receipts: the plan is stale, and the
      // call named is lyric_plan. It was the same revise before, every time.
      assert.equal(refused.isError, true, JSON.stringify(refused).slice(0, 2000));
      assert.equal(refused.content.length, 1);
      const text = refused.content[0].text;
      const w = c.snapshot().task.workflow;
      assert.equal(w.grade_attempt?.planner_refused, true, text);
      const reason = w.grade_attempt.planner_reason;
      assert.match(reason, /^sections\.interlude=13 can't be /);
      assert(
        text.startsWith(
          `${reviseFoundPlanRefused(seed, reason)} NEXT: lyric_plan with seed ${seed}, `
        ),
        text
      );
      assert.equal(verdictOf(refused), null);
      assert.equal(c.snapshot().continuation, null);
      assert.equal(w.started, null);
      assert.equal(w.grade, null);
      assert.equal(w.grade_attempt.cause, 'plan_changed');
      assert.equal(w.grade_attempt.found_by, 'lyric_revise');
      assert.equal(w.grade_attempt.plan_sha256, plan_sha256);
      for (const [name, args] of [
        ['lyric_revise', { seed }],
        ['lyric_revise', { seed, new_run: true }],
        ['lyric_grade', { seed, draft: saved.task.workflow.grade.draft }],
      ])
        await assert.rejects(
          c.call(name, clone(args)),
          (e) => e.beforeDispatch === true && e.message === text,
          name
        );
      // The command-line client loads its session file afresh on every call,
      // so the record has to survive a save and a load: a connection made
      // from what this one would save refuses the same way.
      const reloaded = await connect(clone(c.snapshot()));
      try {
        await assert.rejects(
          reloaded.call('lyric_revise', { seed }),
          (e) => e.beforeDispatch === true && e.message === text,
          'after a save and a load'
        );
      } finally {
        await reloaded.close();
      }
      // Followed: the plan the NEXT names is admitted, and it is the
      // planner's own answer, whose first line is the reason the refusal gave.
      const next = nextCreationCall(c.snapshot().task, null, 'lyric_revise');
      assert.equal(next.tool, 'lyric_plan');
      assert.deepEqual(next.args.wants, [UNPLANNED]);
      const again = verdictOf(await c.call('lyric_plan', clone(next.args)));
      assert.equal(again.exit_code, 2, JSON.stringify(again).slice(0, 2000));
      const first = String(again.refusal).split('\n')[0].trim();
      assert.equal(reason, /[.!?]$/.test(first) ? first : `${first}.`);
      // No plan is on record now, so no revise is named again.
      const after = c.snapshot().task;
      assert.equal(after.workflow.plan, null);
      assert.equal(after.workflow.grade_attempt, undefined);
      assert.notEqual(nextCreationCall(after, null, 'lyric_plan')?.tool, 'lyric_revise');
    } finally {
      await c.close();
    }

    // The same through a /mcp session. Its store saves the session after the
    // first call and loads it for the second, so the record and the planner's
    // line come back from the store and the second call is told the same.
    session_id = await legacySession(sessions, clone(unplanned.task));
    const stopped = await run('lyric_revise', { seed });
    assert.equal(stopped.status, 'completed', JSON.stringify(stopped).slice(0, 2000));
    assert.equal(stopped.tool_error, true);
    assert(stopped.session_id, 'the refused call still continues the session');
    const told = stopped.tool_result.content[0].text;
    const stored = sessions.record(session_id, 'lyrics').session.native.task.workflow;
    assert.equal(stored.grade_attempt.planner_refused, true, told);
    assert.match(stored.grade_attempt.planner_reason, /^sections\.interlude=13 can't be /);
    assert(
      told.startsWith(
        `${reviseFoundPlanRefused(seed, stored.grade_attempt.planner_reason)} NEXT: lyric_plan with seed ${seed}, `
      ),
      told
    );
    assert.equal(stored.started, null);
    assert.equal(stored.grade, null);
    const repeated = await run('lyric_revise', { seed });
    assert.equal(repeated.tool_error, true);
    assert.equal(repeated.tool_result.content[0].text, told);
  }
);

test(
  'a catalog session keeps multiword obligations after a bare-word screen',
  { timeout: 900000 },
  async (t) => {
    const directory = mkdtempSync(join(tmpdir(), 'span-'));
    t.after(() => rmSync(directory, { recursive: true, force: true }));
    const sessions = new WorkflowSessions({ store: new JobStore(directory) });
    let id;
    const run = async (name, args) => {
      const q = sessions.submit(id, 'lyrics', name, args);
      await sessions.wait(q.operation_id);
      const r = sessions.status(q.operation_id, 'lyrics');
      id = r.session_id ?? id;
      assert(r.tool_result, JSON.stringify(r).slice(0, 500));
      const verdict = verdictOf(r.tool_result);
      assert(verdict, JSON.stringify(r.tool_result).slice(0, 1200));
      return verdict;
    };
    const { automaticFormCandidates } = await import('./lyric_form.js');
    const { catalogSelection } = await import('./lyric_workflow.js');
    const { execFileSync } = await import('node:child_process');
    const candidates = await automaticFormCandidates({ seed_from: DRAWN.seed });
    const { LYRIC_TOOL_SCHEMAS } = await import('./lyric_tools.js');
    const count = LYRIC_TOOL_SCHEMAS.lyric_sweep.count.minValue;
    // Exercise mixed groups so the notice must isolate span obligations. Fixed
    // sections give the probe the session's exact draft size. Returns and line
    // constraints would independently reject the bare-word control draft.
    const settings = candidates.filter(
      (c) =>
        c.rhymeGroups.length > 1 &&
        !c.returnGroups.length &&
        !c.lineRequirements &&
        !c.lineProfile &&
        c.sections.every((section) => Number.isInteger(section.lines))
    );
    const probe = `
import json, random, sys
from quality.plan import make_plan, PlanRefused, SC, _schema_of, _RL, _WORD_KINDS
from quality.floor import declaration_for
from math import comb
start, settings = json.load(sys.stdin)
rng = random.Random(start)
registry = {name: rule.kind for name, schema in _RL.REGISTRY.items()
            for rule in schema.placement if rule.polarity and rule.kind in _WORD_KINDS}
samples = {}
for seed in range(start, start + len(settings)):
    population = {}
    for setting in settings:
        try:
            plan = make_plan(seed, song_form=setting)
        except PlanRefused:
            continue
        lines = plan["total_lines"]
        if declaration_for(lines, lines)[0] is None:
            continue
        names = {}
        pairs = 0
        for i, group in enumerate(plan["groups"].split(";")):
            name, _ = _schema_of(plan["relations"].get(SC.label((i,))))
            if name in registry:
                names[name] = registry[name]
                pairs += comb(len(group.split(",")), 2)
        for name in names:
            population.setdefault(name, []).append([seed, setting, pairs, names])
    for name in sorted(population.keys() - samples.keys()):
        samples[name] = rng.choice(population[name])
    if samples.keys() == registry.keys():
        break
assert samples and samples.keys() == registry.keys(), registry.keys() - samples.keys()
print(json.dumps(list(samples.values())))
`;
    const samples = JSON.parse(
      execFileSync('python3', ['-c', probe], {
        cwd: new URL('../lyric-harness/', import.meta.url),
        input: JSON.stringify([DRAWN.seed, settings]),
        encoding: 'utf8',
      })
    );
    for (const [seed, song_form, pairs, names] of samples) {
      id = sessions.open('lyrics').session_id;
      const selection = catalogSelection({ song_form });
      const sweep = await run('lyric_sweep', stated({ ...selection, seed_from: seed, count }));
      assert.match(sweep.report, /^NEXT:/);
      assert.equal(sweep.accepted_shown[0], seed);
      const plan = await run('lyric_plan', { seed });
      assert.deepEqual(plan.multiword_relations, names);
      assert.equal(plan.next_call.tool, 'lyric_screen');
      const screen = await run('lyric_screen', WORDS);
      assert.deepEqual(screen.multiword_relations, names);
      assert.equal(screen.screen_limit, plan.screen_limit);
      for (const name of Object.keys(names)) assert(screen.screen_limit.includes(name));
      const { withSessionOutcome } = await import('./lyric_workflow.js');
      const task = structuredClone(sessions.record(id, 'lyrics').session.native.task);
      const { multiword_relations, screen_limit, ...bare } = screen;
      assert(screen_limit);
      const projected = () =>
        verdictOf(
          withSessionOutcome(task, 'lyric_screen', {
            content: [{ type: 'text', text: JSON.stringify(bare) }],
          })
        ).multiword_relations;
      assert.deepEqual(projected(), multiword_relations);
      task.plan.sha256 = sha(task.plan.args);
      assert.notEqual(task.plan.sha256, task.workflow.plan.sha256);
      assert.equal(projected(), undefined);
      task.plan = null;
      assert.equal(projected(), undefined);
      assert.equal(screen.pairs.length, (WORDS.words.length * (WORDS.words.length - 1)) / 2);
      const grade = await run('lyric_grade', {
        seed,
        draft: Array(plan.plan_lines).fill(SCREEN_WORDS[0]),
      });
      assert.equal(grade.exit_code, 3, JSON.stringify(grade).slice(0, 1200));
      assert.equal(
        grade.blocking.filter(
          (s) =>
            s.includes('SCHEME_VIOLATION') && Object.keys(names).some((name) => s.includes(name))
        ).length,
        pairs
      );
    }
  }
);

test('a duplicate value and draw returns the exact next same-session sweep through the SDK', async (t) => {
  const directory = mkdtempSync(join(tmpdir(), 'creation-next-'));
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  const dispatched = [];
  const sessions = new WorkflowSessions({
    store: new JobStore(directory),
    execute: async (session, name, args) => {
      const refused = creationRefusal(session.native.task, name, args);
      if (refused) return executeNative(session, name, args);
      dispatched.push([name, args]);
      return { session, result: completeEmptySweep(session.native.task, args) };
    },
  });
  const server = await buildWorkflowServer({ domain: 'lyrics', sessions });
  const [a, b] = InMemoryTransport.createLinkedPair();
  await server.connect(a);
  const client = new Client({ name: 'duplicate-sweep-draw', version: '1' }, { capabilities: {} });
  await client.connect(b);
  try {
    const { execFileSync } = await import('node:child_process');
    const script = [
      'import json, sys',
      'from random import Random',
      'from quality.plan import make_plan',
      'from quality.melody import assign_section_melodies',
      'seed = int(sys.argv[1])',
      'rng = Random(seed)',
      'plan = make_plan(seed)',
      'sections = plan["sections"]',
      'part = dict(rng.choice(sections))',
      'assign_section_melodies(rng, [part], [{"melodyGroup": seed}], plan["subdivision"])',
      'print(json.dumps(dict(lines=plan["total_lines"],',
      '    functions=",".join(dict.fromkeys(s["function"] for s in sections)),',
      '    melody=json.dumps(part["section_melody"]))))',
    ].join('\n');
    const generated = JSON.parse(
      execFileSync('python3', ['-c', script, String(DRAWN.seed)], {
        cwd: new URL('../lyric-harness/', import.meta.url),
        encoding: 'utf8',
      })
    );
    const subsets = DRAWABLE.reduce(
      (all, field) => [...all, ...all.map((fields) => [...fields, field])],
      [[]]
    ).filter((fields) => fields.length);
    assert.equal(subsets.length, 7);
    for (const conflict of subsets) {
      await t.test(conflict.join(', '), async () => {
        dispatched.length = 0;
        const values = Object.fromEntries(
          conflict.map((field) => [
            field,
            LYRIC_TOOL_SCHEMAS.lyric_sweep[field].parse(generated[field]),
          ])
        );
        for (const field of conflict) assert.notEqual(values[field], undefined, field);
        const original = { ...values, draw: [...DRAWABLE] };
        const other = DRAWABLE.filter((field) => !conflict.includes(field));
        const began = (await client.callTool({ name: 'begin_lyrics', arguments: {} }))
          .structuredContent;
        const refused = await client.callTool({
          name: 'lyric_sweep',
          arguments: { ...original, session_id: began.session_id },
        });
        const id = refused.structuredContent.operation_id;
        await sessions.wait(id);
        const receipt = (
          await client.callTool({
            name: 'get_operation',
            arguments: { operation_id: id },
          })
        ).structuredContent;
        assert.equal(receipt.tool_error, true);
        assert.deepEqual(dispatched, []);
        const { outcome } = receipt;
        assert.deepEqual(outcome, {
          kind: 'next_call',
          by: 'writer',
          call: { tool: 'lyric_sweep', args: { ...original, draw: other } },
          conflict,
        });
        for (const field of conflict) {
          const sentence = `${field} has a value; its draw entry was removed.`;
          assert.equal(receipt.note.split(sentence).length - 1, 1);
        }
        const next = (
          await client.callTool({
            name: outcome.call.tool,
            arguments: { ...outcome.call.args, session_id: receipt.session_id },
          })
        ).structuredContent;
        assert.notEqual(next.operation_id, id);
        await sessions.wait(next.operation_id);
        const saved = sessions.store.get(next.operation_id);
        assert.equal(saved.intent.continuation_id, receipt.session_id);
        assert.deepEqual(saved.intent.action.arguments, outcome.call.args);
        assert.equal(dispatched.length, 1);
        const [[tool, { seed_from: _seed, count: _count, ...effective }]] = dispatched;
        assert.equal(tool, outcome.call.tool);
        assert.deepEqual(effective, outcome.call.args);
      });
    }
  } finally {
    await client.close();
    await server.close();
  }
});

test('a damaged sweep admits one recorded replacement without crediting either damaged window', async (t) => {
  const { requestContext } = await import('./execution_context.js');
  const { requestDigest } = await import('./job_store.js');
  const { MAX_SWEEP_START } = await import('./lyric_workflow.js');
  const { sweepCount } = await import('./lyric_form.js');
  const source = (tag) =>
    Number.parseInt(sha([DRAWN.seed, t.name, tag]).slice(0, 8), 16) % (MAX_SWEEP_START + 1);

  for (const scenario of [
    'intact',
    'intact_missing',
    'missing',
    'damaged',
    'foreign',
    'given',
    'capacity',
  ]) {
    const directory = mkdtempSync(join(tmpdir(), 'sweep-evidence-'));
    const dispatched = [];
    const store = new JobStore(directory);
    let capacityRefusals = 0;
    if (scenario === 'capacity') {
      const complete = store.complete.bind(store);
      store.complete = (id, status, body) => {
        if (body.session.sweep_result) {
          capacityRefusals++;
          throw Object.assign(new Error('Induced optional-backup byte refusal'), {
            code: 'JOB_PAYLOAD_TOO_LARGE',
          });
        }
        return complete(id, status, body);
      };
    }
    const sessions = new WorkflowSessions({
      store,
      drawSweepStart: () => source('first window'),
      drawSweepReplacementStart: () => source('replacement window'),
      execute: async (session, tool, args) => {
        assert.equal(tool, 'lyric_sweep');
        dispatched.push(args);
        assert.equal(session.native.task.workflow?.refused_sweep, undefined);
        assert.equal(session.native.task.workflow?.unkept_sweep, undefined);
        const { seed_from, count } = args;
        const end = (seed_from + count) % (MAX_SWEEP_START + 1);
        const verdict = {
          exit_code: 2,
          swept: count,
          planned: count,
          planner_refused: 0,
          accepted_count: 0,
          accepted_shown: [],
          accepted_truncated: false,
          sweep_outcome: 'no seed kept',
          window: { seed_from, count, next_seed_from: end },
          outcome: {
            kind: 'next_call',
            by: 'writer',
            call: { tool, args: { seed_from: end } },
          },
        };
        if (['intact', 'intact_missing', 'damaged', 'foreign', 'capacity'].includes(scenario)) {
          // Induced storage seam only: the real tool obtains this capsule
          // after the nonce-bearing native verdict passes the same tally rule.
          const capsule = {
            intent:
              scenario === 'foreign'
                ? sha(['different admitted intent', source(scenario)])
                : requestContext().sweepIntent,
            verdict: clone(verdict),
            args,
          };
          session.sweep_result = {
            ...capsule,
            checksum: requestDigest(capsule),
          };
          if (scenario === 'damaged') delete session.sweep_result.verdict.window;
        }
        const cuts = [
          (v) => delete v.window,
          (v) => {
            v.window.next_seed_from = (end + 1) % (MAX_SWEEP_START + 1);
          },
          (v) => delete v.planned,
        ];
        const cut = source([scenario, dispatched.length]) % cuts.length;
        if (scenario !== 'capacity') {
          cuts[cut](verdict);
          verdict.outcome = { kind: 'unknown', by: 'writer', call: null };
        }
        return {
          session,
          result: {
            content:
              scenario === 'intact_missing'
                ? []
                : [{ type: 'text', text: JSON.stringify(verdict) }],
          },
        };
      },
    });
    const server = await buildWorkflowServer({ domain: 'lyrics', sessions });
    const [a, b] = InMemoryTransport.createLinkedPair();
    const client = new Client({ name: 'sweep-evidence', version: '1' });
    const invoke = async (name, args) => {
      const r = await client.callTool({ name, arguments: args });
      assert(!r.isError, JSON.stringify(r));
      return r.structuredContent;
    };
    const read = async (pending) => {
      await sessions.wait(pending.operation_id);
      return invoke('get_operation', { operation_id: pending.operation_id });
    };
    try {
      await Promise.all([server.connect(a), client.connect(b)]);
      const opened = await invoke('begin_lyrics', { phase: 'create' });
      const given = ['given', 'intact_missing'].includes(scenario)
        ? {
            count: sweepCount(source('supplied count'), LYRIC_TOOL_SCHEMAS.lyric_sweep.count),
          }
        : {};
      if (scenario === 'intact_missing')
        given.draw = [DRAWABLE[source('explicit draw') % DRAWABLE.length]];
      const bad = await read(
        await invoke('lyric_sweep', {
          session_id: opened.session_id,
          ...given,
        })
      );
      if (scenario === 'capacity') {
        assert.equal(capacityRefusals, 1);
        assert.equal(bad.status, 'completed');
        assert.equal(bad.tool_error, undefined);
        assert.equal(verdictOf(bad.tool_result).swept, dispatched[0].count);
        assert.equal(store.get(bad.operation_id).response.body.session.sweep_result, undefined);
        assert.equal(dispatched.length, 1);
        continue;
      }
      if (scenario === 'intact' || scenario === 'intact_missing') {
        assert.match(bad.note, /saved sweep result was intact/);
        const privateProof = store.get(bad.operation_id).response.body.session.sweep_result;
        assert(privateProof);
        assert(!JSON.stringify(bad).includes(privateProof.checksum));
        const restored = verdictOf(bad.tool_result);
        if (Object.keys(given).length) {
          assert.equal(bad.sweep_chain_stop, 'window');
          assert.deepEqual(bad.outcome.call, restored.outcome.call);
        } else {
          assert.equal(bad.outcome, undefined);
        }
        assert.equal(restored.swept, dispatched[0].count);
        assert.deepEqual(restored.outcome.call, {
          tool: 'lyric_sweep',
          args: { ...given, seed_from: restored.window.next_seed_from },
        });
        assert.equal(dispatched.length, 1);
        continue;
      }
      assert.equal(bad.tool_result, undefined);
      assert.equal(bad.outcome.kind, 'next_call');
      assert.equal(bad.outcome.call.tool, 'lyric_sweep');
      const old = dispatched[0];
      const next = bad.outcome.call.args.seed_from;
      assert(next >= old.seed_from + old.count || next + old.count <= old.seed_from);
      const followArgs = {
        session_id: bad.session_id,
        ...bad.outcome.call.args,
      };
      assert.deepEqual(bad.outcome.call.args, { ...given, seed_from: next });
      const refused = await client.callTool({
        name: 'lyric_sweep',
        arguments: { ...followArgs, seed_from: old.seed_from },
      });
      assert.equal(refused.isError, true);
      assert.match(refused.content[0].text, /SWEEP_RECOVERY/);
      const pending = await invoke('lyric_sweep', followArgs);
      const duplicate = await invoke('lyric_sweep', followArgs);
      assert.equal(duplicate.operation_id, pending.operation_id);
      const repeated = await read(pending);
      assert.equal(dispatched.length, 2);
      assert.deepEqual(dispatched[1], { ...old, seed_from: next });
      const rec = store.get(pending.operation_id);
      assert.equal(rec.intent.sweep_replaces, store.get(bad.operation_id).digest);
      assert.equal(rec.intent.effective_count, dispatched[1].count);
      if (scenario === 'given') {
        assert.deepEqual(verdictOf(repeated.tool_result).outcome, {
          kind: 'unknown',
          by: 'writer',
          call: null,
        });
        assert.notEqual(repeated.outcome?.call?.tool, 'begin_lyrics');
      } else {
        assert.match(repeated.note, /program fault/);
        assert.deepEqual(repeated.outcome.call, {
          tool: 'begin_lyrics',
          args: { phase: 'create' },
        });
        for (const seed_from of [old.seed_from, source('third window')]) {
          const refused = await client.callTool({
            name: 'lyric_sweep',
            arguments: { session_id: repeated.session_id, seed_from },
          });
          assert.equal(refused.isError, true);
          assert.match(refused.content[0].text, /SWEEP_RECOVERY/);
        }
        assert.equal(dispatched.length, 2);
        const reopened = await invoke(repeated.outcome.call.tool, repeated.outcome.call.args);
        assert.notEqual(reopened.session_id, opened.session_id);
      }
    } finally {
      await client.close();
      await server.close();
      rmSync(directory, { recursive: true, force: true });
    }
  }
});

test('an intact native sweep restores its exact caller-facing next call after a projection fault', async (t) => {
  const { automaticFormCandidates, catalogDigest } = await import('./lyric_form.js');
  const { MAX_SWEEP_START, STATEABLE } = await import('./lyric_workflow.js');
  const fingerprint = await catalogDigest();
  const draw = (tag) =>
    createHash('sha256')
      .update(fingerprint + ':B3:' + tag)
      .digest()
      .readUInt32BE();
  const schema = LYRIC_TOOL_SCHEMAS.lyric_sweep.count;
  // Exercise the same program-picked setting/window under the lower-width
  // stratum. The session supplies the public minimum; callers omit count.
  const seed = draw('bounded-native-stratum') % (MAX_SWEEP_START + 1);
  const [setting] = await automaticFormCandidates({ seed_from: seed });
  const request = {
    seed_from: seed,
    catalog_form: setting.id,
    want: [`group>=${STATEABLE.length ** 2}`],
  };
  const dir = mkdtempSync(join(tmpdir(), 'native-sweep-evidence-'));
  const store = new JobStore(dir);
  let original;
  let nativeProof;
  let dispatches = 0;
  const sessions = new WorkflowSessions({
    store,
    drawSweepCount: () => schema.minValue,
    execute: async (session, tool, args) => {
      dispatches++;
      const result = await executeNative(session, tool, args);
      nativeProof = result.session.sweep_result;
      original = verdictOf(result.result);
      return result;
    },
  });
  const server = await buildWorkflowServer({ domain: 'lyrics', sessions });
  const [a, b] = InMemoryTransport.createLinkedPair();
  const client = new Client({ name: 'native-sweep-evidence', version: '1' });
  const invoke = async (name, args) => {
    const r = await client.callTool({ name, arguments: args });
    assert(!r.isError, JSON.stringify(r));
    return r.structuredContent;
  };
  try {
    await Promise.all([server.connect(a), client.connect(b)]);
    const opened = await invoke('begin_lyrics', { phase: 'create' });
    const p = await invoke('lyric_sweep', { ...request, session_id: opened.session_id });
    await sessions.wait(p.operation_id);
    const read = () => invoke('get_operation', { operation_id: p.operation_id });
    const nativeRecord = store.get(p.operation_id);
    assert.equal(original?.exit_code, 2, JSON.stringify(original)?.slice(0, 200));
    assert.equal(original.sweep_outcome, 'no seed kept');
    assert.equal(nativeProof?.intent, nativeRecord.digest);
    const complete = await read();
    const withoutPrivateCopy = clone(nativeRecord);
    delete withoutPrivateCopy.response.body.session.sweep_result;
    store.write(withoutPrivateCopy);
    const ordinary = await read();
    const ordinaryNote =
      'Not graded. Follow outcome.call: lyric_sweep with the args it names. Show only after lyric_revise returns finished_clean, exit_code 0 and certified true.';
    assert.equal(ordinary.note, ordinaryNote);
    assert.deepEqual(
      complete,
      ordinary,
      'the complete window reads unchanged with its private copy'
    );
    assert.deepEqual(verdictOf(complete.tool_result).outcome, original.outcome);

    const damagedRecord = clone(nativeRecord);
    const damaged = clone(original);
    const point = ['window', 'planned', 'accepted_count'][draw('projection-cut') % 3];
    delete damaged[point];
    damagedRecord.response.body.result.content = [{ type: 'text', text: JSON.stringify(damaged) }];
    store.write(damagedRecord);
    const r = await read();
    const restored = verdictOf(r.tool_result);
    t.diagnostic(
      JSON.stringify({
        request,
        dispatches,
        original: {
          exit_code: original?.exit_code,
          sweep_outcome: original?.sweep_outcome,
          swept: original?.swept,
          outcome: original?.outcome,
        },
        capsuleBytes: Buffer.byteLength(JSON.stringify(nativeProof)),
        containingSessionBytes: Buffer.byteLength(
          JSON.stringify(nativeRecord.response.body.session)
        ),
        inheritedCheckpointBytes: Buffer.byteLength(
          JSON.stringify({ session: nativeRecord.response.body.session })
        ),
        receipt: {
          status: r.status,
          resumable: r.resumable,
          note: r.note,
          outcome: restored?.outcome,
        },
      })
    );
    assert.equal(dispatches, 1);
    assert.equal(original.swept, schema.minValue);
    const nativeTask = nativeRecord.response.body.session.native.task;
    assert.equal(nativeTask.workflow.unkept_sweep.seeds, original.swept);
    assert.equal(nativeTask.workflow.sweeps.length, 0);
    assert.equal(
      creationRefusal(clone(nativeTask), 'lyric_sweep', clone(restored.outcome.call.args)),
      null
    );
    assert.equal(
      r.note,
      'The saved sweep result was intact. Its restored receipt supplies the next call. ' +
        ordinaryNote
    );
    assert.deepEqual(r.outcome, ordinary.outcome);
    assert.equal(restored.swept, original.swept);
    assert.deepEqual(restored.outcome, original.outcome);
    assert.deepEqual(restored.outcome.call.args, {
      ...request,
      seed_from: original.window.next_seed_from,
    });
    assert.equal(r.session_id, p.operation_id);
  } finally {
    await client.close();
    await server.close();
    rmSync(dir, { recursive: true, force: true });
  }
});
