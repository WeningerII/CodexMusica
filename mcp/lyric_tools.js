import { printedSteps } from '../src/song-form-printing.mjs';
import { projectSongFormCreation } from '../src/song-form-creation.mjs';
import { formMandate, printedPhraseSetting } from '../src/song-form-mandate.mjs';
import {
  automaticFormCandidates,
  catalogCorrection,
  catalogDigest,
  catalogPopulation,
  namedFormCandidates,
  catalogReadingFlag,
  countsDrawOf,
  prepareFormReview,
  reviewRecoveredForm,
} from './lyric_form.js';
import { checkEvidenceInvocation } from './lyrics_evidence_binding.js';
// lyric_tools.js — the lyric harness as MCP tools: a DISJOINT family.
//
// STANDING RULE 1 OF lyric-harness/CLAUDE.md, HONORED IN THE ARCHITECTURE:
// the recipe engine and the lyrics do not touch. This module imports nothing
// from engine.js or schemas.js, shares no state with the workspace, and runs
// every call through the persistent or cold Python CLI entrance —
// `lyric_harness.py` is the tested entrance (50-suite CI pool), and the
// connector exposes ONLY real entrances (standing rule 3, 2026-08-18: no
// private instruments). No re-implementation of any judgement lives here; a
// tool's answer is the verb's own report, verbatim.
//
// The intended order is PLAN -> WRITE -> REVISE and the writer is OUTSIDE
// the harness: these tools plan shapes and grade words; they never write
// words. Both chat postures land on the same calls — a model writing to a
// brief, or a human pasting lyrics — because the graders do not care where
// a draft came from.
//
// OPERATIONAL SHAPE. A plan is a pure function of its seed; revision state
// is separately capability-addressed and checkpointed. The process-wide queue
// runs ONE Python request at a time to bound lexical/grading memory. Its
// deadline includes queue wait, and cancellation removes pending work or kills
// its active process. Kitchen calls are never transparently replayed after a
// crash. Bounded: every input has a
// ceiling (the same DoS arithmetic schemas.js records for the recipe side).
// Argv-safe: word-like inputs are charset-validated and may not begin with
// "-"; line text never reaches argv — it travels by temp file, deleted in
// finally.

import { createPythonBridge } from './python_bridge.js';
import { probeReaderScheme } from './reader_scheduler.js';
import { assertSessionWrite, requestContext } from './execution_context.js';
import {
  answeredLines,
  draftFromText,
  normalizeDraftLines,
  serializeWritingDraft,
  withoutEdgeMarks,
} from './lyric_text.js';
import { admitRecognitionArgs, pastedRowsOf } from './meter_admission.js';
import {
  declarationAdvice,
  refusedByRemedy,
  uncertifiedAdvice,
  unjudgedWordLines,
  unjudgedWords,
} from './coverage_advice.js';
export { draftFromText } from './lyric_text.js';
import {
  assessmentCoverageValid,
  DRAWABLE,
  drawList,
  FORM_ROWS,
  LINES_FLOOR,
  NOT_STATEABLE_YET,
  planStatements,
  STATEABLE,
  statementConflict,
  sweepCorrection,
  formatNextCall,
  sweepNeeds,
  statementsOf,
  gradeVerdictQualifies,
  PLAN_FIELDS,
  CATALOG_FIELDS,
  catalogSelection,
  planRequest,
  READING_FIELDS,
  gradeNext,
  planNext,
  planChangedRefusal,
  planRefusedRefusal,
  planRefusedNext,
  SWEEP_COORDINATES,
  SWEEP_NEXT,
  sweepNextLine,
  sweepNextCall,
  MAX_SWEEP_START,
  nextSweepStart,
  isAutomaticForm,
  automaticSweepArgs,
  noneKeptMeaning,
} from './lyric_workflow.js';
import {
  applyLexiconBasis,
  assertRecordedLexicon,
  withLegacyLexicon,
  LEXICON_CHOICES,
  LEXICON_MANIFEST,
  lexiconGlobals,
  lexiconIdentityOf,
} from './lexicon_basis.js';
import { openKitchenBudget } from './paid_budget.js';
import { createHash } from 'node:crypto';
import { isDeepStrictEqual } from 'node:util';
import { AsyncLocalStorage } from 'node:async_hooks';
import { mkdtemp, writeFile, readFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { z } from 'zod';
import { TOOL_BUDGET_MS, TOOL_DELIVERY_MARGIN_MS } from './budget.js';
import { STATE_MAX_CHARS } from './payload_limits.js';
import {
  encodeState,
  decodeState,
  recoverState,
  assertContinuationCapacity,
  continuationSemanticIdentity,
  CONNECTOR_DECLARATION_BYTES,
  encodeInterviewWire,
  verifyInterviewCursor,
} from './state_codec.js';
import {
  RunStore,
  createRunLedger,
  runKeyOf,
  declarationsOf,
  newRunId,
  runRefusal,
  USED_WIRE_REFUSAL,
  LEDGER_UNAVAILABLE_REFUSAL,
  movedDeclarations,
  movedRefusal,
} from './run_store.js';
import { createBriefLedger, alignLines, fold } from './brief_ledger.js';
import { parkedChangeable, declaredGroups, declaredReturns } from './parked_lines.js';
import { SONG_IDLE_MS } from './song_scope.js';
import { connectorSongIdleClock } from './song_idle_clock.js';

const HARNESS_DIR = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'lyric-harness');
const PYTHON = process.env.LYRIC_PYTHON || 'python3';
const EXECUTION_CONTRACT =
  `Computation has a shared ${TOOL_BUDGET_MS / 1000}-second deadline, including queue time, ` +
  `with up to ${TOOL_DELIVERY_MARGIN_MS / 1000} seconds for bounded cleanup and delivery. ` +
  'These are limits, not completion estimates or proof that the full admitted capacity finishes within them. ' +
  'Read the typed status and requested-layer coverage; admission alone does not certify a result.';

// ── ceilings (every one refused loudly, none silently clamped) ─────────────
const MAX_WORDS = 12;
const MAX_WORD_CHARS = 40;
// REPINNED 2026-09-04 from ~~64~~ (M-239): the planner's envelope is derived
// from the floor's calibrated token range, and the length-curve profile
// covers 4-3,245 tokens, so `ENVELOPE["total_lines"]` reads (12, 447). The
// ceiling here is that number and nothing else; a 448-line draft is refused
// loudly, as a 65-line one was.
// Exported planner admission, checked against plan.ENVELOPE by test_high_report.
// ~~Executable creation has its separate registry-derived bound~~ (the 31-line
// writable capacity, `EXECUTABLE_MAX_LINES`) — DELETED 2026-09-28 by owner
// ruling: every plan the planner draws can be written, graded and revised.
export const MAX_LINES = 463;
// THE WRITING CAP (owner ruling, John, 2026-11-19, #902: "make the cap 150
// lines"; confirmed to R2 the same day as for writing only). The most lines a
// NEW song is planned with: the planner's `SONG_LINE_CAP`, which
// `ENVELOPE["total_lines"]` reads, checked by test_high_report. It bounds the
// `lines` field alone. MAX_LINES above stays the READING limit: a pasted,
// checked, recovered or graded text may hold 463 lines, the longest poem in
// the English corpus.
export const MAX_WRITE_LINES = 150;
// THE ONE LINE LIMIT, in code points: the longest line any lyric tool takes,
// in a draft it is given to read or grade and in an answer the writer sends.
// RAISED 200 -> 512 on 2026-11-12 (issue #851): the stored corpus has lines of
// 417 characters and 80 words, and at 200 a pasted line of 201 was refused
// whole and the writer could not have written one. It is one number on
// purpose, for reading and writing alike; no word count is checked on either.
// What moved with it: the per-line admission cap (meter_admission.js), the
// harness's LINE_CHARS and quality/propose.py's MAX_LINE_CHARS. What did not:
// the request's total (meter_admission.js: long lines spend more of the same
// total), the room a run's journal gives one answered line (ANSWER_LINE_BYTES
// below), and the planner's own range of line lengths (quality/plan.py).
const MAX_LINE_CHARS = 512;
// The journal's room for ONE ANSWERED LINE (lyric-harness/lyric_harness.py
// ANSWER_LINE_RAW_BYTES less its 16-byte marker allowance, and
// ANSWER_LINE_JSON_BYTES less the two quotes): what a 200-character line
// could always take. An answered line must fit it as well as the character
// limit, so a run's reserves hold; any ordinary text of 512 characters does.
const ANSWER_LINE_UTF8_BYTES = 800;
const ANSWER_LINE_JSON_BYTES = 1200;
// Two closed vocabularies the schemas enumerate, checked the same way:
// `quality/plan.py` PLAN_FORMS and `quality/rhyme_types.py` POSITION.
export const PLAN_FORMS = FORM_ROWS.map((r) => r.form);
// Legacy low-level planning uses the native fallback; new sweeps can select a catalog form.
export const TYPE_POSITIONS = ['end', 'internal', 'leonine', 'cross', 'head', 'holorhyme'];
// The plan declarations lyric_grade and lyric_revise must repeat, and the
// reading declarations a revision carries from its grade — named from the
// receipts' own lists so the text and the checks cannot part.
const PLAN_DECLARATIONS = PLAN_FIELDS.filter((f) => f !== 'seed').join(', ');
const READING_DECLARATIONS = READING_FIELDS.join(', ');
// THE MANDATE CEILING IS SIZED TO THE RECOVER DOOR'S OWN OUTPUT (M-195,
// repinned 2026-09-02 from ~~400~~). A pasted song's mandate is what
// `lyric_recover` hands back, and that cover is every admitted pair over
// every searched place, so it grows with the SQUARE of the line count:
// MEASURED at the default four places, 4,132 chars over 19 lines, 5,299
// over 25, 10,009 over 32 (670 pair-groups) — every one of them refused by
// the old 400, so the prescribed route recover -> check -> revise could not
// chain past a few lines. Extrapolated to ~~MAX_LINES (64) that is ~40k~~
// 64 lines that is ~40k; the kernel's per-argument ceiling is 128 KiB. Half
// of that is the bound, and it is still a bound (a runaway is refused, never
// clamped). REPINNED 2026-09-04 (M-239): MAX_LINES is 447 now, and the same
// square law puts a recovered cover over 447 lines near 2 MB — so the
// recover -> check -> revise route reaches about 80 lines under this bound
// (sqrt(65536 / 10009) * 32), and a longer pasted song's cover is refused
// here with the count in the message. A ceiling stated, not a clamp.
const MAX_MANDATE_CHARS = 65536;
// THE SWEEP WINDOW, DERIVED AGAINST THE TIGHTER OF THE TWO CLOCKS. This
// connector kills a subprocess at SUBPROCESS_TIMEOUT_MS but the MCP
// SDK's own DEFAULT_REQUEST_TIMEOUT_MSEC is 60_000, nothing here emits the
// progress notifications that would reset it, and a cancelled request does
// NOT free the serial python queue -- so the client gives up first and the
// box stays blocked. 60s is the budget, not the subprocess kill's; deriving
// against the looser clock is the flattering direction.
//
// Budget = 60s minus the lexicon load this connector already declares on the
// deploy target (~10s) = 50s of planning. ~~MEASURED here, warm: 128 seeds in
// 4.2s and 512 in 15.1s, i.e. ~1.5s fixed and ~28.5ms marginal per seed. 512
// seeds is 14.6s of planning, which absorbs a deploy box ~3.4x slower than
// this one before the client's clock runs out.~~
//
// RE-MEASURED AND REPINNED 2026-09-05 (`MISSING.md` M-239). A SWEEP PLANS
// EVERY SEED IN ITS WINDOW, so the window's cost is the PLANNER'S cost, and
// the planner's envelope moved from 12..55 lines to 12..447 (median drawn
// total 201 lines against ~35 before). The old constant was derived against
// the old envelope and nothing re-derived it when the envelope moved -- a
// derived number that outlives its derivation is a hand number wearing one.
// MEASURED here 2026-09-05, same box, same verb: `plan --sweep=1-128` 81.3s
// and `--sweep=1-512` 277.1s, i.e. ~16.0s fixed (interpreter + lexicon) and
// ~510ms marginal per seed -- 18x the old marginal. Against 50s of planning
// and the SAME ~3.4x deploy-box margin the old derivation declared, the
// window is 50 / 3.4 / 0.510 = 28 seeds, which costs 14.3s here: the same
// wall clock the 512-seed window used to buy, for 28 seeds instead of 512.
//
// AND THE BOUND IS PAGINATION, NOT TRUNCATION, because a plan is a pure
// function of its seed: sweep(1..900) is exactly sweep(1..28) union
// sweep(29..900) and the three counts add. WHAT THE MOVE COSTS A SEARCH,
// SAID OUT LOUD: the two acceptance rates this repo has banked are 23/899
// (stay_awake) and 6/699 (carry_it_over); at the HARDER of those, 0.86%,
// ~~a 512-seed window holds at least one acceptance 98.8% of the time, so
// one call usually answers~~ -- a 28-seed window holds one 21.5% of the
// time, so a search now takes SEVERAL calls where it used to take one. That
// is the envelope's price on this verb, not a defect of the bound; a sweep
// that scales with the envelope is the schema-door scaling item's neighbour
// (`MISSING.md` M-240, open).
const MAX_SWEEP_SEEDS = 28;
const MAX_WANTS = 13; // Per-request predicate budget, not the vocabulary size.
const MAX_WANT_CHARS = 80;
// lyric_revise: one answer may carry a whole tier-2 group (one `L<n>:` line
// per member), so its ceiling is a group's worth of MAX_LINE_CHARS lines
// with markers, not one line's. The state blob is the harness's own
// deferred-run record; its bulk is `pending.prompt` — the writer's FULL
// brief, whole-draft findings included — MEASURED at 262KB on a 23-line
// filler draft's first question, so the cap is 2 MiB: an order of
// magnitude over the measured case, still bounding what a client can make
// this server re-parse. The answered records themselves are small (the
// fold keeps the record, never the prompt).
// 20 lines' worth, as it was at 200 characters a line (4,000).
const MAX_ANSWER_CHARS = 20 * MAX_LINE_CHARS;
const MAX_STATE_CHARS = STATE_MAX_CHARS;

// RAISED 90s -> 180s 2026-08-26: the whole-vocabulary default (M-116) made
// a full plan->fill->grade round trip measurably slower — ~61s wall on a CI
// runner — so a runner half again as slow was one kill away from turning a
// real answer into a refusal. ~~180_000~~ BOUND TO THE SHARED BUDGET
// 2026-08-29 (M-165): 180s was a SECOND clock under the chat layer's 240s,
// so a subprocess died for work its own caller was still waiting for, and
// lyric_revise's deferred replay — which grows ~15s per folded answer —
// crossed it by roughly answer 10 of the ~35-40 a clean 22-line run needs
// (round 8: eight consecutive exit -1 in one turn). One definition now;
// mcp/budget.js carries the derivation. The serial-queue argument in the
// sweep-window note is unchanged: a 60s client still gives up first, and
// this cap's only job is to eventually free the box, which a ten-minute
// bound still does.
const SUBPROCESS_TIMEOUT_MS = TOOL_BUDGET_MS;
// ~~4 MiB~~ -> 9 MiB 2026-10-04: the report carries checkpoint lines, which
// grew x2.25 with STATE_DECODED_BYTES (owner's ruling).
const MAX_OUTPUT_BYTES = 9 * 1024 * 1024;

// A word that reaches argv: letters, apostrophes, internal hyphens. The
// leading character is constrained separately so no input can grow into a
// flag; there is no shell (execFile), so this is belt on top of braces.
// Never two hyphens in a row: `--` is the separator `lyric_types` puts
// between its two words, and a word holding one split into three (#871).
// ~~a letter first~~ -> a letter first, or ONE apostrophe and then a letter,
// 2026-11-30 (the owner's ruling of 29 Nov): the dictionary holds words that
// begin with an apostrophe under entries of their own, the engine reads them
// by those entries, and this pattern refused each before the engine ran. A
// hyphen still cannot lead, with or without the apostrophe.
const WORD_RE = /^['’‘ʼ]?[A-Za-z](?:[A-Za-z'’‘ʼ]|-(?!-))*$/;
// Mandate strings (--groups=/--returns=). A member is a LINE NUMBER, or a
// line and a PLACE IN IT since 2026-08-23 — `3.head`, `3.T2`, `3.end`,
// `3.endword`, `3.line`, `3.headrime` (`quality/slots.py`). The owner's
// ruling that closed the end-rhyme-only architecture is the reason this
// spelling exists, and it reaches the connector IN THE SAME COMMIT as the
// coordinate: a declared coordinate the outermost layer cannot spell is this
// repository's single most-repeated defect (CLAUDE.md's `--structures`
// paragraph, M-55, and doctrine 48 at the connector).
// ~~`--structures` is the standing example of that defect~~ -- STRUCK
// 2026-08-24: it is a `lyric_check` field now, and specifying the wiring
// turned up two live harness defects on the way (M-102, M-103).
//
// The place is matched as a BOUNDED alternation rather than `\w+` so nothing
// input-shaped can grow into a flag; the harness refuses an unknown place by
// name anyway, and this is the belt on top of that.
const SLOT_PLACE = '(?:end|endword|head|headrime|line|T[0-9]{1,3})';
const MEMBER_RE = `[0-9]+(?:\\.${SLOT_PLACE})?`;
const MANDATE_RE = new RegExp(`^${MEMBER_RE}(,${MEMBER_RE})*(;${MEMBER_RE}(,${MEMBER_RE})*)*$`);
// `--returns=` names LINES that are the same line, so a place has no meaning
// there — a return is a whole line repeated, not a span inside one.
// A structures entry is LABEL:NAME. The NAME charset is wide on purpose —
// catalog rows are spelled `Kalevala-alliteration-(strong,-closed-syllable)`
// — and the leading character of the whole string is pinned to a label so
// nothing input-shaped can grow into a flag.
// A predicate is NAME<=N / NAME>=N / NAME=VALUE. The NAME vocabulary is
// CLOSED and lives in quality/plan.py; it is deliberately NOT restated here,
// because the harness refuses an undeclared name BY NAME and prints the whole
// table, and a second copy of a closed vocabulary in JS is the copy that goes
// stale (doctrine 1). This is charset only, and the first character is pinned
// to a letter so nothing input-shaped can grow into a flag.
// Function-specific coordinates contain a dot (e.g. sections.verse). The
// schema bounds the whole declaration with MAX_WANT_CHARS; a second name
// length cap would silently exclude longer names from the harness vocabulary.
const WANT_RE = /^[a-z][a-z_.]*(<=|>=|=)[A-Za-z0-9_.,-]+$/;
const STRUCTURES_RE =
  /^[A-Za-z0-9]{1,3}:[A-Za-z0-9()',. /-]{1,64}(,[A-Za-z0-9]{1,3}:[A-Za-z0-9()',. /-]{1,64})*$/;
const RETURNS_RE = MANDATE_RE;
// A SCHEME IS ONE LETTER PER LINE, so its bound IS the line ceiling and
// nothing else. REPINNED 2026-09-05 (M-239): ~~{1,64}~~, a hand copy of
// the old MAX_LINES that the 447 repin left behind — a 65..447-line draft
// passed checkLines and was then refused here, at a bound that named no
// reason. Built from MAX_LINES so the two cannot part again.
const SCHEME_RE = new RegExp(`^[A-Za-z]{1,${MAX_LINES}}$`);

// The bridge owns serial admission, deadlines, cancellation and streamed
// checkpoints. Kitchen calls are side effects and are never replayed after a
// worker crash; deterministic fallback shares the original request deadline.
const MCP_DIR = path.dirname(fileURLToPath(import.meta.url));
const WORKER_PATH = path.join(MCP_DIR, 'worker.py');
const KITCHEN_WAIT_SHARE = 0.4;
function harnessEnv() {
  const prior = process.env.PYTHONPATH;
  return {
    ...process.env,
    PYTHONDONTWRITEBYTECODE: '1',
    PYTHONPATH: prior ? `${MCP_DIR}${path.delimiter}${prior}` : MCP_DIR,
    LYRIC_PROPOSER_WAIT_BUDGET_S: String(Math.floor((TOOL_BUDGET_MS / 1000) * KITCHEN_WAIT_SHARE)),
  };
}
const WRITERS = ['interview', 'kitchen'];
const KITCHEN_PROPOSE = 'call:gemini_proposer:make';
const WORKER_ENABLED = process.env.LYRIC_WORKER !== '0';
const bridge = createPythonBridge({
  python: PYTHON,
  harnessDir: HARNESS_DIR,
  workerPath: WORKER_PATH,
  harnessEnv,
  timeoutMs: SUBPROCESS_TIMEOUT_MS,
  maxOutputBytes: MAX_OUTPUT_BYTES,
  workerEnabled: WORKER_ENABLED,
  getContext: requestContext,
  openKitchenBudget,
});
// A lookup does not wait behind a grade. In the song runs of 2026-09-30,
// twelve `lyric_types` calls passed the caller's 60 s limit while a grade
// or revise held the one serial queue, though the lookup itself takes about
// 2.5 s. Lookups get their own queue and a one-shot process (no warm
// worker): measured at about 2.5 s and 283 MB peak a call, so one at a time
// fits beside the warm worker in the service's 2 GB.
const LOOKUP_MAX_ADMITTED = 8;
const lookupBridge = createPythonBridge({
  python: PYTHON,
  harnessDir: HARNESS_DIR,
  workerPath: WORKER_PATH,
  harnessEnv,
  timeoutMs: SUBPROCESS_TIMEOUT_MS,
  maxOutputBytes: MAX_OUTPUT_BYTES,
  workerEnabled: false,
  getContext: requestContext,
  maxAdmitted: LOOKUP_MAX_ADMITTED,
});
const admissionScope = new AsyncLocalStorage();
// Stop the whole tool, including a revision that would otherwise fall
// through from a preliminary plan or a numbering comparison to another verb.
export class BridgeStop extends Error {
  constructor(result) {
    super(result.stderr);
    this.verdict = verdictOf(result);
  }
}
const runVerb = async (args, options = {}) => {
  const result = await bridge.runVerb(args, {
    ...options,
    admission: options.admission || admissionScope.getStore(),
  });
  if (result.stage === 'not_started') throw new BridgeStop(result);
  return result;
};
export const lyricCapacity = () => bridge.capacity();
// M-187(a): whether the warm worker exists and whether it is warm in the sense
// that matters — it has answered at least one request in this process, so its
// replay memo is populated. Read straight off the bridge; see workerState().
export const lyricWorkerState = () => bridge.workerState();
// Private reader jobs share this worker; this is not a connector tool or a
// provider entrance. The lookup bridge retains its existing separate contract.
export const readerPythonBridge = bridge;
// The reader worker's word-cut scheme, asked of the same interpreter,
// directory and environment the worker runs with (reader_scheduler.js).
export const probeReaderSchemeOfWorker = () =>
  probeReaderScheme({ python: PYTHON, harnessDir: HARNESS_DIR, env: harnessEnv() });
export const _workerInternals = bridge.internals;

const EXIT_MEANING = {
  0: 'answered — no flag stands',
  // 1 is Python's own uncaught exception: the harness DIED, it did not
  // answer, and a death read as a verdict is the worst reading a caller can
  // make of it (M-186; M-188 turned the one known cause, a missing staged
  // resource, into a refusal at 2 — anything still reaching 1 is a crash).
  1: 'CRASHED — not an answer; the harness died before reaching a verdict, stderr follows',
  2: 'REFUSED — turned down without a verdict; `refusal` and the report name why',
  // A banned rhyme pair needs no words of its own here: on every writing path
  // the two ban codes are raised as FLAGS (`WRITING_BAN_CODES` in
  // quality/revise.py), so a ban is counted in `flags` and exits 3 as any
  // other flag does. ~~banned pairs are reported as notes and no longer move
  // an exit code~~ (2026-10-04) described the code before that list existed.
  3: 'answered — at least one FLAG stands; `blocking` (or the report) names the lines',
  4: "SUSPENDED — the loop is waiting for a writer's answer; neither a verdict nor a failure",
  // A call nearing its deadline stops itself between steps instead of being
  // killed (LOOP_REDESIGN.md §2.3b; owner ruling Q3, 2026-10-02). It asks
  // nothing, so it is not a 4: an answer sent to it would be refused.
  5: 'STOPPED at a safe point — resumable; continue with no answer',
};

// Every count, finding and loop record in a verdict is read off the
// harness's authenticated machine record (`verdictOf`), never parsed out of
// report prose: the report can quote lyrics that look exactly like a stamp.
//
// THE PROPOSAL RECORD (M-235, round 21). Round 21 spent 190 answers over
// three loops and the record could not say which line any of them answered,
// what the model sent, or whether verify took it — the rows carried only the
// running count. The state file the verb writes already holds all of it: the
// pending question (kind, line, attempt, round) and, on the way in, the
// question the model's `answer` folds. What verify said about that answer
// is DERIVED from the loop's own control flow rather than printed by it: a
// rejected tier-1 proposal is re-asked AT ONCE as the same line, same round,
// attempt+1 (`quality/loop.py` `_try_tier1`, the `for attempt` loop), so the
// next pending question names the verdict. Exact below the attempt budget;
// the budget's LAST attempt is `unknown` here (rejected-and-exhausted and
// accepted both move to another line) and is left so, never guessed.
// Cache only by unguessable run capability; a seed never identifies an owner.
// A wire's ledger identity is its decoded content in a canonical key order;
// one that does not decode is keyed by its bytes (it cannot run anyway).
function canonicalJSON(v) {
  if (Array.isArray(v)) return '[' + v.map(canonicalJSON).join(',') + ']';
  if (v && typeof v === 'object')
    return (
      '{' +
      Object.keys(v)
        .sort()
        .map((k) => JSON.stringify(k) + ':' + canonicalJSON(v[k]))
        .join(',') +
      '}'
    );
  return JSON.stringify(v);
}
function wireKey(wire) {
  try {
    return canonicalJSON(decodeState(wire));
  } catch {
    return wire;
  }
}
// The song the current call belongs to (song_scope.js): set by a lyric
// session's operation, absent on a raw call.
const songScope = () => requestContext().songScope ?? null;
export const RUNS = new RunStore({
  ledger: createRunLedger(process.env, { songIdleClock: connectorSongIdleClock }),
  wireKey,
  scope: songScope,
  songIdleClock: connectorSongIdleClock,
});

// BRIEF PROVENANCE (Refs #665). Which lines a revise run flagged without
// asking about them, and which lines its loop replaced, kept across calls and
// callers (brief_ledger.js, no lyric text), so a later run cannot start from a
// draft that hand-edits a flagged line or puts a replaced line back. One store
// per process, shared by every surface, as RUNS is. Checked before a run
// starts; written at every stop and checkpoint; a certified exit 0 forgets it.
export const BRIEFS = createBriefLedger(process.env, {
  scope: songScope,
  songIdleClock: connectorSongIdleClock,
});
connectorSongIdleClock?.bindAlias((scope) => (BRIEFS.key ? BRIEFS.mac('s', scope) : null));

// A SONG'S END (song_scope.js). Deletes everything one song stored outside
// its session receipts: its brief ledger entries, its run records and run
// ledger entries, and its memos in the Python worker. Called when a lyric
// session's final result, exit 0 and certified, is delivered.
// When each song stored something last (song scope -> ms). A song idle for
// SONG_IDLE_MS is deleted by sweepIdleSongs, which the server runs on a timer.
const SONG_SEEN = new Map();
export function forgetSong(scope, { confirmDurable = false } = {}) {
  assertSessionWrite();
  SONG_SEEN.delete(scope);
  connectorSongIdleClock?.forget(scope);
  const briefs = BRIEFS.forgetScope(scope, { confirmDurable });
  const runs = RUNS.forgetScope(scope, { confirmDurable });
  bridge.forgetScope(scope);
  lookupBridge.forgetScope(scope);
  return !confirmDurable || (briefs === true && runs === true);
}

// The song is active: what it keeps stays another hour from now.
export function touchSong(scope, now = Date.now()) {
  assertSessionWrite();
  if (connectorSongIdleClock && !connectorSongIdleClock.running) return;
  if (scope) {
    SONG_SEEN.delete(scope);
    SONG_SEEN.set(scope, { wall: now, stamp: connectorSongIdleClock?.stamp() });
  }
  BRIEFS.touchSong(scope);
  RUNS.touchSong(scope);
}
// Deletes everything stored for each song with no activity for an hour.
// Returns how many songs were deleted.
export function sweepIdleSongs(now = Date.now()) {
  if (connectorSongIdleClock && !connectorSongIdleClock.running) return 0;
  const expired = new Set(connectorSongIdleClock?.expiredScopes() ?? []);
  for (const [scope, at] of SONG_SEEN) {
    const age = connectorSongIdleClock?.scopeAge(scope, at.stamp, at.wall, now) ?? now - at.wall;
    if (age >= SONG_IDLE_MS) expired.add(scope);
  }
  for (const scope of expired) forgetSong(scope);
  // Durable ledger entries can outlive this process's in-memory song map.
  if (connectorSongIdleClock) {
    BRIEFS.sweepIdleSongs();
    RUNS.sweepIdleSongs();
  }
  return expired.size;
}

export const BRIEF_LEDGER_UNAVAILABLE =
  "BRIEF_LEDGER_UNAVAILABLE: the record of which lines the revise loop briefed cannot be read, so no lyric_revise run starts until it is repaired. Nothing was run. Call lyric_revise with `recover_only: true` and the run's state or checkpoint to read its accepted lyrics.";

// quality/revise.py draft_fingerprint: md5 over the lines joined by "\n".
const harnessFp = (lines) => createHash('md5').update(lines.join('\n')).digest('hex').slice(0, 12);
const lineNos = (xs) =>
  Array.isArray(xs) ? xs.filter((n) => Number.isSafeInteger(n) && n >= 1) : [];
const curOf = (journal) =>
  Array.isArray(journal?.final_draft)
    ? journal.final_draft
    : Array.isArray(journal?.accepted_lines)
      ? journal.accepted_lines
      : null;

// The lines a journal shows the loop asking about against `cur`: the pending
// question's line(s); an answered single whose line the loop has not replaced
// since (or that was asked on this very draft); a group member whose text
// when asked is its text now.
// The lines of `cur` the loop replaced: against the draft this call started
// from and against the run's own input.
function fixedLines(journal, cur, base) {
  const out = new Set();
  for (const from of [base, journal?.input_draft])
    if (Array.isArray(from))
      for (const [, j] of alignLines(from.map(fold), cur.map(fold)).subs) out.add(j + 1);
  return out;
}
function briefedOf(journal, cur, fixed) {
  const out = new Set();
  if (!journal || !Array.isArray(cur)) return [];
  const fp = harnessFp(cur);
  const pending = journal.pending;
  const rec = pending?.record || {};
  if (pending?.kind === 'propose') lineNos([rec.line]).forEach((n) => out.add(n));
  if (pending?.kind === 'propose_batch')
    lineNos((rec.records || []).map((x) => x?.line)).forEach((n) => out.add(n));
  if (pending?.kind === 'propose_group') lineNos(rec.members).forEach((n) => out.add(n));
  for (const p of journal.answered?.propose || [])
    if (Number.isSafeInteger(p?.line) && (!fixed.has(p.line) || p.draft === fp)) out.add(p.line);
  for (const g of journal.answered?.propose_group || [])
    lineNos(g?.members).forEach((m, i) => {
      if (Array.isArray(g.texts) && g.texts[i] === cur[m - 1]) out.add(m);
    });
  return [...out].filter((n) => n <= cur.length).sort((x, y) => x - y);
}

// Lines as "3, 5-6, 8-12", and as "4 and 7".
function lineSpans(ns) {
  const out = [];
  for (let i = 0; i < ns.length; ) {
    let j = i;
    while (j + 1 < ns.length && ns[j + 1] === ns[j] + 1) j++;
    out.push(j > i ? `${ns[i]}-${ns[j]}` : String(ns[i]));
    i = j + 1;
  }
  return out.join(', ');
}
const lineWords = (ns) =>
  (ns.length === 1 ? 'line ' : 'lines ') +
  (ns.length > 1 ? `${ns.slice(0, -1).join(', ')} and ${ns.at(-1)}` : String(ns[0]));

// What a forged-wire refusal names when it cannot name "this draft": the song
// the refused state or checkpoint holds, which is the song the check passed.
// A session withholds states and checkpoints, so workflow_sessions.js gives
// this sentence the session's own calls.
export const BRIEF_WIRE_SONG =
  'Call lyric_revise with `new_run: true` and, as `draft_text`, the song this state or ' +
  'checkpoint holds (its `final_draft`, or else its `accepted_lines`), or continue with the ' +
  'state or checkpoint the last lyric_revise returned.';

