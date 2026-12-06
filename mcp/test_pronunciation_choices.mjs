import test from 'node:test';
import assert from 'node:assert/strict';
import { z } from 'zod';
import { LYRIC_TOOL_SCHEMAS, _argvInternals, _verdictInternals } from './lyric_tools.js';
import { declarationsOf, movedDeclarations } from './run_store.js';
import { joinedLines } from './joined_line_fixture.mjs';

// The lines are drawn by seed from the song collection (the owner's rule,
// 1 Dec 2026: no typed writing in tests), as joined_line_fixture.mjs says:
// a line whose first two words are joined by a double hyphen, so its last
// word is token n under v1 and n + 1 under v2, and two plain lines.
const F = joinedLines({ tag: 'pronunciation-choices' });
console.log(`pronunciation choices draw: ${F.draw}, passed over [${F.passedOver.join('; ')}]`);
const [JA, JB] = F.joinWords;
const { v1: T1, v2: T2 } = F.end;
const pronunciations = [
  {
    line: F.plain,
    token: F.plainEnd.tokens,
    word: F.plainEnd.word,
    phones: F.plainEnd.phones,
    basis: 'dictionary',
    source: 'writer: the reading meant',
  },
];

test('connector exposes the same bounded occurrence declaration on all draft readers', () => {
  for (const name of [
    'lyric_grade',
    'lyric_revise',
    'lyric_check',
    'lyric_verify',
    'lyric_recover',
  ]) {
    const field = LYRIC_TOOL_SCHEMAS[name].pronunciations;
    assert(field, name);
    assert.deepEqual(field.parse(pronunciations), pronunciations);
    assert.throws(() => field.parse(Array(129).fill(pronunciations[0])));
    assert.throws(() => field.parse([{ ...pronunciations[0], token: true }]));
    assert(z.toJSONSchema(field).description.includes('Rerun grade'));
  }
});
test('argv preserves exact JSON; continuation rejects altered declarations', () => {
  // `none`: CMUdict alone, so no supplement flags lead (lexicon_basis.js).
  const args = { pronunciations, lexicon_supplement: 'none' };
  assert.deepEqual(_argvInternals.globalsFor(args), [
    `--pronunciations=${JSON.stringify(pronunciations)}`,
  ]);
  const frozen = declarationsOf(args);
  assert.deepEqual(movedDeclarations(frozen, {}), []);
  assert.deepEqual(movedDeclarations(frozen, args), []);
  assert.equal(movedDeclarations(frozen, { pronunciations: [] })[0].field, 'pronunciations');
});
test('choices and options come from the authenticated result', () => {
  const options = { items: [], total: 0, truncated: false };
  const verdict = _verdictInternals.verdictOf({
    code: 2,
    stdout: '',
    stderr: '',
    lyric_result: {
      version: 1,
      status: 'graded',
      pronunciations,
      pronunciation_options: options,
      final_draft: [F.plain],
      findings: [],
    },
  });
  assert.deepEqual(verdict.pronunciations, pronunciations);
  assert.deepEqual(verdict.pronunciation_options, options);
});

test('crashes retain bounded diagnostics instead of promising omitted stderr', () => {
  const result = _verdictInternals.verdictOf({
    code: 1,
    stdout: '',
    stderr: 'x'.repeat(9000) + '\nUnboundLocalError: cmd',
  });
  assert.equal(result.stderr.length, 8000);
  assert.equal(result.stderr_truncated, true);
  assert.match(result.stderr, /UnboundLocalError: cmd$/);
  assert.equal(result.certified, false);
});

