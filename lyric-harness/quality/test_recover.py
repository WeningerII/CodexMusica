#!/usr/bin/env python3
"""Regressions for STRUCTURE RECOVERY — the second door into one pipeline.

The owner's ruling: *"If an LLM writes something we go through all of the
steps, if a human does it then we need the same steps ... the beginning must
be to structure it."* `quality/plan.py` gave the LLM door a front half; the
pasted-song door had none, so every gate downstream was only as good as
whatever an operator hand-declared.

Sections:
  1  the four provenances are a CLOSED set and every coordinate carries one
  2  sections: declared beats derived beats REFUSED, in that order
  3  what is COUNTED is arithmetic nobody can disagree with
  4  the meter is REFUSED and the refusal names its remedy
  5  the web is a cover over PLACEMENTS, not over line ends
  6  the derived cover says it is not independent of the grader
  7  the bound is declared, and a truncation would be loud
"""

import functools
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                ".."))

import lyric_harness as LH                                     # noqa: E402
from quality import corpus_lines as CL                         # noqa: E402
from quality import recover as RC                              # noqa: E402
from quality import slots as SL                                # noqa: E402

FAILURES = []

# THE SONG IS DRAWN (the owner's ruling of 1 Dec 2026: no test types its own
# lines). Six sung lines of the collection, each plain letters and marks with
# no elision mark and every word read by the dictionary, so every line's
# syllables are counted (§3). Each draw names the property of its words that
# the checks read, taken from the words' own dictionary readings and the
# reader's own small-word lists, never from the recovery or a grade:
#   L1  two to four words. Its first word has one reading, with a primary
#       stress, and is not on the small-word lists, so it is the line's
#       `head`; that word also ends another line of the collection. Its last
#       word is another word with a rhyme there. With four words or fewer,
#       that last word is also one of the line's `T2` to `T4` (§9).
#   L2  ends on a rhyme of L1's last word, the two read alike from the last
#       primary-stressed vowel on (`corpus_lines.end_key`), one reading each:
#       an edge at the two line ends, and at L1's `T<n>`.
#   L3  ends on L1's first word: REPEAT edges at a placement, L1's head
#       against L3's end (§8's last check).
#   L4  ends on a word no line before it ends on.
#   L5, L6  a rhyme pair (`corpus_lines.draw_pairs`) on two more such words.
# No two lines end on one word: an end word on two lines is read as an
# identical rhyme and handed to `--groups=`, where §8 asserts no REPEAT edge
# goes. The section marks stay typed: they are the format this module reads,
# not song words. A line drawn on its own keeps the tool's floor of files
# (`corpus_lines.MIN_FILES`); L2 and L3 are drawn among a word's partners,
# which can be few at a seed, so they pass a floor of one file.
_LEX = LH.Lexicon()
_SMALL = set().union(*LH.weak_sets(_LEX))
_READ = CL.filter_from(plain=True, is_readable=True)


@functools.lru_cache(maxsize=None)
def _words(line):
    """-> the line's words when it is plain letters and marks with no elision
    mark, every word plain letters the dictionary reads, else None."""
    ws = CL.words_of(line)
    ok = (ws and "'" not in line and _READ(line)
          and all(w.isascii() and w.isalpha() for w in ws))
    return ws if ok else None


def _one(word):
    """-> the word's one reading, or None when it has none or several."""
    rs = _LEX.pronunciation_variants(word) or ()
    return tuple(rs[0]) if len(rs) == 1 else None


def _stressed(word):
    """True for a word with one reading, a primary stress in it, and off the
    reader's small-word lists."""
    r = _one(word)
    return (r is not None and word not in _SMALL
            and any(p.endswith("1") for p in r))


@functools.lru_cache(maxsize=1)
def _ends():
    """-> {key under `corpus_lines.end_key`, or None: {word, ...}} over the
    words the usable lines end on, keyed only for a word with one reading."""
    out = {}
    for kept in CL.pool(_words).values():
        for line in kept:
            w = _words(line)[-1]
            out.setdefault(CL.end_key(w, "rhyme") if _one(w) else None,
                           set()).add(w)
    return out


