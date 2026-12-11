import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdtemp, mkdir, writeFile, copyFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import express from 'express';
import { ReaderJobStore } from './reader_job_store.js';
import {
  ReaderScheduler,
  packReaderPages,
  canonicalJSON,
  createCatalogResolver,
  semanticDeclarations,
} from './reader_scheduler.js';
import { createPythonBridge } from './python_bridge.js';
import { canonicalReaderQuery, canonicalReaderSigningInput } from './reader_protocol.js';
import { createReaderRouter, signReaderRequest } from './reader_routes.js';
import cutLinesHelper from '../scripts/_drawn_cut_lines.js';
import drawnLinesHelper from '../scripts/_drawn_lines.js';

const { cutLines } = cutLinesHelper;
const { drawnLines } = drawnLinesHelper;

const here = path.dirname(fileURLToPath(import.meta.url));
const secret = 'test-reader-private-secret-32bytes-only';
const sha = (bytes) => createHash('sha256').update(bytes).digest('hex');
const identity = {
  snapshot_id: 'a'.repeat(64),
  reading_unit_id: 'unit_one',
  reading_revision: 'revision_one',
  engine_commit: 'fixture',
};
const request = {
  contract_version: 1,
  snapshot_id: identity.snapshot_id,
  reading_unit_id: identity.reading_unit_id,
  reading_revision: identity.reading_revision,
  declaration_set: {},
  requested_layers: ['sound'],
};
const coverage = {
  certified: true,
  partial: false,
  requested_methods: 1,
  answered_methods: 1,
  refused_methods: 0,
  pending_methods: 0,
  not_requested_methods: 0,
  refused_obligations: [],
};

async function httpFixture({ admission } = {}) {
  const directory = await mkdtemp(path.join(tmpdir(), 'reader-http-'));
  const store = new ReaderJobStore({ directory });
  const app = express();
  app.use(
    express.json({
      verify: (req, _res, bytes) => {
        req.readerRawBody = Buffer.from(bytes);
      },
    })
  );
  app.use(
    createReaderRouter({
      admission,
      store,
      scheduler: { kick() {} },
      secret,
      site: 'library-test',
      resolveIdentity: async (input) => ({ ...identity, declaration_set: input.declaration_set }),
    })
  );
  const server = await new Promise((resolve) => {
    const listening = app.listen(0, '127.0.0.1', () => resolve(listening));
  });
  const origin = `http://127.0.0.1:${server.address().port}`;
  const call = async (
    method,
    route,
    {
      input,
      viewer = 'viewer-one',
      idempotency = 'request-one',
      job = '',
      capability = '',
      attempt = '',
      generation = '',
      headers: changes = {},
      signedBody,
    } = {}
  ) => {
    const body = input === undefined ? '' : JSON.stringify(input);
    const headers = signReaderRequest({
      secret,
      method,
      path: route,
      body: signedBody ?? body,
      site: 'library-test',
      viewer,
      job,
      capability,
      attempt,
      generation,
      idempotency: ['POST', 'DELETE'].includes(method) ? idempotency : '',
    });
    const response = await fetch(origin + route, {
      method,
      headers: { ...headers, ...changes, ...(body ? { 'content-type': 'application/json' } : {}) },
      ...(body ? { body } : {}),
    });
    const bytes = await response.text();
    return { status: response.status, body: JSON.parse(bytes), bytes, headers: response.headers };
  };
  return {
    store,
    call,
    close: async () => {
      await new Promise((resolve) => server.close(resolve));
      await rm(directory, { recursive: true, force: true });
    },
  };
}

test('portable signing input binds exact body, query, viewer and capability', () => {
  assert.equal(canonicalReaderQuery('?z=last&a=hello%20world'), 'a=hello+world&z=last');
  assert.throws(() => canonicalReaderQuery('?a=one&a=two'), /Repeated/);
  const bytes = canonicalReaderSigningInput({
    method: 'get',
    path: '/internal/reader/jobs/job?z=2&a=1',
    body_sha256: sha(''),
    capability_sha256: sha('cap'),
    site: 'site',
    viewer: 'viewer',
    time: 1770000000,
    nonce: '1'.repeat(32),
  });
  assert.equal(bytes.split('\n').length, 14);
  assert.equal(bytes.split('\n')[3], 'a=1&z=2');
  assert.equal(bytes.endsWith('\n'), false);
});

