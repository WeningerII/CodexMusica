#!/usr/bin/env python3
"""Regressions for the capacity layer (quality/capacity.py).

THE ONE CLAIM THAT MATTERS is NO DRIFT FROM THE GRADER: capacity's
families are explicitly only first-reading construction pools, their tier-1
classes the grader's own homeoteleuton classes, and every committed
witness a group the REAL Reviser still accepts — because a capacity
table that disagrees with the judge is a rumor with a checksum. The
second claim is the doctrine boundary: this layer states ceilings and
never grades a draft (stage 2 is deliberately unbuilt).

Sections:
  1  the anchor mirrors the grader — same-family pairs grade as perfect
     rhymes, the feminine-anchor cases split exactly as _spelled_rime's
     record says, and different families do not rhyme
  2  tier 1 is the grader's tier 1 — a same-class pair carries
     HOMEOTELEUTON in a real grade; different classes of one family
     do not
  3  THE CROWN — the committed artifact's sample witnesses re-grade
     clean through Reviser.inspect, and the ADOPTED constants re-derive
     from the committed table
  4  determinism and the population's declared bounds
  5  the verb — dispatch, WORD lookup, --top, refusals

Run: python3 quality/test_capacity.py
"""

import functools
import io
import os
import random
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)

from quality import capacity as CAP  # noqa: E402
from quality import corpus_lines as CL  # noqa: E402
from quality import frequency as FREQ  # noqa: E402
from quality.revise import Reviser  # noqa: E402
from lyric_harness import Declaration, Lexicon, _SCREEN_CARRIERS  # noqa: E402
import quality.schemes as SC  # noqa: E402

FAILURES = []
R = Reviser()


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


def fam(word):
    phones, oov = R.lex.transcribe_word(word)
    assert not oov, word
    return CAP._rime_key(phones)


# ---------------------------------------------------------------------------
# THE WORDS ARE DRAWN, NOT TYPED (2026-12-11). Every word this file grades is
# drawn by a stated rule, by seed (`CL.seed()`, set with the environment
# variable named by `CL.SEED_ENV`), from the staged dictionary's own readings
# and the song collection's line-final words. Each rule is checked as a
# PREMISE before its claim is asked, so a draw that does not fit fails by
# name instead of passing by luck. The two carrier lines are the program's
# own screen carriers (`lyric_harness._SCREEN_CARRIERS`), read, not respelled.
# ---------------------------------------------------------------------------

#: A vowel the reader hears differently before an R that closes its syllable:
#: the NEAR (IA), SQUARE (EA) and CURE (UA) vowels the rhyme key respells in
#: place (M-322; section 11's eighteen-families check states the same
#: inventory). Declared here, from that documentation, not read from the
#: code it checks.
HEARD_BEFORE_R = {"EH": "EA", "AE": "EA", "EY": "EA", "IH": "IA", "IY": "IA",
                  "UH": "UA", "UW": "UA"}


@functools.lru_cache(maxsize=1)
def readings():
    """-> {word: [phones, ...]}: every reading the staged `cmudict.dict`
    lists for a word, in its order (`CL.cmudict` keeps the first alone)."""
    out = {}
    with open(os.path.join(CL.ROOT, "cmudict.dict"), encoding="utf-8") as f:
        for line in f:
            parts = line.split("#")[0].split()
            if len(parts) < 2 or line.startswith(";;;"):
                continue
            w = re.sub(r"\(\d+\)$", "", parts[0]).lower()
            r = tuple(parts[1:])
            if r not in out.setdefault(w, []):
                out[w].append(r)
    return out


def _vowels(ph):
    return [i for i, p in enumerate(ph) if p[-1].isdigit()]


def _anchor(ph):
    """-> the index of the last prominent vowel: the last one stressed
    (primary or secondary), else the last vowel."""
    v = _vowels(ph)
    if not v:
        return None
    return next((i for i in reversed(v) if ph[i][-1] in "12"), v[-1])


def heard_key(ph):
    """-> the rime a reading is heard on: its phones from the last prominent
    vowel on, stress marks dropped, each vowel respelled by HEARD_BEFORE_R
    when an R follows it and no vowel follows that R (the R closes the
    syllable)."""
    a = _anchor(ph)
    if a is None:
        return None
    out = []
    for i in range(a, len(ph)):
        p = ph[i].rstrip("012")
        if (ph[i][-1].isdigit() and i + 1 < len(ph) and ph[i + 1] == "R"
                and not (i + 2 < len(ph) and ph[i + 2][-1].isdigit())):
            p = HEARD_BEFORE_R.get(p, p)
        out.append(p)
    return tuple(out)


def _coda(ph):
    return tuple(ph[_vowels(ph)[-1] + 1:])


def _onset(ph):
    """-> the phone before the last prominent vowel ('' at a word's start
    or after a vowel)."""
    a = _anchor(ph)
    return "" if a == 0 or ph[a - 1][-1].isdigit() else ph[a - 1]


def _one(w):
    """-> the word's one reading, or None when the dictionary lists another
    or none."""
    r = readings().get(w, [])
    return r[0] if len(r) == 1 else None


def _mono(w):
    """A word of letters with one reading, of one stressed syllable."""
    p = _one(w)
    return (bool(p) and w.isalpha() and len(_vowels(p)) == 1
            and p[_anchor(p)][-1] == "1")


def tail(w):
    """-> the word's letters from its one run of vowel letters to its end,
    for a word of the letters a-z without y whose letters hold exactly one
    run of a, e, i, o, u once a final e after a consonant is set aside
    (that e stays in the result); None for every other word. Two words spelled the
    same from the vowel on share it; this is the test's own spelling rule,
    not the grader's `_spelled_rime`."""
    if not re.fullmatch(r"[a-xz]+", w):
        return None
    core = (w[:-1] if len(w) > 2 and w[-1] == "e" and w[-2] not in "aeiou"
            else w)
    runs = re.findall(r"[aeiou]+", core)
    if len(runs) != 1:
        return None
    return w[core.index(runs[0]):]


