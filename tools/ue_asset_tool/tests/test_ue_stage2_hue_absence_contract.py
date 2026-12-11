"""Saved UE511 graph/source absence tests; no runtime parity claim."""
import copy
import json
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ue_stage2_hue_absence_contract as absence
import ue_stage2_hue_contract as hue


@unittest.skipUnless(all(os.getenv(k) for k in ("SOLUM_STAGE2_LEDGER", "SOLUM_STAGE2_EDITOR_ARCHIVE", "SOLUM_STAGE2_UE_SOURCE")), "saved inputs not selected")
class HueAbsenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = json.loads(Path(os.environ["SOLUM_STAGE2_LEDGER"]).read_text())
        cls.graph = hue.load_graph(data, Path(os.environ["SOLUM_STAGE2_EDITOR_ARCHIVE"]), os.getenv("SOLUM_STAGE2_RAW_GRAPH_CACHE"))
        cls.source = Path(os.environ["SOLUM_STAGE2_UE_SOURCE"])
        cls.data = {"effects": data["effects"], "stage2_native_source_batch": data["stage2_native_source_batch"],
                    "stage2_active_dependency_worklist": {"source_archive_sha256": data["stage2_active_dependency_worklist"]["source_archive_sha256"],
                    "items": {k: data["stage2_active_dependency_worklist"]["items"][k] for k in (hue.HUE, hue.DISCONNECTED)}}}
        cls.packet = absence.build(cls.data, cls.graph, cls.source)

    def fixture(self):
        return {**self.data, absence.PACKET: copy.deepcopy(self.packet)}

    def test_shared_28_and_ultimate(self):
        rows = absence.validated_absences(self.fixture())
        self.assertEqual(28, len(rows))
        self.assertTrue(any("Ultimate_Chain_Shield" in r[1] for r in rows))
        self.assertEqual({hue.VERSION}, {r[2] for r in rows})

    def test_build_idempotent_without_input_or_proof_changes(self):
        before = absence.digest(self.data)
        self.assertEqual(self.packet, absence.build(self.data, self.graph, self.source))
        self.assertEqual(before, absence.digest(self.data))
        saved = self.fixture()
        snapshot = absence.digest(saved)
        absence.validated_absences(saved)
        self.assertEqual(snapshot, absence.digest(saved))

    def test_matrix_connected_to_output_rejected(self):
        graph = copy.deepcopy(self.graph)
        graph["nodes"][0]["pins"][0]["linked_pin_keys"] = ["7:2"]
        with self.assertRaises(ValueError): absence.build(self.data, graph, self.source)

    def test_extra_output_root_rejected(self):
        graph = copy.deepcopy(self.graph)
        graph["nodes"].append(copy.deepcopy(graph["nodes"][0]))
        with self.assertRaises(ValueError): absence.build(self.data, graph, self.source)

    def test_matrix_pin_type_rejected(self):
        graph = copy.deepcopy(self.graph)
        field = next(p for p in graph["nodes"][7]["pins"][0]["type"]["properties"] if p["name"] == "PinSubCategoryObject")
        field["value_ue_text"] = "None"
        with self.assertRaises(ValueError): absence.build(self.data, graph, self.source)

    def test_reachable_producer_edge_rejected(self):
        graph = copy.deepcopy(self.graph)
        pin = next(p for p in graph["nodes"][2]["pins"] if p["name"] == "InputColor")
        pin["linked_pin_keys"] = ["7:2"]
        with self.assertRaises(ValueError): absence.build(self.data, graph, self.source)

    def test_graph_version_rejected(self):
        graph = copy.deepcopy(self.graph)
        graph["resolved_version"] = "0" * 32
        with self.assertRaises(ValueError): absence.build(self.data, graph, self.source)

    def test_inventory_connection_change_invalidates_all(self):
        data = self.fixture()
        data["stage2_active_dependency_worklist"] = copy.deepcopy(data["stage2_active_dependency_worklist"])
        dep = next(r for r in data["stage2_active_dependency_worklist"]["items"][hue.HUE]["source_graph"]["dependency_calls"] if r["node_guid"].startswith("6BB"))
        dep["output_connected_unpruned"] = True
        self.assertEqual(set(), absence.validated_absences(data))

    def test_changed_effect_context_removes_only_that_credit(self):
        data = self.fixture()
        target = self.packet["records"][0]["effect"]
        data["effects"] = [copy.deepcopy(e) if e["asset_path"] == target else e for e in data["effects"]]
        next(e for e in data["effects"] if e["asset_path"] == target)["source_sha256"] = "changed"
        self.assertEqual(27, len(absence.validated_absences(data)))

    def test_source_identity_change_invalidates_all(self):
        data = self.fixture()
        data["stage2_native_source_batch"] = {**data["stage2_native_source_batch"], "ue_commit": "changed"}
        self.assertEqual(set(), absence.validated_absences(data))

    def test_old_version_injected_receipt_gets_no_credit(self):
        data = self.fixture()
        data[absence.PACKET]["records"][0]["source_version"] = "5.0.0-19505902 ++UE5+Release-5.0"
        self.assertEqual(27, len(absence.validated_absences(data)))


if __name__ == "__main__":
    unittest.main()
