// An actual WorkflowSessions/SDK/native sweep. The fixture bounds a program
// drawn prefix and contributes only a cut boundary; it does not return evidence.
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { createServer } from 'node:net';
import { fileURLToPath } from 'node:url';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js';
import { StreamableHTTPClientTransport } from '@modelcontextprotocol/sdk/client/streamableHttp.js';
import { randomBytes, randomInt } from 'node:crypto';
import { mkdtempSync, readFileSync, readdirSync, rmSync, statSync } from 'node:fs';
import { TOOL_BUDGET_MS, toolDeliveryReserveMs } from './budget.js';
import { tmpdir } from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { JOB_STORE_WIRE_LIMITS, JobStore, requestDigest } from './job_store.js';
import { LYRIC_TOOL_SCHEMAS, MAX_WRITE_LINES } from './lyric_tools.js';
import {
  automaticSweepArgs,
  LINES_FLOOR,
  MAX_SWEEP_START,
  nextSweepStart,
} from './lyric_workflow.js';
import { automaticFormCandidates, sweepCount } from './lyric_form.js';
import {
  SESSION_STORE_LIMITS,
  WorkflowSessions,
  executeNative,
  suppliedSweepWindowLimit,
  sweepWholeUnitMs,
  verdictOf,
} from './workflow_sessions.js';
import { requestContext, withExecutionContext } from './execution_context.js';
import {
  applyNativeSweepRows,
  createSweepSaveReserve,
  sweepMissedCommitRoute,
} from './sweep_pass_primitives.js';
import { buildWorkflowServer } from './workflow_tools.js';
import { sweepCompletionBody } from './sweep_save_payload.js';
import { sweepPassEvidenceSizing } from './sweep_pass_evidence_sizing.js';
import { SWEEP_EPISODE_MAX_WINDOWS } from './sweep_pass_primitives.js';
import {
  applySuppliedCoordinateRelease,
  releaseSuppliedUnit,
  startSuppliedSweep,
  stepSuppliedWindow,
  sweepChainLimit,
  suppliedSweepArgs,
} from './supplied_sweep_chain.js';

function receiptReport(receipt) {
  return JSON.stringify({
    status: receipt.status,
    outcome: receipt.outcome,
    note: receipt.note,
    report: verdictOf(receipt.tool_result)?.report,
    content: receipt.tool_result?.content,
  });
}

function removePublicSweepVerdict(store, id) {
  const record = store.get(id);
  const { result } = record.response.body;
  assert(verdictOf(result), 'the prior public verdict must be readable');
  const kept = result.content.filter((block) => !verdictOf({ content: [block] }));
  assert(kept.length < result.content.length, 'remove only the public verdict block');
  store.write({
    ...record,
    response: {
      ...record.response,
      body: { ...record.response.body, result: { ...result, content: kept } },
    },
  });
  const saved = store.get(id);
  assert.deepEqual(saved.intent, record.intent);
  assert.deepEqual(saved.response.body.session, record.response.body.session);
  assert(!verdictOf(saved.response.body.result));
}

test('B2 timing tuning leaves one whole unit and stops confirmed repeat misses', () => {
  const seed = randomInt(MAX_SWEEP_START + 1);
  const width = sweepCount(seed, LYRIC_TOOL_SCHEMAS.lyric_sweep.count);
  console.log(JSON.stringify({ sweep_control_seed: seed }));
  const unit = width;
  const budget = unit * (unit + 1);
  let now = 0;
  const reserve = createSweepSaveReserve({ floorMs: 1, now: () => now });
  const start = reserve.start();
  now = 2 * budget;
  reserve.committed(start);
  assert.equal(reserve.observedWorst(), now);
  assert.equal(budget - reserve.admissionAllowance({ callMs: budget, unitMs: unit }), unit);
  const id = String(seed);
  const first = sweepMissedCommitRoute({ previousMisses: 0, operationId: id, waitSeconds: width });
  assert.deepEqual(first.outcome.call, { tool: 'resume_operation', args: { operation_id: id } });
  const second = sweepMissedCommitRoute({
    previousMisses: first.consecutiveMisses,
    operationId: id,
    waitSeconds: width,
  });
  assert.equal(second.blocked, true);
  assert.equal(second.retry_after_seconds, undefined);
  assert.deepEqual(second.outcome.call, { tool: 'begin_lyrics', args: { phase: 'create' } });
});

test('B2 native cut/status/reopen matches an independent program-drawn walk without a forced cut', async () => {
  const seed = randomInt(MAX_SWEEP_START + 1);
  // Two settings are needed for nonempty prefix and suffix. Keep the panel
  // at no more than four settings to run both full native walks in one leaf.
  const length = randomInt(2, 5);
  const cut = randomInt(1, length);
  const width = sweepCount(seed, LYRIC_TOOL_SCHEMAS.lyric_sweep.count);
  console.log(JSON.stringify({ sweep_native_seed: seed, width, length, cut }));
  const base = mkdtempSync(path.join(tmpdir(), 'b2-native-parity-'));
  const request = {};
  let virtualTime = 0;
  let simulatedSlowSave = false;
  let dispatches = 0;
  const slicedSaveClock = createSweepSaveReserve({
    floorMs: toolDeliveryReserveMs(TOOL_BUDGET_MS),
    now: () => virtualTime,
  });
  function sessionsFor(dir, forcedCut, saveClock) {
    const store = new JobStore(dir);
    const complete = store.complete.bind(store);
    store.complete = (id, status, body) => {
      const committed = complete(id, status, body);
      if (
        forcedCut !== null &&
        !simulatedSlowSave &&
        verdictOf(body.result)?.sweep_pass === 'cut'
      ) {
        simulatedSlowSave = true;
        virtualTime += TOOL_BUDGET_MS * length;
      }
      return committed;
    };
    return new WorkflowSessions({
      store,
      sweepSaveClock: saveClock,
      execute: (...args) => {
        dispatches += 1;
        return executeNative(...args);
      },
      drawSweepStart: () => seed,
      sweepPassFixture: () => ({ length, cutAfter: forcedCut, induceNoHit: true }),
    });
  }
  async function submit(sessions, sid, args) {
    const accepted = sessions.submit(sid, 'lyrics', 'lyric_sweep', args);
    await sessions.active.get(accepted.operation_id);
    return sessions.status(accepted.operation_id, 'lyrics', { deliver: true });
  }
  async function finishWindow(sessions, receipt, index) {
    // A real clock cut may still happen. Every extra call must save a new
    // setting in the same window, so at most length calls finish the walk.
    for (let remaining = length - index; remaining > 0; remaining -= 1) {
      if (verdictOf(receipt.tool_result)?.sweep_pass !== 'cut') return receipt;
      const pass = sessions.store.get(receipt.operation_id).response.body.session.sweep_pass;
      assert(
        pass.window === 0 && pass.cursor.index > index && pass.cursor.index < length,
        receiptReport(receipt)
      );
      index = pass.cursor.index;
      assert.deepEqual(receipt.outcome.call, { tool: 'lyric_sweep', args: request });
      receipt = await submit(sessions, receipt.session_id, receipt.outcome.call.args);
    }
    return receipt;
  }
  try {
    const cutDir = path.join(base, 'cut');
    let sliced = sessionsFor(cutDir, cut, slicedSaveClock);
    const initial = sliced.open('lyrics', { phase: 'create' }).session_id;
    const first = await submit(sliced, initial, request);
    const v1 = verdictOf(first.tool_result);
    assert.equal(v1?.sweep_pass, 'cut', receiptReport(first));
    assert.equal(v1.exit_code, 4, receiptReport(first));
    assert.deepEqual(first.outcome.call, { tool: 'lyric_sweep', args: request });
    const firstCursor = sliced.store.get(first.operation_id).response.body.session.sweep_pass
      .cursor;
    assert.equal(firstCursor.index, cut);
    assert.equal(firstCursor.witnessed, false);
    assert(simulatedSlowSave);
    assert(slicedSaveClock.observedWorst() > TOOL_BUDGET_MS);
    sliced = sessionsFor(cutDir, cut, slicedSaveClock);
    const read = sliced.status(first.operation_id, 'lyrics', { deliver: true });
    assert.deepEqual(read.outcome, first.outcome);
    // Same width as the prior draw, but sending it now changes provenance.
    const seenBeforeWrongRequest = dispatches;
    const savedBeforeWrongRequest = sliced.store.get(read.operation_id);
    const recordCount = sliced.store.records.size;
    const wrong = sliced.submit(read.session_id, 'lyrics', read.outcome.call.tool, {
      ...read.outcome.call.args,
      count: width,
    });
    assert.equal(wrong.operation_id, read.operation_id);
    assert.deepEqual(wrong.outcome.call, read.outcome.call);
    assert.match(wrong.note, /did not run/i);
    assert.equal(sliced.store.records.size, recordCount);
    assert.deepEqual(sliced.store.get(read.operation_id), savedBeforeWrongRequest);
    assert.equal(sliced.store.get(read.operation_id).successor_id ?? null, null);
    assert.equal(sliced.active.size, 0);
    assert.equal(dispatches, seenBeforeWrongRequest);
    const ended = await finishWindow(
      sliced,
      await submit(sliced, read.session_id, read.outcome.call.args),
      cut
    );
    const left = verdictOf(ended.tool_result);
    assert.equal(left?.sweep_pass, 'empty', receiptReport(ended));
    const cutClosed = sliced.store.get(ended.operation_id).response.body.session.sweep_pass
      .completedWindows;
    assert.equal(cutClosed[0].index, length);

    const wholeSaveClock = createSweepSaveReserve({
      floorMs: toolDeliveryReserveMs(TOOL_BUDGET_MS),
      now: () => performance.now(),
    });
    assert.equal(wholeSaveClock.observedWorst(), 0);
    const whole = sessionsFor(path.join(base, 'whole'), null, wholeSaveClock);
    const original = whole.open('lyrics', { phase: 'create' }).session_id;
    const observed = await finishWindow(whole, await submit(whole, original, request), 0);
    const right = verdictOf(observed.tool_result);
    assert.equal(right?.sweep_pass, 'empty', receiptReport(observed));
    const uncutClosed = whole.store.get(observed.operation_id).response.body.session.sweep_pass
      .completedWindows;
    assert.equal(left.exit_code, 2);
    assert.equal(right.exit_code, 2);
    assert.deepEqual(left.catalog_sweep, right.catalog_sweep);
    assert.equal(cutClosed[0].packed, uncutClosed[0].packed);
    assert.deepEqual(ended.outcome, observed.outcome);
  } finally {
    rmSync(base, { recursive: true, force: true });
  }
});

