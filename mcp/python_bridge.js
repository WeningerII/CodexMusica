import { toolDeliveryReserveMs } from './budget.js';
// Serial harness execution with one deadline from admission to result. The
// transport streams control records so a killed Python process cannot erase
// its last accepted checkpoint or turn unknown provider usage into zero.
import { spawn } from 'node:child_process';
import { StringDecoder } from 'node:string_decoder';
import { performance } from 'node:perf_hooks';
import { randomBytes } from 'node:crypto';
import { readFile, stat } from 'node:fs/promises';
import { SONG_SCOPE } from './song_scope.js';

const CHECKPOINT = '  lyric checkpoint: ';
const USAGE = '  proposer event: ';
const RESULT = '  lyric result: ';
// ~~8 MiB~~ -> 18 MiB 2026-10-04: a control record carries a checkpoint, which
// grew x2.25 with STATE_DECODED_BYTES (owner's ruling).
const CONTROL_CAP = 18 * 1024 * 1024;
const READER_FRAME_CAP = 2 * 1024 * 1024 + 16384;
const positiveInteger = (value, fallback) =>
  Number.isSafeInteger(Number(value)) && Number(value) > 0 ? Number(value) : fallback;
export const PYTHON_MAX_ADMITTED = positiveInteger(process.env.LYRIC_QUEUE_MAX_JOBS, 16);
export const PYTHON_MAX_INPUT_BYTES = positiveInteger(
  process.env.LYRIC_QUEUE_MAX_BYTES,
  32 * 1024 * 1024
);

function interrupted(message, flags = {}) {
  return Object.assign(new Error(message), flags);
}

// THE COARSE STAGE A CALL WAS IN WHEN IT ENDED (`MISSING.md` M-279, repair
// 3). Run 34626453606 banked thirteen ten-minute `lyric_revise` kills whose
// rows said `proposer_calls: 0` — where the time was NOT — and nothing said
// where it WAS; six of the thirteen never reached the cook at all. The
// capture already reads every control record the harness streams, so this is
// an observation and not an inference, and it separates proposer time from
// the rest of the revise path without timing anything new. The vocabulary is
// closed and identifier-shaped, and only a record carrying this invocation's
// own nonce can set it: no lyric, no model text and no capability reaches it.
export const BRIDGE_STAGES = [
  'not_started',
  'spawned',
  'checkpointed',
  'started',
  'grading',
  'proposing',
  'proposal_completed',
  'accepted',
  'finished',
  'proposer_call',
  'proposer_returned',
  'result_recorded',
];

// WHAT A KILLED CALL STILL HAD (M-279, repair 1). The recovery schema
// already carries phase, round, completed proposals and accepted lines, and
// an interrupted call simply never populated them — so thirteen calls that
// ran ten minutes each handed back nothing at all. Nothing is invented here:
// every field is read off a control record this invocation's nonce admitted,
// and a field never observed stays null (doctrine 20 — absent is not zero).
export function retainedOf(result) {
  const cp = result?.checkpoint && typeof result.checkpoint === 'object' ? result.checkpoint : null;
  const usage =
    result?.proposer_record && typeof result.proposer_record === 'object'
      ? result.proposer_record
      : null;
  const count = (value) => (Array.isArray(value) ? value.length : null);
  const whole = (value) => (Number.isSafeInteger(value) ? value : null);
  return {
    stage: BRIDGE_STAGES.includes(result?.stage) ? result.stage : 'spawned',
    phase: typeof cp?.status === 'string' ? cp.status : null,
    round: whole(cp?.round),
    completed_proposals: count(cp?.proposals),
    accepted_lines: count(cp?.accepted_lines),
    proposer_calls: whole(usage?.calls),
    proposer_in_flight: typeof usage?.in_flight === 'boolean' ? usage.in_flight : null,
  };
}

// Only bridge control flow can establish this stage. Even a genuine
// checkpoint came from a harness that already ran.
const beforeStart = Symbol();
function expired(message, cancelled) {
  return interrupted(message, { cancelled, timedOut: !cancelled, [beforeStart]: !cancelled });
}
function dispatched(options) {
  if (options.admission) options.admission.dispatched = true;
  if (options.context.lyricInvocation) options.context.lyricInvocation.dispatched = true;
}

