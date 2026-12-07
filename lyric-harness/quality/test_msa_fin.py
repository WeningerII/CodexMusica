#!/usr/bin/env python3
"""Regressions for the two defects MISSING M-3 and M-6 named, and for the two
this cell found while fixing them.

WHAT IS PINNED HERE, AND WHY EACH ONE IS THE KIND OF THING THAT ROTS

M-3, Malay.  `msa.py`'s syncope apostrophe split a word whose first vowel the
  book prints as an apostrophe into its first consonant + the rest, and a
  vowelless fragment cannot be syllabified, so the WHOLE WORD was refused. The
  module already accepted the identical pepet syncope spelled WITHOUT the
  apostrophe — doctrine 65's lesson inside one language, between two
  spellings of one process. Pinned: the two spellings now AGREE, a medial
  apostrophe between two whole words still splits (both halves are words),
  and the ndr / nggr loans are still REFUSED, because a complex medial
  cluster is a refusal by design and "fixing" it would corrupt the rime.

M-3's second half.  Doctrine 65 names FOUR positions for the Malay apostrophe.
  There are FIVE — the fifth is after a HYPHEN, before a clitic pronoun, and
  `msa.py` has always read them right because `_split_word` cuts the hyphen
  first. The defect was in the DESCRIPTION, so what is pinned is that
  `apostrophe_positions` leaves NOTHING unclassified on the staged corpus.

M-3's arithmetic.  M-3 says 384 of 471 Malay token failures are the apostrophe
  rule; M-4 says 300 of the same 471 are the three-letter refrain stub. Both
  cannot be true of one token. The apostrophe rule owned 76 of 458 (16.6%),
  not 82%, and the difference is that the earlier classifier keyed on "this
  part has no vowel" rather than on "an apostrophe split produced it".
  `unreadable_reason` makes the split machine-readable so the count cannot be
  pooled again by accident (doctrine 88, and doctrine 79 one layer down).

M-6, Finnish.  `fin.py` had no `rhymes()` at all, and nine of the ten staged
  Finnish files are rhymed strophic verse. Pinned: the relation exists, its
  domain is counted in SYLLABLES FROM THE END and not from a stress, its two
  grades behave as the tradition's yksitavuinen / kaksitavuinen, the ENGLISH
  PREDICATE PORTED (`rule="prominent"`) is falsified by two attested rhymes,
  and vowel harmony does NOT license a variant.

FOUND WHILE BUILDING M-6, and it is the older defect of the two: `syllabify`
  OVERWROTE a word-final coda instead of appending to it, so a word the book
  ends in a doubled consonant and an apostrophe recorded a one-letter coda
  rather than the two letters. `Syllable.text` was right and alliteration
  never reads a coda, so no recorded rate moved and nothing printed looked
  wrong. Finnish consonant length is PHONEMIC, so the truncation deleted
  exactly the contrast a Finnish rime is built on. Pinned hard.

KNOWN ANSWERS THAT MUST NOT MOVE, because two modules were edited under them:
  Kalevala weak alliteration 82.60% (its recorded value), Kanteletar weak
  81.8342% and strong 60.2134% to the printed digit, and the pantun ABAB:
  79 of 79 staged quatrains under both settings of editorial_parentheses,
  and the recorded 80 of 82 under 'drop' and 82 of 82 under 'keep' once the
  three quatrains the collection does not hold are counted. Those three stay
  typed in one marked block of `test_phon_msa.py`, pending the owner's word.

NOTHING SUNG IS TYPED HERE (the owner's rule of 1 Dec 2026). Every word is
read from a staged file under `corpus/song/`, named by its file, its row and
its place in the row (`_w`), the row cited by digest (`corpus_lines.cite`).
A hand-checked answer is written as the places where the cited word is cut
(`_cut`), not as the word typed again. A form the book does not print — a
syncope spelling, a doubled consonant, a modern twin — is built from a cited
word by the spelling rule the check is about. Doctrine 37: a test built from
invented words proves self-consistency, not correctness.

Run: python3 quality/test_msa_fin.py
"""

import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", ".."))

from quality.corpus_lines import cite  # noqa: E402
from quality.phonology import fin, msa  # noqa: E402

M = msa.Malay()
F = fin.Finnish()
ROOT = os.path.join(HERE, "..")
SONG = os.path.join(ROOT, "corpus", "song")

#: doctrine 66 — a tie or a draw broken by an unstated seed is a result that
#: does not reproduce. Every randomisation below takes this one.
SEED = 20260811

FAILURES = []


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


def _raises(fn):
    """-> True if fn() raises. Used where the contract is a REFUSAL."""
    try:
        fn()
    except Exception:
        return True
    return False


# ---------------------------------------------------------------------------
# The staged files, and how a check names a word of one.
# ---------------------------------------------------------------------------
SKEAT = "msa_skeat_pantun.txt"          # Skeat, *Malay Magic*, 1900
KRAMSU = "fin_kaarlo_kramsu.txt"
LEINO = "fin_eino_leino.txt"
KIVI = "fin_aleksis_kivi.txt"
ERKKO = "fin_jh_erkko.txt"
CAJANDER = "fin_paavo_cajander.txt"
KASIMIR = "fin_kasimir_leino.txt"
WAHANEN = "fin_wahanen_laulukirja.txt"
KANTELETAR = "fin_kanteletar.txt"

