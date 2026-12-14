"""Bounded continuation admission: real journals, deterministic writers, no API."""
import contextlib
import functools
import hashlib
import io
import json
import os
from pathlib import Path
import random
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lyric_harness as LH
from quality import corpus_lines as CL
from quality import features as F
from quality.revise import Brief
from quality.propose import ProposerUnavailable

# THE LINES ARE DRAWN. No line of lyric is typed in this file: each is drawn
# from the song collection (quality/corpus_lines.py) by LYRIC_DRAW_SEED, every
# draw under its own tag, or built from drawn lines as its test says. That
# holds for the lines a journal test only carries through (a draft's original
# lines, a writer's answers, the lines accepted or rejected): they are drawn
# plain lines too (`_plain_lines`). What stays typed holds no lyric: reasons,
# padding, width probes and the harness's own names.
#
# Several tests here ask the real verifier to accept a repair, and it refuses
# a repair that brings a flag of its own. The floor flags a draft of these
# lengths when more than about half of its words are function words
# (FUNCTION_WORD_HEAVY), and some drawn lines are that. So each such fixture
# counts the share with the harness's own tagger (quality/features.py) and
# takes the first drawn candidate whose drafts are all under SHARE_BOUND,
# printing each candidate it passes over. The share is the number the floor
# itself reads, counted as scripts/check_p2_return_restore_browser.js counts
# it; the floor's verdict on it is not read. The verifier is not asked: a
# candidate under the bound that it still refuses fails its test, and the
# failure names the seed.
SHARE_BOUND = 0.45
TRIES = 12
SAID = f'LYRIC_DRAW_SEED={CL.seed()}'
_SHARE = F.QualityFeatures(features=('function_word_ratio',))


def _share(lines):
    return _SHARE.extract(lines, features=('function_word_ratio',))['function_word_ratio']


def _first_under(tag, candidates, drafts_of, keep=None, why=''):
    """-> the first candidate whose drafts (`drafts_of(candidate)`) each have
    a function-word share under SHARE_BOUND. With `keep`, a candidate it does
    not hold is passed over first, and printed with `why`."""
    for n, candidate in enumerate(candidates):
        if keep is not None and not keep(candidate):
            print(f'{tag}: passed over drawn candidate {n}: {why} ({SAID})',
                  file=sys.stderr)
            continue
        share = round(max(_share(draft) for draft in drafts_of(candidate)), 3)
        if share < SHARE_BOUND:
            return candidate
        print(f'{tag}: passed over drawn candidate {n}: function-word share '
              f'{share}, bound {SHARE_BOUND} ({SAID})', file=sys.stderr)
    raise AssertionError(
        f'{tag}: none of the first {len(candidates)} drawn candidates is kept '
        f'with a function-word share under {SHARE_BOUND} ({SAID})')


#: The longest line `_plain_lines` draws: ASCII, so far inside the journal's
#: room for one answered line, and the tests that fill the journal to a byte
#: margin keep their margin.
PLAIN_CHARS = 80


def _plain_lines(n, tag):
    """-> n drawn plain lines (letters and , . ; : ! ? '), none longer than
    PLAIN_CHARS, all different: a journal test reads each as one line's
    part, and two equal ones would say nothing about which was which."""
    out = CL.lines(n, tag, where=CL.filter_from(plain=True,
                                                max_chars=PLAIN_CHARS))
    if len(set(out)) != n:
        raise AssertionError(f'PREMISE: {tag}: {n} different drawn lines ({SAID})')
    return out


def _end(line):
    """-> the line's last word, as `CL.words_of` reads it."""
    return CL.words_of(line)[-1]


def _stem(line):
    """-> the line without its last word."""
    return line.rsplit(None, 1)[0]


def _two_words(line):
    return len(CL.words_of(line)) >= 2


def _readable_two_words(line):
    return _two_words(line) and CL.readable(line)


def _vowel(text):
    """-> the stressed vowel of the text's last word on the dictionary,
    without the mark `CL.end_key` adds to a vowel before R; None for a word
    with no key."""
    key = CL.end_key(text, 'assonance')
    if not key:
        return None
    return key[0][:-1] if key[0].endswith('R') and key[0] != 'ER' else key[0]


@functools.lru_cache(maxsize=None)
def _pair():
    """-> (a, b): two sung lines of different files whose last words differ
    and share their stressed vowel on the dictionary (`CL.draw_pairs`,
    "assonance"; some pairs rhyme as well)."""
    return _first_under(
        'journal/pair',
        CL.draw_pairs(TRIES, 'journal/pair', relation='assonance', where=_two_words),
        lambda pair: [list(pair)])


@functools.lru_cache(maxsize=None)
def _nested_lines():
    """-> (before, answers): four lines, two drawn pairs like `_pair`'s, and
    the same four with the last word of each changed for a string no
    dictionary reads (`CL.nonword`)."""
    pairs = CL.draw_pairs(2 * TRIES, 'journal/nested', relation='assonance',
                          where=_two_words)
    answers = _first_under(
        'journal/nested',
        [[line for pair in pairs[n:n + 2] for line in pair]
         for n in range(0, len(pairs), 2)],
        lambda four: [four])
    unread = [CL.nonword(f'journal/nested/{n}') for n in range(1, 5)]
    assert len(set(unread)) == 4, f'the four unreadable words differ ({SAID})'
    return [f'{_stem(line)} {word}' for line, word in zip(answers, unread)], answers


def _reviser():
    from quality.revise import Reviser, ReviseDeclaration
    return Reviser(rdecl=ReviseDeclaration(attempts_per_line=1, max_rounds=2))


def _digest(lines):
    return hashlib.sha256(json.dumps(lines, ensure_ascii=False,
        separators=(',', ':')).encode()).hexdigest()


