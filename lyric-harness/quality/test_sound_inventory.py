#!/usr/bin/env python3
"""The extended English sound inventory and the accent readings derived from it.

    python3 quality/test_sound_inventory.py

THE OWNER'S RULINGS (2026-10-29): NEAR is "its own sound, so it echoes neither
see nor his ... every check"; "cover every English vowel"; "add /x/ and the
New York a too along with all of the rare regional distinctions"; every
pronunciation of a word counts (standing rule 5); no outside source, nothing
hand-picked. `lyric_harness.VOWELS`/`CONSONANTS` carry the inventory and
`lyric_harness.derive_accent_readings` writes readings over it by rule.

A wrongly derived reading is a FALSE PASS under rule 5 (a check holds when any
one reading holds it), so every rule here has words it must change and words
it must leave alone, and every reading it writes must keep the source
reading's syllable count.
"""

import os
import re
import json
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))

import lyric_harness as L  # noqa: E402
from lyric_harness import Declaration, Lexicon, anchor, score, syllabify  # noqa: E402

FAILURES = []
LEX = Lexicon()
V1 = Lexicon(reader_scheme="v1")
DECL = Declaration()


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


def readings(word):
    return [" ".join(p) for p in LEX.pronunciation_variants(word)]


def gains(word, vowel):
    """Does some reading of `word` carry `vowel` (a base, stress stripped)?"""
    return any(L._base(ph) == vowel for p in LEX.pronunciation_variants(word) for ph in p)


def any_reading(a, b):
    """Every coarse relation the pair stands in under ANY pair of whole
    readings: standing rule 5 at the coarse grade."""
    rels = set()
    for pa in LEX.pronunciation_variants(a):
        for pb in LEX.pronunciation_variants(b):
            rels |= set(score(anchor(syllabify(pa)), anchor(syllabify(pb)),
                              DECL, a, b)["relations"])
    return rels


_RAW = None


def raw_readings():
    """-> {word: [phones, ...]}: EVERY reading of every word in the staged
    `cmudict.dict`, parsed plainly. The expected answers below come from
    here, never from `Lexicon` (the code under test); `corpus_lines.cmudict`
    keeps only the first reading."""
    global _RAW
    if _RAW is None:
        _RAW = {}
        with open(os.path.join(HERE, "..", "cmudict.dict"), encoding="utf-8") as fh:
            for raw in fh:
                parts = raw.split("#")[0].split()
                if len(parts) < 2 or raw.startswith(";;;"):
                    continue
                _RAW.setdefault(re.sub(r"\(\d+\)$", "", parts[0]).lower(),
                                []).append(list(parts[1:]))
    return _RAW


def raw_rime(word):
    """-> the word's one raw reading from its last primary stress on."""
    ph = raw_readings()[word][0]
    return ph[max(i for i, p in enumerate(ph) if p.endswith("1")):]


def one_syllable(test):
    """-> a draw filter: a word of letters with ONE raw reading, of one
    syllable, whose raw rime passes `test` -- chosen on the dictionary's
    phones alone, never on what the engine makes of them."""
    from quality import corpus_lines as CL

    def where(word):
        rs = raw_readings().get(word, ())
        return (word.isalpha() and len(rs) == 1 and CL.syllables(word) == 1
                and test(raw_rime(word)))
    return where


#: The voiceless consonants of CMUdict's phone set. The raising rule as
#: M-322 states it: PRICE (AY) and MOUTH (AW) straight before one of these
#: gain a raised alternate.
VOICELESS = frozenset("P T K F TH S SH CH HH".split())

#: Every vowel or consonant an accent-choice rule reads (the comment above
#: `lyric_harness.ACCENT_RULES`): non-rhotic R and ER; FORCE and CURE-FORCE
#: before R; LOT AA; toe OW; pane EY; meat IY; dew UW; raising AY and AW. A
#: word whose readings hold none of them is one no accent rule touches.
ACCENT_RULE_INPUTS = frozenset("R ER AA OW EY IY UW AY AW".split())


def drawn_pair(tag, where, like_spelling=False):
    """-> a drawn rhyme pair of words `where` keeps, or None after a named
    PREMISE failure when the pool cannot supply one."""
    from quality import corpus_lines as CL
    try:
        return CL.draw_word_pairs(1, "inventory/" + tag, where=where,
                                  like_spelling=like_spelling)[0]
    except CL.PoolTooSmall as error:
        check(f"PREMISE: a {tag} rhyme pair is drawn", False, str(error))
        return None


def drawn_word(tag, where, min_files=50):
    """-> a drawn word `where` keeps, or None after a named PREMISE failure."""
    from quality import corpus_lines as CL
    try:
        return CL.draw_words(1, "inventory/" + tag, where=where,
                             min_files=min_files)[0]["word"]
    except CL.PoolTooSmall as error:
        check(f"PREMISE: a {tag} word is drawn", False, str(error))
        return None


# ---------------------------------------------------------------------------
# 1. ONE INVENTORY, EVERY COPY AGREEING
# ---------------------------------------------------------------------------

def test_the_inventory_has_one_definition():
    print("\n1. One inventory, every copy agreeing")
    from quality import pronunciation as PR, quotients as Q, relations as R
    check("pronunciation.VOWELS == lyric_harness.VOWELS",
          PR.VOWELS == set(L.VOWELS), str(PR.VOWELS ^ set(L.VOWELS)))
    check("pronunciation.CONSONANTS == lyric_harness.CONSONANTS",
          PR.CONSONANTS == set(L.CONSONANTS), str(PR.CONSONANTS ^ set(L.CONSONANTS)))
    check("quotients.ARPABET_CONSONANTS == lyric_harness.CONSONANTS",
          set(Q.ARPABET_CONSONANTS) == set(L.CONSONANTS))
    check("every consonant has a manner class",
          all(Q.MANNER.get(c) in Q.MANNER_CLASSES for c in L.CONSONANTS))
    js = open(os.path.join(HERE, "..", "..", "src", "pages", "lyrics.js")).read()

    def js_list(name):
        # The page's own definition, evaluated as written (the vowel list is
        # generated: every pair of A E I O U, plus the ARPABET rest).
        m = re.search(r"const " + name + r" =[^;]*;", js)
        if not m:
            return set()
        out = subprocess.run(
            ["node", "-e", m.group(0) + "process.stdout.write(JSON.stringify(" + name + "))"],
            capture_output=True, text=True, timeout=60)
        return set(json.loads(out.stdout)) if out.returncode == 0 else set()
    check("the Lyrics page's vowel list == lyric_harness.VOWELS",
          js_list("LY_ARPABET_VOWELS") == set(L.VOWELS))
    check("the Lyrics page's consonant list == lyric_harness.CONSONANTS",
          js_list("LY_ARPABET_CONSONANTS") == set(L.CONSONANTS))
    check("every vowel feature tuple is distinct (no two symbols score 1.0)",
          len(set(L.VOWELS.values())) == len(L.VOWELS))
    check("every consonant feature tuple is distinct",
          len(set(L.CONSONANTS.values())) == len(L.CONSONANTS))
    check("every name is two vowel letters or an existing consonant shape",
          all(re.fullmatch(r"[A-Z]{1,2}", s) for s in list(L.VOWELS) + list(L.CONSONANTS)))
    check("every new vowel syllabifies as a nucleus",
          all(L.syllabify(["HH", v + "1"])[0]["nucleus"] == v for v in L.VOWELS))
    emitted = {L._base(ph) for ps in LEX.entries.values() for p in ps for ph in p
               if L._is_vowel(ph)}
    check("CHANNEL_DOMAINS['nucleus'] lists exactly the vowels the lexicon emits",
          emitted == set(R.CHANNEL_DOMAINS["nucleus"]),
          f"emitted-only {sorted(emitted - set(R.CHANNEL_DOMAINS['nucleus']))}; "
          f"listed-only {sorted(set(R.CHANNEL_DOMAINS['nucleus']) - emitted)}")


# ---------------------------------------------------------------------------
# 2. EVERY RULE: WORDS IT MUST CHANGE, WORDS IT MUST LEAVE ALONE
# ---------------------------------------------------------------------------

def _coda_r_after(phones, bases):
    """True when a vowel of `bases` stands straight before an R that closes
    its syllable (nothing or a consonant after it): the respelling rules'
    stated place ("before a coda R"; carry and hearing open the next
    syllable with theirs)."""
    vowel = lambda p: p[-1].isdigit()  # noqa: E731
    return any(phones[i] == "R" and phones[i - 1].rstrip("012") in bases
               and (i + 1 == len(phones) or not vowel(phones[i + 1]))
               for i in range(1, len(phones)))


def _letters(word, phones):
    """-> {vowel index in `phones`: (start, letters)} when the word's
    vowel-letter groups line up one to one with its vowels, a final silent e
    (or one before a final s or d) set aside, as `lyric_harness` states the
    alignment; else None. 2026-12-11: ~~the letter class and the silent-e
    endings typed here~~ -- read from the program (`_VOWEL_GROUPS`,
    `_SILENT_E_ENDINGS`)."""
    groups = [(m.start(), m.group()) for m in L._VOWEL_GROUPS.finditer(word)]
    at = [i for i, p in enumerate(phones) if p[-1].isdigit()]
    if (len(groups) == len(at) + 1 and groups[-1][1] == "e"
            and word[groups[-1][0] + 1:] in L._SILENT_E_ENDINGS):
        groups = groups[:-1]
    return dict(zip(at, groups)) if len(groups) == len(at) else None


def _aligned_group(word):
    """-> the one vowel-letter group of a word that has one (a final silent
    e, or one before a final s or d, set aside), as (start, letters); else
    None. On such a word the spelling-decided rules' letters can point at
    one vowel only."""
    groups = [(m.start(), m.group()) for m in L._VOWEL_GROUPS.finditer(word)]
    if (len(groups) == 2 and groups[-1][1] == "e"
            and word[groups[-1][0] + 1:] in L._SILENT_E_ENDINGS):
        groups = groups[:-1]
    return groups[0] if len(groups) == 1 else None


