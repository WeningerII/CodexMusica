#!/usr/bin/env node
// Exercise the actual bridge's synchronous admission/retention boundary.
// Cancellation precedes the first execution microtask: no grading throughput
// or completed queued-work claim is made, and no Python child may be spawned.
import fs from 'node:fs';
import crypto from 'node:crypto';
import childProcess from 'node:child_process';
import path from 'node:path';
import { syncBuiltinESMExports } from 'node:module';
import { performance } from 'node:perf_hooks';
import { pathToFileURL, fileURLToPath } from 'node:url';
import { _workerInternals, lyricCapacity } from '../mcp/lyric_tools.js';

// Count the exact JSON wire size without allocating a serialized whole draft.
// The capacity fixture retains dense arrays of strings; refuse other shapes.
export function draftJsonBytes(lines) {
  if (!Array.isArray(lines)) throw new TypeError('Expected a draft array');
  let size = 2 + Math.max(0, lines.length - 1);
  for (const line of lines) {
    if (typeof line !== 'string') throw new TypeError('Expected a draft line string');
    size += Buffer.byteLength(JSON.stringify(line));
  }
  return size;
}

function cgroupBytes(name) {
  try {
    const raw = fs.readFileSync('/sys/fs/cgroup/' + name, 'utf8').trim();
    return /^\d+$/.test(raw) ? Number(raw) : null;
  } catch {
    return null;
  }
}
function memory() {
  return {
    ...process.memoryUsage(),
    cgroup_current: cgroupBytes('memory.current'),
    cgroup_peak: cgroupBytes('memory.peak'),
  };
}
function alive(pid) {
  if (!Number.isSafeInteger(pid) || pid < 1) return false;
  try {
    process.kill(pid, 0);
    return true;
  } catch {
    return false;
  }
}
// Exported for scripts/test_capacity_children.mjs, which drives it against a
// REAL dying process. Until M-290 nothing in this repository read this function
// at all: it ran only inside a live capacity shard, so the one defect it had —
// a single ENOENT nulling the entire inventory — could only ever be found by a
// red matrix in CI, and was.
// INSTRUMENTATION ONLY (#612). The resident capacity server publishes its own
// process.memoryUsage() and startup phase to `file` for the sampler to copy
// into each peak sample. A failed write or rename (ENOSPC, a vanished
// directory) must never take the measured server down, from its interval or
// from a phase change during startup: it is counted, and the next publication
// that does land carries the count and the last error code.
export function memoryPublisher(
  file,
  {
    writeFileSync = fs.writeFileSync,
    renameSync = fs.renameSync,
    memoryUsage = () => process.memoryUsage(),
    now = Date.now,
    uptime = () => process.uptime(),
  } = {}
) {
  const ms = () => Math.round(uptime() * 1000);
  const phases = { module_body: ms() };
  let phase = 'module_body';
  let failures = 0;
  let lastError = null;
  function publish() {
    try {
      const record = {
        version: 1,
        pid: process.pid,
        wall_ms: now(),
        uptime_ms: ms(),
        phase,
        phases,
        publish_failures: failures,
        last_publish_error: lastError,
        memory: memoryUsage(),
      };
      writeFileSync(file + '.tmp', JSON.stringify(record) + '\n', { mode: 0o600 });
      renameSync(file + '.tmp', file);
      return true;
    } catch (error) {
      failures += 1;
      lastError = (error && (error.code || error.name)) || 'error';
      return false;
    }
  }
  function enterPhase(name) {
    phase = name;
    phases[name] = ms();
    publish();
  }
  return {
    publish,
    enterPhase,
    get failures() {
      return failures;
    },
  };
}

export function instrumentChildren(pid) {
  if (!Number.isSafeInteger(pid) || pid < 1) return null;
  let ids;
  try {
    ids = fs.readFileSync(`/proc/${pid}/task/${pid}/children`, 'utf8').trim();
  } catch {
    // The children file itself is the whole inventory: unreadable means we do
    // not know what the instrument was running, and that is not a fact to
    // guess at. Missing proc evidence must remain missing.
    return null;
  }
  return (ids ? ids.split(/\s+/).map(Number) : []).map((child) => {
    // ONE DYING CHILD MUST NOT ERASE THE OTHERS (`MISSING.md` M-290). This
    // sample reads three /proc files per child and they are not atomic: a
    // process that exits between them leaves `cmdline` empty, makes the `cwd`
    // readlink throw ENOENT, and drops `VmRSS` from a `status` that still
    // exists. Until 2026-09-15 a single ENOENT anywhere in this loop was
    // caught OUTSIDE it and nulled the ENTIRE list, so one incidental
    // short-lived process could destroy the evidence for the long-running
    // lyric child the proof is actually about — and the capacity matrix went
    // red naming neither the child nor the reason. Each child is now sampled
    // under its own guard and an unsampleable one is recorded as PRESENT AND
    // UNIDENTIFIED rather than dropped, invented, or allowed to poison its
    // siblings.
    try {
      return childRow(
        child,
        fs.readFileSync(`/proc/${child}/cmdline`, 'utf8').split('\0'),
        fs.readlinkSync(`/proc/${child}/cwd`),
        fs.readFileSync(`/proc/${child}/status`, 'utf8')
      );
    } catch {
      return { pid: child, kind: null, rss: null };
    }
  });
}

