#!/usr/bin/env python3
"""Regressions for the Old Norse phonology (known gap 6, dróttkvætt cell).

The load-bearing tests here are the REFUSALS and the NEGATIVES, because a
hending detector that says yes to everything is exactly as useless as one that
says no, and only the negatives tell them apart:

  - a word outside the declared orthography returns None, never False;
  - `sk-` does NOT alliterate with `s-`, and that rule is checked against
    attested Háttatal couplets where dropping it makes Snorri's own verse
    break Snorri's own rule;
  - a skothending pair is accepted and an aðalhending pair is DISTINGUISHED
    from it, in both directions -- a module that conflates them measures
    nothing;
  - a pair that shares nothing returns False;
  - and where the only surviving orthography has collapsed a vowel contrast,
    aðalhending returns None rather than a manufactured True.

TEXT AND ITS PROVENANCE: two kinds, kept apart

CITED. Every word outside the Háttatal block is read from a staged Old Norse
file under `corpus/song/` -- the skaldic verse of Egils saga and Gunnlaugs
saga, cut from sagadb by `quality/stage_sagadb.py` -- by row, digest and
position (`corpus_lines.cite`), so a corpus edit that moves or changes a row
fails by name. Those files write the ǫ/ø -> ö normalisation. A form the files
do not hold -- a classical ǫ, ø or œ respelling, a long vowel or a compound
written as one word, a modernised or accent-stripped text, a spelling outside
the inventory -- is built here from cited words by this file's own statement
of the rule, never by the module under test, and every one is labelled built.
Expected answers are cut positions in the cited word, True, False or None,
counts, or the module's own notation. Nothing here takes a seed.

THE HÁTTATAL BLOCK, typed, and kept pending the owner's word. Snorri
Sturluson's *Háttatal* stanzas 1, 2, 4.1-2 and 52.1-2, his two worked hending
pairs and his prose are the tradition's known answers for sections 5, 7, 8 and
12 and for the first four checks of section 6. No edition of Háttatal is
staged: `data/sources.tsv` rows 60 and 74-77 record why, and the edition layer
(Guðni Jónsson, 1935-54) is recorded CONTESTED. The block is typed exactly as
it was before the conversion until the owner rules whether those checks stay.

Run: python3 quality/test_phon_non.py
"""

import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", ".."))

# Imported DIRECTLY rather than through quality.phonology.get(). The module
# registers itself on import either way, so this is a stylistic choice now.
# ~~the registry line in __init__.py ... is not wired yet~~ — STALE, struck
# 2026-08-21: `non` is in `__init__.py`'s import list and has been for some
# time (doctrine 17).
from quality import corpus_lines as CL  # noqa: E402
from quality.phonology import non  # noqa: E402

FAILURES = []
N = non.OldNorse()


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


# -- cited words -------------------------------------------------------------
#: The staged Old Norse verse this file cites, one stanza to a block.
LAUSAVISUR = "song/non_egils_saga_lausavisur.txt"
HOFUDLAUSN = "song/non_egils_saga_hofudlausn.txt"
SONATORREK = "song/non_egils_saga_sonatorrek_arinbjarnarkvida.txt"
GUNNLAUGS = "song/non_gunnlaugs_saga_ormstungu.txt"