test('private route create is durable/idempotent and changed bodies or other viewers refuse', async () => {
  const f = await httpFixture();
  try {
    const created = await f.call('POST', '/internal/reader/jobs', { input: request });
    assert.equal(created.status, 202);
    assert.ok(created.body.capability);
    assert.equal('fence' in created.body.job, false);
    assert.equal('viewer' in created.body.job, false);
    const repeated = await f.call('POST', '/internal/reader/jobs', { input: request });
    assert.equal(repeated.status, 200);
    assert.equal(repeated.body.job.id, created.body.job.id);
    assert.equal(repeated.body.capability, created.body.capability);
    const changed = await f.call('POST', '/internal/reader/jobs', {
      input: { ...request, declaration_set: { voice: 'other' } },
    });
    assert.equal(changed.status, 409);
    const tampered = await f.call('POST', '/internal/reader/jobs', {
      input: request,
      signedBody: '{}',
    });
    assert.equal(tampered.status, 401);
    const privateRead = await f.call('GET', `/internal/reader/jobs/${created.body.job.id}`, {
      job: created.body.job.id,
      capability: created.body.capability,
      viewer: 'another-viewer',
    });
    assert.equal(privateRead.status, 404);
  } finally {
    await f.close();
  }
});

test('signed pull returns exact fixed-manifest hashes and refuses unreferenced pages', async () => {
  const f = await httpFixture();
  try {
    const created = await f.call('POST', '/internal/reader/jobs', { input: request });
    const { id } = created.body.job;
    const capability = created.body.capability;
    const lease = f.store.lease(id);
    const checkpoint = f.store.commitCheckpoint(id, lease.attempt, lease.fence, {
      cursor: { done: true },
      pages: [{ instances: [{ id: 'evidence_one', verdict: 'true' }] }],
      progress: {},
      coverage,
    });
    const partialHash = checkpoint.manifest_hash;
    const complete = f.store.complete(id, lease.attempt, lease.fence, {
      exhausted: true,
      census_reconciled: true,
      coverage,
      provider_calls: 0,
    });
    const binding = { job: id, capability };
    const manifest = await f.call(
      'GET',
      `/internal/reader/jobs/${id}/manifests/${complete.manifest_hash}`,
      binding
    );
    assert.equal(manifest.status, 200);
    assert.equal(sha(manifest.bytes), complete.manifest_hash);
    const refs = await f.call(
      'GET',
      `/internal/reader/jobs/${id}/manifests/${complete.manifest_hash}/pages?limit=250&offset=0`,
      binding
    );
    assert.equal(refs.status, 200);
    const ref = refs.body.page_refs[0];
    const page = await f.call(
      'GET',
      `/internal/reader/jobs/${id}/pages/${ref.sha256}?manifest=${complete.manifest_hash}`,
      binding
    );
    assert.equal(page.status, 200);
    assert.equal(sha(page.bytes), ref.sha256);
    assert.equal(page.body.instances[0].id, 'evidence_one');
    assert.equal(
      (await f.call('GET', `/internal/reader/jobs/${id}/manifests/${partialHash}`, binding)).status,
      200
    );
    assert.equal(
      (
        await f.call(
          'GET',
          `/internal/reader/jobs/${id}/pages/${'0'.repeat(64)}?manifest=${complete.manifest_hash}`,
          binding
        )
      ).status,
      404
    );
    assert.equal(
      (await f.call('GET', `/internal/reader/jobs/${id}/pages/${ref.sha256}`, binding)).status,
      400
    );
  } finally {
    await f.close();
  }
});

