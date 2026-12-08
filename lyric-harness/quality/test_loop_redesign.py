"""test_loop_redesign.py — the revise-loop redesign for long songs
(`quality/LOOP_REDESIGN.md`, design v4, built 2026-10-02 on).

Every section names the design section it pins and the defect it closes,
and every section has a half that FAILS ON THE CODE BEFORE THE REDESIGN
(the design's own rule, §4.2, and doctrine 48 in CLAUDE.md "Test
discipline": a check that cannot fail reads exactly like one that passes).

Sections:
  1. `verify` builds no offer it does not read (§2.6, T8).
     (a) THE FAILING HALF: inside `verify`, `brief` is asked for the verify
         fields only, and no offer-building search runs (`_widen_pool`,
         `schema_widened_field`, a `declared_offer` with a `limit`). Before
         the redesign `verify` asked for the full brief, so this fails there.
     (b) THE EQUALITY HALF: on every fixture pair, and on every `verify` a
         stub-driven loop makes over the corpus below, the new `verify`
         returns the same dict, key for key and `reasons` byte for byte, as
         `verify` with the full brief (the old behaviour, run in-process).
     (c) THE MUTANTS: a verify mode that empties `forbidden_modal`
         ("drop rule 3") and one that skips `declared_offer`'s filter of the
         forbidden head ("skip the filter") each make (b) fail on the corpus,
         so (b) can see what it is there to see.
  2. Every batch answer has a standing (§2.2 option B, owner's ruling
     2026-10-02; §2.8 D; T3 and the coupling test).
     (a) AABB, Phase 1's defect-2 reproduction: the batch member the walk
         has not reached has no record yet (the connector renders it
         `pending`), and a later call judges it exactly once.
     (b) A member whose finding an earlier member's acceptance closed gets a
         `not_applied` disposition naming that line, in its own list. Before
         the redesign nothing was written, so this fails there.
     (c) THE COUPLING TEST (C2): the walk with the pass-by hook and without
         it asks the same questions and reaches the same result, so option B
         changes nothing about what is accepted.
  3. Group questions offer words (§2.4, §2.8 G; T6; defect 4).
     (a) The couplet escalation, Phase 1's reproduction: L1, a member with
         no per-line finding, is shown its one-move menu, and the printed
         words are exactly `member_place_field`'s. Before the redesign the
         prompt printed `(none offered)`, so this fails there.
     (b) `member_place_field` IS `brief()`'s per-place code: on a line that
         `brief()` does brief, its offer and forbidden head equal the brief's.
     (c) The group-first path adds no menu and says why; the pivot's own
         line-question lists are printed only on the escalation path.
  4. Resume from the saved position equals replay (§2.0; T1, T2), in-process.
     A scripted proposer suspends at every unanswered question; the same
     conversation is driven to the end twice, once replaying from round 1
     on every call (today) and once resuming from `revise_loop`'s saved
     position. Every question (its identity and its rendered bytes), the
     final draft, the stop and the round history must be identical, and in
     the resuming arm each answer is verified exactly once. Before the
     redesign `revise_loop` took no `resume`, so this fails there.
  5. The same through the real verb (§2.0, §2.0.1; T1, T2, T7), one process
     per call as the connector runs it.
     (a) A conversation is driven twice: resuming from the saved position,
         and with the position deleted before every call (full replay).
         Every question's bytes, every outcome and disposition, the stale
         count and the proposer disclosure match; the resuming arm reports
         `replayed_answers` 0 on every call and the replay arm does not.
     (b) T7 on the CLI: an edited earlier answer falls back to replay with
         `cursor_stripped: digest`; a changed run (another argv) falls back
         with `run_key`; neither reaches a different result than a replay.
  6. A call that nears its deadline stops at a safe point (§2.3b, §2.8 E;
     T4). A `Deadline` that stops before the k-th costly step — a POSITION,
     never a time — is placed before a call's first grade, between two
     members' menus of a batch or group question, between an answer and its
     verdict, and before a menu. Each stop leaves a saved position; the next
     call, with no answer, resumes and re-verifies nothing; and every
     question is byte-identical to the uninterrupted run's. Before the
     redesign `revise_loop` took no deadline, so this fails there.
  7. A killed call keeps the run (§2.3c-d; T5): the next call resumes from
     the last checkpoint and re-verifies nothing; a full replay killed
     partway never regresses the accepted lines; three kills at one step
     end at one position (what the connector counts as `no_progress_calls`)
     and a call with time still finishes the same run.
  8. A group question's menus are built across calls (§2.8 E, S11): a stop
     before the second member's one-move menu keeps the first, and the next
     call builds only the missing one, to the same fields.
  9. A line's menu is saved place by place (owner ruling 2026-10-03,
     option B): a stop between two places keeps the first, the next call
     builds only the second, and the menu and its rendered question are
     exactly the uninterrupted ones.
"""

import collections
import copy
import functools
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from quality import corpus_lines as CL  # noqa: E402
from quality import loop as LP  # noqa: E402
from quality import revise as RV  # noqa: E402
from quality import schemes as SC  # noqa: E402
from quality.revise import Reviser  # noqa: E402

FAILS = []


def check(name, cond, detail=""):
    """The seed is printed with every failure, so a failure on drawn text can
    be replayed (`LYRIC_DRAW_SEED=<seed> python3 quality/test_loop_redesign.py`)."""
    tag = "PASS" if cond else "FAIL"
    print(f"  {tag}  {name}" + (f"  [{detail}; LYRIC_DRAW_SEED={CL.seed()}]"
                                if not cond else ""))
    if not cond:
        FAILS.append(name)


# ---------------------------------------------------------------------------
# Text. THE OWNER'S RULE (1 Dec 2026): no typed song text in a test. Every
# line, word and rhyme pair below is DRAWN by seed from the public-domain
# song collection (`quality/corpus_lines.py`), one tag per test, and judged
# on the pronouncing dictionary, never on the engine's own rhyme judge. What
# a draft needs to be (a broken couplet, a rhyming pair, two lines that end
# on one word) is a property the draw is filtered or picked for; what a test
# needs the ENGINE to say (a batch is asked, an answer is accepted) is
# checked as a premise, and a candidate the engine does not take is replaced
# by the next drawn one, as `mcp/test_session_repairs.mjs` does for its
# uncertified stop.
# ---------------------------------------------------------------------------

#: Plain letters, five to nine words, every word read by the dictionary: a
#: line the loop's fixtures can all use.
_W = CL.filter_from(words="5-9", max_chars=56, letters=True, is_readable=True)


def _end(line):
    return CL.words_of(line)[-1]


def _apart(a, b):
    """True when the dictionary gives the end words of lines `a` and `b`
    neither a rhyme nor a stressed vowel in common: a pair a rhyme
    declaration is certain to call broken. Judged on `cmudict`, never on the
    engine."""
    ra, rb = CL.end_key(a, "rhyme"), CL.end_key(b, "rhyme")
    va, vb = CL.end_key(a, "assonance"), CL.end_key(b, "assonance")
    return (None not in (ra, rb, va, vb) and ra != rb and va[:1] != vb[:1])


def _clear_pairs(n, tag, where=_W):
    """-> n drawn rhyming pairs of lines whose end words do not share their
    last two letters: the engine refuses a repair that introduces such a
    rhyme (HOMEOTELEUTON, "prohibited writing rhyme pair"), which a pair a
    test hands it as the fix must not be. (It also bans the commonest rhymes
    outright, MODAL_RHYME, which only the engine can say: a test that needs
    an accepted fix screens these pairs with `verify`.)"""
    out = [p for p in CL.draw_pairs(20 * n, tag, "rhyme", where=where)
           if _end(p[0])[-2:] != _end(p[1])[-2:]]
    assert len(out) >= n, f"no clear rhyming pairs (LYRIC_DRAW_SEED={CL.seed()})"
    return out[:n]


def _nudge(line):
    """The mechanical edit the scripted proposers make to a line they have
    nothing better to say about: its first word dropped. The end word and so
    the rhyme are untouched."""
    ws = line.split()
    return " ".join(ws[1:]) if len(ws) > 3 else line


class _Bag:
    """Drawn lines for ONE test, taken in order: `take` hands out the first
    unused line that meets a condition, so a draft is built from lines of
    different files and no line is used twice."""

    def __init__(self, tag, n=120):
        self.lines = CL.lines(n, tag, where=_W)

    def take(self, ok=lambda line: True):
        for i, line in enumerate(self.lines):
            if ok(line):
                return self.lines.pop(i)
        raise AssertionError("the drawn bag holds no line that meets the "
                             f"condition (LYRIC_DRAW_SEED={CL.seed()})")

    def apart_pair(self):
        # A line whose end word has no rhyme or vowel key (#998) can be
        # apart from nothing: start from one that has both.
        a = self.take(lambda line: None not in (
            CL.end_key(line, "rhyme"), CL.end_key(line, "assonance")))
        return a, self.take(lambda line: _apart(a, line))


