import copy
import json
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import ue_stage2_color_speed_scale_contract as subject


class ScaleEquationTests(unittest.TestCase):
    def test_separate_false_flags_still_compose_transient(self):
        color,transient=subject.color_reference('separate',(2.,3.,4.,.5),(3.,2.,1.,.25),
            rgb=(99.,)*3,alpha=99.,rgb_enabled=False,alpha_enabled=False)
        self.assertEqual(transient,(3.,2.,1.,.25))
        self.assertEqual(color,(6.,6.,4.,.125))

    def test_together_false_bypasses_transient_multiply(self):
        base=(2.,3.,4.,.5);factor=(3.,2.,1.,.25)
        self.assertEqual(subject.color_reference('together',base,factor,rgba_enabled=False),(base,factor))

    def test_color_curve_raw_channels_and_transient_not_current_color(self):
        color,factor=subject.color_reference('curve',(2.,)*4,(.5,)*4,curve_value=(-2.,3.,4.,5.))
        self.assertEqual(factor,(-1.,1.5,2.,2.5))
        self.assertEqual(color,(-2.,3.,4.,5.))
        with self.assertRaisesRegex(ValueError,'CURVE_RESULT_REQUIRED'):
            subject.color_reference('curve',(1.,)*4,(1.,)*4)

    def test_color_flags_typed_and_unknown_mode_rejected(self):
        with self.assertRaisesRegex(ValueError,'SELECTOR'):
            subject.color_reference('separate',(1.,)*4,(1.,)*4,rgb_enabled='false')
        with self.assertRaisesRegex(ValueError,'MODE'):
            subject.color_reference('unknown',(1.,)*4,(1.,)*4)

    def test_zero_speed_source_minimum_not_normalizedzero(self):
        result=subject.speed_reference((0.,0.,0.),1000.,(10.,20.),(1.,1.))
        self.assertAlmostEqual(result['normalized'],1e-7)
        self.assertGreater(result['size'][0],10.)

    def test_speed_threshold_floor_and_highspeed_cap(self):
        result=subject.speed_reference((0.,0.,0.),-1.,(10.,20.),(1.,1.))
        self.assertEqual(result['normalized'],1.)
        self.assertEqual(result['size'],(20.,40.))
        self.assertEqual(subject.speed_reference((2000.,0.,0.),1000.,(10.,20.),(1.,1.))['normalized'],1.)

    def test_speed_curve_clamped_then_lerp_and_transient_composition(self):
        result=subject.speed_reference((200.,0.,0.),1000.,(10.,20.),(3.,4.),sample_curve=True,curve_value=-5.)
        self.assertEqual(result['alpha'],0.)
        self.assertEqual(result['transient'],(3.,4.))
        self.assertEqual(result['size'],(30.,80.))
        result=subject.speed_reference((200.,0.,0.),1000.,(10.,20.),(3.,4.),sample_curve=True,curve_value=5.)
        self.assertEqual(result['size'],(60.,160.))

    def test_speed_runtime_false_needs_no_supplied_curve_result(self):
        self.assertGreater(subject.speed_reference((1.,0.,0.),1000.,(1.,1.),(1.,1.))['size'][0],1.)
        with self.assertRaisesRegex(ValueError,'CURVE_RESULT_REQUIRED'):
            subject.speed_reference((1.,0.,0.),1000.,(1.,1.),(1.,1.),sample_curve=True)


ENV=('SOLUM_STAGE2_LEDGER','SOLUM_STAGE2_EDITOR_ARCHIVE','SOLUM_STAGE2_UE_SOURCE')


