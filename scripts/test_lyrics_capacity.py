#!/usr/bin/env python3
"""Cheap adversarial checks for the production capacity qualification oracle."""
import copy
from functools import lru_cache
import sys
import json
import hashlib
from pathlib import Path
from lyrics_capacity_runtime import library_evidence_failures, runtime_evidence_failures, run_store_evidence_failures, queue_pressure_failures, ResidentRuntime
import re
import unittest
from test_library_load_measurement import FirstLoad
from unittest.mock import patch
from check_lyrics_capacity import validate_measurement, percentile, terminate_measurement, MeasurementProgress
from measure_verb_memory import _checkpoint_valid, _machine_result, CONTROL_TOKEN, assessment_coverage_valid


@lru_cache(maxsize=1)
def producer_source_identity():
    from check_lyrics_capacity import source_identity, source_closure, ROOT
    from merge_lyrics_capacity import runtime_modules
    identity = source_identity()
    projected = source_closure(harness_modules=runtime_modules(ROOT / 'lyric-harness'))
    return {name: identity[name] for name in projected}


def measured(mode='cold'):
    rows = [dict(verb=v, exit_code=0, wall_s=1., peak_mb=400., retained_mb=300., typed=True, authenticated=True, machine_status='planned') for v in ('plan', 'fill')]
    for i in range(3 if mode == 'worker' else 1):
        rows += [dict(verb='grade', exit_code=3, wall_s=30., peak_mb=700., retained_mb=500.+i*10, typed=True, authenticated=True, quality_certified=False,
                      stop='graded', machine_status='graded', coverage={'scope':'requested_layers','pairs_mandated':1,'pairs_judged':0,'pairs_refused':1,'certified':False,'obligations':[{'id':'rhyme:1:2','status':'refused'}],'refused_obligations': ['rhyme:1:2']}, refusals=1),
                 dict(verb='revise', exit_code=4, wall_s=40., peak_mb=700., retained_mb=600.+i*10, typed=True, authenticated=True,
                      stop='needs_proposal', machine_status='suspended', checkpoint_present=True, checkpoint_valid=True)]
    return {'version': 1, 'ok': True, 'seed': 20260908, 'lines': 24,
            'mode': mode, 'rounds': 3 if mode == 'worker' else 1, 'rows': rows,
            'growth_mb': 20., 'peak_mb': 700., 'residual_mb': 620., 'round_retained_mb': [600.,610.,620.]}


def retained_runs():
    return dict(pid=123,probes=2,records=64,max_records=64,
        worker_bytes_min=458751,worker_bytes_max=458751,worker_max_bytes=458752,
        declaration_bytes_min=32767,declaration_max_bytes=32768,
        state_wire_bytes=28000000,checkpoint_wire_bytes=28000000,
        draft_bytes=12000000,declaration_bytes=2097088,
        max_lines_per_draft=447,max_chars_per_line=200,all_codec_roundtrips_verified=True,
        fill_chars_per_line=200,loaded_text_units=11852800,text_budget_units=11852800,
        queue=dict(maxAdmitted=16,maxInputBytes=33554432,admitted=0,admittedBytes=0,
                   queued=0,active=False,exercised=False))


def queue_rows():
    rows = []
    for phase in ('count', 'bytes', 'full'):
        count = 15 if phase == 'bytes' else 16
        size = 16384 if phase == 'count' else 33554432
        idle = dict(maxAdmitted=16,maxInputBytes=33554432,admitted=0,admittedBytes=0,queued=0,active=False)
        memory = dict(rss=180000000,heapTotal=64000000,heapUsed=29000000,external=73000000,
                      arrayBuffers=2000000,cgroup_current=1200000000,cgroup_peak=1300000000)
        rows.append(dict(version=1,phase=phase,request_id='24/20260908/cold',server_pid=123,
            instrument_pid=456,instrument_alive=True,instrument_children=[dict(pid=789,kind='cli-song',rss=700000000)],
            wall_ms=450.,initial=idle.copy(),after=idle.copy(),
            retained={**idle,'admitted':count,'admittedBytes':size,'queued':count-1,'active':True},
            payload_count=count,payload_bytes=size,distinct_payloads=count,overflow_input_bytes=10,
            overflow=dict(code='PYTHON_BUSY',path='busy',busy=True,retryable=True),
            settled=count,cancelled=count,spawn_calls=0,worker_pid_after=None,
            memory_before=memory.copy(),memory_retained=memory.copy(),memory_after=memory.copy()))
    return dict(version=1,server_pid=123,rows=rows)


def queue_measurements():
    return {'24/20260908/cold': {'server_pid':123,'instrument_pid':456}}


def library_record(stores=None, state='ready', failures=None, search_ready=True, corpus='verified'):
    stores = {'search': True, 'export': True, 'corpus': True} if stores is None else stores
    return {'configured': any(stores.values()), 'stores': stores, 'state': state,
            'failures': [] if failures is None else failures, 'corpus': corpus,
            'search_ready': search_ready, 'load_s': 1.}