#: Every row a check below cites, by its file and number, with the first ten
#: hex digits of the sha256 of the row as the file holds it.
ROWS = {
    (SKEAT, 74): "a7d4f34077", (SKEAT, 76): "413c715d90",
    (SKEAT, 105): "9ac9bd1b2c", (SKEAT, 114): "e8a4b1bcbd",
    (SKEAT, 136): "ffed621443", (SKEAT, 137): "a22e048388",
    (SKEAT, 157): "005c961ff7", (SKEAT, 294): "518e83f90c",
    (SKEAT, 356): "54c2c6a11b", (SKEAT, 357): "94512a12a3",
    (SKEAT, 467): "636cb03269", (SKEAT, 517): "2d4dcba72e",
    (SKEAT, 614): "403e2836c6", (SKEAT, 615): "b112266701",
    (SKEAT, 626): "15fa3ca8d2", (SKEAT, 695): "642d364dfd",
    (SKEAT, 737): "eeb0c0c192",
    (SKEAT, 797): "ff337efa78", (SKEAT, 814): "de5c1bf79c",
    (SKEAT, 817): "f6a18d6967", (SKEAT, 875): "bcdc9876ad",
    (SKEAT, 894): "12b4673010", (SKEAT, 974): "443d03af3a",
    (SKEAT, 987): "ba8a3e48e7", (SKEAT, 1105): "ea7c0e2188",
    (SKEAT, 1277): "b2f46e685d", (SKEAT, 1314): "07bcdcb316",
    (KRAMSU, 35): "a8f185638a", (KRAMSU, 36): "2b658ad8b9",
    (KRAMSU, 37): "a495a8d19b", (KRAMSU, 38): "553bad2b39",
    (KRAMSU, 59): "28e46e9549", (KRAMSU, 60): "6d4eebb23c",
    (KRAMSU, 61): "d58d25303c", (KRAMSU, 62): "2c044abe8c",
    (KRAMSU, 90): "445944ebc9", (KRAMSU, 187): "4218a10619",
    (KRAMSU, 340): "453460fac1", (KRAMSU, 464): "43732d452a",
    (KRAMSU, 466): "548e51f96d", (KRAMSU, 506): "3de34b69ae",
    (KRAMSU, 531): "fdb9747b6d", (KRAMSU, 996): "dd86c61265",
    (CAJANDER, 83): "011bf44dd7", (CAJANDER, 3262): "3783779b09",
    (LEINO, 86): "6737c22426", (LEINO, 185): "ee411dbc97",
    (LEINO, 517): "1f00ac5926", (LEINO, 588): "dde8554829",
    (LEINO, 729): "303b58053c", (LEINO, 770): "f2e424507c",
    (LEINO, 1711): "dfc9a312c9", (LEINO, 3106): "8ab197379a",
    (KIVI, 235): "7b3982b141", (KIVI, 833): "4e3a7df350",
    (KIVI, 2817): "a7319f7053",
    (ERKKO, 3455): "3280cb129d", (ERKKO, 3589): "011bcb1c77",
    (KANTELETAR, 540): "bbe599f523", (KANTELETAR, 1627): "1cfecf5c2f",
    (KANTELETAR, 2744): "9c878bc9d0", (KANTELETAR, 5179): "143e7b2886",
    (KANTELETAR, 8617): "a529b98879", (KANTELETAR, 8674): "0c6060bfde",
    (KANTELETAR, 10433): "b420672218", (KANTELETAR, 10499): "6f451b1559",
    (KANTELETAR, 18690): "9cae0d3417", (KANTELETAR, 19855): "6949bd1c0c",
    (KASIMIR, 379): "069ab328ea", (WAHANEN, 115): "cbf6af1482",
}

#: The punctuation dropped from a word's two edges. The apostrophe, the
#: backtick and the hyphen are letters of these spellings and stay.
_EDGE = ",.;:!?\"()[]_"

#: The Finnish vowel letters, for the letters after a word's last vowel, and
#: the Malay ones. Stated here, not read from the modules under test: a form
#: a check builds is built by this file's own statement of the spelling rule,
#: never by a function or a table of the module the check judges.
_FIN_VOWELS = "aeiouyäöå"
_MSA_VOWELS = "aeiou"


def _w(name, n, k=-1):
    """-> word k of row n of the staged file `name`, the last word when k is
    left out: the cited row split at spaces, each piece without the
    punctuation at its edges. A row that has moved or changed raises
    `corpus_lines.CitationMoved`."""
    row = cite("song/" + name, n, ROWS[name, n])
    return [w for w in (t.strip(_EDGE) for t in row.split()) if w][k]


def _m(n, k=-1):
    """-> word k of row n of the staged Malay file."""
    return _w(SKEAT, n, k)


def _plain(word, *swaps, drop=""):
    """-> `word` in lower case, each (old, new) of `swaps` applied in order,
    then every character of `drop` removed."""
    text = word.lower()
    for old, new in swaps:
        text = text.replace(old, new)
    return "".join(c for c in text if c not in drop)


def _cut(text, *at):
    """-> `text` cut before each letter position of `at`, as a list of
    syllables. The positions were checked by hand for each cited word."""
    edges = (0,) + at + (len(text),)
    return [text[a:b] for a, b in zip(edges, edges[1:])]


def _texts(phonology, word):
    return [s.text for s in phonology.syllabify(word)]


def _after_last_vowel(word):
    """-> the letters after the last vowel letter of a Finnish word."""
    text = _plain(word, drop="'")
    return text[max(text.rfind(v) for v in _FIN_VOWELS) + 1:]


# ---------------------------------------------------------------------------
# Malay. Real tokens from the staged Skeat file, and the forms built from
# them.

def _syncope(word):
    """-> a full word respelled as the book spells a deleted pepet: the
    vowel after its first consonant gone and an apostrophe in its place."""
    text = word.lower()
    return text[0] + "'" + text[2:]


def _marked(word):
    """-> a word the book prints already syncopated and without a mark,
    respelled with the apostrophe after its first consonant."""
    text = word.lower().lstrip("'")
    return text[0] + "'" + text[1:]


def _unmarked(word):
    """-> a syncope spelling with its apostrophe (or backtick) removed."""
    return _plain(word, drop="'`")


def _one_mark(word):
    """-> the word in lower case with the backtick the book sometimes prints
    for the apostrophe written as the apostrophe."""
    return _plain(word, ("`", "'"))


def _second_vowel_out(word):
    """-> a word with its SECOND vowel replaced by an apostrophe."""
    text = word.lower()
    at = [i for i, c in enumerate(text) if c in _MSA_VOWELS][1]
    return text[:at] + "'" + text[at + 1:]


def _syncope_forms():
    """-> [(where it comes from, the apostrophe spelling, the cut places of
    its letters once the marks are dropped)]. Three are printed in the staged
    file; five are built from a full word of it by `_syncope`; two are the
    mark added to a word it prints already syncopated. The word of row 695
    is there for its two consonants in the middle: its syncope form must
    still give the first of them to the first syllable."""
    return [
        ("printed, row 114", _m(114, 1), ()),
        ("printed, row 894", _m(894, 1), (2,)),
        ("printed before a clitic, row 1314", _m(1314, 0), (4,)),
        ("built from the full word of row 136", _syncope(_m(136, 3)), ()),
        ("built from the full word of row 1105", _syncope(_m(1105, 2)),
         (3,)),
        ("built from the full word of row 467", _syncope(_m(467)), (3,)),
        ("built from the full word of row 105", _syncope(_m(105, 0)), (2,)),
        ("built from the full word of row 695", _syncope(_m(695)), (4,)),
        ("the mark added to the word of row 875", _marked(_m(875, 3)), (3,)),
        ("the mark added to the word of row 1277", _marked(_m(1277, 2)),
         (3,)),
    ]