@functools.lru_cache(maxsize=1)
def _end_word_files():
    """-> {end word: files holding a `_W` line that ends on it}."""
    n = collections.Counter()
    for _name, kept in CL.pool(_W).items():
        n.update({_end(line) for line in kept})
    return n


@functools.lru_cache(maxsize=1)
def _rhyme_sizes():
    """-> {rhyme key: words in the dictionary that have it}."""
    return collections.Counter(CL.end_key(w, "rhyme") for w in CL.cmudict())


def _rhymeless(word):
    """A monosyllable no other dictionary word rhymes with: the property
    that left the old fixture's end words with no perfect-rhyme offer. Judged
    on `cmudict` alone."""
    phones = CL.cmudict()[word]
    key = CL.end_key(word, "rhyme")
    return (key is not None and sum(1 for p in phones if p[-1].isdigit()) == 1
            and _rhyme_sizes()[key] == 1)


def _tail(line, word):
    """-> the drawn line with its last word swapped for `word`."""
    return " ".join(CL.words_of(line)[:-1] + [word])


def _m(scheme_or_groups, n, relation=None):
    m = SC.mandate(scheme_or_groups, n_lines=n)
    return SC.mandate(m, default_relation=relation) if relation else m


#: test_loop.py `LIVE_GROUPS`: a pivot with a live group on each side, which
#: reaches tier 2.
LIVE_GROUPS = [[1, 2], [2, 3], [3, 4]]


def _drafts(tag):
    """-> the drafts the sections drive, drawn under `tag`:

      AABB    two couplets, each broken (no rhyme, no shared stressed vowel).
      COUPLET one broken couplet.
      EIGHT   AABBCCDD: three broken couplets and one that rhymes, so the
              verb asks the second line of three of them.
      LIVE    four lines under `LIVE_GROUPS`: the middle two rhyme, and each
              outer line is broken against its neighbour (test_loop.py
              `ANCHOR_HAS_A_LIVE_GROUP`).
      RHYMES  a rhyming couplet, for the tests that need an answer that fixes
              AABB's or COUPLET's second line.
    Broken and rhyming are the dictionary's word, not the engine's."""
    bag = _Bag(tag)
    out = {"AABB": [], "COUPLET": list(bag.apart_pair()), "EIGHT": []}
    for _ in range(2):
        out["AABB"] += bag.apart_pair()
    for _ in range(3):
        out["EIGHT"] += bag.apart_pair()
    pairs = _clear_pairs(2, tag)
    out["EIGHT"] += list(pairs[0])
    x, y = pairs[1]
    out["LIVE"] = [bag.take(lambda line: _apart(line, x)), x, y,
                   bag.take(lambda line: _apart(line, y))]
    out["BAG"] = bag
    return out


# ---------------------------------------------------------------------------
# 1. verify builds no brief and no offer (D6 on #519, 2026-10-27)
# ---------------------------------------------------------------------------

def test_verify_reads_no_offer():
    print("\n1. verify builds no brief and no offer (D6, 2026-10-27)")
    tag = "test_loop_redesign/verify_reads_no_offer"
    m_cl, m_st = _m("ABAB", 4), _m("AA", 2, "class:RHYME")
    # Until 2026-10-27 `verify` built a per-line brief for rule 3's forbidden
    # head, so what it was handed decided how much offer search ran. The
    # pairs below are the three cases that rule read: an end word moved off
    # its incumbent in an ABAB draft; a couplet whose second line moves onto
    # another end word; and one that keeps its end word. All are drawn.
    bag = _Bag(tag, 40)
    (a1, a2), (b1, b2), (s1, s2) = CL.draw_pairs(3, tag, "rhyme", where=_W)
    abab = [a1, b1, a2, b2]
    moved_off = bag.take(lambda line: _end(line) != _end(b1))
    elsewhere = bag.take(lambda line: _end(line) != _end(s2))
    pairs = [("an ABAB end word moves off its incumbent", abab,
              [abab[0], moved_off] + abab[2:], m_cl, {2}),
             ("a couplet's second line takes another end word", [s1, s2],
              [s1, elsewhere], m_st, {2}),
             ("a couplet's second line keeps its end word", [s1, s2],
              [s1, _nudge(s2)], m_st, {2})]
    seen = {"brief": 0, "widen": 0, "schema_widen": 0, "limited": 0}
    real = (RV.Reviser.brief, RV.Reviser._widen_pool,
            RV.Reviser.schema_widened_field, RV.Reviser.declared_offer)

    def counted(key, fn, when=lambda k: True):
        def wrap(self, *a, **k):
            if when(k):
                seen[key] += 1
            return fn(self, *a, **k)
        return wrap
    RV.Reviser.brief = counted("brief", real[0])
    RV.Reviser._widen_pool = counted("widen", real[1])
    RV.Reviser.schema_widened_field = counted("schema_widen", real[2])
    RV.Reviser.declared_offer = counted(
        "limited", real[3], lambda k: k.get("limit") is not None)
    try:
        R = Reviser()
        results = [(name, R.verify(b, a, m, targeted=tg))
                   for name, b, a, m, tg in pairs]
    finally:
        (RV.Reviser.brief, RV.Reviser._widen_pool,
         RV.Reviser.schema_widened_field, RV.Reviser.declared_offer) = real
    # Until 2026-10-27 verify built a per-line brief for RULE 3's FORBIDDEN
    # head, so this count was one or more per pair.
    check("verify builds no brief and runs no offer search: zero calls to "
          "`brief`, `_widen_pool`, `schema_widened_field`, or a limited "
          "`declared_offer`", not any(seen.values()), str(seen))
    check("no verify dict carries RULE 3's keys, and no reason names a "
          "modal word", all("modal_violations" not in r
                            and "modal_endword_unchanged" not in r
                            and "modal" not in " ".join(r["reasons"])
                            for _n, r in results),
          str([(n, r["reasons"][:1]) for n, r in results]))


# ---------------------------------------------------------------------------
# 2. every batch answer has a standing
# ---------------------------------------------------------------------------

#: HISTORY OF THE EIGHT-LINE FIXTURE (`EIGHT`, built in `_drafts`). Until
#: 2026-11-24 it was an eight-line draft whose four odd lines opened on one
#: word, over the same-first-word threshold; rewriting one opener closed the
#: finding on the other three, so the four were asked as ONE batch. REPINNED
#: 2026-11-24 (owner's ruling of 22 Nov 2026: the same-first-word check comes
#: out): nothing reads the openers now. Through the verb under AABBCCDD
#: (`--attempts=1 --backtrack=0`) the batch is the second line of each broken
#: couplet, and no line's rewrite closes another's finding. Sections 4 and 5
#: still drive it as an eight-line draft; the batch that one member's
#: acceptance closes is now the partner draft's, in sections 2(b) and 6.

#: `quality/test_loop.py` CHECK 3's draft (`CLOSE`): L1 and L2 are one rhyme
#: group, L3 is in none, and L2 and L3 end on the same word. L2's flag is the
#: broken rhyme; L3's finding is the repeated end word, which is a note and is
#: worked on only when pursued. Rewriting L2 to end on a rhyme for L1 also
#: ends the repeat, so L3's finding closes without L3 being asked. MEASURED
#: 2026-11-23 under `class:RHYME`, pursuing REPEAT_ACROSS_GROUPS: L2 is asked
#: once and its rewrite accepted, and L3 is closed (`resolved_elsewhere`
#: [3]).
#:
#: DRAWN (1 Dec 2026): a word that ends sung lines in at least `MIN_FILES`
#: files is drawn; two lines ending on it are L2 and L3; a rhyming pair that
#: is apart from that word is L1 and the fix for L2. `_partners` hands back
#: several such drafts, because whether the engine asks L2 and L3 as one
#: batch is the engine's judgement, not the dictionary's: a test takes the
#: first draft whose premise the engine meets.
def _partners(tag, k=4):
    """-> [(draft, fix for L2, an answer for L3)], k candidates drawn under
    `tag`. The draft is [L1, L2, L3]: L1 and the fix rhyme with each other and
    have nothing in common with the end word L2 and L3 share."""
    words = [d["word"] for d in CL.draw_words(
        k, tag, where=lambda w: _end_word_files()[w] >= CL.MIN_FILES)]
    out = []
    for w in words:
        l2, l3 = CL.lines(2, tag, where=lambda l, w=w: _W(l) and _end(l) == w)
        # The first drawn pair whose second line the ENGINE takes as the fix
        # for L2 (it refuses, for one, a pair its modal-rhyme ban names).
        for l1, fix in _clear_pairs(
                30, tag, where=lambda l, l2=l2: _W(l) and _apart(l, l2)):
            if Reviser().verify([l1, l2, l3], [l1, fix, l3],
                                _m([[1, 2]], 3, "class:RHYME"),
                                targeted={2})["accepted"]:
                break
        out.append(([l1, l2, l3], fix, _nudge(l3)))
    return out


