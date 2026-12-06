import assert from 'node:assert/strict';
import { randomBytes, createHash } from 'node:crypto';
import { gzipSync } from 'node:zlib';
import {
  encodeState,
  decodeState,
  recoverState,
  STATE_DECODED_BYTES,
  WORKER_STATE_BYTES,
  CONNECTOR_DECLARATION_BYTES,
  RECOVERY_RESULT_BYTES,
  assertContinuationCapacity,
} from './state_codec.js';
import { continuationSemanticIdentity } from './state_codec.js';
import { jsonBytes, STATE_WIRE_BYTES } from './payload_limits.js';
import { CONNECTOR_CONTRACT_VERSION } from './contract_version.js';
import { drawBatch } from './corpus_lines.mjs';

// The journal's lines are drawn by seed from the song collection (the owner's
// rule, 1 Dec 2026: no typed writing in tests). One input line holds a
// character outside ASCII, so the codec is shown to keep such text exactly.
const DRAWN = drawBatch({
  lines: { n: 2, tag: 'state-codec/lines', words: '2-8' },
  wide: { n: 150, tag: 'state-codec/non-ascii', words: '2-8' },
});
const [KEPT, ANSWER] = DRAWN.lines.lines.map((d) => d.line);
const NON_ASCII = DRAWN.wide.lines.map((d) => d.line).find((line) => /\P{ASCII}/u.test(line));
assert.ok(NON_ASCII, `a drawn line outside ASCII (seed ${DRAWN.wide.seed})`);
const checkpoint = {
  version: 1,
  input_draft: [KEPT, NON_ASCII],
  accepted_lines: [KEPT, ANSWER],
  proposals: [{ kind: 'propose', question_sha256: 'a'.repeat(64), answer: ANSWER }],
  answered: { propose: [{ line: 2, text: ANSWER }], propose_group: [] },
  connector_declarations: { seed: 3, wants: ['lines<=24'] },
};
const wire = encodeState(checkpoint);
assert.deepEqual(decodeState(wire), checkpoint);
const oldWire = JSON.stringify({
  ...JSON.parse(wire),
  connector_contract: 1,
  semantic_identity: '0'.repeat(64),
});
const recovered = recoverState(oldWire);
assert.deepEqual(recovered.journal, checkpoint);
assert.deepEqual(recovered.final_draft, checkpoint.accepted_lines);
assert.deepEqual(recovered.replay_draft, checkpoint.input_draft);
assert.equal(recovered.original_wire_sha256, createHash('sha256').update(oldWire).digest('hex'));
assert.equal(recovered.certified, false);
assert.equal(recovered.resumable, false);
assert.equal(recovered.new_run_required, true);
assert.equal(recovered.checksum_verified, true);
assert.equal(recovered.source_semantic_identity, '0'.repeat(64));
assert.throws(() => decodeState(oldWire), {
  code: 'CONTINUATION_MIGRATION_REQUIRED',
});
const oldJournal = { ...checkpoint, connector_semantic_identity: '0'.repeat(64) };
const oldBytes = Buffer.from(JSON.stringify(oldJournal));
const oldBodyWire = JSON.stringify({
  ...JSON.parse(oldWire),
  decoded_bytes: oldBytes.length,
  sha256: createHash('sha256').update(oldBytes).digest('hex'),
  payload: gzipSync(oldBytes).toString('base64'),
});
assert.deepEqual(recoverState(oldBodyWire).journal, oldJournal);
assert.throws(() => encodeState(recoverState(oldBodyWire).journal), {
  code: 'CONTINUATION_MIGRATION_REQUIRED',
});
const legacyRecovery = recoverState(JSON.stringify(checkpoint));
assert.deepEqual(legacyRecovery.journal, checkpoint);
assert.equal(legacyRecovery.checksum_verified, false);
assert.equal(
  recoverState('{}').final_draft,
  null,
  'missing accepted work is not invented as an empty draft'
);
assert.throws(() => recoverState(JSON.stringify({ data: 'x'.repeat(STATE_DECODED_BYTES) })), {
  code: 'CONTINUATION_INVALID',
});
assert.throws(
  () => encodeState({ ...checkpoint, connector_semantic_identity: '0'.repeat(64) }),
  { code: 'CONTINUATION_MIGRATION_REQUIRED' },
  'old authenticated progress cannot be restamped as current'
);
assert.equal(JSON.parse(wire).connector_contract, CONNECTOR_CONTRACT_VERSION);
assert.equal(JSON.parse(wire).semantic_identity, continuationSemanticIdentity());
assert.equal(decodeState(wire).version, 1, 'worker journal version is separate');
assert.ok(jsonBytes(wire) <= STATE_WIRE_BYTES);
// Worst legal decoded size with high-entropy material and Unicode; all entries
// survive. This exercises incompressible-like content, not a repeating fixture.
const content = randomBytes(STATE_DECODED_BYTES).toString('base64');
const large = { answered: content.slice(0, STATE_DECODED_BYTES - 50), last: '💞我' };
while (Buffer.byteLength(JSON.stringify(large)) < STATE_DECODED_BYTES) large.answered += 'x';
assert.equal(Buffer.byteLength(JSON.stringify(large)), STATE_DECODED_BYTES);
const largeWire = encodeState(large);
assert.ok(jsonBytes(largeWire) <= STATE_WIRE_BYTES);
assert.deepEqual(decodeState(largeWire), large);
assert.deepEqual(recoverState(largeWire).journal, large);
// A decoded journal at the exact bound, with the most expensive JSON
// escaping and almost all bytes in duplicated draft fields. The exact MCP
// result (not merely the inner object) must fit, including the fallback.
const escaped = { version: 1, input_draft: [''], accepted_lines: [''], padding: '' };
const overhead = Buffer.byteLength(JSON.stringify(escaped));
const copies = Math.floor((STATE_DECODED_BYTES - overhead) / 4);
escaped.input_draft[0] = '\\'.repeat(copies);
escaped.accepted_lines[0] = '"'.repeat(copies);
escaped.padding = 'x'.repeat(STATE_DECODED_BYTES - Buffer.byteLength(JSON.stringify(escaped)));
assert.equal(Buffer.byteLength(JSON.stringify(escaped)), STATE_DECODED_BYTES);
const mcpBytes = (value) =>
  Buffer.byteLength(JSON.stringify({ content: [{ type: 'text', text: JSON.stringify(value) }] }));
