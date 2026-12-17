// Exercise the same queued MCP session and native Python processes a creation
// client uses. Only waiting for the operation is in-process.
import assert from 'node:assert/strict';
import { describeForm } from '../src/song-forms.mjs';
import { mkdtemp, readFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { gradeObservations } from '../src/song-form-grade.mjs';
import { CREATION_LIMITS, projectSongFormCreation } from '../src/song-form-creation.mjs';
import { realizeForm } from '../src/song-forms.mjs';
import nativeTest from 'node:test';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js';
import { JobStore } from './job_store.js';
import { WorkflowSessions, verdictOf } from './workflow_sessions.js';
import { buildWorkflowServer } from './workflow_tools.js';
import { legacySession, legacySweep } from './statement_fixture.mjs';
import groupRegistry from '../scripts/ci_node_test_groups.js';
import { formWords } from './form_words_fixture.mjs';
import { automaticFormCandidates } from './lyric_form.js';
import { catalogSelection, DRAWABLE } from './lyric_workflow.js';
import { anyReadingShares, dictionaryReadings, drawBatch, drawLines } from './corpus_lines.mjs';
import { execFileSync } from 'node:child_process';

// CI runs this file as four processes, one per group named for it in
// scripts/ci_node_test_groups.json; a plain `node --test` of the file still
// runs every test. A test added here, renamed or removed must be changed in
// that list too, in the same place: the file refuses to load otherwise.
const groupedTests = groupRegistry.createRegistrar(
  nativeTest,
  'mcp/test_catalog_form_creation.mjs'
);
const test = groupedTests.test;

async function sessionHost(t) {
  const directory = await mkdtemp(join(tmpdir(), 'creation-catalog-'));
  let client, server, sessions, sessionId;
  async function disconnect() {
    if (client) await client.close();
    if (server) await server.close();
  }
  async function reconnect() {
    await disconnect();
    sessions = new WorkflowSessions({ store: new JobStore(directory) });
    server = await buildWorkflowServer({ domain: 'lyrics', sessions });
    const [a, b] = InMemoryTransport.createLinkedPair();
    client = new Client({ name: 'seeded-catalog-creation', version: '1' });
    await server.connect(a);
    await client.connect(b);
  }
  await reconnect();
  t.after(async () => {
    await disconnect();
    await rm(directory, { recursive: true, force: true });
  });
  const call = async (name, args) => {
    const result = await client.callTool({ name, arguments: args });
    assert.ok(!result.isError, JSON.stringify(result.content));
    assert.ok(result.structuredContent);
    return result.structuredContent;
  };
  const read = (id, detail) =>
    call('get_operation', { operation_id: id, ...(detail && { detail }) });
  return {
    reconnect,
    read,
    call,
    tools: () => client.listTools(),
    async begin(phase = 'create') {
      sessionId = (await call('begin_lyrics', { phase })).session_id;
      assert.ok(sessionId);
    },
    // A job saved before #902, its task written as a session (legacySession).
    async adopt(task) {
      sessionId = await legacySession(sessions, task);
    },
    async run(name, args) {
      const predecessor = sessionId;
      const queued = await call(name, { session_id: predecessor, ...args });
      await sessions.wait(queued.operation_id);
      const result = await read(queued.operation_id);
      assert.equal(result.status, 'completed', JSON.stringify(result));
      sessionId = result.session_id;
      return { ...result, predecessor };
    },
  };
}

// ~~These drafts are written for the coarse rhyme class, so the tests state
// it (`relation: 'class:RHYME'`)~~. A new song states no one rhyme kind for
// the whole song (owner's ruling, 2026-12-07, "Remove the setting"): each
// catalog rhyme group gets a drawn end-rhyme kind (#902), and the sweep,
// plan, grade and seeded revise below send none. A screen still asks the
// pair question of a relation, and an edit-phase check still judges a
// pasted song under one.

// The song words these drafts set beside their number words, drawn by seed
// from the song collection (the owner's rule, 1 Dec 2026: no typed writing in
// tests; mcp/form_words_fixture.mjs). Number words, single letters, made-up
// nonwords and the function words a meter needs stay typed. Each name says
// what its tests need of the words: RHYME.one rhymes with "one", and so on.
const WORDS = formWords({ tag: 'catalog_form_creation' });
const RHYME = {
  one: WORDS.rhymesWith('one', 5),
  two: WORDS.rhymesWith('two', 4),
  ten: WORDS.rhymesWith('ten', 2),
  six: WORDS.rhymesWith('six', 2),
  eight: WORDS.rhymesWith('eight', 1),
  three: WORDS.rhymesWith('three', 2),
};
// Four one-syllable words that rhyme together and with no number word.
const FAMILY = WORDS.family(4);
// Three words stressed on the second of two syllables (Long Metre's iambs).
const IAMBS = WORDS.iambs(3);
// Two words stressed on the first of two syllables whose unstressed last
// syllables rhyme (a syllabic rhyme), and one whose last syllable does not.
const SYLLABIC = WORDS.syllabic(2);
const UNSYLLABIC = WORDS.unlikeTrochee(SYLLABIC[0]);
// For the triolet's two ending groups and two internal groups: three syllabic
// rhymes, a light rhyme, and two families for the inner places.
const SYLLABIC3 = WORDS.syllabic(3);
const LIGHT = WORDS.light();
const INNER = WORDS.family(5, [LIGHT[0]]);
const INNER2 = WORDS.family(3, [LIGHT[0], INNER[0]]);
// Two alliterative long lines and a second half that alliterates with
// neither lift of the first line's first half.
const ALLITERATIVE = [WORDS.alliterative(), WORDS.alliterative()];
const UNALLITERATIVE = WORDS.breaking(ALLITERATIVE[0][0]);
// Four stressed one-syllable words that rhyme with no limerick ending, nor
// with each other: the limerick's lifts.
const LIFTS = WORDS.plain(4, ['three', 'two', ...RHYME.three, ...RHYME.two]);
// One stressed one-syllable word that rhymes with no number-word anchor, no
// drawn rhyme group and no lift above: a wrong ending, or a free line's end.
const ODD = WORDS.plain(1, [
  'one',
  'two',
  'three',
  'four',
  'five',
  'six',
  'eight',
  'ten',
  ...Object.values(RHYME).flat(),
  ...FAMILY,
  ...INNER,
  ...INNER2,
  ...LIFTS,
])[0];
// The pair every lyric_screen call below sets: two words that rhyme.
const SCREEN = RHYME.one.slice(0, 2);
const SCREEN_REFUSED = 'PREMISE: the drawn rhyming screen pair was refused: ';
// What the drafts below take for granted of their typed words, read off the
// raw dictionary (lyric-harness/cmudict.dict) and the plain spelling, never off
// the engine: the number words they use as one-syllable fillers have one
// syllable, the anchors they keep for distinct rhyme groups share no rime, and
// every drawn word above does what its name says.
const RAW = dictionaryReadings([
  'one',
  'two',
  'three',
  'four',
  'five',
  'six',
  'eight',
  'nine',
  'ten',
  ...Object.values(RHYME).flat(),
  ...SCREEN,
  ODD,
  ...FAMILY,
  ...LIFTS,
  ...IAMBS,
  ...SYLLABIC,
]);
const RIME = (phones) => {
  const row = phones.split(' ');
  const at = row.findLastIndex((p) => /[12]$/.test(p));
  return at < 0 ? null : [row[at].replace(/\d$/, ''), ...row.slice(at + 1)].join(' ');
};
const SYLLABLES = (word) =>
  RAW.get(word).map((row) => row.split(' ').filter((p) => /\d$/.test(p)).length);
const rhymes = (a, b) => anyReadingShares(RAW, a, b, RIME);
for (const word of ['one', 'two', 'three', 'four', 'five', 'six', 'eight', 'nine', 'ten']) {
  assert.ok(RAW.get(word).length, `PREMISE: ${word} is not in the raw dictionary`);
  assert.deepEqual(
    [...new Set(SYLLABLES(word))],
    [1],
    `PREMISE: ${word} is typed here as a one-syllable filler`
  );
}
for (const word of [...IAMBS, ...SYLLABIC]) {
  assert.deepEqual(
    [...new Set(SYLLABLES(word))],
    [2],
    `PREMISE: ${word} is drawn here as a two-syllable word`
  );
}
const ANCHORS = ['one', 'two', 'three', 'four', 'five', 'six', 'eight', 'ten'];
for (const [i, a] of ANCHORS.entries())
  for (const b of ANCHORS.slice(i + 1))
    assert.ok(!rhymes(a, b), `PREMISE: ${a} and ${b} are typed here as different rhyme groups`);
assert.ok(rhymes(SCREEN[0], SCREEN[1]), 'PREMISE: the screen pair rhymes in the raw dictionary');
for (const [anchor, members] of Object.entries(RHYME))
  for (const word of members)
    assert.ok(rhymes(anchor, word), `PREMISE: ${word} was drawn to rhyme with ${anchor}`);
for (const word of [...ANCHORS, ...Object.values(RHYME).flat(), ...FAMILY, ...LIFTS])
  assert.ok(!rhymes(ODD, word), `PREMISE: the wrong ending ${ODD} was drawn to rhyme with ${word}`);
// The letter counts the kwansaba's wordLetters are matched with (3, then 4,
// and a fifth letter that fails the 4).
assert.deepEqual(
  ['one', 'four', 'three'].map((word) => word.length),
  [3, 4, 5],
  'PREMISE: the spellings one, four and three set 3, 4 and 5 letters'
);
console.log(
  `catalog form words (${WORDS.draw}): ` +
    JSON.stringify({
      RHYME,
      FAMILY,
      IAMBS,
      SYLLABIC,
      UNSYLLABIC,
      SYLLABIC3,
      LIGHT,
      INNER,
      INNER2,
    }) +
    ` ${JSON.stringify({ ALLITERATIVE, UNALLITERATIVE, LIFTS, ODD, SCREEN })}; passed over [${WORDS.passedOver.join('; ')}]`
);
const half = ([a, b], mark) => `${a.join(' ')} ${mark} ${b.join(' ')}`;
// A registry relation's index, as a group's `group_types` entry names it.
const typeIndex = (name) =>
  Number(
    execFileSync(
      process.env.LYRIC_PYTHON || 'python3',
      [
        '-c',
        `from quality import relations as R; print(list(R.REGISTRY).index(${JSON.stringify(name)}))`,
      ],
      { cwd: new URL('../lyric-harness', import.meta.url).pathname, encoding: 'utf8' }
    ).trim()
  );
// The word-role forms' words, read with the staged tagger and WordNet: two
// nouns that share a noun sense, two that WordNet holds as antonyms, two
// adjectives and three -ing verbs the tagger reads as such on one line, and
// determiner-adjective-noun phrases of two, three and four words.
const LEXICAL = WORDS.lexical();
console.log(`catalog role words (${WORDS.draw}): ${JSON.stringify(LEXICAL)}`);
const [NOUN, SYNONYM] = LEXICAL.synonym;
const [POLE, OPPOSITE] = LEXICAL.antonym;
const ADJECTIVES = LEXICAL.adjectives.join(' ');
const ING = LEXICAL.ing.join(' ');
const PHRASES = LEXICAL.phrases.map((row) => row.join(' '));

// THE PLAN'S GROUPS, EACH DECLARED PERFECT RHYME (2026-12-07). Drafts here
// that end on plain rhymes were written for the coarse rhyme class the whole
// song once declared (~~`relation: 'class:RHYME'`~~). A plan takes no rhyme
// kind for the whole song now (owner's ruling, "Remove the setting"), and
// each catalog rhyme group draws an end-rhyme kind (#902). So such a test
// plans its seed once to learn its groups and again with each set to perfect
// rhyme through the per-group choice the website offers (`group_types`), and
// carries the same choice into every grade and revision.
async function planPerfect(host, args) {
  const read = async (request) => {
    const op = await host.run('lyric_plan', request);
    assert.ok(!op.tool_error, JSON.stringify(op.tool_result?.content));
    return measured(await host.read(op.operation_id, 'full'));
  };
  const first = await read(args);
  const perfect = typeIndex('perfect rhyme');
  const group_types = Object.keys(first.plan.relations || {}).map((_, i) => ({
    group: i + 1,
    type: perfect,
  }));
  if (!group_types.length) return { ...first, group_types };
  return { ...(await read({ ...args, group_types })), group_types };
}
// A plan's groups as their line numbers, whatever kind each takes.
const endLines = (groups) => groups.replace(/\.endword/g, '');

function measured(operation) {
  assert.ok(!operation.tool_error, JSON.stringify(operation.tool_result.content));
  const value = verdictOf(operation.tool_result);
  assert.ok(value, JSON.stringify(operation.tool_result.content));
  return value;
}

test(
  'positioned ending words survive the registered grade, reconnect and revision',
  { timeout: 240_000 },
  async (t) => {
    const host = await sessionHost(t);
    await host.begin();
    const relation = 'class:RHYME';
    const seed = 1;
    const sweep = measured(
      await host.run('lyric_sweep', {
        catalog_form: 'tritina',
        catalog_variant: 0,
        seed_from: seed,
        count: 1,
        draw: ['lines', 'functions', 'melody'],
      })
    );
    assert.deepEqual(sweep.accepted_shown, [seed], sweep.report);
    const planned = await host.run('lyric_plan', { seed });
    const { plan } = measured(await host.read(planned.operation_id, 'full'));
    const ending = plan.request.song_form.endingWords;
    assert.deepEqual(ending.groups, [
      [1, 5, 9],
      [2, 6, 7],
      [3, 4, 8],
    ]);
    assert.deepEqual(ending.gathered, [10]);
    assert.equal(plan.returns, '');
    const screen = measured(await host.run('lyric_screen', { words: SCREEN, relation }));
    assert.equal(screen.exit_code, 0, SCREEN_REFUSED + JSON.stringify(screen));
    const words = ['one', 'two', 'three'];
    const draft = Array(10);
    for (const [i, group] of ending.groups.entries()) {
      for (const line of group) draft[line - 1] = 'zero ' + words[i];
    }
    draft[9] = words.join(' ');
    async function catalog(verb, args) {
      const operation = await host.run(verb, { seed, ...args });
      const result = measured(await host.read(operation.operation_id, 'full'));
      assert.ok(result.coverage?.catalog_form, result.report);
      return result.coverage.catalog_form;
    }
    const valid = await catalog('lyric_grade', { draft });
    assert.equal(valid.verdict, 'pass');
    assert.ok(valid.checks.some((c) => c.kind === 'gathered-end-words' && c.outcome === 'pass'));
    draft[4] = 'zero four';
    const wrong = await catalog('lyric_grade', { draft });
    assert.equal(wrong.verdict, 'fail');
    await host.reconnect();
    const revised = await catalog('lyric_revise', { attempts: 0, max_rounds: 1, backtrack: 0 });
    for (const result of [wrong, revised]) {
      assert.equal(result.id, 'tritina');
      assert.ok(
        result.checks.some((c) => c.kind === 'positioned-ending-identity' && c.outcome === 'fail')
      );
    }
  }
);

for (const [formId, profile, initial, wrong] of [
  [
    'leonine-verse',
    'caesural-rhyme',
    [`zero ${RHYME.one[0]} / ${RHYME.one[1]}`, `two | ${RHYME.two[0]}`],
    `${RHYME.one[0]} ${ODD} / ${RHYME.one[1]}`,
  ],
  [
    'alliterative-verse',
    'alliterative-long-line',
    [half(ALLITERATIVE[0], '/'), half(ALLITERATIVE[1], '|')],
    half([ALLITERATIVE[0][0], UNALLITERATIVE], '/'),
  ],
])
  test(
    profile + ' measures each marked line through grading and reconnected revision',
    { timeout: 240_000 },
    async (t) => {
      const host = await sessionHost(t);
      await host.begin();
      const seed = 11,
        relation = 'class:RHYME',
        lines = 2;
      const sweep = measured(
        await host.run('lyric_sweep', {
          catalog_form: formId,
          seed_from: seed,
          count: 1,
          lines,
          draw: ['functions', 'melody'],
        })
      );
      assert.deepEqual(sweep.accepted_shown, [seed], sweep.report);
      const planned = await host.run('lyric_plan', { seed, lines });
      const plan = measured(await host.read(planned.operation_id, 'full')).plan;
      assert.equal(plan.request.song_form.lineProfile, profile);
      const screen = measured(await host.run('lyric_screen', { words: SCREEN, relation }));
      assert.equal(screen.exit_code, 0, SCREEN_REFUSED + JSON.stringify(screen));
      async function form(verb, args) {
        const result = await host.run(verb, { seed, ...args });
        return measured(await host.read(result.operation_id, 'full')).coverage.catalog_form;
      }
      const draft = [...initial];
      assert.equal((await form('lyric_grade', { draft })).verdict, 'pass');
      if (formId === 'alliterative-verse') {
        assert.equal(
          (await form('lyric_grade', { draft: [ALLITERATIVE[0].flat().join(' '), draft[1]] }))
            .verdict,
          'unknown'
        );
      }
      draft[0] = wrong;
      assert.equal((await form('lyric_grade', { draft })).verdict, 'fail');
      await host.reconnect();
      const revised = await form('lyric_revise', { attempts: 0, max_rounds: 1, backtrack: 0 });
      assert.equal(revised.id, formId);
      assert.deepEqual(
        revised.checks.map((c) => c.outcome),
        ['fail', 'pass']
      );
    }
  );

const selected = {
  catalog_form: 'chorus-first',
  catalog_variant: 0,
  catalog_counts: [{ path: '1.2', count: 1 }],
};
const nativeChoices = { lines: 12 };
const songSweep = {
  seed_from: 31,
  count: 1,
  ...selected,
  ...nativeChoices,
  draw: ['functions', 'melody'],
};

test(
  'the public create session persists the chosen form from sweep through native revision and replay',
  { timeout: 300_000 },
  async (t) => {
    const host = await sessionHost(t);
    const { tools } = await host.tools();
    for (const name of ['lyric_sweep', 'lyric_plan', 'lyric_grade', 'lyric_revise']) {
      const schema = tools.find((tool) => tool.name === name).inputSchema.properties;
      for (const key of ['catalog_form', 'catalog_variant', 'catalog_counts'])
        assert.ok(schema[key], `${name} must accept ${key}`);
    }
    await host.begin();
    const sweep = await host.run('lyric_sweep', songSweep);
    const candidates = measured(sweep);
    assert.equal(candidates.exit_code, 0, candidates.report);
    const [seed] = candidates.accepted_shown;
    assert.ok(Number.isInteger(seed), JSON.stringify(candidates));

    await host.reconnect();
    const switched = await host.run('lyric_plan', {
      seed,
      ...nativeChoices,
      ...selected,
      catalog_variant: 1,
    });
    assert.equal(switched.tool_error, true, JSON.stringify(switched.tool_result.content));
    assert.match(JSON.stringify(switched.tool_result.content), /CREATION_PLAN/);
    const planned = await host.run('lyric_plan', { seed, ...nativeChoices });
    const proof = measured(await host.read(planned.operation_id, 'full'));
    assert.equal(proof.exit_code, 0, proof.report);
    assert.equal(proof.plan.request.song_form.id, selected.catalog_form);
    assert.equal(proof.plan.request.song_form.variant, 0);
    assert.deepEqual(proof.plan.request.song_form.counts, { 1.2: 1 });
    assert.equal(proof.plan.total_lines, 12);
    assert.deepEqual(
      proof.plan.sections.map((s) => s.function),
      ['chorus', 'verse', 'chorus']
    );
    assert.equal(proof.plan.line_slots.length, 12);
    assert.ok(proof.plan.groups, 'the ordinary native writer still declares its rhyme groups');
    assert.ok(proof.plan.returns, 'the ordinary native writer still declares chorus returns');
    const planDigest = proof.plan_sha256;
    assert.match(planDigest, /^[a-f0-9]{64}$/);

    const screened = measured(
      await host.run('lyric_screen', { words: SCREEN, relation: 'class:RHYME' })
    );
    assert.equal(screened.exit_code, 0, SCREEN_REFUSED + JSON.stringify(screened));
    // Distinct counting-word rows deliberately break each represented chorus
    // return. Build the expected violations from the native plan's positions.
    const units = ['one', 'two', 'three', 'four'];
    const draft = units.flatMap((first) => units.map((last) => first + ' ' + last)).slice(0, 12);
    const expectedDrift = proof.plan.returns
      .split(';')
      .flatMap((group) => group.split(',').slice(1).map(Number));
    const grade = await host.run('lyric_grade', { seed, draft });
    const assessment = measured(await host.read(grade.operation_id, 'full'));
    assert.equal(assessment.plan_sha256, planDigest);
    assert.equal(assessment.exit_code, 3, assessment.report);
    assert.deepEqual(assessment.final_draft, draft);
    assert.equal(
      assessment.coverage.catalog_form?.id,
      selected.catalog_form,
      'a seeded grade must measure its catalog form on the filled blueprint'
    );
    assert.equal(assessment.coverage.catalog_form.verdict, 'pass');
    const roleChecks = assessment.coverage.catalog_form.checks.filter(
      (item) => item.kind === 'role'
    );
    assert.equal(roleChecks.length, 3);
    assert.ok(roleChecks.every((item) => item.outcome === 'pass'));
    const broken = assessment.findings.filter(
      (f) => f.code === 'RETURN_NOT_VERBATIM' && f.severity === 'flag'
    );
    assert.ok(expectedDrift.length);
    for (const position of expectedDrift)
      assert.ok(
        broken.some((f) => f.locations.includes(position)),
        JSON.stringify(broken)
      );

    await host.reconnect();
    const reviseArgs = { seed, max_rounds: 1, attempts: 0, backtrack: 0 };
    const revision = await host.run('lyric_revise', reviseArgs);
    const result = measured(revision);
    assert.equal(result.exit_code, 3, JSON.stringify(result));
    assert.equal(result.certified, true, 'the imposed rhyme obligation received a verdict');
    assert.equal(result.outcome?.kind, 'decision', JSON.stringify(result));
    const revised = measured(await host.read(revision.operation_id, 'full'));
    assert.equal(revised.coverage.catalog_form?.id, selected.catalog_form);
    assert.equal(revised.coverage.catalog_form.verdict, 'pass');
    const replay = await host.call('lyric_revise', {
      session_id: revision.predecessor,
      ...reviseArgs,
    });
    assert.equal(replay.operation_id, revision.operation_id);
    assert.deepEqual(measured(await host.read(replay.operation_id)), result);
  }
);

test('a creation sweep refuses deferred forms and incompatible selections without recording an accepted seed', async (t) => {
  const host = await sessionHost(t);
  const catalog = JSON.parse(
    await readFile(new URL('../data/song-forms.json', import.meta.url), 'utf8')
  );
  const settings = await automaticFormCandidates({ seed_from: WORDS.seed });
  const sample = settings.find((c) => Object.keys(c.counts).length);
  const { variants } = describeForm(catalog, sample.id);
  const bound = variants[sample.variant].counts.find((b) => b.min > 0);
  assert.ok(bound);
  for (const [selection, expected] of [
    [{ catalog_form: 'acrostic' }, /deferred/i],
    [{ catalog_form: 'verse-chorus-bridge', catalog_variant: 1 }, /unsupported-section-role/i],
    [{ catalog_form: 'pantoum', catalog_variant: 1 }, /unsupported-line-structure/i],
    [{ catalog_form: 'monostich' }, /native-line-limit|no-inspectable-native-pair/],
    [{ catalog_form: 'zeno' }, /native-free-word-reserve/i],
    [
      {
        catalog_form: sample.id,
        catalog_variant: sample.variant,
        catalog_counts: [{ path: bound.path, count: bound.min - 1 }],
      },
      /Invalid count/,
    ],
    [{ catalog_form: sample.id, catalog_variant: variants.length }, /Unknown variant/],
  ]) {
    await host.begin();
    const op = await host.run('lyric_sweep', {
      seed_from: 31,
      count: 1,
      draw: ['functions', 'lines', 'melody'],
      ...selection,
    });
    const response = op.tool_result;
    assert.match(JSON.stringify(response.content), expected);
    assert.ok(op.tool_error || verdictOf(response)?.exit_code !== 0);
    assert.equal(verdictOf(response)?.accepted_shown?.length ?? 0, 0);
    const skipped = await host.run('lyric_plan', { seed: songSweep.seed_from });
    assert.match(
      JSON.stringify(skipped.tool_result.content),
      /CREATION_ORDER|successful lyric_sweep/
    );
  }
});

test(
  'catalog repetition counts survive the public sweep-to-plan handoff; ordinary forms retain their own planner',
  { timeout: 120_000 },
  async (t) => {
    const host = await sessionHost(t);
    for (const selector of [
      { catalog_form: 'strophic', catalog_counts: [{ path: '1.1', count: 3 }] },
      { form: 'open' },
    ]) {
      const args = {
        seed_from: 31,
        count: 1,
        ...selector,
        lines: 12,
        draw: ['functions', 'melody'],
      };
      let swept;
      if (selector.form) {
        // The native form is a job saved before #902 (a new-song sweep
        // refuses `form` now): swept on the raw engine, planned in the session.
        const job = await legacySweep(args);
        await host.adopt(job.task);
        swept = job.verdict;
      } else {
        await host.begin();
        swept = measured(await host.run('lyric_sweep', args));
      }
      assert.equal(swept.exit_code, 0, swept.report);
      const [seed] = swept.accepted_shown;
      assert.ok(Number.isInteger(seed), JSON.stringify(swept));
      const op = await host.run('lyric_plan', { seed, lines: 12 });
      const { plan } = measured(await host.read(op.operation_id, 'full'));
      assert.equal(plan.total_lines, 12);
      if (selector.catalog_form) {
        assert.equal(plan.request.song_form.id, selector.catalog_form);
        assert.deepEqual(plan.request.song_form.counts, { 1.1: 3 });
        assert.deepEqual(
          plan.sections.map((part) => part.function),
          ['verse', 'verse', 'verse']
        );
      } else {
        assert.equal(plan.request.form, 'open');
        assert.equal(plan.request.song_form, undefined);
      }
    }
  }
);

test(
  'a counted stanza is graded and revised at its measured boundaries on a real seeded session',
  { timeout: 180_000 },
  async (t) => {
    const host = await sessionHost(t);
    await host.begin();
    const choices = {
      catalog_form: 'table-grace-sung',
      catalog_counts: [{ path: '1.1', count: 3 }],
    };
    const relation = 'class:RHYME';
    const sweep = measured(
      await host.run('lyric_sweep', {
        seed_from: 31,
        count: 1,
        ...choices,
        draw: ['lines', 'functions', 'melody'],
      })
    );
    assert.equal(sweep.exit_code, 0, sweep.report);
    const [seed] = sweep.accepted_shown;
    assert.ok(Number.isInteger(seed), JSON.stringify(sweep));
    const planned = await host.run('lyric_plan', { seed });
    const { plan, plan_sha256: digest } = measured(await host.read(planned.operation_id, 'full'));
    assert.equal(plan.request.song_form.id, choices.catalog_form);
    assert.deepEqual(plan.request.song_form.counts, { 1.1: 3 });
    assert.deepEqual(plan.request.song_form.sections, [
      { unit: 'section', role: 'verse', lines: 3 },
    ]);
    assert.equal(plan.total_lines, 3);
    assert.deepEqual(
      plan.request.song_form.rhymeGroups,
      [],
      'the source stanza only specifies its line count'
    );
    assert.ok(plan.groups, 'the ordinary native writing obligations remain in force');

    const labels = ['one', 'two', 'three'];
    const screened = measured(await host.run('lyric_screen', { words: SCREEN, relation }));
    assert.equal(screened.exit_code, 0, SCREEN_REFUSED + JSON.stringify(screened));
    const draft = labels.map((word) => Array(5).fill(word).join(' '));
    const wrong = await host.run('lyric_grade', { seed, draft: draft.slice(1) });
    assert.equal(wrong.tool_error, true);
    assert.match(
      JSON.stringify(wrong.tool_result.content),
      /plan has 3 lines and this draft has 2/i
    );

    const grade = await host.run('lyric_grade', { seed, draft });
    const judged = measured(await host.read(grade.operation_id, 'full'));
    assert.equal(judged.plan_sha256, digest);
    assert.equal(judged.exit_code, 3, judged.report);
    const checkStanza = (coverage) => {
      assert.equal(coverage.catalog_form?.id, choices.catalog_form);
      assert.equal(coverage.catalog_form.verdict, 'pass');
      const span = coverage.catalog_form.checks.find((item) => item.kind === 'line-span');
      assert.equal(span?.outcome, 'pass', JSON.stringify(coverage.catalog_form));
      assert.deepEqual(span.expected, [0, 3]);
      assert.deepEqual(span.lines, [1, 2, 3]);
    };
    checkStanza(judged.coverage);
    assert.ok(
      judged.findings.some((item) => item.code === 'SCHEME_VIOLATION' && item.severity === 'flag'),
      JSON.stringify(judged.findings)
    );

    await host.reconnect();
    const args = { seed, max_rounds: 1, attempts: 0, backtrack: 0 };
    const revision = await host.run('lyric_revise', args);
    const result = measured(await host.read(revision.operation_id, 'full'));
    assert.equal(result.exit_code, 3, JSON.stringify(result));
    checkStanza(result.coverage);
    const replay = await host.call('lyric_revise', { session_id: revision.predecessor, ...args });
    assert.equal(replay.operation_id, revision.operation_id);
    assert.deepEqual(measured(await host.read(replay.operation_id, 'full')), result);
  }
);

for (const [variant, measure, lengths] of [
  [0, 'syllables', [5, 3, 5]],
  [1, 'words', [3, 5, 3]],
]) {
  test(
    `Lune ${variant} publishes and enforces the selected ${measure} counts through real revision`,
    { timeout: 180_000 },
    async (t) => {
      const host = await sessionHost(t);
      await host.begin();
      const relation = 'class:RHYME';
      const swept = measured(
        await host.run('lyric_sweep', {
          seed_from: 11,
          count: 1,
          catalog_form: 'lune',
          catalog_variant: variant,
          draw: ['lines', 'functions', 'melody'],
        })
      );
      assert.deepEqual(swept.accepted_shown, [11], swept.report);
      const [seed] = swept.accepted_shown;
      const planned = await host.run('lyric_plan', { seed });
      const { plan, plan_sha256: digest } = measured(await host.read(planned.operation_id, 'full'));
      const expected = lengths.map((count, i) => ({ line: i + 1, [measure]: count }));
      assert.equal(plan.request.song_form.variant, variant);
      assert.deepEqual(plan.request.song_form.lineRequirements, expected);
      const brief = planned.tool_result.content[0].text;
      for (const [i, n] of lengths.entries())
        assert.match(brief, new RegExp(`^\\s*L${i + 1}: (?:exactly )?${n} ${measure}\\.`, 'm'));
      const screened = measured(await host.run('lyric_screen', { words: SCREEN, relation }));
      assert.equal(screened.exit_code, 0, SCREEN_REFUSED + JSON.stringify(screened));

      // The drawn two-syllable word counts two, so counting tokens cannot
      // satisfy both versions (its syllables are asserted from the raw
      // dictionary above).
      const [two] = IAMBS;
      const valid =
        measure === 'syllables'
          ? [`${two} one two three`, `${two} one`, `five ${two} four six`]
          : [`${two} one two`, `three four ${two} five six`, `six ${two} two`];
      async function grade(draft) {
        const op = await host.run('lyric_grade', { seed, draft });
        assert.ok(!op.tool_error, JSON.stringify(op.tool_result.content));
        const current = measured(await host.read(op.operation_id, 'full'));
        assert.equal(current.plan_sha256, digest);
        assert.deepEqual(current.final_draft, draft);
        return current;
      }
      function inspect(grade, outcomes) {
        const catalog = grade.coverage.catalog_form;
        assert.equal(catalog.id, 'lune');
        assert.equal(catalog.variant, variant);
        const rows = catalog.checks.filter(
          (row) => row.kind === (measure === 'words' ? 'word-count' : 'syllables')
        );
        assert.deepEqual(
          rows.map((row) => row.expected),
          lengths
        );
        assert.deepEqual(
          rows.map((row) => row.lines),
          [[1], [2], [3]]
        );
        assert.deepEqual(
          rows.map((row) => row.outcome),
          outcomes
        );
        return catalog.verdict;
      }
      const matching = await grade(valid);
      assert.equal(inspect(matching, ['pass', 'pass', 'pass']), 'pass');
      if (measure === 'syllables') {
        const unread = [...valid];
        unread[1] = 'xqzxqz one';
        const unknown = await grade(unread);
        assert.equal(inspect(unknown, ['pass', 'unknown', 'pass']), 'unknown');
        assert.equal(unknown.exit_code, 2);
      }
      const wrong = [...valid];
      wrong[1] += ' one';
      const failed = await grade(wrong);
      assert.equal(inspect(failed, ['pass', 'fail', 'pass']), 'fail');
      assert.equal(failed.exit_code, 3, failed.report);
      await host.reconnect();
      const stopped = await host.run('lyric_revise', {
        seed,
        attempts: 0,
        max_rounds: 1,
        backtrack: 0,
      });
      const revised = measured(await host.read(stopped.operation_id, 'full'));
      assert.equal(revised.exit_code, 3, JSON.stringify(revised));
      assert.equal(inspect(revised, ['pass', 'fail', 'pass']), 'fail');
    }
  );
}

test(
  'Long Metre grades placed lexical stress independently of syllable and stress counts',
  { timeout: 180_000 },
  async (t) => {
    const host = await sessionHost(t);
    await host.begin();
    const relation = 'class:RHYME';
    const swept = measured(
      await host.run('lyric_sweep', {
        seed_from: 11,
        count: 1,
        catalog_form: 'long-metre-lm',
        catalog_variant: 0,
        draw: ['lines', 'functions', 'melody'],
      })
    );
    assert.deepEqual(swept.accepted_shown, [11], swept.report);
    const [seed] = swept.accepted_shown;
    const planned = await host.run('lyric_plan', { seed });
    const { plan, plan_sha256: digest } = measured(await host.read(planned.operation_id, 'full'));
    assert.deepEqual(
      plan.request.song_form.lineRequirements,
      [1, 2, 3, 4].map((line) => ({
        line,
        syllables: 8,
        stress: '././././',
        stresses: 4,
      }))
    );
    const screened = measured(await host.run('lyric_screen', { words: SCREEN, relation }));
    assert.equal(screened.exit_code, 0, SCREEN_REFUSED + JSON.stringify(screened));
    const draft = [IAMBS[0], SYLLABIC[0], IAMBS[1], IAMBS[2]].map((word) =>
      Array(4).fill(word).join(' ')
    );
    const op = await host.run('lyric_grade', { seed, draft });
    assert.ok(!op.tool_error, JSON.stringify(op.tool_result.content));
    const grade = measured(await host.read(op.operation_id, 'full'));
    assert.equal(grade.plan_sha256, digest);
    const catalog = grade.coverage.catalog_form;
    assert.equal(catalog.verdict, 'fail');
    const results = (kind) =>
      catalog.checks.filter((row) => row.kind === kind).map((row) => [row.lines[0], row.outcome]);
    assert.deepEqual(
      results('syllables'),
      [1, 2, 3, 4].map((line) => [line, 'pass'])
    );
    assert.deepEqual(
      results('stresses'),
      [1, 2, 3, 4].map((line) => [line, 'pass'])
    );
    assert.deepEqual(results('stress'), [
      [1, 'pass'],
      [2, 'fail'],
      [3, 'pass'],
      [4, 'pass'],
    ]);
    assert.equal(grade.exit_code, 3);
  }
);

test(
  'the seeded writer enforces the selected bar layout through grading, reconnect, and revision',
  { timeout: 180_000 },
  async (t) => {
    const host = await sessionHost(t);
    const relation = 'class:RHYME';
    const selection = {
      seed_from: 31,
      count: 1,
      catalog_form: '16-bar-blues',
      catalog_variant: 1,
      lines: 4,
      draw: ['functions'],
    };
    const phrase = (bars) =>
      JSON.stringify({
        meter: { beats: 4, unit: 4, groups: [2, 2] },
        bars,
        subdivision: 1,
        notes: Array.from({ length: bars * 4 }, () => ({ pitch_hz: 440, ticks: 1 })),
      });
    await host.begin();
    const wrong = await host.run('lyric_sweep', { ...selection, melody: phrase(2) });
    const refusal = measured(await host.read(wrong.operation_id, 'full'));
    assert.deepEqual(refusal.accepted_shown, [], JSON.stringify(refusal));
    assert.match(
      JSON.stringify(refusal.planner_refusals),
      /catalog section bars cannot fit the declared lines, melody, and native section partition/i
    );

    await host.begin();
    const swept = measured(await host.run('lyric_sweep', { ...selection, melody: phrase(4) }));
    assert.deepEqual(swept.accepted_shown, [31], swept.report);
    const [seed] = swept.accepted_shown;
    const planned = await host.run('lyric_plan', { seed, lines: 4, melody: phrase(4) });
    const { plan, plan_sha256: digest } = measured(await host.read(planned.operation_id, 'full'));
    assert.deepEqual(plan.request.song_form.sections, [
      { unit: 'section', role: 'verse', lines: 4, bars: 16 },
    ]);
    assert.deepEqual(
      plan.sections.map((s) => s.bars),
      [16]
    );
    assert.deepEqual(
      plan.line_slots.map((row) => row.duration),
      [16, 16, 16, 16]
    );
    const screened = measured(await host.run('lyric_screen', { words: SCREEN, relation }));
    assert.equal(screened.exit_code, 0, SCREEN_REFUSED + JSON.stringify(screened));
    const draft = ['one', 'two', 'three', 'four'].map((w) => Array(4).fill(w).join(' '));
    function verifyCatalog(receipt) {
      assert.equal(receipt.coverage.catalog_form?.id, '16-bar-blues');
      assert.equal(receipt.coverage.catalog_form.variant, 1);
      const bars = receipt.coverage.catalog_form.checks.filter((c) => c.kind === 'bars');
      assert.deepEqual(
        bars.map((c) => [c.expected, c.outcome, c.lines]),
        [[16, 'pass', [1, 2, 3, 4]]]
      );
      assert.equal(receipt.coverage.catalog_form.verdict, 'pass');
      assert.equal(receipt.exit_code, 3, receipt.report);
    }
    const graded = await host.run('lyric_grade', { seed, draft });
    const actual = measured(await host.read(graded.operation_id, 'full'));
    assert.equal(actual.plan_sha256, digest);
    verifyCatalog(actual);
    await host.reconnect();
    const args = { seed, attempts: 0, max_rounds: 1, backtrack: 0 };
    const revised = await host.run('lyric_revise', args);
    const final = measured(await host.read(revised.operation_id, 'full'));
    verifyCatalog(final);
    const replay = await host.call('lyric_revise', { session_id: revised.predecessor, ...args });
    assert.equal(replay.operation_id, revised.operation_id);
    assert.deepEqual(measured(await host.read(replay.operation_id, 'full')), final);
  }
);

test(
  'repeated sections retain their individual bar counts in a real grade',
  { timeout: 180_000 },
  async (t) => {
    const host = await sessionHost(t);
    await host.begin();
    const relation = 'class:RHYME';
    const selection = {
      catalog_form: 'hip-hop-verse-hook',
      catalog_variant: 1,
      catalog_counts: [
        { path: '1.1', count: 0 },
        { path: '1.2', count: 2 },
        { path: '1.3', count: 0 },
      ],
    };
    const swept = measured(
      await host.run('lyric_sweep', {
        seed_from: 11,
        count: 1,
        ...selection,
        lines: 10,
        draw: ['functions', 'melody'],
      })
    );
    assert.deepEqual(swept.accepted_shown, [11], swept.report);
    const [seed] = swept.accepted_shown;
    const planned = await host.run('lyric_plan', { seed, lines: 10 });
    const { plan } = measured(await host.read(planned.operation_id, 'full'));
    const pattern = [
      ['verse', 12],
      ['hook', 8],
      ['verse', 12],
      ['hook', 8],
    ];
    assert.deepEqual(
      plan.sections.map((s) => [s.function, s.bars]),
      pattern
    );
    const screen = measured(await host.run('lyric_screen', { words: SCREEN, relation }));
    assert.equal(screen.exit_code, 0, SCREEN_REFUSED + JSON.stringify(screen));
    const units = ['one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten'];
    const draft = units.map((word) => Array(4).fill(word).join(' '));
    const graded = await host.run('lyric_grade', { seed, draft });
    const receipt = measured(await host.read(graded.operation_id, 'full'));
    assert.equal(
      receipt.coverage.catalog_form?.verdict,
      'pass',
      JSON.stringify(receipt.coverage.catalog_form)
    );
    const bars = receipt.coverage.catalog_form.checks.filter((row) => row.kind === 'bars');
    assert.deepEqual(
      bars.map((row) => [row.expected, row.outcome]),
      pattern.map(([, count]) => [count, 'pass'])
    );
    assert.equal(receipt.exit_code, 3, receipt.report);
  }
);

test(
  'paired stanza boundaries and line counts persist through a connector restart and revision',
  { timeout: 180_000 },
  async (t) => {
    const host = await sessionHost(t);
    await host.begin();
    const relation = 'class:RHYME';
    const sweep = measured(
      await host.run('lyric_sweep', {
        seed_from: 11,
        count: 1,
        catalog_form: 'short-metre-double-smd',
        draw: ['lines', 'functions', 'melody'],
      })
    );
    assert.deepEqual(sweep.accepted_shown, [11], sweep.report);
    const [seed] = sweep.accepted_shown;
    const operation = await host.run('lyric_plan', { seed });
    const { plan } = measured(await host.read(operation.operation_id, 'full'));
    const counts = [6, 6, 8, 6, 6, 6, 8, 6];
    assert.deepEqual(
      plan.request.song_form.lineRequirements,
      counts.map((syllables, i) => ({ line: i + 1, syllables }))
    );
    assert.deepEqual(
      plan.request.song_form.sections.map((s) => s.lines),
      [4, 4]
    );
    const screen = measured(await host.run('lyric_screen', { words: SCREEN, relation }));
    assert.equal(screen.exit_code, 0, SCREEN_REFUSED + JSON.stringify(screen));
    const draft = counts.map((n, i) =>
      Array(i === 6 ? n - 1 : n)
        .fill('one')
        .join(' ')
    );
    const graded = await host.run('lyric_grade', { seed, draft });
    function verify(receipt) {
      const result = receipt.coverage.catalog_form;
      assert.equal(result.id, 'short-metre-double-smd');
      assert.equal(result.verdict, 'fail');
      assert.deepEqual(
        result.checks
          .filter((c) => c.kind === 'syllables' && c.outcome === 'fail')
          .map((c) => c.lines),
        [[7]]
      );
      assert.deepEqual(
        result.checks
          .filter((c) => c.kind === 'line-span' && c.outcome === 'pass')
          .map((c) => c.lines),
        [
          [1, 2, 3, 4],
          [5, 6, 7, 8],
        ]
      );
    }
    verify(measured(await host.read(graded.operation_id, 'full')));
    await host.reconnect();
    const revised = await host.run('lyric_revise', {
      seed,
      attempts: 0,
      max_rounds: 1,
      backtrack: 0,
    });
    verify(measured(await host.read(revised.operation_id, 'full')));
  }
);

test(
  'selected word lengths are remeasured on the submitted draft and on revision',
  { timeout: 180_000 },
  async (t) => {
    const host = await sessionHost(t);
    await host.begin();
    const relation = 'class:RHYME';
    const selection = {
      catalog_form: 'kwansaba',
      catalog_counts: [
        { path: '1.1.1.1', count: 3 },
        { path: '1[1].1[4].1[3].1', count: 4 },
      ],
    };
    const swept = measured(
      await host.run('lyric_sweep', {
        seed_from: 11,
        count: 1,
        ...selection,
        draw: ['lines', 'functions', 'melody'],
      })
    );
    assert.deepEqual(swept.accepted_shown, [11], swept.report);
    const [seed] = swept.accepted_shown;
    const planned = await host.run('lyric_plan', { seed });
    const { plan } = measured(await host.read(planned.operation_id, 'full'));
    assert.deepEqual(
      plan.request.song_form.lineRequirements,
      Array.from({ length: 7 }, (_, i) => ({
        line: i + 1,
        words: 7,
        wordLetters: Array.from({ length: 7 }, (_, j) => (i === 3 && j === 2 ? 4 : 3)),
      }))
    );
    const screened = measured(await host.run('lyric_screen', { words: SCREEN, relation }));
    assert.equal(screened.exit_code, 0, SCREEN_REFUSED + JSON.stringify(screened));
    const draft = Array.from({ length: 7 }, () => Array(7).fill('one').join(' '));
    draft[3] = 'one one four one one one one';
    const matching = await host.run('lyric_grade', { seed, draft });
    const accepted = measured(await host.read(matching.operation_id, 'full')).coverage.catalog_form;
    assert.equal(accepted.verdict, 'pass');
    assert.equal(
      accepted.checks.filter((c) => c.kind === 'letter-count' && c.outcome === 'pass').length,
      49
    );
    draft[3] = 'one one three one one one one';
    const grade = await host.run('lyric_grade', { seed, draft });
    function verify(receipt) {
      const form = receipt.coverage.catalog_form;
      assert.equal(form.id, 'kwansaba');
      assert.equal(form.verdict, 'fail');
      assert.equal(
        form.checks.filter((c) => c.kind === 'word-count' && c.outcome === 'pass').length,
        7
      );
      const widths = form.checks.filter((c) => c.kind === 'letter-count');
      assert.equal(widths.length, 49);
      assert.deepEqual(
        widths
          .filter((c) => c.outcome !== 'pass')
          .map((c) => [c.address, c.lines, c.expected, c.actual]),
        [['1[1].1[4].1[3]', [4], 4, 5]]
      );
    }
    verify(measured(await host.read(grade.operation_id, 'full')));
    await host.reconnect();
    const revised = await host.run('lyric_revise', {
      seed,
      attempts: 0,
      max_rounds: 1,
      backtrack: 0,
    });
    verify(measured(await host.read(revised.operation_id, 'full')));
  }
);

for (const [form, variant, good] of [
  ['couplet', 1, [`two ${RHYME.one[0]}`, `three ${RHYME.one[1]}`]],
  ['triplet', 0, [`two ${RHYME.one[0]}`, `three ${RHYME.one[1]}`, `four ${RHYME.one[2]}`]],
]) {
  test(
    `the writer binds the selected terminal rhyme for ${form} and regrades after reconnect`,
    { timeout: 180_000 },
    async (t) => {
      const host = await sessionHost(t);
      await host.begin();
      const selection = { catalog_form: form, catalog_variant: variant, seed_from: 11, count: 1 };
      const sweep = measured(
        await host.run('lyric_sweep', {
          ...selection,
          draw: ['lines', 'functions', 'melody'],
        })
      );
      assert.deepEqual(sweep.accepted_shown, [11], sweep.report);
      const [seed] = sweep.accepted_shown;
      // The group is declared perfect rhyme (`planPerfect` says why).
      const { plan, group_types } = await planPerfect(host, { seed });
      const positions = good.map((_, i) => i + 1);
      assert.deepEqual(plan.request.song_form.rhymeGroups, [positions]);
      assert.equal(endLines(plan.groups), positions.join(','));
      assert.equal(plan.relations.A, 'schema:perfect rhyme');
      const screen = measured(
        await host.run('lyric_screen', { words: SCREEN, relation: 'class:RHYME' })
      );
      assert.equal(screen.exit_code, 0, SCREEN_REFUSED + JSON.stringify(screen));
      async function grade(draft) {
        const op = await host.run('lyric_grade', { seed, group_types, draft });
        return measured(await host.read(op.operation_id, 'full'));
      }
      function verify(receipt, outcome) {
        const catalog = receipt.coverage.catalog_form;
        assert.equal(catalog.verdict, outcome);
        const row = catalog.checks.find((c) => c.kind === 'rhyme');
        assert.deepEqual(
          [row.lines, row.basis, row.outcome],
          [positions, 'schema:perfect rhyme', outcome]
        );
      }
      verify(await grade(good), 'pass');
      verify(await grade([...good.slice(0, -1), 'two xqzxqz']), 'unknown');
      verify(await grade([...good.slice(0, -1), 'three ' + ODD]), 'fail');
      await host.reconnect();
      const revise = await host.run('lyric_revise', {
        seed,
        group_types,
        attempts: 0,
        max_rounds: 1,
        backtrack: 0,
      });
      verify(measured(await host.read(revise.operation_id, 'full')), 'fail');
    }
  );
}

test(
  'alternating rhyme classes stay distinct through grading and revision',
  { timeout: 180_000 },
  async (t) => {
    const host = await sessionHost(t);
    await host.begin();
    const sweep = measured(
      await host.run('lyric_sweep', {
        catalog_form: 'ruthless-rhyme',
        catalog_variant: 1,
        seed_from: 11,
        count: 1,
        draw: ['lines', 'functions', 'melody'],
      })
    );
    assert.deepEqual(sweep.accepted_shown, [11]);
    const [seed] = sweep.accepted_shown;
    // Both groups are declared perfect rhyme (`planPerfect` says why).
    const { plan, group_types } = await planPerfect(host, { seed });
    assert.deepEqual(plan.request.song_form.rhymeGroups, [
      [1, 3],
      [2, 4],
    ]);
    assert.deepEqual(plan.relations, {
      A: 'schema:perfect rhyme',
      B: 'schema:perfect rhyme',
    });
    const screen = measured(
      await host.run('lyric_screen', { words: SCREEN, relation: 'class:RHYME' })
    );
    assert.equal(screen.exit_code, 0, SCREEN_REFUSED + JSON.stringify(screen));
    async function grade(ends) {
      const draft = ends.map((end, i) => ['two', 'three', 'four', 'five'][i] + ' ' + end);
      const operation = await host.run('lyric_grade', { seed, group_types, draft });
      return measured(await host.read(operation.operation_id, 'full')).coverage.catalog_form;
    }
    function evidence(catalog) {
      return [
        catalog.verdict,
        ...catalog.checks.filter((c) => c.kind === 'rhyme').map((c) => c.outcome),
        catalog.checks.find((c) => c.kind === 'rhyme-distinct').outcome,
      ];
    }
    const good = await grade(['one', 'eight', RHYME.one[0], RHYME.eight[0]]);
    assert.deepEqual(evidence(good), ['pass', 'pass', 'pass', 'pass']);
    // ~~each rhyme check passes on both its native and its identity reading~~
    // REPINNED 2026-12-07: those two readings are given for the coarse rhyme
    // class only. A group given a rhyme kind is judged by that kind alone
    // (#902, `quality/catalog_grading.py`), and each group here is declared
    // perfect rhyme; that the two groups stay distinct is the
    // `rhyme-distinct` check in `evidence`.
    assert.ok(
      good.checks
        .filter((c) => c.kind === 'rhyme')
        .every(
          (c) =>
            c.basis === 'schema:perfect rhyme' && c.outcome === 'pass' && !('identityOutcome' in c)
        )
    );
    assert.equal((await grade(['one', 'eight', ODD, RHYME.eight[0]])).verdict, 'fail');
    assert.equal((await grade(['one', 'eight', 'xqzxqz', RHYME.eight[0]])).verdict, 'unknown');
    const collapsed = await grade(RHYME.one.slice(0, 4));
    assert.deepEqual(evidence(collapsed), ['fail', 'pass', 'pass', 'fail']);
    await host.reconnect();
    const revised = await host.run('lyric_revise', {
      seed,
      group_types,
      attempts: 0,
      max_rounds: 1,
      backtrack: 0,
    });
    assert.deepEqual(
      evidence(measured(await host.read(revised.operation_id, 'full')).coverage.catalog_form),
      evidence(collapsed)
    );
  }
);

test(
  'fixed line returns keep separate identity and rhyme verdicts through revision',
  { timeout: 180_000 },
  async (t) => {
    const host = await sessionHost(t);
    await host.begin();
    const sweep = measured(
      await host.run('lyric_sweep', {
        catalog_form: 'triolet',
        seed_from: 11,
        count: 1,
        draw: ['lines', 'functions', 'melody'],
      })
    );
    assert.deepEqual(sweep.accepted_shown, [11]);
    const [seed] = sweep.accepted_shown;
    // Both groups are declared perfect rhyme (`planPerfect` says why).
    const { plan, group_types } = await planPerfect(host, { seed });
    assert.deepEqual(plan.request.song_form.returnGroups, [
      [1, 4, 7],
      [2, 8],
    ]);
    assert.equal(plan.returns, '1,4,7;2,8');
    assert.equal(endLines(plan.groups), '1,3,5;2,6');
    const screen = measured(
      await host.run('lyric_screen', { words: SCREEN, relation: 'class:RHYME' })
    );
    assert.equal(screen.exit_code, 0, SCREEN_REFUSED + JSON.stringify(screen));
    const good = [
      'two one',
      'two ten',
      'two ' + RHYME.one[0],
      'two one',
      'two ' + RHYME.one[1],
      'two ' + RHYME.ten[0],
      'two one',
      'two ten',
    ];
    async function grade(draft) {
      const op = await host.run('lyric_grade', { seed, group_types, draft });
      return measured(await host.read(op.operation_id, 'full')).coverage.catalog_form;
    }
    function checks(catalog, kind) {
      return catalog.checks.filter((c) => c.kind === kind).map((c) => c.outcome);
    }
    const valid = await grade(good);
    assert.equal(valid.verdict, 'pass');
    assert.deepEqual(checks(valid, 'returns'), ['pass', 'pass']);
    const drift = [...good];
    drift[6] = 'three one';
    const invalid = await grade(drift);
    assert.equal(invalid.verdict, 'fail');
    assert.deepEqual(checks(invalid, 'rhyme'), ['pass', 'pass']);
    assert.deepEqual(checks(invalid, 'returns'), ['fail', 'pass']);
    await host.reconnect();
    const revision = await host.run('lyric_revise', {
      seed,
      group_types,
      attempts: 0,
      max_rounds: 1,
      backtrack: 0,
    });
    const revised = measured(await host.read(revision.operation_id, 'full')).coverage.catalog_form;
    assert.equal(revised.verdict, 'fail');
    assert.deepEqual(checks(revised, 'returns'), ['fail', 'pass']);
  }
);

test(
  'a stress-count setting accepts different syllable totals and regrades each line after reconnect',
  { timeout: 180_000 },
  async (t) => {
    const host = await sessionHost(t);
    await host.begin();
    const sweep = measured(
      await host.run('lyric_sweep', {
        catalog_form: 'tumbling-verse',
        catalog_variant: 0,
        seed_from: 11,
        count: 1,
        draw: ['lines', 'functions', 'melody'],
      })
    );
    assert.deepEqual(sweep.accepted_shown, [11], sweep.report);
    const [seed] = sweep.accepted_shown;
    // Each group is declared perfect rhyme (`planPerfect` says why).
    const { plan, group_types } = await planPerfect(host, { seed });
    assert.deepEqual(plan.request.song_form.lineRequirements, [
      { line: 1, stresses: 4 },
      { line: 2, stresses: 4 },
    ]);
    const screen = measured(
      await host.run('lyric_screen', {
        words: SCREEN,
        relation: 'class:RHYME',
      })
    );
    assert.equal(screen.exit_code, 0, SCREEN_REFUSED + JSON.stringify(screen));
    async function inspect(tool, args) {
      const result = await host.run(tool, { group_types, ...args });
      const catalog = measured(await host.read(result.operation_id, 'full')).coverage.catalog_form;
      assert.equal(
        catalog.checks.some((c) => c.kind === 'syllables' || c.kind === 'stress'),
        false
      );
      return [
        catalog.verdict,
        ...catalog.checks.filter((c) => c.kind === 'stresses').map((c) => c.outcome),
      ];
    }
    // "of" is a function word, which a meter reads unstressed (program
    // vocabulary); the lines' last words are a drawn rhyme.
    const first = ['two', 'six', 'ten', RHYME.one[0]].join(' ');
    const second = ['of', 'two', 'ten', 'six', RHYME.one[1]].join(' ');
    assert.deepEqual(await inspect('lyric_grade', { seed, draft: [first, second] }), [
      'pass',
      'pass',
      'pass',
    ]);
    const wrong = await inspect('lyric_grade', {
      seed,
      draft: [first, second.replace('six ', 'of ')],
    });
    assert.deepEqual(wrong, ['fail', 'pass', 'fail']);
    await host.reconnect();
    assert.deepEqual(
      await inspect('lyric_revise', { seed, attempts: 0, max_rounds: 1, backtrack: 0 }),
      wrong
    );
  }
);

test(
  'a prescribed terminal pair and an internal rhyme survive session replay',
  { timeout: 180000 },
  async (t) => {
    const host = await sessionHost(t);
    await host.begin();
    // REPINNED 2026-12-07 (owner's ruling, "Remove the setting"): a song
    // plan takes no rhyme kind for the whole song, so ~~`relation:
    // 'schema:internal rhyme'` on the sweep, the plan and every grade~~ is
    // gone. The couplet's one ending group is declared internal rhyme
    // through the per-group choice the website offers (`group_types`), which
    // reaches the same planner rule: a group declared a kind that does not
    // rhyme at both line endings keeps its ending rhyme, drawn, and adds the
    // declared kind as a group of its own.
    const selection = {
      catalog_form: 'couplet',
      catalog_variant: 1,
      seed_from: 11,
      count: 1,
      draw: ['lines', 'functions', 'melody'],
    };
    const sweep = measured(await host.run('lyric_sweep', selection));
    assert.deepEqual(sweep.accepted_shown, [11], sweep.report);
    const seed = 11;
    const request = {
      seed,
      catalog_form: 'couplet',
      catalog_variant: 1,
      group_types: [{ group: 1, type: typeIndex('internal rhyme') }],
    };
    const op = await host.run('lyric_plan', request);
    assert.ok(!op.tool_error, JSON.stringify(op.tool_result.content));
    const { plan } = measured(await host.read(op.operation_id, 'full'));
    // The declared kind is internal, so the line endings draw an end-rhyme
    // type (#902), which the endings below are drawn for (a syllabic rhyme:
    // SYLLABIC and UNSYLLABIC). A seed that draws another kind fails here.
    assert.equal(plan.relations.B, 'schema:internal rhyme');
    assert.equal(
      plan.relations.A,
      'schema:syllabic rhyme',
      `PREMISE: the endings drawn here are syllabic rhymes; the plan drew ${plan.relations.A} for the line endings`
    );
    const positions = plan.groups
      .split(';')[1]
      .split(',')
      .map((p) => Number(p.split('.T')[1]));
    assert.equal(
      measured(await host.run('lyric_screen', { words: SCREEN, relation: 'schema:internal rhyme' }))
        .exit_code,
      0,
      SCREEN_REFUSED
    );
    function check(result, internal, ending) {
      assert.equal(result.coverage.pairs_mandated, 2);
      assert.equal(result.coverage.pairs_judged, 2);
      assert.equal(result.coverage.catalog_form.verdict, ending ? 'pass' : 'fail');
      const violations = result.findings.filter((f) => f.code === 'SCHEME_VIOLATION');
      assert.deepEqual(violations.flatMap((f) => f.groups).sort(), [
        ...(ending ? [] : ['A']),
        ...(internal ? [] : ['B']),
      ]);
    }
    for (const internal of [true, false]) {
      for (const ending of [true, false]) {
        const draft = positions.map((position, i) => {
          const tokens = Array(position).fill('two');
          tokens[position - 1] = i === 0 ? RHYME.one[0] : internal ? RHYME.one[1] : ODD;
          tokens.push(i === 0 ? SYLLABIC[0] : ending ? SYLLABIC[1] : UNSYLLABIC);
          return tokens.join(' ');
        });
        const grade = await host.run('lyric_grade', { ...request, draft });
        assert.ok(!grade.tool_error, JSON.stringify(grade.tool_result.content));
        const result = measured(await host.read(grade.operation_id, 'full'));
        check(result, internal, ending);
      }
    }
    await host.reconnect();
    const revision = await host.run('lyric_revise', {
      ...request,
      attempts: 0,
      max_rounds: 1,
      backtrack: 0,
    });
    const result = measured(await host.read(revision.operation_id, 'full'));
    check(result, false, false);
  }
);

test(
  'fixed copies keep their own internal rhyme obligations after reconnect',
  { timeout: 180000 },
  async (t) => {
    const host = await sessionHost(t);
    await host.begin();
    // REPINNED 2026-12-07 (owner's ruling, "Remove the setting"):
    // ~~`relation: 'schema:internal rhyme'`~~ on the sweep and the plan; the
    // two ending groups are declared internal rhyme through `group_types`,
    // the per-group choice the website offers, which reaches the same
    // planner rule (the couplet test above says how).
    const sweep = measured(
      await host.run('lyric_sweep', {
        catalog_form: 'triolet',
        seed_from: 11,
        count: 1,
        draw: ['functions', 'lines', 'melody'],
      })
    );
    assert.deepEqual(sweep.accepted_shown, [11], sweep.report);
    const seed = 11;
    const internal = typeIndex('internal rhyme');
    const request = {
      catalog_form: 'triolet',
      group_types: [
        { group: 1, type: internal },
        { group: 2, type: internal },
      ],
    };
    const planned = await host.run('lyric_plan', { ...request, seed });
    const { plan } = measured(await host.read(planned.operation_id, 'full'));
    assert.equal(plan.returns, '1,4,7;2,8');
    const layers = plan.groups
      .split(';')
      .slice(2)
      .map((group) => group.split(',').map((slot) => slot.split('.')));
    assert.deepEqual(
      layers.map((g) => g.map(([line]) => Number(line))),
      [
        [1, 3, 4, 5, 7],
        [2, 6, 8],
      ]
    );
    const sources = [0, 1, 2, 0, 4, 5, 0, 1];
    // The declared kind is internal, so the two ending groups draw end-rhyme
    // types (#902), which these endings are drawn for (a syllabic rhyme on
    // lines 1, 3 and 5, SYLLABIC3, and a light rhyme on 2 and 6, LIGHT). A
    // seed that draws other kinds fails here.
    assert.deepEqual(
      [plan.relations.C, plan.relations.D],
      ['schema:internal rhyme', 'schema:internal rhyme']
    );
    assert.deepEqual(
      [plan.relations.A, plan.relations.B],
      ['schema:syllabic rhyme', 'schema:light rhyme'],
      `PREMISE: the endings drawn here are a syllabic and a light rhyme; the plan drew ${plan.relations.A} and ${plan.relations.B}`
    );
    const endings = [SYLLABIC3[0], LIGHT[0], SYLLABIC3[1], '', SYLLABIC3[2], LIGHT[1]];
    // REPINNED 2026-11-23 (owner's ruling: a rhyme tie inside a line may be
    // named at any word up to the longest sung line, picked as often as real
    // sung lines have a word there): ~~seven words before each ending, and
    // every inner place before the seventh~~. Each line now has seven words
    // or as many as the deepest place the plan names, whichever is more.
    const innerPlaces = layers
      .flat()
      .filter(([, place]) => place !== 'endword')
      .map(([, place]) => (place === 'head' ? 0 : Number(place.slice(1)) - 1));
    const width = Math.max(7, ...innerPlaces.map((pos) => pos + 1));
    const words = endings.map((end) => [...Array(width).fill('two'), end]);
    const vocabulary = [INNER, INNER2];
    const targets = [];
    for (const [group, members] of layers.entries()) {
      members.forEach(([line, place], index) => {
        if (place === 'endword') return;
        const pos = place === 'head' ? 0 : Number(place.slice(1)) - 1;
        assert.ok(Number.isInteger(pos) && pos >= 0 && pos < width);
        const row = sources[Number(line) - 1];
        words[row][pos] = vocabulary[group][index];
        if (row === 0) targets.push(pos);
      });
    }
    assert.equal(
      measured(await host.run('lyric_screen', { words: SCREEN, relation: 'class:RHYME' }))
        .exit_code,
      0,
      SCREEN_REFUSED
    );
    async function grade() {
      const draft = sources.map((row) => words[row].join(' '));
      const op = await host.run('lyric_grade', { ...request, seed, draft });
      return measured(await host.read(op.operation_id, 'full'));
    }
    function inspect(result, damaged) {
      assert.equal(result.coverage.pairs_mandated, 17);
      assert.equal(result.coverage.pairs_judged, 17);
      assert.equal(result.coverage.catalog_form.verdict, 'pass');
      const broken = result.findings.filter((f) => f.code === 'SCHEME_VIOLATION');
      if (!damaged) assert.deepEqual(broken, []);
      else {
        assert.ok(broken.every((f) => f.groups.includes('C')));
        assert.ok(broken.some((f) => f.locations.every((line) => [1, 4, 7].includes(line))));
      }
    }
    inspect(await grade(), false);
    words[0][targets[0]] = ODD;
    inspect(await grade(), true);
    await host.reconnect();
    const revised = await host.run('lyric_revise', {
      ...request,
      seed,
      max_rounds: 1,
      backtrack: 0,
      attempts: 0,
    });
    inspect(measured(await host.read(revised.operation_id, 'full')), true);
  }
);

for (const example of [
  {
    id: 'byr-a-thoddaid',
    good: [
      ...['one', ...RHYME.one.slice(0, 3)].map((end) => 'two two two two two two two ' + end),
      'two ten',
      'two ' + RHYME.one[4],
    ],
    openEnding: [4, 'two ' + RHYME.one[3]],
    missingEnding: [5, 'two qzxvvv'],
    change: [5, 'two ' + ODD],
    failedKind: 'rhyme',
    groups: '1,2,3,4,6',
  },
  {
    id: 'rubaiyat-stanza',
    variant: 1,
    good: [
      'one',
      RHYME.one[0],
      FAMILY[0],
      RHYME.one[1],
      FAMILY[1],
      FAMILY[2],
      'six',
      FAMILY[3],
    ].map((w) => 'zero ' + w),
    change: [3, 'zero ' + ODD],
    failedKind: 'rhyme',
    groups: '1,2,4;3,5,6,8',
  },
  ...[0, 1].map((variant) => ({
    id: 'terza-rima',
    variant,
    good: [
      'one',
      FAMILY[0],
      RHYME.one[0],
      FAMILY[1],
      RHYME.two[0],
      FAMILY[2],
      RHYME.two[1],
      'ten',
      'two',
      RHYME.ten[0],
      ...(variant ? [RHYME.ten[1]] : []),
    ].map((w) => 'zero ' + w),
    change: [9, 'zero ' + FAMILY[0]],
    failedKind: 'rhyme',
    groups: '1,3;2,4,6;5,7,9;8,10' + (variant ? ',11' : ''),
  })),
  {
    id: 'traditional-ballad',
    good: ['two ten', 'two one', 'two eight', 'two ' + RHYME.one[0]],
    change: [2, 'two ' + RHYME.ten[0]],
    failedKind: 'rhyme-distinct',
    groups: '2,4',
  },
  {
    id: 'pantoum',
    good: [
      'two one',
      'three ' + FAMILY[0],
      'four ' + RHYME.one[0],
      'five ' + FAMILY[1],
      'three ' + FAMILY[0],
      'six ' + RHYME.two[0],
      'five ' + FAMILY[1],
      'seven ' + RHYME.two[1],
      'six ' + RHYME.two[0],
      'four ' + RHYME.one[0],
      'seven ' + RHYME.two[1],
      'two one',
    ],
    change: [11, 'nine one'],
    failedKind: 'returns',
    groups: '1,3;2,4;6,8',
  },
]) {
  test(
    'native catalog rhyme grading preserves the selected ' +
      example.id +
      ' variant ' +
      (example.variant ?? 0),
    { timeout: 180_000 },
    async (t) => {
      const host = await sessionHost(t);
      await host.begin();
      const sweep = measured(
        await host.run('lyric_sweep', {
          catalog_form: example.id,
          catalog_variant: example.variant ?? 0,
          seed_from: 11,
          count: 1,
          draw: ['lines', 'functions', 'melody'],
        })
      );
      assert.deepEqual(sweep.accepted_shown, [11]);
      // Each group is declared perfect rhyme (`planPerfect` says why).
      const { plan, group_types } = await planPerfect(host, { seed: 11 });
      assert.equal(endLines(plan.groups), example.groups);
      const screen = measured(
        await host.run('lyric_screen', { words: SCREEN, relation: 'class:RHYME' })
      );
      assert.equal(screen.exit_code, 0, SCREEN_REFUSED + JSON.stringify(screen));
      async function grade(draft) {
        const run = await host.run('lyric_grade', { seed: 11, group_types, draft });
        const receipt = measured(run);
        assert.equal(receipt.measurement_status, 'graded', JSON.stringify(receipt));
        return measured(await host.read(run.operation_id, 'full')).coverage.catalog_form;
      }
      const good = await grade(example.good);
      assert.equal(
        good.verdict,
        'pass',
        JSON.stringify(good.checks.filter((c) => c.outcome !== 'pass'))
      );
      if (example.openEnding) {
        const matchingFreeLine = [...example.good];
        matchingFreeLine[example.openEnding[0]] = example.openEnding[1];
        assert.equal((await grade(matchingFreeLine)).verdict, 'pass');
      }
      if (example.missingEnding) {
        const missing = [...example.good];
        missing[example.missingEnding[0]] = example.missingEnding[1];
        assert.equal((await grade(missing)).verdict, 'unknown');
      }
      const wrong = [...example.good];
      wrong[example.change[0]] = example.change[1];
      const bad = await grade(wrong);
      assert.equal(bad.verdict, 'fail');
      assert.ok(bad.checks.some((c) => c.kind === example.failedKind && c.outcome === 'fail'));
    }
  );
}

test(
  'Street cry keeps its printed call, and an altered return fails on the exact line',
  { timeout: 180_000 },
  async (t) => {
    const host = await sessionHost(t);
    await host.begin();
    const relation = 'class:RHYME';
    const sweep = measured(
      await host.run('lyric_sweep', {
        seed_from: 11,
        count: 1,
        catalog_form: 'street-cry',
        catalog_variant: 1,
        catalog_counts: [{ path: '1.1', count: 2 }],
        lines: 4,
        draw: ['functions', 'melody'],
      })
    );
    assert.deepEqual(sweep.accepted_shown, [11], sweep.report);
    const seed = sweep.accepted_shown[0];
    const op = await host.run('lyric_plan', { seed, lines: 4 });
    const found = measured(await host.read(op.operation_id, 'full'));
    assert.deepEqual(
      found.plan.sections.map((s) => [s.source_role, s.function]),
      [
        ['call', 'chorus'],
        ['call', 'chorus'],
      ]
    );
    assert.equal(found.plan.returns, '1,3;2,4');
    assert.match(op.tool_result.content[0].text, /\[CALL — 2 lines/);
    assert.equal(
      measured(await host.run('lyric_screen', { words: SCREEN, relation })).exit_code,
      0,
      SCREEN_REFUSED
    );
    const draft = ['one two', 'three four', 'one two', 'three four'];
    async function grade(lines) {
      const result = await host.run('lyric_grade', { seed, draft: lines });
      return measured(await host.read(result.operation_id, 'full'));
    }
    const matching = await grade(draft);
    assert.equal(matching.coverage.catalog_form.verdict, 'pass');
    assert.equal(matching.coverage.catalog_form.sectionArrangement.writingFunction, 'chorus');
    const changed = [...draft];
    changed[2] = 'five two';
    const broken = await grade(changed);
    assert.equal(broken.exit_code, 3, broken.report);
    assert.equal(broken.coverage.catalog_form.verdict, 'fail');
    assert.ok(
      broken.coverage.catalog_form.checks.some(
        (c) =>
          c.kind === 'section-text-return' && c.outcome === 'fail' && c.lines.join(',') === '1,3'
      )
    );
  }
);

test(
  'an unrhymed quatern enforces its travelling return through grade and revision',
  { timeout: 180_000 },
  async (t) => {
    const host = await sessionHost(t);
    await host.begin();
    const sweep = measured(
      await host.run('lyric_sweep', {
        catalog_form: 'quatern',
        seed_from: 11,
        count: 1,
        draw: ['lines', 'functions', 'melody'],
      })
    );
    assert.deepEqual(sweep.accepted_shown, [11]);
    const planned = await host.run('lyric_plan', { seed: 11 });
    const { plan } = measured(await host.read(planned.operation_id, 'full'));
    assert.deepEqual(plan.request.song_form.rhymeGroups, []);
    assert.deepEqual(plan.request.song_form.returnGroups, [[1, 6, 11, 16]]);
    assert.equal(plan.returns, '1,6,11,16');
    async function check(verb, args) {
      const result = await host.run(verb, args);
      const summary = measured(result);
      assert.ok(
        !summary.stderr && !summary.refusal,
        JSON.stringify({
          exit: summary.exit_code,
          error: summary.stderr,
          refusal: summary.refusal,
          report: summary.report?.slice(-1600),
        })
      );
      return measured(await host.read(result.operation_id, 'full')).coverage.catalog_form;
    }
    const screen = measured(
      await host.run('lyric_screen', { words: SCREEN, relation: 'class:RHYME' })
    );
    assert.equal(screen.exit_code, 0, SCREEN_REFUSED + JSON.stringify(screen));
    const text =
      'one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen'
        .split(' ')
        .map((number) => 'two ' + number);
    for (const i of [5, 10, 15]) text[i] = text[0];
    const good = await check('lyric_grade', { seed: 11, draft: text });
    assert.equal(good.verdict, 'pass');
    text[10] = 'three ten';
    const drift = await check('lyric_grade', { seed: 11, draft: text });
    assert.equal(drift.verdict, 'fail');
    assert.equal(drift.checks.find((c) => c.kind === 'returns').outcome, 'fail');
    await host.reconnect();
    const revised = await check('lyric_revise', {
      seed: 11,
      attempts: 0,
      max_rounds: 1,
      backtrack: 0,
    });
    assert.equal(revised.checks.find((c) => c.kind === 'returns').outcome, 'fail');
  }
);
const barVariants = [
  { id: '16-bar-blues', variant: 1, bars: [16], lines: 4 },
  ...[8, 12, 16, 24].map((verse, variant) => ({
    id: 'hip-hop-verse-hook',
    variant,
    bars: [verse, 8, verse, 8],
    lines: (2 * verse + 16) / 4,
    counts: [
      { path: '1.1', count: 0 },
      { path: '1.2', count: 2 },
      { path: '1.3', count: 0 },
    ],
  })),
  ...[8, 8, 16, 16].map((bars, variant) => ({
    id: 'edm-build-drop',
    variant,
    bars: Array(8).fill(bars),
    lines: 16,
  })),
];
for (const { id, variant, bars, lines, counts } of barVariants) {
  test(
    `declared bar proof for ${id} variant ${variant} survives reconnect and rejects wrong measurements`,
    { timeout: 240_000 },
    async (t) => {
      const host = await sessionHost(t);
      await host.begin();
      const relation = 'class:RHYME';
      const selector = {
        catalog_form: id,
        catalog_variant: variant,
        ...(counts && { catalog_counts: counts }),
      };
      const seed = 11;
      const sweep = measured(
        await host.run('lyric_sweep', {
          ...selector,
          seed_from: seed,
          count: 1,
          lines,
          draw: ['functions', 'melody'],
        })
      );
      assert.deepEqual(sweep.accepted_shown, [seed], sweep.report);
      const op = await host.run('lyric_plan', { seed, lines });
      const { plan, plan_sha256: digest } = measured(await host.read(op.operation_id, 'full'));
      assert.deepEqual(
        plan.sections.map((s) => s.bars),
        bars
      );
      assert.equal(plan.total_lines, lines);
      const labels = ['one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight'];
      const draft = Array.from({ length: lines }, (_, i) =>
        [labels[i % 8], labels[(i + 2) % 8], labels[(i + 1) % 8]].join(' ')
      );
      const screen = measured(await host.run('lyric_screen', { words: SCREEN, relation }));
      assert.equal(screen.exit_code, 0, SCREEN_REFUSED + JSON.stringify(screen));
      function assertBars(catalog, failedIndex = -1) {
        assert.equal(catalog?.id, id);
        assert.equal(catalog.variant, variant);
        const checks = catalog.checks.filter((c) => c.kind === 'bars');
        assert.deepEqual(
          checks.map((c) => c.expected),
          bars
        );
        assert.deepEqual(
          checks.map((c) => c.outcome),
          bars.map((_, i) => (i === failedIndex ? 'fail' : 'pass'))
        );
        assert.equal(catalog.verdict, failedIndex < 0 ? 'pass' : 'fail', JSON.stringify(catalog));
      }
      const graded = await host.run('lyric_grade', { seed, draft });
      const receipt = measured(await host.read(graded.operation_id, 'full'));
      assert.equal(receipt.plan_sha256, digest);
      assertBars(receipt.coverage.catalog_form);
      await host.reconnect();
      const reviseArgs = { seed, max_rounds: 1, attempts: 0, backtrack: 0 };
      const revised = await host.run('lyric_revise', reviseArgs);
      const result = measured(await host.read(revised.operation_id, 'full'));
      assertBars(result.coverage.catalog_form);
      const replay = await host.call('lyric_revise', {
        session_id: revised.predecessor,
        ...reviseArgs,
      });
      assert.equal(replay.operation_id, revised.operation_id);

      // A seeded writer owns its immutable score. The edit tool accepts an
      // independently submitted score, so it can measure a musician's alteration.
      const bp = {
        sections: structuredClone(plan.sections),
        lines: plan.line_slots.map(({ line, bar, beat, duration, section }) => ({
          text: draft[line - 1],
          bar,
          beat,
          duration,
          section,
        })),
      };
      await host.begin('edit');
      const edit = async () => {
        const checked = await host.run('lyric_check', {
          ...selector,
          lines: draft,
          groups: '1,2',
          relation,
          blueprint: JSON.stringify(bp),
          subdivision: plan.choices.subdivision,
        });
        assert.ok(!checked.tool_error, JSON.stringify(checked.tool_result.content));
        return measured(await host.read(checked.operation_id, 'full'));
      };
      assertBars((await edit()).coverage.catalog_form);
      bp.sections.at(-1).bars += 1;
      const wrong = await edit();
      assert.equal(wrong.exit_code, 3, wrong.report);
      assertBars(wrong.coverage.catalog_form, bars.length - 1);
      t.diagnostic(
        JSON.stringify({
          id,
          variant,
          seed,
          lines,
          bars,
          plan_sha256: digest,
          grade: receipt.exit_code,
          revision: result.exit_code,
          wrong_score: wrong.exit_code,
          wrong_section: bars.length,
          replay: true,
        })
      );
    }
  );
}

test(
  'Lai retains nested spans, measured lengths and rhyme classes after reconnect',
  { timeout: 180_000 },
  async (t) => {
    const host = await sessionHost(t);
    await host.begin();
    const seed = 11;
    const sweep = measured(
      await host.run('lyric_sweep', {
        catalog_form: 'lai',
        catalog_variant: 0,
        seed_from: seed,
        count: 1,
        draw: ['lines', 'functions', 'melody'],
      })
    );
    assert.deepEqual(sweep.accepted_shown, [seed], sweep.report);
    // Each group is declared perfect rhyme (`planPerfect` says why).
    const { plan, group_types } = await planPerfect(host, { seed });
    const contract = plan.request.song_form;
    assert.deepEqual(
      contract.sections.map((s) => s.lines),
      [3, 3, 3]
    );
    assert.deepEqual(contract.rhymeGroups, [
      [1, 2, 4, 5, 7, 8],
      [3, 6, 9],
    ]);
    const lengths = [5, 5, 2, 5, 5, 2, 5, 5, 2];
    assert.deepEqual(
      contract.lineRequirements.map((line) => line.syllables),
      lengths
    );
    assert.equal(
      measured(await host.run('lyric_screen', { words: SCREEN, relation: 'class:RHYME' }))
        .exit_code,
      0,
      SCREEN_REFUSED
    );
    const ends = [
      'one',
      RHYME.one[4],
      'two',
      RHYME.one[0],
      RHYME.one[1],
      RHYME.two[0],
      RHYME.one[2],
      RHYME.one[3],
      RHYME.two[1],
    ];
    const draft = ends.map((end, i) => [...Array(lengths[i] - 1).fill('ten'), end].join(' '));
    async function coverage(name, args) {
      const run = await host.run(name, { seed, group_types, ...args });
      return measured(await host.read(run.operation_id, 'full')).coverage.catalog_form;
    }
    const good = await coverage('lyric_grade', { draft });
    assert.equal(
      good.verdict,
      'pass',
      JSON.stringify(good.checks.filter((c) => c.outcome !== 'pass'))
    );
    assert.deepEqual(
      good.checks.filter((c) => c.kind === 'line-span').map((c) => c.expected),
      [
        [0, 3],
        [3, 6],
        [6, 9],
      ]
    );
    const wrong = [...draft];
    wrong[2] = ODD;
    function verifyFailure(form) {
      assert.equal(form.verdict, 'fail');
      for (const kind of ['syllables', 'rhyme'])
        assert.ok(
          form.checks.some((c) => c.kind === kind && c.outcome === 'fail'),
          kind
        );
    }
    verifyFailure(await coverage('lyric_grade', { draft: wrong }));
    await host.reconnect();
    verifyFailure(await coverage('lyric_revise', { attempts: 0, max_rounds: 1, backtrack: 0 }));
  }
);

test(
  'linked sonnet boundaries survive grading and reconnect before revision',
  { timeout: 240_000 },
  async (t) => {
    const host = await sessionHost(t);
    await host.begin();
    const seed = 1;
    const relation = 'class:RHYME';
    const sweep = measured(
      await host.run('lyric_sweep', {
        catalog_form: 'crown-of-sonnets',
        seed_from: seed,
        count: 1,
        draw: ['lines', 'functions', 'melody'],
      })
    );
    assert.deepEqual(sweep.accepted_shown, [seed], sweep.report);
    const planned = await host.run('lyric_plan', { seed });
    const { plan } = measured(await host.read(planned.operation_id, 'full'));
    assert.equal(plan.total_lines, 98);
    assert.equal(plan.request.song_form.returnGroups.length, 7);
    const screen = measured(await host.run('lyric_screen', { words: SCREEN, relation }));
    assert.equal(screen.exit_code, 0, SCREEN_REFUSED + JSON.stringify(screen));
    const units = ['one', 'two', 'three', 'four', 'five', 'six', 'seven'];
    const draft = Array.from({ length: 98 }, (_, i) =>
      [units[Math.floor(i / 49)], units[Math.floor(i / 7) % 7], units[i % 7]].join(' ')
    );
    for (let i = 0; i < 7; i++) draft[14 * i] = draft[14 * ((i + 6) % 7) + 13] = units[i];
    async function coverage(verb, args) {
      const receipt = await host.run(verb, { seed, ...args });
      const report = measured(await host.read(receipt.operation_id, 'full'));
      assert.ok(report.coverage?.catalog_form, JSON.stringify([report.refusal, report.stderr]));
      return report.coverage.catalog_form;
    }
    assert.equal((await coverage('lyric_grade', { draft })).verdict, 'pass');
    draft[97] = 'eight';
    const graded = await coverage('lyric_grade', { draft });
    await host.reconnect();
    const revised = await coverage('lyric_revise', { attempts: 0, max_rounds: 1, backtrack: 0 });
    for (const checked of [graded, revised]) {
      assert.equal(checked.verdict, 'fail');
      assert.ok(checked.checks.some((c) => c.kind === 'returns' && c.outcome === 'fail'));
    }
  }
);

for (const [id, variant, partition, scheme] of [
  ['madrigal', 0, [6, 1], null],
  ['bob-and-wheel', 1, [8, 3], 'ababababcbc'],
  ['bob-and-wheel', 2, [8, 3], 'ababababcac'],
  ['bob-and-wheel', 3, [8, 5], 'ababababcdddc'],
]) {
  test(
    `nested closing division survives reconnect: ${id} ${variant}`,
    { timeout: 240_000 },
    async (t) => {
      const host = await sessionHost(t);
      await host.begin();
      const seed = 11;
      const sweep = measured(
        await host.run('lyric_sweep', {
          catalog_form: id,
          catalog_variant: variant,
          seed_from: seed,
          count: 1,
          ...(scheme ? {} : { catalog_counts: [{ path: '1.1.1', count: 5 }] }),
          draw: ['lines', 'functions', 'melody'],
        })
      );
      assert.deepEqual(sweep.accepted_shown, [seed], sweep.report);
      // Each group is declared perfect rhyme (`planPerfect` says why).
      const { plan, group_types } = await planPerfect(host, { seed });
      assert.deepEqual(
        plan.request.song_form.sections.map((s) => s.lines),
        partition
      );
      assert.equal(
        measured(await host.run('lyric_screen', { words: SCREEN, relation: 'class:RHYME' }))
          .exit_code,
        0,
        SCREEN_REFUSED
      );
      const ends = {
        a: ['one', ...RHYME.one.slice(0, 4)],
        b: ['two', ...RHYME.two],
        c: ['ten', RHYME.ten[0]],
        d: ['six', ...RHYME.six],
      };
      const draft = scheme
        ? [...scheme].map((k) => 'six ' + ends[k].shift())
        : ['one', 'two', 'three', 'four', 'five', 'six', 'six'].map((x) => 'ten ' + x);
      async function measure(name, args) {
        const op = await host.run(name, {
          seed,
          group_types,
          ...args,
        });
        const status = measured(op);
        if (name === 'lyric_grade')
          assert.equal(status.measurement_status, 'graded', JSON.stringify(status));
        return measured(await host.read(op.operation_id, 'full')).coverage.catalog_form;
      }
      const good = await measure('lyric_grade', { draft });
      assert.equal(
        good.verdict,
        'pass',
        JSON.stringify(good.checks.filter((c) => c.outcome !== 'pass'))
      );
      assert.ok(good.checks.some((c) => c.kind === 'line-span' && c.outcome === 'pass'));
      const wrong = [...draft];
      wrong[wrong.length - 1] = 'ten ' + ODD;
      if (!scheme) wrong[wrong.length - 1] = 'ten four';
      function mismatch(form) {
        assert.equal(form.verdict, 'fail');
        assert.ok(
          form.checks.some((c) => c.kind === (scheme ? 'rhyme' : 'returns') && c.outcome === 'fail')
        );
      }
      mismatch(await measure('lyric_grade', { draft: wrong }));
      await host.reconnect();
      mismatch(await measure('lyric_revise', { attempts: 0, max_rounds: 1, backtrack: 0 }));
    }
  );
}

test(
  'Virelai measures the two relative lengths and the cross-stanza rhyme independently',
  { timeout: 240_000 },
  async (t) => {
    const host = await sessionHost(t);
    await host.begin();
    const seed = 11;
    const sweep = measured(
      await host.run('lyric_sweep', {
        catalog_form: 'virelai',
        catalog_variant: 0,
        seed_from: seed,
        count: 1,
        draw: ['lines', 'functions', 'melody'],
      })
    );
    assert.deepEqual(sweep.accepted_shown, [seed], sweep.report);
    // Each group is declared perfect rhyme (`planPerfect` says why).
    const { plan, group_types } = await planPerfect(host, { seed });
    assert.deepEqual(plan.request.song_form.lineRequirements, [
      { line: 2, shorterThan: 1 },
      { line: 4, shorterThan: 3 },
    ]);
    assert.deepEqual(plan.request.song_form.rhymeGroups, [[1], [2, 3], [4]]);
    assert.equal(
      measured(await host.run('lyric_screen', { words: SCREEN, relation: 'class:RHYME' }))
        .exit_code,
      0,
      SCREEN_REFUSED
    );
    async function grade(name, args) {
      const op = await host.run(name, { seed, group_types, ...args });
      return measured(await host.read(op.operation_id, 'full')).coverage.catalog_form;
    }
    const draft = [
      'ten ten ' + ODD,
      'ten ' + RHYME.one[0],
      'ten ten ' + RHYME.one[1],
      'ten ' + RHYME.two[0],
    ];
    const good = await grade('lyric_grade', { draft });
    assert.equal(
      good.verdict,
      'pass',
      JSON.stringify(good.checks.filter((c) => c.outcome !== 'pass'))
    );
    const bad = await grade('lyric_grade', {
      draft: [draft[0], 'ten ' + draft[1], draft[2], draft[3]],
    });
    function drift(form) {
      assert.equal(form.verdict, 'fail');
      assert.ok(
        form.checks.some(
          (c) =>
            c.kind === 'role' && c.basis === 'relative sung syllable counts' && c.outcome === 'fail'
        )
      );
      assert.ok(form.checks.some((c) => c.kind === 'rhyme' && c.outcome === 'pass'));
    }
    drift(bad);
    await host.reconnect();
    drift(await grade('lyric_revise', { attempts: 0, max_rounds: 1, backtrack: 0 }));
  }
);

const vocalCases = [
  { id: 'posse-cut', duties: ['distinct-solo', 'distinct-solo'] },
  { id: 'part-song-victorian', duties: ['ensemble', 'ensemble'] },
  { id: 'responsorial-psalm', variant: 1, duties: ['cantor', 'cantor'] },
  { id: 'verse-anthem', duties: ['solo', 'full', 'solo', 'full'] },
  { id: 'consort-song', duties: ['solo', 'solo', 'reprise'] },
];
for (const { id, variant = 0, duties } of vocalCases) {
  test('written vocal assignments for ' + id, { timeout: 240_000 }, async (t) => {
    const host = await sessionHost(t);
    await host.begin();
    const selection = {
      catalog_form: id,
      catalog_variant: variant,
      catalog_counts: [{ path: '1.1', count: 2 }],
    };
    const lines = duties.length * 2;
    const relation = 'class:RHYME';
    const sweep = measured(
      await host.run('lyric_sweep', {
        ...selection,
        seed_from: 11,
        count: 4,
        lines,
        draw: ['functions', 'melody'],
      })
    );
    assert.ok(sweep.accepted_shown, JSON.stringify(sweep));
    const seed = sweep.accepted_shown[0];
    assert.ok(Number.isInteger(seed), sweep.report);
    const op = await host.run('lyric_plan', { seed, lines });
    const { plan } = measured(await host.read(op.operation_id, 'full'));
    assert.deepEqual(
      plan.request.song_form.sections.map((s) => s.vocalDuty),
      duties
    );
    const draft = Array.from({ length: lines }, (_, i) => ['one', 'two', 'three', 'four'][i % 4]);
    const width = plan.line_slots.filter(
      (slot) => slot.section === plan.sections.at(-1).name
    ).length;
    if (duties.at(-1) === 'reprise') {
      for (let i = lines - width; i < lines; i++) draft[i] = draft[i - width];
      for (let n = lines - width + 1; n <= lines; n++)
        assert.ok(plan.returns.split(';').includes([n - width, n].join(',')), plan.returns);
    }
    assert.equal(
      measured(await host.run('lyric_screen', { words: SCREEN, relation })).exit_code,
      0,
      SCREEN_REFUSED
    );
    async function check(tool, args) {
      const op = await host.run(tool, args);
      return measured(await host.read(op.operation_id, 'full')).coverage.catalog_form;
    }
    function verdict(result, expected) {
      assert.equal(
        result.verdict,
        expected,
        JSON.stringify(result.checks.filter((c) => c.outcome !== 'pass'))
      );
    }
    verdict(await check('lyric_grade', { seed, draft }), 'pass');
    await host.reconnect();
    verdict(
      await check('lyric_revise', { seed, attempts: 0, backtrack: 0, max_rounds: 1 }),
      'pass'
    );
    await host.begin('edit');
    const bp = {
      vocal_roster: [...plan.vocal_roster],
      sections: structuredClone(plan.sections),
      lines: plan.line_slots.map(({ line, bar, beat, duration, section }) => ({
        text: draft[line - 1],
        bar,
        beat,
        duration,
        section,
      })),
    };
    const edit = () =>
      check('lyric_check', {
        ...selection,
        lines: bp.lines.map((s) => s.text),
        groups: '1,2',
        relation,
        subdivision: plan.choices.subdivision,
        blueprint: JSON.stringify(bp),
      });
    // Submitted scores use arbitrary IDs, independent of the writer's chosen names.
    bp.vocal_roster = bp.vocal_roster.map((p) => 'x-' + p);
    if (plan.choir_roster) bp.choir_roster = plan.choir_roster.map((p) => 'x-' + p);
    for (const s of bp.sections) s.performers = s.performers.map((p) => 'x-' + p);
    verdict(await edit(), 'pass');
    const observed = bp.sections.at(-1),
      correct = observed.performers;
    delete observed.performers;
    verdict(await edit(), 'unknown');
    observed.performers = ['outside'];
    verdict(await edit(), 'fail');
    if (duties.at(-1) === 'cantor') bp.vocal_roster.push('other');
    observed.performers = duties.at(-1) === 'cantor' ? ['other'] : [bp.sections[0].performers[0]];
    verdict(await edit(), 'fail');
    observed.performers = correct;
    if (duties.at(-1) === 'reprise') {
      bp.lines.at(-1).text = 'ten';
      const result = await edit();
      verdict(result, 'fail');
      assert.ok(result.checks.some((c) => c.kind === 'reprise-line' && c.outcome === 'fail'));
    }
  });
}

for (const [id, variant, widths, scheme, partition] of [
  ['cyhydedd-hir', 0, [5, 5, 5, 4], 'aaab', [4]],
  ['rhupunt', 0, Array(6).fill(4), 'aabccb', [3, 3]],
  ['rhupunt', 1, Array(8).fill(4), 'aaabcccb', [4, 4]],
]) {
  test(
    `measured phrase boundaries survive grade and reconnect for ${id} ${variant}`,
    { timeout: 240_000 },
    async (t) => {
      const host = await sessionHost(t);
      await host.begin();
      const seed = 11,
        relation = 'class:RHYME';
      const sweep = measured(
        await host.run('lyric_sweep', {
          catalog_form: id,
          catalog_variant: variant,
          seed_from: seed,
          count: 1,
          draw: ['lines', 'functions', 'melody'],
        })
      );
      assert.deepEqual(sweep.accepted_shown, [seed], sweep.report);
      // Each group is declared perfect rhyme (`planPerfect` says why).
      const { plan, group_types } = await planPerfect(host, { seed });
      assert.equal(plan.request.song_form.phraseLines, true);
      assert.deepEqual(
        plan.request.song_form.sections.map((s) => s.lines),
        partition
      );
      assert.deepEqual(
        plan.request.song_form.lineRequirements.map((l) => l.syllables),
        widths
      );
      assert.equal(
        measured(await host.run('lyric_screen', { words: SCREEN, relation })).exit_code,
        0,
        SCREEN_REFUSED
      );
      const ends = {
        a: ['one', ...RHYME.one.slice(0, 2)],
        b: ['two', RHYME.two[0]],
        c: ['ten', ...RHYME.ten],
      };
      const draft = [...scheme].map((key, i) =>
        [...Array(widths[i] - 1).fill('six'), ends[key].shift()].join(' ')
      );
      async function measure(verb, args) {
        const op = await host.run(verb, { seed, group_types, ...args });
        const raw = measured(op);
        if (verb === 'lyric_grade')
          assert.equal(raw.measurement_status, 'graded', JSON.stringify(raw));
        return measured(await host.read(op.operation_id, 'full')).coverage.catalog_form;
      }
      const good = await measure('lyric_grade', { draft });
      assert.equal(
        good.verdict,
        'pass',
        JSON.stringify(good.checks.filter((c) => c.outcome !== 'pass'))
      );
      assert.equal(good.arrangement, 'one-printed-line-per-phrase');
      const wrong = [...draft];
      wrong[0] = 'six ' + RHYME.six[0];
      const verify = (form) => {
        assert.equal(form.verdict, 'fail');
        for (const k of ['rhyme', 'syllables'])
          assert.ok(
            form.checks.some((c) => c.kind === k && c.outcome === 'fail'),
            k
          );
      };
      verify(await measure('lyric_grade', { draft: wrong }));
      await host.reconnect();
      verify(await measure('lyric_revise', { attempts: 0, max_rounds: 1, backtrack: 0 }));
    }
  );
}

test(
  'regular hymn meter survives registered grading, reconnect and revision',
  { timeout: 240_000 },
  async (t) => {
    const host = await sessionHost(t);
    await host.begin();
    const seed = 11;
    const lines = 8;
    const relation = 'class:RHYME';
    const selection = {
      catalog_form: 'hymn-with-refrain',
      catalog_variant: 0,
      catalog_counts: [{ path: '1.1', count: 2 }],
    };
    const sweep = measured(
      await host.run('lyric_sweep', {
        ...selection,
        seed_from: seed,
        count: 1,
        lines,
        draw: ['functions', 'melody'],
      })
    );
    assert.deepEqual(sweep.accepted_shown, [seed], sweep.report);
    const planned = await host.run('lyric_plan', { seed, lines });
    const { plan, plan_sha256 } = measured(await host.read(planned.operation_id, 'full'));
    assert.equal(plan.request.song_form.id, selection.catalog_form);
    assert.deepEqual(
      plan.sections.map((s) => s.function),
      ['verse', 'refrain', 'verse', 'refrain']
    );
    assert.equal(plan.total_lines, lines);
    const draft = ['a b c', 'd e f', 'x y', 'y z', 'a d e', 'g h j', 'x y', 'y z'];
    const screened = measured(await host.run('lyric_screen', { words: ['x', 'y'], relation }));
    assert.equal(screened.exit_code, 0, SCREEN_REFUSED + JSON.stringify(screened));
    async function grade(tool, args) {
      const operation = await host.run(tool, { seed, ...args });
      const result = measured(await host.read(operation.operation_id, 'full'));
      if (tool === 'lyric_grade') assert.equal(result.plan_sha256, plan_sha256);
      const form = result.coverage.catalog_form;
      assert.equal(form.id, selection.catalog_form);
      return form;
    }
    const matching = await grade('lyric_grade', { draft });
    assert.equal(
      matching.verdict,
      'pass',
      JSON.stringify(matching.checks.filter((c) => c.outcome !== 'pass'))
    );
    assert.ok(
      matching.checks.some((c) => c.kind === 'recurring-stanza-meter' && c.outcome === 'pass')
    );
    draft[4] = 'a d';
    const changed = await grade('lyric_grade', { draft });
    await host.reconnect();
    const revised = await grade('lyric_revise', { attempts: 0, backtrack: 0, max_rounds: 1 });
    assert.deepEqual(revised, changed);
    for (const form of [changed, revised]) {
      assert.equal(form.verdict, 'fail');
      assert.deepEqual(
        form.checks.filter((c) => c.outcome !== 'pass').map((c) => c.kind),
        ['recurring-stanza-meter']
      );
      assert.ok(form.checks.some((c) => c.kind === 'verbatim-refrain' && c.outcome === 'pass'));
    }
  }
);

test(
  'pasted rondo sections keep lyrical variation separate from musical return through revision',
  { timeout: 240_000 },
  async (t) => {
    const host = await sessionHost(t);
    await host.begin('edit');
    const draft = ['a b c', 'x y', 'a b c', 'y z', 'a b d', 'x z', 'a b c'];
    const parts = ['a', 'b', 'a', 'c', 'a', 'b', 'a'];
    const bp = {
      sections: parts.map((letter, i) => ({
        name: 's' + i,
        function: 'verse',
        source_role: 'part-' + letter,
        bars: 1,
        meter: { beats: 4, unit: 4 },
      })),
      lines: draft.map((text, i) => ({ text, section: 's' + i, bar: i + 1, beat: 1, duration: 4 })),
    };
    const args = {
      catalog_form: 'rondo',
      catalog_variant: 1,
      groups: '1,2',
      relation: 'class:RHYME',
      blueprint: JSON.stringify(bp),
      subdivision: 1,
    };
    async function read(tool, params) {
      const op = await host.run(tool, params);
      const receipt = measured(op);
      assert.notEqual(receipt.measurement_status, 'refused', JSON.stringify(receipt));
      return measured(await host.read(op.operation_id, 'full')).coverage.catalog_form;
    }
    const score = await read('lyric_check', { ...args, lines: draft });
    assert.equal(score.verdict, 'unknown');
    assert.deepEqual(
      score.checks.filter((c) => c.kind === 'role').map((c) => c.outcome),
      Array(7).fill('pass')
    );
    assert.deepEqual(
      score.checks.filter((c) => c.kind === 'musical-return').map((c) => c.sections),
      [
        [1, 3, 5, 7],
        [2, 6],
      ]
    );
    assert.deepEqual(
      score.lyricalReturns.map((r) => [r.sections, r.classification]),
      [
        [[1, 3], 'VERBATIM'],
        [[1, 5], 'LEXICAL_VARIATION'],
        [[2, 6], 'LEXICAL_VARIATION'],
        [[1, 7], 'VERBATIM'],
      ]
    );
    await host.reconnect();
    const revision = await read('lyric_revise', {
      ...args,
      draft,
      attempts: 0,
      max_rounds: 1,
      backtrack: 0,
    });
    assert.deepEqual(revision, score);
  }
);

test(
  'seeded triadic writing keeps physical rows through grade and revision',
  { timeout: 240_000 },
  async (t) => {
    const host = await sessionHost(t);
    await host.begin();
    const seed = 11,
      relation = 'class:RHYME';
    const choice = { catalog_form: 'triadic-line', catalog_counts: [{ path: '1.1', count: 2 }] };
    const sweep = measured(
      await host.run('lyric_sweep', {
        ...choice,
        seed_from: seed,
        count: 1,
        draw: ['lines', 'functions', 'melody'],
      })
    );
    assert.deepEqual(sweep.accepted_shown, [seed], sweep.report);
    const op = await host.run('lyric_plan', { seed });
    const { plan } = measured(await host.read(op.operation_id, 'full'));
    assert.equal(plan.total_lines, 6);
    assert.deepEqual(plan.request.song_form.printedSteps, [3, 3]);
    assert.equal(plan.sections.length, 1);
    assert.match(plan.writer_brief, /Rows per logical line, in order: 3, 3/);
    assert.equal(
      measured(await host.run('lyric_screen', { words: SCREEN, relation })).exit_code,
      0,
      SCREEN_REFUSED
    );
    const rows = ['one', ' two', '   three', '  four', '    five', '     six'];
    async function measure(verb, args) {
      const op = await host.run(verb, { seed, ...args });
      return measured(await host.read(op.operation_id, 'full')).coverage.catalog_form;
    }
    const good = await measure('lyric_grade', { draft_text: rows.join('\r\n') });
    assert.equal(good.verdict, 'pass', JSON.stringify(good));
    assert.deepEqual(
      good.checks.map((c) => c.outcome),
      ['pass', 'pass', 'pass']
    );
    const wrong = [...rows];
    wrong[5] = wrong[5].trimStart();
    const bad = await measure('lyric_grade', { draft: wrong });
    assert.deepEqual(
      bad.checks.map((c) => c.outcome),
      ['pass', 'pass', 'fail']
    );
    await host.reconnect();
    const revised = await measure('lyric_revise', { attempts: 0, max_rounds: 1, backtrack: 0 });
    assert.equal(revised.verdict, 'fail');
    assert.deepEqual(revised.checks, bad.checks);
  }
);

const melodySettings = [
  [
    'binary',
    0,
    'aab',
    [
      { path: '1.1', count: 2 },
      { path: '1.2', count: 1 },
    ],
  ],
  ['ternary', 0, 'aba'],
  ['da-capo-aria', 0, 'aba'],
  ['arch', 0, 'abcba'],
  ['through-composed', 0, 'abcd'],
  ['rondo', 0, 'abaca'],
  ['rondo', 1, 'abacaba'],
  ['extended-aaba', 0, 'aababa', [{ path: '1.7', count: 0 }]],
  ['extended-aaba', 1, 'aaba-a+', [{ path: '1.7', count: 1 }]],
];

for (const [id, variant, parts, counts] of melodySettings) {
  test(
    'written section melodies for ' + id + ' variant ' + variant,
    { timeout: 300_000 },
    async (t) => {
      const host = await sessionHost(t);
      await host.begin();
      const selection = {
        catalog_form: id,
        catalog_variant: variant,
        ...(counts && { catalog_counts: counts }),
      };
      const relation = 'class:RHYME';
      const seed = 11;
      const lines = parts.replaceAll('-', '').length * 2;
      const sweep = measured(
        await host.run('lyric_sweep', {
          ...selection,
          seed_from: seed,
          count: 1,
          lines,
          draw: ['functions', 'melody'],
        })
      );
      assert.deepEqual(sweep.accepted_shown, [seed], sweep.report);
      const planned = await host.run('lyric_plan', { seed, lines });
      const { plan, plan_sha256 } = measured(await host.read(planned.operation_id, 'full'));
      const contract = plan.request.song_form;
      assert.deepEqual(
        contract.sections.map((s) => s.melodyGroup ?? null),
        [...parts].map((part) => (/^[a-d]$/.test(part) ? 'part-' + part : null))
      );
      for (const [i, part] of [...parts].entries()) {
        if (!/^[a-d]$/.test(part)) continue;
        const { section_melody: melody, bars } = plan.sections[i];
        assert.equal(melody.bars, bars);
        assert.ok(melody.notes.some((note) => Number.isFinite(note.pitch_hz)));
      }
      const draft = plan.line_slots.map((_, i) => ['one', 'two', 'three', 'four'][i % 4]);
      assert.equal(
        measured(await host.run('lyric_screen', { words: SCREEN, relation })).exit_code,
        0,
        SCREEN_REFUSED
      );
      async function run(tool, args) {
        const op = await host.run(tool, args);
        assert.ok(!op.tool_error, JSON.stringify(op.tool_result.content));
        return measured(await host.read(op.operation_id, 'full'));
      }
      function verify(result, expected) {
        const form = result.coverage.catalog_form;
        assert.equal(form.id, id);
        assert.equal(form.variant, variant);
        assert.equal(
          form.verdict,
          expected,
          JSON.stringify(form.checks.filter((c) => c.outcome !== 'pass'))
        );
        const checks = form.checks.filter((c) =>
          ['musical-return', 'musical-contrast'].includes(c.kind)
        );
        assert.ok(checks.length);
        assert.ok(
          checks.some((c) => c.outcome === expected),
          JSON.stringify(checks)
        );
        return form;
      }
      const grade = await run('lyric_grade', { seed, draft });
      assert.equal(grade.plan_sha256, plan_sha256);
      assert.deepEqual(grade.final_draft, draft);
      verify(grade, 'pass');
      await host.reconnect();
      const revise = { attempts: 0, backtrack: 0, max_rounds: 1 };
      verify(await run('lyric_revise', { seed, ...revise }), 'pass');

      // Each part of the independent score spans one bar. Only its pitches
      // distinguish the groups; its source roles and sung text stay fixed.
      await host.begin('edit');
      const meter = { beats: 4, unit: 4, groups: [2, 2] };
      const sections = [...parts].map((part, i) => ({
        name: 's' + i,
        function: part === '-' ? 'solo' : part === '+' ? 'tag' : 'verse',
        bars: 1,
        meter,
        ...(!/^[a-d]$/.test(part)
          ? {}
          : {
              source_role: 'part-' + part,
              section_melody: {
                meter,
                bars: 1,
                subdivision: 1,
                notes: [
                  { pitch_hz: 320, ticks: 2 },
                  { pitch_hz: 340 + 20 * (part.charCodeAt(0) - 97), ticks: 2 },
                ],
              },
            }),
      }));
      const bp = {
        sections,
        lines: sections.flatMap((s, i) =>
          s.function === 'solo'
            ? []
            : [{ section: s.name, bar: i + 1, beat: 1, duration: 4, text: 'one' }]
        ),
      };
      const editArgs = () => ({
        ...selection,
        groups: '1,2',
        relation,
        subdivision: 1,
        blueprint: JSON.stringify(bp),
      });
      const printed = bp.lines.map((line) => line.text);
      // A check that passes (exit 0, certified) finishes its song, and the
      // song's session is deleted when that result is read; each check is
      // its own pasted song, so each opens its own edit session.
      const check = async () => {
        await host.begin('edit');
        return run('lyric_check', { ...editArgs(), lines: printed });
      };
      verify(await check(), 'pass');
      if (id === 'ternary') {
        // Move the last section before its predecessor with its line attached.
        // Pitches, text, and the order of entries in the blueprint are unchanged.
        const last = sections.at(-1);
        const lastLine = bp.lines.at(-1);
        last.start_bar = 1;
        lastLine.bar = 1;
        const reversed = (await check()).coverage.catalog_form;
        assert.equal(reversed.verdict, 'fail');
        assert.ok(
          reversed.checks.some((c) => c.kind === 'section-score-order' && c.outcome === 'fail')
        );
        delete last.start_bar;
        lastLine.bar = parts.length;
      }
      const first = sections[0];
      delete first.section_melody;
      verify(await check(), 'unknown');
      first.section_melody = structuredClone(sections[parts.indexOf('b')].section_melody);
      const wrong = verify(await check(), 'fail');
      await host.reconnect();
      const revised = verify(
        await run('lyric_revise', { ...editArgs(), ...revise, draft: printed }),
        'fail'
      );
      assert.deepEqual(revised.checks, wrong.checks);
    }
  );
}

test(
  'English triad profiles are measured again on native grade and reconnected revision',
  { timeout: 180000 },
  async (t) => {
    const host = await sessionHost(t);
    await host.begin();
    const seed = 11;
    const relation = 'class:RHYME';
    const sweep = measured(
      await host.run('lyric_sweep', {
        catalog_form: 'pindaric-ode',
        catalog_counts: [{ path: '1.1', count: 1 }],
        seed_from: seed,
        count: 1,
        lines: 6,
        draw: ['functions', 'melody'],
      })
    );
    assert.deepEqual(sweep.accepted_shown, [seed], sweep.report);
    const planned = await host.run('lyric_plan', { seed, lines: 6 });
    assert.match(planned.tool_result.content[0].text, /English line-aligned setting/);
    assert.equal(
      measured(await host.run('lyric_screen', { words: SCREEN, relation })).exit_code,
      0,
      SCREEN_REFUSED
    );
    const assess = async (verb, args) => {
      const op = await host.run(verb, args);
      const full = measured(await host.read(op.operation_id, 'full'));
      assert.ok(full.coverage?.catalog_form, full.stderr || full.report);
      return full.coverage.catalog_form;
    };
    const text = [
      'two one',
      'three four',
      'two one',
      'three four',
      'two three four',
      'one four five',
    ];
    const good = await assess('lyric_grade', { seed, lines: 6, draft: text });
    assert.equal(
      good.verdict,
      'pass',
      JSON.stringify(good.checks.filter((c) => c.outcome !== 'pass'))
    );
    text.splice(4, 2, ...text.slice(0, 2));
    const bad = await assess('lyric_grade', { seed, lines: 6, draft: text });
    assert.equal(bad.checks.find((c) => c.kind === 'english-epode-contrast').outcome, 'fail');
    await host.reconnect();
    const revised = await assess('lyric_revise', {
      seed,
      lines: 6,
      attempts: 0,
      max_rounds: 1,
      backtrack: 0,
    });
    assert.equal(revised.checks.find((c) => c.kind === 'english-epode-contrast').outcome, 'fail');
  }
);

for (const id of ['echo-song', 'lined-out-hymn']) {
  test(
    'verbatim exchange survives grade and revision for ' + id,
    { timeout: 120_000 },
    async (t) => {
      const host = await sessionHost(t);
      await host.begin();
      const seed = 11;
      const sweep = measured(
        await host.run('lyric_sweep', {
          catalog_form: id,
          seed_from: seed,
          count: 1,
          lines: 2,
          draw: ['melody'],
        })
      );
      assert.deepEqual(sweep.accepted_shown, [seed], sweep.report);
      const planned = await host.run('lyric_plan', { seed, lines: 2 });
      const { plan } = measured(await host.read(planned.operation_id, 'full'));
      assert.equal(plan.groups, '');
      assert.equal(plan.returns, '1,2');
      const screen = measured(
        await host.run('lyric_screen', { words: SCREEN, relation: 'class:RHYME' })
      );
      assert.equal(screen.exit_code, 0, SCREEN_REFUSED + JSON.stringify(screen));

      async function grade(tool, args) {
        const operation = await host.run(tool, { seed, lines: 2, ...args });
        const result = measured(await host.read(operation.operation_id, 'full'));
        assert.ok(result.coverage?.catalog_form, JSON.stringify(result));
        return result.coverage.catalog_form;
      }
      assert.equal((await grade('lyric_grade', { draft: ['one two', 'one two'] })).verdict, 'pass');
      assert.equal(
        (await grade('lyric_grade', { draft: ['one two', 'one three'] })).verdict,
        'fail'
      );
      await host.reconnect();
      assert.equal(
        (await grade('lyric_revise', { attempts: 0, max_rounds: 1, backtrack: 0 })).verdict,
        'fail'
      );
    }
  );
}

for (const [id, counts, repeats] of [
  ['canon', { 1.2: 2 }, [1, 1, 1]],
  ['round', { '1.1.1': 2, 1.2: 1, '1.2.1': 3 }, [2, 3]],
]) {
  test('independent timed voice scores for ' + id, { timeout: 300000 }, async (t) => {
    const host = await sessionHost(t);
    await host.begin();
    const selection = {
      catalog_form: id,
      catalog_variant: 0,
      catalog_counts: Object.entries(counts).map(([path, count]) => ({ path, count })),
    };
    const seed = 11,
      relation = 'class:RHYME',
      draft = ['one', 'two'];
    async function run(tool, args) {
      const op = await host.run(tool, args);
      return measured(await host.read(op.operation_id, 'full'));
    }
    const sweep = await run('lyric_sweep', {
      ...selection,
      seed_from: seed,
      count: 1,
      lines: 2,
      draw: ['functions', 'melody'],
    });
    assert.deepEqual(sweep.accepted_shown, [seed]);
    const { plan } = await run('lyric_plan', { seed, lines: 2 });
    assert.deepEqual(plan.request.song_form.imitationRepeats, repeats);
    const section = structuredClone(plan.sections[0]);
    const score = section.voice_score;
    assert.deepEqual(
      score.tracks.map((t) => t.phrases.length),
      repeats
    );
    const verdict = (r) => r.coverage.catalog_form.verdict;
    assert.equal(
      (await run('lyric_screen', { words: SCREEN, relation })).exit_code,
      0,
      SCREEN_REFUSED
    );
    assert.equal(verdict(await run('lyric_grade', { seed, draft })), 'pass');
    const revise = { attempts: 0, max_rounds: 1, backtrack: 0 };
    await host.reconnect();
    assert.equal(verdict(await run('lyric_revise', { seed, ...revise })), 'pass');
    await host.begin('edit');
    const bp = {
      sections: [section],
      vocal_roster: plan.vocal_roster,
      lines: plan.line_slots.map(({ bar, section, beat, duration }, i) => ({
        bar,
        section,
        beat,
        duration,
        text: draft[i],
      })),
    };
    const args = () => ({
      ...selection,
      groups: '1,2',
      relation,
      subdivision: 1,
      blueprint: JSON.stringify(bp),
    });
    const check = async () => verdict(await run('lyric_check', { ...args(), lines: draft }));
    assert.equal(await check(), 'pass');
    delete section.voice_score;
    assert.equal(await check(), 'unknown');
    section.voice_score = score;
    score.tracks[1].start = 0;
    assert.equal(await check(), 'fail');
    score.tracks[1].start = 1;
    score.tracks[1].phrases[0][0][0] += 10;
    assert.equal(await check(), 'fail');
    await host.reconnect();
    assert.equal(verdict(await run('lyric_revise', { ...args(), ...revise, draft })), 'fail');
  });
}
test(
  'printed prose paragraphs survive the writing grade, reconnect and revision',
  { timeout: 180000 },
  async (t) => {
    const host = await sessionHost(t);
    await host.begin();
    const seed = 11,
      relation = 'class:RHYME';
    const sweep = measured(
      await host.run('lyric_sweep', {
        seed_from: seed,
        count: 1,
        catalog_form: 'prose-poem',
        catalog_counts: [{ path: '1.1', count: 2 }],
        lines: 2,
        draw: ['functions', 'melody'],
      })
    );
    assert.deepEqual(sweep.accepted_shown, [seed], sweep.report);
    const op = await host.run('lyric_plan', { seed, lines: 2 });
    assert.match(
      op.tool_result.content[0].text,
      /unbroken paragraph/,
      JSON.stringify(op.tool_result)
    );
    assert.equal(
      measured(await host.read(op.operation_id, 'full')).plan.request.song_form.printedParagraphs,
      2
    );
    assert.equal(
      measured(await host.run('lyric_screen', { words: SCREEN, relation })).exit_code,
      0,
      SCREEN_REFUSED
    );
    async function grade(verb, args) {
      const op = await host.run(verb, { seed, lines: 2, ...args });
      const full = measured(await host.read(op.operation_id, 'full'));
      assert.ok(full.coverage?.catalog_form, full.report);
      return full.coverage.catalog_form;
    }
    assert.equal(
      (await grade('lyric_grade', { draft_text: 'One two.\r\n\r\nTwo three?' })).verdict,
      'pass'
    );
    const bad = await grade('lyric_grade', { draft: ['One two.', 'Two three'] });
    assert.equal(bad.verdict, 'fail');
    assert.deepEqual(
      bad.checks.filter((c) => c.outcome === 'fail').map((c) => c.kind),
      ['sentence-ending']
    );
    await host.reconnect();
    const revised = await grade('lyric_revise', { attempts: 0, max_rounds: 1, backtrack: 0 });
    assert.deepEqual(revised.checks, bad.checks);
  }
);

test(
  'measured lexical setting retains its obligations across registered workflow: duplex',
  { timeout: 240_000 },
  async (t) => {
    const host = await sessionHost(t);
    await host.begin();
    const id = 'duplex';
    const seed = 1;
    const relation = 'class:RHYME';
    const counts = Array.from({ length: 14 }, (_, i) => ({
      path: `1.${Math.floor(i / 2) + 1}.${(i % 2) + 1}.1`,
      count: 9,
    }));
    const sweep = measured(
      await host.run('lyric_sweep', {
        catalog_form: id,
        catalog_counts: counts,
        seed_from: seed,
        count: 1,
        draw: ['lines', 'functions', 'melody'],
      })
    );
    assert.deepEqual(sweep.accepted_shown, [seed], sweep.report);
    const planned = await host.run('lyric_plan', { seed });
    assert.match(planned.tool_result.content[0].text, /couplet boundary/);
    assert.equal(
      measured(await host.run('lyric_screen', { words: SCREEN, relation })).exit_code,
      0,
      SCREEN_REFUSED
    );
    const a = 'one two three four five six ten eight nine';
    const b = 'one two three four five six twelve eight nine';
    const draft = Array.from({ length: 14 }, (_, i) => (i === 0 || i === 13 || i % 2 ? a : b));
    async function assess(name, params) {
      const operation = await host.run(name, { seed, ...params });
      const full = measured(await host.read(operation.operation_id, 'full'));
      assert.ok(full.coverage?.catalog_form, full.stderr || full.report);
      return full.coverage.catalog_form;
    }
    const good = await assess('lyric_grade', { draft });
    assert.equal(
      good.verdict,
      'pass',
      JSON.stringify(good.checks.filter((c) => c.outcome !== 'pass'))
    );
    draft[2] = 'ten ten ten ten ten ten ten ten ten';
    const wrong = await assess('lyric_grade', { draft });
    assert.equal(wrong.verdict, 'unknown');
    await host.reconnect();
    const revised = await assess('lyric_revise', { attempts: 0, max_rounds: 1, backtrack: 0 });
    assert.equal(revised.verdict, 'unknown');
    assert.ok(revised.checks.some((c) => c.kind === 'role' && c.outcome === 'unknown'));
  }
);

test(
  'four scored voices hold the final tag line through reconnected revision',
  { timeout: 300000 },
  async (t) => {
    const host = await sessionHost(t),
      id = 'barbershop-tag',
      seed = 11,
      relation = 'class:RHYME';
    const selection = (n) => ({
      catalog_form: id,
      catalog_variant: 0,
      catalog_counts: [{ path: '1.1', count: n - 1 }],
    });
    async function run(tool, args) {
      const op = await host.run(tool, args);
      return measured(await host.read(op.operation_id, 'full'));
    }
    const expect = (result, outcome) =>
      assert.equal(
        result.coverage.catalog_form.verdict,
        outcome,
        JSON.stringify(result.coverage.catalog_form)
      );
    for (const lines of [2, 3, 4]) {
      await host.begin();
      const sweep = await run('lyric_sweep', {
        ...selection(lines),
        seed_from: seed,
        count: 1,
        lines,
        draw: ['functions', 'melody'],
      });
      assert.deepEqual(sweep.accepted_shown, [seed]);
      const { plan } = await run('lyric_plan', { seed, lines });
      const section = plan.sections[0],
        draft = ['one', 'two', 'three', 'four'].slice(0, lines);
      assert.equal(section.closing_chord.length, 4);
      assert.equal(
        (await run('lyric_screen', { words: SCREEN, relation })).exit_code,
        0,
        SCREEN_REFUSED
      );
      expect(await run('lyric_grade', { seed, draft }), 'pass');
      await host.reconnect();
      const revise = { attempts: 0, max_rounds: 1, backtrack: 0 };
      expect(await run('lyric_revise', { seed, ...revise }), 'pass');
      if (lines !== 3) continue;
      await host.begin('edit');
      const bp = {
        sections: [section],
        vocal_roster: plan.vocal_roster,
        lines: plan.line_slots.map(({ section, bar, beat, duration }, i) => ({
          section,
          bar,
          beat,
          duration,
          text: draft[i],
        })),
      };
      const args = () => ({
        ...selection(lines),
        groups: '1,2',
        relation,
        subdivision: 1,
        blueprint: JSON.stringify(bp),
      });
      const check = async (expected) =>
        expect(await run('lyric_check', { ...args(), lines: draft }), expected);
      await check('pass');
      const chord = section.closing_chord;
      delete section.closing_chord;
      await check('unknown');
      section.closing_chord = chord;
      chord[0].start++;
      await check('fail');
      chord[0].start--;
      chord[1].pitch_hz = chord[0].pitch_hz;
      await check('fail');
      await host.reconnect();
      expect(await run('lyric_revise', { ...args(), ...revise, draft }), 'fail');
    }
  }
);

for (const [id, variant, words, disclosure] of [
  ['didactic-cinquain', 0, [NOUN, ADJECTIVES, ING, PHRASES[3], SYNONYM], /four-word noun phrase/],
  [
    'diamante',
    0,
    [NOUN, ADJECTIVES, ING, [NOUN, SYNONYM, NOUN, SYNONYM].join(' '), ING, ADJECTIVES, SYNONYM],
    /pivot|four related nouns/,
  ],
  [
    'diamante',
    1,
    [POLE, ADJECTIVES, ING, [POLE, POLE, OPPOSITE, OPPOSITE].join(' '), ING, ADJECTIVES, OPPOSITE],
    /pivot|four related nouns/,
  ],
  [
    'tanka',
    1,
    [
      'one two',
      'one two three four',
      'one two three',
      'one two three four five',
      'one two three four five six',
    ],
    /English short–long–short–long–long/,
  ],
  ['gogyohka', 0, PHRASES, /linguistic phrasing/],
]) {
  test(
    'registered lexical phrase workflow: ' + id + '/' + variant,
    { timeout: 240_000 },
    async (t) => {
      const host = await sessionHost(t);
      await host.begin();
      const seed = ['gogyohka', 'tanka'].includes(id) ? 1 : 3;
      const relation = 'class:RHYME';
      const sweep = measured(
        await host.run('lyric_sweep', {
          catalog_form: id,
          catalog_variant: variant,
          seed_from: seed,
          count: 1,
          draw: ['lines', 'functions', 'melody'],
        })
      );
      assert.deepEqual(sweep.accepted_shown, [seed], sweep.report);
      const planned = await host.run('lyric_plan', { seed });
      assert.match(planned.tool_result.content[0].text, disclosure);
      assert.equal(
        measured(await host.run('lyric_screen', { words: SCREEN, relation })).exit_code,
        0,
        SCREEN_REFUSED
      );
      async function assess(name, params) {
        const op = await host.run(name, { seed, ...params });
        assert.ok(!op.tool_error, JSON.stringify(op.tool_result.content));
        const full = measured(await host.read(op.operation_id, 'full'));
        assert.ok(full.coverage?.catalog_form, full.stderr || full.report);
        return full.coverage.catalog_form;
      }
      const correct = await assess('lyric_grade', { draft: words });
      assert.equal(
        correct.verdict,
        'pass',
        JSON.stringify(correct.checks.filter((c) => c.outcome !== 'pass'))
      );
      const draft = [...words];
      draft[3] = id === 'tanka' ? 'one' : 'one two three four';
      const changed = await assess('lyric_grade', { draft });
      assert.equal(changed.verdict, 'unknown');
      await host.reconnect();
      const revised = await assess('lyric_revise', { attempts: 0, max_rounds: 1, backtrack: 0 });
      assert.equal(revised.verdict, 'unknown');
      assert.ok(revised.checks.some((c) => c.lines?.includes(4) && c.outcome === 'unknown'));
    }
  );
}

for (const [variant, draft] of [
  [0, RHYME.one.slice(0, 2)],
  [1, ['one', 'two', 'three', 'four']],
]) {
  test(
    'timed spoken close and repeated accompaniment variant ' + variant,
    { timeout: 300000 },
    async (t) => {
      const host = await sessionHost(t),
        seed = 11,
        relation = 'class:RHYME',
        selection = { catalog_form: 'talking-blues', catalog_variant: variant };
      await host.begin();
      async function run(tool, args) {
        const op = await host.run(tool, args);
        return measured(await host.read(op.operation_id, 'full'));
      }
      function expect(result, verdict) {
        const form = result.coverage.catalog_form;
        assert.equal(form.verdict, verdict, JSON.stringify(form));
        assert.ok(form.unassessed.includes('comic effect'));
      }
      const sweep = await run('lyric_sweep', {
        ...selection,
        seed_from: seed,
        count: 1,
        lines: draft.length,
        draw: ['functions', 'melody'],
      });
      assert.deepEqual(sweep.accepted_shown, [seed]);
      // Each group is declared perfect rhyme (`planPerfect` says why).
      const { plan, group_types } = await planPerfect(host, { seed, lines: draft.length });
      assert.ok(plan.line_slots.at(-1).speech_event);
      assert.equal(
        (await run('lyric_screen', { words: SCREEN, relation })).exit_code,
        0,
        SCREEN_REFUSED
      );
      expect(await run('lyric_grade', { seed, group_types, draft }), 'pass');
      await host.reconnect();
      const revise = { attempts: 0, max_rounds: 1, backtrack: 0 };
      expect(await run('lyric_revise', { seed, group_types, ...revise }), 'pass');
      await host.begin('edit');
      const bp = {
        sections: plan.sections,
        lines: plan.line_slots.map(({ section, bar, beat, duration, speech_event }, i) => ({
          section,
          bar,
          beat,
          duration,
          speech_event,
          text: draft[i],
        })),
      };
      const args = () => ({
        ...selection,
        groups: '1,2',
        relation,
        subdivision: 1,
        blueprint: JSON.stringify(bp),
      });
      const check = async (expected) =>
        expect(await run('lyric_check', { ...args(), lines: draft }), expected);
      await check('pass');
      const last = bp.lines.at(-1),
        speech = last.speech_event;
      delete last.speech_event;
      await check('unknown');
      last.speech_event = { ...speech, ticks: speech.ticks - 1 };
      await check('fail');
      last.speech_event = speech;
      bp.sections[0].accompaniment.figures[1][0].pitch_hz++;
      await check('fail');
      await host.reconnect();
      expect(await run('lyric_revise', { ...args(), ...revise, draft }), 'fail');
    }
  );
}

test(
  'catalog coverage locates unresolved readings in the draft and line-filtered detail',
  { timeout: 300_000 },
  async (t) => {
    const host = await sessionHost(t);
    const { tools } = await host.tools();
    const fields = (name) => tools.find((tool) => tool.name === name).inputSchema.properties;
    const catalog = JSON.parse(await readFile(new URL('../data/song-forms.json', import.meta.url)));
    const fixed = catalog.flatMap(({ id, patterns }) =>
      patterns
        .map(
          (_, variant) => projectSongFormCreation(realizeForm(catalog, id, { variant })).contract
        )
        .filter(Boolean)
    );
    const candidates = await automaticFormCandidates({ seed_from: WORDS.seed });
    const available = new Set(candidates);
    const n = fields('lyric_screen').words.minItems;
    const drawOptions = (seed) => ({
      tag: 'catalog-refusal',
      seed,
      n,
      nonwords: n,
      wordList: true,
      letters: true,
      readable: true,
    });
    const population = [];
    const probe = drawLines(drawOptions(WORDS.seed)).nonwords.join('-');
    for (const form of [...fixed, ...candidates]) {
      const length = form.sections.reduce(
        (sum, s) => sum + (s.lines ?? CREATION_LIMITS.minLines),
        0
      );
      const lines = Array.from({ length }, () => ({ text: probe }));
      const { checks } = gradeObservations(catalog, form.id, { ...form, lines });
      for (const check of checks) {
        if (check.outcome === 'unknown' && check.readingField) population.push({ form, check });
      }
    }
    const groups = Map.groupBy(population, ({ check }) =>
      JSON.stringify([check.kind, check.readingField])
    );
    assert.ok(groups.size);
    const targets = population.filter(
      ({ form, check }) =>
        available.has(form) && check.kind === check.readingField && check.lines?.length === 1
    );
    const measures = Map.groupBy(targets, ({ check }) => check.kind);
    assert.ok(measures.size);
    const draws = Object.values(
      drawBatch(
        Object.fromEntries(
          [...measures.keys()].map((kind, i) => [kind, drawOptions(WORDS.seed + i)])
        )
      )
    );
    const samples = [];
    for (const draw of draws) {
      for (const group of groups.values()) {
        const { form, check } = group[draw.seed % group.length];
        const lines = check.lines ?? form.rhymeGroups.flat().sort((a, b) => a - b);
        assert.ok(lines.length, JSON.stringify(check));
        samples.push({ check: { ...check, lines }, pieces: draw.nonwords });
      }
    }
    execFileSync(
      process.env.LYRIC_PYTHON || 'python3',
      [
        '-B',
        '-c',
        `
import json, sys
from quality.revise import Lexicon, _catalog_refusal
lex = Lexicon()
for sample in json.load(sys.stdin):
    check, pieces = sample["check"], sample["pieces"]
    locations = sorted(set(check["lines"] + check.get("comparedLines", [])))
    word = "-".join(pieces)
    row = _catalog_refusal(lex, [word] * max(locations), check)
    issues = row["reading_issues"]
    assert [(i["line"], i["piece"]) for i in issues] == [(n, p) for n in locations for p in pieces], row
    assert all(i["word"] == word and i["reason"] for i in issues), row
`,
      ],
      { cwd: new URL('../lyric-harness/', import.meta.url), input: JSON.stringify(samples) }
    );
    console.log('Catalog reading samples', samples.length, [...groups.keys()]);
    for (const [index, group] of [...measures.values()].entries()) {
      const draw = draws[index];
      await host.begin();
      let from = draw.seed;
      let target, sweep;
      do {
        target = group[from % group.length];
        sweep = measured(
          await host.run('lyric_sweep', {
            ...catalogSelection({ song_form: target.form }),
            draw: DRAWABLE,
            seed_from: from,
            count: fields('lyric_sweep').count.minimum,
          })
        );
        if (!sweep.accepted_shown.length) {
          assert.ok(
            sweep.planner_refusals?.some((r) => r.scope === 'seed'),
            sweep.report
          );
          assert.ok(sweep.window.next_seed_from > from);
          from = sweep.window.next_seed_from;
        }
      } while (!sweep.accepted_shown.length);
      const seed = sweep.accepted_shown[from % sweep.accepted_shown.length];
      const {
        kind,
        lines: [line],
      } = target.check;
      const tag = draw.tag;
      const planned = await host.run('lyric_plan', { seed });
      const { plan } = measured(await host.read(planned.operation_id, 'full'));
      const words = draw.words.map(({ word }) => word);
      measured(await host.run('lyric_screen', { words }));
      const source = drawLines({
        tag: `${tag}/draft`,
        seed,
        n: plan.total_lines,
        nonwords: words.length,
        readable: true,
        plain: true,
        letters: true,
      });
      const draft = source.lines.map(({ line }) => line);
      const word = source.nonwords.join('-');
      draft[line - 1] = [...words, word].join(' ');
      const token = draft[line - 1].split(' ').indexOf(word) + 1;
      const op = await host.run('lyric_grade', { seed, draft });
      const summary = measured(op);
      assert.equal(summary.exit_code, 2);
      assert.equal(summary.certified, false);
      assert.match(summary.next, /`blocking`/);
      const { coverage } = measured(
        await host.call('get_operation', {
          operation_id: op.operation_id,
          detail: 'coverage',
          lines: [line],
        })
      );
      const rows = coverage.obligations.filter((o) => o.layer === 'catalog_form');
      assert.ok(rows.every((row) => row.lines.includes(line)));
      const [row, ...duplicates] = rows.filter((o) => o.kind === kind);
      assert.ok(row && !duplicates.length, JSON.stringify(rows));
      assert.equal(row.status, 'refused');
      assert.deepEqual(row.lines, [line]);
      assert.ok(summary.blocking.some((s) => s.includes(row.id)));
      assert.deepEqual(
        row.reading_issues.map((issue) => issue.piece),
        source.nonwords
      );
      for (const issue of row.reading_issues) {
        assert.equal(issue.token, token);
        assert.equal(issue.word, word);
        assert.equal(issue.line, line);
        assert.equal(issue.source, 'unknown');
        assert.ok(issue.reason);
        for (const text of [summary.next, ...summary.blocking.filter((s) => s.includes(row.id))]) {
          assert.ok(
            text.includes(row.id) &&
              text.includes(`L${line} token ${token} “${word}”`) &&
              text.includes(issue.reason),
            text
          );
        }
      }
    }
  }
);

test(
  'editorial function readings bind the submitted text through grade, reconnect and revision',
  { timeout: 300_000 },
  async (t) => {
    const host = await sessionHost(t);
    await host.begin();
    const seed = 11;
    const lines = 4;
    const relation = 'class:RHYME';
    const selection = { catalog_form: 'goodnight-ballad' };
    const sweep = measured(
      await host.run('lyric_sweep', {
        ...selection,
        seed_from: seed,
        count: 1,
        lines,
        draw: ['functions', 'melody'],
      })
    );
    assert.deepEqual(sweep.accepted_shown, [seed], sweep.report);
    const planned = await host.run('lyric_plan', { seed, lines });
    const { plan } = measured(await host.read(planned.operation_id, 'full'));
    assert.deepEqual(
      plan.sections.map((s) => s.divisionPath.at(-1).role),
      ['confession', 'farewell']
    );
    const screened = measured(await host.run('lyric_screen', { words: SCREEN, relation }));
    assert.ok([0, 3].includes(screened.exit_code), JSON.stringify(screened));
    const draft = ['one two', 'two three', 'three four', 'four five'];
    const grade = async (tool, args) => {
      const op = await host.run(tool, { seed, ...args });
      const summary = measured(op);
      assert.notEqual(summary.measurement_status, 'refused', JSON.stringify(summary));
      const full = measured(await host.read(op.operation_id, 'full'));
      assert.ok(full.coverage?.catalog_form, full.stderr || full.report);
      if (tool === 'lyric_grade' && full.coverage.catalog_form.verdict === 'unknown') {
        const rows = full.coverage.obligations.filter(
          (o) => o.kind === 'declared-textual-function'
        );
        const blocked = summary.blocking.filter((s) => s.includes('declared-textual-function'));
        assert.equal(blocked.length, plan.sections.length);
        assert.doesNotMatch(blocked.join(' '), /pronunciations/);
        assert.equal(rows.length, plan.sections.length);
        for (const [index, section] of plan.sections.entries()) {
          const { role } = section.divisionPath.at(-1);
          assert.ok(
            blocked.some(
              (s) =>
                s.includes(`section ${index + 1} (${role})`) &&
                s.includes('catalog_function_readings')
            )
          );
          assert.ok(
            rows.some(
              (row) => row.section === index + 1 && row.role === role && row.status === 'refused'
            )
          );
        }
      }
      return full.coverage.catalog_form;
    };
    const first = await grade('lyric_grade', { draft });
    assert.equal(first.verdict, 'unknown');
    const readings = first.checks
      .filter((c) => c.kind === 'declared-textual-function')
      .map(({ section, role, draft_sha256 }) => ({
        section,
        role,
        draft_sha256,
        judgment: 'affirmed',
        source: 'test reviewer',
        reason: 'test judgment for this passage',
      }));
    assert.equal(readings.length, 2);
    assert.deepEqual(
      readings.map((r) => r.role),
      ['confession', 'farewell']
    );
    const altered = ['three', ...draft.slice(1)];
    const stale = await grade('lyric_grade', {
      draft: altered,
      catalog_function_readings: readings,
    });
    assert.equal(stale.verdict, 'unknown');
    assert.ok(
      stale.checks
        .filter((c) => c.kind === 'declared-textual-function')
        .every((c) => c.outcome === 'unknown')
    );
    const rejected = await grade('lyric_grade', {
      draft,
      catalog_function_readings: [readings[0], { ...readings[1], judgment: 'rejected' }],
    });
    assert.equal(rejected.verdict, 'fail');
    const accepted = await grade('lyric_grade', { draft, catalog_function_readings: readings });
    assert.equal(accepted.verdict, 'pass', JSON.stringify(accepted.checks));
    assert.ok(
      accepted.checks
        .filter((c) => c.kind === 'declared-textual-function')
        .every((c) => c.basis === 'attributed editorial reading')
    );
    await host.reconnect();
    const carried = await grade('lyric_revise', { attempts: 0, backtrack: 0, max_rounds: 1 });
    assert.deepEqual(carried, accepted);
  }
);

test(
  'changing the Bop refrain fails independently of editorial readings',
  { timeout: 300_000 },
  async (t) => {
    const host = await sessionHost(t);
    await host.begin();
    const seed = 11,
      lines = 23,
      relation = 'class:RHYME';
    const sweep = measured(
      await host.run('lyric_sweep', {
        catalog_form: 'bop',
        catalog_variant: 0,
        seed_from: seed,
        count: 1,
        lines,
        draw: ['functions', 'melody'],
      })
    );
    assert.deepEqual(sweep.accepted_shown, [seed], sweep.report);
    const planned = await host.run('lyric_plan', { seed, lines });
    const { plan } = measured(await host.read(planned.operation_id, 'full'));
    assert.deepEqual(plan.request.song_form.returnGroups, [[7, 16, 23]]);
    assert.equal(
      measured(await host.run('lyric_screen', { words: SCREEN, relation })).exit_code,
      0,
      SCREEN_REFUSED
    );
    const draft = Array.from(
      { length: lines },
      (_, i) => ['one two', 'three four', 'five six'][i % 3]
    );
    draft[15] = draft[22] = draft[6];
    const grade = async (args) => {
      const op = await host.run('lyric_grade', { seed, draft, ...args });
      const full = measured(await host.read(op.operation_id, 'full'));
      assert.ok(full.coverage?.catalog_form, full.stderr || full.report);
      return full.coverage.catalog_form;
    };
    const first = await grade({});
    assert.equal(first.verdict, 'unknown');
    assert.ok(first.checks.some((c) => c.kind === 'returns' && c.outcome === 'pass'));
    const readings = first.checks
      .filter((c) => c.kind === 'declared-textual-function')
      .map(({ section, role, draft_sha256 }) => ({
        section,
        role,
        draft_sha256,
        judgment: 'affirmed',
        source: 'test reviewer',
        reason: 'fixture reading',
      }));
    assert.deepEqual(
      readings.map((c) => c.role),
      ['problem', 'exploration', 'resolution-or-attempt']
    );
    assert.equal((await grade({ catalog_function_readings: readings })).verdict, 'pass');
    draft[22] = 'seven eight';
    const changed = await grade({ catalog_function_readings: readings });
    assert.equal(changed.verdict, 'fail');
    assert.ok(changed.checks.some((c) => c.kind === 'returns' && c.outcome === 'fail'));
    assert.ok(
      changed.checks
        .filter((c) => c.kind === 'declared-textual-function')
        .every((c) => c.outcome === 'unknown')
    );
  }
);

test(
  'Limerick keeps its audible rhyme and stress tests when a closing-line reading is supplied',
  { timeout: 300_000 },
  async (t) => {
    const host = await sessionHost(t);
    await host.begin();
    const seed = 11,
      lines = 5,
      relation = 'class:RHYME';
    const sweep = measured(
      await host.run('lyric_sweep', {
        catalog_form: 'limerick',
        seed_from: seed,
        count: 1,
        lines,
        draw: ['functions', 'melody'],
      })
    );
    assert.deepEqual(sweep.accepted_shown, [seed], sweep.report);
    // Each group is declared perfect rhyme (`planPerfect` says why).
    const { plan, group_types } = await planPerfect(host, { seed, lines });
    assert.deepEqual(plan.request.song_form.rhymeGroups, [
      [1, 2, 5],
      [3, 4],
    ]);
    assert.deepEqual(
      plan.request.song_form.lineRequirements.map((r) => r.stresses),
      [3, 3, 2, 2, 3]
    );
    assert.equal(
      measured(await host.run('lyric_screen', { words: SCREEN, relation })).exit_code,
      0,
      SCREEN_REFUSED
    );
    const get = async (draft, readings) => {
      const op = await host.run('lyric_grade', {
        seed,
        group_types,
        draft,
        ...(readings && { catalog_function_readings: readings }),
      });
      const result = measured(await host.read(op.operation_id, 'full'));
      assert.ok(result.coverage?.catalog_form, result.stderr || result.report);
      return result.coverage.catalog_form;
    };
    const feet = (...words) => words.map((word) => 'of the ' + word).join(' ');
    const [lift, other, third, fourth] = LIFTS;
    const draft = [
      feet(lift, other, 'three'),
      feet(third, fourth, RHYME.three[0]),
      feet(lift, 'two'),
      feet(other, RHYME.two[0]),
      feet(lift, RHYME.two[0], RHYME.three[1]),
    ];
    const first = await get(draft);
    const checks = (form, kind) => form.checks.filter((c) => c.kind === kind);
    assert.ok(
      checks(first, 'rhyme').every((c) => c.outcome === 'pass'),
      JSON.stringify(first.checks)
    );
    assert.equal(checks(first, 'stresses').length, 5);
    assert.deepEqual(
      checks(first, 'regular-anapestic-line').map((c) => c.outcome),
      Array(5).fill('pass')
    );
    assert.ok(
      checks(first, 'stresses').every((c) => c.outcome === 'pass'),
      JSON.stringify(first.checks)
    );
    assert.equal(first.verdict, 'unknown');
    const { section, role, draft_sha256, focusLine } = checks(
      first,
      'declared-textual-function'
    )[0];
    assert.equal(focusLine, 5);
    const readings = [
      {
        section,
        role,
        draft_sha256,
        source: 'test reviewer',
        reason: 'fixture judgment',
        judgment: 'affirmed',
      },
    ];
    assert.equal((await get(draft, readings)).verdict, 'pass');
    const sameCount = await get(
      [`${lift} of the of the ${other} of the three`, ...draft.slice(1)],
      readings
    );
    assert.equal(sameCount.verdict, 'fail');
    assert.ok(checks(sameCount, 'stresses').every((c) => c.outcome === 'pass'));
    assert.ok(checks(sameCount, 'rhyme').every((c) => c.outcome === 'pass'));
    assert.ok(checks(sameCount, 'regular-anapestic-line').some((c) => c.outcome === 'fail'));
    const nonmatching = await get([...draft.slice(0, 4), other + ' ' + ODD], readings);
    assert.equal(nonmatching.verdict, 'fail');
    assert.ok(checks(nonmatching, 'stresses').some((c) => c.outcome === 'fail'));
    assert.ok(checks(nonmatching, 'rhyme').some((c) => c.outcome === 'fail'));
    assert.ok(
      checks(nonmatching, 'declared-textual-function').every((c) => c.outcome === 'unknown')
    );
  }
);

test(
  'automatic catalog selection is recorded before a generic song is planned',
  { timeout: 120_000 },
  async (t) => {
    const host = await sessionHost(t);
    await host.begin();
    const sweep = measured(await host.run('lyric_sweep', { seed_from: 11, count: 4 }));
    assert.equal(sweep.exit_code, 0, sweep.report);
    const selection = sweep.catalog_selection;
    assert.ok(selection.catalog_form);
    assert.ok(Number.isInteger(selection.catalog_variant));
    assert.ok(Array.isArray(selection.catalog_counts));
    assert.ok(sweep.accepted_shown.length);

    await host.reconnect();
    const operation = await host.run('lyric_plan', { seed: sweep.accepted_shown[0] });
    const { plan } = measured(await host.read(operation.operation_id, 'full'));
    const form = plan.request.song_form;
    assert.equal(form.id, selection.catalog_form);
    assert.equal(form.variant, selection.catalog_variant);
    assert.deepEqual(
      Object.entries(form.counts).map(([path, count]) => ({ path, count })),
      selection.catalog_counts
    );
  }
);

test(
  'a catalog form drawn for a constrained request is still used at grading',
  { timeout: 120_000 },
  async (t) => {
    const host = await sessionHost(t);
    await host.begin();
    const sweep = measured(
      await host.run('lyric_sweep', {
        seed_from: 11,
        count: 4,
        lines: 2,
      })
    );
    assert.equal(sweep.exit_code, 0, sweep.report);
    const seed = sweep.accepted_shown[0];
    const planOp = await host.run('lyric_plan', { seed, lines: 2 });
    const { plan } = measured(await host.read(planOp.operation_id, 'full'));
    assert.equal(plan.total_lines, 2);
    assert.equal(plan.request.song_form.id, sweep.catalog_selection.catalog_form);
    assert.equal(
      measured(await host.run('lyric_screen', { words: SCREEN, relation: 'class:RHYME' }))
        .exit_code,
      0,
      SCREEN_REFUSED
    );
    const gradeOp = await host.run('lyric_grade', { seed, draft: RHYME.one.slice(0, 2) });
    const grade = measured(await host.read(gradeOp.operation_id, 'full'));
    assert.equal(
      grade.coverage?.catalog_form?.id,
      sweep.catalog_selection.catalog_form,
      grade.report
    );
  }
);

test('an automatic catalog sweep that every setting refuses names the planner reason', async () => {
  // With no form named, the sweep tries each catalog setting in turn. When
  // all of them refuse, the planner's own reason reaches the caller, grouped
  // once over the settings that share it, instead of one generic sentence.
  const { buildServer } = await import('./tools.js');
  const server = buildServer({ task: { domain: 'lyrics' } });
  const [a, b] = InMemoryTransport.createLinkedPair();
  const client = new Client({ name: 'sweep-reasons', version: '1' }, { capabilities: {} });
  await server.connect(a);
  await client.connect(b);
  try {
    const result = await client.callTool({
      name: 'lyric_sweep',
      arguments: { seed_from: 1, count: 2, functions: 'nosuchfn' },
    });
    const v = verdictOf(result);
    assert.equal(v.exit_code, 2, JSON.stringify(result.content));
    assert.match(v.refusal, /refused for one reason: .*no such section function/);
    // The detail lines sit under the headline, four spaces in.
    const lines = v.report
      .split('\n')
      .filter((l) => l.startsWith('    ') && /no such section function/.test(l));
    assert.equal(lines.length, 1, v.report);
    assert.match(lines[0], /^ {4}request — /);
    // The connector reads the same reason as a field: one entry, naming
    // settings by form and variant, with no setting planned.
    assert.equal(v.planner_refusals.length, 1, JSON.stringify(v.planner_refusals));
    assert.equal(v.planner_refusals[0].scope, 'request');
    assert.match(v.planner_refusals[0].reason, /no such section function/);
    assert.ok(v.planner_refusals[0].names.every((s) => /^[a-z0-9-]+:\d+$/.test(s)));
    assert.equal(v.catalog_sweep.planned_settings, 0);
    // Every setting tried gave this one reason, counted per setting.
    assert.equal(v.planner_refusals[0].setting_count, v.catalog_sweep.settings);
    assert.match(v.meaning, /turned down before any seed was planned/);
  } finally {
    await client.close();
    await server.close();
  }
});

test('an automatic catalog sweep whose settings plan but meet no want says so', async () => {
  // Some settings plan two-line songs that fail the want; the rest are
  // refused. The headline and meaning name the planned settings, and the
  // reasons come widest first with counts that reconcile.
  const { buildServer } = await import('./tools.js');
  const server = buildServer({ task: { domain: 'lyrics' } });
  const [a, b] = InMemoryTransport.createLinkedPair();
  const client = new Client({ name: 'sweep-unmet', version: '1' }, { capabilities: {} });
  await server.connect(a);
  await client.connect(b);
  try {
    const result = await client.callTool({
      name: 'lyric_sweep',
      arguments: { seed_from: 1, count: 3, lines: 2, want: ['lines>=140'] },
    });
    const v = verdictOf(result);
    assert.equal(v.exit_code, 2, JSON.stringify(result.content));
    const { settings, planned_settings: planned } = v.catalog_sweep;
    assert.equal(v.window.next_seed_from, v.window.seed_from + v.window.count);
    assert.deepEqual(v.outcome, {
      kind: 'next_call',
      by: 'writer',
      call: { tool: 'lyric_sweep', args: { seed_from: v.window.next_seed_from } },
    });
    assert.ok(planned > 0 && planned <= settings, JSON.stringify(v.catalog_sweep));
    const said = `${planned} of the ${settings} settings tried planned seeds`;
    assert.ok(v.refusal.includes(said), v.refusal);
    assert.ok(v.meaning.includes(said), v.meaning);
    assert.match(v.meaning, /lists only what the planner turned down/);
    assert.match(v.report, new RegExp(`planned, but no seed met every want — ${planned} setting`));
    const reasons = v.planner_refusals;
    assert.ok(reasons.length > 1, JSON.stringify(reasons));
    for (const [i, g] of reasons.entries()) {
      assert.ok(g.setting_count >= 1 && g.setting_count <= settings);
      assert.ok(g.names.length + g.more_names <= g.setting_count);
      if (i) assert.ok(reasons[i - 1].setting_count >= g.setting_count, 'widest reason first');
    }
  } finally {
    await client.close();
    await server.close();
  }
});

groupedTests.complete();