def seen_as_partners(a, b):
    """The song table has seen one of the two answer the other as its
    line-final rhyme partner (`FREQ.LAYER.conditional`, the counts the
    modal ban reads; a partner it has never seen cannot be in that ban's
    head, `Reviser.modal_head_evidenced`)."""
    def n(call, partner):
        return FREQ.LAYER.conditional("eng-song", call,
                                      scoring=FREQ.UNSEEN).get(partner, 0)
    return n(a, b) > 0 or n(b, a) > 0


@functools.lru_cache(maxsize=1)
def population():
    return frozenset(CAP.population(R.lex))


def _rng(tag):
    return random.Random(f"{CL.seed()}/capacity/{tag}")


def _pairs(tag, first, partner):
    """-> (a, b), ... : a from the collection's line-final words that
    `first` keeps, in an order drawn by seed; b drawn from the words of the
    OTHER files that `first` keeps and `partner(a, b)` accepts. Each a with
    no partner is passed over."""
    pool = CL._word_pool(first)
    files = sorted(pool)
    r = _rng(tag)
    order = sorted((f, w) for f in files for w in pool[f])
    r.shuffle(order)
    for f, a in order:
        cands = sorted({b for g in files if g != f for b in pool[g]
                        if b != a and partner(a, b)})
        if cands:
            yield a, r.choice(cands)


def _first(tag, first, partner):
    for pair in _pairs(tag, first, partner):
        return pair
    raise CL.PoolTooSmall(f"{tag}: no line-final word has a partner")


def _rhymes(a, b):
    """The two one-reading words are heard on one rime, each after another
    onset (so not one sound: no homophone, no rime riche)."""
    pa, pb = _one(a), _one(b)
    return heard_key(pa) == heard_key(pb) and _onset(pa) != _onset(pb)


def _plain(w):
    """A one-syllable word of the population that `tail` reads, with no W
    or Y sound just before its vowel. Without that last premise, measured
    2026-12-11 over every pair the three draws below can return: the grader
    read 192 of 6,671 pairs that `tail` spells apart as one spelled ending,
    and 3 of 10,704 that `tail` spells alike as two, every one with a
    vowel letter said as W or Y (a u after q or g, the i of a Y glide),
    which `tail` keeps in the ending. With it: 0 of 5,363 and 0 of 9,593."""
    return (_mono(w) and tail(w) is not None and w in population()
            and _onset(_one(w)) not in ("W", "Y"))


def earned_pair(tag):
    """-> two rhyming one-syllable words of the population, spelled
    differently from the vowel on (`tail`), that the song table has never
    seen answer each other."""
    return _first(tag, _plain, lambda a, b: (
        _rhymes(a, b) and tail(a) != tail(b) and not seen_as_partners(a, b)))


def like_spelled_pair(tag):
    """-> two rhyming one-syllable words of the population spelled the same
    from the vowel on (`tail`)."""
    return _first(tag, _plain, lambda a, b: _rhymes(a, b) and tail(a) == tail(b))


def lookalike_pair(tag):
    """-> two rhyming one-syllable words of the population spelled
    differently from the vowel on, whose spellings differ only in their
    vowel letters' first letter: everything after it is one string, and
    the vowel runs differ (the shape of -aught/-ought)."""
    def ok(a, b):
        ta, tb = tail(a), tail(b)
        return (_rhymes(a, b) and ta != tb and len(ta) == len(tb)
                and ta[1:] == tb[1:] and len(ta) > 2)
    return _first(tag, _plain, ok)


def coda_only_pairs(tag):
    """-> pairs of one-syllable line-final words that end on one consonant
    sound after two different heard vowels, from two files."""
    return _pairs(tag, lambda w: _mono(w) and bool(_coda(_one(w))),
                  lambda a, b: (_coda(_one(a)) == _coda(_one(b))
                                and heard_key(_one(a))[0]
                                != heard_key(_one(b))[0]))


def homograph_pair(tag):
    """-> (h, p): h a line-final word every reading of which is one
    syllable, read on two or more heard rimes; p a one-reading one-syllable
    line-final word heard on the rime of one of h's later readings and not
    its first, after another onset, and spelled the same as h from the
    vowel on (`tail`), with no W or Y sound just before its vowel (`_plain`'s
    premise). Graded 2026-12-11 over all 235 such pairs without that
    premise: 234 were refused by the same-spelled ban as this check asks,
    and the one that was not had a W before the partner's vowel."""
    words = sorted({w for ws in CL._end_words().values() for w in ws})
    cases = []
    for h in words:
        rs = readings().get(h, [])
        if (len(rs) < 2 or tail(h) is None
                or any(len(_vowels(x)) != 1 for x in rs)
                or len({heard_key(x) for x in rs}) < 2):
            continue
        later = {heard_key(x): _onset(x) for x in rs[1:]
                 if heard_key(x) != heard_key(rs[0])}
        for p in words:
            if (p != h and _mono(p) and tail(p) == tail(h)
                    and _onset(_one(p)) not in ("W", "Y")
                    and heard_key(_one(p)) in later
                    and _onset(_one(p)) != later[heard_key(_one(p))]):
                cases.append((h, p))
    if not cases:
        raise CL.PoolTooSmall(f"{tag}: no line-final homograph has a partner")
    return _rng(tag).choice(sorted(cases))


def secondary_anchor_pair(tag):
    """-> (a, b): a a one-reading word of the dictionary whose last stressed
    vowel is secondary and follows a primary; b a one-reading word heard on
    the same rime from its own last stressed vowel, after another onset.
    Drawn from the dictionary: when this was written the collection's
    keyed line-final words (`CL._end_words`) held no such a with one
    reading."""
    words = sorted(w for w, rs in readings().items()
                   if w.isalpha() and len(rs) == 1)
    by = {}
    for w in words:
        by.setdefault(heard_key(_one(w)), []).append(w)

    def secondary(w):
        p = _one(w)
        a = _anchor(p)
        return (a is not None and p[a][-1] == "2"
                and any(x[-1] == "1" for x in p[:a]))
    r = _rng(tag)
    order = [w for w in words if secondary(w)]
    r.shuffle(order)
    for a in order:
        cands = [b for b in by[heard_key(_one(a))]
                 if b != a and _onset(_one(b)) != _onset(_one(a))]
        if cands:
            return a, r.choice(cands)
    raise CL.PoolTooSmall(f"{tag}: no secondary-stressed word has a partner")