class _Deferred:
    """A deferred `revise` run through the real verb, one process per call."""

    def __init__(self, lines, scheme, *flags):
        self.dir = tempfile.mkdtemp(prefix="loop-redesign-")
        self.draft = os.path.join(self.dir, "draft.txt")
        self.state = os.path.join(self.dir, "state.json")
        with open(self.draft, "w") as fh:
            fh.write("\n".join(lines) + "\n")
        self.cmd = [sys.executable, "lyric_harness.py", "revise", self.draft,
                    scheme, *flags, f"--propose=defer:{self.state}"]

    def call(self, answer=None):
        if answer is not None:
            st = self.read()
            st["pending"]["answer"] = answer
            with open(self.state, "w") as fh:
                json.dump(st, fh)
        p = subprocess.run(self.cmd, cwd=ROOT, capture_output=True,
                           text=True, timeout=1800)
        return p.returncode

    def read(self):
        with open(self.state) as fh:
            return json.load(fh)

    def asked(self):
        p = self.read().get("pending") or {}
        rec = p.get("record") or {}
        if p.get("kind") == "propose_batch":
            return p["kind"], [r["line"] for r in rec["records"]]
        if p.get("kind") == "propose_group":
            return p["kind"], list(rec["members"])
        return p.get("kind"), [rec.get("line")]


def test_every_batch_answer_has_a_standing():
    print("\n2. every batch answer has a standing (§2.2 option B, T3, C2)")
    tag = "test_loop_redesign/every_batch_answer_has_a_standing"
    flags = ("--relation=class:RHYME", "--attempts=1")

    # (a) AABB: pending until reached, then judged exactly once. L1 and L2 are
    # apart, so are L3 and L4; L2's answer is L2 less its first word (it stays
    # broken: a different drawn line could be accepted for what else it
    # mends), and L4's answer is a line that rhymes with L3.
    bag = _Bag(tag)
    l1, l2 = bag.apart_pair()
    # L4's answer is the second line of the first drawn pair that the ENGINE
    # takes as a fix for L4 (it refuses, for one, a pair its modal-rhyme ban
    # names), judged on the draft as it stands by a reviser that writes, as the
    # verb's does.
    m_aabb = _m("AABB", 4, "class:RHYME")
    for l3, answer4 in _clear_pairs(60, tag):
        aabb = [l1, l2, l3, bag.take(lambda line: _apart(line, l3))]
        if Reviser(writing=True).verify(aabb, aabb[:3] + [answer4], m_aabb,
                                        targeted={4})["accepted"]:
            break
    answer2 = _nudge(l2)        # stays broken: only its first word goes
    run = _Deferred(aabb, "AABB", *flags, "--backtrack=1")
    run.call()
    check("PREMISE: L2 and L4 are asked as one batch", run.asked() ==
          ("propose_batch", [2, 4]), str(run.asked()))
    run.call(f"L2: {answer2}\nL4: {answer4}")
    st = run.read()
    outs = {(o["line"], o["round"]): o["accepted"] for o in st["outcomes"]}
    check("after the batch answer L2 is judged (rejected) and L4 holds no "
          "record yet: the connector renders it `pending`, waiting on the "
          "question asked now",
          outs.get((2, 1)) is False and (4, 1) not in outs
          and not st.get("dispositions") and run.asked()[0] == "propose_group",
          f"{outs} {st.get('dispositions')} {run.asked()}")
    for _ in range(6):
        kind, asked = run.asked()
        if kind is None or any(o["line"] == 4 for o in run.read()["outcomes"]):
            break
        cur = run.read()["accepted_lines"]
        run.call("\n".join(f"L{n}: {cur[n - 1]}" for n in asked)
                 if kind != "propose" else cur[asked[0] - 1])
    l4 = [o for o in run.read()["outcomes"] if o["line"] == 4]
    check("a later call judges L4's batch answer exactly once, and accepts "
          "the offered rhyme it was given",
          len(l4) == 1 and l4[0]["accepted"] is True,
          str([(o["line"], o["accepted"], o["reasons"][:1]) for o in l4]))

    # (b) a member closed by an earlier member's acceptance: not_applied.
    # REPINNED 2026-11-24 (owner's ruling of 22 Nov 2026: the same-first-word
    # check comes out). ~~An eight-line draft under AABBCCDD through the verb:
    # the four lines with one opener asked as one batch [1, 3, 5, 7], and
    # L1's accepted rewrite closing the finding on L3, L5 and L7~~. With the
    # check gone the verb asks L2, L4 and L6, and no line's rewrite closes
    # another's finding (MEASURED: revision-loop shard 2/4 of run
    # 45347222528). The draft is now `_partners`', as in (c): L2's rhyme fix
    # also ends L3's repeated end word. That needs REPEAT_ACROSS_GROUPS
    # pursued.
    # WHAT MOVED, AND WHY: this check ran through the verb and now runs the
    # verb's own `defer:` proposer in-process, as sections 6 and 7 do. The
    # verb refuses `--pursue=REPEAT_ACROSS_GROUPS` ("`brief()` cannot offer a
    # candidate field for"). Of the codes it accepts, MODAL_RHYME was
    # measured: it is filed on one pair at a time, so an answer on one pair
    # cannot move another pair's note. The other accepted codes were not
    # tried. So the through-the-verb form of this check has no known draft
    # today. (a) above still drives a batch
    # through the verb, process by process, and section 5 still holds resume
    # through the verb. What nothing holds through the verb any more is a
    # `not_applied` entry in the state file.
    # MEASURED 2026-11-24: call 0 asks L2 and L3 as one batch, and the run
    # ends on call 1 with L2 accepted and L3 passed by.
    rd = RV.ReviseDeclaration(max_rounds=2, attempts_per_line=1,
                              backtrack_width=0,
                              pursue=frozenset({"REPEAT_ACROSS_GROUPS"}))
    # Whether the engine asks L2 and L3 as one batch is its own judgement, so
    # the first drawn draft it does so for is the one the checks run on.
    tried = []
    for draft, fix, answer3 in _partners(tag):
        run = _inproc(draft, _m([[1, 2]], 3, "class:RHYME"), rd,
                      answers={0: f"L2: {fix}\nL3: {answer3}"})
        pend = (run[0]["after"] or {}).get("pending") or {}
        asked = (pend.get("kind"), [r["line"] for r in
                                    (pend.get("record") or {}).get("records", ())])
        tried.append(asked)
        if run[0]["kind"] == "asked" and asked == ("propose_batch", [2, 3]):
            break
    check("PREMISE: L2 and L3 are asked as one batch (of the drawn drafts the "
          f"engine was offered, {len(tried)} tried)",
          run[0]["kind"] == "asked" and asked == ("propose_batch", [2, 3]),
          str(tried))
    # The proposer's state after `json.loads(json.dumps(...))`, not the live
    # object (see `_inproc`), so the entry is checked as a next process would
    # read it back.
    st = run[-1].get("state") or {}
    disp = {d["line"]: d for d in st.get("dispositions") or ()}
    check("L2's accepted rewrite ended L3's repeated end word: L3 gets a "
          "`not_applied` disposition naming L2 — before the redesign nothing "
          "was written, so this fails there",
          sorted(disp) == [3]
          and all(d["disposition"] == "not_applied" and d["why"] == "closed"
                  and d["by"] == [2] for d in disp.values()),
          str(st.get("dispositions")))
    check("...and that answer is NOT in `outcomes`: the rejection history "
          "and the questions it feeds are exactly as before",
          not any(o["line"] == 3 for o in st.get("outcomes") or ())
          and any(o["line"] == 2 and o["accepted"]
                  for o in st.get("outcomes") or ()),
          str([(o["line"], o["accepted"]) for o in st.get("outcomes") or ()]))

    # (c) THE COUPLING TEST: the hook changes nothing about the walk.
    # REPINNED 2026-11-23 (owner's ruling of 22 Nov 2026: the same-first-word
    # check comes out). ~~An eight-line draft under AABBCCDD, the proposer
    # dropping each asked line's opening word~~: that walk passed lines by
    # only because one opener's rewrite closed the same-first-word flag on the
    # others. With the check gone it passed nothing by, and the premise below
    # failed while the coupling check still passed on a walk the hook never
    # saw. The draft is now the partner draft of (b), where L2's rewrite
    # closes L3.
    def scripted(with_hook):
        asked = []

        def propose(brief, lines, attempt, reasons=None, whole=()):
            asked.append((brief.line_no, attempt, brief.round_no))
            return fix if brief.line_no == 2 else lines[brief.line_no - 1]
        if with_hook:
            propose.skipped = lambda *a, **k: None
        rd = RV.ReviseDeclaration(max_rounds=2, attempts_per_line=1,
                                  backtrack_width=0,
                                  pursue=frozenset({"REPEAT_ACROSS_GROUPS"}))
        res = LP.revise_loop(Reviser(rdecl=rd), list(draft),
                             _m([[1, 2]], 3, "class:RHYME"), propose=propose)
        return asked, list(res.lines), res.stop_reason, [
            (r.round_no, [(a.line_no, a.accepted) for a in r.attempts],
             r.fixed_lines, r.resolved_elsewhere) for r in res.rounds]
    with_, without = scripted(True), scripted(False)
    check("THE COUPLING TEST: with the pass-by hook and without it, the walk "
          "asks the same questions in the same order and reaches the same "
          "draft, stop and round history — option B changes nothing about "
          "acceptance",
          with_ == without, f"{with_[:2]} vs {without[:2]}")
    check("PREMISE: that walk really passed lines by (resolved_elsewhere is "
          "non-empty), so the hook was exercised",
          any(r[3] for r in with_[3]), str(with_[3]))


