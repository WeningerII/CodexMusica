// Actual worker, staged lexicon and MCP handler; the caller supplies lyrics.
// No provider or model credentials are used.
import assert from 'node:assert/strict';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js';
import { buildServer } from './tools.js';
import { withExecutionContext } from './execution_context.js';
import { _workerInternals } from './lyric_tools.js';
import { encodeState, decodeState } from './state_codec.js';

const server = buildServer();
const client = new Client({ name: 'deferred-continuation', version: '1' }, { capabilities: {} });
const [clientTransport, serverTransport] = InMemoryTransport.createLinkedPair();
await Promise.all([server.connect(serverTransport), client.connect(clientTransport)]);
const call = (args) =>
  client.callTool({ name: 'lyric_revise', arguments: args }, undefined, { timeout: 120000 });
const verdict = (result) => {
  for (const part of result.content) {
    try {
      const v = JSON.parse(part.text);
      if (typeof v.exit_code === 'number') return v;
    } catch {
      /* human brief */
    }
  }
  assert.fail(JSON.stringify(result));
};
try {
  // 2026-10-01: the fixture was ['Cat', 'Dog'] under 'AA'/'type:rime riche',
  // and L1 was asked first only because a one-word line broke the prominence
  // band [2, 7] — which the owner deleted that day (lyric-harness/CLAUDE.md,
  // "AND THE PROMINENCE BAND IS DELETED TOO"). With no band only L2 was
  // briefed, the oak answer did not rhyme with 'Cat', no edit was accepted,
  // and the run stopped instead of being interrupted. Three lines in ONE
  // group under perfect rhyme give two briefed rhyme partners again (L2, L3),
  // dependent and so asked serially; each answer ends on an OFFERED rhyme of
  // 'Cat' (not a modal one, which verify refuses — doctrine 9).
  // superseded: input ['Cat', 'Dog'], scheme 'AA', relation 'type:rime
  // riche', answers ending 'oak' / 'door', accepted prefix [p0, 'Dog'].
  const input = ['Cat', 'Dog', 'Sun'];
  // REPINNED 2026-11-23: ~~'I watched the window like a diplomat'~~ and
  // ~~'She tumbled down the stairs, an acrobat'~~ — the same-spelled-ending
  // ban now cuts a word's spelling at the vowel its rhyme starts on, a lighter
  // last syllable included (bug hunt 2026-11-21, finding 17), so 'cat',
  // 'diplomat' and 'acrobat' are one spelled ending and the first answer was
  // refused (measured: "L1 'cat' / L2 'diplomat' (HOMEOTELEUTON)"). 'matte'
  // and 'batt' rhyme with 'Cat' and each spells the ending its own way; both
  // answers are accepted in this order (measured through this tool, exit 0).
  // The words are fixed, not drawn (review of this change, 2026-11-27): each
  // line is a whole scripted answer, and this test reads what the tool does
  // with it, not the ban.
  // ~~each answer ends on an OFFERED rhyme~~: the question this writer gets
  // lists no offered words, so that was never read here.
  const proposed = [
    'I watched the window dry from gloss to matte',
    'She lined the attic wall with cotton batt',
  ];
  const first = verdict(
    await call({
      scheme: 'AAA',
      relation: 'class:RHYME',
      draft: input,
      writer: 'interview',
      attempts: 1,
      backtrack: 0,
      max_rounds: 1,
    })
  );
  assert.equal(first.exit_code, 4);
  const state = decodeState(first.state);
  assert.deepEqual(state.input_draft, input);
  assert.equal(state.connector_declarations.relation, 'class:RHYME');
  assert.equal(state.pending.kind, 'propose', 'dependent rhyme partners are asked serially');
  const controller = new AbortController();
  const stopped = verdict(
    await withExecutionContext(
      {
        signal: controller.signal,
        onCheckpoint(record) {
          if (record.status === 'accepted' && !controller.signal.aborted) controller.abort();
        },
      },
      () => call({ state: first.state, answer: proposed[0] })
    )
  );
  assert.equal(stopped.status, 'interrupted');
  assert.equal(
    stopped.checkpoint,
    undefined,
    'interview journals never become kitchen checkpoints'
  );
  assert.ok(stopped.state);
  assert.deepEqual(stopped.final_draft, [input[0], proposed[0], input[2]]);
  assert.deepEqual(decodeState(stopped.state).accepted_lines, stopped.final_draft);
  const resumed = verdict(
    await call({ run_id: stopped.run_id, run_revision: stopped.run_revision })
  );
  assert.equal(resumed.exit_code, 4);
  assert.deepEqual(resumed.final_draft, [input[0], proposed[0], input[2]]);
  const finished = verdict(await call({ state: resumed.state, answer: proposed[1] }));
  assert.deepEqual(finished.final_draft, [input[0], ...proposed]);
  assert.deepEqual(finished.replay_draft, input);
  // Carry an otherwise valid journal near its decoded capacity. Retained
  // metadata cannot be discarded merely because it is expensive to transport.
  const nearLimit = decodeState(first.state);
  // ~~400 * 1024~~ -> 1040 * 1024 since the caps rose 2026-10-04 (1 MiB working
  // cap, 1088 KiB worker limit): still admitted, still too near to answer.
  nearLimit.retained_metadata = 'x'.repeat(1040 * 1024);
  const capacity = verdict(await call({ state: encodeState(nearLimit), answer: proposed[0] }));
  assert.equal(capacity.status, 'journal_capacity');
  assert.equal(capacity.new_run_required, true);
  assert.equal(capacity.resumable, false);
  assert.equal(capacity.certified, false);
  assert.deepEqual(capacity.final_draft, input, 'unconsumed answer cannot count as accepted');
  const artifact = decodeState(capacity.state);
  assert.equal(artifact.retained_metadata, nearLimit.retained_metadata);
  assert.equal(artifact.pending.answer, proposed[0], 'caller answer survives capacity stop');
  const refused = await call({ state: capacity.state });
  assert.equal(refused.isError, true);
  assert.match(refused.content[0].text, /JOURNAL_CAPACITY.*cannot resume/);
  console.log(
    'deferred continuation: exact accepted prefix, declaration carry and state-only restart passed'
  );
} finally {
  await Promise.allSettled([client.close(), server.close()]);
  await _workerInternals.kill();
}
