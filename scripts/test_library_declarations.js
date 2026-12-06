#!/usr/bin/env node
'use strict';
// test_library_declarations.js — the Library tab's saved pronunciation choices
// across the reader's word cut (src/library/analysis.js savedInterpretation,
// src/lyric-tokens.js v1GraderSpans / rebindBySpan).
//
// A choice saved on a device names a word of an exact line by token number.
// Records written now carry `token_cut`; a record without it is read under
// both cuts (the two-cut rule): the same characters under both, or a match
// only under the current cut (v2), keeps its number; a match only under the
// earlier cut (v1) is rebound once, by exact raw-span identity; different
// characters under the two, or neither, is set aside naming both. A reading
// picked from analysis evidence goes through the same rule, and evidence from
// a job that records no word cut is not picked from at all. The harness is
// the oracle for both cuts: lyric_harness._v1_token_spans and
// reader_token_spans(..., 'v2').
const assert = require('node:assert/strict');
const test = require('node:test');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { execFileSync } = require('node:child_process');
const LT = require('../src/lyric-tokens.js');
const { cutLines } = require('./_drawn_cut_lines');
// The chunk runs in its own realm: compare its values as plain JSON.
const P = (x) => (x === undefined ? x : JSON.parse(JSON.stringify(x)));
const same = (a, b, m) => assert.deepStrictEqual(P(a), P(b), m);

const ROOT = path.join(__dirname, '..');
const HARNESS = path.join(ROOT, 'lyric-harness');

// The analysis chunk as the build wraps it (CMLibraryDefine), in a context
// with the shared reader and inert page helpers.
function loadAnalysis() {
  let chunk = null;
  const ctx = vm.createContext({
    CMLyricTokens: LT,
    CMLibraryDefine: (name, factory) => {
      chunk = factory();
    },
    esc: (s) => String(s),
    icon: () => '',
    showToast: () => {},
    uiDownload: () => {},
    uiEmptyState: () => '',
    uiTabIndex: () => -1,
    crypto: globalThis.crypto,
    TextEncoder,
    console,
  });
  const src = fs.readFileSync(path.join(ROOT, 'src/library/analysis.js'), 'utf8');
  vm.runInContext(`CMLibraryDefine("analysis", function () {\n${src}\n});`, ctx);
  return chunk;
}
const A = loadAnalysis();

// The harness's own cuts for a list of lines: [{ v1, v2 }] per line, each
// [[text, [[a, b], ...]], ...] in codepoints (strip_parens False, as the
// Library reads every line with its asides sung).
function harnessCuts(lines, stripParens = false) {
  const py = `
import sys, json
sys.path.insert(0, ${JSON.stringify(HARNESS)})
import lyric_harness as LH
out = []
for t in json.load(sys.stdin):
    v1 = LH._v1_token_spans(t, ${stripParens ? 'True' : 'False'})
    v2 = LH.reader_token_spans(t, ${stripParens ? 'True' : 'False'}, 'v2')
    out.append({'v1': None if v1 is None else [[x, [list(p) for p in ps]] for x, ps in v1],
                'v2': [[x, [list(p) for p in ps]] for x, ps in v2]})
print(json.dumps(out))`;
  return JSON.parse(
    execFileSync('python3', ['-c', py], { input: JSON.stringify(lines), maxBuffer: 1 << 28 })
  );
}
// UTF-16 pieces -> codepoint pieces, for comparing with the harness.
function cpPieces(text, pieces) {
  const map = new Map();
  let u = 0,
    cp = 0;
  for (const c of Array.from(text)) {
    map.set(u, cp++);
    u += c.length;
  }
  map.set(u, cp);
  return pieces.map(([a, b]) => [map.get(a), map.get(b)]);
}

// The lines, every word drawn (scripts/_drawn_cut_lines.js names each shape):
// OH is `Up--up, up c d` and OHS says `up` once more, NUMERAL is `g 4 g, g h i`,
// SPLIT is `j:--k l m`, LONE is `U--h, N`, and PLAIN is a drawn five-word line.
const C = cutLines('library-declarations/cut-lines');
const { OH, OHS, NUMERAL, PLAIN, SPLIT, LONE } = C;
// A harness span as the page's reasons print it.
const chars = ([[a, b]]) => `characters ${a + 1}–${b}`;
const row = (line, token, word, extra = {}) => ({
  line,
  token,
  word,
  phones: ['AA1'],
  basis: 'declared',
  source: 'the singer',
  ...extra,
});
// A device store over a Map, counting writes (the page's lib.device shape).
function memoryDevice(seed = {}) {
  const map = new Map(Object.entries(structuredClone(seed)));
  const dev = {
    writes: 0,
    map,
    get: async (k, fallback) => (map.has(k) ? structuredClone(map.get(k)) : fallback),
    set: async (k, v) => {
      dev.writes++;
      map.set(k, structuredClone(v));
    },
  };
  return dev;
}
const KEY = 'interpretation:unit:rev';
const READING = { reading_unit_id: 'unit', reading_revision: 'rev' };