# ---------------------------------------------------------------------------
# 3. group questions offer words
# ---------------------------------------------------------------------------

def _no_rhyme_couplet(tag):
    """-> a couplet whose two end words no dictionary word rhymes with: a
    drawn pair of lines with their end words swapped for two drawn words of
    that kind. MEASURED 2026-10-02, with a pair of such end words under
    `schema:perfect rhyme`: `brief(target_lines={2})` offered 0 words and
    called `_widen_pool` once and a limited `declared_offer` once. REPINNED
    2026-10-12 (`MISSING.md` M-319, owner ruling 2026-10-11): a declared
    perfect rhyme admits the promoted final, so an end word of two or more
    syllables is answered by words that end on its unstressed syllable; a
    monosyllable has nothing to promote, so the end words are drawn from
    monosyllables (`_rhymeless`). Whether the lexicon the engine offers from
    is wider than the dictionary is the engine's own matter."""
    words = CL.draw_words(2, tag, where=_rhymeless)
    bag = _Bag(tag, 10)
    return [_tail(bag.take(), d["word"]) for d in words]


def test_group_questions_offer_words():
    print("\n3. group questions offer NO words (D6 on #519, 2026-10-27)")
    from quality.propose import render_group
    tag = "test_loop_redesign/group_questions_offer_words"
    bag = _Bag(tag)
    couplet = list(bag.apart_pair())
    still_apart = _nudge(couplet[1])
    run = _Deferred(couplet, "AA", "--relation=class:RHYME", "--attempts=1",
                    "--backtrack=1")
    run.call()
    run.call(still_apart)
    st = run.read()
    prompt = (st.get("pending") or {}).get("prompt", "")
    check("PREMISE: the rejected line answer escalated to a group question "
          "on L1+L2", run.asked() == ("propose_group", [1, 2]), str(run.asked()))
    # Until 2026-10-27 this prompt printed L1's one-move menu, L2's line-
    # question OFFERED/FORBIDDEN lists and the search's proposed set.
    check("the group prompt prints no menu: no one-move list, no line-"
          "question lists, no OFFERED, OPTIONS or proposed set",
          prompt and not any(t in prompt for t in (
              "IF EVERY OTHER LINE KEEPS", "ON ITS OWN", "OFFERED",
              "OPTIONS", "SEARCH IS PROPOSING", "FORBIDDEN")),
          [l for l in prompt.splitlines()
           if any(t in l for t in ("OFFERED", "OPTIONS", "FORBIDDEN"))][:4])

    m_ab = _m("AABB", 4, "class:RHYME")
    aabb = list(bag.apart_pair()) + list(bag.apart_pair())
    b2 = [b for b in Reviser().brief(aabb, m_ab) if b.line_no == 2]
    check("PREMISE: L2 of a broken AABB draft has a brief",
          len(b2) == 1, str([b.line_no for b in Reviser().brief(aabb, m_ab)]))
    check("the line brief builds no place field to print",
          b2 and not b2[0].fields_by_slot and not b2[0].candidates,
          str(b2 and b2[0].fields_by_slot))

    seen = []
    rd = RV.ReviseDeclaration(max_rounds=1, attempts_per_line=1,
                              backtrack_width=1)
    no_rhyme = _no_rhyme_couplet(tag)
    LP.revise_loop(Reviser(rdecl=rd), list(no_rhyme),
                   _m("AA", 2, "schema:perfect rhyme"),
                   propose=lambda *a, **k: None,
                   propose_group=lambda gb: seen.append(gb))
    gf = [gb for gb in seen if getattr(gb, "path", "") == "group_first"]
    # Group-first was dispatched on an EMPTY offer field; with no field
    # computed, this couplet is asked its line question first.
    check("a couplet whose end words nothing rhymes with is no longer sent "
          "group-first on an empty offer field, and any group question it "
          "reaches prints no menu",
          not gf and all("OPTIONS" not in render_group(gb)
                         and "OFFERED" not in render_group(gb) for gb in seen),
          str([getattr(gb, "path", "?") for gb in seen]))



def test_escalation_asks_without_the_one_move_menu():
    print("\n3b. the escalation asks the same group question without building "
          "a one-move menu, and verify() still decides (#627, 2026-10-28)")
    # R2 measured test_verbs §59 at 8 min 4 s: tier 2 built
    # `member_place_field` (a trial song graded per candidate word) for
    # every member whose coupled menu was empty, and since D6 the group
    # question prints no `one_move`. On the old couplet the previous loop.py
    # called it twice and rendered the same question bytes.
    from quality.propose import render_group
    tag = "test_loop_redesign/escalation_asks_without_the_one_move_menu"
    calls = []
    real = RV.Reviser.member_place_field

    def counting(self, *a, **k):
        calls.append(a[2:4])
        return real(self, *a, **k)
    verifies = []
    real_verify = RV.Reviser.verify

    def counting_verify(self, *a, **k):
        out = real_verify(self, *a, **k)
        verifies.append(bool(out["accepted"]))
        return out
    rd = RV.ReviseDeclaration(max_rounds=1, attempts_per_line=1,
                              backtrack_width=1)
    # A drawn rhyming pair (L1, its partner) supplies the group answer that
    # fixes the couplet; L2 of the couplet and the answer that stays broken
    # are drawn lines apart from L1. Whether the engine ACCEPTS the rhyming
    # answer is its own judgement, so up to five pairs are drawn and the
    # first one it accepts is the one the checks run on.
    bag = _Bag(tag)

    def run_case(first, partner):
        couplet = [first, bag.take(lambda line: _apart(first, line))]
        still = (first, _nudge(couplet[1]))
        rhyming = (first, partner)
        outcomes = {}
        for name, answer in (("accepted", rhyming), ("refused", still)):
            asked = []
            verifies.clear()

            def pg(gb, answer=answer):
                asked.append((gb.path, tuple(gb.members), render_group(gb)))
                return answer
            res = LP.revise_loop(Reviser(rdecl=rd), list(couplet),
                                 _m("AA", 2, "class:RHYME"),
                                 propose=lambda *a, **k: still[1],
                                 propose_group=pg)
            outcomes[name] = (asked, list(res.lines), list(verifies))
        return couplet, rhyming, outcomes
    RV.Reviser.member_place_field = counting
    RV.Reviser.verify = counting_verify
    try:
        tried = 0
        for first, partner in _clear_pairs(5, tag):
            tried += 1
            calls.clear()
            couplet, rhyming, outcomes = run_case(first, partner)
            if outcomes["accepted"][1] == list(rhyming):
                break
    finally:
        RV.Reviser.member_place_field = real
        RV.Reviser.verify = real_verify
    acc, ref = outcomes["accepted"], outcomes["refused"]
    check("PREMISE: the line answer failed and the loop escalated to one "
          "group question on L1+L2",
          [a[:2] for a in acc[0]] == [("escalation", (1, 2))]
          and [a[:2] for a in ref[0]] == [("escalation", (1, 2))],
          str([a[:2] for a in acc[0] + ref[0]]))
    check("no one-move menu is built: member_place_field is never called",
          calls == [], str(calls))
    check("the question still carries the group's constraint: both members "
          "and the declared relation are in it",
          all("L1" in q and "L2" in q and "RHYME" in q
              for _p, _m2, q in acc[0] + ref[0]),
          acc[0][0][2][:300] if acc[0] else "")
    check("a rhyming answer is ACCEPTED by verify() and applied (of the "
          f"drawn pairs, {tried} tried)",
          acc[1] == list(rhyming) and True in acc[2], str(acc[1:]))
    check("a non-rhyming answer is REFUSED by verify() and the draft is kept",
          ref[1] == list(couplet) and ref[2] and not any(ref[2][-1:]),
          str(ref[1:]))


class _Suspend(Exception):
    def __init__(self, key, draft):
        super().__init__(str(key))
        self.key, self.draft = key, draft


