"""Host receipt/ownership checks; these do not compile the UE plugin."""
import copy
from pathlib import Path
import sys
import unittest
import ast
import hashlib
import json
import tempfile
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ue_stage2_material_variant_capture as subject


class MaterialVariantCaptureTests(unittest.TestCase):
    def test_shared_debug_directory_overwrite_preserves_each_compiler_source(self):
        import submit_ue_stage2_material_cook as submit
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);out=root/'out';out.mkdir();(out/'materials').mkdir()
            debug=root/'ShaderDebugInfo'/'M_Base'/'VF'/'PS';debug.mkdir(parents=True)
            scope=dict(out=out,Path=Path,json=json,hashlib=hashlib,
                unreal=SimpleNamespace(Paths=SimpleNamespace(project_saved_dir=lambda:str(root))))
            for name,output,source in [('A','A'*40,'source A'),('B','B'*40,'source B')]:
                material={'path':'/Game/'+name+'.'+name,'shaders':[{'output_hash':output}]}
                (out/'materials'/(name+'.json')).write_text(json.dumps(material))
                (debug/'OutputHash.txt').write_text(output)
                (debug/'Source.usf').write_text(source)
                exec(submit.SHADER_DEBUG_EDITOR,scope)
            result=json.loads((out/'selected_shader_debug_output_join.json').read_text())
            self.assertEqual(result['missing_output_hashes'],[])
            self.assertEqual({j['output_hash'] for j in result['joins']},{'A'*40,'B'*40})
            for join in result['joins']:
                retained=next(f for f in join['files'] if f['relative'].endswith('Source.usf'))
                self.assertEqual((out/retained['retained']).read_text(),'source '+join['output_hash'][0])
    def debug_fixture(self):
        material = self.receipt()
        material['path'] = '/Game/Material.Material'
        blobs = {'debug/source.usf': b'void main(){}', 'debug/hash.txt': b'a' * 40}
        files = [dict(relative='VULKAN_SM5/Material/VF/PS/0/' + name,
                      retained=path, bytes=len(blobs[path]),
                      sha256=hashlib.sha256(blobs[path]).hexdigest())
                 for name, path in [('Source.usf', 'debug/source.usf'), ('OutputHash.txt', 'debug/hash.txt')]]
        join = dict(schema='SOLUM_SELECTED_SHADER_DEBUG_OUTPUT_JOIN_V1', proof_credit=0,
                    missing_output_hashes=[], joins=[dict(output_hash='A' * 40, files=files,
                    matched_shader_identities=[dict(material=material['path'], shader=material['shaders'][0])])])
        return {material['path']: material}, join, blobs

    def test_debug_join_validates_bytes_and_all_native_shader_identities(self):
        materials, join, blobs = self.debug_fixture()
        result = subject.validate_debug_join(materials, join, blobs.__getitem__)
        self.assertEqual(result['shader_identities'], 1)
        self.assertEqual(result['proof_credit'], 0)
        self.assertEqual(result['runtime_shader_selection'], 'NOT_PROVEN')

    def test_debug_join_rejects_changed_source_bytes(self):
        materials, join, blobs = self.debug_fixture()
        blobs['debug/source.usf'] = b'altered'
        with self.assertRaisesRegex(ValueError, 'DEBUG_FILE_HASH_CHANGED'):
            subject.validate_debug_join(materials, join, blobs.__getitem__)

    def test_debug_budget_duplicate_uses_only_same_verified_output_hash(self):
        materials, join, blobs = self.debug_fixture()
        duplicate = copy.deepcopy(join['joins'][0])
        source = duplicate['files'][0]
        source.pop('retained')
        source.pop('sha256')
        source['status'] = 'BUDGET_REJECTED'
        join['joins'].append(duplicate)
        result = subject.validate_debug_join(materials, join, blobs.__getitem__)
        self.assertEqual(result['budget_rejected_files'], 1)
        self.assertEqual(result['source_output_hashes'], 1)
        self.assertEqual(result['shader_identities'], 1)

    def test_debug_budget_missing_only_source_stays_rejected(self):
        materials, join, blobs = self.debug_fixture()
        source = join['joins'][0]['files'][0]
        source.pop('retained'); source.pop('sha256')
        source['status'] = 'BUDGET_REJECTED'
        with self.assertRaisesRegex(ValueError, 'COMPILER_SOURCE_OR_HASH_MISSING'):
            subject.validate_debug_join(materials, join, blobs.__getitem__)

    def test_debug_budget_cannot_mask_retained_bytes(self):
        materials, join, blobs = self.debug_fixture()
        join['joins'][0]['files'][0]['status'] = 'BUDGET_REJECTED'
        with self.assertRaisesRegex(ValueError, 'BUDGET_REJECTION_INVALID'):
            subject.validate_debug_join(materials, join, blobs.__getitem__)

    def test_debug_budget_missing_hash_stays_rejected(self):
        materials, join, blobs = self.debug_fixture()
        hashfile = join['joins'][0]['files'][1]
        hashfile.pop('retained'); hashfile.pop('sha256')
        hashfile['status'] = 'BUDGET_REJECTED'
        with self.assertRaisesRegex(ValueError, 'COMPILER_SOURCE_OR_HASH_MISSING'):
            subject.validate_debug_join(materials, join, blobs.__getitem__)

    def test_debug_budget_cannot_borrow_source_from_another_output_hash(self):
        materials, join, blobs = self.debug_fixture()
        other = copy.deepcopy(next(iter(materials.values())))
        other['path'] = '/Game/Other.Other'
        other['shaders'][0]['output_hash'] = 'b' * 40
        materials[other['path']] = other
        blobs['debug/other_hash.txt'] = b'b' * 40
        join['joins'].append(dict(output_hash='B' * 40,
            matched_shader_identities=[dict(material=other['path'], shader=other['shaders'][0])],
            files=[dict(relative='other/Source.usf', bytes=10, status='BUDGET_REJECTED'),
                dict(relative='other/OutputHash.txt', retained='debug/other_hash.txt', bytes=40,
                     sha256=hashlib.sha256(blobs['debug/other_hash.txt']).hexdigest())]))
        with self.assertRaisesRegex(ValueError, 'COMPILER_SOURCE_OR_HASH_MISSING'):
            subject.validate_debug_join(materials, join, blobs.__getitem__)

    def test_debug_unknown_retention_status_rejected(self):
        materials, join, blobs = self.debug_fixture()
        join['joins'][0]['files'][0]['status'] = 'SOMETHING_UNKNOWN'
        with self.assertRaisesRegex(ValueError, 'RETENTION_STATE_INVALID'):
            subject.validate_debug_join(materials, join, blobs.__getitem__)

    def test_debug_join_rejects_foreign_shader_or_missing_native_identity(self):
        # Do not mutate both the native receipt and candidate via shared fixture references.
        materials, original, blobs = self.debug_fixture()
        foreign = copy.deepcopy(original)
        foreign['joins'][0]['matched_shader_identities'][0]['shader']['permutation_id'] = 9
        with self.assertRaisesRegex(ValueError, 'DEBUG_SHADER_IDENTITY_CHANGED'):
            subject.validate_debug_join(materials, foreign, blobs.__getitem__)
        original['joins'] = []
        with self.assertRaisesRegex(ValueError, 'DEBUG_NATIVE_SHADER_COVERAGE_MISSING'):
            subject.validate_debug_join(materials, original, blobs.__getitem__)

    def receipt(self):
        return dict(schema="SOLUM_MATERIAL_VARIANT_CAPTURE_V1",
                    owner="ACQUISITION_OWNED_NATIVE_VARIANT", proof_credit=0,
                    cache_finished=True, map_present=True, map_finalized=True,
                    map_successful=True, shader_count=1,
                    shaders=[dict(vertex_factory="FNiagaraMeshVertexFactory", shader_type="PS",
                                  permutation_id=0, shader_platform=20, output_hash="a" * 40,
                                  shader_pipeline_hash="0" * 16, material_shader_map_hash="b" * 40,
                                  source_status="VF_TYPE_CANDIDATE_NOT_EXACT_PERMUTATION")])

    def test_nonempty_capture_is_not_source_proof(self):
        result = subject.validate_receipt(self.receipt())
        self.assertEqual(result["proof_credit"], 0)
        self.assertEqual(result["exact_permutation_source"], "NOT_CERTIFIED")

    def test_loaded_cook_flag_is_insufficient(self):
        with self.assertRaisesRegex(ValueError, "SCHEMA_REQUIRED"):
            subject.validate_receipt(dict(cooked_platform_data_loaded=True))

    def test_each_map_readiness_boundary_required(self):
        for key in ("cache_finished", "map_present", "map_finalized", "map_successful"):
            with self.subTest(key=key):
                row = self.receipt()
                row[key] = False
                with self.assertRaisesRegex(ValueError, "MAP_NOT_READY"):
                    subject.validate_receipt(row)

    def test_empty_map_cannot_pass(self):
        row = self.receipt()
        row.update(shader_count=0, shaders=[])
        with self.assertRaisesRegex(ValueError, "INVENTORY_INVALID"):
            subject.validate_receipt(row)

    def test_duplicate_shader_identity_rejected(self):
        row = self.receipt()
        row["shaders"].append(copy.deepcopy(row["shaders"][0]))
        row["shader_count"] = 2
        with self.assertRaisesRegex(ValueError, "DUPLICATE_SHADER"):
            subject.validate_receipt(row)

    def test_source_candidate_cannot_claim_exact_permutation(self):
        row = self.receipt()
        row["shaders"][0]["source_status"] = "EXACT_PERMUTATION_SOURCE"
        with self.assertRaisesRegex(ValueError, "OVERCLAIM"):
            subject.validate_receipt(row)

    def test_pipeline_is_part_of_shader_identity(self):
        row = self.receipt()
        second = copy.deepcopy(row["shaders"][0])
        second["shader_pipeline_hash"] = "1" * 16
        row["shaders"].append(second)
        row["shader_count"] = 2
        self.assertEqual(subject.validate_receipt(row)["shader_count"], 2)

    def test_missing_native_identity_rejected(self):
        for field in ("output_hash", "shader_pipeline_hash", "material_shader_map_hash"):
            row = self.receipt()
            del row["shaders"][0][field]
            with self.subTest(field=field), self.assertRaises(ValueError):
                subject.validate_receipt(row)

    def test_native_lifetime_order(self):
        cpp = subject.CPP
        steps = ("BeginCacheShaders(", "Resource->FinishCacheShaders()",
                 "FinishAllCompilation()", "Resource->GetGameThreadShaderMap()",
                 "Shaders.Empty()", "FMaterial::DeferredDeleteArray(Retired)",
                 "FlushRenderingCommands()")
        positions = [cpp.index(step) for step in steps]
        self.assertEqual(positions, sorted(positions))
        self.assertNotIn("delete Resource", cpp)
        self.assertNotIn("ClearCachedCookedPlatformData", cpp)
        self.assertNotIn("GetMaterialResource(", cpp)
        self.assertIn("TStrongObjectPtr<UMaterial>", cpp)
        self.assertIn("bHasStaticPermutationResource", cpp)
        self.assertIn("Settings.bExtractShaderSource = true", cpp)

    def test_mesh_sections_not_source_polygon_group_guess(self):
        self.assertIn("Mesh->GetRenderData()", subject.CPP)
        self.assertIn("Data->LODResources[Index].Sections", subject.CPP)
        self.assertIn("Section.MaterialIndex", subject.CPP)
        self.assertIn("Slots.IsValidIndex(Section.MaterialIndex)", subject.CPP)
        self.assertIn("NOT target-device cooked/RHI parity", subject.CPP)


