// Sung lines drawn by seed from the real song collection, for the connector's
// tests (the owner's rule, 1 Dec 2026: no typed writing in tests).
//
// One implementation: this calls lyric-harness/quality/corpus_lines.py, so a
// JavaScript test and a Python test with the same seed and tag draw the same
// lines from the same random generator. The seed is LYRIC_DRAW_SEED, else the
// Python module's default; print `seed` from the result when a test fails.
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

// A draw's JSON can outgrow execFileSync's default 1 MiB buffer at large n.
const MAX_BUFFER = 64 * 1024 * 1024;
const HARNESS = fileURLToPath(new URL('../lyric-harness/', import.meta.url));
// The song collection is lyric-harness/corpus/song unless LYRIC_DRAW_SONGS names
// another directory. The production image ships no corpus (release_assets.py
// refuses one in the runtime tree), so scripts/check_lyrics_image.mjs mounts the
// checkout's songs read-only outside that tree and names them here. The module
// runs as its own main, with only its song directory moved, so the shipped
// Python is unchanged; the harness takes the place `-c` gives the working
// directory on the import path.
const RUN = [
  'import os, sys',
  'sys.path[0] = sys.argv[1]',
  'from quality import corpus_lines as CL',
  'CL.SONG_DIR = os.environ.get("LYRIC_DRAW_SONGS") or CL.SONG_DIR',
  'sys.exit(CL.main(sys.argv[2:]))',
].join('\n');
const python = (args, input) =>
  execFileSync('python3', ['-B', '-c', RUN, HARNESS, ...args], {
    encoding: 'utf8',
    maxBuffer: MAX_BUFFER,
    ...(input === undefined ? {} : { input }),
  });

// -> { seed, tag, nonwords: [word], and one of:
//    pool_files, pool_lines, lines: [{ line, file, last_word, last_phones }]  (the default)
//    pairs: [[line, line]]                           (`pairs`: 'rhyme' | 'assonance')
//    words: [{ word, file }]                         (`wordList`: true)
//    word_pairs: [[word, word]]   (`wordPairs`: 'rhyme' | 'assonance' | 'none' | 'alliteration') }
// `words` and `syllables` are 'MIN-MAX' spans (a word count, a syllable count).
// `plain` keeps lines with no dash or double quote, for a line sent to a real grade;
// `keyed` keeps lines whose last word has an end key, so a grade can hold the line to
// a rhyme without refusing it.
// `spread` draws a pair's partner word evenly among the words that qualify, so a
// common pairing (which the engine's MODAL_RHYME ban refuses) is not favoured;
// `unlikeSpelling` keeps partners whose last words are spelled differently from the
// rime on (two words spelled alike from the vowel on are the pair the HOMEOTELEUTON
// ban refuses);
// `likeSpelling` keeps only one-syllable rhyme partners that share it, the pair
// that ban refuses. An 'alliteration' word pair begins on one consonant sound and
// shares neither rhyme, stressed vowel nor last consonant sound.
function argsOf({
  n,
  tag,
  seed,
  words,
  syllables,
  maxChars,
  letters = false,
  plain = false,
  readable = false,
  keyed = false,
  pairs,
  wordList = false,
  wordPairs,
  spread = false,
  unlikeSpelling = false,
  likeSpelling = false,
  nonwords = 0,
}) {
  const args = [`--n=${n}`, `--tag=${tag}`, `--nonwords=${nonwords}`];
  if (seed !== undefined) args.push(`--seed=${seed}`);
  if (words !== undefined) args.push(`--words=${words}`);
  if (syllables !== undefined) args.push(`--syllables=${syllables}`);
  if (maxChars !== undefined) args.push(`--max-chars=${maxChars}`);
  if (letters) args.push('--letters');
  if (plain) args.push('--plain');
  if (readable) args.push('--readable');
  if (keyed) args.push('--keyed');
  if (pairs) args.push(`--pairs=${pairs}`);
  if (wordList) args.push('--word-list');
  if (wordPairs) args.push(`--word-pairs=${wordPairs}`);
  if (spread) args.push('--spread');
  if (unlikeSpelling) args.push('--unlike-spelling');
  if (likeSpelling) args.push('--like-spelling');
  return args;
}

export function drawLines(options) {
  return JSON.parse(python(argsOf(options)));
}

// Several draws in one Python start, so the collection and the dictionary load
// once: `{ name: options, ... }` -> `{ name: result, ... }`, each result the
// same object `drawLines(options)` returns (every draw keeps its own seed and tag).
export function drawBatch(specs) {
  const names = Object.keys(specs);
  const results = JSON.parse(
    python(['--batch'], JSON.stringify(names.map((k) => argsOf(specs[k]))))
  );
  return Object.fromEntries(names.map((k, i) => [k, results[i]]));
}

// Every dictionary reading of each word, from the staged dictionary
// (lyric-harness/cmudict.dict): word -> [phones, ...], each a space-joined
// string as `last_phones` is; a word the dictionary lacks maps to []. A drawn
// line's `last_phones` is its last word's first reading only, and a check holds
// under any one whole reading, so a filter that keeps two ends apart compares
// every reading of each.
export function dictionaryReadings(words) {
  const want = new Set(words.map((w) => w.toLowerCase()));
  const out = new Map([...want].map((w) => [w, []]));
  const text = readFileSync(path.join(HARNESS, 'cmudict.dict'), 'utf8');
  for (const row of text.split('\n')) {
    // A row may end in a comment (`# name, irish`); the harness's own loader
    // cuts it off first (lyric_harness.py), and so does this.
    const [head, ...phones] = row.split('#')[0].trim().split(/\s+/);
    const word = head?.replace(/\(\d+\)$/, '');
    if (want.has(word) && phones.length) out.get(word).push(phones.join(' '));
  }
  return out;
}

// True when some reading of `a` and some reading of `b` give the same `key`
// (`readings` from dictionaryReadings; a word with none is read by `fallback`).
export function anyReadingShares(readings, a, b, key, fallback = {}) {
  const of = (w) => {
    const r = readings.get(w.toLowerCase()) || [];
    return r.length ? r : fallback[w] ? [fallback[w]] : [];
  };
  const keys = new Set(of(a).map(key));
  return of(b).some((p) => keys.has(key(p)));
}

// A drawn line with its first two words joined by a double hyphen, the second
// lower-cased: "A--b" and then the line from the end of its second word on.
// The second word is looked for after the first, never inside it (a line whose
// second word also occurs in its first would otherwise be cut there, keep a
// piece of the first word and say the second twice), and the joined line is
// asserted to hold the drawn line's words and nothing else.
// -> { joined, joinWords: [first, second] }
const WORD = /[A-Za-z]+(?:'[A-Za-z]+)*/g;
export function joinFirstWords(line) {
  const words = line.match(WORD);
  const firstAt = line.indexOf(words[0]);
  const secondAt = line.indexOf(words[1], firstAt + words[0].length);
  const joinWords = [words[0], words[1].toLowerCase()];
  const joined = `${joinWords[0]}--${joinWords[1]} ${line.slice(secondAt + words[1].length).trim()}`;
  const kept = joined.match(WORD);
  const expected = [...joinWords, ...words.slice(2)];
  if (kept.length !== expected.length || kept.some((word, i) => word !== expected[i])) {
    throw new Error(
      `joining the first two words of ${JSON.stringify(line)} gave ${JSON.stringify(joined)}`
    );
  }
  return { joined, joinWords };
}

// -> [line, ...]
export function sungLines(options) {
  return drawLines(options).lines.map((d) => d.line);
}
