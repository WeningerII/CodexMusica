import assert from 'node:assert/strict';
import { test } from 'node:test';
import crypto from 'node:crypto';
import fs from 'node:fs';
import vm from 'node:vm';
import os from 'node:os';
import path from 'node:path';
import { once } from 'node:events';
import express from 'express';
import {
  runTurn,
  LIMITS,
  buildSurface,
  _agentInternals,
  wanderRefusal,
  reviseRepeatKey,
  parkedChangeable,
} from './gemini_agent.js';
import { JobStore, createJobRouter } from './job_store.js';
import { RunStore, declarationsOf, movedDeclarations, runKeyOf, runRefusal } from './run_store.js';
import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js';
import { createChatRouter, CHAT_LIMITS } from './chat.js';
import {
  continuationSemanticIdentity,
  decodeState,
  recoverState,
  STATE_DECODED_BYTES,
} from './state_codec.js';
import { buildServer as buildRealServer } from './tools.js';
import { RUNS, _verdictInternals } from './lyric_tools.js';
import { recordCreation } from './lyric_workflow.js';
import { LEXICON_MANIFEST } from './lexicon_basis.js';
import { dictionaryReadings, drawBatch } from './corpus_lines.mjs';

// Every song line, title and word pair here is drawn by seed from the song
// collection (the owner's rule, 1 Dec 2026: no typed writing in tests). The
// tools these tests reach are stubs, apart from one test's real server, which
// is asked only whether it takes the chat's arguments; so the text is opaque.
const DRAWN = drawBatch({
  lines: { n: 8, tag: 'chat-production/lines', plain: true, words: '3-8', maxChars: 40 },
  spare: { n: 4, tag: 'chat-production/spare-lines', plain: true, words: '3-8', maxChars: 40 },
  title: { n: 1, tag: 'chat-production/title', plain: true, words: '2-4', maxChars: 24 },
  rhyme: { n: 1, tag: 'chat-production/rhyme', wordPairs: 'rhyme' },
  heard: { n: 40, tag: 'chat-production/two-readings', plain: true, words: '3-8', maxChars: 40 },
  pool: { n: 90, tag: 'chat-production/pool', plain: true, words: '3-8', maxChars: 40 },
  context: { n: 8, tag: 'chat-production/context', plain: true, words: '3-8', maxChars: 40 },
});
// A drawn line that repeats one already taken is passed over, and printed,
// for the next spare line, so a repeat in the draw cannot fail a test.
const DRAWN_LINES = [];
for (const { line } of [...DRAWN.lines.lines, ...DRAWN.spare.lines]) {
  if (DRAWN_LINES.length === 8) break;
  if (DRAWN_LINES.includes(line)) {
    console.log(
      `passed over the drawn line ${JSON.stringify(line)}: it repeats one taken (corpus draw seed ${DRAWN.lines.seed})`
    );
    continue;
  }
  DRAWN_LINES.push(line);
}
assert.equal(
  DRAWN_LINES.length,
  8,
  `PREMISE: the draw ran out of distinct lines (corpus draw seed ${DRAWN.lines.seed})`
);
// More distinct lines for the places a test needs a line of its own: the
// payload of a stub, a carried draft, the rows a visitor typed. A line is
// taken only when it is one bare row (no section brackets) and neither equal
// to, nor inside, nor holding a line already taken, so a check that one row
// is, or is not, another's text cannot be fooled by the draw.
const POOL = [];
for (const { line } of DRAWN.pool.lines) {
  const key = line.trim().toLowerCase();
  const taken = [...DRAWN_LINES, ...POOL].map((l) => l.trim().toLowerCase());
  if (/[[\]()]/.test(line) || taken.some((t) => t.includes(key) || key.includes(t))) continue;
  POOL.push(line);
}
assert.ok(
  POOL.length >= 36,
  `PREMISE: the pool drew only ${POOL.length} usable distinct lines, 36 are needed (corpus draw seed ${DRAWN.pool.seed})`
);
// The two-line song the page and the runs carry, its title, a certified
// draft, an unfinished one, and the lines the real server is sent.
const SONG = DRAWN_LINES.slice(0, 2);
const CERTIFIED = DRAWN_LINES.slice(2, 4);
const UNFINISHED = DRAWN_LINES.slice(4, 6);
const CHECKED = DRAWN_LINES.slice(6, 8);
const TITLE = DRAWN.title.lines[0].line;
const [RHYME_A, RHYME_B] = DRAWN.rhyme.word_pairs[0];
// Lines of their own, one role each (see POOL above; each is distinct).
const [VERIFY_FIRST, VERIFY_SHARED, VERIFY_CHANGED] = POOL.slice(0, 3);
const [OLD_LINE, PRIOR_LINE, ACCEPTED_INSTRUCTION] = POOL.slice(3, 6);
const THREE = POOL.slice(6, 9);
const ONE_LINE = POOL[9];
const TYPED = POOL.slice(10, 13);
const [CHANGE_FROM, HELD_A, HELD_B] = POOL.slice(13, 16);
const RUN_LINES = POOL.slice(16, 20);
const [DISPLAY_LINE, REFUSED_LINE, TRUNCATED_LINE] = POOL.slice(20, 23);
const [EARLIER_LINE, FINAL_LINE, ORIGINAL_LINE] = POOL.slice(23, 26);
const [ACCEPTED_WORKER, FINISHED_TOOL, FINAL_TOOL] = POOL.slice(26, 29);
const SYNTHETIC = POOL.slice(29, 32);
// Lines of their own for the model reply of a wrong-family turn, the ungraded
// model song a certified artifact replaces, a replacement draft a replay
// refuses, and an accepted draft a run carries.
const [WRONG_FAMILY_SONG, UNGRADED_SONG, REPLACEMENT_DRAFT, ACCEPTED_DRAFT] = POOL.slice(32, 36);
{
  const roles = [WRONG_FAMILY_SONG, UNGRADED_SONG, REPLACEMENT_DRAFT, ACCEPTED_DRAFT];
  assert.ok(
    roles.every((l) => typeof l === 'string' && l.trim()),
    `PREMISE: the pool gave an empty line for one of four own-role lines (corpus draw seed ${DRAWN.pool.seed})`
  );
  const others = [...DRAWN_LINES, ...POOL.slice(0, 32)].map((l) => l.trim().toLowerCase());
  assert.ok(
    roles.every((l, i) => !others.includes(l.trim().toLowerCase()) && roles.indexOf(l) === i),
    `PREMISE: the four own-role lines are not distinct from the other drawn lines (corpus draw seed ${DRAWN.pool.seed})`
  );
}
// The page context's own words, from a draw of their own so no other line
// moves: a brief, a second brief a later request tries to swap in, and a
// section note. A drawn line is taken only when it is neither inside nor
// holding the title, a line of the song or a line already taken, so a check
// that the writer was shown the brief cannot be met by the document's own
// rows; a line passed over is printed. Text past a limit is the taken lines
// run together, repeated as often as it takes, and cut to the length.
const CONTEXT_LINES = [];
for (const { line } of DRAWN.context.lines) {
  const key = line.trim().toLowerCase();
  const taken = [TITLE, ...SONG, ...CONTEXT_LINES].map((l) => l.trim().toLowerCase());
  if (!key || taken.some((t) => t.includes(key) || key.includes(t))) {
    console.log(
      `passed over the drawn context line ${JSON.stringify(line)}: it is inside or holds a line already taken (corpus draw seed ${DRAWN.context.seed})`
    );
    continue;
  }
  CONTEXT_LINES.push(line);
}
assert.ok(
  CONTEXT_LINES.length >= 3,
  `PREMISE: the context draw gave ${CONTEXT_LINES.length} usable lines of ${DRAWN.context.lines.length}, 3 are needed (corpus draw seed ${DRAWN.context.seed})`
);
const [BRIEF, OTHER_BRIEF, NOTE] = CONTEXT_LINES;
const runTogether = (n) => {
  const text = CONTEXT_LINES.join(' ');
  return Array(Math.ceil(n / (text.length + 1)) + 1)
    .fill(text)
    .join(' ')
    .slice(0, n);
};
// For the reading options a grade hands the page: the first line of its own
// draw that holds a word the dictionary lists with more than one reading,
// that word, its place among the line's words, and its dictionary readings.
const HEARD = (() => {
  const wordsOf = (line) => line.match(/[A-Za-z]+(?:'[A-Za-z]+)*/g) || [];
  const lines = DRAWN.heard.lines.map((d) => d.line);
  const readings = dictionaryReadings(lines.flatMap(wordsOf));
  for (const line of lines) {
    const words = wordsOf(line).map((w) => w.toLowerCase());
    const at = words.findIndex((w) => readings.get(w).length > 1);
    if (at < 0) continue;
    return {
      line,
      token: at + 1,
      word: words[at],
      readings: readings.get(words[at]).map((row) => {
        const phones = row.split(' ');
        const stress = phones.filter((ph) => /\d$/.test(ph)).map((ph) => Number(ph.slice(-1)));
        return { phones, stress, syllables: stress.length };
      }),
    };
  }
  return assert.fail(
    `PREMISE: no drawn line holds a word with two dictionary readings (corpus draw seed ${DRAWN.heard.seed})`
  );
})();
console.log(
  `chat-production reading options (corpus draw seed ${DRAWN.heard.seed}): ` +
    JSON.stringify({ line: HEARD.line, token: HEARD.token, word: HEARD.word })
);

const nativeFetch = globalThis.fetch;
const instructions =
  '=== RECIPE TASK === Recording recipe instructions. === LYRICS TASK === Lyrics instructions.';
const surface = {
  instructions,
  declarations: ['start_recipe', 'lyric_revise', 'lyric_plan', 'lyric_screen', 'lyric_sweep'].map(
    (name) => ({ name, parameters: { type: 'object', properties: {} } })
  ),
  workspaceTools: new Set(),
  stateTools: new Set(['lyric_revise']),
};
const usageMetadata = { promptTokenCount: 20, candidatesTokenCount: 10, thoughtsTokenCount: 0 };
const response = (parts) => ({
  ok: true,
  status: 200,
  json: async () => ({ candidates: [{ content: { parts }, finishReason: 'STOP' }], usageMetadata }),
});
const fc = (name, args = {}) => ({ functionCall: { name, args } });
const opts = {
  apiKey: 'offline',
  surface,
  userText: 'A new love song.',
  limits: { ...LIMITS, maxSteps: 3, maxTurnMs: 3000, maxTurnUsd: 0 },
  callTool: async () => {
    throw Error('Unexpected tool');
  },
};
const task = (domain) => ({
  version: 2,
  domain,
  format: 'rich',
  maxChars: 1000,
  brief: 'The exact original creative brief.',
  phase: domain === 'recipe' ? 'recipe' : 'edit',
  completedSteps: [],
  turns: 0,
});
const sha = (value) => crypto.createHash('sha256').update(value).digest('hex');

// A new song's task: a seeded grade or revise is a create-phase call (an edit
// session refuses it, #671 B1), so a test that sends one holds the receipts a
// create session records — sweep, plan, screen, and a grade of `draft`, plus
// a started revision when `started`. `request` overrides plan declarations.
const V1 = LEXICON_MANIFEST.versions.find((v) => v.id === 'v1');
const planOf = (lines, request = {}) => {
  const req = {
    seed: 16,
    form: 'open',
    lines: null,
    relation: null,
    functions: null,
    title: null,
    narrative: null,
    wants: [],
    ...request,
  };
  const plan = {
    plan_version: 3,
    request: req,
    total_lines: lines,
    line_slots: Array.from({ length: lines }, () => ({})),
    sections: [{ name: 'VERSE' }],
  };
  return { plan, plan_sha256: sha(JSON.stringify(plan)) };
};
// The verdict fields a lyric_grade receipt needs (gradeVerdictQualifies).
const gradeFields = (draft, request = {}) => ({
  measurement_status: 'graded',
  certified: false,
  coverage: {
    scope: 'requested_layers',
    certified: false,
    pairs_mandated: 1,
    pairs_judged: 0,
    pairs_refused: 1,
    obligations: [
      { id: 'floor:draft', layer: 'floor', status: 'answered' },
      { id: 'rhyme:1:2:A', layer: 'rhyme', status: 'refused' },
    ],
    refused_obligations: ['rhyme:1:2:A'],
  },
  lexicon: { supplement_id: V1.id, sha256: V1.sha256 },
  plan_sha256: planOf(draft.length, request).plan_sha256,
  final_draft: draft,
  final_draft_sha256: sha(JSON.stringify(draft)),
});
function newSong(draft, { request = {}, graded = true, started = false } = {}) {
  const t = { ...task('lyrics'), phase: 'create' };
  // The shape the real planner's request takes: undeclared fields are null.
  const { form, title } = { form: 'open', title: null, ...request };
  recordCreation(
    t,
    'lyric_sweep',
    { seed_from: 16, count: 1, form },
    {
      exit_code: 0,
      accepted_shown: [16],
    }
  );
  const { plan, plan_sha256 } = planOf(draft.length, request);
  recordCreation(
    t,
    'lyric_plan',
    { seed: 16, form, ...(title ? { title } : {}) },
    {
      exit_code: 0,
      plan,
      plan_sha256,
      plan_request: plan.request,
    }
  );
  assert(t.workflow.plan, 'the plan receipt records');
  recordCreation(t, 'lyric_screen', { words: [RHYME_A, RHYME_B] }, { exit_code: 0 });
  assert.equal(t.workflow.screen?.plan_sha256, plan_sha256, 'the screen receipt records');
  if (graded) {
    const args = { seed: 16, draft, form, ...(title ? { title } : {}) };
    recordCreation(t, 'lyric_grade', args, { exit_code: 3, ...gradeFields(draft, request) });
    assert(t.workflow.grade, 'the grade receipt records');
  }
  if (started) recordCreation(t, 'lyric_revise', { seed: 16, draft }, { exit_code: 3 });
  return t;
}

function verificationFixture() {
  const before = [VERIFY_FIRST, VERIFY_SHARED];
  const after = [VERIFY_CHANGED, VERIFY_SHARED];
  const outcome = {
    outcome_id: 'a'.repeat(64),
    kind: 'propose',
    proposal_index: 0,
    question_sha256: 'b'.repeat(64),
    round: 1,
    attempt: 0,
    members: [1],
    accepted: true,
    applied: true,
    reasons: ['actual native verifier finding'],
    before_draft_sha256: sha(JSON.stringify(before)),
    after_draft_sha256: sha(JSON.stringify(after)),
    applied_draft_sha256: sha(JSON.stringify(after)),
  };
  const proof = {
    version: 1,
    journal_id: 'c'.repeat(32),
    checkpoint_loaded: true,
    input_checkpoint_sha256: sha('exact worker input\n'),
    input_draft_sha256: sha(JSON.stringify(before)),
    accepted_draft_sha256_at_start: sha(JSON.stringify(before)),
    applied_outcome_ids_at_start: [],
    completed_proposals_at_start: 1,
    completed_proposals_replayed: 1,
    new_proposer_dispatches: 0,
    completed_proposal_redispatches: 0,
    replay_prefix_consumed: true,
  };
  return {
    code: 3,
    stdout: 'Native verifier result.',
    checkpoint_input_sha256: proof.input_checkpoint_sha256,
    checkpoint_wire_sha256: sha('exact signed checkpoint wire'),
    lyric_result: {
      version: 1,
      status: 'finished',
      final_draft: after,
      findings: [],
      verified_outcomes: [outcome],
      resume_proof: proof,
    },
  };
}

test('verified application evidence stays distinct from missing, rejected and unapplied proposals', () => {
  const { verdictOf } = _verdictInternals;
  const fixture = verificationFixture();
  const native = fixture.lyric_result.verified_outcomes[0];
  const valid = verdictOf(fixture);
  assert.equal(valid.verified_outcomes.length, 1);
  assert.equal(valid.verified_outcomes[0].applied, true);
  assert.equal(valid.verified_outcomes_draft_sha256, native.after_draft_sha256);
  assert.equal(valid.journal_id, fixture.lyric_result.resume_proof.journal_id);
  assert.equal(valid.verified_outcomes_error, null);
  assert.ok(!Object.hasOwn(valid.verified_outcomes[0], 'reasons'), 'compact wire omits long prose');
  assert.equal(valid.resume_proof.wire_checkpoint_sha256, fixture.checkpoint_wire_sha256);
  for (const accepted of [true, false]) {
    const r = structuredClone(fixture);
    Object.assign(r.lyric_result.verified_outcomes[0], { accepted, applied: false });
    delete r.lyric_result.verified_outcomes[0].applied_draft_sha256;
    assert.equal(verdictOf(r).verified_outcomes[0].applied, false);
  }
  const empty = structuredClone(fixture);
  empty.lyric_result.verified_outcomes = [];
  assert.deepEqual(verdictOf(empty).verified_outcomes, []);
  const missing = structuredClone(fixture);
  delete missing.lyric_result.verified_outcomes;
  assert.equal(verdictOf(missing).verified_outcomes, null);
  assert.match(verdictOf(missing).verified_outcomes_error, /No authenticated/);
  for (const mutate of [
    (r) => {
      r.lyric_result.verified_outcomes[0].accepted = 'true';
    },
    (r) => {
      r.lyric_result.verified_outcomes[0].applied_draft_sha256 = 'd'.repeat(64);
    },
    (r) => {
      r.lyric_result.verified_outcomes[0].members = [1, 1];
    },
    (r) => {
      r.lyric_result.verified_outcomes.push({ ...native, accepted: false });
    },
  ]) {
    const r = structuredClone(fixture);
    mutate(r);
    const v = verdictOf(r);
    assert.equal(v.verified_outcomes, null);
    assert.match(v.verified_outcomes_error, /Malformed|Conflicting/);
  }
  const duplicate = structuredClone(fixture);
  duplicate.lyric_result.verified_outcomes.push(structuredClone(native));
  assert.equal(verdictOf(duplicate).verified_outcomes.length, 1);
  for (const mutate of [
    (r) => {
      r.checkpoint_input_sha256 = 'd'.repeat(64);
    },
    (r) => {
      r.lyric_result.resume_proof.completed_proposals_replayed = 2;
    },
    (r) => {
      delete r.checkpoint_wire_sha256;
    },
  ]) {
    const r = structuredClone(fixture);
    mutate(r);
    assert.equal(verdictOf(r).resume_proof, null);
    assert.ok(verdictOf(r).resume_proof_error);
  }
});

test('actual chat tool rows preserve compact verifier/application and exact checkpoint replay receipts', async () => {
  const fixture = verificationFixture();
  fixture.lyric_result.schema_instance_evidence = {
    version: 1,
    identity: { hash: 'report-fixture', source_sha256: sha(ONE_LINE) },
    source_text: ONE_LINE,
    coverage: { complete: false, status: 'partial', omitted_records: 2 },
    records: Array.from({ length: 70 }, (_, i) => ({
      id: `instance:${i}`,
      schema_name: 'perfect rhyme',
      verdict: 'undecided',
      a: { source_ranges: [{ utf16_range: [0, 3], precision: 'exact' }] },
      b: { source_ranges: [{ utf16_range: [4, 7], precision: 'exact' }] },
    })),
  };
  const verdict = { ..._verdictInternals.verdictOf(fixture), writer: 'kitchen' };
  const makeServer = () => {
    const mcp = new McpServer(
      { name: 'verified-evidence-fixture', version: '1' },
      { instructions }
    );
    mcp.registerTool('lyric_revise', { inputSchema: {} }, async () => ({
      content: [{ type: 'text', text: JSON.stringify(verdict) }],
    }));
    return mcp;
  };
  const router = await createChatRouter({
    buildServer: makeServer,
    Client,
    InMemoryTransport,
    apiKey: 'offline',
    limits: { ...CHAT_LIMITS, perIpPerMinute: 1000, perIpPerHour: 1000 },
    turnLimits: { ...LIMITS, maxSteps: 1 },
  });
  const app = express();
  app.use(express.json({ limit: '2mb' }));
  app.use(router);
  const server = app.listen(0, '127.0.0.1');
  await once(server, 'listening');
  globalThis.fetch = async () => response([fc('lyric_revise')]);
  try {
    const http = await nativeFetch(`http://127.0.0.1:${server.address().port}/chat`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({
        message: 'Edit my pasted lyrics',
        task: { domain: 'lyrics', phase: 'edit' },
      }),
    });
    assert.equal(http.status, 200);
    const payload = await http.json();
    assert.equal(payload.tools.length, 1);
    assert.equal(payload.tools[0].writer, 'kitchen');
    for (const key of [
      'schema_instance_evidence',
      'verified_outcomes',
      'verified_outcomes_error',
      'verified_outcomes_draft_sha256',
      'journal_id',
      'resume_proof',
      'resume_proof_error',
      'final_draft',
    ])
      assert.deepEqual(payload.tools[0][key], verdict[key], `${key} survives both projections`);
  } finally {
    globalThis.fetch = nativeFetch;
    await new Promise((resolve) => server.close(resolve));
  }
});

test('maximum recovery exports complete through actual HTTP and durable receipts within existing byte caps', async (t) => {
  const journal = { version: 1, input_draft: [''], accepted_lines: [''], padding: '' };
  const copies = Math.floor((STATE_DECODED_BYTES - Buffer.byteLength(JSON.stringify(journal))) / 4);
  journal.input_draft[0] = '\\'.repeat(copies);
  journal.accepted_lines[0] = '"'.repeat(copies);
  journal.padding = 'x'.repeat(STATE_DECODED_BYTES - Buffer.byteLength(JSON.stringify(journal)));
  const original = JSON.stringify(journal);
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'chat-recovery-export-'));
  const store = new JobStore(dir);
  const router = await createChatRouter({
    buildServer: buildRealServer,
    Client,
    InMemoryTransport,
    apiKey: 'offline',
    limits: { ...CHAT_LIMITS, perIpPerMinute: 1000, perIpPerHour: 1000 },
    turnLimits: { ...LIMITS, maxSteps: 3 },
  });
  const app = express();
  app.use(express.json({ limit: '2mb' }));
  app.use(createJobRouter({ store, recoverCheckpoint: (r) => router.recoverCheckpoint(r) }));
  app.use(router);
  const server = app.listen(0, '127.0.0.1');
  await once(server, 'listening');
  const base = `http://127.0.0.1:${server.address().port}`;
  let requests = 0,
    activePart = 'all',
    parent;
  globalThis.fetch = async () => {
    requests++;
    return response([
      fc('lyric_revise', { recover_only: true, checkpoint: original, recovery_part: activePart }),
    ]);
  };
  try {
    for (const part of ['all', 'journal']) {
      activePart = part;
      const id = crypto.randomBytes(32).toString('hex');
      const expected = JSON.stringify(recoverState(original, { part }));
      const before = requests;
      const intent = {
        message: 'Export the original stored work.',
        request_id: id,
        ...(parent ? { continuation_id: parent } : { task: { domain: 'lyrics' } }),
      };
      const http = await nativeFetch(base + '/chat', {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify(intent),
      });
      const raw = await http.text(),
        body = JSON.parse(raw);
      assert.equal(http.status, 200, raw.slice(0, 500));
      assert.equal(body.reply, expected);
      assert.equal(body.completion, null);
      assert.equal(body.stopped, 'RECOVERY_EXPORTED');
      assert.equal(requests, before + 1, 'no provider sees the recovered output');
      assert.ok(
        Buffer.byteLength(raw) < 9 * 1024 * 1024,
        'HTTP response fits the existing durable response cap'
      );
      const receipt = store.get(id);
      assert.equal(receipt.state, 'completed');
      assert.equal(receipt.response.body.reply, expected);
      assert.ok(
        Buffer.byteLength(JSON.stringify(receipt)) < 18 * 1024 * 1024,
        'complete receipt fits the existing record cap'
      );
      t.diagnostic(
        `${part}: HTTP ${Buffer.byteLength(raw)} bytes; durable receipt ${Buffer.byteLength(JSON.stringify(receipt))} bytes; exact export ${Buffer.byteLength(body.reply)} bytes`
      );
      const restarted = new JobStore(dir);
      assert.equal(
        restarted.get(id).response.body.reply,
        expected,
        'a fresh store reopens the exact durable export'
      );
      assert.equal(body.task.workflow.started, null);
      assert.deepEqual(body.task.completedSteps, []);
      parent = id;
    }
  } finally {
    globalThis.fetch = nativeFetch;
    server.close();
    server.closeAllConnections();
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('a lyrics task carries the page context: validated, signed into the task, shown to the writer apart from the rules, refused beside an envelope; the receipt has a progress view', async () => {
  const {
    lyricContext,
    lyricContextText,
    LYRIC_CONTEXT_LIMITS: LIMIT,
  } = await import('./task_contract.js');
  const { progressView } = await import('./job_store.js');
  const document = `[SETUP — title — ${TITLE}]\n\n[VERSE — 2 lines — 6/8]\n${SONG.join('\n')}`;
  const context = {
    version: 1,
    document,
    declarations: { title: TITLE },
    brief: BRIEF,
    notes: [{ section: 'Verse 1', note: NOTE }],
    binding: { document_sha256: 'a'.repeat(64), context_sha256: 'b'.repeat(64) },
  };
  assert.ok(
    BRIEF.trim() && BRIEF.length <= LIMIT.briefChars && NOTE.length <= LIMIT.noteChars,
    'PREMISE: the drawn brief and note are within the limits the validator declares'
  );
  const overBrief = runTogether(LIMIT.briefChars + 1);
  const overNote = runTogether(LIMIT.noteChars + 1);
  assert.ok(
    overBrief.length === LIMIT.briefChars + 1 && overNote.length === LIMIT.noteChars + 1,
    'PREMISE: each over-long text is one character past its limit'
  );
  // The validator refuses what it cannot hold exactly.
  assert.deepEqual(
    lyricContext(context).notes,
    context.notes,
    'the validator hands the drawn section note back exactly'
  );
  assert.equal(
    lyricContext(context).brief,
    BRIEF,
    'the validator hands the drawn brief back exactly'
  );
  for (const [what, bad] of [
    ['a version other than 1', { ...context, version: 2 }],
    ['a document that is not text', { ...context, document: 7 }],
    ['a brief one character past the limit', { ...context, brief: overBrief }],
    ['a note with an empty section name', { ...context, notes: [{ section: '', note: NOTE }] }],
    [
      'a note one character past the limit',
      { ...context, notes: [{ section: 'Verse 1', note: overNote }] },
    ],
    ['a binding digest of the wrong shape', { ...context, binding: { document_sha256: 'short' } }],
    ['an unknown field', { ...context, extra: true }],
  ])
    assert.throws(() => lyricContext(bad), /lyric_context/, `the validator refuses ${what}`);
  const text = lyricContextText(lyricContext(context));
  assert.ok(text.indexOf('CREATIVE GUIDANCE') < text.indexOf('THE COMMITTED DOCUMENT'));
  // What the brief and the note add to the writer's text is read off the
  // program: the rows the same context has with them and lacks without them.
  const rows = text.split('\n');
  const bare = lyricContextText(lyricContext({ ...context, brief: '', notes: [] })).split('\n');
  const added = rows.filter((row) => !bare.includes(row));
  const briefRows = added.filter((row) => row.endsWith(BRIEF.trim()));
  const noteRows = added.filter((row) => row.endsWith(NOTE));
  assert.equal(briefRows.length, 1, 'the drawn brief is one row of the text the writer is shown');
  assert.equal(
    noteRows.length,
    1,
    'the drawn section note is one row of the text the writer is shown'
  );
  assert.ok(
    noteRows[0].includes(context.notes[0].section),
    'the note row names the section it is for'
  );
  assert.ok(
    rows.indexOf(briefRows[0]) < rows.indexOf(noteRows[0]) &&
      rows.indexOf(noteRows[0]) < rows.indexOf(document.split('\n')[0]),
    'the brief comes before the section note, and both before the document'
  );

  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'chat-lyric-context-'));
  const store = new JobStore(dir);
  const router = await createChatRouter({
    buildServer: buildRealServer,
    Client,
    InMemoryTransport,
    apiKey: 'offline',
    limits: { ...CHAT_LIMITS, perIpPerMinute: 1000, perIpPerHour: 1000 },
    turnLimits: { ...LIMITS, maxSteps: 2 },
  });
  const app = express();
  app.use(express.json({ limit: '2mb' }));
  app.use(createJobRouter({ store, recoverCheckpoint: (r) => router.recoverCheckpoint(r) }));
  app.use(router);
  const server = app.listen(0, '127.0.0.1');
  await once(server, 'listening');
  const base = `http://127.0.0.1:${server.address().port}`;
  const systems = [];
  globalThis.fetch = async (_url, init) => {
    const sent = JSON.parse(init.body);
    systems.push(sent.systemInstruction?.parts?.map((p) => p.text).join('\n') || '');
    return response([{ text: 'Reviewed.' }]);
  };
  const post = (body) =>
    nativeFetch(base + '/chat', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(body),
    });
  try {
    const status = await (await nativeFetch(base + '/chat/status')).json();
    assert.equal(status.lyricContextVersion, 1);
    assert.equal(status.progressView, true);
    const id = crypto.randomBytes(32).toString('hex');
    const res = await post({
      message: 'Review the draft in the page context.',
      request_id: id,
      task: { domain: 'lyrics', phase: 'edit' },
      lyric_context: context,
    });
    const body = await res.json();
    assert.equal(res.status, 200, JSON.stringify(body).slice(0, 300));
    assert.deepEqual(body.task.lyric_context, lyricContext(context), 'held in the signed task');
    assert.ok(systems[0].includes('PAGE CONTEXT'), 'the writer is shown the page context');
    assert.ok(systems[0].includes(document));
    assert.ok(
      systems[0].includes(BRIEF.trim()) && systems[0].includes(NOTE),
      'the drawn brief and section note reach the writer'
    );
    assert.ok(
      !/ACTIVE TASK[^\n]*lyric_context/.test(systems[0]),
      'the context is its own block, not repeated inside the task JSON'
    );
    const refused = await post({
      message: 'Swap the context.',
      request_id: crypto.randomBytes(32).toString('hex'),
      history: body.history,
      workspace: body.workspace,
      task: body.task,
      sig: body.sig,
      lyric_context: { ...context, brief: OTHER_BRIEF },
    });
    assert.equal(refused.status, 400, 'a continuation may not swap in another brief');
    assert.equal(
      (await refused.json()).code,
      'LYRIC_CONTEXT',
      'the swapped context is refused as a context error'
    );
    const view = await (await nativeFetch(`${base}/chat/jobs/${id}?view=progress`)).json();
    assert.equal(view.view, 'progress');
    assert.equal(view.state, 'completed');
    assert.equal(view.stage, 'finished');
    assert.equal(view.response, undefined, 'the progress view is never the result');
  } finally {
    globalThis.fetch = nativeFetch;
    server.close();
    server.closeAllConnections();
    fs.rmSync(dir, { recursive: true, force: true });
  }
  // Stages read off a receipt that is still running.
  const running = (history, progress = null) =>
    progressView({
      request_id: 'c'.repeat(64),
      state: 'pending',
      created_at: 1,
      updated_at: 2,
      checkpoint: { history },
      progress,
    });
  const call = (name) => ({ role: 'model', parts: [{ functionCall: { name, args: {} } }] });
  assert.equal(running([]).stage, null);
  assert.equal(running([call('lyric_sweep')]).stage, 'planning');
  assert.equal(running([call('lyric_sweep'), call('lyric_plan')]).stage, 'drafting');
  assert.equal(running([call('lyric_plan'), call('lyric_screen')]).stage, 'drafting');
  assert.equal(running([call('lyric_plan'), call('lyric_grade')]).stage, 'checking');
  const kitchen = running([call('lyric_revise')], {
    status: 'proposing',
    round: 2,
    accepted_lines: SONG,
  });
  assert.deepEqual([kitchen.stage, kitchen.round, kitchen.accepted_lines], ['revising', 2, 2]);
});

