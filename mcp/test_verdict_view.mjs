// The session's short verdict (verdict_view.js): what a finished grade or
// revise publishes on the session endpoints, and what get_operation's
// `detail` returns in its place. The engine verdict is the input and is never
// changed; every assertion here is about the projection.
import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import {
  sessionView,
  pairLine,
  detailOf,
  blockingOf,
  obligationLines,
  DETAIL_PARTS,
  verdictShape,
} from './verdict_view.js';
import { publicToolResult } from './workflow_sessions.js';
import { isStanding } from './lyric_tools.js';
import { drawBatch } from './corpus_lines.mjs';

// The words and lines these views print are drawn by seed from the song
// collection (the owner's rule, 1 Dec 2026: no typed writing in tests). The
// views only format what the grader sent, so any words do; NO_READING is a
// made-up word, standing for one the dictionary does not list.
const DRAWN = drawBatch({
  words: { n: 14, tag: 'verdict-view/words', wordList: true, nonwords: 1 },
  lead: { n: 1, tag: 'verdict-view/lead', words: '2-2', letters: true },
  title: { n: 1, tag: 'verdict-view/title', words: '2-5' },
  song: { n: 12, tag: 'verdict-view/song', words: '3-6', letters: true },
});
const W = DRAWN.words.words.map((d) => d.word);
const NO_READING = DRAWN.words.nonwords[0];
const UNREAD_LINE = `${DRAWN.lead.lines[0].line} ${NO_READING}`;
const TITLE = DRAWN.title.lines[0].line;
const esc = (word) => word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

// The stored song: three drawn lines, and each line's last word with its
// drawn reading for the pronunciation options. A line whose last word holds a
// quote mark is passed over and printed: the findings quote end words in
// single quotes, which such a word would cut short.
const SONG_DRAWN = [];
for (const d of DRAWN.song.lines) {
  if (SONG_DRAWN.length === 3) break;
  if (/^[a-z]+$/.test(d.last_word)) SONG_DRAWN.push(d);
  else console.log(`verdict-view song line passed over: ${d.last_word} holds a quote mark`);
}
assert.equal(SONG_DRAWN.length, 3, `three drawn song lines (seed ${DRAWN.song.seed})`);
const SONG = SONG_DRAWN.map((d) => d.line);
const lastOf = (k) => ({
  line: SONG[k],
  token: SONG[k].split(' ').length,
  word: SONG_DRAWN[k].last_word,
});
const END = (k) => lastOf(k).word;
const song =
  `[VERSE — 3 lines — 3 bars of 4/4]\n${SONG.join('\n')}\n\n` +
  '[FINISHED — seed 7 — exit 3 — ROUND_LIMIT after 2 round(s) — UNRESOLVED: L2]';
const note = (code, locations, evidence = 'the whole explanation, at length') => ({
  code,
  severity: 'note',
  message: `${code} message`,
  evidence,
  locations,
  groups: [],
  obligations: [],
  subject: [],
});
const flag = (code, locations, message, evidence) => ({
  ...note(code, locations, evidence),
  severity: 'flag',
  message,
});
const findings = [
  flag(
    'SLOTS_EXCEEDED',
    [1],
    'more syllables than slots',
    '7 syllables, 6 slots (6 pulses x 1). More.'
  ),
  flag(
    'SLOTS_EXCEEDED',
    [3],
    'more syllables than slots',
    '7 syllables, 6 slots (6 pulses x 1). More.'
  ),
  flag(
    'SCHEME_VIOLATION',
    [1, 3],
    'L1 and L3 are both in group A but do not stand in the relation it requires',
    `NO_RELATION: no admitted relation (score 0.3; '${END(0)}' ~ '${END(2)}')`
  ),
  { ...note('MODAL_RHYME', [2, 3]), message: 'L2/L3 rhyme on a modal pair' },
  note('CROWDED', [1]),
  note('CROWDED', [2]),
  note('PROMINENCE_UNDECIDED', [2]),
];
const verdict = {
  exit_code: 3,
  meaning: 'measured, a flag stands',
  measurement_status: 'finished',
  certified: false,
  status: 'stopped_with_open_lines',
  loop_stop_reason: 'ROUND_LIMIT',
  loop_rounds: 2,
  loop_unresolved_lines: [2],
  loop_whole_flag_codes: [],
  banned_pairs: 1,
  findings_measured: true,
  findings,
  report: 'x'.repeat(5000),
  coverage: {
    certified: false,
    refused_obligations: ['prominence:L2', 'meter:PROMINENCE_UNDECIDED:L2', 'rhyme:2:3:1'],
    obligations: [
      { id: 'prominence:L2', layer: 'prominence', line: 2, status: 'refused' },
      { id: 'rhyme:1:3:1', layer: 'rhyme', status: 'answered' },
      { id: 'rhyme:2:3:1', layer: 'rhyme', status: 'refused' },
    ],
  },
  pronunciations: [],
  pronunciation_options: {
    items: [
      {
        ...lastOf(1),
        matching_lines: [2],
        // Two readings, so the view names the word: its drawn reading, and the
        // same phones with no stress (the view counts readings, it reads none).
        dictionary_readings: [
          { phones: SONG_DRAWN[1].last_phones.split(' ') },
          { phones: SONG_DRAWN[1].last_phones.replace(/[12]/g, '0').split(' ') },
        ],
      },
      { ...lastOf(0), matching_lines: [1] },
    ],
    total: 9,
  },
  final_draft: SONG,
  final_draft_sha256: 'f'.repeat(64),
  presentation_text: song,
  song_at_stop: song,
};
const blocks = (v = verdict, first = song + '\n\nSTANDING AT THE STOP — L2') => [
  { type: 'text', text: first },
  { type: 'text', text: JSON.stringify(v) },
];

test('a finished grade or revise publishes the song and a short verdict', () => {
  const content = blocks();
  const out = sessionView('lyric_revise', content);
  assert.equal(out[0], content[0], 'block 0, the song, is published as stored');
  const short = JSON.parse(out[1].text);
  for (const key of [
    'findings',
    'report',
    'coverage',
    'final_draft',
    'presentation_text',
    'song_at_stop',
  ])
    assert.equal(short[key], undefined, `${key} stays with the operation`);
  assert.equal(short.exit_code, 3);
  assert.equal(short.status, 'stopped_with_open_lines');
  assert.deepEqual(short.loop_unresolved_lines, [2]);
  assert.equal(short.banned_pairs, 1);
  // ~~3~~ -> 4 since 2026-10-04: a banned pair (MODAL_RHYME) is a note now,
  // not a standing finding (owner's ruling).
  assert.equal(short.notes, 4, 'every finding that does not stand is counted, none is listed');
  assert.equal(
    short.presentation_sha256,
    createHash('sha256').update(song).digest('hex'),
    'the song is checkable against the verdict without a second copy of it'
  );
  assert.match(short.detail, /get_operation/);
  assert.ok(out[1].text.length < 2000, `short verdict is short (${out[1].text.length})`);
});

test('blocking: one line per thing that stands, merged, and one per unjudged line', () => {
  const lines = blockingOf(verdict);
  assert.deepEqual(lines, [
    'L1/3: SLOTS_EXCEEDED — more syllables than slots (7 syllables, 6 slots)',
    `L1/3: SCHEME_VIOLATION — L1 and L3 are both in group A but do not stand in the relation it requires (NO_RELATION: no admitted relation); compared '${END(0)}' ~ '${END(2)}'`,
    // ~~'L2/3: MODAL_RHYME — …'~~ — a banned pair no longer stands (2026-10-04).
    `L2: not judged — prominence, meter, rhyme with L3 (PROMINENCE_UNDECIDED); words with more than one reading: L2 ${lastOf(1).word}`,
    `L3: not judged — rhyme with L2; words with more than one reading: L2 ${lastOf(1).word}`,
  ]);
  const standing = findings.filter(isStanding).map((f) => f.code);
  assert.deepEqual(
    [...new Set(standing)],
    ['SLOTS_EXCEEDED', 'SCHEME_VIOLATION'],
    'what stands is the verdict’s own `standing` predicate'
  );
  const whole = blockingOf({
    ...verdict,
    findings: [],
    coverage: { refused_obligations: ['function:hook:1'] },
  });
  assert.deepEqual(whole, ['whole draft: not judged — function:hook:1']);
});

test('obligation ids name lines the way the harness reads them', () => {
  assert.deepEqual(obligationLines('rhyme:13:14:5'), [13, 14]);
  assert.deepEqual(obligationLines('return:2:9'), [2, 9]);
  assert.deepEqual(obligationLines('prominence:L4'), [4]);
  assert.deepEqual(obligationLines('meter:PROMINENCE_UNDECIDED:L19'), [19]);
  assert.equal(obligationLines('function:hook:1'), null);
  assert.equal(obligationLines('rhyme:x:2'), null);
});

