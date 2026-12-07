#!/usr/bin/env python3
"""ONE-LINE WITNESSES FOR THE INTRA-LINE FIGURES — the census's second evidence route.

WHY THIS FILE EXISTS. `quality/schema_census.py` gives a schema semantic
evidence only through `schema_witnesses.DRAWABLE_EXHIBITS`, graded by `Reviser.grade`
over a declared mandate. That route is a PAIR route: a mandate group is a set
of lines, and `slots.mandate` REFUSES a within-line binding by name (it points
at `quality/figures.py`). So the schemas whose every placement is
intra-line (`figures.intra_line_schemas()`, 20 today) could never earn
evidence there, and all but `paroemion` sat `unvalidated` for a reason that
was not about them at all. (21 when this file was written: `broken rhyme`
left the roster 2026-09-25, when `a_is_split_token` stopped counting as an
intra-line placement — its partner is on the next line, so it is graded on
the pair route now.)

THE ROUTE IS THE ONE THAT READS THEM. Each exhibit is graded by
`figures.line_figures` — the per-line reader over `relations.realise` +
`relations.assemble`, which is the only code in the harness that reports a
same-line figure. NOTHING HERE RE-IMPLEMENTS A SCHEMA (doctrine 1), and
NOTHING HERE SUPPLIES A COORDINATE THE ROUTE DOES NOT SUPPLY ITSELF. Until
2026-09-25 `lifts` was the one exception — `figures.line_figures` called
`search_caesura` and not `search_lifts`, so the two lift schemas refused and
the Old Norse exhibit declared `supply=("lifts",)`. The route supplies both
frames now, so no exhibit declares a supply; `grade`'s `supply` hook is kept
for the next coordinate the route lacks, and adding one needs a finding.
ONE DECLARATION IS NOT A SUPPLY (2026-09-25, review of #396): a 平仄 template
is the FORM's and no route can compute it, so the `平仄 tonal template`
exhibit declares the SOURCED table (`DECLARERS` -> `quality/sourced_tables.py`)
and nothing else may be declared. That exhibit is also the one that is not a
single line: the template is indexed by line, so its witness is the whole
quatrain and it is read with `whole=True`.

PRODUCTION DOES NOT CALL THIS ROUTE. `Reviser.grade` / `revise.py` never import
`figures`; the `recover.py` and `schemes.py` sites only NAME it in a refusal.
So a `witness_and_contrast` here certifies the figures reader, and says
nothing about a revision loop honouring the figure. Recorded, not fixed.

WHAT EARNS `witness_and_contrast`. The witness line is found to carry the
figure AND the contrast line is found not to, both on the route, both
definite (a refusal is `None`, never `False` — doctrine 20). Anything else is
`unvalidated` with the exact verdicts in the blocker.

THE WITNESS IS CHOSEN BY THE TRADITION'S DEFINITION, NEVER BY THE GRADER.
Every witness below was picked from a cited public-domain text (one exception:
sain drosgl quotes ONE attributed line from an in-copyright edition, never
staged) on the strength of the figure's own description (RHYME_CANON / the cited index) and only then
graded. A witness the grader misses STAYS: swapping it for one the grader
happens to find would be tuning the exhibit to the gate, which is doctrine
58's trade in a different coordinate. A miss is a FINDING and is written into
FINDINGS with the verdicts it was measured at, so `test_figure_exhibits.py`
fails the day the grader moves and the prose goes stale (doctrine 17).

A CONTRAST IS A NEGATIVE CONTROL, NOT EVIDENCE OF A TRADITION. Where a
contrast is a constructed minimal edit of the witness it is labelled
`constructed` (doctrine 94); where a real line serves, it is cited. Doctrine
94's other half is why a contrast exists at all: a positive-case suite cannot
find a rule that is too generous.

PHONOLOGY IS THE TRADITION'S. Each exhibit names the registry `Tradition`
row it grades, and the exhibit's language must be that row's `lang` —
enforced by the test. Where no declared tradition has a phonology in
`quality/phonology/` the schema gets NO exhibit and a NO_EXHIBIT reason;
English is never substituted.

Run: python3 quality/figure_exhibits.py        # per-schema verdict table
"""

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from quality import figures as F                            # noqa: E402
from quality.corpus_lines import cite                       # noqa: E402
from quality import relations as R                          # noqa: E402
from quality.phonology import get as get_phonology          # noqa: E402
from quality import sourced_tables as _ST                   # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

