// Test helper, not shipped: the song words the catalog song-form tests
// (test_catalog_form_creation.mjs, test_song_form_check.mjs,
// test_song_form_recovery.mjs) set in their drafts and lines, drawn by seed
// from the song collection (the owner's rule, 1 Dec 2026: no typed writing
// in tests). Number words, single letters, made-up nonwords and the function
// words a meter needs ("of", "the") stay typed in the tests: they carry no
// imagery.
//
// One draw of distinct words (mcp/corpus_lines.mjs, `wordList`), spread over
// the collection's files. Every pick below is the first drawn word, in draw
// order, that has the dictionary property its test needs, read off the staged
// dictionary (cmudict.dict) and, for the word-role forms, the staged tagger
// and WordNet the engine reads too. Nothing here asks the engine's judges.
//
// A candidate that has the sound or role a pick wants but is passed over for
// a named property of its own (it sounds the same as a word in use, it is a
// function word the meter demotes, it has more than one reading, it is a
// base verb that ends in -ing) is listed in `passedOver`, which the tests
// print; running out fails.
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { dictionaryReadings, drawLines } from './corpus_lines.mjs';

const HARNESS = fileURLToPath(new URL('../lyric-harness/', import.meta.url));

// The number words the tests use as fillers and as rhyme anchors.
export const NUMBER_WORDS = [
  'zero',
  'one',
  'two',
  'three',
  'four',
  'five',
  'six',
  'seven',
  'eight',
  'nine',
  'ten',
  'eleven',
  'twelve',
  'thirteen',
  'fourteen',
  'fifteen',
  'sixteen',
  'none',
];

// word -> [[phone, ...], ...], every reading the staged dictionary lists for
// each word asked, read by the one shared parser (corpus_lines.mjs, which cuts
// each row at its comment as the harness does); a word it lacks is left out.
function dictionary(words) {
  return new Map(
    [...dictionaryReadings(words)]
      .filter(([, readings]) => readings.length)
      .map(([word, readings]) => [word, readings.map((r) => r.split(' '))])
  );
}

// What the engine's own dictionary layer makes of each word: its function
// words (weak in every place, or before a phrase end, under both token
// numberings), which a meter reads unstressed, and each word's readings once
// the accent rules have added theirs (`derive_accent_readings`: dew also reads
// with the DEW vowel kept apart from blue, state with the vowel of "pane"). A
// word with more than one reading there can leave a rhyme or its identity
// undecided.
function engineReadings(words) {
  return JSON.parse(
    execFileSync(
      'python3',
      [
        '-B',
        '-c',
        'import sys, json; sys.path.insert(0, "."); import lyric_harness as lh; ' +
          'rows = json.load(sys.stdin); ' +
          'weak = set(lh.WEAK_ALWAYS) | set(lh.WEAK_NONFINAL) | ' +
          'set(lh.WEAK_ALWAYS_V2) | set(lh.WEAK_NONFINAL_V2); ' +
          'print(json.dumps({"weak": sorted(weak), "readings": ' +
          '{w: lh.derive_accent_readings(w, r)[0] for w, r in rows.items()}}))',
      ],
      { cwd: HARNESS, encoding: 'utf8', input: JSON.stringify(words), maxBuffer: 64 * 1024 * 1024 }
    )
  );
}

const isVowel = (p) => /\d$/.test(p);
const bare = (p) => p.replace(/\d$/, '');
const stressOf = (phones) => phones.filter(isVowel).map((p) => p.slice(-1));
// From the last stressed vowel on, its stress mark levelled: the rhyme.
function rimeOf(phones) {
  const at = phones.findLastIndex((p) => /[12]$/.test(p));
  if (at < 0) return null;
  return [bare(phones[at]), ...phones.slice(at + 1)].join(' ');
}
// The last syllable's vowel and what follows it, stress marks dropped.
function lastSyllable(phones) {
  const at = phones.findLastIndex(isVowel);
  return [bare(phones[at]), ...phones.slice(at + 1)].join(' ');
}
// The first vowel's sound, for a two-syllable word stressed on its first.
const firstVowel = (phones) => bare(phones.find(isVowel));
// The onset class the alliterative line compares: any vowel with any vowel,
// sk/sp/st only with themselves, else the first consonant.
function onsetClass(phones) {
  const onset = phones.slice(0, phones.findIndex(isVowel)).map((p) => p.toLowerCase());
  if (!onset.length) return 'vowel';
  const two = onset.slice(0, 2).join('');
  return ['sk', 'sp', 'st'].includes(two) ? two : onset[0];
}