def nested_partial_replay(reviser):
    """Three lines accepted by the real verifier, a resume that re-applies
    the first, then a second resume that restores all three and adds the
    fourth. -> what each stage left in the journal.

    `quality/fixtures/capture_wall_nested_replay.py` records this as the
    connector's replay fixture (`mcp/fixtures/wall_nested_replay.json`), so
    that fixture and the test below read one run of one draw."""
    from quality.loop import _try_tier1
    from quality.schemes import mandate
    # Every line of `before` ends on an unreadable word inside a mandated
    # pair, so each is briefed and each answer reads; each pair's answers
    # assonate. (The prominence band flagged all four until the owner
    # deleted it 2026-10-01.)
    before, answers = _nested_lines()
    m = mandate([[1, 2], [3, 4]], n_lines=4, default_relation='class:ASSONANCE')
    calls = []
    def writer(b, *args, **kwargs):
        calls.append(b.line_no)
        return answers[b.line_no - 1]
    def step(one, current, n):
        b = next(b for b in reviser.brief(current, m, include_offers=False)
                 if b.line_no == n)
        b.round_no = 1
        attempt, after = _try_tier1(reviser, b, list(current), m, reviser.rdecl,
                                    None, None, None, None, one)
        if not attempt.accepted:
            raise AssertionError(
                f'line {n} of the drawn answers was refused: {attempt.reason} ({SAID})')
        one.checkpoint(after, 1, 'accepted')
        return after
    out = {'before': list(before), 'answers': list(answers)}
    with tempfile.TemporaryDirectory() as tmp, \
         patch.dict(os.environ, {'LYRIC_CHECKPOINT_PATH': str(Path(tmp)/'cp')}), \
         contextlib.redirect_stdout(io.StringIO()):
        cp = Path(tmp)/'cp'
        one, _ = LH._checkpoint_proposer(writer, None, before, 'nested-cfg', 'fake')
        current = list(before)
        for n in [1, 2, 3]:
            current = step(one, current, n)
        out['original'] = json.loads(cp.read_text())
        out['calls_after_original'] = list(calls)
        resumed, _ = LH._checkpoint_proposer(writer, None, before, 'nested-cfg', 'fake')
        step(resumed, list(before), 1)
        out['partial'] = json.loads(cp.read_text())
        out['calls_after_partial'] = list(calls)
        # Another wall interrupts this replay. The next invocation must
        # reconstruct B/C as historical prefix, not lose them or call the
        # provider again. A new D then makes real post-checkpoint progress.
        twice, _ = LH._checkpoint_proposer(writer, None, before, 'nested-cfg', 'fake')
        current = list(before)
        for n in [1, 2, 3, 4]:
            current = step(twice, current, n)
        out['calls_after_final'] = list(calls)
        out['final_record'] = twice.verification_record()
        out['final_lines'] = current
    return out