def two_lengths_pairs(tag):
    """-> (y, x, one), ... in an order drawn by seed: x a line-final word the
    dictionary reads both as one syllable ending on a vowel and R (`one`,
    its first such reading) and as two syllables; y a one-reading
    one-syllable line-final word ending on a vowel and R, heard on another
    vowel than `one`."""
    words = sorted({w for ws in CL._end_words().values() for w in ws
                    if w.isalpha()})
    xs = []
    for w in words:
        rs = readings().get(w, [])
        ones = [x for x in rs if len(_vowels(x)) == 1 and x[-1] == "R"
                and x[-2][-1].isdigit()]
        if ones and any(len(_vowels(x)) == 2 for x in rs):
            xs.append((w, ones[0]))
    ys = [w for w in words if _mono(w) and _one(w)[-1] == "R"
          and _one(w)[-2][-1].isdigit()]
    cases = [(y, x, one) for x, one in xs for y in ys
             if y != x and heard_key(_one(y))[0] != heard_key(one)[0]]
    if not cases:
        raise CL.PoolTooSmall(f"{tag}: no two-length word has a partner")
    cases.sort()
    _rng(tag).shuffle(cases)
    return iter(cases)


def carriers(a, b):
    return [_SCREEN_CARRIERS[0].format(w=a), _SCREEN_CARRIERS[1].format(w=b)]


def pair_verdict(a, b, reviser=None):
    found = (reviser or R).inspect(carriers(a, b),
                                   SC.mandate([[1, 2]], n_lines=2))
    v = found["grade"]["verdicts"]
    codes = {f.code for fs in found["per_line"].values() for f in fs}
    return (v[0] if v else None), codes


def test_certification_uses_the_named_relation():
    print("\n8. certification asks the artifact's declared RHYME relation")
    a, b = earned_pair("certify/earned")
    bad, drift = CAP._grade_group(R, [a, b])
    check(f"a real earned rhyme ({a}/{b}: one heard rime, spelled apart, "
          "never seen as partners in the song table) is a valid "
          "certification witness", not bad and not drift, (bad, drift))
    c, d = next(coda_only_pairs("certify/coda"))
    bad, drift = CAP._grade_group(R, [c, d])
    check(f"default consonance rescue cannot certify a RHYME witness "
          f"({c}/{d}: one final consonant sound, two heard vowels)",
          drift == {0, 1}, (bad, drift))
    h, p = homograph_pair("certify/homograph")
    bad, drift = CAP._grade_group(R, [h, p])
    # 2026-10-01, THE ANY-READING RULE (CLAUDE.md standing rule 5): a word
    # read two ways rhymes with a partner of either reading, so the pair is
    # not left undecided; once it rhymes, the same-spelled ban refuses it.
    check(f"{h}/{p} cannot certify a RHYME witness: it rhymes under one of "
          f"{h}'s readings, and the same-spelled ban then refuses the edge",
          bad == {frozenset({0, 1})} and not drift, (bad, drift))
    e, f = like_spelled_pair("certify/like")
    bad, drift = CAP._grade_group(R, [e, f])
    check(f"a satisfied relation cannot hide a same-spelling ban ({e}/{f})",
          bad == {frozenset((0, 1))} and not drift, (bad, drift))


def test_parts_cannot_reuse_an_old_judge():
    import tempfile
    from unittest.mock import patch
    from pathlib import Path
    a, b = earned_pair("parts")
    key = fam(a)
    classes = {str(n): [a] for n in range(CAP.CERTIFY_MIN_CLASSES)}
    with tempfile.TemporaryDirectory() as temp, \
            patch.object(CAP, 'families', return_value={key: classes}), \
            patch.object(CAP, 'certify', return_value=([a, b], 1)) as certify, \
            patch.object(CAP, 'certification_identity', return_value='old-judge') as identity:
        Path(temp, "-".join(key) + '.tsv').write_text('99\tuncertified stale words\n')
        first = CAP.derive(R, parts_dir=temp, log=lambda _: None)
        again = CAP.derive(R, parts_dir=temp, log=lambda _: None)
        check("unbound legacy parts are ignored; identical bound parts can resume",
              first == again and first[0]['chain_lo'] == 2 and certify.call_count == 1)
        identity.return_value = 'changed-judge'
        moved = CAP.derive(R, parts_dir=temp, log=lambda _: None)
        check("changed judge/source identity requires fresh certification",
              moved == first and certify.call_count == 2)


def test_source_capsule_tracks_judge_helpers():
    import ast
    import tempfile
    from pathlib import Path
    source = """class Reviser:
    def __init__(self): pass
    def grade(self): return self.helper()
    def helper(self): return 1
    def earned_pair_ban(self, verdict): return None
    def _spelled_rime(self, word): return word
    def brief(self): return 1
"""
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp, 'revise.py')
        def capsule(text):
            path.write_text(text)
            return ast.dump(CAP._certification_source(path), include_attributes=False)
        original = capsule(source)
        menu = capsule(source.replace('def brief(self): return 1', 'def brief(self): return 2'))
        judge = capsule(source.replace('def helper(self): return 1', 'def helper(self): return 2'))
        check("unconsumed menu changes do not invalidate a pair witness", original == menu)
        check("a transitively consumed judge helper invalidates a pair witness", original != judge)
        path = Path(temp, 'floor.py')
        floor = 'class Finding:\n    severity = "note"\nPROFILES = [1]\n'
        original = capsule(floor)
        check("unused floor thresholds do not invalidate pair proof", original == capsule(floor.replace('[1]', '[2]')))
        check("the consumed Finding type remains bound", original != capsule(floor.replace('"note"', '"flag"')))