EVIDENCE = ("FIGURE_EXHIBITS through quality/figures.line_figures "
            "(relations.realise + assemble, the intra-line reader)")

_CYWYDD = "corpus/song/cym_cynghanedd_llywelyn_goch_cywydd.txt"
#: The same file as `corpus_lines.cite` names it, under `corpus/`.
_CYWYDD_ROWS = _CYWYDD[len("corpus/"):]
#: The other files a row below is read from, as `cite` names them.
_SHAKESPEARE = "song/eng_oxford_william_shakespeare.txt"
_MELVILLE = "song/eng_american_herman_melville.txt"
_CARROLL = "song/eng_british_lewis_carroll.txt"
_SOUTHEY = "song/eng_pah_robert_southey.txt"
_POE = "song/eng_american_edgar_allan_poe.txt"
_KALEVALA = "fin_kalevala.txt"
_HOFUDLAUSN = "song/non_egils_saga_hofudlausn.txt"
_HOBBY = "song/eng_american_a_m_hobby.txt"
_SONATORREK = "song/non_egils_saga_sonatorrek_arinbjarnarkvida.txt"
_LAUSAVISUR = "song/non_egils_saga_lausavisur.txt"
_MYNYDDOG = "song/cym_song_mynyddog.txt"

#: A word as a constructed contrast counts them: a run of letters, with an
#: inner apostrophe or hyphen kept inside it.
_TOKEN = re.compile(r"[^\W\d_]+(?:['’-][^\W\d_]+)*")


def _word(path, row, digest, place):
    """-> word `place` (0-based) of the cited row. The row is read by
    `cite`, so the word moves with its row or fails by name."""
    return _TOKEN.findall(cite(path, row, digest))[place]


def _swap(line, *swaps):
    """-> `line` with word `place` replaced by `word`, for each (place,
    word); everything between the words is the line's own. A CONSTRUCTED
    CONTRAST IS BUILT, NOT TYPED: the witness is a cited row, each
    replacement word is a word of another cited row, and the one typed
    thing is which place gets which."""
    spans = [m.span() for m in _TOKEN.finditer(line)]
    for place, word in sorted(swaps, reverse=True):
        a, b = spans[place]
        line = line[:a] + word + line[b:]
    return line
_CYWYDD_CITE = ("Llywelyn Goch ap Meurig Hen, 'Marwnad Lleucu Llwyd' "
                "(14th c.), 1862 Llanidloes printing of Evans's Specimens")
_WELSH_BASIS = ("classified by this session against the cited index's own "
                "description, not quoted from a handbook's worked example "
                "(project basis, stated so it is not read as external)")

