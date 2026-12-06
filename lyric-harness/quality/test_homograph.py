#!/usr/bin/env python3
"""DEFECT P11's PRODUCTION HALF — a Syllable may hold a set of readings.

    python3 quality/test_homograph.py

WHAT WAS OPEN AND WHY IT WAS OPEN IN TWO PLACES

`quality/relations.py` closed P11 on 2026-08-11 for the layer that COMPARES: a
channel may hold a `frozenset` of readings, and `Agree`/`Differ` return True
where every reading agrees, False where none can, and **None where some do and
some do not**. Its own comment names the half it could not reach:

    WHAT REMAINS OPEN IS NOT HERE.  `quality.phonology.Syllable.nucleus` is a
    `str`, so no shipped phonology can PRODUCE a two-reading syllable.

So the uncertainty had to be INJECTED by a caller, and the caller that mattered
never did. CMUdict lists one reading of a homograph before the other,
`test_relations.py`'s `EnglishFixture` takes `prons[0]`, and the shipped
fixture therefore reported

    <homograph> / <word rhyming with its FIRST reading>
        ->   PERFECT RHYME, verdict True

which is right for the reading it took, wrong for the other, and silent about
which one it read. `quality/phonology/__init__.py` now lets a `Syllable` carry either a
single reading or a `Readings` set, and this file is the pin.

THE THREE THINGS THIS FILE HAS TO SHOW, IN THIS ORDER

  1. DOCTRINE 25 FIRST, because it is the registered tripwire: two ABSENT codas
     AGREE and carry no evidence, an open-syllable pair is a perfect rhyme, and a
     quarter of the sonnets' mandated pairs have two empty codas. A set-algebra
     rewrite that lost this would delete them all while the case that motivated
     the change still looked fixed.
  2. NINE MODULES, UNMOVED. `cym fin fas ltc msa non san som eng` all construct
     `Syllable`. Every one of them is byte-identical after the change, over
     2,489 real word-syllabifications from this repo's own corpora, and the
     sonnet battery ~~still prints~~ printed 1064 / 1014 / 50 / 81 when this
     landed. (RE-DATED 2026-09-26: that was the oracle of its day, not a
     claim about it now; the pin is `quality/battery_pin.py`, mandated 1064 /
     judged 936 / refused 128 / violations 9 on that date, 1007 / 57 / 15
     after the any-reading rule of 2026-10-01 and 1012 / 52 / 40 since the
     bound-word rule of 2026-10-02, moved by later changes that
     argue themselves in `battery.py`.)
  3. THE TWO MODULES THAT GENUINELY HAVE HOMOGRAPHS, and what each now returns
     — with the honest answer about whether that is an IMPROVEMENT or merely a
     REFUSAL, which is a different verdict for the two of them.

DOCTRINE 79 IS THE REPORTING RULE AND IT IS OBEYED HERE
Read / refused / undecided are THREE counts, never two, and `refused` splits
further (doctrine 88) into "the phonology could not read the word" and "it read
several readings and could not align them".
"""

import functools
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))

import lyric_harness as lh                                       # noqa: E402
from quality import corpus_lines as CL                           # noqa: E402
import quality.relations as R                                    # noqa: E402
from quality.phonology import (CERTAIN, MERGED, UNALIGNABLE,     # noqa: E402
                               UNREADABLE, Phonology, Readings,
                               Syllable, declared, get,
                               is_uncertain, merge_readings,
                               reading_census, readings_of, sole)
from quality.phonology import eng, ltc                            # noqa: E402

FAILURES = []
LEX = lh.Lexicon()


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


# ---------------------------------------------------------------------------
# THE TEXT THIS FILE READS IS DRAWN OR CITED, NEVER TYPED (owner's rule,
# 1 Dec 2026). Sung English lines, end words and rhyme pairs are drawn by seed
# from the song collection through `quality/corpus_lines.py` (one tag per test;
# `LYRIC_DRAW_SEED` replays a run, and every message about drawn text prints the
# seed). The other languages' words are read out of their own corpus files
# under `corpus/song/` and cited by file and line. Somali has no corpus file,
# so its words are generated fuzz.
# ---------------------------------------------------------------------------

def _end_word(line):
    ws = CL.words_of(line)
    return ws[-1] if ws else ""


@functools.lru_cache(maxsize=1)
def _cmu_all():
    """-> {word: [phones, ...]}: EVERY reading `cmudict.dict` lists, in file
    order. `CL.cmudict()` keeps only the first, and the engine's `LEX` is the
    thing under test, so the homograph domain is read from the file itself."""
    out = {}
    with open(os.path.join(HERE, "..", "cmudict.dict"), encoding="utf-8") as f:
        for raw in f:
            parts = raw.split("#")[0].split()
            if len(parts) < 2 or raw.startswith(";;;"):
                continue
            out.setdefault(re.sub(r"\(\d+\)$", "", parts[0]).lower(),
                           []).append(tuple(parts[1:]))
    return out


def _parts(phones):
    """-> (onset, nucleus, coda) of a ONE-syllable reading whose vowel carries
    primary stress, else None. Read off the phones, not off the engine."""
    v = [i for i, p in enumerate(phones) if p[-1].isdigit()]
    if len(v) != 1 or phones[v[0]][-1] != "1":
        return None
    return phones[:v[0]], phones[v[0]][:-1], phones[v[0] + 1:]


