#!/usr/bin/env python3
"""Cheap adverse controls for complete evidence; never run a real sweep."""
import copy
import unittest
import contextlib
import io
import json
import tempfile
import os
import re
import subprocess
import sys
import hashlib
import zipfile
from pathlib import Path
from unittest.mock import patch
import production_qualification as Q
from production_qualification import COMPONENTS, aggregate, spec


class MatrixPlacementTests(unittest.TestCase):
    def setUp(self):
        workflows = Path(__file__).resolve().parents[1] / '.github' / 'workflows'
        self.ci = (workflows / 'ci.yml').read_text()
        self.qualification = (workflows / 'production-qualification.yml').read_text()

    def job(self, name):
        # The workflow's top-level two-space job idiom, as in test_shard.py;
        # no third-party YAML dependency is required by this cheap control.
        found = re.search(r'^  ' + re.escape(name) + r':\n(.*?)(?=^  [\w-]+:|\Z)',
                          self.qualification, re.M | re.S)
        self.assertIsNotNone(found, name)
        return found.group(1)

    def test_matrix_is_qualification_owned_while_pr_controls_remain(self):
        self.assertFalse('uses: ./.github/workflows/capacity-matrix.yml' in self.ci,
                         'PR CI still calls the full capacity matrix')
        self.assertIn('uses: ./.github/workflows/capacity-matrix.yml', self.job('capacity-matrix'))
        self.assertIn('uses: ./.github/workflows/capacity-proof.yml', self.ci)
        self.assertIn('node scripts/check_lyrics_image.mjs', self.ci)
        self.assertIn('python3 scripts/test_lyrics_capacity.py', self.ci)

    def test_attested_runner_python_is_exact_and_consistent(self):
        workflows = Path(__file__).resolve().parents[1] / '.github' / 'workflows'
        workflow_names = ['ci', 'production-qualification', 'capacity-proof']
        attested = {name: (workflows / (name + '.yml')).read_text() for name in workflow_names}
        for name in ['capacity-matrix-source-roster', 'capacity-matrix-result']:
            attested[name] = self.job(name)
        for name, text in attested.items():
            versions = re.findall(r"python-version: '([^']+)'", text)
            self.assertTrue(versions, name)
            self.assertEqual(set(versions), {'3.11.16'}, name)
            self.assertEqual(text.count("architecture: 'x64'"), len(versions), name)
        proof = (workflows / 'capacity-proof.yml').read_text()
        self.assertIn('runs-on: ubuntu-24.04', proof)
        preparation = (workflows.parent / 'actions' / 'prepare-qualification-detectors' / 'action.yml').read_text()
        self.assertEqual(re.findall(r"python-version: '([^']+)'", preparation), ['3.11.16'])
        self.assertIn("architecture: 'x64'", preparation)
        for name in ('component', 'detectors', 'component-joined'):
            self.assertIn('runs-on: ubuntu-24.04', self.job(name))
            self.assertIn('uses: ./.github/actions/prepare-qualification-detectors', self.job(name))
        for suffix in ('remaining', '10-11', '13-14'):
            for prefix, shared in [('detectors', 'detector-steps'),
                                   ('component-joined', 'comparison-steps')]:
                body = self.job(f'{prefix}-{suffix}')
                self.assertIn('runs-on: ubuntu-24.04', body)
                self.assertIn(f'steps: *{shared}', body)
        self.assertIn('steps: &detector-steps', self.job('detectors'))
        self.assertIn('steps: &comparison-steps', self.job('component-joined'))
        nightly = self.ci.split('\n  nightly:', 1)[1]
        self.assertIn('runs-on: ubuntu-24.04', nightly.split('steps:', 1)[0])

    def test_workflow_result_commands_refuse_missing_or_unsuccessful_matrix(self):
        matrix = self.job('capacity-matrix-result')
        self.assertIn('name: qualification-capacity-matrix', matrix)
        self.assertIn('needs: [capacity-matrix, capacity-matrix-source-roster]', matrix)
        self.assertIn('ROSTER_RESULT: ${{ needs.capacity-matrix-source-roster.result }}', matrix)
        self.assertIn('RESULT: ${{ needs.capacity-matrix.result }}', matrix)
        final = self.job('qualification-result')
        needs = re.search(r'(?m)^    needs:\s*\[([^\]]+)\]$', final)
        self.assertIsNotNone(needs)
        dependencies = {value.strip() for value in needs.group(1).split(',')}
        self.assertIn('capacity-matrix-result', dependencies)
        self.assertIn('MATRIX_RESULT: ${{ needs.capacity-matrix-result.result }}', final)
        comparisons = [('component-joined', 'JOINED_RESULT'),
                       ('component-joined-remaining', 'REMAINING_RESULT'),
                       ('component-joined-10-11', 'JOINED_10_11_RESULT'),
                       ('component-joined-13-14', 'JOINED_13_14_RESULT')]
        good_comparisons = {name: 'success' for _, name in comparisons}
        for name, variable in comparisons:
            self.assertIn(name, dependencies)
            self.assertIn(variable + ': ${{ needs.' + name + '.result }}', final)
        for body, variable in [(matrix, 'RESULT'), (matrix, 'ROSTER_RESULT'), (final, 'MATRIX_RESULT'),
                               *[(final, name) for _, name in comparisons]]:
            self.assertIn('if: always()', body)
            command = re.search(r'(?m)^        run: (test .+)$', body)
            self.assertIsNotNone(command)
            for result in ['success', '', 'skipped', 'cancelled', 'failure']:
                env = {**os.environ, **good_comparisons, 'RESULT': 'success', 'CAPACITY_RESULT': 'success',
                       'ROSTER_RESULT': 'success', 'MATRIX_RESULT': 'success', variable: result}
                completed = subprocess.run(['bash', '-c', command.group(1)], env=env,
                                           capture_output=True, timeout=5)
                self.assertEqual(completed.returncode == 0, result == 'success',
                                 (variable, result, completed.stderr))

    def test_retry_aggregation_uses_provenance_and_digest_verification(self):
        final=self.job('qualification-result')
        self.assertIn('actions: read',final)
        self.assertIn('node scripts/qualification_provenance.mjs > provenance.json',final)
        self.assertIn('python3 scripts/qualification_retry.py provenance.json --out-dir=evidence',final)
        self.assertIn('aggregate evidence --provenance=provenance.json --out=qualification.json',final)
        self.assertNotIn('pattern: qualification-*',final)