#: name -> exhibit. `witness` / `contrast` are (lines, cite). `cite` is either
#: ("file", (line_no, ...)) — and the test checks the text is VERBATIM those
#: lines of that repo file — or ("constructed", how). Since 2026-12-07 a
#: line with a file cite is not typed here: it is READ from that row by
#: `corpus_lines.cite(path, row, digest)`, so a corpus edit that moves or
#: changes the row fails by name. A `constructed` line is not typed either:
#: it is BUILT by `_swap` from the witness's cited row and one word of
#: another cited row per replaced place, so the only typed thing in it is
#: which place takes which word. Two exhibits still hold typed text and say
#: so where they stand: the one quoted Welsh line (it waits on the owner's
#: word), and the 平仄 quatrain, which lives in `sourced_tables.py`.
#: `tradition` is the registry Tradition row whose language grades it.
FIGURE_EXHIBITS = {
    "alliteration": {
        "lang": "eng", "tradition": "English alliteration",
        "witness": ([cite(_SHAKESPEARE, 186, "d39c77e012")],
                    ("corpus/song/eng_oxford_william_shakespeare.txt", (186,)),
                    "Shakespeare, The Tempest I.ii (Ariel's song), Oxford Book "
                    "of English Verse printing: f- on four words"),
        # A REAL line with no alliteration: the next row of the same song.
        # The rule it was chosen by is this file's, not the grader's: every
        # word of the row is in the pronouncing dictionary and no two words
        # begin with one sound, under any listed reading.
        "contrast": ([cite(_SHAKESPEARE, 187, "ee14d35937")],
                     ("corpus/song/eng_oxford_william_shakespeare.txt", (187,)),
                     "Shakespeare, the next row of the same song: no two "
                     "words begin with one sound"),
    },
    "epanalepsis": {
        "lang": "eng", "tradition": "English epanalepsis",
        "witness": ([cite(_MELVILLE, 115, "d8f0e03884")],
                    ("corpus/song/eng_american_herman_melville.txt", (115,)),
                    "Melville, 'Stonewall Jackson': the line opens and closes "
                    "on one word"),
        "contrast": ([_swap(cite(_MELVILLE, 115, "d8f0e03884"),
                            (7, _word(_MELVILLE, 341, "ed1ac2772d", 4)))],
                     ("constructed", "the witness with its last word "
                      "replaced by word 4 of row 341 of the same file"), ""),
    },
    "exact reduplication": {
        "lang": "eng", "tradition": "English exact reduplication",
        "witness": ([cite(_CARROLL, 2478, "a6cecfc263")],
                    ("corpus/song/eng_british_lewis_carroll.txt", (2478,)),
                    "Carroll, 'Melancholetta': the row's last word is a "
                    "compound whose two halves are identical"),
        # A REAL reduplication that is not EXACT: the onsets differ. The two
        # reduplication exhibits are each other's contrast on purpose — the
        # pair isolates the one channel (onset) that separates the schemas.
        "contrast": ([cite(_SOUTHEY, 299, "5552cec438")],
                     ("corpus/song/eng_pah_robert_southey.txt", (299,)),
                     "Southey, 'The Cataract of Lodore': onsets differ"),
    },
    "rhyming reduplication": {
        "lang": "eng", "tradition": "English rhyming reduplication",
        "witness": ([cite(_SOUTHEY, 299, "5552cec438")],
                    ("corpus/song/eng_pah_robert_southey.txt", (299,)),
                    "Southey, 'The Cataract of Lodore': the row is one "
                    "compound, its halves rhyming on differing onsets"),
        "contrast": ([cite(_CARROLL, 2478, "a6cecfc263")],
                     ("corpus/song/eng_british_lewis_carroll.txt", (2478,)),
                     "Carroll: exact, so the onsets AGREE and it is not "
                     "rhyming reduplication"),
    },
    "ablaut reduplication": {
        "lang": "eng", "tradition": "English ablaut reduplication",
        "witness": ([cite(_SHAKESPEARE, 195, "9152d21729")],
                    ("corpus/song/eng_oxford_william_shakespeare.txt", (195,)),
                    "Shakespeare, The Tempest I.ii (Ariel's song): the I-before-"
                    "O order R13 names"),
        "contrast": ([cite(_CARROLL, 2478, "a6cecfc263")],
                     ("corpus/song/eng_british_lewis_carroll.txt", (2478,)),
                     "Carroll: a reduplication with NO vowel change (OW ~ "
                     "OW), so no I>A>O step. The forbidden REVERSED order "
                     "cannot be the contrast on this route: a compound in "
                     "the reversed order is one unreadable token to the eng "
                     "reader, so it grades None, not False"),
    },
    "leonine rhyme": {
        "lang": "eng", "tradition": "English leonine rhyme",
        "witness": ([cite(_POE, 16, "0ab06b3d35")],
                    ("corpus/song/eng_american_edgar_allan_poe.txt", (16,)),
                    "Poe, 'The Raven' l.1: word 4 (counted from 0) at the "
                    "caesura rhymes with word 10 at the line end"),
        "contrast": ([_swap(cite(_POE, 16, "0ab06b3d35"),
                            (10, _word(_HOBBY, 26, "7c1b825646", 7)))],
                     ("constructed", "the witness with the line-end word "
                      "replaced by word 7 of a row of another poet's file"),
                     ""),
    },
    "Kalevala alliteration (strong)": {
        "lang": "fin", "tradition": "Finnish Kalevala vahva alkusointu",
        "witness": ([cite(_KALEVALA, 696, "33897c5284")],
                    ("corpus/fin_kalevala.txt", (696,)),
                    "Kalevala (Lönnrot 1849): va-/va- — consonant AND vowel "
                    "agree, the strong grade (R14)"),
        "contrast": ([cite(_KALEVALA, 3, "beda789fcb")],
                     ("corpus/fin_kalevala.txt", (3,)),
                     "Kalevala I: lä-/lau- — consonant agrees, vowel does "
                     "not: weak only"),
    },
    "Kalevala alliteration (weak)": {
        "lang": "fin", "tradition": "Finnish Kalevala heikko alkusointu",
        "witness": ([cite(_KALEVALA, 3, "beda789fcb")],
                    ("corpus/fin_kalevala.txt", (3,)),
                    "Kalevala I: l-/l- with differing vowels (R29)"),
        "contrast": ([cite(_KALEVALA, 23, "eb077ac33a")],
                     ("corpus/fin_kalevala.txt", (23,)),
                     "Kalevala I: l-/h-, no alliteration, no compound"),
    },
    "alliterative long line": {
        "lang": "non", "tradition": "Old Norse stuðlar / höfuðstafr",
        "witness": ([" ".join((cite(_HOFUDLAUSN, 38, "24233a0f62"),
                               cite(_HOFUDLAUSN, 39, "48fc657ccb")))],
                    ("joined", ("corpus/song/non_egils_saga_hofudlausn.txt",
                                (38, 39))),
                    "Egill, Höfuðlausn st.1 ll.1-2 (sagadb): the two printed "
                    "half-lines joined into the long line they form — the "
                    "join is this exhibit's, disclosed; V- stuðlar + "
                    "höfuðstafr"),
        "contrast": ([_swap(" ".join((cite(_HOFUDLAUSN, 38, "24233a0f62"),
                               cite(_HOFUDLAUSN, 39, "48fc657ccb"))),
                            (0, _word(_SONATORREK, 363, "1977a2b8dc", 0).capitalize()),
                            (3, _word(_HOFUDLAUSN, 165, "00589d15a7", 2)),
                            (6, _word(_LAUSAVISUR, 232, "18a259c303", 2)))],
                     ("constructed", "the witness with the three v- staves "
                      "replaced, each by a word of another staged saga verse "
                      "(h-, s-, þ-): no two STAVES agree"), ""),
    },
    "cynghanedd groes": {
        "lang": "cym", "tradition": "Welsh cynghanedd groes / cyfatebiaeth gytsain",
        "witness": ([cite(_CYWYDD_ROWS, 43, "3ee84208dd")],
                    (_CYWYDD, (43,)),
                    _CYWYDD_CITE + " l.2: the line divides after word 2 "
                    "(counted from 0); "
                    "ll-m-f answered by ll-m-f before the accented vowels; "
                    + _WELSH_BASIS),
        "contrast": ([_swap(cite(_CYWYDD_ROWS, 43, "3ee84208dd"),
                            (3, _word(_MYNYDDOG, 2948, "b3b72f40e2", 4)))],
                     ("constructed", "word 3 replaced by a word of a staged "
                      "Welsh song: the answering ll broken"),
                     ""),
    },
    "cynghanedd sain": {
        "lang": "cym", "tradition": "Welsh cynghanedd sain",
        "witness": ([cite(_CYWYDD_ROWS, 59, "b28f8a73a8")],
                    (_CYWYDD, (59,)),
                    _CYWYDD_CITE + ": words 1 and 2 (counted from 0) "
                    "odl, words 2 and 4 "
                    "gl- cytseinedd (C8); " + _WELSH_BASIS),
        "contrast": ([_swap(cite(_CYWYDD_ROWS, 59, "b28f8a73a8"),
                            (4, _word(_MYNYDDOG, 747, "10ed4c906c", 8)))],
                     ("constructed", "word 4 replaced by a word of a staged "
                      "Welsh song: the odl kept, the "
                      "alliterating third member removed"), ""),
    },
    "cynghanedd sain drosgl": {
        "lang": "cym", "tradition": "Welsh cynghanedd sain drosgl",
        # -- STILL TYPED, and it waits on the owner's word. This ONE line of
        # Guto'r Glyn is not in the collection (the edition's text is
        # editorial copyright, so it was quoted, never staged), and the note
        # below quotes its words and one manuscript variant. Nothing sung
        # may be typed here; the line stays only until the owner says
        # whether it is staged, replaced or dropped. Nothing new may read it.
        "witness": (["Y marchog dyledog daid"],
                    ("quoted", "Guto'r Glyn, 'Moliant i Syr Rhisiart Gethin' "
                     "l.11, ed. Barry J. Lewis, Gwaith Guto'r Glyn (CAWCS, "
                     "gutorglyn.net), poem 1; read from the TEI source "
                     "mirrored at github.com/casglur/django-gutorglyn-2 "
                     "(SDPublisher/gutorglyn/texts/guto001.xml @cae45bdf). "
                     "Not a staged file: the edition's text is editorial "
                     "copyright, so ONE line is quoted, never staged"),
                    "THE EDITOR'S classification, not this session's: the "
                    "note to l.11 says both manuscript readings (`dyledog "
                    "daid` / `blodeuog blaid`) are acceptable 'o ran y mesur "
                    "a'r gynghanedd' and give 'sain drosgl'. marchog ~ "
                    "dyledog odl; dyledog, stressed on -le-, answered on its "
                    "word-initial d- by daid"),
        "contrast": ([cite(_CYWYDD_ROWS, 59, "b28f8a73a8")],
                     (_CYWYDD, (59,)),
                     _CYWYDD_CITE + ": plain sain (this file's own sain "
                     "witness) — the middle word (word 2) is a monosyllable, "
                     "so word start and stress coincide and nothing is "
                     "relocated. The route finds drosgl on 9 of the "
                     "cywydd's 108 lines (CYWYDD_COUNTS); none is claimed, "
                     "because the grader found them, and the 9 is inflated "
                     "by the phonology, not the rule: at least 5 (ll.15, 32, "
                     "56, 64, 68) are cym syllabifying consonantal w as a "
                     "vowel (four words there are read as "
                     "three syllables stressed on the glide) and l.20 is two "
                     "absent onsets agreeing"),
    },
    "cynghanedd sain gadwynog": {
        "lang": "cym", "tradition": "Welsh cynghanedd sain gadwynog",
        "witness": ([cite(_CYWYDD_ROWS, 57, "66dafa07da")],
                    (_CYWYDD, (57,)),
                    _CYWYDD_CITE + ": words 2 and 4 (counted from 0) odl "
                    "(1st,3rd members), words 3 and 5 "
                    "h- (2nd,4th) — the interleaved chain of C9; "
                    + _WELSH_BASIS),
        # A REAL sain line that is not chained: the plain-sain witness above.
        "contrast": ([cite(_CYWYDD_ROWS, 59, "b28f8a73a8")],
                     (_CYWYDD, (59,)),
                     "plain sain, no interleaving"),
    },
    "cynghanedd lusg": {
        "lang": "cym", "tradition": "Welsh cynghanedd lusg",
        "witness": ([cite(_CYWYDD_ROWS, 142, "fd9768d398")],
                    (_CYWYDD, (142,)),
                    _CYWYDD_CITE + ": word 3 (counted from 0) rhymes with "
                    "the accented penult "
                    "of the final word (C13); " + _WELSH_BASIS),
        "contrast": ([_swap(cite(_CYWYDD_ROWS, 142, "fd9768d398"),
                            (3, _word(_CYWYDD_ROWS, 83, "e11b8bcd91", 4)))],
                     ("constructed", "word 3 replaced by word 4 of row 83 "
                      "of the same file: the rhyme on the penult "
                      "removed"), ""),
    },
    # THE ONE EXHIBIT THAT DECLARES A TABLE (2026-09-25, review of #396).
    # A 平仄 template is the FORM's and arrives only by declaration, so the
    # route answers nothing until one is declared; `declare` names the
    # SOURCED table (`quality/sourced_tables.py`, Wang Li's 五絕 仄起 首句
    # 不入韻, the one form whose licences were read) and never a pattern
    # typed here. The template is indexed by line, so the exhibit is the
    # whole quatrain, and `whole` makes it answer for the poem: True only if
    # EVERY line holds, False only if none does, None for a mixed read.
    "平仄 tonal template": {
        "lang": "ltc", "tradition": "Chinese 平仄",
        "declare": ("tonal_template", _ST.TONAL_FORM),
        "whole": True,
        "witness": (list(_ST.TONAL_WITNESS),
                    ("quoted", "王之渙 登鸛雀樓, all four lines (Tang, public "
                     "domain); not a staged file, so not checked verbatim"),
                    "a 五絕 仄起 首句不入韻: every line fits Wang Li's pattern, "
                    "and 更 (a 多音字 split 平/仄) falls on a slot the source "
                    "marks free"),
        "contrast": (list(_ST.TONAL_CONTRAST),
                     ("constructed", "the witness with each couplet's two "
                      "lines swapped: the same twenty characters and tone "
                      "readings, and 對 puts each line's opposite in its "
                      "slot"), ""),
    },
}


