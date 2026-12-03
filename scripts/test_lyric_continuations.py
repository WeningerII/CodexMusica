"""M-170 measurement controls; timings never become CI performance thresholds."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'lyric-harness'))
from quality import fold_series
import measure_lyric_continuations as measure
import summarize_lyric_continuations as summary


class ContinuationMeasurementTests(unittest.TestCase):
    def test_banked_timeout_is_an_attempt_and_not_a_completed_resume(self):
        archive = ROOT / 'lyric-harness/quality/results/m170_2026-09-17/measurements.tar.gz'
        with tempfile.TemporaryDirectory() as tmp, tarfile.open(archive) as tar:
            root = Path(tmp)
            for member in tar.getmembers():
                if member.isfile():
                    path = root / member.name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(tar.extractfile(member).read())
            result = summary.summarise(root)
            cold = result['arms']['series-cold-28']
            self.assertEqual(cold['collector_reported_completed_resumes'], 2)
            self.assertEqual(cold['last_attempted_resume'], 2)
            self.assertEqual(cold['completed_resumes'], 1)
            self.assertFalse(result['comparisons']['28']['complete'])
            self.assertTrue(result['comparisons']['22']['equal'])

    def test_line_override_reaches_the_planner_but_finish_flags_do_not(self):
        with patch.object(fold_series.subprocess, 'run') as run:
            run.return_value.stdout = 'Write a song: 28 lines'
            run.return_value.returncode = 0
            self.assertEqual(fold_series.declared_lines(16, ['--lines=28', '--attempts=1']), 28)
        self.assertEqual(run.call_args.args[0], [sys.executable, 'lyric_harness.py',
                                                'plan', '--seed=16', '--lines=28'])

    def test_every_pending_kind_preserves_order_and_exact_members(self):
        choose = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight'].__getitem__
        cases = [('propose', {'line': 3}, 'three'),
                 ('propose_group', {'members': [8, 2]}, 'L8: eight\nL2: two'),
                 ('propose_batch', {'records': [{'line': 5}, {'line': 1}]},
                  'L5: five\nL1: one')]
        for kind, record, expected in cases:
            self.assertEqual(fold_series.answer_pending(dict(kind=kind, record=record), 0, choose), expected)
        with self.assertRaisesRegex(ValueError, 'unsupported pending kind'):
            fold_series.answer_pending(dict(kind='new protocol', record={}), 0)

    def test_every_draft_and_answer_line_is_a_sung_line_drawn_by_seed(self):
        # The owner's ruling of 1 Dec 2026: no typed lines. The filler, the
        # answer pool and the density fixture were typed; each is now drawn
        # by `quality/corpus_lines.py` and the seed is recorded.
        from quality import corpus_lines
        from quality.propose import parse_line
        sung = {line for _, lines in corpus_lines.collection() for line in lines}
        print(f'draw seed {corpus_lines.seed()}', file=sys.stderr)
        self.assertFalse(hasattr(fold_series, 'BANK') or hasattr(fold_series, 'POOL'),
                         'fold_series keeps a typed bank or answer pool')
        draft = fold_series.filler(22)
        self.assertEqual(len(draft), 22)
        self.assertTrue(set(draft) <= sung, 'a draft line is not a sung line of the collection')
        answers = fold_series.answer_pool()
        self.assertTrue(set(answers) <= sung, 'an answer is not a sung line of the collection')
        # Found 2026-12-02 by the seed sweep: draw seed 2 answered with a sung
        # line wrapped in quotation marks. The shipped answer parser refuses
        # such a line on purpose (quality/propose.py, parse_line), so the run
        # stopped, refused, at its second call.
        self.assertTrue(all(parse_line(line) == line for line in answers),
                        'an answer is one the shipped parser does not read back as itself')
        with tempfile.TemporaryDirectory() as tmp, \
                patch.dict(fold_series.os.environ, {'FOLD_SERIES_DIR': tmp}), \
                patch.object(fold_series, 'declared_lines', return_value=22), \
                patch.object(fold_series.subprocess, 'run') as run, \
                contextlib.redirect_stdout(io.StringIO()) as output:
            run.return_value.returncode = 2
            run.return_value.stdout = run.return_value.stderr = ''
            fold_series.main(['drawn', '--folds=0'])
            written = (Path(tmp) / 'draft16_drawn.txt').read_text(encoding='utf-8')
            self.assertTrue(written.splitlines() == draft,
                            'main wrote a draft other than filler(n) at the printed seed')
            self.assertIn(f'drawn by seed {corpus_lines.seed()}', output.getvalue())
        # The engine's verdict is stood in for here (the second test asks the
        # real engine): the first candidate is rejected, the next two kept.
        accepts = MagicMock(side_effect=[(False, ['a reason']), (True, []), (True, [])])
        with patch.object(measure, 'engine_accepts', accepts):
            lines, answer, chosen = measure.density_fixture(4)
        self.assertEqual(chosen, {'tried': 3, 'rejected': [{'candidate': 0, 'reasons': ['a reason']}]})
        asked = [c.args for c in accepts.call_args_list]
        self.assertTrue(lines == [asked[1][0], asked[1][2], asked[2][0], asked[2][2]]
                        and asked[0][1] not in (answer(1), answer(3)),
                        'the density fixture kept a pair the engine rejected, or skipped one it accepted')
        self.assertEqual(len(lines), 4)
        for first in (1, 3):
            drawn, broken = answer(first), lines[first - 1]
            self.assertTrue(drawn in sung and lines[first] in sung,
                            f'pair {first}: a line is not a sung line of the collection')
            self.assertTrue(answer(first + 1) == lines[first], f'pair {first}: the partner answer moved')
            self.assertTrue(all(parse_line(answer(k)) == answer(k) for k in (first, first + 1)),
                            f'pair {first}: an answer is one the shipped parser does not read back as itself')
            self.assertTrue(broken.split()[:-1] == drawn.split()[:-1] and broken != drawn,
                            f'pair {first}: the broken line is not the drawn line with its last word replaced')
            self.assertNotIn(corpus_lines.words_of(broken)[-1], corpus_lines.cmudict(),
                             f'pair {first}: the replaced last word is one the dictionary reads')

    def test_density_fixture_refuses_rather_than_keep_a_pair_the_engine_rejects(self):
        from quality import corpus_lines
        pair = corpus_lines.lines(3, 'test_lyric_continuations/verify')
        with patch.object(measure, 'engine_accepts', return_value=(False, [])) as accepts, \
                self.assertRaisesRegex(ValueError, 'accepted 0 of 8'):
            measure.density_fixture(2)
        self.assertEqual(accepts.call_count, measure.CANDIDATES_PER_PAIR)
        # A verify that does not verify is an error, never a rejection.
        with patch.object(measure.subprocess, 'run') as run, \
                self.assertRaisesRegex(ValueError, 'verify did not verify'):
            run.return_value.returncode = 2
            run.return_value.stdout = 'REFUSED: a required resource is missing'
            run.return_value.stderr = ''
            measure.engine_accepts(*pair)
        # An accepted answer that leaves the pair unjudged is no repair: on
        # 2026-12-02 draw seed 7 drew such a pair and the run asked again.
        verdict = {'status': 'verified', 'accepted': True, 'reasons': [],
                   'coverage': {'certified': False, 'refused_obligations': ['rhyme:1:2:0']}}
        with patch.object(measure.subprocess, 'run') as run:
            run.return_value.returncode = 0
            run.return_value.stdout = '  lyric result: ' + json.dumps(verdict) + '\n'
            run.return_value.stderr = ''
            accepted, reasons = measure.engine_accepts(*pair)
        self.assertTrue(not accepted and 'rhyme:1:2:0' in reasons[0],
                        'an answer that leaves its pair unjudged was kept')
        # The pre-run must leave the shared field cache alone: it is on disk,
        # the measured worker reads it, and a warm entry would shorten the
        # calls the tool times.
        self.assertEqual(run.call_args.kwargs['env'].get('LYRIC_FIELD_STORE'), '0',
                         'verify runs with the persistent field cache on')

    def test_density_fixture_asks_about_its_unjudged_line_and_takes_the_answer(self):
        # Found 2026-12-02: the typed density fixture was a prominence-band
        # repair, the owner deleted that band on 2026-10-01, and the fixture
        # then finished at its first call with nothing asked, so it timed no
        # continuation at all. Found the same day by the seed sweep: at draw
        # seed 2 the engine rejected the drawn answer and the run stopped
        # unresolved at its second call (exit 2); the engine now chooses the
        # pairs, and the report says which it skipped.
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'run'
            run = subprocess.run([sys.executable, str(ROOT / 'scripts/measure_lyric_continuations.py'),
                                  '--fixture=density', '--lines=2', '--folds=1', f'--out={out}'],
                                 capture_output=True, text=True, timeout=600)
            self.assertEqual(run.returncode, 0, run.stdout[-2000:] + run.stderr[-2000:])
            report = json.loads((out / 'report.json').read_text())
        rows, chosen = report['rows'], report['draw']
        self.assertTrue(chosen['tried'] == len(chosen['rejected']) + 1,
                        'the report does not say which drawn pairs the engine skipped')
        self.assertTrue(chosen['tag'] == measure.DENSITY_TAG and chosen['seed'] is not None,
                        'the report does not record the density draw\'s seed and tag')
        self.assertIn(f"draw seed={chosen['seed']} tag={measure.DENSITY_TAG}", run.stdout)
        self.assertEqual(rows[0]['code'], 4, 'the first call asked nothing')
        # The engine may ask about line 1 alone or about its whole group (on
        # 2026-12-02 draw seed 8 drew a pair it asked about as a group);
        # either is the question this fixture times.
        kind, record = rows[0]['pending']['kind'], rows[0]['pending']['record']
        asked = ([record['line']] if kind == 'propose'
                 else record['members'] if kind == 'propose_group'
                 else [row['line'] for row in record['records']])
        self.assertIn(1, asked, f'the first call asked about lines {asked}, not the unjudged line 1')
        self.assertEqual(len(rows), 2)
        self.assertIn(rows[1]['code'], (0, 3), 'the drawn answer did not settle the question')

    def test_failed_fold_is_not_a_successful_measurement_and_old_files_survive(self):
        with tempfile.TemporaryDirectory() as tmp, \
                patch.dict(fold_series.os.environ, {'FOLD_SERIES_DIR': tmp}), \
                patch.object(fold_series, 'declared_lines', return_value=22), \
                patch.object(fold_series.subprocess, 'run') as run, \
                contextlib.redirect_stdout(io.StringIO()) as output:
            run.return_value.returncode = 2
            run.return_value.stdout = 'REFUSED: a required resource is missing'
            run.return_value.stderr = ''
            self.assertEqual(fold_series.main(['failure', '--folds=0']), 2)
            self.assertIn('required resource is missing', output.getvalue())
            draft = Path(tmp) / 'draft16_failure.txt'
            draft.write_text('one two three')
            with self.assertRaisesRegex(SystemExit, 'already exists'):
                fold_series.main(['failure'])
            self.assertEqual(draft.read_text(), 'one two three')

    def test_nested_clock_does_not_double_count_and_preserves_return_and_arguments(self):
        clock = measure.ComponentClock()
        marker = object()
        inner = clock.wrap('inner', lambda received: received)
        outer = clock.wrap('outer', lambda received: inner(received))
        with patch.object(measure.time, 'perf_counter', side_effect=[0., 1., 3., 5.]), \
                patch.object(measure.time, 'process_time', side_effect=[0., 1., 2., 4.]):
            self.assertIs(outer(marker), marker)
        self.assertEqual(clock.rows['outer']['wall'], 5.)
        self.assertEqual(clock.rows['outer']['self_wall'], 3.)
        self.assertEqual(clock.rows['outer > inner']['self_wall'], 2.)
        self.assertEqual(sum(r['self_cpu'] for r in clock.rows.values()), 4.)

    def test_exception_is_not_replaced_and_clock_stack_is_restored(self):
        clock = measure.ComponentClock()
        error = ValueError('original refusal')
        def refused():
            raise error
        with self.assertRaises(ValueError) as raised:
            clock.wrap('refusal', refused)()
        self.assertIs(raised.exception, error)
        self.assertEqual(clock.stack, [])
        self.assertEqual(clock.rows['refusal']['calls'], 1)

    def test_equivalence_ignores_only_disclosed_cache_and_path_differences(self):
        def record(lines, hits):
            return '  lyric result: '+json.dumps(dict(lines=lines, memo_hit=hits, memo_asked=9,
                                                    memo_state='warm', exit_code=3))
        a = 'draft /a/draft.txt\n REPLAY MEMO: cold\n'+record(['one'], 0)
        b = 'draft /b/draft.txt\n REPLAY MEMO: warm\n'+record(['one'], 8)
        self.assertEqual(measure.normalise(a, '/a'), measure.normalise(b, '/b'))
        self.assertNotEqual(measure.normalise(a, '/a'), measure.normalise(b.replace('"one"', '"two"'), '/b'))
        self.assertNotEqual(measure.normalise(a, '/a'), measure.normalise(b.replace('"exit_code": 3', '"exit_code": 0'), '/b'))

    def test_internal_blueprint_path_is_ignored_only_in_its_header(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp) / 'a.stdout', Path(tmp) / 'b.stdout'
            a.write_text('  BLUEPRINT: /tmp/finish_bp_abc.json — declared meter\nreal finding\n')
            b.write_text(a.read_text().replace('finish_bp_abc', 'finish_bp_xyz'))
            self.assertEqual(summary.output_digest(a), summary.output_digest(b))
            b.write_text(b.read_text().replace('real finding', 'changed finding'))
            self.assertNotEqual(summary.output_digest(a), summary.output_digest(b))
            a.write_text('one two /tmp/finish_bp_abc.json')
            b.write_text('one two /tmp/finish_bp_xyz.json')
            self.assertNotEqual(summary.output_digest(a), summary.output_digest(b))

    def test_missing_or_unfinished_receipts_cannot_report_equivalence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = summary.summarise(root)
            self.assertFalse(result['initial_equality']['equal'])
            self.assertFalse(result['comparisons']['22']['complete'])
            directory = root / 'series-warm-22'
            directory.mkdir()
            (directory / 'report.json').write_text('{"source_unchanged":false}')
            with self.assertRaisesRegex(ValueError, 'unchanged-source receipt'):
                summary.summarise(root)
            incomplete = dict(source_unchanged=True, head='test', lines=22, rows=[],
                              completed_resumes=0, requested_resumes=11, last_exit_code=4)
            (directory / 'report.json').write_text(json.dumps(incomplete))
            other = root / 'series-cold-22'
            other.mkdir()
            (other / 'report.json').write_text(json.dumps(incomplete))
            result = summary.summarise(root)
            self.assertFalse(result['comparisons']['22']['complete'])
            self.assertFalse(result['comparisons']['22']['equal'])

    def test_relocated_receipts_normalise_the_recorded_paths_not_the_new_location(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            digests = []
            for name in ('cold', 'warm'):
                directory = root / name
                directory.mkdir()
                original = f'/old-host/{name}'
                (directory / 'report.json').write_text(json.dumps({'argv':['finish',original+'/draft.txt']}))
                output = directory / '00.stdout'
                output.write_text(f'draft {original}/draft.txt\nkeep this actual finding\n')
                digests.append(summary.output_digest(output))
            self.assertEqual(*digests)

    def test_two_empty_outputs_or_absent_pending_journals_are_not_equivalence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for mode in ('warm', 'cold'):
                directory = root / f'series-{mode}-22'
                directory.mkdir()
                report = dict(source_unchanged=True, head='test', lines=22,
                              rows=[dict(fold=0, code=4)], completed_resumes=0,
                              requested_resumes=0, last_exit_code=4, source_sha256={'a':'source'},
                              runtime_sha256={'b':'data'}, python='test', fixture='plan',
                              seed=16, draft_sha256='draft')
                (directory / 'report.json').write_text(json.dumps(report))
                (directory / '00.stdout').write_text('')
                (directory / '00.stderr').write_text('')
            self.assertFalse(summary.summarise(root)['comparisons']['22']['equal'])
            for directory in root.iterdir():
                (directory / '00.stdout').write_text('a pending question')
            self.assertFalse(summary.summarise(root)['comparisons']['22']['equal'])
            for directory in root.iterdir():
                (directory / '00.journal.json').write_text('{"pending":{"kind":"propose"}}')
            self.assertTrue(summary.summarise(root)['comparisons']['22']['equal'])
            path = root / 'series-cold-22/report.json'
            report = json.loads(path.read_text())
            report['runtime_sha256']['b'] = 'different data'
            path.write_text(json.dumps(report))
            self.assertFalse(summary.summarise(root)['comparisons']['22']['equal'])
            report['runtime_sha256']['b'] = 'data'
            path.write_text(json.dumps(report))
            for directory in root.iterdir():
                path = directory / 'report.json'
                report = json.loads(path.read_text())
                report['last_exit_code'] = report['rows'][0]['code'] = 124
                report['rows'][0]['partial'] = True
                path.write_text(json.dumps(report))
            result = summary.summarise(root)['comparisons']['22']
            self.assertFalse(result['complete'])
            self.assertFalse(result['equal'])


if __name__ == '__main__':
    unittest.main()
