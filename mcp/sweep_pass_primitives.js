// Sweep durable-save timing; no request or song is retained here.
const SAVE_HEADROOM_FACTOR = 2; // Policy headroom, not a measured multiplier.

export function createSweepSaveReserve({ floorMs, now }) {
  if (!(Number.isFinite(floorMs) && floorMs > 0))
    throw new RangeError('A positive sweep save floor is required');
  let slowest = 0;
  return {
    allowance: () => Math.max(floorMs, SAVE_HEADROOM_FACTOR * slowest),
    start: () => now(),
    committed(start) {
      const elapsed = now() - start;
      if (!Number.isFinite(elapsed) || elapsed < 0)
        throw new RangeError('Sweep save timing requires a monotonic clock');
      slowest = Math.max(slowest, elapsed);
      return elapsed;
    },
    admissionAllowance({ callMs, unitMs }) {
      if (!Number.isFinite(callMs) || !Number.isFinite(unitMs) || callMs <= 0 || unitMs <= 0)
        throw new RangeError('Sweep admission requires the call and whole-unit allowances');
      // Tuning cannot itself displace a whole unit from the native call.
      return Math.min(
        Math.max(0, callMs - unitMs),
        Math.max(floorMs, SAVE_HEADROOM_FACTOR * slowest)
      );
    },
    observedWorst: () => slowest,
  };
}
export const B2_ENTRY_BYTES = 4;
export const SWEEP_EPISODE_MAX_WINDOWS = 3; // Accepted policy cap per automatic episode.

// Codes are explicit: request-only never credits the first trial as planned.
export function appendSweepInterval(packed, row, width) {
  if (!Number.isSafeInteger(width) || width < 1 || width > 255)
    throw new RangeError('Unsupported sweep interval width');
  const prior = Buffer.from(packed, 'base64');
  if (prior.toString('base64') !== packed || prior.length % B2_ENTRY_BYTES)
    throw new TypeError('Unreadable sweep interval prefix');
  const { requestOnly, swept, planned, accepted } = row;
  if (
    typeof requestOnly !== 'boolean' ||
    ![swept, planned, accepted].every((n) => Number.isSafeInteger(n) && n >= 0 && n <= width) ||
    (requestOnly ? swept !== 0 || planned !== 0 || accepted !== 0 : swept !== width) ||
    accepted > planned
  )
    throw new TypeError('Unreadable native sweep disposition');
  return Buffer.concat([
    prior,
    Buffer.from([requestOnly ? 1 : 2, swept, planned, accepted]),
  ]).toString('base64');
}

export function verifySweepPrefix({ cursor, identity, hash, width, settingCount }) {
  if (
    !cursor ||
    cursor.version !== 1 ||
    cursor.identity !== identity ||
    !Number.isSafeInteger(cursor.index) ||
    cursor.index < 0 ||
    cursor.index >= settingCount ||
    typeof cursor.packed !== 'string'
  )
    return null;
  const raw = Buffer.from(cursor.packed, 'base64');
  if (
    raw.toString('base64') !== cursor.packed ||
    raw.length !== cursor.index * B2_ENTRY_BYTES ||
    cursor.proof !== hash([identity, cursor.index, cursor.packed])
  )
    return null;
  for (let at = 0; at < raw.length; at += B2_ENTRY_BYTES) {
    const [code, swept, planned, accepted] = raw.subarray(at, at + B2_ENTRY_BYTES);
    if (
      accepted ||
      (code === 1 ? swept || planned : code !== 2 || swept !== width || planned > swept)
    )
      return null;
  }
  return { index: cursor.index, packed: cursor.packed };
}

export function applyNativeSweepRows({ prefix, record, identity, hash, width, settingCount }) {
  if (
    !record ||
    record.version !== 1 ||
    record.scope !== identity ||
    record.first !== prefix.index ||
    !Array.isArray(record.rows) ||
    record.rows.length > settingCount - prefix.index
  )
    return null;
  let packed = prefix.packed;
  let witnessed = false;
  try {
    for (const row of record.rows) {
      if (!Array.isArray(row) || row.length !== 4 || witnessed) return null;
      const [code, swept, planned, accepted] = row;
      if (code !== 1 && code !== 2) return null;
      packed = appendSweepInterval(
        packed,
        { requestOnly: code === 1, swept, planned, accepted },
        width
      );
      witnessed = accepted > 0;
    }
  } catch {
    return null;
  }
  const index = prefix.index + record.rows.length;
  return { version: 1, identity, index, packed, witnessed, proof: hash([identity, index, packed]) };
}

export function classifyNativeSweepPass({ state, status, exitCode, settingCount, previousIndex }) {
  if (!state) return 'unusable';
  if (status === 'swept' && exitCode === 0 && state.witnessed) return 'witness';
  if (state.witnessed) return 'unusable';
  if (status === 'sweep_empty' && exitCode === 2 && state.index === settingCount) return 'empty';
  if (status === 'sweep_cut' && exitCode === 4 && state.index < settingCount)
    return state.index === previousIndex ? 'no_credit' : 'cut';
  return 'unusable';
}

