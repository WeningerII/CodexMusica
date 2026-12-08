import assert from 'node:assert/strict';
import test, { after } from 'node:test';
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js';
import { connectConnector } from './client.js';
import { buildServer } from './tools.js';
import { BRIEFS } from './lyric_tools.js';
import { firstPlannedSeed, legacySnapshot, legacySweep, stated } from './statement_fixture.mjs';
import { drawBatch } from './corpus_lines.mjs';

// The screened words, the draft's one line and its unreadable word are drawn
// by seed from the song collection (the owner's rule, 1 Dec 2026: no typed
// writing in tests). The line is letters and spaces only and every word of it
// has a dictionary reading, so the only end word no reading reaches is the
// drawn non-word, a string of consonants no dictionary reads.
const DRAWN = drawBatch({
  words: { n: 2, tag: 'session-coverage-ids/words', wordList: true },
  filler: {
    n: 1,
    tag: 'session-coverage-ids/filler',
    words: '6-9',
    letters: true,
    plain: true,
    readable: true,
    nonwords: 1,
  },
});
const WORDS = DRAWN.words.words.map((d) => d.word);
const FILLER = DRAWN.filler.lines[0].line;
const UNREAD = DRAWN.filler.nonwords[0];
const SAID = `corpus draw seed ${DRAWN.filler.seed}: ${JSON.stringify(FILLER)}, unreadable word ${UNREAD}`;
// 24 copies of the drawn line; the one at index `at` has the non-word in place
// of its last word, any closing mark kept.
const UNREAD_LINE = FILLER.replace(/[A-Za-z']+([^A-Za-z']*)$/, `${UNREAD}$1`);
const draftWith = (at) => Array.from({ length: 24 }, (_, i) => (i === at ? UNREAD_LINE : FILLER));

// P9's session cases (duplicate coverage rows for one end word), split from
// test_session_repairs.mjs: together they run about 90 s on the real harness,
// which pushed that file past production-offline's 120 s per-file limit. This
// file runs beside test_chatgpt_parked.mjs, outside that limit.
// The chorus returns and reprises these cases need are planned only for a
// returning form (2026-10-27, D7: the default `open` form asks none), so
// every call declares verse-chorus; under it each seed plans the shape the
// comments below describe. A new-song sweep refuses that legacy form now
// (#902), so each case is a job saved with its legacy sweep recorded
// (legacySweep), planned and graded here for real.
const VC = 'verse-chorus';

// Every draft here is the same drawn line plus one line ending on the drawn
// non-word, so any two drafts share all but one line and the brief ledger (which
// matches a song by content across sessions) would treat each case and seed as
// the same song: an earlier run's protected non-word line would gate the next
// draft. Each case and each seed starts with an empty ledger, and this file
// leaves none behind.
after(() => BRIEFS.resetForTests());

async function connect(session) {
  const server = buildServer({ task: { domain: 'lyrics' } });
  const [a, b] = InMemoryTransport.createLinkedPair();
  await server.connect(a);
  return connectConnector({ task: 'lyrics', transport: b, session });
}

test('two checks refusing one end word leave unique coverage ids and a grade receipt', async () => {
  BRIEFS.resetForTests();
  const job = await legacySweep(stated({ seed_from: 6, count: 1, lines: 24, form: VC }));
  const c = await connect(await legacySnapshot(job.task));
  try {
    const verdict = (result) =>
      result.content
        .flatMap((block) => {
          try {
            return [JSON.parse(block.text)];
          } catch {
            return [];
          }
        })
        .find((value) => Number.isInteger(value.exit_code));
    const sw = job.verdict;
    assert.deepEqual(sw.accepted_shown, [6]);
    await c.call('lyric_plan', { seed: 6, lines: 24, form: VC });
    await c.call('lyric_screen', { words: WORDS, relation: 'class:ASSONANCE' });
    // Seed 6 at 24 lines: verse, chorus (L7-L12), prechorus, chorus, outro. Only L7,
    // the first chorus line, ends on a word the phonology cannot read.
    // RE-MEASURED 2026-11-13: the planner draws from the whole section table now (owner's
    // ruling: refrain and burden are ordinary sections), so every seed plans a different
    // song. Superseded: seed 16, whose chorus opened on L3.
    const draft = draftWith(6);
    const grade = verdict(await c.call('lyric_grade', { seed: 6, form: VC, draft }));
    assert.equal(grade.measurement_status, 'graded', SAID);
    // Two overlapping checks both refuse L7 ...
    const refusing = grade.findings.filter(
      (f) => f.code === 'END_WORD_UNREADABLE' && f.locations.includes(7)
    );
    assert.equal(refusing.length, 2, `${SAID}: ${JSON.stringify(refusing)}`);
    // ... and the coverage still holds one row per id, so the receipt is recorded.
    const ids = grade.coverage.obligations.map((row) => row.id);
    assert.deepEqual(
      ids.filter((id, i) => ids.indexOf(id) !== i),
      [],
      SAID
    );
    assert(
      c.snapshot().task.workflow.grade,
      `${SAID}: ${JSON.stringify(grade.coverage.refused_obligations)}`
    );
    // ... and revision starts on that exact draft: the user-visible symptom was
    // CREATION_GRADE here (3PO 6345764378). attempts 0 stops at the first stop.
    const revised = await c.call('lyric_revise', { seed: 6, form: VC, draft, attempts: 0 });
    assert(
      !revised.isError,
      `${SAID}: ${JSON.stringify(revised.content?.[0]?.text).slice(0, 400)}`
    );
    assert(Number.isInteger(verdict(revised).exit_code), SAID);
  } finally {
    await c.close();
  }
});

