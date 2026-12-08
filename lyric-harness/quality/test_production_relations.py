#!/usr/bin/env python3
"""Production audit counterexamples: complete figures, boundaries and readings."""
import collections
import dataclasses
import functools
import os
import sys
import types
import unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import lyric_harness as _lh
from quality import corpus_lines as CL
from quality import relations as R, rhyme_types as RT, figures
from quality import schema_witnesses as SW
from quality.phonology import get, MERGED
from quality.phonology.eng import English


# ---------------------------------------------------------------------------
# THE ENGLISH WORDS ARE DRAWN (the owner's ruling of 1 Dec 2026: no typed
# lines)
# ---------------------------------------------------------------------------
# Six thousand words that end sung lines of the song collection are drawn
# (`corpus_lines.draw_words`) and read in order; each word a test needs is
# the first drawn word of its kind. A kind is what CMUdict's own entries say
# of the word (`cmu_raw_entries`, the dictionary before any respelling) and,
# where a test needs one reading, the lexicon giving it one. No word is
# chosen by the judge under test. A test's line is a few drawn words in a
# row, as the seeded streams of `FullShapeSearch` below are built; no line
# is composed. The drawn words are printed once with the seed.
#
# Left as typed: the Chinese, Sanskrit and Persian strings (the collection
# is English), and the single letters that stand for words in the refrain
# tests.
_LEX = _lh.Lexicon()
_RAW = _LEX.cmu_raw_entries


def _bare(p):
    return p.rstrip('012')


def _is_v(p):
    return p[-1].isdigit()


@functools.lru_cache(maxsize=None)
def _settled(w):
    """-> the word's one dictionary entry when the lexicon also gives it one
    reading, else None."""
    e = _RAW.get(w, ())
    if len(e) != 1 or not (w.isalpha() and len(w) > 2):
        return None
    return tuple(e[0]) if len(_LEX.pronunciation_variants(w)) == 1 else None


@functools.lru_cache(maxsize=None)
def _mono(w):
    """-> (sounds before the vowel, the vowel, sounds after it) of a settled
    one-syllable stressed word with a consonant either side of the vowel,
    the closing one not R; else None."""
    ph = _settled(w)
    if ph is None or sum(_is_v(p) for p in ph) != 1:
        return None
    i = next(k for k, p in enumerate(ph) if _is_v(p))
    if ph[i][-1] != '1' or i == 0 or i == len(ph) - 1 or ph[i + 1] == 'R':
        return None
    return tuple(ph[:i]), _bare(ph[i]), tuple(ph[i + 1:])


@functools.lru_cache(maxsize=None)
def _sounds(w):
    return frozenset(_bare(p) for e in _RAW.get(w, ()) for p in e)


def _apart(a, *others):
    """True when `a` is a `_mono` word that shares no sound, in any entry,
    with any of `others`, nor its last two letters."""
    return _mono(a) is not None and all(
        a != b and not (_sounds(a) & _sounds(b)) and a[-2:] != b[-2:]
        for b in others)


def _draw():
    pool = [d['word'] for d in CL.draw_words(6000, 'production-relations/words')]
    monos = [w for w in pool if _mono(w)]
    used = set()

    def take(test, n=1, what=''):
        out = []
        for w in pool:
            if w not in used and w not in out and test(w):
                out.append(w)
                if len(out) == n:
                    used.update(out)
                    return out
        raise SystemExit(f'draw seed {CL.seed()}: the 6,000 drawn words '
                         f'hold fewer than {n} {what}')

    D = types.SimpleNamespace()
    # RHYME: three one-syllable words that sound alike from the vowel on and
    # begin on three different sounds.
    by_rime = collections.defaultdict(list)
    for w in monos:
        by_rime[_mono(w)[1:]].append(w)
    for w in monos:
        same = []
        for x in by_rime[_mono(w)[1:]]:
            if all(_mono(x)[0] != _mono(y)[0] for y in same):
                same.append(x)
        if len(same) >= 3:
            D.rhyme = same[:3]
            break
    else:
        raise SystemExit(f'draw seed {CL.seed()}: no three-word rhyme')
    used.update(D.rhyme)
    # OTHER: two words that share no sound with any of the three.
    D.other = take(lambda w: _apart(w, *D.rhyme), 2, 'unrelated words')
    # GRID: four one-syllable words on two vowels and two closings, one word
    # in each cell: (v1, c1), (v2, c1), (v2, c2), (v1, c2). OUT is a word on
    # a third vowel and a third closing.
    cell = collections.defaultdict(list)
    for w in monos:
        if w not in used:
            cell[_mono(w)[1:]].append(w)
    D.grid = None
    for (v1, c1), ws in cell.items():
        for (v2, c1b), ws2 in cell.items():
            if c1b != c1 or v2 == v1:
                continue
            for (v1b, c2), ws3 in cell.items():
                if v1b != v1 or c2 == c1 or not cell.get((v2, c2)):
                    continue
                D.grid = [ws[0], ws2[0], cell[(v2, c2)][0], ws3[0]]
                break
            if D.grid:
                break
        if D.grid:
            break
    if not D.grid:
        raise SystemExit(f'draw seed {CL.seed()}: no two-by-two grid')
    used.update(D.grid)
    gv = {_mono(w)[1] for w in D.grid}
    gc = {_mono(w)[2] for w in D.grid}
    D.out = take(lambda w: _mono(w) is not None and _mono(w)[1] not in gv
                 and _mono(w)[2] not in gc, 1, 'words off the grid')[0]
    # FILL: twelve more settled words, for the words of a line that no test
    # reads a relation from.
    D.fill = take(lambda w: _settled(w) is not None, 12, 'settled words')
    # ALLIT: five one-syllable words beginning on one consonant, and three
    # beginning on another.
    by_first = collections.defaultdict(list)
    for w in monos:
        if w not in used and len(_mono(w)[0]) == 1:
            by_first[_mono(w)[0]].append(w)
    firsts = [k for k, ws in by_first.items() if len(ws) >= 5]
    if len(firsts) < 2:
        raise SystemExit(f'draw seed {CL.seed()}: no two alliterating sets')
    D.allit, D.allit_other = by_first[firsts[0]][:5], by_first[firsts[1]][:3]
    used.update(D.allit + D.allit_other)
    # SPLIT: a word with two dictionary entries, both one stressed syllable,
    # alike but for the vowel. FIRST rhymes with its first entry and begins
    # otherwise; NEITHER closes as it does on a vowel neither entry has;
    # FAR shares no sound with it. The scalar scorer must admit FIRST with
    # the first entry and with no relation at all under the second
    # (`_admitted`): that is the premise of the consensus test, whose
    # subject is how the answers of several readings are combined.
    decl = _lh.Declaration()

    def _admitted(w, entry, other):
        mine, _, _ = _lh.line_anchors(_LEX, w, endpoint_pronunciations=[
            list(entry)])
        return any(_lh.admits_decl(_lh.score(x, y, decl, w, other), decl)
                   for x in mine for y in _lh.line_anchors(_LEX, other)[0])

    def split(w):
        es = [tuple(e) for e in _RAW.get(w, ())]
        if len(es) != 2 or not w.isalpha() or any(
                sum(_is_v(p) for p in e) != 1 for e in es):
            return None
        i = [next(k for k, p in enumerate(e) if _is_v(p)) for e in es]
        if (es[0][i[0]][-1] != '1' or es[1][i[1]][-1] != '1'
                or i[0] != i[1] or i[0] == 0 or es[0][:i[0]] != es[1][:i[0]]
                or es[0][i[0] + 1:] != es[1][i[0] + 1:]
                or not es[0][i[0] + 1:]
                or _bare(es[0][i[0]]) == _bare(es[1][i[0]])):
            return None
        return (es[0][:i[0]], (_bare(es[0][i[0]]), _bare(es[1][i[0]])),
                es[0][i[0] + 1:])
    for w in pool:
        sp = split(w)
        if sp is None or w in used:
            continue
        on, (va, vb), co = sp
        first = [x for x in monos if x not in used
                 and _mono(x)[1:] == (va, co) and _mono(x)[0] != on]
        neither = [x for x in monos if x not in used and _mono(x)[2] == co
                   and _mono(x)[1] not in (va, vb) and _mono(x)[0] != on]
        es = [tuple(e) for e in _RAW[w]]
        first = [x for x in first if _admitted(w, es[0], x)
                 and not _admitted(w, es[1], x)]
        if first and neither:
            D.split, D.split_vowels = w, (va, vb)
            D.split_first, D.split_neither = first[0], neither[0]
            break
    else:
        raise SystemExit(f'draw seed {CL.seed()}: no two-reading word')
    used.update((D.split, D.split_first, D.split_neither))
    D.split_far = take(lambda w: _apart(w, D.split), 1, 'far words')[0]
    # WEAK: a drawn word the engine demotes wherever it stands
    # (`lyric_harness.WEAK_ALWAYS`).
    D.weak = take(lambda w: w in _lh.WEAK_ALWAYS and w.isalpha(), 1,
                  'always-weak words')[0]
    # PAIR2: a two-syllable rhyme stressed on the first syllable.
    def two(w):
        ph = _settled(w)
        if ph is None or [p[-1] for p in ph if _is_v(p)] != ['1', '0']:
            return None
        i = next(k for k, p in enumerate(ph) if _is_v(p))
        return tuple(ph[:i]), tuple(_bare(p) for p in ph[i:])
    D.pair2 = None
    seen = {}
    for w in pool:
        t = two(w)
        if t is None or w in used:
            continue
        if t[1] in seen and seen[t[1]][0] != t[0]:
            D.pair2 = (seen[t[1]][1], w)
            break
        seen.setdefault(t[1], (t[0], w))
    if not D.pair2:
        raise SystemExit(f'draw seed {CL.seed()}: no two-syllable rhyme')
    used.update(D.pair2)
    D.unread = [CL.nonword(f'production-relations/unread_{k}') for k in range(3)]
    return D


