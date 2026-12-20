// A sweep may leave coordinates to the catalog setting and the seed.
// The plan reports each value and how the sweep stated it.
//
// Every value here comes from a table or a seed: forms from the planner's
// PLAN_FORMS, lengths from the form's fillable counts, rosters from the
// planner's roster holding what the form requires, relations from the
// eligible types, and want names from the STATEABLE rows. The last tests run
// the real harness (sweeps of one seed and single plans, about a minute).

import assert from 'node:assert/strict';
import nativeTest from 'node:test';
import groupRegistry from '../scripts/ci_node_test_groups.js';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js';
import {
  DEFAULT_FORM,
  DRAWABLE,
  FORM_ROWS,
  NOT_STATEABLE_YET,
  PLAN_FIELDS,
  STATEABLE,
  STATEMENT_FIELDS,
  SWEEP_COORDINATES,
  CATALOG_FIELDS,
  catalogSelection,
  automaticSweepArgs,
  CREATION_FORM,
  creationRefusal,
  nextCreationCall,
  planRefusedNext,
  planStatements,
  recordCreation,
  statementConflict,
  sweepNeeds,
  formatNextCall,
  withNextCall,
  withSessionOutcome,
  withSweepNext,
} from './lyric_workflow.js';
import {
  LYRIC_TOOL_SCHEMAS,
  readerPythonBridge,
  _argvInternals,
  _verdictInternals,
  lyricInstructions,
} from './lyric_tools.js';
import { LEXICON_MANIFEST } from './lexicon_basis.js';
import { buildServer } from './tools.js';
import { connectConnector } from './client.js';
import { drawBatch, drawLines } from './corpus_lines.mjs';
import { JobStore } from './job_store.js';
import { WorkflowSessions, verdictOf } from './workflow_sessions.js';
import { buildWorkflowServer } from './workflow_tools.js';
import { runTurn, LIMITS, buildSurface } from './gemini_agent.js';
import {
  legacySession,
  legacySnapshot,
  legacyStated,
  legacySweep,
  stated,
} from './statement_fixture.mjs';
import { describeForm, realizeForm } from '../src/song-forms.mjs';
import { projectSongFormCreation } from '../src/song-form-creation.mjs';
import { automaticFormCandidates, catalogPopulation } from './lyric_form.js';

const groupedTests = groupRegistry.createRegistrar(nativeTest, 'mcp/test_statements.mjs');
const test = groupedTests.test;

// ── The planner's own tables, read once ─────────────────────────────────────
const HARNESS = new URL('../lyric-harness/', import.meta.url).pathname;
const P = JSON.parse(
  execFileSync(
    'python3',
    [
      '-c',
      'import json\nfrom quality import plan as P\n' +
        'print(json.dumps({"forms": list(P.PLAN_FORMS), ' +
        '"fillable": {f: sorted(P.fillable_line_counts(f)) for f in P.PLAN_FORMS}, ' +
        '"requires": {f: list(P.FORM_REQUIRES.get(f, ())) for f in P.PLAN_FORMS}, ' +
        '"roster": sorted(P.GENERATOR_ROSTER), "types": list(P.eligible_types()), ' +
        '"beats": list(P.ENVELOPE["beats_per_line"]), ' +
        '"registry": list(P._RL.REGISTRY)}))',
    ],
    { cwd: HARNESS, encoding: 'utf8' }
  )
);

// A seeded draw (mulberry32): the same seed, the same values.
function rng(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const pick = (r, xs) => xs[Math.floor(r() * xs.length)];
const rosterFor = (r, form) => {
  const extra = P.roster.filter((f) => !P.requires[form].includes(f) && r() < 0.2);
  const fns = [...P.requires[form], ...extra];
  return (fns.length ? fns : [pick(r, P.roster)]).join(',');
};
// A value for one row, drawn by seed from the tables.
const VALUE = {
  form: (r) => pick(r, P.forms),
  lines: (r, form) => pick(r, P.fillable[form]),
  functions: (r, form) => rosterFor(r, form),
  relation: (r) => `schema:${pick(r, P.types)}`,
  melody: (r) => {
    const beats = P.beats[0] + Math.floor(r() * (P.beats[1] - P.beats[0] + 1));
    return JSON.stringify({
      meter: { beats, unit: 4, groups: [beats] },
      bars: 1,
      subdivision: 1,
      notes: [{ pitch_hz: null, ticks: beats }],
    });
  },
};
// A sweep `want` that states the row, from its own `wants` names.
const WANT = (r, row, form) => {
  const name = pick(r, row.wants);
  const at = name.endsWith('.*') ? `${name.slice(0, -1)}${pick(r, P.roster)}` : name;
  if (row.field === 'lines') return `${at}=${VALUE.lines(r, form)}`;
  if (row.field === 'melody') return `${at}<=${P.beats[1]}`;
  // A set names functions; an order names two.
  if (at === 'uses') return `${at}=${pick(r, P.roster)}`;
  if (at === 'before') return `${at}=${pick(r, P.roster)},${pick(r, P.roster)}`;
  return `${at}>=0`;
};
const WAYS = (row) => [
  'value',
  ...(row.wants.length ? ['want'] : []),
  ...(row.draw ? ['draw'] : []),
];
// Sweep arguments stating the rows in `rows`, each in a way the seed picks.
function sweepStating(rows, seed) {
  const r = rng(seed);
  const form = pick(r, P.forms);
  const args = { seed_from: 0, count: 1 };
  const draw = [];
  const want = [];
  for (const row of rows) {
    const way = pick(r, WAYS(row));
    if (way === 'value') args[row.field] = row.field === 'form' ? form : VALUE[row.field](r, form);
    else if (way === 'want') want.push(WANT(r, row, form));
    else draw.push(row.field);
  }
  if (draw.length) args.draw = draw;
  if (want.length) args.want = want;
  return args;
}
const fresh = () => ({ domain: 'lyrics', phase: 'create' });
const DEFAULT_FORM_ROW = FORM_ROWS.find((f) => f.form === DEFAULT_FORM);
// A new song's form is a catalog form (#902): an id from the Song Forms
// catalog, picked by seed. The gate reads only that one is named; it states
// the sections too (statementsOf).
const catalog = JSON.parse(
  readFileSync(new URL('../data/song-forms.json', import.meta.url), 'utf8')
);
const CATALOG_IDS = catalog.map((f) => f.id);
const catalogForm = (seed) => CATALOG_IDS[Math.abs(seed) % CATALOG_IDS.length];
// The same sweep with its legacy `form` named as a catalog form instead.
const catalogNamed = ({ form, ...args }, seed) =>
  form === undefined ? args : { ...args, catalog_form: catalogForm(seed) };
const legacyInstruction =
  'lyric_sweep with the form the person named in `catalog_form`, or with neither form field if the person named none.';
const keepOthers = `Keep this call's other arguments unchanged. The plan repeats the sweep's ${SWEEP_COORDINATES.join(', ')} and \`want\`.`;
const keepGiven = (field) =>
  `For ${field}, keep the value the person gave, or keep the draw if the person gave none.`;
const CREATION_FORM_NEXT = ` NEXT: ${legacyInstruction} ${keepOthers}`;
// ── The gate, for every subset of the table ─────────────────────────────────
test('a new-song sweep admits every subset of STATEABLE and fills only omitted draws', () => {
  const subsets = 2 ** STATEABLE.length;
  // Four rows (form, length, sections, time) since 2026-12-07: ~~rhyme~~ is
  // no longer stated (owner's ruling, "Remove the setting").
  assert.equal(subsets, 16);
  for (let mask = 0; mask < subsets; mask++)
    for (const seed of [mask, mask + 101, mask + 977]) {
      const given = STATEABLE.filter((_, i) => mask & (1 << i));
      const legacy = sweepStating(given, seed);
      const task = fresh();
      // #902: a stated form given as the legacy `form` is refused first, and
      // the NEXT, followed, is admitted.
      if (legacy.form !== undefined) {
        const where = `mask ${mask} seed ${seed} ${JSON.stringify(legacy)}`;
        const refusal = creationRefusal(task, 'lyric_sweep', structuredClone(legacy));
        assert.equal(refusal, CREATION_FORM, where);
        const text = withNextCall(refusal, task, null, 'lyric_sweep', legacy);
        assert.equal(text, refusal + CREATION_FORM_NEXT, where);
        const { form: _form, ...followed } = legacy;
        assert.equal(creationRefusal(fresh(), 'lyric_sweep', followed), null, where);
      }
      // The same statements with the form named as a catalog form, which
      // states the sections too.
      const args = catalogNamed(legacy, seed);
      assert.equal(creationRefusal(task, 'lyric_sweep', structuredClone(args)), null);
      const effective = automaticSweepArgs(args);
      const draw = DRAWABLE.filter(
        (field) =>
          args.draw?.includes(field) ||
          (!given.some((row) => row.field === field) &&
            !(args.catalog_form && field === 'functions'))
      );
      assert.deepEqual(effective, { ...args, draw });
      assert.deepEqual(automaticSweepArgs(effective), effective);
    }
});

function noSuggestedValue(rest) {
  assert.doesNotMatch(rest, /\d/, rest);
  for (const word of [...P.roster, ...P.types, ...P.forms, ...CATALOG_IDS])
    assert.ok(!rest.includes(` ${word} `) && !rest.includes(` ${word},`), `${word}: ${rest}`);
}

test('catalog instructions and refusal templates suggest no values', async () => {
  const { client, close } = await rawClient();
  try {
    const sweep = (await client.listTools()).tools.find((t) => t.name === 'lyric_sweep');
    for (const field of ['draw', 'catalog_variant', 'catalog_counts'])
      noSuggestedValue(sweep.inputSchema.properties[field].description);
    for (const { field } of STATEABLE) noSuggestedValue(sweepNeeds(field));
    noSuggestedValue(formatNextCall({ tool: 'lyric_sweep', args: {} }));
    const read = (path) => readFileSync(new URL(`../${path}`, import.meta.url), 'utf8');
    for (const [path, markers] of [
      [
        'mcp/lyric_form.js',
        [
          'no matching setting was found',
          'no setting within creation limits',
          'catalog_form ${id}:',
        ],
      ],
      [
        'mcp/lyric_tools.js',
        [
          'Name a form with catalog_form',
          'A named form is a catalog_form.',
          'No setting in the automatic catalog draw',
          'On lyric_sweep the group is the N-th group',
        ],
      ],
      [
        'mcp/lyric_workflow.js',
        [
          'no seed in THIS WINDOW satisfies every predicate.',
          'Follow `outcome.call` for the next lyric_sweep',
        ],
      ],
      ['mcp/workflow_tools.js', ['Who acts next when this receipt']],
      ['docs/connector.md', ['| `lyric_sweep` |']],
      ['plugins/codex-musica/skills/lyric-workflows/SKILL.md', ['Call `lyric_sweep` with']],
    ]) {
      const lines = read(path).split('\n');
      for (const marker of markers) {
        const matches = lines.filter((line) => line.includes(marker));
        assert.ok(matches.length, marker);
        for (const line of matches) noSuggestedValue(line.slice(line.indexOf(marker)));
      }
    }
    const agents = read('AGENTS.md');
    const start = agents.indexOf('Pass a form the person named as');
    assert.ok(start >= 0);
    noSuggestedValue(agents.slice(start).split('\n').slice(0, 3).join(' '));
  } finally {
    await close();
  }
});

test('a value and a draw for one field are refused on the sweep and the plan, and NEXT names the fix', () => {
  for (const [i, field] of DRAWABLE.entries()) {
    const r = rng(500 + i);
    const form = pick(r, P.forms);
    // Both form fields left out: the sweep chooses a catalog form (#902).
    const complete = stated({});
    const args = { ...complete, [field]: VALUE[field](r, form) };
    assert.ok(args.draw.includes(field));
    const task = fresh();
    const refusal = creationRefusal(task, 'lyric_sweep', structuredClone(args));
    assert.equal(refusal, statementConflict([field]));
    noSuggestedValue(refusal);
    const text = withNextCall(refusal, task, null, 'lyric_sweep', args);
    assert.ok(text.endsWith(`NEXT: lyric_sweep. ${keepGiven(field)} ${keepOthers}`), text);
    noSuggestedValue(text);
    // Followed: the draw dropped for that field.
    const followed = { ...args, draw: args.draw.filter((f) => f !== field) };
    assert.equal(creationRefusal(fresh(), 'lyric_sweep', followed), null);
    // The plan: the same conflict, before anything is compared with a sweep.
    const swept = fresh();
    recordCreation(swept, 'lyric_sweep', complete, { exit_code: 0, accepted_shown: [3] });
    assert.equal(
      creationRefusal(swept, 'lyric_plan', { seed: 3, [field]: args[field], draw: [field] }),
      statementConflict([field])
    );
  }
  // Repeats in `draw` are read once.
  assert.equal(
    creationRefusal(fresh(), 'lyric_sweep', {
      catalog_form: catalogForm(0),
      draw: [...DRAWABLE, ...DRAWABLE],
    }),
    null
  );
});

test('a second sweep refused for a conflict names that sweep again, not the earlier plan', () => {
  const task = fresh();
  recordCreation(task, 'lyric_sweep', stated({ seed_from: 0, count: 1 }), {
    exit_code: 0,
    accepted_shown: [0],
  });
  // A named form is a catalog form, which states the sections too (#902).
  const second = {
    catalog_form: pick(rng(drawSeed), CATALOG_IDS),
    lines: pick(rng(drawSeed), FORM_ROWS).min_lines,
    draw: ['lines'],
  };
  assert.equal(creationRefusal(task, 'lyric_sweep', second), statementConflict(['lines']));
  const next = nextCreationCall(task, null, 'lyric_sweep', second);
  assert.equal(next.tool, 'lyric_sweep');
  assert.deepEqual(next.conflict, ['lines']);
  assert.deepEqual(next.missing, []);
  // Without the refused call's arguments, the earlier sweep's plan.
  assert.equal(nextCreationCall(task, null, 'lyric_plan').tool, 'lyric_plan');
});

test("the plan takes the sweep's form and draw; a sweep saved before this rule keeps its NEXT and plan", () => {
  // A form stated on the sweep is the plan's even when the plan leaves it out.
  for (const [i, f] of FORM_ROWS.entries()) {
    const task = fresh();
    const sweep = stated({ seed_from: 0, count: 1, form: f.form }, i);
    recordCreation(task, 'lyric_sweep', sweep, { exit_code: 0, accepted_shown: [7] });
    // Every form, not only the default: the gate restores the sweep's form.
    const plan = { seed: 7 };
    assert.equal(creationRefusal(task, 'lyric_plan', plan), null, f.form);
    assert.equal(plan.form, f.form);
    assert.deepEqual(plan.draw, sweep.draw);
    assert.equal(planStatements(plan, { request: { form: f.form } }).rows[0].said, 'value');
    const named = { seed: 7, form: f.form };
    assert.equal(creationRefusal(task, 'lyric_plan', named), null);
    assert.deepEqual(named.draw, sweep.draw);
  }
  // Two sweeps accept the seed under different forms: the newest is the plan's.
  {
    const task = fresh();
    for (const f of FORM_ROWS)
      recordCreation(task, 'lyric_sweep', stated({ seed_from: 0, count: 1, form: f.form }), {
        exit_code: 0,
        accepted_shown: [7],
      });
    const plan = { seed: 7 };
    assert.equal(creationRefusal(task, 'lyric_plan', plan), null);
    assert.equal(plan.form, FORM_ROWS[FORM_ROWS.length - 1].form);
  }
  // Saved before the rule: a sweep recorded with no form or draw.
  const task = fresh();
  const old = { seed_from: 10, count: 10, want: ['lines<=30'] };
  recordCreation(task, 'lyric_sweep', old, { exit_code: 0, accepted_shown: [16] });
  assert.deepEqual(nextCreationCall(task, null, 'lyric_plan'), {
    tool: 'lyric_plan',
    args: { seed: 16, wants: ['lines<=30'] },
    melody: false,
  });
  const plan = { seed: 16, wants: ['lines<=30'] };
  assert.equal(creationRefusal(task, 'lyric_plan', plan), null);
  assert.equal(plan.draw, undefined, 'nothing was drawn by that sweep');
  // Its plan result says what it did not state.
  const rows = planStatements(plan, { request: { form: FORM_ROWS[0].form } }).rows;
  assert.deepEqual(
    rows.map((r) => [r.field, r.said]),
    [
      ['form', 'default'],
      ['lines', 'want'],
      ['functions', 'unsaid'],
      ['melody', 'unsaid'],
    ]
  );
  // `draw` never reaches the planner: the CLI arguments are the same.
  const argv = _argvInternals.planArgs;
  assert.deepEqual(argv({ seed: 3 }), argv({ seed: 3, draw: [...DRAWABLE] }));
  assert.deepEqual(
    STATEMENT_FIELDS,
    STATEABLE.map((r) => r.field)
  );
});

// ── What the sweep drew is the plan's record, whatever the plan sends ────────
test("a plan's own `draw` does not rewrite what its sweep drew", () => {
  for (let seed = 0; seed < 6; seed++) {
    const r = rng(300 + seed);
    const form = pick(r, P.forms);
    const lines = VALUE.lines(r, form);
    const sweep = {
      seed_from: 0,
      count: 1,
      form,
      lines,
      draw: DRAWABLE.filter((f) => f !== 'lines'),
    };
    const task = fresh();
    recordCreation(task, 'lyric_sweep', sweep, { exit_code: 0, accepted_shown: [3] });
    const sent = [[], DRAWABLE.filter((f) => f !== 'lines' && r() < 0.5), undefined];
    for (const draw of sent) {
      const plan = { seed: 3, form, lines, ...(draw ? { draw } : {}) };
      assert.equal(creationRefusal(task, 'lyric_plan', plan), null, JSON.stringify(draw));
      assert.deepEqual(plan.draw, sweep.draw, JSON.stringify(draw));
      assert.deepEqual(
        planStatements(plan, { request: { form } }).rows.map((x) => x.said),
        STATEABLE.map((x) => (x.field === 'form' || x.field === 'lines' ? 'value' : 'draw'))
      );
    }
  }
  // A sweep that drew nothing: a plan's `draw` is dropped, not recorded.
  const task = fresh();
  const r = rng(99);
  const form = pick(r, P.forms);
  const all = Object.fromEntries(STATEABLE.map((x) => [x.field, VALUE[x.field](r, form)]));
  all.form = form;
  recordCreation(
    task,
    'lyric_sweep',
    { seed_from: 0, count: 1, ...all },
    {
      exit_code: 0,
      accepted_shown: [5],
    }
  );
  const plan = { seed: 5, ...all, draw: [] };
  assert.equal(creationRefusal(task, 'lyric_plan', plan), null);
  assert.equal(plan.draw, undefined);
});

// ── A sweep saved with a relation, before the rule that removed it ──────────
// ~~A sweep that states no relation admits a plan that declares one, and a
// sweep that drew the relation binds the plan to the draw.~~ Since 2026-12-07
// no sweep or plan states a relation (owner's ruling, "Remove the setting").
// A session saved before that, with a relation stated or drawn on its sweep,
// still continues: its NEXT plan sends no relation, and the gate admits a
// plan without one.
test('a sweep saved with a relation, stated or drawn, admits a plan that sends none, and its NEXT sends none', () => {
  for (let seed = 0; seed < 4; seed++) {
    const r = rng(400 + seed);
    const lines = VALUE.lines(r, DEFAULT_FORM_ROW.form);
    const relation = VALUE.relation(r);
    for (const saved of [
      { seed_from: 10, count: 10, lines, relation },
      { seed_from: 10, count: 10, lines, draw: ['relation'] },
    ]) {
      const where = JSON.stringify(saved);
      const task = fresh();
      recordCreation(task, 'lyric_sweep', saved, { exit_code: 0, accepted_shown: [16] });
      const next = nextCreationCall(task, null, 'lyric_plan');
      assert.equal(next.tool, 'lyric_plan', where);
      assert.equal(Object.hasOwn(next.args, 'relation'), false, where);
      assert.equal(creationRefusal(task, 'lyric_plan', { seed: 16, lines }), null, where);
    }
  }
});

// ── The relation as the planner spells it ──────────────────────────────────
const VOCAB = JSON.parse(
  execFileSync(
    'python3',
    [
      '-c',
      'import json\nfrom quality import rhyme_types as R\nfrom quality import schemes as S\n' +
        'v = R.namespaced_vocabulary()\n' +
        'def planned(x):\n' +
        '    try: return S.mandate("AA", n_lines=2, default_relation=x).default_relation\n' +
        '    except Exception: return None\n' +
        'bare = [n for n in v["type"] if planned(n)]\n' +
        'print(json.dumps({"ns": {k: list(x) for k, x in v.items()}, ' +
        '"bare": {n: planned(n) for n in bare}}))',
    ],
    { cwd: HARNESS, encoding: 'utf8' }
  )
);
// A spelling the planner rewrites: case and outer spaces changed by seed.
const respell = (r, text) =>
  [...text]
    .map((c) => (r() < 0.5 ? c.toUpperCase() : c.toLowerCase()))
    .join('')
    .replace(':', r() < 0.5 ? ' : ' : ':');
// A plan verdict the session records: the planner's request for these args,
// its relation spelled as the planner spells it.
const { createHash } = await import('node:crypto');
function planVerdict(args, relation) {
  const request = {
    seed: args.seed,
    form: args.form,
    lines: args.lines ?? null,
    relation,
    group_types: null,
    functions: null,
    title: null,
    narrative: null,
    melody: null,
    wants: [],
  };
  const plan = {
    plan_version: 3,
    request,
    total_lines: 2,
    line_slots: [{}, {}],
    sections: [{}],
  };
  const sha = createHash('sha256').update(JSON.stringify(plan)).digest('hex');
  return { exit_code: 0, plan, plan_sha256: sha, plan_request: structuredClone(request) };
}

// ~~A plan records when the planner respells the relation the sweep and plan
// sent~~: no plan sends a relation since 2026-12-07. A sweep saved with one,
// in any spelling the planner once accepted, names a plan with none, and that
// plan, whose request records no relation (the planner refuses one), is
// recorded and the screen follows it.
test('a sweep saved with a relation in any spelling names a plan without one, and that plan is recorded', () => {
  // No namespace holds two names that differ only in case (relationKey's ground).
  for (const [ns, names] of Object.entries(VOCAB.ns))
    assert.equal(new Set(names.map((n) => n.toLowerCase())).size, names.length, ns);
  const cases = [];
  for (let seed = 0; seed < 8; seed++) {
    const r = rng(500 + seed);
    const ns = pick(r, Object.keys(VOCAB.ns));
    const name = pick(r, VOCAB.ns[ns]);
    cases.push(respell(r, ` ${ns}:${name} `));
  }
  for (const n of Object.keys(VOCAB.bare).slice(0, 4)) cases.push(n);
  for (const sent of cases) {
    const task = fresh();
    const sweep = stated({ seed_from: 0, count: 1, form: DEFAULT_FORM_ROW.form });
    recordCreation(
      task,
      'lyric_sweep',
      { ...sweep, relation: sent },
      {
        exit_code: 0,
        accepted_shown: [0],
      }
    );
    const next = nextCreationCall(task, null, 'lyric_plan');
    assert.equal(Object.hasOwn(next.args, 'relation'), false, sent);
    const plan = { ...next.args };
    assert.equal(creationRefusal(task, 'lyric_plan', plan), null, sent);
    recordCreation(task, 'lyric_plan', plan, planVerdict(plan, null));
    assert.ok(task.workflow.plan, `${JSON.stringify(sent)}: the plan was not recorded`);
    // The screen follows the recorded plan.
    assert.equal(creationRefusal(task, 'lyric_screen', { words: [] }), null);
  }
});

test('the texts that list what a plan repeats from its sweep are read from SWEEP_COORDINATES', async () => {
  const { client, close } = await rawClient();
  const TOOL_DESCRIPTIONS = Object.fromEntries(
    (await client.listTools()).tools.map((t) => [
      t.name,
      t.inputSchema.properties.draw?.description,
    ])
  );
  await close();
  const instructions = lyricInstructions();
  const clause = instructions.slice(
    instructions.indexOf("lyric_plan with an accepted seed and the sweep's")
  );
  for (const k of SWEEP_COORDINATES) {
    assert.match(clause.slice(0, 120), new RegExp(`\\b${k}\\b`), `lyricInstructions: ${k}`);
    assert.match(planRefusedNext('request'), new RegExp(`\\b${k}\\b`), `planRefusedNext: ${k}`);
  }
  // The `draw` description claims a `want` only for the rows that have one.
  for (const name of ['lyric_sweep', 'lyric_plan']) {
    const d = TOOL_DESCRIPTIONS[name];
    const wants = /a `want` \(([^)]*)\)/.exec(d)[1];
    for (const row of STATEABLE)
      assert.equal(
        new RegExp(`for ${row.field}\\b`).test(wants),
        row.wants.length > 0,
        `${name}: ${row.field}`
      );
  }
});

