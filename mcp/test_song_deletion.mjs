// test_song_deletion.mjs — what one lyric song stores is deleted when its
// final result (exit 0, certified) is delivered, a song with no activity for
// an hour is deleted too, and nothing one song stored is read by another
// (the owner's ruling, 14 Dec 2026).
//
// No song text, form, seed or count is typed here. Lines are drawn by seed
// from the song collection (corpus_lines.mjs, LYRIC_DRAW_SEED); ids and
// scopes are drawn from the system's random source. Each draw's seed is
// printed so a failure replays.
//
// Usage: node --test mcp/test_song_deletion.mjs

import assert from 'node:assert/strict';
import { randomBytes } from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { BriefLedger, deriveBriefKey } from './brief_ledger.js';
import { drawLines } from './corpus_lines.mjs';
import { JobStore } from './job_store.js';
import { RunLedger, RunStore } from './run_store.js';
import { SONG_IDLE_MS, songScopeOf } from './song_scope.js';

const hex = (n) => randomBytes(n).toString('hex');
const temp = (t) => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'song-deletion-'));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  return dir;
};
const clock = () => {
  const c = () => c.t;
  c.t = Date.now();
  return c;
};
const quiet = () => {
  const lines = [];
  const log = (m) => lines.push(String(m));
  log.lines = lines;
  return log;
};
// A song's private scope, made the way a session makes one.
const newScope = () => songScopeOf({ song: hex(32) });

const DRAW = drawLines({ n: 64, tag: 'song-deletion', letters: true, plain: true, words: '3-8' });
console.log(`song-deletion lines drawn with seed ${DRAW.seed}`);
const LINES = [...new Set(DRAW.lines.map((d) => d.line))];
assert.ok(LINES.length >= 16, `enough distinct drawn lines (seed ${DRAW.seed})`);
// Draft k: four drawn lines, none shared with another draft.
const draft = (k) => LINES.slice(4 * k, 4 * k + 4);

test('a session receipt carries its own idle limit, and forget deletes it file and all', (t) => {
  const dir = temp(t);
  const now = clock();
  const store = new JobStore(dir, { now });
  const song = newScope();
  const mine = [hex(32), hex(32)];
  const other = hex(32);
  for (const id of mine) {
    store.begin(id, { request_id: id }, {}, {}, { idleMs: SONG_IDLE_MS, songScope: song });
    store.complete(id, 200, { ok: true });
  }
  store.begin(other, { request_id: other }, {}, {});
  store.complete(other, 200, { ok: true });
  assert.deepEqual(store.songRecords(song).sort(), [...mine].sort());
  assert.equal(store.ttlOf(store.get(mine[0])), SONG_IDLE_MS);
  assert.equal(store.ttlOf(store.get(other)), store.ttlMs);

  // Idle for an hour: the song's receipts go, the other record stays.
  now.t += SONG_IDLE_MS + 1;
  store.prune();
  for (const id of mine) {
    assert.equal(store.get(id), null);
    assert.equal(fs.existsSync(path.join(dir, `${id}.json`)), false);
  }
  assert.ok(store.get(other));

  // forget deletes outright: no file, no stub.
  assert.equal(store.forget([other]), 1);
  assert.equal(store.get(other), null);
  assert.equal(fs.existsSync(path.join(dir, `${other}.json`)), false);
  assert.deepEqual(fs.readdirSync(dir), []);
});