// The refusal names line numbers only, in the incoming draft's numbering, and
// never a line's text or the run it matched.
// sentDraft: the caller's own arguments carried a draft (draft or draft_text);
// one a session or a resume put into the call is not the caller's. Beside a
// state or checkpoint that draft is the run's opening draft, which holds the
// old text of every line the loop replaced, so "this draft" is named only
// where the run replaced none.
function briefRefusal(res, { sentDraft = true } = {}) {
  if (res.reason === 'unminted_wire') {
    const held = [
      res.protects ? 'keeps lines it flagged without asking about them' : '',
      res.replaced ? 'keeps lines its loop replaced from coming back' : '',
    ]
      .filter(Boolean)
      .join(' and ');
    return (
      'BRIEF_REQUIRED: the state or checkpoint this call carries is not one this server returned, ' +
      `and the song it holds is one in which a live revise run ${held}, so its records cannot be taken ` +
      "as that run's. Nothing was run. " +
      (sentDraft && !res.replaced
        ? 'Call lyric_revise with `new_run: true` and this draft, or continue with the state or ' +
          'checkpoint the last lyric_revise returned.'
        : BRIEF_WIRE_SONG)
    );
  }
  const parts = [];
  if (res.changed.length)
    parts.push(
      `${lineWords(res.changed)} ${res.changed.length === 1 ? 'changes a line' : 'change lines'} the revise loop flagged without giving ${res.changed.length === 1 ? 'its' : 'their'} brief (no question asked about ${res.changed.length === 1 ? 'it' : 'them'}, and no stop left ${res.changed.length === 1 ? 'it' : 'them'} open)`
    );
  if (res.undone.length)
    parts.push(
      `${lineWords(res.undone)} ${res.undone.length === 1 ? 'puts back a line' : 'put back lines'} the loop replaced`
    );
  for (const after of res.removedAfter)
    parts.push(
      after
        ? `a line removed after line ${after} was a flagged line the loop did not ask about`
        : 'a line removed before line 1 was a flagged line the loop did not ask about'
    );
  const keep = [...new Set([...res.changed, ...res.undone])].sort((x, y) => x - y);
  const fix = [
    keep.length
      ? `${lineWords(keep)} as the last lyric_revise returned ${keep.length === 1 ? 'it' : 'them'}`
      : '',
    res.removedAfter.length ? 'the removed line(s) put back' : '',
  ]
    .filter(Boolean)
    .join(' and ');
  return (
    `BRIEF_REQUIRED: ${parts.join('; ')}. Nothing was run. ` +
    (res.may.length ? `Lines this draft may change: ${lineSpans(res.may)}. ` : '') +
    `Call lyric_revise with \`new_run: true\` and this draft with ${fix}.`
  );
}

const briefWireKey = (w) => (typeof w === 'string' && w ? wireKey(w) : null);
// Progress captures are written to disk at most once a second over every run
// in this process (each write saves the whole store), except a call's first
// one, which is always written; one held back is written by the ledger's
// deferred save a second later. A stop always writes. The second is counted
// on the ledger's clock.
let briefProgressSavedAt = 0;

// A WIRE THE SERVER BUILDS FOR A RESUMED CALL (Refs #875). A session's resume
// and the chat's recovered envelope build a state or checkpoint from the
// server's own stored progress record. That wire is recorded here, saved at
// once, on the entry of the run the record names (`connector_run_ref`), so the
// resumed call continues that run where it would otherwise read as a wire this
// server did not return. A record that names no run, or whose run has no
// entry, records nothing, and its wire is judged as any other.
export function vouchResumeWire(progress, wire) {
  try {
    return BRIEFS.mint({ ref: progress?.connector_run_ref, wire: briefWireKey(wire) });
  } catch (err) {
    console.error(`[briefs] resume wire not recorded (${err.message})`);
    return false;
  }
}
// A capture never fails the call it records: a failed save leaves the store
// unhealthy, and the next run is refused until it recovers.
function briefCapture(entry) {
  return BRIEFS.capture(entry).catch((err) =>
    console.error(`[briefs] capture failed (${err.message})`)
  );
}

// A GRADE WHOSE REVISE THE BRIEF GATE WOULD REFUSE (Refs #875). A grade's
// `next` names lyric_revise on the graded draft; where a live revise run keeps
// a line that draft changes (BRIEF_REQUIRED), that revise is refused before it
// runs. The grade reads the same store the revise does, without a run or a
// wire, and when it would refuse, `next` names the lines to put back and
// `next_call` is dropped: only the caller can make that change. A store that
// cannot be read is left to the revise, which says so.
export function briefGradeNext(verdict, draft) {
  if (!verdict?.next_call || !Array.isArray(draft) || !BRIEFS.healthy) return verdict;
  let res;
  try {
    res = BRIEFS.check({ lineSets: [draft] });
  } catch {
    return verdict;
  }
  if (res.ok || res.reason !== 'brief') return verdict;
  const keep = [...new Set([...res.changed, ...res.undone])].sort((x, y) => x - y);
  const back = [
    keep.length
      ? `${lineWords(keep)} as the last lyric_revise returned ${keep.length === 1 ? 'it' : 'them'}`
      : '',
    res.removedAfter.length ? 'the removed line(s)' : '',
  ]
    .filter(Boolean)
    .join(' and ');
  delete verdict.next_call;
  verdict.next =
    'lyric_revise refuses this draft before it runs (BRIEF_REQUIRED): a live revise run on this song ' +
    'keeps the text of a line it flagged without asking about it, or of a line its loop replaced, and ' +
    `this draft changes it. Put back ${back}, grade that draft with lyric_grade, then call lyric_revise ` +
    "as that grade's `next` says." +
    (res.may.length ? ` Lines this draft may change: ${lineSpans(res.may)}.` : '');
  return verdict;
}

// THE RECOGNITION CAPS, BEFORE ANYTHING QUEUES (#677 W5, meter_admission.js).
// Called by the tool wrapper (tools.js) before a lyric handler runs, so before
// the Python bridge admits it, and by WorkflowSessions.submit before an
// operation is queued. A revision that continues a run this process holds is
// measured with what the run will carry in: its draft, its continuation and
// its declarations, exactly as the handler will fill them.
export function admitLyricCall(name, args = {}) {
  if (!String(name).startsWith('lyric_')) return null;
  // An export reads a held journal and queues no recognition.
  if (name === 'lyric_revise' && args.recover_only === true) return null;
  return admitRecognitionArgs(withCarriedRun(name, args), { tool: name });
}
function withCarriedRun(name, args) {
  if (name !== 'lyric_revise' || args.new_run || typeof args.run_id !== 'string') return args;
  const rec = RUNS.byId(args.run_id);
  if (!rec) return args;
  const out = { ...args };
  const draft = rec.replay_draft || rec.draft;
  if (out.draft == null && out.draft_text == null && Array.isArray(draft)) out.draft = draft;
  if (out.state == null && typeof rec.state === 'string') out.state = rec.state;
  if (out.checkpoint == null && typeof rec.checkpoint === 'string') out.checkpoint = rec.checkpoint;
  if (out.pronunciations == null && Array.isArray(rec.decl?.pronunciations))
    out.pronunciations = rec.decl.pronunciations;
  return out;
}

export const CONNECTOR_ATTEMPTS = 1;
// THE KITCHEN'S OWN ATTEMPTS (M-257, round 24). One attempt per line was
// M-236's budget for a CHAT model answering one question per hop, where a
// re-ask at once cost a whole hop of history. The cook answers a question
// in one call with nothing waiting on it, so a rejected line is re-asked
// at once with its rejection quoted — the CLI's own default — instead of
// waiting a round. Round 24 measured the cook holding two places of a
// three-place line and dropping the third; the immediate re-ask is where
// that line gets its second try. A caller's own `attempts` still wins.
export const KITCHEN_ATTEMPTS = 3;
// ON SINCE 2026-09-05 (lyric-harness/MISSING.md M-247, owner: "turn the
// connector's backtrack default on"). Width 1, not the CLI's 5: the walk is
// width² group questions per stuck line per round (each a suspension on
// this path), and M-236's budget is one question per line per round — so
// one group rewrite is opened after tier 1 fails on a line, and a rejected
// one is re-briefed next round. `backtrack: 0` from the caller shuts it.
export const CONNECTOR_BACKTRACK = 1;

function askedOf(pending) {
  if (!pending || typeof pending !== 'object') return null;
  const rec = pending.record || {};
  if (pending.kind === 'propose') {
    return {
      kind: 'propose',
      line: typeof rec.line === 'number' ? rec.line : null,
      attempt: typeof rec.attempt === 'number' ? rec.attempt : null,
      round: typeof rec.round === 'number' ? rec.round : null,
    };
  }
  if (pending.kind === 'propose_group') {
    return {
      kind: 'propose_group',
      members: Array.isArray(rec.members) ? rec.members : null,
      attempt: typeof rec.attempt === 'number' ? rec.attempt : null,
      question_sha256: typeof rec.question_sha256 === 'string' ? rec.question_sha256 : null,
      round: typeof rec.round === 'number' ? rec.round : null,
    };
  }
  if (pending.kind === 'propose_batch') {
    // M-236: several independent tier-1 questions asked as one.
    const recs = Array.isArray(rec.records) ? rec.records : [];
    return {
      kind: 'propose_batch',
      lines: recs.map((r) => r && r.line).filter((n) => typeof n === 'number'),
      attempt: 0,
      round: typeof rec.round === 'number' ? rec.round : null,
    };
  }
  return { kind: String(pending.kind ?? 'unknown'), line: null, attempt: null, round: null };
}

// THE VERDICT, OFF THE RECORD WHEN THE RECORD HAS IT (M-236). The harness
// now writes what verify made of every candidate into the state file
// (`outcomes`, keyed line/attempt/round) as the loop replays, so the verdict
// is READ there — exact for every attempt, the last one and a batch member
// included. A folded answer may still await the linear verification walk;
// no next-question shape or unused attempt budget can prove its acceptance.
function outcomeAt(st, line, attempt, round) {
  const outs = st && Array.isArray(st.outcomes) ? st.outcomes : [];
  for (let i = outs.length - 1; i >= 0; i--) {
    const o = outs[i];
    if (!o || typeof o !== 'object') continue;
    if (o.line === line && o.attempt === attempt && (o.round ?? null) === (round ?? null)) return o;
  }
  return null;
}

// THE GROUP VERDICT, OFF ITS OWN RECORD (M-253, 2026-09-06). The harness
// writes what verify made of every joint rewrite to `group_outcomes`, keyed
// (members, round) — its own list, because every reader of `outcomes` keys
// on `line`. Before this a tier-2 answer folded as `unknown` with no
// reasons, always, so a writer whose group rewrite was rejected three
// rounds running saw three silences.
function groupOutcomeAt(st, members, round, attempt = null, question = null) {
  const outs = st && Array.isArray(st.group_outcomes) ? st.group_outcomes : [];
  const want = Array.isArray(members) ? members.map(Number).join(',') : null;
  if (want == null) return null;
  for (let i = outs.length - 1; i >= 0; i--) {
    const o = outs[i];
    if (!o || typeof o !== 'object' || !Array.isArray(o.members)) continue;
    if (
      o.members.map(Number).join(',') === want &&
      (o.round ?? null) === (round ?? null) &&
      (o.attempt ?? null) === attempt &&
      (o.question_sha256 ?? null) === question
    )
      return o;
  }
  return null;
}

// THE FOLD, BY JOURNAL DIFF (LOOP_REDESIGN.md §2.2 option B and §2.8 D;
// owner's ruling 2026-10-02). It used to read only the incoming
// `pending.answer`, so a batch member the walk had not reached yet came back
// `unknown` / `unverified`, and its eventual verdict was never published at
// all (defect 2, reproduced in Phase 1). Now every call compares the records
// in the state it RETURNS with those in the state it was handed:
//   - every new or changed outcome, group outcome or pass-by disposition is
//     published, by the call that wrote it, as `accepted`, `rejected` or
//     `not_applied` (source `outcome`);
//   - every answer on record with no record yet is published as `pending`,
//     waiting on the question now asked, or on the next call when the run
//     stopped before reaching it (source `waiting`).
// One row is an object, as a single answer's fold always was; several are an
// array, as a batch's always was. `unknown` remains only for a row this cannot
// match, which no state minted by this connector produces.
const _lineKey = (o) => `${o.line}|${o.attempt ?? 0}|${o.round ?? ''}`;
const _groupKey = (o) =>
  `${(o.members || []).map(Number).join(',')}|${o.round ?? ''}|${o.attempt ?? ''}|${o.question_sha256 ?? ''}`;
const _lines = (ns) => (ns && ns.length ? ns.map((n) => `L${n}`).join(', ') : 'an earlier line');
const WHY_NOT_APPLIED = {
  closed: (by) =>
    `not judged: its finding was already closed by the accepted rewrite of ${_lines(by)}`,
  rewritten: (by) => `not judged: this line was rewritten by the accepted rewrite of ${_lines(by)}`,
  no_finding: () => 'not judged: no finding stands on this line in the current draft',
};

// WHERE A RUN STANDS, for the no-progress count (LOOP_REDESIGN.md §2.8 E;
// owner ruling Q4, 2026-10-02). Two states are at the same position when the
// saved position (phase, round, place in the pass, and the menus already built
// for a question under construction), the number of verdict and pass-by
// records, and the question pending are all the same. The count itself and
// the seal are left out, so carrying the count never reads as progress.
function positionOf(st) {
  if (!st || typeof st !== 'object') return null;
  const loop = st.cursor?.loop || {};
  return JSON.stringify([
    loop.phase ?? null,
    loop.round ?? null,
    loop.at ?? null,
    Array.isArray(loop.menus) ? loop.menus.length : 0,
    (st.outcomes || []).length,
    (st.group_outcomes || []).length,
    (st.dispositions || []).length,
    st.pending ? { kind: st.pending.kind, record: st.pending.record } : null,
  ]);
}

// -> the count of consecutive calls that ended without an answer and without
// moving the run, carried in the state this call returns. Only an exit-5 stop
// or a killed call is compared; any advance resets it to 0. Reported, never
// refused: no call is ever turned away for it.
function stallsOf(prevStateText, st) {
  let prev;
  try {
    prev = typeof prevStateText === 'string' ? JSON.parse(prevStateText) : prevStateText;
  } catch {
    return 0;
  }
  if (!prev || typeof prev !== 'object') return 0;
  const before = positionOf(prev);
  return before !== null && before === positionOf(st)
    ? (Number.isInteger(prev.stalls) && prev.stalls > 0 ? prev.stalls : 0) + 1
    : 0;
}

const NO_PROGRESS_AT = 2;
const noProgressNote = (n, st) =>
  ` NO PROGRESS: ${n} calls in a row ended at the same position (` +
  `${st?.cursor?.loop?.phase ?? 'the start'}, round ${st?.cursor?.loop?.round ?? '?'}, on a ` +
  `${(st?.accepted_lines || []).length}-line draft). This draft does not fit one call on this ` +
  'server; the run is kept and a further call is not refused.';

function foldedOf(prevStateText, st) {
  let prev;
  try {
    prev = typeof prevStateText === 'string' ? JSON.parse(prevStateText) : prevStateText;
  } catch {
    return null;
  }
  if (!prev || typeof prev !== 'object' || !st || typeof st !== 'object') return null;
  const list = (x, k) =>
    x && Array.isArray(x[k]) ? x[k].filter((o) => o && typeof o === 'object') : [];
  const before = (k, keyOf) => new Map(list(prev, k).map((o) => [keyOf(o), JSON.stringify(o)]));
  const answers = new Map(list(st.answered, 'propose').map((r) => [_lineKey(r), r]));
  const groupAnswers = new Map(list(st.answered, 'propose_group').map((r) => [_groupKey(r), r]));
  const rows = [];
  const clip = (t) => (typeof t === 'string' ? t : JSON.stringify(t ?? '')).slice(0, 300);
  const reasonsOf = (o) =>
    Array.isArray(o.reasons) ? o.reasons.map((r) => String(r).slice(0, 300)) : [];
  const seenOut = before('outcomes', _lineKey);
  const recorded = new Set();
  for (const o of list(st, 'outcomes')) {
    const k = _lineKey(o);
    recorded.add(k);
    if (seenOut.get(k) === JSON.stringify(o)) continue;
    rows.push({
      kind: 'propose',
      line: o.line,
      attempt: o.attempt ?? 0,
      round: o.round ?? null,
      answer: clip(o.text ?? answers.get(k)?.text),
      verdict: o.accepted === true ? 'accepted' : o.accepted === false ? 'rejected' : 'unknown',
      reasons: reasonsOf(o),
      source: 'outcome',
    });
  }
  const seenGroup = before('group_outcomes', _groupKey);
  const groupRecorded = new Set();
  for (const o of list(st, 'group_outcomes')) {
    const k = _groupKey(o);
    groupRecorded.add(k);
    if (seenGroup.get(k) === JSON.stringify(o)) continue;
    rows.push({
      kind: 'propose_group',
      members: (o.members || []).map(Number),
      attempt: o.attempt ?? null,
      round: o.round ?? null,
      question_sha256: o.question_sha256 ?? null,
      answer: clip(o.text),
      verdict: o.accepted === true ? 'accepted' : o.accepted === false ? 'rejected' : 'unknown',
      reasons: reasonsOf(o),
      source: 'outcome',
    });
  }
  const seenDisp = before('dispositions', _lineKey);
  for (const d of list(st, 'dispositions')) {
    const k = _lineKey(d);
    recorded.add(k);
    if (seenDisp.get(k) === JSON.stringify(d)) continue;
    const why = WHY_NOT_APPLIED[d.why] || (() => 'not judged');
    rows.push({
      kind: 'propose',
      line: d.line,
      attempt: d.attempt ?? 0,
      round: d.round ?? null,
      answer: clip(answers.get(k)?.text),
      verdict: 'not_applied',
      reasons: [why(Array.isArray(d.by) ? d.by : [])],
      by: Array.isArray(d.by) ? d.by.map(Number) : [],
      source: 'outcome',
    });
  }
  const asked = st.pending && typeof st.pending === 'object' ? askedOf(st.pending) : null;
  const waitingOn = asked
    ? asked.members || asked.lines || (asked.line != null ? [asked.line] : [])
    : [];
  const waiting = waitingOn.length
    ? `pending: waiting on ${_lines(waitingOn)}, the question asked now`
    : 'pending: the run stopped before reaching it; continue with no answer';
  for (const [k, r] of answers) {
    if (recorded.has(k)) continue;
    rows.push({
      kind: 'propose',
      line: r.line,
      attempt: r.attempt ?? 0,
      round: r.round ?? null,
      answer: clip(r.text),
      verdict: 'pending',
      reasons: [waiting],
      waiting_on: waitingOn.map(Number),
      source: 'waiting',
    });
  }
  for (const [k, r] of groupAnswers) {
    if (groupRecorded.has(k)) continue;
    rows.push({
      kind: 'propose_group',
      members: (r.members || []).map(Number),
      attempt: r.attempt ?? null,
      round: r.round ?? null,
      question_sha256: r.question_sha256 ?? null,
      answer: clip(Array.isArray(r.new) ? r.new.join('\n') : r.text),
      verdict: 'pending',
      reasons: [waiting],
      waiting_on: waitingOn.map(Number),
      source: 'waiting',
    });
  }
  if (!rows.length) return null;
  return rows.length === 1 ? rows[0] : rows;
}

// A short fingerprint of the draft a call carried, so the cycles of one song
// (draft, park, rewrite, draft) can be told apart in the rows.
function draftFp(draft) {
  if (!Array.isArray(draft)) return null;
  return createHash('sha1').update(draft.join('\n'), 'utf8').digest('hex').slice(0, 10);
}

// THE STOP'S STATUS, IN THREE WORDS RATHER THAN TWO (M-186, 2026-09-02): a
// whole-only exit 3 — no line open, a WHOLE-DRAFT FLAG standing — was
// labelled `stopped_with_open_lines` with `loop_unresolved` 0, which names
// a cause the verdict itself contradicts. Read off the verdict's own loop
// record, never re-derived from the report.
function loopStatusOf(code, verdict) {
  if (code === 0)
    // The final allowed repair can clear the draft before another loop-start
    // success check. Preserve ROUND_LIMIT as the walk's actual stop reason;
    // the authenticated final grade decides whether the resulting song passed.
    return verdict.measurement_status === 'finished' &&
      verdict.findings_measured === true &&
      verdict.certified === true &&
      assessmentCoverageValid(verdict.coverage) &&
      verdict.coverage.certified === true &&
      verdict.flags === 0 &&
      verdict.whole_flags === 0 &&
      verdict.loop_unresolved === 0 &&
      verdict.loop_whole_flags === 0 &&
      // `banned_pairs` is not asked a second time: on a writing path a ban
      // is a FLAG (`WRITING_BAN_CODES`), so `flags === 0` above already
      // means no ban stands.
      Array.isArray(verdict.final_draft) &&
      verdict.final_draft.length > 0
      ? 'finished_clean'
      : 'uncertified';
  const open = typeof verdict.loop_unresolved === 'number' ? verdict.loop_unresolved : 0;
  const whole = Array.isArray(verdict.loop_whole_flag_codes)
    ? verdict.loop_whole_flag_codes.length
    : 0;
  if (open === 0 && whole > 0) return 'stopped_with_whole_draft_flags';
  return 'stopped_with_open_lines';
}

// THE HARNESS'S OWN REFUSAL HEADLINE (2026-09-02, `MISSING.md` M-168's
// swerve). `_refuse` prints `  REFUSED — {msg}` and exits 2, and the CLI's
// other exit-2 prints (the candidates and mandate refusals) spell the same
// headline. Round 10 banked two lyric_sweep calls and a lyric_plan call at
// exit 2 with `error: null` and NOTHING else on the record, so nobody can now
// say whether the window held no seed, a predicate was misspelled or the
// declaration was unbuildable — three different remedies. The first headline
// is the reason; extraction, never re-derivation (the M-169 pattern), and
// pinned against the harness's own print statement rather than a fixture
// this file wrote.
function extractRefusal(report) {
  const m = /^\s*REFUSED — ([^\n]+)/m.exec(report || '');
  return m ? m[1].trim() : null;
}

// AND NOTHING CALLED IT (M-279, repair 4). `extractRefusal` has read the
// headline since M-168 and no caller ever existed: `verdictOf` set
// `v.refusal` only from the authenticated record, and only where that record
// is version 1 AND its status is `refused`. Every exit-2 result that fails
// either test therefore banked `refusal: null` — the connector's OWN
// output-cap refusal (`failure` below prints a headline and stamps no
// record), a control frame lost to the kill that raised the exit, a record
// under another status, a build that stamped none. Run 34626453606's
// TWENTY-FOUR `lyric_grade` refusals are that hole: all exit 2, all
// `refusal: null`, and the two questions that run owes cannot be asked of it
// at all. The printed headline first, else the last line the harness wrote
// to stderr, bounded. The authenticated refusal still wins where there is
// one. RETAINED, NEVER PUBLISHED: a refusal can quote a private title, a
// lyric or a capability, so `scripts/battery_inspect.mjs` classifies this
// string into its closed vocabulary and prints no headline of its own.
const REFUSAL_HEADLINE_MAX = 400;
function refusalHeadlineOf(r) {
  const printed = extractRefusal(r.stdout);
  if (printed) return printed.slice(0, REFUSAL_HEADLINE_MAX);
  const lines = String(r.stderr || '')
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean);
  return lines.length ? lines[lines.length - 1].slice(0, REFUSAL_HEADLINE_MAX) : null;
}

// THE KITCHEN'S BILL (M-254), read off the proposer's own per-call lines —
// the LAST line carries the running totals, so a run the budget killed
// mid-loop still reports what it spent. Absent lines → zero calls, said as
// such (`proposer_calls: 0`), never as missing keys.
function extractProposerRecord(stdout, record = null) {
  if (record && typeof record === 'object') {
    const fields = [
      'model',
      'calls',
      'attempts',
      'ms',
      'tokens_in',
      'tokens_out',
      'tokens_thoughts',
      'tokens_cached',
      'tokens_total',
      'empty',
      'retries',
      'wait_s',
      'status',
      'in_flight',
      'usage_unknown',
      'finish_reason',
      'failure_code',
      'prompt_feedback',
    ];
    return Object.fromEntries(
      fields.filter((k) => record[k] !== undefined).map((k) => [`proposer_${k}`, record[k]])
    );
  }
  const lines = [
    ...stdout.matchAll(
      /PROPOSER CALL (\d+): (\S+) (\d+) ms in=(\d+) out=(\d+)(?: finish=(\S+))? \| kitchen model=(\S+) calls=(\d+) ms=(\d+) in=(\d+) out=(\d+) empty=(\d+) retries=(\d+)(?: wait=(\d+))?/g
    ),
  ];
  if (!lines.length) return { proposer_calls: 0 };
  const last = lines[lines.length - 1];
  return {
    proposer_model: last[7],
    proposer_calls: Number(last[8]),
    proposer_ms: Number(last[9]),
    proposer_tokens_in: Number(last[10]),
    proposer_tokens_out: Number(last[11]),
    proposer_empty: Number(last[12]),
    proposer_retries: Number(last[13]),
    proposer_wait_s: last[14] != null ? Number(last[14]) : 0,
    proposer_ms_max: Math.max(...lines.map((m) => Number(m[3]))),
  };
}

const SHA256_RE = /^[0-9a-f]{64}$/;
const JOURNAL_ID_RE = /^[0-9a-f]{32}$/;
const sha256 = (value) => createHash('sha256').update(value, 'utf8').digest('hex');
// THE HASH A PLAN IS KNOWN BY, in one place: the plan as parsed from the
// planner's own file. lyric_plan and lyric_grade stamp it on their verdicts,
// lyric_revise compares it with the one a host sent beside the call, and the
// host's gate checks a plan verdict's hash against its own of the same value
// (lyric_workflow.js, recordCreation).
const planSha256Of = (plan) => createHash('sha256').update(JSON.stringify(plan)).digest('hex');

// These are verifier receipts, not a count inferred from proposals, changed
// words, or an unused attempt budget. Native journals retain the full reasons;
// repeated chat rows carry the compact identity and exact application proof.
function verificationEvidenceOf(r) {
  const record = r.lyric_result?.version === 1 ? r.lyric_result : null;
  const checkpoint = r.checkpoint?.version === 1 ? r.checkpoint : null;
  const source =
    record && Object.hasOwn(record, 'verified_outcomes')
      ? record
      : checkpoint && Object.hasOwn(checkpoint, 'verified_outcomes')
        ? checkpoint
        : null;
  const unavailable = (error) => ({
    verified_outcomes: null,
    verified_outcomes_error: error,
    verified_outcomes_draft_sha256: null,
    journal_id: null,
  });
  if (!source) return unavailable('No authenticated verifier outcome inventory is available.');
  const journal = source.journal_id ?? source.resume_proof?.journal_id;
  const draft = source.final_draft ?? source.accepted_lines ?? record?.final_draft;
  if (
    !JOURNAL_ID_RE.test(journal) ||
    !Array.isArray(source.verified_outcomes) ||
    !Array.isArray(draft) ||
    !draft.every((line) => typeof line === 'string')
  )
    return unavailable('Malformed authenticated verifier inventory or accepted artifact.');
  const projected = new Map();
  const natural = (n) => Number.isSafeInteger(n) && n >= 0;
  for (const entry of source.verified_outcomes) {
    if (
      !entry ||
      !SHA256_RE.test(entry.outcome_id) ||
      !SHA256_RE.test(entry.question_sha256) ||
      !['propose', 'propose_group'].includes(entry.kind) ||
      !natural(entry.proposal_index) ||
      !(entry.round === null || natural(entry.round)) ||
      !(entry.attempt === null || natural(entry.attempt)) ||
      !Array.isArray(entry.members) ||
      !entry.members.length ||
      new Set(entry.members).size !== entry.members.length ||
      !entry.members.every((n) => Number.isSafeInteger(n) && n >= 1 && n <= draft.length) ||
      typeof entry.accepted !== 'boolean' ||
      typeof entry.applied !== 'boolean' ||
      !SHA256_RE.test(entry.before_draft_sha256) ||
      !SHA256_RE.test(entry.after_draft_sha256) ||
      (entry.applied &&
        (!entry.accepted || entry.applied_draft_sha256 !== entry.after_draft_sha256)) ||
      (!entry.applied && entry.applied_draft_sha256 != null)
    )
      return unavailable('Malformed authenticated verifier outcome; no outcome count is proven.');
    const compact = Object.fromEntries(
      [
        'outcome_id',
        'kind',
        'proposal_index',
        'question_sha256',
        'round',
        'attempt',
        'members',
        'accepted',
        'applied',
        'before_draft_sha256',
        'after_draft_sha256',
        'applied_draft_sha256',
      ]
        .filter((key) => entry[key] !== undefined)
        .map((key) => [key, entry[key]])
    );
    if (
      projected.has(entry.outcome_id) &&
      JSON.stringify(projected.get(entry.outcome_id)) !== JSON.stringify(compact)
    )
      return unavailable('Conflicting authenticated verifier outcome identities.');
    projected.set(entry.outcome_id, compact);
  }
  return {
    verified_outcomes: [...projected.values()],
    verified_outcomes_error: null,
    verified_outcomes_draft_sha256: sha256(JSON.stringify(draft)),
    journal_id: journal,
  };
}

function resumeEvidenceOf(r) {
  const record = r.lyric_result?.version === 1 ? r.lyric_result : null;
  const checkpoint = r.checkpoint?.version === 1 ? r.checkpoint : null;
  const proof = record?.resume_proof ?? checkpoint?.resume_proof;
  const unavailable = (error) => ({ resume_proof: null, resume_proof_error: error });
  if (!proof) return unavailable('No authenticated checkpoint replay receipt is available.');
  if (
    proof.version !== 1 ||
    !JOURNAL_ID_RE.test(proof.journal_id) ||
    typeof proof.checkpoint_loaded !== 'boolean' ||
    typeof proof.replay_prefix_consumed !== 'boolean' ||
    !SHA256_RE.test(proof.input_draft_sha256) ||
    !SHA256_RE.test(proof.accepted_draft_sha256_at_start) ||
    !Array.isArray(proof.applied_outcome_ids_at_start) ||
    !proof.applied_outcome_ids_at_start.every((id) => SHA256_RE.test(id)) ||
    new Set(proof.applied_outcome_ids_at_start).size !==
      proof.applied_outcome_ids_at_start.length ||
    ![
      'completed_proposals_at_start',
      'completed_proposals_replayed',
      'new_proposer_dispatches',
      'completed_proposal_redispatches',
    ].every((key) => Number.isSafeInteger(proof[key]) && proof[key] >= 0) ||
    proof.completed_proposals_replayed > proof.completed_proposals_at_start ||
    (proof.checkpoint_loaded
      ? !SHA256_RE.test(proof.input_checkpoint_sha256)
      : proof.input_checkpoint_sha256 !== null)
  )
    return unavailable('Malformed authenticated checkpoint replay receipt.');
  const compact = Object.fromEntries(
    [
      'version',
      'journal_id',
      'checkpoint_loaded',
      'input_checkpoint_sha256',
      'input_draft_sha256',
      'accepted_draft_sha256_at_start',
      'applied_outcome_ids_at_start',
      'completed_proposals_at_start',
      'completed_proposals_replayed',
      'new_proposer_dispatches',
      'completed_proposal_redispatches',
      'replay_prefix_consumed',
    ].map((key) => [key, proof[key]])
  );
  if (proof.checkpoint_loaded) {
    if (
      !r.checkpoint_input_sha256 ||
      proof.input_checkpoint_sha256 !== r.checkpoint_input_sha256 ||
      !SHA256_RE.test(r.checkpoint_wire_sha256)
    )
      return unavailable('Checkpoint replay receipt does not bind the exact supplied checkpoint.');
    compact.wire_checkpoint_sha256 = r.checkpoint_wire_sha256;
  } else if (r.checkpoint_input_sha256)
    return unavailable('Checkpoint replay receipt did not acknowledge the supplied checkpoint.');
  return { resume_proof: compact, resume_proof_error: null };
}

// The harness writes its report for a person at its command line. A connector
// caller cannot run `python3 lyric_harness.py …`, and the worker's temporary
// files mean nothing outside this process, so the published report names the
// connector tool instead and hides the paths. Ticket references (M-123) are the
// harness's internal bookkeeping and are dropped; its doctrine citations point
// at published rules (lyric-harness/CLAUDE.md) and stay.
const HARNESS_VERB_TOOL = {
  plan: 'lyric_plan',
  song: 'lyric_grade',
  brief: 'lyric_check',
  finish: 'lyric_revise',
  revise: 'lyric_revise',
  screen: 'lyric_screen',
  sweep: 'lyric_sweep',
  recover: 'lyric_recover',
  verify: 'lyric_verify',
  types: 'lyric_types',
};
export function screenLimit(placements) {
  const names = Object.keys(placements ?? {});
  if (!names.length) return undefined;
  return `lyric_screen checks single words only. Screen every gradable pair. For ${names.join(', ')}, lyric_grade checks the full spans in the draft.`;
}