@functools.lru_cache(maxsize=1)
def _homograph_words():
    """-> the words CMUdict lists with exactly two one-syllable readings,
    both primary-stressed, that differ in the NUCLEUS alone (same onset, same
    coda): a verb/noun homograph's shape. A reading difference of
    this shape is what a rhyme can depend on and what a `Syllable` must hold
    as a set in its nucleus channel."""
    out = set()
    for w, prons in _cmu_all().items():
        if len(prons) != 2:
            continue
        a, b = (_parts(p) for p in prons)
        if not (a and b and a[0] == b[0] and a[2] == b[2] and a[1] != b[1]):
            continue
        # The lexicon re-spells some readings (an r-coloured vowel's two
        # readings become one, for instance), so keep only the words whose
        # lexicon rows still start with the file's first row and still hold
        # two different nuclei: a draw the engine could read as a homograph.
        rows = LEX.entries.get(w) or []
        nuclei = {sy[0]["nucleus"] for sy in (lh.syllabify(list(r))
                                              for r in rows) if len(sy) == 1}
        if rows and list(rows[0]) == list(prons[0]) and len(nuclei) > 1:
            out.add(w)
    return out


def _is_homograph(word):
    return word in _homograph_words()


def _onset(word):
    ph = CL.cmudict()[word]
    return ph[:[i for i, p in enumerate(ph) if p[-1].isdigit()][0]]


def _plain_short(line):
    """A readable line of plain letters, at most eight words."""
    return (len(line.split()) <= 8 and CL.filter_from(letters=True)(line)
            and CL.readable(line))


def _plain_end(line):
    """True when the line's last word is a ONE-syllable word the dictionary
    lists with a single reading (so it is certain, never itself undecided)."""
    w = _end_word(line)
    return (len(_cmu_all().get(w, ())) == 1
            and sum(1 for p in _cmu_all()[w][0] if p[-1].isdigit()) == 1)


def _line_end_unit(st, line_no):
    return max((x for x in st.units if x.line == line_no), key=lambda x: x.i)


def _homograph_rhyme_case(tag, how="rhyme"):
    """-> (homograph, [line ending on it, partner line]), drawn by seed.

    how="rhyme": the partner's last word shares the rhyme key of the
    homograph's FIRST reading (the one the historical `prons[0]` fixture
    took) and has a different onset, so the pair is a perfect rhyme under that
    reading and NOT under the other: the rhyme depends on the reading.
    how="apart": the partner's stressed vowel is none of the homograph's
    readings, so no reading can agree.

    Several homographs are drawn and the first one with a partner pool of
    50 files is used (a pool that small is refused on purpose)."""
    seed = CL.seed()
    for d in CL.draw_words(12, tag, where=_is_homograph):
        h = d["word"]
        key = CL.end_key(h, "rhyme")
        if how == "rhyme" and key is None:
            continue  # no rhyme key (#998): nothing can rhyme on this reading
        nuclei = {r[1] for r in map(_parts, _cmu_all()[h])}
        if how == "rhyme":
            def partner(l, h=h, key=key):
                w = _end_word(l)
                return (w != h and w in CL.cmudict() and _plain_end(l)
                        and CL.end_key(l, "rhyme") == key
                        and _onset(w) != _onset(h) and _plain_short(l))
        else:
            def partner(l, nuclei=nuclei):
                w = _end_word(l)
                k = CL.end_key(l, "assonance")
                return (w in CL.cmudict() and _plain_end(l)
                        and k is not None and k[0] not in nuclei
                        and _plain_short(l))
        try:
            line_h = CL.lines(1, tag, where=lambda l, h=h: _end_word(l) == h
                              and _plain_short(l))[0]
            line_p = CL.lines(1, tag, where=partner)[0]
        except CL.PoolTooSmall:
            continue
        return h, [line_h, line_p]
    raise AssertionError(f"seed {seed}: no homograph had a 50-file pool of "
                         f"lines and partners")


def _numbered_sung_lines(path):
    """-> [(line number, sung line), ...] by the register's rule."""
    out = []
    with open(path, encoding="utf-8") as f:
        for n, raw in enumerate(f, 1):
            s = raw.strip()
            if s and not s.startswith(("#", "---", "[")):
                out.append((n, s))
    return out


def _probe_words(lang, tag, count):
    """-> (words, ["file:line", ...]): `count` words read out of lines of the
    language's own corpus files, a file first and then a line in it, drawn by
    seed. Only whole alphabetic words; for ltc, the ideographs one by one."""
    rng = random.Random(f"{CL.seed()}/{tag}/{lang}")
    names = sorted(n for n in os.listdir(CL.SONG_DIR)
                   if n.startswith(lang + "_") and n.endswith(".txt"))
    words, cites = [], []
    for _ in range(400):
        if len(words) >= count:
            break
        name = rng.choice(names)
        n, line = rng.choice(_numbered_sung_lines(
            os.path.join(CL.SONG_DIR, name)))
        toks = ([c for c in line if "\u4e00" <= c <= "\u9fff"] if lang == "ltc"
                else re.findall(r"[^\W\d_]+", line))
        if toks:
            words += toks[:count - len(words)]
            cites.append(f"{name}:{n}")
    return words, cites