// Pending admission is independent from the cursor and authorizes one reset.
// A transport that does not prove dispatch never spends interval credit.
export function nextSweepCustody({
  admission,
  cursor,
  record,
  width,
  settingCount,
  identity,
  hash,
  confirmed,
  status,
  exitCode,
}) {
  let base = { index: 0, packed: '' };
  if (cursor) {
    base = verifySweepPrefix({ cursor, identity, hash, width, settingCount });
    if (!base) return admission.resetUsed ? { kind: 'fault' } : { kind: 'reset_from_admission' };
  }
  if (!confirmed) return { kind: 'unobserved', cursor };
  const state = applyNativeSweepRows({
    prefix: base,
    record,
    identity,
    hash,
    width,
    settingCount,
  });
  const kind = classifyNativeSweepPass({
    state,
    status,
    exitCode,
    settingCount,
    previousIndex: base.index,
  });
  if (kind === 'unusable' || kind === 'no_credit') return { kind, cursor };
  return { kind, state };
}

// Used only for B2's complete no-witness window. The packed evidence cannot
// recreate compiler refusal prose, and does not fabricate it. The existing
// workflow accepts the catalog count as an empty window only if some setting
// planned. Leave all-request refusals out of that gate.
export function settledEmptySweep(state, settingCount) {
  if (!state || state.witnessed || state.index !== settingCount || !settingCount) return null;
  const packed = Buffer.from(state.packed, 'base64');
  if (packed.length !== B2_ENTRY_BYTES * settingCount) return null;
  let plannedSettings = 0;
  for (let at = 0; at < packed.length; at += B2_ENTRY_BYTES)
    if (packed[at + 2] > 0) plannedSettings += 1;
  return { settings: settingCount, planned_settings: plannedSettings };
}

export function sweepEvidenceBounds(settingCount) {
  if (!Number.isSafeInteger(settingCount) || settingCount < 0)
    throw new RangeError('Invalid sweep manifest size');
  const windowBytes = settingCount * B2_ENTRY_BYTES;
  const encodedWindowBytes = 4 * Math.ceil(windowBytes / 3);
  const maximumPackedBytes = SWEEP_EPISODE_MAX_WINDOWS * encodedWindowBytes;
  if (![windowBytes, encodedWindowBytes, maximumPackedBytes].every(Number.isSafeInteger))
    throw new RangeError('Sweep manifest evidence size does not fit');
  return { windowBytes, encodedWindowBytes, maximumPackedBytes };
}

const SWEEP_MISSED_COMMIT_STOP = 2; // Consecutive misses per operation chain; retry policy, not timing.

export function sweepMissedCommitRoute({ previousMisses, operationId }) {
  if (!Number.isSafeInteger(previousMisses) || previousMisses < 0)
    throw new RangeError('Sweep recovery requires an exact chain count');
  const consecutiveMisses = Math.min(SWEEP_MISSED_COMMIT_STOP, previousMisses + 1);
  const blocked = consecutiveMisses === SWEEP_MISSED_COMMIT_STOP;
  return {
    consecutiveMisses,
    blocked,
    outcome: {
      kind: 'next_call',
      by: 'writer',
      call: blocked
        ? { tool: 'begin_lyrics', args: { phase: 'create' } }
        : { tool: 'resume_operation', args: { operation_id: operationId } },
    },
  };
}

// Lifecycle adapter for the bridge's authenticated sweep-only machine record.
// The caller owns durable session publication and retains the last cursor
// until its successor is committed. Neither native cut nor this function
// considers a window spent.
export function settleSweepPass({
  admission,
  existing,
  machine,
  nativeExitCode,
  confirmed,
  identity,
  hash,
  width,
  settingCount,
  original,
}) {
  if (!confirmed) return { kind: 'unobserved', cursor: existing };
  const native = machine?.version === 1 && machine.exit === nativeExitCode ? machine : null;
  const step = nextSweepCustody({
    admission,
    cursor: existing,
    record: native?.sweep_interval,
    width,
    settingCount,
    identity,
    hash,
    confirmed,
    status: native?.status,
    exitCode: nativeExitCode,
  });
  if (step.kind === 'cut') {
    return {
      ...step,
      cursor: step.state,
      result: {
        exit_code: nativeExitCode,
        outcome: {
          kind: 'next_call',
          by: 'writer',
          call: { tool: 'lyric_sweep', args: structuredClone(original) },
        },
        report:
          'The search saved the settings it finished. Follow the recorded call to continue with the next setting in the same window.',
      },
    };
  }
  if (step.kind === 'empty') {
    return { ...step, catalog: settledEmptySweep(step.state, settingCount) };
  }
  return step;
}
