// gemini_agent.js — one conversational turn of Gemini driving the real MCP tools.
//
// runTurn() takes the prior history/workspace and returns the updated envelope.
// The HTTP host durably stores signed continuation receipts and lyrics tools
// own private run state. This driver preserves that host-owned state across
// model calls; an extracted historical journal never counts as resumed work.
//
// The workspace rides in the ENVELOPE, never in the model's context: it goes
// browser → server → engine and back, and the model neither sees nor writes it.
// See WORKSPACE_PROPERTY in gemini_tools.js for why it cannot be a parameter.

import { performance } from 'node:perf_hooks';
import { createHash } from 'node:crypto';
import { instructionsForTask, completionTaskIdentity, lyricContextText } from './task_contract.js';
import {
  CATALOG_FIELDS,
  catalogCountPairs,
  workflowFor,
  creationRefusal,
  recordCreation,
  creationQualified,
  isRecoveryOnly,
  recoveryWire,
  withNextCall,
  withPlanLineage,
  withSweepNext,
  withSessionOutcome,
} from './lyric_workflow.js';
import { decodeState } from './state_codec.js';
import { catalogRunKey } from './run_store.js';
import { requestContext } from './execution_context.js';
import { toGeminiDeclarations, WORKSPACE_PROPERTY, STATE_PROPERTY } from './gemini_tools.js';
import { draftFromText, normalizeDraftLines, textRows, withoutEdgeMarks } from './lyric_text.js';
import { parkedChangeable, schemeGroups, declaredGroups, declaredReturns } from './parked_lines.js';
// test_parked_lines.mjs and older callers import it from here.
export { parkedChangeable };

export const API_BASE = 'https://generativelanguage.googleapis.com/v1beta';

// Published list price, USD per 1M tokens, so a run can report what it cost
// instead of how many tokens it moved. `thoughts` bills as output — that is the
// whole reason thinking is pinned off below.
//
// Every model here is also one the website chat's model picker offers
// (PICKER_MODELS below), so a model is listed only with a price read off
// Google's own page: https://ai.google.dev/gemini-api/docs/pricing, Standard
// paid tier, read 2026-11-20. Where the page gives a dated rise or a higher
// long-prompt tier, the entry holds the HIGHER price (owner ruling
// 2026-11-20): the caps then never undercount, and until a rise the spend
// they report is up to twice the bill. The lower price is in the comment.
export const PRICING = {
  'gemini-4-carbon': { input: 4.0, output: 20.0 }, // $2 / $10 through 2026-11-30
  'gemini-4-argon': { input: 4.0, output: 20.0 }, // $2 / $10 through 2026-11-30
  'gemini-4-neon': { input: 3.0, output: 15.0 },
  'gemini-4-hydrogen': { input: 1.5, output: 7.5 },
  'gemini-3.8-flash': { input: 1.5, output: 7.5 }, // $0.75 / $3.75 through 2026-12-31
  'gemini-3.6-flash': { input: 1.5, output: 7.5 }, // $0.75 / $3.75 through 2026-12-31
  'gemini-3.5-flash-lite': { input: 0.3, output: 2.5 },
  'gemini-3.1-flash-lite': { input: 0.25, output: 1.5 },
  'gemini-2.5-flash-lite': { input: 0.1, output: 0.4 },
  'gemini-3.1-pro-preview': { input: 4.0, output: 18.0 }, // $2 / $12 for prompts up to 200k tokens
  'gemini-3-flash-preview': { input: 0.5, output: 3.0 },
};

// The models a website visitor may pick, for the chat and for the lyric
// writer separately: exactly the priced ones, since the caps cannot meter a
// model with no price. A pick outside this list is refused, never sent.
export const PICKER_MODELS = Object.freeze(Object.keys(PRICING));
export function pickableModel(id) {
  return typeof id === 'string' && Object.hasOwn(PRICING, id);
}

export const DEFAULT_MODEL = 'gemini-3.1-flash-lite';
// KITCHEN COOKS (owner ruling 2026-09-06, M-254): who answers a revise
// question on THIS surface. Read at CALL time, not import time, so a test
// can drive both surfaces from one process; the mechanism is beside
// `declarationsFor`. `LYRIC_CHAT_WRITER=interview` restores the old surface
// for a measured comparison; anything else, including unset, cooks.
export function chatWriter() {
  return process.env.LYRIC_CHAT_WRITER === 'interview' ? 'interview' : 'kitchen';
}

// Thinking LOW, and it is the cheaper setting — which is the opposite of what
// the token price says, so it is worth writing down why.
//
// Thought tokens bill at the OUTPUT rate (6x input on 3.1 Flash-Lite), so
// `thinkingBudget: 0` looks strictly cheaper per hop and is. But a hop is not
// the unit that costs money here: a CONVERSATION is, and every hop re-sends the
// whole transcript, so one extra tool call costs far more than the few hundred
// thought tokens that would have avoided it. Thinking off recovers badly from a
// tool error — it re-emits the call that just failed — and each retry pays for
// the entire history again.
//
// Measured over the full 11-prompt probe suite, same code, same catalog:
//
//                        pass   mean cost   mean tokens   WORST prompt
//   thinkingBudget: 0    10/11   $0.01148     42,773      126,766 tok / $0.0330
//   thinkingLevel low     9/11   $0.00928     31,935       39,718 tok / $0.0122
//
// Low is 19% cheaper on the mean and 3.2x cheaper on the tail, took zero guessed
// ids across all eleven (off guessed three on the hardest one), and made fewer
// requests per conversation — which on a 15-requests-per-minute free tier is
// the number that decides how many people can use the chat bar at once. The
// tail is what blows a spend cap and triggers 429 storms, so it is weighted
// accordingly.
//
// Off wins one prompt (the deliberately awkward one) and loses another; neither
// setting passes both, so the pass column is a wash and the cost column is not.
// Re-measure with `--thinking=low` / default before changing this.
export const DEFAULT_THINKING = { thinkingLevel: 'low' };

// What a review with no declared pattern answers its lyric_check with.
const REVIEW_MANDATE_CONFLICT =
  'Both a rhyme scheme and rhyme groups are declared; lyric_check takes one or the other. Keep one to check. Recovery ran; report the conflicting declarations.';
const REVIEW_NO_MANDATE =
  'No rhyme groups or returns are declared; declare them to check. Recovery ran; report the missing declaration.';

// A turn has no limit on how many tools it calls. It ends when the model
// answers, or at the time and spending limits below.
export const LIMITS = {
  // One monotonic deadline covers model requests, response bodies, backoff,
  // queue wait and every tool in a model hop. Interrupted tools get one short
  // cleanup window to return their checkpoint; no further work is admitted.
  maxTurnMs: 2_400_000,
  cancelGraceMs: 1_000,
  maxOutputTokens: 2048,
  maxLyricOutputTokens: 32768,
  temperature: 0,
  // The owner raised the per-turn ceiling to $2.50 on 2026-09-02.
  // Every outer model and kitchen proposal now reserves its bounded cost
  // BEFORE dispatch against the remaining turn AND daily budgets. Returned
  // usage settles that reservation; unknown usage retains it conservatively.
  // Step limits and historical outer-model estimates do not include kitchen
  // proposal counts and are not a substitute for this shared admission gate.
  maxTurnUsd:
    Number.isFinite(Number(process.env.CHAT_MAX_TURN_USD)) &&
    Number(process.env.CHAT_MAX_TURN_USD) > 0
      ? Number(process.env.CHAT_MAX_TURN_USD)
      : 2.5,
  // STALE-BRIEF PRUNING (M-197's open half). Every hop re-sends the whole
  // transcript, and the transcript is mostly FOLDED LYRIC RESULTS the model
  // has already acted on: a lyric_revise brief is ~20 KB on the record (a
  // filler draft's is 117 KB), a lyric_grade verdict carries its full report
  // (~45 KB on the record, 182 KB measured on a filler draft), and a
  // lyric_plan brief is 21 KB (seed 16). The battery's rows grew ~40 KB a
  // turn and read 395 KB by turn 4, where the turn cap THEN IN FORCE ($0.10;
  // it is $2.50 since 2026-09-02) ended a turn after four hops (~100k tokens
  // x $0.25/M ~ $0.025 a hop). Those bytes are why pruning exists and they do
  // not move with the cap. See
  // pruneHistory below for the rule; `CHAT_PRUNE_FOLDED=0` disables it.
  pruneFolded: process.env.CHAT_PRUNE_FOLDED !== '0',
  // The newest N prior turns are never touched (the model's own last hop
  // of context, intact). One is enough because the pending question is
  // ALSO kept by the newest-per-tool rule wherever it sits.
  pruneKeepTurns: Number(process.env.CHAT_PRUNE_KEEP_TURNS) || 1,
  // A byte ceiling on the pruned transcript, newest kept. 200 KB is ~50k
  // tokens at the measured ~4 bytes/token, i.e. ~$0.0125 a hop, so a late
  // turn kept at least eight hops under the $0.10 cap instead of four, which
  // is the arithmetic that sized this ceiling; at the $2.50 cap in force now
  // this is a pure byte bound (a lyric turn's worst case is in
  // `turnBudget().surfaces.lyrics`). On
  // the record's shape stubbing alone lands well under it (~150 KB at
  // turn 9), so this only ever bites a pathological transcript.
  pruneMaxBytes: Number(process.env.CHAT_PRUNE_MAX_BYTES) || 200_000,
};

// A 429 ON THE CHAT PATH, RETRIED AT MOST TWICE AND NEVER LONGER THAN THIS
// (2026-09-02, `MISSING.md` M-168's untouched rung). The chat bar reported
// every 429 as "busy" on the argument that Google's retry hint is routinely
// tens of seconds; round 10 ended on exactly that answer — turn 4 burned the
// battery's four retries and turn 5 died on a hard 429 — while the key's own
// limiter is 15 requests a MINUTE, which refills one request every 4 s. A wait
// of 2 s then 4 s covers one refill slot and no more: a hop that lost a race
// against a sibling conversation recovers, and a genuinely exhausted window is
// still reported inside eight seconds, far under the 38 s stall the old
// comment refused. `Retry-After` (the header, or Google's RetryInfo / "retry
// in Ns" in the body) is HONOURED when it fits the budget and REFUSED when it
// does not: a hint past `maxTotalWaitMs` throws at once with `retryAfterMs`
// on the error rather than sleeping into the tool timeout. Every retried
// request is counted in `usage.requests` and `usage.retries`, so M-197's
// accounting sees the quota it spent; the final throw is not a retry and is
// not counted, which keeps the M-197 pin's "one hop billed before the throw"
// exact. Callers that put 429 in `retryStatuses` (the probe) keep the old
// unbounded wait; this budget applies only where 429 is NOT waited out.
export const RATE_LIMIT_RETRY = {
  retries: 2,
  backoffMs: [2000, 4000],
  maxTotalWaitMs: 8000,
};

// The price for a model, or null if we do not know it.
//
// `null` is the whole point of this function: it is what lets the caller REFUSE
// to run rather than run uncosted. The spend cap used to be computed as
// `cost || 0`, so an unpriced model contributed nothing to the day's total and
// the cap never tripped — the ceiling silently became infinite at exactly the
// moment someone pointed the service at a model this table had not heard of.
// That is also the guaranteed operator response to a model retirement, so the
// failure was scheduled rather than hypothetical.
//
// A new model is therefore a DELIBERATE act: add it to PRICING above, or state
// its rates in the environment. Both are explicit; neither is a shrug.
export function priceFor(model) {
  const listed = PRICING[model];
  if (listed) return listed;
  // These overrides declare the configured chat model's price, not a price
  // for every unknown model a separate kitchen configuration could select.
  if (model !== (process.env.GEMINI_MODEL || DEFAULT_MODEL)) return null;
  const input = Number(process.env.CHAT_PRICE_INPUT_PER_1M);
  const output = Number(process.env.CHAT_PRICE_OUTPUT_PER_1M);
  if (Number.isFinite(input) && Number.isFinite(output) && input >= 0 && output >= 0) {
    return { input, output, declared: true };
  }
  return null;
}

// THE BYTES-PER-TOKEN RATIO THE PRUNING CEILING IS STATED IN. Measured at
// ~4 bytes a token over this connector's own JSON transcripts (M-197's
// pruning measurement states the ceiling in BYTES and the cap in DOLLARS,
// and this is the one place the two units meet). Declared, so the arithmetic
// below reads a coordinate rather than a magic number.
export const BYTES_PER_TOKEN = Number(process.env.CHAT_BYTES_PER_TOKEN) || 4;

/**
 * What the per-turn spending limit buys, derived from `LIMITS` and the
 * model's own price. `hopsAffordable` is how many tool round-trips fit under
 * `maxTurnUsd` with a prompt at the pruning ceiling and a full output budget
 * on each; a turn's own tool results are not re-pruned inside the turn, so on
 * a grading turn it is an upper bound. Each surface is reported on its own
 * output budget, since a lyric hop requests several times a recipe hop's.
 *
 * @returns {{perHopUsd:number, hopsAffordable:number,
 *            surfaces:{recipe:object, lyrics:object}}|null} null when the
 *          model is unpriced — the same refusal `costOf` makes.
 */
export function turnBudget(limits = LIMITS, model = DEFAULT_MODEL) {
  const price = priceFor(model);
  if (!price) return null;
  const promptTokens = limits.pruneMaxBytes / BYTES_PER_TOKEN;
  const hopUsd = (outputTokens) => (promptTokens * price.input + outputTokens * price.output) / 1e6;
  const perHopUsd = hopUsd(limits.maxOutputTokens);
  const hopsAffordable = Math.floor(limits.maxTurnUsd / perHopUsd);
  const surface = (maxOutputTokens) => {
    const hop = hopUsd(maxOutputTokens);
    return {
      maxOutputTokens,
      perHopUsd: hop,
      hopsAffordable: Math.floor(limits.maxTurnUsd / hop),
    };
  };
  return {
    perHopUsd,
    hopsAffordable,
    surfaces: {
      recipe: surface(limits.maxOutputTokens),
      lyrics: surface(lyricOutputTokensOf(limits)),
    },
  };
}

// The output budget a lyric hop requests — one spelling, read by runTurn's
// request body and by `turnBudget`, so the disclosure describes the turn
// that runs.
function lyricOutputTokensOf(limits = LIMITS) {
  return Math.max(limits.maxOutputTokens, limits.maxLyricOutputTokens ?? 32768);
}

export function costOf(usage, model) {
  const price = priceFor(model);
  if (!price) return null;
  const input = usage.promptTokens || 0;
  // Thoughts are billed as output and are NOT included in candidatesTokenCount.
  const output = (usage.candidatesTokens || 0) + (usage.thoughtsTokens || 0);
  return (input * price.input + output * price.output) / 1e6;
}

function addUsage(into, meta) {
  if (!meta) return into;
  into.promptTokens += meta.promptTokenCount || 0;
  into.candidatesTokens += meta.candidatesTokenCount || 0;
  into.thoughtsTokens += meta.thoughtsTokenCount || 0;
  into.requests += 1;
  return into;
}

// THE REPEAT GUARD (BB8 Q1, #519). A model that calls lyric_revise again
// for work that already completed — in this request, or in an earlier turn of
// the same signed conversation — asks the paid writer the questions it just
// answered: one measured request ran 40 such revises, 160 writer calls,
// stopped only by the turn's dollar and time ceilings. The repeat is answered
// from the earlier result instead, with nothing dispatched.
// The key is the EFFECTIVE work: the arguments as they are about to be
// dispatched (after the carried run's declarations, draft and writer are
// applied), with the draft read as the tools read it (`lyric_text.js`: blank
// rows and [SECTION] rows are not sung lines, in either spelling). The
// effective writer is part of it (the tool's default is the interview
// writer): a draft one writer stopped on is new work for the other. Run
// coordinates (run_id, run_revision, recovery_part) are not. A call that
// resumes or continues a run — it carries a checkpoint or a sealed state —
// has no key and always runs, as does an explicit `new_run` restart; and
// only a FINISHED result is recorded as done (`finishedRevise`), never an
// interrupted one, so an interrupted run stays resumable. FINISHED is read
// from the result's outcome — a terminal loop stop at exit 0 or 3 — never
// from the absence of a continuation token: the real tool attaches a
// checkpoint (kitchen) or a provenance state (interview) to every finished
// result, so the token cannot mean "not finished". The key rides back on the completed result as `repeat_key`
// (kept by the history stub). The host-owned task also retains compact keys:
// deleting an old transcript turn must not authorize paying for it again.
// At capacity, refuse new keyed work rather than silently evict protection.
// Explicit new runs and checkpoint/state continuations retain their semantics.
export const MAX_COMPLETED_REVISE_KEYS = 4096;
const REPEAT_VOLATILE = new Set([
  WORKSPACE_PROPERTY,
  'run_id',
  'run_revision',
  'recovery_part',
  'repeat_key',
]);
function canonicalJson(v) {
  if (Array.isArray(v)) return '[' + v.map(canonicalJson).join(',') + ']';
  if (v && typeof v === 'object')
    return (
      '{' +
      Object.keys(v)
        .sort()
        .map((k) => JSON.stringify(k) + ':' + canonicalJson(v[k]))
        .join(',') +
      '}'
    );
  return JSON.stringify(v ?? null);
}
export function reviseRepeatKey(name, args) {
  if (name !== 'lyric_revise' || !args || typeof args !== 'object') return null;
  if (args.recover_only === true || args.new_run === true) return null;
  // A resume or a continuation is the run's own next step, never a repeat.
  if (args.checkpoint != null || args[STATE_PROPERTY] != null) return null;
  const draft = Array.isArray(args.draft)
    ? normalizeDraftLines(args.draft, args.catalog_form)
    : typeof args.draft_text === 'string'
      ? draftFromText(args.draft_text, args.catalog_form)
      : null;
  // A call that leaves the draft to the carried run is a continuation, keyed
  // by the run itself (the ledger), not here.
  if (!draft) return null;
  const decl = { writer: 'interview' };
  for (const k of Object.keys(args))
    if (!REPEAT_VOLATILE.has(k) && k !== 'draft' && k !== 'draft_text' && args[k] !== undefined)
      decl[k] = args[k];
  if (decl.catalog_form != null) {
    decl.catalog_variant ??= 0;
    decl.catalog_counts = catalogCountPairs(decl.catalog_counts);
  }
  return createHash('sha256').update(canonicalJson({ draft, decl })).digest('hex').slice(0, 32);
}
// A revise result that FINISHED. These never are: a pending question
// (awaiting_proposal, exit 4; the ledger's `suspended`), an interrupted or
// uncertain-proposal stop (exit 5, resumable), and a journal-capacity stop
// (not resumable, but not an answer either: its scope must change). A terminal loop stop IS finished — exit 0 or exit 3
// with the status `loopStatusOf` (mcp/lyric_tools.js) gives it — even though
// the real tool attaches a checkpoint or a sealed state to it for an explicit
// resume: that token is provenance, not a pending step, and only a call that
// SENDS it (no repeat key) continues the run. A parked exit 3 therefore
// answers a later FRESH identical request too (product decision, #665
// follow-up): re-running the unchanged draft would pay the writer for the
// stop it already reached; rewriting the open lines, a changed declaration
// or an explicit new_run still runs. Any other numeric exit (2: a refusal or an
// uncertified stop; 1: a crash) is not admitted, token or not. A verdict with no
// exit code keeps the original rule: finished only when it carries no checkpoint
// or sealed state to continue from.
const REVISE_MID_RUN = new Set([
  'interrupted',
  'uncertain_proposal',
  'suspended',
  'awaiting_proposal',
  'journal_capacity',
]);
const REVISE_TERMINAL = new Set([
  'finished_clean',
  'uncertified',
  'stopped_with_open_lines',
  'stopped_with_whole_draft_flags',
]);
function finishedRevise(verdict) {
  if (!verdict || typeof verdict !== 'object' || REVISE_MID_RUN.has(verdict.status)) return false;
  if ((verdict.exit_code === 0 || verdict.exit_code === 3) && REVISE_TERMINAL.has(verdict.status))
    return true;
  // Any other exit (a refusal before work, a crash, a mid-run stop) never answers a
  // repeat, token or not: nothing finished, and a retry pays no writer twice.
  if (typeof verdict.exit_code === 'number' && verdict.exit_code !== 0 && verdict.exit_code !== 3)
    return false;
  return verdict.checkpoint == null && verdict[STATE_PROPERTY] == null;
}
// Where a lyric_revise functionResponse keeps its verdict: under `verdict`
// for a two-block result, the response itself for one block or a stub.
const reviseVerdictOf = (response) =>
  response?.verdict && typeof response.verdict === 'object' ? response.verdict : response || {};