def test_published_rows_retain_actual_proof_source():
    import tempfile
    from pathlib import Path
    a, b = earned_pair("rows")
    row = {"relation": CAP.ADOPTED_RELATION, "family": "-".join(fam(a)),
           "words": 2, "classes": 2, "chain_hi": 2, "certified": 1,
           "chain_lo": 2, "witness": f"{a} {b}", "examples": f"{a} {b}"}
    with tempfile.TemporaryDirectory() as temp:
        path = str(Path(temp, 'table.tsv'))
        try:
            CAP.emit_table([row], path)
            unbound_refused = False
        except ValueError:
            unbound_refused = True
        check("certified rows cannot be silently stamped with unrelated default inputs", unbound_refused)
        rows = CAP.CertifiedRows('a' * 64)
        rows.append(row)
        CAP.emit_table(rows, path)
        check("publication retains the actual derivation's source identity", CAP.read_certification_source(path) == 'a' * 64)
        check("source metadata is independent of the table fingerprint and rows", CAP.read_table(path)[0] == row)
        text = Path(path).read_text().replace(CAP.SOURCE_HEADER + '\t' + 'a' * 64, CAP.SOURCE_HEADER + '\tbroken')
        Path(path).write_text(text)
        check("a corrupt source receipt is missing proof, never a match", CAP.read_certification_source(path) is None)


def test_the_anchor():
    print("\n1. the family key mirrors the COMPARATOR's anchor (last "
          "prominent, secondary included)")
    # A word whose last stressed vowel is SECONDARY is the kind that caught
    # the first draft of this file conflating the two anchors: the
    # primary-first key split it from its partner while the judge heard its
    # final stressed syllable. It is drawn here beside an earned pair and a
    # pair spelled alike.
    for kind, (a, b) in (("earned", earned_pair("anchor/earned")),
                         ("spelled alike", like_spelled_pair("anchor/like")),
                         ("last stress secondary",
                          secondary_anchor_pair("anchor/secondary"))):
        check(f"PREMISE: {a}/{b} ({kind}) are heard on one rime from their "
              "last prominent vowels, after two onsets",
              _rhymes(a, b), f"{_one(a)} {_one(b)}")
        v, _ = pair_verdict(a, b)
        check(f"{a}/{b} ({kind}) sit in one family and keep their default "
              "relation verdict; this does not certify all family pairs",
              fam(a) == fam(b) and v is not None and v["why"] is None,
              f"{fam(a)} {fam(b)} {v and v['why']}")
    # THE KEY OVER THE WHOLE DICTIONARY (2026-12-11, replacing two typed
    # pairs that sat in different families and one feminine pair). The
    # family key is the judge's own equivalence and depends on no declared
    # door: for every word the dictionary reads one way it is the heard
    # rime (`heard_key`), so two such words share a family exactly when they
    # are heard on one rime from their last prominent vowels. A feminine
    # pair stressed on different vowels (finer than the graded band, which
    # may still admit it) therefore sits in two families, and so does every
    # pair of different heard vowels below.
    words = sorted(w for w, rs in readings().items()
                   if w.isalpha() and len(rs) == 1)
    unread, off = 0, []
    for w in words:
        phones, oov = R.lex.transcribe_word(w)
        if oov or not phones:
            unread += 1
            continue
        if CAP._rime_key(phones) != heard_key(_one(w)):
            off.append((w, CAP._rime_key(phones), heard_key(_one(w))))
    check(f"every word the dictionary reads one way ({len(words) - unread} "
          f"read; {unread} the reader leaves unread) has the heard rime of "
          "that reading as its family key",
          not off and len(words) - unread > 100000,
          f"{len(off)} differ: {off[:6]}")
    # REPINNED 2026-08-25 (M-116): under the whole-vocabulary DEFAULT a pair
    # on one final consonant sound and two heard vowels SATISFIES by schema
    # (the coda agrees), so its scalar no longer decides at the bare door.
    # The scalar still decides where admit sets exist: a DECLARED door (any
    # narrowing, here one that still admits CONSONANCE so the relation
    # clause cannot answer first) is not overridden by the rescue
    # (`lyric_harness.admit_is_default`). 2026-12-11: the pairs are drawn,
    # until one scores under CONSONANCE's declared cut and one at or over
    # it, and each is asked both ways — the score is read from the verdict,
    # the cut from the Declaration.
    d3 = Declaration(admit=("CONSONANCE", "RHYME", "RIME_RICHE"))
    nr3 = Reviser(decl=d3)
    cut3 = d3.theta_by_relation.get("CONSONANCE", d3.theta_rhyme)
    rows, under, over = [], 0, 0
    for c, d in coda_only_pairs("anchor/coda"):
        v, _ = pair_verdict(c, d)
        vn, _ = pair_verdict(c, d, nr3)
        rows.append((c, d, v, vn))
        if vn is not None and vn["score"] < cut3:
            under += 1
        else:
            over += 1
        if (under and over) or len(rows) >= 60:
            break
    check(f"PREMISE: the drawn pairs on one final consonant sound include "
          f"one under CONSONANCE's declared cut {cut3} and one at or over it",
          under and over, f"{under} under, {over} at or over, of {len(rows)}")
    check("each such pair sits in two families",
          all(fam(c) != fam(d) for c, d, _, _ in rows),
          str([(c, d) for c, d, _, _ in rows if fam(c) == fam(d)]))
    bare = [(c, d, v and (v["why"], v.get("satisfied_by")))
            for c, d, v, _ in rows
            if v is None or v["why"] is not None
            or "consonance" not in (v.get("satisfied_by") or [])]
    check("under the whole-vocabulary DEFAULT each SATISFIES by schema, and "
          "the rescue DISCLOSES which schemas answered — an uncalibrated "
          "pass stays tellable from a scalar pass", not bare, str(bare))
    wrong = [(c, d, vn and (vn["score"], vn["why"])) for c, d, _, vn in rows
             if vn is None
             or (vn["score"] < cut3) != ("theta_rhyme" in (vn["why"] or ""))
             or (vn["score"] >= cut3) != (vn["why"] is None)]
    check("under a DECLARED door each is refused on theta exactly when its "
          "score is under the cut, and holds otherwise — no admit set widens "
          "past the scalar, and a declared narrowing is not overridden by the "
          "whole-vocabulary default (doctrine 1)",
          not wrong, f"{[(c, d) for c, d, _, _ in rows]}; wrong: {wrong}")
    # 2026-10-01, THE ANY-READING RULE (CLAUDE.md standing rule 5): the
    # obligation holds if ANY of a word's own readings holds it.
    # The pair is drawn in turn until, with x read explicitly as its one
    # syllable, the pair clears CONSONANCE's own cut and CONSONANCE is
    # admitted: the claim is that such a pair then satisfies or not by the
    # declared door alone (the pair under the cut fails on the scalar
    # instead, the coda pairs above). The score and the admitted set are
    # the grader's, read as a printed premise.
    cut = Declaration().theta_by_relation.get("CONSONANCE",
                                              Declaration().theta_rhyme)
    tried = []
    for y, x, one in two_lengths_pairs("anchor/two-lengths"):
        line = carriers(y, x)[1]
        lex = Lexicon(pronunciations=[{
            "line": line, "token": len(line.split()), "word": x,
            "phones": list(one), "basis": "dictionary",
            "source": "Capacity regression: the word's own one-syllable "
                      "dictionary reading, chosen explicitly"}])
        v_one, _ = pair_verdict(y, x, Reviser(lex=lex))
        tried.append((y, x, v_one and v_one["score"]))
        if (v_one is not None and v_one["score"] >= cut
                and "CONSONANCE" in (v_one.get("admitted") or [])):
            break
        if len(tried) >= 30:
            break
    check(f"PREMISE: {x} is read as one syllable ({' '.join(one)}) and as "
          f"two; {y} ({' '.join(_one(y))}) ends on R after another heard "
          f"vowel; read as one syllable the pair clears CONSONANCE's cut "
          f"({cut}) with CONSONANCE admitted",
          len(readings()[x]) >= 2
          and heard_key(_one(y))[0] != heard_key(one)[0]
          and v_one is not None and v_one["score"] >= cut
          and "CONSONANCE" in (v_one.get("admitted") or []), tried)
    unresolved = R.inspect(carriers(y, x),
                           SC.mandate([[1, 2]], n_lines=2))["grade"]
    _vh = (unresolved["verdicts"] or [None])[0]
    check(f"{x}'s readings of two lengths do not refuse the default "
          f"obligation with {y}: the pair is judged and holds, and "
          "CONSONANCE is among what holds it exactly when its score clears "
          f"CONSONANCE's own cut ({cut})",
          unresolved["pairs_refused"] == 0 and unresolved["pairs_judged"] == 1
          and _vh is not None and _vh["why"] is None
          and ("CONSONANCE" in (_vh.get("satisfied_by") or []))
          == (_vh["score"] >= cut),
          str(_vh and (_vh["score"], _vh["why"], _vh.get("satisfied_by"))))
    narrow = Reviser(lex=lex, decl=Declaration(admit=("RHYME", "RIME_RICHE")))
    f_n = narrow.inspect(carriers(y, x), SC.mandate([[1, 2]], n_lines=2))
    v_narrow = (f_n["grade"]["verdicts"] or [None])[0]
    check(f"with {x} read explicitly as one syllable, {y}/{x} clears the "
          "scalar as CONSONANCE, so whether it SATISFIES is entirely the "
          "declared door: the default admits it, a rhyme-only declaration "
          "refuses it BY RELATION",
          (v_one is not None and v_one["why"] is None
           and v_narrow is not None
           # the narrowed door names the relation it refused on
           and "CONSONANCE" in (v_narrow["why"] or "")
           and "no admitted relation" in (v_narrow["why"] or "")),
          f"default: {v_one and (v_one['relations'], v_one['score'], v_one['why'])}; "
          f"narrowed: {v_narrow and v_narrow['why']}")


