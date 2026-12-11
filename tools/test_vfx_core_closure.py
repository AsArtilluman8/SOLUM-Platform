"""Bounded workflow regressions; no engine/semantic/runtime acceptance credit."""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import vfx_core_readiness as core
from build_vfx_programme_native import dex_class_names


class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='solum-core-closure-')
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.lab=self.root/'lab'
        (self.lab/'evidence/core4_receipts').mkdir(parents=True)
        self.source=self.root/'owner.cpp';self.source.write_text('current owner')
        self.registry=self.lab/'registry.jsonl'
        self.rows=[];self.proofs=[]
        for i,package in enumerate(('P1_PROGRAMME','P4_MATERIAL')):
            row=dict(id='GROUP_'+str(i),source_commit='pinned',variants=[dict(identity='member'+str(i),kind='OPERATOR')],
                acceptance='all original facets',implementation_package=package,status='CODE_ONLY',
                owner_assessment=dict(source_refs=[dict(path='owner.cpp')],remaining=['original obligation'],retained_evidence=[]))
            self.rows.append(row)
            target=self.lab/'evidence'/('target'+str(i)+'.json')
            target.write_text(json.dumps(dict(status='PASS',main_component_connected=True,default_native_provider_connected=True,
                canonical_publication_restore=True,restored_document_gpu_executed=True)))
            proof=dict(status='CORE_C4_WHOLE_GROUP_REVIEWED',whole_group_credit=1,capability_id=row['id'],
                frozen_scope={k:row[k]for k in('id','source_commit','variants','acceptance')},remaining_required=[],
                semantic_review_ru='Synthetic test ONLY; never real evidence',
                member_requirements=[dict(identity=row['variants'][0]['identity'],types='reviewed',arity='reviewed',
                    semantics='reviewed',edges='reviewed',source_authority='reviewed',target_evidence='reviewed')],
                shared_requirements={k:'reviewed'for k in('ordinary_consumer','resources','time_space','lifetime_restore','error_behavior','conditional_facets')},
                source_pins={str(self.source):self.sha(self.source)},
                evidence_files=[dict(path=str(target),sha256=self.sha(target),required_status='PASS')],
                ordinary_target=dict(main_component_connected=True,default_native_provider_connected=True,
                    renderer_material_evidence_scope='synthetic test',native_receipt=str(target)))
            path=self.lab/'evidence'/('review'+str(i)+'.json');path.write_text(json.dumps(proof));self.proofs.append(path)
        self.plan=dict(active_stage='C4',canonical_registry=str(self.registry),baseline=dict(verified_capabilities=0),
            implementation_packages=dict(active_package='P1_PROGRAMME',packages=[
                dict(id=r['implementation_package'],primary_capabilities=[r['id']])for r in self.rows],
                finish_work=dict(verified=0,open_groups=2,packages=[dict(id=r['implementation_package'],
                    groups=[r['id']],obligations=[dict(group=r['id'],requirement='original obligation')])for r in self.rows])))
        self.registry.write_text(''.join(json.dumps(r)+'\n'for r in self.rows))
        (self.lab/'ledger.json').write_text(json.dumps(dict(core_readiness_v1=self.plan)))
        self.before=(self.registry.read_bytes(),(self.lab/'ledger.json').read_bytes())

    @staticmethod
    def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

    def publish(self,paths=None):
        with patch.object(core,'ROOT',self.root),patch.object(core,'LAB',self.lab),\
                patch.object(core,'read',return_value=(copy.deepcopy(self.plan),copy.deepcopy(self.rows))),\
                patch.object(core,'render_views',return_value={'status':'PASS'}) as views:
            result=core.record_groups(paths or self.proofs,'C4 continue all original groups','Synthetic test only')
            return result,views.call_count

    def mutate(self,index,change):
        value=json.loads(self.proofs[index].read_text());change(value);self.proofs[index].write_text(json.dumps(value))

    def assert_preserved(self):
        self.assertEqual(self.before,(self.registry.read_bytes(),(self.lab/'ledger.json').read_bytes()))

    def test_multiple_owners_publish_once_without_routing_switch(self):
        _,calls=self.publish();self.assertEqual(calls,1)
        rows=[json.loads(s)for s in self.registry.read_text().splitlines()]
        self.assertTrue(all(r['status']=='VERIFIED'for r in rows))
        p=json.loads((self.lab/'ledger.json').read_text())['core_readiness_v1']
        self.assertEqual(p['baseline']['verified_capabilities'],2)
        self.assertEqual(p['implementation_packages']['active_package'],'P1_PROGRAMME')
        self.assertEqual(p['implementation_packages']['finish_work']['open_groups'],0)
        self.assertTrue(all(not v['obligations']for v in p['implementation_packages']['finish_work']['packages']))

    def collect(self,paths=()):
        with patch.object(core,'ROOT',self.root),patch.object(core,'LAB',self.lab),\
                patch.object(core,'read',return_value=(copy.deepcopy(self.plan),copy.deepcopy(self.rows))):
            result=core.collect_batch(paths)
        report=json.loads((self.lab/'evidence/core_c4_collect_all_latest.json').read_text())
        self.assert_preserved()
        return result,report

    def test_collect_all_does_not_confuse_missing_proof_with_runtime_pass(self):
        result,report=self.collect()
        self.assertEqual(result['counts']['groups'],2)
        self.assertEqual(result['runtime_cases_executed'],0)
        self.assertEqual(result['whole_group_credit'],0)
        self.assertEqual(result['counts']['exact_requirement_buckets'],1)
        self.assertEqual(len(report['shared_repairs'][0]['groups']),2)
        self.assertEqual(len(report['shared_repairs'][0]['owners']),2)
        self.assertTrue(all(g['proof_state']=='UNAVAILABLE_CURRENT_WHOLE_GROUP_PROOF'for g in report['groups']))

    def test_collect_all_validates_multiple_owners_without_publication(self):
        _,report=self.collect(self.proofs)
        self.assertTrue(all(g['proof_state']=='WHOLE_REVIEW_VALIDATED_NOT_PUBLISHED'for g in report['groups']))
        self.assertEqual(report['independent_failures'],[])

    def test_collect_all_continues_after_missing_source_and_bad_reviews(self):
        self.source.unlink()
        self.mutate(0,lambda p:p.update(remaining_required=['missing']))
        self.mutate(1,lambda p:p['member_requirements'].clear())
        _,report=self.collect(self.proofs)
        self.assertEqual(len(report['groups']),2)
        self.assertEqual(len(report['independent_failures']),4)
        self.assertTrue(all(g['sources'][0]['state']=='UNAVAILABLE'for g in report['groups']))

    def test_collect_retained_drift_is_review_not_silent_reacceptance(self):
        row=self.rows[0];row['status']='VERIFIED'
        row['whole_group_acceptance']=dict(path=str(self.proofs[0]),sha256=self.sha(self.proofs[0]))
        self.source.write_text('dependency changed')
        _,report=self.collect()
        self.assertEqual(report['groups'][0]['proof_state'],'RETAINED_ACCEPTANCE_DEPENDENCY_REVIEW_REQUIRED')
        self.assertEqual(report['whole_group_credit'],0)

    def test_all_independent_rejects_collected_before_any_publication(self):
        self.mutate(0,lambda p:p.update(remaining_required=['still missing']))
        self.mutate(1,lambda p:p['ordinary_target'].update(main_component_connected=False))
        with self.assertRaises(ValueError)as caught:self.publish()
        self.assertEqual(len(caught.exception.receipts),2)
        self.assertTrue(all(e['ACTION_TAKEN'].startswith('continue independent')for e in caught.exception.receipts))
        self.assert_preserved()

    def test_one_bad_sibling_prevents_partial_acceptance(self):
        self.mutate(1,lambda p:p['member_requirements'].clear())
        with self.assertRaisesRegex(ValueError,'CORE5_GROUP_BATCH_REJECTED'):self.publish()
        self.assert_preserved()

    def test_owner_errors_are_also_collected(self):
        for owner in self.plan['implementation_packages']['packages']:owner['primary_capabilities']=[]
        with self.assertRaises(ValueError)as caught:self.publish()
        self.assertEqual(len(caught.exception.receipts),2)
        self.assert_preserved()

    def test_source_drift_rejects_all(self):
        self.source.write_text('changed owner')
        with self.assertRaises(ValueError)as caught:self.publish()
        self.assertEqual(len(caught.exception.receipts),2);self.assert_preserved()

    def test_duplicate_capability_rejected(self):
        self.proofs[1].write_bytes(self.proofs[0].read_bytes())
        with self.assertRaisesRegex(ValueError,'DUPLICATE_CAPABILITY'):self.publish()
        self.assert_preserved()

    def test_duplicate_receipt_rejected(self):
        with self.assertRaisesRegex(ValueError,'DUPLICATE_RECEIPT'):self.publish([self.proofs[0]]*2)
        self.assert_preserved()

    def test_frozen_scope_cannot_be_reduced(self):
        self.mutate(0,lambda p:p['frozen_scope']['variants'].clear())
        with self.assertRaisesRegex(ValueError,'BATCH_REJECTED'):self.publish()
        self.assert_preserved()

    def test_unpinned_target_cannot_accept(self):
        self.mutate(1,lambda p:p['evidence_files'].clear())
        with self.assertRaisesRegex(ValueError,'BATCH_REJECTED'):self.publish()
        self.assert_preserved()

    def reconcile(self,changes=None):
        plan=copy.deepcopy(self.plan);rows=copy.deepcopy(self.rows)
        plan['baseline']['total_capabilities']=len(rows)
        route=plan['implementation_packages'];route['order']=[r['implementation_package']for r in rows]
        route['finish_work'].update(baseline=len(rows),verified=0,
            source_boundaries=[{'reason':'retained independent source boundary'}],selected_bundle={'id':'CURRENT_BUNDLE'})
        plan['next_action']='C4 CURRENT DO NOT REPLACE';plan['active_stage']='C4'
        if changes:changes(plan,rows)
        path=self.lab/'ledger.json';path.write_text(json.dumps(dict(core_readiness_v1=plan)))
        registry_before=self.registry.read_bytes()
        with patch.object(core,'LAB',self.lab),patch.object(core,'read',return_value=(plan,rows)),\
                patch.object(core,'render_views',return_value={'status':'PASS'}):
            result=core.finish_work_queue()
        self.assertEqual(self.registry.read_bytes(),registry_before)
        return result,json.loads(path.read_bytes())['core_readiness_v1']

    def test_reconcile_preserves_next_and_independent_source_work(self):
        result,plan=self.reconcile()
        self.assertEqual(result['whole_group_credit'],0)
        self.assertEqual(plan['next_action'],'C4 CURRENT DO NOT REPLACE')
        queue=plan['implementation_packages']['finish_work']
        self.assertEqual(queue['selected_bundle'],{'id':'CURRENT_BUNDLE'})
        self.assertEqual(queue['source_boundaries'],[{'reason':'retained independent source boundary'}])
        self.assertEqual(plan['baseline']['verified_capabilities'],0)

    def test_reconcile_uses_current_assessment_without_erasing_old_obligation(self):
        def change(plan,rows):
            rows[0]['owner_assessment']['remaining']=['new explicit source obligation']
            rows[0]['owner_assessment']['owner']={'actual':'existing.cpp'}
        result,plan=self.reconcile(change)
        self.assertEqual(result['superseded_obligations'],1)
        queue=plan['implementation_packages']['finish_work'];history=queue['reconciliation_history'][-1]
        self.assertEqual(history['superseded_obligations'][0]['requirement'],'original obligation')
        self.assertTrue(Path(history['previous_queue']).is_file())
        self.assertEqual(queue['packages'][0]['obligations'][0]['requirement'],'new explicit source obligation')
        self.assertEqual(queue['open_groups'],2)

    def test_reconcile_cannot_infer_verified_from_missing_remainder(self):
        def change(plan,rows):rows[0]['owner_assessment']['remaining']=[]
        result,plan=self.reconcile(change)
        self.assertEqual(result['verified'],0)
        self.assertEqual(result['open_groups'],2)
        self.assertEqual(plan['baseline']['verified_capabilities'],0)

    def test_reconcile_preserves_known_code_classification(self):
        def change(plan,rows):
            plan['implementation_packages']['finish_work']['packages'][0]['obligations'][0]['category']='CODE'
        _,plan=self.reconcile(change)
        self.assertEqual(plan['implementation_packages']['finish_work']['packages'][0]['obligations'][0]['category'],'CODE')

    def partial_batch(self,bad_owner=False):
        plan=copy.deepcopy(self.plan);rows=copy.deepcopy(self.rows);plan['active_stage']='C4'
        for owner in plan['implementation_packages']['packages']:owner['state']='IN_PROGRESS'
        for row in rows:row['documentation']={'state':'REVIEWED_CURRENT_SOURCE_REFERENCE_NOT_FEATURE_ACCEPTANCE'}
        if bad_owner:plan['implementation_packages']['packages'][1]['primary_capabilities']=[]
        target=self.lab/'evidence/partial.json'
        target.write_text(json.dumps(dict(status='CORE_C4_PARTIAL_IMPLEMENTATION_PROOF',whole_group_credit=0,
            changed_sources={},capability_updates={r['id']:{}for r in rows})))
        (self.lab/'evidence/core_c4_reference_checks.json').write_text(json.dumps(dict(cards=len(rows))))
        path=self.lab/'ledger.json';path.write_text(json.dumps(dict(core_readiness_v1=plan)))
        before=path.read_bytes()
        with patch.object(core,'ROOT',self.root),patch.object(core,'LAB',self.lab),\
                patch.object(core,'read',return_value=(plan,rows)),patch.object(core,'render_views',return_value={'status':'PASS'}):
            if bad_owner:
                with self.assertRaisesRegex(ValueError,'SHARED_OWNER_MISMATCH'):
                    core.record_partial(target,None,'C4 global next','Synthetic test only')
                self.assertEqual(path.read_bytes(),before)
            else:core.record_partial(target,None,'C4 global next','Synthetic test only')
        return json.loads(path.read_bytes())['core_readiness_v1']

    def test_shared_partial_attaches_once_to_all_owners_without_routing_switch(self):
        plan=self.partial_batch()
        self.assertEqual(plan['implementation_packages']['active_package'],'P1_PROGRAMME')
        owners=plan['implementation_packages']['packages']
        self.assertTrue(all(len(v['scoped_implementation_receipts'])==1 for v in owners))
        self.assertEqual(owners[0]['scoped_implementation_receipts'],owners[1]['scoped_implementation_receipts'])
        self.assertEqual(plan['baseline']['verified_capabilities'],0)

    def test_shared_partial_bad_owner_prevents_any_owner_publication(self):self.partial_batch(True)

    def dex_fixture(self,names=(b'Lx/A;',b'Lx/B;')):
        import struct
        count=len(names);data_at=112+40*count
        raw=bytearray(data_at+sum(len(n)+2 for n in names))
        raw[:8]=b'dex\n035\0'
        def word(at,value):struct.pack_into('<I',raw,at,value)
        for at,value in((32,len(raw)),(36,112),(40,0x12345678),(56,count),(60,112),
                (64,count),(68,112+4*count),(96,count),(100,112+8*count)):word(at,value)
        offset=data_at
        for i,name in enumerate(names):
            word(112+i*4,offset);word(112+4*count+i*4,i);word(112+8*count+i*32,i)
            raw[offset]=len(name);raw[offset+1:offset+1+len(name)]=name;offset+=len(name)+2
        return raw

    def test_dex_inventory_reads_defined_classes_not_all_references(self):
        target=self.root/'classes.dex';target.write_bytes(self.dex_fixture())
        self.assertEqual(dex_class_names(target),{b'Lx/A;',b'Lx/B;'})

    def test_dex_inventory_rejects_unknown_container_before_pruning(self):
        raw=self.dex_fixture();raw[4:7]=b'041';target=self.root/'classes.dex';target.write_bytes(raw)
        with self.assertRaisesRegex(RuntimeError,'CLASSIC_FORMAT_REQUIRED'):dex_class_names(target)

    def test_dex_inventory_rejects_bad_table_range(self):
        import struct
        raw=self.dex_fixture();struct.pack_into('<I',raw,100,len(raw));target=self.root/'classes.dex';target.write_bytes(raw)
        with self.assertRaisesRegex(RuntimeError,'TABLE_RANGE'):dex_class_names(target)

    def test_dex_inventory_rejects_duplicate_class_definition(self):
        target=self.root/'classes.dex';target.write_bytes(self.dex_fixture((b'Lx/A;',b'Lx/A;')))
        with self.assertRaisesRegex(RuntimeError,'DUPLICATE_CLASS'):dex_class_names(target)


if __name__=='__main__':unittest.main()