// THE MODEL PICKER (owner ruling 2026-11-20). Any visitor may pick the chat
// model and the lyric writer's model, each from the priced list. The status
// publishes that list with prices; a pick reaches Google's URL (chat) or the
// request's execution context (writer, read by python_bridge.js); a request
// with no pick runs the deployment's own; anything else is refused before a
// model is called.
test('the model picker: priced list on status, picks reach the turn, unknown picks never sent', async () => {
  const { PRICING, PICKER_MODELS, DEFAULT_MODEL } = await import('./gemini_agent.js');
  const { requestContext } = await import('./execution_context.js');
  const router = await createChatRouter({
    buildServer: buildRealServer,
    Client,
    InMemoryTransport,
    apiKey: 'offline',
    model: DEFAULT_MODEL,
    limits: { ...CHAT_LIMITS, perIpPerMinute: 1000, perIpPerHour: 1000 },
    turnLimits: { ...LIMITS, maxSteps: 2 },
  });
  const app = express();
  app.use(express.json({ limit: '2mb' }));
  app.use(router);
  const server = app.listen(0, '127.0.0.1');
  await once(server, 'listening');
  const base = `http://127.0.0.1:${server.address().port}`;
  const sent = [];
  globalThis.fetch = async (url) => {
    sent.push({ url: String(url), writer: requestContext()?.proposerModel ?? null });
    return response([{ text: 'Here you go.' }]);
  };
  const post = (extra) =>
    nativeFetch(base + '/chat', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({
        message: 'Show me a stock recipe.',
        task: { domain: 'recipe', phase: 'browse' },
        ...extra,
      }),
    });
  try {
    const status = await (await nativeFetch(base + '/chat/status')).json();
    assert.equal(status.model, DEFAULT_MODEL);
    assert.equal(status.writerModel, process.env.LYRIC_PROPOSER_MODEL);
    assert.deepEqual(
      status.models,
      PICKER_MODELS.map((id) => ({ id, pricePer1M: PRICING[id] }))
    );
    assert.deepEqual(PICKER_MODELS, Object.keys(PRICING), 'every priced model, and only those');

    const plain = await post({});
    const plainBody = await plain.json();
    assert.equal(plain.status, 200, JSON.stringify(plainBody).slice(0, 300));
    assert.equal(plainBody.model, DEFAULT_MODEL);
    assert.equal(plainBody.writer_model, status.writerModel);
    assert.match(sent.at(-1).url, new RegExp(`/models/${DEFAULT_MODEL}:generateContent$`));
    assert.equal(sent.at(-1).writer, status.writerModel);

    const picked = await post({ model: 'gemini-4-neon', writer_model: 'gemini-2.5-flash-lite' });
    const pickedBody = await picked.json();
    assert.equal(picked.status, 200, JSON.stringify(pickedBody).slice(0, 300));
    assert.equal(pickedBody.model, 'gemini-4-neon');
    assert.equal(pickedBody.writer_model, 'gemini-2.5-flash-lite');
    assert.ok(sent.length > 1);
    assert.match(sent.at(-1).url, /\/models\/gemini-4-neon:generateContent$/);
    assert.equal(sent.at(-1).writer, 'gemini-2.5-flash-lite');

    const calls = sent.length;
    for (const bad of [
      { model: 'gemini-9-imaginary' },
      { writer_model: 'gemini-2.5-pro' },
      { model: '../../models/gemini-4-neon' },
      { model: 'toString' },
      { writer_model: 7 },
    ]) {
      const refused = await post(bad);
      const refusal = await refused.json();
      assert.equal(refused.status, 400, JSON.stringify(bad));
      assert.equal(refusal.code, 'UNKNOWN_MODEL');
      assert.deepEqual(refusal.models, PICKER_MODELS);
    }
    assert.equal(sent.length, calls, 'a refused pick never reaches a model');
  } finally {
    globalThis.fetch = nativeFetch;
    server.close();
    server.closeAllConnections();
  }
});