// The lyric_revise calls a signed history shows completed, by the
// `repeat_key` their results carry. A refused or failed call carries none.
export function completedRevises(contents) {
  const done = new Map();
  for (const c of contents || [])
    for (const part of c?.parts || []) {
      const fr = part?.functionResponse;
      if (fr?.name !== 'lyric_revise' || fr.response?.error != null) continue;
      const verdict = reviseVerdictOf(fr.response);
      if (typeof verdict.repeat_key !== 'string' || !finishedRevise(verdict)) continue;
      done.set(verdict.repeat_key, {
        where: 'an earlier turn of this conversation',
        status: verdict.status ?? null,
        exit_code: verdict.exit_code ?? null,
        final_draft: Array.isArray(verdict.final_draft) ? verdict.final_draft : null,
      });
    }
  return done;
}
function repeatNote(earlier) {
  const song = earlier.final_draft ? ` Its song: ${JSON.stringify(earlier.final_draft)}.` : '';
  return (
    `ALREADY_DONE: this lyric_revise asks for the same work (draft and declarations) as one that already completed in ${earlier.where}` +
    `${earlier.status ? ` (status ${earlier.status}${earlier.exit_code != null ? `, exit ${earlier.exit_code}` : ''})` : ''}. ` +
    `Nothing was run and the writer was not asked again; that result stands.${song} ` +
    'To go further, send a draft you changed yourself (rewrite the lines that result left open; a flagged line it did not leave open, and a line its loop replaced, keep their text), change a declaration, or ask the user what to change. ' +
    // The one deliberate re-run (BB8 A4, #519): the writer is not
    // deterministic, so a person may ask for another attempt at the same
    // song. That is their request to make, never a retry the model chooses:
    // each run is paid.
    'Only if the user has asked, in this conversation, for another attempt at this same song, send it again with new_run: true (an independent run); never re-run it on your own.'
  );
}

// The tool result is an MCP content block: `[{type:'text', text:'<json>'}]`, and
// tools.js has already caught engine throws and re-emitted them as isError with
// a human-readable message. Both shapes have to reach the model — an error the
// model cannot read is an error it cannot recover from, and recovering (looking
// an id up instead of guessing again) is exactly the behaviour under test.
function toFunctionResponse(name, id, result) {
  const blocks = (result?.content ?? []).map((c) => c?.text ?? '');
  const text = blocks[0] ?? '';
  if (result?.isError) return { name, ...(id ? { id } : {}), response: { error: text } };
  // A multi-block result leads with a PRESENTATION block (plain text the
  // model must reproduce verbatim — lyric_grade's rendered song) followed
  // by a JSON verdict. Both must reach the model, named so the
  // presentation block cannot be mistaken for reformatting material.
  if (blocks.length > 1) {
    let verdict;
    try {
      verdict = JSON.parse(blocks[1]);
    } catch {
      verdict = blocks[1];
    }
    // The revise state comes back out here, exactly as the workspace does
    // below: `lyric_revise`'s verdict block carries the deferred-run record
    // (~262KB measured), the adapter has already harvested it, and every
    // later hop would re-send it. The model reads the question and the
    // verdict, never the blob.
    if (verdict && typeof verdict === 'object' && !Array.isArray(verdict)) {
      const {
        [STATE_PROPERTY]: _state,
        checkpoint: _checkpoint,
        replay_draft: _replay,
        ...visible
      } = verdict;
      verdict = visible;
    }
    return { name, ...(id ? { id } : {}), response: { presentation: text, verdict } };
  }
  let parsed;
  try {
    parsed = JSON.parse(text);
  } catch {
    return { name, ...(id ? { id } : {}), response: { text } };
  }
  // Gemini requires `response` to be an object.
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
    return { name, ...(id ? { id } : {}), response: { parsed } };
  }
  // THE WORKSPACE COMES BACK OUT HERE TOO.
  //
  // Removing it from the declarations stops the model WRITING one. It did
  // nothing about the model READING one, because every recipe tool returns the
  // workspace in its result and this function passed the parsed payload straight
  // through — so the object the whole design exists to keep out of the model's
  // context was being handed to it on every start_recipe and edit_recipe.
  //
  // Measured on a 2-tradition, 11-card seed: 8,153 of the 11,271-character
  // response, or 72%. And it compounds — Gemini is stateless, so every later hop
  // re-sends the entire transcript, and a conversation with four recipe calls
  // pays for four copies of it on every subsequent request.
  //
  // Nothing needs it here. The adapter has already harvested `workspace` into
  // its own variable by the time this runs, and injects it on the way back out.
  // The model was reading a value it cannot act on and cannot address.
  const {
    workspace: _workspace,
    [STATE_PROPERTY]: _state,
    checkpoint: _checkpoint,
    replay_draft: _replay,
    ...visible
  } = parsed;
  return { name, ...(id ? { id } : {}), response: visible };
}

// Google puts the wait it wants in the error body ("Please retry in 28.6s") and
// sometimes in RetryInfo. Prefer what it asked for; fall back to exponential.
function bodyHintMs(json) {
  const info = (json?.error?.details || []).find((d) => /RetryInfo/.test(d['@type'] || ''));
  const fromInfo = info?.retryDelay && /^([\d.]+)s$/.exec(info.retryDelay);
  if (fromInfo) return Math.ceil(parseFloat(fromInfo[1]) * 1000) + 250;
  const fromText = /retry in ([\d.]+)s/i.exec(json?.error?.message || '');
  if (fromText) return Math.ceil(parseFloat(fromText[1]) * 1000) + 250;
  return null;
}

function retryDelayMs(json, attempt) {
  return Math.min(32_000, bodyHintMs(json) ?? 1000 * 2 ** attempt);
}

// What a 429 ASKED us to wait, or null when it asked nothing: the standard
// `Retry-After` header first (seconds, or an HTTP date), then the body's own
// hint. Null is the answer that lets RATE_LIMIT_RETRY's own backoff apply.
function rateLimitHintMs(res, json) {
  const header = typeof res?.headers?.get === 'function' ? res.headers.get('retry-after') : null;
  if (header != null && header !== '') {
    if (/^\d+$/.test(header.trim())) return Number(header.trim()) * 1000;
    const at = Date.parse(header);
    if (Number.isFinite(at)) return Math.max(0, at - Date.now());
  }
  return bodyHintMs(json);
}

// 429 is not an error here, it is a QUEUE. The key this was built against is on
// the free tier (15 requests/minute), and a tool loop makes one request per hop
// — so a single 9-hop conversation can hit the ceiling by itself, and two users
// at once certainly will. Retrying is what makes the probe's results about the
// MODEL rather than about the quota. The server surfaces exhaustion to the user
// instead (see the retry budget it passes), because a chat bar that silently
// waits 30s reads as broken.
// Which statuses are worth waiting out is CALLER-SPECIFIC, so it is a parameter
// rather than a constant. The probe wants 429 retried — it is measuring the
// model, not Google's meter, and it can afford to sleep 38 seconds. A user
// staring at the chat bar cannot, so the server retries only the transient 5xx
// (where the backoff is ~1s and the next attempt usually works) and reports a
// 429 immediately as "busy".
// A MALFORMED FUNCTION CALL IS RE-ASKED, BOUNDED (M-219, round 11, 2026-09-03).
// Gemini ends a hop with finishReason MALFORMED_FUNCTION_CALL when the call
// it generated does not parse; the turn used to END there — the hop's parts
// were appended and the loop broke — so the loop's next question waited a
// whole battery pace (130 s) for the next user turn. Round 11: 8 of 9 turns
// ended this way, two of them before any call was made. The malformed parts
// are NOT appended (they would be re-read as context), the same request is
// sent again, and each re-ask spends a hop and a request of the quota like
// any other. Two re-asks, because the third failure in a row is a
// model that is not going to call this hop, and the turn should say so.
export const MALFORMED_CALL_RETRY = { retries: 2 };
// The head of the malformed call text that is kept per hop. Gemini's
// `finishMessage` on a MALFORMED_FUNCTION_CALL carries the call it could
// not parse; the whole thing can be a draft's worth of quoted lines, and the
// first two thousand characters name the tool, the first arguments and the
// point where the quoting went wrong.
export const MALFORMED_TEXT_HEAD = 2000;
export function malformedText(candidate) {
  const msg = candidate?.finishMessage;
  if (typeof msg !== 'string' || !msg) return null;
  return msg.length > MALFORMED_TEXT_HEAD ? msg.slice(0, MALFORMED_TEXT_HEAD) + '…' : msg;
}

export const RETRY_TRANSIENT = [500, 502, 503, 504];
export const RETRY_ALL = [429, ...RETRY_TRANSIENT];

// Test seam (the `_workerInternals` precedent): what the model is SHOWN is a
// verdict this function computes, and a suite that cannot reach it can only
// grep for the strip instead of proving it.
// THE LOOP'S OWN RECORD OF A CALL, one pure function (M-169; extracted
// 2026-09-02 so it can be pinned by VALUE rather than by grepping the
// source). The verdict rides beside the exit code for the reason
// banned_pairs does — a verdict only the model ever saw protects nobody,
// and a transcript that cannot say how many rounds bought how many lines
// cannot tell a slow run from a stuck one. `answers_on_record` joins them:
// it is computed on both the suspended and the finished branch of
// lyric_revise and was once dropped here, which is how round 10's "turn 0's
// work was thrown away" reading survived long enough to need refuting from
// a byte count. `loop_whole_flag_codes` joined 2026-09-02 (M-186): a
// whole-only exit 3 carried `loop_unresolved` 0 and no cause.
function loopFields(v) {
  return {
    exit_code: typeof v?.exit_code === 'number' ? v.exit_code : null,
    status: typeof v?.status === 'string' ? v.status : null,
    certified: typeof v?.certified === 'boolean' ? v.certified : null,
    coverage: v?.coverage ?? null,
    schema_instance_evidence: v?.schema_instance_evidence ?? null,
    banned_pairs: typeof v?.banned_pairs === 'number' ? v.banned_pairs : null,
    loop_stop_reason: typeof v?.loop_stop_reason === 'string' ? v.loop_stop_reason : null,
    loop_rounds: typeof v?.loop_rounds === 'number' ? v.loop_rounds : null,
    loop_unresolved: typeof v?.loop_unresolved === 'number' ? v.loop_unresolved : null,
    loop_whole_flag_codes: Array.isArray(v?.loop_whole_flag_codes) ? v.loop_whole_flag_codes : null,
    answers_on_record: typeof v?.answers_on_record === 'number' ? v.answers_on_record : null,
    // WHY AN EXIT 2 REFUSED (2026-09-02, M-168's swerve): round 10's record
    // holds two lyric_sweep calls and one lyric_plan call at exit 2 with
    // `error: null` and nothing else — the harness's own `REFUSED — …`
    // headline was in the report the model read and in no record, so no
    // later reader can say whether the window held no seed, a predicate was
    // misspelled or the declaration was unbuildable. Extraction, as M-169.
    refusal: typeof v?.refusal === 'string' ? v.refusal : null,
    // THE SWEEP'S OWN RECORD (P3 F1/F3): what the window held and what
    // emptied it, so a stored row says it without the report.
    meaning: typeof v?.meaning === 'string' ? v.meaning : null,
    measurement_status: typeof v?.measurement_status === 'string' ? v.measurement_status : null,
    sweep_outcome: typeof v?.sweep_outcome === 'string' ? v.sweep_outcome : null,
    swept: typeof v?.swept === 'number' ? v.swept : null,
    planned: typeof v?.planned === 'number' ? v.planned : null,
    planner_refused: typeof v?.planner_refused === 'number' ? v.planner_refused : null,
    accepted_count: typeof v?.accepted_count === 'number' ? v.accepted_count : null,
    accepted_shown: Array.isArray(v?.accepted_shown) ? v.accepted_shown.slice(0, 40) : null,
    window: v?.window ?? null,
    window_meaning: typeof v?.window_meaning === 'string' ? v.window_meaning : null,
    held_by: Array.isArray(v?.held_by) ? v.held_by : null,
    planner_refusals: Array.isArray(v?.planner_refusals) ? v.planner_refusals : null,
    // THE PATH, THE CLOCK, THE MEMO, THE STALE COUNT, THE SHAPE (M-216):
    // the four numbers ten battery rounds could not read. `path` says
    // whether the deployed box answered warm or cold; `ms` separates
    // harness time from model time within a turn; `memo_*` is the replay
    // memo's own tally; `stale_answers` is M-183's clause; `plan_lines` the
    // drawn shape. Null where the verb printed no such line.
    path: typeof v?.path === 'string' ? v.path : null,
    ms: typeof v?.ms === 'number' ? v.ms : null,
    // THE WALL AND THE RETAINED WORK (M-279): `path: 'killed'` and 599.0 s
    // were the whole of what thirteen ten-minute calls left behind — the cap
    // was never named and every field the call HAD observed was dropped one
    // layer above this one. Copied by name, as the M-216 fields are.
    tool_deadline: v?.tool_deadline && typeof v.tool_deadline === 'object' ? v.tool_deadline : null,
    retained: v?.retained && typeof v.retained === 'object' ? v.retained : null,
    memo_state: typeof v?.memo_state === 'string' ? v.memo_state : null,
    memo_hit: typeof v?.memo_hit === 'number' ? v.memo_hit : null,
    memo_asked: typeof v?.memo_asked === 'number' ? v.memo_asked : null,
    stale_answers: typeof v?.stale_answers === 'number' ? v.stale_answers : null,
    plan_lines: typeof v?.plan_lines === 'number' ? v.plan_lines : null,
    // THE PROPOSAL RECORD (M-235): which question the call left open, which
    // one its answer folded and what verify made of it, the head of the
    // answer the model sent, the draft's fingerprint, and at a stop the song
    // the loop stopped on. Null where the verb stamped none.
    asked: v?.asked && typeof v.asked === 'object' ? v.asked : null,
    folded: v?.folded && typeof v.folded === 'object' ? v.folded : null,
    verified_outcomes: Array.isArray(v?.verified_outcomes) ? v.verified_outcomes : null,
    verified_outcomes_error: v?.verified_outcomes_error ?? null,
    verified_outcomes_draft_sha256: v?.verified_outcomes_draft_sha256 ?? null,
    journal_id: v?.journal_id ?? null,
    resume_proof: v?.resume_proof ?? null,
    resume_proof_error: v?.resume_proof_error ?? null,
    answer_sent: typeof v?.answer_sent === 'string' ? v.answer_sent : null,
    draft_fp: typeof v?.draft_fp === 'string' ? v.draft_fp : null,
    final_draft_sha256: typeof v?.final_draft_sha256 === 'string' ? v.final_draft_sha256 : null,
    run_revision: v?.run_revision ?? null,
    song_at_stop: typeof v?.song_at_stop === 'string' ? v.song_at_stop : null,
    // THE RUN THE TOOL REMEMBERED (M-237): its id, and which of the state,
    // the draft and the declarations the TOOL filled in (the wrapper's own
    // `draft_carried`/`declarations_carried` stay its own count).
    run_id: typeof v?.run_id === 'string' ? v.run_id : null,
    run_state_carried: v?.run_state_carried === true,
    run_draft_carried: v?.run_draft_carried === true,
    run_decl_carried: v?.run_decl_carried === true,
    // THE KITCHEN'S BILL (M-254/M-255): who wrote the lines, and what the
    // server's own writer spent doing it — calls, wall, tokens, empties,
    // retries, seconds waited on 429s. A battery row that cannot say what a
    // kitchen run cost is the row round 24 would be read wrong from.
    writer: typeof v?.writer === 'string' ? v.writer : null,
    proposer_model: typeof v?.proposer_model === 'string' ? v.proposer_model : null,
    proposer_calls: typeof v?.proposer_calls === 'number' ? v.proposer_calls : null,
    proposer_ms: typeof v?.proposer_ms === 'number' ? v.proposer_ms : null,
    proposer_ms_max: typeof v?.proposer_ms_max === 'number' ? v.proposer_ms_max : null,
    proposer_tokens_in: typeof v?.proposer_tokens_in === 'number' ? v.proposer_tokens_in : null,
    proposer_tokens_out: typeof v?.proposer_tokens_out === 'number' ? v.proposer_tokens_out : null,
    proposer_tokens_thoughts:
      typeof v?.proposer_tokens_thoughts === 'number' ? v.proposer_tokens_thoughts : null,
    proposer_cost_usd: typeof v?.proposer_cost_usd === 'number' ? v.proposer_cost_usd : null,
    checkpoint: v?.checkpoint ?? null,
    final_draft: Array.isArray(v?.final_draft) ? v.final_draft : null,
    proposer_empty: typeof v?.proposer_empty === 'number' ? v.proposer_empty : null,
    proposer_retries: typeof v?.proposer_retries === 'number' ? v.proposer_retries : null,
    proposer_wait_s: typeof v?.proposer_wait_s === 'number' ? v.proposer_wait_s : null,
    // THE FINDINGS STANDING AT THE STOP, on the record (round 24's smoke run,
    // 2026-09-07): six kitchen runs parked on the same two chorus lines and
    // the rows said "UNRESOLVED: L5, L6" and never WHY — the verdict's
    // `standing` (M-232) reached the model and no row. The report's two
    // counts ride with it (never summed, M-186).
    standing: Array.isArray(v?.standing) ? v.standing.slice(0, 24) : null,
    flags: typeof v?.flags === 'number' ? v.flags : null,
    whole_flags: typeof v?.whole_flags === 'number' ? v.whole_flags : null,
    // THE CHOICES THE PAGE OFFERS (lyrics redesign, 2026-09-30): a screen's
    // pair verdicts and a grade's dictionary readings are what the lyrics
    // page's Rhymes and Pronunciation tools show as options. Both are bounded
    // upstream (12 words make 66 pairs; MAX_CHOICES is 128 readings).
    pairs: Array.isArray(v?.pairs) ? v.pairs.slice(0, 66).map(pairRow) : null,
    pronunciation_options: readingOptions(v?.pronunciation_options),
    ...(v?.numbered_mandate ? { numbered_mandate: v.numbered_mandate } : {}),
    ...(Array.isArray(v?.numbering_notices) ? { numbering_notices: v.numbering_notices } : {}),
  };
}