class JournalCapacity(unittest.TestCase):
    def test_catalog_replay_uses_canonical_rules_and_keeps_the_selection(self):
        args, contract = LH._catalog_creation(
            ["plan", "--catalog-form=strophic", '--catalog-counts={"1.1":2}'], SimpleNamespace())
        self.assertEqual(args, ["plan"])
        self.assertEqual(contract["sections"], [{"unit": "section", "role": "verse", "lines": None}] * 2)
        wire = "--catalog-contract=" + json.dumps(contract)
        for cmd in ("plan", "finish", "tryline"):
            lex = SimpleNamespace()
            self.assertEqual(LH._catalog_creation([wire, cmd], lex)[1], contract)
            self.assertEqual(lex.catalog_selection, {"id": "strophic", "variant": 0, "counts": {"1.1": 2}})
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as refused:
            wrong = dict(contract, sections=contract["sections"][:-1])
            LH._catalog_creation(["plan", "--catalog-contract=" + json.dumps(wrong)], SimpleNamespace())
        self.assertEqual(refused.exception.code, 2)

        # A saved pending question keeps the canonical selector even before its
        # answer arrives. A changed or omitted selection must leave it intact.
        first = {"id": "quatrain", "variant": 0, "counts": {}}
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            path = Path(tmp) / "state"
            _, _, report = LH._defer_proposer(str(path), [], catalog_selection=first)
            self.assertEqual(report.state["answered"]["catalog_selection"], first)
            payload = dict(report.state, pending={"kind": "propose", "prompt": "", "answer": None})
            path.write_text(json.dumps(payload))
            before = path.read_bytes()
            for selection, code in ((first, 4), (None, 2), (dict(first, id="tercet"), 2)):
                with self.assertRaises(SystemExit) as stopped:
                    LH._defer_proposer(str(path), [], catalog_selection=selection)
                self.assertEqual(stopped.exception.code, code)
                self.assertEqual(path.read_bytes(), before)

    def test_largest_legal_group_answer_and_exact_replay(self):
        rng = random.Random(71)
        initial = [''.join(chr(rng.randrange(0x10000, 0xDFFFD)) for _ in range(200))
                   for _ in range(31)]
        # Controls have JSON's six-byte expansion; high-plane Unicode has the
        # largest ordinary UTF-8 expansion. Both must fit without gzip luck.
        answer = [('\x01' * 100 + initial[n][:100]) for n in range(31)]
        calls = []
        group = SimpleNamespace(members=tuple(range(1, 32)), lines=initial,
                                brief=SimpleNamespace(round_no=1),
                                proposal_for=lambda n: (initial[n-1], 'word'))
        with tempfile.TemporaryDirectory() as tmp, \
             patch.dict(os.environ, {'LYRIC_CHECKPOINT_PATH': str(Path(tmp)/'cp')}), \
             patch('quality.propose.render_group', return_value='same exact question'), \
             contextlib.redirect_stdout(io.StringIO()):
            writer = lambda b: calls.append(True) or answer
            one, two = LH._checkpoint_proposer(None, writer, initial, 'cfg', 'fake')
            self.assertEqual(two(group), answer)
            one.checkpoint(answer, 1, 'accepted')
            saved = json.loads((Path(tmp)/'cp').read_text())
            self.assertLessEqual(LH._journal_bytes(saved), LH.JOURNAL_BYTES)
            self.assertEqual(saved['accepted_lines'], answer)
            self.assertEqual(saved['answered']['propose_group'][0]['new'], answer)
            _, replay = LH._checkpoint_proposer(None, writer, initial, 'cfg', 'fake')
            self.assertEqual(replay(group), answer)
            self.assertEqual(len(calls), 1)

    def test_capacity_stops_before_dispatch_and_exports_exact_artifact(self):
        # DRAWN 2026-12-10 (typed words, round 3): ~~'original line'~~,
        # ~~'accepted line'~~ and the writer's ~~'answer'~~ are three drawn
        # lines.
        original, accepted_line, answer = _plain_lines(3, 'journal/capacity')
        initial = [original]
        accepted = [accepted_line]
        b = Brief(1, initial[0]); b.round_no = 1
        output = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, \
             patch.dict(os.environ, {'LYRIC_CHECKPOINT_PATH': str(Path(tmp)/'cp')}), \
             contextlib.redirect_stdout(output):
            calls = []
            one, _ = LH._checkpoint_proposer(lambda *a, **k: calls.append(True) or answer,
                                            None, initial, 'cfg', 'fake')
            one.checkpoint(accepted, 1, 'accepted')
            one.checkpoint_state['evidence'] = 'x' * (LH.JOURNAL_WORK_BYTES - 4096)
            before = json.loads(json.dumps(one.checkpoint_state))
            with self.assertRaises(LH._JournalCapacity) as stopped:
                one(b, accepted, 0)
            self.assertEqual(calls, [])
            self.assertEqual(stopped.exception.lines, accepted)
            self.assertEqual(stopped.exception.state, before)
            with self.assertRaises(SystemExit) as exited:
                LH._journal_stop(stopped.exception)
            self.assertEqual(exited.exception.code, 3)
            saved = json.loads((Path(tmp)/'cp').read_text())
            self.assertEqual(saved['accepted_lines'], accepted)
            self.assertTrue(saved['new_run_required'])
            self.assertEqual(saved['status'], 'journal_capacity')
            self.assertLessEqual(LH._journal_bytes(saved), LH.JOURNAL_BYTES)
            receipt = [json.loads(x.split('lyric result: ', 1)[1])
                       for x in output.getvalue().splitlines() if 'lyric result: ' in x][-1]
            self.assertEqual(receipt['final_draft'], accepted)
            self.assertFalse(receipt['certified'])
            self.assertIn('this run cannot resume. An identical restart can reach '
                          'the same limit', str(stopped.exception))
            self.assertIn('Keep the journal. This run cannot resume; an identical '
                          'restart can reach the same limit', receipt['presentation_text'])
            self.assertFalse(receipt['resumable'])
            self.assertEqual(receipt['final_draft'], saved['accepted_lines'])
            self.assertEqual(saved['evidence'], before['evidence'])
            self.assertEqual(calls, [])
            with self.assertRaises(LH._JournalCapacity):
                LH._checkpoint_proposer(None, None, initial, 'cfg', 'fake')

    def test_known_oversize_response_is_never_marked_for_automatic_replay(self):
        # DRAWN 2026-12-10 (typed words, round 3): ~~'original line'~~.
        initial = _plain_lines(1, 'journal/oversize')
        b = Brief(1, initial[0]); b.round_no = 1
        with tempfile.TemporaryDirectory() as tmp, \
             patch.dict(os.environ, {'LYRIC_CHECKPOINT_PATH': str(Path(tmp)/'cp')}), \
             contextlib.redirect_stdout(io.StringIO()):
            def writer(*args, **kwargs):
                e = ProposerUnavailable('settled response exceeds proposal bound')
                e.code = 'PROVIDER_PROPOSAL_TOO_LARGE'
                raise e
            one, _ = LH._checkpoint_proposer(writer, None, initial, 'cfg', 'fake')
            with self.assertRaises(LH._JournalCapacity) as stopped:
                one(b, initial, 0)
            with self.assertRaises(SystemExit):
                LH._journal_stop(stopped.exception)
            saved = json.loads((Path(tmp)/'cp').read_text())
            self.assertEqual(saved['stop_reason'], 'PROVIDER_PROPOSAL_TOO_LARGE')
            self.assertEqual(saved['accepted_lines'], initial)
            self.assertTrue(saved['new_run_required'])

    def test_a_line_too_wide_to_record_costs_one_attempt_not_the_run(self):
        # Bug hunt 2026-11-20, finding 27. The question allows a line of 512
        # characters. The journal has room for less when the characters take
        # several bytes each, and a line inside the limit but outside that
        # room ended the run for good (journal_capacity, "this run cannot
        # resume"). It is now an unread reply: one attempt used, the reason
        # journalled, and the next attempt asked.
        from quality.propose import UnreadReply
        # DRAWN 2026-12-10 (typed words, round 3): ~~'original line',
        # 'another line'~~, the group's ~~'a short line'~~ and the end word
        # ~~'line'~~. Three drawn lines of at most PLAIN_CHARS ASCII
        # characters, so the short one fits; the end word is each line's
        # own last word.
        *initial, short = _plain_lines(3, 'journal/too wide')
        b = Brief(1, initial[0]); b.round_no = 1
        wide = '\u9759' * 450
        self.assertLessEqual(len(wide), LH.LINE_CHARS)
        self.assertFalse(LH._line_fits_journal(wide))
        with tempfile.TemporaryDirectory() as tmp, \
             patch.dict(os.environ, {'LYRIC_CHECKPOINT_PATH': str(Path(tmp)/'cp')}), \
             contextlib.redirect_stdout(io.StringIO()):
            calls = []
            one, two = LH._checkpoint_proposer(
                lambda *a, **k: calls.append('line') or wide,
                lambda group_brief: calls.append('group') or (short, wide),
                initial, 'cfg', 'fake')
            got = one(b, initial, 0)
            self.assertIsInstance(got, UnreadReply)
            self.assertIn('too long for this run to record', got.unread_reason)
            saved = json.loads((Path(tmp)/'cp').read_text())
            self.assertIsNone(saved['proposals'][-1]['answer'])
            self.assertEqual(saved['proposals'][-1]['unread'], got.unread_reason)
            self.assertNotEqual(saved.get('status'), 'journal_capacity')
            self.assertLessEqual(LH._journal_bytes(saved), LH.JOURNAL_BYTES)
            group = SimpleNamespace(
                members=(1, 2), lines=tuple(initial), brief=b, attempt=0,
                proposal_for=lambda n: (initial[n-1], _end(initial[n-1])))
            self.assertIsInstance(two(group), UnreadReply)
            self.assertEqual(calls, ['line', 'group'])
            saved = json.loads((Path(tmp)/'cp').read_text())
            # Only the line that did not fit is named.
            self.assertTrue(saved['proposals'][-1]['unread'].startswith('L2: '))
            self.assertNotIn('L1: ', saved['proposals'][-1]['unread'])
            self.assertEqual([e['kind'] for e in saved['proposals']],
                             ['propose', 'propose_group'])
            # A line over the character limit says that instead.
            self.assertIn('is 513 characters, and a line is at most 512',
                          LH._line_too_wide(4, 'x' * 513))
            # A resumed run reads both back as unread and asks nobody.
            one, two = LH._checkpoint_proposer(
                lambda *a, **k: self.fail('a recorded reply was asked for again'),
                lambda group_brief: self.fail('a recorded reply was asked for again'),
                initial, 'cfg', 'fake')
            self.assertIsInstance(one(b, initial, 0), UnreadReply)
            self.assertIsInstance(two(group), UnreadReply)

    def test_deferred_prompt_reserves_before_question_and_keeps_prior_journal(self):
        # ~~'\x01' * 70000~~ (420 KB escaped) -> 180000 (1.08 MB): still past
        # the working cap, which rose 384 KiB -> 1 MiB on 2026-10-04.
        # DRAWN 2026-12-10 (typed words, round 3): ~~'original'~~.
        (original,) = _plain_lines(1, 'journal/deferred prompt')
        with tempfile.TemporaryDirectory() as tmp, \
             patch('quality.propose.render_line', return_value='\x01' * 180000):
            path = str(Path(tmp)/'state')
            one, _, disclosure = LH._defer_proposer(path, [original])
            before = json.loads(json.dumps(disclosure.state))
            b = Brief(1, original); b.round_no = 1
            with self.assertRaises(LH._JournalCapacity) as stopped:
                one(b, [original], 0)
            self.assertEqual(stopped.exception.state, before)
            self.assertIsNone(disclosure.state['pending'])

    def test_deferred_batch_splits_without_losing_questions_or_replay_outcomes(self):
        # DRAWN 2026-12-10 (typed words, round 3): ~~'original one' ..
        # 'original four'~~ and the answers ~~'accepted one', 'rejected two',
        # 'accepted three', 'accepted four'~~ are eight different drawn lines.
        drawn = _plain_lines(8, 'journal/batch splits')
        lines, (acc1, rej2, acc3, acc4) = drawn[:4], drawn[4:]
        briefs = [Brief(n, text) for n, text in enumerate(lines, 1)]
        for b in briefs:
            b.round_no = 1
        # Three complete briefs exceed the real journal bound, two fit.
        # High-plane characters exercise UTF-8 byte counting, not char count.
        # ~~35000~~ -> 100000 four-byte characters (400 KB a brief) since the
        # working cap rose 384 KiB -> 1 MiB on 2026-10-04: two still fit, three
        # still do not.
        prompts = {b.line_no: f'COMPLETE L{b.line_no}\n' + '\U0001f4a7' * 100000
                   for b in briefs}
        def render_one(b, *args, **kwargs):
            return prompts[b.line_no]
        def render_many(bs, *args, **kwargs):
            return '\n'.join(prompts[b.line_no] for b in bs)
        with tempfile.TemporaryDirectory() as tmp, \
             patch('quality.propose.render_line', side_effect=render_one), \
             patch('quality.propose.render_batch', side_effect=render_many):
            path = Path(tmp)/'state'
            one, _, disclosure = LH._defer_proposer(str(path), lines)
            with self.assertRaises(LH._NeedProposal) as first:
                one.prefetch(briefs[0], briefs[1:], lines)
            expected = '\n'.join(prompts[n] for n in [1, 2])
            self.assertEqual(first.exception.prompt, expected)
            self.assertEqual([r['line'] for r in first.exception.record['records']], [1, 2])
            self.assertEqual(disclosure.state['answered']['propose'], [])
            self.assertLess(LH._journal_bytes(disclosure.state), LH.JOURNAL_WORK_BYTES)
            path.write_text(json.dumps(disclosure.state))
            repeated_output = io.StringIO()
            with contextlib.redirect_stdout(repeated_output), self.assertRaises(SystemExit) as same:
                LH._defer_proposer(str(path), lines)
            self.assertEqual(same.exception.code, 4)
            self.assertTrue(repeated_output.getvalue().endswith(expected + '\n'))
            repeated = json.loads(path.read_text())
            self.assertEqual(repeated['pending']['record'], first.exception.record)
            self.assertEqual(repeated['pending']['prompt'], expected)
            repeated['pending']['answer'] = f'L1: {acc1}\nL2: {rej2}'
            path.write_text(json.dumps(repeated))
            resumed, _, result = LH._defer_proposer(str(path), lines)
            self.assertEqual(resumed(briefs[0], lines, 0), acc1)
            self.assertEqual(resumed(briefs[1], lines, 0), rej2)
            resumed.record(1, 0, 1, acc1, True, [])
            resumed.record(2, 0, 1, rej2, False, ['still violates the mandate'])
            result.state['accepted_lines'][0] = acc1
            accepted = list(result.state['accepted_lines'])
            with self.assertRaises(LH._NeedProposal) as later:
                resumed.prefetch(briefs[2], briefs[3:], accepted)
            self.assertEqual([r['line'] for r in later.exception.record['records']], [3, 4])
            self.assertEqual(later.exception.prompt, '\n'.join(prompts[n] for n in [3, 4]))
            self.assertEqual([r['line'] for r in result.state['answered']['propose']], [1, 2])
            self.assertEqual([r['accepted'] for r in result.state['outcomes']], [True, False])
            path.write_text(json.dumps(result.state))
            repeated_output = io.StringIO()
            with contextlib.redirect_stdout(repeated_output), self.assertRaises(SystemExit) as same:
                LH._defer_proposer(str(path), lines)
            self.assertEqual(same.exception.code, 4)
            self.assertTrue(repeated_output.getvalue().endswith(later.exception.prompt + '\n'))
            saved = json.loads(path.read_text())
            self.assertEqual(saved['pending']['record'], later.exception.record)
            # Answer the second subset before replaying the complete journal.
            saved['pending']['answer'] = f'L3: {acc3}\nL4: {acc4}'
            path.write_text(json.dumps(saved))
            final_replay, _, retained = LH._defer_proposer(str(path), lines)
            self.assertEqual(final_replay(briefs[0], lines, 0), acc1)
            self.assertEqual(final_replay(briefs[1], lines, 0), rej2)
            self.assertEqual(final_replay(briefs[2], accepted, 0), acc3)
            self.assertEqual(final_replay(briefs[3], accepted, 0), acc4)
            self.assertEqual([r['line'] for r in retained.state['answered']['propose']], [1, 2, 3, 4])
            self.assertEqual(retained.state['accepted_lines'], accepted)
            self.assertEqual(retained.state['outcomes'], result.state['outcomes'])

    def test_deferred_batch_atomic_pivot_cannot_be_skipped_for_smaller_questions(self):
        # DRAWN 2026-12-10 (typed words, round 3): ~~'original one',
        # 'original two'~~.
        lines = _plain_lines(2, 'journal/atomic pivot')
        briefs = [Brief(n, text) for n, text in enumerate(lines, 1)]
        for b in briefs:
            b.round_no = 1
        with tempfile.TemporaryDirectory() as tmp, \
             patch('quality.propose.render_line', return_value='\x01' * 180000), \
             patch('quality.propose.render_batch', return_value='\x01' * 200000):
            # ~~70000 / 80000~~ -> 180000 / 200000 since the working cap rose
            # 384 KiB -> 1 MiB on 2026-10-04: neither the pivot nor the batch fits.
            path = str(Path(tmp)/'state')
            one, _, disclosure = LH._defer_proposer(path, lines)
            before = json.loads(json.dumps(disclosure.state))
            with self.assertRaises(LH._JournalCapacity) as stopped:
                one.prefetch(briefs[0], briefs[1:], lines)
            self.assertEqual(stopped.exception.state, before)
            self.assertEqual(stopped.exception.lines, lines)
            self.assertEqual(disclosure.state, before)
            self.assertIn('identical restart can reach the same limit', str(stopped.exception))

    def test_deferred_oversized_verification_preserves_received_answer(self):
        # DRAWN 2026-12-10 (typed words, round 3): ~~'original'~~ and ~~'the
        # accepted candidate'~~ are two different drawn lines.
        original, candidate = _plain_lines(2, 'journal/oversized verification')
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp)/'state')
            one, _, disclosure = LH._defer_proposer(path, [original])
            b = Brief(1, original); b.round_no = 1
            with self.assertRaises(LH._NeedProposal):
                one(b, [original], 0)
            disclosure.state['pending']['answer'] = candidate
            Path(path).write_text(json.dumps(disclosure.state))
            resumed, _, result = LH._defer_proposer(path, [original])
            self.assertEqual(resumed(b, [original], 0), candidate)
            before = json.loads(json.dumps(result.state))
            with self.assertRaises(LH._JournalCapacity) as stopped:
                resumed.record(1, 0, 1, candidate, True,
                               # ~~* 40000~~ (640 KB) -> * 80000 (1.28 MB),
                               # past the 1 MiB cap of 2026-10-04.
                               ['oversized reason' * 80000])
            self.assertEqual(stopped.exception.state, before)
            self.assertEqual(stopped.exception.state['answered']['propose'][0]['text'],
                             candidate)
            self.assertEqual(stopped.exception.lines, [original])

    def test_final_metadata_capacity_preserves_final_accepted_lines(self):
        # DRAWN 2026-12-10 (typed words, round 3): ~~['original']~~ and
        # ~~['accepted']~~ are two different drawn lines.
        original, accepted = _plain_lines(2, 'journal/final metadata')
        with tempfile.TemporaryDirectory() as tmp, \
             patch.dict(os.environ, {'LYRIC_CHECKPOINT_PATH': str(Path(tmp)/'cp')}), \
             contextlib.redirect_stdout(io.StringIO()):
            one, _ = LH._checkpoint_proposer(None, None, [original], 'cfg', 'fake')
            one.checkpoint([accepted], 1, 'accepted')
            with self.assertRaises(LH._JournalCapacity) as stopped:
                one.checkpoint([accepted], 1, 'finished',
                               coverage={'detail': 'x' * LH.JOURNAL_BYTES})
            self.assertEqual(stopped.exception.lines, [accepted])
            self.assertNotIn('coverage', stopped.exception.state)