class CapacityOracle(unittest.TestCase):
    def test_progress_exposes_captured_work_before_completion_without_certifying_it(self):
        import io
        from contextlib import redirect_stdout
        from unittest.mock import patch
        output = io.StringIO()
        with patch('check_lyrics_capacity.time.monotonic', side_effect=[0, 5, 30, 60, 61]), \
             patch('check_lyrics_capacity.read', return_value=None), redirect_stdout(output):
            progress = MeasurementProgress('31/20260910/worker')
            progress.emit(b'worker call=1 completed\n')
            self.assertEqual(output.getvalue(), '')
            progress.emit(b'worker call=1 completed\n')
            self.assertIn('worker call=1 completed', output.getvalue())
            progress.emit(b'worker call=1 completed\nworker call=2 started\n')
            progress.emit('worker call=1 completed\nworker call=2 started\n', final=True)
        text = output.getvalue()
        self.assertEqual(text.count('worker call=1 completed'), 1)
        self.assertEqual(text.count('worker call=2 started'), 1)
        self.assertIn('elapsed=60.0s', text)
        self.assertIn('cgroup_cpu_usec=unavailable', text)
        self.assertIn('exited; validation pending', text)
        self.assertNotIn('passed', text)

    def test_actual_queue_boundaries_require_complete_independent_proof(self):
        good = queue_rows()
        self.assertEqual(queue_pressure_failures(good,queue_measurements()), [])
        for patch in ({'server_pid':999},{'instrument_pid':999},{'instrument_alive':False},
                      {'spawn_calls':1},{'spawn_calls':False},{'worker_pid_after':1},
                      {'settled':15},{'cancelled':15},{'distinct_payloads':1},
                      {'overflow':{}},{'wall_ms':float('nan')},{'wall_ms':5001},
                      {'request_id':[]},{'payload_bytes':True}):
            broken=copy.deepcopy(good); broken['rows'][0].update(patch)
            self.assertTrue(queue_pressure_failures(broken,queue_measurements()),patch)
        for index, patch in ((0,{'admittedBytes':33554432}),(1,{'admitted':16}),
                             (2,{'admittedBytes':33554431})):
            broken=copy.deepcopy(good); broken['rows'][index]['retained'].update(patch)
            self.assertTrue(queue_pressure_failures(broken,queue_measurements()),patch)
        broken=copy.deepcopy(good); broken['rows'][0]['after']['admitted']=1
        self.assertTrue(queue_pressure_failures(broken,queue_measurements()))
        broken=copy.deepcopy(good); broken['rows'].pop()
        self.assertTrue(queue_pressure_failures(broken,queue_measurements()))
        expected=queue_measurements(); expected['31/20260908/worker']={'server_pid':123,'instrument_pid':789}
        self.assertTrue(queue_pressure_failures(good,expected))

    def test_queue_memory_is_measured_and_component_is_not_combined_evidence(self):
        for key in ('rss','heapTotal','heapUsed','external','arrayBuffers','cgroup_current','cgroup_peak'):
            for invalid in (None,True,float('nan')):
                broken=queue_rows(); broken['rows'][2]['memory_retained'][key]=invalid
                self.assertTrue(queue_pressure_failures(broken,queue_measurements()),(key,invalid))
        component=queue_rows()
        for row in component['rows']:
            row.update(instrument_pid=None,instrument_alive=False)
            for phase in ('memory_before','memory_retained','memory_after'):
                row[phase].update(cgroup_current=None,cgroup_peak=None)
        self.assertEqual(queue_pressure_failures(component,queue_measurements(),local=True,isolated=True),[])
        self.assertTrue(queue_pressure_failures(component,queue_measurements(),local=True))
        self.assertTrue(queue_pressure_failures(component,queue_measurements(),isolated=True))
        for children in (None,[],[dict(pid=789,kind='other',rss=700000000)],
                         [dict(pid=789,kind='worker',rss=float('nan'))],
                         [dict(pid=789,kind='worker',rss=700000000),dict(pid=790,kind='worker',rss=700000000)]):
            broken=queue_rows()
            for row in broken['rows']:
                row['instrument_children']=children
            self.assertTrue(queue_pressure_failures(broken,queue_measurements()),children)

    def test_a_child_that_died_mid_sample_cannot_void_the_lyric_child_it_ran_beside(self):
        # M-290. /proc is not atomic: a process that exits between the cmdline
        # read, the cwd readlink and the status read leaves an entry the
        # sampler cannot identify. Measured on this box: a zombie is still
        # listed in task/<pid>/children, its cmdline reads empty, the cwd
        # readlink throws ENOENT, and its status exists with no VmRSS line.
        # The sampler records that as kind None / rss None, and the capacity
        # matrix must read it as one unidentified process standing next to the
        # lyric child -- not as a malformed record that voids the whole row.
        good=dict(pid=789,kind='cli-song',rss=700000000)
        unmeasured=dict(pid=790,kind=None,rss=None)
        record=queue_rows()
        for row in record['rows']:
            row['instrument_children']=[good.copy(),unmeasured.copy()]
        self.assertEqual(queue_pressure_failures(record,queue_measurements()),[])

        # ...AND IT CANNOT SATISFY THE PROOF EITHER, which is the half that
        # keeps this from being a loosened detector. Alone, the unidentified
        # child leaves the RSS overlap unproved, and the refusal says so in
        # those terms rather than calling the measurement invalid.
        alone=queue_rows()
        for row in alone['rows']:
            row['instrument_children']=[unmeasured.copy()]
        problems=queue_pressure_failures(alone,queue_measurements())
        self.assertTrue(any('RSS overlap' in problem for problem in problems),problems)
        self.assertFalse([p for p in problems if 'measurements are invalid' in p],problems)

        # A DYING LYRIC CHILD IS NOT A MEASUREMENT. Zero resident bytes cannot
        # evidence memory overlap, and a half-declared child -- a kind without
        # an rss, or an rss without a kind -- is malformed, not 'unidentified'.
        for children in ([dict(pid=789,kind='cli-song',rss=0)],
                         [dict(pid=789,kind='cli-song',rss=None)],
                         [dict(pid=789,kind=None,rss=700000000)],
                         [dict(pid=789,kind='cli-song',rss=-1)],
                         [dict(pid=789,kind='cli-song',rss=True)],
                         [dict(pid=789,kind='cli-song',rss='700000000')],
                         [dict(pid=0,kind=None,rss=None)]):
            broken=queue_rows()
            for row in broken['rows']:
                row['instrument_children']=children
            self.assertTrue(queue_pressure_failures(broken,queue_measurements()),children)

        # THE ROW A CAPACITY CELL ACTUALLY CARRIED (2026-10-05, M-290 amended),
        # refused BY NAME and beside a good lyric child. Alone it would fail the
        # RSS-overlap proof whatever the validator made of it, because an
        # 'other' child never counts, so the loop above cannot pin it. The
        # contract stays; the sampler (`childRow`) declares such a child
        # unknown whole instead.
        half=queue_rows()
        for row in half['rows']:
            row['instrument_children']=[good.copy(),dict(pid=41,kind='other',rss=None)]
        problems=queue_pressure_failures(half,queue_measurements())
        self.assertTrue(any('measurements are invalid' in p for p in problems),problems)

        # And two measured lyric children still collide, so excluding the
        # unidentified ones did not take the duplicate check away with it.
        duplicate=queue_rows()
        for row in duplicate['rows']:
            row['instrument_children']=[good.copy(),dict(pid=790,kind='worker',rss=700000000),
                                        unmeasured.copy()]
        problems=queue_pressure_failures(duplicate,queue_measurements())
        self.assertTrue(any('duplicate heavy lyric processes' in p for p in problems),problems)

    def test_queue_control_uses_parent_owned_process_and_preserves_restart_evidence(self):
        import json, tempfile
        from pathlib import Path
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as tmp:
            runtime=ResidentRuntime.__new__(ResidentRuntime)
            runtime.directory=Path(tmp); runtime.child=Mock(pid=123)
            runtime.measurement_active=False; runtime.record={'queue_measurements':{}}
            proc=Mock(pid=456); proc.poll.return_value=None
            identity='24/20260908/cold'
            runtime.begin_measurement(identity,proc)
            self.assertEqual(json.loads((runtime.directory/'queue-request.json').read_text()),
                             {'id':identity,'active':True,'instrument_pid':456})
            with self.assertRaises(RuntimeError):
                runtime.begin_measurement(identity,proc)
            evidence=queue_rows()
            (runtime.directory/'queue-pressure.json').write_text(json.dumps(evidence))
            runtime.end_measurement()
            self.assertFalse(runtime.measurement_active)
            self.assertEqual(runtime.record['queue_measurements'],queue_measurements())
            self.assertEqual(runtime.record['queue_pressure'],evidence)
            runtime.child=Mock(pid=124)  # recovery preserves previously observed evidence
            runtime.collect_queue()
            evidence['rows'][0]['server_pid']=999
            (runtime.directory/'queue-pressure.json').write_text(json.dumps(evidence))
            with self.assertRaises(RuntimeError):
                runtime.collect_queue()

    def test_a_late_receipt_from_the_observed_process_is_kept_and_a_strangers_refused(self):
        # CI run 34645027230: the old server finished the 'full' phase it was
        # inside when the request went inactive and wrote one more row after
        # the parent's last look; the restart then refused its own evidence.
        import json, tempfile
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as tmp:
            runtime=ResidentRuntime.__new__(ResidentRuntime)
            runtime.directory=Path(tmp); runtime.child=Mock(pid=123)
            runtime.measurement_active=False; runtime.record={'queue_measurements':{}}
            evidence=queue_rows()
            (runtime.directory/'queue-pressure.json').write_text(json.dumps(evidence))
            runtime.collect_queue()
            runtime.child=Mock(pid=124)  # restarted; pid 123 is the observed one
            late=copy.deepcopy(evidence)
            late['rows'].append(copy.deepcopy(late['rows'][-1]))
            (runtime.directory/'queue-pressure.json').write_text(json.dumps(late))
            runtime.collect_queue()
            self.assertEqual(runtime.record['queue_pressure'],late)
            for tamper in (lambda e: e['rows'].__setitem__(0,{**e['rows'][0],'wall_ms':1.}),   # rewrites history
                           lambda e: e.__setitem__('server_pid',999),                          # another process
                           lambda e: e['rows'].append({**e['rows'][-1],'server_pid':999}),     # a stranger's row
                           lambda e: e.__setitem__('extra',1),                                 # a new field
                           lambda e: e['rows'].pop()):                                         # fewer rows
                foreign=copy.deepcopy(late); tamper(foreign)
                (runtime.directory/'queue-pressure.json').write_text(json.dumps(foreign))
                with self.assertRaises(RuntimeError, msg=repr(foreign)[:80]):
                    runtime.collect_queue()
                self.assertEqual(runtime.record['queue_pressure'],late)

    def test_final_probe_after_instrument_exit_cannot_supply_overlap(self):
        good=queue_rows()
        final=copy.deepcopy(good['rows'][-1]); final['instrument_alive']=False
        good['rows'].append(final)
        self.assertEqual(queue_pressure_failures(good,queue_measurements()),[])
        good['rows']=good['rows'][:2]+[final]
        self.assertTrue(queue_pressure_failures(good,queue_measurements()))

    def test_live_run_cache_must_reach_its_declared_load(self):
        self.assertEqual(run_store_evidence_failures(retained_runs()), [])
        for patch in ({'records':63},{'records':float('nan')},{'worker_bytes_min':1},
                      {'worker_bytes_max':500000},{'declaration_bytes_min':1},
                      {'all_codec_roundtrips_verified':False},{'state_wire_bytes':0},
                      {'checkpoint_wire_bytes':None},{'queue':{}},
                      # The load must have filled the cache's lyric text budget:
                      # one unit short is not its worst case, and a missing
                      # figure is not a measurement.
                      {'loaded_text_units':11852799},{'text_budget_units':None},
                      {'fill_chars_per_line':0}):
            broken=retained_runs(); broken.update(patch)
            self.assertTrue(run_store_evidence_failures(broken), patch)
        broken=retained_runs(); broken['queue']['active']=True
        self.assertTrue(run_store_evidence_failures(broken))

    def test_valid_complete_control(self):
        for mode in ('cold', 'worker'):
            self.assertEqual(validate_measurement(measured(mode)), [])
        self.assertEqual(percentile([10, 20, 30], .95), 30)
        self.assertIsNone(percentile([], .95))

    def test_missing_grade_or_repair_is_not_capacity(self):
        for verb in ('grade', 'revise'):
            value = measured()
            value['rows'] = [r for r in value['rows'] if r['verb'] != verb]
            self.assertTrue(validate_measurement(value))

    def test_journal_and_real_exit_required(self):
        for patch in ({'checkpoint_valid': False}, {'exit_code': 2}):
            value = measured()
            value['rows'][3].update(patch)
            self.assertTrue(validate_measurement(value))
        value = measured()
        value['ok'] = False
        self.assertTrue(validate_measurement(value))

    def test_declared_peak_wall_and_retained_growth(self):
        for field, bad in [('peak_mb', 1792.01), ('wall_s', 600.01),
                           ('wall_s', float('nan')), ('peak_mb', None)]:
            value = measured()
            value['rows'][2][field] = bad
            self.assertTrue(validate_measurement(value))
        value = measured('worker')
        value['growth_mb'] = 128.01
        self.assertTrue(validate_measurement(value))

    def test_unknown_modes_and_boolean_measurements_fail(self):
        value = measured()
        value['mode'] = 'unknown'
        self.assertTrue(validate_measurement(value))
        for field in ('wall_s', 'peak_mb'):
            value = measured()
            value['rows'][2][field] = True
            self.assertTrue(validate_measurement(value))

    def test_no_memory_or_status_can_be_inferred_from_exit(self):
        for key, value in [('typed', False), ('machine_status', 'journal_capacity'), ('coverage', None), ('refusals', 0)]:
            result = measured()
            result['rows'][2][key] = value
            self.assertTrue(validate_measurement(result))
        for value in (None, 0, True, float('nan')):
            result = measured('worker')
            result['rows'][3]['retained_mb'] = value
            self.assertTrue(validate_measurement(result))
        result = measured('worker')
        result['round_retained_mb'] = [600., 900., 620.]
        result['rows'][5]['retained_mb'] = 900.
        self.assertTrue(validate_measurement(result))
        result = measured()
        result['rows'][3].update(exit_code=3, stop='uncertified', machine_status='finished')
        self.assertTrue(validate_measurement(result))  # never reached deferred proposal

    def test_completed_unjudgeable_grade_is_capacity_but_not_quality(self):
        result = measured()
        result['rows'][2]['exit_code'] = 2
        self.assertEqual(validate_measurement(result), [])
        self.assertIs(result['rows'][2]['quality_certified'], False)
        for patch in ({'machine_status':'refused'}, {'authenticated':False}, {'coverage':{}}, {'quality_certified':True}):
            broken=copy.deepcopy(result); broken['rows'][2].update(patch)
            self.assertTrue(validate_measurement(broken))
        broken=copy.deepcopy(result); broken['rows'][2]['coverage']['pairs_judged']=1
        self.assertTrue(validate_measurement(broken))
        import json
        self.assertEqual(_machine_result('  lyric result: '+json.dumps({'version':1,'status':'graded','transport_token':'wrong'})), {})
        self.assertEqual(_machine_result('  lyric result: '+json.dumps({'version':1,'status':'graded','transport_token':CONTROL_TOKEN}))['status'], 'graded')

    def test_python_component_cannot_qualify_combined_runtime(self):
        good = dict(startup_ok=True, recovery_ok=True, signing_key_stable=True, server_stopped=True,
                    lazy_bridge_verified=True, errors=[], probe_count=6, replays=2, catalog_reads=2,
                    concurrent_replays=1, startup_s=3., recovery_s=11., peak_rss_mib=800.,
                    node_version='v22.23.2', receipts={'bytes':238.,'max_bytes':256.,'max_record_bytes':18.},
                    run_store=retained_runs(),queue_pressure=queue_rows(),queue_measurements=queue_measurements(),
                    library=library_record(), library_recovery=library_record())
        self.assertEqual(runtime_evidence_failures(good), [])
        unconfigured=copy.deepcopy(good)
        unconfigured['library']=unconfigured['library_recovery']=library_record(stores={'search':False,'export':False,'corpus':False}, state='absent', search_ready=False, corpus='absent')
        self.assertEqual(runtime_evidence_failures(unconfigured), [])
        # 3PO's #544 review: absent evidence is a failure, not a pass, and an
        # exports-only Library is configured.
        for key in ('library', 'library_recovery'):
            missing=copy.deepcopy(good); del missing[key]
            self.assertTrue(runtime_evidence_failures(missing), key)
        exports_only=library_record(stores={'search':False,'export':True,'corpus':False}, state='failed', failures=['exports'], search_ready=False, corpus='absent')
        self.assertTrue(library_evidence_failures(exports_only, 'library'))
        self.assertEqual(library_evidence_failures(dict(exports_only, state='ready', failures=[]), 'library'), [])
        for patch in ({'configured':False}, {'stores':{'search':True}}, {'corpus':'failed'}, {'corpus':None},
                      {'failures':['corpus']}, {'state':'not_loaded'}, {'search_ready':False}):
            self.assertTrue(library_evidence_failures(dict(library_record(), **patch), 'library'), patch)
        self.assertTrue(library_evidence_failures(dict(unconfigured['library'], state='ready'), 'library'))
        for patch in ({'lazy_bridge_verified':False},{'startup_ok':False},{'recovery_ok':False},
                      {'concurrent_replays':0},{'peak_rss_mib':None},{'peak_rss_mib':float('nan')},
                      {'startup_s':float('nan')},{'recovery_s':31.},{'signing_key_stable':False},
                      {'server_stopped':False},{'node_version':'v24.1.0'},
                      {'queue_pressure':{}},{'queue_measurements':{}},
                      {'errors':['resident server died']},{'receipts':{'bytes':1,'max_bytes':256}},
                      {'receipts':{'bytes':238.,'max_bytes':256.}},
                      {'receipts':{'bytes':220.,'max_bytes':256.,'max_record_bytes':18.}},
                      {'library':library_record(state='failed', failures=['search'], search_ready=False)},
                      {'library_recovery':library_record(state='not_loaded')},
                      {'library':None}, {'library_recovery':{}}):
            broken=copy.deepcopy(good); broken.update(patch)
            self.assertTrue(runtime_evidence_failures(broken), patch)
        self.assertTrue(runtime_evidence_failures({}))

    def test_owned_process_groups_close_on_cancellation_and_leader_exit(self):
        import subprocess, sys, signal
        from unittest.mock import Mock, patch, call
        child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'],
                                 start_new_session=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            terminate_measurement(child)
            self.assertEqual(child.returncode, -signal.SIGKILL)
            self.assertTrue(child.stdout.closed and child.stderr.closed)
        finally:
            if child.poll() is None:
                child.kill(); child.wait(timeout=5)
        runtime = ResidentRuntime.__new__(ResidentRuntime)
        runtime.child = Mock(pid=12345)
        runtime.child.poll.return_value = 0  # leader exited; group can still have children
        runtime.group_open = True
        runtime.log = None
        with patch('lyrics_capacity_runtime.os.killpg') as kill:
            runtime.stop_child()
            self.assertEqual(kill.call_args_list, [call(12345,signal.SIGTERM),call(12345,signal.SIGKILL)])
            runtime.stop_child()
            self.assertEqual(kill.call_count, 2)  # never signal a later reused group ID
        preparer = Mock(pid=12346)
        preparer.communicate.side_effect = SystemExit(143)
        with patch('lyrics_capacity_runtime.subprocess.Popen', return_value=preparer), \
             patch('lyrics_capacity_runtime.os.killpg') as kill:
            with self.assertRaises(SystemExit):
                runtime._prepare(['unused'])
            kill.assert_called_once_with(12346,signal.SIGKILL)
            preparer.wait.assert_called_once()
            preparer.stdout.close.assert_called_once()
            preparer.stderr.close.assert_called_once()

    def test_pending_requires_real_record_and_draft(self):
        machine = dict(status='suspended', exit=4, plan_lines=2)
        state = dict(version=1, accepted_lines=['one two','three four'], answered={'propose': [], 'propose_group': []},
                     pending=dict(kind='propose', record={'line':1, 'draft':hashlib.md5(b'one two\nthree four').hexdigest()[:12]}, prompt='write the line', answer=None))
        self.assertTrue(_checkpoint_valid(state,4,machine,2))
        for field,value in [('kind','made_up'), ('record',{}), ('answer','five')]:
            broken=copy.deepcopy(state); broken['pending'][field]=value
            self.assertFalse(_checkpoint_valid(broken,4,machine,2))
        self.assertFalse(_checkpoint_valid(state,4,{},2))
        self.assertFalse(_checkpoint_valid(state,4,machine,24))
        self.assertEqual(_machine_result('exit 3 but no result'), {})

    def test_worker_requires_all_declared_rounds(self):
        value = measured('worker')
        value['rows'] = copy.deepcopy(value['rows'][:2])
        self.assertTrue(validate_measurement(value))


