// Reconstructed P2 guards: real schemas and MCP dispatch; no lexical grading.
// Synthetic encoded continuations are NOT historical journals or signed-cursor roundtrips.
import assert from 'node:assert/strict';
import test from 'node:test';
import { z } from 'zod';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js';
import { buildServer } from './tools.js';
import {
  LYRIC_TOOL_SCHEMAS,
  KITCHEN_REVISE_SCHEMA,
  readerPythonBridge as bridge,
  lyricWorkerState,
} from './lyric_tools.js';
import { encodeState } from './state_codec.js';
import { declarationsOf, movedDeclarations } from './run_store.js';
import { drawLines } from './corpus_lines.mjs';

// The one sung line, and the line a changed blueprint carries instead,
// drawn by seed from the song collection (the owner's rule, 1 Dec 2026: no
// typed writing in tests).
const drawn = drawLines({
  n: 2,
  tag: 'p2-role-admission/line',
  words: '3-8',
  plain: true,
});
const [LINE, CHANGED] = drawn.lines.map((d) => d.line);
assert.notEqual(LINE, CHANGED);

const base = {
  sections: [{ name: 'verse', bars: 1, meter: { beats: 4, unit: 4 } }],
  lines: [{ text: LINE, bar: 1, beat: 1, duration: 4 }],
};
const cases = [
  ['absent', undefined],
  ['string', 'refrain'],
  ['empty', ''],
  ['null', null],
  ['object', { kind: 'refrain' }],
];
const refusal =
  /line 1: `role` isn't supported yet, so this blueprint was not accepted\. Remove `role` from this line and send it again\./;
function inputs(name, role, index = 0) {
  const bp = structuredClone(base);
  while (bp.lines.length <= index) bp.lines.push(structuredClone(base.lines[0]));
  if (name !== 'absent') bp.lines[index].role = role;
  const common = {
    scheme: 'A',
    blueprint: ' ' + JSON.stringify(bp, null, 2) + '\n',
    subdivision: 2,
  };
  return {
    lyric_check: { ...common, lines: [LINE] },
    lyric_verify: { ...common, before: [LINE], after: [LINE] },
    lyric_revise: { ...common, draft: [LINE], writer: 'interview' },
  };
}
for (const [name, role] of cases) {
  const calls = inputs(name, role);
  for (const [tool, args] of Object.entries(calls)) {
    test(`schema ${tool}: ${name}`, () => {
      const before = structuredClone(args);
      const result = z.object(LYRIC_TOOL_SCHEMAS[tool]).safeParse(args);
      assert.deepEqual(args, before);
      if (name === 'absent') {
        assert.equal(result.success, true);
        assert.equal(result.data.blueprint, args.blueprint);
      } else {
        assert.equal(result.success, false);
        assert.match(result.error.message, refusal);
      }
    });
  }
  test(`restored declaration schema: ${name}`, () => {
    const decl = declarationsOf(calls.lyric_revise);
    const before = structuredClone(decl);
    const read = () => declarationsOf(z.object(KITCHEN_REVISE_SCHEMA).parse(decl));
    if (name === 'absent') {
      assert.equal(read().blueprint, decl.blueprint);
      assert.deepEqual(movedDeclarations(read(), { blueprint: decl.blueprint }), []);
      assert.equal(
        movedDeclarations(read(), { blueprint: decl.blueprint.replace(LINE, CHANGED) })[0].field,
        'blueprint'
      );
    } else assert.throws(read, refusal);
    assert.deepEqual(decl, before);
  });
}

for (const index of [1, 2]) {
  for (const role of ['refrain', 'burden', '', null, {}, [], 17]) {
    const expected = new RegExp(`line ${index + 1}: ` + "`role` isn't supported yet");
    const calls = inputs('present', role, index);
    test(`later-line schemas: line ${index + 1}, ${JSON.stringify(role)}`, () => {
      for (const [tool, args] of Object.entries(calls)) {
        const result = z.object(LYRIC_TOOL_SCHEMAS[tool]).safeParse(args);
        assert.equal(result.success, false);
        assert.match(result.error.message, expected);
      }
      assert.throws(
        () => z.object(KITCHEN_REVISE_SCHEMA).parse(declarationsOf(calls.lyric_revise)),
        expected
      );
    });
  }
}

