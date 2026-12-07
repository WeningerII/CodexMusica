#!/usr/bin/env python3
"""Cross-linguistic regression tests for the quality layer.

Every test here encodes a failure that was found by running the code against a
tradition it was never designed for. Per the project's test discipline: every
fixed case becomes a permanent regression.

Every sung line here is DRAWN by seed from the song collection
(quality/corpus_lines.py) or CITED by file and line from the corpus; none is
typed. Each test has one tag; the seed (LYRIC_DRAW_SEED) is printed in every
message about drawn text so a failure can be replayed.

Run: python3 quality/test_crosslinguistic.py
"""

import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", ".."))

from quality.features import QualityFeatures  # noqa: E402
from quality import corpus_lines as CL  # noqa: E402

CORPUS = os.path.join(HERE, "..", "corpus")

FAILURES = []


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


# ---------------------------------------------------------------------------
# 1. Radif blindness
# ---------------------------------------------------------------------------

TAG_RADIF = "test_crosslinguistic/radif"


def _ghazals(qf):
    """-> (distinctive ghazal, obvious ghazal, seed, detail): four lines each,
    sharing ONE drawn radif and the same drawn bodies, whose qafiya are four
    words of one rhyme group (an end key by the pronouncing dictionary).

    A group is drawn, twelve of its words are drawn, and ranked by the
    lexicon's frequency list (data, not the predictability measure): the four
    commonest are the OBVIOUS qafiya, the four rarest the DISTINCTIVE ones.
    A group is taken only if every word is ranked and readable."""
    seed = CL.seed()
    where_body = CL.filter_from(words="4-9", letters=True)
    bodies = [b.split()[:-1] for b in CL.lines(4, TAG_RADIF, where_body)]
    for cand in CL.draw_words(40, TAG_RADIF):
        key = CL.end_key(cand["word"], "rhyme")
        if key is None:
            continue

        def in_group(x, key=key):
            return (x.isalpha() and CL.end_key(x, "rhyme") == key
                    and x in qf.lex.freq_rank and qf._pronounceable(x))
        try:
            group = [d["word"] for d in
                     CL.draw_words(12, TAG_RADIF, where=in_group)]
        except CL.PoolTooSmall:
            continue
        group.sort(key=lambda w: qf.lex.freq_rank[w])
        obvious, distinctive = group[:4], group[-4:]
        radif = CL.draw_words(
            1, TAG_RADIF,
            where=lambda x: x.isalpha() and len(x) > 2
            and CL.end_key(x, "rhyme") != key)[0]["word"]

        def build(qafiya):
            return [" ".join(bodies[i] + [qafiya[i], radif]) for i in range(4)]
        return (build(distinctive), build(obvious), seed,
                f"radif={radif!r} distinctive={distinctive} obvious={obvious}")
    raise CL.PoolTooSmall(f"{TAG_RADIF}: no rhyme group of twelve ranked words")


def test_radif():
    print("\n1. RADIF (Persian/Urdu/Turkish/Arabic ghazal structure)")
    qf = QualityFeatures()
    ghazal, ghazal_obvious, seed, drawn = _ghazals(qf)
    pairs = QualityFeatures.pairs_from_scheme("AAAA")
    radif = ghazal[0].split()[-1]
    q0, q1 = ghazal[0].split()[-2], ghazal[1].split()[-2]

    call, answer, k = QualityFeatures._strip_radif(ghazal[0], ghazal[1])
    check("radif is detected and stripped",
          k == 1 and call == q0 and answer == q1,
          f"seed={seed} stripped {k} word(s) -> call={call!r} "
          f"answer={answer!r}; {drawn}")

    vals = [v for _i, _j, v in qf._predictability(ghazal, pairs)]
    spread = (max(vals) - min(vals)) if vals else 0.0
    check("per-pair values are not all identical",
          len(vals) >= 2 and spread > 1e-9,
          f"seed={seed} n={len(vals)} spread={spread:.6f} "
          f"vals={[round(v, 4) for v in vals]}; {drawn}")

    a = qf.extract(ghazal, "AAAA")["rhyme_predictability_mean"]
    b = qf.extract(ghazal_obvious, "AAAA")["rhyme_predictability_mean"]
    check("obvious qafiya scores as more predictable than distinctive qafiya",
          math.isfinite(a) and math.isfinite(b) and b > a,
          f"seed={seed} distinctive={a:.4f}  obvious={b:.4f}; {drawn}")


# ---------------------------------------------------------------------------
# 2. Non-English input must not produce confident numbers
# ---------------------------------------------------------------------------

TAG_NON_ENGLISH = "test_crosslinguistic/non_english"
HAFEZ = "song/fas_hafez_ganjoor.txt"