function pairRow(p) {
  return {
    a: typeof p?.a === 'string' ? p.a : null,
    b: typeof p?.b === 'string' ? p.b : null,
    codes: Array.isArray(p?.codes) ? p.codes : [],
    refused: p?.refused === true,
    reason: typeof p?.reason === 'string' ? p.reason : null,
    relations: Array.isArray(p?.relations) ? p.relations : [],
    named: typeof p?.named === 'boolean' ? p.named : null,
    named_reason: typeof p?.named_reason === 'string' ? p.named_reason : null,
    score: typeof p?.score === 'number' ? p.score : null,
  };
}

function readingOptions(o) {
  if (!o || !Array.isArray(o.items)) return null;
  return {
    items: o.items.slice(0, 128).map((it) => ({
      line: typeof it?.line === 'string' ? it.line : null,
      token: Number.isInteger(it?.token) ? it.token : null,
      word: typeof it?.word === 'string' ? it.word : null,
      ...(typeof it?.numbering === 'string' ? { numbering: it.numbering } : {}),
      matching_lines: Array.isArray(it?.matching_lines) ? it.matching_lines : [],
      dictionary_readings: Array.isArray(it?.dictionary_readings)
        ? it.dictionary_readings.map((r) => ({
            phones: Array.isArray(r?.phones) ? r.phones : [],
            stress: Array.isArray(r?.stress) ? r.stress : [],
            syllables: typeof r?.syllables === 'number' ? r.syllables : null,
          }))
        : [],
      supplied_reading_requires_source: it?.supplied_reading_requires_source === true,
    })),
    total: typeof o.total === 'number' ? o.total : null,
    truncated: o.truncated === true,
    scope: typeof o.scope === 'string' ? o.scope : null,
  };
}

export const _agentInternals = {
  chatWriter,
  loopFields,
  PARKED_RUN_NOTE,
  schemeGroups,
  declaredGroups,
  parkedRefusal,
  toFunctionResponse,
  suspendedSeed,
  buildSystemInstruction,
  carryState,
  stateKey,
  carriedKey,
  pruneHistory,
  stubSupersededInPlace,
};

// Unlike fetch's signal alone, this also bounds a response-body reader or
// injected transport which fails to observe cancellation. The underlying
// operation still receives the same signal so real work stops too.
function abortable(operation, signal, graceMs = 0) {
  if (!signal) return Promise.resolve().then(operation);
  return new Promise((resolve, reject) => {
    let timer;
    let settled = false;
    const finish = (fn, value) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      signal.removeEventListener('abort', abort);
      fn(value);
    };
    const abort = () => {
      const fail = () => finish(reject, signal.reason || new Error('CANCELLED'));
      if (graceMs > 0) timer = setTimeout(fail, graceMs);
      else fail();
    };
    signal.addEventListener('abort', abort, { once: true });
    if (signal.aborted) {
      finish(reject, signal.reason || new Error('CANCELLED'));
      return;
    }
    Promise.resolve()
      .then(() => {
        if (signal.aborted) throw signal.reason;
        return operation();
      })
      .then(
        (value) => finish(resolve, value),
        (err) => finish(reject, err)
      );
  });
}

function waitForRetry(ms, signal) {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) return reject(signal.reason);
    const done = () => {
      signal?.removeEventListener('abort', abort);
      resolve();
    };
    const timer = setTimeout(done, ms);
    const abort = () => {
      clearTimeout(timer);
      reject(signal.reason);
    };
    signal?.addEventListener('abort', abort, { once: true });
  });
}

async function generate({
  apiKey,
  model,
  body,
  signal,
  retries = 0,
  retryStatuses = RETRY_ALL,
  rateLimit = null,
  onRetry,
  onDispatch,
  budget,
  beforeRequest,
}) {
  let rateLimited = 0;
  let waited = 0;
  let transientRetries = 0;
  for (let attempt = 0; ; attempt++) {
    beforeRequest?.();
    if (signal?.aborted) throw signal.reason;
    const reservation = budget?.reserve({
      model,
      inputBytes: Buffer.byteLength(JSON.stringify(body)),
      maxOutputTokens: body.generationConfig.maxOutputTokens,
    });
    let res,
      json,
      settled = false,
      dispatched = false;
    try {
      res = await abortable(() => {
        beforeRequest?.();
        if (signal?.aborted) throw signal.reason;
        dispatched = true;
        onDispatch?.();
        return fetch(`${API_BASE}/models/${model}:generateContent`, {
          method: 'POST',
          headers: { 'content-type': 'application/json', 'x-goog-api-key': apiKey },
          body: JSON.stringify(body),
          signal,
        });
      }, signal);
      json = await abortable(() => res.json(), signal).catch((err) => {
        if (signal?.aborted) throw err;
        return null;
      });
      if (reservation != null) {
        settled = true;
        budget.settle(reservation, {
          usage: json?.usageMetadata,
          status: res.ok
            ? json?.usageMetadata
              ? 'success'
              : 'unknown'
            : (res.status >= 400 && res.status < 500 && res.status !== 408) || res.status === 503
              ? 'rejected'
              : 'unknown',
        });
      }
    } catch (err) {
      if (reservation != null && !settled)
        budget.settle(reservation, { status: dispatched ? 'unknown' : 'rejected' });
      throw err;
    }
    if (res.ok) return json;
    // THE BOUNDED 429 PATH (RATE_LIMIT_RETRY, M-168): only where the caller
    // declared a budget AND is not already waiting 429 out unbounded.
    if (res.status === 429 && rateLimit && !retryStatuses.includes(429)) {
      const hint = rateLimitHintMs(res, json);
      const wait = hint ?? rateLimit.backoffMs[rateLimited] ?? rateLimit.backoffMs.at(-1);
      if (rateLimited < rateLimit.retries && waited + wait <= rateLimit.maxTotalWaitMs) {
        rateLimited += 1;
        waited += wait;
        if (onRetry) onRetry({ status: 429, waitMs: wait, attempt, rateLimited: true });
        await waitForRetry(wait, signal);
        continue;
      }
      const err = new Error(`Gemini 429: ${json?.error?.message || 'rate limited'}`);
      err.status = 429;
      err.retryAfterMs = hint;
      err.rateLimitRetries = rateLimited;
      throw err;
    }
    const retriable = retryStatuses.includes(res.status);
    if (retriable && transientRetries < retries) {
      const wait = Math.min(
        32_000,
        rateLimitHintMs(res, json) ?? retryDelayMs(json, transientRetries)
      );
      transientRetries += 1;
      if (onRetry) onRetry({ status: res.status, waitMs: wait, attempt });
      await waitForRetry(wait, signal);
      continue;
    }
    const detail = json?.error?.message || `HTTP ${res.status}`;
    const err = new Error(`Gemini ${res.status}: ${detail}`);
    err.status = res.status;
    throw err;
  }
}

/**
 * Build the model-facing surface from a live MCP handshake.
 * @param {{listTools:Function, getInstructions?:Function}} client connected MCP client
 */
export async function buildSurface(client) {
  const { tools } = await client.listTools();
  const { declarations, workspaceTools, stateTools } = toGeminiDeclarations(tools);
  // The server's own instructions, not a paraphrase kept in sync by hand. They
  // are the text every other MCP client already receives, so the chat bar and a
  // Claude connector are driving the engine off one description.
  const instructions =
    typeof client.getInstructions === 'function' ? client.getInstructions() : undefined;
  return {
    declarations,
    workspaceTools: new Set(workspaceTools),
    stateTools: new Set(stateTools),
    instructions,
    tools,
  };
}

// ── THE SUSPENDED-RUN REMINDER (M-158) ────────────────────────────────────
// The flash battery's first MODEL-level finding (single-song run,
// 2026-08-29 00:37Z, transcript in the run's own job log): the model answers
// the revise loop's question INTO THE CHAT. The loop asks for one line in
// the shape `LINE: <text>`; the model authored well-formed answers and posted
// them as its REPLY TO THE PERSON, ending five consecutive turns (3-7 of 9)
// with zero tool calls while the suspended run's state sat frozen — one
// candidate line repeated verbatim, the harness's question unanswered in the
// only channel that reaches it, the turn budget spent, no stop condition.
// The cure is the conservative one of the two designs put to the owner: a
// MECHANICAL REMINDER, present exactly while a suspended run is carried, so
// the model stays the writer and the decider and the battery can measure
// whether the nudge cures the stall. The reminder is REBUILT EVERY HOP from
// the live carried state, so it appears the moment a mid-turn call suspends
// and disappears the moment a run reaches a stop condition — never a stale
// sentence about a run that is over.
// M-226 (round 14, turn 7, the first malformed call ever recorded): the call
// broke INSIDE the draft array the model re-sent, and this note used to say
// "with the same arguments plus answer" — an instruction to re-send it. The
// draft is carried with the record; the continuing call is seed + answer.
const SUSPENDED_RUN_NOTE = (seed) =>
  `A lyric_revise run for ${typeof seed === 'number' ? `seed ${seed}` : seed} is SUSPENDED, awaiting an answer. ` +
  'The run advances when lyric_revise is called with `seed` and `answer`, or `answers` ' +
  '(one {line, text} object per asked line, every one required) when the question asked ' +
  'about several lines; the draft and the state are carried.';

// THE PARKED-RUN REMINDER (M-232, round 18). A run that reached exit 3 is
// PARKED: no question is pending, the loop said a round of the same kind
// would fix nothing, and the only way forward is a REWRITE of the open
// lines by the writer. Round 18's turn 1 sent `answer` with no state three
// times and then the same draft once, and parked again on the same lines.
// The note names the open lines, the whole-draft flags and the standing
// findings, and the one call that continues the song.
function PARKED_RUN_NOTE(lyr) {
  if (lyr.uncertified) return uncertifiedRunNote();
  const who = typeof lyr.seed === 'number' ? `seed ${lyr.seed}` : 'the declared mandate';
  const open = Array.isArray(lyr.open) && lyr.open.length ? lyr.open.join(', ') : null;
  const whole = Array.isArray(lyr.whole) && lyr.whole.length ? lyr.whole.join(', ') : null;
  const standing =
    Array.isArray(lyr.standing) && lyr.standing.length
      ? ' STANDING: ' + lyr.standing.slice(0, 12).join(' | ') + '.'
      : '';
  const n = Array.isArray(lyr.draft) ? lyr.draft.length : null;
  return (
    `A lyric_revise run for ${who} is ${lyr.uncertified ? 'UNCERTIFIED at exit 2' : 'PARKED at exit 3'}` +
    `${lyr.stop ? ` (${lyr.stop})` : ''}: ` +
    (open ? `line(s) ${open} are still flagged` : 'no line is open') +
    (whole ? `, and the whole-draft flag(s) ${whole} stand` : '') +
    '. The song is NOT finished and cannot be presented as finished.' +
    standing +
    ' No question is pending. The ONLY way forward: ' +
    'REWRITE the flagged line(s) yourself (new words); ' +
    (parkedChangeable(lyr)
      ? `only line(s) ${parkedChangeable(lyr).join(', ')} may change, and a draft that changes any other line is refused; `
      : 'any line may change; ') +
    'a line the loop replaced keeps its new text, and a draft that puts the old text back is refused; ' +
    'then call lyric_revise ' +
    `again with \`seed\` and \`draft_text\`: the FULL song as ONE plain string, one line per row, newline-separated${n ? ` (all ${n} lines, in order)` : ''} — ` +
    'a string, NOT an array (the array is where your calls have broken). ' +
    "The run's declarations are carried for you: send the rewritten draft and the seed only. Do NOT " +
    're-send the same draft (the loop is deterministic — it parks again on the same lines); ' +
    'do NOT plan or sweep again. Put the lines in the tool call, not in your reply.'
  );
}

// THE DECLARATION THE MODEL SEES WHILE A RUN IS SUSPENDED HAS NO `draft`
// (M-226). Prose asks; a schema decides. With a record carried for a seed,
// the continuing lyric_revise call is filled from it, so the parameter is
// removed from the declaration for that request and the model has nothing to
// re-emit. The first call of a song, with no record, sees the full schema.
// The arguments that DECLARE a run, as opposed to answer it: everything but
// the draft, the answer and the carried state. Stored on the record at the
// first suspended call and re-applied on every continuing one (M-229).
const RUN_ANSWER_FIELDS = new Set([
  'draft',
  'draft_text',
  'answer',
  'answers',
  'run_id',
  'run_revision',
  'checkpoint',
  'final_draft',
  'replay_draft',
  'new_run',
  STATE_PROPERTY,
]);
export function declarationArgs(args) {
  const out = {};
  for (const [k, v] of Object.entries(args || {})) if (!RUN_ANSWER_FIELDS.has(k)) out[k] = v;
  return out;
}
// The fields that KEY a run (stateKey's coordinates) — the only declaration
// fields the model still sees while a run is suspended, so a continuing call
// can name the run it continues and nothing else.
const RUN_KEY_FIELDS = new Set([
  ...CATALOG_FIELDS,
  'seed',
  'scheme',
  'groups',
  'returns',
  'relation',
  'group_types',
  'structures',
]);

// KITCHEN COOKS (owner ruling 2026-09-06, M-254). On THIS surface the chat
// model never answers a revise question: every lyric_revise call it makes is
// sent with `writer: 'kitchen'`, and the interview fields (`state`, `answer`,
// `answers`, `writer`) leave the declaration it sees, so there is nothing to
// fumble. The run capability goes with them — `run_id` AND `run_revision`,
// which the adapter injects together from the carried record, so the model is
// never shown half of a pair it cannot complete. The server's own writer
// (mcp/gemini_proposer.py) takes the loop to a stop condition.
// `LYRIC_CHAT_WRITER=interview` restores the old surface for a measured
// comparison. Explicit recovery-only exports carry the original checkpoint
// unchanged and never enter the writer.
const INTERVIEW_FIELDS = new Set([
  'state',
  'answer',
  'answers',
  'writer',
  'checkpoint',
  'run_id',
  'run_revision',
]);
const RECOVERY_FIELDS = new Set(['recover_only', 'recovery_part', 'checkpoint']);

// THE MODEL READS A STOP IN THE FIELDS IT CAN SEND (writer plan, stage 2). The
// engine writes a parked run's continue paragraph for a caller that holds the
// run: it names `run_id` and `run_revision`. Under the service writer this
// model has neither parameter (INTERVIEW_FIELDS) — the adapter injects both
// from the carried record — and the paragraph reached it unchanged, beside a
// system note naming the call it can make (PARKED_RUN_NOTE). It is replaced by
// that call, and by the same lines the parked check holds a rewrite to
// (`parkedChangeable`, #853), so the paragraph, the note and the refusal say
// one thing. A paragraph that names no run field is the model's to read as
// written, and so is every paragraph under the interview writer, whose
// declaration has the fields.
export function chatContinue(result, writer = chatWriter(), lyr = null) {
  const block = result?.content?.[0];
  if (writer !== 'kitchen' || block?.type !== 'text' || typeof block.text !== 'string')
    return result;
  const may = isParked(lyr) ? parkedChangeable(lyr) : null;
  const text = block.text.replace(/\n\nCONTINUE: (?:(?!\n\n)[\s\S])*/, (note) =>
    /no question is pending/.test(note) && /`run_id`/.test(note)
      ? '\n\nCONTINUE: no question is pending. Rewrite the open line(s); ' +
        (may
          ? `only line(s) ${may.join(', ')} may change, and the line count stays. `
          : 'any line may change. ') +
        'Then call lyric_revise with the same seed or mandate and `draft_text` (the full song ' +
        'as ONE newline-separated string); the run is carried for you. A line the loop replaced ' +
        'keeps its new text: a draft that puts the old text back is refused (BRIEF_REQUIRED).'
      : note
  );
  return text === block.text
    ? result
    : { ...result, content: [{ ...block, text }, ...result.content.slice(1)] };
}

export function declarationsFor(surface, lyr, writer = chatWriter()) {
  const base =
    writer === 'kitchen'
      ? surface.declarations.map((d) => {
          if (!surface.stateTools?.has(d.name) || !d.parameters?.properties) return d;
          const properties = {};
          for (const [k, v] of Object.entries(d.parameters.properties)) {
            if (k === 'checkpoint' && d.parameters.properties.recover_only)
              properties[k] = {
                ...v,
                description:
                  'Only with recover_only:true: the explicit original state/checkpoint envelope to export without replay. Omit every execution field; optionally set recovery_part. Ordinary revision carries its checkpoint automatically.',
              };
            else if (!INTERVIEW_FIELDS.has(k)) properties[k] = v;
          }
          const required = Array.isArray(d.parameters.required)
            ? d.parameters.required.filter((n) => n in properties)
            : d.parameters.required;
          return {
            ...d,
            parameters: { ...d.parameters, properties, ...(required ? { required } : {}) },
          };
        })
      : surface.declarations;
  return declarationsForRun({ ...surface, declarations: base }, lyr);
}

// What one hop offers under a host task: that task's domain only, and in a
// recipe task no `format`. The host fixes the format (task.format, else rich)
// and the call is rewritten to it, so offering four formats would offer the
// model a choice it cannot have — dropped as the interview fields are.
export function taskDeclarations(declarations, task) {
  if (!task) return declarations;
  return declarations
    .filter((d) => (task.domain === 'lyrics') === d.name.startsWith('lyric_'))
    .map((d) => {
      if (task.domain !== 'recipe' || !d.parameters?.properties?.format) return d;
      const properties = { ...d.parameters.properties };
      delete properties.format;
      const required = Array.isArray(d.parameters.required)
        ? d.parameters.required.filter((n) => n !== 'format')
        : d.parameters.required;
      return {
        ...d,
        parameters: { ...d.parameters, properties, ...(required ? { required } : {}) },
      };
    });
}

function declarationsForRun(surface, lyr) {
  // M-232: a PARKED run's continuing call is the rewritten draft plus the
  // run's key — no `answer`, no `state` — the mirror image of a suspended one.
  // M-234: the rewritten draft is sent as ONE string (`draft_text`) where the
  // tool offers it — round 20's six malformed rewrites all broke inside the
  // array — and the array property leaves the parked declaration.
  const parked = isParked(lyr);
  if (
    !parked &&
    (!lyr || (!lyr.resumable && typeof lyr.state !== 'string') || !Array.isArray(lyr.draft))
  )
    return surface.declarations;
  return surface.declarations.map((d) => {
    if (!surface.stateTools?.has(d.name) || !d.parameters?.properties?.draft) return d;
    // M-248: a suspended run's call is `answers` (a batch or a group) or
    // `answer` (one line) plus the run's key — both stay declared.
    const keep = parked
      ? new Set([d.parameters.properties.draft_text ? 'draft_text' : 'draft', 'new_run'])
      : lyr.resumable
        ? new Set()
        : new Set(['answer', 'answers']);
    // M-226 dropped `draft`; M-229 drops every other declaration field too —
    // while a run is suspended the call is the answer plus the run's key, and
    // the connector puts the run's own declarations back (declarationArgs).
    const properties = {};
    for (const [k, v] of Object.entries(d.parameters.properties))
      if (keep.has(k) || RUN_KEY_FIELDS.has(k) || RECOVERY_FIELDS.has(k)) properties[k] = v;
    let required = Array.isArray(d.parameters.required)
      ? d.parameters.required.filter((n) => n in properties)
      : d.parameters.required;
    if (
      !properties.recover_only &&
      keep.has('draft_text') &&
      Array.isArray(required) &&
      !required.includes('draft_text')
    )
      required = [...required, 'draft_text'];
    return {
      ...d,
      parameters: { ...d.parameters, properties, ...(required ? { required } : {}) },
    };
  });
}

