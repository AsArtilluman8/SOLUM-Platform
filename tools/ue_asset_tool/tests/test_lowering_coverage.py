import json
import tempfile
import unittest
from pathlib import Path

from ueassettool.lowering_coverage import audit_contracts


class CoverageTests(unittest.TestCase):
    def test_decoding_is_not_execution_and_missing_dependency_visible(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / "contract.json"
            p.write_text(json.dumps({"schema": "solum.niagara-translation-summary/v2", "status": "VERIFIED", "scripts": [
                {"function_calls": [{"node": "n", "function_script": "module"}]}],
                "dependencies": [{"object": "missing", "class": "Material"}]}))
            result = audit_contracts([p])
        self.assertEqual(result["kind_counts"], {"contract": 1, "niagara_module": 1,
                                                 "niagara_binding_graph": 1})
        self.assertEqual(result["state_counts"], {"DECODED": 2, "UNSUPPORTED": 1})
        self.assertIn("STAGE_BINDINGS_NOT_PRESERVED", {row["reason"] for row in result["rows"]})
        self.assertFalse(result["automatic_parity_ready"])
        self.assertEqual(result["dependencies"][0]["resolution"], "NOT_IN_INPUT_SET")
        self.assertTrue(all(r["runtime_executed"] is None for r in result["rows"]))

    def test_unverified_renderer_not_promoted(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / "contract.json"
            p.write_text(json.dumps({"schema": "ueassettool.niagara-summary/v1", "status": "VERIFIED", "renderers": [{"object": "r"}]}))
            result = audit_contracts([p])
        self.assertEqual(result["state_counts"]["UNSUPPORTED"], 1)

    def test_parameter_map_requires_matching_graph_edge(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / "c.json"
            p.write_text(json.dumps({"schema": "solum.niagara-translation-summary/v2",
                "contract_status": "VERIFIED", "scripts": [{"function_calls": [],
                "binding_graph": {"nodes": [{"class": "NiagaraNodeParameterMapSet",
                    "export_index": 5, "object": "map", "pins": [{"name": "Particles.Color",
                        "pin_id": "some-id", "status": "VERIFIED", "direction": "input",
                        "value_source": "LINKED_GRAPH", "linked_count": 1}]}], "edges": []}}]}))
            result = audit_contracts([p])
        row = next(r for r in result["rows"] if r["kind"] == "niagara_parameter_map_input")
        self.assertEqual(row["state"], "UNSUPPORTED")
        self.assertEqual(row["reason"], "STAGE_INPUT_LINK_UNRESOLVED")
        self.assertFalse(result["automatic_parity_ready"])


if __name__ == "__main__":
    unittest.main()