class CapacitySourceIdentity(unittest.TestCase):
    """The warm worker runs every worker-mode cell, so capacity evidence taken
    before a worker-only change must not stand for the code after it."""

    def test_a_worker_only_change_changes_the_capacity_identity(self):
        from check_lyrics_capacity import source_identity
        before = source_identity()
        self.assertIn('mcp/worker.py', before)
        real = Path.read_bytes
        def edited(path):
            data = real(path)
            return data + b'\n# edited\n' if path.as_posix().endswith('mcp/worker.py') else data
        with patch.object(Path, 'read_bytes', edited):
            after = source_identity()
        self.assertNotEqual(before['mcp/worker.py'], after['mcp/worker.py'])
        self.assertEqual({k: v for k, v in before.items() if k != 'mcp/worker.py'},
                         {k: v for k, v in after.items() if k != 'mcp/worker.py'})
        self.assertNotEqual(before, after)


class CapacitySourceClosure(unittest.TestCase):
    """The identity is every repository module the measured runtime loads,
    derived from its entry points, not a hand-picked list (#612/#664 R-3)."""

    def test_checkout_projection_matches_the_assembled_source_tree(self):
        import tempfile
        import shutil
        import check_lyrics_capacity as matrix
        from merge_lyrics_capacity import runtime_modules
        root = matrix.ROOT
        shipped = set(runtime_modules(root / 'lyric-harness'))
        full = matrix.source_closure()
        projected = matrix.source_closure(harness_modules=shipped)
        # A module the checkout reaches and the image does not ship. It was
        # `lyric-harness/battery.py` until that file was deleted (2026-12-08).
        self.assertIn('lyric-harness/quality/test_phrase_commonplace.py', full)
        self.assertNotIn('lyric-harness/quality/test_phrase_commonplace.py', projected)
        expected = {name: hashlib.sha256((root / name).read_bytes()).hexdigest()
                    for name in projected}
        with tempfile.TemporaryDirectory() as tmp:
            staged = Path(tmp)
            # Reproduce the assembler's source selection, without assets,
            # Docker, network, workloads or copying corpus content.
            for name in full:
                source = root / name
                if name.startswith('lyric-harness/') and source not in shipped:
                    continue
                target = staged / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
            with patch.object(matrix, 'ROOT', staged):
                actual = matrix.source_identity()
                self.assertEqual(actual, expected)
                # A missing shipped module must not silently shrink what the
                # checkout validator expects from the measured image.
                (staged / 'mcp/worker.py').unlink()
                self.assertNotEqual(set(matrix.source_identity()), set(expected))

    def test_the_closure_covers_grid_and_the_old_hand_picked_list(self):
        from check_lyrics_capacity import source_closure, source_identity
        closure = set(source_closure())
        self.assertEqual(set(source_identity()), closure)
        # The module the hand-picked list missed, which #676/#677 change.
        self.assertIn('lyric-harness/quality/grid.py', closure)
        # Every file the old list named stays covered.
        for name in ('lyric-harness/lyric_harness.py', 'lyric-harness/quality/plan.py',
                     'lyric-harness/quality/revise.py', 'lyric-harness/quality/relations.py',
                     'mcp/server_http.js', 'mcp/job_store.js', 'mcp/run_store.js',
                     'mcp/state_codec.js', 'mcp/python_bridge.js', 'mcp/worker.py',
                     'scripts/measure_verb_memory.py', 'scripts/check_lyrics_capacity.py',
                     'scripts/lyrics_capacity_runtime.py', 'scripts/seed_lyrics_capacity_receipts.mjs',
                     'scripts/lyrics_capacity_server.mjs', 'scripts/lyrics_capacity_queue.mjs'):
            self.assertIn(name, closure)

    def test_every_module_importing_the_harness_loads_is_in_the_closure(self):
        """An independent oracle: what Python actually loads when the harness
        and the verbs' main lyric modules are imported, read from sys.modules,
        never from the static analyser."""
        import subprocess
        from check_lyrics_capacity import ROOT, source_closure
        probe = (
            "import os, sys, json\n"
            "sys.path.insert(0, os.getcwd())\n"
            "import importlib, lyric_harness\n"
            "for name in ('quality.plan', 'quality.revise', 'quality.relations', 'quality.grid'):\n"
            "    importlib.import_module(name)\n"
            "root = os.path.abspath('..')\n"
            "print(json.dumps(sorted({os.path.relpath(os.path.abspath(m.__file__), root)\n"
            "    for m in list(sys.modules.values()) if getattr(m, '__file__', None)\n"
            "    and os.path.abspath(m.__file__).startswith(root + os.sep)})))\n")
        out = subprocess.run([sys.executable, '-I', '-c', probe], cwd=ROOT / 'lyric-harness',
                             capture_output=True, text=True, timeout=120, check=True)
        loaded = set(json.loads(out.stdout.strip().splitlines()[-1]))
        self.assertIn('lyric-harness/lyric_harness.py', loaded)
        self.assertGreater(len(loaded), 5)
        self.assertEqual(loaded - set(source_closure()), set())

    def test_the_resolver_on_a_hand_built_tree(self):
        """Lazy, relative, from-package and dynamic JS imports are followed;
        standard-library and package specifiers are not; data is not a module."""
        import tempfile
        import check_lyrics_capacity as matrix
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = {
                'h/main.py': 'import os\nimport pkg.a\ndef late():\n    from pkg import b\n',
                'h/pkg/__init__.py': '',
                'h/pkg/a.py': 'from . import c\nfrom .d import thing\n',
                'h/pkg/b.py': 'import json\n',
                'h/pkg/c.py': '',
                'h/pkg/d.py': 'thing = 1\n',
                'h/pkg/unused.py': '',
                'h/data.json': '{}',
                'w/s.js': "import fs from 'node:fs';\nimport { m } from './m.js';\n"
                          "export async function f() { return import('./n.mjs'); }\n",
                'w/m.js': "export const m = 1;\n",
                'w/n.mjs': "export default 2;\n",
                'w/unused.js': '',
            }
            for name, text in files.items():
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text(text)
            with patch.object(matrix, 'ROOT', root.resolve()), \
                 patch.object(matrix, 'SOURCE_ENTRIES', ('h/main.py', 'w/s.js')), \
                 patch.object(matrix, 'PYTHON_ROOTS', ('h',)):
                closure = matrix.source_closure()
        self.assertEqual(closure, sorted([
            'h/main.py', 'h/pkg/__init__.py', 'h/pkg/a.py', 'h/pkg/b.py', 'h/pkg/c.py',
            'h/pkg/d.py', 'w/m.js', 'w/n.mjs', 'w/s.js']))


    def test_launched_scripts_are_in_the_closure(self):
        """A script the runtime runs as a subprocess or worker is not imported,
        so neither the import walk nor a sys.modules probe can see it (3PO on
        #680: runtime_assets.js runs quality/verify_capacity.py)."""
        from check_lyrics_capacity import source_closure
        closure = set(source_closure())
        for name in ('lyric-harness/quality/verify_capacity.py',   # runtime_assets.js spawn
                     'lyric-harness/quality/release_assets.py',    # runtime_assets.js spawn
                     'mcp/reader_source_worker.js',                # reader_scheduler.js Worker
                     'mcp/library_export_worker.js'):              # library export Worker
            self.assertIn(name, closure)

    def test_a_launched_scripts_bytes_move_the_identity(self):
        """On a hand-built tree: a script named only as a spawn argument joins
        the closure, its bytes move the identity, and prose naming a file (a
        comment, a backticked mention) or a literal naming no file adds nothing."""
        import tempfile
        import check_lyrics_capacity as matrix
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = {
                'w/s.js': "import { spawn } from 'node:child_process';\n"
                          "const root = new URL('../h/', import.meta.url);\n"
                          "// see `h/q/cited.py` and h/q/cited.py\n"
                          "spawn('python3', [path.join(root, 'q/v.py'), 'q/missing.py']);\n",
                'h/q/v.py': 'print(1)\n',
                'h/q/cited.py': '',
            }
            for name, text in files.items():
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text(text)
            with patch.object(matrix, 'ROOT', root.resolve()), \
                 patch.object(matrix, 'SOURCE_ENTRIES', ('w/s.js',)), \
                 patch.object(matrix, 'PYTHON_ROOTS', ('h',)):
                closure = matrix.source_closure()
                before = matrix.source_identity()
                (root / 'h/q/v.py').write_text('print(2)\n')
                after = matrix.source_identity()
        self.assertEqual(closure, ['h/q/v.py', 'w/s.js'])
        self.assertNotEqual(before['h/q/v.py'], after['h/q/v.py'])
        self.assertNotEqual(before, after)