test('an end word refused by two or three overlapping checks keeps one id', async () => {
  // P9's wider triggers (Jony, #519 6347183132 section 18 and 6347336795; 3PO 6347213438):
  // overlapping checks, each with its own dedup set, refuse the same located end word. Seed 22
  // at 24 lines (intro, ..., chorus, ..., outro): outro->intro and outro->chorus both reach L24.
  // Seed 82 at 24 lines (chorus on L8, a second chorus, a reprise, an outro): three checks reach
  // L8. Measured against the revise.py this branch started from, on the seeds this test first
  // named (7 and 9): two and three identical rows, and no grade receipt.
  // RE-MEASURED 2026-11-13: the planner draws from the whole section table now (owner's ruling:
  // refrain and burden are ordinary sections), so every seed plans a different song; seeds 22
  // and 82 are the ones that plan these two shapes today. Superseded: seeds 7 and 9.
  // ~~Seeds 22 and 82~~ — 2026-12-07: a plan takes no one rhyme kind for the whole song
  // (owner's ruling, "Remove the setting"), so the draws re-deal again. Each seed is read off
  // the planner, not named: the first from 0 whose 24-line plan holds the row's premise.
  // Each row also names its PREMISE (Don 6348656619): the line's function and the sections
  // whose overlapping checks reach it, so a later plan change that moves them fails here
  // instead of passing without exercising the bug. The findings count cannot serve: the
  // refusals are already merged into one finding per line; only the coverage rows doubled.
  const holds = (line, fn, needs) => (plan) => {
    const fns = plan.sections.map((x) => x.function);
    return (
      plan.line_slots.find((l) => l.line === line)?.function === fn &&
      new Set(needs)
        .values()
        .every((f) => fns.filter((x) => x === f).length >= needs.filter((x) => x === f).length)
    );
  };
  const rows = [];
  for (const [line, fn, needs] of [
    [24, 'outro', ['intro', 'chorus', 'outro']],
    [8, 'chorus', ['chorus', 'chorus', 'reprise', 'outro']],
  ]) {
    const premise = `L${line} ${fn} with ${needs.join(', ')}`;
    const args = { lines: 24, form: VC };
    rows.push([await firstPlannedSeed(args, holds(line, fn, needs), premise), line, fn, needs]);
  }
  for (const [seed, line, fn, needs] of rows) {
    BRIEFS.resetForTests();
    const job = await legacySweep(stated({ seed_from: seed, count: 1, lines: 24, form: VC }));
    const c = await connect(await legacySnapshot(job.task));
    try {
      const verdict = (result) =>
        result.content
          .flatMap((block) => {
            try {
              return [JSON.parse(block.text)];
            } catch {
              return [];
            }
          })
          .find((value) => Number.isInteger(value.exit_code));
      const sw = job.verdict;
      assert.deepEqual(sw.accepted_shown, [seed]);
      const { plan } = verdict(await c.call('lyric_plan', { seed, lines: 24, form: VC }));
      await c.call('lyric_screen', { words: WORDS, relation: 'class:ASSONANCE' });
      assert.equal(plan.line_slots.find((l) => l.line === line).function, fn, `seed ${seed}`);
      const fns = plan.sections.map((x) => x.function);
      for (const f of new Set(needs))
        assert(
          fns.filter((x) => x === f).length >= needs.filter((x) => x === f).length,
          `seed ${seed} plans ${fns}`
        );
      const draft = draftWith(line - 1);
      const grade = verdict(await c.call('lyric_grade', { seed, form: VC, draft }));
      assert.equal(grade.measurement_status, 'graded', `seed ${seed}, ${SAID}`);
      const rows = grade.coverage.obligations.filter(
        (row) => row.id === `function:END_WORD_UNREADABLE:L${line}`
      );
      assert.equal(rows.length, 1, `seed ${seed}, ${SAID}: ${JSON.stringify(rows)}`);
      assert.equal(rows[0].word, UNREAD, `seed ${seed}, ${SAID}`);
      const ids = grade.coverage.obligations.map((row) => row.id);
      assert.deepEqual(
        ids.filter((id, i) => ids.indexOf(id) !== i),
        [],
        `seed ${seed}, ${SAID}`
      );
      assert(c.snapshot().task.workflow.grade, `seed ${seed}, ${SAID}: no grade receipt`);
      const revised = await c.call('lyric_revise', { seed, form: VC, draft, attempts: 0 });
      assert(
        !revised.isError,
        `seed ${seed}, ${SAID}: ${JSON.stringify(revised.content?.[0]?.text).slice(0, 400)}`
      );
      assert(Number.isInteger(verdict(revised).exit_code), `seed ${seed}, ${SAID}`);
    } finally {
      await c.close();
    }
  }
});