// A CALL THAT WANDERS OFF A SUSPENDED RUN IS REFUSED BY THE CONNECTOR (M-229).
// Round 16's turn 0: with a run suspended at answers 0, the model swept
// again, planned twice more, and graded two fresh drafts — fourteen hops and
// the question never answered. While a lyric_revise run is SUSPENDED (a
// question pending), a call that plans or sweeps or recovers a song, or
// that grades/checks/revises a DIFFERENT run, gets an error result naming
// the suspended run and the one call that continues it. Screening words and
// asking about rhyme types stay open — they help answer.
const FORM_TOOLS = new Set([
  'lyric_sweep',
  'lyric_plan',
  'lyric_grade',
  'lyric_revise',
  'lyric_recover',
  'lyric_check',
]);
const WANDER_ALWAYS = new Set(['lyric_plan', 'lyric_sweep', 'lyric_recover']);
const WANDER_KEYED = new Set(['lyric_grade', 'lyric_check', 'lyric_revise']);
export function wanderRefusal(lyr, name, args) {
  if (isParked(lyr)) return parkedRefusal(lyr, name, args);
  if (lyr?.uncertain_proposal && name === 'lyric_revise' && args.new_run !== true) {
    return 'REFUSED by the connector: the previous proposal has an unknown outcome. Preserve its accepted draft; only an explicit new_run starts independent work.';
  }
  if (
    lyr?.resumable &&
    (WANDER_ALWAYS.has(name) ||
      (WANDER_KEYED.has(name) && stateKey(args) != null && stateKey(args) !== carriedKey(lyr)))
  ) {
    return 'REFUSED by the connector: the kitchen has an interrupted checkpoint. Resume lyric_revise for the same seed or mandate; do not restart the song.';
  }
  const seed = suspendedSeed(lyr);
  if (seed == null) return null;
  let where = null;
  if (WANDER_ALWAYS.has(name)) where = `${name} starts another song`;
  else if (WANDER_KEYED.has(name)) {
    const k = stateKey(args);
    if (k != null && k !== carriedKey(lyr)) where = `${name} names a different run (${k})`;
  }
  if (!where) return null;
  let answers = null;
  try {
    const st = decodeState(lyr.state);
    answers = Array.isArray(st?.answered?.propose)
      ? st.answered.propose.length + (st.answered.propose_group?.length || 0)
      : null;
  } catch {
    /* the count is disclosure, not a gate */
  }
  return (
    `REFUSED by the connector: a lyric_revise run for ${typeof seed === 'number' ? `seed ${seed}` : seed} is SUSPENDED` +
    `${answers == null ? '' : ` with ${answers} answer(s) on record`}, awaiting one answer, and ${where}. ` +
    'Finish the suspended run first: call lyric_revise with `answer` (and the same seed). ' +
    'The song cannot finish through any other call.'
  );
}

// A PARKED RUN'S REFUSALS (M-232). While a run is parked at exit 3: a plan,
// sweep or recover starts another song; a grade/check/revise naming another
// run wanders; and a lyric_revise for THIS run that answers a question that
// is not pending, omits the draft, or re-sends the draft that just parked is
// refused with the one move that continues the song. A rewritten draft goes
// through with the run's declarations re-applied.
export function isParked(lyr) {
  return !!(lyr && lyr.parked === true && typeof lyr.state !== 'string');
}
export const splitDraftText = draftFromText;

function sameDraft(a, b, form) {
  if (!Array.isArray(a) || !Array.isArray(b)) return false;
  const left = normalizeDraftLines(a, form);
  const right = normalizeDraftLines(b, form);
  return left.length === right.length && left.every((line, i) => line === right[i]);
}
// Compared on the sung lines the tool itself reads (`normalizeDraftLines`,
// the same normalisation `takeLines` applies), so a blank row or a bracketed
// header in the array cannot shift the comparison (3PO on #866).
function changedOutside(lyr, draft) {
  const allowed = parkedChangeable(lyr);
  if (allowed == null || !Array.isArray(lyr?.draft)) return { outside: [] };
  const before = normalizeDraftLines(lyr.draft, lyr.decl?.catalog_form);
  const after = normalizeDraftLines(draft, lyr.decl?.catalog_form);
  if (after.length !== before.length) return { outside: [], count: [before.length, after.length] };
  const ok = new Set(allowed);
  return {
    outside: after
      .map((l, i) => (l !== before[i] && !ok.has(i + 1) ? i + 1 : null))
      .filter((n) => n != null),
  };
}
function parkedRefusal(lyr, name, args) {
  if (lyr.uncertified)
    return name === 'lyric_revise' || WANDER_ALWAYS.has(name)
      ? 'REFUSED by the connector: ' + uncertifiedRunNote()
      : null;
  const who = typeof lyr.seed === 'number' ? `seed ${lyr.seed}` : 'the declared mandate';
  const open = Array.isArray(lyr.open) && lyr.open.length ? lyr.open.join(', ') : 'none';
  const may = parkedChangeable(lyr);
  const scope = may ? `; only line(s) ${may.join(', ')} may change` : '';
  const tail = ` Continue it: rewrite the open line(s) (${open})${scope}, and call lyric_revise with \`seed\` and \`draft_text\` (the full song as ONE newline-separated string) and nothing else. The song cannot finish through any other call.`;
  const head = `REFUSED by the connector: a lyric_revise run for ${who} is PARKED at exit 3 (no question pending)`;
  if (WANDER_ALWAYS.has(name)) return `${head}, and ${name} starts another song.${tail}`;
  if (WANDER_KEYED.has(name)) {
    const k = stateKey(args);
    if (k != null && k !== carriedKey(lyr))
      return `${head}, and ${name} names a different run (${k}).${tail}`;
  }
  if (name !== 'lyric_revise') return null;
  if (args && (args.answer != null || args.answers != null || args[STATE_PROPERTY] != null))
    return `${head}, and this call sends \`answer\`/\`state\` — there is no question to answer.${tail}`;
  if (!Array.isArray(args?.draft))
    return `${head}, and this call omits the draft — a parked run is continued by a REWRITTEN draft (\`draft_text\`), which only you can write.${tail}`;
  if (sameDraft(args.draft, lyr.draft, lyr.decl?.catalog_form))
    return `${head}, and this call re-sends the SAME draft that parked — the loop is deterministic and would park again on the same lines.${tail}`;
  return null;
}
// Checked AFTER the repeat guard (runTurn), so work already done gets that
// guard's answer and only a new rewrite is held to the lines that can fix it.
export function parkedLinesRefusal(lyr, name, args) {
  if (name !== 'lyric_revise' || !isParked(lyr) || lyr.uncertified || !Array.isArray(args?.draft))
    return null;
  if (
    Array.isArray(lyr.input_draft) &&
    sameDraft(args.draft, lyr.input_draft, lyr.decl?.catalog_form)
  )
    return null;
  const { outside, count } = changedOutside(lyr, args.draft);
  const who = typeof lyr.seed === 'number' ? `seed ${lyr.seed}` : 'the declared mandate';
  const head = `REFUSED by the connector: a lyric_revise run for ${who} is PARKED at exit 3, and this call`;
  if (count)
    return `${head} sends ${count[1]} sung line(s) for a ${count[0]}-line song: a parked rewrite keeps the line count and may change only line(s) ${parkedChangeable(lyr).join(', ')}.`;
  if (!outside.length) return null;
  return `${head} changes line(s) ${outside.join(', ')}, which are not open: a parked rewrite may change only line(s) ${parkedChangeable(lyr).join(', ')}.`;
}

function uncertifiedRunNote() {
  return (
    'The lyric_revise run is UNCERTIFIED at exit 2 (no question pending). ' +
    'Preserve its accepted draft and inspect the returned coverage and lyric_grade pronunciation options. ' +
    "Copy each pronunciation option's numbering marker unchanged with its token. " +
    // A parked run is never set aside behind the person's back (the Lyrics
    // page's Writer tab); only an explicit new_run starts independent work.
    'The person can choose Start independent work on the Writer tab, which keeps this run under History. ' +
    'Only if they ask you to continue here, grade the retained draft with lyric_grade under the resolved declarations, then call lyric_revise with that exact draft and `new_run: true`. ' +
    'This result is not a certified song.'
  );
}

function suspendedSeed(lyr) {
  if (!lyr || typeof lyr.state !== 'string') return null;
  try {
    const st = decodeState(lyr.state);
    if (!(st && st.pending)) return null;
    if (typeof lyr.seed === 'number') return lyr.seed;
    // A pasted song's run (M-195) has no seed; the reminder names the run
    // by its mandate instead of staying silent.
    return typeof lyr.key === 'string' && lyr.key.startsWith('mandate:')
      ? 'the declared mandate'
      : null;
  } catch {
    return null;
  }
}

// The ONE builder of the request's systemInstruction — base instructions
// plus the reminder when (and only when) a suspended run is carried.
// mcp/test.mjs pins both directions on this helper and pins that the
// `systemInstruction:` key is spelled nowhere else in this file, so the
// request cannot grow a second, reminder-less path to the model.
// THE CARRIED RECORD AFTER A STATE-BEARING TOOL ANSWERED (M-183). Only a
// SUSPENDED verdict (exit 4) carries a run forward. A run that reached a stop
// condition (exit 0 or 3) is COMPLETE: its record used to be harvested and
// re-injected on the next call for the seed, and the harness replayed every
// answer in it and stopped exactly where it had stopped — which is why round
// 10's parked-continue pushes never asked the writer a second question about
// any line. The record still rides the verdict for provenance (the tool
// returns it; the CLI's own stamp says the state is complete); what changes
// is that the NEXT call starts a fresh loop from whatever draft the model
// hands in. A refusal (exit 2) leaves whatever was carried in place: the
// question it refused an answer to is still pending. A verdict about a
// different seed never touches the carried record of this one.
// WHAT A RUN IS KEYED ON (M-195): the seed when there is one, and otherwise
// the declared mandate — a pasted song has no seed, and a record carried
// for it must still go back to the same song and no other.
function stateKey(args) {
  if (args?.catalog_form != null) return catalogRunKey(args);
  if (typeof args?.seed === 'number') return `seed:${args.seed}`;
  const hasMandate =
    (args?.scheme != null && args.scheme !== '') ||
    (args?.groups != null && args.groups !== '') ||
    (args?.returns != null && args.returns !== '');
  if (!hasMandate) return null;
  return (
    'mandate:' +
    JSON.stringify([
      args.scheme ?? null,
      args.groups ?? null,
      args.returns ?? null,
      args.relation ?? null,
      args.structures ?? null,
      // Each link's chosen type keys the run too; a run declared without
      // one keeps the key it always had.
      ...(args.group_types?.length ? [args.group_types] : []),
    ])
  );
}

// The rendered song a grade or revise leads with: block 0 up to and including
// its server-written [GRADED …] or [FINISHED …] stamp. What follows a stamp
// (a stopped run's STANDING list and CONTINUE note) is guidance, not song, and
// a one-block result or a block with no stamp is not a rendered song at all.
export function renderedSong(result) {
  const text = result?.content?.[0]?.text;
  if (typeof text !== 'string' || (result.content?.length ?? 0) < 2) return null;
  const lines = text.split('\n');
  let end = -1;
  lines.forEach((l, i) => {
    if (/^\[(FINISHED|GRADED)\b[^\]]*\]$/.test(l.trim())) end = i;
  });
  return end < 0 ? null : lines.slice(0, end + 1).join('\n');
}

function carryState(prev, toolName, args, verdict, surface, plan = null) {
  if (!surface.stateTools?.has(toolName)) return prev;
  const key = stateKey(args);
  if (key == null) return prev;
  const code = verdict && typeof verdict.exit_code === 'number' ? verdict.exit_code : null;
  if (
    ['interrupted', 'uncertain_proposal'].includes(verdict?.status) &&
    typeof verdict.checkpoint === 'string'
  ) {
    return {
      key,
      seed: typeof args.seed === 'number' ? args.seed : null,
      resumable: verdict.status === 'interrupted',
      uncertain_proposal: verdict.status === 'uncertain_proposal',
      checkpoint: verdict.checkpoint,
      ...(typeof verdict.run_id === 'string' ? { run_id: verdict.run_id } : {}),
      draft: verdict.replay_draft ?? args.draft ?? prev?.replay_draft ?? prev?.draft,
      replay_draft: verdict.replay_draft ?? args.draft ?? prev?.replay_draft ?? prev?.draft,
      final_draft: verdict.final_draft ?? prev?.final_draft,
      decl: declarationArgs(args),
    };
  }
  // A STOPPED OR KILLED INTERVIEW RUN IS CARRIED TOO (LOOP_REDESIGN.md §2.8 F,
  // R6). An exit-5 stop or a killed call returns `interrupted` with the run's
  // sealed `state` and no question; the next call continues it with no answer,
  // so it is carried as resumable exactly as a kitchen checkpoint is.
  if (verdict?.status === 'interrupted' && typeof verdict[STATE_PROPERTY] === 'string') {
    return {
      key,
      seed: typeof args.seed === 'number' ? args.seed : null,
      resumable: true,
      state: verdict[STATE_PROPERTY],
      ...(typeof verdict.run_id === 'string' ? { run_id: verdict.run_id } : {}),
      ...(Array.isArray(verdict.replay_draft)
        ? { draft: verdict.replay_draft, replay_draft: verdict.replay_draft }
        : Array.isArray(args.draft)
          ? { draft: args.draft }
          : Array.isArray(prev?.draft)
            ? { draft: prev.draft }
            : {}),
      final_draft: verdict.final_draft ?? prev?.final_draft,
      decl: declarationArgs(args),
    };
  }
  if (code === 4 && typeof verdict[STATE_PROPERTY] === 'string') {
    return {
      key,
      seed: typeof args.seed === 'number' ? args.seed : null,
      state: verdict[STATE_PROPERTY],
      ...(typeof verdict.run_id === 'string' ? { run_id: verdict.run_id } : {}),
      ...(verdict.checkpoint != null ? { checkpoint: verdict.checkpoint } : {}),
      // THE DRAFT RIDES WITH THE RECORD (M-221). A deferred run replays its
      // answers onto ONE draft, so the draft is constant across a run's
      // calls by the harness's own contract — and the model was re-emitting
      // every line of it, quoted, on every fold. Carried here so a
      // continuing call may omit it; the tool refuses an omitted draft that
      // nothing carries, in its own words.
      // Present only when a draft is known — a record with none is
      // byte-identical to the pre-M-221 shape, so nothing that read it moves.
      ...(Array.isArray(verdict.replay_draft)
        ? { draft: verdict.replay_draft, replay_draft: verdict.replay_draft }
        : Array.isArray(args.draft)
          ? { draft: args.draft }
          : Array.isArray(prev?.draft)
            ? { draft: prev.draft }
            : {}),
      // THE DECLARATIONS RIDE TOO (M-229, round 16). A seeded plan is a pure
      // function of the seed AND the declarations (form, lines, functions,
      // relation, title, budget knobs); round 16 changed one mid-run and the
      // harness refused the 20-line carried draft against a 39-line plan,
      // twice. The run's own declarations are pinned here and put back on
      // every continuing call.
      decl: declarationArgs(args),
    };
  }
  if (
    (code === 3 || verdict?.status === 'uncertified') &&
    !(prev && typeof prev.state === 'string' && carriedKey(prev) !== key)
  ) {
    // M-232: PARKED, not dropped (a stop on ANOTHER key while this one is
    // suspended still does not touch the suspended run). The record keeps the draft that parked,
    // the run's declarations, the open lines, the whole-draft flags and the
    // standing findings — no state, because no question is pending — so
    // the next call for this run is the rewritten draft and nothing else.
    const draft = Array.isArray(verdict.final_draft)
      ? verdict.final_draft
      : Array.isArray(args.draft)
        ? args.draft
        : Array.isArray(prev?.draft) && carriedKey(prev) === key
          ? prev.draft
          : null;
    const mandate = verdict.catalog_form?.rhyme_mandate ?? plan;
    const groups = declaredGroups(args, mandate?.groups);
    const returns = declaredReturns(args, mandate?.returns);
    return {
      key,
      seed: typeof args.seed === 'number' ? args.seed : null,
      parked: true,
      exit_code: code,
      uncertified: verdict?.status === 'uncertified',
      coverage: verdict.coverage ?? null,
      ...(typeof verdict.run_id === 'string' ? { run_id: verdict.run_id } : {}),
      ...(verdict.checkpoint != null ? { checkpoint: verdict.checkpoint } : {}),
      ...(draft ? { draft, final_draft: draft } : {}),
      ...(Array.isArray(verdict.replay_draft) ? { replay_draft: verdict.replay_draft } : {}),
      decl: declarationArgs(args),
      stop: typeof verdict.loop_stop_reason === 'string' ? verdict.loop_stop_reason : null,
      open: Array.isArray(verdict.loop_unresolved_lines) ? verdict.loop_unresolved_lines : [],
      whole: Array.isArray(verdict.loop_whole_flag_codes) ? verdict.loop_whole_flag_codes : [],
      standing: Array.isArray(verdict.standing) ? verdict.standing.slice(0, 24) : [],
      // The run's declared verbatim returns (a pasted song's own `returns`,
      // or the recorded plan's), so a parked rewrite may change an open
      // line's word-for-word partners with it (#853). Present only when known.
      ...(returns ? { returns } : {}),
      // Its rhyme groups, so a parked rewrite may move an open line's group
      // with it, as the loop's group question does (#853).
      ...(groups ? { groups } : {}),
      // The draft this run was opened on. Re-sending it is the same input,
      // not a rewrite of the parked song; the repeat guard judges it.
      ...(Array.isArray(args.draft) ? { input_draft: args.draft } : {}),
    };
  }
  if (code === 0 && prev && carriedKey(prev) === key) return null;
  return prev;
}

// A record written before M-195 carries `seed` and no `key`; read it as its
// seed's key so a browser holding an older envelope keeps its run.
function carriedKey(lyr) {
  if (!lyr) return null;
  if (typeof lyr.key === 'string') return lyr.key;
  return typeof lyr.seed === 'number' ? `seed:${lyr.seed}` : null;
}

// ── THE RECIPE SURFACE'S STEP DISCIPLINE (owner report, 2026-09-26) ──────
// The reported turn searched once per descriptor — search_prefaces seven
// times, search_catalog five, get_instrument twice, one hop each — and ran
// out of hops before a single edit landed. Every function call the model
// returns in ONE response is executed in that one hop (the loop below walks
// all of them), so a request's lookups cost one hop when they are issued
// together. The recipe instructions say so, and the last hops of a recipe
// turn are restricted to the tools that finish it.
const RECIPE_BATCH_NOTE = (maxSteps) =>
  `Hop budget: ${maxSteps} (limits.maxSteps); every call in one response runs in one hop.`;

