import sys
from pathlib import Path
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from ue_stage2_nested_compiled_preflight import (BODY_PATTERN, classify_dependency,
                                                 dependencies, generated_function_bodies,
                                                 matching_generated_symbols,
                                                 static_entry_callgraph)


class NestedCompiledPreflightTests(unittest.TestCase):
    def test_nested_generated_name_has_parent_prefix(self):
        symbol = "SystemState001_SystemChangeState002_Func_"
        self.assertEqual(matching_generated_symbols({symbol}, "SystemChangeState002"), {symbol})
        self.assertFalse(matching_generated_symbols({symbol}, "SystemChangeState"))
        late = "SystemChangeState002_NE_omni_burst_Func_"
        self.assertEqual(matching_generated_symbols({late}, "SystemChangeState002"), {late})

    def test_definition_and_callsite_distinct(self):
        code = ("void Parent_Child_Func_(inout FContext Context) {}\n"
                "Parent_Child_Func_(Context);\n")
        bodies = set(BODY_PATTERN.findall(code))
        row = {"script_path": "/Niagara/Child", "alias": "Child"}
        self.assertEqual(classify_dependency(row, code, "ParticleUpdateScript", bodies,
                                             {"Parent_Child_Func_"})[0],
                         "NESTED_BODY_AND_STAGE_CALLSITE_SUFFIX_MATCH")
        self.assertEqual(classify_dependency(row, code, "ParticleUpdateScript", bodies,
                                             set())[0],
                         "NESTED_BODY_WITHOUT_STAGE_CALLSITE")

    def test_static_entry_callgraph_excludes_unused_generated_body(self):
        code = ("void A_Func_() { B_Func_(); }\n"
                "void B_Func_() { x(); }\n"
                "void C_Func_() { y(); }\n"
                "void SimulateMain() { A_Func_(); }\n")
        reached, status = static_entry_callgraph(generated_function_bodies(code))
        self.assertEqual(reached, {"SimulateMain", "A_Func_", "B_Func_"})
        self.assertEqual(status, "STATIC_ENTRY_CALLGRAPH_NOT_RUNTIME_BRANCH_PROOF")
        row = {"script_path": "/Niagara/C", "alias": "C"}
        self.assertEqual(classify_dependency(row, code, "ParticleUpdateScript",
                                             {"C_Func_"}, {"C_Func_"}, reached)[0],
                         "NESTED_STAGE_CALLSITE_NOT_STATIC_ENTRY_REACHED")

    def test_scriptless_never_claimed_hlsl_parity(self):
        row = {"script_path": "", "alias": "SampleCurve"}
        self.assertEqual(classify_dependency(row, "void A_Func_(){}", "ParticleUpdateScript",
                                             {"A_Func_"}, set())[0],
                         "SCRIPTLESS_FUNCTION_OR_CUSTOM_HLSL_REQUIRES_SOURCE_CONTRACT")

    def test_recursive_dependency_does_not_hide_sibling_after_native(self):
        graphs = {
            "/Root@v": {"dependency_calls": [
                {"node_guid": "A", "script_path": "", "selected_version": "v",
                 "function_alias": "Native", "signature": "N",
                 "output_connected_unpruned": True},
                {"node_guid": "B", "script_path": "/Child", "selected_version": "v",
                 "function_alias": "Child", "signature": "C",
                 "output_connected_unpruned": True}]},
            "/Child@v": {"dependency_calls": [
                {"node_guid": "C", "script_path": "", "selected_version": "v",
                 "function_alias": "OtherNative", "signature": "N",
                 "output_connected_unpruned": True}]}}
        self.assertEqual([row["alias"] for row in dependencies(graphs, "/Root@v")],
                         ["Native", "Child", "OtherNative"])


if __name__ == "__main__":
    unittest.main()