for (const boundedWire of [JSON.stringify(escaped), encodeState(escaped)]) {
  const firstPart = recoverState(boundedWire);
  assert.equal(
    firstPart.journal_included,
    false,
    'the pathological escaped draft exercises the separate-journal path'
  );
  assert.ok(mcpBytes(firstPart) <= RECOVERY_RESULT_BYTES);
  assert.deepEqual(firstPart.final_draft, escaped.accepted_lines);
  assert.deepEqual(firstPart.replay_draft, escaped.input_draft);
  const journalPart = firstPart.journal_included
    ? firstPart
    : recoverState(boundedWire, { part: firstPart.next_recovery_part });
  assert.ok(mcpBytes(journalPart) <= RECOVERY_RESULT_BYTES);
  assert.deepEqual(journalPart.journal, escaped);
  assert.equal(journalPart.original_wire_sha256, firstPart.original_wire_sha256);
  assert.equal(journalPart.resumable, false);
  console.log(
    `recovery boundary: ${firstPart.source_format} drafts=${mcpBytes(firstPart)} journal=${mcpBytes(journalPart)} bytes; exact artifacts preserved`
  );
}
large.answered += 'x';
assert.throws(() => encodeState(large), { code: 'CONTINUATION_CAPACITY' });
for (const value of [JSON.stringify(checkpoint), '{}'])
  assert.throws(() => decodeState(value), { code: 'CONTINUATION_MIGRATION_REQUIRED' });
