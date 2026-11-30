import { bindEvidenceContext } from './lyrics_evidence_binding.js';
// chat.js — the public chat bar's backend: page → here → Gemini → the engine.
//
// WHY A BACKEND AT ALL. codex.html is served by GitHub Pages, which is static.
// A Gemini key in the page is a key anyone can read out of the page, so the
// browser cannot call Google directly and something server-side has to hold the
// credential. This is that something, mounted on the MCP service that already
// has the engine and the catalog in memory.
//
// The conversation travels in a signed client envelope. Long-running clients
// can also supply a random request capability: job_store persists a receipt and
// safe continuation checkpoints before paid work starts. Model reservations,
// token settlement and turn counters use durable stores when configured.
//
// THE ENVELOPE IS SIGNED. The client returns `history` verbatim, so without a
// signature anyone could post a fabricated transcript — including invented model
// turns — and use our key as a general-purpose completion proxy. The HMAC means
// a caller may only ever EXTEND a transcript this server wrote, by one user
// message. They can still say anything in that message; that is what a chat bar
// is. What they cannot do is choose the other half of the conversation.

import crypto from 'node:crypto';
import { performance } from 'node:perf_hooks';
import { requestContext, withExecutionContext } from './execution_context.js';
import { createOperationBudget, paidLedger } from './paid_budget.js';
import { loadChatSecret } from './job_store.js';
import { encodeInterviewWire } from './state_codec.js';
import { lyricContext, taskDomain } from './task_contract.js';
import { runKeyOf } from './run_store.js';
import { RUNS, vouchResumeWire } from './lyric_tools.js';
import { CATALOG_FIELDS, PLAN_FIELDS } from './lyric_workflow.js';
import { CONNECTOR_CONTRACT_VERSION } from './contract_version.js';
import {
  encodeState,
  continuationSemanticIdentity,
  assertContinuationSemantics,
} from './state_codec.js';
import { runtimeAssets } from './runtime_assets.js';
import { jsonBytes } from './payload_limits.js';
import express from 'express';
import { Windows, clientIp } from './ratelimit.js';
import { createSpendStore } from './spend_store.js';
import { TOOL_BUDGET_MS } from './budget.js';
import {
  buildSurface,
  runTurn,
  DEFAULT_MODEL,
  LIMITS,
  turnBudget,
  priceFor,
  PRICING,
  PICKER_MODELS,
  pickableModel,
  RETRY_TRANSIENT,
  RATE_LIMIT_RETRY,
} from './gemini_agent.js';

// ── limits ───────────────────────────────────────────────────────────────────
//
// Every number here is a real ceiling with a real reason, and all of them are
// env-overridable so the deploy can tighten without a code change.
//
// THE BINDING CONSTRAINT IS GOOGLE'S, NOT OURS: the key this runs on is on the
// free tier — 15 requests per MINUTE for gemini-3.1-flash-lite — and one
// conversation spends one request per tool hop, measured at 4-7. So the service
// supports roughly two concurrent conversations before Google starts refusing,
// which is why CONCURRENCY exists and why a 429 is reported to the user as
// "busy" rather than waited out: a chat bar that silently stalls for 38 seconds
// reads as broken, and retrying inside the request just moves the queue. Since
// 2026-09-02 (M-168) a 429 is retried inside RATE_LIMIT_RETRY's eight-second
// budget first — one refill slot of the per-minute limiter — and reported only
// past it.
const num = (name, fallback) => {
  const v = Number(process.env[name]);
  return Number.isFinite(v) && v > 0 ? v : fallback;
};

// The mean cost of one chat turn, MEASURED across the probe battery's rows
// and declared here because two ceilings below are derived from it rather
// than sized against it in prose. `CHAT_MEAN_TURN_USD` overrides it, which is
// what a repricing needs rather than an edit.
export const MEAN_TURN_USD = Number(process.env.CHAT_MEAN_TURN_USD) || 0.01;

// The day's dollar budget, hoisted so the turn-count ceiling can be DERIVED
// from it. Raised from $2 by the owner 2026-09-02.
const DAILY_USD = num('CHAT_DAILY_USD', 25);

// How much room the turn-count ceiling keeps above the budget it must not
// pre-empt. At 1.0 the two ceilings are exactly TIED at the measured mean
// and which one fires is decided by noise — the inversion this constant
// exists to prevent, one sitting after it happened. At 2 the dollar cap
// still binds first even if turns run at HALF the measured mean, which is
// the direction that would otherwise let the count ceiling quietly become
// the budget.
export const TURNS_HEADROOM = Number(process.env.CHAT_TURNS_HEADROOM) || 2;