@functools.lru_cache(maxsize=None)
def _rhymes(word):
    """-> the other words usable lines end on that rhyme with `word`."""
    k = CL.end_key(word, "rhyme") if _one(word) else None
    return frozenset() if k is None else frozenset(_ends()[k] - {word})


@functools.lru_cache(maxsize=1)
def _ending_words():
    return frozenset().union(*_ends().values())


def _opening(line):
    ws = _words(line)
    return (ws is not None and 2 <= len(ws) <= 4 and _stressed(ws[0])
            and ws[0] in _ending_words() and ws[-1] != ws[0]
            and bool(_rhymes(ws[-1]) - {ws[0]}))


def _ending_on(test):
    return lambda line: _words(line) is not None and test(_words(line)[-1])


L1 = CL.lines(1, "recover/opening", _opening)[0]
_HEAD, _END1 = _words(L1)[0], _words(L1)[-1]
L2 = CL.lines(1, "recover/rhyme", _ending_on(
    lambda w: w in _rhymes(_END1) and w != _HEAD), min_files=1)[0]
L3 = CL.lines(1, "recover/head_returns", _ending_on(
    lambda w: w == _HEAD), min_files=1)[0]
_USED = {_HEAD, _END1, _words(L2)[-1]}
L4 = CL.lines(1, "recover/other", _ending_on(lambda w: w not in _USED))[0]
_USED.add(_words(L4)[-1])
L5, L6 = CL.draw_pairs(1, "recover/chorus", where=_ending_on(
    lambda w: w not in _USED))[0]

MARKED = ["[VERSE 1]", L1, L2, L3, L4, "", "[CHORUS]", L5, L6]
BLANKS = [L1, L2, "", L3, L4]
BARE = [L1, L2, L3]


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


def _sung(raw):
    from lyric_harness import is_apparatus_line
    return [l for l in raw if l.strip() and not is_apparatus_line(l)]


def _rec(raw):
    return RC.recover(_sung(raw), raw_lines=raw)


def test_provenance_is_closed():
    print("\n1. the four provenances are CLOSED and every coordinate has one")
    r = _rec(MARKED)
    check("every coordinate the recovery emits carries a provenance — a "
          "value with no account of how it was obtained is the thing this "
          "module exists to stop emitting",
          set(r) == set(r.how), f"{sorted(set(r) ^ set(r.how))}")
    check("and every provenance is one of the four declared — a fifth "
          "cannot appear by someone writing a new string",
          all(h in RC.PROVENANCE for h, _ in r.how.values()),
          f"{RC.PROVENANCE}")
    bad = False
    try:
        r.put("x", 1, "probably")
    except ValueError:
        bad = True
    check("an undeclared provenance REFUSES at the put, not at the reader",
          bad)


def test_sections_prefer_the_declaration():
    print("\n2. sections: declared beats derived beats REFUSED")
    m = _rec(MARKED)
    check("a [SECTION] mark is DECLARED — the writer said so, and that "
          "outranks anything the harness can infer",
          m.how["sections"][0] == "declared"
          and [s["name"] for s in m["sections"]] == ["VERSE 1", "CHORUS"],
          f"{m['sections']}")
    b = _rec(BLANKS)
    check("blank-line blocks are DERIVED, not declared: a blank line is a "
          "printer's convention and the provenance says so rather than a "
          "comment nobody reads",
          b.how["sections"][0] == "derived" and len(b["sections"]) == 2,
          f"{b['sections']}")
    n = _rec(BARE)
    check("a text with NEITHER is REFUSED, not sectioned by a rule this "
          "module invented — a sectioning invented here would be graded as "
          "though the writer had asked for it (doctrine 20)",
          n.how["sections"][0] == "REFUSED" and n["sections"] == [])
    check("and the refusal names the remedy, so it is a work order",
          "Mark the sections" in n.how["sections"][1]
          or "blueprint" in n.how["sections"][1],
          n.how["sections"][1][:80])


