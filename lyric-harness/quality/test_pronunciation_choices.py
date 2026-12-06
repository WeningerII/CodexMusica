"""Occurrence reading regressions against the real English dictionary/readers."""
import copy
import functools
import re
import sys
import types
import unicodedata
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lyric_harness as lh
from quality import corpus_lines as CL
from quality.phonology.eng import English
from quality import fit, pronunciation as P, rhyme_types as RT

# ---------------------------------------------------------------------------
# THE WORDS ARE DRAWN; THE MARKS ARE TYPED (the owner's ruling of 1 Dec 2026:
# no typed lines)
# ---------------------------------------------------------------------------
# This file is about where a declared reading lands when a line carries
# dashes, brackets, quotes, digits and accents. Every such mark below is
# typed, as it was; every English WORD round the marks is drawn from the song
# collection (`quality/corpus_lines.py`), and a line keeps the number of
# words it had, so each declared position is the one it was.
#
# A word is chosen by CMUdict's own entries (`cmu_raw_entries`):
#   REC   the last word of a drawn line whose entries are all two syllables,
#         the lexicon's first stressed on the second syllable and another
#         on the first. VERB is the first entry, NOUN the first entry
#         stressed on its first syllable.
#   SPL   a word with two entries of one stressed syllable that differ in
#         the vowel alone; SPL_RHYME rhymes with its first entry.
#   F     plain one-syllable words with one entry and one lexicon reading,
#         none of them a word the engine demotes.
#   WEAK_MID, WEAK_ANY  a drawn word the engine demotes inside a phrase, and
#         one it demotes anywhere; WEAK_RHYME rhymes with WEAK_MID.
#   OOV, OOV2   the last words of two drawn lines that the lexicon cannot
#         read; HYPHENED a hyphen-joined last word it cannot read.
#   ACCENTED    a last word with one accented letter whose plain spelling
#         the dictionary reads (39 files print one).
# The drawn words are printed once with the seed. Left as typed: the Han
# character and the numeral 1966, which are marks here, not words.
_LEX = lh.Lexicon()
_RAW = _LEX.cmu_raw_entries
_DEMOTED = lh.WEAK_ALWAYS | lh.WEAK_NONFINAL


def _marks(entry):
    return ''.join(p[-1] for p in entry if p[-1].isdigit())


def _rime(entry):
    """-> the entry's sounds from its last stressed vowel on, stress marks
    dropped, as the function layer prints a rhyme key."""
    at = max(k for k, p in enumerate(entry) if p[-1] in '12')
    return ' '.join(p.rstrip('012') for p in entry[at:])


@functools.lru_cache(maxsize=None)
def _plain(w):
    """-> the one entry of a lower-case word of three letters or more that
    the lexicon also gives one reading and does not demote; else None."""
    e = _RAW.get(w, ())
    if len(e) != 1 or not (w.isalpha() and w.islower() and len(w) > 2):
        return None
    if w in _DEMOTED or len(_LEX.pronunciation_variants(w)) != 1:
        return None
    return tuple(e[0])


def _one_syllable(w):
    e = _plain(w)
    return e is not None and _marks(e) == '1'


def _last_word(line):
    ws = CL.words_of(line)
    return ws[-1] if ws else ''


def _draw():
    D = types.SimpleNamespace()
    pool = [d['word'] for d in CL.draw_words(6000, 'pronunciation-choices/words')]

    def first(test, what, n=1, skip=()):
        out = [w for w in dict.fromkeys(pool) if w not in skip and test(w)][:n]
        if len(out) < n:
            raise SystemExit(f'draw seed {CL.seed()}: the 6,000 drawn words '
                             f'hold fewer than {n} {what}')
        return out

    def ending(tag, test, min_files=CL.MIN_FILES):
        test = functools.lru_cache(maxsize=None)(test)
        return CL.draw(1, 'pronunciation-choices/' + tag,
                       lambda l: bool(_last_word(l)) and test(_last_word(l)),
                       min_files=min_files)[0]['last_word']

    def stress_pair(w):
        es = _RAW.get(w, ())
        return (w.isalpha() and w.islower() and len(w) > 3 and len(es) >= 2
                and all(len(_marks(e)) == 2 for e in es)
                and _marks(es[0]) == '01' and any(_marks(e) == '10' for e in es))
    monos = [w for w in dict.fromkeys(pool) if _one_syllable(w)]

    def on_rime(rime, n):
        return [x for x in monos if _rime(_plain(x)) == rime][:n]
    D.rec = ending('stress_pair', lambda w: stress_pair(w)
                   and len(on_rime(_rime(_RAW[w][0]), 2)) == 2)
    D.verb = list(_RAW[D.rec][0])
    D.noun = list(next(e for e in _RAW[D.rec] if _marks(e) == '10'))
    # CHIME: two one-syllable words on the rime of REC's first entry.
    D.chime = on_rime(_rime(D.verb), 2)

    def split(w):
        es = [tuple(e) for e in _RAW.get(w, ())]
        if len(es) != 2 or not (w.isalpha() and len(w) > 2) or w in _DEMOTED \
                or any(_marks(e) != '1' for e in es):
            return None
        i = [next(k for k, p in enumerate(e) if p[-1].isdigit()) for e in es]
        if (i[0] != i[1] or es[0][:i[0]] != es[1][:i[0]]
                or es[0][i[0] + 1:] != es[1][i[0] + 1:] or not es[0][i[0] + 1:]
                or es[0][i[0]] == es[1][i[0]]):
            return None
        return es
    def rhyme_of(entry, skip=()):
        at = next(k for k, p in enumerate(entry) if p[-1].isdigit())
        return next((x for x in monos if x not in skip
                     and _plain(x)[-(len(entry) - at):] == tuple(entry[at:])
                     and _plain(x)[:len(_plain(x)) - (len(entry) - at)]
                     != tuple(entry[:at])), None)
    D.spl = next((w for w in dict.fromkeys(pool)
                  if split(w) and rhyme_of(split(w)[0])), None)
    if D.spl is None:
        raise SystemExit(f'draw seed {CL.seed()}: no two-reading word')
    D.spl_first, D.spl_second = (list(e) for e in split(D.spl))
    D.spl_rhyme = rhyme_of(D.spl_first)
    D.weak_mid = next((w for w in dict.fromkeys(pool)
                       if w in lh.WEAK_NONFINAL and w.isalpha() and len(w) > 2
                       and len(_RAW.get(w, ())) == 1
                       and _marks(_RAW[w][0]) == '1'
                       and rhyme_of(_RAW[w][0])), None)
    if D.weak_mid is None:
        raise SystemExit(f'draw seed {CL.seed()}: no phrase-weak word')
    D.weak_rhyme = rhyme_of(_RAW[D.weak_mid][0])
    D.weak_any = first(lambda w: w in lh.WEAK_ALWAYS and w.isalpha()
                       and len(_RAW.get(w, ())) >= 1, 'always-weak words')[0]
    taken = {D.spl, D.spl_rhyme, D.weak_rhyme, *D.chime}
    D.f = first(_one_syllable, 'plain one-syllable words', 18, skip=taken)
    # PAIR: a one-syllable rhyme, for two lines that must close alike; OFF:
    # a word on another rime than the last of F.
    a = next(w for w in monos if w not in taken and w not in D.f
             and rhyme_of(_plain(w), skip=taken | set(D.f)))
    D.pair = (a, rhyme_of(_plain(a), skip=taken | set(D.f)))
    D.off = next(w for w in monos if w not in taken and w not in D.f
                 and _rime(_plain(w)) != _rime(_plain(D.f[3])))

    low = English(fallback='low', lexicon=lh.Lexicon(fallback='low'))

    def unread(w):
        return (w.isascii() and w.isalpha() and w.islower() and len(w) > 4
                and w not in _LEX.entries
                and bool(_LEX.transcribe_word(w)[1]))
    # OOV is also a word the low fallback reader can read (the last test of
    # the fallback needs one).
    D.oov = ending('unread', lambda w: unread(w) and low.read(w) is not None)
    D.oov2 = ending('unread_2', lambda w: unread(w) and w != D.oov)
    # The word draw's last word stops at a hyphen, so the hyphen-joined
    # word is read off the line's last chunk.
    def chunk(line):
        return line.split()[-1].strip(',.;:!?"\'()') if line.split() else ''
    D.hyphened = chunk(CL.lines(1, 'pronunciation-choices/unread_hyphen', lambda l: (
        re.fullmatch(r'[a-z]+-[a-z]+', chunk(l)) is not None
        and chunk(l) not in _LEX.entries))[0])

    def accented(w):
        if w.isascii() or not w.isalpha() or not w.islower():
            return False
        split_ = unicodedata.normalize('NFD', w)
        bare = ''.join(c for c in split_ if not unicodedata.combining(c))
        return (len(split_) == len(w) + 1 and bare in _RAW
                and unicodedata.normalize('NFC', w) == w
                and not unicodedata.combining(split_[-1]))
    D.accented = ending('accented', accented, min_files=1)
    D.unread = [CL.nonword(f'pronunciation-choices/unread_{k}', length=6)
                for k in range(3)]
    return D


D = _draw()
print(f'drawn at seed {CL.seed()} (set {CL.SEED_ENV} to draw others): '
      f'{vars(D)}')
REC, NOUN, VERB = D.rec, D.noun, D.verb
R_NOUN, R_VERB = _rime(NOUN), _rime(VERB)
SPL, F = D.spl, D.f
OOV, HYPH = D.oov, D.hyphened
U = D.unread


def cap(word):
    return word[0].upper() + word[1:]


def phones(word):
    """-> the one dictionary entry of a plain drawn word, as a list."""
    return list(_plain(word))


#: A word, two hyphens, the word again, a space, the word again: one token
#: and then one under reader scheme v1, three tokens under v2.
DASH = f'{cap(F[8])}--{F[8]} {F[8]}'
#: The line the readings are declared on: REC is its third word, and its
#: last word rhymes with the last word of LINE2.
LINE = f'{cap(F[0])} {F[1]} {REC}; {F[2]} {F[3]} {F[4]} {F[5]} {D.pair[0]}'
LINE_OTHER = f'{cap(F[7])} {F[1]} {REC}; {F[2]} {F[3]} {F[4]} {F[5]} {D.pair[0]}'
LINE2 = (f'{cap(F[9])} {F[10]} {F[11]} {F[12]} {F[13]} {F[14]} {F[15]} '
         f'{F[16]} {D.pair[1]}')
