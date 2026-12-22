import { createHash, randomBytes, randomInt } from 'node:crypto';
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  mkdtempSync,
  promises as asyncFileSystem,
  readFileSync,
  renameSync,
  rmSync,
  writeFileSync,
} from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js';
import { JobStore } from './job_store.js';
import {
  WorkflowSessions,
  SESSION_STORE_LIMITS,
  publicToolResult,
  receiptOutcome,
  executeNative,
} from './workflow_sessions.js';
import { buildWorkflowServer } from './workflow_tools.js';
import { LYRIC_TOOL_SCHEMAS, _verdictInternals, readerPythonBridge } from './lyric_tools.js';
import { automaticFormCandidates, sweepCount } from './lyric_form.js';
import { catalogSelection, sessionOutcome } from './lyric_workflow.js';
import { completeEmptySweep, legacyStated, legacySweep, stated } from './statement_fixture.mjs';
import { buildServer } from './tools.js';
import { startRecipe, editRecipe, renderRecipe, listTraditions } from './engine.js';
import { requestContext } from './execution_context.js';
import { continuationSemanticIdentity, decodeState, encodeState } from './state_codec.js';
import { PaidLedger, createOperationBudget } from './paid_budget.js';
import { drawBatch } from './corpus_lines.mjs';

// Every song line is drawn by seed from the song collection (the owner's rule,
// 1 Dec 2026: no typed writing in tests). One accepted line must hold a
// character outside ASCII, so the stored progress is shown to keep such text
// exactly: it is the first such line of a wider draw.
const DRAWN = drawBatch({
  lines: { n: 11, tag: 'chatgpt/lines', words: '3-8', plain: true, keyed: true },
  wide: { n: 150, tag: 'chatgpt/non-ascii', words: '3-8' },
});
const LINES = DRAWN.lines.lines.map((d) => d.line);
// eslint-disable-next-line no-control-regex
const NON_ASCII = DRAWN.wide.lines.map((d) => d.line).find((line) => /[^\x00-\x7f]/.test(line));
assert.ok(NON_ASCII, `a drawn line outside ASCII (corpus draw seed ${DRAWN.wide.seed})`);
const PASTED = LINES.slice(7, 11);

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
const value = (result) => JSON.parse(result.tool_result.content[0].text);
const call = (client, name, args) => client.callTool({ name, arguments: args });

test('recipe MCP carries exact workspaces through reconnects and all four formats', async (t) => {
  const { store, directory } = storeFor(t);
  let sessions = new WorkflowSessions({ store });
  let client = await connect(t, 'recipe', sessions);
  const initial = data(await call(client, 'start_recipe', { traditions: ['delta_blues'] }));
  const original = startRecipe({ traditions: ['delta_blues'] });
  assert.equal(value(initial).recipe, original.recipe);
  assert(!('workspace' in value(initial)));
  await client.close();
  sessions = new WorkflowSessions({ store: new JobStore(directory) });
  client = await connect(t, 'recipe', sessions);
  const edits = [{ action: 'set_preface', card: 'voice', preface: 'worn' }];
  const edited = data(await call(client, 'edit_recipe', { session_id: initial.session_id, edits }));
  const expected = editRecipe({ workspace: original.workspace, edits });
  assert.equal(value(edited).recipe, expected.recipe);
  assert.deepEqual(value(edited).render_warnings, expected.render_warnings);
  let session_id = edited.session_id;
  for (const format of ['rich', 'tags', 'prose', 'compact']) {
    const result = data(await call(client, 'render_recipe', { session_id, format }));
    assert.equal(
      value(result).recipe,
      renderRecipe({ workspace: expected.workspace, format }).recipe
    );
    assert(value(result).recipe_chars <= 1000);
    session_id = result.session_id;
  }
  const tools = (await client.listTools()).tools;
  assert.equal(tools.length, 11);
  for (const name of ['start_recipe', 'edit_recipe', 'render_recipe']) {
    const tool = tools.find((item) => item.name === name);
    assert(tool.outputSchema);
    assert(!tool.inputSchema.properties.workspace);
    assert.equal(tool.annotations.readOnlyHint, false);
  }
});

test('same parent and input dispatch once; stale input and cross-task capabilities refuse', async (t) => {
  const { store } = storeFor(t);
  let dispatches = 0,
    release;
  const gate = new Promise((resolve) => {
    release = resolve;
  });
  const sessions = new WorkflowSessions({
    store,
    execute: async (session) => {
      dispatches++;
      await gate;
      return { session, result: { content: [{ type: 'text', text: 'done' }] } };
    },
  });
  const opened = sessions.open('recipe');
  const a = sessions.submit(opened.session_id, 'recipe', 'start_recipe', {
    traditions: ['delta_blues'],
  });
  const b = sessions.submit(opened.session_id, 'recipe', 'start_recipe', {
    traditions: ['delta_blues'],
  });
  assert.equal(a.operation_id, b.operation_id);
  assert.equal(a.status, 'pending');
  assert.throws(
    () =>
      sessions.submit(opened.session_id, 'recipe', 'start_recipe', { traditions: ['afrobeat'] }),
    /STALE_SESSION/
  );
  assert.throws(() => sessions.status(a.operation_id, 'lyrics'), /SESSION_SCOPE/);
  release();
  await sessions.wait(a.operation_id);
  assert.equal(dispatches, 1);
  assert.equal(sessions.status(a.operation_id, 'recipe').status, 'completed');
  assert.equal(
    sessions.submit(opened.session_id, 'recipe', 'start_recipe', { traditions: ['delta_blues'] })
      .operation_id,
    a.operation_id
  );
});

test('recipe operation interrupted after durable admission resumes once through MCP', async (t) => {
  const { store, directory } = storeFor(t);
  let sessions = new WorkflowSessions({ store });
  let client = await connect(t, null, sessions);
  const initial = data(await call(client, 'start_recipe', { traditions: ['delta_blues'] }));
  const parent = store.get(initial.session_id);
  const edits = [{ action: 'set_preface', card: 'voice', preface: 'worn' }];
  // A receipt written before dispatch is the durable state left by a crash.
  const operation_id = 'e'.repeat(64);
  store.begin(
    operation_id,
    {
      request_id: operation_id,
      continuation_id: initial.session_id,
      integration: parent.intent.integration,
      action: { tool: 'edit_recipe', arguments: { edits }, resumed: false },
    },
    {},
    { session: parent.response.body.session }
  );
  await client.close();
  sessions = new WorkflowSessions({ store: new JobStore(directory) });
  client = await connect(t, null, sessions);
  const interrupted = data(await call(client, 'get_operation', { operation_id }));
  assert.equal(interrupted.status, 'interrupted');
  assert.equal(interrupted.resumable, true);
  const resumed = data(await call(client, 'resume_operation', { operation_id }));
  const expected = editRecipe({
    workspace: startRecipe({ traditions: ['delta_blues'] }).workspace,
    edits,
  });
  assert.equal(value(resumed).recipe, expected.recipe);
  assert.equal(
    data(await call(client, 'resume_operation', { operation_id })).operation_id,
    resumed.operation_id
  );
});

test('lyrics run independently of the submitting MCP connection', async (t) => {
  const { store } = storeFor(t);
  let release;
  const gate = new Promise((resolve) => {
    release = resolve;
  });
  let exactResult;
  const sessions = new WorkflowSessions({
    store,
    execute: async (session, _name, args) => {
      await gate;
      assert.equal(requestContext().signal.aborted, false);
      assert(requestContext().budget);
      exactResult = completeEmptySweep(session.native.task, args);
      return { session, result: exactResult };
    },
  });
  const client = await connect(t, 'lyrics', sessions);
  const initial = data(await call(client, 'begin_lyrics', {}));
  // The caller writes every line: no outside session names the service writer.
  assert.equal(store.get(initial.session_id).response.body.session.writer, 'interview');
  const queued = data(
    await call(
      client,
      'lyric_sweep',
      stated({ session_id: initial.session_id, seed_from: 31, count: 1 })
    )
  );
  assert.equal(queued.status, 'pending');
  await client.close();
  release();
  await sessions.wait(queued.operation_id);
  const reconnected = await connect(t, 'lyrics', sessions);
  const completed = data(
    await call(reconnected, 'get_operation', { operation_id: queued.operation_id })
  );
  assert.equal(completed.status, 'completed');
  assert(exactResult);
  assert.deepEqual(completed.tool_result, exactResult);
});

test('creation receipts cannot be fabricated through MCP input or skipped', async (t) => {
  const { store } = storeFor(t);
  const sessions = new WorkflowSessions({ store });
  const client = await connect(t, 'lyrics', sessions);
  const initial = data(await call(client, 'begin_lyrics', {}));
  // A forged receipt argument is not part of any schema: it is dropped before
  // the tool sees it, and the creation order still refuses the plan.
  const forged = data(
    await call(client, 'lyric_plan', {
      session_id: initial.session_id,
      seed: 31,
      workflow: { completedSteps: ['sweep', 'screen'] },
    })
  );
  await sessions.wait(forged.operation_id);
  const refusedForged = sessions.status(forged.operation_id, 'lyrics');
  assert.equal(refusedForged.tool_result.isError, true);
  assert.match(refusedForged.tool_result.content[0].text, /CREATION_ORDER/);
  assert.equal(
    store.get(forged.operation_id).response.body.session.native.task.workflow?.plan,
    undefined
  );
  const tools = (await client.listTools()).tools;
  assert.equal(tools.length, 12);
  const revise = tools.find((tool) => tool.name === 'lyric_revise');
  for (const field of ['state', 'checkpoint', 'run_id', 'run_revision', 'writer', 'workspace'])
    assert(!revise.inputSchema.properties[field]);
  assert.equal(revise.annotations.readOnlyHint, false);
  // No outside surface calls a model provider: the caller writes every line.
  assert.equal(revise.annotations.openWorldHint, false);
  const begin = tools.find((tool) => tool.name === 'begin_lyrics');
  assert.deepEqual(Object.keys(begin.inputSchema.properties), ['phase']);
  assert.doesNotMatch(begin.description, /kitchen|Gemini/i);
});

test('restart marks admitted work interrupted and never automatically executes it', async (t) => {
  const { store, directory } = storeFor(t);
  let release;
  const gate = new Promise((resolve) => {
    release = resolve;
  });
  const sessions = new WorkflowSessions({
    store,
    execute: async (session) => {
      await gate;
      return { session, result: { content: [] } };
    },
  });
  const opened = sessions.open('lyrics');
  const q = sessions.submit(opened.session_id, 'lyrics', 'lyric_revise', {});
  // A fresh process sees the durable intent before any worker response.
  const recovered = new WorkflowSessions({
    store: new JobStore(directory),
    execute: () => assert.fail('automatic replay'),
  });
  const r = recovered.status(q.operation_id, 'lyrics');
  assert.equal(r.status, 'interrupted');
  assert.equal(r.resumable, false);
  assert.throws(() => recovered.resume(q.operation_id, 'lyrics'), /CONTINUATION_UNCERTAIN/);
  release();
  await sessions.wait(q.operation_id);
});

function checkpoint(overrides = {}) {
  return {
    version: 1,
    status: 'accepted',
    input_draft: ['original'],
    accepted_lines: ['accepted'],
    answered: { propose: [], propose_group: [] },
    connector_declarations: { seed: 31, writer: 'interview' },
    connector_semantic_identity: continuationSemanticIdentity(),
    ...overrides,
  };
}

test('safe resume carries original replay input and accepted journal, and deduplicates', async (t) => {
  const { store } = storeFor(t);
  let executions = 0;
  const sessions = new WorkflowSessions({
    store,
    execute: async (session) => {
      executions++;
      if (executions === 1) {
        requestContext().onCheckpoint(checkpoint());
        throw new Error('lost result');
      }
      const args = session.native.continuation.args;
      assert.deepEqual(args.draft, ['original']);
      const decoded = decodeState(args.state);
      assert.deepEqual(decoded.accepted_lines, ['accepted']);
      return { session, result: { content: [{ type: 'text', text: 'resumed' }] } };
    },
  });
  const initial = sessions.open('lyrics');
  const q = sessions.submit(initial.session_id, 'lyrics', 'lyric_revise', { seed: 31 });
  await sessions.wait(q.operation_id);
  const interrupted = sessions.status(q.operation_id, 'lyrics');
  assert.equal(interrupted.resumable, true);
  assert.deepEqual(interrupted.accepted_draft, ['accepted']);
  const resumed = sessions.resume(q.operation_id, 'lyrics');
  assert.equal(sessions.resume(q.operation_id, 'lyrics').operation_id, resumed.operation_id);
  await sessions.wait(resumed.operation_id);
  assert.equal(executions, 2);
  assert.equal(
    sessions.status(resumed.operation_id, 'lyrics').tool_result.content[0].text,
    'resumed'
  );
});

// The shared /mcp endpoint serves both families, so its server has no domain of
// its own: resume_operation must take the domain from the operation's session.
// (Found by the 2026-09-27 re-audit: every lyric resume over /mcp was refused
// SESSION_SCOPE, and the tests above only resumed through the session API.)
test('resume_operation continues an interrupted lyric operation over the shared endpoint', async (t) => {
  const { store } = storeFor(t);
  let executions = 0;
  const sessions = new WorkflowSessions({
    store,
    execute: async (session) => {
      executions++;
      if (executions === 1) {
        requestContext().onCheckpoint(checkpoint());
        throw new Error('lost result');
      }
      assert.deepEqual(decodeState(session.native.continuation.args.state).accepted_lines, [
        'accepted',
      ]);
      return { session, result: { content: [{ type: 'text', text: 'resumed over /mcp' }] } };
    },
  });
  for (const client of [await connectShared(t, sessions), await connect(t, null, sessions)]) {
    executions = 0;
    const opened = sessions.open('lyrics');
    const q = sessions.submit(opened.session_id, 'lyrics', 'lyric_revise', { seed: 31 });
    await sessions.wait(q.operation_id);
    const read = data(await call(client, 'get_operation', { operation_id: q.operation_id }));
    assert.equal(read.status, 'interrupted');
    assert.equal(read.resumable, true);
    const resumed = data(await call(client, 'resume_operation', { operation_id: q.operation_id }));
    assert.equal(resumed.tool, 'lyric_revise');
    await sessions.wait(resumed.operation_id);
    const done = await call(client, 'get_operation', { operation_id: resumed.operation_id });
    assert.equal(data(done).status, 'completed');
    assert.equal(done.content[0].text, 'resumed over /mcp');
    assert.equal(executions, 2);
  }
});

test('unknown provider outcome blocks resume while retaining accepted lyrics', async (t) => {
  const { store } = storeFor(t);
  const sessions = new WorkflowSessions({
    store,
    execute: async () => {
      requestContext().onCheckpoint(checkpoint({ status: 'proposing' }));
      requestContext().onProposerUsage({ in_flight: true });
      throw new Error('connection lost after provider admission');
    },
  });
  const first = sessions.open('lyrics');
  const q = sessions.submit(first.session_id, 'lyrics', 'lyric_revise', {});
  await sessions.wait(q.operation_id);
  const r = sessions.status(q.operation_id, 'lyrics');
  assert.equal(r.uncertain_proposal, true);
  assert.equal(r.resumable, false);
  assert.deepEqual(r.accepted_draft, ['accepted']);
  assert.throws(() => sessions.resume(q.operation_id, 'lyrics'), /CONTINUATION_UNCERTAIN/);
});

test('a second interruption exports inherited accepted lyrics without authorizing replay', async (t) => {
  for (const providerStarted of [false, true]) {
    const { store, directory } = storeFor(t);
    const accepted = [NON_ASCII, '', LINES[0]];
    let executions = 0;
    const sessions = new WorkflowSessions({
      store,
      execute: async () => {
        executions++;
        if (executions === 1)
          requestContext().onCheckpoint(checkpoint({ accepted_lines: accepted }));
        else if (providerStarted) requestContext().onProposerUsage({ in_flight: true });
        throw new Error('connection lost before the next checkpoint');
      },
    });
    const initial = sessions.open('lyrics');
    const first = sessions.submit(initial.session_id, 'lyrics', 'lyric_revise', {});
    await sessions.wait(first.operation_id);
    const second = sessions.resume(first.operation_id, 'lyrics');
    await sessions.wait(second.operation_id);
    const recovered = new WorkflowSessions({
      store: new JobStore(directory),
      execute: () => assert.fail('recovery must not dispatch'),
    });
    const client = await connect(t, null, recovered);
    const result = data(await call(client, 'get_operation', { operation_id: second.operation_id }));
    assert.equal(result.status, 'interrupted');
    assert.deepEqual(result.accepted_draft, accepted);
    assert.equal(result.resumable, false);
    assert.equal(result.uncertain_proposal, providerStarted);
    assert.equal(recovered.store.get(second.operation_id).progress, null);
    assert.throws(() => recovered.resume(second.operation_id, 'lyrics'), /CONTINUATION_UNCERTAIN/);
    assert.equal(executions, 2);
  }
});