test('B2 expired native clock names the clean opener without crediting a setting', async () => {
  const seed = randomInt(MAX_SWEEP_START + 1);
  const width = sweepCount(seed, LYRIC_TOOL_SCHEMAS.lyric_sweep.count);
  const dir = mkdtempSync(path.join(tmpdir(), 'b2-expired-native-clock-'));
  const fixtureMinimum = 2; // The private panel validator requires at least two settings.
  console.log(JSON.stringify({ sweep_clock_seed: seed, width, fixtureMinimum }));
  try {
    const store = new JobStore(dir);
    const sessions = new WorkflowSessions({
      store,
      drawSweepStart: () => seed,
      sweepPassFixture: () => ({
        length: fixtureMinimum,
        cutAfter: null,
        expireClock: true,
      }),
    });
    const initial = sessions.open('lyrics', { phase: 'create' });
    const pending = sessions.submit(initial.session_id, 'lyrics', 'lyric_sweep', {});
    await sessions.wait(pending.operation_id);
    const receipt = sessions.status(pending.operation_id, 'lyrics', { deliver: true });
    const v = verdictOf(receipt.tool_result);
    assert.equal(v?.sweep_pass, 'fault', receiptReport(receipt));
    assert.equal(v.exit_code, 4, receiptReport(receipt));
    assert.equal(v.report, 'The search finished no whole setting. No new coverage was saved.');
    assert.equal(v.catalog_sweep, undefined);
    assert.deepEqual(receipt.outcome.call, { tool: 'begin_lyrics', args: { phase: 'create' } });
    const pass = store.get(pending.operation_id).response.body.session.sweep_pass;
    assert.equal(pass.cursor, null);
    assert.deepEqual(pass.completedWindows, []);
    const oldSong = store.get(initial.operation_id).response.body.session.song;
    const next = sessions.open('lyrics', receipt.outcome.call.args);
    assert.notEqual(store.get(next.operation_id).response.body.session.song, oldSong);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('served MCP does not accept the private sweep test controls from arguments, headers or env', async () => {
  const listener = createServer();
  await new Promise((resolve, reject) =>
    listener.once('error', reject).listen(0, '127.0.0.1', resolve)
  );
  const port = listener.address().port;
  await new Promise((resolve) => listener.close(resolve));
  const dir = mkdtempSync(path.join(tmpdir(), 'b2-served-no-fixture-'));
  const base = `http://127.0.0.1:${port}`;
  // An invalid test panel would refuse before any native dispatch if a
  // caller could select it. Each channel also tries the independent cut,
  // no-hit and spent-clock controls.
  const fixture = {
    length: LYRIC_TOOL_SCHEMAS.lyric_sweep.count.minValue,
    cutAfter: LYRIC_TOOL_SCHEMAS.lyric_sweep.count.minValue,
    suppliedPanel: 1,
    expireClock: true,
    induceNoHit: true,
  };
  const wire = JSON.stringify(fixture);
  const child = spawn(
    process.execPath,
    [fileURLToPath(new URL('./server_http.js', import.meta.url))],
    {
      cwd: fileURLToPath(new URL('..', import.meta.url)),
      env: {
        ...process.env,
        PORT: String(port),
        MCP_PATH: '/mcp',
        GEMINI_API_KEY: '',
        LYRIC_RUNTIME_DIR: dir,
        SWEEP_PASS_FIXTURE: wire,
        LYRIC_SWEEP_PASS_FIXTURE: wire,
        sweepPassFixture: wire,
        TEST_CUT_AFTER: String(fixture.cutAfter),
        SWEEP_EXPIRE_CLOCK: 'true',
        SWEEP_INDUCE_NO_HIT: 'true',
        SWEEP_SUPPLIED_PANEL: String(fixture.suppliedPanel),
      },
      stdio: ['ignore', 'pipe', 'pipe'],
    }
  );
  let output = '';
  for (const stream of [child.stdout, child.stderr])
    stream.on('data', (bytes) => {
      output += String(bytes);
    });
  const ended = once(child, 'exit');
  const client = new Client({ name: 'no-public-sweep-fixture', version: '1' });
  try {
    const deadline = Date.now() + 45_000;
    while (true) {
      assert(child.exitCode === null && Date.now() < deadline, output);
      const health = await fetch(base + '/health', { signal: AbortSignal.timeout(1000) }).catch(
        () => null
      );
      if (health?.ok) break;
      await new Promise((resolve) => setTimeout(resolve, 25));
    }
    await client.connect(
      new StreamableHTTPClientTransport(new URL('/mcp/chatgpt/lyrics', base), {
        requestInit: {
          headers: {
            'x-sweep-pass-fixture': wire,
            'x-test-cut-after': String(fixture.cutAfter),
            'x-sweep-expire-clock': 'true',
            'x-sweep-induce-no-hit': 'true',
            'x-sweep-supplied-panel': String(fixture.suppliedPanel),
          },
        },
      })
    );
    const opening = await client.callTool({ name: 'begin_lyrics', arguments: { phase: 'create' } });
    assert(!opening.isError, JSON.stringify(opening));
    const sessionId = opening.structuredContent.session_id;
    const sessionDirectory = path.join(dir, 'sessions');
    const openingPath = path.join(sessionDirectory, sessionId + '.json');
    const operationFiles = () =>
      readdirSync(sessionDirectory)
        .filter((name) => /^[a-f0-9]{64}\.json$/.test(name))
        .sort();
    const operationsBefore = operationFiles();
    assert(operationsBefore.includes(sessionId + '.json'));
    const openingBefore = readFileSync(openingPath, 'utf8');
    const injectedArguments = {
      sweepPassFixture: fixture,
      test_cut_after: fixture.cutAfter,
      suppliedPanel: fixture.suppliedPanel,
      expireClock: true,
      induceNoHit: true,
    };
    const metadata = { sweepPassFixture: fixture };
    const rejected = await client.callTool({
      name: 'lyric_sweep',
      arguments: { session_id: sessionId, ...injectedArguments },
      _meta: metadata,
    });
    assert.equal(rejected.isError, true, JSON.stringify(rejected));
    assert.equal(rejected.structuredContent, undefined);
    const refusedText = rejected.content.find((item) => item.type === 'text')?.text ?? '';
    const unknown = /^Unknown argument\(s\) for lyric_sweep: ([^.]+)\./.exec(refusedText);
    assert(unknown, refusedText);
    assert.deepEqual(unknown[1].split(', ').sort(), Object.keys(injectedArguments).sort());
    assert.match(refusedText, /Nothing was run\.$/);
    assert.deepEqual(operationFiles(), operationsBefore);
    assert.equal(readFileSync(openingPath, 'utf8'), openingBefore);

    // The tool-argument gate is separate from the actual served run: the
    // same headers, environment and metadata still accompany this clean call.
    const request = await client.callTool({
      name: 'lyric_sweep',
      arguments: { session_id: sessionId },
      _meta: metadata,
    });
    assert(!request.isError, JSON.stringify(request));
    const id = request.structuredContent.operation_id;
    let receipt = request.structuredContent;
    while (receipt.status === 'pending') {
      await new Promise((resolve) => setTimeout(resolve, receipt.retry_after_seconds * 1000));
      const read = await client.callTool({
        name: 'get_operation',
        arguments: { operation_id: id },
      });
      assert(!read.isError, JSON.stringify(read));
      receipt = read.structuredContent;
    }
    assert.equal(receipt.status, 'completed', receiptReport(receipt));
    const stored = JSON.parse(readFileSync(path.join(dir, 'sessions', id + '.json'), 'utf8'));
    const { intent, response } = stored;
    assert.deepEqual(intent.action.arguments, {});
    const { session } = response.body;
    const anchor = intent.sweep_pass_admission;
    const nativeArgs = { seed_from: intent.effective_seed_from, count: intent.effective_count };
    const admitted = automaticSweepArgs(nativeArgs);
    const manifest = await automaticFormCandidates(admitted);
    const selectorSource = requestDigest(
      readFileSync(new URL('./lyric_form.js', import.meta.url), 'utf8')
    );
    const originalIdentity = requestDigest({
      root: anchor.root,
      window: anchor.window,
      effective: requestDigest(nativeArgs),
      admitted: requestDigest(admitted),
      selector: session.semantic_identity,
      selectorSource,
      count: manifest.length,
      manifest: requestDigest(manifest),
    });
    const evidence =
      session.sweep_evidence?.witness ??
      session.sweep_pass?.cursor ??
      session.sweep_pass?.completedWindows?.[0];
    console.log(
      JSON.stringify({
        sweep_served_seed: nativeArgs.seed_from,
        width: nativeArgs.count,
        settingCount: manifest.length,
      })
    );
    assert(evidence?.index > 0, receiptReport(receipt));
    // A narrowed panel or activated no-hit seam changes this authenticated
    // identity; an expired clock cannot produce an advancing interval.
    assert.equal(evidence.identity, originalIdentity, receiptReport(receipt));

    // Check the stock supplied route as well, on a fresh session with the
    // same wire controls. The native no-hit reports the entire compiled panel.
    const suppliedOpening = await client.callTool({
      name: 'begin_lyrics',
      arguments: { phase: 'create' },
    });
    assert(!suppliedOpening.isError, JSON.stringify(suppliedOpening));
    const lines = randomInt(LINES_FLOOR, Math.min(MAX_WRITE_LINES, LINES_FLOOR + 1) + 1);
    const supplied = {
      lines,
      count: LYRIC_TOOL_SCHEMAS.lyric_sweep.count.minValue,
      want: [`lines>=${MAX_WRITE_LINES + 1}`],
    };
    const suppliedRequest = await client.callTool({
      name: 'lyric_sweep',
      arguments: { session_id: suppliedOpening.structuredContent.session_id, ...supplied },
      _meta: metadata,
    });
    assert(!suppliedRequest.isError, JSON.stringify(suppliedRequest));
    let stock = suppliedRequest.structuredContent;
    const stockId = stock.operation_id;
    const stockDeadline = Date.now() + 60_000;
    while (stock.status === 'pending') {
      assert(Date.now() < stockDeadline, 'served unbounded stock control did not settle');
      await new Promise((resolve) => setTimeout(resolve, stock.retry_after_seconds * 1000));
      const read = await client.callTool({
        name: 'get_operation',
        arguments: { operation_id: stockId },
      });
      assert(!read.isError, JSON.stringify(read));
      stock = read.structuredContent;
    }
    assert.equal(stock.status, 'completed', receiptReport(stock));
    const stockRecord = JSON.parse(
      readFileSync(path.join(sessionDirectory, stockId + '.json'), 'utf8')
    );
    assert.deepEqual(stockRecord.intent.action.arguments, supplied);
    assert.equal(stockRecord.intent.sweep_pass_admission, undefined);
    const seed_from = stockRecord.intent.effective_seed_from;
    const stockManifest = await automaticFormCandidates(
      automaticSweepArgs({ ...supplied, seed_from })
    );
    console.log(
      JSON.stringify({
        supplied_panel_wire_seed: seed_from,
        lines,
        width: supplied.count,
        settings: stockManifest.length,
      })
    );
    assert(stockManifest.length >= 2);
    const rawStock = verdictOf(stock.tool_result);
    assert.equal(rawStock.exit_code, 2, receiptReport(stock));
    assert.equal(rawStock.catalog_sweep.settings, stockManifest.length, receiptReport(stock));
  } finally {
    await client.close();
    child.kill('SIGTERM');
    let guard;
    const timeout = new Promise((resolve) => {
      guard = setTimeout(() => {
        child.kill('SIGKILL');
        resolve();
      }, 10_000);
    });
    await Promise.race([ended, timeout]);
    clearTimeout(guard);
    await ended;
    rmSync(dir, { recursive: true, force: true });
  }
});

test('B2 repeated injected commit misses name a clean opener without redispatch', async () => {
  // This injects the missed-settlement boundary, not a native verdict.
  const seed = randomInt(MAX_SWEEP_START + 1);
  const width = sweepCount(seed, LYRIC_TOOL_SCHEMAS.lyric_sweep.count);
  console.log(JSON.stringify({ sweep_repeat_miss_seed: seed, width }));
  const request = {};
  const seen = [];
  const directory = mkdtempSync(path.join(tmpdir(), 'b2-repeat-miss-'));
  try {
    const sessions = new WorkflowSessions({
      store: new JobStore(directory),
      drawSweepStart: () => seed,
      execute: async (session, tool, args) => {
        seen.push({ tool, args: structuredClone(args) });
        const misses = (session.sweep_pass?.misses ?? 0) + 1;
        return {
          session: { ...session, sweep_pass: { ...session.sweep_pass, misses } },
          result: {
            content: [
              {
                type: 'text',
                text: JSON.stringify({
                  exit_code: 4,
                  sweep_pass: 'missed_commit',
                }),
              },
            ],
          },
        };
      },
    });
    const sid = sessions.open('lyrics', { phase: 'create' }).session_id;
    const oldSong = sessions.store.get(sid).response.body.session.song;
    const pending = sessions.submit(sid, 'lyrics', 'lyric_sweep', request);
    await sessions.active.get(pending.operation_id);
    const first = sessions.status(pending.operation_id, 'lyrics', { deliver: true });
    assert.deepEqual(first.outcome.call, {
      tool: 'resume_operation',
      args: { operation_id: pending.operation_id },
    });
    const resumed = sessions.resume(first.operation_id, 'lyrics');
    await sessions.active.get(resumed.operation_id);
    const done = sessions.status(resumed.operation_id, 'lyrics', { deliver: true });
    const opener = done.outcome.call;
    assert.deepEqual(opener, { tool: 'begin_lyrics', args: { phase: 'create' } });
    assert.equal(done.retry_after_seconds, undefined);
    assert.equal(done.resumable, false);
    assert.equal(done.session_id, undefined);
    const countBeforeBlockedResume = sessions.store.records.size;
    const stoppedBeforeBlockedResume = sessions.store.get(done.operation_id);
    const stillStopped = sessions.resume(done.operation_id, 'lyrics');
    assert.equal(stillStopped.operation_id, done.operation_id);
    assert.deepEqual(stillStopped.outcome.call, opener);
    assert.equal(stillStopped.resumable, false);
    const server = await buildWorkflowServer({ domain: 'lyrics', sessions });
    const [serverLink, clientLink] = InMemoryTransport.createLinkedPair();
    const client = new Client({ name: 'b2-blocked-resume', version: '1' });
    try {
      await server.connect(serverLink);
      await client.connect(clientLink);
      const attempt = await client.callTool({
        name: 'resume_operation',
        arguments: { operation_id: done.operation_id },
      });
      assert(!attempt.isError, JSON.stringify(attempt));
      assert.equal(attempt.structuredContent.operation_id, done.operation_id);
      assert.deepEqual(attempt.structuredContent.outcome.call, opener);
      assert.equal(attempt.structuredContent.resumable, false);
    } finally {
      await client.close();
      await server.close();
    }
    assert.equal(sessions.store.records.size, countBeforeBlockedResume);
    assert.deepEqual(sessions.store.get(done.operation_id), stoppedBeforeBlockedResume);
    assert.equal(seen.length, 2);
    const fresh = sessions.open('lyrics', opener.args);
    const saved = sessions.store.get(fresh.operation_id).response.body.session;
    assert.notEqual(saved.song, oldSong);
    assert.equal(saved.sweep_pass, undefined);
    assert.equal(seen.length, 2);
    assert.deepEqual(seen[0], seen[1]);
    assert.equal(seen[1].args.want, undefined);
  } finally {
    rmSync(directory, { recursive: true, force: true });
  }
});

test('B2 admits the genuine first witness and continues a damaged public empty receipt', async () => {
  const schema = LYRIC_TOOL_SCHEMAS.lyric_sweep.count;
  // Width one terminates at its first empty window. Draw a non-unit width
  // for the continuing branch without choosing a particular accepted seed.
  const draws = Array.from({ length: schema.maxValue }, () => randomInt(MAX_SWEEP_START + 1));
  const seed = draws.find((candidate) => sweepCount(candidate, schema) > schema.minValue);
  assert.notEqual(seed, undefined, JSON.stringify({ sweep_width_draws: draws }));
  const width = sweepCount(seed, schema);
  console.log(JSON.stringify({ sweep_positive_native_seed: seed, width }));
  const dir = mkdtempSync(path.join(tmpdir(), 'b2-native-witness-'));
  try {
    const sessions = new WorkflowSessions({
      store: new JobStore(dir),
      drawSweepStart: () => seed,
    });
    const opening = sessions.open('lyrics', { phase: 'create' });
    const queued = sessions.submit(opening.session_id, 'lyrics', 'lyric_sweep', {});
    await sessions.active.get(queued.operation_id);
    const receipt = sessions.status(queued.operation_id, 'lyrics', { deliver: true });
    const verdict = verdictOf(receipt.tool_result);
    assert.equal(verdict.exit_code, 0);
    assert(verdict.accepted_shown?.length);
    // A successful ordinary sweep advertises its next call in the tool
    // verdict; the session receipt need not duplicate it at top level.
    const plan = verdict.outcome?.call;
    assert.equal(plan?.tool, 'lyric_plan', receiptReport(receipt));
    assert.equal(plan.args.seed, verdict.accepted_shown[0]);
    const own = sessions.store.get(queued.operation_id).response.body.session.sweep_evidence;
    assert.equal(own.witness.witnessed, true);
    assert(own.witness.index > 0);
    const pendingPlan = sessions.submit(receipt.session_id, 'lyrics', plan.tool, plan.args);
    await sessions.wait(pendingPlan.operation_id);
    const planned = sessions.status(pendingPlan.operation_id, 'lyrics', { deliver: true });
    assert.equal(verdictOf(planned.tool_result)?.exit_code, 0, receiptReport(planned));

    // Use the program's actual first-witness index to fix the size of the
    // no-hit panel. It includes a real planned setting, not only refusals.
    const length = Math.max(2, own.witness.index);
    console.log(JSON.stringify({ sweep_empty_damage_seed: seed, width, length }));
    const empty = new WorkflowSessions({
      store: new JobStore(path.join(dir, 'empty-damage')),
      drawSweepStart: () => seed,
      sweepPassFixture: () => ({ length, cutAfter: null, induceNoHit: true }),
    });
    const started = empty.open('lyrics', { phase: 'create' });
    const issued = empty.submit(started.session_id, 'lyrics', 'lyric_sweep', {});
    await empty.wait(issued.operation_id);
    const finished = empty.status(issued.operation_id, 'lyrics', { deliver: true });
    const v = verdictOf(finished.tool_result);
    assert.equal(v?.sweep_pass, 'empty', receiptReport(finished));
    assert(v.catalog_sweep.planned_settings > 0, receiptReport(finished));
    const saved = empty.store.get(issued.operation_id).response.body.session.sweep_pass;
    assert.equal(saved.cursor, null);
    assert.equal(saved.stopped, undefined);
    const adjacent = { tool: 'lyric_sweep', args: { seed_from: nextSweepStart(seed + width) } };
    assert.deepEqual(finished.outcome.call, adjacent);
    removePublicSweepVerdict(empty.store, issued.operation_id);
    const damaged = empty.status(issued.operation_id, 'lyrics', { deliver: true });
    assert.deepEqual(damaged.outcome.call, adjacent, receiptReport(damaged));
    const admitted = empty.submit(
      damaged.session_id,
      'lyrics',
      damaged.outcome.call.tool,
      damaged.outcome.call.args
    );
    assert.notEqual(admitted.operation_id, issued.operation_id);
    const nextRecord = empty.store.get(admitted.operation_id);
    assert.equal(nextRecord.intent.continuation_id, issued.operation_id);
    assert.equal(nextRecord.intent.effective_seed_from, nextSweepStart(seed + width));
    assert.equal(nextRecord.intent.effective_count, width);
    await empty.wait(admitted.operation_id);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('a supplied automatic sweep keeps independent stock no-hit wording and has no B2 intent', async () => {
  const seed = randomInt(MAX_SWEEP_START + 1);
  const schema = LYRIC_TOOL_SCHEMAS.lyric_sweep;
  const width = sweepCount(seed, schema.count);
  // Draw within the smallest supported line domain to bound both genuine
  // stock sweeps; the ceiling predicate is computed, not a picked value.
  const lines = randomInt(LINES_FLOOR, Math.min(MAX_WRITE_LINES, LINES_FLOOR + 1) + 1);
  const request = { lines, want: [`lines>=${MAX_WRITE_LINES + 1}`] };
  console.log(JSON.stringify({ supplied_stock_seed: seed, width, lines }));
  const base = mkdtempSync(path.join(tmpdir(), 'b2-supplied-stock-'));
  const exact = (v) => ({
    exit_code: v.exit_code,
    report: v.report,
    meaning: v.meaning,
    refusal: v.refusal,
    outcome: v.outcome,
    catalog_sweep: v.catalog_sweep,
    planner_refusals: v.planner_refusals,
    more_planner_refusals: v.more_planner_refusals,
  });
  try {
    const baseline = new WorkflowSessions({ store: new JobStore(path.join(base, 'baseline')) });
    const baseSession = baseline.fresh('lyrics', { phase: 'create' });
    // There is no HTTP/WorkflowSessions operation or private B2 admission
    // here. This separately invokes the existing stock tool projection.
    const unmodified = await withExecutionContext(
      {
        originalSweep: request,
        originalLyricArgs: request,
      },
      () => executeNative(baseSession, 'lyric_sweep', { ...request, seed_from: seed, count: width })
    );
    const old = verdictOf(unmodified.result);
    assert.equal(old.exit_code, 2);
    assert.equal(old.sweep_pass, undefined);

    const active = new WorkflowSessions({
      store: new JobStore(path.join(base, 'active')),
      drawSweepStart: () => seed,
      sweepPassFixture: () => {
        throw new Error('supplied field entered B2');
      },
      execute: (session, tool, args) => {
        assert.equal(requestContext().sweepAdmission, undefined);
        assert.deepEqual(args, { ...request, seed_from: seed, count: width });
        return executeNative(session, tool, args);
      },
    });
    const opening = active.open('lyrics', { phase: 'create' });
    const pending = active.submit(opening.session_id, 'lyrics', 'lyric_sweep', request);
    await active.active.get(pending.operation_id);
    const stored = active.store.get(pending.operation_id);
    assert.equal(stored.intent.sweep_pass_admission, undefined);
    assert.equal(stored.response.body.session.sweep_pass, undefined);
    assert.deepEqual(exact(verdictOf(stored.response.body.result)), exact(old));
  } finally {
    rmSync(base, { recursive: true, force: true });
  }
});

test('a supplied sweep with exhausted stock damage keeps its raw fault and no B2 retry', async () => {
  // Induced unusable receipt (not a native no-hit result); exercise the
  // existing one B3 replacement, not a new B2 retry.
  const seed = randomInt(MAX_SWEEP_START + 1);
  const width = sweepCount(seed, LYRIC_TOOL_SCHEMAS.lyric_sweep.count);
  const stock = {
    exit_code: 2,
    sweep_outcome: 'arguments refused',
    catalog_sweep: { settings: width, planned_settings: width },
    report: 'Induced existing stock damage control.',
  };
  const recordResult = { content: [{ type: 'text', text: JSON.stringify(stock) }] };
  const request = { want: [`lines>=${MAX_WRITE_LINES + 1}`] };
  const dir = mkdtempSync(path.join(tmpdir(), 'b2-stock-fault-'));
  let dispatched = 0;
  console.log(JSON.stringify({ supplied_stock_fault_seed: seed, width }));
  try {
    const sessions = new WorkflowSessions({
      store: new JobStore(dir),
      drawSweepStart: () => seed,
      sweepPassFixture: () => {
        throw new Error('supplied fault entered B2');
      },
      execute: async (session, tool, args) => {
        assert.equal(requestContext().sweepAdmission, undefined);
        assert.equal(tool, 'lyric_sweep');
        assert.deepEqual(args.want, request.want);
        dispatched += 1;
        return { session, result: structuredClone(recordResult) };
      },
    });
    const first = sessions.open('lyrics', { phase: 'create' });
    const a = sessions.submit(first.session_id, 'lyrics', 'lyric_sweep', request);
    await sessions.active.get(a.operation_id);
    const prior = sessions.status(a.operation_id, 'lyrics', { deliver: true });
    assert.equal(prior.outcome.call.tool, 'lyric_sweep');
    assert.deepEqual(prior.outcome.call.args.want, request.want);
    const b = sessions.submit(prior.session_id, 'lyrics', 'lyric_sweep', prior.outcome.call.args);
    await sessions.active.get(b.operation_id);
    const ended = sessions.status(b.operation_id, 'lyrics', { deliver: true });
    const saved = sessions.store.get(b.operation_id);
    assert.equal(saved.intent.sweep_original_given, true);
    assert.equal(saved.intent.sweep_pass_admission, undefined);
    assert.deepEqual(saved.response.body.result, recordResult);
    assert.deepEqual(verdictOf(ended.tool_result), stock);
    assert.equal(ended.outcome?.call, undefined);
    assert.equal(dispatched, 2);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('the maximum actual manifest extent is a real sized completion and reopens', async () => {
  // Sizing only: no synthetic counts are asserted as real search evidence.
  const extent = await sweepPassEvidenceSizing();
  const width = sweepCount(extent.seed, LYRIC_TOOL_SCHEMAS.lyric_sweep.count);
  console.log(JSON.stringify({ sizingOnly: true, width, ...extent }));
  const bytes = Buffer.alloc(extent.windowBytes);
  for (let i = 0; i < bytes.length; i += extent.entryBytes) {
    bytes[i] = 2;
    bytes[i + 1] = width;
    bytes[i + 2] = width;
    bytes[i + 3] = 0;
  }
  const packed = bytes.toString('base64');
  assert.equal(Buffer.byteLength(packed), extent.encodedWindowBytes);
  assert(extent.maximumPackedBytes < JOB_STORE_WIRE_LIMITS.checkpointBytes);
  const dir = mkdtempSync(path.join(tmpdir(), 'b2-sized-save-'));
  try {
    const store = new JobStore(dir, SESSION_STORE_LIMITS);
    const sessions = new WorkflowSessions({ store });
    const session = sessions.fresh('lyrics', { phase: 'create' });
    const id = randomBytes(32).toString('hex');
    const root = randomBytes(32).toString('hex');
    const expected = requestDigest({});
    const ordinal = extent.windows - 1;
    const closed = Array.from({ length: extent.windows }, (_, i) => {
      const identity = requestDigest([root, i, extent.seed, width]);
      return {
        version: 1,
        identity,
        index: extent.settings,
        packed,
        witnessed: false,
        proof: requestDigest([identity, extent.settings, packed]),
      };
    });
    session.sweep_pass = {
      root,
      window: ordinal,
      cursor: null,
      width,
      resetUsed: false,
      misses: 0,
      operation: id,
      completedWindows: closed,
      expected,
      stopped: true,
      branch: 'empty',
    };
    const last = closed.at(-1);
    assert.equal(
      applyNativeSweepRows({
        prefix: { index: last.index, packed: last.packed },
        record: {
          version: 1,
          scope: last.identity,
          first: last.index,
          rows: [[2, width, width, 0]],
        },
        identity: last.identity,
        hash: requestDigest,
        width,
        settingCount: extent.settings,
      }),
      null,
      'the first row outside the compiled manifest may never fit'
    );
    const shape = {
      exit_code: 2,
      sweep_pass: 'empty',
      catalog_sweep: { settings: extent.settings, planned_settings: extent.settings },
      outcome: {
        kind: 'next_call',
        by: 'writer',
        call: { tool: 'begin_lyrics', args: { phase: 'create' } },
      },
    };
    const bodyFor = (report) =>
      sweepCompletionBody(
        session,
        { content: [{ type: 'text', text: JSON.stringify({ ...shape, report }) }] },
        null
      );
    const intent = {
      request_id: id,
      integration: 'chatgpt-v1',
      action: { tool: 'lyric_sweep', arguments: {}, resumed: false },
      effective_seed_from: extent.seed,
      effective_count: width,
      sweep_pass_admission: {
        version: 1,
        root,
        window: ordinal,
        resetUsed: false,
        sourceOperation: null,
        submitted: expected,
        seed: extent.seed,
        width,
      },
    };
    store.begin(id, intent, {}, { session });
    const pending = store.get(id);
    const pendingBytes = store.sizeOf(id);
    // Only storage timing: fill the existing legal report string, without
    // claiming any full-length native report or manufactured search evidence.
    const deficit =
      JOB_STORE_WIRE_LIMITS.responseBytes - Buffer.byteLength(JSON.stringify(bodyFor('')));
    assert(deficit > 0);
    const body = bodyFor('x'.repeat(deficit));
    assert.equal(Buffer.byteLength(JSON.stringify(body)), JOB_STORE_WIRE_LIMITS.responseBytes);
    assert(
      pendingBytes + JOB_STORE_WIRE_LIMITS.responseBytes <= JOB_STORE_WIRE_LIMITS.maxRecordBytes
    );
    const tooLarge = bodyFor('x'.repeat(deficit + 1));
    assert.equal(
      Buffer.byteLength(JSON.stringify(tooLarge)),
      JOB_STORE_WIRE_LIMITS.responseBytes + 1
    );
    assert.throws(
      () => store.complete(id, 200, tooLarge),
      (error) => error.code === 'JOB_PAYLOAD_TOO_LARGE'
    );
    assert.deepEqual(
      store.get(id),
      pending,
      'an oversized response cannot advance the pending receipt'
    );
    const reserve = createSweepSaveReserve({
      floorMs: toolDeliveryReserveMs(TOOL_BUDGET_MS),
      now: () => performance.now(),
    });
    const began = reserve.start();
    store.complete(id, 200, body);
    const observed = reserve.committed(began);
    const size = statSync(path.join(dir, id + '.json')).size;
    const reopened = new JobStore(dir, SESSION_STORE_LIMITS).get(id);
    assert.equal(reopened.state, 'completed');
    assert.deepEqual(reopened.response.body, body);
    assert.equal(Buffer.byteLength(JSON.stringify(reopened)), size);
    assert(size <= JOB_STORE_WIRE_LIMITS.maxRecordBytes);
    assert(Buffer.byteLength(JSON.stringify(body)) <= JOB_STORE_WIRE_LIMITS.responseBytes);
    assert(reserve.allowance() >= observed);
    assert(
      reserve.admissionAllowance({
        callMs: TOOL_BUDGET_MS,
        unitMs: sweepWholeUnitMs,
      }) <=
        TOOL_BUDGET_MS - sweepWholeUnitMs
    );
    console.log(
      JSON.stringify({
        sizingOnly: true,
        recordBytes: size,
        pendingBytes,
        responseBytes: JOB_STORE_WIRE_LIMITS.responseBytes,
        observeMs: observed,
      })
    );

    // This separate route check uses the sized terminal receipt; it is not
    // a claim that the sized search evidence was produced by the planner.
    removePublicSweepVerdict(store, id);
    const terminal = sessions.status(id, 'lyrics', { deliver: true });
    assert.deepEqual(terminal.outcome.call, { tool: 'begin_lyrics', args: { phase: 'create' } });
    const clean = sessions.open('lyrics', terminal.outcome.call.args);
    assert.notEqual(store.get(clean.operation_id).response.body.session.song, session.song);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('releasing a coordinate clears exactly its sticky state on successor admission', () => {
  const draw = randomInt(MAX_SWEEP_START + 1);
  const seed_from = randomInt(MAX_SWEEP_START + 1);
  const count = sweepCount(seed_from, LYRIC_TOOL_SCHEMAS.lyric_sweep.count);
  console.log(JSON.stringify({ supplied_coordinate_draw: draw, seed_from, count }));
  let chain = startSuppliedSweep({ seed_from, count }, ['seed_from', 'count'], draw);
  const session = {
    drawn_sweep_start: seed_from,
    sweep_start_origin: 'given',
    given_sweep_count: count,
  };
  for (const key of chain.order) {
    chain = releaseSuppliedUnit(chain);
    assert(!Object.hasOwn(suppliedSweepArgs(chain), key));
    assert.deepEqual(chain.resetCoordinates, [key]);
    if (key === 'seed_from') assert.equal(session.drawn_sweep_start, seed_from);
    else assert.equal(session.given_sweep_count, count);
    chain = applySuppliedCoordinateRelease(session, chain);
    assert.deepEqual(chain.resetCoordinates, []);
    if (key === 'seed_from') assert.equal(session.drawn_sweep_start, undefined);
    else assert.equal(session.given_sweep_count, undefined);
  }
  assert.deepEqual(suppliedSweepArgs(chain), {});
  assert.deepEqual(session, { sweep_start_origin: 'drawn' });
});

// The two supplied searches share the existing native-test wall allowance.
const SUPPLIED_TEST_MS = 280_000;
let suppliedTestEnd;
const suppliedDeadline = () => (suppliedTestEnd ??= performance.now() + SUPPLIED_TEST_MS);

test('served supplied search releases two requirements before the existing pass and its two endings', async (t) => {
  const finishBy = suppliedDeadline();
  async function bounded(label, work, deadline = finishBy) {
    const elapsedLimit = Math.floor(deadline - performance.now());
    assert(elapsedLimit > 0, `served sweep deadline exhausted before ${label}`);
    let timer;
    const started = performance.now();
    try {
      return await Promise.race([
        Promise.resolve().then(work),
        new Promise((_, reject) => {
          timer = setTimeout(
            () => reject(new Error(`${label} did not return within ${elapsedLimit}ms`)),
            elapsedLimit
          );
        }),
      ]);
    } finally {
      clearTimeout(timer);
      t.diagnostic(`${label}: ${(performance.now() - started).toFixed(1)}ms`);
    }
  }
  let seed = randomInt(MAX_SWEEP_START + 1);
  const width = LYRIC_TOOL_SCHEMAS.lyric_sweep.count.minValue;
  // Two individually valid predicates cannot both hold. Width one isolates
  // the releases from the independent repeat-window and cut parity tests.
  const upper = Math.min(MAX_WRITE_LINES - 1, LINES_FLOOR + 1);
  const request = { count: width, want: [`lines<=${upper}`, `lines>=${upper + 1}`] };
  // Draw within the stratum that releases count first so the incompatible
  // predicates remain in force for the second native supplied window.
  const keys = [...Object.keys(LYRIC_TOOL_SCHEMAS.lyric_sweep)];
  const startDraw = randomInt(Math.floor(MAX_SWEEP_START / 2)) * 2 + 1;
  const orderDraw = [startDraw, startDraw + 1].find(
    (draw) => startSuppliedSweep(request, keys, draw).order[0] === 'count'
  );
  assert.notEqual(orderDraw, undefined);
  const dir = mkdtempSync(path.join(tmpdir(), 'supplied-served-chain-'));
  const openArgs = { phase: 'create' };
  // Find a genuine width-one witness instead of assuming every drawn start
  // yields one. Use a bounded set of unduplicated program coordinates.
  const control = new WorkflowSessions({
    store: new JobStore(path.join(dir, 'control')),
    drawSweepStart: () => seed,
    drawSweepCount: () => width,
  });
  try {
    let witness;
    for (let attempt = 0; attempt < SWEEP_EPISODE_MAX_WINDOWS; attempt++) {
      const beginning = control.open('lyrics', openArgs);
      const sample = control.submit(beginning.session_id, 'lyrics', 'lyric_sweep', {});
      await bounded(`control sweep ${attempt + 1} (start ${seed})`, () =>
        control.wait(sample.operation_id)
      );
      const base = control.store.get(sample.operation_id).response.body;
      const observed = base.session.sweep_evidence?.witness;
      if (verdictOf(base.result)?.exit_code === 0 && observed?.witnessed && observed.index > 0) {
        witness = observed;
        break;
      }
      seed = nextSweepStart(seed + width);
    }
    assert(witness, 'no authentic width-one control witness in the bounded panel');
    // A two-setting minimum keeps the existing bounded panel nontrivial.
    const minimumPanel = 2;
    const length = Math.max(minimumPanel, witness.index);
    console.log(
      JSON.stringify({
        supplied_seed: seed,
        orderDraw,
        width,
        upper,
        witness: witness.index,
        length,
      })
    );
    for (const induceNoHit of [false, true])
      await t.test(
        induceNoHit
          ? 'authentic empty final link opens a clean session'
          : 'authentic final link admits the plan',
        async () => {
          const store = new JobStore(path.join(dir, String(induceNoHit)));
          let dispatches = 0;
          let suppliedPanels = 0;
          const sessions = new WorkflowSessions({
            store,
            drawSweepStart: () => seed,
            drawSweepCount: () => width,
            drawSuppliedSweepOrder: () => orderDraw,
            sweepPassFixture: Object.assign(() => ({ length, cutAfter: null, induceNoHit }), {
              suppliedPanel: ({ size }) => {
                assert(length <= size, 'panel stays within the compiled settings');
                suppliedPanels += 1;
                return length;
              },
            }),
            execute: (...args) => {
              dispatches += 1;
              return executeNative(...args);
            },
          });
          const branch = induceNoHit ? 'empty final link' : 'kept final link';
          const server = await bounded(`${branch}: build server`, () =>
            buildWorkflowServer({ domain: 'lyrics', sessions })
          );
          const [a, b] = InMemoryTransport.createLinkedPair();
          const client = new Client({ name: 'supplied-served-chain', version: '1' });
          try {
            await bounded(`${branch}: connect server`, () => server.connect(a));
            await bounded(`${branch}: connect client`, () => client.connect(b));
            const call = async (name, args, label = name) => {
              const out = await bounded(`${branch}: ${label}`, () =>
                client.callTool({ name, arguments: args })
              );
              assert(out.structuredContent, JSON.stringify(out));
              return out.structuredContent;
            };
            async function follow(session_id, { tool, args }) {
              const label = `${tool} #${dispatches + 1} ${JSON.stringify(args)}`;
              t.diagnostic(`${branch}: submitting ${label}`);
              const pending = await call(tool, { ...args, session_id }, `admit ${label}`);
              assert(pending.operation_id, receiptReport(pending));
              await bounded(`${branch}: settle ${label}`, () =>
                sessions.wait(pending.operation_id)
              );
              return call('get_operation', { operation_id: pending.operation_id }, `read ${label}`);
            }
            const starting = await call('begin_lyrics', openArgs);
            const first = await follow(starting.session_id, { tool: 'lyric_sweep', args: request });
            const admitted = store.get(first.operation_id);
            assert.equal(admitted.intent.supplied_sweep_draw, orderDraw);
            assert.deepEqual(admitted.response.body.session.supplied_sweep.order, [
              'count',
              'want',
            ]);
            assert.equal(admitted.intent.sweep_pass_admission, undefined);
            const fields = admitted.response.body.session.supplied_sweep.order;
            assert.equal(first.sweep_chain_stop, 'window', receiptReport(first));
            assert.deepEqual(new Set(first.kept_fields), new Set(fields));
            assert.deepEqual(first.released_fields, []);
            assert.equal(first.completed_windows, 1);
            assert.equal(verdictOf(first.tool_result)?.exit_code, 2);

            // Induce only the host latch, after authentic native completion.
            store.failure = 'test: unavailable storage';
            try {
              const latched = await call('get_operation', { operation_id: first.operation_id });
              assert.deepEqual(latched.outcome.call, {
                tool: 'get_operation',
                args: { operation_id: first.operation_id },
              });
              assert.match(latched.note, /Read this same operation.*do not resend the write/);
              assert.equal(latched.tool_result, undefined);
              assert.equal(latched.session_id, undefined);
            } finally {
              store.failure = null;
            }

            let cursor = first;
            let sweeps = 1;
            let released = [];
            for (const field of fields) {
              for (let n = 1; n < SWEEP_EPISODE_MAX_WINDOWS; n++) {
                assert.equal(cursor.sweep_chain_stop, 'window', receiptReport(cursor));
                assert.deepEqual(cursor.released_fields, released);
                assert.deepEqual(
                  new Set(cursor.kept_fields),
                  new Set(fields.filter((k) => !released.includes(k)))
                );
                assert.equal(cursor.completed_windows, sweeps);
                cursor = await follow(cursor.session_id, cursor.outcome.call);
                sweeps += 1;
              }
              released = [...released, field];
              assert.equal(cursor.sweep_chain_stop, 'released', receiptReport(cursor));
              assert.deepEqual(cursor.released_fields, released);
              assert.deepEqual(
                new Set(cursor.kept_fields),
                new Set(fields.filter((k) => !released.includes(k)))
              );
              assert.equal(cursor.completed_windows, sweeps);
              if (field === fields[0] && !induceNoHit) {
                const raw = verdictOf(cursor.tool_result);
                assert.notDeepEqual(raw.outcome.call, cursor.outcome.call);
                const saved = store.get(cursor.operation_id);
                assert(
                  saved.response.body.session.sweep_result,
                  'the real native proof must survive'
                );
                removePublicSweepVerdict(store, cursor.operation_id);
                const restored = await call(
                  'get_operation',
                  { operation_id: cursor.operation_id },
                  'read first release after losing its public projection'
                );
                assert.match(restored.note, /saved sweep result was intact/);
                assert.equal(restored.sweep_chain_stop, 'released');
                assert.deepEqual(restored.outcome.call, cursor.outcome.call);
                assert.deepEqual(verdictOf(restored.tool_result).outcome.call, raw.outcome.call);
                cursor = restored;
              }
              if (cursor.kept_fields.length) {
                cursor = await follow(cursor.session_id, cursor.outcome.call);
                sweeps += 1;
              }
            }
            assert.deepEqual(cursor.outcome.call, { tool: 'lyric_sweep', args: {} });
            let result = await follow(cursor.session_id, cursor.outcome.call);
            sweeps += 1;
            assert.equal(store.get(result.operation_id).intent.sweep_pass_admission.version, 1);
            while (result.outcome?.call?.tool === 'lyric_sweep') {
              assert(sweeps < suppliedSweepWindowLimit, receiptReport(result));
              result = await follow(result.session_id, result.outcome.call);
              sweeps += 1;
            }
            assert.equal(suppliedPanels, fields.length * SWEEP_EPISODE_MAX_WINDOWS);
            assert.equal(dispatches, sweeps);
            if (induceNoHit) {
              assert.deepEqual(result.outcome.call, { tool: 'begin_lyrics', args: openArgs });
              const opened = await call(result.outcome.call.tool, result.outcome.call.args);
              assert(opened.session_id && opened.session_id !== first.session_id);
            } else {
              const sweep = verdictOf(result.tool_result);
              assert.equal(sweep?.exit_code, 0, receiptReport(result));
              const planCall = result.outcome?.call ?? sweep.outcome?.call;
              assert.equal(planCall?.tool, 'lyric_plan', receiptReport(result));
              assert.equal(planCall.args.seed, sweep.accepted_shown[0]);
              const plan = await follow(result.session_id, planCall);
              assert.equal(verdictOf(plan.tool_result)?.exit_code, 0, receiptReport(plan));
            }
          } finally {
            const cleanupBy = performance.now() + 5_000;
            await Promise.all([
              bounded(`${branch}: close client`, () => client.close(), cleanupBy),
              bounded(`${branch}: close server`, () => server.close(), cleanupBy),
            ]);
          }
        }
      );
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('a served supplied window with zero planned settings advances from its admitted start', async (t) => {
  const directory = mkdtempSync(path.join(tmpdir(), 'supplied-all-planner-refused-'));
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  const originalSeed = randomInt(MAX_SWEEP_START + 1);
  const finishBy = suppliedDeadline();
  const panelSize = 2;
  const count = LYRIC_TOOL_SCHEMAS.lyric_sweep.count.minValue;
  const upper = Math.min(MAX_WRITE_LINES - 1, LINES_FLOOR + 1);
  const request = { count, want: [`lines<=${upper}`, `lines>=${upper + 1}`] };
  let drawn = originalSeed;
  const store = new JobStore(directory);
  const sessions = new WorkflowSessions({
    store,
    drawSweepStart: () => drawn,
    drawSweepCount: () => count,
    sweepPassFixture: Object.assign(() => false, { suppliedPanel: () => panelSize }),
  });
  const server = await buildWorkflowServer({ domain: 'lyrics', sessions });
  const [a, b] = InMemoryTransport.createLinkedPair();
  const client = new Client({ name: 'supplied-all-planner-refused', version: '1' });
  t.after(async () => {
    await client.close();
    await server.close();
  });
  await server.connect(a);
  await client.connect(b);
  const call = async (tool, args) => {
    const response = await client.callTool({ name: tool, arguments: args });
    assert(response.structuredContent, JSON.stringify(response));
    return response.structuredContent;
  };
  const collect = async (session_id, { tool, args }) => {
    const pending = await call(tool, { ...args, session_id });
    await sessions.wait(pending.operation_id);
    return call('get_operation', { operation_id: pending.operation_id });
  };
  const observed = [];
  let empty;
  let longestWindow = 0;
  const cleanupReserve = 5_000;
  async function through(deadline, label, work) {
    const remaining = Math.floor(deadline - performance.now());
    assert(remaining > 0, `supplied sample exhausted its budget before ${label}`);
    let timer;
    try {
      return await Promise.race([
        work(),
        new Promise((_, reject) => {
          timer = setTimeout(
            () => reject(new Error(`supplied sample cut during ${label}`)),
            remaining
          );
        }),
      ]);
    } finally {
      clearTimeout(timer);
    }
  }
  try {
    // Leave room for restoring and following the witness, and for cleanup.
    while (performance.now() + cleanupReserve + 2 * longestWindow < finishBy) {
      const startedAt = performance.now();
      const read = await through(
        finishBy - cleanupReserve - longestWindow,
        `native window ${drawn}`,
        async () => {
          const opened = await call('begin_lyrics', { phase: 'create' });
          return collect(opened.session_id, { tool: 'lyric_sweep', args: request });
        }
      );
      longestWindow = Math.max(longestWindow, performance.now() - startedAt);
      const record = store.get(read.operation_id);
      const raw = verdictOf(record.response.body.result);
      const eligible =
        raw?.exit_code === 2 &&
        raw.measurement_status === 'refused' &&
        raw.catalog_sweep?.settings === panelSize &&
        Number.isInteger(raw.catalog_sweep.planned_settings);
      observed.push([drawn, eligible ? raw.catalog_sweep.planned_settings : null]);
      if (eligible && raw.catalog_sweep.planned_settings === 0) {
        empty = { read, record, raw };
        break;
      }
      drawn = nextSweepStart(drawn + count);
    }
  } finally {
    t.diagnostic(
      JSON.stringify({
        originalSeed,
        request,
        panelSize,
        windowsObserved: observed.length,
        authenticatedCompleted: observed.filter(([, planned]) => planned != null).length,
        zeroPlanned: observed.filter(([, planned]) => planned === 0).length,
        observed,
      })
    );
  }
  assert(empty, 'bounded panel draw did not reach a zero-planned native window');
  const { read, record, raw } = empty;
  assert.equal(record.intent.effective_seed_from, drawn);
  assert.equal(record.intent.effective_count, count);
  assert.equal(Object.hasOwn(record.intent.action.arguments, 'seed_from'), false);
  assert.equal(raw.window, undefined);
  assert.notEqual(raw.outcome?.call?.args?.seed_from, nextSweepStart(drawn + count));
  assert.equal(read.sweep_chain_stop, 'window', receiptReport(read));
  assert.equal(read.completed_windows, 1);
  assert.deepEqual(read.outcome.call, {
    tool: 'lyric_sweep',
    args: { ...request, seed_from: nextSweepStart(drawn + count) },
  });
  assert.equal(record.response.body.session.sweep_result.kind, 'supplied_zero_planned');
  removePublicSweepVerdict(store, read.operation_id);
  const restored = await call('get_operation', { operation_id: read.operation_id });
  assert.deepEqual(restored.outcome, read.outcome);
  assert.equal(restored.completed_windows, 1);
  assert.equal(verdictOf(restored.tool_result).catalog_sweep.planned_settings, 0);
  const next = await through(finishBy - cleanupReserve, 'follow recorded successor', () =>
    collect(restored.session_id, restored.outcome.call)
  );
  const nextRecord = store.get(next.operation_id);
  assert.equal(nextRecord.intent.effective_seed_from, nextSweepStart(drawn + count));
  assert.equal(store.get(read.operation_id).successor_id, next.operation_id);
});

test('resuming a supplied operation uses its journaled release order without another draw', async () => {
  const dir = mkdtempSync(path.join(tmpdir(), 'supplied-resume-order-'));
  const seed = randomInt(MAX_SWEEP_START + 1);
  const args = {
    lines: LINES_FLOOR,
    want: [`lines>=${MAX_WRITE_LINES + 1}`],
    count: LYRIC_TOOL_SCHEMAS.lyric_sweep.count.minValue,
  };
  const orders = [];
  let draws = 0;
  const sessions = new WorkflowSessions({
    store: new JobStore(dir),
    drawSweepStart: () => seed,
    drawSuppliedSweepOrder: () => {
      draws += 1;
      return seed;
    },
    execute: async (session, tool, effective) => {
      assert.equal(session.supplied_sweep, undefined);
      const { session: hostSession } = sessions.record(requestContext().jobId, 'lyrics');
      orders.push([...hostSession.supplied_sweep.order]);
      if (orders.length === 1) {
        // Interrupt before native dispatch. No result or window is claimed.
        sessions.store.interrupt(requestContext().jobId, 'process_restarted');
        return {
          session,
          result: { content: [{ type: 'text', text: '{"sweep_pass":"custody","exit_code":4}' }] },
        };
      }
      return executeNative(session, tool, effective);
    },
  });
  try {
    const opening = sessions.open('lyrics', { phase: 'create' });
    const pending = sessions.submit(opening.session_id, 'lyrics', 'lyric_sweep', args);
    await sessions.wait(pending.operation_id);
    const interrupted = sessions.status(pending.operation_id, 'lyrics');
    assert.equal(interrupted.resumable, true, receiptReport(interrupted));
    assert.equal(interrupted.completed_windows, undefined);
    const next = sessions.resume(interrupted.operation_id, 'lyrics');
    await sessions.wait(next.operation_id);
    const receipt = sessions.status(next.operation_id, 'lyrics');
    assert.equal(receipt.sweep_chain_stop, 'window', receiptReport(receipt));
    assert.equal(draws, 1);
    assert.equal(orders.length, 2);
    assert.deepEqual(orders[0], orders[1]);
    assert.equal(receipt.completed_windows, 1);
    assert.deepEqual(receipt.released_fields, []);
    assert.deepEqual([...receipt.kept_fields].sort(), Object.keys(args).sort());
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('an authenticated completion at the global cap selects the clean opener', () => {
  const keys = [...Object.keys(LYRIC_TOOL_SCHEMAS.lyric_sweep)];
  const chain = startSuppliedSweep(
    { count: LYRIC_TOOL_SCHEMAS.lyric_sweep.count.minValue },
    keys,
    0
  );
  const limit = sweepChainLimit(keys, SWEEP_EPISODE_MAX_WINDOWS);
  const last = stepSuppliedWindow(
    { ...chain, completed: limit - 1 },
    0,
    SWEEP_EPISODE_MAX_WINDOWS,
    limit
  );
  assert.equal(last.chain.completed, limit);
  assert.equal(last.kind, 'limit');
  assert.deepEqual(last.call, { tool: 'begin_lyrics', args: { phase: 'create' } });
});

test('a real served named-pin refusal keeps raw correction and names one released pin', async () => {
  const seed = randomInt(MAX_SWEEP_START + 1);
  const candidates = await automaticFormCandidates({ seed_from: seed });
  const index = randomInt(candidates.length);
  const chosen = candidates[index];
  const invalid = Math.max(...candidates.map((entry) => entry.variant)) + candidates.length;
  const request = { catalog_form: chosen.id, catalog_variant: invalid };
  console.log(
    JSON.stringify({ served_pin_seed: seed, index, selected_variant: chosen.variant, ...request })
  );
  const dir = mkdtempSync(path.join(tmpdir(), 'supplied-served-refusal-'));
  const sessions = new WorkflowSessions({ store: new JobStore(dir), drawSweepStart: () => seed });
  const server = await buildWorkflowServer({ domain: 'lyrics', sessions });
  const [a, b] = InMemoryTransport.createLinkedPair();
  const client = new Client({ name: 'supplied-pin-refusal', version: '1' });
  try {
    await server.connect(a);
    await client.connect(b);
    const start = (await client.callTool({ name: 'begin_lyrics', arguments: { phase: 'create' } }))
      .structuredContent;
    const sent = (
      await client.callTool({
        name: 'lyric_sweep',
        arguments: { ...request, session_id: start.session_id },
      })
    ).structuredContent;
    await sessions.wait(sent.operation_id);
    const result = (
      await client.callTool({
        name: 'get_operation',
        arguments: { operation_id: sent.operation_id },
      })
    ).structuredContent;
    assert.equal(result.tool_error, true);
    assert.equal(result.sweep_chain_stop, 'refused', receiptReport(result));
    assert.equal(result.completed_windows, 0);
    assert.deepEqual(result.released_fields, ['catalog_variant']);
    assert.deepEqual(result.kept_fields, ['catalog_form']);
    const raw = result.tool_result.content
      .map((block) => {
        try {
          return JSON.parse(block.text);
        } catch {
          return null;
        }
      })
      .find((block) => block?.refused?.length);
    assert.deepEqual(raw?.outcome, { kind: 'decision', by: 'writer' });
    assert(raw.refused.some((row) => row.path === 'catalog_variant'));
    assert(result.tool_result.content.some((block) => block.text.includes('NEXT:')));
    assert.deepEqual(result.outcome.call, {
      tool: 'lyric_sweep',
      args: { catalog_form: chosen.id },
    });
    const successor = (
      await client.callTool({
        name: result.outcome.call.tool,
        arguments: { ...result.outcome.call.args, session_id: result.session_id },
      })
    ).structuredContent;
    await sessions.wait(successor.operation_id);
    assert.notEqual(successor.operation_id, result.operation_id);
    assert.deepEqual(
      sessions.store.get(successor.operation_id).intent.action.arguments,
      result.outcome.call.args
    );
  } finally {
    await client.close();
    await server.close();
    rmSync(dir, { recursive: true, force: true });
  }
});
