import json
import os
from pathlib import Path
import sys
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from ue_stage2_active_dependency_worklist import (add_item, derive, load_ue_op_registry,
                                                   load_solum_direct_operator_branches)


class ActiveDependencyWorklistTests(unittest.TestCase):
    def test_current_solum_operator_branches_are_bounded_and_explicit(self):
        source = Path(__file__).resolve().parents[1] / "src/ueassettool/module_eval.py"
        branches = load_solum_direct_operator_branches(source)
        self.assertIn("Numeric::Mul", branches)
        self.assertNotIn("Vector3::Cross", branches)
        self.assertEqual(len(branches), 24)

    def test_exact_ue_operation_registry_matches_all_used_source_ops(self):
        source = Path("/root/.local/state/solum-codex/644af050bc09e8fe/stage2_ue_source")
        source /= "bd14f12b6ec2153ef168a4ae958be8f68d3cd68b"
        source /= "Engine/Plugins/FX/Niagara/Source/NiagaraEditor/Private/NiagaraEditorCommon.cpp"
        if not source.is_file():
            self.skipTest("exact cached UE source unavailable")
        registry = load_ue_op_registry(source)
        self.assertIn("Numeric::Mul", registry)
        self.assertIn("Boolean::LogicAnd", registry)
        self.assertIn("Vector3::Cross", registry)

    def test_shared_item_keeps_effects_and_versions_without_claiming_parity(self):
        items = {}
        first = add_item(items, "GRAPH_FUNCTION_VERSION", "/Niagara/Foo@v1",
                         "/Game/A", "5.0.0", "selected graph", "UNASSESSED")
        second = add_item(items, "GRAPH_FUNCTION_VERSION", "/Niagara/Foo@v1",
                          "/Game/B", "5.1.1", "compiled HLSL", "SCOPED_PROOF")
        self.assertEqual(first, second)
        self.assertEqual(items[first]["effects"], {"/Game/A", "/Game/B"})
        self.assertEqual(items[first]["source_versions"], {"5.0.0", "5.1.1"})
        self.assertEqual(items[first]["states"], {"UNASSESSED", "SCOPED_PROOF"})

    @unittest.skipUnless(os.getenv("SOLUM_STAGE2_LEDGER"), "real saved ledger not selected")
    def test_saved_all50_scope_and_fail_closed_unknowns(self):
        data = json.loads(Path(os.environ["SOLUM_STAGE2_LEDGER"]).read_text())
        index_path = (Path(os.environ["SOLUM_STAGE2_EDITOR_INDEX"])
                      if os.getenv("SOLUM_STAGE2_EDITOR_INDEX") else None)
        receipt_path = (Path(os.environ["SOLUM_STAGE2_EDITOR_RECEIPT"])
                        if os.getenv("SOLUM_STAGE2_EDITOR_RECEIPT") else None)
        index = json.loads(index_path.read_text()) if index_path else None
        receipt = json.loads(receipt_path.read_text()) if receipt_path else None
        result = derive(data, index, receipt)
        self.assertEqual(result["effects_total"], 50)
        self.assertEqual(result["scope_counts"]["selected_module_calls"], 8105)
        self.assertEqual(result["scope_counts"]["enabled_renderers"], 385)
        self.assertEqual(result["item_counts_by_kind"]["GRAPH_FUNCTION_VERSION"], 131)
        self.assertEqual(result["item_counts_by_kind"]["NESTED_GRAPH_FUNCTION_VERSION"], 84)
        self.assertEqual(result["item_counts_by_kind"]["REACHABLE_SCRIPTLESS_SIGNATURE"], 44)
        self.assertEqual(result["item_counts_by_kind"]["SOURCE_VERSION_BOUNDARY"], 1)
        self.assertEqual(result["graph_function_versions_total"], 215)
        if index is not None:
            self.assertEqual(result["graph_function_versions_exported"], 215)
        self.assertTrue(all(result["per_effect_item_ids"][root]
                            for root in result["effect_roots"]))
        self.assertTrue(any(item["kind"] == "SERIALIZED_DI_OBJECT_CANDIDATE"
                            for item in result["items"].values()))
        self.assertNotIn("SOURCE_SEMANTICS_PROVEN_FULL", result["status"])


if __name__ == "__main__":
    unittest.main()