class PreparedBundleTests(unittest.TestCase):
    def test_one_inherited_material_and_source_mesh_no_full_reexport(self):
        import submit_ue_stage2_material_cook as builder
        material='/Game/Barbar/Materials/Fire/MI_Energy_Fire.MI_Energy_Fire'
        mesh='/Game/Barbar/Meshes/SM_firewall_slash.SM_firewall_slash'
        source,receipt=builder.shader_debug_bundle(material_path=material,mesh_path=mesh)
        self.assertEqual(receipt['counts'],{'materials':1,'meshes':1,'vector_fields':0})
        self.assertEqual(receipt['scope']['active_materials'],1)
        self.assertEqual(receipt['scope']['mesh_section_snapshots'],1)
        self.assertEqual(receipt['scope']['systems_reexported'],0)
        self.assertEqual(receipt['scope']['graphs_reexported'],0)
        self.assertEqual(receipt['inherited_source_slots'][0]['material'],material)
        self.assertIn("if index['counts']['targets'] != 1:",source)
        compile(source,'exact_inherited_material_bundle','exec')
        with self.assertRaisesRegex(ValueError,'MESH_REQUIRED'):
            builder.shader_debug_bundle(material_path=material)
        with self.assertRaisesRegex(ValueError,'SLOT_MATERIAL_MISMATCH'):
            builder.shader_debug_bundle(material_path='/Game/Barbar/Materials/Fire/MI_Energy_Aura.MI_Energy_Aura',mesh_path=mesh)

    def test_batch_collects_all_warrior_missing_shader_domains_once(self):
        import submit_ue_stage2_material_cook as builder
        source, receipt = builder.shader_debug_bundle(effect_prefix='/Game/Barbar/')
        self.assertEqual(receipt['scope']['selected_effects'], 28)
        self.assertEqual(receipt['scope']['active_materials'], 29)
        self.assertEqual(receipt['scope']['mesh_section_snapshots'], 0)
        self.assertEqual(receipt['scope']['graphs_reexported'], 0)
        self.assertEqual(receipt['debug_capture_byte_limit'], 256*1024*1024)
        self.assertEqual(len(receipt['effect_paths']), len(set(receipt['effect_paths'])))
        self.assertIn('retained + size > 256 * 1024 * 1024', source)
        compile(source, 'all_warrior_material_shader_bundle', 'exec')

    def test_batch_never_merges_ue50_or_ambiguous_scope(self):
        import submit_ue_stage2_material_cook as builder
        with self.assertRaisesRegex(ValueError, 'EXACTLY_ONE_SELECTOR'):
            builder.shader_debug_bundle('/Game/Anything.Anything', effect_prefix='/Game/Barbar/')
        with self.assertRaisesRegex(ValueError, 'PREFIX_INVALID'):
            builder.shader_debug_bundle(effect_prefix='/')
        with self.assertRaisesRegex(ValueError, 'VERSION_BOUNDARY'):
            builder.shader_debug_bundle(effect_prefix='/Game/')

    def test_scoped_shader_debug_bundle_uses_four_materials_no_mesh_export(self):
        import submit_ue_stage2_material_cook as builder
        self.assertTrue(hasattr(builder, 'shader_debug_bundle'), 'scoped shader debug bundle absent')
        effect = '/Game/Barbar/Particles/Ultimate_ChainShield/PS_BarBar_Ultimate_Chain_Shield.PS_BarBar_Ultimate_Chain_Shield'
        source, receipt = builder.shader_debug_bundle(effect)
        self.assertEqual(receipt['scope']['active_materials'], 4)
        self.assertEqual(receipt['scope']['mesh_section_snapshots'], 0)
        self.assertEqual(receipt['scope']['systems_reexported'], 0)
        compile(source, 'shader_debug_bundle', 'exec')
        with self.assertRaisesRegex(ValueError, 'EFFECT_NOT_IN_SAVED_SCOPE'):
            builder.shader_debug_bundle('/Game/Unknown.Unknown')

    def test_submission_titles_fit_provider_limit(self):
        import submit_ue_stage2_material_cook as builder
        for title in (builder.TITLE, builder.VARIANT_TITLE):
            self.assertTrue(title.strip())
            self.assertLessEqual(len(title), 50)

    @classmethod
    def setUpClass(cls):
        import submit_ue_stage2_material_cook as builder
        cls.source, cls.receipt = builder.bundle(variant=True)
        cls.plugin = ast.literal_eval(cls.source.split('\n', 1)[0].split(' = ', 1)[1])

    def test_one_bounded_acquisition_not_old_cook_retry(self):
        cpp = next(body for path, body in self.plugin.items() if path.endswith('Library.cpp'))
        self.assertIn('CaptureStage2MaterialVariant', cpp)
        self.assertIn('CaptureStage2MeshSections', cpp)
        self.assertNotIn('ObserveStage2MaterialCook', cpp)
        self.assertEqual(self.receipt['scope']['active_materials'], 126)
        self.assertEqual(self.receipt['scope']['mesh_section_snapshots'], 45)
        self.assertEqual(self.receipt['scope']['systems_reexported'], 0)
        self.assertEqual(self.receipt['proof_credit'], 0)
        compile(self.source, 'prepared_material_variant_bundle', 'exec')

    def test_native_link_dependencies_present(self):
        build = next(body for path, body in self.plugin.items() if path.endswith('.Build.cs'))
        for module in ('TargetPlatform', 'RenderCore', 'RHI'):
            self.assertIn('"' + module + '"', build)

    def test_source_capture_is_global_bounded_deduplicated(self):
        self.assertEqual(self.receipt['source_capture_byte_limit'], 64 * 1024 * 1024)
        self.assertIn("shader.pop('source_candidate', None)", subject.EDITOR)
        self.assertIn("GLOBAL_SOURCE_CAPTURE_BUDGET_EXCEEDED", subject.EDITOR)
        self.assertIn("hashlib.sha256(payload)", subject.EDITOR)


if __name__ == "__main__":
    unittest.main()