def _drive(lines, mand, rd, use_cursor):
    """-> (questions asked, LoopResult, verify calls per call, answers)."""
    from quality.propose import render_line, render_group
    answers, asked, per_call = {}, [], []
    cursor = None
    real_verify = RV.Reviser.verify
    count = [0]

    def counting(self, *a, **k):
        count[0] += 1
        return real_verify(self, *a, **k)
    RV.Reviser.verify = counting
    try:
        for _call in range(400):
            live = {}
            count[0] = 0

            def propose(brief, cur, attempt, reasons=None, whole=()):
                k = ("L", brief.line_no, attempt, brief.round_no)
                if k in answers:
                    return answers[k]
                asked.append((k, render_line(brief, cur, whole=whole,
                                             attempt=attempt, reasons=reasons)))
                raise _Suspend(k, (brief, list(cur)))

            def propose_group(gb):
                text = render_group(gb)
                k = ("G", tuple(gb.members), gb.attempt,
                     getattr(gb.brief, "round_no", None), text)
                if k in answers:
                    return answers[k]
                asked.append((k[:4], text))
                raise _Suspend(k, (gb, list(gb.lines)))
            if use_cursor:
                propose.position = lambda d: live.update(ref=d)
            try:
                res = LP.revise_loop(Reviser(rdecl=rd), list(lines), mand,
                                     propose=propose,
                                     propose_group=propose_group,
                                     resume=cursor if use_cursor else None)
                per_call.append(count[0])
                return asked, res, per_call, answers
            except _Suspend as e:
                per_call.append(count[0])
                if use_cursor:
                    cursor = copy.deepcopy(live["ref"])
                obj, cur = e.draft
                if e.key[0] == "L":
                    words = cur[obj.line_no - 1].split()
                    cands = list(getattr(obj, "candidates", ()) or ())
                    if cands and e.key[2] == 0:
                        words[-1] = cands[0]
                    else:
                        words = _nudge(" ".join(words)).split()
                    answers[e.key] = " ".join(words)
                else:
                    answers[e.key] = tuple(cur[n - 1] for n in obj.members)
        raise AssertionError("the conversation did not end in 400 calls")
    finally:
        RV.Reviser.verify = real_verify


def test_resume_equals_replay():
    print("\n4. resume from the saved position equals replay (§2.0, T1, T2)")
    d = _drafts("test_loop_redesign/resume_equals_replay")
    cases = (("AABB", d["AABB"], _m("AABB", 4, "class:RHYME"), 1, 1),
             ("COUPLET", d["COUPLET"], _m("AA", 2, "class:RHYME"), 1, 1),
             ("EIGHT", d["EIGHT"], _m("AABBCCDD", 8, "class:RHYME"), 2, 0),
             ("LIVE", d["LIVE"], _m(LIVE_GROUPS, 4, "class:RHYME"), 1, 1))
    for name, lines, mand, att, back in cases:
        rd = RV.ReviseDeclaration(max_rounds=3, attempts_per_line=att,
                                  backtrack_width=back)
        try:
            a_rep, r_rep, v_rep, ans = _drive(lines, mand, rd, False)
            a_cur, r_cur, v_cur, _ = _drive(lines, mand, rd, True)
        except TypeError as e:          # the old revise_loop has no `resume`
            check(f"{name}: revise_loop resumes from a saved position", False,
                  str(e))
            continue

        def summary(r):
            return (list(r.lines), r.stop_reason,
                    [(x.round_no, [(a.line_no, a.tier, a.accepted, a.reason)
                                   for a in x.attempts],
                      x.fixed_lines, x.resolved_elsewhere) for x in r.rounds])
        check(f"{name}: resuming from the saved position asks exactly the "
              f"questions replay asks, byte for byte ({len(a_rep)} questions)",
              a_rep == a_cur and len(a_rep) >= 2,
              f"replay {len(a_rep)} vs cursor {len(a_cur)}")
        check(f"{name}: ...and reaches the same draft, stop and round history",
              summary(r_rep) == summary(r_cur),
              f"{summary(r_rep)[1]} vs {summary(r_cur)[1]}")
        check(f"{name}: T2 — resuming verifies each answer once ({sum(v_cur)} "
              f"verifies for {len(ans)} answers), where replay re-verified "
              f"({sum(v_rep)})",
              sum(v_cur) <= len(ans) and sum(v_rep) > sum(v_cur),
              f"cursor per call {v_cur}; replay per call {v_rep}")


# ---------------------------------------------------------------------------
# 5. resume equals replay through the real verb, and the cursor is bound
# ---------------------------------------------------------------------------

def _run_record(stdout):
    """-> the harness's own `lyric result` record (unpublished markers)."""
    for line in reversed(stdout.splitlines()):
        if "lyric result:" in line:
            return json.loads(line.split("lyric result:", 1)[1])
    return {}


def _converse(lines, scheme, flags, strip_cursor, calls=8):
    """Drive one deferred conversation with mechanical answers. ->
    (per-call [(prompt, outcomes, dispositions, stale, disclosure)],
    per-call run records)."""
    run = _Deferred(lines, scheme, *flags)
    seen, records = [], []
    answer = None
    for _ in range(calls):
        if strip_cursor and os.path.exists(run.state):
            st = run.read()
            st.pop("cursor", None)
            with open(run.state, "w") as fh:
                json.dump(st, fh)
        if answer is not None:
            st = run.read()
            st["pending"]["answer"] = answer
            with open(run.state, "w") as fh:
                json.dump(st, fh)
        p = subprocess.run(run.cmd, cwd=ROOT, capture_output=True, text=True,
                           timeout=1800)
        rec = _run_record(p.stdout)
        records.append(rec)
        st = run.read()
        disclosure = [ln for ln in p.stdout.splitlines()
                      if "PROPOSER: defer:" in ln]
        pend = st.get("pending") or {}
        seen.append((pend.get("prompt"),
                     [(o["line"], o["round"], o["accepted"], o["reasons"])
                      for o in st.get("outcomes", ())],
                     st.get("dispositions"), rec.get("stale_answers"),
                     [d.split(" — ", 1)[1] for d in disclosure]))
        if p.returncode != 4 or not pend:
            break
        kind, asked = run.asked()
        cur = st["accepted_lines"]
        if kind == "propose":
            answer = " ".join(cur[asked[0] - 1].split()[::-1])
        else:
            answer = "\n".join(f"L{n}: " + _nudge(cur[n - 1]) for n in asked)
    return seen, records, run


def test_resume_through_the_verb():
    print("\n5. resume equals replay through the real verb (§2.0, T1, T2, T7)")
    flags = ("--relation=class:RHYME", "--attempts=1", "--backtrack=1")
    tag = "test_loop_redesign/resume_through_the_verb"
    d = _drafts(tag)
    for name, lines, scheme in (("AABB", d["AABB"], "AABB"),
                                ("EIGHT", d["EIGHT"], "AABBCCDD")):
        cur_seen, cur_rec, _ = _converse(lines, scheme, flags, False)
        rep_seen, rep_rec, _ = _converse(lines, scheme, flags, True)
        check(f"{name}: every question, outcome, disposition, stale count and "
              f"disclosure line is the same resuming and replaying "
              f"({len(cur_seen)} calls)",
              cur_seen == rep_seen and len(cur_seen) >= 3,
              next((f"call {i}" for i, (a, b) in enumerate(zip(cur_seen, rep_seen))
                    if a != b), f"{len(cur_seen)} vs {len(rep_seen)} calls"))
        check(f"{name}: the resuming arm re-verified nothing on any call "
              f"(`replayed_answers` 0, resumed from the cursor after the "
              f"first) — the run record has no such field before the "
              f"redesign, so this fails there",
              all(r.get("replayed_answers") == 0 for r in cur_rec)
              and all(r.get("cursor_resumed") is True for r in cur_rec[1:]),
              str([(r.get("replayed_answers"), r.get("cursor_resumed"))
                   for r in cur_rec]))
        check(f"{name}: POSITIVE CONTROL — the replay arm did replay "
              f"(`replayed_answers` > 0 on some call, `cursor_stripped` "
              f"'missing')",
              any((r.get("replayed_answers") or 0) > 0 for r in rep_rec)
              and all(r.get("cursor_stripped") == "missing" for r in rep_rec[1:]),
              str([(r.get("replayed_answers"), r.get("cursor_stripped"))
                   for r in rep_rec]))

    # (b) T7 on the CLI. Each case answers the pending question, because a
    # call that only re-reads an unanswered question never reaches the loop.
    def answer_pending(run):
        st = run.read()
        kind, asked = run.asked()
        cur = st["accepted_lines"]
        st["pending"]["answer"] = (
            " ".join(cur[asked[0] - 1].split()[::-1]) if kind == "propose"
            else "\n".join(f"L{n}: {cur[n - 1]}" for n in asked))
        return st
    _, _, run = _converse(d["AABB"], "AABB", flags, False, calls=2)
    st = answer_pending(run)
    st["answered"]["propose"][0]["text"] = d["BAG"].take()
    with open(run.state, "w") as fh:
        json.dump(st, fh)
    p = subprocess.run(run.cmd, cwd=ROOT, capture_output=True, text=True,
                       timeout=1800)
    rec = _run_record(p.stdout)
    check("T7: an edited earlier answer drops the cursor — the run replays "
          "and says `cursor_stripped: digest`",
          rec.get("cursor_stripped") == "digest"
          and rec.get("cursor_resumed") is False, str(rec)[:300])
    _, _, run = _converse(d["AABB"], "AABB", flags, False, calls=2)
    st = answer_pending(run)          # read before the file is reopened for writing
    with open(run.state, "w") as fh:
        json.dump(st, fh)
    other = list(run.cmd)
    other[other.index("--attempts=1")] = "--attempts=2"
    p = subprocess.run(other, cwd=ROOT, capture_output=True, text=True,
                       timeout=1800)
    rec = _run_record(p.stdout)
    check("T7: the same state under another argv drops the cursor — "
          "`cursor_stripped: run_key`",
          rec.get("cursor_stripped") == "run_key"
          and rec.get("cursor_resumed") is False, str(rec)[:300])