#: Two short lines ending on words the lexicon cannot read.
HYPH_LINE = f'{cap(F[0])} {F[1]} {HYPH}'
OOV_LINE = f'{cap(F[2])} {F[3]} {OOV}'
#: The endpoint lines of the two reader-scheme tables: the marks are typed,
#: the words drawn. Each is (line, v1 end word, v1 token, v2 end word, v2
#: token).
_A = cap(F[0])
ENDPOINTS = [
    (f'{_A} {F[1]} {F[2]} {F[3]} {F[4]} {F[5]} 我', '我', None, '我', None),
    (f'{F[0]} {F[1]} {F[2]} {F[3]} 1966', '1966', None, '1966', 5),
    (f"{_A} {F[1]} {F[2]} ({F[3]})", F[3], None, F[3], None),
    (f'({_A} {F[1]} {F[2]} {F[3]} {F[4]} {F[5]} {F[6]})', F[6], None, F[6], None),
    (f'{_A} {REC} ({REC})', REC, None, REC, None),
    (f"{_A} 's", "'s", None, f"{F[0]}'s", 1),
    (f'{_A} {REC}我', f'{REC}我', None, f'{REC}我', None),
    (f'{_A} {REC}2', f'{REC}2', None, f'{REC}2', 2),
    (f'{_A} ({F[1]}) {REC}', REC, 2, REC, 2),
    (f"{_A} 's {REC}", REC, 2, REC, 2),
    (f'{_A} **{REC}**!', REC, 2, REC, 2),
    ('', '', None, '', None), ('...', '', None, '', None),
]
#: The accented word with its accent written as a separate combining mark,
#: and the two pieces reader scheme v1 cuts it into at that mark.
ACC = D.accented
ACC_SPLIT = unicodedata.normalize('NFD', ACC)
_AT = next(k for k, c in enumerate(ACC_SPLIT) if unicodedata.combining(c))
ACC_PIECES = [ACC_SPLIT[:_AT], ACC_SPLIT[_AT + 1:]]


def choice(line=LINE, token=3, word=REC, phones=None, basis='dictionary'):
    return dict(line=line, token=token, word=word, phones=phones or NOUN,
                basis=basis, source='Writer: noun, the disc; explicit performance reading')

