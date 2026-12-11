"""Source absence cannot become a fake sampler implementation or stale proof."""
import copy
import json
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ue_stage2_static_absence_contract as subject
from ue_stage2_status_ready import derive, version_rule_proven


class AbsenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        names = ("SOLUM_STAGE2_LEDGER", "SOLUM_STAGE2_EDITOR_ARCHIVE", "SOLUM_STAGE2_UE_SOURCE")
        if not all(os.environ.get(name) for name in names):
            raise unittest.SkipTest("Pinned source evidence environment required")
        cls.path, archive, cls.source = (Path(os.environ[name]) for name in names)
        cls.raw = cls.path.read_bytes()
        cls.data = json.loads(cls.raw)
        cls.graph = subject.wrapper.shared.load_graphs(cls.data, archive, subject.SPECS)[subject.PARENT]
        cls.before = cls.data["stage2_status_ready_v1"]["proven_effect_links"]
        cls.before_absences = len(subject.validated_absences(cls.data))
        cls.parent = copy.deepcopy(cls.data["stage2_active_dependency_worklist"]["items"][subject.PARENT]["control"]["version_proofs"])
        cls.native = copy.deepcopy(cls.data["stage2_active_dependency_worklist"]["items"][subject.CHILD]["control"]["version_proofs"])
        cls.packet = subject.build_packet(cls.data, cls.graph, cls.source)["stage2_static_source_absence_v1"]
        cls.result = derive(cls.data)

    def small(self):
        selected = self.packet["records"][0]["effect"]
        effect = next(e for e in self.data["effects"] if e["asset_path"] == selected)
        return {"effects": [copy.deepcopy(effect)],
                "stage2_static_source_absence_v1": copy.deepcopy(self.packet),
                "stage2_native_source_batch": {"ue_commit": subject.COMMIT},
                "stage2_selection_batch": copy.deepcopy(self.data["stage2_selection_batch"]),
                "stage2_active_dependency_worklist": {
                    "source_archive_sha256": self.data["stage2_active_dependency_worklist"]["source_archive_sha256"],
                    "items": {subject.PARENT: {"source_graph": {"graph_sha256": subject.GRAPH_SHA}}}}}

    def test_absence_changes_only_selected_scope_not_native_semantics(self):
        self.assertEqual(len(self.packet["records"]), 28)
        self.assertEqual(len(subject.validated_absences(self.data)), 28)
        items = self.result["stage2_active_dependency_worklist"]["items"]
        self.assertEqual(items[subject.CHILD]["control"]["version_proofs"], self.native)
        self.assertEqual(items[subject.PARENT]["control"]["version_proofs"], self.parent)
        self.assertFalse(version_rule_proven(items[subject.CHILD]["control"]["version_proofs"][subject.VERSION]))
        self.assertEqual(self.result["stage2_status_ready_v1"]["proven_effect_links"], self.before+28-self.before_absences)
        self.assertEqual(self.result["stage2_status_ready_v1"]["required_effect_links"], 11258)
        self.assertEqual(self.path.read_bytes(), self.raw)

    def test_linked_or_unknown_inputs_do_not_establish_absence(self):
        record = self.small()["effects"][0]
        call = subject.context(record)["calls"][0]
        for p in call["pin_inputs"]:
            if p["name"] in ("Scalability Mode", "Enable Distance Culling", "Scale Spawn Count"):
                p["links"] = ["unknown:1"]
        self.assertFalse(subject.excluded(call))

    def test_added_curve_selection_invalidates_exact_caller_context(self):
        data = self.small()
        for stage in data["effects"][0]["stages"]:
            for call in stage.get("module_calls", []):
                if call["script_path"].endswith("/EmitterState.EmitterState"):
                    call["source_selection"]["calls"].append({"guid": subject.GUID})
                    self.assertEqual(subject.validated_absences(data), set())
                    return
        self.fail("fixture missing EmitterState")

    def test_changed_archive_enum_engine_and_commit_fail_closed(self):
        for field in ("source_archive_sha256", "source_commit", "parent_graph_sha256"):
            data = self.small()
            data["stage2_static_source_absence_v1"][field] = "other"
            self.assertEqual(subject.validated_absences(data), set())
        data = self.small()
        data["effects"][0]["saved_engine"] = "5.0.0-19505902 ++UE5+Release-5.0"
        self.assertEqual(subject.validated_absences(data), set())
        data = self.small()
        data["stage2_selection_batch"]["enum_display_maps"][subject.MODE_ENUM]["NewEnumerator0"] = "Self"
        self.assertEqual(subject.validated_absences(data), set())

    def test_source_topology_change_rejected(self):
        graph = copy.deepcopy(self.graph)
        graph["nodes"][192]["pins"][0]["linked_pin_keys"] = ["224:2"]
        with self.assertRaisesRegex(ValueError, "TOPOLOGY"):
            subject.verify_graph(graph)

    def test_runtime_false_alone_does_not_prove_static_absence(self):
        call = subject.context(self.small()["effects"][0])["calls"][0]
        values = {"Scalability Mode": "NewEnumerator1", "Enable Distance Culling": "true", "Scale Spawn Count": "true"}
        for p in call["pin_inputs"]:
            if p["name"] in values:
                p["links"], p["default"] = [], values[p["name"]]
        self.assertFalse(subject.excluded(call))

    def test_missing_typed_selection_authority_does_not_credit_pin_literal_alone(self):
        call = subject.context(self.small()["effects"][0])["calls"][0]
        call["source_selection"]["static_choices"] = {}
        self.assertFalse(subject.excluded(call))


if __name__ == "__main__":
    unittest.main()
