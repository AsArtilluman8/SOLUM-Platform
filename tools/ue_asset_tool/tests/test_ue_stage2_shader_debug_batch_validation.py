import copy
import hashlib
import json
from pathlib import Path
import sys
import unittest
import os
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import ue_stage2_shader_debug_batch_validation as s


class InheritedSlots(unittest.TestCase):
    def test_native_section_requires_exact_material_and_slot(self):
        bindings=[dict(mesh='mesh',slot=0,material='actual')]
        native=dict(schema='SOLUM_NATIVE_MESH_SECTIONS_V1',path='mesh',
            status='NATIVE_MESH_SECTIONS_CAPTURED',
            static_material_slots=[dict(material='actual')],
            lods=[dict(lod=0,sections=[dict(material_index=0,material_index_valid=True)])])
        result=s.validate_inherited_sections(bindings,{'mesh':native})
        self.assertEqual(result[0]['material'],'actual')
        for change in ('material','slot','valid','lods','identity'):
            n=copy.deepcopy(native)
            if change=='material':n['static_material_slots'][0]['material']='sibling'
            elif change=='slot':n['lods'][0]['sections'][0]['material_index']=1
            elif change=='valid':n['lods'][0]['sections'][0]['material_index_valid']=False
            elif change=='lods':n['lods']=[]
            else:n['path']='other'
            with self.assertRaisesRegex(ValueError,'INHERITED_NATIVE_'):
                s.validate_inherited_sections(bindings,{'mesh':n})

    def test_missing_slot_material_cannot_borrow_sibling_capture(self):
        mesh='/Game/Mesh.Mesh'; material='/Game/Actual.Actual'
        effect=dict(asset_path='/Game/Effect.Effect',emitters=[dict(enabled=True,
            renderers=[dict(path='renderer', **{'class':'/Script/Niagara.NiagaraMeshRendererProperties'},
                source_properties={'bIsEnabled':'True','bOverrideMaterials':'False'})])],
            renderer_resource_requirements=[dict(renderer='renderer',material_parent_chains=[],resources=[mesh])])
        doc=dict(objects=[dict(path=mesh,**{'class':'/Script/Engine.StaticMesh'},
            properties=[dict(name='StaticMaterials',value_ue_text="((MaterialInterface=/Script/Engine.MaterialInstanceConstant'/Game/Actual.Actual'))")])])
        row=s.inherited_mesh_material_diagnostic(effect,{mesh:doc},{'/Game/Sibling.Sibling'})[0]
        self.assertEqual(row['material'],material)
        self.assertEqual(row['status'],'EXACT_MATERIAL_CAPTURE_MISSING')
        self.assertEqual(row['proof_credit'],0)
        present=s.inherited_mesh_material_diagnostic(effect,{mesh:doc},{material})[0]
        self.assertEqual(present['status'],'CAPTURE_PRESENT_NATIVE_SLOT_JOIN_STILL_REQUIRED')
        effect['emitters'][0]['renderers'][0]['source_properties']['bOverrideMaterials']='True'
        with self.assertRaisesRegex(ValueError,'OVERRIDE_REQUIRES_SEPARATE_BINDING'):
            s.inherited_mesh_material_diagnostic(effect,{mesh:doc},{material})


class Metadata(unittest.TestCase):
    def setUp(self):
        target={'materials':['/Game/A.A','/Game/B.B'],'meshes':[],'vector_fields':[]}
        self.sub={'original_export_sha256':'original','plugin_sha256':{'native':'exact'},
                  'counts':{'materials':2},'targets_sha256':hashlib.sha256(json.dumps(target,sort_keys=True).encode()).hexdigest()}
        self.execution={'editor_exit':0,'input_files_unchanged':True,'original_assets_resaved':False,
            'editor_version':'5.1.1-23901901+++UE5+Release-5.1','prior_export_sha256':'original',
            'plugin_source_sha256':{'native':'exact'},'input_archive_sha256':'input',
            'output_files':{'stage2_material_shader_debug_supplement.tar.gz':{'sha256':'archive'}}}
        self.index={'engine_version':self.execution['editor_version'],'input_archive_sha256':'input',
                    'original_assets_resaved':False,'errors':[],'targets':target,'counts':{'materials':2,'captured':2}}

    def test_complete_metadata_is_not_automatic_semantic_credit(self):
        self.assertIsNone(s.validate_metadata(self.sub,self.execution,self.index,'archive'))

    def test_execution_or_plugin_epoch_changed(self):
        for key,value in (('input_files_unchanged',False),('original_assets_resaved',True),('editor_exit',1),('editor_version','5.0'),('plugin_source_sha256',{})):
            e=copy.deepcopy(self.execution);e[key]=value
            with self.assertRaisesRegex(ValueError,'EXECUTION_IDENTITY_CHANGED'):s.validate_metadata(self.sub,e,self.index,'archive')

    def test_targets_cannot_be_silently_reduced(self):
        i=copy.deepcopy(self.index);i['targets']['materials'].pop()
        with self.assertRaisesRegex(ValueError,'TARGET_OR_INPUT_CHANGED'):s.validate_metadata(self.sub,self.execution,i,'archive')
        i=copy.deepcopy(self.index);i['errors']=['one material failed']
        with self.assertRaisesRegex(ValueError,'TARGET_OR_INPUT_CHANGED'):s.validate_metadata(self.sub,self.execution,i,'archive')

    def test_archive_identity_required(self):
        with self.assertRaisesRegex(ValueError,'ARCHIVE_CHANGED'):s.validate_metadata(self.sub,self.execution,self.index,'wrong')

