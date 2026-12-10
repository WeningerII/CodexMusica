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


def rule_words(name, vowel, must, must_not):
    for w in must:
        check(f"{name}: {w} gains {vowel}", gains(w, vowel), " | ".join(readings(w)))
    for w in must_not:
        check(f"{name}: {w} does not gain {vowel}", not gains(w, vowel),
              " | ".join(readings(w)))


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

def test_every_rule_has_positive_and_negative_cases():
    print("\n2. Every rule's positive and negative cases")
    rule_words("NEAR respelling", "IA", ["here", "near", "queer", "year", "ear"],
               ["see", "sit", "hearing", "mirror"])
    check("NEAR: no IH/IY before a coda R survives in here", not gains("here", "IY"))
    rule_words("SQUARE respelling", "EA", ["there", "hair", "care", "where"],
               ["head", "bed", "carry", "merry"])
    rule_words("CURE respelling", "UA", ["poor", "sure", "tour", "cure"],
               ["moon", "good", "jury"])
    rule_words("non-rhotic NURSE", "EU", ["bird", "nurse", "word"],
               ["bud", "bed"])
    check("non-rhotic: car gains K AA1", "K AA1" in readings("car"))
    check("non-rhotic: butter gains B AH1 T AH0", "B AH1 T AH0" in readings("butter"))
    check("non-rhotic: carry keeps its R (it opens the next syllable)",
          all("R" in r.split() for r in readings("carry")))
    check("cure-force: poor gains P AO1 R and P AO1",
          {"P AO1 R", "P AO1"} <= set(readings("poor")))
    check("cure-force: sure and tour gain the FORCE vowel",
          gains("sure", "AO") and gains("tour", "AO"))
    check("cure-force: cure and pure (after Y) keep CURE only",
          not gains("cure", "AO") and not gains("pure", "AO"))
    rule_words("FORCE", "OA", ["hoarse", "four", "more", "door", "board"],
               ["horse", "for", "north", "short"])
    rule_words("LOT", "OO", ["lot", "bother", "hot", "watch"],
               ["father", "spa", "calm", "car"])
    rule_words("toe-type GOAT", "OE", ["toe", "nose", "boat", "no"],
               ["tow", "know", "grow", "snow"])
    rule_words("pane-type FACE", "EE", ["pane", "made", "name"],
               ["pain", "maid", "day", "they"])
    rule_words("MEAT", "IE", ["meat", "sea", "beat"],
               ["meet", "see", "field", "me"])
    rule_words("DEW", "IU", ["dew", "threw", "new", "feud"],
               ["do", "through", "blue", "food"])
    rule_words("raised PRICE", "UI", ["write", "price", "life"],
               ["ride", "prize", "my"])
    rule_words("raised MOUTH", "OU", ["house", "about", "out"],
               ["loud", "how", "town"])
    for sym in ("AI", "EI", "UU", "EO", "AU", "II", "UO", "IO", "UE", "OI"):
        check(f"symbol-only {sym}: in the inventory, written by no rule",
              sym in L.VOWELS and not any(L._base(ph) == sym for ps in LEX.entries.values()
                                          for p in ps for ph in p))


# ---------------------------------------------------------------------------
# 3. PROVENANCE, SYLLABLE COUNT, AND THE PRE-BATCH SCHEME
# ---------------------------------------------------------------------------

