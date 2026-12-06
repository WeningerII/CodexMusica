#!/usr/bin/env node
// Load the actual singleton RunStore before starting the actual HTTP server.
// These are synthetic retained cache records, not completed writing sessions.
// No test-only production switch, provider call or Python invocation is used.
import fs from 'node:fs';
import crypto from 'node:crypto';
import path from 'node:path';
import {
  queuePressure,
  memoryPublisher,
  draftJsonBytes,
  instrumentChildren,
  hasLyricRssOverlap,
  queuePressureDue,
} from './lyrics_capacity_queue.mjs';
import { RUNS, LYRIC_TOOL_SCHEMAS, lyricCapacity } from '../mcp/lyric_tools.js';
import {
  WORKER_STATE_BYTES,
  CONNECTOR_DECLARATION_BYTES,
  STATE_DECODED_BYTES,
  encodeState,
  decodeState,
  assertContinuationCapacity,
} from '../mcp/state_codec.js';
import { STATE_WIRE_BYTES } from '../mcp/payload_limits.js';

const [evidencePath, preparedPath, mode] = process.argv.slice(2);
if (!evidencePath || !preparedPath || (mode && mode !== '--prepare'))
  throw new Error('Usage: lyrics_capacity_server.mjs EVIDENCE_PATH PREPARED_PATH [--prepare]');

// INSTRUMENTATION ONLY (#612): nothing reads this to judge anything. The
// sampler (check_lyrics_capacity.py) reads Node's RSS from /proc, which cannot
// say WHAT grew. Once a second this process publishes its own
// process.memoryUsage() and the startup phase it is in, on its own clock, to a
// private file beside its evidence; the sampler copies the latest one into the
// peak sample, with its age. A failed write is counted, never thrown
// (memoryPublisher). No production module, route or limit changes.
const memory = memoryPublisher(path.join(path.dirname(evidencePath), 'node-memory.json'));
const enterPhase = memory.enterPhase;
if (mode !== '--prepare') setInterval(memory.publish, 1000).unref();
if (RUNS.size()) throw new Error('Capacity server requires its own empty RunStore');
const bytes = (value) => Buffer.byteLength(JSON.stringify(value));
const noise = (length) =>
  crypto
    .randomBytes(Math.ceil(length * 0.75))
    .toString('base64')
    .slice(0, length);
function maximum(accepts) {
  let lo = 1,
    hi = 2;
  if (!accepts(lo)) throw new Error('Missing finite positive draft schema bound');
  while (accepts(hi)) {
    lo = hi;
    hi *= 2;
    if (hi > 65536) throw new Error('Capacity fixture cannot derive a finite schema bound');
  }
  while (lo + 1 < hi) {
    const mid = Math.floor((lo + hi) / 2);
    if (accepts(mid)) lo = mid;
    else hi = mid;
  }
  return lo;
}
const draftSchema = LYRIC_TOOL_SCHEMAS.lyric_revise.draft;
const maxLines = maximum((n) => draftSchema.safeParse(Array(n).fill('x')).success);
const maxChars = maximum((n) => draftSchema.safeParse(['x'.repeat(n)]).success);
// THE DRAFTS FILL THE CACHE'S TEXT BUDGET, NOT THE SCHEMA'S ENVELOPE (#851).
// Until the line limit rose the two were one figure: RUNS.cap records of two
// drafts of maxLines lines of maxChars characters. They are apart now: the
// schema admits a line of 512 characters and the cache keeps the text it
// always kept (run_store.js RUN_TEXT_BUDGET), so a load sized by the schema
// would be evicted as it went in. The worst case the cache can hold is its
// budget spent across every record it may keep, in the most strings a draft
// may have: RUNS.cap records, maxLines lines in each draft, each line the
// length that spends the budget exactly. The load is checked to be that: every
// record kept, and the budget full to the unit.
const fillChars = RUNS.textBudget / (RUNS.cap * 2 * maxLines);
if (!Number.isSafeInteger(fillChars) || fillChars < 1 || fillChars > maxChars)
  throw new Error('Capacity fixture cannot spend the RunStore text budget in whole schema lines');
function assertBudgetFull() {
  if (RUNS.size() !== RUNS.cap || RUNS.text() !== RUNS.textBudget)
    throw new Error('Capacity fixture did not fill the RunStore to its record cap and text budget');
}
let workerMin = Infinity,
  workerMax = 0,
  declarationMin = Infinity;