function publishedReport(text) {
  if (typeof text !== 'string') return text;
  return (
    text
      .replace(/python3 lyric_harness\.py (\w+)([^\n]*)/g, (_all, verb, rest) => {
        const tool = HARNESS_VERB_TOOL[verb];
        if (!tool) return 'the matching lyric_* tool';
        const seed = /--seed[= ](-?\d+)/.exec(rest);
        return seed ? `${tool} with seed ${seed[1]}` : tool;
      })
      .replace(/(?:defer:|replay:)?\/tmp\/[^\s"'—,;)]+/g, '[server temporary file]')
      // A PARENTHESISED TICKET, in the three shapes the harness writes it: bare
      // (`(M-184)`, `(M-191; M-192)`), with the register named (`` (`MISSING.md`
      // M-81(B)) ``) and with a sub-part (`M-81(B)`). Only the first shape was
      // matched until a live sweep published "since `MISSING.md` M-84 means" to a
      // caller — and that one is NOT removable here, because striking the words
      // out of the middle of a sentence leaves "which since  means". A bare
      // reference is fixed where it is WRITTEN (`SWEEP_MEASURES`, gated by
      // `quality/test_plan.py` §21); this is the net for the removable shape.
      .replace(
        / ?\((?:(?:`?MISSING\.md`? )?[MG]-\d+[a-z]?(?:\([A-Z]\))?)(?:[,;/] ?(?:`?MISSING\.md`? )?[MG]-\d+[a-z]?(?:\([A-Z]\))?)*\)/g,
        ''
      )
  );
}

// WHAT STANDS: a flag. One definition, read by the verdict's own `standing`
// field and by the session's short verdict (verdict_view.js), so the two
// cannot differ. ~~or a mandated pair on the two-tier ban~~ — dropped
// 2026-10-04 (owner's ruling): banned pairs are still counted in
// `banned_pairs` and named in `banned`, but they do not stand.
export const BAN_CODES = ['HOMEOTELEUTON', 'MODAL_RHYME'];
export const isStanding = (f) => f.severity === 'flag';

function verdictOf(r) {
  // Only the per-process authenticated record carries machine truth. The report
  // can quote arbitrary lyrics, including text that looks exactly like a stamp.
  const record = r.lyric_result;
  const v = {
    exit_code: r.code,
    meaning:
      EXIT_MEANING[r.code] || `subprocess failure (${r.code}): ${(r.stderr || '').slice(0, 400)}`,
    report: publishedReport(r.stdout),
    ...verificationEvidenceOf(r),
    ...resumeEvidenceOf(r),
  };
  if (r.code === 1 && r.stderr) {
    v.stderr = String(r.stderr).slice(-8000);
    v.stderr_truncated = String(r.stderr).length > 8000;
  }
  if (typeof r.path === 'string') v.path = r.path;
  if (typeof r.ms === 'number') v.ms = r.ms;
  if (r.proposer_record) Object.assign(v, extractProposerRecord('', r.proposer_record));
  if (r.accounting) {
    v.accounting = r.accounting;
    // A broker with no admitted/settled request proves replay made no paid
    // call. Missing Python prose alone cannot prove that zero.
    if (
      !r.proposer_record &&
      Array.isArray(r.accounting.events) &&
      r.accounting.events.length === 0 &&
      r.accounting.reservedUsd === 0 &&
      r.accounting.unknownUsd === 0
    )
      v.proposer_calls = 0;
  }
  if (r.accounting_unknown) v.proposer_usage_unknown = true;
  if (r.timed_out) v.timed_out = true;
  if (r.cancelled) v.cancelled = true;
  // M-279, ABOVE THE EARLY RETURN ON PURPOSE. A killed call has no
  // authenticated record, so everything below this point is unreachable for
  // exactly the thirteen rows that needed it most. The bridge stamps the
  // wall that bound the call (repair 2), the coarse stage it was in when it
  // ended (repair 3) and whatever progress its own control records had
  // already shown (repair 1); all three ride the verdict from here.
  if (r.tool_deadline) v.tool_deadline = r.tool_deadline;
  if (r.retained) v.retained = r.retained;
  // Repair 4: the reason an exit 2 refused. Overwritten below by the
  // authenticated headline where the record carries one.
  if (r.code === 2) {
    const headline = refusalHeadlineOf(r);
    if (headline) v.refusal = headline;
  }
  const coverage = record?.coverage || r.checkpoint?.coverage;
  if (coverage) {
    v.coverage = coverage;
    v.certified = coverage.certified === true;
  }
  if (!record || record.version !== 1) {
    v.certified = false;
    v.measurement_status = 'no_authenticated_verdict';
    if (r.code === 0)
      v.meaning = 'answered — no authenticated grading verdict; whole-draft findings are unknown';
    return v;
  }
  v.measurement_status = record.status;
  if (record.schema_instance_evidence?.version === 1)
    v.schema_instance_evidence = record.schema_instance_evidence;
  // The supplement this verdict was read under ({supplement_id, sha256}, both
  // null for CMUdict alone), from the authenticated record only.
  const lexicon = lexiconIdentityOf(record);
  if (lexicon) v.lexicon = lexicon;
  if (Array.isArray(record.pronunciations)) v.pronunciations = record.pronunciations;
  if (record.pronunciation_options) v.pronunciation_options = record.pronunciation_options;
  if (record.numbered_mandate) v.numbered_mandate = record.numbered_mandate;
  if (Array.isArray(record.numbering_notices)) v.numbering_notices = record.numbering_notices;
  if (r.code === 2 && ['graded', 'finished'].includes(record.status))
    v.meaning =
      'measured — coverage incomplete; this is an uncertified draft, not a successful song';
  if (r.code === 2 && record.status === 'refused' && typeof record.refusal === 'string')
    v.refusal = record.refusal;
  // A refused plan's kind, from the planner's own record: about what this
  // seed drew (another seed may plan) or about the request (every seed is
  // refused the same way), with a joint refusal's codes and findings.
  if (r.code === 2 && record.status === 'refused' && record.plan_refusal?.version === 1)
    v.plan_refusal = record.plan_refusal;
  if (typeof record.memo_state === 'string') v.memo_state = record.memo_state;
  // Why a saved position could not be used, when one existed (owner's ruling
  // 2026-10-02, Q5; LOOP_REDESIGN.md §2.0). `replayed_answers` and
  // `cursor_resumed` stay in the harness's own record, unpublished.
  if (typeof record.cursor_stripped === 'string') v.cursor_stripped = record.cursor_stripped;
  for (const key of ['memo_hit', 'memo_asked', 'stale_answers', 'plan_lines'])
    if (Number.isInteger(record[key]) && record[key] >= 0) v[key] = record[key];
  const findings = Array.isArray(record.findings)
    ? [...new Map(record.findings.map((f) => [JSON.stringify(f), f])).values()]
    : [];
  // A comparison, plan, recovery, suspension or refusal has no final
  // findings census. Empty defaults on those paths would claim zero bans or
  // flags in work that was never fully measured. Only an authenticated
  // grading/finish inventory supports these counts; coverage remains separate.
  const measuredFindings =
    ['graded', 'finished'].includes(record.status) && Array.isArray(record.findings);
  v.findings_measured = measuredFindings;
  if (!measuredFindings) v.certified = false;
  if (measuredFindings) {
    v.findings = findings;
    v.flags = findings.filter((f) => f.severity === 'flag' && f.locations?.length).length;
    v.whole_flags = findings.filter((f) => f.severity === 'flag' && !f.locations?.length).length;
    v.notes = findings.filter((f) => f.severity === 'note').length;
    const banned = findings.filter((f) => BAN_CODES.includes(f.code));
    v.banned_pairs = banned.length;
    // `binding` is the grade's own record of WHERE each ban sits: the bound
    // word and the mandate's place for it on each line. A placed group bans
    // a first word or a word 3, not the end word the line happens to end on.
    v.banned = banned.map((f) => ({
      code: f.code,
      lines: f.locations || [],
      finding: f.message,
      ...(Array.isArray(f.binding) ? { binding: f.binding } : {}),
    }));
    // The harness names structured pairs outside the rhyme-ban check. Actual
    // satisfied rhymes remain checked even under a non-default structure.
    // A count over no asked pair is null, never a clean zero.
    const scope = record.ban_scope;
    if (scope && Array.isArray(scope.not_asked) && scope.not_asked.length) {
      v.ban_not_asked = scope.not_asked;
      if (scope.asked === 0) {
        v.banned_pairs = null;
        v.banned_pairs_reason =
          'not asked: no mandated pair was eligible for the two-tier rhyme-ban check; see ban_not_asked for the structured pairs outside its scope';
      }
    }
    v.unreadable_findings = findings.filter((f) => /UNREADABLE|UNJUDGED|REFUSED/.test(f.code));
    v.unreadable = v.unreadable_findings.length;
    const uncalibrated = findings.filter((f) => f.code === 'STRUCTURE_UNCALIBRATED');
    if (uncalibrated.length)
      v.structures_uncalibrated = uncalibrated.map((f) => f.message).join('; ');
    v.standing = findings
      .filter(isStanding)
      .map(
        (f) =>
          `${f.locations?.length ? f.locations.map((n) => 'L' + n).join('/') : 'WHOLE-DRAFT'}: ` +
          `FINDING [${String(f.severity).toUpperCase()}] ${f.code}: ${f.message}`
      );
  } else if (['graded', 'finished'].includes(record.status)) {
    v.certified = false;
    v.meaning = 'uncertified — the authenticated grading inventory is missing';
  } else if (r.code === 0) {
    v.meaning = `answered — ${record.status} response; whole-draft findings were not measured`;
  }
  if (record.status === 'finished') {
    v.loop_stop_reason = record.stop_reason;
    v.loop_rounds = record.rounds;
    v.loop_unresolved_lines = record.unresolved_lines || [];
    v.loop_unresolved = v.loop_unresolved_lines.length;
    v.loop_whole_flag_codes = record.whole_flags || [];
    v.loop_whole_flags = v.loop_whole_flag_codes.length;
    v.presentation_text = record.presentation_text;
    v.shape_status = record.shape_status;
  }
  if (record.final_draft) {
    v.final_draft = record.final_draft;
    v.final_draft_sha256 = createHash('sha256')
      .update(JSON.stringify(record.final_draft))
      .digest('hex');
  }
  if (r.code === 0 && (v.flags || v.whole_flags))
    v.meaning = `answered — ${v.flags} per-line and ${v.whole_flags} whole-draft flag(s) stand`;
  // A verb whose exit gates are not song's (brief) answers 0 with coverage
  // incomplete; the meaning says so rather than leaving it to the code.
  if (r.code === 0 && v.findings_measured && v.certified === false)
    v.meaning +=
      '; coverage INCOMPLETE — uncertified (coverage.refused_obligations names what was not judged)';
  return v;
}

// THE CHECK'S EXIT, READ FROM ITS VERDICT (owner's ruling, 2026-11-15). The
// `brief` verb exits 0 whenever it answers, so a pasted song with a standing
// flag, or with a pair nobody could judge, came back exit 0, and a caller who
// read the code read "nothing wrong". The check publishes the exits the grade
// publishes, read from the same verdict fields: 2 when coverage is
// incomplete, 3 when a flag stands, 0 when nothing stands. Coverage is asked
// first, as `song` asks it. The verb and its record are unchanged, and a
// result with no measured findings keeps the exit and meaning it had.
function applyCheckExit(v) {
  if (v.exit_code !== 0 || v.findings_measured !== true) return v;
  const flags = v.flags || 0;
  const whole = v.whole_flags || 0;
  const standing = `${flags} per-line and ${whole} whole-draft flag(s) stand`;
  if (v.certified !== true) {
    v.exit_code = 2;
    v.meaning =
      'measured — coverage INCOMPLETE, uncertified (see coverage.refused_obligations, in a session use get_operation detail "coverage"); ' +
      (flags || whole ? standing : 'no flag stands on what was judged');
  } else if (flags || whole) {
    v.exit_code = 3;
    v.meaning = `answered — ${standing}`;
  }
  if (v.exit_code === 0) {
    v.meaning =
      'Check complete. No flags stand on the requested layers. A check alone needs no revision.';
  } else {
    v.next = checkNext(v);
    if (v.exit_code === 3) v.next_call = { tool: 'lyric_revise', args: {} };
  }
  return v;
}

// The check's `next`, in the caller's words. At 3 it is the revise call the
// pasted-lyrics route already has (no seed). At 2 it is read off the refused
// rows, as the revise stop's note is (coverage_advice.js): a declaration no
// rewrite can clear is named as one, and unread words are sent to
// `pronunciations`. No single call is named at 2, because the remedy is a
// change to what is declared and only the caller can make it.
function checkNext(v) {
  if (v.exit_code === 3)
    return (
      'Call lyric_revise with these same lines and this same declaration, and no seed; ' +
      'its revise loop works on the flagged lines. If you change any line yourself instead, ' +
      'call lyric_check again on the changed lines. Once a revise run has flagged a line without ' +
      'asking about it, that line keeps its text for up to 3 hours, until the song is certified or a later ' +
      'run on it no longer flags the line (BRIEF_REQUIRED).'
    );
  return unjudgedNext(
    v,
    'In a session read coverage with get_operation detail "coverage". Then call lyric_check again with the same declaration.'
  );
}

// WHAT TO DO ABOUT A MEASURED DRAFT THAT COULD NOT ALL BE JUDGED (exit 2), on
// a check and on a grade alike. Read off the refused rows: a word named with
// its line and its cause comes first, a declaration no rewrite can clear is
// named as one, and the pronunciation step is offered only where a reading
// could be the remedy (a word the dictionary lacks, or readings that
// disagree), never for a word that lacks the place its type reads.
function unjudgedNext(v, again) {
  const { reading, declarations, other } = refusedByRemedy(v);
  const words = unjudgedWords(v);
  const parts = unjudgedWordLines(v);
  if (declarations.length) parts.push(declarationAdvice(v));
  if (other.length)
    parts.push(`Read \`coverage\` for the refused obligation(s) ${other.join(', ')}.`);
  if (reading && (words.unread.length || words.readings))
    parts.push(
      'Some words could not be read: declare them with `pronunciations` or `lexicon_supplement`, or change those words.'
    );
  if (!parts.length) parts.push('Read `coverage` for what was not judged.');
  parts.push(again);
  return parts.join(' ');
}

// THE GRADE'S STAMP, SPELLED FROM ITS VERDICT. `song`'s exit 2 is shared by a
// refusal (nothing measured) and a measured draft whose coverage is
// incomplete, and a stamp read off the code alone called both "refused". The
// stamp reads the verdict's own fields instead, and keeps the shape
// `quality/check_render_form.py` accepts: the banned count last.
function gradeStamp(seed, v) {
  const nBanned = typeof v.banned_pairs === 'number' ? v.banned_pairs : 0;
  let state;
  if (v.measurement_status !== 'graded') state = 'refused, nothing measured';
  else {
    const parts = [];
    if (v.certified !== true) parts.push('coverage INCOMPLETE, uncertified');
    const flags = v.flags || 0;
    const whole = v.whole_flags || 0;
    parts.push(
      flags || whole
        ? `${flags} per-line and ${whole} whole-draft FLAG(S) standing`
        : 'no FLAG stands'
    );
    if (v.banned_pairs === null) parts.push('two-tier ban not asked');
    // A standing ban is one of the FLAGS counted above on a writing path
    // (`WRITING_BAN_CODES`); the count below names how many of them are bans.
    state = parts.join(', ');
  }
  return `[GRADED — seed ${seed} — exit ${v.exit_code}, ${state} — ${nBanned} banned pair(s)]`;
}

// `verify` needs its own verdict. Its authenticated record contains the diff,
// not a complete finding inventory. Deriving counters from an empty default
// previously fabricated banned_pairs:0 even when a ban survived unchanged.
// Those counters are now absent, with findings_measured:false, certified:false
// and an explicit scope. Also, verify exits 0 for both ACCEPTED and REJECTED;
// the authenticated accepted field, not the exit code, answers that question.
//
// AND WHAT verify CANNOT SAY IS PART OF THE ANSWER. It is a DIFF: it speaks
// about what this change FIXED and what it INTRODUCED, never about what
// survived. A pair that was banned before and is still banned after appears
// in neither list, correctly, because nothing about it changed.
function verifyVerdictOf(r) {
  const record = r.lyric_result?.status === 'verified' ? r.lyric_result : null;
  const v = verdictOf(r);
  v.accepted = record ? record.accepted === true : null;
  v.verdict = record ? (v.accepted ? 'ACCEPTED' : 'REJECTED') : null;
  if (record) {
    for (const key of [
      'reasons',
      'coverage',
      'coverage_before',
      'coverage_regressions',
      'layer_coverage_regressions',
      'fixed',
      'new',
      'new_flags',
    ])
      v[key] = record[key];
    v.fixed_count = record.fixed?.length || 0;
    v.introduced_count = record.new?.length || 0;
    v.meaning =
      v.verdict +
      ' — read accepted and reasons; exit zero means the comparison answered. No draft was saved.' +
      (v.accepted
        ? ' The change passed this comparison only.'
        : ' Keep the before lines and retry lyric_verify with a corrected after.');
  }
  v.scope =
    'A revision comparison, not whole-song completion. A banned pair the change introduces is in `new`; one that survived the change untouched is not reported. Read accepted and reasons; lyric_grade (planned) or lyric_check (pasted) assesses the complete draft, and a song is finished only at a lyric_revise stop condition.';
  return v;
}

// A declaration counts as made when it carries a value: an empty string or
// an empty list is what NOBODY DECLARED already means everywhere else here.
const declared = (value) =>
  value !== undefined &&
  value !== null &&
  value !== '' &&
  !(Array.isArray(value) && value.length === 0);
// The declarations a PLAN is drawn from, which a pasted song's run has none of.
const PLAN_ONLY_FIELDS = PLAN_FIELDS.filter(
  (f) => !['seed', 'relation', 'group_types', ...CATALOG_FIELDS].includes(f)
);
// A digest of a run's capability, carried in its states: it names the run
// without being the capability, so a state never grants more than it did.
const runRef = (runId) => sha256(String(runId));

function refuse(msg) {
  const e = new Error(msg);
  e.isRefusal = true;
  return e;
}

// A revise verdict names the plan it ran under, as a grade's does. The verdict
// is the returned object, or the JSON block of a ready result that holds an
// exit code; a result with neither (a refusal in words) is returned as it is.
function withPlanSha(out, planSha256) {
  if (!planSha256 || !out || typeof out !== 'object') return out;
  if (!Array.isArray(out.content))
    return Number.isInteger(out.exit_code) ? { ...out, plan_sha256: planSha256 } : out;
  let stamped = false;
  const content = out.content.map((block) => {
    if (stamped || block?.type !== 'text') return block;
    let v;
    try {
      v = JSON.parse(block.text);
    } catch {
      return block;
    }
    if (!v || typeof v !== 'object' || !Number.isInteger(v.exit_code)) return block;
    stamped = true;
    return { ...block, text: JSON.stringify({ ...v, plan_sha256: planSha256 }) };
  });
  return stamped ? { ...out, content } : out;
}

function checkWords(words) {
  if (words.length < 2 || words.length > MAX_WORDS)
    throw refuse(`between 2 and ${MAX_WORDS} words — got ${words.length}`);
  for (const w of words) {
    if (w.length > MAX_WORD_CHARS) throw refuse(`word too long: ${w.slice(0, 20)}…`);
    if (!WORD_RE.test(w))
      throw refuse(
        `'${w}' is not a single bare word (letters, apostrophes and single hyphens; a letter first, or one apostrophe and then a letter; no '--')`
      );
  }
}

// Control characters the harness's reader treats otherwise than this tool
// does: Python str.splitlines splits a line on each row marked split, and
// str.strip removes every row from a line's ends (JS .trim() removes only the
// vertical tab and the form feed, before this check), so the lines the
// harness reads would not be the lines this tool checked and recorded (brief
// provenance, #665). Each is refused anywhere else in a line.
export const READER_CONTROLS = [
  { ch: '\x0b', name: 'vertical tab, U+000B', split: true },
  { ch: '\x0c', name: 'form feed, U+000C', split: true },
  { ch: '\x1c', name: 'file separator, U+001C', split: true },
  { ch: '\x1d', name: 'group separator, U+001D', split: true },
  { ch: '\x1e', name: 'record separator, U+001E', split: true },
  { ch: '\x1f', name: 'unit separator, U+001F', split: false },
  { ch: '\x85', name: 'next line, U+0085', split: true },
];

function checkLines(lines) {
  if (lines.length < 1 || lines.length > MAX_LINES)
    throw refuse(`between 1 and ${MAX_LINES} lines — got ${lines.length}`);
  for (const l of lines)
    if (typeof l !== 'string') throw refuse('every draft line must be a string');
    else if (/[\r\n\u2028\u2029]/.test(l))
      throw refuse(
        'each array item must be exactly one lyric line; use the newline text field for multiple rows'
      );
    else if (READER_CONTROLS.some((row) => l.includes(row.ch))) {
      const c = READER_CONTROLS.find((row) => l.includes(row.ch));
      throw refuse(
        `a draft line holds a control character (${c.name}) that the reader ${c.split ? 'takes as a line break' : 'strips from the ends of a line'}; remove it and send the line again`
      );
    }
    // Code points, as the published schema (zod) and the Python harness count:
    // UTF-16 `.length` refused lines of 101–200 astral characters (emoji)
    // that both of those accept.
    else if ([...l].length > MAX_LINE_CHARS) throw refuse(`line over ${MAX_LINE_CHARS} chars`);
}

async function withTempDir(fn) {
  let token;
  try {
    token = bridge.admit({
      bytes: requestContext().inputBytes || 0,
      context: requestContext(),
    });
  } catch (error) {
    throw new BridgeStop(bridge.admissionFailure(error));
  }
  let dir;
  try {
    dir = await mkdtemp(path.join(tmpdir(), 'lyric-'));
    return await admissionScope.run(token, () => fn(dir));
  } finally {
    try {
      if (dir) await bridge.cleanup(() => rm(dir, { recursive: true, force: true }));
    } finally {
      token.release();
    }
  }
}

async function withRunLock(args, fn) {
  const release = RUNS.acquire(args.new_run ? null : args.run_id);
  if (!release)
    throw refuse(
      'RUN_BUSY: this run already has a continuation in progress; recover its latest revision before retrying.'
    );
  try {
    return await fn();
  } finally {
    release();
  }
}

// Compare source-bound declarations through the same Python reader as execution.
// Restore the original spelling only after independently mapping both inputs;
// the worker's existing argv fingerprint and saved journal remain unchanged.
async function restoreEquivalentNumbering(args, original, lines, readerScheme) {
  const fields = ['pronunciations', 'groups', 'returns', 'numbering'];
  const moved = movedDeclarations(original, args);
  if (!moved.length || moved.some(({ field }) => !fields.includes(field))) return;
  if (!Array.isArray(lines) || !['v1', 'v2'].includes(readerScheme)) return;
  const candidate = { ...original };
  for (const key of fields) if (args[key] !== undefined) candidate[key] = args[key];
  const canonical = await withTempDir(async (dir) => {
    const file = path.join(dir, 'numbering.txt');
    await writeFile(file, lines.join('\n') + '\n', 'utf8');
    const normalize = async (declarations) => {
      const argv = [
        ...globalsFor({ ...declarations }),
        `--reader-scheme=${readerScheme}`,
        'normalize-numbering',
        file,
      ];
      for (const field of ['groups', 'returns'])
        if (declarations[field]) argv.push(`--${field}=${declarations[field]}`);
      const result = await runVerb(argv);
      return result.code === 0 ? result.lyric_result?.canonical_declarations : null;
    };
    // The worker serializes commands; neither normalization performs grading.
    return [await normalize(original), await normalize(candidate)];
  });
  if (!canonical[0] || !canonical[1] || !isDeepStrictEqual(canonical[0], canonical[1])) return;
  for (const key of fields) {
    if (original[key] === undefined) delete args[key];
    else args[key] = structuredClone(original[key]);
  }
}
function numberingInputForRun(record, args) {
  // A parked run explicitly accepts a rewritten draft. Suspended continuations
  // replay their original input and must not reinterpret it as accepted text.
  return record.status === 'parked' && Array.isArray(args.draft)
    ? args.draft
    : record.replay_draft || record.draft;
}
function recordedNumberingScheme(record) {
  if (record && Object.hasOwn(record, 'reader_scheme')) return record.reader_scheme;
  if (record?.answered && Object.hasOwn(record.answered, 'reader_scheme'))
    return record.answered.reader_scheme;
  return 'v1';
}

function recoverContinuationOnly(args) {
  const fields = ['state', 'checkpoint'].filter((field) => args[field] != null);
  const extra = Object.keys(args).filter(
    (key) =>
      args[key] !== undefined &&
      !['recover_only', 'recovery_part', 'state', 'checkpoint'].includes(key)
  );
  if (fields.length !== 1 || extra.length)
    throw refuse(
      'Recovery requires recover_only:true and exactly one original state or checkpoint; omit writer, answers, draft, run_id and all execution declarations.'
    );
  return recoverState(args[fields[0]], { part: args.recovery_part || 'all' });
}

// THE GLOBALS, AHEAD OF THE VERB (M-189): `--voices` is bare-presence and
// `--fallback=` takes a value, and the CLI reads both before dispatch, so
// they cannot ride `planArgs` (which lands after the verb). Every handler
// that grades a draft spreads this in front of its verb.
// THE INSTANCE REPORT IS NOT BUILT UNLESS IT WILL BE READ (2026-11-15).
// The harness recomputes `schema_instance_evidence` at report time, over every
// registry schema: 1,014 of 1,198 profiled seconds on a 100-line grade. Its
// one reader is the Lyrics page's inspection view, and that view accepts only
// a review's lyric_check (it needs the request binding only that call gets).
// So lyric_check builds it when the call asks (`evidence: true`), and a grade
// or a revise, whose copy no reader could use, does not build it.
const NO_INSTANCE_EVIDENCE = '--no-instance-evidence';

function globalsFor(a) {
  // The basis is resolved before the verb is spelled. lyric_revise resolves
  // it itself, after carrying its run's record in (`continuing`); every other
  // reading tool is new work, so an omission reads the current default.
  if (a) applyLexiconBasis(a);
  const out = [...lexiconGlobals(a)];
  if (a && a.voices === true) out.push('--voices');
  if (a && (a.fallback === 'high' || a.fallback === 'low')) out.push(`--fallback=${a.fallback}`);
  if (a?.numbering !== undefined) out.push(`--numbering=${a.numbering}`);
  if (a?.catalog_function_readings?.length)
    out.push(`--catalog-function-readings=${JSON.stringify(a.catalog_function_readings)}`);
  if (a?.pronunciations !== undefined)
    out.push(`--pronunciations=${JSON.stringify(a.pronunciations)}`);
  return out;
}

// Each group's chosen type as the harness reads it, one argv token of JSON.
const groupTypesArg = (types) =>
  `--group-types=${JSON.stringify(types.map(({ group, type }) => ({ group, type })))}`;

async function pastedFormMandate(a, lines) {
  let selection;
  try {
    selection = await prepareFormReview(a);
  } catch (error) {
    if (error instanceof TypeError || error instanceof RangeError) throw refuse(error.message);
    throw error;
  }
  let catalogCheck;
  if (selection) {
    const printed = printedPhraseSetting(selection.plan);
    const mandate = formMandate(
      printed?.plan.lines.length === lines.length ? printed.plan : selection.plan
    );
    mandate.variant = selection.plan.variant;
    if (mandate.status !== 'ready')
      throw refuse(
        `Catalog form ${mandate.id} is ${mandate.status}: ${JSON.stringify(mandate.needs)}`
      );
    if (selection.plan.id === 'prose-poem')
      mandate.minimumLines = mandate.lineCount = selection.plan.tree[0].children.length;
    const steps = printedSteps(selection.plan);
    if (steps) mandate.minimumLines = mandate.lineCount = steps.reduce((n, size) => n + size, 0);
    const count = lines.length;
    if (mandate.lineCount != null && count !== mandate.lineCount)
      throw refuse(
        `Catalog form ${mandate.id} requires ${mandate.lineCount} sung lines; received ${count}`
      );
    if (mandate.minimumLines != null && count < mandate.minimumLines)
      throw refuse(
        `Catalog form ${mandate.id} requires at least ${mandate.minimumLines} sung lines; received ${count}`
      );
    if (a.scheme && (mandate.groups || mandate.returns))
      throw refuse('Use the catalog rhyme and return groups without a letter scheme');
    // A custom relation or structure can change the sound test and its
    // anchoring position. Preserve the selected form's end-rhyme meaning.
    if (mandate.groups) {
      // Catalog letters usually give equivalence classes without a
      // historical phonology. Name this English writing interpretation.
      const endRhymes = [
        'type:perfect rhyme (last stressed syllable)',
        'class:RHYME',
        'class:PROMOTED_RHYME',
        'class:RIME_RICHE',
      ];
      if ((a.relation && !endRhymes.includes(a.relation)) || a.group_types?.length || a.structures)
        throw refuse(
          `The selected catalog end-rhyme check accepts ${endRhymes.join(', ')}. Other relations and structures require a separate check.`
        );
      a.relation ||= endRhymes[0];
    }
    for (const key of ['groups', 'returns']) {
      if (!mandate[key]) continue;
      if (a[key] && a[key] !== mandate[key])
        throw refuse(
          `Explicit ${key} conflicts with ${mandate.id}; its ${key} are ${mandate[key]}`
        );
      if (mandate[key].length > MAX_MANDATE_CHARS)
        throw refuse(`The selected form exceeds the writing grader’s maximum ${key} length`);
      a[key] = mandate[key];
    }
    const rhyme_mandate = {};
    for (const key of [
      'scheme',
      'groups',
      'returns',
      'numbering',
      'relation',
      'group_types',
      'structures',
    ]) {
      if (a[key] != null && a[key] !== '') rhyme_mandate[key] = a[key];
    }
    const selector = { id: mandate.id, variant: mandate.variant, counts: selection.options.counts };
    catalogCheck = {
      selector,
      revision_mandate: {
        ...rhyme_mandate,
        catalog_form: mandate.id,
        catalog_variant: mandate.variant,
        catalog_counts: Object.entries(selection.options.counts).map(([path, count]) => ({
          path,
          count,
        })),
      },
      id: mandate.id,
      variant: mandate.variant,
      scope: mandate.scope,
      expected_lines: mandate.lineCount,
      minimum_lines: mandate.minimumLines,
      unpositioned_lines: mandate.unpositioned.length,
      rhyme_mandate,
      ...(mandate.groups && {
        rhyme_basis:
          'The relation in rhyme_mandate is the chosen English writing test for the catalog letters. The catalog does not establish a unique phonological reading.',
      }),
      verification:
        'Each observation has a pass, fail or unknown result. Section roles and bar counts use the supplied blueprint; phonetic comparisons use the agreed dictionary reading.',
    };
  }
  return catalogCheck;
}

// A window changes which seeds are tried, never which settings the request rules out.
function sweepDeclarations({ seed_from: _start, count: _count, ...declarations }) {
  return declarations;
}

async function checkSweep(dir, original, effective, argv) {
  const sink = requestContext().sweepCheck;
  const previous = sink?.previous;
  if (
    previous?.version === 1 &&
    previous.digest === (await catalogDigest()) &&
    isDeepStrictEqual(sweepDeclarations(previous.original), sweepDeclarations(original))
  ) {
    sink.reuse();
    return;
  }
  const { digest, settings } = await catalogPopulation(original);
  if (!settings.length && original.form === undefined) return;
  const { seed_from, count, draw } = effective;
  const input = { version: 1, original, window: { seed_from, count, draw }, digest };
  const file = path.join(dir, 'catalog-check.json');
  await writeFile(file, JSON.stringify({ ...input, settings }), 'utf8');
  const check = `--catalog-check=${file}`;
  // Only raw calls can use a native form. They have no settings to project
  // or checkpoint and can run both phases in the same invocation.
  if (!sink && original.form !== undefined) {
    argv.push(check);
    return;
  }
  const result = await runVerb([...argv, check]);
  const record = result.lyric_result;
  if (record?.version !== 1) return;
  if (result.code !== 0) {
    if (
      result.code === 2 &&
      record.status === 'refused' &&
      record.exit === result.code &&
      record.sweep?.version === 1 &&
      record.sweep.outcome === 'arguments refused'
    )
      return result;
    return;
  }
  const checked = record.sweep_check;
  if (
    checked?.version !== input.version ||
    checked.digest !== digest ||
    checked.size !== settings.length ||
    !checked.excluded
  )
    return;
  const coverage = settings.map(({ contract: _contract, ...entry }, index) => {
    const reason = checked.excluded[index];
    return reason === undefined ? entry : { ...entry, reason };
  });
  const incompatible =
    !checked.limited &&
    coverage.some((s) => s.status === 'fixed') &&
    coverage.every(
      (s) =>
        ['unsupported', 'ineligible', 'deferred'].includes(s.status) ||
        (s.status === 'fixed' && (s.reason || checked.request))
    );
  sink?.save({
    ...input,
    coverage,
    incompatible,
    ...(checked.request ? { request: checked.request } : {}),
    ...(checked.limited ? { limited: true } : {}),
  });
}

function refusedSweep(a, reason, refused, alternatives) {
  const correction = sweepCorrection(a, refused, alternatives);
  return {
    isError: true,
    content: [
      { type: 'text', text: `Error: ${reason} ${formatNextCall({ ...correction, args: a })}` },
      { type: 'text', text: JSON.stringify(correction) },
    ],
  };
}

async function creationSetting(a, sweep = false) {
  if (a.catalog_form !== undefined && a.form !== undefined)
    throw refuse('Select catalog_form or form; they specify alternate song structures.');
  try {
    const selection = await prepareFormReview(a);
    if (!selection) return {};
    if (sweep && selection.plan.status === 'needs-input')
      return { candidates: await namedFormCandidates(a, selection.options.counts) };
    const result = projectSongFormCreation(selection.plan, selection.options.counts);
    if (result.status !== 'ready')
      throw refuse(
        `catalog_form ${result.id}: ${result.status}; ${JSON.stringify({ needs: result.needs, reasons: result.reasons })}`
      );
    return { contract: result.contract };
  } catch (error) {
    if (error instanceof RangeError || error instanceof TypeError) throw refuse(error.message);
    throw error;
  }
}

// The plan a seeded call stands on: the native settings and, for a catalog
// form, its projected contract. Every seeded plan, finish and brief plan
// builds its argv here, so none falls back to the native default form when
// the run's form is a catalog one (#902).
export async function seededPlanArgs(a) {
  const { contract } = await creationSetting(a);
  return [...planArgs(a), ...(contract ? [`--catalog-contract=${JSON.stringify(contract)}`] : [])];
}

function declarationArgs(args, a) {
  if (a.group_types?.length) args.push(groupTypesArg(a.group_types));
  if (a.functions) args.push(`--functions=${a.functions}`);
  // The `=` spelling is mandatory here and not a style choice: the harness's
  // `--title X` form takes exactly ONE argv token, so a multi-word title is
  // only reachable through `--title=`. Guarded on truthiness like its two
  // neighbours -- an empty string must not emit a bare `--title=`, which the
  // harness reads back as `""`, which is what NOBODY DECLARED already means.
  if (a.title) args.push(`--title=${a.title}`);
  // `--narrative=` mirrors `--title=`: guarded on truthiness, and `off` is
  // a legal value the CLI reads as "silence the layer" (M-189).
  if (a.melody !== undefined) args.push(`--melody=${a.melody}`);
  if (a.narrative) args.push(`--narrative=${a.narrative}`);
}

function planArgs(a) {
  const args = [`--seed=${a.seed}`];
  // No form named: the planner draws a catalog shape by the seed (owner's
  // ruling, 2026-12-07). ~~`--form=${a.form || DEFAULT_FORM}`~~ sent the
  // built-in `open` for every such call.
  if (a.catalog_form === undefined && a.form) args.push(`--form=${a.form}`);
  if (a.lines != null) args.push(`--lines=${a.lines}`);
  // THE WRITER'S DECLARATION (MISSING.md M-55). Neither FIELD is sampled
  // here: this flag is a CARRY of what the caller declared.
  // A declared relation applies to every group; without one the planner
  // draws one type per group (2026-10-27, owner-approved plan D1) and the
  // plan carries them in `plan.relations`.
  // Without these two lines every relation and every roster the CLI accepts
  // is unreachable from this connector -- which is what `--structures` was
  // from the day it shipped, and what makes a coordinate built-and-tested
  // but not reachable.
  //
  // `--structures` IS REACHABLE SINCE 2026-08-24, and NOT from here: it is a
  // field on `lyric_check`, because the `plan` verb does not accept the flag
  // and the planner emits no top-level `structures` key for `lyric_grade` to
  // read it off. Wiring it through planArgs would mean taking a mandate
  // coordinate off the tool call while groups and returns come off the plan
  // artifact -- a second statement of the mandate (doctrine 1).
  if (a.relation) args.push(`--relation=${a.relation}`);
  declarationArgs(args, a);
  if (a.wants?.length) args.push(`--want=${a.wants.join(';')}`);
  return args;
}

// Pull the rendered song out of `plan --fill`'s report by its own banner.
// Extraction, not re-implementation: the text between the banner and the
// WROTE line is render_song's output byte for byte (pinned in test.mjs).
// THE SWEEP'S THREE COUNTS, READ OUT OF THE VERB'S OWN LINE. Extraction, not
// re-implementation — this file re-derives no judgement. The ACCEPTED list
// the report prints is TRUNCATED AT 40 by the harness, so a field called
// `accepted` parsed from it would be silently incomplete: the count and the
// shown list are separate keys and the truncation is disclosed.
// The accepted-seed list the sweep report prints, read on its own so a
// reworded count line never empties it.
function extractAcceptedList(stdout) {
  const listed = stdout.match(/own bias\):\n\s*([0-9, ]*)/);
  const shown = listed?.[1]?.trim()
    ? listed[1]
        .split(',')
        .map((x) => Number(x.trim()))
        .filter((x) => Number.isSafeInteger(x) && x >= 0)
    : [];
  return { accepted_shown: shown, accepted_truncated: /\.\.\. and \d+ more/.test(stdout) };
}

// Legacy only: the four counts a harness without the machine record prints.
function extractSweepCounts(stdout) {
  const c = stdout.match(
    /swept (\d+)\s+planned (\d+)\s+REFUSED by the planner (\d+)\s+accepted (\d+)/
  );
  if (!c) return null;
  return {
    swept: Number(c[1]),
    planned: Number(c[2]),
    planner_refused: Number(c[3]),
    accepted_count: Number(c[4]),
  };
}

// THE SWEEP'S OWN RECORD (P3 F1/F3, #519 6349551161), off the authenticated
// result: its four counts and one outcome come from the machine record, never
// from report prose. The report is read only for the accepted-seed list it
// prints (accepted_shown, accepted_truncated). A harness that writes no
// record (an earlier release) falls back to the counts its report prints;
// that is the only prose-derived count.
const SWEEP_COUNTS = ['swept', 'planned', 'planner_refused', 'accepted_count'];
function sweepVerdict(v, r, { from, n }) {
  const sweep =
    r.lyric_result?.version === 1 && r.lyric_result.sweep?.version === 1
      ? r.lyric_result.sweep
      : null;
  // An argument refusal carries no per-seed tally. In particular, do not
  // discard a partial tally and then treat it as a valid catalog interval.
  if (
    sweep?.outcome === 'arguments refused' &&
    (SWEEP_COUNTS.some((key) => Object.hasOwn(sweep, key)) ||
      (sweep.catalog != null && !Number.isInteger(sweep.catalog.settings)))
  )
    return { ...v, sweep_outcome: null };
  const recorded = sweep && SWEEP_COUNTS.every((key) => Number.isInteger(sweep[key]));
  const stdout = r.stdout || '';
  const legacy = r.lyric_result?.sweep === undefined ? extractSweepCounts(stdout) : null;
  if (recorded) for (const key of SWEEP_COUNTS) v[key] = sweep[key];
  else if (legacy) Object.assign(v, legacy);
  const unkept = sweep?.outcome === 'arguments refused' && sweep.catalog?.planned_settings > 0;
  if (recorded || legacy || unkept) {
    Object.assign(v, extractAcceptedList(stdout));
    v.window = { seed_from: from, count: n, next_seed_from: nextSweepStart(from + n) };
    // What emptied the window, as the planner and the predicates said.
    const reasons = Array.isArray(sweep?.planner_refusals) ? sweep.planner_refusals : [];
    // What "no seed planned" says about the next seed: the harness records
    // the 95% bound on the share of seeds that plan (1 - 0.05^(1/N) for N
    // swept seeds). The meaning states it and `outcome` weighs it.
    const bound = typeof sweep?.plan_share_bound === 'number' ? sweep.plan_share_bound : null;
    if (bound != null) v.plan_share_bound = bound;
    // Seeds that met a tool with no answer were never judged (review of
    // #1126): the bound and the refused-in-a-row count leave them out.
    if (Number.isInteger(sweep?.unjudged) && sweep.unjudged > 0) v.unjudged = sweep.unjudged;
    const judged = v.swept - (v.unjudged ?? 0);
    if (v.planned === 0)
      v.window_meaning = reasons.some((g) => g.scope === 'seed')
        ? "the planner refused every seed in this window, and at least one reason is about that seed's own draw, so another seed under the same declaration may plan; the predicates never ran." +
          (bound != null
            ? ` None of the ${judged} seed(s) ${v.unjudged ? 'judged ' : ''}planned, so at most ${(100 * bound).toFixed(1)}% of seeds plan under this request (95% bound).`
            : '')
        : reasons.some((g) => g?.scope === 'request')
          ? 'the planner refused every seed in this window for a reason about the request itself; the predicates never ran.'
          : reasons.some((g) => g?.scope === 'repeat')
            ? 'the planner could not plan any seed in this window because a tool it reads gave no answer; nothing about the seeds or the request was decided, and the predicates never ran. Sweep the next window.'
            : 'the planner refused every seed in this window; the predicates never ran.';
    else if (r.code === 2 && !unkept) {
      if (typeof sweep?.accept_share_bound === 'number')
        v.accept_share_bound = sweep.accept_share_bound;
      if (Array.isArray(sweep?.held_by)) v.held_by = sweep.held_by.slice(0, 24);
      v.window_meaning = noneKeptMeaning(v);
    }
  }
  v.sweep_outcome = sweep?.outcome ?? null;
  if (sweep) {
    if (Array.isArray(sweep.held_by)) v.held_by = sweep.held_by.slice(0, 24);
    if (Array.isArray(sweep.planner_refusals))
      v.planner_refusals = sweep.catalog
        ? sweep.planner_refusals.slice(0, 12)
        : sweep.planner_refusals;
  }
  // The outcome's meaning interpolates only recorded counts; an 'arguments
  // refused' record carries none and its meaning needs none. The meaning is
  // set here and not in verdictOf, so the shared exit meanings do not move.
  // An automatic catalog sweep that kept no setting is recorded as refused
  // arguments too, but some of its settings may have planned seeds that met
  // no want. Its meaning says so rather than claim nothing planned.
  const catalog = sweep?.catalog;
  if (catalog && Number.isInteger(catalog.settings)) {
    v.catalog_sweep = catalog;
    // The reasons are cut to 12 here and to 24 in the record; say how many
    // more there were, so a caller can tell the list is not whole.
    const all = Array.isArray(sweep.planner_refusals) ? sweep.planner_refusals.length : 0;
    const more =
      Math.max(0, all - 12) + (Number.isInteger(sweep.more_reasons) ? sweep.more_reasons : 0);
    if (more) v.more_planner_refusals = more;
  }
  if (sweep?.outcome === 'arguments refused' && catalog?.planned_settings > 0)
    v.meaning = `REFUSED — no setting in the automatic catalog draw was kept in this window: ${catalog.planned_settings} of the ${catalog.settings} settings tried planned seeds, and none of those seeds met every want. \`planner_refusals\` lists only what the planner turned down, the widest reason first`;
  else if (sweep?.outcome === 'arguments refused')
    v.meaning =
      'REFUSED — the arguments were turned down before any seed was planned; `refusal` names why';
  else if (recorded) {
    const S = v.swept;
    const P = v.planned;
    if (sweep.outcome === 'accepted')
      v.meaning = `answered — ${v.accepted_count} of the ${P} planned seed(s) in this window hold every predicate (${v.planner_refused} refused by the planner); accepted_shown lists ${v.accepted_truncated ? 'the first 40' : 'them'}`;
    else if (sweep.outcome === 'no seed kept')
      v.meaning = `REFUSED — the harness answered: ${P} of ${S} seed(s) planned and none held every predicate`;
    else if (sweep.outcome === 'planner refused every seed')
      v.meaning = `REFUSED — the planner refused all ${S} seed(s) in this window, so no predicate ran`;
  }
  return v;
}

function extractRender(stdout) {
  const m = stdout.match(/THE SONG, PERFORMANCE ORDER:\n\n([\s\S]*?)\n\s*WROTE /);
  return m ? m[1].trimEnd() : null;
}

// ── the schemas (plain shapes: no unions, no refs — the contract gate's
//    STRUCTURAL scan and Gemini's key allowlist both stay clean) ───────────

// A missing seed names where one comes from, instead of zod's bare
// "expected number, received undefined" (every refusal names its next step).
const seedField = z
  .number({
    error: (iss) =>
      iss.input === undefined
        ? "seed is required: use one from lyric_sweep's accepted seeds, and the same one for the whole song."
        : undefined,
  })
  .int()
  .min(-2147483648)
  .max(2147483647)
  .describe(
    "REQUIRED declared seed — any integer. Same seed and same declarations, same plan, byte for byte; a different seed is a different song shape. A new song's seed comes from lyric_sweep's accepted list, which sweeps non-negative seeds; a creation session plans only such a seed."
  );

// The native form, read from FORM_ROWS, with no default offered. It is the
// raw engine's low-level boundary and a saved job's own form: a new-song
// session's lyric_sweep refuses it (CREATION_FORM, creationRefusal), since a
// new song's form is a catalog form (#902).
const formField = z
  .string()
  .refine((name) => PLAN_FORMS.includes(name), 'Unknown legacy song form')
  .optional()
  .describe(
    'Legacy native form, for raw, low-level callers and songs planned before. A new-song session refuses it on lyric_sweep (CREATION_FORM): name catalog_form, or leave out both and the sweep chooses.'
  );

const linesField = z
  .number()
  .int()
  // THE FLOOR IS THE ENVELOPE'S, NOT A HAND NUMBER. REPINNED 2026-09-05
  // (M-239): ~~.min(4)~~ admitted 4..11, and the harness refused every one of
  // them by name (MEASURED: `--lines=4`, `=8`, `=11` all answer "outside the
  // planner's envelope [12, 447]"). 4 was reachable when the volunteered set
  // still carried the {4, 5} island; the derived envelope has no island now.
  // ~~.min(12)~~ -> 2 (2026-10-27, D7): 12 was the verse-chorus form's
  // floor, and the default form `open` plans any total from 2 (one group of
  // two lines); a verse-chorus request below 12 is refused by the planner.
  .min(LINES_FLOOR)
  .max(MAX_WRITE_LINES)
  .optional()
  .describe(
    `Exact total line count, at least ${LINES_FLOOR} and at most ${MAX_WRITE_LINES} (the planner's envelope; a form that requires sections needs more, and the plan refuses a count under its floor). Every plan can be written, graded and revised. ${sweepNeeds('lines')}`
  );

// STATE IT OR SAY DRAW (stage 3). The things a new song states, read from
// STATEABLE (lyric_workflow.js): a name here says the planner draws it.
const joinedNames = (xs) =>
  xs.length < 2 ? xs.join('') : `${xs.slice(0, -1).join(', ')} and ${xs[xs.length - 1]}`;
const drawField = (role) =>
  z
    .array(z.enum(DRAWABLE))
    .max(DRAWABLE.length)
    .optional()
    .describe(
      `Fields the planner draws, named here instead of given a value: ${joinedNames([...DRAWABLE])}. ` +
        `The sweep uses the form's fixed choices and draws the rest from the catalog by seed. Send a value, ` +
        `a \`want\` (${STATEABLE.filter((r) => r.wants.length)
          .map(
            (r) =>
              `${r.wants.map((k) => (k.endsWith('.*') ? `${k.slice(0, -1)}F` : k)).join(' or ')} for ${r.field}`
          )
          .join(
            ', '
          )}) or its name here only when the person gave it. A value and its name here together refuse. ` +
        role +
        ` Not stateable yet: ${joinedNames(NOT_STATEABLE_YET.map((r) => r.thing))}.`
    );

// THE WRITER'S DECLARATION (MISSING.md M-55). Neither field is sampled here
// and neither has a default: an omitted field means NOBODY SAID.
// ~~and the harness then grades under the coarse two-name admit set exactly
// as it always has~~ -- STRUCK 2026-08-26, AND THE DATES ARE THE WHOLE POINT.
// This comment was written 2026-08-22 21:50:42 (`9de8031b`) and was TRUE.
// It was false 2 HOURS 18 MINUTES LATER: `d0b3a5d1` (2026-08-23 00:08:19) is
// M-59's commit, "Open every gate: default admits all four" -- and its ONLY
// change to this file was 1 insertion and 1 deletion, the `describe` string
// THREE LINES BELOW. One sentence, two copies, three lines apart; the commit
// that moved the door edited the copy it could see and left this one
// standing. It is struck rather than rewritten because the interesting fact
// is not what the door is, it is that a commit which KNEW the door had moved
// updated one copy (doctrine 17 -- deleting the sentence deletes the
// evidence).
// WHAT "NOBODY SAID" MEANS TODAY (2026-09-22, the N-relation model): every
// mandated pair is judged against EVERY relation -- each coarse relation
// (RHYME, RIME_RICHE, PROMOTED_RHYME, ASSONANCE, CONSONANCE) at its own cut
// and every registry schema (`relations.whole_vocabulary_pairs`) -- and a
// pair stands in all of them its sound supports at once. A group is satisfied
// when its pairs stand in at least one. ~~the PLANNER DRAWS a relation per
// group (M-117)~~ -- STRUCK: the planner draws none; `plan.relations` is empty
// unless the writer declared one. ~~the planner draws none~~ -- STRUCK
// 2026-10-28: since D1 (2026-10-27) every planned group carries one type,
// declared or drawn, in `plan.relations`, and "nobody said" is the pasted
// song's case only.
const relationField = z
  .string()
  // 64 CHARS IS THE RELATION NAME'S OWN BOUND, not a line count: the longest
  // name in the vocabulary is well under it, and it is unrelated to
  // MAX_LINES (checked 2026-09-05 under M-239's ceiling repin).
  .max(64)
  .optional()
  .describe(
    "Declare ONE relation every mandated group must stand in, written NAMESPACE:NAME. Namespace it (type: / class: / schema:); overlapping bare names refuse. class: is a coarse relation (a pair stands in every class its sound supports), type: is the named-cell engine, and schema: is a registry schema, which requires the complete declared figure and its placement. An intra-line figure cannot stand in for a pair of lines; missing topology or placement refuses instead of accepting partial edges. When planning a catalog form with prescribed line endings, requesting an eligible nonterminal schema adds a separate group on those lines and preserves the ending rhyme. A plan gives every group one type, declared or drawn with equal odds, and lyric_grade judges each group by its own type alone. A pasted song's group with no declaration (no relation and no group_types entry) is judged against EVERY relation — each coarse relation at its own cut and every registry schema — and is satisfied when, for each pair, the two words the group binds stand in at least one (another word in the line relating does not count); each pair's relations are all reported, and unresolved obligations are disclosed; an unsupported shape never counts as success. Declaring one narrows the requirement to that relation. An unknown name refuses and the refusal lists the declarable names by namespace; for one pair, lyric_types reports its type names, coarse relations and registry schemas. " +
      'A song plan takes no relation: lyric_sweep, lyric_plan and lyric_grade do not accept one, and a seeded lyric_revise refuses one. It declares how lyrics someone pasted are judged.'
  );

// THE LYRICS PAGE'S PER-LINK TYPE MENU (2026-10-28): a type travels as its
// registry index, never its name, and the harness turns it into that group's
// `schema:<name>` (`quality/plan.py` group_types_to_relations), the one
// reading of the index, which refuses a bad entry by name. Integers only: a
// float or a string is refused here and never coerced.
const groupTypesField = z
  .array(
    z.object({
      group: z.number().int().min(1).max(MAX_LINES).describe("The group's 1-based number."),
      type: z.number().int().min(0).describe('The type, as its index in the relation registry.'),
    })
  )
  .max(MAX_LINES)
  .optional()
  .describe(
    "One type per group, each written {group, type}: the group is judged by that type alone, and a member with no written place is judged where that type places it. On lyric_sweep the group is the N-th group of each seed's plan, and the type the person gave for it is kept, never drawn. On lyric_plan, lyric_grade and a planned song's lyric_revise the group is the plan's N-th group and its type is kept, never drawn; a type the planner cannot plan for the song's language is refused with its reason. On lyric_check, lyric_verify and a pasted song's lyric_revise the group is the N-th group written in `groups`, a repeated group counted again, and two groups on the same lines with different types are two requirements, both judged; it is refused beside a letter `scheme`. A whole number only: anything else is refused, never rounded. Carry it unchanged from plan to grade and revise."
  );

const functionsField = z
  .string()
  .max(200)
  .optional()
  .describe(
    "Comma-separated ALLOW-LIST of section functions this song may use, written F1,F2,…. Checked against each function's own definition BEFORE any shape is drawn: asking for a function whose definition names another function it comes before or after, without that other, REFUSES, because the word is defined by it. A roster permits, it does not compel — functions the draw did not use are reported. Outside a new-song session, a call that leaves it out plans from the planner's whole roster. " +
      sweepNeeds('functions')
  );

// THE TITLE IS THE THIRD OF THAT FAMILY (MISSING.md M-93), and it is the one
// with TEETH. `grid.hook_findings` asks "is the title in the hook?" and
// `fill_plan` wrote `"title": ""` into every blueprint the planner has ever
// built, so the question could only be ANSWERED by editing the planner's own
// output by hand -- a step in producing a delivered song with no entrance the
// system owns (standing rule 3). Declaring one moves TWO codes in opposite
// directions: the `TITLE_UNDECLARED` refusal goes away, and `TITLE_NOT_IN_HOOK`
// becomes reachable, which has been a FLAG since 2026-08-23 (M-86). So this
// field can take a grade from exit 0 to exit 3, and the description has to say
// what containment means or a caller cannot tell why. ~~Omitting it left
// TITLE_UNDECLARED~~ (2026-12-14): a seeded plan with no title draws one from
// the draft's words (`plan.draw_title`), and the description says so.
const titleField = z
  .string()
  .max(MAX_LINE_CHARS)
  // The Python bridge cannot pass a title containing NUL as a command-line argument.
  // eslint-disable-next-line no-control-regex
  .regex(/^[^\u0000]*$/)
  .optional()
  .describe(
    "The song's title, CARRIED into the blueprint and never inferred. Declaring one answers \"is the title in the hook?\" with the title you gave — and the answer can be NO: TITLE_NOT_IN_HOOK is a whole-draft FLAG (counted in whole_flags), so a title whose words are not a contiguous run inside the hook line (or the hook inside the title) keeps the draft from grading clean — lyric_grade exits 3 on it, or 2 when coverage is also incomplete. Containment is a normalised test of whole words as one unbroken run, in the same order, not a substring match. A title with more words than the hook can never be answered YES by any draft and is refused as TITLE_LONGER_THAN_HOOK rather than charged. Omit it and the title is DRAWN by the seed: the plan draws the line it comes from (the hook line when the plan declares one, since a title must be an unbroken run of that line's words; otherwise one of the sung lines), recorded in its choices, and grading draws an unbroken run of that line's words from the draft, recorded as `title_draw`; when that line is revised, the title is drawn again from its new words. A title is OPTIONAL. On a plan that declares no hook (the plan can omit one) a title only names the song — the question is not asked and nothing is held back for it."
  );

// THE CLI GLOBALS THE CHAT SURFACE COULD NOT SPELL (M-189, 2026-09-01).
// `--voices` and `--fallback=high|low` stand BEFORE the verb on the command
// line; no lyric_* tool carried them, so a chat writer could neither declare
// a sung parenthetical (a whole-line `(…)` reads as an EMPTY end word and the
// pair goes unjudged) nor reach the letter-to-sound layer for an end word the
// lexicon lacks. Both are prepended ahead of the verb by `globalsFor`; the
// worker runs the full `main()`, so nothing else moves.
const voicesField = z
  .boolean()
  .optional()
  .describe(
    'Declare that parenthesised text is SUNG (a second voice answering the first) rather than a stage aside. Default off: a parenthetical is read as unsung, so a line that is ONLY a parenthetical has NO end word and its rhyme is refused, not judged. Set true when the parentheses are part of the lyric.'
  );
const fallbackField = z
  .enum(['high', 'low'])
  .optional()
  .describe(
    "How far the pronunciation fallback may reach for a word the lexicon (CMUdict) lacks. Omit: dictionary only — an unknown end word REFUSES the pair (UNREADABLE_END_WORD / SCHEME_UNREADABLE: not judged, never passed). 'high': dictionary-derived readings (morphology, elision, compounds) — the confident layer. 'low': also the letter-to-sound guess, which the harness's own measurement finds net harmful on the refusals only it can read; use it to get an ANSWER on a coinage and read the answer with that in mind."
  );
// THE REVIEWED SUPPLEMENT, BY FROZEN VERSION (lexicon_basis.js). New work
// reads the manifest's default; a run keeps the version and bytes it was
// graded under, and a version this build cannot serve exactly refuses.
const lexiconSupplementField = z
  .enum(LEXICON_CHOICES)
  .optional()
  .describe(
    `Which reviewed lexicon supplement is read beside CMUdict: a frozen version id, or '${LEXICON_CHOICES[0]}' for CMUdict alone. Omit it: new work reads the current default (${LEXICON_MANIFEST.default}), and a continued run keeps the version it was graded under — a run recorded before this field existed stays on '${LEXICON_CHOICES[0]}'. The supplement adds reviewed pronunciations CMUdict lacks. A version this build does not ship refuses (LEXICON_SUPPLEMENT_UNAVAILABLE); no other version is substituted.`
  );
const lexiconSupplementShaField = z
  .string()
  .regex(/^[0-9a-f]{64}$/)
  .optional()
  .describe(
    "The sha256 of the supplement version's file that a saved grade or run recorded (its verdict's `lexicon.sha256`). Omit it: the run and the session carry it. When given, a file that is not those bytes refuses rather than re-reading the song under a different supplement."
  );
const numberingField = z
  .enum(['v1', 'v1+voices', 'v2', 'v2+voices'])
  .optional()
  .describe(
    'Source token numbering for T<n> members in groups and returns. Copy the marker from the evidence that supplied those positions; never stamp unmarked held data. Named places are unchanged. An ambiguous unmarked position refuses.'
  );
const pronunciationField = z
  .array(
    z
      .object({
        numbering: z
          .enum(['v1', 'v1+voices', 'v2', 'v2+voices'])
          .optional()
          .describe(
            'Copy numbering from the pronunciation_options item that supplied this token. Do not infer it from the current reader or stamp an unmarked held choice.'
          ),
        line: z
          .string()
          .min(1)
          .max(4000)
          .describe(
            'Exact complete lyric line. Applies to every verbatim occurrence, including every section that returns word for word; any changed wording invalidates the binding.'
          ),
        token: z
          .number()
          .int()
          .min(1)
          .max(4000)
          .describe(
            'One-based sung-token position from pronunciation_options. Parentheses follow voices.'
          ),
        word: z
          .string()
          .min(1)
          .max(4000)
          .describe('Exact token at that position; mismatch refuses.'),
        phones: z
          .array(z.string().min(1).max(4))
          .min(1)
          .max(128)
          .describe(
            'One selected ARPABET pronunciation, including vowel stress digits. Copy a dictionary_readings phones array or explicitly supply a reading.'
          ),
        basis: z
          .enum(['dictionary', 'declared'])
          .describe(
            'dictionary verifies phones against CMUdict. declared accepts a supplied reading; its source is a caller declaration, not independently verified evidence.'
          ),
        source: z
          .string()
          .min(1)
          .max(1000)
          .describe('Who chose this reading and why, or the supplied pronunciation source.'),
      })
      .strict()
  )
  .max(128)
  .optional()
  .describe(
    'Explicit occurrence pronunciations, selected from pronunciation_options returned by grade/check, or supplied with a stated source. Rerun grade after choosing; the choice resolves a reading, not a pass. A revision run keeps the declarations it started with; changed declarations need a new grade and a new run.'
  );

const melodyField = z
  .string()
  .max(65536)
  .optional()
  .describe(
    'Declared repeating monophonic phrase as JSON text of the shape {"meter":{"beats":B,"unit":U,"groups":[G,…]},"bars":N,"subdivision":S,"notes":[{"pitch_hz":HZ,"ticks":T},…]}. Repeat once per lyric line. Hz permits any tuning; null pitch is a rest. It is a plan declaration: the same seed can draw a different shape with a melody than without. Underlay and pitch performance are not certified. ' +
      sweepNeeds('melody')
  );

const narrativeField = z
  .string()
  .max(200)
  .optional()
  .describe(
    "The story plan. Omit: the planner DRAWS one job per sung section (ESTABLISH, COMPLICATE, TURN, DWELL, ANCHOR, JUDGE, RESOLVE, DEPART) and the junction each enters by. 'off' silences the layer. Or declare it: 'ATOM,ATOM/JUNCTION,ATOM/JUNCTION' — one atom per sung section, a junction (THEREFORE, BUT, AND_THEN, MEANWHILE, ELABORATE, JUXTAPOSE) before every atom after the first. A RECORD, not a gate: nothing grades a draft against its story plan; lyric_plan's brief prints it."
  );

// THE PASTED-SONG DOOR (M-195, 2026-09-01). A song a human pastes reached
// the graders with no blueprint (so meter, hook and title were never asked),
// no loop (lyric_revise needed a seed) and no structurer (quality/recover.py
// had no verb and no tool). These fields are the declaration a paste can
// carry: a blueprint the caller DECLARES (or one lyric_recover handed back
// with its refusals still in it) and the subdivision every slot question
// needs.
const blueprintField = z
  .string()
  .max(MAX_STATE_CHARS)
  .optional()
  .superRefine((raw, ctx) => {
    if (raw === undefined) return;
    let blueprint;
    try {
      blueprint = JSON.parse(raw);
    } catch {
      return; // Preserve existing malformed-JSON handling.
    }
    if (!Array.isArray(blueprint?.lines)) return;
    blueprint.lines.forEach((line, index) => {
      if (line && typeof line === 'object' && Object.hasOwn(line, 'role'))
        ctx.addIssue({
          code: 'custom',
          message: `line ${index + 1}: \`role\` isn't supported yet, so this blueprint was not accepted. Remove \`role\` from this line and send it again.`,
        });
    });
  })
  .describe(
    'For a PASTED song only (a seeded run takes its blueprint off the plan and refuses this field): a DECLARED blueprint as JSON text — the bar grid the graders read: {"sections":[{"name","function","bars","start_bar","meter":{"beats","unit","groups":[…]}}],"lines":[{"text","bar","beat","duration"}], optional "title", "hooks"}. For a catalog vocal assignment, declare the score’s participant IDs in the top-level vocal_roster array and each section’s singing IDs in its performers array. Choral sections also use the top-level choir_roster array. With it the meter, song-function, hook and title layers are ASKED of the paste; without it only rhyme and the slop floor are (blueprint_declared says which). A meter written as a time-signature STRING is refused, not parsed. Pass `subdivision` with it.'
  );
const subdivisionField = z
  .number()
  .int()
  .min(1)
  .max(8)
  .optional()
  .describe(
    'For a PASTED song only, with `blueprint`: the slot grid under the declared blueprint — how many equal slots each beat divides into. REQUIRED with `blueprint` for the slot questions (SLOTS_EXCEEDED, the syllable ceiling); without it they REFUSE rather than assume a grid.'
  );

// ONE READING FOR BOTH SPELLINGS: `draft` and `draft_text` drop the same
// rows (blank, or only a bracketed [SECTION] marker) — `lyric_text.js`.
// ~~every other row is a sung line exactly as written~~ REPINNED 2026-11-30
// (the owner's ruling of 29 Nov: the tool text says what really happens): a
// row's ends are trimmed (`normalizeDraftLines`), so "exactly as written" was
// untrue of every row that had white space there.
const SUNG_ROWS =
  "Blank rows and rows that are only a bracketed [SECTION] marker are dropped. Every other row is a sung line: the white space at its two ends is removed (only at its end when the song's catalog form reads a line's indentation), and the rest of the row is kept as written.";
const draftField = z
  .array(z.string().max(MAX_LINE_CHARS))
  .min(1)
  .max(MAX_LINES)
  .describe(
    `The song lines in performance order, one string per line, repeated sections written out in full. ${SUNG_ROWS}`
  );

// THE DRAFT AS ONE STRING (M-234, round 20). Gemini's own serialisation of
// a long array of comma-bearing lines is where a call breaks (M-226's
// finding, and round 20's six malformed rewrite attempts in two turns);
// a single newline-separated string is one token stream with nothing to
// balance. `draft_text` is accepted beside `draft` and split here; blank
// rows and bracketed [SECTION] markers are dropped, the rest trimmed.
const draftTextField = z
  .string()
  .max(MAX_LINES * (MAX_LINE_CHARS + 1))
  .describe(
    `The song lines as ONE string, one line per row (newline-separated), performance order, repeated sections written out in full — the same content as \`draft\`, read the same way, for a caller whose array calls break. ${SUNG_ROWS} Send one of the two.`
  );

// EVERY TOOL THAT TAKES LINES TAKES THEM AS ONE STRING TOO (M-248, round
// 22). Round 22's turn 0 broke `lyric_grade{draft:[ …` twice — M-226's
// array shape on a tool M-234 had not reached — and reached for
// `lyric_check` next. The string twin of each array field is accepted
// beside it and split by `draftFromText`; a handler reads the array, and
// `takeLines` fills it from the twin when only the twin was sent.
const textTwinOf = (arrayName) =>
  z
    .string()
    .max(MAX_LINES * (MAX_LINE_CHARS + 1))
    .describe(
      `The same lines as \`${arrayName}\` as ONE newline-separated string, one line per row, performance order, read the same way — for a caller whose array calls break. Send one of the two.`
    );
export function takeLines(
  a,
  arrayName,
  textName,
  { preserveStructure = false, form = a.catalog_form } = {}
) {
  if (Array.isArray(a[arrayName]))
    a[arrayName] = preserveStructure
      ? a[arrayName].map(withoutEdgeMarks)
      : normalizeDraftLines(a[arrayName], form);
  if (typeof a[textName] === 'string') {
    // A final break ends the last pasted row; it opens no blank row after it.
    const lines = preserveStructure
      ? pastedRowsOf(a[textName]).map(withoutEdgeMarks)
      : draftFromText(a[textName], form);
    if (Array.isArray(a[arrayName]) && JSON.stringify(a[arrayName]) !== JSON.stringify(lines))
      throw refuse(
        `Conflicting ${arrayName} and ${textName}: send one exact draft representation.`
      );
    a[arrayName] = lines;
  }
  if (!Array.isArray(a[arrayName]))
    throw refuse(`\`${arrayName}\` (or \`${textName}\`, the same lines as one string) is required`);
}

// THE BATCH ANSWER AS STRUCTURE, NOT AS MARKED ROWS (M-248, round 22).
// M-236's batch asks several lines at once and its answer was one string of
// `L<n>: <line>` rows. Round 22 was the first round on that shape and the
// model could not emit it as a call — MALFORMED_FUNCTION_CALL nine times of
// nine, every one `lyric_revise{answer: L1: …\nL3: …` — where round 21's 190
// single-line answers all went through and the newline-joined `draft_text`
// goes through: the marker's colon inside an unquoted value is the one
// thing the failing shape has that the passing ones lack. `answers` is one
// object per asked line, {line, text}; the connector joins it into the
// harness's own row format here, so `parse_batch` / `parse_group` and the
// replay file's shape do not move. A single-line question takes the one
// row's text bare (the harness would strip an echoed label anyway).
const answersField = z
  .array(
    z.object({
      line: z.number().int().min(1).max(MAX_LINES).describe('The asked line number, 1-based.'),
      text: z.string().max(MAX_LINE_CHARS).describe('The new line, bare — no label, no quotes.'),
    })
  )
  .min(1)
  .max(MAX_LINES)
  .describe(
    "The writer's answer as STRUCTURE: one {line, text} per asked line, every asked line present, nothing else — the shape to use for a BATCH or a group question (and fine for a single line). Replaces `answer` for those; send one of the two."
  );
export function answerFromRows(rows, pending) {
  const list = Array.isArray(rows) ? rows : [];
  const kind = pending?.kind;
  const asked = askedOf(pending);
  const members = kind === 'propose' ? [asked?.line] : asked?.lines || asked?.members || [];
  if (
    !members.length ||
    list.length !== members.length ||
    new Set(list.map((r) => r.line)).size !== list.length ||
    list.some((r) => !members.includes(r.line))
  )
    throw refuse(
      'Structured answers must name every asked line exactly once and no others: ' +
        members.join(', ')
    );
  if (kind === 'propose' && list.length === 1) return String(list[0].text).trim();
  return list.map((r) => `L${r.line}: ${String(r.text).trim()}`).join('\n');
}

// THE VERDICT'S EXTRACTORS, exported for mcp/test.mjs to drive on synthetic
// reports (M-186): a live check proves one draft; the unit cases prove the
// regexes against every spelling the harness prints.
export const _argvInternals = {
  globalsFor,
  creationSetting,
  planArgs,
  checkLines,
  PLAN_ONLY_FIELDS,
};

export const _verdictInternals = {
  sweepVerdict,
  restoreEquivalentNumbering,
  numberingInputForRun,
  publishedReport,
  verificationEvidenceOf,
  resumeEvidenceOf,
  extractProposerRecord,
  WRITERS,
  KITCHEN_PROPOSE,
  KITCHEN_WAIT_SHARE,
  harnessEnv,
  groupOutcomeAt,
  askedOf,
  foldedOf,
  positionOf,
  stallsOf,
  outcomeAt,
  draftFp,
  draftFromText,
  verdictOf,
  extractRefusal,
  refusalHeadlineOf,
  EXIT_MEANING,
  loopStatusOf,
  gradeStamp,
};

// A plan declaration as lyric_revise publishes it: it shapes a seeded run's
// plan, and a pasted song's run refuses it.
const seededOnly = (field) =>
  field.describe(`Seeded runs only (refused without a seed). ${field.description}`);

// lyric_revise's `writer` exists only where the service's own writer may run
// (the website chat — buildServer({ kitchen: true })). Every outside surface
// publishes LYRIC_TOOL_SCHEMAS.lyric_revise without it, and keeps `checkpoint`
// only as an export door for runs that writer made before 2026-09-27.
const KITCHEN_ONLY_FIELDS = ['writer'];
export const LYRIC_TOOL_SCHEMAS = {
  lyric_screen: {
    words: z
      .array(z.string().max(MAX_WORD_CHARS))
      .min(2)
      .max(MAX_WORDS)
      .describe('2-12 bare words; every unordered pair among them is screened.'),
    // THE SCREEN CAN ASK THE GRADE'S QUESTION (M-189): a mandate that
    // DECLARES a relation is graded under that relation's own judge, so the
    // screen asks it through the same field, judge and coordinate. Without
    // one, every pair is listed with every relation it stands in.
    relation: relationField,
    fallback: fallbackField,
    lexicon_supplement: lexiconSupplementField,
    lexicon_supplement_sha256: lexiconSupplementShaField,
  },
  lyric_plan: {
    wants: z
      .array(z.string().max(MAX_WANT_CHARS))
      .max(MAX_WANTS)
      .optional()
      .describe(
        "Declared structural predicates that CONDITION the planner's draw — the same NAME<=N / NAME>=N / NAME=VALUE vocabulary as lyric_sweep's `want`, in a different role: the planner draws until they hold, so a seed planned with wants can be a different shape from the same seed planned without them; `choices.seed_redraw` discloses a conditioned draw. A creation session requires the accepted sweep's `want` list here."
      ),
    seed: seedField,
    form: formField,
    lines: linesField,
    group_types: groupTypesField,
    functions: functionsField,
    title: titleField,
    narrative: narrativeField,
    melody: melodyField,
    draw: drawField(
      "A session carries the sweep's `draw` to its plan, so a plan need not repeat it; the plan result says how each thing was stated."
    ),
  },
  lyric_grade: {
    wants: z
      .array(z.string().max(MAX_WANT_CHARS))
      .max(MAX_WANTS)
      .optional()
      .describe(
        'The exact wants used to construct this plan: they condition the draw, so a dropped want grades a different plan.'
      ),
    seed: seedField,
    form: formField,
    lines: linesField,
    group_types: groupTypesField,
    functions: functionsField,
    title: titleField,
    narrative: narrativeField,
    melody: melodyField,
    draft: draftField.optional(),
    draft_text: textTwinOf('draft').optional(),
    voices: voicesField,
    fallback: fallbackField,
    lexicon_supplement: lexiconSupplementField,
    lexicon_supplement_sha256: lexiconSupplementShaField,
    pronunciations: pronunciationField,
  },
  lyric_revise: {
    wants: z
      .array(z.string().max(MAX_WANT_CHARS))
      .max(MAX_WANTS)
      .optional()
      .describe(
        'Seeded runs only: the exact wants used to construct this plan; immutable through continuations.'
      ),
    // OPTIONAL SINCE M-195: a pasted song has no seed. Declare EITHER a seed
    // (the plan is the mandate) OR a mandate (`scheme` or `groups`, with
    // `returns`/`relation`/`structures`/`blueprint`/`subdivision` as
    // lyric_check takes them); exactly one, never both.
    seed: seedField
      .optional()
      .describe(
        "A PLANNED song's declared seed (the plan is the mandate); omit it to revise a pasted song under a declared mandate. Same seed and same declarations, same plan, byte for byte."
      ),
    scheme: z
      .string()
      // ONE LETTER PER LINE (see SCHEME_RE): REPINNED 2026-09-05 (M-239)
      // from ~~64~~, the old MAX_LINES, which capped a mandate at 64 lines
      // on a route whose draft ceiling is 447.
      .max(MAX_LINES)
      .optional()
      .describe(
        'For a pasted song (no seed): the letter scheme over the lines, one letter per line (X = free).'
      ),
    numbering: numberingField,
    groups: z
      .string()
      .max(MAX_MANDATE_CHARS)
      .optional()
      .describe(
        'For a pasted song (no seed): groups by 1-based line number, written N,N;N,N, a member optionally naming its place (N.PLACE). The mandate lyric_check graded under — pass the SAME one here, so the loop revises against what was checked.'
      ),
    returns: z
      .string()
      .max(MAX_MANDATE_CHARS)
      .optional()
      .describe('For a pasted song: verbatim-return classes by line number, written N,N;N,N.'),
    structures: z
      .string()
      .max(MAX_MANDATE_CHARS)
      .optional()
      .describe(
        'For a pasted song: catalog structures per group, exactly as lyric_check takes them.'
      ),
    blueprint: blueprintField,
    subdivision: subdivisionField,
    // Plan declarations: a seeded run's only, refused without a seed.
    form: seededOnly(formField),
    lines: seededOnly(linesField),
    relation: relationField,
    group_types: groupTypesField,
    functions: seededOnly(functionsField),
    title: seededOnly(titleField),
    narrative: seededOnly(narrativeField),
    melody: seededOnly(melodyField),
    // OPTIONAL ON A CONTINUING CALL (M-221): the chat connector carries the
    // draft of the previous call beside the state, so a fold need not re-emit
    // every quoted line. A first call, or any client that carries nothing,
    // must still send it — the handler refuses an absent draft by name.
    draft: draftField.optional(),
    draft_text: draftTextField.optional(),
    voices: voicesField,
    fallback: fallbackField,
    lexicon_supplement: lexiconSupplementField,
    lexicon_supplement_sha256: lexiconSupplementShaField,
    pronunciations: pronunciationField,
    state: z
      .string()
      .max(MAX_STATE_CHARS)
      .optional()
      .describe(
        'The opaque, versioned interview state returned previously, VERBATIM. It carries the original replay input and the exact declarations even after the run cache expires, so passing it back with answer/answers continues the run with no other field; when it is the latest state of a run this tool still holds, that run continues and keeps its run_id. An altered envelope is refused. Old contract states require explicit recovery rather than replay under changed semantics. Omit on the first call.'
      ),
    checkpoint: z
      .string()
      .max(MAX_STATE_CHARS)
      .optional()
      .describe(
        "The service writer's checkpoint returned by an interrupted call, VERBATIM. It includes original input, accepted lines, and completed answers; resume under the SAME declarations. Completed answers are verified again without another paid proposal. Never substitute the displayed final_draft for its original replay_draft."
      ),
    recover_only: z
      .boolean()
      .optional()
      .describe(
        'true exports accepted/input lyrics and the exact stored journal of one run, from the run envelope you pass (its `state` or `checkpoint`, whichever this surface declares), including after a semantic migration refusal. No replay, grading, writer call or run mutation occurs. Omit every other argument except that envelope and optional recovery_part. Recovery is bounded to 512 KiB decoded data and 2 MiB serialized result; if journal_included is false, repeat with recovery_part:journal and the same original wire. The artifact is uncertified and nonresumable; legacy JSON has no checksum proof.'
      ),
    recovery_part: z
      .enum(['all', 'journal'])
      .optional()
      .describe(
        'Only with recover_only:true. all (default) exports drafts and journal together when they fit; journal exports the exact full journal separately with the same original_wire_sha256, without replay or restamping.'
      ),
    run_id: z
      .string()
      .max(80)
      .optional()
      .describe(
        'The opaque run capability returned by a previous call. Send it with run_revision to continue that run: the run carries its state, its draft and its declarations, so the continuing call sends only the answer (or, for a parked run, the rewritten draft). A seed alone NEVER selects another run. Keep it private. Without it, pass the returned state verbatim, or open an independent run.'
      ),
    run_revision: z
      .number()
      .int()
      .positive()
      .optional()
      .describe(
        'Required with run_id: the exact revision returned by the last accepted continuation. Stale revisions refuse.'
      ),
    new_run: z
      .boolean()
      .optional()
      .describe(
        "true to open a fresh independent run on the draft you send; any run in progress is set aside intact. Send only the draft and the declarations with it. With no draft and a run's `run_id`, it starts from the song as that run left it, its accepted fixes included. A line a run flagged but did not ask about, or a line its loop replaced, keeps its text for up to 3 hours unless the song is certified, half or more of its lines are rewritten, or a later run on the song frees it (a later run on the song protects only the lines it flags without asking about them and the lines its own loop replaces); a draft that changes one is refused with BRIEF_REQUIRED, which names the lines."
      ),
    writer: z
      .enum(WRITERS)
      .optional()
      .describe(
        "Who writes the lines. 'kitchen': the service's own writer answers every question and one call runs the loop to a stop; an interrupted call returns a checkpoint for explicit continuation. 'interview': the loop suspends at each question and the caller answers with answer/answers."
      ),
    answer: z
      .string()
      .max(MAX_ANSWER_CHARS)
      .optional()
      .describe(
        `The writer's answer to the pending question as ONE STRING — exactly one line of song text for a single-line question. For a BATCH (several independent lines asked at once, the common case) or a group question use \`answers\` instead: one {line, text} per asked line. (A string of \`L<n>: <line>\` rows is still read here, but that shape breaks as a function call in some clients.) It is parsed strictly and a malformed answer REFUSES rather than guessing which line goes where; an answered line over ${MAX_LINE_CHARS} characters is refused before the loop runs. Omit on the first call (there is no question yet).`
      ),
    answers: answersField.optional(),
    max_rounds: z
      .number()
      .int()
      .min(1)
      .optional()
      .describe(
        'Optional round budget (ReviseDeclaration.max_rounds). Omit it and there is no round limit: the loop keeps going while rounds fix something, and stops when the song is clean or a round fixes nothing. Declared once per run: a continuing call that moves it is refused, because the run replays its record under the budget it opened with.'
      ),
    attempts: z
      .number()
      .int()
      .min(0)
      .max(6)
      .optional()
      .describe(
        'Tier-1 attempts per flagged line (default 1: a rejected line is re-briefed fresh next round with its rejection quoted, rather than re-asked at once). Declared once per run, like max_rounds.'
      ),
    backtrack: z
      .number()
      .int()
      .min(0)
      .max(8)
      .optional()
      .describe(
        "Tier-2 backtrack width (this connector's default is 1: when tier 1 fails on a line, ONE group rewrite is asked of you that round — the whole group at once; 0 shuts it). Declared once per run, like max_rounds."
      ),
  },
  lyric_sweep: {
    seed_from: z
      .number()
      .int()
      .min(0)
      .max(MAX_SWEEP_START)
      .describe(
        'First seed of the window, inclusive. Non-negative: a sweep range is spelled LO-HI and a negative LO cannot be spelled.'
      ),
    count: z
      .number()
      .int()
      .min(1)
      .max(MAX_SWEEP_SEEDS)
      .describe(
        'How many consecutive seeds to plan. Every seed in the window is planned for the setting under consideration. The window size can change which catalog setting and seed are accepted.'
      ),
    want: z
      .array(z.string().max(MAX_WANT_CHARS))
      .max(MAX_WANTS)
      .optional()
      .describe(
        "What you want the shape to be, as predicates: NAME<=N, NAME>=N, or NAME=VALUE. A FILTER over each seed's plan as drawn without these predicates — not lyric_plan's `wants`, which conditions the draw itself. The vocabulary is CLOSED and an undeclared name refuses BY NAME, printing the whole table. Function-specific counts: sections.F=N, min_lines.F=N, max_lines.F=N, for F any declared section function (absence reads zero). Counts (answer <=, >=, =): lines, sections, lines_per_section (smallest SUNG section), group (deepest rhyme group), n_sounds (how many DISTINCT rhyme sounds the drawn scheme asks the song to find), adjacencies (how many adjacent line pairs the scheme asks to share a sound), crossings (how many pairs INTERLEAVE — each pair's lines falling between the other's, rather than one pair nested inside the other), bars_per_line, beats_per_line, slots_per_line, hook (line number, 0 if none), returns (how many verbatim-return classes), pins_per_line (most words any line is bound at), bound_words_per_line (the MEAN words bound per line, over every line — the DENSITY coordinate, and the one that answers a fraction: `pins_per_line` is a per-line CAP, so it asks whether EVERY line is under k and at song length nearly every draw puts some line at the ceiling), story_lineups (how many legal story line-ups the shape admits — story_lineups>=1 filters for shapes that can carry a story at all). Function-valued (answer '=' only, comma-separated names): uses=F,G means BOTH were drawn; before=F,G means the first F precedes the first G, and is FALSE rather than an error if either is absent. Omit entirely and every seed that plans is accepted; there is no default."
      ),
    form: formField,
    lines: linesField,
    functions: functionsField,
    group_types: groupTypesField,
    title: titleField,
    narrative: narrativeField,
    melody: melodyField,
    draw: drawField('Repeats are read once.'),
  },
  lyric_verify: {
    before: draftField
      .optional()
      .describe(
        'The draft BEFORE the revision: lines in performance order, one string per line, repeated sections written out in full. No [SECTION] markers.'
      ),
    before_text: textTwinOf('before').optional(),
    after: draftField
      .optional()
      .describe(
        'The draft AFTER the revision, line for line against `before` under the same mandate: lines in performance order, repeated sections written out in full. No [SECTION] markers.'
      ),
    after_text: textTwinOf('after').optional(),
    blueprint: blueprintField,
    subdivision: subdivisionField,
    scheme: z
      .string()
      // ONE LETTER PER LINE (see SCHEME_RE): REPINNED 2026-09-05 (M-239)
      // from ~~64~~, the old MAX_LINES, which capped a mandate at 64 lines
      // on a route whose draft ceiling is 447.
      .max(MAX_LINES)
      .optional()
      .describe('Letter scheme over the lines, one letter per line (X = free line).'),
    numbering: numberingField,
    groups: z
      .string()
      .max(MAX_MANDATE_CHARS)
      .optional()
      .describe(
        "Groups by 1-based line numbers, written N,N;N,N. A member may name WHERE in its line it binds, written N.PLACE. Places: end, endword, head, headrime, line, T<n>. A member with no place is judged where its group's type places it (the type group_types or relation gives the group); in a group with no type it binds at end (its line's last word, from its last stress)."
      ),
    returns: z
      .string()
      .max(MAX_MANDATE_CHARS)
      .optional()
      .describe(
        'Verbatim returns: whole lines written N,N;N,N, or word identity at placements written N.PLACE,N.PLACE. Optional.'
      ),
    relation: relationField,
    group_types: groupTypesField,
    // THE SAME MANDATE lyric_check GRADES UNDER (M-189): `verify` accepted
    // `--structures=` on the CLI while this schema had no field for it, so
    // a structured round was verified under a DIFFERENT mandate from the
    // one it was checked under (the M-103 §39 shape).
    structures: z
      .string()
      .max(MAX_MANDATE_CHARS)
      .optional()
      .describe(
        "Declare a catalog STRUCTURE per group, written LABEL:NAME — exactly the field lyric_check takes, so a structured draft is VERIFIED under the mandate it was CHECKED under. Comma-separated for several groups. An unknown name refuses BY NAME. Beside a song-wide `relation` both are judged: a structured group's pairs must satisfy the relation AND the row's own judge."
      ),
    voices: voicesField,
    fallback: fallbackField,
    lexicon_supplement: lexiconSupplementField,
    lexicon_supplement_sha256: lexiconSupplementShaField,
    pronunciations: pronunciationField,
    targeted: z
      .array(z.number().int().min(1).max(MAX_LINES))
      .max(MAX_LINES)
      .optional()
      .describe(
        'The 1-based lines this revision was ASKED to change. Declaring it turns on the "you quietly rewrote lines nobody asked about" rejection — one of the three silent ways a revision goes wrong. Omit and that check does not run, which is a REFUSAL on it, not evidence the revision stayed in scope.'
      ),
  },
  lyric_recover: {
    // A paste AS PRINTED: unlike every other draft field, the rows that mark
    // structure are kept and read as structure, not dropped.
    lines: z
      .array(z.string().max(MAX_LINE_CHARS))
      .min(1)
      .max(MAX_LINES)
      .optional()
      .describe(
        "The pasted song as printed, one string per row: a row that is only a bracketed [SECTION] marker declares a section, an EMPTY entry is a stanza break, and a '---' rule is set aside and listed in `set_aside`. A bracketed label (a section name or a performance cue in brackets) is taken out of its row and the rest of the row is sung; a row of bracketed performance cues alone is set aside and never starts a section. Every other row is a sung line, a row beginning '#' or '[' included."
      ),
    lines_text: z
      .string()
      .max(MAX_LINES * (MAX_LINE_CHARS + 1))
      .optional()
      .describe(
        'The same paste as ONE newline-separated string, rows exactly as printed (blank rows and [SECTION] rows included) — for a caller whose array calls break. Send one of the two.'
      ),
    catalog_form: z
      .string()
      .min(1)
      .max(160)
      .optional()
      .describe(
        'Optional ID from the native Song Forms catalog at codexmusica.com/api/song-forms.json. Compare the declared pattern to the recovered structure and a dictionary reading. A reading comparison does not grade a new song.'
      ),
    catalog_variant: z
      .number()
      .int()
      .nonnegative()
      .optional()
      .describe(
        'Zero-based alternative for catalog_form. Omit to receive the choices when the row has alternatives.'
      ),
    catalog_counts: z
      .array(
        z.object({
          path: z.string().min(1).max(160),
          count: z.number().int().min(0).max(8192),
        })
      )
      .max(128)
      .optional()
      .describe('Repeat counts keyed by a template path or by a specific parent occurrence.'),
    placements: z
      .string()
      .max(200)
      .optional()
      .describe(
        "Which places in a line the recovered web searches, comma-separated (end, endword, head, headrime, T<n>); omit for the module's default set, which the report names."
      ),
    fallback: fallbackField,
    lexicon_supplement: lexiconSupplementField,
    lexicon_supplement_sha256: lexiconSupplementShaField,
    pronunciations: pronunciationField,
    voices: voicesField,
  },
  lyric_check: {
    lines: draftField.optional(),
    lines_text: textTwinOf('lines').optional(),
    scheme: z
      .string()
      // ONE LETTER PER LINE (see SCHEME_RE): REPINNED 2026-09-05 (M-239)
      // from ~~64~~, the old MAX_LINES, which capped a mandate at 64 lines
      // on a route whose draft ceiling is 447.
      .max(MAX_LINES)
      .optional()
      .describe('Letter scheme over the lines, one letter per line (X = free line).'),
    numbering: numberingField,
    groups: z
      .string()
      .max(MAX_MANDATE_CHARS)
      .optional()
      .describe(
        "Groups by 1-based line numbers, written N,N;N,N — the lines of each group must satisfy that group's relation. Alternative to scheme. A member may also name WHERE in its line it binds, written N.PLACE; places are end, endword, head, headrime, line, or T<n> for the n-th word. A member with no place is judged where its group's type places it (the type group_types or relation gives the group); in a group with no type it binds at end (its line's last word, from its last stress)."
      ),
    // `lyric_check` builds its own mandate rather than reading a plan, so
    // the relation is a DIRECT parameter here where `lyric_grade` takes it
    // off the plan artifact. Same coordinate, and the difference is which
    // object is the mandate (doctrine 1).
    relation: relationField,
    group_types: groupTypesField,
    // `--structures` WAS THE ARCHETYPE THIS FILE NAMES (see planArgs's
    // comment): a coordinate built, tested, and reachable from the outermost
    // layer by nothing. It lands HERE and not on lyric_plan/lyric_grade
    // because the `plan` verb does not accept it and the planner emits no
    // top-level `structures` key — taking it off the tool call while groups
    // and returns come off the plan artifact would be a second statement of
    // the mandate (doctrine 1). `lyric_check` builds its own mandate, so
    // there is no artifact to disagree with.
    structures: z
      .string()
      .max(MAX_MANDATE_CHARS)
      .optional()
      .describe(
        "Declare a catalog STRUCTURE per group, written LABEL:NAME — the group's pairs are then judged by that row's own judge at its own anchors. Comma-separated for several groups. An unknown name refuses, and the refusal lists the catalog's rows and aliases. A row with no laziness calibration for the draft's language is named in structures_uncalibrated — correctness is judged, laziness is not. Beside a song-wide `relation` the two are a CONJUNCTION: a structured group's pairs must satisfy both, so neither coordinate wins in silence — a pair its structure accepts is still charged when the relation fails it."
      ),
    voices: voicesField,
    fallback: fallbackField,
    lexicon_supplement: lexiconSupplementField,
    lexicon_supplement_sha256: lexiconSupplementShaField,
    pronunciations: pronunciationField,
    blueprint: blueprintField,
    subdivision: subdivisionField,
    returns: z
      .string()
      .max(MAX_MANDATE_CHARS)
      .optional()
      .describe(
        'Verbatim-return classes by line numbers, written N,N;N,N — each later line must repeat the first of its class word for word. Optional, joins groups.'
      ),
    // THE ONE LARGE FIELD IS ASKED FOR (owner's plan, stage 1, 2026-11-15).
    // `schema_instance_evidence` was 143,737 of a two-line check's 148,999
    // characters, and nothing a caller does with a check's verdict reads it:
    // the Lyrics page's inspection view does, through the website chat, whose
    // agent asks on every check (gemini_agent.js).
    evidence: z
      .boolean()
      .optional()
      .describe(
        'true adds `schema_instance_evidence` to the result: every schema instance behind the verdict, by far the largest field. Left out by default; the verdict, findings and coverage are complete without it.'
      ),
  },
  lyric_types: {
    word_a: z.string().max(MAX_WORD_CHARS).describe('First word of the pair.'),
    word_b: z.string().max(MAX_WORD_CHARS).describe('Second word of the pair.'),
    // WITHOUT A POSITION THE COORDINATE IS INCOMPLETE: most traditional
    // names are defined at a position in the line, so the harness names
    // nothing (UNNAMED) until one is declared. Two words handed to this tool
    // are most often two line ends, which is also what a mandate's groups
    // are, so that is the default.
    position: z
      .enum(TYPE_POSITIONS)
      .optional()
      .describe(
        "Where in a line the two words sit (default end: two line-final words, as a mandate group's members are). Traditional names are judged at this position, and many exist only at one, so the names returned depend on it."
      ),
    // THE SAME READING BASIS AS THE SCREEN (MISSING.md M-321): a lookup is
    // new work, so an omission reads the current default, and a word the
    // supplement reads is readable here exactly where lyric_screen reads it.
    lexicon_supplement: lexiconSupplementField,
    lexicon_supplement_sha256: lexiconSupplementShaField,
  },
};
Object.assign(LYRIC_TOOL_SCHEMAS.lyric_check, {
  catalog_form: LYRIC_TOOL_SCHEMAS.lyric_recover.catalog_form.describe(
    'Song Forms catalog ID. Checks the selected pattern against the current draft and supplied blueprint. Each measurement reports pass, fail or unknown. Pass catalog_form.revision_mandate to lyric_revise. Forms without positioned groups or returns also require a writing mandate.'
  ),
  catalog_variant: LYRIC_TOOL_SCHEMAS.lyric_recover.catalog_variant,
  catalog_counts: LYRIC_TOOL_SCHEMAS.lyric_recover.catalog_counts,
});
const catalogFunctionReadings = z
  .array(
    z
      .object({
        section: z.number().int().min(1).max(64),
        role: z.string().min(1).max(80),
        draft_sha256: z.string().regex(/^[0-9a-f]{64}$/),
        judgment: z.enum(['affirmed', 'rejected']),
        source: z.string().trim().min(1).max(128),
        reason: z.string().trim().min(1).max(512),
      })
      .strict()
  )
  .min(1)
  .max(64)
  .optional()
  .describe(
    'Attributed readings of the actual submitted sections. Copy section, role and draft_sha256 from declared-textual-function checks, give the source and reasoning. Changed text or divisions require fresh readings.'
  );
for (const name of ['lyric_grade', 'lyric_revise', 'lyric_check'])
  LYRIC_TOOL_SCHEMAS[name].catalog_function_readings = catalogFunctionReadings;
for (const name of ['lyric_sweep', 'lyric_plan', 'lyric_grade', 'lyric_revise']) {
  Object.assign(LYRIC_TOOL_SCHEMAS[name], {
    catalog_form: LYRIC_TOOL_SCHEMAS.lyric_recover.catalog_form.describe(
      'Song Forms catalog ID. For a new song, select a supported named section sequence instead of form. The planner keeps its role order and declared lengths. Other writing constraints must be supported by the operation. For an edit this selects the catalog pattern of the supplied draft.'
    ),
    catalog_variant: LYRIC_TOOL_SCHEMAS.lyric_recover.catalog_variant.describe(
      "Zero-based alternative. Send it only when the person gave it. Otherwise the sweep uses the form's fixed choice or draws one from the catalog by seed. A session keeps what the sweep selected. On a raw call, send any selection the sweep returns on the calls that follow, except lyric_revise with recover_only: true, which takes no selection."
    ),
    catalog_counts: LYRIC_TOOL_SCHEMAS.lyric_recover.catalog_counts.describe(
      "Repeat counts by template path or parent occurrence. Send them only when the person gave them. Otherwise the sweep uses the form's fixed counts and draws the rest by seed. A session keeps what the sweep selected. On a raw call, send any selection the sweep returns on the calls that follow, except lyric_revise with recover_only: true, which takes no selection."
    ),
  });
}
// The website chat's full revise shape. Stored run declarations are parsed with
// it too, so a record that names its writer keeps it. Two budget fields say
// who is asked, and there the service writer is, with its own attempt default.
export const KITCHEN_REVISE_SCHEMA = Object.freeze({
  ...LYRIC_TOOL_SCHEMAS.lyric_revise,
  attempts: LYRIC_TOOL_SCHEMAS.lyric_revise.attempts.describe(
    `Tier-1 attempts per flagged line. When the service writer answers, the default is ${KITCHEN_ATTEMPTS}: a rejected line is re-asked at once with its rejection quoted. Declared once per run, like max_rounds.`
  ),
  backtrack: LYRIC_TOOL_SCHEMAS.lyric_revise.backtrack.describe(
    "Tier-2 backtrack width (this connector's default is 1: when tier 1 fails on a line, ONE group rewrite is asked of the service writer that round — the whole group at once; 0 shuts it). Declared once per run, like max_rounds."
  ),
});
for (const key of KITCHEN_ONLY_FIELDS) delete LYRIC_TOOL_SCHEMAS.lyric_revise[key];
LYRIC_TOOL_SCHEMAS.lyric_revise.checkpoint = z
  .string()
  .max(MAX_STATE_CHARS)
  .optional()
  .describe(
    'Only with recover_only:true: a checkpoint that an earlier server-written run returned, VERBATIM, to export its accepted lyrics and journal. It cannot resume a run here — you write every line.'
  );

const kitchenChatOnly = () =>
  refuse(
    "KITCHEN_CHAT_ONLY: the service's own writer runs only inside the website chat. Here you write every line: send the draft without writer/checkpoint and answer each question the loop asks. A checkpoint from an earlier server-written run can still be exported with recover_only:true."
  );

// ── lyric_revise's description ────────────────────────────────────────────
// One text per surface. Outside surfaces (no kitchen) never mention a writer
// choice: the caller writes every line. The website chat's surface adds the
// service writer, which it drives on the chat model's behalf.
function reviseDescription({ kitchen = false } = {}) {
  // True on every surface this text is published on: a session carries the
  // run for its caller, a raw call names it by run_id/state, and how is
  // described with the session and on those fields, not here.
  const common =
    "THE WORKING ORDER'S LAST STEP, and the only tool whose output contains a FINISHED song. It drives the " +
    "harness's revise loop over the draft against the SAME plan lyric_plan drew — same seed, same plan " +
    `declarations (${PLAN_DECLARATIONS}), or a DIFFERENT plan is revised — under the reading declarations ` +
    `(${READING_DECLARATIONS}) lyric_grade used; or, for a pasted song, against the same mandate lyric_check ` +
    'graded (no seed; scheme or groups, optional returns/relation/structures, blueprint with subdivision) — the ' +
    'plan declarations belong to a seeded run and are refused without a seed. The loop grades, holds every ' +
    'flagged line open, and keeps going until a stop condition. THERE IS NO SONG IN ANY RESPONSE ' +
    "UNTIL THE LOOP REACHES A STOP CONDITION. At a stop condition the tool result's first text block is the " +
    'rendered song in performance order under its bracket headers with a [FINISHED — seed N — exit E — ' +
    'STOP_REASON — ...] stamp. The stamp marks a stop, not a finished song: ONLY exit 0 with certified ' +
    'coverage is finished. Exit 3 names the lines still open, or — with no line open — the WHOLE-DRAFT ' +
    'FLAG(S) standing: a PARKED song either way; `status` says which of the two, and `loop_whole_flag_codes` ' +
    'names the flags. Exit 2 means coverage was not certified (`coverage` and `certified` say which pairs ' +
    'went unjudged); when its stamp also names UNRESOLVED lines, the song is parked as well. An exit 2 or 3 ' +
    'stop is not finished; its note names the next call. ' +
    'Budget fields (max_rounds, attempts, backtrack) are declared once per run; a ' +
    `moved declaration is refused. Every sung line, in the draft and in each answer, is at most ${MAX_LINE_CHARS} characters. ` +
    'A journal_capacity stop preserves ' +
    'the exact journal and accepted draft and cannot resume; reduce the requested scope before independent ' +
    'new_run work. ';
  const interview =
    "YOU WRITE EVERY LINE. A suspended call returns [AWAITING PROPOSAL] and the writer's brief for ONE " +
    'question as its first text block — which lines and what they must answer — and no song. Answer by calling lyric_revise again with only `answer` (exactly one ' +
    'line of song text) or `answers` (one {line, text} per asked line — the shape for a batch or a group ' +
    'question): the run keeps its declarations and the draft it opened on, and the call names the run the ' +
    'way this connection carries it. Each call resumes from its saved, sealed position, or replays its ' +
    'record when that position cannot be trusted; the same questions arrive in the same order either way. ' +
    'A call that nears its time limit stops between steps (exit 5) and the next call with no answer ' +
    'continues it. To start again on a different draft, grade that draft first, then ' +
    'send it with `new_run: true`; `new_run: true` with no draft and the run_id starts from the song as ' +
    'the run left it, its accepted fixes included. A line a run flagged but did not ask about, or a line ' +
    'its loop replaced, keeps its text for up to 3 hours unless the song is certified, half or more of ' +
    'its lines are rewritten, or a later run on the song frees it (a later run on the song protects only ' +
    'the lines it flags without asking about them and the lines its own loop replaces): a draft that changes it, or puts a replaced line back, is refused ' +
    '(BRIEF_REQUIRED names the lines). ';
  const chat =
    'ON THIS SURFACE THE SERVICE WRITER ANSWERS: after lyric_grade, send the seed and no draft, and the ' +
    'graded draft and its declarations are taken from the record (after a revise of that draft, the song ' +
    'as the revise left it, its accepted fixes included); a draft sent with the call must be ' +
    'that exact draft, unchanged. One call runs the ' +
    'loop to a stop condition, the writer answering each question (a group question asks for every line of ' +
    'the group at once). An interrupted call records a checkpoint that the next lyric_revise call for the ' +
    'same song resumes (the chat carries it for you), with `final_draft` as the exact accepted lines and ' +
    '`replay_draft` as the original input; never replay answers against final_draft, and never resume an ' +
    'unknown provider completion. After a migration refusal, `recover_only: true` with only the original ' +
    'checkpoint exports its accepted lyrics and journal without replay or restamping. ';
  return common + (kitchen ? chat : interview);
}

// ── registration ───────────────────────────────────────────────────────────

export function registerLyricTools(server, tool) {
  tool(
    server,
    'lyric_screen',
    {
      title: 'Screen word pairs before writing',
      description:
        'Which relations does each word pair stand in? Every unordered pair among the words is listed with EVERY ' +
        'relation it stands in — each coarse relation (RHYME, RIME_RICHE, PROMOTED_RHYME, ASSONANCE, CONSONANCE) at its ' +
        'own cut and every registry schema judged at the two words — plus the schemas that could not decide at the ' +
        "pair, or the grader's own refusal for an unreadable word. A pair " +
        'standing in no relation is reported as standing in none. USE THIS BEFORE WRITING to check proposed pairs against ' +
        'the declared requirements. HOMEOTELEUTON and MODAL_RHYME codes prohibit a pair in writing. Pass `relation` to ask the question a mandate declaring it will ask (SATISFIES / ' +
        'VIOLATES / REFUSED per pair), reported independently beside the relation list. ' +
        'Scope: this screens bare candidate words on fixed carrier lines, not the eventual lyric lines; coarse relations ' +
        'search anchor spans and may differ in full-line context. ' +
        'Only lyric_grade on the exact planned draft establishes whether its actual bindings satisfy the mandate. ' +
        'In a creation session lyric_screen comes after lyric_plan, and one successful lyric_screen under a plan is ' +
        "required before that plan's lyric_grade; the session records the words and `relation` it screened and the plan it ran under. " +
        EXECUTION_CONTRACT,
      inputSchema: LYRIC_TOOL_SCHEMAS.lyric_screen,
    },
    async (a) => {
      checkWords(a.words);
      const sargs = [...globalsFor(a), 'screen', ...a.words];
      if (a.relation) sargs.push(`--relation=${a.relation}`);
      const r = await runVerb(sargs);
      const v = verdictOf(r);
      // EVERY RELATION EACH PAIR STANDS IN, off the harness's authenticated
      // record rather than parsed out of the table: `relations` is the
      // admitted coarse relations plus every registry schema true at the
      // two end words, `undecided` the schemas that could not decide.
      if (r.lyric_result?.status === 'screened' && Array.isArray(r.lyric_result.pairs))
        v.pairs = r.lyric_result.pairs;
      return v;
    }
  );

  tool(
    server,
    'lyric_plan',
    {
      title: 'Plan a song shape (seeded, reproducible)',
      description:
        'The PLANNING phase: seed in, a complete song shape out — sections with bars/meter/start beat, a rhyme plan, verbatim-return ' +
        `rules, a hook slot, and a writer brief to write to. Deterministic: the same seed and the same declarations (${PLAN_DECLARATIONS}) ` +
        'always return the same plan, and every free choice is disclosed beside the space it was drawn from (meters come from a ' +
        'derived cycle grammar). It writes NO WORDS: the writer (model or human) writes to the brief, then ' +
        'lyric_grade checks the draft against this same plan. lyric_sweep returns the seeds whose shape holds what it ' +
        'declares. In a creation session the plan ' +
        'comes after an accepted lyric_sweep, and ' +
        `must repeat the accepted sweep's ${joinedNames(SWEEP_COORDINATES)} and pass the sweep's \`want\` list as \`wants\`; ` +
        "for a seed the sweep accepted under the same declarations, the plan is that seed's shape; `choices.seed_redraw` " +
        "appears only when the draw was conditioned. A `title` is optional. On a plan with a hook slot, declaring one answers 'is the " +
        "title in the hook?' — and the answer can be NO, which is a FLAG, so write the hook line to contain the title's words as a " +
        'contiguous run. On a plan with no hook slot (the plan can omit one) a title only names the song and that ' +
        'question is not asked. Leave `title` out and the seed draws one: the plan records the line it comes from ' +
        "(the hook line when there is a hook slot), and grading takes an unbroken run of that line's words from the draft. " +
        "The tool result's first text block is the plan report and writer brief: when showing the shape, " +
        'keep the bracket header rows exactly as written (they carry lines/bars/meter/start beat). A row that names an ' +
        "earlier section stands for that section's bracket header and every row under it. A section's own row that " +
        'names only the bracket, or the bracket and score label, of the first section of its name stands for those, ' +
        'and its own rows follow it. Where the first section of a name says every later one has its rows, a later one ' +
        'that prints none of them has those rows. In the report, a row that names sections the same as another stands ' +
        "for that one's row, for each of them. The second block is the " +
        "verdict. Its `next` names the next call: lyric_grade on the complete draft, or in a creation session this plan's " +
        "lyric_screen, which its grade needs first. `next_call` names that call's tool and the arguments the server sets.",
      inputSchema: LYRIC_TOOL_SCHEMAS.lyric_plan,
    },
    (a) =>
      withTempDir(async (dir) => {
        const conflict = statementConflict(statementsOf(a, 'wants').conflict, 'STATEMENT_CONFLICT');
        if (conflict) throw refuse(conflict);
        const r = await runVerb([
          'plan',
          ...(await seededPlanArgs(a)),
          `--out=${path.join(dir, 'plan.json')}`,
        ]);
        const verdict = verdictOf(r);
        // Same presentation-first shape as lyric_grade: the report (plan
        // rows + writer brief, headers intact) leads as plain text.
        if (r.code === 0) {
          // The report ends with the CLI's own apparatus — the path the plan
          // was written to on this server and the python commands that
          // would grade it — which is neither the plan nor anything a caller
          // runs; lyric_grade is the grading step here.
          const wrote = r.stdout.search(/^[ \t]*WROTE plan\b/m);
          const report = wrote >= 0 ? r.stdout.slice(0, wrote).trimEnd() + '\n' : r.stdout;
          const plan = JSON.parse(await readFile(path.join(dir, 'plan.json'), 'utf8'));
          verdict.plan = plan;
          const spans = r.lyric_result?.multiword_relations;
          if (spans && Object.keys(spans).length) verdict.multiword_relations = spans;
          verdict.plan_sha256 = planSha256Of(plan);
          verdict.plan_request = planRequest(plan);
          // How each thing a new song states was stated, and what the plan
          // holds for it (stage 3). `draw` never reaches the planner.
          verdict.statements = planStatements({ ...a, draw: drawList(a.draw) }, plan);
          // The verdict block carries everything verdictOf stamped — path,
          // ms, plan_lines (M-216) — and not the report, which is block 0.
          // This block used to re-spell the verdict as {exit_code, meaning}
          // by hand, so a plan row never said which path answered or how
          // many lines the plan drew: round 9's "large drawn shape" stayed
          // an inference through round 11 for this reason (M-219).
          // The plan verdict's `next`: the call that takes this plan on. The
          // closing lines cut above were the CLI's way to say it; this is the
          // connector's. A session replaces both with the call its receipts
          // admit (withSweepNext in lyric_workflow.js).
          verdict.next_call = {
            tool: 'lyric_grade',
            args: { seed: plan.request?.seed ?? a.seed, ...catalogSelection(planRequest(plan)) },
          };
          verdict.next = planNext(verdict.next_call, verdict.plan_lines ?? plan.line_slots?.length);
          const { report: _report, ...stamped } = verdict;
          return {
            content: [
              { type: 'text', text: report },
              { type: 'text', text: JSON.stringify({ ...stamped, exit_code: 0 }) },
            ],
          };
        }
        // A refused plan says whether another seed can help, from the
        // planner's own record and never from its sentence.
        if (r.code === 2 && ['seed', 'request', 'repeat'].includes(verdict.plan_refusal?.scope))
          verdict.next = planRefusedNext(verdict.plan_refusal.scope);
        return verdict;
      })
  );

  tool(
    server,
    'lyric_grade',
    {
      title: 'Grade a draft against its plan',
      description:
        'The whole-song verdict: re-derives the plan from the SAME seed and the same plan declarations given to ' +
        `lyric_plan (${PLAN_DECLARATIONS} — a session restores the recorded plan declarations. Without a session repeat each one or a DIFFERENT ` +
        "plan is graded), fills it with the draft, and grades — each group's relation, verbatim returns, meter fit, section " +
        `functions, the slop floor — under the reading declarations (${READING_DECLARATIONS}), which lyric_revise then ` +
        "carries unchanged. The tool result's first text block is the graded draft in performance order under its " +
        "bracket headers (each section's lines, bars, meter and start beat) and the [GRADED — seed …] stamp. It is not a " +
        'finished song. Keep it for revision. Show a new song only after lyric_revise returns finished_clean, exit_code 0 and certified true. ' +
        'The second block is the verdict — READ IT, NOT THE EXIT CODE: ' +
        'measurement_status "graded" means the draft was measured; certified and coverage say whether every mandated ' +
        'pair and requested layer was judged (coverage.refused_obligations names what was not); flags and whole_flags ' +
        'count the FLAGS standing (defects). The code follows from those: 0 is measured and certified with no flag; ' +
        '3 is measured and certified with a flag or a whole-draft flag standing; 2 is either ' +
        'measured with coverage incomplete (flags may stand too) or refused with nothing measured (refusal names why). ' +
        'The stamp says which. HOMEOTELEUTON and MODAL_RHYME are mandatory writing flags, not advisory notes; ' +
        'revision cannot introduce them and a flagged draft cannot finish cleanly. NOTES are measurements, not defects. ' +
        "At exit 0 or 3 the verdict's `next` names the next call, lyric_revise on this exact draft, " +
        "unchanged. `next_call` names that call's tool and the arguments the server sets: `seed`, and " +
        "`new_run` in a session when a run is open or this plan's run has started. `next_call` is not " +
        'the whole call: `next` says what to send with it, which is this exact draft and its declarations, or ' +
        "no draft where the grade's record holds them (a session, the website chat). " +
        (server.kitchen ? 'The service writer answers that lyric_revise run. ' : '') +
        'Where a live revise run keeps the text of a line this draft changes, that revise would be ' +
        'refused (BRIEF_REQUIRED): `next` names the lines to put back instead, and `next_call` is absent, ' +
        "unless the grade's record holds the song a lyric_revise of this graded draft left (a session, the " +
        'website chat): the call named is then the lyric_revise that starts from that song, with no draft. ' +
        'At exit 2 `next` names each word that could not be judged, with its line and what to ' +
        'change, and then the lyric_grade call that judges the changed draft. ' +
        EXECUTION_CONTRACT,
      inputSchema: LYRIC_TOOL_SCHEMAS.lyric_grade,
    },
    (a) =>
      withTempDir(async (dir) => {
        takeLines(a, 'draft', 'draft_text');
        checkLines(a.draft);
        const draftPath = path.join(dir, 'draft.txt');
        const bpPath = path.join(dir, 'bp.json');
        const planPath = path.join(dir, 'plan.json');
        await writeFile(draftPath, serializeWritingDraft(a.draft, a.catalog_form), 'utf8');

        // 1. The plan's own mandate halves, from the plan artifact itself.
        const creationArgs = await seededPlanArgs(a);
        const p1 = await runVerb(['plan', ...creationArgs, `--out=${planPath}`]);
        if (p1.code !== 0) return verdictOf(p1);
        const plan = JSON.parse(await readFile(planPath, 'utf8'));

        // 2. Fill -> completed blueprint + the rendered song.
        const p2 = await runVerb([
          'plan',
          ...creationArgs,
          `--fill=${draftPath}`,
          `--out=${bpPath}`,
        ]);
        if (p2.code !== 0) return verdictOf(p2);

        // 3. The grade, exactly as the plan's own GRADE IT line spells it.
        // THAT SENTENCE WAS FALSE FROM 2026-08-25 TO 2026-08-26 and the two
        // lines are worth it: `b0070e1` added `--relations=` to that line
        // (M-117) and this block went on picking THREE coordinates off the
        // artifact, so the comment kept asserting a correspondence that had
        // stopped holding. It is an EQUALITY, not a description, and
        // `mcp/test.mjs` pins it now rather than trusting it (doctrine 48).
        const songArgs = [...globalsFor(a), NO_INSTANCE_EVIDENCE, 'song', bpPath, draftPath];
        if (plan.groups) songArgs.push(`--groups=${plan.groups}`);
        if (plan.returns) songArgs.push(`--returns=${plan.returns}`);
        // The relation comes off the PLAN, not off the tool call, for the
        // same reason groups and returns do: the plan is the one artifact
        // that records what was asked for, and grading against anything else
        // would be a second statement of the mandate (doctrine 1).
        if (plan.relation) songArgs.push(`--relation=${plan.relation}`);
        // PER-GROUP RELATIONS: the type each group drew (2026-10-27, D1),
        // or the declared one. They go through byte-identical to
        // `quality/plan.py`'s `grading_command()` spelling, sorted by label
        // (doctrine 1).
        // `execFile` passes ONE argv token and there is no shell, so a name's
        // parentheses and apostrophes need no quoting here.
        if (plan.relations && Object.keys(plan.relations).length)
          songArgs.push(
            `--relations=${Object.keys(plan.relations)
              .sort()
              .map((k) => `${k}:${plan.relations[k]}`)
              .join(',')}`
          );
        songArgs.push('--subdivision', String(plan.subdivision));
        const p3 = await runVerb(songArgs);
        const render = extractRender(p2.stdout);
        const verdict = verdictOf(p3);
        verdict.plan_sha256 = planSha256Of(plan);
        verdict.plan_request = planRequest(plan);
        requestContext().recordRebuild?.(plan, verdict.plan_sha256);
        // The grade verdict's `next`: the call that takes this exact draft on.
        // Set only at exit 0 or 3 on a grade the creation gate records as a
        // receipt (gradeVerdictQualifies). At exit 2 the gate admits two moves
        // (choose readings and grade again, or revise as an uncertifiable
        // repair), so no single call is named there. `next_call` carries the
        // tool and the arguments the server sets (seed, and new_run in a
        // session), not the draft or declarations; a session replaces both
        // with the call its receipts admit (withSweepNext in lyric_workflow.js).
        if ([0, 3].includes(verdict.exit_code) && gradeVerdictQualifies(verdict)) {
          verdict.next_call = {
            tool: 'lyric_revise',
            args: { seed: plan.request?.seed ?? a.seed, ...catalogSelection(planRequest(plan)) },
          };
          verdict.next = gradeNext(verdict.exit_code);
          briefGradeNext(verdict, a.draft);
        } else if (
          verdict.exit_code === 2 &&
          verdict.measurement_status === 'graded' &&
          verdict.certified !== true
        ) {
          // A measured draft that could not all be judged named no next step,
          // and its cause sat inside a result of several hundred thousand
          // characters. `next` names each word with its line and its cause.
          // No `next_call`: the remedy is a change to the words or to what is
          // declared, and only the caller can make it.
          verdict.next = unjudgedNext(
            verdict,
            (verdict.flags || 0) + (verdict.whole_flags || 0)
              ? 'The flags in `blocking` need a change too. Then call lyric_grade again with the complete changed draft and the same seed and declarations.'
              : 'Then call lyric_grade again with the complete changed draft and the same seed and declarations.'
          );
        }
        // The SONG leads as its own plain-text block so a client presents
        // it instead of reformatting escaped JSON — the Wide Room
        // screenshot (2026-08-19) showed a Claude client rewriting the
        // bracket headers to bare [SECTION] when the render arrived as a
        // JSON field. What arrives presentation-ready gets presented.
        //
        // The stamp under the song is SERVER-written so the seed and the
        // verdict reach the user even through a client that reproduces
        // block 0 verbatim and relays nothing else (the 2026-08-19 site
        // transcript: a real plan, a real grade, and the user shown
        // neither). A bracket line is apparatus by the harness's own
        // loader rule, never song text.
        if (render) {
          const stamp = gradeStamp(a.seed, verdict);
          return {
            content: [
              { type: 'text', text: `${render}\n\n${stamp}` },
              { type: 'text', text: JSON.stringify(verdict) },
            ],
          };
        }
        return { rendered_song: null, ...verdict };
      })
  );

  tool(
    server,
    'lyric_revise',
    {
      title: 'Drive the revise loop to a stop condition (the finishing step)',
      description: reviseDescription({ kitchen: server.kitchen }) + EXECUTION_CONTRACT,
      inputSchema: server.kitchen ? KITCHEN_REVISE_SCHEMA : LYRIC_TOOL_SCHEMAS.lyric_revise,
      // Only the website chat's writer calls out to a model provider.
      annotations: { readOnlyHint: false, idempotentHint: false, openWorldHint: server.kitchen },
    },
    (a) => {
      if (a.recovery_part != null && !a.recover_only)
        throw refuse(
          'recovery_part requires recover_only:true; it cannot request a writer continuation.'
        );
      if (!server.kitchen && !a.recover_only && a.checkpoint != null) throw kitchenChatOnly();
      // What the CALLER declared, before anything is carried in from a run
      // record or a state: only a declaration the caller made can be refused
      // as not belonging to the kind of run it opens.
      const sent = new Set(Object.keys(a).filter((k) => declared(a[k])));
      // The hash of the plan a seeded call without a wire was built under
      // (below), stamped on whatever that call returns.
      let planSha256 = null;
      // A STATE THAT IS ITS RUN'S LATEST RECORD CONTINUES THAT RUN. The state
      // carries a digest of its run's capability, so an exact match names one
      // run: continuing by state then keeps the run_id and advances its
      // revision, where it used to mint a new cached record on every call —
      // one song, one record per answer, in a cache all callers share. A
      // state that is not its run's latest (a retry, a fork) still opens an
      // independent run, as before.
      if (!a.recover_only && a.run_id == null && !a.new_run && typeof a.state === 'string') {
        const held = RUNS.byState(a.state);
        if (held) {
          a.run_id = held.run_id;
          a.run_revision = held.revision;
        }
      }
      return a.recover_only
        ? recoverContinuationOnly(a)
        : withRunLock(a, () =>
            withTempDir(async (dir) => {
              // A seed is a musical declaration, never an ownership key. Knowing
              // another caller's seed cannot discover, modify, or erase their run.
              if (
                a.new_run &&
                (a.state != null || a.checkpoint != null || a.answer != null || a.answers != null)
              )
                throw refuse(
                  '`new_run` starts on a draft: omit state, checkpoint, answer and answers'
                );
              let runKey = runKeyOf(a);
              const runRec = a.new_run ? null : a.run_id ? RUNS.byId(a.run_id) : null;
              if (a.draft_text != null || a.draft != null) {
                const wire = a.state || a.checkpoint;
                const form =
                  a.catalog_form ??
                  runRec?.decl?.catalog_form ??
                  (wire ? decodeState(wire).connector_declarations?.catalog_form : undefined);
                takeLines(a, 'draft', 'draft_text', { form });
              }
              // A host that restores a run's draft into the call (a session,
              // a resume) says so: that draft is not the caller's own.
              const sentDraft = a.draft != null && requestContext().hostDraft !== true;
              // A RESTART THAT SENDS NO LYRICS starts from the song as its run
              // left it, accepted fixes included, never the draft it opened
              // on (owner, 16 Nov; #665): no accepted fix is lost or undone.
              if (a.new_run && a.draft == null && typeof a.run_id === 'string') {
                const left = RUNS.byId(a.run_id);
                let song = null;
                if (left && (left.state || left.checkpoint))
                  try {
                    song = curOf(decodeState(left.state || left.checkpoint));
                  } catch {
                    song = null;
                  }
                if (!['suspended', 'interrupted', 'uncertain_proposal'].includes(left?.status))
                  song = null;
                if (!Array.isArray(song) && Array.isArray(left?.draft)) song = left.draft;
                if (Array.isArray(song)) a.draft = [...song];
              }
              // Minted before the verb runs so every state this call encodes
              // names the run it belongs to (see RUNS.byState).
              // A run the record cache lost (a restart, an eviction) but the
              // ledger still knows keeps its id, so its revision goes on
              // advancing and its older revisions stay refused.
              const ledgerMark = !runRec && a.run_id && !a.new_run ? RUNS.mark(a.run_id) : null;
              const runId = runRec?.run_id ?? (ledgerMark ? a.run_id : newRunId());
              if (runRec?.status === 'journal_capacity')
                throw refuse(
                  'JOURNAL_CAPACITY: this run reached its journal capacity. Keep its returned state/checkpoint and final_draft. This run cannot resume; an identical restart may hit the same limit. Reduce the requested scope explicitly before independent new_run work.'
                );
              if (a.run_id && !a.new_run && !runRec && a.state == null && a.checkpoint == null) {
                // The record is gone (a restart, the TTL) and nothing to carry
                // was sent. Where the LEDGER knows the run, its refusals come
                // first (finished, stale or missing revision), and an
                // unfinished run at its latest revision continues on the draft
                // the caller holds, as a parked run is continued: a run that
                // stopped with open lines and no checkpoint leaves a /chat
                // client no `state` to pass back (BB8 N1).
                const ledgerSays = ledgerMark ? runRefusal(null, a, ledgerMark) : null;
                if (ledgerSays) throw refuse(ledgerSays);
                if (!ledgerMark)
                  throw refuse(
                    `\`run_id\` ${a.run_id} names no run this tool remembers — it may have finished, expired (${Math.round(RUNS.ttlMs / 3600000)} h idle) or been forgotten by a restart; pass \`state\` back, or omit \`run_id\` and send the draft to open a fresh run`
                  );
                if (!Array.isArray(a.draft))
                  throw refuse(
                    `REFUSED: run ${a.run_id} is at revision ${ledgerMark.revision}, but its record was lost (a restart or an expiry), so there is nothing to carry. Continue it with \`run_id\`, \`run_revision\` ${ledgerMark.revision} and the song you hold as \`draft_text\` (one newline-separated string), or send \`new_run: true\` with it. Nothing was run.`
                  );
              }
              const runWander = runRefusal(runRec, a, ledgerMark);
              if (runWander) throw refuse(runWander);
              const carried = { state: false, draft: false, decl: false };
              if (runRec) {
                const recDecl = withLegacyLexicon(runRec.decl);
                const held = runRec.state || runRec.checkpoint;
                await restoreEquivalentNumbering(
                  a,
                  recDecl,
                  numberingInputForRun(runRec, a),
                  held ? recordedNumberingScheme(decodeState(held)) : runRec.reader_scheme
                );
                const moved = movedDeclarations(recDecl, a);
                if (moved.length) throw refuse(movedRefusal(runRec, moved));
                for (const [k, v] of Object.entries(recDecl || {}))
                  if (a[k] === undefined) {
                    a[k] = v;
                    carried.decl = true;
                  }
                if (
                  (runRec.status === 'suspended' ||
                    (runRec.status === 'interrupted' && runRec.decl?.writer === 'interview')) &&
                  a.state == null &&
                  typeof runRec.state === 'string'
                ) {
                  a.state = runRec.state;
                  carried.state = true;
                }
                if (
                  ['suspended', 'interrupted'].includes(runRec.status) &&
                  a.draft == null &&
                  Array.isArray(runRec.draft)
                ) {
                  a.draft = runRec.replay_draft || runRec.draft;
                  carried.draft = true;
                }
                if (
                  ['interrupted', 'uncertain_proposal'].includes(runRec.status) &&
                  a.checkpoint == null &&
                  runRec.checkpoint
                ) {
                  a.checkpoint = runRec.checkpoint;
                  carried.state = true;
                }
              }
              // Only the outer connector contract changes here. The worker reads
              // its original journal schema, and foldedOf/askedOf see raw state.
              const checkpointWire = a.checkpoint;
              // The wires this call continues from, as the caller sent them
              // (or the record carried them). One a run already moved past is
              // refused here, before any work, run_id or not (the ledger).
              const inputWires = [a.state, a.checkpoint];
              const continuing =
                !a.new_run && (a.state != null || a.checkpoint != null || a.run_id != null);
              for (const field of ['state', 'checkpoint'])
                if (a[field] != null) {
                  const decoded = decodeState(a[field]);
                  assertContinuationCapacity(decoded);
                  if (decoded.new_run_required || decoded.status === 'journal_capacity')
                    throw refuse(
                      'JOURNAL_CAPACITY: this journal is a recovery artifact and cannot resume. Keep it and its final_draft or accepted_lines. An identical restart may hit the same limit; reduce the requested scope explicitly before independent new_run work.'
                    );
                  if (field === 'state') {
                    // The seal is checked first, over the state exactly as it
                    // was returned (LOOP_REDESIGN.md §2.0.1).
                    verifyInterviewCursor(decoded);
                    if (!decoded.connector_declarations || !Array.isArray(decoded.input_draft))
                      throw refuse(
                        'CONTINUATION_INVALID: interview state lacks original input and declarations; preserve it as a recovery artifact.'
                      );
                    assertRecordedLexicon(decoded.connector_declarations);
                    const decl = withLegacyLexicon(
                      declarationsOf(
                        z.object(KITCHEN_REVISE_SCHEMA).parse(decoded.connector_declarations)
                      )
                    );
                    await restoreEquivalentNumbering(
                      a,
                      decl,
                      decoded.input_draft,
                      recordedNumberingScheme(decoded)
                    );
                    const moved = movedDeclarations(decl, a);
                    if (moved.length)
                      throw refuse(
                        'state declarations moved: ' + moved.map((x) => x.field).join(', ')
                      );
                    for (const [key, value] of Object.entries(decl))
                      if (a[key] === undefined) {
                        a[key] = value;
                        carried.decl = true;
                      }
                    checkLines(decoded.input_draft);
                    if (a.draft == null) {
                      a.draft = decoded.input_draft;
                      carried.draft = true;
                    }
                    if (JSON.stringify(a.draft) !== JSON.stringify(decoded.input_draft))
                      throw refuse(
                        'state resume requires its original replay_draft; accepted lyrics cannot replace replay input.'
                      );
                    // Connector metadata is carried outside the worker's journal budget.
                    delete decoded.connector_declarations;
                    delete decoded.connector_semantic_identity;
                    delete decoded.connector_run_ref;
                  }
                  a[field] = JSON.stringify(decoded);
                }
              let checkpoint = null;
              if (a.checkpoint != null) {
                try {
                  checkpoint = JSON.parse(a.checkpoint);
                } catch {
                  throw refuse(
                    '`checkpoint` is not the JSON this tool returned — pass it back VERBATIM'
                  );
                }
                if (
                  checkpoint?.version !== 1 ||
                  !Array.isArray(checkpoint.input_draft) ||
                  !Array.isArray(checkpoint.accepted_lines) ||
                  !checkpoint.answered
                )
                  throw refuse(
                    '`checkpoint` lacks its version, original input, accepted lines or completed answer journal'
                  );
                if (checkpoint.uncertain_proposal)
                  throw refuse(
                    'The last provider request may have completed, but its answer was not recorded. This checkpoint cannot safely resume that request. The returned final_draft contains every accepted edit and replay_draft preserves the original input. To start independent work from those accepted lines, use new_run with that draft and omit checkpoint/state; another provider request may incur additional cost.'
                  );
                checkLines(checkpoint.input_draft);
                checkLines(checkpoint.accepted_lines);
                if (checkpoint.connector_declarations) {
                  assertRecordedLexicon(checkpoint.connector_declarations);
                  const decl = withLegacyLexicon(
                    declarationsOf(
                      z.object(KITCHEN_REVISE_SCHEMA).parse(checkpoint.connector_declarations)
                    )
                  );
                  await restoreEquivalentNumbering(
                    a,
                    decl,
                    checkpoint.input_draft,
                    recordedNumberingScheme(checkpoint)
                  );
                  const moved = movedDeclarations(decl, a);
                  if (moved.length)
                    throw refuse(
                      'checkpoint declarations moved: ' + moved.map((x) => x.field).join(', ')
                    );
                  for (const [k, v] of Object.entries(decl))
                    if (a[k] === undefined) {
                      a[k] = v;
                      carried.decl = true;
                    }
                }
                if (a.draft == null) {
                  a.draft = checkpoint.input_draft;
                  carried.draft = true;
                }
                if (JSON.stringify(a.draft) !== JSON.stringify(checkpoint.input_draft))
                  throw refuse(
                    'checkpoint resume needs its original replay_draft as draft; accepted lines are presentation/recovery data, not the replay input'
                  );
                // Metadata has been validated and carried into a; the worker's
                // 448 KiB journal budget excludes this separately bounded envelope.
                delete checkpoint.connector_declarations;
                delete checkpoint.connector_semantic_identity;
                delete checkpoint.connector_run_ref;
              }
              // Every recorded declaration is carried in by now, so an omitted
              // supplement means NEW work (the current default) only when
              // nothing was resumed; a resumed record without one predates the
              // field and stays on CMUdict alone (lexicon_basis.js).
              applyLexiconBasis(a, {
                continuing: !!runRec || a.state != null || a.checkpoint != null,
              });
              runKey = runKeyOf(a);
              if (!Array.isArray(a.draft))
                throw refuse(
                  '`draft` omitted and no draft is carried for this run — pass the song lines (the SAME draft on every call of one run; the tool carries it for you after a suspended call)'
                );
              checkLines(a.draft);
              const draftPath = path.join(dir, 'draft.txt');
              const statePath = path.join(dir, 'state.json');
              const checkpointPath = path.join(dir, 'checkpoint.json');
              await writeFile(draftPath, serializeWritingDraft(a.draft, a.catalog_form), 'utf8');
              const checkpointInput = checkpoint ? JSON.stringify(checkpoint) + '\n' : null;
              if (checkpointInput) await writeFile(checkpointPath, checkpointInput, 'utf8');
              // The caller can carry the record independently of the run cache. The blob
              // is the harness's OWN deferred-run state (its `answered` block is a
              // valid --propose=replay: file), so the revision is reproducible by
              // anyone holding the conversation — and it cannot be forged into a
              // finished song. A verdict is trusted only under this server's
              // seal: an edited outcome, journal or saved position fails the
              // seal, the position is dropped, and every answer is REPLAYED
              // through verify() on this call (LOOP_REDESIGN.md §2.0.1). The
              // render below only ever comes from the verb's own run past a
              // stop condition.
              if (a.state != null) {
                let st;
                try {
                  st = JSON.parse(a.state);
                } catch {
                  throw refuse(
                    '`state` is not the JSON this tool returned — pass it back VERBATIM'
                  );
                }
                if ((a.answer != null || a.answers != null) && !st?.pending)
                  throw refuse(
                    '`answer`/`answers` was given and `state` holds no pending question — there is nothing it answers'
                  );
                // M-248: the structured answer becomes the harness's own row
                // format here, keyed on the question's kind.
                if (Array.isArray(a.answers)) {
                  const answer = answerFromRows(a.answers, st?.pending);
                  if (a.answer != null && a.answer !== answer)
                    throw refuse(
                      'Conflicting answer and answers: send one exact proposal representation.'
                    );
                  a.answer = answer;
                }
                if (a.answer != null) {
                  if (!st || !st.pending)
                    throw refuse(
                      '`answer`/`answers` was given and `state` holds no pending question — there is nothing it answers'
                    );
                  // The same bound `answers` states in its schema and the
                  // service writer's brief states, refused here before the
                  // loop runs rather than after it has spent an attempt.
                  // Code points, as the schema and the harness count.
                  const answered = answeredLines(a.answer);
                  const long = answered.find((t) => [...t].length > MAX_LINE_CHARS);
                  if (long != null)
                    throw refuse(
                      `ANSWER_TOO_LONG: an answered line is at most ${MAX_LINE_CHARS} characters and this one has ${[...long].length}. Nothing was run and the same question is still pending — answer it again with a shorter line.`
                    );
                  // The room the run's journal reserved for one line (the
                  // harness refuses the same line as INVALID_INTERVIEW_ANSWER
                  // after the call has started). A line of at most 200
                  // characters always fits; a longer one fits unless it is
                  // mostly characters of several bytes each.
                  const heavy = answered.find(
                    (t) =>
                      Buffer.byteLength(t, 'utf8') > ANSWER_LINE_UTF8_BYTES ||
                      Buffer.byteLength(JSON.stringify(t), 'utf8') - 2 > ANSWER_LINE_JSON_BYTES
                  );
                  if (heavy != null)
                    throw refuse(
                      `ANSWER_TOO_LONG: an answered line is at most ${ANSWER_LINE_UTF8_BYTES} bytes as UTF-8, the room this run reserved for it, and this one is ${Buffer.byteLength(heavy, 'utf8')} (${[...heavy].length} characters). Nothing was run and the same question is still pending — answer it again with a shorter line.`
                    );
                  st.pending.answer = a.answer;
                }
                // The newly supplied answer counts too. Reject before the worker
                // can consume it if an externally supplied near-limit journal
                // leaves insufficient room; the caller retains both exact inputs.
                assertContinuationCapacity(st);
                // The fold receipt must read the submitted answer too, whether
                // it arrived embedded in state or through answer/answers beside
                // a run capability. This string is request-local; the cached
                // predecessor remains immutable until the accepted successor.
                a.state = JSON.stringify(st);
                // The no-progress count is the connector's, read off `a.state`
                // when this call ends; the harness never sees or returns it.
                const { stalls: _stalls, ...forHarness } = st;
                await writeFile(statePath, JSON.stringify(forHarness, null, 2) + '\n', 'utf8');
              } else if (a.answer != null || a.answers != null) {
                throw refuse(
                  '`answer`/`answers` without `state` — the first call has no question to answer'
                );
              }
              // SEEDED: `finish` reads the mandate off the plan. UNSEEDED (M-195):
              // `revise` under the declared mandate, with the same deferred state,
              // the same stop conditions and — since M-195 — the same render and
              // [FINISHED — …] stamp, so a pasted song has the same door to a
              // finished song a planned one has.
              const seeded = a.seed != null;
              const pasted = { ...a };
              const selected = seeded ? undefined : await pastedFormMandate(pasted, a.draft);
              const hasScheme = pasted.scheme != null && pasted.scheme !== '';
              const hasGroups = pasted.groups != null && pasted.groups !== '';
              if (
                seeded &&
                (hasScheme ||
                  hasGroups ||
                  a.returns ||
                  a.numbering != null ||
                  a.structures ||
                  a.blueprint ||
                  a.subdivision != null)
              )
                throw refuse(
                  'a seeded run takes its mandate and its blueprint OFF THE PLAN — drop scheme/groups/returns/numbering/structures/blueprint/subdivision, or drop the seed to revise a pasted song'
                );
              // A pasted song has no plan for these to shape; they used to be
              // accepted, stored as the run's declarations and never read.
              const planOnly = PLAN_ONLY_FIELDS.filter((k) => sent.has(k));
              if (!seeded && planOnly.length)
                throw refuse(
                  `${planOnly.join(', ')} ${planOnly.length === 1 ? 'is a plan declaration and applies' : 'are plan declarations and apply'} only to a seeded run. A pasted song's run is declared by its mandate — scheme or groups, with returns, relation, structures and blueprint as lyric_check took them. Drop ${planOnly.length === 1 ? 'it' : 'them'}, or revise a planned song with its seed.`
                );
              if (
                !seeded &&
                ((hasScheme && hasGroups) || (!hasScheme && !hasGroups && !pasted.returns))
              )
                throw refuse(
                  "without a seed, declare one of 'scheme' or 'groups', or a returns-only mandate — a pasted song's mandate is a declaration, not a default"
                );
              if (!seeded && hasScheme && !SCHEME_RE.test(pasted.scheme))
                throw refuse('scheme must be letters only, one per line (X = free line)');
              if (!seeded && hasGroups && !MANDATE_RE.test(pasted.groups))
                throw refuse(
                  "groups must be line numbers like '<line>,<line>;<line>,<line>', optionally naming a place"
                );
              if (!seeded && pasted.returns && !RETURNS_RE.test(pasted.returns))
                throw refuse(
                  "returns must be members like '<line>,<line>;<line>,<line>' or '<line>.head,<line>.head'"
                );
              if (!seeded && pasted.structures && !STRUCTURES_RE.test(pasted.structures))
                throw refuse("structures must be 'LABEL:name' pairs, comma-separated");
              // The reverse used to be dropped without a word: the field was
              // only sent inside the blueprint branch (#871, Andrej's review).
              if (a.subdivision != null && a.blueprint == null)
                throw refuse(
                  '`subdivision` needs `blueprint` — send `blueprint` too, or drop `subdivision`; without a blueprint nothing reads it'
                );
              if (a.blueprint != null && a.subdivision == null)
                throw refuse(
                  '`blueprint` needs `subdivision` — the slot questions refuse rather than assume a grid'
                );
              const writer = a.writer || 'interview';
              // Belt and braces: outside surfaces publish neither field, but a
              // carried record could still name them.
              if (!server.kitchen && (writer === 'kitchen' || checkpoint)) throw kitchenChatOnly();
              if (checkpoint && writer !== 'kitchen')
                throw refuse('`checkpoint` resumes writer kitchen; interview resumes with state');
              if (
                writer === 'kitchen' &&
                (a.state != null || a.answer != null || a.answers != null)
              )
                throw refuse(
                  "writer 'kitchen' takes no `state`, `answer` or `answers` — the server's own writer answers every question; send the draft (or rewrite a parked one with `draft_text`)"
                );
              if (writer === 'kitchen' && !process.env.GEMINI_API_KEY)
                throw refuse(
                  "writer 'kitchen' needs the service's GEMINI_API_KEY and it is unset here — use writer 'interview' and answer the questions yourself"
                );
              const proposeSpec = writer === 'kitchen' ? KITCHEN_PROPOSE : `defer:${statePath}`;
              let args;
              if (seeded) {
                args = [
                  ...globalsFor(a),
                  NO_INSTANCE_EVIDENCE,
                  'finish',
                  draftPath,
                  ...(await seededPlanArgs(a)),
                  `--propose=${proposeSpec}`,
                ];
              } else {
                args = [
                  ...globalsFor(a),
                  NO_INSTANCE_EVIDENCE,
                  ...(selected ? ['--catalog-selection=' + JSON.stringify(selected.selector)] : []),
                  'revise',
                  draftPath,
                ];
                if (hasScheme) args.push(pasted.scheme);
                if (hasGroups) args.push(`--groups=${pasted.groups}`);
                if (pasted.returns) args.push(`--returns=${pasted.returns}`);
                if (pasted.relation) args.push(`--relation=${pasted.relation}`);
                if (a.group_types?.length) args.push(groupTypesArg(a.group_types));
                if (a.structures) args.push(`--structures=${a.structures}`);
                if (a.blueprint != null) {
                  const bpPath = path.join(dir, 'blueprint.json');
                  try {
                    JSON.parse(a.blueprint);
                  } catch {
                    throw refuse('`blueprint` is not JSON text');
                  }
                  await writeFile(bpPath, a.blueprint, 'utf8');
                  args.push(`--blueprint=${bpPath}`, '--subdivision', String(a.subdivision));
                }
                args.push(`--propose=${proposeSpec}`);
              }
              // THE CONNECTOR'S BUDGET (M-236): one attempt per line, ONE group
              // rewrite per stuck line (backtrack width 1 — on since M-247, off
              // under M-236), eight rounds. The re-ask inside a round is where a
              // model-driven run spent most of its hops (round 21: 103 answers for
              // four rounds); under one attempt a rejected line is re-briefed
              // fresh next round with its rejection quoted, the batch door asks
              // the round's independent lines together, and the rounds are cheap
              // enough to have more of. Tier 2's backtrack WAS off on this path
              // for the same reason — with one attempt every rejection would open
              // a group rewrite at once — and is on at width 1 since M-247: a
              // line whose every single-word answer the ban refuses (M-246) has
              // no tier-1 move at all, and the one group question a width of 1
              // opens is the budget's own shape. A model that declares its own values
              // keeps them; the carried declarations (M-229) hold whichever
              // applied for the run's whole life, so the budget never moves
              // mid-run.
              const budget = {
                max_rounds: a.max_rounds,
                attempts:
                  a.attempts ?? (writer === 'kitchen' ? KITCHEN_ATTEMPTS : CONNECTOR_ATTEMPTS),
                backtrack: a.backtrack ?? CONNECTOR_BACKTRACK,
              };
              Object.assign(a, budget, { writer });
              if (
                Buffer.byteLength(JSON.stringify(declarationsOf(a)), 'utf8') >
                CONNECTOR_DECLARATION_BYTES
              )
                throw refuse(
                  `DECLARATION_CAPACITY: writer declarations exceed ${CONNECTOR_DECLARATION_BYTES} UTF-8 bytes. Measurement tools still accept their documented payload limits; no writer was started.`
                );
              const encodeInterview = (state) =>
                encodeInterviewWire({
                  ...state,
                  input_draft: a.draft,
                  connector_declarations: declarationsOf(a),
                  connector_semantic_identity: continuationSemanticIdentity(),
                  connector_run_ref: runRef(runId),
                });
              if (budget.max_rounds !== undefined) args.push(`--max-rounds=${budget.max_rounds}`);
              args.push(`--attempts=${budget.attempts}`);
              args.push(`--backtrack=${budget.backtrack}`);
              // The ledger's word, last before any work (the more specific
              // refusals above keep their own wording): a continuation the run
              // already moved past, or one the ledger cannot check.
              if (continuing && !RUNS.ledgerHealthy) throw refuse(LEDGER_UNAVAILABLE_REFUSAL);
              if (continuing && RUNS.used(inputWires)) throw refuse(USED_WIRE_REFUSAL);
              // THE PLAN THIS RUN STANDS ON (the owner's ruling of 29 Nov 2026).
              // `finish` builds the seed's plan again, so a planner deployed
              // since lyric_plan ran hands this run another plan than the one
              // the draft was written and graded to, and nothing said so. A
              // state or checkpoint names the engine it was made under
              // (assertContinuationSemantics); a call that carries neither
              // has only the plan itself to go by. It is built here as
              // lyric_grade builds it, and its hash goes on the verdict. A
              // host that keeps the plan's receipt sends the hash it recorded
              // (EXPECTED_PLAN_META): another plan is refused here, before the
              // loop or a writer runs.
              // A PLAN STEP THAT GIVES NO PLAN. A host that named its plan
              // asked for this check, so the call stops here either way. The
              // planner refuses these settings: the plan the host holds is
              // not one they give, said under the same code with the
              // planner's first line, so the host is sent to lyric_plan and
              // not back to the same revise. Only the planner's own record
              // (`plan_refusal`) says so: the engine also ends at 2 when a
              // word file it needs is not staged, which is no refusal of the
              // settings. The step ended any other way: its own verdict is
              // returned, as lyric_grade returns it, and no run goes ahead on
              // a plan nobody compared. A call that named no plan is left to
              // `finish` as before, which refuses in the planner's words.
              if (seeded && a.state == null && a.checkpoint == null) {
                const planPath = path.join(dir, 'plan.json');
                const built = await runVerb([
                  'plan',
                  ...(await seededPlanArgs(a)),
                  `--out=${planPath}`,
                ]);
                const expected = requestContext().expectedPlanSha256;
                const named = typeof expected === 'string';
                if (built.code === 0) {
                  const plan = JSON.parse(await readFile(planPath, 'utf8'));
                  planSha256 = planSha256Of(plan);
                  if (named && expected !== planSha256) {
                    requestContext().recordRebuild?.(plan, planSha256);
                    throw refuse(planChangedRefusal(a.seed));
                  }
                } else if (named) {
                  const stopped = verdictOf(built);
                  if (!stopped.plan_refusal) {
                    if (built.code === 1)
                      stopped.meaning +=
                        ' The plan step failed before revision began. Once planning is available, retry lyric_revise with the same arguments and plan hash.';
                    return stopped;
                  }
                  const reason = String(stopped.refusal ?? '')
                    .split('\n')[0]
                    .trim();
                  throw refuse(planRefusedRefusal(a.seed, reason));
                }
              }
              // BRIEF PROVENANCE (Refs #665), last before any work. A store
              // that cannot be read refuses every run. Then the lines this run
              // starts from are checked against what live runs flagged without
              // asking and what their loops replaced. A wire this server
              // returned continues its own run: its draft is pinned to that
              // wire, so it is compared on the lines the wire holds. Any other
              // wire is also judged on the lines it carries.
              if (!BRIEFS.healthy && !BRIEFS.recover()) throw refuse(BRIEF_LEDGER_UNAVAILABLE);
              const briefWires = inputWires.filter((w) => typeof w === 'string');
              const briefKeys = briefWires.map(wireKey);
              const briefJournals = briefWires
                .map((w) => {
                  try {
                    return decodeState(w);
                  } catch {
                    return null;
                  }
                })
                .filter((j) => j && typeof j === 'object');
              const briefMinted = briefKeys.length > 0 && briefKeys.every((k) => BRIEFS.minted(k));
              // The harness acts on a wire's accepted lines, not on the draft
              // (which a wire pins to its own input), so those are checked.
              // A saved position's draft is where its pass began, older than
              // those lines, and the cursor seal already guards it.
              const briefLines = briefJournals
                .flatMap((j) => [curOf(j), j.accepted_lines, j.final_draft])
                .filter(Array.isArray);
              const briefBase = briefLines[0] || a.draft;
              // Every incoming wire goes to the check: one this server did not
              // return, for a song a live run knows, is refused outright, so a
              // forged journal's records never brief a line.
              const briefCheck = BRIEFS.check({
                runId,
                lineSets: briefLines.length ? briefLines : [a.draft],
                wires: briefKeys,
              });
              if (!briefCheck.ok) throw refuse(briefRefusal(briefCheck, { sentDraft }));
              const briefPaid = writer === 'kitchen';
              // The lines protected at the start of the call go to its first
              // capture only: the entry that capture writes holds them from
              // then on, and a later capture that knows the flags replaces
              // them, so a line whose flag cleared during the call is not
              // protected again from the older set. Replaced lines are kept
              // on every capture.
              let briefInherited = briefCheck.inherited;
              const briefInherit = () => {
                const out = briefInherited;
                briefInherited = { prot: [], undo: briefCheck.inherited.undo };
                return out;
              };
              const briefAt = (status, journal, cur, extra = {}) =>
                Array.isArray(cur)
                  ? briefCapture({
                      runId,
                      paid: briefPaid,
                      status,
                      cur,
                      input: briefBase,
                      // The pass's flags are as the loop last briefed it; a
                      // record that publishes none leaves them unknown (null),
                      // never empty. A line the loop replaced in this pass is
                      // held by the undo rule only.
                      flagged: Array.isArray(journal?.pass_flagged_lines)
                        ? lineNos(journal.pass_flagged_lines).filter(
                            (n) => !fixedLines(journal, cur, briefBase).has(n)
                          )
                        : null,
                      briefed: briefedOf(journal, cur, fixedLines(journal, cur, briefBase)),
                      supersedes: briefCheck.supersedes,
                      inherited: briefInherit(),
                      ...extra,
                    })
                  : null;
              // Progress, for a call that is killed before it returns: saved
              // at once for the call's first record, then at most once a
              // second, and only once a resumed run has replayed up to where
              // its wire left it. It records the flags and the replaced lines,
              // not a wire: the stored record names its run
              // (`connector_run_ref`), and the wire a resume builds from it is
              // recorded for that run when the server builds it
              // (vouchResumeWire).
              let briefCaught = !briefMinted;
              let briefFirst = true;
              const briefProgress = (record) => {
                try {
                  const cur = curOf(record);
                  if (!Array.isArray(cur)) return;
                  if (!briefCaught && JSON.stringify(cur) !== JSON.stringify(briefBase)) return;
                  briefCaught = true;
                  // A saved time ahead of the clock is not a recent save.
                  const since = BRIEFS.now() - briefProgressSavedAt;
                  const persist = briefFirst || since >= 1000 || since < 0;
                  briefFirst = false;
                  if (persist) briefProgressSavedAt = BRIEFS.now();
                  briefAt('progress', record, cur, { persist });
                } catch (err) {
                  console.error(`[briefs] progress not recorded (${err.message})`);
                }
              };
              const execution = requestContext();
              const r = await runVerb(args, {
                checkpointPath,
                context: {
                  ...execution,
                  onCheckpoint: (record) => {
                    briefProgress(record);
                    // The record names its run as every interview state does.
                    return execution.onCheckpoint?.({
                      ...record,
                      connector_declarations: declarationsOf(a),
                      connector_semantic_identity: continuationSemanticIdentity(),
                      connector_run_ref: runRef(runId),
                    });
                  },
                },
              });
              const revisionVerdict = () => {
                const verdict = verdictOf(r);
                if (selected)
                  verdict.catalog_form = {
                    ...selected,
                    measurement: verdict.coverage?.catalog_form,
                  };
                return verdict;
              };
              // Bind the native replay receipt to both the exact file bytes it
              // consumed and the original signed connector wire supplied here.
              if (checkpointInput) {
                r.checkpoint_input_sha256 = sha256(checkpointInput);
                r.checkpoint_wire_sha256 = sha256(checkpointWire);
              }
              const currentCheckpoint =
                r.checkpoint && Array.isArray(r.checkpoint.accepted_lines)
                  ? {
                      ...r.checkpoint,
                      connector_declarations: declarationsOf(a),
                      connector_semantic_identity: continuationSemanticIdentity(),
                    }
                  : null;
              const uncertainProposal = Boolean(
                currentCheckpoint &&
                (r.uncertain_proposal ||
                  (r.accounting_unknown && currentCheckpoint.status === 'proposing'))
              );
              if (uncertainProposal) currentCheckpoint.uncertain_proposal = true;
              const exactDraft =
                r.lyric_result?.final_draft ||
                currentCheckpoint?.final_draft ||
                currentCheckpoint?.accepted_lines ||
                null;
              if (r.lyric_result?.status === 'journal_capacity') {
                const oversizedProposal = r.lyric_result.code === 'PROVIDER_PROPOSAL_TOO_LARGE';
                const result = {
                  ...revisionVerdict(),
                  status: 'journal_capacity',
                  writer,
                  certified: false,
                  resumable: false,
                  new_run_required: true,
                  final_draft: exactDraft,
                  replay_draft: a.draft,
                  meaning:
                    (oversizedProposal
                      ? 'The provider returned a proposal outside the declared response capacity; that proposal was not accepted and its call may have incurred a charge. '
                      : 'The journal reached its declared capacity; no further writer request was started. ') +
                    'All accepted lyrics and the recorded proposal history are preserved below. Keep this recovery artifact and final_draft. This run cannot resume; an identical restart may hit the same limit. Reduce the requested scope explicitly before independent new_run work.',
                };
                if (currentCheckpoint)
                  if (writer === 'interview') result.state = encodeInterview(currentCheckpoint);
                  else result.checkpoint = encodeState(currentCheckpoint);
                let capacityState = writer === 'interview' ? currentCheckpoint : null;
                try {
                  capacityState = JSON.parse(await readFile(statePath, 'utf8'));
                  result.state = encodeInterview(capacityState);
                } catch (error) {
                  if (error.code !== 'ENOENT') throw error;
                }
                // Every verdict this call wrote is published, on every branch
                // that returns a state (LOOP_REDESIGN.md §2.8 D).
                if (writer === 'interview' && capacityState)
                  result.folded = foldedOf(a.state, capacityState);
                const saved = RUNS.put(
                  runKey,
                  {
                    status: 'journal_capacity',
                    draft: exactDraft,
                    replay_draft: a.draft,
                    state: result.state,
                    checkpoint: result.checkpoint,
                    decl: declarationsOf(a),
                    reader_scheme:
                      r.lyric_result?.reader_scheme ??
                      (a.state ? recordedNumberingScheme(JSON.parse(a.state)) : undefined),
                    run_id: runId,
                  },
                  inputWires,
                  { paid: writer === 'kitchen' }
                );
                result.run_id = saved.run_id;
                result.run_revision = saved.revision;
                const capacityJournal = capacityState || currentCheckpoint;
                await briefAt(
                  'journal_capacity',
                  capacityJournal,
                  exactDraft || curOf(capacityJournal),
                  { wire: briefWireKey(result.state || result.checkpoint) }
                );
                return result;
              }
              if (r.code === 4) {
                // Suspended: the verb wrote the state (question folded in) and
                // printed the brief. NO RENDER EXISTS in this output — the verb's
                // render call sits after the loop's return — so this branch has
                // nothing to leak even if it tried.
                const st = JSON.parse(await readFile(statePath, 'utf8'));
                const suspendedVerdict = revisionVerdict();
                const stateWire = encodeInterview(st);
                const onRecord = st.answered.propose.length + st.answered.propose_group.length;
                const askedNow = askedOf(st.pending);
                const batchNote =
                  askedNow &&
                  askedNow.kind === 'propose_batch' &&
                  Array.isArray(askedNow.lines) &&
                  askedNow.lines.length
                    ? ` BATCH: answer ${askedNow.lines.map((n) => `L${n}`).join(', ')} with \`answers\` — one {line, text} per asked line, every one required, nothing else.`
                    : '';
                // The bracketed stamp keeps its shape (readers pin on it); the
                // batch note follows it on the same line (M-236).
                const head = `[AWAITING PROPOSAL — ${a.seed != null ? `seed ${a.seed}` : 'declared mandate'} — ${onRecord} answer(s) on record — NO SONG YET]${batchNote}`;
                // M-237: the tool remembers the run; the client may omit `state`
                // and `draft` on the next call.
                const runNow = runKey
                  ? RUNS.put(
                      runKey,
                      {
                        seed: typeof a.seed === 'number' ? a.seed : null,
                        status: 'suspended',
                        state: stateWire,
                        draft: a.draft,
                        replay_draft: a.draft,
                        decl: declarationsOf(a),
                        reader_scheme:
                          r.lyric_result?.reader_scheme ??
                          (a.state ? recordedNumberingScheme(JSON.parse(a.state)) : undefined),
                        answers: onRecord,
                        run_id: runId,
                      },
                      inputWires,
                      { paid: writer === 'kitchen' }
                    )
                  : null;
                await briefAt('suspended', st, curOf(st) || a.draft, {
                  wire: briefWireKey(stateWire),
                });
                const answerField =
                  askedNow && askedNow.kind === 'propose_batch'
                    ? '`answers` (one {line, text} per asked line)'
                    : '`answer`';
                const continueNote = runNow
                  ? `\n\nCONTINUE: call lyric_revise with \`run_id\`, \`run_revision\` ${runNow.revision} and ${answerField} — the state and the draft are carried for you (run ${runNow.run_id}); \`state\` passed back verbatim with ${answerField} also works.`
                  : `\n\nCONTINUE: call lyric_revise with \`state\` passed back verbatim and ${answerField}.`;
                return {
                  content: [
                    {
                      type: 'text',
                      text: `${head}\n\n${(st.pending && st.pending.prompt) || r.stdout}${continueNote}`,
                    },
                    {
                      type: 'text',
                      text: JSON.stringify({
                        exit_code: 4,
                        status: 'awaiting_proposal',
                        writer,
                        ...verificationEvidenceOf(r),
                        ...resumeEvidenceOf(r),
                        kind: st.pending ? st.pending.kind : null,
                        answers_on_record: onRecord,
                        // M-235: the question this call left open, the question its
                        // `answer` folded and what verify made of that answer.
                        asked: askedNow,
                        folded: foldedOf(a.state, st, budget.attempts),
                        run_id: runNow ? runNow.run_id : null,
                        run_revision: runNow?.revision ?? null,
                        run_state_carried: carried.state,
                        run_draft_carried: carried.draft,
                        run_decl_carried: carried.decl,
                        answer_sent: typeof a.answer === 'string' ? a.answer.slice(0, 300) : null,
                        draft_fp: draftFp(a.draft),
                        // THE SUSPENDED VERDICT IS THE COMMON ROW OF A REAL RUN — 32
                        // of round 11's 33 rows — and it was built here by hand,
                        // without the path and time `verdictOf` stamps (M-216), so
                        // the one row that could have said warm or cold never did
                        // (M-219's second finding, the third spelling of it).
                        path: typeof r.path === 'string' ? r.path : null,
                        ms: typeof r.ms === 'number' ? r.ms : null,
                        ...Object.fromEntries(
                          [
                            'memo_state',
                            'memo_hit',
                            'memo_asked',
                            'stale_answers',
                            'plan_lines',
                            'cursor_stripped',
                            'lexicon',
                            'pronunciations',
                            'numbered_mandate',
                            'numbering_notices',
                          ]
                            .filter((key) => suspendedVerdict[key] !== undefined)
                            .map((key) => [key, suspendedVerdict[key]])
                        ),
                        certified: false,
                        state: stateWire,
                        replay_draft: a.draft,
                        final_draft: exactDraft || st.accepted_lines || null,
                      }),
                    },
                  ],
                };
              }
              if (
                r.code === 0 ||
                r.code === 3 ||
                r.lyric_result?.status === 'finished' ||
                currentCheckpoint?.status === 'finished'
              ) {
                const verdict = revisionVerdict();
                verdict.status = loopStatusOf(r.code, verdict);
                verdict.writer = writer;

                verdict.final_draft = exactDraft;
                verdict.replay_draft = a.draft;
                if (currentCheckpoint)
                  if (writer === 'interview') verdict.state = encodeInterview(currentCheckpoint);
                  else verdict.checkpoint = encodeState(currentCheckpoint);
                if (verdict.certified === false && r.code === 2) verdict.status = 'uncertified';
                // M-235: the last answer's verdict and the draft this stop was
                // reached on ride with the stop row, so a cycle is readable from
                // the rows alone.
                verdict.draft_fp = exactDraft ? draftFp(exactDraft) : null;
                verdict.replay_draft_fp = draftFp(a.draft);
                // M-237: exit 3 PARKS the record (no state — no question pending);
                // exit 0 forgets it.
                verdict.run_state_carried = carried.state;
                verdict.run_draft_carried = carried.draft;
                verdict.run_decl_carried = carried.decl;
                if (runKey && r.code !== 0 && exactDraft) {
                  const parkedRec = RUNS.put(
                    runKey,
                    {
                      seed: typeof a.seed === 'number' ? a.seed : null,
                      status: r.code === 2 ? 'uncertified' : 'parked',
                      exit_code: r.code,
                      refused_obligations: verdict.coverage?.refused_obligations || [],
                      draft: exactDraft,
                      replay_draft: a.draft,
                      decl: declarationsOf(a),
                      reader_scheme:
                        r.lyric_result?.reader_scheme ??
                        (a.state ? recordedNumberingScheme(JSON.parse(a.state)) : undefined),
                      stop: verdict.loop_stop_reason ?? null,
                      open: Array.isArray(verdict.loop_unresolved_lines)
                        ? verdict.loop_unresolved_lines
                        : [],
                      whole: Array.isArray(verdict.loop_whole_flag_codes)
                        ? verdict.loop_whole_flag_codes
                        : [],
                      standing: Array.isArray(verdict.standing)
                        ? verdict.standing.slice(0, 24)
                        : [],
                      run_id: runId,
                    },
                    inputWires,
                    { paid: writer === 'kitchen' }
                  );
                  verdict.run_id = parkedRec.run_id;
                  verdict.run_revision = parkedRec.revision;
                } else if (runKey && r.code === 0) {
                  RUNS.finish(runRec || ledgerMark ? runId : null, inputWires, {
                    paid: writer === 'kitchen',
                  });
                  verdict.run_id = runRec?.run_id ?? null;
                  verdict.run_revision = runRec?.revision ?? null;
                }
                verdict.song_at_stop = exactDraft ? exactDraft.join('\n') : null;
                try {
                  const st = JSON.parse(await readFile(statePath, 'utf8'));
                  verdict.answers_on_record =
                    st.answered.propose.length + st.answered.propose_group.length;
                  verdict.folded = foldedOf(a.state, st, budget.attempts);
                  // A finished deferred run is a RECORDED run: hand the record
                  // back so the song's provenance travels with the conversation.
                  verdict.state = encodeInterview(st);
                } catch (error) {
                  if (error.code !== 'ENOENT') throw error;
                  /* Kitchen has no deferred state file; its checkpoint carries the journal. */
                }
                // A certified song is forgotten. A stop leaves its open lines,
                // their rhyme groups and their returns briefed (the note says
                // to rewrite them); a flagged line outside them stays as it is.
                if (r.code === 0 && verdict.certified !== false)
                  BRIEFS.forget({ runId, supersedes: briefCheck.supersedes });
                else if (Array.isArray(exactDraft)) {
                  // A planned song's groups and returns are the plan's (a
                  // seeded run may not declare them), as the website chat's
                  // parked note reads them.
                  let plan = null;
                  if (seeded) {
                    const planPath = path.join(dir, 'brief-plan.json');
                    const p = await runVerb([
                      'plan',
                      ...(await seededPlanArgs(a)),
                      `--out=${planPath}`,
                    ]);
                    if (p.code === 0)
                      try {
                        plan = JSON.parse(await readFile(planPath, 'utf8'));
                      } catch {
                        plan = null;
                      }
                  }
                  const changeable = parkedChangeable({
                    open: verdict.loop_unresolved_lines,
                    whole: verdict.loop_whole_flag_codes,
                    groups: declaredGroups(a, plan?.groups),
                    returns: declaredReturns(a, plan?.returns),
                    draft: exactDraft,
                  });
                  const stopFlags =
                    r.lyric_result?.flagged_lines ?? currentCheckpoint?.complete?.flagged_lines;
                  await briefCapture({
                    runId,
                    paid: briefPaid,
                    status: r.code === 2 ? 'uncertified' : 'parked',
                    cur: exactDraft,
                    input: briefBase,
                    // The lines that carry a flag at the stop; a result that
                    // publishes none leaves them unknown, never empty.
                    flagged: Array.isArray(stopFlags) ? lineNos(stopFlags) : null,
                    briefed: changeable || [],
                    whole: changeable === null,
                    wire: briefWireKey(verdict.state || verdict.checkpoint),
                    supersedes: briefCheck.supersedes,
                    inherited: briefInherit(),
                  });
                }
                const render =
                  typeof r.lyric_result?.presentation_text === 'string'
                    ? r.lyric_result.presentation_text
                    : null;
                if (render) {
                  // M-232: the standing findings ride with the render, so a
                  // parked song names what each open line still carries.
                  const standingText =
                    Array.isArray(verdict.standing) && verdict.standing.length
                      ? '\n\nSTANDING AT THE STOP — what the open lines and the whole draft still carry:\n' +
                        verdict.standing.map((x) => `  ${x}`).join('\n')
                      : '';
                  // Exit 2 outranks 3 in the harness, so an uncertified stop can
                  // still have lines open: it is parked too, and gets the same
                  // next step. An exit 2 with nothing open is uncertified only.
                  const linesOpen =
                    (typeof verdict.loop_unresolved === 'number' && verdict.loop_unresolved > 0) ||
                    (Array.isArray(verdict.loop_whole_flag_codes) &&
                      verdict.loop_whole_flag_codes.length > 0);
                  const rewriteNote = `\n\nCONTINUE: no question is pending. Rewrite the open line(s) and call lyric_revise with \`run_id\`, \`run_revision\`${verdict.run_revision != null ? ` ${verdict.run_revision}` : ''} and \`draft_text\` (the full song as ONE newline-separated string) — no \`answer\`, no \`state\`${verdict.run_id ? ` (run ${verdict.run_id}; \`new_run: true\` starts independently)` : ''}. A line the loop replaced keeps its new text: a draft that puts the old text back is refused (BRIEF_REQUIRED).`;
                  // AN UNCERTIFIED STOP IS NOT CONTINUED: its run record is
                  // saved `uncertified`, and the run ledger refuses every call
                  // on it (run_store.js). This stop printed the parked run's
                  // note all the same, naming a call that was then refused.
                  // Its way on is the one the ledger's refusal names: the
                  // rewritten draft is graded and starts a new run.
                  const regradeNote = `\n\nCONTINUE: no question is pending, and this run ends here. Rewrite the open line(s), grade the complete rewritten draft with ${a.seed != null ? 'lyric_grade' : 'lyric_check'}, then call lyric_revise with that exact draft and \`new_run: true\`. A line the loop replaced keeps its new text: a draft that puts the old text back is refused (BRIEF_REQUIRED).`;
                  const parkNote =
                    r.code === 3
                      ? rewriteNote
                      : r.code === 2 && linesOpen
                        ? '\n\nNOT FINISHED: this stop left lines open and its coverage uncertified.' +
                          regradeNote +
                          // A refused declaration stands beside the open
                          // lines and no rewrite of them reaches it (#676).
                          (declarationAdvice(verdict)
                            ? '\n\n' + declarationAdvice(verdict, { also: true })
                            : '')
                        : r.code === 2
                          ? // The next step is read off what was refused (#676):
                            // a declaration is not cleared by a pronunciation.
                            '\n\nNOT CERTIFIED: no line is open, but coverage is incomplete (see `coverage`). ' +
                            (a.seed != null
                              ? uncertifiedAdvice(verdict)
                              : unjudgedNext(
                                  verdict,
                                  'In a session read coverage with get_operation detail "coverage". Check the corrected draft and declarations with lyric_check, then follow that check\'s `outcome`: finished when clean, the named call when a flag stands.' +
                                    (refusedByRemedy(verdict).reading
                                      ? ' In a session, get_operation detail "pronunciations" lists reading options.'
                                      : '')
                                ))
                          : '';
                  return {
                    content: [
                      { type: 'text', text: render + standingText + parkNote },
                      { type: 'text', text: JSON.stringify(verdict) },
                    ],
                  };
                }
                return verdict;
              }
              const other = revisionVerdict();
              other.writer = writer;

              if (currentCheckpoint) {
                const resumable =
                  r.code !== 2 ||
                  currentCheckpoint.proposals?.length > 0 ||
                  ['proposing', 'proposal_completed', 'accepted'].includes(
                    currentCheckpoint.status
                  );
                other.status = uncertainProposal
                  ? 'uncertain_proposal'
                  : resumable
                    ? 'interrupted'
                    : 'refused';
                if (uncertainProposal) other.uncertain_proposal = true;
                // THE NO-PROGRESS COUNT (§2.8 E). Compared only on a safe-point
                // stop and a killed call; it rides in the sealed state.
                if (writer === 'interview') {
                  delete currentCheckpoint.stalls;
                  if (r.code === 5 || r.timed_out || r.cancelled) {
                    const stalls = stallsOf(a.state, currentCheckpoint);
                    if (stalls > 0) currentCheckpoint.stalls = stalls;
                    if (stalls >= NO_PROGRESS_AT) other.no_progress_calls = stalls;
                  }
                }
                if (writer === 'interview') other.state = encodeInterview(currentCheckpoint);
                else other.checkpoint = encodeState(currentCheckpoint);
                // A call that ends without a question (a kill, or a safe-point
                // stop) still publishes the verdicts it wrote, and every answer
                // it did not reach as pending (LOOP_REDESIGN.md §2.8 D).
                if (writer === 'interview') other.folded = foldedOf(a.state, currentCheckpoint);
                other.final_draft = exactDraft;
                other.replay_draft = a.draft;
                await briefAt(
                  'interrupted',
                  currentCheckpoint,
                  exactDraft || curOf(currentCheckpoint),
                  { wire: briefWireKey(other.state || other.checkpoint) }
                );
                if (resumable) {
                  const saved = RUNS.put(
                    runKey,
                    {
                      seed: a.seed ?? null,
                      status: other.status,
                      checkpoint: other.checkpoint,
                      state: other.state,
                      draft: exactDraft,
                      replay_draft: a.draft,
                      decl: declarationsOf(a),
                      reader_scheme:
                        r.lyric_result?.reader_scheme ??
                        (a.state ? recordedNumberingScheme(JSON.parse(a.state)) : undefined),
                      run_id: runId,
                    },
                    inputWires,
                    { paid: writer === 'kitchen' }
                  );
                  other.run_id = saved.run_id;
                  other.run_revision = saved.revision;
                  if (other.no_progress_calls)
                    other.meaning += noProgressNote(other.no_progress_calls, currentCheckpoint);
                  other.meaning += uncertainProposal
                    ? ' The provider request may have completed but no answer was recorded. Automatic continuation is stopped. final_draft preserves accepted edits; replay_draft and checkpoint preserve the evidence. Existing new_run can start independent work from final_draft, with a possible additional provider charge.'
                    : ` Resume explicitly with run_id or ${writer === 'interview' ? 'state' : 'checkpoint'} under the same declarations; completed proposals are in that journal.`;
                }
              }
              return other;
            }).then((out) => withPlanSha(out, planSha256))
          );
    }
  );

  tool(
    server,
    'lyric_sweep',
    {
      title: 'Find seeds whose shape matches what you want',
      annotations: { idempotentHint: false },
      description:
        `Under the same declarations (${SWEEP_COORDINATES.join(', ')}) a plan is a function of its seed, so choosing a ` +
        'seed is choosing a shape — and guessing one is how a writer ends up accepting whatever the first seed drew. ' +
        'Declare what you want (predicates over coordinates the plan already discloses) and this plans a WINDOW of ' +
        "consecutive seeds and returns the ones that hold. `want` is a FILTER over each seed's plan as drawn without " +
        "it; lyric_plan's `wants` is a different thing — it conditions the draw. IT DOES NOT RANK: the accepted seeds " +
        'come back in seed order and carry no score, because a floor enforces and does not order the region it ' +
        'already passed, and an argmax over a swept parameter is biased toward whichever end has more freedom. Plan ' +
        `any seed in \`accepted_shown\` with the same ${joinedNames(SWEEP_COORDINATES)}; ` +
        "a creation session requires them and this `want` list as lyric_plan's `wants`. " +
        'Name a form with catalog_form, or omit catalog_form and form to select an executable setting from the catalog automatically. In either case the sweep keeps what the person gave, derives fixed choices and draws the rest by seed, including variants and repeat counts. ' +
        "In a new-song session, a sweep that carries fields the person gave can stop sending some of them after a refusal or after its windows find no seed; the receipt's `released_fields` lists those, and the receipt's outcome names the next call; follow it over this result's own outcome and NEXT sentence. " +
        'A new-song session refuses `form` (CREATION_FORM); it remains for raw, low-level callers and songs planned before. FOUR COUNTS, NEVER ' +
        'SUMMED: swept, planned, planner_refused and accepted_count (accepted_shown lists the accepted seeds) — ' +
        'planner_refused is the planner turning a request down (an unbuildable roster, an unattainable length) and ' +
        'is NOT a predicate rejecting a shape, so with `planned 0` the predicates never ran; sweep_outcome names ' +
        'the case, planner_refusals gives each reason and whether it is about the request (another window ' +
        "refuses the same way) or that seed's own draw (another seed may plan), and held_by counts, per " +
        'predicate, the planned seeds it held for on its own. Each window is bounded. The window size can affect which catalog setting and seed are accepted. ' +
        EXECUTION_CONTRACT,
      inputSchema: LYRIC_TOOL_SCHEMAS.lyric_sweep,
    },
    async (a) => {
      const original = requestContext().sweepCheck?.original ?? a;
      const automatic = isAutomaticForm(a);
      if (automatic && (a.catalog_variant !== undefined || a.catalog_counts !== undefined)) {
        const reason = 'catalog_variant and catalog_counts require catalog_form.';
        const { refused, alternatives } = await catalogCorrection(a, reason);
        return refusedSweep(original, reason, refused, alternatives);
      }
      a = automaticSweepArgs(a);
      const from = a.seed_from;
      const n = a.count;
      const predicates = (a.want || [])
        .map((w, i) => ({ text: String(w).trim(), path: `want[${i}]` }))
        .filter((w) => w.text);
      const malformed = predicates
        .filter((w) => !WANT_RE.test(w.text))
        .map(({ text: w, path }) => ({
          path,
          reason:
            `'${w}' is not a predicate — write NAME<=N, NAME>=N or NAME=VALUE ` +
            "(the names are listed in this tool's `want` description, and an " +
            'undeclared one refuses by name with the whole table)',
        }));
      if (malformed.length) return refusedSweep(original, malformed[0].reason, malformed);
      const wants = predicates.map((w) => w.text);
      // HI IS EXCLUSIVE in the harness (`range(lo, hi)`), so composing the
      // range HERE from a count rather than asking the caller for an endpoint
      // removes the off-by-one from the caller entirely — and makes the
      // CLI's lenient spellings (`5--10`, `1-2-3`, a negative LO) unreachable
      // by construction rather than by validation.
      const args = ['plan', `--sweep=${from}-${from + n}`];
      if (wants.length) args.push(`--want=${wants.join(';')}`);
      if (a.catalog_form === undefined && a.form) args.push(`--form=${a.form}`);
      if (a.lines != null) args.push(`--lines=${a.lines}`);
      if (a.relation) args.push(`--relation=${a.relation}`);
      declarationArgs(args, a);
      // Raw engine: a value and a draw for one field refuse; nothing is
      // required when the form and seed can supply it.
      let setting;
      try {
        setting = automatic ? {} : await creationSetting(a, true);
      } catch (error) {
        if (!error.isRefusal) throw error;
        const reason = error.message;
        const details =
          a.form !== undefined && a.catalog_form !== undefined
            ? { refused: ['form', 'catalog_form'].map((path) => ({ path, reason })) }
            : await catalogCorrection(a, reason);
        if (!details) throw error;
        return refusedSweep(original, reason, details.refused, details.alternatives);
      }
      const conflict = statementConflict(statementsOf(a).conflict, 'STATEMENT_CONFLICT');
      if (conflict) return refusedSweep(original, conflict, []);
      const { contract, candidates: named } = setting;
      const sweepPass = automatic ? requestContext().sweepPass : null;
      let pass;
      let candidates = [];
      const r = await withTempDir(async (dir) => {
        const prepared = sweepPass ? sweepPass.settings(a, await automaticFormCandidates(a)) : null;
        const preparedCandidates = prepared?.candidates;
        if (preparedCandidates) {
          pass = sweepPass.prepare(
            a,
            preparedCandidates,
            prepared.cutAfter,
            prepared.induceNoHit,
            prepared.expireClock
          );
          if (!pass.run) return null;
        }
        const failure = await checkSweep(dir, original, a, args);
        if (contract) args.push(`--catalog-contract=${JSON.stringify(contract)}`);
        if (automatic || named) {
          candidates = preparedCandidates ?? named ?? (await automaticFormCandidates(a));
          if (automatic && !sweepPass)
            candidates = requestContext().suppliedSweepTestPanel?.(a, candidates) ?? candidates;
          if (!candidates.length)
            throw refuse('No setting in the automatic catalog draw fits the supplied length.');
          const file = path.join(dir, 'form-candidates.json');
          await writeFile(file, JSON.stringify(candidates), 'utf8');
          args.push(`--catalog-candidates=${file}`);
          if (!failure && pass) {
            const cursorFile = path.join(dir, 'private-sweep-interval.json');
            await writeFile(cursorFile, JSON.stringify(pass.native), 'utf8');
            args.push(`--sweep-b2=${cursorFile}`);
            // Tests only: the served WorkflowSessions (server_http.js:555–561)
            // has no fixture and neither arguments nor headers can add one.
            if (prepared.induceNoHit) args.push(`--want=lines>=${MAX_WRITE_LINES + 1}`);
          }
        }
        return failure ?? runVerb(args);
      });
      const settled = pass && sweepPass.finish(pass, r);
      if (settled?.result) return settled.result;
      const v = verdictOf(r);
      const selected = r.lyric_result?.sweep?.catalog_selection;
      if ((automatic || named) && selected && v.exit_code === 0) {
        v.catalog_selection = catalogSelection({ song_form: selected });
        Object.assign(a, v.catalog_selection);
        // A setting whose counts were DRAWN by the sweep's seed says which
        // vector and how (a variant with more than one count path).
        const countsDraw = countsDrawOf(candidates, selected);
        if (countsDraw) v.catalog_counts_draw = countsDraw;
      }
      if (!automatic && v.exit_code === 0) {
        const setting =
          contract ??
          named?.find(
            (c) => c.variant === selected?.variant && isDeepStrictEqual(c.counts, selected.counts)
          );
        if (setting?.sections.every((section) => Number.isInteger(section.lines)))
          v.catalog_fixed_lines = setting.sections.reduce((sum, section) => sum + section.lines, 0);
      }
      // The harness's NEXT line carries every flag the sweep planned under;
      // publishedReport keeps only its seed, so the line is rebuilt here from
      // this sweep's own declarations (#671, C2).
      const seed = typeof v.report === 'string' ? SWEEP_NEXT.exec(v.report) : null;
      if (seed)
        v.report = v.report.replace(
          SWEEP_NEXT,
          sweepNextLine(
            {
              ...Object.fromEntries(
                CATALOG_FIELDS.filter((key) => a[key] !== undefined).map((key) => [key, a[key]])
              ),
              form: a.form,
              lines: a.lines,
              functions: a.functions,
              relation: a.relation,
              melody: a.melody,
              want: wants,
            },
            Number(/seed (-?\d+)/.exec(seed[0])[1])
          )
        );
      const result = sweepVerdict(v, r, { from, n });
      const nativeSweep = r.lyric_result?.sweep;
      if (
        r.code === 2 &&
        r.lyric_result?.version === 1 &&
        r.lyric_result.exit === r.code &&
        nativeSweep?.version === 1 &&
        (SWEEP_COUNTS.every((key) => Number.isSafeInteger(nativeSweep[key])) ||
          (nativeSweep.outcome === 'arguments refused' &&
            SWEEP_COUNTS.every((key) => !Object.hasOwn(nativeSweep, key)) &&
            (nativeSweep.catalog?.planned_settings > 0 ||
              (requestContext().suppliedSweep &&
                nativeSweep.catalog?.settings > 0 &&
                nativeSweep.catalog.planned_settings === 0 &&
                !nativeSweep.refused_wants?.length))))
      )
        requestContext().sweepCheck?.saveResult(result, { seed_from: from, count: n });
      const rejected = r.lyric_result?.sweep?.refused_wants;
      if (
        result.exit_code === 2 &&
        r.lyric_result?.status === 'refused' &&
        r.lyric_result.exit === result.exit_code &&
        result.sweep_outcome === 'arguments refused' &&
        Array.isArray(rejected) &&
        rejected.length &&
        rejected.every(
          (row) =>
            Number.isInteger(row?.index) &&
            predicates[row.index] &&
            typeof row.reason === 'string' &&
            row.reason
        )
      ) {
        result.tool = 'lyric_sweep';
        result.refused = rejected.map(({ index, reason }) => ({
          path: predicates[index].path,
          reason,
        }));
        result.report = `${result.report.trimEnd()}\n${formatNextCall(result)}\n`;
      }
      if (v.catalog_selection && result.accepted_shown?.length) {
        const { tool, args: next } = sweepNextCall(a, result.accepted_shown[0]);
        result.next_call = { tool, args: next };
      }
      return result;
    }
  );

  tool(
    server,
    'lyric_verify',
    {
      title: 'Did this revision earn it?',
      description:
        'The other half of a revision round. lyric_check briefs a draft; this judges a CHANGE to one — hand it the ' +
        'lines BEFORE and AFTER under the same mandate and it answers whether the revision earned its place. Three ' +
        'ways a revision goes wrong and all three are silent: it fixes the flagged line and breaks another, it ' +
        'satisfies the group with a word that changes what the line says, or it quietly rewrites lines nobody ' +
        'asked about. Declare `targeted` to turn the third one on. READ `accepted`, NOT `exit_code`: this verb ' +
        'exits 0 for ACCEPTED and REJECTED alike. Neither saves a draft. On rejection keep before and retry the diff. IT IS A DIFF, ' +
        'NOT A GRADE — it reports what this change fixed and what it introduced (in `new`), and says nothing ' +
        "about a defect that survived it untouched. Whether a whole draft is clean is lyric_grade's question (planned) or " +
        "lyric_check's (pasted); a song is finished only at a lyric_revise stop condition. " +
        EXECUTION_CONTRACT,
      inputSchema: LYRIC_TOOL_SCHEMAS.lyric_verify,
    },
    (a) =>
      withTempDir(async (dir) => {
        takeLines(a, 'before', 'before_text');
        takeLines(a, 'after', 'after_text');
        checkLines(a.before);
        checkLines(a.after);
        const hasScheme = a.scheme != null && a.scheme !== '';
        const hasGroups = a.groups != null && a.groups !== '';
        if ((hasScheme && hasGroups) || (!hasScheme && !hasGroups && !a.returns))
          throw refuse(
            "declare one of 'scheme' or 'groups', or a returns-only mandate — a verify with no mandate has nothing to judge the change against"
          );
        if (hasScheme && !SCHEME_RE.test(a.scheme))
          throw refuse('scheme must be letters only, one per line (X = free line)');
        if (hasGroups && !MANDATE_RE.test(a.groups))
          throw refuse(
            "groups must be line numbers like '<line>,<line>;<line>,<line>', optionally naming a place"
          );
        if (a.returns && !RETURNS_RE.test(a.returns))
          throw refuse(
            "returns must be members like '<line>,<line>;<line>,<line>' or '<line>.head,<line>.head'"
          );
        const bPath = path.join(dir, 'before.txt');
        const aPath = path.join(dir, 'after.txt');
        await writeFile(bPath, serializeWritingDraft(a.before, a.catalog_form), 'utf8');
        await writeFile(aPath, serializeWritingDraft(a.after, a.catalog_form), 'utf8');
        if (a.structures && !STRUCTURES_RE.test(a.structures))
          throw refuse("structures must be 'LABEL:name' pairs, comma-separated");
        const args = [...globalsFor(a), 'verify', bPath, aPath];
        if (hasScheme) args.push(a.scheme);
        if (hasGroups) args.push(`--groups=${a.groups}`);
        if (a.returns) args.push(`--returns=${a.returns}`);
        if (a.relation) args.push(`--relation=${a.relation}`);
        if (a.group_types?.length) args.push(groupTypesArg(a.group_types));
        if (a.structures) args.push(`--structures=${a.structures}`);
        // TARGETED IS A TRAILING POSITIONAL, and it is the sole gate on the
        // untargeted-rewrite rejection. This repo has already recorded what
        // happens when it is parsed and not read: `targeted = None` left the
        // whole verb suite green.
        if (a.subdivision != null && a.blueprint == null)
          throw refuse(
            '`subdivision` needs `blueprint` — send `blueprint` too, or drop `subdivision`; without a blueprint nothing reads it'
          );
        if (a.blueprint != null && a.subdivision == null)
          throw refuse('`blueprint` needs `subdivision` — verify must use the declared grid');
        if (a.blueprint != null) {
          try {
            JSON.parse(a.blueprint);
          } catch {
            throw refuse('`blueprint` is not JSON text');
          }
          const blueprintPath = path.join(dir, 'blueprint.json');
          await writeFile(blueprintPath, a.blueprint, 'utf8');
          args.push(`--blueprint=${blueprintPath}`, `--subdivision=${a.subdivision}`);
        }
        if (a.targeted !== undefined) {
          if (!a.targeted.length || a.targeted.some((n) => n > a.before.length))
            throw refuse('targeted must name existing lines and cannot be empty');
          args.push(a.targeted.join(','));
        }
        const r = await runVerb(args);
        return verifyVerdictOf(r);
      })
  );

  tool(
    server,
    'lyric_recover',
    {
      title: 'Structure a pasted song (the second door into the pipeline)',
      description:
        'THE FIRST STEP FOR LYRICS A HUMAN PASTES, before lyric_check: STRUCTURE the paste. The harness reads the paste as printed: a row that is ' +
        'only a [SECTION] marker declares a section, a blank row is a stanza break (as an empty entry in `lines`, ' +
        'or a blank row in `lines_text`; with neither marks nor breaks the sectioning is refused), and a ' +
        "'---' rule is set aside and listed in `set_aside`; a bracketed label (a section name or a performance cue in " +
        'brackets) is taken out of its row and the rest of the row is sung, a row of bracketed performance cues alone is set aside and never starts ' +
        "a section, and every other row is sung, a row beginning '#' or '[' included. It " +
        'counts the sung lines and the syllables per line and RECOVERS the rhyme web as a cover over places in each ' +
        'line — every coordinate stamped with how it was obtained (counted / declared / derived / REFUSED). The ' +
        'verdict carries `lines`, the sung lines every line number in the cover refers to, and `mandate`, the ' +
        '`groups` and `returns` strings numbered over those lines: hand `lines` with that mandate to lyric_check and ' +
        'lyric_revise, so they grade the lines the mandate names. `refusals` lists each refused coordinate with its ' +
        'reason — a work order, never a guess. Optional catalog_form reports its declared shape separately from the recovered mandate. The meter is always refused (counting gives syllables, not a bar ' +
        'grid). Carry a supplied blueprint and subdivision into the check and revision. Otherwise leave meter unjudged and proceed without asking. Exit 3 is ordinary; a REPEAT edge that binds at a ' +
        'placement is refused with the reason the cover does not spell it — declare the placed returns you mean in ' +
        '`returns` (N.PLACE,N.PLACE). Derived coordinates are NOT independent of the grader: a recovered web graded ' +
        'at the same cut cannot fail on rhyme, and the report says so. `placements` narrows the cover: the default ' +
        "placement set's cover grows with the square of the line count and grading it can take much of the shared " +
        'deadline, so naming fewer places in `placements` covers a long paste. ' +
        EXECUTION_CONTRACT,
      inputSchema: LYRIC_TOOL_SCHEMAS.lyric_recover,
    },
    (a) =>
      withTempDir(async (dir) => {
        takeLines(a, 'lines', 'lines_text', { preserveStructure: true });
        checkLines(a.lines);
        if (a.placements != null && !/^[A-Za-z0-9]+(,[A-Za-z0-9]+)*$/.test(a.placements))
          throw refuse(
            'placements must be placement names, comma-separated, letters and digits only'
          );
        let selection;
        try {
          selection = await prepareFormReview(a);
        } catch (error) {
          if (error instanceof TypeError || error instanceof RangeError)
            throw refuse(error.message);
          throw error;
        }
        const draftPath = path.join(dir, 'draft.txt');
        await writeFile(draftPath, a.lines.join('\n') + '\n', 'utf8');
        // THE PASTE IS READ AS PASTED: its section-marker rows ([Chorus],
        // [Verse 2]) are structure, not sung lines, and every line number the
        // cover spells counts the sung lines only. The harness's default
        // reading is literal (every nonblank row a line), under which the
        // markers were counted as lines and the mandate handed to check/revise
        // named the wrong lines. ~~Read as source~~ until 2026-12-07: the
        // collection's reader also dropped every row opening on # or [ whole,
        // so a sung "#1 ..." line or a "[Spoken] ..." line vanished. The owner
        // ruled (#665, 4 Dec, point 3) that a paste keeps and reads them; only
        // a known marker is set aside, and a label is not sung.
        const args = [...globalsFor(a), '--input-format=pasted', 'recover', draftPath];
        const reading = catalogReadingFlag(selection?.plan);
        if (reading) args.push(reading);
        if (a.placements) args.push(`--placements=${a.placements}`);
        const r = await runVerb(args);
        const v = verdictOf(r);
        // Everything below is the verb's authenticated record, never the
        // report's prose: the sung lines, what was set aside, the mandate and
        // each refusal with its reason.
        const rec = r.lyric_result?.status === 'recovered' ? r.lyric_result : null;
        if (rec && (r.code === 0 || r.code === 3)) {
          v.meaning =
            r.code === 0
              ? 'recovered — every coordinate obtained; none refused. Hand `lines` with `mandate` to lyric_check.'
              : 'recovered with REFUSALS — each coordinate under `refusals` carries its reason, and none of them counts as checked. Carry a supplied meter grid as blueprint and subdivision. Otherwise leave meter unjudged and proceed without asking. Hand `lines` with `mandate` to lyric_check.';
          v.lines = rec.lines;
          if (rec.paragraph_starts?.length === rec.lines.length) {
            v.paragraph_text = rec.lines
              .map((line, i) => (i && rec.paragraph_starts[i] ? '\n' : '') + line)
              .join('\n');
            v.meaning +=
              ' Recovered source paragraph layout. Use paragraph_text as lines_text for checking, or draft_text for revision.';
          }
          if (rec.printed_lines) {
            v.printed_lines = rec.printed_lines;
            v.meaning += ' Use printed_lines for the stepped layout when checking or revising.';
          }
          v.set_aside = rec.set_aside;
          v.sections = rec.sections;
          v.mandate = rec.mandate;
          v.refusals = rec.refusals;
          if (selection) v.catalog_form = reviewRecoveredForm(selection, rec);
        }
        return v;
      })
  );

  tool(
    server,
    'lyric_check',
    {
      title: 'Check pasted lyrics against a declared plan',
      description:
        'For lyrics that were NOT written to a lyric_plan (a human pasting their own song): declare what the lyrics claim — a ' +
        'letter scheme (one letter per line, X = free) OR groups by line number (N,N;N,N), optionally verbatim-return classes — ' +
        'and get the same writing checks and slop floor the full pipeline runs, including mandatory HOMEOTELEUTON and MODAL_RHYME flags. ' +
        'After lyric_recover, pass its `lines` ' +
        'with its mandate, so the line numbers name the same lines. ' +
        'lyric_check sets no row aside: every row but a blank one or one that is only a bracketed [SECTION] marker ' +
        'is a sung line here, a row lyric_recover sets aside included, so send the `lines` lyric_recover returned, ' +
        'not the paste. ' +
        'A declaration is REQUIRED: nothing declared means ' +
        'nothing mandated, and "nothing flagged" about that would be a vacuous pass. FLAGS are defects with line ' +
        "numbers; everything else is reported as notes, which are measurements. Follow the check's `outcome`: finished when clean, the named call when a flag stands. " +
        'In a session read `blocking`, `certified` and `not_checked`. Use get_operation with the same `operation_id` ' +
        'and `detail` "findings", "coverage" or "pronunciations" for specifics. For all fields below use `detail` "full". ' +
        'The exit code is the verdict, as on ' +
        'lyric_grade: 0 when nothing stands, 3 when a FLAG stands, 2 when coverage is incomplete; at 3 and at 2 `next` ' +
        'says what to do. Read `flags` and `whole_flags` for ' +
        'what stands, `certified` and `coverage` for whether every declared pair and requested layer was judged ' +
        '(coverage.refused_obligations names what was not), and `unreadable` (a count) with `unreadable_findings` ' +
        '(the findings) for what the lexicon could not read. `schema_instance_evidence` is left out unless ' +
        '`evidence` is true. ' +
        EXECUTION_CONTRACT,
      inputSchema: LYRIC_TOOL_SCHEMAS.lyric_check,
    },
    (a) =>
      withTempDir(async (dir) => {
        takeLines(a, 'lines', 'lines_text');
        checkLines(a.lines);
        const catalogCheck = await pastedFormMandate(a, a.lines);
        const hasScheme = a.scheme != null && a.scheme !== '';
        const hasGroups = a.groups != null && a.groups !== '';
        if ((hasScheme && hasGroups) || (!hasScheme && !hasGroups && !a.returns))
          throw refuse(
            "declare one of 'scheme' or 'groups', or a returns-only mandate — the mandate is a choice, not a default"
          );
        if (hasScheme && !SCHEME_RE.test(a.scheme))
          throw refuse('scheme must be letters only, one per line (X = free line)');
        if (hasGroups && !MANDATE_RE.test(a.groups))
          throw refuse(
            "groups must be line numbers like '<line>,<line>;<line>,<line>', each optionally " +
              "naming a place in its line — '<line>,<line>.head' binds the second line's " +
              "FIRST word to the first line's last. Places: end (the default), " +
              'endword, head, headrime, line, or T<n> for the n-th word'
          );
        if (a.returns && !RETURNS_RE.test(a.returns))
          throw refuse(
            "returns must be members like '<line>,<line>;<line>,<line>' or '<line>.head,<line>.head'"
          );
        // CHARSET ONLY, and the vocabulary is deliberately NOT restated here.
        // The catalog is 58 rows and 33 aliases whose names carry '(', ')',
        // ',' and '-'; a second copy of a closed vocabulary in JS is the copy
        // that goes stale (doctrine 1), and the harness already refuses an
        // unknown name BY NAME and prints the catalog's size. This guard is
        // argv safety: a leading '-' would become a flag.
        if (a.structures && !STRUCTURES_RE.test(a.structures))
          throw refuse(
            'structures must be LABEL:NAME entries, comma-separated — a ' +
              'label is a group letter or a 1-based index, and a name is a ' +
              'catalog row or world alias (an unknown name is refused with the catalog listed)'
          );
        const draftPath = path.join(dir, 'draft.txt');
        await writeFile(draftPath, serializeWritingDraft(a.lines, a.catalog_form), 'utf8');
        if (a.subdivision != null && a.blueprint == null)
          throw refuse(
            '`subdivision` needs `blueprint` — send `blueprint` too, or drop `subdivision`; without a blueprint nothing reads it'
          );
        if (a.blueprint != null && a.subdivision == null)
          throw refuse(
            '`blueprint` needs `subdivision` — the slot questions refuse rather than assume a grid'
          );
        // The instance report is built only for the call that asked for it.
        const args = [
          ...globalsFor(a),
          ...(a.evidence === true ? [] : [NO_INSTANCE_EVIDENCE]),
          ...(catalogCheck ? ['--catalog-selection=' + JSON.stringify(catalogCheck.selector)] : []),
          'brief',
          draftPath,
        ];
        if (hasScheme) args.push(a.scheme);
        if (hasGroups) args.push(`--groups=${a.groups}`);
        if (a.returns) args.push(`--returns=${a.returns}`);
        if (a.relation) args.push(`--relation=${a.relation}`);
        if (a.group_types?.length) args.push(groupTypesArg(a.group_types));
        // A song-wide relation beside a structure is judged BY THE HARNESS
        // as a conjunction (`quality/test_verbs.py` §44, repointed from the
        // M-102 refusal on 2026-09-22): a structured group's pairs must
        // satisfy both. Not re-decided here: a second copy of that rule in JS
        // is a second place for it to drift.
        if (a.structures) args.push(`--structures=${a.structures}`);
        // THE BLUEPRINT (M-195): with it `brief` asks meter, song-function,
        // hook and title of a pasted song, exactly as `song` asks them of a
        // planned one; the verdict's `blueprint_declared` says which ran.
        if (a.blueprint != null) {
          const bpPath = path.join(dir, 'blueprint.json');
          try {
            JSON.parse(a.blueprint);
          } catch {
            throw refuse('`blueprint` is not JSON text');
          }
          await writeFile(bpPath, a.blueprint, 'utf8');
          args.push(`--blueprint=${bpPath}`, '--subdivision', String(a.subdivision));
        }
        const r = await runVerb(args);
        const v = verdictOf(r);
        if (a.evidence === true) {
          if (v.schema_instance_evidence) {
            const invocation = checkEvidenceInvocation(r, a);
            if (invocation)
              v.schema_instance_evidence = { ...v.schema_instance_evidence, invocation };
          }
        } else if (v.findings_measured) {
          // Not built, so there is none to delete: every measured check says
          // how to get it.
          v.evidence_omitted =
            '`schema_instance_evidence` is left out of this result; call lyric_check again with evidence: true to include it.';
        }
        v.blueprint_declared = a.blueprint != null;
        if (catalogCheck)
          v.catalog_form = { ...catalogCheck, measurement: v.coverage?.catalog_form };
        return applyCheckExit(v);
      })
  );

  tool(
    server,
    'lyric_types',
    {
      title: 'Classify one rhyme pair (the 9-axis coordinate)',
      description:
        'The full rhyme-type coordinate for one word pair: per-syllable agreement, anchor, identity, stress, boundary, ' +
        'EVERY traditional name the pair satisfies at the declared `position` (default end: two line-final words; ' +
        'names are judged at their own coordinate there, and a pair has many), every relation it answers side by ' +
        'side, and — in English — every coarse relation and registry schema the two words stand in as line ends. ' +
        'The words are read under the same lexicon supplement lyric_screen reads (the verdict names it as `lexicon`). ' +
        'Taxonomy, not judgement — for bans use lyric_screen. ' +
        EXECUTION_CONTRACT,
      inputSchema: LYRIC_TOOL_SCHEMAS.lyric_types,
    },
    async (a) => {
      checkWords([a.word_a, a.word_b]);
      // The position completes the coordinate; without one the harness names
      // nothing, because most names are defined at a place in the line.
      // Its own queue: see `lookupBridge`. The reading basis goes ahead of
      // the verb exactly as lyric_screen's does (M-321): resolved here, an
      // unshipped id refused before the harness runs.
      const r = await lookupBridge.runVerb([
        ...globalsFor(a),
        'types',
        a.word_a,
        '--',
        a.word_b,
        `--position=${a.position || 'end'}`,
      ]);
      if (r.stage === 'not_started') throw new BridgeStop(r);
      const v = verdictOf(r);
      // A lookup grades nothing, so it never says "no flag stands": a typed
      // pair is a classification, an indeterminate one is undecided, and an
      // unreadable pair is a refusal to classify.
      const lookupMeaning = {
        typed:
          'answered — a classification of the pair under the reported lexicon; nothing was graded',
        indeterminate:
          'answered — INDETERMINATE under the reported lexicon: the classification could not be decided (not a non-rhyme); nothing was graded',
        unreadable:
          'answered — UNREADABLE under the reported lexicon: the phonology refuses one or both words (a refusal, not a non-rhyme)',
      };
      if (r.code === 0 && lookupMeaning[r.lyric_result?.status])
        v.meaning = lookupMeaning[r.lyric_result.status];
      return v;
    }
  );
}

//: The paragraph buildServer appends to the server instructions — the same
//: text the Gemini chat receives as its system prompt (buildSurface reads
//: the live instructions), so the two surfaces stay one description.
export function lyricInstructions({ kitchen = false } = {}) {
  return (
    ' The lyric_* family is a songwriting system. The program plans and grades; ' +
    (kitchen
      ? "on this chat surface the service's own writer answers the revise loop's questions. "
      : 'you write every line — the service never writes lyrics for an outside caller. ') +
    'A pair stands in EVERY relation its sound supports. Each planned group carries one declared relation or drawn registry schema, ' +
    'and lyric_grade judges it against that relation. Planning draws no coarse relation. ' +
    'A group graded without a plan, with neither a declared song-wide relation nor a group_types entry for that group, is judged against every coarse relation and every registry schema, ' +
    'and is satisfied when, for each pair, the words it binds stand in at least one ' +
    '(another word in the line relating does not count). Full figures and refused obligations remain explicit. A new ' +
    `song: lyric_sweep returns the seeds whose plan holds the declared ${joinedNames([...SWEEP_COORDINATES, 'want'].map((k) => `\`${k}\``))}, in seed order, ` +
    'unranked; ' +
    `lyric_plan with an accepted seed and the sweep's ${SWEEP_COORDINATES.join(', ')} and \`want\` list (as \`wants\`) ` +
    "returns a complete shape (sections, meter, each group's relation and placement, hook slot, verbatim returns) " +
    'and the brief to write to; lyric_screen reports the relations of word pairs, and a creation session requires ' +
    'one under the plan before its grade. A `title` is optional; on a plan with a hook slot a declared title that is not a ' +
    "run of words inside the hook line is a FLAG, and on a plan with no hook slot it only names the song; left out, the seed draws one from the draft's words. lyric_grade takes the SAME seed " +
    `AND THE SAME PLAN DECLARATIONS (${PLAN_DECLARATIONS} — ` +
    (kitchen
      ? 'this chat restores every declaration its plan recorded and refuses one lyric_plan was not given) '
      : 'a session restores every one its plan recorded and refuses one lyric_plan was not given; ' +
        'without a session, a declaration dropped here grades a different plan) ') +
    `and the draft, under the reading declarations (${READING_DECLARATIONS}), and returns the graded draft under a ` +
    '[GRADED — seed …] stamp, which is a grade, not a finish. lyric_revise with the SAME seed and declarations drives ' +
    'the revise loop and returns a song ONLY past a stop condition, under a [FINISHED — seed … — exit …] stamp, ' +
    (kitchen
      ? "the service's writer answering every question, so ONE call returns the stop condition. "
      : 'the loop asking one question per suspended call (`answer`, or `answers` for a batch or group) until it stops. ') +
    'For a new song with no named form, omit the form fields. The sweep selects a compatible catalog setting and draws omitted dimensions. Carry forward the recorded selection. Preserve all explicit user choices. ' +
    'A named form is a catalog_form. Send what the person gave and nothing else. The program draws every other choice from the catalog by seed. A new-song session refuses `form` on lyric_sweep (CREATION_FORM); it remains for raw, low-level callers and songs planned before. ' +
    "The sweep's NEXT line, a grade verdict's `next` and each CREATION_* refusal name the next call; a create " +
    'session refuses any other (CREATION_*). The first text block of a lyric_grade result, and of a lyric_revise ' +
    'result at a stop condition, holds the draft under its bracket headers ([NAME — N lines — B bars ' +
    'of METER, START BEAT], which are measurements) and its stamp. Show a new song only after lyric_revise returns finished_clean, ' +
    "exit_code 0 and certified true. Copy that first block exactly. lyric_plan's first block is its plan report and brief, under the same bracket " +
    'header rows; in the brief, a section the same as an earlier one of its name, bracket and every row, is one ' +
    "row that names that section, in its place; a later section whose bracket is the first of its name's says so " +
    'in its own row instead of printing it; and a later section that prints none of the rows the first of its name ' +
    'says every later one has, has those rows. For ' +
    'lyrics a user pastes, lyric_recover FIRST to structure them (blank stanza ' +
    'breaks as empty entries, [SECTION] rows as they are; fewer `placements` for a long paste) — ' +
    'it hands back the sung `lines`, the `mandate` (groups/returns) numbered over them, and the ' +
    'coordinates it REFUSED with their reasons. A text cannot supply meter. Call lyric_check ' +
    'with those lines and that mandate. Carry a supplied blueprint + subdivision throughout, otherwise leave meter unjudged and proceed without asking. ' +
    "Follow the check's `outcome`: finished when clean, the named call when a flag stands, with the same lines and mandate. A " +
    'bare lyric_check on a paste is the rhyme and floor layers only, and its verdict says so. lyric_verify ' +
    'judges a CHANGE to one, which is the other half of a revision round: read its `accepted`, not its exit ' +
    'code, and remember it is a DIFF that cannot report a defect surviving untouched. FLAGS are defects; ' +
    'NOTES are measurements. A verdict carrying structures_uncalibrated is the third thing to read: correctness IS graded for ' +
    'that declared structure and laziness is NOT. For unresolved ' +
    'pronunciation, read pronunciation_options from grade/check (it lists the lines a refused obligation names; ' +
    'total counts every ambiguous word), select the intended dictionary reading or ' +
    "supply ARPABET with its source in pronunciations, then regrade. Copy each option's numbering marker unchanged with its token; never invent one for held unmarked choices. Choices bind exact line text and " +
    'token position, including every verbatim return. A ' +
    'revision can remove an original occurrence; its reading is retained as retired and never applied to ' +
    'changed text. New text is graded independently. Supplying new readings during revision requires regrading ' +
    'and a new run.'
  );
}
