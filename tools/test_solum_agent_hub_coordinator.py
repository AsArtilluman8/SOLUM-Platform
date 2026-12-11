"""Independent T1-T15 HOST/SIMULATION contracts. No real LLM/device proof."""
import importlib.util
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'agent_hub_tools/continuous_coordinator.py'
FIXTURE = ROOT / 'fixtures/agent_hub_coordinator/adapter.py'
spec = importlib.util.spec_from_file_location('coordinator_subject', SOURCE)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class CoordinatorContracts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='solum-coordinator-test-')
        self.addCleanup(self.tmp.cleanup)
        self.c = mod.Coordinator(Path(self.tmp.name) / 'state')

    def call(self, action, **kw):
        return self.c.request(dict(action=action, **kw))

    def setup_mission(self, count=1, delay=0, item_runner=True, idempotent=False, **policy):
        self.command = [sys.executable, str(FIXTURE), 'worker', str(delay)]
        items = [dict(workItemId=str(i), version=1, dependencies=[str(i-1)] if i else [],
                      filesAllowed=[], filesReadOnly=[], ownershipDomain='fixture',
                      baseRevision='base', requiredEvidence=['value'], exitGates=['correct'],
                      retryBudget=2) for i in range(count)]
        runners = [dict(alias='r'+str(i), command=self.command, models=['fixture'],
                        checkedAt=time.time(), availability='AVAILABLE', quotaRemaining=100,
                        networkRequired=False) for i in range(4)]
        if idempotent:
            runners[0]['idempotentOperations']=[self.command]
        if item_runner:
            for i, item in enumerate(items):
                item['runner'] = 'r'+str(i % 4)
        self.init_payload = dict(mission=dict(missionId='test', version=1,
            approvedSuccessors=[str(i) for i in range(count)],
            rootCommand=[sys.executable, str(FIXTURE), 'root'],
            policy=dict(model='fixture', **policy)), items=items, runners=runners)
        self.assertTrue(self.call('init', **self.init_payload)['ok'])
        self.call('continue')

    def assign(self):
        a = self.call('assign', workItemId='0', runner='r0', model='fixture', baseRevision='base')
        self.assertTrue(a['ok'], a)
        return a

    def begin(self, a, op='op'):
        p = dict(a, operationId=op, command=self.command)
        self.assertTrue(self.call('begin', **p)['ok'])
        return p

    def completed(self):
        a = self.assign()
        self.begin(a)
        r = self.call('run', operationId='op')
        self.assertEqual(r['exitCode'], 0)
        return a, r['processPacket']

    def asynchronous(self, operation_id='op'):
        a = self.assign()
        self.begin(a, operation_id)
        code = ('import importlib.util;from pathlib import Path;'
                's=importlib.util.spec_from_file_location("c",'+repr(str(SOURCE))+');'
                'm=importlib.util.module_from_spec(s);s.loader.exec_module(m);'
                'm.Coordinator(Path('+repr(str(self.c.root))+')).request({"action":"run","operationId":'
                +repr(operation_id)+'})')
        proc = subprocess.Popen([sys.executable, '-c', code], stdout=subprocess.DEVNULL)
        self.addCleanup(lambda: proc.wait(timeout=10))
        deadline = time.monotonic()+5
        while time.monotonic()<deadline:
            op = self.call('snapshot')['operations'][operation_id]
            if op['state']=='RUNNING':
                return a, proc, op
            time.sleep(.01)
        self.fail('subprocess never registered RUNNING')

    def kill_running_group(self, proc, operation):
        self.assertIsNotNone(operation['pid'])
        self.assertNotEqual(operation['pid'], os.getpgrp())
        deadline=time.monotonic()+2
        while time.monotonic()<deadline and not mod.group_children(operation['pid']):
            time.sleep(.01)
        self.assertTrue(mod.group_children(operation['pid']))
        os.killpg(operation['pid'], signal.SIGKILL)
        proc.wait(timeout=5)
        return self.call('reconcile')

    def test_T1_chain(self):
        self.setup_mission(3)
        self.call('supervise')
        s=self.call('snapshot')
        self.assertEqual([i['state'] for i in s['items'].values()], ['ACCEPTED']*3)
        self.assertEqual(s['rootInvocations'],3)
        self.call('supervise')
        self.assertEqual(len(self.call('snapshot')['operations']),6)

    def test_T2_more_steps_than_workers(self):
        self.setup_mission(7)
        self.call('supervise')
        s=self.call('snapshot')
        self.assertEqual([a['runner'] for a in s['attempts'].values()], ['r0','r1','r2','r3','r0','r1','r2'])
        self.assertTrue(all(i['state']=='ACCEPTED' for i in s['items'].values()))

    def test_T3_idle_root_invocations(self):
        self.setup_mission(delay=.3)
        _,proc,_=self.asynchronous()
        for _ in range(3):
            self.assertEqual(self.call('snapshot')['rootInvocations'],0)
            time.sleep(.03)
        proc.wait(timeout=5)

    def test_T4_bad_evidence_bounded_repair(self):
        self.setup_mission()
        for expected in ['READY','BLOCKED']:
            a,packet=self.completed() if expected=='READY' else self._second_completed()
            packet['evidence']={}
            self.call('result', **dict(a,operationId='op' if expected=='READY' else 'op2',packet=packet))
            review=self.call('review',workItemId='0',decision='ACCEPT')
            self.assertTrue(review['ok'],review)
            self.assertEqual(review['state'],expected)

    def _second_completed(self):
        a=self.assign();self.begin(a,'op2')
        return a,self.call('run',operationId='op2')['processPacket']

    def test_T5_parent_crash_adoption(self):
        self.setup_mission(delay=.3)
        _,proc,op=self.asynchronous()
        proc.kill();proc.wait(timeout=5)
        other=mod.Coordinator(self.c.root)
        self.assertEqual(other.request({'action':'reconcile'})['operations']['op']['pid'],op['pid'])
        self.assertTrue(other.request({'action':'run','operationId':'op'})['duplicate'])
        deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            if self.call('snapshot')['operations']['op']['state']=='COMPLETED':break
            time.sleep(.02)
        self.assertEqual(self.call('snapshot')['operations']['op']['state'],'COMPLETED')

    def test_T6_stale_version_lease_base_and_accepted(self):
        for key in ['version','lease','baseRevision']:
            with self.subTest(key=key):
                c=mod.Coordinator(Path(self.tmp.name)/key)
                self.setup_once(c)
                a=c.request(dict(action='assign',workItemId='0',runner='r0',model='fixture',baseRevision='base'))
                p=dict(a,action='begin',command=self.command,operationId='bad');p[key]='bad'
                self.assertEqual(c.request(p)['reasonCode'],'STALE_ATTEMPT')
                self.assertEqual(c.request({'action':'snapshot'})['operations'],{})
        self.call('supervise')

    def setup_once(self,c):
        if not hasattr(self,'init_payload'):self.setup_mission()
        self.assertTrue(c.request(dict(action='init',**self.init_payload))['ok']);c.request({'action':'continue'})

    def test_T7_duplicate_result_and_review(self):
        self.setup_mission();a,p=self.completed()
        args=dict(a,operationId='op',packet=p)
        self.call('result',**args)
        self.assertTrue(self.call('result',**args)['duplicate'])
        review=self.call('review',workItemId='0',decision='ACCEPT')
        self.assertTrue(review['ok'],review)
        self.assertTrue(self.call('review',workItemId='0',decision='ACCEPT')['duplicate'])
        self.assertEqual(len(self.call('snapshot')['outcomes']),1)
        self.assertEqual(self.call('begin',**dict(a,operationId='late',command=self.command))['reasonCode'],'STALE_ATTEMPT')

    def test_T8_live_operation_adopt_no_duplicate(self):
        self.setup_mission(delay=.3)
        _,proc,op=self.asynchronous()
        self.assertEqual(self.call('reconcile')['operations']['op']['pid'],op['pid'])
        self.assertTrue(self.call('run',operationId='op')['duplicate'])
        self.assertEqual(len(self.call('snapshot')['operations']),1)
        proc.wait(timeout=5)

    def test_T9_exact_unavailable_classification(self):
        self.setup_mission()
        self.call('runner-status',alias='r0',availability='AUTH_REQUIRED',checkedAt=time.time(),quotaRemaining=None)
        r=self.call('assign',workItemId='0',runner='r0',model='fixture',baseRevision='base')
        self.assertEqual(r['reasonCode'],'WAIT_AUTH', 'auth unavailable must not be labelled quota exhaustion/wait')

    def test_T10_timezone(self):
        self.setup_mission()
        r=self.call('reset-time',raw='2026-01-01T00:00:00Z',timezone='Asia/Kathmandu')
        self.assertTrue(r['local'].endswith('+05:45'))
        self.assertEqual(self.call('reset-time',raw='2026-01-01T00:00:00')['local'],'UNKNOWN')

    def test_T11_reset_policy(self):
        self.setup_mission(allowBankedReset=True)
        args=dict(fiveHourRemaining=0,weeklyRemaining=12,bankedCount=1)
        self.assertEqual(self.call('reset',**args)['state'],'NEEDS_USER_RESET')
        for field,value in [('fiveHourRemaining',1),('weeklyRemaining',13),('bankedCount',0)]:
            self.assertEqual(self.call('reset',**dict(args,**{field:value}))['state'],'RESET_NOT_ALLOWED')
        self.call('pause')
        self.assertFalse(self.call('reset',**args)['redeemed'])

    def test_T12_external_usage_not_prose(self):
        self.setup_mission();self.call('supervise')
        a=next(iter(self.call('snapshot')['attempts'].values()))
        self.assertEqual(a['usage'],dict(input_tokens=11,cached_input_tokens=3,output_tokens=2))
        self.assertEqual(a['usageSource'],'provider_event')

    def test_T13_pause_durable(self):
        self.setup_mission();a=self.assign();self.call('pause')
        self.c=mod.Coordinator(self.c.root)
        self.assertEqual(self.call('begin',**dict(a,operationId='op',command=self.command))['reasonCode'],'PAUSED')
        self.assertEqual(self.call('snapshot')['operations'],{})

    def test_T14_network_reconnect_progress(self):
        self.setup_mission()
        # Configured network dependency, then real coordinator control transitions.
        with self.c.transaction() as s:s['runners']['r0']['networkRequired']=True
        self.call('network',available=False)
        self.assertEqual(self.call('supervise')['reasonCode'],'WAIT_NETWORK')
        self.call('network',available=True)
        self.call('supervise')
        self.assertEqual(self.call('snapshot')['items']['0']['state'],'ACCEPTED')

    def test_T15_cleanup(self):
        self.setup_mission();self.call('supervise')
        for op in self.call('snapshot')['operations'].values():
            self.assertIsNone(mod.process_identity(op['pid']))
            self.assertEqual(mod.group_children(op['pid']),[])

    def test_repair2_T5_process_group_kill_non_idempotent_blocks(self):
        self.setup_mission(delay=2)
        _,proc,op=self.asynchronous()
        self.kill_running_group(proc,op)
        s=self.call('snapshot')
        self.assertEqual(s['operations']['op']['state'],'FAILED')
        self.assertEqual(s['operations']['op']['reasonCode'],'PROCESS_IDENTITY_DEAD_NO_RECEIPT')
        self.assertEqual(s['operations']['op']['actionTaken'],'TERMINAL_BLOCKED_NO_REPLAY')
        self.assertEqual(s['items']['0']['state'],'BLOCKED')
        self.assertEqual(len(s['attempts']),1)
        self.assertEqual(len([v for v in s['operations'].values() if v['kind']=='worker']),1)
        self.call('supervise')
        self.assertEqual(len(self.call('snapshot')['operations']),1)

    def test_repair2_T5_idempotent_reassigns_once_then_blocks(self):
        self.setup_mission(delay=2,idempotent=True)
        _,proc,op=self.asynchronous()
        self.kill_running_group(proc,op)
        s=self.call('snapshot')
        self.assertTrue(s['operations']['op']['retrySafe'])
        self.assertEqual(s['operations']['op']['actionTaken'],'SAFE_IDEMPOTENT_REASSIGN')
        self.assertEqual(s['items']['0']['state'],'READY')
        self.assertEqual(s['items']['0']['version'],2)

        _,proc2,op2=self.asynchronous('op2')
        self.kill_running_group(proc2,op2)
        s=self.call('snapshot')
        self.assertEqual(s['operations']['op2']['reasonCode'],'PROCESS_IDENTITY_DEAD_NO_RECEIPT')
        self.assertEqual(s['operations']['op2']['actionTaken'],'TERMINAL_BLOCKED_NO_REPLAY')
        self.assertEqual(s['items']['0']['state'],'BLOCKED')
        self.assertEqual(len(s['attempts']),2)
        self.assertEqual(len([v for v in s['operations'].values() if v['kind']=='worker']),2)
        rejected=self.call('assign',workItemId='0',runner='r0',model='fixture',baseRevision='base')
        self.assertEqual(rejected['reasonCode'],'ITEM_NOT_READY')

    def test_repair2_command_boundary_rejects_launchers_not_data(self):
        self.setup_mission()
        codex=Path(self.tmp.name)/'codex'
        codex.write_text('#!/bin/sh\nexit 0\n')
        alias=Path(self.tmp.name)/'approved-adapter'
        alias.symlink_to(codex)
        unsafe = [
            ('env',['env','codex','exec'],'LLM_SANDBOX_UNPROVEN'),
            ('shell',['/bin/sh','-lc','codex exec'],'COMMAND_STRING_UNSUPPORTED'),
            ('symlink',[str(alias),'exec'],'LLM_SANDBOX_UNPROVEN'),
            ('nohup',['nohup','codex','exec'],'COMMAND_WRAPPER_UNPROVEN'),
            ('inline',['python3','-c','codex'],'COMMAND_STRING_UNSUPPORTED'),
            ('wrapper',['timeout','1','codex','exec'],'COMMAND_WRAPPER_UNPROVEN'),
        ]
        for label,command,reason in unsafe:
            with self.subTest(label=label):
                payload=json.loads(json.dumps(self.init_payload))
                payload['runners'][0]['command']=command
                coordinator=mod.Coordinator(Path(self.tmp.name)/('command-'+label))
                rejected=coordinator.request(dict(action='init',**payload))
                self.assertEqual(rejected['reasonCode'],reason,rejected)
                self.assertIsNone(coordinator.request({'action':'snapshot'})['mission'])
        safe=[sys.executable,str(FIXTURE),'worker','0','codex is inert argv data']
        payload=json.loads(json.dumps(self.init_payload))
        payload['runners'][0]['command']=safe
        coordinator=mod.Coordinator(Path(self.tmp.name)/'command-safe-data')
        self.assertTrue(coordinator.request(dict(action='init',**payload))['ok'])

    def test_repair2_T9_auto_select_exact_wait_matrix(self):
        scenarios = [
            ('zero_quota','AVAILABLE',0,False,True,'WAIT_QUOTA'),
            ('unavailable','UNAVAILABLE',100,False,True,'WAIT_QUOTA'),
            ('auth','AUTH_REQUIRED',100,False,True,'WAIT_AUTH'),
            ('runner_network','NETWORK_UNAVAILABLE',100,False,True,'WAIT_NETWORK'),
            ('control_network','AVAILABLE',100,True,False,'WAIT_NETWORK'),
        ]
        for label,availability,quota,network_required,network,reason in scenarios:
            with self.subTest(label=label):
                self.c=mod.Coordinator(Path(self.tmp.name)/label)
                self.setup_mission(item_runner=False,autoSelect=True)
                with self.c.transaction() as s:
                    s['control']['network']=network
                    for runner in s['runners'].values():
                        runner.update(availability=availability,quotaRemaining=quota,
                                      checkedAt=time.time(),networkRequired=network_required)
                answer=self.call('supervise')
                self.assertEqual(answer['reasonCode'],reason,answer)
                self.assertEqual(self.call('snapshot')['items']['0']['state'],reason)

    def test_repair2_T11_reset_rejects_non_continuable_states(self):
        args=dict(fiveHourRemaining=0,weeklyRemaining=12,bankedCount=1)
        states=['NEEDS_USER_REVIEW','WAIT_APPROVAL','WAIT_DEPENDENCY',*sorted(mod.TERMINAL)]
        for state in states:
            with self.subTest(state=state):
                self.c=mod.Coordinator(Path(self.tmp.name)/state)
                self.setup_mission(allowBankedReset=True)
                with self.c.transaction() as s:
                    s['items']['0']['state']=state
                    if state == 'WAIT_DEPENDENCY':
                        s['mission']['approvedSuccessors']=[]
                answer=self.call('reset',**args)
                self.assertEqual(answer['state'],'RESET_NOT_ALLOWED')
                self.assertFalse(answer['redeemed'])
        self.c=mod.Coordinator(Path(self.tmp.name)/'paused')
        self.setup_mission(allowBankedReset=True)
        self.call('pause')
        self.assertEqual(self.call('reset',**args)['state'],'RESET_NOT_ALLOWED')

    def test_repair2_T14_active_network_receipt_adopted_once(self):
        self.setup_mission(delay=1)
        with self.c.transaction() as s:
            s['runners']['r0']['networkRequired']=True
        _,proc,_=self.asynchronous()
        self.call('network',available=False)
        s=self.call('snapshot')
        self.assertEqual(s['operations']['op']['state'],'RECOVERING')
        self.assertEqual(s['items']['0']['state'],'RECOVERING')
        self.assertEqual(s['operations']['op']['reasonCode'],'NETWORK_LOST_IN_FLIGHT')
        self.call('network',available=True)
        s=self.call('snapshot')
        self.assertEqual(s['operations']['op']['state'],'RECOVERING')
        self.assertEqual(s['items']['0']['state'],'RECOVERING')
        self.assertEqual(len([v for v in s['operations'].values() if v['kind']=='worker']),1)
        proc.wait(timeout=5)
        self.call('reconcile')
        self.assertEqual(self.call('snapshot')['operations']['op']['state'],'COMPLETED')
        self.call('supervise')
        s=self.call('snapshot')
        self.assertEqual(s['items']['0']['state'],'ACCEPTED')
        self.assertTrue(s['operations']['op']['resultSubmitted'])
        self.assertEqual(len(s['attempts']),1)
        self.assertEqual(len([v for v in s['operations'].values() if v['kind']=='worker']),1)
        self.assertEqual(s['rootInvocations'],1)
        self.call('supervise')
        s=self.call('snapshot')
        self.assertEqual(len([v for v in s['operations'].values() if v['kind']=='worker']),1)
        self.assertEqual(s['rootInvocations'],1)

    def test_partition_source_writer_rejected(self):
        self.setup_mission()
        c=mod.Coordinator(Path(self.tmp.name)/'writer')
        self.init_payload['items'][0]['filesAllowed']=['owned.txt']
        self.assertEqual(c.request(dict(action='init',**self.init_payload))['reasonCode'],'SOURCE_WRITER_UNSUPPORTED')
        self.assertIsNone(c.request({'action':'snapshot'})['mission'])

    def test_partition_second_ledger_same_domain(self):
        self.setup_mission();self.assign()
        other=mod.Coordinator(Path(self.tmp.name)/'other');self.setup_once(other)
        r=other.request(dict(action='assign',workItemId='0',runner='r0',model='fixture',baseRevision='base'))
        self.assertFalse(r['ok'],'same ownershipDomain admitted by two independent ledgers')

    def test_ao_board_reads_existing_ledger_without_mutation(self):
        self.setup_mission(count=2)
        before=self.c.database.read_bytes()
        before_mtime=self.c.database.stat().st_mtime_ns
        board=self.call('board')
        self.assertTrue(board['ok'],board)
        self.assertEqual(board['sourceOfTruth'],'coordinator_ledger_read_only')
        self.assertEqual(board['schema'],'solum.agent_hub.operational_board.v1')
        self.assertEqual(board['summary']['total'],2)
        self.assertEqual(board['summary']['lanes']['QUEUED'],2)
        self.assertEqual(board['cards'][0]['plan']['approved'],True)
        self.assertEqual(board['cards'][0]['plan']['dependenciesReady'],True)
        self.assertEqual(board['cards'][1]['plan']['dependenciesReady'],False)
        self.assertEqual(board['cards'][0]['execution']['workerState'],'NOT_STARTED')
        self.assertFalse(board['sourceWritersSupported'])
        self.assertEqual(self.c.database.read_bytes(),before)
        self.assertEqual(self.c.database.stat().st_mtime_ns,before_mtime)

    def test_ao_board_separates_plan_execution_review_and_pause(self):
        self.setup_mission()
        attempt,packet=self.completed()
        board=self.call('board')['cards'][0]
        self.assertEqual(board['itemState'],'RUNNING')
        self.assertEqual(board['execution']['workerState'],'COMPLETED')
        self.assertEqual(board['execution']['workerExitCode'],0)
        self.assertFalse(board['execution']['workerReceiptSubmitted'])
        self.assertEqual(board['execution']['rootState'],'NOT_STARTED')
        self.assertEqual(board['review']['state'],'NOT_STARTED')
        self.call('result',**dict(attempt,operationId='op',packet=packet))
        board=self.call('board')['cards'][0]
        self.assertEqual(board['lane'],'IN_REVIEW')
        self.assertTrue(board['execution']['workerReceiptSubmitted'])
        self.assertEqual(board['nextAction'],'REVIEW_RECEIPT')
        self.call('pause')
        board=self.call('board')['cards'][0]
        self.assertEqual(board['nextAction'],'RESUME_OR_REVIEW_PAUSE')
        self.assertEqual(board['lane'],'IN_REVIEW')
        self.call('continue')
        self.call('review',workItemId='0',decision='ACCEPT')
        board=self.call('board')['cards'][0]
        self.assertEqual(board['lane'],'DONE')
        self.assertEqual(board['nextAction'],'NONE')
        self.assertEqual(board['review']['resultRevision'],packet['resultRevision'])

    def test_ao_board_wait_and_blocked_are_not_progress(self):
        self.setup_mission()
        self.call('runner-status',alias='r0',availability='AUTH_REQUIRED',
                  checkedAt=time.time(),quotaRemaining=None)
        self.assertEqual(self.call('assign',workItemId='0',runner='r0',model='fixture',
                                   baseRevision='base')['reasonCode'],'WAIT_AUTH')
        board=self.call('board')['cards'][0]
        self.assertEqual(board['lane'],'NEEDS_ATTENTION')
        self.assertEqual(board['nextAction'],'WAIT_AUTH')
        self.assertEqual(board['execution']['workerState'],'NOT_STARTED')
        with self.c.transaction() as state:
            state['items']['0']['state']='BLOCKED'
            state['items']['0']['failures'].append('PROCESS_IDENTITY_DEAD_NO_RECEIPT')
        board=self.call('board')['cards'][0]
        self.assertEqual(board['lane'],'NEEDS_ATTENTION')
        self.assertEqual(board['nextAction'],'BLOCKED')
        self.assertEqual(board['review']['failureCount'],1)
        self.assertEqual(board['execution']['workerState'],'NOT_STARTED')

    def test_ao_board_read_only_constructor_does_not_create_ledger(self):
        absent = Path(self.tmp.name) / 'absent-board-ledger'
        board = mod.Coordinator(absent, read_only=True).request({'action':'board'})
        self.assertFalse(board['ok'])
        self.assertEqual(board['reasonCode'],'LEDGER_READ_UNAVAILABLE')
        self.assertFalse(absent.exists())
        denied = mod.Coordinator(absent, read_only=True).request({'action':'snapshot'})
        self.assertEqual(denied['reasonCode'],'READ_ONLY_BOARD_INSTANCE')
        self.assertFalse(absent.exists())

    def test_ao_board_existing_agent_hub_tool_is_direct_and_read_only(self):
        self.setup_mission()
        repo = SOURCE.resolve().parents[2]
        repo_key = hashlib.sha256(str(repo).encode()).hexdigest()[:16]
        state = Path(self.tmp.name) / 'ui-state' / 'solum-agent-hub' / repo_key
        ui_coordinator = mod.Coordinator(state)
        self.assertTrue(ui_coordinator.request(dict(action='init', **self.init_payload))['ok'])
        before = state.joinpath('ledger.sqlite3').read_bytes()
        before_files = sorted(path.name for path in state.iterdir())
        env = dict(os.environ, XDG_STATE_HOME=str(Path(self.tmp.name) / 'ui-state'))
        runner = repo / 'tools/agent_hub_tools/registry_runtime.py'
        result = subprocess.run([sys.executable, str(runner), 'run', 'operational-board', '{}'],
                                cwd=repo, env=env, text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        payload = json.loads(result.stdout)
        self.assertEqual(payload['toolId'], 'operational-board')
        self.assertEqual(payload['result']['schema'], 'solum.agent_hub.operational_board.v1')
        self.assertEqual(payload['result']['summary']['total'], 1)
        self.assertEqual(state.joinpath('ledger.sqlite3').read_bytes(), before)
        self.assertEqual(sorted(path.name for path in state.iterdir()), before_files)


if __name__=='__main__':
    unittest.main(verbosity=2)