test('inherited accepted lyrics survive payload pressure until their own receipt expires', async (t) => {
  const { directory } = storeFor(t);
  let now = 1000;
  const store = new JobStore(directory, { maxPayloadRecords: 4, ttlMs: 100, now: () => now });
  let executions = 0;
  const sessions = new WorkflowSessions({
    store,
    execute: async () => {
      if (++executions === 1) requestContext().onCheckpoint(checkpoint());
      throw new Error('response lost');
    },
  });
  const initial = sessions.open('lyrics');
  const first = sessions.submit(initial.session_id, 'lyrics', 'lyric_revise', {});
  await sessions.wait(first.operation_id);
  now = 1050;
  const second = sessions.resume(first.operation_id, 'lyrics');
  await sessions.wait(second.operation_id);
  now = 1101; // The earlier receipt expires; this operation is the only remaining copy.
  for (let i = 0; i < 12; i++) sessions.open('recipe');
  assert.equal(store.get(first.operation_id), null);
  for (let i = 1; i <= 3; i++) {
    const request_id = i.toString(16).padStart(64, '0');
    store.begin(request_id, { request_id });
  }
  const request_id = '4'.padStart(64, '0');
  assert.throws(() => store.begin(request_id, { request_id }), { code: 'JOB_CAPACITY' });
  assert.equal(store.get(second.operation_id).state, 'interrupted');
  assert.deepEqual(sessions.status(second.operation_id, 'lyrics').accepted_draft, ['accepted']);
  now = 1151;
  assert.equal(store.get(second.operation_id), null);
  assert.equal(executions, 2);
});

test('fresh progress supersedes the inherited draft and retains its own replay decision', async (t) => {
  for (const accepted_lines of [['newly accepted'], []]) {
    const { store } = storeFor(t);
    let executions = 0;
    const sessions = new WorkflowSessions({
      store,
      execute: async () => {
        requestContext().onCheckpoint(
          ++executions === 1 ? checkpoint() : checkpoint({ accepted_lines, status: 'proposing' })
        );
        throw new Error('response lost');
      },
    });
    const initial = sessions.open('lyrics');
    const first = sessions.submit(initial.session_id, 'lyrics', 'lyric_revise', {});
    await sessions.wait(first.operation_id);
    const second = sessions.resume(first.operation_id, 'lyrics');
    await sessions.wait(second.operation_id);
    const result = sessions.status(second.operation_id, 'lyrics');
    assert.deepEqual(result.accepted_draft, accepted_lines);
    assert.equal(result.uncertain_proposal, true);
    assert.equal(result.resumable, false);
    assert.throws(() => sessions.resume(second.operation_id, 'lyrics'), /CONTINUATION_UNCERTAIN/);
  }
});

test('private result envelopes are hidden without changing the song or verdict', () => {
  const song = `[VERSE]\n${LINES[1]}`;
  const raw = {
    content: [
      { type: 'text', text: song },
      {
        type: 'text',
        text: JSON.stringify({
          exit_code: 2,
          certified: false,
          workspace: { private: true },
          state: 'secret',
          checkpoint: 'secret2',
          final_draft: [LINES[1]],
        }),
      },
    ],
  };
  const result = publicToolResult(raw);
  assert.equal(result.content[0].text, song);
  const verdict = JSON.parse(result.content[1].text);
  assert.equal(verdict.certified, false);
  assert.equal(verdict.exit_code, 2);
  for (const field of ['state', 'workspace', 'checkpoint']) assert(!(field in verdict));
});

// In a session the raw engine's CONTINUE paragraph is replaced with the
// procedure that works there. What the engine printed AFTER that paragraph
// (the advice about a refused declaration, which no rewrite of a line
// reaches) was replaced along with it, so a session caller never read it
// (writer plan, stage 2).
test('a session replaces the continue paragraph and keeps what is printed after it', () => {
  const after = '<advice printed after the continue paragraph>\nits second line\n\n<one more>';
  const head = '<song>\n\nNOT FINISHED: <why>.';
  const publish = (note, tail, task) =>
    publicToolResult(
      { content: [{ type: 'text', text: `${head}\n\nCONTINUE: ${note}${tail}` }] },
      task
    ).content[0].text;
  for (const [note, task] of [
    ['no question is pending. <raw procedure>\nits second line.', null],
    ['no question is pending. <raw procedure>\nits second line.', { phase: 'edit' }],
    ['<raw procedure> with `state` passed back verbatim.', null],
  ]) {
    const bare = publish(note, '', task);
    assert.ok(bare.startsWith(`${head}\n\nCONTINUE: `), bare);
    assert.ok(!bare.includes('<raw procedure>') && !bare.includes('second line'), bare);
    // The same paragraph is written whether or not anything follows it, and
    // what follows is kept to the letter.
    assert.equal(publish(note, `\n\n${after}`, task), `${bare}\n\n${after}`);
  }
});

test('outside lyric sessions never hand revision to the service writer', async (t) => {
  // Owner's rule (2026-09-27): the service's Gemini writer runs only where
  // Gemini writes the whole song — the website chat. A lyrics session opens on
  // any store, names the caller as its writer, and ignores a writer argument.
  const sessions = new WorkflowSessions({ store: new JobStore() });
  const opened = sessions.open('lyrics', { writer: 'kitchen' });
  assert.equal(opened.status, 'completed');
  assert.equal(sessions.record(opened.session_id, 'lyrics').session.writer, 'interview');
  assert.equal(sessions.open('recipe').durable, false);
  // A session recorded before the rule named the service writer; it cannot revise.
  const { store } = storeFor(t);
  const legacy = new WorkflowSessions({ store });
  const session = legacy.record(legacy.open('lyrics').session_id, 'lyrics').session;
  session.writer = 'kitchen';
  const oldId = randomBytes(32).toString('hex');
  const body = { request_id: oldId, integration: 'chatgpt-v1', action: 'open' };
  store.begin(oldId, body, {}, { session });
  store.complete(oldId, 200, { session, result: { content: [] } });
  const q = legacy.submit(oldId, 'lyrics', 'lyric_revise', { seed: 31, draft: ['x'] });
  await legacy.wait(q.operation_id);
  const refused = legacy.status(q.operation_id, 'lyrics');
  assert.equal(refused.tool_result.isError, true);
  assert.match(refused.tool_result.content[0].text, /SESSION_WRITER_RETIRED/);
});

test('unsettled operation budget blocks replay even without a proposer usage callback', async (t) => {
  const { store } = storeFor(t);
  const ledger = new PaidLedger({ pricing: () => ({ input: 1, output: 1 }) });
  for (const interrupted of [false, true]) {
    const sessions = new WorkflowSessions({
      store,
      createBudget: (options) => createOperationBudget({ ...options, ledger }),
      execute: async (session) => {
        requestContext().onCheckpoint(checkpoint());
        requestContext().budget.reserve({
          model: 'fixture',
          inputBytes: 100,
          maxOutputTokens: 100,
        });
        if (interrupted) throw new Error('lost usage and response');
        return { session, result: { content: [] } };
      },
    });
    const opened = sessions.open('lyrics');
    const q = sessions.submit(opened.session_id, 'lyrics', 'lyric_revise', {});
    await sessions.wait(q.operation_id);
    const r = sessions.status(q.operation_id, 'lyrics');
    assert.equal(r.status, interrupted ? 'interrupted' : 'completed');
    assert.equal(r.uncertain_proposal, true);
    assert.equal(r.resumable, false);
    assert.throws(
      () =>
        interrupted
          ? sessions.resume(q.operation_id, 'lyrics')
          : sessions.submit(q.operation_id, 'lyrics', 'lyric_revise', {}),
      /CONTINUATION_UNCERTAIN/
    );
  }
  assert(ledger.snapshot().unknownUsd > 0);
  assert.equal(ledger.snapshot().reservedUsd, 0);
});

test('failed completion preserves accepted lyrics and closes recovery admission', async (t) => {
  const { store } = storeFor(t);
  const sessions = new WorkflowSessions({
    store,
    execute: async () => {
      requestContext().onCheckpoint(checkpoint());
      store.complete = () => {
        throw new Error('disk unavailable');
      };
      store.interrupt = () => {
        throw new Error('disk unavailable');
      };
      throw new Error('response lost');
    },
  });
  const opened = sessions.open('lyrics');
  const q = sessions.submit(opened.session_id, 'lyrics', 'lyric_revise', {});
  await sessions.wait(q.operation_id);
  const r = sessions.status(q.operation_id, 'lyrics');
  assert.equal(r.status, 'interrupted');
  assert.deepEqual(r.accepted_draft, ['accepted']);
  assert.equal(r.resumable, false);
  assert.throws(() => sessions.resume(q.operation_id, 'lyrics'), /disk unavailable|Recovery store/);
});

test('an accounting settlement failure marks the operation uncertain without latching the store', async (t) => {
  const { store } = storeFor(t);
  const unwritableLedger = () => ({
    reserve() {},
    settle() {},
    snapshot: () => ({ usd: 0, reservedUsd: 0, unknownUsd: 0, maxUsd: 1, events: [] }),
    close() {
      throw Object.assign(new Error('ACCOUNTING_UNAVAILABLE: ledger unwritable'), {
        code: 'ACCOUNTING_UNAVAILABLE',
      });
    },
  });
  for (const interrupted of [false, true]) {
    const sessions = new WorkflowSessions({
      store,
      createBudget: unwritableLedger,
      execute: async (session) => {
        requestContext().onCheckpoint(checkpoint());
        if (interrupted) throw new Error('response lost');
        return { session, result: { content: [{ type: 'text', text: '{"exit_code":0}' }] } };
      },
    });
    const opened = sessions.open('lyrics');
    const q = sessions.submit(opened.session_id, 'lyrics', 'lyric_revise', {});
    await sessions.wait(q.operation_id);
    const r = sessions.status(q.operation_id, 'lyrics');
    assert.equal(r.status, interrupted ? 'interrupted' : 'completed');
    assert.equal(r.uncertain_proposal, true);
    assert.equal(r.resumable, false);
    // A finished result is kept, not discarded with the settlement.
    if (!interrupted) assert.deepEqual(value(r), { exit_code: 0 });
    else assert.deepEqual(r.accepted_draft, ['accepted']);
    assert.throws(
      () =>
        interrupted
          ? sessions.resume(q.operation_id, 'lyrics')
          : sessions.submit(q.operation_id, 'lyrics', 'lyric_revise', {}),
      /CONTINUATION_UNCERTAIN/
    );
    // The fault was the ledger's, not the receipt store's: other sessions go on.
    assert.equal(store.failure, null);
    assert.equal(sessions.open('lyrics').status, 'completed');
  }
});

test('a store that cannot record its own capacity refusal latches instead of rejecting the operation', async (t) => {
  const { store } = storeFor(t);
  const capacity = () => {
    throw Object.assign(new Error('capacity again'), { code: 'JOB_CAPACITY', status: 503 });
  };
  const sessions = new WorkflowSessions({
    store,
    execute: async () => {
      requestContext().onCheckpoint(checkpoint());
      store.complete = capacity;
      store.interrupt = capacity;
      throw new Error('response lost');
    },
  });
  const opened = sessions.open('lyrics');
  const q = sessions.submit(opened.session_id, 'lyrics', 'lyric_revise', {});
  // Nobody awaits a lyric operation in production; a rejection here would be
  // an unhandled one and would end the process.
  await sessions.wait(q.operation_id);
  const r = sessions.status(q.operation_id, 'lyrics');
  assert.equal(r.status, 'interrupted');
  assert.deepEqual(r.accepted_draft, ['accepted']);
  assert.equal(r.resumable, false);
  assert.match(String(store.failure), /capacity again/);
});

test('cheap unrelated sessions cannot retire an interrupted operation holding accepted lyrics', async (t) => {
  const { directory } = storeFor(t);
  const store = new JobStore(directory, { maxPayloadRecords: 8 });
  const sessions = new WorkflowSessions({
    store,
    execute: async (session, name) => {
      if (name === 'lyric_revise') {
        requestContext().onCheckpoint(checkpoint());
        throw new Error('response lost');
      }
      return { session, result: { content: [{ type: 'text', text: '{}' }] } };
    },
  });
  const opened = sessions.open('lyrics');
  const held = sessions.submit(opened.session_id, 'lyrics', 'lyric_revise', {});
  await sessions.wait(held.operation_id);
  assert.equal(sessions.status(held.operation_id, 'lyrics').status, 'interrupted');
  // Three times the payload cap in recipe sessions, each two receipts.
  for (let i = 0; i < 12; i++) {
    const recipe = sessions.open('recipe');
    const op = sessions.submit(recipe.session_id, 'recipe', 'start_recipe', { tradition: 'x' });
    await sessions.wait(op.operation_id);
  }
  const r = sessions.status(held.operation_id, 'lyrics');
  assert.equal(r.status, 'interrupted');
  assert.deepEqual(r.accepted_draft, ['accepted']);
  assert.equal(r.resumable, true);
  // Its superseded parent was the cheapest loss and went first.
  assert.equal(store.get(opened.session_id).state, 'retired');
});

test('one connection exposes both workflows, preserving independent sessions across reconnects', async (t) => {
  const { store } = storeFor(t);
  const sessions = new WorkflowSessions({ store });
  let client = await connect(t, null, sessions);
  const tools = (await client.listTools()).tools;
  assert.equal(tools.length, 21);
  assert.equal(new Set(tools.map((tool) => tool.name)).size, 21);
  // The session paragraph says what a session replaces; the raw engine's own
  // guidance (fences, ids, intent->edit map, presentation, bans, pasted-lyrics
  // order, FLAGS vs NOTES) follows it verbatim instead of a shorter third copy.
  const { expectedSurface } = await import('./surface_contract.js');
  const rawGuide = (await expectedSurface(null)).init.instructions;
  assert.match(client.getInstructions(), /^Codex Musica serves recording recipes and lyrics/);
  assert.match(client.getInstructions(), /SESSIONS\. start_recipe and begin_lyrics/);
  assert(client.getInstructions().endsWith('\n' + rawGuide));
  for (const phrase of [
    /NO coherence fences/,
    /an unknown id is refused/,
    // ~~/UNSKIPPABLE/~~ — the ban is report-only since 2026-10-04 (owner's ruling).
    // ~~/reported as notes: they hold no/~~ — the guide names no system ban
    // to the writer (2026-10-27, D6).
    /NOTES are measurements/,
    /lyric_recover FIRST/,
  ])
    assert.match(client.getInstructions(), phrase);
  assert.doesNotMatch(client.getInstructions(), /HOMEOTELEUTON|MODAL_RHYME|banned pair/i);
  const recipe = data(await call(client, 'start_recipe', { traditions: ['delta_blues'] }));
  const lyrics = data(await call(client, 'begin_lyrics', {}));
  const wrong = await call(client, 'render_recipe', { session_id: lyrics.session_id });
  assert.equal(wrong.isError, true);
  const wrongLyrics = await call(client, 'lyric_sweep', {
    session_id: recipe.session_id,
    seed_from: 31,
    count: 1,
    lines: 12,
  });
  assert.equal(wrongLyrics.isError, true);
  await client.close();
  client = await connect(t, null, sessions);
  for (const session of [recipe, lyrics]) {
    const saved = data(await call(client, 'get_operation', { operation_id: session.operation_id }));
    assert.equal(saved.session_id, session.session_id);
  }
  const rendered = data(
    await call(client, 'render_recipe', { session_id: recipe.session_id, format: 'prose' })
  );
  assert.equal(
    value(rendered).recipe,
    renderRecipe({
      workspace: startRecipe({ traditions: ['delta_blues'] }).workspace,
      format: 'prose',
    }).recipe
  );
  const scoped = await connect(t, 'recipe', sessions);
  assert.equal(
    (await call(scoped, 'get_operation', { operation_id: lyrics.operation_id })).isError,
    true
  );
});

// A host shows the first 4,096 characters of the session guide and truncates the rest, so
// what a new song needs has to sit whole inside them (P5, Don 6343884435; Jony 6347183132).
// Each fix pins its own phrases, so one can ship without the other.
const GUIDE_WINDOW = 4096;
async function guideOf(t, build) {
  const server = await build();
  const [a, b] = InMemoryTransport.createLinkedPair();
  const client = new Client({ name: 'guide-window-test', version: '1' }, { capabilities: {} });
  await server.connect(a);
  await client.connect(b);
  t.after(async () => {
    await client.close();
    await server.close();
  });
  return { text: client.getInstructions() ?? '', info: client.getServerVersion() };
}
const assertInWindow = (text, phrase, where) => {
  const at = text.indexOf(phrase);
  assert.ok(at >= 0, `${where}: missing ${JSON.stringify(phrase)}`);
  assert.ok(
    at + phrase.length <= GUIDE_WINDOW,
    `${where}: ${JSON.stringify(phrase)} ends at ${at + phrase.length}, past ${GUIDE_WINDOW}`
  );
};
const sessionSurfaces = (sessions) => ({
  '/mcp': () => buildWorkflowServer({ sessions, compatibility: true }),
  '/mcp/chatgpt': () => buildWorkflowServer({ sessions }),
  '/mcp/chatgpt/lyrics': () => buildWorkflowServer({ domain: 'lyrics', sessions }),
});

test("F4: a new song's order, its length and how to continue sit inside the guide window", async (t) => {
  const sessions = new WorkflowSessions({ store: new JobStore() });
  for (const [where, build] of Object.entries(sessionSurfaces(sessions))) {
    const { text } = await guideOf(t, build);
    for (const phrase of [
      "begin_lyrics phase 'create' is for a new song",
      "After each result, send the call the receipt's `outcome` names (it comes first), else the result's own `outcome`, with the draft or answer that call asks for; when neither names a call, do what the refusal's NEXT sentence says. Keep going until lyric_revise returns finished_clean, exit_code 0 and certified true.",
      'lyric_sweep, lyric_plan, lyric_screen, write every line, lyric_grade on that exact draft, lyric_revise',
      'A length is `lines`, a `lines` want or a draw of it.',
      'continue from the session_id in the completed receipt, even when the tool refused; a refusal without one names its own next step.',
      'holding the next session_id; an immediate refusal has none.',
    ])
      assertInWindow(text, phrase, where);
    // ...without pushing the recipe rule out where both families are served.
    if (where !== '/mcp/chatgpt/lyrics')
      assertInWindow(text, 'a card with no `changed` field is the stock default', where);
  }
});

