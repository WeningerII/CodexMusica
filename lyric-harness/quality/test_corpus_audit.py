#!/usr/bin/env python3
"""Pins for `quality/audit_corpus.py` — the corpus auditor's own oracle.

Same shape and same standard as `quality/test_register_audit.py`, and for the
same reason. Doctrine 94: a positive-case suite cannot find a rule that is too
generous, and an auditor is exactly that shape of instrument. Its generous
failure mode is SILENCE — a check that stops firing because a regex drifted
looks identical to a corpus that got fixed. So the calibration set here is the
errors this repo ALREADY KNOWS ABOUT, and the test fails if the auditor stops
rediscovering them:

  1. the Háttatal consonant wipe        doctrine 52
  2. the byte-identical cltk pair       doctrine 51
  3. Malay extract-vs-source population doctrine 79 / 70

Each case runs twice — see `audit_corpus.calibrate`. The PLANTED half is a
fixture that carries the mechanism and travels with this file, so it runs with
no network and no scratch tree. The REAL half runs only when the tree is
reachable and checks the recorded FIGURE (3,474 Greek-block characters in 121
pages; md5 c221b376…; 705/330 blocks, `-uk` 0 against 2). A missing tree is
UNREACHABLE and does not fail — doctrine 49 — but it is never silent.

THE SECOND HALF OF THIS FILE IS THE OTHER DIRECTION, and it is the half a
calibration set usually forgets. An auditor that only ever reports findings is
not measuring anything, so there are also pins on the checks that must come
back CLEAN on this corpus and on the two false-positive classes this auditor
already produced and had removed:

  * a prose sentence is not a declared count (33 FAILs, 30 of them the
    auditor's own)
  * an extract's md5 is not its source's md5 (8 FAILs, all of them the
    auditor's own)

Both are pinned, because a fix that is not tested is a fix that comes back.

    python3 quality/test_corpus_audit.py

Deliberately cheap where it can be: the planted calibration and the
false-positive pins take about a second. The whole-corpus pins load 269 files
and take about twenty.
"""

import os
import re
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from quality import audit_corpus as AC   # noqa: E402
from quality import corpus_lines as CL   # noqa: E402

FAILURES = []

#: SONG TEXT IS DRAWN, NEVER TYPED (the owner's rule of 1 Dec 2026). Every
#: English sung line the fixtures below plant is drawn by seed from the song
#: collection (`quality/corpus_lines.py`), one tag per use, prefixed
#: `test_corpus_audit/`; LYRIC_DRAW_SEED=N draws others. A drawn line is plain
#: (ASCII letters, spaces and `,.;:!?'` only: no digit, bracket or dash), three
#: to twelve words long, and holds a lower-case letter. Non-English lines,
#: bylines, licence text and header rows stay typed: they are not sung text.
_PLAIN = CL.filter_from(words="3-12", plain=True)


def _drawn(n, what, where=None):
    """-> n plain sung lines drawn under `test_corpus_audit/<what>`."""
    return CL.lines(n, "test_corpus_audit/" + what,
                    lambda l: (_PLAIN(l) and any(c.islower() for c in l)
                               and (where is None or where(l))))


def _words_only(line):
    """-> a plain line as an edition-blind reader sees it: lower case, every
    mark but the apostrophe a space, spacing collapsed. Declared here from
    spelling, so the fixtures' premises are not read through the auditor."""
    return " ".join(re.sub(r"[^a-z0-9 ']+", " ", line.lower()).split())


def check(name, cond, detail=""):
    if cond:
        print("  ok    %s" % name)
    else:
        print("  FAIL  %s   %s" % (name, detail))
        FAILURES.append(name)


_CASES = None


def cases():
    global _CASES
    if _CASES is None:
        _CASES = AC.calibrate(verbose=False)
    return _CASES


def _case(prefix):
    for c in cases():
        if c["case"].startswith(prefix):
            return c
    return {"planted": {"verdict": "NOT REGISTERED", "detail": prefix},
            "real": {"verdict": "NOT REGISTERED", "detail": prefix}}


# ---------------------------------------------------------------------------
# 1. THE CALIBRATION SET — the errors we already know about
# ---------------------------------------------------------------------------


def test_calibration_hattatal():
    """Doctrine 52. The 1848 Arnamagnæan Háttatal OCR reads fine and contains
    ZERO occurrences of any of `þ ð æ ǫ ø œ` and the accented vowels, with
    3,474 Greek-block characters standing in their place across 121 pages.

    If the planted half stops firing, check F went blind. If the real half
    stops matching 3,474, either the OCR on disk is a different scan or the
    window search changed — both need a human, neither may pass silently.
    """
    c = _case("1")
    check("F re-finds the consonant wipe on the planted fixture",
          c["planted"]["verdict"] == "REDISCOVERED", c["planted"]["detail"])
    check("the real 1848 OCR reproduces 0 channel chars and 3,474 Greek",
          c["real"]["verdict"] != "MISSED", c["real"]["detail"])


def test_calibration_cltk_pair():
    """Doctrine 51. `cltk/non_texts` and `cltk/old_norse_texts_heimskringla`
    are byte-identical, md5 c221b3761633838018e24ccf4e43e7fd. Four sources,
    one edition, one editor's decisions, one rights status."""
    c = _case("2")
    check("E re-finds the byte-identical pair on the planted fixture",
          c["planted"]["verdict"] == "REDISCOVERED", c["planted"]["detail"])
    check("the real cltk pair still hashes to c221b376…",
          c["real"]["verdict"] != "MISSED", c["real"]["detail"])
    check("the recorded md5 has not been edited out of the module",
          AC.RECORDED["cltk_md5"] == "c221b3761633838018e24ccf4e43e7fd")


def test_calibration_malay_population():
    """Doctrine 79, and this session's instance of it. `-uk` is 0 on the
    513-line staged extract and 2 (`teluk`, `bertepuk`) on the 330 Malay
    blocks of PG47873 it was cut from.

    The auditor must do TWO things, not one: see that the extract is contained
    in its source (check E), and refuse to print the extract's zero without
    the population it is a zero of (check G). A zero with no population is how
    the error propagated in the first place.
    """
    c = _case("3")
    check("E+G re-find the extract-vs-source split on the planted fixture",
          c["planted"]["verdict"] == "REDISCOVERED", c["planted"]["detail"])
    check("the real PG47873 reproduces 705/330 blocks and -uk 0 vs 2",
          c["real"]["verdict"] != "MISSED", c["real"]["detail"])


def test_calibration_overall():
    """The gate `--calibrate` exits on."""
    check("calibration_failed() agrees with the three cases",
          AC.calibration_failed(cases()) is False,
          str([(c["case"], c["planted"]["verdict"], c["real"]["verdict"])
               for c in cases()]))


# ---------------------------------------------------------------------------
# 2. DOCTRINE 70's FIGURE, ON THE FILE IN THIS REPOSITORY
#
# The real half of case 3 needs a scratch tree. This one does not: the staged
# Malay file is committed, and doctrine 70's amended figure is measured over
# it. So this is the part of the Malay calibration that runs everywhere.
# ---------------------------------------------------------------------------


def test_doctrine_70_figure_on_the_staged_file():
    p = os.path.join(AC.ROOT, "corpus", "song", "msa_skeat_pantun.txt")
    if not os.path.exists(p):
        check("staged Malay file present", False, p)
        return
    cf = AC.CorpusFile(p)
    counts, ntok = AC._uk_ung(cf.verse_lines)
    check("513 verse lines", len(cf.verse_lines) == 513, len(cf.verse_lines))
    check("2,111 tokens under doctrine 70's stated rule", ntok == 2111, ntok)
    check("-ong 38 tokens / 26 types",
          counts["ong"][:2] == (38, 26), counts["ong"])
    check("-ok 28 tokens / 15 types",
          counts["ok"][:2] == (28, 15), counts["ok"])
    check("-ung 0 and -uk 0 ON THIS FILE",
          counts["ung"][0] == 0 and counts["uk"][0] == 0,
          (counts["ung"], counts["uk"]))
    # and check G must report the SAME numbers, on the SAME tokenisation.
    # It did not at first: the module's default token rule reads
    # `munchong-'kau` as `munchong` + `kau` and counts 39 `-ong` where
    # doctrine 70's rule counts 38. One token, and it is the difference
    # between reproducing the record and quietly disagreeing with it.
    fs = AC.check_orthography([(AC.display_path(p), cf)], AC.Sources())
    check("check G reports doctrine 70's 66 preserving over 2,111 tokens",
          any("66 preserving" in f.measured and "2111 tokens" in f.measured
              for f in fs),
          [f.measured for f in fs])


# ---------------------------------------------------------------------------
# 3. THE TWO FALSE-POSITIVE CLASSES THIS AUDITOR ALREADY PRODUCED
#
# Both were caught on the first full run and both are pinned, because an
# auditor that manufactures findings is worse than one that misses them: a
# reader cannot tell a manufactured finding from a real one, so every real
# finding it prints loses its warrant too.
# ---------------------------------------------------------------------------


def test_prose_is_not_a_declared_count():
    """`cym_song_alun.txt` says "(3 hymns + 3 songs; the free-metre half of
    Gwaith Alun" in prose and `# songs: 6` as a field. 6 is the count of the
    file; 3 is a description of the volume. The first version of check B read
    the prose and reported 33 FAILs, 30 of them its own."""
    tmp = tempfile.mkdtemp(prefix="audit_corpus_fp_")
    p = os.path.join(tmp, "cym_fixture.txt")
    open(p, "w", encoding="utf-8").write(
        "# lang: cym  |  half: SONG (3 hymns + 3 songs; the free-metre half)\n"
        "# songs: 2\n"
        "# note: 852 ghazals in the source; its 50 songs are present\n"
        "\n--- TITLE: one\n[VERSE 1]\nllawer o ddyddiau\n"
        "\n--- TITLE: two\n[VERSE 1]\nffordd y bydd hi\n")
    cf = AC.CorpusFile(p)
    fs = AC._check_declared_counts("cym_fixture.txt", cf, cf.header_fields())
    check("the `# songs: 2` field is checked and passes",
          cf.titles == 2 and not fs,
          "titles=%d findings=%s" % (cf.titles, [f.what for f in fs]))
    check("the prose `3 songs`, `852 ghazals` and `50 songs` are NOT read as "
          "claims about this file", not fs, [f.what for f in fs])


def test_an_extract_md5_is_not_its_source_md5():
    """A `local:` row records the md5 of the STAGED bytes; a header records
    the md5 of the UPSTREAM bytes. Comparing them is comparing an extract to
    its source and calling the difference a defect — doctrine 79's error,
    committed by the instrument built to find it. It produced 8 false FAILs."""
    src = AC.Sources()
    files = AC.load(only=["corpus/song/eng_hall_*.txt"])
    if not files:
        check("eng_hall_* files present", False, "none loaded")
        return
    fs = [f for f in AC.check_header(files, src) if f.severity == AC.FAIL]
    check("no eng_hall_* file FAILs check B on an upstream-md5 comparison",
          not fs, [(f.path, f.what) for f in fs])
    # and the check is not merely disabled: it must still be EXERCISED.
    exercised = 0
    for rel, cf in files:
        if cf.header_md5s() and src.parent_of(cf):
            exercised += 1
    check("the upstream-md5 comparison is still exercised on those files",
          exercised >= 5, exercised)


# ---------------------------------------------------------------------------
# 4. THE CHECKS MUST BE EXERCISED, NOT MERELY QUIET
#
# `battery.py` HAD no assert and returned 0 regardless; this file exists partly
# so this module never becomes that. A check with zero findings is only good
# news if it actually ran on something. (Past tense since `9396946`,
# 2026-08-11: battery.py gained `assert_pinned` and now exits 1 on drift.
# Corrected 2026-08-13 — the hazard this comment names is real and this file
# still guards it; battery.py is simply no longer the example of it.)
# ---------------------------------------------------------------------------

_FILES = None
_SRC = None


def corpus():
    global _FILES, _SRC
    if _FILES is None:
        _SRC = AC.Sources()
        _FILES = AC.load()
    return _FILES, _SRC


def test_the_walk_reports_what_it_did_not_walk():
    """Doctrine 34 can only be asked of a file the WALK HANDED OVER.

    `load()` reads two extensions. Anything else under `corpus/` reached no
    check at all — so for a `.csv` or `.tsv` the question was not answered NO,
    it was NOT ASKED, and the audit would report the tree clean without ever
    having looked. MEASURED 2026-08-16: all 269 files are `.txt`/`.json`, so
    the hole was LATENT — which is exactly why it survived a year of runs.

    THE PLANT IS THE POINT. A latent hole cannot be demonstrated by asserting
    zero: `unwalked() == []` is true of a working check and of a deleted one
    alike. So this section CREATES a file the walk skips, requires the audit
    to name it, and removes it — the same two-sided shape every other lane
    this week used, applied to a population that is empty today.
    """
    import tempfile
    base = tempfile.mkdtemp()
    sub = os.path.join(base, "corpus")
    os.makedirs(sub)
    for n in ("a.txt", "b.json", "c.csv", "d.tsv", "notes.md"):
        with open(os.path.join(sub, n), "w", encoding="utf-8") as fh:
            fh.write("x\n")
    walked = {os.path.basename(r) for r, _cf in AC.load(sub)}
    skipped = {os.path.basename(p) for p in AC.unwalked(sub)}
    check("the walk reads exactly the declared extensions",
          walked == {"a.txt", "b.json"}, sorted(walked))
    check("and everything else is REPORTED as unwalked rather than dropped "
          "in silence — the population doctrine 34 was never asked of",
          skipped == {"c.csv", "d.tsv", "notes.md"}, sorted(skipped))
    check("the two sets partition the tree: nothing is in both, nothing is "
          "in neither (doctrine 79 — two counts, and they must add up)",
          not (walked & skipped) and len(walked) + len(skipped) == 5,
          f"{len(walked)} walked + {len(skipped)} unwalked")
    check("the exclusion is a NAMED constant, not a literal inside the walk",
          AC.EXTS == (".txt", ".json"), str(AC.EXTS))
    # AND THE SHIPPED TREE, stated rather than assumed: today it is empty, and
    # a NOTE per skipped file means the committed shape moves the moment it is
    # not — `--verify-shape` is what turns this from a report into a gate.
    # THE WIRING, NOT THE HELPER — and this is the check the first draft
    # of this section did not have. Everything above tests `unwalked()`
    # and `load()` directly, so stubbing check A's call to `for p in []`
    # left all of it GREEN: the population was computed correctly and
    # reported to nobody, which is the exact shape this whole lane is
    # about. Drive the AUDIT and require the finding.
    _files, findings = AC.audit(sub)
    named = sorted(f.path for f in findings if "NOT WALKED" in f.what)
    check("the AUDIT reports every skipped file — not just the helper "
          "that can find them",
          {os.path.basename(p) for p in named}
          == {"c.csv", "d.tsv", "notes.md"}, named)
    check("...and it reports the tree it was HANDED, not the shipped one "
          "— the first implementation called `unwalked()` with no root",
          all(p.startswith(sub) or "/corpus/" in p for p in named)
          and not any("song/" in p for p in named), named[:3])
    check("the shipped corpus/ has NOTHING the walk skips today, so this "
          "check is latent by measurement and not by construction",
          AC.unwalked() == [], AC.unwalked()[:5])


def test_every_file_reaches_a_row():
    """Doctrine 34, the live assertion. A file with no row IS the defect."""
    files, src = corpus()
    none = [rel for rel, cf in files
            if src.route(cf, rel)[0] == AC.ROUTE_NONE]
    check("every corpus file reaches a data/sources.tsv row",
          not none, none[:6])
    check("the corpus is not empty (the check ran on something)",
          len(files) > 200, len(files))


#: A file that names TWO sources, one of which has a row and one of which does
#: not.  This is the shape three real corpus files had, and the shape check A
#: could not see: `Sources.route` stops at the first header id that resolves,
#: so the declared half answered for the undeclared one. Its two sung lines
#: are drawn. DRAWN 2026-12-10 (typed words, round 3): ~~The listening earth
#: had turned her face away, / And all the singing rivers...~~.
_TWO_SOURCES = """\
# author: PLANTED FIXTURE D
# source: GITenberg/The-Home-Book-of-Verse---Volume-1_2619 2619.txt md5 \
cc5e9f7b88436840e62b5ae53ca193e8
# licence: public domain - Project Gutenberg; edition published 1912
# source: GITenberg/There-Is-No-Such-Book_99999 99999.txt md5 \
00000000000000000000000000000000
# licence: public domain - Project Gutenberg; edition published 1899

--- TITLE: one
--- SOURCE: PG2619
[VERSE 1]
""" + "".join(l + "\n" for l in _drawn(2, "two_sources"))


def _plant_two_sources(tmp, name, body):
    p = os.path.join(tmp, name)
    open(p, "w", encoding="utf-8").write(body)
    return AC.display_path(p), AC.CorpusFile(p)


def test_a_second_header_source_must_reach_a_row_too():
    """Doctrine 34, and the hole this test was written for.

    `check_row` used to ask `Sources.route`, which returns on the FIRST
    `# source:` id that matches a row. A file with two headers passed if
    EITHER resolved, so doctrine 34's real question — is everything in this
    file DECLARED — was being answered by a different question, is this file
    REACHABLE. Three shipped files were in exactly that state and the auditor
    reported 0 FAIL over all 269 of them:

        corpus/song/eng_american_ann_taylor.txt              42947, declared 2nd
        corpus/song/eng_american_jane_taylor.txt             42947, declared 3rd
        corpus/song/eng_american_margaret_junkin_preston.txt 16480, declared 1st

    BOTH ORDERS ARE PLANTED, because the bug is not about position: the
    Beechenbrook case declared the undeclared source FIRST and still passed,
    since `parent_ids` is scanned longest-first and not in header order. And
    the pin that makes this a demonstration rather than an assertion is the
    third check below: `route()` STILL answers ROUTE_HEADER on the planted
    file. The old check was not merely quiet on this fixture — it was
    affirmatively satisfied by it.

    The control is the other half, and it is the half a liveness test skips:
    withdraw the unresolved header and the check must go silent. A check that
    fires on the fixture and on its control is not detecting anything.
    """
    tmp = tempfile.mkdtemp(prefix="audit_corpus_a_")
    src = AC.Sources()

    def fails_for(rel, findings):
        return [f for f in findings
                if f.severity == AC.FAIL and f.path == rel]

    # 1 — good header first, undeclared second (the Taylor shape)
    rel, cf = _plant_two_sources(tmp, "eng_planted_two.txt", _TWO_SOURCES)
    fs = fails_for(rel, AC.check_row([(rel, cf)], src))
    check("A FAILs the second `# source:` id when the first one resolves",
          len(fs) == 1 and "There-Is-No-Such-Book_99999" in fs[0].what,
          [(f.severity, f.what[:90]) for f in fs])

    # 2 — undeclared FIRST, good second (the Beechenbrook shape)
    swapped = _TWO_SOURCES.split("\n")
    swapped = "\n".join(swapped[:1] + swapped[3:5] + swapped[1:3]
                        + swapped[5:])
    rel2, cf2 = _plant_two_sources(tmp, "eng_planted_swap.txt", swapped)
    check("...and the planted file really is the same two declarations in the "
          "other order",
          cf2.source_declarations() == list(reversed(cf.source_declarations())),
          (cf.source_declarations(), cf2.source_declarations()))
    fs = fails_for(rel2, AC.check_row([(rel2, cf2)], src))
    check("A FAILs the FIRST `# source:` id too — the defect is not positional",
          len(fs) == 1 and "There-Is-No-Such-Book_99999" in fs[0].what,
          [(f.severity, f.what[:90]) for f in fs])

    # 3 — the demonstration: the OLD answer passes this file outright
    check("`route()` still answers ROUTE_HEADER on it, which is exactly why "
          "the old check reported 0 FAIL on the three real files",
          src.route(cf, rel) == (AC.ROUTE_HEADER,
                                 "GITenberg/The-Home-Book-of-Verse---Volume-1_2619"),
          src.route(cf, rel))

    # 4 — the control: withdraw the unresolved header, the check goes silent
    only_good = "\n".join(l for l in _TWO_SOURCES.split("\n")
                          if "99999" not in l and "1899" not in l)
    rel3, cf3 = _plant_two_sources(tmp, "eng_planted_one.txt", only_good)
    check("...and the fixture with only its resolving header is SILENT",
          not fails_for(rel3, AC.check_row([(rel3, cf3)], src)),
          [(f.severity, f.what[:90])
           for f in fails_for(rel3, AC.check_row([(rel3, cf3)], src))])