def test_what_is_counted():
    print("\n3. what is COUNTED is arithmetic nobody can disagree with")
    m = _rec(MARKED)
    check("the line count is counted and is the sung lines, not the printed "
          "ones — the marks and the blank line are apparatus",
          m.how["total_lines"][0] == "counted" and m["total_lines"] == 6,
          f"{m['total_lines']} from {len(MARKED)} printed lines")
    check("syllables per line are COUNTED, one per sung line, through the "
          "same reader the in-line span layer uses",
          m.how["syllables_per_line"][0] == "counted"
          and len(m["syllables_per_line"]) == m["total_lines"]
          and all(x > 0 for x in m["syllables_per_line"]),
          f"{m['syllables_per_line']}")
    check("binding sites are counted, and there are MORE of them than there "
          "are lines — which is the whole point of recovering a web rather "
          "than a list of end words",
          m.how["binding_sites"][0] == "counted"
          and m["binding_sites"] > m["total_lines"],
          f"{m['binding_sites']} sites over {m['total_lines']} lines")


def test_meter_is_refused():
    print("\n4. the meter is REFUSED and the refusal names its remedy")
    m = _rec(MARKED)
    how, why = m.how["meter"]
    check("a bar grid is not inferred from syllable counts — it is a "
          "DECLARED coordinate, and inferring one would be the harness "
          "declaring a meter on the writer's behalf and then grading them "
          "against it", how == "REFUSED" and m["meter"] is None)
    check("and the refusal names the remedy (declare one) rather than "
          "stating a limitation", "`blueprint`" in why, why[:90])
    check("the refusal does NOT reach for audio — counting is this "
          "project's instrument and the owner's ban on the other is "
          "standing", "audio" not in why.lower())


def test_the_web_is_over_placements():
    print("\n5. the web is a cover over PLACEMENTS, not over line ends")
    m = _rec(MARKED)
    check("the web is derived and non-empty on a text with rhyme in it",
          m.how["web"][0] == "derived" and m["web"], f"{len(m['web'])} edges")
    placed = [e for e in m["web"]
              if "." in e["a"] or "." in e["b"]]
    check("and it carries edges at placements OTHER than the line end — an "
          "end-anchored recovery could not have found these at all",
          placed, f"{len(placed)} of {len(m['web'])} edges name a placement")
    check("every edge names both its sites in the mandate's own spelling, so "
          "a recovered cover can be handed straight to `--groups=`",
          all(SL.parse_slot(e["a"]) and SL.parse_slot(e["b"])
              for e in m["web"]))
    check("SAME-LINE pairs are excluded: a group is a set of lines and a "
          "relation whose members share a line has one member, which is the "
          "refusal `quality/slots.py` already makes",
          all(e["a"].split(".")[0] != e["b"].split(".")[0]
              for e in m["web"]))


def test_the_cover_declares_its_dependence():
    print("\n6. the derived cover says it is NOT independent of the grader")
    m = _rec(MARKED)
    why = m.how["web"][1]
    check("doctrine 14 is stated in the coordinate itself, not left to a "
          "reader: every edge is a band-passing pair BY CONSTRUCTION, so "
          "grading this cover against the same band cannot produce a "
          "violation", "doctrine 14" in why and "CONSTRUCTION" in why)
    check("...and it says what such a cover CAN say non-trivially, so the "
          "disclosure is a bound on the claim rather than a disclaimer that "
          "voids it", "non-trivially" in why)
    check("the theta it was derived at is named — a cover derived at one "
          "theta is an ordinary independent mandate at another",
          "theta" in why, why[:100])


def test_the_bound_is_declared():
    print("\n7. the bound is declared, and a truncation would be LOUD")
    r = RC.recover(_sung(MARKED), raw_lines=MARKED, max_pairs=3)
    how, why = r.how["web"]
    check("past the declared pair bound the web REFUSES rather than "
          "returning a truncated one — a silently truncated web reads as a "
          "song with fewer relations in it (no silent caps)",
          how == "REFUSED" and r["web"] == [])
    check("and the refusal quotes the bound it hit and the population it "
          "would have compared, so the remedy is computable",
          "3" in why and "binding sites" in why, why[:110])