def _spelled_test(name):
    """-> the letter test of the program's declared spelling-decided rule
    `name` (`lyric_harness._SPELLED_ALTERNATES`), as (word, group, vowel
    index, phones) -> bool."""
    test = next(t for n, _, t, _ in L._SPELLED_ALTERNATES if n == name)
    return lambda w, g, vi, phones: bool(test(g[0], g[1], w, vi, phones))


def _non_rhotic_of(phones):
    """-> the non-rhotic reading as the rule states it: every coda R
    dropped, a stressed ER read EU, an unstressed ER read AH0."""
    vowel = lambda p: p[-1].isdigit()  # noqa: E731
    out = []
    for i, p in enumerate(phones):
        if (p == "R" and i and vowel(phones[i - 1])
                and (i + 1 == len(phones) or not vowel(phones[i + 1]))):
            continue
        out.append(("AH0" if p[-1] == "0" else "EU" + p[-1])
                   if p.rstrip("012") == "ER" else p)
    return out


#: The vowels the NEAR, SQUARE and CURE respellings read before a coda R.
RESPELLED = frozenset("IH IY EH AE EY UH UW".split())


def _respelled(phones):
    """-> `phones` with every vowel the program's declared respelling table
    (`lyric_harness._RESPELL_BEFORE_CODA_R`) names respelled before a coda
    R: the reading every alternate is derived from, since the readings are
    respelled in place first (`derive_accent_readings`)."""
    vowel = lambda p: p[-1].isdigit()  # noqa: E731
    out = list(phones)
    for i in range(1, len(phones)):
        base = phones[i - 1].rstrip("012")
        if (phones[i] == "R" and vowel(phones[i - 1])
                and base in L._RESPELL_BEFORE_CODA_R
                and (i + 1 == len(phones) or not vowel(phones[i + 1]))):
            out[i - 1] = L._RESPELL_BEFORE_CODA_R[base] + phones[i - 1][-1]
    return out


def _cure_vowels(phones):
    """-> the indexes of the CURE vowels (UH or UW before a coda R)."""
    return [i - 1 for i in range(1, len(phones)) if _coda_r_after(phones[i - 1:i + 2], {"UH", "UW"})
            and phones[i] == "R"]


def _cure_force_of(phones):
    """-> CURE said with the FORCE vowel as the rule states it (poor = pour):
    each CURE vowel not after a Y read AO, its stress kept."""
    out = list(phones)
    for i in _cure_vowels(phones):
        if not (i and phones[i - 1] == "Y"):
            out[i] = "AO" + phones[i][-1]
    return out


def drawn_rule_words(name, vowel, tag, cases):
    """`cases` = ((kind, must_gain, where), ...): one drawn word per kind,
    checked to gain `vowel` or not as the rule states."""
    for kind, must, where in cases:
        w = drawn_word(f"rules/{tag}/{kind}", where)
        if w is None:
            continue
        verb = "gains" if must else "does not gain"
        check(f"{name}: a drawn word {kind} {verb} {vowel}",
              gains(w, vowel) is must, f"{w}: " + " | ".join(readings(w)))


def test_every_rule_has_positive_and_negative_cases():
    print("\n2. Every rule's positive and negative cases")
    raw = raw_readings()
    vowel = lambda p: p[-1].isdigit()  # noqa: E731
    # 2026-12-10: ~~here, near, queer, year, ear / see, sit, hearing, mirror;
    # there, hair, care, where / head, bed, carry, merry; poor, sure, tour,
    # cure / moon, good, jury~~ -- drawn. Each respelling, computed on raw
    # CMUdict as stated (the vowel before a coda R), agreed with the lexicon
    # on every alphabetic CMUdict word (676, 917 and 312 positives, no
    # exception either way), so a drawn word of each kind carries the
    # answer: before a coda R it gains the respelled vowel; with no R after
    # it, or before an R that opens the next syllable, it does not.
    for name, new, bases, tag in (("NEAR respelling", "IA", {"IH", "IY"}, "near"),
                                  ("SQUARE respelling", "EA", {"EH", "AE", "EY"}, "square"),
                                  ("CURE respelling", "UA", {"UH", "UW"}, "cure")):
        def has(w, b=bases):
            return any(p.rstrip("012") in b for ph in raw[w] for p in ph)

        def opens(w, b=bases):
            return any(ph[i].rstrip("012") in b and ph[i + 1] == "R" and vowel(ph[i + 2])
                       for ph in raw[w] for i in range(len(ph) - 2))
        drawn_rule_words(name, new, tag, (
            ("before a coda R", True, lambda w, b=bases: w.isalpha()
             and any(_coda_r_after(ph, b) for ph in raw[w])),
            ("with no R after the vowel", False, lambda w, b=bases, h=has: w.isalpha()
             and h(w) and not any("R" in ph for ph in raw[w])),
            ("before an R that opens the next syllable", False,
             lambda w, b=bases, o=opens: w.isalpha() and o(w)
             and not any(_coda_r_after(ph, b) for ph in raw[w]))))
        if tag == "near":
            # ~~"no IH/IY before a coda R survives in here"~~ (2026-12-10):
            # in a drawn NEAR word -- the respelling is made in place, in
            # every reading.
            w = drawn_word("rules/near/survivor", lambda w: w.isalpha()
                           and any(_coda_r_after(ph, bases) for ph in raw[w]))
            if w:
                check("NEAR: no IH/IY before a coda R survives in a drawn NEAR word",
                      not any(_coda_r_after(p, bases)
                              for p in LEX.pronunciation_variants(w)),
                      f"{w}: " + " | ".join(readings(w)))
    # 2026-12-10: ~~bird, nurse, word / bud, bed; car (K AA1), butter (B AH1
    # T AH0), carry; poor (P AO1 R, P AO1), sure, tour / cure, pure~~ --
    # drawn. Measured first (2026-12-10, `probe_nr_cf.log`,
    # `probe_endpool.log`): the non-rhotic rule as stated (coda R dropped,
    # ER1/ER2 read EU, ER0 read AH0) and the cure-force rule (UH/UW before a
    # coda R read AO, not after a Y) agree with the lexicon on every word of
    # their domain in the whole dictionary (55448 and 277 words); NURSE and
    # "an R before a vowel stays" agree on every one of the 12648 end words
    # the draws take from. Their only disagreements in the whole dictionary
    # are words no line ends on, where the -in' reduction borrows the -ing
    # word's reading (berlin, herin). On a word no respelling touches:
    vowel_r = lambda w: any(_coda_r_after(ph, RESPELLED) for ph in raw[w])  # noqa: E731
    drawn_rule_words("non-rhotic NURSE", "EU", "nurse", (
        ("with a stressed ER", True, lambda w: w.isalpha() and any(
            p in ("ER1", "ER2") for ph in raw[w] for p in ph)),
        ("with an unstressed ER only", False, lambda w: w.isalpha()
         and any("ER0" in ph for ph in raw[w]) and not any(
            p in ("ER1", "ER2") for ph in raw[w] for p in ph))))
    one = lambda test: lambda w: (w.isalpha() and len(raw.get(w, ())) == 1  # noqa: E731
                                  and not vowel_r(w) and test(raw[w][0]))
    coda = drawn_word("rules/non-rhotic/coda R", one(lambda ph: any(
        p == "R" and i and vowel(ph[i - 1]) and (i + 1 == len(ph) or not vowel(ph[i + 1]))
        for i, p in enumerate(ph))))
    if coda:
        check("non-rhotic: a drawn word with a coda R gains its reading without it",
              _non_rhotic_of(raw[coda][0]) in LEX.pronunciation_variants(coda),
              f"{coda}: want {' '.join(_non_rhotic_of(raw[coda][0]))}; "
              + " | ".join(readings(coda)))
    letter = drawn_word("rules/non-rhotic/lettER", one(
        lambda ph: "ER0" in ph and "R" not in ph and "ER1" not in ph and "ER2" not in ph))
    if letter:
        check("non-rhotic: a drawn word with an unstressed ER gains it as AH0",
              _non_rhotic_of(raw[letter][0]) in LEX.pronunciation_variants(letter),
              f"{letter}: " + " | ".join(readings(letter)))
    carry = drawn_word("rules/non-rhotic/onset R", lambda w: w.isalpha() and all(
        "R" in ph and not any(p.rstrip("012") == "ER" for p in ph)
        and _non_rhotic_of(ph) == ph for ph in raw[w]))
    if carry:
        check("non-rhotic: an R that opens the next syllable stays in every reading",
              all("R" in r.split() for r in readings(carry)),
              f"{carry}: " + " | ".join(readings(carry)))
    # CURE words: one raw reading, no other vowel a respelling reads.
    def cure_word(after_y):
        def where(w):
            rs = raw.get(w, ())
            if not (w.isalpha() and len(rs) == 1):
                return False
            ph = rs[0]
            at = _cure_vowels(ph)
            return (bool(at) and not _coda_r_after(ph, RESPELLED - {"UH", "UW"})
                    and all((i > 0 and ph[i - 1] == "Y") is after_y for i in at))
        return where
    poor = drawn_word("rules/cure-force/word", cure_word(False))
    sure = drawn_word("rules/cure-force/second", lambda w: cure_word(False)(w) and w != poor)
    cure = drawn_word("rules/cure-force/after Y", cure_word(True), min_files=1)
    if poor:
        cf = _cure_force_of(raw[poor][0])
        check("cure-force: a drawn CURE word gains its FORCE reading, with and "
              "without the R", cf in LEX.pronunciation_variants(poor)
              and _non_rhotic_of(cf) in LEX.pronunciation_variants(poor),
              f"{poor}: want {' '.join(cf)}; " + " | ".join(readings(poor)))
    if sure:
        check("cure-force: a second drawn CURE word gains the FORCE vowel",
              gains(sure, "AO"), f"{sure}: " + " | ".join(readings(sure)))
    if cure:
        check("cure-force: a drawn CURE word after Y keeps CURE only",
              not gains(cure, "AO"), f"{cure}: " + " | ".join(readings(cure)))
    # 2026-12-10: ~~raised PRICE write, price, life / ride, prize, my; raised
    # MOUTH house, about, out / loud, how, town~~ -- drawn. Raising as stated
    # (AY or AW straight before a voiceless consonant) agrees with the
    # lexicon on all 12648 end words. In the whole dictionary it disagrees on
    # 18 words with HH after the vowel (diehard, myhand), which no line ends
    # on: the program's set (`_VOICELESS_AFTER_PRICE`) leaves HH out.
    for name, base, new, tag in (("raised PRICE", "AY", "UI", "price"),
                                 ("raised MOUTH", "AW", "OU", "mouth")):
        def raised(w, b=base):
            return any(ph[i].rstrip("012") == b and ph[i + 1] in VOICELESS
                       for ph in raw[w] for i in range(len(ph) - 1))

        def has(w, b=base):
            return any(p.rstrip("012") == b for ph in raw[w] for p in ph)
        drawn_rule_words(name, new, tag, (
            ("before a voiceless consonant", True, lambda w, r=raised: w.isalpha() and r(w)),
            ("not before one", False, lambda w, r=raised, h=has: w.isalpha() and h(w)
             and not r(w))))
    # 2026-12-10: ~~hoarse, four, more, door, board / horse, for, north,
    # short; lot, bother, hot, watch / father, spa, calm, car; toe, nose,
    # boat, no / tow, know, grow, snow; pane, made, name / pain, maid, day,
    # they; dew, threw, new, feud / do, through, blue, food~~ -- drawn.
    # 2026-12-11: ~~a drawn word of each kind, chosen on the rules' letters
    # typed here~~ -- EVERY word of each rule's domain, the letters read from
    # the program: the declared table `_SPELLED_ALTERNATES` (lot, toe, pane,
    # meat, dew) and `_FORCE_SPELLINGS`. The domain is every alphabetic word
    # with one raw reading whose vowel letters are one group
    # (`_aligned_group`) and whose one vowel is the rule's (FORCE: an AO
    # before a coda R, the rule's stated place); a word spelled the rule's
    # way gains its vowel, one with the same vowel spelled otherwise does
    # not. Each rule reads the raw reading as the program respells it first
    # (`_respelled`: "respelled in place, then every alternate",
    # `derive_accent_readings`).
    # REPINNED 2026-12-11: ~~KEPT TYPED (2026-12-10, STUCK): meat, sea, beat /
    # meet, see, field, me, because MEAT as stated disagreed with the lexicon
    # on 8 words whose IY the NEAR respelling takes first~~ -- that order is
    # the program's declared one above, not a clause found by looking, and
    # MEAT is now the table's own row like the others.
    one_vowel = {}
    for w, rs in raw.items():
        g = w.isalpha() and len(rs) == 1 and _aligned_group(w)
        if g:
            base = _respelled(rs[0])
            at = [i for i, p in enumerate(base) if vowel(p)]
            if len(at) == 1:
                one_vowel[w] = (g, at[0], base)
    spelled = [(name, old, new, _spelled_test(name))
               for name, old, _, new in L._SPELLED_ALTERNATES]
    spelled.append(("force", "AO", "OA", lambda w, g, vi, base: any(
        t in w for t in L._FORCE_SPELLINGS)))
    for name, old, new, test in spelled:
        domain = {w: v for w, v in one_vowel.items()
                  if v[2][v[1]].rstrip("012") == old
                  and (name != "force" or _coda_r_after(v[2], {"AO"}))}
        yes = sorted(w for w, v in domain.items() if test(w, *v))
        no = sorted(set(domain) - set(yes))
        miss = [w for w in yes if not gains(w, new)]
        stray = [w for w in no if gains(w, new)]
        check(f"spelled rule {name}: every word of its domain spelled for the "
              f"rule gains {new}", bool(yes) and not miss,
              f"{len(yes)} words; {len(miss)} do not: {miss[:5]}")
        check(f"spelled rule {name}: every word of its domain spelled "
              f"otherwise does not gain {new}", bool(no) and not stray,
              f"{len(no)} words; {len(stray)} do: {stray[:5]}")
    for sym in ("AI", "EI", "UU", "EO", "AU", "II", "UO", "IO", "UE", "OI"):
        check(f"symbol-only {sym}: in the inventory, written by no rule",
              sym in L.VOWELS and not any(L._base(ph) == sym for ps in LEX.entries.values()
                                          for p in ps for ph in p))