# ---------------------------------------------------------------------------
# 6-7. Safe-point stops and kills, with the real deferred proposer in-process
# ---------------------------------------------------------------------------

class _Kill(Exception):
    """A simulated kill: the call dies before the step, and only what it has
    already printed survives (the connector keeps its last checkpoint)."""


class _StopAt(LP.Deadline):
    """Stops (or kills) before the k-th costly step of ONE call. A position,
    never a time: the tests assert where a run stopped, not how long it
    took (§2.3b, B11). With k None it never stops and only logs the steps."""

    def __init__(self, k=None, kill=False):
        super().__init__(None)
        self.k, self.kill, self.n, self.steps = k, kill, 0, []

    def should_stop(self):
        self.n += 1
        if self.k is not None and self.n == self.k:
            if self.kill:
                raise _Kill(self.n)
            return True
        return False

    def step(self, name, fn, *a, **kw):
        self.steps.append(name)
        return super().step(name, fn, *a, **kw)


def _position(st):
    """The connector's `positionOf`, read off a state (§2.8 E)."""
    loop = (st.get("cursor") or {}).get("loop") or {}
    pend = st.get("pending")
    return json.dumps([loop.get("phase"), loop.get("round"), loop.get("at"),
                       len(loop.get("menus") or ()),
                       len(st.get("outcomes") or ()),
                       len(st.get("group_outcomes") or ()),
                       len(st.get("dispositions") or ()),
                       None if not pend else {"kind": pend.get("kind"),
                                              "record": pend.get("record")}],
                      sort_keys=True)


def _inproc(lines, mand, rd, plan=None, strip=(), calls=200, answers=None):
    """Drive a deferred conversation in-process with the real `defer:`
    proposer, the way the verb and the connector do: one proposer per call,
    bound to the run, the state file written on a question or a stop, and on
    a kill only the last printed checkpoint kept. `plan` maps a call index to
    (k, kill); `strip` names the calls whose saved position is deleted first;
    `answers` maps a call index to the answer its question gets in place of
    the default one. Between calls the state is carried as JSON, through the
    state file. The last call's dict also holds the proposer's final `state`
    (its dispositions and outcomes), which no file receives, so it is taken
    after `json.loads(json.dumps(...))`: what it holds has been through JSON
    as a state file's contents would be, not read off the live object.
    -> list of per-call dicts."""
    import contextlib
    import io
    import lyric_harness as LH
    plan = plan or {}
    answers = answers or {}
    d = tempfile.mkdtemp(prefix="loop-redesign-inproc-")
    path = os.path.join(d, "state.json")

    def read():
        with open(path) as fh:
            return json.load(fh)

    def write(st):
        with open(path, "w") as fh:
            json.dump(st, fh, indent=2)
    out = []
    for call in range(calls):
        if call in strip and os.path.exists(path):
            st = read()
            st.pop("cursor", None)
            write(st)
        before = read() if os.path.exists(path) else None
        k, kill = plan.get(call, (None, False))
        dl = _StopAt(k, kill)
        buf = io.StringIO()
        rec = {"call": call, "steps": dl.steps, "before": before}
        with contextlib.redirect_stdout(buf):
            propose, propose_group, disc = LH._defer_proposer(
                path, lines=list(lines))
            resume = disc.bind("t45-run", "t45-scorer")
            disc.set_deadline(dl)
            try:
                res = LP.revise_loop(Reviser(rdecl=rd), list(lines), mand,
                                     propose=propose,
                                     propose_group=propose_group,
                                     resume=resume, deadline=dl)
                rec.update(kind="done", result=res,
                           state=json.loads(json.dumps(disc.state)))
            except LH._NeedProposal as need:
                write(disc.state)
                rec.update(kind="asked", prompt=need.prompt)
            except LP.SafePointStop as stop:
                disc.stopped(stop.step)
                write(disc.state)
                rec.update(kind="stopped", step=stop.step)
            except _Kill:
                cps = [json.loads(ln.split("lyric checkpoint:", 1)[1])
                       for ln in buf.getvalue().splitlines()
                       if "lyric checkpoint:" in ln]
                if cps:
                    st = cps[-1]
                    st.pop("transport_token", None)
                    write(st)
                rec.update(kind="killed", checkpoints=len(cps))
        rec["record"] = disc.record()
        rec["after"] = read() if os.path.exists(path) else None
        out.append(rec)
        if rec["kind"] == "done":
            return out
        if rec["kind"] == "asked":
            st = read()
            pend = st["pending"]
            cur = st["accepted_lines"]
            r = pend["record"]
            if call in answers:
                pend["answer"] = answers[call]
            elif pend["kind"] == "propose":
                pend["answer"] = " ".join(cur[r["line"] - 1].split()[::-1])
            else:
                asked = ([x["line"] for x in r["records"]]
                         if pend["kind"] == "propose_batch" else r["members"])
                pend["answer"] = "\n".join(
                    f"L{n}: " + _nudge(cur[n - 1]) for n in asked)
            write(st)
    raise AssertionError(f"the conversation did not end in {calls} calls")


def _summary(r):
    return (list(r.lines), r.stop_reason,
            [(x.round_no, [(a.line_no, a.tier, a.accepted, a.reason)
                           for a in x.attempts],
              x.fixed_lines, x.resolved_elsewhere) for x in r.rounds])


def _prompts(run):
    return [c["prompt"] for c in run if c["kind"] == "asked"]


def _first_between(run, name):
    """-> (call, k) of the first step `name` whose previous step in the same
    call, leaving out a menu's own `place` steps, was also `name` — a stop
    between two members' menus — or None."""
    for c in run:
        prev = None
        for i, step in enumerate(c["steps"]):
            if step == "place":          # a menu's own places (option B)
                continue
            if step == name and prev == name:
                return c["call"], i + 1
            prev = step
    return None


def _first(run, name, skip_calls=0):
    for c in run[skip_calls:]:
        if name in c["steps"]:
            return c["call"], c["steps"].index(name) + 1
    return None