// One child's row from the three /proc reads `instrumentChildren` took for it.
// Pure, so the half-sampled states a live process cannot be held in on demand
// can be tested directly (`scripts/test_capacity_children.mjs`).
export function childRow(pid, argv, cwd, status) {
  const rss = /^VmRSS:\s+(\d+)\s+kB$/m.exec(status);
  // A RESIDENT SET OF ZERO IS NOT A MEASUREMENT. `VmRSS: 0 kB` is a process
  // that has released every page, and a `status` with no `VmRSS` line is one
  // that is exiting: in exit teardown the kernel releases a process's memory
  // before its `cwd`, so for tens of milliseconds on a large child every read
  // succeeds, `cmdline` is empty and `status` has no `VmRSS`. Neither can
  // evidence the memory overlap this record exists to prove, and recording 0
  // would let a process that is gone in all but name satisfy that proof.
  // Unknown is the conservative direction: it makes the overlap harder to
  // show, never easier.
  //
  // AND UNKNOWN MEMORY IS RECORDED AS A WHOLLY UNKNOWN CHILD, kind included
  // (`MISSING.md` M-290, amended 2026-10-05). The row contract is "identified
  // with real bytes, or declared unknown — never half": the validator
  // (`scripts/lyrics_capacity_runtime.py`) refuses a kind without an rss, and
  // this file's own test pins the same rule. Until 2026-10-05 this function
  // kept the kind beside `rss: null`, the one half-declared shape that
  // contract refuses, and an exiting child sampled that way turned a capacity
  // cell red with `{'pid': 41, 'kind': 'other', 'rss': None}` after every
  // measured verb had run to completion. A child whose memory is unknown
  // cannot count as a lyric child either way, so declaring it unknown whole
  // drops no evidence the validator could use.
  const bytes = rss ? Number(rss[1]) * 1024 : 0;
  if (!(bytes > 0)) return { pid, kind: null, rss: null };
  const cli = fileURLToPath(new URL('../lyric-harness/lyric_harness.py', import.meta.url));
  const worker = fileURLToPath(new URL('../mcp/worker.py', import.meta.url));
  const slot = argv.findIndex((arg, index) => index > 0 && path.resolve(cwd, arg) === cli);
  const kind =
    slot > 0 && ['song', 'finish'].includes(argv[slot + 1])
      ? 'cli-' + argv[slot + 1]
      : argv.some((arg, index) => index > 0 && path.resolve(cwd, arg) === worker)
        ? 'worker'
        : 'other';
  return { pid, kind, rss: bytes };
}

export function hasLyricRssOverlap(children) {
  return (
    children?.filter(
      ({ kind, rss }) => ['cli-song', 'cli-finish', 'worker'].includes(kind) && rss > 0
    ).length === 1
  );
}

export function queuePressureDue(last, now, readChildren) {
  if (!last || now - last.finishedAt >= 20000) return true;
  return !last.overlapSeen && hasLyricRssOverlap(readChildren());
}

function payload(bytes, index) {
  const overhead = Buffer.byteLength(JSON.stringify(['--help', '']));
  const length = bytes - overhead;
  if (length < 32) throw new Error('Declared queue budget cannot carry the synthetic probe');
  const raw = Buffer.alloc(length, 120);
  raw.write(String(index), 0, 'ascii');
  raw.write('\u0100', length - 2, 'utf8');
  const args = ['--help', raw.toString('utf8')];
  if (Buffer.byteLength(JSON.stringify(args)) !== bytes)
    throw new Error('Queue probe bytes do not match the actual admission charge');
  return args;
}

