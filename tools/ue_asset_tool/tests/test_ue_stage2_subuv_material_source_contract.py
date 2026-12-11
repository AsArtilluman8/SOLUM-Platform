import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import ue_stage2_subuv_material_source_contract as subject
from ue_source_behavior_cache import read_cached


class FormulaTests(unittest.TestCase):
    def test_depth_zero_negative_behind_and_full(self):
        self.assertEqual(subject.depth_reference(1, 0, 10, 10, False), 0)
        self.assertEqual(subject.depth_reference(.5, 2, 12, 10, False), .5)
        self.assertEqual(subject.depth_reference(1, -1, 9, 10, False), 0)

    def test_mobile_depth_clamp_is_not_desktop(self):
        self.assertEqual(subject.depth_reference(1, 100, 65500, 70000, True), 1)
        self.assertEqual(subject.depth_reference(1, 100, 65500, 70000, False), 0)


@unittest.skipUnless(all(os.getenv(k) for k in ('SOLUM_STAGE2_LEDGER', 'SOLUM_STAGE2_SOURCE_ROOT', 'SOLUM_STAGE2_EDITOR_ARCHIVE')), 'saved source inputs required')
class SavedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(Path(os.environ['SOLUM_STAGE2_LEDGER']).read_bytes())
        cls.root = Path(os.environ['SOLUM_STAGE2_SOURCE_ROOT'])
        cls.cache = cls.root.parent/'stage2_export_cache'
        cls.index = json.loads(Path(os.environ['SOLUM_STAGE2_EDITOR_ARCHIVE']).with_name('index.json').read_bytes())
        authority = cls.data['stage2_material_instance_chain_audit']
        raw = Path(authority['audit_path']).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == authority['audit_sha256']
        cls.audit = json.loads(raw)

    def test_actual_editor_pointer_two_distinct_surface_modes(self):
        rows = subject.inspect(self.data, self.cache, self.index, self.root, self.audit)
        unlit, smoke = (rows[k] for k in subject.BASES)
        self.assertEqual(unlit['material']['ShadingModel'], 'MSM_Unlit')
        self.assertIn('Expression=', unlit['editor']['EmissiveColor'])
        self.assertEqual(smoke['material']['ShadingModel'], 'MSM_DefaultLit')
        self.assertIn('Expression=', smoke['editor']['BaseColor'])
        self.assertNotIn('Expression=', smoke['editor']['EmissiveColor'])

    def test_no_lit_credit_or_unrelated_proof_change(self):
        rows = subject.inspect(self.data, self.cache, self.index, self.root, self.audit)
        d = copy.deepcopy(self.data);subject.publish_unlit(d, rows)
        key = 'MATERIAL_CHAIN_OBJECT::'+next(iter(subject.BASES))
        for k, r in self.data['stage2_active_dependency_worklist']['items'].items():
            if k != key:
                self.assertEqual(r['control']['version_proofs'], d['stage2_active_dependency_worklist']['items'][k]['control']['version_proofs'])

    def test_source_owner_and_provenance_negatives(self):
        audit = copy.deepcopy(self.audit);audit['original_package_verification'] = {}
        with self.assertRaisesRegex(ValueError, 'AUTHORITY_MISSING'):
            subject.inspect(self.data, self.cache, self.index, self.root, audit)
        path = next(iter(subject.BASES));file = self.index['packages'][path.split('.')[0]]['file']
        doc = read_cached(self.cache/file)
        material = next(o for o in doc['objects'] if o['path'] == path)
        next(p for p in material['properties'] if p['name'] == 'EditorOnlyData')['value_ue_text'] = 'None'
        with self.assertRaisesRegex(ValueError, 'OWNER_MISSING'):
            subject.graph(doc, path)


if __name__ == '__main__': unittest.main()