// R2 on #872 (tests lens): the documents an agent reads copy which wants
// state which thing, and how a length is stated, from STATEABLE by hand. Each
// list is built here from the table and must be printed whole, with no name
// after it that the table does not list.
test('the documents name exactly the wants and the length ways STATEABLE gives', () => {
  const read = (path) => readFileSync(new URL(`../${path}`, import.meta.url), 'utf8');
  const tick = (x) => `\`${x}\``;
  const list = (xs, word) =>
    xs.length < 2 ? xs.join('') : `${xs.slice(0, -1).join(', ')} ${word} ${xs[xs.length - 1]}`;
  const label = (k) => (k.endsWith('.*') ? `${k.slice(0, -1)}F` : k);
  const esc = (x) => x.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const rows = STATEABLE.filter((r) => r.wants.length);
  const length = STATEABLE.find((r) => r.thing === 'length');
  const lengthWays = list(
    [
      `an exact ${tick(length.field)} count`,
      ...length.wants.map((w) => `a ${tick('want')} on ${tick(label(w))}`),
      ...(length.draw ? [`${tick(length.field)} in ${tick('draw')}`] : []),
    ],
    'or'
  ).replace(/ or /, ', or ');
  const docs = {
    'AGENTS.md': { wants: true, length: true },
    'docs/connector.md': { wants: true, length: true },
    'docs/chatgpt.md': { wants: false, length: true },
    'plugins/codex-musica/skills/lyric-workflows/SKILL.md': { wants: true, length: false },
  };
  for (const [path, has] of Object.entries(docs)) {
    const text = read(path).replace(/\s+/g, ' ');
    if (has.length) assert.ok(text.includes(lengthWays), `${path}: ${lengthWays}`);
    if (!has.wants) continue;
    for (const r of rows) {
      const names = list(r.wants.map(label).map(tick), 'or');
      assert.match(text, new RegExp(`on ${esc(names)}(?!,? (or )?\`)`), `${path}: ${r.thing}`);
    }
  }
  // The order the gate enforces (a screen needs a plan): sweep, plan, screen.
  for (const path of ['docs/lyrics-continuation-audit.md', 'docs/pronunciation-choices.md'])
    assert.match(read(path).replace(/\s+/g, ' '), /sweep → [a-z]+ plan → screen →/, path);
  // No tracked text, a test name and its CI group entries included, names the
  // old order.
  const tracked = execFileSync('git', ['ls-files', '*.md', '*.json', '*.mjs', '*.js'], {
    cwd: new URL('..', import.meta.url).pathname,
    encoding: 'utf8',
  })
    .split('\n')
    .filter(Boolean);
  const oldOrder = tracked.filter((path) => /sweep\/screen\/plan/.test(read(path)));
  assert.deepEqual(oldOrder, [], 'texts that name sweep, screen, plan in that order');
  const steps = read('docs/connector-directory-submission.md').replace(/\s+/g, ' ');
  const fields = ['seed_from', 'count', 'catalog_form', ...DRAWABLE];
  assert.ok(
    steps.includes(`Send ${list(fields.map(tick), 'or')} only where the person gave that value.`)
  );
  const sweep = steps.slice(steps.indexOf('`begin_lyrics` → `lyric_sweep`')).split('Poll')[0];
  assert.ok(sweep);
  noSuggestedValue(sweep);
  assert.doesNotMatch(sweep, /catalog_form:|seed_from:|count:/);
});

// R2 on #872: the title's description said containment was a subsequence
// test, which reads as allowing gaps; the grader compares one unbroken run,
// the planner's brief prints that rule (plan.py WORD_RUN), and the description
// says the same.
test("the title's description states the planner's word-run rule", async () => {
  const plan = readFileSync(new URL('../lyric-harness/quality/plan.py', import.meta.url), 'utf8');
  const rule = /^WORD_RUN = "as (one unbroken run, in the same order),"/m.exec(plan)[1];
  const { client, close } = await rawClient();
  const tools = (await client.listTools()).tools;
  await close();
  const holders = tools.filter((t) => t.inputSchema.properties?.title);
  assert.ok(holders.some((t) => t.name === 'lyric_grade'));
  for (const t of holders) {
    const d = t.inputSchema.properties.title.description;
    assert.ok(d.includes(rule), t.name);
    assert.doesNotMatch(d, /subsequence/i, t.name);
  }
});