# ---------------------------------------------------------------------------
# 3. PROVENANCE, SYLLABLE COUNT, AND THE PRE-BATCH SCHEME
# ---------------------------------------------------------------------------

def test_provenance_and_shape():
    print("\n3. Provenance, syllable count, and the pre-batch scheme")
    # 2026-12-10: ~~here (HH IA1 R, HH IY1 R) and car (K AA1 R), typed~~ --
    # a drawn NEAR word (one raw reading; IH or IY before a coda R, and no
    # other vowel the respellings read before one) and a drawn word whose
    # one raw reading no respelling touches. The respelled reading is the
    # raw one with IA for that vowel, as the rule states (section 2 measured
    # it exact).
    raw = raw_readings()
    others = {"EH", "AE", "EY", "UH", "UW"}

    def near_only(w):
        rs = raw.get(w, ())
        return (w.isalpha() and len(rs) == 1 and _coda_r_after(rs[0], {"IH", "IY"})
                and not _coda_r_after(rs[0], others))
    near = drawn_word("provenance/near", near_only)
    plain = drawn_word("provenance/untouched", lambda w: w.isalpha()
                       and len(raw.get(w, ())) == 1
                       and not _coda_r_after(raw[w][0], others | {"IH", "IY"}))
    if not (near and plain):
        return
    near_raw = raw[near][0]
    respelled = [("IA" + p[2:]) if p[:2] in ("IH", "IY") and p[-1].isdigit()
                 and near_raw[i + 1:i + 2] == ["R"]
                 and not any(q[-1].isdigit() for q in near_raw[i + 2:i + 3]) else p
                 for i, p in enumerate(near_raw)]
    as_it_was = LEX.pronunciation_variants(near)
    check("a respelled reading is credited to its rule, never to CMUdict",
          LEX.reading_source(near, respelled) == "rule:near",
          f"{near}: {' '.join(respelled)} -> {LEX.reading_source(near, respelled)}")
    # 2026-12-10: ~~poor, P AO1 R~~ -- a drawn CURE word (one raw reading, not
    # after Y, no other respelled vowel) and its FORCE reading by the rule.
    poor = drawn_word("provenance/cure", lambda w: w.isalpha() and len(raw.get(w, ())) == 1
                      and any(not (i and raw[w][0][i - 1] == "Y")
                              for i in _cure_vowels(raw[w][0]))
                      and not _coda_r_after(raw[w][0], RESPELLED - {"UH", "UW"}))
    if poor:
        cf = _cure_force_of(raw[poor][0])
        check("an alternate is credited to its rule",
              LEX.reading_source(poor, cf) == "rule:cure-force",
              f"{poor}: {' '.join(cf)} -> {LEX.reading_source(poor, cf)}")
    check("an untouched CMUdict reading is credited to CMUdict",
          LEX.reading_source(plain, raw[plain][0]) == "cmudict", plain)
    check("CMUdict's own respelled reading still validates as a dictionary choice",
          near_raw in LEX.dictionary_readings(near), near)
    # REPINNED 2026-11-21 (bug-hunt finding 10): ~~every derived reading
    # keeps a CMUdict reading's syllable count~~ -- smoothing is the one rule
    # that drops a syllable on purpose (tire T AY1 ER0 -> T AY1 R), so the
    # invariant now holds for every OTHER rule, and a smoothed reading is
    # exactly one syllable shorter than a CMUdict reading of its word.
    bad, smooth_bad, smoothed = [], [], 0
    for (word, phones), rule in LEX.reading_rules.items():
        n = sum(1 for ph in phones if L._is_vowel(ph))
        counts = {sum(1 for ph in p if L._is_vowel(ph))
                  for p in LEX.cmu_raw_entries.get(word, ())}
        if rule.startswith("smoothing"):
            smoothed += 1
            if n + 1 not in counts and n not in counts:
                smooth_bad.append((word, rule))
        elif n not in counts:
            bad.append((word, rule))
    check("every derived reading but smoothing keeps a CMUdict reading's "
          "syllable count", not bad, str(bad[:5]))
    check("a smoothed reading is one syllable short of a CMUdict reading",
          smoothed > 300 and not smooth_bad, f"{smoothed} smoothed; "
          f"{smooth_bad[:5]}")
    check("no word is added: the derived lexicon has CMUdict's keys",
          set(LEX.entries) == set(V1.entries))
    check("v1 replays the pre-batch dictionary: a NEAR word reads its raw "
          "reading only", V1.pronunciation_variants(near) == [near_raw], near)
    down, up = LEX.with_reader_scheme("v1"), V1.with_reader_scheme("v2")
    check("a v1 view of a v2 lexicon replays CMUdict as shipped",
          down.entries == V1.entries and not down.reading_rules)
    check("a v2 view of a v1 lexicon carries the accent readings",
          up.entries == LEX.entries and up.reading_rules == LEX.reading_rules)
    # ~~[["HH", "IA1", "R"], ["HH", "IA1"]] for here~~ (2026-12-10): the
    # drawn NEAR word's readings, taken before the views were made.
    check("making a view leaves the lexicon it was made from as it was",
          LEX.pronunciation_variants(near) == as_it_was
          and respelled in as_it_was, near)
    # 2026-12-10: ~~thirty-one and TH EU1 D IY0 W AH2 N, typed~~ -- a v1
    # supplement row drawn by seed from the shipped file, read with csv: one
    # whose reading holds a stressed ER and no other R. Its non-rhotic reading
    # is that ER read EU, as the rule states.
    import csv
    import random
    from quality import corpus_lines as CL
    from quality.lexicon_supplement import SupplementedLexicon
    with open(os.path.join(HERE, "..", "data", "lexicon_supplement.tsv"),
              newline="", encoding="utf-8") as fh:
        rows = [r for r in csv.DictReader(
            (line for line in fh if line.strip() and not line.startswith("#")),
            delimiter="\t", quoting=csv.QUOTE_NONE)
            if sum(p.rstrip("012") in ("ER", "R") for p in r["phones"].split()) == 1
            and any(p in ("ER1", "ER2") for p in r["phones"].split())]
    if not rows:
        check("PREMISE: a v1 supplement row holds a stressed ER", False)
        return
    row = random.Random(f"{CL.seed()}/inventory/supplement-row").choice(
        sorted(rows, key=lambda r: (r["word"], r["phones"])))
    eu = [("EU" + p[2:]) if p in ("ER1", "ER2") else p for p in row["phones"].split()]
    sup = SupplementedLexicon(version="v2")
    check("a supplemented lexicon's v1 view drops the rows' accent readings too",
          eu in sup.pronunciation_variants(row["word"])
          and eu not in sup.with_reader_scheme("v1").pronunciation_variants(row["word"]),
          f"{row['word']}: {' '.join(eu)}")


