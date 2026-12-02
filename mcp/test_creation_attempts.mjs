// A screen or grade that ran but left no receipt is an ATTEMPT: the refusal
// that follows tells "not run" from "ran but did not answer" and "measured but
// not kept", and names the move that works. Offline: receipts are recorded
// from verdict fixtures, and the session-layer case stubs only the grade.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createHash, randomBytes } from 'node:crypto';
import { LEXICON_MANIFEST } from './lexicon_basis.js';
import { creationRefusal, recordCreation, creationQualified } from './lyric_workflow.js';
import { _verdictInternals } from './lyric_tools.js';
import { stated } from './statement_fixture.mjs';
import { sungLines } from './corpus_lines.mjs';
import { JobStore } from './job_store.js';
import { INTEGRATION, WorkflowSessions, executeNative } from './workflow_sessions.js';

const sha = (v) => createHash('sha256').update(JSON.stringify(v)).digest('hex');
const fresh = () => ({ domain: 'lyrics', phase: 'create' });
const sweepArgs = stated({ seed_from: 10, count: 10, want: ['lines<=30'] });
const planArgs = { seed: 16, wants: ['lines<=30'] };
// Drawn by seed from the song collection (the owner's rule, 1 Dec 2026: no
// typed writing in tests): the plan's two-line draft, and another draft of the
// same plan. Only their identity matters here.
const [draft, other] = (() => {
  const lines = sungLines({ n: 4, tag: 'creation-attempts/drafts', words: '4-8', plain: true });
  return [lines.slice(0, 2), lines.slice(2, 4)];
})();
// The words a screen is recorded for: the draft's two end words.
const SCREEN_WORDS = draft.map((line) =>
  line
    .match(/[A-Za-z]+(?:'[A-Za-z]+)*/g)
    .at(-1)
    .toLowerCase()
);
const OVERFLOW_HEADLINE =
  'REFUSED — song printed more than this connector can carry: its report ran past the 1 MiB output cap. The latest checkpoint and usage record remain available.';

function planReceipt(seed = 16) {
  const request = {
    seed,
    // The planner echoes the form it planned: `open` when the request
    // names none (2026-10-27, D7).
    form: 'open',
    lines: null,
    relation: '',
    functions: null,
    title: '',
    narrative: false,
    wants: ['lines<=30'],
  };
  const plan = {
    plan_version: 3,
    request,
    total_lines: 2,
    line_slots: [{}, {}],
    sections: [{ name: 'VERSE' }],
  };
  return { exit_code: 0, plan, plan_sha256: sha(plan), plan_request: request };
}
const V1 = LEXICON_MANIFEST.versions.find((v) => v.id === 'v1');
function gradeReceipt(p, lines = draft) {
  return {
    ..._verdictInternals.verdictOf({
      code: 3,
      stdout: '',
      stderr: '',
      lyric_result: {
        version: 1,
        status: 'graded',
        command: 'song',
        coverage: {
          scope: 'requested_layers',
          certified: true,
          pairs_mandated: 1,
          pairs_judged: 1,
          pairs_refused: 0,
          obligations: [
            { id: 'floor:draft', layer: 'floor', status: 'answered' },
            { id: 'rhyme:1:2:A', layer: 'rhyme', status: 'answered' },
          ],
          refused_obligations: [],
        },
        final_draft: lines,
        findings: [],
        lexicon: { supplement_id: V1.id, sha256: V1.sha256 },
      },
    }),
    plan_sha256: p.plan_sha256,
  };
}
// The bridge's own overflow refusal, through the real verdict reader.
const overflowVerdict = () =>
  _verdictInternals.verdictOf({ code: 2, stdout: `  ${OVERFLOW_HEADLINE}\n`, stderr: '' });
// A crash: the harness died with no authenticated record and no headline.
const crashVerdict = () =>
  _verdictInternals.verdictOf({ code: -1, stdout: '', stderr: 'worker died' });
function swept(t) {
  recordCreation(t, 'lyric_sweep', sweepArgs, { exit_code: 0, accepted_shown: [16, 17] });
}
// Swept and planned: the word-check follows the plan, so none is on record yet.
function unscreened(t) {
  swept(t);
  const p = planReceipt();
  recordCreation(t, 'lyric_plan', planArgs, p);
  assert.ok(t.workflow.plan);
  return p;
}
function planned(t) {
  const p = unscreened(t);
  recordCreation(t, 'lyric_screen', { words: SCREEN_WORDS }, { exit_code: 0 });
  assert.equal(t.workflow.screen.plan_sha256, p.plan_sha256);
  return p;
}
const revise = (t, lines = draft) => creationRefusal(t, 'lyric_revise', { seed: 16, draft: lines });
const grade = (t) => creationRefusal(t, 'lyric_grade', { seed: 16, draft });

test('a screen that ran but did not answer is told apart from a screen never run', () => {
  const t = fresh();
  unscreened(t);
  const never = grade(t);
  assert.equal(
    never,
    'CREATION_ORDER: lyric_grade needs one answered lyric_screen under this plan, and none is on record for it.'
  );
  recordCreation(
    t,
    'lyric_screen',
    { words: SCREEN_WORDS },
    _verdictInternals.verdictOf({ code: 2, stdout: '  REFUSED — no tagger\n', stderr: '' })
  );
  assert.equal(t.workflow.screen, null);
  const told = grade(t);
  assert.ok(told.startsWith(never), told);
  assert.match(told, /lyric_screen ran in this session but did not answer \(exit 2/);
  assert.match(told, /its report names why/);
  assert.match(told, /call lyric_screen again once that cause is fixed/);
  // An overflowing screen names a smaller request: the same one overflows again.
  recordCreation(t, 'lyric_screen', { words: SCREEN_WORDS }, overflowVerdict());
  assert.match(grade(t), /with a smaller request/);
  // A screen that answers removes the attempt, and the grade is admitted.
  recordCreation(t, 'lyric_screen', { words: SCREEN_WORDS }, { exit_code: 3 });
  assert.equal(t.workflow.screen_attempt, undefined);
  assert.equal(grade(t), null);
});

test('an overflowing grade tells the next revise of that draft, and only that draft', () => {
  const t = fresh();
  planned(t);
  recordCreation(t, 'lyric_grade', { seed: 16, draft }, overflowVerdict());
  assert.equal(t.workflow.grade, null);
  assert.equal(t.workflow.grade_attempt.cause, 'overflow');
  const told = revise(t);
  assert.match(told, /^CREATION_GRADE: lyric_grade must answer for this exact draft/);
  assert.match(told, /ran on this exact draft but did not answer with a grade receipt/);
  assert.match(told, /exit 2, measurement_status no_authenticated_verdict/);
  assert.match(told, /printed more than this connector can carry/);
  assert.match(told, /Grading this same draft again returns the same result/);
  assert.match(told, /that limit is this session's, not the song's/);
  assert.match(told, /a different draft of this plan's 2 lines/);
  // The song's length is the user's: no message asks for a shorter song.
  assert.doesNotMatch(told, /shorter draft|plan fewer lines/);
  // Another draft of the plan was never graded: the plain text, no attempt.
  assert.equal(
    revise(t, other),
    'CREATION_GRADE: lyric_grade must answer for this exact draft and canonical plan before revision starts.'
  );
});

test('a crashed grade names its report and a regrade of the same draft', () => {
  const t = fresh();
  planned(t);
  recordCreation(t, 'lyric_grade', { seed: 16, draft }, crashVerdict());
  assert.equal(t.workflow.grade_attempt.cause, 'other');
  const told = revise(t);
  assert.match(told, /did not answer with a grade receipt \(exit -1/);
  assert.match(told, /its report names why/);
  assert.match(told, /call lyric_grade again on this draft once it is fixed/);
  assert.doesNotMatch(told, /plan fewer lines/);
});

test('the attempt is not a receipt; a qualifying grade or a recorded plan clears it', () => {
  const t = fresh();
  const p = planned(t);
  recordCreation(t, 'lyric_grade', { seed: 16, draft }, overflowVerdict());
  // Only an attempt: revision is still refused, and the song cannot qualify.
  assert.match(revise(t), /^CREATION_GRADE/);
  recordCreation(t, 'lyric_revise', { seed: 16, draft }, { exit_code: 0 });
  assert.equal(creationQualified(t), false);
  recordCreation(t, 'lyric_grade', { seed: 16, draft }, gradeReceipt(p));
  assert.ok(t.workflow.grade);
  assert.equal(t.workflow.grade_attempt, undefined);
  assert.equal(revise(t), null);
  recordCreation(t, 'lyric_grade', { seed: 16, draft }, crashVerdict());
  assert.ok(t.workflow.grade_attempt);
  recordCreation(t, 'lyric_plan', planArgs, p);
  assert.equal(t.workflow.grade_attempt, undefined);
});

test('a tool error or a missing verdict records nothing, attempt included', () => {
  const t = fresh();
  planned(t);
  recordCreation(t, 'lyric_grade', { seed: 16, draft }, overflowVerdict(), true);
  recordCreation(t, 'lyric_grade', { seed: 16, draft }, null);
  assert.equal(t.workflow.grade_attempt, undefined);
  assert.equal(
    revise(t),
    'CREATION_GRADE: lyric_grade must answer for this exact draft and canonical plan before revision starts.'
  );
  const s = fresh();
  unscreened(s);
  recordCreation(s, 'lyric_screen', { words: ['a'] }, overflowVerdict(), true);
  assert.equal(s.workflow.screen_attempt, undefined);
});

test('the store refusing a measured grade as too large is told, and the next revise says why', async () => {
  const store = new JobStore(null);
  const big = 'x'.repeat(9 * 1024 * 1024 + 4096);
  const execute = async (session, name, args) => {
    if (name !== 'lyric_grade') return executeNative(session, name, args);
    // The grade measured and recorded its receipt; its result is over the
    // size one receipt keeps.
    const next = structuredClone(session);
    const p = planReceipt();
    recordCreation(next.native.task, name, { ...args, draft }, gradeReceipt(p));
    assert.ok(next.native.task.workflow.grade);
    const verdict = { ...gradeReceipt(p), padding: big };
    return {
      session: next,
      result: { content: [{ type: 'text', text: JSON.stringify(verdict) }] },
    };
  };
  const sessions = new WorkflowSessions({ store, execute });
  // Seed a new-song session that has swept, planned and screened.
  const session = sessions.fresh('lyrics');
  planned(session.native.task);
  const id = randomBytes(32).toString('hex');
  store.begin(id, { request_id: id, integration: INTEGRATION, action: 'open' }, {}, { session });
  store.complete(id, 200, { session, result: { content: [] } });

  const graded = sessions.submit(id, 'lyrics', 'lyric_grade', { seed: 16, draft });
  await sessions.wait(graded.operation_id);
  const read = sessions.status(graded.operation_id, 'lyrics');
  assert.equal(read.status, 'completed');
  assert.equal(read.tool_error, true);
  assert.ok(read.session_id, 'the refused call still continues the session');
  const text = read.tool_result.content[0].text;
  assert.match(text, /^SESSION_RESULT_NOT_KEPT: lyric_grade ran/);
  assert.match(text, /over the 9437184-byte limit this session can keep/);
  assert.match(text, /nothing the call produced was kept/);
  assert.match(text, /that limit is this session's, not the song's/);
  assert.doesNotMatch(text, /shorter draft|plan fewer lines/);
  assert.match(
    text,
    /call lyric_grade on a different draft of this plan \(it may be too large as well\)/
  );
  // The kept session is the pre-call one: no grade receipt, an attempt marked.
  const kept = sessions.record(read.session_id, 'lyrics').session.native.task.workflow;
  assert.equal(kept.grade, null);
  assert.deepEqual(
    { cause: kept.grade_attempt.cause, exit: kept.grade_attempt.exit_code },
    { cause: 'not_kept', exit: 3 }
  );
  assert.equal(kept.grade_attempt.measurement_status, 'graded');

  // A real revise of the same draft through the real client is refused before
  // dispatch, and says the draft was measured but not kept.
  const revised = sessions.submit(read.session_id, 'lyrics', 'lyric_revise', { seed: 16, draft });
  await sessions.wait(revised.operation_id);
  const refusal = sessions.status(revised.operation_id, 'lyrics').tool_result.content[0].text;
  assert.match(refusal, /^CREATION_GRADE: lyric_grade must answer for this exact draft/);
  assert.match(refusal, /measured this exact draft \(exit 3, measurement_status graded\)/);
  assert.match(refusal, /nothing it produced was kept/);
  assert.match(refusal, /Grading this same draft again returns the same result/);
  assert.doesNotMatch(refusal, /shorter draft|plan fewer lines/);
});

// A grade too large to keep that ALSO found the plan stale: the session keeps
// what the grade found, so the way on is still a new plan, and the refusal
// says so rather than offering the same grade again.
test('a grade too large to keep that found the plan stale keeps the stale-plan way on', async () => {
  const store = new JobStore(null);
  const big = 'x'.repeat(9 * 1024 * 1024 + 4096);
  const execute = async (session, name, args) => {
    if (name !== 'lyric_grade') return executeNative(session, name, args);
    // The grade built seed 16's plan again and got another plan.
    const next = structuredClone(session);
    const rebuilt = planReceipt();
    rebuilt.plan.sections = [{ name: 'VERSE' }, { name: 'VERSE' }];
    rebuilt.plan_sha256 = sha(rebuilt.plan);
    recordCreation(next.native.task, name, { ...args, draft }, gradeReceipt(rebuilt));
    assert.equal(next.native.task.workflow.grade_attempt.cause, 'plan_changed');
    const verdict = { ...gradeReceipt(rebuilt), padding: big };
    return {
      session: next,
      result: { content: [{ type: 'text', text: JSON.stringify(verdict) }] },
    };
  };
  const sessions = new WorkflowSessions({ store, execute });
  const session = sessions.fresh('lyrics');
  planned(session.native.task);
  const id = randomBytes(32).toString('hex');
  store.begin(id, { request_id: id, integration: INTEGRATION, action: 'open' }, {}, { session });
  store.complete(id, 200, { session, result: { content: [] } });

  const graded = sessions.submit(id, 'lyrics', 'lyric_grade', { seed: 16, draft });
  await sessions.wait(graded.operation_id);
  const read = sessions.status(graded.operation_id, 'lyrics');
  assert.equal(read.tool_error, true);
  const text = read.tool_result.content[0].text;
  assert.match(text, /^SESSION_RESULT_NOT_KEPT: lyric_grade ran/);
  assert.match(text, /the planner changed after lyric_plan ran/);
  assert.match(text, /Call lyric_plan again with seed 16/);
  assert.doesNotMatch(text, /Grading the same draft again/);
  // The finding is kept (below), so the text does not say nothing was.
  assert.doesNotMatch(text, /nothing the call produced was kept/);
  assert.match(
    text,
    /so it was not saved\. The session recorded what it found: lyric_grade rebuilt/
  );
  const kept = sessions.record(read.session_id, 'lyrics').session.native.task.workflow;
  assert.equal(kept.grade, null);
  assert.equal(kept.grade_attempt.cause, 'plan_changed');
  // A real revise through the real client is told to plan again, before
  // anything runs.
  const again = sessions.submit(read.session_id, 'lyrics', 'lyric_revise', { seed: 16 });
  await sessions.wait(again.operation_id);
  const refusal = sessions.status(again.operation_id, 'lyrics').tool_result.content[0].text;
  assert.match(refusal, /^CREATION_ORDER: lyric_grade rebuilt seed 16's plan/);
  assert.match(refusal, /NEXT: lyric_plan with seed 16/);
});

// Only a grade finds a plan stale. A sweep, screen or plan the gate admits
// while the plan is stale, and whose result is too large to keep, found
// nothing about the plan: its refusal names its own way on.
test('a result too large to keep from a tool other than the grade keeps its own way on', async () => {
  const big = 'x'.repeat(9 * 1024 * 1024 + 4096);
  for (const [name, args] of [
    ['lyric_sweep', stated({ seed_from: 40, count: 2, want: ['lines<=30'] })],
    ['lyric_screen', { words: ['a'] }],
    ['lyric_plan', planArgs],
  ]) {
    const store = new JobStore(null);
    const execute = async (session, tool) => {
      assert.equal(tool, name);
      return {
        session: structuredClone(session),
        result: {
          content: [{ type: 'text', text: JSON.stringify({ exit_code: 0, padding: big }) }],
        },
      };
    };
    const sessions = new WorkflowSessions({ store, execute });
    const session = sessions.fresh('lyrics');
    const t = session.native.task;
    planned(t);
    recordCreation(t, 'lyric_screen', { words: ['a'] }, { exit_code: 0 });
    const rebuilt = planReceipt();
    rebuilt.plan.sections = [{ name: 'VERSE' }, { name: 'VERSE' }];
    rebuilt.plan_sha256 = sha(rebuilt.plan);
    recordCreation(t, 'lyric_grade', { seed: 16, draft }, gradeReceipt(rebuilt));
    assert.equal(t.workflow.grade_attempt.cause, 'plan_changed');
    const id = randomBytes(32).toString('hex');
    store.begin(id, { request_id: id, integration: INTEGRATION, action: 'open' }, {}, { session });
    store.complete(id, 200, { session, result: { content: [] } });
    const op = sessions.submit(id, 'lyrics', name, structuredClone(args));
    await sessions.wait(op.operation_id);
    const text = sessions.status(op.operation_id, 'lyrics').tool_result.content[0].text;
    assert.match(text, new RegExp(`^SESSION_RESULT_NOT_KEPT: ${name} ran`), name);
    assert.doesNotMatch(text, /It also found|rebuilt seed/, name);
    assert.match(text, new RegExp(`Send ${name} again with a smaller request\\.`), name);
  }
});

// A REVISE AFTER A GRADE (writer plan, stage 2). The gate restored every plan
// declaration from its own record and, for the draft, kept only a fingerprint:
// the caller had to send the whole graded draft again, unchanged, and one that
// changed a line was refused without being told which call keeps the change.
// The graded draft's text is now kept beside its fingerprint.
test('a revise after a grade takes the graded draft from the record', () => {
  const t = fresh();
  const p = planned(t);
  // Nothing graded under this plan: the refusal says what is missing and names
  // the call that supplies it.
  const none = creationRefusal(t, 'lyric_revise', { seed: 16 });
  assert.equal(
    none,
    'CREATION_GRADE: no graded draft is on record for this plan, and this call sent none. ' +
      'Call lyric_grade with seed 16 and the complete 2-line draft; lyric_revise then takes ' +
      'that graded draft from the record.'
  );
  // A grade that ran and left no receipt is told apart from one never run.
  recordCreation(t, 'lyric_grade', { seed: 16, draft }, crashVerdict());
  const crashed = creationRefusal(t, 'lyric_revise', { seed: 16 });
  assert.ok(crashed.startsWith(none), crashed);
  assert.match(
    crashed,
    /lyric_grade ran on the draft last sent to it but did not answer with a grade receipt \(exit -1/
  );
  assert.doesNotMatch(crashed, /this exact draft|this same draft|this draft/);

  recordCreation(t, 'lyric_grade', { seed: 16, draft }, gradeReceipt(p));
  assert.deepEqual(t.workflow.grade.draft, draft);
  // No draft sent: the graded one is used, as a copy.
  const args = { seed: 16 };
  assert.equal(creationRefusal(t, 'lyric_revise', args), null);
  assert.deepEqual(args.draft, draft);
  assert.notEqual(args.draft, t.workflow.grade.draft);
  // The graded draft sent again is admitted, as before.
  assert.equal(revise(t), null);
  // A different draft is refused: the lines that differ are named, and so are
  // both ways on, so the change is neither revised unseen nor thrown away.
  const one = [draft[0], other[1]];
  assert.equal(
    revise(t, one),
    'CREATION_GRADE: lyric_grade must answer for this exact draft and canonical plan before revision starts. ' +
      'This draft is not the one lyric_grade graded under this plan: line 2 differs. ' +
      'To revise the graded draft, send this call again without a draft. ' +
      'To keep this draft, call lyric_grade with seed 16 and this draft first.'
  );
  assert.match(revise(t, other), /: lines 1, 2 differ\. /);

  // A grade recorded before the text was kept holds a fingerprint only: no
  // draft can be taken from it, and neither refusal offers that.
  delete t.workflow.grade.draft;
  assert.match(
    creationRefusal(t, 'lyric_revise', { seed: 16 }),
    /^CREATION_DRAFT: the exact complete draft is required\. Send this same call again with the exact draft lyric_grade graded/
  );
  assert.equal(
    revise(t, one),
    'CREATION_GRADE: lyric_grade must answer for this exact draft and canonical plan before revision starts. ' +
      'This draft is not the one lyric_grade graded under this plan. ' +
      'To keep this draft, call lyric_grade with seed 16 and this draft first.'
  );
  assert.equal(revise(t), null);
});

// A run that is under way keeps its own draft: the graded draft is the one
// the run STARTED from, and filling it in would answer a pending question
// against a draft the run has already moved on from.
test('a continuing run with no draft is not handed the graded draft', () => {
  const t = fresh();
  const p = planned(t);
  recordCreation(t, 'lyric_grade', { seed: 16, draft }, gradeReceipt(p));
  recordCreation(t, 'lyric_revise', { seed: 16, draft }, { exit_code: 4 });
  const carried = { seed: 16 };
  const args = { seed: 16, answer: '<line>' };
  assert.match(
    creationRefusal(t, 'lyric_revise', args, carried),
    /^CREATION_DRAFT: the exact complete draft is required\./
  );
  assert.equal(args.draft, undefined);
  // A new run under the same plan starts from the graded draft again.
  const again = { seed: 16, new_run: true };
  assert.equal(creationRefusal(t, 'lyric_revise', again, carried), null);
  assert.deepEqual(again.draft, draft);
});