def test_safe_point_stops():
    print("\n6. a call that nears its deadline stops at a safe point and the "
          "next call finishes the same run (§2.3b, §2.8 E; T4)")
    # REPINNED 2026-11-24 (owner's ruling of 22 Nov 2026: the same-first-word
    # check comes out). ~~An eight-line batch case~~: its odd lines were a
    # batch whose menus were built member by member. With the check gone its
    # batch builds no menu at all (steps [['grade', 'grade'], ['grade',
    # 'grade', 'verdict', 'grade']], revision-loop shard 3/4 of run
    # 45347222528). The partner draft (`_partners`), pursuing the repeated end
    # word as section 2(b) does, asks L2 and L3 as one batch and builds their
    # two menus one after the other (MEASURED 2026-11-24: call 0's steps
    # 'grade', 'grade', 'menu', 'menu'). Whether the engine builds the two
    # menus is its own judgement, so the first drawn partner draft whose
    # uninterrupted run does is used.
    tag = "test_loop_redesign/safe_point_stops"
    d = _drafts(tag)
    rd_partner = RV.ReviseDeclaration(
        max_rounds=2, attempts_per_line=1, backtrack_width=0,
        pursue=frozenset({"REPEAT_ACROSS_GROUPS"}))
    m_partner = _m([[1, 2]], 3, "class:RHYME")
    partner = None
    for draft, fix, answer3 in _partners(tag):
        partner = draft
        try:
            if _first_between(_inproc(draft, m_partner, rd_partner),
                              "menu") is not None:
                break
        except TypeError:
            break
    cases = (("PARTNER batch", partner, m_partner, rd_partner, "menu"),
             ("COUPLET group", d["COUPLET"], _m("AA", 2, "class:RHYME"),
              RV.ReviseDeclaration(max_rounds=2, attempts_per_line=1,
                                   backtrack_width=1), "member menu"),
             ("LIVE group", d["LIVE"], _m(LIVE_GROUPS, 4, "class:RHYME"),
              RV.ReviseDeclaration(max_rounds=2, attempts_per_line=1,
                                   backtrack_width=1), "member menu"))
    for name, lines, mand, rd, between in cases:
        try:
            base = _inproc(lines, mand, rd)
        except TypeError as e:          # no `deadline` before the redesign
            check(f"{name}: revise_loop takes a deadline", False, str(e))
            continue
        want = (_prompts(base), _summary(base[-1]["result"]))
        stops = [("before the call's first grade", (1, 1))]
        for label, where in (("between two members' menus",
                              _first_between(base, between)),
                             ("between an answer and its verdict",
                              _first(base, "verdict", skip_calls=1)),
                             ("before a menu", _first(base, "menu"))):
            if where is not None:
                stops.append((label, where))
        if between == "menu":
            check(f"{name}: the uninterrupted run builds a batch's menus "
                  f"member by member ('menu' twice in a row), so a stop "
                  f"between them can be placed",
                  _first_between(base, between) is not None,
                  str([c["steps"] for c in base])[:400])
        for label, (call, k) in stops:
            run = _inproc(lines, mand, rd, plan={call: (k, False)})
            got = (_prompts(run), _summary(run[-1]["result"]))
            st = next((c for c in run if c["kind"] == "stopped"), None)
            check(f"{name}: a stop {label} (call {call}, step {k}) exits "
                  f"stopped, and the stopped state holds a saved position",
                  st is not None and bool((st["after"] or {}).get("cursor")),
                  str([c["kind"] for c in run]))
            if st is None:
                continue
            nxt = run[run.index(st) + 1]
            check(f"{name}: ...the next call, with no answer, resumes from "
                  f"it and re-verifies nothing",
                  nxt["record"].get("cursor_resumed") is True
                  and nxt["record"].get("replayed_answers") == 0,
                  str(nxt["record"]))
            check(f"{name}: ...and every question is byte-identical to the "
                  f"uninterrupted run's, with the same draft, stop and "
                  f"rounds ({len(want[0])} questions)",
                  got == want,
                  f"{len(got[0])} vs {len(want[0])} questions; "
                  f"{got[1][1]} vs {want[1][1]}")
            if label == "between two members' menus":
                built = len(((st["after"].get("cursor") or {}).get("loop")
                             or {}).get("menus") or ())
                check(f"{name}: ...the stopped state keeps the menu already "
                      f"built for the first member ({built} saved)",
                      built >= 1)


def test_group_menus_resume_member_by_member():
    """§2.8 E (S11), at the mechanism: a group question's one-move menus are
    built through the loop's own reviser proxy, one costly step per member,
    and saved by draft. A stop before the second member's menu keeps the
    first; a fresh proxy that loads the saved menus builds only the second,
    and both equal the uninterrupted ones. None of this fixture's whole runs
    asks a group question whose members both need a menu, so it is driven
    here directly."""
    lines = _drafts("test_loop_redesign/group_menus_resume_member_by_member")["LIVE"]
    mand = _m(LIVE_GROUPS, 4, "class:RHYME")
    R = Reviser()
    want = [R.member_place_field(list(lines), mand, ln, gi)
            for ln, gi in ((1, 0), (3, 2))]
    live = {}
    first = LP._VerdictCache(R, {}, live, deadline=_StopAt(2))
    got1 = first.member_place_field(list(lines), mand, 1, 0)
    try:
        first.member_place_field(list(lines), mand, 3, 2)
        stopped = False
    except LP.SafePointStop as stop:
        stopped = stop.step == "member menu"
    saved = json.loads(json.dumps(first.menus_on(lines)))
    check("a stop falls before the second member's menu, and the first "
          "member's menu is saved", stopped and len(saved) == 1,
          f"stopped {stopped}, saved {len(saved)}")
    built = []
    second = LP._VerdictCache(R, {}, {}, deadline=_StopAt(None))
    second.load_menus(saved)
    got = [second.member_place_field(list(lines), mand, ln, gi)
           for ln, gi in ((1, 0), (3, 2))]
    built = second._deadline.steps
    check("...the next call builds only the missing menu (one costly step)",
          built == ["member menu"], str(built))
    check("...and both menus equal the uninterrupted ones, field for field",
          got1 == want[0] and got == want, "menus differ")


#: A line that binds at TWO places (its second word and its end), so its
#: menu was built place by place. MEASURED 2026-10-03: `brief(target_lines=
#: {1})` gave L1 the places `1.T2` (0 words offered) and its end (24).
#: REPINNED 2026-11-23 (owner's ruling of 22 Nov 2026: the same-first-word
#: check comes out). ~~A draft whose L1 was flagged only by that check (two
#: of the three lines opened on one word), with groups [["1.T2", 2], [1,
#: 3]]~~: with it gone L1 had no brief, and the byte-identical check below
#: compared two empty results. A broken pair is flagged on its later line, so
#: the line that binds at two places is now the later member of both groups:
#: L3, at its second word against L1's end and at its end against L2's.
#: MEASURED 2026-11-23: `brief(target_lines={3})` gives L3 two
#: SCHEME_VIOLATION flags, group A [1, 3] at one end word and group B [2, 3]
#: at another.
#:
#: DRAWN (1 Dec 2026): L3's second word and L1's end word are apart, and so
#: are L3's end word and L2's, by the dictionary; whether the engine binds
#: L3 at both places is its own judgement (a second word it will not bind at
#: leaves one place), so the first drawn L3 for which it does is used.
TWO_PLACES_GROUPS = [["3.T2", 1], [2, 3]]


def _two_places(tag, tries=8):
    """-> ([L1, L2, L3], brief of L3 or None): the first of `tries` drawn
    drafts for which the engine's brief of L3 answers both groups."""
    bag = _Bag(tag)
    mand = _m(TWO_PLACES_GROUPS, 3, "class:RHYME")
    for _ in range(tries):
        l3 = bag.take(lambda line: len(CL.words_of(line)) >= 2)
        lines = [bag.take(lambda line: _apart(CL.words_of(l3)[1], line)),
                 bag.take(lambda line: _apart(l3, line)), l3]
        want = Reviser().brief(list(lines), mand, target_lines={3})
        if (len(want) == 1 and want[0].line_no == 3
                and [lab for lab, _mem, _prs in want[0].must_answer]
                == ["A", "B"]):
            break
    return lines, want


def test_menus_resume_place_by_place():
    """Option B (owner ruling 2026-10-03) saved a line's menu place by place,
    so a stop between two places lost nothing. Since 2026-10-27 (D6 on #519)
    a brief builds no menu at all, so there is no place step to stop between
    and nothing of a menu to save; this pins that, and that the question is
    the same whether or not a cache stands in between."""
    from quality.propose import render_line
    print("\n9. a brief builds no menu, so no place step is taken or saved "
          "(D6, 2026-10-27; was §2.3b option B)")
    mand = _m(TWO_PLACES_GROUPS, 3, "class:RHYME")
    lines, want = _two_places("test_loop_redesign/menus_resume_place_by_place")
    check("PREMISE: the line that binds at two places has a brief, and it "
          "answers both of its groups",
          len(want) == 1 and want[0].line_no == 3
          and [lab for lab, _mem, _prs in want[0].must_answer] == ["A", "B"],
          str([(b.line_no, b.must_answer) for b in want]))
    cache = LP._VerdictCache(Reviser(), {}, {}, deadline=_StopAt(None))
    got = cache.brief(list(lines), mand, target_lines={3})
    check("no place step is taken and no place menu is saved",
          "place" not in cache._deadline.steps
          and not any("'place'" in k for k, _ in cache.menus_on(lines)),
          f"steps {cache._deadline.steps}")
    check("...and the question is byte-identical with or without the cache",
          got and want
          and render_line(got[0], list(lines)) == render_line(want[0],
                                                              list(lines)))