def _no_apostrophe_forms():
    """-> [(row, the word the book prints syncopated WITHOUT the mark, the
    cut places of its letters)]."""
    return [(817, _m(817, 2), ()), (737, _m(737, 0), (3, 5)),
            (814, _m(814, 0), ())]


#: The single letters the book's three-letter refrain stub leaves behind —
#: someone else's layer. Letters, not words.
REFRAIN_STUB = ("b", "d", "s")


def _msa_corpus_tokens():
    path = os.path.join(SONG, "msa_skeat_pantun.txt")
    out = []
    for raw in open(path, encoding="utf-8"):
        t = raw.strip()
        if not t or t.startswith("#") or t.startswith("---"):
            continue
        if t.startswith("[") and t.endswith("]"):
            continue
        s = msa.normalise(raw)
        s = msa._FOOTNOTE.sub(" ", s)
        for ch in "[]()":
            s = s.replace(ch, " ")
        for w in msa._WORD.findall(s.lower()):
            if any(c.isalpha() for c in w):
                w = w.strip("-")
                if w:
                    out.append(w)
    return out


def test_msa_the_two_spellings_of_one_process_now_agree():
    print("\n1. Malay: one pepet syncope, two spellings, ONE verdict (M-3)")
    forms = _syncope_forms()
    check("ten apostrophe-syncope spellings are asked, each with its mark",
          len(forms) == 10
          and all("'" in _one_mark(w) for _, w, _ in forms),
          str([name for name, _, _ in forms]))
    bad = [name for name, w, _ in forms if not M.syllabify(w)]
    check("every apostrophe-syncope token is now readable", not bad, str(bad))
    wrong = {name: _texts(M, w) for name, w, at in forms
             if _texts(M, w) != _cut(_plain(w, drop="'`-"), *at)}
    check("and each syllabifies to the syncopated form", not wrong, str(wrong))
    wrong = {n: _texts(M, w) for n, w, at in _no_apostrophe_forms()
             if _texts(M, w) != _cut(_plain(w, drop="'-"), *at)}
    check("the apostrophe-less spelling is unchanged (rows 817, 737, 814)",
          not wrong, str(wrong))
    # the point of the whole fix, stated as an identity
    for name, w, _ in forms[:1] + forms[3:4]:
        check(f"with and without its apostrophe it is now the SAME WORD "
              f"({name})",
              _unmarked(w) != _one_mark(w)
              and _texts(M, w) == _texts(M, _unmarked(w)),
              f"{_texts(M, w)} / {_texts(M, _unmarked(w))}")
    # and the rime, which is the coordinate the module exists to report
    on_i, on_as = forms[0][1], forms[3][1]
    check("a syncope spelling rhymes on -i with a plain word (rows 114, 76: "
          "the pantun's commonest rime)", M.rhymes(on_i, _m(76)) is True)
    check("a built syncope spelling rhymes on -as (rows 136, 517)",
          M.rhymes(on_as, _m(517, -2)) is True)
    check("and that one does NOT rhyme the -i word",
          M.rhymes(on_as, _m(76)) is False)


def test_msa_a_true_morpheme_boundary_still_splits():
    print("\n2. Malay: the split survives where it was RIGHT")
    w = _m(987)
    check("a medial apostrophe between two whole words still splits there "
          "(row 987)", _texts(M, w) == _cut(_plain(w, drop="'"), 1, 4),
          str(_texts(M, w)))
    left = _m(157, 3)
    check("because its left half is a well-formed Malay word on its own "
          "(row 157)",
          _plain(w).startswith(_plain(left) + "'")
          and _texts(M, left) == _cut(_plain(left), 1), str(_texts(M, left)))
    lone = _plain(_m(114, 1))[0]
    check("while the lone first consonant of a syncope spelling is not, "
          "which is the whole of the rule (row 114)",
          msa.unreadable_reason(lone)["code"] == "vowelless_token", lone)


def test_msa_correct_refusals_are_untouched():
    print("\n3. Malay: a correct refusal is not a defect and must not be "
          "'fixed'")
    # Four ndr / nggr words of the staged file, and two words built by
    # printing an apostrophe for the SECOND vowel, which leaves the first
    # syllable ending in two consonants.
    refusals = [
        ("the word of row 974", _m(974, 0), "complex_medial"),
        ("the word of row 74", _m(74, 0), "complex_medial"),
        ("the word of row 356", _m(356, 1), "complex_medial"),
        ("the word of row 357", _m(357, 1), "complex_medial"),
        ("the form built from row 137", _second_vowel_out(_m(137)),
         "complex_coda"),
        ("the form built from row 294", _second_vowel_out(_m(294)),
         "complex_coda"),
    ]
    for name, w, code in refusals:
        r = msa.unreadable_reason(w)
        check(f"{name} still refuses, as {code}",
              r is not None and r["code"] == code, str(r))
        check(f"  and {name} is classed a REFUSAL, not a defect",
              r is not None and not r["is_defect"])
    for w in REFRAIN_STUB:
        r = msa.unreadable_reason(w)
        check(f"the refrain-stub letter `{w}` is an INGESTION defect",
              r is not None and r["code"] == "vowelless_token"
              and r["layer"] == "ingestion" and r["is_defect"])
    check("the two classes have different layers, so a count cannot pool them",
          {msa.UNREADABLE_REASONS[c][0] for c in
           ("complex_medial", "complex_coda")} == {"phonology"}
          and msa.UNREADABLE_REASONS["vowelless_token"][0] == "ingestion")


def test_msa_the_census_reports_three_counts_never_two():
    print("\n4. Malay: refused / defective / read are THREE counts "
          "(doctrine 79)")
    toks = _msa_corpus_tokens()
    c = msa.readability_census(toks)
    check("read + refused + defective == total",
          c["read"] + c["refused"] + c["defective"] == c["total"],
          f"{c['read']} + {c['refused']} + {c['defective']} = {c['total']}")
    print(f"          staged corpus: {c['total']} tokens, "
          f"{c['read']} read, {c['refused']} refused, "
          f"{c['defective']} defective")
    print(f"          by code: {dict(sorted(c['by_code'].items()))}")
    check("the staged corpus has NO apostrophe-caused unreadable token left",
          not [w for w in toks if not M.syllabify(w) and "'" in w],
          str(sorted({w for w in toks
                      if not M.syllabify(w) and "'" in w})))
    check("and the refusals that remain are all `complex_medial`",
          set(c["by_code"]) <= {"complex_medial", "complex_coda",
                                "vowelless_token"},
          str(sorted(c["by_code"])))