def _somali_fuzz(tag, count):
    """Somali has no corpus file: generated words in its own (C)V(V)(C)
    shapes (fuzz, not writing)."""
    rng = random.Random(f"{CL.seed()}/{tag}/som")
    out = []
    for _ in range(count):
        out.append("".join(rng.choice("bdgkmnrstw")
                           + rng.choice(["a", "e", "i", "o", "u", "aa", "oo"])
                           + rng.choice(["", "", "n", "r"])
                           for _ in range(rng.choice((1, 2, 3)))))
    return out


# ---------------------------------------------------------------------------
# The two opt-in readers. They are SUBCLASSES on purpose: `quality/phonology/
# eng.py` and `ltc.py` are not this cell's to edit, and a subclass proves the
# base-class hook is enough to wire a real module in six lines. The patches are
# in the cell's scratch directory and say the same thing as a `readings=`
# coordinate on the shipped class.
# ---------------------------------------------------------------------------

class EnglishAllReadings(eng.English):
    """`eng` with every CMUdict pronunciation kept instead of the first."""

    language = "eng"

    def parses(self, word):
        w = lh.fold_apostrophes(word).lower()
        prons = LEX.entries.get(w)
        if not prons:
            return [self._syllabify_single(word)]
        return [[Syllable(text=word, onset=tuple(s["onset"]),
                          nucleus=s["nucleus"], coda=tuple(s["coda"]),
                          prominence=1 if s["stress"] in (1, 2) else 0,
                          moras=1)
                 for s in lh.syllabify(p)] for p in prons]


class EnglishUncertain(EnglishAllReadings):
    """...and with `syllabify` returning the merged reading, so the knowledge
    sets reach `relations.build_stream` and the predicates, not only a unit
    test. Doctrine 84: a coordinate reachable only from a test is inert."""

    def syllabify(self, word):
        return merge_readings(self.parses(word))[0]


class LtcAllReadings(ltc.MiddleChinese):
    """`ltc` with every 多音字 reading kept. `readings(ch)` already returns
    them all and `syllabify` already took `rs[0]`; only the fold is new."""

    def parses(self, word):
        import itertools
        cols = []
        for ch in word:
            rs = self.readings(ch)
            if not rs:
                cols.append([Syllable(ch, (), "", (), None, 1)])
                continue
            cols.append([Syllable(ch, (r["initial"],), r["rhyme"], (),
                                  1 if r["tone"] == ltc.LEVEL else 0, 1)
                         for r in rs])
        return [list(c) for c in itertools.product(*cols)]


E_FIRST = eng.English(readings="first")
E_ALL = EnglishAllReadings()
E_UNC = EnglishUncertain()
L_FIRST = ltc.MiddleChinese()
L_ALL = LtcAllReadings()


# ---------------------------------------------------------------------------
# 1. THE TRIPWIRE — doctrine 25, checked first, exactly as doctrine 25 says
# ---------------------------------------------------------------------------

def test_doctrine_25_tripwire():
    print("\n1. DOCTRINE 25 FIRST — two ABSENT codas AGREE and carry NO "
          "evidence; an open-syllable pair is a perfect rhyme")
    A, D = R.Agree(), R.Differ()
    check("Agree((), ()) is (True, uninformative) — unchanged",
          A((), ()) == R.Read(True, False, ""),
          "a quarter of the sonnets' mandated pairs have two empty codas. "
          "Conflating AGREEMENT with EVIDENCE deletes every one of them.")
    check("Differ((), ()) is False — two identical absences cannot differ",
          D((), ()).value is False,
          "doctrine 60 in general form, and the set rewrite must not lose it.")

    # A pair whose end words are one-syllable words with NO coda (the vowel
    # is the last phone), one reading each, and different onsets: the shape
    # a rhyming pair of open syllables has. Drawn by seed; the dictionary picks them, the engine
    # judges them below.
    def open_syllable(l):
        return (_plain_short(l) and _plain_end(l)
                and len(CL.end_key(l, "rhyme") or ()) == 1)

    pair = next((p for p in CL.draw_pairs(10, "test_doctrine_25_tripwire",
                                          "rhyme", where=open_syllable)
                 if _onset(_end_word(p[0])) != _onset(_end_word(p[1]))), None)
    check("a pair of open-syllable rhyme lines was drawn", pair is not None,
          f"seed {CL.seed()}")
    for phon, label in ((E_FIRST, "single reading"),
                        (E_UNC, "knowledge sets")):
        st = R.build_stream(list(pair), phon, declaration={"language": "eng"})
        got = R.realise(R.REGISTRY["perfect rhyme"], st)
        verdicts = [i.verdict for i in got]
        check(f"an open-syllable pair is a PERFECT RHYME under {label}",
              len(got) == 1 and verdicts == [True],
              f"{len(got)} finding(s), verdicts {verdicts}; seed {CL.seed()}, "
              f"lines {list(pair)!r}. The tripwire is "
              f"that this survives the change, and it is checked before "
              f"anything the change was FOR.")

    # ...and the same claim one layer down, at the representation.
    s = Syllable("a", ("S",), "IY", ())
    check("a plain str/tuple Syllable is CERTAIN and reports no uncertain "
          "channels", s.certain and s.uncertain_channels() == (),
          f"{s.uncertain_channels()!r}")


