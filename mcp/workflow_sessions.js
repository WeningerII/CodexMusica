// Clients own short capabilities; the service owns exact workspaces and receipts.
// JobStore's single-successor admission makes a retried submission observe the
// same operation. A process restart never silently redispatches paid work.
import { readFileSync } from 'node:fs';
import { performance } from 'node:perf_hooks';
import { TOOL_BUDGET_MS, toolDeliveryReserveMs } from './budget.js';
import {
  SWEEP_EPISODE_MAX_WINDOWS,
  createSweepSaveReserve,
  settleSweepPass,
  sweepMissedCommitRoute,
  sweepEvidenceBounds,
} from './sweep_pass_primitives.js';
import { sweepCompletionBody } from './sweep_save_payload.js';
import {
  applySuppliedCoordinateRelease,
  stepSuppliedWindow,
  releaseSuppliedUnit,
  startSuppliedSweep,
  suppliedSweepArgs,
  suppliedSweepDisclosure,
  sweepChainLimit,
} from './supplied_sweep_chain.js';
import { createHash, randomBytes, randomInt } from 'node:crypto';
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js';
import { buildServer } from './tools.js';
import { sweepCount } from './lyric_form.js';
import { z } from 'zod';
import {
  BRIEF_WIRE_SONG,
  LYRIC_TOOL_SCHEMAS,
  _verdictInternals,
  admitLyricCall,
  forgetSong as forgetSongData,
  touchSong as touchSongData,
  sweepIdleSongs,
  vouchResumeWire,
} from './lyric_tools.js';
import { SONG_IDLE_MS, songScopeOf } from './song_scope.js';
import { connectConnector } from './client.js';
import { JOB_STORE_WIRE_LIMITS, requestDigest } from './job_store.js';
import { draftFromText, normalizeDraftLines, textRows } from './lyric_text.js';
import { createOperationBudget } from './paid_budget.js';
import {
  childExecutionContext,
  requestContext,
  withExecutionContext,
} from './execution_context.js';
import { CONNECTOR_CONTRACT_VERSION } from './contract_version.js';
import {
  assertContinuationSemantics,
  continuationSemanticIdentity,
  encodeInterviewWire,
  recoverState,
} from './state_codec.js';
import { HTTP_REQUEST_BYTES, jsonBytes } from './payload_limits.js';
import { sessionView, verdictShape, DETAIL_FOR, LINE_PARTS, LINE_TOOLS } from './verdict_view.js';
import {
  PLAN_FIELDS,
  CATALOG_FIELDS,
  PLAN_CHANGED,
  CREATION_FORM,
  MAX_SWEEP_START,
  droppedOf,
  emptySweepStart,
  failedScreenNote,
  nextSweepStart,
  retainedDraftCall,
  nextCreationCall,
  neverStarted,
  outcomeOf,
  sessionOutcome,
  planChanged,
  sameDeclaration,
  statementsOf,
  sweepRefusal,
  withOutcome,
  withSessionOutcome,
} from './lyric_workflow.js';

// Persisted namespace from the first release: keep existing capabilities recoverable.
export const INTEGRATION = 'chatgpt-v1';
let sweepSelectorSource;
const sweepSaveReserve = createSweepSaveReserve({
  floorMs: toolDeliveryReserveMs(TOOL_BUDGET_MS),
  now: () => performance.now(),
});
// This reserves scheduling room, not an observed runtime per setting. The
// published maximum sweep width partitions the normal compute call budget.
export const sweepWholeUnitMs = TOOL_BUDGET_MS / LYRIC_TOOL_SCHEMAS.lyric_sweep.count.maxValue;
function sweepResumeStopped(record) {
  const misses = record.progress?.sweep_missed_commits;
  return (
    Number.isSafeInteger(misses) &&
    misses > 0 &&
    sweepMissedCommitRoute({
      previousMisses: misses - 1,
      operationId: record.request_id,
    }).blocked
  );
}
function sweepPassReceipt(kind, exit, note, next = null) {
  return {
    exit_code: exit,
    sweep_pass: kind,
    report: note,
    outcome: next
      ? { kind: 'next_call', by: 'writer', call: next }
      : { kind: 'unknown', by: 'writer' },
  };
}

// The public schema spreads the catalog fields onto the base sweep fields.
// Exclude legacy form: its refusal occurs before the bounded chain begins.
const suppliedKeys = [
  ...new Set([...Object.keys(LYRIC_TOOL_SCHEMAS.lyric_sweep), ...CATALOG_FIELDS]),
];
export const suppliedSweepWindowLimit = sweepChainLimit(suppliedKeys, SWEEP_EPISODE_MAX_WINDOWS);

function suppliedStopRefusal(result, session, record, original) {
  const verdict = verdictOf(result);
  if (
    verdict?.sweep_outcome === 'arguments refused' &&
    verdict.outcome?.kind === 'decision' &&
    !verdict.outcome.call &&
    !verdict.next_call &&
    verdict.refused?.length
  )
    return verdict.refused;
  if (!result?.isError) return null;
  const outcome = receiptOutcome(
    {
      operation_id: record.request_id,
      status: 'completed',
      tool: 'lyric_sweep',
      tool_error: true,
      tool_result: result,
    },
    session,
    'lyrics',
    original
  );
  const legacy = Object.hasOwn(original, 'form');
  if (
    outcome?.kind !== 'decision' ||
    outcome.by !== 'writer' ||
    outcome.call ||
    (!legacy && outcome.conflict?.length)
  )
    return null;
  for (const block of result.content ?? []) {
    if (block.type !== 'text') continue;
    let correction;
    try {
      correction = JSON.parse(block.text);
    } catch {
      continue;
    }
    if (
      correction?.tool !== 'lyric_sweep' ||
      correction.outcome?.kind !== 'decision' ||
      !Array.isArray(correction.refused) ||
      !correction.refused.length ||
      correction.outcome.call
    )
      continue;
    if (
      !legacy ||
      correction.refused.some((row) => row.path === 'form' && row.reason === CREATION_FORM)
    )
      return correction.refused;
  }
  return null;
}