#: Schemas with NO exhibit, and why. Each reason names what would lift it.
NO_EXHIBIT = {
    "fourth lift must not alliterate":
        "no honest phonology for any declared tradition: Old English (ang) "
        "has no module in quality/phonology/; Welsh bai rhy debyg (C36) is a "
        "vowel-DIFFERENCE fault this lift/onset shape does not encode; the "
        "Chinese 撞韻 row is a rhyme-class rule, not a lift rule. Grading it "
        "under non or eng would be substituting a tradition the registry "
        "does not declare",
    "cynghanedd draws":
        "no witness this session can classify: draws needs the unanswered "
        "bridge located, and the cywydd's candidates were not separable from "
        "groes/o gyswllt without a handbook's worked example (none staged)",
    "cynghanedd groes o gyswllt":
        "no witness: C3 is `self_doubt=yes` and cites a WebSearch summary "
        "only; no staged handbook example of a split inside a cluster",
    "cynghanedd sain lafarog":
        "no witness this session can classify with confidence: C10's zero-"
        "onset pivot versus a vowel-initial word whose consonants are still "
        "answered (cywydd l.43, its last two words, th-r | th-r) is exactly "
        "the distinction a handbook example would settle, and none is staged",
}

#: FINDINGS — the grader, not the exhibit, is wrong (or cannot see). Keyed by
#: schema; `verdicts` is what was MEASURED (witness, contrast) when the text
#: was written. If the live verdicts differ, the census blocker says the
#: finding is STALE instead of quoting it (doctrine 17).
#: ~~`平仄 tonal template`, verdicts (None, None): "the route REFUSES
#: (tonal_template absent) because no sourced 平仄 template is on main ...
#: Lifts when a sourced table lands: declare it in `grade` for this
#: exhibit."~~ LIFTED 2026-09-25: `quality/sourced_tables.py` landed and the
#: exhibit declares it (`declare` above); the row is earned, not a finding.
FINDINGS = {}