# ---------------------------------------------------------------------------
# 2. THE REPRESENTATION
# ---------------------------------------------------------------------------

def test_the_representation():
    print("\n2. a Syllable may hold ONE reading or a SET, and the TYPE is the "
          "marker")
    both = Readings({"IH", "AY"})
    check("a frozenset with >1 member is uncertain; a singleton is not",
          is_uncertain(both) and not is_uncertain(Readings({"IH"}))
          and not is_uncertain("IH"))
    check("a TUPLE is one value, not a set of readings",
          not is_uncertain(("N", "D")) and readings_of(("N", "D")) ==
          Readings({("N", "D")}),
          "a cluster is a single ordered value. This is `relations._alts`'s "
          "rule stated from the production side, and the two must not drift.")
    check("sole() returns the one reading and REFUSES to pick from two",
          sole("IH") == "IH" and sole(Readings({"IH"})) == "IH"
          and _raises(lambda: sole(both)),
          "picking is the defect; raising is the fix.")

    s = Syllable("a", ("W",), both, ("N", "D"), 1, 1)
    check("a Syllable holding a set is not certain and NAMES the channel",
          not s.certain and s.uncertain_channels() == ("nucleus",),
          f"{s.uncertain_channels()!r}")
    check("readings() expands to every certain syllable it permits",
          [x.nucleus for x in s.readings()] == ["AY", "IH"]
          and all(x.certain for x in s.readings()),
          "the cartesian product over the uncertain channels.")
    check("certain_view() collapses to the FIRST reading and is a declared "
          "LOSS, not a fix",
          s.certain_view().nucleus == "AY" and s.certain_view().certain)

    # Doctrine 66: a tie broken by iterating a set is a result that does not
    # reproduce. `Readings.__iter__` is sorted by repr — arbitrary, FIXED and
    # stated, which is all doctrine 66 asks.
    orders = {tuple(Readings({("S",), ("Z",), ("T",)})) for _ in range(50)}
    check("Readings iterates in ONE order, always (doctrine 66)",
          len(orders) == 1, f"{len(orders)} distinct orders observed: {orders}")
    check("...and it is still a frozenset, so relations._alts sees no change",
          isinstance(both, frozenset)
          and R.uncertain(both) and not R.uncertain(Readings({"IH"})))


def _raises(fn):
    try:
        fn()
    except Exception:                                            # noqa: BLE001
        return True
    return False


# ---------------------------------------------------------------------------
# 3. NINE MODULES, UNMOVED
# ---------------------------------------------------------------------------

#: Words per language: read out of that language's own corpus files and CITED
#: by file and line (`_probe_words`), which is the point of doctrine 37.
#: English words come from drawn sung lines; Somali has no corpus file.
PROBE_WORDS = 8
PROBE_LTC_CHARS = 15


def _probe(lang):
    """-> (words, citations) for one language, by seed."""
    tag = "test_nine_modules_are_unmoved"
    if lang == "eng":
        drawn = CL.draw(3, tag, where=CL.filter_from(is_readable=True))
        words = [w for d in drawn for w in CL.words_of(d["line"])
                 if w.isalpha()][:PROBE_WORDS]
        return words, [d["file"] for d in drawn]
    if lang == "som":
        return _somali_fuzz(tag, PROBE_WORDS), ["generated fuzz (no corpus)"]
    return _probe_words(lang, tag,
                        PROBE_LTC_CHARS if lang == "ltc" else PROBE_WORDS)


def _fingerprint(phon, words):
    out = []
    for w in words:
        try:
            sy = phon.syllabify(w)
        except Exception as e:                                   # noqa: BLE001
            out.append((w, "RAISED", type(e).__name__))
            continue
        out.append((w, tuple((s.text, tuple(s.onset), s.nucleus,
                              tuple(s.coda) if isinstance(s.coda, tuple)
                              else s.coda, s.prominence, s.moras)
                             for s in sy)))
    return tuple(out)


def test_nine_modules_are_unmoved():
    print("\n3. all NINE modules that construct a Syllable, unchanged — the "
          "default is a str and a str is CERTAIN")
    check("nine phonologies are declared", len(declared()) == 9,
          f"{declared()}")

    total_words = 0
    for lang in declared():
        phon = eng.English(readings="first") if lang == "eng" else get(lang)
        words, cites = _probe(lang)
        total_words += len(words)
        fp = _fingerprint(phon, words)
        certain = all(s.certain
                      for _, sy in ((w, phon.syllabify(w)) for w in words)
                      for s in sy)
        # `parses` is the hook and its DEFAULT must be the single reading, or
        # a module that overrides nothing would start behaving differently.
        same = all(phon.parses(w) == [phon.syllabify(w)] for w in words)
        cens = reading_census(phon, words)
        check(f"  {lang}: {len(words)} words, every syllable CERTAIN and "
              f"parses() defaults to the one reading",
              certain and same and fp and cens["undecided"] == 0,
              f"seed {CL.seed()}, from {cites}: {words!r}. "
              f"read {cens['read']} / refused {cens['refused']} / undecided "
              f"{cens['undecided']} — doctrine 79's three counts. A module "
              f"that declares no second reading cannot become undecided, "
              f"which is what BACKWARD-COMPATIBLE means here.")
    check(f"{total_words} real words across the nine, none of them uncertain",
          total_words >= 60, f"{total_words}")

    # The base class must not have grown a default that produces sets.
    class Bare(Phonology):
        language = "bare"

        def syllabify(self, word):
            return [Syllable(word, (), word[:1], ())]

    b = Bare()
    check("the base Phonology's parses() is [syllabify()], so an unaware "
          "module is untouched",
          b.parses("x") == [b.syllabify("x")]
          and b.reading_status("x")[0] == CERTAIN)