if (mode === '--prepare') {
  for (let index = 0; index < RUNS.cap; index++) {
    // Distinct non-Latin-1 strings prevent the load from being a shared ASCII
    // backing string. The payload envelope is conservative: it is not an
    // assertion that the writer supports the full inspection line domain.
    const draft = Array.from({ length: maxLines }, () => noise(fillChars - 1) + '\u0100');
    const replay = Array.from({ length: maxLines }, () => noise(fillChars - 1) + '\u0100');
    draftSchema.parse(draft);
    draftSchema.parse(replay);
    const decl = { writer: 'interview', title: `capacity cache ${index}`, capacity_padding: '' };
    decl.capacity_padding = noise(CONNECTOR_DECLARATION_BYTES - bytes(decl) - 1);
    declarationMin = Math.min(declarationMin, bytes(decl));
    function journal(lines) {
      const worker = {
        version: 1,
        input_draft: replay,
        accepted_lines: lines,
        answered: { propose: [], propose_group: [] },
        pending: null,
        capacity_padding: '',
      };
      const room = WORKER_STATE_BYTES - bytes(worker) - 1;
      if (room < 0) throw new Error('Schema draft no longer fits the retained worker fixture');
      worker.capacity_padding = noise(room);
      workerMin = Math.min(workerMin, bytes(worker));
      workerMax = Math.max(workerMax, bytes(worker));
      const state = { ...worker, connector_declarations: decl };
      assertContinuationCapacity(state);
      const wire = encodeState(state);
      if (bytes(wire) > STATE_WIRE_BYTES || bytes(state) > STATE_DECODED_BYTES)
        throw new Error('Synthetic retained journal exceeded actual codec limits');
      if (decodeState(wire).capacity_padding !== worker.capacity_padding)
        throw new Error('Retained codec roundtrip changed the synthetic journal');
      return wire;
    }
    // The journal-capacity branch can retain both representations. Keeping two
    // distinct maximum worker payloads is a conservative load for that branch.
    RUNS.put(`capacity:${index}`, {
      status: 'journal_capacity',
      draft,
      replay_draft: replay,
      state: journal(draft),
      checkpoint: journal(replay),
      decl,
      capacity_fixture: true,
    });
  }
  assertBudgetFull();

  // Random/gzip fixture generation is bounded preparation, not production
  // startup. The actual server only loads these prepared bytes into RUNS.
  const preparedOut = JSON.stringify({
    version: 1,
    maxLines,
    maxChars,
    fillChars,
    workerMin,
    workerMax,
    declarationMin,
    records: [...RUNS.map.values()],
  });
  fs.writeFileSync(preparedPath, preparedOut, { mode: 0o600 });
  // The hash of exactly the bytes this step validated (every draft against
  // the schema, every journal through assertContinuationCapacity and a codec
  // roundtrip, above). The load below requires it rather than repeating that
  // validation inside the resident server's startup window, which it once did:
  // about 7 s of fixture checks on one CPU locally and roughly twice that on a
  // CI runner, timed as "server startup" though production never runs them.
  fs.writeFileSync(
    `${preparedPath}.sha256`,
    crypto.createHash('sha256').update(preparedOut).digest('hex') + '\n',
    { mode: 0o600 }
  );
  process.exit(0);
}
enterPhase('loading_prepared');
let preparedBytes = fs.readFileSync(preparedPath);
const preparedSha256 = crypto.createHash('sha256').update(preparedBytes).digest('hex');
const prepared = JSON.parse(preparedBytes);
preparedBytes = null;
if (
  prepared.version !== 1 ||
  prepared.maxLines !== maxLines ||
  prepared.maxChars !== maxChars ||
  prepared.fillChars !== fillChars ||
  prepared.records.length !== RUNS.cap
)
  throw new Error('Prepared RunStore load has drifted');
// Only the bytes --prepare validated may load: their hash must match the one
// it wrote, and the worker and declaration bounds are the ones it measured.
const validatedSha256 = fs.readFileSync(`${preparedPath}.sha256`, 'utf8').trim();
if (validatedSha256 !== preparedSha256)
  throw new Error('Prepared RunStore bytes differ from the ones --prepare validated');
({ workerMin, workerMax, declarationMin } = prepared);
if (
  ![workerMin, workerMax, declarationMin].every((n) => Number.isSafeInteger(n) && n > 0) ||
  workerMin > workerMax
)
  throw new Error('Prepared RunStore bounds are missing');
for (const row of prepared.records) RUNS.put(row.key, row);
// The records are held only by the actual singleton after loading. Discard
// the preparer's parsed container and raw bytes before the heavy workload.
prepared.records = null;
assertBudgetFull();
const loadedTextUnits = RUNS.text();
enterPhase('prepared_loaded');

