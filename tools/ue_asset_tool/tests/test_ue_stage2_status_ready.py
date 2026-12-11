"""Fail-closed contract checks for the saved Stage-2 STATUS/READY generator."""

import copy
import json
import os
from pathlib import Path
import sys
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from ue_stage2_status_ready import RULE_FIELDS, acquisition_status, batch_coverage_plan, derive, digest, runtime_progress


class RuntimeProgressTests(unittest.TestCase):
    def fixture(self):
        return {'pre_video_checklist': {'total': 2, 'passed': 1,
            'gates': [{'id': 'HOST', 'status': 'PASS_HOST'}, {'id': 'CURRENT', 'status': 'OPEN'}],
            'current_gate_subchecks': {'gate_id': 'CURRENT', 'scope_revision': 'v1',
                'next_exact_action': 'bind current inputs', 'checks': [
                    {'id': 'body', 'status': 'PASS', 'proves': 'controlled body only', 'evidence': ['receipt']},
                    {'id': 'current', 'status': 'PARTIAL'}]}}}

    def test_partial_does_not_count_and_parent_stays_open(self):
        result = runtime_progress(self.fixture())
        self.assertEqual((result['passed'], result['current_percent'], result['remaining_percent']), (1, 50, 50))

    def test_saved_count_mismatch_and_missing_receipt_reject(self):
        data = self.fixture(); data['pre_video_checklist']['passed'] = 2
        with self.assertRaisesRegex(ValueError, 'SAVED_COUNT'): runtime_progress(data)
        data = self.fixture(); data['pre_video_checklist']['current_gate_subchecks']['checks'][0]['evidence'] = []
        with self.assertRaisesRegex(ValueError, 'WITHOUT_RECEIPT'): runtime_progress(data)

    def test_parent_cannot_pass_with_partial_subchecks(self):
        data = self.fixture(); data['pre_video_checklist']['gates'][1]['status'] = 'PASS_DEVICE'
        data['pre_video_checklist']['passed'] = 2
        with self.assertRaisesRegex(ValueError, 'PARENT_PASS'): runtime_progress(data)


class AcquisitionStatusTests(unittest.TestCase):
    def test_new_shader_debug_job_survives_completed_variant(self):
        self.assertEqual(acquisition_status({
            'stage2_material_variant_acquisition': {'status': 'COMPLETE'},
            'stage2_selected_shader_debug_acquisition': {'status': 'SUBMITTED', 'remote_ref': '/code/owner/debug', 'version': 2}
        }), ('/code/owner/debug@2', 'UNKNOWN'))

    def test_running_receipt_is_not_lost_on_status_refresh(self):
        data = {"stage2_material_variant_acquisition": {
            "status": "RUNNING", "remote_ref": "/code/owner/job", "version": 1}}
        self.assertEqual(acquisition_status(data), ("/code/owner/job@1", "UNKNOWN"))

    def test_terminal_and_missing_job_are_not_active(self):
        self.assertEqual(acquisition_status({}), ("NONE", "NOT_APPLICABLE"))
        data = {"stage2_material_variant_acquisition": {
            "status": "COMPLETE", "remote_ref": "/code/owner/job", "version": 1}}
        self.assertEqual(acquisition_status(data), ("NONE", "NOT_APPLICABLE"))

    def test_missing_remote_identity_is_explicit(self):
        with self.assertRaisesRegex(ValueError, "ACQUISITION_REMOTE_IDENTITY_MISSING"):
            acquisition_status({"stage2_material_variant_acquisition": {"status": "RUNNING"}})