export async function queuePressure(phase, { requestId, instrumentPid = null } = {}) {
  const initial = lyricCapacity();
  if (initial.admitted || initial.queued || initial.active || _workerInternals.pid() !== null)
    throw new Error('Queue pressure requires the actual idle, unstarted server bridge');
  if (initial.maxAdmitted < 2 || initial.maxInputBytes < initial.maxAdmitted * 128)
    throw new Error('Queue configuration cannot support independent count/byte probes');
  if (!['count', 'bytes', 'full'].includes(phase)) throw new Error('Unknown queue pressure phase');
  const n = initial.maxAdmitted - (phase === 'bytes' ? 1 : 0);
  const total =
    phase === 'count' ? Math.min(initial.maxInputBytes - 16, n * 1024) : initial.maxInputBytes;
  const base = Math.floor(total / n),
    extra = total % n;
  const controllers = [],
    pending = [],
    fingerprints = [];
  let spawnCalls = 0;
  const originalSpawn = childProcess.spawn;
  childProcess.spawn = function (...args) {
    spawnCalls++;
    return originalSpawn.apply(this, args);
  };
  // The production bridge imports this actual builtin by name. Observe its
  // spawn calls, forwarding unchanged; restore the builtin after settlement.
  syncBuiltinESMExports();
  const started = performance.now(),
    beforeMemory = memory();
  let held,
    retainedMemory,
    overflow,
    after,
    settled,
    afterMemory,
    instrumentAliveAtLoad,
    childrenAtLoad;
  try {
    for (let index = 0; index < n; index++) {
      const args = payload(base + (index < extra ? 1 : 0), index);
      fingerprints.push(crypto.createHash('sha256').update(args[1]).digest('hex'));
      const controller = new AbortController();
      controllers.push(controller);
      pending.push(
        _workerInternals.runVerb(args, {
          signal: controller.signal,
          deadlineAt: performance.now() + 5000,
        })
      );
    }
    held = lyricCapacity();
    retainedMemory = memory();
    instrumentAliveAtLoad = alive(instrumentPid);
    childrenAtLoad = instrumentChildren(instrumentPid);
    const beforeOverflow = JSON.stringify(held);
    const overflowPromise = _workerInternals.runVerb(['--help'], {
      deadlineAt: performance.now() + 5000,
    });
    if (JSON.stringify(lyricCapacity()) !== beforeOverflow)
      throw new Error('Overflow request changed admitted queue state');
    // No await, event-loop yield or child execution occurs before cancellation.
    for (const controller of controllers) controller.abort();
    overflow = await overflowPromise;
    settled = await Promise.all(pending);
    after = lyricCapacity();
    afterMemory = memory();
  } finally {
    for (const controller of controllers) controller.abort();
    await Promise.allSettled(pending);
    childProcess.spawn = originalSpawn;
    syncBuiltinESMExports();
  }
  const result = {
    version: 1,
    phase,
    request_id: requestId || 'isolated',
    server_pid: process.pid,
    instrument_pid: instrumentPid,
    instrument_alive: instrumentAliveAtLoad,
    instrument_children: childrenAtLoad,
    wall_ms: performance.now() - started,
    initial,
    retained: held,
    after,
    payload_bytes: total,
    payload_count: n,
    distinct_payloads: new Set(fingerprints).size,
    overflow_input_bytes: Buffer.byteLength(JSON.stringify(['--help'])),
    overflow: {
      code: overflow.error_code,
      path: overflow.path,
      busy: overflow.busy,
      retryable: overflow.retryable,
    },
    settled: settled.length,
    cancelled: settled.filter((row) => row.cancelled === true && row.path === 'killed').length,
    spawn_calls: spawnCalls,
    worker_pid_after: _workerInternals.pid(),
    memory_before: beforeMemory,
    memory_retained: retainedMemory,
    memory_after: afterMemory,
    scope:
      'Actual bridge admission, retained payloads, overflow refusal and cancellation cleanup. No queued execution throughput; no additional Python process.',
  };
  if (
    spawnCalls ||
    result.worker_pid_after !== null ||
    after.admitted ||
    after.admittedBytes ||
    after.queued ||
    after.active ||
    result.cancelled !== n ||
    overflow.error_code !== 'PYTHON_BUSY'
  )
    throw new Error('Actual queue pressure did not cancel cleanly without spawning');
  return result;
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const path = process.argv[2];
  if (!path) throw new Error('Usage: lyrics_capacity_queue.mjs OUTPUT_JSON');
  const rows = [];
  for (const phase of ['count', 'bytes', 'full']) rows.push(await queuePressure(phase));
  fs.writeFileSync(
    path,
    JSON.stringify(
      {
        version: 1,
        scope: 'Isolated queue component; no resident-cache or active-grader overlap claim',
        rows,
      },
      null,
      2
    ) + '\n'
  );
}
