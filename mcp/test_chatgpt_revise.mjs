// Session adapter tests that drive the REAL lyric harness: recover_only after
// a stopped revise, and lyric_types. Split from test_chatgpt.mjs so each file
// stays inside the runner's per-file budget (--test-timeout) on CI runners;
// the parked new song's continuation is in test_chatgpt_parked.mjs.

import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js';
import { JobStore } from './job_store.js';
import { WorkflowSessions, verdictOf } from './workflow_sessions.js';
import { buildWorkflowServer } from './workflow_tools.js';
import { anyReadingShares, dictionaryReadings, drawLines } from './corpus_lines.mjs';

// Every line is drawn by seed from the song collection (the owner's rule,
// 1 Dec 2026: no typed writing in tests). The first draft must FAIL rime
// riche and the couplet draft must not rhyme, so each run stays open: a line
// is passed over (printed) when its end word shares line 1's from the stressed
// vowel on, which every rhyme and every rime riche does.
const rimeOf = (phones) => {
  const p = phones.split(' ');
  let v = p.findLastIndex((x) => x.endsWith('1'));
  if (v < 0) v = p.findLastIndex((x) => /\d$/.test(x));
  return p.slice(Math.max(0, v)).join(' ');
};
const POOL = drawLines({
  n: 16,
  tag: 'chatgpt-revise/lines',
  words: '2-8',
  plain: true,
  readable: true,
  keyed: true,
}).lines;
// Every reading of each drawn end word: a partner rhymes under none of them.
const READ = dictionaryReadings(POOL.map((d) => d.last_word));
const passedOver = [];
const partnerOf = (first, used) =>
  POOL.find((d) => {
    if (d === first || used.includes(d.line)) return false;
    const clash = anyReadingShares(READ, d.last_word, first.last_word, rimeOf, {
      [d.last_word]: d.last_phones,
      [first.last_word]: first.last_phones,
    });
    if (clash) passedOver.push(`${d.last_word}: rhymes with ${first.last_word}`);
    return !clash;
  });
const [OPEN_A, COUPLET_A] = [POOL[0], POOL[1]];
const OPEN_DRAFT = [OPEN_A.line, partnerOf(OPEN_A, [POOL[1].line])?.line];
const COUPLET_DRAFT = [COUPLET_A.line, partnerOf(COUPLET_A, OPEN_DRAFT)?.line];
const COUPLET_ANSWER = POOL.find((d) => ![...OPEN_DRAFT, ...COUPLET_DRAFT].includes(d.line))?.line;
assert.ok(
  OPEN_DRAFT.every(Boolean) && COUPLET_DRAFT.every(Boolean) && COUPLET_ANSWER,
  `drawn lines for both drafts and the answer (seed ${process.env.LYRIC_DRAW_SEED ?? 'default'})`
);
console.log(`  chatgpt revise draw: passed over ${JSON.stringify(passedOver)}`);

function storeFor(t) {
  const directory = mkdtempSync(join(tmpdir(), 'chatgpt-mcp-'));
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  return { directory, store: new JobStore(directory) };
}

async function connect(t, domain, sessions) {
  const server = await buildWorkflowServer({ domain, sessions });
  const [a, b] = InMemoryTransport.createLinkedPair();
  const client = new Client({ name: 'chatgpt-contract-test', version: '1' }, { capabilities: {} });
  await server.connect(a);
  await client.connect(b);
  t.after(async () => {
    await client.close();
    await server.close();
  });
  return client;
}
async function connectShared(t, sessions) {
  const server = await buildWorkflowServer({ sessions, compatibility: true });
  const [a, b] = InMemoryTransport.createLinkedPair();
  const client = new Client({ name: 'shared-contract-test', version: '1' }, { capabilities: {} });
  await server.connect(a);
  await client.connect(b);
  t.after(async () => {
    await client.close();
    await server.close();
  });
  return client;
}
const data = (result) => {
  assert(result.structuredContent, JSON.stringify(result));
  return result.structuredContent;
};
const call = (client, name, args) => client.callTool({ name, arguments: args });

