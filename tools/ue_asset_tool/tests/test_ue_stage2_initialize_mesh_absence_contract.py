"""Source absence cannot certify native semantics or survive stale selectors."""
import copy
import json
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ue_stage2_initialize_mesh_absence_contract as subject


class MeshAbsenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        names = ("SOLUM_STAGE2_LEDGER", "SOLUM_STAGE2_INITIALIZE_GRAPH", "SOLUM_STAGE2_UE_SOURCE")
        if not all(os.environ.get(name) for name in names):
            raise unittest.SkipTest("Pinned saved source evidence environment required")
        cls.path, graph_path, cls.source = (Path(os.environ[name]) for name in names)
        cls.raw = cls.path.read_bytes()
        cls.data = json.loads(cls.raw)
        cls.saved_packet = copy.deepcopy(cls.data.get(subject.PACKET))
        cls.graph = json.loads(graph_path.read_bytes())
        cls.packet = subject.build(cls.data, cls.graph, cls.source)

    def small(self):
        effect = next(effect for effect in self.data["effects"]
                      if effect["asset_path"] == self.packet["records"][0]["effect"])
        data = {"effects": [copy.deepcopy(effect)],
                "stage2_selection_batch": copy.deepcopy(self.data["stage2_selection_batch"]),
                "stage2_native_source_batch": {"ue_commit": subject.COMMIT},
                "stage2_active_dependency_worklist": {
                    "source_archive_sha256": self.data["stage2_active_dependency_worklist"]["source_archive_sha256"],
                    "items": {subject.PARENT: {"source_graph": {"graph_sha256": subject.GRAPH_SHA,
                                                                 "resolved_version": subject.RESOLVED}}}},
                subject.PACKET: copy.deepcopy(self.packet)}
        return data

    def caller(self, data):
        return next((stage, call) for stage in data["effects"][0]["stages"]
                    for call in stage["module_calls"] if call["script_path"] == subject.SCRIPT)

    def test_saved_28_effects_56_links_344_contexts_and_no_mutation(self):
        data = dict(self.data, **{subject.PACKET: self.packet})
        self.assertEqual(len(self.packet["records"]), 56)
        self.assertEqual(sum(row["call_count"] for row in self.packet["records"]), 344)
        self.assertEqual(len(subject.validated_absences(data)), 56)
        self.assertEqual(self.packet["rejected_contexts"], [])
        self.assertEqual(self.data.get(subject.PACKET), self.saved_packet)
        self.assertEqual(self.path.read_bytes(), self.raw)

    def test_unknown_linked_non_unset_and_missing_table_authority_rejected(self):
        for mutation in ("linked", "missing_pin", "non_unset", "numeric_authority", "selected_pin", "stale", "selected_dependency", "missing_selection"):
            with self.subTest(mutation=mutation):
                data = self.small()
                _, call = self.caller(data)
                pin = next(pin for pin in call["pin_inputs"] if pin["name"] == subject.PARAMETER)
                choice = next(row for row in call["source_selection"]["static_choices"].values() if row["parameter"] == subject.PARAMETER)
                if mutation == "linked": pin["links"] = ["unknown:0"]
                elif mutation == "missing_pin": call["pin_inputs"].remove(pin)
                elif mutation == "non_unset": pin["default"] = "NewEnumerator1"
                elif mutation == "numeric_authority": choice.pop("numeric_authority")
                elif mutation == "selected_pin": choice["selected_pin"] = "141:1"
                elif mutation == "stale": choice["stale_display_label"] = True
                elif mutation == "selected_dependency": call["source_selection"]["calls"].append({"guid": subject.GUIDS[0]})
                else: call["source_selection"]["missing"] = ["unresolved"]
                self.assertEqual(subject.validated_absences(data), set())
                self.assertTrue(subject.build(data, self.graph, self.source)["rejected_contexts"])

    def test_freshness_version_and_context_changes_fail_closed(self):
        for mutation in ("freshness", "version", "disabled", "context", "archive", "packet_digest", "engine", "resolved"):
            with self.subTest(mutation=mutation):
                data = self.small()
                stage, call = self.caller(data)
                if mutation == "freshness": stage["current_compiled_source"]["source_synchronized"] = False
                elif mutation == "version": call["selected_version"] = "other"
                elif mutation == "disabled": call["node_enabled"] = "False"
                elif mutation == "context": call["node_guid"] = "other"
                elif mutation == "archive": data["stage2_active_dependency_worklist"]["source_archive_sha256"] = "other"
                elif mutation == "packet_digest": data[subject.PACKET]["source_commit"] = "other"
                elif mutation == "engine": data["effects"][0]["saved_engine"] = "5.0"
                else: data["stage2_active_dependency_worklist"]["items"][subject.PARENT]["source_graph"]["resolved_version"] = "other"
                self.assertEqual(subject.validated_absences(data), set())

    def test_topology_and_pinned_source_rejected(self):
        graph = copy.deepcopy(self.graph)
        graph["nodes"][141]["pins"][0]["linked_pin_keys"] = ["148:1"]
        with self.assertRaisesRegex(ValueError, "TOPOLOGY"):
            subject.build(self.data, graph, self.source)
        with self.assertRaisesRegex(ValueError, "PINNED_SWITCH_SOURCE"):
            subject.build(self.data, self.graph, self.path.parent / "no-such-source")


if __name__ == "__main__":
    unittest.main()
