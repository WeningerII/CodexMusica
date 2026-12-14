// Session adapter tests that drive the REAL lyric harness: creation receipts
// and an edit-phase revision across reconnects. Split from test_chatgpt.mjs
// (and from test_chatgpt_revise.mjs) so each file stays inside the runner's
// per-file budget (--test-timeout) on CI runners.

import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { JobStore } from './job_store.js';
import { WorkflowSessions, verdictOf } from './workflow_sessions.js';
import { stated } from './statement_fixture.mjs';
import { drawBatch } from './corpus_lines.mjs';

// Every line and word sent as song text is drawn by seed from the song
// collection (the owner's rule, 1 Dec 2026: no typed writing in tests). Short
// readable lines whose last words have an end key, so the edit draft is read
// and held to its declared rhyme; two drawn end words for the screen; twelve
// drawn lines for the revise the creation order refuses.
const DRAWN = drawBatch({
  short: {
    n: 4,
    tag: 'chatgpt-harness/short',
    words: '2-4',
    plain: true,
    readable: true,
    keyed: true,
  },
  long: {
    n: 16,
    tag: 'chatgpt-harness/long',
    words: '4-8',
    plain: true,
    readable: true,
    keyed: true,
  },
});
const SEED = `corpus draw seed ${DRAWN.short.seed}`;
const SHORT = DRAWN.short.lines.map((d) => d.line);
const LONG = DRAWN.long.lines.map((d) => d.line);
const endWord = (line) =>
  line
    .match(/[A-Za-z]+(?:'[A-Za-z]+)*/g)
    .at(-1)
    .toLowerCase();

function storeFor(t) {
  const directory = mkdtempSync(join(tmpdir(), 'chatgpt-mcp-'));
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  return { directory, store: new JobStore(directory) };
}

test('real lyric sweep, plan and screen receipts persist between operations', async (t) => {
  const { store, directory } = storeFor(t);
  let sessions = new WorkflowSessions({ store });
  let session_id = sessions.open('lyrics').session_id;
  const run = async (name, args) => {
    const q = sessions.submit(session_id, 'lyrics', name, args);
    await sessions.wait(q.operation_id);
    const r = sessions.status(q.operation_id, 'lyrics');
    assert(!r.tool_result.isError, JSON.stringify(r));
    assert.match(r.note, /^Not graded\..*finished_clean, exit_code 0 and certified true/);
    assert.ok(r.note.includes(verdictOf(r.tool_result).outcome.call.tool));
    session_id = r.session_id;
    return verdictOf(r.tool_result);
  };
  const swept = await run('lyric_sweep', stated({ seed_from: 31, count: 1, lines: 12 }));
  assert.equal(swept.exit_code, 0);
  const seed = swept.accepted_shown[0];
  assert(Number.isInteger(seed));
  // Each receipt is read back by a server opened afresh on the same store:
  // the screen needs the plan's, and the revise below needs both.
  sessions = new WorkflowSessions({ store: new JobStore(directory) });
  const planned = await run('lyric_plan', { seed, lines: 12 });
  assert.equal(planned.exit_code, 0);
  assert(sessions.store.get(session_id).response.body.session.native.task.workflow.plan);
  sessions = new WorkflowSessions({ store: new JobStore(directory) });
  const screened = await run('lyric_screen', {
    words: [endWord(LONG[0]), endWord(LONG[1])],
    relation: 'class:ASSONANCE',
  });
  assert.equal(screened.exit_code, 0, `${SEED}: ${JSON.stringify(screened)}`);
  const kept = sessions.store.get(session_id).response.body.session.native.task.workflow;
  assert.equal(kept.screen?.plan_sha256, kept.plan.sha256);
  sessions = new WorkflowSessions({ store: new JobStore(directory) });
  const q = sessions.submit(session_id, 'lyrics', 'lyric_revise', {
    seed,
    draft: LONG.slice(2, 14),
  });
  await sessions.wait(q.operation_id);
  assert.match(
    sessions.status(q.operation_id, 'lyrics').tool_result.content[0].text,
    /CREATION_GRADE/
  );
});

test('real edit revision restores a question across reconnect and rejects changed replay input without losing the session', async (t) => {
  const { store, directory } = storeFor(t);
  let sessions = new WorkflowSessions({ store });
  let session_id = sessions.open('lyrics', { phase: 'edit' }).session_id;
  const run = async (args) => {
    const q = sessions.submit(session_id, 'lyrics', 'lyric_revise', args);
    await sessions.wait(q.operation_id);
    const r = sessions.status(q.operation_id, 'lyrics');
    assert.equal(r.status, 'completed', JSON.stringify(r));
    session_id = r.session_id;
    return r.tool_result;
  };
  const initial = await run({
    scheme: 'AA',
    relation: 'type:rime riche',
    draft: SHORT.slice(0, 2),
    max_rounds: 1,
    backtrack: 0,
  });
  assert.equal(verdictOf(initial).exit_code, 4, SEED);
  assert(!/run_[a-f0-9]{64}/.test(JSON.stringify(initial)));
  // The raw engine's footnote names run_id; the session's names what works here.
  assert.match(
    initial.content[0].text,
    /\n\nCONTINUE: call lyric_revise with the latest session_id and `answer`[^\n]*The session carries the run, its state and its draft\.$/
  );
  sessions = new WorkflowSessions({ store: new JobStore(directory) });
  const changed = await run({
    draft: SHORT.slice(2, 4),
    answer: LONG[14],
  });
  assert(changed.isError);
  assert.match(changed.content[0].text, /SESSION_CONTINUATION/);
  const answered = await run({ answer: LONG[15] });
  assert(!answered.isError, JSON.stringify(answered));
  assert(verdictOf(answered).folded, JSON.stringify(answered));
});