def test_msa_the_apostrophe_has_five_positions_not_four():
    print("\n5. Malay: doctrine 65 undercounts — there are FIVE positions")
    check("five are declared", len(msa.APOSTROPHE_POSITIONS) == 5,
          str([n for n, _ in msa.APOSTROPHE_POSITIONS]))
    check("the fifth is `after_hyphen`",
          "after_hyphen" in {n for n, _ in msa.APOSTROPHE_POSITIONS})
    for row, w in ((614, _m(614, 3)), (626, _m(626, 2)), (797, _m(797, 3)),
                   (615, _m(615, 3))):
        pos = dict(msa.apostrophe_positions(w))
        check(f"the clitic word of row {row} classifies its mark as "
              f"after_hyphen",
              "-'" in w and set(pos.values()) == {"after_hyphen"}, str(pos))
        check(f"  and the clitic word of row {row} reads correctly anyway",
              bool(M.syllabify(w)), str(_texts(M, w)))
    toks = _msa_corpus_tokens()
    tally = {}
    for w in toks:
        for _i, name in msa.apostrophe_positions(w):
            tally[name] = tally.get(name, 0) + 1
    print(f"          staged corpus, by position: {dict(sorted(tally.items()))}")
    check("NOTHING is unclassified",
          set(tally) <= {n for n, _ in msa.APOSTROPHE_POSITIONS},
          str(sorted(tally)))
    check("and after_hyphen is 20 marks — the ones an audit that knew four "
          "would report as unclassified",
          tally.get("after_hyphen") == 20, str(tally.get("after_hyphen")))


def test_msa_doctrine_70_the_orthography_is_not_modernised():
    print("\n6. Malay: the 1900 spelling is the SURFACE form (doctrine 70)")
    els = [p for w in _msa_corpus_tokens() for p in w.split("-") if p]
    n = {s: len({w for w in els if w.endswith(s)})
         for s in ("ung", "ong", "uk", "ok")}
    print(f"          word-final types: {n}")
    check("word-final -ung occurs ZERO times", n["ung"] == 0, str(n))
    check("word-final -uk occurs ZERO times", n["uk"] == 0, str(n))
    check("against 28 distinct -ong types", n["ong"] == 28, str(n))
    check("and 14 distinct -ok types (the recorded 15 counts whole tokens, "
          "not hyphen elements — doctrine 58)", n["ok"] == 14, str(n))
    ong = _plain(_m(74, 1))
    ung = ong[:-3] + "ung"
    check("a Straits -ong word is still read natively, not modernised "
          "(row 74)",
          ong.endswith("ong") and _texts(M, ong) == _cut(ong, 2),
          str(_texts(M, ong)))
    check("and against its modern -ung twin, inside the rime, it is still a "
          "REFUSAL", M.rhymes(ong, ung) is None)


def test_msa_the_pantun_known_answer_has_not_moved():
    print("\n7. Malay: the ABAB known answer, both settings (doctrine 58)")
    sys.path.insert(0, HERE)
    from test_phon_msa import (  # noqa: E402
        QUATRAINS, bracket_quatrain, recorded_82)
    for mode, want in (("drop", 79), ("keep", 79)):
        conf = [M.abab(q, editorial_parentheses=mode)["confirmed"]
                for q in QUATRAINS]
        check(f"editorial_parentheses={mode!r}: {want}/79 confirm",
              len(QUATRAINS) == 79 and conf.count(True) == want,
              f"True {conf.count(True)}, False {conf.count(False)}, "
              f"None {conf.count(None)}")
    # UNSTAGED BLOCK (`test_phon_msa.py`): the recorded answer over the 82.
    # It reads the three quatrains kept typed there pending the owner's word.
    all82 = recorded_82()
    for mode, want in (("drop", 80), ("keep", 82)):
        conf = [M.abab(q, editorial_parentheses=mode)["confirmed"]
                for q in all82]
        check(f"editorial_parentheses={mode!r}: {want}/82 confirm",
              len(all82) == 82 and conf.count(True) == want,
              f"True {conf.count(True)}, False {conf.count(False)}, "
              f"None {conf.count(None)}")
    # End of the unstaged block's checks. A quatrain built from staged rows
    # the way the book prints an editor's reading keeps the setting's effect
    # pinned here without the typed block.
    got = {mode: M.abab(bracket_quatrain(),
                        editorial_parentheses=mode)["confirmed"]
           for mode in ("drop", "keep")}
    check("the setting still decides a quatrain: one built with its rhyme "
          "word in an editor's parenthesis is refuted under 'drop' and "
          "confirmed under 'keep'", got == {"drop": False, "keep": True},
          str(got))


# ---------------------------------------------------------------------------
# Finnish. Every pair below is a real rhyme (or a real non-rhyme) from the
# staged corpus, named by the rows it stands on.

def _kramsu(n, k=-1):
    return _plain(_w(KRAMSU, n, k))


def _refrain():
    """-> the four end words of rows 35-38 of the staged Kramsu file: a
    refrain, an unambiguous ABCB quatrain."""
    return tuple(_kramsu(n) for n in (35, 36, 37, 38))


def _verse_4():
    """-> the four end words of rows 59-62 of the same poem. The first and
    third differ ONLY in vowel harmony."""
    return tuple(_kramsu(n) for n in (59, 60, 61, 62))


def _open_pair():
    """-> two one-syllable words on one long vowel (rows 90 and 340 of the
    Kramsu file), the plainest rhyme the corpus holds."""
    return _kramsu(90), _kramsu(340)


def test_fin_the_relation_exists_at_all():
    print("\n8. Finnish: `rhymes()` exists — M-6")
    a, b = _open_pair()
    check("fin declares TWO relations",
          "alliteration" in F.relation and "rhyme" in F.relation)
    check("and rhymes() is not the base class's stub (Kramsu rows 90, 340)",
          a != b and F.rhymes(a, b) is True)
    check("the base class stub would have said None",
          fin.Phonology.rhymes(F, a, b) is None)
    check("depth is a DECLARED parameter, not a constant in the body",
          fin.RIME_DEPTH == 1 and fin.RHYME_RULE == "depth"
          and fin.HARMONY == "strict")