class BatchCoveragePlanTests(unittest.TestCase):
    def test_disjoint_ceiling_keeps_versions_and_unresolved_consumers(self):
        proof = {"ue_rule": "UNASSESSED", "check": "NOT_RUN", "blocker": "NONE"}
        items = {"a": {"kind": "RENDERER_PROPERTY", "control": {
            "version_proofs": {"ue50": proof, "ue51": proof}}},
                 "b": {"kind": "GRAPH_FUNCTION_VERSION", "control": {
            "version_proofs": {"ue51": proof}}}}
        versions = {"x": "ue50", "y": "ue51"}
        opened = {"RENDERER_PROPERTY": [("a", "x"), ("a", "y")],
                  "GRAPH_FUNCTION_VERSION": [("b", "y")]}
        result = batch_coverage_plan(items, versions, opened, 4, 1)
        self.assertEqual(result["open_unique_links"], 3)
        first, last = result["bundles"]
        self.assertEqual(first["shared_versioned_items"], 2)
        self.assertEqual(first["links_by_source_version"], {"ue50": 1, "ue51": 1})
        self.assertEqual(first["cumulative_ceiling_percent_if_fully_certified"], 75)
        self.assertEqual(last["cumulative_ceiling_percent_if_fully_certified"], 100)
        self.assertEqual(first["local_rule_proven_dependency_pending_links"], 0)
        self.assertEqual(result, batch_coverage_plan(items, versions, opened, 4, 1))
        with self.assertRaisesRegex(ValueError, "PARTITION_MISMATCH"):
            batch_coverage_plan(items, versions, opened, 5, 1)


