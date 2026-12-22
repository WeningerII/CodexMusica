// Durable, capability-addressed receipts for long /chat requests. A receipt is
// written before dispatch; an unfinished receipt never authorizes redispatch.
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { performance } from 'node:perf_hooks';
import express from 'express';
import { LYRIC_PHASES } from './contract_version.js';
import { validIdleStamp } from './song_idle_clock.js';
import { runtimeAssets } from './runtime_assets.js';
import { releaseIdentity, runtimeSourceFingerprint } from './build_identity.js';
import { requestContext, withExecutionContext } from './execution_context.js';

const ID = /^[a-f0-9]{64}$/;
const STATES = new Set(['pending', 'completed', 'interrupted', 'retired']);
const DEFAULT_TTL_MS = 24 * 60 * 60 * 1000;
// The three caps that carry a run's state RAISED x2.25 on 2026-10-04 with
// STATE_DECODED_BYTES (mcp/state_codec.js, 512 KiB -> 1152 KiB; owner's
// ruling), from ~~8~~, ~~3~~ and ~~4~~ MiB. Intent and progress carry no state.
const MAX_RECORD_BYTES = 18 * 1024 * 1024;
const INTENT_BYTES = 2 * 1024 * 1024;
const CHECKPOINT_BYTES = (6 * 1024 + 768) * 1024;
const PROGRESS_BYTES = 2 * 1024 * 1024;
const RESPONSE_BYTES = 9 * 1024 * 1024;
export const JOB_STORE_WIRE_LIMITS = Object.freeze({
  checkpointBytes: CHECKPOINT_BYTES,
  responseBytes: RESPONSE_BYTES,
  maxRecordBytes: MAX_RECORD_BYTES,
});
function boundedPayload(value, limit, label) {
  if (Buffer.byteLength(JSON.stringify(value)) > limit)
    throw Object.assign(new Error(`${label} exceeds the durable wire-byte limit (${limit}).`), {
      code: 'JOB_PAYLOAD_TOO_LARGE',
      status: 413,
    });
}
const DEFAULT_MAX_BYTES = 256 * 1024 * 1024;

export function atomicPrivateWrite(file, data) {
  const dir = path.dirname(file);
  fs.mkdirSync(dir, { recursive: true, mode: 0o700 });
  const temp = `${file}.${crypto.randomBytes(12).toString('hex')}.tmp`;
  let fd;
  let failure;
  try {
    fd = fs.openSync(
      temp,
      fs.constants.O_CREAT | fs.constants.O_EXCL | fs.constants.O_WRONLY,
      0o600
    );
    fs.writeFileSync(fd, data);
    fs.fsyncSync(fd);
    fs.closeSync(fd);
    fd = undefined;
    fs.renameSync(temp, file);
    const directoryFd = fs.openSync(dir, 'r');
    try {
      fs.fsyncSync(directoryFd);
    } finally {
      fs.closeSync(directoryFd);
    }
  } catch (error) {
    failure = error;
  } finally {
    try {
      if (fd !== undefined) fs.closeSync(fd);
    } catch (error) {
      failure ||= error;
    }
    try {
      fs.unlinkSync(temp);
    } catch (error) {
      if (error.code !== 'ENOENT') failure ||= error;
    }
  }
  if (failure) throw failure;
}

// The digest of a value is the digest of its JSON: a record is stored as JSON
// and re-digested from it, so an `undefined` field (absent in JSON) must digest
// as absent, and an `undefined` array item as null. Otherwise an in-process
// intent carrying one reads back as a corrupt record.
function canonical(value) {
  if (value === undefined) return 'null';
  if (value === null || typeof value !== 'object') return JSON.stringify(value);
  if (Array.isArray(value)) return `[${value.map(canonical).join(',')}]`;
  return `{${Object.keys(value)
    .filter((key) => value[key] !== undefined)
    .sort()
    .map((key) => `${JSON.stringify(key)}:${canonical(value[key])}`)
    .join(',')}}`;
}