// REPINNED 2026-11-30: ~~CONTINUATION_MIGRATION_REQUIRED~~ CONTINUATION_INVALID
// for a version number with nothing behind it. The stop now names
// recover_only, so it is given only to a wire recover_only reads, and
// recover_only refuses this one.
assert.throws(() => decodeState(JSON.stringify({ connector_contract: 1 })), {
  code: 'CONTINUATION_INVALID',
});
for (const identity of [undefined, '0'.repeat(64)]) {
  const old = { ...JSON.parse(wire), semantic_identity: identity };
  assert.throws(() => decodeState(JSON.stringify(old)), {
    code: 'CONTINUATION_MIGRATION_REQUIRED',
  });
}
// THE STOP'S OWN WORDS (the owner's ruling of 29 Nov 2026: the run still
// stops, and the message says in plain English what happened, that the lines
// are kept, how to read them and how to start the check again). Each sentence
// is pinned whole, so a reword is a decision. The route is one sentence for
// both stops, and every wire either stop refuses is one recover_only reads.
const RECOVER_ROUTE =
  'Call lyric_revise with recover_only: true and only the state or checkpoint you were given, unchanged. It returns the lines and answers stored in it. Then check those lines again: lyric_grade for a planned song, lyric_check for lyrics you supplied.';
const ENGINE_CHANGED = `CONTINUATION_MIGRATION_REQUIRED: The lyric engine changed after this run was saved, so the run cannot continue. Answers from the earlier engine are not carried into this one, but nothing the run holds is lost. ${RECOVER_ROUTE}`;
const CONNECTOR_CHANGED = `CONTINUATION_MIGRATION_REQUIRED: This run was saved under another version of the connector, so it cannot continue here. Nothing the run holds is lost. ${RECOVER_ROUTE}`;
const otherEngine = JSON.stringify({ ...JSON.parse(wire), semantic_identity: '0'.repeat(64) });
assert.throws(() => decodeState(otherEngine), { message: ENGINE_CHANGED });
assert.deepEqual(recoverState(otherEngine).final_draft, checkpoint.accepted_lines);
assert.throws(() => encodeState({ ...checkpoint, connector_semantic_identity: '0'.repeat(64) }), {
  message: ENGINE_CHANGED,
});
for (const value of [oldWire, JSON.stringify(checkpoint), '{}']) {
  assert.throws(() => decodeState(value), { message: CONNECTOR_CHANGED });
  assert.equal(recoverState(value).status, 'recovered_artifact');
}
// A value that is not a JSON object is no run of any version: recover_only
// refuses it too, so the stop that names recover_only is not the one it gets.
for (const value of ['5', '[1,2]', '"x"', 'null']) {
  assert.throws(() => decodeState(value), { code: 'CONTINUATION_INVALID' });
  assert.throws(() => recoverState(value), { code: 'CONTINUATION_INVALID' });
}
const DAMAGE = [
  (e) => {
    e.sha256 = 'f'.repeat(64);
  },
  (e) => {
    e.payload = '!bad';
  },
  (e) => {
    e.payload = Buffer.from('not gzip').toString('base64');
  },
  (e) => {
    e.decoded_bytes -= 1;
  },
  (e) => {
    e.decoded_bytes = STATE_DECODED_BYTES + 1;
  },
  (e) => {
    e.codec = 99;
  },
];
for (const mutate of DAMAGE) {
  const envelope = JSON.parse(wire);
  mutate(envelope);
  assert.throws(() => decodeState(JSON.stringify(envelope)), { code: 'CONTINUATION_INVALID' });
  assert.throws(() => recoverState(JSON.stringify(envelope)), { code: 'CONTINUATION_INVALID' });
}
// EACH STOP NAMES THE EXPORT, SO NEITHER IS SAID OF A WIRE THE EXPORT REFUSES.
// The same damage on a wire of another version, and on a wire of this version
// that another engine wrote, is refused as damage. Before, the version or the
// engine was compared first, and the stop sent the caller to an export that
// refused the wire.
for (const base of [oldWire, oldBodyWire, otherEngine])
  for (const mutate of DAMAGE) {
    const envelope = JSON.parse(base);
    mutate(envelope);
    const damaged = JSON.stringify(envelope);
    assert.throws(() => recoverState(damaged), { code: 'CONTINUATION_INVALID' });
    assert.throws(() => decodeState(damaged), { code: 'CONTINUATION_INVALID' });
  }