D = _draw()
print(f'drawn at seed {CL.seed()} (set {CL.SEED_ENV} to draw others): '
      f'{vars(D)}')
#: How many drawn drafts the memo and chain-rhyme checks try before they
#: fail by name: a draft that meets the premise was one in 2.5 (memo) and
#: one in 12 (chain rhyme) when this was written.
MEMO_TRIES, CHAIN_TRIES = 40, 150
# The names the tests use.
C1, C2, C3 = D.rhyme                    # a three-word rhyme
X1, X2 = D.other                        # two words unrelated to it
G = D.grid                              # the two-by-two grid
F = D.fill                              # words no relation is read from
A = D.allit                             # five words on one first consonant
B = D.allit_other                       # three on another
NW, NW2, NW3 = D.unread                 # strings no dictionary reads
W, W1 = D.split, D.split_first          # a two-reading word; its first rhyme


def L(*words):
    """-> a line: the words in a row."""
    return ' '.join(words)


# Two lines that open alike, close alike and differ between (symploce); the
# first again with another last word, and with another first word.
SYM = [L(F[0], F[1], C1), L(F[0], F[2], C1)]
SYM_END, SYM_HEAD = L(F[0], F[2], X1), L(F[3], F[2], C1)
# A line ending on the two-reading word and one ending on its first rhyme.
WL = [L(F[4], F[5], W), L(F[6], F[7], W1)]


def stream(lines, phon=None):
    return R.build_stream(lines, phon or get('eng'), stanzas=[0]*len(lines),
                          stanza_source='test declaration')


def pair(name, lines, phon=None):
    return R.line_pairs_for(R.REGISTRY[name], stream(lines, phon))


