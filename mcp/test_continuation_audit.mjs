// Regression witnesses from the September continuation audit. Real MCP/worker/grader.
import assert from 'node:assert/strict';
import test, { after, beforeEach } from 'node:test';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js';
import { buildServer } from './tools.js';
import { connectConnector } from './client.js';
import { BRIEFS, RUNS, _workerInternals, _verdictInternals } from './lyric_tools.js';
import { _agentInternals } from './gemini_agent.js';
import { decodeState, encodeState } from './state_codec.js';
import { stated } from './statement_fixture.mjs';
import { createHash } from 'node:crypto';
import { automaticFormCandidates } from './lyric_form.js';
import { anyReadingShares, dictionaryReadings, drawLines } from './corpus_lines.mjs';

const peers = [];
async function connect(native = false, session = null) {
  const server = buildServer({ task: { domain: 'lyrics' } });
  const [a, b] = InMemoryTransport.createLinkedPair();
  await server.connect(a);
  const client = native
    ? await connectConnector({ task: 'lyrics', transport: b, session })
    : new Client({ name: 'continuation-audit', version: '1' }, { capabilities: {} });
  if (!native) await client.connect(b);
  peers.push({ server, client });
  return client;
}
// The cases share fixture drafts (e.g. `single`), and the brief ledger matches a
// song by content across callers, so one case's answered lines would otherwise
// gate the next case's fresh draft. Each case starts with an empty ledger.
beforeEach(() => BRIEFS.resetForTests());
after(async () => {
  BRIEFS.resetForTests();
  await Promise.allSettled(peers.flatMap(({ server, client }) => [client.close(), server.close()]));
  await _workerInternals.kill();
});
const call = (c, args) =>
  c.callTool({ name: 'lyric_revise', arguments: args }, undefined, { timeout: 120000 });