function finishSuppliedSweep(body, record, original, effective) {
  const session = body.session;
  let chain = session.supplied_sweep;
  if (session.task.phase !== 'create' || (!chain && !Object.hasOwn(original, 'form'))) return body;
  const verdict = verdictOf(body.result);
  if (verdict?.exit_code === 0 && verdict.outcome?.call?.tool === 'lyric_plan') {
    // The existing successful sweep owns the exact lyric_plan call.
    delete session.supplied_sweep;
    return body;
  }
  // The last link belongs to the existing automatic pass.
  if (chain && !chain.kept.length && !Object.hasOwn(original, 'form')) {
    delete session.supplied_sweep;
    return body;
  }
  const proof = usableSweepProof(record, session.sweep_result, { supplied: !!chain });
  // The zero-planned native record has no public window block. The admission
  // recorded the effective seed and count passed to the worker, independent
  // of caller coordinates and of what the raw verdict projects as its next call.
  const start = !proof
    ? null
    : proof.kind === 'supplied_zero_planned'
      ? suppliedZeroPlannedStart(proof.verdict, sweepExecution(record))
      : emptySweepStart(proof.verdict, effective);
  const refusal =
    start == null ? suppliedStopRefusal(body.result, session, record, original) : null;
  if (start == null && !refusal) {
    // Leave existing refusal corrections, restorable results, interruption
    // instructions and unauthenticated faults to their existing routes.
    if (body.result?.isError) delete session.supplied_sweep;
    return body;
  }
  let kind;
  let call;
  let beforeRelease;
  if (refusal && Object.hasOwn(original, 'form')) {
    const { form: _legacy, ...kept } = original;
    chain = startSuppliedSweep(kept, suppliedKeys, record.intent.supplied_sweep_draw) ?? {
      version: 1,
      kept: [],
      order: [],
      released: [],
      window: 0,
      completed: 0,
      resetCoordinates: [],
    };
    chain.released.push('form');
    kind = 'refused';
    call = { tool: 'lyric_sweep', args: kept };
  } else if (refusal && chain) {
    const fields = refusal.flatMap((row) =>
      typeof row?.path === 'string' ? [row.path.split(/[[.]/, 1)[0]] : []
    );
    chain = releaseSuppliedUnit(chain, fields) ?? releaseSuppliedUnit(chain);
    kind = 'refused';
    call = { tool: 'lyric_sweep', args: suppliedSweepArgs(chain) };
  } else if (chain) {
    ({ chain, kind, call, beforeRelease } = stepSuppliedWindow(
      chain,
      start,
      SWEEP_EPISODE_MAX_WINDOWS,
      suppliedSweepWindowLimit
    ));
  } else return body;
  const outcome = { kind: 'next_call', by: 'writer', call };
  session.supplied_sweep = {
    ...chain,
    route: {
      operation: record.request_id,
      kind,
      outcome,
      expected: requestDigest(call.args),
      ...(beforeRelease ? { beforeRelease } : {}),
    },
  };
  // The raw worker projection is independent evidence, never rewritten by
  // the host's continued-search instruction.
  return body;
}

function savedSuppliedSweep(record, session) {
  const chain = session.supplied_sweep;
  const route = chain?.route;
  const call = route?.outcome?.call;
  const kind = route?.kind;
  if (
    record.intent?.action?.tool !== 'lyric_sweep' ||
    chain?.version !== 1 ||
    !['kept', 'released', 'resetCoordinates'].every((key) => Array.isArray(chain[key])) ||
    route?.operation !== record.request_id ||
    route.outcome?.kind !== 'next_call' ||
    route.outcome.by !== 'writer' ||
    !['refused', 'window', 'released', 'limit'].includes(kind) ||
    call?.tool !== (kind === 'limit' ? 'begin_lyrics' : 'lyric_sweep') ||
    !call.args ||
    typeof call.args !== 'object' ||
    Array.isArray(call.args) ||
    route.expected !== requestDigest(call.args)
  )
    return null;
  return route;
}

function privateSweepPass(session, next, input) {
  const context = requestContext();
  if (session.task.phase !== 'create' || !context.jobId || !context.sweepIntent) return null;
  const original = clone(context.originalSweep ?? input);
  const anchor = context.sweepAdmission;
  if (
    !anchor ||
    session.given_sweep_count !== undefined ||
    !noGivenSweepFields(original, session.sweep_start_origin) ||
    anchor.version !== 1 ||
    anchor.seed !== input.seed_from ||
    anchor.width !== input.count ||
    anchor.submitted !== requestDigest(original)
  )
    return null;
  const reserve = context.sweepSaveClock ?? sweepSaveReserve;
  const effective = requestDigest(input);
  const prior = session.sweep_pass;
  const carry = Boolean(prior);
  const authorizedParent =
    !carry ||
    (prior.operation === anchor.sourceOperation &&
      prior.root === anchor.root &&
      prior.window === anchor.window &&
      prior.expected === anchor.submitted);
  const completedWindows = carry ? (prior.completedWindows ?? []) : [];
  const root = anchor.root;
  const window = anchor.window;
  const priorCursor = carry ? prior.cursor : null;
  const resetUsed = anchor.resetUsed === true;
  const misses = carry ? (prior.misses ?? 0) : 0;
  const allowance = reserve.admissionAllowance({
    callMs: TOOL_BUDGET_MS,
    unitMs: sweepWholeUnitMs,
  });
  function keep(cursor, expectedArgs, additional = {}) {
    next.sweep_pass = {
      root,
      window,
      cursor,
      width: input.count,
      resetUsed,
      misses: 0,
      operation: context.jobId,
      completedWindows,
      ...(prior?.invalidSourceOperation
        ? { invalidSourceOperation: prior.invalidSourceOperation }
        : {}),
      expected: requestDigest(expectedArgs),
      ...additional,
    };
  }
  return {
    settings(args, candidates) {
      // Test-only constructor injection. The served connection
      // (server_http.js:555–561) constructs WorkflowSessions without it.
      const control = context.sweepPassFixture?.({ args: clone(args), size: candidates.length });
      if (!control) return { candidates, cutAfter: null, induceNoHit: false, expireClock: false };
      if (
        !Number.isInteger(control.length) ||
        control.length < 2 ||
        control.length > candidates.length ||
        (control.cutAfter !== null &&
          (!Number.isInteger(control.cutAfter) ||
            control.cutAfter < 1 ||
            control.cutAfter >= control.length))
      )
        throw new RangeError('Invalid private sweep test interval.');
      return {
        candidates: candidates.slice(0, control.length),
        cutAfter: control.cutAfter,
        induceNoHit: control.induceNoHit === true,
        expireClock: control.expireClock === true,
      };
    },
    prepare(args, settings, cutAfter, induceNoHit, expireClock) {
      const blocked = context.sweepAdmissionBlock?.(settings.length);
      if (blocked) return { run: false, blocked };
      sweepSelectorSource ??= requestDigest(
        readFileSync(new URL('./lyric_form.js', import.meta.url), 'utf8')
      );
      const scope = requestDigest({
        root,
        window,
        effective,
        admitted: requestDigest(args),
        selector: continuationSemanticIdentity(),
        selectorSource: sweepSelectorSource,
        count: settings.length,
        manifest: requestDigest(settings),
        ...(induceNoHit ? { inducedTestFilter: true } : {}),
      });
      const width = args.count;
      const verify = settleSweepPass({
        admission: { resetUsed },
        existing: priorCursor,
        width,
        settingCount: settings.length,
        identity: scope,
        hash: requestDigest,
        original,
        confirmed: true,
      });
      const pass = { scope, width, settingCount: settings.length, seed: args.seed_from };
      if (!authorizedParent)
        return { ...pass, run: false, invalid: resetUsed ? 'fault' : 'reset_from_admission' };
      if (verify.kind === 'reset_from_admission' || verify.kind === 'fault')
        return { ...pass, run: false, invalid: verify.kind };
      return {
        ...pass,
        run: true,
        native: {
          scope,
          index: priorCursor?.index ?? 0,
          reserve_ms: allowance,
          whole_unit_ms: sweepWholeUnitMs,
          // Tests only; the served constructor never provides either knob.
          ...(cutAfter === null ? {} : { test_cut_after: cutAfter }),
          ...(expireClock ? { test_clock_expired: true } : {}),
        },
      };
    },
    finish(pass, r) {
      const nextSweep = { tool: 'lyric_sweep', args: original };
      if (pass.blocked === 'latch' || pass.blocked === 'custody')
        return {
          result: sweepPassReceipt('custody', 4, 'No search setting was dispatched.', {
            tool: 'get_operation',
            args: { operation_id: context.jobId },
          }),
        };
      if (pass.blocked === 'capacity') {
        // The maximum-manifest sizing assertion in test_sweep_pass.mjs
        // proves this is a guard at the served store limits.
        keep(priorCursor, original, { stopped: true, branch: 'fault' });
        return {
          result: sweepPassReceipt(
            'fault',
            4,
            'Insufficient recovery-store capacity for this operation; no setting was dispatched. ' +
              restartStep('lyrics'),
            { tool: 'begin_lyrics', args: { phase: 'create' } }
          ),
        };
      }
      if (pass.invalid === 'reset_from_admission') {
        keep(null, original, {
          resetUsed: true,
          branch: 'reset',
          invalidSourceOperation: anchor.sourceOperation,
        });
        return {
          result: sweepPassReceipt(
            'reset',
            4,
            'The saved search position did not match. Follow the recorded call to start this window again.',
            nextSweep
          ),
        };
      }
      if (pass.invalid === 'fault') {
        keep(priorCursor, original, { resetUsed: true, stopped: true, branch: 'fault' });
        return {
          result: sweepPassReceipt(
            'fault',
            4,
            'The search could not verify its saved position twice.',
            { tool: 'begin_lyrics', args: { phase: 'create' } }
          ),
        };
      }
      if (
        r?.timed_out &&
        !r.cancelled &&
        (r.stage === 'spawned' || r.stage === 'result_recorded')
      ) {
        // An authenticated RESULT can arrive while the worker is still
        // settling. A hard stop before the completed save credits none of it.
        keep(priorCursor, original, { misses: misses + 1, branch: 'missed_commit' });
        return {
          result: sweepPassReceipt(
            'missed_commit',
            4,
            'No further search setting was saved before the call ended.'
          ),
        };
      }
      if (!r?.lyric_result) return null;
      context.onSweepSaveStart?.();
      const settled = settleSweepPass({
        admission: { resetUsed },
        existing: priorCursor,
        machine: r.lyric_result,
        nativeExitCode: r.code,
        confirmed: true,
        width: pass.width,
        settingCount: pass.settingCount,
        identity: pass.scope,
        hash: requestDigest,
        original,
      });
      if (settled.kind === 'cut') {
        keep(settled.cursor, original, { branch: 'cut' });
        return { result: { ...settled.result, sweep_pass: 'cut' } };
      }
      if (settled.kind === 'no_credit') {
        keep(priorCursor, original, { stopped: true, branch: 'fault' });
        return {
          result: sweepPassReceipt(
            'fault',
            4,
            'The search finished no whole setting. No new coverage was saved.',
            { tool: 'begin_lyrics', args: { phase: 'create' } }
          ),
        };
      }
      if (settled.kind === 'empty') {
        const found = settled.catalog;
        // Accepted episode policy: width one ends on the first miss; every
        // larger legal width could previously take all three fixed windows.
        const allowedWindows = pass.width === 1 ? 1 : SWEEP_EPISODE_MAX_WINDOWS;
        const continuing = found.planned_settings > 0 && window + 1 < allowedWindows;
        const later = { ...original, seed_from: nextSweepStart(pass.seed + pass.width) };
        const closed = [...completedWindows, settled.state];
        if (continuing)
          keep(null, later, {
            window: window + 1,
            resetUsed: false,
            completedWindows: closed,
            branch: 'empty',
          });
        else keep(null, original, { stopped: true, completedWindows: closed, branch: 'empty' });
        const result = sweepPassReceipt(
          'empty',
          2,
          'The search finished this window without a matching setting.',
          continuing
            ? { tool: 'lyric_sweep', args: later }
            : { tool: 'begin_lyrics', args: { phase: 'create' } }
        );
        result.catalog_sweep = found;
        if (found.planned_settings > 0) {
          result.sweep_outcome = 'arguments refused';
          result.window = {
            seed_from: pass.seed,
            count: pass.width,
            next_seed_from: later.seed_from,
          };
        }
        return { result };
      }
      if (settled.kind === 'witness') {
        next.sweep_evidence = {
          operation: context.jobId,
          completedWindows,
          witness: settled.state,
        };
        delete next.sweep_pass;
        return null;
      }
      if (r.lyric_result.sweep_interval) {
        keep(priorCursor, original, { stopped: true, branch: 'fault' });
        return {
          result: sweepPassReceipt(
            'fault',
            4,
            'The search returned an unusable interval. No new coverage was saved.',
            { tool: 'begin_lyrics', args: { phase: 'create' } }
          ),
        };
      }
      return null;
    },
  };
}

// Connector sessions keep their own store, apart from /chat's receipts. /chat
// keeps a few large signed conversations (128 payload records); a session
// receipt is small (about 32 KB for a recipe, a few hundred KB for a lyric
// revision carrying its journal) and a public connector writes one per call. Sized here so neither surface's
// traffic can retire the other's work or fill the other's disk; the byte
// ceiling is what bounds memory, and eviction retires superseded receipts first.
export const SESSION_STORE_LIMITS = Object.freeze({
  maxRecords: 16384,
  maxPayloadRecords: 2048,
  maxBytes: 64 * 1024 * 1024,
});

// A LYRIC SESSION LIVES ONLY AS LONG AS ITS SONG (owner's ruling, 2026-12-14).
// Every receipt of a lyric session carries this idle limit, so a song with no
// activity for an hour is deleted from the store (a recipe session keeps the
// store's own retention). A song whose final result, exit 0 and certified, is
// delivered is deleted at once, with everything it stored elsewhere
// (song_scope.js, WorkflowSessions.status).
export const SESSION_IDLE_MS = SONG_IDLE_MS;
// What is left of a deleted song: only that its id finished, the tool and the
// exit code, for an hour, so a later read says the song finished instead of
// "never issued". Keyed by a digest of the id, in memory only.
const FINISHED_KEPT_MS = SONG_IDLE_MS;
// How long a finished song's own final result stays readable, in memory, by
// its own operation id: long enough to read its findings and coverage with
// get_operation `detail` (and to read it again if the delivery was lost). It
// is never a session: nothing continues from it, and no engine path reads it.
const RESULT_KEPT_MS = 10 * 60 * 1000;
const FINISHED_CAP = 4096;

// How often a pending operation is read again, and so how often a call the
// store had no room for is sent again while work is running.
const PENDING_POLL_SECONDS = 5;

const capability = () => randomBytes(32).toString('hex');
const idDigest = (id) => createHash('sha256').update(String(id)).digest('hex').slice(0, 32);
const definedArgs = (args) =>
  Object.fromEntries(Object.entries(args || {}).filter(([, v]) => v !== undefined));
const clone = (value) => structuredClone(value);
// `receipt` carries any id the caller needs to go on (the operation a stale
// session advanced to): ids are private capabilities and stay out of the
// refusal's text, which a host may show (workflow_tools.js renders it as a
// JSON block after the text; it is not a session receipt).
const fail = (code, message, receipt) =>
  Object.assign(new Error(`${code}: ${message}`), {
    code,
    beforeDispatch: true,
    ...(receipt ? { receipt } : {}),
  });
// A store that cannot admit a call refuses it as a session refusal that names
// the same call to retry, keeping the store's `code` and `status` so
// storeRefused() and a recipe's NOT SAVED path still recognise it. Nothing was
// queued, adopted, linked or retired: the store decides before it writes.
const storeAdmissionRefusal = (error, maxRecords, domain, admission, phase) => {
  if (error?.code === 'JOB_PERSISTENCE_UNAVAILABLE' && admission)
    return Object.assign(error, { failedAdmission: admission });
  // A record over the per-record cap is refused the same way however much
  // room is free, so it is never told to wait.
  if (error?.code === 'JOB_CAPACITY' && error.oversize) {
    const opening = domain === 'lyrics' ? reopen(phase) : null;
    return Object.assign(
      new Error(
        'SESSION_RECORD_TOO_LARGE: Insufficient recovery-store capacity for this operation: one of its records would be larger than the store keeps for a single record, so this same call is refused again however much room is free; nothing was queued and no saved session was retired. ' +
          (opening
            ? `This is a program limit. Call begin_lyrics with phase ${phase} to open a clean session for the original request.`
            : 'Send a smaller request, or ' +
              restartStep(domain).replace(/^./, (c) => c.toLowerCase()))
      ),
      {
        code: 'JOB_CAPACITY',
        status: 503,
        beforeDispatch: true,
        ...(opening ? { receipt: { outcome: opening } } : {}),
      }
    );
  }
  // HOW LONG TO WAIT (writer plan, stage 2). The store says what holds the
  // room: running operations, whose end has no known time, so the wait is the
  // interval a pending operation is polled at; or, with none running,
  // interrupted receipts holding accepted lines, whose oldest expiry is a time.
  // The same wait rides as data in the refusal's JSON block.
  if (error?.code === 'JOB_CAPACITY') {
    const wait = error.running
      ? { running: error.running, retry_after_seconds: PENDING_POLL_SECONDS }
      : error.retry_at != null
        ? { retry_at: new Date(error.retry_at).toISOString() }
        : null;
    return Object.assign(
      new Error(
        'SESSION_STORE_FULL: Insufficient recovery-store capacity for this operation: the store is full of work it must keep, running operations and interrupted ones holding accepted lines. ' +
          (wait?.running
            ? `${wait.running} operation(s) are running now, and room is made when one finishes, which has no known time: retry this same call in ${PENDING_POLL_SECONDS} seconds, and each ${PENDING_POLL_SECONDS} seconds after that until it is admitted`
            : wait
              ? `None is running: retry this same call after ${wait.retry_at}, when the oldest interrupted one expires`
              : 'Retry this same call once one of them completes or its receipt expires') +
          '; nothing was queued and no saved session was retired.'
      ),
      {
        code: 'JOB_CAPACITY',
        status: 503,
        beforeDispatch: true,
        ...(wait ? { receipt: wait } : {}),
      }
    );
  }
  if (error?.code === 'JOB_RECORDS_FULL')
    return Object.assign(
      new Error(
        `SESSION_RECORDS_FULL: The session store holds the most receipts it keeps (${maxRecords} ids). ` +
          (error.retry_at != null
            ? `Retry this same call after ${new Date(error.retry_at).toISOString()}, when the oldest receipt that can expire does`
            : 'Every receipt it holds is running work; retry this same call once one completes and its receipt expires') +
          '; nothing was queued or retired.'
      ),
      {
        code: 'JOB_RECORDS_FULL',
        status: 503,
        beforeDispatch: true,
        ...(error.retry_at != null ? { retry_at: error.retry_at } : {}),
      }
    );
  return error;
};
// WHO ACTS NEXT ON A RECEIPT WITH NO VERDICT (writer plan, stage 2). A finished
// lyric tool says it in its verdict's `outcome`. A receipt that is still
// running, was interrupted, was retired, or whose tool refused has no verdict,
// so it says it here, from what the receipt and the session already hold:
// - running: read it again; the call is never sent a second time;
// - interrupted: resume it, only when it is resumable;
// - interrupted and not resumable: the writer chooses the draft to keep (the
//   receipt's accepted_draft or its own) and sends the call
//   CONTINUATION_UNCERTAIN names; when a writer request may already have been
//   charged, nothing is repeated and the call is the read of this record;
// - retired: its successor is read, or the workflow is opened again;
// - refused, in a new-song session: the call the creation gate admits next,
//   the same data its NEXT line is printed from;
// - a lyric_revise the brief gate refused (BRIEF_REQUIRED), in a new-song
//   session: the same call on the same draft is refused again, and its text
//   says to put lines back and grade that draft first, so it is the writer's
//   decision, and its call the one the gate admits for that grade.
const act = (kind, tool, args = {}) => ({ kind, by: 'writer', call: { tool, args } });
const editRecoveryCall = (session, args) =>
  !args?.recover_only && (session.recovery || session.native?.continuation?.args?.state)
    ? act('next_call', 'lyric_revise', { recover_only: true })
    : act('decision', 'lyric_recover');
const NO_RESULT =
  "No result from the failed call was kept. Call begin_lyrics in the same phase and continue from the person's original request.";
const NO_KEPT_RESULT =
  "No result from the failed call was kept or replayed. Call begin_lyrics in the same phase and continue from the person's original request.";
const reopen = (phase) => act('next_call', 'begin_lyrics', { phase });
// A waiting receipt never projects a write (including one in a raw verdict).
function storageWait(receipt, id) {
  const { tool_result: _result, session_id: _session, ...read } = receipt;
  return {
    ...read,
    resumable: false,
    retry_after_seconds: PENDING_POLL_SECONDS,
    outcome: act('unknown', 'get_operation', { operation_id: read.successor_id ?? id }),
    note: SWEEP_STORE_WAIT_NOTE,
  };
}

const waitForUnadmitted = (tool, args) =>
  fail(
    'JOB_PERSISTENCE_UNAVAILABLE',
    'Nothing ran. Retry this exact call once the session store is working again.',
    {
      retry_after_seconds: PENDING_POLL_SECONDS,
      outcome: act('unknown', tool, args),
    }
  );
const unresolvedWrite = (record, session) =>
  !!(
    record.uncertain_proposal ||
    session.uncertain ||
    record.progress?.uncertain_proposal ||
    record.proposer_usage?.accounting_unknown ||
    (record.state === 'interrupted' && record.proposer_usage?.in_flight)
  );

function recoveryWire(record, session) {
  return (
    (record.state === 'interrupted' && record.progress && JSON.stringify(record.progress)) ||
    session.native?.continuation?.args?.state ||
    session.recovery ||
    null
  );
}

function canExport(record, session) {
  const wire = recoveryWire(record, session);
  if (!wire) return false;
  try {
    recoverState(wire);
    return true;
  } catch {
    return false;
  }
}

const lyricOpening = (record, session) =>
  session.task.domain === 'lyrics' && record.intent.action === 'open';
function followsSweep(parent, args) {
  if (parent.state !== 'completed' || parent.intent.action?.tool !== 'lyric_sweep') return false;
  const next = verdictOf(parent.response?.body?.result)?.outcome;
  return (
    next?.kind === 'next_call' &&
    next.call?.tool === 'lyric_sweep' &&
    requestDigest(next.call.args) === requestDigest(args)
  );
}

const EMPTY_SWEEP = new Set(['planner refused every seed', 'no seed kept']);
const SWEEP_STORE_WAIT_NOTE =
  'The operation store cannot accept work right now. Read this same operation with get_operation after the retry interval; do not resend the write.';
const BAD_SWEEP_NOTE =
  'The saved window had no usable result. Follow the recorded call for a new window.';
const RESTORED_SWEEP_NOTE =
  'The saved sweep result was intact. Its restored receipt supplies the next call.';

const sweepExecution = (record) => ({
  ...record.intent.action.arguments,
  seed_from: record.intent.effective_seed_from,
  count: record.intent.effective_count,
});

// This is evidence of an executed, empty catalog window for the supplied chain
// only. A preflight refusal has no positive tried-setting census; an explicit
// declaration refusal must still follow its ordinary correction route.
function suppliedZeroPlannedStart(verdict, args) {
  const catalog = verdict?.catalog_sweep;
  if (
    verdict?.exit_code !== 2 ||
    verdict.measurement_status !== 'refused' ||
    verdict.sweep_outcome !== 'arguments refused' ||
    !Number.isSafeInteger(catalog?.settings) ||
    catalog.settings < 1 ||
    catalog.planned_settings !== 0 ||
    verdict.timed_out ||
    verdict.cancelled ||
    verdict.uncertain_proposal ||
    verdict.refused?.length ||
    verdict.accepted_shown?.length ||
    verdict.accepted_truncated ||
    ['swept', 'planned', 'planner_refused', 'accepted_count'].some((key) => verdict[key] != null) ||
    !validSweepInterval(args) ||
    (verdict.window &&
      (verdict.window.seed_from !== args.seed_from || verdict.window.count !== args.count))
  )
    return null;
  const next = nextSweepStart(args.seed_from + args.count);
  const reported = verdict.window?.next_seed_from;
  return reported == null || reported === next || reported === args.seed_from + args.count
    ? next
    : null;
}

function usableSweepProof(record, proof, { supplied = false } = {}) {
  if (!proof) return null;
  const { checksum, ...data } = proof;
  const args = sweepExecution(record);
  if (
    checksum !== requestDigest(data) ||
    data.intent !== record.digest ||
    requestDigest(data.args) !== requestDigest(args) ||
    !validSweepInterval(args) ||
    !data.verdict ||
    (data.kind === 'supplied_zero_planned'
      ? !supplied || suppliedZeroPlannedStart(data.verdict, args) == null
      : emptySweepStart(data.verdict, args) == null)
  )
    return null;
  return data;
}

function usableSavedSweepProof(record, session) {
  return usableSweepProof(record, session.sweep_result, {
    supplied: Boolean(savedSuppliedSweep(record, session)),
  });
}

function projectSweep(session, proof) {
  return withExecutionContext(
    childExecutionContext({ drawnSweepCount: session.given_sweep_count === undefined }),
    () =>
      withSessionOutcome(
        session.native.task,
        'lyric_sweep',
        { content: [{ type: 'text', text: JSON.stringify(proof.verdict) }] },
        null,
        proof.args
      )
  );
}

function validSweepInterval(args) {
  return (
    sweepInputs.safeParse({ seed_from: args.seed_from, count: args.count }).success &&
    Number.isInteger(args.seed_from) &&
    Number.isInteger(args.count)
  );
}

function brokenSweep(record, session, result) {
  if (
    session.sweep_pass?.cursor ||
    (session.sweep_pass?.operation === record.request_id &&
      record.intent.sweep_pass_admission?.version === 1 &&
      record.intent.sweep_pass_admission.submitted ===
        requestDigest(record.intent.action.arguments)) ||
    record.state !== 'completed' ||
    record.intent.action?.tool !== 'lyric_sweep' ||
    session.task.phase !== 'create' ||
    session.writer !== 'interview' ||
    session.uncertain ||
    session.semantic_identity !== continuationSemanticIdentity() ||
    result?.isError ||
    !validSweepInterval(sweepExecution(record))
  )
    return false;
  const verdict = verdictOf(result);
  const proof = usableSavedSweepProof(record, session);
  if (!verdict) return true;
  if (proof) {
    const evidence = (v) => ({
      exit_code: v.exit_code,
      window: v.window,
      sweep_outcome: v.sweep_outcome,
      swept: v.swept,
      planned: v.planned,
      planner_refused: v.planner_refused,
      accepted_count: v.accepted_count,
      accepted_shown: v.accepted_shown,
      accepted_truncated: v.accepted_truncated,
      catalog_sweep: v.catalog_sweep,
      ...(proof.kind === 'supplied_zero_planned'
        ? { measurement_status: v.measurement_status, refused: v.refused }
        : {}),
    });
    return (
      requestDigest(evidence(verdict)) !== requestDigest(evidence(proof.verdict)) ||
      requestDigest(verdict.outcome) !==
        requestDigest(verdictOf(projectSweep(session, proof))?.outcome)
    );
  }
  return (
    verdict.exit_code === 2 &&
    (EMPTY_SWEEP.has(verdict.sweep_outcome) ||
      (verdict.sweep_outcome === 'arguments refused' &&
        verdict.catalog_sweep?.planned_settings > 0) ||
      (verdict.sweep_outcome == null &&
        !verdict.refused?.length &&
        (verdict.window != null || verdict.outcome?.kind === 'unknown'))) &&
    emptySweepStart(verdict, sweepExecution(record)) == null
  );
}

// A bound replacement is preselected by the ordinary session source at the
// original admission. Map a colliding draw past the old interval without a
// redraw loop. Keep the admitted width without turning it into a caller choice.
function noGivenSweepFields(args, origin) {
  return Object.keys(args).every(
    (key) => key === 'draw' || (key === 'seed_from' && origin === 'drawn')
  );
}

function sweepReplacement(record, session) {
  const args = sweepExecution(record);
  const start = record.intent.sweep_replacement_start;
  const count = args.count;
  if (
    !Number.isInteger(start) ||
    !sweepInputs.safeParse({ seed_from: start, count }).success ||
    (start < args.seed_from + count && args.seed_from < start + count)
  )
    return null;
  const submitted = { ...record.intent.action.arguments, seed_from: start };
  const parsed = sweepInputs.safeParse(submitted);
  if (
    record.intent.sweep_replaces ||
    !parsed.success ||
    sweepRefusal(parsed.data) ||
    usableSweepProof(record, session.sweep_result)
  )
    return null;
  try {
    admitLyricCall('lyric_sweep', { ...parsed.data, count });
  } catch {
    return null;
  }
  return { args: parsed.data, count };
}

const sweepInputs = z
  .object(LYRIC_TOOL_SCHEMAS.lyric_sweep)
  .partial({ seed_from: true, count: true })
  .strict();

// Only an interrupted sweep with no plan or later work can cross engines.
// Read the submitted action, never a sweep result with its resolved draws.
function interruptedSweep(record, session) {
  const task = session.native?.task;
  if (
    record.state !== 'interrupted' ||
    record.intent.action?.tool !== 'lyric_sweep' ||
    session.task.domain !== 'lyrics' ||
    session.task.phase !== 'create' ||
    session.writer !== 'interview' ||
    session.uncertain ||
    session.recovery ||
    session.native?.continuation ||
    task?.plan ||
    task?.workflow?.plan ||
    task?.workflow?.first_plan ||
    record.checkpoint?.accepted_lines ||
    record.uncertain_proposal ||
    record.progress ||
    record.proposer_usage ||
    session.semantic_identity === continuationSemanticIdentity()
  )
    return null;
  const parsed = sweepInputs.safeParse(record.intent.action.arguments);
  return parsed.success && !sweepRefusal(parsed.data) ? parsed.data : null;
}

const briefRefused = (receipt) =>
  receipt.tool === 'lyric_revise' &&
  (receipt.tool_result?.content || []).some(
    (block) => typeof block?.text === 'string' && /\bBRIEF_REQUIRED: /.test(block.text)
  );
export function receiptOutcome(receipt, session, domain, args = null) {
  const id = receipt.operation_id;
  if (receipt.successor_id && session?.task?.domain === 'lyrics')
    return act('next_call', 'get_operation', { operation_id: receipt.successor_id });
  if (receipt.status === 'pending') return act('next_call', 'get_operation', { operation_id: id });
  if (receipt.status === 'retired') {
    if (receipt.successor_id)
      return act('next_call', 'get_operation', { operation_id: receipt.successor_id });
    return domain === 'lyrics'
      ? act('next_call', 'begin_lyrics')
      : domain === 'recipe'
        ? act('next_call', 'start_recipe')
        : { kind: 'decision', by: 'writer' };
  }
  if (receipt.status === 'interrupted') {
    if (receipt.resumable) return act('next_call', 'resume_operation', { operation_id: id });
    if (receipt.uncertain_proposal || receipt.tool !== 'lyric_revise' || !receipt.session_id)
      return act('unknown', 'get_operation', { operation_id: id });
    return session?.task?.phase === 'edit'
      ? act('decision', 'lyric_revise', { new_run: true })
      : act('decision', 'lyric_grade');
  }
  if (
    receipt.status === 'completed' &&
    receipt.tool === 'lyric_sweep' &&
    !receipt.tool_error &&
    !verdictOf(receipt.tool_result)
  )
    return outcomeOf(receipt.tool, null);
  if (receipt.tool_error && session?.task?.domain === 'lyrics') {
    if (session.task.phase === 'edit') {
      const reason = receipt.tool_result?.content?.[0]?.text;
      if (
        !reason ||
        receipt.uncertain_proposal ||
        args?.recover_only ||
        /^(?:Error: )?BRIEF_LEDGER_UNAVAILABLE:/.test(reason)
      )
        return editRecoveryCall(session, args);
      if (
        receipt.tool === 'lyric_revise' &&
        reason.includes('Call lyric_revise with the latest session_id and `recover_only: true`')
      )
        return act('next_call', 'lyric_revise', { recover_only: true });
      if (briefRefused(receipt)) return act('decision', 'lyric_revise', { new_run: true });
      if (
        ['lyric_sweep', 'lyric_plan', 'lyric_grade'].includes(receipt.tool) ||
        (receipt.tool === 'lyric_revise' && args?.seed != null)
      )
        return act('decision', 'lyric_recover');
      if (
        ['lyric_recover', 'lyric_check', 'lyric_verify', 'lyric_revise', 'lyric_types'].includes(
          receipt.tool
        )
      )
        return act('decision', receipt.tool);
      return editRecoveryCall(session, args);
    }
    if (receipt.tool === 'lyric_sweep') {
      const reason = receipt.tool_result?.content?.[0]?.text;
      if (
        session.task.phase === 'create' &&
        args?.form === undefined &&
        !(
          args?.catalog_form === undefined &&
          (args?.catalog_variant !== undefined || args?.catalog_counts !== undefined)
        ) &&
        /^(?:Error: )?CREATION_STATEMENT:/.test(reason ?? '')
      ) {
        const { conflict } = statementsOf(args);
        if (conflict.length) {
          return {
            kind: 'next_call',
            by: 'writer',
            call: {
              tool: 'lyric_sweep',
              args: { ...args, draw: args.draw.filter((field) => !conflict.includes(field)) },
            },
            conflict,
          };
        }
      }
      const block = receipt.tool_result?.content?.[1];
      if (block?.type === 'text') {
        try {
          const { tool, outcome, refused } = JSON.parse(block.text);
          if (
            tool === receipt.tool &&
            outcome?.kind === 'decision' &&
            outcome.by === 'writer' &&
            !outcome.call &&
            refused?.length
          )
            return outcome;
        } catch {
          /* A plain text refusal has no structured evidence. */
        }
      }
    }
    // On a copy: reading the creation receipts fills in an empty workflow.
    // After the brief gate's refusal the caller reaches for the grade of the
    // draft with its lines put back, whatever run the session carries.
    const brief = briefRefused(receipt);
    const next = nextCreationCall(
      clone(session.native?.task ?? null),
      brief ? null : session.native?.continuation,
      brief ? 'lyric_grade' : receipt.tool,
      args
    );
    if (next?.conflict?.length)
      return {
        kind: 'decision',
        by: 'writer',
        call: { tool: next.tool, args: next.args },
        conflict: [...next.conflict],
      };
    // A plan call that cannot carry a declaration the person made (it named
    // another seed's groups): whether to go on without it is theirs.
    if (next?.dropped?.length)
      return {
        kind: 'decision',
        by: 'person',
        call: { tool: next.tool, args: next.args },
        dropped: droppedOf(next),
      };
    if (next) return act(brief ? 'decision' : 'next_call', next.tool, next.args);
  }
  return null;
}
const restartStep = (domain) =>
  domain === 'recipe'
    ? 'Call start_recipe to open a new recipe session.'
    : domain === 'lyrics'
      ? 'Call begin_lyrics to open a new lyrics session.'
      : 'Open a new session: start_recipe for a recipe, begin_lyrics for lyrics.';
// A closed budget settles every pending reservation as unknown. When the
// ledger cannot record that, the caller must treat the spend as unknown too;
// it must never be asked twice.
function closeBudget(budget) {
  try {
    budget?.close();
    return null;
  } catch (error) {
    return error;
  }
}
const retiredWriter = () =>
  fail(
    'SESSION_WRITER_RETIRED',
    "This session was opened for the service's own writer, which now runs only inside the website chat. Call begin_lyrics for a new session — you write every line — and grade your draft there before revising. lyric_revise with this session_id and recover_only: true exports what this session holds."
  );
const privateFields = new Set([
  'workspace',
  'state',
  'checkpoint',
  'replay_draft',
  'run_id',
  'run_revision',
]);
const privateRun = (text) => text.replace(/run_[a-f0-9]{64}/g, '[private run]');

export function verdictOf(result) {
  for (const block of result?.content || []) {
    if (block.type !== 'text') continue;
    try {
      const value = JSON.parse(block.text);
      if (Number.isInteger(value?.exit_code)) return value;
    } catch {
      /* Plain-text song. */
    }
  }
  return null;
}

// Use the session's actual outcome, including any change of actor by the gate.
// Keep this in the receipt so short and detailed reads leave draft blocks intact.
function creationNote(receipt, outcome, routed = false) {
  const { tool, status } = receipt;
  if (!['lyric_sweep', 'lyric_plan', 'lyric_screen', 'lyric_grade', 'lyric_revise'].includes(tool))
    return;
  const gate =
    'Show only after lyric_revise returns finished_clean, exit_code 0 and certified true.';
  const beforeGrade = ['lyric_sweep', 'lyric_plan', 'lyric_screen'].includes(tool);
  if (status === 'pending')
    return `${beforeGrade ? 'Not graded. ' : ''}${tool} pending. Poll get_operation after retry_after_seconds. ${gate}`;
  if (status !== 'completed' || receipt.successor_id) return;
  const v = verdictOf(receipt.tool_result);
  if (!outcome) outcome = v?.outcome;
  if (!outcome) return;
  if (
    tool === 'lyric_revise' &&
    !receipt.tool_error &&
    v?.status === 'finished_clean' &&
    v.exit_code === 0 &&
    v.certified === true &&
    outcome.kind === 'finished'
  )
    return 'Finished. Present the first lyric_revise block exactly.';
  const graded = tool === 'lyric_revise' || v?.measurement_status === 'graded';
  const state = receipt.tool_error
    ? 'Refused, not finished'
    : graded
      ? 'Graded, not finished'
      : 'Not graded';
  const next = outcome.call?.tool;
  if (outcome.by !== 'writer' || !next) return;
  let move;
  if (
    tool === 'lyric_sweep' &&
    next === tool &&
    outcome.kind === 'next_call' &&
    outcome.conflict?.length
  ) {
    move = outcome.conflict
      .map((field) => `${field} has a value; its draw entry was removed.`)
      .join(' ');
    move += ' Call lyric_sweep with outcome.call.args.';
  } else if (routed) move = `Follow outcome.call: ${next} with the args it names.`;
  else if (outcome.kind === 'unknown')
    move = `Follow outcome.call: ${next} with the args it names. It is a read. Do not send the work again.`;
  else if (next === 'lyric_grade')
    move =
      tool === 'lyric_screen'
        ? 'Write the complete draft and call lyric_grade.'
        : 'Address the blockers and call lyric_grade with the complete corrected draft.';
  else if (next === 'lyric_revise' && v?.exit_code === 4)
    move = "Answer the revision's pending question yourself with lyric_revise.";
  else if (next === 'lyric_revise' && tool === 'lyric_revise' && v?.exit_code === 3)
    move = 'Resolve the open flags and send the full draft to lyric_revise.';
  else if (next === 'lyric_revise' && tool === 'lyric_grade')
    move = 'Call lyric_revise on the recorded draft without changing it.';
  else move = `Follow outcome.call: ${next} with the args it names.`;
  return `${state}. ${move} ${gate}`;
}

// The store refused a finished result as larger than one receipt keeps. The
// tool ran; nothing it produced was kept but a grade's finding that the plan
// changed (resultNotKeptSession), and the same call returns the same result,
// so the refusal names a smaller one instead (JobStore is not edited).
const resultNotKept = (name, task, error, stale = null) => {
  const limit = /\((\d+)\)/.exec(error.message)?.[1];
  return (
    `SESSION_RESULT_NOT_KEPT: ${name} ran, but its result is over the ${limit ? `${limit}-byte ` : ''}limit this session can keep, so it was not saved` +
    (stale
      ? `. The session recorded what it found: ${planChanged(stale)}`
      : ' and nothing the call produced was kept. ' +
        (name === 'lyric_grade' && task.phase !== 'edit'
          ? "Grading the same draft again returns the same result: that limit is this session's, not the song's: report it to the user with the song's length unchanged, or call lyric_grade on a different draft of this plan (it may be too large as well)."
          : `Send ${name} again with a smaller request.`))
  );
};
// For a new song's grade, the kept (pre-call) session is marked so its next
// CREATION_GRADE can say this draft was measured but not kept. The hashes come
// from what the call recorded, exit and measurement_status from its verdict.
function resultNotKeptSession(session, out, name) {
  const after = out.session?.native?.task?.workflow;
  const measured = after?.grade || after?.grade_attempt;
  const workflow = session.native?.task?.workflow;
  if (name !== 'lyric_grade' || !workflow || !measured?.plan_sha256) return session;
  const verdict = verdictOf(out.result);
  const kept = clone(session);
  kept.native.task.workflow.grade_attempt = {
    plan_sha256: measured.plan_sha256,
    draft_sha256: measured.draft_sha256,
    exit_code: Number.isInteger(verdict?.exit_code) ? verdict.exit_code : null,
    ...(typeof verdict?.measurement_status === 'string'
      ? { measurement_status: verdict.measurement_status }
      : {}),
    // A grade that found the plan stale keeps saying so: its way on is a
    // new plan, which a result too large to keep does not change.
    cause: measured.cause === 'plan_changed' ? 'plan_changed' : 'not_kept',
    ...(measured.group_sweep ? { group_sweep: measured.group_sweep } : {}),
  };
  return kept;
}

// A revise the deadline stopped mid-run tells a caller-managed client to
// resume with run_id or state, both of which a session withholds. In a
// session the run's journal is carried, so the continuation is lyric_revise
// with the latest session_id and no answer (song run B, 2026-09-30: a writer
// told to send run_id re-sent the answer instead and was refused).
const CALLER_RESUME =
  / Resume explicitly with run_id or (?:state|checkpoint) under the same declarations; completed proposals are in that journal\./;
const SESSION_RESUME =
  ' Continue with lyric_revise, the latest session_id and no answer: the session carries this run and resumes from its saved position, or replays its journal when that position cannot be trusted. If that is stopped again, lyric_revise with recover_only: true exports the journal, and a new run can start from its accepted lines.';

function visible(value) {
  if (Array.isArray(value)) return value.map(visible);
  if (value && typeof value === 'object' && typeof value.meaning === 'string')
    value = { ...value, meaning: value.meaning.replace(CALLER_RESUME, SESSION_RESUME) };
  if (!value || typeof value !== 'object') return value;
  return Object.fromEntries(
    Object.entries(value)
      .filter(([key]) => !privateFields.has(key))
      .map(([key, item]) => [key, visible(item)])
  );
}

// The raw engine's continue footnote tells a caller-managed client which run
// capability to send back. In a session the server holds that run, so the
// footnote is replaced with the procedure that works here. A suspended run
// continues with the answer; a stopped (parked) run has no pending question,
// so going on is a new run on a rewritten draft — graded first for a new song,
// because creation admits revision only of a draft graded against its plan.
const BRIEF_KEEP =
  ' A line the loop replaced keeps its new text: a draft that puts the old text back is refused (BRIEF_REQUIRED).';
export function continueNote(footnote, task = null, exitCode = null) {
  if (!/no question is pending/.test(footnote))
    return (
      '\n\nCONTINUE: call lyric_revise with the latest session_id and `answer` (one line of song ' +
      'text) or `answers` (one {line, text} per asked line). The session carries the run, its ' +
      'state and its draft.'
    );
  if (task?.phase === 'edit' && exitCode === 2)
    return (
      '\n\nCONTINUE: no question is pending. Rewrite the open line(s), then check the complete ' +
      'rewritten draft with lyric_check, with the same declarations, no seed and the latest session_id. ' +
      "Follow that check's `outcome`: finished when clean, the named call when a flag stands." +
      BRIEF_KEEP
    );
  return task?.phase === 'edit'
    ? '\n\nCONTINUE: no question is pending. Rewrite the open line(s), then call lyric_revise with ' +
        'the latest session_id, the complete rewritten draft, the same declarations this run ' +
        'was given (scheme or groups, relation, and any returns, structures or blueprint) and ' +
        '`new_run: true`.' +
        BRIEF_KEEP
    : '\n\nCONTINUE: no question is pending. Rewrite the open line(s), grade the complete ' +
        'rewritten draft with lyric_grade, then call lyric_revise with that exact draft and ' +
        '`new_run: true` — each call with the latest session_id.' +
        BRIEF_KEEP;
}

// The brief gate's refusals (lyric_tools.js) name the raw engine's call; in
// a session the same call carries the latest session_id, and recover_only
// exports what the session holds. A new song's session revises only a draft
// it graded, so there the draft is graded first.
export function briefNote(text, task = null) {
  if (!/\bBRIEF_(?:REQUIRED|LEDGER_UNAVAILABLE): /.test(text)) return text;
  // The forged-wire refusal names the song a state or checkpoint holds, and a
  // session withholds both: here that song is read with recover_only.
  text = text.replace(
    BRIEF_WIRE_SONG,
    'Call lyric_revise with the latest session_id and `recover_only: true` to read the accepted ' +
      'lyrics this session holds, ' +
      (task?.phase === 'create'
        ? 'grade them with lyric_grade, then call lyric_revise with that exact draft, the latest ' +
          'session_id and `new_run: true`.'
        : 'then call lyric_revise with the latest session_id, `new_run: true`, those lyrics as ' +
          '`draft_text` and the same declarations this run was given.')
  );
  if (task?.phase === 'create')
    text = text.replace(
      // The fix clause names lines as "3, 5 and 7": it ends at the sentence's
      // full stop, or at the comma before "or" in the forged-wire text.
      /Call lyric_revise with `new_run: true` and this draft( with [^.]*?)?(\.|,(?= or ))/,
      (_, which = '', end) =>
        `Grade this draft${which} with lyric_grade, then call lyric_revise with that exact draft, the latest session_id and \`new_run: true\`${end}`
    );
  return text
    .replace(
      'Call lyric_revise with `new_run: true` and',
      'Call lyric_revise with the latest session_id, `new_run: true` and'
    )
    .replace(
      'or call lyric_revise with `new_run: true` and',
      'or call lyric_revise with the latest session_id, `new_run: true` and'
    )
    .replace(
      "Call lyric_revise with `recover_only: true` and the run's state or checkpoint to read its accepted lyrics.",
      'Call lyric_revise with the latest session_id and `recover_only: true` to read the accepted lyrics this session holds.'
    );
}

// A `detail` or `lines` the operation cannot serve is refused by name, with
// the call that works: before, it was ignored (a sweep answered every part with
// its summary) or answered with null or [] (a coverage read on a screen, lines
// past the end of the song), which reads as "there is nothing there".
const orList = (xs) => `${xs.slice(0, -1).join(', ')} or ${xs[xs.length - 1]}`;
function checkDetail(record, result, detail, lines) {
  const tool = record.intent.action?.tool;
  const parts = DETAIL_FOR[tool];
  const plain = 'Call get_operation without detail or lines for the result as published.';
  if (detail === undefined)
    throw new Error(
      `DETAIL_REQUIRED: lines narrows a detail read (${LINE_PARTS.join(', ')}). Add one of those as detail, or omit lines.`
    );
  if (!parts)
    throw new Error(
      `DETAIL_NOT_APPLICABLE: detail applies to a finished ${orList(Object.keys(DETAIL_FOR))}; this operation is ${tool || 'not a tool call'}. ${plain}`
    );
  if (record.state !== 'completed' || !result)
    throw new Error(
      `DETAIL_NOT_READY: this ${tool} is ${record.state}; its verdict has no parts yet. Poll get_operation without detail until status is completed.`
    );
  if (!parts.includes(detail))
    throw new Error(
      `DETAIL_NOT_APPLICABLE: a ${tool} has detail ${parts.join(', ')}; "${detail}" is not one of them.`
    );
  // A finished operation can still have no verdict to take apart: a revise
  // suspended on a question (exit 4) published that question and its brief,
  // and the published view hands them back unchanged whatever detail asks.
  const shape = verdictShape(tool, result.content);
  if (!shape.ready)
    throw new Error(
      `DETAIL_NOT_READY: this ${tool} finished without a verdict to take apart (a revise awaiting answers, at exit 4, or a refusal); it has no detail parts. Call get_operation without detail, and answer its question if it asks one.`
    );
  if (!lines?.length) return;
  if (!LINE_PARTS.includes(detail) || !LINE_TOOLS.includes(tool))
    throw new Error(
      `LINES_NOT_APPLICABLE: lines narrows only ${LINE_PARTS.join(', ')} on a ${orList(LINE_TOOLS)}; detail "${detail}" on a ${tool} has nothing per line. Omit lines.`
    );
  const args = record.intent.action?.arguments || {};
  // With no song in the verdict, the draft's own lines as the tools read them
  // (`lyric_text.js`): every row break the reader splits on, and no blank row
  // or section row. A line-feed split counted a song pasted with carriage
  // returns as one line, and refused its line 3 as past the end.
  const count =
    shape.lines ??
    (Array.isArray(args.draft)
      ? normalizeDraftLines(args.draft).length
      : typeof args.draft_text === 'string'
        ? normalizeDraftLines(textRows(args.draft_text)).length
        : null);
  const past = count ? lines.filter((n) => n > count) : [];
  if (past.length)
    throw new Error(
      `LINES_OUT_OF_RANGE: this ${tool}'s song has ${count} line(s); line(s) ${past.join(', ')} are past its end. Use lines between 1 and ${count}.`
    );
}

// In an edit session a lyric_grade draws a plan from its seed, and a pasted
// song is rarely that plan's length: the harness refuses "they must be the same
// song" and names nothing to do. The only lever it implies, a plan `lines`
// equal to the draft, is out of reach below the form's fewest lines, and the user's lyrics
// were never planned. The call that works on them is lyric_recover, then
// lyric_check; the refusal says so.
const SAME_SONG = /they must be the same song\.$/;
const EDIT_SAME_SONG =
  ' These are lyrics this session did not plan: read them with lyric_recover, then grade them with lyric_check (the latest session_id each time); lyric_revise then takes the checked draft without a seed, with the same declaration lyric_check used.';
function editRefusal(value, task) {
  if (
    task?.phase !== 'edit' ||
    typeof value?.refusal !== 'string' ||
    !SAME_SONG.test(value.refusal)
  )
    return value;
  return { ...value, refusal: value.refusal + EDIT_SAME_SONG };
}

// `view` is how a session publishes a lyric verdict: `tool` names the tool
// that produced it, so a finished grade or revise gets the short verdict, and
// `detail`/`lines` select what get_operation returns in its place
// (verdict_view.js). Without `tool` the blocks are published as stored.
export function publicToolResult(result, task = null, view = {}) {
  const content = (result.content || []).map((block) => {
    if (block.type !== 'text') throw new Error('Unexpected non-text connector result.');
    try {
      return {
        type: 'text',
        text: JSON.stringify(editRefusal(visible(JSON.parse(block.text)), task)),
      };
    } catch {
      // Keep the song verbatim; replace only the raw connector's continuation
      // footnote, which otherwise names an internal run capability. The
      // footnote is ONE paragraph: it ends at the next blank line, and what
      // the engine printed after it (the advice about a refused declaration)
      // is kept. Replacing to the end of the text dropped that advice in
      // every session.
      const text = briefNote(
        block.text.replace(/\n\nCONTINUE: (?:(?!\n\n)[\s\S])*/, (footnote) =>
          continueNote(footnote, task, verdictOf(result)?.exit_code)
        ),
        task
      );
      return { type: 'text', text: privateRun(text) };
    }
  });
  return {
    content: view.tool ? sessionView(view.tool, content, view) : content,
    ...(result.isError ? { isError: true } : {}),
  };
}

// The lines lyric_check or lyric_recover read, split as the tool splits them
// (takeLines in lyric_tools.js). lyric_recover keeps structure rows in its
// input; its verdict's `lines` are the sung lines.
function linesRead(name, args, verdict) {
  if (name === 'lyric_recover' && Array.isArray(verdict?.lines)) return verdict.lines;
  if (Array.isArray(args.lines)) return normalizeDraftLines(args.lines);
  if (typeof args.lines_text === 'string') return draftFromText(args.lines_text);
  return null;
}

// THE SONG A REVISION LEFT, IN AN EDIT SESSION (owner, 16 Nov; #665). A
// revise that answered keeps the song as it left it (`final_draft`): a
// restart without a draft starts there. A new song's session keeps it in its
// grade receipts instead (leftSong in lyric_workflow.js), so it is not kept
// twice. A lyric_check or lyric_recover that ran on other lines moves the
// session off that song, so a restart with no draft has none to start from;
// one on the same lines, or one that was refused, leaves it. A call ran when
// its verdict's `measurement_status` is the tool's own (READ_STATUS): one the
// harness refused in its verdict (exit 2 with a `refusal`) read no lines.
const READ_STATUS = { lyric_check: 'graded', lyric_recover: 'recovered' };
export function keepLeftSong(next, name, args, result, verdict) {
  if (result?.isError) return;
  if (name === 'lyric_revise' && verdict && next.task?.phase === 'edit') {
    if (Array.isArray(verdict.final_draft)) next.left_draft = clone(verdict.final_draft);
  } else if (
    Object.hasOwn(READ_STATUS, name) &&
    verdict?.measurement_status === READ_STATUS[name] &&
    Array.isArray(next.left_draft) &&
    requestDigest(linesRead(name, args, verdict)) !== requestDigest(next.left_draft)
  )
    next.left_draft = null;
}

export async function executeNative(session, name, input) {
  const next = clone(session);
  const args = clone(input);
  // A draft this session restores into a revision is not the caller's own:
  // the brief gate names "this draft" only where the caller sent one.
  const hostDraft = name === 'lyric_revise' && input?.draft == null && input?.draft_text == null;
  if (next.task.domain === 'recipe') {
    // A format applies to the call that asks for it. Rich is the default for
    // every call, as published; an earlier call's format never carries over.
    next.task.format = args.format || 'rich';
    if (['edit_recipe', 'render_recipe'].includes(name)) {
      if (!next.workspace)
        throw fail(
          'SESSION_EMPTY',
          `This session holds no recipe: its start_recipe did not succeed. ${restartStep('recipe')}`
        );
      args.workspace = next.workspace;
    }
  } else if (name === 'lyric_revise') {
    if (args.new_run) next.native.continuation = null;
    // A restart that sends no lyrics starts from the song as the last
    // revision left it, its accepted fixes included (owner, 16 Nov; #665).
    // A new song's session does the same through its grade receipts.
    if (
      args.new_run &&
      next.task.phase === 'edit' &&
      args.draft == null &&
      args.draft_text == null &&
      Array.isArray(next.left_draft)
    )
      args.draft = clone(next.left_draft);
    const carried = next.native.continuation?.args;
    // The maintained client already does this in create mode. Edit sessions
    // need the same restoration, without exposing state to the language model.
    if (carried && next.task.phase === 'edit') {
      for (const [key, value] of Object.entries(carried)) {
        // The authoritative reader verifies equivalent token coordinates against
        // the held continuation. Preserve supplied coordinates for that check;
        // every other declaration and the continuation itself stay fixed.
        if (
          ['pronunciations', 'groups', 'returns', 'numbering'].includes(key) &&
          args[key] !== undefined &&
          (carried.state || carried.checkpoint)
        )
          continue;
        // The same declaration in another spelling is the run's own.
        if (
          args[key] !== undefined &&
          requestDigest(args[key]) !== requestDigest(value) &&
          !sameDeclaration(key, args[key], value)
        )
          throw fail(
            'SESSION_CONTINUATION',
            `${key} differs from the recorded run. To answer its pending question send only answer/answers; to revise a different draft or mandate, send the complete draft and mandate with new_run: true.`
          );
        args[key] = clone(value);
      }
    }
    // Sessions opened before the service writer was confined to the website
    // chat could name it. Such a session cannot revise.
    if (next.writer === 'kitchen') throw retiredWriter();
  }
  const server = buildServer({ task: next.task });
  const [a, b] = InMemoryTransport.createLinkedPair();
  let client;
  try {
    await server.connect(a);
    // The server was built from this tree a line above; comparing its surface
    // with the tree's would compare the tree with itself.
    client = await connectConnector({
      task: next.task,
      transport: b,
      session: next.native,
      verifySurface: false,
    });
    const drawnSweepCount = name === 'lyric_sweep' && session.given_sweep_count === undefined;
    let sweepCheck;
    delete next.sweep_result;
    if (name === 'lyric_sweep') {
      const { originalSweep, onCheckpoint } = requestContext();
      const { checksum, ...previous } = next.sweep_check ?? {};
      delete next.sweep_check;
      sweepCheck = {
        saveResult: (verdict, executed) => {
          const { sweepIntent: intent, suppliedSweep } = requestContext();
          if (next.task.phase !== 'create' || !intent) return;
          const ordinary = emptySweepStart(verdict, input) != null;
          const suppliedZero =
            suppliedSweep &&
            executed?.seed_from === input.seed_from &&
            executed?.count === input.count &&
            suppliedZeroPlannedStart(verdict, input) != null;
          if (!ordinary && !suppliedZero) return;
          const value = {
            intent,
            verdict: clone(verdict),
            args: clone(input),
            ...(!ordinary && suppliedZero ? { kind: 'supplied_zero_planned' } : {}),
          };
          next.sweep_result = { ...value, checksum: requestDigest(value) };
        },
        original: originalSweep ?? input,
        previous: checksum === requestDigest(previous) ? previous : null,
        reuse: () => {
          next.sweep_check = session.sweep_check;
        },
        save: (value) => {
          const receipt = { ...value, checksum: requestDigest(value) };
          onCheckpoint?.({ sweep_check: receipt });
          next.sweep_check = receipt;
        },
      };
    }
    const context = requestContext();
    const sweepPass = name === 'lyric_sweep' ? privateSweepPass(session, next, input) : undefined;
    // Only the existing, injected constructor fixture can opt in. A supplied
    // test panel does not create a pass, cursor, native filter or time cut.
    const suppliedPanel = context.sweepPassFixture?.suppliedPanel;
    const suppliedSweepTestPanel =
      name === 'lyric_sweep' &&
      !sweepPass &&
      context.jobId &&
      next.task.phase === 'create' &&
      context.originalSweep &&
      !noGivenSweepFields(context.originalSweep, session.sweep_start_origin) &&
      typeof suppliedPanel === 'function'
        ? (args, candidates) => {
            const length = suppliedPanel({ args: clone(args), size: candidates.length });
            if (!Number.isInteger(length) || length < 2 || length > candidates.length)
              throw new RangeError('Invalid private supplied sweep test panel.');
            return candidates.slice(0, length);
          }
        : undefined;
    const result = await withExecutionContext(
      childExecutionContext({
        hostDraft,
        drawnSweepCount,
        sweepCheck,
        sweepPass,
        suppliedSweepTestPanel,
        originalLyricArgs: requestContext().originalLyricArgs ?? input,
      }),
      () => client.call(name, args)
    );
    // The client drops a stopped run's continuation itself: a stop's archived
    // journal is provenance, not another pending question.
    next.native = client.snapshot();
    if (!result.isError && next.task.domain === 'recipe') {
      const value = JSON.parse(result.content[0].text);
      if (value.workspace) next.workspace = value.workspace;
    }
    const verdict = verdictOf(result);
    if (neverStarted(verdict)) return { session, result };
    if (name === 'lyric_revise' && verdict && !result.isError) {
      // The last journal a revision returned. recover_only exports it on request.
      next.recovery = verdict.state || verdict.checkpoint || next.recovery || null;
      next.uncertain = !!verdict.uncertain_proposal;
    }
    keepLeftSong(next, name, args, result, verdict);
    return { session: next, result };
  } finally {
    await client?.close();
    await server.close();
  }
}

const refusalCodes = new Set([
  'CREATION_ORDER',
  CREATION_FORM.split(':', 1)[0],
  'CREATION_STATEMENT',
  'CREATION_PLAN',
  'CREATION_GRADE',
  'CREATION_DRAFT',
  'CREATION_CONTINUATION',
  'BRIEF_REQUIRED',
  'STATEMENT_CONFLICT',
  'CONTINUATION_INVALID',
  'SESSION_CONTINUATION',
  PLAN_CHANGED,
  'SESSION_RESULT_NOT_KEPT',
]);
let catalogIds;

function logLyricStep(tool, args, { result, session }) {
  if (session.task.domain !== 'lyrics' || !Object.hasOwn(LYRIC_TOOL_SCHEMAS, tool)) return;
  const verdict = verdictOf(result);
  const event = { tool };
  if (verdict && Object.hasOwn(_verdictInternals.EXIT_MEANING, verdict.exit_code))
    event.exit_code = verdict.exit_code;
  else if (verdict) event.exit_code = 'HARNESS_FAILURE';
  else {
    const prefix = /^(?:Error: )?([A-Z_]+):/.exec(result?.content?.[0]?.text)?.[1];
    event.refusal_code = refusalCodes.has(prefix) ? prefix : 'UNKNOWN';
  }
  const id =
    verdict?.catalog_selection?.catalog_form ??
    verdict?.catalog_form?.id ??
    verdict?.plan_request?.song_form?.id ??
    args.catalog_form ??
    session.native?.task?.workflow?.plan?.request?.song_form?.id;
  if (typeof id === 'string') {
    catalogIds ??= new Set(
      JSON.parse(readFileSync(new URL('../data/song-forms.json', import.meta.url), 'utf8')).map(
        (row) => row.id
      )
    );
    if (catalogIds.has(id)) event.catalog_form = id;
  }
  console.error('[lyric_step] ' + JSON.stringify(event));
}

export class WorkflowSessions {
  constructor({
    store,
    // A store written by an earlier release, read so its sessions stay
    // recoverable and continuable until they expire there.
    legacyStore = null,
    build = {},
    execute = executeNative,
    createBudget = createOperationBudget,
    maxActive = 16,
    drawSweepStart = () => randomInt(MAX_SWEEP_START + 1),
    drawSweepReplacementStart = () => randomInt(MAX_SWEEP_START + 1),
    drawSuppliedSweepOrder = () => randomInt(MAX_SWEEP_START + 1),
    drawSweepCount = sweepCount,
    sweepPassFixture = null,
    sweepSaveClock = null,
    // Deletes what a song stored outside its receipts (lyric_tools.js).
    forgetSong = forgetSongData,
    touchSong = touchSongData,
    sweepSongs = sweepIdleSongs,
    now = Date.now,
    log = console.error,
  } = {}) {
    this.forgetSong = forgetSong;
    this.touchSong = touchSong;
    this.sweepSongs = sweepSongs;
    this.now = now;
    this.log = log;
    // id digest -> { tool, exit_code, at }: songs finished and deleted.
    this.finished = new Map();
    // operation id digest -> a finished song's final result, for its own reads.
    this.results = new Map();
    // Delivery can succeed when storage cannot. This queue retains only
    // custody, independently of the short-lived certified read cache.
    this.pendingSongCleanup = new Map();
    this.store = store;
    this.legacyStore = legacyStore;
    this.build = build;
    this.execute = execute;
    this.createBudget = createBudget;
    this.maxActive = maxActive;
    this.drawSweepStart = drawSweepStart;
    this.drawSweepReplacementStart = drawSweepReplacementStart;
    this.drawSuppliedSweepOrder = drawSuppliedSweepOrder;
    this.drawSweepCount = drawSweepCount;
    this.sweepPassFixture = sweepPassFixture;
    this.sweepSaveClock = sweepSaveClock;
    this.active = new Map();
    // Only lyric work is queued in the background; recipe calls are awaited
    // by their own request and do not count against the lyric queue.
    this.queued = new Set();
    this.uncertainAdmissions = new Set();
    this.storageGeneration = 0;
  }

  lookup(id) {
    const own = this.store.get(id);
    if (own) return own;
    const legacy = this.legacyStore?.get(id);
    return legacy && legacy.state !== 'retired' && legacy.intent?.integration === INTEGRATION
      ? legacy
      : null;
  }

  record(id, domain) {
    const record = this.lookup(id);
    if (record?.state === 'retired')
      throw fail(
        'SESSION_RETIRED',
        `This id's saved state was retired: its retention ended, or newer work needed the space. ${restartStep(domain)}`
      );
    if (this.cleanupPendingFor(id, record))
      throw fail(
        'SESSION_FINISHED',
        `This song finished: its result (exit 0, certified) was delivered. Storage cleanup is not yet confirmed. ${restartStep(domain)}`
      );
    if (this.finishedSong(id))
      throw fail(
        'SESSION_FINISHED',
        `This song finished: its result (exit 0, certified) was delivered, and everything its session stored was deleted then. ${restartStep(domain)}`
      );
    if (!record || record.intent?.integration !== INTEGRATION)
      throw fail(
        'SESSION_UNAVAILABLE',
        `No session or operation with this id is retained here: it was never issued, or it expired (a lyrics session is deleted after an hour with no activity). ${restartStep(domain)}`
      );
    const session = record.response?.body?.session || record.checkpoint?.session;
    if (!session)
      throw fail('SESSION_UNAVAILABLE', `This receipt holds no session. ${restartStep(domain)}`);
    if (domain != null && session.task.domain !== domain)
      throw fail(
        'SESSION_SCOPE',
        `This id belongs to a ${session.task.domain} session, not a ${domain} one; use it only with the ${session.task.domain} tools. ${restartStep(domain)}`
      );
    return { record, session };
  }

  linkedSuccessor(record) {
    if (!record.successor_id) return false;
    const next = this.lookup(record.successor_id);
    return (
      next &&
      (next.intent?.continuation_id === record.request_id || next.state === 'retired') &&
      (!record.song_scope || record.song_scope === next.song_scope)
    );
  }

  // One hop only: the live successor of a receipt retired for space, checked
  // as record() checks any id (integration, session, domain), and continuing
  // exactly this id. A retired or missing successor, or a longer chain, gives
  // null, and record() then refuses with SESSION_RETIRED: it fails closed.
  liveSuccessor(id, domain) {
    const retired = this.lookup(id);
    if (retired?.state !== 'retired' || !retired.successor_id) return null;
    const next = this.lookup(retired.successor_id);
    if (!next || next.state === 'retired' || next.intent?.continuation_id !== id) return null;
    return this.record(next.request_id, domain).record;
  }

  fresh(domain, { phase = 'create', format = 'rich' } = {}) {
    const task = domain === 'recipe' ? { domain, format, maxChars: 1000 } : { domain, phase };
    return {
      version: 1,
      task,
      // Every outside session is written by its caller. The field stays on the
      // record so a session opened for the service writer still reads back as
      // one (and is refused revision).
      writer: domain === 'lyrics' ? 'interview' : null,
      // The song's private tag: what it stores outside its receipts is filed
      // under its digest, and deleted with it (song_scope.js).
      ...(domain === 'lyrics' ? { song: capability() } : {}),
      semantic_identity: continuationSemanticIdentity(),
      workspace: null,
      native: {
        version: 1,
        connector_contract: CONNECTOR_CONTRACT_VERSION,
        task: clone(task),
        continuation: null,
      },
    };
  }

  open(domain, options = {}) {
    if (domain === 'lyrics' && this.store.songIdleClock && this.store.failure)
      throw waitForUnadmitted('begin_lyrics', options);
    const session = this.fresh(domain, options);
    const id = capability();
    try {
      this.store.begin(
        id,
        { request_id: id, integration: INTEGRATION, action: 'open' },
        this.build,
        {
          session,
        },
        { idleMs: this.idleOf(domain), songScope: songScopeOf(session) }
      );
    } catch (error) {
      if (domain === 'lyrics' && this.store.songIdleClock && this.store.failure)
        throw waitForUnadmitted('begin_lyrics', options);
      throw storeAdmissionRefusal(error, this.store.maxRecords, domain, 'open', session.task.phase);
    }
    try {
      this.store.complete(id, 200, { session, result: { content: [] } });
    } catch (error) {
      if (domain === 'lyrics' && this.store.songIdleClock && this.store.failure)
        throw waitForUnadmitted('begin_lyrics', options);
      throw error;
    }
    return this.status(id, domain);
  }

  // Lyric continuations are bound to the scorer that produced them; a recipe
  // workspace is plain data that any release of the engine renders.
  //
  // The stop in a session's own words (the owner's ruling of 29 Nov 2026: the
  // run still stops, and the message says in plain English what happened,
  // that the lines are kept, how to read them and how to start the check
  // again). The codec's sentence names a state or a checkpoint, and a session
  // caller holds neither. The export is named for every session: where no
  // revision has returned it says so itself (NOTHING_TO_RECOVER). How to
  // start the check again follows what the session was opened for.
  assertSemantics(session) {
    if (session.task.domain !== 'lyrics') return;
    try {
      assertContinuationSemantics(session.semantic_identity);
    } catch (error) {
      if (error.code !== 'CONTINUATION_MIGRATION_REQUIRED') throw error;
      throw fail(
        'CONTINUATION_MIGRATION_REQUIRED',
        "The lyric engine changed after this session was recorded, so the session cannot continue. What it recorded was judged by the earlier engine and is not carried into this one, but nothing it holds is lost. Call lyric_revise with this session_id and recover_only: true: it returns the lines and answers of the session's revision, or says that no revision has run. " +
          (session.task.phase === 'edit'
            ? 'Then call begin_lyrics with phase edit for a new session, and check the lines there with lyric_recover and lyric_check.'
            : 'Then call begin_lyrics for a new session, plan the song again there with lines set to the number of lines you keep (lyric_sweep, lyric_plan, lyric_screen), and check the lines against that plan with lyric_grade.')
      );
    }
  }

  // HOW MANY PROCESS RESTARTS IN A ROW cut this operation and the operations
  // it was resumed from (writer plan, stage 2). Stage 0: the server was killed
  // for memory while one long grade ran, the agent resumed it as its receipt
  // said, and the resume was killed the same way; the receipt read
  // "interrupted, resumable" both times, and a third resume would have been a
  // third kill. A resume names the operation it resumes (continuation_id), so
  // the count is read off the records; nothing new is stored.
  restartsInARow(record) {
    let count = 0;
    for (
      let r = record;
      r?.state === 'interrupted' && r.interruption === 'process_restarted';
      r = this.lookup(r.intent.continuation_id)
    ) {
      count++;
      if (r.intent?.action?.resumed !== true) break;
    }
    return count;
  }

  // At least two consecutive process restarts, with no change between the
  // last two retained frontiers. An unavailable parent is not proof of a stall.
  stalledRestart(record, session) {
    if (
      session.task.domain !== 'lyrics' ||
      session.writer !== 'interview' ||
      record.successor_id ||
      record.intent.action?.resumed !== true ||
      this.restartsInARow(record) < 2 ||
      unresolvedWrite(record, session)
    )
      return false;
    const parent = this.lookup(record.intent.continuation_id);
    const original = parent?.checkpoint?.session;
    if (
      !original ||
      parent.successor_id !== record.request_id ||
      original.song !== session.song ||
      original.semantic_identity !== session.semantic_identity ||
      original.task.phase !== session.task.phase ||
      parent.intent.action?.tool !== record.intent.action.tool ||
      unresolvedWrite(parent, original)
    )
      return false;
    const identity = ({ intent, checkpoint, progress }, saved) => {
      if (intent.action.tool === 'lyric_revise') {
        if (!progress) return null;
        return requestDigest({
          journal: progress.journal_id,
          input: progress.input_draft,
          fingerprint: progress.input_fingerprint,
          declarations: progress.connector_declarations,
          semantics: progress.connector_semantic_identity,
          configuration: progress.config_key,
          accepted: progress.accepted_lines,
          proposals: progress.proposals,
          answers: progress.answered,
          round: progress.round,
          cursor: progress.cursor,
          stage: progress.status,
        });
      }
      return requestDigest({
        arguments: intent.action.arguments,
        sweep_seed: intent.effective_seed_from,
        sweep_count: intent.effective_count,
        sweep_cursor: progress?.sweep_check ?? saved.sweep_check,
        plan: saved.native?.task?.workflow?.plan?.sha256,
        stage: progress?.status,
        round: progress?.round,
        accepted: progress?.accepted_lines ?? checkpoint?.accepted_lines,
      });
    };
    const current = identity(record, session);
    return current !== null && current === identity(parent, original);
  }

  // Whether an interrupted operation can continue with resume_operation.
  resumable(record, session) {
    if (
      sweepResumeStopped(record) ||
      record.state !== 'interrupted' ||
      this.store.failure ||
      lyricOpening(record, session)
    )
      return false;
    try {
      this.resumeSnapshot(record, session);
      return !this.stalledRestart(record, session);
    } catch {
      return false;
    }
  }

  // sessionId is null only for start_recipe, which opens its session with the
  // operation instead of writing a separate empty session first.
  submit(sessionId, domain, tool, args, { resumed = false } = {}) {
    if (jsonBytes(args) > HTTP_REQUEST_BYTES - 4096)
      throw fail(
        'SESSION_INPUT_LIMIT',
        'Arguments exceed the recoverable request allowance. Send a smaller request per call.'
      );
    if ((domain === 'lyrics') !== tool.startsWith('lyric_'))
      throw fail(
        'SESSION_SCOPE',
        `Recipe and lyric operations cannot share a session. ${restartStep(domain)}`
      );
    const action = { tool, arguments: clone(args), resumed };
    let parent = null;
    let replacement;
    let suppliedContinuation = false;
    let session;
    if (sessionId == null) {
      if (tool !== 'start_recipe' || resumed)
        throw fail('SESSION_REQUIRED', `Pass the latest session_id. ${restartStep(domain)}`);
      session = this.fresh(domain, { format: args.format });
    } else {
      // A parent retired for space keeps its successor_id. The identical call
      // reaches the operation it already started; any other call is stale.
      const successor = this.liveSuccessor(sessionId, domain);
      if (successor) {
        if (requestDigest(successor.intent.action) !== requestDigest(action))
          throw fail(
            'STALE_SESSION',
            "This session's saved state was retired after it advanced to the operation named by the operation_id after this text. Read it with get_operation and continue from the session_id it returns.",
            { operation_id: successor.request_id }
          );
        return this.status(successor.request_id, domain);
      }
      let original;
      ({ record: parent, session: original } = this.record(sessionId, domain));
      if (parent.successor_id) {
        const { record: existing } = this.record(parent.successor_id, domain);
        if (
          existing.intent.continuation_id !== parent.request_id ||
          (parent.song_scope && existing.song_scope !== parent.song_scope)
        )
          throw fail('CONTINUATION_UNAVAILABLE', restartStep(domain));
        if (requestDigest(existing.intent.action) !== requestDigest(action))
          throw fail(
            'STALE_SESSION',
            'This session already advanced to the operation named by the operation_id after this text. Read it with get_operation and continue from the session_id it returns.',
            { operation_id: parent.successor_id }
          );
        return this.status(existing.request_id, domain);
      }
      if (domain === 'lyrics' && this.store.songIdleClock && this.store.failure) {
        if (resumed || parent.state === 'pending' || this.uncertainAdmissions.has(sessionId))
          return this.status(parent.request_id, domain);
        throw waitForUnadmitted(tool, { ...args, session_id: sessionId });
      }
      if (
        !resumed &&
        parent.state === 'interrupted' &&
        unresolvedWrite(parent, original) &&
        action.tool === parent.intent.action?.tool &&
        requestDigest(action.arguments) === requestDigest(parent.intent.action?.arguments)
      )
        throw fail('CONTINUATION_UNCERTAIN', restartStep(domain));
      if (resumed) {
        if (sweepResumeStopped(parent)) return this.status(parent.request_id, domain);
        if (parent.state !== 'interrupted')
          throw fail(
            'RESUME_NOT_INTERRUPTED',
            `Only an interrupted operation can be resumed; this one is ${parent.state}. Read it with get_operation and continue from its session_id.`
          );
        session = this.resumeSnapshot(parent, original, { vouch: true });
      } else if (parent.state === 'pending') {
        throw fail(
          'SESSION_BUSY',
          'This operation is still running. Poll get_operation with this id and continue from the session_id it returns once completed.'
        );
      } else if (parent.state === 'interrupted') {
        if (this.resumable(parent, original))
          throw fail(
            'SESSION_BUSY',
            'This operation was interrupted and can resume: call resume_operation with this id, or read it with get_operation.'
          );
        // It cannot resume, so nothing of it replays: new work starts from the
        // session as it was before this operation, without its pending run.
        const inputs =
          tool === 'lyric_sweep' && !this.store.failure && interruptedSweep(parent, original);
        if (inputs && requestDigest(inputs) === requestDigest(args)) {
          session = this.fresh('lyrics');
        } else {
          session = clone(original);
          session.native.continuation = null;
        }
      } else {
        session = clone(original);
        const intactSupplied =
          tool === 'lyric_sweep' &&
          (!brokenSweep(parent, original, parent.response?.body?.result) ||
            usableSavedSweepProof(parent, original)) &&
          savedSuppliedSweep(parent, original);
        const supplied =
          intactSupplied?.outcome?.call?.tool === tool &&
          intactSupplied.expected === requestDigest(action.arguments);
        if (supplied) {
          suppliedContinuation = true;
          session.supplied_sweep = applySuppliedCoordinateRelease(session, session.supplied_sweep);
          if (intactSupplied.kind === 'window' && session.sweep_start_origin !== 'given')
            session.sweep_start_origin = 'drawn';
        } else if (tool === 'lyric_sweep') {
          // A client may still follow the native answer. Run its exact next
          // start with the original fields, not the alternate reported link.
          const stock = followsSweep(parent, action.arguments);
          if (stock && intactSupplied?.beforeRelease)
            session.supplied_sweep = clone(intactSupplied.beforeRelease);
          else if (!stock || !intactSupplied) delete session.supplied_sweep;
        }
        if (tool === 'lyric_sweep' && session.sweep_pass) {
          // Check the caller against the independent admitted inputs. A bad
          // cursor or damaged public outcome cannot redirect this request.
          const originalArgs = parent.intent.action.arguments;
          const independent =
            session.sweep_pass.branch === 'empty'
              ? {
                  ...originalArgs,
                  seed_from: nextSweepStart(
                    parent.intent.effective_seed_from + parent.intent.effective_count
                  ),
                }
              : originalArgs;
          const different = requestDigest(independent) !== requestDigest(action.arguments);
          if (session.sweep_pass.stopped || different) {
            const saved = this.status(parent.request_id, domain);
            const call = saved.outcome?.call;
            return {
              ...saved,
              note:
                (different
                  ? 'That different search request did not run. '
                  : 'This stopped search did not run again. ') +
                (call
                  ? `Follow the saved ${call.tool} call with its recorded arguments.`
                  : 'Read this same operation with get_operation.'),
            };
          }
        }
        if (
          tool === 'lyric_sweep' &&
          !intactSupplied &&
          brokenSweep(parent, original, parent.response?.body?.result)
        ) {
          if (parent.intent.sweep_replaces && parent.intent.sweep_original_given === false)
            throw fail(
              'SWEEP_RECOVERY',
              'Two saved windows had no usable result. Call begin_lyrics with phase create instead.'
            );
          const candidate = sweepReplacement(parent, original);
          if (candidate) {
            if (requestDigest(candidate.args) !== requestDigest(action.arguments))
              throw fail(
                'SWEEP_RECOVERY',
                'The saved window had no usable result. Call get_operation with this operation ID and send only its recorded replacement call.'
              );
            replacement = candidate;
          }
        }
      }
    }
    this.assertSemantics(session);
    if (tool === 'lyric_revise') {
      if (session.uncertain && !args.new_run)
        throw fail(
          'CONTINUATION_UNCERTAIN',
          "The last revision's outcome is unknown, so its run cannot continue and nothing of it is replayed. Its accepted lines are in get_operation's accepted_draft (or the last verdict's final_draft). To go on, " +
            (session.task.phase === 'edit'
              ? 'call lyric_revise with the draft you keep, its mandate and new_run: true.'
              : "grade the draft you keep with lyric_grade, then call lyric_revise with that draft and new_run: true, using the session_id the grade's receipt returns.")
        );
      if ((args.answer != null || args.answers != null) && !args.new_run) {
        if (!session.native.continuation)
          throw fail(
            'NO_PENDING_QUESTION',
            'This session has no suspended revision awaiting an answer. ' +
              (session.task.phase === 'edit'
                ? 'Call lyric_revise with the complete draft and its mandate to start a run.'
                : 'To revise a draft, grade it with lyric_grade, then call lyric_revise with that exact draft.')
          );
      }
    }
    // A lyric session written before songs were tagged gets its tag here: from
    // this operation on, what it stores is its own (song_scope.js).
    if (domain === 'lyrics' && !session.song) session.song = capability();
    // Uncertainty forbids replaying the uncertain run, not independent work.
    if (session.uncertain) {
      session.uncertain = false;
      session.native.continuation = null;
    }
    if (domain === 'lyrics' && this.queued.size >= this.maxActive)
      throw fail(
        'SESSION_CAPACITY',
        'The lyric operation queue is full. Retry this same call with the same session_id shortly; nothing was queued.'
      );
    // The recognition caps (#677 W5), before an operation exists: the same
    // check the tool runs, on the arguments the operation would run with —
    // for a revision that continues, with the run the session carries.
    if (domain === 'lyrics') {
      const carried =
        tool === 'lyric_revise' && !args.new_run ? session.native?.continuation?.args : null;
      admitLyricCall(tool, carried ? { ...carried, ...definedArgs(args) } : args);
    }
    // Keep the caller's action intact for duplicate matching. Journal the draw
    // alongside it so even a crash before the first worker turn is recoverable.
    let effectiveSeed;
    let effectiveCount;
    let replacementStart;
    let replacementAdmission;
    let suppliedDraw;
    if (tool === 'lyric_sweep') {
      effectiveSeed =
        args.seed_from ??
        (resumed
          ? parent.intent.effective_seed_from
          : (session.drawn_sweep_start ?? this.drawSweepStart()));
      if (args.seed_from === undefined) {
        if (!resumed && session.drawn_sweep_start === undefined)
          session.sweep_start_origin = 'drawn';
        session.drawn_sweep_start = effectiveSeed;
      } else if (replacement) {
        session.drawn_sweep_start = effectiveSeed;
      } else if (
        !resumed &&
        !suppliedContinuation &&
        !followsSweep(parent, args) &&
        session.sweep_pass?.expected !== requestDigest(action.arguments)
      ) {
        const proof = usableSweepProof(parent, session.sweep_result);
        const projected = proof && verdictOf(projectSweep(session, proof))?.outcome;
        if (
          projected?.call?.tool !== tool ||
          requestDigest(projected.call.args) !== requestDigest(args)
        )
          session.sweep_start_origin = 'given';
      }
      if (args.count !== undefined) session.given_sweep_count = args.count;
      if (
        session.task.phase === 'create' &&
        !session.native?.task?.workflow?.plan &&
        !session.supplied_sweep &&
        Object.keys(action.arguments).some(
          (key) => key !== 'seed_from' || session.sweep_start_origin !== 'drawn'
        )
      ) {
        suppliedDraw = resumed ? parent.intent.supplied_sweep_draw : this.drawSuppliedSweepOrder();
        if (!Number.isSafeInteger(suppliedDraw)) suppliedDraw = effectiveSeed;
        if (action.arguments.form === undefined)
          session.supplied_sweep = startSuppliedSweep(
            session.sweep_start_origin === 'drawn'
              ? Object.fromEntries(
                  Object.entries(action.arguments).filter(([key]) => key !== 'seed_from')
                )
              : action.arguments,
            suppliedKeys,
            suppliedDraw
          );
      }
      // Older interrupted sweeps had a required count in the original action.
      const retry =
        parent.intent.action?.tool === tool &&
        requestDigest(parent.intent.action.arguments) === requestDigest(action.arguments) &&
        neverStarted(verdictOf(parent.response?.body?.result));
      effectiveCount =
        replacement?.count ??
        (resumed || retry
          ? (parent.intent.effective_count ?? args.count)
          : (session.given_sweep_count ??
            (session.sweep_pass?.expected === requestDigest(action.arguments)
              ? session.sweep_pass.width
              : undefined) ??
            this.drawSweepCount(effectiveSeed, LYRIC_TOOL_SCHEMAS.lyric_sweep.count)));
      args = { ...args, seed_from: effectiveSeed, count: effectiveCount };
      if (replacement) {
        replacementAdmission = {
          sweep_replaces: parent.digest,
          sweep_original_given: !noGivenSweepFields(
            parent.intent.action.arguments,
            session.sweep_start_origin
          ),
        };
      } else if (resumed || retry) {
        replacementStart = parent.intent.sweep_replacement_start;
        if (parent.intent.sweep_replaces)
          replacementAdmission = {
            sweep_replaces: parent.intent.sweep_replaces,
            sweep_original_given: parent.intent.sweep_original_given,
          };
      } else if (session.task.phase === 'create') {
        const drawn = this.drawSweepReplacementStart();
        if (Number.isInteger(drawn) && drawn >= 0 && drawn <= MAX_SWEEP_START) {
          const end = effectiveSeed + effectiveCount;
          replacementStart =
            drawn < end && effectiveSeed < drawn + effectiveCount ? nextSweepStart(end) : drawn;
        }
      }
    }
    // A receipt written by an earlier release is copied here unchanged, so the
    // single-successor rule holds for it in the store that admits the
    // successor; the store adopts it in the same admission as the new record.
    const adopt = parent && !this.store.get(sessionId) ? parent : null;
    const id = capability();
    // Supplied fields stay on the exact main sweep/receipt path until the
    // shared last step is designed: the private packed prefix cannot recover
    // the stock engine's complete reason report at a stopped boundary.
    const b2Eligible =
      tool === 'lyric_sweep' &&
      session.task.phase === 'create' &&
      !session.supplied_sweep?.kept?.length &&
      args.catalog_form === undefined &&
      args.form === undefined &&
      session.given_sweep_count === undefined &&
      noGivenSweepFields(action.arguments, session.sweep_start_origin);
    const oldAnchor = session.sweep_pass || resumed ? parent?.intent.sweep_pass_admission : null;
    const nextWindow = !resumed && !!oldAnchor && session.sweep_pass?.branch === 'empty';
    const anchor = b2Eligible
      ? {
          version: 1,
          root: oldAnchor?.root ?? id,
          window: (oldAnchor?.window ?? 0) + (nextWindow ? 1 : 0),
          resetUsed:
            !nextWindow &&
            (oldAnchor?.resetUsed === true || session.sweep_pass?.branch === 'reset'),
          sourceOperation: parent?.request_id ?? null,
          submitted: requestDigest(action.arguments),
          seed: effectiveSeed,
          width: effectiveCount,
        }
      : null;
    try {
      this.store.begin(
        id,
        {
          request_id: id,
          ...(parent ? { continuation_id: sessionId } : {}),
          integration: INTEGRATION,
          action,
          ...(tool === 'lyric_sweep'
            ? {
                effective_seed_from: effectiveSeed,
                effective_count: effectiveCount,
                ...(anchor ? { sweep_pass_admission: anchor } : {}),
                ...(suppliedDraw === undefined ? {} : { supplied_sweep_draw: suppliedDraw }),
                ...(replacementStart === undefined
                  ? {}
                  : { sweep_replacement_start: replacementStart }),
                ...replacementAdmission,
              }
            : {}),
        },
        this.build,
        {
          session,
          // The resumed worker may stop before emitting its first checkpoint.
          // Preserve the parent's accepted words for export and retention only;
          // they are not progress from this operation and cannot authorize replay.
          ...(resumed && tool === 'lyric_revise'
            ? { accepted_lines: clone(parent.progress.accepted_lines) }
            : {}),
        },
        { adopt, idleMs: this.idleOf(domain), songScope: songScopeOf(session) }
      );
    } catch (error) {
      // A failed write can leave a partial admission on disk. Read the known
      // predecessor instead of promising that resubmission is unadmitted.
      if (domain === 'lyrics' && this.store.songIdleClock && this.store.failure && sessionId) {
        this.uncertainAdmissions.add(sessionId);
        return this.status(sessionId, domain);
      }
      throw storeAdmissionRefusal(
        error,
        this.store.maxRecords,
        domain,
        resumed ? 'resume' : sessionId ? 'submit' : null,
        session.task.phase
      );
    }
    if (domain === 'lyrics') this.queued.add(id);
    const generation = this.storageGeneration;
    const promise = new Promise((resolve) => setImmediate(resolve))
      .then(() => this.run(id, session, tool, args, action.arguments, anchor, generation))
      .finally(() => {
        if (this.active.get(id) !== promise) return;
        this.active.delete(id);
        this.queued.delete(id);
      });
    this.active.set(id, promise);
    return this.status(id, domain);
  }

  async run(
    id,
    session,
    name,
    args,
    original,
    admittedSweep = null,
    generation = this.storageGeneration
  ) {
    const fenced = this.store.songIdleClock != null;
    const ownsWrite = () =>
      !fenced || (generation === this.storageGeneration && !this.store.failure);
    const checkWrite = () => {
      if (!ownsWrite())
        throw Object.assign(new Error('Connector storage no longer owns this operation'), {
          code: 'JOB_PERSISTENCE_UNAVAILABLE',
        });
    };
    if (!ownsWrite()) return;
    if (admittedSweep && (this.store.failure || this.store.get(id)?.state !== 'pending')) return;
    // Only the pending -> completed write owns the event. Polls and retries
    // read that receipt, and interrupted work has no finished step yet.
    const { supplied_sweep: suppliedJournal, ...workerSession } = session;
    const complete = (body) => {
      checkWrite();
      if (name === 'lyric_sweep') {
        if (suppliedJournal) body.session.supplied_sweep = suppliedJournal;
        body = finishSuppliedSweep(body, this.store.get(id), original, args);
      }
      let saved;
      try {
        saved = this.store.complete(id, 200, body);
      } catch (error) {
        if (
          verdictOf(body.result)?.sweep_pass ||
          body.session.sweep_evidence?.operation === id ||
          !body.session.sweep_result ||
          !['JOB_CAPACITY', 'JOB_PAYLOAD_TOO_LARGE'].includes(error?.code)
        )
          throw error;
        // The private backup must not displace a valid original result. Both
        // capacity refusals are checked before this operation commits.
        delete body.session.sweep_result;
        saved = this.store.complete(id, 200, body);
      }
      if (saved.state !== 'completed') return;
      try {
        logLyricStep(name, args, body);
      } catch {
        // A logging fault must never change a committed receipt.
      }
    };
    let budget;
    let sweepSaveStarted;
    // Kept in scope for the catch: a result the store refuses as too large was
    // still executed, and the refusal says so.
    let out;
    try {
      budget = this.createBudget({ id });
      const controller = new AbortController();
      const scope = songScopeOf(session);
      if (scope) {
        try {
          this.touchSong(scope, this.now());
        } catch {
          /* A touch only extends what the song keeps; it never fails a call. */
        }
      }
      out = await withExecutionContext(
        {
          task: session.task,
          sessionWriteAllowed: fenced ? ownsWrite : undefined,
          signal: controller.signal,
          budget,
          jobId: id,
          originalLyricArgs: original,
          originalSweep: name === 'lyric_sweep' ? original : undefined,
          suppliedSweep: name === 'lyric_sweep' && !!suppliedJournal?.kept?.length,
          sweepIntent: name === 'lyric_sweep' ? this.store.get(id)?.digest : undefined,
          sweepAdmission:
            name === 'lyric_sweep' ? this.store.get(id)?.intent.sweep_pass_admission : undefined,
          sweepPassFixture: name === 'lyric_sweep' ? this.sweepPassFixture : undefined,
          sweepSaveClock: name === 'lyric_sweep' ? this.sweepSaveClock : undefined,
          sweepAdmissionBlock:
            name === 'lyric_sweep'
              ? (settingCount) => {
                  if (this.store.failure) return 'latch';
                  if (this.store.get(id)?.state !== 'pending') return 'custody';
                  const packed = sweepEvidenceBounds(settingCount).maximumPackedBytes;
                  return packed < JOB_STORE_WIRE_LIMITS.checkpointBytes &&
                    packed < JOB_STORE_WIRE_LIMITS.responseBytes &&
                    this.store.sizeOf(id) + JOB_STORE_WIRE_LIMITS.responseBytes <=
                      this.store.maxRecordBytes
                    ? null
                    : 'capacity';
                }
              : undefined,
          onSweepSaveStart:
            name === 'lyric_sweep'
              ? () => {
                  sweepSaveStarted ??= (this.sweepSaveClock ?? sweepSaveReserve).start();
                }
              : undefined,
          // Files what this operation stores under its song (song_scope.js).
          songScope: scope,
          onCheckpoint: (value) => {
            checkWrite();
            return this.store.checkpoint(id, value);
          },
          onProposerUsage: (value) => {
            checkWrite();
            return this.store.proposerUsage(id, value);
          },
        },
        () => this.execute(suppliedJournal ? workerSession : session, name, args)
      );
      // Settling the budget can itself fail (the paid-call ledger refusing to
      // persist). That is an accounting fact about THIS operation, not a
      // storage fault: the finished result is kept, the session is marked
      // uncertain so its run cannot be replayed, and the store stays healthy.
      const accountingError = closeBudget(budget);
      if (!ownsWrite()) return;
      if (verdictOf(out.result)?.sweep_pass === 'custody') return;
      if (accountingError || budget.snapshot().unknownUsd > 0) {
        out.session.uncertain = true;
        const v = verdictOf(out.result);
        if (neverStarted(v)) {
          v.retained.stage = 'spawned';
          v.proposer_usage_unknown = true;
          v.outcome = sessionOutcome(session.task, name, v, { uncertain_proposal: true }, args);
          out.result = { content: [{ type: 'text', text: JSON.stringify(v) }] };
        }
      }
      if (accountingError)
        this.store.proposerUsage(id, {
          ...this.store.get(id)?.proposer_usage,
          accounting_unknown: true,
        });
      if (verdictOf(out.result)?.sweep_pass === 'missed_commit') {
        this.store.checkpoint(id, {
          ...this.store.get(id)?.progress,
          sweep_missed_commits: out.session.sweep_pass.misses,
        });
        this.store.interrupt(id, 'sweep_commit_missed');
      } else {
        const accounted = budget.snapshot();
        const b2 =
          verdictOf(out.result)?.sweep_pass || out.session.sweep_evidence?.operation === id;
        complete(
          b2
            ? sweepCompletionBody(out.session, out.result, accounted)
            : { ...out, accounting: accounted }
        );
        if (sweepSaveStarted != null && this.store.get(id)?.state === 'completed')
          (this.sweepSaveClock ?? sweepSaveReserve).committed(sweepSaveStarted);
      }
    } catch (error) {
      try {
        const accountingError = closeBudget(budget);
        if (!ownsWrite()) return;
        // Tool refusals from the maintained client occur before dispatch.
        // Once a provider/checkpoint was recorded, preserve that journal and
        // uncertainty instead of replacing it with an ordinary error response.
        const record = this.store.get(id);
        if (accountingError || budget?.snapshot().unknownUsd > 0)
          this.store.proposerUsage(id, { ...record?.proposer_usage, accounting_unknown: true });
        if (
          accountingError ||
          record?.progress ||
          record?.proposer_usage ||
          budget?.snapshot().events.length ||
          (name === 'lyric_revise' && !error.beforeDispatch)
        )
          this.store.interrupt(id, 'operation_interrupted');
        else {
          const notKept = out && error?.code === 'JOB_PAYLOAD_TOO_LARGE';
          const kept = notKept ? resultNotKeptSession(session, out, name) : session;
          const w = kept.native?.task?.workflow;
          // Only a grade finds a plan stale: another tool's result too large
          // to keep keeps its own way on, whatever the session already held.
          const stale =
            notKept &&
            name === 'lyric_grade' &&
            w?.grade_attempt?.cause === 'plan_changed' &&
            w.plan
              ? w
              : null;
          complete({
            session: kept,
            result: {
              isError: true,
              content: [
                {
                  type: 'text',
                  text: notKept ? resultNotKept(name, session.task, error, stale) : error.message,
                },
                ...(name === 'lyric_sweep' && error.beforeDispatch && error.correction
                  ? [{ type: 'text', text: JSON.stringify(error.correction) }]
                  : []),
              ],
            },
            accounting: budget?.snapshot() || null,
          });
        }
      } catch (storageError) {
        try {
          this.store.failedCompletion(id, storageError);
        } catch (fatal) {
          // A capacity refusal that cannot even record its own interruption is
          // a persistence failure. Latch it in memory (that path never writes)
          // so the receipt reads interrupted and no new work is admitted. This
          // promise is nobody's to await on the lyrics path; it must not reject.
          this.store.failedCompletion(
            id,
            Object.assign(new Error(fatal.message), { code: 'JOB_PERSISTENCE' })
          );
        }
      }
    }
  }

  // vouch: the snapshot is built to run (resume), not to ask whether it could
  // (resumable). The state it builds from the stored progress record is then
  // recorded as one this server returned, for the run the record names.
  resumeSnapshot(record, original, { vouch = false } = {}) {
    const session = clone(original);
    this.assertSemantics(session);
    if (session.task.domain === 'lyrics' && session.writer !== 'interview') throw retiredWriter();
    if (record.intent.action.tool !== 'lyric_revise') {
      if (session.task.domain === 'lyrics' && unresolvedWrite(record, session))
        throw fail('CONTINUATION_UNCERTAIN', restartStep(session.task.domain));
      if (record.intent.action.tool === 'lyric_sweep' && record.progress?.sweep_check)
        session.sweep_check = clone(record.progress.sweep_check);
      if (record.intent.action.tool === 'lyric_sweep' && record.progress?.sweep_missed_commits) {
        const route = sweepMissedCommitRoute({
          previousMisses: record.progress.sweep_missed_commits - 1,
          operationId: record.request_id,
        });
        if (route.blocked) return session; // Resume admission stops before this.
        const original = record.intent.action.arguments;
        session.sweep_pass = {
          ...(session.sweep_pass ?? {
            root: record.request_id,
            window: 0,
            cursor: null,
            width: record.intent.effective_count,
            resetUsed: false,
          }),
          expected: requestDigest(original),
          misses: route.consecutiveMisses,
          operation: record.request_id,
        };
      }
      return session;
    }
    const progress = record.progress;
    const goOn =
      session.task.phase === 'edit'
        ? 'call lyric_revise with the draft you keep, its mandate and new_run: true.'
        : "grade the draft you keep with lyric_grade, then call lyric_revise with that draft and new_run: true, using the session_id the grade's receipt returns.";
    if (
      !progress ||
      unresolvedWrite(record, session) ||
      progress.status === 'proposing' ||
      progress.new_run_required ||
      ['journal_capacity', 'finished'].includes(progress.status) ||
      !Array.isArray(progress.input_draft) ||
      !Array.isArray(progress.accepted_lines) ||
      !progress.answered ||
      !progress.connector_declarations
    ) {
      throw fail(
        'CONTINUATION_UNCERTAIN',
        "This operation has no safe revision checkpoint, so it cannot resume and nothing of it is replayed. Its accepted lines are in get_operation's accepted_draft; lyric_revise with this id as session_id and recover_only: true exports its journal. To go on, pass this id as the session_id: " +
          goOn
      );
    }
    // The session is the running engine's (assertSemantics above passed) and
    // this one operation's saved progress is not: only the operation stops,
    // so the sentence is about the operation, and the session goes on. The
    // codec's sentence names a state or a checkpoint, which a session caller
    // does not hold.
    try {
      assertContinuationSemantics(progress.connector_semantic_identity);
    } catch (error) {
      if (error.code !== 'CONTINUATION_MIGRATION_REQUIRED') throw error;
      throw fail(
        'CONTINUATION_MIGRATION_REQUIRED',
        "This operation's saved progress was not written by the lyric engine that is running now, so it cannot resume and nothing of it is replayed. Nothing it holds is lost: its accepted lines are in get_operation's accepted_draft, and lyric_revise with this id as session_id and recover_only: true returns its lines and answers. To go on, pass this id as the session_id: " +
          goOn
      );
    }
    // The journal's declarations are declarationsOf's, which writes the
    // planner's defaults into every run; a pasted song's (unseeded) run is
    // refused a plan-only field, so none is carried for one (as the chat's
    // recovered envelope does, chat.js).
    const declarations =
      typeof progress.connector_declarations.seed === 'number'
        ? progress.connector_declarations
        : Object.fromEntries(
            Object.entries(progress.connector_declarations).filter(
              ([k]) => !PLAN_FIELDS.includes(k) || ['seed', 'relation', 'group_types'].includes(k)
            )
          );
    // Sealed like every interview state (LOOP_REDESIGN.md §2.8 F).
    const wire = encodeInterviewWire(progress);
    if (vouch) vouchResumeWire(progress, wire);
    session.native.continuation = {
      seed: declarations.seed,
      args: {
        ...declarations,
        draft: progress.input_draft,
        state: wire,
      },
    };
    return session;
  }

  // `domain` is null on the shared /mcp endpoint, which serves both families;
  // the operation's own session says which one it belongs to.
  resume(id, domain) {
    // A parent retired for space keeps its successor_id. If that successor is
    // this parent's own resume, return it; anything else is stale.
    const successor = this.liveSuccessor(id, domain);
    if (successor) {
      if (successor.intent.action?.resumed !== true)
        throw fail(
          'STALE_SESSION',
          "This operation's saved state was retired after it advanced to another operation (named by the operation_id after this text), which is not its resume. Read that operation with get_operation and continue from the session_id it returns.",
          { operation_id: successor.request_id }
        );
      return this.status(successor.request_id, domain);
    }
    const { record, session } = this.record(id, domain);
    if (session.task.domain === 'lyrics' && this.store.songIdleClock && this.store.failure)
      return this.status(id, domain);
    if (record.state !== 'interrupted')
      throw fail(
        'RESUME_NOT_INTERRUPTED',
        `Only an interrupted operation can be resumed; this one is ${record.state}. Read it with get_operation and continue from its session_id.`
      );
    if (sweepResumeStopped(record)) return this.status(id, domain);
    if (
      lyricOpening(record, session) ||
      (session.task.domain === 'lyrics' &&
        !record.successor_id &&
        this.stalledRestart(record, session))
    )
      return this.status(id, domain);
    const { tool, arguments: args } = record.intent.action;
    return this.submit(id, session.task.domain, tool, tool === 'lyric_revise' ? {} : args, {
      resumed: true,
    });
  }

  // Export, without an operation, the revision journal a lyric session holds:
  // an interrupted revision's own checkpoint, else the suspended run, else the
  // run that last stopped. Nothing is replayed, graded, stamped or recorded.
  recover(id, domain, { recovery_part } = {}) {
    const { record, session } = this.record(id, domain);
    if (session.task.domain !== 'lyrics')
      throw fail('SESSION_SCOPE', 'recover_only exports a lyrics session, not a recipe.');
    if (record.state === 'pending')
      throw fail(
        'SESSION_BUSY',
        'This operation is still running. Poll get_operation with this id, then recover from the session_id it returns.'
      );
    // The store holds a checkpoint as the worker wrote it, not as a wire; hand
    // it over as the plain JSON journal it is (no checksum is claimed for it).
    const wire = recoveryWire(record, session);
    if (!wire)
      throw fail(
        'NOTHING_TO_RECOVER',
        "This session holds no revision journal yet: no lyric_revise has returned in it. Read its accepted lines, if any, from get_operation's accepted_draft."
      );
    const exported = recoverState(wire, { part: recovery_part || 'all' });
    return {
      content: [{ type: 'text', text: privateRun(JSON.stringify(exported)) }],
    };
  }

  // Compute a recipe call without recording it, for when the store refuses
  // the receipt. The result is exact; it belongs to no session.
  async compute(sessionId, domain, tool, args) {
    const session =
      sessionId == null
        ? this.fresh(domain, { format: args.format })
        : this.record(sessionId, domain).session;
    return this.execute(session, tool, args);
  }

  // A refusal that is about the store (full, out of space, or latched after a
  // write failed), not about the call.
  storeRefused(error) {
    return (
      !!this.store.failure ||
      ['JOB_CAPACITY', 'JOB_PAYLOAD_TOO_LARGE'].includes(error?.code) ||
      error?.status === 503
    );
  }

  // `deliver`: this read hands the operation's result to the caller
  // (get_operation, resume_operation). A plain delivering read of a lyric
  // song's final result, exit 0 and certified, deletes the song: every
  // receipt of its session and everything it stored elsewhere. The receipt
  // returned is the last thing the song gives.
  status(id, domain, { detail, lines, exported = false, deliver = false } = {}) {
    const kept = domain == null || domain === 'lyrics' ? this.keptResult(id) : null;
    if (kept) {
      if (detail !== undefined || lines?.length)
        checkDetail(
          { state: 'completed', intent: { action: { tool: kept.tool } } },
          kept.result,
          detail,
          lines
        );
      return {
        ...kept.read,
        tool_result: publicToolResult(kept.result, kept.task, { tool: kept.tool, detail, lines }),
      };
    }
    const found = this.lookup(id);
    if (found?.state === 'retired') {
      const retired = {
        operation_id: id,
        status: 'retired',
        interruption: found.interruption ?? 'receipt_payload_retired',
        ...(found.successor_id ? { successor_id: found.successor_id } : {}),
        note: found.successor_id
          ? `This id's saved state was retired: its retention ended, or newer work needed the space. It had already advanced to the operation in successor_id: read that with get_operation and continue from the session_id it returns.`
          : `This id's saved state was retired: its retention ended, or newer work needed the space. ${restartStep(domain)}`,
        resumable: false,
        durable: this.store.durable,
        retention_ms: this.retentionOf(found),
        expires_at: this.expiryOf(found),
        uncertain_proposal: false,
      };
      if (
        this.store.songIdleClock &&
        this.store.failure &&
        found.lyric_phase &&
        domain !== 'recipe'
      )
        return storageWait(retired, id);
      if (!retired.successor_id && found.lyric_phase && domain !== 'recipe' && !this.store.failure)
        return { ...retired, outcome: reopen(found.lyric_phase) };
      return { ...retired, outcome: receiptOutcome(retired, null, domain) };
    }
    const { record, session } = this.record(id, domain);
    const saved = record.response?.body?.result;
    const badSweep =
      !this.store.failure &&
      !record.successor_id &&
      !unresolvedWrite(record, session) &&
      brokenSweep(record, session, saved);
    const proof = badSweep && usableSavedSweepProof(record, session);
    const replacement = badSweep && !proof && sweepReplacement(record, session);
    const result = proof ? projectSweep(session, proof) : saved;
    if (detail !== undefined || lines?.length) checkDetail(record, result, detail, lines);
    const accepted = record.progress?.accepted_lines ?? record.checkpoint?.accepted_lines;
    const resumable = this.resumable(record, session);
    const restarts = this.restartsInARow(record);
    // The id continues the workflow when its operation finished, or when it was
    // interrupted and cannot resume (new work then starts from before it). A
    // start_recipe that failed opened nothing to continue.
    const continues =
      record.state === 'completed'
        ? !(record.intent.action?.tool === 'start_recipe' && !session.workspace)
        : record.state === 'interrupted' && !resumable && !this.store.failure;
    const receipt = {
      operation_id: id,
      status: record.state,
      ...(continues ? { session_id: id } : {}),
      ...(this.linkedSuccessor(record) ? { successor_id: record.successor_id } : {}),
      ...(record.intent.action?.tool ? { tool: record.intent.action.tool } : {}),
      ...(result
        ? {
            tool_result: publicToolResult(result, session.task, {
              tool: record.intent.action?.tool,
              detail,
              lines,
            }),
          }
        : {}),
      ...(result?.isError ? { tool_error: true } : {}),
      ...(accepted ? { accepted_draft: accepted } : {}),
      ...(record.interruption ? { interruption: record.interruption } : {}),
      ...(restarts ? { restarts_in_a_row: restarts } : {}),
      ...(record.state === 'pending' ? { retry_after_seconds: PENDING_POLL_SECONDS } : {}),
      resumable,
      durable: this.store.durable,
      retention_ms: this.retentionOf(record),
      expires_at: this.expiryOf(record),
      uncertain_proposal: unresolvedWrite(record, session),
    };
    const done =
      deliver && detail === undefined && !lines?.length
        ? this.finalVerdict(record, session, result)
        : null;
    if (!done && this.store.songIdleClock && this.store.failure && session.task.domain === 'lyrics')
      return storageWait(receipt, id);
    if (proof) {
      const recoveredSupplied = savedSuppliedSweep(record, session);
      if (recoveredSupplied) {
        Object.assign(receipt, suppliedSweepDisclosure(session.supplied_sweep), {
          sweep_chain_stop: recoveredSupplied.kind,
          outcome: recoveredSupplied.outcome,
        });
      }
      const note = creationNote(receipt, recoveredSupplied?.outcome, Boolean(recoveredSupplied));
      receipt.note = note ? `${RESTORED_SWEEP_NOTE} ${note}` : RESTORED_SWEEP_NOTE;
      return receipt;
    }
    if (replacement) {
      receipt.note = BAD_SWEEP_NOTE;
      receipt.outcome = act('next_call', 'lyric_sweep', replacement.args);
      // The damaged projection is not evidence and cannot advertise another call.
      delete receipt.tool_result;
      return receipt;
    }
    if (badSweep && record.intent.sweep_replaces && record.intent.sweep_original_given === false) {
      receipt.note =
        'Two saved windows had no usable result. This is a program fault, not evidence against the request. Open a clean create session.';
      receipt.outcome = reopen('create');
      delete receipt.tool_result;
      return receipt;
    }
    if (
      !receipt.successor_id &&
      this.store.failure === null &&
      record.state === 'interrupted' &&
      record.progress?.sweep_missed_commits
    ) {
      const route = sweepMissedCommitRoute({
        previousMisses: record.progress.sweep_missed_commits - 1,
        operationId: id,
      });
      receipt.outcome = route.outcome;
      if (route.blocked) {
        delete receipt.session_id;
        receipt.resumable = false;
        receipt.note =
          'The search could not save after repeated attempts. ' + restartStep('lyrics');
      }
      return receipt;
    }
    const sweepPass = session.sweep_pass;
    if (
      !receipt.successor_id &&
      record.intent.sweep_pass_admission &&
      noGivenSweepFields(record.intent.action.arguments, session.sweep_start_origin)
    ) {
      if (this.store.failure) {
        // A saved verdict may name a write from before the latch. Do not
        // expose that stale instruction while the store can only be read.
        delete receipt.tool_result;
        delete receipt.session_id;
        return {
          ...receipt,
          outcome: act('unknown', 'get_operation', { operation_id: id }),
          retry_after_seconds: PENDING_POLL_SECONDS,
          note: SWEEP_STORE_WAIT_NOTE,
        };
      }
    }
    if (
      !receipt.successor_id &&
      record.state === 'completed' &&
      record.intent.action?.tool === 'lyric_sweep' &&
      sweepPass?.operation === id &&
      record.intent.sweep_pass_admission &&
      noGivenSweepFields(record.intent.action.arguments, session.sweep_start_origin)
    ) {
      const v = verdictOf(result);
      const submitted = record.intent.action.arguments;
      let call;
      if (!sweepPass.stopped && ['cut', 'reset', 'empty'].includes(sweepPass.branch)) {
        const next =
          sweepPass.branch === 'empty'
            ? {
                ...submitted,
                seed_from: nextSweepStart(
                  record.intent.effective_seed_from + record.intent.effective_count
                ),
              }
            : submitted;
        const anchor = record.intent.sweep_pass_admission;
        if (
          requestDigest(next) === sweepPass.expected ||
          ((sweepPass.branch === 'cut' || sweepPass.branch === 'reset') &&
            anchor?.submitted === requestDigest(submitted))
        )
          call = act('next_call', 'lyric_sweep', next);
      } else if (sweepPass.stopped) {
        call = reopen('create');
      }
      const inconsistent = !call;
      if (
        inconsistent ||
        v?.sweep_pass !== sweepPass.branch ||
        requestDigest(v?.outcome ?? null) !== requestDigest(call)
      )
        delete receipt.tool_result;
      if (inconsistent) delete receipt.session_id;
      return {
        ...receipt,
        outcome: call ?? reopen('create'),
        note: inconsistent
          ? 'The saved search call could not be verified. ' + restartStep('lyrics')
          : sweepPass.branch === 'cut'
            ? 'The search saved the settings it finished. Follow the recorded call to continue with the next setting in the same window.'
            : receipt.tool_result
              ? v?.report
              : undefined,
      };
    }
    if (
      !done &&
      !receipt.successor_id &&
      session.task.domain === 'lyrics' &&
      receipt.status !== 'pending'
    ) {
      const interrupted = receipt.status === 'interrupted';
      const verdict =
        !interrupted && Object.hasOwn(LYRIC_TOOL_SCHEMAS, receipt.tool) ? verdictOf(result) : null;
      const route = (outcome, fields = {}) => {
        const routed = {
          ...receipt,
          ...fields,
          outcome,
          ...(verdict?.exit_code === 1 ||
          (verdict?.exit_code === -1 &&
            receipt.uncertain_proposal &&
            outcome.kind === 'next_call' &&
            outcome.by === 'writer' &&
            outcome.call?.tool === 'begin_lyrics')
            ? {
                tool_result: withOutcome(receipt.tool, receipt.tool_result, {}, (_, v) =>
                  v?.exit_code === verdict.exit_code ? outcome : null
                ),
              }
            : {}),
        };
        if (session.task.phase === 'create' && !Object.hasOwn(fields, 'note')) {
          const note = creationNote(routed, outcome, true);
          if (note) routed.note = note;
        }
        return routed;
      };
      const fresh = reopen(session.task.phase);
      const failed =
        verdict?.exit_code === 1 && verdict.measurement_status === 'no_authenticated_verdict';
      const unresolved = receipt.uncertain_proposal || verdict?.uncertain_proposal;
      if (this.store.failure && (interrupted || failed || unresolved))
        return route(act('unknown', 'get_operation', { operation_id: id }), {
          retry_after_seconds: PENDING_POLL_SECONDS,
          note: SWEEP_STORE_WAIT_NOTE,
        });
      if (!this.store.failure) {
        if (session.writer !== 'interview' || (lyricOpening(record, session) && interrupted))
          return route(fresh);
        if (interrupted && !resumable && this.stalledRestart(record, session)) {
          // A sweep checkpoint may parse as JSON but cannot export a revision.
          const wire = recoveryWire(record, session);
          let savedDraft = false;
          if (wire) {
            try {
              savedDraft = !!recoverState(wire).final_draft?.length;
            } catch {
              // No readable accepted draft in this record.
            }
          }
          if (savedDraft)
            return exported
              ? route(fresh)
              : route(act('next_call', 'lyric_revise', { recover_only: true }), {
                  note: 'Work did not move across two restarts. Recover the recorded revision with lyric_revise using recover_only before starting new work.',
                });
          if (session.task.phase === 'create' && !accepted)
            return route(fresh, {
              note: 'Work did not move across two restarts. Call begin_lyrics to continue with a fresh opening.',
            });
        }
        if (unresolved || (interrupted && !resumable) || failed) {
          const inputs = !unresolved && interruptedSweep(record, session);
          if (inputs) return route(act('next_call', 'lyric_sweep', inputs));
          if (canExport(record, session))
            return route(
              exported ? fresh : act('next_call', 'lyric_revise', { recover_only: true })
            );
          if (unresolved || session.semantic_identity !== continuationSemanticIdentity())
            return route(fresh);
          const task = session.native?.task;
          if (failed && receipt.tool === 'lyric_screen' && task?.workflow?.plan) {
            const next = !session.native.continuation && retainedDraftCall(task, accepted);
            return next
              ? route(act('next_call', next.tool, next.args))
              : route(act('next_call', 'lyric_screen'), { note: failedScreenNote(verdict) });
          }
          if (accepted) {
            const next = retainedDraftCall(task, accepted);
            return route(next ? act('next_call', next.tool, next.args) : fresh);
          }
          if (failed) {
            const kept =
              verdict.checkpoint ||
              verdict.state ||
              verdict.final_draft ||
              session.recovery ||
              session.native?.continuation;
            if (
              !kept &&
              (session.task.phase !== 'create' || session.sweep_start_origin !== 'drawn')
            )
              return route(fresh, { note: NO_KEPT_RESULT });
            return route(fresh, kept ? {} : { note: NO_RESULT });
          }
        }
      }
    }
    const supplied =
      record.state === 'completed' &&
      !badSweep &&
      !receipt.successor_id &&
      savedSuppliedSweep(record, session);
    if (supplied) {
      if (this.store.failure) {
        delete receipt.tool_result;
        delete receipt.session_id;
        return {
          ...receipt,
          outcome: act('unknown', 'get_operation', { operation_id: id }),
          retry_after_seconds: PENDING_POLL_SECONDS,
          note: SWEEP_STORE_WAIT_NOTE,
        };
      }
      const note = creationNote(receipt, supplied.outcome, true);
      return {
        ...receipt,
        ...suppliedSweepDisclosure(session.supplied_sweep),
        sweep_chain_stop: supplied.kind,
        outcome: supplied.outcome,
        ...(note ? { note } : {}),
      };
    }
    const outcome = receiptOutcome(receipt, session, domain, record.intent.action?.arguments);
    if (session.task.domain === 'lyrics' && outcome?.call?.tool === 'resume_operation')
      receipt.note =
        'Continue the interrupted operation with resume_operation using this operation ID.';
    if (session.task.phase === 'create') {
      const note = creationNote(receipt, outcome);
      if (note) receipt.note = note;
    }
    // The outer receipt's optional call is an object when present. Keep
    // the raw verdict's explicit null on the tool result alone.
    if (outcome?.kind === 'unknown' && outcome.call === null)
      return { ...receipt, outcome: { kind: outcome.kind, by: outcome.by } };
    const read = outcome ? { ...receipt, outcome } : receipt;
    if (!done) return read;
    const cleanupConfirmed = this.deleteSong(record, session, done);
    const { session_id: _gone, successor_id: _next, ...rest } = read;
    const last = {
      ...rest,
      retention_ms: RESULT_KEPT_MS,
      expires_at: this.now() + RESULT_KEPT_MS,
      note: cleanupConfirmed
        ? `${rest.note ? `${rest.note} ` : ''}This song is finished: exit 0, certified. Everything its session stored was deleted when this result was delivered, so nothing of it reaches another song. Only this result stays readable here, with get_operation and detail, for ${RESULT_KEPT_MS / 60000} minutes; nothing continues from it. To write another song, call begin_lyrics.`
        : 'This song is finished: exit 0, certified. Storage cleanup could not be confirmed. Read this certified result with get_operation; do not resubmit the finished write.',
    };
    this.keepResult(id, {
      read: last,
      result,
      task: session.task,
      tool: record.intent.action?.tool,
    });
    return last;
  }

  keepResult(id, kept) {
    const now = this.now();
    for (const [k, m] of this.results)
      if (now - m.at > RESULT_KEPT_MS || this.results.size >= FINISHED_CAP) this.results.delete(k);
      else break;
    this.results.set(idDigest(id), { ...kept, at: now });
  }

  keptResult(id) {
    const m = this.results.get(idDigest(id));
    if (!m) return null;
    if (this.now() - m.at > RESULT_KEPT_MS) {
      this.results.delete(idDigest(id));
      return null;
    }
    return m;
  }

  // The idle limit of a lyric session's receipts; null keeps the store's.
  // A store kept with a shorter limit keeps it: a song never outlives it.
  idleOf(domain) {
    if (domain !== 'lyrics') return null;
    const ttl = this.store.ttlMs;
    return Number.isSafeInteger(ttl) && ttl > 0 && ttl < SESSION_IDLE_MS ? null : SESSION_IDLE_MS;
  }

  expiryOf(record) {
    return (
      this.store.expiresAt?.(record, this.now()) ?? record.updated_at + this.retentionOf(record)
    );
  }

  retentionOf(record) {
    return typeof this.store.ttlOf === 'function' ? this.store.ttlOf(record) : this.store.ttlMs;
  }

  // The verdict of a lyric song's final result, or null: a completed
  // lyric_revise that finished clean (exit 0, certified), or a completed
  // lyric_check of supplied lyrics, exit 0, measured and certified, whose
  // outcome is finished.
  finalVerdict(record, session, result) {
    if (session?.task?.domain !== 'lyrics' || record.state !== 'completed' || result?.isError)
      return null;
    const tool = record.intent?.action?.tool;
    if (tool !== 'lyric_revise' && tool !== 'lyric_check') return null;
    const v = verdictOf(result);
    if (!v || v.exit_code !== 0 || v.certified !== true || v.findings_measured !== true)
      return null;
    const outcome = outcomeOf(tool, v, record.intent.action?.arguments || {});
    if (tool === 'lyric_revise' && outcome?.kind === 'finished') return { tool, v };
    if (tool === 'lyric_check' && outcome?.kind === 'finished') return { tool, v };
    return null;
  }

  // Every receipt of the song: the records filed under its scope, plus the
  // chain of continuations (a receipt an earlier release wrote carries no
  // scope), in this store and the legacy one.
  songChain(record, session) {
    const ids = new Set(this.store.songRecords?.(songScopeOf(session)) || []);
    const seen = new Set();
    for (let at = record; at && !seen.has(at.request_id); ) {
      seen.add(at.request_id);
      ids.add(at.request_id);
      const up = at.intent?.continuation_id;
      at = up ? this.store.get(up) || this.legacyStore?.get(up) : null;
    }
    for (let next = record.successor_id; next && !ids.has(next); ) {
      ids.add(next);
      next = (this.store.get(next) || this.legacyStore?.get(next))?.successor_id;
    }
    return [...ids];
  }

  cleanupPendingFor(id, record) {
    if (record?.song_scope && this.pendingSongCleanup.has(record.song_scope)) return true;
    for (const pending of this.pendingSongCleanup.values()) if (pending.ids.has(id)) return true;
    return false;
  }

  deleteSong(record, session, { tool, v }) {
    const scope = songScopeOf(session);
    const key = scope ?? idDigest(record.request_id);
    const pending = {
      scope,
      finalId: record.request_id,
      ids: new Set(this.songChain(record, session)),
      tool,
      exitCode: v.exit_code,
    };
    this.pendingSongCleanup.set(key, pending);
    return this.cleanDeliveredSong(key, pending);
  }

  cleanDeliveredSong(key, pending) {
    if (this.store.failure) return false;
    const { scope, ids, tool, exitCode, finalId } = pending;
    // Keep the completed source intact until ancillary cleanup has been
    // durably confirmed. A failed attempt remains closed, not re-executable.
    try {
      if (scope && this.forgetSong(scope, { confirmDurable: true }) === false)
        throw new Error('one or more song ledgers have not saved deletion');
      if (scope) for (const id of this.store.songRecords(scope)) ids.add(id);
      const legacy = this.legacyStore
        ? [...ids].filter((id) => this.legacyStore.get(id)?.intent?.integration === INTEGRATION)
        : [];
      if (this.legacyStore && (legacy.length || pending.legacyRemovalStarted)) {
        pending.legacyRemovalStarted = true;
        this.legacyStore.forget(legacy, { confirmDurable: true });
        if (legacy.some((id) => this.legacyStore.records.has(id))) return false;
      }
      const ordinary = [...ids].filter((id) => id !== finalId);
      this.store.forget(ordinary, { confirmDurable: true });
      if (ordinary.some((id) => this.store.records.has(id))) return false;
      this.store.forget([finalId], { confirmDurable: true });
      if (this.store.records.has(finalId)) return false;
    } catch (error) {
      this.log(`[sessions] a finished song's stored data was not all deleted (${error.message})`);
      return false;
    }
    this.pendingSongCleanup.delete(key);
    const now = this.now();
    for (const id of ids) {
      for (const [k, m] of this.finished)
        if (now - m.at > FINISHED_KEPT_MS || this.finished.size >= FINISHED_CAP)
          this.finished.delete(k);
        else break;
      this.finished.set(idDigest(id), { tool, exit_code: exitCode, at: now });
    }
    this.log(`[sessions] song finished (${tool} exit ${exitCode}): cleanup confirmed`);
    return true;
  }

  sweepDeliveredSongs() {
    if (this.store.failure) return;
    // A ledger serializes its whole map on save. One scope per pass avoids
    // multiplying that cost by the backlog in a single server tick.
    const head = this.pendingSongCleanup.entries().next().value;
    if (!head) return;
    const [key, pending] = head;
    if (!this.cleanDeliveredSong(key, pending)) {
      this.pendingSongCleanup.delete(key);
      this.pendingSongCleanup.set(key, pending);
    }
  }

  sweepResultCache(now = this.now()) {
    for (const [k, m] of this.results) if (now - m.at > RESULT_KEPT_MS) this.results.delete(k);
  }

  // Run on a timer by the server: deletes every receipt past its idle limit
  // (a lyric session's is an hour) and everything an idle song stored outside
  // its receipts. Nothing waits for a later read to find them.
  sweep() {
    let songs = 0;
    this.sweepResultCache();
    this.sweepDeliveredSongs();
    try {
      if (!this.store.failure) this.store.prune();
    } catch (error) {
      this.log(`[sessions] idle receipts were not all deleted (${error.message})`);
    }
    try {
      songs = this.sweepSongs(this.now());
    } catch (error) {
      this.log(`[sessions] an idle song's stored data was not all deleted (${error.message})`);
    }
    if (songs) this.log(`[sessions] deleted ${songs} song(s) idle for an hour`);
    return songs;
  }

  finishedSong(id) {
    const m = this.finished.get(idDigest(id));
    if (!m) return null;
    if (this.now() - m.at > FINISHED_KEPT_MS) {
      this.finished.delete(idDigest(id));
      return null;
    }
    return m;
  }

  async wait(id) {
    await this.active.get(id);
  }
}
