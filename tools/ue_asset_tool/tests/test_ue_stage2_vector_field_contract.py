"""Vector-field stencil, typed compiled bindings and fail-closed source gates."""
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import ue_stage2_vector_field_contract as subject


class StencilTests(unittest.TestCase):
    def test_cell_center_seam_and_negative_wrapping(self):
        self.assertEqual(subject.sample_stencil((.25, .25, .25), (0, 0, 0), (1, 1, 1), (2, 2, 2), (False, False, False)),
                         ((0, 0, 0), (1, 1, 1), (0., 0., 0.)))
        self.assertEqual(subject.sample_stencil((0, 0, 0), (0, 0, 0), (1, 1, 1), (2, 2, 2), (False, False, False)),
                         ((0, 0, 0), (0, 0, 0), (.5, .5, .5)))
        self.assertEqual(subject.sample_stencil((0, 0, 0), (0, 0, 0), (1, 1, 1), (2, 2, 2), (True, True, True)),
                         ((1, 1, 1), (0, 0, 0), (.5, .5, .5)))
        with self.assertRaisesRegex(ValueError, 'FIXTURE'):
            subject.sample_stencil((0, 0, 0), (0, 0, 0), (1, 0, 1), (2, 2, 2), (False, False, False))


ENV = ('SOLUM_STAGE2_LEDGER', 'SOLUM_STAGE2_EDITOR_ARCHIVE', 'SOLUM_STAGE2_UE_SOURCE')


@unittest.skipUnless(all(os.environ.get(k) for k in ENV), 'pinned inputs required')
class SourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = Path(os.environ[ENV[0]]); cls.raw = cls.path.read_bytes()
        cls.data = json.loads(cls.raw); cls.root = Path(os.environ[ENV[2]])
        cls.graphs = subject.shared.load_graphs(cls.data, Path(os.environ[ENV[1]]), subject.SPECS)
        cls.graph = cls.graphs[subject.GRAPH]
        cls.others = cls.other_proofs(cls.data)
        cls.updated = subject.build_proof(cls.data, cls.graphs, cls.root)

    @staticmethod
    def other_proofs(data):
        return hashlib.sha256(json.dumps({k: {v: p for v, p in r['control']['version_proofs'].items()
                                              if k not in subject.KEYS or v != subject.VERSION}
                                          for k, r in data['stage2_active_dependency_worklist']['items'].items()}, sort_keys=True).encode()).hexdigest()

    def test_positive_source_only_preserves_other_versions_disk_and_aliases(self):
        self.assertEqual(self.path.read_bytes(), self.raw)
        self.assertEqual(self.other_proofs(self.updated), self.others)
        self.assertEqual(len(subject.binding_rows(self.data)), 18)
        for key in subject.KEYS:
            p = self.updated['stage2_active_dependency_worklist']['items'][key]['control']['version_proofs'][subject.VERSION]
            self.assertTrue(subject.version_rule_proven(p))
            self.assertIn('NOT', p['rule']['typed_external_inputs'])

    def test_graph_receiver_point_signature_type_mutations_rejected(self):
        for index, field, value in ((0, 'linked_pin_keys', ['1:0']), (1, 'linked_pin_keys', ['58:2']), (2, 'type', {})):
            graph = copy.deepcopy(self.graph)
            graph['nodes'][45]['pins'][index][field] = value
            with self.assertRaisesRegex(ValueError, 'SEMANTICS_CHANGED'):
                subject.graph_binding(self.data, graph)
        graph = copy.deepcopy(self.graph); graph['engine_version'] = '5.0'
        with self.assertRaisesRegex(ValueError, 'VERSION_CHANGED'):
            subject.graph_binding(self.data, graph)

    def test_compiled_di_owner_mismatch_and_code_mutation_rejected(self):
        inventory = copy.deepcopy(self.data['stage2_compiled_domain_inventory'])
        row = subject.binding_rows(self.data)[0]
        p = next(p for p in inventory['per_effect'][row['effect']]['program_bindings'] if p['script'] == row['script'])
        p['di_owners'] = [r for r in p['di_owners'] if r[0] != row['receiver']]
        with self.assertRaisesRegex(ValueError, 'OWNER_CHANGED'):
            subject.binding_rows({'stage2_compiled_domain_inventory': inventory})
        inventory = copy.deepcopy(self.data['stage2_compiled_domain_inventory'])
        p = next(p for p in inventory['per_effect'][row['effect']]['program_bindings'] if p['script'] == row['script'])
        p['compiled_code_sha256'] = {'LastHlslTranslation': 'OTHER'}
        with self.assertRaisesRegex(ValueError, 'BINDINGS_CHANGED'):
            subject.binding_rows({'stage2_compiled_domain_inventory': inventory})

    def test_native_sampler_source_hash_change_rejected(self):
        original = subject.shared.sha_file
        target = self.root.parents[3] / 'Engine/Source/Runtime/Engine/Private/VectorField.cpp'
        with mock.patch.object(subject.shared, 'sha_file', side_effect=lambda p: 'OTHER' if p == target else original(p)):
            with self.assertRaisesRegex(ValueError, 'SOURCE_CHANGED'):
                subject.verify_source(self.root)


if __name__ == '__main__':
    unittest.main()
