"""Source contract negatives, no runtime or final-value parity claim."""
import copy
import json
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import ue_stage2_user_float_binding_contract as subject

STATE = Path('/root/.local/state/solum-codex/644af050bc09e8fe')
DONOR = Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS')


class OverrideFixtures(unittest.TestCase):
    def test_template_then_instance_and_not_template_instance(self):
        a, b, c = [struct.pack('<f', value) for value in (2, 3, 4)]
        self.assertEqual(subject.override_reference(a, b, c), c)
        self.assertEqual(subject.override_reference(a, b, c, is_template=True), b)
        self.assertEqual(subject.override_reference(a), a)

    def test_no_clamp_or_decimal_reencoding(self):
        negative = struct.pack('<f', -100)
        self.assertEqual(subject.override_reference(negative), negative)
        nan = bytes.fromhex('0100c07f')
        self.assertEqual(subject.override_reference(nan), nan)

    def test_wrong_native_payload_size_rejected(self):
        for value in (b'', b'123', b'12345', 2.0):
            with self.assertRaisesRegex(ValueError, 'TYPED_PAYLOAD_REQUIRED'):
                subject.override_reference(value)


class NativeBindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((DONOR / 'translated/three_pack_source_behavior_requirements.json').read_bytes())
        cls.index = json.loads((DONOR / 'editor_native_export_v1/run_repair_v1/index.json').read_bytes())
        cls.root = STATE / 'stage2_ue_source' / subject.COMMIT
        cls.cache = STATE / 'stage2_export_cache'
        cls.packet = subject.build(cls.data, cls.root, cls.cache, cls.index)

    def changed_effect(self):
        data = dict(self.data)
        data['effects'] = list(self.data['effects'])
        offset = next(i for i, e in enumerate(data['effects'])
                      if e['saved_engine'] == subject.VERSION and e['source_exposed_parameters'])
        data['effects'][offset] = copy.deepcopy(data['effects'][offset])
        return data, data['effects'][offset]

    def test_four_keys_eleven_original_typed_bindings(self):
        self.assertEqual(self.packet['required_links'], 11)
        self.assertEqual(len(self.packet['bindings']), 4)
        self.assertEqual(self.packet['final_values'], 'NOT_ASSUMED_DEFAULT')

    def test_default_mutation_does_not_become_source_truth(self):
        data, effect = self.changed_effect()
        effect['source_exposed_parameters'][0]['value'] += 1
        with self.assertRaisesRegex(ValueError, 'EXPOSED_STORE_CHANGED'):
            subject.build(data, self.root, self.cache, self.index)

    def test_raw_bytes_mutation_rejected(self):
        data, effect = self.changed_effect()
        effect['source_exposed_parameters'][0]['raw_le_hex'] = '00000000'
        with self.assertRaisesRegex(ValueError, 'EXPOSED_STORE_CHANGED'):
            subject.build(data, self.root, self.cache, self.index)

    def test_source_root_hash_changed_rejected(self):
        data, effect = self.changed_effect()
        effect['source_sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'ROOT_SOURCE_CHANGED'):
            subject.build(data, self.root, self.cache, self.index)

    def test_native_hash_guard(self):
        with patch.object(subject.hashlib, 'sha256') as sha:
            sha.return_value.hexdigest.return_value = '0' * 64
            with self.assertRaisesRegex(ValueError, 'NATIVE_SOURCE_CHANGED'):
                subject.verify_sources(self.root)

    def test_ue50_proofs_untouched(self):
        for row in self.data['stage2_active_dependency_worklist']['items'].values():
            if row['kind'] != 'USER_PARAMETER':
                continue
            for version, proof in row['control']['version_proofs'].items():
                if version != subject.VERSION:
                    self.assertNotEqual(proof.get('writer'), 'ue_stage2_user_float_binding_contract_v1')


if __name__ == '__main__':
    unittest.main()