@unittest.skipUnless(os.getenv('SOLUM_STAGE2_LEDGER'),'saved ledger required')
class SavedCook(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads(Path(os.environ['SOLUM_STAGE2_LEDGER']).read_bytes())
        cls.cache=Path('/root/.local/state/solum-codex/644af050bc09e8fe/stage2_warrior_shader_debug_cache')
        cls.validation=json.loads((cls.cache/'manifest.json').read_bytes())

    def test_selected_scope_preserves_other_proofs_and_missing_material(self):
        d=copy.deepcopy(self.data)
        result=s.publish_selected_cook(d,self.validation,self.cache)
        self.assertTrue(result['published'])
        self.assertTrue(result['unresolved'])
        changed=set(result['published'])
        for key,row in self.data['stage2_active_dependency_worklist']['items'].items():
            for version,proof in row['control']['version_proofs'].items():
                if key not in changed or version!='5.1.1-23901901 ++UE5+Release-5.1':
                    self.assertEqual(proof,d['stage2_active_dependency_worklist']['items'][key]['control']['version_proofs'][version])
        for unresolved in result['unresolved']:
            self.assertNotIn('MATERIAL_COOK_EFFECT::'+unresolved['effect'],changed)

    def test_reduced_targets_rejected(self):
        v=copy.deepcopy(self.validation)
        v['materials'].pop(next(iter(v['materials'])))
        with self.assertRaisesRegex(ValueError,'ACTIVE_TARGET_JOIN_CHANGED'):
            s.publish_selected_cook(copy.deepcopy(self.data),v,self.cache)

    def test_recovery_only_changes_previously_unproven_version_proofs(self):
        cache=Path('/root/.local/state/solum-codex/644af050bc09e8fe/stage2_warrior_shader_directory_recovery_cache')
        validation=json.loads((cache/'manifest.json').read_bytes())
        d=copy.deepcopy(self.data)
        result=s.publish_selected_cook(d,validation,cache,only_unproven=True)
        changed=set(result['published'])
        for key,row in self.data['stage2_active_dependency_worklist']['items'].items():
            for version,proof in row['control']['version_proofs'].items():
                if key in changed and version=='5.1.1-23901901 ++UE5+Release-5.1':
                    self.assertNotEqual(proof['ue_rule'],'PROVEN')
                else:
                    self.assertEqual(proof,d['stage2_active_dependency_worklist']['items'][key]['control']['version_proofs'][version])
        self.assertTrue(all(row['REASON_CODE']=='NO_SELECTED_MATERIAL_CHAIN'
                            for row in result['unresolved']))
        self.assertTrue(all(row['materials']==[] for row in result['unresolved']))

    def test_inherited_material_joins_native_sections_not_sibling(self):
        import tempfile
        import submit_ue_stage2_material_cook as submit
        runtime=Path('/root/.local/state/solum-codex/644af050bc09e8fe')
        exact=runtime/'stage2_exact_inherited_material_cache'
        recovery=runtime/'stage2_warrior_shader_directory_recovery_cache'
        if not (exact/'manifest.json').exists():self.skipTest('exact acquisition not collected')
        sources=[(json.loads((p/'manifest.json').read_bytes()),p) for p in (recovery,exact)]
        effect=next(e for e in self.data['effects'] if e['asset_path'].endswith('PS_BarBar_FireWall_Slash.PS_BarBar_FireWall_Slash'))
        mesh='/Game/Barbar/Meshes/SM_firewall_slash.SM_firewall_slash'
        index=json.loads((submit.prior.BASE/'index.json').read_bytes())
        docs={mesh:submit.prior.read_cached(submit.prior.CACHE/index['packages'][mesh.split('.')[0]]['file'])}
        with tempfile.TemporaryDirectory() as directory:
            cache=Path(directory)
            merged=s.merge_validated_sources(sources,cache)
            bindings=s.inherited_mesh_material_diagnostic(effect,docs,set(merged['materials']))
            sections=s.validate_inherited_sections(bindings,merged['mesh_sections'])
            entry=dict(bindings=bindings,sections=sections,meshes=merged['mesh_sections'],mesh_documents=docs)
            d=copy.deepcopy(self.data)
            result=s.publish_selected_cook(d,merged,cache,only_unproven=True,inherited={effect['asset_path']:entry})
            key='MATERIAL_COOK_EFFECT::'+effect['asset_path']
            self.assertEqual(result['published'],[key])
            for other,row in self.data['stage2_active_dependency_worklist']['items'].items():
                if other!=key:self.assertEqual(row,d['stage2_active_dependency_worklist']['items'][other])
            bad=copy.deepcopy(entry);bad['sections'][0]['material']='sibling'
            with self.assertRaisesRegex(ValueError,'SECTION_CHANGED'):
                s.publish_selected_cook(copy.deepcopy(self.data),merged,cache,only_unproven=True,inherited={effect['asset_path']:bad})

if __name__=='__main__':unittest.main()