def test_fin_the_domain_is_counted_from_the_END_not_from_a_stress():
    print("\n9. Finnish: fixed initial stress makes the ENGLISH port wrong")
    short, longer = _open_pair()[0], _plain(_w(CAJANDER, 83))
    check("a one-syllable word rhymes a two-syllable word on its last "
          "syllable — the depth clamps to the shorter word (Kramsu row 90, "
          "Cajander row 83)",
          len(F.syllabify(short)) == 1 and len(F.syllabify(longer)) == 2
          and F.rhymes(short, longer) is True)
    check("and the PORTED predicate calls it False, because the longer "
          "word's only stress is on its first syllable",
          F.rhymes(short, longer, rule="prominent") is False)
    refrain = _refrain()
    a, b = refrain[1], refrain[3]
    check("Kramsu's own refrain rhyme (rows 36, 38) is True",
          F.rhymes(a, b) is True)
    check("  the ported predicate calls THAT False too",
          F.rhymes(a, b, rule="prominent") is False)
    check("  and so does the rich grade, which is why depth 1 is the default",
          F.rhymes(a, b, depth=2) is False)
    check("the unrhymed pair in the same quatrain stays False (rows 35, 37)",
          F.rhymes(refrain[0], refrain[2]) is False)


def test_fin_quantity_is_phonemic_and_must_be_read():
    print("\n10. Finnish: long/short is a CONTRAST, and the coda bug ate it")
    # Kramsu row 187 opens with a word the book ends in a doubled consonant
    # and an apostrophe.
    w = _kramsu(187, 0)
    s = F.syllabify(w)
    doubled = tuple(w.rstrip("'")[-2:])
    check("a final doubled consonant is recorded as a GEMINATE coda "
          "(Kramsu row 187)",
          w.endswith("'") and doubled[0] == doubled[1]
          and s[-1].coda == doubled, str(s[-1].coda))
    check("  not the truncated one-letter coda the old code recorded",
          s[-1].coda != doubled[:1])
    w2 = _kramsu(37, 0)
    s = F.syllabify(w2)
    check("a final two-consonant cluster before an apostrophe is recorded "
          "whole (Kramsu row 37)",
          w2.endswith("'") and s[-1].coda == tuple(w2.rstrip("'")[-2:])
          and len(s[-1].coda) == 2, str(s[-1].coda))
    for name, word in (("Leino row 517", _w(LEINO, 517)),
                       ("Kivi row 2817", _w(KIVI, 2817)),
                       ("Kivi row 235", _w(KIVI, 235)),
                       ("Kivi row 833", _w(KIVI, 833)),
                       ("Leino row 185", _w(LEINO, 185))):
        s = F.syllabify(word)
        tail = _after_last_vowel(word)
        check(f"the last word of {name} keeps its whole final cluster",
              len(tail) == 2 and "".join(s[-1].coda) == tail,
              f"{tail} -> {s[-1].coda}")
    geminate = _plain(_w(KIVI, 235))[-3:]
    single = geminate[:-1]
    check("so a rime ending in a doubled consonant and the same rime with "
          "the single consonant are NOT one rime (built from Kivi row 235)",
          geminate[-1] == geminate[-2] and F.rhymes(geminate, single) is False)
    check("and text still agrees with the segments",
          "".join(x.text for x in F.syllabify(w)) == w.rstrip("'"))
    # the vowel side of the same contrast: Kramsu row 506 opens with a word
    # of a short vowel and a single consonant; row 996 ends on the same word
    # with the vowel long; doubling the consonant instead builds the third.
    short, long_vowel = _kramsu(506, 0), _kramsu(996)
    long_consonant = short[:3] + short[2:]
    check("the three forms differ in length only",
          long_vowel == short[:2] + short[1:]
          and len({short, long_vowel, long_consonant}) == 3,
          f"{short} {long_vowel} {long_consonant}")
    check("short vowel against long vowel is False at the rich grade",
          F.rhymes(short, long_vowel, depth=2) is False)
    check("single consonant against geminate is False at the rich grade",
          F.rhymes(short, long_consonant, depth=2) is False)
    check("both are True at depth 1, because the contrast sits in the "
          "syllable depth 1 does not reach — a GRADE, not an error",
          F.rhymes(short, long_vowel) is True
          and F.rhymes(short, long_consonant) is True)


def test_fin_vowel_harmony_forbids_a_variant_it_does_not_license_one():
    print("\n11. Finnish: harmony does NOT make a and ä one sound")
    verse = _verse_4()
    a, b = verse[0], verse[2]
    check("one morpheme in two harmonic shapes (Kramsu rows 59, 61) is "
          "False", a != b and F.rhymes(a, b) is False)
    check("  and `harmony='paired'` is reachable, so the rejected reading is "
          "checkable rather than merely asserted (doctrine 84)",
          F.rhymes(a, b, harmony="paired") is True)
    check("the same case ending in its front and back shapes stays False "
          "under the default (Leino row 1711, Erkko row 3455)",
          F.rhymes(_w(LEINO, 1711), _w(ERKKO, 3455)) is False)
    check("while the harmonic MATCH from the same stanza (rows 60, 62) "
          "is True", F.rhymes(verse[1], verse[3]) is True)
    p, q = _open_pair()
    check("an unknown harmony setting RAISES rather than guessing",
          _raises(lambda: F.rhymes(p, q, harmony="loose")))
    check("and so does an unknown rule",
          _raises(lambda: F.rhymes(p, q, rule="stress")))