// THE STAGES OF A NEW SONG, IN THE ORDER THE SESSION ENFORCES: sweep, plan,
// word-check, grade, revise. The page shows the stage the last lyric tool on
// record names. The word-check follows the plan, while the lines are being
// written to it, so it reads as drafting; before the plan there is only the
// sweep.
test('the progress view names each stage of a new song in the order its calls come', async () => {
  const { progressView } = await import('./job_store.js');
  const call = (name) => ({ role: 'model', parts: [{ functionCall: { name, args: {} } }] });
  const order = [
    ['lyric_sweep', 'planning'],
    ['lyric_plan', 'drafting'],
    ['lyric_screen', 'drafting'],
    ['lyric_grade', 'checking'],
    ['lyric_revise', 'revising'],
  ];
  const record = (history, state = 'pending') => ({
    request_id: 'c'.repeat(64),
    state,
    created_at: 1,
    updated_at: 2,
    checkpoint: { history },
  });
  const history = [];
  for (const [tool, stage] of order) {
    history.push(call(tool));
    const view = progressView(record([...history]));
    assert.deepEqual([view.tool, view.stage], [tool, stage], `after ${tool}`);
    // The last tool on record names the stage, whatever came before it.
    assert.equal(progressView(record([call(tool)])).stage, stage, `${tool} alone`);
  }
  assert.equal(progressView(record(history, 'completed')).stage, 'finished');
});

// ONE STAGE PER RECEIPT, WHICHEVER SIDE READS IT. The page reads the stage off
// a full receipt itself when the server sends no progress view (an earlier
// server), with its own copy of the mapping (src/app.js _chatStageOf). Both
// copies must name the same stage for every lyric tool the service registers,
// for a name that is not one, and with or without the kitchen's progress.
test("the page's own stage reading matches the server's progress view for every lyric tool", async () => {
  const { progressView } = await import('./job_store.js');
  const { LYRIC_TOOL_SCHEMAS } = await import('./lyric_tools.js');
  const page = browser().context._chatProgressOf;
  assert.equal(typeof page, 'function');
  const call = (name) => ({ role: 'model', parts: [{ functionCall: { name, args: {} } }] });
  const tools = Object.keys(LYRIC_TOOL_SCHEMAS);
  assert.ok(tools.length > 0);
  for (const tool of [...tools, 'not_a_lyric_tool', null])
    for (const progress of [null, { status: 'proposing', round: 1, accepted_lines: [] }])
      for (const state of ['pending', 'completed']) {
        const record = {
          request_id: 'c'.repeat(64),
          state,
          created_at: 1,
          updated_at: 2,
          checkpoint: { history: tool ? [call(tool)] : [] },
          progress,
        };
        const server = progressView(record);
        const shown = page(record);
        assert.equal(shown.stage, server.stage, `${tool} ${state} ${progress ? 'kitchen' : ''}`);
        assert.equal(shown.tool, server.tool);
        // A server view passes through the page unchanged in its stage.
        assert.equal(page(server).stage, server.stage);
      }
});

test('recipe task excludes lyric instructions and declarations and rejects wrong-family dispatch', async () => {
  const bodies = [];
  let executed = 0;
  globalThis.fetch = async (_url, req) => {
    bodies.push(JSON.parse(req.body));
    return bodies.length === 1
      ? response([fc('lyric_revise')])
      : response([{ text: WRONG_FAMILY_SONG }]);
  };
  try {
    const out = await runTurn({
      ...opts,
      task: task('recipe'),
      callTool: async () => {
        executed++;
        return {};
      },
    });
    assert.equal(executed, 0);
    assert.match(out.calls[0].error, /outside the active recipe task/);
    for (const body of bodies) {
      const text = body.systemInstruction.parts[0].text;
      assert.doesNotMatch(text, /Lyrics instructions|Nothing skips a step|sweep, then screen/);
      assert.ok(body.tools[0].functionDeclarations.every((d) => !d.name.startsWith('lyric_')));
    }
  } finally {
    globalThis.fetch = nativeFetch;
  }
});