def test_kills_keep_the_run():
    print("\n7. a killed call keeps the run; repeated kills at one position "
          "are reported, never refused (§2.3c-d, §2.8 E; T5)")
    lines = _drafts("test_loop_redesign/kills_keep_the_run")["AABB"]
    mand = _m("AABB", 4, "class:RHYME")
    rd = RV.ReviseDeclaration(max_rounds=3, attempts_per_line=1,
                              backtrack_width=1)
    try:
        base = _inproc(lines, mand, rd)
    except TypeError as e:
        check("revise_loop takes a deadline", False, str(e))
        return
    want = (_prompts(base), _summary(base[-1]["result"]))
    # (a) a kill between an answer and its verdict, then a no-answer call
    where = _first(base, "verdict", skip_calls=1)
    call, k = where
    run = _inproc(lines, mand, rd, plan={call: (k, True)})
    killed = run[call]
    nxt = run[call + 1]
    check("a call killed before judging an answer leaves a checkpoint with a "
          "saved position", killed["kind"] == "killed"
          and bool((killed["after"] or {}).get("cursor")),
          str(killed["kind"]))
    check("...the next call resumes from it and re-verifies nothing (T2's "
          "count)", nxt["record"].get("cursor_resumed") is True
          and nxt["record"].get("replayed_answers") == 0, str(nxt["record"]))
    check("...and the run asks the same questions and ends the same way",
          (_prompts(run), _summary(run[-1]["result"])) == want)
    # (b) a full replay killed partway keeps the furthest draft (B5)
    call2 = max(c["call"] for c in base if c["kind"] == "asked")
    replay_steps = len(base[call2]["steps"])
    run = _inproc(lines, mand, rd, plan={call2: (max(2, replay_steps // 2), True)},
                  strip={call2})
    killed = run[call2]
    inc = (killed["before"] or {}).get("accepted_lines")
    check("a full replay killed partway keeps the incoming accepted lines "
          "(never a draft from behind the frontier) and a saved position",
          killed["kind"] == "killed"
          and (killed["after"] or {}).get("accepted_lines") == inc
          and bool((killed["after"] or {}).get("cursor")),
          f"{killed['kind']}; {(killed['after'] or {}).get('accepted_lines')} "
          f"vs {inc}")
    check("...and the next call resumes from the replay's position to the "
          "same end", run[call2 + 1]["record"].get("cursor_resumed") is True
          and (_prompts(run), _summary(run[-1]["result"])) == want)
    # (c) three kills at the same step leave the same position three times —
    # what the connector counts as `no_progress_calls` — and a fourth call
    # with time to spare still finishes the run: nothing is refused.
    call3 = 1
    run = _inproc(lines, mand, rd,
                  plan={call3: (1, True), call3 + 1: (1, True),
                        call3 + 2: (1, True)})
    pos = [_position(run[c]["after"]) for c in (call3, call3 + 1, call3 + 2)]
    check("three calls killed before their first grade end at one position "
          "(the connector reports `no_progress_calls`)",
          all(run[c]["kind"] == "killed" for c in (call3, call3 + 1, call3 + 2))
          and len(set(pos)) == 1, str(pos)[:300])
    check("...and the next call, with time, advances and finishes the same "
          "run", _position(run[call3 + 3]["after"]) != pos[0]
          and (_prompts(run), _summary(run[-1]["result"])) == want)


class _Runaway(Exception):
    pass


def test_a_cycle_stops_as_no_progress():
    """Fix pass, 2026-12-07 (R2's r17): a run whose rounds each accept a
    repair and hand back a draft an earlier round opened on is cycling, and
    with `max_rounds` None it never returned. A round that opens on a draft
    two earlier rounds opened on now stops the run as `no_progress`.

    Drawn: a line, and two more lines whose end words rhyme with neither its
    end word nor each other's (the drawing tool's own end key), so the
    declared rhyme on lines 1 and 2 stays violated whichever of the two
    stands on line 2. The writer swaps line 2 between those two lines each
    time it is asked, and the verifier accepts every swap, so every round
    counts as progress and the draft goes back and forth. (The loop puts
    the pair's question to its second line, so that is the line swapped.)
    The writer stops
    the test after 60 questions, so a run that cycles fails here rather
    than running on."""
    print("\n10. a cycle of accepted repairs stops as no progress")
    drawn = CL.lines(24, "loop/cycle",
                     CL.filter_from("5-8", plain=True, is_readable=True))
    keys = {line: CL.end_key(line, "rhyme") for line in drawn}
    tail = next(line for line in drawn if keys[line])
    others = []
    for line in drawn:
        if (line != tail and keys[line] and keys[line] != keys[tail]
                and all(keys[line] != keys[o] for o in others)):
            others.append(line)
        if len(others) == 2:
            break
    check("the draw found a line and two lines that rhyme with neither it "
          "nor each other", len(others) == 2, CL.said())
    if len(others) < 2:
        return
    a, b = others

    class Accepting(Reviser):
        def verify(self, before, after, mandate=None, targeted=None,
                   **kw):
            out = super().verify(before, after, mandate=mandate,
                                 targeted=targeted, **kw)
            out["accepted"] = True
            return out

    asked = []

    def writer(brief, lines, attempt, reasons=None, whole=()):
        asked.append(brief.line_no)
        if len(asked) > 60:
            raise _Runaway()
        if brief.line_no != 2:
            return None
        return b if lines[1] == a else a

    m = SC.mandate("AA", n_lines=2, default_relation="class:RHYME")
    rd = RV.ReviseDeclaration(max_rounds=None, attempts_per_line=1)
    try:
        res = LP.revise_loop(Accepting(rdecl=rd), [tail, a], m,
                             propose=writer)
    except _Runaway:
        res = None
    check("the run returns before the writer has been asked 60 times",
          res is not None, f"asked {len(asked)} times")
    if res is None:
        return
    check("...and stops as no progress, on a draft it had opened on twice "
          "before", res.stop_reason == "no_progress"
          and list(res.lines) in ([tail, a], [tail, b]),
          f"{res.stop_reason}, {len(res.rounds)} rounds")
    check("...after four rounds: two visits to each of the two drafts",
          len(res.rounds) == 4, f"{len(res.rounds)} rounds")

    # 3PO's review of #1067: the same conversation with ONE PAUSE EACH
    # ROUND. An interview writer suspends at every question and the next
    # call resumes from the saved position, so a cycle record kept in one
    # call only never saw a third visit. It must stop where the continuous
    # run stops: the same rounds, the same questions, no_progress.
    answers, asked_s, cursor, res_s = {}, [], None, None
    for _call in range(200):
        live = {}

        def paused(brief, lines, attempt, reasons=None, whole=()):
            if brief.line_no != 2:
                return None
            k = (brief.round_no, tuple(lines))
            if k in answers:
                return answers[k]
            asked_s.append(brief.line_no)
            if len(asked_s) > 60:
                raise _Runaway()
            answers[k] = b if lines[1] == a else a
            raise _Suspend(k, None)
        paused.position = lambda d: live.update(ref=d)
        try:
            res_s = LP.revise_loop(Accepting(rdecl=rd), [tail, a], m,
                                   propose=paused, resume=cursor)
            break
        except _Suspend:
            cursor = copy.deepcopy(live["ref"])
        except _Runaway:
            break
    check("paused and resumed every round, the run still stops as no "
          "progress, after the same rounds and questions as the continuous "
          "run", res_s is not None and res_s.stop_reason == "no_progress"
          and len(res_s.rounds) == len(res.rounds)
          and len(asked_s) == len(asked),
          f"{getattr(res_s, 'stop_reason', None)}, "
          f"{len(getattr(res_s, 'rounds', ()) or ())} rounds, asked "
          f"{len(asked_s)} (continuous: {len(res.rounds)} rounds, asked "
          f"{len(asked)})")

    # 3PO's re-review of #1067, the capacity check: the saved record holds a
    # digest per draft, never the draft's text, so it stays small however
    # long the drafts are. The paused run's last saved position keys every
    # draft by a 64-hex digest; and the record for 16 distinct drafts of 150
    # lines of 512 characters (built from drawn lines) is a few kilobytes,
    # where the drafts' text alone would pass the connector's 1,179,648-byte
    # continuation limit (`mcp/state_codec.js`).
    saved = (cursor or {}).get("opened") or []
    check("the saved cycle record keys every draft by a 64-hex digest, not by "
          "its text", bool(saved) and all(
              isinstance(d, str) and len(d) == 64
              and all(c in "0123456789abcdef" for c in d) for d, _n in saved),
          saved[:2])
    long_line = (" ".join(drawn) * 10)[:512]
    drafts = [[f"{k} {i} {long_line}"[:512] for i in range(150)]
              for k in range(16)]
    record = json.dumps([[LP._draft_key(d), 2] for d in drafts])
    text = json.dumps([[d, 2] for d in drafts])
    check("16 drafts of 150 lines x 512 characters cost the record a few "
          "kilobytes, where their text would pass the continuation limit",
          len(record.encode()) < 4096 and len(text.encode()) > 1179648,
          f"record {len(record.encode())} bytes, text {len(text.encode())} bytes")


if __name__ == "__main__":
    # Dealt and timed through `quality/shard.py`, the one idiom (M-244):
    # TEST_LOOP_REDESIGN_SHARD=k/n runs the sections whose index is k-1 mod n.
    # In run 47556922569, the through-the-verb replay took 488s and the
    # batch answer section took 79s on the same shard. Put the batch answer
    # on the lighter fourth shard and keep the short escalation on the second.
    from quality.shard import run_sections
    _SECTIONS = (test_verify_reads_no_offer,
                 test_escalation_asks_without_the_one_move_menu,
                 test_group_questions_offer_words,
                 test_every_batch_answer_has_a_standing,
                 test_resume_equals_replay,
                 test_resume_through_the_verb,
                 test_safe_point_stops,
                 test_kills_keep_the_run,
                 test_group_menus_resume_member_by_member,
                 test_menus_resume_place_by_place,
                 test_a_cycle_stops_as_no_progress)
    sys.exit(run_sections(_SECTIONS, "TEST_LOOP_REDESIGN_SHARD", FAILS,
                          "ALL PASS"))