def test_provenance_and_shape():
    print("\n3. Provenance, syllable count, and the pre-batch scheme")
    check("a respelled reading is credited to its rule, never to CMUdict",
          LEX.reading_source("here", ["HH", "IA1", "R"]) == "rule:near")
    check("an alternate is credited to its rule",
          LEX.reading_source("poor", ["P", "AO1", "R"]) == "rule:cure-force")
    check("an untouched CMUdict reading is credited to CMUdict",
          LEX.reading_source("car", ["K", "AA1", "R"]) == "cmudict")
    check("CMUdict's own respelled reading still validates as a dictionary choice",
          ["HH", "IY1", "R"] in LEX.dictionary_readings("here"))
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
    check("v1 replays the pre-batch dictionary: here is HH IY1 R only",
          V1.pronunciation_variants("here") == [["HH", "IY1", "R"]])
    down, up = LEX.with_reader_scheme("v1"), V1.with_reader_scheme("v2")
    check("a v1 view of a v2 lexicon replays CMUdict as shipped",
          down.entries == V1.entries and not down.reading_rules)
    check("a v2 view of a v1 lexicon carries the accent readings",
          up.entries == LEX.entries and up.reading_rules == LEX.reading_rules)
    check("making a view leaves the lexicon it was made from as it was",
          LEX.pronunciation_variants("here") == [["HH", "IA1", "R"], ["HH", "IA1"]])
    from quality.lexicon_supplement import SupplementedLexicon
    sup = SupplementedLexicon(version="v2")
    check("a supplemented lexicon's v1 view drops the rows' accent readings too",
          ["TH", "EU1", "D", "IY0", "W", "AH2", "N"] in sup.pronunciation_variants("thirty-one")
          and ["TH", "EU1", "D", "IY0", "W", "AH2", "N"]
          not in sup.with_reader_scheme("v1").pronunciation_variants("thirty-one"))


# ---------------------------------------------------------------------------
# 4. THE OWNER'S RULINGS AT THE COARSE GRADE, UNDER ANY READING
# ---------------------------------------------------------------------------

def test_the_rulings_hold_under_any_reading():
    print("\n4. The rulings, at the coarse grade, under any reading (rule 5)")
    check("here/near rhyme", "RHYME" in any_reading("here", "near"))
    check("here/see share no vowel (NEAR is its own sound)",
          not {"RHYME", "ASSONANCE"} & any_reading("here", "see"))
    check("here/his share no vowel", not {"RHYME", "ASSONANCE"} & any_reading("here", "his"))
    check("there/head share no vowel (SQUARE)",
          not {"RHYME", "ASSONANCE"} & any_reading("there", "head"))
    check("poor/sure/tour rhyme (CURE)",
          "RHYME" in any_reading("poor", "sure") and "RHYME" in any_reading("poor", "tour"))
    check("poor/more rhyme through poor's FORCE reading", "RHYME" in any_reading("poor", "more"))
    check("car/spa rhyme through the non-rhotic reading", "RHYME" in any_reading("car", "spa"))
    check("horse/hoarse still rhyme (the General American reading stays)",
          "RHYME" in any_reading("horse", "hoarse"))
    check("father/bother still rhyme", "RHYME" in any_reading("father", "bother"))


# ---------------------------------------------------------------------------
# 5. ONE SPEAKER SINGS BOTH WORDS: READINGS PAIR WITHIN AN ACCENT
# ---------------------------------------------------------------------------