#: The declarations an exhibit may make, each a SOURCED table's own
#: declarer. Anything else refuses: a pattern typed into an exhibit would be
#: the census fixture again (doctrine 94).
DECLARERS = {"tonal_template": _ST.declare_regulated_template}


def grade(name, lines, lang, supply=(), declare=None, whole=False):
    """-> (verdict, detail). True/False on the figures route; None = refused.

    One stream per exhibit, built under the exhibit's own phonology, and the
    ONLY extra calls are a declared `supply` the route does not make itself
    and a `declare` of a SOURCED table (`DECLARERS`). `whole` reads the
    exhibit as one text: True iff every line carries the figure, False iff
    none does, None for a mixed read (doctrine 20).
    """
    def build(phon):
        st = R.build_stream(list(lines), phon, declaration={"language": lang})
        if declare is not None:
            kind, arg = declare
            if kind not in DECLARERS:
                raise ValueError(f"no sourced declarer for {kind!r}")
            DECLARERS[kind](st, arg)
        for cap in supply:
            if cap == "lifts":
                R.search_lifts(st)
            else:
                raise ValueError(f"no supplier for {cap!r} — add one only "
                                 f"with a finding that says the route lacks "
                                 f"it")
        return st
    st = build(get_phonology(lang))
    # Standing rule 5: a line the merged readings leave undecided is read
    # again under each whole reading (`figures.line_figures`' `build`).
    rep = F.line_figures(st, names=[name], build=build)
    detail = {"unreadable": [t for _, _, t in st.unreadable]}
    if rep["refused"]:
        detail["refused"] = rep["refused"]
        return None, detail
    # A WORD EVERY WHOLE READING READS WAS READ. The merged stream holds one
    # syllable count per token, so a word whose readings differ in count
    # (`tired` T AY1 ER0 D and T AY1 R D) is left unread there. It is read
    # again under each whole reading; if every reading reads it, it is not
    # unread, and the figure holds on a line if one reading holds it.
    still, more = _read_under_whole_readings(st, name, build)
    if more is not None:
        detail["unreadable"] = still
        for ln, figs in more.items():
            if ln not in rep["lines"]:
                rep["lines"][ln] = figs
    hits = [f for fs in rep["lines"].values() for f in fs if f["schema"] == name]
    detail["instances"] = [(f["a"], f["b"]) for f in hits]
    if whole:
        held = {ln for ln, fs in rep["lines"].items()
                if any(f["schema"] == name for f in fs)}
        detail["lines_held"] = sorted(held)
        if held == set(range(1, len(lines) + 1)):
            return True, detail
        if held or detail["unreadable"]:
            return None, detail
        return False, detail
    if not hits and detail["unreadable"]:
        # No instance on a line with an UNREAD token is not an observed
        # absence: the figure may sit on the word nobody read. Doctrine 20 —
        # this was a False until 2026-09-25, and the ablaut contrast
        # `Dong-ding` (unreadable whole) was passing as a negative on it.
        return None, detail
    return bool(hits), detail


