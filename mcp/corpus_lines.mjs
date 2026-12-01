// Sung lines drawn by seed from the real song collection, for the connector's
// tests (the owner's rule, 1 Dec 2026: no typed writing in tests).
//
// One implementation: this calls lyric-harness/quality/corpus_lines.py, so a
// JavaScript test and a Python test with the same seed and tag draw the same
// lines from the same random generator. The seed is LYRIC_DRAW_SEED, else the
// Python module's default; print `seed` from the result when a test fails.
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const SCRIPT = fileURLToPath(new URL('../lyric-harness/quality/corpus_lines.py', import.meta.url));

// -> { seed, tag, nonwords: [word], and either pool_files, pool_lines,
//    lines: [{ line, file }], or (with `pairs`: 'rhyme' | 'assonance') pairs: [[line, line]] }
export function drawLines({
  n,
  tag,
  seed,
  words,
  maxChars,
  letters = false,
  readable = false,
  pairs,
  nonwords = 0,
}) {
  const args = ['-B', SCRIPT, `--n=${n}`, `--tag=${tag}`, `--nonwords=${nonwords}`];
  if (seed !== undefined) args.push(`--seed=${seed}`);
  if (words !== undefined) args.push(`--words=${words}`);
  if (maxChars !== undefined) args.push(`--max-chars=${maxChars}`);
  if (letters) args.push('--letters');
  if (readable) args.push('--readable');
  if (pairs) args.push(`--pairs=${pairs}`);
  return JSON.parse(execFileSync('python3', args, { encoding: 'utf8' }));
}

// -> [line, ...]
export function sungLines(options) {
  return drawLines(options).lines.map((d) => d.line);
}
