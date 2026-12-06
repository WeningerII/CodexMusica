#!/usr/bin/env python3
"""Eight-arm #676 characterization; no browser or typed-role acceptance.

Replacement for the historical no-body floor skip, not the historical suite.
Oracle: #666 comments 6640589186/6640618457; existing core contracts are
already tested in test_revise/test_mandate_language. Additional coverage is
their interaction with the REAL floor and coverage in the same inspection.
Run: python3 -B lyric-harness/quality/test_p2_full_floor.py
Requires repository runtime requirements and verified staged assets; no fetch.
"""
import json
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


#: The most function-tagged tokens a drawn line may hold, as a share of its
#: tokens. The floor's function-word check reads the whole draft's share
#: against a ceiling that is at least 0.48 for a draft this short
#: (`quality/floor.py`, the profiles' `function_word_ratio_max`: fixed
#: percentiles of 0.48 to 0.53, and a curve that is over 0.51 at 24 tokens
#: or fewer). A draft of lines at 0.4 or under is at 0.4 or under, so that
#: check, which is not what this file is about, cannot flag a drawn draft.
FUNCTION_SHARE_MAX = 0.4


def drawn_draft():
    """-> (original, edited first line): four drawn lines set as the typed
    draft was. Lines 1 and 3 are one and the same line; lines 2 and 4 are
    two different lines that end on the same word; the edited first line is
    another line that ends on line 1's word.

    THE LINES ARE DRAWN (the owner's ruling of 1 Dec 2026: no typed lines):
    plain lines of 3 to 6 words that the dictionary reads in full, from
    different files, read in the order drawn. Two lines that end on one
    word are the first two drawn that do. A line is passed over (and
    printed) when the tagger and tag set the floor's function-word feature
    reads (`quality.features.FUNCTION_TAGS`) give it a share over
    FUNCTION_SHARE_MAX: chosen by what the check reads, never by its
    verdict."""
    from quality import corpus_lines as CL
    from quality import sentencehood as SH
    from quality.features import FUNCTION_TAGS

    tag = SH.tagger()
    by_word, twos = {}, []
    for row in CL.draw(300, 'p2-full-floor/lines',
                       CL.filter_from('3-6', plain=True, is_readable=True)):
        line, word = row['line'], row['last_word']
        tagged = tag(SH._tokens(line))
        share = sum(1 for _w, t in tagged if t in FUNCTION_TAGS) / len(tagged)
        if share > FUNCTION_SHARE_MAX:
            print(f'passed over (draw seed {CL.seed()}): {line!r}: '
                  f'function-tag share {share:.2f} > {FUNCTION_SHARE_MAX}',
                  flush=True)
            continue
        held = by_word.setdefault(word, [])
        if line in held or len(held) == 2:
            continue
        held.append(line)
        if len(held) == 2:
            twos.append(held)
            if len(twos) == 2:
                (first, edited), (second, fourth) = twos
                return [first, second, first, fourth], edited
    raise CL.PoolTooSmall(f'draw seed {CL.seed()}: 300 drawn lines hold no '
                          f'two words that each end two of them')