export function redactJobCapability(value) {
  return String(value).replace(/(\/chat\/jobs\/)[^\s?#]+(?:[?#][^\s]*)?/gi, '$1[capability]');
}

export function requestDigest(body) {
  return crypto.createHash('sha256').update(canonical(body)).digest('hex');
}

function copy(value) {
  return JSON.parse(JSON.stringify(value));
}

const PAYLOAD_FIELDS = ['intent', 'checkpoint', 'progress', 'proposer_usage', 'response'];

function compactRecord(record) {
  // Retain payloads in their bounded UTF-8 wire representation. A single
  // non-Latin-1 character can otherwise double an entire large V8 string.
  // Metadata scans (expiry, reservations, reclamation) never decode payloads;
  // reads and writes still expose the original JSON and preserve disk format.
  const stored = { ...record };
  for (const key of PAYLOAD_FIELDS) {
    if (stored[key] == null) continue;
    const bytes = Buffer.from(JSON.stringify(stored[key]), 'utf8');
    Object.defineProperty(stored, key, {
      enumerable: true,
      get: () => JSON.parse(bytes.toString('utf8')),
    });
  }
  return stored;
}

// The tombstone a retired receipt leaves: its id, digest and links, with every
// payload dropped. Built key by key so no payload is decoded to be discarded;
// the JSON is the same bytes, in the same key order, as spreading the record.
function retiredStub(record, now) {
  const stub = {};
  for (const key of Object.keys(record))
    stub[key] = PAYLOAD_FIELDS.includes(key) ? null : record[key];
  const task = record.response?.body?.session?.task ?? record.checkpoint?.session?.task;
  if (task?.domain === 'lyrics' && LYRIC_PHASES.includes(task.phase)) stub.lyric_phase = task.phase;
  return Object.assign(stub, {
    state: 'retired',
    intent: null,
    checkpoint: null,
    progress: null,
    proposer_usage: null,
    response: null,
    interruption: 'receipt_payload_retired',
    retired_at: now,
  });
}

function interruptedRecord(record, reason, now) {
  // 'proposing' also covers a billed response whose answer has not reached the
  // proposal journal. Settled usage alone is not permission to repeat it.
  const uncertain =
    record.progress?.status === 'proposing' || record.proposer_usage?.in_flight === true;
  return {
    ...record,
    state: 'interrupted',
    updated_at: now,
    interruption: reason,
    uncertain_proposal: uncertain,
    progress:
      uncertain && record.progress
        ? { ...record.progress, uncertain_proposal: true }
        : record.progress,
  };
}

export function loadChatSecret(env = process.env) {
  if (env.CHAT_SECRET) return env.CHAT_SECRET;
  const file =
    env.CHAT_SECRET_FILE ||
    (env.LYRIC_RUNTIME_DIR && path.join(env.LYRIC_RUNTIME_DIR, 'chat-secret.key'));
  if (!file) return crypto.randomBytes(32).toString('hex');
  try {
    const stat = fs.lstatSync(file);
    if (!stat.isFile() || stat.mode & 0o077)
      throw new Error('signing key must be a private regular file');
    const secret = fs.readFileSync(file, 'utf8').trim();
    if (!ID.test(secret)) throw new Error('invalid persisted signing key');
    return secret;
  } catch (err) {
    if (err.code !== 'ENOENT')
      throw new Error(`Cannot load durable chat signing key: ${err.message}`);
  }
  const secret = crypto.randomBytes(32).toString('hex');
  atomicPrivateWrite(file, secret + '\n');
  return secret;
}

function requirePrivateJobDirectory(stat) {
  if (!stat.isDirectory() || stat.mode & 0o077)
    throw new Error('Job directory must be private (0700)');
}

function recordFileName(name) {
  if (/^[a-f0-9]{64}\.json\.[a-f0-9]{24}\.tmp$/.test(name)) return false;
  if (!/^[a-f0-9]{64}\.json$/.test(name)) throw new Error('Unexpected file in job directory');
  return true;
}

export class JobStore {
  constructor(
    directory = null,
    {
      ttlMs = DEFAULT_TTL_MS,
      maxRecords = 8192,
      maxPayloadRecords = 128,
      maxBytes = DEFAULT_MAX_BYTES,
      maxRecordBytes = MAX_RECORD_BYTES,
      now = Date.now,
      songIdleClock = null,
      ownsSongIdleClock = false,
    } = {}
  ) {
    if (
      ![ttlMs, maxRecords, maxPayloadRecords, maxBytes, maxRecordBytes].every(
        (x) => Number.isSafeInteger(x) && x > 0
      )
    ) {
      throw new Error('Job store limits must be positive safe integers');
    }
    this.directory = directory ? path.resolve(directory) : null;
    this.durable = !!this.directory;
    this.ttlMs = ttlMs;
    this.maxRecords = maxRecords;
    this.maxPayloadRecords = Math.min(maxPayloadRecords, maxRecords);
    this.maxBytes = maxBytes;
    this.maxRecordBytes = maxRecordBytes;
    this.now = now;
    this.songIdleClock = songIdleClock;
    this.ownsSongIdleClock = ownsSongIdleClock;
    this.records = new Map();
    // Each record's serialized size, as `bytes` counts it, so admission can
    // plan reclamation without re-encoding payloads.
    this.sizes = new Map();
    this.bytes = 0;
    this.failure = null;
    if (!this.directory) return;
    fs.mkdirSync(this.directory, { recursive: true, mode: 0o700 });
    requirePrivateJobDirectory(fs.lstatSync(this.directory));
    const files = fs.readdirSync(this.directory);
    this.checkLoadFileCount(files.length);
    const loadedAt = this.now();
    let removed = false;
    for (const name of files) {
      const file = path.join(this.directory, name);
      if (!recordFileName(name)) {
        fs.unlinkSync(file); // an uncommitted atomic replacement
        removed = true;
        continue;
      }
      this.checkRecordFile(fs.lstatSync(file));
      const record = this.parseLoadedRecord(name, fs.readFileSync(file, 'utf8'), loadedAt);
      const parentFile = this.admissionPredecessorFile(record, this.directory);
      let parent = null;
      if (parentFile) {
        try {
          this.checkRecordFile(fs.lstatSync(parentFile));
          parent = this.parseLoadedRecord(
            path.basename(parentFile),
            fs.readFileSync(parentFile, 'utf8'),
            loadedAt
          );
        } catch (err) {
          if (err.code !== 'ENOENT') throw err;
        }
      }
      if (!record || this.neverAdmittedChild(record, parent)) {
        fs.unlinkSync(file);
        removed = true;
      } else {
        this.keepLoadedRecord(this, record);
        this.trackSong(record);
      }
    }
    for (const record of this.reconcilePending(this, 'process_restarted', loadedAt))
      this.saveReloadedRecord(this, record, (id, text) =>
        atomicPrivateWrite(path.join(this.directory, `${id}.json`), text)
      );
    if (removed) this.syncDirectory();
    if (this.records.size > maxRecords || this.bytes > maxBytes)
      throw new Error('Job store exceeds configured capacity');
  }

  checkLoadFileCount(count) {
    if (count > this.maxRecords * 2 + 16)
      throw new Error('Job directory exceeds the configured record limit');
  }

  checkRecordFile(info) {
    if (!info.isFile() || info.mode & 0o077 || info.size > this.maxRecordBytes)
      throw new Error('Invalid job record file');
  }

  parseLoadedRecord(name, text, now) {
    if (Buffer.byteLength(text) > this.maxRecordBytes) throw new Error('Invalid job record file');
    const record = JSON.parse(text);
    this.validate(record);
    if (name !== `${record.request_id}.json`) throw new Error('Job record identity mismatch');
    if (record.state !== 'pending' && this.idleAge(record, now) >= this.ttlOf(record)) return null;
    return record;
  }

  keepLoadedRecord(target, record) {
    const bytes = Buffer.byteLength(JSON.stringify(record));
    if (target.records.size + 1 > this.maxRecords || target.bytes + bytes > this.maxBytes)
      throw new Error('Job store exceeds configured capacity');
    target.records.set(record.request_id, compactRecord(record));
    target.sizes.set(record.request_id, bytes);
    target.bytes += bytes;
  }

  admissionPredecessorFile(record, directory) {
    if (
      !this.ownsSongIdleClock ||
      !record?.song_scope ||
      record.state !== 'pending' ||
      !record.intent.integration ||
      !ID.test(record.intent.continuation_id) ||
      record.successor_id ||
      record.progress ||
      record.proposer_usage ||
      record.response ||
      record.uncertain_proposal
    )
      return null;
    const checkpoint = record.checkpoint;
    if (
      !checkpoint?.session ||
      !Object.keys(checkpoint).every(
        (key) =>
          key === 'session' || (key === 'accepted_lines' && record.intent.action?.resumed === true)
      )
    )
      return null;
    return path.join(directory, `${record.intent.continuation_id}.json`);
  }

  neverAdmittedChild(record, predecessor) {
    // begin writes the child then the parent link. Only after both durable
    // writes return can submit queue its worker. Never infer that missing
    // proof from a different scope, a missing parent or a later checkpoint.
    return (
      predecessor &&
      predecessor.intent?.integration === record.intent.integration &&
      predecessor.song_scope === record.song_scope &&
      ['completed', 'interrupted'].includes(predecessor.state) &&
      predecessor.successor_id !== record.request_id
    );
  }

  // Never expose or mutate the serving maps as part of a reload. The same
  // expiry and orphan classification drops records before charging capacity
  // at boot or here. Only an initial pending child needs a second file read.
  async stageReload(directory = this.directory, io = fs.promises) {
    const staged = {
      records: new Map(),
      sizes: new Map(),
      bytes: 0,
      tempFiles: [],
      songTracking: this.songIdleClock?.newConnectorTracking(),
    };
    requirePrivateJobDirectory(await io.lstat(directory));
    let files = 0;
    const now = this.now();
    const read = async (file) => {
      const handle = await io.open(file, fs.constants.O_RDONLY | fs.constants.O_NOFOLLOW);
      try {
        this.checkRecordFile(await handle.stat());
        return this.parseLoadedRecord(path.basename(file), await handle.readFile('utf8'), now);
      } finally {
        await handle.close();
      }
    };
    for await (const { name } of await io.opendir(directory)) {
      this.checkLoadFileCount(++files);
      const file = path.join(directory, name);
      if (!recordFileName(name)) {
        staged.tempFiles.push(file);
        continue;
      }
      const record = await read(file);
      const parentFile = this.admissionPredecessorFile(record, directory);
      let parent = null;
      if (parentFile) {
        try {
          parent = await read(parentFile);
        } catch (err) {
          if (err.code !== 'ENOENT') throw err;
        }
      }
      if (!record || this.neverAdmittedChild(record, parent)) staged.tempFiles.push(file);
      else {
        this.keepLoadedRecord(staged, record);
        if (staged.songTracking) this.trackSong(record, staged.songTracking);
      }
    }
    return staged;
  }

  *reconcilePending(target, reason, now) {
    for (const stored of target.records.values()) {
      if (stored.state !== 'pending') continue;
      const record = interruptedRecord(stored, reason, now);
      if (stored.song_scope && this.songIdleClock && !stored.song_idle)
        record.song_idle_wall = stored.song_idle_wall ?? stored.updated_at;
      yield record;
    }
  }

  saveReloadedRecord(target, record, save) {
    this.validate(record);
    const id = record.request_id;
    const text = JSON.stringify(record);
    const bytes = Buffer.byteLength(text);
    const total = target.bytes - target.sizes.get(id) + bytes;
    if (bytes > this.maxRecordBytes || total > this.maxBytes)
      throw new Error('Recovered interruption exceeds durable capacity');
    const install = () => {
      target.records.set(id, compactRecord(record));
      target.sizes.set(id, bytes);
      target.bytes = total;
    };
    const written = save(id, text);
    if (written?.then) return written.then(install);
    install();
  }

  async stagePendingRecovery(staged, save) {
    for (const record of this.reconcilePending(staged, 'storage_recovered', this.now()))
      await this.saveReloadedRecord(staged, record, save);
  }

  validate(record) {
    if (
      !record ||
      record.version !== 1 ||
      !ID.test(record.request_id) ||
      !ID.test(record.digest) ||
      !STATES.has(record.state) ||
      !Number.isFinite(record.created_at) ||
      !Number.isFinite(record.updated_at) ||
      (record.song_idle !== undefined && !validIdleStamp(record.song_idle)) ||
      (record.song_idle_wall !== undefined && !Number.isFinite(record.song_idle_wall)) ||
      (record.state !== 'retired' &&
        (!record.intent ||
          typeof record.intent !== 'object' ||
          record.intent.request_id !== record.request_id ||
          requestDigest(record.intent) !== record.digest)) ||
      !record.build ||
      typeof record.build !== 'object' ||
      (record.state === 'completed' &&
        (!record.response ||
          !Number.isInteger(record.response.status) ||
          record.response.status < 100 ||
          record.response.status > 599))
    ) {
      throw new Error('Corrupt job record; recovery is disabled until repaired');
    }
  }

  latch(message) {
    if (!this.failure) this.latchedAt = performance.now();
    this.failure ||= message;
    if (this.ownsSongIdleClock) this.songIdleClock?.pause();
  }

  activityStamp(record) {
    const stamp = record.song_scope && this.songIdleClock?.stamp();
    return stamp ? { song_idle: stamp } : {};
  }

  trackSong(
    record,
    target = this.ownsSongIdleClock ? this.songIdleClock?.connectorScopes : undefined
  ) {
    if (record.song_scope && this.songIdleClock)
      this.songIdleClock.track(
        record.song_scope,
        record.song_idle,
        record.song_idle_wall ?? record.updated_at,
        target
      );
  }

  idleAge(record, now = this.now()) {
    return record.song_scope && this.songIdleClock
      ? this.songIdleClock.age(record.song_idle, record.song_idle_wall ?? record.updated_at, now)
      : now - record.updated_at;
  }

  expiresAt(record, now = this.now()) {
    return record.song_scope && this.songIdleClock
      ? now + this.ttlOf(record) - this.idleAge(record, now)
      : record.updated_at + this.ttlOf(record);
  }

  assertHealthy() {
    if (this.failure)
      throw Object.assign(new Error(`Job persistence unavailable: ${this.failure}`), {
        code: 'JOB_PERSISTENCE_UNAVAILABLE',
      });
  }

  sizeOf(id) {
    if (!this.sizes.has(id) && this.records.has(id))
      this.sizes.set(id, Buffer.byteLength(JSON.stringify(this.records.get(id))));
    return this.sizes.get(id) ?? 0;
  }

  // Bytes held back for every active request other than `except`: a later
  // receipt must not fail because another job consumed its completion space.
  pendingReserve(except = null) {
    let reserve = 0;
    for (const [id, pending] of this.records)
      if (id !== except && pending.state === 'pending')
        reserve += Math.max(0, this.maxRecordBytes - this.sizeOf(id));
    return reserve;
  }

  write(record, { reclaim = true, protect = [] } = {}) {
    this.assertHealthy();
    this.validate(record);
    const text = JSON.stringify(record);
    const bytes = Buffer.byteLength(text);
    const old = this.records.get(record.request_id);
    const oldBytes = old ? this.sizeOf(record.request_id) : 0;
    // Reserve the complete record allowance for every active request.
    const reserve =
      (record.state === 'pending' ? Math.max(0, this.maxRecordBytes - bytes) : 0) +
      this.pendingReserve(record.request_id);
    if (reclaim && bytes <= this.maxRecordBytes)
      this.reclaim([record.request_id, ...protect], bytes - oldBytes + reserve, !old);
    if (bytes > this.maxRecordBytes || this.bytes - oldBytes + bytes + reserve > this.maxBytes) {
      throw Object.assign(
        new Error('Job storage capacity exceeded; no additional work may be admitted'),
        { code: 'JOB_CAPACITY', status: 503 }
      );
    }
    try {
      if (this.directory)
        atomicPrivateWrite(path.join(this.directory, `${record.request_id}.json`), text);
    } catch (err) {
      this.latch(err.message);
      throw err;
    }
    this.records.set(record.request_id, compactRecord(record));
    this.sizes.set(record.request_id, bytes);
    this.bytes += bytes - oldBytes;
    this.trackSong(record);
    return record;
  }

  // The receipts reclaim() would retire to make room for `additionalBytes` and
  // `newPayloads` more records, in eviction order and no more than it needs,
  // or null when retiring every candidate would still not make room. Pure: it
  // decides before anything is retired, so a refusal retires nothing.
  reclamationPlan(protectedIds, additionalBytes = 0, newPayloads = 0) {
    const kept = new Set(protectedIds);
    let payloads = 0;
    for (const r of this.records.values()) if (r.state !== 'retired') payloads++;
    // Eviction order, cheapest loss first: a completed receipt that a later
    // operation already superseded (its only remaining use is a duplicate
    // submission's answer), then any other completed receipt, then an
    // interrupted receipt holding no accepted work. An interrupted receipt
    // that carries accepted lines (including an inherited export when a
    // resumed worker has not checkpointed yet) is never evicted for space:
    // it is the only copy of paid work the caller has not yet recovered, and a burst of cheap
    // unrelated requests must not be able to retire it. TTL expiry, which the
    // caller can read from the receipt, is what bounds it.
    const rank = (r) => {
      if (r.state === 'completed') return r.successor_id ? 0 : 1;
      const progress = r.progress;
      const checkpoint = r.checkpoint;
      // Accepted work may now live in a signed tool result, after its worker
      // journal was superseded. A later empty journal cannot erase that copy.
      return [
        progress?.accepted_lines,
        checkpoint?.accepted_lines,
        checkpoint?.lyric?.final_draft,
        checkpoint?.task?.artifact?.final_draft,
      ].some((lines) => Array.isArray(lines) && lines.length)
        ? 3
        : 2;
    };
    const terminal = [...this.records.values()]
      .filter(
        (r) =>
          !kept.has(r.request_id) && ['completed', 'interrupted'].includes(r.state) && rank(r) < 3
      )
      .sort((a, b) => rank(a) - rank(b) || a.updated_at - b.updated_at);
    // Both limits bind: a store under its byte cap can be at its payload cap
    // (2,048 recipe receipts are only about 64 MiB), and each retirement frees
    // its stub-adjusted bytes and one payload slot.
    let bytes = this.bytes;
    const plan = [];
    const now = this.now();
    while (
      bytes + additionalBytes > this.maxBytes ||
      payloads + newPayloads > this.maxPayloadRecords
    ) {
      const record = terminal[plan.length];
      if (!record) return null;
      bytes -=
        this.sizeOf(record.request_id) -
        Buffer.byteLength(JSON.stringify(retiredStub(record, now)));
      payloads--;
      plan.push(record);
    }
    return plan;
  }

  // `oversize`: one record of the admission is over the per-record cap, which
  // no amount of free room or waiting changes.
  capacityRefusal({ oversize = false } = {}) {
    if (oversize)
      return Object.assign(
        new Error(
          `Job storage capacity exceeded: a job record would exceed the ${this.maxRecordBytes}-byte per-record limit; nothing was written or retired`
        ),
        { code: 'JOB_CAPACITY', status: 503, oversize: true }
      );
    // WHAT THE WAIT IS ON. Running work finishes when it finishes, so there is
    // no time to give for it, only that it is running. With none running, the
    // room is held by interrupted receipts carrying accepted lines, and the
    // oldest one's expiry is a known time (as recordsFull() gives).
    let running = 0;
    let earliest = null;
    for (const r of this.records.values()) {
      if (r.state === 'pending') running++;
      else if (r.state === 'interrupted') {
        const expires = this.expiresAt(r);
        if (earliest == null || expires < earliest) earliest = expires;
      }
    }
    return Object.assign(
      new Error(
        'Job storage capacity exceeded; active work and interrupted receipts holding accepted lines cannot be evicted, so nothing was retired'
      ),
      {
        code: 'JOB_CAPACITY',
        status: 503,
        running,
        ...(running || earliest == null ? {} : { retry_at: earliest }),
      }
    );
  }

  // When the oldest receipt that can expire does: a pending one never expires,
  // so with only pending work there is no known time, and none is given.
  recordsFull() {
    let earliest = null;
    for (const r of this.records.values()) {
      if (r.state === 'pending') continue;
      const expires = this.expiresAt(r);
      if (earliest == null || expires < earliest) earliest = expires;
    }
    return Object.assign(
      new Error('Recovery store is full; retry after existing receipts expire'),
      {
        code: 'JOB_RECORDS_FULL',
        status: 503,
        ...(earliest == null ? {} : { retry_at: earliest }),
      }
    );
  }

  reclaim(protectedIds, additionalBytes = 0, newPayload = false) {
    const plan = this.reclamationPlan(protectedIds, additionalBytes, Number(newPayload));
    if (!plan) throw this.capacityRefusal();
    // Retain the id/digest until the metadata TTL expires. Payload eviction
    // must never make the same capability look like permission to execute.
    for (const record of plan) this.write(retiredStub(record, this.now()), { reclaim: false });
  }

  prune() {
    this.assertHealthy();
    const now = this.now();
    for (const [id, record] of this.records) {
      // Never expire active work: expiration must not become permission to replay.
      // A record may carry its own idle limit (a lyric session's song is
      // deleted after an hour with no activity: workflow_sessions.js).
      if (record.state === 'pending' || this.idleAge(record, now) < this.ttlOf(record)) continue;
      if (this.directory) {
        try {
          fs.unlinkSync(path.join(this.directory, `${id}.json`));
          const fd = fs.openSync(this.directory, 'r');
          try {
            fs.fsyncSync(fd);
          } finally {
            fs.closeSync(fd);
          }
        } catch (err) {
          this.latch(err.message);
          throw err;
        }
      }
      this.bytes -= this.sizeOf(id);
      this.records.delete(id);
      this.sizes.delete(id);
    }
  }

  syncDirectory() {
    try {
      const fd = fs.openSync(this.directory, 'r');
      try {
        fs.fsyncSync(fd);
      } finally {
        fs.closeSync(fd);
      }
    } catch (err) {
      this.latch(err.message);
      throw err;
    }
  }

  // Deletes these records outright, file and all: no stub is left, so the id
  // reads as never issued. Used for a lyric song once its exit 0 result is
  // delivered (workflow_sessions.js). Pending records are never deleted.
  // Returns how many were deleted.
  forget(ids, { confirmDurable = false, onRemoved } = {}) {
    this.assertHealthy();
    let count = 0;
    for (const id of ids) {
      const record = this.records.get(id);
      if (!record || record.state === 'pending') continue;
      if (this.directory) {
        try {
          fs.rmSync(path.join(this.directory, `${id}.json`), { force: true });
        } catch (err) {
          this.latch(err.message);
          throw err;
        }
      }
      this.bytes -= this.sizeOf(id);
      this.records.delete(id);
      this.sizes.delete(id);
      count++;
      onRemoved?.(id);
    }
    if ((count || confirmDurable) && this.directory) this.syncDirectory();
    return count;
  }

  // The ids of every record filed under this song, read from metadata only.
  songRecords(songScope) {
    if (typeof songScope !== 'string' || !songScope) return [];
    const ids = [];
    for (const [id, record] of this.records) if (record.song_scope === songScope) ids.push(id);
    return ids;
  }

  // The idle limit of one record: its own, else the store's.
  ttlOf(record) {
    return Number.isSafeInteger(record?.idle_ms) && record.idle_ms > 0
      ? record.idle_ms
      : this.ttlMs;
  }

  get(id) {
    if (!ID.test(id)) return null;
    if (!this.failure) this.prune();
    const record = this.records.get(id);
    return record ? copy(record) : null;
  }

  // `adopt` is a finished receipt from another store that `body` continues;
  // it is taken in as part of this admission (see adopt()).
  begin(
    id,
    body,
    build = {},
    inheritedCheckpoint = null,
    { adopt = null, idleMs = null, songScope = null } = {}
  ) {
    this.assertHealthy();
    if (!ID.test(id))
      throw Object.assign(
        new Error(
          'request_id must be 64 lowercase hexadecimal characters generated from 32 random bytes'
        ),
        { status: 400 }
      );
    boundedPayload(body, INTENT_BYTES, 'Request intent');
    const digest = requestDigest(body);
    const previous = this.get(id);
    if (previous) {
      if (previous.digest !== digest)
        throw Object.assign(new Error('request_id already belongs to different input'), {
          status: 409,
        });
      return { created: false, record: previous };
    }
    const adopting =
      adopt && body.continuation_id === adopt.request_id && !this.get(adopt.request_id)
        ? this.adoptable(adopt)
        : null;
    if (this.records.size + 1 + (adopting ? 1 : 0) > this.maxRecords) throw this.recordsFull();
    const parent =
      body.continuation_id == null ? null : (adopting ?? this.get(body.continuation_id));
    if (
      body.continuation_id != null &&
      (!parent || !['completed', 'interrupted'].includes(parent.state))
    )
      throw Object.assign(
        new Error('The continuation receipt is unavailable; no work was started.'),
        { status: 409, code: 'CONTINUATION_UNAVAILABLE' }
      );
    if (parent?.successor_id && parent.successor_id !== id)
      throw Object.assign(
        new Error(
          'This continuation has already advanced; recover its successor before continuing.'
        ),
        { status: 409, code: 'STALE_CONTINUATION', successor_id: parent.successor_id }
      );
    const record = {
      version: 1,
      request_id: id,
      digest,
      state: 'pending',
      created_at: this.now(),
      updated_at: this.now(),
      intent: copy(body),
      // A live identity (liveBuildIdentity) is read when the job begins.
      build: copy(typeof build === 'function' ? build() : build),
      checkpoint: null,
      progress: null,
      proposer_usage: null,
      response: null,
      // Metadata, kept outside the payloads (a retired stub keeps it too): the
      // record's own idle limit, and the song it belongs to (song_scope.js).
      ...(Number.isSafeInteger(idleMs) && idleMs > 0 ? { idle_ms: idleMs } : {}),
      ...(typeof songScope === 'string' && /^[0-9a-f]{32}$/.test(songScope)
        ? { song_scope: songScope }
        : {}),
    };
    Object.assign(record, this.activityStamp(record));
    if (inheritedCheckpoint) {
      boundedPayload(inheritedCheckpoint, CHECKPOINT_BYTES, 'Inherited continuation');
      record.checkpoint = copy(inheritedCheckpoint);
    }
    // ONE ADMISSION, DECIDED BEFORE ANY WRITE. An adopted parent, the new
    // record and the parent's successor link are planned together: if any of
    // them cannot fit, nothing is adopted, written, linked or retired. The
    // writes below then retire exactly what the plan counted, and never the
    // parent being linked. (A disk failure is a separate guarantee: it latches
    // the store.)
    const childBytes = Buffer.byteLength(JSON.stringify(record));
    const adoptBytes = adopting ? Buffer.byteLength(JSON.stringify(adopting)) : 0;
    // The linked parent is a record of its own: it must fit the per-record
    // cap too, or its final write would refuse after the others had landed.
    const linkedBytes = parent
      ? Buffer.byteLength(JSON.stringify({ ...parent, successor_id: id }))
      : 0;
    const linkGrowth = parent ? linkedBytes - Buffer.byteLength(JSON.stringify(parent)) : 0;
    if (
      childBytes > this.maxRecordBytes ||
      adoptBytes > this.maxRecordBytes ||
      linkedBytes > this.maxRecordBytes
    )
      throw this.capacityRefusal({ oversize: true });
    const needed =
      adoptBytes +
      childBytes +
      linkGrowth +
      Math.max(0, this.maxRecordBytes - childBytes) +
      this.pendingReserve();
    const kept = parent ? [id, parent.request_id] : [id];
    if (!this.reclamationPlan(kept, needed, 1 + (adopting ? 1 : 0))) throw this.capacityRefusal();
    if (adopting) this.write(copy(adopting), { protect: [id] });
    const saved = this.write(record, { protect: kept });
    // Persist a single successor before dispatch. If either disk write fails,
    // admission fails closed; concurrent IDs cannot branch a paid turn.
    if (parent) this.write({ ...this.records.get(parent.request_id), successor_id: id });
    return { created: true, record: copy(saved) };
  }

  adoptable(record) {
    if (!['completed', 'interrupted'].includes(record?.state))
      throw new Error('Only a finished receipt can be adopted');
    return copy(record);
  }

  // Take in a finished receipt written by another store, unchanged, so work can
  // continue from it here under this store's single-successor rule. An id this
  // store already holds is kept as it is.
  adopt(record) {
    this.assertHealthy();
    const held = this.get(record?.request_id);
    if (held) return held;
    const adopting = this.adoptable(record);
    if (this.records.size >= this.maxRecords) throw this.recordsFull();
    return copy(this.write(adopting));
  }

  checkpoint(id, payload) {
    boundedPayload(
      payload,
      Array.isArray(payload?.history) && typeof payload?.sig === 'string'
        ? CHECKPOINT_BYTES
        : PROGRESS_BYTES,
      'Checkpoint'
    );
    const record = this.records.get(id);
    if (!record || record.state !== 'pending') throw new Error('Cannot checkpoint an inactive job');
    const safe = payload && Array.isArray(payload.history) && typeof payload.sig === 'string';
    // Keep the last complete, signed model exchange separately from worker
    // progress. A proposal receipt is evidence, not a resumable chat history.
    return this.write({
      ...record,
      updated_at: this.now(),
      ...this.activityStamp(record),
      [safe ? 'checkpoint' : 'progress']: copy(payload),
      // Only the runner can establish that a returned revision superseded
      // its worker journal. Signed error exchanges still need that journal.
      ...(safe && payload.worker_progress_superseded === true ? { progress: null } : {}),
    });
  }

  proposerUsage(id, payload) {
    const record = this.records.get(id);
    if (!record || record.state !== 'pending')
      throw new Error('Cannot record usage for an inactive job');
    return this.write({
      ...record,
      updated_at: this.now(),
      ...this.activityStamp(record),
      proposer_usage: copy(payload),
    });
  }

  interrupt(id, reason) {
    const record = this.records.get(id);
    if (!record || record.state !== 'pending') return;
    return this.write(interruptedRecord(record, reason, this.now()));
  }

  complete(id, status, body, headers = {}) {
    boundedPayload(body, RESPONSE_BYTES, 'Response');
    const record = this.records.get(id);
    if (!record || record.state !== 'pending') throw new Error('Cannot complete an inactive job');
    // A chat exchange can finish after a tool lost its final response. Until
    // a successful signed tool result supersedes its journal, completion must
    // keep those accepted words and direct the caller to explicit recovery.
    const unfinished = !!(
      record.progress &&
      Array.isArray(record.checkpoint?.history) &&
      typeof record.checkpoint?.sig === 'string'
    );
    return this.write({
      ...(unfinished ? interruptedRecord(record, 'worker_result_unavailable', this.now()) : record),
      state: unfinished ? 'interrupted' : 'completed',
      ...this.activityStamp(record),
      checkpoint: unfinished ? record.checkpoint : null,
      progress: unfinished ? record.progress : null,
      updated_at: this.now(),
      response: {
        status,
        body: copy(body),
        ...(Object.keys(headers).length ? { headers: copy(headers) } : {}),
      },
    });
  }

  failedCompletion(id, error) {
    const record = this.records.get(id);
    if (['JOB_CAPACITY', 'JOB_PAYLOAD_TOO_LARGE'].includes(error?.code)) {
      // Expected input/capacity refusals are local to this capability. Keep the
      // last durable checkpoint and the no-replay marker; they are not evidence
      // that the disk or every other conversation is corrupt.
      if (record?.state === 'pending') this.interrupt(id, error.code);
      return;
    }
    this.latch(error.message || 'Response persistence failed');
    if (record?.state === 'pending') {
      // The old disk receipt remains pending and becomes interrupted on boot.
      // In this process expose uncertainty immediately, retaining its last
      // successful checkpoint. The failure latch prevents new paid work.
      this.records.set(
        id,
        compactRecord(interruptedRecord(record, 'response_persistence_failed', this.now()))
      );
    }
  }

  publicRecord(record) {
    return {
      request_id: record.request_id,
      state: record.state,
      created_at: record.created_at,
      updated_at: record.updated_at,
      checkpoint: record.checkpoint,
      progress: record.progress,
      proposer_usage: record.proposer_usage ?? null,
      uncertain_proposal: record.uncertain_proposal ?? false,
      response: record.response,
      build: record.build,
      interruption: record.interruption ?? null,
      successor_id: record.successor_id ?? null,
      durable: this.durable,
      retention_ms: this.ttlMs,
      persistence_error: this.failure ? 'Persistence failed; no new work is admitted.' : null,
    };
  }
}

// A job receipt in brief, for a page polling while its POST is in flight
// (GET /chat/jobs/:id?view=progress): the state and times, the last lyric tool
// the turn has on record and the stage that names, and the kitchen's round and
// accepted-line count when its worker progress says so. Nothing here is a
// result: the POST, or recovery, delivers that. Stages: sweep → planning;
// plan/screen → drafting (the writer is writing to the plan, whose word-check
// follows it); grade/check/verify → checking; revise or kitchen progress →
// revising.
export function progressView(record) {
  let tool = null;
  for (const turn of record.checkpoint?.history || [])
    for (const part of turn?.parts || [])
      if (part?.functionCall?.name) tool = part.functionCall.name;
  const worker = record.progress && typeof record.progress === 'object' ? record.progress : null;
  const verb = tool ? String(tool).replace(/^lyric_/, '') : null;
  const stage =
    record.state === 'completed'
      ? 'finished'
      : worker
        ? 'revising'
        : !verb
          ? null
          : verb === 'sweep'
            ? 'planning'
            : ['plan', 'screen'].includes(verb)
              ? 'drafting'
              : ['grade', 'check', 'verify', 'recover', 'types'].includes(verb)
                ? 'checking'
                : verb === 'revise'
                  ? 'revising'
                  : 'working';
  return {
    view: 'progress',
    request_id: record.request_id,
    state: record.state,
    created_at: record.created_at,
    updated_at: record.updated_at,
    tool,
    stage,
    round: Number.isInteger(worker?.round) ? worker.round : null,
    accepted_lines: Array.isArray(worker?.accepted_lines) ? worker.accepted_lines.length : null,
    uncertain_proposal: !!(record.uncertain_proposal || worker?.uncertain_proposal),
    interruption:
      typeof record.interruption === 'string'
        ? record.interruption
        : (record.interruption?.reason ?? null),
    successor_id: record.successor_id ?? null,
  };
}

// `exposes` names the receipts this router may answer for. A store can hold
// receipts that belong to another surface (connector sessions written before
// they had their own store); those carry private continuation state their own
// surface never shows, so here they read as absent.
export function createJobRouter({
  store,
  build = {},
  recoverCheckpoint = null,
  exposes = () => true,
}) {
  const router = express.Router();
  const publicRecord = (record) => {
    const visible = store.publicRecord(record);
    if (record.state === 'interrupted' && recoverCheckpoint) {
      const continuation = recoverCheckpoint(record);
      if (continuation) visible.continuation = continuation;
    }
    return visible;
  };
  router.get('/chat/jobs/:id', (req, res) => {
    res.set('Cache-Control', 'no-store');
    try {
      const found = store.get(req.params.id);
      const record = found && exposes(found) ? found : null;
      if (!record && store.failure)
        return res
          .status(503)
          .json({ error: 'Job persistence is unavailable; do not resubmit uncertain work.' });
      if (!record)
        return res.status(404).json({
          error:
            'No retained receipt for this request_id; absence does not establish that work was never executed.',
        });
      if (req.query?.view === 'progress') return res.json(progressView(record));
      return res.json(publicRecord(record));
    } catch {
      return res
        .status(503)
        .json({ error: 'Job persistence is unavailable; do not resubmit uncertain work.' });
    }
  });
  router.post('/chat', (req, res, next) => {
    req.chatRecovery = {
      resolve: (id) => {
        if (typeof id !== 'string' || !ID.test(id))
          throw Object.assign(new Error('Invalid continuation_id.'), { status: 400 });
        const found = store.get(id);
        const record = found && exposes(found) ? found : null;
        if (record?.successor_id && record.successor_id !== req.body?.request_id)
          throw Object.assign(
            new Error(
              'This continuation has already advanced; recover its successor before continuing.'
            ),
            { status: 409, code: 'STALE_CONTINUATION', successor_id: record.successor_id }
          );
        if (!record || !['completed', 'interrupted'].includes(record.state))
          throw Object.assign(
            new Error('The continuation receipt is unavailable; no work was started.'),
            { status: 409, code: 'CONTINUATION_UNAVAILABLE' }
          );
        const envelope =
          record.state === 'completed' ? record.response?.body : recoverCheckpoint?.(record);
        if (!envelope?.sig || envelope.lyric?.uncertain_proposal)
          throw Object.assign(
            new Error(
              'This receipt cannot safely resume; recover its accepted draft and uncertainty.'
            ),
            { status: 409, code: 'CONTINUATION_UNCERTAIN' }
          );
        req.chatInheritedCheckpoint = {
          history: envelope.history,
          workspace: envelope.workspace ?? null,
          ...(envelope.lyric != null ? { lyric: envelope.lyric } : {}),
          ...(envelope.task != null ? { task: envelope.task } : {}),
          sig: envelope.sig,
        };
        return envelope;
      },
    };
    const id = req.body?.request_id;
    const originalJson = res.json.bind(res);
    let admitted = false;
    let completed = false;
    const existingReply = (record) => {
      if (record.state === 'completed') {
        if (record.response.headers?.['retry-after'])
          res.set('Retry-After', record.response.headers['retry-after']);
        return res.status(record.response.status).json(record.response.body);
      }
      return res.status(record.state === 'pending' ? 202 : 409).json(publicRecord(record));
    };
    if (id !== undefined) {
      res.set('Cache-Control', 'no-store');
      if (typeof id !== 'string' || !ID.test(id))
        return res.status(400).json({
          error:
            'request_id must be 64 lowercase hexadecimal characters generated from 32 random bytes',
        });
      try {
        const existing = store.get(id);
        if (existing) {
          if (!exposes(existing) || existing.digest !== requestDigest(req.body))
            return res.status(409).json({ error: 'request_id already belongs to different input' });
          return existingReply(existing);
        }
      } catch {
        return res
          .status(503)
          .json({ error: 'Job persistence is unavailable; no work was started.' });
      }
    }
    if (store.failure)
      return res
        .status(503)
        .json({ error: 'Job persistence is unavailable; paid chat is disabled until repaired.' });
    if (id === undefined) return next();

    // The chat route calls begin AFTER validation and admission. Malformed,
    // rate-limited and unsigned requests must not consume receipt capacity.
    // Recheck identity here to close the race between two newly arrived IDs.
    const begin = () => {
      if (admitted) return true;
      try {
        const { created, record } = store.begin(id, req.body, build, req.chatInheritedCheckpoint);
        if (!created) {
          existingReply(record);
          return false;
        }
        admitted = true;
        return true;
      } catch (err) {
        res.status(err.status || 503).json({
          code: err.code ?? null,
          successor_id: err.successor_id ?? null,
          error: err.status
            ? err.message
            : 'Job intent could not be persisted; no work was started.',
        });
        return false;
      }
    };
    const checkpoint = (payload) => {
      if (!admitted) throw new Error('A request must be admitted before checkpointing');
      return store.checkpoint(id, payload);
    };
    req.chatJob = { id, begin, checkpoint };
    res.on('finish', () => {
      if (admitted && !completed) {
        try {
          store.interrupt(id, 'response_without_durable_payload');
        } catch (err) {
          store.failedCompletion(id, err);
        }
      }
    });
    res.json = (body) => {
      if (!admitted) return originalJson(body);
      if (completed) return res;
      try {
        const retryAfter = res.getHeader('Retry-After');
        const saved = store.complete(
          id,
          res.statusCode,
          body,
          retryAfter === undefined ? {} : { 'retry-after': String(retryAfter) }
        );
        completed = true;
        if (saved.state === 'interrupted') {
          res.status(503);
          return originalJson({
            ...publicRecord(saved),
            error:
              'A lyric tool stopped before its final result arrived. Accepted work is retained; recover this request_id before continuing.',
          });
        }
      } catch (err) {
        completed = true;
        store.failedCompletion(id, err);
        res.status(503);
        return originalJson({
          error:
            'The response could not be persisted. Recover this request_id before starting more work.',
          request_id: id,
          state: 'interrupted',
        });
      }
      return originalJson(body);
    };
    return withExecutionContext(
      {
        ...requestContext(),
        jobId: id,
        onCheckpoint: checkpoint,
        onProposerUsage: (payload) => store.proposerUsage(id, payload),
      },
      next
    );
  });
  return router;
}

export { runtimeSourceFingerprint } from './build_identity.js';

// A running service's identity, read again on each use until the asset check
// has passed and frozen from then on, exactly as one read at boot used to be.
// An identity taken from a check that timed out (or failed and was later
// repaired) would otherwise report its null asset fields for the life of the
// process. The configuration is the one at creation (boot): modules set
// defaults in the environment after boot (LYRIC_PROPOSER_MODEL, in chat.js),
// and a recovered identity must equal the one a clean boot froze.
export function liveBuildIdentity(env = process.env, assets = runtimeAssets) {
  let identity, from;
  env = { ...env };
  return () => {
    if (identity && from.ok) return identity;
    const current = assets();
    if (current !== from) {
      from = current;
      identity = runtimeBuildIdentity(env, current);
    }
    return identity;
  };
}

export function runtimeBuildIdentity(env = process.env, assets = runtimeAssets()) {
  const release = releaseIdentity(env);
  const config = {};
  for (const key of Object.keys(env).sort()) {
    if (
      /^(CHAT_|LYRIC_|MODEL_|GEMINI_MODEL$|TRUSTED_PROXY_HOPS$)/.test(key) &&
      !/(?:_KEY|_SECRET|_TOKEN|_SECRET_FILE)$/.test(key)
    )
      config[key] = env[key];
  }
  return Object.freeze({
    ...release,
    source_sha256: runtimeSourceFingerprint(),
    config_sha256: crypto.createHash('sha256').update(canonical(config)).digest('hex'),
    node: process.version,
    assets_sha256: assets.assets_sha256,
    asset_manifest_sha256: assets.manifest_sha256,
    python: assets.python,
    nltk: assets.nltk,
  });
}