@unittest.skipUnless(all(os.getenv(name) for name in ENV),'exact inputs not selected')
class ScaleSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads(Path(os.environ[ENV[0]]).read_text());cls.root=Path(os.environ[ENV[2]])
        cls.graphs=subject.shared.load_graphs(cls.data,Path(os.environ[ENV[1]]),subject.SPECS)

    def test_publish_only_exact_ue511_parents(self):
        updated=subject.build(copy.deepcopy(self.data),self.graphs,self.root)
        before=self.data['stage2_active_dependency_worklist']['items'];after=updated['stage2_active_dependency_worklist']['items']
        for key in subject.SPECS:
            self.assertEqual(after[key]['control']['version_proofs'][subject.VERSION]['ue_rule'],'PROVEN')
            for version,proof in before[key]['control']['version_proofs'].items():
                if version!=subject.VERSION:self.assertEqual(after[key]['control']['version_proofs'][version],proof)
        for key in before:
            if key not in subject.SPECS:
                self.assertEqual(after[key]['control']['version_proofs'],before[key]['control']['version_proofs'])
        expected=sum(len(row['effect_refs']) for b in self.data['stage2_status_ready_v1']['batch_coverage_plan']['bundles']
                     for row in b['consumer_checklist'] if row['item_key'] in subject.SPECS
                     and row['source_version']==subject.VERSION and not row['local_rule_proven'])
        self.assertEqual(updated['stage2_status_ready_v1']['proven_effect_links']-self.data['stage2_status_ready_v1']['proven_effect_links'],expected)

    def test_pinned_version_and_native_hash_reject(self):
        for key in subject.SPECS:
            for field in ('engine_version','requested_version','resolved_version'):
                graph=copy.deepcopy(self.graphs[key]);graph[field]='wrong'
                with self.assertRaisesRegex(ValueError,'VERSION_CHANGED'):
                    subject.verify_graph(self.data,key,graph)
        with mock.patch.object(subject.shared,'sha_file',return_value='0'*64):
            with self.assertRaisesRegex(ValueError,'SOURCE_CHANGED'):
                subject.verify_source(self.root)

    def test_each_graph_semantic_boundary_negative(self):
        for key in subject.SPECS:
            for mode in ('edge','type','clock','mapids','propagation'):
                graph=copy.deepcopy(self.graphs[key])
                if mode=='edge':graph['nodes'][0]['pins'][0]['linked_pin_keys']=[]
                elif mode=='type':graph['nodes'][0]['pins'][0]['type']={}
                elif mode=='clock':
                    idx=35 if key==subject.COLOR else 6
                    graph['nodes'][idx]['pins'][0]['linked_pin_keys']=[]
                else:
                    idx=(2 if key==subject.COLOR else 15) if mode=='mapids' else (34 if key==subject.COLOR else 25)
                    prop='PinOutputToPinDefaultPersistentId' if mode=='mapids' else 'PropagatedStaticSwitchParameters'
                    entry=next(p for p in graph['nodes'][idx]['native_properties']['properties'] if p['name']==prop)
                    entry['value_ue_text']='wrong'
                with self.assertRaisesRegex(ValueError,'SEMANTICS_CHANGED'):
                    subject.verify_graph(self.data,key,graph)

    def test_literal_clamp_minimum_and_disabled_branch_not_substituted(self):
        graph=copy.deepcopy(self.graphs[subject.SPEED])
        graph['nodes'][6]['pins'][1]['default_value']='0'
        with self.assertRaisesRegex(ValueError,'SEMANTICS_CHANGED'):
            subject.verify_graph(self.data,subject.SPEED,graph)
        graph=copy.deepcopy(self.graphs[subject.COLOR])
        graph['nodes'][18]['pins'][2]['linked_pin_keys']=['14:2']
        with self.assertRaisesRegex(ValueError,'SEMANTICS_CHANGED'):
            subject.verify_graph(self.data,subject.COLOR,graph)

    def test_wrong_default_join_rejected(self):
        defaults=copy.deepcopy(subject.DEFAULTS[subject.SPEED]);defaults['Module.Velocity Threshold']=('0',[])
        with mock.patch.object(subject.shared,'parameter_map_defaults',return_value=(defaults,'a'*64)):
            with self.assertRaisesRegex(ValueError,'PERSISTENT_GUID_DEFAULTS_CHANGED'):
                subject.verify_graph(self.data,subject.SPEED,self.graphs[subject.SPEED])

    def test_exact_enum_values_and_display_mapping_not_guessed_ordinals(self):
        analysis=json.loads((Path(self.data['stage2_editor_supplement']['archive_path']).parent/'analysis.json').read_text())
        subject.verify_enum_map(self.data,analysis)
        changed=copy.deepcopy(analysis)
        changed['enum_tables'][subject.ENUM_PATH][1]['value']=2
        with self.assertRaisesRegex(ValueError,'ENUM_VALUES_OR_LABELS'):
            subject.verify_enum_map(self.data,changed)
        data=copy.deepcopy(self.data)
        data['stage2_selection_batch']['enum_display_maps'][subject.ENUM_PATH]['NewEnumerator1']='RGB and Alpha Separately'
        with self.assertRaisesRegex(ValueError,'ENUM_VALUES_OR_LABELS'):
            subject.verify_enum_map(data,analysis)

    def test_unproven_or_wrongversion_child_and_join_rejected(self):
        for mode in ('child','join','commit'):
            data=dict(self.data)
            if mode=='commit':data['stage2_native_source_batch']=dict(data['stage2_native_source_batch'],ue_commit='wrong')
            else:
                data['stage2_active_dependency_worklist']=dict(data['stage2_active_dependency_worklist'])
                items=data['stage2_active_dependency_worklist']['items']=dict(data['stage2_active_dependency_worklist']['items'])
                key=subject.DEPENDENCIES[subject.COLOR][0] if mode=='child' else subject.COLOR
                items[key]=copy.deepcopy(items[key])
                if mode=='child':items[key]['control']['version_proofs'][subject.VERSION]['ue_rule']='UNASSESSED'
                else:items[key]['control']['outgoing_graph_edges']=[]
            with self.assertRaisesRegex(ValueError,'SCALE_'):
                subject.build(data,self.graphs,self.root)


if __name__=='__main__':unittest.main()