#: A word, as this file counts the words of a cited row: a run of letters,
#: with an inner hyphen or apostrophe kept inside it.
_WORD = re.compile(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*")

#: The vowel letters, as this file states them: the short vowels, the long
#: ones, and the merged ö.
VOWEL_LETTERS = "aeiouyøǫáéíóúýæœǽǿö"
#: The letters that write a long vowel.
LONG_LETTERS = "áéíóúýæœǽǿ"


def _word(path, line, digest, index):
    """-> word `index` (from 0) of a cited row of `path`, in NFC."""
    text = unicodedata.normalize("NFC", CL.cite(path, line, digest))
    return _WORD.findall(text)[index]


def _cut(word, *cuts):
    """-> `word` split at the given code-point positions."""
    bounds = (0, *cuts, len(word))
    return [word[a:b] for a, b in zip(bounds, bounds[1:])]


def _respell(word, old, new):
    """-> `word` with the first `old` written `new`: a built form, made by
    the one change its caller names."""
    return word.replace(old, new, 1)


#: One stanza of Egils saga's verse, rows 278-285: a text in the merged ö
#: orthography that also writes long vowels.
STANZA = "\n".join(CL.cite(LAUSAVISUR, row, digest) for row, digest in (
    (278, "62f5c9fa64"), (279, "718bb6c212"), (280, "de52956a56"),
    (281, "045e2a06d3"), (282, "4595e13118"), (283, "db29b89fbb"),
    (284, "b29f4c3e0a"), (285, "5fa2eba870")))

# Section 2, the syllabifier, and a word for each property it is cited for.
RD_CODA_WORD = _word(LAUSAVISUR, 170, "9933988139", 3)
FS_WORD = _word(LAUSAVISUR, 204, "1d7ee5ab74", 4)
GEMINATE_WORD = _word(HOFUDLAUSN, 122, "9a12db5c70", 2)
GEMINATE_BARE_WORD = _word(LAUSAVISUR, 126, "cd35c4c0b4", 3)
ETH_R_WORD = _word(LAUSAVISUR, 88, "df631ea69c", 2)
ND_WORD = _word(SONATORREK, 371, "9e1c8b6a1a", 1)
FINAL_CLUSTER_WORD = _word(LAUSAVISUR, 669, "c0e1bc2c93", 2)
LJ_ONSET_WORD = _word(HOFUDLAUSN, 202, "d1e287c35f", 2)
FOUR_SYLLABLE_COMPOUND = _word(HOFUDLAUSN, 123, "00f1f99f9d", 1)
GEMINATE_CLUSTER_COMPOUND = _word(GUNNLAUGS, 133, "d7d9e1aa69", 0)
EI_WORD = _word(HOFUDLAUSN, 99, "766d0c05b6", 1)
AU_WORD = _word(LAUSAVISUR, 62, "567d40a4b2", 4)
EY_WORD = _word(LAUSAVISUR, 530, "d8d39e28e6", 2)
X_WORD = _word(LAUSAVISUR, 100, "0c393286e9", 4)

#: (property, cited word, the positions the syllabifier must cut it at),
#: each hand-checked.
SYLLABLE_CASES = (
    ("ð is never an onset, so rð before a vowel is the coda",
     RD_CODA_WORD, (5,)),
    ("fs is not an onset, s is", FS_WORD, (2,)),
    ("a geminate splits after an onset", GEMINATE_WORD, (3,)),
    ("a geminate splits with no onset before it", GEMINATE_BARE_WORD, (2,)),
    ("ð before r closes its syllable", ETH_R_WORD, (4,)),
    ("nd splits", ND_WORD, (3,)),
    ("one consonant between vowels is an onset, and a final cluster stays",
     FINAL_CLUSTER_WORD, (2,)),
    ("lj IS an onset", LJ_ONSET_WORD, (2,)),
    ("a four-syllable compound", FOUR_SYLLABLE_COMPOUND, (2, 5, 9)),
    ("a geminate stays in the coda before a cluster, and ð before a vowel "
     "is still a coda", GEMINATE_CLUSTER_COMPOUND, (4, 9, 11)),
)

# Sections 3 and 4: staves.
SK_WORD = _word(HOFUDLAUSN, 204, "b4f3c18e76", 1)
SK_WORD_2 = _word(HOFUDLAUSN, 203, "adb20cbc1e", 2)
ST_WORD = _word(LAUSAVISUR, 233, "292b6faac8", 3)
ST_WORD_2 = _word(LAUSAVISUR, 114, "40eed3d4f8", 0)
SP_WORD = _word(LAUSAVISUR, 135, "19162ec3ae", 1)
S_VOWEL_WORD = _word(LAUSAVISUR, 393, "4f14fa17f1", 1)
SJ_WORD = _word(SONATORREK, 158, "182ef3cd3d", 2)
SV_WORD = _word(LAUSAVISUR, 491, "6feb4cd997", 1)
SL_WORD = _word(LAUSAVISUR, 543, "045af62c04", 0)
A_INITIAL_WORD = _word(LAUSAVISUR, 62, "567d40a4b2", 2)
E_INITIAL_WORD = _word(LAUSAVISUR, 645, "80279b2356", 0)
U_INITIAL_WORD = _word(LAUSAVISUR, 246, "5d9ef1ceef", 1)
#: one syllable, j-initial, its vowel the merged ö; the stanza's second row.
MERGED_WORD = _word(LAUSAVISUR, 279, "718bb6c212", 1)
J_WORD_2 = _word(HOFUDLAUSN, 207, "963ac9750a", 1)
KV_WORD = _word(LAUSAVISUR, 320, "f816f27150", 1)

# Section 6: pairs.
TT_WORD = _word(LAUSAVISUR, 445, "b31ca819d5", 1)
TT_WORD_2 = _word(HOFUDLAUSN, 36, "f1b7c77b6e", 3)
RD_WORD = _word(LAUSAVISUR, 206, "d7a8beec94", 2)
RD_WORD_2 = _word(LAUSAVISUR, 159, "4a4c33929e", 1)
NN_WORD = _word(HOFUDLAUSN, 56, "506b883868", 2)
NN_WORD_2 = _word(LAUSAVISUR, 466, "14c5f968dc", 1)
OPEN_WORD = _word(HOFUDLAUSN, 68, "531c84d65b", 2)
OPEN_WORD_2 = _word(HOFUDLAUSN, 78, "c998eafa39", 2)

# Section 9: the merger.
MERGED_WORD_2 = _word(LAUSAVISUR, 637, "13a9059158", 4)
AE_WORD = _word(GUNNLAUGS, 181, "6fc4ac18ae", 0)
AE_WORD_2 = _word(SONATORREK, 163, "5ece478a7f", 1)

# Section 9b: vowel-initial pairs. Five whose first vowels differ, then one
# pair on one plain vowel and one on one merged vowel.
VOWEL_INITIAL_PAIRS = (
    (_word(GUNNLAUGS, 46, "7e1bf886f2", 0), _word(GUNNLAUGS, 46, "7e1bf886f2", 3)),
    (A_INITIAL_WORD, AU_WORD),
    (_word(GUNNLAUGS, 152, "a186ead92e", 1), _word(GUNNLAUGS, 152, "a186ead92e", 3)),
    (E_INITIAL_WORD, _word(HOFUDLAUSN, 110, "51d1b06b8b", 1)),
    (U_INITIAL_WORD, _word(HOFUDLAUSN, 53, "c650e2b05d", 1)),
)
SAME_VOWEL_PAIR = (_word(GUNNLAUGS, 88, "3ae575842c", 0),
                   VOWEL_INITIAL_PAIRS[2][0])
SAME_MERGED_PAIR = (_word(LAUSAVISUR, 150, "a38f229487", 0),
                    _word(SONATORREK, 541, "06aac59e48", 2))

# Section 10: length.
SHORT_A_WORD = _word(LAUSAVISUR, 113, "57e02f2bc1", 0)
LONG_A_WORD = _word(GUNNLAUGS, 302, "949f81f459", 2)

# Section 11: a compound its edition writes with a hyphen.
HYPHEN_COMPOUND = _word(LAUSAVISUR, 36, "6ae7ebb2d9", 3)

# Section 13: function words and compound seams.
FINAL_K_WORD = _word(HOFUDLAUSN, 131, "b21ac7d6e6", 0)
FINAL_T_WORD = _word(HOFUDLAUSN, 57, "6bf3e1c2ec", 1)
ETH_R_FINAL_WORD = _word(HOFUDLAUSN, 66, "449f1690a6", 1)
T_R_FINAL_WORD = _word(LAUSAVISUR, 254, "6d9c01c482", 1)
THORN_WORD = _word(HOFUDLAUSN, 63, "ddd69c9fc3", 2)
#: two compounds whose seams put t+h and d+h side by side.
TH_SEAM_WORD = _word(LAUSAVISUR, 345, "d948cdb79b", 0)
DH_SEAM_WORD = _word(LAUSAVISUR, 324, "a6259f4fb5", 0)

# -- built forms: each by the rule its comment states, never by the module ---
#: Spellings outside the declared inventory, each one change from a cited
#: word: (what it writes, the built form, the cited word it comes from). c
#: for k is how Old English writes the sound.
REFUSED_FORMS = (
    ("w for v", _respell(LJ_ONSET_WORD, "v", "w"), LJ_ONSET_WORD),
    ("qv for kv", _respell(KV_WORD, "kv", "qv"), KV_WORD),
    ("a digit in a word", TT_WORD + "1", TT_WORD),
    ("c for k", _respell(FINAL_CLUSTER_WORD, "k", "c"),
     FINAL_CLUSTER_WORD),
)
W_FORM = REFUSED_FORMS[0][1]
C_FORM = REFUSED_FORMS[3][1]
C_FORM_2 = _respell(KV_WORD, "k", "c")

#: The classical spellings the merged edition destroyed, rebuilt by writing
#: ö as ǫ or as ø, and æ as œ.
CLASSICAL_MERGED = _respell(MERGED_WORD, "ö", "ǫ")
CLASSICAL_MERGED_SAME = _respell(MERGED_WORD_2, "ö", "ǫ")
CLASSICAL_MERGED_OTHER = _respell(MERGED_WORD_2, "ö", "ø")
CLASSICAL_AE_OTHER = _respell(AE_WORD_2, "æ", "œ")

#: The short vowel written long.
LENGTHENED_WORD = _respell(SHORT_A_WORD, "a", "á")

#: The hyphenated compound written as one word.
ONE_WORD_COMPOUND = HYPHEN_COMPOUND.replace("-", "")


def _modernise(word):
    """-> `word` in modern Icelandic spelling, by three changes stated here:
    a final r after a consonant takes an epenthetic u, a final k becomes g,
    and a final t becomes ð."""
    if word.endswith("r") and word[-2] not in VOWEL_LETTERS:
        return word[:-1] + "ur"
    if word.endswith("k"):
        return word[:-1] + "g"
    if word.endswith("t"):
        return word[:-1] + "ð"
    return word


def _strip_accents(text):
    """-> `text` as an accent-stripped copy writes it: æ and œ as ae and oe,
    ð as d, þ as th, and every diacritic dropped."""
    for old, new in (("æ", "ae"), ("Æ", "Ae"), ("œ", "oe"), ("ð", "d"),
                     ("Ð", "D"), ("þ", "th"), ("Þ", "Th")):
        text = text.replace(old, new)
    return "".join(c for c in unicodedata.normalize("NFD", text)
                   if not unicodedata.combining(c))


#: Thirty-two function words in an Old Norse text, and the same thirty-two
#: modernised.
OLD_WORDS = (FINAL_K_WORD, FINAL_T_WORD, FINAL_K_WORD, FINAL_T_WORD,
             ETH_R_FINAL_WORD, FINAL_CLUSTER_WORD,
             FINAL_K_WORD, FINAL_T_WORD, FINAL_K_WORD, FINAL_T_WORD,
             FINAL_CLUSTER_WORD, ETH_R_FINAL_WORD,
             FINAL_K_WORD, FINAL_T_WORD, FINAL_K_WORD, FINAL_T_WORD) * 2
OLD = " ".join(OLD_WORDS)
NEW = " ".join(_modernise(w) for w in OLD_WORDS)


# -- THE HÁTTATAL BLOCK: typed, kept pending the owner's word ---------------
#: Háttatal 1 -- the stanza Snorri's prose analyses. Every line carries the
#: hending its position requires, so this is a known-answer test.
HATTATAL_1 = [
    "Lætr sá, er Hákun heitir,",
    "hann rekkir lið, bannat,",
    "jörð kann frelsa, fyrðum",
    "friðrofs, konungr, ofsa.",
    "Sjalfr ræðr allt ok Elfar",
    "ungr stillir sá milli,",
    "gramr á gift at fremri,",
    "Gandvíkr jöfurr landi.",
]
#: Háttatal 2 -- the second demonstration stanza, "kenndr háttr". Same metre,
#: and it is the one that proves `x` must be read as two consonants.
HATTATAL_2 = [
    "Fellr of fúra stilli",
    "fleinbraks, limu axla,",
    "Hamðis fang, þar er hringum",
    "hylr ættstuðill skylja.",
    "Holt felr hildigelti",
    "heila bæs, ok deilir",
    "gulls í gelmis stalli",
    "gunnseið, skörungr, reiðir.",
]
#: Háttatal 4.1-2 (stave st-) and 52.1-2 (stave sk-). Chosen because in both,
#: dropping the cluster rule makes the odd line carry THREE stuðlar, and
#: Snorri says the number is two: "en rangt er, ef þessir stafir standa fyrir
#: samstöfur oftar eða sjaldnar en svá í fjórðungi vísu."
CLUSTER_COUPLETS = [
    ("Stinn sár þróask stórum,", "sterk egg frömum seggjum", "st"),
    ("Sær Skjöldungs niðr skúrum,", "sköft, darraðar, lyftask,", "sk"),
]
# -- end of the Háttatal block's fixtures -------------------------------------


def test_declares_itself():
    print("\n1. Old Norse — the declaration, every field of it")
    d = N.declaration()
    check("language is non", d["language"] == "non")
    for k in ("name", "notation", "grid_unit", "prominence_rule", "relation",
              "source"):
        check(f"declares {k}", bool(d.get(k)) and d[k] != "unset")
    check("notation names the ö merger it accepts",
          "ö" in d["notation"] and "MERGED" in d["notation"])
    check("notation names what it REFUSES and what it cannot detect",
          "REFUSED" in d["notation"] and "NOT DETECTABLE" in d["notation"])
    check("source claims no external resource and vendors no text",
          "rules only" in d["source"] and "NO TEXT IS VENDORED" in d["source"],
          d["source"][:76])
    check("grid_unit is the syllable, six to a line",
          "syllable" in d["grid_unit"], d["grid_unit"])


def test_syllabification():
    print("\n2. Old Norse — the syllabifier on attested words")
    for prop, w, cuts in SYLLABLE_CASES:
        want = _cut(w, *cuts)
        got = [s.text for s in N.syllabify(w)]
        check(f"syllabifier: {prop}", got == want,
              "" if got == want else
              f"got {'.'.join(got)}, cut at {cuts} it is {'.'.join(want)}")
    check("au ei ey are single nuclei",
          N.syllabify(EI_WORD)[0].nucleus == EI_WORD[2:4]
          and N.syllabify(AU_WORD)[0].nucleus == AU_WORD[0:2]
          and N.syllabify(EY_WORD)[0].nucleus == EY_WORD[0:2])
    # The second demonstration stanza holds an aðalhending that stands only
    # if x is k+s.
    check("x is read as k+s",
          non.units(X_WORD) == [X_WORD[0], "k", "s", X_WORD[2]],
          str(non.units(X_WORD)))


def test_refusal():
    print("\n3. Old Norse — outside the orthography is None, never False")
    check("CONTROL: each built spelling differs from the cited word it is "
          "built from",
          all(form != source for _p, form, source in REFUSED_FORMS)
          and C_FORM_2 != KV_WORD)
    for prop, w, _source in REFUSED_FORMS:
        check(f"{prop} is unreadable, so syllabify returns nothing",
              N.syllabify(w) == [] and non.units(w) is None)
    check("alliterates with an unreadable word is None, not False",
          N.alliterates(SK_WORD, W_FORM) is None,
          "False would assert they do not alliterate; the module cannot know")
    check("rhymes with an unreadable word is None",
          N.rhymes(MERGED_WORD, W_FORM) is None)
    check("skothending with an unreadable word is None",
          N.skothending(MERGED_WORD, W_FORM) is None)
    check("aðalhending with an unreadable word is None",
          N.adalhending(MERGED_WORD, W_FORM) is None)
    # The cited word has one syllable.
    check("an out-of-range syllable index is None, not the last syllable",
          N.hending_rime(MERGED_WORD, 4) is None)
    check("nothing falls back to another language",
          N.alliterates(C_FORM, C_FORM_2) is None,
          "two words spelled with c for k, as Old English writes them; a "
          "Germanic-looking word is not a licence to read it")


def test_alliteration_clusters():
    print("\n4. Old Norse — sk/sp/st alliterate only with themselves")
    check("CONTROL: each cited word begins as its check says",
          SK_WORD[:2] == SK_WORD_2[:2] == "sk"
          and ST_WORD[:2] == ST_WORD_2[:2] == "st"
          and SP_WORD[:2] == "sp" and SJ_WORD[:2] == "sj"
          and SV_WORD[:2] == "sv" and SL_WORD[:2] == "sl"
          and S_VOWEL_WORD[0] == "s" and S_VOWEL_WORD[1] in VOWEL_LETTERS
          and all(w[0].lower() in VOWEL_LETTERS for w in
                  (A_INITIAL_WORD, E_INITIAL_WORD, U_INITIAL_WORD))
          and ND_WORD[0] not in VOWEL_LETTERS
          and MERGED_WORD[0] == J_WORD_2[0] == "j")
    check("sk- does NOT alliterate with s-",
          N.alliterates(SK_WORD, SV_WORD) is False,
          "a skald never heard those two answer each other")
    check("st- does NOT alliterate with s-",
          N.alliterates(ST_WORD, S_VOWEL_WORD) is False)
    check("sp- does NOT alliterate with s-",
          N.alliterates(SP_WORD, S_VOWEL_WORD) is False)
    check("sk- alliterates with sk-", N.alliterates(SK_WORD, SK_WORD_2) is True)
    check("st- alliterates with st-", N.alliterates(ST_WORD, ST_WORD_2) is True)
    check("sk- does NOT alliterate with st-",
          N.alliterates(SK_WORD_2, ST_WORD) is False)
    check("sj- sv- sl- are plain s-, not clusters",
          N.alliterates(SJ_WORD, SV_WORD) is True
          and N.alliterates(SL_WORD, S_VOWEL_WORD) is True,
          "only sk, sp, st are separate staves")
    check("any vowel alliterates with any vowel",
          N.alliterates(A_INITIAL_WORD, E_INITIAL_WORD) is True
          and N.alliterates(U_INITIAL_WORD, A_INITIAL_WORD) is True,
          "Háttatal's prose: when the head stave is a vowel, the props are "
          "vowels too")
    check("a vowel does not alliterate with a consonant",
          N.alliterates(A_INITIAL_WORD, ND_WORD) is False)
    check("j- is a consonant here, not a vowel",
          N.alliterates(MERGED_WORD, A_INITIAL_WORD) is False
          and N.alliterates(MERGED_WORD, J_WORD_2) is True)


def test_cluster_rule_against_canon():
    # HÁTTATAL BLOCK: typed, kept pending the owner's word.
    print("\n5. Old Norse — the TRADITION test: the cluster rule on Snorri")

    def naive_stave(w):
        """What the module would say WITHOUT the sk/sp/st rule."""
        s = N.syllabify(w)
        return None if not s else (s[0].onset[0] if s[0].onset else "")

    for odd, even, stave in CLUSTER_COUPLETS:
        got, head, detail = N.couplet_alliteration(odd, even)
        check(f"{odd[:30]:<30} has exactly 2 stuðlar", got == 2, detail)
        check(f"   ...on the {stave!r} stave", head == stave, f"got {head!r}")
        naive_head = next(naive_stave(w) for w in non._tokens(even)
                          if non._norm(w) not in non.PARTICLES)
        naive = sum(1 for w in non._tokens(odd)
                    if non._norm(w) not in non.PARTICLES
                    and naive_stave(w) == naive_head)
        check(f"   ...and WITHOUT the rule it would be {naive}, which is wrong",
              naive == 3,
              "Snorri: 'en rangt er, ef þessir stafir standa fyrir samstöfur "
              "oftar ... en svá í fjórðungi vísu'")


def test_snorris_own_worked_examples():
    print("\n6. Old Norse — Snorri's own two worked examples, and the "
          "distinction between them")
    # HÁTTATAL BLOCK: the next four checks are typed, kept pending the
    # owner's word.
    # "Hér er svá: jörð, fyrð ... Þessa setning hljóðfalls köllum vér
    #  skothending." — Háttatal prose, after stanza 1.
    check("jörð : fyrðum IS a skothending",
          N.skothending("jörð", "fyrðum") is True)
    check("jörð : fyrðum is NOT an aðalhending",
          N.adalhending("jörð", "fyrðum") is False,
          "they are different relations; a module that conflates them is "
          "useless")
    # "Svá er hér: rofs, ofs ... Þetta heita aðalhendingar."  rofs is the
    # SECOND element of the compound friðrofs, so it needs index 1.
    check("friðrofs : ofsa IS an aðalhending",
          N.adalhending("friðrofs", "ofsa", ia=1) is True)
    check("friðrofs : ofsa is NOT a skothending",
          N.skothending("friðrofs", "ofsa", ia=1) is False)
    # End of the Háttatal block's checks in this section. The pairs below are
    # cited words; each pair's letters are hand-checked, and the CONTROL
    # states the check.
    check("CONTROL: the cited pairs hold the letters their checks name",
          TT_WORD[2:4] == TT_WORD_2[3:5] == "tt"
          and TT_WORD[1] != TT_WORD_2[2]
          and RD_WORD[1:4] == RD_WORD_2[1:4] and RD_WORD[0] != RD_WORD_2[0]
          and NN_WORD[1:] == NN_WORD_2[1:4] and NN_WORD[0] != NN_WORD_2[0]
          and OPEN_WORD[1:] == OPEN_WORD_2[1:]
          and OPEN_WORD[-1] in LONG_LETTERS
          and not set(MERGED_WORD[1:]) & set(GEMINATE_BARE_WORD))
    check("two vowels before one geminate is a skothending",
          N.skothending(TT_WORD, TT_WORD_2) is True)
    check("one vowel before one cluster is an aðalhending",
          N.adalhending(RD_WORD, RD_WORD_2) is True)
    check("   ...and is NOT a skothending",
          N.skothending(RD_WORD, RD_WORD_2) is False)
    check("a pair that shares nothing is False, in both relations",
          N.skothending(MERGED_WORD, GEMINATE_BARE_WORD) is False
          and N.adalhending(MERGED_WORD, GEMINATE_BARE_WORD) is False)
    # The onsets must DIFFER. Identity is not rhyme, and Háttatal's prose
    # says so seven centuries before doctrine 3.
    check("a word does not hend with itself",
          N.adalhending(NN_WORD, NN_WORD) is False
          and N.skothending(NN_WORD, NN_WORD) is False,
          "Háttatal's prose: the initial letters must distinguish the words")
    check("but the same rime after another onset does",
          N.adalhending(NN_WORD, NN_WORD_2) is True)
    check("an open syllable has no hending: no consonant follows the vowel",
          N.adalhending(OPEN_WORD, OPEN_WORD_2) is False)


def test_demonstration_stanzas():
    # HÁTTATAL BLOCK: typed, kept pending the owner's word.
    print("\n7. Old Norse — the TRADITION test: both demonstration stanzas")
    for name, st in (("Háttatal 1", HATTATAL_1), ("Háttatal 2", HATTATAL_2)):
        res = N.stanza(st)
        for i, (kind, v, detail) in enumerate(res, 1):
            want = "skot" if i % 2 else "adal"
            check(f"{name} L{i} carries its {want}hending",
                  kind == want and v is True, detail)
        # the two relations are not interchangeable: an odd line's skothending
        # must NOT also read as an aðalhending, or the test proves nothing.
        for i in (1, 3, 5, 7):
            v, _d = N.line_hending(st[i - 1], "adal", ae_merged=True)
            check(f"{name} L{i} is NOT an aðalhending line", v is not True)


def test_couplet_alliteration_on_canon():
    # HÁTTATAL BLOCK: typed, kept pending the owner's word.
    print("\n8. Old Norse — twelve staves to a stanza, three to a couplet")
    for name, st in (("Háttatal 1", HATTATAL_1), ("Háttatal 2", HATTATAL_2)):
        for k in range(0, 8, 2):
            got, head, detail = N.couplet_alliteration(st[k], st[k + 1])
            check(f"{name} couplet {k // 2 + 1}: exactly 2 stuðlar", got == 2,
                  detail)
    # Without Snorri's own málfylling list this reads THREE vowel-initial
    # words in his own line and reports the stanza as malformed.
    got, head, _d = N.couplet_alliteration(HATTATAL_1[4], HATTATAL_1[5])
    check("the vowel couplet works and `ok` does not count as a stuðill",
          got == 2 and head == "",
          "Snorri licenses an extra vowel initial in málfylling: 'ek, - eða "
          "svá: en, er, at, í, á, of, af, um'")
    raw = sum(1 for w in non._tokens(HATTATAL_1[4])
              if N.alliterating_unit(w) == "")
    check("   ...and without the list it would be 3, which Snorri calls rangt",
          raw == 3, f"vowel-initial words in the line: {raw}")


def test_the_merger_is_refused_not_resolved():
    print("\n9. Old Norse — doctrine 53: the ǫ/ø -> ö merger, per RELATION")
    check("CONTROL: each classical respelling changes its cited word",
          CLASSICAL_MERGED != MERGED_WORD
          and CLASSICAL_MERGED_SAME != MERGED_WORD_2
          and CLASSICAL_MERGED_OTHER != MERGED_WORD_2
          and CLASSICAL_AE_OTHER != AE_WORD_2)
    check("the module recognises the merged orthography from the text",
          N.merged_orthography(STANZA) is True
          and N.merged_orthography(STANZA.replace("ö", "ǫ")) is False,
          "a cited stanza, and the same stanza with every ö written ǫ")
    # ö stands for either ǫ or ø, so two ö-words might be the same vowel or
    # not. aðalhending needs to know; it must refuse rather than manufacture.
    check("aðalhending on two merged vowels is None, NOT True",
          N.adalhending(MERGED_WORD, MERGED_WORD_2) is None,
          "returning True would assert an identity the edition destroyed")
    # The same pair spelled out resolves in both directions. These spellings
    # are built here, and they test the MECHANISM.
    check("spelled ǫ : ǫ it resolves to True",
          N.adalhending(CLASSICAL_MERGED, CLASSICAL_MERGED_SAME) is True)
    check("spelled ǫ : ø it resolves to False",
          N.adalhending(CLASSICAL_MERGED, CLASSICAL_MERGED_OTHER) is False,
          "'this edition cannot tell me' and 'these vowels differ' are "
          "different answers")
    # Skothending is a consonant relation and stays definite wherever the two
    # vowels are written differently.
    check("skothending across the merger stays definite",
          N.skothending(MERGED_WORD, RD_WORD_2) is True,
          "no reading of ö is a, so the merger cannot touch this verdict")
    check("and its aðalhending verdict is definite too, and False",
          N.adalhending(MERGED_WORD, RD_WORD_2) is False)
    # The residue: two IDENTICAL merged graphemes could be ǫ:ǫ or ǫ:ø, so
    # whether the vowels DIFFER is also unknown. Narrow, and not nothing.
    check("skothending on two identical merged graphemes is None",
          N.skothending(MERGED_WORD, MERGED_WORD_2) is None,
          "the merger is harmless for skothending, not weightless")
    # æ stands for œ in the same editions, so it is ambiguous only once the
    # orthography is declared. stanza() infers it from the text.
    check("æ is exact by default", N.adalhending(AE_WORD, AE_WORD_2) is True)
    check("æ is ambiguous once the merged orthography is declared",
          N.adalhending(AE_WORD, AE_WORD_2, ae_merged=True) is None,
          "classically æ and œ are different vowels, so the merged text "
          "would manufacture this aðalhending")
    check("spelled œ it resolves to False",
          N.adalhending(AE_WORD, CLASSICAL_AE_OTHER) is False)


def test_vowel_initial_onsets_and_the_branch_that_never_fired():
    print("\n9b. Old Norse — when BOTH onsets are empty, the vowel is the "
          "initial letter")
    # Háttatal's rule that the initial letters distinguish the words was read
    # as onset-TUPLE inequality, so two vowel-initial words both had onset ()
    # and compared equal. Twelve real
    # sagadb lines came back False on a skothending because of it. Fixing it
    # raised observed 51.54% -> 55.63% while the null max rose only 34.81% ->
    # 37.20%, so the gap GREW +16.72 -> +18.43: it bought lift, not yield
    # (doctrine 61). Aðalhending was bit-for-bit identical, as registered.
    check("CONTROL: every cited word here begins with a vowel; the five "
          "pairs begin on different vowels, the last two pairs on one",
          all(w[0].lower() in VOWEL_LETTERS
              for pair in (*VOWEL_INITIAL_PAIRS, SAME_VOWEL_PAIR,
                           SAME_MERGED_PAIR) for w in pair)
          and all(a[0].lower() != b[0].lower()
                  for a, b in VOWEL_INITIAL_PAIRS)
          and SAME_VOWEL_PAIR[0][0] == SAME_VOWEL_PAIR[1][0]
          and SAME_MERGED_PAIR[0][0].lower() == SAME_MERGED_PAIR[1][0] == "ö")
    for k, (a, b) in enumerate(VOWEL_INITIAL_PAIRS, 1):
        check(f"vowel-initial pair {k} of 5 is a skothending, not an onset "
              "collision",
              N.skothending(a, b, ae_merged=True) is True)
    # THE CHECKS BELOW EXIST BECAUSE THE CELL THAT MEASURED THE FIX FOUND
    # THESE TWO ARMS FIRED ZERO TIMES ON THE CORPUS. All 13 pairs that reached
    # the empty-onset branch had DIFFERENT vowels, so the other two outcomes
    # rested on argument alone. Each pair is two cited words that no line of
    # the corpus sets against each other.
    a, b = SAME_VOWEL_PAIR
    check("same vowel and no onset either: nothing distinguishes them",
          N.adalhending(a, b, ae_merged=True) is False
          and N.skothending(a, b, ae_merged=True) is False,
          "an aðalhending needs the initial letters to DISTINGUISH the words, "
          "and two vowel-initial words with the same vowel do not")
    a, b = SAME_MERGED_PAIR
    check("same MERGED grapheme and no onset: refuses, never decides",
          N.adalhending(a, b, ae_merged=True) is None
          and N.skothending(a, b, ae_merged=True) is None,
          "ö : ö cannot say whether the vowels are the same OR different, so "
          "neither predicate may answer")
    check("but a merged grapheme against a disjoint one stays DEFINITE",
          N.skothending(SAME_MERGED_PAIR[0], GEMINATE_BARE_WORD,
                        ae_merged=True) is True,
          "ö reads {ǫ,ø} and i reads {i}; the sets are disjoint, so the "
          "vowels differ whichever way the merger resolves")


def test_vowel_length_position():
    print("\n10. Old Norse — the vowel-length position, taken and declared")
    # Length is phonemic here, so a and á are two vowels, not one vowel twice.
    check("a : á is NOT an aðalhending — length is a phoneme",
          N.adalhending(SHORT_A_WORD, LONG_A_WORD) is False)
    check("a : á IS a skothending — two different vowels is what it asks for",
          N.skothending(SHORT_A_WORD, LONG_A_WORD) is True,
          "the alternative reading, that a bare quantity contrast is too weak "
          "to be heard as a hending, is defensible and is NOT taken; it is "
          "declared in skothending.__doc__")
    doc = " ".join(N.skothending.__doc__.split())
    check("the position is stated in the docstring, not left to the reader",
          "vowel length is phonemic in Old Norse" in doc
          and "is NOT taken" in doc)
    # The docstring's example is the cited short-a word against the same
    # word with its vowel written long.
    check("and the docstring's own example obeys the onset rule",
          N.skothending(SHORT_A_WORD, LENGTHENED_WORD) is False
          and f"{SHORT_A_WORD} : {LENGTHENED_WORD}" in doc,
          "one onset, so it is not a hending at all — Háttatal's prose: the "
          "initial letters must distinguish the words")
    check("a long vowel and a diphthong are both heavy",
          N.syllabify(OPEN_WORD)[0].moras == 2
          and N.syllabify(EI_WORD)[0].moras == 2)


def test_prominence_is_stress_and_weight_is_not():
    print("\n11. Old Norse — doctrine 35: prominence is stress, weight is not")
    check("stress is fixed on the first syllable of the word",
          [s.prominence for s in N.syllabify(FINAL_CLUSTER_WORD)] == [1, 0]
          and [s.prominence for s in N.syllabify(FOUR_SYLLABLE_COMPOUND)]
          == [1, 0, 0, 0])
    check("prominences() returns a real stress pattern (Old Norse HAS stress)",
          N.prominences(ND_WORD) == [1, 0])
    # The reason they are two fields: a stressed syllable can be light and an
    # unstressed one heavy, and one field cannot hold both.
    check("a stressed-LIGHT syllable, then an unstressed-HEAVY one",
          [s.prominence for s in N.syllabify(S_VOWEL_WORD)] == [1, 0]
          and [s.moras for s in N.syllabify(S_VOWEL_WORD)] == [1, 2],
          "collapsing weight into prominence would erase exactly this")
    check("a closed syllable is heavy even with a short vowel",
          N.syllabify(ND_WORD)[0].moras == 2)
    check("a hyphen marks a compound, and its second element is stressed",
          [s.prominence for s in N.syllabify(HYPHEN_COMPOUND)] == [1, 1]
          and [s.prominence for s in N.syllabify(ONE_WORD_COMPOUND)] == [1, 0],
          "a cited hyphenated compound, and the same compound written as one "
          "word: unhyphenated, the module has no morphology and says so")


def test_enclisis_is_reported_not_smoothed():
    # HÁTTATAL BLOCK: typed, kept pending the owner's word.
    print("\n12. Old Norse — six syllables, and the line that has seven")
    for i, ln in enumerate(HATTATAL_1[1:], 2):
        check(f"Háttatal 1 L{i} scans to six", len(N.scan(ln)) == 6,
              ".".join(x["syllable"].text for x in N.scan(ln)))
    # Snorri says six ("Hverju vísuorði fylgja sex samstöfur") and his own
    # printed line 1 has seven: `sá er` is one metrical syllable, `sás`.
    sc = N.scan(HATTATAL_1[0])
    check("L1 reports SEVEN rather than silently forcing six", len(sc) == 7,
          ".".join(x["syllable"].text for x in sc) + " — `sá er` = `sás`, "
          "which needs morphology this module does not have")
    check("and the hending is unaffected, being anchored to the penult",
          N.line_hending(HATTATAL_1[0], "skot", ae_merged=True)[0] is True)


def test_notation_report():
    print("\n13. Old Norse — what the orthography check can and cannot see")
    stripped = _strip_accents(STANZA)
    check("CONTROL: each built text differs from the cited words it is "
          "built from",
          all(_modernise(w) != w for w in
              (FINAL_K_WORD, FINAL_T_WORD, ETH_R_FINAL_WORD,
               FINAL_CLUSTER_WORD, T_R_FINAL_WORD))
          and any(c in LONG_LETTERS for c in STANZA)
          and not any(c in LONG_LETTERS for c in stripped)
          and len(stripped.split()) >= 8)
    r = N.notation_report(" ".join(STANZA.split("\n")))
    check("it names the ö merger on a cited stanza",
          any("ö present" in x for x in r), str(r)[:90])
    # The -ur heuristic was replaced by a four-pair function-word statistic
    # calibrated on a MATCHED pair -- egils_saga.on.xml against the modernised
    # egils_saga.is.xml, same saga, ~70k tokens each. It separates by ~5000x
    # where -ur separated by 15x AND flagged the Old Norse text, because Old
    # Norse has its own legitimate -ur (r-stem genitives, feminine plurals).
    # OLD is thirty-two cited function words; NEW is the same words with this
    # file's three modernising changes.
    modern = NEW + " " + _modernise(T_R_FINAL_WORD)
    check("a modernised text is named, with the consequence",
          any("MODERNISED" in x and "unrecoverable" in x
              for x in N.notation_report(modern)),
          str(N.notation_report(modern))[:110])
    check("an Old Norse text is not, AND the -ur flag is suppressed",
          any("not modernised" in x for x in N.notation_report(OLD))
          and not any("-ur" in x for x in N.notation_report(OLD)),
          str(N.notation_report(OLD))[:110])
    check("a MIXED text gets both counts and no verdict",
          any("MIXED" in x and "no verdict" in x
              for x in N.notation_report(OLD + " " + " ".join(
                  NEW.split()[:12]))),
          "modernised prose around archaised verse is the usual cause, and "
          "that is information the caller needs, not a call to make here")
    # The boundary is CLOSED at 0.50 toward MODERNISED, and a boundary nobody
    # tests is a boundary nobody chose. An exact half-and-half text reads as
    # modernised, which is the safe direction: it names a consequence.
    check("the 0.50 boundary is closed toward MODERNISED and is tested",
          any("MODERNISED" in x
              for x in N.notation_report(OLD + " " + NEW)),
          str(N.notation_report(OLD + " " + NEW))[:100])
    # Doctrine 16/20: a statistic calibrated on ~6000 observations may not
    # answer on 1. The old heuristic answered on any input at all.
    few = " ".join((_modernise(T_R_FINAL_WORD), _modernise(FINAL_CLUSTER_WORD),
                    LONG_A_WORD))
    check("too few function words REFUSES rather than deciding",
          any("NOT ENOUGH EVIDENCE" in x for x in N.notation_report(few)),
          str(N.notation_report(few))[:110])
    # A cited þ word with þ written th, the cited conjunction, and a cited ð
    # word with ð written dh: no þ or ð anywhere.
    th_text = " ".join((THORN_WORD.replace("þ", "th"), FINAL_K_WORD,
                        ETH_R_FINAL_WORD.replace("ð", "dh")))
    check("th/dh fires only when there is NO þ/ð anywhere",
          any("'th'/'dh' present" in x for x in N.notation_report(th_text)),
          str(N.notation_report(th_text))[:110])
    check("and a compound seam in a þ/ð text does NOT fire it",
          not any("substitution" in x
                  for x in N.notation_report(" ".join(
                      (TH_SEAM_WORD, DH_SEAM_WORD, FINAL_K_WORD, THORN_WORD)))),
          "two cited compounds, one t+h and one d+h across the seam -- both "
          "were false positives on a text that writes þ/ð 874 times")
    check("it flags accent-stripped text",
          any("accent-stripped" in x for x in N.notation_report(stripped)),
          "the cited stanza with its accents stripped")
    check("   ...and not the same stanza with its accents",
          not any("accent-stripped" in x for x in r))
    check("it reports out-of-inventory words as REFUSED",
          any("REFUSED" in x for x in N.notation_report(f"{W_FORM} {C_FORM}")))
    check("an empty report is declared to prove nothing",
          "PROVES NOTHING" in N.notation_report.__doc__,
          "a substitution that writes only legal letters cannot be detected")


def test_no_english_resource():
    print("\n14. nothing here falls back to English")
    import ast
    import inspect
    tree = ast.parse(inspect.getsource(non))
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module.split(".")[0])
    check("quality.phonology.non imports no English resource",
          "lyric_harness" not in mods and "cmudict" not in mods,
          f"imports: {sorted(mods)}")
    check("and it registers itself under 'non'",
          non.OldNorse.language == "non")


if __name__ == "__main__":
    for fn in (test_declares_itself,
               test_syllabification,
               test_refusal,
               test_alliteration_clusters,
               test_cluster_rule_against_canon,
               test_snorris_own_worked_examples,
               test_demonstration_stanzas,
               test_couplet_alliteration_on_canon,
               test_the_merger_is_refused_not_resolved,
               test_vowel_initial_onsets_and_the_branch_that_never_fired,
               test_vowel_length_position,
               test_prominence_is_stress_and_weight_is_not,
               test_enclisis_is_reported_not_smoothed,
               test_notation_report,
               test_no_english_resource):
        fn()
    print("=" * 62)
    if FAILURES:
        print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
        sys.exit(1)
    print("all Old Norse phonology regressions pass")
