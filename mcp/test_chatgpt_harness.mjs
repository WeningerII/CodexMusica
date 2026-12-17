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

test('a sweep check survives restart and stays with just its song and declarations', async (t) => {
  const { copyFileSync } = await import('node:fs');
  const { STATE_WIRE_BYTES, jsonBytes } = await import('./payload_limits.js');
  const { Client } = await import('@modelcontextprotocol/sdk/client/index.js');
  const { InMemoryTransport } = await import('@modelcontextprotocol/sdk/inMemory.js');
  const { buildWorkflowServer } = await import('./workflow_tools.js');
  const { LYRIC_TOOL_SCHEMAS } = await import('./lyric_tools.js');
  const connect = async (sessions, options) => {
    const server = await buildWorkflowServer({ sessions, ...options });
    const client = new Client({ name: 'sweep-check', version: '1' }, { capabilities: {} });
    const [a, b] = InMemoryTransport.createLinkedPair();
    await Promise.all([server.connect(a), client.connect(b)]);
    t.after(async () => {
      await client.close();
      await server.close();
    });
    return client;
  };
  const { directory } = storeFor(t);
  const restart = storeFor(t).directory;
  const blocked = storeFor(t);
  const writes = [];
  let oversized = false;
  class Measured extends JobStore {
    checkpoint(id, payload) {
      if (!payload.sweep_check) return super.checkpoint(id, payload);
      if (oversized) {
        oversized = false;
        return super.checkpoint(id, { ...payload, padding: ' '.repeat(STATE_WIRE_BYTES) });
      }
      const saved = super.checkpoint(id, payload);
      const record = this.get(id);
      assert.deepEqual(record.progress, payload);
      assert.equal(this.sizeOf(id), jsonBytes(record));
      t.diagnostic(
        `check progress ${jsonBytes(record.progress)}, pending record ${this.sizeOf(id)}`
      );
      if (!writes.length) {
        copyFileSync(join(directory, id + '.json'), join(restart, id + '.json'));
        blocked.store.write(record);
        blocked.store.proposerUsage(id, { in_flight: true });
      }
      writes.push(record.progress.sweep_check);
      return saved;
    }
  }
  const { seed_from, count } = LYRIC_TOOL_SCHEMAS.lyric_sweep;
  const drawSweepStart = () => DRAWN.short.seed % (seed_from.maxValue + 1);
  const open = (dir) => new WorkflowSessions({ store: new Measured(dir), drawSweepStart });
  let sessions = open(directory);
  let client = await connect(sessions, { domain: 'lyrics' });
  const fields = Object.fromEntries(
    (await client.listTools()).tools.map((tool) => [tool.name, tool.inputSchema.properties])
  );
  const send = async (name, args) => {
    const result = await client.callTool({ name, arguments: args });
    assert.ok(result.structuredContent, JSON.stringify(result).slice(0, 400));
    return result.structuredContent;
  };
  const first = { lines: SHORT.length, count: count.minValue };
  const start = { session_id: (await send('begin_lyrics', {})).session_id, ...first };
  const { operation_id } = await send('lyric_sweep', start);
  const finish = async (id) => {
    await sessions.wait(id);
    const r = await send('get_operation', { operation_id: id });
    assert.equal(r.status, 'completed');
    assert.equal(r.tool_error, undefined, JSON.stringify(r).slice(0, 400));
    assert.doesNotMatch(JSON.stringify(r), /sweep_check/);
    const saved = sessions.store.get(id);
    const { body } = saved.response;
    assert.equal(sessions.store.sizeOf(id), jsonBytes(saved));
    assert.deepEqual(body.session.sweep_check, writes.at(-1));
    t.diagnostic(
      `${r.tool} body ${jsonBytes(body)}, record ${jsonBytes(saved)}, check ${jsonBytes(body.session.sweep_check)}`
    );
    return verdictOf(r.tool_result);
  };
  const initial = await finish(operation_id);
  assert.equal(writes.length, 1);
  assert.equal((await send('lyric_sweep', start)).operation_id, operation_id);
  const [proof] = writes;
  assert.ok(proof.coverage.some((s) => s.status === 'unresolved'));
  assert.ok(proof.coverage.some((s) => s.status === 'fixed' && s.reason));
  assert.equal(proof.incompatible, false);
  assert.ok(proof.digest);
  assert.deepEqual(proof.original, first);
  assert.equal(proof.window.seed_from, initial.window.seed_from);
  assert.equal(proof.window.count, initial.window.count);
  await t.test(
    'an unresolved write blocks resume before reading the saved sweep check',
    async () => {
      const interrupted = open(blocked.directory);
      const { record, session } = interrupted.record(operation_id, 'lyrics');
      assert.deepEqual(record.progress.sweep_check, proof);
      const wire = await connect(interrupted, { compatibility: true });
      const call = (name) => wire.callTool({ name, arguments: { operation_id } });
      const read = (await call('get_operation')).structuredContent;
      assert.equal(read.status, 'interrupted');
      assert.equal(read.uncertain_proposal, true);
      assert.equal(read.resumable, false);
      const denied = await call('resume_operation');
      assert.equal(denied.isError, true);
      assert.match(denied.content[0].text, /CONTINUATION_UNCERTAIN/);
      assert.deepEqual(interrupted.store.get(operation_id), record);

      Object.defineProperty(record.progress, 'sweep_check', {
        get: () => assert.fail('read a proof before refusing the unresolved write'),
      });
      assert.throws(() => interrupted.resumeSnapshot(record, session), /CONTINUATION_UNCERTAIN/);
    }
  );
  sessions = open(restart);
  client = await connect(sessions, { compatibility: true });
  const resume = await send('resume_operation', { operation_id });
  let session_id = resume.operation_id;
  const withoutClock = ({ ms: _ms, tool_deadline: _deadline, ...result }) => result;
  assert.deepEqual(withoutClock(await finish(session_id)), withoutClock(initial));
  const next = async (name, args) => {
    session_id = (await send(name, { ...args, session_id })).operation_id;
    const pending = sessions.store.get(session_id).checkpoint;
    assert.deepEqual(pending.session.sweep_check, proof);
    t.diagnostic(`${name} inherited ${jsonBytes(pending)}`);
    return finish(session_id);
  };
  const swept = await next('lyric_sweep', { ...first, seed_from: initial.window.next_seed_from });
  assert.equal(writes.length, 1);
  const { tool, args } = swept.outcome.call;
  assert.equal(tool, 'lyric_plan');
  assert.equal((await next(tool, args)).plan_lines, SHORT.length);
  const words = DRAWN.short.lines
    .slice(0, fields.lyric_screen.words.minItems)
    .map((d) => d.last_word);
  await next('lyric_screen', { words });
  const { seed } = args;
  await next('lyric_grade', { seed, draft: SHORT });
  const { attempts, max_rounds, backtrack } = fields.lyric_revise;
  const revised = await next('lyric_revise', {
    seed,
    attempts: attempts.minimum,
    max_rounds: max_rounds.minimum,
    backtrack: backtrack.minimum,
  });
  assert.ok(Number.isInteger(revised.exit_code));
  const last = sessions.record(session_id, 'lyrics').session;
  assert.deepEqual(last.native.task.workflow.grade.draft, SHORT);
  const changed = { ...first, lines: LONG.length };
  oversized = true;
  const refused = (await send('lyric_sweep', { session_id, ...changed })).operation_id;
  await sessions.wait(refused);
  const error = await send('get_operation', { operation_id: refused });
  assert.equal(oversized, false);
  assert.equal(error.tool_error, true);
  assert.match(error.tool_result.content[0].text, /Checkpoint exceeds the durable wire-byte limit/);
  const kept = sessions.record(refused, 'lyrics').session;
  assert.deepEqual(kept.native.task.workflow.grade.draft, SHORT);
  assert.equal(kept.sweep_check, undefined);
  assert.equal(writes.length, 1);
  await finish(
    (await send('lyric_sweep', { session_id: error.session_id, ...changed })).operation_id
  );
  assert.equal(writes.length, 2);
  assert.deepEqual(writes.at(-1).original, changed);
  const fresh = (await send('begin_lyrics', {})).session_id;
  assert.equal(sessions.record(fresh, 'lyrics').session.sweep_check, undefined);
  await finish((await send('lyric_sweep', { session_id: fresh, ...first })).operation_id);
  assert.equal(writes.length, 3);
});