def test_the_doctrine_14_claim_is_GRADED_not_grepped():
    """§8. THE CLAIM THIS MODULE MAKES ABOUT ITSELF, PUT TO THE GRADER.

    `web`'s own `why` says grading this cover against the same band at the
    same theta "cannot produce a rhyme violation". Until 2026-08-26 that was
    FALSE through this module's only documented handoff, and NOTHING HERE
    COULD SEE IT: §6 checks the sentence by grepping for `doctrine 14`,
    `CONSTRUCTION`, `non-trivially` and `theta`, so a false sentence passed
    four greps. MEASURED at the time on `quality/fixtures/song.txt`: the whole
    web handed to `--groups=` charges 34 SCHEME_VIOLATION — exactly its 34
    REPEAT edges — about pairs this module admitted FOR BEING IDENTICAL,
    because a `--groups=` group is REQUIRE_RHYME and REPEAT is a violation
    there (doctrine 3's second half).

    So this section GRADES. It is the only check in the file that runs a
    judge, and it is the mutation guard for the split: restoring
    `rhymes = list(edges)` in `recover` takes it red.
    """
    print("\n8. the doctrine-14 claim is GRADED, not grepped")
    import lyric_harness as LH
    lines = _sung(MARKED)
    r = RC.recover(lines, raw_lines=MARKED)
    ms = r.get("mandate_spelling")
    check("the cover is offered as the CLI's OWN two mandate flags, because "
          "it holds two DIFFERENT demands and `--groups=` can state only one",
          isinstance(ms, dict) and set(ms) == {"--groups=", "--returns="},
          str(sorted(ms))[:90] if isinstance(ms, dict) else repr(ms))

    reps = [e for e in r["web"] if "REPEAT" in e["relations"]]
    band = [e for e in r["web"] if "REPEAT" not in e["relations"]]
    check("the fixture HAS both kinds — a section that graded a REPEAT-free "
          "cover would pass against the defect and prove nothing",
          reps and band, f"{len(reps)} REPEAT, {len(band)} band")

    from quality import schemes as SC
    from quality.revise import Reviser

    def _violations(spec, decl=None, relation=None):
        """The SAME judge `brief FILE --groups=SPEC` runs, reached the same
        way the CLI reaches it: one `Mandate` off the spec, one `inspect`."""
        if not spec:
            return 0
        m = SC.mandate([g.split(",") for g in spec.split(";")],
                       n_lines=len(lines))
        if relation:
            m = SC.mandate(m, default_relation=relation)
        rv = Reviser(LH.Lexicon(), decl or LH.Declaration())
        found = rv.inspect(list(lines), mandate=m)["per_line"]
        return sum(1 for fs in found.values() for f in fs
                   if getattr(f, "code", "") == "SCHEME_VIOLATION")

    # The WHOLE web is what the module used to hand over, and it is the
    # control: if it charged nothing the fixture could not discriminate and
    # the check below examined nothing (doctrine 48's own failure mode).
    # REPOINTED 2026-10-27 (end-of-day plan, #519 6448819660; #519 finding e):
    # ~~graded under the default `Declaration()`, the WHOLE web DOES charge
    # violations~~. Under the default, identical words that satisfy a type
    # (`repetition`) are no longer charged, so the whole web and the cover
    # both charge 0 there and that control could not see the split undone.
    # The control is graded where a type does NOT satisfy, so REPEAT is a
    # violation again: an admit set the caller NARROWED (here, rime riche
    # refused; `admit_is_default` is then false). There the whole web charges
    # exactly its REPEAT edges more than the cover's `--groups=` does, so
    # restoring `rhymes = list(edges)` in `recover` takes it red.
    # REPINNED 2026-11-20 (owner's ruling: a word may rhyme with itself in
    # ANY group): ~~a narrowed admit set~~ no longer makes REPEAT a
    # violation, so the control declares `schema:perfect rhyme`, a named
    # type whose own onset rule the same word fails.
    whole = ";".join(f"{e['a']},{e['b']}" for e in r["web"])
    _w = _violations(whole, relation="schema:perfect rhyme")
    _g = _violations(ms["--groups="], relation="schema:perfect rhyme")
    check("the WHOLE web DOES charge violations where REPEAT is one (under "
          "schema:perfect rhyme): exactly its REPEAT edges more than the "
          "cover's `--groups=` — this is the defect, measured, and it is the "
          "control that makes the next checks non-vacuous",
          _w - _g == len(reps) > 0, f"whole {_w}, cover {_g}, {len(reps)} REPEAT")
    check("no REPEAT edge is handed to `--groups=`: the split, read directly",
          not ({(str(e["a"]), str(e["b"])) for e in reps}
               & {tuple(g.split(",")) for g in ms["--groups="].split(";")}),
          ms["--groups="])
    check("and `mandate_spelling['--groups=']` charges NONE under the "
          "default, which is the doctrine-14 sentence made TRUE rather than "
          "asserted",
          _violations(ms["--groups="]) == 0,
          f"{_violations(ms['--groups='])} SCHEME_VIOLATION")
    check("...and identical words that satisfy a type are not charged under "
          "the default: the whole web, REPEAT edges included, charges none",
          _violations(whole) == 0, f"{_violations(whole)} SCHEME_VIOLATION")

    placed = [e for e in reps
              if "." in str(e["a"]) or "." in str(e["b"])]
    # The drawn song puts its first line's opening word at its third line's
    # end, so the check below has a placed REPEAT edge to read. Asserted, so
    # a song without one fails here instead of skipping the check below.
    check("the fixture HAS a REPEAT edge at a placement: the first line's "
          "opening word, which the third line ends on",
          any({str(e["a"]), str(e["b"])} & {"1.head", "1.headrime"}
              and {str(e["a"]).split(".")[0], str(e["b"]).split(".")[0]}
              == {"1", "3"} for e in placed),
          f"{len(placed)} placed REPEAT edge(s): "
          f"{[(e['a'], e['b']) for e in placed][:4]}")
    if placed:
        # REPOINTED 2026-09-27: this check required the reason to name
        # `_normalise_returns` as the unmigrated remedy, i.e. it pinned the
        # claim that no mandate spelling can hold a placed repeat. M-142 made
        # placed returns spellable (`--returns=1.head,3.head`), so that claim
        # went false while this check kept it green. The refusal stands; the
        # reason must now say the spelling exists, name the edges, and say
        # why the cover still does not use it.
        _why = r.how.get("repeats_at_a_placement", ("", ""))[1]
        check("a REPEAT edge binding at a PLACEMENT is REFUSED with a true "
              "reason — the placed spelling exists, the edges are named, and "
              "flattening them to line numbers would declare an identity "
              "between two line ENDS this module never measured",
              r.how.get("repeats_at_a_placement", ("", ""))[0] == "REFUSED"
              and "A placed return IS spellable" in _why
              and f"{placed[0]['a']}~{placed[0]['b']}" in _why
              and "_normalise_returns" not in _why,
              f"{len(placed)} placed REPEAT edge(s)")