// -> the drawn words and the picks the tests ask for, each pick a function
// that returns fresh words (never one already handed out).
export function formWords({ tag, n = 10000 }) {
  const drawn = drawLines({ n, tag: `${tag}/words`, wordList: true, letters: true });
  const dict = dictionary([...NUMBER_WORDS, ...drawn.words.map(({ word }) => word)]);
  const draw = `corpus draw seed ${drawn.seed}`;
  const passedOver = [];
  const used = new Set(NUMBER_WORDS);
  const heard = new Set(); // the phones of every word handed out
  for (const w of NUMBER_WORDS) for (const r of dict.get(w) ?? []) heard.add(r.join(' '));
  // A word the tests can set: letters only, three or more, in the dictionary.
  const listed = drawn.words
    .map(({ word }) => word)
    .filter((word) => /^[a-z]{3,}$/.test(word) && !used.has(word) && dict.has(word));
  const engine = engineReadings(Object.fromEntries(listed.map((w) => [w, dict.get(w)])));
  const weak = new Set(engine.weak);
  const pool = listed.map((word) => {
    const readings = engine.readings[word];
    return { word, readings, phones: readings[0], weak: weak.has(word) };
  });
  const take = (row) => {
    used.add(row.word);
    heard.add(row.phones.join(' '));
    return row.word;
  };
  const numberRimes = new Set(
    NUMBER_WORDS.flatMap((w) => (dict.get(w) ?? []).map(rimeOf)).filter(Boolean)
  );
  // One syllable, stressed, one reading, not a function word.
  const mono = (row) =>
    row.readings.length === 1 && stressOf(row.phones).join('') === '1' && !row.weak;

  // Why a word with the wanted sound cannot be set; null when it can.
  function unfit(row, shape) {
    if (used.has(row.word)) return null; // already handed out: not a candidate
    if (row.readings.length !== 1) return `${row.word} has ${row.readings.length} readings`;
    if (row.weak) return `${row.word} is a function word the meter demotes`;
    if (!shape(row)) return null;
    if (heard.has(row.phones.join(' '))) return `${row.word} sounds the same as a word in use`;
    return '';
  }
  function first(k, want, shape, why) {
    const out = [];
    for (const row of pool) {
      if (out.length === k) break;
      if (used.has(row.word) || !want(row)) continue;
      const reason = unfit(row, shape);
      if (reason === null) continue;
      if (reason) {
        passedOver.push(`${why}: ${reason}`);
        continue;
      }
      out.push(take(row));
    }
    assert.equal(out.length, k, `${draw}: only ${out.length} of ${k} drawn words ${why}`);
    return out;
  }
  const monoShape = (row) => stressOf(row.phones).join('') === '1';
  // false for a candidate whose sound is already in use: it is passed over,
  // and printed once.
  const fresh = (row, why) => {
    if (!heard.has(row.phones.join(' '))) return true;
    const note = `${why}: ${row.word} sounds the same as a word in use`;
    if (!passedOver.includes(note)) passedOver.push(note);
    return false;
  };
  let lexical = null;

  return {
    seed: drawn.seed,
    draw,
    passedOver,
    // k one-syllable words that rhyme with the number word `anchor`.
    rhymesWith(anchor, k) {
      const rimes = new Set(dict.get(anchor).map(rimeOf));
      assert.equal(rimes.size, 1, `${anchor} rhymes one way`);
      const [rime] = rimes;
      return first(
        k,
        (row) => row.readings.some((r) => rimeOf(r) === rime && stressOf(r).length === 1),
        (row) => monoShape(row) && rimeOf(row.phones) === rime,
        `rhyming with ${anchor}`
      );
    },
    // Two stressed one-syllable words with one vowel and no closing consonant
    // in common: they share only their vowel (assonance, not rhyme).
    assonant() {
      const close = (row) => row.phones.slice(row.phones.findIndex(isVowel) + 1);
      for (const row of pool) {
        if (used.has(row.word) || !mono(row) || !close(row).length) continue;
        if (!fresh(row, 'assonance')) continue;
        const vowel = bare(row.phones.find(isVowel));
        const partner = pool.find(
          (p) =>
            p !== row &&
            !used.has(p.word) &&
            mono(p) &&
            bare(p.phones.find(isVowel)) === vowel &&
            close(p).length &&
            !close(p).some((c) => close(row).includes(c)) &&
            fresh(p, 'assonance')
        );
        if (partner) return [take(row), take(partner)];
      }
      assert.fail(`${draw}: no drawn pair shares only its vowel`);
    },
    // k one-syllable words that rhyme with each other and with no number word
    // or word in `avoid`.
    family(k, avoid = []) {
      const banned = new Set([...numberRimes, ...avoid.flatMap((w) => dict.get(w).map(rimeOf))]);
      const groups = new Map();
      const why = `a family of ${k}`;
      for (const row of pool) {
        if (used.has(row.word) || !mono(row)) continue;
        const rime = rimeOf(row.phones);
        if (banned.has(rime)) continue;
        if (!groups.has(rime)) groups.set(rime, []);
        const group = groups.get(rime);
        const sound = row.phones.join(' ');
        if (heard.has(sound)) {
          passedOver.push(`${why}: ${row.word} sounds the same as a word in use`);
          continue;
        }
        const twin = group.find((g) => g.phones.join(' ') === sound);
        if (twin) {
          passedOver.push(`${why}: ${row.word} sounds the same as ${twin.word}, already in it`);
          continue;
        }
        group.push(row);
        if (group.length === k) return group.map(take);
      }
      assert.fail(`${draw}: no ${k} drawn words share a rhyme`);
    },
    // k stressed one-syllable words that rhyme with none of `avoid`, nor
    // with each other.
    plain(k, avoid = []) {
      const banned = new Set(avoid.flatMap((w) => dict.get(w).map(rimeOf)));
      const out = [];
      for (const row of pool) {
        if (out.length === k) break;
        if (used.has(row.word) || !mono(row)) continue;
        const rime = rimeOf(row.phones);
        if (banned.has(rime)) continue;
        if (heard.has(row.phones.join(' '))) {
          passedOver.push(`plain words: ${row.word} sounds the same as a word in use`);
          continue;
        }
        banned.add(rime);
        out.push(take(row));
      }
      assert.equal(out.length, k, `${draw}: only ${out.length} of ${k} plain words`);
      return out;
    },
    // k two-syllable words stressed on the second syllable only.
    iambs(k) {
      return first(
        k,
        (row) => row.readings.every((r) => stressOf(r).join('') === '01'),
        (row) => stressOf(row.phones).join('') === '01',
        'stressed second of two syllables'
      );
    },
    // k two-syllable words stressed on the first, whose unstressed last
    // syllables agree (vowel and what follows) while their stressed vowels
    // all differ: a syllabic rhyme and no other.
    syllabic(k) {
      const groups = new Map();
      for (const row of pool) {
        if (used.has(row.word) || row.readings.length !== 1 || row.weak) continue;
        if (stressOf(row.phones).join('') !== '10') continue;
        if (!fresh(row, `a syllabic rhyme of ${k}`)) continue;
        const key = lastSyllable(row.phones);
        if (!groups.has(key)) groups.set(key, []);
        const group = groups.get(key);
        if (group.some((g) => firstVowel(g.phones) === firstVowel(row.phones))) continue;
        group.push(row);
        if (group.length === k) return group.map(take);
      }
      assert.fail(`${draw}: no ${k} drawn trochees share only their last syllable`);
    },
    // A two-syllable word stressed on the first whose last syllable's vowel
    // differs from `word`'s, and whose stressed vowel differs too.
    unlikeTrochee(word) {
      const [phones] = dict.get(word);
      const last = bare(phones.findLast(isVowel));
      const lead = firstVowel(phones);
      const [out] = first(
        1,
        (row) => row.readings.some((r) => stressOf(r).join('') === '10'),
        (row) =>
          stressOf(row.phones).join('') === '10' &&
          bare(row.phones.findLast(isVowel)) !== last &&
          firstVowel(row.phones) !== lead,
        `unlike ${word} in both vowels`
      );
      return out;
    },
    // [stressed one-syllable word, two-syllable word stressed on the first
    // whose unstressed last syllable has the first's vowel and close]: a
    // light rhyme. Not on an r-coloured vowel, which the engine hears as
    // consonance where it ends a rhyme (the third batch's tower/power).
    light() {
      for (const row of pool) {
        if (used.has(row.word) || !mono(row) || numberRimes.has(rimeOf(row.phones))) continue;
        if (bare(row.phones.find(isVowel)) === 'ER') continue;
        if (!fresh(row, 'a light rhyme')) continue;
        const key = lastSyllable(row.phones);
        const partner = pool.find(
          (p) =>
            !used.has(p.word) &&
            p.readings.length === 1 &&
            !p.weak &&
            stressOf(p.phones).join('') === '10' &&
            lastSyllable(p.phones) === key &&
            firstVowel(p.phones) !== bare(row.phones.find(isVowel)) &&
            fresh(p, 'a light rhyme')
        );
        if (partner) return [take(row), take(partner)];
      }
      assert.fail(`${draw}: no drawn light rhyme`);
    },
    // A line of two lifts, a caesura mark and two lifts, whose third lift
    // alliterates with its first and whose fourth alliterates with neither
    // first-half lift: [first half, second half] as word pairs. With `onset`,
    // the first lift is in that onset class; for 'vowel' the third lift then
    // begins on a different vowel, since any vowel alliterates with any vowel.
    alliterative({ onset } = {}) {
      const why = 'an alliterative line';
      const lifts = pool.filter((row) => !used.has(row.word) && mono(row));
      const cls = (row) => onsetClass(row.phones);
      const lift = (want) => {
        const row = lifts.find((r) => !used.has(r.word) && want(r) && fresh(r, why));
        assert.ok(row, `${draw}: too few drawn lifts for an alliterative line`);
        take(row);
        return row;
      };
      const a1 = lift((r) => !onset || cls(r) === onset);
      const a2 = lift((r) => cls(r) !== cls(a1));
      const left = new Set([cls(a1), cls(a2)]);
      const b1 = lift(
        (r) =>
          cls(r) === cls(a1) &&
          (onset !== 'vowel' || firstVowel(r.phones) !== firstVowel(a1.phones))
      );
      const b2 = lift((r) => cls(r) !== cls(b1) && !left.has(cls(r)));
      return [
        [a1.word, a2.word],
        [b1.word, b2.word],
      ];
    },
    // A second half for `first` (a word pair from `alliterative`) whose first
    // lift alliterates with neither first-half lift.
    breaking(first) {
      const left = new Set(first.map((w) => onsetClass(dict.get(w)[0])));
      const lifts = pool.filter((row) => !used.has(row.word) && mono(row));
      const why = 'a broken half';
      const c1 = lifts.find((r) => !left.has(onsetClass(r.phones)) && fresh(r, why));
      const c2 = lifts.find(
        (r) => r !== c1 && onsetClass(r.phones) !== onsetClass(c1.phones) && fresh(r, why)
      );
      assert.ok(c1 && c2, `${draw}: too few drawn lifts for a broken half`);
      return [take(c1), take(c2)];
    },
    // One lift (a stressed one-syllable word with one reading that is not a
    // function word): in the onset class `onset`, or in the class of the word
    // `like`, and in the class of no word in `apart`.
    lift({ onset, like, apart = [] } = {}) {
      const classOf = (word) => onsetClass(dict.get(word)[0]);
      const want = onset ?? (like ? classOf(like) : null);
      const away = new Set(apart.map(classOf));
      const why = want ? `a lift in the onset class ${want}` : 'a lift';
      const row = pool.find(
        (r) =>
          !used.has(r.word) &&
          mono(r) &&
          (want === null || onsetClass(r.phones) === want) &&
          !away.has(onsetClass(r.phones)) &&
          fresh(r, why)
      );
      assert.ok(row, `${draw}: no drawn word is ${why}`);
      return take(row);
    },
    lexical() {
      lexical ??= lexicalWords(
        pool.filter((r) => !used.has(r.word)).map((r) => r.word),
        draw,
        passedOver
      );
      return lexical;
    },
  };
}