# ---------------------------------------------------------------------------
# 4. eng — THE LIVE FALSE POSITIVE, CLOSED
# ---------------------------------------------------------------------------

def test_eng_homographs():
    print("\n4. eng — homographs (two readings, one nucleus apart), and "
          "the shipped false positive")
    # Five words drawn by seed from the words songs end lines on, restricted to
    # words CMUdict lists with exactly two one-syllable readings that differ in
    # the nucleus alone and that the lexicon still holds as two nuclei (the
    # engine's own re-spelling merges some, which is the engine's business and
    # not the property under test).
    tag = "test_eng_homographs"
    words = [d["word"] for d in CL.draw_words(5, tag, where=_is_homograph)]
    # 2026-10-30: counted on `cmu_raw_entries`, CMUdict's own rows; `entries`
    # now also carries rule-derived accent readings (M-322: some of these words
    # gain readings), which are not what this sentence is about.
    check("CMUdict holds two readings of each of the five",
          all(len(LEX.cmu_raw_entries[w]) == 2 for w in words),
          f"seed {CL.seed()}: " + repr({w: LEX.cmu_raw_entries[w]
                                        for w in words[:2]}))
    check("and the engine lists the file's FIRST row first, which is why "
          "`prons[0]` was wrong quietly rather than loudly",
          all(list(LEX.cmu_raw_entries[w][0]) == list(_cmu_all()[w][0])
              and list(LEX.entries[w][0]) == list(_cmu_all()[w][0])
              for w in words),
          f"seed {CL.seed()}: " + repr({w: (LEX.entries[w][0],
                                            _cmu_all()[w][0])
                                        for w in words[:2]}) +
          ". A fixture taking the first reading gets that one and says "
          "nothing about the other.")

    for i, w in enumerate(words, 1):
        sy, status, note = merge_readings(E_ALL.parses(w))
        check(f"  homograph {i} of 5: one syllable, nucleus UNDECIDED",
              status == MERGED and len(sy) == 1
              and is_uncertain(sy[0].nucleus),
              f"seed {CL.seed()}, word {w!r}: nucleus {sy[0].nucleus!r}; "
              f"{note}" if sy else f"seed {CL.seed()}, word {w!r}: {status}")

    # THE case: a line ending on a homograph against a line ending on a word
    # that rhymes with its FIRST reading only.
    h, lines = _homograph_rhyme_case(tag)
    for phon, label, want in ((E_FIRST, "explicit historical first reading", True),
                              (E_UNC, "knowledge sets  (P11 closed)", None)):
        st = R.build_stream(lines, phon, declaration={"language": "eng"})
        got = R.realise(R.REGISTRY["perfect rhyme"], st)
        verdicts = [i.verdict for i in got]
        check(f"homograph / first-reading rhyme under {label} -> {want!r}",
              verdicts == [want],
              f"seed {CL.seed()}, lines {lines!r}: got {verdicts}. " + (
                  "A verdict on a reading nobody declared."
                  if want is True else
                  "UNDECIDED, and the finding carries the reason: "
                  + next(r[2].note for r in got[0].reads
                         if r[0] == "nucleus")))

    check("the schema still FINDS the pair — the relation is undecided, not "
          "deleted (doctrine 24)",
          len(R.realise(R.REGISTRY["perfect rhyme"],
                        R.build_stream(lines, E_UNC,
                                       declaration={"language": "eng"}))) == 1,
          f"seed {CL.seed()}, lines {lines!r}. A rule that answered None by "
          f"dropping the instance would hide exactly the pairs P11 is about.")

    # And a homograph that is NOT ambiguous for rhyme still decides: the
    # partner's stressed vowel is none of the homograph's readings.
    h2, lines2 = _homograph_rhyme_case(tag, how="apart")
    st = R.build_stream(lines2, E_UNC, declaration={"language": "eng"})
    A = R.Agree()
    v = A(R.DEFAULT_CHANNELS.read(_line_end_unit(st, 0), "nucleus", st),
          R.DEFAULT_CHANNELS.read(_line_end_unit(st, 1), "nucleus", st))
    check("...and set algebra still DECIDES where no reading can agree",
          v.value is False,
          f"seed {CL.seed()}, lines {lines2!r}: {v.value!r}: the partner's "
          f"vowel is in neither reading of the homograph, so False is "
          f"certain. UNDECIDED is reserved for genuine ambiguity.")


# ---------------------------------------------------------------------------
# 5. ltc — A DIFFERENT CHANNEL, AND A REFUSAL THE MODULE ALREADY MADE
#    SOMEWHERE ELSE
# ---------------------------------------------------------------------------

def _ltc_characters():
    """-> the corpus's own distinct ideographs (花間集 and the other ltc
    song files read by `_han`), in file order."""
    return _han(os.path.join(HERE, "..", "corpus", "song",
                             "ltc_huajianji.txt"))