test('lyric_types is a lookup: it answers at once and takes no session', async (t) => {
  const sessions = new WorkflowSessions({
    store: storeFor(t).store,
    execute: () => assert.fail('a lookup queues no session work'),
  });
  for (const client of [await connect(t, 'lyrics', sessions), await connectShared(t, sessions)]) {
    const tool = (await client.listTools()).tools.find((x) => x.name === 'lyric_types');
    assert.equal(tool.inputSchema.properties.session_id, undefined);
    assert.equal(tool.annotations.readOnlyHint, true);
    assert.equal(tool.outputSchema, undefined);
    const result = await call(client, 'lyric_types', { word_a: 'cat', word_b: 'hat' });
    assert(!result.isError, JSON.stringify(result));
    assert.equal(result.structuredContent, undefined);
  }
  assert.equal(sessions.store.records.size, 0);
});

test('recover_only exports what a lyrics session holds, without an operation', async (t) => {
  const sessions = new WorkflowSessions({ store: storeFor(t).store });
  const client = await connect(t, 'lyrics', sessions);
  const begun = data(await call(client, 'begin_lyrics', { phase: 'edit' }));
  const nothing = await call(client, 'lyric_revise', {
    session_id: begun.session_id,
    recover_only: true,
  });
  assert.equal(nothing.isError, true);
  assert.match(nothing.content[0].text, /NOTHING_TO_RECOVER: .*accepted_draft/);
  const draft = OPEN_DRAFT;
  const queued = data(
    await call(client, 'lyric_revise', {
      session_id: begun.session_id,
      scheme: 'AA',
      relation: 'type:rime riche',
      draft,
      max_rounds: 1,
      attempts: 0,
      backtrack: 0,
    })
  );
  await sessions.wait(queued.operation_id);
  const stopped = data(await call(client, 'get_operation', { operation_id: queued.operation_id }));
  assert.equal(verdictOf(stopped.tool_result).exit_code, 3, JSON.stringify(stopped));
  // The stop's note is the session procedure, and no run capability leaks.
  assert.match(
    stopped.tool_result.content[0].text,
    /CONTINUE: no question is pending\. Rewrite the open line\(s\), then call lyric_revise with the latest session_id, the complete rewritten draft, the same declarations/
  );
  assert.doesNotMatch(JSON.stringify(stopped), /run_[a-f0-9]{64}|run_id/);
  const records = sessions.store.records.size;
  const exported = await call(client, 'lyric_revise', {
    session_id: stopped.session_id,
    recover_only: true,
  });
  assert(!exported.isError, JSON.stringify(exported));
  const artifact = JSON.parse(exported.content[0].text);
  assert.equal(artifact.status, 'recovered_artifact');
  assert.equal(artifact.resumable, false);
  assert(artifact.journal && typeof artifact.journal === 'object');
  // Nothing was recorded, and the session continues from the same id.
  assert.equal(sessions.store.records.size, records);
  assert.equal(data(exported).session_id, stopped.session_id);
  const mixed = await call(client, 'lyric_revise', {
    session_id: stopped.session_id,
    recover_only: true,
    draft: ['x'],
  });
  assert.equal(mixed.isError, true);
  assert.match(mixed.content[0].text, /send only session_id, recover_only/);
  const revise = (await client.listTools()).tools.find((x) => x.name === 'lyric_revise');
  assert.match(revise.inputSchema.properties.recover_only.description, /^With session_id: true/);
  assert.doesNotMatch(revise.inputSchema.properties.recover_only.description, /supplied state/);
});

test('a pending catalog edit survives a connector restart and rejects a different form with the same rhyme groups', async (t) => {
  const { directory, store } = storeFor(t);
  let sessions = new WorkflowSessions({ store });
  let client = await connect(t, 'lyrics', sessions);
  const begun = data(await call(client, 'begin_lyrics', { phase: 'edit' }));
  let current = begun.session_id;
  const run = async (args) => {
    const queued = data(await call(client, 'lyric_revise', { session_id: current, ...args }));
    await sessions.wait(queued.operation_id);
    const receipt = data(
      await call(client, 'get_operation', { operation_id: queued.operation_id })
    );
    if (receipt.session_id) current = receipt.session_id;
    return receipt;
  };
  const draft = COUPLET_DRAFT;
  const first = await run({
    draft,
    catalog_form: 'couplet',
    catalog_variant: 1,
    max_rounds: 1,
    attempts: 1,
    backtrack: 0,
  });
  const stopped = verdictOf(first.tool_result);
  assert.equal(stopped?.exit_code, 4, JSON.stringify(first.tool_result));
  sessions = new WorkflowSessions({ store: new JobStore(directory) });
  client = await connect(t, 'lyrics', sessions);
  const recovered = data(
    await call(client, 'lyric_revise', { session_id: current, recover_only: true })
  );
  const declarations = JSON.parse(recovered.tool_result.content[0].text).journal
    .connector_declarations;
  assert.equal(declarations.catalog_form, 'couplet');
  assert.equal(declarations.catalog_variant, 1);
  assert.equal(Object.hasOwn(declarations, 'form'), false);
  // Both forms impose group 1,2, but the latter adds a syllable obligation.
  const switched = await run({ catalog_form: 'octosyllabic-couplet', catalog_variant: 0 });
  assert.equal(switched.tool_error, true, JSON.stringify(switched));
  assert.match(
    JSON.stringify(switched.tool_result.content),
    /catalog_form differs from the recorded run/
  );
  const continued = await run({ answer: COUPLET_ANSWER });
  const next = verdictOf(continued.tool_result);
  assert.ok(
    [0, 3, 4].includes(next?.exit_code),
    JSON.stringify(continued.tool_result).slice(0, 1800)
  );
  const replay = data(
    await call(client, 'lyric_revise', { session_id: current, recover_only: true })
  );
  assert.deepEqual(
    JSON.parse(replay.tool_result.content[0].text).journal.connector_declarations,
    declarations
  );
});

