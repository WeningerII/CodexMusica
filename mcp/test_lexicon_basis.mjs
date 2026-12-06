// THE SUPPLEMENT A RUN READS, AND THAT IT KEEPS READING IT (lexicon_basis.js).
//
// Acceptance fixtures for the activation/version seam agreed on PR #519
// (comment 6102572994): new-default grade -> omitted revise; a legacy record
// stays on CMUdict alone under a newer default; explicit mismatches; raw,
// cached-run and session reload; unknown versions and a saved sha256 that is
// not the shipped file's; and the identity every verdict carries. The
// checkpoint path is covered in test_lyric_state.mjs (it needs the kitchen
// writer fixture); the harness's own version refusals in
// lyric-harness/quality/test_lexicon_supplement.py section 12.
import assert from 'node:assert/strict';
import test from 'node:test';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js';
import { buildServer } from './tools.js';
import { connectConnector } from './client.js';
import { RUNS, LYRIC_TOOL_SCHEMAS, _argvInternals, _verdictInternals } from './lyric_tools.js';
import { decodeState, encodeState } from './state_codec.js';
import { creationRefusal, recordCreation } from './lyric_workflow.js';
import {
  applyLexiconBasis,
  lexiconGlobals,
  LEXICON_CHOICES,
  LEXICON_MANIFEST,
  NONE,
  UNAVAILABLE,
} from './lexicon_basis.js';
import { stated } from './statement_fixture.mjs';
import { drawBatch } from './corpus_lines.mjs';
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