export const CHAT_LIMITS = {
  perIpPerMinute: num('CHAT_IP_RPM', 4),
  perIpPerHour: num('CHAT_IP_RPH', 30),
  concurrency: num('CHAT_CONCURRENCY', 2),
  // ~~2~~ **25** since 2026-09-02, raised by the owner in the same sitting as
  // the $2.50 per-turn cap and for the same reason: at $2 the turn cap sat
  // ABOVE the day's whole budget, so one admitted turn could carry the day
  // past its ceiling (the daily check runs BEFORE a turn and never
  // interrupts one in flight). At $25 the turn cap is back under the day and
  // that overshoot is zero — `chatCeilings()` reports it either way rather
  // than either number being trusted to stay put.
  dailyUsd: DAILY_USD,
  // 600 was too tight to describe a recording in the terms this thing rewards —
  // a mood, a room, an era, a piece of gear, and which instrument each applies
  // to — so a user with a real brief had to cut it down before asking. At the
  // deployed model's input price 5000 chars is ~1250 tokens, and even re-sent on
  // every hop of a ~~12-step~~ **50-step (2026-09-26)** turn that is ~~under
  // $0.002~~ **about $0.016**, against the per-turn
  // ceiling `maxTurnUsd` enforces (~~$0.10~~ **$2.50** since 2026-09-02).
  // The cap that actually bounds spend is that one, not this.
  maxMessageChars: num('CHAT_MAX_MESSAGE', 5000),
  // 400_000 until 2026-08-28, sized for history alone. The envelope now also
  // carries the revise state (`lyric` — measured at ~262KB on a real 28-line
  // run, capped at 2MiB by the tool's own MAX_STATE_CHARS), so the old ceiling
  // would have ended a revise conversation mid-run with "grown too long".
  // 1.5MB holds the measured state plus a long transcript and stays under the
  // express.json body limit the POST must fit inside (~~2MiB~~; now
  // HTTP_REQUEST_BYTES in payload_limits.js, 4.5 MiB).
  maxHistoryBytes: num('CHAT_MAX_HISTORY_BYTES', 1_500_000),
  maxTurns: num('CHAT_MAX_TURNS', 50),
  // A SECOND daily ceiling, in turns, deliberately independent of the first.
  //
  // The dollar cap is only as good as the pricing table behind it: it needs a
  // known price, correct token accounting, and Google's rates not to have moved.
  // This one needs none of those — it counts requests. If the money arithmetic
  // is ever wrong in the cheap direction, this is what still stops the day.
  //
  // ~~400 turns at the measured ~$0.01 mean is roughly $4, comfortably above
  // the $2 dollar cap, so in normal operation the dollar cap is what the
  // service actually hits and this never fires.~~ **STRUCK 2026-09-02, AND
  // THE RELATION INVERTED WHEN THE DOLLAR CEILING MOVED TO $25**: 400 turns
  // at that same ~$0.01 mean is still roughly $4, which is now well UNDER
  // the day's dollar ceiling, so in ordinary operation THIS is what the
  // service reaches first and the dollar cap is what never fires. That is
  // not a defect — a count ceiling needs no pricing table and is the sounder
  // of the two — but it did mean raising `CHAT_DAILY_USD` alone bought
  // roughly nothing: the ordinary day stayed bounded near $4 by this number
  // until it moved too. **IT MOVED THE SAME DAY**, on the owner's *"bring it
  // actually up to $25 a day"*, and the resolution is the derivation below
  // rather than a second figure. `chatCeilings().perDay` says which of the
  // two an ordinary day reaches rather than leaving it to whichever is
  // smaller, and it reads `dailyUsd` now. This ceiling still exists for the
  // case where the dollar cap cannot do its job.
  // ~~400~~ **DERIVED 2026-09-02**, on the owner's *"bring it actually up to
  // $25 a day"*. Typing a second number would have re-armed the same trap:
  // two ceilings, one question, and whichever is smaller winning in silence.
  // It is `dailyUsd / MEAN_TURN_USD * TURNS_HEADROOM` now — 5,000 at the
  // shipped figures — so the dollar budget is what an ordinary day reaches
  // and this cannot silently become the budget again when either number
  // moves. `CHAT_MAX_TURNS_PER_DAY` still overrides it outright.
  //
  // WHAT IT COSTS, SAID RATHER THAN DISCOVERED: this ceiling is the only
  // bound that survives a WRONG PRICING TABLE, and its worst case scales
  // with it — 5,000 turns at the worst LEGAL turn is
  // `chatCeilings().worstCaseDayUsd`, which the status endpoint reports.
  // What keeps that from being one client's to reach is the rate limiter,
  // not this: `perIpPerHour` bounds a single address to
  // `chatCeilings().perIpPerDay` turns a day, so the ceiling above is a
  // FLEET bound and needs several distinct clients to approach.
  maxTurnsPerDay: num(
    'CHAT_MAX_TURNS_PER_DAY',
    Math.ceil((DAILY_USD / MEAN_TURN_USD) * TURNS_HEADROOM)
  ),
};

/**
 * The shared paid-call ledger admits each model request against the remaining
 * turn and day dollars, including kitchen calls. Historical outer-model hop
 * estimates remain explicitly labelled; they cannot predict kitchen spend.
 */
export function chatCeilings(limits = CHAT_LIMITS, agent = LIMITS, model = undefined) {
  const budget = turnBudget(agent, model === undefined ? DEFAULT_MODEL : model);
  const perTurn = budget === null ? 'UNPRICED_MODEL' : 'maxTurnUsd';
  // Which ceiling a worst-case turn meets first ON EACH SURFACE: a lyric hop
  // requests ~16x the output tokens of a recipe hop, so one answer for both
  // would describe neither (`turnBudget().surfaces`, 2026-09-26).
  const perTurnBySurface =
    budget === null
      ? null
      : Object.fromEntries(Object.keys(budget.surfaces).map((name) => [name, 'maxTurnUsd']));
  const turnCapExceedsDay = agent.maxTurnUsd > limits.dailyUsd;
  // AND THE DAY HAS TWO CEILINGS OF ITS OWN, WHICH IS THE SAME QUESTION ONE
  // AXIS OVER. `dailyUsd` bounds the day in dollars and `maxTurnsPerDay`
  // bounds it in requests, deliberately independent because the count needs
  // no pricing table. Which of them an ordinary day reaches first is
  // arithmetic over a MEAN turn, and it INVERTED when the dollar figure
  // moved to $25: the count ceiling priced at that mean is the dollars the
  // day actually reaches.
  const dayByTurnsUsd = limits.maxTurnsPerDay * MEAN_TURN_USD;
  return {
    perTurn: budget === null ? 'UNPRICED_MODEL' : 'perRequestReservation',
    admissionStrategy: 'per-model-request-reservation',
    dayBudgetScope: 'chat-and-kitchen-mcp',
    outerModelEstimate:
      budget === null ? null : { perTurn, perTurnBySurface, ...budget, scope: 'outer-model-only' },
    turnUsd: agent.maxTurnUsd,
    dailyUsd: limits.dailyUsd,
    turnCapExceedsDay,
    // Admission never knowingly crosses the declared priced reservation cap.
    // A provider exceeding its reservation blocks further paid work.
    dayOvershootUsd: 0,
    // Full turn-budget allocations, not a predicted count of successful songs.
    turnsPerDay: budget === null ? null : Math.floor(limits.dailyUsd / agent.maxTurnUsd),
    // Which of the DAY's two ceilings an ordinary day reaches first, and what
    // the count ceiling amounts to in dollars at the measured mean.
    perDay: 'perRequestReservation',
    estimatedChatDayConstraint: dayByTurnsUsd < limits.dailyUsd ? 'maxTurnsPerDay' : 'dailyUsd',
    dayByTurnsUsd,
    // Shared dollar admission bounds both entry points. This assumes the
    // configured prices and reserved token envelope are valid.
    worstCaseDayUsd: budget === null ? null : limits.dailyUsd,
    // And what ONE address can reach, which is the rate limiter's bound and
    // not this file's: the ceiling above is a FLEET bound.
    perIpPerDay: limits.perIpPerHour * 24,
  };
}

// ── rate limiting ────────────────────────────────────────────────────────────
//
// Windows and clientIp are shared with /mcp. Address buckets remain local to
// this process; paid model calls on both surfaces share the durable ledger.

// ── envelope signing ─────────────────────────────────────────────────────────
//
// Use the configured secret or persisted runtime key. A damaged configured key
// disables paid chat instead of silently invalidating recoverable receipts.
let SECRET, secretError;
try {
  SECRET = loadChatSecret();
} catch (err) {
  secretError = err;
}

