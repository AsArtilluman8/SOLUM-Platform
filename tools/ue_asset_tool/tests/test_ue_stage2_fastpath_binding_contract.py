"""FastPath vs DI binding, pinned compiled declarations and source-only guards."""
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import ue_stage2_fastpath_binding_contract as subject


ENV = ('SOLUM_STAGE2_LEDGER', 'SOLUM_STAGE2_UE_SOURCE')


@unittest.skipUnless(all(os.environ.get(k) for k in ENV), 'pinned source/ledger required')
class BindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = Path(os.environ[ENV[0]]); cls.raw = cls.path.read_bytes()
        cls.data = json.loads(cls.raw); cls.root = Path(os.environ[ENV[1]])
        cls.others = cls.other_proofs(cls.data)
        cls.updated = subject.build_proof(cls.data, cls.root)

    @staticmethod
    def other_proofs(data):
        return hashlib.sha256(json.dumps({k: {v: p for v, p in row['control']['version_proofs'].items()
                                              if k not in subject.KEYS or v != subject.VERSION}
                                          for k, row in data['stage2_active_dependency_worklist']['items'].items()}, sort_keys=True).encode()).hexdigest()

    def test_positive_nonmember_owner_preserves_disk_other_versions(self):
        self.assertEqual(self.path.read_bytes(), self.raw)
        self.assertEqual(self.other_proofs(self.updated), self.others)
        for key in subject.KEYS:
            proof = self.updated['stage2_active_dependency_worklist']['items'][key]['control']['version_proofs'][subject.VERSION]
            self.assertTrue(subject.version_rule_proven(proof))
            self.assertEqual(len(proof['rule']['compiled_binding_rows']), 5)
            self.assertIn('NOT a UNiagaraDataInterface', proof['rule']['resource_binding'])

    def small(self):
        return {'stage2_native_source_batch': {'ue_commit': subject.COMMIT},
                'stage2_compiled_domain_inventory': copy.deepcopy(self.data['stage2_compiled_domain_inventory']),
                'stage2_active_dependency_worklist': {'items': {k: copy.deepcopy(self.data['stage2_active_dependency_worklist']['items'][k])
                                                               for k in (*subject.KEYS, subject.shared.MATRIX_SIGNATURE)}}}

    def test_bad_owner_or_fabricated_di_row_rejected(self):
        for mutation in ('owner', 'di'):
            small = self.small()
            programs = [p for k, r in small['stage2_compiled_domain_inventory']['per_effect'].items()
                        if k.startswith('/Game/Barbar/') for p in r['program_bindings']]
            program = next(p for p in programs if ['FastMatrixToQuaternion', 'FastPathLibrary'] in p['external_calls'])
            if mutation == 'owner':
                next(c for c in program['external_calls'] if c[0] == 'FastMatrixToQuaternion')[1] = 'MissingDI'
            else:
                program['di_owners'].append(['FastPathLibrary', '/Script/Niagara.NiagaraDataInterface'])
            with self.assertRaisesRegex(ValueError, 'OWNER_CHANGED'):
                subject.binding_rows(small)

    def test_wrong_source_epoch_and_matrix_semantics_rejected(self):
        small = self.small(); small['stage2_compiled_domain_inventory']['ue_engine'] = '5.0'
        with self.assertRaisesRegex(ValueError, 'IDENTITY_CHANGED'):
            subject.binding_rows(small)
        small = self.small()
        small['stage2_active_dependency_worklist']['items'][subject.shared.MATRIX_SIGNATURE]['control']['version_proofs'][subject.VERSION]['ue_rule'] = 'UNASSESSED'
        with self.assertRaisesRegex(ValueError, 'MATRIX_SOURCE_NOT_PROVEN'):
            subject.build_proof(small, self.root)

    def test_compiled_bytecode_identity_cannot_be_swapped(self):
        small = self.small()
        rows = subject.binding_rows(small)
        effect, script = rows[0]['effect'], rows[0]['script']
        program = next(p for p in small['stage2_compiled_domain_inventory']['per_effect'][effect]['program_bindings'] if p['script'] == script)
        program['compiled_code_sha256'] = {'LastHlslTranslation': 'OTHER'}
        with self.assertRaisesRegex(ValueError, 'BINDINGS_CHANGED'):
            subject.binding_rows(small)

    def test_runtime_bridge_source_mutation_rejected(self):
        original = subject.shared.sha_file
        with mock.patch.object(subject.shared, 'sha_file', side_effect=lambda p: 'OTHER' if p == self.root / subject.CONTEXT[0] else original(p)):
            with self.assertRaisesRegex(ValueError, 'CONTEXT_SOURCE_CHANGED'):
                subject.verify_source(self.root)


if __name__ == '__main__':
    unittest.main()
