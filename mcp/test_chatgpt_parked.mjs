// The parked new song's continuation, on the REAL lyric harness: a revise
// that stops with open lines says how to go on, skipping the grade it names is
// refused, and following it starts a new run. It walks the whole creation
// order (sweep, plan, screen, grade, revise, grade, revise): 55-60 s here, of
// which the first grade is about 29 s (a second grade of the same draft is
// 4 s), and 85 s to past 120 s on a CI runner beside other leaves.
//
// So this file is its own leaf, run WITHOUT --test-timeout: node applies that
// flag to each FILE, and the 120 s the other session suites share cut this
// test off (main CI 2776 and 2777, PR 428's first attempt) while it was
// passing, under the 300 s it declares for itself below. That declared
// timeout is the one that governs it now.

import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { JobStore } from './job_store.js';
import { WorkflowSessions, verdictOf } from './workflow_sessions.js';
import { BRIEFS, LYRIC_TOOL_SCHEMAS } from './lyric_tools.js';
import { songScopeOf } from './song_scope.js';
import { legacySession, legacyStated, legacySweep, stated } from './statement_fixture.mjs';
import { drawLines } from './corpus_lines.mjs';

// Every line and word sent as song text is drawn by seed from the song
// collection (the owner's rule, 1 Dec 2026: no typed writing in tests).
// ~~A typed twelve-line draft written to seed 31's plan.~~ The draft is twelve
// drawn lines, readable and with an end key, so the grade reads every line and
// holds it to the plan: drawn lines break the plan's rhyme groups and leave
// its returns unrepeated, flags no attempt-free run can close, which is what
// parks the song (exit 3) and opens the interview (exit 4). L3, a partner of
// a group and of a return, is rewritten as another drawn line; the screen's
// two words are the end words of two more.
const DRAWN = drawLines({
  n: 15,
  tag: 'chatgpt-parked/lines',
  words: '4-8',
  plain: true,
  readable: true,
  keyed: true,
});
const SEED = `corpus draw seed ${DRAWN.seed}`;
const LINES = DRAWN.lines.map((d) => d.line);
const DRAFT = LINES.slice(0, 12);
const rewriteL3 = (draft) => draft.map((line, i) => (i === 2 ? LINES[12] : line));
const endWord = (line) =>
  line
    .match(/[A-Za-z]+(?:'[A-Za-z]+)*/g)
    .at(-1)
    .toLowerCase();
const SCREEN_WORDS = [endWord(LINES[13]), endWord(LINES[14])];

function storeFor(t) {
  const directory = mkdtempSync(join(tmpdir(), 'chatgpt-mcp-'));
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  return { directory, store: new JobStore(directory) };
}

test('a parked new song continues exactly as its note says', { timeout: 300_000 }, async (t) => {
  const sessions = new WorkflowSessions({ store: storeFor(t).store });
  // The plan is seed 31's: a job saved with its legacy-form sweep recorded
  // (#902), planned here for real. The draft is the drawn one (DRAFT).
  const job = await legacySweep(legacyStated({ seed_from: 31, count: 1, lines: 12 }));
  let session_id = await legacySession(sessions, job.task);
  const run = async (name, args) => {
    const q = sessions.submit(session_id, 'lyrics', name, args);
    await sessions.wait(q.operation_id);
    const r = sessions.status(q.operation_id, 'lyrics');
    if (r.session_id) session_id = r.session_id;
    return r;
  };
  const seed = job.verdict.accepted_shown[0];
  await run('lyric_plan', { seed, lines: 12 });
  await run('lyric_screen', { words: SCREEN_WORDS, relation: 'class:ASSONANCE' });
  // Since 2026-10-04 banned pairs no longer hold a line open (owner's
  // ruling), so the park comes from line FLAGs no attempt-free run can close:
  // the plan's groups and returns the drawn lines do not keep. L3 is a partner
  // (of a group and of a return), so a parked rewrite may change it.
  const draft = DRAFT;
  const budget = { max_rounds: 1, attempts: 0, backtrack: 0 };
  await run('lyric_grade', { seed, draft });
  // An earlier run on this song left L3 protected. L3 is not open at the
  // park, but it is a partner of open lines under the PLAN's groups and
  // returns (a planned run declares none), so the park briefs it, as the
  // website chat's parked note says, and the rewrite below may change it.
  BRIEFS.resetForTests();
  t.after(() => BRIEFS.resetForTests());
  // That run was this song's: the ledger holds a song's briefs apart from
  // every other song's (song_scope.js), so it is captured under this
  // session's song.
  const { session } = sessions.record(session_id, 'lyrics');
  const scopeOf = BRIEFS.scopeOf;
  BRIEFS.scopeOf = () => songScopeOf(session);
  try {
    await BRIEFS.capture({ runId: 'an-earlier-run', cur: draft, input: draft, flagged: [3] });
  } finally {
    BRIEFS.scopeOf = scopeOf;
  }
  const parked = await run('lyric_revise', { seed, draft, ...budget });
  assert.equal(verdictOf(parked.tool_result).exit_code, 3, `${SEED}: ${JSON.stringify(parked)}`);
  for (const e of BRIEFS.free.values())
    if (!e.retired) assert.ok(!e.prot.includes(3), JSON.stringify(e.prot));
  // As data: the choice is the writer's (which words), and the call that
  // takes the rewritten draft in this session is the grade. No run id shows.
  assert.deepEqual(verdictOf(parked.tool_result).outcome, {
    kind: 'decision',
    by: 'writer',
    call: { tool: 'lyric_grade', args: { seed } },
  });
  const note = parked.tool_result.content[0].text.match(/\n\nCONTINUE: [\s\S]*$/)[0];
  const procedure =
    'grade the complete rewritten draft with lyric_grade, then call lyric_revise with that exact draft and new_run: true';
  const plain = (text) => text.replaceAll('`', '');
  assert(plain(note).includes(procedure), note);
  // The plugin skill hosts load defers to that note rather than restating it.
  const skill = readFileSync(
    new URL('../plugins/codex-musica/skills/lyric-workflows/SKILL.md', import.meta.url),
    'utf8'
  );
  assert(plain(skill).includes("If a run has stopped, follow the stop's CONTINUE/NEXT line"));
  // A regrade after the stop names the same call as the note: new_run: true.
  const regraded = verdictOf((await run('lyric_grade', { seed, draft })).tool_result);
  assert.deepEqual(regraded.next_call, { tool: 'lyric_revise', args: { seed, new_run: true } });
  // The session holds the graded draft, so the call it names sends none
  // (writer plan, stage 2).
  assert.match(
    regraded.next,
    /^Call lyric_revise with this grade's seed, new_run: true and no draft: /
  );
  // Followed to the letter, with no draft: the graded draft is the one
  // revised, and the same draft stops on the same lines.
  const again = await run('lyric_revise', { seed, new_run: true, ...budget });
  assert(!again.tool_error, JSON.stringify(again));
  assert.equal(verdictOf(again.tool_result).exit_code, 3, `${SEED}: ${JSON.stringify(again)}`);
  const rewritten = rewriteL3(draft);
  // Skipping the grade is refused, and the refusal names the grade.
  const skipped = await run('lyric_revise', { draft: rewritten, new_run: true, ...budget });
  assert.match(skipped.tool_result.content[0].text, /CREATION_GRADE: lyric_grade must answer/);
  // Following the note starts the new run.
  await run('lyric_grade', { seed, draft: rewritten });
  const resumed = await run('lyric_revise', { draft: rewritten, new_run: true, ...budget });
  assert(!resumed.tool_error, JSON.stringify(resumed));
  assert([0, 3].includes(verdictOf(resumed.tool_result).exit_code), JSON.stringify(resumed));
});

// The grade names the call that takes its exact draft on (`next`, the short
// verdict's last field), and following it is admitted; a changed draft, or a
// regraded rewrite while a run is open, is refused unless it says new_run.
test(
  'the next call a grade names is admitted, and only the exact graded draft follows it',
  { timeout: 300_000 },
  async (t) => {
    const sessions = new WorkflowSessions({ store: storeFor(t).store });
    // The plan is seed 31's: a job saved with its legacy-form sweep recorded
    // (#902), planned here for real. The draft is the drawn one (DRAFT).
    const sweepArgs = legacyStated({ seed_from: 31, count: 1, lines: 12 });
    const job = await legacySweep(sweepArgs);
    let session_id = await legacySession(sessions, job.task);
    const run = async (name, args) => {
      const q = sessions.submit(session_id, 'lyrics', name, args);
      await sessions.wait(q.operation_id);
      const r = sessions.status(q.operation_id, 'lyrics');
      if (r.session_id) session_id = r.session_id;
      return r;
    };
    const text = (r) => r.tool_result.content[0].text;
    // THE CENSUS, IN A REAL SESSION (writer plan, stage 2): each result says
    // who acts next as data, and the call it names is the one sent next. A
    // call the session did not admit would fail the step that follows it.
    const outcome = (r) => verdictOf(r.tool_result).outcome;
    // The sweep as the session published it when it was recorded.
    const swept = { tool_result: job.published };
    const seed = verdictOf(swept.tool_result).accepted_shown[0];
    // After the sweep, the plan: the seed and the sweep's own form and length.
    assert.deepEqual(outcome(swept), {
      kind: 'next_call',
      by: 'writer',
      call: { tool: 'lyric_plan', args: { seed, form: sweepArgs.form, lines: 12 } },
    });
    const planned = await run(outcome(swept).call.tool, outcome(swept).call.args);
    assert(!planned.tool_error, JSON.stringify(planned));
    // After the plan, the word-check its grade needs: the words are the writer's.
    assert.deepEqual(outcome(planned), {
      kind: 'next_call',
      by: 'writer',
      call: { tool: 'lyric_screen', args: {} },
    });
    const screened = await run(outcome(planned).call.tool, {
      words: SCREEN_WORDS,
      relation: 'class:ASSONANCE',
    });
    assert(!screened.tool_error, JSON.stringify(screened));
    // After the word-check, the grade with the plan's seed.
    assert.deepEqual(outcome(screened), {
      kind: 'next_call',
      by: 'writer',
      call: { tool: 'lyric_grade', args: { seed } },
    });
    const draft = DRAFT;
    const graded = await run('lyric_grade', { seed, draft });
    const short = verdictOf(graded.tool_result);
    assert([0, 3].includes(short.exit_code), `${SEED}: ${JSON.stringify(short)}`);
    assert.equal(Object.keys(short).at(-1), 'next', JSON.stringify(short));
    assert.match(
      short.next,
      /lyric_revise with this grade's seed and no draft: the graded draft and its declarations are taken from the record/
    );
    // No run is open yet: the graded draft, without new_run (#671, C4).
    assert.deepEqual(short.next_call, { tool: 'lyric_revise', args: { seed } });
    assert.deepEqual(short.outcome, { kind: 'next_call', by: 'writer', call: short.next_call });
    assert.doesNotMatch(short.next, /new_run/);
    const rewritten = rewriteL3(draft);
    const edited = await run('lyric_revise', { seed, draft: rewritten });
    assert.match(text(edited), /CREATION_GRADE: lyric_grade must answer/);
    // As `next` says: the grade's seed and no draft. The refused call above
    // changed nothing, so the graded draft is still the one on record.
    const opened = await run('lyric_revise', { seed });
    assert(!opened.tool_error, JSON.stringify(opened));
    const open = verdictOf(opened.tool_result);
    assert.equal(
      open.exit_code,
      4,
      `the interview run is open: it asks its first question (${SEED})`
    );
    // A pending question is the writer's to answer, through the same tool.
    assert.deepEqual(open.outcome, {
      kind: 'decision',
      by: 'writer',
      call: { tool: 'lyric_revise', args: { seed } },
    });
    // The regraded rewrite changes a line the open run asks about. A live run
    // keeps the text of a line it flagged without asking about it, or one its
    // loop replaced, and a draft that changes such a line is sent back to put
    // it back (BRIEF_REQUIRED) instead. Which lines it asks depends on the
    // drawn draft and the plan, so the line is read off the run, not fixed:
    // ~~line 3~~, which the run on this plan keeps.
    const asked = open.asked?.lines ?? [];
    assert(asked.length, `PREMISE: the open run asks about a line (${SEED})`);
    const changed = draft.map((line, i) => (i === asked[0] - 1 ? LINES[12] : line));
    const regraded = await run('lyric_grade', { seed, draft: changed });
    // A run is open: the grade's next says new_run (#671, C4).
    const reread = verdictOf(regraded.tool_result);
    assert.deepEqual(reread.next_call, { tool: 'lyric_revise', args: { seed, new_run: true } });
    assert.match(reread.next, /seed, new_run: true and no draft: /);
    const kept = await run('lyric_revise', { seed, draft: changed });
    assert.match(text(kept), /CREATION_CONTINUATION: draft differs from the recorded run/);
    const fresh = await run('lyric_revise', { seed, draft: changed, new_run: true });
    assert(!fresh.tool_error, JSON.stringify(fresh));
  }
);

test('a seeded session restores omitted plan declarations when grading after reconnect', async (t) => {
  const { directory, store } = storeFor(t);
  let sessions = new WorkflowSessions({ store });
  let session_id = sessions.open('lyrics').session_id;
  const run = async (name, args) => {
    const { operation_id } = sessions.submit(session_id, 'lyrics', name, args);
    await sessions.wait(operation_id);
    const receipt = sessions.status(operation_id, 'lyrics', { detail: 'full' });
    assert.ok(!receipt.tool_error, name);
    const outcome = receipt.outcome ?? verdictOf(receipt.tool_result).outcome;
    assert.equal(outcome.by, 'writer');
    const move = receipt.note.split(' Show only after ')[0];
    assert.deepEqual(move.match(/lyric_\w+/g), [outcome.call.tool]);
    session_id = receipt.session_id;
    return verdictOf(receipt.tool_result);
  };
  const sweep = await run(
    'lyric_sweep',
    stated({
      seed_from: DRAWN.seed,
      count: LYRIC_TOOL_SCHEMAS.lyric_sweep.count.minValue,
      lines: LINES.length,
    })
  );
  assert.equal(sweep.outcome.call.tool, 'lyric_plan');
  const planned = await run('lyric_plan', sweep.outcome.call.args);
  assert.ok(planned.plan_request.song_form);
  assert.equal(planned.plan_request.lines, LINES.length);
  const screen = await run('lyric_screen', { words: SCREEN_WORDS });
  assert.equal(screen.outcome.call.tool, 'lyric_grade');
  const { seed } = screen.outcome.call.args;
  assert.equal(seed, planned.plan_request.seed);
  sessions = new WorkflowSessions({ store: new JobStore(directory) });
  const grade = await run('lyric_grade', { seed, draft: LINES });
  assert.equal(grade.measurement_status, 'graded');
  assert.deepEqual(grade.plan_request, planned.plan_request);
  assert.equal(grade.plan_sha256, planned.plan_sha256);
});