class ResidentMemoryReading(unittest.TestCase):
    """The envelope is gated on what it has to HOLD, not on what the kernel
    happens to be caching (M-269). The arithmetic is small and the failure
    it prevents was a green commit going red on the next runner, so every
    branch of it is pinned: the subtraction, the shmem add-back, the zero
    clamp, the fallback when memory.stat cannot say, and the absence of a
    reading at all."""

    STAT = 'anon 700000000\nfile 900000000\nkernel 50000000\nshmem 100000000\nfile_mapped 1\n'

    def test_reclaimable_file_cache_is_left_out_and_shmem_is_kept(self):
        from check_lyrics_capacity import memory_stat, resident_bytes
        stat = memory_stat(self.STAT)
        self.assertEqual(stat['file'], 900000000)
        self.assertEqual(stat['shmem'], 100000000)
        resident, current, accounting = resident_bytes(current=1_800_000_000, stat=stat)
        self.assertEqual(current, 1_800_000_000)
        self.assertEqual(resident, 1_800_000_000 - (900000000 - 100000000))
        self.assertEqual(accounting, 'current-minus-reclaimable-file')

    def test_without_memory_stat_the_reading_is_the_raw_figure_and_says_so(self):
        """Either required row missing is the WHOLE fallback: resident is
        memory.current unmodified, current is memory.current, and the label
        says so. Each component is dropped on its own and the whole tuple is
        pinned, because a label alone passes a reading that subtracted the
        one row it did have (`file` without `shmem`) under the fallback label
        -- a number that is neither the raw figure nor the cache-free one."""
        from check_lyrics_capacity import resident_bytes
        cases = {'no memory.stat': {},
                 'file only (shmem missing)': {'file': 900_000_000},
                 'shmem only (file missing)': {'shmem': 100_000_000}}
        for label, stat in cases.items():
            with self.subTest(label):
                self.assertEqual(resident_bytes(current=1_800_000_000, stat=stat),
                                 (1_800_000_000, 1_800_000_000, 'cgroup-current'))

    def test_a_cache_larger_than_current_clamps_the_reading_at_zero(self):
        """memory.current and memory.stat are two separate reads, so supplied
        counters can imply more reclaimable cache than the cgroup holds. The
        subtraction is clamped at 0 (still labelled as the subtraction, with
        current untouched): a computed reading of zero, never a negative one,
        and not the None of a cgroup with no reading at all."""
        from check_lyrics_capacity import resident_bytes
        self.assertEqual(resident_bytes(current=500_000_000,
                                        stat={'file': 900_000_000, 'shmem': 100_000_000}),
                         (0, 500_000_000, 'current-minus-reclaimable-file'))

    def test_no_cgroup_reading_is_none_not_zero(self):
        from check_lyrics_capacity import resident_bytes
        # None requests a live read; isolate the unavailable-reading case
        # from whether this test runner itself has a readable cgroup.
        with patch('check_lyrics_capacity.cgroup_bytes', return_value=None):
            self.assertEqual(resident_bytes(current=None, stat={'file': 1, 'shmem': 0}), (None, None, 'unavailable'))

    def test_the_progress_sampler_keeps_the_largest_resident_reading(self):
        import check_lyrics_capacity as matrix
        readings = iter([(500, 900), (800, 1500), (300, 700)])
        with patch.object(matrix, 'resident_bytes', side_effect=lambda **_: (*next(readings), 'current-minus-reclaimable-file')):
            progress = matrix.MeasurementProgress('t')
            for _ in range(3):
                progress.sample()
        self.assertEqual(progress.resident_peak, 800)
        self.assertEqual(progress.samples, 3)
        self.assertEqual(progress.accounting, 'current-minus-reclaimable-file')