test('the v1 migration cut is the harness’s _v1_token_spans on every fixture line', () => {
  const fixture = JSON.parse(
    fs.readFileSync(path.join(HARNESS, 'quality/fixtures/reader_v2_mirror.json'), 'utf8')
  );
  const lines = [
    ...fixture.cases.map((c) => c.text),
    OH,
    NUMERAL,
    SPLIT,
    // The elision shapes, on drawn words: a spaced `’s`; `'ll` and a mark
    // that ends the line; `'S`, a doubled space and `'d` round an aside; the
    // three other apostrophes; and `'m`.
    `${C.Up} ’s ${C.third} ${C.fourth} ${C.thrice}`,
    `${C.Up} 'll ${C.third} ${C.fourth} ${C.thrice}'`,
    `${C.up} 'S  ${C.third} (${C.fourth}) 'd`,
    `${C.Up}’${C.third} ʼ${C.fourth} ＇d`,
    `${C.up} 'm ${C.third} ${C.fourth}`,
    "x 'S y",
    "\u{1D400}b 's x",
  ];
  for (const strip of [false, true]) {
    const py = harnessCuts(lines, strip);
    let bad = 0;
    lines.forEach((t, i) => {
      const got = LT.v1GraderSpans(t, strip);
      const mine = got && got.map((s) => [s.text, cpPieces(t, s.pieces)]);
      if (JSON.stringify(mine) !== JSON.stringify(py[i].v1)) {
        bad++;
        if (bad <= 3) console.error('DISAGREE', strip, JSON.stringify(t), mine, py[i].v1);
      }
    });
    assert.equal(bad, 0, `stripParens ${strip}`);
  }
});

test('the two-cut rule table for an unmarked choice (harness spans as oracle)', () => {
  const lines = [OH, OHS, NUMERAL, LONE, SPLIT, PLAIN];
  const cuts = Object.fromEntries(harnessCuts(lines).map((c, i) => [lines[i], c]));
  // The oracle: which cut names `word` at `token`, and on which characters.
  const oracle = (line, token, word) => {
    const at = (cut) => {
      const t = cuts[line][cut]?.[token - 1];
      return t && t[0] === word ? JSON.stringify(t[1]) : null;
    };
    return { v1: at('v1'), v2: at('v2') };
  };
  const table = [
    // [line, token, word, expected: kept | rebound N | aside]
    [PLAIN, 5, C.last, 'kept'], // same characters under both
    [OH, 3, C.up, 'kept'], // v1's word 3 is the word after it: v2 only
    [LONE, 3, C.lone, 'kept'], // v1 has two words: v2 only
    [LONE, 2, C.lone, 3], // v1 only: rebound to the same characters
    [OH, 3, C.third, 4], // v1 only
    [NUMERAL, 2, C.thrice, 3], // v1 only (v2's word 2 is the numeral)
    [OH, 2, C.up, 'aside'], // both, on different characters
    [OHS, 3, C.up, 'aside'], // both, on different characters
    [NUMERAL, 3, C.thrice, 'aside'], // both, on different characters
    [NUMERAL, 2, C.up, 'aside'], // neither
    [SPLIT, 2, `--${C.right}`, 'aside'], // v1 only, and no current word is exactly it
  ];
  for (const [line, token, word, want] of table) {
    const o = oracle(line, token, word);
    const s = A.savedInterpretation({ declarations: { pronunciations: [row(line, token, word)] } });
    const sent = s.declarations.pronunciations;
    const label = `${line} #${token} ${word}`;
    if (want === 'kept') {
      assert.ok(o.v2 && (!o.v1 || o.v1 === o.v2), `${label}: oracle says kept`);
      same(sent, [row(line, token, word)], label);
      same(s.undecided, [], label);
    } else if (typeof want === 'number') {
      assert.ok(o.v1 && !o.v2, `${label}: oracle says v1 only`);
      same(
        sent.map((r) => r.token),
        [want],
        label
      );
      same(cuts[line].v2[want - 1][1], JSON.parse(o.v1), `${label}: same characters`);
      same(s.renumbered, [{ word, line, from: token, to: want }], label);
    } else {
      same(sent, [], label);
      assert.equal(s.undecided.length, 1, label);
    }
  }
});