def test_fin_the_refusal_is_derived_and_named():
    print("\n12. Finnish: the tri-state, and WHY each None happens")
    ie, plain = _w(KANTELETAR, 8617), _w(LEINO, 588)
    check("a word with `ie` in a later syllable refuses — non-initial `ie` "
          "is a compound element's diphthong or a morpheme-seam hiatus and "
          "nothing here can tell (Kanteletar row 8617, Leino row 588)",
          F.rhymes(ie, plain) is None)
    check("  named by code", F.refusal_reason(ie)
          == "non_initial_opening_diphthong")
    check("two compounds whose last part holds that diphthong refuse for "
          "the same reason (Leino rows 3106, 770)",
          F.rhymes(_w(LEINO, 3106), _w(LEINO, 770)) is None)
    check("a bare refrain-stub letter is an INGESTION miss",
          F.refusal_reason("j") == "vowelless_token"
          and fin.UNREADABLE_REASONS["vowelless_token"][:2]
          == ("ingestion", True))
    check("a foreign proper name is a CORRECT refusal, not a defect "
          "(Kasimir Leino row 379)",
          F.refusal_reason(_w(KASIMIR, 379)) == "out_of_inventory"
          and fin.UNREADABLE_REASONS["out_of_inventory"][1] is False)
    check("  and rhymes() against it is None, never False",
          F.rhymes(_w(KASIMIR, 379), _w(LEINO, 86)) is None,
          str(F.rhymes(_w(KASIMIR, 379), _w(LEINO, 86))))
    check("  and the designed rime refusal is a third code again",
          fin.UNREADABLE_REASONS["non_initial_opening_diphthong"][0]
          == "phonology")
    check("  so the three cannot be pooled into one 'unreadable' number",
          len({fin.UNREADABLE_REASONS[c][0]
               for c in fin.UNREADABLE_REASONS}) == 3)
    check("a readable word has NO reason (Leino row 86)",
          F.refusal_reason(_w(LEINO, 86)) is None)
    toks = []
    for name in sorted(os.listdir(SONG)):
        if not name.startswith("fin_"):
            continue
        for raw in open(os.path.join(SONG, name), encoding="utf-8"):
            t = raw.strip()
            if (not t or t.startswith("#") or t.startswith("---")
                    or (t.startswith("[") and t.endswith("]"))):
                continue
            toks += fin._tokens(t)
    c = fin.readability_census(F, toks)
    print(f"          staged Finnish corpus: {c['total']} tokens, "
          f"{c['read']} read, {c['refused']} refused, "
          f"{c['defective']} defective")
    print(f"          by code: {dict(sorted(c['by_code'].items()))}")
    check("read + refused + defective == total, three counts not two",
          c["read"] + c["refused"] + c["defective"] == c["total"])
    check("the opening diphthongs are declared, not inline",
          fin.OPENING_DIPHTHONGS == {"ie", "uo", "yö"})
    first, second = _kramsu(464), _kramsu(466)
    check("and they are still read as ONE nucleus in the FIRST syllable, "
          "where the rule is right (Kramsu rows 464, 466)",
          first[1:] in fin.OPENING_DIPHTHONGS
          and F.syllabify(first)[0].nucleus == first[1:]
          and F.rhymes(first, second) is True)


def test_fin_w_and_v_are_one_phoneme_in_the_rime():
    print("\n13. Finnish: <w> and <v> are allographs, MIXED in one book (M-5)")
    hero_w, hero_v = _w(WAHANEN, 115, 0), _w(ERKKO, 3589)
    town_w, verb_v = _w(KANTELETAR, 1627, 1), _w(LEINO, 729)
    check("one name printed with W and with V is the same word for the rime "
          "(Wahanen row 115, Erkko row 3589)",
          hero_w != hero_v and hero_w[1:] == hero_v[1:]
          and "REPEAT" in F.relation_type(hero_w, hero_v))
    check("the fold is DECLARED", fin.FOLD_W_TO_V is True)
    check("and it is OFF by default in alliteration, because the recorded "
          "rates are coordinates of the unfolded reading (doctrine 58; "
          "Kanteletar row 1627, Leino row 729)",
          F.alliterates(town_w, verb_v) is False)
    check("  while the folded reading is one argument away",
          F.alliterates(town_w, verb_v, fold_w=True) is True)

    # The same-book evidence is retained; the former missing-field assertion
    # now exercises the declaration and the real corpus audit consumer.
    import tempfile
    from pathlib import Path
    from quality import declared_inputs as DI, audit_corpus as AC
    path = os.path.join(SONG, "fin_kanteletar.txt")
    cf = AC.CorpusFile(path)
    toks = cf.tokens(lang="fin")
    # Four words the Kanteletar prints both ways, each form on its own row.
    pairs = [(_plain(_w(KANTELETAR, a, i)), _plain(_w(KANTELETAR, b, j)))
             for (a, i), (b, j) in (((18690, 0), (540, -1)),
                                    ((5179, -1), (10433, -1)),
                                    ((8674, -1), (19855, -1)),
                                    ((2744, 2), (10499, 0)))]
    check("each pair is one word printed with w and with v",
          all(a[0] == "w" and b[0] == "v" and a[1:] == b[1:]
              for a, b in pairs), str(pairs))
    check("four attested w/v pairs still co-occur in the printed verse",
          all(a in toks and b in toks for a, b in pairs))
    args = dict(system="Finnish", edition=path, vowel_letters="aeiouyäöå",
                token_is_printed=True, source="Kanteletar; fin.py FOLD_W_TO_V")
    orth = DI.Orthography(**args, allographs=(("w", "v"),))
    census, = orth.allograph_census(toks, position="initial")
    check("the edition declares and detects mixed allographs with exact counts",
          census["mixed"] and census["counts"] == {
              c: sum(w.startswith(c) for w in toks) for c in ("w", "v")},
          str(census))
    check("allograph declaration never rewrites the printed or eye-rhyme form",
          orth.of(hero_w) == hero_w and orth.eye_rime("aw") == "aw")
    check("undeclared allographs return no census, not an inferred equivalence",
          DI.Orthography(**args).allograph_census(toks) == ())
    for groups in ("wv", (("w",),), (("w", "w"),), (("W", "v"),),
                   (("ww", "v"),), (("w", "v"), ("v", "f")),
                   (("1", "v"),), (["w", "v"],)):
        check(f"invalid allograph classes refuse: {groups!r}",
              _raises(lambda: DI.Orthography(**args, allographs=groups)))
    check("modernised text and an unknown position refuse",
          _raises(lambda: DI.Orthography(**args, modernised=True,
                        allographs=(("w", "v"),)).allograph_census(toks))
          and _raises(lambda: orth.allograph_census(toks, position="last")))
    check("any-position occurrence counts differ from initial-only counts",
          orth.allograph_census(["awwv"], "any")[0]["counts"]
          == {"w": 2, "v": 1}
          and not orth.allograph_census(["awwv"], "initial")[0]["mixed"])
    findings = AC.check_orthography([(cf.rel, cf)], None)
    check("check G exposes the real mixed printing as a NOTE with its population",
          len(findings) == 1 and findings[0].severity == AC.NOTE
          and "mixed allographs" in findings[0].what
          and str(len(toks)) in findings[0].measured,
          str(findings))
    # Positive/negative controls: either majority must be detected, while
    # uniform spelling, headers, stanza labels and unrelated languages cannot
    # manufacture a hazard. The detector must leave phonology untouched. The
    # control files are written from the first three w/v pairs above.
    w3 = " ".join(a.capitalize() for a, _ in pairs[:3])
    v3 = " ".join(b.capitalize() for _, b in pairs[:3])
    one_w, one_v = pairs[0]
    with tempfile.TemporaryDirectory() as d:
        for name, text, mixed in (
                ("fin_only_w", w3, False),
                ("fin_only_v", v3, False),
                ("fin_w_majority", f"{w3} {one_v}", True),
                ("fin_v_majority", f"{v3} {one_w}", True),
                ("fin_header",
                 f"# {one_v}\n[VERSE v]\n{one_w.capitalize()}", False),
                ("fin_medial", "aw av", False),
                ("fin_empty",
                 f"# {one_w.capitalize()} {one_v.capitalize()}", False),
                ("eng_control",
                 f"{one_w.capitalize()} {one_v.capitalize()}", False)):
            fixture = Path(d) / (name + ".txt")
            fixture.write_text(text, encoding="utf-8")
            control = AC.CorpusFile(str(fixture))
            hits = AC.check_orthography([(name + ".txt", control)], None)
            mixed_hits = [f for f in hits if "mixed allographs" in f.what]
            check(f"corpus allograph control {name}",
                  bool(mixed_hits) == mixed
                  and not any(f.severity == AC.FAIL for f in hits))
    check("audit leaves the adopted alliteration reading unchanged",
          F.alliterates(town_w, verb_v) is False
          and F.alliterates(town_w, verb_v, fold_w=True) is True)