test('a recipe task offers no format, the host format is the one sent, and a wrong-family refusal names the next step', async () => {
  // The real connector declares `format` on the recipe tools; the shared test
  // surface does not, so this one does, or the absence would prove nothing.
  const fmt = { type: 'string', enum: ['rich', 'tags', 'prose', 'compact'] };
  const withFormat = {
    ...surface,
    declarations: surface.declarations.map((d) =>
      d.name === 'start_recipe'
        ? {
            ...d,
            parameters: {
              type: 'object',
              properties: { traditions: { type: 'array' }, format: fmt },
              required: ['traditions', 'format'],
            },
          }
        : d
    ),
  };
  const bodies = [];
  const sent = [];
  globalThis.fetch = async (_url, req) => {
    bodies.push(JSON.parse(req.body));
    if (bodies.length === 1)
      return response([
        fc('lyric_revise'),
        fc('start_recipe', { traditions: ['x'], format: 'prose' }),
      ]);
    return response([{ text: 'done' }]);
  };
  try {
    const out = await runTurn({
      ...opts,
      surface: withFormat,
      task: { ...task('recipe'), format: 'tags' },
      callTool: async (name, args) => {
        sent.push([name, args.format]);
        return {
          content: [
            { type: 'text', text: JSON.stringify({ recipe: 'r', workspace: { cards: [1] } }) },
          ],
        };
      },
    });
    const start = bodies[0].tools[0].functionDeclarations.find((d) => d.name === 'start_recipe');
    assert.ok(start && !('format' in start.parameters.properties), 'format is not offered');
    assert.deepEqual(start.parameters.required, ['traditions']);
    assert.ok('traditions' in start.parameters.properties, 'the other fields stay');
    assert.deepEqual(
      sent,
      [['start_recipe', 'tags']],
      "the host's format, not 'rich' or the model's"
    );
    // The model asked for prose anyway: it is told which format it got, inside
    // the one JSON payload, so the workspace is still stripped from what it reads.
    const told = bodies[1].contents
      .flatMap((c) => c.parts || [])
      .find((p) => p.functionResponse?.name === 'start_recipe')?.functionResponse.response;
    assert.match(
      told?.format_note || '',
      /format "prose" is not offered in this chat; the recipe was rendered tags/
    );
    assert.equal(told.recipe, 'r');
    assert.ok(!('workspace' in told) && !('presentation' in told), 'still the one-payload path');
    const refusal = out.calls.find((c) => c.name === 'lyric_revise').error;
    assert.match(refusal, /outside the active recipe task\. This task's tools are start_recipe;/);
    assert.match(refusal, /lyrics need a Lyrics task, which the user starts\./);
  } finally {
    globalThis.fetch = nativeFetch;
  }
});

test('a lyrics task refusing a recipe tool names its own tools and the Recipe task', async () => {
  let count = 0;
  globalThis.fetch = async () =>
    ++count === 1 ? response([fc('start_recipe')]) : response([{ text: 'ok' }]);
  try {
    const out = await runTurn({ ...opts, task: task('lyrics') });
    const refusal = out.calls[0].error;
    assert.match(refusal, /outside the active lyrics task\. This task's tools are lyric_/);
    assert.doesNotMatch(refusal, /tools are[^;]*start_recipe/);
    assert.match(refusal, /a recipe needs a Recipe task, which the user starts\./);
  } finally {
    globalThis.fetch = nativeFetch;
  }
});

test('certified delivery uses the exact authoritative artifact and binds full draft digest', async () => {
  const draft = CERTIFIED;
  const text = '[VERSE]\n' + draft.join('\n') + '\n[FINISHED]';
  let count = 0;
  globalThis.fetch = async () =>
    ++count === 1
      ? response([fc('lyric_revise', { seed: 16, draft })])
      : response([{ text: UNGRADED_SONG }]);
  try {
    const out = await runTurn({
      ...opts,
      task: newSong(draft),
      callTool: async () => ({
        content: [
          {
            type: 'text',
            text: JSON.stringify({
              exit_code: 0,
              certified: true,
              status: 'finished_clean',
              presentation_text: text,
              final_draft: draft,
              draft_fp: '123456789a',
              final_draft_sha256: sha(JSON.stringify(draft)),
            }),
          },
        ],
      }),
    });
    assert.equal(count, 1, 'no model gets to replace the completed deliverable');
    assert.equal(out.reply, text);
    assert.equal(out.stopped, null);
    assert.equal(out.completion.delivery_sha256, sha(text));
    assert.equal(out.completion.final_draft_sha256, sha(JSON.stringify(draft)));
    assert.equal(out.artifact.final_draft_sha256, out.completion.final_draft_sha256);
  } finally {
    globalThis.fetch = nativeFetch;
  }
});

test('parked verdict defeats a later model finished claim and a later request cannot reuse an old pass', async () => {
  let count = 0;
  globalThis.fetch = async () =>
    ++count === 1
      ? response([fc('lyric_revise', { seed: 16, draft: [OLD_LINE] })])
      : response([{ text: 'Finished and fully verified: changed words' }]);
  try {
    const out = await runTurn({
      ...opts,
      task: newSong([OLD_LINE]),
      callTool: async () => ({
        content: [
          {
            type: 'text',
            text: JSON.stringify({
              exit_code: 3,
              certified: false,
              status: 'parked',
              presentation_text: `[VERSE]\n${OLD_LINE}`,
              final_draft: [OLD_LINE],
            }),
          },
        ],
      }),
    });
    assert.equal(out.reply, `[VERSE]\n${OLD_LINE}`);
    assert.equal(out.stopped, 'LYRICS_UNFINISHED');
    assert.equal(out.completion, null);
    const previous = {
      ...task('lyrics'),
      artifact: {
        text: PRIOR_LINE,
        final_draft: [PRIOR_LINE],
        certified: true,
        draft_fp: '123',
        status: 'finished_clean',
      },
    };
    globalThis.fetch = async () => response([{ text: 'I made your changes.' }]);
    const changed = await runTurn({ ...opts, task: previous, userText: 'Change every line.' });
    assert.equal(changed.completion, null);
    assert.equal(changed.artifact.certified, false);
  } finally {
    globalThis.fetch = nativeFetch;
  }
});

test('an unfinished grade reaches the page as its rendered song and title; a later attempt with no draft keeps it', async () => {
  const draft = SONG;
  const render = '[VERSE — 2 lines — 2 bars of 6/8]\n' + draft.join('\n');
  const stamp = '[GRADED — seed 16 — exit 3, coverage complete — 0 banned pair(s)]';
  const graded = {
    content: [
      { type: 'text', text: `${render}\n\n${stamp}` },
      {
        type: 'text',
        text: JSON.stringify({
          exit_code: 3,
          certified: false,
          measurement_status: 'graded',
          ...gradeFields(draft, { title: TITLE }),
          status: 'graded',
        }),
      },
    ],
  };
  const calls = [
    fc('lyric_grade', { seed: 16, title: TITLE, draft }),
    fc('lyric_revise', { seed: 16, draft }),
    { text: 'The revision failed.' },
  ];
  let count = 0;
  globalThis.fetch = async () => response([calls[Math.min(count++, calls.length - 1)]]);
  try {
    const out = await runTurn({
      ...opts,
      surface: {
        ...surface,
        declarations: [...surface.declarations, { name: 'lyric_grade', parameters: {} }],
      },
      limits: { ...opts.limits, maxSteps: 4 },
      task: newSong(draft, { request: { title: TITLE }, graded: false }),
      callTool: async (name) =>
        name === 'lyric_grade'
          ? graded
          : { isError: true, content: [{ type: 'text', text: 'KITCHEN: the proposer failed' }] },
    });
    assert.equal(out.artifact.text, `${render}\n\n${stamp}`, 'the song under its headers, stamped');
    assert.equal(out.artifact.title, TITLE, 'the title the run declared travels with it');
    assert.deepEqual(out.artifact.final_draft, draft, 'the accepted draft survives the failure');
    assert.equal(out.artifact.certified, false);
    assert.equal(out.artifact.interim, true);
    assert.equal(out.artifact.last_attempt.tool, 'lyric_revise');
    assert.match(out.artifact.last_attempt.error, /proposer failed/);
    assert.equal(out.completion, null);
    assert.equal(
      out.reply,
      'This song has no certified final deliverable yet.',
      'an interim render is never the delivered song'
    );
  } finally {
    globalThis.fetch = nativeFetch;
  }
});

test('missing, blocked, empty and malformed candidates never persist an empty model turn', async () => {
  try {
    for (const json of [
      { promptFeedback: { blockReason: 'SAFETY' } },
      { candidates: [] },
      { candidates: [{}] },
      { candidates: [{ content: { parts: [] } }] },
      { candidates: [{ content: { parts: [null, {}] } }] },
      { candidates: [{ finishReason: 'MALFORMED_FUNCTION_CALL', content: { parts: [] } }] },
    ]) {
      globalThis.fetch = async () => ({
        ok: true,
        status: 200,
        json: async () => ({ ...json, usageMetadata }),
      });
      const out = await runTurn({ ...opts, task: task('lyrics') });
      assert.ok(out.stopped);
      assert.equal(out.completion, null);
      assert.ok(out.history.every((c) => c.role !== 'model' || c.parts.length > 0));
    }
  } finally {
    globalThis.fetch = nativeFetch;
  }
});

test('canonical brief, accepted instructions, current plan and step history survive pruning', async () => {
  const t = {
    ...task('lyrics'),
    turns: 20,
    instructions: [ACCEPTED_INSTRUCTION],
    plan: { id: 'unique-plan', detail: 'only plan' },
    completedSteps: ['lyric_sweep', 'lyric_plan', 'lyric_screen'],
  };
  const history = [
    { role: 'user', parts: [{ text: 'original' }] },
    { role: 'model', parts: [{ text: 'x'.repeat(220000) }] },
    { role: 'user', parts: [{ text: 'continue' }] },
    { role: 'model', parts: [{ text: 'recent' }] },
  ];
  assert.ok(
    !history.some((h) => h.parts.some((part) => part.text.includes(ACCEPTED_INSTRUCTION))),
    'PREMISE: the drawn instruction must not already sit in the carried history'
  );
  let body;
  globalThis.fetch = async (_url, req) => {
    body = JSON.parse(req.body);
    return response([{ text: 'working' }]);
  };
  try {
    const out = await runTurn({
      ...opts,
      task: t,
      history,
      userText: 'Continue.',
      limits: { ...opts.limits, pruneFolded: true, pruneKeepTurns: 1, pruneMaxBytes: 200000 },
    });
    assert.equal(out.task.turns, 21);
    assert.ok(JSON.stringify(out.history).length < 200000);
    const system = body.systemInstruction.parts[0].text;
    for (const kept of [t.brief, ACCEPTED_INSTRUCTION, 'unique-plan', 'only plan'])
      assert.ok(system.includes(kept));
    assert.doesNotMatch(system, /no successful lyric_sweep/);
  } finally {
    globalThis.fetch = nativeFetch;
  }
});

test('quota retries do not consume transient retries in a mixed response sequence', async () => {
  const statuses = [429, 429, 503, 503, 200];
  let requests = 0;
  globalThis.fetch = async () => {
    const status = statuses[requests++];
    return status === 200
      ? response([{ text: 'done' }])
      : {
          ok: false,
          status,
          headers: { get: () => '0' },
          json: async () => ({ error: { message: 'busy' } }),
        };
  };
  try {
    const out = await runTurn({
      ...opts,
      retries: 3,
      retryStatuses: [500, 502, 503],
      rateLimit: { retries: 2, backoffMs: [0, 0], maxTotalWaitMs: 0 },
    });
    assert.equal(requests, 5);
    assert.equal(out.reply, 'done');
    assert.equal(out.usage.retries, 4);
    assert.equal(out.usage.providerAttempts, 5);
  } finally {
    globalThis.fetch = nativeFetch;
  }
});

test('catalog run identity uses the chosen form and every selector alongside the explicit mandate', () => {
  const counts = [
    { path: '1.1', count: 2 },
    { path: '1.1.1', count: 3 },
  ];
  const selected = { catalog_form: 'strophic-with-refrain', catalog_counts: counts, groups: '1,2' };
  for (const base of [selected, { ...selected, seed: 10 }]) {
    const key = runKeyOf(base);
    assert.equal(_agentInternals.stateKey(base), key);
    const equivalent = { ...base, catalog_variant: 0, catalog_counts: [...counts].reverse() };
    assert.equal(runKeyOf(equivalent), key);
    const draft = THREE;
    assert.equal(
      reviseRepeatKey('lyric_revise', { draft, ...base }),
      reviseRepeatKey('lyric_revise', { draft, ...equivalent })
    );
    const parked = _agentInternals.carryState(
      null,
      'lyric_revise',
      { ...base, groups: undefined },
      {
        exit_code: 3,
        final_draft: draft,
        loop_unresolved_lines: [1],
        catalog_form: { rhyme_mandate: { groups: '1,2', returns: '2,3' } },
      },
      surface
    );
    assert.deepEqual(parkedChangeable(parked), [1, 2, 3]);
    const decl = declarationsOf(base);
    assert.equal(Object.hasOwn(decl, 'form'), false);
    assert.deepEqual(movedDeclarations(decl, equivalent), []);
    const held = _agentInternals.carryState(
      null,
      'lyric_revise',
      base,
      {
        status: 'interrupted',
        checkpoint: 'journal',
        final_draft: [ONE_LINE],
      },
      surface
    );
    for (const changed of [
      { catalog_form: 'modified-strophic' },
      { catalog_variant: 1 },
      { catalog_counts: [{ path: '1.1', count: 3 }, counts[1]] },
      { groups: '2,3' },
    ]) {
      const args = { ...base, ...changed };
      assert.notEqual(runKeyOf(args), key);
      assert.ok(movedDeclarations(decl, args).length);
      assert.match(wanderRefusal(held, 'lyric_revise', args), /different|same seed or mandate/);
    }
  }
  assert.equal(runKeyOf({ seed: 10 }), 'seed:10');
  assert.equal(runKeyOf({ groups: '1,2' }), 'mandate:[null,"1,2",null,null,null]');
  // REPINNED 2026-12-08: a seeded run that names no shape records none
  // (run_store.js declarationsOf), so its continuations plan the shape its
  // seed draws; ~~`.form, 'open'`~~ re-planned them as the built-in `open`.
  assert.equal(Object.hasOwn(declarationsOf({ seed: 10 }), 'form'), false);
  assert.equal(declarationsOf({ seed: 10, form: 'open' }).form, 'open');
});

test('the website binds the selected catalog to a creation sweep and edit review', async () => {
  for (const phase of ['create', 'edit']) {
    const selected =
      phase === 'create'
        ? {
            catalog_form: 'chorus-first',
            catalog_variant: 0,
            catalog_counts: [{ path: '1.2', count: 1 }],
          }
        : { catalog_form: 'couplet', catalog_variant: 1 };
    const sent = [];
    let hop = 0;
    const tools = phase === 'create' ? ['lyric_sweep'] : ['lyric_recover', 'lyric_check'];
    const draft = SONG;
    globalThis.fetch = async () => {
      const name = tools[hop++];
      const args =
        name === 'lyric_sweep'
          ? {
              seed_from: 31,
              count: 1,
              form: 'open',
              draw: ['lines', 'relation', 'functions', 'melody'],
            }
          : { catalog_form: 'strophic', catalog_counts: [{ path: '1.1', count: 5 }] };
      return response(name ? [fc(name, args)] : [{ text: 'Done.' }]);
    };
    try {
      const parameters = {
        type: 'object',
        properties: {
          lines: {},
          lines_text: {},
          catalog_form: {},
          catalog_variant: {},
          catalog_counts: {},
        },
      };
      await runTurn({
        ...opts,
        surface: { ...surface, declarations: tools.map((name) => ({ name, parameters })) },
        task: {
          ...task('lyrics'),
          phase,
          lyric_context: {
            version: 1,
            ...(phase === 'edit' ? { intent: 'review' } : {}),
            document: draft.join('\n'),
            notes: [],
            declarations: selected,
          },
        },
        callTool: async (name, args) => {
          sent.push({ name, args });
          const verdict =
            name === 'lyric_recover'
              ? { exit_code: 3, lines: draft, mandate: {} }
              : name === 'lyric_sweep'
                ? { exit_code: 0, accepted_shown: [31] }
                : { exit_code: 0 };
          return { content: [{ type: 'text', text: JSON.stringify(verdict) }] };
        },
      });
    } finally {
      globalThis.fetch = nativeFetch;
    }
    assert.deepEqual(
      sent.map((t) => t.name),
      tools
    );
    for (const { args } of sent) {
      assert.equal(args.catalog_form, selected.catalog_form);
      assert.equal(args.catalog_variant, selected.catalog_variant);
      assert.deepEqual(args.catalog_counts, selected.catalog_counts);
      assert.equal(args.form, undefined);
    }
  }
});

// THE LINES SENT FOR CHECKING ARE THE LINES THE WRITER TYPED (the owner's
// ruling of 29 Nov 2026 on the front-door faults). In a conversation about
// lyrics the visitor supplied, the website's model types the lines it sends to
// the checking tools, lyric_recover and lyric_check. A line it changed, swapped,
// repeated or left out was checked as if the visitor had written it. Now the
// lines sent must be lines the visitor typed, in the order typed with none
// left out between them, or a song the service already holds for this
// conversation; otherwise nothing is run and the turn stops and says which
// line differs. The rows are drawn lines (TYPED, above).
const TYPED_MESSAGE = `Check these lyrics, please:\n\n[VERSE]\n  ${TYPED[0]}\n${TYPED[1]}\t\n\n${TYPED[2]}`;
async function typedTurn(script, { userText = TYPED_MESSAGE, taskFields = {}, lyric = null } = {}) {
  const parameters = {
    type: 'object',
    properties: { lines: {}, lines_text: {}, groups: {}, draft: {}, draft_text: {} },
  };
  const ran = [];
  let hop = 0;
  globalThis.fetch = async () => {
    const step = script[hop++];
    return response(step ? step.map(([name, args]) => fc(name, args)) : [{ text: 'Done.' }]);
  };
  try {
    const out = await runTurn({
      ...opts,
      userText,
      lyric,
      limits: { ...opts.limits, maxSteps: 4 },
      surface: {
        ...surface,
        declarations: ['lyric_recover', 'lyric_check', 'lyric_revise'].map((name) => ({
          name,
          parameters,
        })),
      },
      task: { ...task('lyrics'), phase: 'edit', ...taskFields },
      callTool: async (name, args) => {
        ran.push({ name, lines: args.lines ?? args.lines_text ?? args.draft ?? args.draft_text });
        const lines = Array.isArray(args.lines) ? args.lines : TYPED;
        const verdict =
          name === 'lyric_recover'
            ? { exit_code: 0, lines, mandate: {} }
            : { exit_code: 0, final_draft: args.lines ?? args.draft ?? TYPED };
        return { content: [{ type: 'text', text: JSON.stringify(verdict) }] };
      },
    });
    return { out, ran };
  } finally {
    globalThis.fetch = nativeFetch;
  }
}
const RETYPED_STOP = 'LINES_NOT_AS_TYPED';

test('the website runs no check on lines the visitor did not type, and says which line differs', async () => {
  // The changed row is made from the row typed: its first word is swapped for
  // a word drawn from another line that no typed row holds, so the row differs
  // in a word and not in spacing, case or marks (which the website reads past).
  const wordsIn = (line) => line.match(/[A-Za-z]+(?:'[A-Za-z]+)*/g) || [];
  const typedWords = new Set(TYPED.flatMap(wordsIn).map((w) => w.toLowerCase()));
  const swapIn = wordsIn(CHANGE_FROM).find((w) => !typedWords.has(w.toLowerCase()));
  assert.ok(
    swapIn,
    'PREMISE: the drawn line to take a word from holds only words the typed rows hold'
  );
  const [firstWord] = wordsIn(TYPED[1]);
  assert.ok(firstWord, 'PREMISE: the typed row holds a word to change');
  const CHANGED = TYPED[1].replace(firstWord, swapIn);
  assert.notEqual(
    wordsIn(CHANGED).join(' ').toLowerCase(),
    wordsIn(TYPED[1]).join(' ').toLowerCase(),
    'PREMISE: the changed row must differ from the typed row in its words'
  );
  assert.ok(
    !TYPED.some((row) => row.includes(CHANGED) || CHANGED.includes(row)),
    'PREMISE: the changed row must not be, or hold, a row that was typed'
  );
  const retyped = [TYPED[0], CHANGED, TYPED[2]];
  const cases = [
    ['a changed word, sent as one text', 'lyric_recover', { lines_text: retyped.join('\n') }, 2],
    ['a changed word, sent as rows', 'lyric_check', { lines: retyped, groups: '1,2' }, 2],
    [
      'two lines swapped',
      'lyric_check',
      { lines: [TYPED[1], TYPED[0], TYPED[2]], groups: '1,2' },
      2,
    ],
    ['a line repeated', 'lyric_check', { lines: [TYPED[0], TYPED[0], TYPED[2]], groups: '1,2' }, 2],
    ['a line left out', 'lyric_check', { lines: [TYPED[0], TYPED[2]], groups: '1,2' }, 2],
  ];
  for (const [label, name, args, line] of cases) {
    // A second call in the same hop must not run either.
    const { out, ran } = await typedTurn([
      [
        [name, args],
        ['lyric_check', { lines: TYPED, groups: '1,2' }],
      ],
    ]);
    assert.deepEqual(ran, [], label);
    assert.equal(out.stopped, RETYPED_STOP, label);
    assert.equal(out.stoppedDetail?.line, line, label);
    const refused = out.calls.filter((c) => c.not_run);
    assert.deepEqual(
      refused.map((c) => c.name),
      [name, 'lyric_check'],
      label
    );
    // Plain words to the visitor: nothing was checked, which line, and what to do.
    assert.match(out.reply, /^Nothing was checked: /, label);
    assert.match(out.reply, new RegExp(`\\bLine ${line}\\b`), label);
    assert.doesNotMatch(out.reply, /lyric_|`/, label);
  }
  // In a conversation that holds a song, the stop is sent without it (the
  // page shows a reply's words only when no song comes with it), and the
  // conversation keeps it for the next turn.
  assert.ok(
    ![HELD_A, HELD_B].some((row) => TYPED_MESSAGE.includes(row)),
    'PREMISE: a held song row must not be a line the visitor typed'
  );
  const held = { text: HELD_A, final_draft: [HELD_A] };
  const { out } = await typedTurn(
    [[['lyric_check', { lines: [TYPED[0], CHANGED], groups: '1,2' }]]],
    {
      taskFields: { artifact: held },
    }
  );
  assert.equal(out.stopped, RETYPED_STOP);
  assert.equal(out.artifact, null);
  assert.deepEqual(out.task.artifact.final_draft, held.final_draft);
  assert.match(out.reply, /^Nothing was checked: /);
});

test('the website checks lines the visitor typed, however they were spaced or split, and a song it holds', async () => {
  const runs = async (script, options) => {
    const { out, ran } = await typedTurn(script, options);
    assert.notEqual(out.stopped, RETYPED_STOP, JSON.stringify(out.stoppedDetail));
    return ran;
  };
  // The message's own words and its section marker left out; spaces at the
  // ends of rows differ from what was typed.
  let ran = await runs([
    [['lyric_check', { lines: [` ${TYPED[0]}`, `${TYPED[1]}  `, TYPED[2]], groups: '1,2' }]],
  ]);
  assert.deepEqual(
    ran.map((r) => r.name),
    ['lyric_check']
  );
  // The pasted text as typed, to recovery; then part of the song, in order.
  ran = await runs([
    [['lyric_recover', { lines_text: TYPED_MESSAGE }]],
    [['lyric_check', { lines: TYPED.slice(1), groups: '1,2' }]],
  ]);
  assert.deepEqual(
    ran.map((r) => r.name),
    ['lyric_recover', 'lyric_check']
  );
  // A song typed over two messages.
  ran = await runs([[['lyric_check', { lines: TYPED, groups: '1,2' }]]], {
    userText: TYPED[2],
    taskFields: { instructions: [`Here is a song:\n${TYPED[0]}\n${TYPED[1]}`] },
  });
  assert.deepEqual(
    ran.map((r) => r.name),
    ['lyric_check']
  );
  // The page's own document.
  ran = await runs([[['lyric_check', { lines: TYPED, groups: '1,2' }]]], {
    userText: 'Check it.',
    taskFields: {
      lyric_context: { version: 1, document: TYPED.join('\n'), notes: [], declarations: {} },
    },
  });
  assert.deepEqual(
    ran.map((r) => r.name),
    ['lyric_check']
  );
  // A song the service holds for this conversation: its writer's lines.
  const held = [HELD_A, HELD_B];
  ran = await runs([[['lyric_check', { lines: held, groups: '1,2' }]]], {
    userText: 'Check the new version.',
    taskFields: { artifact: { text: held.join('\n'), final_draft: held } },
  });
  assert.deepEqual(
    ran.map((r) => r.name),
    ['lyric_check']
  );
  // No line sent and none typed: the tool, not this comparison, answers.
  ran = await runs([[['lyric_check', { lines: ['', '  '], groups: '1,2' }]]], {
    userText: '[Chorus]',
  });
  assert.deepEqual(
    ran.map((r) => r.name),
    ['lyric_check']
  );
});

test('a website revision can resume from its carried catalog without restating the form', async () => {
  const decl = { catalog_form: 'couplet', catalog_variant: 1, writer: 'interview' };
  const lyric = {
    key: runKeyOf(decl),
    decl,
    resumable: true,
    state: 'carried-state',
    draft: SONG,
  };
  const sent = [];
  let hop = 0;
  globalThis.fetch = async () => response(hop++ === 0 ? [fc('lyric_revise')] : [{ text: 'Done.' }]);
  try {
    await runTurn({
      ...opts,
      task: task('lyrics'),
      lyric,
      writer: 'interview',
      callTool: async (name, args) => {
        sent.push({ name, args });
        return {
          content: [{ type: 'text', text: JSON.stringify({ exit_code: 3, status: 'parked' }) }],
        };
      },
    });
  } finally {
    globalThis.fetch = nativeFetch;
  }
  assert.equal(sent.length, 1);
  assert.equal(sent[0].name, 'lyric_revise');
  assert.equal(sent[0].args.catalog_form, decl.catalog_form);
  assert.equal(sent[0].args.catalog_variant, decl.catalog_variant);
  assert.equal(sent[0].args.state, lyric.state);
  assert.deepEqual(sent[0].args.draft, SONG);
});

test('per-run admission lock and revisions reject simultaneous and stale operations; input identity is immutable', () => {
  const store = new RunStore();
  const rec = store.put('seed:16', {
    run_id: 'run_fixture',
    status: 'suspended',
    draft: [ORIGINAL_LINE],
    replay_draft: [ORIGINAL_LINE],
    decl: declarationsOf({ seed: 16, max_rounds: 8, attempts: 1, backtrack: 1 }),
  });
  const release = store.acquire(rec.run_id);
  assert.equal(typeof release, 'function');
  assert.equal(store.acquire(rec.run_id), null);
  assert.match(runRefusal(rec, { run_revision: 0 }), /stale/);
  assert.match(runRefusal(rec, {}), /run_revision is required/);
  assert.match(
    runRefusal(rec, { run_revision: 1, draft: [REPLACEMENT_DRAFT] }),
    /original replay draft/
  );
  assert.equal(runRefusal(rec, { run_revision: 1, draft: [ORIGINAL_LINE] }), null);
  assert.equal(movedDeclarations(rec.decl, { attempts: 2 })[0].field, 'attempts');
  assert.equal(movedDeclarations(rec.decl, { fallback: 'high' })[0].field, 'fallback');
  release();
  assert.equal(typeof store.acquire(rec.run_id), 'function');
  assert.equal(store.put('seed:16', rec).revision, 2);
});

test('run cache pressure cannot evict an active record or reuse an earlier revision', () => {
  const store = new RunStore({ cap: 1 });
  let rec = store.put('seed:1', { status: 'suspended', draft: [ORIGINAL_LINE] });
  rec = store.put('seed:1', { ...rec, draft: [ACCEPTED_DRAFT] });
  assert.equal(rec.revision, 2);
  const release = store.acquire(rec.run_id);
  try {
    store.put('seed:2', { draft: [RUN_LINES[0]] });
    assert.equal(store.size(), 1, 'pressure still respects the cache count bound');
    assert.equal(store.byId(rec.run_id), rec, 'the active operation retains its record');
    const completed = store.put('seed:1', { ...rec, draft: [RUN_LINES[1]] });
    assert.equal(completed.revision, 3);
    assert.match(runRefusal(completed, { run_revision: 1 }), /stale/);
    assert.match(runRefusal(completed, { run_revision: 2 }), /stale/);
  } finally {
    release();
  }
  store.put('seed:3', { draft: [RUN_LINES[2]] });
  assert.equal(store.byId(rec.run_id), null, 'released records remain normally evictable');
});

test('run TTL cannot erase an in-flight revision but still expires released records', () => {
  let now = 0;
  const store = new RunStore({ ttlMs: 10, now: () => now });
  let rec = store.put('seed:1', { status: 'suspended', draft: [ORIGINAL_LINE] });
  rec = store.put('seed:1', rec);
  const release = store.acquire(rec.run_id);
  try {
    now = 11;
    assert.equal(store.byId(rec.run_id), rec);
    const completed = store.put('seed:1', { ...rec, draft: [RUN_LINES[3]] });
    assert.equal(completed.revision, 3);
    assert.match(runRefusal(completed, { run_revision: 1 }), /stale/);
  } finally {
    release();
  }
  now = 22;
  assert.equal(store.byId(rec.run_id), null);
});

test('largest carried ASCII, escaped and multibyte receipts complete durably without a global latch', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'chat-capacity-'));
  try {
    const store = new JobStore(dir);
    for (const text of ['x'.repeat(1410000), '"'.repeat(700000), '愛'.repeat(470000)]) {
      const request_id = crypto.randomBytes(32).toString('hex');
      const envelope = {
        history: [{ role: 'user', parts: [{ text }] }],
        workspace: null,
        sig: 'fixture',
      };
      store.begin(request_id, { request_id, message: 'continue', ...envelope });
      store.checkpoint(request_id, envelope);
      store.checkpoint(request_id, { accepted_lines: [ONE_LINE], journal: 'j'.repeat(500000) });
      const finished = { ...envelope, lyric: { final_draft: [ONE_LINE] } };
      store.checkpoint(request_id, { ...finished, worker_progress_superseded: true });
      store.complete(request_id, 200, { reply: 'complete', ...finished });
      assert.equal(store.get(request_id).state, 'completed');
      assert.equal(store.failure, null);
    }
    const restarted = new JobStore(dir);
    assert.equal(restarted.records.size, 3);
    assert.equal(restarted.failure, null);
    const id = crypto.randomBytes(32).toString('hex');
    store.begin(id, { request_id: id, message: 'small' });
    let err;
    try {
      store.complete(id, 200, { reply: 'x'.repeat(9 * 1024 * 1024) }); // RESPONSE_BYTES, ~~4~~ 9 MiB since 2026-10-04
    } catch (e) {
      err = e;
    }
    assert.equal(err.code, 'JOB_PAYLOAD_TOO_LARGE');
    store.failedCompletion(id, err);
    assert.equal(store.failure, null);
    assert.equal(store.get(id).state, 'interrupted');
    const next = crypto.randomBytes(32).toString('hex');
    assert.equal(store.begin(next, { request_id: next, message: 'another' }).created, true);
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

function browser(
  saved = new Map(),
  fetchImpl = async () => {
    throw Error('offline');
  }
) {
  const nodes = new Map();
  const element = () => ({
    children: [],
    hidden: false,
    value: '',
    innerHTML: '',
    disabled: false,
    classList: { toggle() {} },
    appendChild(n) {
      this.children.push(n);
    },
    addEventListener(name, fn) {
      this['on' + name] = fn;
    },
    focus() {},
    remove() {},
    get firstElementChild() {
      return element();
    },
  });
  for (const id of [
    'chat-log',
    'chat-panel',
    'chat-dock',
    'chat-input',
    'chat-send',
    'chat-domain',
  ])
    nodes.set(id, element());
  nodes.get('chat-domain').value = 'lyrics';
  const copied = [];
  const context = vm.createContext({
    window: {},
    document: { getElementById: (id) => nodes.get(id), createElement: element },
    localStorage: { getItem: (k) => saved.get(k) ?? null, setItem: (k, v) => saved.set(k, v) },
    crypto: crypto.webcrypto,
    Uint8Array,
    AbortController,
    Date,
    setTimeout,
    clearTimeout,
    fetch: fetchImpl,
    esc: String,
    RECIPE_CHAR_CEILING: 1000,
    copyToClipboard(text) {
      copied.push(text);
    },
  });
  const src = fs.readFileSync(new URL('../src/app.js', import.meta.url), 'utf8');
  vm.runInContext(
    src.slice(src.indexOf('const CHAT_BACKEND ='), src.indexOf('// Reveal the dock')) +
      '\nglobalThis.ui={chatState,_chatSubmit,_chatReset,_chatRecover,_chatLoad,_chatReceive,_chatRenderReply};',
    context
  );
  return { ui: context.ui, nodes, saved, context, copied };
}

// THE MODEL PICKER ON THE PAGE. The two selects are filled from the status
// reply (uiFillModels in src/workbench.js), with the service's own model as
// an unsent default; a send carries whatever the visitor picked.
test('shipped UI fills the model picker from status and sends the picked models', async () => {
  for (const [model, writer] of [
    ['gemini-4-neon', 'gemini-2.5-flash-lite'],
    ['', ''],
  ]) {
    let body;
    const b = browser(new Map(), async (_url, req) => {
      body = JSON.parse(req.body);
      return {
        json: async () => ({
          reply: 'ok',
          history: [],
          workspace: null,
          sig: 'signed',
          task: task('recipe'),
        }),
        headers: { get: () => null },
      };
    });
    b.nodes.set('chat-model', { value: model });
    b.nodes.set('chat-writer-model', { value: writer });
    b.nodes.get('chat-domain').value = 'recipe';
    b.nodes.get('chat-input').value = 'A stock recipe, please';
    await b.ui._chatSubmit({ preventDefault() {} });
    assert.equal(body.model, model || undefined);
    assert.equal(body.writer_model, writer || undefined);
  }

  const src = fs.readFileSync(new URL('../src/workbench.js', import.meta.url), 'utf8');
  const fill = src.slice(
    src.indexOf('const UI_MODEL_STORAGE'),
    src.indexOf('async function uiCheckAI')
  );
  const nodes = new Map();
  const select = () => ({
    options: [],
    value: '',
    replaceChildren(...options) {
      this.options = options;
    },
  });
  nodes.set('chat-models', { hidden: true });
  nodes.set('chat-model', select());
  nodes.set('chat-writer-model', select());
  const saved = new Map([
    [
      'codex-chat-models-v1',
      JSON.stringify({ model: 'gemini-4-neon', writer_model: 'gone-model' }),
    ],
  ]);
  const context = vm.createContext({
    $ui: (id) => nodes.get(id),
    document: { createElement: () => ({}) },
    localStorage: { getItem: (k) => saved.get(k) ?? null, setItem: (k, v) => saved.set(k, v) },
  });
  vm.runInContext(fill + '\nglobalThis.fill = uiFillModels;', context);
  const models = [
    { id: 'gemini-4-neon', pricePer1M: { input: 3, output: 15 } },
    { id: 'gemini-2.5-flash-lite', pricePer1M: { input: 0.1, output: 0.4 } },
  ];
  context.fill({ model: 'gemini-3.1-flash-lite', writerModel: 'gemini-3.5-flash-lite', models });
  const chat = nodes.get('chat-model');
  const writerSelect = nodes.get('chat-writer-model');
  assert.equal(nodes.get('chat-models').hidden, false);
  assert.deepEqual(
    chat.options.map((o) => [o.value, o.textContent]),
    [
      ['', 'Default (gemini-3.1-flash-lite)'],
      ['gemini-4-neon', 'gemini-4-neon ($3 / $15)'],
      ['gemini-2.5-flash-lite', 'gemini-2.5-flash-lite ($0.1 / $0.4)'],
    ]
  );
  assert.equal(writerSelect.options[0].textContent, 'Default (gemini-3.5-flash-lite)');
  assert.equal(chat.value, 'gemini-4-neon', 'a remembered model that is still offered');
  assert.equal(
    writerSelect.value,
    '',
    'a remembered model no longer offered falls back to the default'
  );
  writerSelect.value = 'gemini-2.5-flash-lite';
  writerSelect.onchange();
  assert.deepEqual(JSON.parse(saved.get('codex-chat-models-v1')), {
    model: 'gemini-4-neon',
    writer_model: 'gemini-2.5-flash-lite',
  });
  // No list (an older service): the picker stays hidden.
  nodes.get('chat-models').hidden = true;
  context.fill({ model: 'gemini-3.1-flash-lite' });
  assert.equal(nodes.get('chat-models').hidden, true);
});

test('shipped UI exposes explicit lyric creation and pasted-edit task phases', async () => {
  for (const [choice, phase] of [
    ['lyrics', 'create'],
    ['lyrics-edit', 'edit'],
  ]) {
    let body;
    const b = browser(new Map(), async (_url, req) => {
      body = JSON.parse(req.body);
      return {
        json: async () => ({
          reply: 'working',
          history: [],
          workspace: null,
          sig: 'signed',
          task: { ...task('lyrics'), phase },
        }),
        headers: { get: () => null },
      };
    });
    b.nodes.get('chat-domain').value = choice;
    b.nodes.get('chat-input').value = 'Please work on these lyrics';
    await b.ui._chatSubmit({ preventDefault() {} });
    assert.deepEqual(body.task, { domain: 'lyrics', phase });
    assert.equal(b.nodes.get('chat-domain').value, choice);
  }
});

test('shipped UI stores a request capability before dispatch, recovers a lost response and preserves signed errors and pacing', async () => {
  const saved = new Map();
  let dispatched = 0,
    recovered = 0,
    id;
  const envelope = {
    history: [{ role: 'user', parts: [{ text: 'advanced' }] }],
    workspace: null,
    lyric: { state: 'saved' },
    task: task('lyrics'),
    sig: 'signed',
  };
  const b = browser(saved, async (url, req) => {
    if (req?.method === 'POST') {
      dispatched++;
      id = JSON.parse(req.body).request_id;
      assert.match(id, /^[a-f0-9]{64}$/);
      assert.ok([...saved.values()].some((v) => v.includes(id)));
      throw Error('524');
    }
    recovered++;
    assert.ok(url.endsWith('/' + id));
    return {
      ok: true,
      json: async () => ({
        state: 'completed',
        response: { body: { error: 'Wait', ...envelope }, headers: { 'retry-after': '120' } },
      }),
    };
  });
  b.nodes.get('chat-input').value = 'Write a new love song';
  await b.ui._chatSubmit({ preventDefault() {} });
  assert.equal(dispatched, 1);
  assert.equal(recovered, 1);
  assert.equal(b.ui.chatState.sig, 'signed');
  assert.equal(b.ui.chatState.pending, null);
  assert.ok(b.ui.chatState.retryAt > Date.now() + 119000);
  b.nodes.get('chat-input').value = 'Continue';
  await b.ui._chatSubmit({ preventDefault() {} });
  assert.equal(dispatched, 1);
});

test('shipped UI reload recovers pending work and Reset cannot resurrect a discarded conversation', async () => {
  const saved = new Map();
  let release;
  const first = browser(
    saved,
    async () =>
      new Promise((resolve) => {
        release = resolve;
      })
  );
  first.nodes.get('chat-input').value = 'Start';
  const ongoing = first.ui._chatSubmit({ preventDefault() {} });
  const oldId = first.ui.chatState.pending.request_id;
  const restored = browser(saved, async (url) => {
    assert.ok(url.endsWith(oldId));
    return {
      ok: true,
      json: async () => ({
        state: 'completed',
        response: {
          body: {
            reply: 'exact',
            history: [],
            workspace: null,
            task: task('lyrics'),
            sig: 'restored',
          },
        },
      }),
    };
  });
  restored.ui._chatLoad();
  await restored.ui._chatRecover();
  assert.equal(restored.ui.chatState.sig, 'restored');
  first.ui._chatReset();
  release({
    ok: true,
    status: 200,
    headers: { get: () => null },
    json: async () => ({ reply: 'late', history: [], workspace: null, sig: 'old' }),
  });
  await ongoing;
  assert.equal(first.ui.chatState.sig, null);
  assert.equal(first.ui.chatState.pending, null);
  assert.equal(first.ui.chatState.archives[0].request_id, oldId);
  assert.equal(first.ui.chatState.busy, false);
});

test('shipped lyric display and Copy preserve the authoritative performance text and unfinished verdict', () => {
  const b = browser();
  const text = `[VERSE]\n  ${UNFINISHED[0]}\n\n${UNFINISHED[1]}\n[UNFINISHED]`;
  b.ui._chatRenderReply({
    reply: 'Fully finished, with different words',
    artifact: { text, status: 'parked', certified: false },
    completion: null,
  });
  const message = b.nodes.get('chat-log').children.at(-1);
  const box = message.children[0];
  assert.equal(box.children[0].textContent, 'Unfinished · parked');
  assert.equal(box.children[1].textContent, text);
  box.children[2].onclick();
  assert.equal(b.copied[0], text);
});

test('shipped recovery display and Copy preserve the exact export while retaining the live artifact', () => {
  for (const part of ['all', 'journal']) {
    const b = browser();
    const live = {
      text: DISPLAY_LINE,
      final_draft: [DISPLAY_LINE],
      certified: false,
    };
    const lyric = { run_id: 'current-live-run', draft: live.final_draft };
    const text =
      '  {"recovery_part":"' +
      part +
      '","journal":"\\n \\t <tag> &","next_recovery_part":"journal"}\n';
    const payload = {
      reply: text,
      stopped: 'RECOVERY_EXPORTED',
      completion: null,
      artifact: live,
      task: { ...task('lyrics'), artifact: live },
      lyric,
      history: [],
      workspace: null,
      sig: 'signed',
    };
    b.ui._chatReceive(payload);
    const box = b.nodes.get('chat-log').children.at(-1).children[0];
    assert.equal(box.children[0].textContent, 'Recovered export · not graded');
    assert.equal(box.children[1].textContent, text);
    assert.equal(box.children[2].textContent, 'Copy export');
    box.children[2].onclick();
    assert.equal(b.copied[0], text);
    assert.deepEqual(b.ui.chatState.task.artifact, live);
    assert.deepEqual(b.ui.chatState.lyric, lyric);
  }
});

test('actual chat admission keeps a signed turn counter even when history is pruned', async () => {
  const app = express();
  app.use(express.json({ limit: '2mb' }));
  const store = new JobStore();
  const makeServer = () => {
    const mcp = new McpServer({ name: 'chat-production-fixture', version: '1' }, { instructions });
    mcp.registerTool('lyric_types', { inputSchema: {} }, async () => ({
      content: [{ type: 'text', text: 'types' }],
    }));
    return mcp;
  };
  const router = await createChatRouter({
    buildServer: makeServer,
    Client,
    InMemoryTransport,
    apiKey: 'offline',
    limits: { ...CHAT_LIMITS, maxTurns: 2, perIpPerMinute: 1000, perIpPerHour: 1000 },
    turnLimits: { ...LIMITS, maxSteps: 1, pruneMaxBytes: 1 },
  });
  app.use(createJobRouter({ store, recoverCheckpoint: (r) => router.recoverCheckpoint(r) }));
  app.use(router);
  const server = app.listen(0, '127.0.0.1');
  await once(server, 'listening');
  const url = `http://127.0.0.1:${server.address().port}/chat`;
  globalThis.fetch = async () => response([{ text: 'working' }]);
  const post = async (body) => {
    const res = await nativeFetch(url, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(body),
    });
    return { status: res.status, body: await res.json() };
  };
  try {
    const invalid = await post({ message: 'brief', task: { domain: 'lyrics', phase: 'revise' } });
    assert.equal(invalid.status, 400);
    assert.match(invalid.body.error, /create or edit/);
    const edit = await post({
      message: 'Edit my pasted lyrics',
      task: { domain: 'lyrics', phase: 'edit' },
    });
    assert.equal(edit.status, 200);
    assert.equal(edit.body.task.phase, 'edit');
    let r = await post({ message: 'brief', task: { domain: 'lyrics' } });
    assert.equal(r.status, 200);
    assert.equal(r.body.task.phase, 'create');
    assert.equal(r.body.task.turns, 1);
    const carry = (r) => ({
      history: r.history,
      workspace: r.workspace,
      task: r.task,
      sig: r.sig,
      ...(r.lyric ? { lyric: r.lyric } : {}),
    });
    r = await post({ message: 'continue', ...carry(r.body) });
    assert.equal(r.status, 200);
    assert.equal(r.body.task.turns, 2);
    assert.equal((await post({ message: 'continue', ...carry(r.body) })).status, 429);
    assert.equal(
      (
        await post({
          message: 'continue',
          ...carry(r.body),
          task: { ...r.body.task, domain: 'recipe' },
        })
      ).status,
      400
    );
    const id = crypto.randomBytes(32).toString('hex');
    store.begin(id, { request_id: id, message: 'resume' });
    store.checkpoint(id, { ...carry(r.body) });
    store.checkpoint(id, {
      version: 1,
      connector_semantic_identity: continuationSemanticIdentity(),
      status: 'accepted',
      input_draft: [ORIGINAL_LINE],
      accepted_lines: [ACCEPTED_DRAFT],
      answered: { q: ACCEPTED_DRAFT },
      connector_declarations: { seed: 16, writer: 'kitchen' },
    });
    store.interrupt(id, 'process_restarted');
    const recovered = await (
      await nativeFetch(url.replace(/\/chat$/, '') + '/chat/jobs/' + id)
    ).json();
    assert.deepEqual(recovered.continuation.lyric.replay_draft, [ORIGINAL_LINE]);
    assert.deepEqual(recovered.continuation.lyric.final_draft, [ACCEPTED_DRAFT]);
    assert.equal(recovered.continuation.lyric.resumable, true);
    assert.equal(recovered.continuation.task.brief, 'brief');
    const resumed = await post({ message: 'continue', ...recovered.continuation });
    assert.equal(resumed.status, 429, JSON.stringify(resumed.body));
    assert.doesNotMatch(resumed.body.error, /could not be verified/);
    const viaReceipt = await post({
      message: 'continue',
      continuation_id: id,
      request_id: crypto.randomBytes(32).toString('hex'),
    });
    assert.equal(viaReceipt.status, 429, JSON.stringify(viaReceipt.body));
    const uncertain = router.recoverCheckpoint({ ...store.get(id), uncertain_proposal: true });
    assert.equal(uncertain.lyric.resumable, false);
    assert.equal(uncertain.lyric.uncertain_proposal, true);
    for (const identity of [undefined, '0'.repeat(64)]) {
      assert.equal(
        router.recoverCheckpoint({
          ...store.get(id),
          progress: { ...store.get(id).progress, connector_semantic_identity: identity },
        }),
        null,
        'an old raw checkpoint cannot be stamped with current semantics'
      );
    }
    assert.equal(
      router.recoverCheckpoint({ ...store.get(id), checkpoint: { ...carry(r.body), sig: 'bad' } }),
      null
    );
  } finally {
    globalThis.fetch = nativeFetch;
    server.close();
    server.closeAllConnections();
  }
});

test('signed lyrics with missing or changed semantic identity refuse before any provider call', async () => {
  const fixtureSecret = 'offline-semantic-contract-test-key';
  const oldSecret = process.env.CHAT_SECRET;
  let create;
  try {
    process.env.CHAT_SECRET = fixtureSecret;
    create = (await import('./chat.js?semantic-identity-fixture')).createChatRouter;
  } finally {
    if (oldSecret === undefined) delete process.env.CHAT_SECRET;
    else process.env.CHAT_SECRET = oldSecret;
  }
  const makeServer = () => {
    const mcp = new McpServer({ name: 'semantic-fixture', version: '1' }, { instructions });
    mcp.registerTool('lyric_types', { inputSchema: {} }, async () => ({
      content: [{ type: 'text', text: 'types' }],
    }));
    return mcp;
  };
  const router = await create({
    buildServer: makeServer,
    Client,
    InMemoryTransport,
    apiKey: 'offline',
    limits: { ...CHAT_LIMITS, perIpPerMinute: 1000, perIpPerHour: 1000 },
    turnLimits: { ...LIMITS, maxSteps: 1 },
  });
  const app = express();
  app.use(express.json());
  app.use(router);
  const server = app.listen(0, '127.0.0.1');
  await once(server, 'listening');
  let requests = 0;
  globalThis.fetch = async () => {
    requests++;
    return response([{ text: 'working' }]);
  };
  const post = async (body) => {
    const res = await nativeFetch(`http://127.0.0.1:${server.address().port}/chat`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(body),
    });
    return { status: res.status, body: await res.json() };
  };
  try {
    const fresh = await post({ message: BRIEF, task: { domain: 'lyrics' } });
    assert.equal(fresh.status, 200);
    assert.equal(fresh.body.task.connector_semantic_identity, continuationSemanticIdentity());
    for (const identity of [undefined, '0'.repeat(64)]) {
      const envelope = { history: fresh.body.history, workspace: fresh.body.workspace };
      if (fresh.body.lyric != null) envelope.lyric = fresh.body.lyric;
      envelope.task = {
        ...fresh.body.task,
        connector_semantic_identity: identity,
        artifact: { final_draft: [REFUSED_LINE], certified: true },
      };
      const sig = crypto
        .createHmac('sha256', fixtureSecret)
        .update(JSON.stringify(envelope))
        .digest('hex');
      const refused = await post({ message: 'continue', ...envelope, sig });
      assert.equal(refused.status, 409);
      assert.equal(refused.body.code, 'CONTINUATION_MIGRATION_REQUIRED');
      assert.deepEqual(refused.body.artifact.final_draft, [REFUSED_LINE]);
      assert.equal(refused.body.artifact.certified, false);
      assert.equal(router.recoverCheckpoint({ checkpoint: { ...envelope, sig } }), null);
    }
    // THE STOP IN A VISITOR'S WORDS (the owner's ruling of 29 Nov 2026: the
    // run still stops, and the message says in plain English what happened,
    // that the lines are safe, how to get them and how to start the check
    // again). The website's reader holds no state and calls no tool, so the
    // sentence names what is on the page: the lines under the message, their
    // Copy lyrics button and a new conversation. Which sentence is sent
    // follows what the page will show: lines, or none. Both stops of a lyric
    // conversation (another engine, another contract number) say the same
    // thing; their codes stay apart. Each sentence is pinned whole.
    const WITH_LINES =
      "The lyric engine changed since this conversation's last reply, so the conversation cannot continue. Your lines are safe: the conversation shows them with this message. To check them again, use the Copy lyrics button there, start a new conversation, and paste the lines in.";
    const NO_LINES =
      "The lyric engine changed since this conversation's last reply, so the conversation cannot continue. This conversation has no saved lines, so there is nothing to copy over. Start a new conversation and ask again.";
    for (const text of [WITH_LINES, NO_LINES]) {
      assert.doesNotMatch(
        text,
        /lyric_|recover_only|checkpoint|\bstate\b|journal|contract|semantic|scorer|replay/i
      );
      // The Lyrics page reprints the sentence cut at 300 characters.
      assert.ok(text.length <= 300, String(text.length));
    }
    const kept = SONG;
    const stopped = async (change) => {
      const envelope = { history: fresh.body.history, workspace: fresh.body.workspace };
      if (fresh.body.lyric != null) envelope.lyric = fresh.body.lyric;
      envelope.task = { ...fresh.body.task, ...change };
      const sig = crypto
        .createHmac('sha256', fixtureSecret)
        .update(JSON.stringify(envelope))
        .digest('hex');
      const refused = await post({ message: 'continue', ...envelope, sig });
      assert.equal(refused.status, 409);
      return refused.body;
    };
    for (const [code, change] of [
      ['CONTINUATION_MIGRATION_REQUIRED', { connector_semantic_identity: '0'.repeat(64) }],
      ['LYRIC_CONTRACT_CHANGED', { version: fresh.body.task.version + 1 }],
    ]) {
      for (const artifact of [
        { final_draft: kept },
        { text: kept.join('\n') },
        // A song the conversation finished is no longer finished once the
        // conversation cannot continue: both stops say so the same way.
        { final_draft: kept, certified: true, status: 'certified' },
      ]) {
        const body = await stopped({ ...change, artifact });
        assert.equal(body.code, code);
        assert.equal(body.error, WITH_LINES);
        assert.deepEqual(body.artifact.final_draft ?? body.artifact.text.split('\n'), kept);
        assert.equal(body.artifact.certified, false, code);
        assert.equal(body.artifact.status, 'contract_changed', code);
      }
      for (const artifact of [undefined, { final_draft: [] }, { final_draft: null }]) {
        const body = await stopped({ ...change, artifact });
        assert.equal(body.code, code);
        assert.equal(body.error, NO_LINES);
        // The page shows a stopped reply through its artifact: it stays.
        assert.equal(typeof body.artifact, 'object');
      }
    }
    assert.equal(requests, 1, 'only the fresh request can reach the provider');
  } finally {
    globalThis.fetch = nativeFetch;
    server.close();
    server.closeAllConnections();
  }
});

// THE WEBSITE'S RECOVERY PATH FOR A RUN HELD ACROSS A DEPLOY (3PO on #627,
// agreed with BB8 for #626). Any deploy that changes the scorer changes the
// semantic identity, so the held run is refused before any provider call (the
// test above). What makes that a path and not a dead end: the refusal hands
// back the accepted draft, and "Start new work from current draft" opens a new
// lyrics task whose page context carries that draft and the page's own
// requirements. Nothing the held run's writer already answered is replayed.
test('a run held across a deploy continues as new work from its accepted draft and requirements', async () => {
  const fixtureSecret = 'offline-held-run-recovery-key';
  const oldSecret = process.env.CHAT_SECRET;
  let create;
  try {
    process.env.CHAT_SECRET = fixtureSecret;
    create = (await import('./chat.js?held-run-recovery-fixture')).createChatRouter;
  } finally {
    if (oldSecret === undefined) delete process.env.CHAT_SECRET;
    else process.env.CHAT_SECRET = oldSecret;
  }
  const { lyricContext } = await import('./task_contract.js');
  const makeServer = () => {
    const mcp = new McpServer({ name: 'held-run-fixture', version: '1' }, { instructions });
    mcp.registerTool('lyric_types', { inputSchema: {} }, async () => ({
      content: [{ type: 'text', text: 'types' }],
    }));
    return mcp;
  };
  const router = await create({
    buildServer: makeServer,
    Client,
    InMemoryTransport,
    apiKey: 'offline',
    limits: { ...CHAT_LIMITS, perIpPerMinute: 1000, perIpPerHour: 1000 },
    turnLimits: { ...LIMITS, maxSteps: 1 },
  });
  const app = express();
  app.use(express.json({ limit: '2mb' }));
  app.use(router);
  const server = app.listen(0, '127.0.0.1');
  await once(server, 'listening');
  const systems = [];
  globalThis.fetch = async (_url, init) => {
    systems.push(
      JSON.parse(init.body)
        .systemInstruction?.parts?.map((p) => p.text)
        .join('\n') || ''
    );
    return response([{ text: 'working' }]);
  };
  const post = async (body) => {
    const res = await nativeFetch(`http://127.0.0.1:${server.address().port}/chat`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(body),
    });
    return { status: res.status, body: await res.json() };
  };
  const accepted = SONG;
  const declarations = { title: TITLE };
  try {
    const held = await post({ message: BRIEF, task: { domain: 'lyrics' } });
    assert.equal(held.status, 200);
    // The held run, as a pre-deploy build signed it: an older identity.
    const envelope = { history: held.body.history, workspace: held.body.workspace };
    if (held.body.lyric != null) envelope.lyric = held.body.lyric;
    envelope.task = {
      ...held.body.task,
      connector_semantic_identity: '0'.repeat(64),
      artifact: { final_draft: accepted, certified: false },
    };
    const sig = crypto
      .createHmac('sha256', fixtureSecret)
      .update(JSON.stringify(envelope))
      .digest('hex');
    const before = systems.length;
    const refused = await post({ message: 'continue', ...envelope, sig });
    assert.equal(refused.status, 409);
    assert.equal(refused.body.code, 'CONTINUATION_MIGRATION_REQUIRED');
    assert.deepEqual(refused.body.artifact.final_draft, accepted, 'the accepted draft comes back');
    assert.equal(systems.length, before, 'the refusal reaches no writer');
    // New work from that draft, with the page's requirements.
    const document = `[VERSE — 2 lines]\n${refused.body.artifact.final_draft.join('\n')}`;
    const context = {
      version: 1,
      document,
      declarations,
      brief: '',
      notes: [],
      binding: { document_sha256: 'a'.repeat(64), context_sha256: 'b'.repeat(64) },
    };
    const next = await post({
      message: 'Continue from the current draft: ',
      request_id: crypto.randomBytes(32).toString('hex'),
      task: { domain: 'lyrics', phase: 'edit' },
      lyric_context: context,
    });
    assert.equal(next.status, 200, JSON.stringify(next.body).slice(0, 300));
    assert.deepEqual(next.body.task.lyric_context, lyricContext(context));
    assert.deepEqual(
      next.body.task.lyric_context.declarations,
      declarations,
      'requirements carry over'
    );
    assert.equal(
      systems.length,
      before + 1,
      'one new writer request: the new work, nothing replayed'
    );
    for (const line of accepted)
      assert.ok(systems.at(-1).includes(line), 'the writer starts from the accepted draft');
  } finally {
    globalThis.fetch = nativeFetch;
    server.close();
    server.closeAllConnections();
  }
});

test('lyric output allowance is reserved at 32768 and truncation cannot certify a song', async () => {
  let body, reserved;
  const budget = {
    reserve: (opts) => {
      reserved = opts;
      return 'reservation';
    },
    settle() {},
    snapshot: () => ({ usd: 0, reservedUsd: 0, unknownUsd: 0 }),
  };
  globalThis.fetch = async (_url, request) => {
    body = JSON.parse(request.body);
    return {
      ok: true,
      status: 200,
      json: async () => ({
        usageMetadata,
        candidates: [
          { finishReason: 'MAX_TOKENS', content: { parts: [{ text: TRUNCATED_LINE }] } },
        ],
      }),
    };
  };
  try {
    const out = await runTurn({ ...opts, task: task('lyrics'), budget });
    assert.equal(body.generationConfig.maxOutputTokens, 32768);
    assert.equal(reserved.maxOutputTokens, 32768);
    assert.equal(out.stopped, 'MAX_TOKENS');
    assert.equal(out.completion, null);
    assert.ok(!out.reply.includes(TRUNCATED_LINE), 'the truncated model text is not shown');
  } finally {
    globalThis.fetch = nativeFetch;
  }
});

test('recipe creation needs a successful customization; explicit browse can return a stock recipe', async () => {
  try {
    for (const browse of [false, true]) {
      let calls = 0;
      globalThis.fetch = async () =>
        ++calls === 1
          ? response([fc('start_recipe')])
          : response([{ text: 'Use the stock answer.' }]);
      const out = await runTurn({
        ...opts,
        task: {
          ...task('recipe'),
          requiresCustomization: !browse,
          phase: browse ? 'browse' : 'create',
        },
        callTool: async () => ({
          content: [
            {
              type: 'text',
              text: JSON.stringify({ recipe: 'Stock recipe', workspace: { cards: [] } }),
            },
          ],
        }),
      });
      assert.equal(out.reply === 'Stock recipe', browse);
      assert.equal(out.task.customized, false);
    }
  } finally {
    globalThis.fetch = nativeFetch;
  }
});

test('every tool call a recipe turn builds carries only the arguments its tool declares', async () => {
  // The connector refuses an argument a tool does not declare (guardEditKeys).
  // The chat once stamped format: 'rich' on EVERY recipe-turn call, so each
  // search_catalog and search_prefaces was refused and the turn found no
  // tradition (BB8, #519). Driven through the chat's own real server and
  // live surface, every call the turn builds is checked against the schema.
  const server = buildRealServer({ kitchen: true });
  const [clientSide, serverSide] = InMemoryTransport.createLinkedPair();
  const client = new Client({ name: 'declared-args', version: '1.0.0' }, { capabilities: {} });
  await Promise.all([server.connect(serverSide), client.connect(clientSide)]);
  const live = await buildSurface(client);
  const declared = new Map(
    live.tools.map((t) => [t.name, new Set(Object.keys(t.inputSchema?.properties || {}))])
  );
  const sent = [];
  globalThis.fetch = async (_url, request) => {
    const hop = JSON.parse(request.body).contents.length;
    return response(
      hop <= 1
        ? [
            fc('search_catalog', { query: 'bluegrass' }),
            fc('search_prefaces', { query: 'haunting' }),
            fc('start_recipe', { traditions: ['bluegrass'] }),
          ]
        : [{ text: 'Done.' }]
    );
  };
  try {
    await runTurn({
      ...opts,
      surface: live,
      task: task('recipe'),
      userText: 'A haunting bluegrass recipe.',
      limits: { ...LIMITS, maxSteps: 3, maxTurnMs: 20000, maxTurnUsd: 0 },
      callTool: async (name, args) => {
        const result = await client.callTool({ name, arguments: args });
        sent.push({ name, keys: Object.keys(args), refused: !!result.isError });
        return result;
      },
    });
  } finally {
    globalThis.fetch = nativeFetch;
    await client.close();
  }
  assert.deepEqual(
    sent.map((c) => c.name),
    ['search_catalog', 'search_prefaces', 'start_recipe'],
    'the turn made every call it was given'
  );
  for (const c of sent) {
    assert.deepEqual(
      c.keys.filter((k) => !declared.get(c.name).has(k)),
      [],
      `${c.name} was sent only arguments it declares`
    );
    assert.equal(c.refused, false, `${c.name} was not refused`);
  }
  assert.ok(
    sent.find((c) => c.name === 'start_recipe').keys.includes('format'),
    "a tool that declares format still gets the turn's Rich"
  );
});

test('every tool family the chat calls is sent only declared arguments, its own injections included', async () => {
  // The recipe turn above covers format. This drives every other family the
  // chat's server exposes (lookups, recipe edits, each lyric verb) and a
  // lyric_revise that continues a carried run, so the run's state, run id,
  // revision, draft, declarations and the kitchen writer the chat adds all
  // pass through the connector's unknown-argument guard. A tool may still
  // refuse on its merits (a fabricated state, an offline writer); what may
  // never happen is an input refusal for an argument the chat put there.
  const server = buildRealServer({ kitchen: true });
  const [clientSide, serverSide] = InMemoryTransport.createLinkedPair();
  const client = new Client({ name: 'declared-args', version: '1.0.0' }, { capabilities: {} });
  await Promise.all([server.connect(serverSide), client.connect(clientSide)]);
  const live = await buildSurface(client);
  const declared = new Map(
    live.tools.map((t) => [t.name, new Set(Object.keys(t.inputSchema?.properties || {}))])
  );
  const draft = CHECKED;
  const turns = [
    {
      domain: 'recipe',
      calls: [
        fc('get_tradition', { id: 'bluegrass' }),
        fc('get_instrument', { id: 'banjo_5_string' }),
        fc('list_traditions', { query: 'blues', limit: 3 }),
        fc('list_options', { kind: 'rooms' }),
        fc('start_recipe', { traditions: ['bluegrass'] }),
        fc('render_recipe', {}),
        fc('edit_recipe', { edits: [{ action: 'set_environment', room: 'stone_cathedral' }] }),
      ],
    },
    // Supplied lyrics (an edit task), then a new song (a create task, whose
    // seeded calls an edit task refuses, #671 B1).
    {
      domain: 'lyrics',
      calls: [
        fc('lyric_types', { word_a: RHYME_A, word_b: RHYME_B }),
        fc('lyric_check', { lines_text: draft.join('\n') }),
        fc('lyric_recover', { lines_text: draft.join('\n') }),
        fc('lyric_verify', { before_text: draft.join('\n'), after_text: draft.join('\n') }),
      ],
    },
    {
      domain: 'lyrics',
      created: true,
      calls: [
        fc('lyric_grade', { seed: 16, title: TITLE, draft_text: draft.join('\n') }),
        fc('lyric_revise', { seed: 16, answer: 'keep it' }),
      ],
      lyric: {
        seed: 16,
        state: 'not-a-real-state',
        run_id: 'run_' + 'a'.repeat(64),
        run_revision: 1,
        draft,
        decl: {
          writer: 'kitchen',
          form: 'verse-chorus',
          voices: false,
          seed: 16,
          title: TITLE,
        },
      },
    },
  ];
  const sent = [];
  try {
    for (const turn of turns) {
      let hop = 0;
      globalThis.fetch = async () => response(hop++ === 0 ? turn.calls : [{ text: 'Done.' }]);
      await runTurn({
        ...opts,
        surface: live,
        writer: 'kitchen',
        task: turn.created
          ? newSong(draft, {
              request: { form: 'verse-chorus', title: TITLE },
              started: true,
            })
          : task(turn.domain),
        lyric: turn.lyric,
        // The lines an edit task checks are lines the visitor typed (the
        // website refuses others, LINES_NOT_AS_TYPED), so they are in the message.
        userText: `Every family.\n${draft.join('\n')}`,
        limits: { ...LIMITS, maxSteps: 2, maxTurnMs: 120000, maxTurnUsd: 0 },
        callTool: async (name, args) => {
          const result = await client.callTool({ name, arguments: args });
          const text = (result.content || []).map((b) => b.text || '').join(' ');
          sent.push({
            name,
            keys: Object.keys(args),
            inputRefused: /Unknown argument|Input validation error|Invalid arguments/.test(text),
            text: text.slice(0, 200),
          });
          return result;
        },
      });
    }
  } finally {
    globalThis.fetch = nativeFetch;
    await client.close();
  }
  const called = new Set(sent.map((c) => c.name));
  for (const turn of turns)
    for (const c of turn.calls)
      assert.ok(called.has(c.functionCall.name), `${c.functionCall.name} reached the connector`);
  for (const c of sent) {
    assert.deepEqual(
      c.keys.filter((k) => !declared.get(c.name).has(k)),
      [],
      `${c.name} was sent only arguments it declares`
    );
    assert.equal(c.inputRefused, false, `${c.name} was not refused for its input: ${c.text}`);
  }
  const revise = sent.find((c) => c.name === 'lyric_revise');
  for (const k of ['run_id', 'run_revision', 'writer', 'draft', 'title'])
    assert.ok(revise.keys.includes(k), `the chat's own ${k} reached lyric_revise`);
});

test('a recipe turn the step limit ends reaches the page as the recipe it reached, and continues', async () => {
  // The owner's report, end to end through /chat and the real connector: a
  // model that only searches used every hop and the page showed "No
  // customized Rich recipe has been produced yet." The live chat declares no
  // step limit; this turn declares one, since the mock never stops. Every hop
  // runs normally, and when the declared count ends the turn the SERVER seeds
  // the recipe from the tradition its own search found — delivered in
  // `recipe`, with the workspace the page's "Use recipe" button needs and a
  // note saying what it is.
  const router = await createChatRouter({
    buildServer: buildRealServer,
    Client,
    InMemoryTransport,
    apiKey: 'offline',
    limits: { ...CHAT_LIMITS, perIpPerMinute: 1000, perIpPerHour: 1000 },
    turnLimits: { ...LIMITS, maxSteps: 4 },
  });
  const app = express();
  app.use(express.json({ limit: '2mb' }));
  app.use(router);
  const server = app.listen(0, '127.0.0.1');
  await once(server, 'listening');
  const post = async (body) => {
    const res = await nativeFetch(`http://127.0.0.1:${server.address().port}/chat`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(body),
    });
    return { status: res.status, body: await res.json() };
  };
  const bodies = [];
  let script = () => [];
  globalThis.fetch = async (_url, request) => {
    const body = JSON.parse(request.body);
    bodies.push(body);
    return response(script(body, bodies.length - 1));
  };
  try {
    script = (_body, hop) =>
      hop === 0
        ? [
            fc('search_catalog', { query: 'delta blues' }),
            fc('search_prefaces', { query: 'brooding' }),
          ]
        : [fc('search_prefaces', { query: 'hushed intimate' })];
    const first = await post({
      message: 'Folk gospel with deep delta blues, intimate low male voice with preacher-like hush',
      task: { domain: 'recipe' },
    });
    assert.equal(first.status, 200);
    const p = first.body;
    assert.equal(bodies.length, 4, 'every declared hop was taken');
    assert.deepEqual(
      bodies.map((b) => b.toolConfig.functionCallingConfig.mode),
      ['AUTO', 'AUTO', 'AUTO', 'AUTO'],
      'no hop is restricted'
    );
    assert.equal(bodies[3].toolConfig.functionCallingConfig.allowedFunctionNames, undefined);
    assert.equal(p.stopped, 'MAX_STEPS');
    assert.equal(typeof p.recipe, 'string');
    assert.equal(p.reply, p.recipe);
    assert.ok(p.recipe.length > 0 && p.recipe.length <= 1000);
    assert.notEqual(p.reply, 'No customized Rich recipe has been produced yet.');
    // Catalog additions can change tied search hits; the finish must use the
    // highest-scored tradition actually returned, preserving result order on ties.
    const search = bodies[1].contents
      .flatMap((c) => c.parts)
      .find((part) => part.functionResponse?.name === 'search_catalog')?.functionResponse.response;
    const hits = search?.items?.filter((item) => item.type === 'tradition') ?? [];
    assert.ok(hits.length > 0, 'the executed search returned traditions to seed');
    const best = hits.reduce((first, hit) => (hit.matched > first.matched ? hit : first));
    assert.deepEqual(p.stopped_detail.finish, {
      by: 'server',
      action: 'seed',
      tradition: best.id,
      applied: false,
      customized: false,
    });
    assert.match(p.stopped_detail.note, /^Reached the step limit before a recipe was started/);
    assert.equal(p.stopped_detail.maxSteps, 4);
    const last = p.tools.at(-1);
    assert.equal(last.name, 'start_recipe');
    assert.equal(last.by_server, true);
    assert.equal(last.error, null);
    assert.ok(p.tools.slice(0, -1).every((t) => t.by_server === false));
    assert.deepEqual(
      p.tools.filter((t) => t.not_run).map((t) => t.name),
      [],
      'no search was refused'
    );
    assert.ok(Array.isArray(p.cards) && p.cards.length > 0);
    assert.ok(Array.isArray(p.workspace?.cards) && p.workspace.cards.length > 0);
    assert.ok(p.workspace.cards.every((card) => card.traditionId === best.id));
    assert.equal(p.task.customized, false);

    // The signed envelope carries the seeded workspace: the next message edits it.
    const brooding = p.tools.find((t) => t.name === 'search_prefaces' && !t.not_run);
    assert.ok(brooding, 'the first hop searched prefaces');
    bodies.length = 0;
    script = (_body, hop) =>
      hop === 0
        ? [
            fc('edit_recipe', {
              edits: [{ action: 'set_preface', card: 'voice', preface: 'brooding' }],
            }),
          ]
        : [{ text: 'Done.' }];
    const next = await post({
      message: 'Make the voice brooding.',
      history: p.history,
      workspace: p.workspace,
      task: p.task,
      sig: p.sig,
    });
    assert.equal(next.status, 200);
    assert.ok(
      bodies[0].contents.some(
        (c) => c.role === 'model' && c.parts.some((part) => part.text?.includes(p.recipe))
      ),
      "the model's next turn is told what the user received"
    );
    assert.equal(next.body.stopped, null);
    assert.equal(next.body.task.customized, true);
    assert.equal(next.body.reply, next.body.recipe);
    assert.notEqual(next.body.recipe, p.recipe);
  } finally {
    globalThis.fetch = nativeFetch;
    await new Promise((resolve) => server.close(resolve));
  }
});

test('durable continuation bypasses wire-size limits and admits exactly one successor', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'chat-continuation-'));
  const store = new JobStore(dir);
  const app = express();
  app.use(express.json({ limit: '2mb' }));
  const makeServer = () => {
    const server = new McpServer({ name: 'continuation-fixture', version: '1' }, { instructions });
    server.registerTool('lyric_types', { inputSchema: {} }, async () => ({
      content: [{ type: 'text', text: 'types' }],
    }));
    return server;
  };
  const router = await createChatRouter({
    buildServer: makeServer,
    Client,
    InMemoryTransport,
    apiKey: 'offline',
    limits: { ...CHAT_LIMITS, maxTurns: 50, perIpPerMinute: 1000, perIpPerHour: 1000 },
    turnLimits: { ...LIMITS, maxSteps: 1 },
  });
  app.use(createJobRouter({ store, recoverCheckpoint: (r) => router.recoverCheckpoint(r) }));
  app.use(router);
  const server = app.listen(0, '127.0.0.1');
  await once(server, 'listening');
  const base = `http://127.0.0.1:${server.address().port}`;
  let requests = 0;
  globalThis.fetch = async () =>
    response([{ text: ++requests === 1 ? 'x'.repeat(1600000) : 'working' }]);
  const post = async (body) => {
    const res = await nativeFetch(base + '/chat', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(body),
    });
    return { status: res.status, body: await res.json() };
  };
  try {
    const parent = crypto.randomBytes(32).toString('hex');
    const initial = await post({
      message: 'brief',
      task: { domain: 'lyrics' },
      request_id: parent,
    });
    assert.equal(initial.status, 200);
    const full = {
      history: initial.body.history,
      workspace: initial.body.workspace,
      task: initial.body.task,
      sig: initial.body.sig,
    };
    assert.ok(Buffer.byteLength(JSON.stringify(full)) > CHAT_LIMITS.maxHistoryBytes);
    assert.equal((await post({ message: 'continue', ...full })).status, 413);
    const child = crypto.randomBytes(32).toString('hex');
    const next = await post({ message: 'continue', request_id: child, continuation_id: parent });
    assert.equal(next.status, 200);
    assert.equal(next.body.task.turns, 2);
    assert.equal(store.get(parent).successor_id, child);
    assert.equal(requests, 2);
    const duplicate = await post({
      message: 'continue',
      request_id: crypto.randomBytes(32).toString('hex'),
      continuation_id: parent,
    });
    assert.equal(duplicate.status, 409);
    assert.equal(duplicate.body.code, 'STALE_CONTINUATION');
    assert.equal(duplicate.body.successor_id, child);
    assert.equal(requests, 2);
    assert.equal(
      (
        await post({
          message: 'continue',
          request_id: crypto.randomBytes(32).toString('hex'),
          continuation_id: child,
          task: { domain: 'recipe' },
        })
      ).status,
      400
    );
    assert.equal(
      (
        await post({
          message: 'continue',
          request_id: crypto.randomBytes(32).toString('hex'),
          continuation_id: '0'.repeat(64),
        })
      ).status,
      409
    );
    // The real catch path returns signed fields at top level. The receipt
    // must remain usable even though the provider answered with a final error.
    globalThis.fetch = async () => ({
      ok: false,
      status: 400,
      headers: new Headers(),
      text: async () => 'fixture provider rejected the turn',
    });
    const errorId = crypto.randomBytes(32).toString('hex');
    const failed = await post({ message: 'continue', request_id: errorId, continuation_id: child });
    assert.equal(failed.status, 502);
    assert.equal(typeof failed.body.sig, 'string');
    assert(Array.isArray(failed.body.history));
    assert.equal(failed.body.envelope, undefined);
    assert.equal(store.get(errorId).state, 'completed');
    globalThis.fetch = async () => response([{ text: 'continued safely after the error' }]);
    const resumedId = crypto.randomBytes(32).toString('hex');
    const resumed = await post({
      message: 'continue',
      request_id: resumedId,
      continuation_id: errorId,
    });
    assert.equal(resumed.status, 200);
    assert.equal(resumed.body.task.brief, 'brief');
    assert.equal(resumed.body.task.turns, failed.body.task.turns + 1);
    assert.equal(store.get(errorId).successor_id, resumedId);
    const restarted = new JobStore(dir);
    assert.equal(restarted.get(parent).successor_id, child);
    assert.equal(restarted.get(child).response.body.task.brief, 'brief');
  } finally {
    globalThis.fetch = nativeFetch;
    server.close();
    server.closeAllConnections();
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('a screen and a grade hand the lyrics page their options: pair verdicts and dictionary readings, bounded and by shape', async () => {
  const { _agentInternals: AI } = await import('./gemini_agent.js');
  const pairs = Array.from({ length: 70 }, (_, i) => ({
    a: RHYME_A,
    b: `w${i}`,
    codes: i === 0 ? ['HOMEOTELEUTON'] : [],
    refused: i === 1,
    reason: i === 1 ? 'no reading' : null,
    relations: ['RHYME'],
    coarse_relations: ['RHYME'],
    score: 0.5,
    extra: 'dropped',
  }));
  const row = AI.loopFields({
    exit_code: 0,
    pairs,
    pronunciation_options: {
      items: [
        {
          line: HEARD.line,
          token: HEARD.token,
          word: HEARD.word,
          matching_lines: [3],
          dictionary_readings: HEARD.readings,
          supplied_reading_requires_source: false,
        },
      ],
      total: 9,
      truncated: false,
      scope: 'refused_lines',
    },
  });
  assert.equal(row.pairs.length, 66);
  assert.deepEqual(row.pairs[0].codes, ['HOMEOTELEUTON']);
  assert.equal(row.pairs[1].refused, true);
  assert.equal(row.pairs[1].reason, 'no reading');
  assert.ok(!('extra' in row.pairs[0]) && !('coarse_relations' in row.pairs[0]));
  assert.equal(row.pronunciation_options.items[0].word, HEARD.word);
  assert.deepEqual(
    row.pronunciation_options.items[0].dictionary_readings[1].phones,
    HEARD.readings[1].phones
  );
  assert.equal(row.pronunciation_options.total, 9);
  assert.equal(row.pronunciation_options.scope, 'refused_lines');
  const bare = AI.loopFields(null);
  assert.equal(bare.pairs, null);
  assert.equal(bare.pronunciation_options, null);
});

test('schema occurrence evidence requires an authenticated result, not prose or checkpoint data', () => {
  const evidence = { version: 1, records: [], coverage: { complete: false, status: 'partial' } };
  const raw = {
    code: 0,
    stdout: 'lyric result: ' + JSON.stringify({ version: 1, schema_instance_evidence: evidence }),
    checkpoint: { schema_instance_evidence: evidence },
  };
  assert.equal(_verdictInternals.verdictOf(raw).schema_instance_evidence, undefined);
  const trusted = {
    ...raw,
    lyric_result: { version: 1, status: 'graded', schema_instance_evidence: evidence },
  };
  assert.deepEqual(_verdictInternals.verdictOf(trusted).schema_instance_evidence, evidence);
  trusted.lyric_result.schema_instance_evidence.version = 2;
  assert.equal(_verdictInternals.verdictOf(trusted).schema_instance_evidence, undefined);
});

test('a newer signed tool result supersedes worker progress across durable restart', async () => {
  const { CONNECTOR_CONTRACT_VERSION } = await import('./contract_version.js');
  const secret = 'checkpoint-order-fixture-secret';
  const previous = process.env.CHAT_SECRET;
  let makeRouter;
  try {
    process.env.CHAT_SECRET = secret;
    makeRouter = (await import('./chat.js?checkpoint-order-fixture')).createChatRouter;
  } finally {
    if (previous === undefined) delete process.env.CHAT_SECRET;
    else process.env.CHAT_SECRET = previous;
  }
  const router = await makeRouter({
    buildServer: () => {
      const server = new McpServer({ name: 'checkpoint-order', version: '1' }, { instructions });
      server.registerTool('lyric_types', { inputSchema: {} }, async () => ({ content: [] }));
      return server;
    },
    Client,
    InMemoryTransport,
    apiKey: 'offline',
  });
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'checkpoint-order-'));
  const progress = (status) => ({
    version: 1,
    connector_semantic_identity: continuationSemanticIdentity(),
    status,
    input_draft: [ORIGINAL_LINE],
    accepted_lines: [EARLIER_LINE],
    answered: { q: EARLIER_LINE },
    connector_declarations: { seed: 16, writer: 'kitchen' },
  });
  try {
    for (const state of ['finished_clean', 'parked']) {
      for (const workerStatus of ['accepted', 'finished', 'proposing']) {
        let store = new JobStore(directory);
        const id = crypto.randomBytes(32).toString('hex');
        store.begin(id, { request_id: id, message: 'revise' });
        store.checkpoint(id, progress(workerStatus));
        const envelope = {
          history: [
            {
              role: 'user',
              parts: [
                {
                  functionResponse: {
                    name: 'lyric_revise',
                    response: { status: state, final_draft: [FINAL_LINE] },
                  },
                },
              ],
            },
          ],
          workspace: null,
          lyric: { resumable: false, status: state, final_draft: [FINAL_LINE] },
          task: {
            ...task('lyrics'),
            version: CONNECTOR_CONTRACT_VERSION,
            connector_semantic_identity: continuationSemanticIdentity(),
            artifact: {
              status: state,
              certified: state === 'finished_clean',
              final_draft: [FINAL_LINE],
            },
          },
        };
        const signed = {
          ...envelope,
          sig: crypto.createHmac('sha256', secret).update(JSON.stringify(envelope)).digest('hex'),
        };
        // The signed checkpoint is written after the tool returned, before the
        // HTTP response is complete. Reopening simulates a crash in that gap.
        store.checkpoint(id, { ...signed, worker_progress_superseded: true });
        store = new JobStore(directory);
        const recovered = router.recoverCheckpoint(store.get(id));
        assert.deepEqual(recovered, signed, `${state} after ${workerStatus}`);
        assert.equal(store.get(id).uncertain_proposal, false);
      }
    }
    // Progress from a subsequent active tool still overrides its earlier
    // signed history and retains the genuinely newer accepted words.
    let store = new JobStore(directory);
    const id = crypto.randomBytes(32).toString('hex');
    store.begin(id, { request_id: id, message: 'revise again' });
    const envelope = {
      history: [],
      workspace: null,
      task: {
        ...task('lyrics'),
        version: CONNECTOR_CONTRACT_VERSION,
        connector_semantic_identity: continuationSemanticIdentity(),
      },
    };
    store.checkpoint(id, {
      ...envelope,
      sig: crypto.createHmac('sha256', secret).update(JSON.stringify(envelope)).digest('hex'),
    });
    store.checkpoint(id, progress('accepted'));
    store = new JobStore(directory);
    const recovered = router.recoverCheckpoint(store.get(id));
    assert.deepEqual(recovered.lyric.final_draft, [EARLIER_LINE]);
    assert.equal(recovered.lyric.resumable, true);
    assert.equal(recovered.task.artifact.status, 'interrupted');

    // THE RUN GOES ON (Jony's C1 crash test). The base envelope names run_c1 at
    // revision 1; the worker advanced it (the ledger says 3) and the process
    // died before the result was delivered. The recovered continuation keeps
    // the run and the ledger's revision, so it continues run_c1 rather than
    // opening a new anonymous run at revision 1, and revision 1 stays stale.
    const runId = 'run_c1_' + crypto.randomBytes(6).toString('hex');
    RUNS.ledger.mark(runId, 3);
    store = new JobStore(directory);
    const crashed = crypto.randomBytes(32).toString('hex');
    store.begin(crashed, { request_id: crashed, message: 'revise' });
    // Signed in the order the verifier rebuilds it: history, workspace, lyric, task.
    const named = {
      history: envelope.history,
      workspace: envelope.workspace,
      lyric: { run_id: runId, run_revision: 1, resumable: false },
      task: envelope.task,
    };
    store.checkpoint(crashed, {
      ...named,
      sig: crypto.createHmac('sha256', secret).update(JSON.stringify(named)).digest('hex'),
    });
    store.checkpoint(crashed, progress('accepted'));
    store = new JobStore(directory);
    const onward = router.recoverCheckpoint(store.get(crashed));
    assert.equal(onward.lyric.run_id, runId, 'the recovered call continues the same run');
    assert.equal(onward.lyric.run_revision, 3, "at the ledger's revision, not 1");
    assert.equal(
      runRefusal(
        null,
        { run_id: runId, run_revision: onward.lyric.run_revision },
        RUNS.mark(runId)
      ),
      null,
      'which the ledger accepts'
    );
    assert.match(
      runRefusal(null, { run_id: runId, run_revision: 1 }, RUNS.mark(runId)),
      /stale run revision 1; current revision is 3/,
      "while the base envelope's revision is still refused"
    );
    // A run the ledger has finished is not carried into a recovered call.
    RUNS.ledger.mark(runId, 3, true);
    assert.equal(router.recoverCheckpoint(store.get(crashed)).lyric.run_id, undefined);

    // RD1 (BB8): a pasted song's (unseeded) journal carries a form from
    // declarationsOf (here the fixture's 'verse-chorus'). Carried back, every
    // revise from the recovered continuation was refused as "form is a plan
    // declaration …".
    // The recovered decl keeps the mandate and drops every plan-only field;
    // a seeded run keeps its plan.
    const pasted = crypto.randomBytes(32).toString('hex');
    store.begin(pasted, { request_id: pasted, message: 'revise' });
    store.checkpoint(pasted, {
      ...envelope,
      sig: crypto.createHmac('sha256', secret).update(JSON.stringify(envelope)).digest('hex'),
    });
    store.checkpoint(pasted, {
      ...progress('accepted'),
      connector_declarations: {
        writer: 'kitchen',
        form: 'verse-chorus',
        voices: false,
        groups: '1,2',
        relation: 'class:RHYME',
      },
    });
    store = new JobStore(directory);
    const unseeded = router.recoverCheckpoint(store.get(pasted)).lyric;
    assert.ok(!('form' in unseeded.decl), 'no plan-only field on a pasted song');
    assert.equal(unseeded.decl.groups, '1,2', 'the mandate stays');
    assert.equal(unseeded.decl.relation, 'class:RHYME', 'and its relation');
    assert.equal(unseeded.key, 'mandate:[null,"1,2",null,"class:RHYME",null]');
    // A catalog can itself supply a pasted draft's mandate. After reopening the
    // store, the browser and the raw connector must continue the same selection.
    const catalog = crypto.randomBytes(32).toString('hex');
    const selection = {
      catalog_form: 'strophic-with-refrain',
      catalog_variant: 1,
      catalog_counts: [
        { path: '1.1', count: 2 },
        { path: '1.1.1', count: 3 },
      ],
    };
    store.begin(catalog, { request_id: catalog, message: 'revise' });
    store.checkpoint(catalog, {
      ...envelope,
      sig: crypto.createHmac('sha256', secret).update(JSON.stringify(envelope)).digest('hex'),
    });
    store.checkpoint(catalog, {
      ...progress('accepted'),
      connector_declarations: declarationsOf(selection),
    });
    store = new JobStore(directory);
    const resumed = router.recoverCheckpoint(store.get(catalog));
    assert.equal(resumed.lyric.resumable, true);
    assert.deepEqual(resumed.lyric.decl, declarationsOf(selection));
    assert.deepEqual(decodeState(resumed.lyric.state).connector_declarations, resumed.lyric.decl);
    assert.equal(resumed.lyric.key, _agentInternals.stateKey(selection));
    const { sig, ...signed } = resumed;
    assert.equal(
      sig,
      crypto.createHmac('sha256', secret).update(JSON.stringify(signed)).digest('hex')
    );
    const planned = crypto.randomBytes(32).toString('hex');
    store.begin(planned, { request_id: planned, message: 'revise' });
    store.checkpoint(planned, {
      ...envelope,
      sig: crypto.createHmac('sha256', secret).update(JSON.stringify(envelope)).digest('hex'),
    });
    store.checkpoint(planned, {
      ...progress('accepted'),
      connector_declarations: { seed: 16, writer: 'kitchen', form: 'verse-chorus' },
    });
    store = new JobStore(directory);
    assert.equal(router.recoverCheckpoint(store.get(planned)).lyric.decl.form, 'verse-chorus');
  } finally {
    fs.rmSync(directory, { recursive: true, force: true });
  }
});