class FullFloorReturnCharacterization(unittest.TestCase):
    def test_full_floor_repeat_licence_and_return_flags(self):
        from quality.release_assets import verify_asset

        verified, unavailable = {}, []
        for name in ('cmudict', 'tagger_eng', 'wordnet', 'runtime_tables'):
            try:
                verified[name] = verify_asset(name)['files']
            except (OSError, ValueError) as error:
                unavailable.append(f'{name}: {error}')
        if unavailable:
            self.skipTest('Required pinned assets unavailable/unverified: '
                          + '; '.join(unavailable))

        # Verification must cover the actual tagger search root, not a spare
        # verified copy while NLTK silently consumes a different model.
        staged = Path(os.environ.get('LYRIC_STAGED_DATA') or ROOT / 'data')
        nltk_root = Path(os.environ.get('NLTK_DATA') or staged / 'nltk')
        self.assertEqual(nltk_root.resolve(), (staged / 'nltk').resolve(),
                         'NLTK_DATA must select the verified staged assets')
        import nltk
        from lyric_harness import Lexicon
        from quality import schemes as S
        from quality.revise import Reviser, ReviseDeclaration

        print(json.dumps({'python': sys.version, 'nltk': nltk.__version__,
                          'LYRIC_STAGED_DATA': str(staged.resolve()),
                          'NLTK_DATA': str(nltk_root.resolve()),
                          'verified_assets': verified}, sort_keys=True), flush=True)
        lex = Lexicon()
        original, edited_first = drawn_draft()
        print(json.dumps({'draft': original, 'edited_first': edited_first},
                         sort_keys=True), flush=True)
        selected_codes = {'LEXICAL_MONOTONY', 'LEXICAL_REPETITION_DECLARED',
                          'REPEAT_IN_VERSE', 'REFRAIN_REPEAT',
                          'SCHEME_VIOLATION', 'RETURN_NOT_VERBATIM'}
        # REPINNED 2026-11-20: ~~'unlicensed'~~ was removed by the owner's
        # ruling; 'allowed' is the default that replaced it.
        for licence in ('allowed', 'refrain'):
            for declared in (False, True):
                for edited in (False, True):
                    with self.subTest(licence=licence, returns=declared, edited=edited):
                        lines = list(original)
                        if edited:
                            lines[0] = edited_first
                        before = list(lines)
                        mandate = S.mandate('ABAB', n_lines=4,
                                            returns=[[1, 3]] if declared else None)
                        # No floor double and no result/coverage substitution.
                        result = Reviser(lex=lex, rdecl=ReviseDeclaration(
                            repeat_licence=licence)).inspect(lines, mandate)
                        placed = result['whole'] + [f for bucket in
                            result['per_line'].values() for f in bucket]
                        findings = list({id(f): f for f in placed}.values())
                        triples = [(f.code, f.severity, tuple(f.locations))
                                   for f in findings]
                        coverage = result['coverage']
                        print(json.dumps({'licence': licence, 'returns': declared,
                            'edited': edited, 'placements': len(placed),
                            'identity_unique_findings': triples,
                            'coverage': coverage}, sort_keys=True), flush=True)

                        # REPINNED 2026-11-22 (owner's ruling): the
                        # word-variety check is removed, so ~~every arm
                        # starts from ('LEXICAL_MONOTONY', 'flag', ())~~ and
                        # the declared, verbatim arm's
                        # ~~LEXICAL_REPETITION_DECLARED note~~ is gone too.
                        # Both codes stay in `selected_codes`, so their
                        # absence is asserted, not assumed.
                        expected = []
                        if declared:
                            expected += [('REPEAT_IN_VERSE', 'note', (2,)),
                                         ('REFRAIN_REPEAT', 'note', (1, 3))]
                            # REPINNED 2026-11-20: ~~SCHEME_VIOLATION at
                            # (2, 4)~~ -- night/night is identical rhyme.
                            if edited:
                                expected += [('RETURN_NOT_VERBATIM', 'flag', (1, 3))]
                        else:
                            # REPINNED 2026-11-20 (owner's ruling: a word
                            # may rhyme with itself): ~~'flag'~~ -- the floor
                            # discloses a self-rhyme as a note at every
                            # licence; the MANDATE layer is what charges it.
                            expected += [('REPEAT_IN_VERSE', 'note', (1, 2))]

                            if licence == 'refrain':
                                expected += [('REFRAIN_REPEAT', 'note', (1, 3)),
                                             ('REFRAIN_REPEAT', 'note', (2, 4))]
                        # Count distinct Findings, never collapse equal fields.
                        self.assertCountEqual([t for t in triples
                                               if t[0] in selected_codes], expected)
                        obligations = coverage['obligations']
                        self.assertEqual([o for o in obligations if o['layer'] == 'return'],
                            [{'id': 'return:1:3', 'layer': 'return', 'status': 'answered'}]
                            if declared else [])
                        for layer in ('floor', 'sentencehood'):
                            self.assertIn({'id': layer + ':draft', 'layer': layer,
                                           'status': 'answered'}, obligations)
                        self.assertEqual(coverage['refused_obligations'], [])
                        self.assertEqual(tuple(coverage[k] for k in
                            ('pairs_mandated', 'pairs_judged', 'pairs_refused')), (2, 2, 0))
                        self.assertIs(coverage['certified'], True)
                        # Certified coverage coexists with quality flags in
                        # ~~every arm but the two correct ones (REPINNED
                        # 2026-11-20)~~ only the arms that change a declared
                        # return (REPINNED 2026-11-22): the undeclared arms'
                        # one flag was LEXICAL_MONOTONY, removed by the
                        # owner's ruling, and a word may rhyme with itself
                        # (2026-11-20), so what flags is RETURN_NOT_VERBATIM.
                        flagged = declared and edited
                        self.assertEqual(any(f.severity == 'flag'
                                             for f in findings), flagged)
                        self.assertEqual(lines, before, 'inspection must not synchronize text')


if __name__ == '__main__':
    unittest.main(verbosity=2)