class ProductionRelations(unittest.TestCase):
    def test_slang_requires_its_declared_surface_not_an_ordinary_dictionary(self):
        ordinary = stream([C1, X1])
        schema = R.REGISTRY['rhyming slang']
        self.assertTrue(ordinary.provides('lexicon'))
        self.assertFalse(ordinary.provides('slang'))
        result = R.line_pairs_for(schema, ordinary)
        self.assertIsInstance(result, R.Refusal)
        self.assertFalse(getattr(result, 'undecided', ()))
        vocabulary = R.whole_vocabulary_pairs([C1, X1], get('eng'))
        self.assertFalse(vocabulary)
        self.assertFalse(vocabulary.undecided)
        self.assertIn('slang', schema.capabilities())
        ordinary.alt['slang'] = stream([C1, C2])
        self.assertTrue(ordinary.provides('slang'))
        self.assertEqual(R.line_pairs_for(schema, ordinary), {(1, 2)})

    def test_schema_merge_cache_tracks_content_of_mutated_draft(self):
        from unittest.mock import patch
        from lyric_harness import Declaration
        from quality.revise import Reviser
        from quality.schemes import mandate
        rv = Reviser.__new__(Reviser)
        rv.decl = Declaration()
        lines = [C1, C2]
        m = mandate('AA', n_lines=2)
        def answers(draft, *args, **kwargs):
            return {(1, 2): ['rhyme']} if draft[1] == C2 else {}
        with patch.object(rv, '_relation_phonology', return_value=None), \
                patch.object(R, 'whole_vocabulary_pairs', side_effect=answers) as judge:
            self.assertTrue(rv._schema_satisfies(lines, m, [(1, 2)]))
            lines[1] = X1
            self.assertFalse(rv._schema_satisfies(lines, m, [(1, 2)]))
            self.assertFalse(rv._schema_satisfies(list(lines), m, [(1, 2)]))
            self.assertEqual(judge.call_count, 2)


    def test_requested_pairs_match_full_registry_in_full_context(self):
        from unittest.mock import patch
        contexts = [
            stream([L(F[0], F[8], C1), L(F[0], F[9], C2), WL[0], WL[1],
                    L(F[4], F[5], NW)]),
            R.build_stream(SYM + [L(F[10], F[11], G[0]), L(F[9], X2)],
                           get('eng'),
                           sections=['a','a','b','b'], stanzas=[0,0,1,1],
                           stanza_source='test declared boundaries'),
            # The Middle Chinese and Sanskrit contexts were DELETED
            # 2026-12-07 by the owner's ruling that the non-English checks go.
        ]
        with patch.dict(os.environ, {'LYRIC_PAIR_MEMO':'0'}):
            for st in contexts:
                query = {(1,2), (1,3), (2,4)}
                for name, sch in R.REGISTRY.items():
                    full = R.line_pairs_for(sch, st)
                    got = R.line_pairs_for(sch, st, requested_pairs=query)
                    if isinstance(full, R.Refusal):
                        self.assertEqual(got, full, name)
                    else:
                        self.assertEqual(got, full & query, name)
                        self.assertEqual(got.undecided, full.undecided & query, name)
                        empty = R.line_pairs_for(sch, st, requested_pairs=[])
                        self.assertFalse(empty, name)
                        self.assertFalse(empty.undecided, name)

    def test_projection_keeps_global_members_and_quantifier_population(self):
        from unittest.mock import patch
        fixtures = [
            ('analysed rhyme', list(G), True),
            ('analysed rhyme', G[:3] + [D.out], False),
            ('blues AAB stanza', [SYM[0], SYM[0], L(F[3], C2)], True),
            ('blues AAB stanza', [SYM[0], SYM[0], L(F[3], X1)], False),
            ('symploce', [L(F[0], F[1], NW), L(F[0], F[2], NW),
                          L(F[3], F[2], C1)], None),
            ('monorhyme / leash', [C1, C2, C3], True),
            ('monorhyme / leash', [C1, C2, X1], False),
            ('monorhyme / leash', [C1, C2, NW], None),
        ]
        with patch.dict(os.environ, {'LYRIC_PAIR_MEMO':'0'}):
            for name, lines, expected in fixtures:
                st = stream(lines); sch = R.REGISTRY[name]
                full = R.line_pairs_for(sch, st)
                got = R.line_pairs_for(sch, st, requested_pairs=[(1,2)])
                self.assertIs(got.verdict((1,2)), expected, name)
                self.assertEqual(got, full & {(1,2)}, name)
                self.assertEqual(got.undecided, full.undecided & {(1,2)}, name)
                if not R.pair_scope_representable(sch):
                    with self.assertRaises(ValueError):
                        R.realise(sch, st, requested_line_pairs={(0,1)})

    def test_projection_does_not_cache_unasked_pairs_as_false(self):
        from unittest.mock import patch
        st = stream([C1, C2, C3, NW])
        sch = R.REGISTRY['perfect rhyme']
        R.pair_memo_clear()
        with patch.dict(os.environ, {'LYRIC_PAIR_MEMO':'1'}):
            with patch.object(R, 'evaluate', wraps=R.evaluate) as evaluate:
                one = R.line_pairs_for(sch, st, requested_pairs=[(2,1),(1,2)])
                self.assertTrue(evaluate.call_args_list)
                for call in evaluate.call_args_list:
                    self.assertEqual({R._span_line(call.args[1],st),
                                      R._span_line(call.args[2],st)}, {0,1})
            self.assertEqual(one, {(1,2)})
            self.assertEqual(R.pair_memo_tally()['miss'], 1)
            self.assertEqual(R.line_pairs_for(sch, st, requested_pairs=[(1,3)]), {(1,3)})
            self.assertEqual(R.pair_memo_tally()['miss'], 2)
            unknown = R.line_pairs_for(sch, st, requested_pairs=[(1,4)])
            self.assertIs(unknown.verdict((1,4)), None)
            warm = R.line_pairs_for(sch, st)
            self.assertEqual(R.pair_memo_tally()['miss'], 6)
        with patch.dict(os.environ, {'LYRIC_PAIR_MEMO':'0'}):
            cold = R.line_pairs_for(sch, st)
        self.assertEqual(warm, cold)
        self.assertEqual(warm.undecided, cold.undecided)
        for bad in ([0,1], [1,1], [1,5], [True,2], [1.,2]):
            with self.assertRaises(ValueError):
                R.line_pairs_for(sch, st, requested_pairs=[bad])

    def test_vocabulary_query_memo_does_not_cross_query_domains(self):
        lines = [WL[0], WL[1], L(F[3], C1), NW]
        phon = get('eng'); R._WVP_MEMO.clear()
        kwargs = dict(sections=['a']*4, bearing={0,1,2,3})
        queries = [frozenset({(1,2)}), frozenset({(3,4)}), frozenset()]
        limited = [R.whole_vocabulary_pairs(lines, phon, requested_pairs=q, **kwargs)
                   for q in queries]
        full = R.whole_vocabulary_pairs(lines, phon, **kwargs)
        for q, got in zip(queries, limited):
            want = {p:v for p,v in full.items() if p in q}
            unknown = {p:v for p,v in full.undecided.items() if p in q}
            self.assertEqual(got, want)
            self.assertEqual(got.undecided, unknown)
            warm = R.whole_vocabulary_pairs(lines, phon, requested_pairs=q, **kwargs)
            self.assertEqual(warm, want)
            self.assertEqual(warm.undecided, unknown)
        self.assertEqual(len(R._WVP_MEMO), 4)

    def test_matrix_reuses_only_unchanged_line_reads(self):
        from quality import revise as RV
        from unittest.mock import patch
        rv = RV.Reviser()
        unread = L(F[3], F[4], NW)
        original = [WL[0], SYM[1], unread]
        changed = [SYM[1], L(F[0], F[1], X1), unread]
        with patch.object(RV, 'line_anchors', wraps=RV.line_anchors) as read:
            rv._matrix(original)
            got = rv._matrix(changed)
            self.assertEqual(read.call_count, 4)
        fresh = RV.Reviser(lex=rv.lex)._matrix(changed)
        self.assertEqual(got, fresh)
        self.assertEqual([r['line'] for r in got[2]], [1,2,3])
        self.assertTrue(got[2][2]['final_unreadable'])
        got[2][2]['unreadable'].append('caller mutation')
        got[0][0][0][0]['nucleus'] = 'caller mutation'
        rv._matrix_cache.clear()
        self.assertNotIn('caller mutation', rv._matrix(changed)[2][2]['unreadable'])
        self.assertNotEqual('caller mutation', rv._matrix(changed)[0][0][0][0]['nucleus'])
        for i in range(260):
            rv._matrix([f'{F[5]} {C1} {i}'])
        self.assertLessEqual(len(rv._line_read_cache), 256)

    def test_a_renamed_figure_keeps_its_judge(self):
        # #519 finding c (2026-10-27): the whole-figure judge is the row's
        # declared `judge`, so a symploce row under another name (`replace`)
        # is judged as symploce, not refused as an unsupported shape.
        from dataclasses import replace
        renamed = replace(R.REGISTRY['symploce'], name='renamed symploce')
        good = list(SYM)
        got = R.line_pairs_for(renamed, stream(good))
        self.assertNotIsInstance(got, R.Refusal)
        self.assertIs(got.verdict((1, 2)), True)
        bad = R.line_pairs_for(renamed, stream([SYM[0], SYM_END]))
        self.assertIs(bad.verdict((1, 2)), False)
        plain = replace(renamed, judge='')
        self.assertEqual(getattr(R.line_pairs_for(plain, stream(good), keep_refusal=True),
                                 'kind', None), 'unsupported_shape')

    def test_named_figures_require_every_edge(self):
        good = list(SYM)
        self.assertIs(pair('symploce', good).verdict((1, 2)), True)
        for bad in ([SYM[0], SYM_END], [SYM[0], SYM_HEAD],
                    [good[0], good[0]]):
            self.assertIs(pair('symploce', bad).verdict((1, 2)), False)
        good = list(G)
        result = pair('analysed rhyme', good)
        self.assertEqual(len(result), 6)
        self.assertFalse(pair('analysed rhyme', [G[0], G[3]]))
        for i in range(4):
            self.assertFalse(pair('analysed rhyme', good[:i]+good[i+1:]))
            bad = good.copy(); bad[i] = D.out
            self.assertFalse(pair('analysed rhyme', bad))
        st = R.build_stream(good, get('eng'), stanzas=[0,0,1,1])
        self.assertFalse(R.line_pairs_for(R.REGISTRY['analysed rhyme'], st))
        self.assertNotIn('analysed rhyme', SW.DRAWABLE_EXHIBITS)
        self.assertIsInstance(R.pair_satisfies(R.REGISTRY['analysed rhyme'],
            stream(good), (0,-1), (1,-1)), R.Refusal)
        self.assertTrue(pair('blues AAB stanza',
            [SYM[0], SYM[0], L(F[3], F[4], C2)]))

    def test_full_graph_unknown_stays_inside_its_frame(self):
        # An unreadable member can leave its own full graph unresolved; it
        # cannot create an unknown relation with an unrelated adjacent frame.
        got = pair('symploce', [L(F[0], F[1], NW), L(F[0], F[2], NW),
                               L(F[3], F[1], C1), L(F[3], F[2], C1)])
        self.assertIs(got.verdict((1,2)), None)
        self.assertIs(got.verdict((1,3)), False)
        self.assertIs(got.verdict((3,4)), True)
        # A failed known head cannot be rescued into uncertainty merely by
        # an unreadable end elsewhere in the declared members.
        got = pair('symploce', [L(F[0], F[1], NW), L(F[3], F[2], NW)])
        self.assertIs(got.verdict((1,2)), False)

    def test_token_figures_judge_and_the_template_refuses_undeclared(self):
        # The three sain figures are judged over a line's own tokens and
        # answer on any stream (here: no instance, a real no); the 平仄
        # template needs a DECLARED pattern and refuses without one.
        st = stream([L(C1, C2, C3), L(C1, C2, C3)])
        for name in ('cynghanedd sain', 'cynghanedd sain gadwynog',
                     'cynghanedd sain lafarog'):
            got = R.line_pairs_for(R.REGISTRY[name], st)
            self.assertNotIsInstance(got, R.Refusal)
            self.assertEqual(len(got), 0)
        self.assertIsInstance(
            R.line_pairs_for(R.REGISTRY['平仄 tonal template'], st), R.Refusal)
        self.assertIsInstance(
            R.realise(R.REGISTRY['平仄 tonal template'], st), R.Refusal)

    def test_aliases_have_identical_execution(self):
        from quality.rhyme_constraints import QUANTIFIER_ALIASES
        st = stream([L(*A)])
        for alias, canon in QUANTIFIER_ALIASES.items():
            sch = dataclasses.replace(R.REGISTRY['paroemion'], figure=R.Figure(
                quantifier=alias, k=3, fraction=.8, frame='line'))
            canonical = dataclasses.replace(sch, figure=dataclasses.replace(sch.figure,
                                            quantifier=canon))
            self.assertEqual(sch.figure.quantifier, canon)
            self.assertEqual(R.assemble(sch, R.realise(sch, st), st),
                             R.assemble(canonical, R.realise(canonical, st), st))

    def test_paroemion_counts_one_sound_and_every_token(self):
        # A: words beginning on one consonant; B: on another.
        cases = [([L(*A[:4])], True),
                 ([L(*A[:4], B[0])], True),
                 ([L(*A[:3], B[0], B[1])], False),
                 ([L(*A[:3], NW)], None),
                 ([L(*A[:4], NW)], True)]
        sch = R.REGISTRY['paroemion']
        for lines, want in cases:
            st = stream(lines)
            found = R.assemble(sch, R.realise(sch, st), st)
            got = True if any(v is True for _,_,v in found) else None if found else False
            self.assertIs(got, want, (lines, found))
            st2 = stream(lines+[L(*B)])
            self.assertEqual(found, [x for x in R.assemble(sch, R.realise(sch, st2), st2)
                                     if x[0] == 0])
        # An intra-line figure cannot be requested as a between-line mandate.
        self.assertTrue(RT._all_same_line('paroemion'))

    def test_short_lifts_and_fourth_lift_predicate(self):
        sch = R.REGISTRY['fourth lift must not alliterate']
        for n in range(5):
            st = stream([L(*A[:4])])
            st.frames.lifts={0:tuple(range(n))}; st.frames.lift_source='declared'
            out = R.realise(sch, st, keep='all')
            self.assertFalse(isinstance(out, R.Refusal))
            self.assertEqual(any(e.verdict is True for e in out), n == 4)
        st = stream([L(*A[:3], B[0])]); R.search_lifts(st)
        self.assertFalse(any(e.verdict is True for e in R.realise(sch, st, keep='all')))
        st = stream([L(*A[:2])]); R.search_lifts(st)
        self.assertEqual(R.realise(sch, st), [])

    def test_refrain_fraction_and_suffix_keep_unread_word_positions(self):
        # The single letters stand for words; the unread token is drawn.
        for third in (NW, f'z x y {NW}', f'z x {NW} y'):
            with self.subTest(third=third):
                st = stream(['b x y', 'c x y', third])
                partial = R.mark_refrain_tail(st, min_fraction=0.6)
                self.assertEqual((partial['run'], partial['lines']), (('x', 'y'), [0, 1]))
                strict = R.mark_refrain_tail(st, min_fraction=1, lines=iter([0, 1, 2]))
                self.assertEqual(strict['candidates'], 3)
                if third.endswith(' y'):
                    self.assertEqual(strict['run'], ('y',))
                    self.assertEqual(strict['lines'], [0, 1, 2])
                else:
                    self.assertEqual(strict['found'], 0)
                    self.assertEqual(st.frames.refrain_tail, {})
                subset = R.mark_refrain_tail(st, min_fraction=1, lines=[0, 1])
                self.assertEqual((subset['run'], subset['candidates']), (('x', 'y'), 2))
                self.assertEqual(set(st.frames.refrain_tail), {0, 1})
        # Blank separators only enter the denominator if explicitly selected.
        st = stream(['b x', '', 'c x'])
        self.assertEqual(R.mark_refrain_tail(st, min_fraction=1)['found'], 2)
        self.assertEqual(R.mark_refrain_tail(st, min_fraction=1, lines=[0, 1, 2])['found'], 0)

    def test_full_refrain_length_locates_the_preceding_rhyme(self):
        schema = R.REGISTRY['qafiya (before the radif)']
        for width in (7, 8, 24):
            suffix = (['a', 'b', 'c', 'd', 'e', 'f', 'g', 'h'] * 3)[:width]
            tail = ' '.join(suffix)
            st = stream(['b ' + tail, 'c ' + tail, 'z ' + suffix[-1]])
            for population, fraction in (([0, 1], 1), ([0, 1, 2], 2 / 3)):
                result = R.mark_refrain_tail(st, lines=population, min_fraction=fraction)
                self.assertEqual((result['depth'], result['run'], result['lines']),
                                 (width, tuple(suffix), [0, 1]))
                self.assertEqual(set(R.line_pairs_for(schema, st)), {(1, 2)})
            whole = R.mark_refrain_tail(st, min_fraction=1)
            self.assertEqual((whole['depth'], whole['lines']), (1, [0, 1, 2]))

    def test_unread_word_immediately_before_refrain_does_not_shift_qafiya(self):
        schema = R.REGISTRY['qafiya (before the radif)']
        for first, expected in [('b x y', {(1, 2)}), (f'b {NW} x y', set())]:
            st = stream([first, 'c x y'])
            self.assertEqual(R.mark_refrain_tail(st, min_fraction=1)['run'], ('x', 'y'))
            found = R.line_pairs_for(schema, st)
            self.assertFalse(isinstance(found, R.Refusal))
            self.assertEqual(set(found), expected)

    # test_undecided_survives_cold_and_warm_bridge (a Persian stream) was
    # DELETED 2026-12-07 by the owner's ruling that the non-English checks go.

    def test_whole_vocabulary_keeps_unknown_through_memo(self):
        # A default-band pair whose consonance is undecided on the merged
        # channels and holds under one whole reading of its words (standing
        # rule 5, `MISSING.md` M-323). THE DRAFT IS DRAWN (7 Dec 2026): eight
        # neighbouring lines of one song of the whole English collection
        # (`CL.runs`). Until then this read one item of a single work by its
        # number, which the owner's rule of that day forbids.
        # CONTROL: a pair of the draft stands undecided in `consonance`, both
        # of its end words are in the dictionary, the any-reading resolver
        # finds a reading that holds it, and, read unbound, it stands in an
        # interior schema (one declared with at least one member NOT
        # line-final). A draft with no such pair is passed over, and the
        # number passed over is printed.
        import lyric_harness as lh
        from unittest.mock import patch
        width = 8
        interior = {name for name, sch in R.REGISTRY.items()
                    if any(p.kind == 'both_line_final' and p.polarity is False
                           for p in sch.placement)}
        passed, pair = 0, None
        for run in CL.runs(MEMO_TRIES, width, 'production-relations/memo-draft'):
            lines = run['lines']
            R._WVP_MEMO.clear()
            got = R.whole_vocabulary_pairs(lines, get('eng'),
                                           bearing=set(range(width)))
            for cand in sorted(p for p, names in got.undecided.items()
                               if 'consonance' in names):
                ends = [CL.words_of(lines[k - 1])[-1:] for k in cand]
                if (all(e and e[0] in _RAW for e in ends)
                        and set(got.get(cand, ())) & interior
                        and got.resolve_readings(cand, ['consonance'])[0]):
                    pair = cand
                    break
            if pair:
                break
            passed += 1
        print(f'  memo draft: 1 drawn, {passed} passed over with no pair '
              f'that resolves an undecided consonance and stands in an '
              f'interior schema')
        self.assertIsNotNone(pair, 'CONTROL: no drawn draft has the pair')
        ends = {CL.words_of(lines[k - 1])[-1] for k in pair}
        # THROUGH THE MEMO: the second call is answered from `_WVP_MEMO` and
        # keeps the pair's listing and what stays undecided there.
        again = R.whole_vocabulary_pairs(lines, get('eng'),
                                         bearing=set(range(width)))
        self.assertEqual(sorted(again.get(pair, ())), sorted(got.get(pair, ())))
        self.assertEqual(sorted(again.undecided.get(pair, ())),
                         sorted(got.undecided.get(pair, ())))
        self.assertIn('consonance', again.undecided[pair])
        # The resolver names each reading that holds consonance as one of
        # the pair's two end words and the sounds it is read with.
        held = again.resolve_readings(pair, ['consonance'])[0]
        self.assertEqual(set(held), {'consonance'})
        for reading in held['consonance']:
            word, _, sounds = reading.partition(' = ')
            self.assertIn(word.lower(), ends, reading)
            self.assertTrue(sounds.split(), reading)
        # The letter scheme that groups that pair alone neither refuses nor
        # charges it; it binds the END words, where no interior schema can
        # stand, so none is named among the pair's satisfiers; and asking
        # only the requested pairs answers as the full query does.
        letters = [chr(ord('A') + k) for k in range(width)]
        letters[pair[1] - 1] = letters[pair[0] - 1]
        scheme = ''.join(letters)
        checked = lh.check_scheme(lh.Lexicon(), lines, scheme, lh.Declaration())
        self.assertFalse(any(tuple(v[:2]) == pair for v in checked['violations']))
        self.assertFalse(any(tuple(v['lines']) == pair for v in checked['refusals']))
        self.assertFalse([d for d in checked['pairs_schema_satisfied']
                          if set(d['satisfied_by']) & interior])
        original = R.whole_vocabulary_pairs
        def full_query(*args, **kwargs):
            kwargs.pop('requested_pairs', None)
            return original(*args, **kwargs)
        with patch.object(R, 'whole_vocabulary_pairs', side_effect=full_query):
            baseline = lh.check_scheme(lh.Lexicon(), lines, scheme, lh.Declaration())
        self.assertEqual(checked, baseline)

    def test_exact_declared_endpoint(self):
        sch = R.REGISTRY['perfect rhyme']
        for line in (L(C1, NW), f'{C1} 我', L(C1, NW2)):
            st = stream([line, C2])
            got = R.line_pairs_for(sch, st)
            self.assertIs(got.verdict((1,2)), None, line)
            self.assertIs(R.pair_satisfies(sch, st, (0,-1), (1,-1)), None, line)
            self.assertFalse(any(e.verdict is True for e in R.realise(sch,st)),line)
        self.assertIs(pair('perfect rhyme', [L(NW, C1), C2]).verdict((1,2)), True)

    def test_registered_english_keeps_homographs(self):
        phon = get('eng')
        # W has two dictionary entries that differ in the vowel; W1 rhymes
        # with the first; the third word closes as W does on another vowel.
        self.assertEqual(phon.reading_status(W)[0], MERGED)
        for _ in range(2):
            self.assertIs(pair('perfect rhyme', WL).verdict((1,2)),None)
        self.assertIs(pair('perfect rhyme',[W, D.split_neither]).verdict((1,2)),False)
        same = [W, W1]
        self.assertIs(pair('perfect rhyme',same).verdict((1,2)),None)
        self.assertIs(pair('perfect rhyme',same,English(readings='first')).verdict((1,2)),True)
        self.assertIs(pair('perfect rhyme',same).verdict((1,2)),None)

    def test_scalar_scheme_preserves_endpoint_and_reading_refusals(self):
        import lyric_harness as lh
        lex, decl = lh.Lexicon(), lh.Declaration()
        for lines in ([f'{C1} 我', C2], [L(C1, NW2), C2],
                      [L(C1, NW), C2], ['', C2]):
            for _ in range(2):
                got = lh.check_scheme(lex, lines, 'AA', decl)
                self.assertEqual(len(got['refusals']), 1, lines)
                self.assertFalse(got['violations'], lines)
                self.assertEqual(got['pairs_judged'], 0, lines)
        # A word with several readings is no longer a refusal (standing rule
        # 5): the two-reading pair is JUDGED, and it holds, because one
        # reading rhymes.
        got = lh.check_scheme(lex, WL, 'AA', decl)
        self.assertEqual((got['refusals'], got['violations'], got['pairs_judged']),
                         ([], [], 1))
        self.assertEqual(lh.raw_final_token(f'{C1} 我'), '我')
        self.assertEqual(lh.line_anchors(lex, L(C1, NW2))[0], [])
        control = lh.check_scheme(lex, [L(NW, C1), C2], 'AA', decl)
        self.assertEqual(control['pairs_judged'], 1)
        self.assertFalse(control['violations'])

    def test_cli_scheme_surfaces_unknown_without_a_false_violation(self):
        import subprocess
        cli = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'lyric_harness.py')
        for lines in ([f'{C1} 我', C2],):
            result = subprocess.run([sys.executable, cli, 'scheme', 'AA', *lines],
                                    capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('REFUSED', result.stdout.upper())
            self.assertNotIn('violations: 1', result.stdout)
        # Several readings are not an unknown (standing rule 5): judged, held.
        result = subprocess.run([sys.executable, cli, 'scheme', 'AA', *WL],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('mandated 1  judged 1  refused 0', result.stdout)
        self.assertNotIn('violations: 1', result.stdout)

    def test_endpoint_reading_does_not_rebind_an_earlier_homograph(self):
        import lyric_harness as lh
        lex=lh.Lexicon()
        # W twice in one line round a word the engine always demotes, with
        # W's SECOND entry declared for the end.
        first, second = D.split_vowels
        pron=next(p for p in lex.entries[W] if second + '1' in p)
        anchors,_,_=lh.line_anchors(lex,L(W, D.weak, W),endpoint_pronunciations=[pron])
        whole=max(anchors,key=len)
        self.assertEqual(whole[0]['nucleus'],first)
        self.assertEqual(whole[-1]['nucleus'],second)

    # test_chinese_tone_and_standard_native_parity was DELETED 2026-12-07 by
    # the owner's ruling that the non-English checks go.

    def test_full_population_and_report_do_not_accept_partial_edges(self):
        sch = R.REGISTRY['monorhyme / leash']
        positive = stream([C1, C2, C3])
        self.assertEqual(len(R.line_pairs_for(sch,positive)),3)
        negative = stream([C1, C2, X1])
        self.assertFalse(R.line_pairs_for(sch,negative))
        # Changing a third line invalidates a whole-frame figure even when
        # the queried pair stays byte-identical (cannot reuse pair-only memo).
        self.assertIs(R.line_pairs_for(sch,positive).verdict((1,2)),True)
        self.assertIs(R.line_pairs_for(sch,negative).verdict((1,2)),False)
        unreadable = stream([C1, C2, NW])
        self.assertIs(R.line_pairs_for(sch,unreadable).verdict((1,2)),None)
        for name, lines in [('symploce',[SYM[0], SYM_END]),
                            ('analysed rhyme',[G[0], G[3]]),
                            ('paroemion',[L(*A[:3], B[0], B[1])])]:
            report = R.relation_report(stream(lines),schemas={name:R.REGISTRY[name]})
            self.assertEqual(report['ran_and_fired'],0,(name,report))

    def test_chain_rhyme_judges_a_declared_pair_at_the_pair(self):
        # M-316 (M-311 F3). A DECLARED `schema:chain rhyme (rap)` pair was
        # answered by the REGISTRY's `forall`/song figure, which needs one
        # component spanning every line and never assembles, so a pair that
        # chains was a SCHEME_VIOLATION (found on a song draft, its group Q).
        from quality.revise import Reviser
        from quality.schemes import mandate
        sch = R.REGISTRY['chain rhyme (rap)']
        declared = R.declared_pair_schema(sch)
        self.assertEqual((sch.figure.quantifier, sch.figure.frame), ('forall', 'song'))
        self.assertFalse(R.pair_scope_representable(sch))
        self.assertTrue(R.pair_scope_representable(declared))
        self.assertEqual(dataclasses.replace(declared, figure=sch.figure), sch)
        # Lines 1 and 2 end on a two-syllable rhyme and then a one-syllable
        # rhyme, so their last three vowels agree in order; line 3 is two
        # words that share no sound with the three-word rhyme.
        chains = [L(F[0], D.pair2[0], C1), L(F[1], D.pair2[1], C2),
                  L(X1, X2), L(F[2], F[3], D.out)]
        broken = [chains[0], chains[2], chains[1], chains[3]]
        # The premise: the whole-song assembly finds no pair anywhere here.
        self.assertFalse(R.line_pairs_for(sch, stream(chains)))
        self.assertIs(R.line_pairs_for(declared, stream(chains),
                                       requested_pairs=[(1, 2)]).verdict((1, 2)), True)
        self.assertIs(R.line_pairs_for(declared, stream(broken),
                                       requested_pairs=[(1, 2)]).verdict((1, 2)), False)
        rv = Reviser()
        for lines, violated in ((chains, False), (broken, True)):
            got = rv.grade(list(lines), mandate(
                [['1', '2']], n_lines=len(lines),
                default_relation='schema:chain rhyme (rap)'))
            self.assertFalse(got['refusals'], lines)
            self.assertEqual(bool(got['violations']), violated, lines)

    def test_chain_rhyme_rescues_nothing_under_the_default_rule(self):
        # M-316, the owner's scope: the declared-pair figure is read ONLY where
        # a mandate names chain rhyme. An UNDECLARED group (the whole-vocabulary
        # default, `battery.py`'s route) keeps the REGISTRY figure, which needs
        # one component spanning every line, so chain rhyme rescues no pair
        # there.
        # THE DRAFT IS DRAWN (7 Dec 2026): eight neighbouring lines of one song
        # of the whole English collection (`CL.runs`), every pair of them
        # mandated (`AAAAAAAA`). Until then this read two cited rows of a
        # single work, which the owner's rule of that day forbids.
        # CONTROL, the mutation that makes the check live: with the declared
        # figure swapped into the REGISTRY, the default rule rescues a pair it
        # flags otherwise. A draft where the swap rescues none is passed over,
        # and the number passed over is printed. A default rule that read the
        # declared figure itself would leave no such draft.
        # Then, with the REGISTRY figure back, the default rule flags exactly
        # what it flagged before the swap, and a grade whose mandate names
        # chain rhyme for the rescued pair neither refuses nor charges it,
        # and credits it to chain rhyme.
        import lyric_harness as lh
        from quality.revise import Reviser
        from quality.schemes import mandate
        lex, decl = lh.Lexicon(), lh.Declaration()
        scheme = 'AAAAAAAA'
        sch = R.REGISTRY['chain rhyme (rap)']

        def flagged(lines):
            R._WVP_MEMO.clear()
            res = lh.check_scheme(lex, lines, scheme, decl)
            return {(v[0], v[1]) for v in res['violations']}

        def swapped(lines):
            R.REGISTRY['chain rhyme (rap)'] = R.declared_pair_schema(sch)
            try:
                return flagged(lines)
            finally:
                R.REGISTRY['chain rhyme (rap)'] = sch
                R._WVP_MEMO.clear()
        passed, rescued = 0, []
        for run in CL.runs(CHAIN_TRIES, len(scheme),
                           'production-relations/chain-draft'):
            lines = run['lines']
            before = flagged(lines)
            rescued = sorted(before - swapped(lines)) if before else []
            if rescued:
                break
            passed += 1
        print(f'  chain-rhyme draft: 1 drawn, {passed} passed over where the '
              f'swap rescues no pair')
        self.assertTrue(rescued, 'CONTROL: the swap rescues no pair in any '
                                 'drawn draft')
        self.assertEqual(flagged(lines), before)
        a, b = rescued[0]
        got = Reviser().grade(list(lines), mandate(
            [[str(a), str(b)]], n_lines=len(lines),
            default_relation='schema:chain rhyme (rap)'))
        self.assertFalse(got['refusals'], (a, b))
        self.assertFalse(any(tuple(v['lines']) == (a, b)
                             for v in got['violations']), (a, b))
        # Neither refused nor charged is not yet a pass: the pair must be
        # judged, and credited to the declared chain rhyme.
        held = [v for v in got['verdicts'] if tuple(v['lines']) == (a, b)]
        self.assertTrue(held, (a, b))
        for v in held:
            self.assertIn('schema:chain rhyme (rap)', v['satisfied_by'],
                          (a, b, v['satisfied_by']))

    def test_scalar_pronunciation_consensus(self):
        import lyric_harness as lh
        lex, decl = lh.Lexicon(), lh.Declaration()
        judge = RT.coarse_relation_consensus
        # CLAUDE.md standing rule 5 (owner, 2026-10-01): an obligation holds
        # when ANY reading holds it (the two-reading word's first reading
        # rhymes with its partner);
        # a prohibition is charged only when EVERY reading triggers it; the
        # instruments' unanimity is still reachable and still undecided here.
        self.assertIs(judge(lex,WL[0],WL[1],decl),True)
        self.assertIs(judge(lex,WL[0],WL[1],decl,quantifier='all'),False)
        self.assertIs(judge(lex,WL[0],WL[1],decl,quantifier='unanimous'),None)
        self.assertIs(judge(lex,C1,C2,decl,relation='RHYME'),True)
        self.assertIs(judge(lex,W,D.split_far,decl,relation='RHYME'),False)
        self.assertIs(judge(lex,NW,C2,decl),None)

    def test_no_candidate_pair_cap_remains(self):
        # The 2,000,000-comparison cap and the planning bound derived from it
        # are deleted (owner ruling 2026-09-28): realise() enumerates every
        # candidate pair unless a caller passes its own max_pairs.
        self.assertFalse(hasattr(R, 'MAX_CANDIDATE_PAIRS'))
        self.assertFalse(hasattr(R, 'planning_work_bound'))
        sch = R.REGISTRY['compound / phrasal rhyme']
        for n in (1, 3, 8):
            st = stream([f'{C1} ' * 12] * n)
            self.assertIsInstance(R.realise(sch, st, keep='all'), list)

    # test_sanskrit_authoritative_line_and_boundaries was DELETED 2026-12-07
    # by the owner's ruling that the non-English checks go.


class FullShapeSearch(unittest.TestCase):
    """STAGE 4 FIX ROUND (2026-11-18). `_full_shape` searches for its member
    tuples instead of drawing every one, and must return what the plain
    enumeration returns: the same figures, edges and verdicts, in the same
    order. Streams are drawn by seed from dictionary words; the reference
    below restates the three line-member judges with no search and no
    early stop."""

    @staticmethod
    def _cells():
        """-> {(vowel, coda): [words]}: the dictionary's words of 3 to 5
        letters that the phonology reads as one syllable ending in a
        consonant, with nothing in the reading left open. The dictionary
        row picks the candidates; the phonology's own reading files them."""
        import collections
        import lyric_harness as LH
        eng, cells = get('eng'), collections.defaultdict(list)
        with open(LH.CMUDICT_PATH, encoding='utf-8') as fh:
            for ln in fh:
                w, *ph = ln.split('#')[0].split() or ['']
                if not (w.isalpha() and 3 <= len(w) <= 5 and ph
                        and sum(x[-1].isdigit() for x in ph) == 1
                        and not ph[-1][-1].isdigit()):
                    continue
                sy = eng.syllabify(w)
                if len(sy) == 1 and sy[0].coda and not any(
                        R.uncertain(x) for x in (sy[0].onset, sy[0].nucleus,
                                                 sy[0].coda, sy[0].prominence)):
                    cells[(sy[0].nucleus, tuple(sy[0].coda))].append(w)
        return cells

    @staticmethod
    def _grid(rng, cells, nv, nc):
        """-> (vowels, codas) drawn by seed with two or more words in every
        vowel x coda cell."""
        vowels = sorted({v for v, _ in cells})
        codas = sorted({c for _, c in cells})
        while True:
            vs, cs = rng.sample(vowels, nv), rng.sample(codas, nc)
            if all(len(cells.get((v, c), ())) >= 2 for v in vs for c in cs):
                return vs, cs

    def _streams(self):
        """-> [(kind, lines, stanzas)] by seed, in four kinds. No line is
        composed: each is zero to two head words and one end word, all
        drawn from the dictionary, or an earlier line again.

        'mixed': end words from a vowel x coda grid, so crossed pairs,
        full rhymes and misses all occur; a share of lines repeat an
        earlier line; a share end in a generated token no dictionary
        holds, so an edge reads None.
        'late crossed': three lines whose two bound edges hold, a fourth
        that breaks an edge only as the last-bound member, a fourth that
        closes the figure, and a line that ends unread, after other grid
        lines.
        'late repeat': one line twice, then lines that do not rhyme it,
        then a line that ends unread.
        'pairs': printed pairs of lines that share a first and a last word
        around a different middle word, among pairs that share nothing."""
        import random
        cells = self._cells()
        rng = random.Random('stage4-fix-full-shape-search')
        every = sorted(w for ws in cells.values() for w in ws)
        out = []

        def stanzas(n):
            k = rng.randint(1, min(3, n))
            cuts = sorted(rng.sample(range(1, n), k - 1))
            return [sum(1 for c in cuts if i >= c) for i in range(n)]

        def unread():
            # Consonants only: no dictionary word, so the stream gives it
            # no syllables and an edge that ends on it reads None.
            return ''.join(rng.choice('bcdfghjklmnpqrstvwxz') for _ in range(7))

        for n in (4, 5, 7, 9, 12, 16, 20, 24) * 3:
            vs, cs = self._grid(rng, cells, rng.randint(2, 3), rng.randint(2, 3))
            heads = rng.sample(every, 3)
            again, lost = rng.choice((0.1, 0.3, 0.5)), rng.choice((0.0, 0.1))
            lines = []
            for _ in range(n):
                if lines and rng.random() < again:
                    lines.append(rng.choice(lines))
                    continue
                end = (unread() if rng.random() < lost else
                       rng.choice(cells[(rng.choice(vs), rng.choice(cs))]))
                lines.append(' '.join(rng.choices(heads, k=rng.randint(0, 2))
                                      + [end]))
            out.append(('mixed', lines, stanzas(n)))
        for n in (6, 7, 9, 12):
            (v1, v2, v3), (c1, c2) = self._grid(rng, cells, 3, 2)
            five = [rng.choice(cells[cell]) for cell in
                    ((v1, c1), (v2, c1), (v2, c2), (v3, c2), (v1, c2))]
            rest = [rng.choice(cells[(rng.choice((v1, v2, v3)),
                                      rng.choice((c1, c2)))])
                    for _ in range(n - 6)]
            out.append(('late crossed', rest + five + [unread()], [0] * n))
        for n in (4, 6, 9):
            (v1, v2), (c1, c2) = self._grid(rng, cells, 2, 2)
            twice = rng.choice(cells[(v1, c1)])
            rest = [rng.choice(cells[(v2, c2)]) for _ in range(n - 3)]
            out.append(('late repeat', [twice, twice] + rest + [unread()],
                        [0] * n))
        for n in (4, 8, 12):
            lines = []
            for _ in range(n // 2):
                first, last, mid_a, mid_b, x, y, z = rng.sample(every, 7)
                lines += ([f'{first} {mid_a} {last}', f'{first} {mid_b} {last}']
                          if rng.random() < 0.6 else
                          [f'{first} {mid_a} {last}', f'{x} {y} {z}'])
            out.append(('pairs', lines, stanzas(n)))
        return out

    @staticmethod
    def _reference(schema, st):
        """The figures by plain enumeration -> ([(frame, members, edges,
        verdict)], late). Every member tuple of every frame, in
        `itertools.combinations` order; every edge of the judge is asked,
        with no early stop and no search; a tuple with a False edge is left
        out. `late` counts the tuples left out only by an edge on their
        last-bound member."""
        import itertools
        fig = schema.figure
        frames = {}
        for li in range(len(st.lines)):
            if st.lines[li] or st.lexical_tokens[li]:
                frames.setdefault(st.line_stanzas[li] if fig.frame == 'stanza'
                                  else li // 2, []).append(li)
        asked = {}

        def ask(base, la, lb, ta=-1, tb=-1):
            # -> ('missing', None) or ('judged', Instance): one pair of
            # lines under one edge schema, at the named word of each.
            key = (base.name, base.spans, la, lb, ta, tb)
            if key not in asked:
                spans = []
                for li, ti, rule in ((la, ta, base.spans[0]),
                                     (lb, tb, base.spans[-1])):
                    ti = len(st.lexical_tokens[li]) + ti if ti < 0 else ti
                    ids = st.tokens.get((li, ti), ())
                    try:
                        got = (list(R._spans_at(rule, st, ids, f"L{li}.T{ti}"))
                               if ids else [])
                    except R.NoReferent:
                        got = []
                    if not got:
                        break
                    spans.append(got[0])
                asked[key] = (('judged', R.evaluate(dataclasses.replace(
                    base, placement=(), figure=R.PAIR), *spans, st))
                    if len(spans) == 2 else ('missing', None))
            return asked[key]

        out, late = [], 0
        n = 2 if schema.judge == 'symploce' else fig.nodes
        for frame, ls in frames.items():
            for members in itertools.combinations(ls, n):
                if schema.judge == 'symploce':
                    wa, wb = (st.lexical_tokens[m] for m in members)
                    ep = dataclasses.replace(R.REGISTRY['anaphora'],
                                             spans=(R.END_WORD, R.END_WORD))
                    plan = [('value', len(wa) > 2 and len(wb) > 2 and
                             [w.lower() for w in wa[1:-1]] !=
                             [w.lower() for w in wb[1:-1]], 1),
                            ('edge', (R.REGISTRY['anaphora'], 0, 1, 0, 0), 1),
                            ('edge', (ep, 0, 1), 1)]
                elif schema.judge == 'crossed':
                    plan = [('edge', (R.crossed_edge(label), ai, bi),
                             max(ai, bi)) for ai, bi, label in fig.edges]
                else:
                    a, b, _ = members
                    pr = R.REGISTRY['perfect rhyme']
                    plan = [('value', st.text_lines[a].strip().casefold() ==
                             st.text_lines[b].strip().casefold(), 1),
                            ('edge', (pr, 0, 2), 2), ('edge', (pr, 1, 2), 2)]
                edges, values, false_at = [], [], []
                for what, arg, bound in plan:
                    if what == 'value':
                        values.append(arg)
                    else:
                        base, ai, bi, *tok = arg
                        state, e = ask(base, members[ai], members[bi], *tok)
                        if state == 'judged':
                            edges.append(e)
                        values.append(e.verdict if state == 'judged' else None)
                    if values[-1] is False:
                        false_at.append(bound)
                if false_at:
                    late += min(false_at) == n - 1
                    continue
                out.append((frame, tuple(m + 1 for m in members), edges,
                            R.tri_and(values)))
        return out, late

    def test_the_search_returns_what_enumeration_returns(self):
        import collections
        names = {'crossed': 'analysed rhyme', 'aab': 'blues AAB stanza',
                 'symploce': 'symploce'}
        self.assertEqual({R.REGISTRY[n].judge for n in names.values()},
                         set(R.LINE_MEMBER_JUDGES))
        figures, late, open_ = (collections.Counter() for _ in range(3))
        kinds = collections.Counter()
        for kind, lines, stanzas in self._streams():
            st = R.build_stream(lines, get('eng'), stanzas=stanzas,
                                stanza_source='test declaration')
            kinds[kind] += 1
            for judge, name in names.items():
                schema = R.REGISTRY[name]
                want, n_late = self._reference(schema, st)
                got = R._full_shape(schema, st)
                with self.subTest(kind=kind, judge=judge, lines=lines,
                                  stanzas=stanzas):
                    self.assertEqual(
                        [(f, e.members, list(e), v) for f, e, v in got], want)
                figures[judge] += len(want)
                open_[judge] += sum(1 for *_, v in want if v is None)
                late[(kind, judge)] += n_late
        # The draw itself: every judge finds figures, undecided ones among
        # them where the search prunes, and tuples that fall only at their
        # last-bound member occur in the kind built for it.
        self.assertEqual(set(kinds), {'mixed', 'late crossed', 'late repeat',
                                      'pairs'})
        self.assertTrue(all(figures[j] > open_[j] for j in names),
                        (figures, open_))
        self.assertTrue(open_['crossed'] and open_['aab'], open_)
        self.assertTrue(late[('late crossed', 'crossed')], late)
        self.assertTrue(late[('late repeat', 'aab')], late)


if __name__=='__main__':
    unittest.main()