test('a choice valid under both cuts on different characters is set aside naming both', () => {
  // The characters each cut gives the token, from the harness's spans.
  const [oh, ohs, numeral] = harnessCuts([OH, OHS, NUMERAL]);
  for (const [line, token, cuts] of [
    [OH, 2, oh],
    [OHS, 3, ohs],
  ]) {
    const earlier = chars(cuts.v1[token - 1][1]);
    const current = chars(cuts.v2[token - 1][1]);
    assert.notEqual(earlier, current, `${line}: the two cuts name different characters`);
    // The helper's own count of these places, which the page checks print.
    same(
      [earlier, current],
      line === OH ? [C.ohEarlier, C.ohCurrent] : [C.ohsEarlier, C.ohsCurrent]
    );
    const s = A.savedInterpretation({ declarations: { pronunciations: [row(line, token, C.up)] } });
    same(s.declarations.pronunciations, []);
    const reason = s.undecided[0].reason;
    assert.ok(reason.includes(`“${C.up}” at ${earlier} under the earlier word cut`), reason);
    assert.ok(reason.includes(`“${C.up}” at ${current} under the current one`), reason);
    assert.match(reason, /does not say which cut counted it/);
    assert.ok(A.analysisRequest(READING, s, null, 'k').refused);
  }
  const neither = A.savedInterpretation({
    declarations: { pronunciations: [row(NUMERAL, 2, C.up)] },
  });
  const reason = neither.undecided[0].reason;
  assert.ok(
    reason.includes(
      `not “${C.up}” under either word cut: the earlier word cut has “${C.thrice}” at ` +
        `${chars(numeral.v1[1][1])} there and the current one has “4” at ${chars(numeral.v2[1][1])}`
    ),
    reason
  );
});

test('an unmarked v1-only choice is rebound to the same characters, with a notice', () => {
  // `U--h, ` is six characters, so LONE's word starts at character 6.
  const [lone] = harnessCuts([LONE]);
  same(lone.v1[1], [C.lone, [[6, 6 + C.lone.length]]]);
  same(lone.v2[2], [C.lone, [[6, 6 + C.lone.length]]]);
  const stored = {
    declarations: { pronunciations: [row(LONE, 2, C.lone), row(OH, 3, C.third)] },
  };
  const s = A.savedInterpretation(stored);
  const sent = s.declarations.pronunciations;
  same(
    sent.map((r) => [r.token, r.word]),
    [
      [3, C.lone],
      [4, C.third],
    ]
  );
  // Nothing but `token` moves: the row keeps the connector's six keys.
  same(Object.keys(sent[0]), Object.keys(row(LONE, 2, C.lone)));
  same(s.undecided, []);
  const notice = A.renumberedNotice(s.renumbered);
  assert.ok(notice.includes(`“${C.lone}” token 2 → 3`), notice);
  assert.ok(notice.includes(`“${C.third}” token 3 → 4`), notice);
  assert.match(notice, /no word-cut mark/);
  const body = A.analysisRequest(READING, s, null, 'k');
  same(body.declaration_set.pronunciations, sent);
  assert.equal(body.idempotency_key, 'k');
});

// The retained chunk of the previous version saves `{ declarations }` with no
// mark, so a record this page wrote under the current cut comes back
// unmarked. Its v2-only and same-character rows survive as they were; a row
// that names different words under the two cuts is not guessed at.
test('a current-cut record re-saved without its mark keeps every row it can prove', () => {
  const marked = {
    declarations: {
      pronunciations: [row(LONE, 3, C.lone), row(PLAIN, 5, C.last), row(OHS, 3, C.up)],
    },
    token_cut: LT.SCHEME,
  };
  same(
    A.savedInterpretation(marked).declarations.pronunciations.map((r) => r.token),
    [3, 5, 3]
  );
  const s = A.savedInterpretation({ declarations: marked.declarations });
  same(
    s.declarations.pronunciations.map((r) => [r.word, r.token]),
    [
      [C.lone, 3],
      [C.last, 5],
    ]
  );
  same(s.renumbered, []);
  same(
    s.undecided.map((u) => [u.row.word, u.row.token]),
    [[C.up, 3]]
  );
});