test('signed controls accept numeric bindings, reject stale new actions and replay deletion safely', async () => {
  const f = await httpFixture();
  try {
    const created = await f.call('POST', '/internal/reader/jobs', { input: request });
    const { id } = created.body.job;
    const binding = { job: id, capability: created.body.capability, attempt: 0, generation: 0 };
    assert.equal(
      (
        await f.call('POST', `/internal/reader/jobs/${id}/cancel`, {
          ...binding,
          idempotency: 'cancel-first',
        })
      ).status,
      200
    );
    assert.equal(
      (
        await f.call('POST', `/internal/reader/jobs/${id}/resume`, {
          ...binding,
          idempotency: 'resume-first',
        })
      ).status,
      202
    );
    const lease = f.store.lease(id);
    const repeat = await f.call('POST', `/internal/reader/jobs/${id}/resume`, {
      ...binding,
      idempotency: 'resume-first',
    });
    assert.equal(repeat.status, 202);
    assert.equal(repeat.body.job.attempt, lease.attempt);
    const stale = await f.call('POST', `/internal/reader/jobs/${id}/cancel`, {
      ...binding,
      idempotency: 'cancel-stale',
    });
    assert.equal(stale.status, 409);
    assert.equal(stale.body.error.code, 'STALE_ATTEMPT');
    const current = { ...binding, attempt: lease.attempt };
    assert.equal(
      (
        await f.call('POST', `/internal/reader/jobs/${id}/cancel`, {
          ...current,
          idempotency: 'cancel-current',
        })
      ).status,
      200
    );
    assert.equal(f.store.inspect(id).cancel_requested, true);
    f.store.pause(id, lease.attempt, lease.fence, {
      code: 'CANCELLED',
      message: 'Stopped at safe point.',
    });
    const deletion = { ...current, idempotency: 'delete-current' };
    assert.equal((await f.call('DELETE', `/internal/reader/jobs/${id}`, deletion)).status, 200);
    assert.equal((await f.call('DELETE', `/internal/reader/jobs/${id}`, deletion)).status, 200);
    const changed = await f.call('DELETE', `/internal/reader/jobs/${id}`, {
      ...deletion,
      input: { changed: true },
    });
    assert.equal(changed.status, 409);
  } finally {
    await f.close();
  }
});

test('page packing respects encoded UTF-8 bytes and 250 records', () => {
  const pages = packReaderPages(
    Array.from({ length: 501 }, (_, index) => ({ id: index, text: 'é' }))
  );
  assert.deepEqual(
    pages.map((page) => page.instances.length),
    [250, 250, 1]
  );
  assert.throws(() => packReaderPages([{ text: 'é'.repeat(2 * 1024 * 1024) }]), {
    code: 'RESOURCE_LIMIT',
  });
});