def test_tier1():
    print("\n2. tier 1 is the grader's tier 1, not a re-implementation")
    a, b = like_spelled_pair("tier1/like")
    v_ab, codes = pair_verdict(a, b)
    # 2026-10-27, D6 on #519: a pair that holds is not charged in a real
    # grade any more; capacity measures with `earned_pair_ban` directly.
    check(f"a same-class pair ({a}/{b}, both -{tail(a)}) is NOT charged in "
          "a REAL grade", "HOMEOTELEUTON" not in codes, codes)
    ban = R.earned_pair_ban(v_ab) if v_ab is not None else None
    check("...and `earned_pair_ban`, capacity's accessor, still classes it "
          "HOMEOTELEUTON", ban is not None and ban.code == "HOMEOTELEUTON",
          ban and ban.code)
    c, d = earned_pair("tier1/earned")
    v_cd, codes = pair_verdict(c, d)
    ban = R.earned_pair_ban(v_cd) if v_cd is not None else None
    check(f"different classes of one family do not ({c} -{tail(c)} / {d} "
          f"-{tail(d)})", "HOMEOTELEUTON" not in codes
          and (ban is None or ban.code != "HOMEOTELEUTON"),
          f"{codes} {ban and ban.code}")
    e, f = lookalike_pair("tier1/lookalike")
    v_ef, codes_ef = pair_verdict(e, f)
    ban = R.earned_pair_ban(v_ef) if v_ef is not None else None
    fams = CAP.families(R)
    off = [(w, cls) for classes in fams.values()
           for cls, ws in classes.items() for w in ws
           if R._spelled_rime(w) != cls]
    check("capacity's classes ARE _spelled_rime values: every word of every "
          "family sits in the class its own spelled rime names",
          not off, f"{len(off)} words elsewhere: {off[:6]}")
    check(f"...so {a}/{b} share a class; {c}/{d}'s family splits them; and "
          f"{e}/{f} (-{tail(e)}/-{tail(f)}, an earned pair the grader leaves "
          "unbanned) sit in DIFFERENT classes even though their last letters "
          "agree, which is what separates the real spelled rime from any "
          "suffix lookalike",
          any(a in ws and b in ws for ws in fams[fam(a)].values())
          and not any(c in ws and d in ws for ws in fams[fam(c)].values())
          and "HOMEOTELEUTON" not in codes_ef
          and (ban is None or ban.code != "HOMEOTELEUTON")
          and not any(e in ws and f in ws for ws in fams[fam(e)].values()))