// Every line this file sends is drawn by seed from the song collection (the
// owner's rule, 1 Dec 2026: no typed writing in tests). None of these checks
// reads what the lines say, only the basis each run records.
const DRAWN = drawBatch({
  rows: { n: 2, tag: 'lexicon-basis/rows', words: '1-4', plain: true },
  open: {
    n: 16,
    tag: 'lexicon-basis/open',
    words: '2-6',
    plain: true,
    readable: true,
    keyed: true,
  },
  song: {
    n: 12,
    tag: 'lexicon-basis/song',
    words: '4-8',
    plain: true,
    readable: true,
    keyed: true,
  },
});
const DRAW = `corpus draw seed ${DRAWN.rows.seed}`;
const SONG = DRAWN.song.lines.map((d) => d.line);
const endWord = (line) =>
  line
    .match(/[A-Za-z]+(?:'[A-Za-z]+)*/g)
    .at(-1)
    .toLowerCase();
// How many readings the staged dictionary lists for each word, every reading
// counted (`word(2)` rows included).
const readingCounts = (words) => {
  const want = new Set(words);
  const counts = new Map(words.map((w) => [w, 0]));
  const dict = readFileSync(new URL('../lyric-harness/cmudict.dict', import.meta.url), 'utf8');
  for (const row of dict.split('\n')) {
    const head = row.slice(0, row.indexOf(' ')).replace(/\(\d+\)$/, '');
    if (want.has(head)) counts.set(head, counts.get(head) + 1);
  }
  return counts;
};
// The open run's lines. Each end word must have one dictionary reading: with
// two (be: B IY1 and B IY0, at seed 6), the rewrite's rhyme pair is left
// unjudged, the continued run ends uncertified, and the moved declaration is
// never reached. A drawn line whose end word has more or fewer is passed over
// and printed, before any run.
const OPEN_COUNTS = readingCounts(DRAWN.open.lines.map((d) => endWord(d.line)));
const OPEN_PASSED = [];
const OPEN_LINES = DRAWN.open.lines
  .map((d) => d.line)
  .filter((line) => {
    const n = OPEN_COUNTS.get(endWord(line));
    if (n !== 1) OPEN_PASSED.push(`${endWord(line)} has ${n} readings`);
    return n === 1;
  })
  .slice(0, 4);
assert.equal(OPEN_LINES.length, 4, `${DRAW}: too few open lines [${OPEN_PASSED.join('; ')}]`);
console.log(`lexicon basis open lines: ${DRAW}, passed over [${OPEN_PASSED.join('; ')}]`);

// The lookup's word pair. Its first word is one only the default supplement
// reads: a word of that version's file that the dictionary lacks, picked by
// seed. A hyphenated number compound does not qualify: the reader reads it by
// its parts, so the dictionary alone reads it too (measured: seventy-two /
// blue is typed with no supplement). Its partner is drawn from the words songs
// end lines on whose rhyme key is the first word's, from its last stressed
// vowel on.
const SUPPLEMENT_PAIR = `
import sys, json, random, re
sys.path.insert(0, ".")
from quality import corpus_lines as CL
tag = sys.argv[1]
m = json.load(open("data/lexicon_supplement_versions.json"))
path = next(v["path"] for v in m["versions"] if v["id"] == m["default"])
first = {}
for row in open(path, encoding="utf-8"):
    if row.startswith(("#", "word\\t")):
        continue
    w, ph = row.rstrip("\\n").split("\\t")[:2]
    first.setdefault(w, ph.split())
own = sorted(w for w in first if w not in CL.cmudict() and "-" not in w)
word = random.Random(f"{CL.seed()}/{tag}").choice(own)
ph = first[word]
at = max(i for i, p in enumerate(ph) if p[-1] in "12")
key = tuple(re.sub(r"\\d", "", p) for p in ph[at:])
partners = CL.draw_words(6, tag, where=lambda w: w != word and CL.end_key(w, "rhyme") == key)
print(json.dumps({"seed": CL.seed(), "word": word, "own": own,
                  "partners": [p["word"] for p in partners]}))
`;
const HARNESS = fileURLToPath(new URL('../lyric-harness/', import.meta.url));

const V1 = LEXICON_MANIFEST.versions.find((v) => v.id === 'v1');
const DEFAULT = LEXICON_MANIFEST.versions.find((v) => v.id === LEXICON_MANIFEST.default);
const ZERO = '0'.repeat(64);
const READERS = [
  'lyric_screen',
  'lyric_grade',
  'lyric_revise',
  'lyric_check',
  'lyric_verify',
  'lyric_recover',
  // M-321: the lookup reads the same basis the screen does.
  'lyric_types',
];

const verdictOf = (result) => {
  for (const block of result.content || []) {
    try {
      const v = JSON.parse(block.text);
      if (typeof v.exit_code === 'number') return v;
    } catch {
      /* a render block */
    }
  }
  throw Error(
    (result.content || [])
      .map((c) => c.text)
      .join('\n')
      .slice(0, 1500)
  );
};
const text = (result) => (result.content || []).map((c) => c.text).join('\n');

test('the manifest ships v1 at the bytes #522 shipped, and the published choices are its ids', () => {
  assert.equal(V1.sha256, '452d7aae056ed67f6bff94b76bf6f5df66516ce9e1c95d31796d45a8a92957f7');
  assert.deepEqual(LEXICON_CHOICES, [NONE, ...LEXICON_MANIFEST.versions.map((v) => v.id)]);
  for (const name of READERS) {
    const field = LYRIC_TOOL_SCHEMAS[name].lexicon_supplement;
    assert(field, `${name} declares lexicon_supplement`);
    assert.equal(field.parse('v1'), 'v1');
    assert.equal(field.parse(NONE), NONE);
    assert.throws(() => field.parse('v9'), `${name} refuses an unshipped id at the schema`);
    assert(LYRIC_TOOL_SCHEMAS[name].lexicon_supplement_sha256, `${name} carries the sha256`);
  }
  for (const name of ['lyric_sweep', 'lyric_plan'])
    assert.equal(LYRIC_TOOL_SCHEMAS[name]?.lexicon_supplement, undefined, `${name} reads no words`);
});

test('inheritance first, then the default: new work reads the default, a legacy record stays on none', () => {
  const fresh = applyLexiconBasis({});
  assert.equal(fresh.lexicon_supplement, DEFAULT.id);
  assert.equal(fresh.lexicon_supplement_sha256, DEFAULT.sha256);
  const legacy = applyLexiconBasis({}, { continuing: true });
  assert.equal(legacy.lexicon_supplement, NONE);
  assert.equal(legacy.lexicon_supplement_sha256, undefined);
  const carried = applyLexiconBasis(
    { lexicon_supplement: 'v1', lexicon_supplement_sha256: V1.sha256 },
    { continuing: true }
  );
  assert.equal(carried.lexicon_supplement, 'v1');
  const explicitNone = applyLexiconBasis({ lexicon_supplement: NONE });
  assert.equal(explicitNone.lexicon_supplement, NONE);
  assert.deepEqual(lexiconGlobals(explicitNone), []);
  assert.deepEqual(lexiconGlobals(fresh), [
    `--lexicon-supplement=${DEFAULT.id}`,
    `--lexicon-supplement-sha256=${DEFAULT.sha256}`,
  ]);
  // globalsFor resolves the basis before it spells the verb.
  const args = {};
  assert.deepEqual(_argvInternals.globalsFor(args), lexiconGlobals(fresh));
  assert.equal(args.lexicon_supplement, DEFAULT.id);
});

test('an unshipped version or a saved sha256 that is not the shipped file refuses, never substitutes', () => {
  assert.throws(
    () => applyLexiconBasis({ lexicon_supplement: 'v9' }),
    (e) => {
      assert(e.isRefusal);
      assert.match(e.message, new RegExp(`^${UNAVAILABLE}: .*v9.*it ships: v1`));
      return true;
    }
  );
  assert.throws(
    () => applyLexiconBasis({ lexicon_supplement: 'v1', lexicon_supplement_sha256: ZERO }),
    new RegExp(`${UNAVAILABLE}: the run was graded under lexicon supplement v1 with sha256 ${ZERO}`)
  );
  assert.throws(
    () => applyLexiconBasis({ lexicon_supplement: NONE, lexicon_supplement_sha256: V1.sha256 }),
    new RegExp(UNAVAILABLE)
  );
});

test('every verdict names its basis from the authenticated record, null/null for CMUdict alone', () => {
  const record = (lexicon) =>
    _verdictInternals.verdictOf({
      code: 0,
      stdout: '',
      stderr: '',
      lyric_result: { version: 1, status: 'graded', final_draft: ['a'], findings: [], lexicon },
    });
  assert.deepEqual(record({ supplement_id: 'v1', sha256: V1.sha256 }).lexicon, {
    supplement_id: 'v1',
    sha256: V1.sha256,
  });
  assert.deepEqual(record({ supplement_id: null, sha256: null }).lexicon, {
    supplement_id: null,
    sha256: null,
  });
  assert.equal(record({ supplement_id: 'v1', sha256: 'short' }).lexicon, undefined);
  assert.equal(record(undefined).lexicon, undefined);
});

// ── The creation receipt: a grade binds its basis; a revision inherits it ──
function plannedTask() {
  const t = { domain: 'lyrics', phase: 'create' };
  t.workflow = {
    version: 1,
    sweeps: [{ args: { lines: 2 }, accepted: [3] }],
    screen: { words: [], relation: null },
    plan: { sha256: 'p'.repeat(64), request: { seed: 3, lines: 2 }, lines: 2 },
    grade: null,
    started: null,
  };
  return t;
}
const coverage = {
  scope: 'requested_layers',
  pairs_mandated: 0,
  pairs_judged: 0,
  pairs_refused: 0,
  certified: true,
  obligations: [{ id: 'meter:L1', layer: 'meter', status: 'answered' }],
  refused_obligations: [],
};
const draft = DRAWN.rows.lines.map((d) => d.line);
const gradeVerdict = (lexicon) => ({
  ..._verdictInternals.verdictOf({
    code: 0,
    stdout: '',
    stderr: '',
    lyric_result: {
      version: 1,
      status: 'graded',
      coverage,
      final_draft: draft,
      findings: [],
      ...(lexicon === undefined ? {} : { lexicon }),
    },
  }),
  plan_sha256: 'p'.repeat(64),
});

test('new-default grade -> omitted revise inherits the graded version and its bytes', () => {
  const t = plannedTask();
  // The grade call omitted the field; the tool applied the default, and the
  // receipt takes what the authenticated record says it read.
  recordCreation(
    t,
    'lyric_grade',
    { seed: 3, draft },
    gradeVerdict({ supplement_id: 'v1', sha256: V1.sha256 })
  );
  assert.equal(t.workflow.grade.readings.lexicon_supplement, 'v1');
  assert.equal(t.workflow.grade.readings.lexicon_supplement_sha256, V1.sha256);
  const args = { seed: 3, draft };
  assert.equal(creationRefusal(t, 'lyric_revise', args), null);
  assert.equal(args.lexicon_supplement, 'v1');
  assert.equal(args.lexicon_supplement_sha256, V1.sha256);
  for (const moved of [{ lexicon_supplement: NONE }, { lexicon_supplement_sha256: ZERO }])
    assert.match(
      creationRefusal(t, 'lyric_revise', { seed: 3, draft, ...moved }),
      /CREATION_GRADE/
    );
  assert.equal(
    creationRefusal(t, 'lyric_revise', { seed: 3, draft, lexicon_supplement: 'v1' }),
    null,
    'restating the graded version is not a move'
  );
});

test('a grade read on CMUdict alone, and a receipt from before the field, revise on none', () => {
  const t = plannedTask();
  recordCreation(
    t,
    'lyric_grade',
    { seed: 3, draft, lexicon_supplement: NONE },
    gradeVerdict({ supplement_id: null, sha256: null })
  );
  const args = { seed: 3, draft };
  assert.equal(creationRefusal(t, 'lyric_revise', args), null);
  assert.equal(
    args.lexicon_supplement,
    NONE,
    'an explicit none, so the tool cannot apply the default'
  );
  // A session snapshot saved before this field existed: its grade receipt has
  // no lexicon readings. Restored, it revises on none under a newer default.
  const legacy = plannedTask();
  recordCreation(
    legacy,
    'lyric_grade',
    { seed: 3, draft },
    gradeVerdict({ supplement_id: 'v1', sha256: V1.sha256 })
  );
  delete legacy.workflow.grade.readings.lexicon_supplement;
  delete legacy.workflow.grade.readings.lexicon_supplement_sha256;
  const restored = JSON.parse(JSON.stringify(legacy));
  const legacyArgs = { seed: 3, draft };
  assert.equal(creationRefusal(restored, 'lyric_revise', legacyArgs), null);
  assert.equal(legacyArgs.lexicon_supplement, NONE);
  assert.match(
    creationRefusal(restored, 'lyric_revise', { seed: 3, draft, lexicon_supplement: 'v1' }),
    /CREATION_GRADE/
  );
});

test('a grade verdict with no authenticated basis records no receipt', () => {
  const t = plannedTask();
  recordCreation(t, 'lyric_grade', { seed: 3, draft }, gradeVerdict(undefined));
  assert.equal(t.workflow.grade, null);
});

// ── The real tools, end to end through the harness ──────────────────────────
const peers = [];
async function connect(name) {
  const server = buildServer({ task: { domain: 'lyrics' } });
  const client = new Client({ name, version: '1' }, { capabilities: {} });
  const [a, b] = InMemoryTransport.createLinkedPair();
  await Promise.all([client.connect(a), server.connect(b)]);
  peers.push(client);
  return client;
}
const revise = (client, args) =>
  client.callTool({ name: 'lyric_revise', arguments: args }, undefined, { timeout: 300000 });
const OPEN = {
  scheme: 'AA',
  relation: 'type:rime riche',
  draft: OPEN_LINES.slice(0, 2),
  writer: 'interview',
  max_rounds: 1,
  backtrack: 0,
};

test(
  'raw, cached-run and state continuations keep the recorded basis',
  { timeout: 900000 },
  async () => {
    const c = await connect('lexicon-basis');
    try {
      const first = verdictOf(await revise(c, OPEN));
      assert.equal(first.exit_code, 4, `${DRAW}: ${JSON.stringify(first).slice(0, 600)}`);
      assert.deepEqual(first.lexicon, { supplement_id: DEFAULT.id, sha256: DEFAULT.sha256 });
      const rec = RUNS.byId(first.run_id);
      assert.equal(rec.decl.lexicon_supplement, DEFAULT.id);
      assert.equal(rec.decl.lexicon_supplement_sha256, DEFAULT.sha256);
      const saved = decodeState(first.state);
      assert.equal(saved.connector_declarations.lexicon_supplement, DEFAULT.id);
      assert.equal(saved.connector_declarations.lexicon_supplement_sha256, DEFAULT.sha256);

      // Cached run: an explicit other version is a moved declaration.
      const moved = await revise(c, {
        run_id: first.run_id,
        run_revision: first.run_revision,
        lexicon_supplement: NONE,
        answer: OPEN_LINES[2],
      });
      assert.equal(moved.isError, true);
      assert.match(text(moved), /lexicon_supplement/);

      // State, with the cached run forgotten (a restart): carried from the state.
      RUNS.del(first.run_id);
      const fromState = verdictOf(await revise(c, { state: first.state, answer: OPEN_LINES[2] }));
      assert.deepEqual(fromState.lexicon, { supplement_id: DEFAULT.id, sha256: DEFAULT.sha256 });

      // A saved sha256 the shipped file does not have: refused by name.
      const forged = decodeState(first.state);
      forged.connector_declarations.lexicon_supplement_sha256 = ZERO;
      const badHash = await revise(c, { state: encodeState(forged), answer: OPEN_LINES[2] });
      assert.equal(badHash.isError, true);
      assert.match(text(badHash), new RegExp(`${UNAVAILABLE}: the run was graded under`));

      // A version this build does not ship: refused by name, not a schema dump.
      const future = decodeState(first.state);
      future.connector_declarations.lexicon_supplement = 'v9';
      const unknown = await revise(c, { state: encodeState(future), answer: OPEN_LINES[2] });
      assert.equal(unknown.isError, true);
      assert.match(text(unknown), new RegExp(`${UNAVAILABLE}: .*v9`));

      // A state recorded before this field existed stays on CMUdict alone,
      // whatever the default now is, and an explicit version is a move.
      // A state whose connector declarations lost the field while the worker's
      // own record still names v1 is not legacy: the harness refuses it.
      const stripped = decodeState(first.state);
      delete stripped.connector_declarations.lexicon_supplement;
      delete stripped.connector_declarations.lexicon_supplement_sha256;
      assert.equal(stripped.lexicon?.supplement_id, DEFAULT.id, 'the worker state records it');
      const mismatched = await revise(c, {
        state: encodeState(stripped),
        answer: OPEN_LINES[2],
      });
      assert.equal(verdictOf(mismatched).exit_code, 2);
      assert.match(text(mismatched), new RegExp(`${UNAVAILABLE}: this deferred run was started`));
      // A true legacy state carries the field in neither place. Each assertion
      // that continues one gets its own fresh run and wire: the run ledger
      // refuses a wire that was already continued (checked on its own below).
      const legacyOf = (state) => {
        const s = decodeState(state);
        delete s.connector_declarations.lexicon_supplement;
        delete s.connector_declarations.lexicon_supplement_sha256;
        delete s.lexicon;
        return encodeState(s);
      };
      const freshLegacyWire = async () => {
        const run = verdictOf(await revise(c, OPEN));
        assert.equal(run.exit_code, 4, `${DRAW}: ${JSON.stringify(run).slice(0, 600)}`);
        RUNS.del(run.run_id); // as for the first run: continued from its state alone
        return legacyOf(run.state);
      };
      const legacyWire = legacyOf(first.state);
      const upgraded = await revise(c, {
        state: legacyWire,
        lexicon_supplement: DEFAULT.id,
        answer: OPEN_LINES[2],
      });
      assert.equal(upgraded.isError, true);
      assert.match(text(upgraded), /state declarations moved: .*lexicon_supplement/);
      const kept = verdictOf(await revise(c, { state: legacyWire, answer: OPEN_LINES[2] }));
      assert.deepEqual(kept.lexicon, { supplement_id: null, sha256: null });
      assert.equal(decodeState(kept.state).connector_declarations.lexicon_supplement, NONE);
      // The consumed legacy wire is not continued twice, and re-encoding the
      // same content (keys in another order: other bytes, same canonical
      // content) does not get past the ledger either (pinned in C1).
      for (const wire of [
        legacyWire,
        encodeState(Object.fromEntries(Object.entries(decodeState(legacyWire)).reverse())),
      ]) {
        const replay = await revise(c, { state: wire, answer: OPEN_LINES[2] });
        assert.equal(replay.isError, true, text(replay).slice(0, 400));
        assert.match(text(replay), /already continued/);
      }
      // Restating what a legacy record means (`none`) is not a moved
      // declaration (3PO's review of #529): absence is normalized first.
      const restated = verdictOf(
        await revise(c, {
          state: await freshLegacyWire(),
          lexicon_supplement: NONE,
          answer: OPEN_LINES[2],
        })
      );
      assert.deepEqual(restated.lexicon, { supplement_id: null, sha256: null });
      assert.equal(decodeState(restated.state).connector_declarations.lexicon_supplement, NONE);
      // The same through a cached run whose record predates the field. The
      // run is continued the way its status asks: an answer to a pending
      // question, or a rewritten draft for a parked one.
      const legacyRun = RUNS.byId(kept.run_id);
      delete legacyRun.decl.lexicon_supplement;
      delete legacyRun.decl.lexicon_supplement_sha256;
      const next = (rev, extra) =>
        revise(c, {
          run_id: kept.run_id,
          run_revision: rev,
          ...(legacyRun.status === 'parked'
            ? { draft: [OPEN_LINES[0], OPEN_LINES[3]] }
            : { answer: OPEN_LINES[2] }),
          ...extra,
        });
      const viaRun = await next(kept.run_revision, { lexicon_supplement: NONE });
      assert.notEqual(viaRun.isError, true, text(viaRun).slice(0, 400));
      const continued = verdictOf(viaRun);
      assert.deepEqual(continued.lexicon, { supplement_id: null, sha256: null });
      // Still continuable, so the next call is refused for its moved
      // declaration and for nothing else.
      assert.ok([3, 4].includes(continued.exit_code), `${DRAW}: ${text(viaRun).slice(0, 400)}`);
      const movedRun = await next(continued.run_revision ?? kept.run_revision, {
        lexicon_supplement: DEFAULT.id,
      });
      assert.equal(movedRun.isError, true);
      assert.match(text(movedRun), /lexicon_supplement/);
    } finally {
      await c.close();
    }
  }
);

test(
  'session: default grade, snapshot reload, omitted revise reads the graded version',
  { timeout: 900000 },
  async () => {
    const open = async (session) => {
      const server = buildServer({ task: { domain: 'lyrics' } });
      const [a, b] = InMemoryTransport.createLinkedPair();
      await server.connect(a);
      return connectConnector({ task: 'lyrics', transport: b, session });
    };
    let c = await open();
    try {
      const swept = JSON.parse(
        (await c.call('lyric_sweep', stated({ seed_from: 31, count: 1, lines: 12 }))).content[0]
          .text
      );
      const seed = swept.accepted_shown[0];
      await c.call('lyric_plan', { seed, lines: 12 });
      await c.call('lyric_screen', { words: SONG.slice(0, 2).map(endWord) });
      const lines = SONG;
      // A blank line between rows: the sweep draws its form, a paragraph form
      // needs one between paragraphs, and a line form skips blank rows.
      const graded = verdictOf(
        await c.call('lyric_grade', { seed, draft_text: lines.join('\n\n') })
      );
      assert.deepEqual(graded.lexicon, { supplement_id: DEFAULT.id, sha256: DEFAULT.sha256 });
      const session = c.snapshot();
      assert.equal(session.task.workflow.grade.readings.lexicon_supplement, DEFAULT.id);
      assert.equal(session.task.workflow.grade.readings.lexicon_supplement_sha256, DEFAULT.sha256);
      await c.close();

      c = await open(session);
      await assert.rejects(
        c.call('lyric_revise', { seed, draft: lines, lexicon_supplement: NONE }),
        /CREATION_GRADE: lexicon_supplement differs/
      );
      const revised = verdictOf(await c.call('lyric_revise', { seed, draft: lines }));
      assert.deepEqual(revised.lexicon, { supplement_id: DEFAULT.id, sha256: DEFAULT.sha256 });
    } finally {
      await c.close();
    }
  }
);

test(
  'lyric_types reads the basis lyric_screen reads: default, none, and refusals (M-321)',
  { timeout: 300000 },
  async () => {
    let pair = null;
    const types = (c, extra) =>
      c.callTool(
        { name: 'lyric_types', arguments: { word_a: pair[0], word_b: pair[1], ...extra } },
        undefined,
        { timeout: 120000 }
      );
    const raw = await connect('lexicon-types');
    // The first partner the default basis reads as a perfect rhyme is used; a
    // partner it reads otherwise (an identical rhyme, the same consonant
    // before the vowel) is passed over and printed.
    const drawn = JSON.parse(
      execFileSync('python3', ['-B', '-c', SUPPLEMENT_PAIR, 'lexicon-basis/types'], {
        cwd: HARNESS,
        encoding: 'utf8',
      })
    );
    const passedOver = [];
    for (const partner of drawn.partners) {
      pair = [drawn.word, partner];
      const v = verdictOf(await types(raw));
      if (
        v.measurement_status === 'typed' &&
        /registry schemas: [^\n]*perfect rhyme/.test(v.report)
      )
        break;
      passedOver.push(
        `${partner}: ${v.measurement_status}, ${(v.report.match(/registry schemas: [^\n]*/) || ['no schemas'])[0]}`
      );
      pair = null;
    }
    const PAIR_DRAW = `corpus draw seed ${drawn.seed}: ${drawn.word} of ${JSON.stringify(drawn.own)}`;
    console.log(
      `lexicon types pair: ${PAIR_DRAW}, ${pair?.[1]}; passed over [${passedOver.join('; ')}]`
    );
    assert.ok(
      pair,
      `no drawn partner reads as a perfect rhyme (${PAIR_DRAW}; [${passedOver.join('; ')}])`
    );
    const server = buildServer({ task: { domain: 'lyrics' } });
    const [a, b] = InMemoryTransport.createLinkedPair();
    await server.connect(a);
    const session = await connectConnector({ task: 'lyrics', transport: b });
    try {
      for (const [label, c] of [
        ['raw', raw],
        ['session', { callTool: (req) => session.call(req.name, req.arguments) }],
      ]) {
        // Omitted: new work reads the default, so the supplement-only word reads.
        const dflt = verdictOf(await types(c));
        assert.equal(dflt.exit_code, 0, label);
        assert.deepEqual(dflt.lexicon, { supplement_id: DEFAULT.id, sha256: DEFAULT.sha256 });
        assert.equal(dflt.measurement_status, 'typed', label);
        assert.match(dflt.meaning, /^answered — a classification/, label);
        assert.doesNotMatch(dflt.meaning, /no flag stands/, label);
        assert.doesNotMatch(dflt.report, /UNREADABLE/, label);
        assert.match(dflt.report, /registry schemas: [^\n]*perfect rhyme/, label);
        // Explicit none: CMUdict alone, unreadable as before.
        const none = verdictOf(await types(c, { lexicon_supplement: NONE }));
        assert.deepEqual(none.lexicon, { supplement_id: null, sha256: null }, label);
        assert.equal(none.measurement_status, 'unreadable', label);
        assert.match(none.report, /UNREADABLE in eng/, label);
        assert.match(none.meaning, /UNREADABLE/, label);
        // A saved sha256 that is not the shipped file's refuses by name.
        const forged = await types(c, {
          lexicon_supplement: DEFAULT.id,
          lexicon_supplement_sha256: ZERO,
        }).catch((e) => ({ isError: true, content: [{ text: String(e?.message || e) }] }));
        assert.equal(forged.isError, true, label);
        assert.match(text(forged), new RegExp(UNAVAILABLE), label);
        // An id this build does not ship is refused at the published schema.
        const unknown = await types(c, { lexicon_supplement: 'v9' }).catch((e) => ({
          isError: true,
          content: [{ text: String(e?.message || e) }],
        }));
        assert.equal(unknown.isError, true, label);
        assert.match(text(unknown), /lexicon_supplement/, label);
      }
    } finally {
      await session.close();
      await server.close();
    }
  }
);

test.after(async () => {
  for (const p of peers) await p.close().catch(() => {});
});

test('v2 is the default for new work, and saved v1 work keeps v1', () => {
  const v2 = LEXICON_MANIFEST.versions.find((v) => v.id === 'v2');
  assert.equal(v2.sha256, 'bec6e6ddf8522b1f6ffc01bea806ef1ddb71584b2f8630670e8538de4c52fc51');
  // Owner decision 2026-10-11: new work reads v2.
  assert.equal(LEXICON_MANIFEST.default, 'v2');
  assert.equal(applyLexiconBasis({}).lexicon_supplement, 'v2');
  assert.equal(applyLexiconBasis({}).lexicon_supplement_sha256, v2.sha256);
  // A run graded on v1 before the default moved stays on v1: the receipt's
  // basis is inherited before the default is read, and asking for the new
  // default on it is a moved declaration, not an upgrade.
  const older = plannedTask();
  recordCreation(
    older,
    'lyric_grade',
    { seed: 3, draft },
    gradeVerdict({ supplement_id: 'v1', sha256: V1.sha256 })
  );
  const kept = { seed: 3, draft };
  assert.equal(creationRefusal(older, 'lyric_revise', kept), null);
  assert.equal(kept.lexicon_supplement, 'v1');
  assert.equal(kept.lexicon_supplement_sha256, V1.sha256);
  assert.match(
    creationRefusal(older, 'lyric_revise', { seed: 3, draft, lexicon_supplement: 'v2' }),
    /CREATION_GRADE/
  );
  const carried = applyLexiconBasis(
    { lexicon_supplement: 'v1', lexicon_supplement_sha256: V1.sha256 },
    { continuing: true }
  );
  assert.equal(carried.lexicon_supplement, 'v1');
  for (const name of READERS)
    assert.equal(LYRIC_TOOL_SCHEMAS[name].lexicon_supplement.parse('v2'), 'v2');
  const explicit = applyLexiconBasis({ lexicon_supplement: 'v2' });
  assert.deepEqual(lexiconGlobals(explicit), [
    '--lexicon-supplement=v2',
    `--lexicon-supplement-sha256=${v2.sha256}`,
  ]);
  const task = plannedTask();
  recordCreation(
    task,
    'lyric_grade',
    { seed: 3, draft },
    gradeVerdict({ supplement_id: 'v2', sha256: v2.sha256 })
  );
  const next = { seed: 3, draft };
  assert.equal(creationRefusal(task, 'lyric_revise', next), null);
  assert.equal(next.lexicon_supplement, 'v2');
  assert.equal(next.lexicon_supplement_sha256, v2.sha256);
  assert.match(
    creationRefusal(task, 'lyric_revise', { seed: 3, draft, lexicon_supplement: 'v1' }),
    /CREATION_GRADE/
  );
  assert.throws(
    () => applyLexiconBasis({ lexicon_supplement: 'v2', lexicon_supplement_sha256: V1.sha256 }),
    new RegExp(UNAVAILABLE)
  );
});