def test_every_declared_source_reaches_a_row():
    """Doctrine 34 over the live corpus, at the DECLARATION and not the file.

    `test_every_file_reaches_a_row` is the file-level assertion and it passed
    for the whole time the two editions below were undeclared. This is the one
    that could not.

    EXERCISED, NOT MERELY QUIET — the zero below is only news if the check ran
    on something, and its silent failure mode is a regex that stops extracting
    ids at all. 1367 id-shaped `# source:` declarations across 1175 files
    (REPINNED 2026-08-20 Tier-1 load; 587/514 at the Minstrel load)
    (REPINNED 2026-08-20 from 336/269: the Minstrel mass load's 245 files
    each declare the parent GITenberg id), 62 of which declare two or more;
    the handful of remaining `# source:` lines are the prose form
    (`# source: GITenberg PG 12907 -- file raw_12907-8.txt`), name no id,
    and are deliberately not covered — see `CorpusFile.source_declarations`.

    THE FALSE-POSITIVE HALF IS PINNED WITH THE SAME WEIGHT, because this
    module's own history is that a check which manufactures findings costs
    more than one that misses them (33 FAILs, 30 of them its own). Two shipped
    headers write a LONGER repo slug than the table does for the same GITenberg
    repo, and a containment-only match reports both as undeclared. They are one
    source, and stage 3 of `resolve_declared` — same org, same Project
    Gutenberg ebook number — is what says so.
    """
    files, src = corpus()
    decls = {rel: cf.source_declarations() for rel, cf in files}
    total = sum(len(v) for v in decls.values())
    # REPINNED 2026-08-20 (Montgomery twin): 1175 -> 1174 files. The
    # DECLARATION count is unmoved at 1,367: the merged-away file's one
    # `# source:` line was rewritten onto the survivor, so the corpus
    # makes exactly the same set of provenance claims through one fewer
    # file. Two counts, moving independently, which is why this check
    # states both (doctrine 79).
    # REPINNED 2026-08-20 (HBV safe subset + twin merges): 1,367 -> 2,007
    # declarations over 1,174 -> 1,423 files. Both move now, unlike the
    # Montgomery merge where only the file count did: HBV added 272 files
    # AND gave 191 existing ones a second book.
    # REPINNED 2026-08-22 (K-4, the Old Norse staging): 2,007 -> 2,014
    # declarations over 1,423 -> 1,430 files. Both move by SEVEN, which is
    # the signature of a load where every new file carries exactly one
    # `# source:` id and no existing file gained a second: the seven
    # `corpus/song/non_*.txt` are all cut from one compilation,
    # `sveinbjornt/sagadb.org`, admitted by owner ruling.
    # REPINNED 2026-10-04 (Otterbein refrain hymns): 2,014 -> 2,066
    # declarations over 1,430 -> 1,477 files. +47 files each carrying one
    # `# source:` id, and +5 declarations on the five existing files that
    # took appended hymns (Bonar, Faber, Cooper, Rankin, Root) -- 47 + 5 = 52.
    # 2026-10-08: 724 Library author files add one source declaration each;
    # 2066/1477 -> 2790/2201. Existing file declarations are unchanged.
    # Next ten Library collections: 76 author files and source declarations.
    # Previous 2790 declarations / 2201 files retained above as history.
    # Third ten Library imports: 51 more files/declarations, 2866/2277 -> 2917/2328.
    # 2026-10-27: the generated sonnets were deleted. That file declared no
    # `# source:`, so declarations stay 2917 and files go 2328 -> 2327.
    check("2917 id-shaped `# source:` declarations are checked, over 2327 "
          "files", total == 2917 and len(files) == 2327, (total, len(files)))
    # REPINNED 2026-08-20 (Tier-1): 62 -> 70 — eight of the 18 topped-up
    # files gained their first second source citation.
    # 70 -> 73 same sitting: three twin merges gave their keepers a second
    # book (Boker, Macarthy, Willson).
    # 73 -> 144 (Phase-1): Oxford/PAH items topped up 84 existing files
    # and 19 twin merges gave their keepers another book.
    # REPINNED 2026-08-20 (HBV): 144 -> 316.
    # REPINNED 2026-10-04 (Otterbein): 316 -> 319. Of the five files that
    # took appended hymns, Bonar, Faber and Cooper gained their first second
    # source; Rankin and Root already had two.
    check("319 files declare two or more sources — the case the file-level "
          "check cannot see",
          sum(1 for v in decls.values() if len(v) > 1) == 319,
          sum(1 for v in decls.values() if len(v) > 1))
    bad = [(rel, d) for rel, cf in files for d, _, _ in src.undeclared_sources(cf)]
    check("every declared `# source:` id reaches a data/sources.tsv row",
          not bad, bad[:6])

    # the two rows this fix added, by name: a zero above with these rows
    # deleted is the state the corpus shipped in.
    for sid in ("GITenberg/Little-Ann-and-Other-Poems_42947",
                "GITenberg/BeechenbrookA-Rhyme-of-the-War_16480"):
        check("data/sources.tsv declares %s" % sid, sid in src.by_id,
              sorted(k for k in src.by_id if "42947" in k or "16480" in k))

    # the abbreviated-slug pairs, which stage 3 exists for
    for declared, row in (
            ("GITenberg/Kanteletar--Suomen-kansan-wanhoja-lauluja-ja-wirsi-_7078",
             "GITenberg/Kanteletar_7078"),
            ("GITenberg/Malay-Magic-Being-an-introduction-to-the-folklore-and-"
             "popular-religion-of-the-Malay-Peninsula_47873",
             "GITenberg/Malay-Magic_47873")):
        got = src.resolve_declared(declared)
        check("the header's full slug resolves to the table's short one "
              "(%s)" % row.split("/")[-1],
              got is not None and _PG_NUM(got) == _PG_NUM(row), (declared, got))

    # ...and stage 3 must not become a wildcard: a different ebook number is
    # a different edition and must still be unresolved.
    check("a same-org id with an ebook number no row carries stays UNRESOLVED",
          src.resolve_declared("GITenberg/There-Is-No-Such-Book_99999") is None,
          src.resolve_declared("GITenberg/There-Is-No-Such-Book_99999"))


def _PG_NUM(sid):
    m = AC._PG_ID.match(sid.split("#")[0])
    return m.group(2) if m else None


def test_no_recorded_hash_has_drifted():
    files, src = corpus()
    fs = [f for f in AC.check_hash(files, src) if f.severity == AC.FAIL]
    check("no file has drifted from its recorded hash",
          not fs, [(f.path, f.measured) for f in fs][:4])
    # exercised: some rows DO record a hash, or the check is vacuous
    have = 0
    for rel, cf in files:
        route, sid = src.route(cf, rel)
        if route == AC.ROUTE_LOCAL and \
                ("md5 " in src.blobs.get(sid, "") or
                 "sha256 " in src.blobs.get(sid, "")):
            have += 1
    check("at least 40 files have a recorded hash to drift FROM",
          have >= 40, have)


def test_channel_check_is_exercised_and_finds_no_zero():
    """Check F must run on most of the corpus and find no Háttatal case in it.
    Both halves matter: a floor nobody reaches and a check nobody runs look
    identical from the summary line."""
    files, src = corpus()
    keyed = [rel for rel, cf in files
             if AC.declared_language(cf, rel)[0] in AC.CHANNEL]
    check("check F keys on a declared language for >90%% of the corpus",
          len(keyed) >= 0.90 * len(files), "%d of %d" % (len(keyed), len(files)))
    zeros = [f for f in AC.check_channel(files, src) if f.severity == AC.FAIL]
    check("no shipped corpus file has a ZERO channel",
          not zeros, [(f.path, f.what) for f in zeros][:4])


def test_distinct_bytes_finds_the_two_live_duplications():
    """Doctrine 51, live. This corpus HAD two item-level duplications and the
    auditor found both. Its own docstring said that when these stop firing,
    either they were fixed (check the corpus) or check E went blind (check the
    code). ANSWER, 2026-08-11: they were fixed.

    Coleridge/Wordsworth — the 1798 Lyrical Ballads is anonymous in its own
    bytes and was being split between the two files by a LINE-COUNT CAP
    (max_lines 200 vs 140) standing in for an author rule, so nine poems were
    staged twice. The 1800 second edition is signed `By W. WORDSWORTH.` and its
    Preface names a closed list of five poems by "a Friend"; that split is the
    source's own and it is what the corpus carries now.
    Tate/Brady — PG 16455 signs the shared hymn `Tate-Brady.`, a JOINT
    attribution, and the string "Brady" occurs nowhere else in the source. Both
    files claimed it solely, in opposite directions. It is one joint file now.

    THE ZEROS BELOW CANNOT DISTINGUISH A FIXED CORPUS FROM A BLIND CHECK, so
    they are not the evidence that E works — `test_check_E_can_actually_fire`
    is, and it plants a byte-identical pair and requires E to re-find it
    (doctrine 94).

    CORRECTION, 2026-08-11, cell AC: the sentence above was TRUE OF NOTHING
    when it was written. There was no `test_check_E_can_actually_fire` in this
    file — `grep '^def test_'` returned fifteen names and that was not one of
    them. The file-level half of E did have a liveness guard
    (`test_calibration_cltk_pair` plants two byte-identical FILES), but the
    ITEM-body half, which is the half that found both live duplications, had
    none. The named test now exists, immediately below, and it plants all three
    of E's units. A liveness guard cited in prose is doctrine 48's shape: a
    principle that lives only in prose gets followed as often as someone
    remembers it.

    E WAS ALSO TOO COARSE, and that half of the old note was right and is now
    closed. Its only unit was BYTE identity, so it saw none of the 94 pairs at
    >=60% line containment that a sweep over the 143 eng_* files found — 93
    distinct items, ~1,950 body lines counted twice, of which 3 were cross-file
    attribution errors of exactly the kind this test exists for. E has an item
    NEAR-duplicate unit now and `test_item_level_near_duplication_series` pins
    what it reports."""
    files, src = corpus()
    fs = [f for f in AC.check_distinct(files, src) if f.severity == AC.FAIL]
    check("E finds NO byte-identical item shared across two files",
          len(fs) == 0, [(f.path, f.what[:80]) for f in fs])
    ws = [f for f in fs if "wordsworth" in f.what or "coleridge" in f.what]
    check("...and specifically not the Lyrical Ballads pair, which was 9 "
          "item bodies staged under both authors",
          not ws, [f.what[:160] for f in ws])
    tb = [f for f in fs if "tate" in f.what or "brady" in f.what]
    check("...nor the Tate/Brady hymn, which was 1 item body claimed solely "
          "by each of two files",
          not tb, [f.what[:160] for f in tb])


#: CHECK E's FIXTURES ARE DRAWN, and built so they meet E's thresholds by
#: construction (`audit_corpus` ITEM_* constants; the premises are checked by
#: name in `test_check_E_can_actually_fire`). Every line is plain and reads,
#: edition-blind (`_words_only`), as more than ITEM_LINE_MIN_CHARS characters;
#: no two lines or titles of one draw read alike. DRAWN 2026-12-10 (typed
#: words, round 3): ~~The listening earth had turned her face away, ... A
#: CANDLE FOR THE DROWNED ... And carries what it carries to the end.~~.
_E_LONG = (lambda l: len(_words_only(l)) > AC.ITEM_LINE_MIN_CHARS)


def _distinct_lines(n, what):
    """-> n drawn lines no two of which read alike edition-blind (a line can
    stand in two files), from a draw with room to spare."""
    out, seen = [], set()
    for l in _drawn(n + 8, what, _E_LONG):
        if _words_only(l) not in seen:
            seen.add(_words_only(l))
            out.append(l)
    return out[:n]


_E_MARKS = (";", "--", ",", "!", ":", ".", "?")
_E_WORD = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)*")


def _reprint(line, i):
    """-> `line` as another printing sets it: its second word's first letter
    in the other case and its closing marks replaced by another, so the bytes
    differ and the words do not."""
    ws = list(_E_WORD.finditer(line))
    if len(ws) > 1:
        at = ws[1].start()
        line = line[:at] + line[at].swapcase() + line[at + 1:]
    body = line.rstrip(",.;:!?")
    tail = line[len(body):]
    marks = _E_MARKS[i % len(_E_MARKS):] + _E_MARKS
    return body + next(m for m in marks if m != tail)


def _recension(line, word):
    """-> `line` with its last word replaced by `word`: a recension."""
    last = list(_E_WORD.finditer(line))[-1]
    return line[:last.start()] + word + line[last.end():]


#: Fixture A: twelve drawn lines in three stanzas, under a drawn title.
_NEAR_A_LINES = _distinct_lines(14, "near_a")
_NEAR_A_TITLE, _NEAR_B_TITLE = _NEAR_A_LINES[12:14]
_NEAR_A_LINES = _NEAR_A_LINES[:12]
#: The two lines of A that B prints with another last word, and the words:
#: the last words of two more drawn lines, the first that differ.
_NEAR_B_SWAPPED = (8, 11)
_NEAR_B_WORDS = [CL.words_of(l)[-1] for l in _drawn(6, "near_b/words")]