// THE STOP IN A VISITOR'S WORDS (the owner's ruling of 29 Nov 2026: the run
// still stops, and the message says in plain English what happened, that the
// lines are safe, how to get them and how to start the check again). The
// codec's sentence is written for a caller that holds a state or a checkpoint
// and calls tools; the website's reader does neither. Theirs names what is on
// the page: the lines the conversation prints with the message, the Copy
// lyrics button beside them and a new conversation. It says "the
// conversation", not "below": the Lyrics page prints the sentence a second
// time in its writer card, cut at 300 characters, apart from the conversation
// that holds the lines and the button. `shown` mirrors the page (src/app.js,
// _chatRenderReply): the text it prints under the message, or none.
const STOP_WITH_LINES =
  "The lyric engine changed since this conversation's last reply, so the conversation cannot continue. Your lines are safe: the conversation shows them with this message. To check them again, use the Copy lyrics button there, start a new conversation, and paste the lines in.";
const STOP_NO_LINES =
  "The lyric engine changed since this conversation's last reply, so the conversation cannot continue. This conversation has no saved lines, so there is nothing to copy over. Start a new conversation and ask again.";
function engineChangedStop(artifact) {
  const shown =
    typeof artifact?.text === 'string' && artifact.text
      ? artifact.text
      : Array.isArray(artifact?.final_draft)
        ? artifact.final_draft.join('\n')
        : '';
  return shown.trim() ? STOP_WITH_LINES : STOP_NO_LINES;
}

function sign(payload) {
  return crypto.createHmac('sha256', SECRET).update(JSON.stringify(payload)).digest('hex');
}

function verify(payload, signature) {
  if (typeof signature !== 'string' || !/^[a-f0-9]{64}$/.test(signature)) return false;
  const expected = sign(payload);
  // Constant-time: a length-checked compare that returns early leaks the prefix.
  return crypto.timingSafeEqual(Buffer.from(expected, 'hex'), Buffer.from(signature, 'hex'));
}

/**
 * @param {object} opts
 * @param {Function} opts.buildServer  the real MCP server factory (mcp/tools.js)
 * @param {Function} opts.Client       MCP SDK client class
 * @param {Function} opts.InMemoryTransport MCP SDK in-memory transport
 */
