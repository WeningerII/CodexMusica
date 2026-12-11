#!/usr/bin/env python3
"""Regressions for THE REVIEWED LEXICON SUPPLEMENT (quality/lexicon_supplement.py).

The supplement adds readings CMUdict lacks, and the promise that makes it safe
is what it does NOT touch: `Lexicon()` is unchanged, derivation reads CMUdict
alone, and every reading says where it came from. Each section below would fail
if one of those promises broke, and the contract sections plant the defect
they refuse so the refusal is proved alive rather than assumed.

Sections:
  1  the shipped file keeps its contract, and its rule rows re-derive
  2  the contract refuses what it says it refuses (each planted, each named)
  3  `Lexicon()` is untouched; inside the coordinate CMUdict comes first
  4  derivation reads CMUdict alone: stems, `_KNOWN_WORDS`, the g2p fallback
  5  whole before piece, and a word with no whole entry splits as before
  6  the adversarial witnesses read exactly as CMUdict reads them
  7  every reading names its source; a supplement reading is never `cmudict`
  8  every lexicon identity that reads the file moves with its bytes
  9  the CLI coordinate: declared, disclosed, refused when misspelled
 10  the file keys what the tokenizer keeps: edge apostrophes, accents
 11  the coordinate survives the consumers that build their own readers
 12  versions: a run names a frozen file, keeps its bytes, and never moves
 13  v2: exactly two reviewed additions; v1 and derivation unchanged; v2 is the default
"""

import os
import random
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)

import lyric_harness as LH                                       # noqa: E402
from quality import corpus_lines as CL                           # noqa: E402
from quality import lexicon_supplement as S                      # noqa: E402

FAILURES = []


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


PLAIN = LH.Lexicon()
SUPP = S.SupplementedLexicon()
HEADER = "\t".join(S.COLUMNS)


def _tsv_rows(name):
    """-> the data rows of a shipped supplement file under `data/`, each
    {column: text}, read with `csv` -- never through `S.load_rows`, the
    loader these sections test."""
    import csv
    with open(os.path.join(ROOT, "data", name), newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(
            (line for line in fh if line.strip() and not line.startswith("#")),
            delimiter="\t", quoting=csv.QUOTE_NONE))


_RAW = None


def _raw_readings():
    """-> {word: [phones, ...]}: EVERY reading of every word in the staged
    `cmudict.dict`, parsed plainly (never through `Lexicon`)."""
    global _RAW
    if _RAW is None:
        import re
        _RAW = {}
        with open(os.path.join(ROOT, "cmudict.dict"), encoding="utf-8") as fh:
            for raw in fh:
                parts = raw.split("#")[0].split()
                if len(parts) < 2 or raw.startswith(";;;"):
                    continue
                _RAW.setdefault(re.sub(r"\(\d+\)$", "", parts[0]).lower(),
                                []).append(list(parts[1:]))
    return _RAW


#: THE ROW (2026-12-10: ~~`thirty-one`, TH ER1 D IY0 W AH2 N, typed~~): a
#: `rule:number-compound` row of the shipped v1 file whose word has one row,
#: drawn by seed and read with csv. Every check below that is about a
#: supplement row reads this one: its word, its phones and its source.
_NUMBER_ROWS = [r for r in _tsv_rows("lexicon_supplement.tsv")
                if r["source"] == "rule:number-compound"]
ROW = __import__("random").Random(f"{CL.seed()}/supplement/number-row").choice(
    sorted((r for r in _NUMBER_ROWS
            if sum(x["word"] == r["word"] for x in _NUMBER_ROWS) == 1),
           key=lambda r: r["word"]))
WORD, PHONES = ROW["word"], ROW["phones"].split()


def _row(**cells):
    """-> THE ROW as a file line, with `cells` replacing its columns."""
    return "\t".join({**ROW, **cells}[c] for c in S.COLUMNS)


GOOD = _row()


def _tail(phones):
    """-> a reading from its last stressed vowel (1 or 2) on, stress dropped."""
    at = max(i for i, p in enumerate(phones) if p[-1] in "12")
    return [p.rstrip("012") for p in phones[at:]]


def _write(lines):
    fd, path = tempfile.mkstemp(suffix=".tsv")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return path


def _refusal(lines):
    path = _write(lines)
    try:
        S.load_rows(path)
        return None
    except S.SupplementError as error:
        return str(error)
    finally:
        os.remove(path)


def test_shipped_file():
    print("\n1. the shipped file keeps its contract, and its rule rows re-derive")
    rows = S.load_rows()
    check("the shipped supplement loads under its contract", len(rows) > 0,
          f"{len(rows)} readings")
    check("every rule row re-derives from CMUdict and nothing repeats a "
          "CMUdict reading", S.check_rows(rows, PLAIN.cmu_raw_entries) == [],
          "; ".join(S.check_rows(rows, PLAIN.cmu_raw_entries)[:3]))
    words = {r["word"] for r in rows if r["source"] == "rule:number-compound"}
    check("the number batch is exactly the 64 cardinals and 71 ordinals CMUdict "
          "lacks", len(words) == 135, f"{len(words)} words")
    matched, differ = S.number_rule_audit(PLAIN.entries)
    check("the rule reproduces 8 of CMUdict's 9 attested compounds, and the "
          "one it does not is CMUdict's own twenty-one",
          matched == 8 and [d[0] for d in differ] == ["twenty-one"],
          f"{matched} match, differ {[d[0] for d in differ]}")
    check("`--check` exits 0 on the shipped file", S.main(["--check"]) == 0)


def test_contract_refusals():
    print("\n2. the contract refuses what it says it refuses (each planted, each named)")
    check("the planted rows' well-formed twin loads (so each refusal below is "
          "the planted defect, not the scaffold)", _refusal([HEADER, GOOD]) is None)
    # 2026-12-10: ~~the typed `thirty-one` row and its string swaps~~ --
    # THE ROW, each defect planted in its own cell.
    last = [i for i, p in enumerate(PHONES) if p[-1].isdigit()][-1]

    def phones_with(i, phone):
        return " ".join(phone if k == i else p for k, p in enumerate(PHONES))
    cases = {
        "an unreviewed candidate (it belongs in the queue)": _row(review="queued"),
        "an undeclared source": _row(source="wiktionary"),
        "a phone outside CMUdict's set": _row(phones=phones_with(last, "AX" + PHONES[last][-1])),
        "a vowel without its stress digit": _row(phones=phones_with(last, PHONES[last][:-1])),
        "a reading with no primary stress": _row(phones=" ".join(
            p[:-1] + "2" if p.endswith("1") else p for p in PHONES)),
        "a capitalised word": _row(word=WORD.capitalize()),
        "a word with a space": _row(word=WORD.replace("-", " ")),
        "an empty basis": _row(basis=""),
    }
    for name, line in cases.items():
        why = _refusal([HEADER, line])
        check(f"refuses {name}", why is not None, why or "LOADED")
    check("refuses a duplicate reading", _refusal([HEADER, GOOD, GOOD]) is not None)
    # ~~"zz-top"~~ (2026-12-10): another row of the shipped file, written
    # before THE ROW when it sorts after it, and after it when before.
    other = next(r for r in _NUMBER_ROWS if r["word"] != WORD)
    pair = sorted([GOOD, _row(**other)], key=lambda line: line.split("\t", 1)[0])
    check("refuses rows out of word order", _refusal([HEADER] + pair[::-1]) is not None)
    check("refuses a missing header", _refusal([GOOD]) is not None)
    # ~~record, R AH0 K AO1 R D~~ (2026-12-10): a drawn word and its first
    # raw CMUdict reading, written as a rule row.
    raw = _raw_readings()
    held = CL.draw_words(1, "supplement/repeats-cmudict", where=str.isalpha)[0]["word"]
    path = _write([HEADER, _row(word=held, phones=" ".join(raw[held][0]))])
    try:
        problems = S.check_rows(S.load_rows(path), PLAIN.entries)
    finally:
        os.remove(path)
    check("refuses a row that repeats a CMUdict reading",
          any("repeats a CMUdict reading" in p for p in problems), str(problems[:1]))


