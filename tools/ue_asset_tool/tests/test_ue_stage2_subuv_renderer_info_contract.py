import copy
import json
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import ue_stage2_subuv_renderer_info_contract as subject


class RendererPropertyTests(unittest.TestCase):
    def test_selected_renderer_not_texture_dimensions(self):
        self.assertEqual(subject.renderer_reference({'blend':1,'subimage_size':(8.,4.)},
          {'blend':0,'subimage_size':(1.,1.)}),(True,(8.,4.)))

    def test_null_renderer_uses_supplied_cdo_not_guessed(self):
        self.assertEqual(subject.renderer_reference(None,{'blend':0,'subimage_size':(7.,3.)}),(False,(7.,3.)))

    def test_mesh_version1_sprite_no_version(self):
        self.assertIn('FunctionVersion=1',subject.signature('Mesh'))
        self.assertNotIn('FunctionVersion=',subject.signature('Sprite'))

    def test_rule_no_compiled_binding_or_gpu_current_equivalence_claim(self):
        for member in subject.MEMBERS:
            rule=subject.rule(member,'a'*64)
            self.assertEqual(rule['execution'],'NOT_TESTED')
            self.assertEqual(rule['per_node_default_binding'],'NOT_CERTIFIED')
            self.assertIn('stale GPU proxy',rule['ordering'])


ENV=('SOLUM_STAGE2_LEDGER','SOLUM_STAGE2_EDITOR_ARCHIVE','SOLUM_STAGE2_UE_SOURCE')


@unittest.skipUnless(all(os.getenv(n) for n in ENV),'exact saved inputs not selected')
class RendererInfoSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads(Path(os.environ[ENV[0]]).read_text());cls.root=Path(os.environ[ENV[2]])
        cls.graphs=subject.shared.load_graphs(cls.data,Path(os.environ[ENV[1]]),subject.SPECS)

    def test_member_only_exact_version_credit_not_parent(self):
        result=subject.build(copy.deepcopy(self.data),self.graphs,self.root)
        before=self.data['stage2_active_dependency_worklist']['items'];after=result['stage2_active_dependency_worklist']['items']
        keys={subject.item_key(m) for m in subject.MEMBERS}
        for key in before:
            if key not in keys:self.assertEqual(before[key]['control']['version_proofs'],after[key]['control']['version_proofs'])
            else:
                self.assertEqual(after[key]['control']['version_proofs'][subject.VERSION]['ue_rule'],'PROVEN')
                for v,proof in before[key]['control']['version_proofs'].items():
                    if v!=subject.VERSION:self.assertEqual(proof,after[key]['control']['version_proofs'][v])
        expected=sum(len(r['effect_refs']) for b in self.data['stage2_status_ready_v1']['batch_coverage_plan']['bundles']
          for r in b['consumer_checklist'] if r['item_key'] in keys and r['source_version']==subject.VERSION and not r['local_rule_proven'])
        self.assertEqual(result['stage2_status_ready_v1']['proven_effect_links']-self.data['stage2_status_ready_v1']['proven_effect_links'],expected)

    def test_receiver_type_order_version_or_graph_mutation_rejected(self):
        for mode in ('receiver','type','order','version','signature'):
            graph=copy.deepcopy(self.graphs[subject.GRAPH])
            if mode=='version':graph['engine_version']='5.0'
            elif mode=='receiver':graph['nodes'][23]['pins'][0]['linked_pin_keys']=['31:1']
            elif mode=='type':graph['nodes'][82]['pins'][2]['type']={}
            elif mode=='order':graph['nodes'][222]['pins'][1]['linked_pin_keys']=['219:2']
            else:
                prop=next(p for p in graph['nodes'][82]['native_properties']['properties'] if p['name']=='Signature')
                prop['value_ue_text']=prop['value_ue_text'].replace('FunctionVersion=1','FunctionVersion=0')
            with self.assertRaisesRegex(ValueError,'SUBUV_INFO_GRAPH_'):
                subject.verify_graph(self.data,graph)

    def test_actual_persistent_receiver_fallback_required(self):
        with mock.patch.object(subject.shared,'parameter_map_defaults',return_value=({'Module.Sprite Renderer ':('', ['31:1'])},'a'*64)):
            with self.assertRaisesRegex(ValueError,'RECEIVER_DEFAULT_CHANGED'):
                subject.verify_graph(self.data,self.graphs[subject.GRAPH])

    def test_member_display_signature_guard_not_projection_only(self):
        graph=copy.deepcopy(self.graphs[subject.GRAPH])
        prop=next(p for p in graph['nodes'][23]['native_properties']['properties'] if p['name']=='FunctionDisplayName')
        prop['value_ue_text']='GetMeshLocalBounds'
        with self.assertRaisesRegex(ValueError,'MEMBER_SIGNATURE_CHANGED'):
            subject.verify_graph(self.data,graph)

    def test_source_hash_and_child_join_scope_reject(self):
        with mock.patch.object(subject.shared,'sha_file',return_value='wrong'):
            with self.assertRaisesRegex(ValueError,'SOURCE_CHANGED'):subject.verify_source(self.root)
        data=copy.deepcopy(self.data)
        data['stage2_active_dependency_worklist']['items'][subject.GRAPH]['control']['outgoing_graph_edges']=[]
        with self.assertRaisesRegex(ValueError,'CHILD_JOIN_CHANGED'):
            subject.build(data,self.graphs,self.root)

    def test_sprite_class_bindings_and_other_versions_preserved(self):
        d=subject.publish_sprite_class(copy.deepcopy(self.data),self.root)
        key='COMPILED_DI_CLASS::/Script/Niagara.NiagaraDataInterfaceSpriteRendererInfo'
        self.assertEqual(d['stage2_active_dependency_worklist']['items'][key]['control']['version_proofs'][subject.VERSION]['ue_rule'],'PROVEN')
        for k,row in self.data['stage2_active_dependency_worklist']['items'].items():
            if k!=key:self.assertEqual(row['control']['version_proofs'],d['stage2_active_dependency_worklist']['items'][k]['control']['version_proofs'])
        bad=copy.deepcopy(self.data)
        bad['stage2_compiled_domain_inventory']['ue_source_commit']='wrong'
        with self.assertRaisesRegex(ValueError,'INVENTORY_VERSION_CHANGED'):subject.publish_sprite_class(bad,self.root)


if __name__=='__main__':unittest.main()