// R2 on #872 (B3): a field's own description said a call may leave it out
// where a new-song session's sweep is refused for leaving it out. Every
// STATEABLE field, on every tool that has it, says what that sweep needs of
// it, read here from its row; a description that says what leaving it out
// does says where that holds.
test("every STATEABLE field's description says what a new-song session's sweep needs of it", async () => {
  const { client, close } = await rawClient();
  const tools = (await client.listTools()).tools;
  await close();
  const label = (k) => (k.endsWith('.*') ? `${k.slice(0, -1)}F` : k);
  for (const row of STATEABLE) {
    // The planner's declaration: the sweep's field, on every tool that
    // carries it (another tool's `lines` is a pasted song's rows).
    const own = tools.find((t) => t.name === 'lyric_sweep').inputSchema.properties[row.field];
    assert.ok(own, row.field);
    const holders = tools.filter((t) =>
      t.inputSchema.properties?.[row.field]?.description?.endsWith(own.description)
    );
    for (const name of ['lyric_sweep', 'lyric_plan', 'lyric_grade', 'lyric_revise'])
      assert.ok(
        holders.some((t) => t.name === name),
        `${name} ${row.field}`
      );
    for (const t of holders) {
      const d = t.inputSchema.properties[row.field].description;
      const omission =
        'A new-song sweep uses the catalog setting or draws an omitted choice from the catalog by seed.';
      const at = d.indexOf(omission + ' Send it only when the person gave it: ');
      if (row.field === 'form') {
        // #902: the raw, low-level boundary, refused on a new song's sweep.
        assert.match(d, /for raw, low-level callers and songs planned before/, t.name);
        assert.match(d, /A new-song session refuses it on lyric_sweep \(CREATION_FORM\)/, t.name);
        assert.equal(t.inputSchema.properties.form.enum, undefined, t.name);
        continue;
      }
      assert.ok(at >= 0, `${t.name} ${row.field}: ${d}`);
      const clause = /^[^]*?\.(?= |$)/.exec(d.slice(at + omission.length))[0];
      assert.match(clause, /this field's value/, `${t.name} ${row.field}`);
      for (const k of row.wants)
        assert.ok(clause.includes(label(k)), `${t.name} ${row.field}: ${k}`);
      assert.equal(clause.includes('`want`'), row.wants.length > 0, `${t.name} ${row.field}`);
      assert.equal(
        clause.includes(`\`${row.field}\` in \`draw\``),
        row.draw,
        `${t.name} ${row.field}: ${clause}`
      );
      // Other omission rules remain confined to the raw tools.
      for (const sentence of d.split(/(?<=\.) /).filter((x) => /\b(omit|leaves it out)/i.test(x)))
        assert.match(
          sentence,
          /^(Outside a new-song session\b|A new-song sweep uses the catalog setting or draws an omitted choice from the catalog by seed\.$)/,
          `${t.name} ${row.field}: ${sentence}`
        );
    }
  }
  // The instructions' sweep sentence names every coordinate the sweep holds.
  const instructions = lyricInstructions();
  const at = instructions.indexOf('lyric_sweep returns the seeds whose plan holds the declared');
  assert.ok(at >= 0);
  const said = instructions.slice(at, instructions.indexOf(', in seed order', at));
  for (const k of [...SWEEP_COORDINATES, 'want']) assert.match(said, new RegExp(`\`${k}\``), k);
  // lyric_screen says the session records what recordCreation records.
  const screen = tools.find((t) => t.name === 'lyric_screen').description;
  assert.match(
    screen,
    /the session records the words and `relation` it screened and the plan it ran under/
  );
  const [ns, names] = Object.entries(VOCAB.ns)[0];
  const relation = `${ns}:${names[0]}`;
  const task = fresh();
  // A new sweep states no relation (2026-12-07), and the planner records none.
  const sweep = stated({ seed_from: 0, count: 1, form: DEFAULT_FORM_ROW.form });
  recordCreation(task, 'lyric_sweep', sweep, { exit_code: 0, accepted_shown: [0] });
  const plan = { ...nextCreationCall(task, null, 'lyric_plan').args };
  assert.equal(creationRefusal(task, 'lyric_plan', plan), null);
  recordCreation(task, 'lyric_plan', plan, planVerdict(plan, null));
  assert.ok(task.workflow.plan, 'the plan was recorded');
  const words = DRAWABLE.slice(0, 2);
  recordCreation(task, 'lyric_screen', { words, relation }, { exit_code: 0 });
  assert.deepEqual(task.workflow.screen, {
    words,
    relation,
    plan_sha256: task.workflow.plan.sha256,
  });
});

// ── The raw engine: a conflict refuses, nothing is required ─────────────────
test(
  'the raw engine refuses a value with a draw and requires nothing',
  { timeout: 120_000 },
  async () => {
    const server = buildServer({ task: { domain: 'lyrics' } });
    const [a, b] = InMemoryTransport.createLinkedPair();
    await server.connect(a);
    const client = new Client({ name: 'raw-statements', version: '1' }, { capabilities: {} });
    await client.connect(b);
    try {
      const lines = P.fillable[P.forms[0]][0];
      for (const [name, args] of [
        ['lyric_sweep', { seed_from: 0, count: 1, lines, draw: ['lines'] }],
        ['lyric_plan', { seed: 0, lines, draw: ['lines'] }],
      ]) {
        const r = await client.callTool({ name, arguments: args });
        assert.equal(r.isError, true, name);
        assert.match(
          r.content[0].text,
          /STATEMENT_CONFLICT: lines has a value and is also named in `draw`/
        );
      }
      const r = await client.callTool({
        name: 'lyric_sweep',
        arguments: { seed_from: 0, count: 1 },
      });
      assert.notEqual(r.isError, true, JSON.stringify(r).slice(0, 400));
      assert.ok(Number.isInteger(JSON.parse(r.content[0].text).exit_code));
    } finally {
      await client.close();
      await server.close();
    }
  }
);

// ── Real plans: the record against the plan's own fields ───────────────────
async function rawClient() {
  const server = buildServer({ task: { domain: 'lyrics' } });
  const [a, b] = InMemoryTransport.createLinkedPair();
  await server.connect(a);
  const client = new Client({ name: 'raw-plan', version: '1' }, { capabilities: {} });
  await client.connect(b);
  return { client, close: async () => (await client.close(), await server.close()) };
}
const planOf = async (client, args) => {
  const r = await client.callTool({ name: 'lyric_plan', arguments: args });
  assert.notEqual(r.isError, true, JSON.stringify(r).slice(0, 600));
  assert.equal(r.content.length, 2, `${JSON.stringify(args)}: ${r.content[0].text.slice(0, 600)}`);
  const v = JSON.parse(r.content[1].text);
  assert.equal(v.exit_code, 0, JSON.stringify(v).slice(0, 600));
  return v;
};
test('a seed alone draws the same catalog shape for raw planning and grading', async (t) => {
  const { client, close } = await rawClient();
  t.after(close);
  const { seed } = drawLines({ n: catalog.length, tag: 'catalog-order' });
  const planned = await planOf(client, { seed });
  const shape = planned.plan.choices.drawn_shape.contract;
  assert.deepEqual(planned.plan_request.song_form, shape);
  const draft = drawLines({
    n: planned.plan.total_lines,
    tag: 'catalog-replay',
    readable: true,
  }).lines.map(({ line }) => line);
  const result = await client.callTool({
    name: 'lyric_grade',
    arguments: { seed, draft },
  });
  assert.notEqual(result.isError, true);
  const grade = verdictOf(result);
  assert.deepEqual(grade.plan_request.song_form, shape);
  assert.ok(planned.plan_sha256);
  assert.equal(grade.plan_sha256, planned.plan_sha256);
});

test('a satisfied want preserves the drawn plan through seeded grading', async (t) => {
  const { client, close } = await rawClient();
  t.after(close);
  const { seed } = drawLines({ n: catalog.length, tag: 'catalog-want' });
  // The native sweep filters the seed with recurrence policy and no shape selector.
  const swept = JSON.parse(
    execFileSync(
      'python3',
      [
        '-c',
        `import json, sys
from quality import plan as P
from quality.test_plan import _draw_satisfied_want
seed = json.load(sys.stdin)
want, plan = _draw_satisfied_want(seed, P.make_plan(seed=seed))
result = P.sweep([seed], wants=[P.parse_sweep_want(want)])
print(json.dumps({"accepted": result["accepted"], "wants": [want],
                  "shape": plan["choices"]["drawn_shape"], "sections": plan["sections"]}))`,
      ],
      { cwd: HARNESS, input: JSON.stringify(seed), encoding: 'utf8' }
    )
  );
  assert.deepEqual(swept.accepted, [seed]);
  const { wants } = swept;
  const planned = await planOf(client, { seed, wants });
  assert.deepEqual(planned.plan.choices.drawn_shape, swept.shape);
  assert.deepEqual(planned.plan.sections, swept.sections);
  assert.deepEqual(planned.plan_request.wants, wants);
  const draft = drawLines({
    n: planned.plan.total_lines,
    tag: 'catalog-want-replay',
    readable: true,
  }).lines.map(({ line }) => line);
  const result = await client.callTool({ name: 'lyric_grade', arguments: { seed, wants, draft } });
  assert.notEqual(result.isError, true);
  const grade = verdictOf(result);
  assert.deepEqual(grade.plan_request.song_form, swept.shape.contract);
  assert.deepEqual(grade.plan_request, planned.plan_request);
  assert.ok(planned.plan_sha256);
  assert.equal(grade.plan_sha256, planned.plan_sha256);
});

const own = (plan) => ({
  form: plan.request.form,
  lines: plan.total_lines,
  functions: {
    functions: [...new Set(plan.choices.pattern.functions)],
    sections: plan.choices.pattern.functions.length,
  },
  melody: {
    meter: plan.choices.meter.value,
    beats_per_line: plan.choices.meter.beats_per_line,
    bars_per_line: plan.choices.bars_per_line,
    subdivision: plan.choices.subdivision,
  },
});

test(
  "the plan result's statements hold the plan's own values, said as value, want or draw, and a draw changes no plan byte",
  { timeout: 240_000 },
  async () => {
    const { client, close } = await rawClient();
    try {
      const form = FORM_ROWS[0].form;
      // Values drawn by seed; a seed whose roster the planner cannot build is
      // passed over for the next (the planner's refusal, not this test's).
      let valued = null;
      for (let k = 0; !valued; k++) {
        assert.ok(k < 40, 'no seed in 40 drew a roster the planner builds');
        const r = rng(41 + k);
        const args = {
          seed: 5,
          form,
          lines: pick(
            r,
            P.fillable[form].filter((n) => n <= 24)
          ),
          functions: rosterFor(r, form),
        };
        const res = await client.callTool({ name: 'lyric_plan', arguments: args });
        if (res.content.length === 2) valued = args;
      }
      const lines = valued.lines;
      for (const [said, args] of [
        ['value', valued],
        [
          'want',
          {
            seed: 5,
            form,
            wants: [`lines<=${lines + 20}`, 'sections>=1', `beats_per_line<=${P.beats[1]}`],
          },
        ],
        ['draw', { seed: 5, form, draw: [...DRAWABLE] }],
      ]) {
        const v = await planOf(client, args);
        const values = own(v.plan);
        assert.equal(v.statements.version, 1);
        assert.deepEqual(
          v.statements.not_stateable,
          NOT_STATEABLE_YET.map((x) => ({ ...x }))
        );
        for (const row of v.statements.rows) {
          assert.deepEqual(row.value, values[row.field], `${said} ${row.field}`);
          const expected =
            row.field === 'form'
              ? 'value'
              : said === 'value' && row.field === 'melody'
                ? 'unsaid'
                : said;
          assert.equal(row.said, expected, `${said} ${row.field}`);
        }
      }
      // A draw is what an omitted field already is: the same plan, byte for
      // byte. ~~Drawn under the default built-in form~~: with no form named,
      // both plan the catalog shape seed 9 draws (owner's ruling, 2026-12-07),
      // whose length is a value when every section has a fixed line count.
      const drawn = await planOf(client, { seed: 9, draw: [...DRAWABLE] });
      const plain = await planOf(client, { seed: 9 });
      assert.equal(drawn.plan_sha256, plain.plan_sha256);
      // The drawn contract sits beside the draw (2026-12-08).
      const fixedLines = plain.plan.choices.drawn_shape.contract.sections.every((x) =>
        Number.isInteger(x.lines)
      );
      assert.deepEqual(
        plain.statements.rows.map((x) => x.said),
        ['default', fixedLines ? 'value' : 'unsaid', 'unsaid', 'unsaid']
      );
    } finally {
      await close();
    }
  }
);

// ── A grade and a revise that send the plan's declarations reordered ────────
// The gate admits a roster, a `wants` list or a melody in another order (it
// compares them as sets and by key). The grade builds the plan again from
// the arguments it is given, and the planner records each as sent, so it
// must be given the plan's own spelling: otherwise the rebuilt plan differs,
// the grade is recorded as `plan_changed` and every later call is told the
// planner changed. The plans here are the real planner's.
const reversed = (xs) => [...xs].reverse();
// A melody whose meter is one group of two or three beats, the grouping
// grammar's own units, drawn by seed among those the envelope holds, and one
// pitched note at a frequency the seed draws.
const groupedMelody = (r) => {
  const beats = pick(
    r,
    [2, 3].filter((b) => b >= P.beats[0] && b <= P.beats[1])
  );
  return JSON.stringify({
    meter: { beats, unit: 4, groups: [beats] },
    bars: 1,
    subdivision: 1,
    notes: [{ pitch_hz: 1 + Math.floor(r() * 1000), ticks: beats }],
  });
};
// A grade verdict the gate records as a receipt, for this draft.
const LEXICON_V1 = LEXICON_MANIFEST.versions.find((x) => x.id === 'v1');
const gradeVerdict = (draft) =>
  _verdictInternals.verdictOf({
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
        pairs_mandated: 0,
        pairs_judged: 0,
        pairs_refused: 0,
        obligations: [{ id: 'floor:draft', layer: 'floor', status: 'answered' }],
        refused_obligations: [],
      },
      final_draft: draft,
      findings: [],
      lexicon: { supplement_id: LEXICON_V1.id, sha256: LEXICON_V1.sha256 },
    },
  });
const reorderedKeys = (v) =>
  Array.isArray(v)
    ? v.map(reorderedKeys)
    : v && typeof v === 'object'
      ? Object.fromEntries(reversed(Object.keys(v)).map((k) => [k, reorderedKeys(v[k])]))
      : v;