function verdict(result) {
  assert(!result.isError, JSON.stringify(result));
  for (const block of result.content || []) {
    try {
      const v = JSON.parse(block.text);
      if (Number.isInteger(v.exit_code)) return v;
    } catch {
      /* human brief */
    }
  }
  assert.fail(JSON.stringify(result));
}
// Two flags read only the share of a draft's own small or repeated words, so
// a drawn draft that carries them alone may be passed over (F05, F07).
const WORD_SHARE = new Set(['FUNCTION_WORD_HEAVY', 'LEXICAL_MONOTONY']);
// Every line and word in this file is drawn by seed from the real song
// collection (the owner's rule, 1 Dec 2026: no typed writing in tests).
//
// `single`: three one-word lines in ONE group under perfect rhyme, so the
// loop briefs L2 first and L3 after it. `accepted`: a sung line ending on a
// rhyme of L1's word that the engine accepts for L2. A drawn rhyme pair gives
// both: L1 is the first line's last word and the answer is its partner. The
// engine refuses a same-spelled ending (HOMEOTELEUTON) and a common partner
// (MODAL_RHYME, doctrine 9), so the partner is drawn evenly over the words
// that rhyme (not leaning to the common ones) and spelled unlike the first
// from the rime on, and of those the first the engine accepts is used. This
// file reads what the tool does with an accepted answer, not the bans.
const lastWord = (line) => (line.match(/[A-Za-z]+(?:'[A-Za-z]+)*/g) || ['']).at(-1).toLowerCase();
const verdictOrNull = (result) => {
  if (result.isError) return null;
  for (const block of result.content || []) {
    try {
      const v = JSON.parse(block.text);
      if (Number.isInteger(v.exit_code)) return v;
    } catch {
      /* human brief */
    }
  }
  return null;
};
const RHYMED = drawLines({
  n: 40,
  tag: 'continuation-audit/single',
  pairs: 'rhyme',
  words: '4-9',
  plain: true,
  spread: true,
  unlikeSpelling: true,
});
const SEED = `corpus draw seed ${RHYMED.seed}`;
const FILLERS = drawLines({
  n: 40,
  tag: 'continuation-audit/single-words',
  wordList: true,
}).words.map((w) => w.word);
const SINGLE_BASE = {
  scheme: 'AAA',
  relation: 'class:RHYME',
  writer: 'interview',
  attempts: 1,
  backtrack: 0,
  max_rounds: 1,
};
async function chooseSingle() {
  const c = await connect();
  const pairs = RHYMED.pairs.slice(0, 20);
  for (let i = 0; i < pairs.length; i++) {
    BRIEFS.resetForTests();
    const [lead, partner] = pairs[i];
    const single = { ...SINGLE_BASE, draft: [lastWord(lead), FILLERS[2 * i], FILLERS[2 * i + 1]] };
    const first = verdictOrNull(await call(c, single));
    if (first?.asked?.line !== 2) continue;
    const next = verdictOrNull(
      await call(c, {
        run_id: first.run_id,
        run_revision: first.run_revision,
        answers: [{ line: 2, text: partner }],
      })
    );
    if (next?.folded?.verdict === 'accepted' && next.final_draft?.[1] === partner)
      return { single, accepted: partner };
  }
  return assert.fail(`no drawn rhyme pair of ${pairs.length} gave an accepted answer (${SEED})`);
}
const { single, accepted } = await chooseSingle();
BRIEFS.resetForTests();
const [PARKED_LINE, REPEATED_LINE, REPLACEMENT_LINE] = drawLines({
  n: 3,
  tag: 'continuation-audit/lines',
  words: '4-8',
  plain: true,
  readable: true,
}).lines.map((d) => d.line);
// Two answers for the fold-receipt case, which no engine reads.
const [FOLD_ANSWER_1, FOLD_ANSWER_2] = drawLines({
  n: 2,
  tag: 'continuation-audit/fold-answers',
  words: '4-8',
  plain: true,
}).lines.map((d) => d.line);
const [SCREEN_PAIR] = drawLines({
  n: 1,
  tag: 'continuation-audit/screen-words',
  wordPairs: 'assonance',
}).word_pairs;

// A drawn two-line case for the declared-reading test below. Each line is a
// drawn sung line printed as its words alone, and each holds, before its last
// word, a word the dictionary reads more than one way; that word's first
// dictionary reading is declared for that one place. The two lines are one
// group under `class:CONSONANCE`. Line 1 ends on the first word of a drawn
// rhyme pair and line 2 on a drawn word that closes on other consonants under
// every reading, so line 2 breaks the pair. The answer is line 2 with its
// declared word replaced by a drawn word and its end replaced by the rhyme
// partner, so it closes like line 1 and no longer holds the word its
// declaration names. The engine has its own bans on some rhymes (see `single`
// above), so the first drawn rhyme pair whose answer it accepts is used.
const wordsOf = (line) =>
  (line.match(/[A-Za-z]+(?:'[A-Za-z]+)*/g) || []).map((w) => w.toLowerCase());
const closing = (phones) => {
  const p = phones.split(' ');
  let i = p.length;
  while (i > 0 && !/\d$/.test(p[i - 1])) i--;
  return p.slice(i).join(' ');
};
async function chooseDeclared() {
  const lines = drawLines({
    n: 40,
    tag: 'continuation-audit/declared-lines',
    words: '6-9',
    plain: true,
    readable: true,
  }).lines.map((d) => wordsOf(d.line));
  const rhymes = drawLines({
    n: 20,
    tag: 'continuation-audit/declared-rhymes',
    wordPairs: 'rhyme',
    spread: true,
    unlikeSpelling: true,
  }).word_pairs;
  const spare = drawLines({
    n: 60,
    tag: 'continuation-audit/declared-words',
    wordList: true,
  }).words.map((w) => w.word);
  const readings = dictionaryReadings([...lines.flat(), ...rhymes.flat(), ...spare]);
  const many = (word) => readings.get(word).length > 1;
  // The declared place of a line: a word read more than one way that stands
  // once in the line and is not its last word.
  const declaredAt = (row) =>
    row.findIndex((w, i) => i < row.length - 1 && many(w) && row.indexOf(w) === row.lastIndexOf(w));
  const [one, two] = lines.filter((row) => declaredAt(row) >= 0);
  assert.ok(two, `fewer than two drawn lines hold a word read more than one way (${SEED})`);
  const declaration = (row, text) => ({
    line: text,
    token: declaredAt(row) + 1,
    word: row[declaredAt(row)],
    phones: readings.get(row[declaredAt(row)])[0].split(' '),
    basis: 'dictionary',
    source: 'test: the first dictionary reading',
  });
  const c = await connect();
  // What the engine said of the last answer it did not accept, for the failure
  // message: a fault in the engine reads there as its own reason, not as a poor draw.
  let refusal = 'no answer was asked for';
  let tried = 0;
  for (const [lead, partner] of rhymes) {
    BRIEFS.resetForTests();
    tried++;
    if (!readings.get(lead).every((r) => closing(r))) continue;
    const off = spare.find(
      (w) => !many(w) && w !== lead && !anyReadingShares(readings, lead, w, closing)
    );
    const stand = spare.find((w) => !many(w) && ![off, lead, partner, ...two].includes(w));
    if (!off || !stand) continue;
    const draft = [[...one.slice(0, -1), lead].join(' '), [...two.slice(0, -1), off].join(' ')];
    const rewrite = [...two.slice(0, -1), partner]
      .map((w, i) => (i === declaredAt(two) ? stand : w))
      .join(' ');
    const pronunciations = [declaration(one, draft[0]), declaration(two, draft[1])];
    const request = {
      draft,
      groups: '1,2',
      relation: 'class:CONSONANCE',
      pronunciations,
      writer: 'interview',
      attempts: 1,
      max_rounds: 1,
      backtrack: 0,
    };
    const first = verdictOrNull(await call(c, request));
    if (first?.asked?.kind !== 'propose' || first.asked.line !== 2) continue;
    const next = verdictOrNull(
      await call(c, {
        run_id: first.run_id,
        run_revision: first.run_revision,
        answers: [{ line: 2, text: rewrite }],
      })
    );
    if (next?.folded?.verdict === 'accepted' && next.final_draft?.[1] === rewrite) {
      console.log(`declared case: drawn rhyme pair ${tried} of ${rhymes.length} is used (${SEED})`);
      return { request, rewrite, pronunciations, retired: two[declaredAt(two)] };
    }
    refusal = JSON.stringify(next?.folded ?? null).slice(0, 600);
  }
  return assert.fail(
    `no drawn rhyme pair of ${rhymes.length} gave an accepted answer; the last answer's verdict: ${refusal} (${SEED})`
  );
}

test('a verified rewrite retires its old occurrence reading and retains the original declaration', async () => {
  // 2026-10-01: a rewrite of a declared line is verified only when it repairs
  // something, so the declared line stands in a mandated pair it breaks
  // (`chooseDeclared`). superseded: a saved twelve-line case, its two declared
  // lines taken as the pair and a typed answer.
  const { request, rewrite, pronunciations, retired } = await chooseDeclared();
  BRIEFS.resetForTests();
  // The answer drops the word line 2's declaration names.
  assert.ok(request.draft[1].split(' ').includes(retired));
  assert.ok(!rewrite.split(' ').includes(retired));
  const c = await connect();
  const first = verdict(await call(c, request));
  assert.equal(first.asked.kind, 'propose');
  assert.equal(first.asked.line, 2);
  const next = verdict(
    await call(c, {
      run_id: first.run_id,
      run_revision: first.run_revision,
      answers: [{ line: 2, text: rewrite }],
    })
  );
  assert.equal(next.folded.verdict, 'accepted');
  assert.equal(next.final_draft[1], rewrite);
  assert.equal(next.stale_answers, 0);
  if (next.status === 'finished_clean') {
    // Under relation sets the accepted answer leaves the recorded draft
    // clean, so the run stops and is released; the original declaration
    // travels in the returned state instead of a live run.
    assert.ok(!RUNS.get(next.run_id));
    assert.deepEqual(decodeState(next.state).connector_declarations.pronunciations, pronunciations);
  } else {
    const again = verdict(await call(c, { run_id: next.run_id, run_revision: next.run_revision }));
    assert.deepEqual(again.final_draft, next.final_draft);
    assert.deepEqual(RUNS.get(next.run_id).decl.pronunciations, pronunciations);
  }
});

// REPINNED 2026-10-02 (LOOP_REDESIGN.md §2.2 option B, owner's ruling): the
// fold reads the journal it RETURNS against the one it was handed, so the
// earlier rows, which predate this call, sit in both; the ungraded answer is
// ~~'unknown'~~ 'pending' until ITS OWN row (same attempt AND question) lands.
test('group fold receipts cannot use a previous attempt verdict for an ungraded answer', () => {
  const pending = {
    kind: 'propose_group',
    record: { members: [1, 2], round: 1, attempt: 1, question_sha256: 'new-question' },
    answer: `L1: ${FOLD_ANSWER_1}\nL2: ${FOLD_ANSWER_2}`,
  };
  const answered = {
    propose_group: [
      {
        members: [1, 2],
        round: 1,
        attempt: 1,
        question_sha256: 'new-question',
        new: [FOLD_ANSWER_1, FOLD_ANSWER_2],
      },
    ],
  };
  const earlier = [
    {
      members: [1, 2],
      round: 1,
      attempt: 0,
      accepted: false,
      reasons: ['earlier answer failed'],
    },
  ];
  const fold = (rows) =>
    _verdictInternals.foldedOf(
      { pending, group_outcomes: earlier },
      { answered, group_outcomes: rows }
    );
  assert.equal(fold([...earlier]).verdict, 'pending');
  earlier.push({
    members: [1, 2],
    round: 1,
    attempt: 1,
    question_sha256: 'other-pivot',
    accepted: false,
    reasons: ['same attempt index, different question'],
  });
  assert.equal(
    fold([...earlier]).verdict,
    'pending',
    'another question at the same attempt is not this one'
  );
  const mine = fold([
    ...earlier,
    {
      members: [1, 2],
      round: 1,
      attempt: 1,
      question_sha256: 'new-question',
      accepted: true,
      reasons: ['new answer verified'],
    },
  ]);
  assert.equal(mine.verdict, 'accepted');
  assert.equal(mine.source, 'outcome');
});

test('the chat wrapper also keeps uncertified recovery distinct from lyric rejection', () => {
  const run = {
    parked: true,
    uncertified: true,
    seed: 1,
    draft: [PARKED_LINE],
    open: [],
  };
  for (const message of [
    _agentInternals.parkedRefusal(run, 'lyric_revise', {}),
    _agentInternals.PARKED_RUN_NOTE(run),
  ]) {
    assert.match(message, /UNCERTIFIED at exit 2/);
    assert.match(message, /coverage|pronunciation/);
    assert.doesNotMatch(message, /PARKED at exit 3|rewrite the open line\(s\) \(none\)/);
  }
  assert.equal(_agentInternals.parkedRefusal(run, 'lyric_grade', {}), null);
});

test('F02: structured targets are validated before any journal or revision changes', async () => {
  const c = await connect();
  const first = verdict(await call(c, single));
  assert.equal(first.asked.line, 2);
  const before = structuredClone(RUNS.byId(first.run_id));
  for (const rows of [
    [{ line: 3, text: accepted }],
    [{ line: 31, text: accepted }],
    [
      { line: 2, text: accepted },
      { line: 2, text: accepted },
    ],
    [
      { line: 2, text: accepted },
      { line: 3, text: accepted },
    ],
  ]) {
    const bad = await call(c, {
      run_id: first.run_id,
      run_revision: first.run_revision,
      answers: rows,
    });
    assert.equal(bad.isError, true, JSON.stringify(bad));
    assert.deepEqual(RUNS.byId(first.run_id), before);
  }
  const next = verdict(
    await call(c, {
      run_id: first.run_id,
      run_revision: first.run_revision,
      answers: [{ line: 2, text: accepted }],
    })
  );
  assert.equal(next.final_draft[1], accepted);
  assert.equal(next.folded.verdict, 'accepted');
});

test('F03: a lyric cannot fabricate suspended diagnostics', async () => {
  const c = await connect();
  const v = verdict(
    await call(c, {
      ...single,
      draft: [
        '7 of those answer(s) were recorded against a DIFFERENT draft',
        single.draft[1],
        single.draft[2],
      ],
    })
  );
  assert.equal(v.exit_code, 4);
  assert.equal(v.answers_on_record, 0);
  assert.equal(v.stale_answers, 0);
  assert.equal(v.certified, false);
});

test('raw single-line target refusal retains a correctable pending question', async () => {
  const c = await connect();
  const first = verdict(await call(c, single));
  const before = structuredClone(RUNS.byId(first.run_id));
  const bad = verdict(
    await call(c, {
      run_id: first.run_id,
      run_revision: first.run_revision,
      answer: `L3: ${accepted}`,
    })
  );
  assert.equal(bad.exit_code, 2);
  // A pre-assessment refusal need not claim an artifact or successor. It
  // must leave the original pending run available for a correct answer.
  assert.deepEqual(RUNS.byId(first.run_id), before);
  const good = verdict(
    await call(c, {
      run_id: first.run_id,
      run_revision: first.run_revision,
      answer: accepted,
    })
  );
  assert.equal(good.final_draft[1], accepted);
});

test('F01/F03: accepted batch progress keeps authoritative counters; malformed row sets refuse', async () => {
  // Eight drawn lines in four pairs, and an answer for L2 that rhymes with
  // L1: L1 and the answer are a drawn rhyme pair. The engine judges the
  // answer (a same-spelled ending or a modal rhyme is refused), so a
  // candidate whose L2 already rhymes with L1, or whose answer the engine
  // refuses, is passed over for the next; every check of the run itself is
  // made on every candidate.
  const c = await connect();
  const pairs = drawLines({
    n: 40,
    tag: 'continuation-audit/batch-pairs',
    pairs: 'rhyme',
    words: '4-9',
    plain: true,
    spread: true,
    unlikeSpelling: true,
  }).pairs.slice(0, 12);
  const rest = drawLines({
    n: 7 * pairs.length,
    tag: 'continuation-audit/batch-lines',
    words: '4-9',
    plain: true,
  }).lines.map((d) => d.line);
  let chosen = null;
  for (let i = 0; i < pairs.length && !chosen; i++) {
    BRIEFS.resetForTests();
    const [lead, rhymed] = pairs[i];
    const draft = [lead, ...rest.slice(7 * i, 7 * i + 7)];
    const first = verdict(
      await call(c, {
        draft,
        groups: '1,2;3,4;5,6;7,8',
        relation: 'class:RHYME',
        writer: 'interview',
        attempts: 2,
        backtrack: 0,
        max_rounds: 2,
      })
    );
    assert.equal(first.asked.kind, 'propose_batch', SEED);
    if (!first.asked.lines.includes(2)) continue; // the drawn L2 already rhymes with L1
    const answers = first.asked.lines.map((line) => ({
      line,
      text: line === 2 ? rhymed : draft[line - 1],
    }));
    for (const rows of [
      answers.slice(0, -1),
      [...answers, answers[0]],
      [...answers, { line: 1, text: draft[0] }],
    ]) {
      const bad = await call(c, {
        run_id: first.run_id,
        run_revision: first.run_revision,
        answers: rows,
      });
      assert.equal(bad.isError, true, SEED);
      assert.equal(RUNS.byId(first.run_id).revision, first.run_revision, SEED);
    }
    const next = verdict(
      await call(c, { run_id: first.run_id, run_revision: first.run_revision, answers })
    );
    const journal = decodeState(next.state);
    if (journal.outcomes.some((r) => r.line === 2 && r.accepted))
      chosen = { answers, next, journal };
  }
  assert.ok(chosen, `no drawn candidate's L2 answer was accepted (${SEED})`);
  const { answers, next, journal } = chosen;
  assert.equal(next.exit_code, 4);
  assert.equal(next.final_draft[1], answers.find((r) => r.line === 2).text);
  assert.equal(next.stale_answers, 0);
  assert(journal.outcomes.some((r) => r.line === 2 && r.accepted));
  assert(journal.outcomes.some((r) => r.line !== 2 && !r.accepted));
  assert(Array.isArray(next.folded));
  // REPINNED 2026-10-02 (LOOP_REDESIGN.md §2.2 option B): an unvisited answer
  // is ~~'unknown' / unverified~~ 'pending', waiting on the question asked now,
  // and no row is 'unknown' any more (defect 2).
  assert(
    next.folded.some((row) => row.verdict === 'pending'),
    'unvisited answers are pending, waiting on the question asked now'
  );
  assert(!next.folded.some((row) => row.verdict === 'unknown'), 'no row is unknown');
  for (const row of next.folded) {
    if (!journal.outcomes.some((o) => o.line === row.line)) assert.equal(row.verdict, 'pending');
  }
});

test('F04/F06: mixed versions refuse; repeated questions and cache-loss recovery retain accepted lyrics', async () => {
  const c = await connect();
  const first = verdict(await call(c, single));
  const next = verdict(
    await call(c, { run_id: first.run_id, run_revision: first.run_revision, answer: accepted })
  );
  const before = structuredClone(RUNS.byId(next.run_id));
  const mixed = await call(c, {
    run_id: next.run_id,
    run_revision: next.run_revision,
    state: first.state,
    answer: accepted,
  });
  assert.equal(mixed.isError, true);
  assert.match(mixed.content[0].text, /state.*revision|continuation.*mismatch/i);
  assert.deepEqual(RUNS.byId(next.run_id), before);
  let repeated = verdict(await call(c, { run_id: next.run_id, run_revision: next.run_revision }));
  // Continuing by the run's latest state names the same run and advances it.
  const viaState = verdict(await call(c, { state: next.state }));
  for (const v of [repeated, viaState]) {
    assert.deepEqual(v.final_draft, [single.draft[0], accepted, single.draft[2]]);
    assert.deepEqual(v.asked, next.asked);
    assert.equal(v.certified, false);
    assert.deepEqual(decodeState(v.state).accepted_lines, v.final_draft);
  }
  assert.equal(viaState.run_id, repeated.run_id);
  RUNS.del(viaState.run_id); // the cached record is lost (a restart, the TTL)
  // The run ledger outlives the record (#519 6391205136): the revision the
  // state-only call superseded is refused before any work, where it used to
  // fork the run and, on the website writer, pay again.
  const stale = await call(c, {
    run_id: repeated.run_id,
    run_revision: repeated.run_revision,
    state: repeated.state,
  });
  assert.equal(stale.isError, true);
  assert.match(stale.content[0].text, /stale run revision .*Nothing was run/);
  const recovered = verdict(
    await call(c, {
      run_id: viaState.run_id,
      run_revision: viaState.run_revision,
      state: viaState.state,
    })
  );
  assert.deepEqual(recovered.final_draft, viaState.final_draft);
  assert.equal(recovered.exit_code, 4);
  // The latest revision recovers and keeps the run's identity.
  assert.equal(recovered.run_id, viaState.run_id);
  assert.equal(recovered.run_revision, viaState.run_revision + 1);
});

test('F05: a rejected whole-song answer opens a new attempt which can succeed', async () => {
  // A two-line song with a declared hook neither line carries, so the group
  // is asked; the same lines sent back are rejected and open attempt 1; lines
  // that carry the hook finish it. Drawn: two short lines sharing their
  // vowels (the draft, partners drawn evenly and spelled unlike, so the
  // writing bans rarely refuse them) and a two-word line (the hook); the
  // fixed lines are the hook put before each drawn line. A candidate whose
  // two end words the screen bans is passed over (the loop asks about one
  // line before the hook then). Every other candidate must be asked as a
  // group, and the reopened attempt is checked on each one that is. When the
  // fixed song does not come back clean, the fixed song is graded on its own,
  // and the candidate is passed over only when that grade is certified and
  // every flag on it reads the share of its own words (WORD_SHARE): the loop
  // then rejects the fix for adding such a flag, or accepts it and asks for
  // the flag to be cleared. Any other outcome fails.
  const c = await connect();
  const pairs = drawLines({
    n: 10,
    tag: 'continuation-audit/hook-pairs',
    pairs: 'assonance',
    syllables: '3-5',
    plain: true,
    spread: true,
    unlikeSpelling: true,
  }).pairs;
  const hooks = drawLines({
    n: 10,
    tag: 'continuation-audit/hooks',
    words: '2-2',
    syllables: '2-3',
    plain: true,
  }).lines.map((d) =>
    d.line
      .replace(/[^A-Za-z' ]/g, '')
      .trim()
      .toLowerCase()
  );
  const lower = (t) => t.charAt(0).toLowerCase() + t.slice(1);
  let chosen = null;
  for (let i = 0; i < pairs.length && !chosen; i++) {
    BRIEFS.resetForTests();
    const draft = pairs[i];
    // A pair the writing bans refuse (a common partner, a same-spelled
    // ending) is a property of the drawn words, read off the screen.
    const ends = draft.map((line) => line.match(/[A-Za-z']+(?=[^A-Za-z']*$)/)[0]);
    const screened = JSON.parse(
      (
        await c.callTool(
          { name: 'lyric_screen', arguments: { words: ends, relation: 'class:ASSONANCE' } },
          undefined,
          { timeout: 120000 }
        )
      ).content.at(-1).text
    );
    if (screened.pairs.some((p) => p.codes.length > 0)) continue;
    const blueprint = {
      sections: [
        {
          name: 'VERSE',
          bars: 2,
          start_bar: 1,
          function: 'verse',
          meter: { beats: 4, unit: 4, groups: [2, 2] },
        },
      ],
      lines: draft.map((text, n) => ({ text, bar: n + 1, beat: 1, duration: 4, section: 'VERSE' })),
      hooks: [hooks[i]],
    };
    const first = verdict(
      await call(c, {
        draft,
        blueprint: JSON.stringify(blueprint),
        scheme: 'AA',
        relation: 'class:ASSONANCE',
        subdivision: 2,
        writer: 'interview',
        attempts: 2,
        backtrack: 0,
        max_rounds: 2,
      })
    );
    assert.equal(first.asked.kind, 'propose_group', SEED);
    const retry = verdict(
      await call(c, {
        run_id: first.run_id,
        run_revision: first.run_revision,
        answers: draft.map((text, n) => ({ line: n + 1, text })),
      })
    );
    assert.equal(retry.exit_code, 4, SEED);
    assert.equal(decodeState(retry.state).pending.record.attempt, 1, SEED);
    const fixed = draft.map((text) => `${hooks[i]} ${lower(text)}`);
    const done = verdict(
      await call(c, {
        run_id: retry.run_id,
        run_revision: retry.run_revision,
        answers: fixed.map((text, n) => ({ line: n + 1, text })),
      })
    );
    if (done.exit_code === 0) {
      chosen = { fixed, done };
      continue;
    }
    BRIEFS.resetForTests();
    const own = verdict(
      await call(c, {
        draft: fixed,
        blueprint: JSON.stringify({
          ...blueprint,
          lines: blueprint.lines.map((line, n) => ({ ...line, text: fixed[n] })),
        }),
        scheme: 'AA',
        relation: 'class:ASSONANCE',
        subdivision: 2,
        writer: 'interview',
        attempts: 0,
        backtrack: 0,
        max_rounds: 1,
      })
    );
    const flags = (own.findings || []).filter((f) => f.severity === 'flag').map((f) => f.code);
    assert.ok(
      [3, 4].includes(done.exit_code) &&
        own.certified === true &&
        flags.length > 0 &&
        flags.every((code) => WORD_SHARE.has(code)),
      `candidate ${i}'s fixed song (loop exit ${done.exit_code}) may be passed over only for ` +
        `a word-share flag of its own: certified ${own.certified}, flags ` +
        `${JSON.stringify(flags)} (${SEED})`
    );
    console.log(
      `  .. F05 candidate ${i} passed over: the loop's exit ${done.exit_code}, the fixed ` +
        `song's own flags ${JSON.stringify(flags)}`
    );
  }
  assert.ok(
    chosen,
    `no drawn candidate was asked as a group and then certified once fixed (${SEED})`
  );
  assert.deepEqual(chosen.done.final_draft, chosen.fixed);
});

test('F07: uncertified results retain their exit code and actionable coverage recovery', async () => {
  // A word the dictionary cannot read is a refusal (standing rule 5): L1
  // ends on a drawn non-word, so the declared assonance L1~L2 stays unjudged
  // and L1 is the unresolved line. The lines are a drawn pair sharing their
  // vowels; a pair is drawn only from lines whose every word has a reading,
  // so the non-word is the draft's one unread word and L1 its one open line.
  //
  // A flag outranks an unjudged check (exit 3 over exit 2), and two flags
  // read only the share of the pair's own words (FUNCTION_WORD_HEAVY,
  // LEXICAL_MONOTONY). A pair carrying only those is passed over, after its
  // open line and its uncertified coverage are checked; any other flag fails.
  const c = await connect();
  const drawn = drawLines({
    n: 8,
    tag: 'continuation-audit/unread',
    pairs: 'assonance',
    words: '4-8',
    plain: true,
    nonwords: 1,
  });
  const withLast = (line, word) => line.replace(/[A-Za-z']+([^A-Za-z']*)$/, `${word}$1`);
  let first = null;
  for (const [index, [lead, partner]] of drawn.pairs.entries()) {
    const v = verdict(
      await call(c, {
        draft: [withLast(lead, drawn.nonwords[0]), partner],
        scheme: 'AA',
        relation: 'class:ASSONANCE',
        writer: 'interview',
        attempts: 0,
        backtrack: 0,
        max_rounds: 1,
      })
    );
    assert.deepEqual(v.loop_unresolved_lines, [1], `${SEED} pair ${index}`);
    assert.equal(v.certified, false, `${SEED} pair ${index}`);
    const flags = (v.findings || []).filter((f) => f.severity === 'flag').map((f) => f.code);
    if (flags.length > 0 && flags.every((code) => WORD_SHARE.has(code))) continue;
    first = v;
    break;
  }
  assert(first, `every drawn pair carried a word-share flag (${SEED})`);
  assert.equal(first.exit_code, 2);
  assert.equal(first.status, 'uncertified');
  const next = await call(c, { run_id: first.run_id, run_revision: first.run_revision });
  assert.equal(next.isError, true);
  const message = next.content.map((x) => x.text || '').join('\n');
  assert.match(message, /uncertified.*exit 2/i);
  assert.doesNotMatch(message, /PARKED at exit 3|rewrite the open line\(s\) \(none\)/);
  assert.match(message, /pronunciation|coverage/);
});

test('F08: native creation carries server revisions through repeated answers and reconnect', async () => {
  // THE SONG'S FORM IS NAMED, DRAWN BY SEED (REPINNED 2026-11-23, measured).
  // ~~The sweep named no form~~, so the connector shuffled the whole catalog
  // with an unseeded random number (`automaticFormCandidates`) and each run
  // planned another song. On some of those songs one retry asked only two
  // questions before the run stopped, and the third answer below had none to
  // answer: camp-meeting-song (variant 1), forebitter (1) and
  // hymn-with-refrain (0) did so in three of eight runs, with the same walk
  // under the planner before and after the word-place ruling of that day. So
  // the setting is now drawn by seed from the sorted 12-line candidates, as
  // test_brief_gate.mjs does, and the first in that order that plans seed 31
  // and leaves a flag standing on the draft is used: a song on which the
  // draft stands clean asks nothing, and has no revision to carry.
  // REPINNED 2026-11-23: ~~attempts: 1~~ -> one attempt per answer below. The
  // loop asks an open line once at each attempt before it gives the line up,
  // so as many attempts as answers ask the first open line that many times on
  // whatever form is drawn. Nothing this test claims rested on one attempt:
  // the revision and reconnect checks read whichever question is asked.
  const answers = 3;
  const key = (x) => JSON.stringify([x.id, x.variant, x.counts]);
  const settings = (await automaticFormCandidates({ lines: 12 })).sort((x, y) =>
    key(x) < key(y) ? -1 : key(x) > key(y) ? 1 : 0
  );
  const draw = (k, n) =>
    parseInt(
      createHash('sha256')
        .update(JSON.stringify(['F08', k]))
        .digest('hex')
        .slice(0, 8),
      16
    ) % n;
  const draft = Array(12).fill(REPEATED_LINE);
  const passedOver = [];
  const quiet = (result) => (result.isError ? null : verdict(result));
  let c = null;
  const start = draw('setting', settings.length);
  for (let j = 0; j < settings.length && !c; j++) {
    const setting = settings[(start + j) % settings.length];
    const counts = Object.entries(setting.counts).map(([path, count]) => ({ path, count }));
    const named = {
      catalog_form: setting.id,
      catalog_variant: setting.variant,
      ...(counts.length && { catalog_counts: counts }),
    };
    const trial = await connect(true);
    const swept = quiet(
      await trial.call('lyric_sweep', stated({ seed_from: 31, count: 1, lines: 12, ...named }))
    );
    const planned =
      swept?.exit_code === 0 && quiet(await trial.call('lyric_plan', { seed: 31, lines: 12 }));
    if (planned?.exit_code === 0) {
      verdict(
        await trial.call('lyric_screen', { words: [...SCREEN_PAIR], relation: 'class:ASSONANCE' })
      );
      const graded = verdict(await trial.call('lyric_grade', { seed: 31, lines: 12, draft }));
      if (graded.exit_code === 3) c = trial;
      else passedOver.push(`${setting.id}:${setting.variant} grade exit ${graded.exit_code}`);
    } else
      passedOver.push(
        `${setting.id}:${setting.variant} ${swept?.exit_code === 0 ? 'plan' : 'sweep'} not accepted`
      );
    if (c !== trial) await trial.close();
  }
  assert.ok(c, `no 12-line setting plans seed 31 with a flag standing: ${passedOver.join('; ')}`);
  let v = verdict(
    await c.call('lyric_revise', {
      seed: 31,
      lines: 12,
      draft,
      writer: 'interview',
      max_rounds: 2,
      attempts: answers,
      backtrack: 0,
    })
  );
  for (let i = 0; i < answers; i++) {
    assert.equal(v.exit_code, 4);
    const snapshot = c.snapshot();
    assert.equal(snapshot.continuation.args.run_id, v.run_id);
    assert.equal(snapshot.continuation.args.run_revision, v.run_revision);
    if (i === 1) {
      await c.close();
      c = await connect(true, snapshot);
    }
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
    v = verdict(
      await c.call('lyric_revise', {
        ...rows,
        ...(i % 2 === 0 ? { run_id: v.run_id, run_revision: v.run_revision } : {}),
      })
    );
    assert.equal(v.run_revision, previous.run_revision + 1);
  }
});

test('structured answers without a pending question name the missing question', async () => {
  const c = await connect();
  const initial = verdict(await call(c, single));
  const state = decodeState(initial.state);
  state.pending = null;
  // This tampered state is one the server never returned; the 'holds no pending
  // question' refusal fires before the brief gate (which runs last, before any
  // work), so it is that refusal this case sees.
  const result = await call(c, {
    state: encodeState(state),
    answers: [{ line: 1, text: REPLACEMENT_LINE }],
  });
  assert.equal(result.isError, true);
  assert.match(result.content[0].text, /holds no pending question/);
});