function capture(maxBytes, context = {}, controlToken) {
  const streams = { stdout: '', stderr: '' };
  const pending = { stdout: '', stderr: '' };
  const bytes = { stdout: 0, stderr: 0 };
  let checkpoint;
  let proposer_record;
  let lyric_result;
  let stage = 'spawned';
  let unjournalledDispatch = false;
  let unknownAtQuestionStart = 0;
  const keep = (stream, text) => {
    bytes[stream] += Buffer.byteLength(text);
    if (bytes[stream] > maxBytes)
      throw interrupted(`harness output exceeds ${maxBytes} bytes`, { overflowed: true });
    streams[stream] += text;
  };
  const line = (stream, text) => {
    if (
      stream === 'stdout' &&
      (text.startsWith(CHECKPOINT) || text.startsWith(USAGE) || text.startsWith(RESULT))
    ) {
      const prefix = text.startsWith(CHECKPOINT)
        ? CHECKPOINT
        : text.startsWith(RESULT)
          ? RESULT
          : USAGE;
      if (Buffer.byteLength(text) > CONTROL_CAP)
        throw interrupted('harness control record exceeds cap', {
          overflowed: true,
          cap: 'control',
        });
      let record;
      try {
        record = JSON.parse(text.slice(prefix.length));
      } catch {
        keep(stream, text);
        return;
      }
      // Lyrics and model output are untrusted text. Only a control record
      // carrying this invocation's private nonce may change runtime state.
      if (!record || record.transport_token !== controlToken) {
        keep(stream, text);
        return;
      }
      delete record.transport_token;
      if (prefix === CHECKPOINT) {
        checkpoint = record;
        // M-279: the latest admitted record IS the stage. A checkpoint whose
        // status the vocabulary does not name still says a checkpoint arrived.
        stage =
          record.status !== 'not_started' && BRIDGE_STAGES.includes(record.status)
            ? record.status
            : 'checkpointed';
        unjournalledDispatch = false;
        unknownAtQuestionStart = proposer_record?.unknown_attempts || 0;
        context.onCheckpoint?.(record);
      } else if (prefix === RESULT) {
        if (record.version === 1 && record.sweep_interval?.version === 1)
          context.onSweepSaveStart?.();
        lyric_result = record;
        stage = 'result_recorded';
      } else {
        proposer_record = record;
        stage = record.in_flight ? 'proposer_call' : 'proposer_returned';
        if (record.in_flight || ['response', 'ok', 'empty'].includes(record.status))
          unjournalledDispatch = true;
        if (
          record.status === 'rejected' &&
          (record.unknown_attempts || 0) <= unknownAtQuestionStart
        )
          unjournalledDispatch = false;
        context.onProposerUsage?.(record);
      }
    } else keep(stream, text);
  };
  return {
    append(stream, text) {
      pending[stream] += text;
      let end;
      while ((end = pending[stream].indexOf('\n')) !== -1) {
        const text = pending[stream].slice(0, end + 1);
        pending[stream] = pending[stream].slice(end + 1);
        line(stream, text);
      }
      const control =
        stream === 'stdout' &&
        (pending[stream].startsWith(CHECKPOINT) ||
          pending[stream].startsWith(USAGE) ||
          pending[stream].startsWith(RESULT));
      // A control-prefixed line still arriving is a machine record, and it is
      // refused as one: the same message, and the same cap named, as a whole one.
      if (control && Buffer.byteLength(pending[stream]) > CONTROL_CAP)
        throw interrupted('harness control record exceeds cap', {
          overflowed: true,
          cap: 'control',
        });
      if (!control && Buffer.byteLength(pending[stream]) > maxBytes)
        throw interrupted('harness output exceeds its record cap', { overflowed: true });
    },
    finish() {
      for (const stream of ['stdout', 'stderr']) {
        if (pending[stream]) {
          const text = pending[stream];
          pending[stream] = '';
          line(stream, text);
        }
      }
    },
    result() {
      return {
        ...streams,
        checkpoint,
        proposer_record,
        lyric_result,
        stage,
        accounting_unknown: Boolean(proposer_record?.in_flight || proposer_record?.usage_unknown),
        uncertain_proposal: Boolean(checkpoint?.status === 'proposing' && unjournalledDispatch),
      };
    },
  };
}