test(
  'a grade and a revise that reorder the recorded declarations rebuild the recorded plan and record normally',
  { timeout: 240_000 },
  async () => {
    const { client, close } = await rawClient();
    try {
      // Count measures that hold on every plan (a count is never below zero),
      // their names read from the STATEABLE rows.
      const names = STATEABLE.flatMap((row) => row.wants).filter(
        (k) => !k.endsWith('.*') && !['uses', 'before'].includes(k)
      );
      let done = 0;
      for (let k = 0; done < 2; k++) {
        assert.ok(k < 40, 'no seed in 40 drew a plan the planner builds');
        const r = rng(9100 + k);
        const form = pick(
          r,
          P.forms.filter((f) => P.requires[f].length > 1 || P.roster.length > 1)
        );
        let functions = rosterFor(r, form).split(',');
        if (functions.length < 2)
          functions = [
            ...functions,
            pick(
              r,
              P.roster.filter((f) => !functions.includes(f))
            ),
          ];
        const wants = [...new Set([pick(r, names), pick(r, names), pick(r, names)])].map(
          (n) => `${n}>=0`
        );
        if (wants.length < 2) continue;
        const declared = {
          seed: Math.floor(r() * 1000),
          form,
          lines: pick(
            r,
            P.fillable[form].filter((n) => n <= 24)
          ),
          functions: functions.join(','),
          melody: groupedMelody(r),
          wants,
        };
        const first = await client.callTool({ name: 'lyric_plan', arguments: declared });
        if (first.content.length !== 2) continue;
        const v = JSON.parse(first.content[1].text);
        if (v.exit_code !== 0) continue;
        done++;
        const task = fresh();
        const { seed, wants: w, ...coordinates } = declared;
        recordCreation(
          task,
          'lyric_sweep',
          stated({ seed_from: seed, count: 1, ...coordinates, want: w }),
          { exit_code: 0, accepted_shown: [seed] }
        );
        assert.equal(creationRefusal(task, 'lyric_plan', { ...declared }), null);
        recordCreation(task, 'lyric_plan', { ...declared }, v);
        assert.equal(task.workflow.plan?.sha256, v.plan_sha256, 'the plan records');
        recordCreation(task, 'lyric_screen', { words: [] }, { exit_code: 0 });
        const draft = Array.from({ length: v.plan.total_lines }, (_, i) => `<line ${i + 1}>`);
        // Every declaration the gate compares as a set or by key, sent reordered.
        const respelled = {
          seed,
          form,
          lines: declared.lines,
          functions: reversed(functions).join(','),
          melody: JSON.stringify(reorderedKeys(JSON.parse(declared.melody))),
          wants: reversed(wants),
        };
        // The plan the grade builds: its `plan` call takes the plan fields of
        // the arguments the gate passed on (lyric_tools.js planArgs).
        const rebuilt = async (args) =>
          (
            await planOf(
              client,
              Object.fromEntries(
                PLAN_FIELDS.filter((k) => args[k] != null).map((k) => [k, args[k]])
              )
            )
          ).plan_sha256;
        const grade = { ...respelled, draft };
        assert.equal(creationRefusal(task, 'lyric_grade', grade), null);
        const gradedSha = await rebuilt(grade);
        assert.equal(
          gradedSha,
          v.plan_sha256,
          `${JSON.stringify(respelled)}: the grade rebuilds the plan`
        );
        // The grade's own verdict, as the session records it.
        recordCreation(task, 'lyric_grade', grade, {
          ...gradeVerdict(draft),
          plan_sha256: gradedSha,
        });
        assert.equal(task.workflow.grade_attempt?.cause, undefined);
        assert.equal(task.workflow.grade?.plan_sha256, v.plan_sha256, 'the grade records');
        const revise = { ...respelled, draft };
        assert.equal(creationRefusal(task, 'lyric_revise', revise), null);
        assert.equal(await rebuilt(revise), v.plan_sha256, 'the revise rebuilds the plan');
        recordCreation(task, 'lyric_revise', revise, { exit_code: 3 });
        assert.equal(task.workflow.started?.plan_sha256, v.plan_sha256, 'the revise records');
        // Nothing tells the writer the planner changed.
        assert.equal(creationRefusal(task, 'lyric_grade', { ...grade }), null);
      }
    } finally {
      await close();
    }
  }
);

test(
  'a revise run resent its roster in another order on every call continues through its question',
  { timeout: 240_000 },
  async () => {
    // The real SDK client over the real server: the sweep and the plan send
    // the roster, the wants and the melody one way, and the grade and every
    // revise call send the roster and the wants reversed and the melody's
    // keys reordered (~~and the relation in upper case~~: a new song states
    // no relation since 2026-12-07). The run
    // opens on the plan's spelling; each continuing call is carried on that
    // spelling, not refused as a moved declaration.
    // The declarations name a legacy form: a job saved with its sweep
    // recorded (#902), planned, graded and revised here for real.
    const server = buildServer({ task: { domain: 'lyrics' } });
    const [a, b] = InMemoryTransport.createLinkedPair();
    await server.connect(a);
    let c = null;
    const verdict = (result, what) => {
      assert.notEqual(result.isError, true, `${what}: ${JSON.stringify(result).slice(0, 800)}`);
      const v = result.content
        .map((x) => {
          try {
            return JSON.parse(x.text);
          } catch {
            return null;
          }
        })
        .find((x) => Number.isInteger(x?.exit_code));
      assert.ok(v, `${what}: ${JSON.stringify(result).slice(0, 800)}`);
      return v;
    };
    try {
      const r = rng(9300);
      const form = pick(
        r,
        P.forms.filter((f) => P.requires[f].length > 1)
      );
      const functions = P.requires[form];
      const lines = Math.min(...P.fillable[form]);
      // Two count measures that hold on every plan, their names read from
      // the STATEABLE rows; a melody drawn by a seed of its own, so the
      // draws above and below are unchanged. ~~And a relation~~: a new song
      // states none since 2026-12-07.
      const r2 = rng(9301);
      const names = STATEABLE.flatMap((row) => row.wants).filter(
        (k) => !k.endsWith('.*') && !['uses', 'before'].includes(k)
      );
      const first = pick(r2, names);
      const wants = [
        first,
        pick(
          r2,
          names.filter((n) => n !== first)
        ),
      ].map((n) => `${n}>=0`);
      const melody = groupedMelody(r2);
      const declared = { form, lines, functions: functions.join(','), melody };
      const job = await legacySweep(
        stated({ seed_from: Math.floor(r() * 1000), count: 4, ...declared, want: wants })
      );
      const sweep = verdict(job.result, 'sweep');
      c = await connectConnector({
        task: 'lyrics',
        transport: b,
        session: await legacySnapshot(job.task),
      });
      const seed = sweep.accepted_shown[0];
      verdict(await c.call('lyric_plan', { seed, ...declared, wants }), 'plan');
      const plan = c.snapshot().task.workflow.plan;
      verdict(await c.call('lyric_screen', { words: DRAWABLE.slice(0, 2) }), 'screen');
      // Each line is words drawn by seed from the harness dictionary, each
      // with one reading (a word with more rows has a variant `word(2)`) and
      // one stressed syllable.
      const rows = readFileSync(new URL('../lyric-harness/cmudict.dict', import.meta.url), 'utf8')
        .split('\n')
        .map((row) => row.split(' '));
      const readings = new Map();
      for (const [w] of rows) {
        const base = w.replace(/\(\d+\)$/, '');
        readings.set(base, (readings.get(base) || 0) + 1);
      }
      const words = rows
        .filter(
          ([w, ...ph]) =>
            /^[a-z]+$/.test(w) &&
            readings.get(w) === 1 &&
            ph.filter((x) => /\d/.test(x)).length === 1
        )
        .map(([w]) => w);
      const draft = Array.from({ length: plan.lines }, () =>
        Array.from({ length: 4 }, () => pick(r, words)).join(' ')
      );
      const respelled = {
        seed,
        form,
        lines,
        functions: reversed(functions).join(','),
        melody: JSON.stringify(reorderedKeys(JSON.parse(melody))),
        wants: reversed(wants),
      };
      for (const k of ['functions', 'melody']) assert.notEqual(respelled[k], declared[k], k);
      assert.notDeepEqual(respelled.wants, wants);
      verdict(await c.call('lyric_grade', { ...respelled, draft }), 'grade');
      assert.equal(
        c.snapshot().task.workflow.grade?.plan_sha256,
        plan.sha256,
        'the grade records under the plan'
      );
      let v = verdict(
        await c.call('lyric_revise', {
          ...respelled,
          draft,
          writer: 'interview',
          max_rounds: 2,
          attempts: 1,
          backtrack: 0,
        }),
        'revise'
      );
      assert.equal(v.exit_code, 4, JSON.stringify(v).slice(0, 600));
      const recorded = {
        functions: plan.request.functions.join(','),
        melody: JSON.stringify(plan.request.melody),
        wants: plan.request.wants,
      };
      for (const [k, spelled] of Object.entries(recorded))
        assert.deepEqual(
          c.snapshot().continuation.args[k],
          spelled,
          `the run opens on the spelling the plan recorded: ${k}`
        );
      let answered = 0;
      for (let i = 0; i < 2 && v.exit_code === 4; i++) {
        const rows =
          v.asked.kind === 'propose'
            ? { answer: draft[v.asked.line - 1] }
            : {
                answers: (v.asked.lines || v.asked.members).map((line) => ({
                  line,
                  text: draft[line - 1],
                })),
              };
        const previous = v;
        v = verdict(await c.call('lyric_revise', { ...respelled, ...rows }), `answer ${i + 1}`);
        assert.equal(v.run_revision, previous.run_revision + 1);
        answered++;
      }
      assert.ok(answered > 0, 'an answer continued the run');
    } finally {
      await c?.close();
      await server.close();
    }
  }
);

// ── Every surface, through the real gate ─────────────────────────────────────
// EXECUTABLE is picked by property: the first of the automatic draw's
// settings, in a fixed order, whose every section has a line count and whose
// window (seed 3) the raw engine accepts with its length drawn and with it
// stated. `total` is that length.
const settingKey = (c) => JSON.stringify([c.id, c.variant, c.counts]);
let executable = null;
async function executableSetting() {
  if (executable) return executable;
  const { client, close } = await rawClient();
  try {
    const all = (await automaticFormCandidates({})).sort((x, y) =>
      settingKey(x) < settingKey(y) ? -1 : settingKey(x) > settingKey(y) ? 1 : 0
    );
    for (const contract of all) {
      if (!contract.sections.every((section) => Number.isInteger(section.lines))) continue;
      const selection = catalogSelection({ song_form: contract });
      const total = contract.sections.reduce((n, section) => n + section.lines, 0);
      const accepts = async (args) => {
        const r = await client.callTool({
          name: 'lyric_sweep',
          arguments: { seed_from: 3, count: 1, ...selection, ...args },
        });
        return !r.isError && JSON.parse(r.content[0].text).accepted_shown?.[0] === 3;
      };
      if (
        (await accepts({ draw: ['lines', 'melody'] })) &&
        (await accepts({ lines: total, draw: ['melody'] }))
      )
        return (executable = { selection, total });
    }
  } finally {
    await close();
  }
  assert.fail('no fixed-length setting of the automatic draw plans seed 3');
}
// Independent witnesses for this snapshot include textual roles outside the automatic draw.
const supported = CATALOG_IDS.filter((id) =>
  describeForm(catalog, id).variants.some(({ index, counts: paths }) =>
    [false, true].some((advance) => {
      const counts = Object.fromEntries(
        paths.map(({ path, min, max }) => [path, advance && min !== max ? min + 1 : min])
      );
      const plan = realizeForm(catalog, id, { variant: index, counts });
      return projectSongFormCreation(plan, counts).status === 'ready';
    })
  )
);
test('every catalog name resolves to its own executable settings or a concrete projection refusal', async () => {
  const automatic = new Set((await automaticFormCandidates({})).map((c) => c.id));
  const ready = new Set();
  for (const catalog_form of CATALOG_IDS) {
    const args = { catalog_form, seed_from: CATALOG_IDS.indexOf(catalog_form) };
    try {
      const { contract, candidates } = await _argvInternals.creationSetting(args, true);
      const settings = candidates ?? [contract];
      assert.ok(settings.length, catalog_form);
      for (const c of settings) assert.equal(c.id, catalog_form);
      ready.add(catalog_form);
      automatic.delete(catalog_form);
    } catch (error) {
      assert.ok(error.message.includes('catalog_form ' + catalog_form + ':'), error.message);
      assert.doesNotMatch(error.message, /needs-input/);
    }
  }
  assert.deepEqual([...automatic], []);
  assert.equal(supported.length, 206);
  assert.deepEqual([...ready], supported);
});
const drawSeed = CATALOG_IDS.length;
const sweepSettings = () => automaticFormCandidates({ seed_from: drawSeed });
test('partial named counts stay pinned while the seed orders compatible completions', async () => {
  const options = (await sweepSettings()).filter((c) => Object.keys(c.counts).length > 1);
  const chosen = options.find(({ id, variant, counts }) => {
    const [key] = Object.keys(counts);
    return (
      options.filter((c) => c.id === id && c.variant === variant && c.counts[key] === counts[key])
        .length > 1
    );
  });
  assert.ok(chosen);
  const [pin] = catalogSelection({ song_form: chosen }).catalog_counts;
  const choices = async (seed_from) => {
    const { candidates } = await _argvInternals.creationSetting(
      {
        catalog_form: chosen.id,
        catalog_variant: chosen.variant,
        catalog_counts: [pin],
        seed_from,
      },
      true
    );
    assert.ok(candidates.length > 1);
    for (const c of candidates) {
      assert.equal(c.variant, chosen.variant);
      assert.equal(c.counts[pin.path], pin.count);
    }
    return candidates.map((c) => c.counts);
  };
  const first = await choices(drawSeed);
  assert.deepEqual(await choices(drawSeed), first);
  assert.notDeepEqual(await choices(options.length), first);
  assert.deepEqual(nextCreationCall(fresh(), null, 'lyric_sweep', {}), {
    tool: 'lyric_sweep',
    args: {},
  });
});

let samples;
async function sampledSweeps() {
  if (samples) return samples;
  const { client, close } = await rawClient();
  try {
    const tools = (await client.listTools()).tools;
    const fields = tools.find((t) => t.name === 'lyric_sweep').inputSchema.properties;
    const count = fields.count.maximum;
    const cases = {};
    const seen = new Set();
    for (const c of await sweepSettings()) {
      if (seen.has(c.id)) continue;
      seen.add(c.id);
      const args = { catalog_form: c.id, seed_from: drawSeed, count };
      const { contract, candidates } = await _argvInternals.creationSetting(args, true);
      const category = candidates
        ? Object.keys(c.counts).length
          ? 'repeat'
          : 'variant'
        : contract.sections.every((part) => Number.isInteger(part.lines))
          ? 'fixed'
          : null;
      if (!category || cases[category]) continue;
      const sweep = verdictOf(await client.callTool({ name: 'lyric_sweep', arguments: args }));
      if (!sweep?.accepted_shown?.length) continue;
      cases[category] = { args, total: sweep.catalog_fixed_lines };
      if (cases.fixed && cases.repeat && cases.variant) return (samples = cases);
    }
    assert.fail('no accepted sweep for each catalog population');
  } finally {
    await close();
  }
}

// A saved plan and the current planner disagree about provenance. Keep the
// recorded hash honest, including when group membership itself has changed.
function priorPlan(task, changedGroups = false) {
  const copy = structuredClone(task);
  const { plan, workflow: w } = copy;
  delete plan.result.choices.relations.chosen_from;
  if (changedGroups) {
    const members = plan.result.groups.split(';');
    plan.result.groups = members.map((g) => g.split(',').reverse().join(',')).join(';');
    assert.notEqual(plan.result.groups, task.plan.result.groups);
  }
  plan.sha256 = createHash('sha256').update(JSON.stringify(plan.result)).digest('hex');
  assert.notEqual(plan.sha256, task.plan.sha256);
  w.plan.sha256 = plan.sha256;
  for (const receipt of [w.screen, w.grade]) if (receipt) receipt.plan_sha256 = plan.sha256;
  return copy;
}