test('local catalog resolution verifies snapshot, registered paths, full revision and artifact bytes', async () => {
  const directory = await mkdtemp(path.join(tmpdir(), 'reader-pinned-catalog-'));
  try {
    await mkdir(path.join(directory, 'readings'));
    const source = {
      reading_unit_id: 'unit_one',
      language: 'fin',
      availability: 'readable',
      source_sha256: sha('original'),
      normalized_sha256: sha('Vaka vanha'),
      work_id: 'work_one',
      edition_id: 'edition_one',
      normalized_text: 'Vaka vanha',
      lines: [],
    };
    source.reading_revision = sha(canonicalJSON(source));
    const entry = {
      reading_unit_id: source.reading_unit_id,
      reading_revision: source.reading_revision,
      language: 'fin',
      availability: 'readable',
      path: 'readings/unit_one.json',
      source_sha256: sha('original'),
      normalized_sha256: sha(source.normalized_text),
      work_id: 'work_one',
      edition_id: 'edition_one',
    };
    const sourceBytes = JSON.stringify(source);
    const indexBytes = JSON.stringify({ readings: [entry] });
    await writeFile(path.join(directory, entry.path), sourceBytes);
    await writeFile(path.join(directory, 'index.json'), indexBytes);
    const manifest = {
      parser_version: 'fixture1',
      normalizer_version: 'fixture1',
      artifacts: {
        'index.json': sha(indexBytes),
        [entry.path]: sha(sourceBytes),
      },
    };
    manifest.snapshot_id = sha(canonicalJSON(manifest));
    await writeFile(path.join(directory, 'manifest.json'), JSON.stringify(manifest));
    const resolver = createCatalogResolver({
      directory,
      engineCommit: 'fixture',
      readerScheme: 'v2',
    });
    const input = {
      ...request,
      snapshot_id: manifest.snapshot_id,
      reading_revision: source.reading_revision,
    };
    assert.equal((await resolver.resolveSource(input)).source.normalized_text, 'Vaka vanha');
    assert.equal(
      (await resolver.resolveIdentity(input)).normalized_sha256,
      entry.normalized_sha256
    );
    await assert.rejects(resolver.resolveSource({ ...input, reading_revision: 'changed' }), {
      code: 'STALE_READING',
    });
    await writeFile(
      path.join(directory, entry.path),
      JSON.stringify({ ...source, normalized_text: 'tampered' })
    );
    await assert.rejects(resolver.resolveSource(input), { code: 'SNAPSHOT_CHANGED' });
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});

test('the create path verifies a large reading off the event loop, with the same refusals', async () => {
  const directory = await mkdtemp(path.join(tmpdir(), 'reader-large-catalog-'));
  try {
    await mkdir(path.join(directory, 'readings'));
    // About 30 MB of lines, as Kalevala's canonical reading is. Each row ends
    // on the same drawn line of 36 to 45 characters, after the row's number,
    // so the reading keeps its size.
    const drawn = drawnLines({ tag: 'reader-client/long-reading', n: 60, maxChars: 45 });
    const filler = drawn.lines.find((line) => line.length >= 36);
    assert.ok(
      filler,
      `a drawn line of 36 to 45 characters (corpus draw seed ${drawn.seed}, tag reader-client/long-reading)`
    );
    const lines = Array.from({ length: 200_000 }, (_, i) => ({
      kind: 'lyric',
      text: `${i} ${filler}`,
      row: i,
      ranges: [i, i + 64],
    }));
    const source = {
      reading_unit_id: 'unit_long',
      language: 'fin',
      availability: 'readable',
      source_path: 'corpus/library/long.txt',
      source_sha256: sha('original'),
      normalized_sha256: sha('long'),
      work_id: 'work_long',
      edition_id: 'edition_long',
      lines,
    };
    source.reading_revision = sha(canonicalJSON(source));
    const sourceBytes = JSON.stringify(source);
    assert.ok(sourceBytes.length > 20_000_000);
    const readingPath = 'readings/unit_long.json';
    const indexBytes = JSON.stringify({ readings: [] });
    await writeFile(path.join(directory, readingPath), sourceBytes);
    await writeFile(path.join(directory, 'index.json'), indexBytes);
    const manifest = {
      parser_version: 'fixture1',
      normalizer_version: 'fixture1',
      artifacts: { 'index.json': sha(indexBytes), [readingPath]: sha(sourceBytes) },
    };
    manifest.snapshot_id = sha(canonicalJSON(manifest));
    await writeFile(path.join(directory, 'manifest.json'), JSON.stringify(manifest));
    const resolver = createCatalogResolver({
      directory,
      engineCommit: 'fixture',
      readerScheme: 'v2',
    });
    const input = {
      contract_version: 1,
      snapshot_id: manifest.snapshot_id,
      reading_unit_id: 'unit_long',
      reading_revision: source.reading_revision,
      requested_layers: ['sound'],
    };
    await resolver.probe(); // the snapshot's index hash, outside the measurement
    // The longest gap between 5 ms ticks while each call runs.
    const lagDuring = async (fn) => {
      let last = performance.now();
      let worst = 0;
      const timer = setInterval(() => {
        const now = performance.now();
        worst = Math.max(worst, now - last);
        last = now;
      }, 5);
      const value = await fn();
      clearInterval(timer);
      return { value, worst: Math.max(worst, performance.now() - last) };
    };
    const onLoop = await lagDuring(() => resolver.resolveSource(input));
    const offLoop = await lagDuring(() => resolver.resolveIdentity(input));
    assert.equal(offLoop.value.normalized_sha256, source.normalized_sha256);
    assert.equal(offLoop.value.native_profile, 'fin');
    assert.deepEqual(await resolver.prepareRequest(input), input);
    assert.ok(
      offLoop.worst < onLoop.worst / 2 && offLoop.worst < 150,
      `create-path verification blocked the loop ${Math.round(offLoop.worst)} ms ` +
        `(the in-thread parse blocks ${Math.round(onLoop.worst)} ms)`
    );
    const { entry } = await resolver.resolveEntry(input);
    assert.equal(entry.lyric_lines, null, 'lines cross only for a pronunciation-bound reading');
    assert.equal(entry.lines, undefined);
    await assert.rejects(resolver.resolveIdentity({ ...input, reading_revision: 'changed' }), {
      code: 'STALE_READING',
    });
    // One byte of row 0's text changed (the digit 0 read as the letter O).
    const tampered = sourceBytes.replace('"text":"0 ', '"text":"O ');
    assert.notEqual(tampered, sourceBytes);
    await writeFile(path.join(directory, readingPath), tampered);
    await assert.rejects(resolver.resolveIdentity(input), { code: 'SNAPSHOT_CHANGED' });
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});

async function bridgeFixture() {
  const directory = await mkdtemp(path.join(tmpdir(), 'reader-shared-worker-'));
  const harnessDir = path.join(directory, 'lyric-harness');
  const mcpDir = path.join(directory, 'mcp');
  await mkdir(path.join(harnessDir, 'library'), { recursive: true });
  await mkdir(mcpDir);
  await copyFile(path.join(here, 'worker.py'), path.join(mcpDir, 'worker.py'));
  await writeFile(
    path.join(harnessDir, 'lyric_harness.py'),
    'import sys\ndef cli():\n print("writer answered", flush=True)\n return 0\n'
  );
  await writeFile(
    path.join(harnessDir, 'library', 'analysis.py'),
    `import time
class AnalysisSession:
 def __init__(self, source, declarations=None, requested=None, checkpoint=None, **kwargs):
  self.at = (checkpoint or {}).get('at',0)
 def step(self, **kwargs):
  self.at += 1
  time.sleep(.01)
  done = self.at >= 4
  coverage = {'certified':done,'partial':not done,'requested_methods':1,'answered_methods':int(done),'refused_methods':0,'pending_methods':int(not done),'not_requested_methods':0,'refused_obligations':[]}
  return {'checkpoint':{'at':self.at,'done':done},'records':[{'id':'evidence_'+str(self.at)}],'done':done,'provider_calls':0,'summary':{'coverage':coverage,'counters':{'candidates':self.at,'evidence_records':self.at}}}
`
  );
  const bridge = createPythonBridge({
    python: 'python3',
    harnessDir,
    workerPath: path.join(mcpDir, 'worker.py'),
    harnessEnv: () => ({ ...process.env, PYTHONDONTWRITEBYTECODE: '1' }),
    timeoutMs: 1000,
    maxOutputBytes: 1024 * 1024,
  });
  return {
    bridge,
    directory,
    close: async () => {
      await bridge.internals.kill();
      await rm(directory, { recursive: true, force: true });
    },
  };
}

test('reader fsync acknowledgement precedes yield and writing uses the same worker', async () => {
  const f = await bridgeFixture();
  try {
    let release;
    let reached;
    const gate = new Promise((resolve) => {
      release = resolve;
    });
    const checkpointReached = new Promise((resolve) => {
      reached = resolve;
    });
    const reader = f.bridge.runReaderLease(
      { source: { text: 'first\nsecond' }, lease_ms: 1000 },
      {
        onReaderCheckpoint: async () => {
          reached();
          await gate;
          return {};
        },
      }
    );
    await checkpointReached;
    const pid = f.bridge.internals.pid();
    const writer = f.bridge.runVerb(['grade']);
    release();
    const read = await reader;
    assert.equal(read.code, 0);
    assert.equal(read.reader_result.reason, 'YIELD');
    assert.equal((await writer).stdout.trim(), 'writer answered');
    assert.equal(f.bridge.internals.pid(), pid);
    assert.equal(f.bridge.capacity().admitted, 0);
  } finally {
    await f.close();
  }
});

test('durable scheduler completes without an open browser and preserves immutable pages', async () => {
  const f = await bridgeFixture();
  const store = new ReaderJobStore({ directory: path.join(f.directory, 'data') });
  const created = store.create({ viewer: 'viewer', idempotency_key: 'analyze', identity, request });
  const scheduler = new ReaderScheduler({
    store,
    bridge: f.bridge,
    resolveIdentity: async () => identity,
    resolveSource: async () => ({ source: { text: 'first\nsecond' } }),
  });
  try {
    await scheduler.pump();
    const complete = store.get(created.record.id, created.capability, 'viewer');
    assert.equal(complete.state, 'completed');
    const manifest = store.readManifest(complete.id, created.capability, 'viewer');
    assert.equal(manifest.provider_calls, 0);
    const refs = store.readManifestPage(complete.id, created.capability, 'viewer').page_refs;
    const evidence = refs.flatMap(
      (ref) => store.readPage(complete.id, ref.sha256, created.capability, 'viewer').instances
    );
    assert.deepEqual(
      evidence.map((row) => row.id),
      ['evidence_1', 'evidence_2', 'evidence_3', 'evidence_4']
    );
  } finally {
    scheduler.stop();
    await f.close();
  }
});

test('successful bounded leases requeue automatically until the whole traversal completes', async () => {
  const f = await bridgeFixture();
  const store = new ReaderJobStore({ directory: path.join(f.directory, 'data') });
  const created = store.create({ viewer: 'viewer', idempotency_key: 'analyze', identity, request });
  const scheduler = new ReaderScheduler({
    store,
    bridge: f.bridge,
    leaseMs: 5,
    resolveIdentity: async () => identity,
    resolveSource: async () => ({ source: { text: 'first\nsecond' } }),
  });
  try {
    scheduler.kick();
    const deadline = Date.now() + 5000;
    let complete;
    do {
      await new Promise((resolve) => setTimeout(resolve, 10));
      complete = store.get(created.record.id, created.capability, 'viewer');
    } while (complete.state !== 'completed' && Date.now() < deadline);
    assert.equal(complete.state, 'completed');
    assert.equal(complete.attempt, 4);
    assert.equal(complete.evidence_count, 4);
  } finally {
    scheduler.stop();
    await f.close();
  }
});

// A Library job created before the reader's word-cut release and still queued
// (or paused) after it carries pronunciation numbers counted under the
// earlier cut. The scheduler recomputes the identity, engine commit included,
// before every lease: the job is refused STALE_READING and never runs those
// numbers under the current reader, and its stored request and identity
// (declaration_hash included) are not rewritten. A NEW job made from the
// rebound choices has a different declaration_hash, as any changed
// declaration set does (src/library/analysis.js savedInterpretation).
test('a job queued across the word-cut release is refused, never run, never rewritten', async () => {
  const directory = await mkdtemp(path.join(tmpdir(), 'reader-cut-'));
  // `Up--up, up c d`, every word drawn (scripts/_drawn_cut_lines.js): the
  // standalone `up` is token 2 under the earlier cut and token 3 under the
  // current one.
  const { OH: line, up } = cutLines('reader-client/cut-lines');
  const choice = (token) => ({
    line,
    token,
    word: up,
    phones: ['AA1'],
    basis: 'declared',
    source: 'the singer',
  });
  const hash = (set) => sha(canonicalJSON(semanticDeclarations(set)));
  const legacySet = { pronunciations: [choice(2)] };
  const reboundSet = { pronunciations: [choice(3)] };
  const legacyRequest = { ...request, declaration_set: legacySet };
  const legacyIdentity = {
    ...identity,
    engine_commit: 'before-the-cut',
    declaration_hash: hash(legacySet),
  };
  const store = new ReaderJobStore({ directory });
  const created = store.create({
    viewer: 'viewer',
    idempotency_key: 'queued-before',
    identity: legacyIdentity,
    request: legacyRequest,
  });
  const before = structuredClone(store.inspect(created.record.id));
  let leases = 0;
  const scheduler = new ReaderScheduler({
    store,
    bridge: {
      capacity: () => ({ active: 0, admitted: 0, queued: 0 }),
      runReaderLease: async () => {
        leases++;
        throw new Error('must not run');
      },
    },
    resolveIdentity: async (input) => ({
      ...identity,
      engine_commit: 'after-the-cut',
      declaration_hash: hash(input.declaration_set),
    }),
    resolveSource: async () => ({ source: { text: line } }),
  });
  try {
    await scheduler.pump();
    const after = store.inspect(created.record.id);
    assert.equal(leases, 0);
    assert.equal(after.state, 'paused');
    assert.equal(after.reason.code, 'STALE_READING');
    assert.deepEqual(after.request, before.request);
    assert.deepEqual(after.identity, before.identity);
    assert.equal(after.identity.declaration_hash, hash(legacySet));
    // The rebound set is a different declaration set, so a new job has a
    // new identity; the stored one above keeps the old hash.
    assert.notEqual(hash(reboundSet), hash(legacySet));
  } finally {
    scheduler.stop();
    await rm(directory, { recursive: true, force: true });
  }
});

// #816 review: at a full store, lease() refused the whole queue when its head
// job's lease did not fit, and pump() let that refusal escape kick() as an
// unhandled rejection, which ends the process; a restart on the same store did
// it again. Dispatch now leases past a job that does not fit and retries it
// with backoff, and a refusal from the store is logged and retried.
const until = async (condition, label) => {
  const deadline = Date.now() + 5000;
  while (!condition()) {
    if (Date.now() > deadline) throw new Error(`timed out waiting for ${label}`);
    await new Promise((resolve) => setTimeout(resolve, 5));
  }
};
function dispatchProbe(store) {
  const ran = [];
  const scheduler = new ReaderScheduler({
    store,
    bridge: {
      capacity: () => ({ active: 0, admitted: 0, queued: 0 }),
      // Each lease ends at once as an interruption, which pauses its job.
      runReaderLease: async (input) => {
        ran.push(input.checkpoint?.job ?? 'fresh');
        return { code: 1, error_code: 'INTERRUPTED' };
      },
    },
    pollMs: 5,
    retryMaxMs: 20,
    resolveIdentity: async () => identity,
    resolveSource: async () => ({ source: { text: 'line' } }),
  });
  return { scheduler, ran };
}
async function watched(run) {
  const rejections = [];
  const logged = [];
  const onRejection = (reason) => rejections.push(reason);
  const log = console.error;
  process.on('unhandledRejection', onRejection);
  console.error = (...args) => logged.push(args.join(' '));
  try {
    await run(logged);
  } finally {
    console.error = log;
    process.off('unhandledRejection', onRejection);
  }
  assert.deepEqual(rejections, [], 'no dispatch failure escapes');
}
function pastReservation(store, viewer) {
  const job = store.create({ viewer, idempotency_key: viewer, identity, request });
  const lease = store.lease(job.record.id);
  store.commitCheckpoint(lease.id, lease.attempt, lease.fence, {
    cursor: { phase: 'pairs', job: viewer, frontier: 'x'.repeat(30_000) },
    pages: [{ instances: [{ id: viewer }] }],
    progress: {},
    coverage,
  });
  return { job, lease };
}

test('restarted at a full store, the scheduler dispatches past a job that does not fit and retries it', async () => {
  const directory = await mkdtemp(path.join(tmpdir(), 'reader-full-'));
  let clock = 1_800_000_000_000;
  const now = () => clock;
  const first = new ReaderJobStore({ directory, maxBytes: 2 * 1024 * 1024, now });
  // a: past its reservation, paused and resumed, the head of the queue; b:
  // past its reservation and running; c: inside its reservation, behind a.
  const a = pastReservation(first, 'a');
  first.pause(a.lease.id, a.lease.attempt, a.lease.fence);
  pastReservation(first, 'b');
  first.resume(a.job.record.id, a.job.capability, 'a', identity);
  const c = first.create({ viewer: 'c', idempotency_key: 'c', identity, request });
  const maxBytes = first.usage + first.slack;
  clock += 600_001;
  // The restart pauses b whatever the quota; then server_http.js kicks.
  const store = new ReaderJobStore({ directory, maxBytes, now });
  assert.ok(store.usage + store.slack > maxBytes, "b's pause stands over the full quota");
  const { scheduler, ran } = dispatchProbe(store);
  try {
    await watched(async (logged) => {
      scheduler.kick();
      await until(() => store.inspect(c.record.id).state === 'paused', 'c to run');
      assert.deepEqual(ran, ['fresh']);
      // a waits queued while nothing frees room, and dispatch keeps looking.
      await until(() => scheduler.retryMs === 20, 'the backoff to reach its cap');
      assert.equal(store.inspect(a.job.record.id).state, 'queued');
      assert.deepEqual(ran, ['fresh']);
      store.maxBytes += 8192;
      await until(() => store.inspect(a.job.record.id).state === 'paused', 'a to run');
      assert.deepEqual(ran, ['fresh', 'a']);
      assert.deepEqual(logged, []);
    });
  } finally {
    scheduler.stop();
    await rm(directory, { recursive: true, force: true });
  }
});

test('a dispatch refused while usage is recounted is logged and retried until counted', async () => {
  const directory = await mkdtemp(path.join(tmpdir(), 'reader-recount-'));
  let clock = 1_800_000_000_000;
  const store = new ReaderJobStore({ directory, now: () => clock });
  const a = pastReservation(store, 'a');
  const c = store.create({ viewer: 'c', idempotency_key: 'c', identity, request });
  clock += 600_001;
  // a's expired lease grows a record past its reservation: refused while
  // usage is unknown, so lease() refuses.
  store.usage = null;
  const { scheduler, ran } = dispatchProbe(store);
  try {
    await watched(async (logged) => {
      scheduler.kick();
      await until(() => logged.length >= 2, 'a refusal and its retry');
      assert.match(logged[0], /^\[reader\] dispatch refused: STORE_RECOUNTING$/);
      assert.equal(store.inspect(a.job.record.id).state, 'running');
      assert.equal(store.inspect(c.record.id).state, 'queued');
      assert.deepEqual(ran, []);
      assert.equal(await store.recount(), true);
      await until(() => store.inspect(c.record.id).state === 'paused', 'c to run');
      assert.deepEqual(ran, ['fresh']);
      assert.match(store.inspect(a.job.record.id).reason.message, /^Lease expired/);
    });
  } finally {
    scheduler.stop();
    await rm(directory, { recursive: true, force: true });
  }
});

test('private create awaits lazy admission before creating a job and releases its reservation', async () => {
  let enter, finish;
  const entered = new Promise((resolve) => {
    enter = resolve;
  });
  const ready = new Promise((resolve) => {
    finish = resolve;
  });
  let commits = 0,
    releases = 0;
  const f = await httpFixture({
    admission: {
      reserve: async () => {
        enter();
        await ready;
        return {
          commit() {
            commits++;
          },
          release() {
            releases++;
          },
        };
      },
    },
  });
  try {
    const response = f.call('POST', '/internal/reader/jobs', { input: request });
    await entered;
    assert.equal(f.store.records.size, 0);
    finish();
    assert.equal((await response).status, 202);
    assert.equal(commits, 1);
    assert.equal(releases, 1);
  } finally {
    finish();
    await f.close();
  }
});

test('private create does not queue when lazy admission fails and a later retry can recover', async () => {
  let failed = true;
  const f = await httpFixture({
    admission: {
      reserve: async () => {
        if (failed) throw Object.assign(Error('The Library could not answer.'), { status: 503 });
        return { commit() {}, release() {} };
      },
    },
  });
  try {
    assert.equal((await f.call('POST', '/internal/reader/jobs', { input: request })).status, 503);
    assert.equal(f.store.records.size, 0);
    failed = false;
    assert.equal((await f.call('POST', '/internal/reader/jobs', { input: request })).status, 202);
  } finally {
    await f.close();
  }
});
