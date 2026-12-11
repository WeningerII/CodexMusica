"""Production regressions: exact obligations, artifact identity and legal edits.

Offline only: real graders and a deterministic writer at the existing proposer seam.
"""
import json
import copy
import functools
import string
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from quality.revise import Reviser, ReviseDeclaration
from quality.schemes import mandate
from quality.loop import revise_loop, _try_tier2, _anchor_obligations
from quality.propose import parse_group, parse_batch, render_line, render_group
from quality.recover import recover
from quality import corpus_lines as CL
# The draws below use the journal test's own screen and helpers
# (`quality/test_production_journal.py`): `_first_under` passes over, and
# prints, a drawn draft whose function-word share is at or over its bound,
# and never asks the verifier while choosing.
from quality import test_production_journal as journal

# NO LINE OF A SONG IS TYPED HERE (the owner's rule, 1 Dec 2026). The drafts
# are drawn by seed from the song collection (`quality/corpus_lines.py`); a
# failure names the seed (`SAID`). Constructed lines are built from drawn
# words: a drawn word repeated, a numeral put into a drawn line, a drawn
# line's end word replaced by a made-up one.
SAID = journal.SAID
TRIES = journal.TRIES
_PLAIN = CL.filter_from(plain=True)


def _plain_two_words(line):
    return journal._two_words(line) and _PLAIN(line)


@functools.lru_cache(maxsize=1)
def _lexicon():
    import lyric_harness as LH
    return LH, LH.Lexicon()


@functools.lru_cache(maxsize=None)
def _one_reading(word):
    """True for a word the lexicon reads one way at a line's end and never
    sings weak. A relation that needs the stress of its end words (a named
    rhyme type) is refused, not failed, on a word read two ways, and these
    tests need an answer. This is the lexicon's own entry, read before any
    grade runs (as `quality/test_rhyme_organization.py` reads it)."""
    LH, lex = _lexicon()
    return (len(LH.end_word_readings(lex, word)) == 1
            and not LH.weak_token(lex, word, phrase_final=True))


def _marked_end(line):
    """True when the line's last word ends in an apostrophe. The lexicon
    reads such a word through its own reduction (a dropped final g), not as
    the bare word `CL.words_of` gives, so the bare word's entry does not
    say how the line ends."""
    return line.rstrip(string.punctuation.replace("'", '') + ' ').endswith("'")


def _settled(line):
    """A plain line of two or more words whose end word reads one way, as
    written: no apostrophe closes it."""
    return (_plain_two_words(line) and not _marked_end(line)
            and _one_reading(CL.words_of(line)[-1]))


def _end(line):
    """The line's last word as written, without the punctuation after it. A
    line built here carries none of the drawn line's commas: a short line
    with no verb and a comma is what the stacked-line note counts
    (`quality/sentencehood.py`), and the typed lines had none."""
    return line.rsplit(None, 1)[1].rstrip(string.punctuation)


def _numeral(line):
    """`line` with a numeral after its first word."""
    head, rest = line.split(None, 1)
    return f'{head} 123 {rest}'


def _first_kept(tag, candidates, keep, why, drafts_of):
    """-> the first candidate `keep` holds for whose drafts are under the
    journal test's function-word bound. Each candidate passed over before it
    is printed with the reason; the verifier is not asked. With no
    `drafts_of`, `keep` alone decides."""
    for n, candidate in enumerate(candidates):
        if not keep(candidate):
            print(f'{tag}: passed over drawn candidate {n}: {why} ({SAID})',
                  file=sys.stderr)
            continue
        if drafts_of is None:
            return candidate
        share = round(max(journal._share(draft) for draft in drafts_of(candidate)), 3)
        if share < journal.SHARE_BOUND:
            return candidate
        print(f'{tag}: passed over drawn candidate {n}: function-word share '
              f'{share}, bound {journal.SHARE_BOUND} ({SAID})', file=sys.stderr)
    raise AssertionError(
        f'{tag}: none of the {len(candidates)} drawn candidates is kept '
        f'({why}) with a function-word share under {journal.SHARE_BOUND} ({SAID})')


def _alone(lines):
    """-> each line as a draft of its own. Lines each under the bound make a
    draft under it however they are put together."""
    return [[line] for line in lines]


def _opens_apart(pair):
    """Two lines that open on different words."""
    return len({CL.words_of(line)[0] for line in pair}) == 2


# The two-line draft most tests here revise: a drawn pair of lines whose end
# words share a vowel and do not rhyme, so it stands under `class:ASSONANCE`
# and carries no finding a rhyme would (a pair on the most expected rhyme
# partner is flagged as one). Its lines open on different words: the
# projection test below reads the pair as a broken anaphora, and mends it by
# opening line 1 on line 2's first word. Line 1 does not end on a function
# word: the built lines below (`_long`, `_low`, `_numbered`) each end on that
# word, and `_numbered` is that word and one other beside a numeral, so a
# function word there puts it at the journal test's bound whatever word fills
# it, and no fill word could be kept (LYRIC_DRAW_SEED=100 drew such a pair
# and the file did not import).
CLEAN = list(_first_kept(
    'revision/pair',
    CL.draw_pairs(4 * TRIES, 'revision/pair', relation='assonance',
                  where=_settled),
    lambda pair: (CL.end_key(pair[0], 'rhyme') != CL.end_key(pair[1], 'rhyme')
                  and _opens_apart(pair)
                  and journal._share([_end(pair[0])]) < journal.SHARE_BOUND),
    'the end words rhyme, both lines open on one word, or line 1 ends on a '
    'function word', _alone))