def test_plain_lexicon_untouched():
    print("\n3. `Lexicon()` is untouched; inside the coordinate CMUdict comes first")
    added = [k for k in SUPP.entries if k not in PLAIN.entries]
    check("`Lexicon()` holds none of the supplement's words",
          not any(r["word"] in PLAIN.entries
                  for r in S.load_rows() if r["word"] not in SUPP.cmu_entries))
    check("inside the coordinate, CMUdict's words come first, in CMUdict's order",
          list(SUPP.entries)[:len(PLAIN.entries)] == list(PLAIN.entries))
    check("and every CMUdict word keeps exactly CMUdict's readings",
          all(SUPP.entries[k] == PLAIN.entries[k] for k in PLAIN.entries))
    check("the supplement's new words follow, all of them", len(added) == 135,
          f"{len(added)} added")
    check("`cmu_entries` is the dictionary `Lexicon()` builds",
          SUPP.cmu_entries == PLAIN.entries)
    # A reading added to a CMUdict word (no shipped row does this yet, which is
    # why this is planted): it follows CMUdict's readings, and CMUdict's own
    # list -- the one derivation reads -- is not written into.
    with open(S.SUPPLEMENT_PATH, encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    # 2026-12-10: ~~record, R EH1 K AO2 R D~~ -- a drawn host word and, as
    # the planted reading, the raw reading of another drawn word. Both are
    # chosen on phones no accent rule reads (R, ER, AA, OW, EY, IY, UW, AY,
    # AW: the inputs the sound-inventory test names), so the host's CMUdict
    # readings are its lexicon readings and the planted row derives none.
    # The non-rhotic reading a planted row brings (2026-10-30, M-322) is
    # checked on a shipped row in test_sound_inventory section 3.
    raw = _raw_readings()
    untouched = {"R", "ER", "AA", "OW", "EY", "IY", "UW", "AY", "AW"}

    def plain_word(w):
        rs = raw.get(w, ())
        return (w.isalpha() and len(rs) == 1
                and not any(p.rstrip("012") in untouched for p in rs[0]))
    host, donor = (r["word"] for r in CL.draw_words(2, "supplement/planted-host",
                                                    where=plain_word))
    planted = raw[donor][0]
    extra = f"{host}\t{' '.join(planted)}\ttest:fixture\tplanted\treviewed:test:2026-10-10"
    body = sorted([l for l in lines if l and not l.startswith("#") and l != HEADER]
                  + [extra], key=lambda l: l.split("\t", 1)[0])
    path = _write([HEADER] + body)
    S.SOURCES["test:fixture"] = "planted by this suite"
    try:
        fixture = S.SupplementedLexicon(supplement_path=path)
    finally:
        del S.SOURCES["test:fixture"]
        os.remove(path)
    # 2026-10-30 (M-322): the row now brings its own rule-derived
    # non-rhotic reading (R EH1 K AO2 D) after it; was the row alone.
    check("a supplement reading on a CMUdict word comes after CMUdict's readings",
          fixture.entries[host] == raw[host] + [planted],
          f"{host} + {donor}: {fixture.entries[host]}")
    check("and CMUdict's own list is not written into",
          fixture.cmu_entries[host] == PLAIN.entries[host]
          and fixture.cmu_entries[host] is not fixture.entries[host])
    check("its first reading is still CMUdict's",
          fixture.transcribe_word(host) == (raw[host][0], False))
    check("and it says where it came from",
          fixture.reading_source(host, planted) == "test:fixture")


def test_derivation_reads_cmudict_alone():
    print("\n4. derivation reads CMUdict alone: stems, `_KNOWN_WORDS`, the g2p fallback")
    check("`_KNOWN_WORDS` (the shared_ending stem test) holds no supplement word",
          WORD not in LH._KNOWN_WORDS and WORD.split("-")[0] in LH._KNOWN_WORDS, WORD)
    check("a supplement word reads", SUPP.transcribe_word(WORD)[1] is False)
    check("but is not a stem: its plural stays unread", SUPP.transcribe_word(
        WORD + "s") == ([], True), str(SUPP.transcribe_word(WORD + "s")))
    # ~~moons~~ (2026-12-10): moons is CMUdict's own entry, so it read without
    # the stem rule and could not show it intact. A drawn CMUdict word whose
    # plural CMUdict lacks.
    raw = _raw_readings()
    stem = CL.draw_words(1, "supplement/stem", where=lambda w: w.isalpha()
                         and w[-1] not in "sxz" and w + "s" not in raw)[0]["word"]
    check("while a CMUdict stem's plural still reads, so the stem rule itself "
          "is intact", SUPP.transcribe_word(stem + "s")[1] is False, stem + "s")
    high = S.SupplementedLexicon(fallback="high")
    check("the g2p fallback holds CMUdict's own dictionary, not the merged one",
          high.g2p_fallback.lex.entries is high.cmu_entries
          and WORD not in high.g2p_fallback.lex.entries)


def test_whole_before_piece():
    print("\n5. whole before piece, and a word with no whole entry splits as before")
    check("a supplement compound is one word", SUPP.word_pieces(WORD) == [WORD])
    # 2026-12-10: ~~e-mail, co-op; hill-zide; "turned"; W AH2 N / W AH1 N;
    # "AH N"~~ -- two hyphenated CMUdict entries drawn by seed from the
    # dictionary; a drawn end word joined to a drawn non-word; a drawn
    # carrier; THE ROW's phones, its last piece's raw reading, and its tail.
    raw = _raw_readings()
    entries = sorted(w for w in CL.cmudict() if re.fullmatch(r"[a-z]+(-[a-z]+)+", w))
    pick = random.Random(f"{CL.seed()}/supplement/cmudict-compounds")
    compounds = pick.sample(entries, 2)
    check("a CMUdict compound is one word too",
          all(SUPP.word_pieces(w) == [w] for w in compounds), compounds)
    head = CL.draw_words(1, "supplement/split-head", where=str.isalpha)[0]["word"]
    tail = CL.nonword("supplement/split-tail")
    check("a hyphenated word with no whole entry splits exactly as `Lexicon` "
          "splits it", SUPP.word_pieces(f"{head}-{tail}")
          == PLAIN.word_pieces(f"{head}-{tail}") == [head, tail], f"{head}-{tail}")
    carrier = CL.draw_words(1, "supplement/carrier", where=str.isalpha)[0]["word"]
    p_plain, _, _ = PLAIN.transcribe(f"{carrier} {WORD}")
    p_supp, _, _ = SUPP.transcribe(f"{carrier} {WORD}")
    last_piece = raw[WORD.split("-")[-1]][0]
    check("the whole entry's stress is the one read: thirty-ONE as CMUdict "
          "joins compounds, not two primaries",
          p_supp[-len(PHONES):] == PHONES and p_plain[-len(last_piece):] == last_piece,
          f"{carrier} {WORD}: plain {p_plain[-7:]} | supplement {p_supp[-7:]}")
    from quality.grid import rime_cmudict
    check("the whole-token rhyme key reads it where `Lexicon()` refused",
          rime_cmudict(PLAIN)(WORD) is None
          and rime_cmudict(SUPP)(WORD) == " ".join(_tail(PHONES)),
          (WORD, rime_cmudict(SUPP)(WORD)))


def test_witnesses():
    print("\n6. the adversarial witnesses read exactly as CMUdict reads them")
    # 2026-12-10: ~~blackbird, postman, co-op, coop, wi-fi, record, e-mail,
    # email~~ -- drawn witnesses of each kind: a closed compound (an end word
    # that is two CMUdict words of three letters or more), a word CMUdict
    # reads two ways, and two hyphenated CMUdict entries whose joined
    # spelling is an entry too, each with that twin. resign and re-sign stay
    # typed: the S reading below is that word's own.
    raw = _raw_readings()
    rows = {r["word"] for r in _tsv_rows("lexicon_supplement_v2.tsv")}
    closed = CL.draw_words(1, "supplement/witness-closed", where=lambda w: w.isalpha()
                           and w not in rows and any(w[:k] in raw and w[k:] in raw
                                                     for k in range(3, len(w) - 2)))[0]["word"]
    homograph = CL.draw_words(1, "supplement/witness-homograph", where=lambda w:
                              w.isalpha() and len(raw.get(w, ())) > 1)[0]["word"]
    twins = sorted(w for w in CL.cmudict() if re.fullmatch(r"[a-z]+-[a-z]+", w)
                   and w.replace("-", "") in raw)
    hyphened = random.Random(f"{CL.seed()}/supplement/witness-hyphened").sample(twins, 2)
    witnesses = ([closed, homograph, "resign", "re-sign"]
                 + [x for h in hyphened for x in (h, h.replace("-", ""))])
    for w in witnesses:
        check("a witness: the supplement adds nothing and reorders nothing",
              SUPP.pronunciation_variants(w) == PLAIN.pronunciation_variants(w)
              and SUPP.transcribe_word(w) == PLAIN.transcribe_word(w), w)
    # ~~re-sign is not read as resign (no whole entry; it splits)~~
    # REPINNED 2026-11-23: finding 12 reads a hyphenated spelling whole where
    # the joined letters are a word (the split read the note name R EY1).
    check("the supplement changes nothing in how re-sign is cut",
          SUPP.word_pieces("re-sign") == PLAIN.word_pieces("re-sign"))
    check("re-sign keeps the S reading among its readings",
          any(["R", "IY0", "S", "AY1", "N"] in SUPP.pronunciation_variants(w)
              for w in SUPP.word_pieces("re-sign")))
    check("a word CMUdict reads two ways keeps its first reading first",
          SUPP.pronunciation_variants(homograph)[0] == PLAIN.pronunciation_variants(homograph)[0]
          == PLAIN.entries[homograph][0], homograph)


def test_reading_sources():
    print("\n7. every reading names its source; a supplement reading is never `cmudict`")
    # 2026-12-10: ~~record (R EH1 K ER0 D), thirty-one, Thirty‑One, W AH1 N~~
    # -- a drawn word's raw reading; THE ROW, its source, its word cased with
    # U+2011 for its hyphens, and its last piece's raw reading.
    raw = _raw_readings()
    word = CL.draw_words(1, "supplement/source-cmudict", where=lambda w: w.isalpha()
                         and w in raw)[0]["word"]
    check("a CMUdict reading is `cmudict`",
          SUPP.reading_source(word, raw[word][-1]) == "cmudict", word)
    phones = SUPP.transcribe_word(WORD)[0]
    check("a supplement reading names its own source",
          SUPP.reading_source(WORD, phones) == ROW["source"], WORD)
    check("case and the non-breaking hyphen fold to the same key",
          SUPP.reading_source("\u2011".join(p.capitalize() for p in WORD.split("-")),
                              phones) == ROW["source"])
    check("a reading neither holds is None",
          SUPP.reading_source(WORD, raw[WORD.split("-")[-1]][0]) is None)


def test_identities_move():
    print("\n8. every lexicon identity that reads the file moves with its bytes")
    from quality import field_store
    plain_id = field_store._lexicon_identity(PLAIN)
    supp_id = field_store._lexicon_identity(SUPP)
    check("the field store keys a supplemented lexicon apart from a plain one",
          plain_id != supp_id and "lexicon_supplement.tsv" in supp_id["resources"]
          and "lexicon_supplement.tsv" not in plain_id["resources"])
    tmp = tempfile.mkdtemp()
    try:
        copy = os.path.join(tmp, "lexicon_supplement.tsv")
        with open(S.SUPPLEMENT_PATH, encoding="utf-8") as fh:
            text = fh.read()
        with open(copy, "w", encoding="utf-8") as fh:
            fh.write(text.replace("# Reviewed lexicon", "# Reviewed  lexicon", 1))
        other = S.SupplementedLexicon(supplement_path=copy)
        check("one changed byte moves the field-store key",
              field_store._lexicon_identity(other) != supp_id)
        from quality.revise import Reviser
        keys = [Reviser(lex=lx)._decl_lex_key()[1] for lx in (PLAIN, SUPP, other)]
        check("and the reviser's memo key, three ways apart",
              len(set(keys)) == 3)
    finally:
        shutil.rmtree(tmp)


def test_tokenizer_keys():
    print("\n10. the file keys what the tokenizer keeps: edge apostrophes, accents")
    tokens = LH.line_tokens("wi' the lass 'neath his feäce")
    check("the tokenizer keeps edge apostrophes and accented letters",
          tokens == ["wi'", "the", "lass", "'neath", "his", "feäce"], str(tokens))
    for word in ("wi'", "'neath", "thro'", "roun'", "ev'ry", "feäce"):
        line = _row(word=word)
        check(f"the contract accepts {word!r}", _refusal([HEADER, line]) is None,
              _refusal([HEADER, line]) or "")
    nfd = "feäce"   # a + combining diaeresis
    for bad in ("-wi", "wi-", nfd, "WI'"):
        check(f"and refuses {bad!r}",
              _refusal([HEADER, _row(word=bad)]) is not None)
    with open(S.SUPPLEMENT_PATH, encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    planted = ["wi'\tW IH1\ttest:fixture\tplanted\treviewed:test:2026-10-10",
               "'neath\tN IY1 TH\ttest:fixture\tplanted\treviewed:test:2026-10-10",
               "feäce\tF IY1 AH0 S\ttest:fixture\tplanted\treviewed:test:2026-10-10",
               "'tis\tT AH1 Z\ttest:fixture\tplanted\treviewed:test:2026-10-10"]
    body = sorted([l for l in lines if l and not l.startswith("#") and l != HEADER]
                  + planted, key=lambda l: l.split("\t", 1)[0])
    path = _write([HEADER] + body)
    S.SOURCES["test:fixture"] = "planted by this suite"
    try:
        fx = S.SupplementedLexicon(supplement_path=path)
    finally:
        del S.SOURCES["test:fixture"]
        os.remove(path)
    check("`wi'` reads its own row, though `Lexicon` strips it to `wi`",
          fx.transcribe_word("wi'") == (["W", "IH1"], False)
          and PLAIN.transcribe_word("wi'") == ([], True))
    check("`'neath` and `thro'`-style keys read with their apostrophes",
          fx.transcribe_word("'neath") == (["N", "IY1", "TH"], False))
    check("a typographic apostrophe folds to the same key",
          fx.transcribe_word("’neath") == (["N", "IY1", "TH"], False))
    check("an accented key reads, and so does its decomposed spelling",
          fx.transcribe_word("feäce") == fx.transcribe_word(nfd)
          == (["F", "IY1", "AH0", "S"], False))
    check("the exact apostrophe form's reviewed row leads its stripped twin's "
          "CMUdict reading (`'tis` vs `tis`)",
          fx.pronunciation_variants("'tis")[0] == ["T", "AH1", "Z"]
          and ["T", "IH1", "Z"] in fx.pronunciation_variants("'tis"))
    check("while the bare word keeps CMUdict's first reading",
          fx.transcribe_word("tis") == PLAIN.transcribe_word("tis"))
    check("and each names its source",
          fx.reading_source("wi'", ["W", "IH1"]) == "test:fixture"
          and fx.reading_source("tis", ["T", "IH1", "Z"]) == "cmudict")


def _fixture(extra, **kwargs):
    """A SupplementedLexicon over the shipped rows plus `extra` planted rows
    (source `test:fixture`), built from a temporary copy."""
    with open(S.SUPPLEMENT_PATH, encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    body = sorted([l for l in lines if l and not l.startswith("#") and l != HEADER]
                  + [f"{w}\t{ph}\ttest:fixture\tplanted\treviewed:test:2026-10-10"
                     for w, ph in extra], key=lambda l: l.split("\t", 1)[0])
    path = _write([HEADER] + body)
    S.SOURCES["test:fixture"] = "planted by this suite"
    try:
        return S.SupplementedLexicon(supplement_path=path, **kwargs), path
    finally:
        del S.SOURCES["test:fixture"]


def test_consumer_paths():
    print("\n11. the coordinate survives the consumers that build their own readers")
    from quality.phonology.eng import English
    from quality import relations as R
    from quality.revise import Reviser
    # 2026-12-10: ~~thirty-one, moon, ("thirty", "one"), W AH2 N, e-mail and
    # its phones, zorbo and Z AO1 R B OW0~~ -- THE ROW (word, pieces, phones,
    # source); a drawn CMUdict word; a hyphenated CMUdict entry drawn by seed
    # whose raw reading is not its pieces' first readings joined; a drawn
    # non-word planted with the raw reading of a drawn word, and that word's
    # drawn rhyme partner.
    raw = _raw_readings()
    r = English(lexicon=SUPP).read(WORD)
    check("English.read on a supplement word names the row's source, not CMUdict",
          r is not None and r.rule == ROW["source"]
          and r.layer == "dictionary", repr(r))
    cmu_word = CL.draw_words(1, "supplement/consumer-cmudict", where=str.isalpha)[0]["word"]
    check("and a CMUdict word still reads as CMUdict",
          English(lexicon=SUPP).read(cmu_word).rule == "CMUdict", cmu_word)
    # REPINNED 2026-11-24 (the owner's ruling on hyphenated words, "lift
    # it"): a plain English reader ~~refuses the supplement word~~ reads
    # `thirty-one` from its two CMUdict parts now, and every shipped v1 row is
    # such a number compound, so none of them is unread by it. The claim kept
    # here is that the parts' reading is not the row's; the planted word below
    # carries the refusal.
    pr = English(lexicon=PLAIN).read(WORD)
    check("while a plain English reader reads the word from its CMUdict "
          "parts, not as the supplement row",
          pr is not None and pr.rule == "CMUdict"
          and pr.basis == tuple(WORD.split("-")) and pr.phones != r.phones,
          repr(pr))
    hi = English(fallback="high", lexicon=SUPP).read(WORD)
    check("high mode reads the whole entry before its compound layer splits it",
          hi is not None and list(hi.phones) == PHONES
          and hi.rule == ROW["source"], repr(hi))
    joined = sorted(w for w in CL.cmudict() if re.fullmatch(r"[a-z]+(-[a-z]+)+", w)
                    and all(x in raw for x in w.split("-"))
                    and raw[w][0] != [p for x in w.split("-") for p in raw[x][0]])
    whole = random.Random(f"{CL.seed()}/supplement/consumer-compound").choice(joined)
    check("and reads a CMUdict compound whole too, where plain high mode "
          "splits it", list(English(fallback="high", lexicon=SUPP).read(whole).phones)
          == raw[whole][0]
          and list(English(fallback="high", lexicon=PLAIN).read(whole).phones)
          != raw[whole][0], whole)
    nonword = CL.nonword("supplement/planted-word")
    donor, partner = CL.draw_word_pairs(1, "supplement/planted-rhyme", where=lambda w:
                                        w.isalpha() and len(raw.get(w, ())) == 1)[0]
    planted = " ".join(raw[donor][0])
    fx, path = _fixture([(nonword, planted)])
    fxh, path_h = _fixture([(nonword, planted)], fallback="high")
    try:
        check("a planted supplement-only word reads",
              English(lexicon=fx).read(nonword) is not None, (nonword, planted))
        check("while a plain English reader refuses it",
              English(lexicon=PLAIN).read(nonword) is None)
        check("but high mode derives nothing from it as a stem",
              English(fallback="high", lexicon=fx).read(nonword + "s") is None)
        check("nor does the no-fallback view of a lexicon built with one "
              "(the _NoFallbackView route)",
              English(lexicon=fxh).read(nonword + "s") is None
              and English(lexicon=fxh).read(nonword) is not None)
        d_plain = English(lexicon=PLAIN).declaration()
        d_supp = English(lexicon=SUPP).declaration()
        d_fx = English(lexicon=fx).declaration()
        check("English.declaration carries the supplement's digest, and only "
              "when there is one",
              "lexicon_supplement_sha256" not in d_plain
              and d_supp.get("lexicon_supplement_sha256") == SUPP.supplement_sha256)
        check("two supplement versions declare apart",
              d_fx.get("lexicon_supplement_sha256") not in (None, d_supp.get("lexicon_supplement_sha256")))
        # REPINNED 2026-11-24: ~~"I turned thirty-one" / "beneath the
        # burning sun"~~. The plain reader reads `thirty-one` from its parts
        # now and finds the same relations there as the supplement, so the
        # pair could no longer show the memo keeping the two apart. The
        # planted word is read by the fixture alone; its partner is the first
        # CMUdict word, in spelling order, that ends on the planted rime.
        # ~~the first CMUdict word ending on the planted rime, and the lines
        # "I met a ..." / "beneath the burning ..."~~ (2026-12-10): the
        # donor's drawn rhyme partner, after two drawn carriers.
        lead = [x["word"] for x in CL.draw_words(2, "supplement/planted-carriers",
                                                 where=str.isalpha)]
        lines = [f"{lead[0]} {nonword}", f"{lead[1]} {partner}"]
        keys = {R._wvp_key(lines, English(lexicon=lx), None, None)
                for lx in (PLAIN, SUPP, fx)}
        check("the whole-vocabulary memo keys plain, supplement and a second "
              "version three ways apart", len(keys) == 3)
        plain = R.whole_vocabulary_pairs(lines, English(lexicon=PLAIN),
                                         requested_pairs=[(1, 2)])
        memo = R.whole_vocabulary_pairs(lines, English(lexicon=fx),
                                        requested_pairs=[(1, 2)])
        R._WVP_MEMO.clear()
        fresh = R.whole_vocabulary_pairs(lines, English(lexicon=fx),
                                         requested_pairs=[(1, 2)])
        check("a supplemented call after a plain one on the same text equals a "
              "fresh supplemented call",
              dict(memo) == dict(fresh) and memo.undecided == fresh.undecided)
        # The partner has non-rhotic readings and the planted word does not,
        # so the fixture's definite verdict leaves the pair undecided and
        # `perfect rhyme` stands in the rule-5 listing; the check above
        # compares both the verdict and the undecided set, and they differ.
        check("and the two readings really differ there (so the check above "
              "could fail)",
              (dict(plain), plain.undecided) != (dict(memo), memo.undecided)
              and "perfect rhyme" in dict(memo.listed()).get((1, 2), ()),
              f"plain {dict(plain)} {dict(plain.undecided)} | supplement "
              f"{dict(memo)} {dict(memo.undecided)}")
    finally:
        os.remove(path)
        os.remove(path_h)
    # MENU -> CHOSEN OCCURRENCE READING -> CONSUMER, on an apostrophe form whose
    # bare word has CMUdict variants (3PO's seam): every reading the lexicon
    # considers is on the menu with its source, a `basis: dictionary` choice
    # of an inherited CMUdict reading is accepted, and the consumer reads it.
    from quality import pronunciation as PR
    fxr, path_r = _fixture([("'record", "R IY1 K AO0 R D")])
    try:
        line = "the 'record spins"
        menu = PR.reading_options(fxr, [line])["items"]
        item = [i for i in menu if i["word"] == "'record"]
        offered = {tuple(r["phones"]): r.get("source") for r in item[0]["dictionary_readings"]} if item else {}
        check("the menu lists the apostrophe form's row AND the bare word's "
              "CMUdict readings, each with its source",
              offered.get(("R", "IY1", "K", "AO0", "R", "D")) == "test:fixture"
              and offered.get(("R", "EH1", "K", "ER0", "D")) == "cmudict"
              # 2026-10-30 (M-322): was 4. Each of the four now has its
              # non-rhotic reading on the menu too, sourced rule:non-rhotic.
              and offered.get(("R", "IY1", "K", "AO0", "D")) == "rule:non-rhotic"
              and len(offered) == 8, str(offered))
        check("and it is exactly the set the lexicon itself considers",
              set(offered) == {tuple(p) for p in fxr.pronunciation_variants("'record")})
        choice = {"line": line, "token": 2, "word": "'record",
                  "phones": ["R", "EH1", "K", "ER0", "D"], "basis": "dictionary",
                  "source": "test: an inherited CMUdict reading"}
        S.SOURCES["test:fixture"] = "planted by this suite"
        try:
            chosen = S.SupplementedLexicon(supplement_path=path_r, pronunciations=[choice])
        finally:
            del S.SOURCES["test:fixture"]
        check("a `basis: dictionary` choice of the inherited reading is accepted",
              chosen.pronunciations and chosen.pronunciations[0]["phones"]
              == ["R", "EH1", "K", "ER0", "D"])
        phones, words, _ = chosen.transcribe(line)
        check("and the consumer reads the chosen reading on that occurrence",
              phones[2:7] == ["R", "EH1", "K", "ER0", "D"]
              and "IY1" not in phones, str(phones))
        tok = English(lexicon=chosen.for_line(line)).for_token(1).read("'record")
        check("labelled as the declared choice, not as the row it displaced",
              tok is not None and tok.layer == "declared"
              and tok.phones == ("R", "EH1", "K", "ER0", "D"), repr(tok))
        check("while elsewhere the apostrophe form's own row still leads",
              fxr.transcribe_word("'record") == (["R", "IY1", "K", "AO0", "R", "D"], False))
        check("pin_readings files an inherited reading as dictionary, not declared",
              PR.pin_readings(fxr, [(line, 2, "'record", ["R", "EH1", "K", "ER0", "D"])],
                              "test").pronunciations[0]["basis"] == "dictionary")
    finally:
        os.remove(path_r)
    check("a plain Lexicon's menu and validator answer from the exact entry, as "
          "before", PR.dictionary_readings(PLAIN, "record") == PLAIN.entries["record"])
    check("the reviser's relation reader carries the supplemented lexicon",
          Reviser(lex=SUPP)._relation_phonology().lexicon is SUPP
          and Reviser(lex=PLAIN)._relation_phonology().lexicon is None)
    # KEPT TYPED (2026-12-10, STUCK): "I turned thirty-one". On 8 drawn lines
    # (two drawn words and a drawn number row) the meter band read the same
    # with and without the supplement, so the difference this check needs
    # turns on the typed line's shape, and no rule outside the band says
    # which lines show it.
    runs_s, runs_p = {}, {}
    Reviser(lex=SUPP)._band_findings(["I turned thirty-one"], runs_out=runs_s)
    Reviser(lex=PLAIN)._band_findings(["I turned thirty-one"], runs_out=runs_p)
    check("and so does its meter-band reader: thirty-ONE, not four prominent "
          "syllables in a row", runs_s == {1: (2, 1)} and runs_p == {1: (4, 1)},
          f"supplement {runs_s} | plain {runs_p}")


def _cli(*args):
    run = subprocess.run([sys.executable, os.path.join(ROOT, "lyric_harness.py"), *args],
                         capture_output=True, text=True, timeout=600)
    return run.returncode, run.stdout + run.stderr


def test_cli():
    print("\n9. the CLI coordinate: declared, disclosed, refused when misspelled")
    rc, out = _cli("--lexicon-supplement", "declaration")
    check("declared, the declaration names the supplement and its digest",
          rc == 0 and S.file_sha256()[:12] in out, out.strip().splitlines()[-1:])
    rc, out = _cli("declaration")
    check("omitted, nothing about it is printed", rc == 0 and "supplement" not in out)
    rc, out = _cli("--lexicon-supplement=1", "declaration")
    check("a version this build does not ship is refused, not ignored",
          rc == 2 and S.UNAVAILABLE in out, out[-160:])


def test_versions():
    print("\n12. versions: a run names a frozen file, and keeps it")
    manifest = S.load_versions()
    v1 = next(r for r in manifest["versions"] if r["id"] == "v1")
    # THE PIN. v1 is frozen: editing its file AND its manifest row together
    # would pass every runtime check (they agree with each other), and would
    # re-read every saved v1 run under new rows. This literal is the guard
    # against that edit; a new batch is a new version, never a new v1.
    check("v1 is frozen at the bytes #522 shipped",
          v1["sha256"] == "452d7aae056ed67f6bff94b76bf6f5df66516ce9e1c95d31796d45a8a92957f7"
          and v1["path"] == "data/lexicon_supplement.tsv" and v1["rows"] == 203,
          v1)
    check("every shipped version resolves byte for byte", S.version_problems() == [])
    check("`none`, the bare flag and an id canonicalise as the record keeps them",
          (S.canonical_version(None), S.canonical_version("none"),
           S.canonical_version(True), S.canonical_version("v1"))
          == ("none", "none", "v1", "v1"))
    check("`none` resolves to no supplement", S.resolve_version("none") is None)
    lex = S.SupplementedLexicon(version="v1")
    check("a declared version reads its own file and names itself",
          lex.supplement_id == "v1" and lex.supplement_sha256 == v1["sha256"]
          and S.lexicon_identity(lex) == {"supplement_id": "v1", "sha256": v1["sha256"]})
    check("CMUdict alone is null/null",
          S.lexicon_identity(PLAIN) == {"supplement_id": None, "sha256": None})
    check("the shipped default path is recognised as v1", SUPP.supplement_id == "v1")

    def refused(fn):
        try:
            fn()
        except S.SupplementUnavailable as error:
            return str(error)
        return None

    msg = refused(lambda: S.resolve_version("v9"))
    check("an unknown version refuses and names what ships",
          msg and S.UNAVAILABLE in msg and "v1" in msg, msg)
    msg = refused(lambda: S.resolve_version("v1", "0" * 64))
    check("a saved run's sha256 that is not the shipped file's refuses",
          msg and v1["sha256"] in msg and "0" * 64 in msg, msg)
    msg = refused(lambda: S.resolve_version("none", v1["sha256"]))
    check("a sha256 with no version refuses", msg and S.UNAVAILABLE in msg, msg)

    # A version whose file is missing, or whose bytes moved under an
    # unchanged manifest row, refuses: planted in a copy of the data dir.
    tmp = tempfile.mkdtemp()
    try:
        data = os.path.join(tmp, "data")
        os.makedirs(data)
        shutil.copy(S.SUPPLEMENT_PATH, os.path.join(data, "lexicon_supplement.tsv"))
        manifest_path = os.path.join(data, "lexicon_supplement_versions.json")
        shutil.copy(S.VERSIONS_PATH, manifest_path)
        check("the copied manifest resolves",
              S.resolve_version("v1", versions_path=manifest_path)["sha256"] == v1["sha256"])
        with open(os.path.join(data, "lexicon_supplement.tsv"), "a", encoding="utf-8") as fh:
            fh.write("# an edit\n")
        msg = refused(lambda: S.resolve_version("v1", versions_path=manifest_path))
        check("a changed file under an unchanged manifest row refuses",
              msg and "hashes to" in msg, msg)
        os.remove(os.path.join(data, "lexicon_supplement.tsv"))
        msg = refused(lambda: S.resolve_version("v1", versions_path=manifest_path))
        check("a missing file refuses", msg and "cannot be read" in msg, msg)
    finally:
        shutil.rmtree(tmp)

    # The CLI: the record names the version on every lyric result; the
    # declared sha256 is checked; `none` is CMUdict alone.
    rc, out = _cli("--lexicon-supplement=v1", "declaration")
    check("--lexicon-supplement=v1 is declared and disclosed",
          rc == 0 and "supplement v1" in out, out.strip().splitlines()[-1:])
    rc, out = _cli("--lexicon-supplement=v1", f"--lexicon-supplement-sha256={'0' * 64}",
                   "declaration")
    check("a declared sha256 the file does not have refuses at the CLI",
          rc == 2 and S.UNAVAILABLE in out, out[-200:])
    rc, out = _cli("--lexicon-supplement=none", "declaration")
    check("--lexicon-supplement=none reads CMUdict alone",
          rc == 0 and "supplement" not in out, out[-160:])
    rc, out = _cli("--lexicon-supplement-sha256=" + v1["sha256"], "declaration")
    check("a sha256 without a version refuses", rc == 2 and S.UNAVAILABLE in out, out[-160:])
    rc, out = _cli("--lexicon-supplement=v1", "--lexicon-supplement=v1", "declaration")
    check("two declarations refuse", rc == 2, out[-160:])

    # A DEFERRED RUN KEEPS ITS SUPPLEMENT (3PO's review of #529): resuming the
    # same state under another basis refuses instead of replaying every answer
    # on different words; a state from before the field is CMUdict alone.
    tmp = tempfile.mkdtemp()
    try:
        draft = os.path.join(tmp, "d.txt")
        with open(draft, "w", encoding="utf-8") as fh:
            # ~~"Copper cat" / "Azure dog"~~ (2026-12-10): two drawn lines.
            fh.write("\n".join(CL.lines(2, "supplement/deferred-draft", where=CL.filter_from(
                words="2-4", letters=True, is_readable=True))) + "\n")

        def defer(state, basis):
            return _cli(f"--lexicon-supplement={basis}", "revise", draft, "AA",
                        "--relation=type:rime riche", f"--propose=defer:{state}")

        state = os.path.join(tmp, "st.json")
        rc, out = defer(state, "v1")
        import json as _json
        with open(state, encoding="utf-8") as fh:
            saved = _json.load(fh)
        check("a suspended deferred run records its supplement",
              rc == 4 and saved.get("lexicon") == {"supplement_id": "v1", "sha256": v1["sha256"]},
              (rc, saved.get("lexicon")))
        rc, out = defer(state, "none")
        check("resuming it under another supplement refuses, never replays",
              rc == 2 and S.UNAVAILABLE in out and "started under lexicon supplement v1" in out,
              out[-200:])
        rc, out = defer(state, "v1")
        check("resuming it under its own supplement continues", rc == 4, out[-160:])
        legacy = dict(saved)
        legacy.pop("lexicon")
        with open(state, "w", encoding="utf-8") as fh:
            _json.dump(legacy, fh)
        rc, out = defer(state, "v1")
        check("a state from before the field is CMUdict alone: v1 refuses",
              rc == 2 and S.UNAVAILABLE in out, out[-200:])
        rc, out = defer(state, "none")
        check("a state from before the field resumes under none", rc == 4, out[-160:])
    finally:
        shutil.rmtree(tmp)


def _v2_additions():
    """-> the reviewed v2 additions as the shipped files hold them: the rows
    of `data/lexicon_supplement_v2.tsv` whose (word, phones) are not a row of
    `data/lexicon_supplement.tsv` (v1)."""
    v1 = {(r["word"], r["phones"]) for r in _tsv_rows("lexicon_supplement.tsv")}
    return [r for r in _tsv_rows("lexicon_supplement_v2.tsv")
            if (r["word"], r["phones"]) not in v1]


#: The voiceless consonants of CMUdict's phone set. The raising rule as
#: M-322 states it (2026-10-30): a PRICE vowel AY straight before one of
#: these gains a raised alternate UI, its stress kept.
VOICELESS = frozenset("P T K F TH S SH CH HH".split())


def _raised(phones):
    """-> `phones` with each AY before a voiceless consonant read UI, or
    None when no AY stands there: the stated rule, on the row's own phones."""
    out = [("UI" + p[2:]) if p[:2] == "AY" and nxt in VOICELESS else p
           for p, nxt in zip(phones, phones[1:] + [""])]
    return out if out != list(phones) else None


def test_reviewed_v2():
    print("\n13. v2 adds exactly two reviewed rows, isolated from v1 and derivation")
    import csv
    import json
    import hashlib
    from pathlib import Path
    v1, v2 = S.resolve_version("v1"), S.resolve_version("v2")
    check("v2 is frozen at its reviewed bytes",
          v2["sha256"] == "bec6e6ddf8522b1f6ffc01bea806ef1ddb71584b2f8630670e8538de4c52fc51"
          and v2["rows"] == 205)
    # 2026-10-10..2026-12-10: ~~`added` were the rows whose word was one of
    # two typed words~~. The additions are read from the shipped files
    # (`_v2_additions`); that there are exactly two is held by the count
    # below, the sha256 pin above and the manifest's `rows`.
    rows1 = _tsv_rows("lexicon_supplement.tsv")
    rows2 = _tsv_rows("lexicon_supplement_v2.tsv")
    added = _v2_additions()
    check("all 203 v1 rows survive unchanged; exactly two reviewed rows are added",
          len(rows2) == 205 and len(added) == 2
          and [r for r in rows2 if r not in added] == rows1,
          [r["word"] for r in added])
    plurals = [r for r in added if r["source"].endswith(":plural")]
    check("PREMISE: exactly one added row is the reviewed plural (source "
          "`...:plural`) and one is its singular", len(plurals) == 1,
          [r["source"] for r in added])
    if len(plurals) != 1:
        return
    plural = plurals[0]
    single = next(r for r in added if r is not plural)
    # The DEFAULT is what new connector work reads (owner decision
    # 2026-10-11: v2). The bare CLI flag is #522's spelling and keeps meaning
    # v1, so a saved command line never changes what it reads.
    check("v2 is the default for new work; the legacy bare flag still means v1",
          S.load_versions()["default"] == "v2" and S.canonical_version(True) == "v1")
    new = S.SupplementedLexicon(version="v2", expected_sha256=v2["sha256"])
    old = S.SupplementedLexicon(version="v1", expected_sha256=v1["sha256"])
    # 2026-10-30 (M-322): `dictionary_readings` was `[reading]`; the
    # reviewed row now also carries its rule-derived raising reading (AY
    # before a voiceless T -> UI) after it. The first reading is unchanged.
    # 2026-12-10: ~~the words, phones, sources and raised readings typed
    # here~~ -- each comes from its row: `phones`, `source`, and the raised
    # alternate by the stated rule (`_raised`).
    for kind, row in (("the singular", single), ("the plural", plural)):
        word, reading = row["word"], row["phones"].split()
        alt = _raised(reading)
        check(f"{kind} reads exactly the reviewed phones and stress under v2, "
              f"then its raised alternate",
              new.transcribe_word(word) == (reading, False)
              and new.dictionary_readings(word) == [reading] + ([alt] if alt else []),
              f"{word}: {new.dictionary_readings(word)}")
        check(f"{kind} retains its own attested/derived provenance",
              new.reading_source(word, reading) == row["source"],
              f"{word}: {new.reading_source(word, reading)} vs {row['source']}")
        check(f"{kind} stays absent and unread in v1 and plain CMUdict",
              all(word not in lex.entries and lex.transcribe_word(word)[1]
                  for lex in (old, PLAIN)), word)
    check("v2 identifies its own immutable basis",
          S.lexicon_identity(new) == {"supplement_id": "v2", "sha256": v2["sha256"]})
    try:
        S.resolve_version("v2", v1["sha256"])
        refused = False
    except S.SupplementUnavailable:
        refused = True
    check("a v1 saved hash cannot silently select v2", refused)
    # Remove only the finite plural row: the singular must not become a stem
    # for the engine's productive plural reduction or fallback.
    text = Path(v2["abspath"]).read_text()
    path = _write([line for line in text.splitlines()
                   if not line.startswith(plural["word"] + "\t")])
    try:
        singular_only = S.SupplementedLexicon(supplement_path=path)
        check("the positive control still reads the retained singular",
              singular_only.transcribe_word(single["word"])
              == (single["phones"].split(), False))
        check("without its explicit row, the plural is not derived from the supplement",
              singular_only.transcribe_word(plural["word"])[1]
              and singular_only.dictionary_readings(plural["word"]) == [])
    finally:
        os.remove(path)
    # The plural's plural is spelled by the plural rule's own letter.
    check("v2 adds no productive plural of its plural",
          new.transcribe_word(plural["word"] + "s")[1]
          and plural["word"] + "s" not in new.entries)
    sources = {row["source_id"]: row for row in csv.DictReader(
        open(os.path.join(ROOT, "data", "sources.tsv"), encoding="utf-8"), delimiter="\t")}
    check("both source registrations have separate provenance rows",
          all(r["source"] in S.SOURCES and r["source"] in sources for r in added)
          and len({r["source"] for r in added}) == 2)
    # ~~plural = next(r for r in added if r["word"] == "streetlights")~~
    # (2026-12-10): the plural row is read above, by its `:plural` source.
    check("the plural is explicitly a reviewed finite derivation, not attested or rule-generated",
          "NOT directly attested" in plural["basis"]
          and plural["review"].startswith("reviewed:")
          and "no productive" in plural["basis"])
    assets = json.loads(Path(ROOT, "data", "runtime_assets.json").read_text())
    files = {f["path"]: f for a in assets["assets"] for f in a.get("files", [])}
    for rel in ["data/lexicon_supplement_v2.tsv", "data/lexicon_supplement_versions.json", "data/sources.tsv"]:
        content = Path(ROOT, rel).read_bytes()
        record = files.get(rel, {})
        check(f"runtime inventory matches combined-tree {rel}",
              (record.get("bytes"), record.get("sha256")) ==
              (len(content), hashlib.sha256(content).hexdigest()))
    rc, out = _cli("--lexicon-supplement=v2", "declaration")
    check("the actual CLI resolves and discloses v2", rc == 0 and "supplement v2" in out, out[-160:])


def test_screen_reads_the_supplement():
    """14. M-321 (2026-10-12): the screen and `types` judge words
    through the lexicon they were handed. `screen_pairs` built its schema
    reader from the plain module reader, so under v2 `streetlights` stood in
    all 37 askable schemas undecided and a declared `schema:` relation
    REFUSED at the screen while the grade judged the same pair. One helper,
    `revise.relation_phonology_for`, now serves the Reviser and the screen."""
    print("\n14. M-321: screen and types read the supplement the grade reads")
    import json
    from quality.revise import (Reviser, relation_phonology_for,
                                _relation_phonology)
    from quality.schemes import mandate
    V2 = S.SupplementedLexicon(version="v2")
    check("one helper: a plain lexicon (or none) gets the shared plain reader",
          relation_phonology_for(PLAIN) is _relation_phonology()
          and relation_phonology_for(None) is _relation_phonology())
    check("...a supplemented one gets a reader carrying it, and the Reviser "
          "answers through the same helper",
          relation_phonology_for(V2).lexicon is V2
          and Reviser(lex=V2)._relation_phonology().lexicon is V2)
    rel = "schema:perfect rhyme"
    rows = {}
    import random
    from quality import corpus_lines as CL

    def monosyllable(word):
        return word.isalpha() and CL.syllables(word) == 1

    # 2026-12-10: ~~"streetlights" and its typed tails ("AY", "T", "S") /
    # ("AY",), ("IY",)~~. The word is a v2 addition drawn by seed from the
    # shipped file (`_v2_additions`); its tail is its row's phones from the
    # last stressed vowel (1 or 2) on, the excluded vowels the row's stressed
    # ones -- the file's answer, not the reader's.
    added = sorted(_v2_additions(), key=lambda r: r["word"])
    entry = random.Random(f"{CL.seed()}/supplement/screen-row").choice(added)
    word, row_phones = entry["word"], entry["phones"].split()
    at = max(i for i, p in enumerate(row_phones) if p[-1] in "12")
    tail = tuple(p.rstrip("012") for p in row_phones[at:])
    stressed = {(p[:-1],) for p in row_phones if p[-1] in "12"}

    def partner(tail, tag):
        # Match the final stressed syllable of the reviewed row.
        return CL.draw_words(1, tag, where=lambda w:
                             monosyllable(w) and CL.end_key(w, "rhyme") == tail,
                             min_files=1)[0]["word"]

    try:
        positive = partner(tail, "supplement/plural-partner")
        negative = CL.draw_words(1, "supplement/unrelated", where=lambda w:
                                 monosyllable(w) and CL.end_key(w, "assonance")
                                 not in stressed)[0]["word"]
    except CL.PoolTooSmall as error:
        check("PREMISE: a rhyming and an unrelated one-syllable partner are "
              "drawn for the v2 addition", False, f"{word} {tail}: {error}")
        return
    for kind, b in (("a rhyming", positive), ("an unrelated", negative)):
        row = LH.screen_pairs([word, b], lex=V2, relation=rel)[0]
        lines = [c.format(w=w) for c, w in zip(LH._SCREEN_CARRIERS, (word, b))]
        g = Reviser(lex=V2).grade(lines, mandate([[1, 2]], n_lines=2,
                                                 default_relation=rel))
        graded = (None if g["refusals"] else not g["violations"])
        rows[b] = (row, graded)
        check(f"the v2 addition ~ {kind} partner: the screen's declared "
              f"verdict is the grade's",
              row["named"] is not None and row["named"] == graded,
              (word, b, row["named"], graded, row["named_reason"], g["refusals"][:1]))
    row = rows[positive][0]
    check("the v2 addition ~ its rhyming partner stands in `perfect rhyme` "
          "under v2, and no longer in all 37 schemas undecided",
          "perfect rhyme" in row["schema_relations"]
          and len(row["undecided"]) < 37,
          (word, positive, row["schema_relations"], len(row["undecided"])))
    # 2026-12-10: ~~"a v1 rule row reads the same way" (sixty-six)~~ --
    # deleted. It could not fail for its stated reason: since the hyphen
    # ruling of 2026-11-24 the plain reader reads every one of the 135
    # `rule:number-compound` words from its CMUdict pieces (measured: the
    # screen refuses none of them under CMUdict alone), so the check passed
    # with the supplement withheld. The rule stays covered by the check
    # above and by the refusal below.
    plain = LH.screen_pairs([word, positive], lex=PLAIN, relation=rel)[0]
    check("CMUdict alone: the v2 addition still REFUSES, judged on nothing",
          plain["refused"] and plain["named"] is None
          and plain["schema_relations"] == [], plain)
    control, = CL.draw_word_pairs(1, "supplement/plain-control", where=monosyllable)
    ctl_p = LH.screen_pairs(list(control), lex=PLAIN)[0]
    ctl_s = LH.screen_pairs(list(control), lex=V2)[0]
    check("CONTROL: a pair CMUdict reads answers identically with and "
          "without the supplement",
          all(ctl_p[k] == ctl_s[k] for k in
              ("schema_relations", "undecided", "coarse_relations", "codes")),
          (ctl_p["schema_relations"], ctl_s["schema_relations"]))

    def _record(out):
        line = [x for x in out.splitlines() if "lyric result: " in x]
        return json.loads(line[-1].split("lyric result: ", 1)[1]) if line else {}
    rc, out = _cli("--lexicon-supplement=v2", "types", word, "--",
                   positive, "--position=end")
    rec = _record(out)
    check("`types` under v2 names the registry schemas the screen names, and "
          "its record carries the basis",
          rc == 0 and "registry schemas: none" not in out
          and "perfect rhyme" in out.split("as two line-final words", 1)[-1]
          and rec.get("status") == "typed"
          and (rec.get("lexicon") or {}).get("supplement_id") == "v2",
          out[-400:])
    rc, out = _cli("types", word, "--", positive, "--position=end")
    rec = _record(out)
    check("`types` on CMUdict alone stays UNREADABLE, with a null basis",
          rc == 0 and "UNREADABLE in eng" in out
          and rec.get("status") == "unreadable"
          and rec.get("lexicon") == {"supplement_id": None, "sha256": None},
          out[-300:])


def test_a_lexicon_per_call_keeps_one_rule_index():
    """15. A LONG-LIVED WORKER BUILDS A LEXICON PER CALL (2026-11-15).
    `LH._rules_bearing` indexes a lexicon's rules table by the table's
    identity and keeps the index. Each supplemented lexicon made its own copy
    of the table, so every call left one more index behind and none was ever
    released: the worker grew 12-20 MB a call. Equal tables are one object
    now, so a lexicon per call asks the index it already holds."""
    print("\n15. a lexicon per call keeps one rule index, not one per call")
    for version in (row["id"] for row in S.load_versions()["versions"]):
        first = S.SupplementedLexicon(version=version)
        word = next(iter(first.reading_rules))[0]
        LH._rules_bearing(first, word)
        held = len(LH._RULES_BY_WORD)
        answers = set()
        for _ in range(3):
            lex = S.SupplementedLexicon(version=version)
            answers.add(frozenset(LH._rules_bearing(lex, word)))
            check(f"{version}: a second lexicon shares the first one's rules table",
                  lex.reading_rules is first.reading_rules)
        check(f"{version}: three more lexicons add no index "
              f"({held} held before, {len(LH._RULES_BY_WORD)} after)",
              len(LH._RULES_BY_WORD) == held)
        check(f"{version}: and the answer is the same from each",
              answers == {frozenset(LH._rules_bearing(first, word))}, answers)
    plain_rules = PLAIN.reading_rules
    check("CONTROL: the plain lexicon's table is not the supplemented one, and "
          "the supplement's own readings are still in the supplemented table only",
          SUPP.reading_rules is not plain_rules
          and len(SUPP.reading_rules) >= len(plain_rules)
          and all(k in SUPP.reading_rules for k in list(plain_rules)[:50]),
          (len(SUPP.reading_rules), len(plain_rules)))


def main():
    for fn in (test_shipped_file, test_contract_refusals,
               test_plain_lexicon_untouched, test_derivation_reads_cmudict_alone,
               test_whole_before_piece, test_witnesses, test_reading_sources,
               test_identities_move, test_tokenizer_keys, test_consumer_paths,
               test_cli, test_versions, test_reviewed_v2,
               test_screen_reads_the_supplement,
               test_a_lexicon_per_call_keeps_one_rule_index):
        fn()
    print(f"\n{'ALL PASS' if not FAILURES else 'FAILURES: ' + str(FAILURES)}")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