test('the brief ledger checks a song only against its own entries, and deletes them with it', async (t) => {
  const dir = temp(t);
  const now = clock();
  let current = null;
  const ledger = new BriefLedger({
    file: path.join(dir, 'brief-ledger.json'),
    key: deriveBriefKey(hex(32)),
    now,
    scope: () => current,
    log: quiet(),
  });
  const songs = Array.from({ length: 4 }, newScope);
  // Each song's run on the same drawn draft protects its second line.
  const lines = draft(0);
  const changed = [lines[0], LINES[LINES.length - 1], ...lines.slice(2)];
  for (const s of songs) {
    current = s;
    await ledger.capture({ runId: hex(16), cur: lines, input: lines, flagged: [2], briefed: [] });
  }
  const verdict = (scope) => {
    current = scope;
    return ledger.check({ lineSets: [changed] });
  };
  // Every song is refused the change of its own protected line…
  for (const s of songs) assert.equal(verdict(s).ok, false, 'its own entry holds the line');
  // …and a song that captured nothing, and a call outside any song, are not:
  // no other song's entry reaches them.
  assert.equal(verdict(newScope()).ok, true, 'a new song reads no other song');
  assert.equal(verdict(null).ok, true, 'a call outside a song reads no song');

  // The song's end deletes its entries, on disk too.
  const [gone, ...rest] = songs;
  current = null;
  assert.equal(ledger.forgetScope(gone), 1);
  assert.equal(verdict(gone).ok, true, 'a deleted song holds nothing');
  for (const s of rest) assert.equal(verdict(s).ok, false);
  const reread = new BriefLedger({
    file: path.join(dir, 'brief-ledger.json'),
    key: ledger.keySource,
    now,
    scope: () => current,
    log: quiet(),
  });
  assert.equal(reread.free.size + reread.paid.size, rest.length);

  // A song idle for an hour is no longer kept; one that stayed active is.
  const [active, ...idle] = rest;
  now.t += SONG_IDLE_MS - 1;
  ledger.touchSong(active);
  now.t += 2;
  for (const s of idle) assert.equal(verdict(s).ok, true, 'an idle song is gone');
  assert.equal(verdict(active).ok, false, 'an active song keeps its entry');
});

test('the run cache and run ledger file a run under its song and delete it with the song', (t) => {
  const dir = temp(t);
  const now = clock();
  let current = null;
  const file = path.join(dir, 'runs.json');
  const runs = new RunStore({
    now,
    ledger: new RunLedger(file, { now, log: quiet() }),
    scope: () => current,
  });
  const a = newScope();
  const b = newScope();
  current = a;
  const ra = runs.put(hex(8), { draft: draft(1), state: hex(16) }, [hex(16)]);
  current = b;
  const rb = runs.put(hex(8), { draft: draft(2), state: hex(16) }, [hex(16)]);
  current = null;
  const rn = runs.put(hex(8), { draft: draft(3), state: hex(16) }, []);
  assert.equal(ra.song_scope, a);
  assert.equal(rb.song_scope, b);
  assert.equal(rn.song_scope, undefined);
  assert.ok(JSON.parse(fs.readFileSync(file, 'utf8')).songs, 'the ledger files runs by song');

  assert.equal(runs.forgetScope(a), 1);
  assert.equal(runs.get(ra.run_id), null);
  assert.equal(runs.mark(ra.run_id), null, "the ledger forgot the song's run");
  assert.ok(runs.get(rb.run_id));
  assert.ok(runs.mark(rb.run_id));
  const saved = JSON.stringify(JSON.parse(fs.readFileSync(file, 'utf8')));
  assert.ok(!saved.includes(a), "the ledger file holds nothing of the deleted song's scope");

  // An hour idle: the song's run goes; the run outside any song keeps the
  // cache's own limit.
  now.t += SONG_IDLE_MS + 1;
  assert.equal(runs.get(rb.run_id), null);
  assert.ok(runs.get(rn.run_id));
});