test('source numbering is optional, bounded and preserved across schemas and argv', () => {
  for (const numbering of ['v1', 'v1+voices', 'v2', 'v2+voices']) {
    const choices = pronunciations.map((p) => ({ ...p, numbering }));
    for (const name of [
      'lyric_grade',
      'lyric_revise',
      'lyric_check',
      'lyric_verify',
      'lyric_recover',
    ])
      assert.deepEqual(LYRIC_TOOL_SCHEMAS[name].pronunciations.parse(choices), choices);
    for (const name of ['lyric_revise', 'lyric_check', 'lyric_verify']) {
      assert.equal(LYRIC_TOOL_SCHEMAS[name].numbering.parse(numbering), numbering);
      assert.throws(() => LYRIC_TOOL_SCHEMAS[name].numbering.parse('v9'));
    }
    assert.deepEqual(
      _argvInternals.globalsFor({ numbering, pronunciations: choices, lexicon_supplement: 'none' }),
      [`--numbering=${numbering}`, `--pronunciations=${JSON.stringify(choices)}`]
    );
    assert.equal(
      movedDeclarations(declarationsOf({ numbering }), { numbering: 'invalid' })[0].field,
      'numbering'
    );
  }
  assert.throws(() =>
    LYRIC_TOOL_SCHEMAS.lyric_check.pronunciations.parse([{ ...pronunciations[0], numbering: 'v9' }])
  );
  assert.deepEqual(
    LYRIC_TOOL_SCHEMAS.lyric_check.pronunciations.parse(pronunciations),
    pronunciations
  );
});

test('chat options copy actual numbering and do not label unmarked held options', async () => {
  const { _agentInternals: AI } = await import('./gemini_agent.js');
  const option = {
    line: `${JA}--${JB} (${JB}) ${JB}`,
    token: 4,
    word: JB,
    dictionary_readings: [],
  };
  for (const numbering of ['v1', 'v1+voices', 'v2', 'v2+voices', undefined]) {
    const item = numbering ? { ...option, numbering } : option;
    const got = AI.loopFields({ pronunciation_options: { items: [item] } }).pronunciation_options
      .items[0];
    assert.equal(got.numbering, numbering);
    assert.equal(Object.hasOwn(got, 'numbering'), numbering !== undefined);
  }
});

test('normalization is independent of optional metadata capacity', async () => {
  const { CONNECTOR_DECLARATION_BYTES } = await import('./state_codec.js');
  const { _workerInternals } = await import('./lyric_tools.js');
  const original = declarationsOf({
    title: '',
    groups: `1.T${T1},2.end`,
    numbering: 'v1',
    lexicon_supplement: 'none',
    pronunciations: [
      {
        line: F.joined,
        token: T1,
        word: F.end.word,
        phones: F.end.phones,
        basis: 'dictionary',
        source: 'test: chosen end word',
        numbering: 'v1',
      },
    ],
  });
  original.title = 'x'.repeat(
    CONNECTOR_DECLARATION_BYTES - Buffer.byteLength(JSON.stringify(original))
  );
  const candidate = {
    groups: `1.T${T2},2.end`,
    numbering: 'v2',
    pronunciations: [{ ...original.pronunciations[0], token: T2, numbering: 'v2' }],
  };
  try {
    await _verdictInternals.restoreEquivalentNumbering(
      candidate,
      original,
      [F.joined, F.plain],
      'v2'
    );
    assert.deepEqual(movedDeclarations(original, candidate), []);
    assert.deepEqual(candidate.pronunciations, original.pronunciations);
    assert.equal(candidate.groups, original.groups);
    const oldDraft = [F.joined, F.plain];
    const rewritten = [F.other, F.plain];
    const parked = { status: 'parked', replay_draft: oldDraft, draft: oldDraft };
    const effective = _verdictInternals.numberingInputForRun(parked, { draft: rewritten });
    assert.equal(effective, rewritten);
    const moved = { groups: `1.T${T2},2.end`, numbering: 'v2' };
    await _verdictInternals.restoreEquivalentNumbering(moved, original, effective, 'v2');
    assert(
      movedDeclarations(original, moved).some((d) => d.field === 'groups'),
      'old-draft equivalence must not silently change the rewritten draft binding'
    );
    assert.equal(
      _verdictInternals.numberingInputForRun(
        { ...parked, status: 'suspended' },
        { draft: rewritten }
      ),
      oldDraft
    );
  } finally {
    await _workerInternals.kill();
  }
});