def _stanzas(lines):
    return "".join("[VERSE %d]\n%s\n" % (k + 1,
                                         "\n".join(lines[4 * k:4 * k + 4]))
                   for k in range(len(lines) // 4))


def _near_b_lines():
    out, words = [], iter(_NEAR_B_WORDS)
    for i, l in enumerate(_NEAR_A_LINES):
        if i in _NEAR_B_SWAPPED:
            old = CL.words_of(l)[-1]
            out.append(_recension(
                l, next((w for w in words if w != old), old)))
        else:
            out.append(_reprint(l, i))
    return out


_NEAR_A = ("# author: PLANTED FIXTURE A\n# licence: n/a\n\n"
           "--- TITLE: %s\n" % _NEAR_A_TITLE + _stanzas(_NEAR_A_LINES))

#: The SAME poem, in the reading of a different printing, derived from A line
#: by line: ten of the twelve lines differ only in capital and closing mark
#: (`_reprint`) — which is what an editor is free to change — and two differ
#: in their last WORD (`_recension`), which is what a recension does.  Byte
#: identity sees two poems; so does an item-body md5.
_NEAR_B_LINES = _near_b_lines()
_NEAR_B = ("# author: PLANTED FIXTURE B\n# licence: n/a\n\n"
           "--- TITLE: %s\n" % _NEAR_B_TITLE + _stanzas(_NEAR_B_LINES))

#: One item that is really two: the extractor swallowed the printed title of
#: the second poem, which stands here, in capitals, as the first body line of
#: the first item's second stanza and is ALSO the title of a separate item in
#: the same file.  Four drawn lines for the first poem, eight for the second,
#: two drawn titles.
_RUNON_LINES = _distinct_lines(14, "runon")
_RUNON_TITLE1, _RUNON_TITLE2 = _RUNON_LINES[12:14]
_RUNON_ONE, _RUNON_TWO = _RUNON_LINES[:4], _RUNON_LINES[4:12]
_RUNON = ("# author: PLANTED FIXTURE C\n# licence: n/a\n\n"
          "--- TITLE: %s\n" % _RUNON_TITLE1
          + "[VERSE 1]\n%s\n" % "\n".join(_RUNON_ONE)
          + "[VERSE 2]\n%s\n%s\n" % (_RUNON_TITLE2.upper(),
                                     "\n".join(_RUNON_TWO[:4]))
          + "[VERSE 3]\n%s\n" % "\n".join(_RUNON_TWO[4:])
          + "\n--- TITLE: %s\n" % _RUNON_TITLE2 + _stanzas(_RUNON_TWO))


def _e_premises():
    """-> [(name, holds, detail)]: what check E's fixtures must be for its
    checks to mean anything, read from spelling and E's declared constants,
    never from E's own answer."""
    a = [_words_only(l) for l in _NEAR_A_LINES]
    b = [_words_only(l) for l in _NEAR_B_LINES]
    sig_a = {n for n in a if len(n) > AC.ITEM_LINE_MIN_CHARS}
    sig_b = {n for n in b if len(n) > AC.ITEM_LINE_MIN_CHARS}
    shared = sig_a & sig_b
    swapped = [b[i] for i in _NEAR_B_SWAPPED]
    ro_body = (_RUNON_ONE + [_RUNON_TITLE2.upper()] + _RUNON_TWO)
    at = len(_RUNON_ONE)
    t2 = _words_only(_RUNON_TITLE2)
    ro_all = [_words_only(l) for l in _RUNON_ONE + _RUNON_TWO]
    return [
        ("A holds at least ITEM_SIG_MIN distinct long lines",
         len(_NEAR_A_LINES) == 12 and len(sig_a) == 12
         and len(sig_a) >= AC.ITEM_SIG_MIN, (len(_NEAR_A_LINES), len(sig_a))),
        ("A's two titles read unlike each other and every body line",
         len({_words_only(_NEAR_A_TITLE), _words_only(_NEAR_B_TITLE)} - sig_a)
         == 2, (_NEAR_A_TITLE, _NEAR_B_TITLE)),
        ("every line of B differs from A's in its bytes",
         all(x != y for x, y in zip(_NEAR_A_LINES, _NEAR_B_LINES)),
         [x for x, y in zip(_NEAR_A_LINES, _NEAR_B_LINES) if x == y]),
        ("B's ten reprinted lines read as A's, its two swapped lines as none",
         all(b[i] == a[i] for i in range(12) if i not in _NEAR_B_SWAPPED)
         and not set(swapped) & set(a), swapped),
        ("A and B share at least ITEM_SHARED_MIN long lines, at or above "
         "ITEM_OVERLAP_FLOOR containment",
         len(shared) >= AC.ITEM_SHARED_MIN
         and len(shared) / min(len(sig_a), len(sig_b))
         >= AC.ITEM_OVERLAP_FLOOR, (len(shared), len(sig_a), len(sig_b))),
        ("the run-on's twelve lines and two titles all read unlike each other",
         len(set(ro_all) | {t2, _words_only(_RUNON_TITLE1)}) == 14,
         len(set(ro_all) | {t2, _words_only(_RUNON_TITLE1)})),
        ("the run-on's swallowed title reads as the second title, which is "
         "at least twelve characters",
         _words_only(_RUNON_TITLE2.upper()) == t2 and len(t2) >= 12, t2),
        ("the swallowed title stands past the opening (TITLE_ECHO_HEAD) with "
         "more than ITEM_MIN_LINES body lines after it, and is the only body "
         "line that reads as a title",
         at >= AC.TITLE_ECHO_HEAD and len(ro_body) - at > AC.ITEM_MIN_LINES
         and [_words_only(l) for l in ro_body].count(t2) == 1,
         (at, len(ro_body))),
    ]


def _plant_E(tmp, *names):
    """Write the requested fixtures and return them as `check_distinct` wants
    them.  Nothing here touches the real tree."""
    blobs = {"a": _NEAR_A, "b": _NEAR_B, "runon": _RUNON}
    out = []
    for n in names:
        p = os.path.join(tmp, "eng_planted_%s.txt" % n)
        open(p, "w", encoding="utf-8").write(blobs[n])
        out.append((AC.display_path(p), AC.CorpusFile(p)))
    return out


def test_check_E_can_actually_fire():
    """Doctrine 94, aimed at check E, and the test the file's own prose has
    been citing since before it was written.

    E has three units and each one's clean run on this corpus is a ZERO. A
    zero cannot tell a fixed corpus from a blind check, so every one of them
    gets a plant here and has to be re-found:

      1. two item bodies IDENTICAL across two files   (the Tate/Brady shape)
      2. two item bodies that are the same poem in TWO PRINTINGS, differing in
         punctuation, spelling and case, so no hash sees them  (the Watts /
         Otterbein shape, and the shape all three of this round's cross-file
         attribution errors had)
      3. one item that is really two, caught because the second poem's printed
         title survives as a body line and titles another item  (the run-on)

    And the other direction, which is the half a liveness test usually skips:
    each check must go SILENT when its plant is withdrawn. A check that fires
    on one fixture and also on its control is not detecting anything."""
    tmp = tempfile.mkdtemp(prefix="audit_corpus_e_")
    src = AC.Sources()

    # 0 — the drawn fixtures are what the checks below need, or the draw is
    #     named as the failure (`_e_premises`)
    for name, holds, detail in _e_premises():
        check("PREMISE: " + name, holds, "%s; %s" % (detail, CL.said()))

    # 1 — byte-identical item bodies across two files
    same = os.path.join(tmp, "eng_planted_same.txt")
    open(same, "w", encoding="utf-8").write(
        _NEAR_A.replace("PLANTED FIXTURE A", "PLANTED FIXTURE A2"))
    pair = _plant_E(tmp, "a") + [(AC.display_path(same), AC.CorpusFile(same))]
    fs = AC.check_distinct(pair, src)
    check("E re-finds two item bodies that are byte-identical across files",
          any(f.severity == AC.FAIL and "byte-identical across" in f.what
              for f in fs),
          [(f.severity, f.what[:90]) for f in fs])

    # 2 — the same poem in two printings.  NOT byte-identical: assert that
    #     first, or this fixture would be case 1 wearing a different name.
    two = _plant_E(tmp, "a", "b")
    bodies = [AC._items(cf)[0][1] for _, cf in two]
    check("...and the near-duplicate fixture is genuinely NOT byte-identical",
          "\n".join(bodies[0]) != "\n".join(bodies[1]),
          [bodies[0][0], bodies[1][0]])
    fs = AC.check_distinct(two, src)
    check("E re-finds one poem printed two ways across two files, which the "
          "item-body hash cannot see",
          any(f.severity == AC.FAIL and "line containment" in f.what
              for f in fs),
          [(f.severity, f.what[:90]) for f in fs])

    # 3 — the run-on
    ro = _plant_E(tmp, "runon")
    fs = AC.check_distinct(ro, src)
    check("E re-finds the RUN-ON: one item carrying another item's title as a "
          "body line",
          any("FALSE UNIT" in f.what and "RUN-ON" in f.measured for f in fs),
          [(f.severity, f.what[:90]) for f in fs])

    # the controls — withdraw the plant, the check must fall silent
    solo = _plant_E(tmp, "a")
    fs = AC.check_distinct(solo, src)
    check("E is SILENT on the fixture alone, with nothing to duplicate it",
          not fs, [(f.severity, f.what[:90]) for f in fs])
    clean = os.path.join(tmp, "eng_planted_clean.txt")
    # DRAWN 2026-12-10 (typed words, round 3): ~~"--- TITLE: A candle"~~ and
    # ~~"A CANDLE FOR THE DROWNED\n"~~ — the cut is the drawn second title.
    open(clean, "w", encoding="utf-8").write(
        _RUNON.split("--- TITLE: %s\n" % _RUNON_TITLE2)[0]
        .replace("\n%s\n" % _RUNON_TITLE2.upper(), "\n"))
    fs = AC.check_distinct(
        [(AC.display_path(clean), AC.CorpusFile(clean))], src)
    check("E is SILENT on the run-on fixture once the swallowed title and the "
          "item it pointed at are removed",
          not fs, [(f.severity, f.what[:90]) for f in fs])


def test_item_level_near_duplication_series():
    """E's new unit, on the live corpus, reported as a SERIES.

    Doctrine 16: 0.60 containment is an uncalibrated threshold and one of
    those fails toward whoever guessed. Doctrine 89: report the series, not
    the point, because a single count at a single cut cannot show whether the
    population is real or manufactured by the cut. Measured over the 388
    `eng_*` files at ITEM_SHARED_MIN 8 (REPINNED 2026-08-20; the 143-file
    column is the 2026-08-16 record):

        cut   pairs  within  cross    AT 616 FILES     AT 143 FILES
        0.30     53      45      8        46  39  7        39   39   0
        0.50     43      38      5        40  35  5        35   35   0
        0.60     31      31      0        31  31  0        31   31   0
        0.80     24      24      0        24  24  0        24   24   0
        1.00      5       5      0         5   5  0         5    5   0

    (REPINNED 2026-08-20, Phase-1. THE WITHIN-FILE COUNT ROSE 39 -> 45 AND
    THAT IS THE TWIN MERGE, NOT NEW DUPLICATION: merging a
    spelling-variant twin necessarily converts a CROSS-file variant pair
    into a WITHIN-file one, so the two columns trade rather than grow.)

    (REPINNED 2026-08-20, Tier-1 concurrent load; the 388-file column is
    the same day's Minstrel-load record, the 143-file column 2026-08-16.)

    THE CROSS-FILE ZERO HOLDS AT THE AUDIT'S OWN FLOOR (0.60) AND ABOVE.
    Below the floor the Minstrel mass load introduced four REAL cross-SOURCE
    variant printings — two printings of one song from two different books,
    textually far enough apart that neither is a copy of the other: Isobel
    Pagan's 'Ca' the Yowes' against Burns's rewrite (0.50 — both
    attributions are the tradition's own), James Home's Minstrel variant
    against James Hogg's 'O, Saw Ye This Sweet Bonny Lassie' (0.58), James
    Montgomery's Minstrel printing of 'Slavery That Was' against his own
    hymnal's 'Ages, ages have departed' (0.54 — WITHIN-file since the two
    Montgomery files were merged 2026-08-20, the pair itself unchanged),
    and Charles Mackay's
    'Cheer, Boys! Cheer!' against Henry Russell's parlour-song printing
    (0.38). The Tier-1 load added three more of the same kind: Lamar
    Fontaine's 'All Quiet Along the Potomac To-Night' (Southern War
    Songs' credit) against Ethel Lynn Beers's 'The Picket-Guard' at 0.55
    AND against her second printing at 0.50 — the Civil War's most
    famously CONTESTED attribution, and both credits are the editions'
    own, so the corpus records the dispute rather than adjudicating it —
    and Robert Jones's Elizabethan 'Love is a bable' against D'Urfey's
    Leveridge-set printing a century later (0.38). Each is a variant pair
    the dedup rail (floor 0.60) is CORRECT to keep; deleting either half
    would erase a real printing. The within-file series is UNCHANGED at
    every cut across both loads.

    The within-file count is NOT zero and is not claimed to be. 31 pairs
    remain, in the files where the source class does not decide which printing
    to keep — two of the poet's own volumes (Rossetti's Poems against her
    Goblin Market; Blake's Songs against the Poems of William Blake), or two
    anthologies (three printings of the Battle Hymn of the Republic). Deleting
    on a tiebreak there would be attribution by convenience; they are open and
    counted in data/sources.tsv.

    A pin, not a floor: if a later round closes more of them this test is
    what has to be edited, and editing it is where the reason gets written
    down."""
    files, src = corpus()
    eng = [(r, c) for r, c in files if r.startswith("corpus/song/eng_")]
    recs = AC._item_signatures(eng)
    # REPINNED 2026-08-20 (Montgomery twin): 1049 -> 1048 files, items
    # UNCHANGED at 7,258 — a twin merge rehouses items, it does not
    # remove any.
    # REPINNED 2026-08-20 (HBV): 1,048 -> 1,297 eng files, 7,258 ->
    # 8,258 items.
    # 2026-09-08: 8258 -> 8247 eligible signatures after reviewed source
    # corrections: Whittier -1, Lovelace -2, Herrick -10, Blake +1 and
    # D'Urfey +1. This instrument's minimum-signature population is distinct
    # from 8661 raw TITLEs and 8545 nonempty weighted calibration works.
    # 2026-09-15: four apparatus-only entries no longer meet the signature rule.
    # REPINNED 2026-10-04: 1,297 -> 1,344 eng files (+47 Otterbein hymn
    # files) and 8,243 -> 8,302 items: +73 Otterbein hymns (8,316), then -3
    # after M-25(a) and -11 after the label and apparatus pass, items whose
    # remaining body no longer meets the rule once its apparatus is marked.
    check("1344 eng_* files and 8,302 items meet the signature rule",
          len({r for r, _ in eng}) == 1344 and len(recs) == 8302,
          (len({r for r, _ in eng}), len(recs)))
    series = {}
    for cut in (0.30, 0.50, 0.60, 0.80, 1.00):
        ps = AC.item_overlap_pairs(recs, cut, AC.ITEM_SHARED_MIN)
        within = sum(1 for _, _, s, b in ps if s[0] == b[0])
        series[cut] = (len(ps), within, len(ps) - within)
    # REPINNED 2026-08-20 (Montgomery twin): cross 8 -> 7 at the 0.30 cut
    # and 5 -> 4 at 0.50, within 45 -> 46 and 38 -> 39, TOTALS UNMOVED at
    # 53 / 43. Montgomery~Montgomery was a CROSS-FILE pair only because
    # the man was in two files; merging them makes the same 0.54 pair a
    # WITHIN-file one. Nothing was deleted and no text changed — the pair
    # is still there, still under the 0.60 floor, still correct to keep.
    # This is the merge showing up in the duplication census exactly where
    # it should, which is the check doing its job rather than drifting.
    check("NO cross-file item duplication survives at the audit's own 0.60 "
          "floor or above — below it sit exactly the 8 named cross-source "
          "variant printings (Pagan~Burns, Home~Hogg, Mackay~Russell, "
          "Fontaine~Beers x2, Jones~Durfey, Jones~Raleigh, and Durfey's "
          "_Pills_ reprinting the Earl of Dorset's song, which Oxford "
          "prints under Dorset). Montgomery~Montgomery left this list by "
          "MERGER, not by deletion — it is now within-file. THE ONE HBV "
          "ADDED is Jones~Raleigh: Robert Jones's Elizabethan song-book "
          "prints a lyric the Home Book of Verse credits to Walter "
          "Raleigh, which is the same contested-attribution shape as "
          "Jones~Durfey beside it and is correctly kept, not deduped",
          series[0.60][2] == 0 and series[0.80][2] == 0
          and series[1.00][2] == 0 and series[0.30][2] == 8
          and series[0.50][2] == 4, series)
    check("the within-file series is 68 / 54 / 31 / 24 / 5",
          [series[c][1] for c in (0.30, 0.50, 0.60, 0.80, 1.00)]
          == [68, 54, 31, 24, 5], series)
    # The total MOVED here, unlike the Montgomery sitting: HBV is new
    # material, so new within-file pairs are expected. What must NOT move
    # is the 0.60 floor and above, and it does not — 31 / 24 / 5 through
    # every load so far.
    check("the TOTAL series is 76 / 58 / 31 / 24 / 5, and everything at "
          "the 0.60 dedup floor and above is UNMOVED across three loads",
          [series[c][0] for c in (0.30, 0.50, 0.60, 0.80, 1.00)]
          == [76, 58, 31, 24, 5], series)
    shapes = {}
    for _rel, _i, _t, _n, shape, _h in AC.false_unit_items(eng):
        shapes[shape.split(" ")[0]] = shapes.get(shape.split(" ")[0], 0) + 1
    # REPINNED 2026-08-20: +2 RUN-ONs and +2 TITLE echoes, all in
    # PRE-EXISTING files (Jean Ingelow, Watts) — the mass load's own titles
    # supply new cross-references, the same mechanism as the 2026-08-19
    # Watts finds. Recorded, not repaired, per CORPUS_LOADING_PROTOCOL.md.
    # REPINNED 2026-08-20 (HBV): RUN-ON 5 -> 9, the rest unmoved.
    # REPINNED 2026-08-21: RUN-ON 9 -> 11, and this one is a READER fix rather
    # than a load. `_items` used to read `--- TITLE: X  [air: Y]` whole, so a
    # body line could never match a title carrying an air. The two new hits are
    # REAL and both are DUPLICATE STAGINGS, not run-ons: Hogg's `LOVE IS LIKE A
    # DIZZINESS` and Rodger's `BEHAVE YOURSEL' BEFORE FOLK` each appear twice
    # in their own file — same opening line, ~25 shared long lines — once with
    # the air and once without, and only the un-aired copy could ever be
    # matched against. The RUN-ON label is imprecise for them (the match falls
    # deep in the body, which is what that shape keys on) and the finding is
    # filed as `M-20` rather than silently relabelled here. Nothing was lost:
    # 19 -> 21 corpus-wide, gained 2, lost 0.
    # 2026-09-15: contents/title-page text retained as apparatus; prior 4/11/5.
    # REPINNED 2026-10-04: TITLE 4 -> 3. ~~M-25(a) annotated the one-line
    # `[VERSE]`~~ CORRECTED 2026-10-05: the label and apparatus pass
    # annotated the two-line `[VERSE 1]` that opened a Watts psalm item (its
    # two rows are the tune direction its title echoes and a subject
    # heading; its receipt classes the echoing line an
    # editorial note), so that echo is apparatus now. The stage runs agree:
    # this pin still held after M-25(a). RUN-ON unmoved at 10.
    check("No CONTENTS pages; 10 RUN-ONs and 3 TITLE echoes remain, all named",
          shapes == {"RUN-ON": 10, "TITLE": 3}, shapes)

    # MISSING.md M-20 — poems staged TWICE in their own file, and every
    # instrument reads both copies. What the entry owes is a RULING about
    # which printing wins, so what is pinned is the population's EXISTENCE
    # and the fact that its size is a coordinate of the fold, never a bare
    # count: two spellings of "same title, same opening line" disagree, and
    # a census whose number moves with its own normalisation is not a census
    # (doctrine 58). Red the day the duplicate stagings are ruled on and
    # deleted, which is the day this entry closes — the population empties
    # and both halves fail together.
    import unicodedata as _ud

    def _dupe_pairs(ascii_only):
        pairs = []
        for rel, cf in files:
            seen = set()
            for title, body in AC._items(cf):
                body = [l for l in body if l.strip()]
                title = (title or "").strip()
                if not title or not body:
                    continue
                fold = _ud.normalize("NFKC", (title + " | " + body[0]).lower())
                fold = "".join(c for c in fold
                               if (c.isalnum() or c == " ")
                               and (c.isascii() if ascii_only else True))
                fold = " ".join(fold.split())
                if not fold:
                    continue
                if fold in seen:
                    pairs.append((rel, fold[:40]))
                seen.add(fold)
        return pairs

    files, _ = corpus()
    _wide = _dupe_pairs(False)
    _ascii = _dupe_pairs(True)
    check("poems staged twice in their own file are still there, and the "
          "census size is a coordinate of the fold rather than a fact "
          "(MISSING.md M-20)",
          len(_wide) > 0 and len(_ascii) != len(_wide),
          f"{len(_wide)} same-file duplicate stagings under a script-wide "
          f"fold, {len(_ascii)} under an ASCII-only fold — the two folds "
          f"disagree, so the number is a reading and not a count")


def test_check_C_can_actually_fire():
    """Doctrine 94 again, aimed at check C. Every hash on this corpus matches,
    so the only evidence that C works is a file that has drifted — and there
    isn't one. Plant one: a `local:` row whose recorded md5 is a hex string
    that is not the file's."""
    tmp = tempfile.mkdtemp(prefix="audit_corpus_c_")
    p = os.path.join(tmp, "cym_drifted.txt")
    open(p, "w", encoding="utf-8").write(
        "# lang: cym\n# licence: n/a\n\nllawer o ddyddiau ffordd\n")
    cf = AC.CorpusFile(p)
    src = AC.Sources()
    sid = "local:" + AC.display_path(p)
    src.by_id[sid] = {"source_id": sid, "licence": "n/a", "note": ""}
    src.blobs[sid] = "staged; md5 %s" % ("0" * 32)
    fs = AC.check_hash([(AC.display_path(p), cf)], src)
    check("C reports md5 drift when the recorded value is not the file's",
          any(f.severity == AC.FAIL and "drift" in f.what for f in fs),
          [(f.severity, f.what) for f in fs])
    src.blobs[sid] = "staged; md5 %s" % cf.md5
    fs = AC.check_hash([(AC.display_path(p), cf)], src)
    check("C is silent when the recorded value IS the file's",
          not fs, [(f.severity, f.what) for f in fs])


def test_check_D_can_actually_fire():
    """A file declared `cym` whose bytes are mojibake reads at ~0% under the
    Welsh phonology. This is the case check D exists for, and it is the ONLY
    thing check D is entitled to claim — see the cross-language baseline
    below."""
    tmp = tempfile.mkdtemp(prefix="audit_corpus_d_")
    p = os.path.join(tmp, "cym_mojibake.txt")
    body = "Ð¿ÑÐ¸Ð²ÐµÑ ÐºÐ°Ðº Ð´ÐµÐ»Ð° ÑÑÐ¾ ÑÑÐ¾ " * 40
    open(p, "w", encoding="utf-8").write(
        "# lang: cym\n# licence: n/a\n\n"
        + "\n".join([body] * 4) + "\n")
    cf = AC.CorpusFile(p)
    fs = AC.check_language([(AC.display_path(p), cf)], AC.Sources())
    check("D reports a cym-declared file that does not read as Welsh",
          any(f.severity == AC.FAIL for f in fs),
          [(f.severity, f.measured) for f in fs])


def test_license_sidecar_is_preserved_without_becoming_verse():
    """The Hafez notice is a document about Persian verse, not Persian verse."""
    rel = "corpus/fas_hafez.LICENSE.txt"
    path = os.path.join(AC.ROOT, rel)
    cf = AC.CorpusFile(path)
    src = AC.Sources()
    files = [(rel, cf)]
    with open(path, "rb") as fh:
        raw = fh.read()
    check("the licence retains its complete bytes and readable notice",
          cf.raw == raw and cf.text.encode("utf-8") == raw
          and "MIT License" in cf.text)
    check("the licence remains in the audited file population",
          rel in {r for r, _ in AC.load()})
    check("the licence has no verse lines, items, stanzas or verse language",
          not cf.verse_lines and not cf.verse_text and not cf.titles
          and not AC._items(cf) and not AC.one_line_verse_blocks(cf)
          and AC.declared_language(cf, rel) == (None, "license-sidecar"))
    check("D/F/G do not interpret the notice as Persian verse",
          not AC.check_language(files, src)
          and not AC.check_channel(files, src)
          and not AC.check_orthography(files, src))
    check("B does not require a verse-extraction header on the licence",
          not AC.check_header(files, src))
    check("A explicitly reports the retained document and its source route",
          any("licence sidecar retained" in f.what
              for f in AC.check_row(files, src))
          and src.route(cf, rel)[0] != AC.ROUTE_NONE)
    check("C still verifies the notice against the corpus snapshot",
          not AC.check_hash(files, src))


def test_license_suffix_does_not_hide_ordinary_text():
    """Only the exact sidecar suffix declares a document; words do not."""
    # The verse line is a drawn English sung line (plain ASCII, so no letter
    # of the Persian script). DRAWN 2026-12-10 (typed words, round 3):
    # ~~"This English text is not Persian verse."~~.
    line = _drawn(1, "license_suffix")[0]
    with tempfile.TemporaryDirectory(prefix="audit_license_suffix_") as tmp:
        for name in ("fas_license_song.txt", "fas_song.LICENSE.txt.poem.txt"):
            p = os.path.join(tmp, name)
            with open(p, "w", encoding="utf-8") as fh:
                fh.write("MIT License\n%s\n" % line)
            cf = AC.CorpusFile(p)
            fs = AC.check_language([(AC.display_path(p), cf)], AC.Sources())
            check("%s still receives the Persian language check" % name,
                  not cf.is_license and bool(cf.verse_lines)
                  and AC.declared_language(cf, name) == ("fas", "filename-prefix")
                  and any(f.severity == AC.FAIL for f in fs))


def test_license_sidecar_still_owes_sources_and_byte_integrity():
    """Document classification cannot excuse absent provenance or changed bytes."""
    with tempfile.TemporaryDirectory(prefix="audit_license_integrity_") as tmp:
        p = os.path.join(tmp, "fas_fixture.LICENSE.txt")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("# source: missing/edition\n# lang: fas\n"
                     "--- TITLE: quoted example\n[VERSE 1]\nEnglish notice.\n")
        src = AC.Sources(os.path.join(tmp, "absent.tsv"))
        files, fs = AC.audit(tmp, checks=["A"], src=src)
        rel, cf = files[0]
        check("the audit loads an undeclared licence and fails its source route",
              len(files) == 1 and any(f.severity == AC.FAIL
                                     and "no data/sources.tsv row" in f.what
                                     for f in fs))
        check("source declarations inside a licence still need to resolve",
              cf.source_declarations() == ["missing/edition"]
              and any(f.severity == AC.FAIL
                      and "header declares a source" in f.what for f in fs))
        check("quoted title/stanza markers and language headers do not create verse",
              not AC._items(cf) and not AC.one_line_verse_blocks(cf)
              and not cf.verse_lines and AC.declared_language(cf, rel)[0] is None)
        snapshot = {rel: (cf.md5, len(cf.raw), "licence fixture")}
        check("the recorded licence bytes pass C", not AC.check_hash(files, src, snapshot))
        with open(p, "a", encoding="utf-8") as fh:
            fh.write("Changed permission notice.\n")
        fs = AC.check_hash([(rel, AC.CorpusFile(p))], src, snapshot)
        check("C fails changed licence bytes against the same snapshot",
              any(f.severity == AC.FAIL and "md5 drift" in f.what for f in fs))


def test_cross_language_baseline_is_what_makes_check_D_weak():
    """The number the module docstring rests on. English reads at 95.8% under
    Welsh, so a high readability rate is NOT evidence that a label is right.
    Pinned so nobody quotes check D as a language test."""
    b = AC.cross_language_baseline()
    r = b["rates"]
    check("English reads >90%% as Welsh under cym.syllabify",
          r["cym"] > 0.90, r)
    check("English reads >95%% as Finnish under fin.syllabify",
          r["fin"] > 0.95, r)
    check("the pinned CROSS_LANGUAGE_BASELINE still reproduces",
          all(abs(AC.CROSS_LANGUAGE_BASELINE[k] - v) < 0.02
              for k, v in r.items()),
          (AC.CROSS_LANGUAGE_BASELINE, r))


# ---------------------------------------------------------------------------
# 4b. Check H — the staging discriminator, and the two findings it invented
#
# `MISSING.md` M-25(a) says what is owed first and why: "a one-line `[VERSE]`
# block whose line matches none of the sung-text shapes is a candidate, and
# the corpus audit can raise it without anyone adjudicating a poem". This is
# that check, and the pins below are in three groups.
#
# THE FALSE-POSITIVE PINS ARE FIRST, because this check manufactured a finding
# on each of its first two runs and both were the same defect one script
# apart: an ORTHOGRAPHIC rule silently picking a script (doctrine 45). Neither
# was visible by reading the rule; both were found by running it over the
# corpus. This file's own convention is that a removed false positive is
# pinned, "because a fix that is not tested is a fix that comes back".
# ---------------------------------------------------------------------------


def test_check_H_does_not_charge_a_caseless_script():
    """RUN 1's manufactured finding. `ltc_siku_kr4j0074.txt`'s
    `欲寄逺憑誰是。` is a sung line of a 詞 — one whitespace token, and no
    character in it is lowercase because CHINESE HAS NO CASE. The ALL-CAPS
    rule charged it, 9 blocks over two files. "No lowercase letter" says
    nothing about a line until the script has case at all."""
    for t in ("欲寄逺憑誰是。", "心有靈犀一㸃通。", "一曲哀絃謾託。"):
        check("a case-less line is not an ALL-CAPS label: %r" % t,
              AC.apparatus_shape(t) is None, AC.apparatus_shape(t))


def test_check_H_does_not_charge_a_cased_non_latin_script():
    """RUN 2's manufactured finding, and it is the sharper one.
    `eng_british_lord_byron.txt`'s `Ζωή μου, σᾶς ἀγαπῶ.` is *Maid of Athens*'s
    Greek refrain — the most sung line in the poem — charged because the
    lowercase test was the LATIN-1 class `[a-zà-öø-ÿ]` and Greek `ωή` is not
    in it. A hand-written character class is a claim about which alphabets
    exist; `str.islower()` is the same question asked of Unicode."""
    check("Byron's Greek refrain is not an ALL-CAPS label",
          AC.apparatus_shape("Ζωή μου, σᾶς ἀγαπῶ.") is None,
          AC.apparatus_shape("Ζωή μου, σᾶς ἀγαπῶ."))
    check("a Greek line in actual capitals still IS one",
          AC.apparatus_shape("ΖΩΗ ΜΟΥ.") == "allcaps-label",
          AC.apparatus_shape("ΖΩΗ ΜΟΥ."))
    check("and the Latin case still reads, so the fix did not delete the rule",
          AC.apparatus_shape("B. TAYLOR.") == "allcaps-label",
          AC.apparatus_shape("B. TAYLOR."))


def test_check_H_shapes_are_the_declared_four():
    """The table is the rule (doctrine 58). A shape that is not in it leaves
    the line in the RESIDUE, which is a count and not a pass."""
    # A drawn sung line of three words or more with a lower-case letter is
    # the residue's row; it is named in the check by description, since a
    # check's name never carries drawn text. DRAWN 2026-12-10 (typed words,
    # round 3): ~~"Come gie 's a sang, Montgomery cried,"~~.
    sung = _drawn(1, "check_h_shapes")[0]
    for line, want in (("I.", "numeral"),
                       ("XLIV.—XLVI.  DA.", "allcaps-label"),
                       ("II-1", "numeral"),
                       ("1845.", "numeral"),
                       ("* * * * *", "ornament"),
                       ("Recitativo", "heading-word"),
                       (sung, None),
                       ("The nativity of Christ, Luke 1. 30 &c.", None)):
        got = AC.apparatus_shape(line)
        check("%s -> %s" % ("a drawn sung line" if line is sung else
                            repr(line), want), got == want,
              "%s (%r)" % (got, line))


def test_check_H_fires_on_a_planted_apparatus_block_and_not_on_a_stanza():
    """Doctrine 94 aimed at check H. The planted file carries BOTH: a one-line
    `[VERSE]` block whose line is a byline, and a one-line `[VERSE]` block
    whose line is real sung text. A rule that charges both is too generous and
    a rule that charges neither is silent, so the pin is the DIFFERENCE."""
    # A two-line stanza and a one-line one of drawn sung lines (three words
    # or more, a lower-case letter in each). DRAWN 2026-12-10 (typed words,
    # round 3): ~~"And so we sang the whole night long," / "and never once
    # did tire," / "O give me back my heart again."~~.
    two_a, two_b, one = _drawn(3, "check_h_planted")
    tmp = tempfile.mkdtemp(prefix="audit_corpus_h_")
    p = os.path.join(tmp, "eng_planted_staging.txt")
    open(p, "w", encoding="utf-8").write(
        "# lang: eng\n# licence: n/a\n\n"
        "--- TITLE: A PLANTED SONG\n"
        "[VERSE 1]\nB. TAYLOR.\n\n"
        "[VERSE 2]\n%s\n"
        "%s\n\n"
        "[VERSE 3]\n%s\n" % (two_a, two_b, one))
    cf = AC.CorpusFile(p)
    blocks = AC.one_line_verse_blocks(cf)
    check("the walk finds exactly the two one-line blocks",
          [b[1] for b in blocks]
          == ["B. TAYLOR.", one], blocks)
    fs = AC.check_staging([(AC.display_path(p), cf)], AC.Sources())
    check("check H returns exactly one finding for the file", len(fs) == 1,
          [(f.severity, f.what) for f in fs])
    check("it is a WARN, because a declared shape matched",
          fs and fs[0].severity == AC.WARN, fs and fs[0].severity)
    check("it charges the byline and NOT the sung line",
          fs and "matched 1" in fs[0].measured and "residue 1" in
          fs[0].measured, fs and fs[0].measured)
    check("the residue is named as UNADJUDICATED, never as clean",
          fs and "UNADJUDICATED" in fs[0].measured, fs and fs[0].measured)


def test_check_H_reports_a_residue_only_file_rather_than_passing_it():
    """Doctrine 20 — a population nobody has looked at must not render as a
    population that passed. `san_jayadeva_gitagovinda.txt` is the real case:
    28 one-line `[VERSE]` blocks, every one a long Sanskrit verse line, no
    declared shape among them. Zero findings there would be a false clean."""
    # DRAWN 2026-12-10 (typed words, round 3): ~~"O give me back my heart
    # again."~~ — one drawn sung line, three words or more, lower case in it.
    one = _drawn(1, "check_h_residue")[0]
    tmp = tempfile.mkdtemp(prefix="audit_corpus_h2_")
    p = os.path.join(tmp, "eng_residue_only.txt")
    open(p, "w", encoding="utf-8").write(
        "# lang: eng\n# licence: n/a\n\n"
        "--- TITLE: RESIDUE ONLY\n"
        "[VERSE 1]\n%s\n" % one)
    cf = AC.CorpusFile(p)
    fs = AC.check_staging([(AC.display_path(p), cf)], AC.Sources())
    check("a residue-only file is REPORTED, not silent", len(fs) == 1,
          [(f.severity, f.what) for f in fs])
    check("and it is a NOTE, not a WARN — nothing was charged",
          fs and fs[0].severity == AC.NOTE, fs and fs[0].severity)
    check("the doctrine cited is 20", fs and fs[0].doctrine == "20",
          fs and fs[0].doctrine)


def test_check_H_is_wired_into_the_audit():
    """A helper that computes the right population and reports it to NOBODY is
    this module's own recurring defect — its `unwalked()` section records
    stubbing the emission and leaving all five checks green. So the pin is on
    the AUDIT, not on `check_staging` in isolation: H must be in `CHECKS`, and
    a run of `audit()` must carry findings that came from it."""
    check("H is registered in CHECKS", "H" in AC.CHECKS, sorted(AC.CHECKS))
    tmp = tempfile.mkdtemp(prefix="audit_corpus_h3_")
    p = os.path.join(tmp, "eng_wired.txt")
    open(p, "w", encoding="utf-8").write(
        "# lang: eng\n# licence: n/a\n\n"
        "--- TITLE: WIRED\n[VERSE 1]\nB. TAYLOR.\n")
    _files, fs = AC.audit(root=tmp, checks=["H"])
    check("audit(checks=['H']) reaches the check and it fires",
          any(f.check == "H" and f.severity == AC.WARN for f in fs),
          [(f.check, f.severity, f.what) for f in fs])
    _files, allfs = AC.audit(root=tmp)
    check("and a full audit() carries the same finding",
          any(f.check == "H" for f in allfs),
          sorted(set(f.check for f in allfs)))


def test_check_H_on_the_real_corpus():
    """The corpus-wide figure, pinned with the rule that produced it.

    `MISSING.md` M-25(a) records 940 across 67 files. That was THIS QUESTION
    asked by a session script whose shape rules were never written down — no
    `D`/`M` in the roman class, no comma in the arabic one, a strict character
    class that dropped every dash-joined range, and no ornament class at all.
    Doctrine 58 exactly, and the repair is that the number is now whatever the
    committed table produces.

    2,564 AND NOT 2,551, AND THE 13 ARE THE FLUSH. The scratch script that
    raised M-25(a) evaluated a block only when the NEXT apparatus line arrived,
    so a file whose last block is a one-line `[VERSE]` block was never asked
    about it — 13 files, silently. `one_line_verse_blocks` flushes at end of
    file and says so in its own docstring, which is the whole reason the rule
    belongs in a module rather than in a session's scratch.

    REPINNED 2026-08-21, SAME SITTING: one ~~2,564~~ **2,550**, matched
    ~~1,059~~ **1,045**, `allcaps-label` ~~526~~ **512**. Exactly 14 out of
    the MATCHED half and none out of the residue, which is the signature of a
    REPAIR rather than a rule change — the 14 pìobaireachd movement headings
    (`URLAR`/`SIUBHAL`/`CRUNLUATH`, three `eng_celtic_msm_*` files) are marks
    now. That subset was repaired and the other 1,045 were not, for the reason
    `M-25(a)` gives: the printing itself sets a movement heading as a heading,
    so nothing had to be adjudicated. A poem title, a byline and a speaker
    attribution each need a reading, and they are still counted here."""
    files = AC.load()
    song = [(rel, cf) for rel, cf in files if "/song/" in rel]
    one = matched = 0
    shapes = {}
    for _rel, cf in song:
        for _m, line in AC.one_line_verse_blocks(cf):
            one += 1
            k = AC.apparatus_shape(line)
            if k:
                matched += 1
                shapes[k] = shapes.get(k, 0) + 1
    # 2026-09-08: actual before/after census attributes -92 one-line blocks
    # to preserved editorial matter (Herrick -63, Lovelace -9, Read -7,
    # Hemans -5, Byron -5, Emmett -2, D'Urfey -1). Only Read's numeral and
    # allcaps title-page rows were in the matched half (-2); residue -90.
    # 2026-09-15: 82 one-line VERSE blocks relabelled as apparatus: eight
    # bylines, ten section numbers, 64 separators. Prior one/matched 2458/1043.
    # REPINNED 2026-10-04, M-25(a) APPLIED: one ~~2,376~~ **742**, matched
    # ~~961~~ **309**, residue ~~1,415~~ **433**; shapes allcaps-label ~~503~~
    # **103**, numeral ~~434~~ **198**, heading-word ~~16~~ **0**, ornament 8.
    # Two steps. M-25(a) annotated 1,642 English blocks on a NOT-SUNG reading
    # by two blind readers (2,376 -> 734 = 247 English blocks kept as sung +
    # 487 non-English, never read; matched 309, all of them non-English).
    # The label and apparatus pass then ADDED 8 (734 -> 742, all residue):
    # annotating the other lines of a block left one line standing. ~~On their
    # face at least five of the eight are apparatus too (a `Robert Burns.`
    # signature, ...)~~ CORRECTED 2026-10-05: seven are candidate apparatus
    # (a Watts argument line, five Lovelace lines, one Hemans line); the
    # eighth, `Robert Burns.`, is sung -- it rhymes with `concerns` in a
    # mock-legal subscription. No two-reader verdict has been given on any
    # of them. The seven are the pass's own residue, recorded in MISSING.md
    # M-25 for the next batch's reading, not adjudicated here.
    # REPINNED 2026-10-15, M-25 residue (#564): one ~~742~~ **741**, residue
    # ~~433~~ **432**; matched 309 and the shape split unchanged. Marking 33
    # editorial rows and 14 section marks as apparatus in 13 Lovelace,
    # Browning and Herrick items removed one residue block.
    check("741 one-line `[VERSE]` blocks under corpus/song/", one == 741,
          one)
    check("309 of them carry a declared apparatus shape", matched == 309,
          matched)
    check("the shape split reproduces",
          shapes == {"allcaps-label": 103, "numeral": 198, "ornament": 8},
          shapes)
    check("the residue is 432 and is NOT claimed to be clean",
          one - matched == 432, one - matched)
    fs = AC.check_staging(files, AC.Sources())
    warn = sum(1 for f in fs if f.severity == AC.WARN)
    note = sum(1 for f in fs if f.severity == AC.NOTE)
    # Previous warning/note split 104/48; now measured 65/54.
    # REPINNED 2026-10-04: 65/54 -> 8/38 (M-25(a) took it to 8/35; the label
    # pass's eight new residue blocks put three more files in the NOTE half).
    # 2026-10-08: three Library files add real one-line stanzas; 8/38 -> 8/41.
    # Printed chorus/speaker labels and ornaments are explicit apparatus.
    # Next ten Library imports add five actual one-line stanza notes: 41 -> 46.
    # Third ten add eight residue-only files: 46 -> 54; warnings unchanged.
    check("8 files carry raw apparatus-shaped blocks, 54 carry residue only",
          (warn, note) == (8, 54), (warn, note))


# ---------------------------------------------------------------------------
# 4c. Check I — the printed indent as an independent witness
# ---------------------------------------------------------------------------


def test_check_I_reads_the_indent_and_charges_nothing():
    """`MISSING.md` M-28. The compositor's indent predicts a shared spelled
    rime at 6.19x corpus-wide against a within-block permutation null, and
    every reader stripped it before anything saw it. Check I is what READS it
    — a coordinate that is declared and never read is the defect this
    repository keeps rediscovering.

    IT CHARGES NOTHING, and that is the binding property. An indent can mark
    the rhyme GROUP or the rhyme BEARER, and those are opposite conventions in
    the same typography: `eng_pah_francis_lieber.txt` prints ABCB stanzas
    indenting ONLY the rhyming fourth line, so its same-depth pairs are by
    construction the ones that do not rhyme. Any threshold would charge a
    printing convention as a defect."""
    files = AC.load()
    fs = AC.check_indent(files, AC.Sources())
    check("check I emits findings", bool(fs), len(fs))
    check("EVERY one is a NOTE — nothing is charged",
          all(f.severity == AC.NOTE for f in fs),
          sorted({f.severity for f in fs}))
    check("and every one cites doctrine 14, the independence argument",
          all(f.doctrine == "14" for f in fs),
          sorted({f.doctrine for f in fs}))
    summary = [f for f in fs if f.path.startswith("corpus/song/ (")]
    check("exactly one corpus-wide summary carries the three counts",
          len(summary) == 1 and "AGREES" in summary[0].measured
          and "OPPOSITE" in summary[0].measured
          and "inside the null" in summary[0].measured,
          [f.path for f in summary])
    # REPINNED 2026-10-04: AGREES 517 -> 516, the population 545 -> 544. No
    # file changed class: `eng_oxford_henry_constable.txt` LEFT. ~~because
    # its only second indent depth was its indented sonnet numerals~~
    # CORRECTED 2026-10-05: it still has a second depth (a sonnet's indented
    # closing couplet); once the label and apparatus pass marked its indented
    # numerals (`IX`, `LXII`) as apparatus, its different-depth pairs fell
    # from 52 below `_INDENT_MIN_PAIRS` (40), so check I has no witness for it.
    # 2026-10-08: seven Library files enter AGREES, 516 -> 523; existing
    # classes and the six calibrated research populations remain unchanged.
    # Next ten add one agreeing file: 523 -> 524; other categories unchanged.
    check("524 agree / 6 opposite / 22 inside the null",
          summary and "AGREES 524 | runs OPPOSITE 6 | inside the null 22"
          in summary[0].measured, summary and summary[0].measured[:70])
    check("the per-file notes are the two SMALL populations only, 28 of them",
          len(fs) - 1 == 28, len(fs) - 1)
    lieber = [f for f in fs if "francis_lieber" in f.path]
    check("`eng_pah_francis_lieber.txt` is named as running OPPOSITE — the "
          "file that refutes any threshold",
          len(lieber) == 1 and "OPPOSITE" in lieber[0].what, lieber)
    check("H and I are both registered", {"H", "I"} <= set(AC.CHECKS),
          sorted(AC.CHECKS))


# ---------------------------------------------------------------------------
# 5. __main__
# ---------------------------------------------------------------------------


def test_encoding_guard_k():
    """K (F-4): a Latin-1 orthography claim over flattened bytes FAILS,
    and the healthy staged Barnes is silent.

    The recurrence this guards: a re-stage from the ASCII transcription
    (which invents a letter — `Greaeve` for `Greäve`) under a header
    still claiming the Latin-1 transcription would have passed every
    check before this one existed, because flattening `ä` to `ae` RAISES
    the English vowel count. Both sides are planted so the check cannot
    pass by firing on everything or on nothing.
    """
    # A drawn ASCII sung line holding an `a`: the kept transcription gives
    # its first `a` the diaeresis, and the flattened one spells that letter
    # `ae`, as the ASCII sibling does. The plain file gets a second drawn
    # ASCII line. DRAWN 2026-12-10 (typed words, round 3): ~~"The greaeve
    # wer wide, my Jeaene"~~, ~~"The greäve wer wide, my Jeäne"~~ and ~~"A
    # plain ascii verse line"~~.
    sung = _drawn(1, "encoding_guard/claimed", lambda l: "a" in l)[0]
    kept_line = sung.replace("a", "\u00e4", 1)
    flat_line = kept_line.replace("\u00e4", "ae")
    plain_line = _drawn(1, "encoding_guard/plain")[0]
    check("PREMISE: the flattened line is ASCII and the kept line carries "
          "one non-ASCII letter",
          flat_line.isascii() and plain_line.isascii()
          and sum(not c.isascii() for c in kept_line) == 1,
          (flat_line, kept_line, plain_line))
    with tempfile.TemporaryDirectory() as td:
        flat = os.path.join(td, "eng_planted_flat.txt")
        with open(flat, "w", encoding="utf-8") as fh:
            fh.write("# orthography: DORSET. This is the LATIN-1 "
                     "transcription and it is the one to use.\n"
                     "--- TITLE: PLANTED\n"
                     "%s\n" % flat_line)
        kept = os.path.join(td, "eng_planted_kept.txt")
        with open(kept, "w", encoding="utf-8") as fh:
            fh.write("# orthography: DORSET. This is the LATIN-1 "
                     "transcription and it is the one to use.\n"
                     "--- TITLE: PLANTED\n"
                     "%s\n" % kept_line)
        plain = os.path.join(td, "eng_planted_plain.txt")
        with open(plain, "w", encoding="utf-8") as fh:
            fh.write("# file 22515-8.txt (ISO-8859-1)\n"
                     "--- TITLE: PLANTED\n"
                     "%s\n" % plain_line)
        fs = [(os.path.basename(p), AC.CorpusFile(p))
              for p in (flat, kept, plain)]
        got = AC.check_encoding(fs, None)
    check("the FLATTENED file under a Latin-1 orthography claim FAILS — "
          "the letter the declaration exists to keep is gone",
          len(got) == 1 and got[0].severity == AC.FAIL
          and got[0].path == "eng_planted_flat.txt",
          str([(f.path, f.severity) for f in got]))
    check("...and the file that KEEPS the letter is silent, and a file "
          "that merely records an ISO-8859-1 SOURCE makes no claim and "
          "is out of scope (260 MSM files name one and many are honestly "
          "pure ASCII)",
          all(f.path == "eng_planted_flat.txt" for f in got))
    real = os.path.join(AC.CORPUS_DIR, "song", "eng_hall_william_barnes.txt")
    if os.path.exists(real):
        got = AC.check_encoding(
            [("eng_hall_william_barnes.txt", AC.CorpusFile(real))], None)
        check("the REAL staged Barnes is healthy — its declaration is "
              "populated (3,058 staged lines carry the letter) and K "
              "emits nothing, so the corpus shape does not move",
              got == [])


def test_bracket_guard_l():
    """L (M-47/M-27): a bracket in a sung line is read by a declaration or
    NAMED. Both halves planted, both directions: an undeclared
    token-yielding span NOTEs, an undeclared unclosed `[` block NOTEs, a
    numeric span is measured harmless and silent, the REAL declared Byron
    is silent — and the MUTATION is run, not described: Byron's row pulled
    from the anchor table makes the same file NOTE, so the gate is the
    DECLARATION and not the file list.
    """
    import lyric_harness as LH_
    # The sung lines are drawn plain lines (no bracket, digit or dash of
    # their own): one ending on a comma carries the footnote anchor `[a]`,
    # one follows the wrapped note, and one carries the printed number `[10]`.
    # DRAWN 2026-12-10 (typed words, round 3): ~~"It has not been your lot to
    # see,[a]"~~, ~~"A real sung line"~~, ~~"A plain line with a printed
    # number [10]"~~.
    anchored = _drawn(1, "bracket_guard/anchored",
                      lambda l: l.endswith(","))[0]
    after_note, numbered = _drawn(2, "bracket_guard")
    with tempfile.TemporaryDirectory() as td:
        def plant(name, body):
            p = os.path.join(td, name)
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(body)
            return p
        leak = plant("eng_planted_leak.txt",
                     "--- TITLE: PLANTED\n[VERSE 1]\n"
                     "%s[a]\n" % anchored)
        wrap = plant("eng_planted_wrap.txt",
                     "--- TITLE: PLANTED\n"
                     "[Published by an editor, and the note\n"
                     "runs on to 1818.]\n[VERSE 1]\n%s\n" % after_note)
        clean = plant("eng_planted_clean.txt",
                      "--- TITLE: PLANTED\n[VERSE 1]\n"
                      "%s [10]\n" % numbered)
        fs = [("corpus/song/eng_planted_leak.txt", AC.CorpusFile(leak)),
              ("corpus/song/eng_planted_wrap.txt", AC.CorpusFile(wrap)),
              ("corpus/song/eng_planted_clean.txt", AC.CorpusFile(clean))]
        got = AC.check_bracket_declarations(fs, None)
        with LH_.reader_scheme_scope("v1"):
            got_v1 = AC.check_bracket_declarations(fs, None)
    by = {}
    for f in got:
        by.setdefault(f.path, []).append(f)
    check("an undeclared token-yielding span NOTEs the file — the shape "
          "that put footnote letters into Byron's end words",
          len(by.get("corpus/song/eng_planted_leak.txt", [])) == 1
          and all(f.severity == AC.NOTE for f in got),
          str([(f.path, f.severity) for f in got]))
    # REPOINTED 2026-08-28: M-152's close added question 3 (the orphan-`]`
    # sweep) to check L, and on THIS fixture both questions fire — the
    # unclosed opener is named, and the note's continuation line, which
    # closes the note, is a KEPT sung line ending on an orphan `]`, which is
    # the very leak the fixture plants, now seen from both ends. The old
    # `== 1` pinned the count and was never told; the repin asserts each
    # note by SUBJECT so a question can join without a silent re-pin.
    _wrap = by.get("corpus/song/eng_planted_wrap.txt", [])
    check("an unclosed `[` block in a file with no wrapped-note "
          "declaration NOTEs — the continuation may be leaking as verse",
          any("unclosed" in f.what for f in _wrap),
          str([f.what[:60] for f in _wrap]))
    check("...and since M-152 the SAME leak is named from its other end — "
          "the kept continuation line ends on an orphan `]`",
          any("orphan" in f.what for f in _wrap) and len(_wrap) == 2,
          str([f.what[:60] for f in _wrap]))
    # REPOINTED 2026-10-13 (the reader batch): under reader scheme v2 a
    # numeral is a token, so the bracketed number is the line's end word
    # (refused unless a reading is declared) and the span is no longer
    # harmless; the v1 cut, letters only, still reads no word in it.
    check("a numeric span NOTEs under reader scheme v2 — `[10]` is a numeral "
          "token there, and it would be the line's end word",
          "corpus/song/eng_planted_clean.txt" in by)
    check("...and under v1 it earns NOTHING — a letters-only tokeniser reads "
          "no word in `[10]`",
          "corpus/song/eng_planted_clean.txt" not in {f.path for f in got_v1})
    real = os.path.join(AC.CORPUS_DIR, "song", "eng_british_lord_byron.txt")
    if os.path.exists(real):
        rel = "corpus/song/eng_british_lord_byron.txt"
        cf = AC.CorpusFile(real)
        got = AC.check_bracket_declarations([(rel, cf)], None)
        check("the REAL Byron is silent — every span it prints is resolved "
              "by its declared class and its wrapped blocks are followed",
              got == [], str([(f.path, f.what) for f in got])[:120])
        _old = LH_.BRACKET_ANCHOR_FILES
        try:
            LH_.BRACKET_ANCHOR_FILES = _old - {
                "eng_british_lord_byron.txt"}
            got = AC.check_bracket_declarations([(rel, cf)], None)
            check("MUTATION: Byron's row pulled from BRACKET_ANCHOR_FILES "
                  "-> the same file NOTEs its spans, so the gate reads the "
                  "declaration and cannot be satisfied by silence",
                  any("span" in f.what for f in got) and len(got) >= 1,
                  str([(f.path, f.severity) for f in got])[:120])
        finally:
            LH_.BRACKET_ANCHOR_FILES = _old


def test_drawn_lines_come_from_the_whole_collection():
    """Lines tests draw (quality/corpus_lines.py) span the collection, not a few files."""
    # THE OWNER'S RULE, 1 Dec 2026: no typed writing in tests; a test draws
    # its sung lines by seed from the real collection. This holds the draw to
    # being as wide as the collection, at fixed seeds 0 to 299, so the check
    # does not move with the run's own seed.
    import collections
    from quality import corpus_lines as CL
    col = CL.collection()
    names = sorted(n for n in os.listdir(CL.SONG_DIR)
                   if n.startswith("eng_") and n.endswith(".txt"))
    check("the pool is every English file that has a sung line",
          [n for n, _ in col] == [n for n in names if CL.sung_lines(
              open(os.path.join(CL.SONG_DIR, n), encoding="utf-8").read())],
          f"{len(col)} of {len(names)} files")
    seeds, per = range(300), 10
    hits = collections.Counter()
    for s in seeds:
        drawn = CL.draw(per, "fairness", seed_value=s)
        check_distinct = len({d["file"] for d in drawn}) == per
        if not check_distinct:
            check(f"seed {s}: {per} lines come from {per} different files",
                  False, str(drawn))
        for d in drawn:
            hits[d["file"]] += 1
            if d["line"] not in dict(col)[d["file"]]:
                check(f"seed {s}: a drawn line is a sung line of its file",
                      False, str(d))
    # A file is drawn first, uniformly over files, so a file's expected
    # count is 3,000 / 1,344, about 2.2. Twelve or more for one file has a
    # chance near 1 in 1,000 across all files (Poisson), so a higher count
    # means the draw has narrowed.
    expected = len(seeds) * per / len(col)
    top_name, top_hits = hits.most_common(1)[0]
    check("no file is drawn more than 12 times in 3,000 draws",
          top_hits <= 12,
          f"{top_name} {top_hits} times; expected {expected:.1f} each")
    biggest = max(col, key=lambda c: len(c[1]))[0]
    check("the file with the most lines is drawn no more often than any "
          "other (a per-line draw would give it about 195 of 3,000)",
          hits[biggest] <= 12, f"{biggest} drawn {hits[biggest]} times")
    plain = CL.draw(200, "plain", where=CL.filter_from(plain=True), seed_value=5)
    check("a plain draw holds no dash or double quote, the marks the two "
          "token numberings read differently",
          all("-" not in d["line"] and '"' not in d["line"] for d in plain),
          str([d["line"] for d in plain if "-" in d["line"] or '"' in d["line"]][:3]))
    # A keyed line ends on a word the pair draws use (each such word has an
    # end key), and the filter takes lines out: at least one line of the
    # first 2,000 in the collection ends on a word with none.
    keyed = CL.draw(200, "keyed", where=CL.filter_from(keyed=True),
                    seed_value=5)
    ends = CL._end_words()
    check("a keyed draw's lines each end on a word its file's pair draws use",
          all(d["last_word"] in ends.get(d["file"], ()) for d in keyed),
          str([d["line"] for d in keyed
               if d["last_word"] not in ends.get(d["file"], ())][:3]))
    first = [l for _, kept in col for l in kept][:2000]
    check("the keyed filter leaves some lines out",
          not all(CL.filter_from(keyed=True)(l) for l in first))
    sample = CL.draw(50, "last-word", seed_value=5)
    check("each drawn line names its last word and that word's first reading",
          all(d["last_word"] == (CL.words_of(d["line"]) or [""])[-1]
              and d["last_phones"] == " ".join(
                  CL.cmudict().get(d["last_word"], ()))
              for d in sample), str(sample[:2]))
    check("the same seed and tag draw the same lines",
          CL.lines(5, "same", seed_value=7) == CL.lines(5, "same", seed_value=7))
    check("another tag draws other lines",
          CL.lines(5, "one", seed_value=7) != CL.lines(5, "two", seed_value=7))
    # A filter whose lines sit in fewer files than the floor: the lines of
    # one file only, by its own words, is refused rather than drawn.
    only = set(col[0][1])
    narrow = CL.pool(lambda l: l in only)
    try:
        CL.draw(3, "narrow", where=lambda l: l in only)
        refused = False
    except CL.PoolTooSmall:
        refused = True
    check(f"a pool spanning fewer than {CL.MIN_FILES} files is refused",
          refused or len(narrow) >= CL.MIN_FILES,
          f"the pool spans {len(narrow)} files")
    check("the floor is real: that pool spans fewer files than it",
          len(narrow) < CL.MIN_FILES, f"{len(narrow)} files")


def test_drawn_pairs_share_their_ending():
    """Drawn pairs end alike by the dictionary, come from two files, and spread."""
    # The pairs tests draw (quality/corpus_lines.py draw_pairs) are judged
    # here on the dictionary's phones directly, not through `end_key`, so a
    # change to that key is caught: under "assonance" every vowel from the
    # last stressed one on must match, not the stressed vowel alone (a
    # two-syllable word and a one-syllable word can share the stressed AE
    # and still differ after it; the judge rightly refuses them).
    import collections
    from quality import corpus_lines as CL
    files_of = collections.defaultdict(set)
    for name, kept in CL.collection():
        for line in kept:
            files_of[line].add(name)

    def tail(word, vowels_only):
        phones = CL.cmudict()[word]
        vowels = [i for i, p in enumerate(phones) if p[-1].isdigit()]
        at = ([i for i in vowels if p_stress(phones[i])]
              or [i for i in vowels if phones[i][-1] == "2"] or vowels)[-1]
        if not vowels_only:
            return [p.rstrip("012") for p in phones[at:]]
        # A vowel followed by R is its own vowel (EH+R is not EH).
        return [p.rstrip("012") + ("R" if i + 1 < len(phones)
                                    and phones[i + 1] == "R" else "")
                for i, p in enumerate(phones) if i >= at and p[-1].isdigit()]

    def before_stress(word):
        phones = CL.cmudict()[word]
        vowels = [i for i, p in enumerate(phones) if p[-1].isdigit()]
        at = ([i for i in vowels if p_stress(phones[i])]
              or [i for i in vowels if phones[i][-1] == "2"] or vowels)[-1]
        prev = phones[at - 1] if at > 0 else ""
        return "" if prev[-1:].isdigit() else prev

    def p_stress(p):
        # The last primary-stressed vowel; `tail` falls back to the last
        # secondary one, then to the last vowel.
        return p[-1] == "1"

    for relation in ("rhyme", "assonance"):
        bad, first_files, pairs = [], collections.Counter(), 0
        for s in range(100):
            for a, b in CL.draw_pairs(5, "pair-check", relation, seed_value=s):
                pairs += 1
                wa, wb = CL.words_of(a)[-1], CL.words_of(b)[-1]
                ok = (CL.readable(a) and CL.readable(b) and wa != wb
                      and tail(wa, relation == "assonance")
                      == tail(wb, relation == "assonance")
                      and (relation != "rhyme"
                           or before_stress(wa) != before_stress(wb))
                      and not any(c in a + b for c in "()")
                      and any(fa != fb for fa in files_of[a]
                              for fb in files_of[b]))
                if not ok:
                    bad.append((s, a, b))
                first_files[min(files_of[a])] += 1
        check(f"{relation}: every one of {pairs} drawn pairs is two readable "
              f"lines from two files, different last words, the same ending"
              + (", and a different consonant before the stressed vowel (no "
                 "identical rhyme)" if relation == "rhyme" else
                 ", a vowel before R counted as its own vowel"),
              not bad, str(bad[:3]))
        # The first line is drawn file first, like `draw`: 500 pairs over
        # about a thousand files is under one each, so 6 for one file means
        # the draw has narrowed.
        top, hits = first_files.most_common(1)[0]
        check(f"{relation}: no file gives the first line of more than 6 of "
              f"{pairs} pairs", hits <= 6, f"{top} {hits} times")
    # REGRESSION (found converting the witness tables, 2 Dec 2026): a
    # curly apostrophe split a word in two at it. And (found by the engine
    # check, 2 Dec 2026) a marked letter did too, so a line ending on such
    # a word ended on its last letters, which the dictionary read as a word
    # of their own; a last word joined by a hyphen was read without its
    # first part; and a numeral after the last word (an edition's line
    # number) was skipped, where the engine reads it as the end word. The
    # words here are drawn non-words.
    x, y = (CL.nonword(f"split-check/{i}", seed_value=5) for i in range(2))
    check("a curly apostrophe reads as a straight one",
          CL.words_of(f"{x} {x}\u2019{y},") == [x, f"{x}'{y}"],
          str(CL.words_of(f"{x} {x}\u2019{y},")))
    check("a marked letter does not split a word; a hyphen, a stop, a "
          "comma and a digit do",
          CL.words_of(f"{x} {x}\u00e8{y}") == [x, f"{x}\u00e8{y}"]
          and CL.words_of(f"{x}-{y} {x}.{y} {x},{y} {x}2{y}") == [x, y] * 4,
          str([CL.words_of(f"{x} {x}\u00e8{y}"),
               CL.words_of(f"{x}-{y} {x}.{y} {x},{y} {x}2{y}")]))
    check("a line whose last word touches a dash, a hyphen or a digit, or is "
          "followed by a numeral, is left out of pairs; a plain end is not",
          all(CL._bracketed(t) for t in (
              f"{x} {y}--{x}", f"{x} {y}-", f"{x} -{y}", f"{x} 2-{y}",
              f"{x} {y}   25", f"{x} {y} ({x})"))
          and not CL._bracketed(f"{x} {y},") and not CL._bracketed(f"{x} {y}"))
    words = [CL.nonword(f"nonword-check/{i}", seed_value=3) for i in range(200)]
    check("a drawn non-word is letters the dictionary does not read",
          all(w.isalpha() and w not in CL.cmudict() for w in words),
          str([w for w in words if not w.isalpha() or w in CL.cmudict()][:3]))
    check("the same seed and tag draw the same non-word",
          CL.nonword("nonword-check/0", seed_value=3) == words[0])
    check("the same seed and tag draw the same pairs",
          CL.draw_pairs(3, "same", "rhyme", seed_value=4)
          == CL.draw_pairs(3, "same", "rhyme", seed_value=4))
    # `spread` and `unlike_spelling` (a pair the engine's bans let through
    # more often): still rhymes by the dictionary, and the two last words
    # differ in their spelled rime (two words ending in the letters -ap
    # share one).
    bad, partners = [], collections.Counter()
    for s in range(60):
        for a, b in CL.draw_pairs(5, "spread-check", "rhyme", seed_value=s,
                                  spread=True, unlike_spelling=True):
            wa, wb = CL.words_of(a)[-1], CL.words_of(b)[-1]
            partners[wb] += 1
            if (tail(wa, False) != tail(wb, False)
                    or before_stress(wa) == before_stress(wb)
                    or CL.spelled_end(wa) == CL.spelled_end(wb)):
                bad.append((s, a, b))
    check("spread, unlike-spelled rhyme pairs still rhyme, differ in onset "
          "and differ in their spelled rime", not bad, str(bad[:3]))
    # The spelled rime on made-up words: drawn consonant runs around set
    # vowel letters, so no typed word is needed.
    c1, c2 = (CL.nonword(f"spelled-check/{i}", seed_value=6, length=3)
              for i in range(2))
    cases = {f"{c1}a{c2}": f"a{c2}", f"{c1}ou{c2}e": f"ou{c2}e",
             f"{c1}a{c2}e": f"a{c2}e", f"{c1}y": "y",
             f"{c1}e{c2}e": f"e{c2}e", f"{c1}ea{c2}": f"ea{c2}"}
    check("the spelled rime reads the letters from the last vowel group, "
          "past a silent final e",
          {w: CL.spelled_end(w) for w in cases} == cases,
          str({w: CL.spelled_end(w) for w in cases}))
    # THE RULE OVER EVERY WORD (2026-12-11, R2's finding; the owner's
    # "wherever possible"): for every word of the pinned dictionary spelled in
    # plain letters with a vowel letter, the spelled rime is the word's own
    # ending; it starts on a vowel letter at the start of its group (the
    # letter before it, if any, is not a vowel letter); after that first
    # group it holds no vowel letter but a final e after a consonant; and a
    # word ending in a consonant and e with a vowel letter before them has
    # that e looked past, so its rime holds a vowel before them. Before
    # this check the silent-e rule looked past the e of a word with no other
    # vowel letter, and 27 words (be, he, she, the ...) came back whole.
    vowels = set("aeiouy")
    every, off = 0, []
    for w in CL.cmudict():
        if not re.fullmatch(r"[a-z]+", w) or not set(w) & vowels:
            continue
        every += 1
        e = CL.spelled_end(w)
        head = len(e) - len(e.lstrip("aeiouy"))
        rest = e[head:]
        if rest.endswith("e") and len(rest) > 1 and rest[-2] not in vowels:
            rest = rest[:-1]
        if not (w.endswith(e) and head > 0
                and (len(e) == len(w) or w[-len(e) - 1] not in vowels)
                and not set(rest) & vowels
                and not (re.search(r"[^aeiouy]e$", w) and set(w[:-2]) & vowels
                         and not set(e[:-2]) & vowels)):
            off.append((w, e))
    check(f"over all {every} plain dictionary words, the spelled rime starts "
          f"at the last vowel group and looks past only a silent final e",
          every > 0 and not off, f"{len(off)} off: {off[:8]}")
    # REGRESSION (found in review of #947): a filter can keep many files yet
    # nothing drawable. Lines ending on one word span hundreds of files but
    # pair with nothing (every partner ends on the same word), and one word
    # cannot make two different words. Both looped forever; both are refused.
    # The one word is the word that ends sung lines in the most files (ties
    # to the first in spelling order), computed from the collection; it must
    # end lines in at least MIN_FILES files, or the refusal below would be the
    # floor's and not the regression's. DRAWN 2026-12-10 (typed words, round
    # 3): ~~"night"~~.
    import time
    ends_in = collections.Counter()
    for _, kept in CL.collection():
        ends_in.update({CL.words_of(l)[-1] for l in kept if CL.words_of(l)})
    one = min(ends_in, key=lambda w: (-ends_in[w], w))
    check("PREMISE: the most-used end word ends lines in at least MIN_FILES "
          "files and the dictionary reads it",
          ends_in[one] >= CL.MIN_FILES and one in CL.cmudict()
          and len(CL.pool(lambda l: CL.words_of(l)[-1:] == [one]))
          >= CL.MIN_FILES, (one, ends_in[one]))
    for what, call in (
            ("pairs of lines all ending on one word",
             lambda: CL.draw_pairs(1, "narrow-pairs", "rhyme", where=lambda l:
                                   CL.words_of(l)[-1:] == [one],
                                   seed_value=1)),
            ("two different words from a pool of one word",
             lambda: CL.draw_words(2, "narrow-words",
                                   where=lambda w: w == one,
                                   seed_value=1))):
        t = time.time()
        try:
            call()
            got = "drew"
        except CL.PoolTooSmall:
            got = "refused"
        check(f"{what} is refused, not looped on", got == "refused"
              and time.time() - t < 30, f"{got} in {time.time() - t:.1f} s")


def test_drawn_words_end_sung_lines_and_pair_by_the_dictionary():
    """Drawn words end sung lines, spread over files, and pair by phones."""
    # Single words for tests (quality/corpus_lines.py draw_words and
    # draw_word_pairs) are last words of sung lines, judged here on the
    # dictionary's phones directly, as the line pairs are.
    import collections
    from quality import corpus_lines as CL
    ends = collections.defaultdict(set)
    for name, kept in CL.collection():
        for line in kept:
            ws = CL.words_of(line)
            if ws:
                ends[name].add(ws[-1])

    def tail(word, vowels_only):
        phones = CL.cmudict()[word]
        vowels = [i for i, p in enumerate(phones) if p[-1].isdigit()]
        at = ([i for i in vowels if phones[i][-1] == "1"]
              or [i for i in vowels if phones[i][-1] == "2"] or vowels)[-1]
        if not vowels_only:
            return [p.rstrip("012") for p in phones[at:]]
        return [p.rstrip("012") + ("R" if i + 1 < len(phones)
                                    and phones[i + 1] == "R" else "")
                for i, p in enumerate(phones) if i >= at and p[-1].isdigit()]

    def before_stress(word):
        phones = CL.cmudict()[word]
        vowels = [i for i, p in enumerate(phones) if p[-1].isdigit()]
        at = ([i for i in vowels if phones[i][-1] == "1"]
              or [i for i in vowels if phones[i][-1] == "2"] or vowels)[-1]
        prev = phones[at - 1] if at > 0 else ""
        return "" if prev[-1:].isdigit() else prev

    bad, hits = [], collections.Counter()
    for s in range(100):
        drawn = CL.draw_words(10, "word-check", seed_value=s)
        if len({d["word"] for d in drawn}) != 10:
            bad.append((s, "repeated word"))
        for d in drawn:
            hits[d["file"]] += 1
            if d["word"] not in ends[d["file"]] or d["word"] not in CL.cmudict():
                bad.append((s, d))
    check("every drawn word ends a sung line of its file and is read by "
          "the dictionary, 10 different words a draw over 100 seeds",
          not bad, str(bad[:3]))
    top, n = hits.most_common(1)[0]
    check("no file gives more than 8 of 1,000 drawn words", n <= 8,
          f"{top} {n} times")
    for relation in ("rhyme", "assonance", "none"):
        bad = []
        for s in range(100):
            for a, b in CL.draw_word_pairs(5, "word-pair-check", relation,
                                           seed_value=s):
                if relation == "none":
                    ok = (tail(a, True)[:1] != tail(b, True)[:1]
                          and tail(a, False) != tail(b, False))
                else:
                    v = relation == "assonance"
                    ok = tail(a, v) == tail(b, v) and (
                        relation != "rhyme"
                        or before_stress(a) != before_stress(b))
                files_a = {f for f in ends if a in ends[f]}
                files_b = {f for f in ends if b in ends[f]}
                if a == b or not ok or not any(
                        fa != fb for fa in files_a for fb in files_b):
                    bad.append((s, a, b))
        check(f"{relation}: 500 drawn word pairs are two different words "
              f"ending lines in two different files, whose phones "
              f"{'differ' if relation == 'none' else 'match'}",
              not bad, str(bad[:3]))
    # REGRESSION (found in review of #947): "mm" and "sh" end sung lines and
    # have no vowel in the dictionary, so no end key. They were drawn: seed
    # 3538 paired them as a rhyme, and under "none" seed 128 raised a
    # TypeError reading their key. A drawn word always has an end key.
    try:
        pinned = (CL.draw_word_pairs(5, "word-pair-check", "rhyme",
                                     seed_value=3538)
                  + CL.draw_word_pairs(5, "word-pair-check", "none",
                                       seed_value=128))
        raised = None
    except Exception as e:  # noqa: BLE001 -- the failure is the finding
        pinned, raised = [], f"{type(e).__name__}: {e}"
    check("seeds 3538 (rhyme) and 128 (none) draw pairs of words that all "
          "have an end key", raised is None and pinned and all(
              CL.end_key(w, "rhyme") is not None for p in pinned for w in p),
          raised or str(pinned))
    check("no drawable word lacks an end key",
          all(CL.end_key(w, "rhyme") is not None
              for ws in CL._end_words().values() for w in ws))
    eights = [d["word"] for d in CL.draw_words(
        20, "syll-check", where=CL.filter_from(syllable_span="2-2"),
        seed_value=1)]
    check("a syllable filter keeps words of that many syllables",
          all(CL.syllables(w) == 2 for w in eights), str(eights))


def test_no_drawn_pair_word_is_stressed_after_its_main_stress():
    """A word with a stressed vowel after its main one is in no drawn pair."""
    # Such a word can be rhymed on either stress, and the engine may hear
    # it on the other one, so the tool gives it no end key. Computed here
    # from the dictionary's first reading.
    from quality import corpus_lines as CL
    cmu = CL.cmudict()

    def late(w):
        ph = cmu[w]
        vs = [i for i, p in enumerate(ph) if p[-1].isdigit()]
        at = ([i for i in vs if ph[i][-1] == "1"]
              or [i for i in vs if ph[i][-1] == "2"] or vs)[-1]
        return any(p[-1] in "12" for p in ph[at + 1:])

    # Every reading of each word, from the file itself. The engine merges
    # them syllable by syllable; where they leave more than one syllable
    # that could carry the last stress it refuses to judge an assonance on
    # the word. Its rule, restated here: the candidates are the syllables
    # stressed in some reading with none stressed in every reading after
    # them, plus the first syllable when none is stressed in every reading.
    import os
    import re
    readings = {}
    with open(os.path.join(CL.ROOT, "cmudict.dict"), encoding="utf-8") as f:
        for raw in f:
            parts = raw.split("#")[0].split()
            if len(parts) > 1 and not raw.startswith(";;;"):
                w = re.sub(r"\(\d+\)$", "", parts[0]).lower()
                readings.setdefault(w, []).append(
                    [p[-1] in "12" for p in parts[1:] if p[-1].isdigit()])

    def disputed(w):
        rs = readings[w]
        if len({len(r) for r in rs}) != 1:
            return False
        n = len(rs[0])
        sure = {k for k in range(n) if all(r[k] for r in rs)}
        some = {k for k in range(n) if any(r[k] for r in rs)}
        picks = {k for k in some if not any(j > k for j in sure)}
        if some != sure and not sure:
            picks.add(0)
        return some != sure and len(picks) > 1

    one = [w for w, rs in readings.items()
           if len(rs) > 1 and {len(r) for r in rs} == {1}
           and len({r[0] for r in rs}) > 1]
    check("some dictionary words have readings that disagree on the "
          "syllable of the last stress (so the check below can fail), and "
          "no word of one syllable counts as one, stressed or not",
          any(disputed(w) for w in readings) and one
          and not any(disputed(w) for w in one), str(len(one)))
    for relation in ("rhyme", "assonance"):
        words = [w for p in CL.draw_word_pairs(200, "late-check", relation,
                                               seed_value=7) for w in p]
        words += [CL.words_of(l)[-1] for p in CL.draw_pairs(
            200, "late-check", relation, seed_value=7) for l in p]
        bad = sorted({w for w in words if late(w)})
        check(f"{relation}: no drawn pair word is stressed after its main "
              f"stress", not bad, str(bad[:8]))
        bad = sorted({w for w in words if disputed(w)})
        check(f"{relation}: no drawn pair word has readings that leave its "
              f"last stress undecided", not bad, str(bad[:8]))


def test_a_word_with_no_stressed_vowel_has_no_end_key():
    """A word whose reading stresses no vowel has no end key and is in no
    drawn pair."""
    # The dictionary's first reading of such a word marks every vowel
    # unstressed, and its other readings may stress one, so which vowel a
    # singer stresses is not in the reading the tool keeps. The tool cut its
    # key at the last vowel, which can rhyme it on a vowel the stressed
    # reading does not have. Like a word whose last stress is disputed, it
    # gets no key: a pair is lost, never a wrong one admitted. The lines are
    # every such line, and the property is read from the dictionary's first
    # reading.
    from quality import corpus_lines as CL
    cmu = CL.cmudict()

    def unstressed(w):
        ph = cmu.get(w) or ()
        return (any(p[-1].isdigit() for p in ph)
                and not any(p[-1] in "12" for p in ph))

    # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"):
    # ~~`drawn = CL.lines(5, "nokey-check", seed_value=3, ...)`, and the
    # words of `CL.draw_word_pairs(200, ...)` and `CL.draw_pairs(200, ...)`
    # at seed 7~~. Every sung line of the collection that ends on such a
    # word (the draw kept only readable lines; the rule is about the end
    # word, so every line is read), and every word the two pair draws draw
    # from: the words of the word index and the last words of the pairable
    # lines. About 14 s, most of it building the indexes the draws share.
    lines = [l for _, kept in CL.collection() for l in kept
             if CL.words_of(l) and unstressed(CL.words_of(l)[-1])]
    ends = sorted({CL.words_of(l)[-1] for l in lines})
    print(f"          lines ending on a word whose reading stresses no "
          f"vowel: {len(lines)}; their end words: {len(ends)}")
    check("PREMISE: the collection holds lines that end on such a word",
          len(lines) > 0, str(ends))
    for relation in ("rhyme", "assonance"):
        keyed = sorted({CL.words_of(l)[-1] for l in lines
                        if CL.end_key(l, relation) is not None})
        check(f"{relation}: a line ending on a word whose reading stresses "
              f"no vowel has no end key", not keyed,
              f"{len(lines)} lines, end words {ends}; keyed {keyed}")
        words = {w for files in CL._word_index(relation).values()
                 for ws in files.values() for w in ws}
        words |= {CL.words_of(l)[-1]
                  for ls in CL._pairable_all(relation)[1].values()
                  for l in ls}
        bad = sorted(w for w in words if unstressed(w))
        check(f"{relation}: no word a pair is drawn from has a reading that "
              f"stresses no vowel", len(words) > 0 and not bad,
              f"{len(words)} words; {bad[:8]}")
    check("no consonant before the stressed vowel is read for such a word "
          "(`onset`)", all(CL.onset(w) is None for w in ends),
          f"end words {ends}")


def test_every_keyed_end_word_has_one_last_stress_to_the_engine():
    """Every end word the tool keys has one last-stressed syllable to the
    engine, unless the engine reads it in a way the dictionary file does
    not list."""
    # The engine merges a word's readings syllable by syllable and anchors
    # an end rhyme on the last stressed one (`relations._anchor_pos`); where
    # the readings leave more than one candidate it refuses the line. The
    # tool sees only `cmudict.dict`, so its rule (`stress_disputed`) must
    # catch every such word the file can show. The rest are words whose
    # engine readings include a stress pattern the file lacks: the engine's
    # reader derives some readings from spelling. Each keyed end word is
    # read here as a one-word line by the judge's own stream.
    import os
    import re
    from quality import corpus_lines as CL
    from quality import relations as R
    from quality.revise import _relation_phonology
    from quality.span_rules import END_ANCHOR
    phon = _relation_phonology()
    filed = {}
    with open(os.path.join(CL.ROOT, "cmudict.dict"), encoding="utf-8") as f:
        for raw in f:
            parts = raw.split("#")[0].split()
            if len(parts) > 1 and not raw.startswith(";;;"):
                w = re.sub(r"\(\d+\)$", "", parts[0]).lower()
                filed.setdefault(w, set()).add(tuple(
                    int(p[-1] in "12") for p in parts[1:] if p[-1].isdigit()))
    words = sorted({w for ws in CL._end_words().values() for w in ws})
    undecided = []
    for w in words:
        st = R.build_stream([w], phon)
        if not st.units:
            continue
        try:
            R._anchor_pos(END_ANCHOR, st, list(range(len(st.units))))
        except R.NoReferent:
            undecided.append(w)
    unexplained = [w for w in undecided
                   if {tuple(s.prominence for s in p)
                       for p in phon.parses(w)} <= filed.get(w, set())]
    check(f"every keyed end word ({len(words)}) has one last-stressed "
          f"syllable to the engine, but for "
          f"{len(undecided) - len(unexplained)} whose engine readings the "
          f"dictionary file does not list ({len(unexplained)} unexplained)",
          not unexplained, str(unexplained[:8]))


def test_the_engine_hears_drawn_pairs_as_the_tool_keys_them():
    """Every drawn rhyme pair is a perfect rhyme, and every drawn assonance
    pair an assonance, by the engine's own grade."""
    # The tool keys pairs on the dictionary and never asks the engine, so a
    # test that grades its pairs cannot pick them with the thing it tests.
    # Here the engine checks the keys: each pair is graded as a two-line
    # song declaring the relation, on the route a planned song takes
    # (`Reviser.grade`). The pairs are drawn at the run's seed
    # (LYRIC_DRAW_SEED), so a seed sweep grades other pairs. A violation is
    # a pair the tool calls a rhyme and the engine does not; a refusal is a
    # pair the engine cannot judge, which no test can use either.
    import lyric_harness as LH
    from quality import corpus_lines as CL
    from quality.revise import Reviser
    from quality.schemes import mandate
    rv = Reviser()
    for relation, schema in (("rhyme", "perfect rhyme"),
                             ("assonance", "assonance")):
        m = mandate([[1, 2]], n_lines=2, default_relation=f"schema:{schema}")
        bad = []
        # Too big for a whole-population pass (2026-12-11): every two lines
        # of different files sharing an end key, 190,929,165 rhyme and
        # 1,035,719,627 assonance line pairs, about 60 ms a grade: some
        # 12,000,000 s and 53,000,000 s, projected from 6-pair samples.
        for a, b in CL.draw_pairs(60, f"engine-check/{relation}", relation):
            g = rv.grade([a, b], m)
            if g["violations"] or g["refusals"]:
                bad.append((CL.words_of(a)[-1], CL.words_of(b)[-1],
                            "violated" if g["violations"] else "refused"))
        check(f"60 drawn {relation} line pairs at seed {CL.seed()}: the "
              f"engine grades each satisfied under schema:{schema}",
              not bad, str(bad[:6]))
        # A word pair is judged as the screen judges it (`screen_pairs`):
        # each word at the end of a carrier line, the declared relation
        # asked of the pair. A ban the screen reports (`codes`) is its own
        # answer, which `spread` and `unlike_spelling` draw around; here
        # only the relation is asked. A screen takes about 2 s a pair, so
        # 20 pairs are asked, not 60.
        bad = []
        # Too big for a whole-population pass (2026-12-11): every two end
        # words sharing an end key, 92,701 rhyme and 1,755,817 assonance
        # word pairs, about 3 s a screen: some 245,000 s and 5,700,000 s,
        # projected from 2-pair samples.
        for a, b in CL.draw_word_pairs(20, f"engine-check/{relation}",
                                       relation):
            row = LH.screen_pairs([a, b], relation=f"schema:{schema}")[0]
            if row["refused"] or row.get("named") is not True:
                bad.append((a, b, row.get("named"),
                            (row.get("named_reason") or row["reason"]
                             or "")[:80]))
        check(f"20 drawn {relation} word pairs at seed {CL.seed()}: the "
              f"screen answers schema:{schema} for each",
              not bad, str(bad[:6]))

def test_like_spelled_and_alliterating_pairs_are_what_they_say():
    """`like_spelling` and "alliteration" pairs hold their dictionary property."""
    # A like-spelled pair is the one the engine bans as a same-spelled ending,
    # for a test of that ban; an alliterating pair begins on one consonant
    # sound and shares nothing else at its end, for a test of a declared
    # alliteration. Each property is computed here from the phones and the
    # letters, not read back from the tool's own helpers.
    import collections
    import re

    from quality import corpus_lines as CL
    cmu = CL.cmudict()

    def vowels(w):
        return [i for i, p in enumerate(cmu[w]) if p[-1].isdigit()]

    def stress_at(w):
        # The last vowel of primary stress, else of secondary, else any.
        ph, vs = cmu[w], vowels(w)
        return ([i for i in vs if ph[i][-1] == "1"]
                or [i for i in vs if ph[i][-1] == "2"] or vs)[-1]

    def rime(w):
        return tuple(p.rstrip("012") for p in cmu[w][stress_at(w):])

    def letters_rime(w):
        m = re.search(r"[aeiouy]+[^aeiouy]*e?$", w)
        return m.group(0) if m else w

    like = (CL.draw_word_pairs(200, "like-check", "rhyme", seed_value=11,
                               like_spelling=True)
            + [tuple(CL.words_of(l)[-1] for l in p) for p in CL.draw_pairs(
                100, "like-check", "rhyme", seed_value=11, like_spelling=True)])
    bad = [p for p in like if not (
        p[0] != p[1] and len(vowels(p[0])) == 1 and len(vowels(p[1])) == 1
        and rime(p[0]) == rime(p[1])
        and letters_rime(p[0]) == letters_rime(p[1]))]
    check("like-spelled pairs are one-syllable rhymes spelled alike from the "
          "vowel on", not bad, str(bad[:5]))

    def initial(w):
        out = []
        for p in cmu[w]:
            if p[-1].isdigit():
                break
            out.append(p)
        return out

    def final(w):
        out = []
        for p in reversed(cmu[w]):
            if p[-1].isdigit():
                break
            out.append(p)
        return out

    def stressed_vowel(w):
        # A vowel before R is its own vowel, as the engine hears it.
        ph, at = cmu[w], stress_at(w)
        r = "R" if at + 1 < len(ph) and ph[at + 1] == "R" else ""
        return ph[at].rstrip("012") + r

    allit = CL.draw_word_pairs(300, "allit-check", "alliteration",
                               seed_value=11)
    bad = [p for p in allit if not (
        p[0] != p[1] and initial(p[0]) and initial(p[0]) == initial(p[1])
        and final(p[0]) != final(p[1])
        and stressed_vowel(p[0]) != stressed_vowel(p[1])
        and rime(p[0]) != rime(p[1]))]
    check("alliterating pairs begin on one consonant sound and share no "
          "stressed vowel, rime or last consonant sound", not bad, str(bad[:5]))
    # Each word is drawn file first, so a word many files end lines on
    # recurs as often as they hold it (6 to 12 times in 600 over seeds
    # 0-11). A draw narrowed to a few words shows as few distinct ones:
    # 430 to 458 of the 600 were distinct over those seeds.
    words = collections.Counter(w for p in allit for w in p)
    check("alliterating pairs are not a few words over again: over half "
          "the 600 drawn words are distinct", len(words) > 300,
          f"{len(words)} distinct; {words.most_common(3)}")


def test_a_batch_draws_what_each_draw_draws_alone():
    """`--batch` prints, for each flag list, the draw those flags print alone."""
    # A test that needs several draws takes them in one start of the tool
    # (mcp/corpus_lines.mjs drawBatch). The batch must not change a draw: each
    # keeps its own seed and tag, whatever else the batch holds.
    import contextlib
    import io
    import json
    from quality import corpus_lines as CL
    flag_lists = [
        ["--n=3", "--tag=batch/a", "--seed=5", "--words=4-8", "--plain"],
        ["--n=2", "--tag=batch/b", "--seed=5", "--pairs=rhyme", "--spread",
         "--unlike-spelling"],
        ["--n=2", "--tag=batch/c", "--seed=5", "--word-pairs=none",
         "--nonwords=2"],
    ]
    alone = [CL.drawn(f) for f in flag_lists]
    printed = io.StringIO()
    stdin = sys.stdin
    try:
        sys.stdin = io.StringIO(json.dumps(flag_lists))
        with contextlib.redirect_stdout(printed):
            CL.main(["--batch"])
    finally:
        sys.stdin = stdin
    batch = json.loads(printed.getvalue())
    check("a batch draws, for each flag list, what those flags draw alone",
          batch == alone, str(batch)[:300])
    check("and in the order the flag lists were given",
          [b["tag"] for b in batch] == ["batch/a", "batch/b", "batch/c"],
          str([b["tag"] for b in batch]))


def _refused(call, kind):
    """-> the message `call` is refused with, or None when it is not
    refused by an error of `kind`."""
    try:
        call()
    except kind as e:
        return str(e)
    return None


def test_other_languages_draw_by_the_same_reading_with_their_own_floor():
    """`language=` draws another language's song files: same rule for a sung line, a floor that fits the language, no line twice."""
    # The collection holds songs in eight languages. Until 7 Dec 2026 the
    # tool drew English alone, so a test of another language's reader typed
    # its lines. Every check here is made on the real files; none types a
    # line.
    import collections
    from quality import corpus_lines as CL
    names = sorted(n for n in os.listdir(CL.SONG_DIR) if n.endswith(".txt"))
    prefixes = sorted({n.split("_", 1)[0] for n in names})
    check("languages() is the prefixes of the song files, English among them",
          list(CL.languages()) == prefixes and "eng" in prefixes,
          f"{CL.languages()} against {prefixes}")
    others = [l for l in CL.languages() if l != "eng"]
    check("the collection holds other languages to draw", len(others) >= 2,
          str(others))
    for language in others:
        own = [n for n in names if n.startswith(language + "_")]
        sung = {n: CL.sung_lines(open(os.path.join(CL.SONG_DIR, n),
                                      encoding="utf-8").read()) for n in own}
        held = {n: ls for n, ls in sung.items() if ls}
        pool = CL.pool(language=language)
        check(f"{language}: the pool is every file of the language that has "
              f"a sung line, read by the rule English is read by",
              {n: list(ls) for n, ls in pool.items()} == held,
              f"{len(pool)} files against {len(held)}")
        k = min(3, sum(len(set(ls)) for ls in held.values()))
        drawn = CL.draw(k, "language/draw", seed_value=11, language=language)
        check(f"{language}: each drawn line is a sung line of the file it "
              f"names, and says its language",
              len(drawn) == k and all(
                  d["line"] in held[d["file"]] and d["language"] == language
                  and "last_phones" not in d for d in drawn),
              str([(d["file"], sorted(d)) for d in drawn]))
        check(f"{language}: the same seed and tag draw the same lines",
              drawn == CL.draw(k, "language/draw", seed_value=11,
                               language=language))
        check(f"{language}: lines() is draw() without the file names",
              CL.lines(k, "language/draw", seed_value=11, language=language)
              == [d["line"] for d in drawn])
        # THE FLOOR. A language with fewer files than MIN_FILES may be
        # drawn at all only because its floor is its own number of files;
        # a filter that then leaves a file out is refused, and says how
        # many of how many files it kept.
        floor = min(CL.MIN_FILES, len(held))
        if len(held) > 1:
            first = sorted(held)[0]
            only = set(held[first])
            kept = CL.pool(lambda l: l in only, language=language)
            said = _refused(lambda: CL.draw(
                1, "language/narrow", where=lambda l: l in only,
                seed_value=11, language=language), CL.PoolTooSmall)
            check(f"{language}: a filter that keeps {len(kept)} of "
                  f"{len(held)} files is refused under the floor of {floor}, "
                  f"and the refusal names the language and both counts",
                  len(kept) >= floor or (
                      said is not None and f"language {language}" in said
                      and f"{len(kept)} of {len(held)} files" in said),
                  str(said))
            low = CL.draw(1, "language/narrow", where=lambda l: l in only,
                          seed_value=11, min_files=1, language=language)
            check(f"{language}: the same filter draws when a lower floor is "
                  f"asked for by name",
                  len(low) == 1 and low[0]["line"] in only, str(low))
        # MORE LINES THAN FILES. Files are taken in rounds: while every
        # file still has an undrawn line, each round uses each file once,
        # and no line comes twice.
        distinct = {n: set(ls) for n, ls in held.items()}
        rounds = min(3, min(len(v) for v in distinct.values()))
        many = CL.draw(rounds * len(held), "language/rounds", seed_value=11,
                       language=language)
        per = collections.Counter(d["file"] for d in many)
        check(f"{language}: {rounds * len(held)} lines from {len(held)} "
              f"files are {rounds} from each file, no line twice",
              set(per.values()) == {rounds} and len(per) == len(held)
              and len({d["line"] for d in many}) == len(many), str(per))
        whole = len(set().union(*distinct.values()))
        said = _refused(lambda: CL.draw(whole + 1, "language/all",
                                        seed_value=11, language=language),
                        CL.PoolTooSmall)
        check(f"{language}: one line more than the pool's {whole} different "
              f"lines is refused, never filled with a line drawn twice",
              said is not None and f"language {language}" in said, str(said))
        every = CL.lines(whole, "language/all", seed_value=11,
                         language=language)
        check(f"{language}: exactly the pool's {whole} different lines can "
              f"be drawn", len(set(every)) == whole == len(every))
        words = CL.said(language=language)
        check(f"{language}: said() gives the run's seed, the language and "
              f"the files kept of the files held",
              words == f"{CL.SEED_ENV}={CL.seed()}, language {language}, "
                       f"pool {len(held)} of {len(held)} files", words)
        one_file = set(held[sorted(held)[0]])
        words = CL.said(lambda l: l in one_file, language=language,
                        seed_value=11)
        check(f"{language}: given the seed a draw was given and its filter, "
              f"said() prints that seed and the files the filter keeps",
              words.startswith(f"{CL.SEED_ENV}=11, language {language}, "
                               f"pool ") and words.endswith(
                                   f" of {len(held)} files")
              and int(words.split("pool ")[1].split(" of ")[0])
              == len(CL.pool(lambda l: l in one_file, language=language)),
              words)
    big = [l for l in others if len(CL.pool(language=l)) >= CL.MIN_FILES]
    check("a language with at least MIN_FILES files exists, so the floor's "
          "other half is tested", bool(big), str(big))
    for language in big:
        files = sorted(CL.pool(language=language))
        few = set(files[:CL.MIN_FILES - 1])
        # The lines no file outside those 49 holds (a line can sit in
        # several files), so the filter's pool spans 49 files at most.
        elsewhere = {l for n, ls in CL.pool(language=language).items()
                     if n not in few for l in ls}
        kept = CL.pool(lambda l: l not in elsewhere, language=language)
        said = _refused(lambda: CL.draw(
            1, "language/floor", where=lambda l: l not in elsewhere,
            seed_value=11, language=language), CL.PoolTooSmall)
        check(f"{language}: with {len(files)} files its floor is MIN_FILES; "
              f"a filter keeping {len(kept)} files is refused",
              0 < len(kept) < CL.MIN_FILES and said is not None
              and f"fewer than {CL.MIN_FILES}" in said, str(said))
    # ENGLISH IS WHAT IT WAS. The keyword left out and the keyword given as
    # "eng" are one draw. (That an English draw did not move with this
    # change is shown by `quality/draw_record.py`, run before and after; a
    # digest pinned here would only say that something had moved.)
    for seed in (0, 7, 20261201):
        plain = CL.draw(6, "language/english", seed_value=seed)
        check(f"seed {seed}: an English draw is the same with language "
              f"left out and with language=\"eng\"",
              plain == CL.draw(6, "language/english", seed_value=seed,
                               language="eng")
              and all("last_phones" in d for d in plain))
    check("the English pool is the same with the keyword and without",
          CL.pool(language="eng") == CL.pool())
    said = _refused(lambda: CL.draw(1, "language/unknown", language="zzz"),
                    ValueError)
    check("a language the collection does not hold is refused, and the "
          "refusal lists the languages it holds",
          said is not None and all(l in said for l in CL.languages()),
          str(said))


def test_english_only_draws_and_filters_refuse_another_language_by_name():
    """A draw or filter that reads the English dictionary says so for another language; it never returns an empty pool with no reason."""
    from quality import corpus_lines as CL
    other = next(l for l in CL.languages() if l != "eng")
    for name, call in (
            ("draw_pairs", lambda: CL.draw_pairs(1, "refuse/pairs",
                                                 language=other)),
            ("draw_words", lambda: CL.draw_words(1, "refuse/words",
                                                 language=other)),
            ("draw_word_pairs", lambda: CL.draw_word_pairs(
                1, "refuse/word-pairs", language=other))):
        said = _refused(call, CL.EnglishOnly)
        check(f"{name} refuses language {other} by its own name",
              said is not None and name in said and repr(other) in said,
              str(said))
    for flag in ("letters", "plain", "is_readable", "keyed"):
        said = _refused(lambda: CL.filter_from(language=other, **{flag: True}),
                        CL.EnglishOnly)
        check(f"filter_from({flag}=True) refuses language {other} and names "
              f"the filter",
              said is not None and flag in said and repr(other) in said,
              str(said))
    said = _refused(lambda: CL.filter_from(syllable_span="4-8",
                                           language=other), CL.EnglishOnly)
    check(f"filter_from(syllable_span=...) refuses language {other} and "
          f"names the filter",
          said is not None and "syllable_span" in said, str(said))
    check("EnglishOnly is a ValueError, so a caller that catches bad "
          "arguments catches it", issubclass(CL.EnglishOnly, ValueError))
    # THE WORD COUNT, LANGUAGE BY LANGUAGE. It counts the words a line's
    # spaces part. A language written without spaces (the Chinese files)
    # has one "word" to a line, so the filter would keep next to nothing:
    # it is refused by name there, and works everywhere else. Which
    # languages those are is counted here from the files, apart from the
    # tool.
    spaced, unspaced = [], []
    for language in (l for l in CL.languages() if l != "eng"):
        lines = [l for ls in CL.pool(language=language).values() for l in ls]
        runs = sum(1 for l in lines if len(l.split()) == 1)
        if 2 * runs > len(lines):
            unspaced.append(language)
            said = _refused(lambda: CL.filter_from(words="2-6",
                                                   language=language),
                            CL.UnspacedLanguage)
            check(f"{language}: {runs} of {len(lines)} lines hold no space, "
                  f"and the word-count filter is refused by name",
                  said is not None and "words" in said
                  and repr(language) in said and str(runs) in said, str(said))
            kept = CL.pool(CL.filter_from(max_chars=8, language=language),
                           language=language)
            check(f"{language}: the length filter works there",
                  bool(kept) and all(len(l) <= 8 for ls in kept.values()
                                     for l in ls), f"{len(kept)} files")
        else:
            spaced.append(language)
            where = CL.filter_from(words="2-6", max_chars=80,
                                   language=language)
            kept = CL.pool(where, language=language)
            check(f"{language}: the word-count and length filters keep "
                  f"lines of two to six words and at most 80 characters",
                  bool(kept) and all(2 <= len(l.split()) <= 6 and len(l) <= 80
                                     for ls in kept.values() for l in ls),
                  f"{len(kept)} files")
    check("the collection holds a language written without spaces and "
          "languages written with them, so both halves were tested",
          bool(spaced) and bool(unspaced), f"{spaced} / {unspaced}")
    check("UnspacedLanguage is a ValueError",
          issubclass(CL.UnspacedLanguage, ValueError))
    check("the same filters with the language left out are the English "
          "filter they were",
          [l for l in CL.collection()[0][1][:200]
           if CL.filter_from(words="2-6", max_chars=80)(l)]
          == [l for l in CL.collection()[0][1][:200]
              if 2 <= len(l.split()) <= 6 and len(l) <= 80])
    check("an English-only filter still builds for English",
          callable(CL.filter_from(letters=True, keyed=True, language="eng")))


def test_a_run_of_neighbouring_lines_stays_inside_one_song():
    """runs() draws neighbouring sung lines of ONE song: never across a header row, by default never across a stanza mark, note or blank row, and no two runs of a call share a line."""
    # A collection file holds many songs, one after another, each under
    # header rows that begin `---`. Neighbouring sung lines taken from a
    # file's sung lines alone can therefore be lines of two or three songs:
    # on 7 Dec 2026 a test helper that did so drew, at one seed of 26, four
    # lines that crossed two title rows. Every run is checked here against
    # the file's own rows, read apart from the tool.
    import hashlib
    from quality import corpus_lines as CL

    def rows_of(name):
        with open(os.path.join(CL.SONG_DIR, name), encoding="utf-8") as f:
            return f.read().split("\n")

    def kind(row):
        text = row.strip()
        return ("title" if text.startswith("--- TITLE:") else
                "header" if text.startswith("---") else
                "other" if not text or text.startswith(("#", "[")) else "sung")

    # ONE ROW READING. `collection` splits a file into rows one way and
    # `cite`, which the runs follow, another. For every song file of every
    # language the two must give the same sung lines, or a run's rows
    # would not be the collection's lines.
    apart = [name for language in CL.languages()
             for name, lines in CL._files_of(language)
             if [r[2][0] for r in CL._runs_of(name, 1, False)] != list(lines)]
    check("in every song file of every language, the runs of one line are "
          "the collection's sung lines in order", not apart, str(apart[:3]))
    english = [d["file"] for d in CL.draw(40, "runs/files", seed_value=3)]
    foreign = [n for l in CL.languages() if l != "eng"
               for n in sorted(CL.pool(language=l))[:3]]
    crossed = strict_total = loose_total = plain_headers = 0
    wrong = {"rows": [], "all": [], "loose": [], "title": []}
    for name in english + foreign:
        rows = rows_of(name)
        kinds = [kind(r) for r in rows]
        sung = [i for i, k in enumerate(kinds) if k == "sung"]
        titles = [i + 1 for i, k in enumerate(kinds) if k == "title"]
        plain_headers += kinds.count("header")
        for n in (2, 4):
            strict = CL._runs_of(name, n, False)
            wrong["rows"] += [(name, n, r[0]) for r in strict if not (
                kinds[r[0] - 1:r[0] - 1 + n] == ["sung"] * n
                and [x.strip() for x in rows[r[0] - 1:r[0] - 1 + n]]
                == list(r[2]) and r[3] == r[0] + n - 1)]
            want = [i + 1 for i in range(len(rows) - n + 1)
                    if kinds[i:i + n] == ["sung"] * n]
            if [r[0] for r in strict] != want:
                wrong["all"].append((name, n, len(strict), len(want)))
            loose = CL._runs_of(name, n, True)
            for first, title, text, last in loose:
                at = sung.index(first - 1)
                span = sung[at:at + n]
                between = kinds[span[0]:span[-1] + 1] if len(span) == n else []
                if (len(span) != n or "title" in between
                        or "header" in between or last != span[-1] + 1
                        or [rows[i].strip() for i in span] != list(text)):
                    wrong["loose"].append((name, n, first))
                if title != max([t for t in titles if t < first], default=0):
                    wrong["title"].append((name, n, first, title))
            if n == 4:
                strict_total += len(strict)
                loose_total += len(loose)
                crossed += max(0, len(sung) - n + 1) - len(loose)
    files = len(english + foreign)
    check(f"in {files} files, every strict run of 2 or 4 lines is that many "
          f"rows running, all sung, from the row it names to the row it "
          f"ends on", not wrong["rows"], str(wrong["rows"][:3]))
    check(f"in {files} files, the strict runs are every such stretch of "
          f"the file", not wrong["all"], str(wrong["all"][:3]))
    check(f"in {files} files, every run across stanzas is neighbouring "
          f"sung lines with no row that begins --- among them",
          not wrong["loose"], str(wrong["loose"][:3]))
    check(f"in {files} files, each run names the nearest --- TITLE: row "
          f"above it, and no header row of another kind",
          not wrong["title"], str(wrong["title"][:3]))
    check("the files checked hold windows of four neighbouring sung lines "
          "that cross a header row, which a run must leave out (so the "
          "checks above had something to leave out)", crossed > 0,
          f"{crossed} such windows")
    check("and header rows that are not titles, which a run must not name "
          "as its title", plain_headers > 0, f"{plain_headers} such rows")
    check("and stanza marks that the strict runs leave out as well",
          0 < strict_total < loose_total, f"{strict_total} of {loose_total}")
    # THE DRAW. A file first, then a run in it; a run can be cited.
    other = foreign[0].split("_", 1)[0]
    for language in ("eng", other):
        got = CL.runs(5, 4, "runs/draw", seed_value=3, language=language)
        check(f"{language}: five runs of four come from five different "
              f"files, each with four lines",
              len({r["file"] for r in got}) == min(5, len(CL.pool(
                  language=language))) and all(len(r["lines"]) == 4
                                               for r in got),
              str([(r["file"], r["row"]) for r in got]))
        ok = True
        for r in got:
            rows = rows_of(r["file"])
            ok = ok and [x.strip() for x in rows[r["row"] - 1:r["row"] + 3]] \
                == r["lines"] and r["language"] == language and (
                    r["title_row"] is None
                    or kind(rows[r["title_row"] - 1]) == "title")
        check(f"{language}: each drawn run is the four rows from the row it "
              f"names, under the title row it names", ok, str(got[0]["row"]))
        check(f"{language}: the same seed and tag draw the same runs",
              got == CL.runs(5, 4, "runs/draw", seed_value=3,
                             language=language))
        check(f"{language}: run() is the first of runs()",
              CL.run(4, "runs/draw", seed_value=3, language=language)
              == got[0])
    cited = CL.run(3, "runs/cite", seed_value=3)
    raw = rows_of(cited["file"])[cited["row"] - 1]
    check("a run's first line can be cited by its file and row",
          CL.cite("song/" + cited["file"], cited["row"], hashlib.sha256(
              raw.encode("utf-8")).hexdigest()[:10]) == cited["lines"][0])
    # THE FILTER IS ASKED ABOUT THE WHOLE RUN.
    seen = []

    def long_lines(run_lines):
        seen.append(len(run_lines))
        return all(len(l.split()) >= 5 for l in run_lines)
    got = CL.runs(3, 3, "runs/where", where=long_lines, seed_value=3)
    check("where is asked about a whole run, a list of its lines",
          set(seen) == {3} and all(len(l.split()) >= 5 for r in got
                                   for l in r["lines"]), str(set(seen)))
    said = _refused(lambda: CL.runs(1, 4, "runs/none", seed_value=3,
                                    where=lambda ls: False), CL.PoolTooSmall)
    check("a filter no run passes is refused, and the refusal says how many "
          "files the runs span", said is not None and "span 0 of" in said,
          str(said))
    # THE FLOOR COUNTS THE FILES THAT CAN HOLD A RUN. A language with few
    # files has its file count for a floor; a file too short for a run of
    # eight lines must not get a call with no filter refused. (It did, in
    # this change's first version: ten of eleven Finnish files hold such a
    # run and the floor was eleven.)
    short, none = [], []
    for language in (l for l in CL.languages() if l != "eng"):
        for n in (2, 4, 8, 12):
            names = sorted(CL.pool(language=language))
            holding = sum(1 for name in names if CL._runs_of(name, n, False))
            if not holding:
                # No file holds a run that long on rows running: the
                # refusal says that, and names the way out, where it once
                # told a caller who gave no filter to widen the filter.
                said = _refused(lambda: CL.runs(
                    1, n, "runs/none-held", seed_value=3,
                    language=language), CL.PoolTooSmall)
                none.append((language, n))
                if not (said and "no file holds a run" in said
                        and "across_stanzas" in said
                        and "filter" not in said):
                    check(f"{language}: with no file holding a run of {n} "
                          f"lines, the refusal says so", False, str(said))
                continue
            if holding < len(names):
                short.append((language, n, holding, len(names)))
            got = _refused(lambda: CL.runs(1, n, "runs/floor", seed_value=3,
                                           language=language), Exception)
            if got is not None:
                check(f"{language}: a run of {n} lines is drawn with no "
                      f"filter ({holding} of {len(names)} files hold one)",
                      False, str(got))
    check("a run with no filter is drawn in every language and length some "
          "file holds, and some language has a file too short for a length "
          "that others hold", bool(short), str(short[:4]))
    check("some language holds no run of some length on rows running, and "
          "its refusal says that and not 'widen the filter'", bool(none),
          str(none[:4]))
    language, n, holding, _ = short[0]
    keep = sorted(n_ for n_ in sorted(CL.pool(language=language))
                  if CL._runs_of(n_, n, False))[0]
    kept_lines = set(CL.pool(language=language)[keep])
    said = _refused(lambda: CL.runs(
        1, n, "runs/floor-narrow", seed_value=3, language=language,
        where=lambda ls: ls[0] in kept_lines),
        CL.PoolTooSmall) if holding > 1 else "one file"
    check(f"{language}: a filter that keeps the runs of fewer files than "
          f"the {holding} that hold a run of {n} is still refused",
          said is not None, str(said))
    # NO TWO RUNS OF ONE CALL SHARE A LINE.
    small = next(l for l in CL.languages()
                 if len(CL.pool(language=l)) == 1)
    name = sorted(CL.pool(language=small))[0]
    # Runs of two, a hundred of them from one file: its runs of two
    # overlap one another (three to a four-line stanza), so a draw that
    # did not pass over an overlapping run would share rows at once.
    overlapping = sum(1 for a, b in zip(CL._runs_of(name, 2, False),
                                        CL._runs_of(name, 2, False)[1:])
                      if b[0] <= a[3])
    several = CL.runs(100, 2, "runs/apart", seed_value=3, language=small)
    spans = sorted((r["row"], r["row"] + 1) for r in several)
    check(f"{small}: a hundred runs of two from its one file share no row, "
          f"though {overlapping} neighbouring runs of the file overlap",
          len(several) == 100 and overlapping > 50
          and all(a[1] < b[0] for a, b in zip(spans, spans[1:])),
          str(spans[:4]))
    for language in (l for l in CL.languages() if l != "eng"):
        for seed in (1, 2, 3):
            try:
                drawn = CL.runs(14, 4, "runs/apart-all", seed_value=seed,
                                language=language)
            except CL.PoolTooSmall:
                continue
            by_file = {}
            for r in drawn:
                by_file.setdefault(r["file"], []).append(r["row"])
            if any(abs(a - b) < 4 for rows in by_file.values()
                   for i, a in enumerate(rows) for b in rows[i + 1:]):
                check(f"{language}, seed {seed}: fourteen runs of four "
                      f"share no row", False, str(by_file))
    lines = len(CL.pool(language=small)[name])
    said = _refused(lambda: CL.runs(lines // 4 + 1, 4, "runs/apart",
                                    seed_value=3, language=small),
                    CL.PoolTooSmall)
    check(f"{small}: more runs of four than its {lines} lines can hold "
          f"apart are refused, never made up with a line drawn twice",
          said is not None and "share no line" in said, str(said))
    for seed in range(6):
        many = CL.runs(40, 4, "runs/apart-eng", seed_value=seed)
        by_file = {}
        for r in many:
            by_file.setdefault(r["file"], []).append(r["row"])
        if any(abs(a - b) < 4 for rows in by_file.values()
               for i, a in enumerate(rows) for b in rows[i + 1:]):
            check(f"seed {seed}: forty English runs share no row", False,
                  str(by_file))
    across = CL.runs(3, 4, "runs/across", seed_value=3, across_stanzas=True)
    check("with across_stanzas a run may span more rows than it has lines, "
          "and still names its first row",
          all(rows_of(r["file"])[r["row"] - 1].strip() == r["lines"][0]
              for r in across))


def test_keyed_pairs_use_the_callers_key_and_refuse_a_key_that_says_nothing():
    """draw_keyed_pairs pairs lines by the caller's own key, and refuses a key that pairs everything or nothing."""
    from quality import corpus_lines as CL
    other = next(l for l in CL.languages()
                 if l != "eng" and len(CL.pool(language=l)) >= 5)

    def ending(line):
        # The caller's reading: the last two letters of the line's last
        # run of letters. A stand-in for a test's own key; not a rhyme.
        letters = [c for c in line.lower() if c.isalpha()]
        return "".join(letters[-2:]) if len(letters) >= 2 else None

    for language in (other, "eng"):
        pool = CL.pool(language=language)
        files_of = {}
        for name, ls in pool.items():
            for l in ls:
                files_of.setdefault(l, set()).add(name)
        pairs = CL.draw_keyed_pairs(8, "keyed/draw", ending, seed_value=5,
                                    language=language)
        check(f"{language}: each pair is two different lines the key reads "
              f"alike, held by two different files",
              len(pairs) == 8 and all(
                  a != b and ending(a) == ending(b) is not None
                  and len(files_of[a] | files_of[b]) >= 2 for a, b in pairs),
              str([(ending(a), ending(b)) for a, b in pairs]))
        check(f"{language}: the same seed and tag draw the same pairs",
              pairs == CL.draw_keyed_pairs(8, "keyed/draw", ending,
                                           seed_value=5, language=language))
    for why, key, words in (
            ("gives every line the same key", lambda l: 1, "same key"),
            ("gives every line a key of its own", lambda l: l, "of its own"),
            ("gives no line a key", lambda l: None, "no line")):
        said = _refused(lambda: CL.draw_keyed_pairs(
            1, "keyed/refuse", key, seed_value=5, language=other), ValueError)
        check(f"a key that {why} is refused, and the refusal says so",
              said is not None and words in said, str(said))
    first = sorted(CL.pool(language=other))[0]
    only = set(CL.pool(language=other)[first])
    said = _refused(lambda: CL.draw_keyed_pairs(
        1, "keyed/narrow", ending, where=lambda l: l in only, seed_value=5,
        language=other), CL.PoolTooSmall)
    check("a pool of one file has no pair from two files and is refused "
          "as a pool too small",
          said is not None and "span 0 of" in said, str(said))
    said = _refused(lambda: CL.draw_keyed_pairs(
        1, "keyed/narrow", ending, where=lambda l: l in only, seed_value=5,
        min_files=0, language=other), CL.PoolTooSmall)
    check("and is refused the same way when the floor is given as 0 (it "
          "crashed on an empty list in this change's first version)",
          said is not None, str(said))


def test_the_draw_recorder_sees_every_draw_and_every_refusal():
    """quality/draw_record.py records each kind of draw and each refusal, names the tool it wrapped, and its compare never calls nothing "the same"."""
    # The recorder is how a change to the drawing tool is shown to move no
    # line. It is only worth that if it sees every draw. A stand-in test
    # file makes one call of each kind (it holds names and no line), the
    # recorder runs it in its own process, and the record is read here.
    import hashlib
    import json
    import re
    import subprocess
    import tempfile
    from quality import corpus_lines as CL
    tool = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "draw_record.py")
    other = next(l for l in CL.languages() if l != "eng")
    stand_in = (
        "from quality import corpus_lines as CL\n"
        "if __name__ == '__main__':\n"
        "    CL.lines(2, 'stand-in/lines')\n"
        f"    CL.draw(1, 'stand-in/other', language={other!r})\n"
        f"    CL.lines(1, 'stand-in/other-lines', language={other!r})\n"
        "    CL.runs(1, 2, 'stand-in/runs')\n"
        "    CL.run(2, 'stand-in/run')\n"
        "    CL.draw_keyed_pairs(1, 'stand-in/keyed', lambda l:\n"
        "                        l[-2:].lower() if len(l) > 3 else None)\n"
        "    CL.draw_pairs(1, 'stand-in/pairs')\n"
        "    word = CL.draw_words(1, 'stand-in/words')[0]['word']\n"
        "    CL.draw_word_pairs(1, 'stand-in/word-pairs')\n"
        "    CL.nonword('stand-in/nonword')\n"
        "    CL.lines(1, 'stand-in/built/' + word)\n"
        "    try:\n"
        "        CL.draw(1, 'stand-in/refused', where=lambda l: False)\n"
        "    except CL.PoolTooSmall:\n"
        "        pass\n")
    want = ["draw", "draw", "draw", "runs", "runs", "draw_keyed_pairs",
            "draw_pairs", "draw_words", "draw_word_pairs", "nonword", "draw",
            "draw"]

    def run(*args):
        return subprocess.run([sys.executable, tool, *args], text=True,
                              capture_output=True)

    with tempfile.TemporaryDirectory() as directory:
        path = os.path.join(directory, "stand_in.py")
        with open(path, "w", encoding="utf-8") as f:
            f.write(stand_in)
        done = run("--seeds=1-2", path)
        try:
            record = json.loads(done.stdout)
        except ValueError:
            check("the recorder prints one record for the stand-in file",
                  False, (done.stdout + done.stderr)[-400:])
            return
        calls = record["calls"]
        check("the recorder sees every kind of draw, the new ones and a "
              "draw of another language through lines() among them",
              [c["fn"] for c in calls] == want and record["ended"]
              == "ran to its end", str([c["fn"] for c in calls]))
        check("a refused draw is recorded, with the class of its refusal, "
              "at the run's seed and at each other seed",
              calls[-1]["drawn"].startswith("raises PoolTooSmall ")
              and all(v.startswith("raises PoolTooSmall ")
                      for v in calls[-1]["at_seeds"].values())
              and sorted(calls[-1]["at_seeds"]) == ["1", "2"],
              str(calls[-1]))
        check("a draw that is made is recorded as a hash, never as text",
              all(re.fullmatch(r"[0-9a-f]{16}", c["drawn"])
                  for c in calls[:-1]), str([c["drawn"] for c in calls]))
        built = calls[-2]["args"]["tag"]
        check("a part of a tag built from a drawn word is written as a "
              "hash; the parts the file writes out are kept",
              re.fullmatch(r"stand-in/built/<[0-9a-f]{8}>", built)
              is not None and calls[0]["args"]["tag"] == "stand-in/lines",
              built)
        with open(os.path.join(os.path.dirname(tool), "corpus_lines.py"),
                  "rb") as f:
            sha = hashlib.sha256(f.read()).hexdigest()
        check("the record names the corpus_lines.py it wrapped",
              record.get("tool_sha256") == sha, str(record.get("tool_sha256")))

        def saved(name, value):
            out = os.path.join(directory, name)
            with open(out, "w", encoding="utf-8") as f:
                json.dump(value, f)
            return out
        whole = saved("whole.json", record)
        same = run("--compare", whole, whole)
        check("a record compared with itself is the same, and the compare "
              "says both sides were made with one tool",
              same.returncode == 0 and "ON BOTH SIDES" in same.stdout
              and "12 compared" in same.stdout, same.stdout[-300:])
        other_tool = saved("other_tool.json",
                           dict(record, tool_sha256="0" * 64))
        told = run("--compare", whole, other_tool)
        check("with two tools, the compare prints both",
              told.returncode == 0 and sha[:12] in told.stdout
              and "000000000000" in told.stdout, told.stdout[-300:])
        fewer = saved("fewer.json", dict(record, calls=calls[:3] + calls[4:]))
        lost = run("--compare", whole, fewer)
        check("a draw that is no longer made is a difference, named with "
              "its function and tag",
              lost.returncode == 1 and "made before only" in lost.stdout
              and "runs" in lost.stdout, lost.stdout[-300:])
        moved = saved("moved.json", dict(record, calls=[
            dict(c, drawn="f" * 16) if n == 6 else c
            for n, c in enumerate(calls)]))
        differs = run("--compare", whole, moved)
        check("a draw whose hash differs is a difference at the run's seed",
              differs.returncode == 1 and "differs at the run's seed"
              in differs.stdout, differs.stdout[-300:])
        refused = saved("refused.json", dict(record, calls=calls[:-1] + [
            dict(calls[-1], drawn="raises ValueError " + "0" * 16)]))
        changed = run("--compare", whole, refused)
        check("a refusal that changes its class is a difference",
              changed.returncode == 1, changed.stdout[-300:])
        seeds = saved("seeds.json", dict(record, seeds=[1, 2, 3]))
        uneven = run("--compare", whole, seeds)
        check("records made at different seeds are refused as a difference",
              uneven.returncode == 1 and "different seeds" in uneven.stdout,
              uneven.stdout[-300:])
        nothing = saved("nothing.json", dict(record, calls=[]))
        empty = run("--compare", nothing, nothing)
        check("two records with no draw are NOTHING COMPARED, never 'the "
              "same'", empty.returncode == 2 and "NOTHING WAS COMPARED"
              in empty.stdout and "is the same" not in empty.stdout,
              empty.stdout[-300:])
        for side in ("before", "after"):
            os.mkdir(os.path.join(directory, side))
            for name, value in (("a.json", record),
                                ("b.json", dict(record, calls=[]))):
                saved(os.path.join(side, name), value)
        both = run("--compare", os.path.join(directory, "before"),
                   os.path.join(directory, "after"))
        check("a directory compare counts a record with no draw apart "
              "from the ones that are the same",
              both.returncode == 0 and "1 the same, 0 differ, 1 hold no "
              "draw" in both.stdout and "NOTHING COMPARED" in both.stdout,
              both.stdout[-300:])


def test_an_empty_pool_is_refused_whatever_the_floor():
    """An English draw from a pool that holds nothing raises PoolTooSmall,
    even with min_files=0 (fix pass, 2026-12-07): `draw` and `lines`
    sampled nothing for ever, `draw_pairs` likewise, and `draw_word_pairs`
    raised IndexError. Run in a child process with a time limit, so a draw
    that loops fails here instead of hanging the file."""
    import json
    import subprocess
    code = (
        "import json, sys\n"
        "from quality import corpus_lines as CL\n"
        "none = lambda x: False\n"
        "calls = {\n"
        " 'draw_words': lambda: CL.draw_words(1, 'audit/empty', none,"
        " min_files=0),\n"
        " 'runs': lambda: CL.runs(1, 2, 'audit/empty', none, min_files=0),\n"
        " 'draw_word_pairs': lambda: CL.draw_word_pairs(1, 'audit/empty',"
        " 'rhyme', none, min_files=0),\n"
        " 'draw_pairs': lambda: CL.draw_pairs(1, 'audit/empty', 'rhyme',"
        " none, min_files=0),\n"
        " 'lines': lambda: CL.lines(1, 'audit/empty', none, min_files=0),\n"
        " 'draw': lambda: CL.draw(1, 'audit/empty', none, min_files=0),\n"
        "}\n"
        "for name, call in calls.items():\n"
        "    try:\n"
        "        call(); got = 'returned'\n"
        "    except CL.PoolTooSmall:\n"
        "        got = 'PoolTooSmall'\n"
        "    except Exception as e:\n"
        "        got = type(e).__name__\n"
        "    print(json.dumps([name, got]), flush=True)\n")
    try:
        out = subprocess.run([sys.executable, "-c", code],
                             cwd=os.path.join(os.path.dirname(
                                 os.path.abspath(__file__)), ".."),
                             capture_output=True, text=True,
                             timeout=300).stdout
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode() if isinstance(e.stdout, bytes) else (
            e.stdout or "")
    got = dict(json.loads(l) for l in out.splitlines() if l.startswith("["))
    for name in ("draw", "lines", "draw_words", "draw_pairs",
                 "draw_word_pairs", "runs"):
        check("%s from an empty pool with min_files=0 raises PoolTooSmall"
              % name, got.get(name) == "PoolTooSmall",
              "got %s" % got.get(name, "nothing: the draw did not return "
                                         "within the time limit"))


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        print("\n%s" % t.__name__)
        doc = (t.__doc__ or "").strip().split("\n")[0]
        if doc:
            print("  %s" % doc)
        t()
    print("\n" + "-" * 74)
    if FAILURES:
        print("FAILED: %d" % len(FAILURES))
        for f in FAILURES:
            print("   %s" % f)
        return 1
    print("all pins hold")
    return 0


if __name__ == "__main__":
    sys.exit(main())