class PeakInstrumentation(unittest.TestCase):
    """#656: the breakdown recorded beside the gated peak comes from the very
    sample that set it, a counter the kernel lacks reads 'unavailable', and the
    gated number itself is computed exactly as before."""

    def readings(self, matrix, samples):
        """Patch the cgroup reads so each sample() sees the next (current, stat)."""
        feed = iter(samples)
        state = {}
        def cgroup(name):
            if name == 'memory.current':
                state['current'], state['stat'] = next(feed)
                return state['current']
            return 2_000_000_000 if name == 'memory.peak' else None
        return (patch.object(matrix, 'cgroup_bytes', side_effect=cgroup),
                patch.object(matrix, 'memory_stat', side_effect=lambda: state['stat']),
                patch.object(matrix, 'memory_events', return_value={'max': 1, 'oom_kill': 0}),
                patch.object(matrix, 'process_rss', return_value=300 * 2**20))

    def test_breakdown_is_the_peak_samples_own(self):
        import check_lyrics_capacity as matrix
        samples = [(1_500, {'file': 600, 'shmem': 100, 'anon': 700, 'kernel': 150, 'slab_reclaimable': 90}),
                   (1_900, {'file': 500, 'shmem': 100, 'anon': 1_200, 'kernel': 160, 'slab_reclaimable': 95}),
                   (1_800, {'file': 900, 'shmem': 100, 'anon': 800, 'kernel': 140, 'slab_reclaimable': 80})]
        a, b, c, d = self.readings(matrix, samples)
        with a, b, c, d:
            progress = matrix.MeasurementProgress('t', node_pid=lambda: 4242)
            for _ in samples:
                progress.sample()
            record = progress.instrumentation()
        self.assertEqual(progress.resident_peak, 1_900 - (500 - 100))   # unchanged rule
        peak = record['peak_sample']
        self.assertEqual(peak['resident_bytes'], progress.resident_peak)
        self.assertEqual(peak['current_bytes'], 1_900)
        self.assertEqual(peak['memory_stat']['anon'], 1_200)
        self.assertEqual(peak['memory_stat']['slab_reclaimable'], 95)
        self.assertEqual(peak['memory_stat']['percpu'], 'unavailable')
        self.assertEqual(peak['node_rss'], {'pid': 4242, 'bytes': 300 * 2**20, 'scope': matrix.NODE_RSS_SCOPE})
        self.assertEqual(record['cache_estimate_bytes'], [500, 400, 800])
        self.assertEqual(record['sample_count'], 3)
        self.assertEqual(record['memory_events_delta'], {'max': 0, 'oom_kill': 0})

    def test_missing_counters_and_process_read_unavailable_not_zero(self):
        import check_lyrics_capacity as matrix
        a, b, c, d = self.readings(matrix, [(1_000, {})])
        with a, b, c, patch.object(matrix, 'process_rss', return_value=None), \
             patch.object(matrix, 'memory_events', return_value={}):
            progress = matrix.MeasurementProgress('t')
            progress.sample()
            record = progress.instrumentation()
        peak = record['peak_sample']
        self.assertEqual(peak['accounting'], 'cgroup-current')
        self.assertTrue(all(v == 'unavailable' for v in peak['memory_stat'].values()))
        self.assertEqual(peak['node_rss']['pid'], 'unavailable')
        self.assertEqual(peak['node_rss']['bytes'], 'unavailable')
        self.assertEqual(record['memory_events_delta'], 'unavailable')
        self.assertEqual(record['mean_sample_interval_s'], 'unavailable')
        self.assertEqual(record['cache_estimate_bytes'], [])
        self.assertEqual(record['cache_estimate_unavailable_samples'], 1)

    def test_fallback_readings_are_not_cache_estimates(self):
        """A memory.stat without `file` or without `shmem` falls back to
        resident = current; that zero must not enter the cache median.

        AND ONE EXECUTION CAN MIX MODES (#612, #661). Here the peak (1_200)
        is a fallback reading between two that subtracted the cache (the
        first and the last), so a label taken from the sample before or after
        the peak is wrong, and two labels are recorded, each describing its
        own reading: the
        peak sample's `accounting` is the mode of the sample that set the
        peak, and the row-level `progress.accounting` (what the memory-trace
        row records) is the LAST sample's mode, the one that row's
        `current_bytes` comes from. A last sample with no reading at all is
        recorded as 'unavailable' with None figures, never zeros, and moves
        neither the peak, nor its label, nor the counts."""
        import check_lyrics_capacity as matrix
        samples = [(1_000, {'file': 300, 'shmem': 50}), (1_200, {'file': 400}),
                   (1_100, {'shmem': 50}), (1_050, {'file': 250, 'shmem': 50})]
        a, b, c, d = self.readings(matrix, samples)
        with a, b, c, d:
            progress = matrix.MeasurementProgress('t')
            # Explicit sample times, one second apart, so the timing
            # assertions below cannot pass by sub-millisecond rounding.
            returned = [progress.sample(now=progress.started + i)
                        for i, _ in enumerate(samples, 1)]
            # A copy: the record holds the live peak_sample dict, and the
            # sample below must not be able to rewrite what was recorded here.
            record = copy.deepcopy(progress.instrumentation())
            gated, row_accounting = progress.resident_peak, progress.accounting
            # One more sample with nothing readable: no memory.current, no memory.stat.
            with patch.object(matrix, 'cgroup_bytes', return_value=None), \
                 patch.object(matrix, 'memory_stat', return_value={}):
                unreadable = progress.sample(now=progress.started + 5)
            after = progress.instrumentation()
        self.assertEqual(record['sampled_seconds'], 4.0)
        self.assertEqual(record['cache_estimate_bytes'], [250, 200])
        self.assertEqual(record['cache_estimate_unavailable_samples'], 2)
        self.assertEqual(record['sample_count'], 4)
        # The gate's own conservative fallback is unchanged: 1_200 counted whole.
        self.assertEqual(gated, 1_200)
        # The peak's label is its OWN sample's: 1_200 was read with no `shmem`.
        peak = record['peak_sample']
        self.assertEqual((peak['resident_bytes'], peak['current_bytes'], peak['accounting']),
                         (1_200, 1_200, 'cgroup-current'))
        # The row's label is the LAST sample's, the one its current_bytes is
        # read from: resident 1_050 - (250 - 50) = 850, raw current 1_050.
        self.assertEqual(row_accounting, 'current-minus-reclaimable-file')
        self.assertEqual(returned[-1], (850, 1_050))
        # No reading: None, not 0, labelled as such (as the boundary sample it
        # would give the row current_bytes None under 'unavailable'); the peak
        # and its label stand.
        self.assertEqual(unreadable, (None, None))
        self.assertEqual(progress.accounting, 'unavailable')
        self.assertEqual(progress.resident_peak, 1_200)
        self.assertEqual(after['peak_sample']['accounting'], 'cgroup-current')
        self.assertEqual(after['peak_sample'], record['peak_sample'])
        # Neither a cache estimate nor a fallback reading, and not a sample.
        self.assertEqual(after['cache_estimate_bytes'], [250, 200])
        self.assertEqual(after['cache_estimate_unavailable_samples'], 2)
        self.assertEqual(after['sample_count'], 4)
        self.assertEqual(after['sampled_seconds'], record['sampled_seconds'])

    def test_events_delta_never_assumes_a_zero_baseline(self):
        from check_lyrics_capacity import events_delta
        self.assertEqual(events_delta({'max': 2, 'low': 1}, {'max': 5, 'oom_kill': 1}),
                         {'low': 'unavailable', 'max': 3, 'oom_kill': 'unavailable'})
        self.assertEqual(events_delta({}, {'max': 1}), 'unavailable')
        self.assertEqual(events_delta({'max': 1}, {}), 'unavailable')

    def test_no_reading_records_no_peak_sample(self):
        import check_lyrics_capacity as matrix
        with patch.object(matrix, 'read', return_value=None):
            progress = matrix.MeasurementProgress('t')
            progress.sample()
            self.assertEqual(progress.instrumentation()['peak_sample'], 'unavailable')
            self.assertIsNone(progress.resident_peak)

    def test_process_rss_reads_vmrss(self):
        import check_lyrics_capacity as matrix
        with patch.object(matrix, 'read', return_value='Name:\tnode\nVmRSS:\t  2048 kB\n'):
            self.assertEqual(matrix.process_rss(7), 2048 * 1024)
        with patch.object(matrix, 'read', return_value=None):
            self.assertIsNone(matrix.process_rss(7))
        self.assertIsNone(matrix.process_rss(None))