test('edit session rechecks an uncertified stop and completes a check alone', async (t) => {
  const sessions = new WorkflowSessions({ store: storeFor(t).store });
  const client = await connectShared(t, sessions);
  let { session_id } = data(await call(client, 'begin_lyrics', { phase: 'edit' }));
  const run = async (name, args) => {
    const { operation_id } = data(await call(client, name, { session_id, ...args }));
    await sessions.wait(operation_id);
    const receipt = data(await call(client, 'get_operation', { operation_id }));
    session_id = receipt.session_id;
    assert(!receipt.tool_error, JSON.stringify(receipt.tool_result));
    return { ...receipt, verdict: verdictOf(receipt.tool_result) };
  };
  const pair = drawLines({
    n: 8,
    tag: 'edit-session/recheck',
    pairs: 'assonance',
    words: '3-6',
    letters: true,
    nonwords: 1,
  });
  const mandate = { scheme: 'AA', relation: 'class:ASSONANCE' };
  // Select a clean control first. The drawn pair can itself carry writing flags.
  let lines;
  for (const candidate of pair.pairs) {
    const { verdict } = await run('lyric_check', { ...mandate, lines: candidate });
    if (verdict.exit_code === 0) {
      lines = candidate;
      break;
    }
    assert.equal(verdict.exit_code, 3);
  }
  assert.ok(lines, `no clean pair for draw seed ${pair.seed}`);
  const recovered = await run('lyric_recover', { lines });
  assert.match(recovered.verdict.meaning, /leave meter unjudged/);
  const limits = { attempts: 0, backtrack: 0, max_rounds: 1 };
  const draft = [lines[0], lines[1].replace(/[A-Za-z']+([^A-Za-z']*)$/, pair.nonwords[0] + '$1')];
  const stopped = await run('lyric_revise', { draft, ...mandate, ...limits });
  assert.equal(stopped.verdict.exit_code, 2);
  assert.match(
    stopped.tool_result.content[0].text,
    /CONTINUE: .*lyric_check, then call lyric_revise/
  );
  const next = stopped.verdict.outcome.call;
  assert.equal(next.tool, 'lyric_check');
  const check = await run(next.tool, { ...next.args, ...mandate, lines });
  assert.match(check.verdict.not_checked.join(' '), /meter/i);
  assert.equal(check.verdict.exit_code, 0);
  assert.equal(check.verdict.certified, true);
  assert.match(check.verdict.meaning, /Check complete/);
  assert.deepEqual(check.verdict.blocking, []);
  assert.equal(check.verdict.next_call, undefined);
  assert.equal(check.verdict.outcome.call, null);
  const full = data(
    await call(client, 'get_operation', { operation_id: check.operation_id, detail: 'full' })
  );
  assert.equal(verdictOf(full.tool_result).blueprint_declared, false);
  for (const field of ['flags', 'whole_flags', 'coverage', 'unreadable'])
    assert.ok(Object.hasOwn(verdictOf(full.tool_result), field), field);
  const revised = await run('lyric_revise', { draft: lines, ...mandate, ...limits, new_run: true });
  assert.equal(revised.verdict.exit_code, 0);
  assert.equal(revised.verdict.status, 'finished_clean');
  assert.equal(revised.verdict.certified, true);
});