def test_the_placement_set_is_the_CALLERS_and_it_is_reachable():
    """§9. M-145(b) — a recovered `T<n>` binding is ADMISSIBLE, and the
    coordinate that says so has to be REACHABLE or the ruling is prose.

    `recover()` has taken `placements=` since it was written and its default
    was `slots.PLANNABLE_PLACEMENTS` — a tuple whose own docstring scopes it
    to *"WHAT A PLANNER MAY VOLUNTEER"*, read here as a bound on what a
    reader may OBSERVE. `__main__` took a path and no flag, so the only way
    to declare anything else was to drop to Python: built, tested and
    unreachable, which is this repository's most-repeated defect at the
    outermost layer.

    THE CHECKS ARE DIFFERENCES, NOT STRING MATCHES. A flag that is parsed
    and dropped renders BYTE-IDENTICALLY to one that is read, which is how
    `--returns=` went three days unread (`test_verbs.py` §19's own lesson),
    so the load-bearing assertion here is that two runs DISAGREE.
    """
    print("\n9. the placement set is the CALLER'S, and it is reachable")
    check("the default is this module's own constant, IMPORTED from `slots` "
          "rather than respelled, so the two cannot drift (doctrine 1)",
          RC.RECOVERABLE_PLACEMENTS is SL.PLANNABLE_PLACEMENTS,
          f"{RC.RECOVERABLE_PLACEMENTS}")
    base = _rec(MARKED)
    wide = RC.recover(_sung(MARKED), raw_lines=MARKED,
                      placements=("end", "endword", "head", "headrime",
                                  "T2", "T3", "T4"))
    check("...and it is BYTE-IDENTICAL in value to what this function "
          "already searched, so the ruling moves no recovered cover",
          base["placements_searched"] == ["end", "endword", "head",
                                          "headrime"],
          f"{base['placements_searched']}")
    check("a declared `T<n>` set is READ — the two covers DISAGREE, which a "
          "dropped flag could not do",
          wide["binding_sites"] > base["binding_sites"]
          and len(wide["web"]) != len(base["web"]),
          f"default {base['binding_sites']} sites / {len(base['web'])} edges "
          f"-> declared {wide['binding_sites']} / {len(wide['web'])}")
    tn = [e for e in wide["web"]
          if "T" in str(e["a"]) or "T" in str(e["b"])]
    check("...and the added edges NAME the placement, so a recovered `T<n>` "
          "binding is spellable and not merely counted",
          tn and all("T" not in str(e["a"]) and "T" not in str(e["b"])
                     for e in base["web"]),
          f"{len(tn)} of {len(wide['web'])} declared-run edges name a T<n>, "
          f"against 0 of {len(base['web'])} by default")
    check("the coordinate is RECORDED on the result with its provenance — "
          "`declared` when the caller said so, `derived` when it is this "
          "module's default and not a fact about the text",
          base.how["placements_searched"][0] == "derived"
          and wide.how["placements_searched"][0] == "declared",
          f"{base.how['placements_searched'][0]} / "
          f"{wide.how['placements_searched'][0]}")
    check("...and RENDERED, because a placement not searched is not a "
          "placement the text lacks (doctrine 20)",
          "PLACEMENTS SEARCHED" in RC.render(base),
          "render() names the set it swept")

    # THE REFUSAL IS AT DECLARATION AND NOT PER LINE. `_slot_words` SKIPS a
    # placement naming nothing in a given line — correct, and a different
    # question. Leaning on that skip would let a mistyped `--placements=T4x`
    # silently NARROW the search and report the smaller web as the text's.
    for bad in ("T4x", "endwrod", ""):
        try:
            RC.parse_placements(bad)
            check(f"an unresolvable placement {bad!r} REFUSES by name", False,
                  "it was accepted")
        except SL.SlotUnsupported as exc:
            check(f"an unresolvable placement {bad!r} REFUSES by name",
                  bad in str(exc) or "names no placement" in str(exc),
                  str(exc)[:90])
    check("...and a resolvable one does NOT refuse — the guard is not "
          "refusing everything",
          RC.parse_placements("end, head ,T4") == ("end", "head", "T4"),
          "whitespace tolerated, order kept")
    check("`line` stays DECLARABLE, which is `PLANNABLE_PLACEMENTS`' own "
          "word for it — its exclusion is about volunteering a holorhyme, "
          "not about a reader being unable to name one",
          RC.parse_placements("line") == ("line",),
          "declarable, never volunteered")