class NodeMemoryBreakdown(unittest.TestCase):
    """#612: the peak sample carries the resident server's own published
    process.memoryUsage() and startup phase; anything it cannot trust reads
    'unavailable', never zeros, and the gated peak is untouched."""

    RECORD = {'version': 1, 'pid': 4242, 'wall_ms': 1_000_000_000_000, 'uptime_ms': 42_100,
              'phase': 'serving', 'phases': {'module_body': 900, 'loading_prepared': 950,
                                             'prepared_loaded': 9_800, 'importing_server': 9_810,
                                             'serving': 21_400},
              'memory': {'rss': 1_200_000_000, 'heapTotal': 600_000_000, 'heapUsed': 550_000_000,
                         'external': 90_000_000, 'arrayBuffers': 40_000_000}}

    def write(self, record):
        import tempfile
        d = tempfile.mkdtemp()
        path = Path(d) / 'node-memory.json'
        path.write_text(record if isinstance(record, str) else json.dumps(record))
        return path

    def test_published_fields_reach_the_peak_sample(self):
        import check_lyrics_capacity as matrix
        path = self.write(self.RECORD)
        feed = iter([(1_500, {'file': 600, 'shmem': 100}), (1_900, {'file': 500, 'shmem': 100})])
        state = {}
        def cgroup(name):
            if name == 'memory.current':
                state['current'], state['stat'] = next(feed)
                return state['current']
            return None
        with patch.object(matrix, 'cgroup_bytes', side_effect=cgroup), \
             patch.object(matrix, 'memory_stat', side_effect=lambda: state['stat']), \
             patch.object(matrix, 'memory_events', return_value={'oom_kill': 0}), \
             patch.object(matrix, 'process_rss', return_value=1_190_000_000), \
             patch.object(matrix.time, 'time', return_value=1_000_000_000.4):
            progress = matrix.MeasurementProgress('t', node_pid=lambda: 4242, node_memory_path=path)
            progress.sample()
            progress.sample()
            peak = progress.instrumentation()['peak_sample']
            with patch('builtins.print') as printed:
                progress.report_peak()
        self.assertEqual(progress.resident_peak, 1_900 - (500 - 100))   # gate unchanged
        node = peak['node_memory']
        for field, value in self.RECORD['memory'].items():
            self.assertEqual(node[field], value)
        self.assertEqual(node['phase'], 'serving')
        self.assertEqual(node['uptime_ms'], 42_100)
        self.assertEqual(node['phases_ms']['prepared_loaded'], 9_800)
        self.assertEqual(node['age_s'], 0.4)
        self.assertIn('node_heapUsed=550000000', printed.call_args[0][0])
        self.assertIn('node_phase=serving', printed.call_args[0][0])

    def test_untrustworthy_records_are_unavailable_not_zero(self):
        from check_lyrics_capacity import node_memory
        missing = Path('/nonexistent/node-memory.json')
        cases = {
            'no file': (missing, 4242),
            'no path': (None, 4242),
            'no server pid': (self.write(self.RECORD), None),
            'another process': (self.write(self.RECORD), 9999),
            'not JSON': (self.write('{"version": 1, "pid": 42'), 4242),
            'zero rss': (self.write({**self.RECORD, 'memory': {**self.RECORD['memory'], 'rss': 0}}), 4242),
            'a field missing': (self.write({**self.RECORD, 'memory': {'rss': 5}}), 4242),
            'a field not an integer': (self.write({**self.RECORD, 'memory': {
                **self.RECORD['memory'], 'heapUsed': '550'}}), 4242),
            'wrong version': (self.write({**self.RECORD, 'version': 2}), 4242),
        }
        for label, (path, pid) in cases.items():
            with self.subTest(label):
                self.assertEqual(node_memory(path, pid), 'unavailable')
        self.assertIsInstance(node_memory(self.write(self.RECORD), 4242), dict)

    def test_a_missing_file_in_the_peak_sample_says_unavailable(self):
        import check_lyrics_capacity as matrix
        with patch.object(matrix, 'cgroup_bytes', side_effect=lambda n: 1_000 if n == 'memory.current' else None), \
             patch.object(matrix, 'memory_stat', return_value={}), \
             patch.object(matrix, 'memory_events', return_value={}), \
             patch.object(matrix, 'process_rss', return_value=None):
            progress = matrix.MeasurementProgress('t', node_pid=lambda: 4242,
                                                  node_memory_path=Path('/nonexistent/node-memory.json'))
            progress.sample()
            peak = progress.instrumentation()['peak_sample']
            with patch('builtins.print') as printed:
                progress.report_peak()
        self.assertEqual(peak['node_memory'], 'unavailable')
        self.assertIn('node_memory=unavailable', printed.call_args[0][0])


class LeakSignature(unittest.TestCase):
    """`leak_verdict` records the signature for every run and fails only the
    run that measured the whole matrix; the readings are run 34518177848's."""

    @staticmethod
    def trace(values):
        return [{'current_bytes': v} for v in values]

    POLE = [540499968, 541159424, 569827328, 628477952]
    MIDDLE = [602054656, 613978112, 644837376, 675049472, 673619968, 657092608]

    def test_a_shard_records_its_climb_and_does_not_judge_it(self):
        from check_lyrics_capacity import leak_verdict
        signature, failure = leak_verdict(self.trace(self.POLE), whole_matrix=False)
        self.assertEqual(signature, {'boundaries': 4, 'rose_at_every_boundary': True,
                                     'judged_here': False})
        self.assertIsNone(failure)

    def test_the_whole_matrix_in_one_container_still_judges_itself(self):
        from check_lyrics_capacity import LEAK_SIGNATURE, leak_verdict
        signature, failure = leak_verdict(self.trace(self.POLE), whole_matrix=True)
        self.assertTrue(signature['judged_here'])
        self.assertEqual(failure, LEAK_SIGNATURE)

    def test_one_fall_is_a_working_set_moving_around(self):
        from check_lyrics_capacity import leak_verdict
        signature, failure = leak_verdict(self.trace(self.MIDDLE), whole_matrix=True)
        self.assertFalse(signature['rose_at_every_boundary'])
        self.assertIsNone(failure)
        # ...and the same shard's first four boundaries, alone, would have
        # been called a leak: the reading that made this a coin toss.
        self.assertTrue(leak_verdict(self.trace(self.MIDDLE[:4]), whole_matrix=True)[0]
                        ['rose_at_every_boundary'])

    def test_too_few_or_missing_boundaries_say_nothing(self):
        from check_lyrics_capacity import leak_verdict
        for values in (self.POLE[:3], [1, None, 3, 4]):
            signature, failure = leak_verdict(self.trace(values), whole_matrix=True)
            self.assertFalse(signature['rose_at_every_boundary'])
            self.assertIsNone(failure)