def _long(fill):
    """`fill` repeated and CLEAN[0]'s end word: a line half again as long as
    the pair's second line, in words as `quality/floor.py` counts a line's
    length (the typed pair was nine words against six). The two never make a
    draft of equal-length lines, which carries a note of its own that a
    shorter line would clear."""
    return ' '.join([fill] * (-(-3 * len(CLEAN[1].split()) // 2) - 1)
                    + [_end(CLEAN[0])])


def _low(fill):
    """A line of low variety: `fill` six times and CLEAN[0]'s end word."""
    return f"{' '.join([fill] * 6)} {_end(CLEAN[0])}"


def _numbered(fill):
    """A short line with a numeral in it."""
    return f'{fill} 123 {_end(CLEAN[0])}'


# A drawn word, repeated to make the long line and the line of low variety.
# It is screened as the lines are: a word that fills them with function
# words (a pronoun, say) is passed over.
FILL = journal._first_under(
    'revision/fill',
    [word['word'] for word in CL.draw_words(TRIES, 'revision/fill')],
    lambda fill: _alone([_long(fill), _low(fill), _numbered(fill)]))
LONG = _long(FILL)
# A line with a real, repairable defect on it: its end word is one no
# dictionary reads, so its mandated pair is unjudged and the line is briefed;
# CLEAN[0] repairs it. LONG played this part until the prominence band it
# overflowed was deleted (owner ruling 2026-10-01).
UNREAD = CL.nonword('revision/unread')
FLAGGED = f'{journal._stem(CLEAN[0])} {UNREAD}'


def _apart(line):
    """True when `line`'s end word shares neither its end vowel nor a final
    consonant with CLEAN[0]'s, read off the dictionary alone: a line that
    stands in no end relation with CLEAN[0]."""
    if not _settled(line):
        return False
    mine, theirs = CL.words_of(line)[-1], CL.words_of(CLEAN[0])[-1]
    vowel, coda = journal._vowel(mine), CL.final_coda(mine)
    return bool(vowel is not None and coda
                and vowel != journal._vowel(theirs)
                and not set(coda) & set(CL.final_coda(theirs) or ()))


# A second line that breaks CLEAN[0]'s end relation, whichever is declared.
OFF = journal._first_under(
    'revision/apart', CL.lines(2 * TRIES, 'revision/apart', where=_apart),
    lambda line: _alone([line]))


def _hooked(line):
    """-> (the first two words of `line`, CLEAN with those words put at the
    head of each line)."""
    words = ' '.join(CL.words_of(line)[:2])
    return words, [f'{words} {text}' for text in CLEAN]


def _hook_absent(line):
    """A hook CLEAN does not already hold, so its absence is a real flag."""
    hook = f" {' '.join(CL.words_of(line)[:2])} "
    return (journal._readable_two_words(line)
            and not any(hook in f" {' '.join(CL.words_of(text))} " for text in CLEAN))


def _swap(line, n, word):
    """`line` with its word `n` (counted from 1) replaced by `word`."""
    words = line.split()
    words[n - 1] = word
    return ' '.join(words)


def _counted(line, n):
    """True for a plain line of `n` or more words that the dictionary reads
    and whose words are the ones a split on spaces gives, so `T<k>` names
    the k-th of them."""
    return (_PLAIN(line) and CL.readable(line)
            and n <= len(line.split()) == len(CL.words_of(line)))


def _one_stressed_syllable(word):
    return CL.syllables(word) == 1 and CL.end_key(word, 'assonance') is not None


def _anchored(line):
    """A line whose fourth word is one stressed syllable."""
    return _counted(line, 4) and _one_stressed_syllable(CL.words_of(line)[3])


def _sung_vowels(word):
    """-> every vowel the lexicon could stress in `word`: over each of its
    readings, the vowels that reading stresses, or all of its vowels when it
    stresses none (a small word may be sung stressed)."""
    _, lex = _lexicon()
    out = set()
    for reading in lex.pronunciation_variants(word) or ():
        vowels = [p for p in reading if p[-1].isdigit()]
        out.update(p[:-1] for p in ([p for p in vowels if p[-1] in '12'] or vowels))
    return out


def _heads_apart(pair):
    """Two lines whose first words share no vowel on any reading the lexicon
    gives either, so they stand in no assonance whichever reading is sung."""
    first, second = (_sung_vowels(CL.words_of(line)[0]) for line in pair)
    return bool(first and second and not first & second)


def _framed(word, tag):
    """-> a drawn one-syllable word with `word`'s first and final consonants
    and another vowel, by the dictionary: its partner in consonance."""
    first, coda, vowel = CL.initial_onset(word), CL.final_coda(word), journal._vowel(word)
    return CL.draw_words(1, tag, where=lambda w: (
        w != word and CL.syllables(w) == 1 and CL.initial_onset(w) == first
        and CL.final_coda(w) == coda
        and journal._vowel(w) not in (None, vowel)))[0]['word']


def _slot_word(word):
    """A word the slot tests can put at a slot or a line end: one syllable,
    read one way, with a stressed vowel the dictionary gives."""
    return (word.isalpha() and CL.syllables(word) == 1 and _one_reading(word)
            and journal._vowel(word) is not None)


@functools.lru_cache(maxsize=1)
def _slot_words():
    """-> the drawn words the slot tests build their two-word rows from, by
    role. NO ROW IS TYPED (the owner's rule, 1 Dec 2026): a row is two of
    these words, the first at the slot the tests swap (`T1`) and the second
    at the line's end. Chosen by the dictionary alone; each test's own first
    assertions state what the grader must then say of the rows.

      call, answer   a drawn rhyming pair: `call` opens line 2, and `answer`
                     is the candidate that answers it at line 1's slot.
      opener         opens line 1 and does not share `call`'s vowel, so the
                     slot pair fails before the swap. It has a partner in
                     consonance (`framed`: its first and final consonants,
                     another vowel), and `answer` opens and closes on other
                     consonants than it does (the whole run before the vowel
                     and the whole run after it are compared), so putting
                     `answer` there breaks that consonance.
      stray          a candidate on another vowel than `call`'s: no answer.
      end_1, end_3   end words on different vowels: the end pair (1, 3)
                     fails before and after any swap at the slot.
      end_2, open_3  line 2's end word and line 3's first word: bound by no
                     group.
      unread         a drawn string no dictionary reads.
    """
    call, answer = CL.draw_word_pairs(1, 'revision/slot/pair', 'rhyme',
                                      where=_slot_word)[0]
    pool = [d['word'] for d in CL.draw_words(6 * TRIES, 'revision/slot/words',
                                             where=_slot_word)]
    vowel, used = journal._vowel, {call, answer}

    def take(role, fits=lambda word: True):
        for word in pool:
            if word not in used and fits(word):
                used.add(word)
                return word
        raise AssertionError(
            f'revision/slot: none of the {len(pool)} drawn words can be '
            f'{role} ({SAID})')

    def opens(word):
        if (vowel(word) == vowel(call) or not CL.final_coda(word)
                or CL.initial_onset(word) == CL.initial_onset(answer)
                or CL.final_coda(word) == CL.final_coda(answer)):
            return False
        try:
            return bool(_framed(word, 'revision/frame'))
        except CL.PoolTooSmall:
            return False

    opener = take('the word that opens line 1', opens)
    stray = take('the candidate that answers nothing',
                 lambda word: vowel(word) != vowel(call))
    end_1 = take("line 1's end word")
    end_3 = take("line 3's end word", lambda word: vowel(word) != vowel(end_1))
    return SimpleNamespace(
        call=call, answer=answer, opener=opener, stray=stray, end_1=end_1,
        end_3=end_3, end_2=take("line 2's end word"),
        open_3=take("line 3's first word"),
        framed=_framed(opener, 'revision/frame'),
        unread=CL.nonword('revision/slot/unread'))


HOOK, HOOKED = _hooked(journal._first_under(
    'revision/hook', CL.lines(2 * TRIES, 'revision/hook', where=_hook_absent),
    lambda line: _alone(_hooked(line)[1])))

def _passed(tag, n, why):
    print(f'{tag}: passed over drawn candidate {n}: {why} ({SAID})',
          file=sys.stderr)


@functools.lru_cache(maxsize=1)
def _disclosed_pair():
    """-> a drawn pair of lines the two disclosure tests read: the end words
    share a vowel and do not rhyme by the dictionary, and the default door
    admits the pair on a near relation alone.

    A PREMISE, BY THE GRADER'S OWN ANSWER. Whether the default door admits a
    drawn assonance is the engine's to say (some drawn pairs stand in a
    rhyme relation as well, and the disclosure is then silent), so a
    candidate is kept only when the grade judges it, finds nothing violated
    and the disclosure has something to say, with the pair alone and with
    its second line again as a third under the declared cut. What the tests
    assert is what the disclosure SAYS about the kept pair: its line
    numbers, its count and its cuts. Each candidate passed over is printed."""
    from lyric_harness import Declaration, near_relation_default_disclosure
    plain = Reviser()
    cut = Reviser(decl=Declaration(theta_by_relation={'ASSONANCE': 0.9}))
    two = mandate('AA', n_lines=2)
    three = mandate([[1, 2], [1, 3]], n_lines=3,
                    relations={'A': 'class:ASSONANCE'})
    default = {k for k in range(len(three.groups))
               if cut.schema_route_open(three, k)}
    candidates = [pair for pair in CL.draw_pairs(
        12 * TRIES, 'revision/disclosed', relation='assonance', where=_settled)
        if CL.end_key(pair[0], 'rhyme') != CL.end_key(pair[1], 'rhyme')]
    for n, (a, b) in enumerate(candidates):
        g = plain.grade([a, b], two)
        if not (len(g['verdicts']) == 1 and g['verdicts'][0]['why'] is None
                and not g['violations'] and near_relation_default_disclosure(
                    g['verdicts'], plain.decl.theta_rhyme)):
            _passed('revision/disclosed', n, 'the default door does not '
                    'admit the pair on a near relation alone')
            continue
        g = cut.grade([a, b, b], three)
        if not (len(g['verdicts']) == 2 and not g['violations']
                and near_relation_default_disclosure(
                    g['verdicts'], cut.decl.theta_rhyme, default_groups=default,
                    cuts=cut.decl.theta_by_relation)):
            _passed('revision/disclosed', n, 'the pair does not stand under '
                    'the declared assonance cut and the default door at once')
            continue
        return a, b
    raise AssertionError(
        f'revision/disclosed: none of the {len(candidates)} drawn candidates '
        f'is admitted on a near relation alone ({SAID})')


@functools.lru_cache(maxsize=1)
def _where_sung():
    """-> {sung line: (its file's rows, its row there)}, the first place a
    line is sung. The rows are the file's own, every one of them: title
    rows (`---`), blank rows and notes as well as sung lines, so a run of
    rows can be seen to stay inside one song."""
    out = {}
    for name, _ in CL.collection():
        rows = Path(CL.SONG_DIR, name).read_text(encoding='utf-8').splitlines()
        for at, row in enumerate(rows):
            for line in CL.sung_lines(row):
                out.setdefault(line, (rows, at))
    return out


def _one_song_run(rows, at):
    """-> (the sung line before row `at`, the line there and the two sung
    after it, how many other rows lie among the four), all of one song: no
    title row (`---`) lies among them, so the run cannot pass from one
    song into the next. The other rows are stanza marks, notes and blank
    rows. None when the song has no such four lines around the row."""
    def step(i, by):
        i += by
        while 0 <= i < len(rows) and not rows[i].strip().startswith('---'):
            if CL.sung_lines(rows[i]):
                return i
            i += by
        return None
    first, third = step(at, -1), step(at, 1)
    fourth = step(third, 1) if third is not None else None
    if None in (first, third, fourth):
        return None
    return ([CL.sung_lines(rows[i])[0] for i in (first, at, third, fourth)],
            fourth - first - 3)


def _four_apart(lines, repair):
    """Four settled lines whose end words are four words that rhyme with
    one another nowhere by the dictionary, and a repair that ends on none
    of them. The draft is under the journal test's function-word bound
    before and after the repair: a repair that tips the whole draft over it
    is refused for that, which is not what the test is about."""
    if len(lines) != 4 or not all(_settled(line) for line in lines):
        return False
    keys = [CL.end_key(line, 'rhyme') for line in lines]
    ends = [_end(line).lower() for line in lines]
    repaired = lines[:2] + [repair] + lines[3:]
    return (None not in keys and len(set(keys)) == 4
            and len(set(ends)) == 4 and _end(repair).lower() not in ends
            and max(journal._share(lines), journal._share(repaired))
            < journal.SHARE_BOUND)


@functools.lru_cache(maxsize=1)
def _pivot_draft():
    """-> (four lines, a repair for line 3, where the four came from): no
    two of the four lines rhyme, and the repair's end word rhymes with
    line 2's by the dictionary, so it closes one of line 3's three groups
    and leaves two open. Chosen by the dictionary alone; the verifier is
    not asked.

    ONE SONG WHERE POSSIBLE (the owner, 6 Dec 2026). A rhyming pair of
    lines is drawn; its first line, the sung line before it and the two
    after it are the draft when no title row lies among the four
    (`_one_song_run`: a file holds many songs, and the run must not pass
    from one into the next) and they fit, and the pair's second line is
    the repair. Neighbouring lines of a song mostly rhyme, so few drawn
    pairs sit in such a run. When none of the drawn pairs does, the draft
    is the pair's first line among three lines drawn from other songs, and
    the fall-back is printed."""
    pairs = CL.draw_pairs(50 * TRIES, 'revision/pivot', relation='rhyme',
                          where=_settled)
    for second, repair in pairs:
        run, among = _one_song_run(*_where_sung()[second]) or (None, 0)
        if run and _four_apart(run, repair):
            return run, repair, (
                'four neighbouring lines of one song'
                + (', a stanza mark or note among them' if among else ''))
    print(f'revision/pivot: none of the {len(pairs)} drawn pairs sits in four '
          f'neighbouring lines of one song that rhyme nowhere; the draft is '
          f'assembled from four songs ({SAID})', file=sys.stderr)
    others = CL.lines(6 * TRIES, 'revision/pivot/others', where=_settled)
    for second, repair in pairs:
        for n in range(len(others) - 2):
            draft = [others[n], second, others[n + 1], others[n + 2]]
            if _four_apart(draft, repair):
                return draft, repair, 'four lines of four songs'
    raise AssertionError(
        f'revision/pivot: no drawn draft of four lines that rhyme nowhere '
        f'({SAID})')


def _rime(phones):
    """-> a reading's phones from its last primary-stressed vowel on,
    stress marks dropped, or None when the reading stresses no vowel or
    stresses another after that one (`corpus_lines.end_key`'s own two
    exclusions, applied to one reading)."""
    at = CL._stressed_at(phones)
    if at is None or any(p[-1] in '12' for p in phones[at + 1:]):
        return None
    return tuple(p.rstrip('012') for p in phones[at:])


@functools.lru_cache(maxsize=None)
def _two_rimes(word):
    """-> the rimes of a word the lexicon reads exactly two ways that end
    differently, in the lexicon's order (its first reading first), else
    None."""
    _, lex = _lexicon()
    readings = lex.pronunciation_variants(word) or ()
    rimes = [_rime(tuple(reading)) for reading in readings]
    return (tuple(rimes)
            if len(readings) == 2 and len(set(rimes)) == 2 and None not in rimes
            else None)


@functools.lru_cache(maxsize=1)
def _settled_end_words():
    """-> {end rime: {end word, ...}} over every line of the collection that
    `_settled` keeps: which words a rhyme partner could end on, read once.
    A drawn sample of lines misses most rimes (two seeds found no partner
    for any of 48 drawn candidates in a sample of 480 lines when the
    collection held one for several), so the question "does any line rhyme
    with this reading" is asked of the whole collection."""
    out = {}
    for _name, lines in CL.collection():
        for line in lines:
            if _settled(line):
                out.setdefault(CL.end_key(line, 'rhyme'), set()).add(
                    CL.words_of(line)[-1])
    out.pop(None, None)
    return out


@functools.lru_cache(maxsize=1)
def _one_working_reading():
    """-> (a line that ends on a word read two ways, a line whose end word
    rhymes with the SECOND of those readings and not the first), by the
    dictionary: the pair the any-reading test grades. A grader that took
    only an end word's first reading finds no rhyme in it. (The typed pair
    this replaced could not show that: it rhymed on its first line's end
    word's FIRST dictionary reading.) The second line's end word reads one
    way (`_settled`). Chosen by the lexicon's entries; the grader is not
    asked.

    The first line is the first of its draw whose second reading has a
    partner ANYWHERE in the collection (`_settled_end_words`), and the
    partner is then drawn by seed from the lines that rhyme with that
    reading. Each candidate passed over is printed."""
    partners = _settled_end_words()
    candidates = CL.lines(
        4 * TRIES, 'revision/one-reading', where=lambda line: (
            _plain_two_words(line) and not _marked_end(line)
            and _two_rimes(CL.words_of(line)[-1]) is not None))
    for n, line in enumerate(candidates):
        word = CL.words_of(line)[-1]
        first, second = _two_rimes(word)
        if partners.get(second, set()) - {word}:
            # A partner draw names the word it must answer, so the floor on
            # files does not bind it (one line is enough).
            return line, CL.lines(
                1, 'revision/one-reading/partner', min_files=1,
                where=lambda other: (
                    _settled(other)
                    and CL.end_key(other, 'rhyme') == second
                    and CL.words_of(other)[-1] != word))[0]
        _passed('revision/one-reading', n, 'no line of the collection '
                'rhymes with its end word\'s second reading alone')
    raise AssertionError(
        f'revision/one-reading: none of the {len(candidates)} drawn lines '
        f'has a partner anywhere in the collection for one reading alone '
        f'({SAID})')


# -- drawn cases for the plan-shaped tests -------------------------------
#
# Eight tests here read saved cases: a plan the planner printed and a draft
# written under it. Those drafts are made-up lines, so the files go (the
# owner, 6 Dec 2026) and each test draws its case instead. Only a plan's
# SHAPE is kept, as the planner's own strings, which `mandate()` and
# `quality/slots.py` read: a group member is a line (`3`, its end) or a
# line and a place in it (`3.T2` its second word, `2.head` its first,
# `1.endword` its last), and a return `1,8` makes line 8 repeat line 1.
_CASE_LINE = CL.filter_from(plain=True, is_readable=True)


def _plan_mandate(plan, **over):
    """-> the mandate a plan's strings declare. `over` replaces a keyword
    of `mandate()`."""
    kw = dict(n_lines=plan['total_lines'],
              returns=[list(map(int, g.split(',')))
                       for g in plan['returns'].split(';')])
    for key, name in (('relation', 'default_relation'),
                      ('relations', 'relations')):
        if plan.get(key):
            kw[name] = plan[key]
    kw.update(over)
    return mandate([g.split(',') for g in plan['groups'].split(';')], **kw)


def _word_index(place, count):
    """-> which of a line's `count` words a place names."""
    key = place.lower()
    if key in ('', 'end', 'endword'):
        return count - 1
    if key in ('head', 'headrime'):
        return 0
    if key[:1] == 't' and key[1:].isdigit():
        return int(key[1:]) - 1
    raise AssertionError(f'no word index for the place {place!r}')


def _drawn_case(tag, plan, put=None, words=7, light=False):
    """-> the draft of a drawn case under `plan`: a drawn line for each line
    that repeats no other, of `words` words or more that the dictionary all
    reads, printed as its words alone in lower case; a line that returns
    another repeats it word for word. `put` sets a drawn word at a place
    before the returns are copied: {'3.T2': word}. Chosen by the dictionary
    alone; what the grade must say of the draft is each test's own first
    assertions (`_reads_at`, and a CONTROL on the grade).

    `light` is for a test that runs the verifier or the loop: five times
    the lines are drawn and the first ones whose own function-word share is
    under the journal test's bound are kept, so the draft carries no
    whole-draft flag for that share (lines each under the bound make a draft
    under it). How many were passed over is printed."""
    back = {}
    for group in plan['returns'].split(';'):
        first, *later = map(int, group.split(','))
        back.update((ln, first) for ln in later)
    count = plan['total_lines']
    own = [ln for ln in range(1, count + 1) if ln not in back]
    def fits(line):
        return _CASE_LINE(line) and len(CL.words_of(line)) >= words
    if light:
        drawn = CL.lines(5 * len(own), tag, where=fits)
        kept = [line for line in drawn
                if journal._share([line]) < journal.SHARE_BOUND]
        print(f'{tag}: passed over {len(drawn) - len(kept)} of {len(drawn)} '
              f'drawn lines: function-word share at or over '
              f'{journal.SHARE_BOUND} ({SAID})', file=sys.stderr)
        if len(kept) < len(own):
            raise AssertionError(
                f'{tag}: only {len(kept)} of {len(drawn)} drawn lines are '
                f'under the function-word bound, {len(own)} needed ({SAID})')
        drawn = kept[:len(own)]
    else:
        drawn = CL.lines(len(own), tag, where=fits)
    rows = {ln: CL.words_of(line) for ln, line in zip(own, drawn)}
    for spot, word in (put or {}).items():
        ln, _, place = spot.partition('.')
        row = rows[int(ln)]
        row[_word_index(place, len(row))] = word
    return [' '.join(rows[back.get(ln, ln)]) for ln in range(1, count + 1)]


def _reads_at(lines, spot):
    """-> the word the engine finds at a place of the draft
    (`slots.resolve`): the check that a word set by `_drawn_case` sits
    where the plan's place points."""
    from quality import slots
    _, lex = _lexicon()
    ln = int(spot.partition('.')[0])
    return slots.resolve(lex, lines[ln - 1], slots.parse_slot(spot))[1]


def _sounds(word):
    """-> (the stressed vowel, the consonants) of a one-syllable word."""
    return (journal._vowel(word),
            set(CL.initial_onset(word)) | set(CL.final_coda(word)))


def _apart_words(tag, count, apart_from=()):
    """-> `count` drawn one-syllable words read one way (`_slot_word`), each
    closed by a consonant, no two of which share their vowel or any
    consonant: by the dictionary no two of them sound alike, rhyme, or
    stand in assonance or consonance. Nor does any of them share a vowel or
    a consonant with a word in `apart_from`."""
    out = []
    for drawn in CL.draw_words(8 * TRIES, tag, where=lambda word: (
            _slot_word(word) and bool(CL.final_coda(word)))):
        vowel, consonants = _sounds(drawn['word'])
        if all(vowel != v and not consonants & c
               for v, c in map(_sounds, [*apart_from, *out])):
            out.append(drawn['word'])
            if len(out) == count:
                return out
    raise AssertionError(
        f'{tag}: the drawn words hold no {count} that share no vowel and no '
        f'consonant ({SAID})')


def _closed_rime(word):
    """-> (the stressed vowel, the closing consonants) of a one-syllable
    word that closes on a consonant other than R, else None. Two words that
    share it rhyme, so they stand in assonance and in consonance as well.
    Sharing the closing consonants alone is not enough for the engine's
    consonance: of 32 such drawn pairs, 31 carried the class relation and
    one, whose vowels lie far apart, scored 0.458 and was filed as a
    violation. Where the relation is cut was not read."""
    coda = CL.final_coda(word)
    if not coda or coda[0] == 'R':
        return None
    return journal._vowel(word), coda


def _plain_vowel(word):
    """-> the stressed vowel of a one-syllable word, or None for a word that
    closes on R: the engine respells a vowel before R, so the dictionary's
    vowel would not be the one it judges."""
    coda = CL.final_coda(word)
    return None if coda and coda[0] == 'R' else journal._vowel(word)


def _alike_words(tag, count, key):
    """-> the first `count` drawn one-syllable words read one way
    (`_slot_word`) that share `key(word)`, by the dictionary: one stressed
    vowel (`_plain_vowel`) or one vowel and one set of closing consonants
    (`_closed_rime`: any two rhyme). A word `key` gives None for is passed
    over. Sharing the vowel alone is not always enough for the engine's
    assonance class: two such drawn pairs, bound inside lines, scored
    0.733 and 0.657 and were filed as violations of `class:ASSONANCE`. So
    a group that must hold gets rhyming words, and a test that uses the
    vowel key asserts what the grade says of its words."""
    seen = {}
    for drawn in CL.draw_words(16 * TRIES, tag, where=_slot_word):
        shared = key(drawn['word'])
        if shared is None:
            continue
        seen.setdefault(shared, []).append(drawn['word'])
        if len(seen[shared]) == count:
            return seen[shared]
    raise AssertionError(
        f'{tag}: the drawn words hold no {count} that share what the test '
        f'needs ({SAID})')


def _whole_rime(word):
    """-> (the stressed vowel, the closing consonants, possibly none) of a
    one-syllable word, or None for a word that closes on R. Two words that
    share it rhyme."""
    coda = CL.final_coda(word)
    if coda and coda[0] == 'R':
        return None
    return journal._vowel(word), tuple(coda or ())


def _obvious_ends(tag, sizes, floor):
    """-> (rhymes, rest), from one draw of one-syllable words (`_slot_word`)
    the lexicon's frequency list ranks. `rhymes` holds, for each count in
    `sizes`, that many words that rhyme (`_whole_rime`), for the line ends
    of one group in line order, each an obvious answer to every one before
    it: the floor's own measure (`_predictability`) puts it over the
    floor's cut, which it does for a word commoner than nine tenths of the
    words that could answer. Each group takes the commonest rhyme left
    whose words pass, its commonest word last. `rest` is every other drawn
    word, commonest first. The measure is the premise here; what a test
    then asserts is what the verifier and the brief do with the note."""
    rank = floor.qf.lex.freq_rank
    words = sorted({drawn['word'] for drawn in
                    CL.draw_words(48 * TRIES, tag, where=_slot_word)
                    if drawn['word'] in rank
                    and _whole_rime(drawn['word']) is not None}, key=rank.get)
    by_rime = {}
    for word in words:
        by_rime.setdefault(_whole_rime(word), []).append(word)
    rhymes, used = [], set()
    for count in sizes:
        pairs = [(a, b) for a in range(count) for b in range(a + 1, count)]
        families = sorted((family for rime, family in by_rime.items()
                           if rime not in used and len(family) >= count),
                          key=lambda family: rank[family[count - 1]])
        for family in families:
            first = family[:count][::-1]
            values = floor.qf._predictability(first, pairs)
            if len(values) == len(pairs) and all(
                    value > floor.decl.predictability_max
                    for _, _, value in values):
                used.add(_whole_rime(first[0]))
                rhymes.append(first)
                break
        else:
            raise AssertionError(
                f'{tag}: no drawn rhyme is left with {count} words that are '
                f'obvious answers to one another ({SAID})')
    taken = {word for family in rhymes for word in family}
    return rhymes, [word for word in words if word not in taken]


def _closing(phones):
    """-> the consonants after the last vowel of one reading."""
    out = []
    for phone in reversed(list(phones)):
        if phone[-1].isdigit():
            break
        out.append(phone)
    return tuple(reversed(out))


def _later_reading_pair(tag, lex):
    """-> (word, partner, later): a drawn one-syllable word the lexicon
    reads more than one way; a drawn one-syllable word read one way
    (`_slot_word`) that closes on the consonants one of the first word's
    LATER readings closes on and its first reading does not; and each such
    later reading, printed as its phones. So under the first reading the
    two words do not close alike, and under a later one they do. Read off
    the lexicon's own entries, since the engine lists readings the
    dictionary file does not."""
    from quality.fixtures.drawn_blueprints import _many_readings
    many = _many_readings()
    partners = {}
    for drawn in CL.draw_words(16 * TRIES, f'{tag}/partner', where=_slot_word):
        partners.setdefault(CL.final_coda(drawn['word']), drawn['word'])
    for drawn in CL.draw_words(16 * TRIES, tag, where=lambda word: (
            word.isalpha() and word in many and CL.syllables(word) == 1)):
        word = drawn['word']
        first, *later = lex.entries.get(word) or [()]
        for reading in later:
            close = _closing(reading)
            partner = partners.get(close)
            if close and close != _closing(first) and partner not in (None, word):
                return word, partner, [' '.join(r) for r in later
                                       if _closing(r) == close]
    raise AssertionError(
        f'{tag}: no drawn word has a later reading that closes unlike its '
        f'first and like a drawn word read one way ({SAID})')


def _declared_reading(tag):
    """-> (a drawn one-syllable word the dictionary lists more than one
    reading for, its first dictionary reading as a list of phones): a word
    whose reading a draft has to declare. Both are read off the dictionary
    file itself (`drawn_blueprints._many_readings`, `CL.cmudict`), so the
    declaration names a reading the dictionary holds."""
    from quality.fixtures.drawn_blueprints import _many_readings
    many = _many_readings()
    word = CL.draw_words(1, tag, where=lambda w: (
        w.isalpha() and w in many and CL.syllables(w) == 1))[0]['word']
    return word, list(CL.cmudict()[word])


def _violated_at(grade, m, label, line):
    """-> the pairs of group `label` the grade files as violations that
    have `line` as an endpoint."""
    k = m.labels.index(label)
    return sorted(tuple(v['lines']) for v in grade['violations']
                  if v['group'] == k and line in v['lines'])


#: A 12-line planner plan, its shape alone: line 2 sits in group A at its
#: fifth word and in group G at its end, and line 9 repeats line 8.
_TWO_PLACE_PLAN = {
    'groups': '1.T1,2.T5,5.T5,7.endword;3,6.T2;1.T4,3.T1,4.T3,6.head,7.T5;'
              '10.T2,12.endword;10.head,11.T2;10.T3,11.T4;1,2,5',
    'returns': '8,9', 'total_lines': 12}


class ProductionRevisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reviser = Reviser(rdecl=ReviseDeclaration(max_rounds=2, attempts_per_line=1))
        cls.m = mandate('AA', n_lines=2, default_relation='class:ASSONANCE')

    def test_unknown_internal_anchor_gets_a_repair_question_without_becoming_a_violation(self):
        # T2 is a word no dictionary reads. (It was a small function word,
        # unanchorable as a demoted small word until the owner ruled on
        # 2026-10-01 that a small word may be sung stressed; it now anchors.)
        # Drawn: line 2's fourth word is one stressed syllable; line 1's
        # second word is replaced by a made-up word (before) and by a drawn
        # one-syllable word with the fourth word's own vowel (after).
        def drafts(pair):
            host, mate = pair
            anchor = CL.words_of(mate)[3]
            vowel = CL.end_key(anchor, 'assonance')
            answer = CL.draw_words(1, f'revision/anchor/{anchor}', where=lambda w: (
                w != anchor and CL.syllables(w) == 1
                and CL.end_key(w, 'assonance') == vowel))[0]['word']
            return [[_swap(host, 2, CL.nonword('revision/anchor')), mate],
                    [_swap(host, 2, answer), mate]]
        before, after = drafts(journal._first_under(
            'revision/anchor',
            list(zip(CL.lines(TRIES, 'revision/anchor/host', where=lambda l: _counted(l, 3)),
                     CL.lines(TRIES, 'revision/anchor/mate', where=_anchored))),
            drafts))
        m = mandate([['1.T2', '2.T4']], n_lines=2,
                    default_relation='class:ASSONANCE')
        r = Reviser(rdecl=ReviseDeclaration(max_rounds=2, attempts_per_line=1,
                                            backtrack_width=0))
        found = r.inspect(before, m)
        self.assertEqual(found['grade']['pairs_refused'], 1)
        self.assertFalse(found['grade']['violations'])
        verdict = r.verify(before, after, m, targeted={1})
        self.assertTrue(verdict['accepted'], verdict['reasons'])
        asked = []
        def writer(b, lines, attempt, reasons=None, whole=()):
            asked.append(b.line_no)
            return after[0] if b.line_no == 1 else None
        result = revise_loop(r, before, m, propose=writer)
        self.assertIn(1, asked)
        self.assertEqual(result.lines, after)
        self.assertEqual(result.pairs_refused, 0)
        # When the unreadable endpoint is later, the readable mate cannot
        # repair its absent anchor and must not consume a writer attempt.
        reverse = [before[1], before[0]]
        reverse_m = mandate([['1.T4', '2.T2']], n_lines=2,
                            default_relation='class:ASSONANCE')
        asked.clear()
        def reverse_writer(b, lines, attempt, reasons=None, whole=()):
            asked.append(b.line_no)
            return after[0] if b.line_no == 2 else None
        reverse_result = revise_loop(r, reverse, reverse_m, propose=reverse_writer)
        self.assertEqual(asked, [2])
        self.assertEqual(reverse_result.lines, [before[1], after[0]])

    # ~~test_shipped_cliche_list_charges_no_pair~~: removed 2026-12-10
    # with `lyric_harness.CLICHE_PAIRS` (owner's ruling, "Remove it"). Its
    # subject was that the shipped list charged nothing; there is no
    # shipped list now, and `test_floor.py` section 6 checks that the
    # declared list is empty by default.

    def _frozen_case(self):
        """-> the drawn case of the frozen-interview test: the mandate, the
        draft before the edit and after it, the words set and where, and
        the pairs the plan binds at both line ends.

        A 28-line planner plan under `class:ASSONANCE`, only its shape
        kept. Wherever one group binds two or more line ENDS, those ends
        get drawn rhymes that are obvious answers to one another
        (`_obvious_ends`), so the floor's note on predictable rhymes stands
        on every end-bound pair. Every other line that repeats no other
        ends on one of the commonest drawn words left, as the lines of the
        saved case did: a projection that also charged the pairs bound
        INSIDE lines would read those ends, see the note stand, and see
        this edit clear part of it. Group B binds line 4's end and two
        words inside lines, line 1's second and line 5's seventh; drawn
        words that share no sound with line 4's end or each other sit at
        those two, so B is violated. No line is shorter than eight words,
        so line 5's seventh word is never its end.

        The edit is the saved one's: it rewrites the close of line 5 (and
        of line 10, which repeats it). Line 5's seventh word becomes
        another word that shares no sound with B's others, and line 5's
        end, which no group binds, goes from a common word to the rarest
        drawn one. Each word and its replacement count alike as function
        words or not, so the edit cannot move the draft's function-word
        share."""
        plan = {'groups': ('1.headrime,2.headrime,3.endword;1.T2,4,5.T7;'
                           '2.T3,3.head;11.T7,12.T1;13.endword,16.T5,18.T4;'
                           '14.T2,15.T2,17.endword;'
                           '12.T4,13.T2,14.T4,15,16.T7,19.endword,20;'
                           '13.headrime,14.endword,19.T7,20.T1;19.T4,20.T2;'
                           '21.T3,22.T7,23.T5;21.head,24.T4;21.T4,24.T5;'
                           '25.T3,26.head,27.T7;26.T7,27.T3,28.headrime;'
                           '1,2;11,12;16,18;21,22,23;25,26,27'),
                'returns': '1,6;2,7;3,8;4,9;5,10', 'total_lines': 28,
                'relation': 'class:ASSONANCE'}
        m = _plan_mandate(plan)
        floor, _ = self.reviser._floor_for(m)
        bound = [[spot for spot in group.split(',') if '.' not in spot]
                 for group in plan['groups'].split(';')]
        bound = [ends for ends in bound if len(ends) > 1]
        rhymes, rest = _obvious_ends('revision/frozen/ends',
                                     [len(ends) for ends in bound], floor)
        put, end_pairs = {}, set()
        for ends, words in zip(bound, rhymes):
            put.update(zip(ends, words))
            end_pairs.update((int(a), int(b)) for k, a in enumerate(ends)
                             for b in ends[k + 1:])
        repeats = {int(group.split(',')[1])
                   for group in plan['returns'].split(';')}
        plain = [word for word in rest if not journal._share([word])]
        common, rare = plain[0], plain[-1]
        others = iter(word for word in rest if word != common)
        for ln in range(1, 29):
            if ln not in repeats and str(ln) not in put:
                put[str(ln)] = common if ln == 5 else next(others)
        apart = sorted(_apart_words('revision/frozen/apart', 3,
                                    apart_from=[put['4']]),
                       key=lambda word: journal._share([word]))
        if journal._share([apart[0]]) != journal._share([apart[1]]):
            apart.reverse()
        first, other, put['1.T2'] = apart
        put['5.T7'] = first
        before = _drawn_case('revision/frozen', plan, put, words=8)
        after = _drawn_case('revision/frozen', plan,
                            {**put, '5.T7': other, '5': rare}, words=8)
        return SimpleNamespace(plan=plan, m=m, before=before, after=after,
                               put=put, other=other, rare=rare,
                               end_pairs=end_pairs)

    def test_frozen_interview_cannot_clear_end_predictability_by_editing_an_internal_only_pair(self):
        case = self._frozen_case()
        m, before, after = case.m, case.before, case.after
        floor, scheme = self.reviser._floor_for(m)
        for spot, word in case.put.items():
            self.assertEqual(_reads_at(before, spot), word, (spot, SAID))
        self.assertEqual(_reads_at(after, '5.T7'), case.other, SAID)
        self.assertEqual(_reads_at(after, '5'), case.rare, SAID)
        self.assertEqual({n + 1 for n in range(28) if before[n] != after[n]},
                         {5, 10})
        # CONTROL, on the grade: B is violated at line 5 against both its
        # other places, the edit changes no verdict and no refusal, and
        # the group that binds the ends of lines 1 and 2 carries no
        # violation.
        grades = [self.reviser.grade(lines, m) for lines in (before, after)]
        for key in ('violations', 'refused_obligations'):
            self.assertEqual(*(sorted(
                (v['group'], tuple(v['lines'])) if key == 'violations'
                else tuple(v) for v in grade[key]) for grade in grades), SAID)
        self.assertEqual(_violated_at(grades[0], m, 'B', 5), [(1, 5), (4, 5)],
                         SAID)
        ends_1_2 = m.labels[case.plan['groups'].split(';').index('1,2')]
        self.assertFalse(_violated_at(grades[0], m, ends_1_2, 1), SAID)
        rows = []
        for lines in (before, after):
            rows.append([f.obligations for f in floor.check(lines, scheme)
                         if f.code == 'PREDICTABLE_RHYME'])
        # CONTROL: the note stands. It charges the pairs the plan binds at
        # both line ends, every one of them and no pair bound inside a
        # line; an older projection charged those too, then called an edit
        # inside a line a repair of the note. (The saved case pinned a
        # count, 9.)
        self.assertTrue(rows[0], SAID)
        self.assertEqual(set(rows[0][0]), case.end_pairs, SAID)
        self.assertEqual(rows[0], rows[1])
        from quality import slots
        # The first line the charge names: line 1, where B is violated too.
        brief = next(b for b in self.reviser.brief(before, m,
                                                   include_offers=False)
                     if any(f.code == 'PREDICTABLE_RHYME' for f in b.findings))
        ln = brief.line_no
        self.assertEqual(ln, 1, SAID)
        self.assertIn('B', brief.violated_groups)
        # A note never makes a group violated (2026-10-27, D6 on #519): the
        # predictability charge is reported in `noted_groups`, apart, and
        # every group it names is end-bound.
        noted = set(brief.noted_groups)
        self.assertEqual(noted, {ends_1_2})
        self.assertFalse(noted & set(brief.violated_groups))
        self.assertTrue(all(slots.is_default(m.slot_of(m.labels.index(label), ln))
                            for label in noted))
        verdict = self.reviser.verify(before, after, m, targeted={5, 10})
        # The edit inside lines 5 and 10 clears NO end-bound predictability
        # charge and repairs nothing at all.
        self.assertFalse([f for f in verdict['fixed_findings']
                          if f['code'] == 'PREDICTABLE_RHYME'])
        self.assertEqual({f['code'] for f in verdict['fixed_findings']},
                         set(), verdict['reasons'])
        self.assertEqual(verdict['reasons'], ['nothing was fixed'])

    def test_expanded_offer_does_not_claim_exact_vowel_pool_provenance(self):
        # Drawn (`_drawn_case`): a 28-line planner plan under
        # `class:ASSONANCE`, only its shape kept. Group D binds seven
        # places, line 6's fourth word among them. Six drawn words on one
        # vowel sit at the other six and a drawn word on another vowel sits
        # at line 6's, so by the dictionary D fails at line 6 alone.
        plan = {'groups': ('1.T2,2;4.T1,7.T3;5,6.endword;'
                           '1,2.T4,3.T1,4.T4,5.headrime,6.T4,7.T2;1.T4,2.T3;'
                           '6.head,7.T4;9,10.endword;8.endword,9.T3,10.T3;'
                           '9.T1,10.T2;12.T3,16.endword,17.T4,18.T3;'
                           '13.T3,15.T3;11.T4,13.endword,15;'
                           '15.T4,16.head,18.head;12.head,14.head,19;'
                           '11.endword,19.T4;27.headrime,28.endword;'
                           '27.T3,28.head;4,7;12,17,18'),
                'returns': '1,20;2,21;3,22;4,23;5,24;6,25;7,26',
                'total_lines': 28, 'relation': 'class:ASSONANCE'}
        *shared, answer = _alike_words('revision/offer/vowel', 7, _plain_vowel)
        other, stray = [word for word in _apart_words('revision/offer/apart', 4)
                        if journal._vowel(word) != journal._vowel(answer)][:2]
        put = dict(zip(('1', '2.T4', '3.T1', '4.T4', '5.headrime', '7.T2'),
                       shared))
        put['6.T4'] = other
        lines = _drawn_case('revision/offer', plan, put)
        for spot, word in put.items():
            self.assertEqual(_reads_at(lines, spot), word, (spot, SAID))
        m = _plan_mandate(plan)
        r, d = self.reviser, m.labels.index('D')
        # CONTROL: the grade files group D at line 6, so line 6 is briefed
        # and the checks below read a brief.
        self.assertTrue(_violated_at(r.grade(lines, m), m, 'D', 6), SAID)
        bs = [b for b in r.brief(lines, m, target_lines={6}) if b.line_no == 6]
        self.assertTrue(bs, SAID)
        # No candidate field is computed for a brief since 2026-10-27 (D6 on
        # #519), so nothing is offered and nothing is widened.
        self.assertFalse([b for b in bs if b.field_widened or b.candidates])
        # The declared judge still decides; nothing claims an exact-vowel
        # pool the grade did not consult. ASSONANCE is vowel IDENTITY (the
        # near-vowel band no longer rounds up), so the judge refuses a word
        # on another vowel than the group's at line 6's place.

        def nucleus(word):
            return r._word_anchors(word)[0][0][0]['nucleus']
        self.assertNotEqual(nucleus(stray), nucleus(shared[0]))
        slot = m.slot_of(d, 6)
        self.assertEqual(r.declared_offer([stray], lines, m, 6, slot, [d]),
                         ([], [stray]), SAID)
        # CONTROL: the same judge keeps a word on the group's vowel there,
        # so the refusal above is an answer and not a judge that keeps
        # nothing.
        self.assertEqual(r.declared_offer([answer], lines, m, 6, slot, [d]),
                         ([answer], []), SAID)
        for b in bs:
            prompt = render_line(b, lines)
            self.assertNotIn('OFFERED FROM THE VOWEL BAND', prompt)
            self.assertNotIn("words below share the call's", prompt)

    def test_default_admission_disclosure_uses_production_line_numbers(self):
        from lyric_harness import near_relation_default_disclosure
        # Drawn (`_disclosed_pair`): two lines the default door admits on a
        # near relation alone.
        lines = list(_disclosed_pair())
        m = mandate('AA', n_lines=2)
        g = self.reviser.grade(lines, m)
        self.assertEqual(g['verdicts'][0]['lines'], (1, 2))
        self.assertIsNone(g['verdicts'][0]['why'])
        report = near_relation_default_disclosure(g['verdicts'],
                                                  self.reviser.decl.theta_rhyme)
        self.assertIn(f'L1~L2 {_end(lines[0])}/{_end(lines[1])}', report, SAID)
        self.assertNotIn('L2~L3', report)

    def test_declared_class_cli_does_not_claim_default_scalar_admission(self):
        # Drawn: two lines that open on different words of one stressed
        # syllable and one reading each, with the same vowel by the
        # dictionary, so the declared pair of first words has an assonance to
        # admit. The second line is drawn among the first one's partners,
        # which can be few at a seed, so it passes a floor of one file.
        LH, lex = _lexicon()
        def opener(line):
            return CL.words_of(line)[0]
        def strong(word):
            readings = lex.pronunciation_variants(word) or ()
            return (len(readings) == 1 and CL.syllables(word) == 1
                    and any(p[-1] == '1' for p in readings[0])
                    and not LH.weak_token(lex, word)
                    and journal._vowel(word) is not None)
        def opens_strong(line):
            return _plain_two_words(line) and CL.readable(line) and strong(opener(line))
        one = CL.lines(1, 'revision/cli/first', where=opens_strong)[0]
        two = CL.lines(1, 'revision/cli/second', min_files=1, where=lambda line: (
            opens_strong(line) and opener(line) != opener(one)
            and journal._vowel(opener(line)) == journal._vowel(opener(one))))[0]
        with tempfile.TemporaryDirectory() as directory:
            draft = Path(directory) / 'draft.txt'
            draft.write_text(f'{one}\n{two}\n')
            got = subprocess.run([sys.executable, str(Path(__file__).parents[1] /
                                  'lyric_harness.py'), 'brief', str(draft),
                                  '--groups=1.T1,2.T1', '--relation=class:ASSONANCE'],
                                 capture_output=True, text=True, timeout=90)
        self.assertIn('class:ASSONANCE', got.stdout, got.stderr)
        self.assertNotIn('ADMIT DOOR:', got.stdout)

    def test_mixed_admission_disclosure_keeps_only_default_groups_and_actual_cuts(self):
        from lyric_harness import Declaration, near_relation_default_disclosure
        r = Reviser(decl=Declaration(theta_by_relation={'ASSONANCE': 0.9}))
        m = mandate([[1, 2], [1, 3]], n_lines=3,
                    relations={'A': 'class:ASSONANCE'})
        # Drawn (`_disclosed_pair`). The third line is the second again, so
        # lines 2 and 3 end on one word, as the typed draft's did: group A
        # (1, 2) is declared, group B (1, 3) is left to the default door.
        first, second = _disclosed_pair()
        g = r.grade([first, second, second], m)
        self.assertEqual(len(g['verdicts']), 2)
        self.assertFalse(g['violations'])
        default = {k for k in range(len(m.groups)) if r.schema_route_open(m, k)}
        self.assertEqual(default, {1})
        report = near_relation_default_disclosure(g['verdicts'], r.decl.theta_rhyme,
                                                  default_groups=default,
                                                  cuts=r.decl.theta_by_relation)
        # The disclosure's head is `NEAR ONLY` since relation sets: it counts
        # pairs satisfied by a near relation and by no rhyme relation.
        self.assertIn('NEAR ONLY: 1 mandated pair(s)', report)
        self.assertIn('ASSONANCE 0.9', report)
        self.assertNotIn('ASSONANCE 0.82', report)
        self.assertIn('chance rate is not established', report)

    def test_no_menu_line_question_escalates_to_a_verified_joint_repair(self):
        # Drawn (`_drawn_case`): a 12-line planner plan under
        # `class:CONSONANCE`, only its shape kept. Lines 1 and 2 are bound
        # twice: group A ties line 1's fifth word to line 2's third, and
        # group G ties their ends; lines 8 and 9 repeat them word for word.
        # Drawn words that share no sound sit at those four places, so both
        # groups fail at line 2. The repair changes BOTH lines: each place
        # gets one of two drawn words that rhyme, so the pair at A and the
        # pair at G both hold after it (a rhyme is a consonance too).
        # Nothing else in either line moves.
        plan = {'groups': '1.T5,2.T3;4.T7,5.T3;6.head,7.headrime;'
                          '3.T6,5.endword,7.T2;10.T6,11.head,12.T5;'
                          '10.T5,12.headrime;1,2;6,7;10,11,12',
                'returns': '1,8;2,9', 'total_lines': 12,
                'relation': 'class:CONSONANCE'}
        spots = ('1.T5', '2.T3', '1', '2')

        broken = (_apart_words('revision/joint/a', 2)
                  + _apart_words('revision/joint/g', 2))
        mended = (_alike_words('revision/joint/a-repair', 2, _closed_rime)
                  + _alike_words('revision/joint/g-repair', 2, _closed_rime))
        lines = _drawn_case('revision/joint', plan, dict(zip(spots, broken)),
                            light=True)
        after = _drawn_case('revision/joint', plan, dict(zip(spots, mended)),
                            light=True)
        for draft, words in ((lines, broken), (after, mended)):
            for spot, word in zip(spots, words):
                self.assertEqual(_reads_at(draft, spot), word, (spot, SAID))
        self.assertEqual([n for n in range(12) if lines[n] != after[n]],
                         [0, 1, 7, 8])
        m = _plan_mandate(plan)
        r = Reviser(rdecl=ReviseDeclaration(max_rounds=1, attempts_per_line=2,
                                            backtrack_width=1))
        # CONTROL, on the grade: groups A and G are violated at line 2
        # before the repair and neither is after it.
        before, mended_grade = r.grade(lines, m), r.grade(after, m)
        for label in 'AG':
            self.assertTrue(_violated_at(before, m, label, 2), (label, SAID))
            self.assertFalse(_violated_at(mended_grade, m, label, 2), (label, SAID))
        # NO MENU AT ALL since 2026-10-27 (D6 on #519): the brief computes
        # no field, so the loop asks the line question first and escalates
        # to the group only when the writer cannot close it alone.
        b = next(b for b in r.brief(lines, m, target_lines={2}) if b.line_no == 2)
        self.assertFalse(b.field_computed)
        self.assertTrue(b.violated_groups)
        self.assertFalse(b.candidates)
        self.assertFalse(b.joint_conflict)
        verdict = r.verify(lines, after, m, targeted={1, 2, 8, 9})
        self.assertTrue(verdict['accepted'], (verdict['reasons'], SAID))
        calls = []
        def single(*args):
            calls.append('single')
            return None
        def group(g):
            calls.append('group')
            return [after[n - 1] for n in g.members]
        result = revise_loop(r, lines, m, propose=single, propose_group=group)
        self.assertEqual(calls[0], 'single', calls)
        self.assertIn('group', calls)
        self.assertEqual(result.lines, after)
        # Declining the group leaves the draft as it was, after both
        # single-line attempts were offered to the writer.
        order, single_attempts = [], []
        def declined(g):
            order.append('group')
            return None
        def unchanged(b, current, attempt, reasons=None, whole=()):
            order.append('single')
            single_attempts.append((b.line_no, attempt))
            return b.text
        parked = revise_loop(r, lines, m, propose=unchanged, propose_group=declined)
        self.assertEqual(order[0], 'single')
        self.assertEqual(order[-1], 'group')
        self.assertEqual([a for n, a in single_attempts if n == 2], [0, 1])
        self.assertEqual(parked.lines, lines)

    def test_audible_plan_disclosure_resolves_each_groups_own_relation(self):
        from quality.plan import make_plan, audible_share
        from quality import relations as RL
        from quality.rhyme_types import resolve_relation
        from quality import schemes as SC
        # 2026-12-07, the owner: "Remove the setting". ~~make_plan(20261001,
        # lines=12, relation='class:CONSONANCE', form='verse-chorus', ...),
        # every group carrying the one declaration for the whole song~~. A
        # plan takes no one relation for the whole song and names no shape:
        # it plans the catalog shape its seed draws, and each of its groups
        # carries its own type. The disclosure reads each group's own type.
        # A seed whose shape has no rhyme group is no premise: the next one
        # is taken, at most forty.
        base = 20261001 + CL.seed()
        def ends(plan):
            return any(all('.' not in m.strip()
                           or m.strip().split('.', 1)[1] in ('end', 'endword')
                           for m in g.split(','))
                       for g in (plan.get('groups') or '').split(';') if g.strip())
        for seed in range(base, base + 40):
            plan = make_plan(seed, lines=12)
            if ends(plan):
                break
        else:
            self.fail('PREMISE: no 12-line plan with a line-end rhyme group in 40 seeds')
        self.assertFalse(plan.get('relation'))
        groups = [g for g in plan['groups'].split(';') if g.strip()]
        share = audible_share(plan)
        # A group binds at the line end when every member is a bare line
        # number or that line's `end`/`endword` slot. ~~Every group is
        # end-bound (the built-in planner tied rhymes only at line ends)~~:
        # a catalog shape may place a group inside its lines. Each group has
        # its own type, so none is bare.
        at_end = [gi for gi, g in enumerate(groups)
                  if all('.' not in m.strip()
                         or m.strip().split('.', 1)[1] in ('end', 'endword')
                         for m in g.split(','))]
        self.assertTrue(at_end, 'PREMISE: a group bound at the line end')
        self.assertEqual(share['end_bound'], len(at_end))
        self.assertEqual(share['bare'], 0)
        audible, inaudible, unclassified = [], [], []
        for gi in at_end:
            name = plan['relations'][SC.label((gi,))]
            sname, kind = resolve_relation(name)
            if kind != 'schema':
                unclassified.append(name)
            elif RL.audible_as_end_rhyme(RL.REGISTRY[sname]):
                audible.append(sname)
            else:
                inaudible.append(sname)
        self.assertEqual((share['audible'], share['audible_names'],
                          share['inaudible'], share['unclassified']),
                         (len(audible), audible, inaudible, unclassified))
        # A plan saved before 2026-12-07 may still carry one relation for the
        # whole song: per-group declarations override it, and absence of
        # both remains a real bare default.
        plan = {'groups': '1,2;3,4', 'relation': 'schema:consonance',
                'relations': {'A': 'schema:perfect rhyme'}}
        share = audible_share(plan)
        self.assertEqual((share['audible'], share['bare']), (1, 0))
        self.assertEqual(share['inaudible'], ['consonance'])
        self.assertEqual(audible_share({'groups': '1,2'})['bare'], 1)

    def test_unjudged_neighbor_is_not_rendered_as_holding(self):
        # Drawn (`_drawn_case`): a 12-line planner plan under
        # `class:CONSONANCE`, only its shape kept. Three groups meet at line
        # 3. Group B binds its sixth word: three drawn words that share no
        # sound sit at B's places, and B is given a relation they cannot
        # stand in (RIME_RICHE), so B is violated. Group D binds its first
        # word, which is a drawn string no dictionary reads, so D cannot be
        # judged, at line 3 and at its word-for-word return, line 10. Group
        # C binds its second word: three drawn words that rhyme sit at C's
        # places, so C holds (a rhyme is a consonance too).
        plan = {'groups': '4.T1,5.T2;2.T3,3.T6,5.T3;1.endword,2.head,3.T2;'
                          '1.T4,3.T1;6.T3,7.T4;4,5;6,7',
                'returns': '1,8;2,9;3,10;4,11;5,12', 'total_lines': 12,
                'relation': 'class:CONSONANCE'}
        put = dict(zip(('2.T3', '3.T6', '5.T3'),
                       _apart_words('revision/unjudged/apart', 3)))
        put.update(zip(('1.endword', '2.head', '3.T2'), _alike_words(
            'revision/unjudged/rime', 3, _closed_rime)))
        unread = CL.nonword('revision/unjudged/unread')
        lines = _drawn_case('revision/unjudged', plan, {**put, '3.T1': unread})
        for spot, word in put.items():
            self.assertEqual(_reads_at(lines, spot), word, (spot, SAID))
        self.assertEqual(lines[2].split()[0], unread)
        self.assertEqual(lines[9], lines[2])
        m = _plan_mandate(plan, relations={'B': 'class:RIME_RICHE'})
        c, d = m.labels.index('C'), m.labels.index('D')
        # CONTROL, on the grade: B is violated at line 3, D's pair of lines
        # 1 and 3 is refused, and C carries no violation and no refusal.
        # What is under test is how a brief RENDERS those three answers.
        grade = self.reviser.grade(lines, m)
        refused = [tuple(x) for x in grade['refused_obligations']]
        self.assertTrue(_violated_at(grade, m, 'B', 3), SAID)
        self.assertIn((1, 3, d), refused, SAID)
        self.assertFalse([v for v in grade['violations'] if v['group'] == c], SAID)
        self.assertFalse([x for x in refused if x[2] == c], SAID)
        b = next(b for b in self.reviser.brief(lines, m, target_lines={3})
                 if b.line_no == 3)
        self.assertIn('B', b.violated_groups)
        for rendered in (str(b), render_line(b, lines)):
            unknown = next(x for x in rendered.splitlines() if 'group D ' in x)
            holding = next(x for x in rendered.splitlines() if 'group C ' in x)
            self.assertIn('UNJUDGED', unknown)
            self.assertNotIn('HOLDS', unknown)
            self.assertIn('HOLDS', holding)
        with tempfile.TemporaryDirectory() as directory:
            draft = Path(directory) / 'draft.txt'
            draft.write_text('\n'.join(lines) + '\n')
            got = subprocess.run([sys.executable, str(Path(__file__).parents[1] /
                                  'lyric_harness.py'), 'brief', str(draft),
                                  '--groups=' + plan['groups'],
                                  '--returns=' + plan['returns'],
                                  '--relation=' + plan['relation']],
                                 capture_output=True, text=True, timeout=90)
        self.assertIn('UNJUDGED', got.stdout, got.stderr)
        self.assertFalse(any('group D ' in x and 'HOLDS' in x
                             for x in got.stdout.splitlines()))
        self.assertNotIn('can never ASK', got.stdout)

    def _two_place_case(self, tag, relation, declared_at):
        """-> (reviser, mandate, lines) of a drawn case under the two-place
        plan (`_TWO_PLACE_PLAN`) with the given relation. Line 2 sits in
        group A at its fifth word and in group G at its end. Drawn words
        that share no sound sit at A's four places and at G's three, so by
        the dictionary both groups fail at line 2, at two places of it,
        with line 2 the later line of one pair and the earlier line of the
        next. A draft may declare how a word is read, and the saved cases
        these tests once read did: the word at `declared_at` is a drawn
        word the lexicon reads more than one way, and its first reading is
        declared for that one place."""
        from quality import pronunciation as P
        plan = dict(_TWO_PLACE_PLAN, relation=relation)
        word, phones = _declared_reading(f'{tag}/declared')
        put = dict(zip(('1.T1', '2.T5', '5.T5', '7.endword'),
                       _apart_words(f'{tag}/a', 4)))
        put.update(zip(('1', '2', '5'), _apart_words(f'{tag}/g', 3)))
        put[declared_at] = word
        lines = _drawn_case(tag, plan, put)
        for spot, set_word in put.items():
            self.assertEqual(_reads_at(lines, spot), set_word, (spot, SAID))
        ln, _, place = declared_at.partition('.')
        lex = copy.copy(self.reviser.lex)
        lex.pronunciations = P.validate_choices([dict(
            line=lines[int(ln) - 1], token=int(place[1:]), word=word,
            phones=phones, basis='dictionary',
            source='test: the first dictionary reading')], lex)
        self.assertEqual(len(lex.pronunciations), 1)
        return Reviser(lex=lex), _plan_mandate(plan), lines

    def test_brief_reads_violations_on_both_endpoints(self):
        # Drawn (`_two_place_case`). The relation is one no two words of
        # different sound stand in (RIME_RICHE), so the rendering question
        # has both of line 2's groups violated. The declared word is line
        # 7's fifth word, a place of group C, which line 2 is not in.
        r, m, lines = self._two_place_case('revision/endpoints',
                                           'class:RIME_RICHE', '7.T5')
        # CONTROL, on the grade: each of A and G is violated at line 2 as
        # the later line of a pair and as the earlier line of another.
        grade = r.grade(lines, m)
        for label in 'AG':
            pairs = _violated_at(grade, m, label, 2)
            self.assertTrue([p for p in pairs if p[1] == 2]
                            and [p for p in pairs if p[0] == 2],
                            (label, pairs, SAID))
        b = next(b for b in r.brief(lines, m, target_lines={2},
                                    include_offers=False) if b.line_no == 2)
        self.assertIn('A', b.violated_groups)
        self.assertIn('G', b.violated_groups)
        self.assertTrue(b.slot_conflict)
        for rendered in (str(b), render_line(b, lines)):
            # The obligation line (not a finding that also names group A).
            a = next(x for x in rendered.splitlines()
                     if 'group A ' in x and 'must' in x)
            self.assertIn('VIOLATED', a)
            self.assertNotIn('HOLDS', a)

    def test_partial_menu_obeys_the_declared_relation(self):
        # Drawn (`_two_place_case`), under the plan's own relation. The
        # declared word is line 5's third word, a place no group binds.
        r, m, lines = self._two_place_case('revision/partial',
                                           'class:CONSONANCE', '5.T3')
        # CONTROL, on the grade: group A is violated at line 2.
        self.assertTrue(_violated_at(r.grade(lines, m), m, 'A', 2), SAID)
        b = next(b for b in r.brief(lines, m, target_lines={2})
                 if b.line_no == 2)
        # No per-call word lists since 2026-10-27 (D6 on #519): the pivot is
        # briefed with its groups and no search result, and the prompt
        # prints none.
        self.assertTrue(b.violated_groups)
        self.assertFalse(b.joint_conflict or b.partial_by_call)
        self.assertNotIn('ANSWERED BY ON ITS OWN', render_line(b, lines))

    def test_partial_offer_can_leave_an_existing_failure_open(self):
        # REPINNED for relation SETS: a candidate that RHYMES with line 2
        # also stands in CONSONANCE with it, so it leaves no failure to keep
        # open; a line 2 that shares no vowel or consonant with the rest
        # does. DRAWN 2026-12-10 (typed words, round 3): ~~lines = ['seed',
        # 'reap', 'road']~~ and the candidate ~~'bud'~~. Lines 1 and 3 and
        # the candidate rhyme (`_closed_rime`, by the dictionary), and line
        # 2 shares no vowel and no consonant with line 1 (`_apart_words`).
        first, third, cand = _alike_words('revision/partial open', 3,
                                          _closed_rime)
        (second,) = _apart_words('revision/partial open/apart', 1,
                                 apart_from=[first])
        lines = [first, second, third]
        m = mandate('AAA', n_lines=3, default_relation='class:CONSONANCE')
        r = self.reviser
        # CONTROL, on the grade: line 1 holds with line 3 and not with line
        # 2, and line 2 fails line 3: the failure a swap may leave open.
        self.assertTrue(_violated_at(r.grade(lines, m), m, 'A', 2), SAID)
        self.assertFalse([p for p in _violated_at(r.grade(lines, m), m, 'A', 1)
                          if 3 in p[:2]], SAID)
        kept, _ = r.declared_offer([cand], lines, m, 1, None, {0},
                                  requested_obligations={(1, 3, 0)})
        self.assertEqual(kept, [cand], SAID)
        full, _ = r.declared_offer([cand], lines, m, 1, None, {0})
        self.assertEqual(full, [], SAID)
        # It must actually answer its requested call, not merely preserve
        # the old failures. The obligation with line 2 is still violated.
        failed, _ = r.declared_offer([cand], lines, m, 1, None, {0},
                                    requested_obligations={(1, 2, 0)})
        self.assertEqual(failed, [], SAID)

    def test_kept_anchor_is_accepted_without_a_modal_disclosure(self):
        # REPINNED for relation SETS: the recorded last-bus case violated its
        # first-word place only while `class:CONSONANCE` was one exclusive
        # label; judged by membership that place holds and the case no
        # longer reaches the disclosure. Constructed instead (doctrine 94):
        # L2's violated PRIMARY place is its first word, the revision fixes
        # the end group and keeps that first word.
        # Drawn: two rhyming lines whose first words share no vowel; `before`
        # ends line 2 on a drawn word that neither rhymes nor shares a vowel
        # with line 1's end.
        def drafts(pair):
            vowel, rhyme = journal._vowel(pair[0]), CL.end_key(pair[0], 'rhyme')
            other = CL.draw_words(1, 'revision/kept/other', where=lambda w: (
                journal._vowel(w) not in (None, vowel)
                and CL.end_key(w, 'rhyme') != rhyme))[0]['word']
            return [[pair[0], f'{journal._stem(pair[1])} {other}'], list(pair)]
        before, after = drafts(_first_kept(
            'revision/kept',
            CL.draw_pairs(4 * TRIES, 'revision/kept', relation='rhyme',
                          where=_plain_two_words),
            _heads_apart, 'the first words share a vowel on some reading, '
                          'or the lexicon does not read one',
            drafts))
        m = mandate([['1.head', '2.head'], [1, 2]], n_lines=2,
                    relations={'A': 'class:ASSONANCE', 'B': 'class:RHYME'})
        v = self.reviser.verify(before, after, m, targeted={2})
        self.assertTrue(v['accepted'], v['reasons'])
        # verify() has no modal rule since 2026-10-27 (D6 on #519), so a
        # kept word needs no disclosure and no RULE 3 keys are returned.
        self.assertFalse([s for s in v['reasons'] if 'KEPT' in s or 'RULE 3' in s])
        self.assertNotIn('modal_endword_unchanged', v)

    def test_revision_can_retire_an_occurrence_reading_without_transferring_it(self):
        from quality import pronunciation as P, replay_memo as RM
        # Drawn (`_drawn_case`): a 12-line planner plan under
        # `class:CONSONANCE`, only its shape kept. Every group holds: each
        # one's places hold drawn words that rhyme (a rhyme is a consonance
        # too), so no line has anything to repair. Two drawn words the lexicon
        # reads more than one way sit at places no group binds, line 3's
        # fifth word and line 4's first, and the first reading of each is
        # declared for that one place. The rewrite puts another drawn word
        # where line 3's declared word stood, so that declaration has no
        # line left to apply to.
        plan = {'groups': '1.head,2.T2;3.T4,5,6.T2,7.headrime;4,8.T6,9.T2;'
                          '5.head,9.T6;1,2;3,6,7;8,9',
                'returns': '1,10;2,11', 'total_lines': 12,
                'relation': 'class:CONSONANCE'}
        put = {}
        for n, group in enumerate(plan['groups'].split(';')):
            spots = group.split(',')
            put.update(zip(spots, _alike_words(
                f'revision/retire/group{n}', len(spots), _closed_rime)))
        first, first_phones = _declared_reading('revision/retire/first')
        second, second_phones = _declared_reading('revision/retire/second')
        other = _apart_words('revision/retire/other', 1)[0]

        def draft(**line_3):
            return _drawn_case('revision/retire', plan,
                               {**put, '4.T1': second, **line_3}, light=True)
        before = draft(**{'3.T5': first})
        after = draft(**{'3.T5': other})
        for spot, word in {**put, '3.T5': first, '4.T1': second}.items():
            self.assertEqual(_reads_at(before, spot), word, (spot, SAID))
        self.assertEqual([n for n in range(12) if before[n] != after[n]], [2])
        self.assertNotIn(first, after[2].split())
        declared = [
            dict(line=before[2], token=5, word=first, phones=first_phones,
                 basis='dictionary', source='test: the first dictionary reading'),
            dict(line=before[3], token=1, word=second, phones=second_phones,
                 basis='dictionary', source='test: the first dictionary reading')]
        lex = copy.copy(self.reviser.lex)
        lex.pronunciations = P.validate_choices(copy.deepcopy(declared), lex)
        r = Reviser(lex=lex, rdecl=ReviseDeclaration(max_rounds=1, attempts_per_line=1,
                                                    backtrack_width=0))
        m = _plan_mandate(plan)
        # CONTROL, on the grade: the draft carries no violation and no
        # refusal, so line 3 has nothing a rewrite could repair.
        grade = r.grade(before, m)
        self.assertFalse(grade['violations'], SAID)
        self.assertFalse(grade['refused_obligations'], SAID)
        v = r.verify(before, after, m, targeted={3})
        # Line 3 has nothing to repair, so the rewrite repairs nothing and is
        # refused as such; the retirement accounting is what this test is
        # about, and it is computed on the refused verdict the same way.
        self.assertFalse(v['accepted'])
        self.assertEqual(v['reasons'], ['nothing was fixed'])
        self.assertEqual(v['layer_coverage_regressions'], [])
        retired = next(x for x in v['coverage_after']['obligations']
                       if x['id'] == 'pronunciation:1')
        self.assertEqual(retired['status'], 'not_requested')
        self.assertTrue(retired['retired'])
        self.assertFalse(retired['matching_lines'])
        # A fresh check has no revision lineage: stale declarations still
        # refuse, and the scoped verification did not mutate the caller.
        self.assertIn('pronunciation:1', r.inspect(after, m)['coverage']['refused_obligations'])
        unchanged = next(x for x in v['coverage_after']['obligations']
                         if x['id'] == 'pronunciation:2')
        self.assertEqual(unchanged['status'], 'answered')
        self.assertEqual(lex.pronunciations, declared)
        # Same word in changed context gains no guessed/transported reading:
        # the declared word stands one place later in line 3, and another
        # drawn word stands where it was.
        ambiguous = draft(**{'3.T5': other, '3.T6': first})
        self.assertEqual(ambiguous[2].split()[5], first)
        refused = r.verify(before, ambiguous, m, targeted={3})
        self.assertFalse(refused['accepted'])
        self.assertNotIn('pronunciation:1', refused['layer_coverage_regressions'])
        moved = next(x for x in refused['coverage_after']['obligations']
                     if x['id'] == 'pronunciation:1')
        self.assertTrue(moved['retired'])
        self.assertFalse(moved['matching_lines'])
        # The replay proxy must keep both its memo and revision scope. With
        # nothing on L3 to repair the loop asks nothing and keeps the draft.
        wrapped, disclose = RM.wrap(r, 'retired-pronunciation-regression', len(before))
        for _ in range(2):
            result = revise_loop(wrapped, before, m,
                                 propose=lambda b, *args: after[2] if b.line_no == 3 else None)
            self.assertEqual(result.lines, before)
            self.assertTrue(result.coverage_certified)
        self.assertGreater(disclose.record().get('memo_hit', 0), 0)
        self.assertIn('pronunciation:1', wrapped.inspect(after, m)['coverage']['refused_obligations'])

    def test_empty_pivot_menu_does_not_suppress_verified_partial_repair(self):
        # M-256: a bounded conjunction is guidance, not proof that a
        # single-line repair cannot help. Keep the actual grader/verifier.
        from lyric_harness import Declaration
        # Drawn (`_pivot_draft`): four lines that rhyme nowhere, of one
        # song when the draw finds such a run, and a repair for line 3
        # whose end word rhymes with line 2's alone.
        lines, repair, _ = _pivot_draft()
        m = mandate([[1, 3], [2, 3], [4, 3]], n_lines=4,
                    default_relation='class:RHYME')
        r = Reviser(decl=Declaration(admit=('RHYME', 'RIME_RICHE')),
                    rdecl=ReviseDeclaration(max_rounds=1,
                    attempts_per_line=1, backtrack_width=1, modal_exclusion=0))
        repaired = list(lines)
        repaired[2] = repair
        self.assertTrue(r.verify(lines, repaired, m, targeted={3})['accepted'])
        # No bounded search runs for a brief since 2026-10-27 (D6 on #519),
        # so nothing marks the pivot as a joint conflict.
        self.assertFalse(next(b for b in r.brief(lines, m)
                              if b.line_no == 3).joint_conflict)
        for decline in (True, False):
            asked = []
            def group(g):
                return None if decline else [lines[n - 1] for n in g.members]
            def line(b, draft, attempt, reasons=None, whole=()):
                asked.append(b.line_no)
                return repaired[2] if b.line_no == 3 else None
            with self.subTest(decline=decline):
                result = revise_loop(r, lines, m, propose=line, propose_group=group)
                self.assertIn(3, asked)
                self.assertEqual(result.lines, repaired)
                records = [a for rd in result.rounds for a in rd.attempts
                           if a.line_no == 3]
                self.assertEqual([(a.tier, a.accepted) for a in records],
                                 [(1, True)])
                self.assertTrue(records[0].asked)
                # A partial repair must not be promoted to finished.
                self.assertNotEqual(result.stop_reason, 'success')

    def test_backtrack_obligations_follow_token_occurrence_not_spelling(self):
        # DRAWN 2026-12-10 (typed words, round 3): ~~['cat cat', 'bat',
        # 'dog', 'hat']~~. Line 1 is one drawn word written twice; lines 2
        # and 4 rhyme with it and line 3 shares no sound with it, as before.
        word, second, fourth = _alike_words('revision/token occurrence', 3,
                                            _closed_rime)
        (third,) = _apart_words('revision/token occurrence/apart', 1,
                                apart_from=[word])
        lines = [f'{word} {word}', second, third, fourth]
        for outside, expected in [('1.head', []), ('1.T2', [third]),
                                  ('1.endword', [third]),
                                  ('1.line', [third])]:
            m = mandate([[1, 2], [outside, 3]], n_lines=4,
                        default_relation='class:RHYME')
            with self.subTest(outside=outside):
                calls, returns = _anchor_obligations(self.reviser, m, lines,
                                                     1, 2, rewriting_label='A')
                self.assertEqual(calls, expected)
                self.assertEqual(returns, [])

    def test_round24_l19_verdict_is_independent_of_unrelated_l7_edit(self):
        # Drawn (`_drawn_case`): a 22-line planner plan that names a schema
        # for every group, only its shape kept. Groups G, H and N bind
        # lines 16 to 19 and are graded alone. N binds three line ends
        # under cluster consonance: line 16 ends on a drawn word the
        # lexicon reads more than one way and line 19 on a drawn word that
        # closes like one of its LATER readings only
        # (`_later_reading_pair`). G binds line 17's second word, a drawn
        # string no dictionary reads. Group B binds the seventh words of
        # lines 6 and 7, far from all three: two drawn words on different
        # vowels before the edit, two that rhyme after it, so the edit to
        # line 7 (and to line 10, which repeats it) is a real repair of B.
        plan = {'groups': ('1.T7,2.T3,3.T7;6.T7,7.T7;5,7.T2;'
                           '11.T6,12.T2,15.T6;12.T6,14.head;13.T2,15.head;'
                           '16.T7,17.T2,19.T5;16.T5,18.T2,19.head;'
                           '21.T7,22.T5;21.T2,22;1,2,3;6,7;11,12,15;16,17,19'),
                'returns': '5,8;6,9;7,10', 'total_lines': 22,
                'relations': {
                    'A': 'schema:internal rhyme', 'B': 'schema:family rhyme',
                    'C': 'schema:analysed rhyme', 'D': 'schema:perfect rhyme',
                    'E': 'schema:pantun ABAB', 'F': 'schema:internal rhyme',
                    'G': 'schema:consonance', 'H': 'schema:anaphora',
                    'I': 'schema:pararhyme',
                    'J': 'schema:cluster consonance / skothending span',
                    'K': 'schema:pantun ABAB', 'L': 'schema:light rhyme',
                    'M': 'schema:monorhyme / leash',
                    'N': 'schema:cluster consonance / skothending span'}}
        m = _plan_mandate(plan)
        b, g, n = (m.labels.index(label) for label in 'BGN')
        groups = {m.labels.index(label) for label in ('G', 'H', 'N')}
        word, partner, later = _later_reading_pair('revision/round24/many',
                                                   self.reviser.lex)
        unread = CL.nonword('revision/round24/unread')
        call, answer = _alike_words('revision/round24/rhyme', 2, _closed_rime)
        off = next(w for w in _apart_words('revision/round24/apart', 3)
                   if journal._vowel(w) != journal._vowel(call))
        put = {'16': word, '19': partner, '6.T7': call, '7.T7': off}
        drafts = [_drawn_case('revision/round24', plan,
                              {**put, '17.T2': unread, **edit}, words=8)
                  for edit in ({}, {'7.T7': answer})]
        for spot, placed in put.items():
            self.assertEqual(_reads_at(drafts[0], spot), placed, (spot, SAID))
        self.assertEqual(_reads_at(drafts[1], '7.T7'), answer, SAID)
        self.assertEqual(drafts[0][16].split()[1], unread)
        self.assertEqual({k + 1 for k in range(22) if drafts[0][k] != drafts[1][k]},
                         {7, 10})
        # CONTROL: the edit is a real one. Graded alone, B is violated
        # before it and holds after it.
        own = [self.reviser.grade(lines, m, _only_groups={b})
               for lines in drafts]
        self.assertEqual(_violated_at(own[0], m, 'B', 7), [(6, 7)], SAID)
        self.assertFalse(_violated_at(own[1], m, 'B', 7), SAID)
        readings = [self.reviser.grade(lines, m, _only_groups=groups)
                    for lines in drafts]
        for key in ('verdicts', 'violations', 'refused_obligations',
                    'pairs_mandated', 'pairs_judged', 'pairs_refused'):
            self.assertEqual(readings[0][key], readings[1][key], key)
        # THE ANY-READING RULE (CLAUDE.md standing rule 5): the pair of
        # lines 16 and 19 is judged under each whole reading. It holds under
        # a later reading of line 16's word, and the verdict names that
        # reading; it is not refused. (The saved case pinned two words and
        # their readings.)
        held = [v for v in readings[0]['verdicts']
                if tuple(v['lines']) == (16, 19) and v['label'] == 'N']
        self.assertEqual(len(held), 1, SAID)
        self.assertIsNone(held[0]['why'], SAID)
        self.assertEqual(set(held[0].get('readings') or ()),
                         {plan['relations']['N']}, SAID)
        named = held[0]['readings'][plan['relations']['N']]
        self.assertEqual(len(named), 1, (named, SAID))
        self.assertIn(named[0], [f'{word} = {reading}' for reading in later],
                      SAID)
        refused = [tuple(r) for r in readings[0]['refused_obligations']]
        self.assertNotIn((16, 19, n), refused)
        # A pair that cannot be judged is refused, never passed: G's two
        # pairs with the unread word.
        self.assertEqual([r for r in refused if r[2] == g],
                         [(16, 17, g), (17, 19, g)], SAID)
        self.assertGreater(readings[0]['pairs_refused'], 0)

    def test_unreadable_numeral_carries_no_band_obligation(self):
        # The prominence band [2, 7] and its BAND_UNJUDGED refusal are
        # deleted (owner ruling 2026-10-01, CLAUDE.md standing rule 5), so a
        # numeral no reader can count leaves no band question open: the loop
        # asks nothing about it and certifies. (Was
        # test_band_refusal_is_not_repair_or_completion: `prominence:L1`
        # regressed, the loop stopped no_progress with L1 unjudged.)
        r = self.reviser
        result = r.verify([LONG, CLEAN[1]], [_numbered(FILL), CLEAN[1]],
                          self.m, targeted={1})
        self.assertFalse(result['accepted'])
        self.assertFalse(any(x.startswith(('density:', 'prominence:'))
                             for x in result['layer_coverage_regressions']))
        stopped = revise_loop(r, [_numeral(CLEAN[0]), CLEAN[1]], self.m)
        self.assertTrue(stopped.coverage_certified)
        self.assertEqual(stopped.stop_reason, 'success')
        self.assertFalse(stopped.unresolved_unjudged)
        self.assertFalse(any(f.code in ('BAND_UNJUDGED', 'PROMINENCE_OUT_OF_BAND')
                             for f in stopped.findings))
        self.assertTrue(r.inspect(CLEAN, self.m)['coverage']['certified'])

    def test_a_finding_cleared_by_an_unread_word_is_not_a_repair(self):
        # Fix pass, 2026-12-07 (Boris's three routes of 5 Dec, R2's r01): a
        # finding that goes because the new wording holds a word the reader
        # cannot read (a numeral) was not repaired; the reader stopped
        # judging the word that carried it.
        # ~~The draft was FUNCTION_WORD_HEAVY~~ (3PO's review of #1066: #1063
        # removes that flag): the witness is the sentencehood note
        # STACKED_LINE. Drawn: a word that, repeated five times and then
        # comma-spliced to CLEAN[0]'s end word, makes a stacked line (the
        # first drawn word that does, each one passed over printed). The
        # sentencehood reader counts letter tokens only, so a numeral is a
        # hole in the line, never a word. The control repairs the same line
        # with CLEAN[0] itself, every word of which reads.
        r = self.reviser
        end = _end(CLEAN[0])

        def stacked(line):
            found = r.inspect([line, CLEAN[1]], self.m)
            return 'STACKED_LINE' in {
                f.code for f in found['per_line'].get(1, ())}
        word = None
        for n, w in enumerate(CL.draw_words(TRIES, 'revision/stack')):
            if stacked(f"{' '.join([w['word']] * 5)}, {end}"):
                word = w['word']
                break
            print(f'revision/stack: passed over drawn word {n}: its stack is '
                  f'not a STACKED_LINE ({SAID})', file=sys.stderr)
        self.assertIsNotNone(word, f'no drawn word makes a stacked line ({SAID})')

        def cleared(before, after):
            return {code for _, code in r.verify(
                before, after, self.m, targeted={1}).get('cleared_by_unread', ())}

        # The control: a readable repair counts as fixed.
        before = [f"{' '.join([word] * 5)}, {end}", CLEAN[1]]
        repaired = r.verify(before, list(CLEAN), self.m, targeted={1})
        self.assertTrue(repaired['accepted'], repaired['reasons'])
        self.assertIn('STACKED_LINE', {code for _, code in repaired['fixed']})
        self.assertFalse(repaired.get('cleared_by_unread'))
        # A numeral where the line had none: not a repair.
        numbered = r.verify(before, [f'{word} 123 {end}', CLEAN[1]], self.m,
                            targeted={1})
        self.assertFalse(numbered['accepted'], numbered['reasons'])
        self.assertIn('STACKED_LINE', {code for _, code in
                                       numbered.get('cleared_by_unread', ())})
        self.assertIn('cannot read', ' '.join(numbered['reasons']))
        # 3PO's paired case: the line ALREADY holds an unread numeral, so its
        # line number is unread before and after. Replacing that numeral by
        # another, or adding a second one, is still new wording the reader
        # cannot read, and the note it clears is not repaired.
        held = [f"{' '.join([word] * 5)} 456, {end}", CLEAN[1]]
        self.assertTrue(stacked(held[0]), 'a numeral in the stack keeps it stacked')
        self.assertIn('STACKED_LINE', cleared(held, [f'{word} 789 {end}', CLEAN[1]]))
        self.assertIn('STACKED_LINE', cleared(held, [f'{word} 456 789 {end}', CLEAN[1]]))

    def test_named_relation_briefs_offer_no_words(self):
        # No system word list under any named relation (2026-10-27, D6 on
        # #519): the brief states the rule and offers nothing to pick from.
        lines = [CLEAN[0], OFF]
        for relation in ['class:CONSONANCE', 'class:ASSONANCE', 'type:masculine rhyme']:
            with self.subTest(relation=relation):
                m = mandate('AA', n_lines=2, default_relation=relation)
                b = next(b for b in self.reviser.brief(lines, m) if b.line_no == 2)
                self.assertTrue(b.violated_groups, relation)
                self.assertFalse(b.candidates or b.forbidden_modal
                                 or b.field_computed, relation)

    def test_candidate_projection_keeps_exact_selected_verdicts(self):
        from unittest.mock import patch
        from quality import relations
        lines = [*CLEAN, *CL.lines(2, 'revision/projection', where=_PLAIN)]
        # The second trial opens line 1 with line 2's own first word.
        other = f'{CLEAN[1].split()[0]} {CLEAN[0].split(None, 1)[1]}'
        m = mandate([['1.head', '2.head'], [3, 4]], n_lines=4,
                    relations={'A': 'schema:anaphora', 'B': 'schema:perfect rhyme'})
        broken = []
        for first in [lines[0], other]:
            trial = [first, *lines[1:]]
            full = self.reviser.grade(trial, m)
            broken.append([v for v in full['violations'] if v['group'] == 0])
            # Every graded pair is judged against the whole vocabulary, but a
            # selected grade asks it only about the selected group's pairs
            # (never a whole-song enumeration); its rows must agree with the
            # full grade's.
            with patch.object(relations, 'line_pairs_for', wraps=relations.line_pairs_for) as enumeration:
                partial = self.reviser.grade(trial, m, _only_groups={0})
            asked = {tuple(p) for c in enumeration.call_args_list
                     for p in (c.kwargs.get('requested_pairs') or ())}
            self.assertTrue(all(c.kwargs.get('requested_pairs') is not None
                                for c in enumeration.call_args_list))
            self.assertLessEqual(asked, {(1, 2)})
            for key in ['verdicts', 'violations']:
                self.assertEqual(partial[key], [v for v in full[key] if v['group'] == 0])
            self.assertEqual(partial['refused_obligations'],
                             [row for row in full['refused_obligations'] if row[2] == 0])
        # The pair opens on two words (CLEAN's own premise), so the first
        # trial breaks the anaphora and the second holds it: the violations
        # compared above are not two empty lists.
        self.assertTrue(broken[0], SAID)
        self.assertFalse(broken[1], SAID)

    def test_per_slot_offer_preserves_existing_other_slot_failures(self):
        r = self.reviser
        # Rows of two drawn words (`_slot_words`): the first word is the slot
        # the mandate binds, the second the line's end word.
        w = _slot_words()
        lines = [f'{w.opener} {w.end_1}', f'{w.call} {w.end_2}', f'{w.open_3} {w.end_3}']
        m = mandate([['1.T1', '2.T1'], [1, 3]], n_lines=3, default_relation='class:RHYME')
        before = r.grade(lines, m)
        after = r.grade([f'{w.answer} {w.end_1}', *lines[1:]], m)
        self.assertEqual({v['group'] for v in before['violations']}, {0, 1}, SAID)
        self.assertEqual({v['group'] for v in after['violations']}, {1}, SAID)
        self.assertFalse(before['refusals'] or after['refusals'])
        self.assertEqual(r.declared_offer([w.answer, w.stray], lines, m, 1, m.slot_of(0, 1), [0]),
                         ([w.answer], [w.stray]))

        # The scalar/mosaic comparator still rechecks collateral obligations:
        # a previously satisfied different demand may not become a violation.
        lines = [f'{w.opener} {w.end_1}', f'{w.call} {w.end_2}', f'{w.framed} {w.end_3}']
        m = mandate([['1.T1', '2.T1'], ['1.T1', '3.T1']], n_lines=3,
                    relations={'A': 'class:RHYME', 'B': 'class:CONSONANCE'})
        before = r.grade(lines, m)
        after = r.grade([f'{w.answer} {w.end_1}', *lines[1:]], m)
        self.assertEqual({v['group'] for v in before['violations']}, {0}, SAID)
        self.assertEqual({v['group'] for v in after['violations']}, {1}, SAID)
        self.assertEqual(r.declared_offer([w.answer], lines, m, 1, m.slot_of(0, 1), [0]),
                         ([], [w.answer]))

        # Existing uncertainty is retained rather than advertised as a pass:
        # line 1 ends on a string no dictionary reads, so its end pair with
        # line 3 is refused before the swap and after it.
        lines = [f'{w.opener} {w.unread}', f'{w.call} {w.end_2}', f'{w.open_3} {w.end_3}']
        m = mandate([['1.T1', '2.T1'], [1, 3]], n_lines=3, default_relation='class:RHYME')
        before = r.grade(lines, m)
        after = r.grade([f'{w.answer} {w.unread}', *lines[1:]], m)
        self.assertTrue(before['refusals'])
        self.assertEqual(before['refused_obligations'], after['refused_obligations'])
        self.assertEqual(r.declared_offer([w.answer], lines, m, 1, m.slot_of(0, 1), [0]),
                         ([w.answer], []))

    def test_requested_pair_grading_matches_full_stream_answers(self):
        from unittest.mock import patch
        from quality import relations
        # Any readable lines serve: each case compares two grades of one
        # draft. The first is a drawn rhyming pair and a third drawn line,
        # the second three drawn lines (the third is the same line in both).
        def read(line):
            return _PLAIN(line) and CL.readable(line)
        pair = CL.draw_pairs(1, 'revision/requested', relation='rhyme', where=read)[0]
        rest = CL.lines(3, 'revision/requested/rest', where=read)
        cases = [
            ([*pair, rest[2]], 'schema:perfect rhyme'),
            (list(rest), ''),
        ]
        lpf = relations.line_pairs_for
        wvp = relations.whole_vocabulary_pairs
        for lines, relation in cases:
            m = mandate([[1, 2]], n_lines=3, default_relation=relation)
            with patch.object(relations, 'line_pairs_for', wraps=lpf) as pair_query, \
                    patch.object(relations, 'whole_vocabulary_pairs', wraps=wvp) as fan_query:
                projected = self.reviser.grade(lines, m, sections=['verse'] * 3)
            calls = pair_query.call_args_list if relation else fan_query.call_args_list
            self.assertTrue(calls, relation)
            self.assertTrue(all(call.kwargs.get('requested_pairs') == {(1, 2)} for call in calls))
            def full_pairs(*args, **kwargs):
                kwargs.pop('requested_pairs', None)
                return lpf(*args, **kwargs)
            def full_fan(*args, **kwargs):
                kwargs.pop('requested_pairs', None)
                return wvp(*args, **kwargs)
            with patch.object(relations, 'line_pairs_for', side_effect=full_pairs), \
                    patch.object(relations, 'whole_vocabulary_pairs', side_effect=full_fan):
                complete = self.reviser.grade(lines, m, sections=['verse'] * 3)
            self.assertEqual(projected, complete, relation)

    def test_failed_requested_offer_does_not_evaluate_collateral_fan(self):
        from unittest.mock import patch
        r = self.reviser
        # Rows of two drawn words (`_slot_words`). The two candidates are a
        # drawn word on another vowel than line 2's slot word (a definite
        # failure) and a drawn string no dictionary reads (uncertainty).
        w = _slot_words()
        lines = [f'{w.opener} {w.end_1}', f'{w.call} {w.end_2}', f'{w.open_3} {w.end_3}']
        m = mandate([['1.T1', '2.T1'], [1, 3]], n_lines=3,
                    relations={'A': 'class:RHYME'})
        actual_grade = r.grade
        measured = [actual_grade([f'{word} {w.end_1}', *lines[1:]], m, _only_groups={0})
                    for word in [w.stray, w.unread]]
        self.assertTrue(measured[0]['violations'], SAID)
        self.assertTrue(measured[1]['refused_obligations'], SAID)
        # Both definite failure and actual uncertainty stop before the
        # unrelated default group's 77-schema fan is entered.
        with patch.object(r, 'grade', wraps=actual_grade) as graded:
            self.assertEqual(r.declared_offer([w.stray, w.unread], lines, m, 1,
                                             m.slot_of(0, 1), [0]),
                             ([], [w.stray, w.unread]))
        self.assertEqual(len(graded.call_args_list), 2)
        self.assertTrue(all(call.kwargs['_only_groups'] == {0}
                            for call in graded.call_args_list))

    def test_requested_first_offer_matches_complete_grade_oracle(self):
        from quality.loop import swap_at_slot
        r = self.reviser
        # Rows of two drawn words (`_slot_words`). The third case ends
        # lines 1 and 3 on the drawn pair that rhymes on a second reading
        # alone (`_one_working_reading`), and the first case offers that
        # pair's two-reading word as a candidate, beside a repeated
        # candidate and a string no dictionary reads. The expectation is
        # the oracle's below, whatever the words are.
        w = _slot_words()
        two_ways, its_partner = (_end(line).lower() for line in _one_working_reading())
        cases = [
            ([f'{w.opener} {w.end_1}', f'{w.call} {w.end_2}', f'{w.open_3} {w.end_3}'],
             'class:RHYME',
             [w.answer, w.stray, two_ways, w.answer, w.unread]),
            ([f'{w.opener} {w.end_1}', f'{w.call} {w.end_2}', f'{w.framed} {w.end_3}'],
             'class:CONSONANCE',
             [w.stray, w.answer, w.opener]),
            ([f'{w.opener} {two_ways}', f'{w.call} {w.end_2}', f'{w.open_3} {its_partner}'],
             'class:RHYME',
             [w.stray, w.answer, w.opener]),
        ]
        def failures(grade):
            return {(min(v['lines']), max(v['lines']), v['group'])
                    for v in grade['violations']}
        for case, (lines, collateral, words) in enumerate(cases):
            m = mandate([['1.T1', '2.T1'],
                         ['1.T1', '3.T1'] if collateral == 'class:CONSONANCE' else [1, 3]],
                        n_lines=3, relations={'A': 'class:RHYME', 'B': collateral})
            before = r.grade(lines, m)
            before_bad = failures(before)
            before_unknown = set(map(tuple, before['refused_obligations']))
            for limit in [None, 1]:
                expected = ([], [])
                for word in dict.fromkeys(words):
                    trial = [swap_at_slot(lines[0], m.slot_of(0, 1), word, lex=r.lex), *lines[1:]]
                    # The oracle asks the whole mandate, with no group
                    # projection or early rejection, for every candidate.
                    after = r.grade(trial, m)
                    bad = failures(after)
                    unknown = set(map(tuple, after['refused_obligations']))
                    blocked = (any(k == 0 and 1 in (i, j) for i, j, k in bad | unknown)
                               or bool(bad - before_bad) or bool(unknown - before_unknown))
                    expected[1 if blocked else 0].append(word)
                    if limit is not None and len(expected[0]) >= limit:
                        break
                with self.subTest(case=case, limit=limit):
                    self.assertEqual(r.declared_offer(words, lines, m, 1, m.slot_of(0, 1),
                                                     [0], limit=limit), expected)

    def test_default_fan_keeps_real_unknown_out_of_verdicts(self):
        # A REAL unknown: FLAGGED ends on a drawn word no dictionary reads
        # (`CL.nonword`), so its mandated pair is refused, never judged.
        # ~~one sonnet's end-word pair~~ was this case, with another
        # sonnet's pair for the second half and a third's for a
        # resolved reading, until 2026-12-08: the owner's ruling that no
        # check reads one work's text deleted the battery's reader. The
        # third pair's half is not carried over; the any-reading rule is held
        # where the reader is tested.
        m = mandate('AA', n_lines=2)
        result = self.reviser.grade([FLAGGED, CLEAN[1]], m)
        self.assertIn((1, 2, 0), [tuple(x) for x in result['refused_obligations']])
        for key in ['verdicts', 'violations']:
            self.assertFalse(any(tuple(v['lines']) == (1, 2)
                                 for v in result[key]), key)
        # A group binds its end words (`MISSING.md` M-317): the same unread
        # word inside the line, not at its end, holds nothing open.
        result = self.reviser.grade([f'{UNREAD} {CLEAN[0]}', CLEAN[1]], m)
        self.assertNotIn((1, 2, 0), [tuple(x) for x in result['refused_obligations']])

    def test_assessment_retains_findings_without_candidate_search(self):
        from unittest.mock import patch
        from dataclasses import asdict
        lines = [CLEAN[0], OFF]
        m = mandate('AA', n_lines=2, default_relation='class:CONSONANCE')
        with patch.object(self.reviser, 'declared_offer', side_effect=AssertionError('unused menu')):
            assessed = self.reviser.brief(lines, m, include_offers=False)
        full = self.reviser.brief(lines, m)
        self.assertEqual([(b.line_no, b.findings, b.must_answer, b.return_members)
                          for b in assessed],
                         [(b.line_no, b.findings, b.must_answer, b.return_members)
                          for b in full])
        self.assertTrue(all(not b.offers_requested for b in assessed))
        selected = self.reviser.brief(lines, m, target_lines={2})
        self.assertEqual([asdict(b) for b in selected],
                         [asdict(b) for b in full if b.line_no == 2])

    def test_loop_materializes_only_imminent_writer_brief(self):
        from unittest.mock import patch
        class QuestionObserved(Exception):
            pass
        seen = []
        def writer(brief, lines, attempt, reasons=None, whole=()):
            seen.append(brief)
            self.assertTrue(brief.offers_requested)
            raise QuestionObserved()
        with patch.object(self.reviser, 'brief', wraps=self.reviser.brief) as calls:
            with self.assertRaises(QuestionObserved):
                revise_loop(self.reviser, [FLAGGED, CLEAN[1]], self.m, propose=writer)
        self.assertEqual(len(seen), 1)
        actual = [c for c in calls.call_args_list if c.kwargs.get('include_offers', True)]
        self.assertEqual(len(actual), 1)
        self.assertEqual(actual[0].kwargs['target_lines'], {seen[0].line_no})

    def test_zero_writer_budgets_skip_offers_with_full_verdict_parity(self):
        from unittest.mock import patch
        r = Reviser(rdecl=ReviseDeclaration(max_rounds=1, attempts_per_line=0, backtrack_width=0))
        lines = [CLEAN[0], OFF]
        m = mandate('AA', n_lines=2, default_relation='class:ASSONANCE')
        original = r.brief
        with patch.object(r, 'declared_offer', side_effect=AssertionError('unconsumed menu')), \
                patch.object(r, 'brief', wraps=original) as calls:
            result = revise_loop(r, lines, m,
                                 propose=lambda *args: self.fail('zero-budget line writer called'),
                                 propose_group=lambda *args: self.fail('zero-budget group writer called'))
        self.assertTrue(result.unresolved)
        self.assertTrue(all(c.kwargs.get('include_offers') is False for c in calls.call_args_list))
        self.assertTrue(all(not a.asked and a.tried == 0 for rr in result.rounds for a in rr.attempts))
        self.assertTrue(all('NOT ASKED' in a.reason for rr in result.rounds for a in rr.attempts))
        def full_menu(*args, **kwargs):
            kwargs['include_offers'] = True
            return original(*args, **kwargs)
        with patch.object(r, 'brief', side_effect=full_menu):
            baseline = revise_loop(r, lines, m)
        for key in ['stop_reason', 'lines', 'coverage', 'findings', 'whole']:
            self.assertEqual(getattr(result, key), getattr(baseline, key), key)
        self.assertEqual([(b.line_no, b.findings) for b in result.unresolved],
                         [(b.line_no, b.findings) for b in baseline.unresolved])

    def test_zero_line_budget_keeps_nonzero_backtrack_offer(self):
        from unittest.mock import patch
        class BacktrackReached(Exception):
            pass
        r = Reviser(rdecl=ReviseDeclaration(max_rounds=1, attempts_per_line=0, backtrack_width=1))
        def group_path(reviser, brief, *args, **kwargs):
            self.assertTrue(brief.offers_requested)
            raise BacktrackReached()
        with patch('quality.loop._try_tier2', side_effect=group_path), \
                patch.object(r, 'brief', wraps=r.brief) as calls:
            with self.assertRaises(BacktrackReached):
                revise_loop(r, [CLEAN[0], OFF],
                            mandate('AA', n_lines=2, default_relation='class:ASSONANCE'),
                            propose_group=lambda *args: None)
        self.assertTrue(any(c.kwargs.get('include_offers', True) for c in calls.call_args_list))

    def test_replay_memo_distinguishes_assessment_and_exact_questions(self):
        from quality.replay_memo import MemoReviser
        slot = {'store': {}, 'cap': 16,
                'tally': {'hit': 0, 'miss': 0, 'bypass': 0, 'overflow': 0}}
        memo = MemoReviser(self.reviser, slot)
        lines = [FLAGGED, CLEAN[1]]
        assessed = memo.brief(lines, self.m, include_offers=False)
        target = assessed[0].line_no
        full = memo.brief(lines, self.m, target_lines={target})
        self.assertEqual([b.line_no for b in full], [target])
        self.assertTrue(full[0].offers_requested)
        self.assertTrue(all(not b.offers_requested for b in assessed))
        again = memo.brief(lines, self.m, target_lines={target})
        self.assertEqual(again, full)
        self.assertEqual(slot['tally']['miss'], 2)
        self.assertEqual(slot['tally']['hit'], 1)

    def test_recovery_does_not_turn_equal_words_into_equal_lines(self):
        one, two = CL.lines(2, 'revision/equal-ends',
                            where=lambda l: _settled(l) and CL.readable(l))
        lines = [one, f'{journal._stem(two)} {_end(one)}']
        self.assertNotEqual(*lines, SAID)
        r = recover(lines, raw_lines=['[VERSE]'] + lines, placements=['end'])
        self.assertEqual(r['mandate_spelling']['--returns='], '')
        # A word may rhyme with itself (owner's ruling, 2026-11-20): the
        # equal end words are read as identical rhyme and join `groups`.
        self.assertEqual(r.how['repeated_end_words'][0], 'derived')
        self.assertEqual(r['mandate_spelling']['--groups='], '1,2')
        r = recover([CLEAN[0]] * 2, raw_lines=['[CHORUS]'] + [CLEAN[0]] * 2, placements=['end'])
        self.assertEqual(r['mandate_spelling']['--returns='], '1,2')
        m = mandate([[1, 2]], n_lines=2, returns=[[1, 2]])
        self.assertFalse(m.returns_check([CLEAN[0]] * 2))

    def test_recovery_accounts_for_unmarked_prefix(self):
        r = recover(CLEAN, raw_lines=[CLEAN[0], '[CHORUS]', CLEAN[1]], placements=['end'])
        self.assertEqual(sum(s['lines'] for s in r['sections']), len(CLEAN))
        self.assertEqual(r.how['sections'][0], 'REFUSED')
        self.assertIsNone(r['sections'][0]['name'])

    def test_targets_are_exact_and_nonempty(self):
        before = [CLEAN[0], f"{journal._stem(CLEAN[0])} {CL.nonword('revision/unread/2')}"]
        after = CLEAN
        self.assertTrue(self.reviser.verify(before, after, self.m, targeted={2})['accepted'])
        self.assertTrue(self.reviser.verify(before, after, self.m, targeted={1, 2})['accepted'])
        for targets in [set(), {1}, {2, 99}, {True, 2}]:
            self.assertFalse(self.reviser.verify(before, after, self.m, targeted=targets)['accepted'], targets)

    def test_group_answers_consume_every_row(self):
        # DRAWN 2026-12-10 (typed words, round 3): the reply rows ~~'outside
        # one' ... 'first', 'correction', 'second'~~ are seven drawn lines.
        rows = CL.lines(7, 'revision/group reply rows',
                        where=CL.filter_from(plain=True))
        if len(set(rows)) != 7:
            raise AssertionError(f'PREMISE: seven different drawn rows ({SAID})')
        out1, out2, in1, in2, first, second, other = rows
        for parse in [parse_group, parse_batch]:
            self.assertIsNone(parse(f'L1: {out1}\nL2: {out2}\n```\nL1: {in1}\nL2: {in2}\n```', (1, 2)))
            self.assertIsNone(parse(f'L1: {first}\n{other}\nL2: {second}', (1, 2)))
            self.assertIsNone(parse(f'L1: {first}\nL1: {other}\nL2: {second}', (1, 2)))
            self.assertIsNotNone(parse(f'```\nL2: {second}\nL1: {first}\n```', (1, 2)))
        self.assertEqual(parse_group(f'L2: {second}\nL1: {first}', (1, 2)), (first, second))

    def test_return_closure_from_actual_mandate_preserves_unrelated_line(self):
        before = [FLAGGED, FLAGGED, CLEAN[1]]
        for groups in [[[1, 2, 3]], [[1, 2, 3], [1, 2]], [[1, 3]]]:
            with self.subTest(groups=groups):
                m = mandate(groups, n_lines=3, returns=[[1, 2]], default_relation='class:ASSONANCE')
                r = Reviser(rdecl=ReviseDeclaration(max_rounds=1, attempts_per_line=1))
                b = next(b for b in r.brief(before, m) if b.line_no == 1)
                self.assertEqual(b.return_members, (1, 2))
                prompt = render_line(b, before)
                self.assertIn('applies your one answer to L1, L2', prompt)
                result = revise_loop(r, before, m, propose=lambda *args: CLEAN[0])
                self.assertEqual(result.lines, [CLEAN[0], CLEAN[0], CLEAN[1]])
                self.assertFalse(m.returns_check(result.lines))
                self.assertFalse(r.grade(result.lines, m)['violations'])

    def test_atomic_group_attempts_keep_feedback_and_count_declines(self):
        # DRAWN 2026-12-10 (typed words, round 3): ~~"old", "other"~~ and the
        # malformed reply ~~"wrong length"~~ are drawn lines.
        old, other, wrong = CL.lines(3, 'revision/atomic group attempts',
                                     where=CL.filter_from(plain=True))
        if len({old, other, wrong}) != 3:
            raise AssertionError(f'PREMISE: three different drawn lines ({SAID})')
        lines = [old, old, other]
        m = mandate([[1, 3], [1, 2]], n_lines=3, returns=[[1, 2]])
        b = SimpleNamespace(line_no=1, text=old, findings=(), round_no=2,
                            must_answer=[("A", [1, 3], [(3, other)]),
                                         ("B", [1, 2], [(2, old)])])
        class Search:
            def verify(self, *args, **kwargs):
                return {"accepted": False, "reasons": ["nothing was fixed"]}
        class Writer:
            def __init__(self): self.seen, self.records = [], []
            def __call__(self, g):
                self.seen.append(g)
                if len(self.seen) == 1: return [wrong]
                if len(self.seen) == 2: return [lines[n - 1] for n in g.members]
                return None
            def prior(self, members, round_no): return (tuple(members), round_no)
            def record(self, *args): self.records.append(args)
        writer = Writer()
        result, after = _try_tier2(Search(), b, lines, m,
                                  ReviseDeclaration(backtrack_width=2),
                                  None, None, None, None, writer)
        self.assertEqual([g.attempt for g in writer.seen], [0, 1, 2, 3])
        self.assertTrue(all({1, 2} <= set(g.members) for g in writer.seen))
        self.assertIn("proposer returned 1", writer.seen[1].reasons[0])
        self.assertEqual(writer.seen[2].reasons, ("nothing was fixed",))
        self.assertTrue(all(g.prior == (tuple(g.members), 2) for g in writer.seen))
        self.assertEqual(len(writer.records), 1)
        self.assertEqual(result.tried, 2)
        self.assertNotIn("NOT ASKED", result.reason)
        self.assertFalse(result.accepted)
        self.assertEqual(after, lines)
        declined, _ = _try_tier2(Search(), b, lines, m,
                                 ReviseDeclaration(backtrack_width=1),
                                 None, None, None, None, lambda g: None)
        self.assertNotIn("NOT ASKED", declined.reason)
        self.assertEqual(declined.tried, 0)

    def test_declared_returns_cannot_require_variation_of_fixed_openings(self):
        # REPINNED 2026-11-22 (owner's ruling): the same-first-word and
        # word-variety checks are removed. ~~A declared return turns
        # ANAPHORA_OVERLOAD and LEXICAL_MONOTONY into their *_DECLARED notes,
        # and unrequired repetition still flags both~~ — now no draft, with
        # or without a declared return, is charged for repeating its openings
        # or its words; none of the five codes is emitted.
        gone = {'ANAPHORA_OVERLOAD', 'ANAPHORA_DECLARED', 'LEXICAL_MONOTONY',
                'LEXICAL_REPETITION_DECLARED', 'MATTR_WINDOW_UNCALIBRATED'}

        def emitted(found):
            return {f.code for f in found['whole']} | {
                f.code for rows in found['per_line'].values() for f in rows}
        for n in [2, 12]:
            lines = [CLEAN[0]] * n
            m = mandate([list(range(1, n + 1))], n_lines=n, returns=[list(range(1, n + 1))])
            self.assertFalse(emitted(self.reviser.inspect(lines, m)) & gone)
        unrequired = self.reviser.inspect([CLEAN[0]] * 12, mandate([[1, 2]], n_lines=12))
        self.assertFalse(emitted(unrequired) & gone)
        low = [_low(FILL)] * 2
        poor = self.reviser.inspect(low, mandate([], n_lines=2, returns=[[1, 2]]))
        self.assertFalse(emitted(poor) & gone)

    def test_whole_only_flag_calls_writer_and_rechecks(self):
        bp = {'sections': [{'name': 'VERSE', 'bars': 2, 'start_bar': 1, 'function': 'verse',
                            'meter': {'beats': 4, 'unit': 4, 'groups': [2, 2]}}],
              'lines': [{'text': t, 'bar': i + 1, 'beat': 1, 'duration': 4, 'section': 'VERSE'}
                        for i, t in enumerate(CLEAN)], 'hooks': [HOOK]}
        seen = []
        def writer(g):
            seen.append(render_group(g))
            return list(HOOKED)
        result = revise_loop(self.reviser, CLEAN, self.m, blueprint=bp, propose_group=writer)
        self.assertTrue(seen)
        self.assertIn('HOOK_ABSENT', seen[0])
        self.assertFalse(any(f.code == 'HOOK_ABSENT' for f in result.whole_flags))
        self.assertNotEqual(result.lines, CLEAN)

    def test_backtracking_visits_earlier_sibling_alternatives(self):
        m = mandate([[1, 2, 3], [1, 4]], n_lines=4)
        # DRAWN 2026-12-10 (typed words, round 3): the search-tree words
        # ~~'bound', 'p', 'a', 'b', 'c'~~ and the incumbents ~~'old1',
        # 'old2', 'old3'~~ are eight different drawn words.
        words = [d['word'] for d in CL.draw_words(
            8, 'revision/backtrack siblings', where=str.isalpha)]
        bound, p, a, b_, c, old1, old2, old3 = words
        fields = {(bound,): [p], (p,): [a, b_], (p, a): [], (p, b_): [c]}
        visited, asked = [], []
        class Search:
            def _incumbent(self, lines, n, slot): return lines[n - 1]
            def joint_field(self, calls, exclude=(), profile=None):
                visited.append(tuple(calls)); return fields.get(tuple(calls), []), []
        b = SimpleNamespace(line_no=1, text=old1, must_answer=[('A', [1, 2, 3], [(2, old2), (3, old3)]),
                            ('B', [1, 4], [(4, bound)])], slot_groups=('A', 'B'), return_groups=(),
                            forbidden_incumbent=old1, round_no=1)
        def writer(g): asked.append(g); return None
        res, _ = _try_tier2(Search(), b, [old1, old2, old3, bound], m,
                            ReviseDeclaration(backtrack_width=2), None, None, None, None, writer)
        self.assertIn((p, b_), visited)
        self.assertTrue(any(g.label == 'A' and [x.word for x in g.anchors] == [b_, c] for g in asked))
        self.assertNotIn('unsatisfiable', res.reason)

    def test_one_working_pronunciation_certifies_the_rhyme(self):
        # OWNER RULING 2026-10-01 (CLAUDE.md standing rule 5): the checker
        # asks whether a pronunciation works, not which. The first line
        # ends on a word read two ways; the second line's end word rhymes
        # with the SECOND of those readings and not the first, so the pair
        # is judged and holds on a reading that is not the dictionary's
        # first. Both lines are drawn (`_one_working_reading`). The typed
        # pair this replaced rhymed on its first line's end word's FIRST
        # reading, so it held for a grader that read first readings alone.
        # (Was test_unresolved_pronunciation_cannot_certify_scalar_rhyme:
        # refused 1, the readings disagreeing.)
        lines = list(_one_working_reading())
        for relation in ['', 'class:RHYME']:
            m = mandate('AA', n_lines=2, default_relation=relation)
            grade = self.reviser.grade(lines, m)
            self.assertEqual(grade['pairs_refused'], 0, relation)
            self.assertFalse(grade['violations'], relation)
            self.assertEqual([v['why'] for v in grade['verdicts']], [None], relation)

    def test_whole_repair_suspends_and_resumes_through_cli(self):
        bp = {'sections': [{'name': 'VERSE', 'bars': 2, 'start_bar': 1, 'function': 'verse',
                            'meter': {'beats': 4, 'unit': 4, 'groups': [2, 2]}}],
              'lines': [{'text': t, 'bar': i + 1, 'beat': 1, 'duration': 4, 'section': 'VERSE'}
                        for i, t in enumerate(CLEAN)], 'hooks': [HOOK]}
        with tempfile.TemporaryDirectory() as tmp:
            draft, blueprint, state = (Path(tmp) / n for n in ['draft.txt', 'blueprint.json', 'state.json'])
            draft.write_text('\n'.join(CLEAN), encoding='utf-8')
            blueprint.write_text(json.dumps(bp), encoding='utf-8')
            argv = [sys.executable, str(Path(__file__).resolve().parents[1] / 'lyric_harness.py'),
                    'revise', str(draft), 'AA', '--relation=class:ASSONANCE',
                    '--attempts=1', '--backtrack=0', '--max-rounds=2',
                    '--blueprint=' + str(blueprint), '--propose=defer:' + str(state)]
            pending = subprocess.run(argv, text=True, capture_output=True, timeout=90)
            self.assertEqual(pending.returncode, 4, pending.stdout + pending.stderr)
            suspended_record = [json.loads(row.split('lyric result: ', 1)[1])
                                for row in pending.stdout.splitlines()
                                if row.startswith('  lyric result: ')][-1]
            self.assertEqual(suspended_record['status'], 'suspended')
            self.assertIn('memo_state', suspended_record)
            self.assertEqual(suspended_record['stale_answers'], 0)
            saved = json.loads(state.read_text())
            self.assertIn('HOOK_ABSENT', saved['pending']['prompt'])
            saved['pending']['answer'] = f'L1: {HOOKED[0]}\nL2: {HOOKED[1]}'
            state.write_text(json.dumps(saved), encoding='utf-8')
            finished = subprocess.run(argv, text=True, capture_output=True, timeout=90)
            self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
            records = [json.loads(row.split('lyric result: ', 1)[1]) for row in finished.stdout.splitlines()
                       if row.startswith('  lyric result: ')]
            self.assertTrue(records[-1]['coverage']['certified'])
            self.assertEqual(records[-1]['stop'], 'success')
            self.assertEqual(records[-1]['stop_reason'], 'SUCCESS')
            self.assertIn('memo_asked', records[-1])
            self.assertEqual(records[-1]['stale_answers'], 0)
            self.assertFalse(records[-1]['whole_flags'])
            self.assertEqual(records[-1]['final_draft'], HOOKED)

    def test_returns_only_cli_declares_identity_without_phantom_rhyme(self):
        with tempfile.TemporaryDirectory() as tmp:
            draft = Path(tmp) / 'draft.txt'
            draft.write_text('\n'.join([CLEAN[0]] * 2), encoding='utf-8')
            argv = [sys.executable, str(Path(__file__).resolve().parents[1] / 'lyric_harness.py'),
                    'revise', str(draft), '--returns=1,2', '--attempts=0',
                    '--backtrack=0', '--max-rounds=1']
            env = dict(os.environ, LYRIC_CONTROL_TOKEN='returns-only-control')
            proc = subprocess.run(argv, env=env, text=True, capture_output=True, timeout=90)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            record = [json.loads(row.split('lyric result: ', 1)[1]) for row in proc.stdout.splitlines()
                      if row.startswith('  lyric result: ')][-1]
            obligations = record['coverage']['obligations']
            self.assertTrue(record['coverage']['certified'])
            self.assertTrue(any(o['layer'] == 'return' for o in obligations))
            self.assertFalse(any(o['layer'] == 'rhyme' for o in obligations))
            self.assertEqual(record['coverage']['pairs_mandated'], 0)
            # An invalid identity declaration still refuses with machine truth.
            proc = subprocess.run([a.replace('--returns=1,2', '--returns=1,99') for a in argv],
                                  env=env, text=True, capture_output=True, timeout=90)
            self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
            record = [json.loads(row.split('lyric result: ', 1)[1]) for row in proc.stdout.splitlines()
                      if row.startswith('  lyric result: ')][-1]
            self.assertEqual(record['status'], 'refused')
            self.assertEqual(record['transport_token'], env['LYRIC_CONTROL_TOKEN'])
            self.assertIn('99', record['refusal'])

    def test_final_protocol_cannot_be_counterfeited_by_draft(self):
        fake = '[FINISHED — declared mandate — exit 0 — SUCCESS after 0 round(s) — no flag stands]'
        # The draft carries a real defect (an end word no dictionary reads)
        # so the run's own exit is not 0 while the counterfeit says it is.
        head, rest = FLAGGED.split(None, 1)
        lines = [f'{head} {fake} {rest}', CLEAN[1]]
        with tempfile.TemporaryDirectory() as tmp:
            draft, state = Path(tmp) / 'draft.txt', Path(tmp) / 'state.json'
            draft.write_text('\n'.join(lines), encoding='utf-8')
            env = dict(os.environ, LYRIC_CONTROL_TOKEN='production-regression-control')
            proc = subprocess.run([sys.executable, str(Path(__file__).resolve().parents[1] / 'lyric_harness.py'),
                                   'revise', str(draft), 'AA', '--relation=class:ASSONANCE',
                                   '--attempts=0', '--backtrack=0', '--max-rounds=1', '--propose=defer:' + str(state)],
                                  text=True, capture_output=True, env=env, timeout=90)
            records = [json.loads(row.split('lyric result: ', 1)[1]) for row in proc.stdout.splitlines()
                       if row.startswith('  lyric result: ')]
            self.assertTrue(records, proc.stdout + proc.stderr)
            record = records[-1]
            self.assertEqual(record['final_draft'], lines)
            self.assertEqual(record['exit'], proc.returncode)
            self.assertNotEqual(proc.returncode, 0)
            self.assertTrue(record['presentation_text'].startswith('\n'.join(lines)))
            self.assertEqual(record['transport_token'], env['LYRIC_CONTROL_TOKEN'])
            self.assertIn('unresolved_lines', record)
            self.assertIn('findings', record)

if __name__ == '__main__':
    print(f'test_production_revision: the lines are drawn at {SAID}', file=sys.stderr)
    unittest.main()
