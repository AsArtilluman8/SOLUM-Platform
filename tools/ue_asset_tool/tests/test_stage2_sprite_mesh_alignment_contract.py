import copy
import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import ue_stage2_sprite_mesh_alignment_contract as contract


class AlignmentTest(unittest.TestCase):
    def test_disabled_preserves_map(self):
        incoming = {'Particles.SpriteFacing': (3, 4, 5), 'other': 42}
        self.assertEqual(contract.reference(incoming), incoming)

    def test_all_static_branch_combinations(self):
        for facing in (False, True):
            for alignment in (False, True):
                result = contract.reference({'other': 42}, set_facing=facing, set_alignment=alignment)
                self.assertEqual('Particles.SpriteFacing' in result, facing)
                self.assertEqual('Particles.SpriteAlignment' in result, alignment)
                self.assertEqual(result['other'], 42)

    def test_identity_defaults(self):
        result = contract.reference({}, set_facing=True, set_alignment=True)
        self.assertEqual(result['Particles.SpriteFacing'], (1, 0, 0))
        self.assertEqual(result['Particles.SpriteAlignment'], (0, 1, 0))

    def test_nonunit_not_normalized(self):
        self.assertEqual(contract.rotate((1, 0, 0), (0, 0, 0, 2)), (4, 0, 0))

    def test_half_turn(self):
        self.assertEqual(contract.rotate((1, 0, 0), (0, 0, 1, 0)), (-1, 0, 0))

    def test_zero_quaternion_not_repaired(self):
        self.assertEqual(contract.rotate((1, 2, 3), (0, 0, 0, 0)), (0, 0, 0))


class SavedSourceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(Path(os.environ['SOLUM_STAGE2_LEDGER']).read_bytes())
        cls.graph = contract.shared.load_graphs(cls.data,
            Path(os.environ['SOLUM_STAGE2_EDITOR_ARCHIVE']), contract.SPECS)[contract.KEY]

    def test_current_full_source_build(self):
        packet = contract.build(copy.deepcopy(self.data), self.graph,
                                Path(os.environ['SOLUM_STAGE2_UE_SOURCE']))
        self.assertEqual(packet['execution'], 'NOT_TESTED')

    def test_switch_mutation_rejected(self):
        graph = copy.deepcopy(self.graph)
        properties = graph['nodes'][6]['native_properties']['properties']
        next(p for p in properties if p['name'] == 'InputParameterName')['value_ue_text'] = 'WrongSwitch'
        with self.assertRaisesRegex(ValueError, 'SWITCH_IDENTITY_CHANGED'):
            contract.verify(graph)

    def test_source_link_mutation_rejected(self):
        graph = copy.deepcopy(self.graph)
        graph['nodes'][3]['pins'][0]['linked_pin_keys'] = ['1:0']
        with self.assertRaisesRegex(ValueError, 'TOPOLOGY_CHANGED'):
            contract.verify(graph)

    def test_version_mutation_rejected(self):
        graph = copy.deepcopy(self.graph)
        graph['resolved_version'] = '0' * 32
        with self.assertRaisesRegex(ValueError, 'SOURCE_VERSION_CHANGED'):
            contract.verify(graph)


if __name__ == '__main__':
    unittest.main()