@unittest.skipUnless(os.getenv("SOLUM_STAGE2_LEDGER"), "saved ledger not selected")
class Stage2StatusReadyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.saved = json.loads(Path(os.environ["SOLUM_STAGE2_LEDGER"]).read_text())

    def test_gate21_and_repeat_are_deterministic_without_semantic_claim(self):
        first = derive(copy.deepcopy(self.saved))
        second = derive(copy.deepcopy(first))
        a, b = first["stage2_status_ready_v1"], second["stage2_status_ready_v1"]
        self.assertEqual(digest(first), digest(second))
        self.assertEqual(a, b)
        self.assertEqual(first["stage2_gate21"]["status"],
                         "PASS_INVENTORY_NOT_SEMANTIC_PARITY")
        self.assertEqual(first["stage2_gate21"]["root_coverage"], "50/50")
        self.assertEqual(first["stage2_gate21"]["graph_hash_joined"], "215/215")
        self.assertEqual(first["stage2_gate21"]["unclassified_graph_edges"], 0)
        self.assertEqual(first["stage2_gate21"]["graph_edge_counts"], {
            "GRAPH_VERSION": 536, "INLINE_CUSTOM_HLSL": 14,
            "SCRIPTLESS_SIGNATURE": 44})
        self.assertEqual(first["stage2_gate21"]["items_total"], 4279)
        self.assertEqual(first["stage2_gate21"]["inactive_links_excluded"], 73)
        self.assertEqual(a["fully_explained_effects"], 0)
        self.assertEqual(a["proven_effect_links"],
                         self.saved["stage2_status_ready_v1"]["proven_effect_links"])
        self.assertTrue(a["ready_bundles"])
        sizes = [b["open_unique_effect_links"] for b in a["ready_bundles"]]
        self.assertEqual(sizes, sorted(sizes, reverse=True))
        self.assertEqual(a["remaining_required_links"],
                         a["required_effect_links"] - a["proven_effect_links"])
        self.assertGreater(a["remaining_required_versioned_items"], 0)
        self.assertLess(a["remaining_required_versioned_items"], first["stage2_gate21"]["items_total"])
        plan = a["batch_coverage_plan"]
        self.assertEqual(plan["open_unique_links"], a["remaining_required_links"])
        self.assertEqual(sum(b["open_unique_links"] for b in plan["bundles"]),
                         a["remaining_required_links"])
        self.assertEqual(plan["bundles"][-1]["cumulative_ceiling_percent_if_fully_certified"], 100)

    def test_candidates_do_not_inflate_required_denominator(self):
        result = derive(copy.deepcopy(self.saved))["stage2_gate21"]
        inventory = result["inventory_effect_links"]
        self.assertEqual(result["required_effect_links"],
                         inventory["SELECTED"] + inventory["CONDITIONAL"])
        self.assertEqual(result["candidate_links_excluded"], inventory["CANDIDATE"])
        self.assertEqual(result["inactive_links_excluded"], inventory["INACTIVE"])

    def test_gate21r_compresses_without_claiming_semantic_proof(self):
        result = derive(copy.deepcopy(self.saved))
        gate = result["stage2_gate21"]
        queue = result["stage2_gate21r_mechanism_queue"]
        self.assertEqual(queue["required_unique_links"], gate["required_effect_links"])
        self.assertEqual(queue["required_links_assigned"], 11258)
        self.assertEqual(queue["required_links_unassigned"], 0)
        self.assertEqual(queue["strict_proven_links_unchanged"], gate["proven_effect_links"])
        self.assertEqual(queue["unassessed_required_links"],
                         gate["required_effect_links"] - gate["proven_effect_links"])
        self.assertEqual(queue["inactive_authored_only"]["links"], 73)
        self.assertEqual(queue["serialized_candidates"]["links"], 3251)
        self.assertEqual(sum(queue[field] for field in (
            "unassessed_groups", "scoped_evidence_groups", "partial_proven_groups",
            "proven_source_rule_groups")), queue["unique_mechanism_groups"])
        self.assertLess(queue["unique_mechanism_groups"], gate["items_total"])
        self.assertEqual({r["graph_key"] for r in queue["graph_recipe_index"]},
                         {key for key, row in result["stage2_active_dependency_worklist"]["items"].items()
                          if row["kind"] in {"GRAPH_FUNCTION_VERSION", "NESTED_GRAPH_FUNCTION_VERSION"}})
        self.assertTrue(all(r["branch_status"] == "UNASSESSED"
                            for r in queue["graph_recipe_index"]))
        self.assertTrue(all(group["ue_code_question"] and
                            group["ue_source_file_function"] and
                            group["related_context_join"]
                            for group in queue["groups"]))

    def test_proven_version_is_removed_from_research_queue_without_hiding_old_evidence(self):
        fixture = copy.deepcopy(self.saved)
        # Recreate the scoped-only boundary explicitly: the live ledger may
        # already have certified this stage since this regression was written.
        emitter = fixture["stage2_active_dependency_worklist"]["items"][
            "STAGE_USAGE::EmitterSpawnScript"]
        for version, proof in emitter["control"]["version_proofs"].items():
            if version.startswith("5.1.1"):
                proof["check"] = "NOT_RUN"
        scoped_curve_id = fixture["stage2_emitter_sample_curve_packet"]["item_id"]
        for row in fixture["stage2_active_dependency_worklist"]["items"].values():
            if row["control"]["id"] == scoped_curve_id:
                for version, proof in row["control"]["version_proofs"].items():
                    if version.startswith("5.1.1"):
                        proof["check"] = "NOT_RUN"
        queue = derive(fixture)["stage2_gate21r_mechanism_queue"]
        groups = {(g["mechanism"], g["source_version"]): g for g in queue["groups"]
                  if g["domain"] == "STAGE_USAGE"}
        ue51 = "5.1.1-23901901 ++UE5+Release-5.1"
        ue50 = "5.0.0-19505902 ++UE5+Release-5.0"
        self.assertEqual(groups["SystemUpdateScript", ue51]["semantic_status"],
                         "PROVEN_SOURCE_RULES")
        self.assertEqual(groups["SystemUpdateScript", ue51]["remaining_consumer_item_ids"], [])
        self.assertEqual(groups["SystemUpdateScript", ue50]["semantic_status"], "UNASSESSED")
        self.assertEqual(groups["EmitterSpawnScript", ue51]["semantic_status"],
                         "SCOPED_EVIDENCE_ONLY")
        self.assertTrue(groups["EmitterSpawnScript", ue51]["prior_scoped_evidence_refs"])
        curve_group = next(g for g in queue["groups"] if
                           g["domain"] == "SCRIPTLESS" and g["mechanism"] == "SampleCurve" and
                           g["source_version"] == ue51)
        self.assertIn("stage2_emitter_sample_curve_packet",
                      curve_group["prior_scoped_evidence_refs"])
        package = next(p for p in queue["research_queue"] if p["id"] == "P01_STAGE_LIFETIME_SPAWN")
        self.assertNotIn(groups["SystemUpdateScript", ue51]["id"], package["remaining_group_ids"])

    def test_gate21r_never_merges_source_versions_by_name(self):
        queue = derive(copy.deepcopy(self.saved))["stage2_gate21r_mechanism_queue"]
        by_name = {}
        for group in queue["groups"]:
            name = (group["domain"], group["mechanism"])
            versions = by_name.setdefault(name, set())
            versions.add(group["source_version"])
        self.assertTrue(any(len(versions) > 1 for versions in by_name.values()))
        self.assertEqual(queue["unique_mechanism_groups"],
                         len({(g["domain"], g["mechanism"], g["source_version"])
                              for g in queue["groups"]}))
        self.assertEqual(set().union(*(set(p["group_ids"]) for p in queue["research_queue"])),
                         {g["id"] for g in queue["groups"]})

    def test_unknown_graph_target_fails_before_gate(self):
        broken = copy.deepcopy(self.saved)
        graph_items = broken["stage2_active_dependency_worklist"]["items"]
        parent = next(row for row in graph_items.values()
                      if row.get("source_graph", {}).get("dependency_calls"))
        call = next(call for call in parent["source_graph"]["dependency_calls"]
                    if call["script_path"])
        call["selected_version"] = "NOT_A_REAL_VERSION"
        with self.assertRaisesRegex(ValueError, "GATE21_GRAPH_TARGET_UNRESOLVED"):
            derive(broken)

    def test_unknown_owner_route_fails_before_gate(self):
        broken = copy.deepcopy(self.saved)
        key, row = next(iter(broken["stage2_active_dependency_worklist"]["items"].items()))
        row["kind"] = "UNROUTED_OWNER"
        with self.assertRaisesRegex(ValueError, "GATE21_ROUTE_UNKNOWN"):
            derive(broken)

    def test_rule_label_without_check_does_not_disappear_from_ready(self):
        partial = derive(copy.deepcopy(self.saved))
        key = ("GRAPH_FUNCTION_VERSION::/Niagara/Modules/Emitter/"
               "EmitterState.EmitterState@00000000000000000000000000000000")
        control = partial["stage2_active_dependency_worklist"]["items"][key]["control"]
        proof = next(iter(control["version_proofs"].values()))
        proof["ue_rule"] = "PROVEN"
        proof["check"] = "NOT_RUN"
        result = derive(partial)["stage2_status_ready_v1"]
        self.assertEqual(result["proven_effect_links"],
                         self.saved["stage2_status_ready_v1"]["proven_effect_links"])
        self.assertTrue(any(proof["id"] in bundle["item_ids"]
                            for bundle in result["ready_bundles"]))

    def test_one_version_proof_never_credits_other_source_version(self):
        partial = derive(copy.deepcopy(self.saved))
        items = partial["stage2_active_dependency_worklist"]["items"]
        row = next(row for row in items.values()
                   if row["kind"] == "SIM_TARGET" and
                   len(row["source_versions"]) == 2)
        # Isolate version arbitration from previously published source credit.
        # Only the private fixture is changed, never the canonical ledger.
        for existing in row["control"]["version_proofs"].values():
            existing.update({"ue_rule": "UNASSESSED", "check": "NOT_RUN"})
        baseline = derive(partial)["stage2_status_ready_v1"]["proven_effect_links"]
        proof = next(proof for version, proof in row["control"]["version_proofs"].items()
                     if version.startswith("5.1.1"))
        proof.update({"ue_rule": "PROVEN", "check": "SOURCE_CONTRACT_PASS",
                      "evidence_refs": ["exact-source-sha-and-line"],
                      "test_refs": ["source-contract-vector"],
                      "rule": {field: "EXPLICIT_TEST_VALUE" for field in RULE_FIELDS}})
        result = derive(partial)
        versions = {effect["asset_path"]: effect["saved_engine"]
                    for effect in partial["effects"]}
        expected = sum(versions[root].startswith("5.1.1")
                       for root in row["effect_refs"])
        self.assertEqual(result["stage2_status_ready_v1"]["proven_effect_links"],
                         baseline + expected)
        self.assertTrue(any(version.startswith("5.0") and p["ue_rule"] == "UNASSESSED"
                            for version, p in row["control"]["version_proofs"].items()))


if __name__ == "__main__":
    unittest.main()