# ---------------------------------------------------------------------------
# 4. THE OWNER'S RULINGS AT THE COARSE GRADE, UNDER ANY READING
# ---------------------------------------------------------------------------

def test_the_rulings_hold_under_any_reading():
    print("\n4. The rulings, at the coarse grade, under any reading (rule 5)")
    from quality import corpus_lines as CL
    raw = raw_readings()
    # 2026-12-10: ~~here/near, here/see, here/his, there/head,
    # poor/sure/tour, car/spa, horse/hoarse~~ -- drawn
    # one-syllable words with one raw reading, each chosen on its raw rime
    # (and, for FORCE and LOT, on the rule's stated letters): the answer is
    # the ruling's, read off the raw vowels.
    near_iy = drawn_word("rulings/near-iy", one_syllable(lambda r: r == ["IY1", "R"]))
    near_ih = drawn_word("rulings/near-ih", one_syllable(lambda r: r == ["IH1", "R"]))
    fleece = drawn_word("rulings/fleece", one_syllable(lambda r: r[0] == "IY1" and "R" not in r))
    kit = drawn_word("rulings/kit", one_syllable(lambda r: r[0] == "IH1" and "R" not in r))
    square = drawn_word("rulings/square", one_syllable(lambda r: r[0] == "EH1" and r[1:2] == ["R"]))
    dress = drawn_word("rulings/dress", one_syllable(lambda r: r[0] == "EH1" and "R" not in r))
    cure = drawn_pair("rulings/cure", one_syllable(lambda r: r[0] in ("UH1", "UW1")
                                                   and r[1:2] == ["R"]))
    start = drawn_word("rulings/start", one_syllable(lambda r: r == ["AA1", "R"]))
    # Open PALM words end lines in 48 files; the narrow pools below take a
    # lower floor rather than a wider class.
    palm = drawn_word("rulings/palm", one_syllable(lambda r: r == ["AA1"]), min_files=1)

    def respelled_mate(tag, word, test):
        """A word with `word`'s raw rime that the spelled rule's letters
        `test` set apart from it."""
        key = CL.end_key(word, "rhyme")
        return drawn_word(tag, lambda w: one_syllable(lambda r: True)(w)
                          and CL.end_key(w, "rhyme") == key and test(w) != test(word),
                          min_files=1)
    # 2026-12-11: ~~the FORCE letters typed here~~ -- the program's own
    # (`_FORCE_SPELLINGS`).
    force_spelled = lambda w: any(t in w for t in L._FORCE_SPELLINGS)  # noqa: E731
    hoarse = drawn_word("rulings/force", lambda w: force_spelled(w) and one_syllable(
        lambda r: r[0] == "AO1" and r[1:2] == ["R"])(w))
    horse = hoarse and respelled_mate("rulings/north", hoarse, force_spelled)
    shared = {"RHYME", "ASSONANCE"}
    if near_iy and near_ih:
        check("a NEAR word on IY and one on IH rhyme (both read IA)",
              "RHYME" in any_reading(near_iy, near_ih), f"{near_iy}/{near_ih}")
    if near_iy and fleece:
        check("a NEAR word and a FLEECE word share no vowel (NEAR is its own sound)",
              not shared & any_reading(near_iy, fleece), f"{near_iy}/{fleece}")
    if near_ih and kit:
        check("a NEAR word and a KIT word share no vowel",
              not shared & any_reading(near_ih, kit), f"{near_ih}/{kit}")
    if square and dress:
        check("a SQUARE word and a DRESS word share no vowel (SQUARE)",
              not shared & any_reading(square, dress), f"{square}/{dress}")
    if cure:
        check("two CURE words rhyme (CURE)", "RHYME" in any_reading(*cure), str(cure))
    # 2026-12-10: ~~poor/more~~ -- a drawn one-syllable CURE word (not after
    # Y) and a FORCE-vowel word drawn on the same rime with AO1 for its vowel:
    # the cure-force reading (measured exact) rhymes them.
    cure_mono = drawn_word("rulings/cure-force", lambda w: one_syllable(
        lambda r: r[0] in ("UH1", "UW1") and r[1:2] == ["R"])(w)
        and all(i and raw[w][0][i - 1] != "Y" for i in _cure_vowels(raw[w][0])))
    more = cure_mono and drawn_word("rulings/cure-force-mate", one_syllable(
        lambda r, t=raw_rime(cure_mono)[1:]: r[0] == "AO1" and r[1:] == t), min_files=1)
    if cure_mono and more:
        check("a CURE word and a FORCE-vowel word rhyme through the CURE word's "
              "FORCE reading", "RHYME" in any_reading(cure_mono, more),
              f"{cure_mono}/{more}")
    if start and palm:
        check("a START word and a PALM word rhyme through the non-rhotic reading",
              "RHYME" in any_reading(start, palm), f"{start}/{palm}")
    if hoarse and horse:
        check("FORCE and NORTH spellings of one raw rime still rhyme (the General "
              "American reading stays)", "RHYME" in any_reading(hoarse, horse),
              f"{hoarse}/{horse}")
    # REPINNED 2026-12-11: ~~KEPT TYPED (2026-12-10, STUCK): father/bother,
    # because a drawn one-syllable LOT word found no PALM-spelled word on its
    # raw rime at any line end~~ -- every raw rime in the dictionary on a
    # stressed AA1 that holds both a word LOT-spelled at that vowel and a word
    # spelled otherwise there (the program's own letter test, the `lot` row of
    # `_SPELLED_ALTERNATES`, read on `_letters`; a word whose letters do not
    # line up is one the rule writes nothing for), one raw reading each. The
    # first word of each kind, in spelling order, must still rhyme: the LOT
    # reading is an alternate, and the General American reading stays.
    lot_test = _spelled_test("lot")
    rimes = {}
    for w, rs in raw.items():
        if not (w.isalpha() and len(rs) == 1):
            continue
        ones = [i for i, p in enumerate(rs[0]) if p.endswith("1")]
        if not ones or rs[0][ones[-1]] != "AA1":
            continue
        base = _respelled(rs[0])
        letters = _letters(w, base)
        lot = bool(letters) and lot_test(w, letters[ones[-1]], ones[-1], base)
        rimes.setdefault(tuple(rs[0][ones[-1]:]), ([], []))[0 if lot else 1].append(w)
    mixed = sorted((min(a), min(b)) for a, b in rimes.values() if a and b)
    split = [p for p in mixed if "RHYME" not in any_reading(*p)]
    check("in every raw AA1 rime with a LOT-spelled word and one spelled "
          "otherwise, the two still rhyme", bool(mixed) and not split,
          f"{len(mixed)} rimes; {len(split)} split: {split[:5]}")


# ---------------------------------------------------------------------------
# 5. ONE SPEAKER SINGS BOTH WORDS: READINGS PAIR WITHIN AN ACCENT
# ---------------------------------------------------------------------------