test('detail returns the part asked for, narrowed to lines when given', () => {
  assert.deepEqual(DETAIL_PARTS, [
    'full',
    'findings',
    'report',
    'coverage',
    'pronunciations',
    'pairs',
    'plan',
    'refusals',
  ]);
  const content = blocks();
  assert.deepEqual(sessionView('lyric_grade', content, { detail: 'full' }), content);
  const one = (detail, lines) => {
    const out = sessionView('lyric_grade', content, { detail, lines });
    assert.equal(out.length, 1, `${detail}: the verdict part alone, no second copy of the song`);
    return JSON.parse(out[0].text);
  };
  assert.equal(one('findings').findings.length, findings.length);
  assert.deepEqual(
    one('findings', [2]).findings.map((f) => f.code),
    ['MODAL_RHYME', 'CROWDED', 'PROMINENCE_UNDECIDED']
  );
  assert.equal(one('report').report.length, 5000);
  assert.deepEqual(
    one('coverage', [2]).coverage.obligations.map((o) => o.id),
    ['prominence:L2', 'rhyme:2:3:1']
  );
  assert.equal(one('coverage').coverage.obligations.length, 3);
  assert.deepEqual(
    one('pronunciations', [1]).pronunciation_options.items.map((o) => o.word),
    [lastOf(0).word]
  );
  assert.deepEqual(detailOf(verdict, 'findings', [9]).findings, []);
});

test('only a measured grade or stopped revise is shortened', () => {
  const suspended = blocks({ ...verdict, exit_code: 4, findings_measured: false });
  assert.deepEqual(sessionView('lyric_revise', suspended), suspended, 'a question is the answer');
  const single = [{ type: 'text', text: JSON.stringify(verdict) }];
  assert.deepEqual(
    sessionView('lyric_grade', single),
    single,
    'a one-block result keeps its shape'
  );
  assert.deepEqual(sessionView('lyric_verify', blocks()), blocks(), 'verify keeps its shape');
  const noJson = [
    { type: 'text', text: song },
    { type: 'text', text: 'plain' },
  ];
  assert.deepEqual(sessionView('lyric_grade', noJson), noJson);
});

// A check is one block, its verdict (the caller pasted the lyrics, so no song
// leads it). Measured, it is published as the short verdict a grade gets; the
// one large field is in no short view, and `detail` returns the rest.
test('a measured check publishes the short verdict in one block', () => {
  const checkVerdict = {
    ...verdict,
    next: 'Call lyric_revise with these same lines.',
    next_call: { tool: 'lyric_revise', args: {} },
    schema_instance_evidence: { version: 1, records: ['r'.repeat(20000)] },
  };
  delete checkVerdict.presentation_text;
  delete checkVerdict.song_at_stop;
  const stored = [{ type: 'text', text: JSON.stringify(checkVerdict) }];
  const out = sessionView('lyric_check', stored);
  assert.equal(out.length, 1, 'one block in, one block out');
  const short = JSON.parse(out[0].text);
  assert.equal(short.exit_code, 3);
  assert.deepEqual(short.blocking, blockingOf(checkVerdict), 'what stands, as a grade lists it');
  assert.equal(short.notes, findings.filter((f) => !isStanding(f)).length);
  assert.deepEqual(short.next_call, { tool: 'lyric_revise', args: {} });
  assert.equal(short.next, checkVerdict.next);
  for (const left of ['schema_instance_evidence', 'report', 'findings', 'coverage'])
    assert.equal(short[left], undefined, `${left} is read with detail`);
  assert.ok(out[0].text.length < stored[0].text.length / 5, 'the short view is the small one');
  assert.deepEqual(sessionView('lyric_check', stored, { detail: 'full' }), stored);
  for (const detail of ['findings', 'report', 'coverage', 'pronunciations'])
    assert.deepEqual(
      JSON.parse(sessionView('lyric_check', stored, { detail })[0].text),
      detailOf(checkVerdict, detail)
    );
  // Not measured (a refusal), or not the check's one-block shape: unchanged.
  const refused = [
    {
      type: 'text',
      text: JSON.stringify({ exit_code: 2, refusal: 'r', findings_measured: false }),
    },
  ];
  assert.deepEqual(sessionView('lyric_check', refused), refused, 'a refusal keeps its shape');
  assert.deepEqual(sessionView('lyric_check', blocks()), blocks(), 'two blocks are not a check');
});

test('the session publishes the short view only when it names the tool', () => {
  const stored = {
    content: blocks({ ...verdict, state: 'private-run-state', run_id: 'r' }),
  };
  const raw = publicToolResult(stored);
  assert.equal(JSON.parse(raw.content[1].text).report.length, 5000, 'no tool: published as stored');
  assert.equal(JSON.parse(raw.content[1].text).state, undefined, 'private state still withheld');
  const short = publicToolResult(stored, null, { tool: 'lyric_revise' });
  assert.equal(JSON.parse(short.content[1].text).report, undefined);
  const full = publicToolResult(stored, null, { tool: 'lyric_revise', detail: 'full' });
  assert.equal(
    JSON.parse(full.content[1].text).state,
    undefined,
    'detail never reveals private state'
  );
});

// THE SCREEN. A finished lyric_screen is one block, and on ten words it was
// 66,251 characters: every pair with every schema and the same fifteen
// undecided schema names, then the report table restating the pairs.
const UNDECIDED = Array.from({ length: 15 }, (_, i) => `undecided schema number ${i + 1}`);
const UNRESOLVED =
  'the default relation remains unresolved in schema(s): chain rhyme (rap), holorhyme, internal rhyme';
const pair = (a, b, extra = {}) => ({
  a,
  b,
  relations: [],
  coarse_relations: [],
  schema_relations: [],
  undecided: UNDECIDED,
  score: 0.5,
  codes: [],
  refused: false,
  reason: UNRESOLVED,
  why: null,
  ...extra,
});
const screenPairs = [
  pair(W[0], W[1], {
    relations: ['ASSONANCE', 'RHYME', 'perfect rhyme'],
    coarse_relations: ['ASSONANCE', 'RHYME'],
    schema_relations: ['perfect rhyme'],
    score: 1,
    codes: ['HOMEOTELEUTON'],
    reason: null,
  }),
  pair(W[0], W[2], { score: 0.818 }),
  pair(W[0], 'zzyzx', {
    refused: true,
    reason: "'zzyzx' is not in the dictionary",
    undecided: [],
  }),
];
const screenReport =
  `  SCREEN: 3 pair(s) from 4 word(s)\n  ${W[0]} ~ ${W[1]}  1.000  BANNED: HOMEOTELEUTON  | ` +
  'x'.repeat(4000) +
  '\n  1 banned, 1 refused, 0 standing in at least one relation, 1 standing in none\n' +
  '  ANCHOR : every word anchors as a declared token';
const screened = (extra = {}) => ({
  exit_code: 0,
  meaning: 'answered — screened response; whole-draft findings were not measured',
  report: screenReport,
  measurement_status: 'screened',
  findings_measured: false,
  certified: false,
  pairs: screenPairs,
  ...extra,
});
const screenBlocks = (v = screened()) => [{ type: 'text', text: JSON.stringify(v) }];

test('a finished screen publishes one line per pair and the report’s own counts', () => {
  const content = screenBlocks();
  const out = sessionView('lyric_screen', content);
  assert.equal(out.length, 1, 'still one block');
  const short = JSON.parse(out[0].text);
  assert.equal(short.report, undefined, 'the table stays with the operation');
  assert.equal(short.exit_code, 0);
  assert.equal(short.measurement_status, 'screened');
  assert.equal(short.screen_limit, undefined);
  assert.deepEqual(short.pairs, [
    `${W[0]} ~ ${W[1]} 1.000 — BANNED: HOMEOTELEUTON — ASSONANCE, RHYME — schemas: perfect rhyme — 15 schema(s) undecided`,
    `${W[0]} ~ ${W[2]} 0.818 — no coarse relation — grade: the default relation remains unresolved in 3 schema(s) — 15 schema(s) undecided`,
    `${W[0]} ~ zzyzx 0.500 — REFUSED: 'zzyzx' is not in the dictionary — no coarse relation`,
  ]);
  assert.deepEqual(
    short.counts,
    ['1 banned, 1 refused, 0 standing in at least one relation, 1 standing in none'],
    'the counts are the harness’s own partition, read off its report'
  );
  assert.match(short.detail, /detail "pairs"/);
  assert.ok(
    out[0].text.length * 3 < content[0].text.length,
    `short screen is short (${out[0].text.length} of ${content[0].text.length})`
  );
});

test('a declared relation’s answer rides each pair line', () => {
  assert.equal(
    pairLine(pair(W[3], 'I', { named: true, named_reason: null, reason: null })),
    `${W[3]} ~ I 0.500 — no coarse relation — SATISFIES the declared relation — 15 schema(s) undecided`
  );
  assert.match(pairLine(pair(W[2], W[3], { named: false })), /VIOLATES the declared relation/);
  assert.match(
    pairLine(pair('I', W[4], { named: null, named_reason: "'I' has two readings" })),
    /declared relation not judged: 'I' has two readings/
  );
  assert.match(
    pairLine(pair(W[5], W[6], { why: 'NO_RELATION: no admitted relation' })),
    /grade: NO_RELATION: no admitted relation — 15/,
    'the grader’s own charge is named whole'
  );
});