// The session layer, with a stand-in engine: what the operation returns is
// decided here, so the deletion is checked apart from what a real song does.
// (test_song_no_leak.mjs runs the real engine.)
async function sessionsWith(t, outcome) {
  const { WorkflowSessions } = await import('./workflow_sessions.js');
  const dir = temp(t);
  const now = clock();
  const forgot = [];
  const touched = [];
  const log = quiet();
  const sessions = new WorkflowSessions({
    store: new JobStore(dir, { now }),
    now,
    log,
    forgetSong: (s) => forgot.push(s),
    touchSong: (s) => touched.push(s),
    sweepSongs: () => 0,
    execute: async (session, tool) => ({
      session,
      // A check publishes its verdict alone; a revision, the song and then it.
      result: {
        content: [
          ...(tool === 'lyric_check' ? [] : [{ type: 'text', text: draft(4).join('\n') }]),
          { type: 'text', text: JSON.stringify(outcome(tool)) },
        ],
      },
    }),
  });
  return { sessions, dir, now, forgot, touched, log };
}
const FINAL = { exit_code: 0, certified: true, findings_measured: true };

test('a song is deleted the moment its exit 0 result is delivered, and only then', async (t) => {
  const { sessions, dir, now, forgot, touched, log } = await sessionsWith(t, () => FINAL);
  const opened = sessions.open('lyrics', { phase: 'edit' });
  const q = sessions.submit(opened.session_id, 'lyrics', 'lyric_check', { lines: draft(5) });
  await sessions.wait(q.operation_id);
  const files = () => fs.readdirSync(dir).filter((f) => f.endsWith('.json'));
  assert.equal(files().length, 2, 'the opening receipt and the check');
  assert.equal(touched.length, 1, 'the operation marked its song active');
  const scope = touched[0];
  assert.match(scope, /^[0-9a-f]{32}$/);

  // A read for detail, or one that is not the delivery, deletes nothing.
  sessions.status(q.operation_id, 'lyrics', { detail: 'full' });
  sessions.status(q.operation_id, 'lyrics');
  assert.equal(files().length, 2);
  assert.deepEqual(forgot, []);

  // The delivery: the result comes back whole, and the song is gone.
  const delivered = sessions.status(q.operation_id, 'lyrics', { deliver: true });
  assert.equal(delivered.status, 'completed');
  assert.ok(delivered.tool_result, 'the result is delivered');
  assert.equal(delivered.session_id, undefined, 'no session continues a finished song');
  assert.match(delivered.note, /exit 0, certified/);
  assert.deepEqual(files(), [], 'every receipt of the song is deleted');
  assert.deepEqual(forgot, [scope], 'everything the song stored elsewhere is deleted');
  // Nothing continues the song: its session is refused, and so is a call
  // that names the final operation.
  assert.throws(() => sessions.status(opened.session_id, 'lyrics'), /SESSION_FINISHED/);
  assert.throws(
    () => sessions.submit(q.operation_id, 'lyrics', 'lyric_check', { lines: draft(5) }),
    /SESSION_FINISHED/
  );
  // Only the final result itself stays readable by its own id, in memory, for
  // its findings (detail) and a lost delivery; then it is gone too.
  const again = sessions.status(q.operation_id, 'lyrics', { deliver: true });
  assert.deepEqual(again.tool_result, delivered.tool_result);
  assert.equal(again.session_id, undefined);
  assert.ok(sessions.status(q.operation_id, 'lyrics', { detail: 'full' }).tool_result);
  assert.ok(delivered.retention_ms > 0 && delivered.retention_ms < SONG_IDLE_MS);
  now.t += delivered.retention_ms + 1;
  for (const id of [opened.session_id, q.operation_id])
    assert.throws(() => sessions.status(id, 'lyrics'), /SESSION_FINISHED/);
  // The one line kept names the tool and its exit code, nothing of the song.
  const said = log.lines.join('\n');
  assert.match(said, /song finished \(lyric_check exit 0\): deleted 2 receipt\(s\)/);
  for (const line of draft(5)) assert.ok(!said.includes(line));
});

