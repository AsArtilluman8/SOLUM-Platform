import copy
import json
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import ue_stage2_vec2_sprite_scale_contract as subject


class SpriteEquationTests(unittest.TestCase):
    def test_nonuniform_transient_then_initial(self):
        self.assertEqual(subject.sprite_reference('nonuniform',(10.,20.),(3.,4.),(2.,.5)),((60.,40.),(6.,2.)))

    def test_uniform_broadcast_fixture(self):
        self.assertEqual(subject.sprite_reference('uniform',(10.,20.),(3.,4.),(2.,2.)),((60.,160.),(6.,8.)))
        with self.assertRaisesRegex(ValueError,'MODE_CHANNELS'):
            subject.sprite_reference('uniform',(10.,20.),(1.,1.),(2.,3.))

    def test_vec2_curve_multiplier_signed_no_clamp(self):
        self.assertEqual(subject.sprite_reference('nonuniform_curve',(10.,20.),(3.,4.),
          curve_value=(-2.,3.),curve_scale=(.5,2.)),((-30.,480.),(-3.,24.)))

    def test_zero_initial_no_hidden_initial_snapshot(self):
        self.assertEqual(subject.sprite_reference('uniform_curve',(0.,0.),(3.,4.),
          curve_value=(2.,2.),curve_scale=(1.,1.))[0],(0.,0.))

    def test_unknown_mode_missing_curve_reject(self):
        for mode in ('other','nonuniform_curve'):
            with self.assertRaises(ValueError):subject.sprite_reference(mode,(1.,1.),(1.,1.))


ENV=('SOLUM_STAGE2_LEDGER','SOLUM_STAGE2_EDITOR_ARCHIVE','SOLUM_STAGE2_UE_SOURCE')


@unittest.skipUnless(all(os.getenv(n) for n in ENV),'exact saved inputs not selected')
class SpriteSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads(Path(os.environ[ENV[0]]).read_text());cls.root=Path(os.environ[ENV[2]])
        cls.graphs=subject.shared.load_graphs(cls.data,Path(os.environ[ENV[1]]),subject.SPECS)

    def test_exact_bundle_only_ue511_credit(self):
        result=subject.build(copy.deepcopy(self.data),self.graphs,self.root)
        before=self.data['stage2_active_dependency_worklist']['items'];after=result['stage2_active_dependency_worklist']['items']
        for key in (subject.MEMBER,subject.GRAPH):
            self.assertEqual(after[key]['control']['version_proofs'][subject.VERSION]['ue_rule'],'PROVEN')
            for version,proof in before[key]['control']['version_proofs'].items():
                if version!=subject.VERSION:self.assertEqual(proof,after[key]['control']['version_proofs'][version])
        for key in before:
            if key not in (subject.MEMBER,subject.GRAPH):
                self.assertEqual(before[key]['control']['version_proofs'],after[key]['control']['version_proofs'])
        expected=sum(len(r['effect_refs']) for b in self.data['stage2_status_ready_v1']['batch_coverage_plan']['bundles']
          for r in b['consumer_checklist'] if r['item_key'] in (subject.MEMBER,subject.GRAPH)
          and r['source_version']==subject.VERSION and not r['local_rule_proven'])
        self.assertEqual(result['stage2_status_ready_v1']['proven_effect_links']-self.data['stage2_status_ready_v1']['proven_effect_links'],expected)

    def test_version_type_topology_scale_initial_negative(self):
        original=self.graphs[subject.GRAPH]
        for mode in ('version','clock','initial','channel','edge','mode','signature'):
            graph=copy.deepcopy(original)
            if mode=='version':graph['resolved_version']='wrong'
            elif mode=='clock':graph['nodes'][24]['pins'][11]['default_value']='1'
            elif mode=='initial':graph['nodes'][8]['pins'][2]['linked_pin_keys']=['31:0']
            elif mode=='channel':graph['nodes'][29]['pins'][2]['type']={}
            elif mode=='edge':graph['nodes'][29]['pins'][0]['linked_pin_keys']=['11:4']
            elif mode=='mode':graph['nodes'][6]['pins'][3]['linked_pin_keys']=['3:1']
            else:
                entry=next(p for p in graph['nodes'][29]['native_properties']['properties'] if p['name']=='Signature')
                entry['value_ue_text']=entry['value_ue_text'].replace('RegisteredTypeIndex=77','RegisteredTypeIndex=78')
            with self.assertRaisesRegex(ValueError,'SPRITE_SCALE_'):
                subject.verify_graph(self.data,graph)

    def test_persistent_default_join_negative(self):
        defaults=copy.deepcopy(subject.DEFAULTS);defaults['Module.Initial Sprite Size']=('X=1.000 Y=1.000',[])
        with mock.patch.object(subject.shared,'parameter_map_defaults',return_value=(defaults,'a'*64)):
            with self.assertRaisesRegex(ValueError,'DEFAULT_JOIN_CHANGED'):
                subject.verify_graph(self.data,self.graphs[subject.GRAPH])

    def test_enum_label_values_negative(self):
        data=copy.deepcopy(self.data)
        data['stage2_selection_batch']['enum_display_maps'][subject.ENUM]['NewEnumerator2']='Uniform'
        with self.assertRaisesRegex(ValueError,'ENUM_MAPPING_CHANGED'):
            subject.verify_graph(data,self.graphs[subject.GRAPH])

    def test_native_hash_negative(self):
        with mock.patch.object(subject.shared,'sha_file',return_value='0'*64):
            with self.assertRaisesRegex(ValueError,'SOURCE_CHANGED'):
                subject.verify_source(self.root)

    def test_scope_child_prerequisite_and_commit_negative(self):
        for mode in ('child','join','commit'):
            data=copy.deepcopy(self.data)
            if mode=='commit':data['stage2_native_source_batch']['ue_commit']='wrong'
            elif mode=='join':data['stage2_active_dependency_worklist']['items'][subject.GRAPH]['control']['outgoing_graph_edges']=[]
            else:data['stage2_active_dependency_worklist']['items'][subject.FLOAT]['control']['version_proofs'][subject.VERSION]['ue_rule']='UNASSESSED'
            with self.assertRaisesRegex(ValueError,'SPRITE_SCALE_'):
                subject.build(data,self.graphs,self.root)

    def test_member_policy_not_default_binding_claim(self):
        rule=subject.member_rule()
        self.assertEqual(rule['per_node_default_binding'],'NOT_CERTIFIED')
        self.assertIn('Actual receiver bUseLUT',rule['branch'])
        self.assertIn('LUT=false CPU',rule['ordering'])
        self.assertEqual(rule['execution'],'NOT_TESTED')


if __name__=='__main__':unittest.main()