def _tone_levels(ch):
    """-> the set of (平 or not) over the readings the DICTIONARY lists."""
    return {r["tone"] == ltc.LEVEL for r in L_FIRST.readings(ch) or ()}


def test_ltc_polyphones():
    print("\n5. ltc — 多音字. eng's ambiguity is a VOWEL; this one reaches "
          "the TONE CLASS, which is what regulated verse constrains")
    # Characters drawn by seed from the corpus file, split by what the
    # dictionary says about their readings: those with a 平 reading AND an
    # oblique one (the ones whose 平/仄 is open), and those with several
    # readings that agree on every channel.
    tag = "test_ltc_polyphones"
    chars = _ltc_characters()
    rng = random.Random(f"{CL.seed()}/{tag}")
    open_tone = [c for c in chars if _tone_levels(c) == {True, False}]
    agreeing = [c for c in chars
                if len(L_FIRST.readings(c) or ()) > 1
                and len({(r["initial"], r["rhyme"], r["tone"] == ltc.LEVEL)
                         for r in L_FIRST.readings(c)}) == 1]
    check("the corpus holds enough open-tone and agreeing polyphones",
          len(open_tone) >= 5 and len(agreeing) >= 1,
          f"seed {CL.seed()}: {len(open_tone)} open-tone, "
          f"{len(agreeing)} agreeing, of {len(chars)} characters")
    drawn = rng.sample(open_tone, 5)
    for i, ch in enumerate(drawn, 1):
        sy, status, note = merge_readings(L_ALL.parses(ch))
        s = sy[0] if sy else None
        check(f"  character {i} of 5: several readings -> "
              f"prominence(平/仄) UNDECIDED",
              status == MERGED and s is not None and is_uncertain(s.prominence),
              f"seed {CL.seed()}, {ch!r}, {len(L_FIRST.readings(ch))} "
              f"readings: status {status}, prominence "
              f"{s.prominence if s else None!r}, nucleus "
              f"{s.nucleus if s else None!r}")

    good = rng.choice(agreeing)
    check("a character with two readings that AGREE on every channel stays "
          "CERTAIN",
          merge_readings(L_ALL.parses(good))[1] == CERTAIN,
          f"seed {CL.seed()}, {good!r}. doctrine 36: the granularity a "
          f"reference work records is not the granularity a form works at. A "
          f"多音字 is not automatically ambiguous FOR THE PREDICATE.")

    # The finding this test exists for.
    amb = rng.sample(open_tone, min(12, len(open_tone)))
    old = {c: L_FIRST.syllabify(c)[0].prominence for c in amb}
    new = {c: merge_readings(L_ALL.parses(c))[0][0].prominence for c in amb}
    check("`tone_class()` ALREADY refused on these and `syllabify()` did not "
          "— the refusal existed and did not propagate",
          all(L_FIRST.tone_class(c) is None for c in amb)
          and all(not is_uncertain(v) for v in old.values())
          and all(is_uncertain(v) for v in new.values()),
          f"seed {CL.seed()}: {len(amb)} characters. tone_class returns None "
          f"for every one; syllabify handed out readings[0]'s 平/仄 for every "
          f"one ({sorted(old.items())[:4]}...). Doctrine 84's rule that a "
          f"producer must not silently swallow a refusal, inside a SINGLE "
          f"module.")


# ---------------------------------------------------------------------------
# 6. DOCTRINE 79 — THE THREE COUNTS, ON REAL TEXT
# ---------------------------------------------------------------------------

def _sonnet_endwords():
    import re
    txt = open(os.path.join(HERE, "..", "corpus", "sonnets.txt"),
               encoding="utf-8").read()
    out = []
    for ln in txt.split("\n"):
        ws = re.findall(r"[A-Za-z'’\-]+", ln)
        if ws:
            out.append(ws[-1].lower())
    return sorted(set(out))


def _han(path, cap=1200):
    txt = open(path, encoding="utf-8", errors="replace").read()
    seen, out = set(), []
    for ch in txt:
        if "一" <= ch <= "鿿" and ch not in seen:
            seen.add(ch)
            out.append(ch)
            if len(out) >= cap:
                break
    return out