test('a revision that finished clean deletes its song when delivered', async (t) => {
  const { sessions, dir, forgot } = await sessionsWith(t, () => ({
    ...FINAL,
    status: 'finished_clean',
  }));
  const opened = sessions.open('lyrics', { phase: 'edit' });
  const q = sessions.submit(opened.session_id, 'lyrics', 'lyric_revise', {
    draft: draft(9),
    scheme: 'X'.repeat(draft(9).length),
  });
  await sessions.wait(q.operation_id);
  const delivered = sessions.status(q.operation_id, 'lyrics', { deliver: true });
  assert.ok(delivered.tool_result, 'the finished song is delivered');
  assert.equal(delivered.session_id, undefined);
  assert.deepEqual(
    fs.readdirSync(dir).filter((f) => f.endsWith('.json')),
    []
  );
  assert.equal(forgot.length, 1);
});

test('a result that is not the final one deletes nothing', async (t) => {
  // Each draw of a verdict that is not final: not certified, not measured,
  // another exit, or a check that names a next call.
  const notFinal = [
    { ...FINAL, certified: false },
    { ...FINAL, findings_measured: false },
    { ...FINAL, exit_code: 3 },
    { ...FINAL, next_call: { tool: 'lyric_revise' } },
  ];
  for (const v of notFinal) {
    const { sessions, dir, forgot } = await sessionsWith(t, () => v);
    const opened = sessions.open('lyrics', { phase: 'edit' });
    const q = sessions.submit(opened.session_id, 'lyrics', 'lyric_check', { lines: draft(6) });
    await sessions.wait(q.operation_id);
    const read = sessions.status(q.operation_id, 'lyrics', { deliver: true });
    assert.equal(read.session_id, q.operation_id, JSON.stringify(v));
    assert.equal(fs.readdirSync(dir).filter((f) => f.endsWith('.json')).length, 2);
    assert.deepEqual(forgot, []);
  }
});

test('a lyric session idle for an hour is deleted by the sweep, unread', async (t) => {
  const { sessions, dir, now } = await sessionsWith(t, () => ({ ...FINAL, exit_code: 3 }));
  const opened = sessions.open('lyrics', { phase: 'edit' });
  const q = sessions.submit(opened.session_id, 'lyrics', 'lyric_check', { lines: draft(7) });
  await sessions.wait(q.operation_id);
  const recipe = sessions.open('recipe');
  const files = () => fs.readdirSync(dir).filter((f) => f.endsWith('.json'));
  assert.equal(files().length, 3);
  assert.ok(sessions.status(q.operation_id, 'lyrics').expires_at <= now.t + SONG_IDLE_MS);
  now.t += SONG_IDLE_MS - 1;
  sessions.sweep();
  assert.equal(files().length, 3, 'not yet an hour');
  now.t += 2;
  sessions.sweep();
  assert.deepEqual(files(), [`${recipe.session_id}.json`], 'only the recipe session is kept');
  assert.throws(() => sessions.status(q.operation_id, 'lyrics'), /SESSION_UNAVAILABLE/);
});

test('get_operation delivers: the read that returns the final result deletes the song', async (t) => {
  const { buildWorkflowServer } = await import('./workflow_tools.js');
  const { Client } = await import('@modelcontextprotocol/sdk/client/index.js');
  const { InMemoryTransport } = await import('@modelcontextprotocol/sdk/inMemory.js');
  const { sessions, dir, forgot } = await sessionsWith(t, () => FINAL);
  const server = await buildWorkflowServer({ domain: 'lyrics', sessions });
  const client = new Client({ name: 'song-deletion', version: '1' }, { capabilities: {} });
  const [ct, st] = InMemoryTransport.createLinkedPair();
  await Promise.all([server.connect(st), client.connect(ct)]);
  t.after(() => client.close());
  const opened = sessions.open('lyrics', { phase: 'edit' });
  const q = sessions.submit(opened.session_id, 'lyrics', 'lyric_check', { lines: draft(8) });
  await sessions.wait(q.operation_id);
  const read = await client.callTool({
    name: 'get_operation',
    arguments: { operation_id: q.operation_id },
  });
  const text = (read.content || []).map((c) => c.text).join('\n');
  assert.match(text, /exit 0, certified/, text.slice(0, 800));
  assert.deepEqual(
    fs.readdirSync(dir).filter((f) => f.endsWith('.json')),
    [],
    'the song is deleted by the read that delivered it'
  );
  assert.equal(forgot.length, 1);
});