def test_equal_spelling_needs_no_reading():
    """Fix pass, 2026-12-07 (R2's r05): two lines that end on the same
    written word repeat it whether or not the dictionary reads it. Drawn:
    two lines of four to six plain words from two files, each with its last
    word replaced in turn by one drawn readable word and by one drawn
    non-word (`corpus_lines.nonword`), the same word on both lines."""
    print("\n10. equal spelling needs no reading")
    a, b = CL.lines(2, "recover/equal-ends",
                    CL.filter_from("4-6", plain=True, is_readable=True))

    def ending_on(line, word):
        return " ".join(CL.words_of(line)[:-1] + [word])

    for label, word in (
            ("a drawn readable word",
             CL.draw_words(1, "recover/equal-ends/word")[0]["word"]),
            ("a drawn non-word", CL.nonword("recover/equal-ends/nonword"))):
        draft = [ending_on(a, word), ending_on(b, word)]
        out = RC.recover(draft)
        rep = out.get("repeated_end_words") or []
        check(f"two lines ending on {label} are reported as a repeated end "
              f"word", any({str(e["a"]), str(e["b"])} == {"1", "2"}
                           for e in rep), (word, rep))
        # 3PO's review of #1070: a request that names no `end` placement
        # asks nothing about line ends, so neither ending is spelled into
        # the mandate, readable or not.
        head = RC.recover(draft, placements=("head",))
        rep = head.get("repeated_end_words") or []
        groups = (head.get("mandate_spelling") or {}).get("--groups=", "")
        check(f"asked about heads only, two lines ending on {label} are not "
              f"reported as a repeated end word",
              not any({str(e["a"]), str(e["b"])} == {"1", "2"} for e in rep),
              (word, rep))
        check(f"asked about heads only, two lines ending on {label} are not "
              f"a bare end pair in the returned --groups=",
              "1,2" not in groups.split(";"), (word, groups))
    # 3PO's second re-review of #1070: the end is the PRINTED end the reader
    # declares. Two lines that end in different non-Latin characters after
    # the same drawn line's words do not end on one word: neither the report
    # nor the end mandate may pair them. Two characters of the Greek block,
    # picked by seed, stand for any letters outside the English repertoire.
    import random
    rng = random.Random(f"{CL.seed()}/recover/equal-ends/printed")
    x, y = rng.sample(range(0x3B1, 0x3CA), 2)
    base = " ".join(CL.words_of(a))
    apart = RC.recover([f"{base} {chr(x)}", f"{base} {chr(y)}"])
    rep = apart.get("repeated_end_words") or []
    groups = (apart.get("mandate_spelling") or {}).get("--groups=", "")
    check("two lines ending in different non-Latin characters after the same "
          "words are not a repeated end word",
          not any({str(e["a"]), str(e["b"])} == {"1", "2"} for e in rep), rep)
    check("...and are not a bare end pair in the returned --groups=",
          "1,2" not in groups.split(";"), groups)
    # 3PO's re-review of #1070: the equal-spelling pairs are charged to the
    # same pair bound as the sites, and the bound refuses, never truncates.
    # Three two-word lines (a drawn word, then one drawn non-word) make no
    # end site, so their three pairs are the whole charge: a bound of 1
    # refuses them, a bound of 3 admits and reports all three.
    odd = CL.nonword("recover/equal-ends/bound")
    heads = [w["word"] for w in CL.draw_words(3, "recover/equal-ends/heads")]
    three = [f"{h} {odd}" for h in heads]
    tight = RC.recover(three, placements=("end",), max_pairs=1)
    web = tight.how.get("web", ("",))[0]
    check("three lines ending on one unread word, under a pair bound of 1, "
          "are refused, not truncated",
          web == "REFUSED" and not (tight.get("repeated_end_words") or []),
          (web, tight.get("repeated_end_words")))
    room = RC.recover(three, placements=("end",), max_pairs=3)
    got = {frozenset((str(e["a"]), str(e["b"])))
           for e in room.get("repeated_end_words") or []}
    check("...and under a bound of 3 the three pairs are all reported "
          "(the control)",
          room.how.get("web", ("",))[0] != "REFUSED"
          and got == {frozenset(p) for p in (("1", "2"), ("1", "3"), ("2", "3"))},
          (room.how.get("web"), sorted(map(sorted, got))))


def main():
    print(f"the song drawn at seed {CL.seed()}:")
    for line in MARKED:
        print(f"    {line}")
    for fn in (test_provenance_is_closed, test_sections_prefer_the_declaration,
               test_what_is_counted, test_meter_is_refused,
               test_the_web_is_over_placements,
               test_the_cover_declares_its_dependence,
               test_the_bound_is_declared,
               test_the_doctrine_14_claim_is_GRADED_not_grepped,
               test_the_placement_set_is_the_CALLERS_and_it_is_reachable,
               test_equal_spelling_needs_no_reading):
        fn()
    print(f"\n{'ALL PASS' if not FAILURES else 'FAILURES: ' + str(FAILURES)}")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