def test_three_counts():
    print("\n6. DOCTRINE 79 — read / refused / undecided are THREE counts, "
          "and `refused` splits again (doctrine 88)")
    ends = _sonnet_endwords()
    first = reading_census(E_FIRST, ends)
    allr = reading_census(E_ALL, ends)
    check(f"the sonnets' {len(ends)} unique end words: the FIRST-reading "
          f"census has an undecided count of ZERO by construction",
          first["undecided"] == 0 and first["read"] + first["refused"]
          == first["total"],
          f"read {first['read']} / refused {first['refused']} / undecided 0. "
          f"That zero is not a fact about English; it is the instrument "
          f"having no way to say the word.")
    check("...and keeping every reading moves words out of `read` and into "
          "`undecided`, with `refused` UNCHANGED",
          allr["refused"] == first["refused"]
          and allr["undecided"] > 0
          and allr["read"] + allr["undecided"] == first["read"],
          f"read {allr['read']} / refused {allr['refused']} / undecided "
          f"{allr['undecided']} ({allr['merged']} merged, "
          f"{allr['unalignable']} unalignable). "
          f"{100.0 * allr['undecided'] / first['read']:.1f}% of the end words "
          f"the harness thought it had READ were being resolved silently. "
          f"`refused` does not move, which is the check that this is a new "
          f"COUNT and not a new failure.")

    chars = _han(os.path.join(HERE, "..", "corpus", "song",
                              "ltc_huajianji.txt"))
    lf, la = reading_census(L_FIRST, chars), reading_census(L_ALL, chars)
    check(f"the same three counts on {len(chars)} 花間集 characters",
          lf["undecided"] == 0 and la["undecided"] > 0
          and la["read"] + la["undecided"] == lf["read"],
          f"first reading: read {lf['read']} / undecided 0. all readings: "
          f"read {la['read']} / undecided {la['undecided']} "
          f"({100.0 * la['undecided'] / max(1, lf['read']):.1f}%). NOTE the "
          f"refused count is 0 in both, and that is NOT a claim that every "
          f"character reads: `ltc.syllabify` emits a placeholder syllable for "
          f"an unreadable character rather than returning [], so this layer's "
          f"refusal count is the wrong instrument there and "
          f"`ltc.readability()` is the right one.")


# ---------------------------------------------------------------------------
# 7. THE REFUSALS — three outcomes, not two
# ---------------------------------------------------------------------------

def test_merge_refusals():
    print("\n7. merge_readings has FOUR outcomes and a caller can tell them "
          "apart")
    one = [Syllable("a", ("K",), "AE", ("T",))]
    check("one reading -> CERTAIN", merge_readings([one])[1] == CERTAIN)
    check("identical readings -> CERTAIN, not MERGED",
          merge_readings([one, list(one)])[1] == CERTAIN,
          "two witnesses that agree carry no uncertainty. Doctrine 51's "
          "shape: agreement is not evidence, and it is not doubt either.")
    check("no readable reading -> UNREADABLE and an EMPTY list",
          merge_readings([[], []])[:2] == ([], UNREADABLE))

    short = [Syllable("x", (), "A", ())]
    longr = [Syllable("x", (), "A", ()), Syllable("y", (), "B", ())]
    syls, status, note = merge_readings([short, longr])
    check("readings with different SYLLABLE COUNTS -> UNALIGNABLE and an "
          "EMPTY list",
          (syls, status) == ([], UNALIGNABLE),
          f"{note}. Inventing an alignment is the kukka/kalevala error "
          f"(doctrine 83) with extra steps; `fas.syllabify` already returns "
          f"[] for exactly this and is the precedent.")
    # A word CMUdict lists with readings of different SYLLABLE COUNTS, drawn by
    # seed from the words songs end lines on (the dictionary picks it).
    def counts(w):
        return {sum(1 for p in ph if p[-1].isdigit())
                for ph in _cmu_all().get(w, ())}

    word = CL.draw_words(1, "test_merge_refusals",
                         where=lambda w: len(counts(w)) > 1)[0]["word"]
    census = reading_census(E_ALL, [word])
    check("...and UNALIGNABLE is not UNREADABLE, which is doctrine 88's whole "
          "complaint",
          UNALIGNABLE != UNREADABLE
          and census["unalignable"] + census["merged"] == census["undecided"]
          and census["unalignable"] == 1,
          f"seed {CL.seed()}, word {word!r}: {census}. A refusal rate is "
          f"uninterpretable until its causes are separated.")

    # `moras` is merged rather than refused, and the price is stated.
    a = [Syllable("x", (), "A", (), None, 1)]
    b = [Syllable("x", (), "A", (), None, 2)]
    m, st, _ = merge_readings([a, b])
    check("a WEIGHT disagreement becomes a knowledge set, and arithmetic on "
          "it fails LOUDLY",
          st == MERGED and is_uncertain(m[0].moras)
          and _raises(lambda: sum(s.moras for s in m)),
          f"moras {m[0].moras!r}. `san.moras()` is `sum(s.moras for s in "
          f"sylls)`; a TypeError there is the correct outcome and a silently "
          f"wrong sum is not. Refusing the whole word instead would be "
          f"doctrine 24's error — deleting a category to protect a sum().")


# ---------------------------------------------------------------------------
# 8. THE SEAM — which consumers survive an uncertain Syllable, MEASURED
# ---------------------------------------------------------------------------

