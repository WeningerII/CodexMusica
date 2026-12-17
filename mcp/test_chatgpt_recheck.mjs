import test from 'node:test';
import { execFileSync } from 'node:child_process';
import assert from 'node:assert/strict';
import { BRIEFS } from './lyric_tools.js';
import { WorkflowSessions, verdictOf } from './workflow_sessions.js';
import { drawLines } from './corpus_lines.mjs';
import { POOL, storeFor, connectShared, data, call } from './chatgpt_revise_fixture.mjs';

test('edit session rechecks an uncertified stop and completes a check alone', async (t) => {
  const sessions = new WorkflowSessions({ store: storeFor(t).store });
  const client = await connectShared(t, sessions);
  const begin = async () => data(await call(client, 'begin_lyrics', { phase: 'edit' })).session_id;
  let session_id = await begin();
  const submit = async (name, args) => {
    const { operation_id } = data(await call(client, name, { session_id, ...args }));
    await sessions.wait(operation_id);
    const receipt = data(await call(client, 'get_operation', { operation_id }));
    assert.equal(receipt.status, 'completed');
    assert.equal(receipt.tool, name);
    session_id = receipt.session_id;
    return receipt;
  };
  const run = async (name, args) => {
    const receipt = await submit(name, args);
    assert(!receipt.tool_error, JSON.stringify(receipt.tool_result));
    return { ...receipt, verdict: verdictOf(receipt.tool_result) };
  };
  const blockedRevision = async (request) => {
    const health = t.mock.getter(BRIEFS, 'healthy', () => false);
    const recover = t.mock.method(BRIEFS, 'recover', () => false);
    try {
      const receipt = await submit('lyric_revise', request);
      assert.equal(receipt.tool_error, true);
      assert.match(receipt.tool_result.content[0].text, /BRIEF_LEDGER_UNAVAILABLE:/);
      assert.deepEqual(
        sessions.store.get(receipt.operation_id).intent.action.arguments.draft,
        request.draft
      );
      return receipt.outcome.call;
    } finally {
      recover.mock.restore();
      health.mock.restore();
    }
  };
  const pairs = execFileSync(
    'python3',
    [
      '-B',
      '-c',
      [
        'from quality import corpus_lines as corpus',
        'from random import Random',
        'options = next(a.choices for a in corpus._parser()._actions if a.dest == "pairs")',
        'print(Random(corpus.seed()).choice(options))',
      ].join('\n'),
    ],
    { cwd: new URL('../lyric-harness/', import.meta.url), encoding: 'utf8' }
  ).trim();
  const draw = drawLines({
    n: POOL.length,
    tag: 'edit-session/recheck',
    pairs,
    letters: true,
    unlikeSpelling: true,
    nonwords: POOL.length,
  });
  let control;
  for (const [index, candidate] of draw.pairs.entries()) {
    const { verdict: recovered } = await run('lyric_recover', { lines: candidate });
    assert.match(recovered.meaning, /leave meter unjudged/);
    assert.ok(recovered.refusals.some((row) => row.coordinate === 'meter'));
    if (!recovered.mandate.groups) continue;
    const {
      lines,
      mandate: { groups },
    } = recovered;
    const { verdict } = await run('lyric_check', { groups, lines });
    if (verdict.exit_code === 0) {
      session_id = await begin();
      control = { lines, groups, unread: draw.nonwords[index] };
      break;
    }
    assert.equal(verdict.exit_code, 3);
  }
  assert.ok(control, `no clean pair for draw seed ${draw.seed}`);
  const { lines, groups, unread } = control;
  const request = { draft: lines, groups };
  const recoverCall = await blockedRevision(request);
  assert.deepEqual(recoverCall, { tool: 'lyric_recover', args: {} });
  const { verdict: reread } = await run(recoverCall.tool, {
    ...recoverCall.args,
    lines: request.draft,
  });
  assert.deepEqual(reread.lines, request.draft);
  assert.deepEqual(reread.mandate.groups, request.groups);
  const draft = lines.slice();
  draft[draft.length - 1] = lines.at(-1).replace(/[A-Za-z']+([^A-Za-z']*)$/, unread + '$1');
  const revise = (await client.listTools()).tools.find((tool) => tool.name === 'lyric_revise');
  const attempts = revise.inputSchema.properties.attempts.minimum;
  assert.ok(Number.isInteger(attempts));
  const stopped = await run('lyric_revise', { draft, groups, attempts });
  assert.equal(stopped.verdict.exit_code, 2);
  assert.equal(stopped.verdict.certified, false);
  const continuation = stopped.tool_result.content[0].text
    .split('\n\n')
    .find((paragraph) => paragraph.startsWith('CONTINUE:'));
  assert.match(continuation, /lyric_check.*Follow that check's `outcome`/);
  assert.doesNotMatch(continuation, /lyric_revise/);
  const exportCall = await blockedRevision({ ...request, new_run: true });
  assert.equal(exportCall.tool, 'lyric_revise');
  assert.deepEqual(exportCall.args, { recover_only: true });
  const exported = await call(client, exportCall.tool, { session_id, ...exportCall.args });
  assert.equal(JSON.parse(exported.content[0].text).status, 'recovered_artifact');
  const next = stopped.verdict.outcome.call;
  assert.equal(next.tool, 'lyric_check');
  const oldSession = session_id;
  const check = await run(next.tool, { ...next.args, groups, lines });
  assert.match(check.verdict.not_checked.join(' '), /meter/i);
  assert.equal(check.verdict.exit_code, 0);
  assert.equal(check.verdict.certified, true);
  assert.match(check.verdict.meaning, /Check complete/);
  assert.deepEqual(check.verdict.blocking, []);
  assert.equal(check.verdict.next_call, undefined);
  assert.deepEqual(check.verdict.outcome, { kind: 'finished' });
  const full = data(
    await call(client, 'get_operation', { operation_id: check.operation_id, detail: 'full' })
  );
  const measured = verdictOf(full.tool_result);
  assert.equal(measured.blueprint_declared, false);
  assert.equal(
    measured.coverage.obligations.find((row) => row.id === 'meter:draft')?.status,
    'not_requested'
  );
  for (const field of ['flags', 'whole_flags', 'coverage', 'unreadable'])
    assert.ok(Object.hasOwn(verdictOf(full.tool_result), field), field);
  const refused = await call(client, 'lyric_revise', {
    session_id: oldSession,
    draft: lines,
    groups,
    new_run: true,
  });
  assert.equal(refused.isError, true);
  assert.match(refused.content[0].text, /SESSION_FINISHED:.*begin_lyrics/);
  session_id = await begin();
  const revised = await run('lyric_revise', { draft: lines, groups, new_run: true });
  assert.equal(revised.verdict.exit_code, 0);
  assert.equal(revised.verdict.status, 'finished_clean');
  assert.equal(revised.verdict.certified, true);
});