def test_readings_pair_within_an_accent():
    print("\n5. Readings pair within an accent, never one rhotic with one not")
    from quality.rhyme_types import coarse_relation_consensus as consensus
    from quality import corpus_lines as CL
    raw = raw_readings()
    # 2026-12-10: ~~car/far, car/spa and toe/tow, with their phones typed~~.
    # A drawn START rhyme pair (one raw reading each, AA1 before a coda R,
    # as car/far): its rhotic reading is the raw phones, its non-rhotic one
    # the raw phones without the coda R (the rule as stated). The untouched
    # word is drawn on phones no accent rule reads (`ACCENT_RULE_INPUTS`), the
    # accented word on the toe rule's OW, each reading of it the lexicon's.
    start = drawn_pair("accent/start", one_syllable(
        lambda r: r[0] == "AA1" and "R" in r[1:]))
    untouched = drawn_word("accent/untouched", lambda w: one_syllable(
        lambda r: True)(w) and not any(p.rstrip("012") in ACCENT_RULE_INPUTS
                                       for p in raw[w][0]))
    goat = drawn_word("accent/goat-word", one_syllable(lambda r: r[0] == "OW1"))
    if not (start and untouched and goat):
        return
    car, far = start
    rhotic = {w: raw[w][0] for w in start}
    plain_r = {w: [p for p in raw[w][0] if p != "R"] for w in start}
    pair_words = f"{car}/{far}"
    check("a rhotic reading with a non-rhotic one is not one speaker",
          not L.accents_agree([(LEX, car, rhotic[car]), (LEX, far, plain_r[far])]),
          pair_words)
    check("a word the rule never touches agrees with either answer",
          L.accents_agree([(LEX, car, plain_r[car]), (LEX, untouched, raw[untouched][0])])
          and L.accents_agree([(LEX, car, rhotic[car]), (LEX, untouched, raw[untouched][0])])
          and all(L.accents_agree([(LEX, goat, p), (LEX, untouched, raw[untouched][0])])
                  for p in LEX.pronunciation_variants(goat)),
          f"{car} / {goat} {readings(goat)} with {untouched}")
    # A PINNED occurrence keeps its word's accent choices visible (3PO
    # 6515014871): its view narrows `entries` to the chosen reading, but the
    # rules that bear on the word come from the whole lexicon.

    def ending(word, tag, avoid=()):
        def eligible(text):
            words = CL.words_of(text)
            return (words and words[-1] == word
                    and all(w.isalpha() and w in raw for w in words)
                    and not (set(words[:-1]) & ({word} | set(avoid))))
        try:
            row = CL.draw(1, "inventory/accent/" + tag, where=eligible, min_files=1)[0]
        except CL.PoolTooSmall as error:
            check(f"PREMISE: a sung line ends on the drawn word ({tag})", False,
                  f"{word}: {error}")
            return None
        return " ".join(CL.words_of(row["line"]))

    line = ending(car, "pinned", start)
    partner = ending(far, "partner", start)
    if not (line and partner):
        return
    at = len(line.split())
    pinned = Lexicon(pronunciations=[{"line": line, "token": at, "word": car,
                                      "phones": rhotic[car],
                                      "basis": "dictionary",
                                      # 2026-12-11: ~~a typed note~~ -- the
                                      # program's own label for the reading.
                                      "source": LEX.reading_source(car, rhotic[car])}])
    view = pinned.for_line(line).for_token(at - 1)
    check("a pinned view narrows the word to its one chosen reading",
          view.entries.get(car) == [rhotic[car]], line)
    check("a pinned rhotic reading does not pair with a non-rhotic one",
          not L.accents_agree([(view, car, rhotic[car]),
                               (LEX, far, plain_r[far])]), pair_words)
    check("a pinned rhotic reading pairs with a rhotic one",
          L.accents_agree([(view, car, rhotic[car]),
                           (LEX, far, rhotic[far])]), pair_words)
    from quality import relations as R
    from quality import phonology as PH
    st = R.build_stream([line, partner], PH.get("eng").__class__(lexicon=pinned),
                        declaration={"language": "eng"})
    tok = {w.lower(): (li, ti) for li, toks in enumerate(st.lexical_tokens)
           for ti, w in enumerate(toks)}
    combos, _ = R.reading_combos(st, {tok[car], tok[far]})
    check("the any-reading search keeps a pinned token in the accent check",
          bool(combos) and all(
              list(c[tok[far]][2]) != plain_r[far] for c in combos),
          str([c.get(tok[far]) for c in combos or []]))
    check("...and still offers the partner's rhotic reading beside the pinned one",
          any(list(c[tok[far]][2]) == rhotic[far] for c in combos or []))
    from quality.rhyme_types import coarse_relation_consensus as consensus
    check("a collision with a reading pinned rhotic still holds (consensus, "
          "every reading)",
          consensus(pinned, line, partner, DECL,
                    min_score=L.THETA_COLLISION, quantifier="all") is True,
          (line, partner))
    # Preserve the accent-sensitive end pairs, including identical endings,
    # while drawing the surrounding text from the English corpus.
    # 2026-12-10: ~~stairs/stairs, go/so, floor/door, bird/word~~ -- one
    # drawn case per rule, chosen on raw phones and spelling alone: the same
    # SQUARE word twice (EH1 before a coda R), an open GOAT pair (OW1), a
    # FORCE pair (AO1 before R) and a NURSE pair (ER1). GOAT is drawn with
    # the same spelled rime: the toe and FORCE rules are DECIDED by spelling
    # (`_toe_test`, `_force`), so a pair spelled two ways is split
    # by design (know/woe, war/roar), not a collision every reading keeps.
    # A FORCE pair is therefore drawn on the FORCE spelling itself (the
    # rule's stated letters, `_FORCE_SPELLINGS`), which a shared spelled rime
    # does not catch on a word ending -ed (roared/warred).
    square = drawn_word("accent/square", one_syllable(
        lambda r: r[0] == "EH1" and "R" in r[1:]))

    def force_spelled(word):
        # 2026-12-11: ~~the FORCE letters typed here~~ -- the program's own.
        return any(t in word for t in L._FORCE_SPELLINGS)
    cases = {"identical SQUARE": (square, square) if square else None,
             "GOAT": drawn_pair("accent/goat", one_syllable(lambda r: r == ["OW1"]),
                                like_spelling=True),
             "FORCE": drawn_pair("accent/force", lambda w: force_spelled(w)
                                 and one_syllable(lambda r: r[0] == "AO1"
                                                  and "R" in r[1:])(w)),
             "NURSE": drawn_pair("accent/nurse", one_syllable(lambda r: r[0] == "ER1"))}
    pairs = [("START, one pinned", (line, partner))]
    for i, (kind, words) in enumerate(cases.items()):
        if words:
            a = ending(words[0], f"{i}-a", words)
            b = ending(words[1], f"{i}-b", words)
            if a and b:
                pairs.append((kind, (a, b)))
    for kind, (a, b) in pairs:
        check(f"a drawn {kind} end pair still collides under every reading "
              f"(a prohibition)",
              consensus(LEX, a, b, DECL, min_score=L.THETA_COLLISION,
                        quantifier="all") is True, f"{a!r} / {b!r}")
    # 2026-12-10: ~~lake/shake~~ -- a drawn pair of one-syllable FACE words
    # (raw EY1) spelled alike, one raw reading each.
    # 2026-12-11: ~~spelled -aCe, a pattern typed here~~ -- spelled for the
    # pane rule by the program's own letter test (the `pane` row of
    # `_SPELLED_ALTERNATES`, on the one vowel group `_aligned_group` finds).
    pane_name, pane_old, _, pane_new = next(
        r for r in L._SPELLED_ALTERNATES if r[0] == "pane")
    pane_test = _spelled_test(pane_name)
    lake = drawn_pair("accent/pane", lambda w: one_syllable(
        lambda r: r[0] == pane_old + "1")(w) and pane_test(
            w, _aligned_group(w) or (0, ""), None, raw[w][0]),
        like_spelling=True)
    # ~~"eye rhyme" not in the screen's schemas~~ -- that half could not
    # fail (2026-12-10): the screen refuses eye rhyme for want of an
    # orthographic surface (MISSING E-2), so it stands undecided on every
    # pair and is never listed. Rebuilt on what "together" says: each word
    # gains the reading the pane rule states (EY spelled a -> EE, computed
    # on its raw phones), and in that accent the two still rhyme.
    if lake:
        a, b = lake
        pane = {w: [(pane_new + p[2:]) if p[:2] == pane_old else p
                    for p in raw[w][0]] for w in lake}
        row = L.screen_pairs(list(lake))[0]
        in_pane = score(anchor(syllabify(pane[a])), anchor(syllabify(pane[b])),
                        DECL, a, b)["relations"]
        check("two words spelled for the pane rule take the pane reading "
              "together (and rhyme in it)",
              all(pane[w] in LEX.pronunciation_variants(w) for w in lake)
              and L.accents_agree([(LEX, a, pane[a]), (LEX, b, pane[b])])
              and "RHYME" in in_pane
              and "perfect rhyme" in row["schema_relations"],
              f"{lake}: {readings(a)} | {readings(b)}; {sorted(in_pane)}")
    from quality import structures as ST
    from quality import phonology as PH
    from quality import rhyme_types as RT
    # 2026-12-10: ~~go/no, here/near, go/near~~ -- the GOAT pair above (like
    # spelled), a NEAR pair whose raw vowels differ (IY1 R and IH1 R, which
    # the NEAR respelling reads alike, as here/near), and a drawn pair that
    # shares neither rhyme nor stressed vowel.
    near_iy = drawn_word("accent/near-iy", one_syllable(lambda r: r == ["IY1", "R"]))
    near_ih = drawn_word("accent/near-ih", one_syllable(lambda r: r == ["IH1", "R"]))
    none_pair = CL.draw_word_pairs(1, "inventory/accent/none", relation="none",
                                   where=one_syllable(lambda r: True))[0]
    goat_pair = cases["GOAT"]
    if near_iy and near_ih and goat_pair:
        check("a declared structure is judged over whole readings",
              ST.judge("perfect-rhyme", *goat_pair) is True
              and ST.judge("perfect-rhyme", near_iy, near_ih) is True
              and ST.judge("perfect-rhyme", *none_pair) is False,
              f"{goat_pair}, {near_iy}/{near_ih}, {none_pair}")
    def single_stress(word):
        readings = LEX.entries.get(word, ())
        return bool(readings) and all(
            [p[-1] for p in row if p[-1].isdigit()] == ["1"] for row in readings)
    a, b = CL.draw_word_pairs(1, "inventory/masculine", where=single_stress)[0]
    names, _ = RT.names_at(a, b, PH.get("eng"), "end")
    check("the two stressed monosyllables are named a masculine rhyme at the line end",
          "masculine rhyme" in names, str(names))
    # 2026-12-10: ~~gates, named / pains~~ -- drawn one-syllable FACE words
    # (one raw reading, EY1): one spelled a + consonants + silent -es and one
    # + -ed gain the pane vowel; one spelled ai and ending -s does not. The
    # pane rule as stated, with its silent-e clause, agreed with the lexicon
    # on every such word (section 2).
    # 2026-12-11: ~~the spellings typed as patterns here~~ -- the endings are
    # the program's (`_SILENT_E_ENDINGS`) and the letters the pane rule's:
    # for each ending but the empty one, a drawn FACE word of one vowel group
    # the pane rule passes, then an e, then that ending, gains the pane vowel;
    # a drawn FACE word ending so whose one vowel group the pane rule does not
    # pass does not.
    face = lambda test: lambda w: (one_syllable(  # noqa: E731
        lambda r: r[0] == pane_old + "1")(w) and test(w))

    def silent_e_before(ending):
        def where(w):
            groups = [(m.start(), m.group()) for m in L._VOWEL_GROUPS.finditer(w)]
            return (len(groups) == 2 and groups[1][1] == "e"
                    and w[groups[1][0] + 1:] == ending
                    and pane_test(w, groups[0], None, None))
        return face(where)

    def spelled_otherwise(ending):
        return face(lambda w: w.endswith(ending) and _aligned_group(w) is not None
                    and not pane_test(w, _aligned_group(w), None, None))
    endings = [e for e in L._SILENT_E_ENDINGS if e]
    kept = [drawn_word("silent-e/e" + e, silent_e_before(e), min_files=1)
            for e in endings]
    other = [drawn_word("silent-e/otherwise-" + e, spelled_otherwise(e), min_files=1)
             for e in endings]
    if all(kept) and all(other):
        check("a silent e before a final s or d is set aside",
              bool(endings) and all(gains(w, pane_new) for w in kept)
              and not any(gains(w, pane_new) for w in other),
              f"{kept} / {other}")
    # A line pair whose words hold so many readings that varying every one
    # exceeds the search cap was refused. General consonance reads consonants
    # only, so only the words whose readings differ there (a coda R or none)
    # are varied, and the pair is judged.
    # 2026-12-11: ~~we carry the morning to the light / ... to the road,
    # typed~~ -- drawn. (The pair once came from the connector's scaffold in
    # mcp/test.mjs, whose lines are drawn now.) A sung line is drawn, and its
    # partner is the same line with its last word swapped for a drawn
    # line-end word. Each end word holds, in every raw reading, a consonant
    # other than R that no raw reading of any word of the other line holds;
    # the accent rules change only vowels and R (the comment above
    # `lyric_harness.ACCENT_RULES`), so under every reading neither line's
    # consonants are a subsequence of the other's: the answer is False.
    # PREMISES. The program's stated M-324 rule (`resolve_line_pair`: a
    # False stands only when the readings of another syllable count are
    # searched too, and those are searched over every word): every word has
    # one raw syllable count and no input of smoothing, the one rule that
    # drops a syllable (AY or AW straight before ER0). And the check's own
    # reason: on the merged stream the pair is undecided, varying every
    # undecided word exceeds `READING_COMBO_CAP`, and varying those that
    # differ in consonants does not. The first drawn candidate that meets
    # them is the pair.
    from quality import relations as R
    vowel = lambda p: p[-1].isdigit()  # noqa: E731

    def kept_consonants(w):
        return set.intersection(*({p for p in ph if not vowel(p) and p != "R"}
                                  for ph in raw[w]))

    def consonants(words):
        return {p for w in words for ph in raw[w] for p in ph if not vowel(p)}

    def one_shape(w):
        return (w.isalpha() and w in raw
                and len({sum(map(vowel, ph)) for ph in raw[w]}) == 1
                and not any(ph[i][:2] in ("AY", "AW") and ph[i + 1] == "ER0"
                            for ph in raw[w] for i in range(len(ph) - 1)))

    def carrier(text):
        ws = CL.words_of(text)
        if not (ws and len(ws) <= 9 and all(one_shape(w) for w in ws)
                and kept_consonants(ws[-1])):
            return False
        # Selection only (the premises below decide): many words with more
        # than one reading, and a coda R before the last word.
        many = 1
        for w in ws:
            many *= len(raw[w]) * (1 + any(p.rstrip("012") in ACCENT_RULE_INPUTS
                                           for ph in raw[w] for p in ph))
        return many > R.READING_COMBO_CAP and any(
            _coda_r_after(ph, {p.rstrip("012") for p in ph if vowel(p)})
            for w in ws[:-1] for ph in raw[w])
    pc = R.schema_named("parechesis / general consonance")
    found = None
    for i, row in enumerate(CL.draw(8, "inventory/consonance/line", where=carrier)):
        ws = CL.words_of(row["line"])
        try:
            swap = CL.draw_words(1, f"inventory/consonance/swap/{i}", where=lambda v, ws=ws: (
                one_shape(v) and v not in ws
                and bool(kept_consonants(v) - consonants(ws))
                and bool(kept_consonants(ws[-1]) - consonants(ws[:-1] + [v]))))[0]["word"]
        except CL.PoolTooSmall:
            continue
        pair = [" ".join(ws), " ".join(ws[:-1] + [swap])]
        mk = lambda ph, pair=pair: R.build_stream(  # noqa: E731
            pair, ph, declaration={"language": "eng"}, stanzas=False)
        st = mk(PH.get("eng"))
        causes = {}
        got = R.line_pairs_for(pc, st, keep_refusal=True, requested_pairs={(1, 2)},
                               causes=causes)
        every = set(causes.get((1, 2), ()))
        narrow = R._narrow_tokens(st, every, R.schema_read_fields(pc))
        if (not isinstance(got, R.Refusal) and got.verdict((1, 2)) is None
                and every and R.reading_combos(st, every)[1] is False
                and narrow and R.reading_combos(st, narrow)[1] is True):
            found = pair, mk
            break
    check("PREMISE: a drawn line pair is undecided on the merged stream, past "
          "the search cap over every word and within it over the words that "
          "differ in consonants", found is not None)
    if found:
        pair, mk = found
        check("a whole-line consonance pair varies only the words that differ in consonants",
              R.schema_read_fields(pc) == ("onset", "coda")
              and R.resolve_line_pair(pc, mk(PH.get("eng")), (1, 2),
                                      R.cached_builder(mk))[0] is False, str(pair))
    check("a rhyme schema still reads every field (perfect rhyme)",
          R.schema_read_fields(R.schema_named("perfect rhyme"))
          == ("onset", "nucleus", "coda", "prominence"))