test('only a returned revise result supersedes progress, not an error or unrelated tool', async () => {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'checkpoint-runner-'));
  try {
    for (const outcome of ['throw', 'error', 'returned']) {
      let store = new JobStore(directory);
      const id = crypto.randomBytes(32).toString('hex');
      store.begin(id, { request_id: id, message: 'revise' });
      const journal = {
        version: 1,
        status: 'accepted',
        input_draft: [ORIGINAL_LINE],
        accepted_lines: [ACCEPTED_WORKER],
        answered: { q: ACCEPTED_WORKER },
        connector_declarations: { seed: 16, writer: 'kitchen' },
      };
      globalThis.fetch = async () =>
        response([fc('lyric_revise', { seed: 16, draft: [ORIGINAL_LINE] }), fc('lyric_types')]);
      const checkpoints = [];
      const calls = [];
      await runTurn({
        ...opts,
        task: newSong([ORIGINAL_LINE]),
        surface: {
          ...surface,
          declarations: [
            ...surface.declarations,
            { name: 'lyric_types', parameters: { type: 'object', properties: {} } },
          ],
        },
        limits: { ...opts.limits, maxSteps: 1 },
        callTool: async (name) => {
          calls.push(name);
          if (name === 'lyric_types') return { content: [{ type: 'text', text: 'types' }] };
          store.checkpoint(id, journal);
          if (outcome === 'throw') throw new Error('transport lost after accepted progress');
          if (outcome === 'error')
            return {
              isError: true,
              content: [{ type: 'text', text: 'tool failed after progress' }],
            };
          return {
            content: [
              {
                type: 'text',
                text: JSON.stringify({
                  exit_code: 3,
                  status: 'parked',
                  final_draft: [FINISHED_TOOL],
                  open: [1],
                }),
              },
            ],
          };
        },
        onCheckpoint: async (value) => {
          checkpoints.push(value.worker_progress_superseded);
          store.checkpoint(id, { ...value, sig: 'fixture' });
        },
      });
      assert.deepEqual(calls, ['lyric_revise', 'lyric_types']);
      assert.deepEqual(checkpoints, [outcome === 'returned', false]);
      store = new JobStore(directory);
      assert.deepEqual(store.get(id).progress, outcome === 'returned' ? null : journal);
    }
  } finally {
    globalThis.fetch = nativeFetch;
    fs.rmSync(directory, { recursive: true, force: true });
  }
});

