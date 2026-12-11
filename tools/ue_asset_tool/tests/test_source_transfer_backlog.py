"""Transfer inventory is not admission, a new runtime, or visual evidence."""
import copy
from pathlib import Path
import unittest

from ueassettool.effect_semantic_gap import source_transfer_backlog


class SourceTransferBacklogTests(unittest.TestCase):
    repo = Path(__file__).resolve().parents[3]

    def fixture(self, kind='STAGE_USAGE'):
        rule={f:'typed source obligation' for f in (
            'inputs','defaults_overrides','branch','ordering','time','units','space',
            'rng','state','outputs','side_effects','resource_binding','typed_external_inputs')}
        return dict(effects=[dict(asset_path='/Game/Test.System',pack='fixture',saved_engine='exact')],
            stage2_gate21=dict(per_effect_source_coverage={'/Game/Test.System':dict(required=1,proven=1)}),
            stage2_active_dependency_worklist=dict(items={'test':dict(kind=kind,
                control=dict(inventory_by_effect={'/Game/Test.System':'SELECTED'},
                    version_proofs={'exact':dict(id='source-id',generation=1,ue_rule='PROVEN',
                        check='SOURCE_CONTRACT_PASS',blocker='NONE',evidence_refs=['source'],
                        test_refs=['source-test'],rule=rule)}))}))

    def build(self,data):
        return source_transfer_backlog(data,self.repo,pack='fixture',source_version='exact')

    def test_existing_concrete_owner_hashes_and_no_execution_credit(self):
        data=self.fixture();before=copy.deepcopy(data);packet=self.build(data)
        self.assertEqual(data,before)
        self.assertEqual(packet['mapped_links'],1)
        self.assertEqual(packet['unmapped_required'],0)
        self.assertEqual(packet['runtime_execution'],'NOT_RUN')
        self.assertNotEqual(packet['gate23'],'PASS')
        self.assertFalse(packet['global_all50_closed'])
        self.assertEqual(packet['bundles'][0]['implementation_status'],'SHARED_GAP_EXECUTION_UNVERIFIED')
        for r in packet['owners'].values():
            self.assertTrue((self.repo/r['path']).is_file())
            self.assertEqual(len(r['sha256']),64)

    def test_missing_source_field_not_published_as_mapping(self):
        data=self.fixture();data['stage2_active_dependency_worklist']['items']['test']['control']['version_proofs']['exact']['rule'].pop('time')
        with self.assertRaisesRegex(ValueError,'FIELDS_INCOMPLETE'):self.build(data)

    def test_changed_proof_is_not_hidden_by_stale_coverage(self):
        data=self.fixture();data['stage2_active_dependency_worklist']['items']['test']['control']['version_proofs']['exact']['ue_rule']='UNASSESSED'
        with self.assertRaisesRegex(ValueError,'SOURCE_RULE_UNPROVEN'):self.build(data)

    def test_unknown_kind_not_lost(self):
        with self.assertRaisesRegex(ValueError,'KIND_UNMAPPED'):self.build(self.fixture('UNKNOWN_FUTURE_OWNER'))

    def test_inactive_candidate_not_admitted(self):
        for state in ('CANDIDATE','INACTIVE'):
            data=self.fixture();data['stage2_active_dependency_worklist']['items']['test']['control']['inventory_by_effect']['/Game/Test.System']=state
            data['stage2_gate21']['per_effect_source_coverage']['/Game/Test.System']=dict(required=0,proven=0)
            packet=self.build(data)
            self.assertEqual(packet['bundles'],[])
            self.assertEqual(packet['mapped_links'],0)
            self.assertEqual(packet['excluded_links'][state],1)

    def test_missing_owner_and_wrong_version_fail_closed(self):
        with self.assertRaises(FileNotFoundError):
            source_transfer_backlog(self.fixture(),self.repo/'missing-owner-root',pack='fixture',source_version='exact')
        with self.assertRaisesRegex(ValueError,'SCOPE_EMPTY'):
            source_transfer_backlog(self.fixture(),self.repo,pack='fixture',source_version='other')

    def test_coverage_change_detected(self):
        data=self.fixture();data['stage2_gate21']['per_effect_source_coverage']['/Game/Test.System']=dict(required=2,proven=2)
        with self.assertRaisesRegex(ValueError,'LINK_COVERAGE_CHANGED'):self.build(data)

    def test_native_interfaces_are_not_event_channels(self):
        for kind in ('COMPILED_DI_CLASS','COMPILED_EXTERNAL_FUNCTION','REACHABLE_SCRIPTLESS_SIGNATURE'):
            packet=self.build(self.fixture(kind))
            self.assertEqual(packet['bundles'][0]['id'],'NATIVE_DATA')
            self.assertFalse(any('EventChannel' in r for r in packet['owners']))


if __name__=='__main__':unittest.main()