def test_readings_pair_within_an_accent():
    print("\n5. Readings pair within an accent, never one rhotic with one not")
    from quality.rhyme_types import coarse_relation_consensus as consensus
    check("car rhotic with far non-rhotic is not one speaker",
          not L.accents_agree([(LEX, "car", ["K", "AA1", "R"]), (LEX, "far", ["F", "AA1"])]))
    check("a word the rule never touches agrees with either answer (car/spa)",
          L.accents_agree([(LEX, "car", ["K", "AA1"]), (LEX, "spa", ["S", "P", "AA1"])])
          and L.accents_agree([(LEX, "toe", ["T", "OE1"]), (LEX, "tow", ["T", "OW1"])]))
    # A PINNED occurrence keeps its word's accent choices visible (3PO
    # 6515014871): its view narrows `entries` to the chosen reading, but the
    # rules that bear on the word come from the whole lexicon.
    from quality import corpus_lines as CL

    def ending(word, tag, count=None):
        def eligible(text):
            words = CL.words_of(text)
            return (words and words[-1] == word and (count is None or len(words) == count)
                    and all(w.isalpha() and w in LEX.entries for w in words)
                    and not (set(words[:-1]) & {"car", "far"}))
        row = CL.draw(1, "inventory/accent/" + tag, where=eligible, min_files=1)[0]
        return " ".join(CL.words_of(row["line"]))

    line = ending("car", "pinned", 5)
    partner = ending("far", "partner")
    pinned = Lexicon(pronunciations=[{"line": line, "token": 5, "word": "car",
                                      "phones": ["K", "AA1", "R"],
                                      "basis": "dictionary",
                                      "source": "test: rhotic car pinned"}])
    view = pinned.for_line(line).for_token(4)
    check("a pinned view narrows car to its one chosen reading",
          view.entries.get("car") == [["K", "AA1", "R"]])
    check("pinned rhotic car does not pair with non-rhotic far",
          not L.accents_agree([(view, "car", ["K", "AA1", "R"]),
                               (LEX, "far", ["F", "AA1"])]))
    check("pinned rhotic car pairs with rhotic far",
          L.accents_agree([(view, "car", ["K", "AA1", "R"]),
                           (LEX, "far", ["F", "AA1", "R"])]))
    from quality import relations as R
    from quality import phonology as PH
    st = R.build_stream([line, partner], PH.get("eng").__class__(lexicon=pinned),
                        declaration={"language": "eng"})
    tok = {w.lower(): (li, ti) for li, toks in enumerate(st.lexical_tokens)
           for ti, w in enumerate(toks)}
    combos, _ = R.reading_combos(st, {tok["car"], tok["far"]})
    check("the any-reading search keeps a pinned token in the accent check",
          bool(combos) and all(
              tuple(c[tok["far"]][2]) != ("F", "AA1") for c in combos),
          str([c.get(tok["far"]) for c in combos or []]))
    check("...and still offers far's rhotic reading beside the pinned car",
          any(tuple(c[tok["far"]][2]) == ("F", "AA1", "R") for c in combos or []))
    from quality.rhyme_types import coarse_relation_consensus as consensus
    check("a collision with car pinned rhotic still holds (consensus, every reading)",
          consensus(pinned, line, partner, DECL,
                    min_score=L.THETA_COLLISION, quantifier="all") is True)
    # Preserve the five accent-sensitive end pairs, including identical
    # endings, while drawing the surrounding text from the English corpus.
    pairs = [(line, partner)] + [
        (ending(a, f"{i}-a"), ending(b, f"{i}-b"))
        for i, (a, b) in enumerate((("stairs", "stairs"), ("go", "so"),
                                    ("floor", "door"), ("bird", "word")))]
    for a, b in pairs:
        check(f"{a!r}/{b!r} still collides under every reading (a prohibition)",
              consensus(LEX, a, b, DECL, min_score=L.THETA_COLLISION,
                        quantifier="all") is True)
    lake = L.screen_pairs(["lake", "shake"])[0]
    check("lake/shake is not an eye rhyme (both take the pane reading together)",
          "eye rhyme" not in lake["schema_relations"]
          and "perfect rhyme" in lake["schema_relations"])
    from quality import structures as ST
    from quality import phonology as PH
    from quality import rhyme_types as RT
    check("a declared structure is judged over whole readings (go/no, here/near)",
          ST.judge("perfect-rhyme", "go", "no") is True
          and ST.judge("perfect-rhyme", "here", "near") is True
          and ST.judge("perfect-rhyme", "go", "near") is False)
    from quality import corpus_lines as CL
    def single_stress(word):
        readings = LEX.entries.get(word, ())
        return bool(readings) and all(
            [p[-1] for p in row if p[-1].isdigit()] == ["1"] for row in readings)
    a, b = CL.draw_word_pairs(1, "inventory/masculine", where=single_stress)[0]
    names, _ = RT.names_at(a, b, PH.get("eng"), "end")
    check("the two stressed monosyllables are named a masculine rhyme at the line end",
          "masculine rhyme" in names, str(names))
    check("a silent e before a final s or d is set aside (gates, named)",
          gains("gates", "EE") and gains("named", "EE") and not gains("pains", "EE"))
    # The connector's scaffold pair (mcp/test.mjs): six words a line hold
    # more than one reading, so varying every one exceeds the search cap and
    # the pair was refused. General consonance reads consonants only; only
    # `morning` (coda R or none) differs there, and the pair is judged.
    from quality import relations as R
    pair = ["we carry the morning to the light", "we carry the morning to the road"]
    mk = lambda ph: R.build_stream(pair, ph, declaration={"language": "eng"},  # noqa: E731
                                   stanzas=False)
    pc = R.schema_named("parechesis / general consonance")
    check("a whole-line consonance pair varies only the words that differ in consonants",
          R.schema_read_fields(pc) == ("onset", "coda")
          and R.resolve_line_pair(pc, mk(PH.get("eng")), (1, 2),
                                  R.cached_builder(mk))[0] is False)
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
ACCENT_CASES = (
    ("raised PRICE", lambda r: r[0] == "AY1" and len(r) > 1 and r[1] in VOICELESS),
    ("raised MOUTH", lambda r: r[0] == "AW1" and len(r) > 1 and r[1] in VOICELESS),
    ("non-rhotic START", lambda r: r[0] == "AA1" and "R" in r[1:]),
    ("LOT", lambda r: r[0] == "AA1" and "R" not in r[1:]),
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
    for kind, test in ACCENT_CASES:
        words = drawn_pair("listing/" + kind, one_syllable(test))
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
    # last unit) stands and is carried by a real mosaic, `window ~ thin
    # dough`, whose run is keyed on its last syllable.
    # ~~"about/out is not a mosaic (R2's ruling)"~~ -- deleted 2026-12-10 as
    # a repeat: every drawn one-syllable pair above, raised MOUTH included,
    # is checked to hold no ruled-out mosaic.
    # KEPT TYPED (2026-12-10, STUCK): a drawn mosaic (a trochee against two
    # one-syllable words spelling its phones from the stressed vowel) held
    # on 9 of 12; the three misses had an R between the vowels, where the
    # NEAR/SQUARE coda-R respelling reads the phrase's vowel and not the
    # word's. Leaving those out would be a clause added to fit the engine.
    held_mo, _, _ = listed(*pair(4, "window", "thin dough"))
    check("G1 fixed: a real mosaic is listed from its last-syllable key "
          "(window ~ thin dough)", "mosaic rhyme" in held_mo, str(sorted(held_mo)))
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
    for word, want in (("tire", "T AY1 R"), ("desire", "D IH0 Z AY1 R"),
                       ("flower", "F L AW1 R"), ("tired", "T AY1 R D")):
        got = [" ".join(p) for p in LEX.entries.get(word, ())]
        check(f"smoothing: {word} reads {want}", want in got
              and LEX.reading_rules.get((word, tuple(want.split())))
              == "smoothing", got)
    check("smoothing leaves fiery (a vowel after the ER) alone",
          not any(r.startswith("smoothing") for (w, _), r in
                  LEX.reading_rules.items() if w == "fiery"))
    check("v1 replays CMUdict: tire has no smoothed reading there",
          ["T", "AY1", "R"] not in [list(p) for p in V1.entries.get("tire", ())])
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
    from lyric_harness import WEAK_ALWAYS_V2, WEAK_NONFINAL_V2, weak_token
    check("it's is weak everywhere, like its and i'm",
          "it's" in WEAK_ALWAYS_V2 and weak_token(LEX, "it's", phrase_final=True))
    check("you're, we'll, I'll, they've are weak mid-phrase",
          all(weak_token(LEX, w) for w in ("you're", "we'll", "I'll", "they've"))
          and all(w in WEAK_NONFINAL_V2 for w in ("you're", "we'll", "i'll")))
    # 12. A hyphenated word the dictionary has whole is read whole, only
    # when the syllable count agrees and no piece is a single letter.
    for word, want in (("re-write", ["rewrite"]), ("to-day", ["today"]),
                       ("co-op", ["co", "op"]), ("a-rid", ["a", "rid"])):
        check(f"word_pieces({word!r}) -> {want}",
              LEX.word_pieces(word) == want, LEX.word_pieces(word))
    check("v1 keeps the pre-batch split", V1.word_pieces("re-write")
          == ["re", "write"], V1.word_pieces("re-write"))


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