class DetectorEvidenceTests(unittest.TestCase):
    def test_mutation_14_partitions_preserve_every_declared_detector(self):
        component = 'mutation-14'
        self.assertIn(component, Q.SPLIT_COMPONENTS)
        names = set(self.parts._names_for(component))
        sweep = self.parts.sweep
        full = {m.name: list(m.subset) for m in sweep.selected_mutations(names)}
        combined = {name: [] for name in full}
        for part in self.parts.PARTS:
            mutations = sweep.selected_mutations(names, part)
            self.assertTrue(mutations, part)
            for mutation in mutations:
                combined[mutation.name].extend(mutation.subset)
        self.assertEqual({k: sorted(v) for k, v in combined.items()},
                         {k: sorted(v) for k, v in full.items()})

    def setUp(self):
        with patch.object(sys, 'path', [str(Q.HARNESS / 'quality'), *sys.path]):
            import qualification_parts
        self.parts = qualification_parts
        self.component = 'mutation-7'
        self.names = self.parts._names_for(self.component)
        self.env = {
            'GITHUB_REPOSITORY': 'owner/repo', 'GITHUB_RUN_ID': '23',
            'GITHUB_RUN_ATTEMPT': '2', 'GITHUB_SHA': 'a' * 40,
        }
        self.identity = dict(commit=self.env['GITHUB_SHA'], source_sha256='b' * 64,
                             inputs_sha256='c' * 64, portable_inputs_sha256='d' * 64,
                             runtime={'platform': 'Linux'})
        self.receipts = {}
        with patch.dict(os.environ, self.env):
            for part in self.parts.PARTS:
                mutations = self.parts.sweep.selected_mutations(set(self.names), part)
                rows = []
                for mutation in mutations:
                    catches = {} if mutation.name == 'M4' else {
                        mutation.subset[0]: dict(status='FAIL', detail='measured assertion')
                    }
                    rows.append(dict(name=mutation.name, layer=mutation.layer, file=mutation.file,
                                     rationale=mutation.rationale, subset_declared=list(mutation.subset),
                                     tests_run=sorted(set(mutation.subset)), scope_run='subset',
                                     caught_by=catches, survived=not catches, seconds=1,
                                     escalation='withheld (allowlisted, premised)'))
                self.receipts[part] = {
                    **self.parts._context(self.component, part),
                    'identity': self.identity, 'identity_after': self.identity, 'elapsed': 10,
                    'baseline': {test: {'status': 'PASS'} for m in mutations for test in m.subset},
                    'results': rows,
                }

    def join(self, receipts):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict(os.environ, self.env),
            patch.object(Q, 'identity', return_value=self.identity),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            for part, receipt in receipts.items():
                path = Path(directory) / f'qualification-detectors-{self.component}-{part}-2' / 'detectors.json'
                Q.save(path, receipt)
            return self.parts._joined(self.component, directory, self.names)

    def test_join_retains_all_declared_tests_and_the_existing_allowlist(self):
        results, baseline, survivors, problems, changed, stale, elapsed = self.join(self.receipts)
        mutations = self.parts.sweep.selected_mutations(set(self.names))
        self.assertEqual([r['name'] for r in results], [m.name for m in mutations])
        self.assertEqual(set(baseline), {test for m in mutations for test in m.subset})
        for row, mutation in zip(results, mutations):
            self.assertEqual(sorted(row['tests_run']), sorted(set(mutation.subset)))
        self.assertEqual(survivors, ['M4'])
        self.assertEqual((problems, changed, stale, elapsed), ([], [], [], 10))

    def test_incomplete_or_unmatched_detectors_require_the_full_sweep(self):
        for effect in (
            lambda r: r.pop('revise'),
            lambda r: r['revise'].update(run_attempt=1),
            lambda r: r['revise'].update(identity_after={}),
            lambda r: r['revise']['baseline'].clear(),
            lambda r: r['revise']['baseline'][self.parts.sweep.REVISION_DETECTOR].update(status='FAIL'),
            lambda r: r['revise']['results'][0].update(tests_run=[]),
            lambda r: r['revise']['results'][0].update(caught_by={'unregistered.py': {'status': 'FAIL'}}),
            lambda r: r['revise']['results'][0].update(refused_by={self.parts.sweep.REVISION_DETECTOR: 'TIMEOUT'}),
            lambda r: [row['caught_by'].clear() for part in r.values() for row in part['results']],
        ):
            with self.subTest(effect=effect.__code__.co_firstlineno):
                receipts = copy.deepcopy(self.receipts)
                effect(receipts)
                with self.assertRaises((ValueError, FileNotFoundError)):
                    self.join(receipts)

    def test_download_requires_successful_current_jobs_and_verified_archives(self):
        import qualification_retry as retry

        repo = dict(id=61, full_name=self.env['GITHUB_REPOSITORY'])
        jobs = [
            dict(name=f'qualification-detectors-{self.component}-{part}', run_id=23,
                 run_attempt=2, status='completed', conclusion='success',
                 id=30+i, runner_id=70+i, runner_name=f'GitHub Actions {70+i}',
                 started_at='2026-12-05T10:00:00Z', completed_at='2026-12-05T10:10:00Z')
            for i, part in enumerate(self.parts.PARTS)
        ]
        blobs = {}
        for i, part in enumerate(self.parts.PARTS):
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, 'w') as archive:
                archive.writestr('detectors.json', json.dumps(self.receipts[part]))
            blobs[90+i] = buffer.getvalue()
        artifacts = [
            dict(name=f"{job['name']}-2", id=90+i, expired=False,
                 created_at='2026-12-05T10:09:00Z',
                 digest='sha256:' + hashlib.sha256(blobs[90+i]).hexdigest(),
                 workflow_run=dict(id=23, head_sha=self.env['GITHUB_SHA'],
                                   head_branch='candidate', repository_id=61, head_repository_id=61))
            for i, job in enumerate(jobs)
        ]
        replies = {
            '/attempts/2': dict(id=23, run_attempt=2, head_sha=self.env['GITHUB_SHA'],
                                head_branch='candidate', event='workflow_dispatch',
                                repository=repo, head_repository=repo),
            '/attempts/2/jobs?per_page=100': dict(total_count=2, jobs=jobs),
            '/artifacts?per_page=100': dict(total_count=2, artifacts=artifacts),
        }
        env = {**self.env, 'GITHUB_REF_NAME': 'candidate', 'GITHUB_TOKEN': 'fixture'}
        base = 'https://api.github.com/repos/owner/repo/actions/runs/23'

        def fetch(request, timeout):
            self.assertTrue(request.full_url.startswith(base))
            return io.BytesIO(json.dumps(replies[request.full_url[len(base):]]).encode())

        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict(os.environ, env),
            patch.object(retry.urllib.request, 'urlopen', side_effect=fetch),
            patch.object(retry, 'download', side_effect=lambda repo, id, token: blobs[id]),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            retry.download_detectors(self.component, directory)
            self.assertEqual(len(list(Path(directory).glob('*/detectors.json'))), 2)
            manifest = json.loads((Path(directory) / 'verified.json').read_text())
            self.assertEqual([item['runner_id'] for item in manifest], [70, 71])
            self.assertEqual([item['artifact_id'] for item in manifest], [90, 91])
            self.assertEqual([item['identity'] for item in manifest],
                             [self.receipts[part]['identity'] for part in self.parts.PARTS])
            jobs[0]['run_attempt'] = 1
            with self.assertRaisesRegex(ValueError, 'current detector partition'):
                retry.download_detectors(self.component, directory)
            jobs[0]['run_attempt'] = 2
            artifacts[1]['digest'] = 'sha256:' + '0' * 64
            with self.assertRaisesRegex(ValueError, 'digest mismatch'):
                retry.download_detectors(self.component, directory)

    def test_failed_handoff_executes_full_comparison_and_records_full_route(self):
        stdout = io.StringIO()
        returned = ([], {}, [], [], [], [], 0)
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict(os.environ, {**self.env, 'QUALIFICATION_DETECTOR_EVIDENCE': directory}),
            patch.object(self.parts.sweep, 'run_suite', return_value=returned) as full,
            patch.object(self.parts.sweep, 'check'),
            contextlib.redirect_stdout(stdout),
        ):
            self.parts.sweep.test_the_run(
                'subset', self.names, 4, 2, False, qualification=True, component=self.component)
        full.assert_called_once_with('subset', self.names, 4, 2, False, None, True)
        self.assertEqual(Q.execution_route(stdout.getvalue().encode()), 'full')


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.kw = dict(commit="a" * 40, repository="owner/repo", run_id=23, run_attempt=2, names=[f"M{i}" for i in range(1, 59)])
        self.identity = dict(commit=self.kw["commit"], source_sha256="b"*64, inputs_sha256="c"*64,
                             portable_inputs_sha256="e"*64, runtime={"platform": "Linux-6.8"})
        self.rows = [dict(version=1, component=c, command=spec(c)[0], budget_s=spec(c)[1], identity=self.identity,
                          identity_after=self.identity, inventory=self.kw["names"], repository="owner/repo",
                          run_id=23, run_attempt=2, status="completed", exit_code=0) for c in COMPONENTS]

    def check_bad(self, mutate):
        rows = copy.deepcopy(self.rows)
        mutate(rows)
        with self.assertRaises(ValueError):
            aggregate(rows, **self.kw)

    def retry_provenance(self):
        return [dict(component=c, executed_attempt=1, lookup_attempt=2,
                     execution_job_id=i+1, lookup_job_id=i+101, artifact_id=i+201,
                     artifact_name=f"qualification-{c}-1", artifact_digest="sha256:"+"f"*64,
                     started_at="2026-11-19T05:02:00Z", completed_at="2026-11-19T05:30:00Z")
                for i,c in enumerate(COMPONENTS)]

    def test_retry_preserves_original_receipts_and_requires_each_selected_attempt(self):
        rows = copy.deepcopy(self.rows)
        for r in rows:
            r["run_attempt"] = 1
        before = copy.deepcopy(rows)
        proof = self.retry_provenance()
        result = aggregate(rows, **self.kw, provenance=proof)
        self.assertEqual(result["version"], 2)
        self.assertEqual(result["run_attempt"], 2)
        self.assertEqual(result["receipts"], before)
        self.assertEqual(rows, before)
        with self.assertRaises(ValueError):
            aggregate(rows, **self.kw)  # a widened download glob is insufficient
        for field, value in [("run_attempt",2), ("run_id",24), ("exit_code",1), ("command",[])]:
            bad=copy.deepcopy(rows); bad[0][field]=value
            with self.assertRaises(ValueError):
                aggregate(bad, **self.kw, provenance=proof)
        for bad in (rows[:-1],rows+[rows[0]]):
            with self.assertRaises(ValueError):
                aggregate(bad, **self.kw, provenance=proof)
        for field, value in [("executed_attempt",0), ("executed_attempt",True), ("lookup_attempt",1),
                             ("artifact_id",False), ("artifact_name","qualification-song-2"),
                             ("artifact_digest",""), ("component","unknown")]:
            bad=copy.deepcopy(proof); bad[0][field]=value
            with self.assertRaises(ValueError):
                aggregate(rows, **self.kw, provenance=bad)

    def test_archive_digest_exact_member_and_original_bytes_are_required(self):
        from qualification_retry import receipt_bytes
        raw=b'{ "run_attempt": 1, "component": "mutation-1" }\n'
        def archive(names):
            out=io.BytesIO()
            with zipfile.ZipFile(out,'w') as z:
                for name in names:z.writestr(name,raw)
            return out.getvalue()
        data=archive(['mutation-1.json','mutation-1.json.log'])
        p=self.retry_provenance()[0]
        p['artifact_digest']='sha256:'+hashlib.sha256(data).hexdigest()
        self.assertEqual(receipt_bytes(p,data),raw)
        with self.assertRaises(ValueError):receipt_bytes(p,data+b'corrupt')
        for names in [['../mutation-1.json'],['mutation-1.json','mutation-1.json']]:
            data=archive(names);p['artifact_digest']='sha256:'+hashlib.sha256(data).hexdigest()
            with self.assertRaises(ValueError):receipt_bytes(p,data)

    def test_comparison_log_pins_route_and_detector_provenance(self):
        from qualification_retry import comparison_execution, receipt_bytes
        rows = copy.deepcopy(self.rows)
        proof = self.retry_provenance()
        detector = [
            {"part": part, "artifact_id": i, "artifact_digest": "sha256:" + str(i) * 64,
             "runner_id": 17 + i, "identity": self.identity}
            for i, part in enumerate(Q.DETECTOR_PARTS, 1)
        ]
        execution = {"route": "split", "detectors": detector}
        runs = {}
        for row, entry in zip(rows, proof, strict=True):
            component = row["component"]
            expected = execution if component == "mutation-7" else {"route": "full", "detectors": []}
            log = f'Qualification execution route: {expected["route"]}\n'.encode()
            row.update(version=2, run_attempt=1, execution=copy.deepcopy(expected),
                       log_sha256=hashlib.sha256(log).hexdigest())
            out = io.BytesIO()
            with zipfile.ZipFile(out, "w") as archive:
                archive.writestr(component + ".json", json.dumps(row))
                archive.writestr(component + ".json.log", log)
            data = out.getvalue()
            entry["artifact_digest"] = "sha256:" + hashlib.sha256(data).hexdigest()
            original = json.loads(receipt_bytes(entry, data))
            runs[component] = comparison_execution(entry, data, original, lambda *_: detector)
            if component == "mutation-7":
                split_archive = data
            if component == "mutation-8":
                fallback_archive = data
        self.assertEqual(aggregate(rows, **self.kw, provenance=proof, executions=runs)["version"], 3)
        for corrupt in (
            lambda r: r["execution"]["detectors"].pop(),
            lambda r: r["execution"]["detectors"][0].update(artifact_digest="sha256:" + "a"*64),
            lambda r: r["execution"]["detectors"][0].update(runner_id=99),
            lambda r: r.update(execution={"route": "full", "detectors": []}),
        ):
            modified = copy.deepcopy(rows)
            corrupt(modified[6])
            with self.assertRaises(ValueError):
                comparison_execution(proof[6], split_archive, modified[6], lambda *_: detector)
            with self.assertRaises(ValueError):
                aggregate(modified, **self.kw, provenance=proof, executions=runs)
        modified = copy.deepcopy(rows)
        modified[7]["execution"] = execution
        with self.assertRaises(ValueError):
            comparison_execution(proof[7], fallback_archive, modified[7], lambda *_: detector)
        with self.assertRaises(ValueError):
            aggregate(modified, **self.kw, provenance=proof, executions=runs)

    def test_archive_redirect_does_not_forward_github_token(self):
        import urllib.error
        from qualification_retry import download
        redirect=urllib.error.HTTPError('https://api.github.com',302,'Found',
                                       {'Location':'https://blob.example/signed'},None)
        with patch('qualification_retry.urllib.request.build_opener') as opener, \
             patch('qualification_retry.urllib.request.urlopen',return_value=io.BytesIO(b'zip')) as blob:
            opener.return_value.open.side_effect=redirect
            self.assertEqual(download('owner/repo',123,'read-token'),b'zip')
            request=opener.return_value.open.call_args.args[0]
            self.assertEqual(request.get_header('Authorization'),'Bearer read-token')
            blob.assert_called_once_with('https://blob.example/signed',timeout=30)

    def test_capacity_receipt_cannot_cross_attempt_commit_or_bytes(self):
        expected = {k: self.kw[k] for k in ("commit", "repository", "run_id", "run_attempt")}
        receipt = b'{"scope":"all_certified_capacity_witnesses"}'
        value = Q.capacity_metadata(receipt, **expected)
        Q.validate_capacity_metadata(value, receipt, **expected)
        for key, wrong in (("commit", "b"*40), ("repository", "fork/repo"), ("run_id", 24), ("run_attempt", 1), ("version", True)):
            with self.assertRaises(ValueError):
                Q.validate_capacity_metadata({**value, key: wrong}, receipt, **expected)
        with self.assertRaises(ValueError):
            Q.validate_capacity_metadata(value, receipt + b" ", **expected)

    def test_real_timed_out_child_leaves_incomplete_durable_receipt(self):
        with tempfile.TemporaryDirectory() as directory:
            child = Path(directory) / "slow.py"
            child.write_text("import time\ntime.sleep(10)\n")
            receipt = Path(directory) / "receipt.json"
            with patch.object(Q, "spec", return_value=([str(child)], 0.1)), patch.object(Q, "identity", return_value=self.identity), patch.object(Q, "inventory", return_value=self.kw["names"]), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(Q.run_component("curves", receipt), 1)
            saved = json.loads(receipt.read_text())
            self.assertEqual(saved["exit_code"], 124)
            self.assertEqual(saved["status"], "incomplete")
            self.assertLess(saved["elapsed_s"], 3)
            self.assertEqual(len(saved["log_sha256"]), 64)

    def test_complete_inventory_requires_all_four_unique_shards(self):
        self.assertTrue(aggregate(self.rows, **self.kw)["completed"])
        self.check_bad(lambda r: r.pop(0))
        self.check_bad(lambda r: r.__setitem__(1, copy.deepcopy(r[0])))
        self.check_bad(lambda r: r[0].__setitem__("inventory", r[0]["inventory"][:-1]))

    def test_timed_out_running_failed_and_unexecuted_cannot_qualify(self):
        for code in [124, 1, 2, None, False]:
            self.check_bad(lambda r: r[0].__setitem__("exit_code", code))
        for status in ["running", "incomplete", "partial"]:
            self.check_bad(lambda r: r[-1].__setitem__("status", status))

    def test_reduced_calibration_and_wrong_partition_are_refused(self):
        for command in [["quality/song_profile_calibration.py", "--check", "--without-predictability"],
                        ["quality/song_profile_calibration.py", "--check", "--sample=1"],
                        ["quality/song_profile_calibration.py", "--check", "--seeds=1"]]:
            self.check_bad(lambda r: r[4].__setitem__("command", command))
        self.check_bad(lambda r: r[0].__setitem__("command", ["quality/test_mutation.py", "--shard=1/2"]))

    def test_commit_input_runtime_and_attempt_drift_refuse(self):
        self.check_bad(lambda r: r[0].__setitem__("identity", {**self.identity, "source_sha256": "d"*64}))
        self.check_bad(lambda r: r[0].__setitem__("identity_after", {**self.identity, "inputs_sha256": "d"*64}))
        self.check_bad(lambda r: r[0].__setitem__("run_attempt", 1))
        self.check_bad(lambda r: r[0].__setitem__("repository", "fork/repo"))
        self.check_bad(lambda r: r[0].__setitem__("run_id", 22))
        with self.assertRaises(ValueError):
            aggregate(self.rows, **{**self.kw, "commit": "d"*40})
        self.check_bad(lambda r: r[0].__setitem__("identity", {**self.identity, "portable_inputs_sha256": "d"*64}))
        self.check_bad(lambda r: r[0]["identity"].pop("portable_inputs_sha256"))

    def test_runner_image_split_qualifies_when_portable_identity_agrees(self):
        # 2026-10-20..22: one matrix on two ubuntu-24.04 image releases gave two
        # full inputs fingerprints; the portable one (no kernel/libc) agrees.
        rows = copy.deepcopy(self.rows)
        other = {**self.identity, "inputs_sha256": "f"*64, "runtime": {"platform": "Linux-6.11"}}
        for r in rows[::3]:
            r["identity"] = r["identity_after"] = copy.deepcopy(other)
        result = aggregate(rows, **self.kw)
        self.assertEqual(result["identity"], {k: self.identity[k] for k in Q.SHARED_IDENTITY})

    def test_refusal_names_the_receipt_and_field(self):
        rows = copy.deepcopy(self.rows)
        rows[5]["identity"] = {**self.identity, "source_sha256": "d"*64}
        rows[5]["identity_after"] = rows[5]["identity"]
        with self.assertRaisesRegex(ValueError, rf"{rows[5]['component']!r} fails identity"):
            aggregate(rows, **self.kw)

if __name__ == "__main__":
    unittest.main()