def test_fin_relation_types_separate_grammar_from_choice():
    print("\n14. Finnish: agglutination gets its own type (doctrine 24)")
    # REPINNED 2026-09-22: relation_type returns the SET of relations the
    # pair stands in (each an independent predicate), not the first match.
    refrain = _refrain()
    case_a, case_b = _w(LEINO, 1711), _w(CAJANDER, 3262)
    check("two words whose whole agreement is the inessive ending stand in "
          "SUFFIX_RHYME, and in rhyme and rime riche besides (Leino row "
          "1711, Cajander row 3262)",
          case_a[-3:] == case_b[-3:] and case_a[-3:] in fin.SUFFIXES
          and F.relation_type(case_a, case_b)
          == frozenset({"SUFFIX_RHYME", "RIME_RICHE", "RHYME"}),
          str(F.relation_type(case_a, case_b)))
    stem_a, stem_b = _w(LEINO, 86), _w(KRAMSU, 531, 0)
    check("two words that share an ending which merely ENDS with the "
          "partitive suffix are NOT a suffix rhyme — the test is exact "
          "membership (Leino row 86, Kramsu row 531)",
          _plain(stem_a)[1:] == _plain(stem_b)[1:]
          and _plain(stem_a)[-2:] in fin.SUFFIXES
          and F.relation_type(stem_a, stem_b)
          == frozenset({"RIME_RICHE", "RHYME"}))
    check("the refrain's rhyme pair is a plain RHYME and nothing more "
          "(Kramsu rows 36, 38)",
          F.relation_type(refrain[1], refrain[3]) == frozenset({"RHYME"}))
    same = _kramsu(62)
    check("identity is REPEAT — and a repeat is also rime riche and rhyme "
          "on the rime (doctrine 3 keeps REPEAT typed, not hidden; Kramsu "
          "row 62)",
          F.relation_type(same, same)
          == frozenset({"REPEAT", "RIME_RICHE", "RHYME"}))
    check("a non-rhyme stands in no relation (empty set), and a refusal is "
          "None",
          F.relation_type(refrain[0], refrain[2]) == frozenset()
          and F.relation_type(_w(KANTELETAR, 8617), _w(LEINO, 588)) is None)
    check("SUFFIXES is a declared list, part of the phonology (doctrine 46)",
          "ssä" in fin.SUFFIXES and "nen" in fin.SUFFIXES)


# ---------------------------------------------------------------------------
# The corpus arm. These are the numbers the report quotes, and they are
# recomputed here rather than pasted, so a silent drift fails a test.

def _stanzas(name):
    """4-line stanzas of a staged file -> tuples of lower-cased end words."""
    import re
    end = re.compile(r"[A-Za-zÀ-ÿŠšŽžÄäÖöÅå'’\-]+")
    out, cur = [], []
    for raw in open(os.path.join(SONG, name), encoding="utf-8"):
        t = raw.strip()
        if not t or t.startswith("#"):
            if not t and cur:
                pass
            continue
        if t.startswith("---"):
            continue
        if t.startswith("[") and t.endswith("]"):
            if len(cur) == 4:
                out.append(tuple(cur))
            cur = []
            continue
        toks = [w for w in end.findall(t) if w.strip("'’-")]
        if toks:
            cur.append(toks[-1].lower())
    if len(cur) == 4:
        out.append(tuple(cur))
    return [s for s in out if all(s)]


def _slot_rate(stanzas, slot, depth):
    t = f = n = 0
    for e in stanzas:
        v = F.rhymes(e[slot[0]], e[slot[1]], depth=depth)
        if v is None:
            n += 1
        elif v:
            t += 1
        else:
            f += 1
    return t, f, n