export function createPythonBridge({
  python,
  harnessDir,
  workerPath,
  harnessEnv,
  timeoutMs,
  maxOutputBytes,
  workerEnabled = true,
  getContext = () => ({}),
  openKitchenBudget,
  onLifecycle = () => {},
  maxAdmitted = PYTHON_MAX_ADMITTED,
  maxInputBytes = PYTHON_MAX_INPUT_BYTES,
}) {
  if (
    !Number.isSafeInteger(maxAdmitted) ||
    maxAdmitted < 1 ||
    !Number.isSafeInteger(maxInputBytes) ||
    maxInputBytes < 1
  )
    throw new TypeError('Python queue limits must be positive integers');
  const admissions = new Set();
  let admittedBytes = 0;
  const queue = [];
  let active = false;
  let worker = null;
  // M-187(a): how many warm replies THIS worker process has answered. The
  // engagement question is about memos, and a memo lives inside the process
  // that built it — a worker that spawned but has answered nothing is as cold
  // as no worker at all. Reset on spawn and on kill so the count can never
  // outlive the process it describes.
  let served = 0;
  let protocol = '';
  let nextId = 1;
  let waiter = null;
  // Songs whose memos the warm worker is to delete (forgetScope). Sent only
  // between requests: during one, the worker may be reading its own replies
  // on stdin (a reader's acknowledgements).
  const forgets = new Set();
  const flushForgets = () => {
    if (!worker || waiter || !forgets.size) return;
    try {
      for (const scope of forgets)
        worker.stdin.write(JSON.stringify({ family: 'forget', scope }) + '\n');
    } catch {
      /* a worker that cannot be written to is killed, and its memos with it */
    }
    forgets.clear();
  };
  let reaping = Promise.resolve();
  let reapingChild = null;
  const children = new WeakMap();
  const terminate = (child) => {
    if (!child) return;
    try {
      // A grading verb can fork helpers. Killing only its leader leaves
      // those helpers alive and their inherited stdout pipe open.
      if (process.platform !== 'win32' && child.pid) process.kill(-child.pid, 'SIGKILL');
      else child.kill('SIGKILL');
    } catch (error) {
      if (error.code !== 'ESRCH') child.kill('SIGKILL');
    }
  };
  const kill = (why = interrupted('worker died')) => {
    const old = worker;
    const pending = waiter;
    worker = null;
    waiter = null;
    forgets.clear();
    served = 0;
    protocol = '';
    const lifecycle = old && children.get(old);
    if (old && !lifecycle?.closed) {
      reapingChild = old;
      // Idle workers are unref'd so they do not own application lifetime.
      // Once cleanup has been requested, its promised 'close' must keep
      // Node alive even when no HTTP server or test runner is holding it.
      old.ref();
      old.stdin?.ref?.();
      old.stdout?.ref?.();
      terminate(old);
    }
    const closed = lifecycle?.promise || reaping;
    reaping = closed;
    if (pending) {
      // SIGKILL is a request to the kernel, not proof that memory and pipes
      // are gone. Only 'close' permits recovery, fallback or another job.
      let timer;
      Promise.race([
        closed.then(() => true),
        new Promise((resolve) => {
          timer = setTimeout(() => resolve(false), 750);
        }),
      ]).then((reaped) => {
        clearTimeout(timer);
        if (!reaped) why.terminationPending = true;
        pending.reject(why);
      });
    }
    return closed;
  };
  const spawnWorker = () => {
    const child = spawn(python, [workerPath], {
      cwd: harnessDir,
      stdio: ['pipe', 'pipe', 'ignore'],
      env: harnessEnv(),
      detached: process.platform !== 'win32',
    });
    let resolveClose;
    const lifecycle = {
      closed: false,
      promise: new Promise((resolve) => {
        resolveClose = resolve;
      }),
    };
    children.set(child, lifecycle);
    child.once('close', () => {
      lifecycle.closed = true;
      if (reapingChild === child) reapingChild = null;
      onLifecycle({ event: 'close', pid: child.pid, path: 'warm' });
      resolveClose();
    });
    onLifecycle({ event: 'spawn', pid: child.pid, path: 'warm' });
    worker = child;
    served = 0;
    child.unref();
    child.stdin.unref?.();
    child.stdout.unref?.();
    child.stdout.setEncoding('utf8');
    child.stdout.on('data', (chunk) => {
      if (worker !== child) return;
      protocol += chunk;
      let end;
      while ((end = protocol.indexOf('\n')) !== -1) {
        const line = protocol.slice(0, end);
        protocol = protocol.slice(end + 1);
        if (!line.trim()) continue;
        try {
          const reply = JSON.parse(line);
          if (!waiter || reply.id !== waiter.id) continue;
          if (reply.event === 'reader_checkpoint') {
            if (
              waiter.family !== 'reader' ||
              Buffer.byteLength(line) > READER_FRAME_CAP ||
              reply.data?.provider_calls !== 0
            )
              throw interrupted('unreadable reader checkpoint', { code: 'READER_PROTOCOL' });
            const current = waiter;
            // Python waits for this acknowledgement. No cursor advances until
            // the sink has fsynced its pages and fenced checkpoint pointer.
            Promise.resolve()
              .then(() => current.onReaderCheckpoint(reply.data))
              .then((ack = {}) => {
                if (waiter !== current || worker !== child) return;
                const reason =
                  ack.stop_reason ||
                  current.shouldStop?.() ||
                  (queue.some((job) => job.family !== 'reader') ? 'YIELD' : null) ||
                  (performance.now() >= current.readerDeadlineAt ? 'LEASE_EXHAUSTED' : null);
                child.stdin.write(
                  JSON.stringify({
                    id: current.id,
                    event: 'reader_ack',
                    continue: !reason && !reply.data.done,
                    reason: reason || (reply.data.done ? 'COMPLETE' : null),
                    added_page_paths: ack.added_page_paths || [],
                  }) + '\n'
                );
              })
              .catch((error) => {
                if (waiter === current) kill(error);
              });
          } else if (reply.event === 'output') waiter.capture.append(reply.stream, reply.data);
          else if (typeof reply.code === 'number') {
            // Accept the old final-frame shape as well during rollout.
            if (reply.stdout) waiter.capture.append('stdout', reply.stdout);
            if (reply.stderr) waiter.capture.append('stderr', reply.stderr);
            waiter.capture.finish();
            const current = waiter;
            waiter = null;
            flushForgets();
            // Counted on the ANSWER, never on the dispatch: a request the
            // worker was handed and died on populated nothing.
            served++;
            current.resolve({
              code: reply.code,
              ...current.capture.result(),
              ...(current.family === 'reader'
                ? { reader_result: reply.reader_result, error_code: reply.error_code }
                : {}),
            });
          } else throw interrupted('unreadable worker reply', { protocolError: true });
        } catch (error) {
          kill(error);
          return;
        }
      }
      // Frames are <= 16 KiB code points, including JSON escaping. This cap
      // protects framing only; decoded stdout and stderr have identical caps
      // on both execution paths.
      if (
        Buffer.byteLength(protocol) > (waiter?.family === 'reader' ? READER_FRAME_CAP : 1024 * 1024)
      )
        kill(interrupted('worker protocol frame exceeds cap', { protocolError: true }));
    });
    child.stdin.on('error', (error) => {
      if (worker === child) kill(error);
    });
    child.on('error', (error) => {
      if (worker === child) {
        console.error(
          '[lyric] warm worker unavailable',
          JSON.stringify({
            event: 'worker_spawn_error',
            code: /^[A-Z0-9_]+$/.test(error.code || '') ? error.code : 'UNKNOWN',
          })
        );
        kill(error);
      }
    });
    child.on('close', (code, signal) => {
      if (worker === child) {
        console.error(
          '[lyric] warm worker exited',
          JSON.stringify({
            event: 'worker_exit',
            code,
            signal,
            active: Boolean(waiter),
          })
        );
        kill();
      }
    });
    return child;
  };
  const limits = (options) => {
    const context = options?.context || getContext() || {};
    const now = Date.now();
    const at = performance.now();
    // Each source's monotonic value is authoritative; its epoch projection
    // is only a compatibility fallback, never a second independent clock.
    const deadline = (source) =>
      Number.isFinite(source?.deadlineAt)
        ? source.deadlineAt
        : Number.isFinite(source?.deadlineMs)
          ? at + source.deadlineMs - now
          : Infinity;
    const external = Math.min(deadline(options), deadline(context));
    // Leave response serialization/SDK delivery headroom when an upstream
    // deadline exists. A short test or caller deadline gets proportional room.
    const reserve = Number.isFinite(external)
      ? toolDeliveryReserveMs(external - at)
      : 0;
    const signals = [...new Set([options?.signal, context.signal].filter(Boolean))];
    const signal = signals.length > 1 ? AbortSignal.any(signals) : signals[0];
    const callTimeoutMs =
      options?.family === 'reader'
        ? Math.min(605000, positiveInteger(options?.timeoutMs, 605000))
        : timeoutMs;
    const deadlineAt = Math.min(at + callTimeoutMs, external - reserve);
    const deadlineMs = now + deadlineAt - at;
    // THE WALL, NAMED (M-279, repair 2). The turn wall says
    // `stopped_detail: {seconds, cap_seconds}` and a reader can see it; the
    // tool budget named nothing and existed in run 34626453606's record only
    // as thirteen kills clustered at 599.0-599.1 s. The deadline is a
    // MINIMUM of this tool budget and any caller deadline less its delivery
    // reserve, so a cap alone would still not say which clock ended the
    // call: `bound_by` says which one. Reported, never changed — no budget
    // value is read or written here that was not already computed above.
    const callerAt = Number.isFinite(external) ? external - reserve : Infinity;
    const toolDeadline = {
      tool_budget_ms: Math.round(callTimeoutMs),
      caller_deadline_ms: Number.isFinite(external) ? Math.round(external - at) : null,
      reserve_ms: Math.round(reserve),
      cap_ms: Math.round(deadlineAt - at),
      bound_by: at + callTimeoutMs <= callerAt ? 'tool_budget' : 'caller_deadline',
    };
    return {
      ...options,
      context: { ...context, signal, deadlineAt, deadlineMs },
      controlToken: randomBytes(16).toString('hex'),
      signal,
      deadlineMs,
      deadlineAt,
      toolDeadline,
    };
  };
  const admit = ({ bytes = 0, context = getContext() || {}, signal } = {}) => {
    if (!Number.isSafeInteger(bytes) || bytes < 0)
      throw interrupted('Python admission needs a nonnegative input byte count', {
        code: 'BAD_REQUEST',
      });
    if (signal?.aborted || context.signal?.aborted)
      throw interrupted('harness request cancelled before admission', { cancelled: true });
    if (admissions.size >= maxAdmitted || bytes > maxInputBytes - admittedBytes)
      throw interrupted('The lyric worker is busy; retry after current work completes.', {
        [beforeStart]: !context.lyricInvocation?.dispatched,
        code: 'PYTHON_BUSY',
        retryable: true,
        busy: true,
      });
    const token = {
      bytes,
      started: false,
      releaseRequested: false,
      release() {
        // Once queued, the bridge owns release through completion/reaping.
        if (token.started) {
          token.releaseRequested = true;
          return;
        }
        if (admissions.delete(token)) admittedBytes -= token.bytes;
      },
    };
    admissions.add(token);
    admittedBytes += bytes;
    return token;
  };
  const release = (token, owned = true) => {
    token.started = false;
    if (owned || token.releaseRequested) token.release();
  };
  const pump = () => {
    if (active || !queue.length) return;
    const job = queue.shift();
    active = true;
    job.started = true;
    job.cleanup();
    const complete = async () => {
      await reaping;
      release(job.admission, job.owned);
      active = false;
      pump();
    };
    Promise.resolve()
      .then(job.execute)
      .then(
        async (result) => {
          if (result.termination_pending) {
            job.resolve(result);
            await complete();
          } else {
            await complete();
            job.resolve(result);
          }
        },
        async (error) => {
          await complete();
          job.reject(error);
        }
      );
  };
  // The writer's model for this request: the chat's model picker sets
  // `proposerModel` on the context; otherwise it is the harness's own. Sent
  // every time, because the warm worker clears a per-request key a request
  // leaves out (worker.py REQUEST_ENV).
  const writerModelOf = (options) => {
    const model = options.context.proposerModel ?? harnessEnv().LYRIC_PROPOSER_MODEL;
    return typeof model === 'string' ? { LYRIC_PROPOSER_MODEL: model } : {};
  };
  const requestEnv = (options) => ({
    ...options.budgetEnv,
    ...writerModelOf(options),
    LYRIC_CONTROL_TOKEN: options.controlToken,
    LYRIC_REQUEST_DEADLINE_MS: String(Date.now() + options.deadlineAt - performance.now()),
    ...(options.checkpointPath ? { LYRIC_CHECKPOINT_PATH: options.checkpointPath } : {}),
    ...(options.context.kitchenBudgetUsd != null
      ? { LYRIC_PROPOSER_BUDGET_USD: String(options.context.kitchenBudgetUsd) }
      : {}),
    // ONE SONG'S MEMOS ARE ITS OWN (song_scope.js). A lyric session's call
    // runs in the worker under its song's own memo namespace
    // (quality/memo_scope.py), and with the persistent field store off, so
    // nothing an earlier song computed, nor its counts, reaches this one. A
    // call outside a session keeps the worker's shared namespace and the
    // operator's field store setting.
    ...(SONG_SCOPE(options.context.songScope)
      ? { LYRIC_MEMO_SCOPE: options.context.songScope, LYRIC_FIELD_STORE: '0' }
      : harnessEnv().LYRIC_FIELD_STORE != null
        ? { LYRIC_FIELD_STORE: String(harnessEnv().LYRIC_FIELD_STORE) }
        : {}),
  });
  const warm = (args, options = limits({})) =>
    new Promise((resolve, reject) => {
      const captured = capture(maxOutputBytes, options.context, options.controlToken);
      if (options.signal?.aborted || performance.now() >= options.deadlineAt)
        return reject(
          expired(
            options.signal?.aborted
              ? 'harness request cancelled before execution'
              : 'harness request expired before execution',
            Boolean(options.signal?.aborted)
          )
        );
      dispatched(options);
      const child = worker || spawnWorker();
      const id = nextId++;
      let timer;
      const abort = () => kill(interrupted('harness request cancelled', { cancelled: true }));
      const cleanup = () => {
        clearTimeout(timer);
        options.signal?.removeEventListener('abort', abort);
      };
      waiter = {
        id,
        capture: captured,
        family: options.family || 'lyrics',
        onReaderCheckpoint: options.onReaderCheckpoint,
        shouldStop: options.shouldStop,
        readerDeadlineAt:
          performance.now() + Math.min(600000, options.readerPayload?.lease_ms || 600000),
        resolve: (result) => {
          cleanup();
          resolve(result);
        },
        reject: (error) => {
          cleanup();
          reject(Object.assign(error, captured.result()));
        },
      };
      timer = setTimeout(
        () => kill(interrupted('verb killed at the shared tool deadline', { timedOut: true })),
        Math.max(1, options.deadlineAt - performance.now())
      );
      options.signal?.addEventListener('abort', abort, { once: true });
      child.stdin.write(
        JSON.stringify({
          id,
          family: options.family || 'lyrics',
          argv: args,
          ...(options.family === 'reader' ? { reader: options.readerPayload } : {}),
          env: requestEnv(options),
        }) + '\n'
      );
    });
  const cold = (args, options = limits({})) =>
    new Promise((resolve) => {
      const captured = capture(maxOutputBytes, options.context, options.controlToken);
      if (options.signal?.aborted || performance.now() >= options.deadlineAt)
        return resolve(
          failure(
            args,
            expired(
              options.signal?.aborted
                ? 'harness request cancelled before execution'
                : 'harness request expired before execution',
              Boolean(options.signal?.aborted)
            )
          )
        );
      dispatched(options);
      const child = spawn(python, ['-u', 'lyric_harness.py', ...args], {
        cwd: harnessDir,
        env: { ...harnessEnv(), ...requestEnv(options) },
        stdio: ['ignore', 'pipe', 'pipe'],
        detached: process.platform !== 'win32',
      });
      onLifecycle({
        event: 'spawn',
        pid: child.pid,
        path: 'cold',
        remaining_ms: Math.max(0, options.deadlineAt - performance.now()),
      });
      let reason;
      let timer;
      const stop = (error) => {
        reason ||= error;
        terminate(child);
      };
      const abort = () => stop(interrupted('harness request cancelled', { cancelled: true }));
      for (const stream of ['stdout', 'stderr']) {
        const decoder = new StringDecoder('utf8');
        child[stream].on('data', (chunk) => {
          try {
            captured.append(stream, decoder.write(chunk));
          } catch (error) {
            stop(error);
          }
        });
        child[stream].on('end', () => {
          try {
            captured.append(stream, decoder.end());
          } catch (error) {
            stop(error);
          }
        });
      }
      timer = setTimeout(
        () => stop(interrupted('verb killed at the shared tool deadline', { timedOut: true })),
        Math.max(1, options.deadlineAt - performance.now())
      );
      options.signal?.addEventListener('abort', abort, { once: true });
      child.on('error', (error) => {
        reason ||= error;
      });
      child.on('close', (code) => {
        onLifecycle({ event: 'close', pid: child.pid, path: 'cold' });
        clearTimeout(timer);
        options.signal?.removeEventListener('abort', abort);
        try {
          captured.finish();
        } catch (error) {
          reason ||= error;
        }
        const result = captured.result();
        resolve(
          reason ? failure(args, Object.assign(reason, result)) : { code: code ?? -1, ...result }
        );
      });
    });
  const failure = (args, error) => {
    const result = {
      code: -1,
      stdout: error.stdout || '',
      stderr: error.stderr || '',
      checkpoint: error.checkpoint,
      proposer_record: error.proposer_record,
      lyric_result: error.lyric_result,
      // M-279: a kill is exactly the record that needs its stage.
      stage: error[beforeStart]
        ? 'not_started'
        : error.stage !== 'not_started' && BRIDGE_STAGES.includes(error.stage)
          ? error.stage
          : 'spawned',
      accounting_unknown: Boolean(error.accounting_unknown),
      uncertain_proposal: Boolean(error.uncertain_proposal),
      timed_out: Boolean(error.timedOut),
      cancelled: Boolean(error.cancelled),
      termination_pending: Boolean(error.terminationPending),
      busy: Boolean(error.busy),
      retryable: Boolean(error.retryable),
      error_code: error.code,
    };
    result.stderr += `${result.stderr ? '\n' : ''}${error.message}`;
    if (error.overflowed) {
      result.code = 2;
      // Only control records survive: no prefix of a truncated grade is an answer.
      // The verb is the first argument that is not a flag, and the cap is the
      // one that fired: a machine (control) record's, or the report's.
      const verb = args.find((arg) => !String(arg).startsWith('-')) ?? 'the harness';
      const cap =
        error.cap === 'control'
          ? `a machine record ran past the ${(CONTROL_CAP / 1048576).toFixed(0)} MiB control-record cap`
          : `its report ran past the ${(maxOutputBytes / 1048576).toFixed(0)} MiB output cap`;
      result.stdout = `  REFUSED — ${verb} printed more than this connector can carry: ${cap}. The latest checkpoint and usage record remain available.\n`;
    }
    return result;
  };
  // Temp-directory handlers reserve admission before they call runVerb.
  const admissionFailure = (error) => {
    if (!error[beforeStart] && !error.cancelled) throw error;
    const result = failure([], error);
    return { ...result, path: error.busy ? 'busy' : 'killed', retained: retainedOf(result) };
  };
  const runVerb = (args, supplied = {}) => {
    const t0 = performance.now();
    const options = limits(supplied);
    const settle = (result) => {
      if (result.stage !== 'not_started') return result;
      if (options.signal?.aborted) {
        result.cancelled = true;
        result.timed_out = false;
      }
      if (
        options.admission?.dispatched ||
        options.context.lyricInvocation?.dispatched ||
        result.cancelled ||
        result.checkpoint !== undefined ||
        result.checkpoint_error ||
        result.uncertain_proposal ||
        result.termination_pending ||
        result.accounting_unknown ||
        result.accounting?.events?.length ||
        result.accounting?.usd ||
        result.accounting?.reservedUsd ||
        result.accounting?.unknownUsd
      ) {
        result.stage = 'spawned';
        result.retained = retainedOf(result);
      }
      return result;
    };
    const stamp = (result, path) => {
      const ms = Math.round(performance.now() - t0);
      // M-279 repairs 1-3: what bound this call, how long it actually ran,
      // and what it still had when it ended — on a kill exactly as on an
      // answer, because `path: 'killed'` and a 599 s figure are what the
      // record used to hold and neither of them is a reason.
      return settle({
        ...result,
        path,
        ms,
        tool_deadline: { ...options.toolDeadline, elapsed_ms: ms },
        retained: retainedOf(result),
      });
    };
    let admission;
    try {
      admission =
        supplied.admission ||
        admit({
          bytes: Buffer.byteLength(
            JSON.stringify(supplied.family === 'reader' ? supplied.readerPayload : args)
          ),
          ...options,
        });
      if (!admissions.has(admission) || admission.started || admission.releaseRequested)
        throw interrupted('Invalid or already used Python admission', { code: 'BAD_REQUEST' });
      options.admission = admission;
      admission.started = true;
    } catch (error) {
      return Promise.resolve(stamp(failure(args, error), error.busy ? 'busy' : 'killed'));
    }
    const execute = async () => {
      await reaping;
      if (options.signal?.aborted || performance.now() >= options.deadlineAt)
        return stamp(
          failure(
            args,
            expired(
              options.signal?.aborted
                ? 'harness request cancelled before dequeue'
                : 'harness request expired before dequeue',
              Boolean(options.signal?.aborted)
            )
          ),
          'killed'
        );
      const kitchen = args.some((arg) => arg.startsWith('--propose=call:'));
      let broker;
      let result;
      try {
        if (kitchen && openKitchenBudget) {
          broker = await openKitchenBudget(options.context);
          options.budgetEnv = broker.env;
        }
        if (options.family === 'reader') {
          // Reader has one typed, whitelisted entrance and no CLI/provider
          // fallback. A failed lease remains paused at its durable checkpoint.
          try {
            result = stamp(await warm(args, options), 'warm-reader');
          } catch (error) {
            result = stamp(failure(['reader'], error), 'killed');
          }
        } else if (!workerEnabled) result = stamp(await cold(args, options), 'cold');
        else {
          try {
            result = stamp(await warm(args, options), 'warm');
          } catch (error) {
            if (
              kitchen ||
              error.timedOut ||
              error.cancelled ||
              error.overflowed ||
              error.terminationPending ||
              performance.now() >= options.deadlineAt
            )
              result = stamp(failure(args, error), 'killed');
            else {
              console.error(
                '[lyric] warm worker unavailable; deterministic cold fallback',
                JSON.stringify({
                  event: 'worker_cold_fallback',
                  remaining_ms: Math.max(0, Math.round(options.deadlineAt - performance.now())),
                })
              );
              result = stamp(await cold(args, options), 'cold-fallback');
            }
          }
        }
      } catch (error) {
        result = stamp(failure(args, error), 'killed');
      }
      // An atomic checkpoint can reach disk just before SIGKILL, with its
      // stdout frame still in the pipe. Read the trusted per-call file before
      // temporary-file cleanup; it is the newer source of accepted state.
      if (!result.termination_pending && result.code !== 0 && options.checkpointPath) {
        try {
          if ((await stat(options.checkpointPath)).size > CONTROL_CAP)
            throw new Error('checkpoint file exceeds cap');
          result.checkpoint = JSON.parse(await readFile(options.checkpointPath, 'utf8'));
          if (result.checkpoint.status !== 'proposing') result.uncertain_proposal = false;
          // M-279: the newer source of accepted state is also the newer
          // source of what the kill retained.
          result.retained = retainedOf(result);
          options.context.onCheckpoint?.(result.checkpoint);
        } catch (error) {
          if (error.code !== 'ENOENT') result.checkpoint_error = error.message;
        }
      }
      if (result.termination_pending) {
        result.stderr +=
          '\nWorker termination is not yet confirmed; the serial queue remains blocked and no newer checkpoint file was read.';
        // Reservation remains held until the process is confirmed dead.
        reaping = reaping.then(async () => {
          try {
            await broker?.close();
          } catch (error) {
            console.error(`[lyric] accounting cleanup after delayed reap failed: ${error.message}`);
          }
        });
        if (broker?.accounting) {
          result.accounting = broker.accounting();
          result.accounting_unknown ||= result.accounting.accounting_unknown;
        }
        return result;
      }
      try {
        await broker?.close();
      } catch (error) {
        // Accounting persistence failure must refuse further work, but it
        // must not erase the accepted song or known usage already recovered.
        result.code = -1;
        result.accounting_unknown = true;
        result.stderr += `${result.stderr ? '\n' : ''}kitchen accounting close failed: ${error.message}`;
      }
      if (broker?.accounting) {
        result.accounting = broker.accounting();
        result.accounting_unknown ||= result.accounting.accounting_unknown;
        if (result.proposer_record)
          result.proposer_record.usage_unknown ||= result.accounting_unknown;
      }
      return settle(result);
    };
    return new Promise((resolve, reject) => {
      let timer;
      const job = {
        family: supplied.family || 'lyrics',
        admission,
        owned: !supplied.admission,
        execute,
        resolve,
        reject,
        started: false,
        cleanup() {
          clearTimeout(timer);
          options.signal?.removeEventListener('abort', abort);
        },
      };
      const expire = (cancelled) => {
        if (job.started) return;
        const index = queue.indexOf(job);
        if (index !== -1) queue.splice(index, 1);
        job.cleanup();
        release(admission, job.owned);
        resolve(
          stamp(
            failure(
              args,
              expired(
                cancelled
                  ? 'harness request cancelled before dequeue'
                  : 'harness request expired in queue',
                cancelled
              )
            ),
            'killed'
          )
        );
      };
      const abort = () => expire(true);
      queue.push(job);
      timer = setTimeout(() => expire(false), Math.max(1, options.deadlineAt - performance.now()));
      options.signal?.addEventListener('abort', abort, { once: true });
      if (options.signal?.aborted) expire(true);
      pump();
    });
  };
  return {
    runVerb,
    // Deletes one song's memos in the warm worker (quality/memo_scope.py).
    // Nothing answers: it is sent at once when the worker is idle, else as
    // soon as the request it is running answers.
    // With no worker there is nothing to delete (a cold call's process ends
    // with its call).
    forgetScope: (scope) => {
      if (!worker || !SONG_SCOPE(scope)) return false;
      forgets.add(scope);
      flushForgets();
      return true;
    },
    runReaderLease: (payload, supplied = {}) => {
      if (!payload || typeof payload !== 'object' || !supplied.onReaderCheckpoint)
        return Promise.reject(
          interrupted('Reader requires a typed payload and durable checkpoint sink.', {
            code: 'BAD_REQUEST',
          })
        );
      return runVerb([], { ...supplied, context: {}, family: 'reader', readerPayload: payload });
    },
    admit,
    admissionFailure,
    capacity: () => ({
      maxAdmitted,
      maxInputBytes,
      admitted: admissions.size,
      admittedBytes,
      queued: queue.length,
      active,
    }),
    // M-187(a): the only state the connector already holds that answers "is
    // the warm worker ENGAGED on the deployed box?" — booleans and a count,
    // read off the bridge's own variables. No probe, no spawn, no work: this
    // is a property read, so it cannot spend provider credit, grade anything
    // or block the health check. Nothing here can carry a lyric, model text,
    // a capability or a secret, which is the precondition for putting it on a
    // public endpoint.
    workerState: () => ({
      enabled: workerEnabled,
      spawned: Boolean(worker),
      warm: Boolean(worker) && served > 0,
      served,
    }),
    cleanup(fn) {
      if (!reapingChild) return fn();
      // An exceptionally slow SIGKILL acknowledgement must not cause a
      // temporary input/checkpoint directory to disappear under its writer.
      // Schedule deletion after confirmed close while returning the explicit
      // termination_pending response within its cleanup grace.
      reaping.then(fn).catch(() => {
        console.error(
          '[lyric] deferred temporary-directory cleanup failed',
          JSON.stringify({ event: 'worker_cleanup_error' })
        );
      });
      return undefined;
    },
    internals: {
      runWarm: async (a, o) => {
        const options = limits(o);
        await reaping;
        return warm(a, options);
      },
      runCold: (a, o) => cold(a, limits(o)),
      runVerb,
      kill,
      pid: () => worker?.pid || null,
      enabled: workerEnabled,
    },
  };
}