test('a line whose cut did not change binds byte-identically', () => {
  const stored = {
    declarations: { pronunciations: [row(PLAIN, 5, C.last)], hooks: [{ text: 'x', source: 's' }] },
  };
  const s = A.savedInterpretation(stored);
  assert.equal(JSON.stringify(s.declarations), JSON.stringify(stored.declarations));
  assert.equal(s.declarations.pronunciations[0], stored.declarations.pronunciations[0]);
  same(s.renumbered, []);
  same(s.undecided, []);
  assert.equal(s.legacy, undefined, 'nothing moved, so no legacy copy is kept');
  assert.equal(A.renumberedNotice(s.renumbered), '');
  assert.equal(
    JSON.stringify(A.analysisRequest(READING, s, null, 'k').declaration_set),
    JSON.stringify(stored.declarations)
  );
});

test('a choice no current word covers exactly is set aside, never sent', () => {
  // SPLIT is `j:--k ...`: the earlier cut's second word is the dash run and
  // `k`, the current one's is `k` alone.
  const [split] = harnessCuts([SPLIT]);
  const dash = C.left.length + 1;
  const end = dash + 2 + C.right.length;
  same(split.v1[1], [`--${C.right}`, [[dash, end]]]);
  same(split.v2[1], [C.right, [[dash + 2, end]]]);
  const stored = {
    declarations: {
      pronunciations: [
        row(SPLIT, 2, `--${C.right}`), // v2 splits the old token: no exact span
        row(NUMERAL, 2, C.up), // the old number no longer names its word
        row(OH, 3, C.third), // moves (it is token 3 under v1, 4 under v2)
        row(PLAIN, 1, C.first), // unchanged
      ],
    },
  };
  const s = A.savedInterpretation(stored);
  same(
    s.declarations.pronunciations.map((r) => [r.word, r.token]),
    [
      [C.third, 4],
      [C.first, 1],
    ]
  );
  same(
    s.undecided.map((u) => [u.row.word, u.row.token]),
    [
      [`--${C.right}`, 2],
      [C.up, 2],
    ]
  );
  assert.match(s.undecided[0].reason, /no word of the current cut covers exactly/);
  assert.ok(
    s.undecided[1].reason.includes(`not “${C.up}” under either word cut`),
    s.undecided[1].reason
  );
  same(s.legacy, stored.declarations, 'the original rows are kept beside');
  const body = A.analysisRequest(READING, s, null, 'k');
  assert.ok(body.refused, 'no analysis starts while a choice awaits a decision');
  assert.match(body.refused, /^Nothing was sent\. 2 saved pronunciation choices/);
  assert.ok(body.refused.includes(`“--${C.right}”, “${C.up}”`), body.refused);
  // Once the reader removes them, the rest is sent, set-aside rows never.
  const after = A.analysisRequest(READING, { ...s, undecided: [] }, null, 'k');
  same(after.declaration_set.pronunciations, s.declarations.pronunciations);
});

test('a record marked with the current cut is left untouched', async () => {
  const stored = {
    declarations: { pronunciations: [row(OH, 2, C.up)] },
    token_cut: LT.SCHEME,
  };
  const s = A.savedInterpretation(stored);
  assert.equal(s.declarations, stored.declarations);
  assert.equal(s.changed, false);
  same(s.renumbered, []);
  const dev = memoryDevice({ [KEY]: stored });
  const loaded = await A.loadInterpretation(dev, KEY);
  assert.equal(dev.writes, 0);
  assert.equal(loaded.migrated, false);
  same(loaded.declarations.pronunciations[0].token, 2, 'token 2 is a v2 number here');
});

test('an unknown cut mark refuses, naming the accepted value', async () => {
  const stored = { declarations: { pronunciations: [row(PLAIN, 5, C.last)] }, token_cut: 'v9' };
  const s = A.savedInterpretation(stored);
  same(s.declarations.pronunciations, []);
  assert.equal(s.undecided.length, 1);
  assert.match(s.undecided[0].reason, /“v9”; this page accepts only “v2”/);
  assert.ok(A.analysisRequest(READING, s, null, 'k').refused);
  // Left exactly as stored until the reader acts, before and after a reload.
  const dev = memoryDevice({ [KEY]: stored });
  for (let i = 0; i < 2; i++) {
    const loaded = await A.loadInterpretation(dev, KEY);
    assert.equal(loaded.undecided.length, 1);
  }
  assert.equal(dev.writes, 0);
  same(dev.map.get(KEY), stored);
  // The reader removes the row: the record written is the current cut's,
  // and the removed row is gone from what is sent.
  const kept = { ...s, undecided: [] };
  await dev.set(KEY, A.interpretationRecord(kept));
  const again = await A.loadInterpretation(dev, KEY);
  assert.equal(again.changed, false);
  same(again.undecided, []);
});