# Persian letter -> Latin letters. A mechanical map of the cited script, so
# the "transliterated" couplet is the same cited verse in Latin letters.
# Marks and joiners with no entry are dropped; the zero-width non-joiner
# splits a word as a space does.
TRANSLIT = {
    "ا": "a", "آ": "aa", "ب": "b", "پ": "p", "ت": "t", "ث": "s", "ج": "j",
    "چ": "ch", "ح": "h", "خ": "kh", "د": "d", "ذ": "z", "ر": "r", "ز": "z",
    "ژ": "zh", "س": "s", "ش": "sh", "ص": "s", "ض": "z", "ط": "t", "ظ": "z",
    "ع": "a", "غ": "gh", "ف": "f", "ق": "q", "ک": "k", "ك": "k", "گ": "g",
    "ل": "l", "م": "m", "ن": "n", "و": "v", "ه": "h", "ة": "h", "ی": "i",
    "ي": "i", "ئ": "i", "ؤ": "u", "أ": "a", "إ": "a", " ": " ",
    "\u200c": " ",
}


def _translit(line):
    return " ".join("".join(TRANSLIT.get(c, "") for c in line).split())


def _cited_couplet():
    """-> (script couplet, transliterated couplet, citation): two consecutive
    hemistichs CITED by sung-line index from corpus/song/fas_hafez_ganjoor.txt
    (read at test time), the index drawn by seed among those whose
    transliterated last words the pronouncing dictionary does not read."""
    with open(os.path.join(CORPUS, HAFEZ), encoding="utf-8") as f:
        sung = CL.sung_lines(f.read())
    rng = random.Random(f"{CL.seed()}/{TAG_NON_ENGLISH}")
    while True:
        i = 2 * rng.randrange(len(sung) // 2)
        script = sung[i:i + 2]
        latin = [_translit(l) for l in script]
        if all(l and l.split()[-1] not in CL.cmudict() for l in latin):
            return script, latin, f"corpus/{HAFEZ} sung lines {i}-{i + 1}"


def test_non_english():
    print("\n2. NON-ENGLISH INPUT (must fail loudly, not quietly)")
    qf = QualityFeatures()
    script, latin, cite = _cited_couplet()
    for label, lines in (("Persian script", script),
                         ("transliterated", latin)):
        v = qf.extract(lines, "AA")["rhyme_predictability_mean"]
        check(f"{label}: returns NaN rather than a confident value",
              not math.isfinite(v), f"seed={CL.seed()} {cite} got {v!r}")


# ---------------------------------------------------------------------------
# 3. Monorhyme length confound
# ---------------------------------------------------------------------------

def test_monorhyme_length_confound():
    """Monorhyme draws WITHOUT replacement -- a rhyme word cannot be reused --
    so a longer monorhyme poem is forced deeper into the candidate field
    regardless of the writer's skill. Documents the size of the bias; it is a
    property of the form, not a bug to be fixed in code, and any monorhyme
    cell must regress predictability on line count before interpreting it."""
    print("\n3. MONORHYME LENGTH CONFOUND (documented, not fixed)")
    random.seed(1)
    F, TRIALS = 300, 4000

    def poem(n, skill=0.10):
        used, vals = set(), []
        for _ in range(n):
            while True:
                p = min(int(random.expovariate(1.0 / (skill * F))), F - 1)
                if p not in used:
                    used.add(p)
                    break
            vals.append(1 - p / F)
        return sum(vals) / len(vals)

    means = {n: sum(poem(n) for _ in range(TRIALS)) / TRIALS
             for n in (2, 10, 40)}
    for n, m in means.items():
        print(f"          {n:>2} couplets -> {m:.4f}")
    drift = means[2] - means[40]
    check("length confound is present and its size is recorded",
          drift > 0.005,
          f"same skill, 2 vs 40 couplets differ by {drift:.4f} "
          f"-- longer monorhyme poems look less predictable for free")


# ---------------------------------------------------------------------------
# 4. Ordinary English end rhyme must be unaffected by the radif fix
# ---------------------------------------------------------------------------

SONNETS = os.path.join(CORPUS, "sonnets.txt")
#: 1-based file line of the roman-numeral heading of Sonnet 73; its first
#: quatrain is the four lines from two lines below it (CITED, not typed).
SONNET_73_HEADING = 1260


def _sonnet_quatrain():
    with open(SONNETS, encoding="utf-8") as f:
        rows = f.read().splitlines()
    assert rows[SONNET_73_HEADING - 1].strip() == "LXXIII", \
        f"corpus/sonnets.txt line {SONNET_73_HEADING} is not the Sonnet 73 heading"
    first = SONNET_73_HEADING + 1                      # 1-based line number
    return [r.strip() for r in rows[first:first + 4]]


def test_english_unaffected():
    print("\n4. ENGLISH CONTROL (radif fix must be a no-op here)")
    qf = QualityFeatures()
    quatrain = _sonnet_quatrain()
    _, _, k = QualityFeatures._strip_radif(quatrain[0], quatrain[2])
    check("no radif detected in ordinary end rhyme", k == 0, f"k={k}")
    v = qf.extract(quatrain, "ABAB")["rhyme_predictability_mean"]
    check("still produces a finite value", math.isfinite(v), f"got {v:.4f}")


if __name__ == "__main__":
    test_radif()
    test_non_english()
    test_monorhyme_length_confound()
    test_english_unaffected()
    print(f"\n{'=' * 60}")
    if FAILURES:
        print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
        sys.exit(1)
    print("all cross-linguistic regressions pass")