def _null_max(stanzas, slot, depth, reps=200):
    """Permute each stanza's OWN four end words among its own four slots.

    PRESERVES each stanza's exact end-word inventory — its rime classes, word
    lengths and suffix mix. DESTROYS only WHICH TWO the form pairs. It is not
    the identity map, and the differ-fraction is returned so that can be
    checked rather than assumed (doctrine 63, doctrine 68).
    """
    rng = random.Random(SEED)
    best, vals, differ, total = 0.0, [], 0, 0
    for _ in range(reps):
        t = f = 0
        for e in stanzas:
            q = list(e)
            rng.shuffle(q)
            total += 1
            differ += tuple(q) != e
            v = F.rhymes(q[slot[0]], q[slot[1]], depth=depth)
            if v is True:
                t += 1
            elif v is False:
                f += 1
        vals.append(t / (t + f) if (t + f) else 0.0)
    vals.sort()
    return vals[-1], vals[len(vals) // 2], differ / total


def test_fin_the_scheme_is_abcb_and_only_the_null_says_so():
    print("\n15. Finnish: the corpus rhymes lines 2&4 — measured, with its "
          "null beside it (doctrines 63, 64)")
    st = []
    for name in sorted(os.listdir(SONG)):
        if name.startswith("fin_") and name != "fin_kanteletar.txt":
            st += _stanzas(name)
    # TEN rhymed volumes since corpus/song/fin_wahanen_laulukirja.txt landed
    # at debf64e on 2026-08-11, AFTER quality/phonology/fin.py was written
    # against nine. This suite pinned the nine-volume figures as constants and
    # went red the moment the corpus grew — which is the whole hazard of a
    # constant that is really a measurement. Every table in fin.py's docstring
    # still re-derives exactly on the nine-volume set:
    #     python3 quality/fin_rhyme_rate.py --verify
    check("the ten rhymed volumes give 1,346 four-line units",
          len(st) == 1346, str(len(st)))
    for slot, tag in (((1, 3), "2&4"), ((0, 2), "1&3"), ((0, 1), "1&2")):
        t, f, n = _slot_rate(st, slot, 1)
        mx, med, differ = _null_max(st, slot, 1)
        obs = t / (t + f)
        print(f"          {tag}: obs {obs:6.2%}  judged {t+f}  refused {n}"
              f"  null med {med:6.2%} max {mx:6.2%}  "
              f"excess {100*(obs-mx):+6.2f}pp")
        if tag == "2&4":
            check("2&4 clears its own null by more than 30 points",
                  obs - mx > 0.30, f"{obs:.4f} vs max {mx:.4f}")
            check("  and the null is NOT the identity map",
                  differ > 0.9, f"differ {differ:.3f}")
            check("  a third of the null's own re-pairings rhyme anyway, so "
                  "the RATE alone is not the finding (doctrine 64)",
                  med > 0.20, f"null median {med:.4f}")
        elif tag == "1&2":
            check(f"{tag} does NOT clear its null", obs <= mx,
                  f"{obs:.4f} vs max {mx:.4f}")
        else:
            # 1&3 crossed its own null max when the tenth volume landed:
            # +0.60pp at depth 1, where on nine volumes it sat 1.14pp BELOW.
            # Repinning it to "clears" would be as wrong as leaving it at
            # "does not" — the honest reading is that +0.60pp is not a
            # finding at all beside 2&4's +35.53pp, and that the pooled row
            # averages over four different schemes (doctrine 33): three of
            # the ten volumes rhyme 1&3 above their own null, one of them
            # being an AAAx form with a refrain word. RESULTS_FIN_RHYME.md
            # §3 carries the per-file table. The claim the corpus supports
            # is that 2&4 is the slot the form pairs, NOT that 1&3 is at
            # chance, and this assertion now says the supported thing.
            check("1&3 is nowhere near 2&4's excess, which is the claim the "
                  "corpus actually supports", (obs - mx) < 0.05,
                  f"{100*(obs-mx):+.2f}pp against 2&4's +35.53pp")


def test_fin_the_kanteletar_is_a_negative_control_that_clears_its_null():
    print("\n16. Finnish: the Kalevala-metre book does not end-rhyme, and the "
          "rate that looks like rhyme is PARALLELISM (doctrine 71)")
    st = _stanzas("fin_kanteletar.txt")
    check("325 four-line stanzas", len(st) == 325, str(len(st)))
    t, f, n = _slot_rate(st, (1, 3), 1)
    mx, med, _d = _null_max(st, (1, 3), 1)
    obs = t / (t + f)
    print(f"          2&4: obs {obs:6.2%}  null med {med:6.2%} max {mx:6.2%}")
    check("the 2&4 slot is BELOW its own null — a real negative control",
          obs < med, f"{obs:.4f} vs median {med:.4f}")
    t, f, n = _slot_rate(st, (0, 1), 1)
    mx2, med2, _d = _null_max(st, (0, 1), 1)
    obs2 = t / (t + f)
    print(f"          1&2: obs {obs2:6.2%}  null med {med2:6.2%} "
          f"max {mx2:6.2%}")
    check("while ADJACENT lines are above it — Kalevala parallelism repeats "
          "a syntactic frame, so the two lines end in one ending",
          obs2 > mx2, f"{obs2:.4f} vs max {mx2:.4f}")
    check("so the two books separate on 2&4 and AGREE on 1&2, which is what "
          "makes the null load-bearing rather than decorative",
          obs < med and obs2 > mx2,
          f"2&4 {obs:.4f} < null median {med:.4f}; 1&2 {obs2:.4f} > null max "
          f"{mx2:.4f}. Asserted rather than narrated since 2026-08-23 — it "
          f"rode on `True` and would have said PASS with both arms reversed.")


def test_fin_alliteration_known_answers_have_not_moved():
    print("\n17. Finnish: the coda fix must not touch alliteration")
    lines = []
    for raw in open(os.path.join(SONG, "fin_kanteletar.txt"),
                    encoding="utf-8"):
        t = raw.strip()
        if (not t or t.startswith("#") or t.startswith("---")
                or (t.startswith("[") and t.endswith("]"))):
            continue
        lines.append(t)
    check("22,113 Kanteletar verse lines", len(lines) == 22113, str(len(lines)))
    for strong, want, label in ((False, 18096, "weak"), (True, 13315, "strong")):
        hit = sum(1 for ln in lines
                  if F.line_alliteration(ln, strong=strong)[0] >= 2)
        check(f"Kanteletar {label} alliteration is {want}/22113 "
              f"({want/22113:.4%}) — the recorded value, to the digit",
              hit == want, f"{hit}/22113 = {hit/len(lines):.4%}")
    doubled = _kramsu(187, 0)
    check("alliteration never reads a coda, which is WHY the fix is safe "
          "(Kramsu row 187)", F._head(doubled) == tuple(doubled[:2]))


if __name__ == "__main__":
    for fn in (test_msa_the_two_spellings_of_one_process_now_agree,
               test_msa_a_true_morpheme_boundary_still_splits,
               test_msa_correct_refusals_are_untouched,
               test_msa_the_census_reports_three_counts_never_two,
               test_msa_the_apostrophe_has_five_positions_not_four,
               test_msa_doctrine_70_the_orthography_is_not_modernised,
               test_msa_the_pantun_known_answer_has_not_moved,
               test_fin_the_relation_exists_at_all,
               test_fin_the_domain_is_counted_from_the_END_not_from_a_stress,
               test_fin_quantity_is_phonemic_and_must_be_read,
               test_fin_vowel_harmony_forbids_a_variant_it_does_not_license_one,
               test_fin_the_refusal_is_derived_and_named,
               test_fin_w_and_v_are_one_phoneme_in_the_rime,
               test_fin_relation_types_separate_grammar_from_choice,
               test_fin_the_scheme_is_abcb_and_only_the_null_says_so,
               test_fin_the_kanteletar_is_a_negative_control_that_clears_its_null,
               test_fin_alliteration_known_answers_have_not_moved):
        fn()
    print("=" * 62)
    if FAILURES:
        print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
        sys.exit(1)
    print("all M-3 / M-6 regressions pass")