async function declaredRebuild(t, recorded, args, later) {
  // Both registrations send these public arguments with session_id to
  // WorkflowSessions.submit. One surface exercises the shared stored proof
  // and carry here. The admission tests below cover both registrations.
  const { send, sessions, taskOf } = await sessionSurface(t, SESSION_SURFACES[0][1]);
  const { seed } = args;
  const drawn = drawBatch({
    words: { n: STATEABLE.length, tag: 'statements/groups-screen', wordList: true },
    lines: {
      n: recorded.workflow.plan.lines,
      tag: 'statements/groups-draft',
      letters: true,
      plain: true,
      readable: true,
    },
  });
  const words = drawn.words.words.map((row) => row.word);
  const draft = drawn.lines.lines.map((row) => row.line);
  let id = await legacySession(sessions, recorded);
  const run = async (name, input, error = false) => {
    const r = await send(name, { session_id: id, ...input });
    assert.equal(
      !!r.tool_error,
      error,
      name + ' ' + r.tool_result?.content[0]?.text?.slice(0, 350)
    );
    id = r.session_id;
    return r;
  };
  await run('lyric_screen', { words });
  const screened = taskOf(id);
  const expected = { kind: 'next_call', by: 'writer', call: { tool: 'lyric_plan', args } };
  const check = (r) => {
    const task = taskOf(id);
    const next = nextCreationCall(task, null, 'lyric_grade');
    assert.equal(next.groupCarry, true);
    const text = formatNextCall(next);
    assert.doesNotMatch(text, /no group_types:/);
    if (r.tool_error) {
      assert.deepEqual(r.outcome, expected);
      assert.ok(r.tool_result.content[0].text.endsWith(text));
    } else {
      const v = verdictOf(r.tool_result);
      assert.deepEqual(v.outcome, expected);
      assert.deepEqual(v.next_call, expected.call);
      assert.ok((v.next || v.report).includes(text));
    }
    assert.equal(creationRefusal(task, next.tool, structuredClone(next.args)), null);
  };
  const grade = { seed, draft };
  await run('lyric_grade', grade);
  const graded = taskOf(id);
  assert.ok(graded.workflow.grade);
  id = await legacySession(sessions, priorPlan(graded));
  check(await run('lyric_revise', { seed }, true));

  id = await legacySession(sessions, priorPlan(screened, true));
  await run('lyric_grade', grade);
  assert.equal(taskOf(id).workflow.grade_attempt.cause, 'plan_changed');
  assert.ok(!nextCreationCall(taskOf(id), null, 'lyric_grade').groupCarry);

  id = await legacySession(sessions, priorPlan(screened));
  const drift = await run('lyric_grade', grade);
  check(drift);
  const hashOnly = priorPlan(screened);
  recordCreation(hashOnly, 'lyric_grade', grade, verdictOf(drift.tool_result));
  assert.ok(!nextCreationCall(hashOnly, null, 'lyric_grade').groupCarry);
  const unpinned = structuredClone(taskOf(id));
  delete unpinned.workflow.plan.group_sweep;
  assert.ok(!nextCreationCall(unpinned, null, 'lyric_grade').groupCarry);
  const matching = await run('lyric_sweep', recorded.workflow.sweeps.at(-1).args);
  check(matching);
  assert.ok(verdictOf(matching.tool_result).accepted_shown.includes(seed));
  const swept = await run('lyric_sweep', later);
  check(swept);
  const missing = structuredClone(taskOf(id));
  missing.workflow.sweeps = missing.workflow.sweeps.slice(-1);
  assert.deepEqual(nextCreationCall(missing, null, 'lyric_grade').dropped, ['group_types']);
  // Retain the original through receipt eviction, even with a conflicting
  // later declaration. The replacement is sampled from the planner's registry.
  const [row] = args.group_types;
  const type = pick(
    rng(seed),
    P.types.filter((name) => name !== P.registry[row.type])
  );
  const conflict = {
    ...later,
    group_types: [{ group: row.group, type: P.registry.indexOf(type) }],
  };
  assert.notDeepEqual(conflict.group_types, args.group_types);
  const conflicting = await run('lyric_sweep', conflict);
  check(conflicting);
  const accepted = verdictOf(conflicting.tool_result);
  assert.ok(accepted.accepted_shown.length);
  const held = structuredClone(taskOf(id));
  for (const _ of CATALOG_IDS) recordCreation(held, 'lyric_sweep', conflict, accepted);
  assert.deepEqual(held.workflow.sweeps.at(-1).args.group_types, conflict.group_types);
  id = await legacySession(sessions, held);
  check(await run('lyric_grade', grade, true));
  const replanned = verdictOf((await run(expected.call.tool, expected.call.args)).tool_result);
  assert.equal(replanned.exit_code, 0);
  assert.deepEqual(taskOf(id).workflow.plan.request, recorded.workflow.plan.request);
  assert.deepEqual(replanned.plan_request.group_types, args.group_types);
  assert.equal(replanned.outcome.call.tool, 'lyric_screen');
}

test('sweep and plan share declarations and preserve the first call that carries them', async (t) => {
  const { lyric_plan: plan, lyric_sweep: sweep } = LYRIC_TOOL_SCHEMAS;
  for (const key of ['title', 'narrative', 'group_types']) assert.equal(sweep[key], plan[key]);
  assert.ok(!('seed' in sweep) && !('seed_from' in plan) && !('relation' in sweep));
  const { fixed } = await sampledSweeps();
  const server = buildServer({ task: { domain: 'lyrics' } });
  const [a, b] = InMemoryTransport.createLinkedPair();
  await server.connect(a);
  const c = await connectConnector({ task: 'lyrics', transport: b });
  try {
    const first = verdictOf(await c.call('lyric_sweep', fixed.args));
    assert.equal(first.exit_code, 0, first.report);
    const args = first.outcome.call.args;
    const original = verdictOf(await c.call('lyric_plan', args));
    assert.equal(original.exit_code, 0, original.report);
    const { atoms, junctions } = original.plan.narrative;
    const groups = original.plan.choices.relations.groups;
    const group = pick(rng(args.seed), groups);
    const words = drawBatch({
      title: { n: PLAN_FIELDS.length, tag: 'statements/title', wordList: true },
    }).title.words;
    const declarations = {
      title: pick(rng(args.seed), words).word,
      narrative: atoms
        .map((row, i) => (i ? `${row.at(-1)}/${junctions[i - 1].at(-1)}` : row.at(-1)))
        .join(','),
      group_types: [{ group: groups.indexOf(group) + 1, type: P.registry.indexOf(group.type) }],
    };
    const late = verdictOf(await c.call('lyric_plan', { ...args, ...declarations }));
    assert.equal(late.exit_code, 0, late.report);
    assert.equal(c.snapshot().task.workflow.plan.sha256, late.plan_sha256);
    await declaredRebuild(
      t,
      c.snapshot().task,
      { ...args, ...declarations },
      {
        ...fixed.args,
        seed_from: first.window.next_seed_from,
      }
    );
    const early = verdictOf(await c.call('lyric_sweep', { ...fixed.args, ...declarations }));
    assert.equal(early.exit_code, 0, early.report);
    const next = early.outcome.call.args;
    assert.ok(early.accepted_shown.includes(next.seed));
    for (const [key, value] of Object.entries(declarations)) {
      assert.deepEqual(next[key], value);
      const task = fresh();
      recordCreation(task, 'lyric_sweep', { ...fixed.args, ...declarations }, early);
      assert.match(
        creationRefusal(task, 'lyric_plan', { ...next, [key]: key === 'group_types' ? [] : '' }),
        /^CREATION_PLAN/
      );
    }
    const restored = { ...next };
    for (const key of Object.keys(declarations)) delete restored[key];
    const result = verdictOf(await c.call('lyric_plan', restored));
    assert.equal(result.exit_code, 0, result.report);
    assert.equal(c.snapshot().task.workflow.plan.sha256, result.plan_sha256);
    for (const key of Object.keys(declarations))
      assert.deepEqual(result.plan_request[key], late.plan_request[key]);
  } finally {
    await c.close();
    await server.close();
  }
});

test('a named draw preserves variants and repeat counts through the SDK plan', async () => {
  const server = buildServer({ task: { domain: 'lyrics' } });
  const [a, b] = InMemoryTransport.createLinkedPair();
  // Damage only the response in transit, before the client records the plan.
  const forward = a.send.bind(a);
  let change;
  a.send = async (message, ...rest) => {
    if (change && message.result?.content) {
      const block = message.result.content.at(-1);
      const v = JSON.parse(block.text);
      delete v.next;
      delete v.outcome;
      v.next_call = {};
      change(v);
      change = null;
      block.text = JSON.stringify(v);
    }
    return forward(message, ...rest);
  };
  await server.connect(a);
  const c = await connectConnector({ task: 'lyrics', transport: b });
  try {
    const { variant, repeat } = await sampledSweeps();
    const automatic = new Set((await sweepSettings()).map((c) => c.id));
    const namedOnly = supported.filter((id) => !automatic.has(id));
    assert.ok(namedOnly.length);
    const named = { args: { ...variant.args, catalog_form: pick(rng(drawSeed), namedOnly) } };
    const admitted = [];
    for (const { args } of [named, variant, repeat]) {
      const sweep = verdictOf(await c.call('lyric_sweep', args));
      assert.equal(sweep.exit_code, 0, sweep.report);
      assert.equal(sweep.catalog_selection.catalog_form, args.catalog_form);
      assert.deepEqual(
        c.snapshot().task.workflow.sweeps.at(-1).args.catalog_counts,
        sweep.catalog_selection.catalog_counts
      );
      const plan = verdictOf(await c.call('lyric_plan', sweep.outcome.call.args));
      admitted.push(sweep.outcome.call.args);
      assert.equal(plan.exit_code, 0, plan.report);
      const lost = structuredClone(plan);
      delete lost.next;
      delete lost.next_call;
      delete lost.outcome;
      const recover = (task) => {
        const result = { content: [{ type: 'text', text: JSON.stringify(lost) }] };
        return verdictOf(
          withSessionOutcome(
            task,
            'lyric_plan',
            withSweepNext(task, 'lyric_plan', result, null),
            null,
            sweep.outcome.call.args
          )
        );
      };
      const task = c.snapshot().task;
      assert.equal(plan.next_call.tool, 'lyric_screen');
      assert.deepEqual(recover(task), plan);
      assert.deepEqual(recover(fresh()).outcome, { kind: 'unknown', by: 'writer', call: null });
      assert.equal(creationRefusal(task, plan.next_call.tool, plan.next_call.args), null);
      assert.deepEqual(
        catalogSelection(plan.request ?? plan.plan.request),
        sweep.catalog_selection
      );
    }
    const selected = pick(rng(drawSeed), admitted);
    const probe = async (mutate) => {
      change = mutate;
      const v = verdictOf(await c.call('lyric_plan', selected));
      assert.equal(change, null);
      return v;
    };
    const recovered = await probe(() => {});
    assert.equal(recovered.outcome.kind, 'next_call');
    assert.equal(recovered.next_call.tool, 'lyric_screen');
    assert.deepEqual(recovered.outcome.call, recovered.next_call);
    assert.equal(c.snapshot().task.workflow.plan.sha256, recovered.plan_sha256);
    for (const damage of [
      (v) => {
        v.plan_request.seed++;
      },
      (v) => {
        v.plan_refusal = { scope: 'request' };
        v.next_call = null;
      },
      (v) => {
        delete v.plan.request.song_form.counts;
      },
    ]) {
      const v = await probe(damage);
      assert.deepEqual(v.outcome, { kind: 'unknown', by: 'writer', call: null });
      assert.equal(v.next_call, undefined);
      assert.equal(v.next, undefined);
      assert.equal(c.snapshot().task.workflow.plan, null);
    }
  } finally {
    await c.close();
    await server.close();
  }
});

const completeArgs = stated({ seed_from: 3, count: 1 });

test(
  'the SDK client refuses a named form with conflicting statements before dispatch, and plans and records a stated one',
  { timeout: 240_000 },
  async () => {
    const server = buildServer({ task: { domain: 'lyrics' } });
    const [a, b] = InMemoryTransport.createLinkedPair();
    await server.connect(a);
    const {
      fixed: { args: sample, total },
    } = await sampledSweeps();
    let dispatched = 0;
    const realCall = Client.prototype.callTool;
    const c = await connectConnector({ task: 'lyrics', transport: b });
    try {
      Client.prototype.callTool = function (...xs) {
        dispatched++;
        return realCall.apply(this, xs);
      };
      await assert.rejects(
        c.call('lyric_sweep', { ...sample, lines: total, draw: ['lines'] }),
        (e) => {
          assert.equal(e.beforeDispatch, true);
          assert.match(
            e.message,
            /^CREATION_STATEMENT: .* NEXT: lyric_sweep\. For lines, keep the value the person gave/s
          );
          return true;
        }
      );
      assert.equal(dispatched, 0, 'nothing was dispatched');
      const mismatch = await c.call('lyric_sweep', {
        ...sample,
        lines: total === DEFAULT_FORM_ROW.min_lines ? total + 1 : DEFAULT_FORM_ROW.min_lines,
      });
      const refused = JSON.parse(mismatch.content[0].text);
      assert.equal(refused.exit_code, 2, refused.report);
      assert.match(refused.report, /lines|length/i);
      assert.equal(c.snapshot().task.workflow.sweeps.length, 0);
      // Both form fields left out: the sweep chooses a catalog setting, which
      // states the form and the sections; a length it fixes is a value. The
      // native statement of the same sweep is on the raw engine above ("the
      // plan result's statements hold the plan's own values").
      const swept = await c.call('lyric_sweep', completeArgs);
      assert.equal(dispatched, 2);
      const seed = JSON.parse(swept.content[0].text).accepted_shown[0];
      const planned = await c.call('lyric_plan', { seed });
      const v = JSON.parse(planned.content[1].text);
      assert.equal(v.exit_code, 0);
      assert.equal(c.snapshot().task.workflow.plan.sha256, v.plan_sha256, 'the plan is recorded');
      const fixed = v.plan.request.song_form.sections.every((x) => Number.isInteger(x.lines));
      assert.deepEqual(
        v.statements.rows.map((x) => x.said),
        ['value', fixed ? 'value' : 'draw', 'value', 'draw']
      );
    } finally {
      Client.prototype.callTool = realCall;
      await c.close();
      await server.close();
    }
  }
);

// RHYME IS SAID PER GROUP. A plan that declares one group's type: the plan's
// own record says which groups were declared. ~~A sweep that drew the rhyme,
// and the statements row that says the same~~: no sweep states or draws a
// rhyme kind for the whole song since 2026-12-07 (owner's ruling, "Remove the
// setting"), so the statements hold no rhyme row; `group_types` stays.
test(
  "a plan with group_types records each group's rhyme as the plan chose it, and its statements hold no rhyme row",
  { timeout: 240_000 },
  async () => {
    // The groups here are the native default form's: a job saved with its
    // legacy-form sweep recorded (#902), planned here for real.
    const sweep = legacyStated({ seed_from: 3, count: 1 });
    assert.equal(sweep.relation, undefined, 'the sweep states no rhyme kind');
    assert.ok(!statementsOfDraw(sweep).includes('relation'), 'the sweep draws no rhyme kind');
    const job = await legacySweep(sweep);
    const server = buildServer({ task: { domain: 'lyrics' } });
    const [a, b] = InMemoryTransport.createLinkedPair();
    await server.connect(a);
    const c = await connectConnector({
      task: 'lyrics',
      transport: b,
      session: await legacySnapshot(job.task),
    });
    try {
      const seed = JSON.parse(job.result.content[0].text).accepted_shown[0];
      const first = JSON.parse((await c.call('lyric_plan', { seed })).content[1].text);
      const groups = first.plan.choices.relations.groups;
      // One group, picked by seed, declared with the type the plan drew for it.
      const start = Math.floor(rng(seed)() * groups.length);
      const order = groups.map((_, i) => (start + i) % groups.length);
      let v = null;
      for (const i of order) {
        const group_types = [{ group: i + 1, type: P.registry.indexOf(groups[i].type) }];
        const res = await c.call('lyric_plan', { seed, group_types });
        if (res.content.length !== 2) continue;
        v = JSON.parse(res.content[1].text);
        if (v.exit_code === 0) break;
        v = null;
      }
      assert.ok(v, 'one group declared by its drawn type plans');
      const own = v.plan.choices.relations.groups;
      const declared = own.filter((g) => g.chosen_from === 'declared').map((g) => g.group);
      assert.ok(declared.length >= 1, 'the plan records a declared group');
      // ~~The statements' rhyme row says 'value' or 'mixed' and lists the
      // declared groups~~: the row is gone; the plan's own record is the one
      // place a declared group is said.
      assert.equal(
        v.statements.rows.some((x) => x.field === 'relation'),
        false
      );
      // The plan with no group_types declared no group, and has no rhyme row either.
      assert.equal(
        groups.some((g) => g.chosen_from === 'declared'),
        false
      );
      assert.equal(
        first.statements.rows.some((x) => x.field === 'relation'),
        false
      );
    } finally {
      await c.close();
      await server.close();
    }
  }
);
const statementsOfDraw = (args) => (Array.isArray(args.draw) ? args.draw : []);