class PronunciationChoices(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = lh.Lexicon()
        # Reader scheme v1, the pre-batch cut: the legacy-replay coordinate.
        cls.base_v1 = cls.base.with_reader_scheme('v1')

    def lex(self, rows, base=None):
        lex = copy.copy(base or self.base)
        lex.pronunciations = P.validate_choices(rows, lex)
        return lex

    def test_caller_numbering_preserves_occurrences(self):
        lex = copy.copy(self.base.with_reader_scheme('v2'))
        lex._numbering_guard = True
        lex._numbering_notices = []
        row = choice(DASH, 2, F[8], phones(F[8]), basis='declared')
        with self.assertRaisesRegex(ValueError, 'ambiguous.*v1.*v2.*numbering'):
            P.validate_choices([row], lex)
        old = P.validate_choices([dict(row, numbering='v1')], lex)
        new = P.validate_choices([dict(row, numbering='v2')], lex)
        self.assertEqual(old[0]['token'], 3)
        self.assertEqual(new[0]['token'], 2)
        self.assertEqual(new[0]['numbering'], 'v2')
        self.assertEqual(P.validate_choices(old, lex), old)
        self.assertEqual(P.validate_choices(new, lex), new)
        self.assertTrue(lex._numbering_notices)
        stutter = f'{cap(F[9])}--{F[10]}'
        moved = choice(f'{stutter} {REC}', 2)
        self.assertEqual(P.validate_choices([moved], lex)[0]['token'], 3)
        split = choice(f'{stutter} {REC}', 1, stutter, ['AH1'], basis='declared')
        self.assertEqual(P.validate_choices([split], self.base_v1), [split])
        with self.assertRaises(ValueError):
            P.validate_choices([dict(split, numbering='v1')], lex)
        self.assertEqual(P.validate_choices([choice()], lex), [choice()])
        self.assertEqual(P.validate_choices([dict(choice(), numbering='v2')], lex),
                         [dict(choice(), numbering='v2')])
        # Library/default validator retains the exact old six-field contract.
        self.assertEqual(P.validate_choices([row], self.base.with_reader_scheme('v2')), [row])
        with self.assertRaises(ValueError):
            P.validate_choices([dict(row, numbering='v2')], self.base)
        legacy = copy.copy(self.base_v1)
        legacy._numbering_guard = True
        self.assertEqual(P.validate_choices([row], legacy), [row])
        self.assertEqual(P.fingerprint(P.validate_choices([row], legacy)), P.fingerprint([row]))

    def test_server_pinned_readings_survive_the_numbering_guard(self):
        # H1 (2026-10-15): the CLI guards every lexicon, and `pin_readings`
        # (the any-reading rule's trial lexicons) handed its OWN positions to
        # the unmarked-caller ambiguity check. A word, two hyphens and the
        # word again is one v1 token and two v2 tokens, so v2 T2 names a
        # different word than v1 T2: the
        # server's own pin was refused and the declared relation went
        # unjudged on main b887e5ef.
        line = f'{cap(SPL)}--{SPL}, {SPL} {F[1]} {F[2]}'
        lex = copy.copy(self.base.with_reader_scheme('v2'))
        lex._numbering_guard = True
        lex._numbering_notices = []
        unmarked = choice(line, 2, SPL, D.spl_first)
        # The caller-side safeguard is unchanged: an unmarked caller row at
        # a shifting position is still ambiguous.
        with self.assertRaisesRegex(ValueError, 'ambiguous'):
            P.validate_choices([unmarked], lex)
        pinned = P.pin_readings(lex, [(line, 2, SPL, D.spl_first)], 'server')
        self.assertIsNotNone(pinned)
        self.assertEqual([(r['token'], r['word'], r['numbering'])
                          for r in pinned.pronunciations], [(2, SPL, 'v2')])
        # A caller's marked seven-field row survives a pin beside it.
        marked = P.validate_choices([dict(unmarked, numbering='v2')], lex)
        held = copy.copy(lex)
        held.pronunciations = marked
        both = P.pin_readings(held, [(line, 3, SPL, D.spl_second)], 'server')
        self.assertIsNotNone(both)
        self.assertEqual(both.pronunciations[0], marked[0])
        self.assertEqual(both.pronunciations[1]['token'], 3)
        # An unguarded lexicon keeps the six-field interface.
        plain = self.base.with_reader_scheme('v2')
        six = P.pin_readings(plain, [(line, 2, SPL, D.spl_first)], 'server')
        self.assertIsNotNone(six)
        self.assertNotIn('numbering', six.pronunciations[0])

    def test_server_pin_judges_the_declared_relation_through_the_cli(self):
        # The same failure end to end: with the v2 supplement the guarded
        # CLI refused the pair as SCHEME_UNREADABLE; it is judged again.
        import json
        import subprocess
        import tempfile
        here = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            draft = Path(tmp) / 'draft.txt'
            # Line 2's second word rhymes with the first entry of SPL.
            draft.write_text(f'{cap(SPL)}--{SPL}, {SPL} {F[1]} {F[2]}\n'
                             f'{F[3]} {D.spl_rhyme} {F[4]} {F[5]} {F[6]} {F[7]}',
                             encoding='utf-8')
            for supplement in ('none', 'v2'):
                with self.subTest(supplement=supplement):
                    out = subprocess.run(
                        [sys.executable, str(here / 'lyric_harness.py'),
                         f'--lexicon-supplement={supplement}', '--reader-scheme=v2',
                         '--numbering=v2', 'brief', str(draft),
                         '--groups=1.T2,2.T2', '--relation=perfect rhyme'],
                        capture_output=True, text=True, cwd=str(here), timeout=600)
                    result = next(json.loads(l.split('lyric result: ', 1)[1])
                                  for l in out.stdout.splitlines()
                                  if 'lyric result: ' in l)
                    self.assertTrue(result['coverage']['certified'], out.stdout[-2000:])
                    self.assertEqual(result['coverage']['refused_obligations'], [])
                    self.assertNotIn('SCHEME_UNREADABLE',
                                     [f['code'] for f in result['findings']])

    def test_numbering_matrix_matches_independent_raw_piece_oracle(self):
        counts = {'mapped': 0, 'refused': 0, 'moved': 0}
        for separator in ('--', '—', ':', ':--', '/', ' '):
            w = F[8]
            for line in (f'{w}{separator}{w} {w}',
                         f'{w}{separator}({w}) {w}',
                         f'({w}) {w}{separator}{w}'):
                for source in P.NUMBERINGS:
                    source_tokens = lh.reader_token_spans(
                        line, '+voices' not in source, source.split('+')[0])
                    for target in P.NUMBERINGS:
                        lex = copy.copy(self.base)
                        lex.reader_scheme = target.split('+')[0]
                        lex.strip_parens = '+voices' not in target
                        lex._numbering_guard = True
                        target_tokens = lh.reader_token_spans(
                            line, lex.strip_parens, lex.reader_scheme)
                        for index, (word, pieces) in enumerate(source_tokens or (), 1):
                            with self.subTest(line=line, source=source, target=target, token=index):
                                # Oracle compares the readers' actual pieces directly;
                                # it does not call the production mapping helper.
                                expected = [i for i, item in enumerate(target_tokens or (), 1)
                                            if item == (word, pieces)]
                                row = choice(line, index, word, phones(F[8]), 'declared')
                                row['numbering'] = source
                                if len(expected) != 1:
                                    with self.assertRaises(ValueError):
                                        P.validate_choices([row], lex)
                                    counts['refused'] += 1
                                else:
                                    got = P.validate_choices([row], lex)[0]
                                    self.assertEqual(got['token'], expected[0])
                                    self.assertEqual(got['numbering'], target)
                                    self.assertEqual(target_tokens[got['token'] - 1][1], pieces)
                                    self.assertEqual(P.validate_choices([got], lex), [got])
                                    counts['mapped'] += 1
                                    counts['moved'] += got['token'] != index
        self.assertGreater(counts['mapped'], 100)
        self.assertGreater(counts['refused'], 0)
        self.assertGreater(counts['moved'], 0)

    def test_numbering_voices_and_token_slots(self):
        lex = copy.copy(self.base.with_reader_scheme('v2'))
        lex._numbering_guard = True
        row = choice(f'({F[8]}) {REC} {REC}', 2)
        self.assertEqual(P.validate_choices([dict(row, numbering='v2+voices')], lex)[0]['token'], 1)
        aside = choice(f'({REC}) {REC}', 1)
        with self.assertRaises(ValueError):
            P.validate_choices([dict(aside, numbering='v2+voices')], lex)
        lines = [DASH, f'{F[3]} {F[4]}']
        with self.assertRaisesRegex(ValueError, 'ambiguous'):
            P.numbered_groups([['1.T2', '2.end']], lines, lex)
        self.assertEqual(P.numbered_groups([['1.T2', '2.end']], lines, lex, 'v1'),
                         [['1.T3', '2.end']])
        self.assertEqual(P.numbered_groups([['1.line', '2.head', '2']], lines, lex),
                         [['1.line', '2.head', '2']])
        self.assertEqual(P.reading_options(lex, [U[0]])['items'][0]['numbering'], 'v2')
        self.assertEqual(P.reading_options(self.base_v1, [U[0]])['items'][0]['numbering'], 'v1')

    def test_fresh_v1_options_preserve_voices_occurrence(self):
        from collections import ChainMap
        w = F[9]
        line = f'({F[8]}) {w}, {w} {F[1]} {F[2]}'
        source = copy.copy(self.base_v1)
        source.strip_parens = False
        # CMUdict has only one reading of this word, so it ordinarily needs
        # no menu. Two explicit local fixture readings (its entry, and the
        # same with the stress taken off) exercise menu-origin metadata.
        weak = [x[:-1] + '0' if x[-1] == '1' else x for x in phones(w)]
        source.entries = ChainMap({w: [phones(w), weak]}, source.entries)
        option = next(row for row in P.reading_options(source, [line])['items']
                      if row['token'] == 2)
        self.assertEqual(option['numbering'], 'v1+voices')
        row = choice(line, option['token'], option['word'], phones(w), 'declared')
        row['numbering'] = option['numbering']
        for scheme in ('v1', 'v2'):
            target = copy.copy(self.base.with_reader_scheme(scheme))
            target._numbering_guard = True
            moved = P.validate_choices([row], target)[0]
            self.assertEqual(moved['token'], 1)
            self.assertEqual(moved['numbering'], scheme)
            self.assertEqual(lh.reader_token_spans(line, False, 'v1')[1][1],
                             lh.reader_token_spans(line, True, scheme)[0][1])
        legacy = choice(line, 1, w, phones(w), 'declared')
        self.assertEqual(P.fingerprint(P.validate_choices([legacy], self.base_v1)),
                         P.fingerprint([legacy]))

    def test_selected_meter_and_verbatim_returns_but_no_dictionary_mutation(self):
        lex = self.lex([choice()])
        for text in [LINE, LINE]:
            read = fit.read_line(text, English(lexicon=lex))
            self.assertFalse(read.prominence_undecided)
            self.assertFalse(read.refused)
            self.assertEqual(read.syllables, 9)
        self.assertTrue(fit.read_line(LINE_OTHER, English(lexicon=lex)).prominence_undecided)
        self.assertGreater(len(self.base.entries[REC]), 1)
        self.assertEqual(P.declaration_coverage(lex.pronunciations, [LINE, LINE])[0]['matching_lines'], [1, 2])
        self.assertEqual(P.declaration_coverage(lex.pronunciations, [f'{cap(F[7])} {F[1]} {REC}'])[0]['status'], 'refused')

    def test_two_identical_words_get_different_readings(self):
        line = f'{REC} {REC}'
        lex = self.lex([choice(line, 1), choice(line, 2, phones=VERB)])
        smap = lh.word_syllable_map(lex, line)
        self.assertEqual([s['stress'] for s in smap], [1, 0, 0, 1])
        read = fit.read_line(line, English(lexicon=lex))
        self.assertFalse(read.prominence_undecided)
        self.assertEqual([s.prominence for s in read.units], [1, 0, 0, 1])

    def test_explicit_stress_survives_function_word_defaults_in_every_reader(self):
        # A frozen run exposed an unjudgeable T5 anchor on a word the engine
        # demotes inside a phrase. Its documented explicit-reading recovery must
        # not silently demote the stress the writer has just declared.
        from quality.revise import Reviser
        from quality.schemes import mandate
        # A word the engine demotes inside a phrase, fifth of seven with a
        # colon after it; and a word it demotes anywhere, last of five. Each
        # is declared with its vowel stressed.
        stressed = [x[:-1] + '1' if x[-1].isdigit() else x
                    for x in _RAW[D.weak_any][0]]
        for line, token, word, said in (
                (f'{cap(F[0])} {F[1]} {F[2]} {F[3]} {D.weak_mid}: {F[4]} {F[5]}',
                 5, D.weak_mid, list(_RAW[D.weak_mid][0])),
                (f'{cap(F[0])} {F[1]} {F[2]} {F[3]} {D.weak_any}',
                 5, D.weak_any, stressed)):
            with self.subTest(word=word):
                lex = self.lex([choice(line, token, word, said, 'declared')])
                chosen = [s for s in lh.word_syllable_map(lex, line)
                          if s['widx'] == token - 1]
                self.assertEqual([s['stress'] for s in chosen], [1])
                default = [s for s in lh.word_syllable_map(self.base, line)
                           if s['widx'] == token - 1]
                self.assertEqual([s['stress'] for s in default], [0])
                read = fit.read_line(line, English(lexicon=lex))
                self.assertEqual([s.prominence for s in read.units
                                  if s.word == word], [1])
                self.assertIn(next(x for x in said if x[-1] == '1'),
                              lex.transcribe(line)[0])
                if word == D.weak_mid:
                    m = mandate([['1.T5', '2.end']], n_lines=2,
                                default_relation='class:RHYME')
                    lines = [line, f'{cap(F[6])} {F[7]} {F[8]} {D.weak_rhyme}']
                    # Undeclared, the word at T5 is no longer unanchorable: a
                    # small word may be sung stressed (standing rule 5), so the
                    # pair is judged rather than refused either way.
                    self.assertEqual(Reviser(lex=self.base).grade(lines, m)['pairs_refused'], 0)
                    report = Reviser(lex=lex).grade(lines, m)
                    self.assertEqual(report['pairs_refused'], 0, report)
                    self.assertFalse(report['violations'], report)
                else:
                    anchors, _, _ = lh.line_anchors(lex, line)
                    self.assertTrue(anchors)
                    self.assertTrue(all(a[-1]['stress'] == 1 for a in anchors))

    def test_declared_unknown_and_hyphenated_reading(self):
        for word in [cap(U[0]), f'{cap(U[0])}-{cap(U[1])}']:
            line = f'{cap(F[0])} {F[1]} ' + word
            lex = self.lex([choice(line, 3, word, ['Z', 'AY1', 'Z', 'IH0', 'K', 'S'], 'declared')])
            read = fit.read_line(line, English(lexicon=lex))
            self.assertFalse(read.refused, read.refused)
            self.assertEqual(read.syllables, 4)
            self.assertEqual(English(lexicon=lex).for_line(line).for_token(2).read(word).layer, 'declared')

    def test_options_are_actual_dictionary_choices_and_group_returns(self):
        opts = P.reading_options(self.base, [LINE, LINE])
        record = next(row for row in opts['items'] if row['word'] == REC)
        self.assertEqual(record['matching_lines'], [1, 2])
        self.assertIn(NOUN, [r['phones'] for r in record['dictionary_readings']])

    def test_options_are_scoped_to_lines_a_refused_obligation_names(self):
        # Another line, holding the two-reading word SPL.
        other = f'{cap(F[9])} {SPL} {F[10]} {F[11]} {F[12]} {F[13]}'
        lines = [LINE, other, LINE]
        full = P.reading_options(self.base, lines)
        self.assertEqual(full['total'], len(full['items']))
        self.assertIn(SPL, {row['word'].lower() for row in full['items']
                            if row['line'] == other})
        # Nothing refused: every reading gave the same verdict, so no choice
        # can move one. Nothing is listed; the count of ambiguous words stays.
        clean = P.reading_options(self.base, lines, {'refused_obligations': []})
        self.assertEqual((clean['items'], clean['scope'], clean['eligible']),
                         ([], 'no_refused_obligation', 0))
        self.assertEqual(clean['total'], full['total'])
        self.assertFalse(clean['truncated'])
        # A refused rhyme names both its lines; a verbatim return of a named
        # line is the same text and so the same choice.
        rhyme = P.reading_options(self.base, lines, {'refused_obligations': ['rhyme:2:9:0']})
        self.assertEqual(rhyme['scope'], 'refused_lines')
        self.assertEqual({row['line'] for row in rhyme['items']}, {other})
        self.assertEqual(rhyme['eligible'], len(rhyme['items']))
        prom = P.reading_options(self.base, lines, {'refused_obligations': ['prominence:L3']})
        self.assertEqual({row['line'] for row in prom['items']}, {LINE})
        record = next(row for row in prom['items'] if row['word'] == REC)
        self.assertEqual(record['matching_lines'], [1, 3])
        meter = P.reading_options(self.base, lines, {'refused_obligations': ['meter:SLOTS_EXCEEDED:L2']})
        self.assertEqual({row['line'] for row in meter['items']}, {other})
        # A refusal that names no line cannot rule any line out.
        unscoped = P.reading_options(self.base, lines,
                                     {'refused_obligations': ['rhyme:2:9:0', 'function:X:0']})
        self.assertEqual((unscoped['scope'], unscoped['items']), ('all', full['items']))
        self.assertEqual(P.refused_lines({'refused_obligations': ['return:4:36', 'prominence:L7']}),
                         ({4, 36, 7}, True))
        self.assertEqual(P.refused_lines(None), (set(), True))

    def test_invalid_declarations_refuse(self):
        bad = [dict(choice(), token=True), dict(choice(), token=2), dict(choice(), source=' '),
               dict(choice(), phones=['R', 'EH', 'K']), dict(choice(), phones=['R', 'K']),
               dict(choice(), phones=['R', 'AA1']), dict(choice(), basis='guessed'),
               dict(choice(), extra=True)]
        for row in bad:
            with self.subTest(row=row), self.assertRaises(ValueError): self.lex([row])
        with self.assertRaises(ValueError): self.lex([choice(), choice()])
        with self.assertRaises(ValueError): self.lex({})

    def test_rhyme_consensus_changes_only_selected_occurrence(self):
        # SPL ends two lines; `partner` ends on a rhyme of SPL's first entry.
        line = f'{cap(F[0])} {F[1]} {SPL}'
        partner = f'{cap(F[2])} {F[3]} {D.spl_rhyme}'
        lex = self.lex([choice(line, 3, SPL, D.spl_first)])
        decl = lh.Declaration()
        # Unanimity (the instruments' rule) is still undecided on the bare
        # spelling and decided once this occurrence declares a reading; the
        # declaration does not leak to another line's SPL. The graders'
        # default asks whether ANY reading holds (standing rule 5): it does.
        self.assertIsNone(RT.coarse_relation_consensus(self.base, line, partner, decl, relation='RHYME', quantifier='unanimous'))
        result = RT.coarse_relation_consensus(lex, line, partner, decl, relation='RHYME', quantifier='unanimous')
        self.assertIsNotNone(result)
        self.assertIsNone(RT.coarse_relation_consensus(lex, f'{cap(F[4])} {F[1]} {SPL}', partner, decl, relation='RHYME', quantifier='unanimous'))
        self.assertIs(RT.coarse_relation_consensus(self.base, line, partner, decl, relation='RHYME'), True)

    def test_named_pair_reads_each_occurrence_independently(self):
        line = f'{SPL} {SPL}'
        lex = self.lex([choice(line, 1, SPL, D.spl_first),
                        choice(line, 2, SPL, D.spl_second)])
        readers = tuple(English(lexicon=P.for_member(lex, line, SPL, i)) for i in [0, 1])
        pair = RT.classify_pair(SPL, SPL, English(), member_phons=readers)
        self.assertIsNotNone(pair)
        vowel = [next(x[:-1] for x in e if x[-1].isdigit())
                 for e in (D.spl_first, D.spl_second)]
        self.assertEqual(readers[0].syllabify(SPL)[0].nucleus, vowel[0])
        self.assertEqual(readers[1].syllabify(SPL)[0].nucleus, vowel[1])
        self.assertFalse(pair.unknown_channels)

    def test_stream_tokens_respect_unsung_asides_and_keep_scope(self):
        from quality import relations as R
        line = f'{cap(F[0])} ({F[1]} {F[2]}) {F[3]} {SPL}'
        vowel = [next(x[:-1] for x in e if x[-1].isdigit())
                 for e in (D.spl_first, D.spl_second)]
        lex = self.lex([choice(line, 3, SPL, D.spl_first)])
        stream = R.build_stream([line], English(lexicon=lex))
        self.assertEqual(stream.lexical_tokens, ((cap(F[0]), F[3], SPL),))
        self.assertEqual(stream.units[stream.tokens[(0, 2)][0]].syl.nucleus, vowel[0])
        lex.strip_parens = False
        lex.pronunciations = P.validate_choices([choice(line, 5, SPL, D.spl_second)], lex)
        stream = R.build_stream([line], English(lexicon=lex))
        self.assertEqual(len(stream.lexical_tokens[0]), 5)
        self.assertEqual(stream.units[stream.tokens[(0, 4)][0]].syl.nucleus, vowel[1])

    def test_scoped_cache_declarations_and_declared_units(self):
        from quality import relations as R
        line = f'{REC} {REC}'
        lex = self.lex([choice(line, 1), choice(line, 2, phones=VERB)])
        phon = English(lexicon=lex).for_line(line)
        self.assertNotEqual(phon.for_token(0).declaration(), phon.for_token(1).declaration())
        line = f'{cap(F[0])} {cap(U[0])}'
        lex = self.lex([choice(line, 2, cap(U[0]), ['AA1'] * 40, 'declared')])
        # (Read through the draft work bound until the owner deleted it
        # 2026-09-28; the stream is the reader that bound counted.)
        st = R.build_stream([line], English(lexicon=lex))
        self.assertEqual(len(st.units), 41)

    def test_no_hidden_fallback_when_adapter_declares_dictionary_only(self):
        lex = lh.Lexicon(fallback='low')
        # OOV: a drawn word the dictionary lacks and the fallback reads.
        self.assertIsNotNone(English(fallback='low', lexicon=lex).read(cap(OOV)))
        self.assertIsNone(English(lexicon=lex).read(cap(OOV)))

    def test_midline_and_named_grade_honor_selected_word(self):
        from quality.revise import Reviser
        from quality.schemes import mandate
        # SPL is third of six words; line 2 ends on a rhyme of its first entry.
        lines = [f'{cap(F[0])} {F[1]} {SPL} {F[2]} {F[3]} {F[4]}',
                 f'{cap(F[5])} {F[6]} {F[7]} {F[8]} {F[9]} {F[10]} {D.spl_rhyme}']
        lex = self.lex([choice(lines[0], 3, SPL, D.spl_first)])
        for relation in ['class:RHYME', 'type:perfect rhyme (last stressed syllable)']:
            m = mandate([['1.T3', '2.end']], n_lines=2, default_relation=relation)
            report = Reviser(lex=lex).grade(lines, m)
            self.assertEqual(report['pairs_judged'], 1, report)
            self.assertEqual(report['pairs_refused'], 0, report)
            self.assertFalse(report['violations'], report)

    def test_changing_bound_line_is_rejected_as_coverage_regression(self):
        from quality.revise import Reviser
        from quality.schemes import mandate
        before = [LINE, LINE2]
        after = [LINE_OTHER, before[1]]
        m = mandate('AA', n_lines=2, default_relation='class:ASSONANCE')
        result = Reviser(lex=self.lex([choice()])).verify(before, after, m, targeted={1})
        self.assertFalse(result['accepted'])
        # The regression this used to name, `prominence:L1`, was the deleted
        # prominence band's obligation (owner ruling 2026-10-01, CLAUDE.md
        # standing rule 5): no layer regresses now, and the retired reading
        # is still recorded as retired, never as a regression.
        self.assertEqual(result['layer_coverage_regressions'], [])
        self.assertNotIn('pronunciation:1', result['layer_coverage_regressions'])
        retired = next(row for row in result['coverage_after']['obligations']
                       if row['id'] == 'pronunciation:1')
        self.assertEqual(retired['status'], 'not_requested')
        self.assertTrue(retired['retired'])
        self.assertFalse(retired['matching_lines'])

    def test_marked_reading_retires_after_revision_without_rebinding(self):
        from quality.revise import Reviser
        from quality.schemes import mandate
        lex = copy.copy(self.base.with_reader_scheme('v2'))
        lex._numbering_guard = True
        lex.pronunciations = P.validate_choices([dict(choice(), numbering='v2')], lex)
        before = [LINE, LINE2]
        after = [LINE_OTHER, before[1]]
        result = Reviser(lex=lex).verify(before, after,
            mandate('AA', n_lines=2, default_relation='class:ASSONANCE'), targeted={1})
        retired = next(row for row in result['coverage_after']['obligations']
                       if row['id'] == 'pronunciation:1')
        self.assertTrue(retired['retired'])
        self.assertEqual(retired['matching_lines'], [])
        self.assertEqual(retired['status'], 'not_requested')

    def test_actual_cli_parses_choices_and_exports_options(self):
        import json, subprocess, tempfile
        with tempfile.TemporaryDirectory() as directory:
            draft = Path(directory) / 'draft.txt'
            draft.write_text(LINE + '\n' + LINE2 + '\n')
            result = subprocess.run([sys.executable, str(Path(lh.__file__).resolve()),
                '--pronunciations=' + json.dumps([choice()]), 'brief', str(draft),
                '--groups=1,2', '--relation=class:ASSONANCE'], capture_output=True, text=True)
            self.assertIn(result.returncode, [0, 2, 3], result.stderr)
            self.assertIn('"pronunciation_options":', result.stdout)
            self.assertIn('"pronunciations":[', result.stdout)

    def test_actual_cli_numbered_groups_and_returns(self):
        import json, subprocess, tempfile
        with tempfile.TemporaryDirectory() as directory:
            draft = Path(directory) / 'draft.txt'
            draft.write_text(f'{DASH}\n{DASH}\n')
            base = [sys.executable, str(Path(lh.__file__).resolve()),
                    '--reader-scheme=v2', 'brief', str(draft)]
            for field in ('groups', 'returns'):
                refused = subprocess.run(base + [f'--{field}=1.T2,2.T2'],
                                         capture_output=True, text=True)
                self.assertIn(f'{field}: ambiguous token 2', refused.stdout)
            accepted = subprocess.run(base[:2] + ['--numbering=v1',
                '--pronunciations=' + json.dumps([dict(choice(DASH, 2, F[8],
                    phones(F[8]), 'declared'), numbering='v1')])] + base[2:] + ['--groups=1.T2,2.T2'],
                                      capture_output=True, text=True)
            self.assertIn('NUMBERING: token 2 -> 3', accepted.stdout)
            records = [json.loads(line.split('lyric result: ', 1)[1])
                       for line in accepted.stdout.splitlines() if 'lyric result: ' in line]
            self.assertEqual(records[-1]['numbered_mandate'],
                             {'groups': '1.T3,2.T3', 'numbering': 'v2'})
            self.assertTrue(records[-1]['numbering_notices'])

    def test_an_unresolved_position_says_what_the_line_holds(self):
        # A position no numbering resolves is refused by what the line holds
        # there and by where the declared word is: the two things a caller can
        # change. "declare numbering" is said only where a numbering decides it
        # (stage 0's agents were told it for a miscounted position, and no
        # numbering moves one). Lines are drawn by seed from the dictionary.
        import random
        lex = copy.copy(self.base.with_reader_scheme('v2'))
        lex._numbering_guard = True
        lex._numbering_notices = []
        pool = sorted(w for w in lex.entries if w.isalpha() and w.islower() and 3 <= len(w) <= 8)

        def refusal(*args):
            with self.assertRaises(ValueError) as refused:
                P.numbered_token(*args)
            said = str(refused.exception)
            self.assertNotIn('declare numbering', said)
            return said

        for seed in range(40):
            rng = random.Random(seed)
            words = rng.sample(pool, rng.randint(3, 9))
            line, count = ' '.join(words), len(words)
            absent = rng.choice([w for w in pool if w not in words])
            p, q = rng.sample(range(1, count + 1), 2)
            past = count + 1 + rng.randrange(5)
            for numbering in (None, 'v1', 'v2'):
                with self.subTest(seed=seed, numbering=numbering):
                    said = refusal(line, p, lex, numbering, words[q - 1])
                    self.assertIn(f'{words[q - 1]!r} declared; token {p} there is {words[p - 1]!r}', said)
                    self.assertIn(f'{words[q - 1]!r} is token {q}', said)
                    said = refusal(line, p, lex, numbering, absent)
                    self.assertIn(f'{absent!r} declared; token {p} there is {words[p - 1]!r}', said)
                    self.assertIn(f'no sung token of this line is {absent!r}', said)
                    for word in (words[0], None):
                        self.assertIn(f'the line has {count} sung tokens',
                                      refusal(line, past, lex, numbering, word))
                    # A resolved position is untouched.
                    self.assertEqual(P.numbered_token(line, p, lex, numbering, words[p - 1]), p)
            # A position the declared numbering holds and the reader cuts
            # another way: the refusal lists the reader's own positions.
            a, b, c = rng.sample(pool, 3)
            with self.subTest(seed=seed, cut='differently'):
                said = refusal(f'{a}--{b} {c}', 1, lex, 'v1', None)
                self.assertIn(f"{a + '--' + b!r} at v1 token 1", said)
                self.assertIn(f'1 {a!r}, 2 {b!r}, 3 {c!r}', said)

    def test_a_place_past_the_end_of_its_line_is_kept_for_the_grade_to_mark(self):
        # THE OWNER'S RULING "MARK THE LINE" (2026-11-23). A group's place past
        # the end of its line under every numbering the call reads is kept as
        # written, for the grade to flag; in a return it is refused, in the
        # flag's own words. A place one of those numberings holds, even as the
        # line's last word, resolves or refuses as before. Lines are drawn by
        # seed from the dictionary.
        import random
        lex = copy.copy(self.base.with_reader_scheme('v2'))
        lex._numbering_guard = True
        lex._numbering_notices = []
        pool = sorted(w for w in lex.entries if w.isalpha() and w.islower() and 3 <= len(w) <= 8)
        counts = {'kept': 0, 'resolved': 0, 'refused': 0}
        for seed in range(40):
            rng = random.Random(f'short place {seed}')
            words = rng.sample(pool, rng.randint(3, 9))
            n = len(words)
            line, other = ' '.join(words), ' '.join(rng.sample(pool, 3))
            past = n + 1 + rng.randrange(5)
            with self.subTest(seed=seed, case='past the end'):
                for numbering in (None, 'v1', 'v2'):
                    kept = P.numbered_groups([[f'1.T{past}', '2.end']], [line, other], lex, numbering)
                    self.assertEqual(kept, [[f'1.T{past}', '2.end']])
                    self.assertEqual(P.short_place(line, past, lex, numbering), (n, 0))
                    with self.assertRaises(ValueError) as refused:
                        P.numbered_groups([[f'1.T{past}', '2']], [line, other], lex, numbering,
                                          returns=True)
                    self.assertEqual(str(refused.exception), P.short_line_sentence(
                        1, n, past, 'A return'))
                    self.assertTrue(str(refused.exception).startswith(
                        f'Line 1 has {n} words. A return names its word {past}. '
                        f'Write line 1 with at least {past} words.'))
                    counts['kept'] += 1
            with self.subTest(seed=seed, case='the last word'):
                self.assertIsNone(P.short_place(line, n, lex))
                self.assertEqual(P.numbered_groups([[f'1.T{n}', '2.end']], [line, other], lex),
                                 [[f'1.T{n}', '2.end']])
                counts['resolved'] += 1
            # Two words joined by two hyphens are one word under v1 and two
            # under v2: a place n + 1 is the last word under v2 and past the
            # end under v1, so it resolves under v2 (R2's condition), and
            # declared under v1 it refuses as before, saying what v1 holds.
            joined = ' '.join([f'{words[0]}--{words[1]}'] + words[2:])
            with self.subTest(seed=seed, case='one numbering holds it'):
                self.assertIsNone(P.short_place(joined, n, lex))
                self.assertEqual(P.numbered_groups([[f'1.T{n}', '2.end']], [joined, other], lex),
                                 [[f'1.T{n}', '2.end']])
                with self.assertRaisesRegex(ValueError, f'the line has {n - 1} sung tokens'):
                    P.numbered_groups([[f'1.T{n}', '2.end']], [joined, other], lex, 'v1')
                self.assertEqual(P.numbered_groups([[f'1.T{n + 1}', '2.end']], [joined, other],
                                                   lex), [[f'1.T{n + 1}', '2.end']])
                self.assertEqual(P.short_place(joined, n + 1, lex), (n, 0))
                counts['refused'] += 1
            # Words in parentheses: left out of the count unless `voices` is
            # set, and the sentence says so.
            aside = ' '.join(words[:-2] + [f'({words[-2]})', f'({words[-1]})'])
            with self.subTest(seed=seed, case='words in parentheses'):
                self.assertEqual(P.short_place(aside, n - 1, lex), (n - 2, 2))
                with self.assertRaises(ValueError) as refused:
                    P.numbered_groups([[f'1.T{n - 1}', '2']], [aside, other], lex, returns=True)
                self.assertIn('(words in parentheses are not counted unless `voices` is set',
                              str(refused.exception))
                voiced = copy.copy(lex)
                voiced.strip_parens = False
                self.assertIsNone(P.short_place(aside, n - 1, voiced))
        self.assertGreater(min(counts.values()), 0, counts)

    def test_the_return_refusal_and_the_line_flag_print_the_same_counts(self):
        # One line, one place past its end: the grade's flag on the line and
        # a return's refusal of the same place say the same two counts, the
        # words the line has and the words it needs, with the parentheses
        # clause in both or in neither. Only who names the word differs.
        # Lines are drawn by seed from the dictionary.
        import random
        from quality import revise as RV, schemes as SC
        lex = self.base
        pool = sorted(w for w in lex.entries if w.isalpha() and w.islower() and 3 <= len(w) <= 8)
        compared = 0
        for seed in range(6):
            rng = random.Random(f'same counts {seed}')
            words = rng.sample(pool, rng.randint(3, 9))
            n = len(words)
            other = ' '.join(rng.sample(pool, 3))
            past = n + 1 + rng.randrange(5)
            plain = ' '.join(words)
            aside = ' '.join(words[:-1] + [f'({words[-1]})'])
            for case, line in (('plain', plain), ('words in parentheses', aside)):
                with self.subTest(seed=seed, case=case):
                    got = RV.Reviser(lex=lex).inspect(
                        [line, other], SC.mandate([[f'1.T{past}', '2']], n_lines=2))
                    flags = [f.message for f in got['per_line'].get(1, ())
                             if f.code == 'SCHEME_VIOLATION' and f.message.startswith('Line 1 has ')]
                    self.assertEqual(len(flags), 1, got['per_line'].get(1))
                    with self.assertRaises(ValueError) as refused:
                        P.numbered_groups([[f'1.T{past}', '2']], [line, other], lex, returns=True)
                    flag, refusal = flags[0].split('. '), str(refused.exception).split('. ')
                    self.assertEqual(len(flag), 3, flags[0])
                    self.assertEqual((flag[0], flag[2]), (refusal[0], refusal[2]))
                    self.assertTrue(flag[1].startswith('Group '), flags[0])
                    self.assertTrue(refusal[1].startswith('A return '), refusal)
                    self.assertEqual('words in parentheses' in flag[0], case != 'plain', flags[0])
                    compared += 1
        self.assertEqual(compared, 12)

    def test_private_numbering_normalization_compares_physical_occurrences(self):
        import json, os, subprocess, tempfile
        with tempfile.TemporaryDirectory() as directory:
            draft = Path(directory) / 'draft.txt'
            second = f'{cap(F[3])} {F[4]}'
            draft.write_text(f'{DASH}\n{second}\n')

            def normalize(row, groups, marker, reader='v2'):
                env = dict(os.environ, LYRIC_CONTROL_TOKEN='numbering-test')
                args = [sys.executable, str(Path(lh.__file__).resolve()),
                        '--reader-scheme=' + reader, '--numbering=' + marker,
                        '--pronunciations=' + json.dumps([row]),
                        'normalize-numbering', str(draft), '--groups=' + groups,
                        '--returns=1.line,2.end']
                result = subprocess.run(args, capture_output=True, text=True, env=env)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                record = json.loads(next(line.split('lyric result: ', 1)[1]
                    for line in result.stdout.splitlines() if 'lyric result: ' in line))
                self.assertEqual(record['transport_token'], 'numbering-test')
                self.assertEqual(record['status'], 'normalized')
                return record['canonical_declarations']

            old = dict(choice(DASH, 2, F[8], phones(F[8]), 'declared'), numbering='v1')
            current = dict(old, token=3, numbering='v2')
            original = normalize(old, '1.T2,2.end', 'v1')
            self.assertEqual(original, normalize(current, '1.T3,2.end', 'v2'))
            self.assertNotEqual(original, normalize(dict(current, token=2), '1.T3,2.end', 'v2'))
            self.assertNotEqual(original, normalize(dict(current, phones=['AA1']), '1.T3,2.end', 'v2'))
            self.assertNotEqual(original, normalize(current, '1.T2,2.end', 'v2'))
            self.assertEqual(original['returns'], '1.line,2.end')
            stable = choice(second, 2, F[4], phones(F[4]), 'declared')
            self.assertEqual(normalize(stable, '1.end,2.end', 'v2'),
                             normalize(dict(stable, numbering='v2'), '1.end,2.end', 'v2'))
            legacy = normalize(old, '1.T2,2.end', 'v1', reader='v1')
            self.assertEqual(legacy['pronunciations'][0]['token'], 2)
            self.assertEqual(legacy['groups'], '1.T2,2.end')
            self.assertEqual(old['token'], 2)  # Input record was never rewritten.
            # An absent declaration and an explicitly empty one compare alike.
            bare = [sys.executable, str(Path(lh.__file__).resolve()),
                    '--reader-scheme=v1', 'normalize-numbering', str(draft)]
            empty_records = []
            for extra in ([], ['--pronunciations=[]']):
                result = subprocess.run(bare[:2] + extra + bare[2:],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                empty_records.append(json.loads(next(line.split('lyric result: ', 1)[1]
                    for line in result.stdout.splitlines() if 'lyric result: ' in line))[
                        'canonical_declarations'])
            self.assertEqual(empty_records[0], empty_records[1])
            self.assertEqual(empty_records[0], {'pronunciations': [], 'groups': '',
                                              'returns': '', 'numbering': 'v1'})

    def test_cli_refuses_unsupported_command_without_crashing(self):
        import subprocess
        result = subprocess.run([sys.executable, str(Path(lh.__file__).resolve()),
            '--pronunciations=[]', 'score', F[0], '--', F[1]], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn('--pronunciations is supported', result.stdout + result.stderr)

    @staticmethod
    def function_blueprint(lines, size=2):
        return {'sections': [dict(name=f'chorus{i//size}', function='chorus',
                    bars=size, start_bar=i+1, meter={'beats': 4, 'unit': 4})
                    for i in range(0, len(lines), size)],
                'lines': [dict(text=t, bar=i+1, beat=1, duration=4)
                          for i, t in enumerate(lines)]}

    def test_function_uses_exact_endpoint_occurrence_not_first_repeated_token(self):
        from quality import grid as G
        # R_NOUN and R_VERB are the rimes of REC's two entries; the bare
        # word reads its first entry, VERB.
        line = f'{cap(F[0])} {REC}, {REC}!'
        lex = self.lex([choice(line, 2, REC, VERB), choice(line, 3, REC, NOUN)])
        key = G.rime_cmudict(lex)
        self.assertEqual(key.end_occurrence(line), (REC, 3, R_NOUN))
        self.assertEqual(key(REC), R_VERB)
        self.assertEqual(G.rime_cmudict(self.base).end_occurrence(line)[2], R_VERB)
        self.assertEqual(key.end_occurrence(f'{cap(F[7])} {REC}, {REC}!')[2], R_VERB)
        self.assertEqual(key.end_occurrence(line)[2], R_NOUN)
        # An earlier occurrence must never lend its choice to the final word.
        earlier = self.lex([choice(line, 2, REC, NOUN)])
        self.assertEqual(G.rime_cmudict(earlier).end_occurrence(line)[2], R_VERB)
        # The legacy function endpoint stays the physical trailing word.
        aside = f'{cap(F[0])} {REC} ({F[1]})'
        declared = self.lex([choice(aside, 2, REC, NOUN)])
        self.assertEqual(G.rime_cmudict(declared).end_occurrence(aside), (F[1], None, key(F[1])))

    def test_function_partition_and_rendered_drift_use_the_same_occurrences(self):
        from quality import grid as G
        # Lines 2 and 4 end on two words on the rime of REC's first entry.
        lines = [f'{cap(F[0])} {REC}', f'{cap(F[1])} {F[2]} {D.chime[0]}',
                 f'{cap(F[7])} {REC}', f'{cap(F[3])} {F[2]} {D.chime[1]}']
        lex = self.lex([choice(lines[0], 2, REC, VERB),
                        choice(lines[2], 2, REC, NOUN)])
        song, _ = G.song_from_blueprint(self.function_blueprint(lines))
        findings, refusals, returns = G.return_findings(song, 'chorus', rhyme_key=G.rime_cmudict(lex))
        self.assertFalse(returns[0][2].rhyme_scheme_preserved)
        drift = next(f for f in findings if f.code == 'RETURN_SCHEME_DRIFT')
        self.assertIn('is AA', drift.evidence)
        self.assertIn('is AB', drift.evidence)
        self.assertFalse([r for r in refusals if r.code == 'END_WORD_UNREADABLE'])

    def test_function_failed_words_survive_aggregation_and_coverage(self):
        from quality import grid as G
        from quality.revise import Reviser
        lines = [HYPH_LINE, OOV_LINE] * 3
        bp = self.function_blueprint(lines)
        song, _ = G.song_from_blueprint(bp)
        report = G.song_function_report(song, rhyme_key=G.rime_cmudict(self.base))
        refusal = next(r for r in report['refusals'] if r.code == 'END_WORD_UNREADABLE')
        self.assertEqual(sorted((f.line, f.token, f.word) for f in refusal.failed_words),
                         [(n, 3, HYPH if n % 2 else OOV) for n in range(1, 7)])
        self.assertIn('2 of 2 return comparison(s)', refusal.evidence)
        coverage = []
        findings = Reviser(lex=self.base)._function_findings(lines, bp, coverage_out=coverage)
        refused = [o for o in coverage if o['status'] == 'refused']
        self.assertEqual(sorted(o['id'] for o in refused), sorted(['function:draft'] +
                         [f'function:END_WORD_UNREADABLE:L{n}' for n in range(1, 7)]))
        note = next(f for f in findings if f.code == 'END_WORD_UNREADABLE')
        self.assertEqual(note.locations, list(range(1, 7)))
        for n in range(1, 7):
            self.assertIn(f'L{n} token 3', note.evidence)
        cov = {'refused_obligations': [o['id'] for o in refused], 'obligations': coverage}
        self.assertEqual(P.refused_lines(cov), (set(range(1, 7)), True))
        more = lines + [f'{cap(F[4])} {REC}']
        self.assertEqual(P.reading_options(self.base, more, cov)['scope'], 'refused_lines')
        self.assertNotIn(REC, [o['word'] for o in P.reading_options(self.base, more, cov)['items']])
        cov['refused_obligations'].append('function:UNKNOWN:0')
        self.assertFalse(P.refused_lines(cov)[1])

    def test_two_checks_refusing_one_end_word_give_one_coverage_row(self):
        from quality.revise import Reviser
        lines = [HYPH_LINE, f'{cap(F[2])} {F[3]} {F[4]} {F[5]}'] * 3
        names = [('chorus0', 'chorus'), ('chorus1', 'chorus'), ('outro0', 'outro')]
        bp = {'sections': [dict(name=n, function=f, bars=2, start_bar=2 * i + 1,
                                meter={'beats': 4, 'unit': 4})
                           for i, (n, f) in enumerate(names)],
              'lines': [dict(text=t, bar=i + 1, beat=1, duration=4) for i, t in enumerate(lines)]}
        coverage = []
        findings = Reviser(lex=self.base)._function_findings(lines, bp, coverage_out=coverage)
        # The chorus return and the outro's reprise each refuse L1's end word ...
        notes = [f.locations for f in findings if f.code == 'END_WORD_UNREADABLE']
        self.assertEqual(sorted(notes), [[1, 3], [1, 5]])
        # ... and the coverage still holds one row per id.
        ids = [o['id'] for o in coverage]
        self.assertEqual(len(ids), len(set(ids)), ids)
        self.assertEqual(ids.count('function:END_WORD_UNREADABLE:L1'), 1)

    def test_an_outro_reprising_both_intro_and_chorus_gives_one_coverage_row(self):
        # P9's second trigger (Jony 6347183132 section 18; Don 6347371223):
        # outro->intro and outro->chorus are separate reprise checks, so both
        # refuse the outro's end word; no repeated chorus is needed.
        from quality.revise import Reviser
        lines = [f'{cap(F[2])} {F[3]} {F[4]} {F[5]}', HYPH_LINE] * 3
        names = [('intro0', 'intro'), ('chorus0', 'chorus'), ('outro0', 'outro')]
        bp = {'sections': [dict(name=n, function=f, bars=2, start_bar=2 * i + 1,
                                meter={'beats': 4, 'unit': 4})
                           for i, (n, f) in enumerate(names)],
              'lines': [dict(text=t, bar=i + 1, beat=1, duration=4) for i, t in enumerate(lines)]}
        coverage = []
        findings = Reviser(lex=self.base)._function_findings(lines, bp, coverage_out=coverage)
        notes = [f.locations for f in findings if f.code == 'END_WORD_UNREADABLE']
        self.assertEqual(sorted(notes), [[2, 6], [4, 6]])
        ids = [o['id'] for o in coverage]
        self.assertEqual(len(ids), len(set(ids)), ids)
        self.assertEqual(ids.count('function:END_WORD_UNREADABLE:L6'), 1)

    def test_coverage_merges_identical_rows_only_and_keeps_differing_evidence(self):
        # The merge is keyed on the WHOLE row, not the id (P9, 3PO 6345764378):
        # two located refusals with one code on one line but different
        # evidence keep both rows, so differing evidence is never dropped to
        # make an id unique. Planted through the report, since at this
        # baseline the producer reports one end-word occurrence per line.
        from unittest import mock
        from quality import grid as G
        from quality.revise import Reviser
        lines = [HYPH_LINE, f'{cap(F[2])} {F[3]} {F[4]} {F[5]}'] * 3
        names = [('chorus0', 'chorus'), ('chorus1', 'chorus'), ('outro0', 'outro')]
        bp = {'sections': [dict(name=n, function=f, bars=2, start_bar=2 * i + 1,
                                meter={'beats': 4, 'unit': 4})
                           for i, (n, f) in enumerate(names)],
              'lines': [dict(text=t, bar=i + 1, beat=1, duration=4) for i, t in enumerate(lines)]}
        same = G.EndWordFailure('chorus0', 1, lines[0], 3, HYPH, line=1)
        other = G.EndWordFailure('chorus0', 1, lines[0], 2, F[1], line=1)
        planted = [G.Refusal('END_WORD_UNREADABLE', 'first check', failed_words=(same,)),
                   G.Refusal('END_WORD_UNREADABLE', 'second check', failed_words=(same,)),
                   G.Refusal('END_WORD_UNREADABLE', 'third check', failed_words=(other,))]
        real = G.song_function_report

        def report(*a, **k):
            return {**real(*a, **k), 'refusals': planted}
        coverage = []
        with mock.patch.object(G, 'song_function_report', report):
            Reviser(lex=self.base)._function_findings(lines, bp, coverage_out=coverage)
        rows = [o for o in coverage if o['id'] == 'function:END_WORD_UNREADABLE:L1']
        # the identical pair merges to one row; the differing one survives
        self.assertEqual(sorted((o['token'], o['word']) for o in rows),
                         [(2, F[1]), (3, HYPH)])

    def test_function_oov_declaration_clears_only_its_exact_occurrence(self):
        from quality import grid as G
        from quality.revise import Reviser
        lines = [HYPH_LINE, OOV_LINE] * 2
        rows = [choice(lines[0], 3, HYPH, ['S', 'IH1', 'K', 'S'], 'declared')]
        lex = self.lex(rows)
        bp = self.function_blueprint(lines)
        coverage = []
        findings = Reviser(lex=lex)._function_findings(lines, bp, coverage_out=coverage)
        refusal = next(f for f in findings if f.code == 'END_WORD_UNREADABLE')
        self.assertEqual(refusal.locations, [2, 4])
        self.assertNotIn(HYPH, refusal.evidence)
        self.assertIsNone(G.rime_cmudict(lex)(HYPH))
        self.assertIsNone(G.rime_cmudict(lex).end_occurrence(f'{cap(F[7])} {F[1]} {HYPH}')[2])
        rows.append(choice(lines[1], 3, OOV, ['S', 'T', 'R', 'IY1', 'T', 'L', 'AY2', 'T', 'S'], 'declared'))
        coverage = []
        findings = Reviser(lex=self.lex(rows))._function_findings(lines, bp, coverage_out=coverage)
        self.assertFalse([f for f in findings if f.code == 'END_WORD_UNREADABLE'])
        self.assertEqual(next(o['status'] for o in coverage if o['id'] == 'function:draft'), 'answered')
        self.assertNotIn(OOV, self.base.entries)

    def test_generic_function_callback_and_unplaced_failure_stay_honest(self):
        from quality import grid as G
        result = G.compare_returns([F[0], U[0]], [F[1], U[1]], rhyme_key=lambda w: None if w in (U[0], U[1]) else 'AT')
        ref = next(r for r in result.refusals if r.code == 'END_WORD_UNREADABLE')
        self.assertEqual([(f.side, f.section_line, f.word, f.line) for f in ref.failed_words],
                         [('first', 2, U[0], None), ('again', 2, U[1], None)])
        self.assertIn(f"first line 2 endpoint (no sung-token position) {U[0]!r}", ref.evidence)
        self.assertIsNone(result.rhyme_scheme_preserved)

    def test_function_bridge_and_reprise_share_occurrence_routing(self):
        from quality import grid as G
        lines = [f'{cap(F[0])} {REC}', f'{cap(F[1])} {F[2]} {D.chime[0]}',
                 f'{cap(F[7])} {REC}', f'{cap(F[3])} {F[2]} {D.chime[1]}']
        lex = self.lex([choice(lines[0], 2, REC, NOUN)])
        bp = self.function_blueprint(lines)
        bp['sections'][0]['function'] = 'intro'
        bp['sections'][1]['function'] = 'outro'
        song, _ = G.song_from_blueprint(bp)
        self.assertEqual(G._channel_values(song, song.sections[:1], G.rime_cmudict(lex))['rhyme_inventory'],
                         {R_NOUN, R_VERB})
        _, _, returns = G.reprise_findings(song, rhyme_key=G.rime_cmudict(lex))
        self.assertFalse(returns[0][2].rhyme_scheme_preserved)
        song.lines[0].text = OOV_LINE
        _, refs, _ = G.reprise_findings(song, rhyme_key=G.rime_cmudict(lex))
        refusal = next(r for r in refs if r.code == 'END_WORD_UNREADABLE')
        self.assertEqual([(f.line, f.token, f.word) for f in refusal.failed_words], [(1,3,OOV)])

    def test_function_blank_filter_preserves_original_draft_line(self):
        from quality import grid as G
        from quality.revise import Reviser
        lines = ['', OOV_LINE, '', OOV_LINE]
        coverage = []
        findings = Reviser(lex=self.base)._function_findings(lines, self.function_blueprint(lines), coverage_out=coverage)
        note = next(f for f in findings if f.code == 'END_WORD_UNREADABLE')
        self.assertEqual(note.locations, [2,4])
        self.assertEqual([o['line'] for o in coverage if o.get('word') == OOV], [2,4])
        # Expanded pointers do not pretend the expanded lines occupy the
        # abbreviated section's printed coordinates.
        short = f'{cap(F[4])} {F[5]}'
        song, _ = G.song_from_blueprint(self.function_blueprint([OOV_LINE, short] * 2))
        result = G.compare_returns([OOV_LINE], [OOV_LINE], rhyme_key=G.rime_cmudict(self.base))
        result.stub_resolutions = (('again', 1, 1, (OOV_LINE,)),)
        located = G._locate_failure(song, *song.sections, result, result.refusals[0])
        self.assertTrue(all(f.line is None for f in located.failed_words))

    def test_function_edge_apostrophe_homographs_honor_exact_declarations(self):
        from quality import grid as G
        first = cap(F[0])
        for text in [f"{first} '{REC}'", f"{first} {REC}'", f"{first} '{REC}",
                     f"{first} ‘{REC}’"]:
            with self.subTest(text=text):
                word = lh.line_tokens(text)[1]
                lex = self.lex([choice(text, 2, word, NOUN, 'declared')])
                self.assertEqual(lex.for_line(text).for_token(1).transcribe_word(word), (NOUN, False))
                self.assertEqual(G.rime_cmudict(lex).end_occurrence(text), (word, 2, R_NOUN))
                # Neither bare-word lookup nor changed text borrows the declaration.
                self.assertEqual(G.rime_cmudict(lex)(word), G.rime_cmudict(self.base)(word))
                changed = text.replace(first, cap(F[7]), 1)
                self.assertEqual(G.rime_cmudict(lex).end_occurrence(changed),
                                 G.rime_cmudict(self.base).end_occurrence(changed))
        text = f"{first} '{REC}' '{REC}'"
        lex = self.lex([choice(text, 2, f"'{REC}'", VERB, 'declared'),
                        choice(text, 3, f"'{REC}'", NOUN, 'declared')])
        self.assertEqual(G.rime_cmudict(lex).end_occurrence(text), (f"'{REC}'", 3, R_NOUN))

    def test_function_edge_apostrophe_oov_declarations_clear_only_exact_failures(self):
        from quality import grid as G
        from quality.revise import Reviser
        first, u = cap(F[0]), U[0]
        for text in [f"{first} {u}'", f"{first} '{u}", f"{first} '{u}'",
                     f"{first} {u}’"]:
            with self.subTest(text=text):
                word = lh.line_tokens(text)[1]
                lex = self.lex([choice(text, 2, word, ['Z', 'IH1', 'K', 'S'], 'declared')])
                key = G.rime_cmudict(lex)
                self.assertEqual(key.end_occurrence(text), (word, 2, 'IH K S'))
                self.assertIsNone(key(word))
                changed = text.replace(first, cap(F[7]), 1)
                self.assertIsNone(key.end_occurrence(changed)[2])
                readable = f'{cap(F[1])} {F[2]} {F[3]}'
                lines = [text, readable, text, readable]
                coverage = []
                findings = Reviser(lex=lex)._function_findings(lines, self.function_blueprint(lines), coverage_out=coverage)
                self.assertFalse([f for f in findings if f.code == 'END_WORD_UNREADABLE'])
                self.assertEqual(next(o['status'] for o in coverage if o['id'] == 'function:draft'), 'answered')
                lines[2] = changed
                findings = Reviser(lex=lex)._function_findings(lines, self.function_blueprint(lines))
                failure = next(f for f in findings if f.code == 'END_WORD_UNREADABLE')
                self.assertEqual(failure.locations, [3])
                self.assertIn(repr(word), failure.evidence)

    def test_function_mixed_expanded_failures_keep_known_draft_locations(self):
        from quality import grid as G
        from quality.revise import Reviser
        short = f'{cap(F[4])} {F[5]}'
        lines = [OOV_LINE, short, OOV_LINE, short, OOV_LINE + ', &c.']
        bp = self.function_blueprint(lines)
        bp['sections'][-1]['bars'] = 1
        song, _ = G.song_from_blueprint(bp)
        _, refusals, returns = G.return_findings(song, 'chorus', rhyme_key=G.rime_cmudict(self.base))
        ref = next(r for r in refusals if r.code == 'END_WORD_UNREADABLE')
        self.assertTrue(returns[-1][2].stub_resolutions, 'exercise the real pointer resolver')
        self.assertEqual([(f.line, f.side, f.section_line, f.token, f.word) for f in ref.failed_words],
                         [(1, 'first', 1, 3, OOV), (3, 'again', 1, 3, OOV),
                          (None, 'first', 1, 3, OOV), (None, 'again', 1, 3, OOV)])
        coverage = []
        findings = Reviser(lex=self.base)._function_findings(lines, bp, coverage_out=coverage)
        failures = [o for o in coverage if o.get('code') == 'END_WORD_UNREADABLE']
        located = [o for o in failures if 'line' in o]
        self.assertEqual([(o['id'], o['line'], o['token'], o['word']) for o in located],
                         [('function:END_WORD_UNREADABLE:L1', 1, 3, OOV),
                          ('function:END_WORD_UNREADABLE:L3', 3, 3, OOV)])
        unlocated = [o for o in failures if 'line' not in o]
        self.assertEqual(len(unlocated), 1)
        self.assertEqual(unlocated[0]['location_scope'], 'section_local')
        self.assertEqual(unlocated[0]['failed_words'], [
            dict(side=side, section_line=1, token=3, word=OOV, text=lines[0])
            for side in ['first', 'again']])
        cov = {'obligations':coverage,
               'refused_obligations':[o['id'] for o in coverage if o['status'] == 'refused']}
        self.assertEqual(P.refused_lines(cov), ({1, 3}, False))
        note = next(f for f in findings if f.code == 'END_WORD_UNREADABLE')
        self.assertEqual(note.locations, [1, 3])

    def test_a_numbered_function_row_says_which_finding_is_its_own(self):
        # Bug hunt 2026-11-20, finding 30, from R2's review of the fix. A
        # refusal whose failed words all have a draft line writes `:L<n>`
        # rows only, so a later refusal of the same code is the code's second
        # finding and its first numbered row. The row has to say so itself.
        from quality.fixtures import seeded_lines
        from quality.revise import Reviser
        lines, bp, unread = seeded_lines.pointed_return_song(self.base)
        coverage = []
        findings = Reviser(lex=self.base)._function_findings(lines, bp, coverage_out=coverage)
        own = [f for f in findings if f.code == 'END_WORD_UNREADABLE']
        rows = [o for o in coverage if o.get('code') == 'END_WORD_UNREADABLE']
        numbered = [o for o in rows if 'line' not in o]
        self.assertEqual([f.locations for f in own], [[1, 5], []],
                         'PREMISE: the written-out return is all on draft lines, '
                         'the pointing one is not')
        self.assertEqual(len(numbered), 1, 'PREMISE: one numbered row, two findings')
        row = numbered[0]
        self.assertEqual({f['word'] for f in row['failed_words']}, {unread[1]})
        self.assertEqual(row['finding_index'], 1)
        mine = own[row['finding_index']]
        self.assertIn(repr(unread[1]), mine.evidence)
        self.assertNotIn(repr(unread[0]), mine.evidence)
        # Each numbered row of every code names a finding of that code.
        by_code = {}
        for f in findings:
            by_code.setdefault(f.code, []).append(f)
        for o in coverage:
            if 'finding_index' in o:
                self.assertLess(o['finding_index'], len(by_code[o['code']]), o['id'])

    def test_function_preserves_legacy_endpoints_without_declarations(self):
        # Reader scheme v1 (legacy replay): `1966` and a word with a digit
        # after it have no sung-token position, because the v1 cut drops
        # digits. The lines are `ENDPOINTS`, above. The v2 table
        # is `test_function_reads_numeral_endpoints_as_tokens_under_v2`.
        from quality import grid as G
        key = G.rime_cmudict(self.base_v1)
        for line, word, token, _, _ in ENDPOINTS:
            with self.subTest(line=line):
                self.assertEqual(key.end_occurrence(line), (word, token, key(word)))
        # Two lines closing on bracketed words: (F[3]) then (OFF) the first
        # time, (OFF) and (OFF) again. F[3] and OFF are on different rimes.
        one, two = f'{_A} {F[1]} {F[2]}', f'{_A} {F[4]} {F[5]}'
        result = G.compare_returns(
            [f'{one} ({F[3]})', f'{two} ({D.off})'],
            [f'{one} ({D.off})', f'{two} ({D.off})'], rhyme_key=key)
        self.assertFalse(result.rhyme_scheme_preserved)
        for word in ['我', '1966']:
            line = f'{_A} {F[1]} ' + word
            result = G.compare_returns([line], [line], rhyme_key=key)
            self.assertIsNone(result.rhyme_scheme_preserved)
            failure = result.refusals[0].failed_words[0]
            self.assertEqual((failure.word, failure.token), (word, None))
            self.assertIn('no sung-token position', failure.describe())

    def test_function_reads_numeral_endpoints_as_tokens_under_v2(self):
        # Reader scheme v2 (M1): a digit-bearing run is ONE sung token, so
        # `1966` and a word with a digit after it take a position -- unread
        # (key None) until a reading is declared for it. A spaced enclitic is
        # part of its word in the reader's runs too, so a word and a spaced
        # `'s` end on one token, the word with its `'s` (the grid's own split
        # read `'s`). Every other endpoint is unchanged.
        from quality import grid as G
        key = G.rime_cmudict(self.base)
        for line, _, _, word, token in ENDPOINTS:
            with self.subTest(line=line):
                self.assertEqual(key.end_occurrence(line), (word, token, key(word)))
        self.assertIsNone(key('1966'))
        line = f'{_A} {F[1]} 1966'
        result = G.compare_returns([line], [line], rhyme_key=key)
        self.assertIsNone(result.rhyme_scheme_preserved)
        failure = result.refusals[0].failed_words[0]
        self.assertEqual((failure.word, failure.token), ('1966', 3))
        # A declared reading on the numeral token binds it and reads it.
        said = ['N', 'AY1', 'N', 'T', 'IY0', 'N']
        lex = self.lex([choice(line, 3, '1966', said, 'declared')])
        self.assertEqual(G.rime_cmudict(lex).end_occurrence(line), ('1966', 3, _rime(said)))

    def test_function_only_binds_the_complete_physical_endpoint(self):
        from quality import grid as G
        for base in (self.base_v1, self.base):
            for line in [f'{_A} ({F[1]}) {REC}', f"{_A} 's {REC}"]:
                lex = self.lex([choice(line, 2, REC, NOUN)], base)
                self.assertEqual(G.rime_cmudict(lex).end_occurrence(line), (REC, 2, R_NOUN))
            # REC with a digit after it declares REC at token 2 only under
            # v1, which split it; under v2 token 2 is the whole run (below).
            for line in ([f'{_A} {REC} ({REC})', f'{_A} {REC}2', f'{_A} {REC}我']
                         if base is self.base_v1 else [f'{_A} {REC} ({REC})', f'{_A} {REC}我']):
                lex = self.lex([choice(line, 2, REC, NOUN)], base)
                got = G.rime_cmudict(lex).end_occurrence(line)
                self.assertIsNone(got[1])
                self.assertEqual(got[2], G.rime_cmudict(base)(G._end_word(line)))
            # Voices includes parentheses in its declaration stream, but still
            # cannot bind a component of a joined enclitic as a whole token.
            lex = copy.copy(base)
            lex.strip_parens = False
            line = f'{_A} {REC} ({REC})'
            lex.pronunciations = P.validate_choices([choice(line, 3, REC, NOUN)], lex)
            self.assertEqual(G.rime_cmudict(lex).end_occurrence(line), (REC, 3, R_NOUN))
            # A joined enclitic: v1's grid split the physical `'s` off and could
            # not bind; v2's end word is the reader's run, the word with its
            # `'s`. The declared reading is the word's own entry and an S.
            line = f"{_A} 's"
            said = phones(F[0]) + ['S']
            lex = self.lex([choice(line, 1, f"{_A}'s", said, 'declared')], base)
            self.assertEqual(G.rime_cmudict(lex).end_occurrence(line),
                             ("'s", None, G.rime_cmudict(base)("'s")) if base is self.base_v1
                             else (f"{F[0]}'s", 1, _rime(said)))
        with self.assertRaisesRegex(ValueError, f"token 2 there is '{REC}2'"):
            self.lex([choice(f'{_A} {REC}2', 2, REC, NOUN)])
        lex = self.lex([choice(f'{_A} {REC}2', 2, f'{REC}2', NOUN, 'declared')])
        self.assertEqual(G.rime_cmudict(lex).end_occurrence(f'{_A} {REC}2'),
                         (f'{REC}2', 2, R_NOUN))

    def test_function_reads_the_nfc_line_for_declaration_positions_under_v2(self):
        # Reader scheme v2 reverses MISSING.md's 2026-10 record that
        # declaration positions use the un-NFC'd line: NFC happens at reader
        # entry, so a word whose accent is written as a combining mark is the
        # one token it is with the accent composed, and a declaration counts
        # it once. The line's identity stays its raw text.
        from quality import grid as G
        import unicodedata
        # ACC is a drawn word with one accented letter; ACC_SPLIT writes the
        # accent as a combining mark.
        line = f'{_A} {ACC_SPLIT} {REC}'
        composed = unicodedata.normalize('NFC', line)
        self.assertEqual(lh.line_tokens(line), [_A, ACC, REC])
        self.assertEqual(lh.line_tokens(composed), [_A, ACC, REC])
        lex = self.lex([choice(line, 3, REC, NOUN)])
        self.assertEqual(lex.for_line(line).for_token(2).transcribe_word(REC), (NOUN, False))
        key = G.rime_cmudict(lex)
        self.assertEqual(key.end_occurrence(line), (REC, 3, R_NOUN))
        self.assertEqual(key.end_occurrence(composed), (REC, 3, key(REC)))
        with self.assertRaises(ValueError):
            self.lex([choice(line, 4, REC, NOUN)])
        decomposed_end = f'{cap(F[1])} {ACC_SPLIT}'
        self.assertEqual(lh.line_tokens(decomposed_end), [cap(F[1]), ACC])
        self.assertEqual(key.end_occurrence(decomposed_end), (ACC, 2, key(ACC)))

    def test_function_uses_original_unicode_line_for_declaration_positions(self):
        # Reader scheme v1 (legacy replay): positions on the un-NFC'd line.
        from quality import grid as G
        import unicodedata
        # Under v1 the combining mark cuts ACC_SPLIT into ACC_PIECES.
        line = f'{_A} {ACC_SPLIT} {REC}'
        composed = unicodedata.normalize('NFC', line)
        self.assertEqual(lh.line_tokens(line, scheme='v1'), [_A, *ACC_PIECES, REC])
        self.assertEqual(lh.line_tokens(composed, scheme='v1'), [_A, ACC, REC])
        lex = self.lex([choice(line, 4, REC, NOUN)], self.base_v1)
        self.assertEqual(lex.for_line(line).for_token(3).transcribe_word(REC), (NOUN, False))
        key = G.rime_cmudict(lex)
        self.assertEqual(key.end_occurrence(line), (REC, 4, R_NOUN))
        self.assertEqual(key.end_occurrence(composed), (REC, 3, key(REC)))
        self.assertEqual(G.rime_cmudict(self.base_v1).end_occurrence(line), (REC, 4, key(REC)))
        repeated = f'{line} {REC}'
        earlier = self.lex([choice(repeated, 4, REC, NOUN)], self.base_v1)
        self.assertEqual(G.rime_cmudict(earlier).end_occurrence(repeated),
                         (REC, 5, key(REC)))
        final = self.lex([choice(repeated, 4, REC, VERB), choice(repeated, 5, REC, NOUN)],
                         self.base_v1)
        self.assertEqual(G.rime_cmudict(final).end_occurrence(repeated),
                         (REC, 5, R_NOUN))
        decomposed_end = f'{cap(F[1])} {ACC_SPLIT}'
        self.assertEqual(lh.line_tokens(decomposed_end, scheme='v1'), [cap(F[1]), *ACC_PIECES])
        self.assertEqual(key.end_occurrence(decomposed_end), (ACC, None, key(ACC)))
        # Diagnostic coordinates use that same exact-line token stream.
        unknown = f'{_A} {ACC_SPLIT} {OOV}'
        result = G.compare_returns([unknown], [unknown], rhyme_key=key)
        self.assertEqual([(f.word, f.token) for f in result.refusals[0].failed_words],
                         [(OOV, 4), (OOV, 4)])

    def _verify_function_change(self, before, after, repair=False, other_code=False):
        # Real function reports/coverage, controlled unrelated quality findings:
        # the verifier must neither invent a regression nor count metadata as a fix.
        from unittest.mock import patch
        from quality.revise import Reviser, Finding
        rev = Reviser(lex=self.base).for_revision(before)
        def snapshot(lines, *args, **kwargs):
            obligations = []
            whole = rev._function_findings(lines, self.function_blueprint(lines, size=1), coverage_out=obligations)
            whole = [f for f in whole if f.code == 'END_WORD_UNREADABLE']
            if other_code:
                for finding in whole:
                    finding.code = 'OTHER_WHOLE_NOTE'
            per_line = {1: [Finding('TEST_DEFECT', 'flag', 'fixture defect', '', [1])]} if repair and lines == before else {}
            return dict(whole=whole, per_line=per_line,
                        grade=dict(pairs_mandated=1, pairs_judged=1, pairs_refused=0),
                        coverage=dict(refused_obligations=[o['id'] for o in obligations if o['status'] == 'refused']))
        with patch.object(rev, 'inspect', side_effect=snapshot), patch.object(rev, 'brief', return_value=[]):
            return rev.verify(before, after, 'AA')

    def test_function_diagnostic_token_shift_does_not_refuse_a_judged_check(self):
        before = [OOV_LINE, OOV_LINE]
        after = [f'{cap(F[2])} {F[4]} {F[3]} {OOV}', before[1]]
        result = self._verify_function_change(before, after, repair=True)
        self.assertTrue(result['accepted'], result['reasons'])
        self.assertEqual(result['layer_coverage_regressions'], [])
        self.assertNotIn((0, 'END_WORD_UNREADABLE'), result['fixed'])

    def test_function_new_unreadable_line_remains_a_coverage_regression(self):
        result = self._verify_function_change(
            [f'{cap(F[2])} {F[3]} {F[5]}', OOV_LINE],
            [OOV_LINE, OOV_LINE], repair=True)
        self.assertFalse(result['accepted'])
        self.assertEqual(result['layer_coverage_regressions'], ['function:END_WORD_UNREADABLE:L1'])

    def test_function_remaining_refusal_is_not_fixed_by_diagnostic_location_change(self):
        result = self._verify_function_change(
            [OOV_LINE, OOV_LINE],
            [f'{cap(F[2])} {F[3]} {F[5]}', OOV_LINE])
        self.assertFalse(result['accepted'])
        self.assertIn('nothing was fixed', result['reasons'])
        self.assertEqual(result['fixed'], [])
        self.assertEqual(result['new'], [])

    def test_function_diagnostic_identity_does_not_change_other_whole_findings(self):
        result = self._verify_function_change(
            [OOV_LINE, OOV_LINE],
            [f'{cap(F[2])} {F[3]} {F[5]}', OOV_LINE], other_code=True)
        self.assertTrue(result['accepted'], result['reasons'])
        self.assertIn((1, 'OTHER_WHOLE_NOTE'), result['fixed'])
        self.assertIn((2, 'OTHER_WHOLE_NOTE'), result['new'])

    def test_function_diagnostic_locations_do_not_create_rewrite_targets(self):
        from types import SimpleNamespace
        from quality.revise import Reviser
        from quality.loop import _open_lines, REPAIRABLE_UNJUDGED
        lines = [OOV_LINE] * 2
        findings = Reviser(lex=self.base)._function_findings(lines, self.function_blueprint(lines, size=1))
        note = next(f for f in findings if f.code == 'END_WORD_UNREADABLE')
        self.assertEqual(note.locations, [1, 2])
        self.assertNotIn(note.code, REPAIRABLE_UNJUDGED)
        # Even if joined to a line, diagnostic locations alone cannot ask
        # for a rewrite under the existing empty-by-default pursue policy.
        self.assertEqual(_open_lines([SimpleNamespace(line_no=1, findings=[note])]), [])

if __name__ == '__main__': unittest.main()