test('the rebinding is written back once, marked, and survives a reload', async () => {
  const original = {
    declarations: {
      pronunciations: [row(LONE, 2, C.lone), row(SPLIT, 2, `--${C.right}`), row(PLAIN, 1, C.first)],
    },
  };
  const dev = memoryDevice({ [KEY]: original });
  const first = await A.loadInterpretation(dev, KEY);
  assert.equal(first.migrated, true);
  assert.equal(dev.writes, 1);
  const saved = dev.map.get(KEY);
  assert.equal(saved.token_cut, LT.SCHEME);
  same(saved.legacy_declarations, original.declarations);
  same(
    saved.declarations.pronunciations.map((r) => [r.word, r.token]),
    [
      [C.lone, 3],
      [C.first, 1],
    ]
  );
  // Reopened: not rebound a second time (token 3 stays 3), the notice and the
  // set-aside choice are still shown, and nothing is written.
  const second = await A.loadInterpretation(dev, KEY);
  assert.equal(second.migrated, false);
  assert.equal(dev.writes, 1);
  same(second.declarations, first.declarations);
  same(second.renumbered, first.renumbered);
  same(
    second.undecided.map((u) => u.row.word),
    [`--${C.right}`]
  );
  assert.ok(A.renumberedNotice(second.renumbered).includes(`“${C.lone}” token 2 → 3`));
  assert.ok(A.analysisRequest(READING, second, null, 'k').refused);
});

test('the Lyrics handoff carries the current cut’s rows only (route 3)', async () => {
  const dev = memoryDevice({
    'interpretation:unit:rev': {
      declarations: { pronunciations: [row(LONE, 2, C.lone), row(SPLIT, 2, `--${C.right}`)] },
    },
  });
  const lib = { device: { read: (k, f) => dev.get(k, f), write: (k, v) => dev.set(k, v) } };
  const handed = await A.declarations(READING, lib);
  same(
    handed.pronunciations.map((r) => [r.word, r.token]),
    [[C.lone, 3]]
  );
  assert.equal(dev.writes, 0, 'reading for a handoff never rewrites the device record');
});

// ── Picks from analysis evidence (F2-5, no marker) ────────────────────────
const LABELLED = { identity: { reader_scheme: 'v2' } };
const choiceOf = (line, token, word) => ({
  line,
  token,
  word,
  dictionary_readings: [{ phones: ['AA1'], syllables: 1, stress: [1] }],
  matching_line_ids: [],
});

test('a pick from unmarked evidence goes through the two-cut rule', () => {
  const [cuts] = harnessCuts([OH]);
  const oh = A.pickedChoice(choiceOf(OH, 2, C.up), LABELLED, ['OW1'], 'the singer');
  assert.equal(oh.row, undefined, 'the ambiguous word is not added');
  assert.ok(
    oh.refused.startsWith(`Not added: “${C.up}” token 2 names two different words`),
    oh.refused
  );
  assert.ok(oh.refused.includes(`${chars(cuts.v1[1][1])} under the earlier word cut`), oh.refused);
  assert.ok(oh.refused.includes(`${chars(cuts.v2[1][1])} under the current one`), oh.refused);
  const lone = A.pickedChoice(choiceOf(LONE, 2, C.lone), LABELLED, ['L', 'AO1'], 'me');
  same(lone.row, {
    line: LONE,
    token: 3,
    word: C.lone,
    phones: ['L', 'AO1'],
    basis: 'dictionary',
    source: 'me',
  });
  same(lone.moved, { from: 2, to: 3 });
  const plain = A.pickedChoice(choiceOf(PLAIN, 5, C.last), LABELLED, ['AH0'], 'me');
  assert.equal(plain.row.token, 5);
  assert.equal(plain.moved, null);
});

test('picks are disabled on evidence whose job records no word cut', () => {
  for (const job of [{ identity: {} }, { identity: { engine_commit: null } }, null]) {
    const got = A.pickedChoice(choiceOf(PLAIN, 5, C.last), job, ['AH0'], 'me');
    assert.equal(got.row, undefined);
    assert.match(got.refused, /labelled earlier word cut/);
    same(A.evidenceCut(job), { cut: null, label: 'earlier word cut', ok: false });
  }
  const other = A.pickedChoice(
    choiceOf(PLAIN, 5, C.last),
    { identity: { reader_scheme: 'v1' } },
    ['AH0'],
    'me'
  );
  assert.match(other.refused, /labelled word cut “v1”: this page reads only word cut “v2”/);
  assert.equal(A.evidenceCut(LABELLED).ok, true);
});