test('screen detail returns the pairs, the report or the whole result', () => {
  const content = screenBlocks();
  assert.deepEqual(sessionView('lyric_screen', content, { detail: 'full' }), content);
  const part = (detail) => JSON.parse(sessionView('lyric_screen', content, { detail })[0].text);
  assert.deepEqual(part('pairs').pairs, screenPairs);
  assert.deepEqual(part('findings').pairs, screenPairs, 'a screen’s findings are its pairs');
  assert.equal(part('report').report, screenReport);
  assert.equal(part('coverage').coverage, null, 'a screen has no coverage');
});

test('only a screened result is shortened, and only for lyric_screen', () => {
  const refused = screenBlocks({
    exit_code: 2,
    meaning: 'refused',
    measurement_status: 'refused',
    pairs: undefined,
  });
  assert.deepEqual(sessionView('lyric_screen', refused), refused, 'a refusal keeps its shape');
  assert.deepEqual(sessionView('lyric_types', screenBlocks()), screenBlocks());
  const stored = { content: screenBlocks(screened({ state: 'private-run-state' })) };
  const raw = publicToolResult(stored);
  assert.equal(JSON.parse(raw.content[0].text).report, screenReport, 'no tool: as stored');
  const short = publicToolResult(stored, null, { tool: 'lyric_screen' });
  assert.equal(JSON.parse(short.content[0].text).report, undefined);
  assert.equal(JSON.parse(short.content[0].text).pairs.length, 3);
});

// ── The plan and the sweep (writer plan, stage 2) ──────────────────────────
// Placeholders only: the view copies fields, it reads no plan.
const planVerdict = (over = {}) => ({
  exit_code: 0,
  meaning: '<meaning>',
  measurement_status: 'planned',
  certified: false,
  plan_lines: 3,
  plan: { total_lines: 3, line_slots: ['<slot>', '<slot>', '<slot>'], writer_brief: '<brief>' },
  plan_sha256: 'a'.repeat(64),
  plan_request: { seed: 1 },
  outcome: { kind: 'next_call', by: 'writer', call: { tool: 'lyric_grade', args: { seed: 1 } } },
  next_call: { tool: 'lyric_grade', args: { seed: 1 } },
  next: '<sentence>',
  ...over,
});
const planBlocks = (v = planVerdict()) => [
  { type: 'text', text: '<brief>' },
  { type: 'text', text: JSON.stringify(v) },
];

test('a finished plan publishes its brief whole and a verdict without the structured copy', () => {
  const content = planBlocks();
  const out = sessionView('lyric_plan', content);
  assert.equal(out.length, 2);
  assert.equal(out[0], content[0], 'the brief is the stored block itself');
  const short = JSON.parse(out[1].text);
  assert.equal(Object.hasOwn(short, 'plan'), false);
  for (const key of ['exit_code', 'meaning', 'plan_lines', 'plan_sha256', 'plan_request'])
    assert.deepEqual(short[key], planVerdict()[key], key);
  assert.match(short.detail, /detail "plan" or "full"/);
  // Who acts, then the call, then the sentence: `next` stays last.
  assert.deepEqual(Object.keys(short).slice(-3), ['outcome', 'next_call', 'next']);
  // The verdict's size does not follow the plan's.
  const long = planVerdict({ plan: { total_lines: 3, line_slots: Array(5000).fill('<slot>') } });
  assert.equal(sessionView('lyric_plan', planBlocks(long))[1].text.length, out[1].text.length);
  // The lineage of a replaced plan rides the short verdict.
  const lineage = { first_plan: { seed: 0 } };
  assert.deepEqual(
    JSON.parse(
      sessionView('lyric_plan', planBlocks(planVerdict({ plan_lineage: lineage })))[1].text
    ).plan_lineage,
    lineage
  );
});

// A catalog plan's request holds the form's whole contract, one section per
// entry with its division path. The short view names the form by its public
// selector, so its size does not follow the setting's sections; the contract
// stays in the structured plan (#902).
test("a catalog plan's short verdict names its form by the selector, at a size that does not follow its sections", () => {
  const section = (i) => ({
    divisionPath: [{ address: `1[1].1[${i}]`, role: '<role>', unit: 'section' }],
    lines: null,
    role: '<role>',
    unit: 'section',
  });
  const songForm = (n) => ({
    id: '<form id>',
    variant: 0,
    scope: 'setting',
    counts: { 1.1: n },
    sections: Array.from({ length: n }, (_, i) => section(i + 1)),
    rhymeGroups: Array.from({ length: n }, (_, i) => [i + 1]),
    returnGroups: [],
  });
  const request = (n) => ({ seed: 1, form: '<placeholder>', lines: null, song_form: songForm(n) });
  const view = (n) =>
    sessionView(
      'lyric_plan',
      planBlocks(planVerdict({ plan_request: request(n), plan: { request: request(n) } }))
    );
  const short = JSON.parse(view(3)[1].text);
  assert.deepEqual(short.plan_request, {
    seed: 1,
    lines: null,
    catalog_form: '<form id>',
    catalog_variant: 0,
    catalog_counts: [{ path: '1.1', count: 3 }],
  });
  assert.equal(view(300)[1].text.length - view(3)[1].text.length, '300'.length - '3'.length);
  // The whole contract is still read with `detail`.
  const content = planBlocks(
    planVerdict({ plan_request: request(3), plan: { request: request(3) } })
  );
  const part = JSON.parse(sessionView('lyric_plan', content, { detail: 'plan' })[0].text);
  assert.deepEqual(part.plan.request.song_form, songForm(3));
  assert.deepEqual(sessionView('lyric_plan', content, { detail: 'full' }), content);
});

test('plan detail returns the structured plan or the whole result; a refused plan keeps its shape', () => {
  const content = planBlocks();
  assert.deepEqual(sessionView('lyric_plan', content, { detail: 'full' }), content);
  assert.deepEqual(JSON.parse(sessionView('lyric_plan', content, { detail: 'plan' })[0].text), {
    exit_code: 0,
    detail: 'plan',
    plan: planVerdict().plan,
  });
  const refused = [
    { type: 'text', text: JSON.stringify({ exit_code: 2, refusal: '<refusal>', next: '<next>' }) },
  ];
  assert.deepEqual(sessionView('lyric_plan', refused), refused);
  assert.deepEqual(verdictShape('lyric_plan', refused), { ready: false, lines: null });
  assert.deepEqual(verdictShape('lyric_plan', content), { ready: true, lines: null });
  // Only a plan is read as one.
  assert.deepEqual(sessionView('lyric_types', content), content);
});

const sweepVerdict = (over = {}) => ({
  exit_code: 2,
  meaning: '<meaning>',
  report: '<report>',
  swept: 2,
  planned: 0,
  planner_refusals: [
    { scope: 'seed', reason: '<first line>', text: '<first line>\n<second line>', seeds: [0] },
    { scope: 'request', reason: '<other>', text: '<other>', seeds: [1] },
  ],
  window_meaning: '<window>',
  outcome: { kind: 'decision', by: 'person', call: { tool: 'lyric_sweep', args: {} } },
  next: '<sentence>',
  ...over,
});

test('a sweep publishes each planner reason as its first line; detail returns the complete text', () => {
  const content = [{ type: 'text', text: JSON.stringify(sweepVerdict()) }];
  const short = JSON.parse(sessionView('lyric_sweep', content)[0].text);
  assert.deepEqual(
    short.planner_refusals,
    sweepVerdict().planner_refusals.map(({ text: _text, ...g }) => g)
  );
  assert.match(short.detail, /detail "refusals"/);
  assert.equal(short.report, '<report>', 'the report stays in the default view');
  assert.deepEqual(Object.keys(short).slice(-2), ['outcome', 'next']);
  const part = (detail) => JSON.parse(sessionView('lyric_sweep', content, { detail })[0].text);
  assert.deepEqual(part('refusals'), {
    exit_code: 2,
    detail: 'refusals',
    planner_refusals: sweepVerdict().planner_refusals,
  });
  assert.deepEqual(part('report'), { exit_code: 2, detail: 'report', report: '<report>' });
  assert.deepEqual(sessionView('lyric_sweep', content, { detail: 'full' }), content);
  // A sweep with nothing withheld is published as stored, with no note about detail.
  const accepted = [
    { type: 'text', text: JSON.stringify(sweepVerdict({ exit_code: 0, planner_refusals: [] })) },
  ];
  assert.deepEqual(sessionView('lyric_sweep', accepted), accepted);
  assert.deepEqual(verdictShape('lyric_sweep', accepted), { ready: true, lines: null });
  // An arguments refusal has no counts and keeps its shape.
  const refused = [{ type: 'text', text: JSON.stringify({ exit_code: 2, refusal: '<refusal>' }) }];
  assert.deepEqual(sessionView('lyric_sweep', refused), refused);
  assert.deepEqual(verdictShape('lyric_sweep', refused), { ready: false, lines: null });
});