// #671 B2: the routing sentence is replaced by the one fact a session
// enforces, that it refuses the other family's tools (SESSION_SCOPE).
test('F3: on the session connector, a session refuses the other family (SESSION_SCOPE)', async (t) => {
  const sessions = new WorkflowSessions({ store: new JobStore() });
  const surfaces = sessionSurfaces(sessions);
  for (const where of ['/mcp', '/mcp/chatgpt']) {
    const { text } = await guideOf(t, surfaces[where]);
    assertInWindow(
      text,
      "A session refuses the other family's tools (SESSION_SCOPE); keep each workflow's latest session_id separately.",
      where
    );
    assertInWindow(text, 'a card with no `changed` field is the stock default', where);
  }
  // Nowhere else: a later ruling for these surfaces has to change this test on purpose.
  const elsewhere = {
    '/mcp/chatgpt/lyrics': surfaces['/mcp/chatgpt/lyrics'],
    '/mcp/chatgpt/recipe': () => buildWorkflowServer({ domain: 'recipe', sessions }),
    '/mcp/lyrics (raw)': () =>
      buildServer({ task: { domain: 'lyrics', format: 'rich', maxChars: 1000 } }),
    '/mcp/recipe (raw)': () =>
      buildServer({ task: { domain: 'recipe', format: 'rich', maxChars: 1000 } }),
    'stdio (untasked)': () => buildServer({}),
    'website kitchen': () => buildServer({ kitchen: true }),
  };
  for (const [where, build] of Object.entries(elsewhere))
    assert.doesNotMatch((await guideOf(t, build)).text, /write a song/i, where);
});

test('shared surface preserves raw consumers and carries text-only session capabilities', async (t) => {
  const { store } = storeFor(t);
  const sessions = new WorkflowSessions({ store });
  const server = await buildWorkflowServer({ sessions, compatibility: true });
  const [a, b] = InMemoryTransport.createLinkedPair();
  const client = new Client({ name: 'shared-client', version: '1' });
  await server.connect(a);
  await client.connect(b);
  t.after(async () => {
    await client.close();
    await server.close();
  });
  assert.equal((await client.listTools()).tools.length, 21);
  const initial = await call(client, 'start_recipe', { traditions: ['delta_blues'] });
  const raw = JSON.parse(initial.content[0].text);
  assert(raw.workspace);
  assert.equal(raw.session_id, initial.structuredContent.session_id);
  const edits = [{ action: 'set_preface', card: 'voice', preface: 'worn' }];
  const legacy = JSON.parse(
    (await call(client, 'edit_recipe', { workspace: raw.workspace, edits })).content[0].text
  );
  const saved = await call(client, 'edit_recipe', { session_id: raw.session_id, edits });
  // The tool's own output leads, unchanged and escaped once; the receipt is the
  // last block. (This used to be one envelope with the recipe JSON-escaped
  // inside tool_result, which no host could reproduce character for character.)
  assert.equal(JSON.parse(saved.content[0].text).recipe, legacy.recipe);
  assert.equal(saved.content[0].text, saved.structuredContent.tool_result.content[0].text);
  const envelope = JSON.parse(saved.content.at(-1).text);
  assert.equal(envelope.session_id, saved.structuredContent.session_id);
  assert.equal(envelope.tool_result, undefined);
  assert.equal(value(saved.structuredContent).recipe, legacy.recipe);
  assert(!saved.isError);
  const mixed = await call(client, 'edit_recipe', {
    session_id: envelope.session_id,
    workspace: legacy.workspace,
    edits,
  });
  assert(mixed.isError);
  const moved = data(
    await call(client, 'edit_recipe', {
      session_id: envelope.session_id,
      edits: [{ action: 'move_instrument', card: 'harmonica' }],
    })
  );
  const expected = editRecipe({
    workspace: legacy.workspace,
    edits: [{ action: 'move_instrument', card: 'harmonica' }],
  });
  const rendered = data(
    await call(client, 'render_recipe', { session_id: moved.session_id, format: 'compact' })
  );
  assert.equal(
    value(rendered).recipe,
    renderRecipe({ workspace: expected.workspace, format: 'compact' }).recipe
  );
  const retried = data(await call(client, 'edit_recipe', { session_id: raw.session_id, edits }));
  assert.equal(retried.operation_id, envelope.operation_id);
  const legacyLyrics = await call(client, 'lyric_types', { word_a: 'cat', word_b: 'hat' });
  assert(!legacyLyrics.isError, JSON.stringify(legacyLyrics));
  assert.equal(legacyLyrics.structuredContent, undefined);
  const missing = await call(client, 'render_recipe', {});
  assert(missing.isError);
});

// ── The session layer's own contract ────────────────────────────────────────

const lyricResult = (text, extra = {}) => ({
  content: [
    { type: 'text', text },
    { type: 'text', text: JSON.stringify({ exit_code: 0, ...extra }) },
  ],
});

test('one allowlisted lyric step per completion across retries and polls', async (t) => {
  const { seed } = DRAWN.lines;
  const [{ id }] = await automaticFormCandidates({ seed_from: seed });
  const log = t.mock.method(console, 'error', () => {});
  const sessions = new WorkflowSessions({
    store: storeFor(t).store,
    execute: async (session, name, input) => {
      if (input.catalog_form) throw new Error('PRIVATE_CODE: ' + input.catalog_form);
      return {
        session,
        result: lyricResult(LINES[0], {
          exit_code: 2,
          catalog_selection: { catalog_form: id },
          state: session,
          stderr: LINES[1],
        }),
      };
    },
  });
  const client = await connect(t, 'lyrics', sessions);
  const { session_id } = data(await call(client, 'begin_lyrics', {}));
  const args = { session_id, seed };
  const { operation_id } = data(await call(client, 'lyric_plan', args));
  await sessions.wait(operation_id);
  assert.equal(data(await call(client, 'lyric_plan', args)).operation_id, operation_id);
  for (let i = 0; i < 2; i++) await call(client, 'get_operation', { operation_id });
  const next = data(
    await call(client, 'lyric_plan', {
      session_id: operation_id,
      seed,
      catalog_form: session_id,
    })
  );
  await sessions.wait(next.operation_id);
  assert.deepEqual(
    log.mock.calls.map((c) => c.arguments),
    [
      [`[lyric_step] {"tool":"lyric_plan","exit_code":2,"catalog_form":"${id}"}`],
      ['[lyric_step] {"tool":"lyric_plan","refusal_code":"UNKNOWN"}'],
    ]
  );
});

test('tool refusals keep their code and abnormal harness exits have a separate label', async (t) => {
  const log = t.mock.method(console, 'error', () => {});
  const server = buildServer({ task: { domain: 'lyrics' } });
  const [a, b] = InMemoryTransport.createLinkedPair();
  const client = new Client({ name: 'step-test', version: '1' }, { capabilities: {} });
  await server.connect(a);
  await client.connect(b);
  t.after(async () => {
    await client.close();
    await server.close();
  });
  const { seed } = DRAWN.lines;
  const fixed = (await automaticFormCandidates({ seed_from: seed })).find((form) =>
    form.sections.every((section) => Number.isInteger(section.lines))
  );
  const lines = fixed.sections.reduce((total, section) => total + section.lines, 0);
  const refusal = await call(client, 'lyric_plan', { seed, lines, draw: ['lines'] });
  assert.match(refusal.content[0].text, /^Error: STATEMENT_CONFLICT:/);
  const exits = Object.keys(_verdictInternals.EXIT_MEANING).map(Number);
  for (const result of [
    refusal,
    ...exits.map((exit_code) => lyricResult(LINES[0], { exit_code })),
    ...[-1, 137].map((exit_code) => lyricResult(LINES[0], { exit_code })),
  ]) {
    const sessions = new WorkflowSessions({
      store: storeFor(t).store,
      execute: async (session) => ({ session, result }),
    });
    const { session_id } = sessions.open('lyrics');
    const { operation_id } = sessions.submit(session_id, 'lyrics', 'lyric_plan', { seed });
    await sessions.wait(operation_id);
  }
  assert.deepEqual(
    log.mock.calls.map((c) => c.arguments),
    [
      ['[lyric_step] {"tool":"lyric_plan","refusal_code":"STATEMENT_CONFLICT"}'],
      ...exits.map((code) => [`[lyric_step] {"tool":"lyric_plan","exit_code":${code}}`]),
      ['[lyric_step] {"tool":"lyric_plan","exit_code":"HARNESS_FAILURE"}'],
      ['[lyric_step] {"tool":"lyric_plan","exit_code":"HARNESS_FAILURE"}'],
    ]
  );
});

test('a completed operation leads with the tool’s own blocks; reading a refused call is not an error', async (t) => {
  const song = '[VERSE — 1 line]\nA line with "quotes" and a \\ backslash';
  const sessions = new WorkflowSessions({
    store: storeFor(t).store,
    execute: async (session, name) => {
      if (name === 'lyric_screen') throw new Error('CREATION_ORDER: refused for this test.');
      return { session, result: lyricResult(song) };
    },
  });
  const client = await connect(t, 'lyrics', sessions);
  const begun = data(await call(client, 'begin_lyrics', {}));
  const queued = await call(client, 'lyric_plan', { session_id: begun.session_id, seed: 1 });
  // A submission carries only its receipt.
  assert.equal(queued.content.length, 1);
  assert.equal(JSON.parse(queued.content[0].text).status, 'pending');
  await sessions.wait(data(queued).operation_id);
  const done = await call(client, 'get_operation', { operation_id: data(queued).operation_id });
  // The deliverable is the first block, exactly as the tool wrote it — not a
  // JSON-escaped string inside an envelope.
  assert.equal(done.content[0].text, song);
  assert.equal(done.content[1].text, '{"exit_code":0}');
  const tail = JSON.parse(done.content[2].text);
  assert.equal(done.content.length, 3);
  assert.equal(tail.status, 'completed');
  assert.equal(tail.session_id, data(done).session_id);
  assert.equal(tail.tool_result, undefined);
  assert.deepEqual(data(done).tool_result.content, done.content.slice(0, 2));
  // A refused tool call is a successful read of a failed operation.
  const refused = data(
    await call(client, 'lyric_screen', { session_id: tail.session_id, words: ['a', 'b'] })
  );
  await sessions.wait(refused.operation_id);
  const read = await call(client, 'get_operation', { operation_id: refused.operation_id });
  assert.equal(read.isError, undefined);
  assert.equal(data(read).tool_error, true);
  assert.match(read.content[0].text, /CREATION_ORDER/);
  // Its session is the one from before the refused call, and it continues.
  assert.equal(data(read).session_id, refused.operation_id);
});

test('a failed recipe call reports its error, and a failed start opens nothing to continue', async (t) => {
  const sessions = new WorkflowSessions({ store: storeFor(t).store });
  const client = await connect(t, 'recipe', sessions);
  const failed = await call(client, 'start_recipe', { traditions: ['no_such_tradition'] });
  assert.equal(failed.isError, true);
  assert.equal(failed.structuredContent.session_id, undefined);
  assert.equal(failed.structuredContent.status, 'completed');
  const started = data(await call(client, 'start_recipe', { traditions: ['delta_blues'] }));
  const bad = await call(client, 'edit_recipe', {
    session_id: started.session_id,
    edits: [{ action: 'set_preface', card: 'voice', preface: 'no_such_preface' }],
  });
  assert.equal(bad.isError, true);
  // The refused edit left the workspace as it was, and its session_id continues it.
  const after = data(
    await call(client, 'render_recipe', { session_id: bad.structuredContent.session_id })
  );
  assert.equal(value(after).recipe, startRecipe({ traditions: ['delta_blues'] }).recipe);
});

test('an omitted recipe format means rich on every call, not the last format used', async (t) => {
  const client = await connect(t, 'recipe', new WorkflowSessions({ store: storeFor(t).store }));
  const traditions = ['delta_blues'];
  const workspace = startRecipe({ traditions }).workspace;
  const tags = data(await call(client, 'start_recipe', { traditions, format: 'tags' }));
  assert.equal(value(tags).recipe, renderRecipe({ workspace, format: 'tags' }).recipe);
  const plain = data(await call(client, 'render_recipe', { session_id: tags.session_id }));
  assert.equal(value(plain).recipe, renderRecipe({ workspace, format: 'rich' }).recipe);
  const compact = data(
    await call(client, 'render_recipe', { session_id: plain.session_id, format: 'compact' })
  );
  assert.equal(value(compact).recipe, renderRecipe({ workspace, format: 'compact' }).recipe);
  const edits = [{ action: 'set_preface', card: 'voice', preface: 'worn' }];
  const edited = data(await call(client, 'edit_recipe', { session_id: compact.session_id, edits }));
  assert.equal(value(edited).recipe, editRecipe({ workspace, edits }).recipe);
});

test('an uncertain revision blocks only its own replay; free work and a new run go on', async (t) => {
  const sessions = new WorkflowSessions({
    store: storeFor(t).store,
    execute: async (session, name, args) =>
      name === 'lyric_revise' && !args.new_run
        ? { session: { ...session, uncertain: true }, result: lyricResult('stopped') }
        : { session, result: lyricResult(name) },
  });
  const opened = sessions.open('lyrics');
  const first = sessions.submit(opened.session_id, 'lyrics', 'lyric_revise', { seed: 31 });
  await sessions.wait(first.operation_id);
  const read = sessions.status(first.operation_id, 'lyrics');
  assert.equal(read.uncertain_proposal, true);
  assert.equal(read.session_id, first.operation_id);
  assert.throws(
    () => sessions.submit(first.operation_id, 'lyrics', 'lyric_revise', { answer: 'x' }),
    // REPINNED 2026-11-30: ~~with it and~~ "with that draft and". "It" could be
    // read as the id the sentence has just named.
    /CONTINUATION_UNCERTAIN: .*grade the draft you keep with lyric_grade, then call lyric_revise with that draft and new_run: true/
  );
  const free = sessions.submit(first.operation_id, 'lyrics', 'lyric_sweep', { seed_from: 1 });
  await sessions.wait(free.operation_id);
  assert.equal(sessions.status(free.operation_id, 'lyrics').status, 'completed');
  // Nothing of the uncertain run was carried into the free step.
  assert.equal(sessions.status(free.operation_id, 'lyrics').uncertain_proposal, false);
  const fresh = sessions.submit(free.operation_id, 'lyrics', 'lyric_revise', {
    new_run: true,
    draft: ['x'],
  });
  await sessions.wait(fresh.operation_id);
  assert.equal(sessions.status(fresh.operation_id, 'lyrics').status, 'completed');
  // With no suspended run, an answer has nothing to fold into.
  assert.throws(
    () => sessions.submit(fresh.operation_id, 'lyrics', 'lyric_revise', { answer: 'x' }),
    /NO_PENDING_QUESTION: .*lyric_grade/
  );
});

test('an interrupted operation that cannot resume still leaves a legal next step', async (t) => {
  let calls = 0;
  const sessions = new WorkflowSessions({
    store: storeFor(t).store,
    execute: async (session, name) => {
      if (name === 'lyric_revise' && ++calls === 1) throw new Error('connection lost');
      return { session, result: lyricResult(name) };
    },
  });
  const opened = sessions.open('lyrics');
  const lost = sessions.submit(opened.session_id, 'lyrics', 'lyric_revise', { seed: 31 });
  await sessions.wait(lost.operation_id);
  const read = sessions.status(lost.operation_id, 'lyrics');
  assert.equal(read.status, 'interrupted');
  assert.equal(read.resumable, false);
  // Resuming is refused, and the refusal names what works.
  assert.throws(
    () => sessions.resume(lost.operation_id, 'lyrics'),
    /CONTINUATION_UNCERTAIN: .*accepted_draft.*recover_only: true.*pass this id as the session_id/
  );
  // …and what it names does work: the id continues with new work.
  assert.equal(read.session_id, lost.operation_id);
  const graded = sessions.submit(lost.operation_id, 'lyrics', 'lyric_grade', { seed: 31 });
  await sessions.wait(graded.operation_id);
  assert.equal(sessions.status(graded.operation_id, 'lyrics').status, 'completed');
  const again = sessions.submit(graded.operation_id, 'lyrics', 'lyric_revise', { new_run: true });
  await sessions.wait(again.operation_id);
  assert.equal(sessions.status(again.operation_id, 'lyrics').status, 'completed');
});

function seededRecord(store, domain, change) {
  const session = new WorkflowSessions({ store }).fresh(domain);
  change(session);
  const id = randomBytes(32).toString('hex');
  store.begin(id, { request_id: id, integration: 'chatgpt-v1', action: 'open' }, {}, { session });
  store.complete(id, 200, { session, result: { content: [] } });
  return id;
}

test('a changed scorer refuses old lyric sessions with an export, and never blocks a recipe', async (t) => {
  const { store } = storeFor(t);
  const workspace = startRecipe({ traditions: ['delta_blues'] }).workspace;
  const recipeId = seededRecord(store, 'recipe', (session) => {
    session.semantic_identity = 'f'.repeat(64);
    session.workspace = workspace;
  });
  const lyricId = seededRecord(store, 'lyrics', (session) => {
    session.semantic_identity = 'f'.repeat(64);
  });
  const sessions = new WorkflowSessions({ store });
  const edits = [{ action: 'set_preface', card: 'voice', preface: 'worn' }];
  const edited = sessions.submit(recipeId, 'recipe', 'edit_recipe', { edits });
  await sessions.wait(edited.operation_id);
  assert.equal(
    value(sessions.status(edited.operation_id, 'recipe')).recipe,
    editRecipe({ workspace, edits }).recipe
  );
  assert.throws(
    () => sessions.submit(lyricId, 'lyrics', 'lyric_sweep', { seed_from: 1 }),
    /CONTINUATION_MIGRATION_REQUIRED: .*recover_only: true.*begin_lyrics/
  );
});

