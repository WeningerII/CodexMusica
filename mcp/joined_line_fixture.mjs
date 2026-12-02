// Test helper, not shipped: two sung lines for the token-numbering tests
// (test_pronunciation_native.mjs, test_pronunciation_choices.mjs), drawn by
// seed from the song collection (the owner's rule, 1 Dec 2026: no typed
// writing in tests).
//
// `joined` is a drawn line whose first two words are joined by a double
// hyphen, which numbering v1 counts as one token and v2 as two, so its last
// word is token n under v1 and n + 1 under v2. `plain` is another drawn line,
// with no dash, whose last word does not rhyme with the joined line's: a
// group tying the two ends is unmet. `other` is a third drawn line. The
// heteronym is a drawn word the dictionary reads with two stressed vowels.
//
// A candidate is passed over when the joined line's tokens are not one more
// under v2 than under v1 with its last word last, or when the two last words
// rhyme (share their phones from the last stressed vowel on). Each pass-over
// is returned for printing; running out fails.
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import {
  anyReadingShares,
  dictionaryReadings,
  drawBatch,
  joinFirstWords,
} from './corpus_lines.mjs';

const WORD = /[A-Za-z]+(?:'[A-Za-z]+)*/g;
const HARNESS = fileURLToPath(new URL('../lyric-harness/', import.meta.url));
// The line's sung tokens under each numbering, as the engine cuts them.
const tokensOf = (line) =>
  JSON.parse(
    execFileSync(
      'python3',
      [
        '-B',
        '-c',
        'import sys, json; sys.path.insert(0, "."); from lyric_harness import line_tokens; ' +
          'print(json.dumps([line_tokens(sys.argv[1], scheme=s) for s in ("v1", "v2")]))',
        line,
      ],
      { cwd: HARNESS, encoding: 'utf8' }
    )
  );
const rimeOf = (phones) => {
  const at = phones.findLastIndex((ph) => /[12]$/.test(ph));
  return phones.slice(Math.max(at, 0)).join(' ').replace(/[12]/g, '1');
};
// Each word's distinct stressed-vowel sequences, from the staged dictionary.
function stressedReadings(words) {
  const want = new Set(words);
  const out = new Map();
  const text = readFileSync(new URL('../lyric-harness/cmudict.dict', import.meta.url), 'utf8');
  for (const row of text.split('\n')) {
    const [head, ...phones] = row.split(' ');
    const word = head?.replace(/\(\d+\)$/, '');
    if (!want.has(word)) continue;
    if (!out.has(word)) out.set(word, new Set());
    const stressed = phones.filter((ph) => /[12]$/.test(ph)).join(' ');
    out.get(word).add(stressed || null);
  }
  return out;
}

// -> { joined, plain, other, joinWords: [first, second], end: { word, v1, v2,
// phones }, plainEnd: { word, tokens, phones }, heteronym, nonword, draw,
// passedOver }
export function joinedLines({ tag }) {
  const DRAWN = drawBatch({
    lines: {
      n: 24,
      tag: `${tag}/lines`,
      words: '4-7',
      plain: true,
      readable: true,
      keyed: true,
    },
    words: { n: 600, tag: `${tag}/words`, wordList: true, letters: true, nonwords: 1 },
  });
  const draw = `corpus draw seed ${DRAWN.lines.seed}`;
  const passedOver = [];
  const drawn = DRAWN.lines.lines;
  // Every reading of each drawn end word: two ends are kept apart under all of them.
  const READ = dictionaryReadings(drawn.map((d) => d.last_word));
  let chosen = null;
  for (let i = 0; i + 2 < drawn.length && !chosen; i += 3) {
    const [first, second, third] = drawn.slice(i, i + 3);
    const words = first.line.match(WORD);
    const { joined, joinWords } = joinFirstWords(first.line);
    const [v1, v2] = tokensOf(joined);
    const endWord = words.at(-1).toLowerCase();
    if (v2.length !== v1.length + 1 || v1.at(-1).toLowerCase() !== endWord) {
      passedOver.push(`${i}: the joined line's tokens are ${JSON.stringify(v1)} under v1`);
      continue;
    }
    const endPhones = first.last_phones.split(' ');
    const plainPhones = second.last_phones.split(' ');
    if (
      anyReadingShares(READ, first.last_word, second.last_word, (p) => rimeOf(p.split(' ')), {
        [first.last_word]: first.last_phones,
        [second.last_word]: second.last_phones,
      })
    ) {
      passedOver.push(`${i}: ${first.last_word} rhymes with ${second.last_word}`);
      continue;
    }
    const [p1] = tokensOf(second.line);
    chosen = {
      joined,
      plain: second.line,
      other: third.line,
      joinWords,
      end: { word: v1.at(-1), v1: v1.length, v2: v2.length, phones: endPhones },
      plainEnd: { word: p1.at(-1), tokens: p1.length, phones: plainPhones },
    };
  }
  assert.ok(chosen, `${draw}: no drawn line qualified; passed over [${passedOver.join('; ')}]`);
  const candidates = DRAWN.words.words.map((d) => d.word).filter((w) => /^[a-z]+$/.test(w));
  const readings = stressedReadings(candidates);
  // Every reading stressed, and the stressed vowels not the same in all.
  const heteronym = candidates.find((w) => {
    const r = readings.get(w);
    return r && r.size > 1 && !r.has(null);
  });
  assert.ok(heteronym, `${draw}: no drawn word has two stressed readings`);
  passedOver.push(`${candidates.indexOf(heteronym)} drawn words without two stressed readings`);
  return { ...chosen, heteronym, nonword: DRAWN.words.nonwords[0], draw, passedOver };
}

// A reading unlike `phones`: its last stressed vowel changed to another.
export const otherPhones = (phones) => {
  const at = phones.findLastIndex((ph) => /[12]$/.test(ph));
  const vowel = phones[at].slice(0, -1) === 'AH' ? 'IY' : 'AH';
  return phones.map((ph, i) => (i === at ? `${vowel}${ph.slice(-1)}` : ph));
};