// A RECIPE TURN ENDS WITH A RECIPE WHENEVER ONE CAN BE MADE (owner,
// 2026-09-26: "always return a recipe"). Whatever ended the turn — the step
// limit, the dollar cap, the day's budget, the wall clock, a provider that
// stopped answering usably, a model that ignored the finishing hops, or a
// model that simply answered in text (a question such as "Which fiddle?")
// — the server renders the recipe the turn reached, or seeds one from the
// turn's own search results. The render is local and unbilled. Only these
// ends are not finished: a cancelled request (nobody is waiting) and a
// provider block, on the prompt or on the candidate, which is respected.
const RECIPE_NO_FINISH = new Set([
  'CANCELLED',
  'PROVIDER_BLOCKED',
  'SAFETY',
  'BLOCKLIST',
  'PROHIBITED_CONTENT',
  'SPII',
  'IMAGE_SAFETY',
]);
function recipeFinishable(stopped) {
  return !RECIPE_NO_FINISH.has(stopped);
}
// The wall clock may already have passed when the server finishes a turn
// the wall ended; the render gets this much time of its own.
const RECIPE_FINISH_MS = 10_000;
// What the user is told beside a recipe the turn did not finish itself: that
// it is the recipe REACHED, never that there is none, and never more than was
// applied — `applied` is whether THIS turn landed an edit, `customized`
// whether the workspace carries one from any turn.
function recipeStopNote(stopped, finish, browse = false) {
  const why =
    stopped === 'MAX_STEPS'
      ? 'Reached the step limit'
      : stopped === 'MAX_TURN_COST'
        ? "Reached this turn's spending limit"
        : stopped === 'DAILY_BUDGET'
          ? "Reached today's spending limit"
          : stopped === 'MAX_TURN_MS'
            ? "Reached this turn's time limit"
            : stopped && stopped !== 'RECIPE_UNFINISHED'
              ? `The model stopped early (${stopped})`
              : 'The model answered';
  if (finish.action === 'seed')
    return `${why} before a recipe was started — this is the starting recipe for the closest tradition the search found (${finish.tradition}); ask for your changes to apply them.`;
  if (finish.applied || browse)
    return `${why} — this is the recipe so far; ask for more changes to refine it.`;
  if (finish.customized)
    return `${why} — no change was applied this turn; this is the recipe so far; ask again for the changes you want.`;
  return `${why} before any change was applied — this is the starting recipe so far; ask for your changes to apply them.`;
}
// The note rides the transcript too, so the next turn's model knows what the
// user was handed. Joined to a trailing model text entry rather than making
// two model entries in a row.
function appendModelNote(contents, text) {
  const last = contents[contents.length - 1];
  if (last?.role === 'model' && (last.parts || []).every((p) => typeof p?.text === 'string'))
    contents[contents.length - 1] = { ...last, parts: [...last.parts, { text }] };
  else contents.push({ role: 'model', parts: [{ text }] });
}

// `maxSteps` is the turn's declared hop budget (`limits.maxSteps`), stated to
// a recipe task as a number; the live chat declares none.
function buildSystemInstruction(surface, lyr, task = null, maxSteps = null) {
  const seed = suspendedSeed(lyr);
  const text = [
    task ? instructionsForTask(surface.instructions || '', task.domain) : surface.instructions,
    task
      ? `ACTIVE TASK (chosen by the user and held by the host): ${JSON.stringify({ ...task, artifact: undefined, lyric_context: undefined, completed_revise_keys: undefined })}.`
      : null,
    task?.domain === 'lyrics' && task.lyric_context ? lyricContextText(task.lyric_context) : null,
    task?.domain === 'recipe'
      ? task.phase === 'browse'
        ? 'Return the requested stock Rich recipe, at most 1000 characters. Only recording recipe tools are available for this task.'
        : 'Customize the recording with edit_recipe before returning its final Rich recipe, at most 1000 characters. Only recording recipe tools are available for this task.' +
          (maxSteps == null ? '' : ' ' + RECIPE_BATCH_NOTE(maxSteps))
      : null,
    seed == null ? null : SUSPENDED_RUN_NOTE(seed),
    isParked(lyr) ? PARKED_RUN_NOTE(lyr) : null,
    lyr?.uncertain_proposal
      ? 'The kitchen stopped before a provider answer was safely journalled; that request may already have completed. Do not automatically resume or restart it. Report the exact accepted draft and uncertainty. An explicit new_run on that draft starts independent work; it may repeat a provider request which already incurred a charge.'
      : null,
    lyr?.resumable
      ? 'The kitchen was interrupted with an exact checkpoint. Call lyric_revise with the same seed or mandate; the accepted lines and proposal journal are carried. Do not rewrite or restart the song.'
      : null,
  ]
    .filter(Boolean)
    .join('\n\n');
  return text ? { parts: [{ text }] } : null;
}

// ── STALE-BRIEF PRUNING (M-197's open half) ──────────────────────────────
// A pure function over the transcript. INVARIANT: the pruned history is the
// original with some lyric_* functionResponse bodies replaced by a verdict
// stub, and possibly the OLDEST whole turns dropped — never a turn among the
// newest `keepTurns`, never the newest result of any lyric tool (that is
// where the pending question, the latest grade and the brief being written
// to live), never a recipe/workspace result (standing rule 1: the two
// families do not touch), never a user message, a model part or a
// functionCall of a surviving turn, and every functionCall keeps its
// functionResponse (Gemini rejects an orphan on the next request).
//
// The verdict fields survive in the stub so the model can still read what
// an earlier fold DECIDED (exit code, stop reason, answers on record); what
// goes is the presentation block and the report — the brief for a question
// the model already answered, the rendered song a later result superseded.
const PRUNED_FAMILY = /^lyric_/;
const STUB_FIELDS = [
  'exit_code',
  // The repeat guard's key (BB8 Q1): a stubbed revise is still recognised.
  'repeat_key',
  'status',
  'kind',
  'meaning',
  'banned_pairs',
  'loop_stop_reason',
  'loop_rounds',
  'loop_unresolved',
  // M-186: a whole-only exit 3 carries loop_unresolved 0 and its cause here;
  // a stub that dropped it would be the fifth carrier that lost the cause.
  'loop_whole_flag_codes',
  'answers_on_record',
];
const PRUNED_NOTE =
  'folded result pruned from the transcript: a later result of this tool superseded it; ' +
  'the verdict fields are kept, the brief and report are not';

function isUserText(entry) {
  return entry?.role === 'user' && (entry.parts || []).some((p) => typeof p?.text === 'string');
}

function stubResponse(fr) {
  const src =
    fr.response && typeof fr.response === 'object' && !Array.isArray(fr.response)
      ? fr.response
      : {};
  // A two-block result keeps its verdict under `verdict`; a one-block
  // result IS the verdict. An error result is short and stays as it is.
  if ('error' in src) return null;
  const from = src.verdict && typeof src.verdict === 'object' ? src.verdict : src;
  const stub = { pruned: PRUNED_NOTE };
  for (const k of STUB_FIELDS) if (from[k] !== undefined) stub[k] = from[k];
  return { ...fr, response: stub };
}

/**
 * Prune folded lyric results the model has already acted on.
 * @param {Array} contents the prior transcript (Gemini contents[])
 * @param {{keepTurns?:number, maxBytes?:number}} opts
 * @returns {Array} a new array; entries are shared where untouched
 */
// THE IN-TURN STUB (M-228, round 14's named wall). pruneHistory stubs a
// superseded lyric result only in turns OLDER than the newest, so inside one
// turn every fold's brief rode every later hop: round 12 re-sent twelve
// superseded briefs on hop 14 and handed back a 328 KB transcript; round 14
// carried 213–282 KB after each turn and its turn 6 died on three 502s. This
// pass stubs a lyric_* functionResponse anywhere in the transcript once a
// LATER result of the same tool exists — the model has already acted on it,
// and the newest result of each tool (the pending question, the latest
// grade) stays verbatim. Same stub, same note, same idempotence as
// pruneHistory; model parts (and their thoughtSignatures) are untouched.
// Applied in place between hops so the next request carries only what the
// model still needs, and the handed-back history is already stubbed.
function stubSupersededInPlace(contents) {
  if (!Array.isArray(contents) || !contents.length) return 0;
  const newest = new Map();
  contents.forEach((entry, i) => {
    for (const p of entry?.parts || []) {
      const name = p?.functionResponse?.name;
      if (typeof name === 'string' && PRUNED_FAMILY.test(name)) newest.set(name, i);
    }
  });
  let stubbed = 0;
  contents.forEach((entry, i) => {
    if (entry?.role !== 'user') return;
    let changed = false;
    const parts = (entry.parts || []).map((p) => {
      const fr = p?.functionResponse;
      if (!fr || !PRUNED_FAMILY.test(fr.name || '') || newest.get(fr.name) === i) return p;
      if (fr.response && fr.response.pruned === PRUNED_NOTE) return p;
      const s = stubResponse(fr);
      if (!s) return p;
      changed = true;
      stubbed += 1;
      return { ...p, functionResponse: s };
    });
    if (changed) contents[i] = { ...entry, parts };
  });
  return stubbed;
}

function pruneHistory(contents, { keepTurns = 1, maxBytes = 200_000 } = {}) {
  if (!Array.isArray(contents) || !contents.length) return contents;
  // Turns: each user TEXT entry opens one; tool responses ride on `user`
  // entries too but carry no text, so they stay inside the turn they answer.
  const turns = [];
  for (const entry of contents) {
    if (isUserText(entry) || !turns.length) turns.push([]);
    turns[turns.length - 1].push(entry);
  }
  const firstKept = Math.max(0, turns.length - Math.max(0, keepTurns));
  // The newest result per lyric tool, by position, is kept verbatim.
  const newest = new Map();
  contents.forEach((entry, i) => {
    for (const p of entry?.parts || []) {
      const name = p?.functionResponse?.name;
      if (typeof name === 'string' && PRUNED_FAMILY.test(name)) newest.set(name, i);
    }
  });
  let index = 0;
  const pruned = turns.map((turn, t) =>
    turn.map((entry) => {
      const i = index++;
      if (t >= firstKept || entry?.role !== 'user') return entry;
      let changed = false;
      const parts = (entry.parts || []).map((p) => {
        const fr = p?.functionResponse;
        if (!fr || !PRUNED_FAMILY.test(fr.name || '') || newest.get(fr.name) === i) return p;
        if (fr.response && fr.response.pruned === PRUNED_NOTE) return p;
        const stubbed = stubResponse(fr);
        if (!stubbed) return p;
        changed = true;
        return { ...p, functionResponse: stubbed };
      });
      return changed ? { ...entry, parts } : entry;
    })
  );
  // The byte ceiling: drop the OLDEST whole turns, never the newest keepTurns.
  let start = 0;
  const bytes = (from) => JSON.stringify(pruned.slice(from).flat()).length;
  while (start < firstKept && bytes(start) > maxBytes) start++;
  return pruned.slice(start).flat();
}

/**
 * Run one user turn to completion: the model calls tools until it answers.
 *
 * @returns {{reply:string, history:Array, workspace:object|null,
 *            lyric:{seed:number,state:string}|null, calls:Array,
 *            usage:object, cost:number|null, stopped:string|null}}
 *   `history` is the full contents[] to hand back on the next turn — model parts
 *   are appended VERBATIM, which is what preserves Gemini 3's thoughtSignatures
 *   across hops (dropping them degrades multi-step tool use).
 *   `lyric` is the carried revise state: the record the last state-bearing tool
 *   result returned, keyed on the seed it was returned FOR, so a call about a
 *   different seed starts a fresh run instead of inheriting a stale record.
 */
const declaresFormat = (surface, name) =>
  !!(
    (surface.tools || []).find((t) => t.name === name)?.inputSchema?.properties?.format ||
    (surface.declarations || []).find((d) => d.name === name)?.parameters?.properties?.format
  );
// THE LINES SENT FOR CHECKING ARE THE LINES THE WRITER TYPED (the owner's
// ruling of 29 Nov 2026 on the front-door faults). In a conversation about
// lyrics the visitor supplied (phase 'edit'), the model types the lines it
// sends to these three tools, and a line it changed, swapped, repeated or left
// out was checked as if the visitor had written it. The rows of such a call,
// read as the tool reads them, must be one unbroken run, in order, of the rows
// of ONE source: everything the visitor typed in this conversation, read as
// one text; the Lyrics page's document; or a song the service already holds
// for this conversation (lines that passed this check, or that its own writer
// wrote). Anything else is not run and the turn stops (TYPED_STOP). A
// lyric_revise is checked when it opens a run, not when it goes on with the
// run the conversation carries: that call sends the model's rewrite of the
// run's open lines, which the run itself asks for.
const TYPED_LINE_TOOLS = new Set(['lyric_recover', 'lyric_check', 'lyric_revise']);
export const TYPED_STOP = 'LINES_NOT_AS_TYPED';
const TYPED_QUOTE_CHARS = 120;
const rowsAsRead = (rows, form) =>
  normalizeDraftLines(
    rows.map((row) => (typeof row === 'string' ? withoutEdgeMarks(row) : String(row))),
    form
  );
// The rows a gated call sends, or null when it sends none of its own (a
// lyric_revise that leaves its draft to the carried run).
function typedRowsSent(name, args, form) {
  const field = name === 'lyric_revise' ? 'draft' : 'lines';
  if (Array.isArray(args[field])) return rowsAsRead(args[field], form);
  if (typeof args[`${field}_text`] === 'string')
    return rowsAsRead(textRows(args[`${field}_text`]), form);
  return null;
}
// Where the rows first stop being one unbroken run of a source: null when
// they are one, else the 1-based number of the first row that breaks every
// source's run and whether that row is anywhere in any source.
export function typedMismatch(sent, sources) {
  let best = 0;
  for (const source of sources)
    for (let start = 0; start < source.length; start++) {
      let n = 0;
      while (n < sent.length && start + n < source.length && source[start + n] === sent[n]) n++;
      if (n === sent.length) return null;
      best = Math.max(best, n);
    }
  const row = sent[best];
  return { line: best + 1, text: row, typed: sources.some((source) => source.includes(row)) };
}
const typedQuote = (text) =>
  text.length > TYPED_QUOTE_CHARS ? `${text.slice(0, TYPED_QUOTE_CHARS)}…` : text;
// What the visitor reads: no tool names, the line by its number among the
// lines sent, and what to do.
export function typedStopReply({ line, text, typed }) {
  return (
    `Nothing was checked: the lines sent for checking are not the lines you typed. ` +
    (typed
      ? `Line ${line}, "${typedQuote(text)}", is a line you typed, but not after the line before it: ` +
        `the lines were reordered, repeated or one was left out. `
      : `Line ${line} was sent as "${typedQuote(text)}", which you did not type. `) +
    'Send the lyrics again exactly as you want them checked. A section name in square brackets, ' +
    'like [Chorus], on a line of its own is not read as a line.'
  );
}

