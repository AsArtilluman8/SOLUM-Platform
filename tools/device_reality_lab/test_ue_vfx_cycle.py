import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from tools.device_reality_lab.run_ue_vfx_cycle import _source_mesh_path, run_cycle
from tools.device_reality_lab import run_ue_vfx_cycle as cycle


class UeVfxCycleTest(unittest.TestCase):
    def test_diagnostic_device_environment_installs_birth_context_and_clears_stale_owner(self):
        inherited = {'SOLUM_VFX_LAYER_OWNER': 'old', 'SOLUM_VFX_IMPORTED_DEPTH_SUBUV': '1'}
        env = cycle._diagnostic_device_environment(inherited, Path('/probe/pipeline'),
                                                   Path('/probe/meshes'), ['one', 'two'], False)
        self.assertEqual(env['SOLUM_VFX_SOURCE_BIRTH_BODY'], '1')
        self.assertEqual(env['SOLUM_VFX_LAYER_OWNERS'], 'one,two')
        self.assertNotIn('SOLUM_VFX_LAYER_OWNER', env)
        self.assertNotIn('SOLUM_VFX_IMPORTED_DEPTH_SUBUV', env)
        self.assertEqual(inherited['SOLUM_VFX_LAYER_OWNER'], 'old')

    def test_single_diagnostic_owner_and_explicit_depth_preserve_distinct_contracts(self):
        env = cycle._diagnostic_device_environment({'SOLUM_VFX_LAYER_OWNERS': 'old,old2'},
            Path('/probe/pipeline'), Path('/probe/meshes'), ['one'], True)
        self.assertEqual(env['SOLUM_VFX_LAYER_OWNER'], 'one')
        self.assertNotIn('SOLUM_VFX_LAYER_OWNERS', env)
        self.assertEqual(env['SOLUM_VFX_IMPORTED_DEPTH_SUBUV'], '1')

    def test_package_path_resolves_only_beneath_source_content(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "Content"
            source = root / "Fx" / "Effect.uasset"
            mesh = root / "Meshes" / "Rock.uasset"
            mesh.parent.mkdir(parents=True)
            source.parent.mkdir(parents=True)
            source.write_bytes(b"effect")
            mesh.write_bytes(b"mesh")
            self.assertEqual(_source_mesh_path(source, "/Game/Meshes/Rock.Rock"), mesh)
            with self.assertRaisesRegex(ValueError, "MESH_IDENTITY_PATH_INVALID"):
                _source_mesh_path(source, "/Game/../Elsewhere.File")

    def test_zero_candidates_writes_blocker_without_publishing(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "Content" / "Fx.uasset"
            source.parent.mkdir()
            source.write_bytes(b"source")
            output = root / "result"
            output.mkdir()
            plan = {"source_renderer_count": 1, "diagnostic_candidate_count": 0,
                    "compile_ready_count": 0, "first_failed_gate": {
                        "owner": "effect.owner", "reason_code": "MOTION_UNKNOWN"},
                    "nodes": [{"owner": "effect.owner", "diagnostic_candidate": False,
                               "blockers": ["MOTION_UNKNOWN"]}]}
            (output / "effect_plan.json").write_text(json.dumps(plan))
            (output / "module_sources.json").write_text(json.dumps({
                "schema": "solum.niagara-module-sources/v1", "functions": []}))
            with mock.patch("tools.device_reality_lab.run_ue_vfx_cycle.import_vfx",
                            return_value={"cache_hit": True}):
                receipt = run_cycle(source, output)
            self.assertEqual(receipt["status"], "BLOCKED")
            self.assertFalse(receipt["complete_effect"])
            self.assertEqual(receipt["first_failed_gate"]["reason_code"], "MOTION_UNKNOWN")
            self.assertEqual(len(json.loads((output / "cycle.json").read_text())["omitted_active_renderers"]), 1)


if __name__ == "__main__":
    unittest.main()
