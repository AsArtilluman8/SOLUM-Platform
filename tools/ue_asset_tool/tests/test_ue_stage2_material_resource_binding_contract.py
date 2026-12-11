"""Original source owner/native object joins, independent of shader semantics."""
import copy
import json
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import ue_stage2_material_resource_binding_contract as subject

ENV = ('SOLUM_STAGE2_LEDGER', 'SOLUM_STAGE2_UE_SOURCE', 'SOLUM_STAGE2_EDITOR_ARCHIVE')
@unittest.skipUnless(all(os.getenv(x) for x in ENV), 'saved source inputs required')
class SavedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(Path(os.environ[ENV[0]]).read_bytes())
        cls.source = Path(os.environ[ENV[1]])
        cls.native = Path(cls.data['stage2_material_variant_acquisition']['cache_manifest']).parent
        archive = Path(os.environ[ENV[2]])
        cls.roots, cls.refs = subject.mesh.owner.load_raw_roots(cls.data, archive, archive.with_name('index.json'))
        cls.audit = json.loads(Path(cls.data['stage2_material_instance_chain_audit']['audit_path']).read_bytes())

    def build(self, data=None, audit=None, roots=None):
        return subject.build(copy.deepcopy(data or self.data), self.source, self.native,
            roots or self.roots, self.refs, audit or self.audit)

    def test_original_source_native29_material_bindings97links(self):
        data = copy.deepcopy(self.data)
        report = subject.build(data, self.source, self.native, self.roots, self.refs, self.audit)
        self.assertEqual((len(report['keys']), report['links'], report['missing']), (29, 97, []))
        for key in report['keys']:
            proof = data['stage2_active_dependency_worklist']['items'][key]['control']['version_proofs'][subject.VERSION]
            self.assertTrue(subject.version_rule_proven(proof))
            self.assertIn('full shader evaluation', proof['rule']['outputs'])
        for key, row in self.data['stage2_active_dependency_worklist']['items'].items():
            for version, proof in row['control']['version_proofs'].items():
                if version != subject.VERSION or key not in report['keys']:
                    self.assertEqual(proof, data['stage2_active_dependency_worklist']['items'][key]['control']['version_proofs'][version])

    def test_empty_selected_scope_not_silent_success(self):
        data = dict(self.data, effects=[])
        with self.assertRaisesRegex(ValueError, 'EMPTY_SELECTED_SCOPE'):
            subject.selected(data, self.roots)

    def test_changed_native_material_not_identity(self):
        original = Path.read_bytes
        def altered(path):
            raw = original(path)
            return raw+b' ' if path.parent.name == 'materials' else raw
        with mock.patch.object(Path, 'read_bytes', altered):
            with self.assertRaisesRegex(ValueError, 'NATIVE_HASH_CHANGED'):
                subject.native_materials(self.data, self.native)

    def test_audit_changed_is_not_parent_authority(self):
        audit = copy.deepcopy(self.audit)
        audit['instances'] = {}
        with self.assertRaisesRegex(ValueError, 'AUDIT_CHANGED'):
            self.build(audit=audit)

    def test_changed_raw_owner_is_not_binding(self):
        roots = copy.deepcopy(self.roots)
        selected = next(iter(subject.selected(self.data, self.roots).values()))[0]
        emitter = next(em for em in roots[selected['effect']]['emitters']
                       if em['instance'] == selected['emitter'])
        before = emitter['selected_version']
        emitter['selected_version'] = 'F'*32 if before != 'F'*32 else 'E'*32
        self.assertNotEqual(emitter['selected_version'], before)
        with self.assertRaisesRegex(ValueError, 'RAW_OWNER_JOIN_CHANGED'):
            self.build(roots=roots)

    def test_unknown_live_user_binding_not_authored_default(self):
        data = copy.deepcopy(self.data)
        selected = next(r for e in data['effects'] if e['saved_engine'] == subject.VERSION
            for em in e['emitters'] if em['enabled'] for r in em['renderers']
            if r['class'].endswith('NiagaraSpriteRendererProperties') and r['source_properties']['bIsEnabled'] == 'True')
        selected['source_properties']['MaterialUserParamBinding'] = '(Parameter=(Name=User.DynamicMaterial))'
        # Raw join must reject changed authored state before evaluating a default.
        with self.assertRaisesRegex(ValueError, 'RAW'):
            subject.selected(data, self.roots)

if __name__ == '__main__':
    unittest.main()