test('a catalog sweep keeps grouped conflicts in seed order with every address', async (t) => {
  const { automaticFormCandidates } = await import('./lyric_form.js');
  const seed_from = DRAWN.song.seed;
  const candidates = await automaticFormCandidates({ seed_from });
  const settings = candidates.filter((c) => c.lineRequirements?.length);
  const { LYRIC_TOOL_SCHEMAS } = await import('./lyric_tools.js');
  const swept = LYRIC_TOOL_SCHEMAS.lyric_sweep.count.minValue;
  const probe = `
import json, sys
from quality.plan import sweep
start, count, settings = json.load(sys.stdin)
samples = []
for seed, setting in enumerate(settings, start):
    rows = sweep(range(seed, seed + count), song_form=setting)["refusals"]
    if any("; L" in row["reason"] for row in rows):
        samples.append([seed, setting, rows])
print(json.dumps(samples))
`;
  const samples = JSON.parse(
    execFileSync('python3', ['-c', probe], {
      cwd: new URL('../lyric-harness/', import.meta.url),
      input: JSON.stringify([seed_from, swept, settings]),
      encoding: 'utf8',
    })
  );
  const { mkdtemp, rm } = await import('node:fs/promises');
  const { tmpdir } = await import('node:os');
  const { join } = await import('node:path');
  const { Client } = await import('@modelcontextprotocol/sdk/client/index.js');
  const { InMemoryTransport } = await import('@modelcontextprotocol/sdk/inMemory.js');
  const { WorkflowSessions, verdictOf } = await import('./workflow_sessions.js');
  const { JobStore } = await import('./job_store.js');
  const { buildWorkflowServer } = await import('./workflow_tools.js');
  const { catalogSelection } = await import('./lyric_workflow.js');
  const { stated } = await import('./statement_fixture.mjs');
  const directory = await mkdtemp(join(tmpdir(), 'sweep-detail-'));
  const sessions = new WorkflowSessions({ store: new JobStore(directory) });
  const server = await buildWorkflowServer({ domain: 'lyrics', sessions });
  const client = new Client({ name: 'sweep-detail', version: '1' });
  t.after(async () => {
    await client.close();
    await server.close();
    await rm(directory, { recursive: true, force: true });
  });
  const [a, b] = InMemoryTransport.createLinkedPair();
  await server.connect(a);
  await client.connect(b);
  const call = async (name, args) => {
    const result = await client.callTool({ name, arguments: args });
    assert(!result.isError, JSON.stringify(result.content));
    return result.structuredContent;
  };
  // One sample for each variant: the first in the seeded order.
  const seen = new Set();
  const sampled = samples.filter(([, { id, variant }]) => {
    const key = JSON.stringify([id, variant]);
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
  assert(sampled.length > 1);
  const receipts = [];
  let compressed = false;
  for (const [seed_from, song_form, oracle] of sampled) {
    const { session_id } = await call('begin_lyrics', {});
    const { operation_id } = await call('lyric_sweep', {
      session_id,
      ...stated({ seed_from, count: swept, ...catalogSelection({ song_form }) }),
    });
    await sessions.wait(operation_id);
    const read = async (detail) => {
      const receipt = await call('get_operation', { operation_id, detail });
      assert.equal(receipt.operation_id, operation_id);
      assert.equal(receipt.status, 'completed');
      const verdict = verdictOf(receipt.tool_result);
      if (!detail) assert.match(verdict.detail, /detail "refusals"/);
      if (detail === 'full') receipts.push(verdict);
      return verdict.planner_refusals;
    };
    const groups = await read();
    const rows = await read('full');
    assert.deepEqual(await read('refusals'), rows);
    assert.deepEqual(
      rows.map(({ scope, seeds, reason, text }) => ({
        scope,
        seeds,
        reason,
        text: text ?? reason,
      })),
      oracle
    );
    const expected = [];
    for (const { scope, seeds, reason } of rows) {
      const parts = [...reason.matchAll(/(L\d+) (CATALOG_\w+: .*?)(?=; L\d+ CATALOG_|$)/g)];
      if (!parts.length) parts.push([reason, null, reason]);
      for (const [, address, detail] of parts)
        for (const seed of seeds) expected.push(JSON.stringify([scope, seed, address, detail]));
    }
    assert(expected.length);
    const sorted = (seeds) => [...seeds].sort((a, b) => a - b);
    const starts = groups.map((g) => g.seeds[0]);
    assert.deepEqual(starts, sorted(starts));
    const actual = [];
    const keys = new Set();
    for (const { scope, seeds, reason, lines_by_seed } of groups) {
      assert.deepEqual(seeds, sorted(seeds));
      const key = JSON.stringify([scope, reason]);
      assert(!keys.has(key));
      keys.add(key);
      for (const seed of seeds)
        for (const address of lines_by_seed?.[seed] ?? [null])
          actual.push(JSON.stringify([scope, seed, address, reason]));
    }
    assert.deepEqual(actual.sort(), expected.sort());
    assert(groups.some((g) => g.lines_by_seed));
    compressed ||= actual.length > keys.size;
    t.diagnostic(
      JSON.stringify({ distinct: keys.size, occurrences: actual.length, rows: rows.length })
    );
  }
  assert(compressed);
  // Feed the real minimum windows to the formatter in reverse order so
  // sorting across seeds cannot pass just because the input was sorted.
  const planner_refusals = receipts.flatMap((r) => r.planner_refusals).reverse();
  const combined = { ...receipts[0], planner_refusals };
  const content = [{ type: 'text', text: JSON.stringify(combined) }];
  const grouped = JSON.parse(sessionView('lyric_sweep', content)[0].text).planner_refusals;
  const starts = grouped.map((row) => row.seeds[0]);
  assert(new Set(starts).size > 1);
  assert.deepEqual(
    starts,
    [...starts].sort((a, b) => a - b)
  );
  for (const { seeds } of grouped)
    assert.deepEqual(
      seeds,
      [...seeds].sort((a, b) => a - b)
    );
});

test('a stopped revise names the session continuation, not run_id or state', () => {
  const stopped = {
    content: [
      {
        type: 'text',
        text: JSON.stringify({
          exit_code: -1,
          status: 'interrupted',
          meaning:
            'subprocess failure (-1): verb killed at the shared tool deadline Resume explicitly with run_id or state under the same declarations; completed proposals are in that journal.',
          state: 'private-run-state',
          run_id: 'r',
        }),
      },
    ],
  };
  const out = JSON.parse(publicToolResult(stopped, null, { tool: 'lyric_revise' }).content[0].text);
  assert.equal(out.state, undefined);
  assert.equal(out.run_id, undefined);
  assert.doesNotMatch(out.meaning, /run_id|under the same declarations/);
  assert.match(out.meaning, /lyric_revise, the latest session_id and no answer/);
  assert.match(out.meaning, /^subprocess failure \(-1\): verb killed at the shared tool deadline/);
});

test('unknown words are not mislabeled as having multiple readings', () => {
  const v = {
    findings: [note('UNREADABLE_INTERIOR_WORD', [12, 25])],
    coverage: {
      refused_obligations: ['meter:COUNT_IS_A_LOWER_BOUND:L12', 'meter:COUNT_IS_A_LOWER_BOUND:L25'],
    },
    pronunciation_options: {
      items: [
        { word: NO_READING, matching_lines: [12, 25], dictionary_readings: [] },
        {
          word: 'the',
          matching_lines: [12, 25],
          dictionary_readings: [{ phones: ['DH', 'AH0'] }, { phones: ['DH', 'IY1'] }],
        },
        {
          word: W[13],
          matching_lines: [12],
          dictionary_readings: [{ phones: ['K', 'W', 'IH1', 'K'] }],
        },
      ],
    },
  };
  assert.deepEqual(
    blockingOf(v),
    [12, 25].map(
      (n) =>
        `L${n}: not judged — meter (UNREADABLE_INTERIOR_WORD); words with more than one reading: L${n} the; no dictionary reading listed: L${n} ${NO_READING}`
    )
  );
});

test('function failures name each failed word and sung token at its draft line', () => {
  const ids = [15, 28].map((n) => `function:END_WORD_UNREADABLE:L${n}`);
  const v = {
    findings: [note('END_WORD_UNREADABLE', [15, 28])],
    coverage: {
      refused_obligations: ['function:draft', ...ids],
      obligations: ids.map((id, i) => ({
        id,
        status: 'refused',
        line: [15, 28][i],
        token: 7,
        word: 'sixty-six',
        code: 'END_WORD_UNREADABLE',
      })),
    },
  };
  assert.deepEqual(
    blockingOf(v),
    [15, 28].map(
      (n) => `L${n}: not judged — function (END_WORD_UNREADABLE); unreadable: token 7 'sixty-six'`
    )
  );
  assert.deepEqual(obligationLines(ids[0]), [15]);
  assert.equal(detailOf(v, 'coverage', [28]).coverage.obligations[0].line, 28);
  assert.equal(detailOf(v, 'findings', [28]).findings.length, 1);
  v.coverage.refused_obligations.push('function:UNLOCATED:0');
  assert.equal(
    blockingOf(v).at(-1),
    'whole draft: not judged — function:draft, function:UNLOCATED:0'
  );
});

test('short and every detail view preserve supplied lexicon identity without inventing one', () => {
  for (const lexicon of [
    { supplement_id: 'reviewed-v1', sha256: 'a'.repeat(64) },
    { supplement_id: null, sha256: null },
  ]) {
    const v = { ...verdict, lexicon };
    const content = blocks(v);
    assert.deepEqual(JSON.parse(sessionView('lyric_grade', content)[1].text).lexicon, lexicon);
    for (const detail of DETAIL_PARTS) {
      const out = sessionView('lyric_grade', content, { detail, lines: [2] });
      assert.deepEqual(JSON.parse(out[detail === 'full' ? 1 : 0].text).lexicon, lexicon);
    }
  }
  assert.equal(
    Object.hasOwn(JSON.parse(sessionView('lyric_grade', blocks())[1].text), 'lexicon'),
    false
  );
  for (const part of DETAIL_PARTS)
    assert.equal(Object.hasOwn(detailOf(verdict, part), 'lexicon'), false);
});

test('mixed expanded function failures retain known lines alongside unlocated coverage', () => {
  const located = [1, 3].map((line) => ({
    id: `function:END_WORD_UNREADABLE:T3:L${line}`,
    layer: 'function',
    status: 'refused',
    code: 'END_WORD_UNREADABLE',
    line,
    token: 3,
    word: NO_READING,
    text: UNREAD_LINE,
  }));
  const unlocated = {
    id: 'function:END_WORD_UNREADABLE:0',
    layer: 'function',
    status: 'refused',
    code: 'END_WORD_UNREADABLE',
    location_scope: 'section_local',
    failed_words: ['first', 'again'].map((side) => ({
      side,
      section_line: 1,
      token: 3,
      word: NO_READING,
      text: UNREAD_LINE,
    })),
  };
  const v = {
    findings: [note('END_WORD_UNREADABLE', [1, 3])],
    coverage: {
      refused_obligations: ['function:draft', ...located.map((o) => o.id), unlocated.id],
      obligations: [...located, unlocated],
    },
  };
  assert.deepEqual(blockingOf(v), [
    ...[1, 3].map(
      (n) =>
        `L${n}: not judged — function (END_WORD_UNREADABLE); unreadable: token 3 '${NO_READING}'`
    ),
    'whole draft: not judged — function:draft, function:END_WORD_UNREADABLE:0',
  ]);
  assert.deepEqual(detailOf(v, 'coverage').coverage.obligations.at(-1), unlocated);
  assert.deepEqual(detailOf(v, 'coverage', [3]).coverage.obligations, [located[1]]);
});

test('unmapped physical endpoints name the word and line without inventing a sung token', () => {
  const v = {
    findings: [note('END_WORD_UNREADABLE', [1, 2])],
    coverage: {
      refused_obligations: [
        'function:draft',
        'function:END_WORD_UNREADABLE:L1',
        'function:END_WORD_UNREADABLE:L2',
      ],
      obligations: ['我', '1966'].map((word, i) => ({
        id: `function:END_WORD_UNREADABLE:L${i + 1}`,
        status: 'refused',
        code: 'END_WORD_UNREADABLE',
        line: i + 1,
        token: null,
        word,
      })),
    },
  };
  assert.deepEqual(
    blockingOf(v),
    ['我', '1966'].map(
      (word, i) =>
        `L${i + 1}: not judged — function (END_WORD_UNREADABLE); unreadable: endpoint '${word}' (no sung-token position)`
    )
  );
  assert.equal(detailOf(v, 'coverage', [1]).coverage.obligations[0].token, null);
});

test('session short view retains numbering migration notices and normalized mandate', () => {
  const numbered = {
    ...verdict,
    numbering_notices: ['NUMBERING: token 3 -> 4; identical raw pieces preserved'],
    numbered_mandate: { groups: '1.T4,2.end', numbering: 'v2' },
  };
  const short = JSON.parse(sessionView('lyric_revise', blocks(numbered))[1].text);
  assert.deepEqual(short.numbering_notices, numbered.numbering_notices);
  assert.deepEqual(short.numbered_mandate, numbered.numbered_mandate);
});

// Two songs written through /mcp on 2026-10-18 finished "certified" with
// `blocking: []` while every line carried meter notes and the setting layer
// was never asked. The short verdict now says what the notes are and what
// certification did not cover.
test('the short verdict counts notes by kind and names the layers it did not check', () => {
  const unasked = {
    ...verdict,
    coverage: {
      ...verdict.coverage,
      obligations: [
        ...verdict.coverage.obligations,
        { id: 'meter:draft', layer: 'meter', status: 'answered' },
        { id: 'slot_grid:draft', layer: 'slot_grid', status: 'not_requested' },
        { id: 'setting:draft', layer: 'setting', status: 'not_requested' },
        { id: 'future:draft', layer: 'future', status: 'not_requested' },
      ],
    },
  };
  const short = JSON.parse(sessionView('lyric_revise', blocks(unasked))[1].text);
  assert.equal(short.notes, 4);
  assert.deepEqual(short.notes_by_code, { CROWDED: 2, MODAL_RHYME: 1, PROMINENCE_UNDECIDED: 1 });
  assert.equal(
    Object.values(short.notes_by_code).reduce((a, b) => a + b, 0),
    short.notes,
    'the kinds add up to the count'
  );
  assert.deepEqual(short.not_checked, [
    'slot grid: no subdivision declared',
    'setting (which syllable sits on which pulse): no beat grid or isochrony declared',
    'future: not requested',
  ]);
  const asked = JSON.parse(sessionView('lyric_revise', blocks())[1].text);
  assert.deepEqual(asked.not_checked, [], 'every layer asked: an empty list, not a missing field');
  const none = { ...verdict };
  delete none.coverage;
  const bare = JSON.parse(sessionView('lyric_revise', blocks(none))[1].text);
  assert.equal(bare.not_checked, undefined, 'no coverage: nothing is claimed either way');
});

test('a pair in no relation prints its total as span similarity that no cut applies to', () => {
  const why =
    "NO_RELATION: no admitted relation at its cut (theta_rhyme=0.75; per-relation cuts {'ASSONANCE': 0.75}) — none of the relations it stands in is in the declared admit set ['ASSONANCE']";
  assert.match(
    pairLine(pair(W[7], W[8], { score: 0.85, why, reason: null })),
    new RegExp(
      `^${esc(W[7])} ~ ${esc(W[8])} span similarity 0\\.850 \\(no relation, so no cut applies\\) — no coarse relation — grade: NO_RELATION`
    )
  );
  assert.match(
    pairLine(
      pair(W[9], W[10], {
        score: 0.974,
        relations: ['ASSONANCE'],
        coarse_relations: ['ASSONANCE'],
        reason: null,
      })
    ),
    new RegExp(`^${esc(W[9])} ~ ${esc(W[10])} 0\\.974 — ASSONANCE`),
    'a pair that stands in a relation keeps its bare total: that total is what the cut is compared with'
  );
  assert.match(
    pairLine(pair(W[0], W[2], { score: 0.818 })),
    new RegExp(`^${esc(W[0])} ~ ${esc(W[2])} 0\\.818 — `),
    'an unresolved pair is not relabelled: the grader did not say NO_RELATION'
  );
  assert.match(
    pairLine(pair(W[0], 'zzyzx', { refused: true, why: 'NO_RELATION: x' })),
    new RegExp(`^${esc(W[0])} ~ zzyzx 0\\.500 — REFUSED`),
    'a refused pair is not relabelled'
  );
});

// Every session surface (/mcp and /mcp/chatgpt*) is built by buildWorkflowServer and reads a
// finished operation through publicToolResult -> sessionView, so pinning that path pins them all.
test('grade and revise publish the same notes_by_code and not_checked through the session path', () => {
  const v = {
    ...verdict,
    coverage: {
      ...verdict.coverage,
      obligations: [
        ...verdict.coverage.obligations,
        { id: 'setting:draft', layer: 'setting', status: 'not_requested' },
      ],
    },
  };
  const out = (tool) =>
    JSON.parse(publicToolResult({ content: blocks(v) }, null, { tool }).content[1].text);
  const grade = out('lyric_grade');
  const revise = out('lyric_revise');
  assert.deepEqual(grade.notes_by_code, revise.notes_by_code);
  assert.deepEqual(grade.not_checked, revise.not_checked);
  assert.deepEqual(revise.not_checked, [
    'setting (which syllable sits on which pulse): no beat grid or isochrony declared',
  ]);
  for (const s of [grade, revise])
    assert.equal(
      Object.values(s.notes_by_code).reduce((a, b) => a + b, 0),
      s.notes,
      'the kinds add up to the count on every path'
    );
});

// Copied from live verdicts (2026-10-18): BB8's "Last Run" coverage and the
// three not_requested obligations Don's song carried. A function obligation is
// named by its code and its finding, and one thing not checked is one line.
test('not_checked names a coded obligation by its code and finding, once', () => {
  const live = {
    ...verdict,
    findings: [
      ...verdict.findings,
      {
        code: 'FUNCTION_UNDECLARED',
        severity: 'note',
        message: "no section declares 'bridge'",
        evidence: '',
        locations: [],
      },
    ],
    coverage: {
      certified: true,
      refused_obligations: [],
      obligations: [
        { id: 'function:draft', layer: 'function', status: 'answered' },
        {
          id: 'function:SINGLE_INSTANCE:0',
          layer: 'function',
          status: 'not_requested',
          code: 'SINGLE_INSTANCE',
        },
        {
          id: 'function:FUNCTION_UNDECLARED:0',
          layer: 'function',
          status: 'not_requested',
          code: 'FUNCTION_UNDECLARED',
        },
        {
          id: 'function:FUNCTION_UNDECLARED:1',
          layer: 'function',
          status: 'not_requested',
          code: 'FUNCTION_UNDECLARED',
        },
        { id: 'meter:draft', layer: 'meter', status: 'answered' },
        { id: 'slot_grid:draft', layer: 'slot_grid', status: 'answered' },
        { id: 'setting:draft', layer: 'setting', status: 'not_requested' },
        { id: 'return:7:9', layer: 'return', status: 'answered' },
      ],
    },
  };
  const short = JSON.parse(sessionView('lyric_revise', blocks(live))[1].text);
  assert.deepEqual(short.not_checked, [
    'function: SINGLE_INSTANCE',
    "function: FUNCTION_UNDECLARED — no section declares 'bridge'",
    'setting (which syllable sits on which pulse): no beat grid or isochrony declared',
  ]);
});

// THE ROW SAYS WHICH FINDING IS ITS OWN (finding 30, from R2's review of the
// fix). A refusal whose failed words all sit on draft lines writes `:L<n>`
// rows and no numbered one, so a later refusal of the same code is the code's
// SECOND finding and its FIRST numbered row, and counting rows named the
// first. The record here is the grader's own, on a seeded song with one
// return written out in full and one abbreviated with a pointer
// (`pointed_return_song` in lyric-harness/quality/fixtures/seeded_lines.py).
test('a numbered row is paired with the finding the grader names for it', async () => {
  const { findingForRow } = await import('./coverage_advice.js');
  const harness = fileURLToPath(new URL('../lyric-harness/', import.meta.url));
  const record = JSON.parse(
    execFileSync(
      'python3',
      [
        '-B',
        '-c',
        [
          'import json, sys',
          "sys.path.insert(0, '.')",
          'import lyric_harness as lh',
          'from quality.fixtures import seeded_lines',
          'from quality.revise import Reviser',
          'lex = lh.Lexicon()',
          'lines, blueprint, unread = seeded_lines.pointed_return_song(lex)',
          'rows = []',
          'found = Reviser(lex=lex)._function_findings(lines, blueprint, coverage_out=rows)',
          'print(json.dumps(dict(unread=unread, coverage=dict(obligations=rows), findings=[',
          '    dict(code=f.code, severity=f.severity, message=f.message,',
          '         evidence=f.evidence, locations=f.locations) for f in found])))',
        ].join('\n'),
      ],
      { cwd: harness, encoding: 'utf8', maxBuffer: 1 << 24 }
    )
  );
  const [written, pointed] = record.unread;
  const own = record.findings.filter((f) => f.code === 'END_WORD_UNREADABLE');
  const numbered = record.coverage.obligations.filter(
    (o) => o.code === 'END_WORD_UNREADABLE' && o.line === undefined
  );
  assert.equal(own.length, 2, 'PREMISE: the same refusal twice, once for each return');
  assert.equal(numbered.length, 1, 'PREMISE: and one numbered row between them');
  assert.deepEqual([...new Set(numbered[0].failed_words.map((f) => f.word))], [pointed]);
  const paired = findingForRow(record)(numbered[0]);
  assert.ok(
    paired.evidence.includes(`'${pointed}'`) && !paired.evidence.includes(`'${written}'`),
    `the row about '${pointed}' is paired with the finding about it, not the one about ` +
      `'${written}': ${paired.evidence}`
  );
  // A record written before the grader said which finding is the row's own
  // keeps the reading it had: the k-th numbered row is the code's k-th finding.
  const { finding_index: _dropped, ...older } = numbered[0];
  assert.equal(findingForRow(record)(older), own[0]);
});

// A question that was never put has no finding to quote, so its coverage row
// carries the grader's own sentence (quality/revise.py, #676): the short
// verdict prints that, and a finding's message still wins where one exists.
test('not_checked prints an unasked question from the sentence its own row carries', () => {
  const live = {
    ...verdict,
    coverage: {
      certified: true,
      refused_obligations: [],
      obligations: [
        { id: 'function:draft', layer: 'function', status: 'answered' },
        {
          id: 'function:CONTRAST_NOT_CHECKED:draft',
          layer: 'function',
          status: 'not_requested',
          code: 'CONTRAST_NOT_CHECKED',
          message: 'not checked: whether the chorus differs from the verse',
          evidence: 'The one contrast measured is the bridge against the verse.',
        },
        {
          id: 'function:EFFECT_NOT_VERIFIED:draft',
          layer: 'function',
          status: 'not_requested',
          code: 'EFFECT_NOT_VERIFIED',
          message: 'not verified from text: build (whether tension rises)',
          evidence: '',
        },
        { id: 'meter:draft', layer: 'meter', status: 'answered' },
        { id: 'slot_grid:draft', layer: 'slot_grid', status: 'answered' },
        { id: 'setting:draft', layer: 'setting', status: 'answered' },
      ],
    },
  };
  const short = JSON.parse(sessionView('lyric_revise', blocks(live))[1].text);
  assert.deepEqual(short.not_checked, [
    'function: CONTRAST_NOT_CHECKED — not checked: whether the chorus differs from the verse',
    'function: EFFECT_NOT_VERIFIED — not verified from text: build (whether tension rises)',
  ]);
});

// A layer row may carry the grader's sentence too (quality/revise.py, #676):
// `function:draft` when no section declares a function says a heading is only
// a label. It is printed in place of "not requested"; a layer row without one
// reads as it always has.
test('not_checked prints a layer row from the sentence its own row carries', () => {
  const said =
    'section types were not checked: no section is declared as a verse, chorus or any other type, and a heading is only a label';
  const live = {
    ...verdict,
    coverage: {
      certified: true,
      refused_obligations: [],
      obligations: [
        { id: 'function:draft', layer: 'function', status: 'not_requested', message: said },
        { id: 'shape:draft', layer: 'shape', status: 'not_requested' },
        { id: 'meter:draft', layer: 'meter', status: 'not_requested' },
        { id: 'slot_grid:draft', layer: 'slot_grid', status: 'answered' },
        { id: 'setting:draft', layer: 'setting', status: 'answered' },
      ],
    },
  };
  const short = JSON.parse(sessionView('lyric_revise', blocks(live))[1].text);
  assert.deepEqual(short.not_checked, [
    `function: ${said}`,
    'shape: not requested',
    'meter: no blueprint declared',
  ]);
});

// A grade at exit 0 or 3 that the creation gate records names the call that
// takes this exact draft on (lyric_tools.js sets `next`). The short verdict
// copies it as its last field and never invents one.
test('the short verdict ends with the next call the grade names, and has none without one', () => {
  const next =
    "Call lyric_revise with this exact draft, unchanged, and this grade's seed and declarations.";
  const next_call = { tool: 'lyric_revise', args: { seed: 3 } };
  const out = (v, tool = 'lyric_grade') =>
    JSON.parse(publicToolResult({ content: blocks(v) }, null, { tool }).content[1].text);
  const withNext = out({ ...verdict, next });
  assert.equal(withNext.next, next);
  assert.equal(Object.hasOwn(withNext, 'next_call'), false, 'no next_call without one');
  const withCall = out({ ...verdict, next, next_call });
  assert.deepEqual(withCall.next_call, next_call);
  assert.equal(Object.keys(withCall).at(-1), 'next', 'next stays the last field');
  assert.deepEqual(Object.keys(withCall).slice(-2), ['next_call', 'next']);
  assert.equal(Object.hasOwn(out({ ...verdict, next_call: 'x' }), 'next_call'), false);
  assert.equal(Object.keys(withNext).at(-1), 'next', 'next is the last field');
  for (const tool of ['lyric_grade', 'lyric_revise'])
    assert.equal(Object.hasOwn(out(verdict, tool), 'next'), false, `${tool} without next`);
  assert.equal(Object.hasOwn(out({ ...verdict, next: { call: 'x' } }), 'next'), false);
});

// Under a plan that replaced the session's first plan the verdict carries
// `plan_lineage` (lyric_workflow.js, issue #676). The short verdict keeps it
// whole: it is the only place a finished grade or revise says the song now
// answers to a different contract than the one the session started with.
test('the short verdict keeps the plan lineage whole, and has none on a first plan', () => {
  const lineage = {
    first_plan: { seed: 16, plan_sha256: 'a'.repeat(64) },
    plans_recorded: 2,
    declared_changes: [{ field: 'title', first: TITLE, now: null }],
    drawn_changes: [{ what: 'hook', first: true, now: false }],
    note: 'PLAN REPLACED: this is not the first plan this session recorded (that was seed 16).',
  };
  const out = (v, tool) =>
    JSON.parse(publicToolResult({ content: blocks(v) }, null, { tool }).content[1].text);
  for (const tool of ['lyric_grade', 'lyric_revise']) {
    assert.deepEqual(out({ ...verdict, plan_lineage: lineage }, tool).plan_lineage, lineage, tool);
    assert.equal(Object.hasOwn(out(verdict, tool), 'plan_lineage'), false, `${tool} first plan`);
  }
});

// THE NEXT STEP AFTER AN UNCERTIFIED STOP IS READ OFF WHAT WAS REFUSED
// (coverage_advice.js, issue #676). The note used to recommend
// `pronunciations` for every exit 2 with nothing open; a refused declaration
// with no unread word in the draft got advice that could not clear it.
test('an uncertified stop is told what can clear it, by what was actually refused', async () => {
  const { uncertifiedAdvice, declarationAdvice, refusedByRemedy, READING_ADVICE } =
    await import('./coverage_advice.js');
  const hookNote = {
    ...note('HOOK_UNDECLARED', []),
    message: 'no hook was declared, so no hook question was asked',
  };
  // No flag, no ban, no unread word: only the hook declaration is refused.
  const declarationOnly = {
    exit_code: 2,
    findings: [hookNote],
    coverage: {
      certified: false,
      obligations: [
        { id: 'function:draft', layer: 'function', status: 'refused' },
        {
          id: 'function:HOOK_UNDECLARED:3',
          layer: 'function',
          status: 'refused',
          code: 'HOOK_UNDECLARED',
        },
        {
          id: 'function:SINGLE_INSTANCE:1',
          layer: 'function',
          status: 'not_requested',
          code: 'SINGLE_INSTANCE',
        },
        { id: 'shape:draft', layer: 'shape', status: 'answered' },
      ],
      refused_obligations: ['function:draft', 'function:HOOK_UNDECLARED:3'],
    },
  };
  const said = uncertifiedAdvice(declarationOnly);
  assert.match(said, /^What was not judged is a DECLARATION, not a word: /);
  assert.ok(
    said.includes(
      'function: HOOK_UNDECLARED — no hook was declared, so no hook question was asked'
    ),
    'the refused declaration is named with the grader’s own message for it'
  );
  assert.ok(!said.includes(READING_ADVICE), 'no unread word, so no pronunciation step');
  assert.ok(
    !said.includes('function:draft'),
    'the layer aggregate is not listed beside the row that explains it'
  );
  assert.ok(
    !said.includes('SINGLE_INSTANCE'),
    'a question nobody asked is not presented as something to clear'
  );
  assert.match(said, /No rewrite of a line and no `pronunciations` entry can clear it/);
  assert.match(
    said,
    /only changing what was declared can \(the blueprint or plan declaration that finding names\)\./
  );
  assert.deepEqual(refusedByRemedy(declarationOnly), {
    reading: false,
    declarations: [
      'function: HOOK_UNDECLARED — no hook was declared, so no hook question was asked',
    ],
    other: [],
  });

  // CONTROL: an unread word alone keeps the note exactly as it has always read.
  const wordOnly = {
    exit_code: 2,
    findings: [],
    coverage: {
      certified: false,
      obligations: [
        { id: 'rhyme:1:2:0', layer: 'rhyme', status: 'refused' },
        {
          id: 'function:END_WORD_UNREADABLE:L2',
          layer: 'function',
          status: 'refused',
          code: 'END_WORD_UNREADABLE',
          line: 2,
          token: 5,
          word: 'qzzxv',
        },
      ],
      refused_obligations: ['rhyme:1:2:0', 'function:END_WORD_UNREADABLE:L2'],
    },
  };
  assert.equal(
    uncertifiedAdvice(wordOnly),
    'Resolve the unread words with `pronunciations` (lyric_grade lists the options), grade again, and start a new run with `new_run: true`.'
  );
  assert.equal(declarationAdvice(wordOnly), '', 'and names no declaration');

  // Both at once: each cause gets its own step, and neither is dropped.
  const both = {
    ...declarationOnly,
    coverage: {
      ...declarationOnly.coverage,
      obligations: [...declarationOnly.coverage.obligations, ...wordOnly.coverage.obligations],
    },
  };
  const saidBoth = uncertifiedAdvice(both);
  assert.match(saidBoth, /^Part of what was not judged is a DECLARATION, not a word: /);
  assert.ok(saidBoth.includes(`${READING_ADVICE}.`));
  assert.match(declarationAdvice(both, { also: true }), /^ALSO NOT JUDGED, and no rewrite will/);

  // Only the id list (a short or older record): still read, never dropped.
  assert.match(
    uncertifiedAdvice({ coverage: { refused_obligations: ['meter:L1'] } }),
    /^Resolve the unread words/
  );
  // A refused row that names neither a word nor a declaration is pointed at.
  assert.equal(
    uncertifiedAdvice({
      coverage: { obligations: [{ id: 'setting:draft', layer: 'setting', status: 'refused' }] },
    }),
    'Read `coverage` for the refused obligation(s) setting:draft. After any change, grade again, and start a new run with `new_run: true`.'
  );
  // Nothing on record to read a cause from: no cause is guessed.
  const blind = uncertifiedAdvice({});
  assert.ok(!blind.includes('pronunciations'), 'a word is not blamed without a refused word');
  assert.match(blind, /^Read `coverage` for what was not judged/);
});

// A 100-line song on a drawn plan (2026-11-15). A pair left unjudged because
// one bound word lacks the place its group's type reads was listed with that
// line's two-reading words, as if choosing among them could help; and a pair
// that failed its rule named no clause of it. The grader now sends the member
// as data (`subject`: `unanchored_member`, then line, word and place) and the
// clause in its evidence; the short verdict and the next step read both.
test('an unjudged pair names the word that lacks its place, and a failed pair its clause', async () => {
  const { unjudgedWords, unjudgedWordLines } = await import('./coverage_advice.js');
  const options = (line, word, readings) => ({
    word,
    matching_lines: [line],
    dictionary_readings: Array.from({ length: readings }, () => ({})),
  });
  const v = {
    exit_code: 2,
    findings: [
      {
        code: 'SCHEME_UNREADABLE',
        severity: 'note',
        message: '<message>',
        evidence: '<evidence>',
        locations: [4, 9],
        subject: ['unanchored_member', 9, '<word>', '<place>'],
      },
      {
        code: 'SCHEME_VIOLATION',
        severity: 'flag',
        message: '<fails>',
        evidence:
          "<lead> — <how judged>; where P is on L2 and Q on L3, it fails: <clause one>; <clause two> (score 0.5; '<a>' ~ '<b>')",
        locations: [2, 3],
      },
    ],
    coverage: { refused_obligations: ['rhyme:4:9:0', 'meter:<CODE>:L6', 'prominence:L7'] },
    pronunciation_options: {
      items: [
        options(4, '<two readings>', 2),
        options(9, '<also two>', 2),
        options(6, '<unread>', 0),
        options(7, '<seven>', 2),
      ],
    },
  };
  assert.deepEqual(unjudgedWords(v), {
    unanchored: [{ line: 9, word: '<word>', how: '<place>' }],
    unread: [{ line: 6, word: '<unread>' }],
    readings: true,
  });
  assert.deepEqual(unjudgedWordLines(v), [
    "L6: '<unread>' has no dictionary reading.",
    "L9: change '<word>', or declare a reading for it with `pronunciations`. Its group's type reads the word <place>, and no dictionary reading of '<word>' has such a place.",
  ]);
  const blocking = blockingOf(v);
  const at = (n) => blocking.find((b) => b.startsWith(`L${n}: not judged`));
  for (const n of [4, 9]) {
    assert.ok(
      at(n).includes(
        "no dictionary reading of L9 '<word>' has a place to be read <place>, which this group's type needs: change the word, or declare a reading that has it"
      ),
      at(n)
    );
    assert.ok(
      !at(n).includes('more than one reading'),
      `choosing among dictionary readings cannot help: ${at(n)}`
    );
  }
  assert.ok(at(7).includes('words with more than one reading: L7 <seven>'), at(7));
  assert.ok(at(6).includes('no dictionary reading listed: L6 <unread>'), at(6));
  assert.ok(
    blocking[0].endsWith(
      "; compared '<a>' ~ '<b>'; where P is on L2 and Q on L3, it fails: <clause one>; <clause two>"
    ),
    blocking[0]
  );
  // A member named for a line nothing refused is not advice about this verdict.
  const elsewhere = structuredClone(v);
  elsewhere.findings[0].subject[1] = 40;
  assert.deepEqual(unjudgedWords(elsewhere).unanchored, []);
});

// ── Bug hunt 2026-11-20, findings 30–33. Each fixture below is the shape the
// raw connector returned for the finding's own repro (a grade of seed 7 at 8
// lines; three checks), cut down to the rows the projection reads.

// Finding 30. Two undeclared-section questions carry one code, and the short
// verdict named both rows by the FIRST finding with that code, so the set
// merged them and the 'bridge' question was never mentioned.
test('not_checked names each undeclared-section question by its own finding', async () => {
  const fn = (code, message) => ({ ...note(code, []), message });
  const row = (code, index) => ({
    id: `function:${code}:${index}`,
    layer: 'function',
    status: 'not_requested',
    code,
  });
  const live = {
    ...verdict,
    findings: [
      ...verdict.findings,
      fn('FUNCTION_UNDECLARED', "no section declares function 'chorus'"),
      fn(
        'SINGLE_INSTANCE',
        "'refrain' occurs once, so 'does it land in the same place each time' has no second time"
      ),
      fn('FUNCTION_UNDECLARED', "no section declares 'bridge'"),
      fn('HOOK_UNDECLARED', 'no hook was declared, so no hook question was asked'),
    ],
    coverage: {
      certified: true,
      refused_obligations: [],
      obligations: [
        { id: 'function:draft', layer: 'function', status: 'answered' },
        row('FUNCTION_UNDECLARED', 0),
        row('SINGLE_INSTANCE', 1),
        row('FUNCTION_UNDECLARED', 2),
        row('HOOK_UNDECLARED', 3),
        { id: 'setting:draft', layer: 'setting', status: 'not_requested' },
      ],
    },
  };
  const short = JSON.parse(sessionView('lyric_grade', blocks(live))[1].text);
  assert.deepEqual(short.not_checked, [
    "function: FUNCTION_UNDECLARED — no section declares function 'chorus'",
    "function: SINGLE_INSTANCE — 'refrain' occurs once, so 'does it land in the same place each time' has no second time",
    "function: FUNCTION_UNDECLARED — no section declares 'bridge'",
    'function: HOOK_UNDECLARED — no hook was declared, so no hook question was asked',
    'setting (which syllable sits on which pulse): no beat grid or isochrony declared',
  ]);
  // The same binding where the rows are REFUSED declarations: each is named
  // with its own finding's message, not the first one's.
  const { refusedByRemedy } = await import('./coverage_advice.js');
  const refused = structuredClone(live);
  for (const o of refused.coverage.obligations)
    if (o.code === 'FUNCTION_UNDECLARED') o.status = 'refused';
  assert.deepEqual(refusedByRemedy(refused).declarations, [
    "function: FUNCTION_UNDECLARED — no section declares function 'chorus'",
    "function: FUNCTION_UNDECLARED — no section declares 'bridge'",
  ]);
});

// Finding 31. The grader writes the compared words with Python's repr, which
// puts DOUBLE quotes around a word that has an apostrophe ('stay' ~ "don't").
// The short verdict matched single quotes only, so the row lost its words.
test('a failed pair keeps its compared words when one has an apostrophe', () => {
  const failed = (lines, pair) =>
    flag(
      'SCHEME_VIOLATION',
      lines,
      'two lines of one group do not stand in the relation it requires',
      'NO_RELATION: no admitted relation at its cut (theta_rhyme=0.75) — no registry type ' +
        `holds at its bound words (score 0.527; ${pair}) — NAMED PAIR IS NOT THE EVIDENCE`
    );
  const rows = blockingOf({
    findings: [
      failed([1, 3], `'stay' ~ "don't"`),
      failed([2, 4], `'dark' ~ 'stone'`),
      failed([5, 7], `"can't" ~ "won't"`),
    ],
  });
  assert.equal(rows.length, 3, 'findings that differ only in the pair are not merged');
  assert.ok(rows[0].endsWith(`; compared 'stay' ~ "don't"`), rows[0]);
  assert.ok(rows[1].endsWith("; compared 'dark' ~ 'stone'"), rows[1]);
  assert.ok(rows[2].endsWith(`; compared "can't" ~ "won't"`), rows[2]);
});

// Finding 32. A pair left unjudged ONLY because an end word has no
// dictionary reading listed every word with two readings on both lines,
// function words included. Choosing among those cannot clear the refusal,
// and the verdict's own `next` names only the unread word.
test('a pair unjudged for an unread end word lists no two-reading words', () => {
  const unread = (lines, anchorLine) => ({
    ...note('SCHEME_UNREADABLE', lines),
    message:
      'L1/L2 are mandated together (group(s) A) and the harness could not read a declared ' +
      'rhyme anchor, so this rhyme is UNKNOWN rather than absent',
    subject: ['unreadable_anchor', anchorLine],
  });
  const two = (word, line) => ({
    word,
    matching_lines: [line],
    dictionary_readings: [{}, {}],
  });
  const v = {
    findings: [unread([1, 2], 1), note('UNREADABLE_END_WORD', [1])],
    coverage: { refused_obligations: ['rhyme:1:2:0'] },
    pronunciation_options: {
      items: [
        two('the', 1),
        two(W[11], 1),
        { word: 'qzxvbrt', matching_lines: [1], dictionary_readings: [] },
        two('and', 2),
        two(W[12], 2),
      ],
    },
  };
  assert.deepEqual(blockingOf(v), [
    'L1: not judged — rhyme with L2 (SCHEME_UNREADABLE, UNREADABLE_END_WORD); no dictionary reading listed: L1 qzxvbrt',
    'L2: not judged — rhyme with L1 (SCHEME_UNREADABLE); no dictionary reading listed: L1 qzxvbrt',
  ]);
  // A pair whose readings DISAGREE is a different cause under the same code:
  // there the two-reading words are what the writer chooses among.
  const undecided = structuredClone(v);
  undecided.findings = [
    {
      ...note('SCHEME_UNREADABLE', [1, 2]),
      message:
        "L1/L2 are mandated together (group(s) A) and a word's readings disagree on what the " +
        'declared structure compares, so this rhyme is UNDECIDED rather than absent',
      subject: [],
    },
  ];
  undecided.pronunciation_options.items = undecided.pronunciation_options.items.filter(
    (o) => o.dictionary_readings.length
  );
  assert.ok(
    blockingOf(undecided)[0].includes(
      `words with more than one reading: L1 the, ${W[11]}; L2 and, ${W[12]}`
    ),
    blockingOf(undecided)[0]
  );
  // The same row also unjudged on its meter keeps the list: this fix is about
  // a row refused for the unread end word and nothing else.
  const mixed = structuredClone(v);
  mixed.coverage.refused_obligations.push('meter:COUNT_IS_A_LOWER_BOUND:L1');
  assert.ok(
    blockingOf(mixed)[0].includes('words with more than one reading'),
    blockingOf(mixed)[0]
  );
});

// Finding 33. A draft too short to grade is refused as `floor:draft`, and the
// one finding that says why is a note, which the short view only counts. The
// writer saw "whole draft: not judged — floor:draft" and no reason.
test('a too-short draft says why its floor was not judged', async () => {
  const short = {
    findings: [
      {
        ...note('OUT_OF_CALIBRATED_LENGTH', []),
        message:
          '3 tokens is outside every calibrated length; the length-sensitive checks did not run',
      },
    ],
    coverage: {
      refused_obligations: ['floor:draft'],
      obligations: [{ id: 'floor:draft', layer: 'floor', status: 'refused' }],
    },
  };
  assert.deepEqual(blockingOf(short), [
    'whole draft: not judged — floor:draft (OUT_OF_CALIBRATED_LENGTH — 3 tokens is outside every calibrated length; the length-sensitive checks did not run)',
  ]);
  // No such finding on the record: the id stands alone, as it always did.
  assert.deepEqual(blockingOf({ ...short, findings: [] }), [
    'whole draft: not judged — floor:draft',
  ]);
  // The codes are the grader's own floor gate (quality/floor.py), held equal.
  const { FLOOR_GATE_CODES } = await import('./verdict_view.js');
  const { readFileSync } = await import('node:fs');
  const source = readFileSync(
    new URL('../lyric-harness/quality/floor.py', import.meta.url),
    'utf8'
  );
  const tuple = source.match(/^FLOOR_GATE_CODES = \(([^)]*)\)/m)?.[1] ?? '';
  assert.deepEqual(
    [...FLOOR_GATE_CODES],
    [...tuple.matchAll(/"([A-Z_]+)"/g)].map((m) => m[1])
  );
});