# ---------------------------------------------------------------------------
# 6. EVERY LISTING REPORTS THE RULE-5 ANSWER, NOT THE DEFINITE SUBSET
# ---------------------------------------------------------------------------

#: ~~`MAIN_LISTS`~~ (deleted 2026-12-10): what main (94ac9c2cc, before the
#: accent readings) listed for eight TYPED line pairs at their end words,
#: measured 2026-10-30 -- a frozen record two of whose eight entries
#: (price/nice, cot/lot: two schemas each) could not catch the bug this
#: section exists for. Rebuilt as the rule it stood for: under the readings
#: the end words gain an APPENDED alternate (raising, the non-rhotic r, LOT),
#: the merged nucleus reads undecided, and every listing that read only the
#: definite set dropped all but consonance (M-322 items 5 and 8). Under
#: standing rule 5 each schema still holds under one whole reading, so on a
#: drawn pair of each case the listing under the current scheme holds every
#: schema the pre-batch scheme (v1: CMUdict as shipped, no accent readings)
#: lists, but the named exemptions below. Each word has ONE raw reading, so
#: the v1 listing is itself decided.
#: LOT is drawn on the rule's stated letters too (an `o`, or an `a` after w
#: or qu, as one vowel group): an AA1 word spelled otherwise (spa, calm) gains
#: no alternate, so on it the definite set is the listing and the check could
#: not go red.
#: 2026-12-11: ~~those letters typed here~~ -- the program's own letter test,
#: the `lot` row of `_SPELLED_ALTERNATES`, on the word's one raw reading.
def _lot_spelled(word):
    g = _aligned_group(word)
    ph = raw_readings()[word][0]
    return g is not None and _spelled_test("lot")(
        word, g, next(i for i, p in enumerate(ph) if p[-1].isdigit()), ph)


ACCENT_CASES = (
    ("raised PRICE", lambda r: r[0] == "AY1" and len(r) > 1 and r[1] in VOICELESS, None),
    ("raised MOUTH", lambda r: r[0] == "AW1" and len(r) > 1 and r[1] in VOICELESS, None),
    ("non-rhotic START", lambda r: r[0] == "AA1" and "R" in r[1:], None),
    ("LOT", lambda r: r[0] == "AA1" and "R" not in r[1:], _lot_spelled),
)

#: ~~`EXEMPT_VOWEL_CHANGED` = here/see~~ (deleted 2026-12-10 with the typed
#: record it exempted: no drawn case above changes a vowel). The NEAR ruling
#: it named -- `here` no longer shares see's vowel -- is held at the coarse
#: grade in section 4.

#: RULED OUT, named: `mosaic rhyme` (2026-10-31, `MISSING.md` M-311 F1, R2's
#: ruling #637 6545559338 / 6545666653). Main listed it on every one of the six
#: one-syllable end rhymes its record held, because the old rule excluded the overhang:
#: any end rhyme with a word before it passed. Under the ruled rule the members
#: are equal in syllables from the anchor and neither crosses a word boundary
#: here, so the schema does not hold -- the ruling's target, not a loss.
RULED_OUT = {"mosaic rhyme"}

#: REMOVED, named: `trite rhyme` (2026-11-22, the owner's ruling that the 30
#: declared trite pairs come out everywhere). Main listed it on night/light
#: because that pair was on the list; the schema is gone from the registry,
#: so no listing can hold it -- the ruling's target, not a loss.
REMOVED = {"trite rhyme"}

#: 2026-10-30: the G1 carve-out (`G1_MASKED`) is gone. `relations._bucket_key`
#: (M-322 item 4) keyed mosaic rhyme's free run on its FIRST syllable while
#: flush_right compares the LAST, so main found mosaic rhyme only where a
#: function word in the run had two readings and the key was a wildcard. The
#: key now sits at the last unit, so every listing below holds it outright.
#: 2026-12-11: no longer so -- since M-311 mosaic rhyme has no bucket key
#: at all; see the note at the drawn mosaic in the test below.


