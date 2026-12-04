import nativeTest from 'node:test';
import assert from 'node:assert/strict';
import groupRegistry from '../scripts/ci_node_test_groups.js';
import { joinedLines, otherPhones } from './joined_line_fixture.mjs';
const groupedTests = groupRegistry.createRegistrar(nativeTest, 'mcp/test_pronunciation_native.mjs');
const test = groupedTests.test;

// The lines are drawn by seed from the song collection (the owner's rule,
// 1 Dec 2026: no typed writing in tests), as joined_line_fixture.mjs says:
// a line whose first two words are joined by a double hyphen, so its last
// word is token n under v1 and n + 1 under v2, and a line whose last word
// does not rhyme with it. The voices line is built from the joined pair, a
// drawn word read two ways and a made-up word.
const F = joinedLines({ tag: 'pronunciation-native' });
console.log(`pronunciation native draw: ${F.draw}, passed over [${F.passedOver.join('; ')}]`);
const [JA, JB] = F.joinWords;
const { v1: T1, v2: T2 } = F.end;
const endChoice = (source) => ({
  line: F.joined,
  token: T1,
  word: F.end.word,
  phones: F.end.phones,
  basis: 'dictionary',
  source,
});
const START = () => ({
  draft: [F.joined, F.plain],
  groups: `1.T${T1},2.end`,
  returns: `1.T${T1},2.T${F.plainEnd.tokens}`,
  numbering: 'v1',
  pronunciations: [endChoice('test: chosen end word')],
  writer: 'interview',
  attempts: 1,
  max_rounds: 1,
  backtrack: 0,
});

test('native client copies an actual voices option marker and ambiguous unmarked reuse refuses', async () => {
  const { InMemoryTransport } = await import('@modelcontextprotocol/sdk/inMemory.js');
  const { buildServer } = await import('./tools.js');
  const { connectConnector } = await import('./client.js');
  const { _workerInternals } = await import('./lyric_tools.js');
  const server = buildServer({ task: { domain: 'lyrics', phase: 'edit' } });
  const [a, b] = InMemoryTransport.createLinkedPair();
  await server.connect(a);
  const client = await connectConnector({
    task: { domain: 'lyrics', phase: 'edit' },
    transport: b,
  });
  const input = {
    lines: [
      `${JA}--${JB} (${JB}) ${F.heteronym} ${F.heteronym} ${F.nonword}`,
      `${F.plain.match(/[A-Za-z']+/)[0]} ${F.heteronym} ${F.heteronym}`,
    ],
    scheme: 'AA',
    voices: true,
  };
  const parsed = (r) => {
    assert(!r.isError, JSON.stringify(r));
    return r.content
      .filter((b) => b.type === 'text')
      .map((b) => {
        try {
          return JSON.parse(b.text);
        } catch {
          return null;
        }
      })
      .find((v) => Number.isInteger(v?.exit_code));
  };
  try {
    const first = parsed(await client.call('lyric_check', input));
    const option = first.pronunciation_options.items.find(
      (o) => o.line === input.lines[0] && o.token === 4
    );
    assert(option, JSON.stringify(first.pronunciation_options));
    assert.equal(option.numbering, 'v2+voices');
    const choice = {
      line: option.line,
      token: option.token,
      word: option.word,
      phones: option.dictionary_readings[0].phones,
      basis: 'dictionary',
      source: 'test: explicit reading from returned options',
      numbering: option.numbering,
    };
    const selected = parsed(
      await client.call('lyric_check', { ...input, pronunciations: [choice] })
    );
    assert.equal(selected.measurement_status, 'graded');
    assert.equal(selected.pronunciations[0].numbering, option.numbering);
    assert.equal(selected.pronunciations[0].token, option.token);
    const { numbering: _numbering, ...unmarked } = choice;
    const refused = await client.call('lyric_check', { ...input, pronunciations: [unmarked] });
    assert.match(JSON.stringify(refused), /numbering|ambiguous/i);
    const record = parsed(refused);
    assert.equal(record.measurement_status, 'refused');
    assert.equal(choice.numbering, 'v2+voices', 'client does not mutate the producer evidence');
    const legacy = {
      lines: [F.joined, F.plain],
      groups: `1.T${T1},2.end`,
      numbering: 'v1',
      pronunciations: [{ ...endChoice('test: chosen end word'), numbering: 'v1' }],
    };
    const migrated = parsed(await client.call('lyric_check', legacy));
    assert(migrated.pronunciations, JSON.stringify(migrated));
    assert.equal(migrated.pronunciations[0].token, T2);
    assert.equal(migrated.pronunciations[0].numbering, 'v2');
    assert.equal(migrated.numbered_mandate.groups, `1.T${T2},2.end`);
    assert.equal(migrated.numbered_mandate.numbering, 'v2');
    assert(migrated.numbering_notices.some((n) => n.includes(`${T1} -> ${T2}`)));
    assert.match(migrated.report, new RegExp(`NUMBERING: token ${T1} -> ${T2}`));
    const normalized = parsed(
      await client.call('lyric_check', {
        ...legacy,
        ...migrated.numbered_mandate,
        pronunciations: migrated.pronunciations,
      })
    );
    assert.deepEqual(normalized.pronunciations, migrated.pronunciations);
    assert.deepEqual(normalized.numbered_mandate, migrated.numbered_mandate);
    const start = START();
    assert.equal(Object.hasOwn(start.pronunciations[0], 'numbering'), false);
    const firstRun = parsed(await client.call('lyric_revise', start));
    assert.equal(firstRun.exit_code, 4, JSON.stringify(firstRun));
    assert.equal(firstRun.pronunciations[0].token, T2);
    assert.equal(firstRun.pronunciations[0].numbering, 'v2');
    const nextArgs = {
      run_id: firstRun.run_id,
      run_revision: firstRun.run_revision,
      ...firstRun.numbered_mandate,
      pronunciations: firstRun.pronunciations,
    };
    const changedPhones = await client.call('lyric_revise', {
      ...nextArgs,
      pronunciations: [
        { ...firstRun.pronunciations[0], phones: otherPhones(firstRun.pronunciations[0].phones) },
      ],
    });
    assert.equal(changedPhones.isError, true);
    assert.match(JSON.stringify(changedPhones), /pronunciations/);
    const mixedMarker = await client.call('lyric_revise', { ...nextArgs, numbering: 'v1' });
    assert.equal(
      mixedMarker.isError,
      true,
      'normalized positions with original marker are different'
    );
    const mixedPosition = await client.call('lyric_revise', { ...nextArgs, groups: start.groups });
    assert.equal(
      mixedPosition.isError,
      true,
      'original positions with normalized marker are different'
    );
    const changedMember = await client.call('lyric_revise', {
      ...nextArgs,
      groups: `1.T${T2 + 1},2.end`,
    });
    assert.equal(changedMember.isError, true);
    assert.match(JSON.stringify(changedMember), /groups/);
    const originalAgain = parsed(
      await client.call('lyric_revise', {
        run_id: firstRun.run_id,
        run_revision: firstRun.run_revision,
        groups: start.groups,
        returns: start.returns,
        numbering: start.numbering,
        pronunciations: start.pronunciations,
      })
    );
    assert.equal(originalAgain.exit_code, 4);
    nextArgs.run_revision = originalAgain.run_revision;
    // A normalized resend is equivalent, but the state retains the original
    // source arguments so the existing worker identity is byte-for-byte stable.
    const again = parsed(await client.call('lyric_revise', nextArgs));
    assert.equal(again.exit_code, 4, JSON.stringify(again));
    const { RUNS } = await import('./lyric_tools.js');
    const { decodeState, encodeState } = await import('./state_codec.js');
    assert.deepEqual(
      decodeState(again.state).connector_declarations.pronunciations,
      start.pronunciations
    );
    assert.equal(decodeState(again.state).connector_declarations.groups, start.groups);
    RUNS.map.clear();
    await _workerInternals.kill();
    const unsealed = decodeState(again.state);
    delete unsealed.cursor_seal;
    const unsupportedAlias = await client.call('lyric_revise', {
      state: encodeState(unsealed),
      ...again.numbered_mandate,
      pronunciations: again.pronunciations,
    });
    assert.equal(
      parsed(unsupportedAlias).exit_code,
      4,
      'unsealed equivalent coordinates are checked independently by Python'
    );
    const replay = parsed(
      await client.call('lyric_revise', {
        state: again.state,
        ...again.numbered_mandate,
        pronunciations: again.pronunciations,
      })
    );
    assert.equal(replay.exit_code, 4, JSON.stringify(replay));
    assert.deepEqual(
      decodeState(replay.state).connector_declarations.pronunciations,
      start.pronunciations
    );
  } finally {
    await client.close();
    await server.close();
    await _workerInternals.kill();
  }
});