let probes = 0;
function snapshot() {
  const records = [...RUNS.map.values()];
  if (records.length !== RUNS.cap) throw new Error('Retained RunStore load changed');
  // Refresh through the existing put API so a long matrix cannot quietly
  // lose the fixture at the six-hour cache TTL. No extra payload is retained.
  for (const record of records) RUNS.put(record.key, record);
  const record = {
    version: 1,
    pid: process.pid,
    probes: ++probes,
    sampled_at: Date.now(),
    records: RUNS.size(),
    prepared_sha256: preparedSha256,
    max_records: RUNS.cap,
    max_lines_per_draft: maxLines,
    max_chars_per_line: maxChars,
    // What the load held when it went in, against the cache's budget. Real
    // runs replace fixture records during the matrix, so the live figure
    // falls; the load itself is what must have been full.
    fill_chars_per_line: fillChars,
    loaded_text_units: loadedTextUnits,
    text_budget_units: RUNS.textBudget,
    worker_bytes_min: workerMin,
    worker_bytes_max: workerMax,
    worker_max_bytes: WORKER_STATE_BYTES,
    declaration_bytes_min: declarationMin,
    declaration_max_bytes: CONNECTOR_DECLARATION_BYTES,
    // Count the already encoded strings without serializing tens of MiB of
    // journals again on every observation. This avoids an observer-only heap.
    state_wire_bytes: records.reduce((sum, row) => sum + Buffer.byteLength(row.state), 0),
    checkpoint_wire_bytes: records.reduce((sum, row) => sum + Buffer.byteLength(row.checkpoint), 0),
    draft_bytes: records.reduce(
      (sum, row) => sum + draftJsonBytes(row.draft) + draftJsonBytes(row.replay_draft),
      0
    ),
    declaration_bytes: records.reduce((sum, row) => sum + bytes(row.decl), 0),
    all_codec_roundtrips_verified: true,
    queue: {
      ...lyricCapacity(),
      exercised: false,
      scope:
        'Idle bridge snapshot; separate queue-pressure evidence proves measured admission/retention/overflow/cancellation. No queued execution throughput claim.',
    },
    scope:
      'Actual singleton RunStore at its record cap and its lyric text budget, two distinct codec payloads per record near worker decoded capacity, draft/replay arrays of the schema line count that spend the budget exactly, and declarations. Synthetic cache stress; no writer success, replay or full inspection-domain production claim.',
  };
  fs.writeFileSync(evidencePath + '.tmp', JSON.stringify(record) + '\n', { mode: 0o600 });
  fs.renameSync(evidencePath + '.tmp', evidencePath);
}
snapshot();
setInterval(snapshot, 5000);
// The measurement parent requests pressure through a private artifact beside
// its evidence; no production route, configuration switch or limit is added.
const pressureRequest = path.join(path.dirname(evidencePath), 'queue-request.json');
const pressureEvidence = path.join(path.dirname(evidencePath), 'queue-pressure.json');
const pressureRows = [],
  pressureLast = new Map();
let pressureBusy = false;
setInterval(async () => {
  if (pressureBusy || !fs.existsSync(pressureRequest)) return;
  const request = JSON.parse(fs.readFileSync(pressureRequest, 'utf8'));
  if (request.active !== true) return;
  if (typeof request.id !== 'string' || !Number.isSafeInteger(request.instrument_pid))
    throw new Error('Invalid private queue-pressure request');
  const last = pressureLast.get(request.id);
  // The initial phases can land during plan or fill. A short cold CLI can
  // exit between periodic probes, so look for a live lyric child sooner
  // until a full-queue snapshot has actually recorded the overlap.
  if (!queuePressureDue(last, Date.now(), () => instrumentChildren(request.instrument_pid))) return;
  pressureBusy = true;
  try {
    let overlapSeen = last?.overlapSeen ?? false;
    for (const phase of last == null ? ['count', 'bytes', 'full'] : ['full']) {
      const row = await queuePressure(phase, {
        requestId: request.id,
        instrumentPid: request.instrument_pid,
      });
      pressureRows.push(row);
      if (phase === 'full' && row.instrument_alive && hasLyricRssOverlap(row.instrument_children))
        overlapSeen = true;
    }
    pressureLast.set(request.id, { finishedAt: Date.now(), overlapSeen });
    fs.writeFileSync(
      pressureEvidence + '.tmp',
      JSON.stringify({ version: 1, server_pid: process.pid, rows: pressureRows }) + '\n',
      { mode: 0o600 }
    );
    fs.renameSync(pressureEvidence + '.tmp', pressureEvidence);
  } finally {
    pressureBusy = false;
  }
}, 250);
enterPhase('importing_server');
await import('../mcp/server_http.js');
enterPhase('serving');