def _read_under_whole_readings(st, name, build):
    """-> (words still unread, {line_no: [Figure...]}) after reading the
    stream's unread tokens under each whole reading of them, or
    (None, None) when there is nothing to read again or a reading cannot be
    pinned. A token stays unread when any whole reading leaves it unread,
    or when its readings are more than `relations.reading_combos` takes."""
    tokens = {(li, ti) for li, ti, _ in st.unreadable}
    if not tokens:
        return None, None
    combos, complete = R.reading_combos(st, tokens)
    if not combos or not complete:
        return None, None
    unread, found = set(), {}
    for combo in combos:
        phon = R.pinned_phonology(st, combo)
        if phon is None:
            return None, None
        s2 = build(phon)
        unread |= {(li, ti) for li, ti, _ in s2.unreadable} & tokens
        got = F.line_figures(s2, names=[name], build=build)
        if got["refused"]:
            return None, None
        for ln, figs in got["lines"].items():
            found.setdefault(ln, [dict(f, readings=R.reading_witness(combo)
                                         + list(f.get("readings", ())))
                                  for f in figs if f["schema"] == name])
    still = [w for li, ti, w in st.unreadable if (li, ti) in unread]
    return still, {ln: figs for ln, figs in found.items() if figs}


def grade_exhibit(name):
    ex = FIGURE_EXHIBITS[name]
    kw = {"supply": ex.get("supply", ()), "declare": ex.get("declare"),
          "whole": ex.get("whole", False)}
    w, wd = grade(name, ex["witness"][0], ex["lang"], **kw)
    c, cd = grade(name, ex["contrast"][0], ex["lang"], **kw)
    return [w, c], {"witness": wd, "contrast": cd}