#: THE CROWN'S SIX FAMILIES RUN IN PARALLEL, and the body lives here rather
#: than inside the section so a worker process can reach it. MEASURED
#: 2026-09-01: `test_capacity.py` is 678s over seven sections and
#: `test_the_crown` alone is 628s (92.6%) -- six witnesses, each re-graded
#: through the real `Reviser`, strictly serial inside one process. That made
#: this file the SECOND largest item in the whole cheap pool behind
#: `test_plan.py`, and after the two giants were given a runner each it was
#: the pool's wall outright. The six are independent by construction: each
#: reads its own row and returns a string.
#:
#: THE SIX ARE UNEVEN AND THAT IS THE CEILING, not the worker count --
#: measured 156.0 / 105.0 / 104.3 / 92.6 / 90.2 / 78.5s. Packed into four
#: lanes that is ~183s, a 3.4x cut; a fifth worker would change nothing,
#: because two of the six have to share a lane whatever the width.
#:
#: FORK IS PINNED rather than left to the default. Under `spawn` a worker
#: re-imports this module, which builds a `Reviser` at import; under `fork`
#: it inherits the one already built. Both are correct and only one is
#: predictable, and the default has moved between Python versions, so it is
#: named here instead of being inherited (doctrine 66).
#:
#: DETERMINISM IS UNTOUCHED. Each family is a pure function of its own row,
#: no worker reads what another writes, and the driver consumes results in
#: CHECK_SAMPLE order, so `bad` is assembled exactly as the serial loop
#: assembled it and no verdict depends on which worker finished first.
def _crown_one(item):
    """-> `(name, complaint or None)` for one family's witness, re-graded
    through the real Reviser."""
    name, certified, witness, chain_lo = item
    if not certified:
        return name, f"{name}: missing/uncertified"
    words = witness.split()
    if len(words) != chain_lo:
        return name, f"{name}: witness length != chain_lo"
    pairs, drift = CAP._grade_group(R, words)
    if pairs or drift:
        return name, (f"{name}: {len(pairs)} banned pair(s), "
                      f"{len(drift)} drift")
    return name, None


def test_the_crown():
    print("\n3. THE CROWN — the committed artifact against the judge")
    rows = CAP.read_table()
    by_fam = {r["family"]: r for r in rows}
    items = []
    for name in CAP.CHECK_SAMPLE:
        r = by_fam.get(name)
        items.append((name, bool(r and r["certified"]),
                      r["witness"] if r else "", r["chain_lo"] if r else 0))
    # `CAPACITY_WORKERS=1` runs the six serially, byte-identical to the
    # pre-parallel section, so the coordinate is a SHAPE one and never a
    # semantics one.
    _w = int(os.environ.get("CAPACITY_WORKERS", "0") or 0) or min(
        4, os.cpu_count() or 1)
    if _w > 1:
        import concurrent.futures as _cf                # noqa: PLC0415
        import multiprocessing as _mp                   # noqa: PLC0415
        with _cf.ProcessPoolExecutor(
                max_workers=_w,
                mp_context=_mp.get_context("fork")) as _ex:
            _graded = list(_ex.map(_crown_one, items))
    else:
        _graded = [_crown_one(_it) for _it in items]
    # CHECK_SAMPLE order, explicitly. `map` already preserves it; naming it
    # says the reduction does not depend on completion order.
    _by_name = dict(_graded)
    bad = [_by_name[name] for name in CAP.CHECK_SAMPLE if _by_name[name]]
    check(f"every sample witness ({len(CAP.CHECK_SAMPLE)} families, "
          f"including the deepest) re-grades CLEAN through the real "
          f"Reviser — chain_lo is what the judge accepted, by "
          f"construction and still",
          not bad, bad or "all clean")
    summary = CAP.summarize(rows)
    check("the ADOPTED constants re-derive from the committed table — a "
          "committed number nothing re-measures is a rumor",
          summary == CAP.ADOPTED,
          {k: (summary.get(k), CAP.ADOPTED.get(k))
           for k in CAP.ADOPTED if summary.get(k) != CAP.ADOPTED.get(k)})
    check("chain_lo never exceeds chain_hi, and certification covers "
          "exactly the declared floor",
          all((r["chain_lo"] or 0) <= r["chain_hi"] for r in rows)
          and all(bool(r["certified"])
                  == (r["classes"] >= CAP.CERTIFY_MIN_CLASSES)
                  for r in rows))


def test_determinism_and_bounds():
    print("\n4. determinism, and the population's declared bounds")
    f1 = CAP.families(R)
    f2 = CAP.families(R)
    check("the tier-1 derivation is deterministic",
          {CAP.fam_label(k): sorted(map(sorted, v.values()))
           for k, v in f1.items()}
          == {CAP.fam_label(k): sorted(map(sorted, v.values()))
              for k, v in f2.items()})
    pop = CAP.population(R.lex)
    check("the population is the DECLARED one: frequency-lexicon words, "
          "alphabetic, two letters up, readable — nothing else",
          all(w.isalpha() and len(w) >= 2 and w in R.lex.freq_rank
              for w in pop))


def run(*argv):
    p = subprocess.run([sys.executable, "lyric_harness.py", *argv],
                       capture_output=True, text=True, cwd=ROOT)
    return p.returncode, p.stdout, p.stderr


def _table_words():
    """-> {"certified": {word: family}, "uncertified": {word: family}}: the
    RHYME rows of the committed capacity table, read with csv straight off
    `CAP.TABLE_PATH` (not through the module under test), each word of a
    row's `examples` filed under that row's family. A word listed under two
    families is left out, so the expected family is never ambiguous."""
    import csv
    with open(CAP.TABLE_PATH, encoding="utf-8") as f:
        rows = list(csv.DictReader((ln for ln in f if not ln.startswith("#")),
                                   delimiter="\t"))
    seen, out = {}, {"certified": {}, "uncertified": {}}
    for r in rows:
        if r["relation"] != "RHYME":
            continue
        side = "certified" if r["certified"] == "1" else "uncertified"
        for w in r["examples"].split():
            seen.setdefault(w, set()).add((side, r["family"]))
    for w, homes in seen.items():
        if len(homes) == 1:
            (side, fam), = homes
            out[side][w] = fam
    return out


