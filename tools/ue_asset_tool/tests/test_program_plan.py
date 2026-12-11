from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from ueassettool.program_plan import compile_programs, find_matc, programs_cache_fresh


class ProgramPlanTests(unittest.TestCase):
    def test_distortion_package_isolated_and_not_source_color_admission(self):
        kernel=dict(self.kernel,source_engine='5.1.1',outputs={'EmissiveColor':['vec3(1.0)',3],
            'Opacity':['0.5',1],'Normal':['vec3(0.0,0.0,1.0)',3],'Refraction':['1.05',1]},
            material_contract={'blend':'transparent','shading':'unlit','two_sided':False,
                'mask_threshold':.3333,'bTangentSpaceNormal':True,'RefractionDepthBias':0.,'bDisableDepthTest':False,
                'RefractionMode':'RM_IndexOfRefraction'})
        items=[{'material':'/Source/Energy.Energy','kernel':kernel}]
        depth={'source':'FULL_RES_CURRENT_STRUCTURE','ue_mobile_depth_clamp':True}
        with patch('ueassettool.program_plan.subprocess.run',side_effect=self._compile) as runner:
            normal=compile_programs(items,self.root/'distortion',matc=self.compiler)
            prepared=compile_programs(items,self.root/'distortion',matc=self.compiler,
                source_distortion=True,scene_depth_contract=depth)
            again=compile_programs(items,self.root/'distortion',previous=prepared,matc=self.compiler,
                source_distortion=True,scene_depth_contract=depth)
            color=compile_programs(items,self.root/'distortion',matc=self.compiler,
                source_distortion='color',scene_depth_contract=depth)
        self.assertEqual(normal['program_compiled_count'],0)
        self.assertEqual(prepared['program_compiled_count'],1)
        row=prepared['programs'][0]
        self.assertFalse(row['physical_executed'])
        self.assertFalse(prepared['ready_for_capture'])
        self.assertIn('EXPLICIT_NATIVE_ONE_ONE_RGBA_OVERRIDE',row['execution_obligations'])
        self.assertEqual(row['pass_role'],'SOURCE_DISTORTION_ACCUMULATION')
        self.assertTrue(again['programs'][0]['cache_hit'])
        self.assertEqual(runner.call_count,2)
        self.assertEqual(color['program_compiled_count'],1)
        self.assertEqual(color['programs'][0]['pass_role'],'SOURCE_TRANSLUCENT_COLOR_PAIRED')
        self.assertNotEqual(color['programs'][0]['id'],row['id'])
        normal['source_distortion_preparation']=prepared
        normal['source_distortion_color_preparation']=color
        self.assertTrue(programs_cache_fresh(normal,self.compiler,scene_depth_contract=depth))
        Path(row['binary_path']).write_bytes(b'tampered')
        self.assertFalse(programs_cache_fresh(normal,self.compiler,scene_depth_contract=depth))

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.compiler = self.root / "matc"
        self.compiler.write_bytes(b"verified toolchain fixture")
        self.compiler.chmod(0o755)
        self.kernel = {"status": "LOWERED_HOST_ONLY", "glsl_body": "vec3 n0=vec3(1.0);",
                       "required_inputs": ["particleColor"], "resources": [],
                       "outputs": {"EmissiveColor": ["n0", 3], "Opacity": ["1.0", 1]},
                       "material_contract": {"blend": "transparent", "shading": "unlit",
                                             "two_sided": True, "mask_threshold": 0.3333}}

    def _compile(self, command, **kwargs):
        Path(command[command.index("-o") + 1]).write_bytes(b"filamat fixture")
        return subprocess.CompletedProcess(command, 0, "", "")

    def test_decal_publication_is_explicit_and_cache_tracks_render_contract(self):
        kernel=dict(self.kernel,required_inputs=['sourceUv0','decalLifetimeOpacity'],
            glsl_body='float n0=decalLifetimeOpacity;',
            outputs={'BaseColor':['vec3(1.0)',3],'Opacity':['vec3(n0)',3]},
            material_contract={'domain':'MD_DeferredDecal','blend':'transparent'})
        items=[{'material':'/Source/Decal.Parent','kernel':kernel}]
        profile={'source_engine':'5.1.1','stage':'MOBILE_NON_STRATA',
            'depth_source':'FULL_RES_CURRENT_OPAQUE_COLOR_COPY'}
        # No renderer-stage guess by the generic compiler.
        blocked=compile_programs(items,self.root/'decal',matc=self.compiler)
        self.assertEqual(blocked['program_compiled_count'],0)
        with patch('ueassettool.program_plan.subprocess.run',side_effect=self._compile) as runner:
            first=compile_programs(items,self.root/'decal',matc=self.compiler,decal_render_contract=profile)
            self.assertEqual(first['program_compiled_count'],1)
            self.assertEqual(first['programs'][0]['decal_render_contract'],profile)
            self.assertFalse(first['runtime_bound'])
            self.assertTrue(programs_cache_fresh(first,self.compiler,decal_render_contract=profile))
            self.assertFalse(programs_cache_fresh(first,self.compiler))
            second=compile_programs(items,self.root/'decal',first,self.compiler,decal_render_contract=profile)
            self.assertTrue(second['programs'][0]['cache_hit'])
            self.assertEqual(runner.call_count,1)
            wrong=compile_programs(items,self.root/'decal',second,self.compiler,
                decal_render_contract=dict(profile,stage='DBUFFER'))
            self.assertEqual(wrong['program_compiled_count'],0)

    def test_compile_exact_adaptable_program_and_cache(self):
        items = [{"instance": "/Game/Fx/Fx.Fx", "kernel": self.kernel}]
        with patch("ueassettool.program_plan.subprocess.run", side_effect=self._compile) as runner:
            first = compile_programs(items, self.root / "build", matc=self.compiler)
            self.assertEqual(first["program_compiled_count"], 1)
            self.assertFalse(first["ready_for_capture"])
            self.assertTrue(programs_cache_fresh(first, self.compiler))
            self.assertIn("culling : none", Path(first["programs"][0]["source_path"]).read_text())
            second = compile_programs(items, self.root / "build", first, self.compiler)
            self.assertTrue(second["programs"][0]["cache_hit"])
            self.assertEqual(runner.call_count, 1)
            Path(first["programs"][0]["binary_path"]).write_bytes(b"tampered")
            self.assertFalse(programs_cache_fresh(first, self.compiler))
            third = compile_programs(items, self.root / "build", second, self.compiler)
            self.assertEqual(runner.call_count, 2)
            self.assertEqual(third["program_compiled_count"], 1)

    def test_source_material_variant_identity_and_cache_are_isolated(self):
        from ueassettool.material_kernel import SOURCE_INDEXED_MATERIAL_STREAM
        items=[{'material':'/Source/Material.Material','kernel':self.kernel}]
        with patch('ueassettool.program_plan.subprocess.run',side_effect=self._compile):
            legacy=compile_programs(items,self.root/'variants',matc=self.compiler)
            source=compile_programs(items,self.root/'variants',matc=self.compiler,
                                    material_stream_contract=SOURCE_INDEXED_MATERIAL_STREAM)
        self.assertEqual(source['program_compiled_count'],1,source['blocker_counts'])
        self.assertNotEqual(legacy['programs'][0]['id'],source['programs'][0]['id'])
        self.assertFalse(programs_cache_fresh(source,self.compiler))
        self.assertTrue(programs_cache_fresh(source,self.compiler,
                        material_stream_contract=SOURCE_INDEXED_MATERIAL_STREAM))
        self.assertFalse(programs_cache_fresh(legacy,self.compiler,
                         material_stream_contract=SOURCE_INDEXED_MATERIAL_STREAM))

    def test_all_source_material_banks_real_matc_if_available(self):
        from ueassettool.material_kernel import SOURCE_INDEXED_MATERIAL_STREAM
        compiler=find_matc()
        if compiler is None:self.skipTest('local matc unavailable')
        kernel=dict(self.kernel,required_inputs=['dynamic0','dynamic1','dynamic2','dynamic3','materialRandom','particleColor'],
                    glsl_body='vec3 n0 = (dynamic0 + dynamic1 + dynamic2 + dynamic3).rgb * materialRandom;')
        result=compile_programs([{'material':'/Source/AllBanks.AllBanks','kernel':kernel}],
                                self.root/'sourcebanks',matc=compiler,
                                material_stream_contract=SOURCE_INDEXED_MATERIAL_STREAM)
        self.assertEqual(result['program_compiled_count'],1,result['programs'])
        source=Path(result['programs'][0]['source_path']).read_text()
        for bank in range(4):self.assertIn(f'getCustom{bank+2}()',source)
        self.assertIn('getCustom6()',source)
        self.assertNotIn('name : dynamic0Bound',source)
        rejected=dict(kernel,required_inputs=kernel['required_inputs']+['meshColor'])
        blocked=compile_programs([{'material':'/Source/AllBanksColor.AllBanksColor','kernel':rejected}],
                                 self.root/'sourcebankscolor',matc=compiler,
                                 material_stream_contract=SOURCE_INDEXED_MATERIAL_STREAM)
        self.assertIn('FILAMENT_SOURCE_MATERIAL_VARYING_BUDGET_EXCEEDED',blocked['blocker_counts'])

    def test_independent_blockers_do_not_generate_partial_program(self):
        blocked = dict(self.kernel, material_contract=None,
                       required_inputs=["linearSceneDepthCm"],
                       outputs={"BaseColor": ["vec3(1.0)", 3]})
        with patch("ueassettool.program_plan.subprocess.run") as runner:
            result = compile_programs([{"material": "/Game/Fx/Lit.Lit", "kernel": blocked}],
                                      self.root / "build", matc=self.compiler)
        self.assertEqual(result["program_compiled_count"], 0)
        self.assertEqual(result["programs"][0]["reason_codes"], [
            "FILAMENT_MATERIAL_CONTRACT_UNVERIFIED",
            "FILAMENT_INPUT_BINDING_UNSUPPORTED:linearSceneDepthCm",
            "FILAMENT_LIT_BASE_COLOR_OUTPUT_UNSUPPORTED",
        ])
        runner.assert_not_called()

    def test_current_lit_base_color_real_matc_if_available(self):
        compiler = find_matc()
        if compiler is None:
            self.skipTest("local Filament matc unavailable")
        lit = dict(self.kernel,
                   outputs={"BaseColor": ["n0", 3], "Opacity": ["0.75", 1]},
                   material_contract=dict(self.kernel["material_contract"], shading="lit"))
        result = compile_programs([{"instance": "/Game/Fx/Lit.Lit", "kernel": lit}],
                                  self.root / "lit", matc=compiler)
        self.assertEqual(result["program_compiled_count"], 1, result["blocker_counts"])
        source = Path(result["programs"][0]["source_path"]).read_text()
        self.assertIn("shadingModel : lit", source)
        self.assertIn("material.baseColor = vec4(n0, 0.75)", source)

    def test_scene_depth_requires_explicit_current_full_resolution_contract(self):
        compiler = find_matc()
        if compiler is None:
            self.skipTest("local Filament matc unavailable")
        depth = dict(self.kernel,
                     glsl_body="float n0 = clamp((linearSceneDepthCm - "
                               "linearFragmentDepthCm) / 100.0, 0.0, 1.0); "
                               "float n1 = ueMobileDepthClamp ? n0 : 1.0;",
                     required_inputs=["particleColor", "linearSceneDepthCm",
                                      "linearFragmentDepthCm", "ueMobileDepthClamp"],
                     outputs={"EmissiveColor": ["vec3(1.0)", 3],
                              "Opacity": ["n1", 1]})
        items = [{"instance": "/Game/Fx/Depth.Depth", "kernel": depth}]
        blocked = compile_programs(items, self.root / "depth", matc=compiler)
        self.assertEqual(blocked["program_compiled_count"], 0)
        self.assertIn("FILAMENT_INPUT_BINDING_UNSUPPORTED:",
                      blocked["programs"][0]["reason_codes"][0])
        certified = compile_programs(items, self.root / "depth", matc=compiler,
                                    scene_depth_contract={
                                        "source": "FULL_RES_CURRENT_STRUCTURE",
                                        "ue_mobile_depth_clamp": True})
        self.assertEqual(certified["program_compiled_count"], 1,
                         certified["programs"][0].get("compiler_error_tail"))
        source = Path(certified["programs"][0]["source_path"]).read_text()
        self.assertIn("textureLod(sampler0_structure", source)
        self.assertIn("linearSceneDepthCm", source)
        self.assertFalse(certified["runtime_bound"])
        self.assertFalse(programs_cache_fresh(certified, compiler))
        self.assertTrue(programs_cache_fresh(certified, compiler,
            scene_depth_contract={"source": "FULL_RES_CURRENT_STRUCTURE",
                                  "ue_mobile_depth_clamp": True}))


if __name__ == "__main__":
    unittest.main()