// The word-role picks, read with the staged tagger and WordNet: nouns that
// share a WordNet noun sense, two other nouns that WordNet holds as antonyms,
// two adjectives and three -ing forms of verbs (not base verbs that end in
// -ing) that the tagger reads as such on one line, and
// determiner-adjective-noun phrases. Each is the first in draw order.
const LEXICAL = String.raw`
import sys, json
sys.path.insert(0, ".")
from quality.features import nltk_data_dir
where = nltk_data_dir()
import nltk
while where in nltk.data.path:
    nltk.data.path.remove(where)
nltk.data.path.insert(0, where)
from nltk.corpus import wordnet as wn
words = json.load(sys.stdin)
pool = set(words)
notes = []
def tags(ws):
    return [t for _, t in nltk.pos_tag(ws)]
def is_noun(w):
    return tags([w])[0].startswith("NN") and bool(wn.synsets(w, pos="n"))
def is_adj(w):
    return bool(wn.synsets(w, pos="a")) and tags([w])[0].startswith("JJ")
def reads_ing(w):
    return w.endswith("ing") and bool(wn.synsets(w, pos="v")) and tags([w])[0] == "VBG"
# A base verb that merely ends in -ing (sing, bring) is not an -ing form:
# WordNet lists it as a verb under its own spelling.
def is_base_verb(w):
    return bool(wn.lemmas(w, pos="v"))
nouns = [w for w in words if is_noun(w)]
adjs = [w for w in words if is_adj(w)]
ing_read = [w for w in words if reads_ing(w)]
ings = [w for w in ing_read if not is_base_verb(w)]
def synonym():
    for i, w in enumerate(nouns):
        mine = {l.synset() for l in wn.lemmas(w, pos="n")}
        for x in nouns:
            if x != w and mine & {l.synset() for l in wn.lemmas(x, pos="n")}:
                notes.append(f"{i} drawn nouns passed over before one with a drawn synonym")
                return [w, x]
def antonym(avoid):
    for i, w in enumerate(n for n in nouns if n not in avoid):
        for lemma in wn.lemmas(w, pos="n"):
            for ant in lemma.antonyms():
                x = ant.name()
                if (x in pool and x != w and x not in avoid and is_noun(x)
                        and not set(wn.synsets(w, pos="n")) & set(wn.synsets(x, pos="n"))):
                    notes.append(f"{i} drawn nouns passed over before one with a drawn antonym")
                    return [w, x]
def run(cands, k, ok, what, avoid=()):
    cands = [c for c in cands if c not in avoid]
    for i in range(len(cands) - k + 1):
        group = cands[i:i + k]
        if len(set(group)) == k and ok(tags(group)):
            if i:
                notes.append(f"{what}: {i} drawn runs passed over, the tagger read them otherwise")
            return group
def phrase(n_adj, avoid):
    tried = 0
    for noun in nouns:
        if noun in avoid:
            continue
        for i in range(0, max(1, len(adjs) - n_adj + 1)):
            group = [a for a in adjs[i:i + n_adj] if a not in avoid]
            if len(group) != n_adj:
                continue
            row = ["the", *group, noun]
            t = tags(row)
            if (t[0] == "DT" and all(x.startswith("JJ") for x in t[1:-1])
                    and t[-1].startswith("NN")):
                if tried:
                    notes.append(f"phrase with {n_adj} adjectives: {tried} drawn phrases "
                                 "passed over, the tagger read them otherwise")
                return row
            tried += 1
            if i > 20:
                break
used = set()
out = {"synonym": synonym()}
used.update(out["synonym"] or ())
out["antonym"] = antonym(used)
used.update(out["antonym"] or ())
out["adjectives"] = run(adjs, 2, lambda t: all(x.startswith("JJ") for x in t), "adjectives", used)
used.update(out["adjectives"] or ())
out["ing"] = run(ings, 3, lambda t: all(x == "VBG" for x in t), "-ing verbs", used)
used.update(out["ing"] or ())
if out["ing"]:
    last = ing_read.index(out["ing"][-1])
    base = [w for w in ing_read[:last] if is_base_verb(w)]
    if base:
        notes.append("-ing verbs: " + ", ".join(base) + " passed over, base verbs that end in -ing")
out["phrases"] = []
for n_adj in (0, 0, 1, 2, 1):
    row = phrase(n_adj, used)
    out["phrases"].append(row)
    used.update(row[1:] if row else ())
out["notes"] = notes
print(json.dumps(out))
`;

function lexicalWords(words, draw, passedOver) {
  const out = JSON.parse(
    execFileSync('python3', ['-B', '-c', LEXICAL], {
      cwd: HARNESS,
      encoding: 'utf8',
      input: JSON.stringify(words),
      maxBuffer: 64 * 1024 * 1024,
    })
  );
  for (const key of ['synonym', 'antonym', 'adjectives', 'ing'])
    assert.ok(out[key], `${draw}: no drawn ${key} words`);
  assert.ok(out.phrases.every(Boolean), `${draw}: too few drawn determiner-adjective-noun phrases`);
  passedOver.push(...out.notes);
  return out;
}