// THE SESSION'S STOP IN PLAIN WORDS (the owner's ruling of 29 Nov 2026: the
// run still stops, and the message says in plain English what happened, that
// the lines are kept, how to read them and how to start the check again). How
// to start the check again depends on what the session was opened for, so the
// last sentence is chosen by its phase: a new song is planned again and its
// lines graded against that plan, and supplied lyrics are checked as supplied
// lyrics. Each sentence is pinned whole, so a reword is a decision. The checks
// after each pin are guards: every call the sentence names is admitted.
test('a session an engine change stopped says so in plain words and names calls that work', async (t) => {
  const { store } = storeFor(t);
  const STOPPED =
    "CONTINUATION_MIGRATION_REQUIRED: The lyric engine changed after this session was recorded, so the session cannot continue. What it recorded was judged by the earlier engine and is not carried into this one, but nothing it holds is lost. Call lyric_revise with this session_id and recover_only: true: it returns the lines and answers of the session's revision, or says that no revision has run.";
  const CREATE = `${STOPPED} Then call begin_lyrics for a new session, plan the song again there with lines set to the number of lines you keep (lyric_sweep, lyric_plan, lyric_screen), and check the lines against that plan with lyric_grade.`;
  const EDIT = `${STOPPED} Then call begin_lyrics with phase edit for a new session, and check the lines there with lyric_recover and lyric_check.`;
  const kept = [LINES[2], LINES[3]];
  const journal = {
    version: 1,
    input_draft: [LINES[4], LINES[5]],
    accepted_lines: kept,
    answered: { propose: [], propose_group: [] },
  };
  const held = JSON.stringify({
    ...JSON.parse(encodeState(journal)),
    semantic_identity: 'f'.repeat(64),
  });
  const stopped = (phase, recovery) =>
    seededRecord(store, 'lyrics', (session) => {
      session.semantic_identity = 'f'.repeat(64);
      session.task.phase = phase;
      session.native.task.phase = phase;
      if (recovery) session.recovery = recovery;
    });
  let executions = 0;
  const ran = [];
  const sessions = new WorkflowSessions({
    store,
    execute: async (session, name, args) => {
      executions++;
      ran.push([name, args]);
      return {
        session,
        result:
          name === 'lyric_sweep' ? completeEmptySweep(session.native.task, args) : { content: [] },
      };
    },
  });
  const refusedWith = (id, tool, args, message) => {
    const before = JSON.stringify(store.get(id));
    assert.throws(() => sessions.submit(id, 'lyrics', tool, args), { message });
    assert.equal(JSON.stringify(store.get(id)), before, 'the stopped session is left as it was');
  };
  // A new song whose revision had returned: every call stops, the lines read back.
  const song = stopped('create', held);
  refusedWith(song, 'lyric_revise', { answer: LINES[6] }, CREATE);
  refusedWith(song, 'lyric_grade', { seed: 1, draft: kept }, CREATE);
  const exported = JSON.parse(sessions.recover(song, 'lyrics').content[0].text);
  assert.deepEqual(exported.final_draft, kept);
  assert.deepEqual(exported.journal, journal);
  // A session stopped before any revision: the same sentence, and the call it
  // names says that no revision has run.
  const early = stopped('create', null);
  refusedWith(early, 'lyric_sweep', { seed_from: 1, count: 1 }, CREATE);
  assert.throws(
    () => sessions.recover(early, 'lyrics'),
    /NOTHING_TO_RECOVER: This session holds no revision journal yet: no lyric_revise has returned in it\./
  );
  // Lyrics the person supplied.
  const pasted = stopped('edit', held);
  refusedWith(pasted, 'lyric_revise', { answer: LINES[6] }, EDIT);
  assert.deepEqual(
    JSON.parse(sessions.recover(pasted, 'lyrics').content[0].text).final_draft,
    kept
  );
  assert.equal(executions, 0, 'nothing ran in a stopped session');
  // The way on, as each sentence names it: a new session takes the first call.
  // The new song is planned at the length of the lines kept, as its sentence
  // says: a sweep left to draw its own length plans a song lyric_grade would
  // refuse those lines for, by their count.
  const again = sessions.open('lyrics');
  const swept = sessions.submit(again.session_id, 'lyrics', 'lyric_sweep', {
    seed_from: 1,
    count: 1,
    lines: kept.length,
  });
  await sessions.wait(swept.operation_id);
  assert.equal(ran[0][0], 'lyric_sweep');
  assert.equal(ran[0][1].lines, kept.length, 'the sweep ran at the kept length');
  const supplied = sessions.open('lyrics', { phase: 'edit' });
  const read = sessions.submit(supplied.session_id, 'lyrics', 'lyric_recover', {
    draft_text: kept.join('\n'),
  });
  await sessions.wait(read.operation_id);
  assert.equal(executions, 2, 'each new session ran the call its sentence names first');
});

// ONE OPERATION'S SAVED PROGRESS, NOT THE SESSION. The session here is the
// running engine's, and the progress its interrupted revision saved is not. So
// only that operation stops, and the sentence is about the operation: it does
// not say the session cannot continue, because the session can. The sentence is
// pinned whole for each kind of session, and each call it names is made. The
// session holds a suspended run when the operation is cut, so "nothing of it is
// replayed" is checked on a session that had something to replay: the work
// that follows starts with no run carried.
test('saved progress another engine wrote stops the resume, not the session', async (t) => {
  const STOPPED =
    "CONTINUATION_MIGRATION_REQUIRED: This operation's saved progress was not written by the lyric engine that is running now, so it cannot resume and nothing of it is replayed. Nothing it holds is lost: its accepted lines are in get_operation's accepted_draft, and lyric_revise with this id as session_id and recover_only: true returns its lines and answers. To go on, pass this id as the session_id:";
  const CREATE = `${STOPPED} grade the draft you keep with lyric_grade, then call lyric_revise with that draft and new_run: true, using the session_id the grade's receipt returns.`;
  const EDIT = `${STOPPED} call lyric_revise with the draft you keep, its mandate and new_run: true.`;
  const saved = checkpoint({ connector_semantic_identity: '0'.repeat(64) });
  const suspended = { seed: 31, args: { seed: 31, draft: ['original'], state: 'a suspended run' } };
  for (const [phase, sentence] of [
    ['create', CREATE],
    ['edit', EDIT],
  ]) {
    const ran = [];
    const sessions = new WorkflowSessions({
      store: storeFor(t).store,
      execute: async (session, name) => {
        ran.push(name);
        // 1: a revision that returns a question, so the session holds a run.
        if (ran.length === 1)
          return {
            session: { ...session, native: { ...session.native, continuation: suspended } },
            result: lyricResult('a question'),
          };
        // 2: the answer's operation saves progress and is cut.
        if (ran.length === 2) {
          assert.deepEqual(session.native.continuation, suspended);
          requestContext().onCheckpoint(saved);
          throw new Error('lost result');
        }
        assert.equal(session.native.continuation, null, 'no run is carried into new work');
        return { session, result: lyricResult(name) };
      },
    });
    const opened = sessions.open('lyrics', { phase });
    const asked = sessions.submit(opened.session_id, 'lyrics', 'lyric_revise', { seed: 31 });
    await sessions.wait(asked.operation_id);
    const lost = sessions.submit(asked.operation_id, 'lyrics', 'lyric_revise', {
      answer: LINES[6],
    });
    await sessions.wait(lost.operation_id);
    const read = sessions.status(lost.operation_id, 'lyrics');
    assert.equal(read.status, 'interrupted');
    assert.equal(read.resumable, false);
    assert.throws(() => sessions.resume(lost.operation_id, 'lyrics'), { message: sentence });
    assert.equal(ran.length, 2, 'the refused resume ran nothing');
    // What the sentence names: the accepted lines, the export, and the way on.
    assert.deepEqual(read.accepted_draft, ['accepted']);
    const exported = JSON.parse(sessions.recover(lost.operation_id, 'lyrics').content[0].text);
    assert.deepEqual(exported.final_draft, ['accepted']);
    assert.deepEqual(exported.journal.answered, saved.answered);
    assert.equal(read.session_id, lost.operation_id);
    let from = lost.operation_id;
    if (phase === 'create') {
      const graded = sessions.submit(from, 'lyrics', 'lyric_grade', { seed: 31 });
      await sessions.wait(graded.operation_id);
      assert.equal(sessions.status(graded.operation_id, 'lyrics').status, 'completed');
      // "using the session_id the grade's receipt returns": the id the grade
      // was sent with has advanced, and is refused.
      assert.equal(sessions.status(graded.operation_id, 'lyrics').session_id, graded.operation_id);
      assert.throws(
        () =>
          sessions.submit(from, 'lyrics', 'lyric_revise', { new_run: true, draft: ['accepted'] }),
        /STALE_SESSION: /
      );
      from = graded.operation_id;
    }
    const again = sessions.submit(from, 'lyrics', 'lyric_revise', {
      new_run: true,
      draft: ['accepted'],
    });
    await sessions.wait(again.operation_id);
    assert.equal(sessions.status(again.operation_id, 'lyrics').status, 'completed');
    assert.deepEqual(
      ran,
      phase === 'create'
        ? ['lyric_revise', 'lyric_revise', 'lyric_grade', 'lyric_revise']
        : ['lyric_revise', 'lyric_revise', 'lyric_revise']
    );
  }
});

test('retired and unknown ids read as such and name the next step', async (t) => {
  const store = new JobStore(storeFor(t).directory, { maxPayloadRecords: 2 });
  const sessions = new WorkflowSessions({ store });
  const first = sessions.open('recipe');
  sessions.open('recipe');
  sessions.open('recipe');
  const client = await connect(t, 'recipe', sessions);
  const read = data(await call(client, 'get_operation', { operation_id: first.session_id }));
  assert.equal(read.status, 'retired');
  assert.equal(read.session_id, undefined);
  assert.match(read.note, /start_recipe/);
  assert.throws(
    () => sessions.submit(first.session_id, 'recipe', 'render_recipe', {}),
    /SESSION_RETIRED: .*start_recipe/
  );
  const unknown = await call(client, 'render_recipe', { session_id: 'a'.repeat(64) });
  assert.equal(unknown.isError, true);
  assert.match(unknown.content[0].text, /SESSION_UNAVAILABLE: .*start_recipe/);
  assert.doesNotMatch(unknown.content[0].text, /uncertain/);
});

test('session store limits keep a live session through connector-scale traffic', async () => {
  // Sized for connector sessions, not /chat's 128 large receipts: a burst of
  // other callers' recipes no longer retires a session a caller is still using.
  const store = new JobStore(null, SESSION_STORE_LIMITS);
  const sessions = new WorkflowSessions({
    store,
    execute: async (session) => ({ session, result: { content: [{ type: 'text', text: '{}' }] } }),
  });
  const mine = sessions.submit(null, 'recipe', 'start_recipe', { traditions: ['x'] });
  await sessions.wait(mine.operation_id);
  for (let i = 0; i < 300; i++) {
    const other = sessions.submit(null, 'recipe', 'start_recipe', { traditions: ['x'] });
    await sessions.wait(other.operation_id);
  }
  assert.equal(sessions.status(mine.operation_id, 'recipe').status, 'completed');
});

test('recipe calls still answer when the session store refuses, and say they were not saved', async (t) => {
  const { store } = storeFor(t);
  const sessions = new WorkflowSessions({ store });
  const alias = await connect(t, 'recipe', sessions);
  const shared = await connectShared(t, sessions);
  const traditions = ['delta_blues'];
  const workspace = startRecipe({ traditions }).workspace;
  const started = data(await call(alias, 'start_recipe', { traditions }));
  store.failure = 'disk unavailable';
  const edits = [{ action: 'set_preface', card: 'voice', preface: 'worn' }];
  const edited = await call(alias, 'edit_recipe', { session_id: started.session_id, edits });
  assert(!edited.isError, JSON.stringify(edited));
  assert.equal(edited.structuredContent.status, 'unsaved');
  assert.equal(edited.structuredContent.session_id, undefined);
  assert.equal(JSON.parse(edited.content[0].text).recipe, editRecipe({ workspace, edits }).recipe);
  assert.match(JSON.parse(edited.content.at(-1).text).note, /^NOT SAVED: .*disk unavailable/);
  assert.doesNotMatch(edited.structuredContent.note, /Do not resubmit|Tell the person/);
  assert.match(edited.structuredContent.note, /Retry this call later/);
  // The caller-managed surface hands back the workspace so work can go on.
  const fresh = await call(shared, 'start_recipe', { traditions });
  assert.equal(fresh.structuredContent.status, 'unsaved');
  const unsavedStart = JSON.parse(fresh.content[0].text);
  assert.equal(unsavedStart.workspace.cards.length, workspace.cards.length);
  assert.equal(unsavedStart.recipe, startRecipe({ traditions }).recipe);
  assert.match(JSON.parse(fresh.content.at(-1).text).note, /pass the `workspace`/);
  // Lookups never touch the store; lyric sessions do need it, and say so.
  assert(!(await call(alias, 'search_catalog', { query: 'banjo' })).isError);
  const lyrics = await connect(t, 'lyrics', sessions);
  const begun = await call(lyrics, 'begin_lyrics', {});
  assert.equal(begun.isError, true);
  assert.match(begun.content[0].text, /persistence unavailable/);
});

test('the lyric queue limit does not hold back recipe calls', async (t) => {
  let release;
  const gate = new Promise((resolve) => {
    release = resolve;
  });
  const sessions = new WorkflowSessions({
    store: storeFor(t).store,
    maxActive: 1,
    execute: async (session, name, args) => {
      if (name.startsWith('lyric_')) await gate;
      const result =
        name === 'lyric_sweep'
          ? completeEmptySweep(session.native.task, args)
          : { content: [{ type: 'text', text: '{}' }] };
      return { session, result };
    },
  });
  const lyrics = sessions.open('lyrics');
  const busy = sessions.submit(lyrics.session_id, 'lyrics', 'lyric_sweep', { seed_from: 1 });
  const recipe = sessions.submit(null, 'recipe', 'start_recipe', { traditions: ['x'] });
  await sessions.wait(recipe.operation_id);
  assert.equal(sessions.status(recipe.operation_id, 'recipe').status, 'completed');
  const other = sessions.open('lyrics');
  assert.throws(
    () => sessions.submit(other.session_id, 'lyrics', 'lyric_sweep', { seed_from: 2 }),
    /SESSION_CAPACITY: .*Retry this same call/
  );
  release();
  await sessions.wait(busy.operation_id);
});

test('sessions an earlier release saved in the shared store stay readable and continuable', async (t) => {
  const legacy = storeFor(t).store;
  const old = new WorkflowSessions({ store: legacy });
  const traditions = ['delta_blues'];
  const started = old.submit(null, 'recipe', 'start_recipe', { traditions });
  await old.wait(started.operation_id);
  const { store } = storeFor(t);
  const sessions = new WorkflowSessions({ store, legacyStore: legacy });
  assert.equal(sessions.status(started.operation_id, 'recipe').status, 'completed');
  const edits = [{ action: 'set_preface', card: 'voice', preface: 'worn' }];
  const edited = sessions.submit(started.operation_id, 'recipe', 'edit_recipe', { edits });
  await sessions.wait(edited.operation_id);
  assert.equal(
    value(sessions.status(edited.operation_id, 'recipe')).recipe,
    editRecipe({ workspace: startRecipe({ traditions }).workspace, edits }).recipe
  );
  // The parent now lives in the new store with its single successor recorded.
  assert.equal(store.get(started.operation_id).successor_id, edited.operation_id);
  assert.equal(
    sessions.submit(started.operation_id, 'recipe', 'edit_recipe', { edits }).operation_id,
    edited.operation_id
  );
});

test('each surface describes its own session mechanics, and only where they apply', async (t) => {
  const sessions = new WorkflowSessions({ store: new JobStore() });
  const alias = (await (await connect(t, null, sessions)).listTools()).tools;
  const shared = (await (await connectShared(t, sessions)).listTools()).tools;
  const find = (tools, name) => tools.find((x) => x.name === name);
  const prefix = (tool) => tool.description.slice(0, tool.description.indexOf('. ', 300));
  for (const tools of [alias, shared]) {
    // Run state is named only on the tool that has it.
    assert.match(
      find(tools, 'lyric_revise').description,
      /carries the run, its state, run_id, run_revision/
    );
    assert.doesNotMatch(prefix(find(tools, 'lyric_grade')), /run_id|run_revision/);
    // The phase is chosen by this argument, and the text says so.
    assert.match(
      find(tools, 'begin_lyrics').description,
      /Phase 'edit' is for lyrics the user supplied: it skips those receipts and refuses lyric_sweep, lyric_plan/
    );
    assert.match(find(tools, 'get_operation').description, /tool_error: true/);
    assert.ok(
      find(tools, 'get_operation').description.includes(
        "completed: the content leads with the tool's own result blocks, private state withheld, and ends with the receipt. For a new song, send the call the receipt's `outcome` names (it comes first), else the verdict's `outcome`, with the latest session_id and the draft or answer that call asks for; when neither names a call, do what the refusal's NEXT sentence says. Poll each operation. Show a new song only after lyric_revise returns finished_clean, exit_code 0 and certified true. Copy that first block exactly. Outside a new song, present the deliverable from the result blocks exactly."
      )
    );
  }
  // A caller-managed mode exists only on the compatibility surface.
  assert.doesNotMatch(find(alias, 'edit_recipe').description, /Without session_id/);
  assert.match(find(shared, 'edit_recipe').description, /Without session_id, pass `workspace`/);
  assert.match(find(shared, 'lyric_grade').description, /no creation order is enforced/);
  for (const key of ['state', 'run_id', 'run_revision', 'checkpoint']) {
    assert.equal(find(alias, 'lyric_revise').inputSchema.properties[key], undefined);
    assert.match(
      find(shared, 'lyric_revise').inputSchema.properties[key].description,
      /^CALLER-MANAGED STATE — only without session_id/
    );
  }
  assert.match(
    find(shared, 'lyric_revise').inputSchema.properties.recover_only.description,
    /^With session_id: [^]* Without session_id: true exports/
  );
  // F6 (Don 6345028074 section 3): the product name sits in the two entry tools' text and in
  // the session server's display title, and NOT in the raw server's identity, where even a
  // title makes the maintained client refuse to connect (client.js, surface_contract.js).
  for (const tools of [alias, shared]) {
    assert.match(find(tools, 'begin_lyrics').description, /^Open a private Codex Musica lyrics/);
    assert.match(find(tools, 'start_recipe').description, /SESSION: opens a Codex Musica recipe/);
  }
  for (const build of [
    ...Object.values(sessionSurfaces(sessions)),
    () => buildWorkflowServer({ domain: 'recipe', sessions }),
  ])
    assert.equal((await guideOf(t, build)).info.title, 'Codex Musica');
  for (const build of [() => buildServer({}), () => buildServer({ task: { domain: 'lyrics' } })])
    assert.equal((await guideOf(t, build)).info.title, undefined);
});