export async function runTurn({
  // KITCHEN COOKS (M-254): who answers a revise question on this surface —
  // the declared default, overridable per call so a test drives both
  // surfaces without touching the process environment.
  writer = chatWriter(),
  apiKey,
  model = DEFAULT_MODEL,
  surface,
  callTool,
  history = [],
  workspace = null,
  lyric = null,
  task = null,
  userText,
  thinking = DEFAULT_THINKING,
  limits = LIMITS,
  retries = 0,
  retryStatuses = RETRY_ALL,
  rateLimit = null,
  signal,
  onEvent,
  onCheckpoint,
  budget = requestContext()?.budget,
  clock = () => performance.now(),
}) {
  // THE ONE ASSEMBLY SITE. The prior transcript is pruned here and the
  // pruned transcript is what goes back in the envelope, so a fold is
  // stubbed once and stays stubbed — pruneHistory is idempotent.
  // The trusted host owns task identity. Copy before updating workflow facts;
  // model arguments can never change this record or its authorization.
  task = task ? structuredClone(task) : null;
  workflowFor(task);
  const completedSteps = new Set(task?.completedSteps || []);
  if (task) {
    task.turns = (task.turns || 0) + 1;
    task.instructions = [...(task.instructions || []), userText];
  }
  const reviewContext =
    task?.domain === 'lyrics' && task.phase === 'edit' && task.lyric_context?.intent === 'review'
      ? task.lyric_context
      : null;
  const checkProperties =
    (surface.tools || []).find((t) => t.name === 'lyric_check')?.inputSchema?.properties ||
    (surface.declarations || []).find((t) => t.name === 'lyric_check')?.parameters?.properties ||
    {};
  const uncheckedDeclarations = reviewContext
    ? Object.keys(reviewContext.declarations).filter((key) => !Object.hasOwn(checkProperties, key))
    : [];
  let reviewLines = null;
  let reviewParagraphText;
  // A review whose page declarations lyric_check would refuse (no scheme, no
  // groups and no returns; or a scheme and groups together: the tool's own
  // rule) gives it nothing to judge, and a model retrying the refusal would
  // spend a paid hop each time. Recovery still runs; the first check is
  // answered here, not dispatched, and ends the turn.
  const reviewMandateProblem = (() => {
    if (!reviewContext) return null;
    const d = reviewContext.declarations || {};
    const hasScheme = d.scheme != null && d.scheme !== '';
    const hasGroups = d.groups != null && d.groups !== '';
    if (hasScheme && hasGroups) return REVIEW_MANDATE_CONFLICT;
    if (!hasScheme && !hasGroups && !d.returns && !d.catalog_form) return REVIEW_NO_MANDATE;
    return null;
  })();
  // A review turn also ends when it cannot progress: a check asked for after
  // recovery failed, or a second hop in which nothing ran (only refusals or a
  // failed recovery). Each refusal is recorded once per turn, however often
  // the model repeats it. 'mandate' | 'stalled' | false.
  let reviewHalted = false;
  // The first gated call whose lines were not typed (TYPED_STOP), and the
  // songs this turn's tools returned, which a later call may check again.
  let typedHalt = null;
  const typedHeld = [];
  let reviewStalls = 0;
  let reviewRecoverFailed = false;
  const reviewRefusals = new Set();
  let assessment = null;
  let artifact = task?.artifact ? { ...task.artifact, certified: false } : null;
  let recoveredDelivery = null;
  if (task?.artifact) task.artifact = artifact;
  // /chat supplies only its verified task (or a fresh whitelisted task).
  // Import legacy receipts BEFORE trimming, then carry keys independently of
  // the model transcript. Existing history still supplies richer reply text.
  const retainedReviseKeys = new Set(
    (Array.isArray(task?.completed_revise_keys) ? task.completed_revise_keys : [])
      .filter((key) => typeof key === 'string' && /^[a-f0-9]{32}$/.test(key))
      .slice(0, MAX_COMPLETED_REVISE_KEYS)
  );
  const revisesDone = completedRevises(history);
  for (const key of revisesDone.keys()) {
    if (retainedReviseKeys.size >= MAX_COMPLETED_REVISE_KEYS) break;
    retainedReviseKeys.add(key);
  }
  for (const key of retainedReviseKeys)
    if (!revisesDone.has(key))
      revisesDone.set(key, { where: 'an earlier turn of this conversation' });
  const saveReviseKeys = () => {
    if (task && retainedReviseKeys.size) task.completed_revise_keys = [...retainedReviseKeys];
  };
  saveReviseKeys();
  const prior = limits.pruneFolded
    ? pruneHistory(history, { keepTurns: limits.pruneKeepTurns, maxBytes: limits.pruneMaxBytes })
    : history;
  const contents = [...prior, { role: 'user', parts: [{ text: userText }] }];
  let safeHistory = [...contents];
  let safeWorkspace = workspace;
  let safeLyric = lyric;
  const usage = {
    promptTokens: 0,
    candidatesTokens: 0,
    thoughtsTokens: 0,
    requests: 0,
    providerAttempts: 0,
    retries: 0,
    malformedRetries: 0,
    kitchenUsd: 0,
    kitchenUnpriced: false,
    // Revise work this request admitted (BB8 Q1). reviseDispatched counts
    // every lyric_revise sent to the tool, before it runs, whatever its
    // outcome; reviseUnreported is the part of those that failed or did not
    // report its writer calls, so writerCallsReported is a floor, not a
    // total. reviseRepeated counts repeats answered without dispatch. Paid
    // writer spend itself is admitted call by call by the operation budget.
    reviseDispatched: 0,
    reviseUnreported: 0,
    writerCallsReported: 0,
    reviseRepeated: 0,
  };
  const calls = [];
  let malformed = 0;
  // WHAT THE MALFORMED HOP CONTAINED (M-221). Gemini puts the text of a call
  // it could not parse in the candidate's `finishMessage`; the re-ask (M-219)
  // threw the whole hop away, so nine malformed turns were banked in round
  // 11 and not one row could say WHAT was malformed. One entry per malformed
  // hop, head-truncated, whether or not the re-ask then landed a call.
  const malformedHops = [];
  let ws = workspace;
  // M-233 (round 19): a PARKED record has no state string and was dropped
  // here at the turn boundary — the park was carried out of turn 1 and
  // thrown away at the top of turn 2, which then sent a draft-less call,
  // moved a declaration, planned again and restarted the run. A record is
  // carried when it is suspended (state) OR parked.
  let lyr =
    lyric &&
    (typeof lyric.state === 'string' ||
      lyric.parked === true ||
      typeof lyric.checkpoint === 'string')
      ? lyric
      : null;
  let stopped = null;
  let stoppedDetail = null;
  let reply = '';
  const recipeTurn = task?.domain === 'recipe';
  // The tradition rows this turn's own search_catalog calls returned, in the
  // order seen — what the server seeds from if the turn ends with no recipe.
  const traditionHits = [];
  let hopsTaken = 0;
  // Whether THIS turn landed an edit on the workspace it ends with: a later
  // start_recipe replaces the edited workspace, so it clears this again.
  let editedThisTurn = false;

  const body = {
    contents,
    tools: [{ functionDeclarations: surface.declarations }],
    toolConfig: { functionCallingConfig: { mode: 'AUTO' } },
    generationConfig: {
      temperature: limits.temperature,
      maxOutputTokens:
        task?.domain === 'lyrics' ? lyricOutputTokensOf(limits) : limits.maxOutputTokens,
      ...(thinking ? { thinkingConfig: thinking } : {}),
    },
  };

  // A THROW MID-TURN CARRIES WHAT WAS SPENT (2026-09-01, triage finding
  // C28 / `MISSING.md` M-197): only 5xx is retried, so a 429 on hop N
  // threw hops 1..N-1 away and the spend counter never saw them — every
  // billed hop before the throw was uncounted. The error now carries the
  // partial `usage` and the calls made, and `chat.js` charges it in its
  // catch before replying.
  const turnStartedAt = clock();
  const deadline = limits.maxTurnMs > 0 ? turnStartedAt + limits.maxTurnMs : Infinity;
  const controller = new AbortController();
  const abortFromCaller = () => controller.abort(signal.reason || new Error('CANCELLED'));
  if (signal?.aborted) abortFromCaller();
  else signal?.addEventListener('abort', abortFromCaller, { once: true });
  const expire = () =>
    controller.abort(Object.assign(new Error('Turn deadline reached'), { code: 'MAX_TURN_MS' }));
  const timer = Number.isFinite(deadline)
    ? setTimeout(expire, Math.max(0, deadline - clock()))
    : null;
  const turnSignal = controller.signal;
  const totalCost = () => {
    const outer = costOf(usage, model);
    if (outer === null || usage.kitchenUnpriced) return null;
    const accounted = budget?.snapshot?.();
    return Math.max(
      outer + usage.kitchenUsd,
      accounted ? accounted.usd + accounted.reservedUsd : 0
    );
  };
  const interruption = (hops) => {
    if (clock() >= deadline && !turnSignal.aborted) expire();
    if (!turnSignal.aborted) return false;
    stopped = turnSignal.reason?.code === 'MAX_TURN_MS' ? 'MAX_TURN_MS' : 'CANCELLED';
    stoppedDetail = {
      ms: Math.max(0, clock() - turnStartedAt),
      cap: limits.maxTurnMs,
      hops,
      maxSteps: limits.maxSteps,
    };
    return true;
  };
  // THE SERVER'S FINISH FOR A RECIPE TURN (see the recipe block after the
  // loop). One deterministic tool call through the same `callTool` the model's
  // calls take — the connector renders it, host format and character ceiling
  // applied — recorded on `calls` as `by_server` so no transcript mistakes it
  // for the model's. Null when nothing can be made: no workspace and no
  // tradition in this turn's searches, or the tool refused.
  const finishRecipe = async () => {
    const format = task.format || 'rich';
    const maxChars = task.maxChars ?? 1000;
    let name, args, action;
    let tradition = null;
    if (ws) {
      name = 'render_recipe';
      action = 'render';
      args = { format, max_chars: maxChars };
    } else {
      // Best first: the highest search score, the earliest seen on a tie —
      // the genre the model looked up before anything else it searched.
      const best = [...traditionHits].sort((a, b) => b.matched - a.matched || a.seen - b.seen)[0];
      if (!best) return null;
      name = 'start_recipe';
      action = 'seed';
      tradition = best.id;
      args = { traditions: [best.id], format, max_chars: maxChars };
    }
    let result;
    try {
      // A turn the wall clock ended has an aborted signal and no time left;
      // the render is local and gets a short budget of its own.
      const remainingMs = Math.max(RECIPE_FINISH_MS, deadline - clock());
      result = await callTool(name, ws ? { ...args, [WORKSPACE_PROPERTY]: ws } : { ...args }, {
        signal: turnSignal.aborted ? AbortSignal.timeout(RECIPE_FINISH_MS) : turnSignal,
        task,
        budget,
        remainingMs,
        deadlineMs: Number.isFinite(remainingMs) ? Date.now() + remainingMs : undefined,
      });
    } catch (err) {
      result = {
        isError: true,
        content: [{ type: 'text', text: `Error: ${err?.message || 'tool call failed'}` }],
      };
    }
    let payload = null;
    try {
      payload = JSON.parse(result?.content?.[0]?.text ?? '');
    } catch {
      payload = null;
    }
    const ok =
      !result?.isError && typeof payload?.recipe === 'string' && payload.recipe.length <= maxChars;
    calls.push({
      name,
      args: ws ? { ...args, [WORKSPACE_PROPERTY]: '<injected>' } : args,
      isError: !ok,
      by_server: true,
      draft_carried: false,
      declarations_carried: false,
      error: ok ? null : (result?.content?.[0]?.text ?? 'no recipe returned'),
      cards: ok ? (payload.cards ?? null) : null,
      recipe: ok ? payload.recipe : null,
      ...loopFields(null),
    });
    if (onEvent) onEvent({ type: 'tool', name, isError: !ok, by_server: true });
    if (!ok) return null;
    if (payload.workspace) ws = payload.workspace;
    if (action === 'seed') {
      task.customized = false;
      editedThisTurn = false;
    }
    return {
      recipe: payload.recipe,
      finish: {
        by: 'server',
        action,
        ...(tradition ? { tradition } : {}),
        applied: editedThisTurn,
        customized: !!task.customized,
      },
    };
  };
  try {
    // No step limit unless the caller declares one (`limits.maxSteps`); the
    // live chat declares none.
    for (let step = 0; limits.maxSteps == null || step < limits.maxSteps; step++) {
      if (interruption(step)) break;
      body.contents = contents;
      // Rebuilt per hop from the LIVE carried state (M-158): `lyr` moves when
      // a harvest lands mid-turn, and the reminder must move with it.
      const si = buildSystemInstruction(surface, lyr, task, limits.maxSteps);
      // Per hop, like the reminder: the record can appear mid-turn (M-226).
      body.tools = [
        {
          functionDeclarations: taskDeclarations(declarationsFor(surface, lyr, writer), task),
        },
      ];
      body.toolConfig = { functionCallingConfig: { mode: 'AUTO' } };
      const hopSi = si;
      if (hopSi) body.systemInstruction = hopSi;
      else delete body.systemInstruction;
      hopsTaken = step + 1;
      let json;
      try {
        json = await generate({
          apiKey,
          model,
          body,
          signal: turnSignal,
          retries,
          retryStatuses,
          rateLimit,
          budget,
          beforeRequest: () => {
            if (clock() >= deadline) expire();
          },
          // A retried request spent a slot of the key's quota whether or not it
          // was billed tokens; the count is the record (M-197, M-168).
          onDispatch: () => {
            usage.providerAttempts += 1;
          },
          onRetry: (r) => {
            usage.requests += 1;
            usage.retries += 1;
            if (onEvent) onEvent({ type: 'retry', ...r });
          },
        });
      } catch (err) {
        // A TURN THAT HAS ALREADY MADE CALLS IS RETURNED, NOT THROWN AWAY
        // (M-232, round 18): turn 0's second attempt folded six answers over
        // ten hops and a Gemini 503 on hop eleven threw all six away — the
        // driver's retry re-sent the turn from the previous envelope. When
        // the upstream dies AFTER a hop that made calls, the turn ends here:
        // the calls stand, the carried record stands, and the transcript is
        // closed with a model-role note so the next user message continues
        // it. A failure before any call still throws (nothing to keep) and
        // an aborted request throws (the client is gone).
        // A 429 keeps throwing whatever the hop: its Retry-After is the
        // driver's pacing signal (M-229) and its usage rides the error
        // (M-197's pin); the bounded in-hop retry has already absorbed a
        // short one. The partial return is for the engine dying (5xx, a
        // dropped socket), which no wait cures within the turn.
        if (interruption(step + 1)) break;
        if (
          err?.code === 'MAX_TURN_COST' ||
          err?.code === 'DAILY_BUDGET' ||
          err?.code === 'UNPRICED_MODEL' ||
          err?.code === 'ACCOUNTING_UNAVAILABLE'
        ) {
          stopped = err.code;
          stoppedDetail = { detail: err.message, hops: step, maxSteps: limits.maxSteps };
          break;
        }
        if (!calls.length) throw err;
        const status = Number.isFinite(err?.status) ? err.status : null;
        stopped = `UPSTREAM_${status ?? 'ERROR'}`;
        stoppedDetail = {
          status,
          retry_after_ms: Number.isFinite(err?.retryAfterMs) ? err.retryAfterMs : null,
          detail: String((err && err.message) || err).slice(0, 300),
          hops: step + 1,
          calls: calls.length,
          maxSteps: limits.maxSteps,
        };
        contents.push({
          role: 'model',
          parts: [
            {
              text:
                `(the engine was interrupted here — upstream ${status ?? 'error'}; ` +
                'the tool calls above stand and the run continues from them)',
            },
          ],
        });
        if (onEvent) onEvent({ type: 'stopped', reason: stopped, status });
        break;
      }
      addUsage(usage, json?.usageMetadata);
      const candidate = json?.candidates?.[0];
      const rawParts = candidate?.content?.parts;
      const parts = Array.isArray(rawParts)
        ? rawParts.filter(
            (p) =>
              p &&
              typeof p === 'object' &&
              ((typeof p.text === 'string' && p.text.length > 0) ||
                (p.functionCall &&
                  typeof p.functionCall.name === 'string' &&
                  p.functionCall.name.length > 0))
          )
        : [];
      const functionCalls = parts.filter((p) => p.functionCall).map((p) => p.functionCall);

      // THE MALFORMED-CALL RE-ASK (MALFORMED_CALL_RETRY, M-219). Nothing of
      // this hop is kept: the parts are the broken call, and appending them
      // would hand the model its own mistake as context. The re-ask is the
      // identical request, counted as a hop and a request.
      if (
        candidate?.finishReason === 'MALFORMED_FUNCTION_CALL' &&
        !functionCalls.length &&
        malformed < MALFORMED_CALL_RETRY.retries
      ) {
        malformed += 1;
        usage.malformedRetries += 1;
        const finishMessage = malformedText(candidate);
        malformedHops.push({ hop: step + 1, attempt: malformed, reasked: true, finishMessage });
        if (onEvent) onEvent({ type: 'malformed', attempt: malformed, finishMessage });
        if (step === limits.maxSteps - 1) stopped = 'MAX_STEPS';
        continue;
      }

      if (
        !parts.length ||
        !parts.some(
          (p) => p.functionCall || (typeof p.text === 'string' && p.text.trim() && !p.thought)
        )
      ) {
        stopped =
          candidate?.finishReason === 'MALFORMED_FUNCTION_CALL'
            ? 'MALFORMED_FUNCTION_CALL'
            : json?.promptFeedback?.blockReason
              ? 'PROVIDER_BLOCKED'
              : 'INVALID_PROVIDER_RESPONSE';
        stoppedDetail = {
          reason:
            json?.promptFeedback?.blockReason ||
            candidate?.finishReason ||
            'No usable candidate content',
          malformedRetries: malformed,
          retriesAllowed: MALFORMED_CALL_RETRY.retries,
          hops: step + 1,
          maxSteps: limits.maxSteps,
          ...(stopped === 'MALFORMED_FUNCTION_CALL'
            ? { finishMessage: malformedText(candidate) }
            : {}),
        };
        if (stopped === 'MALFORMED_FUNCTION_CALL')
          malformedHops.push({
            hop: step + 1,
            attempt: malformed + 1,
            reasked: false,
            finishMessage: malformedText(candidate),
          });
        break;
      }
      // Verbatim, including thoughtSignature; never persist an empty model turn.
      contents.push({ role: 'model', parts });

      if (!functionCalls.length) {
        if (interruption(step + 1)) break;
        reply = parts
          .filter((p) => typeof p.text === 'string' && !p.thought)
          .map((p) => p.text)
          .join('');
        // MAX_TOKENS with no text is a truncated answer, not an answer.
        if (candidate?.finishReason && candidate.finishReason !== 'STOP') {
          stopped = candidate.finishReason;
          if (stopped === 'MALFORMED_FUNCTION_CALL') {
            // The re-asks were spent and the model still could not call: say
            // how many, so a transcript row reads as "re-asked twice, then
            // gave up" and not as a bare label (M-219; C11's rule) — and
            // say WHAT it tried to call (M-221), which is the only evidence
            // a malformed turn leaves.
            const finishMessage = malformedText(candidate);
            malformedHops.push({
              hop: step + 1,
              attempt: malformed + 1,
              reasked: false,
              finishMessage,
            });
            stoppedDetail = {
              malformedRetries: malformed,
              retriesAllowed: MALFORMED_CALL_RETRY.retries,
              hops: step + 1,
              maxSteps: limits.maxSteps,
              finishMessage,
            };
          }
        }
        break;
      }

      const responses = [];
      let hopProgress = false;
      let hopStalled = false;
      let workerProgressSuperseded = false;
      for (const fc of functionCalls) {
        workerProgressSuperseded = false;
        const args = { ...(fc.args || {}) };
        if (typedHalt) {
          const error = `Not run: this turn stopped (${TYPED_STOP}) before this call.`;
          calls.push({ name: fc.name, args, isError: true, not_run: true, error });
          responses.push({
            functionResponse: toFunctionResponse(fc.name, fc.id, {
              isError: true,
              content: [{ type: 'text', text: error }],
            }),
          });
          continue;
        }
        const recoveryOnly = isRecoveryOnly(fc.name, args);
        if (recoveryOnly) {
          const wire = recoveryWire(args, lyr);
          // Recovery takes the wire and nothing else (recoverContinuationOnly).
          if (wire) {
            for (const k of Object.keys(args))
              if (k !== 'recover_only' && k !== 'recovery_part') delete args[k];
            Object.assign(args, wire);
          }
        }
        let result;
        // Review authority belongs to the signed page context, never to model arguments.
        // Recover owns source numbering; a derived rhyme web cannot replace declarations.
        if (reviewContext) {
          const allowed = fc.name === 'lyric_recover' || (fc.name === 'lyric_check' && reviewLines);
          if (!allowed) {
            const error =
              fc.name === 'lyric_check' && reviewRecoverFailed
                ? 'Review only: the committed document could not be recovered, so it cannot be checked. Report that the review is incomplete.'
                : 'Review only: recover the committed document, then check it. Rewriting is not authorized.';
            result = { isError: true, content: [{ type: 'text', text: error }] };
            if (!reviewRefusals.has(fc.name + '\n' + error))
              calls.push({ name: fc.name, args, isError: true, not_run: true, error });
            reviewRefusals.add(fc.name + '\n' + error);
            hopStalled = true;
            if (fc.name === 'lyric_check' && reviewRecoverFailed) reviewHalted ||= 'stalled';
            responses.push({ functionResponse: toFunctionResponse(fc.name, fc.id, result) });
            continue;
          }
          for (const key of Object.keys(args)) delete args[key];
          if (fc.name === 'lyric_recover') {
            args.lines_text = reviewContext.document;
            for (const key of [
              'fallback',
              'lexicon_supplement',
              'lexicon_supplement_sha256',
              'pronunciations',
              'voices',
            ])
              if (reviewContext.declarations[key] !== undefined)
                args[key] = reviewContext.declarations[key];
          } else {
            for (const [key, value] of Object.entries(reviewContext.declarations))
              if (Object.hasOwn(checkProperties, key)) args[key] = value;
            if (reviewContext.declarations.catalog_form === 'prose-poem')
              args.lines_text = reviewParagraphText;
            else args.lines = [...reviewLines];
            if (reviewMandateProblem) {
              const error = reviewMandateProblem;
              result = { isError: true, content: [{ type: 'text', text: error }] };
              // One row however many checks the model asked for in this hop.
              if (!reviewRefusals.has(fc.name + '\n' + error))
                calls.push({ name: fc.name, args, isError: true, not_run: true, error });
              reviewRefusals.add(fc.name + '\n' + error);
              reviewHalted = 'mandate';
              assessment = {
                status: 'input',
                certified: false,
                binding: reviewContext.binding,
                coverage: {
                  certified: false,
                  obligations: [
                    { id: 'declaration:mandate', status: 'refused', reason: error },
                    ...uncheckedDeclarations.map((key) => ({
                      id: `declaration:${key}`,
                      status: 'refused',
                      reason: `The declaration ${key} is preserved in the request but lyric_check does not support judging it.`,
                    })),
                  ],
                },
                standing: [],
              };
              responses.push({ functionResponse: toFunctionResponse(fc.name, fc.id, result) });
              continue;
            }
          }
        }
        const pageSelection = task?.lyric_context?.declarations;
        if (!recoveryOnly && pageSelection?.catalog_form && FORM_TOOLS.has(fc.name)) {
          // A selection committed on the Lyrics page owns this task's structure.
          // Preserve it even when the model omits it or proposes another form.
          delete args.form;
          for (const key of CATALOG_FIELDS) {
            if (pageSelection[key] !== undefined) args[key] = pageSelection[key];
            else delete args[key];
          }
        }
        if (task && (task.domain === 'lyrics') !== fc.name.startsWith('lyric_')) {
          result = {
            isError: true,
            content: [
              {
                type: 'text',
                // Name the next step: what this task can call, and that the
                // other domain is a task the user starts, not one the model can.
                text:
                  `REFUSED: ${fc.name} is outside the active ${task.domain} task. ` +
                  `This task's tools are ${body.tools[0].functionDeclarations
                    .map((d) => d.name)
                    .join(', ')}; ` +
                  (task.domain === 'lyrics'
                    ? 'a recipe needs a Recipe task, which the user starts.'
                    : 'lyrics need a Lyrics task, which the user starts.'),
              },
            ],
          };
          calls.push({
            name: fc.name,
            args,
            isError: true,
            not_run: true,
            error: result.content[0].text,
          });
          responses.push({ functionResponse: toFunctionResponse(fc.name, fc.id, result) });
          continue;
        }
        // The host fixes a recipe task's format, set only on a tool that
        // declares `format`: the connector refuses an argument a tool does not
        // declare, so stamping it on search_catalog refused every recipe-turn
        // search. A model that sends another format is still rendered in the
        // host's format, and told so rather than left to believe it.
        let formatNote = null;
        if (task?.domain === 'recipe' && declaresFormat(surface, fc.name)) {
          const host = task.format || 'rich';
          if (args.format !== undefined && args.format !== host)
            formatNote = `format ${JSON.stringify(String(args.format))} is not offered in this chat; the recipe was rendered ${host}, this task's only recipe format.`;
          args.format = host;
        }
        const spent = totalCost();
        const overCost = limits.maxTurnUsd > 0 && (spent === null || spent >= limits.maxTurnUsd);
        if (stopped || interruption(step + 1) || overCost) {
          if (!stopped) {
            stopped = spent === null ? 'UNPRICED_MODEL' : 'MAX_TURN_COST';
            stoppedDetail = {
              usd: spent,
              cap: limits.maxTurnUsd,
              hops: step + 1,
              maxSteps: limits.maxSteps,
            };
          }
          result = {
            isError: true,
            content: [
              { type: 'text', text: `Not run: ${stopped}; continue from the returned record.` },
            ],
          };
          calls.push({
            name: fc.name,
            args,
            isError: true,
            error: result.content[0].text,
            not_run: true,
          });
          responses.push({ functionResponse: toFunctionResponse(fc.name, fc.id, result) });
          continue;
        }
        if (surface.workspaceTools.has(fc.name)) {
          if (!ws) {
            // Not an exception: the model can fix this itself by seeding first,
            // and telling it so costs one short string.
            result = {
              isError: true,
              content: [
                {
                  type: 'text',
                  text: 'Error: no recipe yet — call start_recipe first, then edit it.',
                },
              ],
            };
            calls.push({ name: fc.name, args, isError: true, injectedWorkspace: false });
            responses.push({ functionResponse: toFunctionResponse(fc.name, fc.id, result) });
            continue;
          }
          args[WORKSPACE_PROPERTY] = ws;
        }
        // Inject the carried revise state, KEYED ON THE SEED: a call about the
        // seed the record belongs to continues that run; any other seed is a
        // different song and starts clean. No carried state is not an error the
        // way an absent workspace is — the FIRST lyric_revise call of a song
        // legitimately has none, and the tool itself refuses an `answer` with
        // no state, in its own words.
        // M-229: a call that wanders off a suspended run is answered by the
        // connector, never sent to the harness.
        if (
          !recoveryOnly &&
          !args.new_run &&
          surface.stateTools?.has(fc.name) &&
          lyr?.decl?.catalog_form &&
          (args.seed === undefined || args.seed === lyr.decl.seed) &&
          (args.catalog_form === undefined || args.catalog_form === lyr.decl.catalog_form)
        ) {
          // The form and its choices belong to the carried run. Omitted coordinates
          // inherit; an explicit change stays visible to the wander check below.
          for (const key of RUN_KEY_FIELDS)
            if (args[key] === undefined && lyr.decl[key] !== undefined) args[key] = lyr.decl[key];
        }
        if (
          !recoveryOnly &&
          lyr?.resumable &&
          surface.stateTools?.has(fc.name) &&
          stateKey(args) == null
        ) {
          Object.assign(args, lyr.decl);
        }
        const freshRun = !recoveryOnly && surface.stateTools?.has(fc.name) && args.new_run === true;
        const restartingUncertain = lyr?.uncertain_proposal && freshRun;
        if (restartingUncertain && surface.stateTools?.has(fc.name) && stateKey(args) == null) {
          for (const [key, value] of Object.entries(lyr.decl || {}))
            if (args[key] === undefined) args[key] = value;
        }
        // M-234: a draft sent as one string becomes the array the tools take,
        // before any check reads it.
        if (!recoveryOnly && typeof args.draft_text === 'string' && !Array.isArray(args.draft)) {
          args.draft = splitDraftText(args.draft_text, args.catalog_form);
          delete args.draft_text;
        }
        if (
          !recoveryOnly &&
          !reviewContext &&
          task?.domain === 'lyrics' &&
          task.phase === 'edit' &&
          TYPED_LINE_TOOLS.has(fc.name) &&
          // A revise that goes on with the run this conversation carries
          // sends the model's rewrite of that run's open lines, by design
          // (chatContinue asks for it); the run's opening draft was checked.
          !(
            fc.name === 'lyric_revise' &&
            !freshRun &&
            stateKey(args) != null &&
            stateKey(args) === carriedKey(lyr)
          )
        ) {
          const form =
            args.catalog_form ??
            lyr?.decl?.catalog_form ??
            task.lyric_context?.declarations?.catalog_form;
          const sent = typedRowsSent(fc.name, args, form);
          const mismatch =
            sent &&
            typedMismatch(sent, [
              rowsAsRead(
                (task.instructions || []).flatMap((m) => textRows(m)),
                form
              ),
              ...(typeof task.lyric_context?.document === 'string'
                ? [rowsAsRead(textRows(task.lyric_context.document), form)]
                : []),
              ...[lyr?.final_draft, lyr?.draft, artifact?.final_draft, ...typedHeld]
                .filter((song) => Array.isArray(song))
                .map((song) => rowsAsRead(song, form)),
            ]);
          if (mismatch) {
            typedHalt = mismatch;
            const error = typedStopReply(mismatch);
            result = { isError: true, content: [{ type: 'text', text: error }] };
            calls.push({
              name: fc.name,
              args,
              isError: true,
              not_run: true,
              refused_by_connector: true,
              error,
            });
            if (onEvent) onEvent({ type: 'tool', name: fc.name, isError: true, refused: true });
            responses.push({ functionResponse: toFunctionResponse(fc.name, fc.id, result) });
            continue;
          }
        }
        if (
          restartingUncertain &&
          surface.stateTools?.has(fc.name) &&
          args.draft == null &&
          Array.isArray(lyr.final_draft)
        )
          args.draft = lyr.final_draft;
        const wander = freshRun || recoveryOnly ? null : wanderRefusal(lyr, fc.name, args);
        if (wander) {
          if (lyr?.uncertain_proposal) stopped = 'UNCERTAIN_PROPOSAL';
          result = { isError: true, content: [{ type: 'text', text: `Error: ${wander}` }] };
          calls.push({
            name: fc.name,
            args,
            isError: true,
            error: wander,
            refused_by_connector: true,
            draft_carried: false,
            declarations_carried: false,
            cards: null,
            recipe: null,
            ...loopFields(null),
          });
          if (onEvent) onEvent({ type: 'tool', name: fc.name, isError: true, refused: true });
          responses.push({ functionResponse: toFunctionResponse(fc.name, fc.id, result) });
          continue;
        }
        let injectedState = false;
        let injectedDraft = false;
        let injectedDecl = false;
        if (!recoveryOnly && surface.stateTools?.has(fc.name) && !freshRun) {
          if (isParked(lyr) && stateKey(args) != null && stateKey(args) === carriedKey(lyr)) {
            // M-232: a parked run's continuing call carries its own draft
            // (the rewrite) and gets the run's declarations back; nothing
            // else is injected — there is no state and no pending question.
            delete args[STATE_PROPERTY];
            delete args.answer;
            delete args.answers;
            if (lyr.decl && typeof lyr.decl === 'object') {
              for (const k of Object.keys(args)) if (!RUN_ANSWER_FIELDS.has(k)) delete args[k];
              Object.assign(args, lyr.decl);
              injectedDecl = true;
            }
          } else if (lyr && stateKey(args) != null && stateKey(args) === carriedKey(lyr)) {
            args[STATE_PROPERTY] = lyr.state;
            injectedState = true;
            // The carried draft fills an OMITTED draft only (M-221): a draft
            // the model did send is the model's own statement and stands.
            if (args.draft == null && Array.isArray(lyr.draft)) {
              args.draft = lyr.draft;
              injectedDraft = true;
            }
            // The run's own declarations REPLACE whatever the model sent
            // (M-229): the plan is a function of them, and a moved one is a
            // different song the carried draft cannot be graded against.
            if (lyr.decl && typeof lyr.decl === 'object') {
              for (const k of Object.keys(args)) if (!RUN_ANSWER_FIELDS.has(k)) delete args[k];
              Object.assign(args, lyr.decl);
              injectedDecl = true;
            }
          } else {
            // The declaration does not expose `state`, so anything here is
            // model-fabricated; the harness would replay it through verify()
            // and refuse honestly, but a clean first call is the better run.
            delete args[STATE_PROPERTY];
          }
        }
        // KITCHEN COOKS (M-254): on this surface the server's writer answers
        // every revise question. Mechanical, not asked of the model — the
        // interview fields never reach the tool from here.
        if (
          !recoveryOnly &&
          surface.stateTools?.has(fc.name) &&
          !freshRun &&
          carriedKey(lyr) === stateKey(args)
        ) {
          if (typeof lyr?.run_id === 'string') {
            args.run_id = lyr.run_id;
            args.run_revision = lyr.run_revision;
          }
          if (lyr?.resumable && lyr.checkpoint != null) {
            args.checkpoint = lyr.checkpoint;
            delete args.new_run;
            args.draft = lyr.replay_draft ?? lyr.draft;
            injectedDraft = true;
          } else delete args.checkpoint;
          if (args.draft == null && Array.isArray(lyr?.draft)) {
            args.draft = lyr.draft;
            injectedDraft = true;
          }
        }
        if (!recoveryOnly && writer === 'kitchen' && surface.stateTools?.has(fc.name)) {
          args.writer = 'kitchen';
          delete args[STATE_PROPERTY];
          delete args.answer;
          delete args.answers;
        }
        // The Lyrics page's inspection view reads a check's instance evidence
        // out of this chat's reply, and the check leaves that field out unless
        // the call asks (lyric_tools.js, `evidence`). So this chat asks on
        // every check, whatever the model sent.
        if (fc.name === 'lyric_check' && Object.hasOwn(checkProperties, 'evidence'))
          args.evidence = true;
        const creationError = creationRefusal(task, fc.name, args, lyr);
        if (creationError) {
          // The model reads the next call the gate admits (P2 F1); the calls
          // row keeps the gate's own text, which the battery groups by.
          result = {
            isError: true,
            content: [
              { type: 'text', text: withNextCall(creationError, task, lyr, fc.name, args) },
            ],
          };
          calls.push({
            name: fc.name,
            args,
            isError: true,
            not_run: true,
            refused_by_connector: true,
            error: creationError,
          });
          responses.push({ functionResponse: toFunctionResponse(fc.name, fc.id, result) });
          continue;
        }
        // An exact repeat of completed work is answered here, after every
        // carried field is applied and every refusal has spoken, so the key is
        // the work this call would actually dispatch (BB8 Q1).
        const revising = fc.name === 'lyric_revise' && !recoveryOnly;
        const repeatKey = revising && !freshRun ? reviseRepeatKey(fc.name, args) : null;
        // A kitchen resume has no key of its own, but when it FINISHES the
        // work it finished is the original call's: recorded under that key,
        // so the finished run is not started over by a repeat of it.
        const doneKey =
          repeatKey ??
          (revising && !freshRun && args.checkpoint != null
            ? reviseRepeatKey(fc.name, { ...args, checkpoint: undefined })
            : null);
        const earlierRevise = repeatKey ? revisesDone.get(repeatKey) : null;
        const repeatCapacity =
          repeatKey && !earlierRevise && retainedReviseKeys.size >= MAX_COMPLETED_REVISE_KEYS;
        if (earlierRevise || repeatCapacity) {
          const note = earlierRevise
            ? repeatNote(earlierRevise)
            : 'REVISE_RECEIPTS_FULL: this conversation cannot retain another completion receipt. Nothing was run. Start a new conversation for new work; existing checkpoints can still resume.';
          result = { isError: true, content: [{ type: 'text', text: note }] };
          if (earlierRevise) usage.reviseRepeated++;
          calls.push({
            name: fc.name,
            args,
            isError: true,
            not_run: true,
            refused_by_connector: true,
            repeat_of: earlierRevise?.where ?? null,
            error: note,
          });
          if (onEvent) onEvent({ type: 'tool', name: fc.name, isError: true, refused: true });
          responses.push({ functionResponse: toFunctionResponse(fc.name, fc.id, result) });
          continue;
        }
        const linesRefusal = revising && !freshRun ? parkedLinesRefusal(lyr, fc.name, args) : null;
        if (linesRefusal) {
          result = { isError: true, content: [{ type: 'text', text: `Error: ${linesRefusal}` }] };
          calls.push({
            name: fc.name,
            args,
            isError: true,
            not_run: true,
            refused_by_connector: true,
            error: linesRefusal,
          });
          if (onEvent) onEvent({ type: 'tool', name: fc.name, isError: true, refused: true });
          responses.push({ functionResponse: toFunctionResponse(fc.name, fc.id, result) });
          continue;
        }
        // Counted at admission, before the call is sent: a revise that then
        // fails or times out may still have used the writer.
        if (revising) usage.reviseDispatched++;
        // A tool that fails — a timeout, a dropped transport — becomes an
        // ERROR RESULT the model can see and react to, never an exception
        // that kills the whole turn: under the old shape one slow call
        // turned the entire conversation into a bare 502 with the record
        // of every earlier call discarded (flash battery finding #1).
        try {
          const remainingMs = Math.max(0, deadline - clock());
          result = await abortable(
            () =>
              callTool(fc.name, args, {
                signal: turnSignal,
                task,
                budget,
                remainingMs,
                deadlineMs: Number.isFinite(remainingMs) ? Date.now() + remainingMs : undefined,
              }),
            turnSignal,
            limits.cancelGraceMs ?? 1_000
          );
        } catch (err) {
          result = {
            isError: true,
            content: [{ type: 'text', text: `Error: ${err?.message || 'tool call failed'}` }],
          };
        }
        const isError = !!result?.isError;
        // Harvest the workspace on the way past. The model is never shown it, so
        // this is the only place it can be captured.
        let payload = null;
        let lyricVerdict = null;
        let recoveredExport = false;
        {
          try {
            payload = JSON.parse(result?.content?.[0]?.text ?? '');
          } catch {
            payload = null;
          }
          if (!isError && payload && payload.workspace) ws = payload.workspace;
          if (
            recipeTurn &&
            !isError &&
            fc.name === 'search_catalog' &&
            Array.isArray(payload?.items)
          )
            for (const item of payload.items)
              if (item?.type === 'tradition' && typeof item.id === 'string')
                traditionHits.push({
                  id: item.id,
                  matched: Number(item.matched) || 0,
                  seen: traditionHits.length,
                });
          if (!isError && task?.domain === 'recipe') {
            if (fc.name === 'start_recipe') task.customized = editedThisTurn = false;
            if (fc.name === 'edit_recipe') task.customized = editedThisTurn = true;
          }
          // Harvest a lyric verdict the same way: a two-block lyric result
          // carries it in the SECOND block (block 0 is the deliverable,
          // deliberately not JSON); a one-block lyric result IS the verdict.
          // Captured so the page can show the exit code and the banned-pair
          // count on the tool chip whether or not the model relays either —
          // the 2026-08-19 site transcript relayed neither.
          const second = result?.content?.[1]?.text;
          if (second != null) {
            try {
              lyricVerdict = JSON.parse(second);
            } catch {
              lyricVerdict = null;
            }
          }
          if (!lyricVerdict && payload && typeof payload.exit_code === 'number') {
            lyricVerdict = payload;
          }
          if (!isError && TYPED_LINE_TOOLS.has(fc.name))
            for (const song of [
              lyricVerdict?.lines,
              lyricVerdict?.printed_lines,
              lyricVerdict?.final_draft,
            ])
              if (Array.isArray(song) && song.every((row) => typeof row === 'string'))
                typedHeld.push(song);
          if (reviewContext && fc.name === 'lyric_recover') {
            reviewParagraphText = lyricVerdict?.paragraph_text;
            const rows =
              reviewContext.declarations.catalog_form === 'prose-poem' &&
              typeof reviewParagraphText !== 'string'
                ? undefined
                : reviewContext.declarations.catalog_form === 'triadic-line'
                  ? lyricVerdict?.printed_lines
                  : lyricVerdict?.lines;
            reviewLines = !isError && Array.isArray(rows) ? [...rows] : null;
            reviewRecoverFailed = !reviewLines;
            if (reviewLines) hopProgress = true;
            else hopStalled = true;
          }
          if (reviewContext && fc.name === 'lyric_check') {
            hopProgress = true;
            const v = lyricVerdict;
            const refused =
              uncheckedDeclarations.length > 0 ||
              isError ||
              // A refusal with nothing measured. A measured check now also
              // exits 2 when its coverage is incomplete (lyric_tools.js,
              // applyCheckExit); that case is read from `coverage` below, as
              // it was when the check exited 0.
              (v?.exit_code === 2 && v?.findings_measured !== true) ||
              v?.coverage?.refused_obligations?.length > 0 ||
              (v?.coverage?.obligations || []).some((o) => o.status === 'refused');
            const flags = (v?.flags || 0) + (v?.whole_flags || 0);
            assessment = {
              status: refused
                ? 'input'
                : flags > 0
                  ? 'assessed_findings'
                  : v?.coverage?.certified === true &&
                      typeof v?.flags === 'number' &&
                      typeof v?.whole_flags === 'number'
                    ? 'assessed_clear'
                    : 'failed',
              certified: false,
              binding: reviewContext.binding,
              coverage: uncheckedDeclarations.length
                ? {
                    certified: false,
                    obligations: [
                      ...(v?.coverage?.obligations || []),
                      ...uncheckedDeclarations.map((key) => ({
                        id: `declaration:${key}`,
                        status: 'refused',
                        reason: `The declaration ${key} is preserved in the request but lyric_check does not support judging it.`,
                      })),
                    ],
                  }
                : (v?.coverage ?? null),
              standing: v?.standing?.length
                ? v.standing
                : flags > 0
                  ? [`${flags} check findings were reported; consult the tool result.`]
                  : [],
            };
          }
          if (
            recoveryOnly &&
            !isError &&
            payload?.status === 'recovered_artifact' &&
            payload.certified === false &&
            payload.resumable === false &&
            payload.new_run_required === true
          ) {
            // Recovery has no grading exit code. Its tool-authored JSON is the
            // export itself, including exact journal-part instructions.
            lyricVerdict = payload;
            recoveredExport = true;
          }
          // Harvest the revise state the way the workspace is harvested above:
          // the verdict block is the only place it rides, the model is never
          // shown it, and the envelope carries it to the next turn — but ONLY
          // a suspended run is carried; see `carryState`.
          if (
            !recoveryOnly &&
            !isError &&
            fc.name.startsWith('lyric_') &&
            // A check that measured the draft is a completed step whatever
            // its exit: 2 on a check means coverage incomplete, not refused.
            ((lyricVerdict?.exit_code ?? 0) !== 2 ||
              (fc.name === 'lyric_check' && lyricVerdict?.findings_measured === true))
          ) {
            completedSteps.add(fc.name);
            if (task) {
              task.completedSteps = [...completedSteps];
              task.progress = fc.name.replace('lyric_', '');
            }
          }
          recordCreation(task, fc.name, args, lyricVerdict, isError);
          result = withSweepNext(task, fc.name, result, lyr);
          // Under a plan that replaced the task's first plan, the verdict says
          // what this plan is not asked that the first was (#676).
          result = withPlanLineage(task, fc.name, result);
          // Inside the JSON payload, never as a second block: a second block
          // would make block 0 a verbatim "presentation" in toFunctionResponse
          // and hand the model the workspace that path exists to strip.
          if (formatNote && !isError && payload && typeof payload === 'object')
            result = {
              ...result,
              content: [
                {
                  ...result.content[0],
                  text: JSON.stringify({ ...payload, format_note: formatNote }),
                },
                ...result.content.slice(1),
              ],
            };
          if (task?.domain === 'lyrics' && task.phase === 'create' && fc.name === 'lyric_plan') {
            artifact = null;
            task.artifact = null;
          }
          if (
            !recoveryOnly &&
            !reviewContext &&
            task?.domain === 'lyrics' &&
            ['lyric_grade', 'lyric_check', 'lyric_revise'].includes(fc.name)
          ) {
            // A later grade/call invalidates any earlier finish, including an error.
            const presentation =
              typeof lyricVerdict?.presentation_text === 'string'
                ? lyricVerdict.presentation_text
                : null;
            const title =
              (typeof args?.title === 'string' && args.title) ||
              (typeof task?.plan?.args?.title === 'string' && task.plan.args.title) ||
              artifact?.title ||
              null;
            const accepted = artifact;
            artifact = {
              // THE SONG AS RENDERED, finished or not (2026-09-30). Only a
              // finished record carries presentation_text, so an unfinished
              // grade reached the page as bare verdict lines and the page
              // joined them into a headerless song: sections, sizes, bars and
              // meter gone. The rendered block the tool leads with is the song
              // under its headers; certification below still needs the
              // finished presentation, so this changes what is shown, never
              // what is certified.
              text: presentation ?? renderedSong(result),
              interim: !presentation,
              title,
              final_draft: lyricVerdict?.final_draft ?? null,
              status: lyricVerdict?.status ?? 'unfinished',
              draft_fp: lyricVerdict?.draft_fp ?? null,
              final_draft_sha256: lyricVerdict?.final_draft_sha256 ?? null,
              certified:
                !recoveryOnly &&
                !isError &&
                fc.name === 'lyric_revise' &&
                creationQualified(task) &&
                lyricVerdict?.exit_code === 0 &&
                lyricVerdict?.certified === true &&
                !!presentation &&
                Array.isArray(lyricVerdict?.final_draft) &&
                lyricVerdict.final_draft_sha256 ===
                  createHash('sha256')
                    .update(JSON.stringify(lyricVerdict.final_draft))
                    .digest('hex'),
            };
            // A LATER ATTEMPT THAT BROUGHT BACK NO SONG DOES NOT ERASE THE LAST
            // ONE (2026-09-30). An error, or a revise that stopped to ask a
            // question, carries no draft; replacing the artifact with it left
            // the page "no draft" while the accepted lines were still in the
            // carried state. The accepted song stays, uncertified, and the
            // attempt that failed is named beside it.
            if (!Array.isArray(artifact.final_draft) && Array.isArray(accepted?.final_draft))
              artifact = {
                ...accepted,
                interim: true,
                certified: false,
                last_attempt: {
                  tool: fc.name,
                  status: lyricVerdict?.status ?? (isError ? 'error' : 'no_draft'),
                  exit_code:
                    typeof lyricVerdict?.exit_code === 'number' ? lyricVerdict.exit_code : null,
                  error: isError ? String(result?.content?.[0]?.text ?? '').slice(0, 300) : null,
                },
              };
            task.artifact = artifact;
          }
          if (recoveredExport) {
            recoveredDelivery = result.content[0].text;
            reply = recoveredDelivery;
            stopped = 'RECOVERY_EXPORTED';
            stoppedDetail = {
              detail: 'The original stored artifact was exported without replay or grading.',
              recovery_part: payload.recovery_part,
              next_recovery_part: payload.next_recovery_part ?? null,
            };
          }
          if (!recoveryOnly)
            lyr = carryState(lyr, fc.name, args, lyricVerdict, surface, task?.plan?.result);
          // Who acts next, as data, read after the carried run is updated:
          // the call is the one this chat's gate admits for the run it now
          // holds (writer plan, stage 2).
          result = withSessionOutcome(task, fc.name, result, lyr, args);
          result = chatContinue(result, writer, lyr);
          // Only a returned revision carrying its draft or continuation replaces
          // its worker journal. An error exchange (or a later unrelated tool)
          // must retain accepted progress whose final result never arrived.
          workerProgressSuperseded =
            fc.name === 'lyric_revise' &&
            !recoveryOnly &&
            !isError &&
            (Array.isArray(lyricVerdict?.final_draft) ||
              typeof lyricVerdict?.state === 'string' ||
              typeof lyricVerdict?.checkpoint === 'string');
          if (!recoveryOnly && lyr && lyricVerdict?.run_revision != null)
            lyr.run_revision = lyricVerdict.run_revision;
          if (lyricVerdict?.status === 'uncertain_proposal') {
            stopped = 'UNCERTAIN_PROPOSAL';
            stoppedDetail = {
              detail:
                'The interrupted model proposal may already have incurred a charge. Its accepted draft is preserved; automatic replay is stopped.',
              calls: calls.length + 1,
            };
          }
          if (revising) {
            if (!isError && typeof lyricVerdict?.proposer_calls === 'number')
              usage.writerCallsReported += lyricVerdict.proposer_calls;
            else usage.reviseUnreported++;
            if (doneKey && !isError && finishedRevise(lyricVerdict)) {
              revisesDone.set(doneKey, {
                where: 'this request',
                status: lyricVerdict?.status ?? null,
                exit_code: lyricVerdict?.exit_code ?? null,
                final_draft: Array.isArray(lyricVerdict?.final_draft)
                  ? lyricVerdict.final_draft
                  : null,
              });
              if (retainedReviseKeys.size < MAX_COMPLETED_REVISE_KEYS)
                retainedReviseKeys.add(doneKey);
              saveReviseKeys();
            }
          }
          if (lyricVerdict?.proposer_calls > 0) {
            const kitchenCost =
              typeof lyricVerdict.proposer_cost_usd === 'number'
                ? lyricVerdict.proposer_cost_usd
                : costOf(
                    {
                      promptTokens: lyricVerdict.proposer_tokens_in,
                      candidatesTokens: lyricVerdict.proposer_tokens_out,
                      thoughtsTokens: lyricVerdict.proposer_tokens_thoughts,
                    },
                    lyricVerdict.proposer_model
                  );
            if (kitchenCost === null) usage.kitchenUnpriced = true;
            else usage.kitchenUsd += kitchenCost;
          }
        }
        calls.push({
          name: fc.name,
          // The workspace is the bulk of an edit call and is not the model's
          // output; logging it would bury the argument that IS. The injected
          // revise state is the same bulk one family over.
          args: recoveredExport
            ? {
                recover_only: true,
                recovery_part: payload.recovery_part,
                original_wire_sha256: payload.original_wire_sha256,
                original_wire_bytes: payload.original_wire_bytes,
              }
            : surface.workspaceTools.has(fc.name)
              ? { ...args, [WORKSPACE_PROPERTY]: '<injected>' }
              : injectedState
                ? {
                    ...args,
                    [STATE_PROPERTY]: '<injected>',
                    ...(injectedDraft ? { draft: '<carried>' } : {}),
                  }
                : args,
          isError,
          // M-221: whether this call's draft came from the model or from the
          // carried record — the row that says how much the model had to emit.
          draft_carried: injectedDraft,
          // M-229: the run's declarations were re-applied over the model's.
          declarations_carried: injectedDecl,
          error: isError ? (result?.content?.[0]?.text ?? '') : null,
          cards: payload?.cards ?? null,
          recipe: payload?.recipe ?? null,
          ...loopFields(lyricVerdict),
        });
        if (onEvent) onEvent({ type: 'tool', name: fc.name, isError });
        // The original tool arguments remain verbatim in the model turn.
        // A terminal export is delivered exactly once in reply; retaining its
        // body again in history and task.artifact can exceed durable limits.
        const observation = recoveredExport
          ? {
              content: [
                {
                  type: 'text',
                  text: JSON.stringify({
                    status: payload.status,
                    recovery_part: payload.recovery_part,
                    original_wire_sha256: payload.original_wire_sha256,
                    original_wire_bytes: payload.original_wire_bytes,
                    journal_included: payload.journal_included,
                    next_recovery_part: payload.next_recovery_part ?? null,
                    certified: false,
                    resumable: false,
                    new_run_required: true,
                    meaning:
                      'Exact recovery export delivered in the HTTP reply and durable receipt; its body is omitted from future model observations. ' +
                      payload.meaning,
                  }),
                },
              ],
            }
          : result;
        const functionResponse = toFunctionResponse(fc.name, fc.id, observation);
        // The completed revise carries its key into the signed history.
        if (
          doneKey &&
          !isError &&
          finishedRevise(lyricVerdict) &&
          functionResponse.response?.error == null
        )
          reviseVerdictOf(functionResponse.response).repeat_key = doneKey;
        responses.push({ functionResponse });
        if (onCheckpoint && responses.length < functionCalls.length) {
          // A crash during the next tool must not erase this completed one.
          // Close a COPY of the current model group for recovery, explicitly
          // marking calls which had not begun at this checkpoint. The live
          // transcript retains its original group and receives actual results.
          const pending = functionCalls.slice(responses.length).map((next) => ({
            functionResponse: toFunctionResponse(next.name, next.id, {
              isError: true,
              content: [
                {
                  type: 'text',
                  text: 'Not run at this checkpoint; continue from the completed calls above.',
                },
              ],
            }),
          }));
          safeHistory = [...contents, { role: 'user', parts: [...responses, ...pending] }];
          safeWorkspace = ws;
          safeLyric = lyr;
          await onCheckpoint({
            history: safeHistory,
            worker_progress_superseded: workerProgressSuperseded,
            workspace: ws,
            lyric: lyr,
            task,
            calls,
            usage,
            cost: totalCost(),
          });
        }
      }
      // Gemini takes tool output back on the `user` turn.
      contents.push({ role: 'user', parts: responses });
      safeHistory = [...contents];
      safeWorkspace = ws;
      safeLyric = lyr;
      if (onCheckpoint)
        await onCheckpoint({
          history: contents,
          worker_progress_superseded: workerProgressSuperseded,
          workspace: ws,
          lyric: lyr,
          task,
          calls,
          usage,
          cost: totalCost(),
        });
      if (task?.domain === 'lyrics' && artifact?.certified) {
        stopped = null;
        break;
      }
      // The review's missing declaration is its answer: no further hop. A
      // second hop that made no progress ends it too (the model has had the
      // refusal once and cannot get further).
      if (reviewContext && hopStalled && !hopProgress && ++reviewStalls >= 2)
        reviewHalted ||= 'stalled';
      if (reviewHalted || typedHalt) break;
      // M-228: the brief the model just answered leaves the transcript before
      // the next request; the result it has not acted on yet stays whole.
      if (limits.pruneFolded) stubSupersededInPlace(contents);

      // Stop between hops once this turn has spent its allowance. Checked HERE,
      // after the tool responses are appended, so the transcript handed back is
      // still coherent and the next user message can continue from it — an abort
      // mid-hop would strand a functionCall with no functionResponse, which
      // Gemini rejects on the following turn.
      //
      // A null cost means the model is unpriced, which the caller is supposed to
      // have refused before getting here; if one reaches this loop anyway, stop
      // rather than run on unmetered.
      if (stopped || interruption(step + 1)) break;
      const soFar = totalCost();
      if (limits.maxTurnUsd > 0 && (soFar === null || soFar >= limits.maxTurnUsd)) {
        stopped = soFar === null ? 'UNPRICED_MODEL' : 'MAX_TURN_COST';
        // WITH THE NUMBERS, NOT AS A BARE LABEL (2026-09-02, triage C11).
        // What it spent, what the cap is, and how many hops it bought all
        // ride out with it.
        stoppedDetail = {
          usd: soFar,
          cap: limits.maxTurnUsd,
          hops: step + 1,
          maxSteps: limits.maxSteps,
          budget: turnBudget(limits, model),
        };
        if (onEvent) onEvent({ type: 'stopped', reason: stopped, usd: soFar });
        break;
      }
      if (step === limits.maxSteps - 1) stopped = 'MAX_STEPS';
    }
  } catch (err) {
    if (err && typeof err === 'object') {
      err.usage = usage;
      err.calls = calls;
      err.cost = totalCost();
      err.envelope = {
        history: safeHistory,
        workspace: safeWorkspace,
        ...(safeLyric != null ? { lyric: safeLyric } : {}),
        ...(task ? { task } : {}),
      };
    }
    throw err;
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener('abort', abortFromCaller);
  }

  let completion = null;
  if (recoveredDelivery !== null) {
    reply = recoveredDelivery;
  } else if (reviewContext) {
    artifact = null;
    if (task) task.artifact = null;
    reply =
      reviewHalted === 'mandate'
        ? reviewMandateProblem === REVIEW_MANDATE_CONFLICT
          ? 'Review needs input: both a rhyme scheme and rhyme groups are declared, so nothing was checked. Keep one, then review again. This is not song certification.'
          : 'Review needs input: no rhyme groups or returns are declared, so nothing was checked. Declare them, then review again. This is not song certification.'
        : assessment
          ? 'Review recorded. See the findings and coverage for the submitted draft. This is not song certification.'
          : 'Review incomplete: no check of the submitted draft was returned.';
    assessment ||= {
      status: 'failed',
      certified: false,
      binding: reviewContext.binding,
      standing: [],
    };
  } else if (typedHalt) {
    // The page shows a reply's words only when it carries no song, so the
    // song this conversation holds is not sent with this stop: the visitor
    // reads why nothing was checked. The conversation keeps it
    // (task.artifact) for the next turn.
    artifact = null;
    reply = typedStopReply(typedHalt);
    stopped = TYPED_STOP;
    stoppedDetail = { line: typedHalt.line, typed: typedHalt.typed };
  } else if (task?.domain === 'lyrics') {
    // An interim render (a grade, an unfinished stop) is shown with its own
    // [GRADED]/[FINISHED] stamp on the page; it is never the reply's
    // deliverable.
    reply =
      (!artifact?.interim && artifact?.text) || 'This song has no certified final deliverable yet.';
    if (artifact?.certified && creationQualified(task) && !stopped && artifact.draft_fp) {
      completion = {
        certified: true,
        draft_fp: artifact.draft_fp,
        final_draft_sha256: createHash('sha256')
          .update(JSON.stringify(artifact.final_draft))
          .digest('hex'),
        delivery_sha256: createHash('sha256').update(reply).digest('hex'),
        task_sha256: createHash('sha256')
          .update(JSON.stringify(completionTaskIdentity(task)))
          .digest('hex'),
      };
    } else if (!stopped) stopped = 'LYRICS_UNFINISHED';
  }
  if (task?.domain === 'recipe') {
    const recipe = [...calls]
      .reverse()
      .find((c) => !c.isError && typeof c.recipe === 'string')?.recipe;
    const browse = !task.requiresCustomization;
    // What the model said when it ended the turn in text, kept beside any
    // recipe the server finishes with — its question is part of the answer.
    const modelText = typeof reply === 'string' ? reply.trim() : '';
    // What the stop says beside the recipe the turn ended on.
    const recipeStopDetail = (finish) => ({
      ...(stoppedDetail || {}),
      hops: stoppedDetail?.hops ?? hopsTaken,
      maxSteps: limits.maxSteps,
      surface: 'recipe',
      finish,
      note: recipeStopNote(stopped, finish, browse),
    });
    if (recipe && recipe.length <= task.maxChars && (browse || task.customized)) {
      reply = recipe;
      if (stopped && recipeFinishable(stopped))
        stoppedDetail = recipeStopDetail({
          by: 'model',
          action: null,
          applied: editedThisTurn,
          customized: !!task.customized,
        });
    } else {
      // THE SERVER'S FINISH. The model did not end the turn on a deliverable
      // recipe — a limit ended it, it ignored the finishing hops, or it
      // answered in text — so the server renders what the turn reached with
      // the same tool and host format the model would have used, or, with no
      // workspace yet, seeds one from the best tradition this turn's own
      // search_catalog calls returned. A cancelled request and a provider
      // block are the only ends it leaves alone (RECIPE_NO_FINISH).
      const cancelled =
        stopped === 'CANCELLED' ||
        (turnSignal.aborted && turnSignal.reason?.code !== 'MAX_TURN_MS');
      const finished = !cancelled && recipeFinishable(stopped) ? await finishRecipe() : null;
      if (finished) {
        reply = modelText ? `${modelText}\n\n${finished.recipe}` : finished.recipe;
        // A text answer over a deliverable recipe (a stock one for browse, a
        // customized one from any turn) is a complete answer; anything less
        // is still unfinished, and says what it is.
        if (!stopped && !(browse || task.customized)) stopped = 'RECIPE_UNFINISHED';
        stoppedDetail = stopped ? recipeStopDetail(finished.finish) : null;
        appendModelNote(
          contents,
          `(${stoppedDetail ? stoppedDetail.note + ' ' : ''}The server rendered the recipe and the user received it verbatim:)\n${finished.recipe}`
        );
      } else {
        // Nothing could be made — no workspace and no tradition in this
        // turn's searches, or the render refused. The model's own words stand.
        stopped ||= 'RECIPE_UNFINISHED';
        reply = modelText || 'No customized Rich recipe has been produced yet.';
      }
    }
  }
  return {
    reply,
    task,
    artifact,
    completion,
    assessment,
    history: contents,
    workspace: ws,
    lyric: lyr,
    calls,
    usage,
    cost: totalCost(),
    accounted_cost: budget ? budget.snapshot().usd + budget.snapshot().reservedUsd : null,
    usage_unknown: budget
      ? budget.snapshot().unknownUsd + budget.snapshot().reservedUsd > 0
      : false,
    stoppedDetail,
    stopped,
    malformed: malformedHops,
  };
}
