import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from ueassettool.vfx_pipeline import import_vfx
from ueassettool.errors import UEAssetError


class VfxPipelineTests(unittest.TestCase):
    def test_cli_source_material_handoff_is_explicit_and_not_publication(self):
        import contextlib,io
        from ueassettool.cli import main
        from ueassettool.material_kernel import SOURCE_INDEXED_MATERIAL_STREAM
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);source=root/'source.json';output=root/'build';bindings=root/'bindings.json'
            source.write_text(json.dumps({'schema':'ueassettool.niagara/v1'}))
            bindings.write_text(json.dumps({'current_material_dataset_bundle':{'rows':[
                {'source_renderer_material':{'source_renderer':'/Game/Fx.Fx:Emitter.Renderer',
                 'stream_contract':SOURCE_INDEXED_MATERIAL_STREAM}}]}}))
            args=['import-vfx',str(source),'--output-dir',str(output),
                  '--source-material-bindings',str(bindings),'--source-material-stream','indexed39']
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(args),3)
            result=json.loads((output/'status.json').read_text())
            self.assertEqual(result['material_stream_contract'],SOURCE_INDEXED_MATERIAL_STREAM)
            self.assertFalse(result['bundle_published'])
            self.assertFalse(result['physical_executed'])
    def test_source_material_handoff_is_explicit_and_fingerprinted(self):
        from ueassettool.material_kernel import SOURCE_INDEXED_MATERIAL_STREAM
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);source=root/'source.json';output=root/'build'
            source.write_text(json.dumps({'schema':'ueassettool.niagara/v1'}))
            bundle={'rows':[{'source_renderer_material':{
                'source_renderer':'/Game/Fx.Fx:Emitter.Renderer',
                'stream_contract':SOURCE_INDEXED_MATERIAL_STREAM,'compiled_mask':0}}]}
            with self.assertRaisesRegex(UEAssetError,'STREAM_CONTRACT_REQUIRED'):
                import_vfx(source,root,output,source_material_bundle=bundle)
            mixed={'rows':bundle['rows']+[{'source_renderer_material':{'stream_contract':'sprite'}}]}
            with self.assertRaisesRegex(UEAssetError,'STREAM_BUNDLE_MISMATCH'):
                import_vfx(source,root,output,source_material_bundle=mixed,
                           material_stream_contract=SOURCE_INDEXED_MATERIAL_STREAM)
            first=import_vfx(source,root,output,source_material_bundle=bundle,
                             material_stream_contract=SOURCE_INDEXED_MATERIAL_STREAM)
            self.assertFalse(first['bundle_published'])
            self.assertEqual(first['material_stream_contract'],SOURCE_INDEXED_MATERIAL_STREAM)
            second=import_vfx(source,root,output,source_material_bundle=bundle,
                              material_stream_contract=SOURCE_INDEXED_MATERIAL_STREAM)
            self.assertTrue(second['cache_hit'])
            bundle['rows'][0]['source_renderer_material']['compiled_mask']=1
            changed=import_vfx(source,root,output,source_material_bundle=bundle,
                               material_stream_contract=SOURCE_INDEXED_MATERIAL_STREAM)
            self.assertFalse(changed['cache_hit'])
    def test_resume_invalidates_source_and_corrupt_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); source = root / "effect.json"; output = root / "build"
            contract = {"schema": "ueassettool.niagara/v1", "status": "VERIFIED",
                        "roots": [{"object": "/Game/Test.Test"}]}
            source.write_text(json.dumps(contract))
            first = import_vfx(source, root, output)
            self.assertFalse(first["cache_hit"])
            self.assertEqual(first["runtime_binding_count"], 0)
            self.assertEqual(json.loads((output / "runtime_bindings.json").read_text())
                             ["ready_for_capture"], False)
            second = import_vfx(source, root, output)
            self.assertTrue(second["cache_hit"])
            self.assertFalse(second["bundle_published"])
            self.assertFalse(second["ready_for_capture"])
            (output / "kernels.json").write_text("corrupt")
            self.assertFalse(import_vfx(source, root, output)["cache_hit"])
            (output / "motion_bindings.json").write_text("corrupt")
            self.assertFalse(import_vfx(source, root, output)["cache_hit"])
            (output / "runtime_bindings.json").write_text("corrupt")
            self.assertFalse(import_vfx(source, root, output)["cache_hit"])
            contract["revision"] = 2; source.write_text(json.dumps(contract))
            changed = import_vfx(source, root, output)
            self.assertFalse(changed["cache_hit"])
            self.assertNotEqual(first["input_fingerprint"], changed["input_fingerprint"])

    def test_explicit_depth_handoff_changes_cache_identity_without_publishing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); source = root / "effect.json"; output = root / "build"
            source.write_text(json.dumps({"schema": "ueassettool.niagara/v1"}))
            first = import_vfx(source, root, output)
            contract = {"source": "FULL_RES_CURRENT_OPAQUE_COLOR_COPY",
                        "ue_mobile_depth_clamp": True}
            second = import_vfx(source, root, output, scene_depth_contract=contract)
            self.assertFalse(second["cache_hit"])
            self.assertNotEqual(first["input_fingerprint"], second["input_fingerprint"])
            self.assertEqual(second["scene_depth_contract"], contract)
            self.assertFalse(second["bundle_published"])
            self.assertFalse(second["ready_for_capture"])
            self.assertTrue(import_vfx(source, root, output,
                                       scene_depth_contract=contract)["cache_hit"])

    def test_foreign_output_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); source = root / "effect.json"; source.write_text('{}')
            output = root / "user"; output.mkdir(); original = output / "user.txt"; original.write_text("keep")
            with self.assertRaisesRegex(UEAssetError,"NOT_PIPELINE_OWNED"):
                import_vfx(source, root, output)
            self.assertEqual(original.read_text(),"keep")

    def test_owned_output_cannot_mix_two_source_roots(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "first.json"
            source.write_text(json.dumps({"schema": "ueassettool.niagara/v1"}))
            other = root / "second.json"
            other.write_text(json.dumps({"schema": "ueassettool.niagara/v1"}))
            output = root / "build"
            first = import_vfx(source, root, output)
            with self.assertRaisesRegex(UEAssetError, "OUTPUT_BOUND_TO_ANOTHER_SOURCE"):
                import_vfx(other, root, output)
            self.assertEqual(json.loads((output / "status.json").read_text())["input_state"],
                             first["input_state"])

    def test_raw_package_decodes_once_then_caches_and_invalidates(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); source = root / "effect.uasset"; source.write_bytes(b"test")
            document = {"schema": "solum.niagara-translation-summary/v2", "status": "RAW_VERIFIED",
                        "source": {"path": str(source), "package": "/Game/effect"},
                        "systems": [], "renderers": [], "scripts": [], "game_dependencies": [],
                        "coverage": {"renderer_count": 0, "active_emitter_handle_status": "UNKNOWN"}}
            with patch("ueassettool.vfx_pipeline._decode_raw_niagara", return_value=document) as decode:
                first = import_vfx(source, root, root / "build")
                self.assertTrue(first["raw_package_discovery_implemented"])
                self.assertFalse(first["bundle_published"])
                second = import_vfx(source, root, root / "build")
                self.assertTrue(second["cache_hit"])
                self.assertEqual(decode.call_count, 1)
                source.write_bytes(b"revised")
                changed = import_vfx(source, root, root / "build")
                self.assertFalse(changed["cache_hit"])
                self.assertEqual(decode.call_count, 2)

    def test_raw_decoder_failure_never_publishes_partial_bundle(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); source = root / "effect.uasset"; source.write_bytes(b"test")
            with patch("ueassettool.vfx_pipeline._decode_raw_niagara",
                       side_effect=UEAssetError("NIAGARA_SOURCE_INVALID")):
                with self.assertRaisesRegex(UEAssetError, "NIAGARA_SOURCE_INVALID"):
                    import_vfx(source, root, root / "build")
            self.assertFalse((root / "build/status.json").exists())

    def test_direct_base_material_is_counted_in_lowering_gate(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "effect.json"
            source.write_text(json.dumps({
                "schema": "solum.niagara-translation-summary/v2",
                "game_dependencies": [{"object": "/Game/Vfx/M.M"}],
            }))
            material = root / "material.json"
            material.write_text(json.dumps({
                "schema": "ueassettool.material-contract/v1", "status": "VERIFIED",
                "roots": [{"object": "/Game/Vfx/M.M"}],
                "graph": {"nodes": [{"object": "constant", "class": "MaterialExpressionConstant",
                                     "parse_status": "decoded_properties", "attributes": {"R": 1.0},
                                     "inputs": []}],
                          "material_outputs": [{"slot": "Opacity", "connected": True,
                                                "expression": {"object": "constant"}}]},
            }))
            result = import_vfx(source, root, root / "build")
            self.assertEqual(result["material_plans"], 1)
            kernels = json.loads((root / "build" / "kernels.json").read_text())["kernels"]
            self.assertEqual(len(kernels), 1)
            self.assertEqual(kernels[0]["source_kind"], "DIRECT_MATERIAL")
            self.assertEqual(kernels[0]["material"], str(material))