// P8 (#519, Don 6349649672; Jony 6349672118; 3PO 6349681842). A receipt retired
// for space keeps its successor_id; the call that advanced it, repeated, reaches
// that live successor, one hop and no further. Retired here by hand, exactly as
// reclaim() writes a tombstone.
const retire = (store, id) =>
  store.write(
    {
      ...store.get(id),
      state: 'retired',
      intent: null,
      checkpoint: null,
      progress: null,
      proposer_usage: null,
      response: null,
      interruption: 'receipt_payload_retired',
      retired_at: Date.now(),
    },
    { reclaim: false }
  );

test('P8: a retry on a retired parent reaches its live successor, one hop, failing closed', async () => {
  const store = new JobStore();
  const sessions = new WorkflowSessions({
    store,
    execute: async (session) => ({ session, result: { content: [{ type: 'text', text: 'ok' }] } }),
  });
  const opened = sessions.open('lyrics');
  const args = { draft: ['one line'] };
  const first = sessions.submit(opened.session_id, 'lyrics', 'lyric_check', args);
  await sessions.wait(first.operation_id);
  retire(store, opened.session_id);
  assert.throws(() => sessions.record(opened.session_id, 'lyrics'), /SESSION_RETIRED/);
  // The identical call is the operation it already started; nothing new runs.
  const again = sessions.submit(opened.session_id, 'lyrics', 'lyric_check', args);
  assert.equal(again.operation_id, first.operation_id);
  assert.equal(store.records.size, 2);
  // A different call is stale, and get_operation names the successor.
  assert.throws(
    () => sessions.submit(opened.session_id, 'lyrics', 'lyric_check', { draft: ['other'] }),
    /STALE_SESSION/
  );
  const shown = sessions.status(opened.session_id, 'lyrics');
  assert.equal(shown.status, 'retired');
  assert.equal(shown.successor_id, first.operation_id);
  // The domain is still checked on the successor.
  assert.throws(
    () => sessions.submit(opened.session_id, 'recipe', 'edit_recipe', { edits: [] }),
    /SESSION_SCOPE/
  );
  // Once the successor is retired too, the call fails closed.
  retire(store, first.operation_id);
  assert.throws(
    () => sessions.submit(opened.session_id, 'lyrics', 'lyric_check', args),
    /SESSION_RETIRED/
  );
});

test("P8: resume_operation on a retired parent returns that parent's own resume, and nothing else", async (t) => {
  const { store } = storeFor(t);
  let executions = 0;
  const sessions = new WorkflowSessions({
    store,
    execute: async (session) => {
      if (++executions === 1) {
        requestContext().onCheckpoint(checkpoint());
        throw new Error('lost result');
      }
      return { session, result: { content: [{ type: 'text', text: 'resumed' }] } };
    },
  });
  const opened = sessions.open('lyrics');
  const q = sessions.submit(opened.session_id, 'lyrics', 'lyric_revise', { seed: 31 });
  await sessions.wait(q.operation_id);
  assert.equal(sessions.status(q.operation_id, 'lyrics').resumable, true);
  const resumed = sessions.resume(q.operation_id, 'lyrics');
  await sessions.wait(resumed.operation_id);
  retire(store, q.operation_id);
  assert.equal(sessions.resume(q.operation_id, 'lyrics').operation_id, resumed.operation_id);
  assert.equal(executions, 2);
  retire(store, resumed.operation_id);
  assert.throws(() => sessions.resume(q.operation_id, 'lyrics'), /SESSION_RETIRED/);
  // A parent whose successor is not its resume refuses resume as stale.
  const other = sessions.open('lyrics');
  const next = sessions.submit(other.session_id, 'lyrics', 'lyric_check', { draft: ['x'] });
  await sessions.wait(next.operation_id);
  retire(store, other.session_id);
  assert.throws(() => sessions.resume(other.session_id, 'lyrics'), /STALE_SESSION/);
});

test('P8: with 16 lyric slots on the real 64 MiB store, a call that cannot fit retires nothing', async () => {
  const store = new JobStore(null, { ...SESSION_STORE_LIMITS });
  const releases = [];
  const sessions = new WorkflowSessions({
    store,
    maxActive: 16,
    execute: async (session, tool) => {
      if (tool === 'lyric_check') await new Promise((resolve) => releases.push(resolve));
      return {
        session: { ...session, workspace: session.workspace ?? { cards: [] } },
        result: { content: [{ type: 'text', text: 'x'.repeat(32 * 1024) }] },
      };
    },
  });
  for (let i = 0; i < 20; i++) {
    const r = sessions.submit(null, 'recipe', 'start_recipe', { traditions: ['delta_blues'] });
    await sessions.wait(r.operation_id);
  }
  const running = [];
  for (let i = 0; i < 3; i++) {
    const s = sessions.open('lyrics');
    running.push(sessions.submit(s.session_id, 'lyrics', 'lyric_check', { draft: ['l'] }));
  }
  await new Promise((resolve) => setImmediate(resolve));
  const snapshot = () => [...store.records.values()].map((r) => [r.request_id, r.state]);
  const before = { records: snapshot(), bytes: store.bytes };
  const refused = (error) =>
    error.code === 'JOB_CAPACITY' &&
    error.status === 503 &&
    /^SESSION_STORE_FULL: /.test(error.message) &&
    // It says what the wait is on and how long (writer plan, stage 2): three
    // operations are running, so the wait is the pending poll interval.
    /3 operation\(s\) are running now.* retry this same call in 5 seconds/.test(error.message) &&
    error.receipt?.running === 3 &&
    error.receipt?.retry_after_seconds === 5 &&
    /nothing was queued and no saved session was retired/.test(error.message);
  assert.throws(() => sessions.open('lyrics'), refused);
  assert.throws(
    () => sessions.submit(null, 'recipe', 'start_recipe', { traditions: ['delta_blues'] }),
    refused
  );
  assert.deepEqual({ records: snapshot(), bytes: store.bytes }, before);
  assert.ok(sessions.storeRefused({ code: 'JOB_CAPACITY' }), 'recipes still answer NOT SAVED');
  // When the running work finishes, the same call is admitted.
  for (const release of releases) release();
  for (const op of running) await sessions.wait(op.operation_id);
  assert.equal(sessions.open('lyrics').status, 'completed');
});

test('a full store with nothing running names the time the same call is admitted', async (t) => {
  // The room is held by interrupted operations carrying accepted lines, which
  // are never retired for space. The refusal names when the oldest expires,
  // as text and as data, and the same call is admitted at that time.
  let clock = 1_000_000;
  const KB = 1024;
  const store = new JobStore(null, {
    maxBytes: 192 * KB,
    maxRecordBytes: 64 * KB,
    ttlMs: 60_000,
    now: () => clock,
  });
  const sessions = new WorkflowSessions({
    store,
    execute: async () => {
      requestContext().onCheckpoint(checkpoint({ accepted_lines: ['x'.repeat(40 * KB)] }));
      throw new Error('connection lost before the next checkpoint');
    },
  });
  const interrupted = [];
  for (let i = 0; i < 4; i++) {
    clock += 1000;
    const opened = sessions.open('lyrics');
    const op = sessions.submit(opened.session_id, 'lyrics', 'lyric_revise', {});
    await sessions.wait(op.operation_id);
    assert.equal(sessions.status(op.operation_id, 'lyrics').status, 'interrupted');
    interrupted.push(store.get(op.operation_id).updated_at);
  }
  clock += 1000;
  const due = Math.min(...interrupted) + 60_000;
  const client = await connect(t, null, sessions);
  const refused = await call(client, 'begin_lyrics', {});
  assert.equal(refused.isError, true);
  const text = refused.content[0].text;
  assert.match(text, /^SESSION_STORE_FULL: /);
  assert.ok(
    text.includes(`None is running: retry this same call after ${new Date(due).toISOString()}`),
    text
  );
  assert.doesNotMatch(text, /retry this same call in \d+ seconds/);
  assert.deepEqual(JSON.parse(refused.content[1].text), {
    retry_at: new Date(due).toISOString(),
    tool_error: true,
  });
  // One millisecond early it is still refused; at the named time it is admitted.
  clock = due - 1;
  assert.equal((await call(client, 'begin_lyrics', {})).isError, true);
  clock = due;
  const admitted = await call(client, 'begin_lyrics', {});
  assert.notEqual(admitted.isError, true, admitted.content[0].text);
});

async function followCleanOpening(client, sessions, outcome, old, phase) {
  assert.deepEqual(outcome, {
    kind: 'next_call',
    by: 'writer',
    call: { tool: 'begin_lyrics', args: { phase } },
  });
  const { tool, args } = outcome.call;
  const opened = data(await call(client, tool, args));
  assert.equal(opened.status, 'completed');
  assert.notEqual(opened.session_id, old.session_id);
  assert.equal(opened.session_id, opened.operation_id);
  const { session } = sessions.record(opened.session_id, 'lyrics');
  assert.equal(session.task.phase, phase);
  assert.equal(session.writer, 'interview');
  assert.equal(session.native.continuation, null);
  const again = data(await call(client, 'get_operation', { operation_id: old.operation_id }));
  assert.deepEqual(again, old);
}

test('served induced oversize refuses the successor before dispatch and preserves the original receipt', async (t) => {
  const { LYRIC_PHASES } = await import('./contract_version.js');
  for (const phase of LYRIC_PHASES)
    await t.test(phase, async (child) => {
      const { store } = storeFor(child);
      const execute = child.mock.fn(executeNative);
      const sessions = new WorkflowSessions({ store, execute });
      const client = await connect(child, 'lyrics', sessions);
      const opened = data(await call(client, 'begin_lyrics', { phase }));
      const { session_id } = opened;
      // Induce only the size boundary. Adding the successor link must cross the real cap.
      const parent = store.get(session_id);
      parent.build.padding = '';
      parent.build.padding = ' '.repeat(
        store.maxRecordBytes - Buffer.byteLength(JSON.stringify(parent))
      );
      store.write(parent);
      assert.equal(store.sizeOf(session_id), store.maxRecordBytes);
      const old = data(await call(client, 'get_operation', { operation_id: session_id }));
      const create = phase === 'create';
      const name = create ? 'lyric_sweep' : 'lyric_recover';
      const args = create ? { seed_from: sessions.drawSweepStart() } : { lines: PASTED };
      console.log(
        JSON.stringify({
          induced: 'oversize',
          phase,
          limit: store.maxRecordBytes,
          ...(create ? args : { draw: DRAWN.lines.seed, lines: PASTED }),
        })
      );
      const refused = await call(client, name, { session_id, ...args });
      assert.equal(refused.isError, true);
      assert.equal(refused.structuredContent, undefined);
      assert.equal(refused.content.length, 2);
      assert.match(refused.content[0].text, /^SESSION_RECORD_TOO_LARGE: .*program limit/);
      assert.ok(refused.content[0].text.includes(`begin_lyrics with phase ${phase}`));
      assert.doesNotMatch(refused.content[0].text, /smaller|retry/i);
      const { outcome, ...rest } = JSON.parse(refused.content[1].text);
      assert.deepEqual(rest, { tool_error: true });
      assert.deepEqual([...store.records.keys()], [session_id]);
      await followCleanOpening(client, sessions, outcome, old, phase);
      assert.deepEqual(store.get(session_id), parent);
      assert.equal(execute.mock.callCount(), 0);
    });
});

test('served induced loss of a completed native result names only a clean opening in the same phase', async (t) => {
  const { LYRIC_PHASES } = await import('./contract_version.js');
  const { verdictOf } = await import('./workflow_sessions.js');
  const { runVerb } = readerPythonBridge;
  for (const phase of LYRIC_PHASES)
    await t.test(phase, async (child) => {
      const { store } = storeFor(child);
      const execute = child.mock.fn(executeNative);
      const sessions = new WorkflowSessions({ store, execute });
      const client = await connect(child, 'lyrics', sessions);
      const { session_id } = data(await call(client, 'begin_lyrics', { phase }));
      const create = phase === 'create';
      const name = create ? 'lyric_sweep' : 'lyric_recover';
      const args = create ? { seed_from: sessions.drawSweepStart() } : { lines: PASTED };
      console.log(
        JSON.stringify({
          induced: 'native result loss',
          phase,
          ...(create ? args : { draw: DRAWN.lines.seed, lines: PASTED }),
        })
      );
      let completed = 0;
      child.mock.method(readerPythonBridge, 'runVerb', async (argv, options) => {
        const native = await runVerb(argv, options);
        if (argv.some((arg) => arg.startsWith('--catalog-check='))) return native;
        assert.ok(native.lyric_result);
        completed++;
        return { code: 1, stdout: '', stderr: '' };
      });
      const { operation_id } = data(await call(client, name, { session_id, ...args }));
      await sessions.wait(operation_id);
      const old = data(await call(client, 'get_operation', { operation_id }));
      const { record, session } = sessions.record(operation_id, 'lyrics');
      assert.equal(store.failure, null);
      assert.equal(session.writer, 'interview');
      assert.equal(session.task.phase, phase);
      assert.deepEqual(record.intent.action.arguments, args);
      if (create) {
        assert.equal(session.sweep_start_origin, 'given');
        assert.equal(record.intent.effective_seed_from, args.seed_from);
        console.log(
          JSON.stringify({
            count: record.intent.effective_count,
            order: record.intent.supplied_sweep_draw,
            replacement: record.intent.sweep_replacement_start,
          })
        );
      }
      assert.equal(old.status, 'completed');
      assert.equal(old.tool, name);
      assert.equal(old.operation_id, operation_id);
      assert.equal(old.session_id, operation_id);
      assert.equal(old.resumable, false);
      assert.equal(old.uncertain_proposal, false);
      assert.equal(old.tool_error, undefined);
      assert.equal(old.accepted_draft, undefined);
      assert.equal(old.successor_id, undefined);
      const v = verdictOf(old.tool_result);
      assert.equal(v.exit_code, 1);
      assert.equal(v.measurement_status, 'no_authenticated_verdict');
      assert.equal(v.certified, false);
      assert.ok(
        !v.checkpoint &&
          !v.state &&
          !v.final_draft &&
          !session.recovery &&
          !session.native.continuation
      );
      assert.equal(completed, 1);
      const raw = verdictOf(record.response.body.result);
      assert.equal(raw.exit_code, v.exit_code);
      assert.equal(raw.measurement_status, v.measurement_status);
      assert.equal(raw.outcome?.call ?? null, null);
      assert.deepEqual(old.outcome, v.outcome);
      assert.match(old.note, /No result from the failed call was kept or replayed/);
      await followCleanOpening(client, sessions, old.outcome, old, phase);
      assert.equal(execute.mock.callCount(), 1);
      assert.equal(completed, 1);
    });
});

test('P8: a record over the per-record cap is refused as too large, never told to wait', () => {
  const store = new JobStore(null, { maxRecordBytes: 256, maxBytes: 1 << 30, maxRecords: 64 });
  const sessions = new WorkflowSessions({ store, execute: async () => ({}) });
  const before = { size: store.records.size, bytes: store.bytes };
  assert.throws(
    () => sessions.open('lyrics'),
    (error) =>
      error.code === 'JOB_CAPACITY' &&
      error.status === 503 &&
      /^SESSION_RECORD_TOO_LARGE: Insufficient recovery-store capacity for this operation/.test(
        error.message
      ) &&
      /refused again however much room is free/.test(error.message) &&
      /program limit. Call begin_lyrics with phase create/.test(error.message) &&
      /to open a clean session for the original request\.$/.test(error.message) &&
      error.receipt.outcome.call.tool === 'begin_lyrics' &&
      !/Retry this same call/.test(error.message)
  );
  assert.deepEqual({ size: store.records.size, bytes: store.bytes }, before);
});