def test_the_verb():
    print("\n5. the capacity verb")
    # ~~`capacity fire` and `capacity key`~~: typed words, DRAWN 2026-12-10.
    # Each side of the certification floor is asked of a sung end word drawn
    # by seed from the collection, kept only if the committed table lists it
    # among one family's examples; the expected family and branch are read
    # off that table row, never off the verb.
    table = _table_words()
    low = CL.draw_words(1, "capacity/uncertified",
                        where=lambda w: w in table["uncertified"])[0]["word"]
    high = CL.draw_words(1, "capacity/certified",
                         where=lambda w: w in table["certified"])[0]["word"]
    fam = table["uncertified"][low]
    rc, out, _ = run("capacity", low)
    check(f"`capacity {low}` answers: family {fam} (the table's row), its "
          f"class named as tier-1 banned, and the family said to sit below "
          f"the certification floor",
          rc == 0 and f"family {fam} under" in out and "HOMEOTELEUTON" in out
          and "below the certification floor" in out
          and "chain_lo" not in out, f"rc {rc}")
    fam = table["certified"][high]
    rc, out, _ = run("capacity", high)
    check(f"`capacity {high}` answers: family {fam} (the table's row), its "
          f"class named as tier-1 banned, and the certified witness shown",
          rc == 0 and f"family {fam} under" in out and "HOMEOTELEUTON" in out
          and "chain_lo" in out, f"rc {rc}")
    rc, out, _ = run("capacity", "--top=5")
    check("`capacity --top=5` separates construction upper bounds from earned witnesses",
          rc == 0 and out.count("chain_hi") >= 5
          and "Construction pools" in out and "first-reading upper bounds" in out
          and "not earned-chain witnesses" in out
          and "The ceiling of English" not in out)
    rc, out, err = run("capacity")
    check("no argument refuses at exit 2", rc == 2, f"rc {rc}")
    rc, out, err = run("capacity", low, "--nope")
    check("an unknown flag refuses at exit 2 (doctrine 20)", rc == 2)
    unread = CL.nonword("capacity/unreadable")
    rc, out, err = run("capacity", unread)
    check(f"an unreadable word ({unread!r}, drawn) refuses naming CMUdict — "
          f"UNKNOWN is not absent", rc == 2)


def test_the_judge_is_recorded():
    print("\n6. the artifact records the judge it was certified against")
    import tempfile
    # THE DEFECT THIS PINS. `chain_lo` is certified THROUGH the grader, whose
    # tier-2 ban reads two CORPUS-DERIVED tables. On 2026-08-20 `66eb44e`
    # rebuilt both over the loaded corpus and every committed witness had been
    # certified against the old ranking: §3 went red with six families
    # carrying banned pairs and 0 drift, and no instrument could say why. The
    # cause took a before/after re-grade under both tables to establish. With
    # the md5s in the artifact it is one line of output.
    fp = CAP.judge_fingerprint()
    check("the fingerprint covers exactly the declared eng-song tables",
          tuple(sorted(fp)) == tuple(sorted(CAP.judge_files())),
          f"{sorted(fp)} vs {sorted(CAP.judge_files())}")
    check("...and the file list is READ from that declaration, not re-listed "
          "here (doctrine 1)",
          "song_endword_en.tsv" in " ".join(CAP.judge_files()))
    check("every entry is an md5 or the ABSENT sentinel",
          all(v == "ABSENT" or (len(v) == 32 and all(c in "0123456789abcdef"
                                                     for c in v))
              for v in fp.values()), str(fp))

    w = CL.draw_words(1, "capacity/judge-row",
                      where=lambda w: w in population())[0]["word"]
    rows = [{"relation": CAP.ADOPTED_RELATION, "family": "-".join(fam(w)),
             "words": 2, "classes": 2, "chain_hi": 2,
             "certified": 0, "chain_lo": "", "witness": "", "examples": w}]
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "t.tsv")
        CAP.emit_table(rows, path)
        check("emit -> read_judge round-trips the fingerprint",
              CAP.read_judge(path) == fp, str(CAP.read_judge(path)))
        check("...and the rows still read back past the comment line",
              len(CAP.read_table(path)) == 1)

        # A MOVED judge must be DETECTABLE and must NAME the table.
        txt = io.open(path, encoding="utf-8").read()
        moved = txt.replace(fp[CAP.judge_files()[1]], "0" * 32, 1)
        io.open(path, "w", encoding="utf-8").write(moved)
        rec = CAP.read_judge(path)
        diff = sorted(k for k in set(rec) | set(fp) if rec.get(k) != fp.get(k))
        check("a moved table is detected, and only that one",
              diff == [CAP.judge_files()[1]], str(diff))

        # NO judge line is a THIRD state, not an empty one (doctrine 20).
        io.open(path, "w", encoding="utf-8").write(
            "\t".join(CAP.COLUMNS) + "\n")
        check("an artifact with no judge line reads None, not {} — "
              "'records no judge' and 'certified against nothing' are "
              "different statements",
              CAP.read_judge(path) is None, repr(CAP.read_judge(path)))