def test_the_seam():
    print("\n8. the SEAM into relations.py — measured, not assumed. Two of "
          "its readers coerce with tuple() and cannot carry a set")
    h, lines = _homograph_rhyme_case("test_the_seam")
    st = R.build_stream(lines, E_UNC, declaration={"language": "eng"})
    unit = _line_end_unit(st, 0)
    read = {c: R.DEFAULT_CHANNELS.read(unit, c, st)
            for c in ("onset", "nucleus", "coda", "prominence", "moras",
                      "phones", "consonants")}
    check("nucleus and prominence pass through UNCOERCED, so a nucleus "
          "homograph reaches the predicates",
          is_uncertain(read["nucleus"]),
          f"seed {CL.seed()}, lines {lines!r}: nucleus {read['nucleus']!r} — "
          f"`_rd_nucleus` returns "
          f"`u.syl.nucleus` raw, which is why this half works today.")

    # The two that do not. Demonstrated on a CODA homograph (close /S/ ~ /Z/).
    s = Syllable("a", ("K", "L"), "OW", Readings({("S",), ("Z",)}))
    coerced = tuple(s.coda)
    check("`_rd_coda` calls tuple() on the channel, so a CODA knowledge set "
          "arrives as one cluster of two readings",
          coerced == (("S",), ("Z",)) and not is_uncertain(coerced),
          f"{coerced!r} instead of two readings of a coda. This is a defect "
          f"in `quality/relations.py`, which this cell does not own; the "
          f"patch is `return u.syl.coda if isinstance(u.syl.coda, frozenset) "
          f"else tuple(u.syl.coda)` in `_rd_coda` and `_rd_onset`. Until then "
          f"the PRODUCTION side must not emit a coda set into that stream.")
    check("...and the order it arrives in is at least FIXED (doctrine 66)",
          len({tuple(Readings({("S",), ("Z",)})) for _ in range(50)}) == 1,
          "a bare frozenset would scramble under PYTHONHASHSEED and the "
          "wrongness would be invisible half the time. `Readings.__iter__` "
          "exists for this one reason.")
    # AMENDED 2026-08-11: this asserted the DEFECT, and the defect is fixed
    # (quality/relations.py, cell O). The reader returns the PRODUCT now, so
    # uncertain(), _seq's guard and _bucket_key's guard can all see it.
    # REPAIRED 2026-09-26: this read `R.is_uncertain(...) if hasattr(R,
    # "is_uncertain") else isinstance(..., frozenset)`, and `quality.relations`
    # has no `is_uncertain`, so the check only ever ran the weaker frozenset
    # test (true of a ONE-reading set too). It now calls the phonology's own
    # predicate, imported above: MORE THAN ONE reading, not merely a set.
    check("`_rd_phones` no longer splices the set INTO the phone sequence",
          is_uncertain(read["phones"]),
          f"{read['phones']!r} -- the product, not a tuple with a set inside. "
          f"A comparison of `phones` is False when the ONSETS disagree "
          f"under every reading, and was always CORRECT there; a fix aimed at "
          f"making it None would over-refuse. See "
          f"quality/test_readings_seam.py.")


# ---------------------------------------------------------------------------
# 9. THE SONNET ORACLE DID NOT MOVE
# ---------------------------------------------------------------------------

def test_the_oracle_did_not_move():
    import battery as _b
    print(f"\n9. the sonnet oracle is unmoved: {_b.EXPECTED['mandated']} / "
          f"{_b.EXPECTED['judged']} / {_b.EXPECTED['refused']} / "
          f"{_b.EXPECTED['violations']}")
    # The banner above derives from `battery.EXPECTED` rather than repeating
    # it. CORRECTED 2026-08-13: it read a literal `81`, two commits after the
    # assertion below was repinned to 82, so this test PASSED while announcing
    # a number the repo no longer holds — the check was right and its own
    # headline was wrong.
    #
    # `battery.py` GAINED an assert at `9396946` and exits 1 on drift; the
    # comment here previously said it had none and that its exit status was
    # worthless, which the comment twelve lines down already contradicted.
    # Its NUMBERS are still what this test reads, for the reason below.
    # It prints them and returns the counts, so they are read off stdout
    # here rather than recomputed — recomputing would be a second
    # implementation agreeing with itself.
    import io
    import re
    import contextlib
    import battery
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        res = battery.sonnet_battery()
    # `sonnet_battery()` returns the four counts as a DICT since 9396946, when
    # battery.py stopped printing-and-returning and started asserting. It used
    # to return the violation LIST, so this read `len(viol)` -- which on the
    # dict is the KEY count, 6. Both callers failed loudly rather than
    # silently, because both assert against 81; that is the only reason this
    # was a broken test and not a wrong number in the record.
    m = re.search(r"mandated pairs (\d+), judged (\d+), refused (\d+)",
                  buf.getvalue())
    got = (int(m.group(1)), int(m.group(2)), int(m.group(3)),
           res["violations"]) if m else None
    # REPINNED 2026-08-11: reads battery.EXPECTED rather than a literal tuple
    # (doctrine 48), after cell BA's coda-identity fix moved violations 81->82.
    check(f"mandated {battery.EXPECTED['mandated']}, "
          f"judged {battery.EXPECTED['judged']}, "
          f"refused {battery.EXPECTED['refused']}, "
          f"violations {battery.EXPECTED['violations']}",
          got == (battery.EXPECTED["mandated"], battery.EXPECTED["judged"],
                  battery.EXPECTED["refused"], battery.EXPECTED["violations"]),
          f"{got}. Doctrine 79: three counts, and the fourth is the one people "
          f"quote. The production policy preserves pronunciation uncertainty; "
          f"battery.py records each causal oracle revision.")


if __name__ == "__main__":
    for fn in (test_doctrine_25_tripwire,
               test_the_representation,
               test_nine_modules_are_unmoved,
               test_eng_homographs,
               test_ltc_polyphones,
               test_three_counts,
               test_merge_refusals,
               test_the_seam,
               test_the_oracle_did_not_move):
        fn()
    print("=" * 70)
    if FAILURES:
        print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
        sys.exit(1)
    print("all homograph / knowledge-set regressions pass")