test('detail reads the finished result itself: a revise paused on a question has no parts, and lines are counted on the song', async (t) => {
  const { store } = storeFor(t);
  const song = ['one line', '', 'two line', 'three line'];
  const verdict = {
    exit_code: 3,
    findings_measured: true,
    findings: [{ code: 'METER', line: 3, message: 'm' }],
    coverage: {},
    final_draft: song,
  };
  // Block 0 as the harness writes it: a header, the song, a footer. Its
  // physical lines are not the song's lines.
  const block0 = ['[Verse 1]', ...song, '', 'FINISHED: …', 'CONTINUE: …'].join('\n');
  const sessions = new WorkflowSessions({
    store,
    execute: async (session, name) => ({
      session,
      result: {
        content:
          name === 'lyric_revise'
            ? [
                { type: 'text', text: 'QUESTION: what should line 3 say?' },
                {
                  type: 'text',
                  text: JSON.stringify({ exit_code: 4, status: 'awaiting_proposal' }),
                },
              ]
            : [
                { type: 'text', text: block0 },
                { type: 'text', text: JSON.stringify(verdict) },
              ],
      },
    }),
  });
  const opened = sessions.open('lyrics');
  // A revise paused at exit 4 published its question; every detail used to
  // hand that question back as if it were the part asked for.
  const paused = sessions.submit(opened.session_id, 'lyrics', 'lyric_revise', {});
  await sessions.wait(paused.operation_id);
  for (const detail of ['findings', 'report', 'coverage', 'pronunciations', 'full'])
    assert.throws(
      () => sessions.status(paused.operation_id, 'lyrics', { detail }),
      /^Error: DETAIL_NOT_READY: this lyric_revise finished without a verdict to take apart/,
      detail
    );
  // A grade sent as draft_text (and a revise continued with answers) carries
  // no draft argument; the verdict's final_draft still has the song's lines.
  const next = sessions.status(paused.operation_id, 'lyrics').session_id;
  const graded = sessions.submit(next, 'lyrics', 'lyric_grade', {
    seed: 1,
    draft_text: song.join('\n'),
  });
  await sessions.wait(graded.operation_id);
  // Line 5 is inside block 0's eight physical lines and past the song's four.
  assert.throws(
    () => sessions.status(graded.operation_id, 'lyrics', { detail: 'findings', lines: [5] }),
    /^Error: LINES_OUT_OF_RANGE: this lyric_grade's song has 4 line\(s\); line\(s\) 5/
  );
  assert.throws(
    () => sessions.status(graded.operation_id, 'lyrics', { detail: 'report', lines: [1] }),
    /^Error: LINES_NOT_APPLICABLE: /
  );
  assert.ok(sessions.status(graded.operation_id, 'lyrics', { detail: 'findings', lines: [3] }));
});

test('with no song in the verdict, lines are counted on the draft as the tools read it', async (t) => {
  // The review of the bug hunt's fixes, 2026-11-23 (follow-up to finding 35).
  // With no final_draft to count, the song's length was the draft text split
  // on line feeds alone, blank rows and section rows included: a three-line
  // song pasted with carriage returns "has 1 line(s)", so its line 3 was
  // refused as past the end, and the same song pasted with line feeds had six.
  // The count is the reader's own rows now, for the text and for the array.
  const { store } = storeFor(t);
  const verdict = {
    exit_code: 3,
    findings_measured: true,
    findings: [{ code: 'METER', line: 3, message: 'm' }],
    coverage: {},
  };
  const sessions = new WorkflowSessions({
    store,
    execute: async (session) => ({
      session,
      result: {
        content: [
          { type: 'text', text: 'the song' },
          { type: 'text', text: JSON.stringify(verdict) },
        ],
      },
    }),
  });
  const rows = ['[Verse 1]', 'one line', '', 'two line', 'three line'];
  let at = sessions.open('lyrics').session_id;
  for (const args of [
    ...['\n', '\r', '\r\n', '\u2028', '\u2029'].map((br) => ({
      draft_text: rows.join(br) + br,
    })),
    { draft: rows },
  ]) {
    const said = JSON.stringify(args);
    const graded = sessions.submit(at, 'lyrics', 'lyric_grade', { seed: 1, ...args });
    await sessions.wait(graded.operation_id);
    at = sessions.status(graded.operation_id, 'lyrics').session_id;
    assert.ok(
      sessions.status(graded.operation_id, 'lyrics', { detail: 'findings', lines: [3] }),
      said
    );
    assert.throws(
      () => sessions.status(graded.operation_id, 'lyrics', { detail: 'findings', lines: [4] }),
      /^Error: LINES_OUT_OF_RANGE: this lyric_grade's song has 3 line\(s\); line\(s\) 4/,
      said
    );
  }
});

// A check in a session (owner's plan, stage 1): the finished operation is read
// as the short verdict, its parts with `detail`, and the one large field only
// in `full` — and there only when the check call asked for it.
test('a finished lyric_check is read as the short verdict, and its parts with detail', async (t) => {
  const { store } = storeFor(t);
  const lines = ['one line', 'two line', 'three line'];
  const finding = { code: 'F', severity: 'flag', message: 'm', evidence: 'e', locations: [2] };
  const verdict = {
    exit_code: 3,
    meaning: 'answered — 1 per-line and 0 whole-draft flag(s) stand',
    findings_measured: true,
    certified: true,
    findings: [finding],
    report: 'r'.repeat(4000),
    coverage: { certified: true, obligations: [], refused_obligations: [] },
    final_draft: lines,
    next: 'Call lyric_revise with these same lines.',
    next_call: { tool: 'lyric_revise', args: {} },
  };
  const evidence = { version: 1, records: ['x'.repeat(40000)] };
  const sessions = new WorkflowSessions({
    store,
    execute: async (session, _name, args) => ({
      session,
      result: {
        content: [
          {
            type: 'text',
            text: JSON.stringify(
              args.evidence === true ? { ...verdict, schema_instance_evidence: evidence } : verdict
            ),
          },
        ],
      },
    }),
  });
  const read = (id, view) => sessions.status(id, 'lyrics', view).tool_result.content;
  const opened = sessions.open('lyrics');
  const asked = sessions.submit(opened.session_id, 'lyrics', 'lyric_check', {
    lines,
    scheme: 'AAA',
    evidence: true,
  });
  await sessions.wait(asked.operation_id);
  const published = read(asked.operation_id);
  assert.equal(published.length, 1, 'a check is one block');
  const short = JSON.parse(published[0].text);
  assert.equal(short.exit_code, 3);
  assert.deepEqual(short.blocking, ['L2: F — m (e)']);
  assert.deepEqual(short.next_call, verdict.next_call);
  for (const left of ['schema_instance_evidence', 'report', 'findings', 'coverage'])
    assert.equal(short[left], undefined, left);
  assert.ok(published[0].text.length < 2000, `short: ${published[0].text.length} characters`);
  assert.deepEqual(JSON.parse(read(asked.operation_id, { detail: 'findings' })[0].text).findings, [
    finding,
  ]);
  assert.equal(
    JSON.parse(read(asked.operation_id, { detail: 'report' })[0].text).report,
    verdict.report
  );
  assert.deepEqual(
    JSON.parse(read(asked.operation_id, { detail: 'findings', lines: [1] })[0].text).findings,
    []
  );
  assert.deepEqual(
    JSON.parse(read(asked.operation_id, { detail: 'full' })[0].text).schema_instance_evidence,
    evidence,
    'asked for on the call, so the whole result holds it'
  );
  assert.throws(
    () => sessions.status(asked.operation_id, 'lyrics', { detail: 'pairs' }),
    /^Error: DETAIL_NOT_APPLICABLE: a lyric_check has detail findings, report, coverage, pronunciations, full; "pairs"/
  );
  assert.throws(
    () => sessions.status(asked.operation_id, 'lyrics', { detail: 'findings', lines: [4] }),
    /^Error: LINES_OUT_OF_RANGE: this lyric_check's song has 3 line\(s\); line\(s\) 4/
  );
});

test('a rejected diff can be corrected in either lyrics phase without committing the change', () => {
  for (const phase of ['create', 'edit']) {
    const task = { domain: 'lyrics', phase };
    const outcome = sessionOutcome(task, 'lyric_verify', { exit_code: 0, accepted: false }, null);
    assert.deepEqual(outcome, {
      kind: 'decision',
      by: 'writer',
      call: { tool: 'lyric_verify', args: {} },
    });
  }
});

test('every registered lyric tool has an outcome when refused in an edit session', async (t) => {
  const sessions = new WorkflowSessions({ store: storeFor(t).store });
  const client = await connect(t, 'lyrics', sessions);
  const tools = (await client.listTools()).tools.filter(({ name }) => name.startsWith('lyric_'));
  assert.ok(tools.length);
  for (const { name } of tools) {
    const { session_id } = data(await call(client, 'begin_lyrics', { phase: 'edit' }));
    const { operation_id } = sessions.submit(session_id, 'lyrics', name, { [name]: true });
    await sessions.wait(operation_id);
    const receipt = data(await call(client, 'get_operation', { operation_id }));
    assert.equal(receipt.tool, name);
    assert.equal(receipt.tool_error, true, name);
    assert.ok(receipt.outcome?.call?.tool, name);
  }
});

test('edit refusals name the next edit or a safe read without replay', () => {
  const task = { domain: 'lyrics', phase: 'edit' };
  const operation_id = randomBytes(32).toString('hex');
  const refused = (tool, text, args = {}, uncertain_proposal = false, held = {}) =>
    receiptOutcome(
      {
        operation_id,
        uncertain_proposal,
        tool,
        status: 'completed',
        tool_error: true,
        tool_result: { content: [{ type: 'text', text }] },
      },
      { task, ...held },
      'lyrics',
      args
    );
  for (const tool of ['lyric_recover', 'lyric_check', 'lyric_verify'])
    assert.deepEqual(refused(tool, 'invalid input').call, { tool, args: {} });
  const blocked = 'Error: BRIEF_LEDGER_UNAVAILABLE: offline';
  const recover = { kind: 'decision', by: 'writer', call: { tool: 'lyric_recover', args: {} } };
  const journal = {
    kind: 'next_call',
    by: 'writer',
    call: { tool: 'lyric_revise', args: { recover_only: true } },
  };
  for (const [held, expected] of [
    [{}, recover],
    [{ recovery: {} }, journal],
    [{ native: { continuation: { args: { state: {} } } } }, journal],
    [{ native: { continuation: { args: {} } } }, recover],
  ]) {
    assert.deepEqual(refused('lyric_revise', blocked, {}, false, held), expected);
    assert.deepEqual(refused('lyric_revise', blocked, {}, true, held), expected);
    assert.deepEqual(refused('lyric_revise', undefined, {}, false, held), expected);
    assert.deepEqual(refused(undefined, 'invalid input', {}, false, held), expected);
    assert.deepEqual(
      refused('lyric_revise', 'nothing to recover', { recover_only: true }, false, held),
      recover
    );
  }
  assert.equal(refused('lyric_types', 'invalid input').call.tool, 'lyric_types');
  assert.deepEqual(refused('lyric_revise', 'BRIEF_REQUIRED: restore changes').call, {
    tool: 'lyric_revise',
    args: { new_run: true },
  });
});

test('get_operation refuses a detail or lines the operation cannot serve; an edit grade of an unplanned song is refused toward lyric_recover', async (t) => {
  const { store } = storeFor(t);
  const sessions = new WorkflowSessions({ store });
  const client = await connect(t, 'lyrics', sessions);
  const read = (operation_id, extra) => call(client, 'get_operation', { operation_id, ...extra });
  const text = (r) => r.content.map((c) => c.text).join('\n');

  // A sweep serves its own parts and refuses the rest by name: before it had
  // parts, every part returned its summary.
  const begun = data(await call(client, 'begin_lyrics', { phase: 'create' }));
  const swept = data(
    await call(
      client,
      'lyric_sweep',
      stated({ session_id: begun.session_id, seed_from: 1, count: 1, lines: 12 })
    )
  );
  await sessions.wait(swept.operation_id);
  assert.equal(data(await read(swept.operation_id)).status, 'completed');
  for (const detail of ['findings', 'coverage', 'pronunciations', 'pairs', 'plan']) {
    const r = await read(swept.operation_id, { detail });
    assert.equal(r.isError, true, `sweep detail ${detail}`);
    assert.match(
      text(r),
      /^DETAIL_NOT_APPLICABLE: a lyric_sweep has detail refusals, report, full; /
    );
  }
  for (const detail of ['refusals', 'report', 'full']) {
    const r = await read(swept.operation_id, { detail });
    assert.notEqual(r.isError, true, `sweep detail ${detail}: ${text(r).slice(0, 200)}`);
  }
  assert.match(
    text(await read(swept.operation_id, { detail: 'report', lines: [1] })),
    /^LINES_NOT_APPLICABLE: lines narrows only findings, coverage, pronunciations on a lyric_grade, lyric_revise or lyric_check; detail "report" on a lyric_sweep/
  );
  // An operation that is not one of those tools has no detail at all.
  const none = await read(begun.session_id, { detail: 'report' });
  assert.match(
    text(none),
    /^DETAIL_NOT_APPLICABLE: detail applies to a finished lyric_grade, lyric_revise, lyric_check, lyric_screen, lyric_plan or lyric_sweep; this operation is not a tool call\. Call get_operation without detail/
  );
  const bare = await read(swept.operation_id, { lines: [1] });
  assert.match(text(bare), /^DETAIL_REQUIRED: /);

  // An edit session's seeded grade of a 4-line pasted song: the gate refuses
  // it before dispatch (#671 B1) and names the supplied-lyrics calls, and a
  // detail it lacks is refused rather than null.
  const edit = data(await call(client, 'begin_lyrics', { phase: 'edit' }));
  const draft = PASTED;
  const graded = data(
    await call(client, 'lyric_grade', { session_id: edit.session_id, seed: 1, draft })
  );
  await sessions.wait(graded.operation_id);
  const verdict = data(await read(graded.operation_id));
  assert.equal(verdict.tool_error, true, JSON.stringify(verdict));
  assert.match(
    verdict.tool_result.content[0].text,
    /^CREATION_PLAN: lyric_grade with a seed is for a new song, and a new song needs begin_lyrics phase 'create'\. .*structure them with lyric_recover, grade them with lyric_check/
  );
  assert.deepEqual(verdict.outcome, {
    kind: 'decision',
    by: 'writer',
    call: { tool: 'lyric_recover', args: {} },
  });
  const pairs = await read(graded.operation_id, { detail: 'pairs' });
  assert.match(
    text(pairs),
    /^DETAIL_NOT_APPLICABLE: a lyric_grade has detail findings, report, coverage, pronunciations, full; "pairs"/
  );
  // That grade was refused before anything was measured, so it has no
  // findings to narrow: refused, not an empty list (lines are tested on a
  // measured grade in the test above).
  const unmeasured = await read(graded.operation_id, { detail: 'findings', lines: [2] });
  assert.match(text(unmeasured), /^DETAIL_NOT_READY: this lyric_grade finished without a verdict/);
});

test('automatic sweep journals one start before dispatch and resumes the original request', async (t) => {
  const { store, directory } = storeFor(t);
  const draws = [];
  const counted = [];
  const drawSweepCount = (start, bounds) => {
    counted.push(start);
    return sweepCount(start, bounds);
  };
  const drawSweepStart = () => {
    assert.ok(draws.length, 'unexpected redraw');
    return draws.shift();
  };
  const first = new WorkflowSessions({
    store,
    drawSweepStart,
    drawSweepCount,
    execute: async () => new Promise(() => {}),
  });
  const client = await connect(t, 'lyrics', first);
  const { inputSchema } = (await client.listTools()).tools.find(
    (tool) => tool.name === 'lyric_sweep'
  );
  assert.deepEqual(inputSchema.required, ['session_id']);
  const fields = inputSchema.properties;
  const countFor = (start) => sweepCount(start, LYRIC_TOOL_SCHEMAS.lyric_sweep.count);
  const minimum = fields.seed_from.minimum;
  const catalog = await automaticFormCandidates({ seed_from: DRAWN.lines.seed });
  const forms = [
    ...new Set(catalog.map((song_form) => catalogSelection({ song_form }).catalog_form)),
  ];
  const starts = forms.map(
    (id) => createHash('sha256').update(id).digest().readUInt32BE() % (fields.seed_from.maximum + 1)
  );
  const [firstStart, independent, namedStart] = starts;
  draws.push(firstStart, independent, namedStart);
  const legal = new Set();
  for (let n = fields.count.minimum; n <= fields.count.maximum; n++) legal.add(n);
  const observed = new Set();
  for (const start of starts) {
    for (const offset of legal)
      observed.add(countFor((start + offset) % (fields.seed_from.maximum + 1)));
  }
  assert.deepEqual(observed, legal);
  const count = starts.map(countFor).find((size) => size !== countFor(minimum));
  assert.ok(legal.has(count));
  const args = { session_id: data(await call(client, 'begin_lyrics', {})).session_id };
  const sweep = async (c, a) => data(await call(c, 'lyric_sweep', a)).operation_id;
  const operation_id = await sweep(client, args);
  const { intent } = store.get(operation_id);
  assert.deepEqual(intent.action.arguments, {});
  assert.equal(intent.effective_count, countFor(firstStart));
  assert.equal(intent.effective_seed_from, firstStart);
  assert.equal(await sweep(client, args), operation_id);

  const dispatched = [];
  const sessions = new WorkflowSessions({
    store: new JobStore(directory),
    drawSweepStart,
    drawSweepCount,
    execute: (session, tool, input) => {
      dispatched.push([input.seed_from, input.count]);
      return executeNative(session, tool, input);
    },
  });
  const c = await connect(t, 'lyrics', sessions);
  assert.equal(await sweep(c, args), operation_id);
  const resumed = data(await call(c, 'resume_operation', { operation_id }));
  const finish = async (id, start, count = countFor(start)) => {
    await sessions.wait(id);
    const r = data(await call(c, 'get_operation', { operation_id: id }));
    assert.equal(r.tool_error, undefined, JSON.stringify(r).slice(0, 400));
    assert.deepEqual(dispatched.shift(), [start, count]);
    assert.equal(sessions.store.get(id).intent.effective_count, count);
    const { window } = value(r);
    assert.deepEqual(window, {
      seed_from: start,
      count,
      next_seed_from: (start + count) % (fields.seed_from.maximum + 1),
    });
    return { session_id: r.session_id, seed_from: window.next_seed_from };
  };
  const next = await finish(resumed.operation_id, firstStart);
  assert.deepEqual(counted, [firstStart]);
  assert.equal(await sweep(c, args), operation_id);
  const repeat = async ({ session_id }) => finish(await sweep(c, { session_id }), firstStart);
  const nextArgs = await repeat(next);
  const automatic = await finish(await sweep(c, nextArgs), nextArgs.seed_from);
  assert.deepEqual(counted, [firstStart, firstStart, nextArgs.seed_from]);
  // Even a value equal to the previous draw is a given count when explicitly sent.
  const given = { ...automatic, count: countFor(nextArgs.seed_from) };
  const id = await sweep(c, given);
  assert.equal(await sweep(c, given), id);
  const later = await finish(id, given.seed_from, given.count);
  assert.equal(await sweep(c, given), id);
  const kept = await finish(await sweep(c, later), later.seed_from, given.count);
  const changed = starts.map(countFor).find((size) => size !== given.count);
  assert.ok(legal.has(changed));
  const replacement = { ...kept, count: changed };
  const replaced = await finish(await sweep(c, replacement), kept.seed_from, changed);
  await finish(await sweep(c, replaced), replaced.seed_from, changed);
  assert.deepEqual(counted, [firstStart, firstStart, nextArgs.seed_from]);
  const fresh = async () => ({
    session_id: data(await call(c, 'begin_lyrics', {})).session_id,
    count,
  });
  const zero = await finish(
    await sweep(c, { ...(await fresh()), seed_from: minimum }),
    minimum,
    count
  );
  await finish(await sweep(c, { session_id: zero.session_id }), independent, count);
  const end = await finish(
    await sweep(c, { ...(await fresh()), seed_from: fields.seed_from.maximum }),
    fields.seed_from.maximum,
    count
  );
  await finish(await sweep(c, end), end.seed_from, count);
  const shared = await connectShared(t, sessions);
  const raw = await call(shared, 'lyric_sweep', { seed_from: firstStart });
  assert.equal(raw.isError, true);
  assert.match(raw.content[0].text, /count/);
  const named = await sweep(
    shared,
    stated({ session_id: (await fresh()).session_id, catalog_form: forms.at(0) })
  );
  await sessions.wait(named);
  assert.equal(sessions.store.get(named).intent.effective_seed_from, namedStart);
  assert.deepEqual(dispatched, [[namedStart, countFor(namedStart)]]);
  assert.deepEqual(draws, []);
  const { session_id } = await fresh();
  for (const [name, fields] of [
    ['lyric_plan', {}],
    ['lyric_grade', { draft: PASTED }],
  ]) {
    const refused = await call(c, name, { session_id, ...fields });
    assert.equal(refused.isError, true);
    assert.match(refused.content[0].text, /seed/);
  }
});