test('edit sessions accept returned numbering through the authoritative continuation check', async () => {
  const { WorkflowSessions, verdictOf } = await import('./workflow_sessions.js');
  const { JobStore } = await import('./job_store.js');
  const { _workerInternals } = await import('./lyric_tools.js');
  const { decodeState } = await import('./state_codec.js');
  const sessions = new WorkflowSessions({ store: new JobStore() });
  let id = sessions.open('lyrics', { phase: 'edit' }).session_id;
  const revise = async (args) => {
    const operation = sessions.submit(id, 'lyrics', 'lyric_revise', args);
    await sessions.wait(operation.operation_id);
    id = operation.operation_id;
    return sessions.store.get(id).response.body.result;
  };
  const start = START();
  try {
    const first = verdictOf(await revise(start));
    assert.equal(first?.exit_code, 4);
    const normalized = {
      ...first.numbered_mandate,
      pronunciations: first.pronunciations,
    };
    const again = await revise(normalized);
    assert(!again.isError, JSON.stringify(again));
    const verdict = verdictOf(again);
    assert.equal(verdict.exit_code, 4);
    assert.equal(decodeState(verdict.state).connector_declarations.groups, start.groups);
    assert.deepEqual(
      decodeState(verdict.state).connector_declarations.pronunciations,
      start.pronunciations
    );
    for (const changed of [
      { ...normalized, numbering: 'v1' },
      { ...normalized, groups: start.groups },
      { ...normalized, groups: `1.T${T2 + 1},2.end` },
      {
        ...normalized,
        pronunciations: [
          { ...first.pronunciations[0], phones: otherPhones(first.pronunciations[0].phones) },
        ],
      },
      { ...normalized, draft: [F.other, F.plain] },
    ]) {
      const refused = await revise(changed);
      assert.equal(refused.isError, true, JSON.stringify(refused));
    }
    // Failed resends retain the original pending run and its own arguments.
    const original = await revise({
      groups: start.groups,
      returns: start.returns,
      numbering: start.numbering,
      pronunciations: start.pronunciations,
    });
    assert(!original.isError, JSON.stringify(original));
    assert.equal(verdictOf(original).exit_code, 4);
  } finally {
    await _workerInternals.kill();
  }
});

groupedTests.complete();