test('real MCP admission and synthetic continuation rejection', async (t) => {
  const server = buildServer({ kitchen: true });
  const client = new Client(
    { name: 'reconstructed-p2-admission', version: '1' },
    { capabilities: {} }
  );
  const [c, s] = InMemoryTransport.createLinkedPair();
  const originalAdmit = bridge.admit,
    originalRun = bridge.runVerb;
  const key = process.env.GEMINI_API_KEY;
  let admissions = 0,
    operations = 0;
  const boundary = /P2_EXTERNAL_WORKER_BOUNDARY/;
  function idle() {
    const capacity = bridge.capacity();
    assert.equal(capacity.admitted, 0);
    assert.equal(capacity.admittedBytes, 0);
    assert.equal(capacity.queued, 0);
    assert.equal(capacity.active, false);
    assert.equal(lyricWorkerState().spawned, false);
  }
  async function call(tool, args, expected, admitted, worked) {
    const before = structuredClone(args),
      a = admissions,
      w = operations;
    const result = await client.callTool({ name: tool, arguments: args });
    assert.deepEqual(args, before, 'raw caller blueprint/envelope untouched');
    assert.equal(result.isError, true);
    assert.match(result.content.map((x) => x.text || '').join('\n'), expected);
    assert.equal(admissions - a, admitted);
    assert.equal(operations - w, worked);
    idle();
  }
  try {
    delete process.env.GEMINI_API_KEY;
    bridge.admit = (...args) => {
      admissions++;
      return originalAdmit(...args);
    };
    // Only the external worker boundary is intercepted; never fake a passing result.
    let lastArgs;
    bridge.runVerb = async (args) => {
      lastArgs = args;
      operations++;
      throw new Error('P2_EXTERNAL_WORKER_BOUNDARY');
    };
    await Promise.all([client.connect(c), server.connect(s)]);
    idle();
    for (const [name, role] of [...cases, ['malformed number', 17]]) {
      const calls = inputs(name, role),
        absent = name === 'absent';
      for (const [tool, args] of Object.entries(calls)) {
        await t.test(`handler ${tool}: ${name}`, () =>
          call(tool, args, absent ? boundary : refusal, absent ? 1 : 0, absent ? 1 : 0)
        );
      }
      for (const field of ['state', 'checkpoint']) {
        await t.test(`${field}: ${name}`, async () => {
          const decoded = {
            version: 1,
            input_draft: [LINE],
            accepted_lines: [LINE],
            answered: {},
            connector_declarations: {
              ...declarationsOf(calls.lyric_revise),
              writer: field === 'checkpoint' ? 'kitchen' : 'interview',
              lexicon_supplement: 'none',
            },
          };
          const before = structuredClone(decoded),
            wire = encodeState(decoded);
          assert.deepEqual(decoded, before);
          const expected = !absent
            ? refusal
            : field === 'checkpoint'
              ? /writer 'kitchen' needs the service's GEMINI_API_KEY and it is unset here/
              : boundary;
          // Restore reparse happens inside withTempDir: a reservation precedes refusal.
          await call(
            'lyric_revise',
            { [field]: wire },
            expected,
            1,
            absent && field === 'state' ? 1 : 0
          );
        });
      }
    }
    for (const field of ['state', 'checkpoint']) {
      await t.test(`${field}: tampered checksum`, async () => {
        const envelope = JSON.parse(
          encodeState({
            input_draft: [LINE],
            connector_declarations: { scheme: 'A' },
          })
        );
        envelope.sha256 = '0'.repeat(64);
        await call(
          'lyric_revise',
          { [field]: JSON.stringify(envelope) },
          /CONTINUATION_INVALID: Decoded length or checksum differs/,
          1,
          0
        );
      });
    }
    for (const index of [1, 2]) {
      const expected = new RegExp(`line ${index + 1}: ` + "`role` isn't supported yet");
      for (const [tool, args] of Object.entries(inputs('present', 'burden', index))) {
        await t.test(`later-line handler ${tool}: line ${index + 1}`, () =>
          call(tool, args, expected, 0, 0)
        );
      }
    }
    assert.equal(admissions, 17);
    assert.equal(operations, 4);
    await t.test('seeded titles survive admission and NUL is refused before dispatch', async () => {
      for (const { line: title } of drawn.lines) {
        const forbidden = title + '\u0000';
        for (const [tool, schema] of Object.entries(LYRIC_TOOL_SCHEMAS)) {
          if (!schema.title) continue;
          assert.ok(schema.title.parse(title) === title);
          assert.ok(!schema.title.safeParse(forbidden).success);
          await call(tool, { seed: drawn.seed, title: forbidden }, /title/i, 0, 0);
        }
        await call('lyric_plan', { seed: drawn.seed, title }, boundary, 1, 1);
        assert.ok(lastArgs.includes(`--title=${title}`));
      }
    });
  } finally {
    bridge.admit = originalAdmit;
    bridge.runVerb = originalRun;
    if (key === undefined) delete process.env.GEMINI_API_KEY;
    else process.env.GEMINI_API_KEY = key;
    const closed = await Promise.allSettled([client.close(), server.close()]);
    idle();
    for (const result of closed) assert.equal(result.status, 'fulfilled');
  }
});