// And over every wire built here, damaged or not: a wire that gets the stop is
// a wire the export reads.
{
  const bases = [
    wire,
    oldWire,
    oldBodyWire,
    otherEngine,
    JSON.stringify({ ...JSON.parse(wire), connector_contract: CONNECTOR_CONTRACT_VERSION + 1 }),
    JSON.stringify({ ...JSON.parse(wire), semantic_identity: undefined }),
  ];
  const wires = [JSON.stringify(checkpoint), '{}', JSON.stringify({ connector_contract: 1 })];
  for (const base of bases)
    for (const mutate of [() => {}, ...DAMAGE]) {
      const envelope = JSON.parse(base);
      mutate(envelope);
      wires.push(JSON.stringify(envelope));
    }
  const seen = { stopped: 0, invalid: 0, read: 0 };
  for (const value of wires) {
    let code = null;
    try {
      decodeState(value);
    } catch (error) {
      code = error.code;
    }
    if (code === 'CONTINUATION_MIGRATION_REQUIRED') {
      seen.stopped++;
      assert.equal(recoverState(value).status, 'recovered_artifact', value.slice(0, 120));
    } else if (code === 'CONTINUATION_INVALID') seen.invalid++;
    else {
      assert.equal(code, null, value.slice(0, 120));
      seen.read++;
    }
  }
  // 7 stopped: the old journal, the empty object, and the five undamaged wires
  // that are not this version's and this engine's. 1 read: the wire itself.
  assert.deepEqual(seen, { stopped: 7, invalid: 37, read: 1 });
}
// A small compressed bomb lies about its length. gunzip must refuse while
// enforcing maxOutputLength, before it can materialize the claimed journal.
const bomb = Buffer.from('x'.repeat(STATE_DECODED_BYTES * 16));
const malicious = {
  ...JSON.parse(wire),
  decoded_bytes: STATE_DECODED_BYTES,
  payload: gzipSync(bomb).toString('base64'),
  sha256: createHash('sha256').update(bomb).digest('hex'),
};
assert.throws(() => decodeState(JSON.stringify(malicious)), { code: 'CONTINUATION_INVALID' });
assert.throws(() => recoverState(JSON.stringify(malicious)), { code: 'CONTINUATION_INVALID' });
assert.throws(() => decodeState('x'.repeat(STATE_WIRE_BYTES + 1)));
assertContinuationCapacity(checkpoint);
const boundaryWorker = {
  data: 'x'.repeat(WORKER_STATE_BYTES - 11),
  connector_declarations: { data: 'x'.repeat(CONNECTOR_DECLARATION_BYTES - 11) },
  connector_semantic_identity: continuationSemanticIdentity(),
  // The run a journal names (a state, a stored progress record) is measured
  // outside the worker journal as well.
  connector_run_ref: 'f'.repeat(64),
};
assertContinuationCapacity(boundaryWorker);
assert.deepEqual(
  decodeState(encodeState(boundaryWorker)),
  boundaryWorker,
  'separately reserved connector metadata does not consume the worker journal budget'
);
assert.throws(() => assertContinuationCapacity({ answered: 'x'.repeat(WORKER_STATE_BYTES) }), {
  code: 'CONTINUATION_CAPACITY',
});
assert.throws(
  () =>
    assertContinuationCapacity({
      connector_declarations: { blueprint: 'x'.repeat(CONNECTOR_DECLARATION_BYTES) },
    }),
  { code: 'DECLARATION_CAPACITY' }
);
console.log(
  'state codec: lossless journal, UTF-8 wire bound, migration and bounded decompression passed'
);
