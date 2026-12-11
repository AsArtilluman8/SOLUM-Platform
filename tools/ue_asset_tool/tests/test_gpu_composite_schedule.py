import copy
import gzip
import json
from pathlib import Path
import unittest

from ueassettool.gpu_composite_schedule import certify_gpu_composite_schedule, SOURCE_REVISION

CACHE = Path('/root/.local/state/solum-codex/644af050bc09e8fe/stage2_current_programs_cache')


class GpuCompositeScheduleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        manifest = json.loads((CACHE / 'manifest.json').read_bytes())
        row = next(r for r in manifest['files'] if 'PS_BarBar_Ultimate_Chain_Shield.' in r['system_path'])
        import hashlib
        compressed = (CACHE / row['file']).read_bytes()
        assert hashlib.sha256(compressed).hexdigest() == row['gzip_sha256']
        raw = gzip.decompress(compressed)
        assert hashlib.sha256(raw).hexdigest() == row['raw_sha256']
        cls.scripts = [r for r in json.loads(raw)['after'] if r['path'].endswith('.GPUComputeScript')]

    def test_all_six_original_composites_update_newborn_same_tick_and_compact_alive(self):
        self.assertEqual(len(self.scripts), 6)
        for script in self.scripts:
            proof = certify_gpu_composite_schedule(script, source_revision=SOURCE_REVISION)
            self.assertIn('update_same_tick', proof['new_particle_sequence'])
            self.assertTrue(proof['source_kills_particles'])
            self.assertIn('group_relative_ExecIndex', proof['newborn_update_delta'])
            self.assertFalse(proof['runtime_executed'])

    def test_unknown_stage_and_wrong_version_reject(self):
        script = copy.deepcopy(self.scripts[0])
        with self.assertRaisesRegex(ValueError, 'VERSION_UNPROVEN'):
            certify_gpu_composite_schedule(script, source_revision='5.0')
        script['vm_fields']['SimulationStageMetaData'] += ',UnknownStage'
        with self.assertRaisesRegex(ValueError, 'METADATA_UNSUPPORTED'):
            certify_gpu_composite_schedule(script, source_revision=SOURCE_REVISION)

    def test_delaying_birth_update_or_removing_alive_rejects(self):
        for old, new in [('bRunUpdateLogic || bRunSpawnLogic', 'bRunUpdateLogic'),
                         ('bIsValidInstance && Context.MapUpdate.DataInstance.Alive', 'bIsValidInstance'),
                         ('Engine_DeltaTime - InterpSpawn_SpawnTime', 'Engine_DeltaTime')]:
            script = copy.deepcopy(self.scripts[0])
            original = script['vm_fields']['LastHlslTranslationGPU']
            self.assertIn(old, original)
            script['vm_fields']['LastHlslTranslationGPU'] = original.replace(old, new)
            with self.assertRaises(ValueError):
                certify_gpu_composite_schedule(script, source_revision=SOURCE_REVISION)


if __name__ == '__main__': unittest.main()