class ShardedCapacityMerge(unittest.TestCase):
    """The merger must refuse every way three shards can fail to be one matrix.

    Sharding the matrix bought back most of a 35.6-minute step, and it gave
    away the one thing the single process had for free: a run that could not
    finish without covering every declared size. Three containers CAN finish
    while one of them never ran. So the interesting assertions here are the
    refusals, not the happy path -- a merger that only knows how to say yes
    would let CI go green on two thirds of its evidence.

    SINCE 2026-09-10 THE UNIT DEALT IS THE (lines, seed) CELL, NOT THE SIZE
    (M-268), so the fixtures below are shards of cells and the refusals
    include the shapes only a cell deal can take: a cell measured twice by
    two shards that each look complete, a shard measuring a cell it did not
    declare, and a one-cell shard -- in which the leak signature, needing four
    boundaries, never ran at all.
    """

    @staticmethod
    def shard(cells, **over):
        from check_lyrics_capacity import LIMITS, MODES, SEEDS
        cells = [tuple(c) for c in cells]
        return {**{
            'version': 1, 'library_mode': 'loaded', 'status': 'passed', 'production_qualified': False,
            'local_supplement': False, 'sizes': sorted({size for size, _ in cells}),
            'seeds': list(SEEDS), 'cells': [list(c) for c in cells],
            'scope': 'resource capacity with explicit refusal accounting; not lyric-quality certification',
            'limits': LIMITS, 'isolation': {'production_limits_verified': True},
            'measurements': [{'lines': size, 'seed': seed, 'mode': mode, 'rows': []}
                             for size, seed in cells for mode in MODES],
            'memory_trace': [{'lines': size, 'seed': seed, 'mode': mode,
                              'peak_bytes': 1000, 'current_bytes': 900}
                             for size, seed in cells for mode in MODES],
            'library_load_memory_trace': [
                {'phase': phase, 'metric': 'sampled_resident_first_load', 'peak_bytes': 1000,
                 'instrumentation': {'sample_count': 2, 'peak_sample': {'resident_bytes': 1000}}}
                for phase in ('library', 'library_recovery')],
            'summaries': [], 'failures': [],
            'leak_signature': {'boundaries': len(cells) * len(MODES),
                               'rose_at_every_boundary': False, 'judged_here': False},
            'source_sha256': dict(producer_source_identity()),
            'source_sha256_after': dict(producer_source_identity()),
        }, **over}

    @staticmethod
    def deal():
        """The deal the workflow runs, read from the workflow -- so the
        fixture and the deal cannot drift apart (doctrine 1). Since M-282 the
        deal is `capacity-matrix.yml`'s job matrix, one runner per shard,
        each `- name:` line followed by its `cells:` line."""
        text = Path(__file__).resolve().parents[1].joinpath(
            '.github', 'workflows', 'capacity-matrix.yml').read_text(encoding='utf-8')
        from check_lyrics_capacity import parse_cells
        found = re.findall(r'^\s*-\s*name:\s*(\S+)\s*\n\s*cells:\s*(\S+)\s*$', text, re.M)
        return [(name, parse_cells(spec)) for name, spec in found]

    def complete(self):
        return [(f'capacity-{name}.json', self.shard(cells)) for name, cells in self.deal()]

    def test_the_workflow_deals_every_cell_exactly_once_across_at_least_two_cells_each(self):
        """The workflow's own deal, before any run: nine cells, once each, no
        one-cell shard. A deal that dropped a cell would still merge green
        for every OTHER reason, so this is the check that reads the deal."""
        from check_lyrics_capacity import CELLS
        deal = self.deal()
        self.assertGreaterEqual(len(deal), 2, 'capacity-matrix.yml declares no `- name:` / `cells:` shard pairs')
        dealt = [cell for _, cells in deal for cell in cells]
        self.assertEqual(sorted(dealt), sorted(CELLS))
        for name, cells in deal:
            self.assertGreaterEqual(len(cells), 2, f'{name} measures one cell; the leak signature could not run')
        self.assertEqual(len({name for name, _ in deal}), len(deal))

    def test_first_load_evidence_is_required_and_retained_by_the_merger(self):
        from merge_lyrics_capacity import merge_profile as merge
        shards = self.complete()
        report, failures = merge(shards)
        self.assertFalse(failures)
        self.assertEqual(len(report['library_load_memory_trace']), len(shards))
        shards[0][1].pop('library_load_memory_trace')
        report, failures = merge(shards)
        self.assertFalse(report['production_qualified'])
        self.assertTrue(any('first-load' in f for f in failures))

    def test_a_complete_consistent_matrix_qualifies(self):
        from merge_lyrics_capacity import merge_profile as merge
        from check_lyrics_capacity import CELLS, MODES
        report, failures = merge(self.complete())
        self.assertEqual(failures, [])
        self.assertTrue(report['production_qualified'])
        self.assertEqual(report['status'], 'passed')
        self.assertEqual(len(report['measurements']), len(CELLS) * len(MODES))
        self.assertEqual(sorted(map(tuple, report['cells'])), sorted(CELLS))
        # Never copied from a shard: no shard can be qualified alone, and each
        # one sets this False for exactly that reason.
        self.assertFalse(any(s['production_qualified'] for _, s in self.complete()))

    def test_summaries_are_derived_once_over_the_union(self):
        """A size whose seeds sit in two shards gets ONE row per (mode, verb),
        from the same function a single process uses -- not one partial row
        per shard, which is what concatenating shard summaries would give."""
        from merge_lyrics_capacity import merge_profile as merge
        from check_lyrics_capacity import SIZES, MODES, summarize_measurements
        report, failures = merge(self.complete())
        self.assertEqual(failures, [])
        keys = [(r['lines'], r['mode'], r['verb']) for r in report['summaries']]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(sorted({k[0] for k in keys}), sorted(SIZES))
        self.assertEqual(len(keys), len(SIZES) * len(MODES) * 2)
        self.assertEqual(report['summaries'], summarize_measurements(report['measurements']))

    def test_every_way_three_shards_fail_to_be_one_matrix_is_refused(self):
        """Every case names the FAILURE it is refused for, and asserts that
        one -- not merely "some failure". A case refused by an unrelated
        check would otherwise pin nothing: the review of 2026-09-10 found
        two of the merger's cell guards with no case that reached them,
        because the coverage check fired first on the shape meant for them.
        """
        from merge_lyrics_capacity import merge_profile as merge
        from check_lyrics_capacity import CELLS
        first_cell = tuple(self.complete()[0][1]['cells'][0])

        def relabel(s, **change):
            """The last shard, cells intact, its FIRST measurement mislabelled."""
            name, shard = s[-1]
            measurements = [dict(m, **change) if i == 0 else m
                            for i, m in enumerate(shard['measurements'])]
            return s[:-1] + [(name, {**shard, 'measurements': measurements})]

        def move_one(s):
            """One execution (and its boundary) moved from the first shard to
            the last: 18 executions overall, distinct, every cell covered --
            and two shards whose counts do not match their cells."""
            (a_name, a), (z_name, z) = s[0], s[-1]
            moved, moved_trace = a['measurements'][0], a['memory_trace'][0]
            a2 = {**a, 'measurements': a['measurements'][1:], 'memory_trace': a['memory_trace'][1:]}
            z2 = {**z, 'measurements': z['measurements'] + [moved],
                  'memory_trace': z['memory_trace'] + [moved_trace]}
            return [(a_name, a2)] + s[1:-1] + [(z_name, z2)]

        cases = {
            'a missing shard': (lambda s: s[:-1], 'each exactly once'),
            'a duplicated shard': (lambda s: s + [(s[0][0].replace('.json', '-again.json'), s[0][1])],
                                   'each exactly once'),
            'a cell dealt to two shards': (lambda s: s[:-1] + [
                (s[-1][0], self.shard(s[-1][1]['cells'] + [list(first_cell)]))], 'each exactly once'),
            'a shard whose cells are not declared': (lambda s: s[:-1] + [
                (s[-1][0], self.shard(s[-1][1]['cells'][:-1] + [[99, 20260908]]))],
                'are not cells of the declared matrix'),
            'a shard declaring no cells': (lambda s: s[:-1] + [
                (s[-1][0], {**s[-1][1], 'cells': []})], 'declares no cells'),
            'a shard without the cells field': (lambda s: s[:-1] + [
                (s[-1][0], {k: v for k, v in s[-1][1].items() if k != 'cells'})], 'declares no cells'),
            'a shard that declares fewer cells than it measured': (lambda s: s[:-1] + [
                (s[-1][0], {**s[-1][1], 'cells': s[-1][1]['cells'][:-1]})],
                'outside the cells it declares'),
            'a measurement at a size outside its declared cells': (
                lambda s: relabel(s, lines=99), 'outside the cells it declares'),
            'a measurement at a seed outside its declared cells': (
                lambda s: relabel(s, seed=1), 'outside the cells it declares'),
            'a measurement in a mode nobody declared': (
                lambda s: relabel(s, mode='hot'), 'outside the cells it declares'),
            'two shards whose counts do not match their cells': (move_one, 'executions for'),
            'shards agreeing on seeds nobody declared': (lambda s: [
                (name, {**shard, 'seeds': [1, 2, 3]}) for name, shard in s], 'are not the declared'),
            'a shard whose sizes do not describe its cells': (lambda s: s[:-1] + [
                (s[-1][0], {**s[-1][1], 'sizes': [99]})], 'do not describe its cells'),
            'a one-cell shard, in which the leak signature never ran': (lambda s: [
                (f'capacity-{i}.json', self.shard([cell])) for i, cell in enumerate(CELLS)],
                'could not have run'),
            'no shards at all': (lambda s: [], 'no capacity shards'),
            'a shard that did not pass': (lambda s: s[:-1] + [
                (s[-1][0], {**s[-1][1], 'status': 'failed'})], "not 'passed'"),
            'a shard carrying a failure': (lambda s: s[:-1] + [
                (s[-1][0], {**s[-1][1], 'failures': ['excessive call latency']})],
                'excessive call latency'),
            'a --local supplement': (lambda s: s[:-1] + [
                (s[-1][0], {**s[-1][1], 'local_supplement': True})], 'cannot qualify production'),
            'unverified cgroup limits': (lambda s: s[:-1] + [
                (s[-1][0], {**s[-1][1], 'isolation': {'production_limits_verified': False}})],
                'cgroup limits'),
            'a shard that measured a different tree': (lambda s: s[:-1] + [
                (s[-1][0], {**s[-1][1], 'source_sha256': 'b' * 64,
                            'source_sha256_after': 'b' * 64})], 'did not measure one runtime'),
            'source that moved mid-shard': (lambda s: s[:-1] + [
                (s[-1][0], {**s[-1][1], 'source_sha256_after': 'c' * 64})],
                'changed during the shard'),
            'a shard that skipped executions': (lambda s: s[:-1] + [
                (s[-1][0], {**s[-1][1], 'measurements': s[-1][1]['measurements'][:1]})],
                'executions across the shards'),
            'a shard with no memory trace at all': (lambda s: s[:-1] + [
                (s[-1][0], {**s[-1][1], 'memory_trace': []})], 'does not cover its own executions'),
            'a trace that misses a boundary': (lambda s: s[:-1] + [
                (s[-1][0], {**s[-1][1],
                            'memory_trace': s[-1][1]['memory_trace'][:-1]})],
                'does not cover its own executions'),
            'shards disagreeing about the declared limits': (lambda s: s[:-1] + [
                (s[-1][0], {**s[-1][1], 'limits': {'call_seconds': 9999}})], 'limits differs from'),
            'a shard that never recorded the leak signature': (lambda s: s[:-1] + [
                (s[-1][0], {k: v for k, v in s[-1][1].items() if k != 'leak_signature'})],
                'did not evaluate the leak signature'),
            'a signature over fewer boundaries than the rule needs': (lambda s: s[:-1] + [
                (s[-1][0], {**s[-1][1], 'leak_signature': {
                    'boundaries': 3, 'rose_at_every_boundary': False, 'judged_here': False}})],
                'did not evaluate the leak signature'),
            'resident memory rising at every boundary in every shard': (lambda s: [
                (name, {**shard, 'leak_signature': {**shard['leak_signature'],
                                                    'rose_at_every_boundary': True}})
                for name, shard in s], 'in every shard'),
        }
        for label, (break_it, needle) in cases.items():
            with self.subTest(label):
                report, failures = merge(break_it(self.complete()))
                self.assertTrue(failures, f'{label} was accepted')
                self.assertTrue(any(needle in f for f in failures),
                                f'{label} was refused, but not for {needle!r}: {failures}')
                self.assertFalse(report.get('production_qualified'),
                                 f'{label} still reported production_qualified')

    def test_a_climb_in_one_shard_is_a_working_set_and_not_a_leak(self):
        """M-272: the strict rule was written for 18 boundaries in one
        container. A shard has as few as four, and run 34518177848's pole
        shard rose through all four of them while its middle shard rose
        through its first four and then fell twice. A leak is a property of
        the runtime, so it shows in EVERY shard; one shard's climb, with
        another shard falling, qualifies. Every shard climbing does not (the
        refusal list holds that case)."""
        from merge_lyrics_capacity import merge_profile as merge
        shards = self.complete()
        name, pole = shards[0]
        shards[0] = (name, {**pole, 'leak_signature': {**pole['leak_signature'],
                                                       'rose_at_every_boundary': True}})
        report, failures = merge(shards)
        self.assertEqual(failures, [])
        self.assertTrue(report['production_qualified'])
        self.assertEqual(report['leak_signature_rising_in'], [name])

    def test_the_cell_coordinate_refuses_what_is_not_a_declared_cell(self):
        from check_lyrics_capacity import parse_cells, CELLS, SIZES, SEEDS
        self.assertEqual(parse_cells('31:20260910,18:20260908'), ((31, 20260910), (18, 20260908)))
        self.assertEqual(sorted(parse_cells(','.join(f'{a}:{b}' for a, b in CELLS))), sorted(CELLS))
        for bad in ('', '31', '31:', ':20260910', '31:20260910,31:20260910', '32:20260910',
                    f'{SIZES[0]}:1', '31-20260910', 'x:y'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse_cells(bad)
        self.assertEqual(len(CELLS), len(SIZES) * len(SEEDS))

    def test_the_merger_reads_the_population_from_where_it_is_declared(self):
        """Not a retyped 18,24,31 -- the matrix and its merger cannot disagree."""
        import check_lyrics_capacity as matrix
        import merge_lyrics_capacity as merger
        self.assertIs(merger.SIZES, matrix.SIZES)
        self.assertIs(merger.SEEDS, matrix.SEEDS)
        self.assertIs(merger.CELLS, matrix.CELLS)
        self.assertIs(merger.LIMITS, matrix.LIMITS)
        self.assertEqual(merger.EXPECTED_EXECUTIONS,
                         len(matrix.SIZES) * len(matrix.SEEDS) * 2)


class LibraryProfileMerge(unittest.TestCase):
    def complete(self):
        rows = []
        for mode in ('unloaded', 'loaded'):
            for name, shard in ShardedCapacityMerge().complete():
                shard['library_mode'] = mode
                state = {'state': 'ready' if mode == 'loaded' else 'not_loaded',
                         'corpus': 'verified' if mode == 'loaded' else 'absent', 'failures': []}
                evidence = {**state, 'configured': True,
                            'stores': {'search': True, 'export': True, 'corpus': True},
                            'search_ready': mode == 'loaded',
                            'first_search_s': 0.25 if mode == 'loaded' else None,
                            'first_search_scope': 'cold request including store load' if mode == 'loaded' else 'not measured'}
                shard['resident_runtime'] = {'library': dict(evidence), 'library_recovery': dict(evidence)}
                for trace in shard['memory_trace']:
                    trace.update(library_mode=mode, library_before=dict(state), library_after=dict(state))
                if mode == 'unloaded':
                    shard['library_load_memory_trace'] = []
                rows.append((mode + name, shard))
        return rows

    def test_both_complete_profiles_are_required(self):
        from merge_lyrics_capacity import merge
        rows = self.complete()
        report, failures = merge(rows)
        self.assertEqual(failures, [])
        self.assertTrue(report['production_qualified'])
        self.assertEqual(set(report['library_profiles']), {'unloaded', 'loaded'})
        self.assertEqual(len(report['library_profiles']['loaded']['resident_runtime']), 4)
        self.assertFalse(merge(rows[:4])[0]['production_qualified'])

    def test_source_maps_require_the_complete_producer_closure_and_valid_hashes(self):
        from merge_lyrics_capacity import merge
        identity = producer_source_identity()
        path = next(iter(identity))
        bad_maps = [None, 'a' * 64, {}, {**identity, path: None},
                    {**identity, path: 'z' * 64}, {**identity, path: 'a' * 63},
                    {key: value for key, value in identity.items() if key != path},
                    {**identity, '../outside.py': 'a' * 64}]
        for bad in bad_maps:
            for field in ('source_sha256', 'source_sha256_after'):
                with self.subTest(bad=bad, field=field):
                    rows = self.complete()
                    # Corrupt every shard equally: agreement alone is not provenance.
                    for _, shard in rows:
                        shard[field] = copy.deepcopy(bad)
                    report, failures = merge(rows)
                    self.assertFalse(report['production_qualified'])
                    self.assertTrue(any('source identity' in f for f in failures))
        for field in ('source_sha256', 'source_sha256_after'):
            rows = self.complete()
            rows[-1][1][field][path] = 'b' * 64
            self.assertFalse(merge(rows)[0]['production_qualified'])

    def test_profile_evidence_mutants_are_refused(self):
        from merge_lyrics_capacity import merge
        mutations = [
            lambda s: s['memory_trace'].pop(),
            lambda s: s['memory_trace'][0].update(peak_bytes=1792 * 1024**2 + 1),
            lambda s: s['memory_trace'][0]['library_after'].update(state='not_loaded'),
            lambda s: s['resident_runtime']['library_recovery'].update(corpus='verifying'),
            lambda s: s['resident_runtime']['library'].update(first_search_s=float('nan')),
            lambda s: s['resident_runtime']['library'].pop('first_search_s'),
            lambda s: s['resident_runtime']['library']['stores'].update(search=False),
            lambda s: s.update(source_sha256='b' * 64),
            lambda s: s.update(limits={}),
            lambda s: s.update(source_sha256=None, source_sha256_after=None),
            lambda s: s['library_load_memory_trace'].pop(),
        ]
        for mutate in mutations:
            with self.subTest(mutation=mutate):
                rows = self.complete()
                mutate(rows[-1][1])
                self.assertFalse(merge(rows)[0]['production_qualified'])
        rows = self.complete()
        rows[0][1]['memory_trace'][0]['library_after']['state'] = 'ready'
        self.assertFalse(merge(rows)[0]['production_qualified'])


if __name__ == '__main__':
    unittest.main()