def test_listings_report_every_schema_some_reading_holds():
    print("\n6. Every listing reports the schemas some whole reading holds")
    from quality import relations as R
    from quality import phonology as PH
    from quality.phonology.eng import English
    eng = PH.get("eng")
    eng_v1 = English(lexicon=Lexicon(reader_scheme="v1"), reader_scheme="v1")
    raw = raw_readings()

    def listed(a, b, phon=eng):
        w = R.whole_vocabulary_pairs([a, b], phon, requested_pairs={(1, 2)},
                                     bound={(1, 2): (-1, -1)}).listed()
        return set(w.get((1, 2), ())), set(w.undecided.get((1, 2), ())), w

    from quality.fixtures import drawn_blueprints as DB
    carriers = DB.meter_words(6, "1", "inventory/listing-carriers")
    def pair(index, left, right):
        return [carriers[index] + " " + left, carriers[index + 1] + " " + right]
    drawn = {}
    for kind, test, spelled in ACCENT_CASES:
        words = drawn_pair("listing/" + kind, lambda w, t=test, sp=spelled:
                           one_syllable(t)(w) and (sp is None or sp(w)))
        if not words:
            continue
        lines = drawn[kind] = pair(0, *words)
        old, _, _ = listed(*lines, phon=eng_v1)
        held, _, _ = listed(*lines)
        check(f"PREMISE: the pre-batch scheme lists perfect rhyme for the drawn "
              f"{kind} pair (their raw rimes are one)", "perfect rhyme" in old,
              f"{lines}: {sorted(old)}")
        # REPINNED 2026-11-22: ~~"(but the ruled-out mosaic)"~~ — and but
        # the removed `trite rhyme`, which no listing may hold now.
        lost = old - held - RULED_OUT - REMOVED
        check(f"a drawn {kind} pair lists every schema the pre-batch scheme "
              f"lists (but the ruled-out mosaic and the removed trite rhyme)",
              not lost and not (held & (RULED_OUT | REMOVED)),
              f"{lines}: lost {sorted(lost)}; held {sorted(held)}")
    if "raised PRICE" not in drawn:
        return
    # 2026-12-10: ~~night/light, the historical lines~~ -- the drawn raised
    # PRICE pair. The readings perfect rhyme holds under are the two words'
    # raw CMUdict readings (each word has one).
    lines = drawn["raised PRICE"]
    a, b = (line.split()[-1] for line in lines)
    held, open_, w = listed(*lines)
    check("a drawn raised pair names the readings perfect rhyme holds under",
          w.readings.get((1, 2), {}).get("perfect rhyme")
          == [f"{a} = {' '.join(raw[a][0])}", f"{b} = {' '.join(raw[b][0])}"],
          str(w.readings.get((1, 2), {}).get("perfect rhyme")))
    # ~~"...and a whole-song schema it did not resolve stays undecided, never
    # absent (chain rhyme (rap))"~~ -- dropped 2026-12-10: on drawn raised
    # pairs chain rhyme (rap) was undecided on 0 of 6, so whether it stays
    # undecided turned on the typed lines, and nothing outside the engine
    # says when it should.
    # 2026-12-10: ~~write/bright, and the definite result typed as
    # ["cluster consonance / skothending span", "consonance"]~~ -- the drawn
    # pair, and the property itself: making the listing changes nothing in
    # the definite result, which holds less than the listing does.
    raw0 = R.whole_vocabulary_pairs(lines, eng, requested_pairs={(1, 2)},
                                    bound={(1, 2): (-1, -1)})
    before = sorted(raw0.get((1, 2), ()))
    listing = set(raw0.listed().get((1, 2), ()))
    check("the listing leaves the definite result it was made from unchanged",
          sorted(raw0.get((1, 2), ())) == before and set(before) < listing,
          f"definite {before}; listed {sorted(listing)}")
    # 2026-10-30: was "absent here, as on main" -- G1's witness, now fixed.
    # 2026-10-31 (M-311 F1, R2's ruling): about ~ went out is a one-syllable
    # end rhyme, never a mosaic. M-325's INDEXING fix (the key at the run's
    # last unit) stands and is carried by a real mosaic, ~~`window ~ thin
    # dough`~~ (2026-12-11: a drawn one), whose run is keyed on its last
    # syllable.
    # 2026-12-11: the M-325 sentence above no longer holds; see the note at
    # the drawn mosaic below.
    # ~~"about/out is not a mosaic (R2's ruling)"~~ -- deleted 2026-12-10 as
    # a repeat: every drawn one-syllable pair above, raised MOUTH included,
    # is checked to hold no ruled-out mosaic.
    # DRAWN 2026-12-11: ~~KEPT TYPED (2026-12-10, STUCK): window ~ thin dough,
    # because a drawn mosaic whose phrase spelled the word's phones from the
    # stressed vowel missed where an R stood between the vowels~~ -- those
    # misses were the respelling rule as stated (an R that closes a syllable
    # is respelled, one that opens the next is not), so the phrase is now cut
    # where the word's own syllables are, and an R has the same place on both
    # sides. A drawn line-end word of two syllables, one raw reading, stressed
    # then unstressed (its last vowel not one the reduced-vowel quotient
    # merges, `quotients.REDUCED_VOWELS`), against two drawn line-end words of
    # one syllable: one with the rhyme of its first syllable and another
    # first sound, one sounding as its second syllable. The mosaic holds by
    # the rule as ruled (one phone string from the first vowel, across the
    # word boundary): the listing must name it.
    from quality import quotients as Q
    from quality import corpus_lines as CL
    ends = {w for ws in CL._end_words().values() for w in ws
            if w.isalpha() and len(raw.get(w, ())) == 1}
    by_sound, by_rime = {}, {}
    for w in ends:
        if CL.syllables(w) == 1:
            by_sound.setdefault(tuple(p.rstrip("012") for p in raw[w][0]), set()).add(w)
            by_rime.setdefault(CL.end_key(w, "rhyme"), set()).add(w)
    splits = {}
    for w in ends:
        units = syllabify(raw[w][0])
        if len(units) != 2 or [u["stress"] for u in units] != [1, 0]:
            continue
        first, last = units
        if last["nucleus"] in Q.REDUCED_VOWELS:
            continue
        mates = {v for v in by_rime.get((first["nucleus"], *first["coda"]), ())
                 if CL.initial_onset(v) != CL.initial_onset(w)}
        tail = (*last["onset"], last["nucleus"], *last["coda"])
        if mates and tail in by_sound:
            splits[w] = mates, by_sound[tail]
    try:
        whole = CL.draw_words(1, "inventory/mosaic/whole", where=splits.__contains__)[0]["word"]
        left, right = [CL.draw_words(1, "inventory/mosaic/" + tag, where=pool.__contains__,
                                     min_files=1)[0]["word"]
                       for tag, pool in zip(("first", "last"), splits[whole])]
    except CL.PoolTooSmall as error:
        check("PREMISE: a mosaic is drawn", False, str(error))
    else:
        # 2026-12-11: ~~"G1 fixed: ... from its last-syllable key"~~ -- since
        # M-311 (2026-10-31) mosaic rhyme compares one phone string
        # (`TAIL_PHONES_AGREE`, not an `Agree` channel), so `_bucket_key`
        # gives it no key and G1's index cannot reach it: keying at the
        # span's first unit again leaves this check green (measured). What it
        # checks is that the listing names a real mosaic; a listing of the
        # definite set alone turns it red.
        held_mo, _, _ = listed(*pair(4, whole, left + " " + right))
        check("a drawn real mosaic is listed",
              "mosaic rhyme" in held_mo,
              f"{whole} ~ {left} {right}: {sorted(held_mo)}")
    # The consumers read the same listing.
    cs = L.check_scheme(LEX, lines, "AA", DECL)
    rels = set(cs["pair_scores"][0]["relations"])
    sat = cs["pairs_schema_satisfied"][0]
    # REPINNED 2026-11-22: ~~`{"perfect rhyme", "assonance", "trite rhyme"}
    # <= rels`~~ — the removed schema is asserted absent instead.
    check("check_scheme's pair relations list perfect rhyme for the drawn pair",
          {"perfect rhyme", "assonance"} <= rels and not rels & REMOVED,
          f"{lines}: {sorted(rels)}")
    check("...and its satisfied record names the readings",
          "perfect rhyme" in sat["satisfied_by"]
          and "perfect rhyme" in (sat.get("readings") or {}))
    from quality.recover import recover
    web = recover(lines, lex=LEX)["web"]
    end = [e for e in web if (e["a"], e["b"]) == ("1", "2")]
    check("recover's end edge lists perfect rhyme for the drawn pair",
          # REPINNED 2026-11-22: ~~`{"perfect rhyme", "trite rhyme"} <=`~~
          bool(end) and "perfect rhyme" in end[0]["relations"]
          and not set(end[0]["relations"]) & REMOVED,
          str(end[0]["relations"] if end else web))
    from quality.revise import Reviser
    from quality import schemes as SC
    g = Reviser().grade(lines, SC.mandate([[1, 2]], n_lines=2))
    v = [x for x in g.get("verdicts", ()) if tuple(x["lines"]) == (1, 2)]
    check("Reviser.grade's schemas list perfect rhyme for the drawn pair",
          bool(v) and "perfect rhyme" in v[0]["schemas"],
          str(v[0]["schemas"] if v else g.keys()))