def semantic_row(name):
    """The census row for an intra-line schema this file covers."""
    if name in NO_EXHIBIT:
        return {"status": "unvalidated", "evidence": EVIDENCE,
                "blocker": "no exhibit: " + NO_EXHIBIT[name]}
    verdicts, _ = grade_exhibit(name)
    ok = verdicts == [True, False]
    row = {"status": "witness_and_contrast" if ok else "unvalidated",
           "verdicts": verdicts, "evidence": EVIDENCE,
           "phonology": FIGURE_EXHIBITS[name]["lang"], "blocker": None}
    if ok:
        return row
    f = FINDINGS.get(name)
    if f and list(f["verdicts"]) == verdicts:
        row["blocker"] = f"FINDING (verdicts {verdicts}): {f['text']}"
    elif f:
        row["blocker"] = (f"recorded finding is STALE — measured "
                          f"{list(f['verdicts'])}, live {verdicts}; "
                          f"re-examine before quoting it (doctrine 17)")
    else:
        row["blocker"] = (f"witness/contrast graded {verdicts}, expected "
                          f"[True, False], and no finding is recorded")
    return row


#: The two cywydd-wide counts the prose above quotes, as (schema, lines with
#: the figure, lines read). Re-derived by `cywydd_counts()` and compared in
#: `test_figure_exhibits.py`, so the sentences cannot outlive the grader
#: (doctrine 48/58: the setting is the whole 108-line cywydd, one stream,
#: `figures.line_figures`, cym).
CYWYDD_COUNTS = {"cynghanedd sain drosgl": (9, 108),
                 "cynghanedd groes": (12, 108)}