test('a later accounting failure revokes the pre-execution retry', async (t) => {
  const { childExecutionContext, withExecutionContext } = await import('./execution_context.js');
  const { verdictOf } = await import('./workflow_sessions.js');
  const { LYRIC_PHASES } = await import('./contract_version.js');
  const { creationRefusal, workflowFor } = await import('./lyric_workflow.js');
  const { store } = storeFor(t);
  let failClose = true;
  const sessions = new WorkflowSessions({
    store,
    createBudget: () => {
      const budget = createOperationBudget();
      if (!failClose) return budget;
      return {
        ...budget,
        close() {
          budget.close();
          throw new Error(t.name);
        },
      };
    },
    execute: async (...input) => {
      const result = await withExecutionContext(
        childExecutionContext({ deadlineAt: performance.now() }),
        () => executeNative(...input)
      );
      const v = verdictOf(result.result);
      assert.equal(v.retained.stage, 'not_started');
      assert.equal(v.outcome.kind, 'next_call');
      return result;
    },
  });
  const send = async (client, session_id, name, args) => {
    const { operation_id } = data(await call(client, name, { session_id, ...args }));
    await sessions.wait(operation_id);
    const receipt = data(await call(client, 'get_operation', { operation_id }));
    assert.equal(receipt.status, 'completed');
    assert.ok(!receipt.tool_error);
    return receipt;
  };
  const seed = checkWindow.seed_from;
  const request = { seed, lines: PASTED.length };
  const digest = (value) => createHash('sha256').update(JSON.stringify(value)).digest('hex');
  const plan_sha256 = digest(request);
  const words = DRAWN.lines.lines.map((row) => row.last_word).slice(-PASTED.length);
  const groups = PASTED.map((_, i) => i + 1).join(',');
  const argsFor = (shape, phase) => {
    if (shape.seed_from) return { ...checkWindow };
    if (shape.words) return { words };
    if (shape.before) return { before: PASTED, after: LINES.slice(0, PASTED.length), groups };
    if (shape.draft)
      return { draft: PASTED, ...(shape.groups && phase === 'edit' ? { groups } : { seed }) };
    if (shape.seed) return { seed };
    if (shape.lines) return { lines: PASTED, ...(shape.groups ? { groups } : {}) };
    assert.fail('Missing session input');
  };
  const lyrics = await connect(t, 'lyrics', sessions);
  for (const [surface, client] of Object.entries({
    lyrics,
    compatibility: await connectShared(t, sessions),
  })) {
    const tools = (await client.listTools()).tools.filter(({ name }) => name.startsWith('lyric_'));
    assert.deepEqual(
      new Set(tools.map((tool) => tool.name)),
      new Set(Object.keys(LYRIC_TOOL_SCHEMAS))
    );
    for (const { name, inputSchema } of tools) {
      if (!inputSchema.properties.session_id) {
        const [word_a, word_b] = words;
        const lookup = await call(client, name, { word_a, word_b });
        assert.equal(verdictOf(lookup)?.exit_code, 0);
        assert.ok(!lookup.structuredContent?.operation_id);
        continue;
      }
      let admitted = false;
      for (const phase of LYRIC_PHASES) {
        const task = { domain: 'lyrics', phase };
        // Supply the gate's prerequisites without running a song or a provider.
        const w = workflowFor(task);
        if (w) {
          w.sweeps.push({ args: { ...checkWindow }, accepted: [seed] });
          w.plan = { request, sha256: plan_sha256, lines: request.lines };
          w.screen = { plan_sha256 };
          w.grade = { plan_sha256, draft: PASTED, draft_sha256: digest(PASTED) };
        }
        const args = argsFor(inputSchema.properties, phase);
        const refusal = creationRefusal(task, name, structuredClone(args));
        if (refusal) {
          assert.match(refusal, /^CREATION_PLAN: .*phase '(create|edit)'/);
          continue;
        }
        admitted = true;
        await t.test([surface, phase, name].join(' '), async () => {
          const id = seededRecord(store, 'lyrics', (session) => {
            session.task.phase = phase;
            session.native.task = task;
          });
          const receipt = await send(client, id, name, args);
          assert.equal(receipt.uncertain_proposal, true);
          const v = verdictOf(receipt.tool_result);
          assert.equal(v.exit_code, -1);
          assert.notEqual(v.retained.stage, 'not_started');
          assert.equal(v.proposer_usage_unknown, true);
          const saved = store.get(receipt.operation_id);
          assert.equal(saved.proposer_usage.accounting_unknown, true);
          const raw = verdictOf(saved.response.body.result);
          assert.deepEqual(raw.outcome, {
            kind: 'unknown',
            by: 'writer',
            call:
              inputSchema.properties.seed_from ||
              (inputSchema.properties.seed && !inputSchema.properties.draft)
                ? null
                : { tool: 'lyric_revise', args: { recover_only: true } },
          });
          assert.deepEqual(receipt.outcome, {
            kind: 'next_call',
            by: 'writer',
            call: { tool: 'begin_lyrics', args: { phase } },
          });
          assert.deepEqual(v.outcome, receipt.outcome);
          assert.deepEqual(v, { ...raw, outcome: receipt.outcome });
          const next = v.outcome.call;
          const fresh = data(await call(client, next.tool, next.args));
          assert.notEqual(fresh.session_id, receipt.session_id);
          assert.equal(sessions.record(fresh.session_id, 'lyrics').session.task.phase, phase);
        });
      }
      assert.ok(admitted, name);
    }
  }
  await t.test('a retained journal still exports', async () => {
    const journal = { input_draft: PASTED, accepted_lines: PASTED };
    const id = seededRecord(store, 'lyrics', (session) => {
      session.task.phase = 'edit';
      session.native.task.phase = 'edit';
      session.recovery = encodeState(journal);
    });
    const receipt = await send(lyrics, id, 'lyric_recover', { lines: PASTED });
    const next = verdictOf(receipt.tool_result).outcome.call;
    assert.deepEqual(next, { tool: 'lyric_revise', args: { recover_only: true } });
    assert.deepEqual(receipt.outcome.call, next);
    const exported = data(
      await call(lyrics, next.tool, { session_id: receipt.session_id, ...next.args })
    );
    assert.deepEqual(value(exported).journal, journal);
  });
  await t.test('a clean close preserves the original request', async () => {
    failClose = false;
    const { session_id } = data(await call(lyrics, 'begin_lyrics', { phase: 'edit' }));
    const args = { lines: PASTED };
    const receipt = await send(lyrics, session_id, 'lyric_recover', args);
    const v = verdictOf(receipt.tool_result);
    assert.equal(receipt.uncertain_proposal, false);
    assert.equal(v.exit_code, -1);
    assert.equal(v.retained.stage, 'not_started');
    assert.deepEqual(v.outcome, {
      kind: 'next_call',
      by: 'writer',
      call: { tool: 'lyric_recover', args },
    });
  });
  await t.test('exit 1 keeps its published verdict bytes', async () => {
    const crash = { exit_code: 1, measurement_status: 'no_authenticated_verdict' };
    const baseline = new WorkflowSessions({
      store: new JobStore(),
      execute: async (session) => ({
        session,
        result: {
          content: [
            {
              type: 'text',
              text: JSON.stringify({
                ...crash,
                outcome: { kind: 'unknown', by: 'writer', call: null },
              }),
            },
          ],
        },
      }),
    });
    const { session_id } = baseline.open('lyrics');
    const { operation_id } = baseline.submit(session_id, 'lyrics', 'lyric_sweep', {});
    await baseline.wait(operation_id);
    const read = baseline.status(operation_id, 'lyrics', { deliver: true });
    const outcome = {
      kind: 'next_call',
      by: 'writer',
      call: { tool: 'begin_lyrics', args: { phase: 'create' } },
    };
    assert.deepEqual(read.outcome, outcome);
    assert.equal(read.tool_result.content[0].text, JSON.stringify({ ...crash, outcome }));
  });
});

test('a hosted retry omits private continuation data and yields to an uncertain proposal', async () => {
  const { withSessionOutcome } = await import('./lyric_workflow.js');
  const { verdictOf } = await import('./workflow_sessions.js');
  const { childExecutionContext, withExecutionContext } = await import('./execution_context.js');
  const session = new WorkflowSessions({ store: new JobStore() }).fresh('lyrics', {
    phase: 'edit',
  });
  const args = { draft_text: PASTED.join('\n'), groups: PASTED.map((_, i) => i + 1).join(',') };
  const tool = 'lyric_revise';
  const { result } = await withExecutionContext(
    childExecutionContext({ deadlineAt: performance.now() }),
    () => executeNative(session, tool, args)
  );
  const secrets = {
    state: randomBytes(32).toString('hex'),
    checkpoint: JSON.stringify({ accepted_lines: PASTED }),
    run_id: randomBytes(32).toString('hex'),
  };
  const host = (carried) =>
    verdictOf(withSessionOutcome(session.task, tool, result, carried, { ...args, ...secrets }));
  assert.deepEqual(host(null).outcome, { kind: 'next_call', by: 'writer', call: { tool, args } });
  const held = host({ uncertain_proposal: true });
  assert.notEqual(held.retained.stage, 'not_started');
  assert.deepEqual(held.outcome, {
    kind: 'unknown',
    by: 'writer',
    call: { tool, args: { recover_only: true } },
  });
});

// A check is private. Only its authenticated argument refusal can answer a sweep.
const checkWindow = {
  seed_from: DRAWN.lines.seed % (LYRIC_TOOL_SCHEMAS.lyric_sweep.seed_from.maxValue + 1),
  count: LYRIC_TOOL_SCHEMAS.lyric_sweep.count.minValue,
};
const checkFlag = '--catalog-check=';

test('a failed private check yields to the sweep unless its record refuses the arguments', async (t) => {
  const sessions = new WorkflowSessions({ store: new JobStore() });
  const client = await connect(t, 'lyrics', sessions);
  const { runVerb } = readerPythonBridge;
  const dispatches = [];
  let fault;
  t.mock.method(readerPythonBridge, 'runVerb', async (argv, options) => {
    const check = argv.some((arg) => arg.startsWith(checkFlag));
    dispatches.push(check);
    if (check && fault) return fault;
    return runVerb(argv, options);
  });
  const sweep = async (extra = {}) => {
    dispatches.length = 0;
    const { session_id } = data(await call(client, 'begin_lyrics', {}));
    const { operation_id } = data(
      await call(client, 'lyric_sweep', { session_id, ...checkWindow, ...extra })
    );
    await sessions.wait(operation_id);
    const receipt = data(await call(client, 'get_operation', { operation_id }));
    assert.equal(receipt.status, 'completed');
    assert.equal(sessions.record(operation_id, 'lyrics').session.sweep_check, undefined);
    return value(receipt);
  };
  const refused = await sweep({ want: [`lyric_sweep=${checkWindow.seed_from}`] });
  assert.equal(refused.sweep_outcome, 'arguments refused');
  assert.deepEqual(dispatches, [true]);
  for (fault of [{ code: -1 }, { code: refused.exit_code, stdout: refused.report }]) {
    const result = await sweep();
    assert.deepEqual(dispatches, [true, false]);
    assert.equal(result.window.seed_from, checkWindow.seed_from);
    assert.equal(result.swept, checkWindow.count);
    assert.doesNotMatch(JSON.stringify(result), /sweep_check/);
  }
});

for (const [reason, damage] of [
  ['malformed setting', (input) => input.settings.push(null)],
  ['unsupported version', (input) => input.version++],
]) {
  test(`the inline private check leaves the ordinary sweep intact on ${reason}`, async (t) => {
    const { runVerb } = readerPythonBridge;
    const args = legacyStated(checkWindow, checkWindow.seed_from);
    const records = [];
    t.mock.method(readerPythonBridge, 'runVerb', async (argv, options) => {
      const flag = argv.find((arg) => arg.startsWith(checkFlag));
      assert.ok(flag);
      if (records.length) {
        const file = flag.slice(checkFlag.length);
        const input = JSON.parse(readFileSync(file, 'utf8'));
        damage(input);
        writeFileSync(file, JSON.stringify(input));
      } else argv = argv.filter((arg) => arg !== flag);
      const result = await runVerb(argv, options);
      records.push(result.lyric_result);
      return result;
    });
    const sweep = async () => {
      const { verdict } = await legacySweep(args);
      assert.ok(verdict?.window);
      const { ms: _ms, tool_deadline: _deadline, ...published } = verdict;
      return published;
    };
    const ordinary = await sweep();
    assert.deepEqual(await sweep(), ordinary);
    assert.equal(records.length, 2);
    assert.ok(records[0]?.sweep);
    assert.deepEqual(records[1], records[0]);
  });
}