// ~~Through the SDK client and the real planner, a relation the planner
// respells records the plan its NEXT names~~: no plan sends a relation since
// 2026-12-07 (owner's ruling, "Remove the setting"). A job saved before that,
// whose recorded sweep holds a relation (in a spelling the planner once
// respelled), still plans for real: its NEXT names no relation, the planner
// plans it, and the session records the plan.
test(
  'through the SDK client and the real planner, a job saved with a relation on its sweep plans without one and records the plan',
  { timeout: 240_000 },
  async () => {
    // A legacy form: a job saved with its sweep recorded (#902), planned here
    // for real. The relation is written into the recorded sweep as a session
    // saved before the rule holds it; no tool takes one now.
    const r = rng(77);
    const name = pick(r, VOCAB.ns.class);
    let relation = respell(r, `class:${name}`);
    if (relation === `class:${name}`) relation = ` ${relation}`;
    const sweep = stated({ seed_from: 0, count: 2, form: DEFAULT_FORM_ROW.form });
    const job = await legacySweep(sweep);
    const sweeps = job.task.workflow.sweeps;
    sweeps[sweeps.length - 1].args.relation = relation;
    const server = buildServer({ task: { domain: 'lyrics' } });
    const [a, b] = InMemoryTransport.createLinkedPair();
    await server.connect(a);
    const c = await connectConnector({
      task: 'lyrics',
      transport: b,
      session: await legacySnapshot(job.task),
    });
    try {
      const accepted = JSON.parse(job.result.content[0].text).accepted_shown;
      assert.ok(accepted.length, 'the sweep accepted a seed');
      const next = nextCreationCall(c.snapshot().task, null, 'lyric_plan');
      assert.equal(Object.hasOwn(next.args, 'relation'), false, 'NEXT names no relation');
      const planned = await c.call('lyric_plan', next.args);
      const v = JSON.parse(planned.content[1].text);
      assert.equal(v.exit_code, 0);
      assert.equal(v.plan_request.relation ?? null, null, 'the planner records no relation');
      assert.equal(c.snapshot().task.workflow.plan?.sha256, v.plan_sha256, 'the plan is recorded');
    } finally {
      await c.close();
      await server.close();
    }
  }
);

for (const [surfaceName, build] of [
  ['/mcp', (sessions) => buildWorkflowServer({ sessions, compatibility: true })],
  ['/mcp/chatgpt', (sessions) => buildWorkflowServer({ domain: 'lyrics', sessions })],
])
  test(
    `${surfaceName}: a named form uses its fixed length and draws time without a decision`,
    { timeout: 300_000 },
    async (t) => {
      const directory = mkdtempSync(join(tmpdir(), 'statements-'));
      t.after(() => rmSync(directory, { recursive: true, force: true }));
      const sessions = new WorkflowSessions({ store: new JobStore(directory) });
      const server = await build(sessions);
      const client = new Client({ name: 'statements', version: '1' }, { capabilities: {} });
      const [a, b] = InMemoryTransport.createLinkedPair();
      await Promise.all([server.connect(a), client.connect(b)]);
      t.after(async () => {
        await client.close();
        await server.close();
      });
      const send = async (name, args) => {
        const r = await client.callTool({ name, arguments: args });
        const q = r.structuredContent;
        assert.ok(q, JSON.stringify(r).slice(0, 400));
        if (q.status !== 'pending') return q;
        await sessions.wait(q.operation_id);
        return (
          await client.callTool({
            name: 'get_operation',
            arguments: { operation_id: q.operation_id },
          })
        ).structuredContent;
      };
      const open = await send('begin_lyrics', {});
      const {
        fixed: { args, total },
      } = await sampledSweeps();
      const swept = await send('lyric_sweep', { session_id: open.session_id, ...args });
      const sweep = verdictOf(swept.tool_result);
      assert.equal(sweep.outcome.kind, 'next_call', sweep.report);
      assert.equal(sweep.outcome.call.tool, 'lyric_plan');
      assert.notEqual(swept.tool_error, true, JSON.stringify(swept).slice(0, 600));
      assert.ok(sweep.accepted_shown.includes(sweep.outcome.call.args.seed));
      const planned = await send('lyric_plan', {
        session_id: swept.session_id,
        ...sweep.outcome.call.args,
      });
      assert.notEqual(planned.tool_error, true, JSON.stringify(planned).slice(0, 600));
      const short = verdictOf(planned.tool_result);
      assert.equal(Object.hasOwn(short, 'plan'), false, 'the short view');
      // The catalog form states the form and the sections, and fixes the
      // length; the rest is drawn.
      assert.deepEqual(
        short.statements.rows.map((x) => [x.field, x.said]),
        STATEABLE.map((r) => [
          r.field,
          ['form', 'lines', 'functions'].includes(r.field) ? 'value' : 'draw',
        ])
      );
      assert.equal(short.statements.rows.find((x) => x.field === 'lines').value, total);
      assert.equal(short.statements.rows.find((x) => x.field === 'form').value, args.catalog_form);
      const kept = sessions.record(planned.session_id, 'lyrics').session.native.task;
      assert.deepEqual(kept.workflow.sweeps.at(-1).args.draw, ['melody']);
      assert.equal(kept.workflow.plan.sha256, short.plan_sha256, 'the plan is recorded');
    }
  );

test(
  'the website chat preserves explicit named form choices through sweep and plan',
  { timeout: 300_000 },
  async () => {
    const server = buildServer({ task: { domain: 'lyrics' }, kitchen: true });
    const [a, b] = InMemoryTransport.createLinkedPair();
    await server.connect(a);
    const client = new Client({ name: 'chat-statements', version: '1' }, { capabilities: {} });
    await client.connect(b);
    const nativeFetch = globalThis.fetch;
    const reply = (parts) => ({
      ok: true,
      status: 200,
      json: async () => ({
        candidates: [{ content: { parts }, finishReason: 'STOP' }],
        usageMetadata: { promptTokenCount: 10, candidatesTokenCount: 10, thoughtsTokenCount: 0 },
      }),
    });
    const fc = (name, args) => ({ functionCall: { name, args } });
    const responses = (init) =>
      JSON.parse(init.body)
        .contents.at(-1)
        .parts.map((p) => p.functionResponse)
        .filter(Boolean);
    const surface = await buildSurface(client);
    // What the person says: a form, which is a catalog form (#902) picked
    // by property (EXECUTABLE above, which states the sections too), and its
    // length, and a draw for the rest.
    const { selection, total: lines } = await executableSetting();
    const choices = { ...selection, lines, draw: ['melody'] };
    const chosen = [...CATALOG_FIELDS, 'lines'];
    let dispatched = [];
    let seen = [];
    let prompts = [];
    let script = [];
    let step = 0;
    globalThis.fetch = async (_url, init) => {
      const body = JSON.parse(init.body);
      prompts.push(body.systemInstruction?.parts?.[0]?.text ?? '');
      if (step > 0) seen.push(...responses(init).map((x) => x.response));
      return reply(script[step++](seen));
    };
    const turn = (task, userText) =>
      runTurn({
        apiKey: 'offline',
        surface,
        userText,
        limits: { ...LIMITS, maxSteps: 6, maxTurnMs: 240_000, maxTurnUsd: 0 },
        task,
        callTool: (n, args) => {
          dispatched.push([n, structuredClone(args)]);
          return client.callTool({ name: n, arguments: args });
        },
      });
    try {
      script = [
        () => [fc('lyric_sweep', { seed_from: 3, count: 1, ...choices })],
        (got) => [fc('lyric_plan', { seed: got.at(-1).accepted_shown[0], ...selection, lines })],
        () => [{ text: 'done' }],
      ];
      const said = `That form, ${lines} lines, and draw the rest.`;
      const out = await turn(fresh(), said);
      assert.match(prompts[0], /sweep selects a compatible catalog setting/);
      assert.deepEqual(
        dispatched.map(([n]) => n),
        ['lyric_sweep', 'lyric_plan']
      );
      const sweep = dispatched[0][1];
      for (const k of chosen) assert.deepEqual(sweep[k], choices[k], k);
      assert.deepEqual(sweep.draw, choices.draw);
      const recorded = out.task.workflow.sweeps.at(-1).args;
      for (const k of chosen) assert.deepEqual(recorded[k], choices[k], `recorded ${k}`);
      for (const k of ['form', 'functions', 'relation', 'melody'])
        assert.equal(recorded[k], undefined, `nothing filled in for ${k}`);
      const v = seen.at(-1).verdict;
      assert.equal(
        v.plan_request.song_form.id,
        selection.catalog_form,
        'the plan has the form the person chose'
      );
      assert.ok(out.task.workflow.plan?.sha256, 'the plan is recorded');
      // The catalog form states the form and the sections.
      assert.deepEqual(
        v.statements.rows.map((x) => [x.field, x.said]),
        STATEABLE.map((x) => [
          x.field,
          ['form', 'lines', 'functions'].includes(x.field) ? 'value' : 'draw',
        ])
      );
      assert.equal(v.statements.rows.find((x) => x.field === 'lines').value, lines);
    } finally {
      globalThis.fetch = nativeFetch;
      await client.close();
      await server.close();
    }
  }
);

// ── ONE FORM MECHANISM (#902) ───────────────────────────────────────────────
// A new song's form is a catalog form. A new-song sweep that sends the legacy
// `form` is refused before anything runs, on every session surface, and its
// NEXT is the same sweep without it. The raw engine keeps `form`, and a job
// whose recorded sweep holds one keeps planning, grading and revising under it.
// The legacy form is a FORM_ROWS row picked by seed; the rest is drawn.
const legacyForm = (seed) => FORM_ROWS[Math.abs(seed) % FORM_ROWS.length].form;
const legacyCall = (seed) => ({ seed_from: 3, count: 1, ...stated({}), form: legacyForm(seed) });
const formless = ({ form: _legacy, ...rest }) => rest;
// Engine dispatches: a call to the engine carries no session_id, a call to a
// session surface does. Counted where every MCP client sends, so a session's
// own maintained client is counted too.
function countDispatches(t) {
  const realCall = Client.prototype.callTool;
  const sent = [];
  Client.prototype.callTool = function (params, ...rest) {
    if (params?.arguments?.session_id === undefined && params?.name?.startsWith('lyric_'))
      sent.push(params.name);
    return realCall.call(this, params, ...rest);
  };
  t.after(() => {
    Client.prototype.callTool = realCall;
  });
  return sent;
}
async function sessionSurface(t, build) {
  const directory = mkdtempSync(join(tmpdir(), 'creation-form-'));
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  const sessions = new WorkflowSessions({ store: new JobStore(directory) });
  const server = await build(sessions);
  const client = new Client({ name: 'creation-form', version: '1' }, { capabilities: {} });
  const [a, b] = InMemoryTransport.createLinkedPair();
  await Promise.all([server.connect(a), client.connect(b)]);
  t.after(async () => {
    await client.close();
    await server.close();
  });
  const send = async (name, args) => {
    const r = await client.callTool({ name, arguments: args });
    const q = r.structuredContent;
    assert.ok(q, JSON.stringify(r).slice(0, 400));
    if (q.status !== 'pending') return q;
    await sessions.wait(q.operation_id);
    return (
      await client.callTool({ name: 'get_operation', arguments: { operation_id: q.operation_id } })
    ).structuredContent;
  };
  const taskOf = (id) => sessions.record(id, 'lyrics').session.native.task;
  return { sessions, client, send, taskOf };
}
const SESSION_SURFACES = [
  ['/mcp', (sessions) => buildWorkflowServer({ sessions, compatibility: true })],
  ['/mcp/chatgpt', (sessions) => buildWorkflowServer({ domain: 'lyrics', sessions })],
];