test('delivery deletes a certified song regardless of its stored writer', async (t) => {
  const { INTEGRATION, WorkflowSessions } = await import('./workflow_sessions.js');
  const { _verdictInternals } = await import('./lyric_tools.js');
  const { buildWorkflowServer } = await import('./workflow_tools.js');
  const { Client } = await import('@modelcontextprotocol/sdk/client/index.js');
  const { InMemoryTransport } = await import('@modelcontextprotocol/sdk/inMemory.js');
  for (const legacy of [false, true]) {
    const dir = temp(t);
    const saved = new JobStore(dir);
    const source = new WorkflowSessions({ store: saved });
    const cases = [];
    const current = source.fresh('lyrics').writer;
    const variants = [
      ...[..._verdictInternals.WRITERS, undefined].map((writer) => ({ writer })),
      { writer: current, uncertain: true },
      { writer: current, uncertain: true, certified: false },
    ];
    for (const { writer, uncertain, certified = FINAL.certified } of variants) {
      for (const tool of ['lyric_revise', 'lyric_check']) {
        const check = tool === 'lyric_check';
        const session = source.fresh('lyrics', check ? { phase: 'edit' } : {});
        session.writer = writer;
        if (uncertain) session.uncertain = true;
        const id = hex(32);
        const action = { tool, arguments: {} };
        saved.begin(id, { request_id: id, integration: INTEGRATION, action }, {}, { session });
        const verdict = { ...FINAL, certified, ...(check ? {} : { status: 'finished_clean' }) };
        const result = { content: [{ type: 'text', text: JSON.stringify(verdict) }] };
        saved.complete(id, 200, { session, result });
        cases.push({
          operation_id: id,
          writer,
          tool,
          uncertain,
          certified,
          phase: session.task.phase,
        });
      }
    }
    const loaded = new JobStore(dir);
    const sessions = new WorkflowSessions({
      store: legacy ? new JobStore(null) : loaded,
      legacyStore: legacy ? loaded : null,
      log: quiet(),
    });
    const server = await buildWorkflowServer({ domain: 'lyrics', sessions });
    const client = new Client({ name: 'song-deletion', version: '1' }, { capabilities: {} });
    const [ct, st] = InMemoryTransport.createLinkedPair();
    await Promise.all([server.connect(st), client.connect(ct)]);
    t.after(() => client.close());
    for (const { operation_id, writer, tool, uncertain, certified, phase } of cases) {
      const label = uncertain ? `unknown write, certified=${certified}` : (writer ?? 'missing');
      await t.test(`${legacy ? 'legacy' : 'active'} ${tool} ${label}`, async () => {
        const call = (name) => client.callTool({ name, arguments: { operation_id } });
        const read = (await call('get_operation')).structuredContent;
        assert.ok(read.tool_result);
        if (uncertain) assert.equal(read.uncertain_proposal, true);
        if (!certified) {
          assert.deepEqual(read.outcome, {
            kind: 'next_call',
            by: 'writer',
            call: { tool: 'begin_lyrics', args: { phase } },
          });
          assert.equal(read.session_id, operation_id);
          assert.ok(loaded.get(operation_id));
          assert.ok(fs.existsSync(path.join(dir, `${operation_id}.json`)));
          return;
        }
        assert.equal(read.session_id, undefined);
        assert.equal(loaded.get(operation_id), null);
        assert.equal(fs.existsSync(path.join(dir, `${operation_id}.json`)), false);
        assert.deepEqual(
          (await call('get_operation')).structuredContent.tool_result,
          read.tool_result
        );
        const refused = await call('resume_operation');
        assert.equal(refused.isError, true);
        assert.match(refused.content[0].text, /SESSION_FINISHED.*begin_lyrics/);
      });
    }
  }
});