test('storage waits name exact served calls and preserve prior work without dispatch', async (t) => {
  const { LYRIC_PHASES } = await import('./contract_version.js');
  for (const phase of LYRIC_PHASES)
    await t.test(phase, async (t) => {
      const { SongIdleClock } = await import('./song_idle_clock.js');
      const { atomicPrivateWrite } = await import('./job_store.js');
      const directory = mkdtempSync(join(tmpdir(), 'lyric-idle-served-'));
      t.after(() => rmSync(directory, { recursive: true, force: true }));
      const clock = new SongIdleClock({
        file: join(directory, 'song-idle-clock.json'),
        write: atomicPrivateWrite,
      });
      const store = new JobStore(join(directory, 'sessions'), {
        songIdleClock: clock,
        ownsSongIdleClock: true,
      });
      clock.start();
      const execute = t.mock.fn(executeNative);
      const sessions = new WorkflowSessions({ store, execute });
      const client = await connect(t, 'lyrics', sessions);
      const other = await connectShared(t, sessions);
      const started = data(await call(client, 'begin_lyrics', { phase }));
      const tool = phase === 'create' ? 'lyric_sweep' : 'lyric_recover';
      const count = LYRIC_TOOL_SCHEMAS.lyric_sweep.count.minValue;
      const seed_from = sessions.drawSweepStart();
      const args = {
        session_id: started.session_id,
        ...(phase === 'create' ? { seed_from, count } : { lines: PASTED }),
      };
      console.log(JSON.stringify({ phase, seed_from, count, draw: DRAWN.lines.seed }));
      const refused = (wire) => {
        assert.equal(wire.isError, true);
        return JSON.parse(wire.content.at(-1).text);
      };
      const disk = join(directory, 'sessions');
      const parked = join(directory, 'sessions-parked');
      renameSync(disk, parked);
      writeFileSync(disk, '');
      try {
        assert.throws(() => store.write(store.get(started.operation_id)));
      } finally {
        rmSync(disk);
        renameSync(parked, disk);
      }
      assert(store.failure);
      assert.equal(clock.running, false);
      const opening = refused(await call(client, 'begin_lyrics', { phase }));
      assert.deepEqual(opening.outcome.call, { tool: 'begin_lyrics', args: { phase } });
      assert.equal(opening.session_id, undefined);
      assert.equal(opening.operation_id, undefined);
      const submitted = refused(await call(client, tool, args));
      assert.match(
        (await call(client, tool, args)).content[0].text,
        /^JOB_PERSISTENCE_UNAVAILABLE:/
      );
      assert.deepEqual(submitted.outcome.call, { tool, args });
      assert.equal(submitted.retry_after_seconds, opening.retry_after_seconds);
      const read = data(
        await call(client, 'get_operation', { operation_id: started.operation_id })
      );
      assert.equal(read.session_id, undefined);
      assert.deepEqual(read.outcome.call, {
        tool: 'get_operation',
        args: { operation_id: started.operation_id },
      });
      const again = data(await call(client, read.outcome.call.tool, read.outcome.call.args));
      assert.equal(again.operation_id, started.operation_id);
      assert.equal(again.retry_after_seconds, read.retry_after_seconds);
      assert.equal(execute.mock.callCount(), 0);
      const offset = randomInt(listTraditions().total);
      const [tradition] = listTraditions({ offset, limit: 1 }).items;
      console.log(JSON.stringify({ recipeDraw: offset, tradition: tradition.id }));
      const recipe = data(await call(other, 'start_recipe', { traditions: [tradition.id] }));
      assert.equal(recipe.status, 'unsaved');

      // A fresh process is the current way to recover; in-place repair is separate.
      const recoveredClock = new SongIdleClock({
        file: join(directory, 'song-idle-clock.json'),
        write: atomicPrivateWrite,
      });
      const recovered = new WorkflowSessions({
        store: new JobStore(join(directory, 'sessions'), {
          songIdleClock: recoveredClock,
          ownsSongIdleClock: true,
        }),
        execute,
      });
      recoveredClock.start();
      const current = await connect(t, 'lyrics', recovered);
      const newOpen = data(
        await call(current, opening.outcome.call.tool, opening.outcome.call.args)
      );
      assert.notEqual(newOpen.session_id, started.session_id);
      const admitted = data(
        await call(current, submitted.outcome.call.tool, submitted.outcome.call.args)
      );
      await recovered.wait(admitted.operation_id);
      const saved = data(
        await call(current, 'get_operation', { operation_id: admitted.operation_id })
      );
      assert.equal(saved.status, 'completed');
      assert.equal(saved.tool_error, undefined);
      assert.equal(execute.mock.callCount(), 2); // one recipe computation, one newly admitted lyric
      const old = data(
        await call(current, 'get_operation', { operation_id: started.operation_id })
      );
      assert.equal(old.successor_id, admitted.operation_id);
    });
});

test('certified serving still deletes the song immediately with the idle clock enabled', async (t) => {
  const { LYRIC_PHASES } = await import('./contract_version.js');
  for (const phase of LYRIC_PHASES)
    await t.test(phase, async (t) => {
      const { SongIdleClock } = await import('./song_idle_clock.js');
      const { atomicPrivateWrite } = await import('./job_store.js');
      const directory = mkdtempSync(join(tmpdir(), 'lyric-idle-certified-'));
      t.after(() => rmSync(directory, { recursive: true, force: true }));
      const clock = new SongIdleClock({
        file: join(directory, 'clock.json'),
        write: atomicPrivateWrite,
      });
      const store = new JobStore(join(directory, 'sessions'), {
        songIdleClock: clock,
        ownsSongIdleClock: true,
      });
      clock.start();
      const forgetSong = t.mock.fn();
      const { INTEGRATION } = await import('./workflow_sessions.js');
      const sessions = new WorkflowSessions({ store, forgetSong });
      const client = await connect(t, 'lyrics', sessions);
      const start = data(await call(client, 'begin_lyrics', { phase }));
      // Inject only a completed delivery in storage, not a claim about grading
      // or which tools the fresh create-phase gate would admit.
      const { record, session } = sessions.record(start.session_id, 'lyrics');
      const operation_id = randomBytes(32).toString('hex');
      console.log(JSON.stringify({ phase, induced: 'certified cleanup', draw: DRAWN.lines.seed }));
      store.begin(
        operation_id,
        {
          request_id: operation_id,
          integration: INTEGRATION,
          continuation_id: start.session_id,
          action: { tool: 'lyric_check', arguments: { lines: PASTED } },
        },
        {},
        { session },
        { songScope: record.song_scope }
      );
      store.complete(operation_id, 200, {
        session,
        result: {
          content: [
            {
              type: 'text',
              text: JSON.stringify({
                exit_code: 0,
                certified: true,
                findings_measured: true,
                final_draft: PASTED,
              }),
            },
          ],
        },
      });
      const completed = data(await call(client, 'get_operation', { operation_id }));
      assert.equal(completed.session_id, undefined);
      assert.equal(completed.status, 'completed');
      const { verdictOf } = await import('./workflow_sessions.js');
      assert.equal(verdictOf(completed.tool_result).exit_code, 0);
      assert.equal(verdictOf(completed.tool_result).certified, true);
      assert.equal(store.get(operation_id), null);
      assert.equal(store.get(start.operation_id), null);
      assert.equal(forgetSong.mock.callCount(), 1);
    });
});

test('two uncertain admissions each keep their own predecessor read', async (t) => {
  const { SongIdleClock } = await import('./song_idle_clock.js');
  const { atomicPrivateWrite } = await import('./job_store.js');
  const { LYRIC_PHASES } = await import('./contract_version.js');
  for (const phase of LYRIC_PHASES)
    await t.test(phase, async (t) => {
      const directory = mkdtempSync(join(tmpdir(), 'lyric-idle-uncertain-'));
      t.after(() => rmSync(directory, { recursive: true, force: true }));
      const disk = join(directory, 'sessions');
      const parked = join(directory, 'sessions-parked');
      const clock = new SongIdleClock({
        file: join(directory, 'clock.json'),
        write: atomicPrivateWrite,
      });
      const store = new JobStore(disk, { songIdleClock: clock, ownsSongIdleClock: true });
      clock.start();
      const execute = t.mock.fn(() => assert.fail('no dispatch on uncertain admission'));
      const sessions = new WorkflowSessions({ store, execute });
      const client = await connect(t, 'lyrics', sessions);
      const parents = [];
      for (const _ of LYRIC_PHASES)
        parents.push(data(await call(client, 'begin_lyrics', { phase })));
      const name = phase === 'create' ? 'lyric_sweep' : 'lyric_recover';
      const args =
        phase === 'create'
          ? {
              seed_from: sessions.drawSweepStart(),
              count: LYRIC_TOOL_SCHEMAS.lyric_sweep.count.minValue,
            }
          : { lines: PASTED };
      console.log(JSON.stringify({ phase, args, parents: parents.map((p) => p.operation_id) }));
      renameSync(disk, parked);
      writeFileSync(disk, '');
      try {
        for (const parent of parents) {
          // Clear only the latch between isolated failed admissions. The disk remains
          // unwritable and the host retains both uncertain admission decisions.
          store.failure = null;
          const refused = data(
            await call(client, name, { session_id: parent.session_id, ...args })
          );
          assert.deepEqual(refused.outcome.call, {
            tool: 'get_operation',
            args: { operation_id: parent.operation_id },
          });
          assert(store.failure);
        }
        for (const parent of parents) {
          const refused = data(
            await call(client, name, { session_id: parent.session_id, ...args })
          );
          assert.deepEqual(refused.outcome.call, {
            tool: 'get_operation',
            args: { operation_id: parent.operation_id },
          });
        }
        assert.equal(execute.mock.callCount(), 0);
      } finally {
        rmSync(disk);
        renameSync(parked, disk);
      }
    });
});

// Exercise the actual served connector and its corpus outside the image-only storage probe.
test('served recovery fences the late worker and uses the normal resume route in every phase', async (parentTest) => {
  const { LYRIC_PHASES } = await import('./contract_version.js');
  for (const phase of LYRIC_PHASES)
    await parentTest.test(phase, async (t) => {
      const { JobStore, atomicPrivateWrite } = await import('./job_store.js');
      const { SongIdleClock } = await import('./song_idle_clock.js');
      const { SessionStorageRecovery } = await import('./session_storage_recovery.js');
      const { WorkflowSessions, executeNative, verdictOf } = await import('./workflow_sessions.js');
      const { listTraditions } = await import('./engine.js');
      const { buildWorkflowServer } = await import('./workflow_tools.js');
      const { assertSessionWrite, requestContext } = await import('./execution_context.js');
      const { drawBatch } = await import('./corpus_lines.mjs');
      const { Client } = await import('@modelcontextprotocol/sdk/client/index.js');
      const { InMemoryTransport } = await import('@modelcontextprotocol/sdk/inMemory.js');
      const { randomInt } = await import('node:crypto');
      const { lines: draw } = drawBatch({
        lines: { n: 4, tag: 'sessions/storage-recovery', words: '3-8', plain: true, keyed: true },
      });
      const lines = draw.lines.map((entry) => entry.line);
      const root = await asyncFileSystem.mkdtemp(join(tmpdir(), 'session-served-recovery-'));
      t.after(() => asyncFileSystem.rm(root, { recursive: true, force: true }));
      const directory = join(root, 'sessions');
      let tick = 0;
      const clock = new SongIdleClock({
        file: join(root, 'clock.json'),
        write: atomicPrivateWrite,
        monotonic: () => tick,
      });
      clock.start();
      const store = new JobStore(directory, { songIdleClock: clock, ownsSongIdleClock: true });
      const chatStore = new JobStore(join(root, 'jobs'), { songIdleClock: clock });
      const chart = new Map(chatStore.records);
      const { randomBytes } = await import('node:crypto');
      let notifyStarted;
      let releaseWorker;
      let workerContext;
      let launches = 0;
      let staleCallbacksDenied = false;
      const started = new Promise((resolve) => {
        notifyStarted = resolve;
      });
      const hold = new Promise((resolve) => {
        releaseWorker = resolve;
      });
      const sessions = new WorkflowSessions({
        store,
        legacyStore: chatStore,
        async execute(session, tool, args) {
          if (session.task.domain === 'recipe') return executeNative(session, tool, args);
          launches++;
          if (launches > 1) {
            // The SDK, restart routing and durable result are real. Keep
            // this boundary test independent of a second native search.
            assert.equal(tool, 'lyric_recover');
            assert.deepEqual(args.lines, lines);
            return {
              session,
              result: {
                content: [
                  {
                    type: 'text',
                    text: JSON.stringify({
                      exit_code: 3,
                      final_draft: lines,
                    }),
                  },
                ],
              },
            };
          }
          workerContext = requestContext();
          notifyStarted();
          await hold;
          assert.throws(() => assertSessionWrite(), { code: 'JOB_PERSISTENCE_UNAVAILABLE' });
          assert.throws(() => workerContext.onCheckpoint({ stale: true }), {
            code: 'JOB_PERSISTENCE_UNAVAILABLE',
          });
          staleCallbacksDenied = true;
          return { session, result: { content: [{ type: 'text', text: lines[0] }] } };
        },
      });
      const server = await buildWorkflowServer({ sessions, compatibility: true });
      const [a, b] = InMemoryTransport.createLinkedPair();
      const client = new Client({ name: 'storage-recovery', version: '1' });
      let closed = false;
      const close = async () => {
        if (closed) return;
        releaseWorker();
        await client.close();
        await server.close();
        closed = true;
      };
      t.after(close);
      await Promise.all([client.connect(a), server.connect(b)]);
      const call = async (tool, args) => {
        const result = await client.callTool({ name: tool, arguments: args });
        assert(result.structuredContent, JSON.stringify(result));
        return result.structuredContent;
      };
      const parent = await call('begin_lyrics', { phase });
      const request = { session_id: parent.session_id, lines };
      const active = await call('lyric_recover', request);
      await started;
      const before = sessions.active.get(active.operation_id);
      const duration = randomInt(2, 120);
      console.log(JSON.stringify({ seed: draw.seed, duration, operation_id: active.operation_id }));
      store.latch('induced store unavailable');
      tick = store.latchedAt;
      const recovery = new SessionStorageRecovery({
        sessions,
        directory,
        clock,
        clockWrite: atomicPrivateWrite,
        drainMs: duration,
        monotonic: () => tick,
      });
      const wait = await call('get_operation', { operation_id: active.operation_id });
      assert.deepEqual(wait.outcome.call, {
        tool: 'get_operation',
        args: { operation_id: active.operation_id },
      });
      assert.equal(await recovery.tick(), false);
      const request_id = randomBytes(32).toString('hex');
      chart.set(request_id, null);
      chatStore.begin(request_id, { request_id }, {}, null, { songScope: request_id.slice(0, 32) });
      chatStore.complete(request_id, 200, {});
      const independentChatMaps = chatStore.records;
      const recipeDraw = randomInt(listTraditions().total);
      const [tradition] = listTraditions({ offset: recipeDraw, limit: 1 }).items;
      console.log(JSON.stringify({ recipeDraw, tradition: tradition.id }));
      const recipe = await call('start_recipe', { traditions: [tradition.id] });
      assert.equal(recipe.status, 'unsaved');
      assert.equal(recipe.session_id, undefined);
      tick += duration;
      assert.equal(await recovery.tick(), true);
      assert.equal(chatStore.records, independentChatMaps);
      assert.equal(chatStore.records.size, chart.size);
      assert.equal(chatStore.get(request_id).state, 'completed');
      assert(clock.scopes.has(request_id.slice(0, 32)));
      const interrupted = await call('get_operation', wait.outcome.call.args);
      assert.equal(interrupted.resumable, true);
      assert.equal(interrupted.interruption, 'storage_recovered');
      assert.equal(interrupted.restarts_in_a_row, undefined);
      assert.deepEqual(interrupted.outcome.call, {
        tool: 'resume_operation',
        args: { operation_id: active.operation_id },
      });
      const resumed = await call(interrupted.outcome.call.tool, interrupted.outcome.call.args);
      assert.notEqual(resumed.operation_id, active.operation_id);
      releaseWorker();
      await before;
      await sessions.wait(resumed.operation_id);
      assert.equal(launches, 2);
      assert.equal(staleCallbacksDenied, true);
      const later = await call('get_operation', { operation_id: active.operation_id });
      assert.equal(later.interruption, interrupted.interruption);
      assert.equal(later.successor_id, resumed.operation_id);
      assert.equal(store.get(active.operation_id).progress, null);
      const ended = await call('get_operation', { operation_id: resumed.operation_id });
      assert.equal(ended.status, 'completed');
      assert.equal(verdictOf(ended.tool_result)?.exit_code, 3);
      assert.deepEqual(
        verdictOf(store.get(resumed.operation_id).response.body.result)?.final_draft,
        lines
      );
      assert.equal(sessions.active.size, 0);
      assert.equal(sessions.queued.size, 0);
      await close();
      await assert.rejects(
        a.send({ jsonrpc: '2.0', id: randomInt(1, 2 ** 24), method: 'ping' }),
        /Not connected/
      );
      t.diagnostic(`${phase}: durable successor read and SDK closed`);
    });
});

test('scoped cleanup retries both real ledger saves after failed deletion changed memory', async (t) => {
  const { BriefLedger } = await import('./brief_ledger.js');
  const { RunLedger, RunStore } = await import('./run_store.js');
  const disk = mkdtempSync(join(tmpdir(), 'scoped-cleanup-retry-'));
  const parked = `${disk}-parked`;
  t.after(() => {
    rmSync(disk, { force: true, recursive: true });
    rmSync(parked, { force: true, recursive: true });
  });
  const briefFile = join(disk, 'brief.json');
  const runFile = join(disk, 'run.json');
  const scope = randomBytes(16).toString('hex');
  const sibling = randomBytes(16).toString('hex');
  const runIds = [randomBytes(32).toString('hex'), randomBytes(32).toString('hex')];
  const key = randomBytes(32).toString('hex');
  let selected = scope;
  const briefOpts = { file: briefFile, key, scope: () => selected };
  const brief = new BriefLedger(briefOpts);
  const ledger = new RunLedger(runFile);
  const runs = new RunStore({ ledger });
  const { lines: draw } = drawBatch({
    lines: {
      n: 2,
      tag: 'sessions/storage-cleanup-ledger-retry',
      words: '3-8',
      plain: true,
      keyed: true,
    },
  });
  for (const [i, id] of runIds.entries()) {
    selected = [scope, sibling][i];
    const cur = [draw.lines[i].line];
    await brief.capture({ runId: id, cur, input: cur, flagged: [1] });
    ledger.mark(id, randomInt(1, 8), false, [], { scope: selected });
  }
  brief.save();
  assert.equal(new BriefLedger(briefOpts).free.size, 2);
  assert(new RunLedger(runFile).get(runIds[0]));
  const options = { confirmDurable: true };
  renameSync(disk, parked);
  writeFileSync(disk, '');
  try {
    assert.equal(brief.forgetScope(scope, options), false);
    assert.equal(runs.forgetScope(scope, options), false);
    assert.equal(brief.free.size, 1);
    assert.equal(ledger.get(runIds[0]), null);
    assert.equal(JSON.parse(readFileSync(join(parked, 'brief.json'), 'utf8')).free.length, 2);
    assert.equal(
      Object.keys(JSON.parse(readFileSync(join(parked, 'run.json'), 'utf8')).runs).length,
      2
    );
  } finally {
    rmSync(disk);
    renameSync(parked, disk);
  }
  assert.equal(brief.forgetScope(scope, options), true);
  assert.equal(runs.forgetScope(scope, options), true);
  assert.equal(new BriefLedger(briefOpts).free.size, 1);
  const reopened = new RunLedger(runFile);
  assert.equal(reopened.get(runIds[0]), null);
  assert(reopened.get(runIds[1]));
  console.log(JSON.stringify({ seed: draw.seed, scope, sibling, runIds }));
});