def test_the_relation_is_a_coordinate():
    """§7 — M-41 (2026-08-28): the family count is a function of a relation
    the headline used to drop. Every capacity number now names its
    relation: the artifact rows carry it, `read_table` refuses a table
    without the column, `families()` takes it as a declared coordinate,
    and the entry's own comparison table re-derives as a command."""
    print("\n7. the relation is a coordinate of every capacity number "
          "(M-41, 2026-08-28)")
    import tempfile

    from lyric_harness import ADMITTABLE_RELATIONS
    check("the relation vocabulary IS the mandate door's — one definition, "
          "checked at import (a capacity under a relation no mandate can "
          "admit would be a number about nothing a writer can declare)",
          set(CAP.RELATION_KEYS) == set(ADMITTABLE_RELATIONS),
          f"{sorted(CAP.RELATION_KEYS)}")

    try:
        CAP.relation_key("SLANT")
        refused = False
    except ValueError as e:
        refused = "SLANT" in str(e) and "RHYME" in str(e)
    check("an undeclared relation REFUSES naming itself and the vocabulary",
          refused)

    # M-41's OWN COMPARISON TABLE, re-derived over the identical
    # population — the measurement that carried the entry is a command
    # now (`--families=RELATION`) and these are its pinned rows.
    # REPINNED 2026-10-30 (M-322, the English sound inventory): the vowel
    # before a coda R is respelled in every first reading -- IH/IY -> IA,
    # EH/AE/EY -> EA, UH/UW -> UA -- so the families those vowels split now
    # merge. RHYME ~~(12387, 8131, 399, 1)~~, ASSONANCE ~~(15, 0, 5269,
    # 2382)~~, RIME_RICHE ~~(37462, 35471, 7, 1)~~. CONSONANCE and
    # PROMOTED_RHYME do not move (neither keys the vowel).
    # REPINNED (the marked-letter fold): a word written with a mark on a
    # letter now reads through its plain spelling, so the population grows
    # 39,969 -> 40,107 and every partition moves with it. RHYME ~~(12381,
    # 8130, 399, 1)~~, ASSONANCE ~~(18, 0, 5052, 2279)~~, CONSONANCE ~~(3527,
    # 1905, 2002, 1)~~, RIME_RICHE ~~(37459, 35466, 7, 1)~~, PROMOTED_RHYME
    # ~~(331, 116, 3541, 3)~~.
    for rel, want in (
            ("RHYME", (12384, 8118, 399, 1)),
            ("ASSONANCE", (18, 0, 5061, 2289)),
            ("CONSONANCE", (3527, 1903, 2048, 1)),
            ("RIME_RICHE", (37472, 35396, 8, 1)),
            # 2026-09-22: PROMOTED_RHYME joined ADMITTABLE_RELATIONS; its
            # key is the final UNSTRESSED syllable's rime (words ending on
            # a stressed vowel cannot stand in it). Measured by
            # `python3 quality/capacity.py --families=PROMOTED_RHYME`.
            ("PROMOTED_RHYME", (331, 116, 3549, 3))):
        s = CAP.family_summary(R, rel)
        got = (s["families"], s["singletons"], s["max"], s["median"])
        check(f"{rel}: families/singletons/max/median pin at {want} — "
              + ("the shipped partition" if rel == "RHYME" else
                 "the object the narrowness sentence is about, two orders "
                 "of magnitude away" if rel == "ASSONANCE" else
                 "declared key, measured here"),
              got == want, f"{got}")
    # ~~fifteen~~ -> eighteen, 2026-10-30 (M-322): the key reads the FIRST
    # reading, whose stressed vowels are now the 15 ARPABET ones plus NEAR
    # (IA), SQUARE (EA) and CURE (UA), respelled in place. The other new
    # vowels appear only in appended alternates, which the key does not read.
    check("eighteen assonance families is about the stressed vowel "
          "inventory of English — the sanity check that the key is the "
          "right one rather than an artefact (M-41's own words; the 15 "
          "ARPABET stressed vowels plus NEAR, SQUARE and CURE)",
          CAP.family_summary(R, "ASSONANCE")["families"] == 18)

    check("the default partition IS the adopted relation's — "
          "families() with nothing declared reproduces families("
          "relation='RHYME') family-for-family",
          len(CAP.families(R)) == 12384)  # ~~12387~~ 2026-10-30, M-322;
    # REPINNED ~~12381~~ (the marked-letter fold, above).

    # THE ARTIFACT CARRIES THE COORDINATE ON EVERY ROW, and a table
    # WITHOUT the column is unreadable rather than silently read as
    # RHYME (the mutation: yesterday's schema).
    rows = CAP.read_table()
    check("every committed row names the adopted relation",
          all(r["relation"] == CAP.ADOPTED_RELATION for r in rows),
          f"{sorted({r['relation'] for r in rows})}")
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "old_schema.tsv")
        old_cols = tuple(c for c in CAP.COLUMNS if c != "relation")
        with io.open(path, "w", encoding="utf-8") as fh:
            fh.write("\t".join(old_cols) + "\n")
            fh.write("AY\t2\t2\t2\t0\t\t\tsky\n")
        try:
            CAP.read_table(path)
            unreadable = False
        except ValueError:
            unreadable = True
        check("MUTATION: a relation-less table (yesterday's schema) is "
              "REFUSED at read — the coordinate cannot be dropped by "
              "shipping an old file",
              unreadable)


def test_one_spelling_is_one_word():
    """THE POPULATION COUNTS A WORD ONCE, HOWEVER IT WAS TYPESET (2026-11-24,
    found while repinning #913). Reader scheme v2 reads a Latin ligature
    letter as its letters (bug-hunt finding 14), so a spelling the frequency
    table holds with one (an OCR'd `\ufb01` for `fi`) became readable and
    entered the population beside the word it spells, as a second word, and
    in two families as a second class. Capacity is a count of words; one
    word typeset two ways is not two."""
    print("\n12. one spelling the reader reads alike is one word")
    import lyric_harness as LH
    pop = CAP.population(R.lex)
    read_as = {}
    for w in pop:
        read_as.setdefault(LH.expand_ligatures(w), []).append(w)
    shared = {k: v for k, v in read_as.items() if len(v) > 1}
    check("no two words of the population are one spelling to the reader",
          not shared, f"{len(shared)} spellings held twice: "
          f"{sorted(shared.items())[:8]}")
    typeset = [w for w in R.lex.freq_rank
               if LH.expand_ligatures(w) != w]
    check("and the premise holds: the frequency table does hold spellings "
          "with a ligature letter, so the check above can fail",
          bool(typeset), f"{len(typeset)} such spellings")
    check("a ligature spelling reads as the word it spells, letter for "
          "letter (the reader's own table)",
          all(R.lex.transcribe_word(w) == R.lex.transcribe_word(
              LH.expand_ligatures(w)) for w in typeset
              if LH.expand_ligatures(w) in R.lex.entries))


if __name__ == "__main__":
    # DEALT ACROSS CI SHARDS AND TIMED, through the one idiom in
    # `quality/shard.py` (2026-09-05, `MISSING.md` M-244). `TEST_CAPACITY_SHARD=k/n`
    # runs the sections whose index here is ≡ k-1 (mod n); unset runs them
    # all, byte-identical to the serial block this replaces. The tuple's
    # ORDER is the balance: put the slowest first, from the SECTION COST
    # printout every run leaves behind.
    from quality.shard import run_sections
    _SECTIONS = (test_the_anchor, test_tier1, test_the_crown,
               test_determinism_and_bounds, test_the_verb,
               test_the_judge_is_recorded, test_the_relation_is_a_coordinate,
               test_certification_uses_the_named_relation,
               test_parts_cannot_reuse_an_old_judge,
               test_source_capsule_tracks_judge_helpers,
               test_published_rows_retain_actual_proof_source,
               test_one_spelling_is_one_word)
    sys.exit(run_sections(_SECTIONS, "TEST_CAPACITY_SHARD", FAILURES,
                          footer="capacity states what the language holds, in the judge's own "
          "units — and grades nothing"))
