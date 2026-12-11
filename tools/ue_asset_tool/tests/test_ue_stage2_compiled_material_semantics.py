"""Source-call closure is not equivalent to runtime or visual acceptance."""
import sys
from pathlib import Path
import unittest
import copy
import gzip
import hashlib
import json
import tempfile
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import ue_stage2_compiled_material_semantics as subject


class ClosureTests(unittest.TestCase):
    def test_all_branches_and_overloads_are_retained(self):
        text = '''
float helper(float x) { return sqrt(x); }
float helper(float2 x) { return length(x); }
float other(float x) { return helper(x); }
void MainPS(float x) { if(x>0) { other(x); } else { helper(float2(x,x)); } }
'''
        r = subject.source_function_closure(text, ['MainPS'])
        self.assertEqual(r['gaps'], [])
        self.assertEqual(set(r['functions']), {'MainPS', 'other', 'helper'})
        self.assertEqual(len(r['functions']['helper']), 2)
        self.assertEqual(r['proof_credit'], 0)

    def test_unresolved_helper_is_not_an_intrinsic(self):
        r = subject.source_function_closure('float MainPS(float x) { return MissingUE(x); }', ['MainPS'])
        self.assertEqual(r['gaps'], [dict(owner='MainPS', reason='HLSL_FUNCTION_SOURCE_MISSING', actual='MissingUE')])

    def test_texture_reads_are_explicit_and_unknown_methods_are_rejected(self):
        r = subject.source_function_closure('float MainPS(float x) { return T.Sample(S,float2(x,x)).r; }', ['MainPS'])
        self.assertEqual(r['gaps'], [])
        self.assertEqual(r['functions']['MainPS'][0]['resource_methods'], ['Sample'])
        r = subject.source_function_closure('float MainPS(float x) { return T.Unknown(x); }', ['MainPS'])
        self.assertEqual(r['gaps'][0]['reason'], 'HLSL_RESOURCE_METHOD_UNASSESSED')

    def test_comments_directives_and_nested_braces_do_not_change_reachability(self):
        text = '''
#line 19 "Fake()"
// absent(x) {
float MainPS(float x) { /* Missing(x) } */ if(x) { return sin(x); } return cos(x); }
'''
        self.assertEqual(subject.source_function_closure(text, ['MainPS'])['gaps'], [])

    def test_missing_entry_and_truncated_source_rejected(self):
        with self.assertRaisesRegex(ValueError, 'ENTRY_MISSING'):
            subject.source_function_closure('float NotThePixelEntry(float x) {return x;}', ['MainPS'])
        with self.assertRaisesRegex(ValueError, 'BODY_TRUNCATED'):
            subject.source_function_closure('float MainPS(float x) { if(x) {return x;} ', ['MainPS'])

    def test_changed_cached_bytes_are_not_source_authority(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            raw = b'float MainPS(float x) { return x; }'
            (path/'source.gz').write_bytes(gzip.compress(raw))
            manifest = dict(cache_manifest={'shader.usf':dict(cache='source.gz',
                bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())})
            self.assertEqual(subject.read_blob(path,manifest,'shader.usf'),raw)
            (path/'source.gz').write_bytes(gzip.compress(raw.replace(b'return x',b'return 0')))
            with self.assertRaisesRegex(ValueError,'SOURCE_CACHE_CHANGED'):
                subject.read_blob(path,manifest,'shader.usf')


class ActualMaterialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        state = Path('/root/.local/state/solum-codex/644af050bc09e8fe')
        cls.path = Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/three_pack_source_behavior_requirements.json')
        if not cls.path.exists():
            raise unittest.SkipTest('exact cached Editor/source inputs required')
        cls.original = cls.path.read_bytes()
        cls.data = json.loads(cls.original)
        cls.inputs = dict(export_cache=state/'stage2_export_cache',
            index=json.loads(Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/editor_native_export_v1/run_repair_v1/index.json').read_bytes()),
            source_root=state/'stage2_ue_source',
            instance_audit=json.loads((state/'stage2_material_instance_chain_audit.json').read_bytes()),
            graph_audit=json.loads((state/'stage2_particle_material_dependency_audit.json').read_bytes()),
            shader_caches=[state/'stage2_warrior_shader_directory_recovery_cache',state/'stage2_exact_inherited_material_cache'])
        # One real positive fixture. Negative publisher cases do not repeat
        # parsing 100+ unchanged shader programs or clone the complete ledger.
        cls.packet = subject.selected_material_packet(cls.data, **cls.inputs)
        keys = {'MATERIAL_CHAIN_OBJECT::'+p for p in cls.packet['selected_graphs']}
        cls.small = dict(stage2_active_dependency_worklist=dict(items={
            k:copy.deepcopy(cls.data['stage2_active_dependency_worklist']['items'][k]) for k in keys}))
        for item in cls.small['stage2_active_dependency_worklist']['items'].values():
            item['control']['version_proofs']['5.1.1-23901901 ++UE5+Release-5.1']['ue_rule']='UNASSESSED'

    def test_four_families_exact_shader_and_nested_function_closure(self):
        self.assertEqual(len(self.packet['selected_graphs']),4)
        self.assertEqual(self.packet['gaps'],[])
        self.assertEqual(self.packet['execution'],'NOT_TESTED')
        for p in self.packet['packets']:
            for program in p['source_programs'].values():
                self.assertEqual(program['closure']['gaps'],[])
                self.assertEqual(program['closure']['roots'],['MainPS','CalcPixelMaterialInputs','DefaultLitBxDF'])
                self.assertGreater(len(program['closure']['functions']),20)
        self.assertTrue(all(rows for rows in self.packet['family_variants'].values()))
        # Exact inherited MI_Energy_Fire must not borrow Aura's source capture.
        self.assertTrue(any('MI_Energy_Fire' in r['material']
            for rows in self.packet['family_variants'].values() for r in rows))

    def test_publish_and_negative_packet_comparison(self):
        with mock.patch.object(subject,'selected_material_packet',return_value=self.packet):
            data = copy.deepcopy(self.small)
            published = subject.publish_selected_material_sources(data,self.packet,**self.inputs)
            self.assertEqual(len(published),4)
            bad = copy.deepcopy(self.packet)
            first = next(iter(bad['packets'][0]['source_programs'].values()))
            first['closure']['functions'].pop('CalcPixelMaterialInputs')
            with self.assertRaisesRegex(ValueError,'SOURCE_PACKET_CHANGED'):
                subject.publish_selected_material_sources(copy.deepcopy(self.small),bad,**self.inputs)
        self.assertEqual(self.path.read_bytes(),self.original)

    def test_unresolved_function_or_wrong_version_cannot_be_published(self):
        for field,value in [('gaps',[dict(reason='UNRESOLVED')]),('commit','wrong-version')]:
            packet = dict(self.packet,**{field:value})
            with self.assertRaisesRegex(ValueError,'SOURCE_CLOSURE_INCOMPLETE'):
                subject.publish_selected_material_sources(copy.deepcopy(self.small),packet,**self.inputs)


if __name__ == '__main__':
    unittest.main()
