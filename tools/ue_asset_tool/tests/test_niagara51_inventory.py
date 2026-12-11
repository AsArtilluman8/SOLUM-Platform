import io
import json
import tempfile
import unittest
from pathlib import Path

from ueassettool.niagara51_inventory import (CONTENT_PREFIX, build_coverage,
                                              build_cpp_owner_inventory,
                                              discover_builtin_dependencies,
                                              read_official_content_manifest,
                                              read_selected_dependency_metadata)
from ueassettool.niagara51_inventory import (resolve_ue51_ribbon_contract,
                                              extract_ribbon_source_inputs)


class Niagara51InventoryTests(unittest.TestCase):
    def test_stream_manifest_and_do_not_certify_body(self):
        xml = (b'<DependencyManifest><Files><File Name="Other/File.uasset" Hash="' + b'a' * 40
               + b'"/><File Name="' + CONTENT_PREFIX.encode()
               + b'Modules/Spawn/InitializeParticle.uasset" Hash="' + b'b' * 40
               + b'"/></Files></DependencyManifest>')
        content = read_official_content_manifest(io.BytesIO(xml))
        self.assertEqual(len(content), 1)
        with tempfile.TemporaryDirectory() as directory:
            motion = Path(directory) / "motion.json"
            renderer = Path(directory) / "renderers.json"
            source = Path(directory) / "source.json"
            motion.write_text(json.dumps({"schema": "solum.niagara-motion-bindings/v2", "stage_count": 1,
                "stages": [{"script": "Effect.Emitter.ParticleUpdateScript", "usage": "ParticleUpdateScript", "state": "BINDING_IR_ONLY",
                    "executable": False, "function_calls": [
                        {"function_script": "/Niagara/Modules/Spawn/InitializeParticle.InitializeParticle",
                         "input_pins": [{"name": "Lifetime", "serialized_default": "1"}]},
                        {"function_script": "/Game/Custom.Custom"},
                        {"function_script": "/Niagara/Modules/Absent.Absent"}],
                    "typed_assignments": [{"target_name": "Particles.Position"}]}]}))
            renderer.write_text(json.dumps({"schema": "solum.vfx-active-renderer-plan/v1",
                                            "renderers": [{"owner": "Effect.Emitter.Ribbon", "kind": "RIBBON",
                                                           "material": "/Niagara/DefaultAssets/DefaultRibbonMaterial.DefaultRibbonMaterial"}]}))
            source.write_text(json.dumps({"schema": "solum.niagara-translation-summary/v2",
                "source": {"engine": "5.1.1-test"},
                "coverage": {"active_emitter_handle_status": "VERIFIED"},
                "systems": [{"emitters": [{"enabled": True, "emitter": {"object": "Effect.Emitter"}}]}],
                "emitters": [{"object": "Effect.Emitter", "sim_target": "ENiagaraSimTarget::CPUSim",
                              "interpolated_spawning": True}]}))
            result = build_coverage(content, motion, renderer, source)
        self.assertEqual(result["counts"]["coverage_rows"], 5)
        self.assertEqual(result["counts"]["active_stages"], 1)
        self.assertEqual(result["counts"]["primary_authored_assignments"], 1)
        self.assertEqual(result["counts"]["primary_authored_unspecified_versions"], 3)
        self.assertEqual(result["counts"]["unspecified_module_versions"], 3)
        self.assertEqual(result["stage_records"][0]["function_call_count"], 3)
        self.assertFalse(result["automatic_parity_ready"])
        self.assertEqual(len(result["cpp_source_owners"]), 4)
        rows = result["rows"]
        self.assertEqual(rows[0]["source_identity"]["availability"], "HASH_LISTED_BODY_NOT_ACQUIRED")
        self.assertEqual(rows[0]["classification"], "SOURCE_UNAVAILABLE")
        self.assertEqual(rows[0]["input_pins"][0]["serialized_default"], "1")
        self.assertEqual(rows[1]["classification"], "EXTERNAL_CUSTOM")
        self.assertEqual(rows[2]["source_identity"]["availability"], "NOT_LISTED_IN_UE_5_1_1")
        self.assertEqual(rows[3]["kind"], "TYPED_ASSIGNMENT")
        self.assertEqual(rows[4]["kind"], "RENDERER")

    def test_disabled_emitter_and_cpu_gpu_alternate_are_not_counted_active(self):
        manifest = {CONTENT_PREFIX + "Modules/State.uasset": "a" * 40}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            motion, renderers, source = [root / (name + ".json")
                                         for name in ("motion", "renderers", "source")]
            def stage(owner, usage):
                return {"script": owner + "." + usage, "usage": usage,
                        "function_calls": [{"function_script": "/Niagara/Modules/State.State"}],
                        "typed_assignments": [], "executable": False}
            motion.write_text(json.dumps({"schema": "solum.niagara-motion-bindings/v2", "stage_count": 3,
                "stages": [stage("Fx.Cpu", "ParticleUpdateScript"),
                           stage("Fx.Cpu", "ParticleGPUComputeScript"),
                           stage("Fx.Disabled", "ParticleUpdateScript")]}))
            renderers.write_text(json.dumps({"schema": "solum.vfx-active-renderer-plan/v1",
                                              "renderers": [{"owner": "Fx.Cpu.Renderer"}]}))
            source.write_text(json.dumps({"schema": "solum.niagara-translation-summary/v2",
                "source": {"engine": "5.1.1-test"},
                "coverage": {"active_emitter_handle_status": "VERIFIED"},
                "systems": [{"emitters": [
                    {"enabled": True, "emitter": {"object": "Fx.Cpu"}},
                    {"enabled": False, "emitter": {"object": "Fx.Disabled"}}]}],
                "emitters": [{"object": "Fx.Cpu", "sim_target": "ENiagaraSimTarget::CPUSim"},
                             {"object": "Fx.Disabled", "sim_target": "ENiagaraSimTarget::CPUSim"}]}))
            result = build_coverage(manifest, motion, renderers, source)
            source_doc = json.loads(source.read_text())
            source_doc["source"]["engine"] = "5.0.0-test"
            source.write_text(json.dumps(source_doc))
            with self.assertRaisesRegex(ValueError, "DONOR_NOT_UE_5_1_1"):
                build_coverage(manifest, motion, renderers, source)
        self.assertEqual(result["counts"]["active_stages"], 1)
        self.assertEqual(result["counts"]["inactive_stages"], 2)
        self.assertEqual(result["counts"]["active_module_calls"], 1)
        self.assertEqual(result["stage_records"][1]["execution_route"],
                         "INACTIVE_ALTERNATE_GPU_SCRIPT_FOR_CPU_EMITTER")

    def test_duplicate_and_count_mismatch_fail_closed(self):
        xml = (b'<DependencyManifest><File Name="' + CONTENT_PREFIX.encode() + b'A.uasset" Hash="'
               + b'a' * 40 + b'"/><File Name="' + CONTENT_PREFIX.encode() + b'A.uasset" Hash="'
               + b'a' * 40 + b'"/></DependencyManifest>')
        with self.assertRaisesRegex(ValueError, "DUPLICATE"):
            read_official_content_manifest(io.BytesIO(xml))

    def test_selected_pack_coordinates_not_execution(self):
        path = CONTENT_PREFIX + "Modules/Spawn/InitializeParticle.uasset"
        xml = (f'<DependencyManifest BaseUrl="http://example.invalid/dependencies"><Files>'
               f'<File Name="{path}" Hash="{"a" * 40}"/></Files><Blobs>'
               f'<Blob Hash="{"a" * 40}" Size="1234" PackHash="{"b" * 40}" PackOffset="1024"/>'
               f'</Blobs><Packs><Pack Hash="{"b" * 40}" Size="9000" '
               f'CompressedSize="5000" RemotePath="Packs"/></Packs></DependencyManifest>')
        result = read_selected_dependency_metadata(io.BytesIO(xml.encode()), [path])
        self.assertEqual(result["selected"][0]["blob"]["pack_offset"], 1024)
        self.assertEqual(result["selected"][0]["pack"]["compressed_size"], 5000)
        self.assertFalse(result["download_performed"])

    def test_generic_dependency_discovery_uses_mount_and_manifest_not_asset_name(self):
        module = CONTENT_PREFIX + "Functions/Math/Add.uasset"
        enum = CONTENT_PREFIX + "Enums/Ribbons/Mode.uasset"
        doc = {"dependencies": [
            {"object": "/Niagara/Functions/Math/Add.Add"},
            {"object": "/Niagara/Enums/Ribbons/Mode.Mode"},
            {"object": "/Niagara/Functions/Math/Add.OtherSubobject"},
            {"object": "/Script/Niagara.NiagaraFloat"},
            {"object": "/Niagara/Functions/Missing.Missing"}]}
        result = discover_builtin_dependencies(doc, {module: "a" * 40,
                                                      enum: "b" * 40}, module)
        self.assertEqual(result["needed"], [enum])
        self.assertEqual(result["unresolved"][0]["reason_code"],
                         "NOT_LISTED_IN_UE_5_1_1")

    def test_cpp_runtime_owners_are_inventory_not_semantic_receipts(self):
        prefix = "Engine/Plugins/FX/Niagara/Source/Niagara/Private/"
        result = build_cpp_owner_inventory([
            {"path": prefix + "NiagaraRendererRibbons.cpp", "sha": "a" * 40, "size": 100},
            {"path": prefix + "NiagaraDataInterfaceColorCurve.cpp", "sha": "b" * 40, "size": 100},
            {"path": prefix + "NiagaraEmitterInstance.cpp", "sha": "c" * 40, "size": 100}])
        self.assertEqual(result["family_counts"], {"RENDERER": 1, "DATA_INTERFACE": 1,
                                                     "EMITTER": 1})
        self.assertTrue(all(row["semantic_audit"] == "PENDING" for row in result["rows"]))

    def test_version_locked_ribbon_tube_defaults_and_no_runtime_promotion(self):
        source = {"source": {"engine": "5.1.1-23901901 ++UE5+Release-5.1"}}
        renderer = {"class": "NiagaraRibbonRendererProperties", "truth_status": "VERIFIED",
                    "object": "Effect.Trail", "material": {"object": "/Niagara/DefaultAssets/M.M"},
                    "ribbon_serialized_bindings": {"Shape": "ENiagaraRibbonShapeMode::Tube"}}
        row = resolve_ue51_ribbon_contract(source, renderer)
        self.assertEqual(row["tube_subdivisions"], 3)
        self.assertEqual(row["tube_subdivisions_origin"], "UE51_CPP_DEFAULT")
        self.assertEqual(row["shape_origin"], "SERIALIZED")
        self.assertEqual(row["link_order_attribute_presence"], "UNVERIFIED_COMPILED_DATA")
        self.assertTrue(row["status"].startswith("BLOCKED_"))
        with self.assertRaisesRegex(ValueError, "SOURCE_NOT_UE_5_1_1"):
            resolve_ue51_ribbon_contract({"source": {"engine": "5.0.0"}}, renderer)

    def test_generic_ribbon_rapid_inputs_preserve_unknown_enum(self):
        emitter = "Fx.Trail"
        init = "/Niagara/Modules/Spawn/Initialization/V2/InitializeParticle.InitializeParticle"
        motion = {"stages": [
            {"script": emitter + ".EmitterUpdateScript", "usage": "ENiagaraScriptUsage::EmitterUpdateScript",
             "function_calls": [
                {"function_script": "/Niagara/Modules/Emitter/SpawnRate.SpawnRate"}],
             "rapid_iteration_parameters": [{"name": "Constants.Trail.SpawnRate.SpawnRate", "value": 50}]},
            {"script": emitter + ".SpawnScript", "usage": "ENiagaraScriptUsage::ParticleSpawnScriptInterpolated",
             "function_calls": [
                {"function_script": init, "input_pins": [
                    {"name": "Ribbon Width Mode", "literal": "NewEnumerator1"}]}],
             "rapid_iteration_parameters": [
                 {"name": "Constants.Trail.InitializeParticle.Lifetime", "value": 0.4},
                 {"name": "Constants.Trail.InitializeParticle.Ribbon Width", "value": 25}]}]}
        row = extract_ribbon_source_inputs(motion, emitter)
        self.assertEqual(row["ribbon_width_cm_serialized"], 25)
        self.assertEqual(row["ribbon_width_mode_serialized"], "NewEnumerator1")
        self.assertIn("NOT_CERTIFIED", row["status"])
        motion["stages"][1]["rapid_iteration_parameters"].append(
            {"name": "Other.InitializeParticle.Ribbon Width", "value": 99})
        with self.assertRaisesRegex(ValueError, "NOT_UNIQUE"):
            extract_ribbon_source_inputs(motion, emitter)


if __name__ == "__main__":
    unittest.main()