def test_the_pronunciation_batch_of_2026_11_21():
    print("\n7. bug-hunt findings 10-12: smoothing, weak contractions, "
          "hyphenated words read whole")
    import subprocess
    # 10. Smoothing: a stressed AY/AW + unstressed ER at the word's end gains
    # the one-syllable reading fire and hour already had; a vowel after the
    # ER leaves the word alone.
    # 2026-12-10: ~~tire, desire, flower, tired; fiery~~ -- one drawn word
    # per case, chosen on its one raw CMUdict reading: a stressed AY then ER0
    # at the end (tire, desire: one case), the same after AW (flower), with
    # consonants after the ER0 (tired), and the blocked case, a vowel after
    # it (fiery). No other R or ER stands in the word: an R the respelling
    # rules read moves the base the smoothing is written on (airpower). The
    # expected reading is the raw one with that ER0 read R, as the rule says.
    raw = raw_readings()

    def smoothing_case(word):
        rs = raw.get(word, ())
        if not (word.isalpha() and len(rs) == 1):
            return None
        ph = rs[0]
        at = next((i for i in range(len(ph) - 1) if ph[i][:2] in ("AY", "AW")
                   and ph[i][-1] in "12" and ph[i + 1] == "ER0"), None)
        if at is None or any(p.rstrip("012") in ("R", "ER")
                             for j, p in enumerate(ph) if j != at + 1):
            return None
        after = ph[at + 2:]
        return ("blocked" if any(p[-1].isdigit() for p in after)
                else "consonants after" if after else ph[at][:2] + " at the end")
    smoothed = {}
    for case in ("AY at the end", "AW at the end", "consonants after", "blocked"):
        from quality import corpus_lines as CL
        try:
            # The blocked case is rare at a line end (14 files hold one).
            smoothed[case] = CL.draw_words(
                1, "inventory/smoothing/" + case, where=lambda w, c=case:
                smoothing_case(w) == c, min_files=1 if case == "blocked" else 50)[0]["word"]
        except CL.PoolTooSmall as error:
            check(f"PREMISE: a smoothing word is drawn ({case})", False, str(error))
    for case, word in smoothed.items():
        ph = raw[word][0]
        at = next(i for i in range(len(ph) - 1) if ph[i + 1] == "ER0"
                  and ph[i][:2] in ("AY", "AW") and ph[i][-1] in "12")
        want = ph[:at + 1] + ["R"] + ph[at + 2:]
        got = [" ".join(p) for p in LEX.entries.get(word, ())]
        if case == "blocked":
            check("smoothing leaves a word with a vowel after the ER alone",
                  not any(r.startswith("smoothing") for (w, _), r in
                          LEX.reading_rules.items() if w == word), f"{word}: {got}")
        else:
            check(f"smoothing: a drawn word ({case}) reads its raw reading with "
                  f"the ER0 read R", " ".join(want) in got
                  and LEX.reading_rules.get((word, tuple(want))) == "smoothing",
                  f"{word}: want {' '.join(want)}; {got}")
    if "AY at the end" in smoothed:
        word = smoothed["AY at the end"]
        ph = raw[word][0]
        check("v1 replays CMUdict: the drawn word has no smoothed reading there",
              ph[:-1] + ["R"] not in [list(p) for p in V1.entries.get(word, ())],
              word)
    # 10. The types lookup reads words whose readings differ in syllable
    # count instead of calling them unreadable.
    here = os.path.dirname(os.path.abspath(__file__))
    from quality import corpus_lines as CL
    def varies_in_length(word):
        return len({sum(p[-1].isdigit() for p in row)
                    for row in LEX.entries.get(word, ())}) > 1
    a, b = CL.draw_word_pairs(1, "inventory/length-variants",
                              where=varies_in_length)[0]
    r = subprocess.run([sys.executable, os.path.join(here, "..", "lyric_harness.py"),
                        "types", a, "--", b, "--position=end"],
                       capture_output=True, text=True)
    check("types reads a rhyming pair with alternative syllable counts",
          "UNREADABLE" not in r.stdout and "NAMES:" in r.stdout,
          r.stdout[-300:])
    # 11. A pronoun + auxiliary contraction is as weak as its spelled form.
    # Scheme v2 only (review of #913, 2026-11-26): v1's sets are frozen.
    # 2026-12-11: ~~it's; you're, we'll, I'll, they've, typed~~ -- every word
    # the v2 sets add to v1's (`WEAK_ALWAYS_V2` less `WEAK_ALWAYS`,
    # `WEAK_NONFINAL_V2` less `WEAK_NONFINAL`), each as listed and with a
    # capital first letter: weak where its set says (the mid-phrase set is
    # stressed at a phrase end, as the program's comment on it states), and
    # weak nowhere under v1. ~~"it's" in WEAK_ALWAYS_V2~~: read from that set
    # it could not fail; the PREMISE keeps both additions non-empty.
    from lyric_harness import (WEAK_ALWAYS, WEAK_ALWAYS_V2, WEAK_NONFINAL,
                               WEAK_NONFINAL_V2, weak_token)
    always = sorted(WEAK_ALWAYS_V2 - WEAK_ALWAYS)
    nonfinal = sorted(WEAK_NONFINAL_V2 - WEAK_NONFINAL)
    spellings = (str, str.capitalize)
    check("PREMISE: scheme v2 adds words to both weak sets",
          bool(always) and bool(nonfinal), f"{always}; {nonfinal}")
    check("every word v2 adds to the weak-everywhere set is weak mid-phrase "
          "and at a phrase end",
          all(weak_token(LEX, f(w)) and weak_token(LEX, f(w), phrase_final=True)
              for w in always for f in spellings), str(always))
    check("every word v2 adds to the mid-phrase set is weak mid-phrase and "
          "stressed at a phrase end",
          all(weak_token(LEX, f(w)) and not weak_token(LEX, f(w), phrase_final=True)
              for w in nonfinal for f in spellings), str(nonfinal))
    check("v1 reads none of the words v2 adds as weak",
          not any(weak_token(V1, f(w), phrase_final=end) for w in always + nonfinal
                  for f in spellings for end in (False, True)))
    # 12. A hyphenated word the dictionary has whole is read whole, only
    # when the syllable count agrees and no piece is a single letter.
    def counts(w):
        return {sum(p[-1].isdigit() for p in r) for r in raw.get(w, ())}

    # REPINNED 2026-12-11: ~~KEPT TYPED (2026-12-10, STUCK): re-write and
    # to-day, read whole, because the raw-dictionary rule disagreed where the
    # derived readings move a word~~ -- EVERY cut those readings cannot move:
    # each two-piece cut of an alphabetic dictionary word into two dictionary
    # words, each piece of two letters or more (the rule's own clause), where
    # no raw reading of the word or of either piece holds a phone an accent
    # rule reads (`ACCENT_RULE_INPUTS`), so the lexicon reads all three as the
    # raw dictionary does. The rule as `Lexicon.word_pieces` states it, on
    # those raw readings: read whole exactly when each piece has one syllable
    # count, every reading of the word has their sum, and every stressed last
    # rime of the last piece is a last rime of the word, stress mark aside
    # (`_join_keeps_end`); otherwise read as its pieces. (Both typed words
    # hold a phone an accent rule reads, so neither is in this population.)
    def last_rime(ph):
        at = [i for i, p in enumerate(ph) if p[-1].isdigit()]
        return (ph[at[-1]][-1], ph[at[-1]][:-1], tuple(ph[at[-1] + 1:])) if at else None

    def read_whole(a, b, w):
        ca, cb = counts(a), counts(b)
        if len(ca) != 1 or len(cb) != 1 or counts(w) != {min(ca) + min(cb)}:
            return False
        ends = {r[1:] for r in map(last_rime, raw[w]) if r}
        return all(r[1:] in ends for r in map(last_rime, raw[b]) if r and r[0] in "12")

    def untouched(x):
        return not any(p.rstrip("012") in ACCENT_RULE_INPUTS for ph in raw[x] for p in ph)
    every_cut = [(w[:k], w[k:], w) for w in sorted(raw) if w.isalpha()
                 for k in range(1, len(w)) if w[:k] in raw and w[k:] in raw]
    plain = [(a, b, w) for a, b, w in every_cut if len(a) > 1 and len(b) > 1
             and untouched(a) and untouched(b) and untouched(w)]
    joined = [(a, b, w) for a, b, w in plain if read_whole(a, b, w)]
    wrong = [(a, b) for a, b, w in plain
             if LEX.word_pieces(f"{a}-{b}") != ([w] if read_whole(a, b, w) else [a, b])]
    check("a hyphenated word is read whole exactly when the rule's clauses "
          "hold, on every cut the accent readings cannot move",
          bool(joined) and len(joined) < len(plain) and not wrong,
          f"{len(plain)} cuts, {len(joined)} read whole; {len(wrong)} wrong: {wrong[:5]}")
    # 2026-12-10: ~~co-op, a-rid~~ -- a drawn end word cut into two CMUdict
    # words, once where a piece is a single letter and once where the raw
    # syllable counts of the pieces do not add up to the word's: either way
    # the hyphenated spelling is read as its pieces (the rule as stated).
    def cut(word, single):
        for k in range(1, len(word)):
            a, b = word[:k], word[k:]
            if a not in raw or b not in raw:
                continue
            if single and 1 in (len(a), len(b)):
                return a, b
            if (not single and len(a) > 1 and len(b) > 1
                    and len(counts(a)) == len(counts(b)) == len(counts(word)) == 1
                    and counts(word) != {min(counts(a)) + min(counts(b))}):
                return a, b
        return None
    for kind, single in (("a single-letter piece", True),
                         ("syllable counts that do not add up", False)):
        try:
            word = CL.draw_words(1, "inventory/hyphen/" + kind, where=lambda w, s=single:
                                 w.isalpha() and cut(w, s) is not None)[0]["word"]
        except CL.PoolTooSmall as error:
            check(f"PREMISE: a word is drawn to cut ({kind})", False, str(error))
            continue
        a, b = cut(word, single)
        check(f"a hyphenated word with {kind} is read as its pieces",
              LEX.word_pieces(f"{a}-{b}") == [a, b],
              f"{a}-{b}: {LEX.word_pieces(f'{a}-{b}')}")
    # 2026-12-11: ~~the drawn cuts and re/write, to/day~~ -- every two-piece
    # cut of an alphabetic dictionary word into two dictionary words (the
    # drawn ones among them), the cuts v2 reads whole included.
    v1_joined = [(a, b) for a, b, _ in every_cut
                  if V1.word_pieces(f"{a}-{b}") != [a, b]]
    check("v1 keeps the pre-batch split",
          bool(joined) and not v1_joined,
          f"{len(every_cut)} cuts; {len(v1_joined)} joined: {v1_joined[:5]}")

if __name__ == "__main__":
    for fn in (test_the_inventory_has_one_definition,
               test_every_rule_has_positive_and_negative_cases,
               test_provenance_and_shape,
               test_the_rulings_hold_under_any_reading,
               test_readings_pair_within_an_accent,
               test_listings_report_every_schema_some_reading_holds,
               test_the_pronunciation_batch_of_2026_11_21):
        fn()
    print("=" * 70)
    if FAILURES:
        print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
        sys.exit(1)
    print("all sound-inventory and accent-reading checks pass")