#: What those counts were before the 2026-09-25 repairs, kept so the move is
#: visible (doctrine 17): sain drosgl 103 (the bare onset edge, no sain
#: figure), then 1 the same day with the relocation tested on the LAST word
#: — which misread C11 (the canon index's own gwers 8 summary answers the
#: MIDDLE word's onset; its three handbook lines `am na bydd dragywydd dro`,
#: `meibion saethyddion y serch`, `mamaeth tywysogaeth twyll` fail under v1
#: and pass now, independently of the Guto'r Glyn witness) — and groes 0 (the whole skeleton compared, no stress stop). Against
#: the cym module's own `cynghanedd_scan` over the same 108 lines, the route's
#: groes 12 is the scanner's 11 plus l.86 `I Dduw Dad—addewid iawn;`, which
#: the scanner rejects at all six caesura placements — a disagreement between
#: two readers, recorded rather than settled here. The same `class_skeleton`
#: scope was applied to cynghanedd draws, moving it from 2 to 23 of the 108
#: (the scanner: traws 19); draws has no exhibit, so no census count moves.
#: Of the 9 sain drosgl lines, >=5 (ll.15, 32, 56, 64, 68) are cym w-glide
#: syllabification artifacts and l.20 is zero-onset agreement: the rule is
#: right, the phonology over-syllabifies. Ablaut's direction check is shown
#: on the witness side only — every reversed form (dong-ding) reads None.


def cywydd_counts():
    lines = [ln.strip() for ln in open(os.path.join(HERE, _CYWYDD),
                                       encoding="utf-8")
             if ln.strip() and not ln.startswith(("#", "---", "["))]
    st = R.build_stream(lines, get_phonology("cym"),
                        declaration={"language": "cym"})
    rep = F.line_figures(st, names=list(CYWYDD_COUNTS))
    return {n: (len({ln for ln, fs in rep["lines"].items()
                     if any(f["schema"] == n for f in fs)}), len(lines))
            for n in CYWYDD_COUNTS}


def covered():
    return set(FIGURE_EXHIBITS) | set(NO_EXHIBIT)


def main():
    for name in sorted(covered()):
        row = semantic_row(name)
        print(f"{row['status']:22s} {name:34s} {row.get('verdicts', '')}")
        if row["blocker"]:
            print(f"{'':22s}   {row['blocker'][:160]}")


if __name__ == "__main__":
    main()