test('malformed sweeps identify the refused arguments without dispatching a correction', async (t) => {
  const tool = 'lyric_sweep';
  const fields = LYRIC_TOOL_SCHEMAS[tool];
  const window = { seed_from: drawSeed, count: fields.count.minValue };
  const random = rng(drawSeed);
  const form = pick(random, FORM_ROWS).form;
  const candidates = await sweepSettings();
  const chosen = pick(
    random,
    candidates.filter((c) => Object.keys(c.counts).some((p) => p.includes('.')))
  );
  const { catalog_form, catalog_variant, catalog_counts } = catalogSelection({ song_form: chosen });
  const named = { catalog_form, catalog_variant };
  const { variants } = describeForm(catalog, catalog_form);
  const paths = variants[catalog_variant].counts;
  const entry = pick(
    random,
    catalog_counts.filter((c) => c.path.includes('.'))
  );
  const badPath = [entry.path, entry.path].join('.');
  assert.ok(!paths.some((c) => c.path === badPath));
  const occurrence = entry.path.replace('.', '[].');
  const outside = catalog_counts.reduce((n, c) => n + c.count, fields.count.maxValue);
  const inactive = entry.path.replace('.', '[' + outside + '].');
  const low = fields.catalog_counts.unwrap().element.shape.count.minValue;
  const invalid = pick(
    random,
    candidates.flatMap((c) =>
      describeForm(catalog, c.id)
        .variants[c.variant].counts.filter((b) => b.min > low)
        .map((b) => ({
          catalog_form: c.id,
          catalog_variant: c.variant,
          catalog_counts: [{ path: b.path, count: low }],
        }))
    )
  );
  const unknown = pick(
    random,
    CATALOG_IDS.map((id) => [id, id].join('.')).filter(
      (id) => !CATALOG_IDS.includes(id) && fields.catalog_form.safeParse(id).success
    )
  );
  const field = pick(
    random,
    DRAWABLE.filter((f) => Number.isInteger(fields[f].unwrap()?.minValue))
  );
  const conflict = { [field]: fields[field].unwrap().minValue, draw: [field] };
  const native = Object.keys(fields)
    .filter((key) => key.includes('_'))
    .map((key) => key + '=' + window.count);
  const wants = [tool, tool];
  const duplicate = [entry, entry];
  const duplicates = duplicate.map((_, i) => `catalog_counts[${i}].path`);
  const deferred = pick(
    random,
    catalog.filter((c) => !c.patterns.length)
  ).id;
  const selectorChoices = { catalog_form: CATALOG_IDS };
  const variantChoices = { catalog_variant: variants.map((v) => v.index) };
  const rows = [
    ['legacy', { form }, ['form']],
    ['legacy conflict', { form, ...conflict }, ['form', field, 'draw[0]']],
    ['conflict', conflict, [field, 'draw[0]']],
    ['missing selector for variant', { catalog_variant }, ['catalog_form', 'catalog_variant']],
    [
      'missing selector for counts',
      { catalog_counts: [entry] },
      ['catalog_form', 'catalog_counts'],
    ],
    ['predicate', { want: wants }, wants.map((_, i) => `want[${i}]`)],
    ['selectors', { form, catalog_form }, ['form', 'catalog_form']],

    [
      'duplicate',
      { ...named, catalog_counts: duplicate },
      duplicates,
      { catalog_counts: [{ variant: catalog_variant, counts: paths }] },
    ],
    [
      'duplicate with deferred selector',
      { catalog_form: deferred, catalog_counts: duplicate },
      duplicates,
    ],
    [
      'duplicate with unknown selector',
      { catalog_form: unknown, catalog_counts: duplicate },
      [...duplicates, 'catalog_form'],
      selectorChoices,
    ],
    [
      'duplicate with unknown variant',
      { catalog_form, catalog_variant: variants.length, catalog_counts: duplicate },
      [...duplicates, 'catalog_variant'],
      variantChoices,
    ],
    ['selector', { catalog_form: unknown }, ['catalog_form'], selectorChoices],
    [
      'variant',
      { catalog_form, catalog_variant: variants.length },
      ['catalog_variant'],
      variantChoices,
    ],
    [
      'count',
      invalid,
      ['catalog_counts[0].count'],
      {
        catalog_counts: [
          {
            variant: invalid.catalog_variant,
            counts: describeForm(catalog, invalid.catalog_form).variants[invalid.catalog_variant]
              .counts,
          },
        ],
      },
    ],
    ...[badPath, occurrence, inactive].map((path, i) => {
      const prior = path === inactive ? catalog_counts : [];
      return [
        'path ' + i,
        { ...named, catalog_counts: [...prior, { ...entry, path }] },
        [`catalog_counts[${prior.length}].path`],
        { catalog_counts: [{ variant: catalog_variant, counts: paths }] },
      ];
    }),
    [
      'undeclared',
      { ...named, catalog_counts, want: ['', ...native] },
      native.map((_, i) => `want[${i + 1}]`),
    ],
  ];
  const calls = [];
  const { runVerb } = readerPythonBridge;
  t.mock.method(readerPythonBridge, 'runVerb', (argv, options) => {
    calls.push(argv.some((s) => s.startsWith('--catalog-check=')));
    return runVerb(argv, options);
  });
  const { client, close } = await rawClient();
  t.after(close);
  for (const [surface, build] of [['raw'], ...SESSION_SURFACES]) {
    const host = build && (await sessionSurface(t, build));
    const quoted = new Set();
    const keys = new Set(Object.keys(fields));
    for (const [label, partial, expected, alternatives] of rows) {
      if (!host && partial.form && !partial.catalog_form) continue;
      await t.test(surface + ' ' + label, async () => {
        const args = { ...window, ...partial };
        calls.length = 0;
        const receipt =
          host &&
          (await host.send(tool, {
            session_id: (await host.send('begin_lyrics', {})).session_id,
            ...args,
          }));
        const result = host
          ? receipt.tool_result
          : await client.callTool({ name: tool, arguments: args });
        const fromHarness = partial.want?.includes(native[0]);
        assert.deepEqual(calls, fromHarness ? [true] : []);
        if (host)
          assert.equal(
            host.sessions.record(receipt.session_id, 'lyrics').session.sweep_check,
            undefined
          );
        const data = fromHarness ? verdictOf(result) : JSON.parse(result.content.at(-1).text);
        if (fromHarness) assert.equal(data.sweep_outcome, 'arguments refused');
        else assert.equal(result.isError, true);
        assert.equal(data.tool, tool);
        assert.deepEqual(data.outcome, {
          kind: 'decision',
          by: 'writer',
          ...(partial.draw ? { conflict: partial.draw } : {}),
        });
        if (host && !fromHarness) {
          if (partial.draw && partial.form === undefined) {
            assert.deepEqual(receipt.outcome, {
              kind: 'next_call',
              by: 'writer',
              call: {
                tool,
                args: { ...args, draw: args.draw.filter((field) => !partial.draw.includes(field)) },
              },
              conflict: partial.draw,
            });
          } else {
            const released = receipt.released_fields;
            assert.ok(released?.length);
            assert.ok(released.every((key) => Object.hasOwn(args, key)));
            if (partial.form !== undefined) assert.deepEqual(released, ['form']);
            else assert.ok(expected.some((path) => released.includes(path.split(/[[.]/, 1)[0])));
            assert.deepEqual(receipt.outcome, {
              kind: 'next_call',
              by: 'writer',
              call: {
                tool,
                args: Object.fromEntries(
                  Object.entries(args).filter(([key]) => !released.includes(key))
                ),
              },
            });
          }
        }
        assert.equal(data.next_call, undefined);
        assert.deepEqual(data.refused.map((r) => r.path).sort(), [...expected].sort());
        for (const row of data.refused) assert.ok(row.reason);
        if (fromHarness) assert.equal(data.refused[0].reason, data.refusal);
        else assert.ok(result.content[0].text.includes(data.refused[0].reason));
        if (partial.catalog_counts === duplicate && expected.length > duplicates.length)
          assert.notEqual(data.refused.at(-1).reason, data.refused[0].reason);
        if (alternatives) assert.deepEqual(data.alternatives, alternatives);
        else assert.equal(Object.hasOwn(data, 'alternatives'), false);
        const block = fromHarness ? data.report : result.content[0].text;
        const sentence = block.slice(block.indexOf('NEXT: ')).trimEnd();
        noSuggestedValue(sentence);
        let start;
        if (host && (partial.form || partial.draw)) {
          start = 'NEXT: ' + (partial.form ? legacyInstruction : 'lyric_sweep.');
          if (partial.draw) start += ' ' + keepGiven(field);
        } else {
          start =
            !partial.catalog_form && CATALOG_FIELDS.some((key) => Object.hasOwn(partial, key))
              ? 'NEXT: lyric_sweep. `catalog_variant` and `catalog_counts` are settings of a named form. If the person named a form, send it in `catalog_form`. If the person named none, leave out all three; the program draws them from the catalog by seed.'
              : 'NEXT: lyric_sweep. For each field under `refused`, send what the person gave, once, spelled as its reason and `alternatives` allow. Leave out a refused field the person did not give; the program draws what is left from the catalog by seed.';
        }
        assert.equal(sentence, start + ' ' + keepOthers);
        for (const [, name] of sentence.matchAll(/`([^`]+)`/g)) quoted.add(name);
        for (const key of Object.keys(data)) keys.add(key);
      });
    }
    for (const name of quoted) assert.ok(keys.has(name), name);
  }
});

test('the first sweep covers source alternatives, supplied counts and unresolved occurrences', async () => {
  const { createHash } = await import('node:crypto');
  const digest = createHash('sha256').update(JSON.stringify(catalog)).digest('hex');
  const positions = catalog.flatMap(({ patterns }, row) =>
    (patterns.length ? [...patterns.keys()] : [null]).map((variant) => [row, variant])
  );
  const inspect = async (id, counts = {}, variant) => {
    const args =
      id === undefined
        ? {}
        : {
            catalog_form: id,
            catalog_variant: variant,
            catalog_counts: Object.entries(counts).map(([path, count]) => ({ path, count })),
          };
    const result = await catalogPopulation(args);
    assert.equal(result.digest, digest);
    const expected = positions.filter(
      ([r, v]) =>
        (id === undefined || catalog[r].id === id) && (variant === undefined || variant === v)
    );
    assert.deepEqual(
      result.settings.map((s) => [s.row, s.variant]),
      expected
    );
    for (const entry of result.settings) {
      const realize = () =>
        realizeForm(catalog, catalog[entry.row].id, { variant: entry.variant, counts });
      if (entry.status === 'invalid') {
        assert.throws(realize, { name: 'TypeError', message: entry.reason });
        continue;
      }
      const p = projectSongFormCreation(realize(), counts);
      if (p.status === 'needs-input') {
        assert.equal(entry.status, 'unresolved');
        assert.deepEqual(entry.needs, p.needs);
      } else if (p.status !== 'ready') {
        assert.equal(entry.status, p.status);
        if (p.status === 'unsupported') assert.deepEqual(entry.reasons, p.reasons);
      } else if (id === undefined && p.contract.sections.some((s) => s.textualFunction))
        assert.equal(entry.status, 'ineligible');
      else {
        assert.equal(entry.status, 'fixed');
        assert.deepEqual(entry.contract, p.contract);
      }
    }
    return result.settings;
  };
  await inspect();
  const nodes = (tree) => tree.flatMap((n) => [n, ...nodes(n.children)]);
  const mixed = new Set();
  let fixedOccurrence = false;
  let waitingParent = false;
  for (const { id } of catalog) {
    await inspect(id);
    const { variants } = describeForm(catalog, id);
    for (const { index, counts: bounds } of variants) {
      if (!bounds.length) continue;
      if (variants.length > 1)
        for (const { path, min } of bounds) {
          const siblings = await inspect(id, { [path]: min });
          if (siblings.some((s) => s.status === 'invalid'))
            for (const s of siblings) mixed.add(s.status);
        }
      const counts = Object.fromEntries(bounds.map((b) => [b.path, b.min]));
      const { tree } = realizeForm(catalog, id, { variant: index, counts });
      for (const { path, address } of nodes(tree)) {
        const bound = bounds.find((b) => b.path === path);
        if (!bound || !address.includes('].')) continue;
        delete counts[path];
        counts[address.replace(/\[\d+\]$/, '')] = bound.min;
      }
      const [entry] = await inspect(id, counts, index);
      for (const key of Object.keys(counts).filter((k) => k.includes('['))) {
        if (entry.status === 'fixed') fixedOccurrence = true;
        const [part] = await inspect(id, { [key]: counts[key] }, index);
        if (part.needs?.some((n) => key.startsWith(n.occurrencePath + '['))) waitingParent = true;
      }
    }
  }
  assert.ok(mixed.has('fixed') && mixed.has('unresolved'));
  assert.ok(fixedOccurrence && waitingParent);
  for (const form of P.forms) {
    assert.equal(creationRefusal(fresh(), 'lyric_sweep', { form }), CREATION_FORM);
    assert.deepEqual((await catalogPopulation({ form })).settings, []);
  }
});

test('a fixed clash is private and the refused sweep keeps its real window', async (t) => {
  const { fixed } = await sampledSweeps();
  const { lines, count } = LYRIC_TOOL_SCHEMAS.lyric_sweep;
  const other = [lines.unwrap().minValue, lines.unwrap().maxValue].find(
    (n) => Number.isInteger(n) && n !== fixed.total
  );
  assert.ok(Number.isInteger(other));
  const args = { ...fixed.args, lines: other, count: count.minValue };
  for (const [, build] of SESSION_SURFACES) {
    const { send, sessions } = await sessionSurface(t, build);
    const { session_id } = await send('begin_lyrics', {});
    const operation = await send('lyric_sweep', { session_id, ...args });
    const result = verdictOf(operation.tool_result);
    assert.equal(result.sweep_outcome, 'planner refused every seed');
    assert.equal(result.window.seed_from, args.seed_from);
    assert.deepEqual(result.accepted_shown, []);
    assert.doesNotMatch(JSON.stringify(operation), /sweep_check/);
    const saved = sessions.record(operation.session_id, 'lyrics').session.sweep_check;
    assert.deepEqual(saved.original, args);
    assert.equal(saved.incompatible, true);
    assert.ok(saved.coverage.length);
    assert.ok(saved.coverage.every((s) => s.status === 'fixed' && s.reason));
  }
});

test('the raw and session sweep schemas refuse a song relation before dispatch', async (t) => {
  const probe = async (client, session) => {
    const { inputSchema } = (await client.listTools()).tools.find(
      (tool) => tool.name === 'lyric_sweep'
    );
    assert.equal(Object.hasOwn(inputSchema.properties, 'relation'), false);
    const args = { ...session, seed_from: drawSeed, count: inputSchema.properties.count.minimum };
    assert.ok(Number.isInteger(args.count));
    assert.equal(creationRefusal(fresh(), 'lyric_sweep', args), null);
    const relation = VALUE.relation(rng(drawSeed));
    const refused = await client.callTool({
      name: 'lyric_sweep',
      arguments: { ...args, relation },
    });
    assert.equal(refused.isError, true);
    assert.match(refused.content[0].text, /Unknown argument\(s\) for lyric_sweep: relation\./);
  };
  const { client, close } = await rawClient();
  t.after(close);
  await probe(client, {});
  for (const [, build] of SESSION_SURFACES) {
    const { client, send } = await sessionSurface(t, build);
    const { session_id } = await send('begin_lyrics', {});
    await probe(client, { session_id });
  }
});

for (const [surfaceName, build] of SESSION_SURFACES)
  test(
    `${surfaceName}: a new-song sweep that sends \`form\` is refused and nothing runs; the same sweep without it is admitted and runs`,
    { timeout: 300_000 },
    async (t) => {
      const sent = countDispatches(t);
      const { send, taskOf } = await sessionSurface(t, build);
      let id = (await send('begin_lyrics', {})).session_id;
      for (const seed of FORM_ROWS.keys()) {
        const before = structuredClone(taskOf(id));
        const args = legacyCall(seed);
        const refused = await send('lyric_sweep', { session_id: id, ...args });
        assert.equal(refused.tool_error, true);
        assert.equal(refused.tool_result.content[0].text, CREATION_FORM + CREATION_FORM_NEXT);
        assert.deepEqual(refused.outcome, {
          kind: 'next_call',
          by: 'writer',
          call: { tool: 'lyric_sweep', args: formless(args) },
        });
        assert.deepEqual(sent, [], 'nothing reached the engine');
        assert.deepEqual(taskOf(refused.session_id), before, 'nothing was recorded');
        id = refused.session_id;
      }
      // Followed: the same sweep without `form`. The sweep chooses a catalog
      // setting, and the session records it.
      const args = formless(legacyCall(0));
      const swept = await send('lyric_sweep', { session_id: id, ...args });
      assert.notEqual(swept.tool_error, true, JSON.stringify(swept).slice(0, 600));
      assert.deepEqual(sent, ['lyric_sweep']);
      const recorded = taskOf(swept.session_id).workflow.sweeps.at(-1).args;
      assert.equal(recorded.form, undefined);
      assert.ok(CATALOG_IDS.includes(recorded.catalog_form), JSON.stringify(recorded));
    }
  );

test('the SDK client refuses a new-song sweep that sends `form` before dispatch, and dispatches it without', async (t) => {
  const sent = countDispatches(t);
  const server = buildServer({ task: { domain: 'lyrics' } });
  const [a, b] = InMemoryTransport.createLinkedPair();
  await server.connect(a);
  const c = await connectConnector({ task: 'lyrics', transport: b });
  t.after(async () => {
    await c.close();
    await server.close();
  });
  // A catalog form beside it, or a field both valued and drawn: the legacy
  // `form` is refused first, and NEXT names what else to fix.
  const args = legacyCall(1);
  for (const [extra, next] of [
    [{}, CREATION_FORM_NEXT],
    [{ catalog_form: catalogForm(1) }, CREATION_FORM_NEXT],
    [
      { lines: DEFAULT_FORM_ROW.min_lines },
      ` NEXT: ${legacyInstruction} ${keepGiven('lines')} ${keepOthers}`,
    ],
  ])
    await assert.rejects(c.call('lyric_sweep', { ...args, ...extra }), (e) => {
      assert.equal(e.beforeDispatch, true);
      assert.equal(e.message, CREATION_FORM + next);
      noSuggestedValue(e.message);
      return true;
    });
  assert.deepEqual(sent, [], 'nothing was dispatched');
  assert.equal(c.snapshot().task.workflow?.sweeps?.length ?? 0, 0, 'nothing was recorded');
  const swept = await c.call('lyric_sweep', formless(args));
  assert.notEqual(swept.isError, true);
  assert.deepEqual(sent, ['lyric_sweep']);
});

test(
  'the website chat: a sweep that sends `form` is refused and nothing runs; the model reads NEXT and the same sweep without it runs',
  { timeout: 300_000 },
  async () => {
    const server = buildServer({ task: { domain: 'lyrics' }, kitchen: true });
    const [a, b] = InMemoryTransport.createLinkedPair();
    await server.connect(a);
    const client = new Client({ name: 'chat-creation-form', version: '1' }, { capabilities: {} });
    await client.connect(b);
    const nativeFetch = globalThis.fetch;
    const reply = (parts) => ({
      ok: true,
      status: 200,
      json: async () => ({
        candidates: [{ content: { parts }, finishReason: 'STOP' }],
        usageMetadata: { promptTokenCount: 10, candidatesTokenCount: 10, thoughtsTokenCount: 0 },
      }),
    });
    const fc = (name, args) => ({ functionCall: { name, args } });
    const responses = (init) =>
      JSON.parse(init.body)
        .contents.at(-1)
        .parts.map((p) => p.functionResponse)
        .filter(Boolean)
        .map((x) => x.response);
    const surface = await buildSurface(client);
    const args = legacyCall(2);
    const dispatched = [];
    const seen = [];
    let prompt = '';
    let step = 0;
    globalThis.fetch = async (_url, init) => {
      const body = JSON.parse(init.body);
      if (step === 0) prompt = body.systemInstruction?.parts?.[0]?.text ?? '';
      else seen.push(...responses(init));
      step++;
      if (step === 1) return reply([fc('lyric_sweep', args)]);
      // The model follows the NEXT it read: the same sweep without `form`.
      if (step === 2) return reply([fc('lyric_sweep', formless(args))]);
      return reply([{ text: 'done' }]);
    };
    try {
      const out = await runTurn({
        apiKey: 'offline',
        surface,
        userText: 'A new song.',
        limits: { ...LIMITS, maxSteps: 6, maxTurnMs: 240_000, maxTurnUsd: 0 },
        task: fresh(),
        callTool: (n, x) => {
          dispatched.push([n, structuredClone(x)]);
          return client.callTool({ name: n, arguments: x });
        },
      });
      assert.ok(prompt.includes('A new-song session refuses `form` on lyric_sweep'), 'the rule');
      assert.equal(seen[0].error, CREATION_FORM + CREATION_FORM_NEXT);
      assert.equal(out.calls[0].not_run, true);
      assert.equal(out.calls[0].error, CREATION_FORM);
      assert.deepEqual(dispatched, [['lyric_sweep', formless(args)]], 'only the follow-up ran');
      assert.equal(out.task.workflow.sweeps.length, 1);
      assert.equal(out.task.workflow.sweeps[0].args.form, undefined);
    } finally {
      globalThis.fetch = nativeFetch;
      await client.close();
      await server.close();
    }
  }
);

// Schema and runtime together: each session surface describes `form` as the
// refused legacy field and refuses it; the raw engine publishes the same
// boundary and keeps accepting it, and plans the native default with neither
// form field.
test(
  'schema and runtime agree on `form`: refused on a new song by every session surface, accepted by the raw engine',
  { timeout: 300_000 },
  async (t) => {
    const published = (tools, instructions) => {
      const sweep = tools.find((x) => x.name === 'lyric_sweep');
      assert.match(
        sweep.inputSchema.properties.form.description,
        /^Legacy native form, for raw, low-level callers and songs planned before\. A new-song session refuses it on lyric_sweep \(CREATION_FORM\)/
      );
      assert.ok(sweep.description.includes('A new-song session refuses `form` (CREATION_FORM)'));
      assert.ok(
        sweep.description.includes(
          'Name a form with catalog_form, or omit catalog_form and form to select an executable setting from the catalog automatically. In either case the sweep keeps what the person gave, derives fixed choices and draws the rest by seed, including variants and repeat counts.'
        )
      );
      for (const name of ['lyric_sweep', 'lyric_plan', 'lyric_grade', 'lyric_revise']) {
        const fields = tools.find((tool) => tool.name === name).inputSchema.properties;
        assert.equal(
          fields.catalog_variant.description,
          "Zero-based alternative. Send it only when the person gave it. Otherwise the sweep uses the form's fixed choice or draws one from the catalog by seed. A session keeps what the sweep selected. On a raw call, send any selection the sweep returns on the calls that follow, except lyric_revise with recover_only: true, which takes no selection."
        );
        assert.equal(
          fields.catalog_counts.description,
          "Repeat counts by template path or parent occurrence. Send them only when the person gave them. Otherwise the sweep uses the form's fixed counts and draws the rest by seed. A session keeps what the sweep selected. On a raw call, send any selection the sweep returns on the calls that follow, except lyric_revise with recover_only: true, which takes no selection."
        );
      }
      assert.ok(instructions.includes('A new-song session refuses `form` on lyric_sweep'));
    };
    for (const [surfaceName, build] of SESSION_SURFACES) {
      const { client, send } = await sessionSurface(t, build);
      published((await client.listTools()).tools, client.getInstructions());
      const open = await send('begin_lyrics', {});
      const refused = await send('lyric_sweep', { session_id: open.session_id, ...legacyCall(3) });
      assert.ok(refused.tool_result.content[0].text.startsWith(`${CREATION_FORM} `), surfaceName);
    }
    const { client, close } = await rawClient();
    t.after(close);
    published((await client.listTools()).tools, client.getInstructions());
    // The raw engine: `form` is accepted and planned.
    for (const seed of FORM_ROWS.keys()) {
      const r = await client.callTool({
        name: 'lyric_sweep',
        arguments: legacyStated({ seed_from: 31, count: 1, lines: 12, form: legacyForm(seed) }),
      });
      assert.notEqual(r.isError, true, JSON.stringify(r).slice(0, 600));
      assert.ok(!r.content[0].text.includes('CREATION_FORM'));
      assert.doesNotMatch(JSON.stringify(r), /sweep_check/);
      const v = JSON.parse(r.content[0].text);
      assert.equal(v.exit_code, 0, v.report);
      const plan = await planOf(client, {
        seed: v.accepted_shown[0],
        form: legacyForm(seed),
        lines: 12,
      });
      assert.equal(plan.plan_request.form, legacyForm(seed));
    }
    // ~~A raw seeded plan with neither form field plans the native default.~~
    // It plans a catalog shape its seed draws (owner's ruling, 2026-12-07:
    // "Yes if one is not named pick with a seed").
    // The plan's own request records what was sent, no shape, and the
    // contract the seed drew sits beside the draw (2026-12-08); the verdict's
    // `plan_request` carries that contract forward as the plan's catalog
    // selection, so the next call names the drawn shape.
    const plain = await planOf(client, { seed: 31 });
    assert.equal(typeof plain.plan_request.song_form?.id, 'string');
    assert.equal(plain.plan.choices.drawn_shape.id, plain.plan_request.song_form.id);
    assert.equal(plain.plan.request.song_form, undefined);
    assert.deepEqual(plain.plan.choices.drawn_shape.contract, plain.plan_request.song_form);
  }
);

// A job saved before #902: its recorded sweep holds a legacy form. The session
// plans, grades and revises under it for real. A selector that names another
// form, or a catalog form, is refused, and the record stays as it was; so is
// a new legacy sweep.
test(
  'a saved legacy job plans, grades and revises under its form; a conflicting selector is refused and never overwrites the record',
  { timeout: 600_000 },
  async (t) => {
    const { sessions, send, taskOf } = await sessionSurface(t, SESSION_SURFACES[0][1]);
    const form = legacyForm(0);
    const other = FORM_ROWS.map((r) => r.form).find((f) => f !== form);
    const job = await legacySweep(legacyStated({ seed_from: 3, count: 1, lines: 12, form }));
    assert.equal(job.verdict.exit_code, 0, job.verdict.report);
    const seed = job.verdict.accepted_shown[0];
    let id = await legacySession(sessions, job.task);
    const refusedWith = async (name, args, code, field = null) => {
      const before = structuredClone(taskOf(id));
      const r = await send(name, { session_id: id, ...args });
      assert.equal(r.tool_error, true, `${name} ${JSON.stringify(args)}`);
      assert.ok(
        r.tool_result.content[0].text.startsWith(`${code}: `),
        r.tool_result.content[0].text
      );
      assert.deepEqual(taskOf(r.session_id), before, `${name}: the record stays as it was`);
      if (field) assert.ok(r.tool_result.content[0].text.includes(`this call differs in ${field}`));
      id = r.session_id;
    };
    const ran = async (name, args) => {
      const r = await send(name, { session_id: id, ...args });
      assert.notEqual(r.tool_error, true, `${name}: ${JSON.stringify(r).slice(0, 800)}`);
      id = r.session_id;
      return verdictOf(r.tool_result);
    };
    // A new sweep in this job sends no legacy form.
    await refusedWith(
      'lyric_sweep',
      legacyStated({ seed_from: 3, count: 1, lines: 12, form }),
      'CREATION_FORM'
    );
    // The plan: the recorded form, restored when the call names none.
    for (const selector of [{ form: other }, { catalog_form: catalogForm(seed) }])
      await refusedWith(
        'lyric_plan',
        { seed, lines: 12, ...selector },
        'CREATION_PLAN',
        Object.keys(selector)[0]
      );
    const plan = await ran('lyric_plan', { seed, lines: 12 });
    assert.equal(plan.exit_code, 0, JSON.stringify(plan).slice(0, 800));
    assert.equal(plan.plan_request.form, form);
    assert.equal(plan.plan_request.song_form, undefined);
    assert.equal(taskOf(id).workflow.plan.sha256, plan.plan_sha256);
    // The screened words and the draft are drawn by seed from the song
    // collection (the owner's rule, 1 Dec 2026: no typed writing in tests):
    // two last words of sung lines, and one sung line per planned line, of 4
    // to 8 words, every word in the dictionary.
    const drawn = drawBatch({
      words: { n: 2, tag: 'statements/legacy-screen', wordList: true },
      lines: {
        n: plan.plan_lines,
        tag: 'statements/legacy-draft',
        words: '4-8',
        letters: true,
        plain: true,
        readable: true,
      },
    });
    const said = `corpus draw seed ${drawn.lines.seed}, tags statements/legacy-screen and statements/legacy-draft`;
    console.log(
      `${said}: screened ${JSON.stringify(drawn.words.words.map((d) => d.word))}, ` +
        `draft ${JSON.stringify(drawn.lines.lines.map((d) => d.line))}`
    );
    await ran('lyric_screen', { words: drawn.words.words.map((d) => d.word) });
    // The grade, under the recorded plan; another selector is refused.
    const draft = drawn.lines.lines.map((d) => d.line);
    assert.equal(draft.length, plan.plan_lines, said);
    for (const selector of [{ form: other }, { catalog_form: catalogForm(seed) }])
      await refusedWith('lyric_grade', { seed, draft, ...selector }, 'CREATION_PLAN');
    const graded = await ran('lyric_grade', { seed, draft });
    assert.ok(Number.isInteger(graded.exit_code), JSON.stringify(graded).slice(0, 800));
    assert.equal(taskOf(id).workflow.grade.plan_sha256, plan.plan_sha256);
    // The revision, under the same plan, with the graded draft from the record.
    for (const selector of [{ form: other }, { catalog_form: catalogForm(seed) }])
      await refusedWith('lyric_revise', { seed, ...selector }, 'CREATION_PLAN');
    const revised = await ran('lyric_revise', { seed, max_rounds: 1, attempts: 0, backtrack: 0 });
    assert.ok(Number.isInteger(revised.exit_code), JSON.stringify(revised).slice(0, 800));
    assert.equal(taskOf(id).workflow.plan.sha256, plan.plan_sha256, 'still the same plan');
    assert.equal(taskOf(id).workflow.sweeps.length, 1, 'still the one recorded sweep');
    assert.equal(taskOf(id).workflow.sweeps[0].args.form, form);
  }
);

test('the instructions say what a section said in one row of the brief is', async () => {
  // 2026-11-30 (the owner's answer of 29 Nov; Refs #913). A section the same
  // as an earlier one of its name, its bracket and every row under it, is one
  // row of the plan's brief that names that section (the planner's
  // RepeatedSectionSaidOnce and EachSectionReadsBackWhole tests prove the
  // rows). A caller told that every section of the brief sits under its own
  // bracket header would miss the sections said that way.
  for (const kitchen of [false, true]) {
    const text = lyricInstructions({ kitchen });
    const at = text.indexOf("lyric_plan's first block");
    assert.ok(at >= 0, 'the instructions describe the plan result');
    const said = text.slice(at, text.indexOf('. For ', at) + 1);
    assert.match(
      said,
      /a section the same as an earlier one of its name, bracket and every row, is one row that names that section/,
      said
    );
    // AMENDED 2026-11-30 (the owner's ruling on #913): a later section's
    // bracket that is the first of its name's is named in its own row, and
    // the first section of a name can say every later one has its rows.
    assert.match(
      said,
      /a later section whose bracket is the first of its name's says so in its own row instead of printing it/,
      said
    );
    assert.match(
      said,
      /a later section that prints none of the rows the first of its name says every later one has, has those rows/,
      said
    );
  }
  const { client, close } = await rawClient();
  const plan = (await client.listTools()).tools.find((t) => t.name === 'lyric_plan').description;
  await close();
  assert.match(
    plan,
    /A row that names an earlier section stands for that section's bracket header and every row under it/
  );
  // AMENDED 2026-11-30 (the owner's ruling on #913).
  for (const sentence of [
    /A section's own row that names only the bracket, or the bracket and score label, of the first section of its name stands for those, and its own rows follow it/,
    /Where the first section of a name says every later one has its rows, a later one that prints none of them has those rows/,
    /In the report, a row that names sections the same as another stands for that one's row, for each of them/,
  ])
    assert.match(plan, sentence);
});

groupedTests.complete();