export async function createChatRouter({
  buildServer,
  Client,
  InMemoryTransport,
  apiKey = process.env.GEMINI_API_KEY,
  model = process.env.GEMINI_MODEL || DEFAULT_MODEL,
  limits = CHAT_LIMITS,
  turnLimits = LIMITS,
}) {
  const router = express.Router();
  if (secretError) {
    router.readiness = () => ({
      ready: false,
      reason: 'Conversation signing is unavailable.',
      capabilities: { chat: false, lyrics: false },
    });
    router.post('/chat', (_req, res) =>
      res.status(503).json({ error: 'The persisted conversation signing key is unavailable.' })
    );
    router.get('/chat/status', (_req, res) =>
      res
        .status(503)
        .json({ ok: false, enabled: false, reason: 'Conversation signing is unavailable.' })
    );
    return router;
  }
  // THE KITCHEN'S WRITER MODEL (M-254). The line writer is pinned apart from
  // the chat's own model where the service is configured — render.yaml and
  // production-config.json set LYRIC_PROPOSER_MODEL to a different model than
  // GEMINI_MODEL, and render.yaml's comment records why. Only when nothing
  // pins it does the writer fall back to the chat's model, handed to the
  // harness processes through their env so mcp/gemini_proposer.py asks the
  // model this process runs. Set before any harness worker spawns (they
  // spawn lazily on the first lyric call).
  if (!process.env.LYRIC_PROPOSER_MODEL) process.env.LYRIC_PROPOSER_MODEL = model;
  // The writer a request runs when it picks none (the model picker, below).
  const writerModel = process.env.LYRIC_PROPOSER_MODEL;

  if (!apiKey) {
    router.readiness = () => ({
      ready: false,
      reason: 'no-key',
      capabilities: { chat: false, lyrics: false },
    });
    // A chat bar that 500s on every message is worse than one that says it is
    // off. This is the deploy-without-a-key case, and it should be legible.
    router.post('/chat', (_req, res) =>
      res.status(503).json({ error: 'The chat bar is not configured on this deployment.' })
    );
    router.get('/chat/status', (_req, res) =>
      res.json({ ok: false, enabled: false, reason: 'no-key' })
    );
    return router;
  }

  // One schema-validating in-memory client serves requests. Execution context
  // carries each caller's deadline, cancellation and paid operation separately;
  // lyric continuation uses its opaque run capability, never a shared seed.
  //
  // Tools are executed THROUGH the MCP client rather than by calling engine.js:
  // that is the path the zod schemas validate, and schemas.js is explicit that
  // reaching the engine another way inherits none of it and degrades silently
  // instead of throwing.
  //
  // This is the one server built with the kitchen on: Gemini is writing the
  // whole song here, so the service's writer may answer its revise questions.
  // Every outside surface builds without it (see buildServer in tools.js).
  const server = buildServer({ kitchen: true });
  const [clientSide, serverSide] = InMemoryTransport.createLinkedPair();
  const client = new Client({ name: 'codex-musica-chat', version: '1.0.0' }, { capabilities: {} });
  await Promise.all([server.connect(serverSide), client.connect(clientSide)]);
  const surface = await buildSurface(client);
  // The SDK's default request timeout is 60s and the lyric verbs' own
  // descriptions advertise more — lyric_revise says "expect ~60-120s per
  // call", and the FIRST call on a cold Starter instance also pays the
  // worker spawn and the lexicon load. Under the default, the first heavy
  // call of a conversation threw McpError(timeout) and 502'd the whole
  // turn: the flash battery's finding #1, reproduced 4/4 at 79s per death.
  // The value is the ONE shared tool budget (mcp/budget.js, M-165): this
  // clock and the subprocess kill under it used to be two spellings, and
  // the lower one killed calls the higher one was still waiting for —
  // round 8's eight consecutive lyric_revise exit -1 in a single turn.
  const TOOL_TIMEOUT_MS = TOOL_BUDGET_MS;
  const callTool = (name, args, options = {}) => {
    const remainingMs = Math.min(TOOL_TIMEOUT_MS, options.remainingMs ?? TOOL_TIMEOUT_MS);
    const context = {
      ...requestContext(),
      signal: options.signal,
      task: options.task ?? requestContext()?.task,
      budget: options.budget ?? requestContext()?.budget,
      deadlineAt: performance.now() + remainingMs,
      deadlineMs: Date.now() + remainingMs,
    };
    // Cancellation reaches the worker through context. Keep the SDK reader
    // alive for the bounded checkpoint cleanup, otherwise its immediate abort
    // would discard the worker's final accounting and accepted draft.
    return withExecutionContext(context, () =>
      client.callTool({ name, arguments: args }, undefined, {
        timeout: Math.max(1, remainingMs + (turnLimits.cancelGraceMs ?? 1_000)),
      })
    );
  };

  const windows = new Windows();
  // The daily counters, behind a store that persists them when the deployment
  // has somewhere to put them (CHAT_SPEND_FILE + a mounted disk) and reports
  // honestly when it does not. Today it does not — see spend_store.js.
  const spendStore = createSpendStore(process.env);
  const spend = spendStore.load();
  let inFlight = 0;

  // Can this model be metered at all? Resolved ONCE, at construction, so the
  // answer is visible in the boot log rather than discovered per request.
  //
  // If it cannot, /chat refuses to serve. That is the deliberate choice: the
  // endpoint spends money on someone else's key, and a cap that cannot count is
  // not a cap. Running anyway is what turned CHAT_DAILY_USD into decoration the
  // moment GEMINI_MODEL named anything the pricing table had not heard of —
  // which is precisely what an operator does when a model is retired.
  //
  // The escape hatch is CHAT_PRICE_INPUT_PER_1M / CHAT_PRICE_OUTPUT_PER_1M:
  // state the rates and the service runs. Explicit, and it leaves a record of
  // what the operator believed the price was.
  const price = priceFor(model);
  if (!price) {
    console.error(
      `[chat] DISABLED — no price known for "${model}". The daily cap cannot be enforced ` +
        `without one, so /chat will refuse rather than spend unmetered. Add it to PRICING in ` +
        `gemini_agent.js, or set CHAT_PRICE_INPUT_PER_1M and CHAT_PRICE_OUTPUT_PER_1M.`
    );
  }

  const today = () => new Date().toISOString().slice(0, 10);
  const rollDay = () => spendStore.rollDay(today());
  // When this process's counter last started from zero. With a durable store
  // that is the last UTC rollover; without one it is boot, which is the whole
  // point of reporting it.
  const countingSince = new Date().toISOString();

  if (!paidLedger.snapshot().durable) {
    console.error(
      '[chat] the daily spend counter is IN-MEMORY: it resets on every restart and deploy, ' +
        `so CHAT_DAILY_USD ($${limits.dailyUsd}) bounds an uptime period rather than a UTC day. ` +
        'Set MODEL_SPEND_FILE or LYRIC_RUNTIME_DIR on a mounted disk to make it durable.'
    );
  }

  router.readiness = () => {
    const blocked = paidLedger.snapshot().blocked;
    const assets = runtimeAssets();
    const reason =
      assets.releaseRequired && !assets.ok
        ? 'Release lexical assets failed validation; operator repair is required.'
        : spendStore.healthy === false
          ? 'Turn accounting persistence is unavailable.'
          : blocked
            ? 'Paid accounting persistence is unavailable; operator repair is required.'
            : !price
              ? 'The configured model has no declared price.'
              : null;
    return { ready: !reason, reason, capabilities: { chat: !reason, lyrics: !reason } };
  };
  router.recoverCheckpoint = (record) => {
    const base = record?.checkpoint;
    const progress = record?.progress;
    if (!base?.sig || !Array.isArray(base.history)) return null;
    const envelope = { history: base.history, workspace: base.workspace ?? null };
    if (base.lyric != null) envelope.lyric = base.lyric;
    if (base.task != null) envelope.task = base.task;
    if (!verify(envelope, base.sig)) return null;
    if (envelope.lyric || envelope.task?.domain === 'lyrics') {
      if (envelope.task?.version !== CONNECTOR_CONTRACT_VERSION) return null;
      try {
        assertContinuationSemantics(envelope.task?.connector_semantic_identity);
      } catch {
        return null;
      }
    }
    if (!progress) return { ...envelope, sig: base.sig };
    if (
      envelope.task?.domain !== 'lyrics' ||
      progress.version !== 1 ||
      !Array.isArray(progress.input_draft) ||
      !Array.isArray(progress.accepted_lines) ||
      !progress.answered ||
      !progress.connector_declarations
    )
      return null;
    // A legacy journal can include the planner's default form on a pasted edit
    // (BB8's RD1). Restore only the declarations that pasted revision accepts.
    // Its catalog selection can supply the entire rhyme mandate itself.
    const decl =
      typeof progress.connector_declarations.seed === 'number'
        ? progress.connector_declarations
        : Object.fromEntries(
            Object.entries(progress.connector_declarations).filter(
              ([k]) =>
                !PLAN_FIELDS.includes(k) ||
                ['seed', 'relation', 'group_types', ...CATALOG_FIELDS].includes(k)
            )
          );
    const key = runKeyOf(decl);
    if (!key) return null;
    const uncertain = !!(
      record.uncertain_proposal ||
      progress.uncertain_proposal ||
      progress.status === 'proposing' ||
      record.proposer_usage?.in_flight
    );
    const cp = { ...progress, ...(uncertain ? { uncertain_proposal: true } : {}) };
    // THE RUN GOES ON (Jony's C1 crash test). The signed base envelope names
    // the run (its lyric.run_id, written on the run's previous turn), the
    // progress is that run's newer work, and the ledger knows how far it got.
    // Rebuilt without them, the recovered call opened a new anonymous run at
    // revision 1. Carried here, it continues the same run at the ledger's
    // revision, and the base envelope's older revision stays refused as
    // stale. A finished run, or one the ledger does not know, is not carried.
    const runId = typeof base.lyric?.run_id === 'string' ? base.lyric.run_id : null;
    let mark = null;
    try {
      mark = runId ? RUNS.mark(runId) : null;
    } catch {
      mark = null;
    }
    const runFields = mark && !mark.finished ? { run_id: runId, run_revision: mark.revision } : {};
    const capacityStop = cp.new_run_required || cp.status === 'journal_capacity';
    let wire;
    try {
      // Never wrap an earlier worker journal in a current semantic envelope.
      assertContinuationSemantics(cp.connector_semantic_identity);
      wire = decl.writer === 'interview' ? encodeInterviewWire(cp) : encodeState(cp);
    } catch {
      return null;
    }
    // The wire a resumable envelope carries is built here from this server's
    // own stored progress record (under a signed base envelope): it is
    // recorded as one this server returned, for the run the record names.
    if (!uncertain && !capacityStop) vouchResumeWire(progress, wire);
    envelope.lyric = {
      key,
      seed: decl.seed ?? null,
      decl,
      resumable: !uncertain && !capacityStop,
      uncertain_proposal: uncertain,
      ...(decl.writer === 'interview' ? { state: wire } : { checkpoint: wire }),
      ...(capacityStop ? { new_run_required: true, status: 'journal_capacity' } : {}),
      draft: cp.input_draft,
      replay_draft: cp.input_draft,
      final_draft: cp.accepted_lines,
      ...runFields,
    };
    envelope.task = {
      ...envelope.task,
      phase: envelope.task.phase === 'edit' ? 'edit' : 'create',
      progress: 'revise',
      artifact: {
        text: null,
        final_draft: cp.accepted_lines,
        certified: false,
        status: capacityStop
          ? 'journal_capacity'
          : uncertain
            ? 'uncertain_proposal'
            : 'interrupted',
        draft_fp: null,
      },
    };
    // The HTTP verifier rebuilds these fields in this order. Recovery may
    // have added lyric after task; signing that insertion order invalidates
    // our own continuation. Keep existing signed envelopes compatible.
    const recovered = {
      history: envelope.history,
      workspace: envelope.workspace,
      lyric: envelope.lyric,
      task: envelope.task,
    };
    // ~~4 MiB~~ -> 9 MiB 2026-10-04, x2.25 with STATE_DECODED_BYTES.
    if (jsonBytes(recovered) > 9 * 1024 * 1024) return null;
    return { ...recovered, sig: sign(recovered) };
  };
  router.get('/chat/status', (_req, res) => {
    const readiness = router.readiness();
    if (!readiness.ready) return res.status(503).json({ ok: false, enabled: false, ...readiness });
    rollDay();
    res.json({
      ok: true,
      model,
      // Published list price, so the page can be honest about what it is
      // spending rather than describing itself as free and hoping.
      pricePer1M: price || null,
      // The model picker: the writer a request runs when it picks none, and
      // every model a request may pick for either, with its price.
      writerModel,
      models: PICKER_MODELS.map((id) => ({ id, pricePer1M: PRICING[id] })),
      // Say so out loud. A chat bar that is off because its price is unknown
      // should not look identical to one that is merely quiet.
      enabled: !!price,
      spentUsdToday: Number(paidLedger.snapshot().usd.toFixed(4)),
      reservedUsd: paidLedger.snapshot().reservedUsd,
      unknownUsd: paidLedger.snapshot().unknownUsd,
      accountingBlocked: paidLedger.snapshot().blocked,
      dailyCapUsd: limits.dailyUsd,
      turnsToday: spend.turns,
      dailyCapTurns: limits.maxTurnsPerDay,
      // Which ceiling actually binds, and what the turn cap costs the day.
      ceilings: chatCeilings(limits, LIMITS, model),
      // WHAT THE TWO NUMBERS ABOVE ACTUALLY COVER.
      //
      // `spentUsdToday` reads as the day's total, and with no spend file it is
      // only this process's share of it: render.yaml sets autoDeploy, so every
      // push restarts the service and the counter starts again from zero while
      // the date has not changed. The cap was "$2 per uptime period" described
      // as "$2 per UTC day" (audit F128).
      //
      // Rather than leave the reader to infer that, say it. `capDurable` is
      // false when the counter cannot survive a restart, and `countingSince`
      // gives the instant it last started from zero — so a status response
      // taken minutes after a deploy is self-evidently a partial total rather
      // than a reassuring one.
      capDurable: paidLedger.snapshot().durable,
      countingSince,
      tools: surface.declarations.length,
      maxTurns: limits.maxTurns,
      taskDomains: ['recipe', 'lyrics'],
      durableContinuations: true,
      // What a page may send and read beyond the message: a structured lyric
      // context (version 1) on a new lyrics task, and a compact progress view
      // of a job receipt (GET /chat/jobs/:id?view=progress).
      lyricContextVersion: 1,
      progressView: true,
    });
  });

  router.post('/chat', async (req, res) => {
    const readiness = router.readiness();
    if (!readiness.ready)
      return res.status(503).json({ error: readiness.reason, code: 'CHAT_NOT_READY' });
    if (spendStore.healthy === false)
      return res.status(503).json({ error: 'Turn accounting persistence is unavailable.' });
    rollDay();
    // Before anything else, including the rate limiters: an unmeterable model
    // means no request is safe to make, so there is nothing to rate-limit.
    if (!price) {
      return res.status(503).json({
        error: 'The chat bar is off: this deployment has no price configured for its model.',
      });
    }
    const now = Date.now();
    const ip = clientIp(req);

    const minute = windows.hit(ip, 60_000, limits.perIpPerMinute, now);
    if (!minute.ok) {
      res.set('Retry-After', String(Math.ceil(minute.retryAfter / 1000)));
      return res.status(429).json({
        error: `That is a lot of recipes at once — try again in ${Math.ceil(minute.retryAfter / 1000)}s.`,
      });
    }
    const hour = windows.hit(ip, 3_600_000, limits.perIpPerHour, now);
    if (!hour.ok) {
      res.set('Retry-After', String(Math.ceil(hour.retryAfter / 1000)));
      return res
        .status(429)
        .json({ error: 'Hourly limit reached for this address. Back shortly.' });
    }
    const paidStatus = paidLedger.snapshot();
    if (paidStatus.blocked)
      return res.status(503).json({
        error: 'Paid accounting is unavailable; operator repair is required.',
        code: 'ACCOUNTING_UNAVAILABLE',
      });
    if (paidStatus.usd + paidStatus.reservedUsd >= limits.dailyUsd) {
      return res
        .status(503)
        .json({ error: "The chat bar has hit today's budget. It resets at midnight UTC." });
    }
    // The turn ceiling, which does not consult the pricing table. Same answer to
    // the user; the point is that it still fires when the dollar arithmetic
    // cannot.
    if (spend.turns >= limits.maxTurnsPerDay) {
      return res
        .status(503)
        .json({ error: "The chat bar has hit today's limit. It resets at midnight UTC." });
    }
    if (inFlight >= limits.concurrency) {
      return res
        .status(503)
        .json({ error: 'Busy — a couple of recipes are already cooking. Try again in a moment.' });
    }

    let input = req.body || {};
    let storedContinuation = false;
    if (input.continuation_id != null) {
      if (!input.request_id)
        return res.status(400).json({ error: 'A continuation_id requires a fresh request_id.' });
      if (['history', 'workspace', 'lyric', 'sig', 'task'].some((k) => input[k] !== undefined))
        return res
          .status(400)
          .json({ error: 'Send continuation_id or a signed envelope, not both.' });
      try {
        if (!req.chatRecovery) throw new Error('Durable continuation lookup is unavailable.');
        const prior = req.chatRecovery.resolve(input.continuation_id);
        input = { ...prior, message: input.message };
        storedContinuation = true;
      } catch (error) {
        return res.status(error.status || 503).json({
          error: error.message,
          code: error.code ?? null,
          successor_id: error.successor_id ?? null,
        });
      }
    }
    const { message, history, workspace, lyric, sig, task } = input;
    if (typeof message !== 'string' || !message.trim()) {
      return res.status(400).json({ error: 'Say something first.' });
    }
    // A lyric context belongs to the task it starts: a continuation keeps the
    // context it was signed with, so one sent beside an envelope is refused
    // rather than silently merged or dropped.
    let context = null;
    if (req.body?.lyric_context != null) {
      if (storedContinuation || sig !== undefined)
        return res.status(400).json({
          error:
            'lyric_context starts a new lyrics task; a continuation keeps the context it began with.',
          code: 'LYRIC_CONTEXT',
        });
      try {
        context = lyricContext(req.body.lyric_context);
      } catch (error) {
        return res.status(error.status || 400).json({ error: error.message, code: error.code });
      }
    }
    if (message.length > limits.maxMessageChars) {
      return res.status(400).json({ error: `Keep it under ${limits.maxMessageChars} characters.` });
    }
    // THE MODEL PICKER (owner ruling 2026-11-20). A request may name the chat
    // model (`model`) and the lyric writer's model (`writer_model`), each one
    // of PICKER_MODELS. A field left out runs the deployment's own model. It
    // is read off this request, never off a stored continuation, so every
    // request says what it runs. Anything else is refused and never sent.
    const picks = { model, writer_model: writerModel };
    for (const field of Object.keys(picks)) {
      const value = req.body?.[field];
      if (value == null) continue;
      if (!pickableModel(value))
        return res.status(400).json({
          error: `${field} must be one of: ${PICKER_MODELS.join(', ')}.`,
          code: 'UNKNOWN_MODEL',
          models: PICKER_MODELS,
        });
      picks[field] = value;
    }

    // An envelope is either absent (a new conversation) or signed by us.
    let priorHistory = [];
    let priorWorkspace = null;
    let priorLyric = null;
    let priorTask = null;
    if (history !== undefined || workspace !== undefined || sig !== undefined) {
      const envelope = { history: history || [], workspace: workspace ?? null };
      // `lyric` (the carried revise state) joins the envelope ONLY when it is
      // actually carried, on both the sign side and this rebuild side — so an
      // envelope from before the field existed, or from a conversation that
      // never ran the revise loop, keeps its old shape and its old signature.
      if (lyric != null) envelope.lyric = lyric;
      if (task != null) envelope.task = task;
      if (!verify(envelope, sig)) {
        return res
          .status(400)
          .json({ error: 'That conversation could not be verified — start a new one.' });
      }
      if (!storedContinuation && jsonBytes(envelope) > limits.maxHistoryBytes) {
        return res
          .status(413)
          .json({ error: 'This conversation has grown too long — start a new one.' });
      }
      priorHistory = envelope.history;
      priorWorkspace = envelope.workspace;
      priorLyric = envelope.lyric ?? null;
      priorTask = envelope.task ?? null;
      if (
        (priorLyric || priorTask?.domain === 'lyrics') &&
        priorTask?.version !== CONNECTOR_CONTRACT_VERSION
      ) {
        // A song the conversation had finished is not finished in a
        // conversation that cannot go on: marked as the engine-changed stop
        // below marks it.
        const artifact = {
          ...(priorTask?.artifact ?? {
            final_draft: priorLyric?.final_draft ?? priorLyric?.draft ?? null,
          }),
          certified: false,
          status: 'contract_changed',
        };
        return res.status(409).json({
          code: 'LYRIC_CONTRACT_CHANGED',
          error: engineChangedStop(artifact),
          artifact,
        });
      }
      if (priorLyric || priorTask?.domain === 'lyrics') {
        try {
          assertContinuationSemantics(priorTask?.connector_semantic_identity);
        } catch (error) {
          const artifact = {
            ...(priorTask?.artifact ?? {
              final_draft: priorLyric?.final_draft ?? priorLyric?.draft ?? null,
            }),
            certified: false,
            status: 'contract_changed',
          };
          return res.status(409).json({
            code: error.code,
            error: engineChangedStop(artifact),
            artifact,
          });
        }
      }
      const userTurns =
        priorTask?.turns ??
        priorHistory.filter(
          (c) => c.role === 'user' && (c.parts || []).some((p) => typeof p.text === 'string')
        ).length;
      if (userTurns >= limits.maxTurns) {
        return res.status(429).json({
          error: `That is ${limits.maxTurns} messages — start a new conversation to keep going.`,
        });
      }
    }

    if (!priorTask) {
      let domain;
      try {
        domain = taskDomain(task ?? (priorLyric ? 'lyrics' : 'recipe'));
      } catch (error) {
        return res.status(400).json({ error: error.message });
      }
      const phases = domain === 'lyrics' ? ['create', 'edit'] : ['create', 'browse'];
      if (task?.phase !== undefined && !phases.includes(task.phase))
        return res
          .status(400)
          .json({ error: `The ${domain} task phase must be ${phases.join(' or ')}.` });
      if (context && domain !== 'lyrics')
        return res
          .status(400)
          .json({ error: 'lyric_context belongs to a lyrics task.', code: 'LYRIC_CONTEXT' });
      priorTask = {
        version: CONNECTOR_CONTRACT_VERSION,
        domain,
        ...(domain === 'lyrics'
          ? { connector_semantic_identity: continuationSemanticIdentity() }
          : {}),
        ...(context ? { lyric_context: context } : {}),
        format: 'rich',
        maxChars: 1000,
        phase: task?.phase ?? 'create',
        requiresCustomization: domain === 'recipe' && task?.phase !== 'browse',
        brief:
          priorHistory
            .find((c) => c.role === 'user' && c.parts?.some((p) => typeof p.text === 'string'))
            ?.parts?.find((p) => typeof p.text === 'string')?.text ?? message,
        plan: null,
        completedSteps: [],
        turns: priorHistory.filter(
          (c) => c.role === 'user' && c.parts?.some((p) => typeof p.text === 'string')
        ).length,
      };
    }
    if (req.chatJob && !req.chatJob.begin()) return;
    inFlight++;
    const controller = new AbortController();
    const disconnect = () => {
      if (!res.writableFinished)
        controller.abort(Object.assign(new Error('Client disconnected'), { code: 'CANCELLED' }));
    };
    req.once('aborted', disconnect);
    res.once('close', disconnect);
    let budget;
    const checkpoint = (progress) => {
      const envelope = { history: progress.history, workspace: progress.workspace };
      if (progress.lyric != null) envelope.lyric = progress.lyric;
      envelope.task = progress.task ?? priorTask;
      req.chatJob?.checkpoint({ ...progress, ...envelope, sig: sign(envelope) });
    };
    try {
      budget =
        requestContext()?.budget ??
        createOperationBudget({ maxUsd: turnLimits.maxTurnUsd, dailyUsd: limits.dailyUsd });
      checkpoint({
        history: priorHistory,
        workspace: priorWorkspace,
        lyric: priorLyric,
        task: priorTask,
      });
      const run = await withExecutionContext(
        {
          ...requestContext(),
          signal: controller.signal,
          budget,
          task: priorTask,
          // Reaches the Python writer as LYRIC_PROPOSER_MODEL for this
          // request only (python_bridge.js requestEnv).
          proposerModel: picks.writer_model,
        },
        () =>
          runTurn({
            apiKey,
            model: picks.model,
            surface,
            callTool,
            history: priorHistory,
            workspace: priorWorkspace,
            lyric: priorLyric,
            task: priorTask,
            userText: message,
            limits: turnLimits,
            signal: controller.signal,
            budget,
            onCheckpoint: checkpoint,
            // One retry, and ONLY on a transient 5xx. Previously this was
            // `retries: 0`, which meant a single blip from Google — a 500 on one hop
            // of a nine-hop conversation — threw away the whole turn and showed the
            // user "The engine could not answer that one", with everything they had
            // built still intact but unreachable. The backoff for a 5xx is about a
            // second, so the retry is invisible.
            //
            // 429 is deliberately NOT in this list. Its retry hint is routinely tens
            // of seconds, and a chat bar that silently stalls for 38 seconds reads as
            // broken; "busy, try again" is the better answer to a quota wall.
            // WHAT IT GETS INSTEAD (2026-09-02, M-168): the BOUNDED budget —
            // at most two retries, 2 s then 4 s or the hint when it fits, never
            // more than eight seconds in all — because round 10 died on a hard
            // 429 that a single refill slot of the 15-a-minute limiter would have
            // cleared. A hint past the budget is refused at once, and the
            // retries it did spend are on `usage.retries`.
            // THREE, SINCE M-232 (round 18): every 502 of rounds 17 and 18 was a
            // Gemini 503 "high demand"; one retry a second later lost to the same
            // spike. Fallback waits are 1 s / 2 s / 4 s; provider hints are
            // clamped to 32 s and every wait shares the turn deadline. A longer spike ends the turn
            // with its calls kept (runTurn's partial return) rather than thrown.
            retries: 3,
            retryStatuses: RETRY_TRANSIENT,
            rateLimit: RATE_LIMIT_RETRY,
          })
      );
      budget.close();
      run.accounted_cost = budget.snapshot().usd;
      run.usage_unknown = budget.snapshot().unknownUsd > 0;
      // The shared paid-call ledger settles outer model and kitchen calls at
      // their actual boundaries. This legacy store counts turns only; adding
      // run.cost again would charge every completed call twice.
      spend.turns += 1;
      // Persist immediately after accounting, not at the end of the response:
      // the money is already spent by this point, and a crash between here and
      // the reply would otherwise lose the record of it. A no-op when the
      // deployment has no spend file.
      spendStore.save();

      const envelope = { history: run.history, workspace: run.workspace };
      if (run.lyric != null) envelope.lyric = run.lyric;
      envelope.task = run.task;
      // A recipe the SERVER finished the turn with (a limit ended it, or the
      // model answered in text first — `stopped_detail.finish`) is delivered
      // even when it is the uncustomized starting recipe: the stop note says
      // exactly that, and an empty hand is the one answer this surface never
      // gives when a recipe can be made.
      const lastRecipe =
        run.task?.requiresCustomization &&
        !run.task?.customized &&
        run.stoppedDetail?.finish?.by !== 'server'
          ? null
          : [...run.calls].reverse().find((c) => c.recipe && !c.isError);
      res.json({
        reply: run.reply,
        // The models this request ran (the picker's choice or the default).
        model: picks.model,
        writer_model: picks.writer_model,
        completion: run.completion ?? null,
        assessment: run.assessment ?? null,
        artifact: run.artifact ?? null,
        // WHAT THE TURN COST AND HOW MANY HOPS IT TOOK (2026-09-01, triage
        // finding C11): the battery and the page can record $/turn and
        // hops/turn off the response instead of inferring them from the log,
        // which is the measurement the CHAT_MAX_TURN_USD ruling waits on.
        cost: run.cost,
        accounted_cost: run.accounted_cost,
        usage_unknown: run.usage_unknown,
        accounting: budget.snapshot(),
        usage: run.usage,
        // The recipe string is returned SEPARATELY as well as inside the reply.
        // The connector instructions ask the model to reproduce it verbatim, and
        // "asked to" is not "did" — the page renders this copy, so a recipe the
        // model paraphrased is still shown exactly.
        recipe: lastRecipe?.recipe || null,
        cards: lastRecipe?.cards || null,
        // exit_code and banned_pairs ride along for the lyric verbs (null for
        // the recipe tools) so the page's tool chips can show the verdict the
        // model may not relay. A banned pair is a FLAG on every writing path
        // (`WRITING_BAN_CODES` in quality/revise.py) and stops a song as any
        // flag does, and a count only the model ever saw protects nobody.
        // The loop record and the answer count join them for the same reason
        // one layer out (M-169): the flash battery records this array verbatim
        // and it IS the project's record of a production run, so a field
        // dropped here is a question no later analysis can ask. Null means the
        // call never reached a stop condition (or is not a lyric verb) — never
        // that the loop spent zero rounds.
        tools: run.calls.map((c) => ({
          name: c.name,
          // M-232: the seed the call named, so a parked or suspended run can
          // be reproduced from the row (round 18's rows could not say).
          seed: typeof c.args?.seed === 'number' ? c.args.seed : null,
          error: c.isError ? c.error : null,
          not_run: c.not_run === true,
          exit_code: c.exit_code ?? null,
          status: c.status ?? null,
          certified: c.certified ?? null,
          coverage: c.coverage ?? null,
          banned_pairs: c.banned_pairs ?? null,
          loop_stop_reason: c.loop_stop_reason ?? null,
          loop_rounds: c.loop_rounds ?? null,
          loop_unresolved: c.loop_unresolved ?? null,
          loop_whole_flag_codes: c.loop_whole_flag_codes ?? null,
          answers_on_record: c.answers_on_record ?? null,
          // The harness's own REFUSED headline on an exit 2 (M-168's swerve:
          // round 10 banked three exit-2 calls with no reason on record).
          refusal: c.refusal ?? null,
          // The sweep's own record (P3 F1/F3), copied by name.
          meaning: c.meaning ?? null,
          measurement_status: c.measurement_status ?? null,
          sweep_outcome: c.sweep_outcome ?? null,
          swept: c.swept ?? null,
          planned: c.planned ?? null,
          planner_refused: c.planner_refused ?? null,
          accepted_count: c.accepted_count ?? null,
          accepted_shown: c.accepted_shown ?? null,
          window: c.window ?? null,
          window_meaning: c.window_meaning ?? null,
          held_by: c.held_by ?? null,
          planner_refusals: c.planner_refusals ?? null,
          // THE M-216 FIELDS, AND THIS PROJECTION WAS THE SECOND SPELLING
          // THAT DROPPED THEM (M-219, round 11): `loopFields` put path, ms
          // and the run record on every call, this map re-spelled the row
          // by hand and never learned them, and round 11's rows could not
          // say whether the new deploy answered warm. Copied by name so a
          // field added to loopFields is a field added HERE, in one edit.
          path: c.path ?? null,
          ms: c.ms ?? null,
          // M-279: the named tool budget and the work a killed call retained,
          // copied by name as the M-216 fields are.
          tool_deadline: c.tool_deadline ?? null,
          retained: c.retained ?? null,
          memo_state: c.memo_state ?? null,
          memo_hit: c.memo_hit ?? null,
          memo_asked: c.memo_asked ?? null,
          stale_answers: c.stale_answers ?? null,
          plan_lines: c.plan_lines ?? null,
          // M-221: the draft came from the carried record, not the model.
          draft_carried: c.draft_carried ?? false,
          // M-229: the run's declarations were re-applied; the call was refused
          // by the connector for wandering off a suspended run.
          declarations_carried: c.declarations_carried ?? false,
          refused_by_connector: c.refused_by_connector ?? false,
          // The recipe the server rendered or seeded to finish a turn a limit
          // ended (runTurn's `finishRecipe`) — not a call the model made.
          by_server: c.by_server === true,
          // M-235: the proposal record, copied by name as the M-216 fields are.
          asked: c.asked ?? null,
          folded: c.folded ?? null,
          verified_outcomes: c.verified_outcomes ?? null,
          verified_outcomes_error: c.verified_outcomes_error ?? null,
          verified_outcomes_draft_sha256: c.verified_outcomes_draft_sha256 ?? null,
          journal_id: c.journal_id ?? null,
          resume_proof: c.resume_proof ?? null,
          resume_proof_error: c.resume_proof_error ?? null,
          answer_sent: c.answer_sent ?? null,
          draft_fp: c.draft_fp ?? null,
          final_draft_sha256: c.final_draft_sha256 ?? null,
          run_revision: c.run_revision ?? null,
          song_at_stop: c.song_at_stop ?? null,
          // M-237: the run the tool remembered, copied by name.
          run_id: c.run_id ?? null,
          run_state_carried: c.run_state_carried ?? false,
          run_draft_carried: c.run_draft_carried ?? false,
          run_decl_carried: c.run_decl_carried ?? false,
          // M-254/M-255: the kitchen's bill, copied by name as the M-216
          // fields are. `writer` names who wrote the words; the proposer_*
          // fields are what the cook cost and how long the 429s held it.
          writer: c.writer ?? null,
          proposer_model: c.proposer_model ?? null,
          proposer_calls: c.proposer_calls ?? null,
          proposer_ms: c.proposer_ms ?? null,
          proposer_ms_max: c.proposer_ms_max ?? null,
          proposer_tokens_in: c.proposer_tokens_in ?? null,
          proposer_tokens_out: c.proposer_tokens_out ?? null,
          proposer_tokens_thoughts: c.proposer_tokens_thoughts ?? null,
          proposer_cost_usd: c.proposer_cost_usd ?? null,
          final_draft: c.final_draft ?? null,
          proposer_empty: c.proposer_empty ?? null,
          proposer_retries: c.proposer_retries ?? null,
          proposer_wait_s: c.proposer_wait_s ?? null,
          // The findings standing at a stop, and the report's two counts
          // (round 24 smoke run: a parked row could not say why).
          standing: c.standing ?? null,
          flags: c.flags ?? null,
          whole_flags: c.whole_flags ?? null,
          // The choices the lyrics page's Rhymes and Pronunciation tools offer.
          pairs: c.pairs ?? null,
          schema_instance_evidence: bindEvidenceContext(
            c.schema_instance_evidence,
            priorTask?.lyric_context
          ),
          pronunciation_options: c.pronunciation_options ?? null,
          ...(c.numbered_mandate ? { numbered_mandate: c.numbered_mandate } : {}),
          ...(Array.isArray(c.numbering_notices) ? { numbering_notices: c.numbering_notices } : {}),
        })),
        stopped: run.stopped,
        // WHY IT STOPPED, WITH THE NUMBERS (2026-09-02, triage C11).
        // `stoppedDetail` carries what the turn spent, the cap it hit and the
        // hops it took, so the battery banks the reason rather than the
        // label. Null on every turn that stopped for any other reason.
        stopped_detail: run.stoppedDetail ?? null,
        // WHAT EACH MALFORMED HOP CONTAINED (M-221): one entry per hop Gemini
        // ended on MALFORMED_FUNCTION_CALL, with the head of the call text it
        // could not parse — re-asked or not. Empty on a clean turn.
        malformed: run.malformed ?? [],
        ...envelope,
        sig: sign(envelope),
      });
    } catch (err) {
      const status = err.status === 429 ? 429 : err.code === 'ACCOUNTING_UNAVAILABLE' ? 503 : 502;
      // THE HOPS BEFORE THE THROW WERE BILLED, SO THEY ARE CHARGED (M-197):
      // `runTurn` hands the partial usage out on the error; a turn that died
      // on hop 5 spent four hops of someone's key, and a counter that skips
      // them reads lower than the bill. An uncomputable partial cost charges
      // the turn's cap, the same safe direction the success path takes.
      budget?.close();
      const chargedUsd = budget?.snapshot().usd ?? 0;
      if (err?.usage?.requests > 0) {
        spend.turns += 1;
        spendStore.save();
      }
      // The upstream message can carry quota detail; the user gets the shape of
      // the problem, and the log gets the rest. A 429 that named a wait past
      // RATE_LIMIT_RETRY's budget hands that wait to the client as the
      // standard header, so a driver can pace on the number instead of a guess.
      if (status === 429 && Number.isFinite(err.retryAfterMs) && err.retryAfterMs > 0) {
        res.set('Retry-After', String(Math.ceil(err.retryAfterMs / 1000)));
      }
      console.error('[chat] ', err.message);
      // WHAT DIED, ON THE BODY (M-231, round 17): four 502s in a row carried
      // only the sentence above, and the one line that said WHY went to a
      // service log nobody driving the battery can read. The upstream's own
      // status and message ride out with the shape, head-truncated, beside
      // the calls the turn had already made — a 400 is not a 503, and a
      // driver that cannot tell them apart retries both for thirteen minutes.
      const calls = Array.isArray(err && err.calls) ? err.calls : [];
      res.status(status).json({
        error:
          status === 429
            ? 'The engine is over its rate limit. Retry after the indicated wait.'
            : 'The engine could not answer that one. Try rephrasing?',
        detail: String((err && err.message) || err).slice(0, 400),
        upstream_status: Number.isFinite(err && err.status) ? err.status : null,
        hopsBeforeFailure: err && err.usage ? err.usage.requests : 0,
        callsBeforeFailure: calls.map((c) => ({
          name: c.name,
          error: c.error ?? null,
          exit_code: typeof c.exit_code === 'number' ? c.exit_code : null,
        })),
        chargedUsd: Number(chargedUsd.toFixed(4)),
        ...(err.envelope ? { ...err.envelope, sig: sign(err.envelope) } : {}),
      });
    } finally {
      budget?.close();
      req.removeListener('aborted', disconnect);
      res.removeListener('close', disconnect);
      inFlight--;
    }
  });

  return router;
}
