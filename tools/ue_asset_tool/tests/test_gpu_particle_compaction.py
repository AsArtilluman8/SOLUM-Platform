import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from ueassettool.gpu_particle_compaction import compile_gpu_particle_compaction
from ueassettool.gpu_composite_schedule import SOURCE_REVISION

BASE = Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/warrior/ultimate_chain_shield/import_pipeline/gpu_programs')


class GpuCompactionTests(unittest.TestCase):
    def test_original_six_update_layouts_compile(self):
        manifest = json.loads((BASE / 'manifest.json').read_bytes())
        schedules = json.loads((BASE / 'source_composite_schedule.json').read_bytes())['programs']
        compiler, validator = shutil.which('glslc'), shutil.which('spirv-val')
        if not compiler or not validator: self.skipTest('Existing shader tools unavailable')
        tested = 0
        with tempfile.TemporaryDirectory(prefix='solum-gpu-compaction-') as temporary:
            for program in manifest['programs']:
                if program['stage'] != 'update': continue
                emitter = program['source_program'].rsplit('.', 1)[1]
                schedule = next(x for x in schedules if x['source_script'].endswith(':'+emitter+'.GPUComputeScript'))
                shader, receipt = compile_gpu_particle_compaction(program['field_layout'], schedule)
                p = Path(temporary) / (str(tested) + '.comp'); p.write_text(shader)
                result = subprocess.run([compiler, '--target-env=vulkan1.0', '-O', str(p), '-o', str(p.with_suffix('.spv'))], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                result = subprocess.run([validator, '--target-env', 'vulkan1.0', str(p.with_suffix('.spv'))], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertFalse(receipt['gpu_executed']); tested += 1
        self.assertEqual(tested, 6)

    def test_unknown_alive_or_source_stage_rejects(self):
        schedule = {'source_revision': SOURCE_REVISION, 'source_schedule_certified': True,
                    'source_kills_particles': True}
        with self.assertRaisesRegex(ValueError, 'ALIVE_FIELD_REQUIRED'):
            compile_gpu_particle_compaction([{'name':'Particles.Age', 'offset_vec4':0, 'kind':'float','width':1}], schedule)
        with self.assertRaisesRegex(ValueError, 'SOURCE_KILLING_STAGE_REQUIRED'):
            compile_gpu_particle_compaction([], {})


if __name__ == '__main__': unittest.main()