test('normal chat completion retains an unfinished tool journal and directs explicit recovery', async () => {
  const { requestContext } = await import('./execution_context.js');
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'chat-unfinished-worker-'));
  const store = new JobStore(directory);
  let mode = 'accepted';
  let dispatches = 0;
  const router = await createChatRouter({
    buildServer: () => {
      const server = new McpServer({ name: 'unfinished-worker', version: '1' }, { instructions });
      server.registerTool('lyric_revise', { inputSchema: {} }, async () => {
        dispatches++;
        requestContext().onCheckpoint({
          version: 1,
          connector_semantic_identity:
            mode === 'invalid' ? '0'.repeat(64) : continuationSemanticIdentity(),
          status: mode === 'proposing' ? 'proposing' : 'accepted',
          input_draft: [ORIGINAL_LINE],
          accepted_lines: [ACCEPTED_WORKER],
          answered: { q: ACCEPTED_WORKER },
          connector_declarations: { seed: 16, writer: 'kitchen' },
        });
        if (mode === 'returned')
          return {
            content: [
              {
                type: 'text',
                text: JSON.stringify({
                  exit_code: 3,
                  status: 'parked',
                  final_draft: [FINAL_TOOL],
                  open: [1],
                }),
              },
            ],
          };
        throw new Error('transport lost after accepted progress');
      });
      return server;
    },
    Client,
    InMemoryTransport,
    apiKey: 'offline',
    limits: { ...CHAT_LIMITS, perIpPerMinute: 1000, perIpPerHour: 1000 },
    turnLimits: { ...LIMITS, maxSteps: 2 },
  });
  const app = express();
  app.use(express.json());
  app.use(
    createJobRouter({ store, recoverCheckpoint: (record) => router.recoverCheckpoint(record) })
  );
  app.use(router);
  const server = app.listen(0, '127.0.0.1');
  await once(server, 'listening');
  const url = `http://127.0.0.1:${server.address().port}`;
  const post = async (body) => {
    const response = await nativeFetch(url + '/chat', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(body),
    });
    return { status: response.status, body: await response.json() };
  };
  try {
    for (mode of ['accepted', 'proposing', 'invalid', 'returned']) {
      let modelCalls = 0;
      globalThis.fetch = async () =>
        response(++modelCalls === 1 ? [fc('lyric_revise')] : [{ text: 'The outer turn stopped.' }]);
      const id = crypto.randomBytes(32).toString('hex');
      const input = {
        request_id: id,
        message: 'Edit these words',
        task: { domain: 'lyrics', phase: 'edit' },
      };
      const result = await post(input);
      assert.equal(result.status, mode === 'returned' ? 200 : 503, JSON.stringify(result.body));
      const record = store.get(id);
      assert.equal(store.failure, null);
      if (mode === 'returned') {
        assert.equal(record.state, 'completed');
        assert.equal(record.progress, null);
        assert.deepEqual(result.body.artifact.final_draft, [FINAL_TOOL]);
        continue;
      }
      assert.equal(record.state, 'interrupted');
      assert.deepEqual(result.body.progress.accepted_lines, [ACCEPTED_WORKER]);
      assert.equal(result.body.interruption, 'worker_result_unavailable');
      assert.equal(typeof result.body.response.body.cost, 'number');
      assert.equal(result.body.response.body.tools[0].name, 'lyric_revise');
      assert.equal(new JobStore(directory).get(id).progress.accepted_lines[0], ACCEPTED_WORKER);
      if (mode === 'invalid') assert.equal(result.body.continuation, undefined);
      else {
        assert.deepEqual(result.body.continuation.lyric.final_draft, [ACCEPTED_WORKER]);
        assert.equal(result.body.continuation.lyric.resumable, mode !== 'proposing');
        assert.equal(result.body.continuation.task.artifact.certified, false);
      }
      const before = dispatches;
      const retry = await post(input);
      assert.equal(retry.status, 409);
      assert.equal(dispatches, before, 'the same receipt cannot dispatch again');
      if (mode === 'accepted') {
        const continued = await post({
          request_id: crypto.randomBytes(32).toString('hex'),
          continuation_id: id,
          message: 'continue',
        });
        assert.equal(continued.status, 200, JSON.stringify(continued.body));
        assert.deepEqual(continued.body.lyric.final_draft, [ACCEPTED_WORKER]);
        assert.equal(dispatches, before, 'outer reply does not replay the tool');
      }
      if (mode !== 'accepted') {
        const continued = await post({
          request_id: crypto.randomBytes(32).toString('hex'),
          continuation_id: id,
          message: 'continue',
        });
        assert.equal(continued.status, 409);
        assert.equal(dispatches, before, 'unsafe journals cannot authorize redispatch');
      }
    }
  } finally {
    globalThis.fetch = nativeFetch;
    server.close();
    server.closeAllConnections();
    fs.rmSync(directory, { recursive: true, force: true });
  }
});

