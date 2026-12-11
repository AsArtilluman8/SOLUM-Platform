"""Original CPU packet integration, not particle/Mali parity."""
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]/'scripts'
sys.path.insert(0, str(SCRIPTS))
spec = importlib.util.spec_from_file_location('prepare_source_dispatch', SCRIPTS/'prepare_source_dispatch.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
sys.path.pop(0)
ROOT = Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS')
SOURCE = ROOT/'packages/arpg_vfx_barbarianwarrior/payload/ARPG VFX - BarbarianWarrior UE5.1+/ARPG VFX - BarbarianWarrior UE5.1-5.7/Content/Barbar/Particles/CrackSlash/PS_BarBar_FireWall_Slash.uasset'
CACHE = ROOT/'translated/warrior'
PIPELINE = CACHE/'firewall_slash/import_pipeline'


class SourceDispatchPacketTests(unittest.TestCase):
    def test_original_cpu_bundle_is_coherent_but_not_admitted(self):
        if not SOURCE.is_file(): self.skipTest('original source fixture unavailable')
        packet = module.prepare(SOURCE, PIPELINE, CACHE)
        self.assertFalse(packet['runtime_admitted'])
        self.assertEqual(len(packet['source_component_refs']), 1)
        component = packet['source_component_refs'][0]
        self.assertEqual(component['native_class'], '/Script/Niagara.NiagaraComponent')
        self.assertTrue(packet['emitters'][0]['emitter'].startswith(
            component['source_particle_asset'] + '.'))
        self.assertEqual(len(packet['emitters']), 1)
        emitter = packet['emitters'][0]
        self.assertEqual((len(packet['system_program']['instructions']),
                          len(emitter['spawn']['instructions']), len(emitter['update']['instructions'])),
                         (59, 167, 69))
        self.assertEqual(len(emitter['controller']['programs']), 2)
        self.assertEqual(emitter['controller']['initial_programs'][0]['initial_history'], 'SOURCE_MAP_GET_DEFAULTS')
        self.assertEqual(packet['initial_system_program']['initial_history'], 'SOURCE_MAP_GET_DEFAULTS')
        programs = [packet['system_program'], packet['initial_system_program'],
                    emitter['spawn'], emitter['update'], *emitter['controller']['programs'],
                    *emitter['controller']['initial_programs']]
        self.assertTrue(all(p['source_sha256'] == packet['source_root_sha256'] for p in programs))
        self.assertEqual(sum(i['op'] == 'NATIVE_CURVE' for i in emitter['update']['instructions']), 2)
        self.assertEqual(packet['renderer_bindings']['first_blocker'], 'PHYSICAL_EXECUTOR_UNVERIFIED')
        self.assertIn('MALI_EXECUTION', packet['remaining'])
        self.assertNotIn('source_document', packet)  # no full graph duplication

    def test_changed_root_rejects_before_lowering(self):
        if not PIPELINE.is_dir(): self.skipTest('original source fixture unavailable')
        with tempfile.TemporaryDirectory(prefix='solum-source-root-negative-') as directory:
            source = Path(directory)/'changed.uasset'
            source.write_bytes(b'not original source')
            with self.assertRaisesRegex(ValueError, 'SOURCE_DISPATCH_ROOT_HASH_MISMATCH'):
                module.prepare(source, PIPELINE, CACHE)