class KitchenVerificationReceipts(unittest.TestCase):
    """Real verifier decisions, durable application and replay accounting."""
    @classmethod
    def setUpClass(cls):
        from quality.schemes import mandate
        cls.r = _reviser()
        cls.m = mandate('AA', n_lines=2, default_relation='class:ASSONANCE')
        # L1 ends on a word no dictionary reads, so the mandated pair is
        # unjudged and L1 is briefed for repair; the answer reads and
        # assonates. (The prominence band flagged L1 until the owner deleted
        # it 2026-10-01.) `after` is a drawn pair; `before` is the pair with
        # the last word of its first line changed for a drawn unreadable one.
        first, second = _pair()
        cls.after = [first, second]
        cls.before = [f"{_stem(first)} {CL.nonword('journal/unread')}", second]

    def drive_one(self, one):
        from quality.loop import _try_tier1
        b = self.r.brief(self.before, self.m, include_offers=False,
                         target_lines={1})[0]
        b.round_no = 1
        return _try_tier1(self.r, b, list(self.before), self.m, self.r.rdecl,
                          None, None, None, None, one)

    def test_verified_acceptance_precedes_applied_checkpoint_and_replays_once(self):
        calls = []
        with tempfile.TemporaryDirectory() as tmp, \
             patch.dict(os.environ, {'LYRIC_CHECKPOINT_PATH': str(Path(tmp)/'cp')}), \
             contextlib.redirect_stdout(io.StringIO()):
            cp = Path(tmp)/'cp'
            writer = lambda *a, **k: calls.append(True) or self.after[0]
            one, _ = LH._checkpoint_proposer(writer, None, self.before, 'cfg', 'fake')
            attempt, applied = self.drive_one(one)
            self.assertTrue(attempt.accepted)
            self.assertEqual(applied, self.after)
            verified = json.loads(cp.read_text())
            event = verified['verified_outcomes'][0]
            self.assertTrue(event['accepted'])
            self.assertFalse(event['applied'])
            self.assertEqual(verified['accepted_lines'], self.before)
            self.assertEqual(event['members'], [1])
            self.assertEqual(event['round'], 1)
            self.assertEqual(event['attempt'], 0)
            # A verified candidate is not evidence for a different applied draft.
            # DRAWN 2026-12-10 (typed words, round 3): ~~'different'~~ is a
            # drawn line that is neither the verified answer nor L1 as it was.
            (different,) = _plain_lines(1, 'journal/different')
            if different in (self.after[0], self.before[0]):
                raise AssertionError(f'PREMISE: a drawn line that is not L1 '
                                     f'before or after; drew {different!r} ({SAID})')
            with self.assertRaises(ProposerUnavailable):
                one.checkpoint([different, self.before[1]], 1, 'accepted')
            self.assertEqual(json.loads(cp.read_text()), verified)
            # Failure to persist application must leave the durable verifier
            # decision and provider answer intact, without an applied receipt.
            with patch.object(LH.os, 'replace', side_effect=OSError('disk failure')):
                with self.assertRaises(OSError):
                    one.checkpoint(applied, 1, 'accepted')
            self.assertEqual(json.loads(cp.read_text()), verified)
            self.assertFalse(one.verification_record()['verified_outcomes'][0]['applied'])
            self.assertEqual(verified['proposals'][0]['answer'], self.after[0])
            one.checkpoint(applied, 1, 'accepted')
            saved = json.loads(cp.read_text())
            self.assertEqual(saved['accepted_lines'], self.after)
            self.assertTrue(saved['verified_outcomes'][0]['applied'])
            self.assertEqual(saved['verified_outcomes'][0]['applied_draft_sha256'],
                             event['after_draft_sha256'])
            original_bytes = cp.read_bytes()
            resumed, _ = LH._checkpoint_proposer(writer, None, self.before, 'cfg', 'fake')
            # Stored answers/outcomes have not been visited by this verifier yet.
            self.assertEqual(resumed.verification_record()['verified_outcomes'], [])
            retry, applied_again = self.drive_one(resumed)
            self.assertTrue(retry.accepted)
            resumed.checkpoint(applied_again, 1, 'accepted')
            replay = resumed.verification_record()
            self.assertEqual(len(calls), 1)
            self.assertEqual(replay['verified_outcomes'], saved['verified_outcomes'])
            proof = replay['resume_proof']
            self.assertEqual(proof['input_checkpoint_sha256'], hashlib.sha256(original_bytes).hexdigest())
            self.assertEqual(proof['completed_proposals_at_start'], 1)
            self.assertEqual(proof['completed_proposals_replayed'], 1)
            self.assertEqual(proof['completed_proposal_redispatches'], 0)
            self.assertEqual(proof['new_proposer_dispatches'], 0)
            self.assertTrue(proof['replay_prefix_consumed'])
            self.assertEqual(proof['applied_outcome_ids_at_start'], [event['outcome_id']])
            self.assertEqual(proof['accepted_draft_sha256_at_start'], event['after_draft_sha256'])
            # The same request in an independent run has a distinct journal/ID.
            with patch.dict(os.environ, {'LYRIC_CHECKPOINT_PATH': str(Path(tmp)/'fresh')}):
                fresh, _ = LH._checkpoint_proposer(writer, None, self.before, 'cfg', 'fake')
                self.drive_one(fresh)
                self.assertNotEqual(fresh.verification_record()['verified_outcomes'][0]['outcome_id'],
                                    event['outcome_id'])

    def test_noop_rejection_and_decline_cannot_attest_applied_repair(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            for name, answer in [('noop', self.before[0]), ('decline', None)]:
                with self.subTest(name=name), \
                     patch.dict(os.environ, {'LYRIC_CHECKPOINT_PATH': str(Path(tmp)/name)}):
                    one, _ = LH._checkpoint_proposer(lambda *a, **k: answer, None,
                                                     self.before, 'cfg', 'fake')
                    attempt, after = self.drive_one(one)
                    self.assertFalse(attempt.accepted)
                    self.assertEqual(after, self.before)
                    outcomes = one.verification_record()['verified_outcomes']
                    if name == 'decline':
                        self.assertEqual(outcomes, [])
                    else:
                        self.assertEqual(len(outcomes), 1)
                        self.assertFalse(outcomes[0]['accepted'])
                        self.assertFalse(outcomes[0]['applied'])
                        self.assertIn('nothing was fixed', outcomes[0]['reasons'])
                        one.checkpoint(after, 1, 'accepted')
                        self.assertFalse(one.verification_record()['verified_outcomes'][0]['applied'])

    def test_interruption_after_answer_before_verification_replays_without_fresh_call(self):
        calls = []
        b = self.r.brief(self.before, self.m, include_offers=False, target_lines={1})[0]
        b.round_no = 1
        with tempfile.TemporaryDirectory() as tmp, \
             patch.dict(os.environ, {'LYRIC_CHECKPOINT_PATH': str(Path(tmp)/'cp')}), \
             contextlib.redirect_stdout(io.StringIO()):
            writer = lambda *a, **k: calls.append(True) or self.after[0]
            one, _ = LH._checkpoint_proposer(writer, None, self.before, 'cfg', 'fake')
            self.assertEqual(one(b, self.before, 0), self.after[0])
            saved = json.loads((Path(tmp)/'cp').read_text())
            self.assertEqual(saved['verified_outcomes'], [])
            self.assertEqual(saved['accepted_lines'], self.before)
            resumed, _ = LH._checkpoint_proposer(writer, None, self.before, 'cfg', 'fake')
            attempt, after = self.drive_one(resumed)
            self.assertTrue(attempt.accepted)
            resumed.checkpoint(after, 1, 'accepted')
            self.assertEqual(len(calls), 1)
            self.assertEqual(len(resumed.verification_record()['verified_outcomes']), 1)
            self.assertTrue(resumed.verification_record()['verified_outcomes'][0]['applied'])
            proof = resumed.verification_record()['resume_proof']
            self.assertEqual(proof['applied_outcome_ids_at_start'], [])
            self.assertEqual(proof['new_proposer_dispatches'], 0)

    def test_actual_group_repair_is_verified_and_applied_by_the_loop(self):
        from quality.loop import revise_loop
        groups = []
        # A real flag the group backtrack answers: L1 ends on a drawn word
        # that shares neither its stressed vowel nor its rhyme with L2's
        # last word on the dictionary, so L2 carries SCHEME_VIOLATION; the
        # line writer declines and the group writer moves L1 to the pair's
        # own word. (An unjudged pair, the class fixture, is repaired line
        # by line, never by the backtrack.)
        first, second = self.after
        vowel, rhyme = _vowel(second), CL.end_key(second, 'rhyme')
        other = _first_under(
            'journal/other',
            [w['word'] for w in CL.draw_words(
                TRIES, 'journal/other',
                where=lambda w: (_vowel(w) not in (None, vowel)
                                 and CL.end_key(w, 'rhyme') != rhyme))],
            lambda word: [[f'{_stem(first)} {word}', second]])
        before = [f'{_stem(first)} {other}', second]
        with tempfile.TemporaryDirectory() as tmp, \
             patch.dict(os.environ, {'LYRIC_CHECKPOINT_PATH': str(Path(tmp)/'cp')}), \
             contextlib.redirect_stdout(io.StringIO()):
            def group_writer(brief):
                groups.append(tuple(brief.members))
                return [self.after[n - 1] for n in brief.members]
            one, two = LH._checkpoint_proposer(lambda *a, **k: None, group_writer,
                                               before, 'cfg', 'fake')
            result = revise_loop(self.r, list(before), self.m,
                                 propose=one, propose_group=two)
            self.assertTrue(groups)
            self.assertEqual(result.lines, self.after)
            outcomes = one.verification_record()['verified_outcomes']
            self.assertEqual(len(outcomes), 1)
            self.assertEqual(outcomes[0]['kind'], 'propose_group')
            self.assertEqual(outcomes[0]['members'], [1, 2])
            self.assertTrue(outcomes[0]['accepted'])
            self.assertTrue(outcomes[0]['applied'])
            self.assertEqual(json.loads((Path(tmp)/'cp').read_text())['accepted_lines'], self.after)

    def test_whole_draft_hook_attests_actual_application_with_round(self):
        from quality.loop import revise_loop
        # The hook is the first two words of a drawn line; the rewrite puts
        # it at the head of both lines of the pair. A hook the pair already
        # holds is passed over: the hook is found absent only when it stands
        # nowhere in the draft (`quality/grid.py`), and the rewrite below
        # answers that finding.
        before = list(self.after)
        def hooked(line):
            words = ' '.join(CL.words_of(line)[:2])
            return words, [f'{words} {text}' for text in before]
        def absent(line):
            hook = f" {hooked(line)[0]} "
            return not any(hook in f" {' '.join(CL.words_of(text))} "
                           for text in before)
        hook, after = hooked(_first_under(
            'journal/hook',
            CL.lines(TRIES, 'journal/hook', where=_readable_two_words),
            lambda line: [hooked(line)[1]],
            absent, 'the pair already holds these two words'))
        bp = {'sections': [{'name': 'VERSE', 'bars': 2, 'start_bar': 1,
                            'function': 'verse',
                            'meter': {'beats': 4, 'unit': 4, 'groups': [2, 2]}}],
              'lines': [{'text': t, 'bar': i + 1, 'beat': 1, 'duration': 4,
                         'section': 'VERSE'} for i, t in enumerate(before)],
              'hooks': [hook]}
        with tempfile.TemporaryDirectory() as tmp, \
             patch.dict(os.environ, {'LYRIC_CHECKPOINT_PATH': str(Path(tmp)/'cp')}), \
             contextlib.redirect_stdout(io.StringIO()):
            blueprint = Path(tmp)/'bp.json'
            blueprint.write_text(json.dumps(bp))
            one, two = LH._checkpoint_proposer(lambda *a, **k: None,
                lambda b: after, before, 'whole-cfg', 'fake')
            result = revise_loop(self.r, before, self.m, blueprint=str(blueprint),
                                 propose=one, propose_group=two)
            self.assertEqual(result.stop_reason, 'success')
            self.assertEqual(result.lines, after)
            self.assertEqual([a.tier for r in result.rounds for a in r.attempts], [3])
            outcomes = one.verification_record()['verified_outcomes']
            self.assertEqual(len(outcomes), 1)
            self.assertEqual(outcomes[0]['round'], 1)
            self.assertEqual(outcomes[0]['attempt'], 0)
            self.assertEqual(outcomes[0]['members'], [1, 2])
            self.assertTrue(outcomes[0]['accepted'])
            self.assertTrue(outcomes[0]['applied'])

    def test_nested_partial_replay_preserves_furthest_artifact_and_restores_full_chain(self):
        run = nested_partial_replay(self.r)
        before, answers = run['before'], run['answers']
        original, partial = run['original'], run['partial']
        original_ids = [o['outcome_id'] for o in original['verified_outcomes']]
        self.assertEqual(len(original_ids), 3)
        self.assertEqual(run['calls_after_original'], [1, 2, 3])
        self.assertEqual(partial['accepted_lines'], original['accepted_lines'])
        self.assertEqual([o['outcome_id'] for o in partial['verified_outcomes']], original_ids[:1])
        self.assertEqual(run['calls_after_partial'], [1, 2, 3])
        record = run['final_record']
        outcomes, proof = record['verified_outcomes'], record['resume_proof']
        self.assertEqual(run['final_lines'], answers)
        self.assertEqual(run['calls_after_final'], [1, 2, 3, 4])
        self.assertEqual([o['outcome_id'] for o in outcomes[:3]], original_ids)
        self.assertEqual(len({o['outcome_id'] for o in outcomes}), 4)
        self.assertEqual(proof['applied_outcome_ids_at_start'], original_ids[:1])
        self.assertEqual(proof['accepted_draft_sha256_at_start'], _digest(original['accepted_lines']))
        self.assertEqual(proof['completed_proposals_replayed'], 3)
        self.assertEqual(proof['completed_proposal_redispatches'], 0)
        self.assertEqual(proof['new_proposer_dispatches'], 1)
        position = _digest(before)
        for outcome in outcomes:
            self.assertTrue(outcome['accepted'] and outcome['applied'])
            self.assertEqual(outcome['before_draft_sha256'], position)
            position = outcome['applied_draft_sha256']
        self.assertEqual(position, _digest(answers))


class DeferredAuditRegressions(unittest.TestCase):
    def test_model_line_labels_are_bound_to_the_requested_target(self):
        from quality.propose import ModelProposer, UnreadReply, parse_line
        # Two drawn lines: the reply, and the line it is asked about. Both
        # are plain (letters and , . ; : ! ? '), which `parse_line` returns
        # as written.
        text, asked = CL.lines(2, 'journal/label', where=CL.filter_from(plain=True))
        b = Brief(1, asked)
        for wrap in (lambda s: s, lambda s: '```text\n' + s + '\n```',
                     lambda s: 'LINE: ' + s):
            for line in (2, 31):
                raw = wrap(f'L{line}: {text}')
                # REPINNED 2026-11-21 (bug hunt finding 25): ~~assertIsNone~~.
                # A reply labelled for another line is still refused, never
                # read as this line's; it now comes back as an unread reply,
                # which uses one attempt, where None was read as a decline.
                self.assertIsInstance(
                    ModelProposer(lambda p: raw).propose(b, [asked], 0),
                    UnreadReply)
            self.assertEqual(parse_line(wrap('L1: ' + text), line_no=1), text)
            self.assertEqual(parse_line(wrap(text), line_no=1), text)

    def test_batch_origin_survives_accepted_edits_but_external_mismatch_is_stale(self):
        # DRAWN 2026-12-10 (typed words, round 3): ~~'first original line',
        # 'second original line'~~, the answers ~~'first accepted line',
        # 'second proposed line'~~ and ~~'genuinely changed replay input'~~
        # are five different drawn lines.
        *lines, accepted, proposed, changed = _plain_lines(5, 'journal/batch origin')
        briefs = [Brief(i + 1, t) for i, t in enumerate(lines)]
        for b in briefs:
            b.round_no = 1
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            path = Path(tmp) / 'state.json'
            one, _, say = LH._defer_proposer(str(path), lines)
            with self.assertRaises(LH._NeedProposal):
                one.prefetch(briefs[0], briefs[1:], lines)
            say.state['pending']['answer'] = f'L1: {accepted}\nL2: {proposed}'
            saved = json.dumps(say.state)
            for external in [False, True]:
                path.write_text(saved)
                current = list(lines)
                if external:
                    current[1] = changed
                one, _, say = LH._defer_proposer(str(path), current)
                current[0] = one(briefs[0], current, 0)
                self.assertEqual(one(briefs[1], current, 0), proposed)
                self.assertEqual(say.record()['stale_answers'], 2 if external else 0)

    def test_group_attempt_keys_and_legacy_binding_are_deterministic(self):
        # DRAWN 2026-12-10 (typed words, round 3): ~~'old line'~~ and its end
        # word ~~'word'~~, the answers ~~('new one', 'new two')~~ and
        # ~~('legacy one', 'legacy two')~~: five different drawn lines, and
        # the old line's own last word.
        old, *drawn = _plain_lines(5, 'journal/group keys')
        new, legacy_new = tuple(drawn[:2]), tuple(drawn[2:])
        g = SimpleNamespace(members=(1, 2), attempt=0,
                            brief=SimpleNamespace(round_no=1),
                            proposal_for=lambda n: (old, _end(old)))
        first = LH._brief_key(g)
        groups = {first: new}
        self.assertEqual(LH._group_lookup(groups, g), new)
        g.attempt = 1
        self.assertNotEqual(first, LH._brief_key(g))
        self.assertIsNone(LH._group_lookup(groups, g))
        # Old journals cannot say which attempt they answered. Bind each old
        # record once, on the deterministic replay walk; repeat reads of that
        # exact question work, but a new retry must ask the writer.
        legacy = LH._group_key((1, 2), (old, old), (_end(old), _end(old)), 1)
        groups = {legacy: legacy_new}
        self.assertEqual(LH._group_lookup(groups, g), legacy_new)
        self.assertEqual(LH._group_lookup(groups, g), legacy_new)
        g.attempt = 2
        self.assertIsNone(LH._group_lookup(groups, g))

    def test_legacy_folded_batch_without_origin_refuses_without_rewriting_journal(self):
        from quality.revise import draft_fingerprint
        # DRAWN 2026-12-10 (typed words, round 3): ~~'first original line',
        # 'second original line'~~ and the answers ~~'first accepted line',
        # 'second proposed line'~~ are four different drawn lines.
        *lines, accepted, proposed = _plain_lines(4, 'journal/legacy folded')
        old = {'version': 1, 'input_draft': lines, 'accepted_lines':
               [accepted, lines[1]], 'pending': None,
               'answered': {'propose_group': [], 'propose': [
                   {'line': n, 'attempt': 0, 'round': 1,
                    'draft': draft_fingerprint(lines), 'text': text}
                   for n, text in enumerate([accepted, proposed], 1)]}}
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()) as out:
            path = Path(tmp) / 'state.json'
            path.write_text(json.dumps(old))
            before = path.read_bytes()
            with self.assertRaises(SystemExit) as stopped:
                LH._defer_proposer(str(path), lines)
            self.assertEqual(stopped.exception.code, 2)
            self.assertIn('legacy batch origin', out.getvalue())
            self.assertIn('accepted_lines', out.getvalue())
            self.assertEqual(path.read_bytes(), before)

    def test_atomic_round_two_prompt_carries_actual_round_one_rejection(self):
        from quality.revise import Reviser, ReviseDeclaration
        from quality.loop import _try_tier2
        from quality.schemes import mandate
        # L1/L2 end on a word no dictionary reads, so every mandated pair
        # is unjudged and every line is briefed. (The prominence band
        # flagged them until the owner deleted it 2026-10-01; the syllable
        # band before that.) The unreadable word is a drawn string
        # (`CL.nonword`); L3 is one drawn word.
        unread = CL.nonword('journal/atomic')
        lines = [unread, unread, CL.draw_words(1, 'journal/atomic/word')[0]['word']]
        m = mandate([[1, 3], [1, 2]], n_lines=3, returns=[[1, 2]],
                    default_relation='class:ASSONANCE')
        rv = Reviser(rdecl=ReviseDeclaration(max_rounds=2, attempts_per_line=1,
                                            backtrack_width=1))
        b = next(x for x in rv.brief(lines, m) if x.line_no == 1)
        witnessed = False
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            path = Path(tmp) / 'state.json'
            for _ in range(8):
                _, group, say = LH._defer_proposer(str(path), lines)
                seen = []
                def capture(g):
                    seen.append(g)
                    return group(g)
                capture.record, capture.prior = group.record, group.prior
                try:
                    for rn in (1, 2):
                        b.round_no = rn
                        _try_tier2(rv, b, lines, m, rv.rdecl, None, None, None, None, capture)
                except LH._NeedProposal as question:
                    g = seen[-1]
                    if rn == 2 and g.prior:
                        self.assertTrue(g.whole_repair)
                        self.assertEqual(g.prior['round'], 1)
                        self.assertIn('ROUND 1', question.prompt)
                        for reason in g.prior['reasons']:
                            self.assertIn(reason, question.prompt)
                        witnessed = True
                        break
                    say.state['pending']['answer'] = '\n'.join(
                        f'L{n}: {lines[n-1]}' for n in question.record['members'])
                    path.write_text(json.dumps(say.state))
                    continue
                break
        self.assertTrue(witnessed, 'the actual atomic repair must reach the next round')

    def test_group_question_identity_includes_pivot_and_full_context(self):
        from dataclasses import replace
        from quality.revise import Reviser, ReviseDeclaration
        from quality.loop import _try_tier2
        from quality.schemes import mandate
        # L1 and L2 are one drawn unreadable string, L3 one drawn word, L4 a
        # drawn line outside every group; a second drawn line replaces L4.
        unread = CL.nonword('journal/identity')
        outside, replaced = CL.lines(2, 'journal/identity/outside')
        lines = [unread, unread,
                 CL.draw_words(1, 'journal/identity/word')[0]['word'], outside]
        m = mandate([[1, 3]], n_lines=4, returns=[[1, 2]],
                    default_relation='class:ASSONANCE')
        rv = Reviser(rdecl=ReviseDeclaration(attempts_per_line=1, backtrack_width=1))
        captured = []
        def writer(g):
            captured.append(g)
            return tuple(lines[n-1] for n in g.members)
        for pivot in (1, 3):
            b = next(b for b in rv.brief(lines, m) if b.line_no == pivot)
            b.round_no = 1
            _try_tier2(rv, b, lines, m, rv.rdecl, None, None, None, None, writer)
        first, second = captured
        self.assertEqual(first.members, second.members)
        self.assertEqual(first.attempt, second.attempt)
        self.assertNotEqual(LH._brief_key(first), LH._brief_key(second),
                            'attempt numbering restarts for each pivot')
        changed = replace(first, lines=tuple(lines[:3] + [replaced]))
        self.assertNotEqual(LH._brief_key(first), LH._brief_key(changed),
                            'an outside line changes the question context')


if __name__ == '__main__':
    print(f'test_production_journal: the lines are drawn at {SAID}', file=sys.stderr)
    unittest.main()