test('completion receipts survive stored continuation trimming and remain host-owned', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'chat-repeat-receipts-'));
  const store = new JobStore(dir);
  const app = express();
  app.use(express.json({ limit: '2mb' }));
  let dispatched = 0;
  const original = [SYNTHETIC[0], SYNTHETIC[1]];
  const makeServer = () => {
    const mcp = new McpServer({ name: 'repeat-receipts', version: '1' }, { instructions });
    mcp.registerTool('lyric_revise', { inputSchema: {} }, async () => {
      dispatched++;
      return {
        content: [
          {
            type: 'text',
            text: JSON.stringify({
              exit_code: 3,
              status: 'stopped_with_open_lines',
              certified: false,
              final_draft: [original[0], SYNTHETIC[2]],
              loop_unresolved_lines: [1],
            }),
          },
        ],
      };
    });
    return mcp;
  };
  const router = await createChatRouter({
    buildServer: makeServer,
    Client,
    InMemoryTransport,
    apiKey: 'offline',
    limits: { ...CHAT_LIMITS, perIpPerMinute: 1000, perIpPerHour: 1000 },
    turnLimits: { ...LIMITS, maxSteps: 1, pruneMaxBytes: 1 },
  });
  app.use(createJobRouter({ store, recoverCheckpoint: (r) => router.recoverCheckpoint(r) }));
  app.use(router);
  const server = app.listen(0, '127.0.0.1');
  await once(server, 'listening');
  const url = `http://127.0.0.1:${server.address().port}/chat`;
  let revise = true;
  globalThis.fetch = async (_url, init) => {
    assert(
      !JSON.parse(init.body).systemInstruction.parts[0].text.includes('completed_revise_keys')
    );
    return response(
      revise
        ? [fc('lyric_revise', { draft: original, groups: '1,2' })]
        : [{ text: 'Discuss only.' }]
    );
  };
  const post = async (body) => {
    const r = await nativeFetch(url, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(body),
    });
    return { status: r.status, body: await r.json() };
  };
  try {
    let id = crypto.randomBytes(32).toString('hex');
    let r = await post({
      message: 'Edit this draft',
      request_id: id,
      task: { domain: 'lyrics', phase: 'edit', completed_revise_keys: ['f'.repeat(32)] },
    });
    assert.equal(r.status, 200);
    assert.equal(dispatched, 1);
    assert.equal(r.body.task.completed_revise_keys.length, 1);
    assert.notEqual(
      r.body.task.completed_revise_keys[0],
      'f'.repeat(32),
      'unsigned metadata ignored'
    );
    const forged = {
      history: r.body.history,
      workspace: r.body.workspace,
      lyric: r.body.lyric,
      task: { ...r.body.task, completed_revise_keys: [] },
      sig: r.body.sig,
    };
    assert.equal((await post({ message: 'continue', ...forged })).status, 400);
    assert.equal(
      (
        await post({
          message: 'continue',
          continuation_id: id,
          request_id: crypto.randomBytes(32).toString('hex'),
          task: { completed_revise_keys: [] },
        })
      ).status,
      400
    );
    revise = false;
    for (let i = 0; i < 2; i++) {
      const child = crypto.randomBytes(32).toString('hex');
      r = await post({ message: 'Discuss only.', request_id: child, continuation_id: id });
      assert.equal(r.status, 200);
      id = child;
    }
    assert(!JSON.stringify(r.body.history).includes('repeat_key'), 'whole completion turn removed');
    assert.equal(r.body.task.completed_revise_keys.length, 1);
    revise = true;
    const child = crypto.randomBytes(32).toString('hex');
    r = await post({
      message: 'Continue without restarting.',
      request_id: child,
      continuation_id: id,
    });
    assert.equal(r.status, 200);
    assert.equal(dispatched, 1, 'stored continuation refuses the repeat before tool dispatch');
    assert(r.body.tools.some((row) => /^ALREADY_DONE/.test(row.error || '')));
  } finally {
    globalThis.fetch = nativeFetch;
    await new Promise((resolve) => server.close(resolve));
    fs.rmSync(dir, { recursive: true, force: true });
  }
});
